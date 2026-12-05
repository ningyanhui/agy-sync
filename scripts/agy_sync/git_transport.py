"""Private Git repository transport (zero-chat background sync via local git CLI)."""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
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
from .progress import sync_process_lock, update_progress


_NO_WINDOW_KWARGS: dict[str, Any] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW}
    if hasattr(subprocess, "CREATE_NO_WINDOW")
    else {}
)


GIT_PUSH_BATCH_BYTES = 35 * 1024 * 1024


def git_mirror_dir(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / "git-sync-repo"


def _run_git(args: list[str], cwd: Path | None, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
        check=False,
        **_NO_WINDOW_KWARGS,
    )


def _normalize_proxy_value(raw: str, default_scheme: str = "http") -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    if ";" in val or "=" in val:
        parts: dict[str, str] = {}
        for seg in val.split(";"):
            if "=" in seg:
                k, v = seg.split("=", 1)
                parts[k.strip().lower()] = v.strip()
        val = parts.get("https") or parts.get("http") or parts.get("socks") or ""
        if not val:
            return ""
        if "socks" in parts and val == parts.get("socks") and "://" not in val:
            default_scheme = "socks5h"
    if "://" not in val:
        val = f"{default_scheme}://{val}"
    return val


def detect_system_proxy() -> str:
    """Detect active HTTP/HTTPS/SOCKS proxy from env or OS settings without mutating global git config."""
    for env_key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return _normalize_proxy_value(val)

    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            ) as key:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
                if int(enabled) == 1:
                    server, _ = winreg.QueryValueEx(key, "ProxyServer")
                    norm = _normalize_proxy_value(str(server))
                    if norm:
                        return norm
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["scutil", "--proxy"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                kv: dict[str, str] = {}
                for line in res.stdout.splitlines():
                    m = re.match(r"^\s*([A-Za-z0-9_]+)\s*:\s*(.+?)\s*$", line)
                    if m:
                        kv[m.group(1)] = m.group(2)
                if kv.get("HTTPSEnable") == "1" and kv.get("HTTPSProxy"):
                    port = kv.get("HTTPSPort")
                    return f"http://{kv['HTTPSProxy']}:{port}" if port else f"http://{kv['HTTPSProxy']}"
                if kv.get("HTTPEnable") == "1" and kv.get("HTTPProxy"):
                    port = kv.get("HTTPPort")
                    return f"http://{kv['HTTPProxy']}:{port}" if port else f"http://{kv['HTTPProxy']}"
                if kv.get("SOCKSEnable") == "1" and kv.get("SOCKSProxy"):
                    port = kv.get("SOCKSPort")
                    return f"socks5h://{kv['SOCKSProxy']}:{port}" if port else f"socks5h://{kv['SOCKSProxy']}"
        except Exception:
            pass
    return ""


def _resolve_effective_proxy(repo_url: str, sync_config: dict[str, Any] | None = None) -> str:
    low_url = str(repo_url or "").strip().lower()
    if not low_url.startswith(("http://", "https://")):
        return ""
    override = str((sync_config or {}).get("gitProxyUrl") or "").strip()
    if override.lower() in ("direct", "none"):
        return ""
    if override:
        return _normalize_proxy_value(override)
    return detect_system_proxy()


def _gh_auth_header_args(repo_url: str) -> list[str]:
    if "github.com" not in str(repo_url or "").lower() or not shutil.which("gh"):
        return []
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            **_NO_WINDOW_KWARGS,
        )
        tok = res.stdout.strip() if res.returncode == 0 else ""
        if not tok:
            return []
        b64 = base64.b64encode(f"x-access-token:{tok}".encode("ascii")).decode("ascii")
        return ["-c", "credential.helper=", "-c", f"http.extraHeader=Authorization: Basic {b64}"]
    except Exception:
        return []


