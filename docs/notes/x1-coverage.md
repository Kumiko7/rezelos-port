# X1: coverage audit, and every chapter's inputs made ready (2026-11-19)

The master data's 787 sections (`AdventureSection`), each mapped to the YouTube recordings that show it.
`analysis/scripts/map_sources.py` writes `archive/sources.json` and the playlists. No chapter past 2 is processed
yet: this is downloads, maps and voices only.

## Sources

| Channel | Listing (`archive/external/`) | What it is |
| --- | --- | --- |
| straightbet8095 (`https://www.youtube.com/@straightbet8095/videos`) | `yt_straightbet8095.txt` | 全選択肢: every choice both ways in one video per section, tapped through at ×5, the game screen alone at 1080×1440, 60 fps. Chapters 1, 2, 新章1, 第3章前編, the events サマーパーティ / ショコラパラダイス / 勇者エミリア (both parts in one series), 22 of 47 quests, the 追憶郷 prologue. |
| リゼロス　ストーリーなど (`https://www.youtube.com/channel/UCzt-H0Oyaj1X3U8hTxfrF5Q/videos`) | `yt_rezeros_story_channel.txt` (1,280 videos) | One video per section and choice path (選択肢左 / 右). Every chapter but 新章4, the OVA, all 224 short stories, all events, quests, the tutorial, 超越再現. The master data names short stories, quests, interludes and the tutorial by this channel's titles, so the sim server's data was built from it. Phone captures at 1080×2400 (9:20) with the game laid out for the tall screen (scene wider than 3:4, bubble and buttons elsewhere). |

Also seen, not mapped:
- SEGA's own channel (`UCVkqs_Q88BDmyaWwjYJ8_Ig`) has multi-hour event compilations.
- nute tetu (`UCbiLDmUg-GFUN5mJZv1GULA`) has event and IF-story uploads.

Keep both in mind for gaps.

## Matching

A title gives the chapter (token: 「第3章後編」, 「新章2」, 「ショートストーリー」 ...), the episode (第N話 with -前編 / -後編 /
A-C / -1, or 幕間:<who>), the route (本編, 本編：<x>Ver., IFルート：<x>) and, for quests, a code (「4-30」). It is matched to:
1. a section the master data names by a full title (short stories, quests, interludes, tutorial, 超越再現; ratio ≥ 85);
2. a quest by its code, an interlude by whose it is;
3. the section with that episode and route; ties broken by the section's `desc` and scene names.

**Events.** Event sections are named only 「第N話」 and have no scene names in the master data; an episode with variants
is several unlabelled sections (遊園地デート has three 「第15話」 for 15A/B/C). Such a video goes to every candidate,
`match: "one of [...]"`, to be settled by the video's text against the server's lines when the event is processed.

**Checks.** A sample of 12 random matches (chapters 2-918), read against the titles, was all right.

| How matched | Placements |
| --- | --- |
| episode | 758 |
| full title | 298 |
| candidate sets (events) | 289 |
| `sb_sections.json` (chapter 1, by hand earlier) | 34 |
| quest code | 22 |
| interlude | 5 |

Unplaced videos are in `archive/detect/sources_unplaced.txt`: home screens, voice reels, OSTs, character stories
(not in the master data), and a few odd titles (one 第1章 video ambiguous between 1041 and 1046, one with no
episode number).

## Coverage

| Chapter | Sections | straightbet | story channel | none |
| --- | --- | --- | --- | --- |
| 0 ??? (tutorial internals; section 1 is the prologue, rebuilt) | 42 | 0 | 0 | 42 |
| 1 第1章 | 34 | 34 | 34 | 0 |
| 2 第2章 | 46 | 46 | 46 | 0 |
| 3 新章1 | 24 | 24 | 24 | 0 |
| 4 第3章前編 | 38 | 38 | 38 | 0 |
| 5 第3章後編 | 25 | 0 | 25 | 0 |
| 6 新章2 | 24 | 0 | 24 | 0 |
| 7 OVA Memory Snow | 12 | 0 | 11 | 1 (7311 第4話 IFルート：共通) |
| 8 新章3 | 36 | 0 | 36 | 0 |
| 9 新章4 名探偵スバル | 28 | 0 | 0 | 28 |
| 910-920 events, short stories, quests, tutorial | 498 | 22-28 per event where straightbet has it | all | 0 |

