#!/usr/bin/env bash
# CPU-16: set everything up on first use, then start the simulator.
#
#   bash run.sh          build the UI once and serve everything at http://localhost:8000
#   bash run.sh --dev    hot-reloading dev mode: API on :8000, UI on http://localhost:5173
#   bash run.sh --test   run the backend and frontend test suites
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
MODE="${1:-serve}"
PORT="${PORT:-8000}"   # e.g. PORT=8080 bash run.sh

say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }

# ---- Python ---------------------------------------------------------------
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    PY="$c"; break
  fi
done
[ -x backend/.venv/bin/python ] || {
  [ -n "$PY" ] || die "Python 3.11 or newer is required (https://www.python.org/downloads/)."
  say "Creating Python virtual environment in backend/.venv"
  "$PY" -m venv backend/.venv
}
VPY="$ROOT/backend/.venv/bin/python"
if ! "$VPY" -c 'import fastapi, uvicorn, pytest, httpx' 2>/dev/null; then
  say "Installing Python packages"
  "$VPY" -m pip install --quiet --upgrade pip
  "$VPY" -m pip install --quiet -r backend/requirements-dev.txt
fi

# ---- Node.js (system install, or a private copy in tools/node) -------------
if [ -x "$ROOT/tools/node/bin/node" ]; then export PATH="$ROOT/tools/node/bin:$PATH"; fi
need_node() {
  command -v node >/dev/null 2>&1 || die "Node.js 20 or newer is required (https://nodejs.org/)."
  [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 20 ] || die "Node.js 20 or newer is required (found $(node -v))."
  if [ ! -d frontend/node_modules ]; then
    say "Installing frontend packages"
    (cd frontend && npm ci --no-fund --no-audit)
  fi
}

case "$MODE" in
  serve)
    if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src frontend/index.html -newer frontend/dist/index.html -print -quit)" ]; then
      need_node
      say "Building the user interface"
      (cd frontend && npm run build --silent)
    fi
    say "CPU-16 is running at http://localhost:$PORT  (Ctrl+C to stop)"
    if [ -z "${NO_BROWSER:-}" ]; then
      (sleep 1.5 && { command -v open >/dev/null && open "http://localhost:$PORT" || xdg-open "http://localhost:$PORT" || true; } >/dev/null 2>&1) &
    fi
    cd backend && exec "$VPY" -m api --port "$PORT"
    ;;
  --dev)
    need_node
    say "API on http://localhost:8000, UI on http://localhost:5173  (Ctrl+C to stop both)"
    (cd backend && "$VPY" -m api --port 8000 --reload) &
    API_PID=$!
    trap 'kill $API_PID 2>/dev/null' EXIT INT TERM
    cd frontend && npx vite --port 5173 --open
    ;;
  --test)
    need_node
    say "Backend tests"; (cd backend && "$VPY" -m pytest)
    say "Frontend type check and tests"; (cd frontend && npx tsc --noEmit && npx vitest run)
    ;;
  *) die "unknown option '$MODE' (use --dev or --test, or nothing)";;
esac
