#!/usr/bin/env bash
# The long batch in one command (2026-11-19): downloading, reading and the chapters' heavy stages run as three lanes in
# parallel. Each lane is started if it is not running, finished items are skipped, so this can be run again at any time
# to restart or check.
#
#   batch.bat            start the lanes that are not running, then print where each one is
#   batch.bat status     print where each lane is, start nothing
#   batch.bat stop       stop the lanes (an item cut off halfway is redone on the next start)
#   batch.bat stop chapters   stop one lane only (chapters: the chapter pipeline and its detection; download, process)
#
# Lanes run as hidden background processes (they outlive the window); logs and state are in archive/detect/batch/.
#   download  straightbet8095 (archive/playlist_sb_ch*.txt) into recordings_sb, then the story channel
#             (archive/playlist_st_ch*.txt, height <= 1920) into recordings_st. download_playlists.sh: throttled; on
#             YouTube's bot block it waits and retries (30 min, growing to 2 h while the block lasts); it does not
#             give up.
#   process   every downloaded video of a source the pipeline can read (READABLE): normalise, OCR, segment, by two
#             workers in parallel; OCR waits while another GPU job runs (its own OCR is marked --by batch), so the
#             chapter lane's GPU stages go first. Once everything downloaded is read it waits for the download lane,
#             and ends when that has ended.
#   chapters  first, once: chapters 0-1's motions only (chapter_pipeline.py motions01; the lock opens for motions only,
#             relocked by hand afterwards), then their cards and motions again by the matchers (chapter_pipeline.py
#             rematch 01; every finished chapter gets its rematch when its turn comes). Then chapter by chapter (CHAPTERS, in order; one is finished before the next starts): waits until its
#             straightbet recordings are read, builds it (build_chapter.sh, staged), then runs chapter_pipeline.py:
#             publish, backgrounds, frame store, cards, motions, audio and effect scans, text verification (the
#             automated heavy stages; docs/notes/x4-chapter-pipeline.md lists what stays manual). A failed stage stops
#             the lane at that chapter: fix it, then start again (done stages are skipped).
#
# The story channel (st) is read for the chapters straightbet has no video of (READ_ST); its phone captures have their own
# geometry (normalize_recording.py, docs/notes/x5-story-channel.md). The rest of it is downloaded and left.
{ # the whole script is one block, read before it runs: editing the file cannot break a running copy
cd "$(dirname "$0")/../.." || exit 1
B=archive/detect/batch
mkdir -p "$B"
READABLE="sb st"
EVENTS="919 920 918 917 915 910 916 914 913 912 911"   # the event chapters, smallest first (2026-11-29)
READ_ST="5 6 7 8 $EVENTS"  # the story-channel chapters that are read (every event chapter builds from it since 2026-11-29)
SB_DIR="${REZELOS_REC_SB:-archive/recordings_sb}"
ST_DIR="${REZELOS_REC_ST:-archive/recordings_st}"
SB_ORDER="2 3 4 910 912 915 916 917"                                # then any other playlist_sb_ch*.txt
ST_ORDER="5 6 7 8 911 913 914 918 919 920 912 1 2 3 4 910 915 916 917"  # chapters with no straightbet video first
GPU_JOBS='text_qwen|read_hidden_lines|asr_voices|extract_home_voices|ocr_video|detect_tags|detect_states|run\.mjs detect'
CHAPTERS="2 3 4 5 6 7 8 $EVENTS"
                             # chapters with a build (build_chapter.sh); 5-8 from the story channel (rec_source.py). The event
                             # chapters (2026-11-29) build in event mode: event_cards.py matches each recording's plays to their
                             # section by text (the master data has no scenes for them). All from the story channel, which has
                             # every section (rec_source.py); the lane waits for each one's reading

lists_of() {          # a source's playlists in download / reading order
  local order f n seen=" "
  [ "$1" = sb ] && order=$SB_ORDER || order=$ST_ORDER
  for n in $order; do
    f=archive/playlist_$1_ch$n.txt; [ -f "$f" ] && { echo "$f"; seen="$seen$f "; }
  done
  for f in archive/playlist_$1_ch*.txt; do case "$seen" in *" $f "*) ;; *) echo "$f" ;; esac; done
}
ids_of() { cat $(lists_of "$1") | cut -d'|' -f1 | tr -d '\r' | awk 'NF && !seen[$0]++'; }
read_ids() {          # the videos of a source that are read
  local n
  if [ "$1" = sb ]; then ids_of sb; else for n in $READ_ST; do cut -d'|' -f1 "archive/playlist_st_ch$n.txt"; done | tr -d '
' | awk 'NF && !seen[$0]++'; fi
}
src_of_chapter() {      # as rec_source.py: an event chapter from the story channel when it has a playlist there
  if [ "$1" -ge 900 ] && [ -f "archive/playlist_st_ch$1.txt" ]; then echo st; return; fi
  [ -f "archive/playlist_sb_ch$1.txt" ] && echo sb || echo st
}
dir_of() { [ "$1" = sb ] && echo "$SB_DIR" || echo "$ST_DIR"; }
is_read() { [ -f "archive/ocr_units/$1_$2.json" ]; }
now() { echo "$*" > "$B/$LANE${W:+.w$W}.now"; }   # a worker (W set) has its own line
ps_count() { powershell -NoProfile -Command "$1" | tr -d '\r'; }
lane_running() {
  [ "$(ps_count "@(Get-CimInstance Win32_Process -Filter \"Name='bash.exe'\" | ? { \$_.CommandLine -match 'batch\.sh lane $1' }).Count")" != 0 ]
}
gpu_others() {
  ps_count "@(Get-CimInstance Win32_Process | ? { \$_.Name -match '^(python|node)' -and \$_.CommandLine -match '$GPU_JOBS' -and \$_.CommandLine -notmatch '--by batch' } | % { \$n = (\$_.CommandLine -split ' ' | ? { \$_ -match '\.(py|mjs)\$' } | select -first 1) -replace '.*[/\\\\]',''; if (\$n) { \$n } else { \$_.Name } } | select -unique) -join ', '"
}
wait_gpu() {
  local o
  while o=$(gpu_others) && [ -n "$o" ]; do now "waiting for the GPU (another job runs: $o)"; sleep 120; done
}

# ---- download lane
lane_download() {
  echo "== started $(date)"
  COOKIES_BROWSER=firefox COOKIES_FLAG=$B/download.cookies MAX_BLOCKS=0 STATUS=$B/download.now MAXH=1440 analysis/scripts/download_playlists.sh "$SB_DIR" $(lists_of sb) || exit
  local f
  for f in $(lists_of st); do
    # straightbet videos that failed (a clash, a network error) are retried before each story-channel playlist, so a
    # chapter being read does not wait for the whole story channel
    COOKIES_BROWSER=firefox COOKIES_FLAG=$B/download.cookies MAX_BLOCKS=0 STATUS=$B/download.now MAXH=1440 analysis/scripts/download_playlists.sh "$SB_DIR" $(lists_of sb) || exit
    COOKIES_BROWSER=firefox COOKIES_FLAG=$B/download.cookies MAX_BLOCKS=0 STATUS=$B/download.now MAXH=1920 analysis/scripts/download_playlists.sh "$ST_DIR" "$f" || exit
  done
  now "finished $(date '+%m-%d %H:%M')"
  echo "== finished $(date)"
}

# ---- process lane
# WORKERS workers each take one video through normalise -> OCR -> segment. One is usually normalising (CPU) while the
# other runs OCR, and two OCRs at once read ~15% more than one (2026-11-19, docs/notes/x1-coverage.md: speed).
WORKERS=2
undo_partial() {          # a step file per worker, "src id step" while the step runs: a cut-off step's output is partial
  local f src id step
  for f in "$B"/process.step*; do
    [ -f "$f" ] || continue
    read -r src id step < "$f"
    echo "redoing $step of ${src}_$id (cut off last time)"
    drop_output "$src" "$id" "$step"
    rm -f "$f"
  done
}
drop_output() {           # drop_output <src> <id> <step>
  case $3 in
    normalise) rm -f "archive/recordings/$1_$2.mp4" ;;
    ocr) rm -f "archive/ocr_raw/$1_$2.jsonl" "archive/ocr_raw/$1_$2.thumbs.npy" ;;
    segment) rm -f "archive/ocr_units/$1_$2.json" ;;
  esac
}
run_step() {              # run_step <src> <id> <step> <command...>   (in a worker: W is set)
  local src=$1 id=$2 step=$3 f="$B/process.step.w$W"; shift 3
  echo "$src $id $step" > "$f"
  if ! "$@" </dev/null; then
    echo "FAILED $step ${src}_$id"
    drop_output "$src" "$id" "$step"
    rm -f "$f"; echo "${src}_$id $step" >> "$B/process.failed"; return 1
  fi
  rm -f "$f"
}
read_one() {              # read_one <src> <id>: normalise, OCR, segment (the source decides the geometry)
  local src=$1 id=$2 v="archive/recordings/$1_$2.mp4"
  export PYTHONIOENCODING=utf-8
  [ -f "$v" ] || run_step "$src" "$id" normalise python -I analysis/scripts/normalize_recording.py "${src}_" "$(dir_of "$src")/$id.mp4" || return 1
  if [ ! -f "archive/ocr_raw/${src}_$id.jsonl" ]; then
    wait_gpu
    now "reading $src $id: OCR"
    run_step "$src" "$id" ocr .venv/Scripts/python -I analysis/scripts/ocr_video.py "$v" archive/ocr_raw --by batch || return 1
  fi
  run_step "$src" "$id" segment python -I analysis/scripts/segment_ocr.py "archive/ocr_raw/${src}_$id.jsonl" "archive/ocr_units/${src}_$id.json"
}
todo_ids() {              # todo_ids <src>: "i total id" of downloaded, unread, not failed videos
  local total i=0 id
  total=$(read_ids "$1" | wc -l)
  for id in $(read_ids "$1"); do
    i=$((i+1))
    is_read "$1" "$id" && continue
    grep -q "^$1_$id " "$B/process.failed" && continue
    [ -f "$(dir_of "$1")/$id.mp4" ] && echo "$i $total $id"
  done
}
worker() {                # in a subshell with W set: claims videos (a directory per video; mkdir is atomic) until none is left
  local src i total id
  for src in $READABLE; do
    while read -r i total id; do
      mkdir "$B/claim/${src}_$id" 2>/dev/null || continue
      is_read "$src" "$id" && continue
      now "reading $src $i/$total $id"
      echo "w$W read ${src}_$id $(date '+%H:%M')"
      read_one "$src" "$id"
    done < <(todo_ids "$src")
  done
  rm -f "$B/process.w$W.now"
}
chapter_read() {        # chapter_read <N>: "read total" of the chapter's recordings (its source's)
  local src; src=$(src_of_chapter "$1")
  local f=archive/playlist_${src}_ch$1.txt id r=0 t=0
  for id in $(cut -d'|' -f1 "$f" | tr -d '\r' | awk NF); do t=$((t+1)); is_read "$src" "$id" && r=$((r+1)); done
  echo "$r $t"
}
rematch() {               # rematch <01|N>: a finished chapter's cards, outfits, motions and faces again, once
  [ -f "$B/ch$1/rematch.done" ] && return 0
  now "chapter $1: cards, outfits, motions, faces again (chapter_pipeline.py rematch; archive/detect/batch/ch$1/)"
  echo "rematch chapter $1 $(date)"
  .venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py rematch "$1" && return 0
  now "stopped $(date '+%m-%d %H:%M'): chapter $1 rematch: $(cat "$B/ch$1/now" 2>/dev/null)"
  echo "== chapter $1 rematch stopped $(date)"
  return 1
}
retext() {                # retext <01|N>: a finished chapter's flagged texts and choices read by the local model, once
  [ -f "$B/ch$1/textq.done" ] && return 0
  now "chapter $1: flagged texts and choices read again (chapter_pipeline.py retext; archive/detect/batch/ch$1/)"
  echo "retext chapter $1 $(date)"
  .venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py retext "$1" && return 0
  now "stopped $(date '+%m-%d %H:%M'): chapter $1 retext: $(cat "$B/ch$1/now" 2>/dev/null)"
  echo "== chapter $1 retext stopped $(date)"
  return 1
}
# A chapter that stops (a failed stage, build, rematch or retext, or recordings not read) does not end the lane: it is
# recorded and the lane goes on with the next chapter; inside a chapter, chapter_pipeline.py keeps running every stage that
# does not need the failed one. A check that fails on a few single items flags them (ch<N>/flags.txt) and goes on (2026-11-29).
STOPPED=""
stop_chapter() {          # stop_chapter <N> <why>: noted, the lane goes on
  STOPPED="$STOPPED ch$1"
  now "chapter $1 stopped $(date '+%m-%d %H:%M'): $2"
  echo "== chapter $1 stopped $(date): $2"
}
lane_chapters() {
  echo "== started $(date)"
  local n r t cnt skip
  # chapters 0-1 (locked, built by hand): their motions only, redone once (2026-11-20, straightbet read at x1 and face
  # motions; the lock opens for the motion field only and is closed by hand: apply_detections.py --relock)
  if [ ! -f "$B/ch01/final.done" ]; then
    now "chapters 0-1: motions only (chapter_pipeline.py motions01; archive/detect/batch/ch01/)"
    echo "motions chapters 0-1 $(date)"
    if ! .venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py motions01; then
      stop_chapter 01 "motions: $(cat "$B/ch01/now" 2>/dev/null)"
    fi
  fi
  # chapters 0-1 and then every finished chapter: characters and motions by the matchers, once (chapter_pipeline.py rematch)
  rematch 01 || stop_chapter 01 "rematch: $(cat "$B/ch01/now" 2>/dev/null)"
  retext 01 || stop_chapter 01 "retext: $(cat "$B/ch01/now" 2>/dev/null)"
  for n in $CHAPTERS; do
    skip=""
    while read -r r t < <(chapter_read "$n") && [ "$r" != "$t" ]; do
      if lane_running process; then
        now "chapter $n: waiting for its reading ($r/$t read)"; sleep 300
      else
        stop_chapter "$n" "$r/$t recordings read and the reading lane is not running"; skip=1; break
      fi
    done
    [ -n "$skip" ] && continue
    cnt=$t
    if [ "$(cat "$B/built_ch$n" 2>/dev/null)" != "$cnt" ]; then
      wait_gpu
      now "chapter $n: building, staged (build_chapter.sh; log archive/detect/build_chapter_ch$n.log)"
      echo "build chapter $n $(date)"
      if analysis/scripts/build_chapter.sh "$n" > "archive/detect/build_chapter_ch$n.log" 2>&1; then
        echo "$cnt" > "$B/built_ch$n"
      else
        stop_chapter "$n" "build FAILED (archive/detect/build_chapter_ch$n.log)"; continue
      fi
    fi
    if [ -f "$B/ch$n/final.done" ] && { [ -f "$B/ch$n/rematch_backup" ] || [ ! -f "$B/ch$n/states.done" ]; }; then rematch "$n" || { stop_chapter "$n" "rematch: $(cat "$B/ch$n/now" 2>/dev/null)"; continue; }; fi
    # finished before the text stage existed (2026-11-25): that stage alone; a new chapter runs it inside the pipeline
    if [ -f "$B/ch$n/final.done" ]; then retext "$n" || { stop_chapter "$n" "retext: $(cat "$B/ch$n/now" 2>/dev/null)"; continue; }; fi
    now "chapter $n: heavy stages (chapter_pipeline.py; archive/detect/batch/ch$n/)"
    echo "pipeline chapter $n $(date)"
    if ! .venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py run "$n"; then
      stop_chapter "$n" "$(cat "$B/ch$n/now" 2>/dev/null)"
    fi
  done
  if [ -n "$STOPPED" ]; then
    now "finished $(date '+%m-%d %H:%M') with stopped chapters:$STOPPED (batch.bat status; fix, then batch.bat start chapters)"
    echo "== finished $(date) with stopped chapters:$STOPPED"
  else
    now "finished $(date '+%m-%d %H:%M')"
    echo "== finished $(date)"
  fi
}
lane_process() {
  echo "== started $(date)"
  : > "$B/process.failed"
  rm -f "$B"/process.w*.now
  undo_partial
  while true; do
    local src id left=0 w
    rm -rf "$B/claim"; mkdir -p "$B/claim"
    now "reading with $WORKERS workers"
    for w in $(seq 1 $WORKERS); do ( W=$w; worker ) & done
    wait
    for src in $READABLE; do
      for id in $(read_ids "$src"); do
        is_read "$src" "$id" || grep -q "^${src}_$id " "$B/process.failed" || left=$((left+1))
      done
    done
    [ $left -eq 0 ] && break
    if lane_running download; then
      now "waiting for downloads ($left recordings to read once they are downloaded)"; sleep 300
    else
      now "stopped $(date '+%m-%d %H:%M'): $left recordings are not downloaded and the download lane is not running"
      echo "== stopped $(date)"; return
    fi
  done
  now "finished $(date '+%m-%d %H:%M')"
  echo "== finished $(date)"
}

