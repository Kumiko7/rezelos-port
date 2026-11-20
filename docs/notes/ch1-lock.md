# Chapter 1 locked; outfits along the scene; hand corrections (2026-11-18)

Chapter 0–1 data is final from the detectors' side. From here on, what is wrong is corrected by hand in
`analysis/overrides/lines.json`, and the published chapter-1 files are guarded against accidental change. One rule was
fixed first: outfits flipping inside a scene (Emilia in her pink outfit in 1010, with her white one in the frames).

## Outfits flipped inside scenes

Before: 319 outfit changes inside scenes (`ch1_review.py`), mostly
- subaru01 ↔ subaru_petelgeuse01 (106): a near-twin with a red facial marking the recordings never show;
- emilia01 / 02 / pink01 / nemaki01 (139 for Emilia over 30 scenes);
- mimi01 ↔ mimi_after20y01, elsa01 ↔ elsa_after20y01, felt01 ↔ felt_beast01.

Cause: a scene's outfit was a vote, applied only when one outfit group held 75% of at least 4 confident lines.
Otherwise each line kept its own pick. And a line whose pick was in the winning group kept it too.

The frames (`archive/detect/outfit_sheet.png`, recording | pick | runner-up):
- petelgeuse, after20y: wrong; the renders are the base model's with small differences, winning by about 0.003.
- Emilia pink01 / nemaki01: wrong in all 7 sampled, and both renders of each line (pick and runner-up) were pink. The
  white emilia01 trailed by 0.01–0.03: with the top two only, the outfit shown could not even be seen in the data.
- felt_beast01 (cat ears): right in 1006/1007. That is the "hooded Felt" earlier notes said had no model.

## The new rule

- **Every outfit's score.** `detect.js` keeps the score of every outfit of the winner's family (`outfits` in
  `cards.json`). The re-run (17 min) gave the same card on all 6,699 lines; scores moved by up to 0.025 (62 lines by
  more than 0.005), render noise between runs.
- **Groups by complete linkage.** Two outfits are alike when they tie (within `OUTFIT_TIE`) on `TIE_GROUP` of the
  lines where either is best, now counted over every scored outfit. Groups join only when every pair across them is
  alike: single linkage chained anastasia_private01 (the knit hat, right in the frames) into anastasia01 through
  anastasia_dress01. Groups now: emilia01/02/pink01/nemaki03/mizugi01; subaru01/petelgeuse01; mimi01/after20y01;
  elsa01/after20y01; felt01/beast01; butler01/02; gown01/nude01/shirt01; and others outside chapter 1.
- **A path along the scene** (`outfit_path`). Along the scene's confident lines, a family is in one group at a time:
  - a line costs a group how far its best member trails the line's best outfit;
  - a group without the base model (`<family>01`) costs `OUTFIT_BIAS` (0.005) per line more;
  - changing group costs `OUTFIT_SWITCH` (0.1).
  Each run of lines in one group takes one outfit: the base if the group has it, else the member scoring best over
  the run. Lines without a reading take the outfit of the nearest reading before them.
- **Posed readings give no outfit evidence.** On a weak line the card step scores the best few candidates in their act
  poses, the rest standing. On such lines subaru_kenkibanka01, winter01 and shirt01 beat a subaru01 the frames showed by
  0.4–0.6, because subaru01 was never posed.
- **A run away from the base must earn it.** `OUTFIT_RUN_MIN` (2) readings that score both outfits, a mean lead over the
  base of at least `OUTFIT_TIE`, and the lead on 75% of them; else the run takes the base. This dropped:
  - one-line runs: rowdy02 ×3, shirt01 ×2, robe01, reinhard_formal01;
  - four subaru_tshirt01 runs carried through lines subaru01 won (mean lead −0.027 to −0.004);
  - wilhelm_weapon02 in 1002 (lead 0.034–0.036; the frames show wilhelm01).

