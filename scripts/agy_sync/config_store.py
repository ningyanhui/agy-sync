"""Persistent device configuration and sync state stored in PLUGIN_DATA/sync-config.json."""

from __future__ import annotations

import json
import os
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import SyncPaths, current_os_name

DEFAULT_MODULES: dict[str, bool] = {
    "config": True,
    "plugins": True,
    "agentsSkills": True,
    "memories": True,
    "conversations": True,
    "globalConversations": True,
    "secrets": False,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _default_device_id(os_name: str) -> str:
    host = socket.gethostname().lower()
    slug = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in host).strip("-") or "device"
    short_id = uuid.uuid4().hex[:6]
    return f"{slug[:20]}-{os_name}-{short_id}"


def default_sync_config(os_name: str | None = None) -> dict[str, Any]:
    os_val = os_name or current_os_name()
    return {
        "schemaVersion": 1,
        "syncEnabled": False,
        "deviceId": _default_device_id(os_val),
        "deviceName": socket.gethostname(),
        "os": os_val,
        "transport": "gdrive-cli",
        "driveRootName": "AntigravitySync",
        "driveRootFolderId": "",
        "driveFolderPath": "",
        "gitRepoUrl": "",
        "gitBranch": "main",
        "gitProxyUrl": "",
        "gdriveAccount": "",
        "pullIntervalMinutes": 30,
        "autoSyncEnabled": True,
        "lastRemoteCommit": "",
        "uiLanguage": "auto",
        "modules": dict(DEFAULT_MODULES),
        "ignorePatterns": [],
        "projectBindings": {},
        "knownProjectRoots": [],
        "remoteFileIds": {},
        "lastPushAt": "",
        "lastPullAt": "",
        "lastSyncedHashes": {},
        "excludedItems": {"skills": [], "plugins": [], "rules": []},
        "excludedProjects": [],
        "selectedGlobalConversations": [],
        "excludedGlobalConversations": [],
        "pendingRemoteConvDeletes": [],
        "deletedConversations": {},
        "knownSyncedItems": {},
        "dismissedTombstones": {},
        "pendingRemoteDeletes": {},
        "pendingDeviceRemovals": [],
        "secrets": {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []},
    }


def load_sync_config(paths: SyncPaths) -> dict[str, Any]:
    cfg_path = paths.sync_config_path
    defaults = default_sync_config()
    if not cfg_path.exists():
        return defaults
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return defaults
    except Exception:
        return defaults

    merged = dict(defaults)
    for k, v in raw.items():
        if k == "modules" and isinstance(v, dict):
            mod = dict(DEFAULT_MODULES)
            mod.update({mk: bool(mv) for mk, mv in v.items()})
            merged["modules"] = mod
        elif k == "excludedItems" and isinstance(v, dict):
            exc = {"skills": [], "plugins": [], "rules": []}
            for ek in exc:
                if isinstance(v.get(ek), list):
                    exc[ek] = [str(x) for x in v[ek]]
            merged["excludedItems"] = exc
        elif k == "excludedProjects" and isinstance(v, list):
            merged["excludedProjects"] = [str(x) for x in v if x]
        elif k in ("selectedGlobalConversations", "excludedGlobalConversations", "pendingRemoteConvDeletes") and isinstance(v, list):
            merged[k] = sorted({str(x).strip() for x in v if str(x).strip()})
        elif k == "pendingRemoteDeletes" and isinstance(v, dict):
            merged["pendingRemoteDeletes"] = {
                str(pk): pv for pk, pv in v.items() if pk and isinstance(pv, dict)
            }
        elif k == "pendingDeviceRemovals" and isinstance(v, list):
            merged["pendingDeviceRemovals"] = sorted({str(x) for x in v if x})
        elif k == "autoSyncEnabled":
            merged["autoSyncEnabled"] = bool(v)
        elif k == "secrets" and isinstance(v, dict):
            sec = {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []}
            for sk in sec:
                if isinstance(v.get(sk), list):
                    sec[sk] = sorted({str(x).strip() for x in v[sk] if str(x).strip()})
            merged["secrets"] = sec
        else:
            merged[k] = v
    if not merged.get("deviceId"):
        merged["deviceId"] = _default_device_id(merged.get("os") or current_os_name())
    if merged.get("transport") == "gdrive-api":
        merged["transport"] = "gdrive-cli"
    return merged


def save_sync_config(paths: SyncPaths, config: dict[str, Any]) -> Path:
    cfg_path = paths.sync_config_path
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cfg_path.with_name(f"{cfg_path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, cfg_path)
    return cfg_path
