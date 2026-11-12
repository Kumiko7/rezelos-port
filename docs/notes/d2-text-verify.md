# D2 text verification: prototype (`analysis/scripts/verify_text.py`)

Status: prototype, not applied. Nothing in `archive/scenario` or `archive/rebuild` was touched. Results for the evaluation sample are in `archive/detect/text_verify_sample.json` (keys `"<video>|<t>"`). Scratch files, frames and contact sheets are under `C:\Users\edwin\AppData\Local\Temp\claude\f65cd2a248c9944a\3da6aa0e-849f-4170-95ca-2a7cc4320fe3\scratchpad\d2\`.

## How it works

For a line `(video, t)` (`_src.video`, `_src.t` in `archive/rebuild/annotated`):

1. **Frame.** `t` is the first sample of the line's OCR unit (`archive/ocr_units/<video>.json`, 6 samples/s). The text is fully typed at the end of the unit, so frames are taken at the unit's last three samples (and the middle for units over 1 s); the frame where the current text correlates best is used. Timestamps map 1:1 between `archive/recordings` (normalised, 30 fps) and `archive/recordings_sb` (native; same `-ss` time, no trimming in `normalize_recording.py`, confirmed by the exact overlay alignment below).
2. **Layout.** A port of the viewer's `TMPText` (`viewer/src/unityui.js`: `wrap` with kinsoku, `layout` auto-size 40 down to 24 in 0.25 steps, line pitch `(74 - 24)/37 em`, vertical middle, left aligned). Font: FOT-NewRodinProN-DB atlas alpha (`viewer/public/fonts/FOT-NewRodinProN-DB.{fnt,png}`), glyph quads from the `.fnt` (`xoffset`, `yoffset`, `xadvance`). Same metrics as the viewer, no fitting of font size or pitch.
3. **Geometry** (where each constant came from):
   - Screen 1080x1440; GUI frame 1080x1920 scaled 0.75, offset (135, 0): `viewer/src/player.js` (`k = min(W/1080, H/1920)`).
   - Text box top-left in GUI units, from the `adv_in_game_ui` prefab walked with the viewer's `rectIn` (checked in Python): `adv_tell_chara/txt_tell` (140, 249) size 800x136, TMP size 40 (auto 24..40), spacing -24, alignment 513, dark text; `adv_tell_system/txt_tell` (140, 215) size 800x150, fixed 40, white text (used when `msg_character` is empty).
   - Frame mapping (`Geom`): native sb 1.0 / 1.0; normalised sb 814/1080 horizontally and 0.75 vertically (`normalize_recording.py` scales 1080x1440 to 814x1080, which is not uniform); 01_-08_ (くりあ) 0.75 uniform, offset 3 px (2 from centring 810 in 814, 1 found by fit: every verified line has shift +1.0 with ox = 2, 0 with ox = 3).
   - Result: with the viewer's constants and zero fitted parameters the render lands on the frame to within the 0.5 px shift search for native sb (shift (0, 0) in 30 of 51 verified lines, (+-0.5, 0) in the rest).
4. **Ink map.** Darkness (or brightness for white text) relative to a local background (morphological close, glyph size), clipped to [0, 1], floor 0.12. Render = atlas alpha resampled per glyph (quarter-pixel cache), blurred 0.7 px (blur sweep 0.3 / 0.7 / 1.1: 0.7 separated best).
5. **Scores.**
   - per-glyph Dice overlap in the glyph window (coarse gate);
   - **margin** for an alternative string: `(E_alt - E_cur) / sum|R_cur - R_alt|`, E = L1 error against the ink map over the text region. +1: the frame is exactly the current render; 0: tie; negative: the alternative fits better. It looks only at the pixels where the two renders differ, which is what makes dakuten and small kana decidable. For one-glyph substitutions the glyph and its neighbours may sit up to 1 px off the line's shift (video resampling), both sides taking their best (`local_margin`); without that the margin of a correct 「は」 against 「ば」 swung between +0.5 and -0.3 with a half-pixel shift;
   - unexplained ink: share of frame ink with no render within 2.5 px (`left`), and the area of the largest connected unexplained patch (`blob`, catches a thin dropped dash).
6. **Alternatives** tried at every position: confusion table (small/large kana, dakuten and handakuten, 一/ー/―/－, 間/聞, 力/カ, 口/ロ, 二/ニ, へ/ヘ, 夕/タ, 工/エ, 卜/ト, 八/ハ, ソ/ン, シ/ツ, 」/！/？/。, ~/〜/～, half/full-width !? and digits, 、/。, a few more look-alikes), deletion of any character, 「 and 」 and a final ！？。、 added at paragraph ends, and the whole-string readings from the line's other sources (`_src.ocr`, `server_text`, OCR of the other sightings in `copies`). Loop: apply the alternative that explains the frame best among those with margin < -0.30 (up to 6 rounds), re-fit, re-evaluate.
7. **Verdict.** `verified`: no edit and every check passes. `corrected`: edits applied and every check passes. `unresolved`: a check fails. `skipped`: clip subtitles, no OCR unit. Checks: all glyph Dice >= 0.45; every alternative margin >= 0.05 (look-alike pairs, 一ー―－ ト卜 etc., only count when they win clearly, < -0.30, because the font draws them near-identically and the text must decide); `left` <= 0.03; `blob` <= 100 px^2; whole-line NCC >= 0.60; a frame with NCC < 0.3 (flowchart, menu, fade) is `unresolved: no dialogue text on the frame`.

CLI: `verify_text.py lines <section:index | text substring> [--native]`, `run <out.json> [--keys k.json] [--sections ...] [--native] [--workers N]`, `sheet <result.json> <out.png> [--verdict v] [--n N] [--keys k.json]` (frame, then red render over green ink with yellow where they agree, for the string as it stands and as corrected), `calib <truth.json> <out.json> [--native]`.

## Known-bad lines (all caught, native for sb frames)

| Section | Was | Now | Margin / how |
| --- | --- | --- | --- |
| 1009 | スハル、話か聞けたわ。 | スバル、話が聞けたわ | 。 -1.00, が -0.52, バ -0.43 |
| 1006 | こうしちやいらんねー | こうしちゃ… | ゃ -0.90 |
| 1011 | 冗談じゃね一つつの！ | 冗談じゃねーっつの！ (and 、 after ひでーし, which the frame has) | -0.92, -0.82 |
| 1010 | 兄ちやん, ひよっとすると | 兄ちゃん, ひょっと | -0.82; ひょ -0.68 (ひょ is `corrected` on the ×1 くりあ frame) |
| 1007, 1047 | 兄ちやん (x3 lines) | 兄ちゃん | whole-string OCR reading wins by -0.75..-0.86 |
| 1005 | 「 stray: `ん？　「それが何だってんだよ` | `ん？　それが何だってんだよ` | -0.88 (needed "pick the edit with the lowest error", see below) |

Whole section runs (1005, 1006, 1007, 1009, 1010, 1011; 1,091 lines): 778 verified, 200 corrected, 110 unresolved, 3 skipped. These were not reviewed line by line.

## Thresholds and histograms

Calibration set (`calib`): 81 lines from dev (36 lines of sections 1002/1019 plus the known-bad lines) whose text I took as true after looking at the overlay (**my reading, a candidate**); 2,226 right glyphs. Wrong glyphs are synthetic: one random confusable substitution per position, 481 cases, scored as the verifier would see them (frame fixed, string corrupted). Native sb frames / normalised.

Glyph Dice (native; bins are lower edges):

```
bin       0    .30  .45  .55  .60  .65  .70  .75  .80  .85  .90  .95
right     0    0    0    3    9    14   52   190  574  868  511  5
wrong     31   83   98   9    22   37   27   53   66   51   0    0
```
Right glyphs: min 0.56, p1 0.69, p50 0.86. Wrong glyphs: median 0.65 (a dakuten is a few pixels), 40% below 0.45. Dice alone cannot decide; it is only a gate. TAU_DICE = 0.45 sits 0.11 below the lowest right glyph.

Margin of the best-fitting alternative at a position:

```
bin           -1.0 -.9  -.7  -.5  -.3  -.1  0    .05  .1   .2   .4   .6   .8
right (sub)    0    0    0    0    0    1    0    1    19   93   181  410  685
right (look)   0    0    0    0    0    0    0    0    1    3    12   57   10
right (del/ins)1    5    1    0    0    0    0    0    1    2    7    402  1980
wrong -> fix   82   264  78   33   23   1    0    0    0    0    0    0    0
```
Native: wrong fixes below -0.30: 95.0% (p95 -0.30, max -0.07); right substitutions below 0.05: 0.1% (min 0.00, p1 0.17, p5 0.31). Normalised (くりあ ×1 and sb at 0.75): wrong fixes below -0.30: 95.6% (max +0.18); right substitutions below 0.05: 0.7% (p1 0.11). So TAU_FIX = -0.30 and TAU_OK = 0.05 leave a gap of 0.25 to 0.35 at the extremes, and the ambiguity band [-0.30, 0.05] holds about 5% of true errors and 0.1-0.7% of right positions. A line has about 20 positions, so a few percent of right lines land in the band.

Unexplained ink: right lines `left` max 0.024, `blob` p99 100 px^2 (max 126); dropping a character gives `left` p10 0.034, median 0.07, and `blob` p5 63, p10 75, median 173. TAU_LEFT 0.03 and TAU_BLOB 100 catch about 90% of dropped characters at about 1% of right lines. Dropped characters are the weakest check.

A known risk in the table: 7 of 2,399 right-string deletions have margin below -0.7 (runs of the same glyph, e.g. うあああああ). A "correction" that only deletes one character of a run should be looked at by hand.

## Fresh sample (not tuned on)

150 lines, seed 3141, 75 くりあ (`0x_`) + 75 straightbet (`sb_`), sections other than 1002, 1005-1007, 1009-1011, 1019, 1047, and no line from the two earlier debugging samples (those were used to find the table gaps and the geometry, so I drew a third). Result (`fresh` in the JSON):

| Mode | verified | corrected | unresolved |
| --- | --- | --- | --- |
| native sb frames, くりあ normalised (primary) | 107 (71%) | 21 (14%) | 22 (15%) |
| everything from the normalised recordings | 101 | 18 | 31 |

Unresolved reasons (primary): ambiguous alternative (margin in the band, mostly dakuten on くりあ frames: は>ば, と>ど, こ>ご) 12, no dialogue text on the frame (flowchart/menu screens recorded as lines) 5, other 3, glyph overlap 1, unexplained ink 1. The 21 corrections: 12 are punctuation only (a trailing 」 or 。 that is a ！ or 、 in the frame, or a mark that does not exist), 9 change a glyph (小 kana ぁぇぉ, 抉/聖金貨/ぐ, ゃ).

**Precision, checked by me against the frames (a model reading of an image is a candidate, not evidence; contact sheets are in the JSON `meta.contact_sheets`, `s3_c0..c4.png` for 20 random corrected, `s3_v0..v4.png` for 20 random verified).** On the first run of this sample: corrected 18 of 20 right; verified 19 of 20 right. The 3 wrong:

- corrected: `ね~。` was turned into `ね` (deleted ~ and 。; the frame has 〜。; ~ was missing from the table). Fixed by adding ~〜～; now corrected to 〜。.
- corrected: `四倍強かよ！？` became `!？`; the frame has half-width `!?`. Still wrong. A second substitution was not taken because its margin was in the ambiguity band, and the line should have been unresolved.
- verified: a line whose frame ends in a thin `――` was accepted (unexplained ink 1.8% of the total). Fixed by the `blob` test; now unresolved.

So the final code on this sample reads 19/20 for corrected and 19/19 for the verified lines that stay verified, but the two fixes were made after seeing these errors, so treat 18/20 and 19/20 as the clean figures and the rest as indicative. An earlier sample (code before the 、/。/！ insertions) read 20/20 and 20/20. With 20 per class the 95% lower bound is around 75-85%; this prototype is evidence of a good verifier, not a measured 99.5%.

The 20 verified lines I looked at agreed with my reading of the frame; a dakuten error would be as hard for me to see as for OCR, which is why the margin test (not my eyes) has to carry the weight. The independent check is the synthetic one in the histograms.

## Native vs normalised (the 75 sb lines of the fresh sample)

| | verified | corrected | unresolved |
| --- | --- | --- | --- |
| native 1080x1440 | 56 | 14 | 5 |
| normalised 814x1080 | 50 | 11 | 14 |

61 lines resolved in both; all 61 final strings identical. 9 lines resolved only in native, none only in normalised. Calibration: right substitutions below 0.05 are 0.1% native vs 0.7% normalised and the worst right margin is 0.00 vs -0.18. Native is worth it for sb (about 12% more lines resolved and a larger clean margin); the cost is a 1080x1440 decode instead of a 814x1080 crop (similar speed here). くりあ footage has no native copy (810x1080 game area inside 1920x1080), so it is the limit: 17 of 75 `0x_` lines are unresolved vs 5 of 75 `sb_`.

## Failure cases

- Lines recorded from non-dialogue screens (flowchart, scene titles, fade): `unresolved: no dialogue text on the frame`. These are not dialogue lines and belong to D1.
- OCR units that stop before the text is typed (units cut at a fade): the end frame has less text than the candidate.
- Missing trailing marks or characters are found by insertion only for ！？。、 and 」; other insertions are found only through another reading. Missing ink is caught by `left`/`blob` in about 90% of cases.
- Half-width vs full-width pairs need two edits; the second can fall into the ambiguity band (the `!?` case above).
- Runs of the same glyph: deletion margins can mislead.
- Glyphs absent from the atlas (rare symbols): `noglyph`, line unresolved. Non-Latin icons and heart marks (♪) are only fixed if a source reading has them.
- Text drawn in a different font or box (battle texts, choice labels, name tabs, reply bubbles, clip subtitles): not covered, the geometry is only for `adv_tell_chara` / `adv_tell_system`.

## Speed

Single process, one frame set per line: about 1.0 to 1.25 s per line (20 lines: 25 s native, 20 s normalised), of which 0.3 to 0.4 s is the ffmpeg seek+decode of 3 to 4 frames. With 12 worker processes: 1,091 lines in 270 s (0.25 s/line) and 150 lines in 40 s. All 6,452 lines: about 27 minutes on 12 workers (about 2 hours single). No GPU.

## To run it over everything and apply corrections as an overlay

1. Run `verify_text.py run archive/detect/text_verify.json --native --workers 12` over all sections (add the unit lookup for the 16 lines with no sighting: they are skipped).
2. Overlay, not edits: write `archive/detect/text_verify.json` keyed `video|t` with `final`, `verdict`, `edits`; `finalize_rebuild.py`/`build_sections.py` applies `final` as `msg_text` when `verdict == corrected`, so a rerun of the pipeline keeps it (the line key is stable, see 4.7). `unresolved` lines keep the current text and go to a review list.
3. Before applying: review the `corrected` set once by contact sheet (the verdicts here are 18 of 20 and a third of the corrections are punctuation, so about 400 to 700 lines of 6,452 are expected), and decide per edit kind: the 、/。/！ insertions and deletions are the least certain because the game itself may omit them (check against the voiced-line transcripts).
4. Work that is not done and is needed for the 99.5% target: (a) a second source for くりあ-only lines (sb versions exist for most sections; a line seen in both can use the sb frame); (b) multi-frame combination of the same line's sightings (`copies`) to lower the ambiguity band on くりあ footage; (c) a wide substitution search at flagged glyphs (all kana and the corpus' kanji) for the `unresolved` remainder; (d) the fixed label rects for choice labels and reply bubbles (D3) using the same `Fit`, with the rects from the prefab; (e) a gold set larger than 81 lines with the confusion table extended (the half-width `!?`, ♪, ・); (f) the hand review of the remainder into `analysis/overrides`.
