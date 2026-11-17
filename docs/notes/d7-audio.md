# D7 audio: timeline mixer, residual, voice cues, grunts, effects, `quote_voice` (2026-11-17, continued 2026-11-18)

Work package D7 of `docs/completion-plan.md` (section 4.6). CPU only. Every result is an overlay under
`archive/detect/`, applied to `archive/scenario` by `apply_detections.py` on 2026-11-17 (see "Applied").

## Tools

| Script | What | Output |
| --- | --- | --- |
| `audio_cache.py` | Decode-once cache: every recording and every source (BGM, effects, story voices, voice cues, anime clips) as a 64-band log-mel spectrogram, 22.05 kHz, 86 frames/s, float16. 12.6 h of recordings in 401 MB; about 3 minutes for everything | `archive/audio_cache/` (git-ignored) |
| `audio_mix.py` | Timeline mixer: the audio the data predicts for one recording at its own line times, fitted (start-time search per source, gains), and the residual per line span | `archive/detect/audio_residual.json` |
| `audio_report.py` | Pass/fail per line span, failure clusters, the plan's criterion; `control` runs the wrong-track control | `archive/detect/audio_residual_summary.json` |
| `detect_barks.py` | Voice cues (`vo_adv_*` banks) on spoken lines; `decide` makes the line overlay | `archive/detect/barks.json`, `archive/detect/voice_cues.json` |
| `locate_grunts.py` | Unplaced story clips searched on the residual between their sequence neighbours; `validate` measures precision | `archive/detect/voice_grunts.json` |
| `detect_sfx_residual.py` | Effects on the residual of a mix without effects: at line starts, and `scan` anywhere | `archive/detect/sfx_residual.json`, `archive/detect/sfx_scan.json` |

Mixing happens in the power domain of the cached spectrograms (independent sources add in power). Per
recording the fit is:

- **Music:** each `bg_music` instance is aligned on up to 40 s of the recording. Two hypotheses are
  scored by correlation of clamped log spectra: the track starts within -5..+3 s of its line, or it
  resumes at any position (`Sound.Player.Play` has `reset = False`). Loop points come from
  `viewer/public/bgm/loops.json`, with 1 s crossfades in and out (`CrossFade` / `StopBGM` default).
- **Story voices and cues:** each starts 0.2 s after its line, searched -0.3..+0.8 s, and is cut at
  the next line.
- **Effects:** each starts at its line, searched -0.4..+1 s. A `*_loop` effect runs until `stopse`.
- **Anime clips:** each sits at its frame match.
- **Gains:** robust, not least squares. Unexplained sound on top pulled least-squares gains down by
  1.4-2x. One EQ curve per recording comes from music-only cells, then one scalar per source column
  (median ratio over the cells it dominates).

The fitted gains are a check in themselves:

- Every correctly placed track in a recording gets the same gain: about 0.075 in くりあ, 0.013-0.03 in
  straightbet. That is one BGM volume setting.
- Story voices and voice cues get 0.42-0.47 in every recording: one voice volume.

The alignment search widths, clamp floor (-60 dB for alignment, -40 dB for matching) and gain rule
were set on 02 and 1014 (sb_UuABn8FUQds) and are used unchanged everywhere else.

## Voice cues: a data layer the server never had

The residual of the くりあ recordings peaks 0.26 s after almost every spoken line starts: a short
burst, 26 dB over the residual's baseline, decaying within a second. It shows on 64% of lines spoken
by a named character and 20% of narration lines (684 lines of 02, 05, 07). The same peak shows in the
straightbet recordings on spoken lines without a story voice.

It is the character's voice cue:

- The game ships 87 `vo_adv_<bank>` cue sheets (3,404 cues, `advg_<bank>_<emotion>` and
  `advk_<bank>_<word>`: aiduchi, gimon, odoroki, warai, ...). They are decoded by vgmstream into
  `archive/voice/vo_adv/<bank>/`.
