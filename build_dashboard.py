"""Build script for the self-contained Context Monitor MCP App dashboard.

Downloads `@modelcontextprotocol/ext-apps` (2.0.4) from npm if not already cached
in `vendor/ext-apps.js`, wraps its ES exports into `__MCP_EXT_APPS__`, and emits
a single CSP-compliant `dashboard.html` with zero external requests.
"""

from __future__ import annotations

import io
from pathlib import Path
import re
import tarfile
import urllib.request


TARBALL_URL = "https://registry.npmjs.org/@modelcontextprotocol/ext-apps/-/ext-apps-2.0.4.tgz"
BUNDLE_MEMBER = "package/dist/src/app-with-deps.js"
ROOT = Path(__file__).resolve().parent
VENDOR_JS = ROOT / "vendor" / "ext-apps.js"
OUTPUT_HTML = ROOT / "dashboard.html"


def ensure_vendor_bundle() -> str:
    if VENDOR_JS.exists() and VENDOR_JS.stat().st_size > 100_000:
        return VENDOR_JS.read_text(encoding="utf-8")

    VENDOR_JS.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(TARBALL_URL, headers={"User-Agent": "context-monitor-builder/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw_tgz = resp.read()

    with tarfile.open(fileobj=io.BytesIO(raw_tgz), mode="r:gz") as tf:
        member = tf.extractfile(BUNDLE_MEMBER)
        if member is None:
            raise RuntimeError(f"Missing {BUNDLE_MEMBER} in downloaded tarball")
        js_text = member.read().decode("utf-8")

    VENDOR_JS.write_text(js_text, encoding="utf-8")
    return js_text


def wrap_bundle_for_inline_module(raw_js: str) -> str:
    if "</script" in raw_js.lower():
        raise RuntimeError("Unexpected </script inside ext-apps bundle")

    m = re.search(r"export\s*\{([^}]+)\}\s*;?\s*$", raw_js)
    if not m:
        raise RuntimeError("Could not locate trailing export {...} block in ext-apps bundle")

    items = [part.strip() for part in m.group(1).split(",") if part.strip()]
    pairs: list[str] = []
    for item in items:
        as_match = re.match(r"^([A-Za-z0-9_$]+)\s+as\s+([A-Za-z0-9_$]+)$", item)
        if as_match:
            local_name, exported_name = as_match.group(1), as_match.group(2)
            pairs.append(f"{exported_name}: {local_name}")
        else:
            pairs.append(f"{item}: {item}")

    replacement = "const __MCP_EXT_APPS__ = {\n  " + ",\n  ".join(pairs) + "\n};"
    return raw_js[: m.start()] + replacement


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Context Monitor</title>
  <style>
    :root {
      --bg-primary: var(--color-background-primary, #0f172a);
      --bg-secondary: var(--color-background-secondary, #1e293b);
      --bg-tertiary: var(--color-background-tertiary, #293548);
      --text-primary: var(--color-text-primary, #f8fafc);
      --text-secondary: var(--color-text-secondary, #94a3b8);
      --text-tertiary: var(--color-text-tertiary, #64748b);
      --border-primary: var(--color-border-primary, rgba(148, 163, 184, 0.22));
      --border-subtle: var(--color-border-secondary, rgba(148, 163, 184, 0.12));
      --accent-sky: #38bdf8;
      --accent-emerald: #10b981;
      --accent-violet: #818cf8;
      --accent-amber: #f59e0b;
      --accent-rose: #f43f5e;
      --font-sans: var(--font-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif);
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }

    html[data-theme="light"] {
      --bg-primary: var(--color-background-primary, #ffffff);
      --bg-secondary: var(--color-background-secondary, #f8fafc);
      --bg-tertiary: var(--color-background-tertiary, #f1f5f9);
      --text-primary: var(--color-text-primary, #0f172a);
      --text-secondary: var(--color-text-secondary, #475569);
      --text-tertiary: var(--color-text-tertiary, #64748b);
      --border-primary: var(--color-border-primary, rgba(15, 23, 42, 0.14));
      --border-subtle: var(--color-border-secondary, rgba(15, 23, 42, 0.08));
    }

    * {
      box-sizing: border-box;
    }

    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg-primary);
      color: var(--text-primary);
      font-family: var(--font-sans);
      font-size: 13px;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }

    .shell {
      max-width: 1120px;
      margin: 0 auto;
      padding: 10px 12px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      padding: 8px 10px;
      background: var(--bg-secondary);
      border: 1px solid var(--border-primary);
      border-radius: 10px;
    }

    .conv-select {
      flex: 1 1 160px;
      min-width: 0;
      height: 28px;
      padding: 0 8px;
      border-radius: 6px;
      border: 1px solid var(--border-primary);
      background: var(--bg-primary);
      color: var(--text-primary);
      font-size: 12px;
      font-family: inherit;
      outline: none;
      text-overflow: ellipsis;
    }

    .topbar-controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }

    .pill-btn {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      height: 28px;
      padding: 0 9px;
      border-radius: 999px;
      border: 1px solid var(--border-primary);
      background: var(--bg-primary);
      color: var(--text-secondary);
      font-size: 11.5px;
      font-family: inherit;
      cursor: pointer;
      white-space: nowrap;
      transition: border-color 0.15s, color 0.15s, background 0.15s;
    }

    .pill-btn:hover {
      border-color: var(--accent-sky);
      color: var(--text-primary);
    }

    .pill-btn.active {
      background: rgba(56, 189, 248, 0.14);
      border-color: rgba(56, 189, 248, 0.55);
      color: var(--accent-sky);
      font-weight: 600;
    }

    .status-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--accent-emerald);
      display: inline-block;
      flex-shrink: 0;
    }

    .status-dot.generating {
      background: var(--accent-amber);
      animation: pulse 1s ease-in-out infinite;
    }

    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.45; transform: scale(0.8); }
    }

    .live-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      height: 28px;
      padding: 0 9px;
      border-radius: 999px;
      background: var(--bg-tertiary);
      color: var(--text-secondary);
      font-size: 11.5px;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }

    .live-badge.generating {
      background: rgba(245, 158, 11, 0.16);
      color: var(--accent-amber);
      font-weight: 600;
    }

    .cards-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 10px;
    }

    .card {
      background: var(--bg-secondary);
      border: 1px solid var(--border-primary);
      border-radius: 10px;
      padding: 11px 12px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      min-width: 0;
    }

    .card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      color: var(--text-secondary);
      font-size: 11.5px;
      font-weight: 600;
    }

    .hero-row {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }

    .hero-val {
      font-size: 22px;
      font-weight: 700;
      letter-spacing: -0.02em;
      font-variant-numeric: tabular-nums;
      color: var(--text-primary);
    }

    .hero-sub {
      font-size: 11.5px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }

    .tag {
      display: inline-flex;
      align-items: center;
      padding: 1px 6px;
      border-radius: 5px;
      font-size: 10.5px;
      font-weight: 600;
      background: var(--bg-tertiary);
      color: var(--text-secondary);
      white-space: nowrap;
    }

    .tag.warn {
      background: rgba(245, 158, 11, 0.18);
      color: var(--accent-amber);
    }

    .tag.danger {
      background: rgba(244, 63, 94, 0.18);
      color: var(--accent-rose);
    }

    .tag.good {
      background: rgba(16, 185, 129, 0.16);
      color: var(--accent-emerald);
    }

    .tag.sky {
      background: rgba(56, 189, 248, 0.16);
      color: var(--accent-sky);
    }

    .stacked-bar {
      width: 100%;
      height: 8px;
      border-radius: 999px;
      background: var(--bg-tertiary);
      overflow: hidden;
      display: flex;
    }

    .bar-seg-cache { background: var(--accent-emerald); height: 100%; transition: width 0.25s; }
    .bar-seg-new { background: var(--accent-sky); height: 100%; transition: width 0.25s; }
    .bar-seg-out { background: var(--accent-violet); height: 100%; transition: width 0.25s; }

    .legend-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 12px;
      font-size: 11px;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums;
    }

    .legend-item {
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }

    .dot {
      width: 7px;
      height: 7px;
      border-radius: 2px;
      display: inline-block;
    }

    .kv-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 6px 10px;
      padding-top: 2px;
      border-top: 1px solid var(--border-subtle);
    }

    .kv-item {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    .kv-label {
      font-size: 10.5px;
      color: var(--text-tertiary);
    }

    .kv-val {
      font-size: 12.5px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      color: var(--text-primary);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .tabs {
      display: inline-flex;
      background: var(--bg-tertiary);
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }

    .tab-btn {
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 11px;
      font-family: inherit;
      padding: 2px 7px;
      border-radius: 4px;
      cursor: pointer;
      white-space: nowrap;
    }

    .tab-btn.active {
      background: var(--bg-primary);
      color: var(--text-primary);
      font-weight: 600;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14);
    }

    .section-card {
      background: var(--bg-secondary);
      border: 1px solid var(--border-primary);
      border-radius: 10px;
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .section-head {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .section-title {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-primary);
    }

    .chart-wrap {
      width: 100%;
      position: relative;
      min-height: 155px;
    }

    .chart-svg {
      width: 100%;
      height: 160px;
      display: block;
      overflow: visible;
    }

    .chart-tooltip {
      position: absolute;
      top: 4px;
      right: 6px;
      padding: 3px 8px;
      border-radius: 6px;
      background: var(--bg-tertiary);
      border: 1px solid var(--border-primary);
      font-size: 11px;
      font-variant-numeric: tabular-nums;
      color: var(--text-primary);
      pointer-events: none;
    }

    .table-wrap {
      width: 100%;
      overflow-x: auto;
      max-height: 260px;
      overflow-y: auto;
      border: 1px solid var(--border-subtle);
      border-radius: 7px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 11.5px;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }

    th, td {
      padding: 6px 8px;
      text-align: right;
      border-bottom: 1px solid var(--border-subtle);
    }

    th:first-child, td:first-child,
    th:nth-child(2), td:nth-child(2) {
      text-align: left;
    }

    thead th {
      position: sticky;
      top: 0;
      background: var(--bg-tertiary);
      color: var(--text-secondary);
      font-weight: 600;
      z-index: 1;
    }

    tbody tr:hover {
      background: var(--bg-tertiary);
    }

    .footer-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 12px;
      background: var(--bg-secondary);
      border: 1px solid var(--border-primary);
      border-radius: 10px;
      font-size: 11.5px;
      color: var(--text-secondary);
    }

    .select-sm {
      height: 26px;
      padding: 0 6px;
      border-radius: 6px;
      border: 1px solid var(--border-primary);
      background: var(--bg-primary);
      color: var(--text-primary);
      font-size: 11.5px;
      font-family: inherit;
    }

    .empty-note {
      padding: 18px;
      text-align: center;
      color: var(--text-tertiary);
      font-size: 12px;
    }

    .mono {
      font-family: var(--font-mono);
    }
  </style>
</head>
<body>
  <div class="shell">
    <div class="topbar">
      <select id="convSelect" class="conv-select" title="选择要查看的会话"></select>
      <div class="topbar-controls">
        <button id="autoFollowBtn" class="pill-btn active" type="button" title="自动跟随当前活跃会话">
          <span id="followIcon">●</span> 自动跟随
        </button>
        <div id="liveBadge" class="live-badge">
          <span id="liveDot" class="status-dot"></span>
          <span id="liveText">实时 2s</span>
        </div>
        <button id="refreshBtn" class="pill-btn" type="button">刷新</button>
      </div>
    </div>

    <div class="cards-grid">
      <!-- Card 1: Context Occupancy -->
      <div class="card">
        <div class="card-head">
          <span>精确上下文窗口占用</span>
          <span id="ctxAlertTag" class="tag good">正常</span>
        </div>
        <div class="hero-row">
          <span id="ctxHero" class="hero-val">0</span>
          <span id="ctxPctSub" class="hero-sub">0.0% / 1M</span>
        </div>
        <div class="stacked-bar" title="绿色: 缓存读取 · 蓝色: 新增输入 · 紫色: 本步输出">
          <div id="barCache" class="bar-seg-cache" style="width:0%"></div>
          <div id="barNew" class="bar-seg-new" style="width:0%"></div>
          <div id="barOut" class="bar-seg-out" style="width:0%"></div>
        </div>
        <div class="legend-row">
          <span class="legend-item"><span class="dot" style="background:var(--accent-emerald)"></span>缓存 <span id="legCache">0</span></span>
          <span class="legend-item"><span class="dot" style="background:var(--accent-sky)"></span>新增 <span id="legNew">0</span></span>
          <span class="legend-item"><span class="dot" style="background:var(--accent-violet)"></span>输出 <span id="legOut">0</span></span>
        </div>
        <div class="kv-grid">
          <div class="kv-item">
            <span class="kv-label">相对提醒线</span>
            <span id="ctxSoftPct" class="kv-val">0% / 200k</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">当前模型</span>
            <span id="ctxModel" class="kv-val mono">-</span>
          </div>
        </div>
      </div>

      <!-- Card 2: Cache Hit Rate -->
      <div class="card">
        <div class="card-head">
          <span>缓存命中率</span>
          <span id="cacheTag" class="tag sky">最新步</span>
        </div>
        <div class="hero-row">
          <span id="cacheHero" class="hero-val">0.0%</span>
          <span id="cacheSub" class="hero-sub">会话均 0.0%</span>
        </div>
        <div class="kv-grid">
          <div class="kv-item">
            <span class="kv-label">热身之后命中率</span>
            <span id="warmCacheVal" class="kv-val">0.0%</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">累计缓存节省</span>
            <span id="cacheSavedVal" class="kv-val">0</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">本步总提示词</span>
            <span id="promptTokVal" class="kv-val">0</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">本步未缓存新增</span>
            <span id="uncachedTokVal" class="kv-val">0</span>
          </div>
        </div>
      </div>

      <!-- Card 3: Generation Speed -->
      <div class="card">
        <div class="card-head">
          <span>每步平均生成速度</span>
          <span id="speedSourceTag" class="tag">暂无计时</span>
        </div>
        <div class="hero-row">
          <span id="speedHero" class="hero-val">-- tok/s</span>
          <span id="speedDurSub" class="hero-sub">耗时 --</span>
        </div>
        <div class="kv-grid">
          <div class="kv-item">
            <span class="kv-label">会话加权平均</span>
            <span id="speedAvgVal" class="kv-val">-- tok/s</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">会话峰值速度</span>
            <span id="speedPeakVal" class="kv-val">-- tok/s</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">最新步输出</span>
            <span id="latestOutVal" class="kv-val">0 tok</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">模型调用步数</span>
            <span id="stepCountVal" class="kv-val">0 步</span>
          </div>
        </div>
      </div>

      <!-- Card 4: Historical Consumption -->
      <div class="card">
        <div class="card-head">
          <span title="按 API 单价比例折算：新增输入×1 + 缓存读取×0.1 + 模型输出×5">等效额度消耗 (1:0.1:5)</span>
          <div class="tabs" id="historyTabs">
            <button class="tab-btn active" data-scope="session" type="button">当前</button>
            <button class="tab-btn" data-scope="today" type="button">今日</button>
            <button class="tab-btn" data-scope="last7Days" type="button">7天</button>
            <button class="tab-btn" data-scope="allTime" type="button">全部</button>
          </div>
        </div>
        <div class="hero-row">
          <span id="histHero" class="hero-val">0</span>
          <span id="histSub" class="hero-sub">新增入+出 0</span>
        </div>
        <div class="kv-grid">
          <div class="kv-item">
            <span class="kv-label">新增输入</span>
            <span id="histNewVal" class="kv-val">0</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">缓存读取</span>
            <span id="histCacheVal" class="kv-val">0</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">模型输出</span>
            <span id="histOutVal" class="kv-val">0</span>
          </div>
          <div class="kv-item">
            <span class="kv-label">范围统计</span>
            <span id="histMetaVal" class="kv-val">0 步</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Chart Section -->
    <div class="section-card">
      <div class="section-head">
        <span class="section-title">趋势分析</span>
        <div class="tabs" id="chartTabs">
          <button class="tab-btn active" data-chart="context" type="button">上下文增长趋势</button>
          <button class="tab-btn" data-chart="speed" type="button">每步生成速度 tok/s</button>
        </div>
      </div>
      <div class="chart-wrap">
        <svg id="trendSvg" class="chart-svg" preserveAspectRatio="none"></svg>
        <div id="chartTooltip" class="chart-tooltip" style="display:none"></div>
      </div>
    </div>

    <!-- Steps Table -->
    <div class="section-card">
      <div class="section-head">
        <span class="section-title">最近模型步骤明细（最新 30 步）</span>
        <span id="tableMeta" class="hero-sub">更新于 --:--:--</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>步号</th>
              <th>时间</th>
              <th>上下文</th>
              <th>新增入</th>
              <th>缓存命中</th>
              <th>输出</th>
              <th>耗时</th>
              <th>速度</th>
            </tr>
          </thead>
          <tbody id="stepsTbody">
            <tr><td colspan="8" class="empty-note">等待加载会话数据...</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Footer Settings -->
    <div class="footer-bar">
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
        <button id="toggleTopbarBtn" class="pill-btn active" type="button">
          顶部栏常驻胶囊：开启
        </button>
        <button id="toggleBadgeBtn" class="pill-btn active" type="button">
          每轮回复底部零 Token 状态条：开启
        </button>
      </div>
      <label style="display:inline-flex;align-items:center;gap:6px;">
        <span>/compact 提醒线</span>
        <select id="softLimitSelect" class="select-sm">
          <option value="150000">150k</option>
          <option value="200000" selected>200k</option>
          <option value="500000">500k</option>
          <option value="1048576">1M</option>
        </select>
      </label>
    </div>
  </div>

  <script type="module">
__EXT_APPS_BUNDLE__

    const { App, applyDocumentTheme, applyHostStyleVariables } = __MCP_EXT_APPS__;

    const state = {
      payload: null,
      selectedId: "",
      autoFollow: true,
      historyScope: "session",
      chartMode: "context",
      inFlight: false,
      localStartedAtMs: 0,
      wasGenerating: false,
    };

    const el = (id) => document.getElementById(id);

    function fmtNum(n) {
      return Math.round(Number(n || 0)).toLocaleString("en-US");
    }

    function fmtCompact(n) {
      const v = Number(n || 0);
      if (v >= 1_000_000) return (v / 1_000_000).toFixed(2) + "M";
      if (v >= 10_000) return (v / 1_000).toFixed(1) + "k";
      if (v >= 1_000) return (v / 1_000).toFixed(2) + "k";
      return String(Math.round(v));
    }

    function applyTheme(ctx) {
      if (!ctx) return;
      if (ctx.theme) {
        applyDocumentTheme(ctx.theme);
        document.documentElement.setAttribute("data-theme", ctx.theme === "light" ? "light" : "dark");
      }
      if (ctx.styles && ctx.styles.variables) {
        applyHostStyleVariables(ctx.styles.variables);
      }
      if (state.payload) renderChart();
    }

    function renderLiveStatus() {
      const active = state.payload && state.payload.activeState;
      const dot = el("liveDot");
      const badge = el("liveBadge");
      const txt = el("liveText");
      if (active && active.isGenerating) {
        if (!state.wasGenerating) {
          state.localStartedAtMs = Date.now() - Number(active.elapsedSec || 0) * 1000;
          state.wasGenerating = true;
        }
        const elapsed = Math.max(0, (Date.now() - state.localStartedAtMs) / 1000);
        dot.classList.add("generating");
        badge.classList.add("generating");
        txt.textContent = `生成中 ${elapsed.toFixed(1)}s`;
      } else {
        state.wasGenerating = false;
        dot.classList.remove("generating");
        badge.classList.remove("generating");
        txt.textContent = "实时 2s";
      }
    }

    function renderHistoryCard() {
      const p = state.payload;
      if (!p) return;
      const conv = p.selectedConversation || {};
      const hist = p.history || {};
      let data;
      let metaText;

      if (state.historyScope === "session") {
        data = conv.sessionTotals || {};
        metaText = `${data.stepCount || 0} 步 · 当前会话`;
      } else {
        data = hist[state.historyScope] || {};
        metaText = `${data.conversationCount || 0} 会话 · ${data.stepCount || 0} 步`;
      }

      el("histHero").textContent = fmtCompact(data.quotaEquivalentTokens || 0);
      if (state.historyScope === "session") {
        const lastCmd = conv.lastCommand || {};
        el("histSub").textContent = `上条 ${fmtCompact(lastCmd.quotaEquivalentTokens || 0)} · 流水 ${fmtCompact(data.totalProcessedTokens || 0)}`;
      } else {
        el("histSub").textContent = `新增入+出 ${fmtCompact(data.billableEquivalentTokens || 0)} · 流水 ${fmtCompact(data.totalProcessedTokens || 0)}`;
      }
      el("histNewVal").textContent = fmtCompact(data.newInputTokens || 0);
      el("histCacheVal").textContent = fmtCompact(data.cacheReadTokens || 0);
      el("histOutVal").textContent = fmtCompact(data.outputTokens || 0);
      el("histMetaVal").textContent = metaText;
    }

    function renderChart() {
      const svg = el("trendSvg");
      const tip = el("chartTooltip");
      const p = state.payload;
      if (!p || !svg) return;
      const steps = (p.selectedConversation && p.selectedConversation.steps) || [];
      const w = Math.max(260, svg.clientWidth || 420);
      const h = 160;
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

      const padL = 42, padR = 12, padT = 14, padB = 22;
      const plotW = Math.max(40, w - padL - padR);
      const plotH = Math.max(30, h - padT - padB);

      const cs = getComputedStyle(document.documentElement);
      const textMuted = cs.getPropertyValue("--text-tertiary").trim() || "#64748b";
      const gridColor = cs.getPropertyValue("--border-subtle").trim() || "rgba(148,163,184,0.16)";
      const accent = state.chartMode === "context" ? "#38bdf8" : "#10b981";

      if (steps.length === 0) {
        svg.innerHTML = `<text x="${w / 2}" y="${h / 2}" text-anchor="middle" fill="${textMuted}" font-size="12">暂无模型步骤数据</text>`;
        tip.style.display = "none";
        return;
      }

      const values = steps.map((s) =>
        state.chartMode === "context" ? Number(s.contextTokens || 0) : (s.tokPerSec != null ? Number(s.tokPerSec) : null)
      );
      const numericVals = values.filter((v) => v !== null);
      if (numericVals.length === 0) {
        svg.innerHTML = `<text x="${w / 2}" y="${h / 2}" text-anchor="middle" fill="${textMuted}" font-size="12">暂无有效速度计时记录（新对话将自动记录）</text>`;
        tip.style.display = "none";
        return;
      }

      const maxRaw = Math.max(...numericVals);
      const maxVal = state.chartMode === "context" ? Math.max(1000, maxRaw * 1.1) : Math.max(10, maxRaw * 1.15);

      let gridHtml = "";
      for (let i = 0; i <= 3; i++) {
        const y = padT + (plotH * i) / 3;
        const val = maxVal * (1 - i / 3);
        const label = state.chartMode === "context" ? fmtCompact(val) : `${val.toFixed(0)}`;
        gridHtml += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}" stroke="${gridColor}" stroke-width="1"/>`;
        gridHtml += `<text x="${padL - 5}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" fill="${textMuted}" font-size="10">${label}</text>`;
      }

      const xFor = (idx) => {
        if (steps.length === 1) return padL + plotW / 2;
        return padL + (idx / (steps.length - 1)) * plotW;
      };
      const yFor = (val) => padT + plotH - (val / maxVal) * plotH;

      let pathD = "";
      let areaD = "";
      let firstPt = null;
      let lastPt = null;
      const points = [];

      steps.forEach((s, idx) => {
        const v = values[idx];
        if (v === null) return;
        const x = xFor(idx);
        const y = yFor(v);
        points.push({ x, y, step: s, val: v });
        if (!pathD) {
          pathD = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
          firstPt = { x, y };
        } else {
          pathD += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
        }
        lastPt = { x, y };
      });

      if (firstPt && lastPt) {
        areaD = `${pathD} L ${lastPt.x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${firstPt.x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;
      }

      const firstStep = steps[0].stepIndex;
      const lastStep = steps[steps.length - 1].stepIndex;
      let dotsHtml = points
        .map((pt, i) => {
          const info =
            state.chartMode === "context"
              ? `#${pt.step.stepIndex} · ${fmtNum(pt.val)} tok`
              : `#${pt.step.stepIndex} · ${pt.val.toFixed(1)} tok/s (${pt.step.durationSec || "-"}s)`;
          return `<circle class="pt" data-info="${info}" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="${points.length > 20 ? 2.6 : 3.4}" fill="${accent}" style="cursor:pointer"/>`;
        })
        .join("");

      svg.innerHTML = `
        <defs>
          <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${accent}" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="${accent}" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        ${gridHtml}
        ${areaD ? `<path d="${areaD}" fill="url(#areaGrad)"/>` : ""}
        ${pathD ? `<path d="${pathD}" fill="none" stroke="${accent}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>` : ""}
        ${dotsHtml}
        <text x="${padL}" y="${h - 4}" text-anchor="start" fill="${textMuted}" font-size="10">#${firstStep}</text>
        <text x="${w - padR}" y="${h - 4}" text-anchor="end" fill="${textMuted}" font-size="10">#${lastStep}</text>
      `;

      const lastInfo = points.length
        ? state.chartMode === "context"
          ? `最新 #${points[points.length - 1].step.stepIndex}: ${fmtNum(points[points.length - 1].val)} tok`
          : `最新 #${points[points.length - 1].step.stepIndex}: ${points[points.length - 1].val.toFixed(1)} tok/s`
        : "";
      if (lastInfo) {
        tip.textContent = lastInfo;
        tip.style.display = "block";
      } else {
        tip.style.display = "none";
      }

      svg.querySelectorAll(".pt").forEach((node) => {
        node.addEventListener("mouseenter", () => {
          tip.textContent = node.getAttribute("data-info") || "";
          tip.style.display = "block";
        });
      });
    }

    function render(payload) {
      if (!payload) return;
      state.payload = payload;
      const conv = payload.selectedConversation || {};
      const settings = payload.settings || {};
      const softLimit = Number(settings.softLimitTokens || 200000);
      const hardLimit = Number(settings.hardLimitTokens || 1048576);

      if (conv.conversationId) {
        state.selectedId = conv.conversationId;
      }

      // Conversation selector
      const sel = el("convSelect");
      const recent = payload.recentConversations || [];
      const curVal = conv.conversationId || "";
      sel.innerHTML = "";
      if (recent.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "暂无本地会话";
        sel.appendChild(opt);
      } else {
        recent.forEach((c) => {
          const opt = document.createElement("option");
          opt.value = c.conversationId;
          opt.textContent = `${c.title || c.conversationId.slice(0, 8)} (${fmtCompact(c.currentContextTokens)})`;
          if (c.conversationId === curVal) opt.selected = true;
          sel.appendChild(opt);
        });
      }

      // Auto-follow toggle
      el("autoFollowBtn").classList.toggle("active", Boolean(state.autoFollow));

      // Card 1: Context Window
      const ctxTok = Number(conv.currentContextTokens || 0);
      const latest = conv.latestStep || {};
      const hardPct = hardLimit > 0 ? (ctxTok / hardLimit) * 100 : 0;
      const softPct = softLimit > 0 ? (ctxTok / softLimit) * 100 : 0;
      el("ctxHero").textContent = fmtNum(ctxTok);
      el("ctxPctSub").textContent = `${hardPct.toFixed(1)}% / ${fmtCompact(hardLimit)}`;
      el("ctxSoftPct").textContent = `${softPct.toFixed(1)}% / ${fmtCompact(softLimit)}`;
      el("ctxModel").textContent = conv.model || "-";

      const alertTag = el("ctxAlertTag");
      if (softPct >= 100) {
        alertTag.textContent = "建议 /compact";
        alertTag.className = "tag danger";
      } else if (softPct >= 80) {
        alertTag.textContent = "接近提醒线";
        alertTag.className = "tag warn";
      } else {
        alertTag.textContent = "正常";
        alertTag.className = "tag good";
      }

      const lCache = Number(latest.cacheReadTokens || 0);
      const lNew = Number(latest.newInputTokens || 0);
      const lOut = Number(latest.outputTokens || 0);
      const lDenom = Math.max(1, lCache + lNew + lOut);
      el("barCache").style.width = `${(lCache / lDenom * 100).toFixed(1)}%`;
      el("barNew").style.width = `${(lNew / lDenom * 100).toFixed(1)}%`;
      el("barOut").style.width = `${(lOut / lDenom * 100).toFixed(1)}%`;
      el("legCache").textContent = fmtCompact(lCache);
      el("legNew").textContent = fmtCompact(lNew);
      el("legOut").textContent = fmtCompact(lOut);

      // Card 2: Cache Hit Rate
      const latestHit = Number(conv.latestCacheHitRate || 0);
      const sessHit = Number(conv.sessionCacheHitRate || 0);
      const warmHit = Number(conv.warmCacheHitRate || 0);
      const totals = conv.sessionTotals || {};
      el("cacheHero").textContent = `${latestHit.toFixed(1)}%`;
      el("cacheSub").textContent = `会话均 ${sessHit.toFixed(1)}%`;
      el("warmCacheVal").textContent = `${warmHit.toFixed(1)}%`;
      el("cacheSavedVal").textContent = fmtCompact(totals.cacheReadTokens || 0);
      el("promptTokVal").textContent = fmtCompact(latest.promptTokens || 0);
      el("uncachedTokVal").textContent = fmtCompact(latest.newInputTokens || 0);

      // Card 3: Speed
      const spd = conv.speedStats || {};
      const srcTag = el("speedSourceTag");
      if (spd.latestTokPerSec != null) {
        el("speedHero").textContent = `${Number(spd.latestTokPerSec).toFixed(1)} tok/s`;
        el("speedDurSub").textContent = spd.latestDurationSec != null ? `耗时 ${Number(spd.latestDurationSec).toFixed(2)}s` : "耗时 --";
        if (spd.latestTimingSource === "hook_ms") {
          srcTag.textContent = "Hook ms";
          srcTag.className = "tag good";
        } else if (spd.latestTimingSource === "log_sec") {
          srcTag.textContent = "日志 s";
          srcTag.className = "tag sky";
        } else {
          srcTag.textContent = "已计时";
          srcTag.className = "tag";
        }
      } else if (spd.avgTokPerSec != null) {
        el("speedHero").textContent = `${Number(spd.avgTokPerSec).toFixed(1)} tok/s`;
        el("speedDurSub").textContent = "当前步待日志完结，显示会话均速";
        srcTag.textContent = "会话均速";
        srcTag.className = "tag sky";
      } else {
        el("speedHero").textContent = "-- tok/s";
        el("speedDurSub").textContent = "耗时 --";
        srcTag.textContent = "等待计步";
        srcTag.className = "tag";
      }
      el("speedAvgVal").textContent = spd.avgTokPerSec != null ? `${Number(spd.avgTokPerSec).toFixed(1)} tok/s` : "-- tok/s";
      el("speedPeakVal").textContent = spd.peakTokPerSec != null ? `${Number(spd.peakTokPerSec).toFixed(1)} tok/s` : "-- tok/s";
      el("latestOutVal").textContent = `${fmtNum(latest.outputTokens || 0)} tok`;
      el("stepCountVal").textContent = `${totals.stepCount || 0} 步`;

      // Card 4: History
      renderHistoryCard();

      // Steps Table
      const steps = (conv.steps || []).slice(-30).reverse();
      el("tableMeta").textContent = `更新于 ${payload.serverTime || "--:--:--"}`;
      const tbody = el("stepsTbody");
      if (steps.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-note">当前会话尚无模型调用步骤</td></tr>';
      } else {
        tbody.innerHTML = steps
          .map((s) => {
            const durTxt = s.durationSec != null ? `${Number(s.durationSec).toFixed(1)}s` : "--";
            const tpsTxt = s.tokPerSec != null ? `${Number(s.tokPerSec).toFixed(1)}` : "--";
            const srcBadge = s.timingSource === "hook_ms" ? "·ms" : (s.timingSource === "log_sec" ? "·s" : "");
            return `<tr>
              <td class="mono">#${s.stepIndex}</td>
              <td class="mono">${s.timeLocal || "--"}</td>
              <td>${fmtCompact(s.contextTokens)}</td>
              <td>${fmtCompact(s.newInputTokens)}</td>
              <td>${Number(s.cacheHitRate || 0).toFixed(1)}%</td>
              <td>${fmtNum(s.outputTokens)}</td>
              <td>${durTxt}${srcBadge}</td>
              <td><strong>${tpsTxt}</strong></td>
            </tr>`;
          })
          .join("");
      }

      // Footer Settings
      const topbarOn = settings.topbarOverlayEnabled !== false;
      const topbarBtn = el("toggleTopbarBtn");
      topbarBtn.classList.toggle("active", topbarOn);
      topbarBtn.textContent = `顶部栏常驻胶囊：${topbarOn ? "开启" : "关闭"}`;

      const badgeOn = Boolean(settings.inlineBadgeEnabled);
      const badgeBtn = el("toggleBadgeBtn");
      badgeBtn.classList.toggle("active", badgeOn);
      badgeBtn.textContent = `每轮回复底部零 Token 状态条：${badgeOn ? "开启" : "关闭"}`;
      el("softLimitSelect").value = String(softLimit);

      renderLiveStatus();
      renderChart();
    }

    const app = new App({ name: "Context Monitor", version: "1.0.0" }, {});

    async function refreshNow() {
      if (state.inFlight) return;
      state.inFlight = true;
      try {
        const res = await app.callServerTool({
          name: "poll_context_metrics",
          arguments: {
            conversationId: state.selectedId || undefined,
            autoFollowActive: state.autoFollow,
          },
        });
        if (res && res.structuredContent) {
          render(res.structuredContent);
        }
      } catch (err) {
        // Ignore transient errors while view reloads
      } finally {
        state.inFlight = false;
      }
    }

    async function saveMonitorSettings(updates) {
      try {
        const res = await app.callServerTool({
          name: "update_monitor_settings",
          arguments: {
            ...updates,
            conversationId: state.selectedId || undefined,
            autoFollowActive: state.autoFollow,
          },
        });
        if (res && res.structuredContent) {
          render(res.structuredContent);
        }
      } catch (err) {
        // Ignore transient errors
      }
    }

    // Event bindings
    el("convSelect").addEventListener("change", (e) => {
      state.selectedId = e.target.value;
      state.autoFollow = false;
      refreshNow();
    });

    el("autoFollowBtn").addEventListener("click", () => {
      state.autoFollow = !state.autoFollow;
      el("autoFollowBtn").classList.toggle("active", state.autoFollow);
      refreshNow();
    });

    el("refreshBtn").addEventListener("click", () => {
      refreshNow();
    });

    el("historyTabs").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-scope]");
      if (!btn) return;
      state.historyScope = btn.getAttribute("data-scope");
      el("historyTabs").querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderHistoryCard();
    });

    el("chartTabs").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-chart]");
      if (!btn) return;
      state.chartMode = btn.getAttribute("data-chart");
      el("chartTabs").querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderChart();
    });

    el("toggleTopbarBtn").addEventListener("click", () => {
      const cur = state.payload && state.payload.settings ? state.payload.settings.topbarOverlayEnabled !== false : true;
      saveMonitorSettings({ topbarOverlayEnabled: !cur });
    });

    el("toggleBadgeBtn").addEventListener("click", () => {
      const cur = Boolean(state.payload && state.payload.settings && state.payload.settings.inlineBadgeEnabled);
      saveMonitorSettings({ inlineBadgeEnabled: !cur });
    });

    el("softLimitSelect").addEventListener("change", (e) => {
      saveMonitorSettings({ softLimitTokens: Number(e.target.value) });
    });

    window.addEventListener("resize", () => {
      if (state.payload) renderChart();
    });

    // Register MCP App handlers BEFORE connect()
    app.ontoolinput = (params) => {
      if (params && params.arguments && params.arguments.conversationId) {
        state.selectedId = params.arguments.conversationId;
        state.autoFollow = false;
      }
    };

    app.ontoolresult = (result) => {
      if (result && result.structuredContent) {
        state.autoFollow = Boolean(result.structuredContent.autoFollow ?? true);
        render(result.structuredContent);
      }
    };

    app.onhostcontextchanged = (ctx) => {
      applyTheme(ctx);
    };

    await app.connect();
    applyTheme(app.getHostContext());

    // Fetch fresh payload if toolresult hasn't arrived yet
    if (!state.payload) {
      refreshNow();
    }

    setInterval(refreshNow, 2000);
    setInterval(renderLiveStatus, 200);
  </script>
</body>
</html>
"""


def main() -> None:
    raw_js = ensure_vendor_bundle()
    wrapped_js = wrap_bundle_for_inline_module(raw_js)
    html = HTML_TEMPLATE.replace("__EXT_APPS_BUNDLE__", wrapped_js)
    OUTPUT_HTML.write_text(html, encoding="utf-8")
    print(f"Built {OUTPUT_HTML} ({OUTPUT_HTML.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
