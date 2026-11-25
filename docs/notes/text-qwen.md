# Flagged text read by a local model; choice labels and replies compared too (2026-11-25)

The text comparator (`verify_text.py`) renders a line's text in the game's font and compares it with the recording. A line
it neither passes nor corrects used to wait for a review. Now a local vision model reads those lines, and only those.
A reading is a candidate: it is published only if the comparator passes it. The model does nothing else (card and face
questions were tried and are unreliable).

## What runs

1. `verify_choices.py run archive/detect/choice_verify_ch<N>.json --chapter N`: the comparator on every choice's labels and
   replies. Frames come from the OCR samples; panels `label_l`, `label_r`, `reply` in `verify_text.py`. `unread`: no
   recording shows it (a reply nobody picked).
2. `text_qwen.py run <text_verify.json>`: the `unresolved` lines, and the corrections held by their edit class.
3. `text_qwen.py choices <choice_verify.json>`: what the comparator settled by itself (`comparator`) goes through the same
   guards; what it did not pass is read.

Model: `qwen3.5:9b` (Q4) in Ollama, thinking off, one small question, a JSON string back; started if it does not run,
unloaded at the end. Up to four tries. After a failure the next question carries the failed reading, what the comparator
found wrong, and the reading drawn under the recording.

| Status | Meaning | Published |
| --- | --- | --- |
| fixed / comparator | the model's / the comparator's reading passes and no guard objects | yes |
| same, agree | the current text is the one seen | no change (agree stays flagged: the comparator does not pass it) |
| held | passes, but a guard blocks it (`why`) | no, flagged |
| failed | no reading passes; the tries are in the record | no, flagged |

Output: `archive/detect/text_qwen.json` (key `video|t`), `archive/detect/choice_text.json` (key `video|t|option|label or
reply`). A key decided for the same text is not read again. `report`, `sheet` show them.

## Guards

- `earn`: each edit must fit better than its own reversal, alone and together with the edit next to it (a transposition:
  ここどこ read ことここ). One that loses is put back; one that draws nearly the same is held. Without it a wrong character
  rode in with a large right edit (3041: 突如 read 突然).
- `settle`: near-identical glyphs (へ/ヘ, 一/ー) keep the data's one; a lone ― is doubled where that fits, else held.
- At least two frames and a margin of 0.3; a deleted tail seen in no frame; a new 、 or 。 with ink in the frame; the edit
  classes `dash` and `tail_del_other` held.
- An empty reply has no rival text: at least two frames must be explained by the reading alone.

## Publishing

`apply_detections.py`: `apply_text(text_qwen)` after `text_fix`, then `apply_choice_text`, both only while the build's text
is the one the reading was made against. Hand overrides come later and win. The lock is taken again by itself when only
texts moved (`texts` in `ch1_lock.json`), as it is for matcher changes.

`chapter_pipeline.py`: stage `textq`, after text, states, voices and reviews and before final. A finished chapter:
`chapter_pipeline.py retext <01|N>` once (backup, stage, apply, `check_structure.py`, `diff_fields.py`; `textq.done`).
`batch.sh` runs it for chapters 0-1, 2, 3, 4 in turn, then goes on with chapter 5, whose own pipeline has the stage.
To redo: delete `archive/detect/batch/ch<N>/textq.done` (and `retext_backup`).

## Measured

- Chapter 3 dialogue, 452 flagged: about 170 fixed. Where a review had set the text 29 of 30 agree (the other: ねぇ, ours
  right); 92 further real errors the review missed.
- Chapter 3 choices, 215 labels and replies: 53 fixed by the comparator, 2 by the model. Of 11 the review corrected, 9
  match and 2 are fuller.
- Chapter 1 dialogue, fresh: 934 flagged, 203 fixed, 310 agree, 88 held, 333 failed, 41.7 min. Ten suspicious ones and a
  random 24 looked at on frames: all right.
- Chapter 1 choices: 15 suspicious fixes looked at: 11 right. The 4 wrong (ことここ, ― for ―― twice, ヘ for へ) are what
  `settle` and the joint `earn` are for.

Story-channel captures (chapters 5-8): the labels hang 113 panel px lower and are judged on the original capture
(`Frame` in `verify_text.py`); the reply bubble uses the text's mapping. Sample from 22 captures (OCR text as it is, no
build yet): 46 of 55 verified (replies 18 of 19, right labels 27 of 31, left labels 1 of 5), 0 before. The left labels that
fail are short dark-on-light ones judged `ambiguous`; they go to the model and else stay flagged.

## Retries, and chapters 0-1 published (2026-11-25)

Retries made 7 of 396 fixes (chapter 1 dialogue 4 of 203, chapter 3 1 of 170, chapter 1 choices 2 of 23); 78% of the later
tries in chapter 1 dialogue repeated the first reading. Of 1,084 retried lines 536 first read exactly the data's text and
none of those was fixed or held: a reading that equals the current text now ends the line. The rest keeps four tries.

Published: 147 dialogue lines, 210 replies, 3 labels changed; only those fields moved; the lock was taken again by itself;
a second apply gives the same files. Three passing readings lost to an older hand
override (1009 `sb_5fbYcBgnE9Q|134.167` ……？, 1012 `sb_ZLg3RiCXxwo|101.167` 、, 1025 `sb_voYBV1xjYEM|214.667` ふ。): the
frames show the readings, the overrides are removed, relocked.

## What the flagged rest is, and two rules from it (2026-11-25)

52 flagged chapter 0-1 texts looked at on frames: agree 16 of 16 right as published; held 11 of 14 published wrong, the
reading right in all 11; failed dialogue 6 of 12 wrong (a missing first row, small slips), failed choices 8 of 10 wrong.

- `spaced`: the model never writes the full-width space after ！ or ？ inside a row; that reading is tried too.
- `junk_tail`: a deleted final mark of the kind the OCR makes of the page arrow (ぐ 、 」 | $ ~ . 。), or a last row written
  twice, is not held for its class; `tail_seen` decides. Controls: 30 verified lines truly ending in 、 」 。 have 0.64 or more
  of its ink (29 of 30 at least 0.81), the junk 0.63 or less. Cut words (これで, んじゃ) and ―― stay held.

Chapters 0-1 again, affected records only, without the model: 63 more fixed (30 by the space, 33 by the tail), all 63 looked
at on frames: right (one keeps the data's 一 for ー: near-identical glyphs stay the data's).
