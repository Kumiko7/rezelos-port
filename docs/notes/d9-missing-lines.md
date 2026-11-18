# D9: lines missing from the build (2026-11-18)

Start: 46 story clips the audio search marked "line missing" (`archive/detect/voice_gaps.json`): heard nowhere, with
their numbering neighbours on adjacent lines.

## What the clips were

- **18 are movie voice-over.** Their numbering span holds a movie line (`video: adv_movie_*`). Examples: 1029's death
  monologue, between 1029:85 and the fruit-shop card, is `adv_movie_10112` (33 s in both recordings, frames show the
  anime cut with subtitles); 1014's opening; Reinhard's arrival in 1043. The movies' subtitle data (`movie_subs.json`)
  has their text (「そこの奴ら――！」, 「だから潔く盗んだものを返して」, 「お前を救ってみせ―」, 「そう、ゆっくりと
  熱が失われて……」). Not missing lines.
- **The rest point at lines the build dropped.** Between the neighbours the recordings pause 2–6× the usual line time,
  and the frames show a line: 1048 「あ、あはは……」, 1045 「(その報酬が、彼女の名前と笑顔が一つ――)」, 1042
  「(ひょっとして、ロム爺の……)」 (`archive/detect/` frames in the session scratch; the OCR units have them).

## Why the build dropped them

`analysis/scripts/find_dropped_units.py` (new) lists every reading unit (`archive/ocr_units`) inside a recording's story
stretch that no published line has as a sighting, sorted into short / unnamed (menus, title and location cards, battle
screens, movie subtitles) / elsewhere (the text is published at another place) / missing (a known speaker tab, text
nowhere). Before: missing 93 after dropping empty bubbles read as 「MENU」.

Two causes in the build:

1. **`assemble.good_unit`** keeps a unit when 90% of its characters are Japanese. The OCR reads a thought line's
   brackets as ASCII `( )`, the dots of a closing `……` as `…….`, and a wave dash as `~`. On a short line those two or
   three characters took it under 0.9: 「(その報酬が 彼女の名前と笑顔が一つ―)」 0.895. They now count as Japanese
   punctuation. 117 units pass that did not; nearly all are real lines (Subaru's thoughts at each death in 1024–1029,
   「つ、強ぇ……」, location cards with 「(追憶郷)」, Pack's 「わ~、藪蛇だった~」).
2. **`build_sections.key`**, the text two recordings' readings are matched on, kept the same artefacts. A short line
   needs a ratio of 92, so the two recordings' readings of a line new to the build (「ら、む…….ッ」 / 「ら、む……ッ」,
   「これは……」 / 「これは……。」, 「(何も――)」 / 「(何も――」) became two parallel copies and an unlabelled fork: 9
   choices with empty labels appeared. `key` now drops `.`, brackets and a final 「。」 and reads `~` as 〜. This also
   merged older duplicates the same artefacts had kept apart (1009 lines 116–121 repeated 35–40; 1010 「だったら。」).

The current code reproduced `scenario_build` exactly before either change (checked first).

## Rebuild

Backup `archive/backup/d9_before/` (scenario_build, scenario, annotated, every `archive/detect/*.json`, overrides).
`build_sections.py` → `minor_choices.py` → `apply_voices.py` → `finalize_rebuild.py`, then the ids:

- `rekey_detections.py` for cards, faces, bg;
- `analysis/scripts/rekey_ids.py` (new) for every other file storing an id next to a section: voice_cues,
  voice_grunts, voice_gaps, choices_wiki, music_fixes, commands, slot2_waits, fog, `analysis/overrides/lines.json`;
- `rekey_line_overlays.py` for the fx review overlays.

No record anywhere lost its line. The override lookup now accepts any sighting of a line, not only its first.

Result (`diff_fields.py --renumbered` against the backup; `apply_detections.py --relock`):

- 91 new lines, 15 old lines merged into their duplicates (net +76; 6,699 → 6,775).
- `apply_voices.py` places 1,022 story clips (was 1,009); 121 unplaced (was 136). Among the newly placed are the
  clips of 「(……あ、死んだ)」 (1028, 1029), 「(いったい、何が、どうなって……)」, 「(ひょっとして、ロム爺の……)」,
  「あ、あはは……」, 「(その報酬が…)」. The new 1029 line also put Elsa's 「痛い？」 clip back on Elsa's line (it had
  Subaru's).
- On existing lines: character 5, motion 8, voice 3, command 5, bg_music 2, msg_text 1. The commands and music are
  effects following the new lines whose time they fall in (1009's door sound, 1028's crowd, 1016's stab now the new
  line's own `se`). The 5 characters are 1001's thug lines (below).
- `check_structure.py`: 2 hard errors, as before. Empty choice labels 42 → 38, choices without a reply 60 → 56,
  duplicate routes 69 → 67 and 103 → 100. Two applies identical. The chapter-1 lock was rewritten (`--relock`).

## Follow-up (2026-11-19)

The thug lines, the Latin/digit lines and the scene links are done (`docs/notes/manual-overrides.md`). The two
unrecorded scenes are deferred.

## Open (as of 2026-11-18)

- **1001's thug lines (チンピラたち, 02_ 237–404 s).** The build's carried server cast (`kadomon01 + subaru01`, stale)
  now resets at the new location card, so these lines show nobody instead of Subaru / Shion. The frames show the
  three thugs together (ton01, chin01, kan01), which the card step never read. Both are wrong; the right cast needs
  the client's slot order for three cards.
- **Lines with Latin letters or digits** stay dropped: 「怪しげなトリオって、どうせNPCモブなんだろ」 and
  「こいつらも他のNPCモブと同じ…」 (1001), 「聖金貨5000枚ってとこか？」, 「なんてはた迷惑なFOEだ……！」,
  「3人でしたけど……」. Letting them through needs a rule that keeps battle UI out.
- **The two unrecorded scenes** (1001 scene 20, 1026 scene 24): no recording has them; the plan's route is another
  recording (S0) or the voice-pack skeleton as a lower tier. Not started.
- `find_dropped_units.py` now lists 25 named units with no line (most are 「XX XX」 / 「N」 readings and choice
  labels) and 20 whose text is published elsewhere.
