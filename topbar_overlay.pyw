"""Borderless, DPI-aware Windows top-bar capsule overlay for Context Monitor.

Docks onto the empty titlebar strip to the right of `Antigravity Workspace View Window`
without touching any core Antigravity files, uses Win32 chroma-key corner transparency
to prevent background flicker, and provides an interactive style/color customizer.
"""

from __future__ import annotations

import argparse
import atexit
import os
from pathlib import Path
import sys
import time
from typing import Any

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    import tkinter as tk
    from tkinter import colorchooser, font as tkfont
else:
    ctypes = None  # type: ignore[assignment]
    wintypes = None  # type: ignore[assignment]
    tk = None  # type: ignore[assignment]
    colorchooser = None  # type: ignore[assignment]
    tkfont = None  # type: ignore[assignment]


# DPI awareness must be enabled before creating any Tk windows.
def _enable_dpi_awareness() -> None:
    if sys.platform != "win32" or ctypes is None or wintypes is None:
        return
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [wintypes.HANDLE]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        shcore = ctypes.windll.shcore
        shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


_enable_dpi_awareness()

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import metrics  # noqa: E402


# Win32 constants
_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000
_HWND_TOPMOST = ctypes.c_void_p(-1) if sys.platform == "win32" and ctypes is not None else None
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_SW_HIDE = 0
_GA_ROOT = 2
_GW_HWNDNEXT = 2
_DWMWA_EXTENDED_FRAME_BOUNDS = 9
_DWMWA_CLOAKED = 14
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ALREADY_EXISTS = 183

_CHROMA_HEX = "#010203"
_CHROMA_COLORREF = 0x00030201  # COLORREF 0x00BBGGRR for RGB(1, 2, 3)
_LWA_COLORKEY = 0x00000001
_LWA_ALPHA = 0x00000002

_MUTEX_HANDLE: Any = None


STYLE_PRESETS: list[tuple[str, str, dict[str, Any]]] = [
    (
        "light_slate",
        "清透浅灰",
        {
            "bgColor": "#f1f5f9",
            "borderColor": "#cbd5e1",
            "showBorder": True,
            "textColor": "#0f172a",
            "mutedColor": "#64748b",
            "dotNormalColor": "#10b981",
            "dotWarnColor": "#f59e0b",
            "dotDangerColor": "#f43f5e",
        },
    ),
    (
        "pure_white",
        "纯白极简",
        {
            "bgColor": "#ffffff",
            "borderColor": "#e2e8f0",
            "showBorder": True,
            "textColor": "#1e293b",
            "mutedColor": "#64748b",
            "dotNormalColor": "#10b981",
            "dotWarnColor": "#f59e0b",
            "dotDangerColor": "#ef4444",
        },
    ),
    (
        "sky_tint",
        "清爽淡蓝",
        {
            "bgColor": "#eff6ff",
            "borderColor": "#bfdbfe",
            "showBorder": True,
            "textColor": "#1e3a8a",
            "mutedColor": "#3b82f6",
            "dotNormalColor": "#0284c7",
            "dotWarnColor": "#d97706",
            "dotDangerColor": "#e11d48",
        },
    ),
    (
        "mint_green",
        "薄荷淡绿",
        {
            "bgColor": "#ecfdf5",
            "borderColor": "#a7f3d0",
            "showBorder": True,
            "textColor": "#064e3b",
            "mutedColor": "#059669",
            "dotNormalColor": "#10b981",
            "dotWarnColor": "#d97706",
            "dotDangerColor": "#e11d48",
        },
    ),
    (
        "warm_cream",
        "护眼暖白",
        {
            "bgColor": "#fefce8",
            "borderColor": "#fde68a",
            "showBorder": True,
            "textColor": "#422006",
            "mutedColor": "#854d0e",
            "dotNormalColor": "#16a34a",
            "dotWarnColor": "#ea580c",
            "dotDangerColor": "#dc2626",
        },
    ),
    (
        "dark_slate",
        "深邃暗黑",
        {
            "bgColor": "#1e293b",
            "borderColor": "#334155",
            "showBorder": True,
            "textColor": "#f8fafc",
            "mutedColor": "#94a3b8",
            "dotNormalColor": "#34d399",
            "dotWarnColor": "#fbbf24",
            "dotDangerColor": "#fb7185",
        },
    ),
]

COLOR_SWATCHES: dict[str, list[str]] = {
    "bgColor": ["#f1f5f9", "#ffffff", "#eff6ff", "#ecfdf5", "#1e293b"],
    "borderColor": ["#cbd5e1", "#e2e8f0", "#93c5fd", "#6ee7b7", "#475569"],
    "textColor": ["#0f172a", "#334155", "#1e3a8a", "#064e3b", "#f8fafc"],
    "mutedColor": ["#64748b", "#94a3b8", "#3b82f6", "#059669", "#cbd5e1"],
}


def _init_win32_types():
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    try:
        dwm = ctypes.windll.dwmapi
    except Exception:
        dwm = None

    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.GetLastError.argtypes = []
    k32.GetLastError.restype = wintypes.DWORD
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    k32.QueryFullProcessImageNameW.restype = wintypes.BOOL

    u32.IsWindowVisible.argtypes = [wintypes.HWND]
    u32.IsWindowVisible.restype = wintypes.BOOL
    u32.IsIconic.argtypes = [wintypes.HWND]
    u32.IsIconic.restype = wintypes.BOOL
    u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u32.GetWindowTextLengthW.restype = ctypes.c_int
    u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetWindowTextW.restype = ctypes.c_int
    u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetClassNameW.restype = ctypes.c_int
    u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.GetWindowRect.restype = wintypes.BOOL
    u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    u32.GetForegroundWindow.argtypes = []
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.GetTopWindow.argtypes = [wintypes.HWND]
    u32.GetTopWindow.restype = wintypes.HWND
    u32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.GetWindow.restype = wintypes.HWND
    u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.GetAncestor.restype = wintypes.HWND
    u32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    u32.SetWindowPos.restype = wintypes.BOOL
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.ShowWindow.restype = wintypes.BOOL
    u32.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        wintypes.BYTE,
        wintypes.DWORD,
    ]
    u32.SetLayeredWindowAttributes.restype = wintypes.BOOL

    if hasattr(u32, "GetDpiForWindow"):
        u32.GetDpiForWindow.argtypes = [wintypes.HWND]
        u32.GetDpiForWindow.restype = wintypes.UINT

    if hasattr(u32, "GetWindowLongPtrW"):
        u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    else:
        u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.GetWindowLongW.restype = ctypes.c_long
        u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u32.SetWindowLongW.restype = ctypes.c_long

    if dwm is not None:
        dwm.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long

    return u32, k32, dwm


if sys.platform == "win32" and ctypes is not None:
    user32, kernel32, dwmapi = _init_win32_types()
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
else:
    user32, kernel32, dwmapi = None, None, None
    _WNDENUMPROC = None


def _acquire_single_instance_mutex() -> bool:
    global _MUTEX_HANDLE
    _MUTEX_HANDLE = kernel32.CreateMutexW(None, False, "Local\\AntigravityContextMonitorTopbar_v1")
    if not _MUTEX_HANDLE:
        return True
    if kernel32.GetLastError() == _ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(_MUTEX_HANDLE)
        _MUTEX_HANDLE = None
        return False
    return True


