# Launcher and game shell (2026-11-18)

`run.bat` (renamed from `play.bat`) now opens the game itself: a home screen, story select, options, a home-character
screen, save / load and an in-game menu. Only the game frame is on the page, centred on black, with no sidebar, toolbar
or comparison pane. The developer view (`?dev`, and every unattended run) is unchanged.

## Files

| File | What |
| --- | --- |
| `viewer/src/shell/shell.js` | The screens, dialogs, save slots, autosave, settings, keys |
| `viewer/src/shell/ui.js` | Widgets in the client's GUI frame: sliced images, TMP text, buttons, clips, scroll list, settings store |
| `viewer/src/shell/characters.js` | The game's characters and looks (182: 129 written by hand, 53 from the cards, 3 pairs): Live2D IDs, quotes, greetings, tap lines & motions |
| `viewer/tools/extract_shell.py` | Extracts the client's menu prefabs, sprites, UI clips, text table, `bg_common_01`, and writes the music list |
| `viewer/src/main.js` | Play mode starts the shell; section-end cards become shell dialogs (`notice`); Esc opens the in-game menu |
| `viewer/src/player.js` | The in-game MENU button (`btn_common_sub_04`) calls `openMenu`; `blockInput` keeps taps on the shell away from the story |

## Screens, and the client screen each copies

All layout is in the client's 1080 x 1920 GUI frame (SetCanvasBounds), scaled 0.75 into the 1080 x 1440 stage, with
the prefabs' RectTransforms converted to a top-left origin.

