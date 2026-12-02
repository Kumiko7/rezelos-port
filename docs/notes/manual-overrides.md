# Manual overrides: the guide (2026-11-19)

How to correct a locked chapter by hand, written for the sessions that will do chapters 2 onward. Everything about
the override mechanism is here; the notes it cites have the history.

Once a chapter's detectors have run and their results are applied, it is **locked**. From then on, what is wrong is
corrected in `analysis/overrides/lines.json`, not by re-running a detector. `apply_detections.py` applies the
overrides last, after every detection overlay, on every run, so a correction survives rebuilds.

## 1. The rule

- No detector re-runs for a locked chapter (chapters 0-1 now). A detection rule meant for every chapter may change a
  locked section only through `--relock` after the diff shows what moved (section 6).
- One entry per correction, each with a `reason` saying what the frames or recordings show (recording and time).
  "Looks wrong" is not a reason.
- If one kind of error has more than about five instances, fix the rule (build or apply) instead, then relock.
- Never edit `archive/scenario` or `archive/rebuild/annotated` by hand: the next apply overwrites them.

## 2. The file

`analysis/overrides/lines.json` has these lists: `scenes`, `outfit_swaps`, `lines`, `links`, `remove`, `insert`, `choices`, `scene_tags`.

**Naming a line.** Every entry names its line by a sighting, `video` and `t` (the first entry of the line's
`_src.copies`, or `_src.video` / `_src.t`), with its `scenario_id` as a check. The apply looks the sighting up among
every copy of every line, so an entry survives a rebuild that renumbers lines; `rekey_ids.py` updates the ids. A
mismatch prints `override: no line ...` and the entry is skipped: look for it in the apply log.

A `lines` entry for a line no recording names (a dash-only bubble restored from the server data) has `"video": null,
"t": null` and the line's `text` (its `msg_text`); the apply finds it by `section`, `scenario_id` and that text, so a
rebuild that moves the ids prints `override: no line` instead of setting the wrong line. Put the span the line was
placed at in the reason (x4-chapter-pipeline.md, "Lines with no recording"). A `remove` entry takes the same form
(`video: null`, `text`) for a restored line the recording does not show (docs/notes/line-gaps.md, `dash-lines-unseen`).

`analysis/scripts/override_stub.py` prints the entries ready to paste:

```bash
P=".venv/Scripts/python.exe -I -X utf8"
$P analysis/scripts/override_stub.py show 1045 20-25          # lines, cast, links, options, sightings
$P analysis/scripts/override_stub.py line 1001 69 "character=kan01\nchin01\nton01" motion= talk_chara=0
$P analysis/scripts/override_stub.py link 1045 22 24          # the FINISH branch of 22 goes to 24
$P analysis/scripts/override_stub.py drop 1001 20 106         # remove 20's branch to 106
```

### `scenes`: an outfit for a whole scene

```json
{"section": "ch001_s1018.json", "scene": 5, "family": "subaru", "outfit": "subaru_butler01", "reason": "..."}
```

The family's outfit on every line of that scene (`_src.scene`), forced through the outfit path
(`apply_scene_outfits`). Use it when the path flips between near-twin outfits (ears, a mantle, a marking), which the
scores cannot separate (`ch1-lock.md`).

### `outfit_swaps`: one model for another across sections

```json
{"sections": "ch003_s*.json", "from": "subaru_gown01", "to": "subaru_prison01", "reason": "..."}
```

- Every cast entry `from` in the matching section files (a glob) becomes `to`, after the scene outfit votes; its act
  goes over to the new model (`motion_for`, an "act,face" pair part by part). The line keeps `_src.data_character`
  and `_src.override.outfit_swap`.
- For a look-alike the cards confuse all through a part of the story. Fix it once here, not line by line: check a frame
  of every scene that has `from` (two per scene on one contact sheet), and swap only when none shows it. A line that
  really wears `from` takes a `lines` override, which applies after the swap.
- Chapter 3 (2026-11-22): subaru_gown01 (a grey robe) on 1,261 lines, every sampled frame the prison stripes.
- `"speaker": "<msg_character>"` (optional, 2026-11-23): only that speaker's lines, for a speaker whose card the detector
  reads as another. Check a frame of every such line first. Chapter 3: 痩せた囚人 subaru_prison01 -> prisoner02 (75),
  ティビー ram01 / ram_childhood01 / citizen_girl01 -> tibby_prison01 (64). Entries apply in order (the gown swap first).

