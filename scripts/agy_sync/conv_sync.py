"""Conditional per-project conversation export and import using SQLite online backup."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import (
    SyncPaths,
    file_uri_to_path,
    is_safe_tar_member,
    normalize_compare_path,
    path_to_file_uri,
    resolve_remote_cache_dir,
    safe_join,
)
from .project_matcher import (
    ensure_local_antigravity_project,
    inspect_local_project,
    list_antigravity_projects,
    preferred_project_id_from_summaries,
)
from .secrets_filter import is_excluded

MAX_SINGLE_GIT_FILE_BYTES = 95 * 1024 * 1024


def _parse_ws_uris(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data if x]
    except Exception:
        pass
    return [raw]


def _read_varint(buf: bytes, pos: int) -> tuple[int, int] | None:
    val = 0
    shift = 0
    n = len(buf)
    while pos < n:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
        if shift > 63:
            return None
    return None


def _encode_varint(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _rewrite_protobuf_uris(
    buf: bytes,
    old_norm_paths: set[str],
    target_encoded: str,
    target_colon: str,
    string_replacements: dict[str, str] | None = None,
) -> bytes:
    """Safely rewrite matching file:// workspace URIs and string IDs inside protobuf wire-format blobs."""
    if not buf or (not old_norm_paths and not string_replacements):
        return buf
    pos = 0
    n = len(buf)
    out = bytearray()
    changed = False

    while pos < n:
        key_res = _read_varint(buf, pos)
        if key_res is None:
            return buf
        key, next_pos = key_res
        field_num = key >> 3
        wt = key & 7
        if field_num <= 0 or wt not in (0, 1, 2, 5):
            return buf
        tag_bytes = buf[pos:next_pos]
        pos = next_pos

        if wt == 0:
            v_res = _read_varint(buf, pos)
            if v_res is None:
                return buf
            out.extend(tag_bytes)
            out.extend(buf[pos:v_res[1]])
            pos = v_res[1]
        elif wt == 1:
            if pos + 8 > n:
                return buf
            out.extend(tag_bytes)
            out.extend(buf[pos:pos + 8])
            pos += 8
        elif wt == 5:
            if pos + 4 > n:
                return buf
            out.extend(tag_bytes)
            out.extend(buf[pos:pos + 4])
            pos += 4
        elif wt == 2:
            l_res = _read_varint(buf, pos)
            if l_res is None:
                return buf
            length, data_pos = l_res
            if length < 0 or data_pos + length > n:
                return buf
            chunk = buf[data_pos:data_pos + length]
            pos = data_pos + length

            new_chunk = chunk
            try:
                txt = chunk.decode("utf-8")
            except UnicodeDecodeError:
                txt = ""

            if string_replacements and txt in string_replacements:
                new_chunk = string_replacements[txt].encode("utf-8")
            elif txt.startswith("file://") and old_norm_paths:
                decoded_path = file_uri_to_path(txt)
                if decoded_path and normalize_compare_path(decoded_path) in old_norm_paths:
                    base_target = target_encoded if ("%3A" in txt or "%3a" in txt) else target_colon
                    if txt.endswith("/") and not base_target.endswith("/"):
                        base_target += "/"
                    new_chunk = base_target.encode("utf-8")
            elif len(chunk) >= 2:
                nested = _rewrite_protobuf_uris(
                    chunk,
                    old_norm_paths,
                    target_encoded,
                    target_colon,
                    string_replacements=string_replacements,
                )
                if nested != chunk:
                    new_chunk = nested

            if new_chunk != chunk:
                changed = True
            out.extend(tag_bytes)
            out.extend(_encode_varint(len(new_chunk)))
            out.extend(new_chunk)

    return bytes(out) if changed else buf


def _rewrite_conv_db_metadata_uris(
    db_path: Path,
    old_norm_paths: set[str],
    target_encoded: str,
    target_colon: str,
    string_replacements: dict[str, str] | None = None,
) -> bool:
    if (not old_norm_paths and not string_replacements) or not db_path.exists():
        return False
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    updated = False
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trajectory_metadata_blob'"
        ).fetchone()
        if not has_tbl:
            return False
        for row_id, data in conn.execute("SELECT id, data FROM trajectory_metadata_blob").fetchall():
            if not isinstance(data, (bytes, bytearray)) or not data:
                continue
            raw_bytes = bytes(data)
            rewritten = _rewrite_protobuf_uris(
                raw_bytes,
                old_norm_paths,
                target_encoded,
                target_colon,
                string_replacements=string_replacements,
            )
            if rewritten != raw_bytes:
                conn.execute("UPDATE trajectory_metadata_blob SET data = ? WHERE id = ?", (rewritten, row_id))
                updated = True
        if updated:
            conn.commit()
        return updated
    finally:
        conn.close()


def _backup_sqlite_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(str(dst))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


