"""Core analytics engine for the Context Monitor Antigravity plugin.

Parses native Antigravity `transcript.jsonl` logs and hook timing records using
only the Python 3.10+ standard library.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import time
from typing import Any


DEFAULT_TOPBAR_STYLE: dict[str, Any] = {
    "preset": "light_slate",
    "bgColor": "#f1f5f9",
    "borderColor": "#cbd5e1",
    "showBorder": True,
    "textColor": "#0f172a",
    "mutedColor": "#64748b",
    "dotNormalColor": "#10b981",
    "dotWarnColor": "#f59e0b",
    "dotDangerColor": "#f43f5e",
    "fixedAccentColor": "",
    "showDot": True,
    "showProgressBar": True,
    "shape": "pill",
    "sizeScale": "normal",
    "fontFamily": "Microsoft YaHei UI",
    "opacity": 1.0,
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "inlineBadgeEnabled": True,
    "topbarOverlayEnabled": True,
    "topbarOffsetX": 16,
    "softLimitTokens": 200000,
    "hardLimitTokens": 1048576,
    "topbarStyle": dict(DEFAULT_TOPBAR_STYLE),
}

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_VALID_SHAPES = {"pill", "rounded", "square"}
_VALID_SIZES = {"compact", "normal", "large"}
_VALID_FONTS = {"Microsoft YaHei UI", "Consolas", "Segoe UI"}

_USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
_MENTION_RE = re.compile(r"@\[[^\]]+\]\s*")


def resolve_data_dir(cli_arg: str | None = None) -> Path:
    """Resolve persistent plugin data directory without trusting unexpanded vars."""
    candidates = [
        cli_arg,
        os.environ.get("PLUGIN_DATA"),
        os.environ.get("ANTIGRAVITY_PLUGIN_DATA"),
    ]
    chosen: Path | None = None
    for raw in candidates:
        if raw and isinstance(raw, str):
            val = raw.strip()
            if val and "${" not in val:
                chosen = Path(val).expanduser()
                break
    if chosen is None:
        chosen = Path.home() / ".gemini" / "antigravity" / "plugin_data" / "context-monitor"
    chosen.mkdir(parents=True, exist_ok=True)
    return chosen


def get_brain_root() -> Path:
    """Return the Antigravity conversation brain directory."""
    return Path.home() / ".gemini" / "antigravity" / "brain"


def atomic_write_json(path: Path, data: Any) -> None:
    """Atomically write JSON to disk to prevent concurrent reader corruption."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    tmp_path.write_text(text, encoding="utf-8")
    for _ in range(5):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            time.sleep(0.02)
    # Final attempt
    os.replace(tmp_path, path)


def safe_read_json(path: Path, default: Any) -> Any:
    """Read JSON file gracefully, returning default on missing or corrupt files."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return default


def _sanitize_hex_color(val: Any, fallback: str) -> str:
    """Validate #RRGGBB hex color and protect reserved chroma key #010203."""
    if not isinstance(val, str):
        return fallback
    s = val.strip().lower()
    if not _HEX_COLOR_RE.fullmatch(s):
        return fallback
    if s == "#010203":
        return "#020304"
    return s