### `lines`: published fields of one line

```json
{"section": "ch001_s1001.json", "scenario_id": 69, "video": "02_l329-FAlroM", "t": 237.83,
 "set": {"character": "kan01\nchin01\nton01", "motion": "", "talk_chara": "0"}, "reason": "..."}
```

- Any published field: `character`, `motion`, `talk_chara`, `voice`, `msg_text`, `bg_picture`, `bg_music`, `se`,
  `command`, ...
- A `character` set without a `motion` takes the line's act over to the new model (`motion_for`).
- A `character` set marks the line `_src.shown = 'override'`: the viewer then draws every entry, as the client does
  (without the mark it shows the detected card or the speaker).
- The replaced values go to `_src.override.was`, with the reason.
- `tag` (optional) groups entries a script writes, so it can rewrite them.

**Weak and strong (2026-11-25).** An entry with `"weak": true` is applied as always, but the card and face matchers (`matcher_rules.py`) win over
its character and motion where they decide. An entry without it is strong: the matchers do not
touch that line's character or motion. No entry is weak now: the character and motion of the older ones were based on the old detectors' data and were
retired on 2026-11-25 (`retired_lines.json`, kept for reference). New hand corrections are strong.
`states_report.py N` lists the weak entries a matcher overruled.

### `links`: scene links

Relinking a line that ends in FINISH:

```json
{"section": "ch001_s1045.json", "scenario_id": 22, "video": "sb_GSQbZ7Wsvuc", "t": 70.83,
 "to": {"scenario_id": 24, "video": "sb_GSQbZ7Wsvuc", "t": 84.33}, "reason": "..."}
```

Dropping a false branch:

```json
{"section": "ch001_s1001.json", "scenario_id": 20, "video": "...", "t": ...,
 "drop": {"scenario_id": 106, "video": "sb_LrtYOP_uEaw", "t": 886.67}, "reason": "..."}
```

