# Progression locks and the chapter chart in play mode (2026-11-19)

The game shell (`run.bat`, play mode) now has the game's progression locks, as two options. The section select is the
game's chapter chart in place of the two-column list. The developer view (`?dev`) is unchanged.

## Files

| File | What |
| --- | --- |
| `viewer/tools/build_data.py` | `progression()`: writes `data/progression.json`; index sections gain `pos`, `root`, `end`, `if`, and scenes gain `id`, `route`, `end` |
| `viewer/src/shell/progress.js` | `Progression`: section, chapter and choice locks, keys, clears, reset |
| `viewer/src/shell/shell.js` | The chart (`buildSections`, `sectionCell`), the condition dialog (`openCondition`), chapter locks in the story select, the settings' ストーリー tab, `markCleared(section, last)`, `lineShown` |
| `viewer/src/player.js` | Locked choice options (`choiceLock`) |
| `viewer/src/main.js` | Wiring: section ends clear first and offer only open sections; lines announcing a key earn it |

## What the client does, and what is inferred

Read from the decompiled client (`analysis/decomp/Stella.Scenes.ADVSectionSelect.*`, `…ADVSectionChartMap.*`,
regenerated this session with `tools/ghidra_work/run.sh decomp`):

- **Grid** (`Settings` .cctor, `SceneNode.CalcPos`): a section's cell centre is at x = 290 · sec_pos_x and
  y = −100 − 325 · sec_pos_y. Scenes use 320 and −240. `ScrollViewSections` uses cells `adv_section_part_ui_01`, or
  `_02` for an IF route (`route_type` 1). The map opens at scale 1.15 (range 0.2–1.5) with a scroll margin of 300 × 240.
