import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const PROBE_SNIPPET = [
  "import json, sys",
  "try:",
  "  import tkinter",
  "  tk = True",
  "except Exception:",
  "  tk = False",
  "print(json.dumps({'exe': sys.executable, 'ver': list(sys.version_info[:3]), 'tk': tk}))",
].join("\n");

export function isWindowsAppsPath(p) {
  return typeof p === "string" && p.toLowerCase().includes("windowsapps");
}

export function probePythonCandidate(candidate) {
  if (!candidate || isWindowsAppsPath(candidate)) {
    return null;
  }
  try {
    if (!fs.existsSync(candidate)) {
      return null;
    }
  } catch {
    return null;
  }

  const res = spawnSync(candidate, ["-c", PROBE_SNIPPET], {
    encoding: "utf8",
    windowsHide: true,
    timeout: 5000,
  });
  if (res.error || res.status !== 0 || !res.stdout) {
    return null;
  }

  try {
    const info = JSON.parse(res.stdout.trim());
    const ver = Array.isArray(info.ver) ? info.ver : [];
    const major = Number(ver[0] || 0);
    const minor = Number(ver[1] || 0);
    if (major < 3 || (major === 3 && minor < 10)) {
      return null;
    }
    const exe = typeof info.exe === "string" && info.exe ? info.exe : candidate;
    if (isWindowsAppsPath(exe)) {
      return null;
    }
    return {
      executable: exe,
      version: ver.join("."),
      hasTkinter: Boolean(info.tk),
    };
  } catch {
    return null;
  }
}

function collectGlobsWindows(baseDir, prefix) {
  const found = [];
  if (!baseDir || !fs.existsSync(baseDir)) {
    return found;
  }
  try {
    for (const entry of fs.readdirSync(baseDir, { withFileTypes: true })) {
      if (entry.isDirectory() && entry.name.toLowerCase().startsWith(prefix.toLowerCase())) {
        const py = path.join(baseDir, entry.name, "python.exe");
        if (fs.existsSync(py)) {
          found.push(py);
        }
      }
    }
  } catch {
    // Ignore unreadable directories
  }
  return found;
}

export function collectPythonCandidates(rootDir) {
  const candidates = [];
  const seen = new Set();

  function add(p) {
    if (!p || typeof p !== "string") return;
    const trimmed = p.trim();
    if (!trimmed || isWindowsAppsPath(trimmed)) return;
    const norm = process.platform === "win32" ? trimmed.toLowerCase() : trimmed;
    if (seen.has(norm)) return;
    seen.add(norm);
    candidates.push(trimmed);
  }

  if (rootDir) {
    const envJsonPath = path.join(rootDir, "python_env.json");
    if (fs.existsSync(envJsonPath)) {
      try {
        const parsed = JSON.parse(fs.readFileSync(envJsonPath, "utf8"));
        if (parsed && typeof parsed.python === "string") {
          add(parsed.python);
        }
      } catch {
        // Ignore corrupt python_env.json
      }
    }
  }

  add(process.env.AGY_CONTEXT_MONITOR_PYTHON);
  add(process.env.PYTHON);

  const bins =
    process.platform === "win32"
      ? ["python3.13.exe", "python3.12.exe", "python3.11.exe", "python3.10.exe", "python3.exe", "python.exe"]
      : ["python3.13", "python3.12", "python3.11", "python3.10", "python3", "python"];

  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    if (!dir || isWindowsAppsPath(dir)) continue;
    for (const bin of bins) {
      add(path.join(dir, bin));
    }
  }

  if (process.platform === "win32") {
    const pyLauncher = spawnSync("py", ["-3", "-c", "import sys; print(sys.executable)"], {
      encoding: "utf8",
      windowsHide: true,
      timeout: 3000,
    });
    if (!pyLauncher.error && pyLauncher.status === 0 && pyLauncher.stdout) {
      add(pyLauncher.stdout.trim());
    }

    const home = os.homedir();
    const localPrograms = process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "Programs", "Python") : "";
    for (const p of collectGlobsWindows(localPrograms, "Python3")) add(p);
    for (const p of collectGlobsWindows(process.env.ProgramFiles, "Python3")) add(p);
    for (const p of collectGlobsWindows("C:\\", "Python3")) add(p);
    add(path.join(home, "miniconda3", "python.exe"));
    add(path.join(home, "anaconda3", "python.exe"));
    if (process.env.LOCALAPPDATA) {
      add(path.join(process.env.LOCALAPPDATA, "miniconda3", "python.exe"));
      add(path.join(process.env.LOCALAPPDATA, "anaconda3", "python.exe"));
    }
  } else {
    const home = os.homedir();
    add("/opt/homebrew/bin/python3");
    add("/usr/local/bin/python3");
    add("/usr/bin/python3");
    add(path.join(home, ".pyenv", "shims", "python3"));
  }

  return candidates;
}

export function findRealPython({ rootDir = null, preferTkinter = process.platform === "win32" } = {}) {
  const candidates = collectPythonCandidates(rootDir);
  let fallback = null;

  for (const cand of candidates) {
    const probed = probePythonCandidate(cand);
    if (!probed) continue;
    if (!preferTkinter || probed.hasTkinter) {
      return { ...probed, checkedCount: candidates.length };
    }
    if (!fallback) {
      fallback = { ...probed, checkedCount: candidates.length };
    }
  }

  return fallback;
}
