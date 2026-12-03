"""Automatic pre-sync local snapshot backup and one-step rollback."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .paths import SyncPaths, safe_join

MAX_SNAPSHOTS = 3


def _backup_sqlite(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(str(dst), timeout=10.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


def create_snapshot(
    paths: SyncPaths,
    label: str,
    target_paths: Iterable[Path] = (),
    include_summaries_db: bool = False,
) -> str:
    """Snapshot specified existing files under PLUGIN_DATA/snapshots/<id>/."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe_label = "".join(c if c.isalnum() or c in "-_" else "-" for c in label).strip("-") or "sync"
    base_id = f"{ts}-{safe_label}"
    snap_id = base_id
    snap_dir = paths.snapshots_dir / snap_id
    suffix = 2
    while snap_dir.exists():
        snap_id = f"{base_id}-{suffix}"
        snap_dir = paths.snapshots_dir / snap_id
        suffix += 1
    files_dir = snap_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    recorded: list[dict[str, Any]] = []
    seen: set[Path] = set()
    for target in target_paths:
        resolved = target.resolve()
        if resolved in seen or not resolved.exists() or not resolved.is_file():
            continue
        seen.add(resolved)
        try:
            rel = resolved.relative_to(paths.home_dir.resolve())
        except ValueError:
            continue
        dst = files_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(resolved, dst)
        recorded.append({"rel": rel.as_posix(), "existed": True})

    if include_summaries_db and paths.conversation_summaries_db.exists():
        db_dst = snap_dir / "conversation_summaries.db"
        try:
            _backup_sqlite(paths.conversation_summaries_db, db_dst)
            recorded.append({"rel": "antigravity/conversation_summaries.db", "sqliteBackup": True})
        except Exception:
            pass

    meta = {
        "snapshotId": snap_id,
        "createdAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "label": label,
        "homeDir": str(paths.home_dir),
        "fileCount": len(recorded),
        "files": recorded,
    }
    (snap_dir / "snapshot-meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _prune_old_snapshots(paths.snapshots_dir)
    return snap_id


def _prune_old_snapshots(snapshots_dir: Path, keep: int = MAX_SNAPSHOTS) -> None:
    if not snapshots_dir.exists():
        return
    snaps = sorted([p for p in snapshots_dir.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)
    for old in snaps[keep:]:
        shutil.rmtree(old, ignore_errors=True)


def list_snapshots(paths: SyncPaths) -> list[dict[str, Any]]:
    if not paths.snapshots_dir.exists():
        return []
    _prune_old_snapshots(paths.snapshots_dir, keep=MAX_SNAPSHOTS)
    out: list[dict[str, Any]] = []
    for p in sorted(paths.snapshots_dir.iterdir(), key=lambda x: x.name, reverse=True):
        if not p.is_dir():
            continue
        meta_file = p / "snapshot-meta.json"
        if meta_file.exists():
            try:
                out.append(json.loads(meta_file.read_text(encoding="utf-8")))
                continue
            except Exception:
                pass
        out.append({"snapshotId": p.name, "createdAt": "", "fileCount": 0})
    return out


def rollback_snapshot(paths: SyncPaths, snapshot_id: str) -> dict[str, Any]:
    clean_id = str(snapshot_id or "").strip()
    if not clean_id or "/" in clean_id or "\\" in clean_id or ".." in clean_id:
        return {"ok": False, "error": f"Invalid snapshot ID: {snapshot_id}"}
    snap_dir = safe_join(paths.snapshots_dir, clean_id)
    if snap_dir is None or not snap_dir.exists():
        return {"ok": False, "error": f"Snapshot not found: {snapshot_id}"}

    meta_file = snap_dir / "snapshot-meta.json"
    if not meta_file.exists():
        return {"ok": False, "error": f"Snapshot metadata missing: {snapshot_id}"}

    restored: list[str] = []
    files_dir = snap_dir / "files"
    if files_dir.exists():
        for src in files_dir.rglob("*"):
            if not src.is_file():
                continue
            rel = src.relative_to(files_dir)
            dst = paths.home_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(f"{dst.name}.{os.getpid()}.agy-sync.tmp")
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            restored.append(rel.as_posix())

    db_bak = snap_dir / "conversation_summaries.db"
    if db_bak.exists():
        _backup_sqlite(db_bak, paths.conversation_summaries_db)
        restored.append("antigravity/conversation_summaries.db")

    return {"ok": True, "snapshotId": snapshot_id, "restoredCount": len(restored), "restored": restored}
