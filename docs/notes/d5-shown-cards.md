# D5: `character` is the card on screen (2026-11-17)

## Why

The real client draws every `character` entry side by side (capture `s1002_r0`, findings "The client shows every
`character` entry at once"); both recordings show one card. The rebuilt casts were the server's plus the detected card:
4,453 of ch001's 6,699 lines listed 2–4 entries (3,613 two, 831 three, 9 four), which the game would draw as a crowd. The
viewer hid it because it drew `_src.card` or the speaker, never the list.

## Rule (`apply_shown_cards` in `apply_detections.py`)

Each line keeps at most one entry. It runs after the card step and before `apply_scene_outfits`, which then gives every
entry its scene's outfit. Clip lines are left alone: the client hides the cards for a movie. `_src.shown` names the
branch that decided the line, and `_src.data_character` / `data_motion` keep the old values. `motion` keeps the chosen
entry's motion, or nothing when the entry is new to the line.

| `_src.shown` | When | `character` |
| --- | --- | --- |
| `card` | a confident card reading (the card step has put its family in the cast) | that entry |
| (none) | a settled empty reading (`empty_settled`), or an empty cast without a mapped speaker | empty, as before |
| `picture` | an anime picture (`adv_pic_*`) and no card read over it | empty |
| `speaker` | otherwise, when the speaker label maps to a family (below) | that family's entry in the cast; if the cast lacks it, the section's most read outfit of the family (`<family>01` if never read) |
| `narration` | no speaker | empty |
| `carry` | a speaker label with no family (passers-by, groups) | the previous line's `character` (predecessor by transition, same scene first) |

"Otherwise" covers low-scoring readings, empty readings that are not settled (the card-switch hold), the flat-frame
nulls (a plain background, where the card can't be seen either way, since characters take the background's lighting)
and lines without a recording.

### Speaker label to family

There are two sources:
- `speaker_families`, the label's majority family over the clear-cut card readings;
- `tagged_speakers`, the viewer's map: the server data's own `talk_chara` speaker flags, then
  `archive/detect/speakers_learned.json`.

When they differ, the one the line's cast lists wins. `speaker_families` had a bug: a runner-up outfit of the same
character counted against the margin, so most of Emilia's readings (emilia01 and emilia02 tie) were dropped. That
mapped エミリア to Roswaal, 銀髪の少女 to Rom and サテラ to Subaru, and its near-tie rule in the card step pulled cards
toward them. With it fixed, 13 card readings change. Two new mappings rested on 2 readings each, トン to Wilhelm and
痩せぎすなチンピラ to Subaru, and the frames of the unread 痩せぎすなチンピラ lines show the thug; since F2 a label
needs `SPEAKER_MIN` = 3 clear-cut readings, so both fall back to the server flags.

The first version (speaker_families only, unmapped labels carry the previous card) failed in the compare. In 1013@3
and 1013@4 it carried Subaru or Otto onto 64 lines where the recording shows the speaker: Anastasia, whom only the
server flags name, and the burly man (rowdy01). On 銀髪の少女 lines it showed Rom where the recording shows Emilia.

Accuracy of the final mapping on read lines. The label map is learned on one half of the sections and tested on the
other; the server flags come from the server data.

| Speaker | Learned on odd, tested on even | Learned on even, tested on odd |
| --- | --- | --- |
| in the cast | 1,634 / 1,658 (98.6%) | 1,481 / 1,495 (99.1%) |
| not in the cast | 1,078 / 1,097 (98.3%) | 926 / 939 (98.6%) |
| unmapped | 0 / 10 | 0 / 16 |

## How the first rule was chosen

The test set is every line with a confident reading. The reading is hidden, each rule predicts the card family from
the line's original cast (`data_character`), and the prediction is checked against the reading. Fit is the
odd-numbered sections, validation the even ones.

| Line kind | Rule | fit | val |
| --- | --- | --- | --- |
| speaker in the cast (3,080 lines) | speaker | 94.0% | 93.8% |
| speaker not in the cast (1,102) | speaker | 69.2% | 79.2% |
| | previous card | 24.5% | 19.5% |
| | first cast entry | 7.1% | 6.7% |
| unmapped speaker (57) | previous card | 29% | 19% |
| | first cast entry | 50% | 5% |
| speaker, empty server cast (1,061) | speaker | 86% | 93% (the rest is mostly null readings) |
| narration with a cast (74 read) | empty | 68 of 74 | |

Narration in general reads empty: of 404 narration lines, 22 have a confident card, 68 a settled empty, and 260 an
unsettled empty. So narration without a confident card gets an empty screen. The unmapped-speaker rule is weak whichever
way it goes; in the final rule it decides 78 lines (most labels are mapped by the server flags).

## Applied

Final counts, after F2 (every run starts from `archive/scenario_build`, see `f2-f3-reproducible-publish.md`). Two runs
give the same files.

| Branch | Lines | Changed |
| --- | --- | --- |
| card | 5,239 | 3,750 |
| speaker | 897 | 849 (the speaker added where the cast lacked them, or one entry kept) |
| carry | 78 | 64 |
| narration | 59 | 59 (emptied) |
| picture | 12 | 12 (emptied) |

Every line now has 0 or 1 entries. `check_structure.py`: hard errors 2 (+2 known missing scenes), as before. Backups:
`archive/backup/d5_before_shown_cards/` (before D5) and `archive/backup/f2_before_build_source/` (before F2).

## Viewer

Rebuilt lines with `_src.shown` are drawn from `character`, the way the client draws it (`player.js`). Motions follow
the earlier rules: the detected act (now named on the line's outfit), the idle loop where detection saw it or where
the card changed, and on lines without a reading the data's motion. The card that comes back after a choice is the next
line's `character`. As a result the viewer now shows the scene-voted outfit (the D5 outfit rule) where it used to show
the per-line reading.

## Measured

Viewer against the recordings (`run.mjs compare`) on the 8 scenes with the most rule-decided changes: 1004@35,
1013@3/4/5, 1006@2, 1048@27, 1003@2 and 1026@27, 715 lines, mostly straightbet. Before is the old data with the old
viewer (`d5pre`); after is the final rule (`d5final`, before F2's speaker minimum). The scene check per line
class (`_src.shown`; "changed": `character` moved):

```
ALL                    before 230/715 μ0.553     after 234/715 μ0.568
ALL changed            before 207/657 μ0.549     after 210/657 μ0.567
card                   before 16/33 μ0.694       after 17/33 μ0.655
card changed           before 196/414 μ0.692     after 193/414 μ0.685
carry changed          before 0/30 μ0.224        after 0/30 μ0.242
narration changed      before 1/10 μ0.330        after 1/10 μ0.449
none                   before 6/22 μ0.464        after 6/22 μ0.461
none changed           before 1/6 μ0.335         after 1/6 μ0.327
picture changed        before 1/2 μ0.545         after 1/2 μ0.505
speaker                before 1/3 μ0.550         after 1/3 μ0.560
speaker changed        before 8/195 μ0.315       after 14/195 μ0.381
```

- **Speaker lines:** better. 銀髪の少女 now shows Emilia, not Rom, and Anastasia now shows where Subaru was carried.
- **Narration:** better (empty screens).
- **Card lines:** slightly down, 0.692 → 0.685. The viewer now draws the scene's voted outfit where it drew the
  per-line reading, which is what the client would show from the data. The per-line reading is, by construction, the
  best match for its own frame.
- **Absolute scores:** stay low on straightbet footage, because of its 1.11× framing (`v-baseline-triage.md`).

The first version of the rule carried the previous card for every label `speaker_families` did not map. It scored worse
on those lines (64 lines, 0.43 → 0.37). By my reading of the sheets (a candidate), the recording showed the speaker:
Anastasia, and the burly man in 1013. That led to the server-flag fallback and the speaker_families fix.



## Open

- Unmapped speakers (`carry`, 78 lines) are the weak branch.
- Some 銀髪の少女 lines in 1013 show an anime picture with several characters that the background step did not read as
  a picture; any single card there is wrong.
- Detecting a later frame on unsettled empty readings would decide those lines from the recording rather than by rule.
- Lines with an empty cast, no reading and an unmapped speaker stay empty.
- No golden set yet (F6): the precision figures above use the detector's confident readings as truth.
