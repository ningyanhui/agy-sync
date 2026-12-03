"""Private Git repository transport (zero-chat background sync via local git CLI)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .bundle_sync import (
    apply_pull,
    apply_pull_from_git_tree,
    export_unpacked_tree_for_git,
    mark_pushed,
    plan_pull,
    prepare_push,
)
from .config_store import load_sync_config, save_sync_config, utc_now_iso
from .paths import SyncPaths
from .progress import update_progress


_NO_WINDOW_KWARGS: dict[str, Any] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW}
    if hasattr(subprocess, "CREATE_NO_WINDOW")
    else {}
)


def git_mirror_dir(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / "git-sync-repo"


def _run_git(args: list[str], cwd: Path, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        check=False,
        **_NO_WINDOW_KWARGS,
    )


def get_remote_branch_oid(repo_url: str, branch: str = "main", timeout: int = 20) -> str | None:
    """Lightweight (~200 bytes) remote HEAD SHA check without fetching objects."""
    if not repo_url:
        return None
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        res = subprocess.run(
            ["git", "ls-remote", repo_url, f"refs/heads/{branch}"],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().split()[0]
    except Exception:
        pass
    return None


def has_remote_git_changes(paths: SyncPaths, sync_config: dict[str, Any]) -> tuple[bool, str]:
    """Return (changed, remote_oid) by comparing remote branch OID with lastRemoteCommit."""
    repo_url = str(sync_config.get("gitRepoUrl") or "").strip()
    branch = str(sync_config.get("gitBranch") or "main").strip() or "main"
    if not repo_url:
        return False, ""
    remote_oid = get_remote_branch_oid(repo_url, branch=branch)
    if remote_oid is None:
        return True, ""
    last_oid = str(sync_config.get("lastRemoteCommit") or "").strip()
    mirror = git_mirror_dir(paths)
    if not last_oid and (mirror / ".git").exists():
        head_res = _run_git(["rev-parse", "HEAD"], mirror, timeout=10)
        if head_res.returncode == 0:
            last_oid = head_res.stdout.strip()
    return (remote_oid != last_oid), remote_oid


def ensure_git_mirror(paths: SyncPaths, repo_url: str, branch: str = "main") -> tuple[Path, str]:
    mirror = git_mirror_dir(paths)
    mirror.mkdir(parents=True, exist_ok=True)
    if not (mirror / ".git").exists():
        res_init = _run_git(["init"], mirror)
        if res_init.returncode != 0:
            raise RuntimeError(f"git init failed: {res_init.stderr.strip() or res_init.stdout.strip()}")

    _run_git(["config", "core.longpaths", "true"], mirror)
    _run_git(["config", "core.autocrlf", "false"], mirror)
    _run_git(["config", "core.quotepath", "false"], mirror)

    cur_remote = _run_git(["remote", "get-url", "origin"], mirror)
    if cur_remote.returncode == 0:
        if cur_remote.stdout.strip() != repo_url:
            _run_git(["remote", "set-url", "origin", repo_url], mirror)
    else:
        _run_git(["remote", "add", "origin", repo_url], mirror)

    fetch_res = _run_git(["fetch", "--depth", "1", "origin", branch], mirror, timeout=300)
    remote_oid = ""
    if fetch_res.returncode == 0:
        _run_git(["clean", "-fd"], mirror)
        co = _run_git(["checkout", "-f", "-B", branch, f"origin/{branch}"], mirror)
        if co.returncode != 0:
            raise RuntimeError(f"git checkout failed: {co.stderr.strip()}")
        _run_git(["clean", "-fd"], mirror)
        rev = _run_git(["rev-parse", "HEAD"], mirror)
        if rev.returncode == 0:
            remote_oid = rev.stdout.strip()
    else:
        ls_res = _run_git(["ls-remote", "--heads", "origin"], mirror, timeout=30)
        if ls_res.returncode != 0:
            err = ls_res.stderr.strip() or fetch_res.stderr.strip() or "Unable to reach Git repository."
            raise RuntimeError(f"Git remote error: {err}")
        _run_git(["checkout", "-f", "-B", branch], mirror)
        _run_git(["clean", "-fd"], mirror)
    return mirror, remote_oid


def run_git_repo_sync(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    direction: str = "both",
    target_modules: list[str] | None = None,
    compact: bool = False,
) -> dict[str, Any]:
    """Run incremental two-way or directional sync against a private Git repository."""
    repo_url = str(sync_config.get("gitRepoUrl") or "").strip()
    branch = str(sync_config.get("gitBranch") or "main").strip() or "main"
    dir_mode = direction if direction in ("both", "pull", "push") else "both"
    if not repo_url:
        raise RuntimeError("Private Git repository URL is not configured.")

    update_progress(
        paths,
        transport="git-repo",
        stage="connect_remote",
        percent=12,
        detail="Connecting to private Git repository...",
    )
    mirror, remote_oid = ensure_git_mirror(paths, repo_url, branch=branch)
    root_name = str(sync_config.get("driveRootName") or "AntigravitySync")
    sync_root = mirror / root_name
    sync_root.mkdir(parents=True, exist_ok=True)

    pull_dir = paths.staging_pull_dir
    pull_dir.mkdir(parents=True, exist_ok=True)

    pull_res: dict[str, Any] | None = None
    if dir_mode in ("both", "pull") and (sync_root / "sync-meta.json").exists():
        update_progress(
            paths,
            stage="pull_download",
            percent=30,
            detail="Reading incremental changes from Git mirror...",
        )
        for fname in ("sync-meta.json", "config-bundle.tar.gz", "memories-bundle.tar.gz", "secrets-bundle.json", "conversations-index.json", "dependencies-manifest.json"):
            src = sync_root / fname
            if src.exists() and src.is_file():
                shutil.copy2(src, pull_dir / fname)

        update_progress(
            paths,
            stage="apply_pull",
            percent=48,
            detail="Applying remote updates locally...",
        )
        pull_res = apply_pull_from_git_tree(
            paths,
            sync_config,
            sync_root,
            dry_run=False,
            auto_install_deps=True,
            target_modules=target_modules,
        )
        sync_config = load_sync_config(paths)
        if remote_oid:
            sync_config["lastRemoteCommit"] = remote_oid
            save_sync_config(paths, sync_config)

    if dir_mode == "pull":
        update_progress(
            paths,
            running=False,
            stage="done",
            percent=100,
            detail="Pull completed.",
            finished_at=utc_now_iso(),
            error=None,
            pid=None,
        )
        return {
            "ok": True,
            "mode": "git-repo",
            "direction": dir_mode,
            "repoUrl": repo_url,
            "branch": branch,
            "pull": pull_res,
            "push": None,
        }

    update_progress(
        paths,
        stage="pack_push",
        percent=70,
        detail="Updating incremental tree for Git push...",
    )
    export_res = export_unpacked_tree_for_git(paths, sync_config, sync_root, target_modules=target_modules)

    for fname in ("sync-meta.json", "secrets-bundle.json", "conversations-index.json", "dependencies-manifest.json"):
        src = sync_root / fname
        if src.exists() and src.is_file():
            shutil.copy2(src, pull_dir / fname)

    update_progress(
        paths,
        stage="upload_push",
        percent=88,
        detail="Pushing incremental changes to private Git repository...",
    )

    cnt_res = _run_git(["rev-list", "--count", "HEAD"], mirror)
    commit_count = int(cnt_res.stdout.strip()) if cnt_res.returncode == 0 and cnt_res.stdout.strip().isdigit() else 0
    should_compact = bool(compact or export_res.get("legacyRemoved") or commit_count > 15)

    add_res = _run_git(["add", "-A"], mirror)
    if add_res.returncode != 0:
        raise RuntimeError(f"git add failed: {add_res.stderr.strip()}")

    st_res = _run_git(["status", "--porcelain"], mirror)
    pushed = False
    dev_id = str(sync_config.get("deviceId") or "device")
    msg = f"sync({dev_id}): {utc_now_iso()}"

    if should_compact:
        orph = _run_git(["checkout", "--orphan", "_agy_compact"], mirror)
        if orph.returncode != 0:
            raise RuntimeError(f"git orphan failed: {orph.stderr.strip()}")
        _run_git(["add", "-A"], mirror)
        cm_res = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", msg],
            mirror,
        )
        if cm_res.returncode != 0:
            raise RuntimeError(f"git commit failed: {cm_res.stderr.strip() or cm_res.stdout.strip()}")
        _run_git(["branch", "-M", branch], mirror)
        push_args = ["-c", "http.postBuffer=524288000", "push"]
        if remote_oid:
            push_args.append(f"--force-with-lease=refs/heads/{branch}:{remote_oid}")
        push_args.extend(["-u", "origin", branch])
        push_res = _run_git(push_args, mirror, timeout=300)
        if push_res.returncode != 0:
            raise RuntimeError(f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")
        _run_git(["gc", "--prune=now"], mirror, timeout=120)
        pushed = True
    elif st_res.stdout.strip():
        cm_res = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", msg],
            mirror,
        )
        if cm_res.returncode != 0:
            raise RuntimeError(f"git commit failed: {cm_res.stderr.strip() or cm_res.stdout.strip()}")
        push_res = _run_git(["-c", "http.postBuffer=524288000", "push", "-u", "origin", branch], mirror, timeout=300)
        if push_res.returncode != 0:
            raise RuntimeError(f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")
        pushed = True

    new_rev = _run_git(["rev-parse", "HEAD"], mirror)
    if new_rev.returncode == 0 and new_rev.stdout.strip():
        sync_config["lastRemoteCommit"] = new_rev.stdout.strip()
    mark_pushed(paths, sync_config)
    return {
        "ok": True,
        "mode": "git-repo",
        "direction": dir_mode,
        "compacted": should_compact,
        "repoUrl": repo_url,
        "branch": branch,
        "pull": pull_res,
        "push": {
            "copiedFiles": export_res.get("copiedFiles", 0),
            "pushed": pushed,
            "conversations": export_res.get("conversations", {}),
        },
    }


def create_private_github_repo(paths: SyncPaths, repo_name: str = "agy-sync-data") -> dict[str, Any]:
    """Create (or reuse) a private GitHub repository via `gh` CLI and save git-repo transport."""
    if not shutil.which("gh"):
        return {"ok": False, "error": "GitHub CLI (`gh`) is not installed. Please create a private repo manually and paste its URL."}

    user_res = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True, timeout=15, check=False, **_NO_WINDOW_KWARGS)
    if user_res.returncode != 0 or not user_res.stdout.strip():
        return {"ok": False, "error": "GitHub CLI (`gh`) is not signed in. Run `gh auth login` or paste your private repo URL manually."}

    login = user_res.stdout.strip()
    clean_name = "".join(ch for ch in (repo_name or "agy-sync-data") if ch.isalnum() or ch in "-._") or "agy-sync-data"
    full_name = f"{login}/{clean_name}"

    view_res = subprocess.run(
        ["gh", "repo", "view", full_name, "--json", "url,isPrivate"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
        **_NO_WINDOW_KWARGS,
    )
    created = False
    if view_res.returncode == 0 and view_res.stdout.strip():
        info = json.loads(view_res.stdout)
        if not info.get("isPrivate"):
            return {"ok": False, "error": f"Repository {full_name} already exists and is PUBLIC. Refusing to store sync data in a public repo."}
        repo_url = f"https://github.com/{full_name}.git"
    else:
        cr_res = subprocess.run(
            ["gh", "repo", "create", clean_name, "--private", "--description", "Antigravity Sync private data repository"],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        if cr_res.returncode != 0:
            return {"ok": False, "error": cr_res.stderr.strip() or cr_res.stdout.strip() or "Failed to create private GitHub repo."}
        repo_url = f"https://github.com/{full_name}.git"
        created = True

    cfg = load_sync_config(paths)
    cfg["transport"] = "git-repo"
    cfg["gitRepoUrl"] = repo_url
    cfg["gitBranch"] = "main"
    save_sync_config(paths, cfg)
    return {"ok": True, "repoUrl": repo_url, "created": created}
