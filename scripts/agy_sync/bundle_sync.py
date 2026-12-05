"""High-level push/pull orchestration, staging bundles, and Drive Folder / gdrive CLI support."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tarfile
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config_store import load_sync_config, save_sync_config, utc_now_iso
from .conv_sync import (
    _resolve_root_cid,
    delete_local_conversation,
    detect_local_deleted_conversations,
    ensure_synced_projects_registered,
    export_conversations_unpacked,
    export_eligible_conversations,
    import_conversation_archive,
    import_conversation_dir,
)
from .deps_provisioner import (
    build_dependencies_manifest,
    check_dependencies,
    install_dependencies,
    is_marketplace_plugin_entry,
)
from .merge_engine import (
    apply_file_with_conflict_check,
    extract_portable_config,
    merge_portable_into_local_config,
    sha256_bytes,
)
from .paths import SyncPaths, is_safe_tar_member, resolve_remote_cache_dir, safe_join
from .progress import update_progress
from .project_matcher import _is_valid_uuid, compute_shared_projects, discover_local_projects
from .reconcile import (
    build_file_diff_entry,
    build_local_items_manifest,
    compute_local_tombstones,
    excluded_items_to_ignore_patterns,
    item_key_matches_logical,
    reconcile_inventory,
)
from .secrets_filter import is_excluded
from .secrets_sync import SECRETS_BUNDLE_FILENAME, apply_secrets_bundle, build_secrets_bundle
from .snapshots import create_snapshot


def _effective_ignores(sync_config: dict[str, Any]) -> list[str]:
    base = list(sync_config.get("ignorePatterns") or [])
    base.extend(excluded_items_to_ignore_patterns(sync_config.get("excludedItems")))
    return base


def _effective_modules(sync_config: dict[str, Any], target_modules: list[str] | None = None) -> dict[str, bool]:
    mods = dict(sync_config.get("modules") or {})
    if not target_modules:
        return mods
    allowed = set(str(x) for x in target_modules if x)
    return {k: (k in allowed and bool(mods.get(k, k != "secrets"))) for k in set(mods.keys()) | allowed}


def _load_remote_deleted_convs(conv_idx_path: Path) -> dict[str, dict[str, Any]]:
    if not conv_idx_path.exists():
        return {}
    try:
        data = json.loads(conv_idx_path.read_text(encoding="utf-8"))
        raw = data.get("deletedConversations")
        return {str(k): v for k, v in raw.items() if k and isinstance(v, dict)} if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _prune_conv_tombstones(tombstones: dict[str, dict[str, Any]], max_age_days: int = 90) -> dict[str, dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    kept: dict[str, dict[str, Any]] = {}
    for cid, meta in (tombstones or {}).items():
        if not cid or not isinstance(meta, dict):
            continue
        ts = str(meta.get("deletedAt") or "")
        if ts:
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < cutoff:
                    continue
            except ValueError:
                pass
        kept[str(cid)] = meta
    return kept


def _purge_conv_from_sync_root(conv_dir: Path, cid: str) -> None:
    if not conv_dir.exists() or not cid:
        return
    for sub in conv_dir.iterdir():
        if not sub.is_dir():
            continue
        shutil.rmtree(sub / cid, ignore_errors=True)
        (sub / f"{cid}.tar.gz").unlink(missing_ok=True)


def _module_matches_logical(logical: str, active_modules: set[str]) -> bool:
    if logical == "gemini/settings.json" or logical in ("config/hooks.json", "config/mcp_config.json") or logical.startswith(("config/rules/", "config/skills/")):
        return "config" in active_modules
    if logical.startswith("config/plugins/"):
        return "plugins" in active_modules
    if logical.startswith("agents/skills/"):
        return "agentsSkills" in active_modules
    if logical.startswith(("mempalace/", "gemini/memories/")):
        return "memories" in active_modules
    return "config" in active_modules


def _collect_config_files(paths: SyncPaths, sync_config: dict[str, Any]) -> list[tuple[str, Path]]:
    """Collect (logical_path, absolute_path) for enabled config/rules/skills/custom-plugins."""
    modules = sync_config.get("modules") or {}
    ignores = _effective_ignores(sync_config)
    results: list[tuple[str, Path]] = []

    def add_tree(root: Path, logical_prefix: str) -> None:
        if not root.exists():
            return
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            logical = f"{logical_prefix}/{rel}"
            excluded, _ = is_excluded(logical, ignores)
            if not excluded:
                results.append((logical, f))

    if modules.get("config", True):
        for fname in ("hooks.json", "mcp_config.json"):
            fpath = paths.config_dir / fname
            if fpath.exists() and fpath.is_file():
                logical = f"config/{fname}"
                excluded, _ = is_excluded(logical, ignores)
                if not excluded:
                    results.append((logical, fpath))
        if paths.settings_json_path.exists() and paths.settings_json_path.is_file():
            excluded, _ = is_excluded("gemini/settings.json", ignores)
            if not excluded:
                results.append(("gemini/settings.json", paths.settings_json_path))
        add_tree(paths.config_dir / "rules", "config/rules")
        add_tree(paths.config_dir / "skills", "config/skills")

    if modules.get("plugins", True):
        plugins_root = paths.config_dir / "plugins"
        cfg_plugins: dict[str, Any] = {}
        if paths.config_json_path.exists():
            try:
                cfg_plugins = (json.loads(paths.config_json_path.read_text(encoding="utf-8")).get("plugins")) or {}
            except Exception:
                cfg_plugins = {}

        if plugins_root.exists():
            for p_dir in sorted(plugins_root.iterdir()):
                if not p_dir.is_dir() or p_dir.name == "agy-sync":
                    continue
                p_entry = cfg_plugins.get(p_dir.name) or {}
                if is_marketplace_plugin_entry(p_dir.name, p_entry):
                    continue
                add_tree(p_dir, f"config/plugins/{p_dir.name}")

    if modules.get("agentsSkills", True):
        add_tree(paths.agents_dir / "skills", "agents/skills")

    return results


def _collect_memory_files(paths: SyncPaths, sync_config: dict[str, Any]) -> list[tuple[str, Path]]:
    modules = sync_config.get("modules") or {}
    if not modules.get("memories", True):
        return []
    ignores = _effective_ignores(sync_config)
    results: list[tuple[str, Path]] = []
    if paths.mempalace_dir.exists():
        for f in sorted(paths.mempalace_dir.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(paths.mempalace_dir).as_posix()
            logical = f"mempalace/{rel}"
            excluded, _ = is_excluded(logical, ignores)
            if not excluded:
                results.append((logical, f))
    return results


def _logical_to_dest_path(paths: SyncPaths, logical: str) -> Path | None:
    if logical == "gemini/settings.json":
        return paths.settings_json_path
    if logical.startswith("config/"):
        return paths.config_dir / logical[len("config/"):]
    if logical.startswith("agents/"):
        return paths.agents_dir / logical[len("agents/"):]
    if logical.startswith("mempalace/"):
        return paths.mempalace_dir / logical[len("mempalace/"):]
    return None


def scan_local_state(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, Any]:
    """Compute local changes since lastSyncedHashes and list discovered projects."""
    prev_hashes: dict[str, str] = sync_config.get("lastSyncedHashes") or {}
    cfg_files = _collect_config_files(paths, sync_config)
    mem_files = _collect_memory_files(paths, sync_config)

    changed_files: list[str] = []
    for logical, abs_path in cfg_files + mem_files:
        h = sha256_bytes(abs_path.read_bytes())
        if prev_hashes.get(logical) != h:
            changed_files.append(logical)

    local_projects = discover_local_projects(paths, sync_config)
    return {
        "syncEnabled": bool(sync_config.get("syncEnabled")),
        "deviceId": sync_config.get("deviceId"),
        "os": sync_config.get("os"),
        "transport": sync_config.get("transport"),
        "lastPushAt": sync_config.get("lastPushAt"),
        "lastPullAt": sync_config.get("lastPullAt"),
        "trackedConfigFiles": len(cfg_files),
        "trackedMemoryFiles": len(mem_files),
        "pendingLocalChangesCount": len(changed_files),
        "pendingLocalChangesSample": changed_files[:20],
        "localProjects": list(local_projects.values()),
    }


def diff_pending_local_changes(paths: SyncPaths, sync_config: dict[str, Any], limit: int = 50) -> dict[str, Any]:
    """Compute file-level diffs for pending local config/memory changes against remote cache."""
    prev_hashes: dict[str, str] = sync_config.get("lastSyncedHashes") or {}
    cfg_files = _collect_config_files(paths, sync_config)
    mem_files = _collect_memory_files(paths, sync_config)

    changed_items: list[tuple[str, Path]] = []
    for logical, abs_path in cfg_files + mem_files:
        h = sha256_bytes(abs_path.read_bytes())
        if prev_hashes.get(logical) != h:
            changed_items.append((logical, abs_path))

    pull_dir = resolve_remote_cache_dir(paths, sync_config)
    if (
        not (pull_dir / "tree").exists()
        and not (pull_dir / "config-bundle.tar.gz").exists()
        and pull_dir != paths.staging_pull_dir
    ):
        pull_dir = paths.staging_pull_dir

    tree_dir = pull_dir / "tree"
    tar_cache: dict[str, bytes] = {}
    if not tree_dir.exists():
        for bname in ("config-bundle.tar.gz", "memories-bundle.tar.gz"):
            bpath = pull_dir / bname
            if not bpath.exists():
                continue
            try:
                with tarfile.open(bpath, "r:gz") as tar:
                    for m in tar.getmembers():
                        if is_safe_tar_member(m) and m.name.startswith("files/"):
                            tar_cache[m.name[len("files/"):]] = tar.extractfile(m).read()
            except Exception:
                pass

    entries: list[dict[str, Any]] = []
    counts = {"modified": 0, "localOnly": 0, "remoteOnly": 0, "total": 0}
    for logical, abs_path in changed_items[:limit]:
        loc_bytes = abs_path.read_bytes()
        rem_bytes: bytes | None = None
        if tree_dir.exists():
            rf = safe_join(tree_dir, logical)
            if rf is not None and rf.exists() and rf.is_file():
                rem_bytes = rf.read_bytes()
        else:
            rem_bytes = tar_cache.get(logical)
        entry = build_file_diff_entry(logical, loc_bytes, rem_bytes)
        entries.append(entry)
        counts["total"] += 1
        if entry["status"] == "modified":
            counts["modified"] += 1
        elif entry["status"] == "local_only":
            counts["localOnly"] += 1
        else:
            counts["remoteOnly"] += 1

    return {
        "ok": True,
        "mode": "pending",
        "counts": counts,
        "totalChanged": len(changed_items),
        "files": entries,
    }


def _write_tar_from_files(
    tar_path: Path,
    file_items: list[tuple[str, Path]],
    extra_json_entries: dict[str, Any] | None = None,
    preserved_entries: list[tuple[str, bytes, float]] | None = None,
) -> dict[str, Any]:
    tar_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_files: dict[str, dict[str, Any]] = {}
    with tarfile.open(tar_path, "w:gz") as tar:
        for logical, abs_path in file_items:
            data = abs_path.read_bytes()
            h = sha256_bytes(data)
            mtime = abs_path.stat().st_mtime
            manifest_files[logical] = {"sha256": h, "mtime": mtime, "size": len(data)}
            info = tarfile.TarInfo(name=f"files/{logical}")
            info.size = len(data)
            info.mtime = int(mtime)
            tar.addfile(info, io.BytesIO(data))

        for logical, data, mtime in (preserved_entries or []):
            if logical in manifest_files:
                continue
            h = sha256_bytes(data)
            manifest_files[logical] = {"sha256": h, "mtime": mtime, "size": len(data)}
            info = tarfile.TarInfo(name=f"files/{logical}")
            info.size = len(data)
            info.mtime = int(mtime)
            tar.addfile(info, io.BytesIO(data))

        manifest = {"schemaVersion": 1, "files": manifest_files}
        entries = dict(extra_json_entries or {})
        entries["manifest.json"] = manifest

        for entry_name, obj in entries.items():
            raw = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
            info = tarfile.TarInfo(name=entry_name)
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))

    return manifest_files


def _filter_pending_conv_deletes(
    merged_convs: dict[str, Any],
    pending_del: set[str],
) -> tuple[dict[str, Any], list[str]]:
    if not pending_del:
        return merged_convs, []
    parent_map = {
        str(cid): str(entry.get("parentConversationId") or "")
        for cid, entry in merged_convs.items()
        if isinstance(entry, dict) and entry.get("parentConversationId")
    }
    kept: dict[str, Any] = {}
    dropped: list[str] = []
    for cid, entry in merged_convs.items():
        if isinstance(entry, dict) and entry.get("canonicalProjectId", "_global") == "_global":
            if _resolve_root_cid(str(cid), parent_map) in pending_del:
                dropped.append(str(cid))
                continue
        kept[cid] = entry
    return kept, dropped


def _load_remote_parent_map(conv_idx_file: Path) -> dict[str, str]:
    if not conv_idx_file.exists():
        return {}
    try:
        convs = json.loads(conv_idx_file.read_text(encoding="utf-8")).get("conversations") or {}
        return {
            str(cid): str(entry.get("parentConversationId") or "")
            for cid, entry in convs.items()
            if isinstance(entry, dict) and entry.get("parentConversationId")
        }
    except Exception:
        return {}


def _auto_select_pulled_global_convs(sync_config: dict[str, Any], conv_results: list[dict[str, Any]]) -> None:
    selected = {str(x) for x in (sync_config.get("selectedGlobalConversations") or []) if x}
    excluded = {str(x) for x in (sync_config.get("excludedGlobalConversations") or []) if x}
    pending_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
    for res in conv_results:
        if res.get("canonicalProjectId") != "_global":
            continue
        if res.get("action") not in ("imported", "unchanged", "skipped_local_newer"):
            continue
        rcid = str(res.get("rootConversationId") or res.get("conversationId") or "").strip()
        if rcid and rcid not in excluded and rcid not in pending_del:
            selected.add(rcid)
    sync_config["selectedGlobalConversations"] = sorted(selected)


def prepare_push(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    include_conversations: bool | None = None,
    target_modules: list[str] | None = None,
) -> dict[str, Any]:
    """Build staged bundles in PLUGIN_DATA/staging/push and return upload plan (or sync to driveFolderPath)."""
    staging = paths.staging_push_dir
    staging.mkdir(parents=True, exist_ok=True)
    modules = _effective_modules(sync_config, target_modules)
    effective_cfg = dict(sync_config)
    effective_cfg["modules"] = modules
    do_proj_convs = bool(modules.get("conversations", True))
    do_global_convs = bool(modules.get("globalConversations", True))
    do_convs = (do_proj_convs or do_global_convs) if include_conversations is None else bool(include_conversations)

    remote_cache_dir = resolve_remote_cache_dir(paths, sync_config)

    # Load existing remote meta if previously pulled so other devices' entries, items, and tombstones are preserved
    existing_remote: dict[str, Any] = {}
    pulled_meta = remote_cache_dir / "sync-meta.json"
    if not pulled_meta.exists() and remote_cache_dir != paths.staging_pull_dir:
        pulled_meta = paths.staging_pull_dir / "sync-meta.json"
    if pulled_meta.exists():
        try:
            existing_remote = json.loads(pulled_meta.read_text(encoding="utf-8"))
        except Exception:
            existing_remote = {}
    existing_devices: dict[str, Any] = dict(existing_remote.get("devices") or {})
    existing_remote_items: dict[str, Any] = dict(existing_remote.get("itemsManifest") or {})
    existing_remote_tombstones: dict[str, Any] = dict(existing_remote.get("tombstones") or {})

    local_projects = discover_local_projects(paths, sync_config)
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    active_projects = {cid: p for cid, p in local_projects.items() if cid not in excluded_projects}
    device_id = sync_config["deviceId"]
    existing_devices[device_id] = {
        "deviceId": device_id,
        "deviceName": sync_config.get("deviceName", ""),
        "os": sync_config.get("os", ""),
        "updatedAt": utc_now_iso(),
        "projects": sorted(active_projects.keys()),
        "projectDetails": {
            cid: {
                "canonicalId": cid,
                "repoName": p.get("repoName", ""),
                "gitRemote": p.get("gitRemote", ""),
                "matchMethod": p.get("matchMethod", ""),
            }
            for cid, p in active_projects.items()
        },
    }

    pending_dev_removals = set(str(x) for x in (sync_config.get("pendingDeviceRemovals") or []) if x)
    for rem_dev_id in pending_dev_removals:
        if rem_dev_id != device_id:
            existing_devices.pop(rem_dev_id, None)

    local_items = build_local_items_manifest(paths, sync_config)
    tombstones = compute_local_tombstones(local_items, sync_config, existing_remote_tombstones)
    active_tombstone_keys = set(tombstones.keys())

    # Merge remote itemsManifest (minus tombstoned items) with active non-excluded local items (also minus tombstoned items)
    merged_items_manifest: dict[str, Any] = {
        k: v for k, v in existing_remote_items.items() if k not in active_tombstone_keys
    }
    known_after_push: dict[str, Any] = {}
    now_iso = utc_now_iso()
    for k, item in local_items.items():
        if item.get("excluded") or k in active_tombstone_keys:
            continue
        # Drop legacy catalog-less marketplace-plugin entry when reclassified as custom-plugin
        if k.startswith("custom-plugin:"):
            legacy_mp_key = f"marketplace-plugin:{item['name']}"
            legacy_mp = merged_items_manifest.get(legacy_mp_key)
            if isinstance(legacy_mp, dict) and not str(legacy_mp.get("catalogId") or "").strip():
                merged_items_manifest.pop(legacy_mp_key, None)
        merged_items_manifest[k] = {
            "itemKey": k,
            "kind": item["kind"],
            "name": item["name"],
            "sha256": item["sha256"],
            "mtime": item["mtime"],
            "catalogId": item.get("catalogId", ""),
        }
        known_after_push[k] = {
            "kind": item["kind"],
            "name": item["name"],
            "sha256": item["sha256"],
            "syncedAt": now_iso,
        }

    raw_cfg_files = _collect_config_files(paths, effective_cfg)
    cfg_files = [
        (logical, ap)
        for logical, ap in raw_cfg_files
        if not any(item_key_matches_logical(tk, logical) for tk in active_tombstone_keys)
    ]

    # Preserve files from previous remote bundle for items active on other devices (e.g. excluded only on this PC)
    local_logicals = {logical for logical, _ in cfg_files}
    preserved_cfg_entries: list[tuple[str, bytes, float]] = []
    prev_cfg_bundle = remote_cache_dir / "config-bundle.tar.gz"
    if not prev_cfg_bundle.exists() and remote_cache_dir != paths.staging_pull_dir:
        prev_cfg_bundle = paths.staging_pull_dir / "config-bundle.tar.gz"
    if prev_cfg_bundle.exists():
        try:
            with tarfile.open(prev_cfg_bundle, "r:gz") as rtar:
                for m in rtar.getmembers():
                    if not is_safe_tar_member(m) or not m.name.startswith("files/"):
                        continue
                    logical = m.name[len("files/"):]
                    if logical in local_logicals:
                        continue
                    if any(item_key_matches_logical(tk, logical) for tk in active_tombstone_keys):
                        continue
                    if any(item_key_matches_logical(mk, logical) for mk in merged_items_manifest):
                        preserved_cfg_entries.append((logical, rtar.extractfile(m).read(), float(m.mtime or 0)))
        except Exception:
            pass

    portable_cfg: dict[str, Any] = {}
    if paths.config_json_path.exists():
        try:
            portable_cfg = extract_portable_config(
                json.loads(paths.config_json_path.read_text(encoding="utf-8"))
            )
        except Exception:
            portable_cfg = {}

    update_progress(paths, stage="pack_push", percent=70, detail="Packing local configuration and skills...")
    deps_manifest = build_dependencies_manifest(paths, sync_config)
    if deps_manifest.get("marketplacePlugins"):
        deps_manifest["marketplacePlugins"] = [
            mp for mp in deps_manifest["marketplacePlugins"]
            if f"marketplace-plugin:{mp.get('dir', '')}" not in active_tombstone_keys
        ]
    config_bundle_path = staging / "config-bundle.tar.gz"
    cfg_hashes = _write_tar_from_files(
        config_bundle_path,
        cfg_files,
        extra_json_entries={
            "config-portable.json": portable_cfg,
            "dependencies-manifest.json": deps_manifest,
        },
        preserved_entries=preserved_cfg_entries,
    )

    artifacts: list[dict[str, Any]] = [
        {"remotePath": "config-bundle.tar.gz", "localPath": str(config_bundle_path)},
    ]
    new_hashes: dict[str, str] = {k: v["sha256"] for k, v in cfg_hashes.items()}

    if modules.get("memories", True):
        mem_files = _collect_memory_files(paths, effective_cfg)
        mem_ignores = _effective_ignores(sync_config)
        local_mem_logicals = {logical for logical, _ in mem_files}
        preserved_mem_entries: list[tuple[str, bytes, float]] = []
        prev_mem_bundle = remote_cache_dir / "memories-bundle.tar.gz"
        if not prev_mem_bundle.exists() and remote_cache_dir != paths.staging_pull_dir:
            prev_mem_bundle = paths.staging_pull_dir / "memories-bundle.tar.gz"
        if prev_mem_bundle.exists():
            try:
                with tarfile.open(prev_mem_bundle, "r:gz") as rtar:
                    for m in rtar.getmembers():
                        if not is_safe_tar_member(m) or not m.name.startswith("files/"):
                            continue
                        logical = m.name[len("files/"):]
                        if logical in local_mem_logicals:
                            continue
                        excluded, _ = is_excluded(logical, mem_ignores)
                        if excluded:
                            continue
                        preserved_mem_entries.append((logical, rtar.extractfile(m).read(), float(m.mtime or 0)))
            except Exception:
                pass
        mem_bundle_path = staging / "memories-bundle.tar.gz"
        mem_hashes = _write_tar_from_files(mem_bundle_path, mem_files, preserved_entries=preserved_mem_entries)
        artifacts.append({"remotePath": "memories-bundle.tar.gz", "localPath": str(mem_bundle_path)})
        for k, v in mem_hashes.items():
            new_hashes[k] = v["sha256"]

    transport = str(sync_config.get("transport") or "gdrive-cli")
    root_name = str(sync_config.get("driveRootName") or "AntigravitySync")
    remote_mirror_dir: Path | None = None
    if transport == "drive-folder" and sync_config.get("driveFolderPath"):
        remote_mirror_dir = Path(str(sync_config["driveFolderPath"])).expanduser() / root_name
    elif transport == "git-repo":
        remote_mirror_dir = paths.plugin_data_dir / "git-sync-repo" / root_name
    force_conv_export = bool(sync_config.get("lastSyncedTransport")) and str(sync_config.get("lastSyncedTransport")) != transport

    conv_summary = {"exportedCount": 0, "totalIndexed": 0}
    if do_convs:
        local_conv_tombstones = detect_local_deleted_conversations(paths, sync_config)
        prev_conv_entries: dict[str, Any] = {}
        prev_deleted_convs: dict[str, dict[str, Any]] = {}
        prev_conv_file = remote_cache_dir / "conversations-index.json"
        if not prev_conv_file.exists() and remote_cache_dir != paths.staging_pull_dir:
            prev_conv_file = paths.staging_pull_dir / "conversations-index.json"
        if prev_conv_file.exists():
            try:
                prev_conv_data = json.loads(prev_conv_file.read_text(encoding="utf-8"))
                prev_conv_entries = prev_conv_data.get("conversations") or {}
                raw_del = prev_conv_data.get("deletedConversations")
                if isinstance(raw_del, dict):
                    prev_deleted_convs = {str(k): v for k, v in raw_del.items() if k and isinstance(v, dict)}
            except Exception:
                prev_conv_entries = {}
        merged_deleted_convs = _prune_conv_tombstones({
            **(sync_config.get("deletedConversations") or {}),
            **prev_deleted_convs,
            **local_conv_tombstones,
        })
        deleted_cid_set = set(merged_deleted_convs.keys())

        conv_index = export_eligible_conversations(
            paths,
            sync_config,
            staging / "conversations",
            include_global=do_global_convs if include_conversations is None else True,
            include_projects=do_proj_convs if include_conversations is None else True,
            remote_mirror_dir=remote_mirror_dir,
            force_export=force_conv_export,
            deleted_cids=deleted_cid_set,
        )
        merged_convs: dict[str, Any] = {k: v for k, v in prev_conv_entries.items() if k not in deleted_cid_set}
        for cid, local_entry in (conv_index.get("conversations") or {}).items():
            if cid in deleted_cid_set:
                continue
            prev_entry = merged_convs.get(cid)
            if not isinstance(prev_entry, dict):
                merged_convs[cid] = local_entry
                continue
            loc_key = (int(local_entry.get("stepCount") or 0), str(local_entry.get("lastModifiedTime") or ""))
            rem_key = (int(prev_entry.get("stepCount") or 0), str(prev_entry.get("lastModifiedTime") or ""))
            if loc_key >= rem_key:
                merged_convs[cid] = local_entry

        pending_conv_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
        merged_convs, dropped_conv_cids = _filter_pending_conv_deletes(merged_convs, pending_conv_del)

        merged_conv_index = {
            "schemaVersion": 2,
            "conversations": merged_convs,
            "deletedConversations": merged_deleted_convs,
            "exported": conv_index.get("exported") or [],
        }
        conv_index_path = staging / "conversations-index.json"
        conv_index_path.write_text(json.dumps(merged_conv_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        artifacts.append({"remotePath": "conversations-index.json", "localPath": str(conv_index_path)})
        for exp in conv_index.get("exported") or []:
            artifacts.append({
                "remotePath": exp["archiveRel"],
                "localPath": str(staging / exp["archiveRel"]),
            })
        for cid, entry in (conv_index.get("conversations") or {}).items():
            new_hashes[f"conv:{cid}"] = entry["fingerprint"]
        for dcid in deleted_cid_set:
            new_hashes.pop(f"conv:{dcid}", None)
        conv_summary = {
            "exportedCount": len(conv_index.get("exported") or []),
            "totalIndexed": len(merged_convs),
        }

    # Tombstones & merged_items_manifest already computed before packing config-bundle.tar.gz
    prev_secrets_bundle = remote_cache_dir / SECRETS_BUNDLE_FILENAME
    if not prev_secrets_bundle.exists() and remote_cache_dir != paths.staging_pull_dir:
        prev_secrets_bundle = paths.staging_pull_dir / SECRETS_BUNDLE_FILENAME

    secrets_res = build_secrets_bundle(
        paths,
        effective_cfg,
        staging / SECRETS_BUNDLE_FILENAME,
        prev_remote_bundle=prev_secrets_bundle if prev_secrets_bundle.exists() else None,
    )
    if secrets_res.get("included"):
        artifacts.append({"remotePath": SECRETS_BUNDLE_FILENAME, "localPath": str(staging / SECRETS_BUNDLE_FILENAME)})
        secrets_index: dict[str, Any] = {
            "encrypted": bool(secrets_res.get("encrypted", False)),
            "fileIds": secrets_res.get("fileIds", []),
            "envNames": secrets_res.get("envNames", []),
        }
    else:
        secrets_index = existing_remote.get("secretsIndex") if isinstance(existing_remote.get("secretsIndex"), dict) else {}

    meta_obj = {
        "schemaVersion": 2,
        "latestDeviceId": device_id,
        "updatedAt": now_iso,
        "devices": existing_devices,
        "itemsManifest": merged_items_manifest,
        "tombstones": tombstones,
        "dependenciesManifest": deps_manifest,
        "secretsIndex": secrets_index,
    }
    meta_path = staging / "sync-meta.json"
    meta_path.write_text(json.dumps(meta_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    artifacts.insert(0, {"remotePath": "sync-meta.json", "localPath": str(meta_path)})

    # Persist staged hashes and known items so mark_pushed can commit them
    (staging / "pending-hashes.json").write_text(
        json.dumps(new_hashes, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (staging / "pending-known-items.json").write_text(
        json.dumps(known_after_push, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    transport = sync_config.get("transport", "gdrive-cli")
    drive_folder = (sync_config.get("driveFolderPath") or "").strip()
    if transport == "drive-folder" and drive_folder:
        root_dst = Path(drive_folder).expanduser() / (sync_config.get("driveRootName") or "AntigravitySync")
        if do_convs:
            for dcid in dropped_conv_cids:
                (root_dst / "conversations" / "_global" / f"{dcid}.tar.gz").unlink(missing_ok=True)
        for item in artifacts:
            dst = root_dst / item["remotePath"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item["localPath"], dst)
        sync_config["lastPushAt"] = utc_now_iso()
        sync_config["lastSyncedTransport"] = transport
        sync_config["lastSyncedHashes"] = new_hashes
        sync_config["knownSyncedItems"] = known_after_push
        sync_config["pendingRemoteDeletes"] = {}
        sync_config["pendingDeviceRemovals"] = []
        sync_config["pendingRemoteConvDeletes"] = []
        save_sync_config(paths, sync_config)
        update_progress(
            paths,
            running=False,
            stage="done",
            percent=100,
            detail="Sync completed.",
            finished_at=utc_now_iso(),
            error=None,
            pid=None,
        )
        return {
            "ok": True,
            "transport": "drive-folder",
            "syncedDirectlyTo": str(root_dst),
            "uploadedCount": len(artifacts),
            "conversations": conv_summary,
        }

    return {
        "ok": True,
        "transport": transport,
        "driveRootName": sync_config.get("driveRootName", "AntigravitySync"),
        "driveRootFolderId": sync_config.get("driveRootFolderId", ""),
        "remoteFileIds": sync_config.get("remoteFileIds", {}),
        "uploadPlan": artifacts,
        "conversations": conv_summary,
        "nextStep": "Upload artifacts via `gdrive mutate upload` / `gdrive mutate update` and then call `agy_sync_mark_pushed`.",
    }


def mark_pushed(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    drive_root_folder_id: str = "",
    remote_file_ids: dict[str, str] | None = None,
) -> dict[str, Any]:
    if drive_root_folder_id:
        sync_config["driveRootFolderId"] = drive_root_folder_id
    if remote_file_ids:
        merged_ids = dict(sync_config.get("remoteFileIds") or {})
        merged_ids.update(remote_file_ids)
        sync_config["remoteFileIds"] = merged_ids

    pending_path = paths.staging_push_dir / "pending-hashes.json"
    if pending_path.exists():
        try:
            sync_config["lastSyncedHashes"] = json.loads(pending_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    pending_items_path = paths.staging_push_dir / "pending-known-items.json"
    if pending_items_path.exists():
        try:
            sync_config["knownSyncedItems"] = json.loads(pending_items_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    sync_config["lastPushAt"] = utc_now_iso()
    sync_config["lastSyncedTransport"] = str(sync_config.get("transport") or "gdrive-cli")
    sync_config["pendingRemoteDeletes"] = {}
    sync_config["pendingDeviceRemovals"] = []
    sync_config["pendingRemoteConvDeletes"] = []
    save_sync_config(paths, sync_config)
    update_progress(
        paths,
        running=False,
        stage="done",
        percent=100,
        detail="Sync completed.",
        finished_at=utc_now_iso(),
        error=None,
        pid=None,
    )
    return {"ok": True, "lastPushAt": sync_config["lastPushAt"], "driveRootFolderId": sync_config["driveRootFolderId"]}


def plan_pull(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_meta_path: str | Path | None = None,
    remote_conv_index_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compute which bundles and shared-project conversations need to be downloaded."""
    pull_dir = resolve_remote_cache_dir(paths, sync_config)
    if not remote_meta_path and not (pull_dir / "sync-meta.json").exists() and pull_dir != paths.staging_pull_dir:
        pull_dir = paths.staging_pull_dir

    meta_file = Path(remote_meta_path) if remote_meta_path else (pull_dir / "sync-meta.json")
    if not meta_file.exists():
        return {"ok": False, "error": f"Remote sync-meta.json not found at {meta_file}"}

    update_progress(paths, stage="pull_download", percent=28, detail="Planning pull changes...")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    local_projects = discover_local_projects(paths, sync_config)
    shared_cids = compute_shared_projects(local_projects, meta.get("devices") or {}, sync_config["deviceId"])

    # Also treat any project present locally that has conversations in remote index as shared
    conv_file = Path(remote_conv_index_path) if remote_conv_index_path else (pull_dir / "conversations-index.json")
    conv_downloads: list[str] = []
    skipped_unmatched_projects: set[str] = set()
    skipped_excluded_projects: set[str] = set()
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    modules = sync_config.get("modules") or {}
    include_proj = bool(modules.get("conversations", True))
    include_global = bool(modules.get("globalConversations", True))

    if conv_file.exists() and (include_proj or include_global):
        conv_idx = json.loads(conv_file.read_text(encoding="utf-8"))
        conv_map = conv_idx.get("conversations") or {}
        rem_parent_map = {
            str(cid): str(entry.get("parentConversationId") or "")
            for cid, entry in conv_map.items()
            if isinstance(entry, dict) and entry.get("parentConversationId")
        }
        excluded_global = {str(x) for x in (sync_config.get("excludedGlobalConversations") or []) if x}
        pending_conv_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
        deleted_conv_set = set((conv_idx.get("deletedConversations") or {}).keys()) | set((sync_config.get("deletedConversations") or {}).keys())
        for cid, entry in conv_map.items():
            if str(cid) in deleted_conv_set:
                continue
            pid = entry.get("canonicalProjectId", "_global")
            if pid == "_global":
                if include_global:
                    rcid = _resolve_root_cid(str(cid), rem_parent_map)
                    if rcid not in excluded_global and rcid not in pending_conv_del and rcid not in deleted_conv_set:
                        conv_downloads.append(entry["archiveRel"])
            elif not include_proj:
                continue
            elif pid in excluded_projects:
                skipped_excluded_projects.add(pid)
            elif pid in shared_cids or pid in local_projects:
                conv_downloads.append(entry["archiveRel"])
            else:
                skipped_unmatched_projects.add(pid)

    bundles_to_dl = ["config-bundle.tar.gz", "memories-bundle.tar.gz"]
    sec_idx = meta.get("secretsIndex") or {}
    if (sync_config.get("modules") or {}).get("secrets", False) and (
        sec_idx.get("fileIds") or sec_idx.get("envNames")
    ):
        bundles_to_dl.append(SECRETS_BUNDLE_FILENAME)

    return {
        "ok": True,
        "latestDeviceId": meta.get("latestDeviceId"),
        "updatedAt": meta.get("updatedAt"),
        "sharedProjects": sorted(shared_cids | (set(local_projects.keys()) & set(shared_cids))),
        "skippedRemoteOnlyProjects": sorted(skipped_unmatched_projects),
        "skippedExcludedProjects": sorted(skipped_excluded_projects),
        "bundlesToDownload": bundles_to_dl,
        "conversationsToDownload": sorted(conv_downloads),
        "dependenciesAudit": check_dependencies(paths, manifest=meta.get("dependenciesManifest")),
    }


