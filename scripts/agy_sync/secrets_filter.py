"""Secret, cache, and platform-binary exclusion rules."""

from __future__ import annotations

import fnmatch
from typing import Iterable

# Directory names that should never be synchronized across devices
EXCLUDED_DIR_NAMES = {
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".git",
    ".cache",
    "crashes",
    "daemon",
    "presence",
    "locks",
    "hook_state",
    ".pytest_cache",
    ".mypy_cache",
    "dist",
    "build",
}

# Exact filenames (lowercase) that are machine-local or credentials
EXCLUDED_FILE_NAMES = {
    ".env",
    "auth.json",
    "installation_id",
    "sync-config.json",
    ".ds_store",
    "thumbs.db",
    "agyhub_summaries_proto.pb",
    "antigravity_state.pbtxt",
}

# File extensions (lowercase) excluded by default (compiled binaries, WAL locks, logs)
EXCLUDED_EXTENSIONS = {
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".node",
    ".pyd",
    ".pyc",
    ".pyo",
    ".db-wal",
    ".db-shm",
    ".log",
    ".lock",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

# Safe .env template exceptions
ALLOWED_ENV_TEMPLATES = {
    ".env.example",
    ".env.sample",
    ".env.template",
}

SECRET_FILENAME_SUBSTRINGS = (
    "secret",
    "token",
    "credential",
    "apikey",
    "api_key",
    "private_key",
)


def is_excluded(logical_path: str, user_ignore_patterns: Iterable[str] = ()) -> tuple[bool, str]:
    """Return (True, reason) if a normalized POSIX logical path should be excluded from sync."""
    norm = logical_path.replace("\\", "/").lstrip("/")
    if not norm:
        return True, "empty_path"

    parts = [p for p in norm.split("/") if p]
    lower_parts = [p.lower() for p in parts]
    filename_lower = lower_parts[-1]

    # Never sync agy-sync's own runtime data, temp files, or conflict backups
    if ".sync-conflict-" in filename_lower:
        return True, "conflict_backup"
    if ".agy-sync.tmp" in filename_lower:
        return True, "temp_file"
    if norm in ("antigravity/cache", "gemini/cache", "mempalace/cache") or norm.startswith(
        ("antigravity/cache/", "gemini/cache/", "mempalace/cache/")
    ):
        return True, "excluded_dir:cache"
    if norm.startswith("antigravity/plugin_data/agy-sync/"):
        return True, "self_plugin_data"

    for seg in lower_parts[:-1]:
        if seg in EXCLUDED_DIR_NAMES:
            return True, f"excluded_dir:{seg}"
    if lower_parts[-1] in EXCLUDED_DIR_NAMES:
        return True, f"excluded_dir:{lower_parts[-1]}"

    if filename_lower in EXCLUDED_FILE_NAMES:
        return True, f"excluded_file:{filename_lower}"

    if filename_lower.startswith(".env.") and filename_lower not in ALLOWED_ENV_TEMPLATES:
        return True, "env_secret"
    if filename_lower.endswith(".local.json"):
        return True, "local_json_secret"
    if filename_lower.startswith("id_rsa") or filename_lower.startswith("id_ed25519"):
        return True, "ssh_key"

    for ext in EXCLUDED_EXTENSIONS:
        if filename_lower.endswith(ext):
            return True, f"excluded_ext:{ext}"

    # Exclude token/secret files while allowing code/docs like token_usage.py or docs/lark-wiki-token-routing.md
    if filename_lower.endswith((".json", ".yaml", ".yml", ".toml", ".ini", ".txt", ".conf")):
        for sub in SECRET_FILENAME_SUBSTRINGS:
            if sub in filename_lower:
                return True, f"secret_name:{sub}"

    for pat in user_ignore_patterns or ():
        clean_pat = str(pat).replace("\\", "/").lstrip("/")
        if not clean_pat:
            continue
        if fnmatch.fnmatch(norm, clean_pat) or fnmatch.fnmatch(filename_lower, clean_pat.lower()):
            return True, f"user_ignore:{clean_pat}"
        if clean_pat.endswith("/**"):
            prefix = clean_pat[:-3].rstrip("/")
            if norm == prefix or norm.startswith(prefix + "/"):
                return True, f"user_ignore:{clean_pat}"

    return False, ""
