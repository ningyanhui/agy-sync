"""Private Git repository transport (zero-chat background sync via local git CLI)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .bundle_sync import apply_pull, mark_pushed, plan_pull, prepare_push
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


def _run_git(args: list[str], cwd: Path, timeout: int = 90) -> subprocess.CompletedProcess[str]:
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


def ensure_git_mirror(paths: SyncPaths, repo_url: str, branch: str = "main") -> Path:
    mirror = git_mirror_dir(paths)
    mirror.mkdir(parents=True, exist_ok=True)
    if not (mirror / ".git").exists():
        res_init = _run_git(["init"], mirror)
        if res_init.returncode != 0:
            raise RuntimeError(f"git init failed: {res_init.stderr.strip() or res_init.stdout.strip()}")

    cur_remote = _run_git(["remote", "get-url", "origin"], mirror)
    if cur_remote.returncode == 0:
        if cur_remote.stdout.strip() != repo_url:
            _run_git(["remote", "set-url", "origin", repo_url], mirror)
    else:
        _run_git(["remote", "add", "origin", repo_url], mirror)

    fetch_res = _run_git(["fetch", "origin", branch], mirror, timeout=90)
    if fetch_res.returncode == 0:
        _run_git(["clean", "-fd"], mirror)
        co = _run_git(["checkout", "-f", "-B", branch, f"origin/{branch}"], mirror)
        if co.returncode != 0:
            raise RuntimeError(f"git checkout failed: {co.stderr.strip()}")
        _run_git(["clean", "-fd"], mirror)
    else:
        # Empty/new remote repository: verify remote is reachable with ls-remote
        ls_res = _run_git(["ls-remote", "--heads", "origin"], mirror, timeout=30)
        if ls_res.returncode != 0:
            err = ls_res.stderr.strip() or fetch_res.stderr.strip() or "Unable to reach Git repository."
            raise RuntimeError(f"Git remote error: {err}")
        _run_git(["checkout", "-f", "-B", branch], mirror)
        _run_git(["clean", "-fd"], mirror)
    return mirror


def run_git_repo_sync(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, Any]:
    """Run full two-way sync against a private Git repository."""
    repo_url = str(sync_config.get("gitRepoUrl") or "").strip()
    branch = str(sync_config.get("gitBranch") or "main").strip() or "main"
    if not repo_url:
        raise RuntimeError("Private Git repository URL is not configured.")

    update_progress(
        paths,
        transport="git-repo",
        stage="connect_remote",
        percent=12,
        detail="Connecting to private Git repository...",
    )
    mirror = ensure_git_mirror(paths, repo_url, branch=branch)
    root_name = str(sync_config.get("driveRootName") or "AntigravitySync")
    sync_root = mirror / root_name
    sync_root.mkdir(parents=True, exist_ok=True)

    pull_dir = paths.staging_pull_dir
    pull_dir.mkdir(parents=True, exist_ok=True)

    pull_res: dict[str, Any] | None = None
    if (sync_root / "sync-meta.json").exists():
        update_progress(
            paths,
            stage="pull_download",
            percent=30,
            detail="Reading remote bundles from Git mirror...",
        )
        for fname in ("sync-meta.json", "config-bundle.tar.gz", "memories-bundle.tar.gz", "secrets-bundle.json", "conversations-index.json"):
            src = sync_root / fname
            if src.exists() and src.is_file():
                shutil.copy2(src, pull_dir / fname)

        _ = plan_pull(paths, sync_config, remote_meta_path=sync_root / "sync-meta.json", remote_conv_index_path=sync_root / "conversations-index.json")
        update_progress(
            paths,
            stage="apply_pull",
            percent=48,
            detail="Applying remote updates locally...",
        )
        pull_res = apply_pull(paths, sync_config, staging_dir=sync_root, dry_run=False, auto_install_deps=True)
        sync_config = load_sync_config(paths)

    update_progress(
        paths,
        stage="pack_push",
        percent=70,
        detail="Packing local changes for Git push...",
    )
    push_plan = prepare_push(paths, sync_config)
    upload_plan = push_plan.get("uploadPlan") or []
    for item in upload_plan:
        rel = str(item["remotePath"]).replace("\\", "/").lstrip("/")
        dst = sync_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item["localPath"], dst)

    for fname in ("sync-meta.json", "config-bundle.tar.gz", "memories-bundle.tar.gz", "secrets-bundle.json", "conversations-index.json"):
        src = sync_root / fname
        if src.exists() and src.is_file():
            shutil.copy2(src, pull_dir / fname)

    update_progress(
        paths,
        stage="upload_push",
        percent=88,
        detail="Pushing changes to private Git repository...",
    )
    add_res = _run_git(["add", "-A"], mirror)
    if add_res.returncode != 0:
        raise RuntimeError(f"git add failed: {add_res.stderr.strip()}")

    st_res = _run_git(["status", "--porcelain"], mirror)
    pushed = False
    if st_res.stdout.strip():
        dev_id = str(sync_config.get("deviceId") or "device")
        msg = f"sync({dev_id}): {utc_now_iso()}"
        cm_res = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", msg],
            mirror,
        )
        if cm_res.returncode != 0:
            raise RuntimeError(f"git commit failed: {cm_res.stderr.strip() or cm_res.stdout.strip()}")
        push_res = _run_git(["push", "-u", "origin", branch], mirror, timeout=120)
        if push_res.returncode != 0:
            raise RuntimeError(f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")
        pushed = True

    mark_pushed(paths, sync_config)
    return {
        "ok": True,
        "mode": "git-repo",
        "repoUrl": repo_url,
        "branch": branch,
        "pull": pull_res,
        "push": {
            "uploadedCount": len(upload_plan),
            "pushed": pushed,
            "conversations": push_plan.get("conversations", {}),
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