def _resolve_conversation_canonical_project(
    row_dict: dict[str, Any],
    by_cid_map: dict[str, dict[str, Any]],
    bindings: dict[str, str],
) -> tuple[str, str]:
    """Return (canonical_project_id, match_type) for a conversation row."""
    pid = str(row_dict.get("project_id") or "")
    ws_raw = str(row_dict.get("workspace_uris") or "")

    # Inherit parent conversation's project for subagent trajectories
    parent_id = str(row_dict.get("parent_conversation_id") or "")
    if (not ws_raw or pid == "outside-of-project") and parent_id and parent_id in by_cid_map:
        return _resolve_conversation_canonical_project(by_cid_map[parent_id], by_cid_map, bindings)

    if pid == "outside-of-project" or not ws_raw:
        return "_global", "global"

    uris = _parse_ws_uris(ws_raw)
    for uri in uris:
        local_str = file_uri_to_path(uri)
        if not local_str:
            continue
        info = inspect_local_project(local_str, bindings=bindings)
        return info["canonicalId"], info["matchMethod"]
    return "_global", "global"


def _resolve_root_cid(cid: str, parent_map: dict[str, str]) -> str:
    """Trace parentConversationId chain to the root conversation ID with cycle guard."""
    cur = str(cid or "").strip()
    seen: set[str] = set()
    while cur and cur not in seen:
        seen.add(cur)
        parent = str(parent_map.get(cur) or "").strip()
        if not parent:
            break
        cur = parent
    return cur


def is_global_conversation_selected(root_cid: str, sync_config: dict[str, Any]) -> bool:
    """Return True if a root _global conversation is opted-in and not excluded/pending-deleted."""
    selected = {str(x) for x in (sync_config.get("selectedGlobalConversations") or []) if x}
    excluded = {str(x) for x in (sync_config.get("excludedGlobalConversations") or []) if x}
    pending_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
    return root_cid in selected and root_cid not in excluded and root_cid not in pending_del


