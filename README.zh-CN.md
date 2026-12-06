<div align="center">

<a href="https://github.com/antigravity-plugins/antigravity-plugins">
  <img src="https://img.shields.io/badge/Antigravity_套件成员-Plugins_%26_Skills_Suite-38bdf8?style=for-the-badge&logo=google&logoColor=white" alt="Antigravity 插件与技能套件成员" />
</a>

<br /><br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg" />
  <img src="assets/logo.svg" alt="Context Monitor logo" width="96" height="96" />
</picture>

# Context Monitor (`agy-context-monitor`)

**零侵入原生 Antigravity 上下文可观测插件 —— 精确监控上下文窗口占用、三路缓存命中率、API 等效额度消耗（`1 : 0.1 : 5`）与毫秒级 `tok/s` 生成速度。**

<p>
  <a href="https://github.com/antigravity-plugins/antigravity-plugins"><img src="https://img.shields.io/github/stars/antigravity-plugins/antigravity-plugins?style=flat-square&label=Suite%20Stars&color=FACC15&labelColor=0F172A" alt="Suite Stars" /></a>
  <a href="https://antigravity-plugins.github.io/#context-monitor"><img src="https://img.shields.io/badge/Live_Playground-30s_Interactive_Demo-0052FF?style=flat-square&labelColor=0F172A" alt="30s 在线体验" /></a>
  <a href="https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor"><img src="https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor/badges/score.svg" alt="Glama MCP Server" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-10b981.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Python-%E2%89%A53.10-3776ab.svg" alt="Python >= 3.10" />
  <img src="https://img.shields.io/badge/Node.js-%E2%89%A520_(可选)-339933.svg" alt="Node.js >= 20 可选" />
  <img src="https://img.shields.io/badge/支持平台-Windows%20%7C%20macOS%20%7C%20Linux-6366f1.svg" alt="Windows | macOS | Linux" />
</p>

<p>
  <a href="./README.md">English</a> · <strong>简体中文</strong> · <a href="https://antigravity-plugins.github.io/#context-monitor">30 秒在线体验</a> · <a href="./INSTALL_FOR_AGENT.md">Agent 自动安装指引</a>
</p>

</div>

---

## 核心特性

**Context Monitor** 通过纯 **Python 3.10+ 标准库**读取 Antigravity 原生 `transcript.jsonl` 日志并配合轻量级生命周期钩子（`PreInvocation`、`PostInvocation`、`Stop`），完全不修改客户端核心程序文件（`app.asar`），运行时零外部网络请求：

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-zh-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/architecture-zh-light.svg" />
  <img src="assets/architecture-zh-dark.svg" alt="Context Monitor 架构图" width="100%" />
</picture>
</div>

1. **精确上下文窗口占用**
   - 直接解析 `transcript.jsonl` 中的 `input_tokens + cache_read_tokens + output_tokens`。
   - 实时计算相对软提醒线（支持 `150k / 200k / 500k / 1M` 一键切换，默认 `200k`）和 `1M`（`1,048,576`）上下文上限的真实占比，接近阈值时自动提示 `/compact`。
2. **三路缓存命中率统计**
   - 清晰拆解 **缓存读取（Cache Read）**、**未缓存新增输入（Uncached New Input）** 与 **模型输出（Output）** 占比。
   - 同时计算 **最新单步命中率**、**会话整体命中率** 与 **热身之后命中率**（跳过第 1 步冷启动），展示累计通过缓存节省的 Token 总量。
3. **API 等效额度消耗（`1 : 0.1 : 5` 比例口径）**
   - 按公开 API 单价比例折算为：`新增输入 × 1 + 缓存读取 × 0.1 + 模型输出 × 5`。
   - 同时展示 **上条 / 运行中本条指令整轮汇总**、**当前会话**、**今日**、**近 7 天** 与 **历史全部**（由增量 `history_cache.json` 秒级聚合）。
