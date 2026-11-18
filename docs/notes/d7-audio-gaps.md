# D7 gaps: unplaced voice clips, the voice-pack skeleton, music mismatches (2026-11-18)

Follow-up to `docs/notes/d7-audio.md`. CPU only. Nothing here is applied: every result is a detection file under
`archive/detect/`, keyed by line key `(video, t)` from `_src`, plus a proposed apply rule at the end.

Inputs were a snapshot of `archive/rebuild/annotated` taken at the start (2026-11-18, the published D7 state), read
through `AUDIO_ANN`, so another session's writes could not change the measurements halfway.

## Tools

| Script | What | Output |
| --- | --- | --- |
| `voice_skeleton.py` | Clip numbering per scene group; script order of the lines; full-voicing counts; for each unplaced clip, the lines its placed neighbours in the sequence bound | `archive/detect/voice_skeleton.json` |
| `score_voice_gaps.py cache` | Per straightbet recording: the mix residual without any D7 voice overlay (cues and grunts left in) and the placed story-voice layer, as dB float16 (35 recordings, 4 min) | `archive/audio_cache/resid_sb/` (git-ignored) |
| `score_voice_gaps.py validate` | Fingerprint-placed clips up to 1.5 s, put back into the residual, searched on their own line and 12 decoy lines each | `archive/detect/voice_gap_validation.json` |
| `score_voice_gaps.py score` / `decide` | Every unplaced clip at the line starts of its candidate lines; the decision | `archive/detect/voice_gap_scores.json`, `archive/detect/voice_gaps.json` |
| `music_gaps.py` | For every くりあ line span: the mixer's music against every BGM track at every position; failing spans grouped into runs with a verdict | `archive/detect/music_gaps.json` |
| `estimate_audio_gaps.py` | Before/after mixes of the recordings that show a changed line, on scratch copies of the annotated lines | scratch (`estimate.json`) |

## Script order

The annotated files keep choice branches at the end of the file (1001: line 15 -> [16, 106], 106 -> 17), so file
order is not the order the voice sequence runs in. `voice_skeleton.script_order` walks the transition graph so each
option's lines come before the line where the options rejoin, option 0 first. In file order 44 of 978 consecutive
placed clip pairs were inverted and a group's span ran to the end of the file; in script order 9 of 995 are
inverted (choice options placed in the other order, or a line shown twice in a retry loop: 1029 shows line 66 at
449.7 s and again at 486.2 s).

## Clip names

1,189 clips in the 29 chapter 1 packs (chapter 0 has none), 61 scene groups (route + EESS). Tails are EESS + a
two-digit place, with 39 irregular names:

- EE + place: 1012 `ott_0202`-`ott_0224` (23 clips; placed, they continue `ott_020301` in script order);
- EESS + one digit: 1048 `ram_04081`-`04089`, 1010 `jul_01018` (two clips), 1003 `cru_01021`-`01024`;
- EESS alone: 1003 `cru_0102` (placed after `010224`);
- a `_1`/`_2` suffix: 1010 `julius_jul_020501_1/_2`, 1048 `subaru_ram_040810_1/_2` (two takes or two lines on
  one place). The D7 parser skipped these four, so the unplaced count is 118, not 114.

