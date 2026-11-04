# Re:Zero LiM scenario recovery — key findings

Last updated 2026-11-04. Moved here from the Claude Doc of the same name, which is no longer maintained.

All 21 chapters' scenario data (787 sections, 61,572 lines) is archived, and chapters 0–1 are rebuilt from gameplay video because the server's own data is unreliable.

- The fan sim server answers the game's encrypted API without login, so every chapter, section list and master table can be pulled directly.
- Its scenario text is an OCR'd reconstruction: misread characters, dropped lines, missing scenes, misfiled sections, few voice or video links.
- All original assets are in the asset bundle download and are decryptable: backgrounds, music, Live2D, 10,580 voice clips and 153 anime clips.
- The prologue and 10 chapter 1 sections are rebuilt from 8 recordings with corrected text, route choices, 83 dialogue choices, 270 voices and 14 anime clips. The other 24 chapter 1 sections remain unverified server data.
- A viewer (`viewer/`) replays the rebuilt sections with the game's own UI, models, lighting and effects, and compares itself frame by frame with the recordings.

## API and request encryption

Requests are GET `<endpoint>.do?param=<cipher>` to `209.25.140.16:20001` with `Host: rzi-sim.rezero-lim.com`; responses are plain JSON.

- **Cipher** (`SGNFW.Http.Connection.Encrypt`): hex of MD5(fields)\[0:4\], then the fields XORed with MD5 of those 4 bytes, then an MD5 signature. The XOR key comes from the payload, so the account key is not needed.
- **Quirks:** the server ignores `chapter_id` and keys content on global section IDs (1001, 2011, …). It drops Python's default User-Agent and stalls on parallel requests, so calls are sequential via curl.
- **Story endpoints:** `AdventureChapterListView` → `AdventureSectionListView` → `AdventureSceneProgress` (whole section, all routes, one response). Battle-scenario and skit endpoints return empty or placeholder data.
- **Master data:** `Login.do` lists base-data types; `GetBaseData.do?type=Adv` returns the real section/scene structure: names, routes, scene titles, anime flags, `next_section_id`.

## Assets

Every asset the scenarios reference is in `archive/files/AssetBundle/assets` (31,466 files, 4.3 GB); voices and anime clips need the CRI key `1611432018519751642`, read from the APK's `level0`.

| Asset | Where | Notes |
| --- | --- | --- |
| Story voices | `advs_chapterCC_sectionSSS.cpk` (one pack per section) | 10,580 encrypted HCA clips; extracted with our CPK reader and decoded by vgmstream |
| Battle-dialogue voices | `advs_stage82xxxx_scene.cpk` (18 packs) | 999 clips; the server serves no battle scenarios to use them |
| Anime clips | `adv_movie_*.usm` (153) | Encrypted VP9 + ADX; decrypted to `archive/movies/*.mkv`, about 23 min. Audio is masked per chunk from 0x140, except the plain header chunk; until 2026-11-04 the extractor took the header for an unmasked stream and every clip came out silent. 151 clips have sound; 11502 and 11803 are silent in the game too (their audio decrypts to zeros) |
| Backgrounds, music, Live2D | `adv_bg*.png`, `bgm_adv*.acb`, `ac_*.prefab` / `.anim` | 295 backgrounds and 37 music tracks exist; the server data uses only 36 and 6 |

## Server data quality

Only 56% of the dialogue in the chapter 0–1 recordings (931 of 1,671 lines) exists in the server data, so the server cannot be trusted as a script.

- **Text:** OCR-style misreads throughout (徴章 for 徽章, はすなのに, 王都の街角 for 王都の商業街).
- **Missing content:** whole scenes absent, including the 追憶郷 interludes with Shion and the anime-clip subtitles; chapter 9 is a placeholder.
- **Structure:** scenes are merged into one per section, and content is misfiled. Chapter 1 scene 1 sat inside the prologue, and 1029's negotiation sat in 1021.
- **Voices:** only \~15% of lines are linked, and many links are shifted onto a neighbouring line.
- **Video:** no line references an anime clip.

## Chapter 0–1 rebuild from video

The prologue and 10 chapter 1 sections (第1–7話, including the ラム and ユリウス routes) are rebuilt with the video as the source of truth.