4. **毫秒级 `tok/s` 生成速度**
   - 通过 `PreInvocation` / `PostInvocation` / `Stop` 钩子记录毫秒级调用耗时（`Hook ms`），历史无钩子步骤自动回退到日志时间戳差值（`日志 s`），展示最新步速度、会话加权均速与峰值速度。
5. **MCP 交互式实时仪表盘**
   - 自包含单文件 `dashboard.html`（`open_context_monitor` / `ui://context-monitor/dashboard.html`），支持在 Antigravity 右侧辅助面板（Aux Pane）或左侧全屏入口打开。
   - 每 2 秒自动轮询刷新、自动跟随当前活跃会话、自动适配宿主深浅色主题，内置上下文增长 / `tok/s` 双视图 SVG 趋势图与最近 30 步明细表。
6. **每轮零 Token 状态条**
   - 在每轮最终回复下方通过 `PostInvocation` 注入仅用户可见的一行摘要（`user_markdown`，`systemMessage` 置空，**不消耗任何模型上下文 Token**），可在面板底部随时开关。
7. **Windows 顶部栏常驻悬浮胶囊 *(Windows 原生增强)***
   - `topbar_overlay.pyw` 使用 DPI 自适应与 Win32 Chroma-Key 透明圆角渲染，自动贴合在 Antigravity 顶部栏空白区域，实时显示 `上下文 | 缓存 | tok/s | 上条/本条等效 | 今日等效`。
   - **左键单击**：展开/收起详细数据浮窗并点右上角 **`🎨 样式`** 实时切换 6 套主题预设、独立选色/调色盘、形状、尺寸、字体与透明度；
   - **按住左右拖动**：微调胶囊水平位置并自动保存；
   - **右键菜单**：快速刷新、重置位置、恢复默认样式或关闭胶囊（可通过底部开关或 `start_topbar.vbs` 重新唤起）。

---

## 跨平台支持矩阵

| 功能模块 | Windows | macOS | Linux | 说明 |
| :--- | :---: | :---: | :---: | :--- |
| **MCP 交互式实时面板** (`dashboard.html`) | ✅ | ✅ | ✅ | 通过 `server.py` 在 Aux Pane / 全屏展示 |
| **上下文、三路缓存与 `1:0.1:5` 等效额度分析** | ✅ | ✅ | ✅ | 纯 Python `>= 3.10` 标准库（`metrics.py`） |
| **每轮零 Token 状态条与 `Hook ms` 测速** | ✅ | ✅ | ✅ | `hooks_runner.py` + `hooks.json` |
| **跨平台一键安装器与 `doctor` 诊断** | ✅ | ✅ | ✅ | `install.ps1`、`install.sh`、`scripts/install.mjs`、`setup_local.py` |
| **顶部栏常驻悬浮胶囊** (`topbar_overlay.pyw`) | ✅ | — | — | Windows 原生 Win32 + Tkinter 增强特性（macOS/Linux 自动安全跳过） |

---

## 快速安装

### 环境要求
- **Python `>= 3.10`**（Windows 安装时请勿使用微软商店 `WindowsApps` 占位符，并勾选 **Add python.exe to PATH** 与 **tcl/tk**）。
- **Node.js `>= 20`** *（推荐用于跨平台 CLI 与零配置启动器；若无 Node，`install.ps1` / `install.sh` 也会自动回退到原生 Python 安装）*。

### 一键远程安装

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.ps1 | iex
```

**macOS / Linux (POSIX Shell)**
```sh
curl -fsSL https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.sh | sh
```

### 本地克隆与 CLI 管理

```sh
git clone https://github.com/antigravity-plugins/agy-context-monitor.git
cd agy-context-monitor

# 安装至 ~/.gemini/config/plugins/context-monitor（自动保留已有用户偏好设置）
node scripts/install.mjs install

# 体检诊断（检查 Python >= 3.10、tkinter、hooks.json、mcp_config.json 与 dashboard.html）
node scripts/install.mjs doctor

