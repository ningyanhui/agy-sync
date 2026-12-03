"""Single-shot JSON CLI bridge invoked by the Sidecar Web UI backend."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agy_sync.bundle_sync import apply_pull, diff_pending_local_changes, prepare_push, scan_local_state  # noqa: E402
from agy_sync.config_store import load_sync_config, save_sync_config, utc_now_iso  # noqa: E402
from agy_sync.conv_sync import build_global_conversations_view  # noqa: E402
from agy_sync.deps_provisioner import check_dependencies, install_dependencies  # noqa: E402
from agy_sync.git_transport import create_private_github_repo, has_remote_git_changes  # noqa: E402
from agy_sync.paths import SyncPaths, resolve_remote_cache_dir  # noqa: E402
from agy_sync.progress import clear_progress, read_progress, update_progress  # noqa: E402
from agy_sync.project_matcher import (  # noqa: E402
    build_projects_view,
    discover_local_projects,
    ensure_local_antigravity_project,
    inspect_local_project,
    preferred_project_id_from_summaries,
)
from agy_sync.reconcile import (  # noqa: E402
    cancel_pending_device_removal,
    cancel_pending_remote_delete,
    diff_reconcile_item,
    list_connected_devices,
    queue_remote_device_removal,
    queue_remote_item_delete,
    reconcile_inventory,
    resolve_item_conflict,
    resolve_remote_deletion,
    toggle_item_exclusion,
)
from agy_sync.secrets_sync import (  # noqa: E402
    add_custom_secret_env,
    add_custom_secret_file,
    build_secrets_view,
    remove_custom_secret_file,
    save_secrets_passphrase,
    toggle_secret_env,
    toggle_secret_file,
)
from agy_sync.snapshots import list_snapshots, rollback_snapshot  # noqa: E402
from agy_sync.progress import is_sync_locked  # noqa: E402


def _load_remote_deps_manifest(paths: SyncPaths, cfg: dict[str, Any]) -> dict[str, Any] | None:
    pull_dir = resolve_remote_cache_dir(paths, cfg)
    mf = pull_dir / "sync-meta.json"
    if not mf.exists() and pull_dir != paths.staging_pull_dir:
        mf = paths.staging_pull_dir / "sync-meta.json"
    if not mf.exists():
        return None
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
        dep = data.get("dependenciesManifest") if isinstance(data, dict) else None
        return dep if isinstance(dep, dict) else None
    except Exception:
        return None


def _build_state(paths: SyncPaths) -> dict[str, Any]:
    cfg = load_sync_config(paths)
    status = scan_local_state(paths, cfg)
    reconciliation = reconcile_inventory(paths, cfg)
    deps = check_dependencies(paths, manifest=_load_remote_deps_manifest(paths, cfg))
    snapshots = list_snapshots(paths)
    return {
        "ok": True,
        "status": status,
        "config": cfg,
        "progress": read_progress(paths),
        "devices": list_connected_devices(paths, cfg),
        "reconciliation": reconciliation,
        "secretsView": build_secrets_view(paths, cfg),
        "projects": status.get("localProjects", []),
        "projectsView": build_projects_view(paths, cfg),
        "globalConversationsView": build_global_conversations_view(paths, cfg),
        "dependencies": deps,
        "snapshots": snapshots,
    }


def _can_run_background_sync(paths: SyncPaths, cfg: dict[str, Any]) -> tuple[bool, str]:
    transport = str(cfg.get("transport") or "gdrive-cli")
    drive_folder = str(cfg.get("driveFolderPath") or "").strip()
    git_repo_url = str(cfg.get("gitRepoUrl") or "").strip()
    if transport == "git-repo":
        if not git_repo_url:
            return False, "Private Git repository URL is not configured."
        return True, transport
    if transport == "drive-folder":
        if not drive_folder:
            return False, "Drive folder path is not configured."
        return True, transport
    return False, "gdrive-cli requires background mode switch"


def _spawn_background_sync(
    paths: SyncPaths,
    transport: str,
    detail: str = "Starting background sync...",
    direction: str = "both",
    modules: list[str] | None = None,
    compact: bool = False,
) -> dict[str, Any]:
    update_progress(
        paths,
        running=True,
        transport=transport,
        stage="connect_remote",
        percent=5,
        detail=detail,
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
    cmd = [
        sys.executable,
        str(worker),
        "--home-dir",
        str(paths.home_dir),
        "--plugin-data-dir",
        str(paths.plugin_data_dir),
        "--transport",
        transport,
        "--direction",
        direction if direction in ("both", "pull", "push") else "both",
    ]
    if modules:
        cmd.extend(["--modules", ",".join(str(m) for m in modules if m)])
    if compact:
        cmd.append("--compact")
    proc = subprocess.Popen(cmd, **popen_kwargs)
    return update_progress(paths, pid=proc.pid)


def _trigger_sync_conversation(prompt: str) -> dict[str, Any]:
    """Start a dedicated Antigravity sync conversation via local ConversationService."""
    addr = (os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
    csrf = (os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "").strip()
    if not addr or not csrf:
        return {"triggered": False, "error": "ANTIGRAVITY_LS_ADDRESS or ANTIGRAVITY_CSRF_TOKEN not set"}

    url = f"http://{addr}/product.v1.ConversationService/CreateConversation"
    payload = json.dumps({
        "title": "Antigravity Sync",
        "model": "flash",
        "tags": ["agy-sync"],
        "prompt": [{"text": prompt}],
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-codeium-csrf-token": csrf,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
        conv = data.get("conversation") if isinstance(data, dict) else {}
        conv_id = ""
        if isinstance(conv, dict):
            conv_id = str(conv.get("conversationId") or conv.get("id") or "")
        return {"triggered": True, "conversationId": conv_id}
    except Exception as exc:
        return {"triggered": False, "error": str(exc)}


def _item_bucket(key: str) -> str:
    if key.startswith(("agents-skill:", "config-skill:")):
        return "skills"
    if key.startswith(("custom-plugin:", "marketplace-plugin:")):
        return "plugins"
    return "rules"


def _apply_config_op(cfg: dict[str, Any], action: str, args: dict[str, Any]) -> bool:
    """Apply a single config toggle/update op in memory on cfg without saving or scanning."""
    if action == "configure":
        for key in (
            "syncEnabled",
            "autoSyncEnabled",
            "transport",
            "driveFolderPath",
            "gitRepoUrl",
            "gitBranch",
            "gitProxyUrl",
            "driveRootFolderId",
            "driveRootName",
            "gdriveAccount",
            "pullIntervalMinutes",
            "uiLanguage",
            "ignorePatterns",
        ):
            if key in args and args[key] is not None:
                cfg[key] = args[key]
        if "modules" in args and isinstance(args["modules"], dict):
            mods = dict(cfg.get("modules") or {})
            for mk, mv in args["modules"].items():
                mods[mk] = bool(mv)
            cfg["modules"] = mods
        return True

    if action == "toggle_item":
        key = str(args.get("itemKey") or "").strip()
        if not key:
            return False
        excluded = bool(args.get("excluded", False))
        exc = dict(cfg.get("excludedItems") or {"skills": [], "plugins": [], "rules": []})
        bucket = _item_bucket(key)
        cur = list(exc.get(bucket) or [])
        if excluded and key not in cur:
            cur.append(key)
        elif not excluded and key in cur:
            cur.remove(key)
        exc[bucket] = sorted(set(cur))
        cfg["excludedItems"] = exc
        return True

    if action == "toggle_items_batch":
        keys = [str(k) for k in (args.get("itemKeys") or []) if k]
        excluded = bool(args.get("excluded", False))
        exc = dict(cfg.get("excludedItems") or {"skills": [], "plugins": [], "rules": []})
        for key in keys:
            bucket = _item_bucket(key)
            cur = list(exc.get(bucket) or [])
            if excluded and key not in cur:
                cur.append(key)
            elif not excluded and key in cur:
                cur.remove(key)
            exc[bucket] = sorted(set(cur))
        cfg["excludedItems"] = exc
        return True

    if action == "toggle_project":
        cid = str(args.get("canonicalProjectId") or "").strip()
        if not cid:
            return False
        excluded = bool(args.get("excluded", False))
        exc = list(cfg.get("excludedProjects") or [])
        if excluded and cid not in exc:
            exc.append(cid)
        elif not excluded and cid in exc:
            exc.remove(cid)
        cfg["excludedProjects"] = sorted(set(exc))
        return True

    if action == "toggle_global_conversation":
        cid = str(args.get("conversationId") or "").strip()
        if not cid:
            return False
        selected = bool(args.get("selected", True))
        sel = {str(x) for x in (cfg.get("selectedGlobalConversations") or []) if x}
        exc = {str(x) for x in (cfg.get("excludedGlobalConversations") or []) if x}
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        if selected:
            sel.add(cid)
            exc.discard(cid)
            pdel.discard(cid)
        else:
            sel.discard(cid)
            exc.add(cid)
        cfg["selectedGlobalConversations"] = sorted(sel)
        cfg["excludedGlobalConversations"] = sorted(exc)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        return True

    if action == "toggle_global_conversations_batch":
        cids = [str(x).strip() for x in (args.get("conversationIds") or []) if str(x).strip()]
        selected = bool(args.get("selected", True))
        sel = {str(x) for x in (cfg.get("selectedGlobalConversations") or []) if x}
        exc = {str(x) for x in (cfg.get("excludedGlobalConversations") or []) if x}
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        for cid in cids:
            if selected:
                sel.add(cid)
                exc.discard(cid)
                pdel.discard(cid)
            else:
                sel.discard(cid)
                exc.add(cid)
        cfg["selectedGlobalConversations"] = sorted(sel)
        cfg["excludedGlobalConversations"] = sorted(exc)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        return True

    if action == "toggle_secret_file":
        fid = str(args.get("fileId") or "").strip()
        if not fid:
            return False
        allowed = bool(args.get("allowed", False))
        sec = dict(cfg.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
        cur = set(str(x) for x in (sec.get("allowedFiles") or []) if x)
        if allowed:
            cur.add(fid)
        else:
            cur.discard(fid)
        sec["allowedFiles"] = sorted(cur)
        cfg["secrets"] = sec
        return True

    if action == "toggle_secret_env":
        name = str(args.get("name") or "").strip()
        if not name:
            return False
        allowed = bool(args.get("allowed", False))
        sec = dict(cfg.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
        cur = set(str(x) for x in (sec.get("allowedEnvVars") or []) if x)
        if allowed:
            cur.add(name)
        else:
            cur.discard(name)
        sec["allowedEnvVars"] = sorted(cur)
        cfg["secrets"] = sec
        return True

    return False


def dispatch(action: str, args: dict[str, Any], paths: SyncPaths | None = None) -> dict[str, Any]:
    paths = paths or SyncPaths.discover()
    cfg = load_sync_config(paths)

    if action == "state":
        return _build_state(paths)

    if action == "batch_actions":
        ops = args.get("ops") or []
        if not isinstance(ops, list):
            return {"ok": False, "error": "ops must be a list"}
        applied = 0
        for op in ops:
            if isinstance(op, dict):
                op_action = str(op.get("action") or "")
                op_payload = op.get("payload") if isinstance(op.get("payload"), dict) else {}
                if _apply_config_op(cfg, op_action, op_payload):
                    applied += 1
        save_sync_config(paths, cfg)
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "appliedCount": applied}
        return state

    if action == "configure":
        for key in (
            "syncEnabled",
            "autoSyncEnabled",
            "transport",
            "driveFolderPath",
            "gitRepoUrl",
            "gitBranch",
            "gitProxyUrl",
            "driveRootFolderId",
            "driveRootName",
            "gdriveAccount",
            "pullIntervalMinutes",
            "uiLanguage",
            "ignorePatterns",
        ):
            if key in args and args[key] is not None:
                cfg[key] = args[key]
        if "modules" in args and isinstance(args["modules"], dict):
            mods = dict(cfg.get("modules") or {})
            for mk, mv in args["modules"].items():
                mods[mk] = bool(mv)
            cfg["modules"] = mods
        save_sync_config(paths, cfg)
        return _build_state(paths)

    if action == "toggle_item":
        res = toggle_item_exclusion(
            paths,
            cfg,
            str(args.get("itemKey") or ""),
            bool(args.get("excluded", False)),
        )
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "toggle_items_batch":
        keys = [str(k) for k in (args.get("itemKeys") or []) if k]
        excluded = bool(args.get("excluded", False))
        exc = dict(cfg.get("excludedItems") or {"skills": [], "plugins": [], "rules": []})
        for key in keys:
            bucket = (
                "skills" if key.startswith(("agents-skill:", "config-skill:"))
                else ("plugins" if key.startswith(("custom-plugin:", "marketplace-plugin:")) else "rules")
            )
            cur = list(exc.get(bucket) or [])
            if excluded and key not in cur:
                cur.append(key)
            elif not excluded and key in cur:
                cur.remove(key)
            exc[bucket] = sorted(set(cur))
        cfg["excludedItems"] = exc
        save_sync_config(paths, cfg)
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "updatedCount": len(keys), "excluded": excluded}
        return state

    if action == "resolve_item":
        item_key = str(args.get("itemKey") or "")
        kind = str(args.get("kind") or "")
        choice = str(args.get("action") or "")
        if kind == "deletion":
            res = resolve_remote_deletion(paths, cfg, item_key, choice)
        elif kind == "conflict":
            res = resolve_item_conflict(paths, cfg, item_key, choice)
        else:
            res = {"ok": False, "error": f"Unknown resolve kind: {kind}"}
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "bind_project":
        local_path = str(args.get("localPath") or "").strip()
        cid = str(args.get("canonicalProjectId") or "").strip()
        if not local_path:
            return {"ok": False, "error": "localPath is required"}
        p = Path(local_path).expanduser()
        if not p.exists() or not p.is_dir():
            return {"ok": False, "error": f"Directory does not exist: {local_path}"}
        if not cid:
            cid = inspect_local_project(p)["canonicalId"]
        bindings = dict(cfg.get("projectBindings") or {})
        bindings[cid] = str(p)
        cfg["projectBindings"] = bindings
        save_sync_config(paths, cfg)
        reg = ensure_local_antigravity_project(
            paths,
            p,
            preferred_project_id=preferred_project_id_from_summaries(paths, p),
            os_name=cfg.get("os"),
        )
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "canonicalProjectId": cid, "localPath": str(p), "registeredProject": reg}
        return state

    if action == "unbind_project":
        cid = str(args.get("canonicalProjectId") or "").strip()
        bindings = dict(cfg.get("projectBindings") or {})
        bindings.pop(cid, None)
        cfg["projectBindings"] = bindings
        save_sync_config(paths, cfg)
        return _build_state(paths)

    if action == "add_project_root":
        root_path = str(args.get("localPath") or "").strip()
        p = Path(root_path).expanduser()
        if not root_path or not p.exists() or not p.is_dir():
            return {"ok": False, "error": f"Directory does not exist: {root_path}"}
        roots = list(cfg.get("knownProjectRoots") or [])
        if str(p) not in roots:
            roots.append(str(p))
        cfg["knownProjectRoots"] = roots
        save_sync_config(paths, cfg)
        return _build_state(paths)

    if action == "remove_project_root":
        root_path = str(args.get("localPath") or "").strip()
        cfg["knownProjectRoots"] = [r for r in (cfg.get("knownProjectRoots") or []) if r != root_path]
        save_sync_config(paths, cfg)
        return _build_state(paths)

    if action == "toggle_project":
        cid = str(args.get("canonicalProjectId") or "").strip()
        excluded = bool(args.get("excluded", False))
        exc = list(cfg.get("excludedProjects") or [])
        if excluded and cid and cid not in exc:
            exc.append(cid)
        elif not excluded and cid in exc:
            exc.remove(cid)
        cfg["excludedProjects"] = sorted(set(exc))
        save_sync_config(paths, cfg)
        return _build_state(paths)

    if action == "toggle_global_conversation":
        cid = str(args.get("conversationId") or "").strip()
        selected = bool(args.get("selected", True))
        if not cid:
            return {"ok": False, "error": "conversationId is required"}
        sel = {str(x) for x in (cfg.get("selectedGlobalConversations") or []) if x}
        exc = {str(x) for x in (cfg.get("excludedGlobalConversations") or []) if x}
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        if selected:
            sel.add(cid)
            exc.discard(cid)
            pdel.discard(cid)
        else:
            sel.discard(cid)
            exc.add(cid)
        cfg["selectedGlobalConversations"] = sorted(sel)
        cfg["excludedGlobalConversations"] = sorted(exc)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        save_sync_config(paths, cfg)
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "conversationId": cid, "selected": selected}
        return state

    if action == "toggle_global_conversations_batch":
        cids = [str(x).strip() for x in (args.get("conversationIds") or []) if str(x).strip()]
        selected = bool(args.get("selected", True))
        sel = {str(x) for x in (cfg.get("selectedGlobalConversations") or []) if x}
        exc = {str(x) for x in (cfg.get("excludedGlobalConversations") or []) if x}
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        for cid in cids:
            if selected:
                sel.add(cid)
                exc.discard(cid)
                pdel.discard(cid)
            else:
                sel.discard(cid)
                exc.add(cid)
        cfg["selectedGlobalConversations"] = sorted(sel)
        cfg["excludedGlobalConversations"] = sorted(exc)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        save_sync_config(paths, cfg)
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "updatedCount": len(cids), "selected": selected}
        return state

    if action == "delete_remote_global_conversation":
        cid = str(args.get("conversationId") or "").strip()
        if not cid:
            return {"ok": False, "error": "conversationId is required"}
        sel = {str(x) for x in (cfg.get("selectedGlobalConversations") or []) if x}
        exc = {str(x) for x in (cfg.get("excludedGlobalConversations") or []) if x}
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        sel.discard(cid)
        exc.add(cid)
        pdel.add(cid)
        cfg["selectedGlobalConversations"] = sorted(sel)
        cfg["excludedGlobalConversations"] = sorted(exc)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        save_sync_config(paths, cfg)
        can_bg, bg_transport = _can_run_background_sync(paths, cfg)
        sync_started = False
        if can_bg and not read_progress(paths).get("running") and not is_sync_locked(paths):
            target_label = "private Git repository" if bg_transport == "git-repo" else "Google Drive"
            _spawn_background_sync(
                paths,
                bg_transport,
                detail=f"Removing global conversation from {target_label}...",
                direction="push",
                modules=["globalConversations"],
            )
            sync_started = True
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "conversationId": cid}
        state["syncStarted"] = sync_started
        return state

    if action == "cancel_remote_conv_delete":
        cid = str(args.get("conversationId") or "").strip()
        pdel = {str(x) for x in (cfg.get("pendingRemoteConvDeletes") or []) if x}
        pdel.discard(cid)
        cfg["pendingRemoteConvDeletes"] = sorted(pdel)
        save_sync_config(paths, cfg)
        state = _build_state(paths)
        state["actionResult"] = {"ok": True, "conversationId": cid}
        return state

    if action == "sync_progress":
        return {"ok": True, "progress": read_progress(paths)}

    if action == "clear_progress":
        return {"ok": True, "progress": clear_progress(paths)}

    if action == "delete_remote_item":
        res = queue_remote_item_delete(
            paths,
            cfg,
            str(args.get("itemKey") or ""),
            delete_local=bool(args.get("deleteLocal", False)),
        )
        if not res.get("ok"):
            return res
        cfg = load_sync_config(paths)
        can_bg, bg_transport = _can_run_background_sync(paths, cfg)
        sync_started = False
        if can_bg and not read_progress(paths).get("running"):
            target_label = "private Git repository" if bg_transport == "git-repo" else "Google Drive"
            _spawn_background_sync(paths, bg_transport, detail=f"Applying remote deletion to {target_label}...")
            sync_started = True
        state = _build_state(paths)
        state["actionResult"] = res
        state["syncStarted"] = sync_started
        return state

    if action == "cancel_remote_delete":
        res = cancel_pending_remote_delete(paths, cfg, str(args.get("itemKey") or ""))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "remove_device":
        res = queue_remote_device_removal(paths, cfg, str(args.get("deviceId") or ""))
        if not res.get("ok"):
            return res
        cfg = load_sync_config(paths)
        can_bg, bg_transport = _can_run_background_sync(paths, cfg)
        sync_started = False
        if can_bg and not read_progress(paths).get("running"):
            target_label = "private Git repository" if bg_transport == "git-repo" else "Google Drive"
            _spawn_background_sync(paths, bg_transport, detail=f"Removing device from {target_label} metadata...")
            sync_started = True
        state = _build_state(paths)
        state["actionResult"] = res
        state["syncStarted"] = sync_started
        return state

    if action == "cancel_device_removal":
        res = cancel_pending_device_removal(paths, cfg, str(args.get("deviceId") or ""))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "auto_sync_tick":
        if not cfg.get("syncEnabled"):
            return {"ok": True, "triggered": False, "reason": "disabled"}
        if not cfg.get("autoSyncEnabled", True):
            return {"ok": True, "triggered": False, "reason": "auto_sync_disabled"}
        can_bg, bg_transport = _can_run_background_sync(paths, cfg)
        if not can_bg:
            return {"ok": True, "triggered": False, "reason": "not_background_transport"}
        if read_progress(paths).get("running") or is_sync_locked(paths):
            return {"ok": True, "triggered": False, "reason": "already_running"}
        from session_start_hook import _has_fast_local_changes, _minutes_since  # noqa: E402

        interval = int(cfg.get("pullIntervalMinutes") or 30)
        mins_pull = _minutes_since(cfg.get("lastPullAt", ""))
        pull_due = mins_pull is None or mins_pull >= interval
        local_dirty = _has_fast_local_changes(paths, cfg)
        if not pull_due and not local_dirty:
            return {"ok": True, "triggered": False, "reason": "up_to_date"}
        if bg_transport == "git-repo" and not local_dirty:
            rem_changed, _ = has_remote_git_changes(paths, cfg)
            if not rem_changed:
                return {"ok": True, "triggered": False, "reason": "remote_unchanged"}
        prog = _spawn_background_sync(paths, bg_transport, detail="Auto-syncing in background...")
        return {"ok": True, "triggered": True, "mode": bg_transport, "progress": prog}

    if action == "sync_now":
        transport = cfg.get("transport", "gdrive-cli")
        direction = str(args.get("direction") or "both")
        if direction not in ("both", "pull", "push"):
            direction = "both"
        raw_mods = args.get("modules")
        target_modules = [str(x).strip() for x in raw_mods if str(x).strip()] if isinstance(raw_mods, list) and raw_mods else None
        compact = bool(args.get("compact", False))
        cur_prog = read_progress(paths)
        if cur_prog.get("running") or is_sync_locked(paths):
            return {
                "ok": True,
                "alreadyRunning": True,
                "mode": cur_prog.get("transport") or transport,
                "progress": cur_prog,
            }

        if transport in ("git-repo", "drive-folder"):
            can_bg, err_or_mode = _can_run_background_sync(paths, cfg)
            if not can_bg:
                return {"ok": False, "error": err_or_mode}
            detail_msg = (
                f"Running {direction} sync ({', '.join(target_modules)})..."
                if target_modules
                else f"Starting background {direction} sync..."
            )
            prog = _spawn_background_sync(paths, err_or_mode, detail=detail_msg, direction=direction, modules=target_modules, compact=compact)
            return {
                "ok": True,
                "started": True,
                "mode": err_or_mode,
                "direction": direction,
                "modules": target_modules,
                "progress": prog,
            }

        mod_desc = f"（仅模块: {', '.join(target_modules)}）" if target_modules else ""
        dir_desc = "仅拉取并应用远端更新" if direction == "pull" else ("仅打包并推送本机变更" if direction == "push" else "执行一次完整双向同步（先拉取并应用更新、自动安装缺失依赖，再推送本机最新变更）")
        prompt = f"请使用 agy-sync 技能立即与 Google Drive {dir_desc}{mod_desc}。"
        return {
            "ok": True,
            "requiresBackgroundMode": True,
            "mode": "gdrive-cli",
            "prompt": prompt,
            "progress": cur_prog,
        }

    if action == "create_private_git_repo":
        res = create_private_github_repo(paths, repo_name=str(args.get("repoName") or "agy-sync-data"))
        if not res.get("ok"):
            return res
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "toggle_secret_file":
        res = toggle_secret_file(paths, cfg, str(args.get("fileId") or ""), bool(args.get("allowed", False)))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "toggle_secret_env":
        res = toggle_secret_env(paths, cfg, str(args.get("name") or ""), bool(args.get("allowed", False)))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "add_secret_file":
        res = add_custom_secret_file(paths, cfg, str(args.get("path") or ""))
        if not res.get("ok"):
            return res
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "remove_secret_file":
        res = remove_custom_secret_file(paths, cfg, str(args.get("fileId") or ""))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "add_secret_env":
        res = add_custom_secret_env(paths, cfg, str(args.get("name") or ""))
        if not res.get("ok"):
            return res
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "set_secrets_passphrase":
        res = save_secrets_passphrase(paths, str(args.get("passphrase") or ""))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "deps_check":
        return {"ok": True, "dependencies": check_dependencies(paths, manifest=_load_remote_deps_manifest(paths, cfg))}

    if action == "deps_install":
        res = install_dependencies(paths, manifest=_load_remote_deps_manifest(paths, cfg), dry_run=bool(args.get("dryRun", False)))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "rollback":
        res = rollback_snapshot(paths, str(args.get("snapshotId") or ""))
        state = _build_state(paths)
        state["actionResult"] = res
        return state

    if action == "diff_item":
        return diff_reconcile_item(paths, cfg, str(args.get("itemKey") or ""))

    if action == "diff_pending":
        return diff_pending_local_changes(paths, cfg)

    return {"ok": False, "error": f"Unknown bridge action: {action}"}


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "state"
    raw = sys.stdin.read().strip()
    args: dict[str, Any] = json.loads(raw) if raw else {}
    res = dispatch(action, args)
    sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