1. OCR the game panel of 8 YouTube recordings at 6 samples/s with meikiocr (GPU, \~23 ms/frame) and group the samples into displayed lines.
2. Split each video at the scene title cards and CLEAR cards, and map them to scene IDs from the master data.
3. Merge every play of a section into one script; where plays split at a 分岐発生 choice, that becomes a branch labelled with its button text.
4. Take background, music, character and motion from the matching server line. Restore server lines the OCR cannot see (dash-only bubbles, battle triggers).
5. Attach voices by matching whisper transcriptions to line text, and insert anime clips found by frame matching, with their subtitles.
6. Recover dialogue choices (Subaru picking one of two replies) from the OCR: both option labels, the reply text of each option seen, which one was taken and how long the player took (`minor_choices.py`).
7. Detect from the recordings what the server data gets wrong or never says: background, card, outfit, motion, screen effect and the points bar (see below).

| Section | Episode / route | Lines (server → rebuilt) | Voices | Clips |
| --- | --- | --- | --- | --- |
| 1 | Prologue | 132 → 90 | 0 | 0 |
| 1001 | 第1話 | 42 → 113 | 17 | 0 |
| 1014 | 第2話 | 60 → 81 | 15 | 4 |
| 1019 | 第3話 | 154 → 147 | 36 | 1 |
| 1010 | 第4話 | 193 → 205 | 55 | 1 |
| 1009 | 第5話 | 155 → 95 | 16 | 1 |
| 1002 | 第6話 (3 routes) | 162 → 281 | 25 | 0 |
| 1021 | 第7話 前編 | 284 → 71 | 0 (no pack) | 0 |
| 1029 | 第7話 後編 | 221 → 98 | 45 | 5 |
| 1028 | 第7話 ラムVer. | 322 → 199 | 41 | 1 |
| 1025 | 第7話 ユリウスVer. | 299 → 155 | 21 | 1 |

Sections that shrank held other sections' misfiled content on the server. Not covered by the recordings: 24 chapter 1 sections (第8話 onward, the ミミ and ヴィルヘルム routes, and three IF routes). The rebuild has not yet been played in the game client.

## Video sources

| Source | What it covers | Notes |
| --- | --- | --- |
| 誰ガ為のくりあ (the original 8, `archive/playlist.txt`) | Prologue, 第1章 第1–7話 (main route, Ram and Julius versions) | Auto mode at ×1 speed, so timing is comparable; one route per choice; 1920×1080 with the game as an 814×1080 panel |
| straightbet8095 (`archive/playlist_sb.txt`, `archive/sb_sections.json`) | Every 第1章 section (第1–13話, all route versions, the Felt / Otto / Crusch IF routes), the 追憶郷 prologue; also 第2章, 第3章前編, 新章1, 追憶郷 quests, events | 全選択肢: every choice replayed both ways (both replies, both branches); 画面送り早め: lines tapped through, so no timing comparison; 1080×1440 at 60 fps, a newer UI (SKIP button) |
| SEGA official channel | 追憶郷 scenario 節1–8, 新章1–3, the events | No main chapters 1–3 |

straightbet8095 recordings are normalised into the original geometry (`normalize_recording.py`: 814×1080 panel at x=552 of a 1920×1080 frame, 30 fps, saved as `archive/recordings/sb_<id>.mp4`), so OCR, detection and comparison run on them unchanged; `process_sb.sh` normalises, OCRs and segments them, then matches clips (`movie_matches_sb.json`, `movie_subs_sb.json`) and scene cards (`scene_cards_sb.json`). On 第2話 its OCR found all 76 lines of our rebuilt 1014.

Merging the two sources (`build_sections.py`):