# 安装到自定义目录
node scripts/install.mjs install --target-dir /path/to/context-monitor

# 卸载插件目录（保留 plugin_data/context-monitor/settings.json 用户设置）
node scripts/install.mjs uninstall
```

> 亦可直接使用 Python 运行：`python3 -X utf8 -u setup_local.py [--doctor | --uninstall | --target-dir <dir>]`。

> **Glama MCP 目录与在线调试：** 可前往 [agy-context-monitor Glama 主页](https://glama.ai/mcp/servers/antigravity-plugins/agy-context-monitor) 浏览在线工具 Schema 与质量评分（TDQS），并通过 [MCP Inspector](https://glama.ai/mcp/inspector) 在线预览与调试。

> **免安装 30 秒在线试玩：** 直接打开 [**antigravity-plugins.github.io/#context-monitor**](https://antigravity-plugins.github.io/#context-monitor) 滑动调测 200K 上下文缓存节省与 `1:0.1:5` 等效额度，并前往旗舰总仓 **[antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins)** 点亮 ⭐ **Star**。

---

## 数据持久化与隐私安全

所有运行时计时与设置均严格保存在本地 `$PLUGIN_DATA` 目录（默认回退至 `~/.gemini/antigravity/plugin_data/context-monitor/`）：
- `settings.json`：状态条开关、顶部栏胶囊开关/偏移/样式配置与 `/compact` 提醒阈值
- `timings.jsonl`：毫秒级 Hook 调用耗时记录
- `active_session.json` / `active_invocations.json`：实时生成状态跟踪
- `history_cache.json`：今日 / 近 7 天 / 全部历史增量汇总缓存
- `overlay_status.json`：Windows 顶部胶囊运行心跳

插件运行时**不发起任何外部网络请求**。安全规范详见 [SECURITY.md](./SECURITY.md)。

---

## 开发与测试

```sh
# 运行全部 Python 单元测试与隐私/完整性校验
npm test

# 仅运行 Python 单元测试
node scripts/run-tests.mjs

# 重新构建自包含 dashboard.html（仓库已预构建）
python3 build_dashboard.py
```

更多说明见 [CONTRIBUTING.md](./CONTRIBUTING.md)、[CHANGELOG.md](./CHANGELOG.md) 与 [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md)。

---

## Antigravity 插件与技能套件矩阵

| 仓库 | 定位与职责 | 链接 |
| :--- | :--- | :--- |
| **antigravity-plugins** | 总仓索引、统一安装脚本与开源规范 | [antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins) |
| **agy-memory-harness** | 五轨项目隔离/全局共享记忆、技能工坊与实时轨迹翻译 | [antigravity-plugins/agy-memory-harness](https://github.com/antigravity-plugins/agy-memory-harness) |
| **agy-context-monitor** *(本仓库)* | 精确上下文占用、三路缓存命中率、`1:0.1:5` 等效额度与 `tok/s` 监控 | [antigravity-plugins/agy-context-monitor](https://github.com/antigravity-plugins/agy-context-monitor) |
| **agy-cua-desktop** | 5 级脚本优先桌面自动化、COM 内省与 Turbo 护栏 | [antigravity-plugins/agy-cua-desktop](https://github.com/antigravity-plugins/agy-cua-desktop) |
| **agy-github** | 零明文令牌代理 GitHub MCP、REST/GraphQL 与四级安全护栏 | [antigravity-plugins/agy-github](https://github.com/antigravity-plugins/agy-github) |

如果 `agy-context-monitor` 帮你实时看清缓存省下的开销，欢迎体验 [antigravity-plugins.github.io/#context-monitor](https://antigravity-plugins.github.io/#context-monitor) 并前往总仓 **[antigravity-plugins/antigravity-plugins](https://github.com/antigravity-plugins/antigravity-plugins)** 点亮 ⭐ **Star**！
