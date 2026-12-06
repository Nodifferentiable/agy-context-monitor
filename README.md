<div align="center">

<a href="https://github.com/antigravity-plugins/antigravity-plugins">
  <img src="https://img.shields.io/badge/Part_of-Antigravity_Plugins_%26_Skills_Suite-38bdf8?style=for-the-badge&logo=google&logoColor=white" alt="Part of Antigravity Plugins & Skills Suite" />
</a>

<br /><br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg" />
  <img src="assets/logo.svg" alt="Context Monitor logo" width="96" height="96" />
</picture>

# Context Monitor (`agy-context-monitor`)

**Zero-intrusion observability for Google Antigravity — exact context window occupancy, 3-way cache hit rates, API-proportional credit math (`1 : 0.1 : 5`), and millisecond `tok/s` generation speed.**

<p>
  <a href="https://github.com/antigravity-plugins/antigravity-plugins"><img src="https://img.shields.io/github/stars/antigravity-plugins/antigravity-plugins?style=flat-square&label=Suite%20Stars&color=FACC15&labelColor=0F172A" alt="Suite Stars" /></a>
  <a href="https://antigravity-plugins.github.io/#context-monitor"><img src="https://img.shields.io/badge/Live_Playground-30s_Interactive_Demo-0052FF?style=flat-square&labelColor=0F172A" alt="30s Live Playground" /></a>
  <a href="https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor"><img src="https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor/badges/score.svg" alt="Glama MCP Server" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-10b981.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Python-%E2%89%A53.10-3776ab.svg" alt="Python >= 3.10" />
  <img src="https://img.shields.io/badge/Node.js-%E2%89%A520_(optional)-339933.svg" alt="Node.js >= 20 optional" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-6366f1.svg" alt="Windows | macOS | Linux" />
</p>

<p>
  <strong>English</strong> · <a href="./README.zh-CN.md">简体中文</a> · <a href="https://antigravity-plugins.github.io/#context-monitor">30s Live Playground</a> · <a href="./INSTALL_FOR_AGENT.md">Agent Install Guide</a>
</p>

</div>

---

## Why Context Monitor?

Antigravity sessions grow fast across multi-step tool calls. Without live visibility, it is hard to know how close you are to a `/compact` boundary, whether prompt caching is actually hitting after warm-up, how fast each model step streams, or how much equivalent quota a turn consumed.

**Context Monitor** reads Antigravity's native `transcript.jsonl` logs and lightweight lifecycle hooks (`PreInvocation`, `PostInvocation`, `Stop`) using **pure Python 3.10+ stdlib** — with zero core bundle (`app.asar`) modifications and zero external runtime network requests.

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/architecture-light.svg" />
  <img src="assets/architecture-dark.svg" alt="Context Monitor Architecture" width="100%" />
</picture>
</div>

---

## Core Metrics & Features

1. **Exact Context Window Occupancy**
   - Reads `input_tokens + cache_read_tokens + output_tokens` directly from native `transcript.jsonl`.
   - Tracks progress against both your configurable soft reminder threshold (`150k / 200k / 500k / 1M`, default `200k`) and the `1M` (`1,048,576`) context ceiling, nudging `/compact` when approaching the threshold.
2. **3-Way Cache Hit Rate Analytics**
   - Breaks down prompt & generation structure across **Cache Read** (ephemeral cache hit), **Uncached New Input** (newly ingested / cache-write baseline), and **Model Output**.
   - Reports **Latest Step Hit Rate**, **Session Overall Hit Rate**, and **Warm-Up Hit Rate** (excluding cold-start Step 1), plus cumulative tokens saved via caching.
3. **API-Equivalent Credit Math (`1 : 0.1 : 5`)**
   - Normalizes raw token counts into API-proportional equivalent credits:
     `1 × uncached_new_input + 0.1 × cache_read + 5 × output`.
   - Aggregated per command turn (latest completed or currently running turn), per session, Today, Last 7 Days, and All-Time via an incremental `history_cache.json`.
4. **Millisecond `tok/s` Generation Speed**
   - `PreInvocation`, `PostInvocation`, and `Stop` hooks record exact millisecond invocation durations (`Hook ms` in `timings.jsonl`), automatically falling back to `transcript.jsonl` step timestamp deltas (`log_sec`) for historical sessions.
5. **Interactive MCP App Dashboard**
   - Self-contained `dashboard.html` served over stdio MCP (`open_context_monitor` / `ui://context-monitor/dashboard.html`) in Antigravity's Aux Pane or Fullscreen sidebar.
   - Polls every 2s, auto-follows the active conversation, adapts to host Light/Dark themes, plots Context Growth & `tok/s` SVG trend charts, and lists per-step timing details.
6. **Zero-Token Per-Turn Inline Status Strip**
   - Appends a compact single-line summary below each final turn reply via `PostInvocation` (`user_markdown` with empty `systemMessage`), consuming **0** model context tokens. Toggleable anytime from the dashboard footer.
7. **Customizable Floating Top-Bar Capsule *(Windows-Native Enhancement)***
   - `topbar_overlay.pyw` renders a borderless, DPI-aware, chroma-key rounded capsule docked onto Antigravity's empty titlebar strip (`Context | Cache | tok/s | Last/Current Turn | Today`).
   - Left-click to open details & the **`🎨 Style`** live customizer (6 presets, custom color picker, shape, size, font, opacity, progress bar & dot toggles); drag horizontally to adjust offset; right-click for quick actions.

---

## Cross-Platform Support Matrix

