# Changelog

All notable changes to `agy-context-monitor` (`context-monitor`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-06

### Added
- Pure Python 3.10+ stdlib analytics engine (`metrics.py`) parsing native `transcript.jsonl` logs for exact context occupancy, 3-way cache hit rates (latest step, session, warm-up), API-proportional equivalent credits (`1 : 0.1 : 5`), and millisecond `tok/s` generation speed.
- Stdio MCP server (`server.py`) and self-contained interactive MCP App dashboard (`dashboard.html`) with live 2s polling, auto-follow active conversation, Light/Dark host theme sync, SVG trend charts, and step breakdown table.
- Zero-token per-turn inline status strip (`hooks_runner.py`) injected via `PostInvocation` `user_markdown` with empty `systemMessage`.
- Windows-native customizable floating top-bar capsule (`topbar_overlay.pyw`, `overlay_launcher.py`, `start_topbar.vbs`) with 6 presets, custom color picker, shape/size/font/opacity controls, drag offset persistence, and right-click quick actions.
- Cross-platform installers and diagnostics (`setup_local.py`, `scripts/install.mjs`, `scripts/mcp-launcher.mjs`, `scripts/run-tests.mjs`, `install.ps1`, `install.sh`) with WindowsApps stub exclusion, absolute `hooks_runner.py` path binding, and optional Antigravity Language Server hot reload.
- Adaptive Light/Dark SVG logos and bilingual architecture diagrams (`assets/`), bilingual documentation (`README.md`, `README.zh-CN.md`), governance files, GitHub Actions CI matrix, and automated Python + Node test suites (`test/`).
