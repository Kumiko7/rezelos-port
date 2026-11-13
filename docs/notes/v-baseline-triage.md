# V: why the straightbet-referenced comparison scores low (baseline triage, 2026-11-13)

Question: the full chapter 0-1 comparison scores 0.78-0.84 scene on くりあ (`01_`-`08_`, auto x1) references and 0.47-0.71 on straightbet (`sb_*`, tapped through at x5) references. Is the scenario data wrong, the viewer, or the comparison? Nothing in scenario data, overlays or `apply_detections.py` was changed.

## Short answer

Mostly the comparison. The same 286 lines of 1019, 1014 and 1021, compared against both recordings of them: 93% pass the scene check against くりあ, 47% against straightbet, and no line passes against sb that fails against くりあ. The sb recordings show the scene (background + character; not the UI) about **1.11x larger about the panel centre** on most videos, which the check did not allow for. Real data errors are a minority (about a quarter of the failing sb lines): the butler suit, missing or stale cards, missing anime pictures. The rest is choice UI or popups on screen, borderline lines that flip between runs (scene SD 0.07 per line), and OCR noise in the text check.

## 1. Distributions (full reports, 4,421 lines with a reference)

Per-line histograms (bin = lower edge; `<0` includes everything below 0):

| bin | <0 | 0-.2 | .2-.3 | .3-.4 | .4-.5 | .5-.6 | .6-.7 | .7-.8 | .8-.9 | .9-1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| kr scene (1,152) | 1 | 12 | 6 | 4 | 4 | 20 | 70 | 251 | 604 | 180 |
| sb scene (3,269) | 66 | 214 | 130 | 148 | 220 | 529 | 514 | 774 | 591 | 83 |
| kr bubble | 2 | 7 | 0 | 0 | 1 | 0 | 4 | 19 | 131 | 988 |
| sb bubble | 6 | 33 | 10 | 13 | 70 | 176 | 273 | 322 | 526 | 1,840 |

Mean / pass (>= .7): kr scene .81 / 90%, sb scene .60 / 44%; kr bubble .94 / 99%, sb bubble .84 / 82%; text .99 / 94% (kr) and .99 / 93% (sb). The sb scene distribution is shifted and broad, not a fat tail: 1,800 lines sit below .6.

Per moment (0.5 / 1 / 1.5 / 2 s): kr scene mean .81 .80 .81 .81 (pass 88 88 90 91%), sb .61 .63 .62 .58 (46 46 45 41%); bubble kr .95 .94 .94 .94, sb .85 .85 .84 .82. Flat across moments: the moment is not the cause. (sb lines have fewer moments: 4 on 49% of them, 1 on 15%.)

By line kind (scene pass): sb lines with no character 14% (n 266), with a choice 0% (114), scene-title lines 25% (190), one character 47% (3,003); kr 85%, 88%, 94%, 90%. Backgrounds alone fail on sb, so it is not about characters.

## 2. Paired experiment

New query options on `?compare=`: `ref=sb|kr` takes each line's reference from `_src.copies` (the sighting in that source), `tag=` names the report, `mscale=auto|1`, `merge=` (one report for many items). Sections with both sources: 1019, 1014, 1021 were run (286 lines); 1025, 1028, 1010, 1009, 1002, 1029 also have them.

| (286 lines) | kr reference | sb reference |
| --- | --- | --- |
| scene mean / pass | .84 / 93% | .66 / 47% |
| bubble mean / pass | .94 / 100% | .76 / 70% |
| 1019 / 1014 / 1021 scene pass | 142/147, 65/80, 69/73 | 41/141, 43/76, 47/71 |

Verdict agreement: both pass 47%, only kr passes 47%, **only sb passes 0%**, neither 6%. What fails against kr is a small share; the sb loss is the reference.

