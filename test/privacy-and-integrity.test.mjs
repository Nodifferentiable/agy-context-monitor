import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

function walkFiles(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === ".git" || entry.name === "node_modules" || entry.name === "vendor" || entry.name === "__pycache__") {
      continue;
    }
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(full, out);
    } else if (entry.isFile()) {
      out.push(full);
    }
  }
  return out;
}

function globMatchesAny(pattern) {
  const normalized = pattern.replace(/\\/g, "/");
  if (!normalized.includes("*")) {
    return fs.existsSync(path.join(ROOT, normalized));
  }
  const dirPart = normalized.slice(0, normalized.lastIndexOf("/"));
  const extPart = normalized.slice(normalized.lastIndexOf("*"));
  const targetDir = path.join(ROOT, dirPart);
  if (!fs.existsSync(targetDir)) return false;
  return fs.readdirSync(targetDir).some((f) => f.endsWith(extPart.slice(1)));
}

test("1. All tracked files contain zero personal markers, secrets, or cross-plugin leaks, and non-bundled files contain zero emails", () => {
  const files = walkFiles(ROOT);
  const emailRe = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;

  // Build sensitive marker patterns dynamically so this test file itself stays clean.
  const personalLiterals = [
    ["c", "wh"].join(""),
    ["qq", ".com"].join(""),
    ["doun", "ment"].join(""),
    ["compile", "app"].join(""),
    ["npm", "mirror"].join(""),
    ["C:\\", "Us", "ers"].join(""),
    ["f:\\", "Doun", "ment"].join(""),
    ["E:\\", "Compile", "APP"].join(""),
    ["gh", "p_"].join(""),
    ["gh", "o_"].join(""),
    ["github_", "pat_"].join(""),
    ["agy", "-fast"].join(""),
  ];
  const tokenRe = new RegExp(
    [
      "\\b(?:",
      "gh[pousr]_[A-Za-z0-9_]{12,}|",
      "github",
      "_pat_[A-Za-z0-9_]{12,}|",
      "AKIA[0-9A-Z]{16}|",
      "sk",
      "-[A-Za-z0-9_-]{12,}",
      ")\\b",
    ].join("")
  );
  const pemHeader = ["-----BEGIN ", "PRIVATE KEY-----"].join("");
  const rsaHeader = ["-----BEGIN RSA ", "PRIVATE KEY-----"].join("");
  const sshHeader = ["-----BEGIN OPENSSH ", "PRIVATE KEY-----"].join("");

  for (const file of files) {
    const rel = path.relative(ROOT, file).replace(/\\/g, "/");
    if (rel === "python_env.json") continue;
    const content = fs.readFileSync(file, "utf8");
    const lower = content.toLowerCase();

    if (rel !== "dashboard.html") {
      assert.equal(emailRe.test(content), false, `Found email address in ${rel}`);
    }

    for (const marker of personalLiterals) {
      assert.equal(
        lower.includes(marker.toLowerCase()),
        false,
        `Found forbidden marker '${marker}' in ${rel}`
      );
    }

    assert.equal(tokenRe.test(content), false, `Found secret token literal in ${rel}`);
    assert.equal(content.includes(pemHeader), false, `Found private key header in ${rel}`);
    assert.equal(content.includes(rsaHeader), false, `Found RSA private key header in ${rel}`);
    assert.equal(content.includes(sshHeader), false, `Found OpenSSH private key header in ${rel}`);
  }
});

