#!/usr/bin/env bash
# Download, normalise, OCR and segment the straightbet8095 recordings of one playlist file
# (lines "id|duration|title"), one video at a time. Re-runnable: finished steps are skipped.
# Only the per-video steps; the whole-set steps of process_sb.sh (movie matches, clip subtitles,
# scene cards) are run by hand per chapter, since they rewrite files the published chapters read.
# usage: analysis/scripts/fetch_sb.sh <playlist> <download dir>   (from the project root)
# e.g.   analysis/scripts/fetch_sb.sh archive/playlist_sb_ch2.txt /e/Projects/rezelos/recordings_sb
set -e
export PYTHONIOENCODING=utf-8
list=$1; dir=$2
mkdir -p "$dir"
# downloads first, all of them, with download_playlists.sh's throttle and bot-block back-off (2026-11-19: a single
# yt-dlp call here stopped chapter 2 at 30 of 46 when YouTube blocked); then the rest from the local files
MAXH=1440 analysis/scripts/download_playlists.sh "$dir" "$list"
cut -d'|' -f1 "$list" | while read -r id; do
  [ -n "$id" ] || continue
  src="$dir/$id.mp4"
  [ -f "$src" ] || { echo "not downloaded: $id"; continue; }
  python -I analysis/scripts/normalize_recording.py sb_ "$src" </dev/null
  [ -f "archive/ocr_raw/sb_$id.jsonl" ] || .venv/Scripts/python -I analysis/scripts/ocr_video.py "archive/recordings/sb_$id.mp4" archive/ocr_raw </dev/null | tail -1
  [ -f "archive/ocr_units/sb_$id.json" ] || python -I analysis/scripts/segment_ocr.py "archive/ocr_raw/sb_$id.jsonl" "archive/ocr_units/sb_$id.json" </dev/null
  echo "done $id"
done
