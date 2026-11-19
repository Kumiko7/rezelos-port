# Play mode: the story menu and launcher (2026-11-18)

The viewer's default page is now a story menu: you pick where to start, then play forward the way the game does. The
developer view (every section, server data, calibration, the comparison pane) is still there at `?dev`, and every
unattended run (`?compare=`, `?detect`, `?framing`) switches to it on its own, so `run.mjs` is unchanged.

## Launcher

`run.bat` at the repo root (was `play.bat`; the game shell replaced the story menu, `docs/notes/launcher.md`) (CRLF, pinned by `.gitattributes`: `*.bat text eol=crlf`). Double-click it:

- If something on `http://localhost:5180/` already serves `data/index.json` (another window, or a session's preview),
  it opens that page and exits.
- Otherwise it checks for Node/npm and the generated data (`viewer/public/data/index.json`), installs the viewer's
  packages on the first run, and runs `npm run dev --prefix viewer -- --open --strictPort`. Vite opens the default browser
  once it is ready. Closing the window stops the server. If the port is taken by something else, it says so and waits.

Tested by running a copy whose browser and server commands were replaced with `echo`: with the server up it takes the
reuse path, with it down it takes the start path. The `--` arguments reach Vite (checked on port 5198).

## Menu

- **What is listed:** sections that `index.json` marks `rebuilt`, without chapter 99 (calibration) or any section
  marked `route: calibration`. That is the prologue and the 34 chapter 1 sections. Server-only sections are hidden in
  the UI. `build_data.py` and `index.json` are unchanged, because `?compare=9901` and other runs still need every section.
- **Order:** story order within a chapter. That means by episode (第N話), then main route before IF routes, then
  前編 / no part / 後編, then 本編 before its Ver. sections, then route name.
- **A section's panel:** *Play from the start*, a button per scene (title card shown), and *Line* (any `scenario_id`,
  with a preview of its text). A scene starts at the first line of that scene reached by walking the script from line 1
  (all branches, breadth first). Lines that walk never reaches fall back to file order.
- **Deep links** (`#s=<section>&l=<line>`) open a *Resume* card. Browsers block audio until the page has been clicked,
  so playback waits for that click.

## Playing

- Click or tap the stage, or press Space / Enter, to advance. The in-game AUTO and ×5 buttons work, and so does the
  toolbar under the stage: Menu (Esc), Auto (A), ×5 (S), text speed normal / fast / instant (T), full screen (F).
  Ctrl goes straight to the next line (a clip included); held, it skips line after line until a choice
  (`docs/notes/launcher.md`, second pass).
- **Choices** use the game's own choice UI (`Player.dialogueChoice`). They always wait for the player, even in auto
  mode (`player.askChoices`), as the game does. To choose, hold and drag as on the phone (`Player.holdChoice`, 2026-11-19):
  a press anywhere above the menu row presses the slider (the scene shrinks into a card); the handle follows the pointer,
  and once over an option's collider (collider_l/_r: 400 wide, centred 340 from the centre, so from 140 GUI units on, just
  inside the small Subaru at 200; until 2026-11-19 the collider's centre was taken for its edge, and the handle had to go
  most of the way to the big face) that option is selected, its reply opening in the large bubble
  (`selected_entry`, `adv_tell_large_entry_*`); dragging back or across switches (`selected_back`, `adv_tell_large_back_*`).
  Releasing with an option selected picks it and plays the rest (the card drops, the other option leaves, the decide);
  releasing with none, or after dragging more than 220 units up, undoes the press (`stage.cardUnpress`, the `back` clips)
  and the choice waits again with its 分岐発生 banner. ← / → or 1 / 2 still pick while nothing is held. The scenario
  continues at `branch_list[pick].transition_list[0].next_scenario_id` (client-spec section 5).
- **Unlabelled forks** (18 two-way forks, plus 1002 line 1 with three ways) are left over from the rebuild: play entry
  points and OCR variants (findings, "Structure fixes"). Play mode does not offer them as choices
  (`player.skipUnlabelled`) and takes branch 0. Three choices have a third, unlabelled successor; only the two labelled
  options can be picked.
- Each start (a section, a scene, a line, or the next section) begins on a black stage (`Stage.clear()`). Before this,
  the previous section's background and card stayed up through the title card and for about a second after it, until
  the first line's card dissolve brought in the new picture. Checked: when 1015 is started after 1003, its first line
  begins with no background or card on stage. A mid-section start (1003 line 90) shows that section's own restored
  background.
