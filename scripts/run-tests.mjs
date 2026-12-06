import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { findRealPython } from "./python-discover.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pluginRoot = path.resolve(__dirname, "..");

const py = findRealPython({ rootDir: pluginRoot, preferTkinter: process.platform === "win32" });
if (!py) {
  console.error(
    "Error: Python >= 3.10 is required to run Python unit tests (excluding WindowsApps stubs)."
  );
  process.exit(1);
}

console.log(`[run-tests] Using Python ${py.version}: ${py.executable}`);
const res = spawnSync(
  py.executable,
  ["-X", "utf8", "-m", "unittest", "discover", "-s", "test", "-p", "test_*.py", "-v"],
  {
    cwd: pluginRoot,
    stdio: "inherit",
    windowsHide: true,
  }
);

if (res.error) {
  console.error(`Failed to execute unittest: ${res.error.message}`);
  process.exit(1);
}
process.exit(res.status ?? 0);
