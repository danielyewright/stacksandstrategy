#!/usr/bin/env bash
# Native local development (Git Bash, WSL, Linux, or macOS); no Docker.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$root"

# Parse only supported settings. Never source/execute .env contents.
if [[ -f .env ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    if [[ "$line" =~ ^[[:space:]]*(DATABASE_URL|JOURNAL_INVITE|COOKIE_SECURE)[[:space:]]*=[[:space:]]*(.*)$ ]]; then
      name="${BASH_REMATCH[1]}"
      value="${BASH_REMATCH[2]}"
      value="${value%"${value##*[![:space:]]}"}"
      if [[ "$value" == \"*\" || "$value" == \'*\' ]]; then
        value="${value:1:${#value}-2}"
      fi
      if [[ -z "${!name:-}" ]]; then export "$name=$value"; fi
    fi
  done < .env
fi
for name in DATABASE_URL JOURNAL_INVITE; do
  if [[ -z "${!name:-}" ]]; then
    printf 'Missing %s. Copy .env.example to .env and fill in local settings.\n' "$name" >&2
    exit 1
  fi
done
export COOKIE_SECURE="${COOKIE_SECURE:-0}"

if [[ -x api/.venv/bin/python ]]; then
  python="$root/api/.venv/bin/python"
elif [[ -f api/.venv/Scripts/python.exe ]]; then
  python="$root/api/.venv/Scripts/python.exe"
elif [[ "${OSTYPE:-}" == msys* || "${OSTYPE:-}" == cygwin* ]] && command -v python >/dev/null 2>&1; then
  # Windows may expose a nonfunctional Microsoft Store alias as python3.
  python="$(command -v python)"
elif command -v python3 >/dev/null 2>&1; then
  python="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  python="$(command -v python)"
else
  echo 'Python is required. Install Python and the API dependencies.' >&2
  exit 1
fi
"$python" scripts/check_dev.py
command -v node >/dev/null 2>&1 || { echo 'Node.js is required.' >&2; exit 1; }
[[ -f web/node_modules/vite/bin/vite.js ]] || { echo 'Install web dependencies: npm --prefix web install' >&2; exit 1; }
"$python" - <<'PY'
import socket
import sys
for port in (8000, 5173):
    with socket.socket() as listener:
        try:
            listener.bind(('127.0.0.1', port))
        except OSError:
            sys.exit(f'Port {port} is unavailable. Stop the existing service first.')
PY

# Separate job groups let cleanup include Uvicorn's reload worker.
set -m
pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do
    kill -TERM -- "-$pid" 2>/dev/null || true
  done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(cd api && exec "$python" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000) &
pids+=("$!")
(cd web && exec node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort) &
pids+=("$!")
printf '\nWeb: http://127.0.0.1:5173  API docs: http://127.0.0.1:8000/docs\n'
echo 'Press Ctrl+C to stop both services. Native PostgreSQL is managed separately.'
while true; do
  for pid in "${pids[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      status=0
      wait "$pid" || status=$?
      printf 'A development service exited (code %s). See its output above.\n' "$status" >&2
      exit 1
    fi
  done
  sleep 0.25
done