# ---- front end
start_lane() {
  local bash_exe; bash_exe="$(cygpath -w /)bin\\bash.exe"
  [ -f "$(cygpath -u "$bash_exe")" ] || bash_exe=$(cygpath -w "$BASH")
  powershell -NoProfile -Command "Start-Process -WindowStyle Hidden -FilePath '$bash_exe' -WorkingDirectory '$(cygpath -w "$PWD")' -ArgumentList 'analysis/scripts/batch.sh lane $1'"
}
stop_lanes() {   # the lanes and what they started: Git Bash does not keep every child in the lane's process tree
  powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? { (\$_.Name -eq 'bash.exe' -and \$_.CommandLine -match 'batch\.sh lane|download_playlists\.sh|build_chapter\.sh') -or \$_.Name -eq 'yt-dlp.exe' -or (\$_.Name -eq 'python.exe' -and \$_.CommandLine -match 'normalize_recording|ocr_video|segment_ocr|chapter_pipeline|detect_tags|detect_states|text_qwen|verify_choices') -or (\$_.Name -eq 'node.exe' -and \$_.CommandLine -match 'run\.mjs detect') } | % { taskkill /T /F /PID \$_.ProcessId 2>\$null | Out-Null; \$_.ProcessId }" | tr -d '\r' | sed 's/^/stopped pid /'
}
stop_lane() {    # stop_lane <lane>: that lane and what it started (2026-11-20)
  local m
  case "$1" in
    download) m="(\$_.Name -eq 'bash.exe' -and \$_.CommandLine -match 'batch\.sh lane download|download_playlists\.sh') -or \$_.Name -eq 'yt-dlp.exe'" ;;
    process) m="(\$_.Name -eq 'bash.exe' -and \$_.CommandLine -match 'batch\.sh lane process') -or (\$_.Name -eq 'python.exe' -and \$_.CommandLine -match 'normalize_recording|ocr_video|segment_ocr')" ;;
    chapters) m="(\$_.Name -eq 'bash.exe' -and \$_.CommandLine -match 'batch\.sh lane chapters|build_chapter\.sh') -or (\$_.Name -eq 'python.exe' -and \$_.CommandLine -match 'chapter_pipeline|detect_tags|detect_states|text_qwen|verify_choices') -or (\$_.Name -eq 'node.exe' -and \$_.CommandLine -match 'run\.mjs detect')" ;;
    *) echo "usage: batch.bat stop [download|process|chapters]"; exit 1 ;;
  esac
  powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? { $m } | % { taskkill /T /F /PID \$_.ProcessId 2>\$null | Out-Null; \$_.ProcessId }" | tr -d '
