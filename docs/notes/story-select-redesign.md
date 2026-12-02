# Story select, section select and the scene flowchart, as the client draws them (2026-12-02)

The play shell's three story screens (`run.bat`) now follow the client's later story UI, from three screenshots of
straightbet's play: the chapter diamonds over the memory door, the chapter's section chart over the same picture, and a
full-screen フローチャート per section in place of the old scene-list dialog (シーンから始める).

## Files

| File | What |
| --- | --- |
| `viewer/tools/extract_story_ui.py` | Chapter pictures, scene thumbnails, `data/scene_chart.json` (a re-run extracts only what is missing) |
| `viewer/src/shell/shell.js` | `buildStory`, `buildSections` (restyled), `buildChart` + `sceneCell` (new), `mapControls` (pan / zoom shared by both charts), `sceneEdges`, `completeMark` |
| `viewer/src/shell/progress.js` | `progress.scenes[sid]` (scene numbers seen), cleared by the reset |

```bash
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_story_ui.py
```

## Where the pictures are in the client

| Picture | Asset | Read from |
| --- | --- | --- |
| Story and section select background | `home_bg002a_memory_door` (already in `viewer/public/bg`, extract_gallery.py) | the screenshots |
| Flowchart background | `bg_common_01` (already in `viewer/public/ui`) | the screenshots |
| Chapter diamonds | bundles `adv_ch_01`..`08.png`, texture `ADV_CH_NN`, 360 x 360 | `script.json` `"ADV_CH_{0:00}.png"`; ids are the chapter ids (01 第1章, 02 第2章, 03 新章１, ...) |
| Scene and section thumbnails | bundles `adv_sc_<scene_id:d8>.png`, 400 x 160 (567 of the index's 694 scenes) | `script.json` `"adv_sc_{0:d8}.png"`, SceneIcon.LoadThumbnail. A section cell shows its root scene's |
| Flowchart parts | `img_chart_frame_01/_02` (hex frame, IF route), `img_now_place_frame`, `img_next_01/_02` (NEXT), `img_chart_challenge` (wrap-up label), `img_end_line`, `ic_complete` (crown) | prefabs `adv_scene_part_ui_01/_02`, `adv_scene_next`, `adv_section_wrap_up_cell`, atlases `ADV_Chart`, `ADV_select` (already extracted by extract_shell.py) |

## The flowchart

- Grid: Settings.SceneParam is 320 x −240 (`Stella.Scenes.ADVSectionChartMap.Settings.c`: `0xc370000043a00000`), with
  AdventureScene `pos_x` / `pos_y` from the master data (`scene_chart.json`, 309 sections). Scenes of sections the master
  data does not list go down one column in story order.
- Cell (adv_scene_part_ui_01): the hexagon mask (half-extents 249 x 79), the frame, the title bottom left, Complete top
  left, the END line 210 below with END and the route, NEXT at the left tip, the wrap-up label 107 above.
- Bottom panel: スタートへ (the entry scene), 現在地 (NEXT), 開放可能シーン (cycles through open scenes not seen),
  次に進む (plays the scene picked). A tap picks a scene; a second tap, Enter or 次に進む plays it.

Inferred, not from the client:

- **Routes between scenes** come from the script (`sceneEdges`: a line of one scene branching into a line of another),
  since the server's `next_scene_list` is cached for one section only. A scene nothing leads into hangs off the scene
  above it in its column, else the nearest one in the row above.
- **Wrap-up labels**: the first line of the choice leading into the scene, cut to 12 characters. The client's own label
  texts (e.g. 王都で聞き込みをした) came from the server and are not cached.
- **Open scenes**: with the story locks on, a scene is open when it is an entry (the root, or a scene nothing leads into:
  1001's root, scene 20 プロローグ, has no lines in the rebuild), seen, after a seen scene, or when the section is
  cleared. Other scenes are `???` (adv_unknown_cover_01) and cannot be started.
- **NEXT**: the autosave's scene when it is in this section, else the first open scene not seen, else the entry.
- **Complete** (section cells and scenes): every scene the section's script has lines in (`scene_chart.json`
  `scripted`) has been seen. Scenes are recorded as seen from now on (`shell.lineShown`), so earlier play shows Clear
  only.

## Checked in the preview (port 5180)

- Story select: door background, ADV_CH pictures in the diamonds (序章 keeps its background), 章END到達ルート数 0/8
  with the crown.
- Section select: door background, the root scenes' thumbnails, the header, Clear on cleared sections.
- Flowcharts of 1001 (two END routes, NEXT, the entry open, ラムVer. `???` with the locks on) and 1002 with the locks
  off (four route columns, each END with its route, the cyan route over seen scenes, Complete on seen ones).
- Test progress and settings were put in the preview's storage and restored afterwards.

Not checked: playing a scene from the chart to its end, 次に進む from an autosave, phone-sized windows, the wrap-up label
on a section whose choice leads into another scene.

## Follow-ups (2026-12-02)

- The flowchart has the section's synopsis (あらすじ) and its seen-scene count at the top, as the old section detail did;
  the chart is below it.
- セクション選択へ (in-game menu) now opens the played section's flowchart, whose back button leads on to the section
  select. The section-end dialog offers the same button in play mode (`main.js` `sectionEnd`).
- Tall cards were cut off at the top: the card layer's colour filter took its buffer from the layer's bounds, and
  pixi-live2d-display gives a model's bounds as its canvas, so whatever a model draws above its canvas was dropped
  (emilia_hood01's ears, 4011:33). `stage.js` now sets the card layer's `filterArea` to the whole stage. This also shows
  in the developer view and in renders for `run.mjs compare` / detection, where such parts were missing before.

Checked in the preview: the synopsis on 2011's flowchart, セクション選択へ from the in-game menu to 2011's flowchart,
the hood ears whole at 4011:33. Not checked: the section-end dialog's button (it makes the same call as the menu's).

## Event chapters, the prologue clip, scenes not in the scripts (2026-12-02)

- **Event chapters (910-920)** have no client pictures to find: no ADV_CH picture (bundles 01-08 only), no adv_sc
  thumbnail for any of their scenes, no AdventureScene entry (no scenes, no grid: every section at 0, 0), and no cached
  table that maps them to an `evt_bnr_*` banner. They keep the screens they had before the redesign (`shell.isEvent`):
  their own background over the door on the story select (faded in on focus) with クリア済みセクション n/m, their
  background dimmed on the section select, the sections in one column in story order (where every position is the
  same), and the section dialog (あらすじ, はじめから, scene list; `openSection`, back from before ec661f2) in place of
  the flowchart for a section the index has no scenes for (`openSectionView`).
- **The first background** (`extract_thumbs.py`, `section_bgs.json`) skips plain adv_bg001_black / _white: 439
  sections open on black, which made most event chapters' diamonds and backgrounds black (913 now shows the amusement
  park). 108 sections still have nothing else.
- **1001's prologue** (scene 20, adv_movie_10101, 1:22.8): sb_wSUBxqpD8pI plays it from 18.2 s (audio_residual.json,
  movie, corr 0.99), and 1001's first line follows at 107 s. The insert (an `insert` override with `before`, a new mode
  in `apply_inserts`) is ready but not applied: the chapter 8 manual pass was writing `lines.json` and
  `apply_detections.py` at the time. The patch scripts were kept outside the repo; apply them once that pass is committed,
  then the locked-chapter procedure (manual-overrides.md section 4) and check_structure's KNOWN_MISSING (1001, 20).
- **Scenes the master data or the thumbnails list that no script has lines in** (chapters 1-8): 1001 scene 20
  (プロローグ, above), 1026 scene 24 (交渉, the root; known, no recording), 2517 scene 5100 (村へ, the section's END
  scene), 8012 scene 2010 (剣聖讃歌, known, behind key 104001). Thumbnails only, no master scene: 3031 scene 5010, and
  1002-1004 numbers the master data does not have (old scene ids, likely not content). Not rebuilt at all: chapter 9
  (新章4, raw six-line stubs) and chapter 0's tutorial sections.
