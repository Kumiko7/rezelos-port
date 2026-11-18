# X2/X3: chapter 2's build (2026-11-19)

Chapter 2 is rebuilt from straightbet8095's 全選択肢 recordings: 46 videos (8.5 h), one per section of the master
data (本編 2011-2064, エミリアVer., the IF routes ロズワール 2711-2713, ラインハルト 2611, 姉妹・ペトラ 2511-2518 / 2811-2814 /
2911-2913). The server's chapter-2 text is itself OCR-quality (「級学を取り戻す」 for 「徽章を取り戻す」), so as in chapter 1
the recordings give the lines and the server only donates metadata.

## Steps

1. **Fetch and read.** `analysis/scripts/fetch_sb.sh archive/playlist_sb_ch2.txt /e/Projects/rezelos/recordings_sb`
   downloads each video (originals on E:, 1080×1440 60 fps), normalises it into `archive/recordings/sb_<id>.mp4`, OCRs
   it (`archive/ocr_raw`) and segments it (`archive/ocr_units`). It reads about 2× real time. yt-dlp needs
   `--js-runtimes node` now; without a JS runtime YouTube answers 403. The playlist is the channel's 第2章 uploads in
   order (`yt-dlp --flat-playlist`).
2. **Voices.** The 32 chapter-2 packs (`advs_chapter02_section*.cpk`, 1,451 clips) are extracted with `cpk_extract.py`
   into `archive/voice/hca/` and decoded by `tools/vgmstream/vgmstream-cli.exe` into `archive/voice/wav/` (no key
   needed, none failed). Clip names parse as in chapter 1 (`advs_ram_002ram_010302`).
3. **The rest** is `analysis/scripts/build_chapter.sh 2`:
   - scene cards;
   - anime clips;
   - Whisper (GPU, after the OCR);
   - the voice search;
   - the build into a staging folder, choices, voice placement;
   - a scratch publish and the structure check.

## What changed for chapter 2

- `build_sections.py --chapter N`: the recordings of `archive/playlist_sb_chN.txt` only (no chained くりあ videos, no
  prologue), `scene_cards_sb_chN.json`, `movie_subs_sb_chN.json`, the chapter's server files. Without the flag it is
  chapters 0-1 as before: both versions built chapters 0-1 identically (49 files).
- `build_sections.py` without the flag reads only `archive/playlist_sb.txt`'s recordings (chapter 2's share
  `archive/ocr_units`).
- `locate_voices.py <sections>` takes any chapter's packs, and the recordings of every `scene_cards_sb*.json`. It
  merges into `archive/detect/voice_hits.json` (backup `archive/backup/ch2_build_before/`).
- `check_structure.py --chapter N`.
- **Sections and scenes come from the title cards alone** (`scene_cards.py` with chapter 2): no hand-made map like
  chapter 1's `sb_sections.json`. On the first five recordings:
  - every card matched;
  - 本編 第2話 shows 2012's scenes, 2013's first scene (the story going on), then the reload into the
    ロズワール IF route (7010).

## Staging

Chapter 2 is not published yet. The build goes to `archive/scenario_build_ch2` and a scratch publish to
`archive/rebuild_ch2/` (`scenario`, `rebuild/annotated`). `archive/scenario` keeps the server's chapter-2 files, which
have complete metadata, until the rebuild has had its detection passes:

- backgrounds before cards;
- the frame store;
- cards;
- motions;
- effects.

Merging it into `archive/scenario_build` and `apply_detections.py` is that step.

## First results (5 of 46 recordings)

| Section | Rebuilt lines | Server lines | Scenes seen |
| --- | --- | --- | --- |
| 2011 本編 第1話 | 118 | 110 | 10, 20, 30 |
| 2012 第2話 | 128 | 143 | 40, 51, 52, 7010 |
| 2711-2713 IF ロズワール | 102 / 224 / 153 | 119 / 313 / 107 | all |

The structure check passes but for scenes whose recording was not read yet.
