"""Cross-OS project matching via normalized Git remotes and manual bindings."""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import json
import uuid
from pathlib import Path
from typing import Any

from .paths import SyncPaths, file_uri_to_path, normalize_compare_path, path_to_file_uri, resolve_remote_cache_dir


def normalize_git_remote(url: str) -> str:
    """Normalize SSH/HTTPS Git remote URLs into a canonical cross-OS identifier."""
    raw = (url or "").strip()
    if not raw:
        return ""
    # git@github.com:User/Repo.git -> github.com/user/repo
    ssh_match = re.match(r"^git@([^:]+):(.+)$", raw)
    if ssh_match:
        host = ssh_match.group(1).lower()
        path = ssh_match.group(2)
    else:
        # https://user@github.com/User/Repo.git or ssh://git@github.com/User/Repo
        cleaned = re.sub(r"^[a-zA-Z+]+://(?:[^@/]+@)?", "", raw)
        parts = cleaned.split("/", 1)
        host = parts[0].lower()
        path = parts[1] if len(parts) > 1 else ""
    path = re.sub(r"\.git$", "", path, flags=re.IGNORECASE).strip("/").lower()
    if not host or not path:
        return ""
    return f"git:{host}/{path}"


_NO_WINDOW_KWARGS: dict[str, Any] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW}
    if hasattr(subprocess, "CREATE_NO_WINDOW")
    else {}
)


