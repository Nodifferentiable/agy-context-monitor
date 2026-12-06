"""Cross-platform local installer and diagnostics for Context Monitor.

Supports installing/updating to `~/.gemini/config/plugins/context-monitor/`
(or `--target-dir`), `--project <dir>` validation, `--uninstall`, and `--doctor`,
plus triggering Antigravity Language Server hot reload when running.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import py_compile
import shlex
import shutil
import sys
from typing import Any
import urllib.error
import urllib.request


_IGNORE_DIR_NAMES = {
    ".git",
    ".github",
    "node_modules",
    "test",
    "vendor",
    "__pycache__",
    ".pytest_cache",
}
_IGNORE_FILE_NAMES = {
    "python_env.json",
    "settings.json",
    "timings.jsonl",
    "active_session.json",
    "active_invocations.json",
    "overlay_status.json",
    "history_cache.json",
    ".DS_Store",
    "Thumbs.db",
}
_IGNORE_SUFFIXES = {".pyc", ".pyo", ".tmp", ".log"}


def _is_windows_apps_stub(exe_path: Path) -> bool:
    return "windowsapps" in str(exe_path).lower()


def _copy_runtime_tree(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.is_dir():
            if item.name in _IGNORE_DIR_NAMES:
                continue
            _copy_runtime_tree(item, dst / item.name)
            continue
        if item.name in _IGNORE_FILE_NAMES or item.suffix.lower() in _IGNORE_SUFFIXES:
            continue
        shutil.copy2(item, dst / item.name)


def _resolve_target_dir(src_dir: Path, target_arg: str | None) -> Path:
    if target_arg:
        return Path(target_arg).expanduser().resolve()
    plugins_root = (Path.home() / ".gemini" / "config" / "plugins").resolve()
    if src_dir.parent.resolve() == plugins_root:
        return src_dir.resolve()
    return (plugins_root / "context-monitor").resolve()


def _resolve_data_dir_readonly() -> Path:
    for raw in (
        os.environ.get("PLUGIN_DATA"),
        os.environ.get("ANTIGRAVITY_PLUGIN_DATA"),
    ):
        if raw and "${" not in raw:
            return Path(raw.strip()).expanduser()
    return Path.home() / ".gemini" / "antigravity" / "plugin_data" / "context-monitor"


def _resolve_python_executables() -> tuple[Path, Path]:
    py_exe = Path(sys.executable).resolve()
    if sys.platform == "win32":
        cand_pw = py_exe.with_name("pythonw.exe")
        pyw_exe = cand_pw if cand_pw.exists() else py_exe
    else:
        pyw_exe = py_exe
    return py_exe, pyw_exe


def _check_tkinter() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def _trigger_ls_hot_reload() -> dict[str, Any]:
    csrf = (os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "").strip()
    if not csrf:
        return {"attempted": False, "reason": "ls_env_not_set"}

    raw_addr = (os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "127.0.0.1:5387").strip()
    base_url = raw_addr if raw_addr.startswith(("http://", "https://")) else f"http://{raw_addr}"
    base_url = base_url.rstrip("/")

    headers = {
        "Content-Type": "application/json",
        "x-codeium-csrf-token": csrf,
    }

    def _post(method: str, body: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{base_url}/exa.language_server_pb.LanguageServerService/{method}",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    try:
        plugins_resp = _post("GetAllPlugins", {})
        _post("RefreshMcpServers", {"serverName": "context-monitor_monitor"})
        states_resp = _post("GetMcpServerStates", {})
        found = any(
            isinstance(p, dict) and p.get("name") == "context-monitor"
            for p in (plugins_resp.get("plugins") or [])
        )
        mcp_status = None
        for st in states_resp.get("states") or []:
            if isinstance(st, dict) and (st.get("spec") or {}).get("serverName") == "context-monitor_monitor":
                mcp_status = st.get("status")
                break
        return {
            "attempted": True,
            "ok": True,
            "pluginDiscovered": found,
            "mcpStatus": mcp_status,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"attempted": True, "ok": False, "reason": f"ls_unreachable: {exc}"}


def _build_hook_command(py_exe: Path, runner_path: Path) -> str:
    if sys.platform == "win32":
        return f'"{py_exe}" -X utf8 -u "{runner_path}"'
    return f"{shlex.quote(str(py_exe))} -X utf8 -u {shlex.quote(str(runner_path))}"


def _run_install(
    src_dir: Path,
    target_dir: Path,
    project_dir: Path | None,
) -> dict[str, Any]:
    py_exe, pyw_exe = _resolve_python_executables()
    if _is_windows_apps_stub(py_exe):
        return {
            "ok": False,
            "error": f"Refusing WindowsApps Python stub: {py_exe}",
        }

    if src_dir != target_dir:
        _copy_runtime_tree(src_dir, target_dir)

    has_tkinter = _check_tkinter()
    runner_path = (target_dir / "hooks_runner.py").resolve()

    mcp_cfg = {
        "mcpServers": {
            "monitor": {
                "command": str(py_exe),
                "args": [
                    "-X",
                    "utf8",
                    "-u",
                    "${PLUGIN_ROOT}/server.py",
                    "--data-dir=${PLUGIN_DATA}",
                ],
            }
        }
    }
    (target_dir / "mcp_config.json").write_text(
        json.dumps(mcp_cfg, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    hook_cmd = _build_hook_command(py_exe, runner_path)
    hooks_cfg = {
        "context-monitor-timer": {
            "enabled": True,
            "PreInvocation": [{"type": "command", "command": hook_cmd, "timeout": 5}],
            "PostInvocation": [{"type": "command", "command": hook_cmd, "timeout": 5}],
            "Stop": [{"type": "command", "command": hook_cmd, "timeout": 5}],
        }
    }
    (target_dir / "hooks.json").write_text(
        json.dumps(hooks_cfg, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    (target_dir / "python_env.json").write_text(
        json.dumps(
            {"python": str(py_exe), "pythonw": str(pyw_exe), "platform": sys.platform},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if sys.platform == "win32":
        vbs_lines = [
            'Set fso = CreateObject("Scripting.FileSystemObject")',
            'dir = fso.GetParentFolderName(WScript.ScriptFullName)',
            'Set WshShell = CreateObject("WScript.Shell")',
            f'WshShell.Run """{pyw_exe}"" -X utf8 """ & dir & "\\topbar_overlay.pyw""", 0, False',
        ]
        (target_dir / "start_topbar.vbs").write_text("\r\n".join(vbs_lines) + "\r\n", encoding="utf-8")

    for fname in (
        "metrics.py",
        "hooks_runner.py",
        "overlay_launcher.py",
        "server.py",
        "setup_local.py",
        "topbar_overlay.pyw",
    ):
        fpath = target_dir / fname
        if fpath.exists():
            py_compile.compile(str(fpath), doraise=True)

    data_dir = _resolve_data_dir_readonly()
    settings_path = data_dir / "settings.json"
    preserved_settings = settings_path.exists()
    ls_reload = _trigger_ls_hot_reload()

    result: dict[str, Any] = {
        "ok": True,
        "action": "install",
        "targetDir": str(target_dir),
        "hooksRunner": str(runner_path),
        "python": str(py_exe),
        "pythonw": str(pyw_exe),
        "pythonVersion": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": sys.platform,
        "hasTkinter": has_tkinter,
        "dataDir": str(data_dir),
        "preservedUserSettings": preserved_settings,
        "lsHotReload": ls_reload,
    }
    if project_dir is not None:
        result["projectDir"] = str(project_dir)
    return result


