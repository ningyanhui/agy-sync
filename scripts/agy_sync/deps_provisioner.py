"""Cross-OS dependency manifest generation, auditing, path rewriting, and auto-installation."""

from __future__ import annotations

import json
import os
import re
import shutil
import site
import subprocess
from pathlib import Path
from typing import Any

try:
    import tomllib  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - Python < 3.11 fallback
    tomllib = None  # type: ignore[assignment]

from .paths import (
    SyncPaths,
    current_os_name,
    materialize_path_str,
    tokenize_path_str,
)
from .project_matcher import get_git_remote_origin, normalize_git_remote

KNOWN_OFFICIAL_PLUGINS = {
    "office-docx",
    "office-excel",
    "presentations",
    "gdrive",
    "cloudflare",
    "context7",
    "agy-dart",
    "agy-powertools",
    "mempalace",
}


def is_marketplace_plugin_entry(plugin_name: str, cfg_entry: Any) -> bool:
    """Return True only when config.json records an actual Marketplace install with a catalog ID."""
    _ = plugin_name
    if isinstance(cfg_entry, dict):
        installed_from = cfg_entry.get("installedFrom")
        if isinstance(installed_from, dict) and str(installed_from.get("id") or "").strip():
            return True
    return False


def _which(names: list[str]) -> str:
    for n in names:
        hit = shutil.which(n)
        if hit:
            return hit
    return ""


def detect_runtimes() -> dict[str, str]:
    """Detect available system runtimes on the current machine."""
    return {
        "node": _which(["node"]),
        "npm": _which(["npm"]),
        "npx": _which(["npx"]),
        "python": _which(["python3", "python"]),
        "pip": _which(["pip3", "pip"]),
        "uv": _which(["uv"]),
        "uvx": _which(["uvx"]),
        "git": _which(["git"]),
    }


def _tokenize_json_commands(obj: Any, home_dir: Path, runtimes: dict[str, str]) -> Any:
    if isinstance(obj, str):
        return tokenize_path_str(obj, home_dir, runtimes.get("node"), runtimes.get("python"))
    if isinstance(obj, list):
        return [_tokenize_json_commands(x, home_dir, runtimes) for x in obj]
    if isinstance(obj, dict):
        return {k: _tokenize_json_commands(v, home_dir, runtimes) for k, v in obj.items()}
    return obj


def _materialize_json_commands(
    obj: Any,
    os_name: str,
    home_dir: Path,
    runtimes: dict[str, str],
) -> Any:
    if isinstance(obj, str):
        return materialize_path_str(obj, os_name, home_dir, runtimes.get("node"), runtimes.get("python"))
    if isinstance(obj, list):
        return [_materialize_json_commands(x, os_name, home_dir, runtimes) for x in obj]
    if isinstance(obj, dict):
        return {k: _materialize_json_commands(v, os_name, home_dir, runtimes) for k, v in obj.items()}
    return obj


def _infer_pip_package(cmd: str) -> str:
    base = Path(cmd.replace("\\", "/")).name.lower()
    base = re.sub(r"\.(exe|cmd|bat)$", "", base)
    if base.endswith("-mcp"):
        return base[:-4]
    if base in {"mempalace", "mempalace-mcp"}:
        return "mempalace"
    return ""


