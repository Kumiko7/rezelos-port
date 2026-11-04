#!/usr/bin/env bash
# Normalise, OCR and segment the straightbet8095 recordings (archive/recordings_sb/*.mp4,
# downloaded per archive/playlist_sb.txt). Re-runnable: finished steps are skipped.
# usage: analysis/scripts/process_sb.sh   (from the project root)
set -e
export PYTHONIOENCODING=utf-8
for src in archive/recordings_sb/*.mp4; do
  id=$(basename "$src" .mp4)
  python -I analysis/scripts/normalize_recording.py sb_ "$src"
  [ -f "archive/ocr_raw/sb_$id.jsonl" ] || .venv/Scripts/python -I analysis/scripts/ocr_video.py "archive/recordings/sb_$id.mp4" archive/ocr_raw | tail -1
  [ -f "archive/ocr_units/sb_$id.json" ] || python -I analysis/scripts/segment_ocr.py "archive/ocr_raw/sb_$id.jsonl" "archive/ocr_units/sb_$id.json"
done