def _run_git_network(
    args: list[str],
    cwd: Path | None,
    repo_url: str,
    sync_config: dict[str, Any] | None = None,
    timeout: int = 180,
    retries: int = 3,
) -> subprocess.CompletedProcess[str]:
    proxy = _resolve_effective_proxy(repo_url, sync_config)
    use_openssl = False
    use_gh_header = False
    last_res: subprocess.CompletedProcess[str] | None = None

    for attempt in range(max(1, retries)):
        net_cfg = [
            "-c", "http.lowSpeedLimit=1024",
            "-c", "http.lowSpeedTime=30",
            "-c", "http.version=HTTP/1.1",
            "-c", "http.postBuffer=33554432",
        ]
        if proxy:
            net_cfg.extend(["-c", f"http.proxy={proxy}", "-c", f"https.proxy={proxy}"])
        if use_openssl:
            net_cfg.extend(["-c", "http.sslBackend=openssl"])
        if use_gh_header:
            net_cfg.extend(_gh_auth_header_args(repo_url))

        try:
            res = _run_git([*net_cfg, *args], cwd, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            res = subprocess.CompletedProcess(
                args=["git", *args],
                returncode=124,
                stdout="",
                stderr=f"Git network command timed out after {timeout}s: {exc}",
            )
        last_res = res
        if res.returncode == 0:
            return res

        err_low = f"{res.stderr}\n{res.stdout}".lower()
        if any(k in err_low for k in ("schannel", "ssl", "tls", "unexpected eof")):
            use_openssl = True
        if any(k in err_low for k in ("could not read username", "terminal prompts disabled", "sh.exe", "authentication failed")):
            use_gh_header = True
        if attempt + 1 < retries:
            time.sleep(min(4, 2 * (attempt + 1)))

    assert last_res is not None
    return last_res


def get_remote_branch_oid(
    repo_url: str,
    branch: str = "main",
    timeout: int = 20,
    sync_config: dict[str, Any] | None = None,
) -> str | None:
    """Lightweight (~200 bytes) remote HEAD SHA check without fetching objects."""
    if not repo_url:
        return None
    try:
        res = _run_git_network(
            ["ls-remote", repo_url, f"refs/heads/{branch}"],
            cwd=None,
            repo_url=repo_url,
            sync_config=sync_config,
            timeout=timeout,
            retries=2,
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
    remote_oid = get_remote_branch_oid(repo_url, branch=branch, sync_config=sync_config)
    if remote_oid is None:
        return True, ""
    last_oid = str(sync_config.get("lastRemoteCommit") or "").strip()
    mirror = git_mirror_dir(paths)
    if not last_oid and (mirror / ".git").exists():
        head_res = _run_git(["rev-parse", "HEAD"], mirror, timeout=10)
        if head_res.returncode == 0:
            last_oid = head_res.stdout.strip()
    return (remote_oid != last_oid), remote_oid


def _cleanup_stale_git_locks(mirror: Path) -> list[str]:
    """Remove stale Git lock files inside mirror/.git when sync_process_lock is held."""
    git_dir = mirror / ".git"
    if not git_dir.exists():
        return []
    removed: list[str] = []
    candidates = [
        git_dir / "shallow.lock",
        git_dir / "index.lock",
        git_dir / "HEAD.lock",
        git_dir / "packed-refs.lock",
        git_dir / "config.lock",
    ]
    refs_dir = git_dir / "refs"
    if refs_dir.exists():
        candidates.extend(refs_dir.rglob("*.lock"))
    for lock_f in candidates:
        if lock_f.exists() and lock_f.is_file():
            try:
                lock_f.unlink(missing_ok=True)
                removed.append(lock_f.relative_to(git_dir).as_posix())
            except OSError:
                pass
    return removed


def _remote_branch_exists_in_ls_remote(ls_stdout: str, branch: str) -> bool:
    target = f"refs/heads/{branch}"
    for line in (ls_stdout or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == target:
            return True
    return False


def _configure_mirror_repo(mirror: Path, repo_url: str) -> None:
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


def ensure_git_mirror(
    paths: SyncPaths,
    repo_url: str,
    branch: str = "main",
    sync_config: dict[str, Any] | None = None,
) -> tuple[Path, str]:
    mirror = git_mirror_dir(paths)
    mirror.mkdir(parents=True, exist_ok=True)
    _configure_mirror_repo(mirror, repo_url)
    _cleanup_stale_git_locks(mirror)

    refspec = f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
    fetch_res = _run_git_network(["fetch", "--depth", "1", "origin", refspec], mirror, repo_url, sync_config, timeout=240)
    remote_oid = ""
    if fetch_res.returncode != 0:
        ls_res = _run_git_network(["ls-remote", "--heads", "origin"], mirror, repo_url, sync_config, timeout=30, retries=2)
        if ls_res.returncode != 0:
            err = ls_res.stderr.strip() or fetch_res.stderr.strip() or "Unable to reach Git repository."
            raise RuntimeError(f"Git remote error: {err}")

        if not _remote_branch_exists_in_ls_remote(ls_res.stdout, branch):
            # Truly empty remote or brand-new branch
            _run_git(["checkout", "-f", "-B", branch], mirror)
            _run_git(["clean", "-fd"], mirror)
            return mirror, ""

        # Remote branch exists! Never fall back to stale local commits — self-heal locks and retry/rebuild.
        _cleanup_stale_git_locks(mirror)
        fetch_res = _run_git_network(["fetch", "--depth", "1", "origin", refspec], mirror, repo_url, sync_config, timeout=240)
        if fetch_res.returncode != 0:
            shutil.rmtree(mirror / ".git", ignore_errors=True)
            _configure_mirror_repo(mirror, repo_url)
            fetch_res = _run_git_network(["fetch", "--depth", "1", "origin", refspec], mirror, repo_url, sync_config, timeout=240)
            if fetch_res.returncode != 0:
                err = fetch_res.stderr.strip() or fetch_res.stdout.strip() or "git fetch failed after mirror rebuild"
                raise RuntimeError(f"git fetch failed: {err}")

    _cleanup_stale_git_locks(mirror)
    _run_git(["clean", "-fd"], mirror)
    co = _run_git(["checkout", "-f", "-B", branch, "FETCH_HEAD"], mirror)
    if co.returncode != 0:
        raise RuntimeError(f"git checkout failed: {co.stderr.strip()}")
    _run_git(["clean", "-fd"], mirror)
    rev = _run_git(["rev-parse", "HEAD"], mirror)
    if rev.returncode == 0:
        remote_oid = rev.stdout.strip()
    return mirror, remote_oid


def _dir_size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if not path.is_dir():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _collect_conv_units(sync_root: Path) -> list[tuple[Path, int]]:
    """Collect each non-empty conversation folder (<safe_pid>/<cid>) or legacy tarball with its byte size."""
    convs_dir = sync_root / "conversations"
    if not convs_dir.exists():
        return []
    units: list[tuple[Path, int]] = []
    for proj_dir in sorted(convs_dir.iterdir(), key=lambda p: p.name):
        if not proj_dir.is_dir():
            if proj_dir.is_file():
                units.append((proj_dir, proj_dir.stat().st_size))
            continue
        for entry in sorted(proj_dir.iterdir(), key=lambda p: p.name):
            if entry.is_dir():
                if not any(f.is_file() for f in entry.rglob("*")):
                    continue
                units.append((entry, _dir_size_bytes(entry)))
            elif entry.is_file():
                units.append((entry, entry.stat().st_size))
    return units


def _group_units_into_batches(units: list[tuple[Path, int]], batch_bytes: int) -> list[list[Path]]:
    if not units:
        return []
    limit = max(1, int(batch_bytes))
    batches: list[list[Path]] = []
    cur: list[Path] = []
    cur_bytes = 0
    for path, size in units:
        if cur and cur_bytes + size > limit:
            batches.append(cur)
            cur = []
            cur_bytes = 0
        cur.append(path)
        cur_bytes += size
    if cur:
        batches.append(cur)
    return batches


def _checkpoint_remote_oid(paths: SyncPaths, sync_config: dict[str, Any], mirror: Path) -> None:
    rev = _run_git(["rev-parse", "HEAD"], mirror, timeout=10)
    if rev.returncode == 0 and rev.stdout.strip():
        sync_config["lastRemoteCommit"] = rev.stdout.strip()
        save_sync_config(paths, sync_config)


def _stage_paths_safely(mirror: Path, rel_paths: list[str], chunk_size: int = 40) -> list[str]:
    """Stage paths in chunks with per-path fallback so one empty/missing path never blocks a batch."""
    warnings: list[str] = []
    clean_paths = [p for p in rel_paths if p]
    for i in range(0, len(clean_paths), chunk_size):
        chunk = clean_paths[i : i + chunk_size]
        res = _run_git(["add", "-A", "--", *chunk], mirror)
        if res.returncode == 0:
            continue
        for single in chunk:
            s_res = _run_git(["add", "-A", "--", single], mirror)
            if s_res.returncode != 0:
                warnings.append(f"{single}: {s_res.stderr.strip() or s_res.stdout.strip()}")
    return warnings


def _push_with_rebase_recovery(
    mirror: Path,
    branch: str,
    repo_url: str,
    sync_config: dict[str, Any] | None,
    force_with_lease_oid: str = "",
) -> subprocess.CompletedProcess[str]:
    """Push branch, auto-fetching and rebasing if remote advanced mid-batch (non-fast-forward)."""
    push_args = ["push"]
    if force_with_lease_oid:
        push_args.append(f"--force-with-lease=refs/heads/{branch}:{force_with_lease_oid}")
    push_args.extend(["-u", "origin", branch])
    res = _run_git_network(push_args, mirror, repo_url, sync_config, timeout=240)
    if res.returncode == 0 or force_with_lease_oid:
        return res

    err_low = f"{res.stderr}\n{res.stdout}".lower()
    if not any(k in err_low for k in ("non-fast-forward", "fetch first", "[rejected]")):
        return res

    fetch_res = _run_git_network(["fetch", "--depth", "1", "origin", branch], mirror, repo_url, sync_config, timeout=180)
    if fetch_res.returncode != 0:
        return res

    rb = _run_git(["rebase", "-X", "theirs", f"origin/{branch}"], mirror, timeout=120)
    if rb.returncode != 0:
        _run_git(["rebase", "--abort"], mirror, timeout=30)
        mg = _run_git(["merge", "-X", "ours", "--no-edit", f"origin/{branch}"], mirror, timeout=120)
        if mg.returncode != 0:
            _run_git(["merge", "--abort"], mirror, timeout=30)
            return res

    return _run_git_network(["push", "-u", "origin", branch], mirror, repo_url, sync_config, timeout=240)


def _is_non_fast_forward_err(res: subprocess.CompletedProcess[str]) -> bool:
    err_low = f"{res.stderr}\n{res.stdout}".lower()
    return any(k in err_low for k in ("non-fast-forward", "fetch first", "[rejected]"))


def _commit_and_push_batch_with_recovery(
    mirror: Path,
    branch: str,
    repo_url: str,
    sync_config: dict[str, Any] | None,
    rel_paths: list[str],
    commit_msg: str,
    retries: int = 3,
) -> bool:
    """Stage rel_paths, commit, and push; on shallow fetch-first conflict, reset --mixed to origin and retry."""
    last_err = ""
    for attempt in range(max(1, retries)):
        _stage_paths_safely(mirror, rel_paths)
        if _run_git(["diff", "--cached", "--quiet"], mirror).returncode == 0:
            return False
        cm_res = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", commit_msg],
            mirror,
        )
        if cm_res.returncode != 0:
            raise RuntimeError(f"git commit failed: {cm_res.stderr.strip() or cm_res.stdout.strip()}")
        push_res = _run_git_network(["push", "-u", "origin", branch], mirror, repo_url, sync_config, timeout=240)
        if push_res.returncode == 0:
            return True
        last_err = push_res.stderr.strip() or push_res.stdout.strip()
        if not _is_non_fast_forward_err(push_res) or attempt + 1 >= retries:
            raise RuntimeError(f"git push failed: {last_err}")
        time.sleep(1.0)
        _cleanup_stale_git_locks(mirror)
        refspec = f"+refs/heads/{branch}:refs/remotes/origin/{branch}"
        fetch_res = _run_git_network(["fetch", "--depth", "1", "origin", refspec], mirror, repo_url, sync_config, timeout=180)
        if fetch_res.returncode != 0:
            raise RuntimeError(f"git push failed: {last_err}")
        _run_git(["reset", "--mixed", "FETCH_HEAD"], mirror, timeout=60)
    raise RuntimeError(f"git push failed: {last_err}")


def run_git_repo_sync(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    direction: str = "both",
    target_modules: list[str] | None = None,
    compact: bool = False,
    batch_bytes: int = GIT_PUSH_BATCH_BYTES,
) -> dict[str, Any]:
    """Run incremental two-way or directional sync against a private Git repository."""
    with sync_process_lock(paths) as acquired:
        if not acquired:
            raise RuntimeError("Another sync process is already running.")
        return _run_git_repo_sync_locked(
            paths,
            sync_config,
            direction=direction,
            target_modules=target_modules,
            compact=compact,
            batch_bytes=batch_bytes,
        )


def _run_git_repo_sync_locked(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    direction: str = "both",
    target_modules: list[str] | None = None,
    compact: bool = False,
    batch_bytes: int = GIT_PUSH_BATCH_BYTES,
) -> dict[str, Any]:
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
    mirror, remote_oid = ensure_git_mirror(paths, repo_url, branch=branch, sync_config=sync_config)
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

    should_compact = bool(compact or export_res.get("legacyRemoved"))
    pushed = False
    dev_id = str(sync_config.get("deviceId") or "device")
    conv_units = _collect_conv_units(sync_root)
    total_conv_bytes = sum(sz for _, sz in conv_units)

    if should_compact and total_conv_bytes <= batch_bytes:
        add_res = _run_git(["add", "-A"], mirror)
        if add_res.returncode != 0:
            raise RuntimeError(f"git add failed: {add_res.stderr.strip()}")
        orph = _run_git(["checkout", "--orphan", "_agy_compact"], mirror)
        if orph.returncode != 0:
            raise RuntimeError(f"git orphan failed: {orph.stderr.strip()}")
        _run_git(["add", "-A"], mirror)
        cm_res = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", f"sync({dev_id}): {utc_now_iso()}"],
            mirror,
        )
        if cm_res.returncode != 0:
            raise RuntimeError(f"git commit failed: {cm_res.stderr.strip() or cm_res.stdout.strip()}")
        _run_git(["branch", "-M", branch], mirror)
        push_args = ["push"]
        if remote_oid:
            push_args.append(f"--force-with-lease=refs/heads/{branch}:{remote_oid}")
        push_args.extend(["-u", "origin", branch])
        push_res = _run_git_network(push_args, mirror, repo_url, sync_config, timeout=240)
        if push_res.returncode != 0:
            raise RuntimeError(f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")
        _checkpoint_remote_oid(paths, sync_config, mirror)
        _run_git(["reflog", "expire", "--expire=now", "--all"], mirror, timeout=60)
        _run_git(["gc", "--prune=now"], mirror, timeout=180)
        pushed = True
    elif should_compact:
        # Large repo: squash base tree + metadata first, then push conversations in ~35 MB batches
        orph = _run_git(["checkout", "--orphan", "_agy_compact"], mirror)
        if orph.returncode != 0:
            raise RuntimeError(f"git orphan failed: {orph.stderr.strip()}")
        _run_git(["rm", "-rf", "--cached", "--ignore-unmatch", "."], mirror, timeout=120)
        add_base = _run_git(["add", "-A", "--", root_name], mirror)
        if add_base.returncode != 0:
            raise RuntimeError(f"git add base failed: {add_base.stderr.strip()}")
        if (sync_root / "conversations").exists():
            _run_git(["reset", "-q", "--", f"{root_name}/conversations"], mirror)
        cm_base = _run_git(
            ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", f"sync({dev_id}): base snapshot {utc_now_iso()}"],
            mirror,
        )
        if cm_base.returncode != 0:
            raise RuntimeError(f"git commit base failed: {cm_base.stderr.strip() or cm_base.stdout.strip()}")
        _run_git(["branch", "-M", branch], mirror)
        push_args = ["push"]
        if remote_oid:
            push_args.append(f"--force-with-lease=refs/heads/{branch}:{remote_oid}")
        push_args.extend(["-u", "origin", branch])
        push_base = _run_git_network(push_args, mirror, repo_url, sync_config, timeout=240)
        if push_base.returncode != 0:
            raise RuntimeError(f"git push base failed: {push_base.stderr.strip() or push_base.stdout.strip()}")
        _checkpoint_remote_oid(paths, sync_config, mirror)
        pushed = True

        batches = _group_units_into_batches(conv_units, batch_bytes)
        total_batches = len(batches)
        for idx, batch in enumerate(batches, 1):
            batch_mb = sum(_dir_size_bytes(u) for u in batch) / (1024 * 1024)
            pct = min(97, 65 + int(30 * idx / max(1, total_batches)))
            update_progress(
                paths,
                stage="upload_push",
                percent=pct,
                detail=f"Pushing conversations batch {idx}/{total_batches} ({batch_mb:.1f} MB)...",
            )
            rel_paths = [u.relative_to(mirror).as_posix() for u in batch]
            if _commit_and_push_batch_with_recovery(
                mirror,
                branch,
                repo_url,
                sync_config,
                rel_paths,
                f"sync({dev_id}): conversations batch {idx}/{total_batches}",
            ):
                _checkpoint_remote_oid(paths, sync_config, mirror)

        _run_git(["reflog", "expire", "--expire=now", "--all"], mirror, timeout=60)
        _run_git(["gc", "--prune=now"], mirror, timeout=180)
    else:
        def _split_dirty_status() -> tuple[list[str], set[Path]]:
            st_res = _run_git(["status", "--porcelain", "-uall"], mirror)
            d_non: list[str] = []
            d_conv: set[Path] = set()
            if not st_res.stdout.strip():
                return d_non, d_conv
            conv_prefix = f"{root_name}/conversations/"
            for line in st_res.stdout.splitlines():
                if len(line) < 4:
                    continue
                xy = line[:2]
                rel_p = line[3:].strip().strip('"')
                if " -> " in rel_p:
                    rel_p = rel_p.split(" -> ", 1)[1].strip('"')
                if rel_p.startswith(conv_prefix) and "D" not in xy:
                    parts = rel_p[len(conv_prefix):].split("/")
                    if len(parts) >= 2:
                        d_conv.add(sync_root / "conversations" / parts[0] / parts[1])
                    elif parts and parts[0]:
                        d_conv.add(sync_root / "conversations" / parts[0])
                else:
                    d_non.append(rel_p)
            return d_non, d_conv

        dirty_non_conv, dirty_conv_units = _split_dirty_status()
        for attempt in range(4):
            if not dirty_non_conv:
                break
            _stage_paths_safely(mirror, dirty_non_conv)
            if _run_git(["diff", "--cached", "--quiet"], mirror).returncode == 0:
                break
            cm_res = _run_git(
                ["-c", "user.name=agy-sync", "-c", "user.email=agy-sync@local", "commit", "-m", f"sync({dev_id}): {utc_now_iso()}"],
                mirror,
            )
            if cm_res.returncode != 0:
                break
            push_res = _run_git_network(["push", "-u", "origin", branch], mirror, repo_url, sync_config, timeout=240)
            if push_res.returncode == 0:
                _checkpoint_remote_oid(paths, sync_config, mirror)
                pushed = True
                break
            if not _is_non_fast_forward_err(push_res) or attempt >= 3:
                raise RuntimeError(f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")
            time.sleep(1.0)
            mirror, remote_oid = ensure_git_mirror(paths, repo_url, branch=branch, sync_config=sync_config)
            export_res = export_unpacked_tree_for_git(paths, sync_config, sync_root, target_modules=target_modules)
            dirty_non_conv, dirty_conv_units = _split_dirty_status()

        if dirty_conv_units:
            unit_sizes = [
                (u, _dir_size_bytes(u))
                for u in sorted(dirty_conv_units, key=lambda p: p.as_posix())
                if u.is_file() or (u.is_dir() and any(f.is_file() for f in u.rglob("*")))
            ]
            batches = _group_units_into_batches(unit_sizes, batch_bytes)
            total_batches = len(batches)
            for idx, batch in enumerate(batches, 1):
                batch_mb = sum(_dir_size_bytes(u) for u in batch) / (1024 * 1024)
                pct = min(97, 85 + int(12 * idx / max(1, total_batches)))
                update_progress(
                    paths,
                    stage="upload_push",
                    percent=pct,
                    detail=f"Pushing conversations batch {idx}/{total_batches} ({batch_mb:.1f} MB)...",
                )
                rel_paths = [u.relative_to(mirror).as_posix() for u in batch]
                if _commit_and_push_batch_with_recovery(
                    mirror,
                    branch,
                    repo_url,
                    sync_config,
                    rel_paths,
                    f"sync({dev_id}): conversations batch {idx}/{total_batches}",
                ):
                    _checkpoint_remote_oid(paths, sync_config, mirror)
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

    user_res = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, check=False, **_NO_WINDOW_KWARGS)
    if user_res.returncode != 0 or not user_res.stdout.strip():
        return {"ok": False, "error": "GitHub CLI (`gh`) is not signed in. Run `gh auth login` or paste your private repo URL manually."}

    login = user_res.stdout.strip()
    clean_name = "".join(ch for ch in (repo_name or "agy-sync-data") if ch.isalnum() or ch in "-._") or "agy-sync-data"
    full_name = f"{login}/{clean_name}"

    view_res = subprocess.run(
        ["gh", "repo", "view", full_name, "--json", "url,isPrivate"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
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
            encoding="utf-8",
            errors="replace",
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
