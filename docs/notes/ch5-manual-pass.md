# Chapter 5: the manual steps of X4, the effect review, and the lock (2026-12-01)

The checklist in `x4-chapter-pipeline.md` ("What stays manual, per chapter") on chapter 5 (第3章後編, 25 sections), the
first chapter built from the story channel's phone captures (`st_*`, AUTO play, one recording per choice path). Backup:
`archive/backup/ch5_manual_20261201_0930`.

## What the phone captures do differently

Each of these was a fault of the build or of a detector, found in this pass.

| Fault | Seen as | Fix |
| --- | --- | --- |
| A route name read left of x=250 was skipped | 5311 and 5312 never built | `scene_cards.py` `ROUTE_X` (150, 460) |
| A recording titled with a route name only | 10 recordings placed in the wrong section | `map_sources.py`: the section whose scenes carry the route, after the title matches |
| One clip in several sections' packs | 5311 voiced 94 of 222 lines | `voice_packs.py`; `apply_voices.py`, `locate_voices.py`, `voice_skeleton.py` |
| AUTO play types every line out | 125 half-typed lines, 24 readings doubled as unlabelled forks | `detect_partial.py` -> `archive/detect/partial_typed.json`, removed by the apply |
| Thinner, greyer digits on the points bar | most choice rewards unread (a 0 read as 「11」) | `detect_points.py`: lower ink thresholds for `st_*`, a bare stem is a 1 (39 -> 82 of 90 readings) |
| The recorder's memory crystal adds 90 to each reward | bar changes overstate the choice | `apply_detections.py` `CRYSTAL` (chapter 5: 知識, 勇気, 魅力) |
| The reward popup is the true reward | a loss is invisible on the bar while the stat is 0; 25 of 103 option rewards wrong | new override list `gains`; `MAX_GAIN_PHONE` 500 (5044:8, 5313:7 give ノリ 500) |
| A `???` name tab read as narration | those bubbles were never read as hidden lines | `read_hidden_lines.py` `speaker_of` |
| A dash bubble on a pale sky is below the bubble threshold | 5043's dash bubbles unseen | `find_line_gaps.py` `MIN_STD` 8; the closed state is `is_bubble`'s to reject |
| A 0.5 s clip placed on a long line | 5313:49 | `place_slot_clips.py`: a closed slot also needs a plausible length |

`batch.sh` counts `read_hidden_lines` among the GPU jobs, and 5042 has five `NOT_FOG` entries (below).

## Result

| | |
| --- | --- |
| Sections | 25 (5311 and 5312 built in this pass) |
| Lines | 4670 in 23 sections at the backup, 5183 in 25 at the lock (261 read hidden bubbles, 12 hand inserts) |
| Dead ends | 0 gaps, 2 route ends (5011:193, 5011:207) |
| Progression | 0 issues (5011:97 is locked by key 112101, 102 by 113101) |
| Wrong section | 0 lines |
| Structure | 0 hard errors |
| Story voice clips played nowhere | 4 of 1270 |
| Left to review | 0 |

## Step 2: links, lines, text

Overrides are tagged `ch5-manual`; each reason names the recording and the time.

- **19 links**: false forks dropped (a second reading of one bubble, a line the other recording lost, the copy a new
  insert replaces) and one relink (5311:222 -> 220).
- **Half-typed lines**: 149 removed by rule (125 caught while typing, 24 doubled readings), 41 more by hand from the
  frames (including five dash bubbles the hidden-line reader counted twice because the picture moved under them).
- **12 lines inserted by hand** (among them 5021's second showing of a line, 5041's two 愛してる bubbles with clips
  040119 / 040120, 5313:107's reply).
- **Hidden bubbles**: 261 lines placed from `hidden_lines.json`. 22 entries are set by hand (status `by hand`, with a
  reason) for 11 dash and cry bubbles that no reading kept. They go in that file and not in `insert`, because
  `build_data.py` cuts reference frames at OCR units and hidden lines only.
- **Text**: 59 lines' text and 46 speakers by hand (mostly narration that took a bubble row or a screen icon as the
  name). `text_fix.json`: 715 chapter 5 fixes applied (11 held ones accepted on the frame), 66 held because an override,
  a removal or a later reading had settled the line.