- **Reference first.** The longest くりあ play of a section is the backbone; straightbet plays only add lines it lacks, so shared lines keep the くりあ OCR and timing.
- **Anime blur doesn't matter.** straightbet blurs the anime clips (copyright), but clips come from the game files and the videos only place them: blurred clips still match at 0.95–0.999, and their subtitles read the same (timing within 0.16 s). straightbet found 4 clips the originals don't show (10108, 10202, 10304, 10305).
- **Route replays.** After a route the player reloads its 分岐発生 line and picks the next option ("…Ver.へ移行"), then the route's card follows. A card for a scene the video already passed starts a new play; the lines from the reloaded choice line up to the card carry no scene, so they can join that line wherever it is.
- **Reply replays.** Dialogue choices are reloaded to show each reply (choice line, reply A, common line, choice line, reply B, common line). A distinctive line that matches one this play already passed is a reload, not a new line. One the play is still adding can never be a rejoin target, or the script would loop.
- **Many-branched sections.** When the 60-node look-ahead misses, a distinctive line can rejoin any line of the same scene that cannot loop back.
- **Each option's own replies.** Every line records each recording's sighting and the line that came next (`_src.copies`). `minor_choices.py` reads the choice in every sighting and sends each option to the line that followed it (`_src.choice.next`); before, both options led to the one recorded path.
- **Card filter.** Scene cards with IF routes (「IFルート：オットー」) were dropped by the 本編-only route filter; both are accepted now. The original videos' cards are unchanged.

Trial build with 22 of 35 straightbet videos: 16 new sections. Mixed sections grow by the other branches and replies: 1002 281 → 580 lines, 1009 95 → 125, 1010 205 → 250, 1014 80 → 88, 1019 147 → 187. There are 194 dialogue choices, 159 of them with each option's own replies. Sections from くりあ only are unchanged except where the larger bigram corpus settles a one-character OCR disagreement differently (1025: ねえ → ねー). Known leftovers: short lines (< 12 characters) are not distinctive enough to rejoin from a distance, so a few straightbet copies stay as separate tails (1009: 5, 1010: 3). The first choice's reply in 1014 picks up the メモリーPT tutorial popup.

## Recreating the presentation

The viewer replays rebuilt sections with the game's own UI, models and effects. What the server data never said is recovered from the recordings by rendering candidates and keeping the best match, or read directly from the game code and assets.