- The client plays them from the line's own `voice` field. `UIController.ShowTextPanel` calls
  `IsFullVoice(scenario)`. Without `advs_` the value goes to `PlayNormalVoice(scenario)`, which passes
  `scenario+0x70` (`voice`) to `ADVUtil.PlayVoiceFromScript`. `GetCueSheetName` takes the second `_`
  part, so `advg_subaru_gimon` plays from `vo_adv_subaru`.
- The server data names none: all 7,040 of its voices, in all 21 chapters, are `advs_` clips.

Detection (`detect_barks.py`):

- Each spoken line's speaker maps to a bank: by the story voices placed on that speaker's lines, else
  by the card family. That covers 96% of spoken lines.
- Every cue of the bank is correlated with the residual (recording minus music, effects, story voices
  and anime clips) at -0.15..+0.8 s from the line's first sighting. That is a first pass on 0.46 s,
  then the top five rescored on 1.3 s.
- On 05, the speaker's own bank beats a random other bank on 77% of lines (median best correlation
  0.67 against 0.48). The best matches reach 0.93-0.97, with lags of 0.1-0.4 s, like story voices.

Check: the same line seen in two recordings, by an independent detection each time.

| Both sightings correlate at | くりあ vs straightbet: same cue | straightbet vs straightbet: same cue |
| --- | --- | --- |
| >= 0.7 | 86% of 384 pairs | 93% of 177 |
| >= 0.8 | 89% of 213 | 97% of 120 |
| >= 0.85 | 93% of 111 | 100% of 71 |
| >= 0.9 | 98% of 43 | 100% of 36 |

Picking at random within a bank agrees 8% of the time. The same search inside the line (1.6 s in,
where no cue starts) passes 0.8 in about 1% of searches.

So the cue is per-line data, and it is the same in the older (くりあ) and the newer (straightbet)
client.

Decision (`detect_barks.py decide`):

- A line gets its best sighting's cue at correlation >= 0.8, or >= 0.7 when another sighting picked
  the same cue at >= 0.7. That gives **2,091 lines** of the 5,418 spoken lines searched.
- 81 more lines have a story voice. Only the older くりあ client played a cue there; the newer one
  plays the story voice (`IsFullVoice`). These are kept in the overlay as `older_client` and not
  applied.

The remaining spoken lines either have no cue or one the recordings don't let us name. The cue stays
empty there.

## Story voice clips the fingerprints missed (grunts)

`locate_grunts.py` searches each unplaced clip on the straightbet residual between the lines of its
sequence neighbours:

- **Scoring:** correlation at every frame; z against the clip at 300 random places in that recording.
  A hearing counts at z >= 5 and correlation >= 0.55.
- **Line choice:** the line on screen, or one OCR first sees within 4 s. It must be inside the
  bounds, have no voice yet, and be spoken by the clip's speaker or by nobody named. A sentence-length
  transcript must also agree with the line (rapidfuzz >= 40).
- **Conflicts:** one clip per line, strongest first.

Validation (`locate_grunts.py validate`): fingerprint-placed clips up to 1.2 s long are taken out of
the mix and searched blind. 18 of 22 come back on their own line, 1 on a wrong line, 3 are missed:
precision 0.95. There are only 22 such clips, so the sample is small.

Result for the 136 clips `apply_voices.py` left unplaced: **22 placed**, every other one with a
reason (`voice_grunts.json`, field `why` / `detail`):

