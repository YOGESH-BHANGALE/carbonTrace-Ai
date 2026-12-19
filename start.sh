#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="${ROOT_DIR}/.runtime/node/bin:${PATH}"

if [ ! -x "${ROOT_DIR}/api/.venv/bin/uvicorn" ]; then
  echo "ERROR: Python venv not found at api/.venv. Run: python3 -m venv api/.venv && api/.venv/bin/pip install -r api/requirements.txt"
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  echo "ERROR: Node.js not found in PATH or .runtime/node/bin."
  exit 1
fi

cleanup() {
  echo ""
  echo "Stopping CarbonTrace AI services..."
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting CarbonTrace AI FastAPI backend on http://127.0.0.1:8000 ..."
(
  cd "${ROOT_DIR}/api"
  PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
API_PID=$!

echo "Waiting for backend health check..."
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "Backend is ready."
    break
  fi
  sleep 1
done

echo "Starting CarbonTrace AI Next.js dashboard on http://localhost:3000 ..."
(
  cd "${ROOT_DIR}/web"
  npm run start
) &
WEB_PID=$!

echo ""
echo "========================================================="
echo "  CarbonTrace AI is running!"
echo "  Dashboard : http://localhost:3000"
echo "  API Docs  : http://127.0.0.1:8000/docs"
echo "  Fixture   : http://127.0.0.1:8000/fixture/verify"
echo "  Press Ctrl+C to stop both services."
echo "========================================================="
wait