- **`start`:** `"start": true` moves the line to the front of the file: the section starts there (the viewer, the
  local server and build_data play from the first line). For a build that put another scene's opener first and hung
  the real start off it (4112, 2026-11-30; the server's section start is AdventureSceneProgress is_section_start).
  Drop the fork it hung off the old first line and link whatever led nowhere to that line.
- **`to`:** the line's one FINISH branch now continues at the target. Add `"branch": i` to relink another branch.
- **`drop`:** removes the branch leading to that target. Use it for a copy of another branch, a UI screen read as a
  line, or a fork the build hung off line 1 once the path has a real link.
- Lines that only a dropped branch led to stay in the file, unreachable. `check_structure.py` lists them as
  `c2_dropped`, not as a hard error.
- The old `branch_list` goes to `_src.override.was`.

### `remove`: take a line out

```json
{"section": "ch001_s1019.json", "scenario_id": 61, "video": "03_ec0zpaCmzBI", "t": 367.67, "reason": "..."}
```

For a **partly typed copy**: the build kept a mid-typing reading of the next line as a line of its own (same speaker,
the next line starts with its text, a few seconds before it; its bubble has no page arrow). `override_stub.py remove
<section> <id>` prints the entry.

- Every transition to the line continues at its one successor (a root, or a line whose branches lead to different lines, is
  refused; a choice copy whose options all lead to one line is accepted, 2026-11-23).
- The successor takes the line's `voice`, `bg_music` and `se`, and its non-empty `command` slots, where it has none.
- The line goes from both the annotated and the published file; the successor's `_src.override.removed` keeps it.
- `review_lines.py script` marks candidates (⚠PARTIAL COPY). Check the bubble before removing one: a finished line
  with the page arrow is a real line.

### `insert`: a line the build lost

```json
{"section": "ch003_s3033.json", "after": {"scenario_id": 53, "video": "sb_GG1vfxC0szc", "t": 166.833}, "branch": 0,
 "line": {"video": "sb_GG1vfxC0szc", "t": 172.5, "msg_character": "リカード", "msg_text": "アレやと？　何のこっちゃ",
          "character": "ricardo_prison01", "voice": "advs_ricardo_101hon_030513"}, "reason": "..."}
```

- The new line takes the next free scenario id and sits on the `after` line's branch `branch` (default 0): that branch
  leads to it, and it leads where the branch led. Scene from the `after` line; background too unless `bg_picture` is
  given; music, sound and commands empty; `talk_chara` 1 when it has a card and a speaker.
- `line` holds the sighting (`video`, `t`: the OCR unit's start) and the published fields read on the frame: text,
  speaker, card, background, and the story clip when one played nowhere.
- Entries apply in order after `choices` and before `links`, so a second insert can name the first as its `after` (by
  the first's sighting), and a choice's new option can take an inserted line (3011's 殴る).
- `to` (optional, 2026-11-29): the line the new one leads to, instead of where the branch led. Use it when the `after`
  line ends in FINISH and the inserted line's sighting is also a copy of an earlier line (a repeated reading the build
  merged into its first showing): a `links` entry names its line by sighting and would find the earlier copy.
- `before` in place of `after` (2026-12-02): the new line opens the section. It goes first in the file (where the
  player starts) and leads to the line named, which must be the section's first. `line.scene` gives its scene (else
  the named line's), and `line.clip` makes it a clip line (`video`, no text, `_src.kind` movie). Used once: 1001's
  scene 20, the anime opening adv_movie_10101, sighted by the audio matcher in sb_wSUBxqpD8pI at 18.2 s.
- A missed **scene title card** is not a line override: `analysis/overrides/scene_cards.json` ({video: [{start, end,
  sec, scene, reason}]}) adds it to `scene_cards.py`'s output, and the section is rebuilt.
- After a rebuild, `rekey_ids.py` leaves entries named by text (`"video": null`) alone and keeps every id of a
  section the rebuild did not change (2026-11-29: lines restored from the server share positions, which once moved
  1001:12's dash-line entry to another line).
- For a handful of lines only. A unit the build drops in numbers means a build rule to fix (section 3). 2026-11-23:
  `assemble.good_unit` drops a unit whose reading has a junk row (「ヘAりA..」, a name tab read as text) under its 0.9
  Japanese share: 8 units in all the recordings, 6 of them real lost lines, so they are inserts.

### `choices`: a choice the build missed

```json
{"section": "ch001_s1019.json", "scenario_id": 52, "video": "03_ec0zpaCmzBI", "t": 302.83, "route": true, "taken": 0,
 "options": [{"label": "路上へ", "reply": "人通りの多い道で\nなるべくたくさんの人に話を聞こう", "to": {"scenario_id": 53, ...}},
             {"label": "酒場へ", "reply": "酒場とかさ、\n情報が集まってるところにいこうぜ", "to": {"scenario_id": 68, ...}}],
 "reason": "..."}
```

- The line's branches are replaced by one per option: `label` (`msg_quote_subject`), `reply` (`msg_quote`), `to` (the
  option's first line), `gain` (gain_points; none: zeros). Options left to right as the screen shows them.
- `route`: a route choice (the 分岐発生 banner): `setjunction` goes into command slot 2. `taken`: the option the first
  recording took. The line gets a choice record (`_src.choice`) as `minor_choices.py` writes one.
- How to see one: a replay copy of the line further on (the same text twice, the second followed by the other
  option's lines) is the sign; `review_lines.py frames <video> <t0> <t1>` shows the options and replies between the
  line and the next. Remove the replay copy (`remove`) and link the end of the first option's path to where the
  routes rejoin.
- `key` on an option (optional): the `AdventureScenarioBranchCondition` id of a lock the recording shows on it (lock icon;
  selected, 開放条件が未達成です). Use it for stat conditions (「ノリ 75以上で選択可能」), which name no scene. Scene keys are
  found from their target scene (`build_data.py`). The id goes to `_src.choice.keys`, and the viewer locks the option.
- A route choice whose options lead to different routes also fixes the route the section is cleared on. Put `finish` on
  the last line of the route that ends there.

A `links` entry with `"finish": true` ends a line's one branch (FINISH): the section's end, or a route that continues
in another section.

### `gains`: a choice's rewards

```json
{"section": "ch005_s5012.json", "scenario_id": 10, "video": "...", "t": ...,
 "gains": {"0": [100, -20, 0, 0], "1": [-20, 100, 0, 0]}, "reason": "..."}
```

- Option index (left to right) -> [知識, 勇気, ノリ, 魅力], as the reward popup under the points bar shows it in the
  recording that takes the option. Options not named keep their value. Applies right after `choices`; the old values go
  to `_src.override.was.gain_points`.
- Read the popup, not the bar: a loss is invisible there while the stat is 0, and the story channel's recorder adds 90
  of its own (`ch5-manual-pass.md`).

### `scene_tags`: lines in the wrong scene

```json
{"section": "ch002_s2031.json", "scene": 5010, "from": {"scenario_id": 145, "video": "sb_quN2wUaAwjE", "t": 500.167},
 "until": {"scenario_id": 202, "video": "sb_quN2wUaAwjE", "t": 715.333}, "reason": "..."}
```

- Every line reachable from `from` up to `until` (default: `from` alone) gets `_src.scene` = `scene`. The old tag goes to
  `_src.override.was.scene`.
- Use it where the build missed a scene card. The scene decides the route a section is cleared on in play mode, and
  which option a choice key locks (`viewer-locks-chart.md`). It changes nothing published, only `_src`.

## 3. Recipes

**Wrong character or outfit on a line.** Look at the frame first. One way to cut a frame:

```bash
/c/D/Programs/mpv/ffmpeg -ss <t> -i archive/recordings/<video>.mp4 -frames:v 1 -vf crop=814:1080:552:0 f.png
```

Then set `character`. For a run of lines in one scene, use a `scenes` entry instead.

**Several characters on screen.** `character` holds up to three entries separated by `\n`. Entry *i* goes to slot
Pos*i+1*. The client's `UI_CharaPosition` clips set the layout (`stage.js` `SLOTS`):

| Cast | Positions (x, world units) | Scale |
| --- | --- | --- |
| 1 card | centre | 1 |
| 2 cards | −0.8 / +0.8 | 0.6 |
| 3 cards | −1 / 0 / +1 | 0.5 |

That is about 0.25 / 0.5 / 0.75 of the panel width for three cards. The server data never has more than two. Order
the entries left to right as the frame shows them, and give `motion` and `talk_chara` the same number of entries or
`''` / `'0'`.

Example: 1001's thugs, kan01 left, chin01 centre, ton01 right.

**A line with no card.** Set `"character": "", "motion": ""`. An empty cast hides every card in the client.

**Wrong text** (an OCR slip: 貨 read as 背, 「――」 as 「4」, stray 「..0」 / 「D。」). Read the bubble in the frame, then
set `msg_text` with the real line breaks (`\n`).

**A voice clip on the wrong line, or missing.** Set `voice`.
- Story clips are `advs_<speaker>_<ch><route>_<EESS><n>`. The clip numbering slot says which lines it can belong to
  (`ch1-lock.md`, "Unplaced story clips").
- Not every line is voiced: story clips cover voiced stretches only, and generic cues (`vo_adv_<bank>,<cue>`) play on
  40-53% of the other lines (`d7-audio-gaps.md`).

**Background or music on a line the detectors never saw** (lines a rebuild added after the lock). The build gives
such a line a stale background. Set `bg_picture` to what the frame shows, usually the same as the lines before and
after it.

**A scene that ends early (back to the menu).** Run:

```bash
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/find_dead_ends.py [--sections 2011,2012]
```

It lists every FINISH before a section's last scene:

- **`jump`:** a section in the master data's `next` list starts at the following scene (1002 scene 23 →
  1026 ヴィルヘルムVer. at 24). The viewer offers that section. Leave it.
- **`gap`:** no recording carried the path on. In a 全選択肢 replay the recorder plays reply A, reloads the choice,
  plays reply B and goes on, so A's path stops with A's reply.

Each gap needs a link to where A rejoins B:

- **twin:** A's last line repeats a line on B's path (「イア！」, 「はは……」). Link to the line after the twin; the finder
  names it.
- **parallel replies:** A and B are each a reply of one or two lines. Link A's last line to the first line after B's
  reply that answers either option (the next speaker's turn, a scene card).
- **the build lost a link:** the recording plays straight on from the line (`recording next`); link to that line.
- **server data:** where `archive/backup/scenario_20261028` has the line (some chapter-1 sections, partly), its
  transition is evidence. Note that a server FINISH can be a route jump.

Then check the result with `find_dead_ends.py` again: no `gap` should be left. Rebuild the viewer data and play the
choice both ways.

**False forks.** A fork with no option labels is a rebuild artefact: a copy of a branch, two OCR readings, or entry
points hung off line 1. The viewer plays branch 0. Drop the copy when one branch is clearly the duplicate or junk.

**A line missing from the build.** This is not an override. Find it with `find_dropped_units.py` (reading units no
line holds), fix the rule that dropped it (`assemble.good_unit`, `build_sections.key`), and rebuild (section 5).

## 4. Applying and checking

1. Back up: `archive/backup/<name>_before/` (at least `rebuild/annotated` and `scenario`).
2. Write the entries.
3. Apply with `--relock` and read the log:

   ```bash
   .venv/Scripts/python.exe -I -X utf8 analysis/scripts/apply_detections.py --relock > archive/detect/apply_x.log 2>&1
   grep -E "^overrides|override:" archive/detect/apply_x.log
   ```

   `overrides:` counts what was set; any `override: no ...` line is an entry that did not apply.
4. Run `diff_fields.py archive/backup/<name>_before/annotated archive/rebuild/annotated`. Only the fields you set may
   move, on as many lines as you set.
5. Run `check_structure.py`: the hard errors must stay where they were (2 known in chapters 0-1). Dropped lines show
   as `c2_dropped`.
6. Run `apply_detections.py` again without `--relock`. It must pass the lock: the result is reproducible.
7. Run `viewer/tools/build_data.py`, then look. Use `node viewer/tools/run.mjs compare <sec>:<a>-<b>` (the report's
   rows hold the thumbnails), or play the scene.
8. Commit, with the configured identity and no attribution lines.

## 5. The lock and rebuilds

- **The lock.** `analysis/overrides/ch1_lock.json` holds a sha256 of each locked published file. The apply builds
  every section, then compares before writing anything. If a locked file would change, it names the sections and
  writes nothing. `--relock` writes the new hashes.
- **Rebuilds.** Restoring lines means rebuilding, which renumbers lines. The sequence, as run for D9 and on
  2026-11-19 (`B` = the backup of build, scenario, annotated, `archive/detect/*.json`, overrides, reports):

  ```bash
  P=".venv/Scripts/python.exe -I -X utf8"
  $P analysis/scripts/build_sections.py archive/scenario_build archive/build_report.json
  $P analysis/scripts/minor_choices.py archive/scenario_build
  python -I -X utf8 analysis/scripts/apply_voices.py archive/scenario_build archive/voice/asr_ch01.json archive/voice_report.json   # system Python (pykakasi)
  $P analysis/scripts/finalize_rebuild.py archive/scenario_build
  for f in cards faces bg; do $P analysis/scripts/rekey_detections.py $B/annotated archive/rebuild/annotated archive/detect/$f.json archive/detect/$f.json; done
  $P analysis/scripts/rekey_ids.py $B/annotated archive/rebuild/annotated archive/detect/{voice_cues,voice_grunts,voice_gaps,choices_wiki,music_fixes,commands,slot2_waits,fog,barks,quake_review,voice_gap_scores,commands_detect}.json analysis/overrides/lines.json
  # lines the rebuild moved to another section (2026-11-22): their records follow them. Card and bg records of moved
  # lines are dropped by rekey_detections.py: run the mover on the backup's copies and append what it moved
  $P analysis/scripts/move_section_lines.py $B/annotated archive/rebuild/annotated <old sec> <new sec> archive/detect/<files>.json
  ls archive/detect/fx_*_review.json archive/detect/fx_rank_cutin.json archive/detect/fx_se_cutin.json | xargs $P analysis/scripts/rekey_line_overlays.py
  $P analysis/scripts/apply_detections.py --relock
  ```

  Then run the checks of section 4, with `diff_fields.py --renumbered`.
- **Lines a rebuild adds after the lock.** They have no detection (no card, background or motion reading). Check each
  one's cast and background against the frame and set them by override (section 3).
- **Chapter scope.** `build_sections.py` reads only the recordings of `archive/playlist_sb.txt` (chapters 0-1). A
  later chapter's recordings (`archive/playlist_sb_ch2.txt`, ...) must not reach chapter 1's build or its bigram
  corpus.

## 6. Entered so far (chapters 0-1)

| Kind | Entries | Notes |
| --- | --- | --- |
| Scene outfits | 8 | Felt with ears (felt_beast01) in 1006 scenes 2-4 and 1007 scenes 1-3; Subaru's butler suit (1018 sc 5) and tshirt (1045 sc 54) (`ch1-lock.md`) |
| Cast | 11 | 1007:83 reinhard_formal01; one-line characters 1002:58 ton01, 1004:29 nobody, 1007:5 felt_beast01, 1049:159 felt01; the thug trio on 1001's five チンピラたち lines; 1014:60 nobody |
| Voice | 4 | story clips placed by their speech reading (1002:289, 1007:266, 1009:68, 1029:41) |
| Text | 9 | OCR slips: 1021:33, 1027:49/50 (金背), 1009:122, 1014:59, 1025:43, 1010:173 (邂逅), 1019:152 and 1029:243 (「――？」 read as 「4？」) |
| Background | 8 | the lines the 2026-11-19 rebuild restored (「NPCモブ」 ×2, 「聖金貨5000枚」, 「2対2」, 「4倍強かよ」 ×2, 「何言ってんだ？」, 「FOE」) |
| Links | 31 | every mid-section dead end that was not a route jump, in 18 sections (2026-11-19, below) |
| Route ends | 3 | `finish` on 1002:324 (本編), 1002:142 (ラムVer.), 1041:54 (本編): each route ran on into a replay copy of the opening choice, so 1021, 1028 and 1042 could never open in play mode (2026-11-22, `viewer-locks-chart.md`) |
| Removed lines | 15 | partly typed copies (2026-11-20, all checked on the bubble, no page arrow): 0:45, 0:78, 1001:9/47/88, 1002:287, 1009:76, 1010:78/89, 1014:15, 1019:16/61/149, 1025:123, 1028:24. Not removed: 1003:46, 1004:232, 1013:238 (finished lines that the next line repeats in part); 0:46/47 are the same finished line twice (a duplicate, left) |
| Review fixes | 47 | 1019 (11: text 70/83/93/100/110/154, faces 63/72/75/83/119, backgrounds 72/75/96), 1012 (22: 11 texts, 9 faces, 3 backgrounds), 1005 (7: 2 texts, 5 faces, 1 background) and 1020 (7: 3 texts, 2 casts, 2 faces); 2026-11-20, `override-review.md`, tag `review` |
| Choices | 1 | 1019:52, the 路上へ / 酒場へ route choice; its replay copy 1019:67 removed, and 1019:66 (end of 路上へ) linked to 1019:115, the start of scene 9 (inferred: no recording plays on after 66) |
| Dropped branches | 7 | 1001:7 (a copy of 「止まれ」), 1001:20 (the newer client's tutorial screens), 1004:62 (a replay's copy), 1009:102 (an OCR copy), and the line-1 forks of 1002, 1010, 1045 once their stretch was linked |

### Scene links (2026-11-19)

Chapters 0-1 had 41 FINISH lines before their section's last scene; the viewer showed "the rebuilt script breaks off
here" or skipped to the next section.

- **Route jumps (11), left alone.** 1001 → 1014, 1002 → 1026 / 1027, 1003 → 1015, 1004's four plans → 1041 / 1048 /
  1046 / 1047 (the scene each plan ends in is followed by the first scene of a Ver. section), 1010 → 1009, 1019 → 1010.
  The server data agrees where it has them (1003:58, 1010:212, 1019:151 end in FINISH there too).
- **Gaps (31), linked.** 12 twins, 15 parallel replies, 3 links the build lost (the recording plays straight on), and
  1015:44 from the server data's own link.
- **Before the links, two of them were skipping ahead to the next section.** 1004:63 (Reinhard's reply, in scene 4)
  and 1010:221 (in scene 12) are in a scene whose next scene starts another section.

Choice by choice, the reasons are in the entries. `find_dead_ends.py` now lists no gaps for chapters 0-1.

### Open, for later

- **The scene no recording covers:** 1026 scene 24 (`check_structure.py`'s known missing scenes). It needs another
  recording (S0) or the voice-pack skeleton as a lower tier (X5). (1001 scene 20 is the prologue clip, inserted
  2026-12-02 with `insert` `before`.)
- **kan01's placement in the three-card cast.** The recording shows him smaller and lower than the viewer draws him
  (1001:69, compare scene 0.72). The model's client placement is worth a look.
- **The bald thug of 1002:26:** no model found.
- **1025:69/85:** the dark-room Subaru.
- **Motions:** 164 motion conflicts and 2,058 near-tie motions, left as they are.