def detect_local_deleted_conversations(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Detect previously synced conversations that were deleted locally (zero false positives)."""
    prev_hashes = sync_config.get("lastSyncedHashes") or {}
    tracked_cids = [k[len("conv:"):] for k in prev_hashes if isinstance(k, str) and k.startswith("conv:") and k[len("conv:"):]]
    if not tracked_cids:
        return {}
    if not paths.conversation_summaries_db.exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{paths.conversation_summaries_db}?mode=ro", uri=True, timeout=3.0)
        try:
            cur = conn.execute("SELECT conversation_id FROM conversation_summaries")
            present_in_db = {str(row[0]) for row in cur.fetchall() if row and row[0]}
        finally:
            conn.close()
    except sqlite3.Error:
        return {}

    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    device_id = str(sync_config.get("deviceId") or "")
    tombstones: dict[str, dict[str, Any]] = {}
    for cid in tracked_cids:
        if cid in present_in_db:
            continue
        if (paths.conversations_dir / f"{cid}.db").exists():
            continue
        tombstones[cid] = {
            "deletedAt": now_iso,
            "deletedBy": device_id,
            "reason": "local_deleted",
        }
    return tombstones


def delete_local_conversation(paths: SyncPaths, cid: str, dry_run: bool = False) -> bool:
    """Safely remove a locally stored conversation (DB row, .db file, brain dir, annotation)."""
    if not cid:
        return False
    conv_db = paths.conversations_dir / f"{cid}.db"
    brain_dir = paths.brain_dir / cid
    ann_file = paths.annotations_dir / f"{cid}.pbtxt"

    in_db = False
    if paths.conversation_summaries_db.exists():
        try:
            conn = sqlite3.connect(f"file:{paths.conversation_summaries_db}?mode=ro", uri=True, timeout=3.0)
            try:
                cur = conn.execute("SELECT 1 FROM conversation_summaries WHERE conversation_id = ? LIMIT 1", (cid,))
                in_db = cur.fetchone() is not None
            finally:
                conn.close()
        except sqlite3.Error:
            in_db = False

    exists_any = in_db or conv_db.exists() or brain_dir.exists() or ann_file.exists()
    if not exists_any:
        return False
    if dry_run:
        return True

    if in_db and paths.conversation_summaries_db.exists():
        try:
            conn = sqlite3.connect(str(paths.conversation_summaries_db), timeout=5.0)
            try:
                conn.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (cid,))
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    conv_db.unlink(missing_ok=True)
    if brain_dir.exists():
        shutil.rmtree(brain_dir, ignore_errors=True)
    ann_file.unlink(missing_ok=True)
    return True


def list_local_conversations(paths: SyncPaths, sync_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Read conversation_summaries.db (read-only) and attach canonical project IDs."""
    db_path = paths.conversation_summaries_db
    if not db_path.exists():
        return []

    rows: list[dict[str, Any]] = []
    for attempt in range(2):
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
            conn.row_factory = sqlite3.Row
            try:
                rows = [dict(r) for r in conn.execute("SELECT * FROM conversation_summaries").fetchall()]
                break
            finally:
                conn.close()
        except sqlite3.OperationalError:
            if attempt == 0:
                time.sleep(0.2)
                continue
            return []
        except Exception:
            return []

    by_cid = {r["conversation_id"]: r for r in rows}
    bindings = dict(sync_config.get("projectBindings") or {})
    result: list[dict[str, Any]] = []
    for r in rows:
        cid = r["conversation_id"]
        canonical_pid, match_type = _resolve_conversation_canonical_project(r, by_cid, bindings)
        # Convert raw_summary bytes to hex for JSON serialization
        row_serial = dict(r)
        if isinstance(row_serial.get("raw_summary"), (bytes, bytearray)):
            row_serial["raw_summary_hex"] = bytes(row_serial["raw_summary"]).hex()
            row_serial.pop("raw_summary", None)
        else:
            row_serial["raw_summary_hex"] = ""
            row_serial.pop("raw_summary", None)

        result.append({
            "conversationId": cid,
            "canonicalProjectId": canonical_pid,
            "matchType": match_type,
            "title": str(r.get("title") or ""),
            "stepCount": int(r.get("step_count") or 0),
            "lastModifiedTime": str(r.get("last_modified_time") or ""),
            "parentConversationId": str(r.get("parent_conversation_id") or ""),
            "row": row_serial,
        })
    return result


def export_eligible_conversations(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    staging_conv_dir: Path,
    include_global: bool = True,
    include_projects: bool = True,
    remote_mirror_dir: Path | None = None,
    force_export: bool = False,
    deleted_cids: set[str] | None = None,
) -> dict[str, Any]:
    """Export changed conversations into per-conversation .tar.gz archives and return index."""
    staging_conv_dir.mkdir(parents=True, exist_ok=True)
    convs = list_local_conversations(paths, sync_config)
    parent_map = {item["conversationId"]: item.get("parentConversationId", "") for item in convs}
    user_ignores = sync_config.get("ignorePatterns") or []
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    prev_hashes: dict[str, str] = sync_config.get("lastSyncedHashes") or {}

    index_entries: dict[str, Any] = {}
    exported_files: list[dict[str, str]] = []

    for item in convs:
        cid = item["conversationId"]
        if deleted_cids and cid in deleted_cids:
            continue
        canon_pid = item["canonicalProjectId"]
        if canon_pid == "_global":
            root_cid = _resolve_root_cid(cid, parent_map)
            if deleted_cids and root_cid in deleted_cids:
                continue
            if not include_global or not is_global_conversation_selected(root_cid, sync_config):
                continue
        else:
            if not include_projects:
                continue
            if canon_pid in excluded_projects:
                continue

        conv_db = paths.conversations_dir / f"{cid}.db"
        if not conv_db.exists():
            continue

        safe_pid = hashlib.sha1(canon_pid.encode("utf-8")).hexdigest()[:12] if canon_pid != "_global" else "_global"
        archive_rel = f"conversations/{safe_pid}/{cid}.tar.gz"
        archive_path = staging_conv_dir / safe_pid / f"{cid}.tar.gz"
        archive_path.parent.mkdir(parents=True, exist_ok=True)

        fingerprint_src = f"{item['stepCount']}|{item['lastModifiedTime']}|{canon_pid}"
        conv_fp = hashlib.sha256(fingerprint_src.encode("utf-8")).hexdigest()

        index_entries[cid] = {
            "conversationId": cid,
            "canonicalProjectId": canon_pid,
            "title": item["title"],
            "stepCount": item["stepCount"],
            "lastModifiedTime": item["lastModifiedTime"],
            "parentConversationId": item["parentConversationId"],
            "archiveRel": archive_rel,
            "fingerprint": conv_fp,
        }

        missing_in_mirror = bool(remote_mirror_dir is not None and not (remote_mirror_dir / archive_rel).exists())
        if not force_export and prev_hashes.get(f"conv:{cid}") == conv_fp and archive_path.exists():
            if missing_in_mirror:
                exported_files.append({"conversationId": cid, "archiveRel": archive_rel, "fingerprint": conv_fp})
            continue

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            meta = {
                "conversationId": cid,
                "canonicalProjectId": canon_pid,
                "fingerprint": conv_fp,
                "row": item["row"],
            }
            (tmp_root / "conv-meta.json").write_text(
                json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            _backup_sqlite_file(conv_db, tmp_root / "conversation.db")

            brain_src = paths.brain_dir / cid
            if brain_src.exists() and brain_src.is_dir():
                for f in brain_src.rglob("*"):
                    if not f.is_file():
                        continue
                    rel_f = f.relative_to(brain_src).as_posix()
                    excluded, _ = is_excluded(f"antigravity/brain/{cid}/{rel_f}", user_ignores)
                    if excluded:
                        continue
                    dst = tmp_root / "brain" / rel_f
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst)

            ann_src = paths.annotations_dir / f"{cid}.pbtxt"
            if ann_src.exists() and ann_src.is_file():
                shutil.copy2(ann_src, tmp_root / "annotation.pbtxt")

            with tarfile.open(archive_path, "w:gz") as tar:
                for p in sorted(tmp_root.rglob("*")):
                    tar.add(p, arcname=p.relative_to(tmp_root).as_posix(), recursive=False)

        exported_files.append({"conversationId": cid, "archiveRel": archive_rel, "fingerprint": conv_fp})

    return {
        "schemaVersion": 1,
        "conversations": index_entries,
        "exported": exported_files,
    }


def _copy_if_changed(src: Path, dst: Path) -> bool:
    if dst.exists() and dst.is_file():
        st_s = src.stat()
        st_d = dst.stat()
        if st_s.st_size == st_d.st_size and int(st_s.st_mtime) == int(st_d.st_mtime):
            return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def export_conversations_unpacked(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    conv_root_dir: Path,
    include_global: bool = True,
    include_projects: bool = True,
    force_export: bool = False,
    max_single_file_bytes: int = MAX_SINGLE_GIT_FILE_BYTES,
    deleted_cids: set[str] | None = None,
) -> dict[str, Any]:
    """Export changed conversations as unpacked directories (preserving 100% of brain/ incl. .system_generated & scratch)."""
    conv_root_dir.mkdir(parents=True, exist_ok=True)
    convs = list_local_conversations(paths, sync_config)
    parent_map = {item["conversationId"]: item.get("parentConversationId", "") for item in convs}
    user_ignores = sync_config.get("ignorePatterns") or []
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    prev_hashes: dict[str, str] = sync_config.get("lastSyncedHashes") or {}

    index_entries: dict[str, Any] = {}
    exported_dirs: list[dict[str, str]] = []
    skipped_oversized: list[dict[str, Any]] = []

    for item in convs:
        cid = item["conversationId"]
        if deleted_cids and cid in deleted_cids:
            continue
        canon_pid = item["canonicalProjectId"]
        if canon_pid == "_global":
            root_cid = _resolve_root_cid(cid, parent_map)
            if deleted_cids and root_cid in deleted_cids:
                continue
            if not include_global or not is_global_conversation_selected(root_cid, sync_config):
                continue
        else:
            if not include_projects or canon_pid in excluded_projects:
                continue

        conv_db = paths.conversations_dir / f"{cid}.db"
        if not conv_db.exists():
            continue

        safe_pid = hashlib.sha1(canon_pid.encode("utf-8")).hexdigest()[:12] if canon_pid != "_global" else "_global"
        dir_rel = f"conversations/{safe_pid}/{cid}"
        conv_dir = conv_root_dir / safe_pid / cid
        legacy_tar = conv_root_dir / safe_pid / f"{cid}.tar.gz"
        if legacy_tar.exists():
            legacy_tar.unlink(missing_ok=True)

        fingerprint_src = f"{item['stepCount']}|{item['lastModifiedTime']}|{canon_pid}"
        conv_fp = hashlib.sha256(fingerprint_src.encode("utf-8")).hexdigest()

        index_entries[cid] = {
            "conversationId": cid,
            "canonicalProjectId": canon_pid,
            "title": item["title"],
            "stepCount": item["stepCount"],
            "lastModifiedTime": item["lastModifiedTime"],
            "parentConversationId": item["parentConversationId"],
            "dirRel": dir_rel,
            "archiveRel": f"conversations/{safe_pid}/{cid}.tar.gz",
            "fingerprint": conv_fp,
        }

        legacy_tar = conv_dir.parent / f"{cid}.tar.gz"
        if not force_export and prev_hashes.get(f"conv:{cid}") == conv_fp and (conv_dir / "conv-meta.json").exists():
            if legacy_tar.exists():
                legacy_tar.unlink(missing_ok=True)
            continue

        conv_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "conversationId": cid,
            "canonicalProjectId": canon_pid,
            "fingerprint": conv_fp,
            "row": item["row"],
        }
        (conv_dir / "conv-meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        with tempfile.TemporaryDirectory() as tmp_db_dir:
            raw_db = Path(tmp_db_dir) / "conversation.db"
            _backup_sqlite_file(conv_db, raw_db)
            gz_dst = conv_dir / "conversation.db.gz"
            gz_tmp = conv_dir / "conversation.db.gz.tmp"
            with open(raw_db, "rb") as src_f, gzip.open(gz_tmp, "wb", compresslevel=6) as gz_f:
                shutil.copyfileobj(src_f, gz_f)
            if gz_tmp.stat().st_size > max_single_file_bytes:
                gz_tmp.unlink(missing_ok=True)
                skipped_oversized.append({"conversationId": cid, "file": "conversation.db.gz", "sizeBytes": raw_db.stat().st_size})
            else:
                os.replace(gz_tmp, gz_dst)
            (conv_dir / "conversation.db").unlink(missing_ok=True)

        brain_src = paths.brain_dir / cid
        brain_dst_root = conv_dir / "brain"
        seen_rel: set[str] = set()
        if brain_src.exists() and brain_src.is_dir():
            for f in sorted(brain_src.rglob("*")):
                if not f.is_file():
                    continue
                rel_f = f.relative_to(brain_src).as_posix()
                excluded, _ = is_excluded(f"antigravity/brain/{cid}/{rel_f}", user_ignores)
                if excluded:
                    continue
                if f.stat().st_size > max_single_file_bytes:
                    skipped_oversized.append({"conversationId": cid, "file": f"brain/{rel_f}", "sizeBytes": f.stat().st_size})
                    continue
                seen_rel.add(rel_f)
                _copy_if_changed(f, brain_dst_root / rel_f)

        if brain_dst_root.exists():
            for old_f in list(brain_dst_root.rglob("*")):
                if old_f.is_file():
                    rel_old = old_f.relative_to(brain_dst_root).as_posix()
                    if rel_old not in seen_rel:
                        old_f.unlink(missing_ok=True)

        ann_src = paths.annotations_dir / f"{cid}.pbtxt"
        ann_dst = conv_dir / "annotation.pbtxt"
        if ann_src.exists() and ann_src.is_file():
            _copy_if_changed(ann_src, ann_dst)
        elif ann_dst.exists():
            ann_dst.unlink(missing_ok=True)

        if legacy_tar.exists():
            legacy_tar.unlink(missing_ok=True)
        exported_dirs.append({"conversationId": cid, "dirRel": dir_rel, "fingerprint": conv_fp})

    return {
        "schemaVersion": 2,
        "conversations": index_entries,
        "exported": exported_dirs,
        "skippedOversized": skipped_oversized,
    }


def _upsert_summary_row(
    db_path: Path,
    row: dict[str, Any],
    target_workspace_uris: str,
    target_project_id: str | None = None,
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        cols_info = conn.execute("PRAGMA table_info(conversation_summaries)").fetchall()
        if not cols_info:
            return
        table_cols = [c[1] for c in cols_info]

        row_copy = dict(row)
        row_copy["workspace_uris"] = target_workspace_uris
        if target_project_id:
            row_copy["project_id"] = target_project_id
        raw_hex = row_copy.pop("raw_summary_hex", "")
        if "raw_summary" in table_cols:
            row_copy["raw_summary"] = bytes.fromhex(raw_hex) if raw_hex else b""

        insert_cols = [c for c in table_cols if c in row_copy]
        placeholders = ",".join("?" for _ in insert_cols)
        col_list = ",".join(f"`{c}`" for c in insert_cols)
        values = [row_copy[c] for c in insert_cols]

        conn.execute(
            f"INSERT OR REPLACE INTO conversation_summaries ({col_list}) VALUES ({placeholders})",
            values,
        )
        parent_id = str(row_copy.get("parent_conversation_id") or "")
        cid = str(row_copy.get("conversation_id") or "")
        if parent_id and cid:
            has_parents = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_parents'"
            ).fetchone()
            if has_parents:
                conn.execute(
                    "INSERT OR REPLACE INTO conversation_parents (conversation_id, parent_id) VALUES (?, ?)",
                    (cid, parent_id),
                )
        conn.commit()
    finally:
        conn.close()


def import_conversation_dir(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    src_dir: Path,
    local_projects: dict[str, dict[str, Any]],
    dry_run: bool = False,
    parent_map: dict[str, str] | None = None,
    preferred_project_ids: dict[str, str] | None = None,
    deleted_cids: set[str] | None = None,
) -> dict[str, Any]:
    """Import a single unpacked conversation directory (with conversation.db or conversation.db.gz)."""
    meta_file = src_dir / "conv-meta.json"
    if not meta_file.exists():
        return {"conversationId": src_dir.name, "action": "skipped_missing_meta"}
    meta = json.loads(meta_file.read_text(encoding="utf-8"))

    cid = meta["conversationId"]
    canon_pid = meta["canonicalProjectId"]
    row = meta["row"]
    remote_steps = int(row.get("step_count") or 0)
    remote_mtime = str(row.get("last_modified_time") or "")
    pmap = dict(parent_map or {})
    if cid not in pmap and row.get("parent_conversation_id"):
        pmap[cid] = str(row.get("parent_conversation_id") or "")
    root_cid = _resolve_root_cid(cid, pmap) if canon_pid == "_global" else cid
    if deleted_cids and (cid in deleted_cids or root_cid in deleted_cids):
        return {
            "conversationId": cid,
            "rootConversationId": root_cid,
            "action": "skipped_deleted",
            "canonicalProjectId": canon_pid,
        }

    if canon_pid == "_global":
        if not (sync_config.get("modules") or {}).get("globalConversations", True):
            return {"conversationId": cid, "rootConversationId": root_cid, "action": "skipped_global_disabled", "canonicalProjectId": canon_pid}
        excluded_global = {str(x) for x in (sync_config.get("excludedGlobalConversations") or []) if x}
        pending_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
        if root_cid in excluded_global or root_cid in pending_del:
            return {"conversationId": cid, "rootConversationId": root_cid, "action": "skipped_global_excluded", "canonicalProjectId": canon_pid}
        target_ws_uris = ""
        local_proj_path = ""
        target_project_id = str(row.get("project_id") or "outside-of-project")
        project_created = False
    else:
        if not (sync_config.get("modules") or {}).get("conversations", True):
            return {"conversationId": cid, "action": "skipped_project_convs_disabled", "canonicalProjectId": canon_pid}
        excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
        if canon_pid in excluded_projects:
            return {"conversationId": cid, "action": "skipped_project_excluded", "canonicalProjectId": canon_pid}
        if canon_pid not in local_projects:
            return {"conversationId": cid, "action": "skipped_project_not_local", "canonicalProjectId": canon_pid}
        local_proj_path = local_projects[canon_pid]["localPath"]
        target_ws_uris = json.dumps([path_to_file_uri(local_proj_path, sync_config.get("os"))])
        pref_pid = (preferred_project_ids or {}).get(canon_pid) or str(row.get("project_id") or "")
        proj_reg = ensure_local_antigravity_project(
            paths,
            local_proj_path,
            preferred_project_id=pref_pid,
            os_name=sync_config.get("os"),
            dry_run=dry_run,
        )
        target_project_id = str(proj_reg.get("projectId") or row.get("project_id") or "")
        project_created = bool(proj_reg.get("created"))

    existing_ws_uris = ""
    existing_pid = ""
    if paths.conversation_summaries_db.exists():
        conn = sqlite3.connect(f"file:{paths.conversation_summaries_db}?mode=ro", uri=True, timeout=10.0)
        try:
            existing = conn.execute(
                "SELECT step_count, last_modified_time, workspace_uris, project_id FROM conversation_summaries WHERE conversation_id = ?",
                (cid,),
            ).fetchone()
        finally:
            conn.close()
        if existing:
            local_steps = int(existing[0] or 0)
            local_mtime = str(existing[1] or "")
            existing_ws_uris = str(existing[2] or "")
            existing_pid = str(existing[3] or "")
            ws_matches = canon_pid == "_global" or existing_ws_uris == target_ws_uris
            pid_matches = canon_pid == "_global" or not target_project_id or existing_pid == target_project_id
            if local_steps == remote_steps and local_mtime >= remote_mtime and ws_matches and pid_matches:
                return {
                    "conversationId": cid,
                    "rootConversationId": root_cid,
                    "action": "unchanged",
                    "canonicalProjectId": canon_pid,
                    "projectId": target_project_id,
                    "projectCreated": project_created,
                }
            if local_steps > remote_steps and local_mtime > remote_mtime and ws_matches and pid_matches:
                return {
                    "conversationId": cid,
                    "rootConversationId": root_cid,
                    "action": "skipped_local_newer",
                    "canonicalProjectId": canon_pid,
                    "projectId": target_project_id,
                    "projectCreated": project_created,
                    "localSteps": local_steps,
                    "remoteSteps": remote_steps,
                }

    if dry_run:
        return {
            "conversationId": cid,
            "action": "would_import",
            "canonicalProjectId": canon_pid,
            "projectId": target_project_id,
            "projectCreated": project_created,
            "title": row.get("title", ""),
            "stepCount": remote_steps,
        }

    old_norm_paths: set[str] = set()
    target_encoded = ""
    target_colon = ""
    string_replacements: dict[str, str] = {}
    if canon_pid != "_global" and local_proj_path:
        target_encoded = path_to_file_uri(local_proj_path, sync_config.get("os"))
        target_colon = target_encoded.replace("%3A", ":", 1).replace("%3a", ":", 1)
        target_norm = normalize_compare_path(local_proj_path)
        for uri in _parse_ws_uris(str(row.get("workspace_uris") or "")) + _parse_ws_uris(existing_ws_uris):
            dec = file_uri_to_path(uri)
            if dec:
                norm_dec = normalize_compare_path(dec)
                if norm_dec and norm_dec != target_norm:
                    old_norm_paths.add(norm_dec)
        for old_pid in (str(row.get("project_id") or ""), existing_pid):
            if old_pid and old_pid != "outside-of-project" and target_project_id and old_pid != target_project_id:
                string_replacements[old_pid] = target_project_id

    raw_db_src = src_dir / "conversation.db"
    gz_db_src = src_dir / "conversation.db.gz"
    if not raw_db_src.exists() and not gz_db_src.exists():
        return {"conversationId": cid, "action": "skipped_missing_db", "canonicalProjectId": canon_pid}

    paths.conversations_dir.mkdir(parents=True, exist_ok=True)
    conv_dst = paths.conversations_dir / f"{cid}.db"
    tmp_db = conv_dst.with_name(f"{cid}.db.agy-sync.tmp")
    if gz_db_src.exists():
        with gzip.open(gz_db_src, "rb") as src_f, open(tmp_db, "wb") as dst_f:
            shutil.copyfileobj(src_f, dst_f)
    else:
        shutil.copy2(raw_db_src, tmp_db)

    if old_norm_paths or string_replacements:
        _rewrite_conv_db_metadata_uris(
            tmp_db,
            old_norm_paths,
            target_encoded,
            target_colon,
            string_replacements=string_replacements,
        )
    try:
        os.replace(tmp_db, conv_dst)
    except OSError:
        tmp_db.unlink(missing_ok=True)
        return {"conversationId": cid, "action": "skipped_locked", "canonicalProjectId": canon_pid}

    for wal_ext in (".db-wal", ".db-shm"):
        wal_file = paths.conversations_dir / f"{cid}{wal_ext}"
        if wal_file.exists():
            try:
                wal_file.unlink(missing_ok=True)
            except OSError:
                pass

    brain_src = src_dir / "brain"
    if brain_src.exists() and brain_src.is_dir():
        for bf in brain_src.rglob("*"):
            if not bf.is_file():
                continue
            rel = bf.relative_to(brain_src).as_posix()
            dst = safe_join(paths.brain_dir / cid, rel)
            if dst is None:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bf, dst)

    ann_src = src_dir / "annotation.pbtxt"
    if ann_src.exists() and ann_src.is_file():
        paths.annotations_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ann_src, paths.annotations_dir / f"{cid}.pbtxt")

    row_to_store = dict(row)
    raw_hex = str(row_to_store.get("raw_summary_hex") or "")
    if raw_hex and (old_norm_paths or string_replacements):
        try:
            rewritten_raw = _rewrite_protobuf_uris(
                bytes.fromhex(raw_hex),
                old_norm_paths,
                target_encoded,
                target_colon,
                string_replacements=string_replacements,
            )
            row_to_store["raw_summary_hex"] = rewritten_raw.hex()
        except ValueError:
            pass

    _upsert_summary_row(
        paths.conversation_summaries_db,
        row_to_store,
        target_ws_uris,
        target_project_id=target_project_id if canon_pid != "_global" else None,
    )
    return {
        "conversationId": cid,
        "rootConversationId": root_cid,
        "action": "imported",
        "canonicalProjectId": canon_pid,
        "projectId": target_project_id,
        "projectCreated": project_created,
        "title": row.get("title", ""),
        "stepCount": remote_steps,
    }


