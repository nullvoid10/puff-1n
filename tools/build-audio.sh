#!/usr/bin/env bash
# Re-runnable audio build. Downloads missing CC0 sources into raw/audio, then
# masters everything into public/audio + manifest.json + docs/credits-audio.md.
# Needs: ffmpeg, uv. Usage: tools/build-audio.sh [name ...]   (no names = everything)
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run -q --no-project --python 3.12 --with numpy --with scipy --with soundfile python tools/build_audio.py "$@"
