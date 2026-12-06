# Contributing to `agy-context-monitor`

Thank you for helping improve Context Monitor!

## Development Setup

1. Clone the repository and verify Python `>= 3.10` and Node.js `>= 20` are installed:
   ```sh
   git clone https://github.com/antigravity-plugins/agy-context-monitor.git
   cd agy-context-monitor
   node scripts/install.mjs doctor
   ```
2. Run the full test suite before and after making changes:
   ```sh
   npm test
   ```
   This executes both:
   - Python unit tests (`node scripts/run-tests.mjs` -> `python -X utf8 -m unittest discover -s test -p "test_*.py" -v`)
   - Privacy & repository integrity checks (`node --test ./test/privacy-and-integrity.test.mjs`)

## Updating the Interactive Dashboard

If you edit the HTML/CSS/JS template in `build_dashboard.py`, rebuild `dashboard.html` cleanly:

```sh
python3 build_dashboard.py
```

`vendor/` is gitignored, while the prebuilt self-contained `dashboard.html` remains tracked so users never need npm at runtime.

## Coding & Hygiene Standards

- **Zero external runtime dependencies**: Keep `metrics.py`, `hooks_runner.py`, `server.py`, `setup_local.py`, and `scripts/*.mjs` strictly on Python/Node standard libraries.
- **Cross-platform compatibility**: Guard any Win32/Tkinter code (`ctypes.windll`, `wintypes`, `.vbs`) behind `sys.platform == "win32"`.
- **No personal data or secrets**: Never commit email addresses, tokens, keys, or personal machine paths (`test/privacy-and-integrity.test.mjs` enforces this automatically).
- **Preserve manifest identity**: Keep `"name": "context-monitor"` in `plugin.json` so existing users' `plugin_data/context-monitor` and MCP server IDs stay intact.
- **Line endings**: Keep `*.sh` strictly LF (`\n`).

## Submitting a Pull Request

1. Fork the repository and branch from `main`.
2. Add or update unit tests in `test/test_metrics_and_mcp.py`.
3. Ensure `npm test` and `node scripts/install.mjs doctor` pass cleanly.
4. Open a pull request using the repository PR template.