def _get_exstyle(hwnd: int) -> int:
    if hasattr(user32, "GetWindowLongPtrW"):
        return int(user32.GetWindowLongPtrW(hwnd, _GWL_EXSTYLE))
    return int(user32.GetWindowLongW(hwnd, _GWL_EXSTYLE))


def _set_exstyle(hwnd: int, val: int) -> None:
    if hasattr(user32, "SetWindowLongPtrW"):
        user32.SetWindowLongPtrW(hwnd, _GWL_EXSTYLE, val)
    else:
        user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, val)


def _apply_overlay_styles(widget: tk.Misc, layered: bool = False) -> int:
    widget.update_idletasks()
    wid = int(widget.winfo_id())
    hwnd = int(user32.GetAncestor(wid, _GA_ROOT) or wid)
    ex = _get_exstyle(hwnd)
    desired = ex | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE
    if layered:
        desired |= _WS_EX_LAYERED
    if desired != ex:
        _set_exstyle(hwnd, desired)
    return hwnd


def _get_visible_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    if dwmapi is not None:
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd, _DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        if hr == 0 and rect.right > rect.left and rect.bottom > rect.top:
            return (rect.left, rect.top, rect.right, rect.bottom)
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (rect.left, rect.top, rect.right, rect.bottom)


def _is_cloaked(hwnd: int) -> bool:
    if dwmapi is None:
        return False
    cloaked = wintypes.DWORD(0)
    hr = dwmapi.DwmGetWindowAttribute(
        hwnd, _DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return hr == 0 and cloaked.value != 0


def _rects_intersect(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def _hex_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 240.0
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class TopbarOverlayApp:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.pid_exe_cache: dict[int, tuple[float, str]] = {}
        self.payload: dict[str, Any] = {}
        self.last_mtimes: dict[str, int] = {}
        self.last_metrics_reload = 0.0
        self.last_heartbeat = 0.0
        self.last_agy_seen_ts = time.time()
        self.last_applied_opacity: float | None = None

        self.cap_visible = False
        self.cap_rect = (0, 0, 0, 0)
        self.agy_hwnd: int | None = None
        self.agy_rect = (0, 0, 0, 0)
        self.agy_dpi = 96
        self.total_visible_hwnds = 0
        self.last_error = ""

        # Drag / click / modal dialog state
        self.dragging = False
        self.drag_moved = False
        self.drag_start_x_root = 0
        self.drag_start_cap_x = 0
        self.drag_bounds = (0, 0)
        self.live_offset_x: int | None = None
        self.color_dialog_open = False

        # Tk root capsule window with chroma-key corner transparency
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.configure(bg=_CHROMA_HEX, highlightthickness=0, bd=0)
        self.canvas = tk.Canvas(
            self.root,
            bg=_CHROMA_HEX,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack(fill="both", expand=True)
        self.root.withdraw()
        self.cap_hwnd = _apply_overlay_styles(self.root, layered=True)

        # Two-mode detail & style popover
        self.popover = tk.Toplevel(self.root)
        self.popover.overrideredirect(True)
        self.popover.configure(bg="#ffffff", highlightthickness=1, highlightbackground="#cbd5e1")
        self.popover.withdraw()
        self.pop_hwnd = _apply_overlay_styles(self.popover, layered=False)
        self.pop_visible = False
        self.popover_mode = "stats"  # "stats" | "style"
        self.pop_last_fg_hwnd = 0

        self.pop_frame = tk.Frame(self.popover, bg="#ffffff", padx=12, pady=10)
        self.pop_frame.pack(fill="both", expand=True)
        self.pop_widgets: dict[str, Any] = {}
        self.style_controls: dict[str, Any] = {}
        self._build_popover_widgets()

        # Context menu
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="🎨 自定义外观样式...", command=self._open_style_panel)
        self.menu.add_command(label="立即刷新数据", command=self._force_refresh)
        self.menu.add_command(label="重置默认位置", command=self._reset_position)
        self.menu.add_command(label="恢复默认样式", command=self._reset_style)
        self.menu.add_separator()
        self.menu.add_command(label="关闭顶部胶囊（可在右侧面板重开）", command=self._disable_and_exit)

        # Mouse bindings
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)

        # Initial data load & render
        self._reload_metrics(force=True)
        self._apply_capsule_opacity()
        self._render_capsule()
        self._tick_geometry()
        self._write_heartbeat(force=True)

        atexit.register(self._mark_stopped)
        self.root.after(35, self._loop_geometry)
        self.root.after(200, self._loop_fast_timer)
        self.root.after(1000, self._loop_metrics)

    def _active_style(self) -> dict[str, Any]:
        settings = self.payload.get("settings") or {}
        return metrics.sanitize_topbar_style(settings.get("topbarStyle"))

    def _apply_capsule_opacity(self) -> None:
        style = self._active_style()
        op = float(style.get("opacity", 1.0))
        if self.last_applied_opacity == op:
            return
        alpha = max(128, min(255, int(round(op * 255))))
        ex = _get_exstyle(self.cap_hwnd)
        if not (ex & _WS_EX_LAYERED):
            _set_exstyle(self.cap_hwnd, ex | _WS_EX_LAYERED | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE)
        user32.SetLayeredWindowAttributes(
            self.cap_hwnd,
            _CHROMA_COLORREF,
            alpha,
            _LWA_COLORKEY | _LWA_ALPHA,
        )
        self.last_applied_opacity = op

    def _build_popover_widgets(self) -> None:
        hdr = tk.Frame(self.pop_frame)
        hdr.pack(fill="x", pady=(0, 6))
        self.pop_widgets["hdr"] = hdr

        title_lbl = tk.Label(hdr, text="Context Monitor", anchor="w", font=("Microsoft YaHei UI", 10, "bold"))
        title_lbl.pack(side="left", fill="x", expand=True)
        self.pop_widgets["title"] = title_lbl

        mode_btn = tk.Label(
            hdr,
            text="🎨 样式",
            cursor="hand2",
            font=("Microsoft YaHei UI", 9, "bold"),
            padx=8,
            pady=2,
            relief="flat",
        )
        mode_btn.pack(side="right", padx=(6, 4))
        mode_btn.bind("<Button-1>", lambda _e: self._toggle_popover_mode())
        self.pop_widgets["mode_btn"] = mode_btn

        close_lbl = tk.Label(hdr, text="×", cursor="hand2", font=("Microsoft YaHei UI", 11, "bold"), padx=4)
        close_lbl.pack(side="right")
        close_lbl.bind("<Button-1>", lambda _e: self._hide_popover())
        self.pop_widgets["close"] = close_lbl

        # Stats view container
        stats_box = tk.Frame(self.pop_frame)
        self.pop_widgets["stats_box"] = stats_box

        sub_lbl = tk.Label(stats_box, text="", anchor="w", justify="left", font=("Microsoft YaHei UI", 9))
        sub_lbl.pack(fill="x", pady=(0, 8))
        self.pop_widgets["sub"] = sub_lbl

        rows_frame = tk.Frame(stats_box)
        rows_frame.pack(fill="x")
        self.pop_widgets["rows_frame"] = rows_frame
        self.pop_widgets["rows"] = []
        for _ in range(7):
            rf = tk.Frame(rows_frame)
            rf.pack(fill="x", pady=2)
            kl = tk.Label(rf, text="", anchor="w", font=("Microsoft YaHei UI", 9))
            kl.pack(side="left")
            vl = tk.Label(rf, text="", anchor="e", font=("Consolas", 9, "bold"))
            vl.pack(side="right")
            self.pop_widgets["rows"].append((rf, kl, vl))

        hint = tk.Label(
            stats_box,
            text="等效口径: 新增入×1 + 缓存×0.1 + 输出×5 · 左右拖动调位置",
            anchor="w",
            font=("Microsoft YaHei UI", 8),
        )
        hint.pack(fill="x", pady=(8, 0))
        self.pop_widgets["hint"] = hint

        # Style view container
        style_box = tk.Frame(self.pop_frame)
        self.pop_widgets["style_box"] = style_box
        self._build_style_panel(style_box)

        stats_box.pack(fill="x")

    def _build_style_panel(self, parent: tk.Frame) -> None:
        self.style_controls["frames"] = []
        self.style_controls["labels"] = []
        self.style_controls["preset_btns"] = {}
        self.style_controls["color_previews"] = {}
        self.style_controls["toggle_btns"] = {}
        self.style_controls["enum_btns"] = {}
        self.style_controls["accent_mode_btn"] = None
        self.style_controls["dot_color_btns"] = {}

        # Section 1: Theme presets
        sec1 = tk.Frame(parent)
        sec1.pack(fill="x", pady=(2, 6))
        self.style_controls["frames"].append(sec1)
        l1 = tk.Label(sec1, text="主题预设", anchor="w", font=("Microsoft YaHei UI", 8, "bold"))
        l1.pack(fill="x", pady=(0, 4))
        self.style_controls["labels"].append(l1)

        p_grid = tk.Frame(sec1)
        p_grid.pack(fill="x")
        self.style_controls["frames"].append(p_grid)
        for idx, (pid, pname, pvals) in enumerate(STYLE_PRESETS):
            btn = tk.Label(
                p_grid,
                text=pname,
                cursor="hand2",
                font=("Microsoft YaHei UI", 9),
                padx=7,
                pady=3,
                bd=1,
                relief="solid",
            )
            btn.grid(row=idx // 3, column=idx % 3, padx=2, pady=2, sticky="ew")
            p_grid.grid_columnconfigure(idx % 3, weight=1)
            btn.bind("<Button-1>", lambda _e, k=pid, v=pvals: self._apply_preset(k, v))
            self.style_controls["preset_btns"][pid] = btn

        # Section 2: Individual color pickers
        sec2 = tk.Frame(parent)
        sec2.pack(fill="x", pady=(2, 6))
        self.style_controls["frames"].append(sec2)
        l2 = tk.Label(sec2, text="颜色自定义（点击色块或打开调色盘）", anchor="w", font=("Microsoft YaHei UI", 8, "bold"))
        l2.pack(fill="x", pady=(0, 4))
        self.style_controls["labels"].append(l2)

        color_rows = [
            ("bgColor", "胶囊背景"),
            ("borderColor", "外框线条"),
            ("textColor", "主要文字"),
            ("mutedColor", "次要/分隔"),
        ]
        for key, label_txt in color_rows:
            rf = tk.Frame(sec2)
            rf.pack(fill="x", pady=2)
            self.style_controls["frames"].append(rf)
            lbl = tk.Label(rf, text=label_txt, width=9, anchor="w", font=("Microsoft YaHei UI", 9))
            lbl.pack(side="left")
            self.style_controls["labels"].append(lbl)

            prev = tk.Label(rf, text="  ", width=3, relief="solid", bd=1, cursor="hand2")
            prev.pack(side="left", padx=(2, 6))
            prev.bind("<Button-1>", lambda _e, k=key, t=label_txt: self._pick_color_dialog(k, t))
            self.style_controls["color_previews"][key] = prev

            for sw in COLOR_SWATCHES[key]:
                sw_lbl = tk.Label(rf, text=" ", width=2, bg=sw, relief="solid", bd=1, cursor="hand2")
                sw_lbl.pack(side="left", padx=1)
                sw_lbl.bind("<Button-1>", lambda _e, k=key, c=sw: self._apply_style_updates({"preset": "custom", k: c}))

            pick_btn = tk.Label(
                rf,
                text="调色盘...",
                cursor="hand2",
                font=("Microsoft YaHei UI", 8),
                padx=5,
                pady=1,
                bd=1,
                relief="solid",
            )
            pick_btn.pack(side="right")
            pick_btn.bind("<Button-1>", lambda _e, k=key, t=label_txt: self._pick_color_dialog(k, t))
            self.style_controls["labels"].append(pick_btn)

        # Status dot / progress bar colors row
        srf = tk.Frame(sec2)
        srf.pack(fill="x", pady=(4, 1))
        self.style_controls["frames"].append(srf)
        slbl = tk.Label(srf, text="状态颜色", width=9, anchor="w", font=("Microsoft YaHei UI", 9))
        slbl.pack(side="left")
        self.style_controls["labels"].append(slbl)

        for dkey, dname in (("dotNormalColor", "正常"), ("dotWarnColor", "提醒"), ("dotDangerColor", "超限")):
            db = tk.Label(
                srf,
                text=dname,
                cursor="hand2",
                font=("Microsoft YaHei UI", 8, "bold"),
                fg="#ffffff",
                padx=6,
                pady=1,
                bd=1,
                relief="solid",
            )
            db.pack(side="left", padx=2)
            db.bind("<Button-1>", lambda _e, k=dkey, t=f"状态色-{dname}": self._pick_color_dialog(k, t))
            self.style_controls["dot_color_btns"][dkey] = db

        mode_acc = tk.Label(
            srf,
            text="智能三态",
            cursor="hand2",
            font=("Microsoft YaHei UI", 8),
            padx=6,
            pady=1,
            bd=1,
            relief="solid",
        )
        mode_acc.pack(side="right")
        mode_acc.bind("<Button-1>", lambda _e: self._toggle_fixed_accent())
        self.style_controls["accent_mode_btn"] = mode_acc

        # Section 3: Element toggles
        sec3 = tk.Frame(parent)
        sec3.pack(fill="x", pady=(2, 6))
        self.style_controls["frames"].append(sec3)
        l3 = tk.Label(sec3, text="元素开关", anchor="w", font=("Microsoft YaHei UI", 8, "bold"))
        l3.pack(fill="x", pady=(0, 3))
        self.style_controls["labels"].append(l3)

        t_row = tk.Frame(sec3)
        t_row.pack(fill="x")
        self.style_controls["frames"].append(t_row)
        for bkey, btxt in (("showBorder", "外边框"), ("showDot", "左侧圆点"), ("showProgressBar", "底部进度条")):
            tb = tk.Label(
                t_row,
                text=btxt,
                cursor="hand2",
                font=("Microsoft YaHei UI", 9),
                padx=7,
                pady=2,
                bd=1,
                relief="solid",
            )
            tb.pack(side="left", padx=(0, 4))
            tb.bind("<Button-1>", lambda _e, k=bkey: self._toggle_style_bool(k))
            self.style_controls["toggle_btns"][bkey] = (tb, btxt)

        # Section 4: Shape, Size, Font, Opacity
        sec4 = tk.Frame(parent)
        sec4.pack(fill="x", pady=(2, 6))
        self.style_controls["frames"].append(sec4)
        l4 = tk.Label(sec4, text="形态与尺寸", anchor="w", font=("Microsoft YaHei UI", 8, "bold"))
        l4.pack(fill="x", pady=(0, 3))
        self.style_controls["labels"].append(l4)

        enum_specs = [
            ("shape", "形状", [("pill", "全圆角胶囊"), ("rounded", "圆角矩形"), ("square", "直角方框")]),
            ("sizeScale", "尺寸", [("compact", "紧凑"), ("normal", "标准"), ("large", "醒目")]),
            ("fontFamily", "字体", [("Microsoft YaHei UI", "微软雅黑"), ("Consolas", "Consolas"), ("Segoe UI", "Segoe UI")]),
            ("opacity", "透明度", [(1.0, "100%"), (0.95, "95%"), (0.9, "90%"), (0.85, "85%")]),
        ]
        for ekey, elabel, opts in enum_specs:
            ef = tk.Frame(sec4)
            ef.pack(fill="x", pady=2)
            self.style_controls["frames"].append(ef)
            elbl = tk.Label(ef, text=elabel, width=6, anchor="w", font=("Microsoft YaHei UI", 9))
            elbl.pack(side="left")
            self.style_controls["labels"].append(elbl)
            self.style_controls["enum_btns"][ekey] = []
            for oval, olabel in opts:
                ob = tk.Label(
                    ef,
                    text=olabel,
                    cursor="hand2",
                    font=("Microsoft YaHei UI", 8),
                    padx=6,
                    pady=1,
                    bd=1,
                    relief="solid",
                )
                ob.pack(side="left", padx=2)
                ob.bind("<Button-1>", lambda _e, k=ekey, v=oval: self._apply_style_updates({k: v}))
                self.style_controls["enum_btns"][ekey].append((oval, ob))

        # Bottom reset bar
        bf = tk.Frame(parent)
        bf.pack(fill="x", pady=(6, 0))
        self.style_controls["frames"].append(bf)
        rst = tk.Label(
            bf,
            text="↺ 恢复默认样式",
            cursor="hand2",
            font=("Microsoft YaHei UI", 9),
            padx=8,
            pady=2,
            bd=1,
            relief="solid",
        )
        rst.pack(side="left")
        rst.bind("<Button-1>", lambda _e: self._reset_style())
        self.style_controls["reset_btn"] = rst

        st_hint = tk.Label(bf, text="所有修改实时预览并自动保存", anchor="e", font=("Microsoft YaHei UI", 8))
        st_hint.pack(side="right")
        self.style_controls["labels"].append(st_hint)

    def _get_exe_for_pid(self, pid: int) -> str:
        now = time.time()
        cached = self.pid_exe_cache.get(pid)
        if cached and (now - cached[0]) < 60.0:
            return cached[1]
        exe_path = ""
        h_proc = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h_proc:
            try:
                size = wintypes.DWORD(512)
                buf = ctypes.create_unicode_buffer(512)
                if kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
                    exe_path = buf.value
            finally:
                kernel32.CloseHandle(h_proc)
        self.pid_exe_cache[pid] = (now, exe_path)
        return exe_path

    def _find_antigravity_window(self) -> tuple[int | None, bool, int]:
        """Return (active_non_iconic_hwnd, any_antigravity_exists, total_visible_hwnds)."""
        fg = int(user32.GetForegroundWindow() or 0)
        candidates: list[int] = []
        any_exists = False
        visible_cnt = [0]

        def cb(hwnd: int, _lp: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            visible_cnt[0] += 1
            if hwnd == self.cap_hwnd or hwnd == self.pop_hwnd:
                return True
            cls_buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, cls_buf, 128)
            cls_name = cls_buf.value
            if not cls_name.startswith("Chrome_WidgetWin_"):
                return True
            if user32.GetWindowTextLengthW(hwnd) <= 0:
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            exe_lower = self._get_exe_for_pid(int(pid.value)).lower()
            if "antigravity" not in exe_lower:
                return True
            if any(bad in exe_lower for bad in ("chrome.exe", "msedge.exe", "firefox.exe", "python.exe", "pythonw.exe")):
                return True
            nonlocal any_exists
            any_exists = True
            if user32.IsIconic(hwnd) or _is_cloaked(hwnd):
                return True
            rect = _get_visible_rect(hwnd)
            if (rect[2] - rect[0]) < 420 or (rect[3] - rect[1]) < 240:
                return True
            candidates.append(int(hwnd))
            return True

        user32.EnumWindows(_WNDENUMPROC(cb), 0)
        if not candidates:
            return None, any_exists, visible_cnt[0]
        if fg in candidates:
            return fg, True, visible_cnt[0]
        return candidates[0], True, visible_cnt[0]

    def _is_occluded(self, target_hwnd: int, cap_rect: tuple[int, int, int, int]) -> bool:
        own = {self.cap_hwnd, self.pop_hwnd}
        cur = int(user32.GetTopWindow(0) or 0)
        steps = 0
        while cur and steps < 250:
            steps += 1
            if cur == target_hwnd:
                return False
            if cur not in own and user32.IsWindowVisible(cur) and not user32.IsIconic(cur):
                if not _is_cloaked(cur):
                    ex = _get_exstyle(cur)
                    is_clickthrough = bool((ex & _WS_EX_TRANSPARENT) and (ex & _WS_EX_LAYERED))
                    if not is_clickthrough:
                        r = _get_visible_rect(cur)
                        if (r[2] - r[0]) > 20 and (r[3] - r[1]) > 20 and _rects_intersect(r, cap_rect):
                            return True
            cur = int(user32.GetWindow(cur, _GW_HWNDNEXT) or 0)
        return False

    def _show_capsule(self, x: int, y: int, w: int, h: int) -> None:
        user32.SetWindowPos(
            self.cap_hwnd,
            _HWND_TOPMOST,
            int(x),
            int(y),
            int(w),
            int(h),
            _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
        )
        self.cap_visible = True
        self.cap_rect = (int(x), int(y), int(x + w), int(y + h))

    def _hide_capsule(self) -> None:
        if self.cap_visible:
            user32.ShowWindow(self.cap_hwnd, _SW_HIDE)
            self.cap_visible = False
        self._hide_popover()

    def _hide_popover(self) -> None:
        if self.pop_visible:
            user32.ShowWindow(self.pop_hwnd, _SW_HIDE)
            self.pop_visible = False

    def _reposition_popover(self) -> None:
        if not self.cap_visible:
            return
        self._update_popover_content()
        self.popover.update_idletasks()
        min_w = 380 if self.popover_mode == "style" else 340
        pw = max(min_w, self.pop_frame.winfo_reqwidth() + 2)
        ph = max(210, self.pop_frame.winfo_reqheight() + 2)
        scale = max(1.0, self.agy_dpi / 96.0)
        px = self.cap_rect[0]
        if self.agy_rect[2] > 0 and px + pw > self.agy_rect[2] - 10:
            px = max(self.agy_rect[0] + 10, self.agy_rect[2] - pw - 10)
        py = self.cap_rect[3] + max(4, round(4 * scale))
        user32.SetWindowPos(
            self.pop_hwnd,
            _HWND_TOPMOST,
            int(px),
            int(py),
            int(pw),
            int(ph),
            _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
        )
        self.pop_visible = True
        self.pop_last_fg_hwnd = int(user32.GetForegroundWindow() or 0)

    def _show_popover(self, mode: str | None = None) -> None:
        if mode in ("stats", "style"):
            self.popover_mode = mode
        if self.popover_mode == "style":
            self.pop_widgets["stats_box"].pack_forget()
            self.pop_widgets["style_box"].pack(fill="x")
        else:
            self.pop_widgets["style_box"].pack_forget()
            self.pop_widgets["stats_box"].pack(fill="x")
        self._reposition_popover()

    def _toggle_popover_mode(self) -> None:
        new_mode = "style" if self.popover_mode == "stats" else "stats"
        self._show_popover(mode=new_mode)

    def _open_style_panel(self) -> None:
        if not self.cap_visible:
            self._tick_geometry()
        self._show_popover(mode="style")

    def _popover_palette(self) -> dict[str, str]:
        style = self._active_style()
        is_light = _hex_luminance(style["bgColor"]) >= 110.0
        if is_light:
            return {
                "pop_bg": "#ffffff",
                "pop_border": "#cbd5e1",
                "text": "#0f172a",
                "muted": "#64748b",
                "btn_bg": "#f1f5f9",
                "btn_border": "#cbd5e1",
                "active_bg": "#dbeafe",
                "active_fg": "#1d4ed8",
                "active_border": "#3b82f6",
            }
        return {
            "pop_bg": "#0f172a",
            "pop_border": "#334155",
            "text": "#f8fafc",
            "muted": "#94a3b8",
            "btn_bg": "#1e293b",
            "btn_border": "#334155",
            "active_bg": "#1e3a8a",
            "active_fg": "#93c5fd",
            "active_border": "#38bdf8",
        }

    def _capsule_metrics(self) -> tuple[str, list[tuple[str, str]], float]:
        conv = self.payload.get("selectedConversation") or {}
        settings = self.payload.get("settings") or {}
        active = self.payload.get("activeState") or {}
        spd = conv.get("speedStats") or {}
        style = self._active_style()

        ctx_tok = int(conv.get("currentContextTokens") or 0)
        soft_limit = int(settings.get("softLimitTokens") or 200000)
        hard_limit = int(settings.get("hardLimitTokens") or 1048576)
        hard_pct = (ctx_tok / hard_limit * 100.0) if hard_limit > 0 else 0.0
        soft_ratio = (ctx_tok / soft_limit) if soft_limit > 0 else 0.0

        is_gen = bool(active.get("isGenerating"))
        elapsed = float(active.get("elapsedSec") or 0.0)

        if style.get("fixedAccentColor"):
            accent_color = str(style["fixedAccentColor"])
        elif soft_ratio >= 1.0:
            accent_color = style["dotDangerColor"]
        elif is_gen or soft_ratio >= 0.8:
            accent_color = style["dotWarnColor"]
        else:
            accent_color = style["dotNormalColor"]

        ctx_str = f"上下文 {metrics.format_tokens_compact(ctx_tok)} ({hard_pct:.1f}%)"
        cache_str = f"缓存 {float(conv.get('latestCacheHitRate') or 0.0):.1f}%"

        latest_tps = spd.get("latestTokPerSec")
        avg_tps = spd.get("avgTokPerSec")
        if latest_tps is not None:
            spd_str = f"{float(latest_tps):.1f} tok/s"
        elif avg_tps is not None:
            spd_str = f"均 {float(avg_tps):.1f} tok/s"
        else:
            spd_str = "-- tok/s"

        last_cmd = conv.get("lastCommand") or {}
        today_data = (self.payload.get("history") or {}).get("today") or {}
        cmd_prefix = "本条" if last_cmd.get("isCurrentRunning") else "上条"
        cmd_str = f"{cmd_prefix} {metrics.format_tokens_compact(last_cmd.get('quotaEquivalentTokens') or 0)}"
        today_str = f"今日 {metrics.format_tokens_compact(today_data.get('quotaEquivalentTokens') or 0)}"

        segs: list[tuple[str, str]] = []
        if is_gen:
            segs.append((f"⚡ {elapsed:.1f}s", "warn"))
        segs.append((ctx_str, "primary"))
        segs.append((cache_str, "primary"))
        segs.append((spd_str, "primary"))
        segs.append((cmd_str, "primary"))
        segs.append((today_str, "muted"))

        return accent_color, segs, min(1.0, max(0.0, soft_ratio))

    def _size_params(self, style: dict[str, Any]) -> tuple[int, int, int]:
        scale = max(1.0, self.agy_dpi / 96.0)
        size_map = {
            "compact": (10.5, 20),
            "normal": (11.5, 23),
            "large": (13.0, 26),
        }
        base_pt, base_h = size_map.get(style.get("sizeScale", "normal"), (11.5, 23))
        cap_h = max(19, round(base_h * scale))
        px_font = -max(10, round(base_pt * scale))
        return cap_h, px_font, round(scale * 100)

    def _compute_capsule_size(self) -> tuple[int, int]:
        style = self._active_style()
        scale = max(1.0, self.agy_dpi / 96.0)
        cap_h, px_font, _ = self._size_params(style)
        fnt = tkfont.Font(family=style["fontFamily"], size=px_font)
        _accent, segs, _ratio = self._capsule_metrics()

        pad_left = round(10 * scale)
        dot_gap = round(12 * scale) if style.get("showDot", True) else round(1 * scale)
        sep_w = fnt.measure("  |  ")
        text_w = sum(fnt.measure(text) for text, _ in segs) + max(0, len(segs) - 1) * sep_w
        pad_right = round(12 * scale)
        cap_w = max(round(190 * scale), pad_left + dot_gap + text_w + pad_right)
        return int(cap_w), int(cap_h)

    def _render_capsule(self) -> None:
        style = self._active_style()
        scale = max(1.0, self.agy_dpi / 96.0)
        cap_w, cap_h = self._compute_capsule_size()
        self.root.configure(bg=_CHROMA_HEX)
        self.canvas.configure(bg=_CHROMA_HEX, width=cap_w, height=cap_h)
        self.canvas.delete("all")

        pill_fill = style["bgColor"]
        show_border = bool(style.get("showBorder", True))
        pill_border = style["borderColor"] if show_border else pill_fill
        shape = style.get("shape", "pill")

        if shape == "square":
            r_bar = 3
            self.canvas.create_rectangle(
                1, 1, cap_w - 2, cap_h - 2, fill=pill_fill, outline=pill_border, width=1
            )
        elif shape == "rounded":
            r = max(4, round(6 * scale))
            r_bar = r
            d = 2 * r
            self.canvas.create_oval(1, 1, d, d, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_oval(cap_w - d - 1, 1, cap_w - 2, d, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_oval(1, cap_h - d - 1, d, cap_h - 2, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_oval(cap_w - d - 1, cap_h - d - 1, cap_w - 2, cap_h - 2, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_rectangle(r, 1, cap_w - r - 1, cap_h - 1, fill=pill_fill, outline="")
            self.canvas.create_rectangle(1, r, cap_w - 1, cap_h - r - 1, fill=pill_fill, outline="")
            if show_border:
                self.canvas.create_line(r, 1, cap_w - r - 1, 1, fill=pill_border, width=1)
                self.canvas.create_line(r, cap_h - 2, cap_w - r - 1, cap_h - 2, fill=pill_border, width=1)
                self.canvas.create_line(1, r, 1, cap_h - r - 1, fill=pill_border, width=1)
                self.canvas.create_line(cap_w - 2, r, cap_w - 2, cap_h - r - 1, fill=pill_border, width=1)
        else:
            # "pill"
            r = max(8, cap_h // 2)
            r_bar = r
            d = 2 * r
            self.canvas.create_oval(1, 1, d - 1, cap_h - 1, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_oval(cap_w - d + 1, 1, cap_w - 1, cap_h - 1, fill=pill_fill, outline=pill_border, width=1)
            self.canvas.create_rectangle(r, 1, cap_w - r, cap_h - 1, fill=pill_fill, outline="")
            if show_border:
                self.canvas.create_line(r, 1, cap_w - r, 1, fill=pill_border, width=1)
                self.canvas.create_line(r, cap_h - 1, cap_w - r, cap_h - 1, fill=pill_border, width=1)

        accent_color, segs, soft_ratio = self._capsule_metrics()

        if style.get("showProgressBar", True) and soft_ratio > 0.01:
            span = max(10, (cap_w - 2 * r_bar))
            fill_w = max(4, round(span * soft_ratio))
            self.canvas.create_rectangle(
                r_bar,
                cap_h - 3,
                min(cap_w - r_bar, r_bar + fill_w),
                cap_h - 1,
                fill=accent_color,
                outline="",
            )

        cy = cap_h // 2
        if style.get("showDot", True):
            cx = round(12 * scale)
            dr = max(3, round(3.3 * scale))
            self.canvas.create_oval(cx - dr, cy - dr, cx + dr, cy + dr, fill=accent_color, outline="")
            x = cx + dr + round(7 * scale)
        else:
            x = round(11 * scale)

        _h, px_font, _ = self._size_params(style)
        fnt = tkfont.Font(family=style["fontFamily"], size=px_font)
        sep = "  |  "
        sep_w = fnt.measure(sep)

        for idx, (text, tone) in enumerate(segs):
            if idx > 0:
                self.canvas.create_text(
                    x + sep_w / 2,
                    cy,
                    text="|",
                    fill=style["mutedColor"],
                    font=fnt,
                    anchor="center",
                )
                x += sep_w
            if tone == "warn":
                color = style["dotWarnColor"]
            elif tone == "muted":
                color = style["mutedColor"]
            else:
                color = style["textColor"]
            w = fnt.measure(text)
            self.canvas.create_text(x, cy, text=text, fill=color, font=fnt, anchor="w")
            x += w

        if self.pop_visible:
            self._update_popover_content()

    def _update_popover_content(self) -> None:
        pal = self._popover_palette()
        style = self._active_style()
        self.popover.configure(bg=pal["pop_bg"], highlightbackground=pal["pop_border"])
        self.pop_frame.configure(bg=pal["pop_bg"])
        self.pop_widgets["hdr"].configure(bg=pal["pop_bg"])
        self.pop_widgets["close"].configure(bg=pal["pop_bg"], fg=pal["muted"])
        self.pop_widgets["mode_btn"].configure(
            bg=pal["btn_bg"],
            fg=pal["text"],
            text="📊 数据" if self.popover_mode == "style" else "🎨 样式",
        )

        conv = self.payload.get("selectedConversation") or {}
        if self.popover_mode == "style":
            self.pop_widgets["title"].configure(bg=pal["pop_bg"], fg=pal["text"], text="Context Monitor · 外观样式")
            self._refresh_style_panel_theme(pal, style)
            return

        totals = conv.get("sessionTotals") or {}
        last_cmd = conv.get("lastCommand") or {}
        spd = conv.get("speedStats") or {}
        hist = self.payload.get("history") or {}
        today = hist.get("today") or {}
        last7 = hist.get("last7Days") or {}
        all_t = hist.get("allTime") or {}
        settings = self.payload.get("settings") or {}

        title = conv.get("title") or "当前会话"
        model = conv.get("model") or "-"
        self.pop_widgets["title"].configure(bg=pal["pop_bg"], fg=pal["text"], text=f"Context Monitor · {title[:20]}")

        self.pop_widgets["stats_box"].configure(bg=pal["pop_bg"])
        self.pop_widgets["rows_frame"].configure(bg=pal["pop_bg"])
        self.pop_widgets["sub"].configure(
            bg=pal["pop_bg"],
            fg=pal["muted"],
            text=f"模型: {model} · 更新于 {self.payload.get('serverTime', '--:--:--')}",
        )
        self.pop_widgets["hint"].configure(bg=pal["pop_bg"], fg=pal["muted"])

        ctx_tok = int(conv.get("currentContextTokens") or 0)
        soft_lim = int(settings.get("softLimitTokens") or 200000)
        soft_pct = (ctx_tok / soft_lim * 100.0) if soft_lim > 0 else 0.0

        latest_tps = spd.get("latestTokPerSec")
        avg_tps = spd.get("avgTokPerSec")
        spd_val = (
            f"{float(latest_tps):.1f} tok/s (均 {float(avg_tps):.1f})"
            if latest_tps is not None and avg_tps is not None
            else (f"均 {float(avg_tps):.1f} tok/s" if avg_tps is not None else "--")
        )

        cmd_lbl = "本条指令等效" if last_cmd.get("isCurrentRunning") else "上条指令等效"
        cmd_val = (
            f"{metrics.format_tokens_compact(last_cmd.get('quotaEquivalentTokens', 0))} "
            f"(新{metrics.format_tokens_compact(last_cmd.get('newInputTokens', 0))} / "
            f"缓{metrics.format_tokens_compact(last_cmd.get('cacheReadTokens', 0))} / "
            f"出{metrics.format_tokens_compact(last_cmd.get('outputTokens', 0))} · "
            f"{int(last_cmd.get('stepCount', 0))}步)"
        )
        today_val = (
            f"{metrics.format_tokens_compact(today.get('quotaEquivalentTokens', 0))} "
            f"(新{metrics.format_tokens_compact(today.get('newInputTokens', 0))} / "
            f"缓{metrics.format_tokens_compact(today.get('cacheReadTokens', 0))} / "
            f"出{metrics.format_tokens_compact(today.get('outputTokens', 0))})"
        )

        rows_data = [
            ("精确上下文占用", f"{ctx_tok:,} ({soft_pct:.1f}% / {metrics.format_tokens_compact(soft_lim)})"),
            (cmd_lbl, cmd_val),
            ("今日累计等效消耗", today_val),
            ("当前会话累计等效", f"{metrics.format_tokens_compact(totals.get('quotaEquivalentTokens', 0))} (原始流水 {metrics.format_tokens_compact(totals.get('totalProcessedTokens', 0))})"),
            ("近7天 / 全部等效", f"{metrics.format_tokens_compact(last7.get('quotaEquivalentTokens', 0))} / {metrics.format_tokens_compact(all_t.get('quotaEquivalentTokens', 0))}"),
            ("缓存命中 (步/会话/热身)", f"{float(conv.get('latestCacheHitRate', 0)):.1f}% / {float(conv.get('sessionCacheHitRate', 0)):.1f}% / {float(conv.get('warmCacheHitRate', 0)):.1f}%"),
            ("生成速度", spd_val),
        ]

        for idx, (rf, kl, vl) in enumerate(self.pop_widgets["rows"]):
            rf.configure(bg=pal["pop_bg"])
            kl.configure(bg=pal["pop_bg"], fg=pal["muted"], text=rows_data[idx][0])
            vl.configure(bg=pal["pop_bg"], fg=pal["text"], text=rows_data[idx][1])

    def _refresh_style_panel_theme(self, pal: dict[str, str], style: dict[str, Any]) -> None:
        self.pop_widgets["style_box"].configure(bg=pal["pop_bg"])
        for f in self.style_controls["frames"]:
            f.configure(bg=pal["pop_bg"])
        for l in self.style_controls["labels"]:
            # Keep调色盘 button distinguishable
            if l.cget("text") == "调色盘...":
                l.configure(bg=pal["btn_bg"], fg=pal["text"])
            else:
                l.configure(bg=pal["pop_bg"], fg=pal["text"] if "bold" in str(l.cget("font")) else pal["muted"])

        cur_preset = style.get("preset", "")
        for pid, btn in self.style_controls["preset_btns"].items():
            active = pid == cur_preset
            btn.configure(
                bg=pal["active_bg"] if active else pal["btn_bg"],
                fg=pal["active_fg"] if active else pal["text"],
            )

        for key, prev in self.style_controls["color_previews"].items():
            prev.configure(bg=style[key])

        for dkey, db in self.style_controls["dot_color_btns"].items():
            cval = style[dkey]
            fg_col = "#0f172a" if _hex_luminance(cval) >= 165 else "#ffffff"
            db.configure(bg=cval, fg=fg_col)

        fixed_on = bool(style.get("fixedAccentColor"))
        self.style_controls["accent_mode_btn"].configure(
            text="固定单色" if fixed_on else "智能三态",
            bg=pal["active_bg"] if fixed_on else pal["btn_bg"],
            fg=pal["active_fg"] if fixed_on else pal["text"],
        )

        for bkey, (tb, btxt) in self.style_controls["toggle_btns"].items():
            is_on = bool(style.get(bkey, True))
            tb.configure(
                text=f"{'✓' if is_on else '○'} {btxt}",
                bg=pal["active_bg"] if is_on else pal["btn_bg"],
                fg=pal["active_fg"] if is_on else pal["muted"],
            )

        for ekey, items in self.style_controls["enum_btns"].items():
            cur_val = style.get(ekey)
            for oval, ob in items:
                active = (abs(float(cur_val) - float(oval)) < 0.01) if ekey == "opacity" else (cur_val == oval)
                ob.configure(
                    bg=pal["active_bg"] if active else pal["btn_bg"],
                    fg=pal["active_fg"] if active else pal["text"],
                )

        self.style_controls["reset_btn"].configure(bg=pal["btn_bg"], fg=pal["text"])

    def _apply_style_updates(self, updates: dict[str, Any]) -> None:
        saved = metrics.save_settings(self.data_dir, {"topbarStyle": updates})
        if not isinstance(self.payload, dict):
            self.payload = {}
        self.payload["settings"] = saved
        self._apply_capsule_opacity()
        self._render_capsule()
        self._tick_geometry()
        if self.pop_visible:
            self._reposition_popover()

    def _apply_preset(self, preset_id: str, preset_vals: dict[str, Any]) -> None:
        patch = dict(preset_vals)
        patch["preset"] = preset_id
        self._apply_style_updates(patch)

    def _toggle_style_bool(self, key: str) -> None:
        style = self._active_style()
        self._apply_style_updates({key: not bool(style.get(key, True))})

    def _toggle_fixed_accent(self) -> None:
        style = self._active_style()
        if style.get("fixedAccentColor"):
            self._apply_style_updates({"fixedAccentColor": ""})
        else:
            self._apply_style_updates({"fixedAccentColor": style["dotNormalColor"]})

    def _pick_color_dialog(self, key: str, title_label: str) -> None:
        style = self._active_style()
        initial = str(style.get(key) or "#ffffff")
        self.color_dialog_open = True
        try:
            _rgb, chosen = colorchooser.askcolor(
                color=initial,
                parent=self.popover,
                title=f"选择{title_label}",
            )
        finally:
            self.color_dialog_open = False
        if chosen:
            patch: dict[str, Any] = {key: chosen}
            if key in ("bgColor", "borderColor", "textColor", "mutedColor"):
                patch["preset"] = "custom"
            if key == "dotNormalColor" and style.get("fixedAccentColor"):
                patch["fixedAccentColor"] = chosen
            self._apply_style_updates(patch)

    def _reset_style(self) -> None:
        self._apply_style_updates(dict(metrics.DEFAULT_TOPBAR_STYLE))

    def _reload_metrics(self, force: bool = False) -> None:
        now = time.time()
        files_to_watch = [
            self.data_dir / "settings.json",
            self.data_dir / "active_session.json",
            self.data_dir / "timings.jsonl",
        ]
        prev_cid = (self.payload.get("selectedConversation") or {}).get("conversationId")
        if prev_cid:
            files_to_watch.append(
                metrics.get_brain_root() / str(prev_cid) / ".system_generated" / "logs" / "transcript.jsonl"
            )
        cur_mtimes: dict[str, int] = {}
        for fp in files_to_watch:
            try:
                cur_mtimes[str(fp)] = fp.stat().st_mtime_ns
            except OSError:
                cur_mtimes[str(fp)] = 0

        if not force and cur_mtimes == self.last_mtimes and (now - self.last_metrics_reload) < 5.0:
            return

        self.last_mtimes = cur_mtimes
        self.last_metrics_reload = now
        try:
            self.payload = metrics.build_dashboard_payload(self.data_dir, auto_follow=True)
        except Exception as exc:
            self.last_error = str(exc)

    def _tick_geometry(self) -> None:
        settings = self.payload.get("settings") or metrics.load_settings(self.data_dir)
        if not settings.get("topbarOverlayEnabled", True):
            self._hide_capsule()
            self._mark_stopped()
            self.root.destroy()
            return

        hwnd, any_exists, total_vis = self._find_antigravity_window()
        self.total_visible_hwnds = total_vis
        if any_exists:
            self.last_agy_seen_ts = time.time()

        if hwnd is None:
            if not self.color_dialog_open:
                self._hide_capsule()
            if (time.time() - self.last_agy_seen_ts) > 15.0 and total_vis > 0:
                self._mark_stopped()
                self.root.destroy()
            return

        self.agy_hwnd = hwnd
        self.agy_rect = _get_visible_rect(hwnd)
        if hasattr(user32, "GetDpiForWindow"):
            try:
                d = int(user32.GetDpiForWindow(hwnd))
                if d >= 72:
                    self.agy_dpi = d
            except Exception:
                pass
        scale = max(1.0, self.agy_dpi / 96.0)

        cap_w, cap_h = self._compute_capsule_size()
        bar_h = round(31 * scale)
        cap_y = self.agy_rect[1] + max(2, (bar_h - cap_h) // 2)
        min_x = self.agy_rect[0] + round(218 * scale)
        max_x = self.agy_rect[2] - round(148 * scale) - cap_w
        self.drag_bounds = (min_x, max_x)

        if max_x < min_x:
            self._hide_capsule()
            return

        offset_x = self.live_offset_x if self.live_offset_x is not None else int(settings.get("topbarOffsetX", 16))
        cap_x = max(min_x, min(max_x, min_x + round(offset_x * scale)))
        target_rect = (cap_x, cap_y, cap_x + cap_w, cap_y + cap_h)

        if not self.color_dialog_open and self._is_occluded(hwnd, target_rect):
            self._hide_capsule()
            return

        if not self.cap_visible or target_rect != self.cap_rect:
            self._show_capsule(cap_x, cap_y, cap_w, cap_h)

        if self.pop_visible and not self.color_dialog_open:
            fg = int(user32.GetForegroundWindow() or 0)
            if fg and fg not in (self.agy_hwnd, self.cap_hwnd, self.pop_hwnd):
                self._hide_popover()

    def _loop_geometry(self) -> None:
        try:
            self._tick_geometry()
        except Exception as exc:
            self.last_error = str(exc)
        if self.root.winfo_exists():
            self.root.after(35, self._loop_geometry)

    def _loop_fast_timer(self) -> None:
        try:
            active = self.payload.get("activeState") or {}
            if active.get("isGenerating"):
                active["elapsedSec"] = round(float(active.get("elapsedSec") or 0.0) + 0.2, 1)
                self._render_capsule()
        except Exception:
            pass
        if self.root.winfo_exists():
            self.root.after(200, self._loop_fast_timer)

    def _loop_metrics(self) -> None:
        try:
            prev_sig = (
                (self.payload.get("selectedConversation") or {}).get("currentContextTokens"),
                (self.payload.get("selectedConversation") or {}).get("latestCacheHitRate"),
                ((self.payload.get("selectedConversation") or {}).get("speedStats") or {}).get("latestTokPerSec"),
                ((self.payload.get("selectedConversation") or {}).get("lastCommand") or {}).get("quotaEquivalentTokens"),
                ((self.payload.get("history") or {}).get("today") or {}).get("quotaEquivalentTokens"),
                (self.payload.get("activeState") or {}).get("isGenerating"),
                (self.payload.get("settings") or {}).get("softLimitTokens"),
                (self.payload.get("settings") or {}).get("topbarStyle"),
            )
            self._reload_metrics(force=False)
            new_sig = (
                (self.payload.get("selectedConversation") or {}).get("currentContextTokens"),
                (self.payload.get("selectedConversation") or {}).get("latestCacheHitRate"),
                ((self.payload.get("selectedConversation") or {}).get("speedStats") or {}).get("latestTokPerSec"),
                ((self.payload.get("selectedConversation") or {}).get("lastCommand") or {}).get("quotaEquivalentTokens"),
                ((self.payload.get("history") or {}).get("today") or {}).get("quotaEquivalentTokens"),
                (self.payload.get("activeState") or {}).get("isGenerating"),
                (self.payload.get("settings") or {}).get("softLimitTokens"),
                (self.payload.get("settings") or {}).get("topbarStyle"),
            )
            if new_sig != prev_sig:
                self._apply_capsule_opacity()
                self._render_capsule()
                self._tick_geometry()
            self._write_heartbeat(force=False)
        except Exception as exc:
            self.last_error = str(exc)
        if self.root.winfo_exists():
            self.root.after(1000, self._loop_metrics)

    def _write_heartbeat(self, force: bool = False) -> None:
        now = time.time()
        if not force and (now - self.last_heartbeat) < 2.0:
            return
        self.last_heartbeat = now
        style = self._active_style()
        try:
            metrics.atomic_write_json(
                self.data_dir / "overlay_status.json",
                {
                    "running": True,
                    "pid": os.getpid(),
                    "heartbeatTs": now,
                    "totalVisibleHwnds": self.total_visible_hwnds,
                    "foundAntigravity": self.agy_hwnd is not None,
                    "isVisible": self.cap_visible,
                    "antigravityHwnd": self.agy_hwnd or 0,
                    "antigravityRect": list(self.agy_rect),
                    "capsuleRect": list(self.cap_rect),
                    "dpi": self.agy_dpi,
                    "activePreset": style.get("preset", "light_slate"),
                    "bgColor": style.get("bgColor", "#f1f5f9"),
                    "lastError": self.last_error,
                },
            )
        except Exception:
            pass

    def _mark_stopped(self) -> None:
        try:
            metrics.atomic_write_json(
                self.data_dir / "overlay_status.json",
                {
                    "running": False,
                    "pid": os.getpid(),
                    "heartbeatTs": time.time(),
                    "totalVisibleHwnds": self.total_visible_hwnds,
                    "foundAntigravity": self.agy_hwnd is not None,
                    "isVisible": False,
                    "lastError": self.last_error,
                },
            )
        except Exception:
            pass

    # Mouse interactions
    def _on_press(self, event: tk.Event) -> None:
        self.dragging = True
        self.drag_moved = False
        self.drag_start_x_root = int(event.x_root)
        self.drag_start_cap_x = self.cap_rect[0]

    def _on_motion(self, event: tk.Event) -> None:
        if not self.dragging:
            return
        dx = int(event.x_root) - self.drag_start_x_root
        if abs(dx) > 4:
            self.drag_moved = True
        if not self.drag_moved:
            return
        min_x, max_x = self.drag_bounds
        if max_x < min_x:
            return
        scale = max(1.0, self.agy_dpi / 96.0)
        new_x = max(min_x, min(max_x, self.drag_start_cap_x + dx))
        self.live_offset_x = round((new_x - min_x) / scale)
        cap_w = self.cap_rect[2] - self.cap_rect[0]
        cap_h = self.cap_rect[3] - self.cap_rect[1]
        self._show_capsule(new_x, self.cap_rect[1], cap_w, cap_h)

    def _on_release(self, _event: tk.Event) -> None:
        if not self.dragging:
            return
        self.dragging = False
        if self.drag_moved and self.live_offset_x is not None:
            metrics.save_settings(self.data_dir, {"topbarOffsetX": int(self.live_offset_x)})
            self.live_offset_x = None
            self._reload_metrics(force=True)
        else:
            if self.pop_visible:
                self._hide_popover()
            else:
                self._show_popover(mode="stats")

    def _on_right_click(self, event: tk.Event) -> None:
        try:
            self.menu.tk_popup(int(event.x_root), int(event.y_root))
        finally:
            self.menu.grab_release()

    def _force_refresh(self) -> None:
        self._reload_metrics(force=True)
        self._apply_capsule_opacity()
        self._render_capsule()
        self._tick_geometry()

    def _reset_position(self) -> None:
        self.live_offset_x = None
        metrics.save_settings(self.data_dir, {"topbarOffsetX": 16})
        self._reload_metrics(force=True)
        self._tick_geometry()

    def _disable_and_exit(self) -> None:
        metrics.save_settings(self.data_dir, {"topbarOverlayEnabled": False})
        self._hide_capsule()
        self._mark_stopped()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    if sys.platform != "win32" or tk is None or user32 is None:
        return
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--data-dir", dest="data_dir", default=None)
    known, _ = parser.parse_known_args()
    data_dir = metrics.resolve_data_dir(known.data_dir)

    settings = metrics.load_settings(data_dir)
    if not settings.get("topbarOverlayEnabled", True):
        return
    if not _acquire_single_instance_mutex():
        return

    app = TopbarOverlayApp(data_dir)
    app.run()


if __name__ == "__main__":
    main()
