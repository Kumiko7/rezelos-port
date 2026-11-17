# F4 frame store, F5 parallel pages (2026-11-17)

## Why

Every detection and comparison run seeked the 1080p recordings in the browser for each moment it read. These files
put keyframes up to 8.3 s (250 frames) apart, so a seek can decode hundreds of frames. The seeks also caused the
stale-frame bug class and the `EMFILE` crashes. Every tune-and-retry cycle paid the cost again (CLAUDE.md, "Decode
once, score many").

## Where the time goes (measured first)

`compare.js` and `detect.js` now record their time split: `timing` in each compare report, and `<out>.timing.json`
for detection. Card detection on 1021, 1011 and 1041 (257 lines) with `placement=keep`:

| Path | Run | Getting frames |
| --- | --- | --- |
| seek | 107 s | 38.2 s (149 ms a frame) |
| frame store | 82 s | 2.9 s (11 ms a frame) |
| frame store, `--workers 3` | 36 s wall (pages 32 / 15 / 16 s) | |

Detection is mostly rendering. The store removes the seek share, about a third of the run; parallel pages give the
larger gain.

## Frame store (`analysis/scripts/frame_store.py`)

- **Moments.** Taken from each recording's reference timeline (`viewer/public/data/reference/<video>.json`), per line:
  - start + 1 s (detection; compare for clips);
  - start + 0.5, 1.5 and 2 s (compare `OFFSETS`); straightbet uses + 0.1 to 0.4 s, its ×5 game time;
  - max(start, end − 0.15 s).
- **Decoding.** One sequential ffmpeg pass per recording selects those frames and writes the panel crop as JPEG
  (`-q:v 2`, YUV 4:4:4). The store is `archive/frames/<video>.pack` plus `<video>.json` (git-ignored).
- **Frame choice.** A time maps to frame floor(t · fps), the frame the browser shows; checked below.
- **Serving.** `vite.config.js` serves `/frames/<video>?t=` and returns 404 for a frame not in the store.
- **Readers.** `viewer/src/frames.js` gives `detect.js` (`Recording.frame`) and `compare.js` (`panelAt`) the stored
  frame, else they seek as before. `&seek=1` turns the store off.

### What the browser actually shows (`viewer/tools/frame_check.mjs`, `frame_check.py`)

The browser's seek frames were saved as PNG and compared with ffmpeg decodes:

- **Frame index.** The browser shows frame floor(t · fps).
- **Colour.** BT.709, limited to full range, with full chroma interpolation. With it, ffmpeg reproduces the
  browser's pixels to 0.09 to 0.15 grey levels.
- **Straightbet's recordings are stretched.**
  - The 35 normalised `sb_*` recordings carry a sample aspect ratio of 405:407. Chrome gives them a natural size of
    1920 × 1085, and `drawImage` samples that.
  - So the panel every browser-side step has read from straightbet footage is stretched 0.5% vertically and loses its
    bottom 5 rows. That covers detection, comparison, and the placement and framing fits.
  - Python scripts that read the stored 1920 × 1080 pixels (cv2) see the unstretched frame.
  - Without the stretch, the store differed from the browser by 4 to 6 levels and changed 37 of 257 motion picks.
  - The store reproduces the stretch (`natural_size`), so F4 does not move any fitted value.
  - Whether to fix the flag in the recordings is a separate decision: every browser-fitted value would need a refit.
- **JPEG.** The stored frames are 1.1 levels from the browser's pixels, against 0.1 for a lossless decode.

### Done-when: card results identical to the seek path

The same 257 lines, store against seek:

- same card on 256: the other is an exact tie, rom01 0.44 against ton01 0.44;
- same motion on 253: two runs on identical frames already differ on 2 of 257 (store against store with
  `--workers 3`);
- card scores: median absolute difference 0.001, 95th percentile 0.002.

## Parallel pages (`run.mjs --workers N`)

One server and one browser run N pages:
- `compare` deals its items out to the pages;
- `detect` splits the sections by line count, each page writing `<out>.shard<k>.json`, and the shards are merged
  before `check_detect.py`. A placement refit is one global fit, so `--workers` needs `placement=keep`.

Store against `--workers 3` on the 257 lines: same card on all, same motion on 255 (the noise floor).

### Comparison on three pages

Three scenes (1004@35, 1048@27, 1026@27) on one page, then on three:
- **Time:** 7.6 minutes against 3.0.
- **Results:** the same lines pass the scene check (20/20, 94 against 95, 33 against 34), with a median per-line
  difference of 0.00 to 0.01. A few timing-sensitive lines move by up to 0.22, within the known run-to-run noise.
- **Where comparison time goes:** mostly the viewer playing the lines in real time. On 1004@35, checks took 81 s with
  seeks and 31 s with the store.
- **Caveat:** the one-page run of 1004@35 found no stored frames, because the store was being rebuilt then, and it
  sought instead (54 s of 171).

### Full chapter

Card detection over all sections with `--workers 4` took about 13 minutes (pages 11.7 to 13.1 min), every frame from
the store. That is under the "full chapter 1 card run in under an hour" bar. Against the published `cards.json`
(seek path, 2026-11-16): same card on 6,616 of 6,660 lines, same motion on 6,565, median score difference 0.001. The
result is `archive/detect/cards_f5_full.json` and was not applied. The default run had included the calibration
sections (`cal_*`, real-client captures), and `cal_text` failed `check_detect` (idle on every line, as that capture
plays). They are now skipped unless named in `files=`. Without them every check passes.

Extraction: all 49 recordings, 75k frames, 11 GB, in a few minutes on 4 workers. A whole recording in one select
expression overflowed ffmpeg's parser stack, so extraction runs in chunks of 400 frames, each from an exact seek; the
output is byte-identical to the single pass.

## Open

- Shards are balanced by line count, but a section's time depends on its candidate count (1011's page took twice as
  long).
- The store covers the moments listed above. A changed `OFFSETS` or `AT` falls back to seeking until the store is
  rebuilt (`timing.store.misses` counts the misses).
