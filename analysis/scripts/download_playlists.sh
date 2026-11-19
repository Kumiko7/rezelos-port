#!/usr/bin/env bash
# Download the videos of playlist files (lines "id|duration|title", map_sources.py) into a folder, nothing else:
# no normalising, no OCR (fetch_sb.sh does those for a chapter that is being processed). Re-runnable: files already
# there are skipped. A video that fails is listed at the end and the rest go on.
# usage: [MAXH=1920] analysis/scripts/download_playlists.sh <dir> <playlist>...
#   straightbet8095: /e/Projects/rezelos/recordings_sb   (1080x1440 game screen, 60 fps)
#   リゼロス　ストーリーなど: /e/Projects/rezelos/recordings_st   (phone screen, 60 fps; needs its own geometry)
# Throttled (sleeps between requests and videos). After ~200 unthrottled downloads on 2026-11-19 YouTube answered
# "Sign in to confirm you're not a bot" for a few hours: on that answer the script waits 30 min and retries, and stops
# after 3 such blocks in a row. MAXH caps the height (story channel 1920: ~0.7 GB/h instead of ~1.1 GB/h at 2400).
dir=$1; shift
mkdir -p "$dir"
failed=()
n=0
blocks=0
get() {
  yt-dlp -q --no-progress --no-warnings --js-runtimes node --sleep-requests 1 --sleep-interval 5 --max-sleep-interval 20 \
    -f "bv*[height<=${MAXH:-2400}]+ba/b" --merge-output-format mp4 -o "$dir/%(id)s.%(ext)s" -- "$1" </dev/null 2>&1 >/dev/null
}
for pl in "$@"; do
  for id in $(cut -d'|' -f1 "$pl"); do
    [ -n "$id" ] || continue
    [ -f "$dir/$id.mp4" ] && continue
    while true; do
      err=$(get "$id") && { n=$((n+1)); blocks=0; break; }
      rm -f "$dir/$id".*.part "$dir/$id".f*.*
      if echo "$err" | grep -q "not a bot"; then
        blocks=$((blocks+1))
        if [ $blocks -ge 3 ]; then
          echo "blocked 3 times in a row; stopping at $id ($(basename "$pl")). downloaded $n"
          exit 2
        fi
        sleep 1800
        continue
      fi
      failed+=("$id ($(basename "$pl")): $(echo "$err" | grep ERROR | head -1 | cut -c1-120)")
      break
    done
  done
done
echo "downloaded $n into $dir; failed ${#failed[@]}"
for f in "${failed[@]}"; do echo "  $f"; done
