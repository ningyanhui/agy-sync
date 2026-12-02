"""Detached background worker for gdrive-api and drive-folder sync (no conversation needed)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.bundle_sync import apply_pull, plan_pull, prepare_push  # noqa: E402
from agy_sync.config_store import load_sync_config, utc_now_iso  # noqa: E402
from agy_sync.gdrive_api import run_direct_gdrive_sync  # noqa: E402
from agy_sync.paths import SyncPaths  # noqa: E402
from agy_sync.progress import update_progress  # noqa: E402


def run_worker(paths: SyncPaths, transport_override: str = "") -> int:
    cfg = load_sync_config(paths)
    transport = transport_override or str(cfg.get("transport") or "gdrive-api")
    now = utc_now_iso()
    update_progress(
        paths,
        running=True,
        transport=transport,
        stage="connect_remote",
        percent=5,
        detail="Starting background sync...",
        started_at=now,
        finished_at="",
        summary=None,
        error=None,
        pid=os.getpid(),
    )

    try:
        if transport == "gdrive-api":
            res = run_direct_gdrive_sync(paths, cfg)
        elif transport == "drive-folder":
            folder = (cfg.get("driveFolderPath") or "").strip()
            if not folder:
                raise RuntimeError("Drive folder path is not configured.")
            update_progress(
                paths,
                stage="connect_remote",
                percent=15,
                detail="Checking mirrored Drive folder...",
            )
            plan = plan_pull(paths, cfg)
            pull_res = None
            if plan.get("ok"):
                update_progress(
                    paths,
                    stage="apply_pull",
                    percent=45,
                    detail="Applying updates from Drive folder...",
                )
                pull_res = apply_pull(paths, cfg, dry_run=False, auto_install_deps=True)
                cfg = load_sync_config(paths)
            update_progress(
                paths,
                stage="pack_push",
                percent=70,
                detail="Copying local changes to Drive folder...",
            )
            push_res = prepare_push(paths, cfg)
            res = {"ok": True, "mode": "drive-folder", "pull": pull_res, "push": push_res}
        else:
            raise RuntimeError(f"Unsupported background transport: {transport}")

        update_progress(
            paths,
            running=False,
            stage="done",
            percent=100,
            detail="Sync completed.",
            finished_at=utc_now_iso(),
            summary=res,
            error=None,
            pid=None,
        )
        return 0
    except Exception as exc:
        update_progress(
            paths,
            running=False,
            stage="error",
            detail=str(exc),
            finished_at=utc_now_iso(),
            error=str(exc),
            pid=None,
        )
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="agy-sync detached background worker")
    parser.add_argument("--home-dir", default="", help="Override home directory")
    parser.add_argument("--plugin-data-dir", default="", help="Override plugin data directory")
    parser.add_argument("--transport", default="", help="Override transport")
    args = parser.parse_args()

    paths = SyncPaths.discover(
        home_dir=args.home_dir or None,
        plugin_data_dir=args.plugin_data_dir or None,
    )
    return run_worker(paths, transport_override=args.transport)


if __name__ == "__main__":
    raise SystemExit(main())
