"""Portable config extraction, 3-way JSON merge, and conflict-safe file application."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

# Portable userSettings keys safe to synchronize across Windows and macOS
PORTABLE_USER_SETTINGS_KEYS = {
    "themeMode",
    "contrast",
    "conversationWidth",
    "customThemeSeedsDark",
    "customThemeSeedsLight",
    "agentSoundVolume",
    "enableSoundsForSpecialEvents",
    "autoExecutionPolicy",
    "browserJsExecutionPolicy",
    "nonWorkspaceFileAccessPolicy",
    "orchestratorExecutorModel",
    "permissionPreset",
    "screenReaderMode",
    "useAiCredits",
    "enableTerminalSandbox",
}

# Explicit machine-local keys that must stay per-device
LOCAL_ONLY_USER_SETTINGS_KEYS = {
    "remoteControlHostname",
    "remoteControlEnabled",
    "globalPermissionGrants",
    "permissionGrantsV2Migrated",
    "sandboxEnabledAtV2Migration",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_portable_config(config_json: dict[str, Any]) -> dict[str, Any]:
    """Extract only cross-OS portable settings and plugin enabled flags from config.json."""
    user_settings = config_json.get("userSettings") or {}
    portable_settings = {
        k: v
        for k, v in user_settings.items()
        if k in PORTABLE_USER_SETTINGS_KEYS and k not in LOCAL_ONLY_USER_SETTINGS_KEYS
    }

    plugins_raw = config_json.get("plugins") or {}
    portable_plugins: dict[str, Any] = {}
    for p_name, p_val in plugins_raw.items():
        if isinstance(p_val, dict) and "enabled" in p_val:
            portable_plugins[p_name] = {"enabled": bool(p_val["enabled"])}

    return {
        "userSettings": portable_settings,
        "plugins": portable_plugins,
    }


def merge_portable_into_local_config(
    local_config: dict[str, Any],
    remote_portable: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Merge portable remote config into local config.json without clobbering machine-local keys."""
    updated = json.loads(json.dumps(local_config))
    changes: list[str] = []

    local_us = updated.setdefault("userSettings", {})
    for k, v in (remote_portable.get("userSettings") or {}).items():
        if k in LOCAL_ONLY_USER_SETTINGS_KEYS or k not in PORTABLE_USER_SETTINGS_KEYS:
            continue
        if local_us.get(k) != v:
            local_us[k] = v
            changes.append(f"userSettings.{k}")

    local_plugins = updated.setdefault("plugins", {})
    for p_name, p_meta in (remote_portable.get("plugins") or {}).items():
        if not isinstance(p_meta, dict) or "enabled" not in p_meta:
            continue
        entry = local_plugins.setdefault(p_name, {})
        if isinstance(entry, dict) and entry.get("enabled") != bool(p_meta["enabled"]):
            entry["enabled"] = bool(p_meta["enabled"])
            changes.append(f"plugins.{p_name}.enabled")

    return updated, changes


def merge_json_dicts(
    base: dict[str, Any],
    local: dict[str, Any],
    remote: dict[str, Any],
    prefix: str = "",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Field-level 3-way merge of nested dicts. Records conflicts when both sides diverged."""
    all_keys = sorted(set(base.keys()) | set(local.keys()) | set(remote.keys()))
    merged: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []

    for k in all_keys:
        path = f"{prefix}.{k}" if prefix else str(k)
        in_b = k in base
        in_l = k in local
        in_r = k in remote
        vb = base.get(k)
        vl = local.get(k)
        vr = remote.get(k)

        if in_l and in_r and isinstance(vl, dict) and isinstance(vr, dict):
            sub_base = vb if isinstance(vb, dict) else {}
            sub_merged, sub_conflicts = merge_json_dicts(sub_base, vl, vr, prefix=path)
            merged[k] = sub_merged
            conflicts.extend(sub_conflicts)
            continue

        if in_l and in_r:
            if vl == vr:
                merged[k] = vl
            elif in_b and vl == vb:
                merged[k] = vr
            elif in_b and vr == vb:
                merged[k] = vl
            else:
                merged[k] = vr
                conflicts.append({"key": path, "local": vl, "remote": vr, "kept": "remote"})
        elif in_l and not in_r:
            if not in_b or vl != vb:
                merged[k] = vl
        elif in_r and not in_l:
            if not in_b or vr != vb:
                merged[k] = vr

    return merged, conflicts


def apply_file_with_conflict_check(
    dest_path: Path,
    incoming_bytes: bytes,
    base_hash: str,
    remote_device_id: str,
    remote_mtime: float,
) -> dict[str, Any]:
    """Write incoming_bytes to dest_path using 3-way hash check; preserve conflict copy if both diverged."""
    incoming_hash = sha256_bytes(incoming_bytes)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if not dest_path.exists():
        tmp = dest_path.with_name(f"{dest_path.name}.{os.getpid()}.agy-sync.tmp")
        tmp.write_bytes(incoming_bytes)
        os.replace(tmp, dest_path)
        return {"action": "added", "path": str(dest_path), "hash": incoming_hash}

    local_bytes = dest_path.read_bytes()
    local_hash = sha256_bytes(local_bytes)
    if local_hash == incoming_hash:
        return {"action": "unchanged", "path": str(dest_path), "hash": local_hash}

    # If local matches base (or no base recorded when first syncing identical/empty), accept remote cleanly
    if base_hash and local_hash == base_hash:
        tmp = dest_path.with_name(f"{dest_path.name}.{os.getpid()}.agy-sync.tmp")
        tmp.write_bytes(incoming_bytes)
        os.replace(tmp, dest_path)
        return {"action": "updated", "path": str(dest_path), "hash": incoming_hash}

    if base_hash and incoming_hash == base_hash:
        return {"action": "kept_local", "path": str(dest_path), "hash": local_hash}

    # Both sides modified since base (or first sync with differing local content)
    local_mtime = dest_path.stat().st_mtime
    safe_dev = "".join(c if c.isalnum() or c in "-_" else "-" for c in (remote_device_id or "remote"))[:24]
    conflict_name = f"{dest_path.stem}.sync-conflict-{safe_dev}{dest_path.suffix}"
    conflict_path = dest_path.with_name(conflict_name)

    if remote_mtime >= local_mtime:
        # Keep newer remote at dest_path, save local copy as conflict file
        ctmp = conflict_path.with_name(f"{conflict_path.name}.{os.getpid()}.agy-sync.tmp")
        ctmp.write_bytes(local_bytes)
        os.replace(ctmp, conflict_path)
        tmp = dest_path.with_name(f"{dest_path.name}.{os.getpid()}.agy-sync.tmp")
        tmp.write_bytes(incoming_bytes)
        os.replace(tmp, dest_path)
        winner = "remote"
    else:
        # Keep newer local at dest_path, save remote copy as conflict file
        ctmp = conflict_path.with_name(f"{conflict_path.name}.{os.getpid()}.agy-sync.tmp")
        ctmp.write_bytes(incoming_bytes)
        os.replace(ctmp, conflict_path)
        winner = "local"

    return {
        "action": "conflict",
        "path": str(dest_path),
        "conflictCopy": str(conflict_path),
        "winner": winner,
        "hash": incoming_hash if winner == "remote" else local_hash,
    }
