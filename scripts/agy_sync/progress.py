"""Atomic sync progress persistence and single-flight lock helpers."""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config_store import utc_now_iso
from .paths import SyncPaths

PROGRESS_FILENAME = "sync-progress.json"
LOCK_FILENAME = "sync-worker.lock"
STALE_LOCK_SECONDS = 300
_HELD_LOCKS: set[str] = set()


def _read_json_if_exists(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def progress_file_path(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / PROGRESS_FILENAME


def lock_file_path(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / LOCK_FILENAME


def _try_acquire_fd_lock(fd: int) -> bool:
    if sys.platform == "win32":
        import msvcrt

        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    else:
        import fcntl

        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def _release_fd_lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        import fcntl

        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass


@contextmanager
def sync_process_lock(paths: SyncPaths) -> Iterator[bool]:
    """Re-entrant OS-level exclusive lock preventing concurrent sync_worker collisions."""
    lock_path = lock_file_path(paths)
    key = str(lock_path.resolve())
    if key in _HELD_LOCKS:
        yield True
        return

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    if sys.platform == "win32" and os.fstat(fd).st_size == 0:
        os.write(fd, b"0")

    acquired = _try_acquire_fd_lock(fd)
    if not acquired:
        os.close(fd)
        yield False
        return

    _HELD_LOCKS.add(key)
    try:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, str(os.getpid()).encode("ascii"))
        except OSError:
            pass
        yield True
    finally:
        _HELD_LOCKS.discard(key)
        _release_fd_lock(fd)
        try:
            os.close(fd)
        except OSError:
            pass


def is_sync_locked(paths: SyncPaths) -> bool:
    """Return True if another OS process currently holds the sync lock."""
    lock_path = lock_file_path(paths)
    key = str(lock_path.resolve())
    if key in _HELD_LOCKS:
        return True
    if not lock_path.exists():
        return False
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if sys.platform == "win32" and os.fstat(fd).st_size == 0:
            os.write(fd, b"0")
        if _try_acquire_fd_lock(fd):
            _release_fd_lock(fd)
            return False
        return True
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def _default_progress() -> dict[str, Any]:
    return {
        "running": False,
        "transport": "",
        "stage": "idle",
        "percent": 0,
        "detail": "",
        "startedAt": "",
        "updatedAt": "",
        "finishedAt": "",
        "summary": None,
        "error": None,
        "pid": None,
    }


def _parse_iso_ts(value: str) -> float | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _pid_is_alive(pid: int | None) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        # Never call os.kill(pid, 0) on Windows: signal 0 is CTRL_C_EVENT and can terminate
        # the worker or console sibling processes. Query process status via Win32 API instead.
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ERROR_ACCESS_DENIED = 5
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED
        try:
            exit_code = ctypes.c_ulong(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_progress(paths: SyncPaths, stale_seconds: int = STALE_LOCK_SECONDS) -> dict[str, Any]:
    """Read current sync progress, auto-clearing stale running locks."""
    path = progress_file_path(paths)
    raw = _read_json_if_exists(path, None)
    if not isinstance(raw, dict):
        return _default_progress()

    state = _default_progress()
    state.update(raw)
    if state.get("running"):
        updated_ts = _parse_iso_ts(str(state.get("updatedAt") or state.get("startedAt") or ""))
        now_ts = time.time()
        is_stale = updated_ts is not None and (now_ts - updated_ts) > stale_seconds
        pid = state.get("pid")
        has_pid = isinstance(pid, int) and pid > 0
        pid_dead = has_pid and not _pid_is_alive(pid)
        should_expire = pid_dead if has_pid else is_stale
        if should_expire:
            state["running"] = False
            state["stage"] = "error"
            if not state.get("error"):
                state["error"] = (
                    "Background sync worker exited unexpectedly." if pid_dead else "Sync lock expired after inactivity."
                )
            state["finishedAt"] = utc_now_iso()
            state["updatedAt"] = state["finishedAt"]
            _atomic_write_json(path, state)
    return state


def update_progress(
    paths: SyncPaths,
    *,
    running: bool | None = None,
    transport: str | None = None,
    stage: str | None = None,
    percent: int | None = None,
    detail: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    summary: Any = ...,
    error: str | None = ...,
    pid: int | None = ...,
) -> dict[str, Any]:
    """Atomically update sync-progress.json and return the updated state."""
    path = progress_file_path(paths)
    current = _read_json_if_exists(path, None)
    state = _default_progress()
    if isinstance(current, dict):
        state.update(current)

    now = utc_now_iso()
    if running is not None:
        state["running"] = bool(running)
    if transport is not None:
        state["transport"] = transport
    if stage is not None:
        state["stage"] = stage
    if percent is not None:
        state["percent"] = max(0, min(100, int(percent)))
    if detail is not None:
        state["detail"] = detail
    if started_at is not None:
        state["startedAt"] = started_at
    elif state.get("running") and not state.get("startedAt"):
        state["startedAt"] = now
    if finished_at is not None:
        state["finishedAt"] = finished_at
    if summary is not ...:
        state["summary"] = summary
    if error is not ...:
        state["error"] = error
    if pid is not ...:
        state["pid"] = pid
    state["updatedAt"] = now
    _atomic_write_json(path, state)
    return state


def clear_progress(paths: SyncPaths) -> dict[str, Any]:
    """Reset progress state to idle."""
    state = _default_progress()
    _atomic_write_json(progress_file_path(paths), state)
    return state