- **新章4 was never released.** Its 28 server files are placeholders: on a black screen, 「このストーリーは製品版では
  公開されませんでした。」 (and an English line), then the synopsis the game data kept (179 lines in all, no cast, no
  voice). No recording or voice pack exists. The viewer offers it as it is: `build_data.py` marks chapter 9
  `playable` (server data, `rebuilt` stays false), and the story menu lists playable sections (2026-11-19).
- **Chapter 1 gets a second source.** The story channel has 99 chapter-1 videos, one per choice path. These may hold
  the two unrecorded scenes (1001 scene 20, 1026 scene 24).

## Made ready

- **Playlists** (`map_sources.py --write-playlists`): `archive/playlist_sb_ch<N>.txt` for straightbet (chapter 2's
  kept as fetched), `archive/playlist_st_ch<N>.txt` for the story channel. 27 files, about 200 h in all.
- **Downloads** (`analysis/scripts/download_playlists.sh`): originals only, to `E:\Projects\rezelos\recordings_sb`
  and `recordings_st`. Nothing normalised or read. Order:
  1. straightbet's new chapters (about 23 h);
  2. the story channel's chapters with no straightbet video;
  3. the story channel's remaining chapters.

  The log is `archive/detect/download_all.log`.
- **`batch.bat`** (`analysis/scripts/batch.sh`, 2026-11-19) runs all of it unattended as two lanes in parallel:
  - downloads in the order above, at most 1920 high for the story channel;
  - reading (normalise, OCR, segment) of every downloaded straightbet video, then a staged build
    (`build_chapter.sh`) of each chapter 2-8 once all its recordings are read.

  Run it any time: it starts a lane that is not running, skips finished items, redoes a step that was cut off, and
  prints each lane's current item. `batch.bat status` only prints; `batch.bat stop` stops both. The process lane waits
  while another GPU job runs (Whisper, OCR, detection). On YouTube's bot block the download lane waits 30 min, growing
  to 2 h, and does not give up. State and logs are in `archive/detect/batch/`. The story channel is downloaded, not
  read: add `st` to `READABLE` in `batch.sh` once its geometry is supported.
- **Voices**: every story voice pack in the client, extracted (`cpk_extract.py`) to `archive/voice/hca/` and decoded
  (`vgmstream-cli`) to `archive/voice/wav/`: chapters 1-8 (`advs_chapterNN_sectionSSS`), plus 26 `advs_stage8xxxxx`
  packs (event or quest stages). No Whisper runs (GPU, per chapter when it is processed).

## Speed (2026-11-19)

Reading a straightbet video costs normalise about 0.1× its length (CPU) plus OCR about 0.2× (GPU). Tests and numbers
are in `docs/findings.md` ("Reading speed"). Adopted:
- the line cache in `ocr_video.py` (`--cache`, default 6; `-1` gives the earlier output exactly);
- two workers in `batch.sh` (`WORKERS`), each taking a video through all three steps.

Their OCR carries `--by batch`, so the GPU check waits only for other jobs. The story channel stays at 6 samples a
second: fewer lost units on auto-speed recordings.

## Still to do per chapter (when it is processed)

- **Story-channel recordings need their own geometry** (done 2026-11-24: x5-story-channel.md). `normalize_recording.py` and the OCR box filters assume
  the 3:4 game panel; the phone capture shows the tall layout. Find the client's SafeFrame layout for 9:20 and crop
  or map accordingly (X2).
- **Choice paths are separate videos.** The story channel splits a section into several videos, one per choice path
  (選択肢左 / 右), and plays at auto speed. The build treats each as one play, as it does chapter 1's くりあ
  recordings.
- **Event candidate sets** are settled by the videos' text.
