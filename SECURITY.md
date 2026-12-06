# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :---: |
| `1.0.x` | ✅ |

## Privacy & Local-Only Telemetry Guarantees

- **Zero runtime outbound network requests**: `metrics.py`, `hooks_runner.py`, `server.py`, and `topbar_overlay.pyw` read only local Antigravity `transcript.jsonl` logs and write local state under `$PLUGIN_DATA` (`~/.gemini/antigravity/plugin_data/context-monitor/`).
- **Zero core client patching**: Context Monitor never modifies Antigravity's core `app.asar` or configuration databases.
- **No secret collection**: Transcript parsing aggregates numeric token counters (`input_tokens`, `cache_read_tokens`, `output_tokens`), step timestamps, and short display titles; no API keys or credentials are stored or transmitted.
- **Metacharacter-free default hooks**: Repository-root `hooks.json` avoids shell metacharacters (`$`, `%`, `!`, `<`, `>`, `|`, `&`, `` ` ``, `\`), and `setup_local.py` binds installed hooks strictly to resolved absolute paths.

## Reporting a Vulnerability

If you discover a security or privacy issue, please open a private security advisory on GitHub:

- https://github.com/antigravity-plugins/agy-context-monitor/security/advisories/new

Alternatively, for non-sensitive issues, file an issue at:

- https://github.com/antigravity-plugins/agy-context-monitor/issues