' | sed 's/^/stopped pid /'
}
status() {
  local src lane total got read f n ids cnt r
  echo "== batch $(date '+%Y-%m-%d %H:%M')   (logs: $B/)"
  for lane in download process chapters; do
    if lane_running $lane; then s=running; else s="not running"; fi
    printf '%-9s %-12s %s\n' "$lane" "[$s]" "$(cat "$B/$lane.now" 2>/dev/null)"
    if [ "$lane" = chapters ]; then
      for f in "$B"/ch[0-9]*/now; do
        case "$f" in *_test/*) continue ;; esac
        [ -f "$f" ] && printf '  %-20s %s%s\n' "$(basename "$(dirname "$f")")" "$(cat "$f")" \
          "$([ -s "$(dirname "$f")/flags.txt" ] && echo "  [$(wc -l < "$(dirname "$f")/flags.txt") flagged: $(dirname "$f")/flags.txt]")"
      done
    fi
    if [ "$s" = running ]; then
      for f in "$B/$lane".w*.now; do [ -f "$f" ] && printf '  worker %-13s %s\n' "$(basename "$f" .now | sed 's/.*\.w//')" "$(cat "$f")"; done
    fi
  done
  for src in sb st; do
    total=0; got=0; read=0
    for id in $(ids_of "$src"); do
      total=$((total+1)); [ -f "$(dir_of "$src")/$id.mp4" ] && got=$((got+1)); is_read "$src" "$id" && read=$((read+1))
    done
    [ "$src" = sb ] && name="straightbet8095" || name="story channel  "
    [ "$src" = st ] && total=$(read_ids st | wc -l) && r="read $read (chapters $READ_ST: $total to read)" || r="read $read/$total"
    [ "$src" = st ] && total=$(ids_of st | wc -l)
    echo "$name  downloaded $got/$total, $r"
  done
  line="chapters "
  for f in $(lists_of sb) $(for n in $READ_ST; do echo archive/playlist_st_ch$n.txt; done); do
    n=${f##*_ch}; n=${n%.txt}; src=$(src_of_chapter "$n")
    case $f in *playlist_${src}_ch*) ;; *) continue ;; esac     # a playlist the chapter is not built from (the events' straightbet ones)
    ids=$(cut -d'|' -f1 "$f" | tr -d '\r' | awk NF); cnt=$(echo "$ids" | wc -l); read=0
    for id in $ids; do is_read "$src" "$id" && read=$((read+1)); done
    case $n in
      [2-8]|9[0-9][0-9]) if [ "$(cat "$B/built_ch$n" 2>/dev/null)" = "$cnt" ]; then b=", built"; elif grep -qx "build ch$n" "$B/process.failed" 2>/dev/null; then b=", BUILD FAILED"; else b=""; fi ;;
      *) b="" ;;
    esac
    line="$line  ch$n $read/$cnt$b"
  done
  echo "$line"
  [ -s "$B/process.failed" ] && echo "failed (retried on the next start): $(tr '\n' ' ' < "$B/process.failed")"
  # failures of the lane's latest start only (download_playlists.sh lists them indented after each playlist set)
  awk '/^== started/ { buf = "" } /^  / { buf = buf "download failed:" $0 "
" } END { printf "%s", buf }' "$B/download.log" 2>/dev/null | tail -5
  return 0
}

case "$1" in
  lane)
    LANE=$2
    exec >> "$B/$LANE.log" 2>&1
    lane_$LANE ;;
  status) status ;;
  start)            # start one lane only: batch.bat start download
    case " download process chapters " in *" $2 "*) ;; *) echo "usage: batch.bat start download|process|chapters"; exit 1 ;; esac
    if lane_running "$2"; then echo "$2 lane already running"; else start_lane "$2"; echo "$2 lane started"; fi ;;
  stop)
    if [ -n "$2" ]; then stop_lane "$2"; LANE=$2; now "stopped by hand $(date '+%m-%d %H:%M')"
    else stop_lanes; for LANE in download process chapters; do now "stopped by hand $(date '+%m-%d %H:%M')"; done; fi ;;
  "")
    for lane in download process chapters; do
      if lane_running $lane; then echo "$lane lane already running"; else start_lane $lane; echo "$lane lane started"; fi
    done
    sleep 3
    status ;;
  *) echo "usage: batch.bat [status|stop]"; exit 1 ;;
esac
exit
}
