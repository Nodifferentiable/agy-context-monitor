# Context Monitor Plugin — Agent Auto-Install Guide

Follow these steps when installing or repairing `agy-context-monitor` (`context-monitor`) on a user's machine.

## Safety & Isolation Rules
1. **Never** create or leave temporary files inside the user's open project workspace; extract archives into OS temp (`$env:TEMP\cm_install` or `/tmp/cm_install`) and remove temp directories when done.
2. **Never** manually edit `~/.gemini/config/config.json` or call restricted state RPCs (`JetboxWriteState`, `InstallCustomization`). Placing the plugin under `~/.gemini/config/plugins/context-monitor/` enables automatic Antigravity discovery.
3. This plugin is 100% zero-intrusion and never modifies Antigravity core bundles (`app.asar`).

---

## Step 1: Run the Cross-Platform Installer

Prefer `scripts/install.mjs` (automatically skips broken `Microsoft\WindowsApps` stubs and locates real `Python >= 3.10`), or run `setup_local.py` directly with a verified Python `>= 3.10` interpreter.

### From a Cloned Repository (`agy-context-monitor/`)

#### Windows (PowerShell)
```powershell
# Using Node.js >= 20 wrapper (recommended)
node scripts/install.mjs install

# Or using the PowerShell installer
.\install.ps1
```

#### macOS / Linux (POSIX Shell)
```sh
# Using Node.js >= 20 wrapper (recommended)
node scripts/install.mjs install

# Or using the shell installer
sh install.sh
```

### Direct Python Fallback (If Node.js is not installed)

#### Windows (PowerShell)
```powershell
$candidates = @()
$cmdPy = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($cmdPy -and $cmdPy -notlike "*WindowsApps*") { $candidates += $cmdPy }
try {
  $py3 = (& py -3 -c "import sys; print(sys.executable)" 2>$null)
  if ($py3) { $candidates += $py3.Trim() }
} catch {}
foreach ($g in @(
  "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
  "$env:ProgramFiles\Python3*\python.exe",
  "$env:USERPROFILE\miniconda3\python.exe",
  "$env:USERPROFILE\anaconda3\python.exe",
  "C:\Python3*\python.exe"
)) {
  Get-Item $g -ErrorAction SilentlyContinue | ForEach-Object { $candidates += $_.FullName }
}
$validPy = $null
foreach ($c in ($candidates | Select-Object -Unique)) {
  if (Test-Path $c) {
    $out = & $c -c "import sys, tkinter; assert sys.version_info >= (3,10); print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { $validPy = $out.Trim(); break }
  }
}
& $validPy -X utf8 -u setup_local.py
```

#### macOS / Linux (POSIX Shell)
```sh
python3 -X utf8 -u setup_local.py
```

If no `Python >= 3.10` interpreter is available, instruct the user to install Python 3.12+ from `https://www.python.org/downloads/` (on Windows, check **Add python.exe to PATH** and **tcl/tk**) and re-run installation.

Confirm output JSON contains `"ok": true` and `"targetDir"` ends with `context-monitor`.
`setup_local.py` automatically:
- Copies runtime files to `~/.gemini/config/plugins/context-monitor/` (or `--target-dir <dir>`, or configures in-place if run inside `~/.gemini/config/plugins/`),
- Writes absolute paths for Python and `<target_dir>/hooks_runner.py` into `hooks.json` so hooks work regardless of host CWD,
- Preserves existing user settings in `~/.gemini/antigravity/plugin_data/context-monitor/settings.json`,
- Triggers Antigravity Language Server hot reload (`GetAllPlugins`, `RefreshMcpServers`, `GetMcpServerStates`) when `ANTIGRAVITY_CSRF_TOKEN` is present.

---

## Step 2: Run Diagnostics (`doctor`)

```sh
node scripts/install.mjs doctor
# Or: python3 -X utf8 -u setup_local.py --doctor
```

Confirm `"ok": true`, `"isWindowsAppsStub": false`, and valid `mcpConfig`, `hooksJson`, `dashboardHtml`, and `pluginManifest` checks. On Windows, confirm `"hasTkinter": true` for the top-bar floating capsule.

---

## Step 3: Trigger Hot Reload & Initial Activation (If Not Already Triggered)

If the installer ran outside an active Antigravity session (without `ANTIGRAVITY_LS_ADDRESS` / `ANTIGRAVITY_CSRF_TOKEN`), refresh MCP servers from Antigravity or call `context-monitor_monitor`'s `open_context_monitor` tool with `{}`.

### Windows Top-Bar Verification
Wait 2 seconds after activation and inspect `~/.gemini/antigravity/plugin_data/context-monitor/overlay_status.json` to verify `"running": true` and `"lastError": ""`.

---

## Step 4: Clean Up & Report

1. Remove any temporary extraction/clone folder (`$env:TEMP\cm_install` or `/tmp/cm_install`).
2. Summarize installation concisely for the user:
   - Installed path: `~/.gemini/config/plugins/context-monitor/`
   - Management link: `[context-monitor](customization://context-monitor)`
   - Surfaces available:
     - **Aux Pane / Fullscreen MCP Dashboard** (Windows / macOS / Linux): open via Aux Pane `+` -> **Context Monitor** or ask the agent `"open context monitor"`.
     - **Per-Turn Zero-Token Status Strip** (Windows / macOS / Linux): automatically appended to final replies via `user_markdown` (`0` context tokens consumed).
     - **Floating Top-Bar Capsule** (Windows): docks onto Antigravity's titlebar; left-click for details & `🎨 样式` theme customizer, drag horizontally to adjust position, right-click for quick actions.
