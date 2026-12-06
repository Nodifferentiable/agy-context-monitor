#!/usr/bin/env sh
set -eu

# agy-context-monitor one-command installer for macOS / Linux
# Local usage:
#   ./install.sh
#   ./install.sh --target-dir /path/to/context-monitor
#   ./install.sh --project /path/to/repo
#   ./install.sh doctor
#   ./install.sh uninstall
# Remote usage:
#   curl -fsSL https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.sh | sh

DEFAULT_REPO="https://github.com/antigravity-plugins/agy-context-monitor.git"
if [ -n "${HOME:-}" ]; then
  PLUGINS_DIR="${HOME}/.gemini/config/plugins"
else
  PLUGINS_DIR=""
fi

HAS_NODE20=0
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p "process.versions.node.split('.')[0]" 2>/dev/null || echo 0)"
  if [ "${NODE_MAJOR}" -ge 20 ] 2>/dev/null; then
    HAS_NODE20=1
  fi
fi

find_real_python() {
  for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
      if "$cmd" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
        "$cmd" -c "import sys; print(sys.executable)"
        return 0
      fi
    fi
  done
  for cand in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if [ -x "$cand" ]; then
      if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
        "$cand" -c "import sys; print(sys.executable)"
        return 0
      fi
    fi
  done
  return 1
}

HAS_SUBCMD=0
case "${1:-}" in
  install|update|uninstall|doctor|help|-h|--help)
    HAS_SUBCMD=1
    ;;
esac

is_valid_repo_dir() {
  dir="$1"
  [ -n "$dir" ] && [ -f "${dir}/plugin.json" ] && [ -f "${dir}/setup_local.py" ] &&
    grep -q '"name"[[:space:]]*:[[:space:]]*"context-monitor"' "${dir}/plugin.json" 2>/dev/null
}

run_installer() {
  repo_root="$1"
  shift
  if [ "${HAS_NODE20}" -eq 1 ] && [ -f "${repo_root}/scripts/install.mjs" ]; then
    if [ "${HAS_SUBCMD}" -eq 1 ]; then
      node "${repo_root}/scripts/install.mjs" "$@"
    else
      node "${repo_root}/scripts/install.mjs" install "$@"
    fi
    return $?
  fi

  PY_EXE="$(find_real_python || true)"
  if [ -z "${PY_EXE}" ]; then
    echo "Error: Python >= 3.10 (or Node.js >= 20 + Python >= 3.10) is required." >&2
    echo "Install Python 3.10+ from https://www.python.org/downloads/ and retry." >&2
    return 1
  fi

  if [ "${HAS_SUBCMD}" -eq 1 ]; then
    "${PY_EXE}" -X utf8 -u "${repo_root}/setup_local.py" "$@"
  else
    "${PY_EXE}" -X utf8 -u "${repo_root}/setup_local.py" install "$@"
  fi
}

SCRIPT_DIR=""
case "$0" in
  */*|*.sh)
    if [ -f "$0" ]; then
      case "$0" in
        */*) script_parent=${0%/*} ;;
        *)   script_parent=. ;;
      esac
      SCRIPT_DIR="$(CDPATH= cd -P "${script_parent:-/}" 2>/dev/null && pwd -P)" || SCRIPT_DIR=""
    fi
    ;;
esac

if [ -n "$SCRIPT_DIR" ] && is_valid_repo_dir "$SCRIPT_DIR"; then
  run_installer "$SCRIPT_DIR" "$@"
  exit $?
fi

if [ "${HAS_SUBCMD}" -eq 1 ] && [ "${1:-}" != "install" ] && [ -n "${PLUGINS_DIR}" ]; then
  for folder in context-monitor agy-context-monitor; do
    if is_valid_repo_dir "${PLUGINS_DIR}/${folder}"; then
      run_installer "${PLUGINS_DIR}/${folder}" "$@"
      exit $?
    fi
  done
fi

REPO_URL="${AGY_CONTEXT_MONITOR_REPO:-${DEFAULT_REPO}}"
case "$REPO_URL" in
  -*)
    echo "Error: Invalid AGY_CONTEXT_MONITOR_REPO value: repository URL must not start with '-'." >&2
    exit 1
    ;;
esac

if ! command -v git >/dev/null 2>&1; then
  echo "Error: git is required for remote installation." >&2
  exit 1
fi

TMP_CLONE="$(mktemp -d "${TMPDIR:-/tmp}/agy-context-monitor-install.XXXXXX")"
cleanup() {
  rm -rf "${TMP_CLONE}"
}
trap cleanup EXIT INT TERM

echo "Cloning agy-context-monitor from ${REPO_URL}..."
git clone --depth 1 -- "${REPO_URL}" "${TMP_CLONE}"

run_installer "${TMP_CLONE}" "$@"
