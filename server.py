"""Pure-Python stdlib stdio MCP server for Context Monitor."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import metrics  # noqa: E402
import overlay_launcher  # noqa: E402

_LAST_OVERLAY_CHECK = 0.0


APP_URI = "ui://context-monitor/dashboard.html"
APP_MIME = "text/html;profile=mcp-app"


TOOLS_DEF: list[dict[str, Any]] = [
    {
        "name": "open_context_monitor",
        "title": "Context Monitor",
        "description": (
            "打开或刷新实时上下文监控面板（Aux Pane / 全屏），展示精确上下文窗口占用、"
            "缓存命中率、历史累计 Token 消耗和每步平均生成速度（tok/s）。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {
                    "type": "string",
                    "description": "可选：指定要查看的会话 ID；留空则自动跟随最新活跃会话。",
                }
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "resourceUri": APP_URI,
                "visibility": ["model", "app"],
            },
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Context Monitor"},
                    {"type": "global", "title": "Context Monitor"},
                ]
            },
        },
    },
    {
        "name": "poll_context_metrics",
        "title": "Poll Context Metrics",
        "description": "App-only tool for polling live session & global history metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {"type": "string"},
                "autoFollowActive": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "visibility": ["app"],
            }
        },
    },
    {
        "name": "update_monitor_settings",
        "title": "Update Monitor Settings",
        "description": "App-only tool for toggling inline per-turn status bar, top-bar overlay capsule, and soft limit threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inlineBadgeEnabled": {"type": "boolean"},
                "topbarOverlayEnabled": {"type": "boolean"},
                "topbarOffsetX": {"type": "integer"},
                "topbarStyle": {"type": "object"},
                "softLimitTokens": {"type": "integer"},
                "conversationId": {"type": "string"},
                "autoFollowActive": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {
                "visibility": ["app"],
            }
        },
    },
]


def _format_summary_text(payload: dict[str, Any]) -> str:
    conv = payload.get("selectedConversation") or {}
    totals = conv.get("sessionTotals") or {}
    last_cmd = conv.get("lastCommand") or {}
    spd = conv.get("speedStats") or {}
    hist = payload.get("history") or {}
    today = hist.get("today") or {}
    all_time = hist.get("allTime") or {}

    ctx_fmt = metrics.format_tokens_compact(conv.get("currentContextTokens") or 0)
    latest_hit = float(conv.get("latestCacheHitRate") or 0.0)
    sess_hit = float(conv.get("sessionCacheHitRate") or 0.0)
    tps = spd.get("latestTokPerSec")
    tps_str = f"{float(tps):.1f} tok/s" if tps is not None else "暂无计时"
    cmd_equiv_fmt = metrics.format_tokens_compact(last_cmd.get("quotaEquivalentTokens") or 0)
    sess_equiv_fmt = metrics.format_tokens_compact(totals.get("quotaEquivalentTokens") or 0)
    today_equiv_fmt = metrics.format_tokens_compact(today.get("quotaEquivalentTokens") or 0)
    all_equiv_fmt = metrics.format_tokens_compact(all_time.get("quotaEquivalentTokens") or 0)

    return (
        f"Context Monitor 已更新（会话：{conv.get('title', '-')}"
        f"，模型：{conv.get('model', '-')}"
        f"）。当前上下文：{ctx_fmt}；最新缓存命中率：{latest_hit:.1f}%（会话均 {sess_hit:.1f}%）；"
        f"最新步速度：{tps_str}；上条指令等效：{cmd_equiv_fmt}；会话等效：{sess_equiv_fmt}；"
        f"今日等效：{today_equiv_fmt}；历史总等效：{all_equiv_fmt}。"
    )


def _maybe_ensure_overlay(data_dir: Path, force: bool = False) -> None:
    global _LAST_OVERLAY_CHECK
    now = time.time()
    if not force and (now - _LAST_OVERLAY_CHECK) < 5.0:
        return
    _LAST_OVERLAY_CHECK = now
    try:
        overlay_launcher.ensure_overlay_running(data_dir)
    except Exception as exc:
        sys.stderr.write(f"[context-monitor] overlay check error: {exc}\n")
        sys.stderr.flush()


def _handle_tool_call(name: str, args: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    req_cid = args.get("conversationId")
    if isinstance(req_cid, str):
        req_cid = req_cid.strip() or None
    else:
        req_cid = None

    if name == "open_context_monitor":
        _maybe_ensure_overlay(data_dir, force=True)
        auto_follow = not bool(req_cid)
        payload = metrics.build_dashboard_payload(data_dir, req_cid, auto_follow=auto_follow)
        return {
            "content": [{"type": "text", "text": _format_summary_text(payload)}],
            "structuredContent": payload,
            "isError": False,
        }

    if name == "poll_context_metrics":
        _maybe_ensure_overlay(data_dir, force=False)
        auto_follow = bool(args.get("autoFollowActive", True))
        payload = metrics.build_dashboard_payload(data_dir, req_cid, auto_follow=auto_follow)
        return {
            "content": [{"type": "text", "text": "ok"}],
            "structuredContent": payload,
            "isError": False,
        }

    if name == "update_monitor_settings":
        updates: dict[str, Any] = {}
        if "inlineBadgeEnabled" in args:
            updates["inlineBadgeEnabled"] = args["inlineBadgeEnabled"]
        if "topbarOverlayEnabled" in args:
            updates["topbarOverlayEnabled"] = args["topbarOverlayEnabled"]
        if "topbarOffsetX" in args:
            updates["topbarOffsetX"] = args["topbarOffsetX"]
        if "topbarStyle" in args:
            updates["topbarStyle"] = args["topbarStyle"]
        if "softLimitTokens" in args:
            updates["softLimitTokens"] = args["softLimitTokens"]
        new_settings = metrics.save_settings(data_dir, updates)
        if new_settings.get("topbarOverlayEnabled", True):
            _maybe_ensure_overlay(data_dir, force=True)
        auto_follow = bool(args.get("autoFollowActive", True))
        payload = metrics.build_dashboard_payload(data_dir, req_cid, auto_follow=auto_follow)
        return {
            "content": [{"type": "text", "text": "settings updated"}],
            "structuredContent": payload,
            "isError": False,
        }

    return {
        "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
        "isError": True,
    }


def _send_response(msg_id: Any, result: Any = None, error: dict[str, Any] | None = None) -> None:
    resp: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        resp["error"] = error
    else:
        resp["result"] = result
    sys.stdout.write(json.dumps(resp, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _handle_request(msg: dict[str, Any], data_dir: Path) -> None:
    msg_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    # Notifications have no id; never write a response to stdout
    if "id" not in msg or msg_id is None:
        return

    if method == "initialize":
        proto = params.get("protocolVersion") or "2025-03-26"
        _send_response(
            msg_id,
            {
                "protocolVersion": proto,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {
                    "name": "context-monitor",
                    "version": "1.0.0",
                },
            },
        )
        return

    if method == "ping":
        _send_response(msg_id, {})
        return

    if method == "resources/list":
        _send_response(
            msg_id,
            {
                "resources": [
                    {
                        "uri": APP_URI,
                        "name": "Context Monitor Dashboard",
                        "description": "实时上下文占用、缓存命中率、历史累计消耗与每步平均生成速度面板",
                        "mimeType": APP_MIME,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        )
        return

    if method == "resources/read":
        uri = params.get("uri")
        if uri != APP_URI:
            _send_response(msg_id, error={"code": -32002, "message": f"Resource not found: {uri}"})
            return
        html_path = _HERE / "dashboard.html"
        if not html_path.exists():
            _send_response(msg_id, error={"code": -32603, "message": "dashboard.html missing"})
            return
        html_text = html_path.read_text(encoding="utf-8")
        _send_response(
            msg_id,
            {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": APP_MIME,
                        "text": html_text,
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            },
        )
        return

    if method == "resources/templates/list":
        _send_response(msg_id, {"resourceTemplates": []})
        return

    if method == "prompts/list":
        _send_response(msg_id, {"prompts": []})
        return

    if method == "tools/list":
        _send_response(msg_id, {"tools": TOOLS_DEF})
        return

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        res = _handle_tool_call(tool_name, args, data_dir)
        _send_response(msg_id, res)
        return

    _send_response(msg_id, error={"code": -32601, "message": f"Method not found: {method}"})


def main() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--data-dir", dest="data_dir", default=None)
    known, _ = parser.parse_known_args()
    data_dir = metrics.resolve_data_dir(known.data_dir)
    _maybe_ensure_overlay(data_dir, force=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg_id = None
        try:
            msg = json.loads(line)
            if isinstance(msg, dict):
                msg_id = msg.get("id")
                _handle_request(msg, data_dir)
        except Exception as exc:
            sys.stderr.write(f"[context-monitor] request error: {exc}\n")
            sys.stderr.flush()
            if msg_id is not None:
                _send_response(msg_id, error={"code": -32603, "message": str(exc)})


if __name__ == "__main__":
    main()
