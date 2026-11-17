# F2 reproducible publish, F3 pipeline status (2026-11-17)

## The test

The skeleton was rebuilt twice in scratch from the OCR units, without touching the published files:
`build_sections.py`, `minor_choices.py`, `apply_voices.py`, `finalize_rebuild.py --out` and `apply_detections.py`. The
two builds were compared with each other and with the published data (`diff_fields.py`).

## What it found

1. **Before the apply step, the two builds were identical, and identical to `archive/scenario_build`.**
2. **After the apply step they differed on 18 lines.** In `apply_scene_outfits`, a tie among look-alike outfits went
   to `max()` over a frozenset, whose order follows Python's per-process hash seed. Ties now go to the first by name.
3. **A fresh build plus apply was not the published data:** 146 `character`, 218 `motion`, 58 `gain_points`, 63 wiki
   records. `apply_detections.py` edited `archive/rebuild/annotated` in place, so every run started from the last
   one, and history leaked in two ways:
   - **Casts.** Cards appended by older card readings stayed in the cast, and an outfit kept from an earlier vote
     stayed a group's member. Since D5's speaker rule prefers the mapping the cast lists, stale entries changed which
     character a line shows.
   - **Self-referential overlay.** `reconcile_choices.py` compares the wiki with "ours", read from the published data
     that already held the wiki values. So 87 options came out `apply: false` (ours equalled the wiki), and 4 labels
     likewise. On a fresh build their wiki values were never applied.

## Changes

- `apply_detections.py` starts every run from `archive/scenario_build` (`--from <dir>` in scratch runs), and writes the
  annotated and clean copies. The published data is a function of the build and the overlays.
- Before `apply_wiki`, it records each choice line's values in `_src.pre_wiki` (gain points, labels, faces).
  `reconcile_choices.py` reads "ours" from there. The regenerated `choices_wiki.json` is a fixed point: rebuilding it
  gives the same file.
- Ties go to the first by name; the server-data globs are sorted.
- `speaker_families` needs `SPEAKER_MIN` = 3 clear-cut readings per label. 痩せぎすなチンピラ → Subaru and トン → Wilhelm
  rested on 2 each.
  - The frames of the unread 痩せぎすなチンピラ lines in 1003 (26, 34, 40) show the thug (chin01), as the server flags
    say. That is my reading, a candidate.
  - On read lines this costs 12 of 5,227 (the label's read lines show Subaru), but read lines are decided by the card
    anyway; the speaker rule only acts on unread ones.
- `check_empty_settled.py` had not been re-run since the 2026-11-16 card re-detection: its file covered 501 readings
  where cards.json has 535. Re-run: 18 lines became settled-empty and 18 stopped being so, which moved 15 `character`
  fields.

## Checks

- Two apply runs from the build are identical.
- An apply from the build equals the published data.
- An independently rebuilt skeleton, applied, equals the published data.
- `check_structure.py`: 2 hard errors (+2 known missing scenes), unchanged.

Published data moved, against the pre-F2 backup (`archive/backup/f2_before_build_source/`):

| Field | Lines | What |
| --- | --- | --- |
| `character` | 157 | 139 outfit changes, mostly Emilia's look-alike group back to emilia01 as the group rule says (history had kept nemaki03 / 02); the rest are who-changes from stale cast entries |
| `motion` | 223 | follows `character` |
| `gain_points` | 11 | wiki values that the self-referential overlay had stopped applying |

## F3: `pipeline.py status`

The plan's driver re-runs stale stages from content hashes. That is a large job, and since F2 the publish step can
always be re-run safely. What was built is the status half:
- a stage table following the pipeline order in `docs/findings.md`;
- a stage is stale when an input is newer than its last run;
- `apply_detections.py`, `build_data.py` and `frame_store.py` write a file only when its content changes, and stamp
  their run in `archive/.pipeline/<stage>.stamp`.

It found the stale empty-screen check above. Limits:
- a script edit counts as a change, so `cards` shows stale after the timing instrumentation, whose results do not move;
- stages without a stamp are judged by their outputs' times.