| Reason | Clips | What it means |
| --- | --- | --- |
| placed on the residual | 22 | e.g. うぎゃー on うぎゃあ！, あははは on ふふっ, ん? on ――？ |
| too short to hear | 69 | grunts and breaths (median 0.5 s) not distinguishable from the residual of their stretch (best z < 5); each has candidate lines |
| line missing | 43 | heard while a voiced line was on screen (20), on a line another character speaks (1), words matching no line there (1), or a sentence-length clip unheard with no line matching its words (e.g. 1029's death scene, 死ぬ、死んだのか...) or no unvoiced line between its neighbours: the clip's own line is not in the build. Input for D9 |
| not played | 2 | a line matches the clip's words, but the recordings do not play it there |

The 15 reply clips that `apply_voices.py` put in `quote_voice` are covered below.

## `quote_voice` (S1)

The client does not play it, and the server never sets it:

- **Client:** S1 found no reader in `ADVChoice*`, `ADVPlayer`, `UIController`, `View`.
- **Server:** the field is empty on all 322 options of the server data, in every chapter.
- **Recordings:** six straightbet recordings replay each choice both ways. None of the 15 reply clips
  is heard there: residual z 1.6-4.0, correlation 0.20-0.44, against z >= 5 at 0.6-0.9 for clips that
  play. The fingerprints don't hear them either (no hit for any of the 15).

So `quote_voice` stays empty everywhere. The voice actor recorded the replies, but the game never
plays them.

The published data currently carries those 15 clips in `quote_voice` (`apply_voices.py`). They should
be cleared and listed as "reply clip, never played".

## Sound effects on the residual: no better than the fingerprints (negative result)

Two searches ran on the residual of a mix *without* effects (music, story voices, cues and anime clips
removed). Both use clamped log-mel correlation, the method that works for cues and grunts:

- **At line starts** (`detect_sfx_residual.py`): the whole library at -0.25..+1.2 s, null 1.8 s into
  the line. Where both sightings correlate >= 0.8, recordings agree on the effect only 70% of the
  time, over just 10 pairs; at >= 0.7, 45% over 40. It re-finds 12-31 of the 344 published `se`
  lines.
- **Anywhere** (`detect_sfx_residual.py scan`, 27 min for 43 recordings): every effect against every
  frame, robust z over the recording's own correlation series. A (line, effect) hit on a line shown in
  two recordings recurs in the second only 2-5% of the time. It re-finds at most 48 of 245 lines.

Generic impact sounds (bump, slapping, thump, catch) correlate with almost any transient once music
and voices are gone. So log-mel correlation does not identify effects, and the existing detection
stays: landmark fingerprints plus spectral confirmation, 79% cross-source agreement.

The residual does say where the data's effects are wrong. Example: 02 652.8 s has `kick_hits01` in the
data, but the recording there is 100x off that effect and correlates 0.92 with `thump01`.

Left open: landmark fingerprints (`detect_sfx.py`) run on a residual *waveform*. That needs a
waveform-domain mix with phase, which this mixer does not keep.

## Residual report and the criterion: not met (83.9% of くりあ line spans)

How a span is judged (`audio_report.py`):

- **Measure:** the median |dB| difference between recording and mix over the span's 0.25 s x 4-band
  cells, both clamped at -30 dB (`mad_db`). A span passes at <= 4 dB; spans under 0.5 s are not
  judged.
- **Why not power shares:** the `excess` / `deficit` shares don't separate a right mix from a wrong
  one. Wrong-track medians are 0.54-0.84 against 0.37-0.40 for the data, because gains fitted by
  median leave half the cells under the mix by construction.
- **Threshold:** set on 02 and 05 with the wrong-track control (`audio_report.py control`: every music
  event swapped for another track), then checked on the other six.

With the final mixer:

| Recording | Data passes at 4 dB | Wrong tracks pass |
| --- | --- | --- |
| 01 | 83% | 12% |
| 02 | 79% | 13% |
| 05 | 77% | 18% |
| 07 | 79% | 24% |
| 08 | 76% | 21% |

Result over all recordings on the published data (`archive/detect/audio_residual_summary.json`, after
the D7 apply below):

| | Line spans | Pass |
| --- | --- | --- |
| くりあ (01-08) | 1,568 | **1,316 (83.9%)** |
| straightbet | 6,948 | 5,351 (77.0%) |

Per くりあ recording: 01 86%, 02 89%, 03 85%, 04 96%, 05 79%, 06 78%, 07 84%, 08 78%.

Mixer fixes that moved the くりあ share from 53.5% (all are about playback, not data):

1. **Effect gain fallback.** It was 1.0, which played effects 10-30x too loud where a recording has
   too few well-aligned effects. It is now the median of fitted gains: くりあ 0.12, straightbet 0.074.
2. **Loops end by the next scene card.** Every loop the data never stops goes silent before the next
   card in the recordings (07 crowd01_loop: data until 901 s, last heard 231 s, card 242 s). Whether
   the original data had a `stopse` there or the client stops loops on leaving a scene is open.
   Fixes 1 and 2 together: 74.7%.
3. **Per-track gain where the shape is confirmed.** A track with instance correlation >= 0.8 keeps
   its own gain. Across all recordings most tracks sit within 0.5 dB of the shared music gain, but
   comical03, every07 and only03 play about +10 dB and every05 -14 dB, though their decoded files are
   mastered like the rest: a per-cue volume in the BGM cue sheets, not read yet. Now 77.9%.
4. **Exact jump frames.** A position jump (re-anchor) is placed at the frame that fits best inside the
   chunk, not at the chunk boundary. Now 79.9%.

Data fixes, applied through `apply_detections.py` (straightbet held out: it moved the same way each
time):

5. **`stopse` on a line that also starts an effect** moves to the next line the recording shows. Before,
   the start dropped the stop and the loop never ended (07 crowd01_loop from 210 s to the section's end;
   the recording loses it at 231 s). Now 80.4%.
6. **`LOOP_GAP` 20 -> 45 s.** Hearings of a loop under music are sparse; at 20 s one loop became several
   runs, each with a `stopse` and a restart. Now 82.0% (straightbet 76.3%).
7. **Music stops** (`music_stops.py` -> `archive/detect/bgm_quiet.json`). A quiet stretch in
   `bgm_music.json` counts as stopped when `detect_bgm` called it silent, or when its median 3 s-window
   level is <= -4 dB (くりあ only). That gives 25 of 67 stretches, against `detect_bgm`'s 10.
   `apply_bgm` stops the music there. Now 83.2%.
8. **Effects after the typing are slot-2 commands** (`apply_se_slot2`). The client plays the `se` field
   at line setup (`SetupSE` in `InitScenario`) and `command[2]` when the typing ends. In the くりあ
   recordings the heard data effects split into two groups with nothing between: 21 start with the line
   (onset - 0.1 s x chars <= 0) and 43 come 0.6-7 s after the typing (median 2.0 s). In straightbet,
   effects that start the line come within 0.3 s of its start, and the others 0.9 s or later
   (36 pairs of lines both sources show). So an effect whose detector hit (`sfx_hits.json`) comes
   >= 0.5 s after the typing (くりあ) or >= 0.7 s after the line's start (straightbet only) moves to
   `command[2]` as `wait,<onset - typing><br>se,<cue>`. Straightbet-only lines get a 2.0 s wait, since
   speed mode skips waits. The move is merged with the slot-2 waits already there. 147 effects moved.
   The mixer times slot-2 `se` at typing end plus the waits for くりあ, and 2.0 s after the line's
   start for straightbet. Now 83.9% (straightbet 77.0%).

The prefabs play no sounds themselves (no `PlaySoundOnStart`; the only animation event is the cut-in's
empty `OnAnimationEvent`), so every effect sound is a scenario `se`.

The plan's bar is 95%, so the criterion is **not met**. The 252 failing くりあ spans:

| Cluster | Spans | What it is |
| --- | --- | --- |
| mix louder than the recording | 97 | Runs where the data's music is not what plays: 05 520-645 s fuon01 correlates 0.06 with the recording; 06 1095-1106 s and 08 298-319 s are 7-16 dB too loud. Also doubled loop starts (05 crowd01_loop at 610.7 and 611.2 s) and effects the recording lacks (02 652.8 s `kick_hits01`; the residual hears `thump01`) |
| partly unexplained | 73 | Short sounds on top of a right mix: effects, cues below the decision bar, interface sounds |
| recording louder than the mix | 71 | Sound the data does not have: fight lines without their effects, scene-start lines with a location caption |
| sound where the data plays no music | 10 | 06 0-56 s: a sound bed with no music in the data; source unknown |
| mix plays where the recording is silent | 1 | Music not stopped |

Music does not duck under voices. Median signed error is 0.0-0.2 dB for every mix of sources
(music alone, with effects, with cues, with story voices). Spans with a cue or story voice pass more
often than plain ones (くりあ 93% against 83%). Failures are spread thin, so no single mixer rule closes
the gap.

Things the mixer learned about playback rather than data:

- **Tracks resume or jump.** 04's every02 runs 12 s behind the model after 190 s, then follows the
  loop points exactly. 02's comical01 starts 2 s before its line and is digitally silent 59.5-99.5 s
  while its position keeps running (back in place at 120 s, correlation 0.95). The mixer re-anchors
  per 20 s chunk when the free fit reaches correlation 0.5 and beats continuing by 0.15
  (`reanchors` in the report).
- **Music level changes inside a recording.** 04's BGM drops about 20 dB from 290 s to 586 s with its
  shape intact. The music gain follows per 20 s chunk, bounded 0.01-3x the shared gain.
- **BGM starts are `reset` mostly.** Most instances align as "starts within -5..+3 s of its line".
  Some align better as resumed tracks (`mode: free`, e.g. 02 battle02 at 212 s at position 114 s). The
  client's `Sound.Player.Play(reset=False)` resume rule is still not read (S1 open item 7).

What would move the criterion further, roughly in order of span count:

1. **Music track runs** (data): stretches where the data's track does not correlate with the recording
   (05 520-645 s) need a track re-read from `detect_bgm`, or a stop.
2. **Missing effects on fight lines** (data). This needs a working effect detector on the residual: a
   waveform-domain mix for `detect_sfx.py`.
3. **Doubled or contradicted effects** (data): a loop started twice within a second, and effects the
   residual contradicts.
4. **Interface sounds** as a source class: the cue sheets `locked/skip/entry` that `ADVChoice` plays.
5. **Per-cue BGM volumes** read from the ACBs, to replace the per-track fitted gain.

## Applied (2026-11-17)

`apply_detections.py`, from `archive/scenario_build`. Backups: `archive/backup/annotated_before_d7`,
`scenario_before_d7`. `diff_fields.py` against the backup moved only `voice` (2,109), `command` (180),
`se` (164), `branch_list.quote_voice` (8) and `bg_music` (1). A second run changes nothing.
`check_structure`: hard errors unchanged at 2.

- **Voice cues** (`apply_voice_overlays`): 2,087 lines get `voice = vo_adv_<bank>,<cue>`, the form
  `ADVUtil.PlayVoiceFromScript` splits (sheet, cue). Elsa's `advg_elza_*` cues live in `vo_adv_elsa`,
  so the sheet can't be derived from the cue name. Four cue lines already had a voice and were left as
  they are.
- **Grunts:** the 22 placed clips go to their lines (keyed by a sighting's (video, t), checked against
  the scenario id).
- **`quote_voice`:** cleared everywhere; the build's value is kept in `_src.data_quote_voice`.
- `_src.voice_pre` / `_src.voice_overlay` keep the voice before the overlay. The detectors read those
  (`AUDIO_PRE_OVERLAY`), so they never find what they published.
- **Effects:** slot-2 moves, `stopse` relocation, `LOOP_GAP` and music stops, as above.
- **Viewer:** `convert_media.py cues` converts the 3,404 cue clips to `viewer/public/voice/<cue>.ogg`.
  `player.js` plays a cue's clip but treats the line as unvoiced for talk. In the client, a cue goes
  through `PlayNormalVoice` -> `ADVUtil.PlayLipMotion` -> `Live2D.Util.PlayLipMotion(text)` ->
  `PlayForText`, so the card mouths the text. Only `advs_` (`IsFullVoice`) lip-syncs to the voice.
  `motion_run.js` and `fidelity.js` test `/advs_/` the same way (commit 0050b68). Checked in the viewer:
  1001 lines 21-23 load their cue clips, with no console errors.