- **Backgrounds:** each line's background is matched against all 293 backgrounds plus the 457 anime pictures (`adv_pic_*`), on the side strips the character never covers, smoothed with Viterbi so one weak frame can't switch it. The server put the castle town almost everywhere: 1,277 chapter 1 lines were wrong.
- **Lighting:** each background has a lighting table (`clut_<bg>.asset`: a 32³ colour LUT and a bottom-to-top light gradient), applied to characters by the game's Live2D shader `Rigel-Unlit`, ported exactly (only the runtime viewport offset is fitted). The background gets the same light blended in at the table's `blendColor` alpha (0.7). That fits the recordings' backgrounds better than plain or fully lit (mean error 14.6 against 17.7 / 18.0). Anime pictures are not lit.
- **Characters:** for every line the viewer renders each candidate model (outfit variants and generic NPCs included) on that line's background and correlates it with the recording frame 1 s into the line. Placement (size, top, centre) is fitted per character family. Ties between look-alikes go to the speaker's usual character (Julius without his mantle wears a jacket much like Subaru's tracksuit). Characters found this way that the server never names: Ton, Chin and Kan (the three thugs), Elsa and Julius without their mantles, Subaru in a black T-shirt, Al (the helmeted "派手な格好の男"), Puck.
- **Motions:** the game plays a scenario motion once, then loops its `_w` variant. Per line, detection picks a newly started act motion, the previous motion carrying on, or none.
- **Screen effects:** the near-black lines while Subaru is dying are the previous background under `adv_ef_black_fog`, a Unity particle effect (black puffs on a ring). Its Animator states (light / heavy / stop) set particle parameters, decoded through Unity's CRC32 property hashes. Telling fog from a real black screen: any light in the middle of the frame.
- **Background effects:** prefabs carry particle systems (dust, light rays, snow, rain) and flow-map / distortion shader quads (water, flags), simulated for all 25 backgrounds that have them.
- **UI:** scene title cards, the memory points bar (read per line from the recordings), the character-switch dissolve (blur hold ~0.3 s), choices (below), TextMeshPro line spacing and auto-size all reproduce the recordings to within a pixel.
- **Timing:** text types at 10 characters/s, auto mode waits `chars × 0.1 + 1.5 s`, and a voice is cut when its line advances. The slower wait-for-voice behaviour belongs to a full-voice mode the recordings don't use.

### Choices

Dialogue choices and route choices (分岐発生) are the same game UI (`ADVChoice` per option, `ADVHandle`, `ADVSlider`, driven by `ADVSliderManager` and `CardBehaviour`), checked frame by frame against 02 9:56–10:04 and 01 8:31–8:46. The viewer plays the game's own clips (76 extracted: `adv_subaru_tell_*`, `adv_choose_handle_*`, `adv_slider_base_*`, `adv_tell_large_*`, `adv_appearance_branch_*`, including the `_pressed` states):

1. **Open:** both options with labels above small portraits. The band spans the whole screen, wider than the SafeFrame. The handle is centred on it: the Slider stretches it over the band's height, at value 0.5. Labels carry the unread pink corner (the 既読 badge without its text). Route choices also show the 分岐発生 banner.
2. **Press** (1.8 s before the line goes out): the scene shrinks into a white-framed card (panel rows 188–1005 at 0.661, framed at x 140, y 360) over the blurred, darkened background, and the slider switches to its pressed clips.
3. **Drag:** the handle goes 576 GUI units out. Past an option's collider (340 out), its Subaru grows and its line opens in the large bubble (`adv_tell_large_l/r`, not a copy of the speaker panel).
4. **Release** (1.5 s): the card falls away and the slider leaves.
5. **Decide** (1.2 s): the bubble's flash and edge lines.
6. **After:** the bubbles go out, the screen stays blurred and empty for 1.9 s, then the next line's card comes back.

Fixes this needed in the UI layer:

- RectTransform rotations: the prefab dump now records `localRotation`. The decide lines run along the bubble's slanted edges, and 180° turns mirror nodes.
- Clips animating `m_SizeDelta.x` and `m_Pivot.x`.
- Scaling about the rect's pivot.
- The two layout groups laid out by hand: the label row (`HorizontalLayoutGroup`) and the reply text (`VerticalLayoutGroup`).
- The left label's stale grey prefab colour, which `ColorSelect` overrides at run time.

Route choices store their labels in `msg_quote_subject` and Subaru's line in `msg_quote`, as the server's 161 route branches do; `minor_choices.py` reads both kinds. On 1014 lines 1–40 the change moves only the choice line (scene 0.82 → 0.88); every other line scores the same.

## Measuring against the recordings

`?compare=<items>` plays on auto at ×5 and compares each line with the recording: frames at several moments into the line (0.5, 1, 1.5 and 2 s of game time while the line is up in both; one frame alone mostly measures where a motion happens to be), text, speaker and on-screen duration. Items are whole sections (`1028`), line ranges (`1028:170-186`) or scenes (`1028@3`); ranges and scenes keep thumbnails, which `analysis/scripts/compare_sheet.py` draws, and `compare_delta.py` diffs a report against a full run.

Runs go through `viewer/tools/run.mjs` (`npm run compare --prefix viewer -- 1028@3,1029@2`): it builds the viewer, serves it and drives headless Chrome, so nothing depends on a browser window (a covered window throttles timers to ~1/s) or on the dev server (a reload restarts a run). Headless runs are several times faster than the browser pane (8 lines in ~12 s). Instead of full comparisons (hours), changes are checked scene by scene.

Last full run (v4, before the latest work), 1,354 lines:

| Check | Match |
| --- | --- |
| Speaker | 99% |
| Bubble image | 98% |
| Text | 93% |
| Timing (±25-33%) | 91% |
| Scene image (background + character) | 65% clear, mean correlation 0.74 |

Since then, re-checked on ranges (scene correlation, v4 → now): 1029:1–60 0.75 → 0.81, 1010:1–60 0.75 → 0.84, 1014:1–40 0.83 → 0.85, Puck lines in 1019 0.74 → 0.83, Ricardo lines in 1010 0.54 → 0.67, fog lines 0.49 → 0.58, the second route of 1002 (never reached by a full run) 0.69 → 0.78.

Remaining gaps:

- **Motions (fixed 2026-11-04).** Until then motion detection was mostly broken: a motion that once failed to load during a long run was cached as missing, scored as the unposed model, and the first motion in the list (`bikkuri`, a startle) won the tie, on 1,142 of 1,366 lines in the v4 detection. Two causes, both fixed: failed requests were cached (now retried and never cached; a motion that does not load is skipped), and a Live2D model instance can silently stop updating its drawn pose after many renders (detection now loads a fresh instance per line, with a per-line check that different motions render differently). Clean motions are applied; a motion that confirms the scenario's own is now played too, and a detected "no new motion" starts the idle motion, as detection assumed. On 1010, 1025 and 1029 (4 moments per line) this took lines with a clear scene match from 384 to 410 of 458.
- **Pose and expression within a line.** Beyond which motion: the motion phase, blinks and mouth differ. Picking a phase per line gains only ~0.03, and "no new motion" (idle) is often right but has to keep the previous loop playing rather than restart the idle motion.
- **Fog density.** The recordings' fog leaves the middle much darker than the particle simulation does; nothing in the effect's data explains it.
- **Dark scenes** (the prologue forest) correlate poorly because there is little contrast to compare.
- **Choices:** the option portraits' faces (`ADV_SEL_subaru_<point>_<up/down>`, picked by `ADVChoice.SetFaceIcon` from the option's point effect, which our data lacks), the handle's glow, the points-bar sparkle after a choice and the Connecting mark are not reproduced; the card's shrink and fall are fitted to the recordings, not decoded from `CardBehaviour`; reply voices are unknown.
- **Branching sections** are only partly covered by a full run (it follows one route).

