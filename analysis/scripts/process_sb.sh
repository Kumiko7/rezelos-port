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
# whole-set steps (cheap; re-run after more videos are processed)
units=$(ls archive/ocr_units/sb_*.json)
python -I analysis/scripts/match_movies.py archive/movies/thumbs_6fps_48.npz archive/movie_matches_sb.json \
  $(for u in $units; do echo archive/ocr_raw/$(basename $u .json).thumbs.npy; done)
python -I analysis/scripts/clip_subs.py archive/movie_matches_sb.json archive/ocr_raw archive/movie_subs_sb.json
python -I analysis/scripts/scene_cards.py "archive/server/common_GetBaseData/type=Adv,key=0.decoded.json" 0,1 \
  archive/scene_cards_sb.json $(for u in $units; do echo archive/ocr_raw/$(basename $u .json).jsonl; done)
