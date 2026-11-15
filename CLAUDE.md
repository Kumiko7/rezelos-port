# rezelos

Restoring the story mode of 「Re:ゼロ Lost in Memories」: scenario data rebuilt from gameplay recordings, plus a viewer that replays it like the game.

Read before working:
- `docs/findings.md` — what is known and how each thing was established. Keep it current.
- `docs/completion-plan.md` — what is left, as work packages (F*, S*, D*, V*, X*) with done-when checks.
- `docs/client-spec.md` — how the client consumes scenario data, read from the decompiled code (command grammar, slots, field semantics).
- `docs/notes/` — one note per finished work package.

## Layout

| Path | What |
| --- | --- |
| `archive/scenario/` | Published scenario files, one per section, in the server's wire format. ch000–ch001 are rebuilt; the rest is raw server data |
| `archive/rebuild/annotated/` | The same lines with provenance in `_src` (`video`, `t`, `copies`, scores) |
| `archive/detect/` | Detection results (overlays) and comparison reports |
| `archive/recordings/` | Recordings normalised to 1920×1080 with the game panel at x=552, 814×1080, 30 fps. `01_`–`08_` are くりあ (auto mode ×1, voices off); `sb_*` are straightbet8095 (tapped through, ×5 speed mode, voices on) |
| `archive/recordings_sb/` | straightbet originals, 1080×1440, 60 fps. Use these when resolution matters |
| `archive/files/AssetBundle/assets/` | The game's asset bundles (31k files). `apk/` holds the APKs |
| `archive/server/` | Cached raw server responses. Never refetch what is cached |
| `analysis/scripts/` | The pipeline (Python) |
| `analysis/dump.cs`, `script.json`, `il2cpp.h` | Il2CppDumper output for the client |
| `analysis/decomp/`, `analysis/ghidra/` | Ghidra pseudo-C per class (git-ignored) and the scripts that produce it (working copy in `tools/ghidra_work/`; needs JDK 21, not 24) |
| `analysis/overrides/` | Hand-entered corrections the pipeline applies, each with its reason |
| `archive/external/` | Data from outside sources (fan wiki choice lists), with source URLs |
| `archive/backup/` | Copies taken before each roll-out (git-ignored) |
| `viewer/` | Pixi + Live2D viewer; `viewer/tools/` extracts its data; `viewer/public/` is generated |

Game files, recordings, caches and generated viewer data are git-ignored.

## Commands

```bash
# Python: always isolated, always UTF-8
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/<script>.py ...

# compare the viewer with the recordings (headless; scenes or line ranges, not whole runs)
node viewer/tools/run.mjs compare 1028@3,1010:83-110

# card / motion detection (ends with check_detect.py; never apply results that fail it)
node viewer/tools/run.mjs detect "files=ch001_s1019.json&out=cards_x.json"

# interactive viewer (port 5180): use the preview tool, not a shell
npm run dev --prefix viewer
```

Pipeline order is in `docs/findings.md` ("Re-running the pipeline"). Backgrounds must be applied (`apply_detections.py`, `viewer/tools/build_data.py`) before cards are detected.

## Rules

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
- Published data must be reproducible: one `apply_detections.py` run over the build and the overlays gives it, and a second run changes nothing. Check that after changing the apply rules.
