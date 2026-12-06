#!/usr/bin/env node

import { spawnSync } from "node:child_process";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { collectPythonCandidates, findRealPython } from "./python-discover.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pluginRoot = path.resolve(__dirname, "..");
const setupPy = path.join(pluginRoot, "setup_local.py");

function printHelp() {
  console.log(`agy-context-monitor CLI

Usage:
  node scripts/install.mjs [command] [options]

Commands:
  install     Install or update plugin into ~/.gemini/config/plugins/context-monitor (default)
  update      Update existing installation while preserving user settings
  uninstall   Remove installed plugin files (preserves plugin_data settings)
  doctor      Verify Python >= 3.10, tkinter, hooks.json, mcp_config.json, and dashboard.html
  help        Show this help message

Options:
  --target-dir <dir>   Custom plugin installation directory
  --project <dir>      Validate project workspace directory context
  --doctor             Run diagnostics
  --uninstall          Uninstall from target directory
  -h, --help           Show this help message`);
}

const rawArgs = process.argv.slice(2);
if (rawArgs.includes("-h") || rawArgs.includes("--help") || rawArgs[0] === "help") {
  printHelp();
  process.exit(0);
}

let action = "install";
const forwardArgs = [];

for (let i = 0; i < rawArgs.length; i += 1) {
  const arg = rawArgs[i];
  if (i === 0 && ["install", "update", "uninstall", "doctor"].includes(arg)) {
    action = arg;
    continue;
  }
  if (arg === "--doctor") {
    action = "doctor";
    continue;
  }
  if (arg === "--uninstall") {
    action = "uninstall";
    continue;
  }
  if (arg === "--target-dir" || arg === "--project") {
    const nextVal = rawArgs[i + 1];
    if (!nextVal || nextVal.startsWith("--")) {
      console.error(`Error: ${arg} requires a directory path.`);
      process.exit(1);
    }
    forwardArgs.push(arg, nextVal);
    i += 1;
    continue;
  }
  if (arg.startsWith("--target-dir=") || arg.startsWith("--project=")) {
    forwardArgs.push(arg);
    continue;
  }
  console.error(`Error: Unknown argument '${arg}'. Run with --help for usage.`);
  process.exit(1);
}

const py = findRealPython({ rootDir: pluginRoot, preferTkinter: process.platform === "win32" });
if (!py) {
  const checked = collectPythonCandidates(pluginRoot);
  if (action === "doctor") {
    console.log(
      JSON.stringify(
        {
          ok: false,
          action: "doctor",
          platform: process.platform,
          targetDir: path.join(os.homedir(), ".gemini", "config", "plugins", "context-monitor"),
          python: null,
          error: "No valid Python >= 3.10 found (WindowsApps stubs are excluded).",
          checkedCandidatesCount: checked.length,
          hint: "Install Python 3.10+ from https://www.python.org/downloads/ (enable PATH & tcl/tk on Windows).",
        },
        null,
        2
      )
    );
    process.exit(1);
  }
  console.error(
    "Error: Python >= 3.10 is required (WindowsApps stubs are excluded).\n" +
      "Install Python 3.10+ from https://www.python.org/downloads/ " +
      "(on Windows, check 'Add python.exe to PATH' and 'tcl/tk')."
  );
  process.exit(1);
}

const pyArgs = ["-X", "utf8", "-u", setupPy, action, ...forwardArgs];
const res = spawnSync(py.executable, pyArgs, {
  stdio: "inherit",
  windowsHide: true,
});

if (res.error) {
  console.error(`Error invoking setup_local.py: ${res.error.message}`);
  process.exit(1);
}
process.exit(res.status ?? 0);