def _logical_enabled_by_modules(logical: str, modules: dict[str, Any]) -> bool:
    norm = logical.replace("\\", "/").lstrip("/")
    if norm.startswith("config/plugins/"):
        return bool(modules.get("plugins", True))
    if norm.startswith("agents/skills/"):
        return bool(modules.get("agentsSkills", True))
    if norm.startswith(("mempalace/", "gemini/memories/")):
        return bool(modules.get("memories", True))
    return bool(modules.get("config", True))


def _compute_preferred_project_ids(conv_root: Path) -> dict[str, str]:
    counts: dict[str, dict[str, int]] = {}
    if not conv_root.exists():
        return {}
    for meta_f in conv_root.rglob("conv-meta.json"):
        try:
            meta = json.loads(meta_f.read_text(encoding="utf-8"))
        except Exception:
            continue
        cpid = str(meta.get("canonicalProjectId") or "")
        pid = str((meta.get("row") or {}).get("project_id") or "").strip()
        if not cpid or cpid == "_global" or not _is_valid_uuid(pid):
            continue
        bucket = counts.setdefault(cpid, {})
        bucket[pid] = bucket.get(pid, 0) + 1
    return {
        cpid: max(bucket.items(), key=lambda kv: (kv[1], kv[0]))[0]
        for cpid, bucket in counts.items()
        if bucket
    }


