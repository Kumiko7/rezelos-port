#!/usr/bin/env bash
# Download the videos of playlist files (lines "id|duration|title", map_sources.py) into a folder, nothing else:
# no normalising, no OCR (fetch_sb.sh does those for a chapter that is being processed). Re-runnable: files already
# there are skipped. A video that fails is listed at the end and the rest go on.
# usage: analysis/scripts/download_playlists.sh <dir> <playlist>...
#   straightbet8095: /e/Projects/rezelos/recordings_sb   (1080x1440 game screen, 60 fps)
#   リゼロス　ストーリーなど: /e/Projects/rezelos/recordings_st   (1080x2400 phone screen, 60 fps; needs its own geometry)
dir=$1; shift
mkdir -p "$dir"
failed=()
n=0
for pl in "$@"; do
  for id in $(cut -d'|' -f1 "$pl"); do
    [ -n "$id" ] || continue
    [ -f "$dir/$id.mp4" ] && continue
    if yt-dlp -q --no-progress --no-warnings --js-runtimes node -f "bv*[height<=2400]+ba/b" --merge-output-format mp4 \
         -o "$dir/%(id)s.%(ext)s" -- "$id" </dev/null >/dev/null 2>&1; then
      n=$((n+1))
    else
      failed+=("$id ($(basename "$pl"))")
      rm -f "$dir/$id".*.part "$dir/$id".f*.*
    fi
  done
done
echo "downloaded $n into $dir; failed ${#failed[@]}"
for f in "${failed[@]}"; do echo "  $f"; done
