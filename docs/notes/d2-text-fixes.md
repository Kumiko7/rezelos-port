# D2 text fixes: diagnosis of the verifier's edit classes, guards, overlay, apply

Status (2026-11-12): `analysis/scripts/verify_text.py` fixed and re-run over all chapter 0-1 lines (`--native`, 10 workers, 2,713 s: 4,449 verified, 1,116 corrected, 846 unresolved, 25 skipped; was 4,442 / 1,135 / 834 / 25). `analysis/scripts/text_fix.py` builds `archive/detect/text_fix.json`; `apply_detections.py` applies it. **1,045 lines changed `msg_text`**; 71 corrected lines wait for review (`archive/detect/text_review/`). Nothing committed. Scratch (samples, evidence, contact sheets): `C:\Users\edwin\AppData\Local\Temp\claude\f65cd2a248c9944a\3da6aa0e-849f-4170-95ca-2a7cc4320fe3\scratchpad\d2b\` (`sheets_old\` = diagnosis, `sheets_new\`, `sheets_all\` = after the fixes).

## 1. Diagnosis: what is wrong with the doubtful classes

Method. A class is an edit of `text -> final` (character diff, `char_ops`): `ins:、`, `。>、`, `」>！`, `del:…@end` (deletion at the very end of the line), small kana, `~>〜`, ... plus the line-level classes `tail_del` (any deletion at the end), `multi_del` (two or more characters deleted) and `src` (final taken from another reading of the same line). Sample: 20 edits per class (fixed seed 20261112, distinct lines; all members when the class has fewer), each edit tested alone (final against final with that one edit reverted). Evidence, strongest first:

* (a) independent second sighting: the line's `_src.copies` entries that are not the line itself (the list contains the line's own sighting; those were dropped), the same pair test on their last typed frames. 50 of the 336 diagnosis edits had one.
* (b) three native-resolution frames at distinct late times (last three OCR samples of the unit, 0.2 s apart; sb at 1080x1440), margin of final over old string on each (same renderer as the verifier, which is the weak point: it shares its blind spots).
* (c) my own reading of the zoomed native crops (`sheets_old\*.png`, two frames per tile): a candidate, not evidence. I read 20 of 20 for the five big punctuation classes, 10 of 20 for the smaller ones, 20 of 20 for tail/src, 10 of 12 for multi-delete. Where (b) and (c) were both available they agreed on every one of about 190 tiles.

Result on the first full run (`archive/backup/d2_before_textfix/text_verify_v1.json`), "right" = final is what the frame shows:

| Class | n | right | evidence |
| --- | --- | --- | --- |
| `ins:、` | 20 | 20 | b, c (all) |
| `。>、` | 20 | 20 | b, c (all) |
| `」>！` | 20 | 20 | b, c (all; 1 weak margin 0.13, read by eye) |
| `del:…@end` | 20 | 20 | b, c (all) |
| `。>！` | 20 | 20 | b, c (all) |
| `~>〜` | 20 | 20 | b, c (10) |
| `、>！` | 20 | 20 | b, c (10) |
| `ins:。` | 20 | 20 | b, c (10) |
| `え>ぇ` | 20 | 20 | b |
| `ins:！` | 20 | 20 | b, c (10) |
| `del:、` | 20 | 20 | b, c (10 after fixing the crop to show the line the character was on) |
| `あ>ぁ` | 20 | 19 | b (1 undetermined, counted wrong) |
| `つ>っ` | 17 (all) | 17 | b |
| `del:。@end` | 15 (all) | 15 | b, c (10) |
| `del:…` | 12 (all) | 12 | b |
| tail deletion | 20 | **18** | a, b, c (all) |
| multi-deletion | 12 (all) | **8** | a, b, c (10) |
| `src` | 20 | 20 | a (5 lines), b, c (all) |

Findings.

1. **The punctuation classes are right.** `、` that the OCR read as `。` or dropped at a line end, `！` read as `」`, `る`, `り`, `し`, `。`, a third `…` after `……`, and a trailing `ア`/`――` (the next-line indicator read as text) are all visibly what the corrected string says. The OCR is poor at the thin glyphs; the renderer is not. The low-ink worry did not materialise: smallest margin in these classes 0.12 (three edits under 0.3, all read by eye as right), the rest above 0.5.
2. **The failures are the tail eaten by a frame taken while the line was still being typed.** All 6 wrong edits (2 tail, 4 multi) are one failure: くりあ auto mode types slowly, `frame_times` took the end samples plus the middle of the unit, and the end samples are fade-out frames (low contrast, the background greys), so the middle frame had the best correlation and the line was only half typed there (`高望みだったかな？` -> `高望みだ`; `見てかねえか？` -> `見てかね`; `聞いてくれって！` -> `聞いてく`). Those lines have independent sightings, and every one of them disagrees with the edit, which is how (a) caught them.
3. **Other doubtful behaviours seen on the way:** a trailing `\n` was left after deleting an orphan last line (`なんだよ。\n`); deleting the last glyph when the real glyph is a *different* character (see 5).
4. `src` (253 lines): the other readings are the server text and OCR of other sightings. Almost all of them put the small kana (`ねぇ`, `ぁ`) back where the donor text has large ones: the screen shows small kana, the server text has large ones (`え>ぇ`: server text agrees with the old string 20 of 20). All 20 sampled are right.
5. **Newly found with the fresh sample: tail deletions of a real glyph.** Deleting the last character is wrong when the last character is real and the OCR misread it: `……ッ` read as `……y` (deleted, the `ッ` is on screen), `ねーだろ！` read `ねーだろ」` (deleted, the `！` is on screen; the substitution `」>！` was available but the deletion scored first). The 3-frame test cannot see this: the deletion beats the wrong glyph on every frame. Only reading the crop does. 2 of the 10 I read in the fresh `tail_del_other` sample.
6. **Dash glyphs cannot be decided.** `一 ー ― －` are drawn almost identically; margins are in the ambiguity band (0.03 and -0.10 on a tile) and my eyes cannot do better. The `dash` class has no measurable precision.
7. `~>〜`: the frame shows a wave dash; whether it is `〜` (U+301C) or `～` (U+FF5E) is the renderer's margin choice, not something I could confirm by eye.

## 2. Fixes in `verify_text.py`

* **Frames.** `frame_times` now takes the last four samples plus four inner points (0.5, 0.65, 0.8, 0.9 of the unit); best correlation still wins. (A first attempt ranked by explained ink and picked the fade-out frames, whose ink map is inflated; reverted.) `late_times` = the last three samples.
* **`confirm`**: after the edit loop the corrected string must beat the old one by 0.05 on every usable (NCC >= 0.5) frame of the last three samples; otherwise `unresolved`, reason `frames_disagree`; a tail deletion with fewer than two usable frames is `one_frame`.
* **`tail_seen`**: a deleted tail glyph whose ink is in any of 8 frames spread over the unit (presence >= 0.6) exists: refuse (`tail_seen`). (Values on real tail deletions run 0 to 0.57, 95th percentile 0.35; the two wrong glyph-misread cases sit at 0.30 and 0.31 inside that spread, so it does not catch them: class left unapplied instead.)
* **Never delete more than the evidence supports**: more than two deleted characters need a dash/dot run (`……――` -> `……`), else `many_deletions`.
* **Low-ink marks**: an inserted/substituted `、。・` needs presence >= 0.30 of its ink in the frame (`low_ink`). Recorded as `presence`; it refused nothing in this run (no failure to tune on).
* Trailing `\n` stripped after a tail deletion; every result carries `classes` (character edit classes) and, for unresolved lines, `reasons`.
* `char_ops`, `presence`, `pair_margin` added; `calib`/`sheet` unchanged.

Effect (v1 -> v2): 1,113 corrected stayed; 17 corrected -> unresolved (guards), 5 corrected -> verified (the eaten tails: the four known lines are now `verified` with the full text), 3 unresolved -> corrected; 10 verified -> unresolved, 12 unresolved -> verified. The guards' reasons: `frames_disagree` 12, `tail_seen` 4, `many_deletions` 4.

## 3. Fresh measurement after the fixes (not tuned on)

Sample: seed 777 from the v2 corrected lines, excluding every line of the diagnosis sample; a class with fewer than 20 left (most of the small ones: the diagnosis sample had taken them) has every member of the class measured, diagnosis lines included (they were looked at, not tuned on; only the four known failing lines were used for the fixes). Classes were regrouped: the exact class where it has at least 20 members, a family otherwise (`small_kana`, `dakuten`, `mark_swap`, `sub_other`, `width`, `dash`, `ins_other`, `del_other`, `rep_other`, `tail_del_other`).

| Class | n | right | basis | applied |
| --- | --- | --- | --- | --- |
| `ins:、` | 20 | 20 | b | yes |
| `。>、` | 20 | 20 | b | yes |
| `」>！` | 20 | 20 | b, c (10) | yes |
| `del:…@end` | 20 | 20 | b | yes |
| `。>！` | 40 (all) | 40 | b | yes |
| `~>〜` | 34 (all) | 34 | b | yes |
| `、>！` | 30 (all) | 30 | b | yes |
| `ins:。` | 30 (all) | 30 | b | yes |
| `え>ぇ` | 25 (all) | 25 | b | yes |
| `ins:！` | 25 (all) | 25 | b | yes |
| `del:、` | 23 (all) | 23 | b | yes |
| `あ>ぁ` | 22 (all) | 21 | b (1 undetermined counted wrong) | yes |
| `つ>っ` | 17 (all) | 17 | b | yes |
| `del:。@end` | 15 (all) | 15 | b, c (10) | yes |
| `del:…` | 12 (all) | 12 | b, c (10) | yes |
| `small_kana` | 20 | 20 | b, c (10) | yes |
| `dakuten` | 20 | 20 | b, c (10) | yes |
| `mark_swap` | 21 (all) | 21 | b | yes |
| `sub_other` (`る>！`, `り>！`, ...) | 20 | 20 | b, c (10) | yes |
| `width` | 9 (all) | 9 | b | yes |
| `rep_other` | 5 (all) | 5 | b | yes |
| `ins_other` | 11 (all) | 11 | b | yes |
| `del_other` | 15 (all) | 15 | b, c (10) | yes |
| `src` | 20 | 20 | a (5), b, c (10) | yes |
| `tail_del_other` | 20 | at most 18 (2 of 10 read are wrong) | b, c (10) | **no** |
| `dash` | - | not measurable | glyphs indistinguishable | **no** |

Caveats on the numbers: "b" is the verifier's own renderer on other frames; it agreed with my reading on every tile where both existed, but it is blind to a deleted tail whose real glyph differs (finding 5), which is why deletion classes got (c) and the tail class failed. Classes with all members measured and fewer than 20 members (`つ>っ`, `del:。@end`, `del:…`, `width`, `rep_other`, `ins_other`, `del_other`, `mark_swap`) are accepted on every-member checking; most of them only by (b), with (c) on 10. 95% lower bounds on n = 20 are about 83%: this is "no error found", not a measured 99.5%.

## 4. Overlay `archive/detect/text_fix.json`

`{meta, lines}`, `lines` keyed `"<video>|<t>"` (`_src.video`, `_src.t`): `text` (old), `final`, `classes`, `edits` (exact character classes), `evidence` (`A` second sighting agrees on at least two frames, none disagrees: 182 lines; `B` three late frames at margin >= 0.3: 924; `C` weaker: 10), `evidence_detail`, `apply`, `review` (blocking classes). `meta.class_precision` holds the table above with its basis. A line is applied when all its classes are in the table at >= 95% (n >= 20 or every member checked), the evidence is A or B, the text has no markup, and it is not held by hand.

* 1,116 corrected lines: **1,045 applied**, 71 for review: `tail_del_other` 32, `dash` 30, `weak_evidence` 8 (evidence C, otherwise fine), 1 held by hand (below).
* Held by hand: `sb_5fbYcBgnE9Q|280.333` (1009, line 108, `スハル、話か聞けたわ。` -> `スバル、話が聞けたわ`, which is right): the fix makes it an exact repeat of line 35 and `check_structure` c3a_replay (a hard check) goes 2 -> 3. The repeat is probably a reload replay in the section that the old garbled text hid (D1 territory); the text fix waits until that is decided.
* Review sheets `archive/detect/text_review/` (`index.json` lists keys per class): `tail_del_other_00..03`, `dash_00..02`, `weak_evidence_00`, `structure_c3a_...`. Two frames per tile, final in green, old in red.

## 5. Applying

Backups in `archive/backup/d2_before_textfix/`: `text_verify_v1.json`, `annotated/`, `scenario/`.

* `apply_detections.py`: `apply_text` reads `text_fix.json`; for `apply: true` lines it sets `msg_text` when the line's text is the one the fix was made against (`text`), counts it stale if neither that nor `final`, and writes `_src.text_fix = {old, classes, evidence}`. Idempotent. Output `text overlay: {'text_fixed': 1045}`, no stale.
* `transplant_metadata.py` restores `msg_text` from the published data, which would undo the fix. It now skips `msg_text` on a line whose `_src.text_fix` is set (the fix is a detection result like the others; `text_fix` stays out of `SRC_FIELDS` because the loop drops `_src` fields the old line lacks). Run order unchanged: `apply_detections.py`, `transplant_metadata.py <annotated before>`, `viewer/tools/build_data.py`. After the run it reported `fields put back: {'command': 1, 'bg_music': 3}` (the known four lines), no `msg_text`.
* **Key-matched before/after (6,452 lines, `_src.video`/`t`, annotated and clean scenario files): only `msg_text` differs, in 1,045 lines**; `_src` differs only by the added `text_fix` on those 1,045 (all other `_src` fields equal); ids, transitions, branches, motions, backgrounds, voices equal.
* `check_structure.py` (hard errors stay 2, plus the 2 known missing scenes): `c5_brackets` 214 -> 113, `c5_ichi` 16 -> 14, `c5_stray` 1 -> 0, `c4_halfwidth` 278 -> 278 (those are in choice labels/replies, not dialogue text). Also: `c3b_routes` 65 -> 66 (one more same-text pair across routes, 1009 line 98 `ぐぅぅぅ……あ、熱ッ`, informational), `c5_latin` 7 -> 6, `c5_name` 2 -> 1; `c3a_replay` stays 2 only because of the hold above.

## 6. The 846 unresolved lines (v2)

By source: straightbet 461 of 4,903 (9.4%), くりあ 385 of 1,508 (25.5%). Primary reason (first that applies; a line can have several):

| Reason | sb | くりあ | what it is | what would resolve it |
| --- | --- | --- | --- | --- |
| ambiguous (margin in [-0.30, 0.05] at a position) | 163 | 261 | dakuten and handakuten pairs: は>ば 173, と>ど 103, は>ぱ 92, た>だ 82, か>が 31, ち>ぢ 25 | くりあ is 810x1080 inside a 1920x1080 capture with no native copy: use the straightbet sighting of the same line (most sections have one) as the frame, or combine the line's sightings (`copies`) into one margin. Highest value: 424 lines |
| dice (a glyph overlaps < 0.45) | 169 | 42 | 134 of 211 have 8 or more failing glyphs: a layout mismatch, not misread glyphs: 73 of them are 3-line texts and 33 auto-size 36.75-37 (the viewer's 40 -> 24 fit); the line breaks in the data are the OCR's | refit with the recorded line breaks as the layout (wrap off) and a size search around 36-40 on those lines; the 84 with fewer failing glyphs are individual glyphs: a wide substitution search at the flagged glyph |
| no dialogue text on the frame | 88 | 40 | menus, flowcharts, scene titles, gacha screens recorded as lines (`チュートリアルガチャ`, `いったい、何が。` x4) | not text errors: D1/D3 decide whether they are lines at all |
| blob / left (unexplained ink) | 29 | 5 | a thin dropped glyph (dash, mark) or a sound-effect mark outside the box | an insertion search for more marks (`ッ`, `〜`, `♪`) at the blob position |
| ncc (< 0.6 whole line) | 2 | 23 | くりあ lines where the frame is dim or the unit cut at a fade | later frame of the unit; the straightbet sighting |
| frames_disagree / tail_seen / many_deletions (new guards) | 8 | 11 | an edit the late frames do not agree on | these are the guards working; look at the frames |
| noglyph | 4 | 3 | glyph absent from the atlas (♪, hearts, rare symbols) | add the glyph from another font atlas or accept the reading from the source |

The `dice` diagnosis for the layout mismatch is read off the flag counts and line shapes; I did not test the refit.

## 7. Not done / caveats

* A verified line is not proof: a kanji misread that looks alike stays (`胡答無用だ` for `問答無用だ` was visible in a tile of an applied class; the verifier's table has no kanji substitution beyond a few pairs). Wide kanji substitution is item (c) of the d2 plan.
* The server text has large kana where the screen has small kana (`ねえ` vs `ねぇ`). Whether the real client displays the data as is or converts is not established; the recordings are the source of truth here, so the text fix follows the screen. Worth a look in the client before the viewer replays it.
* `dash` (30 lines) and `tail_del_other` (32 lines): a human must read them; most `tail_del_other` edits are right (the failures are a minority).
