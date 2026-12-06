## Summary

<!-- Describe what this PR changes and why. -->

## Checklist

- [ ] No email addresses, secrets, tokens, or personal machine paths introduced
- [ ] Preserved `"name": "context-monitor"` in `plugin.json`
- [ ] Cross-platform compatibility maintained (Win32/Tkinter code guarded with `sys.platform == "win32"`)
- [ ] `node scripts/run-tests.mjs` passes
- [ ] `npm test` passes
- [ ] `node scripts/install.mjs doctor` passes