- **Home** (`home_ui`, Stella.Scenes.Home2):
  - the background chosen on the home-character screen (背景選択), by default `adv_bg169a_memory`, the flat version of
    `home_bg000`'s atlas;
  - the home character at `live2d_root`, using the actual Live2D model from the story viewer, reacting to taps with character-specific motions and lip-synced speech in the balloon (`base_balloon_01`), with head and eyeball pointer tracking;
  - the diamond main buttons at `root_main_btn`: ストーリー, ロード, ホームキャラ (`btn_home_main_01` / `_02`, titles in
    Matisse 44 #f0eeff, deco 22 #cec8ff);
  - the round MENU button at `root_menu_btn`: 設定;
  - a ギャラリー sub button (`ic_memory_card`) under it, opening the picture viewer (full screen is in the settings);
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

  Replaced on 2026-11-19 by the chapter chart (`docs/notes/viewer-locks-chart.md`); restyled on 2026-12-02 with the
  client's pictures, and the scene list replaced by a full-screen flowchart (`docs/notes/story-select-redesign.md`). A card opens the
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
| ↑ ↓ | Move the chapter focus. Picture viewer: switch 覚醒 / 通常 |
| ← → | Picture viewer: the previous / next picture |
| Ctrl | Story: a press goes straight to the next line (typing, transitions and a playing clip end); held for 0.3 s it skips line after line, 70 ms each, until a choice |
| F, F11, Alt+Enter | Full screen (also 全画面表示 in the settings) |
| Right click | Shell: back (an open dropdown, else the top dialog or the picture, else the screen before). Story: closes the log only |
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

The gallery and the home backgrounds come from a second script (1,470 pictures, 151 MB; a re-run extracts only what is
missing; 0 failures on the first full run):

```bash
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_gallery.py --workers 4     # --limit 3 for a test run
```

1. The flat home pictures `home_bg001a_memory`, `home_bg002a_memory_door`, `home_bg003a_memory_outerrim` into
   `viewer/public/bg`, and `data/home_bgs.json`: those, `home_bg000` (`adv_bg169a_memory`) and every
   `home_bg_adv_bg*` / `home_bg_bg*` prefab whose story background is in `viewer/public/bg` (15 in all; `onsen`,
   `castle_queen`, `baseball` and `demoncastle` have no flat picture in the bundles).
2. Character cards: `cardlarge_<id>a/b` as JPEG 1440 high in `gallery/card/`, `cardface_<id>a/b` as 200 x 200 thumbnails
   in `gallery/thumb/`. 192 of the 194 `cardlarge` ids are `BattleCard` ids in the cached master data
   (`type=Card`), which gives the name, rarity and `card_character_id` (`BattleCardCharacter`: the character's name).
   `cardlarge_<id>c` (21) is an overlay layer, 14 % opaque, not a picture of its own, and is left out.
3. 記憶結晶 (`memorycardlarge_<id>`, 360) as JPEG 1440 wide in `gallery/memory/`, thumbnails from `memorycardface`.
4. `data/gallery.json`: 49 characters with 192 cards, then the 360 記憶結晶.

## Second pass (2026-11-18): fixes and additions

- **The home character after the home-character screen.** Both screens show the same cached model (`Stage.model`). `show()`
  builds the next screen first, which takes the model over, and then detached the old screen's model, which took it off
  the new home screen; it came back only on a reload. `detachModel` now detaches a model only while it is still inside the
  screen being left.
- **The preview's mask.** A Graphics mask (scissor / stencil) does not clip a Live2D model, which draws with its own GL
  state, so the preview character showed through the whole list. A sprite mask (a filter pass) clips it.
- **Scrollbars** (`ScrollList`) work as on a PC: the handle can be dragged, and pressing the track above or below it moves
  a page. The grip is 44 units wide; the handle lights while held.
- **背景選択** (`gallery_bg_select_title`) on the home-character screen: the home backgrounds three to a row, the current
  one marked 設定中; the preview shows the chosen background behind the character, and home uses it
  (`settings.homeBg`, an id from `home_bgs.json`).
- **Gallery** (`gallery_title_label`), the home screen's sub button in place of 全画面: the characters in a list on the left
  with their card counts, then 記憶結晶 (`gallery_tab_support`); the cards four to a row with their rarity; a tap opens the
  picture over the screen, with ◀ ▶ through the group and 覚醒 / 通常 for a card's two pictures. Thumbnail textures are freed
  with their rows, a picture's with the viewer. The layout is not the client's gallery screen.
- **Full screen** moved into the settings (プレイ: 全画面表示, following the browser's own state, Esc and F11 included). F still
  toggles it.
- **Ctrl in the story** (`Player.skipNow`, `setHoldSkip`): see the keys above. A clip is stopped (`Stage.stopMovie`), so
  `showMovie` moves on. Choices always wait.
- **Live2D freezing after quick taps.** `Animator.play(name)` returned before giving a card its idle state when the motion
  did not exist. The player asks for `AC_<id>__default` (detection's name for the idle state, which has no file) on every
  card that comes on screen, right after `setCharacter` started the card's `idle()`. When that idle load was still running
  (taps fast-forward the swap to the next tick; a model's first load takes longer), `play` superseded it and set nothing,
  and the card stood frozen in its default pose until another motion came. `play` now sets the idle state first and
  returns only after. Checked: `idle()` followed at once by `play('AC_<id>__default')` on four freshly loaded models left
  all four in their idle loop; 25 s of random taps on 1003 (53 lines, 35 card changes) left no card without a state.
- **Ticker callbacks that throw** (`main.js`): Pixi's `Ticker.update` walks its callbacks with no catch, so one that throws
  every frame stopped every callback after it (Live2D updates included) and, from the animation frame, the ticker itself.
  Such a callback is now logged and removed. The first one caught was the home balloon's tween on a home screen already
  left; the shell's `tween` and `clip` now end by themselves when their target is destroyed.
- **Start-up.** From run.bat to the home screen:
  - the dev server (`vite.config.js`): the file watcher over `viewer/public` (30,575 files) held the first module for
    about 17 s on a cold start. `public/` is no longer watched; Vite serves the files it lists at start-up, and a
    middleware serves files written since (with ranges). The dependency scan takes only `index.html` as an entry (it
    also crawled the builds in `dist*/`), the two libraries are named, and the home screen's modules are warmed up.
    Cold start, first module: 17 s → a few ms.
  - the fonts (`unityui.js loadUI`): `PIXI.Loader` took about 5 s for the three BMFonts (an XHR document parse of each
    1.1 MB `.fnt` before it requested the page, then the page). Fetched, parsed and installed directly, they are ready
    at about 1.1 s.
  - play mode shows the home screen once the fonts, the index and the home character are in. The story's GUI
    (`player.init`), the log, the clip list and the comparison code (developer view only, now a dynamic import) load
    behind it; `startStory` waits for them. Home on a warm page: 6.2 s → 2.6 s.
  - the MessageChannel pump runs only in the developer view (it never stops and keeps a core busy). Play mode has a
    33 ms timer that renders only when animation frames stop (a covered window, an embedded pane).
  - leaving the story for home turns ×5 off, which also scaled the home character's animation and the menus' inertia.

Checked in the browser preview: each item above. `node viewer/tools/run.mjs compare 1010:83-90` still runs (8 lines;
its two 404s are the idle motions that have no file, as in earlier logs). `?dev` loads (796 sections). Not checked:
full screen from the settings check (needs a real click), a phone-sized window.

## Third pass (2026-11-18)

- **Home BGM** in the settings is a dropdown (`Shell.dropdown`): the field shows the track, a press opens the 65 tracks
  over the dialog with the current one marked; wheel, drag and scrollbar scroll it, a row picks (and plays at home), a
  press outside or a right click closes it. The list is added beside the field, not inside it: the field's hit area
  stopped Pixi from hit-testing anything outside it.
- **The first dialog's stall** (one frame of about 150 ms when the settings first opened; later opens took 1 ms) was not
  the fetch or upload of its sprites, nor the fonts' pages: warming those alone left it at 146 ms. Drawing the dialog's
  parts and the three fonts once off screen (`Shell.warm`, after the home screen is up) removed it: longest frame 19 ms.
- **Home buttons** use the prefab's numbers: 設定 as `menu_btn` (btn_common_sub_02 200, icon 90 at 31.9 up, Matisse 40
  #eff4f6 44 down, shadow 0.39 10 below) with the gear `ic_setting_01`; ギャラリー in `root_sub_btn`'s first slot
  (btn_common_sub_01, icon tinted #8e889a, title #4a4953, shadow 0.31), 150 rather than 130 so the title fits inside the
  base, with a drawn picture icon (the client has none for a gallery).
- **The picture viewer fills the window** (a page overlay, `#picview` in style.css, registered as a shell dialog): the
  picture as large as the window allows, a click hides or shows the title, arrows, count and buttons, a right click or Esc
  closes, ← → and the wheel step, ↑ ↓ switch 覚醒 / 通常, Space toggles the UI.
- **Right click is back** in the shell: the open dropdown, else the top dialog, else sections → story → home and every
  other screen → home. In the story it still only closes the log; the browser's menu no longer opens over the game.
- **F11 and Alt+Enter** toggle the page's full screen.
- **In-game menu**: セクション選択へ (saves the resume point like 保存してホームへ, then opens the section select of the
  chapter being played).
- **The home character's voice.** Read from the client: `Stella.Scenes.Home2.Voice` plays an action for a trigger (Touch,
  IdleTime after 30 s, OnHome), each action (`HttpRequest.Home.CharaAction`) a motion, a voice cue and its line (`msg`)
  from the Home server response. That response was never cached, and no master table holds the lines. Local: each card's
  bank `vo_sim_<BattleCard.sound_name>` with its home cues by name (`home_nrm01`-`03`, `home_ignore_nrm`,
  `home_morning/noon/night_nrm`, plus seasonal and affection ones). `viewer/tools/extract_home_voices.py` maps the 126
  home models to the cards using them (124 have a bank, directly or through another look of the character), decodes those
  cues (952 clips, 58 MB, `voice/home/`), and writes `data/home_voices.json`. The home now plays, with the model mouthing
  it by level: a touch → a `home_nrm` cue (not the one just played) with a gesture; arriving home → the cue for the time of
  day (5-11 morning, 11-18 noon, else night; after the first press, for audio); 30 s untouched → `home_ignore_nrm`.
  The balloon shows a clip's line only when the data has one. None has yet: the only local source is a transcript of the
  clip (`extract_home_voices.py` without `--no-asr` runs `asr_voices.py`, Whisper on the GPU; a candidate, not the client's
  text). The invented tap and greeting lines in `characters.js` are no longer shown with a voice; only the two looks without
  a bank show their quote.
- **The tap area** is the client's two colliders (`home_ui` fix_root): `tap_collider`, 680 x 570 around the upper body,
  and `tap_collider_2`, the full width below y 757; the buttons over them take their own taps. (What the client does with
  collider 2 beyond the character tap was not read from its code.)

Checked in the preview: each item above (dropdown pick saved and playing; right click through dropdown, settings,
sections, story, gallery and the picture; F11 / Alt+Enter handled; セクション選択へ from 1003 to chapter 1's sections with
the autosave; a tap played `emilia005__home_nrm03` with the mouth moving; first settings frame 19 ms). Not checked: real
full screen from F11 (needs a real key press), the idle and greeting cues by ear.

## Fourth pass (2026-11-19)

- **The last chapter and section are remembered** (`progress.last` in `rezelos.progress`; `Shell.remember`): set when a
  chapter or section is opened and when a story starts (セクション選択へ and resumes included). The chapter select opens
  on that chapter; the section select scrolls it into view and marks it with a violet glow and a 前回 tag.
- **First visits to the chapter and section selects no longer stall.** Each chapter cell and section card fetched a whole
  scenario file (up to 1.4 MB, 34 for chapter 1) to read its first background, then decoded the 2048 x 2048 PNG for a
  360-wide thumbnail. `viewer/tools/extract_thumbs.py` writes `data/section_bgs.json` (796 sections) and 512-px JPEGs
  in `bg_thumb/` (62 backgrounds, 3.2 MB; the home backgrounds too); the shell reads them (`bgOf`, `thumbUrl`) and falls
  back to the old path for a section not in the file. Building either screen now takes about 9 ms.
- **Every home cue is used.** A card's bank holds 28 `home_*` cues (`vo_sim_*.acb`), not the 7 used before:
  `nrm01-03`, `likeup01-03` (after the bond rose), `growup01-02` (awakened), `ignore_nrm`, `ignore_growup01-02`,
  `morning/noon/night_nrm` and `_likeup`, `present`, and the dated `newyear, setsubun, valentine, whiteday, aprilfool,
  tanabata, halloween, christmas, newyeareve, birthday` (every bank has newyear, valentine, christmas, birthday; about half
  the others). The client's server chose among them by bond, awakening and date; everything is unlocked here, so a touch
  draws from nrm + likeup + growup, the idle line from ignore_nrm + ignore_growup, and arriving home greets with the day's
  cue on its day (1/1-3, 2/3, 2/14, 3/14, 4/1, 7/7, 10/31, 12/24-25, 12/31), on the player's birthday with
  `home_birthday` (a new 誕生日 setting, month and day: the client's profile birthday, `USER_BIRTHDAY_INVALID` in the
  dump), else with the hour's cue. 3,391 clips (215 MB). `home_present` (a present waiting) has nothing to trigger it here
  and is not played.
- **Balloon text**: `extract_home_voices.py` transcribes the clips with Whisper (`asr_voices.py`, large-v3; 3,391 clips,
  2,048 distinct lines, about 2 h 15 min with a game on the same GPU) and applies `viewer/tools/home_voice_fixes.json`:
  317 rules (`[character, regex, replacement]`, `*` for all, applied in order twice) written after reading every line by
  character. They correct misheard names and terms (卿 heard as K / ケイ, 凡愚 as ボング, ベティー, にーちゃ, 禁書庫,
  ヴィルヘルム, テュフォン, ダフネ, ヘータロー, ロム爺, 王都, 王選, 亜人, 地竜, 剣聖, 白鯨, 微精霊, 大瀑布, 菓子 heard as 歌詞) and
  obvious word errors. `clips` (`{clip: text}`) can replace a single line outright; none does yet. `punctuate()` then
  converts ? and ! to full-width, turns Whisper's spaces into 、 (a line spaced word by word is joined), and adds a closing
  。 to the ~800 lines without one. The 17 all-zero placeholder cues (16 `home_birthday`, one `home_tanabata`, 0.5 s
  each, which Whisper transcribed as ご視聴ありがとうございました) are left out. Still a transcript, not the client's text: a word
  that was unclear and not obviously wrong was left as heard (some terms, such as ホロウ and 初巻, were not resolved).
- **Home-character screen**: the preview window is the top half of the frame (800 high; the model at 0.8); a tap on a row
  or 設定する shows the look and it says one of its touch lines as it comes on, mouth moving. Each row's icon is the look's
  card face (`data/model_faces.json`: the lowest-numbered card drawn with that Live2D model, else a sibling look's; 124 of
  126, the other two keep the monogram).
- **Gallery**: the character list shows each group's first card face; the picture viewer's arrows, count, title and
  buttons stay inside the game's window (the canvas) while the picture fills the window.
- **The Live2D freeze on rapid taps.** Two causes. (1) A model could be left with no state: `idle()` clears the state
  and waits for its motion, and a request that failed while the server was busy (many models loading at once) left it
  empty, the model frozen in its default pose. `Animator.applyLayers` now sends a model with no state and nothing loading
  back to its idle loop (once a second at most; not in detection renders). (2) The gallery's grid freed its rows'
  textures, and the home-character list showed the same card faces: those sprites threw in every render, and the ticker
  guard (main.js) dropped the throwing callback, which here was the application's render, so nothing was drawn again. The
  guard now keeps the application's render (and logs every 5 s), a sprite with a destroyed texture is skipped, and the list
  icons have their own textures. A model still loading when the home-character screen is left is no longer put back into
  it (it could take the next screen's model away).
- **The arrival greeting** waits for the first press (the page has no sound before it); it is now dropped if home was left
  meanwhile (it played over the next screen's voice).

Checked in the preview: the section select of chapter 1 scrolled to 第10話 ミミVer. and marked it; screen build 9 ms;
a row tap on the home-character screen played `emilia005__home_likeup02` on the hood look with its mouth moving; 250
random taps on rows and 設定する left the preview model animating; a model's state cleared by hand came back within a
second; the birthday set to today greeted with `home_birthday`; story → gallery → chara → gallery → chara → home with no
console errors; the picture viewer's controls inside the canvas; after the transcripts, a home tap showed its line in the
balloon with no console errors, every rule applied at least once, no line left with a space or without a closing mark,
and the rules that apply to all characters audited by the characters they touched. Not checked: the transcripts against
the audio line by line, the dated greetings by ear, timings in a focused window (the preview pane was throttled to a few
frames a second).

Follow-ups the same day:
- **The balloon does not move in the client either.** `Stella.Scenes.Home2.Serif.View.Show(msg, is_right)` (decompiled)
  turns the balloon on, sets its text and starts its entry clip. Neither it nor `Control` positions the balloon, so it
  stays where `home_ui` puts it (`root_balloon` in fix_root). The one variable part is the large balloon's tail
  (`home_balloon_l`: `parts_l` / `parts_r`, mArrowLeft / mArrowRight), shown on the left or right by `is_right`. That flag
  comes from the two-character homes (`Voice.IsPairChara`, `PairVoiceControl`: two models at `live2d_root_left` /
  `_right` taking turns), which the viewer does not have. Which of the two balloons a single character used was not settled.
- **Two-character homes are pair cards, not a setting.** Three cards draw two models: 【アイドル姉妹】ラム&レム (22902001,
  `AC_ram_idol01<BR>AC_rem_idol01`, bank `ramrem001`), 【花火見物の妙案】スバル&ベアトリス (24902001, `subarubeatrice001`) and
  【二人揃ってお雛様】エミリア＆レム (25102001, `emiliarem001`): their `live2d_filename` holds both models separated by `<BR>`.
  `Home2.Voice.Setup` splits that name (`CharaAction.Separate`): two names make a pair (`IsPairChara`), the models
  standing at `live2d_root_left` / `_right`. A home line's voice is several cues split on `/`, and `PairVoiceControl`
  plays them in turn (0.5 s apart), each with its own message and the speaker's motion (`MotionInfo.mPosition`), the
  balloon's tail on the speaker's side. The banks hold each home cue in parts (`home_nrm01_1`, `_2`; 42 home cues, 63
  for ラム&レム). Built the same day:
  - **List**: the three are at the end of the home-character list (characters.js `pair: [left, right]`, `card` for the
    row's picture, the card's own thumbnail).
  - **Clips**: `extract_home_voices.py` finds the pair cards in the master data and decodes their parts (126 clips; in
    ramrem001 a stream carries two names, `home_nrm01; home_nrm01_1`, so every name a stream has is tried). Transcribed
    and fixed as the others (21 more rules). Four single-card cues the old name match had missed came out too, all of
    them silent placeholders (21 left out now).
  - **Speakers**: the server's per-part positions were not kept. `viewer/tools/pair_speakers.py` tells the two voices
    apart: MFCC statistics and a two-class linear discriminant fitted on each character's single-card home clips. Held
    out one bank at a time it scores 0.985 (ラム / レム), 1.0 (スバル / ベアトリス) and 0.975 (エミリア / レム). Read against
    the transcripts, every one of the 63 lines is said in turn, so each two-part line takes the order its two scores
    favour together. Scored part by part, 5 of エミリア＆レム's lines had come out as Rem twice, each because of a part said
    by Emilia that scored near zero. Output: `archive/voice/vo_sim_home/pair_speakers.json`; `home_voice_fixes.json`
    `speakers` overrides it. In home_voices.json a pair line is `{parts: [{v, t, who}]}`.
  - **Screens**: home, story select and the home-character preview stand the two at ±200 (the story select ±130, or the
    left one is cut by the frame). A line's parts play in turn (`Shell.homeLine`): each part's speaker gestures and mouths
    it, its text in the same balloon, 0.5 s between parts. Both models' eyes follow the pointer.
  - **Balloon (corrected the same day)**: `root_balloon`'s View points at both balloons (mActive = the small
    home_balloon_cell, mActiveLarge = root_balloon_l, arrows parts_l / parts_r). The large one belongs to the zoomed home
    (`home_ui_balloon` entry: the menus, mission and small balloon fade out, root_balloon_l fades in, 386 above the
    bottom, its tail pointing up to the speaker); the out clip fades it to nothing again. On the normal home the small
    balloon is the one seen, single or pair, with no left/right form. The first pair build mirrored it, which swung the
    plate off to the left (imgAt places by the top-left corner) and left the text on the sky. It is now the client's
    cell: base_balloon_01 sliced to 457 x 181, centred at (FW/2 - 286.7, 315.3); txt_talk 367 x 99, Matisse 36, line
    spacing 13. The client cut longer text off (overflow ellipsis, a cell laid out for 20 characters); the transcripts
    run 20-60, so the text shrinks to the prefab's 20 minimum first.
  - **The zoomed home (built the same day)**: `Home2.View.ZoomLive2D(zoom_in)` (decompiled) only fires the home
    animator's `balloon_entry` / `balloon_out`. The controller's callback takes the common header and footer away, or
    makes them again. The models are not scaled (the clips set `live2d_root*` to the value they have). The viewer:
    - a 「UI非表示」 button (adv_menu_hide_ui) under the gallery, in its style; the client's button (mZoomInButton) is
      a reference the prefab dump left empty, so where it stood was not found;
    - zooming fades out the settings, gallery, zoom, main buttons and mission banner (1/3 s, as the clips);
    - while zoomed, lines go to the large balloon: home_big_balloon sliced to 1050 x 237 (twice, as img_base and its
      inner copy), centred 386 above the bottom, the blur behind it, txt_tell Matisse 40 (auto 18-40) in 880,
      left-aligned. Its tail (parts_l 241 in from the left, or parts_r mirrored) sits above the top edge, on the
      speaker's side (a single card: left, Show's is_right false);
    - a tap on the characters still talks (tap_collider_2 is on in the clip). A tap elsewhere, right click or Esc
      zooms back out; how the client left zoom was not read.
  - **The balloon is held until the voice ends** (Serif.Control: the voice's end calls Out), then fades 0.8 s later.
    The next part of a pair line, 0.5 s on, keeps it up. Before this it faded after a fixed 2.6 s, often while the
    voice was still going. A line without a voice (the two looks with no bank) still fades after 2.6 s.
  - **Checked in the preview**: the zoom button hid the menus; a tap on エミリア showed her line in the large balloon,
    tail on the left; Esc brought the menus back and stayed on home. With ラム&レム zoomed, a line's two parts showed
    the tail on the right for レム, then on the left for ラム; the balloon stayed up between the parts and faded 1.2 s
    after the end. No console errors.
  - **Motions**: スバル (subaru_butler02) and ベアトリス (beatrice02) have no motions in the bundles. They are driven by
    subaru_butler01 / beatrice01 (`MOTION_DONOR` in live2d_motion.js), which have the same rigs (all 107 / 96 parameter
    ids shared).
  - **Checked in the preview**: the pair on home, story select and the preview. A tap played a line's two parts in turn
    with the tail on each speaker's side and the speaker's mouth moving. Subaru and Beatrice animate on the borrowed
    motions. No console errors.
  - **Not checked**: every pair line by ear.
- **Live2D freezes.** The ticker guard (main.js) removed any callback the first time it threw, so a model whose update
  failed once (a starved GPU, a motion that did not load) lost its update for good and froze. A callback is now skipped
  for the frame it throws on and removed only after 60 throws in a row. Checked: a callback that threw once kept running
  (181 calls in 6 s); one that threw every frame was removed after 60. A lost WebGL context is now logged
  (`WebGL context lost` / `restored`): the Live2D models cannot upload their textures again after one, so a freeze that
  comes with that message is a GPU reset.
- **Choice drag**: an option is selected from 140 GUI units on (play-mode.md, Choices). Checked by dragging in 1001:
  the reply opened at 150 and not at 130, on either side; dragging up still cancelled; releasing at 180 picked.
- **Right click on home** hides or shows the menus (the zoomed home), the same toggle as the UI非表示 button.
  `Shell.back({ toggle })`: Esc on home only brings the menus back. On every other screen a right click still goes back.
  Checked: three right clicks gave zoomed / not / zoomed; Esc gave not zoomed, then stayed on home; a right click on the
  story select went home.
- **Voice noise** (the user heard a low-quality noise in some lines, e.g. エミリア's home_nrm03 and エミリア＆レム's nrm02_1):
  - **Not a decryption fault.** The banks are HCA cipher type 56. A wrong key scrambles every byte of a frame, so a clip
    would come out as noise, not as speech that Whisper transcribes word for word.
  - **The decode is not unusual.** The two clips' spectrograms and noise floors look like those of clean clips from
    other banks (rem001, emilia001), and playback adds no gain (media element → analyser → output).
  - **Our transcode was the added damage.** Opus at 64k re-coded the noise-like high band of breathy and sibilant speech:
    against the HCA decode, the voiced frames' 6-20 kHz magnitude error was -12 dB. At 128k, above the banks' own
    96 kbps, it is -19 to -20 dB.
  - **Re-encoded at 128k**: the home voices (`extract_home_voices.py` BITRATE, re-encoded when `voice/home/.bitrate`
    differs; 3,521 clips, 414 MB) and the story voices (`convert_media.py` VOICE_BITRATE, `voice/.bitrate`; 13,985
    clips). home_voices.json is unchanged.
  - **Duplicates in the story voices**: 300 clip names appear in more than one section. Each set is byte-identical, and
    the now-parallel encode takes one per name. A sample of 200 OGGs decodes without errors.
  - **Not judged by ear.** If the noise is still there, it is in the original recordings.
- **Gallery voices**: a card's picture has a ボイス button (and V) that opens the card's voices beside the picture.
  - **The client's list.** The card screen listed each card's voices from the master data,
    `BattleCardVoice.voice_list` (cached in type=Card). There are 17 per card in a fixed order, each with its cue, its
    name and the 親愛度 level that unlocked it: LVアップ, 進化 (train_rarityup), ボード開放, ホーム1-3, 待機,
    バトル開始, 戦闘不能, 勝利, 敗北, スペシャル技1-2, 一定LV到達, スキルレベル強化, 限界突破 (train_mergecards),
    最大LVアップ. The client's sound enum (`Stella.Sound.VO_SIM_*`, 37 cues) confirms the bank layout.
  - **Battle voices.** These use the text table's labels (`card_grow_battle_voice_label_<cue>`): バトル開始, 攻撃1-2,
    支援1-5, 被ダメージ, スペシャル技1-4, 勝利, 敗北 and so on.
  - **Where the cues are.** A card's two banks (`BattleCard.sound_name`): vo_sim_* (home, train, gacha) and vo_btl_*
    (battle, several cues in two takes).
  - **Additions.** 獲得時予告 / 獲得時 (gacha_introduce / gacha_greeting) are in every bank, but the client lists them
    for only one card (18402001). They are added to every card that has them; 15 cards' banks do not.
  - **Pair cards.** スバル&ベアトリス and エミリア＆レム have their home lines in two parts, one per speaker. Those are
    played in turn, 0.5 s apart.
  - **Unlocks.** Everything is unlocked.
  - **No line text.** The clips were not transcribed.
  - **Extraction.** `viewer/tools/extract_card_voices.py` covers all 192 gallery cards and 376 banks: 7,618 clips at
    Opus 128k, 305 MB, in `voice/card/`, plus `data/card_voices.json`. Every cue on the client's lists was found.
  - **Checked in the preview.** On 【夕闇の幻想】エミリア the panel listed the 19 list entries and the 18 battle cues
    (37 buttons). 進化 played train_rarityup, its button lit while playing and cleared at the end. On
    スバル&ベアトリス, ホーム1 played _1, then _2 after it ended. 攻撃1 alternated its two takes. Closing the picture
    stopped the voice. No console errors.
  - **Not checked.** Every clip by ear.
- **Every card's look on home**:
  - **Question.** Do models shared by several cards play only one card's home lines? No. `banks_by_model` gives a model
    every card that uses it: emilia01 draws on emilia001, 002, 003 and 004; rem01 on rem001, 002 and 003.
  - **The real gap.** 53 gallery cards use a look that was never added to the hand-written list in `characters.js`, so
    their home lines (about 1,170 clips) played nowhere.
  - **The fix.** Those looks are now in the list, each beside its family. The generated entries carry `card` (the card
    id), `name` (from the family's first entry), `outfit` (the card's 【title】), `initial`, `color`, and `tapMotions` (the
    default motions the model has).
  - **New families.** Nine looks are of characters the list had no entry for: プラム, アルコル, ライラ ×3, メィリィ ×2,
    レグルス and ティセラ. They are grouped before the pairs.
  - **Readiness.** Every new look has its model, motions and client placement. `extract_thumbs.py` made a list face
    for each: 177 of 182, the 5 without being the pairs and the two looks with no card.
  - **Voices.** `extract_home_voices.py` decoded the new banks: 180 models, 5,288 clips.
  - **Checked in the preview.** エミリア（温泉名物の卓球）, emilia_spa01, stood at the client's placement, and a tap
    played emilia018's lines. No console errors.
  - **Transcripts.** Whisper ran after the long batch's OCR step ended (18:35-18:51), and 1,173 clips got text.
    Unfamiliar katakana words were read in context and 31 rules were added to `home_voice_fixes.json`. Examples:
    アルコール → アルコル (ティセラ's lines), フカシーマ → ふかし芋, ケンキタルコ → 犬鬼タルコ, アジーン戦争 → 亜人戦争,
    ヴィルヘルモ → ヴィルヘルム, メイリー → メィリィ, ギザ銃 → ギザ十, ピーマル → ピーマン, 湯治, 辺境伯, 干支.
  - **Matching rules.** Rules run on Whisper's raw text, before `punctuate()`, so a rule that ends at a mark matches the
    ASCII one (`(?=[!！])`).
  - **Punctuation fix.** `punctuate()` no longer adds 。 after a line ending in an ASCII full stop ('Thank you.').
  - **Result.** All 369 rules apply, and no clip is left without text.
- **Gallery wheel**: the wheel scrolls the list under the pointer, the group list on the left or the cards on the
  right. Before this the cards' grid took every wheel event. Checked: over the group list it scrolled 280 and left the
  grid alone; over the 記憶結晶 grid (360) it scrolled the grid and left the list alone.
- **First tap on home**: the first tap waited on what it plays. Its motions (the act, the state it goes on to, the talk
  face) are each fetched and parsed on first use, and its clip was an element made on the spot. `Shell.warmHomeLines`
  loads them when home is built: the look's tap motions with their exits (`nextState`; for a MOTION_DONOR look, the
  donor's motions), and its touch and idle clips (`stage.preloadAudio`, a pair's parts too). Checked: 11 clips and 7
  motions were loaded while home idled, and a first tap's voice started 16 ms after the tap.
- **Voice quality in play** (the user still heard low quality in the game, with the cache cleared):
  - **Recording test.** The game's own path was recorded through a ScriptProcessor tap: `takeAudio`, then
    MediaElementSource, analyser and output. It matched the file decoded directly within 0.4 dB in each band from
    0-1k to 16-20 kHz, with the same peak (0.910).
  - **Rest of the path.** The AudioContext runs at 48 kHz, the voice's element volume is 1.0, and one tap starts one
    clip. There is no service worker, and the server sends the 128k file (118,775 bytes, `no-cache`).
  - **With the music.** Over the home music (bgm_sim_home at 0.4, its own peak 1.10) the loudest clip
    (emilia005__home_nrm03, peak 0.91) goes over full scale at about a third of offsets, but only for a few samples
    (worst 1.14). That would be an occasional click, not a constant loss.
  - **The user's test.** The clip's URL opened alone sounded fine, but the game still sounded worse, with the music
    off too.
  - **The difference.** The game routed the voice through Web Audio (MediaElementSource → analyser →
    `ctx.destination`) to read its level for lip sync, so what was heard was Web Audio's output (a low-latency stream
    that the page's own load can disturb). The file opened alone plays as a plain element.
  - **The fix.** `Stage.voiceMeter(a)`: the element plays as any `<audio>` does, and the level is read off a copy of
    its sound (`captureStream()` → MediaStreamSource → analyser, connected to nothing). The context is created with
    `latencyHint: 'playback'`. Used by `Stage.playVoice` (story) and `Shell.homeVoice` (home).
  - **Firefox.** The user confirmed the fix in Chrome; in Firefox the voices still sound worse. Two attempts were
    reverted:
    - a silent twin element metered through Web Audio, the voice itself playing plain: still sounded bad;
    - no AudioContext at all, with the mouth on a talking rhythm: still sounded bad, and broken lip sync was not
      acceptable.
    Firefox (no `captureStream`; `mozCaptureStream` takes the element's sound from its output) keeps the routed path
    with true lip sync. `run.bat` opens the game in Chrome when it is installed (Program Files, Program Files (x86) or
    LocalAppData). An already-running viewer is opened with `start "" chrome.exe URL`. A new one gets `BROWSER=<chrome>`,
    which Vite's `--open` honours. Without Chrome, the default browser is used as before. Checked: the detection found
    `C:\Program Files\Google\Chrome\Application\chrome.exe` and set BROWSER to it, and in the preview the Chrome
    meter read 0.17. Not checked: a full run.bat launch, which would open a window.
  - **Bitrate.** Once the routing was found, 64k was tried again: the user judged it as good as 128k by ear, then chose
    to keep 128k.
  - **Server crash.** A run back to 64k, cancelled part way, made files smaller while the game streamed them. The
    viewer's range handler (`serveFile` in vite.config.js) then got a range past a file's end, `createReadStream` threw
    out of the middleware, and the dev server died. Such a range is now answered 416, and `bytes=-N` (the last N bytes)
    is handled. Checked with curl: past the end gave 416, `-100` gave 206 with 100 bytes, `0-9` gave 10 bytes, and the
    server stayed up. Home and story voices were re-encoded back to 128k; the card voices had not been touched.
  - **Checked.** On a home tap the mouth level followed the voice (peak 0.35, back to 0 at the end), and a story clip
    metered too (0.17). No console errors.
  - **Not checked.** The sound by ear (the user's), and `run.mjs compare` (lip sync in renders).
- **Chapter select lag**:
  - **The cause.** The first open drew 13 chapter thumbnails (512×512) and the focused chapter's background
    (2048×2048) in one frame, a 56 ms stall. The build itself takes 2-3 ms.
  - **Why the earlier warm-up did not help.** Pixi's texture GC (auto, maxIdle 3600 frames) frees a texture's GPU copy
    after about a minute unused. Also, `renderer.plugins.prepare` never queued the dialogs' BaseTextures: its hooks read
    `item.baseTexture`, so a bare BaseTexture never matches. That warm-up only worked through its off-screen draw.
  - **The fix.** `Shell.upload` binds BaseTextures two a frame. `warmStory` (after `warm`, and again on each return
    home) loads the thumbnails, the select and section sprites, and the background of the chapter the select opens on.
    `Shell.pin` keeps the shell's textures out of the GC by touching them before each pass: its sprites, the font pages,
    the thumbnails, and one background.
  - **Checked in the preview, pane in view.** All 52 pinned textures were on the GPU while home idled. The first open's
    worst frame was 18 ms (56 before). After a forced GC pass (+5000 frames), all 34 pinned textures that were up
    survived; the same set unpinned dropped to 0. The section map's worst frame was 23 ms.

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