- **Route lines** (`ScrollViewBase`, `RouteChip`, prefab `ChartMap_RouteChip`): chips `chart_map_line_A_01..04` (grey
  #dbe1ef: T, cross, straight, corner), `B_*` (cyan #34ffdb, a route passed) and `C_01`. A chip is 30 units with an 8-unit
  bar. The viewer draws the same lines as 8-unit bars in those colours, rather than tiling the chips. A route runs from
  the parent down to the gap below its row, across, and down into the child. An END cell has its end line,
  `adv_section_chart_txt_chapter_end_route` (章：END) and its route below it (`root_chapter_end`).
- **Locked cells** (`SectionIcon.SetLockView`, `HasUnknownType`): if any condition has type 1 or 2, the thumbnail is
  covered (#3a383f) with `adv_section_chart_txt_unknown_section` (`?`). Otherwise it shows `ic_lock_01` and
  `adv_section_chart_txt_open_condition` (開放条件). A tap opens the conditions (`ShowSectionCondition`), drawn here as a
  dialog with `adv_condition__ex_Section` and 達成 / 未達成 per condition.
- **Header** (`View.SetupText`): `adv_section_chart_txt_chapter_end` (章END到達ルート) and
  `adv_section_chart_txt_complete_num` (コンプ済み話数), each as value/max.
- **Locked choice option** (`ADVChoice`, prefabs `adv_subaru_tell`, `adv_tell_large_l/r`): `root_locked` (lock base) on
  the option, and `ic_lock_02` before its label. While it is selected, `root_tell_locked_*` shows instead of the reply:
  開放条件が未達成です, `root_exist_condition_one` with 「<key>」を入手する, 入手方法 and the key's `unlock_condition`. Releasing
  on it plays `sel_locked` and the choice waits again. Arrow and number keys do not pick it, and auto mode takes the other
  option.

Inferred, because the server evaluated these and the client only shows text:

- **Section conditions.** `build_data.py` parses the 231 texts into `all: [{type, text, any: [[section, route|null]]}]`.
  Every reference resolves inside its own chapter (0 unresolved, 0 cross-chapter). Each route a reference names is a
  route that section has scenes on. Type 4 names some sections by their family route (『本編 第7話[♪]「本編：ヴィルヘルムVer.」』
  is 本編：ヴィルヘルムVer. 第7話). Type 5 (メインクエスト「1-3」, only 1014) is met once a section leading to it is cleared.
  Type 8 (hold a section key; chapters 4–5 only) stays locked, since no choice key is one of these.
- **Clearing on a route.** A section reaching its END records the `route_name` of the scene the script ended in
  (`progress.routes`). For example, 1002 ending in scene 50 is cleared on 本編：ユリウスVer., which opens 1025.
- **Keys.** A challenge key is earned when its challenge's section is cleared, since the challenge conditions were the
  server's. A key is also earned at a line announcing it: 1010 line 173 「路地裏での邂逅」の鍵を入手. Keys with no challenge
  (medal exchange, a branch taken, ???) are earned when the section holding the locked option is cleared.
- **Which option a key locks.** For each choice line of a rebuilt section, the option's path is followed through up to 8
  single-successor lines. If it enters the key's target scene, and the choice is in the key's source scene, that option
  is locked. 8 locks are found: 1002 lines 1, 12 and 258; 1003 line 35; 1004 lines 31, 33, 35 and 37. 103302
  (「ミミ再び」, scene 34) has no choice leading into its scene in the rebuild. The one stat lock in chapters 0–1 (103101,
  魅力 40, 1041 scene 7) was not applied at first: both options seemed to lead to the same scene, because 別れる ran on into the IF scene. Fixed and applied on 2026-11-22 ("Chapter 2", below).
- **Chapters.** Their real conditions are main-quest battles (`QuestBattleStage`), which the viewer does not have. With
  chapter locks on, the stand-in is that the story chapter matching the quest's area has reached an END: chapter 2 needs
  an END of chapter 1, 新章1 and 新章3 need one of chapter 2, and so on. A chapter the viewer cannot play counts as
  reached. The 新章2 shortcut key is listed as an alternative.

## Options (settings → ストーリー tab)

- **ストーリーの開放条件**: `settings.storyLocks`, **on** by default, as in the game. Turned off, every section of an
  open chapter can be played and no choice option is locked.
- **章の開放条件**: `settings.chapterLocks`, **off** by default. The game opened chapters on main-quest battles, which the
  viewer cannot offer, and a stand-in condition would only block content the player can otherwise reach. Chapters 0, 1
  and 新章4 (the playable ones today) have no condition, so the option changes nothing until chapter 2 is published.
  With it off, any chapter can be started, and the story locks still apply inside it.
- **プレイ状況をリセット**: asks first, then clears `progress.cleared`, `routes`, `keys`, `seen` and the autosave (the
  resume point). Save slots, settings and the last chapter/section are kept.

Settings persist in `rezelos.settings`, and progress in `rezelos.progress` (cleared, routes, keys, last).

## The chart screen

- Cells: every section of the chapter, including 未収録 ones, which are covered and dimmed. The prologue shows only its
  playable section, because its 42 tutorial sections share cells. Each cell has the route, title, thumbnail or lock
  cover, the anime tag, the チャート button (`adv_section_detail_btn_root_txt_title`; it opens the section's detail with
  its scene list), the Clear badge, and the 前回 marker on the section last played.
- Input: drag to pan (DOM pointer events, so a drag that starts on a cell pans too), two-finger pinch, the wheel scrolls
  (Shift: across), Ctrl + wheel or + / − zooms, arrows pan. The map opens on the section last played, else the root.
- Section ends (`main.js` `sectionEnd`): the section is cleared first, then only open next sections are offered. The
  keys earned are announced as toasts.

## Checked in the preview (port 5181; 5180 belonged to another session)

- Chapter 1's chart: the root open, 第2話 開放条件 (its quest condition), 第3話 onwards `?`, branches and IF routes zoomed
  out, cyan routes between cleared cells, the 前回 marker.
- Clearing 1001, 1014, 1019, 1010 and 1009 earns keys 101801, 102902, 102401 and 103302. 1002 cleared ending in scene 50
  opens 1025 only (1021 and 1026 stay locked). The section end then offers 第7話 ユリウスVer.
- Locked choice: 1002 line 12 without 「銀髪を探せ？」's key. The option shows its lock. Held on it, the locked panel shows
  the key and 入手方法; released, the choice waits again. Picking it with the arrow key does nothing.
- Condition dialog for 第7話-前編 (本編 第6話[♪]を「本編」でクリアする, 未達成).
- Settings: the tabs; story locks off makes 1021 open and the setting persists; chapter locks on: chapter 2 is locked
  until chapter 1 has an END. Reset clears progress and the autosave and keeps slot No.01 and the settings.
- 新章4's chart (IF route, END marker) and the prologue's single cell. `?dev` loads 796 sections.

Not checked: a full playthrough to a section end (the `finished` event was fired by hand), a key-announcing line reached
by playing, phone-sized windows, and `run.mjs compare` (play-mode paths only; `choiceLock` is unset in `?dev`).

## Chapter 2 (2026-11-22)

`build_data.py` wrote chapter 2's progression with the rest. The master data has 7 choice keys and 46 section
conditions for it, all resolved. The rebuild let much of it fail:

- **Lock table before the fixes.** 3 locks were found:
  - 2021:63 エミリアたん (103701), right;
  - 2054:88 実は…… (103102), right;
  - 2511:205, with both options locked by 105801, wrong.

  101001, 104101, 108001 and the stat lock 108601 locked nothing.
- **Sections that could never open.**
  - 2012 ended only on IFルート：ロズワール, so 2013 (「本編」でクリア) stayed locked.
  - 2041 ended only on エミリアVer., so 2042 stayed locked.
  - 2031 never ended on IFルート：姉妹・ペトラ共通, so 2511 and with it all of 姉妹 / ペトラ (2512-2518, 2811-2814,
    2911-2913) stayed locked.

**Cause.** Route choices the build read as plain lines (one branch, `setjunction`), each running straight into the
locked IF scene. Also a swapped pair of targets, and a missed scene card. Each was read off the recording frames
(`review_lines.py frames`). The 分岐発生 banner after the pick (「…へ移行」) names the route an option enters.

| Line | What the recording shows | Override |
| --- | --- | --- |
| 2012:69 | エミリアたん / ラムとレム (326.7-331.3, sb_3qTrMqLyyAI); Puck answers エミリアたん; IF：ロズワール after a reload | `choices` (ラムとレム → 72, key 101001); `finish` 71 (本編 ends; its 使用人の日々 is at 2013:122-183) |
| 2041:29 | かまわないで / かくまって (121-126, sb_w7GPxyjLluo); replayed at 591 as line 131, かくまって → 本編：エミリアVer.へ移行 | `choices` (かくまって → 132, key 104101); `finish` 130; `remove` 131 |
| 2031:104 | 三度目の正直 left, 欲望に忠実に right (487); after 三度目の正直 IFルート：姉妹・ペトラ共通へ移行 | `choices` in screen order (key 108001 found from the target scene) |
| 2031:106 | 食っちゃ寝放題 / 金！ (470-476, sb_quN2wUaAwjE); 金！ locked: 開放条件が未達成です, ノリ 75以上で選択可能; 食っちゃ寝放題 ends the section after Ram's yawn; replayed at 724 with enough ノリ: 金！ → IFルート：ラインハルトへ移行 | `choices` (金！ → 108, `key` 108601); `finish` 107 |
| 2511:205 | 屋敷に残る taken first → 206 (896.5); the replay takes 屋敷を出る → 261 (1245.2) | `choices` with the targets swapped back |
| 2031:145-202 | 三度、使用人に (5010), tagged scene 20 | `scene_tags` 5010 |
| 2511:261 | Subaru's line after 屋敷を出る, still 宣告 (5040); tagged 5050 | `scene_tags` 5040 |

**New mechanisms.**
- `scene_tags` overrides (`apply_detections.py apply_scene_tags`).
- `key` on a `choices` option (`_src.choice.keys`), for locks the recording shows that no scene names.
- Stat locks in the viewer: `keys[id].stat = [point index, value]`, parsed from unlock_condition. `Progression.choiceLocks`
  opens the option on the player's memory points. The locked panel uses `root_none_condition_one`: the condition line, no
  入手方法, as in the recording.
- `build_data.py` prints two checks for every rebuilt chapter:
  - `no END on the route` (a condition no reachable END can meet);
  - `key locks nothing`.

**After.** Chapter 2's locks:

| Line | Locked option | Key |
| --- | --- | --- |
| 2012:69 | ラムとレム | 101001 |
| 2021:63 | エミリアたん | 103701 |
| 2031:104 | 三度目の正直 | 108001 |
| 2031:106 | 金！ | 108601, ノリ 75 |
| 2041:29 | かくまって | 104101 |
| 2054:88 | 実は…… | 103102 |
| 2511:205 | 屋敷に残る | 105801 |

- No route condition is unreachable, and no chapter 2 key is left unplaced.
- How each key is earned: 101001, 105801 and 108001 come from the medal exchange, so clearing their section gives them.
  103102, 103701 and 104101 come from challenges (clearing 2044, 2012 and 2025).

**Left as it is.**
- 2012:65 (職を優先 / 欲を優先) is still one branch (欲を優先). 職を優先's path (to 使用人の日々) is in no recording of 2012;
  its 使用人の日々 lines sit in 2013.
- The 金！ path skips Ram's yawn. Both options yawn on the same line 107, which now ends the 本編 route.

**Found in chapter 1 by the new check, and fixed (relocked).** The same fault three times: the route's last line ran
into a replay copy of the section's opening choice, so the section never ended on that route.

| Line | Route that now ends there | Opens | Evidence |
| --- | --- | --- | --- |
| 1002:324 | 本編 (異世界の味, scene 4) | 1021 | sb_67a3cQQTxGQ 494.6-499: the section-end transition, then the reload of choice 12 (325-326, copies of 12-13) and 本編：ラムVer.へ移行 |
| 1002:142 | 本編：ラムVer. (貴人と徽章, 13) | 1028 | sb_67a3cQQTxGQ 1041.7-1046: the transition, then the reload of choice 258 (143-144) and 本編：ユリウスVer.へ移行 |
| 1041:54 | 本編 (遭遇, 7) | 1042 | sb_IP058TxVCCQ 263.9-267: the transition after 別れる, then the reload of choice 53 and IFルート：オットーへ移行 |

- The four replay copies in 1002 stay in the file, unreachable: `check_structure` lists them as `c2_dropped`; hard errors
  are the 2 known.
- 1041:53 引き止める is locked by 魅力 40 (key 103101), shown in the same recording (257.3). The build flagged it
  (`_src.choice.locked`); `build_data.py` pairs a flagged option with the one stat key of its scene.
- The earlier note above ("both options of that junction lead to the same scene") was the same missing end.
- Chapter 3's manual steps are not done yet. The check lists 3042 and 3056 there.

Checked in the viewer (port 5183, play mode, story locks on), with progress.js loaded through Vite against the published
data:
- **Stat locks.** 2031:106 金！ is locked at ノリ 55 and open at 75. 1041:53 引き止める is locked at 魅力 39 and open at 40.
- **Key lock.** 2511:205 屋敷に残る is locked until key 105801.
- **Openings.** Clearing 2012 on 本編 opens 2013, not 2711, and gives 101001 and 103701. Clearing 1002 (scenes 4 and 13)
  and 1041 (scene 7) opens 1021, 1028 and 1042.
- **The 2031:106 panel, played from a resume point at 105 with ノリ 55.** 金！ shows its lock icon. Held, the panel reads
  開放条件が未達成です and ノリ 75以上で選択可能, as the recording at 473 s. Released on it, the choice waits again. No console
  errors.

## The next section at a section's end (2026-11-22)

**The game offers no choice.** After a clear, the section chart marks one cell NEXT (`AdventureSectionListViewResponse.
next_section_id`, set by the server), and 次に進む goes there; the recordings show only that button. The route the section
ended on decides it. The viewer's *Where to next?* picker (`main.js` `sectionEnd`) was a stand-in. With story locks
on it came up whenever several next sections were open, for example after an earlier play had opened another route.

**Now.** `Progression.routeNext` picks, among the master data's next sections, the one whose unlock condition names this
section cleared on the route it just ended on (else the one naming it with no route). The Ver. jump by scene number
(1002 → 1026 at scene 23) still comes first. All playable sections are searched, not only the `next` list, because
1002's `next_section_id` leaves out 1021. On chapters 1-2 every END/route pair checked resolves to one section, among
them 1002 本編 → 1021, ラムVer. → 1028 and 1041 本編 → 1042. Examples:
- 2031: 本編 → 2032, 姉妹・ペトラ共通 → 2511, ラインハルト → 2611;
- 2511: 姉妹 → 2512, ペトラ → 2811.

The picker stays for what this cannot decide.
