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
  魅力 40, 1041 scene 7) is not applied: both options of that junction lead to the same scene in the rebuilt data.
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