Numbering inside the packs: 52 of 59 regular groups are contiguous from 1. The others miss 15 numbers in all
(1002 `wil0203` #1; 1010 `jul0101` #1-5, 10, 11, 17, 18; 1013 `ott0305` #3; 1026 `wil0207` #8; 1045 `hon0418`
#1-2; 1045 `jul0406` #16). Those places have no file in any pack.

## Hypothesis 1: voiced scenes are fully voiced. Answer: no, but voiced stretches nearly are

Counted on lines by a group's speakers between the group's first and last placed clip, in script order:

| | Lines | With a story clip |
| --- | --- | --- |
| all 59 groups | 1,334 | 1,043 (78%) |

The unvoiced 291 split by what the numbering says about them:

| Where the unvoiced line sits | Lines | Meaning |
| --- | --- | --- |
| between two placed clips with consecutive places (n, n+1) | 216 | the script has no clip for it |
| in a numbering gap (unplaced clips lie between the placed neighbours) | 70 | one of those clips may be its voice |
| neighbours out of order | 5 | |

Consecutive placed pairs: 897; 878 (98%) have no unvoiced line of the group's speakers between them. The other 19
hold 198 lines: whole stretches without voice inside a voiced scene (1012 lines 19-80, 60 lines between
`ott_020102` and `ott_020103`; 1048, 38 lines between `elsa_040714` and `ram_040715`; 1043, 18 lines; 1049, 15).
12 of 59 groups have fewer clips in the pack than speaker lines in their span, so they cannot be fully voiced
whatever the placement.

Outside the groups' spans the story is not voiced at all: 4,607 spoken lines with a straightbet sighting lie
outside every voiced stretch, against 1,334 inside. Per section the voiced share of the span runs from 25% (1043)
and 26% (1012) to 100% (1001, 1004, 1013, 1015, 1020, 1024, 1025).

Check from the recordings: straightbet plays a voice cue (`vo_adv`) only where a line has no story voice (one
voice field; `IsFullVoice`). Of the 216 lines the numbering leaves without a clip, 207 have a straightbet
sighting, and 103 of them (50%) carry a cue heard at correlation >= 0.7 (68 at >= 0.8). The in-line null passes
0.8 about 1% of the time (D7 note). So those lines play a cue, not a story clip: the numbering is right that they
are unvoiced.

So the skeleton is usable as the user proposed, locally: inside a voiced stretch a numbering gap between two
placed clips names the lines the missing clips belong on. It does not say that every line is voiced.

## Hypothesis 2: lines without a voice always carry a grunt. Answer: no

- **Story grunts (`advs_` clips):** 118 clips are unplaced, against 291 unvoiced speaker lines inside voiced
  stretches and 4,607 outside them. The numbering gives 216 of the 291 no clip at all. So at most 70 + 5 lines
  could get one; grunts are individual lines of the script, not a default for unvoiced lines.
- **Voice cues (`vo_adv_<bank>` cues):** the generic sound an unvoiced line can carry. On straightbet sightings of
  spoken lines without a story voice (4,885 lines with a sighting; `barks.json`, best sighting):

| Cue heard at | Lines | Share |
| --- | --- | --- |
| >= 0.8 | 1,953 | 40% |
| >= 0.7 | 2,589 | 53% |

  Per speaker (>= 0.8, speakers with 20+ lines): 27% (julius) to 57% (ricardo), median 39%; subaru 39% of 1,885,
  felt 50% of 603, elsa 34% of 401, emilia 39% of 371. Per section (20+ lines): 18% (1043) to 61% (1027), median
  41%. No speaker or section is near 100%. The detection misses some cues (under music, short lines), so 40-53% is
  a lower bound, but the spread across speakers and sections, all well below 100%, says many unvoiced lines carry
  no sound at all.

## Placing the unplaced clips

### Candidates from the skeleton

For each unplaced clip: its nearest placed neighbours in its group's sequence bound a stretch of lines in script
order; candidates are the lines strictly inside it without a story clip and with a straightbet sighting (voices
on). Counts of candidate lines by the clip's speaker: 1 for 54 clips, 2-3 for 5, 4+ for 9, none for 50.

### Scoring (score on the line, not on the stretch)

D7's `locate_grunts.py` searched every frame of the stretch, so short clips drowned in the multiple-comparison
null. Here a clip is correlated (clamped log-mel, -40 dB) with the residual only for starts -0.4..+1.2 s around
each candidate line's first sighting, in every straightbet recording that shows it; z against the clip at 300
random places of that recording. The speaker's voice cues are correlated on the same window: one voice field
per line, and the cue sheet holds similar sounds from the same actor (D7's cue detector found some grunts as
cues).

A hearing: z >= 4 and the clip's correlation beats the best cue's by 0.05. With more than 10 candidate lines:
z >= 5 and 0.10.

Validation (`voice_gap_validation.json`): 47 fingerprint-placed clips up to 1.5 s, put back into the residual,
each scored on its own line and 12 unvoiced decoy lines of its section:

| | Own line found (recall) | Decoy lines passing |
| --- | --- | --- |
| half A (21 clips, by name hash) | 0.905 | 0 of 846 |
| half B (26 clips) | 0.923 | 0 of 1,022 |
| clip-level, both halves | 43 right, 0 wrong, 4 missed | |

Without the cue rule (z >= 4 alone) decoys pass 0.9% of the time; with it, 1 of 1,868 at z >= 3. The validation
clips are louder than the unplaced ones (the fingerprints heard them), so the short unplaced clips were also
scored on 20 decoy lines each, outside their own stretch: 0 of 500 decoys pass for clips under 0.4 s, 0 of 662
for 0.4-0.8 s. Recall cannot be measured for them; precision holds.

Cross-check on D7's 22 residual-placed grunts (`voice_grunts.json`): 17 pass the line-start rule on their own
line. 5 are heard (z 4.6-6.9) but a cue matches about as well: `elsa_001ram_040521` (0.836 vs 0.787),
`elsa_001jul_040605` (0.757 vs 0.722), `emilia_001hon_021077` (0.741 vs 0.755), `ram_001ram_020710` (0.648 vs
0.656), and `ram_001ram_020701`, where the cue wins (0.763 vs 0.856). That last one may be a cue line rather than
a grunt line. They stay as published; they are listed for review.

### Result (`archive/detect/voice_gaps.json`)

| Decision | Clips |
| --- | --- |
| placed, high (z >= 5, beats the cue by >= 0.1) | 10 |
| placed, medium | 17 |
| cue explains it as well | 7 |
| too short to hear (sequence only) | 38 |
| line missing (D9) | 46 |
| **total** | **118** |

Placed (27): for example `subaru_001ram_040810_1` / `_2` on 1048 lines 287 and 288 (z 11.8, 7.2: the two takes are
two lines), `emilia_001fel_010205` あの子は… on 1005 line 209 (z 7.4), `subaru_001hon_021033` (a 2.8 s scream
Whisper wrote as くうう…solu) on 1029 line 66 うおおおおおおお！！ (z 7.8; the fingerprints heard it at 449.9 s, when
line 66 is first shown, and `apply_voices.py` dropped it on its text), `ton_001hon_010217` 盗んだもの? on 1014 line
41 (z 5.5), `julius_001jul_020501_2` 下がれ! on 1025 line 68 (z 6.1 among 61 candidates). 12 of the 27 lines carry a
published cue now; the clip replaces it in the newer client (see the apply rule).

The rest, with their reason in `why` / `detail`:

- **Cue explains it as well (7):** heard at z 4.0-6.0 on a candidate line, but a cue of the speaker's bank matches
  the same window as well (`wilhelm_001cru_010303` ふんっ! 0.982 against `advk_wilhelm_kougeki03` 0.981, the cue
  published on that line). The recordings cannot tell a grunt from its cue there.
- **Too short to hear (38):** not heard at the line starts of their candidate lines (median 0.67 s). 28 have
  exactly one candidate line by their speaker: sequence-only candidates, listed in `sequence_only`, not proposed.
- **Line missing (46), input for D9:**
  - 29 have no unvoiced line between their placed neighbours: the neighbours sit on adjacent lines, so the clip's
    own line is not in the build. 16 of them were heard by D7's stretch search, with a time (`heard`).
  - 13 are sentence-length clips (Whisper text of six distinct characters, from a clip of 1 s or more) whose words
    match no candidate line and which are not heard there: 1029's death scene (死ぬ、死んだのか…, ゆっくりと冷たく…,
    7 clips on narration line 87), 1043 `reinhard_041411` / `041413`, 1014 `emilia_010215` / `chin_010214` /
    `pack_010301`.
  - 4 have candidates spoken only by other characters and are not heard on them.

