#!/bin/bash
# Einmalig pro frischer Umgebung
pip install --break-system-packages -q playwright mido numpy pillow scipy
command -v google-chrome >/dev/null || python3 -m playwright install --with-deps chromium
command -v ffmpeg >/dev/null || (apt-get update -q && apt-get install -y -q ffmpeg)