def _run_uninstall(src_dir: Path, target_dir: Path) -> dict[str, Any]:
    if not target_dir.exists():
        return {
            "ok": True,
            "action": "uninstall",
            "removed": False,
            "reason": "not_installed",
            "targetDir": str(target_dir),
        }

    if target_dir == src_dir:
        removed_files: list[str] = []
        for fname in ("python_env.json",):
            fp = target_dir / fname
            if fp.exists():
                fp.unlink()
                removed_files.append(fname)
        return {
            "ok": True,
            "action": "uninstall",
            "removed": bool(removed_files),
            "inPlace": True,
            "removedFiles": removed_files,
            "targetDir": str(target_dir),
            "note": "In-place source checkout preserved; generated python_env.json cleaned.",
        }

    shutil.rmtree(target_dir)
    ls_reload = _trigger_ls_hot_reload()
    return {
        "ok": True,
        "action": "uninstall",
        "removed": True,
        "targetDir": str(target_dir),
        "dataDirPreserved": str(_resolve_data_dir_readonly()),
        "lsHotReload": ls_reload,
    }


def _read_json_safe(path: Path) -> tuple[Any, str | None]:
    if not path.exists():
        return None, f"missing: {path.name}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, f"invalid JSON in {path.name}: {exc}"


def _run_doctor(
    src_dir: Path,
    target_dir: Path,
    explicit_target: bool,
) -> dict[str, Any]:
    py_exe, pyw_exe = _resolve_python_executables()
    is_stub = _is_windows_apps_stub(py_exe)
    has_tkinter = _check_tkinter()
    py_ok = sys.version_info >= (3, 10) and not is_stub

    installed = target_dir.exists()
    if explicit_target and not installed:
        return {
            "ok": False,
            "action": "doctor",
            "installed": False,
            "targetDir": str(target_dir),
            "error": f"Explicit target directory does not exist: {target_dir}",
        }

    inspect_dir = target_dir if installed else src_dir
    issues: list[str] = []
    if not py_ok:
        issues.append(f"Invalid Python runtime: {py_exe} ({sys.version})")

    manifest, manifest_err = _read_json_safe(inspect_dir / "plugin.json")
    manifest_ok = manifest_err is None and isinstance(manifest, dict) and manifest.get("name") == "context-monitor"
    if not manifest_ok:
        issues.append(manifest_err or "plugin.json name must be 'context-monitor'")

    dashboard_path = inspect_dir / "dashboard.html"
    dashboard_ok = dashboard_path.exists() and dashboard_path.stat().st_size > 1024
    if not dashboard_ok:
        issues.append("dashboard.html missing or empty")

    mcp_cfg, mcp_err = _read_json_safe(inspect_dir / "mcp_config.json")
    mcp_srv = (mcp_cfg or {}).get("mcpServers", {}).get("monitor") if isinstance(mcp_cfg, dict) else None
    mcp_ok = (
        mcp_err is None
        and isinstance(mcp_srv, dict)
        and isinstance(mcp_srv.get("command"), str)
        and bool(mcp_srv.get("command"))
        and (inspect_dir / "server.py").exists()
    )
    if not mcp_ok:
        issues.append(mcp_err or "mcp_config.json missing monitor server or server.py missing")

    hooks_cfg, hooks_err = _read_json_safe(inspect_dir / "hooks.json")
    timer = (hooks_cfg or {}).get("context-monitor-timer") if isinstance(hooks_cfg, dict) else None
    hooks_ok = (
        hooks_err is None
        and isinstance(timer, dict)
        and all(k in timer for k in ("PreInvocation", "PostInvocation", "Stop"))
        and (inspect_dir / "hooks_runner.py").exists()
    )
    if installed and hooks_ok:
        pre_cmd = str((timer.get("PreInvocation") or [{}])[0].get("command") or "")
        if "hooks_runner.py" not in pre_cmd:
            hooks_ok = False
            issues.append("hooks.json command does not reference hooks_runner.py")
    elif not hooks_ok:
        issues.append(hooks_err or "hooks.json missing required lifecycle hooks")

    data_dir = _resolve_data_dir_readonly()
    settings_exists = (data_dir / "settings.json").exists()
    overlay_status, _ = _read_json_safe(data_dir / "overlay_status.json")

    return {
        "ok": py_ok and manifest_ok and dashboard_ok and mcp_ok and hooks_ok,
        "action": "doctor",
        "installed": installed,
        "inspectedDir": str(inspect_dir),
        "targetDir": str(target_dir),
        "platform": sys.platform,
        "python": {
            "executable": str(py_exe),
            "pythonw": str(pyw_exe),
            "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "isWindowsAppsStub": is_stub,
            "hasTkinter": has_tkinter,
            "topbarSupported": sys.platform == "win32" and has_tkinter,
        },
        "checks": {
            "pluginManifest": manifest_ok,
            "dashboardHtml": dashboard_ok,
            "mcpConfig": mcp_ok,
            "hooksJson": hooks_ok,
        },
        "dataDir": str(data_dir),
        "settingsPresent": settings_exists,
        "overlayStatus": overlay_status if isinstance(overlay_status, dict) else None,
        "issues": issues,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    if sys.version_info < (3, 10):
        print(json.dumps({"ok": False, "error": f"Python >= 3.10 required, got {sys.version}"}))
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Install, diagnose, or uninstall Context Monitor plugin.")
    parser.add_argument(
        "action",
        nargs="?",
        choices=("install", "update", "uninstall", "doctor"),
        default=None,
        help="Optional action (defaults to install).",
    )
    parser.add_argument("--target-dir", dest="target_dir", default=None)
    parser.add_argument("--project", dest="project_dir", default=None)
    parser.add_argument("--uninstall", action="store_true", help="Uninstall plugin from target directory.")
    parser.add_argument("--doctor", action="store_true", help="Run installation & runtime diagnostics.")
    args = parser.parse_args()

    src_dir = Path(__file__).resolve().parent
    target_dir = _resolve_target_dir(src_dir, args.target_dir)

    project_dir: Path | None = None
    if args.project_dir:
        project_dir = Path(args.project_dir).expanduser().resolve()
        if not project_dir.is_dir():
            print(json.dumps({"ok": False, "error": f"Project directory not found: {project_dir}"}, ensure_ascii=False))
            sys.exit(1)

    if args.doctor or args.action == "doctor":
        res = _run_doctor(src_dir, target_dir, explicit_target=bool(args.target_dir))
    elif args.uninstall or args.action == "uninstall":
        res = _run_uninstall(src_dir, target_dir)
    else:
        res = _run_install(src_dir, target_dir, project_dir)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
