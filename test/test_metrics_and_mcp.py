"""Offline unit and integration tests for Context Monitor."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hooks_runner  # noqa: E402
import metrics  # noqa: E402
import overlay_launcher  # noqa: E402


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    path.write_text(text, encoding="utf-8")


class TestMetricsEngine(unittest.TestCase):
    def test_quota_equivalent_tokens_math(self) -> None:
        # 1 * new_in + 0.1 * cache_read + 5 * out_tok
        self.assertEqual(metrics.compute_quota_equivalent_tokens(1000, 10000, 200), 3000)
        self.assertEqual(metrics.compute_quota_equivalent_tokens(0, 0, 0), 0)
        self.assertEqual(metrics.compute_quota_equivalent_tokens(250, 505, 40), 500)

    def test_parse_transcript_cache_speed_and_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp) / "transcript.jsonl"
            conv_id = "conv-test-001"
            rows = [
                {
                    "type": "USER_INPUT",
                    "content": "<USER_REQUEST>\nInspect project architecture\n</USER_REQUEST>",
                    "created_at": "2026-12-06T10:00:00+08:00",
                },
                {
                    "step_index": 0,
                    "model": "gemini-3-pro",
                    "input_tokens": 1000,
                    "cache_read_tokens": 0,
                    "output_tokens": 100,
                    "tool_calls": [{"name": "read_file"}],
                    "created_at": "2026-12-06T10:00:00+08:00",
                },
                {
                    "step_index": 1,
                    "model": "gemini-3-pro",
                    "input_tokens": 500,
                    "cache_read_tokens": 1500,
                    "output_tokens": 200,
                    "created_at": "2026-12-06T10:00:04+08:00",
                },
                {
                    "type": "USER_INPUT",
                    "content": "Summarize metrics",
                    "created_at": "2026-12-06T10:00:08+08:00",
                },
                {
                    "step_index": 2,
                    "model": "gemini-3-pro",
                    "input_tokens": 200,
                    "cache_read_tokens": 2800,
                    "output_tokens": 300,
                    "created_at": "2026-12-06T10:00:10+08:00",
                },
            ]
            _write_jsonl(tp, rows)

            # Hook ms timing for step 2: 300 tokens / 2.0s = 150.0 tok/s
            # Step 0 falls back to log_sec delta (4.0s -> 100 / 4.0 = 25.0 tok/s)
            timings_map = {(conv_id, 2): 2.0}
            parsed = metrics.parse_conversation_transcript(conv_id, tp, timings_map)

            self.assertEqual(parsed["title"], "Inspect project architecture")
            self.assertEqual(parsed["currentContextTokens"], 3300)
            self.assertEqual(parsed["latestCacheHitRate"], 93.3)
            self.assertEqual(parsed["sessionCacheHitRate"], 71.7)
            self.assertEqual(parsed["warmCacheHitRate"], 86.0)
            self.assertEqual(parsed["sessionTotals"]["quotaEquivalentTokens"], 5130)
            self.assertEqual(parsed["lastCommand"]["stepCount"], 1)
            self.assertEqual(parsed["lastCommand"]["quotaEquivalentTokens"], 1980)
            self.assertEqual(parsed["speedStats"]["latestTokPerSec"], 150.0)
            self.assertEqual(parsed["speedStats"]["latestTimingSource"], "hook_ms")
            self.assertEqual(parsed["steps"][0]["timingSource"], "log_sec")
            self.assertEqual(parsed["steps"][0]["tokPerSec"], 25.0)

    def test_global_history_and_settings_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain_root = root / "brain"
            data_dir = root / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            now_iso = datetime.now().astimezone().isoformat()
            tp = brain_root / "conv-today" / ".system_generated" / "logs" / "transcript.jsonl"
            _write_jsonl(
                tp,
                [
                    {"type": "USER_INPUT", "content": "Hello", "created_at": now_iso},
                    {
                        "step_index": 0,
                        "model": "gemini-3-flash",
                        "input_tokens": 400,
                        "cache_read_tokens": 1600,
                        "output_tokens": 100,
                        "created_at": now_iso,
                    },
                ],
            )

            hist = metrics.compute_global_history(brain_root, data_dir)
            self.assertEqual(hist["today"]["conversationCount"], 1)
            self.assertEqual(hist["today"]["stepCount"], 1)
            self.assertEqual(hist["today"]["quotaEquivalentTokens"], 1060)
            self.assertEqual(hist["allTime"]["overallCacheHitRate"], 80.0)

            saved = metrics.save_settings(
                data_dir,
                {
                    "inlineBadgeEnabled": False,
                    "topbarOverlayEnabled": False,
                    "topbarOffsetX": 88,
                    "softLimitTokens": 500000,
                    "topbarStyle": {"preset": "dark_slate", "bgColor": "#010203", "opacity": 0.9},
                },
            )
            self.assertFalse(saved["inlineBadgeEnabled"])
            self.assertFalse(saved["topbarOverlayEnabled"])
            self.assertEqual(saved["topbarOffsetX"], 88)
            self.assertEqual(saved["softLimitTokens"], 500000)
            # Chroma key #010203 must be remapped to #020304
            self.assertEqual(saved["topbarStyle"]["bgColor"], "#020304")
            loaded = metrics.load_settings(data_dir)
            self.assertEqual(loaded["topbarOffsetX"], 88)


class TestHooksRunner(unittest.TestCase):
    def test_format_inline_badge_and_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            metrics.save_settings(data_dir, {"topbarOverlayEnabled": False, "softLimitTokens": 200000})

            conv_id = "conv-hook-001"
            tp = root / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            _write_jsonl(
                tp,
                [
                    {"type": "USER_INPUT", "content": "Run checks", "created_at": datetime.now(timezone.utc).isoformat()},
                ],
            )

            pre_res = hooks_runner._handle_pre_invocation(
                {
                    "hookEventName": "PreInvocation",
                    "conversationId": conv_id,
                    "transcriptPath": str(tp),
                    "modelName": "gemini-3-pro",
                },
                data_dir,
            )
            self.assertEqual(pre_res, {})
            self.assertTrue(metrics.load_active_session(data_dir).get("isGenerating"))

            with tp.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "step_index": 1,
                            "model": "gemini-3-pro",
                            "input_tokens": 50000,
                            "cache_read_tokens": 130000,
                            "output_tokens": 500,
                            "created_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                    + "\n"
                )

            with mock.patch.object(metrics, "get_brain_root", return_value=root / "brain"):
                post_res = hooks_runner._handle_post_invocation(
                    {
                        "hookEventName": "PostInvocation",
                        "conversationId": conv_id,
                        "transcriptPath": str(tp),
                    },
                    data_dir,
                )

            inject = post_res.get("injectSteps", [])
            self.assertEqual(len(inject), 1)
            sys_msg = inject[0]["systemMessage"]
            self.assertEqual(sys_msg["systemMessage"], "")
            md = sys_msg["metadata"]["user_markdown"]
            self.assertIn("/compact", md)
            self.assertIn("tok/s", md)

            timings_map, _ = metrics.load_timings(data_dir)
            self.assertIn((conv_id, 1), timings_map)

            stop_res = hooks_runner._handle_stop(
                {"hookEventName": "Stop", "conversationId": conv_id, "transcriptPath": str(tp)},
                data_dir,
            )
            self.assertEqual(stop_res, {"decision": "allow"})
            self.assertFalse(metrics.load_active_session(data_dir).get("isGenerating"))

    def test_overlay_launcher_non_windows_guard(self) -> None:
        with mock.patch.object(overlay_launcher.sys, "platform", "linux"):
            res = overlay_launcher.ensure_overlay_running()
            self.assertEqual(res, {"launched": False, "reason": "windows_only"})


class TestMcpServerAndSetup(unittest.TestCase):
    def test_mcp_server_jsonrpc_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "plugin_data"
            data_dir.mkdir(parents=True, exist_ok=True)
            # Disable topbar spawn during headless automated test
            metrics.save_settings(data_dir, {"topbarOverlayEnabled": False})

            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "resources/read",
                    "params": {"uri": "ui://context-monitor/dashboard.html"},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "update_monitor_settings",
                        "arguments": {"softLimitTokens": 500000, "topbarOffsetX": 42},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "open_context_monitor", "arguments": {}},
                },
            ]
            stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"

            proc = subprocess.run(
                [sys.executable, "-X", "utf8", "-u", str(ROOT / "server.py"), f"--data-dir={data_dir}"],
                input=stdin_payload,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")

            lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
            # 7 requests with id; notification must produce no response
            self.assertEqual(len(lines), 7, f"Unexpected lines: {lines}")
            by_id = {json.loads(ln)["id"]: json.loads(ln) for ln in lines}

            self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "context-monitor")
            self.assertEqual(by_id[2]["result"], {})
            tool_names = [t["name"] for t in by_id[3]["result"]["tools"]]
            self.assertIn("open_context_monitor", tool_names)
            self.assertIn("poll_context_metrics", tool_names)
            self.assertIn("update_monitor_settings", tool_names)

            res_list = by_id[4]["result"]["resources"]
            self.assertEqual(res_list[0]["uri"], "ui://context-monitor/dashboard.html")
            html_content = by_id[5]["result"]["contents"][0]["text"]
            self.assertIn("<!DOCTYPE html>", html_content)
            self.assertIn("__MCP_EXT_APPS__", html_content)

            self.assertFalse(by_id[6]["result"]["isError"])
            self.assertEqual(by_id[6]["result"]["structuredContent"]["settings"]["softLimitTokens"], 500000)
            self.assertEqual(metrics.load_settings(data_dir)["topbarOffsetX"], 42)
            self.assertFalse(by_id[7]["result"]["isError"])
            self.assertIn("structuredContent", by_id[7]["result"])

    def test_setup_local_isolated_install_doctor_upgrade_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            target_dir = tmp_root / "installed-context-monitor"
            data_dir = tmp_root / "plugin-data"
            project_dir = tmp_root / "workspace"
            project_dir.mkdir(parents=True, exist_ok=True)
            data_dir.mkdir(parents=True, exist_ok=True)

            # Seed user settings to verify preservation across install/upgrade
            metrics.save_settings(
                data_dir,
                {
                    "topbarOverlayEnabled": False,
                    "topbarOffsetX": 99,
                    "topbarStyle": {"preset": "dark_slate"},
                },
            )

            env = dict(os.environ)
            env["PLUGIN_DATA"] = str(data_dir)
            env.pop("ANTIGRAVITY_CSRF_TOKEN", None)

            install_proc = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-u",
                    str(ROOT / "setup_local.py"),
                    "--target-dir",
                    str(target_dir),
                    "--project",
                    str(project_dir),
                ],
                env=env,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(install_proc.returncode, 0, install_proc.stderr)
            install_out = json.loads(install_proc.stdout)
            self.assertTrue(install_out["ok"])
            self.assertEqual(Path(install_out["targetDir"]).resolve(), target_dir.resolve())
            self.assertTrue(install_out["preservedUserSettings"])

            # Crucial check: installed hooks.json must embed absolute path to hooks_runner.py
            hooks_cfg = json.loads((target_dir / "hooks.json").read_text(encoding="utf-8"))
            pre_cmd = hooks_cfg["context-monitor-timer"]["PreInvocation"][0]["command"]
            expected_runner = str((target_dir / "hooks_runner.py").resolve())
            self.assertIn(expected_runner, pre_cmd)
            self.assertIn(str(Path(sys.executable).resolve()), pre_cmd)

            self.assertTrue((target_dir / "mcp_config.json").exists())
            self.assertTrue((target_dir / "python_env.json").exists())
            self.assertTrue((target_dir / "dashboard.html").exists())

            # Doctor check against installed target
            doctor_proc = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-u",
                    str(ROOT / "setup_local.py"),
                    "--doctor",
                    "--target-dir",
                    str(target_dir),
                ],
                env=env,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(doctor_proc.returncode, 0, doctor_proc.stderr)
            doc_out = json.loads(doctor_proc.stdout)
            self.assertTrue(doc_out["ok"])
            self.assertTrue(doc_out["installed"])
            self.assertTrue(all(doc_out["checks"].values()))

            # Verify user topbar settings remained intact
            preserved = metrics.load_settings(data_dir)
            self.assertFalse(preserved["topbarOverlayEnabled"])
            self.assertEqual(preserved["topbarOffsetX"], 99)
            self.assertEqual(preserved["topbarStyle"]["preset"], "dark_slate")

            # Uninstall check
            uninstall_proc = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-u",
                    str(ROOT / "setup_local.py"),
                    "--uninstall",
                    "--target-dir",
                    str(target_dir),
                ],
                env=env,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(uninstall_proc.returncode, 0, uninstall_proc.stderr)
            uninst_out = json.loads(uninstall_proc.stdout)
            self.assertTrue(uninst_out["ok"])
            self.assertTrue(uninst_out["removed"])
            self.assertFalse(target_dir.exists())


if __name__ == "__main__":
    unittest.main()