Of D7's 10 "heard, no matching line" clips, 8 stay "line missing", `subaru_001hon_021033` is now placed, and
`subaru_001hon_021039` had been placed since.

Duplicated lines found on the way (for D1/D9, not changed here): the build holds some lines twice, once per source
with different OCR: 1029 lines 82 / 272 (ぁぅ……うぁ…… / あう……つあ……), 1009 lines 101 / 102 (どめこと / どゆこと). The
くりあ copy has no straightbet sighting, so the voice sits on the other copy.

## Music

`music_gaps.py` takes every judged span of the eight くりあ recordings (voices off, so music dominates). For an
8 s window from 1 s before the span it computes:

- the mixer's music layer on the published data (track and position as the data predicts);
- the data's track at its best position, the track the fingerprints heard there (`bgm_music.json`), and for
  failing spans every one of the 65 tracks at every position (FFT cross-correlation, looped at `loops.json`).

Failing spans are grouped into runs (one data track; one passing span does not split a run). Each run gets a
verdict that needs two witnesses: the spectra and the fingerprints for another track, or the same implied start
on two spans for another position.

How much the free search can be trusted: on passing spans the data's track fits (model or free correlation
>= 0.6) on 75% of 1,247. On the other 25% cues and effects on top keep an 8 s window below 0.6. Single-window
"best track" answers are not evidence: generic tracks (`sim_title`, which is the same file as `only07_reloaded`,
`every05`, `heartwarm05`) win quiet windows at 0.6-0.88. That is why every verdict below needs two witnesses.

