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
# MAX_BLOCKS=0 never stops (batch.sh): the wait grows by 30 min a block, up to 2 h.
# STATUS=<file>: the current video is written there ("i/total id playlist", or the block it is waiting out); batch.sh
# shows it.
# COOKIES_BROWSER=firefox (batch.sh, 2026-11-22): on a bot block the blocked video opens in that browser (to sign in to
# YouTube or pass its check there) and yt-dlp goes on with that browser's YouTube session (--cookies-from-browser), from
# 2 min later; blocked again with the session, the browser opens again (at most every 30 min) and the waits above apply.
# Until the first block no cookies are used. COOKIES_FLAG=<file> (batch.sh): written on that block, so later runs (one
# per playlist) start with the session instead of meeting the block again; delete it to go back to no cookies.
{ # the whole script is one block, read before it runs: editing the file cannot break a running copy
dir=$1; shift
mkdir -p "$dir"
failed=()
n=0
blocks=0
use_cookies=0
[ -n "$COOKIES_BROWSER" ] && [ -n "$COOKIES_FLAG" ] && [ -f "$COOKIES_FLAG" ] && use_cookies=1
opened=0          # when the browser was last opened (s since the epoch)
i=0
total=$(cat "$@" | cut -d'|' -f1 | grep -c .)
say() { [ -z "$STATUS" ] || echo "$*" > "$STATUS"; }
open_browser() {    # the blocked video in COOKIES_BROWSER (Windows resolves the name through App Paths)
  powershell.exe -NoProfile -Command "Start-Process '$COOKIES_BROWSER' 'https://www.youtube.com/watch?v=$1'" >/dev/null 2>&1
  opened=$(date +%s)
}
get() {
  local ck=()
  [ "$use_cookies" = 1 ] && ck=(--cookies-from-browser "$COOKIES_BROWSER")
  yt-dlp -q --no-progress --no-warnings --js-runtimes node --sleep-requests 1 --sleep-interval 5 --max-sleep-interval 20 "${ck[@]}" \
    -f "bv*[height<=${MAXH:-2400}]+ba/b" --merge-output-format mp4 -o "$dir/%(id)s.%(ext)s" -- "$1" </dev/null 2>&1 >/dev/null
}
for pl in "$@"; do
  for id in $(cut -d'|' -f1 "$pl"); do
    [ -n "$id" ] || continue
    i=$((i+1))
    [ -f "$dir/$id.mp4" ] && continue
    say "$i/$total $id ($(basename "$pl"))"
    while true; do
      err=$(get "$id") && { n=$((n+1)); blocks=0; break; }
      rm -f "$dir/$id".*.part "$dir/$id".f*.*
      if echo "$err" | grep -q "not a bot"; then
        if [ -n "$COOKIES_BROWSER" ] && [ "$use_cookies" = 0 ]; then
          # first block: the browser's YouTube session from now on, after a look in the browser
          use_cookies=1
          [ -z "$COOKIES_FLAG" ] || date > "$COOKIES_FLAG"
          open_browser "$id"
          say "$i/$total $id ($(basename "$pl")): YouTube's bot block; opened $COOKIES_BROWSER (sign in to YouTube / pass the check there), retrying with its session at $(date -d '+2 min' '+%H:%M')"
          sleep 120
          continue
        fi
        [ -n "$COOKIES_BROWSER" ] && [ $(( $(date +%s) - opened )) -ge 1800 ] && open_browser "$id"
        blocks=$((blocks+1))
        if [ "${MAX_BLOCKS:-3}" -gt 0 ] && [ $blocks -ge "${MAX_BLOCKS:-3}" ]; then
          echo "blocked $blocks times in a row; stopping at $id ($(basename "$pl")). downloaded $n"
          say "stopped $(date '+%m-%d %H:%M'): YouTube blocked $blocks times in a row at $i/$total $id; start again later"
          exit 2
        fi
        wait=$((blocks * 30 > 120 ? 120 : blocks * 30))
        say "$i/$total $id ($(basename "$pl")): YouTube's bot block (${blocks} in a row), retrying at $(date -d "+$wait min" '+%H:%M')"
        sleep $((wait * 60))
        continue
      fi
      failed+=("$id ($(basename "$pl")): $(echo "$err" | grep ERROR | head -1 | cut -c1-120)")
      break
    done
  done
done
echo "downloaded $n into $dir; failed ${#failed[@]}"
for f in "${failed[@]}"; do echo "  $f"; done
exit
}
