# Launcher and game shell (2026-11-18)

`run.bat` (renamed from `play.bat`) now opens the game itself: a home screen, story select, options, a home-character
screen, save / load and an in-game menu. Only the game frame is on the page, centred on black, with no sidebar, toolbar
or comparison pane. The developer view (`?dev`, and every unattended run) is unchanged.

## Files

| File | What |
| --- | --- |
| `viewer/src/shell/shell.js` | The screens, dialogs, save slots, autosave, settings, keys |
| `viewer/src/shell/ui.js` | Widgets in the client's GUI frame: sliced images, TMP text, buttons, clips, scroll list, settings store |
| `viewer/src/shell/characters.js` | The game's characters and looks (126 characters): Live2D IDs, quotes, greetings, tap lines & motions |
| `viewer/tools/extract_shell.py` | Extracts the client's menu prefabs, sprites, UI clips, text table, `bg_common_01`, and writes the music list |
| `viewer/src/main.js` | Play mode starts the shell; section-end cards become shell dialogs (`notice`); Esc opens the in-game menu |
| `viewer/src/player.js` | The in-game MENU button (`btn_common_sub_04`) calls `openMenu`; `blockInput` keeps taps on the shell away from the story |

## Screens, and the client screen each copies

All layout is in the client's 1080 x 1920 GUI frame (SetCanvasBounds), scaled 0.75 into the 1080 x 1440 stage, with
the prefabs' RectTransforms converted to a top-left origin.

- **Home** (`home_ui`, Stella.Scenes.Home2):
  - the background, `adv_bg169a_memory`, the flat version of `home_bg000`'s atlas;
  - the home character at `live2d_root`, using the actual Live2D model from the story viewer, reacting to taps with character-specific motions and lip-synced speech in the balloon (`base_balloon_01`), with head and eyeball pointer tracking;
  - the diamond main buttons at `root_main_btn`: ストーリー, ロード, ホームキャラ (`btn_home_main_01` / `_02`, titles in
    Matisse 44 #f0eeff, deco 22 #cec8ff);
  - the round MENU button at `root_menu_btn`: 設定;
  - a 全画面 sub button;
  - the mission banner at `root_mission`, used here as the resume point (CONTINUE, section, time, line, 再開する).

  Entry follows `home_ui_entry`: a scale from 0.97 and a fade, then the buttons.
- **Story** (`adv_select_ui` / `adv_select_cell`):
  - the title bar `img_base_title_01` (ストーリー);
  - the chapter caption across the screen (`img_adv_quest_caption_base`, title 43 #eef3f5, synopsis 31 #bee3f2, cleared
    count);
  - the chapter diamonds in a column on the right: `img_adv_quest_base_01`, with the chapter's first background masked
    to the diamond, `img_adv_quest_base_03`, and 第N章 from `adv_select_cell_title`;
  - the selected home character on the left, where the client has `live2D_chara`.

  The focused chapter is centred, and drag, the wheel and the arrows move the focus. Chapters with no rebuilt section
  are locked (`img_adv_quest_base_02`, `ic_lock_01`, 未収録), so only the prologue and chapter 1 open for now. The screen
  plays the `adv_select_ui_entry` clip.
- **Sections** (`adv_section_select_ui` / `adv_section_part_ui_01`):
  - the header `img_base_title_02`: chapter title, cleared sections, scene count;
  - section cards (`img_section_base_01`: route 24 #b8afbe, title 32, thumbnail 324 x 136 in `img_section_frame`, scene
    count, Clear label) in two columns, in story order (`byStory`), scrolling.

  The client lays these out as a flowchart (`adv_section_chart_ui`); a list stands in for it. A card opens the
  section's detail as a dialog: あらすじ (index `summary`), はじめから, and a scene list (`sceneStarts`, as in the old
  menu).
- **Home character** (`menu_home_chara_ui` / `menu_home_chara_cell`): `bg_common_01` and the title bar, an interactive
  Live2D preview at the top, then a scroll list of 126 game characters (`menu_home_chara_base`, monogram badge with
  theme colour in `root_ic`, title, quote, 設定する / 設定中 from the text table). All characters are unlocked.
  Tapping a row previews that character in Live2D; 設定する sets it as the active home character, and a toast shows
  `menu_home_character_set_msg` ({0}を設定しました).
- **Options** (`menu_option_drama_dialog_ui`, extended):
  - 文字送り速度: the 3-stop slider (`menu_option_3slide_cell`: ふつう / はやい / 一括表示, `img_slider_01`, `btn_slider_*`);
  - start in auto mode and start in ×5 mode (check cells, `ic_check_on/off`);
  - BGM / SE / ボイス volume in tenths;
  - the home music, ◀ ▶ through every track in `viewer/public/bgm`, `bgm_sim_home` first (marked 標準).

  The dialog is the client's: `img_base_dialog_01`, the glowing `img_dialog_deco_02` frame 20 units outside it, the
  title in Matisse 52 #51505a with `img_dialog_deco_03` under it, and the black behind at 0.6. It enters with a
  0.9 → 1 scale with overshoot and a fade, after `menu_option_drama_dialog_entry`.
