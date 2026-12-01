#!/bin/bash
# run.sh <device> [<device> ...]
# Rendert NXS-Device-Clips (hochkant 1080x1920) nach out/nxs_<device>_v<N>_hochkant.mp4
# Erwartet a-plugins unter $APLUGINS (Standard: ../a-plugins), wird sonst geklont.
cd "$(dirname "$0")"
ROOT=$(pwd)
APLUGINS=${APLUGINS:-$ROOT/../a-plugins}
PORT=${APLUGINS_PORT:-8095}
[ -d "$APLUGINS/.git" ] || git clone --depth 1 https://github.com/audiotool/a-plugins "$APLUGINS"
mkdir -p T out
cp loops/*.wav "$APLUGINS/site/media/loops/"
for d in "$@"; do
  curl -s -o /dev/null http://127.0.0.1:$PORT/ || (setsid nohup python3 -m http.server $PORT --bind 127.0.0.1 --directory "$APLUGINS/site" >/tmp/aplugins_srv.log 2>&1 & sleep 1)
  v=1; while [ -e out/nxs_${d}_v${v}_hochkant.mp4 ]; do v=$((v+1)); done
  rm -rf T/$d
  if timeout 400 python3 rec4.py $d T/$d > T/$d.log 2>&1 && timeout 400 python3 cut4.py $d T/$d out/nxs_${d}_v${v} >> T/$d.log 2>&1; then
    echo "OK $d v$v"
  else
    echo "FAIL $d (Log: T/$d.log)"
  fi
done
