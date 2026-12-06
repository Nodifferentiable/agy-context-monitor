"""Antigravity lifecycle hook runner for Context Monitor.

Handles PreInvocation, PostInvocation, and Stop events to record millisecond
model invocation durations and optionally inject a zero-token user_markdown
status bar at the end of final turn replies.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from typing import Any

# Ensure sibling module metrics.py is importable regardless of cwd
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import metrics  # noqa: E402
try:
    import overlay_launcher  # noqa: E402
except Exception:
    overlay_launcher = None  # type: ignore[assignment]


def _resolve_transcript_path(payload: dict[str, Any], conv_id: str) -> Path:
    raw_tp = payload.get("transcriptPath")
    if isinstance(raw_tp, str) and raw_tp.strip():
        tp = Path(os.path.expanduser(raw_tp.strip()))
        if tp.name == "transcript_full.jsonl":
            compact_tp = tp.parent / "transcript.jsonl"
            if compact_tp.exists():
                return compact_tp
        return tp
    return metrics.get_brain_root() / conv_id / ".system_generated" / "logs" / "transcript.jsonl"


def _max_step_index(transcript_path: Path) -> int:
    rows = metrics.read_transcript_rows(transcript_path)
    max_idx = -1
    for row in rows:
        sidx = row.get("step_index")
        if isinstance(sidx, int) and sidx > max_idx:
            max_idx = sidx
    return max_idx


def _find_new_model_step(
    transcript_path: Path,
    prev_max_step: int,
    prev_line_count: int | None = None,
) -> dict[str, Any] | None:
    rows = metrics.read_transcript_rows(transcript_path)
    if prev_line_count is not None and prev_line_count >= 0 and len(rows) > prev_line_count:
        for row in reversed(rows[prev_line_count:]):
            if "output_tokens" in row or "input_tokens" in row:
                return row
    for row in reversed(rows):
        sidx = row.get("step_index")
        if (
            isinstance(sidx, int)
            and sidx > prev_max_step
            and ("output_tokens" in row or "input_tokens" in row)
        ):
            return row
    return None


def _handle_pre_invocation(payload: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "")
    if not conv_id:
        return {}
    tp = _resolve_transcript_path(payload, conv_id)
    now = time.time()
    inv_num = payload.get("invocationNum", 0)
    model_name = str(payload.get("modelName") or "")
    rows = metrics.read_transcript_rows(tp)
    prev_max = -1
    for row in rows:
        sidx = row.get("step_index")
        if isinstance(sidx, int) and sidx > prev_max:
            prev_max = sidx

    invocations = metrics.load_active_invocations(data_dir)
    invocations[conv_id] = {
        "tPre": now,
        "invocationNum": inv_num,
        "prevMaxStep": prev_max,
        "prevLineCount": len(rows),
        "transcriptPath": str(tp),
        "modelName": model_name,
    }
    metrics.save_active_invocations(data_dir, invocations)

    active = metrics.load_active_session(data_dir)
    active.update(
        {
            "conversationId": conv_id,
            "isGenerating": True,
            "startedAt": now,
            "updatedAt": now,
            "modelName": model_name,
        }
    )
    metrics.save_active_session(data_dir, active)
    return {}


def _format_inline_badge(
    parsed: dict[str, Any],
    duration_s: float,
    soft_limit: int,
    hard_limit: int,
    today_equiv: int | None = None,
) -> str:
    ctx_tok = int(parsed.get("currentContextTokens") or 0)
    ctx_fmt = metrics.format_tokens_compact(ctx_tok)
    hard_fmt = metrics.format_tokens_compact(hard_limit)
    pct = (ctx_tok / hard_limit * 100.0) if hard_limit > 0 else 0.0

    latest = parsed.get("latestStep") or {}
    out_tok = int(latest.get("outputTokens") or 0)
    step_cache = float(parsed.get("latestCacheHitRate") or 0.0)
    tps = (out_tok / duration_s) if (duration_s >= 0.05 and out_tok > 0) else 0.0

    last_cmd = parsed.get("lastCommand") or {}
    cmd_equiv_fmt = metrics.format_tokens_compact(last_cmd.get("quotaEquivalentTokens") or 0)
    totals = parsed.get("sessionTotals") or {}
    today_val = today_equiv if today_equiv is not None else (totals.get("quotaEquivalentTokens") or 0)
    today_equiv_fmt = metrics.format_tokens_compact(today_val)

    warn_suffix = ""
    if soft_limit > 0 and ctx_tok >= int(soft_limit * 0.8):
        warn_suffix = f" · ⚠️ 已达 {metrics.format_tokens_compact(soft_limit)} 提醒线附近，建议 `/compact`"

    return (
        f"📊 **上下文** `{ctx_fmt} / {hard_fmt} ({pct:.1f}%)`"
        f" · **缓存** `{step_cache:.1f}%`"
        f" · **速度** `{tps:.1f} tok/s`"
        f" · **上条等效** `{cmd_equiv_fmt}`"
        f" · **今日等效** `{today_equiv_fmt}`"
        f"{warn_suffix}"
    )


def _handle_post_invocation(payload: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "")
    if not conv_id:
        return {}
    tp = _resolve_transcript_path(payload, conv_id)
    t_post = time.time()

    invocations = metrics.load_active_invocations(data_dir)
    inv_rec = invocations.pop(conv_id, None)
    if inv_rec is not None:
        metrics.save_active_invocations(data_dir, invocations)

    if isinstance(inv_rec, dict) and isinstance(inv_rec.get("tPre"), (int, float)):
        t_pre = float(inv_rec["tPre"])
        prev_max = int(inv_rec.get("prevMaxStep", -1))
        prev_lines = inv_rec.get("prevLineCount")
        prev_line_count = int(prev_lines) if isinstance(prev_lines, int) else None
    else:
        t_pre = t_post - 0.5
        prev_max = _max_step_index(tp) - 1
        prev_line_count = None

    duration_s = max(0.05, t_post - t_pre)

    # Poll briefly in case transcript.jsonl flush lags slightly behind PostInvocation
    step: dict[str, Any] | None = None
    for delay in (0.0, 0.035, 0.035):
        if delay > 0:
            time.sleep(delay)
        step = _find_new_model_step(tp, prev_max, prev_line_count=prev_line_count)
        if step is not None:
            break

    active = metrics.load_active_session(data_dir)
    active["conversationId"] = conv_id
    active["updatedAt"] = t_post

    if step is not None:
        step_idx = int(step.get("step_index", -1))
        out_tok = int(step.get("output_tokens") or 0)
        if step_idx >= 0:
            metrics.append_timing(
                data_dir,
                {
                    "conversationId": conv_id,
                    "stepIndex": step_idx,
                    "durationSec": round(duration_s, 4),
                    "tPre": t_pre,
                    "tPost": t_post,
                    "outputTokens": out_tok,
                },
            )
        has_tools = bool(step.get("tool_calls"))
        active["isGenerating"] = has_tools
        settings = metrics.load_settings(data_dir)
        step_key = f"{conv_id}:{step_idx}"
        should_inject = (
            bool(settings.get("inlineBadgeEnabled", True))
            and not has_tools
            and step_idx >= 0
            and active.get("lastInjectedStepKey") != step_key
        )
        if should_inject:
            active["lastInjectedStepKey"] = step_key
            metrics.save_active_session(data_dir, active)
            timings_map, unmatched = metrics.load_timings(data_dir)
            parsed = metrics.parse_conversation_transcript(conv_id, tp, timings_map, unmatched)
            today_equiv: int | None = None
            try:
                hist = metrics.compute_global_history(metrics.get_brain_root(), data_dir)
                today_equiv = int((hist.get("today") or {}).get("quotaEquivalentTokens") or 0)
            except Exception:
                today_equiv = None
            badge = _format_inline_badge(
                parsed,
                duration_s,
                int(settings.get("softLimitTokens", 200000)),
                int(settings.get("hardLimitTokens", 1048576)),
                today_equiv=today_equiv,
            )
            return {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": "",
                            "metadata": {
                                "user_markdown": badge,
                            },
                        }
                    }
                ],
                "terminationBehavior": "",
            }
        metrics.save_active_session(data_dir, active)
        return {}

    # Transcript not flushed yet; store pending timing for Stop / metrics reconciliation
    active["pendingTiming"] = {
        "conversationId": conv_id,
        "prevMaxStep": prev_max,
        "durationSec": round(duration_s, 4),
        "tPre": t_pre,
        "tPost": t_post,
        "transcriptPath": str(tp),
    }
    metrics.save_active_session(data_dir, active)
    return {}


def _handle_stop(payload: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    conv_id = str(payload.get("conversationId") or "")
    if conv_id:
        tp = _resolve_transcript_path(payload, conv_id)
        metrics.reconcile_pending_timing(data_dir, conv_id, tp)
        active = metrics.load_active_session(data_dir)
        if active.get("conversationId") == conv_id:
            active["isGenerating"] = False
            active["updatedAt"] = time.time()
            metrics.save_active_session(data_dir, active)
    return {"decision": "allow"}


def main() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    event_name = ""
    try:
        raw_in = sys.stdin.read()
        payload = json.loads(raw_in) if raw_in.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        event_name = str(payload.get("hookEventName") or "")
        data_dir = metrics.resolve_data_dir()

        if event_name == "PreInvocation":
            out = _handle_pre_invocation(payload, data_dir)
        elif event_name == "PostInvocation":
            out = _handle_post_invocation(payload, data_dir)
        elif event_name == "Stop":
            out = _handle_stop(payload, data_dir)
        else:
            out = {}
        try:
            if overlay_launcher is not None:
                overlay_launcher.ensure_overlay_running(data_dir)
        except Exception:
            pass
    except Exception:
        out = {"decision": "allow"} if event_name == "Stop" else {}

    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