The 252 failing くりあ spans:

| Verdict | Spans | What it is |
| --- | --- | --- |
| another track plays (spectra and fingerprints agree) | 13 | wrong `bg_music` in the data, all from one apply rule (below) |
| the data's track at another position | 47 | mostly single spans with weak fits (0.42-0.7); consistent over 2+ spans in 6 runs |
| no track heard while the data plays one | 56 | 45 of them fuon01 (below) |
| music fits; the failure is something else | 7 | |
| unclear | 129 | 53 mix louder, 39 recording louder, 39 partly; effects, cues and interface sounds, the D7 clusters |

### Wrong tracks: one rule in `apply_bgm`

All 13 spans come from `apply_detections.apply_bgm`. It walks each recording's lines in time order, originals
first, and records a line's music *change* the first time a recording shows one. A recording that shows the
same line with the track continuing records nothing. So an original's "no change here" can't veto a change
that straightbet (tapped through at x5, replaying every choice) hears on the same line:

| Line | Data now | Original shows | Straightbet |
| --- | --- | --- | --- |
| 1002/320 | fuon01 | 05 @1099.3: comical02 continues (to 1117.8, fingerprints and spectra 0.86-0.92) | sb_67a3 @485: fuon01 |
| 1002/219 | fuon01 | 08 @535.3: comical02 continues | sb_67a3 @1485: fuon01 |
| 1019/25 | every03 | 03 @139.8: comical01 continues (0.89) | sb_W-_p @120: every03 |
| 1019/84 | every02 | 03 @511.5: every01 continues (0.83); every02 starts at 1019/87 | sb_W-_p @458: every02 |
| 1002/313 | comical02 | 05 @1045.3: still stopped; comical02 starts at 314, which has it too | sb_67a3 @419.7 |
| 1014/57 | btl_adv_win01 | 02 @835.0: battle01 continues | |
| 1014/66 | stopbgm | 02 @896.7: every02 continues; the stop belongs on 67 | |

`music_fixes.py` finds these by rule. It drops the change where an original shows the line with its state
unchanged and different from the new one, and moves it to the first later line that the straightbet recording
hears it on and no original contradicts (1002/219 -> 338, 1002/320 -> 323, 1014/66 -> 67). That is 7 drops and
3 moves (`archive/detect/music_fixes.json`).

The 04 run at 8.3 s (1010/1, every02) is not data. The track started 9 s before the recording's first frame, and
the mixer's reset search looks only 5 s back.

### A new section restarts its track

Two section starts in the くりあ recordings name the track that is already playing: 05 1002/1 at 593.8 s
(fuon01) and 06 1029/1 at 454.2 s (fuon02). In both, the recording restarts the track from position 0, and the
fingerprints call both "fresh" (05 593.5 s, 06 454.2 s; free correlation 0.94 and 0.96 at the restart).
`audio_mix.timeline` keeps a track running when the next `bg_music` names it again. In 05 the model is then
94 s off for the next 100 s. Jumps inside a section (01's replays of section 1) continue the track instead. So a
new section, not a repeated name, restarts it. The client's `Sound.Player.PlayBGM` is still unread (S1 open item
7), so this is a reading of two recordings, not of the code.