## Re-running the pipeline

Run Python scripts with `python -I` (isolated: a script folder must never shadow a standard module).

1. `segment_ocr.py` per recording (`process_sb.sh` for the straightbet set), then `build_sections.py archive/scenario_build archive/build_report.json`. Use `python -I -X utf8` when printing Japanese: `-I` ignores `PYTHONIOENCODING`, so the console otherwise gets cp932.
2. `apply_voices.py archive/scenario_build archive/voice/asr_ch01.json archive/voice_report.json`
3. `minor_choices.py archive/scenario_build`, then `finalize_rebuild.py archive/scenario_build`
4. `detect_bg.py` (all sections, or named ones), `detect_points.py`
5. Card detection: `node viewer/tools/run.mjs detect "<query>"` (query: `files=…&out=…` for some sections, `placement=<families>` to refit placement, `cards=keep` for motions only). It ends with `check_detect.py`, which fails the run when the results look broken (one motion on most lines, motions that rendered alike); never apply results that failed it.
6. `apply_detections.py`, then `viewer/tools/build_data.py`
7. Check the affected scenes: `node viewer/tools/run.mjs compare <section>@<scene>,…`

The project is a git repository: code, docs, the scenario archive, the rebuild and the current detection results are tracked; game files, recordings, caches and generated viewer data are ignored (`.gitignore`).

## Where everything lives

All paths are under `C:\Projects
ezelos`.

| Path | Contents |
| --- | --- |
| `archive/scenario/` | One file per section, all 21 chapters; rebuilt ch0–1 sections plus `.videos.json` clip subtitles |
| `archive/server/` | Every raw server response, cached so nothing is fetched twice |
| `archive/rebuild/` | `REPORT.md`, and annotated copies with each line's source and detections (`_src`) |
| `archive/backup/` | Original server cache and scenario files, the full OCR run, the annotated files before detection |
| `archive/recordings/`, `ocr_raw/`, `ocr_units/` | The 8 videos and their OCR |
| `archive/movies/`, `archive/voice/` | Decrypted anime clips, decoded voices and transcriptions |
| `archive/detect/` | Detection results (`bg.json`, `cards.json`, `placement.json`, `points.json`) and comparison reports |
| `analysis/scripts/` | Pipeline: `rzclient.py`, `fetch_all_scenarios.py`, `ocr_video.py`, `scene_cards.py`, `build_sections.py`, `apply_voices.py`, `minor_choices.py`, `finalize_rebuild.py`, `detect_bg.py`, `detect_points.py`, `apply_detections.py`, `compare_*.py` |
| `viewer/` | The viewer (`npm run dev --prefix viewer`, port 5180); `viewer/tools/` extracts its data from the game assets |