- **Moment scaling** (`mscale=auto` compares the recording at offset/5 s, because the sb game clock runs x5): 41/141, 40/76, 47/71 against 41/141, 43/76, 47/71 without. No effect; kept as the correct default.
- **Framing.** Frames of the same 1019 line from `03_` and `sb_W-_p`: correlation .82 (91% above .7); with the sb frame scaled 0.90 about the centre it rises .72 -> .84, and the best scale is .90 on 45 of 49 lines (no shift). Other videos (same fit on kr/sb frame pairs): 1014 `sb_UuAB` .90, 1010 `sb_2t1D` .90, 1001 `sb_wSUB` .90, 1021 `sb_oPKA` .99, 1025 `sb_voYB` .99, 1028 `sb_a6Bp` .99, 1009 `sb_5fbY` mixed. The UI (bubble, buttons, bar) keeps its place; only background and character are larger (`archive/detect/triage/frames_1019_kr_vs_sb.png`, `bubble_1019_kr_vs_sb.png`). A guess: the newer client's camera on a 4:3 screen (not read from the client).
- On the 80-line sample the best zoom is 1.0 for 16 of 20 kr lines; for sb lines 1.111 on 30 of 60, 1.0 on 14, 1.05-1.25 on 16, below 1 on 5.
- **Scene fit** (new `row.fit`: the scene on the part both views contain, against the recording zoomed 0.95 .. 1.25; per reference video the zoom with the best median): pass kr 89%, sb 65% on the paired lines; 1019 sb 42 -> 87 of 141, 1014 41 -> 55 of 76, 1021 47 -> 45 of 71 (`compare_pair.py archive/detect kr_fit sb_fit 1019 1014 1021`). The remaining 24 points are the data errors and UI below.
- **Rule.** The pass threshold (.7) is unchanged. What differs per source is the framing, measured per reference video; `compare_summary.py` prints it as `fit`. The plain `scene` check is kept as it was.

## 3. Sample of failing lines, classified

Fixed seed (20261113), failing lines taken one section at a time: 60 sb lines over 35 sections and 20 kr lines, re-run singly with thumbnails (`archive/detect/compare_triage_sample.json`). Sheets: `archive/detect/triage/sheet_sb_1.png`, `sheet_sb_2.png`, `sheet_sb_3.png`, `sheet_kr_1.png` (viewer left, recording right; label = section:line, scene, bubble, best zoom:fit, video); paired 1019 sheets `pair_1019_20-43_kr.png` and `_sb.png`. The classes are my reading of the pictures: candidates. 11 of 60 sb and 13 of 20 kr lines pass on the re-run: they sat near the threshold (scene SD .068 per line on 195 lines compared twice; 7% change verdict).

| cause | sb (60) | kr (20) |
| --- | --- | --- |
| (c) framing: sb scene 1.11x, mostly background and title lines (fit .7-.9 against .3-.5 unzoomed) | 18 | 0 |
| (c) passes on re-run: borderline, run-to-run noise | 11 | 13 |
| (c) choice UI or popup over the scene (route choice, flowchart, tutorial overlay) | 7 | 2 |
| (c) dark scene, little to correlate | 1 | 1 |
| (c) white fade at the card change in the sb client | 1 | 0 |
| (b) pose / expression (motion phase, blink) | 4 | 2 |
| (a) outfit: Subaru butler suit shown as the jacket (5), Felt's cloak (1) | 6 | 0 |
| (a) card missing (4) or stale on a title line (3); wrong character (1, kr) | 7 | 1 |
| (a) anime picture (`adv_pic`) missing | 3 | 0 |
| (a) effect not played (orb and shards; black vortex) | 1 | 1 |
| unexplained (looks equal) | 1 | 0 |

Totals: (a) data 17 sb / 3 kr; (b) viewer 4 / 2 (none certain); (c) comparison 38 / 15. Data errors, 19 lines with `(video, t)` keys, are in `archive/detect/compare_triage.json`. The butler is probably widespread: sections 1016-1020 hold 195 `subaru01` cards, and `subaru_butler01/02` exist among the viewer's models.

Estimated lines recovered, of 1,830 failing sb lines, from these shares (n=60: wide error bars): framing about 550 (already recovered in the numbers by `fit`, nothing in the data); choice UI/popups about 210 (skip or mask lines where the recording shows the choice UI); butler and cloak outfits about 180 (re-detect with the butler models as candidates); missing or stale cards about 210; missing pictures about 90.

## 4. Bubble failures (1015, 1002, 1004)

The bubble region (y .07-.34) includes the background seen through the translucent bubble. The bubble, its text and name plate are the same size and place in both sources (`bubble_1019_kr_vs_sb.png`); the background behind it is the zoomed one. Per line, bubble correlates .46 (1002) and .58 (1004) with the scene fit at zoom 1. It is not text completion: with a second check (`bubble_full`: the viewer's text typed in full against the recording at the line's end) the paired lines give kr 93% and sb 72% pass. 1002's low number (52/98) was its sb route; over every route it is 468/578 (81%), 1004 438/578 (76%). 1015 (17/172) was not re-run: its garden background is high-contrast, consistent with this, not verified.

