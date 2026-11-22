# Plan: what of X4's manual checklist stays manual (2026-11-22, for review)

Based on chapter 2's manual pass (`ch2-manual-pass.md`, `viewer-locks-chart.md` "Chapter 2"). Every step of the
checklist in `x4-chapter-pipeline.md` is sorted into one of five outcomes:

- **Keep manual as is.**
- **Keep manual, with better tools.**
- **Automatic**: a batch stage.
- **Remove.**
- **Haiku stage.** The planned Haiku subagent pass after the lock, which can only run `review_lines.py` and read the
  files it prints. Its fixes go through `export` and a stronger model before they become overrides.

The Haiku stage today can do this, per line, on recording / viewer / fix sheets: flag, propose and accept fixes to
`msg_text`, `msg_character`, `talk_chara`, `character`, `motion` and `bg_picture`; read `frames`; list outfits, faces and
backgrounds. It cannot touch links, choices, commands or fog. Some items below need `review_lines.py` to grow first;
they say so.

## Summary

| Step | Item | Outcome |
| --- | --- | --- |
| 1 | `check_structure.py`, `find_dead_ends.py` | Automatic (final stage report) |
| 1 | Route conditions no END reaches, keys locking nothing | Automatic (final stage report) |
| 1 | `run.mjs compare` on a few scenes | Remove (the Haiku stage's sheets cover it) |
| 1 | Lines filed under the wrong section | Automatic detector, fix stays manual (rebuild) |
| 2 | Route ends followed by a reload of the opening choice | Automatic (build rule) |
| 2 | Twins, parallel replies, false forks | Keep manual, better tools |
| 2 | Route choices read as plain lines | Keep manual, better tools |
| 3 | Merging the text fixes | Automatic |
| 3 | `tail_del_other` and `weak_evidence` lines | Haiku stage |
| 3 | `dash` lines | Remove (cannot be decided from frames) |
| 4 | Wiki choice reconcile | Keep manual, better tools |
| 5 | Quakes | Automatic band, plus Haiku stage for the rest (needs a `review_lines.py` command) |
| 5 | Fog labels | Automatic rule to validate, plus Haiku stage for the rest |
| 5 | Flash / white sweep / sound reviews | Automatic for the measured classes, Haiku stage for the rest |
| 5 | Starbursts (flash01 / flash03) | Remove from the checklist until the client says which is which |
| 5 | `fog_states.py`, `review_commands.py`, per-chapter merges | Automatic |
| 6 | Music stops and gaps | Remove for straightbet-only chapters |
| 7 | Motion variant groups | Remove (already a stage) |
| 8 | Viewer locks: the checks | Automatic (with step 1's report) |
| 8 | Viewer locks: the fixes | Keep manual (choices overrides) |
| 8 | Shown cards after a background change | Haiku stage |
| 9 | Apply twice, structure, field diff | Automatic |
| 9 | Extending the lock, commit | Keep manual as is |

## Details

### 1. Look at the chapter

- **Structure and dead ends: automatic.** The final stage already runs `check_structure.py`. Add `find_dead_ends.py`
  on the chapter, and put both summaries at the top of `final.log`.
- **Progression checks: automatic.** `build_data.py` already prints "no END on the route" and "key locks nothing".
  The final stage should list the chapter's lines of that report too.
- **Compares: remove as a separate step.** On chapter 2 they confirmed what the fixes had already shown. The Haiku
  stage looks at every flagged line on recording / viewer sheets, which covers the same ground line by line.
- **Lines in the wrong section: automatic detector.**
  - The sign is a labelless line-1 fork whose branch comes only from recordings of another section's playlist entry.
    2013's 65 lines all came from 2012's recording.
  - A `check_structure.py` column for it.
  - The fix is a rebuild, which stays manual. The two build rules found while fixing 2013 make this rarer:
    - `scene_cards.py`: the next section starts only after an END scene;
    - `build_sections.py`: a first showing of a choice is not a reload.

### 2. Scene links

- **Route ends before a reload: automatic, as a build rule.** Six times in chapters 1-2 (1002:324, 1002:142, 1041:54,
  2031:107, 2041:130, 2013:183) a route's last line ran on into a replay copy of the section's opening choice. The
  recording shows the section-end transition, then reloads.
  - `build_sections.py` already knows a reload (`replay_starts`). The line before the reload should end in FINISH
    when the replayed choice's scene precedes it, instead of linking on.
  - Not built yet. To check on chapters 0-2: the six known cases end, and no other link moves.
- **Twins, parallel replies, false forks: keep manual, better tools.** `find_dead_ends.py` names the twin. It could also
  write the `links` entry for a twin (the reply repeats a line on the other branch) as a candidate. The stronger model
  still accepts each one.
- **Route choices read as plain lines: keep manual, better tools.**
  - Chapter 2 had four (2012:69, 2031:106, 2041:29; 2511:205 had its targets swapped).
  - The signs are measurable: a `setjunction` line with one branch, option labels in `_src.choices`, and a later copy
    of the line followed by another path.
  - A lister for these, with `review_lines.py frames` strips already cut, would leave only the reading of labels,
    replies and targets.
  - It needs the `choices` override (labels, replies, targets, taken), which the Haiku stage cannot write.

### 3. Text fixes

- **The merge: automatic.** Merging `text_fix_chN.json` into `text_fix.json` is mechanical: the apply flags come
  from chapter 1's measured precision. The text stage should merge the chapter's lines itself.
- **`tail_del_other` and `weak_evidence`: Haiku stage.** 43 of 44 tail deletions were right on the sheets; the one
  wrong one was obvious there. Both classes are judged on the bubble, which the Haiku stage's sheets show at full
  size.
  - Put these lines on the reviewer's flag list as `text` flags (a `review_lines.py` input, not a judgement), with
    the corrected text as the proposed fix.
- **`dash`: remove.** 一 ー ― － are drawn alike and cannot be decided from frames. Leave them unapplied, as now.

### 4. Choices (wiki)

- **Keep manual, better tools.** The wiki pages are outside data that someone fetches and transcribes.
  `EPISODE_SECTIONS_CHN` comes from label votes, which a script can propose (`reconcile_choices.py --propose-map`)
  for a person to confirm.

### 5. Commands

- **Quakes: automatic band, plus Haiku stage.**
  - `detect_quake.py review --chapter N --band`. It accepts peak-to-peak <= 11 with 6-11 frames, labelled as a rule
    (96% quakes in chapter 1's straightbet verdicts, 23 of 24 in chapter 2's sample). It draws sheets of the
    chapter's own other events, and leaves the other chapters' entries untouched.
  - The rest (200 on chapter 2) goes to the Haiku stage. That needs a `review_lines.py events <section>` command (the
    kymograph sheets with the library references) and `decide` on event keys.
  - The verdicts are visual and plain: a zigzag of the whole picture, or not. Clips (a black-framed picture jittering
    20-50 frames) are rejected automatically from the line's `video` field.
- **Fog labels: automatic rule to validate, plus Haiku stage.**
  - Chapter 2: 39 of 41 labels were black screens with a card. Chapter 1's real episodes all had a level event (the
    darkening, `fx_level.py`).
  - A candidate rule: a fog label without a level event on the line or the one before is a black screen. Fit on
    chapter 1, validate on chapter 2 before use.
  - What the rule leaves goes to the Haiku stage as `bg` flags. That needs `review_lines.py` to accept a fog / no-fog
    decision, written to a chapter overlay that `fog_episodes.py` reads instead of its hand-listed tables.
- **Flash, white sweep, sound: automatic for measured classes, Haiku stage for the rest.**
  - The effect scan moves into the batch's effects stage (`fx_library.py scan --videos <chapter> --out
    fx_scan_chN.json`, a few minutes).
  - Automatic:
    - whole-panel flash02 (every region brightens by >= 30 grey levels): 24 of 24 in chapter 1, 2 of 2 in chapter 2;
    - white runs within 1 s of a scene card are title transitions (27 of 50 in chapter 2);
    - white runs on a battle screen are battle transitions.
  - The rest (on chapter 2: 4 magic_light, 1 minya, 1 on_fire, 2 unclear, 6 rejected) goes to the Haiku stage. That
    needs an `effects` sheet command and verdicts that name a library effect.
  - All three reviews must merge per chapter (`fx_review.py` rewrites its overlay today).
- **Starbursts: remove from the checklist.** flash01 and flash03 look alike, so a review cannot call them. Leave them
  uncalled until a client capture shows how to tell them apart.
- **`fog_states.py`, `review_commands.py`, merges: automatic.** They run after the reviews. The per-chapter merge
  (other chapters' entries kept as they were) goes into each tool, as X4 did for voices and commands.

### 6-7. Audio, variants

- **Remove.** Music stops and gaps read the くりあ recordings only, so they do nothing for a straightbet-only chapter.
  The variant groups are already a stage.

### 8. Viewer locks

- **The checks: automatic** (step 1's report).
- **The fixes: keep manual.** Each was a lost route choice, a swapped target, a scene tag or a route end. These need
  `choices`, `links` and `scene_tags` overrides, read off the frames by a stronger model.
- **Shown cards after a background change: Haiku stage.** When a fog or background fix turns a line black, the
  speaker fallback can pick a card the frame does not show (2063 / 2911 got the child model). The lines whose
  background the pass changed go on the reviewer's flag list as `cast` flags.

### 9. Check, lock, commit

- **Automatic:** the second apply (no change), `check_structure.py`, and `diff_fields.py` against the publish
  backup. The final stage runs part of this today.
- **Keep manual:** extending `LOCKED` and the commit. That decision stays with a person.

## What the Haiku stage would then do per chapter, in one pass per section

1. Read the script (`script`), flag what looks wrong (as now).
2. Check the pre-filled flags, which come from the pipeline rather than its own reading:
   - text lines held for review (`tail_del_other`, `weak_evidence`) with their proposed text;
   - lines whose background a review turned black, as `cast` flags;
   - fog labels the rule left, as `bg` flags;
   - quake and effect events the bands left, through the new `events` / `effects` sheets.
3. `shots`, decide, fix, `export`. A stronger model applies the export as overrides and relocks.

## Order of work, if approved

1. **Per-chapter merges** in `fog_episodes.py`, `detect_quake.py review`, `fx_review.py` and `review_commands.py`.
   This is the risk that showed up as a lock stop.
2. **Automatic pieces:**
   - the text merge;
   - the effect scan in the effects stage;
   - the quake band;
   - flash02 whole-panel, title and battle rules;
   - the final-stage report (structure, dead ends, progression, wrong-section detector).
3. **Build rule** for route ends before a reload. Validate on chapters 0-2, then rebuild and relock with the diff.
4. **`review_lines.py`:** pre-filled flags, `events` and `effects` sheets with their decisions, the fog decision.
5. **The fog rule**: fit on chapter 1, validate on chapter 2.
6. **Rewrite the X4 checklist** to what is left manual.

## Done (2026-11-22)

All six steps are in. What came out differently from the plan:

- **Battle white runs** got no rule: 3 cases in chapter 2 are too few to fit one. They go to the Haiku stage
  (`effects`, verdict `battle`).
- **Wrong-section detector** went into `chapter_report.py` (the final stage's report), not into `check_structure.py`:
  it needs the playlist titles, which the structure check does not read.
- **Build rule**: the reloaded choice joins its first showing, and the line before it ends. On chapters 0-2 it found
  a seventh case, 1029 (本編 ran into IF：フェルト), fixed by overrides and relocked. Chapters 0-2 were not rebuilt:
  their earlier cases already have overrides, and a rebuild would renumber locked lines.
- **Fog rule**: dropped. It fails on chapter 1 (1025, 1026 have no level event) and cannot be validated on chapter 2.
  Fog labels go to the Haiku stage as decisions (`fog_review.json`).
- **Cast flags for lines a review turned black**: not pre-filled. No overlay records which lines' backgrounds a
  review changed, so there is nothing to flag from; the Haiku stage's script read covers it (the `cast` kind).