| Capability | Windows | macOS | Linux | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Interactive MCP Dashboard** (`dashboard.html`) | ✅ | ✅ | ✅ | Aux Pane & Fullscreen via `server.py` |
| **Context, 3-Way Cache & `1:0.1:5` Analytics** | ✅ | ✅ | ✅ | Pure Python `>= 3.10` stdlib (`metrics.py`) |
| **Per-Turn Zero-Token Status Strip & `Hook ms`** | ✅ | ✅ | ✅ | `hooks_runner.py` + `hooks.json` |
| **One-Command Installers & `doctor` CLI** | ✅ | ✅ | ✅ | `install.ps1`, `install.sh`, `scripts/install.mjs`, `setup_local.py` |
| **Floating Top-Bar Capsule** (`topbar_overlay.pyw`) | ✅ | — | — | Windows-native Win32 + Tkinter enhancement (skipped safely on macOS/Linux) |

---

## Quick Start

### Prerequisites
- **Python `>= 3.10`** (on Windows, avoid Microsoft Store `WindowsApps` stubs and enable **tcl/tk** for the floating top-bar capsule).
- **Node.js `>= 20`** *(recommended for the cross-platform wrapper & zero-setup launchers; `install.ps1` / `install.sh` also fall back directly to Python if Node is absent)*.

### One-Command Install

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.ps1 | iex
```

**macOS / Linux (POSIX Shell)**
```sh
curl -fsSL https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.sh | sh
```

### Local Clone & CLI Management

```sh
git clone https://github.com/antigravity-plugins/agy-context-monitor.git
cd agy-context-monitor

# Install into ~/.gemini/config/plugins/context-monitor (preserves existing user settings)
node scripts/install.mjs install

# Verify Python >= 3.10, tkinter, hooks.json, mcp_config.json, and dashboard.html
node scripts/install.mjs doctor

# Install into a custom directory or validate a project workspace context
node scripts/install.mjs install --target-dir /path/to/context-monitor

# Uninstall plugin files (preserves plugin_data/context-monitor/settings.json)
node scripts/install.mjs uninstall
```

> Direct Python invocation is also supported everywhere: `python3 -X utf8 -u setup_local.py [--doctor | --uninstall | --target-dir <dir>]`.

> **Glama MCP Directory & Online Inspector:** Browse live tool schemas, inspect the Tool Definition Quality Score (TDQS), and test tools online via [MCP Inspector](https://glama.ai/mcp/inspector) on the [agy-context-monitor Glama listing](https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor).

> **Zero-Install Interactive Demo:** Try the live 200K cache-hit savings calculator & telemetry simulator in 30 seconds at **[antigravity-plugins.github.io/#context-monitor](https://antigravity-plugins.github.io/#context-monitor)**, and ⭐ **Star the flagship suite at [antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins)**.

---

## Usage in Antigravity

- **Open Auxiliary / Fullscreen Dashboard**: Click `+` in the top-right Aux Pane -> **Context Monitor**, select **Context Monitor** from the left sidebar, or ask the agent `"open context monitor"`.
- **Customize Windows Floating Top-Bar Capsule**:
  - **Left-click** the capsule to view session/history breakdown and click **`🎨 样式` (Style)** to switch presets or customize colors, shapes, fonts, and opacity.
  - **Drag horizontally** to reposition along the titlebar (saved automatically).
  - **Right-click** for quick refresh, position/style reset, or toggle off (re-enable anytime from the dashboard footer or `start_topbar.vbs`).

---

## Data Directory & Privacy

All runtime timing records and preferences stay strictly local under `$PLUGIN_DATA` (fallback: `~/.gemini/antigravity/plugin_data/context-monitor/`):
- `settings.json` — inline badge toggle, top-bar overlay enable/offset/style, and `/compact` soft threshold
- `timings.jsonl` — millisecond hook durations keyed by `(conversationId, stepIndex)`
- `active_session.json` / `active_invocations.json` — live generation state
- `history_cache.json` — incremental daily / 7-day / all-time rollups
- `overlay_status.json` — Windows top-bar health heartbeat

Context Monitor makes **zero** outbound network requests at runtime. See [SECURITY.md](./SECURITY.md) for details.

---

## Development & Testing

```sh
# Run Python unit tests + privacy & integrity checks
npm test

# Run Python unit tests directly via Node wrapper
node scripts/run-tests.mjs

# Rebuild dashboard.html from build_dashboard.py (optional, prebuilt in repo)
python3 build_dashboard.py
```

See [CONTRIBUTING.md](./CONTRIBUTING.md), [CHANGELOG.md](./CHANGELOG.md), and [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md).

---

## Antigravity Plugins & Skills Suite

| Repository | Focus | Link |
| :--- | :--- | :--- |
| **antigravity-plugins** | Suite index, unified installers & shared standards | [antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins) |
| **agy-memory-harness** | 5-track isolated/global memory, skill forge & live trajectory translator | [antigravity-plugins/agy-memory-harness](https://github.com/antigravity-plugins/agy-memory-harness) |
| **agy-context-monitor** *(this repo)* | Context window, 3-way cache hit rate, `1:0.1:5` credits & `tok/s` telemetry | [antigravity-plugins/agy-context-monitor](https://github.com/antigravity-plugins/agy-context-monitor) |
| **agy-cua-desktop** | 5-tier script-first desktop automation, COM introspection & guardrails | [antigravity-plugins/agy-cua-desktop](https://github.com/antigravity-plugins/agy-cua-desktop) |
| **agy-github** | Zero-plaintext-token GitHub MCP proxy, REST/GraphQL & 4-tier safety guard | [antigravity-plugins/agy-github](https://github.com/antigravity-plugins/agy-github) |

If `agy-context-monitor` gives you clarity on context cache savings, please test the simulator at [antigravity-plugins.github.io/#context-monitor](https://antigravity-plugins.github.io/#context-monitor) and ⭐ **Star the flagship suite hub at [antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins)**!
