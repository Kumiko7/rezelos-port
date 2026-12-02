# rezelos

Restoring the story mode of 「Re:ゼロ Lost in Memories」: scenario data rebuilt from gameplay recordings, plus a viewer that replays it like the game.

Read before working:
- `docs/findings.md` — what is known and how each thing was established. Keep it current.
- `docs/completion-plan.md` — what is left, as work packages (F*, S*, D*, V*, X*) with done-when checks.
- `docs/client-spec.md` — how the client consumes scenario data, read from the decompiled code (command grammar, slots, field semantics).
- `docs/notes/` — one note per finished work package. `docs/notes/manual-overrides.md`: how to correct a locked chapter by hand.

## Layout

| Path | What |
| --- | --- |
| `archive/scenario/` | Published scenario files, one per section, in the server's wire format. ch000–ch001 are rebuilt; the rest is raw server data |
| `archive/rebuild/annotated/` | The same lines with provenance in `_src` (`video`, `t`, `copies`, scores) |
| `archive/detect/` | Detection results (overlays) and comparison reports |
| `archive/recordings/` | Recordings normalised to 1920×1080 with the game panel at x=552, 814×1080, 30 fps. `01_`–`08_` are くりあ (auto mode ×1, voices off); `sb_*` are straightbet8095 (tapped through at ×1, voices on; not the speed mode, which earlier work assumed: docs/notes/straightbet-speed.md) |
| `archive/recordings_sb/` | straightbet originals, 1080×1440, 60 fps. Use these when resolution matters |
| `archive/frames/` | Frame store: the recording frames detection and comparison read, as the browser shows them (`frame_store.py`) |
| `archive/files/AssetBundle/assets/` | The game's asset bundles (31k files). `apk/` holds the APKs |
| `archive/server/` | Cached raw server responses. Never refetch what is cached |
| `analysis/scripts/` | The pipeline (Python) |
| `analysis/dump.cs`, `script.json`, `il2cpp.h` | Il2CppDumper output for the client |
| `analysis/decomp/`, `analysis/ghidra/` | Ghidra pseudo-C per class (git-ignored) and the scripts that produce it (working copy in `tools/ghidra_work/`; needs JDK 21, not 24) |
| `analysis/overrides/` | Hand-entered corrections the pipeline applies, each with its reason (`weak`: the matchers win over it) |
| `archive/external/` | Data from outside sources (fan wiki choice lists), with source URLs |
| `archive/backup/` | Copies taken before each roll-out (git-ignored) |
| `viewer/` | Pixi + Live2D viewer; `viewer/tools/` extracts its data; `viewer/public/` is generated |

Game files, recordings, caches and generated viewer data are git-ignored.

Disk (2026-11-20, C: was full): `archive/recordings`, `archive/proxy` and (2026-11-24) `archive/frames` are junctions to `E:\Projects\rezelos\c_moved\` (NVMe);
`tools`, `archive/recordings_sb` and `archive/client_caps` are junctions to `F:\Projects\rezelos\c_moved\` (HDD). Paths are
unchanged. Later chapters' originals are on `E:\Projects\rezelos\recordings_sb` and `recordings_st`; `recordings_st` (98 GB)
is a junction to `F:\Projects\rezelos\recordings_st` since 2026-11-29 (E: was full and the frame store stopped). E: holds the
frame store (about 0.5 GB a recording): check its free space before a chapter's frame_store stage.

## Commands

```bash
# Python: always isolated, always UTF-8
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/<script>.py ...

# compare the viewer with the recordings (headless; scenes or line ranges, not whole runs)
node viewer/tools/run.mjs compare 1028@3,1010:83-110

# card / motion detection (ends with check_detect.py; never apply results that fail it)
node viewer/tools/run.mjs detect "files=ch001_s1019.json&out=cards_x.json"
# --workers N runs N pages (compare, or detect with placement=keep); frames come from archive/frames
node viewer/tools/run.mjs detect "placement=keep&out=cards_x.json" --workers 4

# recording frames for detection / comparison (after build_data.py); which stages are stale
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/frame_store.py build --workers 4
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/pipeline.py status

# the long batch: downloads, reading and the chapters' heavy stages as three hidden lanes; starts what is not running,
# skips what is done, prints where each lane is (batch.bat status | stop | start <lane>). Chapters 2-8 in order:
# build, then chapter_pipeline.py (docs/notes/x4-chapter-pipeline.md lists what stays manual)
batch.bat
# a later chapter: fetch + OCR its recordings, then build it staged (docs/notes/x2-chapter2-build.md)
analysis/scripts/fetch_sb.sh archive/playlist_sb_ch2.txt /e/Projects/rezelos/recordings_sb
analysis/scripts/build_chapter.sh 2

# cards / outfits (tagger) and faces / motions / options (state matcher): stages tags, states; a finished chapter again: rematch
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py rematch 3      # docs/notes/match-algorithms.md

