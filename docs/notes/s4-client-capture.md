# S4/S5: the real client as the reference (2026-11-15)

The installed client runs in BlueStacks against a local stand-in server (`analysis/scripts/rz_local_server.py`,
findings "Local stand-in server"). It plays any scenario file we serve with the game's own rendering. That gives two
comparisons:

1. **Data check:** client playing a rebuilt section vs the gameplay recordings. The client renders exactly the data
   it is given, so where its frame differs from the recording of the same line, the data is wrong, or the
   recording took another route.
2. **Viewer check:** client vs viewer on the same file (here synthetic calibration sections). Every difference is the
   viewer's. Once the viewer matches the client, viewer-vs-recording differences are data differences.

## Pipeline

| Step | Script | Output |
| --- | --- | --- |
| Serve a file | `rz_local_server.py 209.25.140.16` with `archive/client_caps/play.json` (`scenario`, `route`, `decide_choices`, `choices`) | `AdventureResume`/`AdventureSceneProgress` answers carry that `scenario_list` |
| Capture | `client_capture.py <scenario> <name> [--route N] [--choices JSON] [--minutes M]` | `archive/client_caps/<name>/part_NN.mp4`, `meta.json` |
| Line timing | `client_lines.py <name>` | `lines.json`: expected path (server branch rules) and line starts found from the text box |
| Data check | `client_compare.py <name> <annotated section file>` | `compare.json`, `compare_sheet.jpg` |
| Viewer check | `client_reference.py <name>`, then `viewer/tools/build_data.py`, then `node viewer/tools/run.mjs compare 9901` | `archive/recordings/cl_<name>.mp4`, `archive/calibration/reference/cl_<name>.json`, `archive/calibration/annotated/cal_<set>.json` (`_src` → the capture) |
| Calibration sections | `make_calibration.py [set ...]` | `archive/calibration/cal_<set>.json`, sections 9901–9905, chapter 99 in the viewer |

Capture details:
- The client boots with `is_tutorial 1, tutorial_sequence 3` (straight into the ADV player).
- `client_capture.py` waits for line 1's text to settle, starts `screenrecord`, then taps AUTO. It checks that the
  text box changes and retaps if it does not: a tap while the scene is still loading is lost, which is what happened
  on the first try.
- `screenrecord` is limited to 3 minutes per file, so chunks run back to back with a ~1 s gap. Frames carry their own
  timestamps (variable frame rate), and the chunks' host start times put them on one clock.
- The capture stops after 60 s without a screen change.
- There is no audio: Android 9's `screenrecord` records none.

## Calibration sets

The sets follow what the story data uses (histogram over `archive/scenario`):
- 0–4 cards (2 in 62% of lines).
- ~120 motions.
- `talk_chara` 0/1 lists.
- Narration and speech.
- bg/bgm/se changes, loop SE + `stopse`, `stopbgm`.
- Plain `wipeout`/`wipein`, item cut-ins, `setjunction`, movies.

`quake`, `profileset`, `lensflare` and the other `adv_ef_*` effects are never used by a story line and sit in `extra`.

| Set | Section | Lines | Tests |
| --- | --- | --- | --- |
| cards | 9901 | 20 | entry, exit, replacement and reordering of cards; 1–4 cards; talk patterns; bg change with and without cards |
| motions | 9902 | 39 | every subaru01 act motion, 12 common emilia01 motions |
| text | 9903 | 18 | narration/speech at 4–48 characters (auto-mode timing), 1–3 rows, speaker names, `未設定` |
| flow | 9904 | 20 | se, loop se, stopse, bgm change, stopbgm, wipes, setjunction, item cut-ins, movie, black bg |
| extra | 9905 | 20 | quake modes, loop quake, lensflare, profileset, six adv_ef_* prefabs |

## Results

### Capture mechanics

- First run (`s1002_r0`): back-to-back chunks, each pulled while the next recorded. The gaps between chunks were 5.5-7.4
  s, not ~1 s (the pull holds up the next `screenrecord` start), and a short title line fell into one: the line
  sequence slipped by one for ~10 lines (`s1002_r0_gappy`). Two screenrecords can run at once, so chunks now overlap
  by 10 s, are pulled after the capture, and are joined by frame matching (`client_frames.align`).
- The section ends with `AdventureFinish.do`; the client then asks `AdventureSceneProgress` for the next section and
  play mode served the same file again, so it looped. Captures now stop on `AdventureFinish`, and segments that start
  after it are dropped.
- Line timing (`client_lines.py`): ink-removal boundaries; 155/155 lines on 1002, 20/20 on `cards`.

### 1002 vs the recordings (`s1002_r0_gappy`, first look)

Text correlation 0.75-0.92 on nearly every line (pairing right outside the gap slip). Scene correlation is low on most
two-card lines: the client shows every `character` entry, the recordings one card (findings, "The client shows every
`character` entry at once"). That is a data error in the rebuilt ch000-001 (`character` = server cast + detected card).

### `cards` (9901), viewer vs client

text 20/20, speaker 20/20, timing 19/20, bubble 17/20, scene 2/20 (mean 0.35). Differences:
- Framing: the background-only line correlates 0.99 at zoom 1.111 and 0.64 at 1. The client at 1080x1440 frames the
  scene 1/0.9 larger than the viewer: straightbet's framing. The viewer follows くりあ's, an older client.
- Several entries: the client draws them all, smaller. Two: centres near 32% and 70% of the width. Three: near 25%,
  50%, 73%. Four: the fourth (felt01 in slot 4) is not visible. The viewer draws one.
- Empty `character` hides every card (C13, C14, C18, C20). The viewer keeps the last one.
- The tutorial-mode client hides MENU; the viewer shows it.

### Viewer change after `cards` (2026-11-15)

The `UI_CharaPosition` Animator clips (Chara1/2/3) give the slot layout (stage.js `SLOTS`). Fitted on 9901 lines 5-11:
ppu 270, pivot at the panel centre, background zoom 1/0.9, card zoom 1. Result: scene 20/20 (mean 0.88, from 0.35),
bubble 20/20 (0.95). The hold-out two-card lines 17 and 19 score 0.84 and 0.80. Compares against recordings keep the
old framing (`KR_FRAME`); 1003 vs its recordings is unchanged. Rebuilt lines still use detected cards: the data fix
(`character` = the shown card) is next.

### Open

- `s1002_r1` (gap-free capture): `client_lines` finds 181 segments for 155 lines. Long 3-row lines get split
  mid-typing: the box re-lays out its text, so ink "disappears" (e.g. segments 37/38, 61/62). Needs a rule that a
  boundary must also clear most of the ink (or a check that the following text keeps the earlier prefix).
- Calibration sets `motions`, `text`, `flow`, `extra` are not captured yet.
- Timing on `cards`: the viewer runs ~0.2 s long per line; on a background change the client runs 0.5-0.8 s longer.
