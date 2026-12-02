"""Conditional per-project conversation export and import using SQLite online backup."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from .paths import SyncPaths, file_uri_to_path, is_safe_tar_member, path_to_file_uri, safe_join
from .project_matcher import inspect_local_project
from .secrets_filter import is_excluded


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


def list_local_conversations(paths: SyncPaths, sync_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Read conversation_summaries.db (read-only) and attach canonical project IDs."""
    db_path = paths.conversation_summaries_db
    if not db_path.exists():
        return []

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM conversation_summaries").fetchall()]
    finally:
        conn.close()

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
) -> dict[str, Any]:
    """Export changed conversations into per-conversation .tar.gz archives and return index."""
    staging_conv_dir.mkdir(parents=True, exist_ok=True)
    convs = list_local_conversations(paths, sync_config)
    user_ignores = sync_config.get("ignorePatterns") or []
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    prev_hashes: dict[str, str] = sync_config.get("lastSyncedHashes") or {}

    index_entries: dict[str, Any] = {}
    exported_files: list[dict[str, str]] = []

    for item in convs:
        cid = item["conversationId"]
        canon_pid = item["canonicalProjectId"]
        if canon_pid == "_global" and not include_global:
            continue
        if canon_pid != "_global":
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


def _upsert_summary_row(db_path: Path, row: dict[str, Any], target_workspace_uris: str) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        cols_info = conn.execute("PRAGMA table_info(conversation_summaries)").fetchall()
        if not cols_info:
            return
        table_cols = [c[1] for c in cols_info]

        row_copy = dict(row)
        row_copy["workspace_uris"] = target_workspace_uris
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


def import_conversation_archive(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    archive_path: Path,
    local_projects: dict[str, dict[str, Any]],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Import a single conversation .tar.gz if its project exists locally (or is _global)."""
    with tarfile.open(archive_path, "r:gz") as tar:
        meta_member = tar.getmember("conv-meta.json")
        meta = json.loads(tar.extractfile(meta_member).read().decode("utf-8"))

        cid = meta["conversationId"]
        canon_pid = meta["canonicalProjectId"]
        row = meta["row"]
        remote_steps = int(row.get("step_count") or 0)
        remote_mtime = str(row.get("last_modified_time") or "")

        if canon_pid == "_global":
            if not (sync_config.get("modules") or {}).get("globalConversations", True):
                return {"conversationId": cid, "action": "skipped_global_disabled", "canonicalProjectId": canon_pid}
            target_ws_uris = ""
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

        # Check existing local conversation state
        if paths.conversation_summaries_db.exists():
            conn = sqlite3.connect(f"file:{paths.conversation_summaries_db}?mode=ro", uri=True)
            try:
                existing = conn.execute(
                    "SELECT step_count, last_modified_time FROM conversation_summaries WHERE conversation_id = ?",
                    (cid,),
                ).fetchone()
            finally:
                conn.close()
            if existing:
                local_steps, local_mtime = int(existing[0] or 0), str(existing[1] or "")
                if local_steps == remote_steps and local_mtime >= remote_mtime:
                    return {"conversationId": cid, "action": "unchanged", "canonicalProjectId": canon_pid}
                if local_steps > remote_steps and local_mtime > remote_mtime:
                    return {
                        "conversationId": cid,
                        "action": "skipped_local_newer",
                        "canonicalProjectId": canon_pid,
                        "localSteps": local_steps,
                        "remoteSteps": remote_steps,
                    }

        if dry_run:
            return {
                "conversationId": cid,
                "action": "would_import",
                "canonicalProjectId": canon_pid,
                "title": row.get("title", ""),
                "stepCount": remote_steps,
            }

        # Apply files atomically (gracefully skip if conversation DB is actively locked on Windows)
        paths.conversations_dir.mkdir(parents=True, exist_ok=True)
        conv_dst = paths.conversations_dir / f"{cid}.db"
        conv_member = tar.getmember("conversation.db")
        tmp_db = conv_dst.with_name(f"{cid}.db.agy-sync.tmp")
        with tar.extractfile(conv_member) as src_f, open(tmp_db, "wb") as dst_f:
            shutil.copyfileobj(src_f, dst_f)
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

        for member in tar.getmembers():
            if not is_safe_tar_member(member):
                continue
            if member.name.startswith("brain/"):
                rel = member.name[len("brain/"):]
                dst = safe_join(paths.brain_dir / cid, rel)
                if dst is None:
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src_f, open(dst, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)
            elif member.name == "annotation.pbtxt":
                paths.annotations_dir.mkdir(parents=True, exist_ok=True)
                dst = paths.annotations_dir / f"{cid}.pbtxt"
                with tar.extractfile(member) as src_f, open(dst, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)

        _upsert_summary_row(paths.conversation_summaries_db, row, target_ws_uris)
        return {
            "conversationId": cid,
            "action": "imported",
            "canonicalProjectId": canon_pid,
            "title": row.get("title", ""),
            "stepCount": remote_steps,
        }