## 5. Text failures

315 of 4,406 lines fail (292 warn, 23 bad). The viewer's side of the check is the verified data text, so these are errors of the OCR reference. Classification of all 315 by script (sample of 40 read by hand agrees): scene-title lines whose leading dash the OCR reads as a shorter dash, 一 or nothing: about 100; a trailing `.` read from the next-page sparkle: about 90; `！`/`」`/`。` and comma confusions: about 60; small kana read full-size (っ/つ, ゃ/や): about 20; other misreads: about 45. Two normalisations in `compare.js` (`norm`: a leading dash, a trailing `.`) take the pass rate from 93.0% to 96.8% (offline on the same reports: 4,263 of 4,406); the remaining 143 are OCR misreads.

## 6. Route coverage

New item `1002~all` (`~`, since `#` is a URL fragment): a first leg from line 1, then a leg from the target of every choice option no earlier leg took; each leg stops where it meets a line already compared (`player.until`). One report with `legs` and `unreached`. Auto mode takes the first untaken option.

| section | lines | legs | unreached | time | scene | bubble | fit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1002 | 578 of 578 | 37 | 0 | 15.8 min | 387 (.72) | 468 | 379 |
| 1004 | 578 of 578 | 32 | 0 | about 21 min | 253 (.60) | 438 | 300 |

578 distinct ids each, none twice. 1002 splits into kr 281 lines (scene .81, 92% pass) and sb 297 (.63, 45%): the same split as everywhere. Reports `compare_1002_all.json`, `compare_1004_all.json`. A mid-section leg starts from the restored background and music; characters come from each line.

The default chooser also changed (it now looks at `_src.copies` too): it used to follow the route whose next lines' main sighting was in the majority recording (sb for 1002: 98 lines); it now takes the kr route (221 lines, scene .80, `compare_1002_route_kr.json`). `compare_1002.json` is the original run.

## 7. The batch hang

Not reproduced. Ran: `1,1001` whole (with and without my changes); `1001,1002` whole; `1001:85-93,1002:1-6` (video change); ten sections of 3 lines; six whole sections `1026,1045,1049,1041,1027,1003`; `1019,1014,1021` three times: all finished and saved. Three ways a batch can wait forever, found in the code and fixed:
1. a section without a reference recording returned from `Compare.run` without raising `finished`, which the batch awaits (now raises it with an empty report);
2. an exception in `Compare.check` ended the player's loop without `finished` (now a row with an `error` check, logged);
3. `seek()` waited for `loadeddata` / `seeked` without limit; a recording that fails to load or a merged seek stalled the run (now 20 s, then an error row).
`run.mjs` also prints a `[stalled 2 min]` line (status, video state, GL context lost) when the status stays put, so a hang says where it is. If the hang comes back, that line decides.

## Changes

`compare.js`: `ref=`, `mscale=`, `fit`, `bubble_full`, text `norm`, the failure-proofing above, chooser over copies. `main.js`: `~all`, `tag`, `merge`. `player.js`: `until`. `run.mjs`: `--query`, stall report. `compare_summary.py`: `bubble_full`, `fit`. `compare_sheet.py`: section, fit and video in the label. `compare_pair.py`: new. The scene and bubble checks themselves are unchanged. Reports overwritten by the batch tests: `compare_1.json`, `compare_1001.json`, `compare_1026/1045/1049/1041/1027/1003.json` (reruns of the same sections; they differ by run noise only).

## Next fixes, ranked

1. Re-detect outfits with `subaru_butler01/02` (and Felt's cloak) as candidates for 1016-1020: about 180 sb lines, and the same lines against kr.
2. Cards and pictures: lines whose card is None or stale where the recording shows a character or an empty screen, and the missing `adv_pic` pictures: about 300 lines. Detection side, not the viewer.
3. Comparison: mask lines where the recording shows the choice UI or a popup (about 210); re-run the whole chapter once with `fit` for the real sb baseline; read the client for why the sb scene is 1.11x (a camera fit for 4:3?) and, if it is the client's, offer a viewer option.