## Step 3: choices and rewards

No wiki list exists (chapter 4's note). 25 choices the build missed or crossed were read off the captures: options left
to right, the reply bubble's tail names the side taken. Rewards were checked against the popup under the points bar in
the recording that takes each option; 17 `gains` entries correct 25 options.

## Cards

- **Possessed Subaru** (5023, 5041, 5114:114-165, 5214:37-84; 69 lines): `subaru_petelgeuse01`, acts from the state
  matcher run with that card forced, and `AC_subaru_petelgeuse01_option02_on`. The model draws blood by default
  (`Param_blood` 1) and the frames show none; `option02_on` is the one that hides it (checked in the viewer).
- **The rest, from frame sheets**: the witch cultists (two and three side by side), the burning and the undead
  Petelgeuse (5042), the hooded boy (5031:148-215, `subaru_robe01` with the hood up), still pictures with no card,
  scholar, Julius / Ferris and Ricardo / Ferris pairs, Conwood, the red-haired cult woman, Emilia on a black screen
  (5042:111-115, which the fog detector read as fog: `NOT_FOG`, black background).

## Voices

78 lines voiced from closed slots (`voice-slot-ch5`), and 13 clips moved to the line they belong to (5013, 5114, 5213,
5214, 5311). Four clips play nowhere: 5013 wilhelm 010521, 5114 petelgeuse 010747, 5212 villagers 010443, 5313 rem
010453.

## Step 4: fog

No fog episode in chapter 5.

## Step 7: effects

Sheets decided and fed through `detect_quake.py review --chapter 5 --band`, `fx_review.py` (flash for `fx_flash01` and
`fx_flash02`, whites, sounds `--review`) and `review_commands.py`. 183 verdicts are in
`archive/detect/ch5_effect_verdicts.txt`.

- Quakes: 83 accepted, 71 rejected (the same rule as chapter 4).
- Other effects: `fx_flash02` 10, `fx_zangeki02` 6, `battle` 4, nothing 3, magic light 1, flash with slash 1,
  explosion 1, and one left open (5033:24, a red burst that matches no library effect looked at).

## Step 6: lock and checks

- Applied twice: chapters 0-5's published and annotated files are identical (one hash over all of them), and unchanged
  after the final stage.
- `--relock`: 168 sections, `LOCKED` covers `ch00[0-5]`.
- Field diff of the 23 sections that existed at the backup (by sighting): 264 lines added, 176 removed; of 4494 matched
  lines, `character` 111, `motion` 159, `command` 51, `voice` 36, `msg_text` 61, `msg_character` 44, `bg_picture` 5
  (the black screens), and the branch fields the links, choices and removals move (361 transitions, 48
  gains).
- Viewer compares on selected lines: the raised hood (5031:148-151), Emilia on black (5042:111-115), the possessed
  Subaru. Not checked in play mode (`run.bat`).

## Left open

Taken up the same day in `ch5-followup.md` (what is settled and what is still open is there):

- 5033:24's red burst, and the four clips above.
- 5031:60-61 tint the cards sepia; the data holds nothing for that.
- The text stage was not run again for lines this pass added; the hidden-line reader's own comparator checked those.

## For the other chapters

- Locked chapters: the 21 lines of 4042 and 2513:125 first suspected here are not the possessed model: their frames show
  `subaru01` with tear and hollow-eye motions (`ch5-followup.md`).
- Phone-capture chapters (6-8, events): `detect_partial.py` has run for chapter 5 only; `detect_points.py` ran before
  the digit fix, so run it again; check rewards against the popups; shared voice packs, `???` tabs and pale bubbles are
  fixed in code and take effect on a rerun. The 90-point crystal is verified for chapter 5 only.
- 7014's scene 6060 card, missed before `ROUTE_X`, needs that section rebuilt.
- E: has 73 GB free; the event chapters' frame stores will not all fit (ch911: 224 recordings, about 0.5 GB each).
