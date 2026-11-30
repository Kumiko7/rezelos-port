# Lines the reader missed, found from the recordings (2026-11-29)

The reader drops some lines entirely: dash-only and ellipsis bubbles (――――。, ……？) have no letters it keeps, and a
few full lines are lost in the build (a reading merged into another copy, a unit dropped). Before this, chapters 0-2's
known cases came from the server data, which `build_sections.py` restored as lines with no sighting (tag `dash-lines`).
The server data is not trusted, so the recordings now decide both what is missing and what the server invented.

## Pipeline

1. `bubble_cache.py <videos> --workers 4`: the bubble text area of each recording (panel crop 600×200 at 652,100 of the
   1920×1080 normalised frame, 15 fps, 48×16 grey) in `archive/work/bubble/<video>.npy`. ffmpeg on CUDA; chapters 0-4
   (152 recordings) take about an hour. Decode once: everything below reads this cache.
2. `find_line_gaps.py --chapter 0,1,2 [--truth] [--out ...]` -> `archive/detect/line_gaps_chN-M.json`
   (`{meta, candidates, restored}`). Per recording, consecutive held lines (a published line's sighting -> its OCR
   unit) bound a gap. In the gap:
   - stable runs of the bubble signal (frame change under RUN_EPS 4) that look like A's or B's bubble (mean difference
     under SAME 12; two bubbles differ by 1-5, a bubble and the closed state by 60+), last HIDDEN_MIN 0.2 s and have text
     on them (std ≥ 15) are hidden bubbles. When A or B is a narration box, a run also counts when it looks like a run
     some held character line sits in (`held_pool`, sampled at the middle of that line's OCR unit): a character's bubble
     between two narration boxes is like neither neighbour (4053:69). Sampling at sighting + 0.5 s instead took the
     closed state over textured scenes (24 of 24 false).
   - verdict `bubble`: more hidden bubbles than the data has lines between A and B (`between`: the fewest on a path),
     and no battle, movie, choice or screen in the gap.
   - verdict `unheld`: OCR units in the gap that no line holds and that read like dialogue. The gap's hidden runs that no
     such unit overlaps are also given as a `bubble` candidate (2026-11-30): before, the unit verdict alone left them
     unread (4012:167-168, Emilia's two dash bubbles either side of Subaru's unheld 「――？ エミリアたん？」; 13 runs in
     12 gaps of chapters 0-4).
   - Inserted lines (`_src.override.inserted`: this pipeline's own finds and the hand inserts) are left out of the held
     lines and do not count in `between`: the gaps stay the build's, so a rerun gives the same runs under the same keys
     and the reader skips what it has read. Counted, a hidden line has no unit, its gap starts at its bubble's start,
     and a rerun after the 884 inserts found 456 runs, mostly the 0.4 s close-and-open between lines.
   - verdict `silent`: only when there is no cache; dead time above the recording kind's q95 change time + 0.6 s.
   - `restored`: each line restored from the server data, `seen` when its span holds bubbles of its own, `unseen` when
     it holds none.
3. `read_hidden_lines.py <line_gaps...json> --workers 4 --tries 2` -> `archive/detect/hidden_lines.json`
   (`{meta, lines: {"video|start": {...}}}`; entries already read are kept, so a run can stop and start again).
   - Speaker: the OCR name-tab row (box y 90-125, x 140-330) over the span, snapped to the closest speaker of the section
     (スパル -> スバル).
   - A frame whose bubble area is coloured is no bubble (90th-percentile saturation ≥ BUBBLE_SAT 60; bubbles 9-30,
     scenery behind a sprite fading in 93+): `no bubble`.
   - Unheld units: their own OCR text first, through `verify_text.verify_line`; then the model.
   - The local Qwen model reads the crop (text_qwen). Long readings count only when the comparator verifies them.
     Short ones (≤ 6 characters) are scored against the model's readings and the SHORT patterns (1-8 dashes, 1-6
     ellipses, っ/ッ/ん, ！/？/！？/！！/。): taken when all ink is explained, best ncc ≥ 0.4 and 0.05 ahead of the runner-up
     (`short fit`). The comparator's TAU_LINE 0.6 is for full lines; a 2-4 character bubble cannot reach it.
4. `apply_detections.py`: `hidden_inserts` turns each applied entry into an insert between its two neighbours, in the
   order the recording shows them, when A's branch leads straight to B or through inserted lines only (each reading then
   goes after the last of those the recording shows before it: 4012's two bubbles either side of the hand insert 515).
   The line overrides that name an inserted line
   (its voice) and the commands overlay (a quake during the bubble: 22 of chapter 4's moved onto new lines) are applied
   to the inserted lines right after the inserts; before, they ran first and missed them. A hidden line's id comes from
   its sighting (`HIDDEN_ID_BASE` 10000 + a hash of video and start), so lines read later do not renumber it; a hand
   insert's card counts as strong against the matchers. Chapters 0-4 are locked: diff, then `--relock`.

## What was found

- Restored dash lines (chapters 0-2, 17): 7 seen, 10 unseen. The 10 were never on screen (the server repeats a dash line
  the screen shows once: 0:15/16, 1048:226/227) and are now `remove` overrides tagged `dash-lines-unseen` (`video: null`,
  `text`): 0:16, 0:25, 0:61, 1001:12, 1024:47, 1026:43, 1048:201, 1048:227, 1048:237, 2044:74. 4053:69 (chapter 4's
  manual pass) is seen.
- Candidates: 510 hidden bubbles in chapters 0-2 and 515 in 3-4, plus 28 unheld units that pass `unit_taken`. A sample
  of 40 from the first detector: all real bubbles. After `held_pool`, a sample of 24 new ones: 17 real, 7 the closed
  state over the sky (the saturation check removes these).
- Reader (1054 entries, 4377 s for the first 930 on the GPU, then rescores): 831 short fit, 18 verified, 8 corrected,
  130 unread, 66 no bubble.
  - Three sheets of 30 accepted readings (the first run, the rescore's additions, the units): every one matched its frame.
  - The first pattern list read four `…………` bubbles as five ellipses (four was not in it) and had no 。.
  - 328 of the first run's 407 unread were a tie with the pick plus more ink (――――。, ―――――), which cannot be on the
    frame: such runners-up no longer block a pick (`short_pick`).
  - Left unread: three-line bubbles (――。/――――。/――――――――。), dark and faded frames, long lines the comparator
    calls ambiguous. 2064:201 and 4082:27 were of that last kind, with the OCR and the model agreeing; they are `insert`
    overrides tagged `line-gaps`.
- Unheld units: eight full lines in chapter 4 and two in chapter 2 were in no file and not in the server data (for
  example 4033:81, 4081:29, 4052:108, 4111:45, 4012:360, 4212:187; the number is the line before). A unit that is a
  neighbour's line half typed out is no line (`typing`; 1001's 「おお―一」), and a short fit on a unit is refused (2058's
  choice screen read as ――――). A gap with an unheld unit got no bubble verdict until 2026-11-30 (see step 2).
- Applied: 838 lines (ch1 25, ch2 339, ch3 135, ch4 339; 755 of them begin with ― or …). 12 were not placed (their
  neighbours are not adjacent in the data), 1 has a target with no sighting, 6 were the same bubble seen in a second
  recording of the same play (one recording per pair of neighbours; both inserted made the first unreachable). Chapters
  0-4 relocked; the field diff moved only the new lines and the branches to them, plus 4061's pending stage results
  (4061:50 black, six card quakes); `check_structure.py` hard errors as before (ch1 2, ch2 1).

## Notes for later chapters

- The bubble cache is per recording: `bubble_cache.py` on the chapter's recordings before the detector (the story
  channel's phone captures need their own crop; not done).
- The truth score (`--truth`) is 0 once the known lines are in the data: they hold their bubbles. `check_restored` is the
  test that counts.
- New lines start with the neighbour's card and no voice. For their frames, `build_data.py` puts the applied bubbles
  in the reference timelines (their run is their span) and `frame_store.py build <videos> --add` decodes only the missing
  moments (127 recordings, 7215 frames, 2026-11-29). Their cards and motions come from `match_new_lines.py` (inserted lines the tagger has no entry for yet): both
  matchers with `--keys` score only these lines and write only their entries (the tagger's decision reads the
  section's saved scores for the scene's ties); a check stops if any other entry moved. About 12 s a section. Their
  voices: `place_slot_clips.py` (x4 step 2a). Never a whole-section rematch for this: it would rescore every line of
  those sections and could move cards on lines nobody touched.
- A line found here is inserted by the apply, not by hand. Its cast is the neighbour's of the same speaker; run the
  matchers again (`chapter_pipeline.py rematch N`) for its card, face and motion, and the voice stage for a voice.
