"""Fast SessionStart hook (<150ms) that checks sync toggle, interval, and local changes."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.config_store import load_sync_config, utc_now_iso  # noqa: E402
from agy_sync.git_transport import has_remote_git_changes  # noqa: E402
from agy_sync.paths import SyncPaths  # noqa: E402
from agy_sync.progress import read_progress, update_progress  # noqa: E402
from agy_sync.reconcile import excluded_items_to_ignore_patterns  # noqa: E402
from agy_sync.secrets_filter import is_excluded  # noqa: E402


def _minutes_since(iso_str: str) -> float | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).total_seconds() / 60.0
    except Exception:
        return None


def _has_fast_local_changes(paths: SyncPaths, cfg: dict[str, Any]) -> bool:
    last_ts_str = cfg.get("lastPushAt") or cfg.get("lastPullAt") or ""
    if not last_ts_str:
        return True
    try:
        last_epoch = datetime.fromisoformat(last_ts_str.replace("Z", "+00:00")).timestamp()
    except Exception:
        return True

    ignores = list(cfg.get("ignorePatterns") or [])
    ignores.extend(excluded_items_to_ignore_patterns(cfg.get("excludedItems")))
    modules = cfg.get("modules") or {}

    if modules.get("config", True):
        for fpath in (
            paths.config_json_path,
            paths.settings_json_path,
            paths.config_dir / "hooks.json",
            paths.config_dir / "mcp_config.json",
        ):
            if fpath.exists() and fpath.stat().st_mtime > last_epoch + 1.0:
                return True

    if modules.get("conversations", True) or modules.get("globalConversations", True):
        wal_path = paths.conversation_summaries_db.with_name(paths.conversation_summaries_db.name + "-wal")
        for db_p in (paths.conversation_summaries_db, wal_path):
            if db_p.exists() and db_p.stat().st_mtime > last_epoch + 1.0:
                return True

    roots: list[tuple[Path, str]] = []
    if modules.get("config", True):
        roots.append((paths.config_dir / "rules", "config/rules"))
        roots.append((paths.config_dir / "skills", "config/skills"))
    if modules.get("agentsSkills", True):
        roots.append((paths.agents_dir / "skills", "agents/skills"))
    if modules.get("plugins", True):
        roots.append((paths.config_dir / "plugins", "config/plugins"))
    if modules.get("memories", True):
        roots.append((paths.mempalace_dir, "mempalace"))
        roots.append((paths.gemini_dir / "memories", "gemini/memories"))

    for root, prefix in roots:
        if not root.exists():
            continue
        for f in root.rglob("*"):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            if prefix == "config/plugins" and (rel == "agy-sync" or rel.startswith("agy-sync/")):
                continue
            excluded, _ = is_excluded(f"{prefix}/{rel}", ignores)
            if not excluded and f.stat().st_mtime > last_epoch + 1.0:
                return True
    return False


def evaluate_session_start(paths: SyncPaths | None = None) -> dict[str, Any]:
    paths = paths or SyncPaths.discover()
    cfg = load_sync_config(paths)
    if not cfg.get("syncEnabled") or not cfg.get("autoSyncEnabled", True):
        return {}

    interval = int(cfg.get("pullIntervalMinutes") or 30)
    mins_pull = _minutes_since(cfg.get("lastPullAt", ""))
    pull_due = mins_pull is None or mins_pull >= interval
    local_dirty = _has_fast_local_changes(paths, cfg)

    if not pull_due and not local_dirty:
        return {}

    transport = str(cfg.get("transport") or "gdrive-cli")
    drive_folder = str(cfg.get("driveFolderPath") or "").strip()
    git_repo_url = str(cfg.get("gitRepoUrl") or "").strip()
    bg_ready = (transport == "git-repo" and bool(git_repo_url)) or (
        transport == "drive-folder" and bool(drive_folder)
    )
    if bg_ready:
        if transport == "git-repo" and not local_dirty:
            rem_changed, _ = has_remote_git_changes(paths, cfg)
            if not rem_changed:
                return {}
        if not read_progress(paths).get("running"):
            update_progress(
                paths,
                running=True,
                transport=transport,
                stage="connect_remote",
                percent=5,
                detail="Auto-syncing in background...",
                started_at=utc_now_iso(),
                finished_at="",
                summary=None,
                error=None,
                pid=None,
            )
            worker = SCRIPTS_DIR / "sync_worker.py"
            popen_kwargs: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = (
                    subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
                )
            else:
                popen_kwargs["start_new_session"] = True
            proc = subprocess.Popen(
                [
                    sys.executable,
                    str(worker),
                    "--home-dir",
                    str(paths.home_dir),
                    "--plugin-data-dir",
                    str(paths.plugin_data_dir),
                    "--transport",
                    transport,
                ],
                **popen_kwargs,
            )
            update_progress(paths, pid=proc.pid)
        return {}

    reasons: list[str] = []
    if pull_due:
        reasons.append("pull overdue" if mins_pull is not None else "never pulled on this device")
    if local_dirty:
        reasons.append("local config/skill changes detected since last sync")

    target_label = "the private Git repository" if transport == "git-repo" else "Google Drive"
    msg = (
        f"[agy-sync] Multi-device sync is ON ({', '.join(reasons)}). "
        f"Use the `agy-sync` skill and `agy_sync_*` MCP tools to sync with {target_label} when ready or if the user asks."
    )
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": msg,
                }
            }
        ]
    }


def main() -> int:
    try:
        # Drain stdin without blocking
        _ = sys.stdin.read()
        out = evaluate_session_start()
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    except Exception:
        sys.stdout.write("{}\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
