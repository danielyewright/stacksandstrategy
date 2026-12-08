#!/usr/bin/env bash
# Native local development (Git Bash, WSL, Linux, or macOS); no Docker.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$root"
web_host=127.0.0.1
case "${1:-}" in
  --lan) web_host=0.0.0.0 ;;
  '') ;;
  *) echo 'Usage: bash dev.sh [--lan]' >&2; exit 1 ;;
esac
if [[ $# -gt 1 ]]; then
  echo 'Usage: bash dev.sh [--lan]' >&2
  exit 1
fi

# Parse only supported settings. Never source/execute .env contents.
if [[ -f .env ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    if [[ "$line" =~ ^[[:space:]]*(DATABASE_URL|JOURNAL_INVITE|COOKIE_SECURE|DISCORD_WEBHOOK_URL)[[:space:]]*=[[:space:]]*(.*)$ ]]; then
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
"$python" - "$web_host" <<'PY'
import socket
import sys
for port in (8000, 5173):
    with socket.socket() as listener:
        # Match Node/Uvicorn on Unix: recently closed browser connections can
        # remain in TIME_WAIT even after the server has stopped. An active
        # listener still prevents this bind (we do not enable SO_REUSEPORT).
        if sys.platform != 'win32':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((sys.argv[1] if port == 5173 else '127.0.0.1', port))
        except OSError:
            sys.exit(f'Port {port} is unavailable. Stop the existing service first.')
PY

# Separate job groups let cleanup include Uvicorn's reload worker.
set -m
pids=()
cleanup() {
  trap - EXIT
  trap '' INT TERM
  for pid in "${pids[@]}"; do
    kill -TERM -- "-$pid" 2>/dev/null || true
    kill -TERM "$pid" 2>/dev/null || true
  done
  # Bound shutdown: a reload worker or dev server may not finish on SIGTERM.
  for ((attempt=0; attempt<20; attempt++)); do
    running=0
    for pid in "${pids[@]}"; do
      if kill -0 -- "-$pid" 2>/dev/null || kill -0 "$pid" 2>/dev/null; then
        running=1
      fi
    done
    [[ "$running" == 0 ]] && break
    sleep 0.1
  done
  for pid in "${pids[@]}"; do
    kill -KILL -- "-$pid" 2>/dev/null || true
    kill -KILL "$pid" 2>/dev/null || true
  done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(cd api && exec "$python" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000) &
pids+=("$!")
(cd web && exec node node_modules/vite/bin/vite.js --host "$web_host" --port 5173 --strictPort) &
pids+=("$!")
printf '\nWeb: http://127.0.0.1:5173  API docs: http://127.0.0.1:8000/docs\n'
if [[ "$web_host" == 0.0.0.0 ]]; then
  echo 'Phone access: open a Network URL printed by Vite below on the same Wi-Fi network.'
fi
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
