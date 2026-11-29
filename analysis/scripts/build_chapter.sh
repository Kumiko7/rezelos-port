#!/usr/bin/env bash
# Build a later chapter's skeleton from its recordings (straightbet's, or the story channel's where there are none:
# rec_source.py; below sb stands for either), staged apart from the published data
# (2026-11-19, chapter 2 first). Run after fetch_sb.sh has read every recording of the chapter's playlist.
#
#   1. scene cards   -> archive/scene_cards_sb_chN.json   (sections and scenes per recording, from the master data)
#   2. anime clips   -> archive/movie_matches_sb_chN.json, movie_subs_sb_chN.json
#   3. voices        -> archive/voice/asr_chNN.json (Whisper, GPU), archive/detect/voice_hits.json (merged, CPU);
#                       skipped for a chapter with no voice pack (the event chapters)
#   4. build         -> archive/scenario_build_chN (staging), archive/build_report_chN.json
#   5. choices, voice placement, a scratch publish to archive/rebuild_chN/{scenario,rebuild/annotated}, structure
#
# Nothing here touches archive/scenario_build, archive/scenario or archive/rebuild/annotated: the chapter is published
# once its detection passes are ready (docs/notes/x2-chapter2-build.md). Voice packs must be decoded first
# (archive/voice/wav/advs_chapter0N_section*; cpk_extract.py + vgmstream-cli).
#
# usage: analysis/scripts/build_chapter.sh <N>     (from the project root)
set -e
N=$1
P=".venv/Scripts/python.exe -I -X utf8"
BASE="archive/server/common_GetBaseData/type=Adv,key=0.decoded.json"
SRC=${SRC:-$($P analysis/scripts/rec_source.py "$N" | tr -d '\r')}
PL=archive/playlist_${SRC}_ch$N.txt
ids=$(cut -d'|' -f1 "$PL")
missing=$(for id in $ids; do [ -f "archive/ocr_units/${SRC}_$id.json" ] || echo "$id"; done)
if [ -n "$missing" ]; then echo "not read yet: $missing"; exit 1; fi

echo "== scene cards"
if [ "$N" -ge 900 ]; then
  # an event chapter (910-920): no AdventureScene entries to match title cards against. Each recording's plays are
  # matched to their section by text (event_cards.py; one scene per section, a short replay is a choice reload)
  $P analysis/scripts/event_cards.py "$N" archive/scene_cards_${SRC}_ch$N.json --source "$SRC" > archive/detect/scene_cards_ch$N.log
  tail -3 archive/detect/scene_cards_ch$N.log
else
$P analysis/scripts/scene_cards.py "$BASE" "$N" archive/scene_cards_${SRC}_ch$N.json $(for id in $ids; do echo archive/ocr_raw/${SRC}_$id.jsonl; done) | tail -n +1 > archive/detect/scene_cards_ch$N.log
fi
echo "== anime clips"
$P analysis/scripts/match_movies.py archive/movies/thumbs_6fps_48.npz archive/movie_matches_${SRC}_ch$N.json \
  $(for id in $ids; do echo archive/ocr_raw/${SRC}_$id.thumbs.npy; done) > archive/detect/movies_ch$N.log
$P analysis/scripts/clip_subs.py archive/movie_matches_${SRC}_ch$N.json archive/ocr_raw archive/movie_subs_${SRC}_ch$N.json >> archive/detect/movies_ch$N.log
# two digits as the other scripts name it (asr_ch02 for 2, asr_ch910 for an event chapter)
NN=$(printf %02d "$N")
ASR=archive/voice/asr_ch$NN.json
packs=$(ls -d archive/voice/wav/advs_chapter${NN}_section* 2>/dev/null || true)
if [ -n "$packs" ]; then
  echo "== voices: transcription"
  $P analysis/scripts/asr_voices.py "$ASR" $packs > archive/detect/asr_ch$N.log 2>&1
  echo "== voices: search in the recordings"
  secs=$($P -c "
import json
b = json.load(open('$BASE', encoding='utf-8'))
print(' '.join(str(s['id']) for c in b['AdventureSection'] if c['chapter_id'] == $N for s in c['section_list']))")
  # the system Python: audio_fp.py needs scipy, which the venv does not have (2026-11-19: chapter 2's build stopped here)
  python -I -X utf8 analysis/scripts/locate_voices.py $secs > archive/detect/locate_voices_ch$N.log 2>&1
else
  # no story voice pack in the game for this chapter (the event chapters, 2026-11-23): nothing to transcribe or place
  echo "== voices: no packs (archive/voice/wav/advs_chapter${NN}_section*), skipped"
  [ -f "$ASR" ] || echo '{}' > "$ASR"
fi
echo "== build"
B=archive/scenario_build_ch$N
rm -rf "$B"
$P analysis/scripts/build_sections.py "$B" archive/build_report_ch$N.json --chapter "$N" --source "$SRC" > archive/detect/build_ch$N.log 2>&1
# no section built (2026-11-23: the event chapter 910, whose master data has no scenes to match the cards against) is a
# failure, not an empty chapter
if [ -z "$(ls "$B"/*.json 2>/dev/null)" ]; then echo "build: no section built for chapter $N (scene cards: archive/detect/scene_cards_ch$N.log)"; exit 1; fi
$P analysis/scripts/minor_choices.py "$B" >> archive/detect/build_ch$N.log 2>&1
python -I -X utf8 analysis/scripts/apply_voices.py "$B" "$ASR" archive/voice_report_ch$N.json >> archive/detect/build_ch$N.log 2>&1
grep "^heard" archive/detect/build_ch$N.log || true
$P analysis/scripts/finalize_rebuild.py "$B" --out archive/rebuild_ch$N
$P analysis/scripts/check_structure.py archive/rebuild_ch$N/scenario --chapter "$N" --json archive/detect/structure_ch$N.json | tail -3
