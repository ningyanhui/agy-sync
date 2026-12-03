"""Cross-OS path resolution, file URI translation, and portable path tokenization."""

from __future__ import annotations

import os
import platform
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def current_os_name() -> str:
    sys_name = platform.system().lower()
    if sys_name.startswith("win"):
        return "windows"
    if sys_name == "darwin":
        return "darwin"
    return "linux"


@dataclass
class SyncPaths:
    home_dir: Path
    plugin_data_dir: Path

    @classmethod
    def discover(
        cls,
        home_dir: str | Path | None = None,
        plugin_data_dir: str | Path | None = None,
    ) -> "SyncPaths":
        resolved_home = Path(home_dir).expanduser().resolve() if home_dir else Path.home().resolve()
        if plugin_data_dir:
            resolved_data = Path(plugin_data_dir).expanduser().resolve()
        else:
            env_data = os.environ.get("PLUGIN_DATA", "").strip()
            if env_data and home_dir is None:
                resolved_data = Path(env_data).expanduser().resolve()
            else:
                resolved_data = resolved_home / ".gemini" / "antigravity" / "plugin_data" / "agy-sync"
        return cls(home_dir=resolved_home, plugin_data_dir=resolved_data)

    @property
    def gemini_dir(self) -> Path:
        return self.home_dir / ".gemini"

    @property
    def config_dir(self) -> Path:
        return self.gemini_dir / "config"

    @property
    def antigravity_dir(self) -> Path:
        return self.gemini_dir / "antigravity"

    @property
    def agents_dir(self) -> Path:
        return self.home_dir / ".agents"

    @property
    def mempalace_dir(self) -> Path:
        return self.home_dir / ".mempalace"

    @property
    def config_json_path(self) -> Path:
        return self.config_dir / "config.json"

    @property
    def settings_json_path(self) -> Path:
        return self.gemini_dir / "settings.json"

    @property
    def conversation_summaries_db(self) -> Path:
        return self.antigravity_dir / "conversation_summaries.db"

    @property
    def conversations_dir(self) -> Path:
        return self.antigravity_dir / "conversations"

    @property
    def brain_dir(self) -> Path:
        return self.antigravity_dir / "brain"

    @property
    def annotations_dir(self) -> Path:
        return self.antigravity_dir / "annotations"

    @property
    def chapter_titles_dir(self) -> Path:
        return self.antigravity_dir / "chapter_titles"

    @property
    def projects_dir(self) -> Path:
        return self.config_dir / "projects"

    @property
    def sync_config_path(self) -> Path:
        return self.plugin_data_dir / "sync-config.json"

    @property
    def snapshots_dir(self) -> Path:
        return self.plugin_data_dir / "snapshots"

    @property
    def staging_push_dir(self) -> Path:
        return self.plugin_data_dir / "staging" / "push"

    @property
    def staging_pull_dir(self) -> Path:
        return self.plugin_data_dir / "staging" / "pull"


def resolve_remote_cache_dir(paths: SyncPaths, sync_config: dict[str, Any]) -> Path:
    """Return the active local directory containing remote sync artifacts for the configured transport."""
    transport = str(sync_config.get("transport") or "gdrive-cli")
    root_name = str(sync_config.get("driveRootName") or "AntigravitySync")
    if transport == "drive-folder" and sync_config.get("driveFolderPath"):
        return Path(str(sync_config["driveFolderPath"])).expanduser() / root_name
    if transport == "git-repo":
        git_root = paths.plugin_data_dir / "git-sync-repo" / root_name
        if git_root.exists():
            return git_root
    return paths.staging_pull_dir


def path_to_file_uri(local_path: str | Path, os_name: str | None = None) -> str:
    """Convert a local filesystem path to a file:// URI matching Antigravity conventions."""
    os_type = (os_name or current_os_name()).lower()
    raw = str(local_path).replace("\\", "/")
    # Windows drive path e.g. D:/foo/bar -> file:///d%3A/foo/bar
    win_match = re.match(r"^([A-Za-z]):/(.*)$", raw)
    if win_match or os_type == "windows":
        if win_match:
            drive = win_match.group(1).lower()
            rest = win_match.group(2)
            encoded_rest = urllib.parse.quote(rest, safe="/-_.~")
            return f"file:///{drive}%3A/{encoded_rest}".rstrip("/") if rest else f"file:///{drive}%3A/"
    if not raw.startswith("/"):
        raw = "/" + raw
    encoded = urllib.parse.quote(raw, safe="/-_.~")
    return f"file://{encoded}"


