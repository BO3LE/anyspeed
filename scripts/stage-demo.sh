#!/bin/bash
# Start the Stage demo on this laptop and stop it again with Ctrl+C.
#
#   scripts/stage-demo.sh           the Studio, the recognition API and the website; nothing can be spent
#   scripts/stage-demo.sh --live    the same, with ElevenLabs conversion switched on for this run
#   scripts/stage-demo.sh --dev     the website in development mode (no build; slower pages)
#
# Then open http://localhost:3000/stage
#
# --live does not spend anything by itself: a request still needs its tick-box and the confirmation
# on the page, and the Studio still checks that the account is on the Free plan before every call.
# The key is read by the Studio from services/studio/.env; this script never reads or prints it.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STUDIO="$ROOT/services/studio"
WEB="$ROOT/apps/web"
API="$ROOT/services/api"
API_PYTHON="${ANYSPEED_PYTHON:-/Applications/anaconda3/envs/anyspeed/bin/python}"
LOGS="$STUDIO/var/demo-logs"

LIVE=0
DEV=0
for arg in "$@"; do
  case "$arg" in
    --live) LIVE=1 ;;
    --dev) DEV=1 ;;
    *) echo "Unknown option: $arg (use --live or --dev)"; exit 2 ;;
  esac
done

for port in 3000 8000 8100; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use. The demo may already be running: open http://localhost:3000/stage"
    echo "Otherwise stop the program on that port first; this script stops only what it started."
    exit 1
  fi
done
[ -x "$STUDIO/.venv/bin/python" ] || { echo "The Studio's environment is missing: see services/studio/README.md"; exit 1; }
[ -d "$WEB/node_modules" ] || { echo "The website's packages are missing: run npm install in apps/web"; exit 1; }

mkdir -p "$LOGS"
PIDS=()
# Keep the Mac awake while the demo runs: asleep, a performance takes minutes instead of seconds.
# Closing the lid still puts it to sleep, so keep the lid open and the charger in.
if command -v caffeinate >/dev/null 2>&1; then caffeinate -dims -w $$ & fi
stop_all() {
  echo
  echo "Stopping the demo..."
  for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null; done
  wait 2>/dev/null
}
trap stop_all EXIT
trap 'exit 0' INT TERM

wait_for() {   # wait_for URL NAME SECONDS
  local tries=$(( $3 * 2 ))
  while [ $tries -gt 0 ]; do
    curl -s -o /dev/null -m 2 "$1" && return 0
    sleep 0.5; tries=$((tries - 1))
  done
  echo "$2 did not start. Its log: $LOGS"; return 1
}

# 1. The Studio (local only, 127.0.0.1:8100)
if [ $LIVE -eq 1 ]; then
  echo "Studio: ElevenLabs conversion is ON for this run (each request still asks before it spends)."
  ( cd "$STUDIO" && exec env STUDIO_ELEVENLABS_LIVE=1 STUDIO_ELEVENLABS_BASE_URL=https://api.elevenlabs.io STUDIO_PRESENTATION=1 \
      .venv/bin/python -m studio ) >"$LOGS/studio.log" 2>&1 &
else
  echo "Studio: ElevenLabs conversion is OFF. Nothing can be spent."
  ( cd "$STUDIO" && exec env STUDIO_ELEVENLABS_LIVE=0 STUDIO_ELEVENLABS_BASE_URL= .venv/bin/python -m studio ) >"$LOGS/studio.log" 2>&1 &
fi
PIDS+=($!)
wait_for http://127.0.0.1:8100/health "The Studio" 30 || exit 1

# 2. The recognition API (the other pages of the site use it)
if [ -x "$API_PYTHON" ]; then
  ( cd "$API" && exec env PYTHONPATH="$API" AUDIO_BASE_URL="${AUDIO_BASE_URL:-https://jciww4wlveblspet.public.blob.vercel-storage.com/previews}" \
      "$API_PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 ) >"$LOGS/api.log" 2>&1 &
  PIDS+=($!)
else
  echo "Recognition API: skipped ($API_PYTHON not found). The Stage does not need it."
fi

# 3. The website
export API_URL=http://127.0.0.1:8000 NEXT_PUBLIC_API_MOCK=0 NEXT_PUBLIC_STUDIO_URL=http://127.0.0.1:8100
if [ -f "$WEB/public/stage/pack/index.json" ]; then
  export NEXT_PUBLIC_STAGE_INDEX_URL=/stage/pack/index.json
  echo "Website: using the prepared performances in apps/web/public/stage/pack"
fi
if [ $DEV -eq 1 ]; then
  ( cd "$WEB" && exec npx next dev -p 3000 ) >"$LOGS/web.log" 2>&1 &
else
  echo "Website: building (about half a minute)..."
  ( cd "$WEB" && npx next build ) >"$LOGS/web-build.log" 2>&1 || { echo "The build failed. See $LOGS/web-build.log, or start with --dev"; exit 1; }
  ( cd "$WEB" && exec npx next start -p 3000 ) >"$LOGS/web.log" 2>&1 &
fi
PIDS+=($!)
wait_for http://localhost:3000/stage "The website" 90 || exit 1

echo
echo "Ready:  http://localhost:3000/stage"
echo "Keep this window open. Press Ctrl+C here to stop everything."
echo "Presenting: plug in the charger, keep the lid open, and disconnect AirPods (they can pause the song)."
wait