- **Memory points are the player's own** (`player.ownPoints`). Every rebuilt line carries the bar as the recording
  showed it (`_src.points`, detect_points.py), and the player used to set it on each line. That follows the recording
  player's choices, so a choice's gain vanished on the next line. In play mode the bar works like this:
  - It starts from the recording's latest reading at or before the start line.
  - Each choice adds its option's `gain_points`, floored at 0 as the recordings show.
  - The totals go on into the next section (Continue, Where to next, Skip).
  - *Back to the last choice* restores the totals from before that choice.

  Checked: on 1041 from line 4, taking the right option each time gave 0/0/0/5 → 2/3/0/5 → 7/3/0/10 → 7/3/15/10 →
  7/3/20/15, held on the lines in between. Totals set before 1041's end were still there in 1042. Compare and `?dev`
  still show the recorded values line by line.
- **Preloading** (`player.preloadAhead`, 6 in play mode). At each line, the player loads what the next 6 lines on every
  branch need:
  - the background (Pixi's texture cache, plus the bgfx JSON);
  - the Live2D models (`character` entries, the detected card, the speaker; `Stage.model` keeps them);
  - the voice, sound and music clips, as buffering `Audio` elements that `Stage.takeAudio` hands out once.

  Checked on 1002: 6 lines ahead, every background and model was already loaded and the voices were buffered.
- **Taps skip transitions** (`player.tapSkips`, `clock.js` `setSkipping`). A tap between lines (wake null, no choice
  pending) turns the fast-forward on. Sleeps end at the next tick, and `Stage.tween`, the card dissolve, UI clips
  (`animate`) and wipes jump to their end. The next line's text appears complete. The fast-forward ends when that line
  waits for the player (`waitAdvance`) or a choice waits, and `stop()` clears it. With instant text, the advancing tap
  turns it on as well, so each click lands on the next line.

  Measured on 1002, tap to the next line's text:
  - instant text: 5–54 ms, one line per tap;
  - normal text, a single tap: about 0.7 s (transitions play in full);
  - normal text, a second tap 60 ms in: 70–85 ms.

  40 quick taps went through 20 lines in order. Movies (anime clips) are not skipped. Compare and `?dev` never turn the
  fast-forward on.
- **Stepping back** (Backspace, or ↶ Back in the toolbar). `main.js` keeps a history of the lines shown since the last
  menu start: section, line, the line itself, and the memory points when it started. A choice made on a line is attached to
  that line's entry. Continue, the next section and *Back to the last choice* keep the history; a start from the menu
  begins a new one.

  Backspace drops the line on screen and replays the one before with the points it had. So stepping back onto a choice
  line offers the choice again with its gain undone. The replay (`opts.resume`) shows no title card, skips the
  transitions into the line, and keeps the music unless that line had another track or none. It works across section
  boundaries and from a section's end card. Presses made while a step is still loading are queued.

  Checked on 1041: right option at line 4 (0/0/0/0 → 0/0/0/5), on to line 6, Backspace twice → 85 → 4. The choice was
  offered again at 0/0/0/0, and the left option then gave 0/0/5/0 (ノリ +5), as expected.
- **Backlog** (`viewer/src/backlog.js`). It is the client's talk log, `Stella.Scenes.ADV2.Log` (View, TalkCell,
  ReuseScroll), drawn from the prefabs `adv_talk_log_ui` and `adv_talk_log_cell` with the game font:
  - The scene dims to black at 0.85. The list fills the frame above a 244-unit band, with rows every 234 units (10 rows
    reused while scrolling) and a 5-unit scrollbar.
  - The 閉じる button sits bottom left, over the in-game LOG button.
  - Narration rows use #CDB6D3. Speaker rows have the name in #D1ABF2 and the text in white, laid out as the cell's layout
    group does. Fully voiced lines (advs_) get the voice button, which plays the clip.
  - The option taken appears as a row in the ColorSelect "branch" colours (name #FF4895, text #FFAACE). It is shown as
    スバル with the reply, or with the option's label when there is no reply. That name is my reading, not taken from the
    client.

  It opens with the in-game LOG button, the toolbar's Log button, L, or the mouse wheel scrolled up. Inside it, the wheel,
  dragging, the arrow keys and PageUp/PageDown scroll. It closes with 閉じる, a right-click, Esc, L or Backspace. It shows
  the current section's lines so far, newest at the bottom. Auto mode pauses while it is open.

  Opening and closing play the window's own animator clips, `adv_talk_log_ui_entry` / `_out`. Each is an eased fade of
  anim_root's alpha over 0.33 s: 0 → 0.06 → 0.22 → 0.43 → 0.65 → 0.84 → 0.97 → 1 at 50 ms steps on entry, the reverse on
  out. `_stay` and `_wait` hold it at 1 and 0. They were extracted from the APK into `viewer/public/ui/anims/` (the four
  clip files unpacked to a new empty folder first):

  ```bash
  .venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_ui_anims.py <folder with the 4 files from assets/bin/Data> viewer/public/ui/anims adv_talk_log_ui_entry adv_talk_log_ui_out adv_talk_log_ui_stay adv_talk_log_ui_wait
  ```

  The files are `581d20b5…` (stay), `7e3c0a33…` (entry), `b18b592d…` (wait) and `cadf8ea8…` (out), from
  `viewer/extract/apk_index.json`. The clips run on real time, since the log is a menu.

  Not from the client: closing by right-click (the client's own close is 閉じる). A right-click never counts as a tap on
  the game screen. A tap on the backlog does not reach the game screen either; before that fix, the close tap went on to
  the LOG button underneath and reopened it.

  Checked: 1041's log showed narration, Reinhard's lines and the reply of the option taken in the branch colours. 1002
  line 31 (Ram, `advs_ram_001ram_020101`) got the voice button, and a click played the clip. The LOG button opens the
  log and 閉じる closes it.
- `player.stop()` now releases a pending choice and hides the slider and the 分岐発生 banner. Before this, restarting
  during a choice left the slider on screen and the next tap was swallowed.

## Section ends

Every FINISH in chapters 0–1 (80) falls into one of four cases:

| Case | Count | What happens |
| --- | --- | --- |
| One next section | 41 | *Section clear*, then Continue (auto mode continues after 4 s) |
| Several, none follows | 3 | *Where to next?* with the choices in story order: 1003 → 第9話 / クルシュ IF, 1029 → 第8話 / フェルト IF, 1041 → 第11話 / オットー IF |
| Route end | 9 | IF route ends and the last rebuilt sections of the 本編 Ver. routes: back to the menu |
| Gap in the rebuild | 27 | *The rebuilt script breaks off here*, with *Back to the last choice* |

How the next section is chosen: from master `next_section_id` (`index.json` `next`). The prologue leads to 第1話.
When there are several candidates, the one taken is the 本編 section whose first scene number is the ending scene
plus 1. Scene numbers run on along the main route and its Ver. sections: 1002 leaves at scene 23 for ヴィルヘルムVer.
(24–27), at 38 for ミミVer. (39–42), and at 50 for ユリウスVer. (51–53). IF routes number their scenes from scratch,
so they are never matched this way. Matching them anyway sent 1003's gap at line 53 (scene 2) into クルシュ IF (scene 3).

**Gaps.** A FINISH before the section's last scene that no next section continues is not the story's end. It is a point
where no recording carried that path any further, mostly where a 全選択肢 replay reloaded a choice. In every one of the
27 cases, the next line in the file has other predecessors: it belongs to another path. So the viewer has no safe place
to resume. It offers the last choice again (to take the other option), a skip to the next section, a restart, or the
menu. Closing these gaps is pipeline work (`build_sections.py` / `minor_choices.py`), not viewer work.

## Verified (browser preview, 2026-11-18)

- The menu lists 35 sections: 1, then 1001 1014 1019 1010 1009 1002 1021 1027 1025 1028 1026 1029 1024 1003 1005 1004
  1015 1006 1041 1047 1045 1048 1046 1016 1007 1042 1011 1017 1043 1012 1018 1049 1013 1020.
- 1003 from the start, typed lines advanced by clicks and Space: the choice at line 3 waited, and the right option went
  3 → 109 (the left goes to 4).
- In auto mode, choices still wait. Taking the left option every time reached the gap at line 53. *Back to the last
  choice* restarted at line 34, and the right option went to 54. A second gap followed at 70 (choice at 68), and the
  right option there led on to the real end at 103. *Where to next?* offered 第9話 and 第9話 IFルート：クルシュ, and
  第9話 started 1004 at line 1.
- 1002 from the start: the unlabelled three-way fork at line 1 played straight on to line 2.
- No console errors. `node viewer/tools/run.mjs compare 1028@15` still runs (44 lines, scene 42/44; the report was
  deleted afterwards). `1028@3`, the example in CLAUDE.md, compares nothing, because 1028's scenes are 14–17.

## Not done

- Choices are made by tapping a side. Dragging the handle, as in the game, is not implemented.
- There is no save. The URL hash keeps the section and line you started from, not the current line.
- Memory points come from the recording when you start from the menu: the latest reading at or before the start line.
  The totals are not saved between visits.