### fuon01

fuon01 is the one track the mixer never fits:

| | Spans | Pass | Model correlation (median) | Fingerprints agree |
| --- | --- | --- | --- | --- |
| fuon01 | 104 | 30% | 0.03 | 47% |
| every other track (18) | 3-273 each | 72-100% | 0.47-0.96 | 62-97% |

Where the fingerprints hear it, its position is right: 05 restarts it at 593.5 s, and the start stays
consistent to 85 s into the track. But after the first ~15 s the recording correlates only 0.2-0.5 with it.
The recording there is 3-10 dB under the raw track, near the shared music gain (-10.9 dB), so this is not a
per-cue volume like every05's. fuon01 is a quiet drone, and in these stretches it plays under crowd loops
(1002/4 `crowd01_loop`), cues and effects. The 45 "no track heard" spans on fuon01 are mostly this, not a stop.

The other 11 "no track heard" spans include three runs where neither the fingerprints nor the spectra hear any
track (05 1009/93 from 510 s, 08 1025/145 from 1342 s, 03 1019/133 from 817 s). Their quiet stretches are 3-6 dB
above the `bgm_quiet` stop level, so D7's stop rule did not stop them. `music_fixes.py` proposes a `stopbgm`
on each (4 candidates in all), tested below.


## Expected change in the residual pass rate

`estimate_audio_gaps.py` applies the proposals to scratch copies of the annotated lines and mixes both copies
with `audio_mix`, without touching the published files. The sample is fixed: every judged span of every
recording that shows a changed line, plus all eight くりあ recordings for the restart rule. Spans are compared by
key `(video, t)`.

| Proposal | くりあ spans passing | Straightbet spans passing (recordings touched) |
| --- | --- | --- |
| baseline (published D7 state) | 1,316 of 1,568 (83.9%) | 2,815 of 3,554 |
| voices only (27 clips) | unchanged (voices off) | +5 (changed-line spans 19 -> 25 of 28; two others move about 0.4 dB across the line) |
| music data only (7 drops, 3 moves, 4 stops) | +33 in the 5 recordings touched | -6 |
| all, with the section-restart rule | **1,349 of 1,568 (86.0%)** | 2,815 (unchanged net) |

Where the +33 くりあ spans come from:

- **Dropping contradicted changes: +16, none lost.** 03 1019/21-27 and 84-86 (+10), 05 1002/320-322 (+3), 08
  1002/219-221 (+3). Failing spans of 5-12 dB come down to 0.1-1.5 dB.
- **The 4 stops: +17 net (22 gained, 5 lost).** 03 1019/133-141 (+5), 05 1009/93-99 (+7), 08 1025/143-153
  (+3), and 05 1002/3-12 (+7, -1). In 05 the stop has fuon01 start again at 1002/1, the restart the recording
  plays. 1002/4 (the `crowd01_loop` start) and 1002/255-256 get worse, as do 05 1009/69-70, before any change
  (the fitted gains move).
- **The section-restart rule: 0 more.** In 05 the stop already restarts the track. In 06 the restart at 1029/1
  is right, but no span changes side.

Straightbet loses 6 spans to the music changes: there the data now follows the originals, not what straightbet
heard on its own path (sb_W-_p 1019 -3, sb_5fbY 1009 -2, sb_voYB 1025 -1). The voice placements win back 5.

So everything proposed here moves the くりあ criterion from 83.9% to about 86.0%, against the 95% needed. Of the
219 spans still failing, music is involved in at most about 90 (before the fixes: fuon01 under ambience 45, single-span
position misfits 47). The rest is effects, cues and interface sounds, the D7 clusters. Voices cannot help the criterion: the
くりあ recordings play no story voice.

## Proposed apply rule (not applied)

For the session that owns `apply_detections.py`, `audio_mix.py` and the viewer. Order of confidence:

1. **Voices: place the 27 clips of `voice_gaps.json` `placed`** (10 high, 17 medium; precision on blind
   validation 43 right, 0 wrong). Use the D7 grunt path in `apply_voice_overlays`:
   - key each entry by its line key `key` (`_src.video`, `_src.t`), check `sec` and `sid`, and set
     `voice = clip`;
   - tag `_src.voice_overlay = {how: 'residual', src: 'voice_gaps', z, corr, cue_corr}` and keep `voice_pre`.
     `audio_mix.PRE_OVERLAY` then hides them from the detectors as it hides D7's grunts;
   - 12 of these lines carry a published cue. As with the 81 story-voiced lines D7 found, move the cue to the
     overlay's `older_client` (kept, not applied). The newer client plays the story clip (`IsFullVoice`), and
     the くりあ mix still finds the cue in `voice_cues.json`.

   Medium-only would be 17; high-only 10. The 38 "too short to hear" clips have sequence-only candidates (28
   with exactly one line). Leave them unplaced: nothing in the recordings confirms them.
2. **Music data: fix `apply_bgm`, not the lines.** The 7 instances are one class, so change the rule rather than
   writing overrides (the >5 rule). The change: a line an original recording shows with the music state it had
   at its previous sighting records "no change". That observation outranks a straightbet change on the same
   line, and the straightbet change moves to the first later line, in that straightbet recording's order, that
   no original shows with another state. `music_fixes.py` implements the same check outside the apply step;
   after the change it should report nothing. Expected result now: 1002/219, 313, 320, 1014/57, 1019/25, 84
   lose their change; 1002/323 and 338 get fuon01; the stop on 1014/66 moves to 67.
3. **Playback: a section's first line restarts its `bg_music` from 0, even when that track is playing**
   (mixer `timeline`; check the viewer's player). Read from two recordings. It moves no span in the estimate (05's
   restart already follows from the stop), so it is about correctness, not the criterion. Confirm in
   `Sound.Player.PlayBGM` (S1 item 7) before relying on it beyond the mixer.
4. **Stops: apply the 4 `stopbgm` lines of `music_fixes.json` as a separate step (medium confidence).** They gain
   +17 くりあ spans net, 22 up and 5 down. They rest on the absence of any track in both the fingerprints and the
   spectra over 2-3+ spans, not on silence: the stretches are 3-6 dB above D7's stop level, under ambience. As a
   rule for `music_stops.py`: a quiet stretch where neither witness hears a track for 2+ spans counts as stopped.
5. **For D9:** the 46 "line missing" clips of `voice_gaps.json` (16 with the time they are heard), and the
   duplicated lines above.
6. **For review:** the 5 D7 grunts a cue matches as well (`ram_001ram_020701`, where the cue wins, first).

## Applied (2026-11-18)

Rules 1, 2 and 4 are in `apply_detections.py`; rule 3 (a section's first line restarts its track) is playback and is
not data, so it waits for the client check.

- **Voices** (`apply_voice_overlays`, `gaps`): the 27 clips of `voice_gaps.json` `placed`, keyed by a sighting's
  `(video, t)`, go on before the cues, tagged `voice_overlay = {how: residual, src: voice_gaps, z, corr, cue_corr,
  confidence}`. On the 12 lines that carried a cue, the cue is kept in the overlay as `older_client` and not applied.
- **Music** (`apply_bgm`): after the walk, an original recording that shows a line with the state of its previous
  sighting, a state other than the new one, vetoes the change; the change moves to the first later line in the
  straightbet recording's order that no original contradicts and that has no change of its own
  (`_src.music_moved_from`).
- **Stops**: the `music_fixes.json` stops whose reason is "no track heard" (1019/133, 1009/93, 1025/145) become
  `stopbgm` where the line has no change of its own (`_src.music_stop_from`). The fourth stop (1014/67) is the
  moved one.

Scratch apply: 7 vetoed, 3 moved (1002/323 and 338, 1014/67), 3 stops added, 27 clips placed, 12 cues kept as
`older_client`. `music_fixes.py --no-stops` on the result reports nothing.