# flagged text and choice texts (local Qwen, only what the comparator passes); a finished chapter: retext
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/chapter_pipeline.py retext 3       # docs/notes/text-qwen.md

# chapters 5-8 come from the story channel's phone captures (st_*; docs/notes/x5-story-channel.md); rec_source.py says which

# play: double-click run.bat (starts or reuses the viewer on 5180, opens the game's home screen); ?dev = developer view
# the shell's menu assets (prefabs, sprites, clips, text table): after a fresh extraction
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_shell.py
# the gallery's pictures (character cards, 記憶結晶) and the home backgrounds
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_gallery.py --workers 4
# the select screens' thumbnails, section backgrounds and list faces (after build_data.py or extract_gallery.py)
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_thumbs.py
# the story screens' client pictures (ADV_CH chapter diamonds, adv_sc scene thumbnails) and the flowchart grid (after build_data.py)
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_story_ui.py
# the home character's voices (all home cues; Whisper for the balloon text, GPU; hand fixes in viewer/tools/home_voice_fixes.json)
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_home_voices.py
# a gallery card's voices for the picture viewer (BattleCardVoice list + battle voices; after extract_gallery.py)
.venv/Scripts/python.exe -I -X utf8 viewer/tools/extract_card_voices.py
# the pair cards' speakers per line part (after extract_home_voices.py; then run it again with --no-asr)
.venv/Scripts/python.exe -I -X utf8 viewer/tools/pair_speakers.py
# interactive viewer (port 5180): use the preview tool, not a shell
npm run dev --prefix viewer
```

Pipeline order is in `docs/findings.md` ("Re-running the pipeline"). Backgrounds must be applied (`apply_detections.py`, `viewer/tools/build_data.py`) before cards are detected.

## Rules

- Waiting on a long run: one notification when the whole run ends or fails, never one per section, scene or item, and no progress messages in between. A watcher such as `Monitor` or an `until` loop emits a single line at the end.
- Decode once, score many. A full pass re-decodes the recordings and re-renders each time: `run.mjs compare` about 2.5 minutes a scene, about 1.5 s a line; card detection and effect scans take tens of minutes. Before tuning anything:
  - cache the expensive part: frames, proxies, renders, per-line stacks (F4 frame store);
  - tune and validate on a small fixed set held in memory, so a change takes seconds;
  - answer what you can from outputs that already exist (overlays, saved compare reports);
  - run the full pass once per accepted design, not once per try.

  S4/D4's effect matcher spent 20–30 minutes a scan on changes that touched only thresholds. A D5 before/after compare of 8 scenes is 20 minutes each way.
- The recordings are the source of truth for scenario data. The client (decompiled code, assets, real-client captures) is the source of truth for behaviour. Server data only donates metadata.
- Prefer reading the client over fitting to video. If you must fit, fit on one sample and validate on another.
- A model's reading of text or an image is a candidate, never evidence.
- Test on fresh samples before any run longer than a few minutes.
- Count what a detector outputs (a histogram) before trusting it. Add a sanity check for every new detector.
- New detection outputs are keyed by line key `(video, t)` from `_src`, never by line index, and go in their own file under `archive/detect/`. Do not write detected values into the skeleton by hand.
- Never name a script after a standard-library module.
- Extract archives (APK, bundles) into a new empty directory, and keep scripts elsewhere.
- GPU-heavy runs (card detection, OCR, Whisper) go one at a time.
- One writer per file. Shared code (`viewer/src/*.js`, `apply_detections.py`, `build_sections.py`) has one owner at a time.
- Record findings in `docs/findings.md` as they are made. Commit at each verified checkpoint (a work package applied and its checks passing), with the configured git identity and no attribution lines. Do not commit files another agent is still writing.
- Subagents run one at a time (shared rate limit), on a cheaper model, each with a written brief and a note in `docs/notes/` as its deliverable. Review the result before the next one starts.
- Changes to published data go through the pipeline, after a backup under `archive/backup/`, and are followed by `check_structure.py` and a key-matched before/after diff (`diff_fields.py`) showing that only the intended fields moved.
- Chapters 0-2 are locked (`docs/notes/ch1-lock.md`; chapter 2 since 2026-11-22, `docs/notes/ch2-manual-pass.md`): no detector re-runs for them. Corrections go in `analysis/overrides/lines.json`, with a reason each; `docs/notes/manual-overrides.md` is the guide (format, recipes, scene links, checks, rebuilds). `apply_detections.py` stops if a locked section would change; `--relock` only after an intended change, checked with `diff_fields.py`.
- Published data must be reproducible: `apply_detections.py` starts from `archive/scenario_build` and the overlays, and two runs give the same files. An overlay must not be computed from published values it changes itself (read `_src.pre_wiki`-style snapshots instead). Check after changing the apply rules.