test("2. Manifest, MCP config, hooks.json, package.json, SVGs, shell scripts, and relative links pass strict integrity checks", () => {
  const plugin = JSON.parse(fs.readFileSync(path.join(ROOT, "plugin.json"), "utf8"));
  assert.equal(plugin.name, "context-monitor");
  assert.equal(plugin.version, "1.0.0");
  assert.equal(plugin.license, "MIT");
  assert.equal(plugin.repository, "https://github.com/antigravity-plugins/agy-context-monitor");
  assert.ok(plugin.$schema && plugin.author && plugin.author.name === "Nodifferentiable");
  assert.ok(!("email" in plugin.author));
  assert.ok(Array.isArray(plugin.keywords) && plugin.keywords.length >= 4);
  assert.ok(Array.isArray(plugin.suggestedPrompts) && plugin.suggestedPrompts.length === 3);
  assert.ok(fs.existsSync(path.join(ROOT, plugin.logo)));

  const mcp = JSON.parse(fs.readFileSync(path.join(ROOT, "mcp_config.json"), "utf8"));
  const srv = mcp.mcpServers?.monitor;
  assert.ok(srv && typeof srv.command === "string" && Array.isArray(srv.args));
  const entryRel = srv.args[0].replace(/^\$\{PLUGIN_ROOT\}\//, "");
  assert.ok(fs.existsSync(path.join(ROOT, entryRel)), `Missing MCP entrypoint: ${entryRel}`);

  const hooks = JSON.parse(fs.readFileSync(path.join(ROOT, "hooks.json"), "utf8"));
  const timer = hooks["context-monitor-timer"];
  assert.ok(timer && timer.enabled === true);
  for (const ev of ["PreInvocation", "PostInvocation", "Stop"]) {
    const cmd = timer[ev]?.[0]?.command;
    assert.ok(typeof cmd === "string" && cmd.length > 0, `Missing hook command for ${ev}`);
    assert.doesNotMatch(cmd, /[$%!<>|&`\\]/, `Hook command for ${ev} contains forbidden shell metacharacters`);
  }

  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
  assert.equal(pkg.name, "agy-context-monitor");
  assert.equal(pkg.version, "1.0.0");
  assert.ok(!pkg.dependencies || Object.keys(pkg.dependencies).length === 0);
  assert.ok(fs.existsSync(path.join(ROOT, pkg.bin["agy-context-monitor"])));
  for (const fileEntry of pkg.files || []) {
    assert.ok(globMatchesAny(fileEntry), `package.json files pattern matches nothing: ${fileEntry}`);
  }

  const skillPath = path.join(ROOT, "skills", "context-monitor", "SKILL.md");
  assert.ok(fs.existsSync(skillPath));
  assert.match(fs.readFileSync(skillPath, "utf8"), /^---\r?\nname:\s*context-monitor\r?\ndescription:/);

  for (const requiredFile of [
    "LICENSE",
    "CHANGELOG.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    ".gitignore",
    ".gitattributes",
    ".github/workflows/ci.yml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
    ".github/PULL_REQUEST_TEMPLATE.md",
    "README.md",
    "README.zh-CN.md",
    "INSTALL_FOR_AGENT.md",
    "dashboard.html",
  ]) {
    assert.ok(fs.existsSync(path.join(ROOT, requiredFile)), `Missing required file: ${requiredFile}`);
  }

  // Enforce LF on all .sh files
  for (const shName of fs.readdirSync(ROOT).filter((f) => f.endsWith(".sh"))) {
    const raw = fs.readFileSync(path.join(ROOT, shName), "utf8");
    assert.equal(raw.includes("\r"), false, `${shName} must use LF line endings only`);
  }

  // Validate all SVG assets
  const assetsDir = path.join(ROOT, "assets");
  const svgFiles = fs.readdirSync(assetsDir).filter((f) => f.endsWith(".svg"));
  assert.ok(svgFiles.length >= 7, "Expected logo + dark/light logo and bilingual architecture SVGs");
  for (const sf of svgFiles) {
    const rawSvg = fs.readFileSync(path.join(assetsDir, sf), "utf8").trim();
    assert.ok(rawSvg.startsWith("<svg"), `${sf} must start with <svg`);
    assert.ok(rawSvg.endsWith("</svg>"), `${sf} must end with </svg>`);
  }

  // Verify relative links & images in docs
  for (const docName of ["README.md", "README.zh-CN.md", "INSTALL_FOR_AGENT.md"]) {
    const docText = fs.readFileSync(path.join(ROOT, docName), "utf8");
    for (const m of docText.matchAll(/(?:\]\(|src="|srcset=")([^)"#\s]+)(?:[#"][^)"\s]*)?[)"]/g)) {
      const target = m[1];
      if (/^(?:https?:|mailto:|file:|customization:|#)/i.test(target)) continue;
      assert.ok(fs.existsSync(path.join(ROOT, target)), `${docName} broken relative reference: ${target}`);
    }
  }
});

test("3. MCP launcher starts server.py cleanly via stdio JSON-RPC", () => {
  const tmpData = fs.mkdtempSync(path.join(os.tmpdir(), "agy-cm-mcp-test-"));
  try {
    fs.writeFileSync(
      path.join(tmpData, "settings.json"),
      JSON.stringify({ topbarOverlayEnabled: false }),
      "utf8"
    );
    const reqs = [
      JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-03-26" } }),
      JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list" }),
    ].join("\n") + "\n";

    const res = spawnSync(
      process.execPath,
      [path.join(ROOT, "scripts", "mcp-launcher.mjs"), `--data-dir=${tmpData}`],
      {
        input: reqs,
        encoding: "utf8",
        windowsHide: true,
        timeout: 15000,
      }
    );
    assert.equal(res.status, 0, `mcp-launcher failed: ${res.stderr}`);
    const lines = res.stdout.trim().split(/\r?\n/).filter(Boolean).map((ln) => JSON.parse(ln));
    assert.equal(lines.length, 2);
    assert.equal(lines[0].result.serverInfo.name, "context-monitor");
    const toolNames = lines[1].result.tools.map((t) => t.name);
    assert.ok(toolNames.includes("open_context_monitor"));
  } finally {
    fs.rmSync(tmpData, { recursive: true, force: true });
  }
});
