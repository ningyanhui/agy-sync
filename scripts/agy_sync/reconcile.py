"""Itemized Skills/Plugins/Rules inventory reconciliation and tombstone deletion confirmation."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path
from typing import Any

from .config_store import save_sync_config, utc_now_iso
from .deps_provisioner import is_marketplace_plugin_entry
from .paths import SyncPaths, is_safe_tar_member, resolve_remote_cache_dir, safe_join
from .secrets_filter import is_excluded
from .snapshots import create_snapshot


def _hash_file_list(root: Path, logical_prefix: str, user_ignores: list[str]) -> tuple[str, float, int]:
    """Compute deterministic sha256, latest mtime, and file count for a directory or single file."""
    if root.is_file():
        data = root.read_bytes()
        return hashlib.sha256(data).hexdigest(), root.stat().st_mtime, 1

    h = hashlib.sha256()
    latest_mtime = 0.0
    count = 0
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(root).as_posix()
        logical = f"{logical_prefix}/{rel}"
        excluded, _ = is_excluded(logical, user_ignores)
        if excluded:
            continue
        data = f.read_bytes()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(data).hexdigest().encode("ascii"))
        h.update(b"\n")
        latest_mtime = max(latest_mtime, f.stat().st_mtime)
        count += 1
    return h.hexdigest(), latest_mtime, count


def excluded_items_to_ignore_patterns(excluded_items: dict[str, list[str]] | None) -> list[str]:
    """Convert excludedItems map into logical path glob patterns."""
    if not isinstance(excluded_items, dict):
        return []
    patterns: list[str] = []
    all_keys: list[str] = []
    for bucket in ("skills", "plugins", "rules"):
        vals = excluded_items.get(bucket)
        if isinstance(vals, list):
            all_keys.extend(str(x) for x in vals if x)

    for key in all_keys:
        if key.startswith("agents-skill:"):
            name = key[len("agents-skill:"):]
            patterns.append(f"agents/skills/{name}/**")
        elif key.startswith("config-skill:"):
            name = key[len("config-skill:"):]
            patterns.append(f"config/skills/{name}/**")
        elif key.startswith("custom-plugin:"):
            name = key[len("custom-plugin:"):]
            patterns.append(f"config/plugins/{name}/**")
        elif key.startswith("rule:"):
            rel = key[len("rule:"):].lstrip("/")
            patterns.append(f"config/rules/{rel}")
    return patterns


def _item_bucket(item_key: str) -> str:
    if item_key.startswith(("agents-skill:", "config-skill:")):
        return "skills"
    if item_key.startswith(("custom-plugin:", "marketplace-plugin:")):
        return "plugins"
    return "rules"


def _is_item_excluded(item_key: str, sync_config: dict[str, Any]) -> bool:
    exc = sync_config.get("excludedItems") or {}
    bucket = _item_bucket(item_key)
    if item_key in (exc.get(bucket) or []):
        return True
    # Also check legacy ignorePatterns
    patterns = sync_config.get("ignorePatterns") or []
    sample_logical = item_key_to_logical_sample(item_key)
    if sample_logical:
        blocked, reason = is_excluded(sample_logical, patterns)
        if blocked and reason.startswith("user_ignore:"):
            return True
    return False


def item_key_to_logical_sample(item_key: str) -> str:
    if item_key.startswith("agents-skill:"):
        return f"agents/skills/{item_key[len('agents-skill:'):]}/SKILL.md"
    if item_key.startswith("config-skill:"):
        return f"config/skills/{item_key[len('config-skill:'):]}/SKILL.md"
    if item_key.startswith("custom-plugin:"):
        return f"config/plugins/{item_key[len('custom-plugin:'):]}/plugin.json"
    if item_key.startswith("rule:"):
        return f"config/rules/{item_key[len('rule:'):]}"
    return ""


def item_key_to_local_path(paths: SyncPaths, item_key: str) -> Path | None:
    if item_key.startswith("agents-skill:"):
        return safe_join(paths.agents_dir / "skills", item_key[len("agents-skill:"):])
    if item_key.startswith("config-skill:"):
        return safe_join(paths.config_dir / "skills", item_key[len("config-skill:"):])
    if item_key.startswith(("custom-plugin:", "marketplace-plugin:")):
        name = item_key.split(":", 1)[1]
        return safe_join(paths.config_dir / "plugins", name)
    if item_key.startswith("rule:"):
        return safe_join(paths.config_dir / "rules", item_key[len("rule:"):])
    return None


def item_key_matches_logical(item_key: str, logical: str) -> bool:
    """Return True if a logical tar archive path belongs to item_key."""
    norm = logical.lstrip("/")
    if item_key.startswith("agents-skill:"):
        name = item_key[len("agents-skill:"):]
        return norm == f"agents/skills/{name}" or norm.startswith(f"agents/skills/{name}/")
    if item_key.startswith("config-skill:"):
        name = item_key[len("config-skill:"):]
        return norm == f"config/skills/{name}" or norm.startswith(f"config/skills/{name}/")
    if item_key.startswith("custom-plugin:"):
        name = item_key[len("custom-plugin:"):]
        return norm == f"config/plugins/{name}" or norm.startswith(f"config/plugins/{name}/")
    if item_key.startswith("rule:"):
        rel = item_key[len("rule:"):].lstrip("/")
        return norm == f"config/rules/{rel}"
    return False


def build_local_items_manifest(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Enumerate all local Skills, Plugins, and Rules with deterministic content hashes."""
    user_ignores = list(sync_config.get("ignorePatterns") or [])
    items: dict[str, dict[str, Any]] = {}

    # 1. Rules
    rules_dir = paths.config_dir / "rules"
    if rules_dir.exists():
        for f in sorted(rules_dir.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(rules_dir).as_posix()
            logical = f"config/rules/{rel}"
            excluded_sec, _ = is_excluded(logical, user_ignores)
            if excluded_sec:
                continue
            key = f"rule:{rel}"
            digest, mtime, cnt = _hash_file_list(f, logical, user_ignores)
            items[key] = {
                "itemKey": key,
                "kind": "rule",
                "name": rel,
                "sha256": digest,
                "mtime": mtime,
                "fileCount": cnt,
                "excluded": _is_item_excluded(key, sync_config),
            }

    # 2. Config Skills & Agents Skills
    for prefix, kind, root in (
        ("config-skill", "config-skill", paths.config_dir / "skills"),
        ("agents-skill", "agents-skill", paths.agents_dir / "skills"),
    ):
        if not root.exists():
            continue
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            key = f"{prefix}:{d.name}"
            logical_prefix = f"config/skills/{d.name}" if kind == "config-skill" else f"agents/skills/{d.name}"
            digest, mtime, cnt = _hash_file_list(d, logical_prefix, user_ignores)
            items[key] = {
                "itemKey": key,
                "kind": kind,
                "name": d.name,
                "sha256": digest,
                "mtime": mtime,
                "fileCount": cnt,
                "excluded": _is_item_excluded(key, sync_config),
            }

    # 3. Plugins (Marketplace vs Custom)
    cfg_plugins: dict[str, Any] = {}
    if paths.config_json_path.exists():
        try:
            cfg_plugins = (json.loads(paths.config_json_path.read_text(encoding="utf-8")).get("plugins")) or {}
        except Exception:
            cfg_plugins = {}

    plugins_root = paths.config_dir / "plugins"
    if plugins_root.exists():
        for p_dir in sorted(plugins_root.iterdir()):
            if not p_dir.is_dir() or p_dir.name == "agy-sync":
                continue
            p_entry = cfg_plugins.get(p_dir.name) or {}
            installed_from = p_entry.get("installedFrom") if isinstance(p_entry, dict) else None
            if is_marketplace_plugin_entry(p_dir.name, p_entry):
                key = f"marketplace-plugin:{p_dir.name}"
                catalog_id = (installed_from or {}).get("id", "")
                enabled = bool(p_entry.get("enabled", True)) if isinstance(p_entry, dict) else True
                digest = hashlib.sha256(f"{p_dir.name}|{catalog_id}|{enabled}".encode("utf-8")).hexdigest()
                items[key] = {
                    "itemKey": key,
                    "kind": "marketplace-plugin",
                    "name": p_dir.name,
                    "catalogId": catalog_id,
                    "enabled": enabled,
                    "sha256": digest,
                    "mtime": p_dir.stat().st_mtime,
                    "fileCount": 1,
                    "excluded": _is_item_excluded(key, sync_config),
                }
            else:
                key = f"custom-plugin:{p_dir.name}"
                digest, mtime, cnt = _hash_file_list(p_dir, f"config/plugins/{p_dir.name}", user_ignores)
                items[key] = {
                    "itemKey": key,
                    "kind": "custom-plugin",
                    "name": p_dir.name,
                    "sha256": digest,
                    "mtime": mtime,
                    "fileCount": cnt,
                    "excluded": _is_item_excluded(key, sync_config),
                }

    return items


def compute_local_tombstones(
    local_items: dict[str, dict[str, Any]],
    sync_config: dict[str, Any],
    existing_remote_tombstones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect deleted items and merge queued remote deletes while preventing tombstone resurrection."""
    tombstones = dict(existing_remote_tombstones or {})
    known: dict[str, Any] = sync_config.get("knownSyncedItems") or {}
    dismissed: dict[str, str] = sync_config.get("dismissedTombstones") or {}
    pending_remote: dict[str, Any] = sync_config.get("pendingRemoteDeletes") or {}
    device_id = str(sync_config.get("deviceId") or "local")

    # Only clear an existing remote tombstone if this device explicitly chose keep_local (dismissed it)
    for key in list(tombstones.keys()):
        if key in local_items and dismissed.get(key) == (tombstones[key] or {}).get("deletedAt"):
            tombstones.pop(key, None)

    for key, entry in pending_remote.items():
        if isinstance(entry, dict):
            tombstones[key] = dict(entry)

    for key, meta in known.items():
        if key not in local_items and not _is_item_excluded(key, sync_config):
            # Do not tombstone if the plugin was reclassified between marketplace-plugin and custom-plugin
            if key.startswith("marketplace-plugin:") and f"custom-plugin:{key.split(':', 1)[1]}" in local_items:
                tombstones.pop(key, None)
                continue
            if key.startswith("custom-plugin:") and f"marketplace-plugin:{key.split(':', 1)[1]}" in local_items:
                tombstones.pop(key, None)
                continue
            if key not in tombstones:
                tombstones[key] = {
                    "itemKey": key,
                    "kind": (meta or {}).get("kind", key.split(":", 1)[0]),
                    "name": (meta or {}).get("name", key.split(":", 1)[-1]),
                    "deletedBy": device_id,
                    "deletedAt": utc_now_iso(),
                }
    return tombstones


def _load_remote_meta(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, Any]:
    pull_dir = resolve_remote_cache_dir(paths, sync_config)
    meta_file = pull_dir / "sync-meta.json"
    if not meta_file.exists() and pull_dir != paths.staging_pull_dir:
        meta_file = paths.staging_pull_dir / "sync-meta.json"
    if not meta_file.exists():
        return {}
    try:
        return json.loads(meta_file.read_text(encoding="utf-8"))
    except Exception:
        return {}


def reconcile_inventory(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare local Skills/Plugins/Rules against remote itemsManifest and tombstones."""
    if remote_meta is None:
        remote_meta = _load_remote_meta(paths, sync_config)

    local_items = build_local_items_manifest(paths, sync_config)
    remote_items: dict[str, Any] = remote_meta.get("itemsManifest") or {}
    remote_tombstones: dict[str, Any] = remote_meta.get("tombstones") or {}
    dismissed: dict[str, str] = sync_config.get("dismissedTombstones") or {}

    all_keys = sorted(set(local_items.keys()) | set(remote_items.keys()) | set(remote_tombstones.keys()))
    records: list[dict[str, Any]] = []
    counts = {
        "synced": 0,
        "local_only": 0,
        "remote_only": 0,
        "conflict": 0,
        "remote_deleted": 0,
        "excluded": 0,
    }
    pending_deletions: list[dict[str, Any]] = []
    pending_conflicts: list[dict[str, Any]] = []

    for key in all_keys:
        loc = local_items.get(key)
        rem = remote_items.get(key)
        tomb = remote_tombstones.get(key)
        # Skip legacy catalog-less marketplace-plugin entry superseded by custom-plugin
        if key.startswith("marketplace-plugin:") and not loc:
            pname = key.split(":", 1)[1]
            rem_cid = str((rem or {}).get("catalogId") or "").strip()
            if not rem_cid and (f"custom-plugin:{pname}" in local_items or f"custom-plugin:{pname}" in remote_items):
                continue
        is_exc = bool((loc and loc.get("excluded")) or _is_item_excluded(key, sync_config))

        if is_exc:
            status = "excluded"
        elif loc and tomb and dismissed.get(key) != tomb.get("deletedAt"):
            status = "remote_deleted"
        elif loc and rem:
            if loc.get("sha256") == rem.get("sha256"):
                status = "synced"
            elif loc.get("kind") == "marketplace-plugin":
                status = "synced"
            else:
                status = "conflict"
        elif loc and not rem:
            status = "local_only"
        elif rem and not loc:
            status = "remote_only"
        else:
            # Tombstone for an item already absent locally
            continue

        counts[status] += 1
        meta_src = loc or rem or tomb or {}
        rec = {
            "itemKey": key,
            "kind": meta_src.get("kind", key.split(":", 1)[0]),
            "name": meta_src.get("name", key.split(":", 1)[-1]),
            "status": status,
            "excluded": is_exc,
            "localSha": (loc or {}).get("sha256", ""),
            "remoteSha": (rem or {}).get("sha256", ""),
            "localMtime": (loc or {}).get("mtime", 0),
            "remoteMtime": (rem or {}).get("mtime", 0),
            "catalogId": (loc or rem or {}).get("catalogId", ""),
            "tombstone": tomb,
        }
        records.append(rec)
        if status == "remote_deleted":
            pending_deletions.append(rec)
        elif status == "conflict":
            pending_conflicts.append(rec)

    return {
        "ok": True,
        "hasRemoteMeta": bool(remote_meta),
        "counts": counts,
        "items": records,
        "pendingDeletions": pending_deletions,
        "pendingConflicts": pending_conflicts,
        "pendingRemoteDeletes": sorted(
            (v for v in (sync_config.get("pendingRemoteDeletes") or {}).values() if isinstance(v, dict)),
            key=lambda x: str(x.get("itemKey") or ""),
        ),
        "pendingDeviceRemovals": list(sync_config.get("pendingDeviceRemovals") or []),
    }


def toggle_item_exclusion(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    excluded: bool,
) -> dict[str, Any]:
    """Toggle whether an individual Skill, Plugin, or Rule participates in sync."""
    exc = dict(sync_config.get("excludedItems") or {"skills": [], "plugins": [], "rules": []})
    bucket = _item_bucket(item_key)
    cur_list = list(exc.get(bucket) or [])

    if excluded and item_key not in cur_list:
        cur_list.append(item_key)
    elif not excluded and item_key in cur_list:
        cur_list.remove(item_key)

    exc[bucket] = sorted(set(cur_list))
    sync_config["excludedItems"] = exc
    save_sync_config(paths, sync_config)
    return {"ok": True, "itemKey": item_key, "excluded": excluded, "excludedItems": exc}


def resolve_remote_deletion(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    action: str,
) -> dict[str, Any]:
    """Confirm deleting a remotely tombstoned item locally (with snapshot) or keep it locally."""
    remote_meta = _load_remote_meta(paths, sync_config)
    tomb = (remote_meta.get("tombstones") or {}).get(item_key) or {}
    deleted_at = tomb.get("deletedAt") or utc_now_iso()

    if action == "keep_local":
        dismissed = dict(sync_config.get("dismissedTombstones") or {})
        dismissed[item_key] = deleted_at
        sync_config["dismissedTombstones"] = dismissed
        save_sync_config(paths, sync_config)
        return {"ok": True, "itemKey": item_key, "action": "keep_local"}

    if action != "delete":
        return {"ok": False, "error": f"Unknown deletion action: {action}"}

    target = item_key_to_local_path(paths, item_key)
    if target is None or not target.exists():
        known = dict(sync_config.get("knownSyncedItems") or {})
        known.pop(item_key, None)
        sync_config["knownSyncedItems"] = known
        save_sync_config(paths, sync_config)
        return {"ok": True, "itemKey": item_key, "action": "already_absent"}

    if item_key.startswith("marketplace-plugin:"):
        return {
            "ok": False,
            "error": "Marketplace plugins must be disabled or uninstalled from the Customizations UI.",
        }

    snap_targets = [target] if target.is_file() else [f for f in target.rglob("*") if f.is_file()]
    snap_id = create_snapshot(paths, f"del-{target.name}", snap_targets)

    if target.is_file():
        target.unlink()
    else:
        shutil.rmtree(target)

    known = dict(sync_config.get("knownSyncedItems") or {})
    known.pop(item_key, None)
    sync_config["knownSyncedItems"] = known
    save_sync_config(paths, sync_config)
    return {
        "ok": True,
        "itemKey": item_key,
        "action": "deleted",
        "snapshotId": snap_id,
        "removedPath": str(target),
    }


def _read_remote_item_files(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    staging_dir: str | Path | None = None,
) -> tuple[dict[str, bytes] | None, str]:
    """Read remote files for item_key from unpacked Git tree or config-bundle.tar.gz."""
    if staging_dir:
        pull_dir = Path(staging_dir).expanduser()
    else:
        pull_dir = resolve_remote_cache_dir(paths, sync_config)
        if (
            not (pull_dir / "tree").exists()
            and not (pull_dir / "config-bundle.tar.gz").exists()
            and pull_dir != paths.staging_pull_dir
        ):
            pull_dir = paths.staging_pull_dir

    sample = item_key_to_logical_sample(item_key)
    if not sample:
        return None, f"Unsupported itemKey: {item_key}"

    tree_dir = pull_dir / "tree"
    cfg_bundle = pull_dir / "config-bundle.tar.gz"
    user_ignores = list(sync_config.get("ignorePatterns") or [])
    out: dict[str, bytes] = {}

    if tree_dir.exists():
        if item_key.startswith("rule:"):
            src_f = safe_join(tree_dir, sample)
            if src_f is not None and src_f.exists() and src_f.is_file():
                out[Path(sample).name] = src_f.read_bytes()
        else:
            logical_dir = sample.rsplit("/", 1)[0]
            src_dir = safe_join(tree_dir, logical_dir)
            if src_dir is not None and src_dir.exists() and src_dir.is_dir():
                for f in sorted(src_dir.rglob("*")):
                    if not f.is_file():
                        continue
                    rel = f.relative_to(src_dir).as_posix()
                    excluded, _ = is_excluded(f"{logical_dir}/{rel}", user_ignores)
                    if not excluded:
                        out[rel] = f.read_bytes()
        return out, ""

    if cfg_bundle.exists():
        match_prefix = f"files/{sample}" if item_key.startswith("rule:") else f"files/{sample.rsplit('/', 1)[0]}/"
        with tarfile.open(cfg_bundle, "r:gz") as tar:
            for m in tar.getmembers():
                if not is_safe_tar_member(m):
                    continue
                if item_key.startswith("rule:") and m.name == match_prefix:
                    out[Path(sample).name] = tar.extractfile(m).read()
                elif not item_key.startswith("rule:") and m.name.startswith(match_prefix):
                    rel = m.name[len(match_prefix):]
                    if rel and ".." not in rel.split("/"):
                        out[rel] = tar.extractfile(m).read()
        return out, ""

    return None, f"No remote cache (tree/ or config-bundle.tar.gz) found at {pull_dir}"


def _is_binary_bytes(data: bytes | None) -> bool:
    if not data:
        return False
    if b"\x00" in data[:8192]:
        return True
    try:
        data.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def build_file_diff_entry(
    rel: str,
    local_bytes: bytes | None,
    remote_bytes: bytes | None,
    max_diff_lines: int = 300,
) -> dict[str, Any]:
    """Build a structured unified-diff entry comparing remote (cloud) vs local bytes."""
    if local_bytes is not None and remote_bytes is not None:
        status = "modified"
    elif local_bytes is not None:
        status = "local_only"
    else:
        status = "remote_only"

    is_bin = _is_binary_bytes(local_bytes) or _is_binary_bytes(remote_bytes)
    added = 0
    removed = 0
    truncated = False
    diff_lines: list[str] = []

    if not is_bin:
        rem_lines = (remote_bytes or b"").decode("utf-8", errors="replace").splitlines()
        loc_lines = (local_bytes or b"").decode("utf-8", errors="replace").splitlines()
        raw_diff = list(
            difflib.unified_diff(
                rem_lines,
                loc_lines,
                fromfile=f"cloud/{rel}",
                tofile=f"local/{rel}",
                lineterm="",
                n=3,
            )
        )
        for line in raw_diff:
            if line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                removed += 1
        if len(raw_diff) > max_diff_lines:
            truncated = True
            diff_lines = raw_diff[:max_diff_lines]
        else:
            diff_lines = raw_diff

    return {
        "path": rel,
        "status": status,
        "isBinary": is_bin,
        "localSize": len(local_bytes) if local_bytes is not None else 0,
        "remoteSize": len(remote_bytes) if remote_bytes is not None else 0,
        "addedLines": added,
        "removedLines": removed,
        "truncated": truncated,
        "diffLines": diff_lines,
    }


def diff_reconcile_item(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    staging_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Compute file-level diffs between local and remote versions of a Skill/Plugin/Rule."""
    target = item_key_to_local_path(paths, item_key)
    if target is None:
        return {"ok": False, "error": f"Unsupported itemKey: {item_key}"}
    if item_key.startswith("marketplace-plugin:"):
        return {"ok": False, "error": "Marketplace plugins sync manifest & enabled state only."}

    remote_map, err = _read_remote_item_files(paths, sync_config, item_key, staging_dir=staging_dir)
    if remote_map is None:
        return {"ok": False, "error": err}

    user_ignores = list(sync_config.get("ignorePatterns") or [])
    local_map: dict[str, bytes] = {}
    if target.exists():
        if target.is_file():
            local_map[target.name] = target.read_bytes()
        elif target.is_dir():
            sample = item_key_to_logical_sample(item_key)
            logical_dir = sample.rsplit("/", 1)[0]
            for f in sorted(target.rglob("*")):
                if not f.is_file():
                    continue
                rel = f.relative_to(target).as_posix()
                excluded, _ = is_excluded(f"{logical_dir}/{rel}", user_ignores)
                if not excluded:
                    local_map[rel] = f.read_bytes()

    entries: list[dict[str, Any]] = []
    counts = {"modified": 0, "localOnly": 0, "remoteOnly": 0, "total": 0}
    for rel in sorted(set(local_map.keys()) | set(remote_map.keys())):
        lb = local_map.get(rel)
        rb = remote_map.get(rel)
        if lb is not None and rb is not None:
            if hashlib.sha256(lb).hexdigest() == hashlib.sha256(rb).hexdigest():
                continue
        entry = build_file_diff_entry(rel, lb, rb)
        entries.append(entry)
        counts["total"] += 1
        if entry["status"] == "modified":
            counts["modified"] += 1
        elif entry["status"] == "local_only":
            counts["localOnly"] += 1
        else:
            counts["remoteOnly"] += 1

    order = {"modified": 0, "local_only": 1, "remote_only": 2}
    entries.sort(key=lambda e: (order.get(e["status"], 9), e["path"]))
    return {
        "ok": True,
        "mode": "item",
        "itemKey": item_key,
        "counts": counts,
        "files": entries,
    }


def resolve_item_conflict(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    choice: str,
    staging_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve a conflicted item by keeping local or applying remote version from staged bundle or Git tree."""
    target = item_key_to_local_path(paths, item_key)
    if target is None:
        return {"ok": False, "error": f"Unsupported itemKey: {item_key}"}

    if choice == "keep_local":
        if target.exists():
            search_root = target.parent if target.is_file() else target
            prefix = f"{target.stem}.sync-conflict-" if target.is_file() else ".sync-conflict-"
            for f in search_root.rglob("*"):
                if f.is_file() and (prefix in f.name):
                    f.unlink(missing_ok=True)
        return {"ok": True, "itemKey": item_key, "choice": "keep_local"}

    if choice != "use_remote":
        return {"ok": False, "error": f"Unknown conflict choice: {choice}"}

    remote_map, err = _read_remote_item_files(paths, sync_config, item_key, staging_dir=staging_dir)
    if remote_map is None:
        return {"ok": False, "error": err}

    snap_targets = (
        [target] if target.is_file() else ([f for f in target.rglob("*") if f.is_file()] if target.exists() else [])
    )
    snap_id = create_snapshot(paths, f"resolve-{target.name}", snap_targets)

    restored = 0
    if item_key.startswith("rule:"):
        data = next(iter(remote_map.values()), None)
        if data is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f"{target.name}.{os.getpid()}.agy-sync.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            restored = 1
    else:
        for rel, data in remote_map.items():
            dst = safe_join(target, rel)
            if dst is None:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(f"{dst.name}.{os.getpid()}.agy-sync.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, dst)
            restored += 1

    return {"ok": True, "itemKey": item_key, "choice": "use_remote", "snapshotId": snap_id, "restoredFiles": restored}


def queue_remote_item_delete(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
    delete_local: bool = False,
) -> dict[str, Any]:
    """Queue a remote item deletion (tombstone) and optionally snapshot-delete the local copy."""
    key = str(item_key or "").strip()
    if not key:
        return {"ok": False, "error": "itemKey is required"}

    if key.startswith("marketplace-plugin:"):
        delete_local = False

    snap_id = ""
    if delete_local:
        target = item_key_to_local_path(paths, key)
        if target is not None and target.exists():
            snap_targets = [target] if target.is_file() else [f for f in target.rglob("*") if f.is_file()]
            snap_id = create_snapshot(paths, f"remote-del-{target.name}", snap_targets)
            if target.is_file():
                target.unlink()
            else:
                shutil.rmtree(target)
        known = dict(sync_config.get("knownSyncedItems") or {})
        known.pop(key, None)
        sync_config["knownSyncedItems"] = known
    else:
        toggle_item_exclusion(paths, sync_config, key, True)

    kind, _, name = key.partition(":")
    pending = dict(sync_config.get("pendingRemoteDeletes") or {})
    pending[key] = {
        "itemKey": key,
        "kind": kind,
        "name": name or key,
        "deletedBy": str(sync_config.get("deviceId") or "local"),
        "deletedAt": utc_now_iso(),
    }
    sync_config["pendingRemoteDeletes"] = pending
    dismissed = dict(sync_config.get("dismissedTombstones") or {})
    dismissed.pop(key, None)
    sync_config["dismissedTombstones"] = dismissed
    save_sync_config(paths, sync_config)
    return {"ok": True, "itemKey": key, "deleteLocal": delete_local, "snapshotId": snap_id}


def cancel_pending_remote_delete(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    item_key: str,
) -> dict[str, Any]:
    pending = dict(sync_config.get("pendingRemoteDeletes") or {})
    pending.pop(str(item_key or ""), None)
    sync_config["pendingRemoteDeletes"] = pending
    save_sync_config(paths, sync_config)
    return {"ok": True, "itemKey": item_key}


def queue_remote_device_removal(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    target_device_id: str,
) -> dict[str, Any]:
    dev_id = str(target_device_id or "").strip()
    if not dev_id:
        return {"ok": False, "error": "deviceId is required"}
    if dev_id == str(sync_config.get("deviceId") or ""):
        return {"ok": False, "error": "Cannot remove the current device from itself."}
    removals = set(str(x) for x in (sync_config.get("pendingDeviceRemovals") or []) if x)
    removals.add(dev_id)
    sync_config["pendingDeviceRemovals"] = sorted(removals)
    save_sync_config(paths, sync_config)
    return {"ok": True, "deviceId": dev_id}


def cancel_pending_device_removal(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    target_device_id: str,
) -> dict[str, Any]:
    dev_id = str(target_device_id or "").strip()
    removals = [str(x) for x in (sync_config.get("pendingDeviceRemovals") or []) if x and x != dev_id]
    sync_config["pendingDeviceRemovals"] = removals
    save_sync_config(paths, sync_config)
    return {"ok": True, "deviceId": dev_id}


def list_connected_devices(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_meta: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if remote_meta is None:
        remote_meta = _load_remote_meta(paths, sync_config)
    cur_id = str(sync_config.get("deviceId") or "")
    pending_rem = set(str(x) for x in (sync_config.get("pendingDeviceRemovals") or []) if x)
    devices_map: dict[str, dict[str, Any]] = {}

    for dev_id, info in (remote_meta.get("devices") or {}).items():
        if not isinstance(info, dict):
            continue
        devices_map[dev_id] = {
            "deviceId": dev_id,
            "deviceName": str(info.get("deviceName") or dev_id),
            "os": str(info.get("os") or ""),
            "updatedAt": str(info.get("updatedAt") or ""),
            "projectCount": len(info.get("projects") or []),
            "isCurrent": dev_id == cur_id,
            "pendingRemoval": dev_id in pending_rem,
        }

    if cur_id and cur_id not in devices_map:
        devices_map[cur_id] = {
            "deviceId": cur_id,
            "deviceName": str(sync_config.get("deviceName") or cur_id),
            "os": str(sync_config.get("os") or ""),
            "updatedAt": str(sync_config.get("lastPushAt") or sync_config.get("lastPullAt") or ""),
            "projectCount": 0,
            "isCurrent": True,
            "pendingRemoval": False,
        }

    return sorted(
        devices_map.values(),
        key=lambda d: (0 if d["isCurrent"] else 1, -(len(d.get("updatedAt") or "") > 0), d.get("deviceName", "")),
    )