def file_uri_to_path(uri: str) -> str:
    """Convert a file:// URI (including percent-encoded Windows drive colons) to a normalized path string."""
    if not uri:
        return ""
    text = uri.strip()
    if text.startswith("file://"):
        parsed = urllib.parse.urlparse(text)
        decoded = urllib.parse.unquote(parsed.path or "")
        # On Windows URI: /d:/foo/bar -> d:/foo/bar
        if re.match(r"^/[A-Za-z]:/", decoded):
            decoded = decoded[1:]
        return decoded.rstrip("/") if len(decoded) > 3 else decoded
    return text.replace("\\", "/").rstrip("/")


def normalize_compare_path(path_str: str) -> str:
    """Normalize a path string for cross-format comparison on the current machine."""
    p = file_uri_to_path(path_str).replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", p):
        p = p[0].lower() + p[1:]
    return p.rstrip("/")


def tokenize_path_str(
    text: str,
    home_dir: Path | str,
    node_path: str | None = None,
    python_path: str | None = None,
) -> str:
    """Replace machine-specific home, node, and python paths with portable tokens."""
    if not text:
        return text
    out = text
    home_str = str(home_dir)
    home_posix = home_str.replace("\\", "/").rstrip("/")
    home_win = home_str.replace("/", "\\").rstrip("\\")

    replacements: list[tuple[str, str]] = []
    if node_path:
        replacements.append((node_path, "${NODE}"))
        replacements.append((node_path.replace("\\", "/"), "${NODE}"))
    if python_path:
        replacements.append((python_path, "${PYTHON}"))
        replacements.append((python_path.replace("\\", "/"), "${PYTHON}"))

    # Common Windows/macOS absolute runtime paths
    replacements.extend([
        (r"C:\Program Files\nodejs\node.exe", "${NODE}"),
        ("C:/Program Files/nodejs/node.exe", "${NODE}"),
        ("/opt/homebrew/bin/node", "${NODE}"),
        ("/usr/local/bin/node", "${NODE}"),
        (home_win, "${HOME}"),
        (home_posix, "${HOME}"),
    ])
    for src, tok in replacements:
        if src and src in out:
            out = out.replace(src, tok)
    return out


def materialize_path_str(
    text: str,
    os_name: str | None = None,
    home_dir: Path | str | None = None,
    node_path: str | None = None,
    python_path: str | None = None,
) -> str:
    """Convert portable tokens or foreign OS paths into usable paths on the target OS."""
    if not text:
        return text
    target_os = (os_name or current_os_name()).lower()
    home_val = str(home_dir or Path.home())
    node_val = node_path or "node"
    py_val = python_path or ("python" if target_os == "windows" else "python3")

    out = text
    # Translate foreign home prefixes like D:\Users\foo, /Users/foo, or /home/foo
    out = re.sub(r"[A-Za-z]:[/\\]Users[/\\][^/\\\"'\s]+", "${HOME}", out)
    out = re.sub(r"/Users/[^/\"'\s]+", "${HOME}", out)
    if target_os in ("windows", "darwin", "macos"):
        out = re.sub(r"/home/[^/\"'\s]+", "${HOME}", out)

    # Translate foreign node/python binaries
    out = re.sub(r"[A-Za-z]:[/\\]Program Files[/\\]nodejs[/\\]node\.exe", "${NODE}", out, flags=re.IGNORECASE)
    out = re.sub(r"/(?:opt/homebrew|usr/local|usr)/bin/node\b", "${NODE}", out)
    out = re.sub(r"[A-Za-z]:[/\\][^\"'\s]*python(?:\.exe)?\b", "${PYTHON}", out, flags=re.IGNORECASE)

    out = out.replace("${NODE}", node_val)
    out = out.replace("${PYTHON}", py_val)
    out = out.replace("${HOME}", home_val)

    if target_os != "windows":
        # Convert Windows-style .exe / .cmd / backslashes inside relative or HOME-expanded paths
        out = out.replace("\\", "/")
        out = re.sub(r"\.exe(?=$|[\s\"'])", "", out, flags=re.IGNORECASE)
    return out


def is_safe_tar_member(member: Any) -> bool:
    """Reject non-regular files, absolute paths, drive letters, and path traversal ('..')."""
    if not member.isfile():
        return False
    name = str(member.name or "").replace("\\", "/")
    if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return False
    parts = [p for p in name.split("/") if p]
    if not parts or ".." in parts:
        return False
    return True


def safe_join(root: Path, rel: str) -> Path | None:
    """Safely join a relative archive path onto root, returning None on traversal or absolute paths."""
    raw = str(rel or "").replace("\\", "/")
    if not raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    parts = [p for p in raw.split("/") if p]
    if not parts or ".." in parts:
        return None
    try:
        resolved_root = root.resolve()
        candidate = (resolved_root / Path(*parts)).resolve()
        if not candidate.is_relative_to(resolved_root):
            return None
        return candidate
    except Exception:
        return None