Kept runs lead their base by 0.12–0.49 on every line (butler01, tshirt01, nomantle01, ferris_dress01, jersey01, gown01,
reinhard_formal01), except anastasia_private01 (1013, 0.044 on 19 of 20).

Checked on a contact sheet of every kind of change (`archive/detect/outfit_change.png`): right after the rule are
Emilia (white), Subaru (no marking), mimi/elsa base, tshirt, gown, nomantle, jersey, wilhelm01, shion01. Wrong before
the posed and run rules: kenkibanka01 (1042/1043), winter01 (1016:54), felt_newyear01 (1042:14), rowdy02 (1013:147),
anastasia01 (before complete linkage).

## Hand corrections

The guide to the overrides (format, recipes, checks, rebuilds, everything entered) is now `docs/notes/manual-overrides.md`.
As first entered here, `analysis/overrides/lines.json`, applied last by `apply_detections.py`:
- `scenes`: a family's outfit for a whole scene (section, `_src.scene`);
- `lines`: published fields of one line, keyed by its first sighting (`_src` video, t) with `scenario_id` as a check.
  A character set without a motion takes the line's act over to the new model.
- Every entry gives its reason; the value it replaced is kept in `_src.override`.

Entered so far:
- Felt in felt_beast01 through 1006 scenes 2–4 and 1007 scenes 1–3. The ears are in every frame looked at (1006:104,
  141, 211; 1007:3, 40, 50, 66, 150, 168, 178; `archive/detect/felt_sheet.png`), but they are a small part of the card,
  and the scores lean either way by 0.01–0.05.
- 1007:83, Reinhard: reinhard_formal01 (read as julius01 at 0.71; the speaker is 赤髪の騎士, between reinhard_formal01
  lines).

## The lock

`analysis/overrides/ch1_lock.json` holds a hash of each chapter 0–1 published file. `apply_detections.py` builds every
section, then checks the lock before writing anything. If a locked section would change, it stops, names the
sections, and writes nothing. After an intended change (a new override, a rule meant for every chapter), run it with
`--relock` and check the diff (`diff_fields.py`) shows only what was meant. Tested: with `OUTFIT_BIAS` 0.5 the apply
stopped on 10+ sections and the files were untouched.

The chapter-1 detection outputs (`cards.json`, `motions_d6.json`, …) are not re-run for chapter 1. A later chapter's
runs must keep chapter 1's entries (`files=` for the new sections, merged), or the lock will say so at the next apply.

## Applied

Backup `archive/backup/ch1_lock_before/` (published, annotated, the previous `cards.json`).
- Outfit changes inside scenes: 319 → 13 (6 are Elsa taking her mantle off; the rest Subaru between outfits at scene
  edges).
- `diff_fields.py` against the backup: character 535 lines, motion 277 (all renamed to the same act on the new outfit;
  none lost), and their `_src` keys. Nothing else moved.
- `check_structure.py`: 2 hard errors, as before. Two applies identical.

## Review lists for the manual pass

`analysis/scripts/ch1_review.py` writes `archive/detect/ch1_review.json`, each entry keyed by first sighting so it
goes straight into the overrides:

| List | Lines | What |
| --- | --- | --- |
| outfit_changes | 13 | a family's outfit changes inside a scene |
| blips | 33 | a character on exactly one line of its scene (27 from a card reading): rom01 ×7, felt01 ×4, thugs |
| unvoiced | 26 | a speaker line without voice where that speaker is voiced on 80% of the section's lines |
| unplaced_clips | 91 | voice clips the gap search could not place: line missing 46, too short to hear 38, the cue fits as well 7 |
| motion_conflict | 164 | confident motion sightings disagree; listed, left for now |

Motions below the lead (2,058 lines, the variant near-ties) are left as they are.

Still open from earlier notes: the bald thug of 1002:26 (read as wilhelm_weapon02; no model found), the dark-room
Subaru of 1025:69/85, 1004:29 (narration window).

## Manual pass (2026-11-18)

