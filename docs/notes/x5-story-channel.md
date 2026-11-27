# X5: chapters 5-8 from the story channel's phone captures (2026-11-24)

Straightbet has no video of chapters 5-8. The story channel (`archive/playlist_st_ch<N>.txt`) has one video per choice
path (選択肢左 / 右), on AUTO at x1, voices on, a 9:20 phone screen (864x1920 or 1080x2400, VFR, BT.601).
`rec_source.py` says which source a chapter is built from: straightbet where it has a playlist, else the story channel.

## Geometry

Measured on chapter 4 第1話, which both channels show (SIFT fits, phone 864 px -> straightbet's 814x1080 panel):

| What | Scale | Anchor |
| --- | --- | --- |
| text, points bar, buttons, cards | 0.7067 | top strip: top of the game area (78/2400 below the screen's top); buttons: bottom corners; cards: middle |
| background | 0.664 | middle |
| anime pictures / clips | 0.941 | middle |
| option buttons | 0.7067 | 113 px lower than in the 3:4 layout |
| reply bubble | 0.7067 | top |

`normalize_recording.py` (prefix `st_`) composes a frame in straightbet's layout: the middle at the text/card scale, the top
strip and the two button groups stacked over it, BT.709. The panel's sides (x < 102, x > 712) are not on the phone: filled with
the edge column. The rows of the reply bubble go into the frame's left margin, which `ocr_video.py` reads while option
buttons are up; it also moves the option rows up. Backgrounds come out 1.0645 larger than straightbet's: `ST_FRAME`
(stage.js), `ST_BG_W` and narrower strips (detect_bg.py). Text is verified on the original capture (`st_geometry`).
AUTO play shows lines typing, so `segment_ocr.py` drops partly typed readings (st_ only).

## Test (short subset): 4011 from the phone captures alone against straightbet; 5044 (ch 5's shortest section)

| | story channel | straightbet |
| --- | --- | --- |
| OCR confidence, mean / p5 | 0.928 / 0.879 | 0.926 / 0.879 |
| scene cards of 4011 | 10, 20, 30, CLEAR | 10, 20, 30 |
| lines of 4011 | 184 (182 match straightbet's) | 184 |
| choices of 4011 | the same 5 with all replies (+1 straightbet missed) | 5, one reply missing |
| text check: verified / corrected / unresolved, ncc | 148 / 29 / 7, 0.946 | published: 175 / 2 / 7, 0.963 |
| voice clips found (of 30) | 25 | 26 (24 in common) |
| background against published | 183/183; score median 0.952 (5044: 0.999) | 0.96 |
| card score p10/25/50/75 | 0.642 / 0.660 / 0.810 / 0.866 (5044: 0.774 / 0.861 / 0.897 / 0.938) | 0.643 / 0.681 / 0.816 / 0.870 |
| raw card = published card | 133/182 | 136/184 |
| motion, best hypothesis median; lead >= 0.015 | 0.884; 35% (5044: 45%) | 0.886; 31% |
| motion, both confident | agrees with straightbet 36/40; left and right videos 34/34 | |

5044 also went through chapter_pipeline.py's publish, backgrounds, frame store, cards, effects and text stages in the
test mode (restored); the audio stage's recording steps ran, its last step (the all-recordings residual cache) was cut off
by the test's time limit. Not tested: commands, reviews and variants, which need a whole chapter.

## Known differences

- **Anime clips.** Part of the recordings leave the anime scenes out, as their titles say
  (アニメシーンなし: ch5 21, ch6 0, ch7 8, ch8 2). The clips of those scenes have no recording to place them from. Clip
  matching itself has the phone geometry but found no clip to be tested on.
- `detect_bg.py` accepts an anime picture outside the chapter's clip parts at >= 0.93 (the chapter has no clips to name parts).
- Points and effects read the same panel places; a card reaching past x 102-712 is cut off.
- **No 分岐発生 banner.** The phone client shows choices as a swipe picker and draws no banner. A route line seen only on
  phone captures takes setjunction from its choice record (`detect_commands.is_phone`, 2026-11-27).
- **Cut-in pictures are larger.** Matched at 0.12-0.14 of the item texture (straightbet: 0.10-0.12; `detect_cutin.PHONE_SCALES`).
- Chapters 910-920 and the story channel's chapters 1-4 stay unread (`READ_ST` in `batch.sh`).
