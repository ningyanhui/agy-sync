"""Opt-in Secrets & Cross-OS Environment Variables Sync with optional PBKDF2+HMAC encryption."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import struct
from pathlib import Path
from typing import Any

from .config_store import save_sync_config, utc_now_iso
from .merge_engine import sha256_bytes
from .paths import SyncPaths, current_os_name, resolve_remote_cache_dir, safe_join
from .secrets_filter import is_excluded
from .snapshots import create_snapshot

PASSPHRASE_FILENAME = "secrets-passphrase.local.json"
SECRETS_BUNDLE_FILENAME = "secrets-bundle.json"
PBKDF2_ITERATIONS = 200_000
ENC_VERSION_TAG = b"agy-enc-v1"

MANAGED_ZSHRC_START = "# >>> agy-sync env >>>"
MANAGED_ZSHRC_END = "# <<< agy-sync env <<<"

KNOWN_PORTABLE_PLUGIN_DATA_FILES = [
    "plugin_data/agy-powertools/ai-providers.json",
    "home/.qbi/config.yaml",
    "home/.lark-cli/config.json",
]

ENV_NAME_PATTERNS = (
    "KEY",
    "TOKEN",
    "SECRET",
    "ARK_",
    "OPENAI",
    "GEMINI",
    "ANTHROPIC",
    "DEEPSEEK",
    "DASHSCOPE",
    "VOLC",
    "BYTED",
    "CLAUDE",
    "ALIBABA_CLOUD",
)

EXCLUDED_ENV_PREFIXES = (
    "ANTIGRAVITY_",
    "AGY_",
    "SSH_",
    "SESSION",
    "GPG_",
    "WINDOWS_",
    "WINDIR",
    "PROGRAM",
    "VSCODE_",
    "CURSOR_",
)

SECRET_DISCOVERY_REASONS = (
    "excluded_file:.env",
    "env_secret",
    "local_json_secret",
    "secret_name:",
)


class PassphraseRequiredError(RuntimeError):
    """Raised when an encrypted secrets bundle is pulled without a local passphrase."""


class PassphraseInvalidError(RuntimeError):
    """Raised when the local passphrase fails HMAC verification."""


def passphrase_file_path(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / PASSPHRASE_FILENAME


def load_secrets_passphrase(paths: SyncPaths) -> str:
    p = passphrase_file_path(paths)
    if not p.exists():
        return ""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return str(data.get("passphrase") or "") if isinstance(data, dict) else ""
    except Exception:
        return ""


def has_secrets_passphrase(paths: SyncPaths) -> bool:
    return bool(load_secrets_passphrase(paths))


def save_secrets_passphrase(paths: SyncPaths, passphrase: str) -> dict[str, Any]:
    p = passphrase_file_path(paths)
    clean = str(passphrase or "")
    if not clean:
        p.unlink(missing_ok=True)
        return {"ok": True, "hasPassphrase": False}
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(
        json.dumps({"passphrase": clean, "updatedAt": utc_now_iso()}, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, p)
    return {"ok": True, "hasPassphrase": True}


def _xor_keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + struct.pack(">I", counter)).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_payload_json(payload: dict[str, Any], passphrase: str) -> dict[str, Any]:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, PBKDF2_ITERATIONS, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    stream = _xor_keystream(enc_key, nonce, len(raw))
    ciphertext = bytes(a ^ b for a, b in zip(raw, stream))
    mac = hmac.new(mac_key, ENC_VERSION_TAG + salt + nonce + ciphertext, hashlib.sha256).digest()
    return {
        "schemaVersion": 1,
        "encrypted": True,
        "kdf": "pbkdf2-sha256",
        "iterations": PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "mac": base64.b64encode(mac).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
    }


def decrypt_payload_json(envelope: dict[str, Any], passphrase: str) -> dict[str, Any]:
    if not envelope.get("encrypted"):
        payload = envelope.get("payload")
        return payload if isinstance(payload, dict) else {}

    if not passphrase:
        raise PassphraseRequiredError("Sync passphrase is required to decrypt secrets-bundle.json.")

    try:
        salt = base64.b64decode(str(envelope["salt"]))
        nonce = base64.b64decode(str(envelope["nonce"]))
        got_mac = base64.b64decode(str(envelope["mac"]))
        ciphertext = base64.b64decode(str(envelope["ciphertext"]))
        iters = int(envelope.get("iterations") or PBKDF2_ITERATIONS)
    except Exception as exc:
        raise PassphraseInvalidError(f"Malformed encrypted secrets bundle: {exc}") from exc

    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iters, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    expected_mac = hmac.new(mac_key, ENC_VERSION_TAG + salt + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_mac, got_mac):
        raise PassphraseInvalidError("Invalid sync passphrase for secrets-bundle.json.")

    stream = _xor_keystream(enc_key, nonce, len(ciphertext))
    plain = bytes(a ^ b for a, b in zip(ciphertext, stream))
    obj = json.loads(plain.decode("utf-8"))
    return obj if isinstance(obj, dict) else {}


def file_id_to_local_path(paths: SyncPaths, file_id: str) -> Path | None:
    clean = str(file_id or "").replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        return None
    if clean.startswith("agents/"):
        return safe_join(paths.agents_dir, clean[len("agents/"):])
    if clean.startswith("config/"):
        return safe_join(paths.config_dir, clean[len("config/"):])
    if clean.startswith("plugin_data/"):
        return safe_join(paths.antigravity_dir / "plugin_data", clean[len("plugin_data/"):])
    if clean.startswith("home/"):
        return safe_join(paths.home_dir, clean[len("home/"):])
    return None


def local_path_to_file_id(paths: SyncPaths, local_path: str | Path) -> str | None:
    raw = str(local_path or "").strip()
    if not raw:
        return None
    if raw.replace("\\", "/").startswith(("agents/", "config/", "plugin_data/", "home/")):
        norm = raw.replace("\\", "/").lstrip("/")
        return norm if file_id_to_local_path(paths, norm) is not None else None

    try:
        p = Path(raw).expanduser().resolve()
    except Exception:
        return None

    for prefix, base in (
        ("agents", paths.agents_dir.resolve()),
        ("config", paths.config_dir.resolve()),
        ("plugin_data", (paths.antigravity_dir / "plugin_data").resolve()),
        ("home", paths.home_dir.resolve()),
    ):
        try:
            rel = p.relative_to(base).as_posix()
            if rel and rel != ".":
                return f"{prefix}/{rel}"
        except ValueError:
            continue
    return None


def _extract_key_names(fpath: Path) -> list[str]:
    if not fpath.exists() or not fpath.is_file():
        return []
    try:
        txt = fpath.read_text(encoding="utf-8", errors="ignore")
        if fpath.suffix.lower() == ".json":
            obj = json.loads(txt)
            if isinstance(obj, dict):
                return [str(k) for k in list(obj.keys())[:15]]
            return []
        if fpath.suffix.lower() in (".yaml", ".yml"):
            ykeys: list[str] = []
            for line in txt.splitlines():
                if line and not line.startswith((" ", "\t", "#")) and ":" in line:
                    ykeys.append(line.split(":", 1)[0].strip())
            return ykeys[:15]
        keys: list[str] = []
        for line in txt.splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                keys.append(s.split("=", 1)[0].strip())
        return keys[:15]
    except Exception:
        return []


def discover_local_secret_files(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_file_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sec_cfg = sync_config.get("secrets") or {}
    allowed = set(str(x) for x in (sec_cfg.get("allowedFiles") or []) if x)
    custom_ids = set(str(x) for x in (sec_cfg.get("customFiles") or []) if x)
    rem_ids = set(remote_file_ids or set())

    skill_files: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    skip_dirs = {"node_modules", ".venv", "venv", "__pycache__", ".git", "dist", "build", "evals"}
    for root, prefix in (
        (paths.agents_dir / "skills", "agents/skills"),
        (paths.config_dir, "config"),
    ):
        if not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            if any(part in skip_dirs for part in rel.lower().split("/")):
                continue
            logical = f"{prefix}/{rel}"
            if logical.startswith(("config/plugins/agy-sync/", "config/plugins/gdrive/auth.json")):
                continue
            exc, reason = is_excluded(logical)
            if exc and any(reason.startswith(r) for r in SECRET_DISCOVERY_REASONS):
                seen_ids.add(logical)
                skill_files.append({
                    "fileId": logical,
                    "localPath": str(f),
                    "exists": True,
                    "inRemote": logical in rem_ids,
                    "allowed": logical in allowed,
                    "custom": False,
                    "keyNames": _extract_key_names(f),
                })

    for fid in sorted(rem_ids):
        if fid.startswith(("agents/skills/", "config/")) and fid not in seen_ids:
            lp = file_id_to_local_path(paths, fid)
            seen_ids.add(fid)
            skill_files.append({
                "fileId": fid,
                "localPath": str(lp) if lp else "",
                "exists": bool(lp and lp.exists()),
                "inRemote": True,
                "allowed": fid in allowed,
                "custom": False,
                "keyNames": _extract_key_names(lp) if lp and lp.exists() else [],
            })

    plugin_and_custom: list[dict[str, Any]] = []
    candidate_custom = set(KNOWN_PORTABLE_PLUGIN_DATA_FILES) | custom_ids | {
        fid for fid in (allowed | rem_ids) if fid.startswith(("plugin_data/", "home/"))
    }
    for fid in sorted(candidate_custom):
        lp = file_id_to_local_path(paths, fid)
        exists = bool(lp and lp.exists() and lp.is_file())
        if not exists and fid not in custom_ids and fid not in allowed and fid not in rem_ids:
            continue
        plugin_and_custom.append({
            "fileId": fid,
            "localPath": str(lp) if lp else "",
            "exists": exists,
            "inRemote": fid in rem_ids,
            "allowed": fid in allowed,
            "custom": fid in custom_ids,
            "keyNames": _extract_key_names(lp) if exists and lp else [],
        })

    return skill_files, plugin_and_custom


def _read_managed_zshrc_env(rc_path: Path) -> dict[str, str]:
    if not rc_path.exists():
        return {}
    try:
        lines = rc_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return {}
    in_block = False
    found: dict[str, str] = {}
    for line in lines:
        s = line.strip()
        if s == MANAGED_ZSHRC_START:
            in_block = True
            continue
        if s == MANAGED_ZSHRC_END:
            in_block = False
            continue
        if in_block and s.startswith("export ") and "=" in s:
            body = s[len("export "):]
            k, v = body.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
                v = v[1:-1].replace("'\"'\"'", "'")
            elif len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                v = v[1:-1]
            if k:
                found[k] = v
    return found


def read_local_env_vars(paths: SyncPaths, env_override: dict[str, str] | None = None) -> dict[str, str]:
    if env_override is not None:
        merged = dict(env_override)
        merged.update(_read_managed_zshrc_env(paths.home_dir / ".zshrc"))
        return merged

    merged = dict(os.environ)
    if os.name == "nt":
        try:
            import winreg  # type: ignore[import-not-found]

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ) as key:
                idx = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(key, idx)
                        if isinstance(name, str) and isinstance(val, str):
                            merged[name] = val
                        idx += 1
                    except OSError:
                        break
        except Exception:
            pass
    else:
        merged.update(_read_managed_zshrc_env(paths.home_dir / ".zshrc"))
    return merged


def _is_candidate_env_name(name: str) -> bool:
    up = name.upper()
    if any(up.startswith(p) for p in EXCLUDED_ENV_PREFIXES):
        return False
    return any(pat in up for pat in ENV_NAME_PATTERNS)


def discover_candidate_env_names(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_env_names: set[str] | None = None,
    env_override: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    sec_cfg = sync_config.get("secrets") or {}
    allowed = set(str(x) for x in (sec_cfg.get("allowedEnvVars") or []) if x)
    rem_names = set(remote_env_names or set())
    local_env = read_local_env_vars(paths, env_override=env_override)

    names = sorted(
        {k for k in local_env if _is_candidate_env_name(k)} | allowed | rem_names
    )
    items: list[dict[str, Any]] = []
    for name in names:
        val = local_env.get(name, "")
        items.append({
            "name": name,
            "hasLocalValue": bool(val),
            "valueLength": len(val),
            "inRemote": name in rem_names,
            "allowed": name in allowed,
        })
    return items


def _shell_single_quote(val: str) -> str:
    return "'" + val.replace("'", "'\"'\"'") + "'"


def _update_shell_rc_managed_block(rc_path: Path, env_map: dict[str, str], dry_run: bool = False) -> None:
    existing_env = _read_managed_zshrc_env(rc_path)
    combined = dict(existing_env)
    combined.update(env_map)

    lines: list[str] = []
    if rc_path.exists():
        raw_lines = rc_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        skip = False
        for line in raw_lines:
            s = line.strip()
            if s == MANAGED_ZSHRC_START:
                skip = True
                continue
            if s == MANAGED_ZSHRC_END:
                skip = False
                continue
            if not skip:
                lines.append(line)

    block = [MANAGED_ZSHRC_START]
    for k in sorted(combined.keys()):
        block.append(f"export {k}={_shell_single_quote(combined[k])}")
    block.append(MANAGED_ZSHRC_END)

    if lines and lines[-1].strip():
        lines.append("")
    lines.extend(block)
    new_text = "\n".join(lines) + "\n"
    if not dry_run:
        rc_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = rc_path.with_name(f"{rc_path.name}.{os.getpid()}.tmp")
        tmp.write_text(new_text, encoding="utf-8")
        os.replace(tmp, rc_path)


def write_env_vars_cross_os(
    paths: SyncPaths,
    env_map: dict[str, str],
    os_name: str | None = None,
    dry_run: bool = False,
    use_registry: bool = True,
) -> dict[str, Any]:
    target_os = os_name or current_os_name()
    written: list[str] = []
    if not env_map:
        return {"written": written, "target": target_os}

    if target_os == "windows" and use_registry and os.name == "nt":
        if not dry_run:
            import winreg  # type: ignore[import-not-found]

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
                for k, v in sorted(env_map.items()):
                    winreg.SetValueEx(key, k, 0, winreg.REG_SZ, str(v))
                    os.environ[k] = str(v)
                    written.append(k)
            try:
                import ctypes

                ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000, None)
            except Exception:
                pass
        else:
            written = sorted(env_map.keys())
        return {"written": written, "target": "windows_hkcu"}

    zshrc = paths.home_dir / ".zshrc"
    _update_shell_rc_managed_block(zshrc, env_map, dry_run=dry_run)
    bashrc = paths.home_dir / ".bashrc"
    if bashrc.exists():
        _update_shell_rc_managed_block(bashrc, env_map, dry_run=dry_run)
    if not dry_run:
        for k, v in env_map.items():
            os.environ[k] = str(v)
    written = sorted(env_map.keys())
    return {"written": written, "target": str(zshrc)}


def build_secrets_bundle(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    dest_path: Path,
    prev_remote_bundle: Path | None = None,
    env_override: dict[str, str] | None = None,
) -> dict[str, Any]:
    modules = sync_config.get("modules") or {}
    if not modules.get("secrets", False):
        return {"included": False}

    sec_cfg = sync_config.get("secrets") or {}
    allowed_files = sorted(set(str(x) for x in (sec_cfg.get("allowedFiles") or []) if x))
    allowed_envs = sorted(set(str(x) for x in (sec_cfg.get("allowedEnvVars") or []) if x))
    passphrase = load_secrets_passphrase(paths)

    files_payload: dict[str, dict[str, Any]] = {}
    env_payload: dict[str, str] = {}

    if prev_remote_bundle and prev_remote_bundle.exists():
        try:
            prev_env = json.loads(prev_remote_bundle.read_text(encoding="utf-8"))
            prev_plain = decrypt_payload_json(prev_env, passphrase)
            if isinstance(prev_plain.get("files"), dict):
                files_payload.update(prev_plain["files"])
            if isinstance(prev_plain.get("envVars"), dict):
                env_payload.update({str(k): str(v) for k, v in prev_plain["envVars"].items()})
        except (PassphraseRequiredError, PassphraseInvalidError) as exc:
            return {"included": False, "needsPassphrase": True, "error": str(exc)}
        except Exception:
            pass

    for fid in allowed_files:
        lp = file_id_to_local_path(paths, fid)
        if lp and lp.exists() and lp.is_file():
            raw = lp.read_bytes()
            files_payload[fid] = {
                "contentB64": base64.b64encode(raw).decode("ascii"),
                "sha256": sha256_bytes(raw),
                "mtime": lp.stat().st_mtime,
            }

    local_env = read_local_env_vars(paths, env_override=env_override)
    for ename in allowed_envs:
        if ename in local_env and local_env[ename] != "":
            env_payload[ename] = str(local_env[ename])

    if not files_payload and not env_payload:
        return {"included": False}

    payload = {
        "schemaVersion": 1,
        "updatedAt": utc_now_iso(),
        "files": files_payload,
        "envVars": env_payload,
    }
    envelope = (
        encrypt_payload_json(payload, passphrase)
        if passphrase
        else {"schemaVersion": 1, "encrypted": False, "payload": payload}
    )

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_path.with_name(f"{dest_path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(envelope, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, dest_path)

    return {
        "included": True,
        "encrypted": bool(passphrase),
        "fileIds": sorted(files_payload.keys()),
        "envNames": sorted(env_payload.keys()),
        "bundlePath": str(dest_path),
    }


def apply_secrets_bundle(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    bundle_path: Path,
    dry_run: bool = False,
    os_name_override: str | None = None,
    use_registry: bool = True,
) -> dict[str, Any]:
    modules = sync_config.get("modules") or {}
    if not modules.get("secrets", False) or not bundle_path.exists():
        return {"applied": False, "skipped": True}

    try:
        envelope = json.loads(bundle_path.read_text(encoding="utf-8"))
        passphrase = load_secrets_passphrase(paths)
        payload = decrypt_payload_json(envelope, passphrase)
    except (PassphraseRequiredError, PassphraseInvalidError) as exc:
        return {"applied": False, "ok": False, "needsPassphrase": True, "error": str(exc)}
    except Exception as exc:
        return {"applied": False, "ok": False, "error": str(exc)}

    files_map = payload.get("files") or {}
    env_map = {str(k): str(v) for k, v in (payload.get("envVars") or {}).items() if k}

    snap_targets: list[Path] = []
    for fid in files_map:
        lp = file_id_to_local_path(paths, fid)
        if lp and lp.exists() and lp.is_file():
            snap_targets.append(lp)

    snap_id = ""
    if not dry_run and snap_targets:
        snap_id = create_snapshot(paths, "pre-secrets", snap_targets)

    files_written: list[str] = []
    for fid, fobj in sorted(files_map.items()):
        lp = file_id_to_local_path(paths, fid)
        if lp is None or not isinstance(fobj, dict):
            continue
        try:
            raw = base64.b64decode(str(fobj.get("contentB64") or ""))
        except Exception:
            continue
        if not dry_run:
            lp.parent.mkdir(parents=True, exist_ok=True)
            tmp = lp.with_name(f"{lp.name}.{os.getpid()}.tmp")
            tmp.write_bytes(raw)
            os.replace(tmp, lp)
        files_written.append(fid)

    env_res = write_env_vars_cross_os(
        paths,
        env_map,
        os_name=os_name_override,
        dry_run=dry_run,
        use_registry=use_registry,
    )

    if not dry_run:
        sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
        sec_cfg["allowedFiles"] = sorted(set(sec_cfg.get("allowedFiles") or []) | set(files_written))
        sec_cfg["allowedEnvVars"] = sorted(set(sec_cfg.get("allowedEnvVars") or []) | set(env_map.keys()))
        sync_config["secrets"] = sec_cfg
        save_sync_config(paths, sync_config)

    return {
        "applied": True,
        "ok": True,
        "encrypted": bool(envelope.get("encrypted")),
        "filesWritten": files_written,
        "envVarsWritten": env_res.get("written", []),
        "snapshotId": snap_id,
    }


def _load_remote_secrets_index(paths: SyncPaths, sync_config: dict[str, Any], remote_meta: dict[str, Any] | None) -> dict[str, Any]:
    if remote_meta is None:
        pull_dir = resolve_remote_cache_dir(paths, sync_config)
        mf = pull_dir / "sync-meta.json"
        if not mf.exists() and pull_dir != paths.staging_pull_dir:
            mf = paths.staging_pull_dir / "sync-meta.json"
        if mf.exists():
            try:
                remote_meta = json.loads(mf.read_text(encoding="utf-8"))
            except Exception:
                remote_meta = {}
        else:
            remote_meta = {}
    idx = (remote_meta or {}).get("secretsIndex")
    return idx if isinstance(idx, dict) else {}


def build_secrets_view(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    remote_meta: dict[str, Any] | None = None,
    env_override: dict[str, str] | None = None,
) -> dict[str, Any]:
    idx = _load_remote_secrets_index(paths, sync_config, remote_meta)
    rem_files = set(str(x) for x in (idx.get("fileIds") or []) if x)
    rem_envs = set(str(x) for x in (idx.get("envNames") or []) if x)

    skill_files, plugin_files = discover_local_secret_files(paths, sync_config, remote_file_ids=rem_files)
    env_vars = discover_candidate_env_names(paths, sync_config, remote_env_names=rem_envs, env_override=env_override)
    sec_cfg = sync_config.get("secrets") or {}
    return {
        "enabled": bool((sync_config.get("modules") or {}).get("secrets", False)),
        "hasPassphrase": has_secrets_passphrase(paths),
        "remoteEncrypted": bool(idx.get("encrypted", False)),
        "skillFiles": skill_files,
        "pluginFiles": plugin_files,
        "envVars": env_vars,
        "allowedCount": len(sec_cfg.get("allowedFiles") or []) + len(sec_cfg.get("allowedEnvVars") or []),
    }


def toggle_secret_file(paths: SyncPaths, sync_config: dict[str, Any], file_id: str, allowed: bool) -> dict[str, Any]:
    fid = str(file_id or "").replace("\\", "/").lstrip("/")
    sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
    cur = set(str(x) for x in (sec_cfg.get("allowedFiles") or []) if x)
    if allowed and fid:
        cur.add(fid)
    else:
        cur.discard(fid)
    sec_cfg["allowedFiles"] = sorted(cur)
    sync_config["secrets"] = sec_cfg
    save_sync_config(paths, sync_config)
    return {"ok": True, "fileId": fid, "allowed": allowed}


def toggle_secret_env(paths: SyncPaths, sync_config: dict[str, Any], name: str, allowed: bool) -> dict[str, Any]:
    ename = str(name or "").strip()
    sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
    cur = set(str(x) for x in (sec_cfg.get("allowedEnvVars") or []) if x)
    if allowed and ename:
        cur.add(ename)
    else:
        cur.discard(ename)
    sec_cfg["allowedEnvVars"] = sorted(cur)
    sync_config["secrets"] = sec_cfg
    save_sync_config(paths, sync_config)
    return {"ok": True, "name": ename, "allowed": allowed}


def add_custom_secret_file(paths: SyncPaths, sync_config: dict[str, Any], raw_path: str) -> dict[str, Any]:
    fid = local_path_to_file_id(paths, raw_path)
    if not fid:
        return {"ok": False, "error": "Path must be inside your home directory (~/.gemini, ~/.agents, or ~)."}
    sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
    custom = set(str(x) for x in (sec_cfg.get("customFiles") or []) if x)
    allowed = set(str(x) for x in (sec_cfg.get("allowedFiles") or []) if x)
    custom.add(fid)
    allowed.add(fid)
    sec_cfg["customFiles"] = sorted(custom)
    sec_cfg["allowedFiles"] = sorted(allowed)
    sync_config["secrets"] = sec_cfg
    save_sync_config(paths, sync_config)
    return {"ok": True, "fileId": fid}


def remove_custom_secret_file(paths: SyncPaths, sync_config: dict[str, Any], file_id: str) -> dict[str, Any]:
    fid = str(file_id or "").replace("\\", "/").lstrip("/")
    sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
    sec_cfg["customFiles"] = sorted(x for x in (sec_cfg.get("customFiles") or []) if x != fid)
    sec_cfg["allowedFiles"] = sorted(x for x in (sec_cfg.get("allowedFiles") or []) if x != fid)
    sync_config["secrets"] = sec_cfg
    save_sync_config(paths, sync_config)
    return {"ok": True, "fileId": fid}


def add_custom_secret_env(paths: SyncPaths, sync_config: dict[str, Any], name: str) -> dict[str, Any]:
    ename = str(name or "").strip()
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ename):
        return {"ok": False, "error": "Invalid environment variable name."}
    sec_cfg = dict(sync_config.get("secrets") or {"allowedFiles": [], "allowedEnvVars": [], "customFiles": []})
    allowed = set(str(x) for x in (sec_cfg.get("allowedEnvVars") or []) if x)
    allowed.add(ename)
    sec_cfg["allowedEnvVars"] = sorted(allowed)
    sync_config["secrets"] = sec_cfg
    save_sync_config(paths, sync_config)
    return {"ok": True, "name": ename}