**Is every line voiced?** No (`docs/notes/d7-audio-gaps.md`, measured on the recordings):
- Story clips (`advs_`) cover voiced stretches only. Inside them, 78% of speaker lines have one, and the clip numbering
  shows most of the rest have no clip in the script. Outside them (4,607 spoken lines), there is no story voice.
- Generic cues (`vo_adv_<bank>`) are heard on 40–53% of the other lines; the rest are silent.

So a silent line is not by itself missing a voice; the clip numbering is the evidence. The first review list counted
cues as voices and was dropped.

**One-line characters** (33): 29 are right (the speaker is on the card). Four were wrong, by the frames
(`archive/detect/review_blips.png`):
- 1002:58: the big thug (ton01), not wilhelm01;
- 1004:29: nobody (narration over the fountain square), not typhon01;
- 1007:5: Felt with ears, not yubisaki_woman01;
- 1049:159: Felt, not subaru01.

**Outfit changes inside scenes** (13):
- Real: Elsa's mantle coming off (6), 1015:17 (gown to jacket), 1025:144 (tshirt to jacket), 1045:35 (Julius back in
  his own outfit).
- Wrong (`archive/detect/review_outfits.png`): Subaru's butler suit through 1018 scene 5 (the path dropped to subaru01
  on lines 80–90), and his tshirt through 1045 scene 54 (lines 21–26). Both are scene overrides.

**Unplaced story clips** (118 in the skeleton): each clip's speech reading against the text of the lines its numbering
slot allows (`archive/detect/voice_text_matches.json`). Placed when the reading matches one line clearly (ratio ≥ 0.6,
0.2 ahead of the next), the speaker is the clip's, and the line has no story clip. Six passed; two were artefacts (an
empty reading against a line of dashes, a one-character match). Four were placed:

| Line | Clip | Reading against text |
| --- | --- | --- |
| 1002:289 | advs_subaru_001hon_020302 | 0.67, replacing a generic cue |
| 1007:266 | advs_emilia_001fel_030907 | 1.0 |
| 1009:68 | advs_emilia_001hon_011306 | 1.0 |
| 1029:41 | advs_felt_001hon_021003 | 0.67 (避けろ / よけろ) |

The audio search had called three of them too short to hear.

The rest cannot be placed by a correction:
- 46 belong to lines missing from the build: the death sequence of 1029 (lines 57–63 of the script), Reinhard's arrival
  in 1043, the opening of 1014. That is D9 (missing lines).
- Most others are short grunts whose reading matches no text.
- Several are already placed by the gap rules (the skeleton predates them).

**Applied** (`--relock`, 8 sections changed): `diff_fields.py` against `archive/backup/ch1_lock_before/` gives
character 533, motion 275, voice 4, and nothing else. `check_structure.py`: 2 hard errors, as before. A plain apply
afterwards passes the lock with identical files.

**Left:**
- 29 one-line characters, all right;
- 9 outfit changes inside scenes, all real;
- 164 motion conflicts and 2,058 near-tie motions, left as they are;
- the D9 lines;
- the bald thug of 1002:26 (no model found).

## Motions only (2026-11-20)

`apply_detections.py --open-motions` opens the lock for the motion field alone: it stores each locked file's hash with
every line's `motion` blanked (`motions_only` in `ch1_lock.json`, `open: motions`), taken from the files as published
then. While open, an apply may change motions in locked sections and stops on any other change ("would change beyond
their motions", nothing written). `--relock` writes the new full hashes and closes it.

Used for redoing chapters 0-1's D6 motions after straightbet turned out to be x1 (docs/notes/d6-x1-faces.md): the
batch's chapters lane runs `chapter_pipeline.py motions01` once, before chapter 2 (state and logs in
`archive/detect/batch/ch01/`: backup, frame_store, motions, apply, final). Afterwards: read `final.log` (diff_fields:
only motion fields should have moved), then `apply_detections.py --relock`.

Tested on a copy of the lock: opening it leaves today's files as they are; a changed motion keeps the blanked hash, a
changed text breaks it.
