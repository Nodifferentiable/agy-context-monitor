"""Single-instance launcher for the Context Monitor top-bar overlay."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
else:
    ctypes = None  # type: ignore[assignment]
    wintypes = None  # type: ignore[assignment]

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import metrics  # noqa: E402


_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0 or sys.platform != "win32" or ctypes is None or wintypes is None:
        return False
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetExitCodeProcess.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = wintypes.DWORD(0)
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == _STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    except Exception:
        return False


def _resolve_pythonw_exe() -> Path | None:
    """Resolve pythonw.exe (or python.exe fallback) dynamically without hardcoded paths."""
    if sys.platform != "win32":
        return None

    env_cfg = metrics.safe_read_json(_HERE / "python_env.json", {})
    if isinstance(env_cfg, dict):
        raw_pw = env_cfg.get("pythonw")
        if isinstance(raw_pw, str) and raw_pw.strip():
            p = Path(raw_pw.strip())
            if p.exists():
                return p
        raw_py = env_cfg.get("python")
        if isinstance(raw_py, str) and raw_py.strip():
            p = Path(raw_py.strip())
            pw = p.with_name("pythonw.exe")
            if pw.exists():
                return pw
            if p.exists():
                return p

    try:
        cur_py = Path(sys.executable).resolve()
        cur_pw = cur_py.with_name("pythonw.exe")
        if cur_pw.exists():
            return cur_pw
        if cur_py.exists():
            return cur_py
    except Exception:
        pass

    for cmd in ("pythonw", "python"):
        found = shutil.which(cmd)
        if found and "WindowsApps" not in found:
            return Path(found)

    return None


def ensure_overlay_running(data_dir: Path | None = None) -> dict[str, Any]:
    """Launch topbar_overlay.pyw if on Windows, enabled, and no healthy instance is running."""
    if sys.platform != "win32":
        return {"launched": False, "reason": "windows_only"}

    resolved = data_dir if data_dir is not None else metrics.resolve_data_dir()
    settings = metrics.load_settings(resolved)
    if not settings.get("topbarOverlayEnabled", True):
        return {"launched": False, "reason": "disabled"}

    status = metrics.safe_read_json(resolved / "overlay_status.json", {})
    if isinstance(status, dict) and status.get("running") is True:
        hb = float(status.get("heartbeatTs") or 0.0)
        pid = int(status.get("pid") or 0)
        hwnd_cnt = int(status.get("totalVisibleHwnds") or 0)
        if (time.time() - hb) < 7.0 and pid > 0 and _is_pid_alive(pid) and hwnd_cnt > 0:
            return {"launched": False, "reason": "already_running", "pid": pid}

    script_path = _HERE / "topbar_overlay.pyw"
    if not script_path.exists():
        return {"launched": False, "reason": "script_missing"}

    exe = _resolve_pythonw_exe()
    if exe is None:
        return {"launched": False, "reason": "python_not_found"}

    try:
        proc = subprocess.Popen(
            [str(exe), "-X", "utf8", str(script_path), f"--data-dir={resolved}"],
            cwd=str(_HERE),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP,
        )
        return {"launched": True, "pid": proc.pid}
    except Exception as exc:
        return {"launched": False, "reason": f"error: {exc}"}