def sanitize_topbar_style(raw_style: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize and validate topbarStyle fields onto a clean base dictionary."""
    merged = dict(base if isinstance(base, dict) else DEFAULT_TOPBAR_STYLE)
    if not isinstance(raw_style, dict):
        return merged

    if "preset" in raw_style and isinstance(raw_style["preset"], str) and raw_style["preset"].strip():
        merged["preset"] = raw_style["preset"].strip()[:40]

    for ckey in (
        "bgColor",
        "borderColor",
        "textColor",
        "mutedColor",
        "dotNormalColor",
        "dotWarnColor",
        "dotDangerColor",
    ):
        if ckey in raw_style:
            merged[ckey] = _sanitize_hex_color(raw_style[ckey], str(merged.get(ckey, DEFAULT_TOPBAR_STYLE[ckey])))

    if "fixedAccentColor" in raw_style:
        fa = raw_style["fixedAccentColor"]
        if fa == "" or fa is None:
            merged["fixedAccentColor"] = ""
        elif isinstance(fa, str) and _HEX_COLOR_RE.fullmatch(fa.strip()):
            merged["fixedAccentColor"] = _sanitize_hex_color(fa, "")

    for bkey in ("showBorder", "showDot", "showProgressBar"):
        if bkey in raw_style and raw_style[bkey] is not None:
            merged[bkey] = bool(raw_style[bkey])

    if raw_style.get("shape") in _VALID_SHAPES:
        merged["shape"] = raw_style["shape"]
    if raw_style.get("sizeScale") in _VALID_SIZES:
        merged["sizeScale"] = raw_style["sizeScale"]
    if raw_style.get("fontFamily") in _VALID_FONTS:
        merged["fontFamily"] = raw_style["fontFamily"]

    if "opacity" in raw_style and raw_style["opacity"] is not None:
        try:
            op = float(raw_style["opacity"])
            merged["opacity"] = round(min(1.0, max(0.5, op)), 2)
        except (TypeError, ValueError):
            pass

    return merged


def load_settings(data_dir: Path) -> dict[str, Any]:
    """Load persisted plugin settings merged with defaults."""
    raw = safe_read_json(data_dir / "settings.json", {})
    merged = dict(DEFAULT_SETTINGS)
    merged["topbarStyle"] = dict(DEFAULT_TOPBAR_STYLE)
    if isinstance(raw, dict):
        if "inlineBadgeEnabled" in raw:
            merged["inlineBadgeEnabled"] = bool(raw["inlineBadgeEnabled"])
        if "topbarOverlayEnabled" in raw:
            merged["topbarOverlayEnabled"] = bool(raw["topbarOverlayEnabled"])
        if "topbarOffsetX" in raw:
            try:
                val = int(raw["topbarOffsetX"])
                if -200 <= val <= 2000:
                    merged["topbarOffsetX"] = val
            except (TypeError, ValueError):
                pass
        if "softLimitTokens" in raw:
            try:
                val = int(raw["softLimitTokens"])
                if 10000 <= val <= 1048576:
                    merged["softLimitTokens"] = val
            except (TypeError, ValueError):
                pass
        if "hardLimitTokens" in raw:
            try:
                val = int(raw["hardLimitTokens"])
                if val >= 100000:
                    merged["hardLimitTokens"] = val
            except (TypeError, ValueError):
                pass
        if "topbarStyle" in raw:
            merged["topbarStyle"] = sanitize_topbar_style(raw["topbarStyle"], DEFAULT_TOPBAR_STYLE)
    return merged


def save_settings(data_dir: Path, updates: dict[str, Any]) -> dict[str, Any]:
    """Update and persist plugin settings."""
    current = load_settings(data_dir)
    if "inlineBadgeEnabled" in updates and updates["inlineBadgeEnabled"] is not None:
        current["inlineBadgeEnabled"] = bool(updates["inlineBadgeEnabled"])
    if "topbarOverlayEnabled" in updates and updates["topbarOverlayEnabled"] is not None:
        current["topbarOverlayEnabled"] = bool(updates["topbarOverlayEnabled"])
    if "topbarOffsetX" in updates and updates["topbarOffsetX"] is not None:
        try:
            val = int(updates["topbarOffsetX"])
            if -200 <= val <= 2000:
                current["topbarOffsetX"] = val
        except (TypeError, ValueError):
            pass
    if "softLimitTokens" in updates and updates["softLimitTokens"] is not None:
        try:
            val = int(updates["softLimitTokens"])
            if 10000 <= val <= 1048576:
                current["softLimitTokens"] = val
        except (TypeError, ValueError):
            pass
    if "topbarStyle" in updates and isinstance(updates["topbarStyle"], dict):
        current["topbarStyle"] = sanitize_topbar_style(updates["topbarStyle"], current.get("topbarStyle"))
    atomic_write_json(data_dir / "settings.json", current)
    return current


def load_active_session(data_dir: Path) -> dict[str, Any]:
    """Load current active session state."""
    raw = safe_read_json(data_dir / "active_session.json", {})
    return raw if isinstance(raw, dict) else {}


def save_active_session(data_dir: Path, state: dict[str, Any]) -> None:
    """Persist current active session state."""
    atomic_write_json(data_dir / "active_session.json", state)


def load_active_invocations(data_dir: Path) -> dict[str, Any]:
    """Load in-flight PreInvocation timestamps keyed by conversationId."""
    raw = safe_read_json(data_dir / "active_invocations.json", {})
    return raw if isinstance(raw, dict) else {}


def save_active_invocations(data_dir: Path, state: dict[str, Any]) -> None:
    """Persist in-flight PreInvocation timestamps."""
    atomic_write_json(data_dir / "active_invocations.json", state)


def append_timing(data_dir: Path, record: dict[str, Any]) -> None:
    """Append a timing entry to timings.jsonl."""
    path = data_dir / "timings.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)


def load_timings(data_dir: Path) -> tuple[dict[tuple[str, int], float], list[dict[str, Any]]]:
    """Load recorded hook durations keyed by (conversationId, stepIndex)."""
    timings_map: dict[tuple[str, int], float] = {}
    unmatched: list[dict[str, Any]] = []
    path = data_dir / "timings.jsonl"
    if not path.exists():
        return timings_map, unmatched
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                cid = rec.get("conversationId")
                dur = rec.get("durationSec")
                sidx = rec.get("stepIndex")
                if not cid or not isinstance(dur, (int, float)) or dur <= 0:
                    continue
                if isinstance(sidx, int) and sidx >= 0:
                    timings_map[(cid, sidx)] = float(dur)
                else:
                    unmatched.append(rec)
    except Exception:
        pass
    return timings_map, unmatched


def parse_iso_timestamp(ts: str | None) -> datetime | None:
    """Parse RFC 3339 / ISO-8601 timestamp into timezone-aware local datetime."""
    if not ts or not isinstance(ts, str):
        return None
    try:
        norm = ts.strip()
        if norm.endswith("Z"):
            norm = norm[:-1] + "+00:00"
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is not None:
            return dt.astimezone()
        return dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
    except Exception:
        return None


def extract_conversation_title(first_user_content: str | None, fallback_id: str) -> str:
    """Extract a clean short display title from the first USER_INPUT content."""
    if not first_user_content:
        return fallback_id[:8]
    match = _USER_REQ_RE.search(first_user_content)
    text = match.group(1) if match else first_user_content
    text = _MENTION_RE.sub("", text)
    text = " ".join(text.split()).strip()
    if not text:
        return fallback_id[:8]
    if len(text) > 42:
        return text[:41] + "…"
    return text


def format_tokens_compact(num: int | float) -> str:
    """Format token count concisely (e.g. 850, 38.3k, 1.05M)."""
    val = float(num)
    if val >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if val >= 10_000:
        return f"{val / 1_000:.1f}k"
    if val >= 1_000:
        return f"{val / 1_000:.2f}k"
    return str(int(round(val)))


def read_transcript_rows(transcript_path: Path) -> list[dict[str, Any]]:
    """Read all valid JSON rows from a transcript.jsonl file."""
    rows: list[dict[str, Any]] = []
    if not transcript_path.exists():
        return rows
    try:
        with transcript_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except Exception:
                    continue
    except Exception:
        pass
    return rows


def reconcile_pending_timing(
    data_dir: Path,
    conv_id: str,
    transcript_path: Path | None = None,
) -> int | None:
    """Match any pending timing in active_session.json against transcript_path."""
    active = load_active_session(data_dir)
    pending = active.get("pendingTiming")
    if not isinstance(pending, dict) or pending.get("conversationId") != conv_id:
        return None
    if transcript_path is None:
        raw_tp = pending.get("transcriptPath")
        if raw_tp:
            transcript_path = Path(raw_tp).expanduser()
        else:
            transcript_path = get_brain_root() / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    prev_max = int(pending.get("prevMaxStep", -1))
    rows = read_transcript_rows(transcript_path)
    matched_step: dict[str, Any] | None = None
    for row in rows:
        sidx = row.get("step_index")
        if isinstance(sidx, int) and sidx > prev_max and ("output_tokens" in row or "input_tokens" in row):
            matched_step = row
            break
    if matched_step is None:
        return None
    step_idx = int(matched_step["step_index"])
    dur = float(pending.get("durationSec", 0.0))
    if dur > 0:
        append_timing(
            data_dir,
            {
                "conversationId": conv_id,
                "stepIndex": step_idx,
                "durationSec": round(dur, 4),
                "tPre": pending.get("tPre"),
                "tPost": pending.get("tPost"),
                "outputTokens": int(matched_step.get("output_tokens") or 0),
            },
        )
    active.pop("pendingTiming", None)
    save_active_session(data_dir, active)
    return step_idx


def compute_quota_equivalent_tokens(new_in: int, cache_read: int, out_tok: int) -> int:
    """Compute API-proportional quota-equivalent tokens (1x uncached_in + 0.1x cache_read + 5x output)."""
    return int(round(float(new_in) + 0.1 * float(cache_read) + 5.0 * float(out_tok)))


def parse_conversation_transcript(
    conv_id: str,
    transcript_path: Path,
    timings_map: dict[tuple[str, int], float],
    pending_list: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse exact token, cache, and speed metrics for one conversation."""
    if transcript_path.name == "transcript_full.jsonl":
        compact_tp = transcript_path.parent / "transcript.jsonl"
        if compact_tp.exists():
            transcript_path = compact_tp
    rows = read_transcript_rows(transcript_path)
    title = conv_id[:8]
    for row in rows:
        if row.get("type") == "USER_INPUT" and row.get("content"):
            title = extract_conversation_title(str(row["content"]), conv_id)
            break

    # Build lookup for unmatched timings with prevMaxStep if any
    unmatched_for_conv = [
        rec for rec in (pending_list or []) if rec.get("conversationId") == conv_id
    ]

    model_steps: list[dict[str, Any]] = []
    command_turns: list[dict[str, int]] = []
    current_turn: dict[str, int] | None = None
    sum_new_in = 0
    sum_cache_read = 0
    sum_out = 0
    warm_prompt = 0
    warm_cache = 0
    timed_out = 0
    timed_dur = 0.0
    peak_tps = 0.0
    last_model = "unknown"
    last_dt: datetime | None = None

    for idx, row in enumerate(rows):
        dt = parse_iso_timestamp(row.get("created_at"))
        if dt is not None:
            last_dt = dt
        if row.get("type") == "USER_INPUT":
            if current_turn is None or current_turn["stepCount"] > 0:
                current_turn = {
                    "newInputTokens": 0,
                    "cacheReadTokens": 0,
                    "outputTokens": 0,
                    "stepCount": 0,
                }
                command_turns.append(current_turn)
            continue
        if "input_tokens" not in row and "output_tokens" not in row:
            continue

        step_idx = int(row.get("step_index", idx))
        new_in = int(row.get("input_tokens") or 0)
        cache_read = int(row.get("cache_read_tokens") or 0)
        out_tok = int(row.get("output_tokens") or 0)
        prompt_tok = new_in + cache_read
        ctx_tok = prompt_tok + out_tok
        hit_rate = (cache_read / prompt_tok * 100.0) if prompt_tok > 0 else 0.0
        model_name = str(row.get("model") or last_model)
        last_model = model_name

        # Determine duration: prefer exact hook millisecond record, else fallback to next step timestamp delta
        duration_sec: float | None = timings_map.get((conv_id, step_idx))
        timing_source: str | None = "hook_ms" if duration_sec is not None else None

        if duration_sec is None and unmatched_for_conv:
            for rec in unmatched_for_conv:
                p_prev = rec.get("prevMaxStep")
                if isinstance(p_prev, int) and step_idx > p_prev:
                    duration_sec = float(rec["durationSec"])
                    timing_source = "hook_ms"
                    unmatched_for_conv.remove(rec)
                    break

        if duration_sec is None and dt is not None and idx + 1 < len(rows):
            next_dt = parse_iso_timestamp(rows[idx + 1].get("created_at"))
            if next_dt is not None:
                delta = (next_dt - dt).total_seconds()
                if 0.0 < delta <= 300.0:
                    duration_sec = delta
                    timing_source = "log_sec"

        tok_per_sec: float | None = None
        if duration_sec is not None and duration_sec >= 0.05 and out_tok > 0:
            tok_per_sec = round(out_tok / duration_sec, 1)
            timed_out += out_tok
            timed_dur += duration_sec
            if (
                (timing_source == "hook_ms" or (timing_source == "log_sec" and duration_sec >= 2.0))
                and tok_per_sec > peak_tps
            ):
                peak_tps = tok_per_sec

        if len(model_steps) >= 1:
            warm_prompt += prompt_tok
            warm_cache += cache_read

        sum_new_in += new_in
        sum_cache_read += cache_read
        sum_out += out_tok

        if current_turn is None:
            current_turn = {
                "newInputTokens": 0,
                "cacheReadTokens": 0,
                "outputTokens": 0,
                "stepCount": 0,
            }
            command_turns.append(current_turn)
        current_turn["newInputTokens"] += new_in
        current_turn["cacheReadTokens"] += cache_read
        current_turn["outputTokens"] += out_tok
        current_turn["stepCount"] += 1

        tool_calls = row.get("tool_calls") or []
        model_steps.append(
            {
                "stepIndex": step_idx,
                "timeLocal": dt.strftime("%H:%M:%S") if dt else "--:--:--",
                "dateLocal": dt.strftime("%Y-%m-%d") if dt else "",
                "model": model_name,
                "newInputTokens": new_in,
                "cacheReadTokens": cache_read,
                "promptTokens": prompt_tok,
                "outputTokens": out_tok,
                "contextTokens": ctx_tok,
                "cacheHitRate": round(hit_rate, 1),
                "durationSec": round(duration_sec, 2) if duration_sec is not None else None,
                "tokPerSec": tok_per_sec,
                "timingSource": timing_source,
                "hasToolCalls": bool(tool_calls),
                "toolCount": len(tool_calls) if isinstance(tool_calls, list) else 0,
            }
        )

    total_prompt = sum_new_in + sum_cache_read
    session_hit_rate = round((sum_cache_read / total_prompt * 100.0), 1) if total_prompt > 0 else 0.0
    warm_hit_rate = round((warm_cache / warm_prompt * 100.0), 1) if warm_prompt > 0 else session_hit_rate

    latest = model_steps[-1] if model_steps else None
    avg_tps = round((timed_out / timed_dur), 1) if timed_dur >= 0.05 and timed_out > 0 else None

    non_empty_turns = [t for t in command_turns if t["stepCount"] > 0]
    trailing_unstarted = bool(command_turns and command_turns[-1]["stepCount"] == 0)
    target_turn = (
        non_empty_turns[-1]
        if non_empty_turns
        else {"newInputTokens": 0, "cacheReadTokens": 0, "outputTokens": 0, "stepCount": 0}
    )

    if last_dt is not None:
        updated_iso = last_dt.isoformat()
    elif transcript_path.exists():
        updated_iso = datetime.fromtimestamp(transcript_path.stat().st_mtime).astimezone().isoformat()
    else:
        updated_iso = datetime.now().astimezone().isoformat()

    return {
        "conversationId": conv_id,
        "title": title,
        "updatedAt": updated_iso,
        "model": last_model,
        "currentContextTokens": latest["contextTokens"] if latest else 0,
        "latestStep": latest,
        "latestCacheHitRate": latest["cacheHitRate"] if latest else 0.0,
        "sessionCacheHitRate": session_hit_rate,
        "warmCacheHitRate": warm_hit_rate,
        "sessionTotals": {
            "newInputTokens": sum_new_in,
            "cacheReadTokens": sum_cache_read,
            "promptTokens": total_prompt,
            "outputTokens": sum_out,
            "totalProcessedTokens": total_prompt + sum_out,
            "billableEquivalentTokens": sum_new_in + sum_out,
            "quotaEquivalentTokens": compute_quota_equivalent_tokens(sum_new_in, sum_cache_read, sum_out),
            "stepCount": len(model_steps),
        },
        "lastCommand": {
            "stepCount": target_turn["stepCount"],
            "newInputTokens": target_turn["newInputTokens"],
            "cacheReadTokens": target_turn["cacheReadTokens"],
            "outputTokens": target_turn["outputTokens"],
            "totalProcessedTokens": (
                target_turn["newInputTokens"] + target_turn["cacheReadTokens"] + target_turn["outputTokens"]
            ),
            "billableEquivalentTokens": target_turn["newInputTokens"] + target_turn["outputTokens"],
            "quotaEquivalentTokens": compute_quota_equivalent_tokens(
                target_turn["newInputTokens"],
                target_turn["cacheReadTokens"],
                target_turn["outputTokens"],
            ),
            "trailingUnstarted": trailing_unstarted,
        },
        "speedStats": {
            "latestTokPerSec": latest["tokPerSec"] if latest else None,
            "latestDurationSec": latest["durationSec"] if latest else None,
            "latestTimingSource": latest["timingSource"] if latest else None,
            "avgTokPerSec": avg_tps,
            "peakTokPerSec": round(peak_tps, 1) if peak_tps > 0 else None,
        },
        "steps": model_steps[-40:],
    }


def _summarize_transcript_for_history(conv_id: str, tp: Path) -> dict[str, Any]:
    """Compute lightweight daily & total summary for one transcript file."""
    stat = tp.stat()
    rows = read_transcript_rows(tp)
    title = conv_id[:8]
    for row in rows:
        if row.get("type") == "USER_INPUT" and row.get("content"):
            title = extract_conversation_title(str(row["content"]), conv_id)
            break

    by_day: dict[str, dict[str, int]] = {}
    new_in_total = 0
    cache_total = 0
    out_total = 0
    step_count = 0
    latest_ctx = 0
    last_model = "unknown"
    last_dt: datetime | None = None
    fallback_day = datetime.fromtimestamp(stat.st_mtime).astimezone().strftime("%Y-%m-%d")

    for row in rows:
        dt = parse_iso_timestamp(row.get("created_at"))
        if dt is not None:
            last_dt = dt
        if "input_tokens" not in row and "output_tokens" not in row:
            continue
        new_in = int(row.get("input_tokens") or 0)
        cache_read = int(row.get("cache_read_tokens") or 0)
        out_tok = int(row.get("output_tokens") or 0)
        latest_ctx = new_in + cache_read + out_tok
        if row.get("model"):
            last_model = str(row["model"])

        day_key = dt.strftime("%Y-%m-%d") if dt else fallback_day
        bucket = by_day.setdefault(day_key, {"newInput": 0, "cacheRead": 0, "output": 0, "steps": 0})
        bucket["newInput"] += new_in
        bucket["cacheRead"] += cache_read
        bucket["output"] += out_tok
        bucket["steps"] += 1

        new_in_total += new_in
        cache_total += cache_read
        out_total += out_tok
        step_count += 1

    updated_ts = last_dt.timestamp() if last_dt else stat.st_mtime
    updated_iso = (
        last_dt.isoformat()
        if last_dt
        else datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat()
    )

    return {
        "mtimeNs": stat.st_mtime_ns,
        "size": stat.st_size,
        "conversationId": conv_id,
        "title": title,
        "updatedTs": updated_ts,
        "updatedAt": updated_iso,
        "model": last_model,
        "currentContextTokens": latest_ctx,
        "stepCount": step_count,
        "newInputTokens": new_in_total,
        "cacheReadTokens": cache_total,
        "outputTokens": out_total,
        "byDay": by_day,
    }


def _aggregate_bucket(new_in: int, cache_read: int, out_tok: int, steps: int, convs: int) -> dict[str, Any]:
    prompt = new_in + cache_read
    hit = round((cache_read / prompt * 100.0), 1) if prompt > 0 else 0.0
    return {
        "conversationCount": convs,
        "stepCount": steps,
        "newInputTokens": new_in,
        "cacheReadTokens": cache_read,
        "promptTokens": prompt,
        "outputTokens": out_tok,
        "totalProcessedTokens": prompt + out_tok,
        "billableEquivalentTokens": new_in + out_tok,
        "quotaEquivalentTokens": compute_quota_equivalent_tokens(new_in, cache_read, out_tok),
        "overallCacheHitRate": hit,
    }


def compute_global_history(brain_root: Path, data_dir: Path) -> dict[str, Any]:
    """Incrementally scan all local transcripts and aggregate today/7d/all-time stats."""
    cache_path = data_dir / "history_cache.json"
    raw_cache = safe_read_json(cache_path, {})
    cache: dict[str, dict[str, Any]] = raw_cache if isinstance(raw_cache, dict) else {}
    updated = False

    seen_ids: set[str] = set()
    if brain_root.exists():
        for tp in brain_root.glob("*/.system_generated/logs/transcript.jsonl"):
            conv_id = tp.parent.parent.parent.name
            seen_ids.add(conv_id)
            try:
                st = tp.stat()
            except OSError:
                continue
            cached = cache.get(conv_id)
            if (
                not isinstance(cached, dict)
                or cached.get("mtimeNs") != st.st_mtime_ns
                or cached.get("size") != st.st_size
            ):
                cache[conv_id] = _summarize_transcript_for_history(conv_id, tp)
                updated = True

    stale_ids = [cid for cid in cache if cid not in seen_ids]
    for cid in stale_ids:
        del cache[cid]
        updated = True

    if updated:
        atomic_write_json(cache_path, cache)

    now_local = datetime.now().astimezone()
    today_key = now_local.strftime("%Y-%m-%d")
    last7_keys = {(now_local - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(7)}

    today_acc = [0, 0, 0, 0, 0]  # new_in, cache, out, steps, convs
    l7_acc = [0, 0, 0, 0, 0]
    all_acc = [0, 0, 0, 0, 0]

    recent_list: list[dict[str, Any]] = []
    for entry in cache.values():
        if not isinstance(entry, dict):
            continue
        all_acc[0] += int(entry.get("newInputTokens", 0))
        all_acc[1] += int(entry.get("cacheReadTokens", 0))
        all_acc[2] += int(entry.get("outputTokens", 0))
        all_acc[3] += int(entry.get("stepCount", 0))
        if int(entry.get("stepCount", 0)) > 0:
            all_acc[4] += 1

        by_day = entry.get("byDay") or {}
        if today_key in by_day:
            d = by_day[today_key]
            today_acc[0] += int(d.get("newInput", 0))
            today_acc[1] += int(d.get("cacheRead", 0))
            today_acc[2] += int(d.get("output", 0))
            today_acc[3] += int(d.get("steps", 0))
            today_acc[4] += 1

        conv_in_7d = False
        for day_k, d in by_day.items():
            if day_k in last7_keys:
                conv_in_7d = True
                l7_acc[0] += int(d.get("newInput", 0))
                l7_acc[1] += int(d.get("cacheRead", 0))
                l7_acc[2] += int(d.get("output", 0))
                l7_acc[3] += int(d.get("steps", 0))
        if conv_in_7d:
            l7_acc[4] += 1

        recent_list.append(
            {
                "conversationId": entry.get("conversationId", ""),
                "title": entry.get("title", ""),
                "updatedTs": float(entry.get("updatedTs", 0.0)),
                "updatedAt": entry.get("updatedAt", ""),
                "model": entry.get("model", "unknown"),
                "currentContextTokens": int(entry.get("currentContextTokens", 0)),
                "stepCount": int(entry.get("stepCount", 0)),
            }
        )

    recent_list.sort(key=lambda x: x["updatedTs"], reverse=True)
    for item in recent_list:
        item.pop("updatedTs", None)

    return {
        "today": _aggregate_bucket(*today_acc),
        "last7Days": _aggregate_bucket(*l7_acc),
        "allTime": _aggregate_bucket(*all_acc),
        "recentConversations": recent_list[:30],
    }


def build_dashboard_payload(
    data_dir: Path,
    requested_conv_id: str | None = None,
    auto_follow: bool = True,
) -> dict[str, Any]:
    """Build complete dashboard payload (< 100 KB) for MCP tools and UI polling."""
    brain_root = get_brain_root()
    settings = load_settings(data_dir)
    active = load_active_session(data_dir)
    history_info = compute_global_history(brain_root, data_dir)
    recent_convs = history_info.pop("recentConversations", [])

    # Determine target conversation ID
    target_id: str | None = None
    if requested_conv_id and not auto_follow:
        tp = brain_root / requested_conv_id / ".system_generated" / "logs" / "transcript.jsonl"
        if tp.exists():
            target_id = requested_conv_id

    if target_id is None and auto_follow:
        active_cid = active.get("conversationId")
        active_upd = float(active.get("updatedAt") or 0.0)
        if active_cid and (time.time() - active_upd) < 1800:
            tp = brain_root / str(active_cid) / ".system_generated" / "logs" / "transcript.jsonl"
            if tp.exists():
                target_id = str(active_cid)

    if target_id is None and requested_conv_id:
        tp = brain_root / requested_conv_id / ".system_generated" / "logs" / "transcript.jsonl"
        if tp.exists():
            target_id = requested_conv_id

    if target_id is None and recent_convs:
        target_id = recent_convs[0]["conversationId"]

    if target_id:
        reconcile_pending_timing(data_dir, target_id)

    timings_map, unmatched = load_timings(data_dir)

    if target_id:
        tp = brain_root / target_id / ".system_generated" / "logs" / "transcript.jsonl"
        selected_conv = parse_conversation_transcript(target_id, tp, timings_map, unmatched)
    else:
        selected_conv = {
            "conversationId": "",
            "title": "暂无会话日志",
            "updatedAt": datetime.now().astimezone().isoformat(),
            "model": "unknown",
            "currentContextTokens": 0,
            "latestStep": None,
            "latestCacheHitRate": 0.0,
            "sessionCacheHitRate": 0.0,
            "warmCacheHitRate": 0.0,
            "sessionTotals": {
                "newInputTokens": 0,
                "cacheReadTokens": 0,
                "promptTokens": 0,
                "outputTokens": 0,
                "totalProcessedTokens": 0,
                "billableEquivalentTokens": 0,
                "quotaEquivalentTokens": 0,
                "stepCount": 0,
            },
            "lastCommand": {
                "stepCount": 0,
                "newInputTokens": 0,
                "cacheReadTokens": 0,
                "outputTokens": 0,
                "totalProcessedTokens": 0,
                "billableEquivalentTokens": 0,
                "quotaEquivalentTokens": 0,
                "trailingUnstarted": False,
            },
            "speedStats": {
                "latestTokPerSec": None,
                "latestDurationSec": None,
                "latestTimingSource": None,
                "avgTokPerSec": None,
                "peakTokPerSec": None,
            },
            "steps": [],
        }

    now = time.time()
    started_at = float(active.get("startedAt") or 0.0)
    is_gen = bool(
        active.get("isGenerating")
        and active.get("conversationId") == selected_conv["conversationId"]
        and 0 <= (now - started_at) < 600
    )
    if isinstance(selected_conv.get("lastCommand"), dict):
        lc = selected_conv["lastCommand"]
        lc["isCurrentRunning"] = bool(
            is_gen and not lc.get("trailingUnstarted", False) and int(lc.get("stepCount") or 0) > 0
        )

    return {
        "selectedConversation": selected_conv,
        "recentConversations": recent_convs,
        "history": history_info,
        "activeState": {
            "conversationId": active.get("conversationId", ""),
            "isGenerating": is_gen,
            "elapsedSec": round(max(0.0, now - started_at), 1) if is_gen else 0.0,
            "modelName": active.get("modelName", ""),
        },
        "settings": settings,
        "overlayStatus": safe_read_json(data_dir / "overlay_status.json", {}),
        "autoFollow": auto_follow,
        "serverTime": datetime.now().astimezone().strftime("%H:%M:%S"),
    }
