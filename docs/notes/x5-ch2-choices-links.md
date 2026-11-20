# X5: chapter 2's choices (wiki reconcile) and scene links (2026-11-20)

The manual steps 2 and 4 of `x4-chapter-pipeline.md` for chapter 2, plus what became automatic on the way.

## Choices: the wiki list

**Source.** The Gamerch wiki's chapter 2 index (https://gamerch.com/re-zero-rezelos/entry/185359) and its episode
pages:
- 本編 1-20;
- エミリアver 5, 6 and 11前編;
- IF：ロズワール 3-5 and IF：ラインハルト 8.

本編16, 19 and 20 and エミリアver 11後編 have no choices. エミリアver 16-18 have no pages. A web-reading model
transcribed the pages. Every source URL is in the file, so it is a candidate list, not evidence.

**File.** `archive/external/choices_ch2.json` holds 79 choices in chapter 1's format. Gain order is 知力, 勇気, ノリ,
魅力; the chapter 2 pages call 知力 知識. Each choice is tagged with how its stats were tied to options:

| mapping | How it was tied | Choices |
| --- | --- | --- |
| explicit | a challenge table or a page comment names the option, or both options give nothing | 36 |
| order-inferred | stat lines in left, right order | 36 |
| conflict | the page contradicts itself; null where it cannot be placed | 2 |
| ambiguous | one stat line for two options (IF：ロズワール 4-5); null | 5 |

**Episodes to sections.** Every wiki choice was scored against every chapter 2 fork; the votes are
`EPISODE_SECTIONS_CH2` in `reconcile_choices.py`:
- 2514-2517 replay 本編12-15 on the エミリア route, with the same choices.
- 2511 has 本編4's 王の理由 choices again.
- 2013 opens with 本編2's 使用人の日々.
- 2024/2025 are エミリアver 5/6, whose 裸の付き合い has the same labels as 本編4's 使用人再び but other stats.

`assign` now matches one-to-one inside each section, so one wiki choice can match in each of its sections. Chapter 1's
map has one section per episode, so its matching is unchanged.

**Changes to `reconcile_choices.py`.**
- `--chapter N` picks the wiki file, the sections and the points.
- The bar's change may be up to 250, because chapter 2's gains reach 200. Chapter 1 keeps 50.
- The overlay keeps the other chapters' entries.
- `apply_detections.py` maps each section to its own chapter's file (it was `ch001` only).
- Chapter 1 checked by a re-run to a scratch file: the `apply` flags of all 171 entries are unchanged. One new match is
  the 1019 route choice the overrides added; two entries have more bar readings in the newer `points.json`. The
  chapter 2 run does not touch chapter 1's entries.

**Result.**
- Matched: 83 choices, 166 options.
- `detect_arrows.py` on the 83 matched lines: 1.4 min.
- Our data had no gain on 126 options.

| Status | Options |
| --- | --- |
| confirmed_by_frame | 134 (52 by the bar's exact change, 82 by the arrows' sign pattern) |
| wiki_only_unverified | 26 |
| conflict | 6 |

- Arrow checks: 131 match. Against chance, only 37 of 145 match when compared with another choice's arrows. On the
  sightings that took an option, the dominant arrow pattern equals the wiki's on 100 of 115.
- Applied: 117 options get the wiki's gain, and 10 get the wiki's spelling (its spelling is in a raw OCR reading at the
  buttons).
- Not applied: the arrows contradict 7 options (`attribution_disagrees`) and 6 are conflicts.
- Wiki-only: 5. They are route choices whose labels our data lacks (職を優先/欲を優先, 食っちゃ寝放題/金！, かまわないで/
  かくまって, 踏みだす/……, 終わった話/実は……). Ours-only: 36, mostly sections the wiki has no page for (2811-2814,
  2911-2913).

## Scene links

`find_dead_ends.py` on chapter 2 found 20 gaps. Each was read with `override_stub.py show`, the branch paths and the
section's scene layout. The 26 `links` entries in `analysis/overrides/lines.json`:

| Kind | Lines |
| --- | --- |
| twin (the reply repeats a line on the other branch; continue after it) | 2011:56→59, 2023:33→38, 2511:224→229, 2514:25→30, 2518:53→56, 2712:39→43, 2811:101→105, 2813:103→107 |
| parallel replies | 2041:99→102 (「よろしい」 joins after 「うるさいのよ」/「サーセン」), 2051:9→10 |
| false fork (a labelless fork; the recording plays the two paths one after the other): link and drop | 2052:55→56 / drop 54→56, 2515:56→57 / drop 55→57, 2511:115→116 / drop 104→116, 2814:31→32 / drop 2→32 |
| scrambled stretch, put in the recording's order | 2044: 30→151, 164→31 (branch 0), drop 23→151, drop 24→31 |
| route end (`finish`; the section's later scenes are another route's, the story goes on in the next section) | 2021:116, 2031:202, 2054:98, 2511:260 |

`find_dead_ends.py` now reports a line with a `finish` entry as a `route end`, not a gap.

**Left open.** 2013:185: lines 122-186 of 2013 come from the 本編2 recording. 184-185 are the start of IF：ロズワール's
ロズワールからの褒美, after a reload, so line 183 has no recorded continuation. Which section that stretch belongs to
needs a look at the scene cards; no link was guessed.

## Results (apply 2026-11-20)

- **Apply.** `apply_detections.py` passed the chapter 0-1 lock.
  - Wiki overlay: gain 317 options and label 22, chapter 1's included; 4 kept ours (`kept_ours_arrows`).
  - Overrides: linked 48, branch dropped 13, finished 4 (chapter 1's 32, 7 and 0 among them).
- **Chapter 2 fields moved**, key-matched `diff_fields` against `archive/backup/ch2_auto_stages_before_20261120_1539`:

| Field | Lines | Why |
| --- | --- | --- |
| `branch_list` | 90 | links, drops, wiki gains, labels |
| `voice` | 2,285 | the voices stage: cues, grunts, gap clips |
| `command` | 45 | the commands stage |
| `motion` | 2 | the new variant groups |

- **Chapters 0-1:** no field moved.
- **Chapter 3:** 4,106 `bg_picture` changes. Chapter 3's background detection had finished (bg.json, 15:31) when its lane was
  paused, before its apply; this apply carried it.
- **Forks with stat gains:** 75 of 113, 68 of them from the wiki.
- **Checks:** `check_structure.py` gives 0 hard errors. `find_dead_ends.py` gives 4 route ends and 1 gap (2013:185, open,
  above).