- **In-game menu** (`menu_dialog_ui` with the ADV menu's entries): セーブ, ロード, 設定, ログ, 保存してホームへ
  (`adv_menu_resume`), 閉じる. MENU (`btn_common_sub_04`, bottom right) opens it in every section, the prologue
  included, and so does Esc. Auto mode pauses while it is open.
- **Save / load**: 12 slots plus オートセーブ, each with a thumbnail of the stage taken when MENU was pressed, the time,
  the section and the line. Overwriting and loading ask first. Loading uses `opts.resume` (no title card, transitions
  skipped, the line's music) and restores the saved memory points. The autosave follows every line and gets its
  thumbnail on the way home. The home banner resumes from it.
- **Section ends**: the same choices as before (つづきへ, a route to pick, 最後の選択肢に戻る, もう一度プレイ, ホームへ) as a
  game dialog with Japanese labels. A section that reaches its end is marked cleared (chapter Clear / Complete labels,
  section Clear labels, the cleared counts).

## Settings and storage

`localStorage` keys:

- `rezelos.settings`: text speed, auto, ×5, the three volumes, home music, home look;
- `rezelos.saves`: slots and autosave; when storage is full, the oldest thumbnails are dropped first;
- `rezelos.progress`: cleared sections.

Volumes apply to every audio element the stage hands out. The shell wraps `Stage.takeAudio` from outside (stage.js is
not edited) and gives each element a `volume` property that multiplies by the setting. The stage's own levels (BGM 0.5,
SE 0.6) and its fades keep working, and a change applies at once to what is playing.

Browsers keep audio off until the page is used, so the home music starts on the first press or key.

## Keys (play mode)

| Key | Effect |
| --- | --- |
| Esc | Story: open or close the in-game menu. Shell: close the dialog, or go back a screen |
| Enter / Space | The dialog's first button. In the story: advance |
| ↑ ↓ | Move the chapter focus |
| F | Full screen |
| L, Backspace, the wheel | As before in the story (log, step back) |

## The home character

The home character uses the game's actual characters with their actual Live2D models (`viewer/public/live2d/<id>`),
placed using `placement_client.json` (and `placement.json` / `ac_base_<id>.prefab` transforms):

- 126 characters and costume variants available (Emilia, Rem, Ram, Subaru, Beatrice, Felt, Reinhard, Crusch, Ferris,
  Julius, Anastasia, Priscilla, Al, Otto, Roswaal, Pack, Petra, Wilhelm, Theresia, Ricardo, Mimi, Hetaro, Tibby, Shion,
  Elsa, Petelgeuse, Echidna, Garfiel, Frederica, Witches of Sin, and named story NPCs);
- default character is Emilia (`emilia01`);
- Live2D idle loops (`act_normal_w`), mouth movement during speech (`startTalk`), and character gestures (`tapMotions`);
- eyes and head smoothly track the cursor / pointer via `animator.override`;
- tap interaction on Home triggers character reactions and lines in `base_balloon_01` with matching lip sync;
- character selection screen (`menu_home_chara_ui`) allows previewing and setting any character, persisting to
  `localStorage` (`rezelos.settings`);
- the selected character also stands on the left in the Story select screen (`adv_select_ui`).

## Regenerating the assets

```bash
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_shell.py
```

Each step skips what is already there:

1. Extracts `assets/bin/Data` from the APK into `archive/files/apk_data` (a new folder) and joins the `.split*` files.
2. Indexes every named object (`viewer/extract/apk_index_full.json`) and merges the index into `apk_index.json`.
3. Dumps the 28 prefabs and copies them, with their sprites, into `viewer/public/ui`.
4. Extracts 23 UI clips.
5. Writes the text table (`viewer/public/ui/text.json`) and `bg_common_01`.
6. Writes `viewer/public/data/bgm_list.json`.

## Checked (preview on a separate port; the 5180 viewer belonged to another session)

- Home: renders Live2D model (default `emilia01`); reacts to taps with character-specific motions and lip-synced balloon lines; head and eyes track pointer.
- Story: the chapter focus works; the background is the chapter's first background; locked chapters show 未収録; active home character displayed on the left.
- Sections: chapter 1 → section 1 detail → はじめから plays 1001 with MENU shown.
- In-game menu: MENU → セーブ → No.01 saved, with a thumbnail, time, section and line.
- 保存してホームへ returns home, and the CONTINUE banner shows 第1章 第1話. 再開する resumes at the saved line.
- Home-character screen: lists 126 characters with monogram badge and signature quote, interactive Live2D preview at top; setting a character updates home and story.
- `?dev`: unchanged, no console errors.

Not checked:

- A section-end dialog in the shell, reached by playing to a FINISH. The code path is the old one with the HTML card
  swapped for `shell.confirm`.
- Volumes, judged by ear.
- A phone-sized window.
- `run.mjs compare`. Only play-mode paths changed, and the guards are inactive in `?dev` and compare runs, which have no
  shell.
