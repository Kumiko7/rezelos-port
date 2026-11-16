# D1 follow-up: lines the OCR saw only as a speaker tab

## The gap

A line whose body is only dashes, dots and punctuation (`――――。`, `…………`, `――ッ！`, `え……`) is read by meikiocr as the speaker tab alone: the body comes back empty. `segment_ocr.segment()` keeps a name-only sample only as the pending name of the next unit, so such a line makes no unit and no sighting. Unless another recording read it, it is not in the rebuild. `build_sections.restore_invisible_lines` puts back server lines of this shape, but only between two lines it can match in the server's chapter-1 text. That text is a garbled older OCR. Of the 246 gaps below, 149 have a neighbour it cannot match, in 43 more it has no line between the neighbours, and in 33 the neighbours land in different sections.

## Finding them: `analysis/scripts/find_unread_lines.py`

It runs over every `archive/ocr_raw/*.jsonl` and finds runs of name-only samples with the same name, no more than 0.4 s apart.

Run-length histogram, at 6 samples/s:

| Samples | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9–20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Runs | 114 | 57 | 47 | 79 | 52 | 28 | 14 | 104 |

Runs of 1–3 samples are mostly the tab showing before the body types. The cut is at 4 or more samples (0.67 s).

- **Bubble test:** the mean grey of the body area must be at least 170. This passes 300 of 325 runs. The others are dark screens and menus (grey histogram: 25 under 170, 299 above).
- **Sorting:** each run is placed between the recording's published sightings.

| Category | Runs | What it means |
| --- | --- | --- |
| missing | 246 | The neighbours are consecutive lines: the line is not in the data. 222 gaps, about 243 lines |
| sighting | 21 | The data has a line by that speaker between them: only this recording's sighting is missing |
| other | 5 | Lines lie between, none by that speaker |
| inverted | 3 | The neighbours are out of file order |
| edge | 24 | First or last sighting of the recording |
| no bubble | 25 | Not lines |

**Check:** a contact sheet of 40 random 'missing' runs showed 40 real lines (`――――。`, `…………`, `――ッ！？`, `え……`, `――徽章`, `……にゃ`), all in chapter 1 and spread over 32 sections.

## Reading them: `analysis/scripts/read_unread_lines.py`

The reader binarises the body row and splits it into connected components. The geometry was measured on published lines in the normalised recordings: the first cell starts at panel x 183, and one full-width cell is 22.5 px.

- **Bars:** a run of `―` is one bar, read as `―` × round(width / 22.5).
- **Dots:** a run of `…` is three 4×4 dots per cell, counted.
- **Tail:** meikiocr reads the tail on the body crop with the leading bars and dots painted out, scaled ×2.
  - On the tail crop alone it reads nothing.
  - With the bars left in, it drops a dash.
  - A bar inside the tail stays: it is a long vowel (`どーも`).
- **Punctuation by shape:** a tail made only of ！ ？ 。 is read from the component shapes, because the OCR reads a lone 。 as `C` or `0`.
- **Small kana:** っ ッ ぁ … are taken as small when their cell's ink is at most 15 px tall and sits low.
- **Trailing dots** after a tail are counted.

The frame is the run's last sample minus 0.1 s, when typing is over.

**Validation, on lines the reader was not fitted to:** published one-row lines that start with `―` or `…` and have a tail. The frame is the last OCR sample whose body reads as the tail.

- 62 of 70 read right.
- The 8 misses:
  - 5 frames show a different line with the same tail (matched by tail only);
  - 1 location card;
  - 1 published `――どーキ` where the frame reads `――どーも` (a likely data error);
  - 1 frame that is empty at that time.

**Further checks on the unread runs themselves:**

- 16 gaps were seen in two recordings, and all 16 readings agree.
- 19 'sighting' runs have one candidate line:
  - 12 match the published text;
  - 6 differ, and the frames show the reader is right: `――――。` for published `――`, `――！！` for `！！`, `――。` for `―――`. Those published lines are server restores, so their text is the server's, not the screen's;
  - 1 is a misplaced run.

**Result over the runs:** 290 of 300 bubbles are read. 7 have two rows and 3 are empty or unread.

| Reading | Count |
| --- | --- |
| `――――。` | 74 |
| `――――` | 53 |
| `…………` | 24 |
| `――――！` | 11 |
| `――！` | 10 |
| rest | long tail |

About 13 readings look odd and need review (`――。はいっ！`, `！？…くっ！`, `――ツ。`).

**Dash and dot counts:** the bars on screen are 45 or 90 px (2 or 4 cells, never 3). Dots come in groups of 6 or 12, a few 9, 15 or 18. The server text for chapters 2+ writes pure-dash lines as `―――` (87 lines) and almost never `――――` (7). Chapter 1's screen shows `――――`. The recordings are followed.

## Output

`archive/detect/unread_lines.json` holds:

- `meta`: histograms, categories, read methods;
- `runs`: each run's `video`, `start`, `end`, `name`, `samples`, `grey`, `bubble`, `category`, `prev` / `next` sightings, `text` and `how`.

The key is `(video, start)`. Nothing is applied yet.

## Not done: putting the lines into the rebuild

This changes the line set: about 243 lines are added across 32 chapter-1 sections. The plan:

1. `segment_ocr.py` reads the overlay. A name-only sample inside a read run gets the reading as its body, so the run becomes a unit with its own sighting.
2. Rerun pipeline steps 1–7 (`docs/findings.md`, "Re-running the pipeline"):
   - `build_sections`, `minor_choices`, `apply_voices`, `finalize_rebuild`;
   - rekey `faces` / `cards` / `bg`;
   - detect backgrounds, cards and commands for the new lines;
   - `text_verify` for the new lines;
   - `apply_detections`, `build_data`;
   - `check_structure`, then `diff_fields` against a backup.
3. The 21 'sighting' runs add a second sighting to existing lines. Where the screen disagrees with a server-restored text (the 6 above), the screen's text replaces it through the same rebuild.
