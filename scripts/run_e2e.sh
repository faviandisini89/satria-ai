#!/usr/bin/env bash
# Starts the fake Gemini server and the app, runs the browser suite, then stops both.
set -u
cd "$(dirname "$0")/.."
python3 -m uvicorn scripts.fake_gemini_server:app --port 8765 >/tmp/satria-fake.log 2>&1 &
FAKE=$!
GEMINI_API_KEY=fake GEMINI_BASE_URL=http://127.0.0.1:8765 AI_MAX_RETRIES=1 python3 -m uvicorn app.main:app --port 8000 >/tmp/satria-app.log 2>&1 &
APP=$!
trap 'kill $FAKE $APP 2>/dev/null' EXIT
for i in $(seq 1 40); do
  curl -sf localhost:8000/api/health >/dev/null && curl -sf localhost:8765/_state >/dev/null && break
  sleep 0.5
done
python3 scripts/e2e.py "${1:-/tmp/shots}"
