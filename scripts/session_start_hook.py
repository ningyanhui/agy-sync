"""Fast SessionStart hook (<150ms) that checks sync toggle, interval, and local changes."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.config_store import load_sync_config  # noqa: E402
from agy_sync.paths import SyncPaths  # noqa: E402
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

    ignores = cfg.get("ignorePatterns") or []
    roots = [
        (paths.config_dir / "rules", "config/rules"),
        (paths.config_dir / "skills", "config/skills"),
        (paths.agents_dir / "skills", "agents/skills"),
    ]
    for fpath in (paths.config_json_path, paths.settings_json_path, paths.config_dir / "hooks.json", paths.config_dir / "mcp_config.json"):
        if fpath.exists() and fpath.stat().st_mtime > last_epoch + 1.0:
            return True
    for root, prefix in roots:
        if not root.exists():
            continue
        for f in root.rglob("*"):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            excluded, _ = is_excluded(f"{prefix}/{rel}", ignores)
            if not excluded and f.stat().st_mtime > last_epoch + 1.0:
                return True
    return False


def evaluate_session_start(paths: SyncPaths | None = None) -> dict[str, Any]:
    paths = paths or SyncPaths.discover()
    cfg = load_sync_config(paths)
    if not cfg.get("syncEnabled"):
        return {}

    interval = int(cfg.get("pullIntervalMinutes") or 30)
    mins_pull = _minutes_since(cfg.get("lastPullAt", ""))
    pull_due = mins_pull is None or mins_pull >= interval
    local_dirty = _has_fast_local_changes(paths, cfg)

    if not pull_due and not local_dirty:
        return {}

    reasons: list[str] = []
    if pull_due:
        reasons.append("pull overdue" if mins_pull is not None else "never pulled on this device")
    if local_dirty:
        reasons.append("local config/skill changes detected since last sync")

    msg = (
        f"[agy-sync] Multi-device sync is ON ({', '.join(reasons)}). "
        "Use the `agy-sync` skill and `agy_sync_*` MCP tools to sync with Google Drive when ready or if the user asks."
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
