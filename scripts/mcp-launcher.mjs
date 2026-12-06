import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { findRealPython } from "./python-discover.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pluginRoot = path.resolve(__dirname, "..");
const serverPy = path.join(pluginRoot, "server.py");

const py = findRealPython({ rootDir: pluginRoot, preferTkinter: process.platform === "win32" });
if (!py) {
  process.stderr.write(
    "[context-monitor] Error: Python >= 3.10 is required (excluding WindowsApps stubs). " +
      "Install Python from https://www.python.org/downloads/ and run setup_local.py.\n"
  );
  process.exit(1);
}

const args = ["-X", "utf8", "-u", serverPy, ...process.argv.slice(2)];
const res = spawnSync(py.executable, args, {
  stdio: "inherit",
  windowsHide: true,
});

if (res.error) {
  process.stderr.write(`[context-monitor] Failed to start server.py: ${res.error.message}\n`);
  process.exit(1);
}
process.exit(res.status ?? 0);