def apply_pull(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    staging_dir: str | Path | None = None,
    dry_run: bool = False,
    auto_install_deps: bool = True,
    target_modules: list[str] | None = None,
) -> dict[str, Any]:
    """Apply downloaded bundles with automatic snapshot, 3-way merge, conflict preservation, and dep install."""
    if staging_dir:
        pull_dir = Path(staging_dir).expanduser()
    else:
        pull_dir = resolve_remote_cache_dir(paths, sync_config)

    if not pull_dir.exists():
        return {"ok": False, "error": f"Pull staging directory does not exist: {pull_dir}"}

    update_progress(paths, stage="apply_pull", percent=50, detail="Merging remote files and dependencies...")
    meta: dict[str, Any] = {}
    meta_file = pull_dir / "sync-meta.json"
    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    remote_device_id = str(meta.get("latestDeviceId") or "remote")

    base_hashes: dict[str, str] = dict(sync_config.get("lastSyncedHashes") or {})
    new_hashes: dict[str, str] = dict(base_hashes)
    ignores = _effective_ignores(sync_config)
    modules = _effective_modules(sync_config, target_modules)

    # Collect target files for snapshot if not dry_run
    snapshot_targets: list[Path] = []
    if paths.config_json_path.exists():
        snapshot_targets.append(paths.config_json_path)

    cfg_bundle = pull_dir / "config-bundle.tar.gz"
    mem_bundle = pull_dir / "memories-bundle.tar.gz"

    if not dry_run:
        for bpath in (cfg_bundle, mem_bundle):
            if not bpath.exists():
                continue
            with tarfile.open(bpath, "r:gz") as tar:
                for m in tar.getmembers():
                    if m.isfile() and m.name.startswith("files/"):
                        logical = m.name[len("files/"):]
                        dest = _logical_to_dest_path(paths, logical)
                        if dest and dest.exists():
                            snapshot_targets.append(dest)
        snap_id = create_snapshot(
            paths,
            "pre-pull",
            snapshot_targets,
            include_summaries_db=bool(modules.get("conversations", True) or modules.get("globalConversations", True)),
        )
    else:
        snap_id = ""

    file_stats = {"added": 0, "updated": 0, "unchanged": 0, "kept_local": 0, "conflicts": []}
    config_changes: list[str] = []
    deps_manifest: dict[str, Any] | None = meta.get("dependenciesManifest")

    def process_bundle(bpath: Path) -> None:
        nonlocal deps_manifest
        if not bpath.exists():
            return
        with tarfile.open(bpath, "r:gz") as tar:
            manifest_files: dict[str, Any] = {}
            if "manifest.json" in tar.getnames():
                manifest_files = json.loads(tar.extractfile("manifest.json").read().decode("utf-8")).get("files") or {}

            if "dependencies-manifest.json" in tar.getnames():
                deps_manifest = json.loads(tar.extractfile("dependencies-manifest.json").read().decode("utf-8"))

            if "config-portable.json" in tar.getnames() and modules.get("config", True):
                remote_portable = json.loads(tar.extractfile("config-portable.json").read().decode("utf-8"))
                local_cfg = {}
                if paths.config_json_path.exists():
                    try:
                        local_cfg = json.loads(paths.config_json_path.read_text(encoding="utf-8"))
                    except Exception:
                        local_cfg = {}
                merged_cfg, chg = merge_portable_into_local_config(local_cfg, remote_portable)
                config_changes.extend(chg)
                if chg and not dry_run:
                    paths.config_json_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp_c = paths.config_json_path.with_name(f"{paths.config_json_path.name}.{os.getpid()}.tmp")
                    tmp_c.write_text(json.dumps(merged_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                    os.replace(tmp_c, paths.config_json_path)

            remote_tombstones = meta.get("tombstones") or {}
            for m in tar.getmembers():
                if not is_safe_tar_member(m) or not m.name.startswith("files/"):
                    continue
                logical = m.name[len("files/"):]
                if not _logical_enabled_by_modules(logical, modules):
                    continue
                if any(item_key_matches_logical(tk, logical) for tk in remote_tombstones):
                    continue
                excluded, _ = is_excluded(logical, ignores)
                if excluded:
                    continue
                dest = _logical_to_dest_path(paths, logical)
                if dest is None or safe_join(paths.home_dir, logical.replace("gemini/", ".gemini/", 1) if logical.startswith("gemini/") else (".gemini/" + logical if logical.startswith("config/") else ("." + logical if logical.startswith(("agents/", "mempalace/")) else logical))) is None:
                    continue
                incoming_bytes = tar.extractfile(m).read()
                fmeta = manifest_files.get(logical) or {}
                remote_mtime = float(fmeta.get("mtime") or m.mtime or 0)
                base_h = base_hashes.get(logical, "")

                if dry_run:
                    if not dest.exists():
                        file_stats["added"] += 1
                    else:
                        lh = sha256_bytes(dest.read_bytes())
                        ih = sha256_bytes(incoming_bytes)
                        if lh == ih:
                            file_stats["unchanged"] += 1
                        elif base_h and lh == base_h:
                            file_stats["updated"] += 1
                        elif base_h and ih == base_h:
                            file_stats["kept_local"] += 1
                        else:
                            file_stats["conflicts"].append({"path": str(dest), "winner": "pending"})
                else:
                    res = apply_file_with_conflict_check(dest, incoming_bytes, base_h, remote_device_id, remote_mtime)
                    act = res["action"]
                    if act == "conflict":
                        file_stats["conflicts"].append(res)
                    else:
                        file_stats[act] = file_stats.get(act, 0) + 1
                    new_hashes[logical] = res["hash"]

    if modules.get("config", True) or modules.get("plugins", True) or modules.get("agentsSkills", True):
        process_bundle(cfg_bundle)
    if modules.get("memories", True):
        process_bundle(mem_bundle)

    # Conversations
    local_projects = discover_local_projects(paths, sync_config)
    conv_results: list[dict[str, Any]] = []
    registered_projects: list[dict[str, Any]] = []
    conv_root = pull_dir / "conversations"
    all_deleted_convs: dict[str, dict[str, Any]] = dict(sync_config.get("deletedConversations") or {})
    if (modules.get("conversations", True) or modules.get("globalConversations", True)) and conv_root.exists():
        indexed_rels: dict[str, str] = {}
        indexed_fps: dict[str, str] = {}
        conv_idx_file = pull_dir / "conversations-index.json"
        rem_parent_map = _load_remote_parent_map(conv_idx_file)
        remote_deleted_convs = _load_remote_deleted_convs(conv_idx_file)
        local_conv_tombstones = detect_local_deleted_conversations(paths, sync_config)
        all_deleted_convs = _prune_conv_tombstones({
            **all_deleted_convs,
            **remote_deleted_convs,
            **local_conv_tombstones,
        })
        deleted_cid_set = set(all_deleted_convs.keys())
        for dcid in remote_deleted_convs:
            delete_local_conversation(paths, dcid, dry_run=dry_run)
        for dcid in deleted_cid_set:
            new_hashes.pop(f"conv:{dcid}", None)

        if conv_idx_file.exists():
            try:
                raw_idx = json.loads(conv_idx_file.read_text(encoding="utf-8")).get("conversations") or {}
                for cid_key, entry in raw_idx.items():
                    if isinstance(entry, dict):
                        if entry.get("archiveRel"):
                            indexed_rels[str(cid_key)] = str(entry["archiveRel"])
                        if entry.get("fingerprint"):
                            indexed_fps[str(cid_key)] = str(entry["fingerprint"])
            except Exception:
                indexed_rels = {}

        for arc in sorted(conv_root.rglob("*.tar.gz")):
            cid_stem = arc.name[:-len(".tar.gz")] if arc.name.endswith(".tar.gz") else arc.stem
            canonical_rel = indexed_rels.get(cid_stem)
            if canonical_rel:
                canonical_arc = pull_dir / canonical_rel
                if canonical_arc.exists() and arc.resolve() != canonical_arc.resolve():
                    continue
            res = import_conversation_archive(
                paths, sync_config, arc, local_projects, dry_run=dry_run, parent_map=rem_parent_map, deleted_cids=deleted_cid_set
            )
            conv_results.append(res)
            rcid = str(res.get("conversationId") or cid_stem)
            if res.get("action") in ("imported", "unchanged", "kept_local") and rcid not in deleted_cid_set and indexed_fps.get(rcid):
                new_hashes[f"conv:{rcid}"] = indexed_fps[rcid]
        if modules.get("conversations", True):
            registered_projects = ensure_synced_projects_registered(paths, sync_config, local_projects, dry_run=dry_run)

    dep_result: dict[str, Any]
    if auto_install_deps and not dry_run:
        dep_result = install_dependencies(paths, manifest=deps_manifest, dry_run=False)
    else:
        dep_result = check_dependencies(paths, manifest=deps_manifest)

    if not dry_run:
        sync_config["lastPullAt"] = utc_now_iso()
        sync_config["lastSyncedHashes"] = new_hashes
        sync_config["deletedConversations"] = all_deleted_convs
        # Update knownSyncedItems for all active non-excluded items present after pull
        known = dict(sync_config.get("knownSyncedItems") or {})
        post_items = build_local_items_manifest(paths, sync_config)
        now_iso = sync_config["lastPullAt"]
        for k, item in post_items.items():
            if not item.get("excluded"):
                known[k] = {
                    "kind": item["kind"],
                    "name": item["name"],
                    "sha256": item["sha256"],
                    "syncedAt": now_iso,
                }
        sync_config["knownSyncedItems"] = known
        _auto_select_pulled_global_convs(sync_config, conv_results)
        save_sync_config(paths, sync_config)

    secrets_apply_res: dict[str, Any] | None = None
    secrets_bundle_path = pull_dir / SECRETS_BUNDLE_FILENAME
    if modules.get("secrets", False) and secrets_bundle_path.exists():
        secrets_apply_res = apply_secrets_bundle(paths, sync_config, secrets_bundle_path, dry_run=dry_run)
        sync_config = load_sync_config(paths)

    reconciliation = reconcile_inventory(paths, sync_config, remote_meta=meta)

    any_project_created = any(r.get("created") for r in registered_projects) or any(
        r.get("projectCreated") for r in conv_results
    )

    return {
        "ok": True,
        "dryRun": dry_run,
        "snapshotId": snap_id,
        "files": file_stats,
        "configChanges": config_changes,
        "restartRecommended": bool(config_changes or any_project_created),
        "conversations": conv_results,
        "registeredProjects": registered_projects,
        "dependencies": dep_result,
        "reconciliation": reconciliation,
        "secrets": secrets_apply_res,
    }


def export_unpacked_tree_for_git(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    sync_root: Path,
    target_modules: list[str] | None = None,
) -> dict[str, Any]:
    """Export unpacked incremental file tree + unpacked conversations into git mirror sync_root."""
    sync_root.mkdir(parents=True, exist_ok=True)
    modules = _effective_modules(sync_config, target_modules)
    effective_cfg = dict(sync_config)
    effective_cfg["modules"] = modules
    active_mod_set = {k for k, v in modules.items() if v}

    existing_remote: dict[str, Any] = {}
    meta_path = sync_root / "sync-meta.json"
    if meta_path.exists():
        try:
            existing_remote = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            existing_remote = {}

    existing_devices: dict[str, Any] = dict(existing_remote.get("devices") or {})
    existing_remote_items: dict[str, Any] = dict(existing_remote.get("itemsManifest") or {})
    existing_remote_tombstones: dict[str, Any] = dict(existing_remote.get("tombstones") or {})

    local_projects = discover_local_projects(paths, sync_config)
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))
    active_projects = {cid: p for cid, p in local_projects.items() if cid not in excluded_projects}
    device_id = sync_config["deviceId"]

    for rem_dev_id in set(str(x) for x in (sync_config.get("pendingDeviceRemovals") or []) if x):
        if rem_dev_id != device_id:
            existing_devices.pop(rem_dev_id, None)

    existing_devices[device_id] = {
        "deviceId": device_id,
        "deviceName": sync_config.get("deviceName", ""),
        "os": sync_config.get("os", ""),
        "updatedAt": utc_now_iso(),
        "projects": sorted(active_projects.keys()),
        "projectDetails": {
            cid: {
                "canonicalId": cid,
                "repoName": p.get("repoName", ""),
                "gitRemote": p.get("gitRemote", ""),
                "matchMethod": p.get("matchMethod", ""),
            }
            for cid, p in active_projects.items()
        },
    }

    local_items = build_local_items_manifest(paths, sync_config)
    tombstones = compute_local_tombstones(local_items, sync_config, existing_remote_tombstones)
    active_tombstone_keys = set(tombstones.keys())

    merged_items_manifest: dict[str, Any] = {
        k: v for k, v in existing_remote_items.items() if k not in active_tombstone_keys
    }
    known_after_push: dict[str, Any] = dict(sync_config.get("knownSyncedItems") or {})
    now_iso = utc_now_iso()
    for k, item in local_items.items():
        if item.get("excluded") or k in active_tombstone_keys:
            continue
        merged_items_manifest[k] = {
            "itemKey": k,
            "kind": item["kind"],
            "name": item["name"],
            "sha256": item["sha256"],
            "mtime": item["mtime"],
            "catalogId": item.get("catalogId", ""),
        }
        known_after_push[k] = {
            "kind": item["kind"],
            "name": item["name"],
            "sha256": item["sha256"],
            "syncedAt": now_iso,
        }

    tree_dir = sync_root / "tree"
    tree_dir.mkdir(parents=True, exist_ok=True)
    raw_files = _collect_config_files(paths, effective_cfg) + _collect_memory_files(paths, effective_cfg)
    active_files = [
        (logical, ap)
        for logical, ap in raw_files
        if not any(item_key_matches_logical(tk, logical) for tk in active_tombstone_keys)
    ]

    prev_hashes: dict[str, str] = dict(sync_config.get("lastSyncedHashes") or {})
    new_hashes: dict[str, str] = dict(prev_hashes)
    manifest_files: dict[str, Any] = {}
    manifest_path = sync_root / "tree-manifest.json"
    if manifest_path.exists():
        try:
            manifest_files = json.loads(manifest_path.read_text(encoding="utf-8")).get("files") or {}
        except Exception:
            manifest_files = {}

    local_logicals: set[str] = set()
    copied_count = 0
    for logical, abs_path in active_files:
        local_logicals.add(logical)
        data = abs_path.read_bytes()
        h = sha256_bytes(data)
        mtime = abs_path.stat().st_mtime
        new_hashes[logical] = h
        manifest_files[logical] = {"sha256": h, "mtime": mtime, "size": len(data)}
        dst = safe_join(tree_dir, logical)
        if dst is None:
            continue
        if not dst.exists() or sha256_bytes(dst.read_bytes()) != h:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            copied_count += 1

    # Remove files in tree/ that belong to an active pushed module and were deleted/tombstoned locally
    for existing_f in list(tree_dir.rglob("*")):
        if not existing_f.is_file():
            continue
        rel_logical = existing_f.relative_to(tree_dir).as_posix()
        is_tombstoned = any(item_key_matches_logical(tk, rel_logical) for tk in active_tombstone_keys)
        belongs_active = _module_matches_logical(rel_logical, active_mod_set)
        if is_tombstoned or (belongs_active and rel_logical not in local_logicals and rel_logical in prev_hashes and not any(item_key_matches_logical(mk, rel_logical) for mk in merged_items_manifest)):
            existing_f.unlink(missing_ok=True)
            manifest_files.pop(rel_logical, None)

    (sync_root / "tree-manifest.json").write_text(
        json.dumps({"schemaVersion": 1, "files": manifest_files}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if modules.get("config", True):
        portable_cfg: dict[str, Any] = {}
        if paths.config_json_path.exists():
            try:
                portable_cfg = extract_portable_config(json.loads(paths.config_json_path.read_text(encoding="utf-8")))
            except Exception:
                portable_cfg = {}
        (sync_root / "config-portable.json").write_text(
            json.dumps(portable_cfg, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    deps_manifest = build_dependencies_manifest(paths, sync_config)
    if deps_manifest.get("marketplacePlugins"):
        deps_manifest["marketplacePlugins"] = [
            mp for mp in deps_manifest["marketplacePlugins"]
            if f"marketplace-plugin:{mp.get('dir', '')}" not in active_tombstone_keys
        ]
    (sync_root / "dependencies-manifest.json").write_text(
        json.dumps(deps_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    conv_summary = {"exportedCount": 0, "totalIndexed": 0, "skippedOversized": []}
    do_convs = modules.get("conversations", True) or modules.get("globalConversations", True)
    if do_convs:
        conv_idx_path = sync_root / "conversations-index.json"
        existing_conv_idx: dict[str, Any] = {}
        existing_deleted_convs: dict[str, dict[str, Any]] = {}
        if conv_idx_path.exists():
            try:
                existing_conv_data = json.loads(conv_idx_path.read_text(encoding="utf-8"))
                existing_conv_idx = existing_conv_data.get("conversations") or {}
                raw_del = existing_conv_data.get("deletedConversations")
                if isinstance(raw_del, dict):
                    existing_deleted_convs = {str(k): v for k, v in raw_del.items() if k and isinstance(v, dict)}
            except Exception:
                existing_conv_idx = {}

        local_conv_tombstones = detect_local_deleted_conversations(paths, sync_config)
        merged_deleted_convs = _prune_conv_tombstones({
            **(sync_config.get("deletedConversations") or {}),
            **existing_deleted_convs,
            **local_conv_tombstones,
        })
        deleted_cid_set = set(merged_deleted_convs.keys())

        conv_res = export_conversations_unpacked(
            paths,
            sync_config,
            sync_root / "conversations",
            include_global=bool(modules.get("globalConversations", True)),
            include_projects=bool(modules.get("conversations", True)),
            deleted_cids=deleted_cid_set,
        )
        merged_convs = {k: v for k, v in existing_conv_idx.items() if k not in deleted_cid_set}
        merged_convs.update(conv_res.get("conversations") or {})
        pending_conv_del = {str(x) for x in (sync_config.get("pendingRemoteConvDeletes") or []) if x}
        merged_convs, dropped_conv_cids = _filter_pending_conv_deletes(merged_convs, pending_conv_del)
        for dcid in dropped_conv_cids:
            _purge_conv_from_sync_root(sync_root / "conversations", dcid)
        for dcid in deleted_cid_set:
            _purge_conv_from_sync_root(sync_root / "conversations", dcid)
            new_hashes.pop(f"conv:{dcid}", None)
        conv_idx_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "conversations": merged_convs,
                    "deletedConversations": merged_deleted_convs,
                },
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )
        for cid, entry in (conv_res.get("conversations") or {}).items():
            new_hashes[f"conv:{cid}"] = entry["fingerprint"]
        conv_summary = {
            "exportedCount": len(conv_res.get("exported") or []),
            "totalIndexed": len(merged_convs),
            "skippedOversized": conv_res.get("skippedOversized") or [],
        }

    secrets_res = build_secrets_bundle(
        paths,
        effective_cfg,
        sync_root / SECRETS_BUNDLE_FILENAME,
        prev_remote_bundle=(sync_root / SECRETS_BUNDLE_FILENAME) if (sync_root / SECRETS_BUNDLE_FILENAME).exists() else None,
    )
    if secrets_res.get("included"):
        secrets_index: dict[str, Any] = {
            "encrypted": bool(secrets_res.get("encrypted", False)),
            "fileIds": secrets_res.get("fileIds", []),
            "envNames": secrets_res.get("envNames", []),
        }
    else:
        secrets_index = existing_remote.get("secretsIndex") if isinstance(existing_remote.get("secretsIndex"), dict) else {}

    meta_obj = {
        "schemaVersion": 2,
        "latestDeviceId": device_id,
        "updatedAt": now_iso,
        "devices": existing_devices,
        "itemsManifest": merged_items_manifest,
        "tombstones": tombstones,
        "dependenciesManifest": deps_manifest,
        "secretsIndex": secrets_index,
    }
    meta_path.write_text(json.dumps(meta_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    legacy_removed = False
    for old_tar in (sync_root / "config-bundle.tar.gz", sync_root / "memories-bundle.tar.gz"):
        if old_tar.exists():
            old_tar.unlink(missing_ok=True)
            legacy_removed = True

    staging = paths.staging_push_dir
    staging.mkdir(parents=True, exist_ok=True)
    (staging / "pending-hashes.json").write_text(json.dumps(new_hashes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (staging / "pending-known-items.json").write_text(json.dumps(known_after_push, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "copiedFiles": copied_count,
        "legacyRemoved": legacy_removed,
        "conversations": conv_summary,
    }


def apply_pull_from_git_tree(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    sync_root: Path,
    dry_run: bool = False,
    auto_install_deps: bool = True,
    target_modules: list[str] | None = None,
) -> dict[str, Any]:
    """Pull from unpacked Git tree (with automatic fallback to legacy bundle tarballs)."""
    tree_dir = sync_root / "tree"
    has_unpacked_layout = tree_dir.exists() or (sync_root / "tree-manifest.json").exists()
    if not has_unpacked_layout:
        return apply_pull(paths, sync_config, staging_dir=sync_root, dry_run=dry_run, auto_install_deps=auto_install_deps, target_modules=target_modules)

    meta: dict[str, Any] = {}
    meta_file = sync_root / "sync-meta.json"
    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    remote_device_id = str(meta.get("latestDeviceId") or "remote")
    remote_tombstones = meta.get("tombstones") or {}
    modules = _effective_modules(sync_config, target_modules)
    active_mod_set = {k for k, v in modules.items() if v}
    ignores = _effective_ignores(sync_config)

    base_hashes: dict[str, str] = dict(sync_config.get("lastSyncedHashes") or {})
    new_hashes: dict[str, str] = dict(base_hashes)

    manifest_files: dict[str, Any] = {}
    tm_path = sync_root / "tree-manifest.json"
    if tm_path.exists():
        try:
            manifest_files = json.loads(tm_path.read_text(encoding="utf-8")).get("files") or {}
        except Exception:
            manifest_files = {}

    snapshot_targets: list[Path] = []
    if paths.config_json_path.exists():
        snapshot_targets.append(paths.config_json_path)

    candidate_files: list[tuple[str, Path]] = []
    if tree_dir.exists():
        for f in sorted(tree_dir.rglob("*")):
            if not f.is_file():
                continue
            logical = f.relative_to(tree_dir).as_posix()
            if not _module_matches_logical(logical, active_mod_set):
                continue
            if any(item_key_matches_logical(tk, logical) for tk in remote_tombstones):
                continue
            excluded, _ = is_excluded(logical, ignores)
            if excluded:
                continue
            dest = _logical_to_dest_path(paths, logical)
            if dest is None:
                continue
            candidate_files.append((logical, f))
            if dest.exists():
                snapshot_targets.append(dest)

    snap_id = ""
    if not dry_run:
        snap_id = create_snapshot(
            paths,
            "pre-pull",
            snapshot_targets,
            include_summaries_db=bool(modules.get("conversations", True) or modules.get("globalConversations", True)),
        )

    config_changes: list[str] = []
    portable_path = sync_root / "config-portable.json"
    if portable_path.exists() and modules.get("config", True):
        remote_portable = json.loads(portable_path.read_text(encoding="utf-8"))
        local_cfg = {}
        if paths.config_json_path.exists():
            try:
                local_cfg = json.loads(paths.config_json_path.read_text(encoding="utf-8"))
            except Exception:
                local_cfg = {}
        merged_cfg, chg = merge_portable_into_local_config(local_cfg, remote_portable)
        config_changes.extend(chg)
        if chg and not dry_run:
            paths.config_json_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_c = paths.config_json_path.with_name(f"{paths.config_json_path.name}.{os.getpid()}.tmp")
            tmp_c.write_text(json.dumps(merged_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp_c, paths.config_json_path)

    file_stats = {"added": 0, "updated": 0, "unchanged": 0, "kept_local": 0, "conflicts": []}
    for logical, src_f in candidate_files:
        dest = _logical_to_dest_path(paths, logical)
        if dest is None:
            continue
        incoming_bytes = src_f.read_bytes()
        fmeta = manifest_files.get(logical) or {}
        remote_mtime = float(fmeta.get("mtime") or src_f.stat().st_mtime or 0)
        base_h = base_hashes.get(logical, "")
        if not dry_run:
            res = apply_file_with_conflict_check(dest, incoming_bytes, base_h, remote_device_id, remote_mtime)
            act = res["action"]
            if act == "conflict":
                file_stats["conflicts"].append(res)
            else:
                file_stats[act] = file_stats.get(act, 0) + 1
            new_hashes[logical] = res["hash"]

    local_projects = discover_local_projects(paths, sync_config)
    conv_results: list[dict[str, Any]] = []
    registered_projects: list[dict[str, Any]] = []
    conv_root = sync_root / "conversations"
    all_deleted_convs: dict[str, dict[str, Any]] = dict(sync_config.get("deletedConversations") or {})
    if (modules.get("conversations", True) or modules.get("globalConversations", True)) and conv_root.exists():
        conv_idx_file = sync_root / "conversations-index.json"
        rem_parent_map = _load_remote_parent_map(conv_idx_file)
        remote_deleted_convs = _load_remote_deleted_convs(conv_idx_file)
        local_conv_tombstones = detect_local_deleted_conversations(paths, sync_config)
        all_deleted_convs = _prune_conv_tombstones({
            **all_deleted_convs,
            **remote_deleted_convs,
            **local_conv_tombstones,
        })
        deleted_cid_set = set(all_deleted_convs.keys())
        for dcid in remote_deleted_convs:
            delete_local_conversation(paths, dcid, dry_run=dry_run)
        for dcid in deleted_cid_set:
            new_hashes.pop(f"conv:{dcid}", None)

        indexed_fps: dict[str, str] = {}
        if conv_idx_file.exists():
            try:
                raw_idx = json.loads(conv_idx_file.read_text(encoding="utf-8")).get("conversations") or {}
                for cid_key, entry in raw_idx.items():
                    if isinstance(entry, dict) and entry.get("fingerprint"):
                        indexed_fps[str(cid_key)] = str(entry["fingerprint"])
            except Exception:
                indexed_fps = {}

        pref_pids = _compute_preferred_project_ids(conv_root)
        imported_cids: set[str] = set()
        for meta_f in sorted(conv_root.rglob("conv-meta.json")):
            c_dir = meta_f.parent
            imported_cids.add(c_dir.name)
            res = import_conversation_dir(
                paths,
                sync_config,
                c_dir,
                local_projects,
                dry_run=dry_run,
                parent_map=rem_parent_map,
                preferred_project_ids=pref_pids,
                deleted_cids=deleted_cid_set,
            )
            conv_results.append(res)
            rcid = str(res.get("conversationId") or c_dir.name)
            if res.get("action") in ("imported", "unchanged", "kept_local") and rcid not in deleted_cid_set:
                fp = indexed_fps.get(rcid)
                if not fp:
                    try:
                        fp = str(json.loads(meta_f.read_text(encoding="utf-8")).get("fingerprint") or "")
                    except Exception:
                        fp = ""
                if fp:
                    new_hashes[f"conv:{rcid}"] = fp
        for arc in sorted(conv_root.rglob("*.tar.gz")):
            cid_stem = arc.name[:-len(".tar.gz")] if arc.name.endswith(".tar.gz") else arc.stem
            if cid_stem in imported_cids:
                continue
            res = import_conversation_archive(
                paths,
                sync_config,
                arc,
                local_projects,
                dry_run=dry_run,
                parent_map=rem_parent_map,
                preferred_project_ids=pref_pids,
                deleted_cids=deleted_cid_set,
            )
            conv_results.append(res)
            rcid = str(res.get("conversationId") or cid_stem)
            if res.get("action") in ("imported", "unchanged", "kept_local") and rcid not in deleted_cid_set and indexed_fps.get(rcid):
                new_hashes[f"conv:{rcid}"] = indexed_fps[rcid]
        if modules.get("conversations", True):
            registered_projects = ensure_synced_projects_registered(paths, sync_config, local_projects, dry_run=dry_run)

    deps_manifest = meta.get("dependenciesManifest")
    dm_path = sync_root / "dependencies-manifest.json"
    if dm_path.exists():
        try:
            deps_manifest = json.loads(dm_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    if auto_install_deps and not dry_run and ("plugins" in active_mod_set or "config" in active_mod_set or "agentsSkills" in active_mod_set):
        dep_result = install_dependencies(paths, manifest=deps_manifest, dry_run=False)
    else:
        dep_result = check_dependencies(paths, manifest=deps_manifest)

    if not dry_run:
        sync_config["lastPullAt"] = utc_now_iso()
        sync_config["lastSyncedTransport"] = sync_config.get("transport", "git-repo")
        sync_config["lastSyncedHashes"] = new_hashes
        sync_config["deletedConversations"] = all_deleted_convs
        known = dict(sync_config.get("knownSyncedItems") or {})
        post_items = build_local_items_manifest(paths, sync_config)
        now_iso = sync_config["lastPullAt"]
        for k, item in post_items.items():
            if not item.get("excluded"):
                known[k] = {
                    "kind": item["kind"],
                    "name": item["name"],
                    "sha256": item["sha256"],
                    "syncedAt": now_iso,
                }
        sync_config["knownSyncedItems"] = known
        _auto_select_pulled_global_convs(sync_config, conv_results)
        save_sync_config(paths, sync_config)

    secrets_apply_res: dict[str, Any] | None = None
    secrets_bundle_path = sync_root / SECRETS_BUNDLE_FILENAME
    if modules.get("secrets", False) and secrets_bundle_path.exists():
        secrets_apply_res = apply_secrets_bundle(paths, sync_config, secrets_bundle_path, dry_run=dry_run)
        sync_config = load_sync_config(paths)

    reconciliation = reconcile_inventory(paths, sync_config, remote_meta=meta)
    any_project_created = any(r.get("created") for r in registered_projects) or any(
        r.get("projectCreated") for r in conv_results
    )

    return {
        "ok": True,
        "dryRun": dry_run,
        "snapshotId": snap_id,
        "files": file_stats,
        "configChanges": config_changes,
        "restartRecommended": bool(config_changes or any_project_created),
        "conversations": conv_results,
        "registeredProjects": registered_projects,
        "dependencies": dep_result,
        "reconciliation": reconciliation,
        "secrets": secrets_apply_res,
    }