def _package_json_has_runtime_deps(pkg_json_path: Path) -> bool:
    if not pkg_json_path.exists():
        return False
    try:
        data = json.loads(pkg_json_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    deps = data.get("dependencies")
    opt_deps = data.get("optionalDependencies")
    return (isinstance(deps, dict) and len(deps) > 0) or (isinstance(opt_deps, dict) and len(opt_deps) > 0)


def _python_manifest_has_deps(pkg_dir: Path) -> bool:
    req_path = pkg_dir / "requirements.txt"
    if req_path.exists():
        try:
            for line in req_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    return True
        except Exception:
            pass

    pyproj_path = pkg_dir / "pyproject.toml"
    if pyproj_path.exists():
        try:
            raw = pyproj_path.read_text(encoding="utf-8")
            if tomllib is not None:
                data = tomllib.loads(raw)
                proj_deps = (data.get("project") or {}).get("dependencies")
                if isinstance(proj_deps, list) and any(str(x).strip() for x in proj_deps):
                    return True
                poetry_deps = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies")
                if isinstance(poetry_deps, dict) and any(k != "python" for k in poetry_deps):
                    return True
            else:
                return bool(re.search(r"dependencies\s*=\s*\[[^\]]+\]", raw, re.DOTALL))
        except Exception:
            return False
    return False


def _inspect_package_dir(pkg_dir: Path, kind: str, name: str, home_dir: Path, runtimes: dict[str, str]) -> dict[str, Any]:
    has_pkg_json = (pkg_dir / "package.json").exists()
    has_req_txt = (pkg_dir / "requirements.txt").exists()
    has_pyproject = (pkg_dir / "pyproject.toml").exists()
    has_npm_deps = _package_json_has_runtime_deps(pkg_dir / "package.json")
    has_py_deps = _python_manifest_has_deps(pkg_dir)
    has_install_sh = (pkg_dir / "install.sh").exists()
    has_install_ps1 = (pkg_dir / "install.ps1").exists()

    mcp_servers: dict[str, Any] = {}
    mcp_file = pkg_dir / "mcp_config.json"
    if mcp_file.exists():
        try:
            raw_mcp = json.loads(mcp_file.read_text(encoding="utf-8"))
            for srv_name, srv_cfg in (raw_mcp.get("mcpServers") or {}).items():
                if not isinstance(srv_cfg, dict):
                    continue
                cmd = str(srv_cfg.get("command") or "")
                mcp_servers[srv_name] = {
                    "command": tokenize_path_str(cmd, home_dir, runtimes.get("node"), runtimes.get("python")),
                    "args": _tokenize_json_commands(srv_cfg.get("args") or [], home_dir, runtimes),
                    "inferredPipPackage": _infer_pip_package(cmd),
                }
        except Exception:
            pass

    return {
        "kind": kind,
        "name": name,
        "hasPackageJson": has_pkg_json,
        "hasRequirementsTxt": has_req_txt,
        "hasPyprojectToml": has_pyproject,
        "hasNpmDeps": has_npm_deps,
        "hasPythonDeps": has_py_deps,
        "hasInstallSh": has_install_sh,
        "hasInstallPs1": has_install_ps1,
        "gitRemote": normalize_git_remote(get_git_remote_origin(pkg_dir)),
        "mcpServers": mcp_servers,
    }


def build_dependencies_manifest(paths: SyncPaths, sync_config: dict[str, Any]) -> dict[str, Any]:
    """Build portable dependencies-manifest.json describing plugins, MCPs, and skill deps."""
    runtimes = detect_runtimes()
    cfg_json: dict[str, Any] = {}
    if paths.config_json_path.exists():
        try:
            cfg_json = json.loads(paths.config_json_path.read_text(encoding="utf-8"))
        except Exception:
            cfg_json = {}

    plugins_cfg = cfg_json.get("plugins") or {}
    marketplace_plugins: list[dict[str, Any]] = []
    custom_packages: list[dict[str, Any]] = []

    plugins_root = paths.config_dir / "plugins"
    if plugins_root.exists():
        for p_dir in sorted(plugins_root.iterdir()):
            if not p_dir.is_dir() or p_dir.name == "agy-sync":
                continue
            p_entry = plugins_cfg.get(p_dir.name) or {}
            installed_from = p_entry.get("installedFrom") if isinstance(p_entry, dict) else None
            if is_marketplace_plugin_entry(p_dir.name, p_entry):
                marketplace_plugins.append({
                    "dir": p_dir.name,
                    "catalogId": (installed_from or {}).get("id", ""),
                    "marketplace": (installed_from or {}).get("marketplace", ""),
                    "version": (installed_from or {}).get("version", ""),
                    "enabled": bool(p_entry.get("enabled", True)) if isinstance(p_entry, dict) else True,
                })
                # Also record MCP executables for official plugins that use external CLIs (e.g. mempalace-mcp)
                pkg_info = _inspect_package_dir(p_dir, "marketplace-plugin", p_dir.name, paths.home_dir, runtimes)
                if pkg_info["mcpServers"]:
                    custom_packages.append(pkg_info)
            else:
                custom_packages.append(
                    _inspect_package_dir(p_dir, "custom-plugin", p_dir.name, paths.home_dir, runtimes)
                )

    for skill_root_kind, skill_root in (
        ("config-skill", paths.config_dir / "skills"),
        ("agents-skill", paths.agents_dir / "skills"),
    ):
        if not skill_root.exists():
            continue
        for s_dir in sorted(skill_root.iterdir()):
            if not s_dir.is_dir():
                continue
            info = _inspect_package_dir(s_dir, skill_root_kind, s_dir.name, paths.home_dir, runtimes)
            if info["hasNpmDeps"] or info["hasPythonDeps"]:
                custom_packages.append(info)

    global_mcps: dict[str, Any] = {}
    global_mcp_path = paths.config_dir / "mcp_config.json"
    if global_mcp_path.exists() and global_mcp_path.stat().st_size > 0:
        try:
            raw_gmcp = json.loads(global_mcp_path.read_text(encoding="utf-8"))
            for srv_name, srv_cfg in (raw_gmcp.get("mcpServers") or {}).items():
                if not isinstance(srv_cfg, dict):
                    continue
                cmd = str(srv_cfg.get("command") or "")
                global_mcps[srv_name] = {
                    "command": tokenize_path_str(cmd, paths.home_dir, runtimes.get("node"), runtimes.get("python")),
                    "inferredPipPackage": _infer_pip_package(cmd),
                }
        except Exception:
            pass

    return {
        "schemaVersion": 1,
        "sourceOs": sync_config.get("os") or current_os_name(),
        "marketplacePlugins": marketplace_plugins,
        "packages": custom_packages,
        "globalMcps": global_mcps,
    }


def _resolve_package_dir(paths: SyncPaths, kind: str, name: str) -> Path:
    if kind in ("custom-plugin", "marketplace-plugin"):
        return paths.config_dir / "plugins" / name
    if kind == "config-skill":
        return paths.config_dir / "skills" / name
    return paths.agents_dir / "skills" / name


def _find_local_executable(base_name: str, home_dir: Path, runtimes: dict[str, str]) -> str:
    """Locate an executable by basename across PATH, ~/.local/bin, and Python user/system Scripts dirs."""
    clean = str(base_name or "").strip()
    if not clean:
        return ""
    hit = shutil.which(clean)
    if hit:
        return hit

    candidates: list[Path] = [home_dir / ".local" / "bin" / clean]
    py_path = runtimes.get("python") or ""
    if py_path:
        py_parent = Path(py_path).parent
        candidates.append(py_parent / "Scripts" / clean)
        candidates.append(py_parent / "bin" / clean)

    try:
        user_base = Path(site.getuserbase())
        candidates.append(user_base / "Scripts" / clean)
        candidates.append(user_base / "bin" / clean)
        if user_base.exists():
            for sub in sorted(user_base.glob("Python*")):
                candidates.append(sub / "Scripts" / clean)
    except Exception:
        pass

    for cand in candidates:
        if cand.exists() and cand.is_file():
            return str(cand)
    return ""


def _runtime_deps_json_packages(pkg_dir: Path) -> list[str]:
    """Return top-level package@version spec(s) from runtime/dependencies.json if present."""
    dep_file = pkg_dir / "runtime" / "dependencies.json"
    if not dep_file.exists():
        return []
    try:
        data = json.loads(dep_file.read_text(encoding="utf-8"))
        pkgs = data.get("packages") or []
        if not isinstance(pkgs, list) or not pkgs:
            return []
        first = pkgs[0]
        if isinstance(first, dict) and first.get("name"):
            ver = str(first.get("version") or "").strip()
            return [f"{first['name']}@{ver}" if ver else str(first["name"])]
    except Exception:
        pass
    return []


def _is_any_os_abs_path(p: str) -> bool:
    s = str(p or "").strip()
    if not s:
        return False
    return Path(s).is_absolute() or bool(re.match(r"^[A-Za-z]:[/\\]", s)) or s.startswith("/")


def _any_os_basename(p: str) -> str:
    s = str(p or "").strip().rstrip("/\\")
    if not s:
        return ""
    return re.split(r"[/\\]", s)[-1]


def _is_command_available(cmd_token: str, os_name: str, home_dir: Path, runtimes: dict[str, str]) -> tuple[bool, str]:
    resolved = materialize_path_str(cmd_token, os_name, home_dir, runtimes.get("node"), runtimes.get("python"))
    if not resolved:
        return True, ""
    if resolved in ("node", "python", "python3", "npx", "uv", "uvx", "git"):
        return bool(runtimes.get(resolved) or shutil.which(resolved)), resolved
    if _is_any_os_abs_path(resolved):
        p = Path(resolved)
        if p.exists():
            return True, resolved
        hit = _find_local_executable(_any_os_basename(resolved), home_dir, runtimes)
        return bool(hit), hit or resolved
    hit = _find_local_executable(resolved, home_dir, runtimes)
    return bool(hit), hit or resolved


def check_dependencies(paths: SyncPaths, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """Audit local environment against dependencies-manifest.json."""
    os_name = current_os_name()
    runtimes = detect_runtimes()
    if manifest is None:
        manifest = build_dependencies_manifest(paths, {"os": os_name})

    missing_runtimes: list[dict[str, str]] = []
    if not runtimes.get("node"):
        missing_runtimes.append({
            "runtime": "node",
            "installHint": "winget install OpenJS.NodeJS.LTS" if os_name == "windows" else "brew install node",
        })
    if not runtimes.get("python"):
        missing_runtimes.append({
            "runtime": "python",
            "installHint": "winget install Python.Python.3.12" if os_name == "windows" else "brew install python",
        })

    plugins_root = paths.config_dir / "plugins"
    missing_marketplace: list[dict[str, str]] = []
    for mp in manifest.get("marketplacePlugins") or []:
        p_dir = plugins_root / mp["dir"]
        if not p_dir.exists():
            missing_marketplace.append({
                "dir": mp["dir"],
                "catalogId": mp.get("catalogId", ""),
                "marketplace": mp.get("marketplace", ""),
            })

    missing_pkg_deps: list[dict[str, Any]] = []
    missing_mcp_execs: list[dict[str, Any]] = []
    path_rewrites_needed: list[str] = []

    for pkg in manifest.get("packages") or []:
        pkg_dir = _resolve_package_dir(paths, pkg["kind"], pkg["name"])
        if not pkg_dir.exists():
            continue
        needs_npm = pkg["hasNpmDeps"] if "hasNpmDeps" in pkg else (
            bool(pkg.get("hasPackageJson")) and _package_json_has_runtime_deps(pkg_dir / "package.json")
        )
        if needs_npm and not (pkg_dir / "node_modules").exists():
            missing_pkg_deps.append({
                "kind": pkg["kind"],
                "name": pkg["name"],
                "type": "npm",
                "path": str(pkg_dir),
            })
        needs_py = pkg["hasPythonDeps"] if "hasPythonDeps" in pkg else (
            bool(pkg.get("hasRequirementsTxt") or pkg.get("hasPyprojectToml")) and _python_manifest_has_deps(pkg_dir)
        )
        if needs_py and not (pkg_dir / ".venv").exists():
            missing_pkg_deps.append({
                "kind": pkg["kind"],
                "name": pkg["name"],
                "type": "python-venv",
                "path": str(pkg_dir),
            })

        rt_specs = _runtime_deps_json_packages(pkg_dir)
        if rt_specs and not (pkg_dir / "runtime" / "node_modules").exists():
            missing_pkg_deps.append({
                "kind": pkg["kind"],
                "name": pkg["name"],
                "type": "npm-runtime",
                "path": str(pkg_dir / "runtime"),
                "specs": rt_specs,
            })

        mcp_file = pkg_dir / "mcp_config.json"
        if mcp_file.exists() and pkg["kind"] == "custom-plugin":
            raw_txt = mcp_file.read_text(encoding="utf-8", errors="ignore")
            if (os_name != "windows" and (":\\" in raw_txt or ".exe" in raw_txt.lower())) or (
                os_name == "windows" and "/Users/" in raw_txt
            ):
                path_rewrites_needed.append(str(mcp_file))

        for srv_name, srv_info in (pkg.get("mcpServers") or {}).items():
            ok_cmd, resolved_cmd = _is_command_available(
                srv_info.get("command", ""), os_name, paths.home_dir, runtimes
            )
            if not ok_cmd:
                missing_mcp_execs.append({
                    "owner": pkg["name"],
                    "server": srv_name,
                    "command": resolved_cmd,
                    "inferredPipPackage": srv_info.get("inferredPipPackage", ""),
                })

    for srv_name, srv_info in (manifest.get("globalMcps") or {}).items():
        ok_cmd, resolved_cmd = _is_command_available(
            srv_info.get("command", ""), os_name, paths.home_dir, runtimes
        )
        if not ok_cmd:
            missing_mcp_execs.append({
                "owner": "global",
                "server": srv_name,
                "command": resolved_cmd,
                "inferredPipPackage": srv_info.get("inferredPipPackage", ""),
            })

    ok = not (missing_runtimes or missing_marketplace or missing_pkg_deps or missing_mcp_execs or path_rewrites_needed)
    return {
        "ok": ok,
        "os": os_name,
        "runtimes": runtimes,
        "missingRuntimes": missing_runtimes,
        "missingMarketplacePlugins": missing_marketplace,
        "missingPackageDeps": missing_pkg_deps,
        "missingMcpExecutables": missing_mcp_execs,
        "pathRewritesNeeded": path_rewrites_needed,
    }


def _rewrite_foreign_plugin_configs(paths: SyncPaths, os_name: str, runtimes: dict[str, str], dry_run: bool) -> list[str]:
    rewritten: list[str] = []
    plugins_root = paths.config_dir / "plugins"
    if not plugins_root.exists():
        return rewritten

    cfg_plugins: dict[str, Any] = {}
    if paths.config_json_path.exists():
        try:
            cfg_plugins = (json.loads(paths.config_json_path.read_text(encoding="utf-8")).get("plugins")) or {}
        except Exception:
            cfg_plugins = {}

    for p_dir in plugins_root.iterdir():
        if not p_dir.is_dir() or p_dir.name == "agy-sync":
            continue
        if is_marketplace_plugin_entry(p_dir.name, cfg_plugins.get(p_dir.name)):
            continue
        target_files = [p_dir / "mcp_config.json", p_dir / "hooks.json"]
        sidecars_dir = p_dir / "sidecars"
        if sidecars_dir.exists():
            target_files.extend(sorted(sidecars_dir.glob("*/sidecar.json")))

        for fpath in target_files:
            if not fpath.exists() or fpath.stat().st_size == 0:
                continue
            try:
                orig_text = fpath.read_text(encoding="utf-8")
                parsed = json.loads(orig_text)
            except Exception:
                continue
            converted = _materialize_json_commands(parsed, os_name, paths.home_dir, runtimes)
            if fpath.name == "mcp_config.json" and isinstance(converted, dict):
                for srv_cfg in (converted.get("mcpServers") or {}).values():
                    if not isinstance(srv_cfg, dict):
                        continue
                    cmd_str = str(srv_cfg.get("command") or "")
                    if cmd_str and _is_any_os_abs_path(cmd_str) and not Path(cmd_str).exists():
                        local_hit = _find_local_executable(_any_os_basename(cmd_str), paths.home_dir, runtimes)
                        if local_hit:
                            srv_cfg["command"] = local_hit
            new_text = json.dumps(converted, indent=2, ensure_ascii=False) + "\n"
            if new_text != orig_text:
                rewritten.append(str(fpath))
                if not dry_run:
                    tmp = fpath.with_name(f"{fpath.name}.{os.getpid()}.tmp")
                    tmp.write_text(new_text, encoding="utf-8")
                    os.replace(tmp, fpath)
    return rewritten


def install_dependencies(
    paths: SyncPaths,
    manifest: dict[str, Any] | None = None,
    dry_run: bool = False,
    allow_install_scripts: bool = False,
) -> dict[str, Any]:
    """Install only missing Node/Python/MCP dependencies and rewrite foreign-OS paths."""
    audit = check_dependencies(paths, manifest=manifest)
    os_name = audit["os"]
    runtimes = audit["runtimes"]

    no_window: dict[str, Any] = (
        {"creationflags": subprocess.CREATE_NO_WINDOW}
        if hasattr(subprocess, "CREATE_NO_WINDOW")
        else {}
    )
    rewritten = _rewrite_foreign_plugin_configs(paths, os_name, runtimes, dry_run=dry_run)
    actions: list[dict[str, Any]] = []

    for dep in audit["missingPackageDeps"]:
        pkg_dir = Path(dep["path"])
        if dep["type"] == "npm":
            npm_bin = runtimes.get("npm")
            if not npm_bin:
                actions.append({"target": dep["name"], "status": "blocked_no_npm"})
                continue
            cmd = [npm_bin, "ci", "--omit=dev"] if (pkg_dir / "package-lock.json").exists() else [npm_bin, "install", "--omit=dev"]
            if dry_run:
                actions.append({"target": dep["name"], "status": "would_run", "command": " ".join(cmd), "cwd": str(pkg_dir)})
            else:
                try:
                    res = subprocess.run(cmd, cwd=str(pkg_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False, **no_window)
                    actions.append({
                        "target": dep["name"],
                        "status": "installed" if res.returncode == 0 else "failed",
                        "command": " ".join(cmd),
                        "stderr": (res.stderr or "")[-400:],
                    })
                except OSError as exc:
                    actions.append({"target": dep["name"], "status": "failed", "command": " ".join(cmd), "stderr": str(exc)})

        elif dep["type"] == "npm-runtime":
            npm_bin = runtimes.get("npm")
            specs = [str(x) for x in (dep.get("specs") or []) if x]
            if not npm_bin:
                actions.append({"target": dep["name"], "status": "blocked_no_npm"})
                continue
            if not specs:
                continue
            cmd = [npm_bin, "install", "--no-save", "--no-package-lock", "--prefix", str(pkg_dir), *specs]
            if dry_run:
                actions.append({"target": dep["name"], "status": "would_run", "command": " ".join(cmd), "cwd": str(pkg_dir)})
            else:
                try:
                    res = subprocess.run(cmd, cwd=str(pkg_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False, **no_window)
                    actions.append({
                        "target": dep["name"],
                        "status": "installed" if res.returncode == 0 else "failed",
                        "command": " ".join(cmd),
                        "stderr": (res.stderr or "")[-400:],
                    })
                except OSError as exc:
                    actions.append({"target": dep["name"], "status": "failed", "command": " ".join(cmd), "stderr": str(exc)})

        elif dep["type"] == "python-venv":
            py = runtimes.get("python")
            if not py:
                actions.append({"target": dep["name"], "status": "blocked_no_python"})
                continue
            venv_dir = pkg_dir / ".venv"
            pip_bin = venv_dir / ("Scripts/pip.exe" if os_name == "windows" else "bin/pip")
            if dry_run:
                actions.append({"target": dep["name"], "status": "would_create_venv", "cwd": str(pkg_dir)})
            else:
                try:
                    subprocess.run([py, "-m", "venv", str(venv_dir)], capture_output=True, timeout=60, check=False, **no_window)
                    if (pkg_dir / "requirements.txt").exists():
                        cmd = [str(pip_bin), "install", "-r", "requirements.txt"]
                    else:
                        cmd = [str(pip_bin), "install", "."]
                    res = subprocess.run(cmd, cwd=str(pkg_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False, **no_window)
                    actions.append({
                        "target": dep["name"],
                        "status": "installed" if res.returncode == 0 else "failed",
                        "command": " ".join(cmd),
                        "stderr": (res.stderr or "")[-400:],
                    })
                except OSError as exc:
                    actions.append({"target": dep["name"], "status": "failed", "stderr": str(exc)})

    seen_pip: set[str] = set()
    for exe in audit["missingMcpExecutables"]:
        pkg_name = exe.get("inferredPipPackage") or ""
        if not pkg_name or pkg_name in seen_pip:
            continue
        seen_pip.add(pkg_name)
        if runtimes.get("uv"):
            cmd = [runtimes["uv"], "tool", "install", pkg_name]
        elif runtimes.get("python"):
            cmd = [runtimes["python"], "-m", "pip", "install", "--user", pkg_name]
        else:
            actions.append({"target": pkg_name, "status": "blocked_no_python_or_uv"})
            continue

        if dry_run:
            actions.append({"target": pkg_name, "status": "would_run", "command": " ".join(cmd)})
        else:
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False, **no_window)
                actions.append({
                    "target": pkg_name,
                    "status": "installed" if res.returncode == 0 else "failed",
                    "command": " ".join(cmd),
                    "stderr": (res.stderr or "")[-400:],
                })
            except OSError as exc:
                actions.append({"target": pkg_name, "status": "failed", "command": " ".join(cmd), "stderr": str(exc)})

    if allow_install_scripts and manifest:
        for pkg in manifest.get("packages") or []:
            if pkg["kind"] != "custom-plugin":
                continue
            pkg_dir = _resolve_package_dir(paths, pkg["kind"], pkg["name"])
            script = pkg_dir / ("install.ps1" if os_name == "windows" else "install.sh")
            if script.exists():
                cmd = (
                    ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script)]
                    if os_name == "windows"
                    else ["bash", str(script)]
                )
                if dry_run:
                    actions.append({"target": pkg["name"], "status": "would_run_script", "command": " ".join(cmd)})
                else:
                    try:
                        res = subprocess.run(cmd, cwd=str(pkg_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False, **no_window)
                        actions.append({
                            "target": pkg["name"],
                            "status": "installed" if res.returncode == 0 else "failed",
                            "command": " ".join(cmd),
                        })
                    except OSError as exc:
                        actions.append({"target": pkg["name"], "status": "failed", "command": " ".join(cmd), "stderr": str(exc)})

    return {
        "ok": True,
        "dryRun": dry_run,
        "rewrittenPaths": rewritten,
        "actions": actions,
        "missingRuntimes": audit["missingRuntimes"],
        "missingMarketplacePlugins": audit["missingMarketplacePlugins"],
    }