def import_conversation_archive(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    archive_path: Path,
    local_projects: dict[str, dict[str, Any]],
    dry_run: bool = False,
    parent_map: dict[str, str] | None = None,
    preferred_project_ids: dict[str, str] | None = None,
    deleted_cids: set[str] | None = None,
) -> dict[str, Any]:
    """Import a single conversation .tar.gz if its project exists locally (or is _global)."""
    with tarfile.open(archive_path, "r:gz") as tar, tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        for member in tar.getmembers():
            if not is_safe_tar_member(member) or not member.isfile():
                continue
            dst = safe_join(tmp_root, member.name)
            if dst is None:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src_f, open(dst, "wb") as dst_f:
                shutil.copyfileobj(src_f, dst_f)
        return import_conversation_dir(
            paths,
            sync_config,
            tmp_root,
            local_projects,
            dry_run=dry_run,
            parent_map=parent_map,
            preferred_project_ids=preferred_project_ids,
            deleted_cids=deleted_cids,
        )


def ensure_synced_projects_registered(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    local_projects: dict[str, dict[str, Any]],
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Ensure local project folders with synced conversations are registered in ~/.gemini/config/projects/."""
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    existing_ids = {p["id"] for p in list_antigravity_projects(paths)}
    results: list[dict[str, Any]] = []

    for cid, pinfo in (local_projects or {}).items():
        if cid in excluded_projects:
            continue
        local_path = str(pinfo.get("localPath") or "").strip()
        if not local_path:
            continue
        pref_pid = preferred_project_id_from_summaries(paths, local_path)
        has_convs = int(pinfo.get("conversationCount") or 0) > 0 or bool(pref_pid)
        if not has_convs:
            continue
        reg = ensure_local_antigravity_project(
            paths,
            local_path,
            preferred_project_id=pref_pid,
            os_name=sync_config.get("os"),
            dry_run=dry_run,
        )
        if not reg.get("ok"):
            continue
        target_pid = str(reg.get("projectId") or "")
        remapped = 0
        if not dry_run and target_pid and paths.conversation_summaries_db.exists():
            norm_target = normalize_compare_path(local_path)
            target_encoded = path_to_file_uri(local_path, sync_config.get("os"))
            target_colon = target_encoded.replace("%3A", ":", 1).replace("%3a", ":", 1)
            conn = sqlite3.connect(str(paths.conversation_summaries_db), timeout=10.0)
            try:
                rows = conn.execute(
                    "SELECT conversation_id, project_id, workspace_uris, raw_summary FROM conversation_summaries WHERE project_id != '' AND project_id != 'outside-of-project' AND project_id != ?",
                    (target_pid,),
                ).fetchall()
                updates: list[tuple[str, bytes, str]] = []
                for conv_id, old_pid, ws_raw, raw_sum in rows:
                    old_pid_s = str(old_pid or "")
                    if old_pid_s in existing_ids:
                        continue
                    matches_path = any(
                        file_uri_to_path(u) and normalize_compare_path(file_uri_to_path(u)) == norm_target
                        for u in _parse_ws_uris(str(ws_raw or ""))
                    )
                    if not matches_path:
                        continue
                    new_raw = raw_sum if isinstance(raw_sum, (bytes, bytearray)) else b""
                    if new_raw:
                        new_raw = _rewrite_protobuf_uris(
                            bytes(new_raw),
                            set(),
                            target_encoded,
                            target_colon,
                            string_replacements={old_pid_s: target_pid},
                        )
                    updates.append((target_pid, new_raw, str(conv_id)))
                    conv_db = paths.conversations_dir / f"{conv_id}.db"
                    if conv_db.exists():
                        try:
                            _rewrite_conv_db_metadata_uris(
                                conv_db,
                                set(),
                                target_encoded,
                                target_colon,
                                string_replacements={old_pid_s: target_pid},
                            )
                        except sqlite3.OperationalError:
                            pass
                if updates:
                    conn.executemany(
                        "UPDATE conversation_summaries SET project_id = ?, raw_summary = ? WHERE conversation_id = ?",
                        updates,
                    )
                    conn.commit()
                    remapped = len(updates)
            finally:
                conn.close()
        results.append({
            "canonicalProjectId": cid,
            "localPath": local_path,
            "projectId": target_pid,
            "created": bool(reg.get("created")),
            "remappedCount": remapped,
        })
    return results


def build_global_conversations_view(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_conv_index: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build UI view of root _global (non-project) conversations with local/remote status."""
    if remote_conv_index is None:
        pull_dir = resolve_remote_cache_dir(paths, sync_config)
        idx_file = pull_dir / "conversations-index.json"
        if not idx_file.exists() and pull_dir != paths.staging_pull_dir:
            idx_file = paths.staging_pull_dir / "conversations-index.json"
        if idx_file.exists():
            try:
                remote_conv_index = json.loads(idx_file.read_text(encoding="utf-8"))
            except Exception:
                remote_conv_index = {}
        else:
            remote_conv_index = {}

    deleted_convs = set((remote_conv_index or {}).get("deletedConversations") or {})
    deleted_convs |= set(sync_config.get("deletedConversations") or {})

    local_convs = [c for c in list_local_conversations(paths, sync_config) if c.get("canonicalProjectId") == "_global"]
    remote_convs_map = {
        str(cid): entry
        for cid, entry in ((remote_conv_index or {}).get("conversations") or {}).items()
        if isinstance(entry, dict)
        and (entry.get("canonicalProjectId") or "_global") == "_global"
        and str(cid) not in deleted_convs
    }
    cache_dirs = [resolve_remote_cache_dir(paths, sync_config)]
    if paths.staging_pull_dir not in cache_dirs:
        cache_dirs.append(paths.staging_pull_dir)
    for cdir in cache_dirs:
        gdir = cdir / "conversations" / "_global"
        if not gdir.exists():
            continue
        for meta_f in gdir.glob("*/conv-meta.json"):
            try:
                m = json.loads(meta_f.read_text(encoding="utf-8"))
            except Exception:
                continue
            mcid = str(m.get("conversationId") or meta_f.parent.name)
            if mcid and mcid not in remote_convs_map and mcid not in deleted_convs and (m.get("canonicalProjectId") or "_global") == "_global":
                mrow = m.get("row") or {}
                remote_convs_map[mcid] = {
                    "conversationId": mcid,
                    "canonicalProjectId": "_global",
                    "title": str(mrow.get("title") or ""),
                    "stepCount": int(mrow.get("step_count") or 0),
                    "lastModifiedTime": str(mrow.get("last_modified_time") or ""),
                    "parentConversationId": str(mrow.get("parent_conversation_id") or ""),
                }

    parent_map: dict[str, str] = {}
    for cid, entry in remote_convs_map.items():
        if entry.get("parentConversationId"):
            parent_map[cid] = str(entry["parentConversationId"])
    for c in local_convs:
        if c.get("parentConversationId"):
            parent_map[c["conversationId"]] = str(c["parentConversationId"])

    local_by_cid = {c["conversationId"]: c for c in local_convs}
    all_global_cids = set(local_by_cid.keys()) | set(remote_convs_map.keys())
    subagent_counts: dict[str, int] = {}
    root_cids: set[str] = set()
    for cid in all_global_cids:
        rcid = _resolve_root_cid(cid, parent_map)
        root_cids.add(rcid)
        if cid != rcid:
            subagent_counts[rcid] = subagent_counts.get(rcid, 0) + 1

    selected_set = {str(x) for x in (sync_config.get("selectedGlobalConversations") or []) if x}
    excluded_set = {str(x) for x in (sync_config.get("excludedGlobalConversations") or []) if x}
    pending_del_set = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}

    items: list[dict[str, Any]] = []
    counts = {"total": 0, "selected": 0, "synced": 0, "localOnly": 0, "remoteOnly": 0}
    for rcid in root_cids:
        loc = local_by_cid.get(rcid)
        rem = remote_convs_map.get(rcid)
        in_local = loc is not None
        in_remote = rem is not None
        if in_local and in_remote:
            sync_status = "synced"
            counts["synced"] += 1
        elif in_local:
            sync_status = "local_only"
            counts["localOnly"] += 1
        else:
            sync_status = "remote_only"
            counts["remoteOnly"] += 1

        is_selected = rcid in selected_set and rcid not in excluded_set and rcid not in pending_del_set
        if is_selected:
            counts["selected"] += 1
        counts["total"] += 1

        title = str((loc or {}).get("title") or (rem or {}).get("title") or "").strip()
        loc_steps = int((loc or {}).get("stepCount") or 0)
        rem_steps = int((rem or {}).get("stepCount") or 0)
        loc_mtime = str((loc or {}).get("lastModifiedTime") or "")
        rem_mtime = str((rem or {}).get("lastModifiedTime") or "")
        items.append({
            "conversationId": rcid,
            "title": title,
            "stepCount": max(loc_steps, rem_steps),
            "lastModifiedTime": max(loc_mtime, rem_mtime),
            "subagentCount": subagent_counts.get(rcid, 0),
            "inLocal": in_local,
            "inRemote": in_remote,
            "selected": is_selected,
            "excluded": rcid in excluded_set,
            "pendingRemoteDelete": rcid in pending_del_set,
            "syncStatus": sync_status,
        })

    items.sort(key=lambda x: (x.get("lastModifiedTime") or "", x["conversationId"]), reverse=True)
    pending_del_items = [
        {"conversationId": it["conversationId"], "title": it["title"]}
        for it in items
        if it["pendingRemoteDelete"]
    ]
    for cid in sorted(pending_del_set):
        if cid not in root_cids:
            pending_del_items.append({"conversationId": cid, "title": ""})

    return {
        "enabled": bool((sync_config.get("modules") or {}).get("globalConversations", True)),
        "counts": counts,
        "conversations": items,
        "pendingRemoteDeletes": pending_del_items,
    }
