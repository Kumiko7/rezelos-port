# Chapter 6 onwards: what the session doing them needs to know (2026-12-01)

Chapters 6-8 and the event chapters (910-920) are built from the story channel's phone captures (`st_*`). Chapter 5
was the first of that kind to be finished by hand, and a second pass over chapters 1-5 the same day found faults no
report listed. Read `x4-chapter-pipeline.md` ("What stays manual, per chapter") first, then `ch5-manual-pass.md`;
this note lists only what is new or different.

## State on 2026-12-01

- Chapters 0-5 are locked. The second pass over 1-5 is in `ch5-followup.md`.
- Chapter lane (`batch.bat status`): chapters 6, 7, 8 and events 910, 915, 917-920 have finished their automated
  stages; 916 stopped at `textq`; 914, 913, 912 and 911 are not built. Flags to read:
  `archive/detect/batch/ch915/flags.txt` (2), `ch916` (2), `ch918` (1). The lane was stopped by hand at 14:37 for the
  chapter 5 work and **has not been restarted** (`bash analysis/scripts/batch.sh start chapters`). It runs for many
  hours: ask first, and see the disk limit below before it reaches 911.
- Reading: 656 of the story channel's recordings are read; the reading lane stopped at 20:28 over one chapter 912
  recording that is not downloaded.
- None of chapters 6-8 or the events has had a manual pass.
- Free space: C: 87 GB, E: 98 GB, F: 1.7 TB.
- **Ask the user before starting any run of about an hour or more**, with the estimate.

## Run these first, per chapter

Their lanes built them before the chapter 5 pass found these faults. None of them is a pipeline stage.

| Step | Command | Why |
| --- | --- | --- |
| Half-typed lines | `detect_partial.py N`, then the apply | AUTO play types every line out; chapter 5 had 149. Run for chapter 5 only |
| Reward digits | `detect_points.py` for the chapter's recordings again | the phone captures' thin digits were misread before the fix (39 -> 82 of 90 readings) |
| Hidden lines | step 2a of the x4 note | shared voice packs, `???` name tabs and pale-sky dash bubbles are fixed in code and take effect on a rerun |
| Sepia / negative | `detect_tint.py N`, then the apply | flashbacks play under `profileset,sepia`; the server data has none (below) |
| Backgrounds | `check_backgrounds.py N` | carried over on lines nothing measured (below) |
| Speaker boxes | `check_boxes.py N` | narration lines that kept a speaker (below) |
| Item cards | `scan_cutins.py N` | the event-strip detector finds under half of them (below) |

## What to look for

**Inserted lines** (hidden bubbles, hand inserts) take their neighbour's background, the matchers score them only
through `match_new_lines.py`, and the text stage cannot check most of them (no OCR unit). After every change of the
line set: `frame_store.py build <recordings> --add`, `match_new_lines.py --chapters N`, the apply,
`check_backgrounds.py N --inserted` (a minute), and a frame look at each new line for a tint.

**Sepia and negative screens.** `detect_tint.py` writes `archive/detect/tint.json`; the apply turns it into
`profileset,<name>` on the line and `profileset,off` after it, and the viewer grades the scene. It takes about 35
minutes a chapter (`--recheck`, minutes, rereads only listed lines after a rule change). Look at every run on frames:
the first rules took dim warm rooms (a prison, a vignette), black screens and lines before a tinted one as sepia
(`ch5-followup.md`). It skips flat screens, so a tinted card on black needs a `command` override (5043:81-82).

**Backgrounds.** `check_backgrounds.py` lists candidates; many are wide cards (Ricardo, Rom, Marcos) covering the side
strips, so look at each run on frames next to the proposed image. The usual real faults: an inserted line that took the
previous line's picture, a line before a still that took the still, a black or white screen under the neighbour's
background, and whole scenes of a section rebuilt without per-line detection (`_src.bg_score` null).

**Speakers.** A line whose frames show the navy narration box has no `msg_character`. The build gives some of them the
speaker of the dash bubble before them (the server row it matched). `check_boxes.py` lists candidates; check each at
t + 0.5 / 1.0 / 1.5 s and clear it by override. It reads most straightbet speech bubbles as `neither` (harmless), but
nearly every narration box as one.

**Item cards** (`playfx,adv_cutin_item<NNN>`). `scan_cutins.py` finds the card by its picture (score 0.95+) and the cue
`cutin_item01` by waveform (0.8-0.99; background 0.1-0.2); some cards are silent. Writing them (`command` override):

- bubble still up while the card shows: slot 2 of that line, `se,cutin_item01<br>playfx,adv_cutin_item<NNN>`, behind
  `wait,<ms>` when the card comes more than about 1 s after the typing (0.101 s a character);
- bubble gone, card on the old scene: slot 0 of the next line (slot 1 when the next line's character shows first);
- an `se` field already holding `cutin_item01` plays at the line's start: empty it and write the cue in the slot;
- never trust a published cut-in without a look: 5041:156 had one that belonged to 158.

**Voices.** For a clip that plays nowhere, correlate its waveform against the recordings of its section (band 200-5000
Hz, normalised per position): 0.8-0.98 is the clip, under 0.5 is noise. The wav may be silent (peak 0): nothing to
place (`advs_rem_005party_010453`). A hit with no line is a missing line.

**Missing lines the gap detector cannot see.** `find_line_gaps.py` reports no `bubble` where the run does not look like
its neighbours' boxes (a tinted or unusual scene), and drops a long gap with no run silently. Chapter 5 had five such
bubbles; they were found from an unplaced clip, a colour change and a silent stretch on a sheet. Enter them in
`archive/detect/hidden_lines.json` with status `by hand` (key `video|start`, `after` and `before` naming the
neighbours by sighting), not in `insert`: `build_data.py` cuts reference frames at OCR units and hidden lines only.

**Cards.** Chapter 5's possessed lines use `subaru_petelgeuse01` with `option02_on` (it hides the model's blood). The
cave in 4042 and 2513:125 turned out to be `subaru01` with tear and hollow-eye motions: choose between the two by the
state matcher's fit and the face on the frames, not by the story. Phone recordings were the matchers' only source for
the new models; a model drawn as an effect card (4061:20's `whitewhale01`) is not matched at all.

**Rewards.** Check every option against the popup under the points bar and correct with `gains` overrides (chapter 5:
25 of 103 wrong). The recorder's memory crystal that adds 90 to each reward is verified for chapter 5 only.

## Rules of thumb

- Decide everything on contact sheets from the frame store or `ffmpeg` grabs; every check above gives candidates, not
  facts.
- Shared overlays (`card_tags.json`, `states.json`, `commands.json`, `sfx_hits.json`, ...) hold several chapters, and
  the lanes may be writing another chapter's entries: restrict diffs and commits to your chapter's files.
- 7014 was built before `ROUTE_X` was widened; scene 6060's card was missed. Rebuild that section
  (`ch4-manual-pass.md`, "4061", for the procedure).

## Machine limits

- E: (frame store, later originals) had 98 GB free on 2026-12-01. A recording's frame store is about 0.5 GB:
  the event chapter 911 (224 recordings, about 110 GB) does not fit. Free space or move the store before its `frame_store` stage.
- RAM (32 GB): run the whole-recording scans (`detect_tint.py`, `scan_cutins.py`, audio correlation) one or two at a
  time, never beside the reading lane's OCR in numbers. Three at once made an OCR job fail on 2026-12-01.
- One GPU job at a time.
