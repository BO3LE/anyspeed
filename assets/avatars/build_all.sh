#!/bin/sh
# Rebuild the four persona models and check them. Light work: one thread, low priority, no rendering.
#   sh assets/avatars/build_all.sh [persona ...]
set -eu
cd "$(dirname "$0")/../.."
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
[ "$#" -gt 0 ] || set -- rashed layan zayn nova
for persona in "$@"; do
  OMP_NUM_THREADS=1 nice -n 15 "$BLENDER" -b -t 1 --python-exit-code 1 --python "assets/avatars/$persona.py" 2>&1 | grep -E "^(wrote|$persona/|Error|Traceback|  File|[A-Za-z]*Error)" || true
done
python3 assets/avatars/check_glb.py