def get_git_remote_origin(local_path: Path) -> str:
    """Return raw git remote origin URL if local_path is a git repo, else empty string."""
    if not local_path.exists() or not local_path.is_dir():
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", str(local_path), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def get_git_default_branch(local_path: Path) -> str:
    """Return default branch name ('main', 'master', etc.) if local_path is a git repo, else ''."""
    if not local_path.exists() or not local_path.is_dir() or not (local_path / ".git").exists():
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", str(local_path), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        if res.returncode == 0:
            out = res.stdout.strip()
            if out.startswith("origin/"):
                out = out[len("origin/"):]
            if out:
                return out
    except Exception:
        pass
    try:
        res = subprocess.run(
            ["git", "-C", str(local_path), "branch", "--show-current"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return ""


_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _is_valid_uuid(val: str) -> bool:
    return bool(_UUID_RE.match(str(val or "").strip()))


def _extract_project_folder_uris(proj_data: dict[str, Any]) -> list[str]:
    resources = ((proj_data.get("projectResources") or {}).get("resources") or [])
    if not isinstance(resources, list):
        return []
    uris: list[str] = []
    for res in resources:
        if not isinstance(res, dict):
            continue
        gf = res.get("gitFolder")
        if isinstance(gf, dict) and gf.get("folderUri"):
            uris.append(str(gf["folderUri"]))
        elif res.get("folderUri"):
            uris.append(str(res["folderUri"]))
        elif res.get("uri"):
            uris.append(str(res["uri"]))
    return uris


def list_antigravity_projects(paths: SyncPaths) -> list[dict[str, Any]]:
    """Read local Antigravity project definition JSON files from ~/.gemini/config/projects/."""
    pdir = paths.projects_dir
    if not pdir.exists() or not pdir.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for fp in sorted(pdir.glob("*.json")):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        uris = _extract_project_folder_uris(data)
        if data.get("sidecar") and not uris:
            continue
        pid = str(data.get("id") or fp.stem).strip()
        if not pid:
            continue
        norm_paths: set[str] = set()
        for u in uris:
            local_p = file_uri_to_path(u)
            if local_p:
                norm_paths.add(normalize_compare_path(local_p))
        items.append({
            "id": pid,
            "name": str(data.get("name") or "").strip(),
            "path": fp,
            "uris": uris,
            "normPaths": norm_paths,
            "archived": bool(data.get("archived", False)),
            "raw": data,
        })
    return items


def preferred_project_id_from_summaries(paths: SyncPaths, local_path: str | Path) -> str:
    """Return the most common valid UUID project_id in conversation_summaries.db matching local_path."""
    db_path = paths.conversation_summaries_db
    if not db_path.exists():
        return ""
    norm_target = normalize_compare_path(str(local_path))
    if not norm_target:
        return ""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
        rows = conn.execute(
            "SELECT project_id, workspace_uris, COUNT(*) FROM conversation_summaries WHERE project_id != '' AND project_id != 'outside-of-project' GROUP BY project_id, workspace_uris"
        ).fetchall()
        conn.close()
    except Exception:
        return ""
    counts: dict[str, int] = {}
    for pid, ws_raw, cnt in rows:
        pid_s = str(pid or "").strip()
        if not _is_valid_uuid(pid_s):
            continue
        for uri in _parse_workspace_uris(str(ws_raw or "")):
            dec = file_uri_to_path(uri)
            if dec and normalize_compare_path(dec) == norm_target:
                counts[pid_s] = counts.get(pid_s, 0) + int(cnt or 1)
                break
    if not counts:
        return ""
    return max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]


def ensure_local_antigravity_project(
    paths: SyncPaths,
    local_path: str | Path,
    preferred_project_id: str = "",
    os_name: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Ensure local_path is registered as an Antigravity project JSON so users can create new chats in it."""
    p = Path(local_path).expanduser()
    if not p.exists() or not p.is_dir():
        return {"ok": False, "projectId": "", "created": False, "error": "directory_missing"}

    norm_target = normalize_compare_path(str(p))
    existing = list_antigravity_projects(paths)

    archived_match: dict[str, Any] | None = None
    for entry in existing:
        if norm_target in entry["normPaths"]:
            if not entry["archived"]:
                return {
                    "ok": True,
                    "projectId": entry["id"],
                    "name": entry["name"],
                    "created": False,
                    "filePath": str(entry["path"]),
                }
            if archived_match is None:
                archived_match = entry

    if archived_match is not None:
        return {
            "ok": True,
            "projectId": archived_match["id"],
            "name": archived_match["name"],
            "created": False,
            "filePath": str(archived_match["path"]),
        }

    pref = str(preferred_project_id or "").strip()
    if _is_valid_uuid(pref) and not (paths.projects_dir / f"{pref}.json").exists():
        project_id = pref
    else:
        project_id = str(uuid.uuid4())

    taken_names = {e["name"].lower() for e in existing if e.get("name")}
    base_name = p.name or "workspace"
    name = base_name
    if name.lower() in taken_names:
        parent_cand = f"{p.parent.name}/{base_name}" if p.parent and p.parent.name else ""
        if parent_cand and parent_cand.lower() not in taken_names:
            name = parent_cand
        else:
            n = 2
            while f"{base_name} ({n})".lower() in taken_names:
                n += 1
            name = f"{base_name} ({n})"

    folder_uri = path_to_file_uri(p, os_name)
    if (p / ".git").exists():
        resource: dict[str, Any] = {
            "gitFolder": {
                "folderUri": folder_uri,
                "defaultBranch": get_git_default_branch(p),
            }
        }
    else:
        resource = {"folderUri": folder_uri}

    project_obj = {
        "id": project_id,
        "name": name,
        "projectResources": {"resources": [resource]},
        "permissionGrants": {"permissionGrants": {}, "v2Migrated": True},
    }

    dest = paths.projects_dir / f"{project_id}.json"
    if not dry_run:
        paths.projects_dir.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f"{dest.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(project_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, dest)

    return {
        "ok": True,
        "projectId": project_id,
        "name": name,
        "created": True,
        "filePath": str(dest),
    }


def inspect_local_project(local_path: str | Path, bindings: dict[str, str] | None = None) -> dict[str, Any]:
    """Inspect a local directory and resolve its canonical project ID."""
    p = Path(local_path).expanduser()
    exists = p.exists() and p.is_dir()
    norm_target = normalize_compare_path(str(p))

    if bindings:
        for cid, bound_path in bindings.items():
            if normalize_compare_path(bound_path) == norm_target:
                return {
                    "canonicalId": cid,
                    "localPath": str(p),
                    "exists": exists,
                    "matchMethod": "manual_binding",
                    "gitRemote": get_git_remote_origin(p) if exists else "",
                    "requiresBinding": False,
                }

    remote = get_git_remote_origin(p) if exists else ""
    canonical = normalize_git_remote(remote)
    if canonical:
        return {
            "canonicalId": canonical,
            "localPath": str(p),
            "exists": exists,
            "matchMethod": "git_remote",
            "gitRemote": remote,
            "requiresBinding": False,
        }

    folder_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", p.name).strip("-").lower() or "project"
    return {
        "canonicalId": f"local:{folder_slug}",
        "localPath": str(p),
        "exists": exists,
        "matchMethod": "local_fallback",
        "gitRemote": "",
        "requiresBinding": True,
    }


def _parse_workspace_uris(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x]
    except Exception:
        pass
    return [raw] if raw else []


def _friendly_repo_name(cid: str, local_path: Path | None = None, git_remote: str = "") -> str:
    if cid.startswith("git:"):
        rest = cid[4:]
        parts = rest.split("/", 1)
        return parts[1] if len(parts) == 2 else rest
    if git_remote:
        norm = normalize_git_remote(git_remote)
        if norm.startswith("git:"):
            parts = norm[4:].split("/", 1)
            return parts[1] if len(parts) == 2 else norm[4:]
    if local_path is not None:
        return local_path.name or str(local_path)
    return cid


def _scan_subrepos(
    parent_dir: Path,
    discovered: dict[str, dict[str, Any]],
    os_name: str | None,
    max_subdirs: int = 50,
) -> None:
    """Scan immediate subdirectories (depth 1) for Git repositories."""
    if not parent_dir.exists() or not parent_dir.is_dir():
        return
    try:
        entries = sorted(parent_dir.iterdir(), key=lambda x: x.name.lower())
    except Exception:
        return

    existing_paths = {
        normalize_compare_path(str(v.get("localPath") or ""))
        for v in discovered.values()
        if v.get("localPath")
    }
    existing_remotes = {
        normalize_git_remote(str(v.get("gitRemote") or ""))
        for v in discovered.values()
        if v.get("gitRemote")
    }

    checked = 0
    for child in entries:
        if checked >= max_subdirs:
            break
        if not child.is_dir():
            continue
        if child.name.startswith(".") or child.name == "node_modules":
            continue
        checked += 1
        if not (child / ".git").exists():
            continue
        remote = get_git_remote_origin(child)
        cid = normalize_git_remote(remote)
        if not cid:
            continue
        norm_child = normalize_compare_path(str(child))
        if cid in discovered or cid in existing_remotes or norm_child in existing_paths:
            continue
        discovered[cid] = {
            "canonicalId": cid,
            "repoName": _friendly_repo_name(cid, child, remote),
            "localPath": str(child),
            "parentWorkspace": str(parent_dir),
            "workspaceUri": path_to_file_uri(child, os_name),
            "matchMethod": "git_remote_subrepo",
            "gitRemote": remote,
            "requiresBinding": False,
            "conversationCount": 0,
        }
        existing_remotes.add(cid)
        existing_paths.add(norm_child)


def discover_local_projects(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Discover all projects known on this device from conversation_summaries.db, bindings, and child Git repos."""
    bindings: dict[str, str] = dict(sync_config.get("projectBindings") or {})
    os_name = sync_config.get("os")
    discovered: dict[str, dict[str, Any]] = {}
    scan_parents: list[Path] = []

    for cid, local_dir in bindings.items():
        p = Path(local_dir).expanduser()
        if p.exists() and p.is_dir():
            remote = get_git_remote_origin(p)
            discovered[cid] = {
                "canonicalId": cid,
                "repoName": _friendly_repo_name(cid, p, remote),
                "localPath": str(p),
                "parentWorkspace": "",
                "workspaceUri": path_to_file_uri(p, os_name),
                "matchMethod": "manual_binding",
                "gitRemote": remote,
                "requiresBinding": False,
                "conversationCount": 0,
            }

    db_path = paths.conversation_summaries_db
    if db_path.exists():
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            rows = conn.execute(
                "SELECT project_id, workspace_uris, COUNT(*) FROM conversation_summaries GROUP BY project_id, workspace_uris"
            ).fetchall()
            conn.close()
        except Exception:
            rows = []

        for project_id, ws_raw, conv_cnt in rows:
            if project_id == "outside-of-project" or not ws_raw:
                continue
            uris = _parse_workspace_uris(ws_raw)
            for uri in uris:
                local_str = file_uri_to_path(uri)
                if not local_str:
                    continue
                p = Path(local_str)
                if not (p.exists() and p.is_dir()):
                    continue
                info = inspect_local_project(p, bindings=bindings)
                cid = info["canonicalId"]
                if cid not in discovered:
                    discovered[cid] = {
                        "canonicalId": cid,
                        "repoName": _friendly_repo_name(cid, p, info["gitRemote"]),
                        "localPath": str(p),
                        "parentWorkspace": "",
                        "workspaceUri": path_to_file_uri(p, os_name),
                        "matchMethod": info["matchMethod"],
                        "gitRemote": info["gitRemote"],
                        "requiresBinding": info["requiresBinding"],
                        "conversationCount": int(conv_cnt or 0),
                    }
                else:
                    discovered[cid]["conversationCount"] = discovered[cid].get("conversationCount", 0) + int(conv_cnt or 0)
                if not (p / ".git").exists() and normalize_compare_path(str(p)) != normalize_compare_path(str(paths.home_dir)):
                    scan_parents.append(p)

    for root_str in sync_config.get("knownProjectRoots") or []:
        rp = Path(str(root_str)).expanduser()
        if not rp.exists() or not rp.is_dir():
            continue
        if (rp / ".git").exists():
            info = inspect_local_project(rp, bindings=bindings)
            cid = info["canonicalId"]
            if cid not in discovered:
                discovered[cid] = {
                    "canonicalId": cid,
                    "repoName": _friendly_repo_name(cid, rp, info["gitRemote"]),
                    "localPath": str(rp),
                    "parentWorkspace": "",
                    "workspaceUri": path_to_file_uri(rp, os_name),
                    "matchMethod": info["matchMethod"],
                    "gitRemote": info["gitRemote"],
                    "requiresBinding": info["requiresBinding"],
                    "conversationCount": 0,
                }
        elif normalize_compare_path(str(rp)) != normalize_compare_path(str(paths.home_dir)):
            scan_parents.append(rp)

    for agy_proj in list_antigravity_projects(paths):
        for u in agy_proj.get("uris") or []:
            local_str = file_uri_to_path(u)
            if not local_str:
                continue
            ap = Path(local_str)
            if not (ap.exists() and ap.is_dir()):
                continue
            info = inspect_local_project(ap, bindings=bindings)
            cid = info["canonicalId"]
            if cid not in discovered:
                discovered[cid] = {
                    "canonicalId": cid,
                    "repoName": _friendly_repo_name(cid, ap, info["gitRemote"]),
                    "localPath": str(ap),
                    "parentWorkspace": "",
                    "workspaceUri": path_to_file_uri(ap, os_name),
                    "matchMethod": info["matchMethod"],
                    "gitRemote": info["gitRemote"],
                    "requiresBinding": info["requiresBinding"],
                    "conversationCount": 0,
                }
            if not (ap / ".git").exists() and normalize_compare_path(str(ap)) != normalize_compare_path(str(paths.home_dir)):
                scan_parents.append(ap)

    seen_parents: set[str] = set()
    for parent_dir in scan_parents:
        norm = normalize_compare_path(str(parent_dir))
        if norm in seen_parents:
            continue
        seen_parents.add(norm)
        _scan_subrepos(parent_dir, discovered, os_name)

    return discovered


def compute_shared_projects(
    local_projects: dict[str, dict[str, Any]],
    remote_devices: dict[str, Any],
    current_device_id: str,
) -> set[str]:
    """Return canonical project IDs that exist locally AND on at least one other synced device."""
    remote_cids: set[str] = set()
    for dev_id, dev_info in (remote_devices or {}).items():
        if dev_id == current_device_id or not isinstance(dev_info, dict):
            continue
        for cid in dev_info.get("projects") or []:
            remote_cids.add(str(cid))
    return set(local_projects.keys()) & remote_cids


def _load_remote_meta_for_projects(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, Any]:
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


def build_projects_view(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build categorized Git remote projects and non-Git directories view across local + remote devices."""
    if remote_meta is None:
        remote_meta = _load_remote_meta_for_projects(paths, sync_config)

    local_projects = discover_local_projects(paths, sync_config)
    current_dev_id = str(sync_config.get("deviceId") or "")
    remote_devices: dict[str, Any] = remote_meta.get("devices") or {}

    remote_by_cid: dict[str, dict[str, Any]] = {}
    for dev_id, dev_info in remote_devices.items():
        if dev_id == current_dev_id or not isinstance(dev_info, dict):
            continue
        dev_label = str(dev_info.get("deviceName") or dev_id)
        details = dev_info.get("projectDetails") or {}
        for cid in dev_info.get("projects") or []:
            cid_str = str(cid)
            entry = remote_by_cid.setdefault(cid_str, {"devices": [], "gitRemote": "", "repoName": ""})
            if dev_label not in entry["devices"]:
                entry["devices"].append(dev_label)
            det = details.get(cid_str) if isinstance(details, dict) else None
            if isinstance(det, dict):
                if not entry["gitRemote"] and det.get("gitRemote"):
                    entry["gitRemote"] = str(det["gitRemote"])
                if not entry["repoName"] and det.get("repoName"):
                    entry["repoName"] = str(det["repoName"])

    all_cids = sorted(set(local_projects.keys()) | set(remote_by_cid.keys()))
    git_projects: list[dict[str, Any]] = []
    non_git_projects: list[dict[str, Any]] = []
    bindings = dict(sync_config.get("projectBindings") or {})
    excluded_projects = set(str(x) for x in (sync_config.get("excludedProjects") or []))

    for cid in all_cids:
        loc = local_projects.get(cid)
        rem = remote_by_cid.get(cid)
        if loc and rem:
            sync_status = "shared"
        elif loc:
            sync_status = "local_only"
        else:
            sync_status = "remote_only"

        git_remote = (loc or {}).get("gitRemote") or (rem or {}).get("gitRemote") or ""
        is_git = cid.startswith("git:") or bool(git_remote)
        repo_name = (loc or {}).get("repoName") or (rem or {}).get("repoName") or _friendly_repo_name(cid, git_remote=git_remote)
        is_excluded_proj = cid in excluded_projects

        if is_git:
            git_projects.append({
                "canonicalId": cid,
                "repoName": repo_name,
                "gitRemote": git_remote,
                "localPath": (loc or {}).get("localPath", ""),
                "parentWorkspace": (loc or {}).get("parentWorkspace", ""),
                "matchMethod": (loc or {}).get("matchMethod", "remote_git"),
                "conversationCount": int((loc or {}).get("conversationCount", 0)),
                "syncStatus": sync_status,
                "excluded": is_excluded_proj,
                "devices": (rem or {}).get("devices", []),
            })
        else:
            non_git_projects.append({
                "canonicalId": cid,
                "name": repo_name,
                "localPath": (loc or {}).get("localPath", ""),
                "matchMethod": (loc or {}).get("matchMethod", "remote_bound"),
                "requiresBinding": bool((loc or {}).get("requiresBinding", False)),
                "isBound": cid in bindings,
                "conversationCount": int((loc or {}).get("conversationCount", 0)),
                "syncStatus": sync_status,
                "excluded": is_excluded_proj,
                "devices": (rem or {}).get("devices", []),
            })

    # Deduplicate git_projects sharing the same normalized Git Remote URL
    status_rank = {"shared": 3, "local_only": 2, "remote_only": 1}

    def _git_proj_rank(item: dict[str, Any]) -> tuple[int, int, int]:
        return (
            status_rank.get(str(item.get("syncStatus") or ""), 0),
            int(item.get("conversationCount") or 0),
            1 if item.get("matchMethod") == "manual_binding" else 0,
        )

    deduped_git_projects: list[dict[str, Any]] = []
    by_norm_remote: dict[str, int] = {}
    for gp in git_projects:
        norm_rem = normalize_git_remote(str(gp.get("gitRemote") or ""))
        if not norm_rem:
            deduped_git_projects.append(gp)
            continue
        if norm_rem not in by_norm_remote:
            by_norm_remote[norm_rem] = len(deduped_git_projects)
            deduped_git_projects.append(gp)
            continue
        idx = by_norm_remote[norm_rem]
        cur = deduped_git_projects[idx]
        winner, loser = (gp, cur) if _git_proj_rank(gp) > _git_proj_rank(cur) else (cur, gp)
        merged = dict(winner)
        merged_devs = list(merged.get("devices") or [])
        for dev in loser.get("devices") or []:
            if dev not in merged_devs:
                merged_devs.append(dev)
        merged["devices"] = merged_devs
        if not merged.get("localPath") and loser.get("localPath"):
            merged["localPath"] = loser["localPath"]
        deduped_git_projects[idx] = merged

    git_shared = sum(1 for g in deduped_git_projects if g["syncStatus"] == "shared")
    excluded_count = sum(1 for g in deduped_git_projects + non_git_projects if g["excluded"])
    return {
        "gitProjects": deduped_git_projects,
        "nonGitProjects": non_git_projects,
        "knownProjectRoots": list(sync_config.get("knownProjectRoots") or []),
        "counts": {
            "gitTotal": len(deduped_git_projects),
            "gitShared": git_shared,
            "nonGitTotal": len(non_git_projects),
            "excludedCount": excluded_count,
        },
    }
