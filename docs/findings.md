# Re:Zero LiM scenario recovery — key findings

Last updated 2026-11-15. Moved here from the Claude Doc of the same name, which is no longer maintained.

All 21 chapters' scenario data (787 sections, 61,572 lines) is archived, and chapters 0–1 are rebuilt from gameplay video because the server's own data is unreliable.

- The fan sim server answers the game's encrypted API without login, so every chapter, section list and master table can be pulled directly.
- Its scenario text is an OCR'd reconstruction: misread characters, dropped lines, missing scenes, misfiled sections, few voice or video links.
- All original assets are in the asset bundle download and are decryptable: backgrounds, music, Live2D, 10,580 voice clips and 153 anime clips.
- The prologue and all 34 chapter 1 sections are rebuilt from 43 recordings (くりあ's 8 plus straightbet8095's 35 全選択肢 videos). The rebuild has 6,465 lines, 248 dialogue choices with both options' replies, 1,008 voices placed by audio fingerprint, 25 anime clips with sound, and music detected from the recordings' audio.
- A viewer (`viewer/`) replays the rebuilt sections with the game's own UI, models, lighting and effects, and compares itself frame by frame with the recordings.

## API and request encryption

Requests are GET `<endpoint>.do?param=<cipher>` to `209.25.140.16:20001` with `Host: rzi-sim.rezero-lim.com`; responses are plain JSON.

- **Cipher** (`SGNFW.Http.Connection.Encrypt`): hex of MD5(fields)\[0:4\], then the fields XORed with MD5 of those 4 bytes, then an MD5 signature. The XOR key comes from the payload, so the account key is not needed.
- **Quirks:** the server ignores `chapter_id` and keys content on global section IDs (1001, 2011, …). It drops Python's default User-Agent and stalls on parallel requests, so calls are sequential via curl.
- **Story endpoints:** `AdventureChapterListView` → `AdventureSectionListView` → `AdventureSceneProgress` (whole section, all routes, one response). Battle-scenario and skit endpoints return empty or placeholder data.
- **Master data:** `Login.do` lists base-data types; `GetBaseData.do?type=Adv` returns the real section/scene structure: names, routes, scene titles, anime flags, `next_section_id`.

**The sim server no longer serves us or the installed client (checked 2026-11-15).** The 857 cached responses (last fetched
2026-10-28) are now the only copy; treat `archive/server/` as irreplaceable.

- `rzi-sim.rezero-lim.com` no longer resolves (NXDOMAIN). Port 20001 now speaks only TLS (aiohttp) and answers 404 to every
  path and Host header; plain HTTP gets an empty reply. Port 20010 answers plain HTTP with the same empty envelope
  (`"value":{}`, `resource_update_required:true`) for every path, `AdventureSceneProgress` included.
- The installed client (com.sega.stella 1.19.7, installed 2026-10-28) carries `librzshim.so`: it hooks libc in the game,
  maps every lookup to a sentinel, rewrites `:443 -> 209.25.140.16:20001` and `:8080 -> :20010` (config is the plain-text blob
  `RZSHIMCFG1|209.25.140.16|20001|20010|`), and opens each connection with a 36-byte preamble `RZID` + a 32-hex player ID
  persisted under the app's files. Decompiled with Ghidra (scratch, not kept).
- With the preamble, port 20001 closes the connection before the TLS handshake, for the client's own ID and for a fresh
  random one. The client shows 通信に失敗しました (-1) at boot.
- The address now serves another project: its certificate is `CN=cosmos.channel.or.jp`, issued 2026-11-14 by "MHUR Local
  Stand-in CA". The Re:Zero sim server is gone from it; nothing more is sent there.
- `re-zero-rezelos.jp` (named in the shim) is the official game site and redirects to sega.jp.

### Local stand-in server (S4, 2026-11-15)

`analysis/scripts/rz_local_server.py` replaces the sim server for the installed client. `redirect_on.ps1` (run once as
Administrator; gone at reboot) adds 209.25.140.16/32 to the loopback interface, so BlueStacks' connections to it stay on
this PC; the server binds that address on 20001 and 20010. What the client needs, learned by booting it:

- The shim's 36-byte `RZID` preamble, then TLS **or** plain HTTP on either port (the `/bd/` API goes as https to the 8080
  port). The client accepts any certificate (`Connection.OnRemoteCertificateValidation` is `mov w0,#1; ret`).
- API roots: `/socialsv/` (GetUrl) and `/bd/` (everything after: GetUrl's `base_data_url` is the API root, not a file
  store). Asset lists at `/ab/Android/<asset_bundle_version>/ja/ab_list.txt`; the device keeps all 31,466 bundles, so no
  bundle is downloaded. A 404 for `ab_list.txt` was saved as the device's list (restored by serving ours).
- Master data: the device's `Android/data/com.sega.stella/cache/<type>.d` files are exactly the base64-decoded `data` of
  `GetBaseData` (checked for Adv). All five types are now in the cache, made from the device copies
  (`archive/client_caps/basedata_device/`).
- Boot order: `upd/version.json` (fan APK's Java side, `{}` is fine), GetUrl, ab_list, Title, (terms dialog), Login,
  SNEntry, GetBaseData if versions differ, `iap/CpProductList`, then Home or ADV. Hand-made answers, each with its reason,
  in `analysis/overrides/server/`: Title (`socialsv_hash`/`branch` must be strings: Crashlytics throws on null), GetUrl (web
  pages moved off the old server's LAN address), CpProductList (one placeholder product: an empty list never finishes the
  billing setup), Home (user, character, badge and unlock conditions; empty lists left it black), Login.
- Login's tutorial step picks the first scene: `is_tutorial 1, tutorial_sequence 3` opens the ADV player directly, which
  asks `AdventureResume` and plays it (section 1002 from the cache plays with voices and Live2D). With the tutorial done it
  goes to the home screen, whose story menu (`ADVSelect`) loads its chapter list but shows nothing yet.
- Capture geometry: `adb shell wm size 1440x1080` (an Android display override, BlueStacks' own settings untouched; it
  persists in the emulator until `adb shell wm size reset`) makes the client render 1080×1440 portrait, the straightbet
  originals' size. Text box, buttons and SafeFrame then sit where they do in the recordings (checked on 1002's first line
  against `sb_67a3cQQTxGQ` at 5.3 s). The tutorial-mode ADV player hides MENU and the points bar.
- **The client shows every `character` entry at once** (2026-11-15, capture `s1002_r0` of our rebuilt 1002): lines
  22–27 (`subaru01\nrowdy01`, `subaru01\nrowdy01\nton01`) put two or three characters side by side, where both
  recordings (くりあ `07_` and straightbet `sb_67a3cQQTxGQ`, a later 1.x client) show one card, the speaker. So
  `character` is "who is on screen", not the scene's cast. The rebuilt data keeps the server's casts plus the detected
  card (`apply_detections.py`). That has 2–3 entries on 4,277 of ch001's lines, which the game would render as a crowd.
  The viewer hid this because it shows `_src.card` or the speaker's model, never the list. Data fix: `character` = the
  shown card (D5). Viewer fix: render `character` the way the client does, measured with calibration set `cards`.
- Line timing in captures: `client_lines.py` finds boundaries where text "ink" disappears (typing only adds ink).
  A whole-region frame diff missed lines replaced inside an unchanged bubble (one speaker twice). On 1002's first
  170 s it finds 37 lines for the first 37 of the expected path. The ~0.6 s of bubble pop-in between lines is folded
  into the next line.

## Assets

Every asset the scenarios reference is in `archive/files/AssetBundle/assets` (31,466 files, 4.3 GB); voices and anime clips need the CRI key `1611432018519751642`, read from the APK's `level0`.

| Asset | Where | Notes |
| --- | --- | --- |
| Story voices | `advs_chapterCC_sectionSSS.cpk` (one pack per section) | 10,580 encrypted HCA clips; extracted with our CPK reader and decoded by vgmstream |
| Battle-dialogue voices | `advs_stage82xxxx_scene.cpk` (18 packs) | 999 clips; the server serves no battle scenarios to use them |
| Anime clips | `adv_movie_*.usm` (153) | Encrypted VP9 + ADX; decrypted to `archive/movies/*.mkv`, about 23 min. Audio is masked per chunk from 0x140, except the plain header chunk; until 2026-11-04 the extractor took the header for an unmasked stream and every clip came out silent. 151 clips have sound; 11502 and 11803 are silent in the game too (their audio decrypts to zeros) |
| Backgrounds, music, Live2D | `adv_bg*.png`, `bgm_adv*.acb`, `ac_*.prefab` / `.anim` | 295 backgrounds and 37 music tracks exist; the server data uses only 36 and 6 |

## Server data quality

Only 56% of the dialogue in the chapter 0–1 recordings (931 of 1,671 lines) exists in the server data, so the server cannot be trusted as a script.

- **Text:** OCR-style misreads throughout (徴章 for 徽章, はすなのに, 王都の街角 for 王都の商業街).
- **Missing content:** whole scenes absent, including the 追憶郷 interludes with Shion and the anime-clip subtitles; chapter 9 is a placeholder.
- **Structure:** scenes are merged into one per section, and content is misfiled. Chapter 1 scene 1 sat inside the prologue, and 1029's negotiation sat in 1021.
- **Voices:** only \~15% of lines are linked, and many links are shifted onto a neighbouring line.
- **Video:** no line references an anime clip.

## Chapter 0–1 rebuild from video

The prologue and every chapter 1 section are rebuilt with the video as the source of truth.

1. OCR the game panel of each recording at 6 samples/s with meikiocr (GPU, \~23 ms/frame), and group the samples into displayed lines (`segment_ocr.py`).
2. Split each video at its scene title cards and CLEAR cards, and map them to scene IDs from the master data (`scene_cards.py`).
3. Merge every play of a section into one script (`build_sections.py`). Where plays split at a choice, that becomes a branch. The straightbet replays become separate plays and reloads (see Video sources).
4. Take background, character and motion from the matching server line. Restore server lines the OCR cannot see (dash-only bubbles, battle triggers).
5. Read dialogue and route choices (`minor_choices.py`): both labels, each option's reply, the option taken and the player's pace.
6. Place voices by audio fingerprint, clip order and text (`locate_voices.py`, `apply_voices.py`). Insert anime clips found by frame matching, with their subtitles.
7. Detect from the recordings what the server data gets wrong or never says: background, card, outfit, motion, screen effect, music, the points bar and each option's effect (see below).

| Section | Title | Lines (server → rebuilt) | Voices | Clips | Dialogue choices | Route branches |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | ??? | 132 → 90 | 0 | 0 | 1 | 0 |
| 1001 | 第1話 | 42 → 126 | 23 (+4 replies) | 0 | 5 | 3 |
| 1002 | 第6話 | 162 → 579 | 51 (+4 replies) | 0 | 27 | 9 |
| 1003 | 第8話 | 53 → 104 | 32 | 1 | 6 | 2 |
| 1004 | 第9話 | 253 → 582 | 33 | 1 | 26 | 8 |
| 1005 | 第8話 | 166 → 162 | 38 | 0 | 4 | 0 |
| 1006 | 第9話 | 271 → 216 | 0 | 0 | 6 | 1 |
| 1007 | 第10話 | 97 → 254 | 27 | 0 | 7 | 1 |
| 1009 | 第5話 | 155 → 125 | 19 | 2 | 8 | 5 |
| 1010 | 第4話 | 193 → 250 | 70 | 1 | 13 | 9 |
| 1011 | 第11話 | 126 → 89 | 20 (+4 replies) | 0 | 5 | 0 |
| 1012 | 第12話 | 260 → 191 | 25 | 0 | 3 | 1 |
| 1013 | 第13話 | 363 → 301 | 63 | 0 | 2 | 0 |
| 1014 | 第2話 | 60 → 87 | 25 | 4 | 6 | 1 |
| 1015 | 第9話 | 249 → 177 | 40 (+2 replies) | 0 | 3 | 1 |
| 1016 | 第10話 | 267 → 233 | 0 | 0 | 4 | 1 |
| 1017 | 第11話 | 69 → 92 | 29 | 0 | 2 | 0 |
| 1018 | 第12話 | 110 → 111 | 7 | 0 | 1 | 0 |
| 1019 | 第3話 | 154 → 166 | 43 | 1 | 9 | 2 |
| 1020 | 第13話 | 99 → 132 | 58 | 0 | 1 | 0 |
| 1021 | 第7話-前編 | 284 → 83 | 0 | 0 | 9 | 1 |
| 1024 | 第7話-後編 | 242 → 157 | 21 | 1 | 3 | 0 |
| 1025 | 第7話 | 299 → 163 | 21 | 1 | 3 | 5 |
| 1026 | 第7話 | 271 → 123 | 10 | 1 | 7 | 1 |
| 1027 | 第7話-前編 | 229 → 106 | 0 | 0 | 13 | 1 |
| 1028 | 第7話 | 322 → 212 | 44 | 1 | 1 | 11 |
| 1029 | 第7話-後編 | 221 → 275 | 74 | 5 | 20 | 5 |
| 1041 | 第10話 | 258 → 84 | 0 | 0 | 11 | 2 |
| 1042 | 第11話 | 165 → 127 | 29 | 2 | 12 | 0 |
| 1043 | 第12話 | 140 → 113 | 5 | 2 | 7 | 0 |
| 1045 | 第10話 | 320 → 163 | 36 | 0 | 6 | 1 |
| 1046 | 第10話 | 307 → 154 | 9 | 0 | 9 | 0 |
| 1047 | 第10話 | 312 → 191 | 34 | 0 | 0 | 0 |
| 1048 | 第10話 | 448 → 294 | 95 | 0 | 0 | 1 |
| 1049 | 第13話 | 166 → 153 | 13 | 2 | 8 | 2 |
| **total** | | 7265 → 6465 | 1008 | 25 | 248 | 74 |

Sections that shrank held other sections' misfiled content on the server. One scene is in no recording: 1026 scene 24. (1001 scene 20 is the anime opening adv_movie_10101, which straightbet's sb_wSUBxqpD8pI plays at 18.2 s; inserted as a clip line 2026-12-02.) The rebuild has not been played in the game client.

### Voices

Voice clips are named `advs_<speaker>_<chapter><route>_<EESS><n>`: a scene group, and the clip's place in that scene's voice sequence (n, not zero-padded). The sequence runs through the scene in script order, both options of every choice included. The original recordings were made with voices off; the straightbet ones have them on.

- **Heard (999):** `locate_voices.py` fingerprints each section's pack against the straightbet recordings (`audio_fp.py`: landmark peak pairs, votes per start frame over the whole recording). A clip belongs to the line on screen when it starts. Voices start 0.14–0.31 s after OCR first sees their line (5–95%), but OCR can see a line up to 4 s late. So the line before and lines appearing within 4 s compete, with text and speaker deciding. Hits of 6–11 votes (short grunts) count only between the clip's neighbours in the sequence, with an agreeing speaker.
- **Replies (14):** the game plays no reply voice (1001 sb 2:44–2:50 is silent between the choice and the next line). The few reply clips are matched by text to an option's reply, near their place in the sequence.
- **By text (26):** unheard clips are matched by Whisper text and speaker between their placed neighbours.
- **Unplaced (146):** mostly grunts and breaths too short to fingerprint, plus near-silent clips that Whisper hallucinates on (「ご視聴ありがとうございました」).
- **Missing lines (10):** a heard clip whose words match no line on screen (by words alone: a speaker described before being named, 紫髪の騎士, would otherwise fail) is left out and reported. They led to two segmentation fixes: the newer version's voice icon on the name row (「(1」) made the name tab look like the text, and when sorted first it chopped lines into fragments too short to keep. 33 lines came back.
- **Check:** of placements long enough to judge, 933 of 947 (98.5%) have a transcript agreeing with their line's text. The 3 sentence-length disagreements are right lines that Whisper misheard (「逃げなさい、バルス」 as 「憎けなさい、ヴァルス」).

`apply_voices.py` must run after `minor_choices.py`, which rebuilds the choice branches.

### Music

Scenario lines name a track only where it starts (`bg_music`), and the game stops music with the ADV command `stopbgm` (`CMD_STOP_BGM`). The sim server dropped every command, and its `bg_music` values come from text-matched server lines. In 1014 they start fuon01 and every01 where the recording plays battle01 throughout.

- `detect_bgm.py` fingerprints all 65 tracks against each recording in 6 s windows. Battle and jingle tracks are needed too, because scenes run into battles (`convert_media.py bgm` now decodes every `bgm_*`). A window hears a track with 15+ votes at one offset and twice the runner-up's. Runs of one track form a segment, and the first window's position dates its start (t − pos), even when the intro was too quiet to hear.
- The music is identified for 77–97% of each original recording and 27–89% of the straightbet ones, where voices cover it. Quiet stretches below −36 dB are silence: the music stopped.
- **Check:** on lines both sources show, the two detections agree on 912 of 934 (97.6%); the differences sit at track changes, where the two players' pace differs. Every silent stretch in the original recordings contains 2–22 s of digital silence (−90 to −180 dB), which no quiet track produces. Of the 24 lines the originals call stopped, straightbet agrees on 6 and can't tell on 15 (its voices fill the silence).
- `apply_detections.py` walks each recording's lines in time order, originals first. It sets `bg_music` where a new track starts and `stopbgm` where the music stops into silence; a section no recording covers keeps its data. The `stopbgm` argument syntax is unknown, so it is written bare. The viewer fades out over 1 s, `StopBGM`'s default.

### Sound effects

The server data has no `se` on any line, and its ADV commands (`se`, `stopse`) were dropped. The game's ADV effects are one CRI bank, `se_adv.acb` (244 streams, decoded per cue into `archive/sfx`).

- `detect_sfx.py` fingerprints every effect against each recording, like the voices.
- Fingerprints alone aren't enough for short effects. Of 24 hits checked by spectral correlation, 12 were clearly real and the false ones had 6–17 votes. So each hit is confirmed against the same effect at 40 random places in that recording (z ≥ 3, or correlation ≥ 0.6 and 0.3 above background).
- Confirmation lifts cross-source agreement from 48% to 79% (straightbet hits found within one line in the originals). The rest are options the two players took differently, or effects the originals have under music.
- `apply_detections.py` sets `se` on the line where an effect starts, and `stopse` where a `*_loop` effect (ambience, a carriage) was last heard. Originals decide for the lines they show. Interface sounds (`point_get2` and the like) are left out. The viewer plays them (`convert_media.py se`).

### Audio residual, voice cues, grunts, `quote_voice` (D7, 2026-11-17, `docs/notes/d7-audio.md`)

**Mixer** (`audio_cache.py`, `audio_mix.py`):

- Every recording and source is decoded once to a 64-band log-mel cache (`archive/audio_cache/`,
  git-ignored).
- Per recording, the timeline the data predicts is mixed in the power domain at the recording's own
  line times: music with loop points and 1 s crossfades, effects, story voices (straightbet), voice
  cues, anime clips. Each source is aligned; gains are robust medians plus one EQ curve per recording.
- Correctly placed tracks all get one gain per recording, and story voices and cues share one gain
  (0.42-0.47) everywhere: one volume per bus. Music is therefore one gain per recording, following
  the level per 20 s chunk.
- Tracks can jump position inside a run (04 every02 12 s behind after 190 s; 02 comical01 silent
  59.5-99.5 s while its position runs on). The mixer re-anchors per 20 s chunk on strong evidence.

**Voice cues: a data layer the server never had.**

- The くりあ recordings play a short character cue at most spoken lines' start (residual +26 dB at
  0.26 s). Straightbet plays one on spoken lines without a story voice.
- They are the 87 `vo_adv_<bank>` cue sheets (3,404 `advg_*` / `advk_*` cues, decoded into
  `archive/voice/vo_adv/`).
- The client plays them from the line's `voice` field: no `advs_` -> `PlayNormalVoice` ->
  `PlayVoiceFromScript`, cue sheet `vo_adv_` + the second `_` part. The server data has none (all
  7,040 voices are `advs_`).
- `detect_barks.py` matches the speaker's bank on the residual. Two sightings of one line name the
  same cue on 89% of くりあ/straightbet pairs at correlation >= 0.8 (97% straightbet/straightbet;
  chance 8%).
- `voice_cues.json` gives 2,091 lines a cue (not applied yet). 81 story-voiced lines got a cue only in
  the older client.

**Grunts.** `locate_grunts.py` searches unplaced story clips on the straightbet residual between their
sequence neighbours (blind precision 0.95 on 22 fingerprint-placed short clips). Of the 136 unplaced:

- 22 placed (`voice_grunts.json`).
- 69 too short to tell from the residual.
- 43 whose own line is missing from the build (heard while a voiced line is on screen, or
  sentence-length clips matching no line): input for D9.
- 2 whose matching line the recordings never voice.

**`quote_voice`: never played.**

- The client has no reader for it.
- The server leaves it empty on all 322 options.
- None of the 15 reply clips is heard where six straightbet recordings replay both options (residual
  z <= 4, no fingerprint hit).

So it stays empty. The 15 published values are cleared (applied 2026-11-17).

**Effects on the residual: negative result.** Log-mel correlation does not identify generic impact
sounds (cross-recording agreement 2-70%), so `detect_sfx.py` stays.

**Criterion: not met.** The plan wants 95% of くりあ line spans under the residual threshold (median
|dB| <= 4 on 0.25 s x 4-band cells; the wrong-track control passes 12-24%). On the published data
83.9% pass (1,316 of 1,568); straightbet 77.0%. The share rose from 53.5% through playback rules in the
mixer, which took it to 79.9%:

- effect gain from fitted values (a 1.0 fallback was 10-30x too loud);
- looping effects end by the next scene card (the data never stops some of them, and they go silent
  before the card in every recording);
- per-track BGM gain where the shape is confirmed (comical03, every07, only03 play about +10 dB);
- exact jump frames.

Then data fixes in `apply_detections.py` took it to 83.9%:

- a `stopse` on a line that also starts an effect moves to the next line the recording shows;
- hearings of a loop up to 45 s apart are one run (was 20 s);
- music stops at quiet stretches of `bgm_music.json` (`music_stops.py` -> `bgm_quiet.json`);
- effects heard after the typing move from the `se` field to `command[2]`: `wait,<onset - typing><br>se,<cue>`.
  The client plays the field at line setup and `command[2]` when the typing ends. In the くりあ
  recordings the heard effects split cleanly: 21 start with the line, 43 come 0.6-7 s after the typing
  (median 2.0 s), and nothing falls between. 147 moved.

**Applied 2026-11-17:**

- 2,087 voice cues as `voice = vo_adv_<bank>,<cue>` (`PlayVoiceFromScript` splits sheet and cue on `,`);
- 22 grunts; `quote_voice` cleared;
- the effect and music fixes above.

The viewer plays cues from `voice/<cue>.ogg` (`convert_media.py cues`) and mouths the text on cue lines.
In the client a cue line goes `PlayNormalVoice` -> `PlayLipMotion` -> `PlayForText`; only `advs_` lip-syncs
to the voice.

The rest is spread thin and mostly data: music track runs that do not match, missing fight effects,
and doubled or contradicted effects. There is no ducking: music stays at 0 dB signed error under voices.

### Voice-pack skeleton, unplaced clips, music mismatches (D7 gaps, 2026-11-18, `docs/notes/d7-audio-gaps.md`; not applied)

**Script order.** Choice branches sit at the end of the annotated files, so file order is not the order
the voice sequence runs in (44 of 978 consecutive placed clips inverted). `voice_skeleton.script_order`
walks the transition graph, each option's lines before the line where options rejoin: 9 of 995 inverted.

**Clip names.** 1,189 clips in 29 packs, 61 groups. 39 names are irregular (`ott_0202`-`0224`,
`ram_04081`-`04089`, `_1`/`_2` suffixes); the D7 parser skipped the four `_1`/`_2` clips, so 118 are
unplaced, not 114. 52 of 59 regular groups number contiguously from 1; 15 places have no file.

**Voiced scenes are not fully voiced, but voiced stretches nearly are.**

- Between a group's first and last placed clip, 1,043 of 1,334 lines by its speakers (78%) carry a clip.
- Of 897 consecutive placed pairs (places n, n+1), 878 have no unvoiced speaker line between them. The
  other 19 enclose whole unvoiced stretches (1012: 60 lines between `ott_020102` and `020103`).
- 216 unvoiced lines sit between consecutive places, so the script has no clip for them. Half of those
  with a straightbet sighting (103 of 207) play a voice cue there (correlation >= 0.7), and a cue plays
  only on a line without a story voice.
- Outside the voiced stretches, 4,607 spoken lines have no story voice at all.

**Unvoiced lines do not always carry a grunt.**

- Only 70 unvoiced lines sit in a numbering gap where a grunt could go, against 118 unplaced clips. Grunts
  are lines of the script, not a default.
- What unvoiced lines can carry is a voice cue: heard on 40% (>= 0.8) / 53% (>= 0.7) of 4,885 unvoiced
  spoken lines in straightbet.
- Per speaker the rate runs from 27% to 57%, per section from 18% to 61%. Nowhere is it near 100%, so many
  unvoiced lines play no voice at all.

**Placing clips at the line start, against the cue.**

- An unplaced clip is correlated with the residual only at the starts of its candidate lines (-0.4..+1.2 s).
  Candidates are the lines its placed sequence neighbours bound.
- The speaker's cues compete on the same window, because one voice field means a grunt and its cue can't
  both play.
- A hearing needs z >= 4 and the clip beating the best cue by 0.05 (with more than 10 candidates: z >= 5
  and 0.10).
- Blind validation on 47 fingerprint-placed clips: own line found 91% / 92% (two halves). No decoy line
  passed: 0 of 1,868, plus 0 of 1,162 for short unplaced clips on lines outside their stretch.
- Result (`archive/detect/voice_gaps.json`): 27 placed (10 high, 17 medium), 7 where a cue explains the
  sound as well, 38 too short to hear (28 with a single sequence candidate), 46 whose line is missing
  from the build (D9).
- 17 of D7's 22 residual-placed grunts pass the same test. For 5 a cue matches about as well
  (`ram_001ram_020701`: the cue wins).

**Music.** On the くりあ spans that fail (252), `music_gaps.py` correlates the recording with the data's
music and with every track at every position:

- 13 spans: another track plays. All 13 trace to `apply_bgm` taking a straightbet change on a line where an
  original recording shows the track continuing. The rule records only changes, so an original's "no change
  here" can't veto it (1002/219 and 320: fuon01 where comical02 continues; 1019/25 and 84; 1014/57 and 66).
- A new section restarts its track from 0 even when the same track is playing: 05 1002/1 at 593.8 s and 06
  1029/1 at 454.2 s, both "fresh" in the fingerprints. The mixer, and maybe the viewer, keep it running.
  The client's `Sound.Player.PlayBGM` is still unread (S1 item 7).
- fuon01 is the one track the mixer never fits: model correlation 0.03 against 0.47-0.96 for every other
  track, and 30% of its 104 spans pass. Its position is right where the fingerprints hear it (05: restart at
  593.5 s, consistent to 85 s). After the first ~15 s the recording correlates only 0.2-0.5 with it, under
  crowd loops and cues.
- 47 spans: the data's track at another position, mostly single spans with weak fits.
- 56 spans: no track heard while the data plays one; 45 of them are fuon01.
- 129 spans: not music (effects, cues, interface sounds; D7 clusters).

**Expected effect** (`estimate_audio_gaps.py`, scratch mixes; every span of the recordings touched, all eight
くりあ recordings):

- くりあ goes from 1,316 to 1,349 of 1,568 (83.9% to 86.0%): dropping the contradicted changes +16, four
  `stopbgm` candidates where neither witness hears a track +17 net, the section-restart rule 0.
- The 27 voices add +5 straightbet spans and nothing in くりあ (voices off). Following the originals costs
  straightbet 6.
- The 95% bar stays out of reach; the rest of the failures are mostly effects, cues and interface sounds.

### Option effects

- **Faces (changed 2026-11-12, D3):** the face icon follows the client's rule from `gain_points` (`ADVChoice.GetSelectIconName`: largest |value|, ties to the lowest index, >= 1 up else down; all zero is `int_down`; `_02` at rest). `detect_faces.py`'s readings are not used any more: against the wiki's points they agree on 35 of 132 options, the same as shuffled pairs (34), and against bar-confirmed gains on 8 of 38. `archive/detect/faces.json` stays on disk, unused. `apply_detections.py` writes `_src.choice.faces` from `gain_points`; the viewer's `faceOf` does the same (it used to return nothing for an all-zero option and fall back to the detected face).
- **Rewards:** the change of the points bar across the choice, in each recording that took an option. The straightbet replays took both, so both get theirs. `detect_points.py` reads every sighting in video order (seeking per frame took hours), at 0.5, 1, 1.5 and 2.5 s, each box keeping its best reading. A second, contrast-relative ink test reads white digits over a bright sky, where the absolute test caught the background. Read through the bar's numbers only, a reward misses what the bar floors at 0 (a -2 on a stat at 0) and is sometimes a reload artefact (e.g. 1021/41 ノリ -20). The bar's direction arrows (teal up, purple down over each stat the selected option changes; `detect_arrows.py` -> `archive/detect/arrows.json`, sanity in `check_detect.py`) carry the sign of every stat including penalties: 297 of 301 wiki sign patterns are seen, 17% by chance, 96% attributed to the right option. Magnitudes come from the points bar or the wiki.
- **Viewer:** the faces (from `gain_points`), the reward's +N cells with their arrows during the hold after the choice (`adv_get_point_cell`, `adv_point_ui_entry_arrow_up/down`), and the handle's glow (its particle system: bursts of `Default-ParticleSystem` dots growing to 500 units over 0.5 s).

### Structure fixes (scratch-verified 2026-11-12, not yet applied; `docs/notes/d1-build-fixes.md`)

- A straightbet line is a reload of a passed choice line when it has the same text, the same two option buttons and a different reply bubble (the other option was taken). Same text with the same buttons and nothing else on screen is not one: Rom's toast in 1004 repeats 「白鯨に」 three times in a retry loop. Same words in different scenes are different script lines (1002 scenes 4, 37 and 50 repeat each other).
- A fork with no option buttons where one branch is the other plus up to 3 short lines is one straight sequence (the extra line is kept). Other unlabelled forks are play entry points, OCR variants of one line, jumps into lines the tapping player skipped, or real choices with unread labels.
- Scratch build: hard structure errors 19 → 2, 22 duplicate lines gone (each a second sighting of a kept line), 3 three-successor choices and 1003/32 labelled. `faces.json` is the only overlay keyed by scenario id (183 of 613 records move); a from-scratch re-application of the overlays does not reproduce the published `motion` and `character` fields (the published files carry earlier runs).

### Lines read only as a speaker tab (2026-11-16, `docs/notes/d1-unread-lines.md`)

- meikiocr returns an empty body for bubbles of only dashes, dots and punctuation (`――――。`, `…………`, `――ッ！？`, `え……`, `――徽章`), and `segment_ocr` drops name-only samples, so these lines never became units. `find_unread_lines.py` finds runs of 4+ name-only samples (6/s) over a white bubble: 300 runs, 246 between two consecutive published lines of one recording (222 gaps, about 243 lines, 32 sections of chapter 1). A sheet of 40 showed 40 real lines. The server's chapter-1 text cannot restore them (149 gaps have an unmatchable neighbour, 43 have no server line between).
- `read_unread_lines.py` reads them by geometry: one full-width cell is 22.5 px from panel x 183 in the normalised recordings; a `―` run is one 2 px bar (45 or 90 px on screen, so `――` or `――――`; never 3 cells), `…` is 3 dots per cell; the tail goes to meikiocr with the leading bars painted out (x2), a ！？。-only tail is read by shape, small kana by ink height. Validated on 70 published lines: 62 right, the 8 misses are frame choice (a different line) or data errors. 16 gaps seen twice agree 16/16. 290 of 300 runs read.
- Chapter 1's screen shows `――――` and `…………` on dash-only lines where the server's later chapters write `―――` and `……`. The server-restored dash-only lines in the rebuild carry the server's text: 6 of 19 checked differ from the screen.

### Text verification by rendering (2026-11-12, `docs/notes/d2-text-verify.md`, `docs/notes/d2-text-fixes.md`)

`analysis/scripts/verify_text.py` lays a line out with the viewer's TMP metrics and the game font in the `adv_tell_chara` / `adv_tell_system` text box and compares it with the typed frame (native 1080x1440 for straightbet); the decider is a margin test on the pixels where an alternative's render differs. Over all 6,436 chapter 0-1 lines: 4,449 verified, 1,116 corrected, 846 unresolved (straightbet 9%, くりあ 26%; mostly dakuten ambiguity on the 810-wide くりあ frames and a layout mismatch on 3-line texts). The first full run's corrections were measured per edit class (20 per class, three late native frames plus my reading of the crops): the punctuation classes (、 dropped or read as 。, ！ read as 」/る/り, a third …, a trailing indicator read as text) and small kana are right; the failures were line tails eaten from a frame taken while くりあ lines were still typing (fixed: more candidate frames, `confirm` on the last three samples, `tail_seen`, a cap on deletions). Fresh sample after the fixes: every applied class at 95% or better (n 20, or every member). Left for a human: deleting a last glyph that is real but misread (`……ッ` read as `……y`; 32 lines) and `一 ー ― －` swaps, which the frames cannot tell apart (30 lines). Applied through `archive/detect/text_fix.json` by `apply_detections.py`: 1,045 `msg_text` changed (only that field; `_src.text_fix` keeps old text, classes, evidence); `check_structure` c5_brackets 214 -> 113, c5_ichi 16 -> 14, c5_stray 1 -> 0, hard errors still 2. One right fix (1009 line 108) is held because it exposes a repeated line (c3a). The server text has large kana where the screen has small ones; the screen is followed.

### Override review by a cheap model (2026-11-20, `docs/notes/override-review.md`)

- A text-only read of a section's script (`review_lines.py script`) followed by recording-vs-viewer sheets of the flagged lines finds errors the detectors leave in a locked chapter. On 1019 (169 lines, Haiku): OCR slips verify_text left (一 for ――, 」 for ！, せ/ぜ, a stray kana), three one-line background flips (adv_bg003a inside a 022a scene, #72/#75/#96), a choice the recording shows after #67 that the data lacks, and four lines whose face differs from the recording.
- **Partly typed copies.** The build keeps some mid-typing readings as lines of their own: the same speaker, a text the next line starts with, less than 3 s before it (1019 #61 「いやぁ、心当た」 before 「いやぁ、心当たりはねぇな…」). About a dozen in chapters 0-1 (1001:47, 1002:287, 1010:78, 1014:15, 1019:16/61/149, 1025:123, 1028:24, ...). Their frames show typing in progress, so "match the recording" trims the text. They need a build-rule fix, not overrides; `review_lines.py` marks them and refuses text fixes on them.
- Haiku can tell that a face differs from the recording and describe it, but does not find the matching motion. Expressions and structural problems go to the escalation list.

### Missing expressions: are they in the game files? (2026-11-20, `docs/notes/override-review.md`)

- **Nothing is missing from extraction.** subaru01's 155 animation clips in the asset bundle are all in `viewer/public/live2d`, and its controller (`AC_subaru01_ver2`, `motion_graph.json`) defines exactly the 29 acts the viewer lists.
- **Story data names only acts.** Every motion value in every scenario file held (38,453, server data included) is an `act_` motion; none names a `face_`, `cheek` or comma list. The ~90 `face_*` motions per model are reached only through the face layer, which an act alone leaves at weight 0.
- **The only wink in subaru01 is `face_doya`** (left eye closed; read from the motion curves: no act closes one eye while the other is open). The viewer now has the face layer (`live2d_motion.js` `playFace`, `stage.playMotion` comma lists, cleared on every motion call as `Motion.PlayMotion`'s `ClearLayerWeight`): with `face_doya` the eyes read L 1.1 / R 0, and the next line's act clears it. On the three wink lines (1005:4, 1005:99, 1012:114) `face_doya` and `face_doya02` score no better against the recordings than the data (face correlation 0.86 vs 0.82/0.81, 0.77 vs 0.76, 0.77 vs 0.75/0.77). No evidence the game uses the face layer there; the recordings' wink comes late in the line (calm at 1 s), so it may be a moment of an act the comparison's 0.5-2 s moments miss. Nothing applied.
- **Looked at directly (1005:4, sb_S5-EoYRLopQ 11.5-14.33 s):** a smirk, eyes open while talking, then from about 3.9 s of game time a wink held to the line's end. Not a timing question: every subaru01 act sampled over its whole timeline and held loop (every 0.05 s) keeps both eyes alike. The controller (`ac_subaru01.prefab`, 10 layers) has no face-layer chain from an act's face to `face_doya` (only face_ikaru02/03 -> face_ikaru_w); every layer but the acts starts at weight 0; layer 2 is the choice screen's add_select blend tree. In the client (`Motion.PlayMotion`, Motion.c), an act name sets its derived face_ trigger only while the face layer's weight is 0 and leaves it at 0; the weight goes to 1 only for a name that is itself a face_ motion. So the client shows the wink only if the line names face_doya, and no scenario data held names a face motion.
- **All four unmatched lines (1005:4, 1005:99, 1012:114, 1019:154) are seen only in straightbet's recordings**; there is no くりあ sighting to compare. Not a newer client: 1.19.7 (com.sega.stella), whose assets and code we hold, is the final JP version, and the 1.3.0 APK in `apk/` is the overseas edition (com.komoe.rezerotggp).
- **straightbet played at x1, not in the speed mode; the wink is face_doya (2026-11-20, `docs/notes/straightbet-speed.md`).** The SPEED button is white (off) in 17,458 of 17,477 keyframes over all 243 `sb_*` videos (pink when on, as in the x5 capture); the bubble fades in over 3-4 frames on 98 of 119 straightbet lines, the x1 shape (x5: one frame); the card fades in over 133 ms. At real speed 1005:4, 1005:99 and 1012:114 all show `face_doya` from the card: both eyes closed at ~0.3 s, the wink at ~1.1 s, held. The client gives the face layer weight only for a `face_` name in the line's motion (`Motion.PlayMotion`; an act's derived face trigger stays at weight 0), so the original data named face_doya there; ours, rebuilt, names only acts. The viewer with `act_zuboshi,face_doya` at x1 winks where the recording does. Everything that read straightbet as x5 (D6 motions, compare, review_lines' recording times) needs revisiting; the earlier wink readings above (a late act moment, a face scheduled mid-line, no clip fitting) are superseded.
- **D6 at x1, card-on offset, faces (2026-11-20, `docs/notes/d6-x1-faces.md`).** With straightbet read at x1 (offset −0.3, as くりあ) and a card that has just come on given +0.3 s, the two sources agree on 178/212 held-out lines (x5 reading: 149/212) and on 116/118 where both lead by 0.015 (x5: 57/60). D6 now tries the face motions no act covers on the chosen act, scored on the face region: no false face on the 145 real-client lines at gain 0.02; both sources name the same face on 18/23 lines where both fire (Elsa's lip-lick most often, confirmed by eye on 1028:93). Winks (one eye) stay below detection. Batch chapters 2-3 reset to redo frame store, motions and final; chapters 0-1 (locked) and the act variant tables still carry the x5 reading. Checked against the emulator client (`faces_x1`, calibration set `faces`, section 9909): a face with an act, a face alone, the carry over a line without a motion and the clear by the next act all match the viewer (face 0.87-0.94, card 0.89-0.96).
- **Motion start and the speed mode's clock in the viewer (2026-11-20, `docs/notes/motion-start.md`).** The client passes a line's motion with its card (`ADVUtil.SetLive2D(character, motion)`), and `Time.timeScale` runs every Animator at x5. The viewer played the motion only after the card dissolve, and a model loaded after the speed mode was set animated at x1 (most cards in a x5 run). Both fixed: on the x5 real-client capture (9908) card 0.70 -> 0.81 and face 0.64 -> 0.77 (31 lines better, 6 worse), straightbet 1005 card 0.579 -> 0.598; on the x1 card-change capture (9901) card 0.868 -> 0.879, face 0.890 -> 0.902, nothing worse. Starting the motion earlier still (from line setup) was tested and not applied.
- The card detector read `subaru_petelgeuse01` (another Subaru model with its own faces) on 1005:56 and 1019:154, two of the lines whose face no subaru01 act matched: a lead, not checked.

## Video sources

| Source | What it covers | Notes |
| --- | --- | --- |
| 誰ガ為のくりあ (the original 8, `archive/playlist.txt`) | Prologue, 第1章 第1–7話 (main route, Ram and Julius versions) | Auto mode at ×1 speed, so timing is comparable; one route per choice; 1920×1080 with the game as an 814×1080 panel |
| straightbet8095 (`archive/playlist_sb.txt`, `archive/sb_sections.json`) | Every 第1章 section (第1–13話, all route versions, the Felt / Otto / Crusch IF routes), the 追憶郷 prologue; also 第2章, 第3章前編, 新章1, 追憶郷 quests, events | 全選択肢: every choice replayed both ways (both replies, both branches); 画面送り早め: lines tapped through, so no timing comparison; 1080×1440 at 60 fps, a newer UI (SKIP button) |
| リゼロス　ストーリーなど (`archive/external/yt_rezeros_story_channel.txt`, 2026-11-19) | Every chapter but 新章4, the OVA, all short stories, events, quests, tutorial; one video per section and choice path. The master data's own names for short stories and quests are this channel's titles | 1080×2400 phone captures (the game laid out for a 9:20 screen), auto speed; `docs/notes/x1-coverage.md`, `archive/sources.json` |
| SEGA official channel | 追憶郷 scenario 節1–8, 新章1–3, the events | No main chapters 1–3 |

straightbet8095 recordings are normalised into the original geometry (`normalize_recording.py`: 814×1080 panel at x=552 of a 1920×1080 frame, 30 fps, saved as `archive/recordings/sb_<id>.mp4`), so OCR, detection and comparison run on them unchanged; `process_sb.sh` normalises, OCRs and segments them, then matches clips (`movie_matches_sb.json`, `movie_subs_sb.json`) and scene cards (`scene_cards_sb.json`). On 第2話 its OCR found all 76 lines of our rebuilt 1014.

Merging the two sources (`build_sections.py`):

- **Reference first.** The longest くりあ play of a section is the backbone; straightbet plays only add lines it lacks, so shared lines keep the くりあ OCR and timing.
- **Anime blur doesn't matter.** straightbet blurs the anime clips (copyright), but clips come from the game files and the videos only place them: blurred clips still match at 0.95–0.999, and their subtitles read the same (timing within 0.16 s). straightbet found 4 clips the originals don't show (10108, 10202, 10304, 10305).
- **Route replays.** After a route the player reloads its 分岐発生 line and picks the next option ("…Ver.へ移行"), then the route's card follows. A card for a scene the video already passed starts a new play; the lines from the reloaded choice line up to the card carry no scene, so they can join that line wherever it is.
- **Reply replays.** Dialogue choices are reloaded to show each reply (choice line, reply A, common line, choice line, reply B, common line). A distinctive line that matches one this play already passed is a reload, not a new line. One the play is still adding can never be a rejoin target, or the script would loop.
- **Many-branched sections.** When the 60-node look-ahead misses, a distinctive line can rejoin any line of the same scene that cannot loop back.
- **Each option's own replies.** Every line records each recording's sighting and the line that came next (`_src.copies`). `minor_choices.py` reads the choice in every sighting and sends each option to the line that followed it (`_src.choice.next`); before, both options led to the one recorded path.
- **Card filter.** Scene cards with IF routes (「IFルート：オットー」) were dropped by the 本編-only route filter; both are accepted now. The original videos' cards are unchanged.

Trial build with 22 of 35 straightbet videos: 16 new sections. Mixed sections grow by the other branches and replies: 1002 281 → 580 lines, 1009 95 → 125, 1010 205 → 250, 1014 80 → 88, 1019 147 → 187. There are 194 dialogue choices, 159 of them with each option's own replies. Sections from くりあ only are unchanged except where the larger bigram corpus settles a one-character OCR disagreement differently (1025: ねえ → ねー). Known leftovers: short lines (< 12 characters) are not distinctive enough to rejoin from a distance, so a few straightbet copies stay as separate tails (1009: 5, 1010: 3). The first choice's reply in 1014 picks up the メモリーPT tutorial popup.

### Reading speed (2026-11-19, `docs/notes/x1-coverage.md`, "Speed")

Measured on three straightbet chapter-3 recordings (4.5-7 min), the GPU otherwise idle:
- **Where the time goes.** A 4.5-min video:
  - normalise 27 s (libx264 medium, CPU);
  - OCR 60 s (27-30 samples/s at 6/s; per sample, recognition 18.7 ms, detection 9.5 ms + 3.2 ms preprocessing,
    decoding under 1 ms);
  - segment 0.15 s.

  The lane read slower (10-35 samples/s) whenever a game, video playback or another session's Whisper shared the
  GPU.
- **Adopted.**
  - A line cache in `ocr_video.py`: a line in the same box as the previous sample, with pixels within 6, reuses its
    recognition. +5-26%. No segmented unit changed on the three recordings; at a tolerance of 12 one did.
  - Two reading workers in `batch.sh`: normalising overlaps OCR, and two OCRs read about 15% more than one. Three or
    four add nothing.
- **Rejected.**
  - Detection on 4 samples per call: different numerics, 110 samples changed and one unit got worse (手段 read as 手設).
  - Unpadded recognition batches: CUDA re-tunes every new shape, more than 10× slower.
  - Fewer samples for auto-speed recordings: segmenting くりあ's at 3/s or 2/s lost or changed 16% / 22% of 4,229
    units. `segment_ocr.py` is tuned for 6/s.
  - NVENC for normalising: not needed once normalising overlaps OCR.
  - Whisper (`asr_voices.py`):
    - beam 1, or no timestamps: the same best-matching line for 212-216 of 238 chapter-1 clips, against 235 for a
      re-run of the current settings;
    - batching: faster-whisper batches within one file, and the clips are seconds long.

### A chapter's heavy stages, automated (X4, 2026-11-20, `docs/notes/x4-chapter-pipeline.md`)

`chapter_pipeline.py` runs one chapter's machine-heavy stages after its build:
- publish, backgrounds and points, frame store, cards, motions;
- audio and effect scans, text verification;
- final checks.

`batch.sh`'s chapter lane runs it for chapters 2-8 in order. Detectors that re-read every section (`detect_points.py`,
`check_empty_settled.py`) drift slightly on chapter 1 from run to run, which the lock stops; they now take the
chapter's sections and merge. On section 2512 the results compare with chapter 1's straightbet scenes:
- scene 0.61 / card 0.68 / face 0.68 in the comparison, against 0.40-0.66 / 0.33-0.63 / 0.30-0.50;
- the same best-fit zoom (1.111).

## Recreating the presentation

The viewer replays rebuilt sections with the game's own UI, models and effects. What the server data never said is recovered from the recordings by rendering candidates and keeping the best match, or read directly from the game code and assets.

- **Backgrounds:** each line's background is matched against all 293 backgrounds plus the 457 anime pictures (`adv_pic_*`), on the side strips the character never covers, smoothed with Viterbi so one weak frame can't switch it. The server put the castle town almost everywhere: 1,277 chapter 1 lines were wrong. A chapter's pictures are those of the story parts its clips come from (chapter 1: clips 101xx–103xx, pictures 101xxx–103xxx; only 101xxx were allowed before, so 1003 missed adv_pic_102001). The frame 1 s into a line is used unless it matches no texture and one 0.4 s in does: straightbet taps through, and 1 s in can already be the fade to the next line (1003 at 20.7 s read as a black screen where Subaru stands in the street). Of 45 lines this changed, a visual check of 8 found 6 fixed, 1 still unsure, and 1 now wrong (a fade to black at the very start of a line). Cards on the 45 lines were re-detected on their new backgrounds.
- **Lighting:** each background has a lighting table (`clut_<bg>.asset`: a 32³ colour LUT and a bottom-to-top light gradient), applied to characters by the game's Live2D shader `Rigel-Unlit`, ported from its decompiled GLSL. The game renders in linear space, so the table's colours reach the shader linearised (`Shader.SetGlobalColor`). The first port used them as stored, which turned night blue (024c: 0.33, 0.50, 1.0) into grey: Otto's face (139,153,193) where the game shows (84,128,236). Only the runtime viewport (`_ViewportScaleY/OffsetY`, set by `ColorShiftSetter`) is fitted: on 92 confident lines over 32 backgrounds, by the mean colour of each character's top and bottom halves, (0.7, 0) gives error 10.5 against 12.1 before, lower for every LUT and both recording sources (night blue in the originals 21.7 → 5.9). Re-detecting two night and evening sections with it changed 2 of 351 cards, and scores rose. Backgrounds are not lit: their sprite shader reads none of the light, and unlit they match the recordings' side strips best (32 backgrounds, mean error 16.2 per pixel against 18.6 blended; an earlier fit on 6 backgrounds, with the colours unconverted, had favoured blending).
- **Characters:** for every line the viewer renders each candidate model (outfit variants and generic NPCs included) on that line's background and correlates it with the recording frame 1 s into the line. Placement (size, top, centre) is fitted per character family. Ties between look-alikes go to the speaker's usual character (Julius without his mantle wears a jacket much like Subaru's tracksuit). Characters found this way that the server never names: Ton, Chin and Kan (the three thugs), Elsa and Julius without their mantles, Subaru in a black T-shirt, Al (the helmeted "派手な格好の男"), Puck.
- **Who can be on screen (2026-11-04 redesign):** candidates per line are the section's casts plus the speaker's model. Speakers map to models through the game's own tags: each server line flags its speaking cast slot in `talk_chara`, 31 names in all, agreeing 20/20 with the old hand list. The descriptions used before a character is introduced (猫耳の少女, 黒衣の女性…) are never tagged; `learn_speakers.py` learns them. Voices decide first: a clip's file names its speaker (`advs_emilia_…`) and is placed by its sound, not by who is shown, so a name maps to the speaker on 60% of its voiced lines (??? is voiced by six people and maps to none). Unvoiced names fall back to confident cards on the lines they speak (60% of 3+ lines, margin counted against other characters only, Subaru's card never counted: he is always tagged, so on another name's line he is the listener). Cards alone were wrong for 3 of 19 names, all listeners: 銀髪の少女 and サテラ came out as Subaru (Emilia's confident cards lost their margin to her own other outfits), トン as Reinhard (the thug talks about him off screen). With voices first all 34 learned names agree with `analysis/expected_speakers.json`, the old hand list, which is only a check now (42 agree, 2 too rare to learn). Two fallbacks cover lines where the candidates match poorly (best under 0.6):
  - **Open set:** every other family is rendered once, and the best three get all their outfits. Applying such a pick needs 0.65; of 10 confident open-set picks on fresh sections, the 2 wrong ones scored 0.61 and 0.63.
  - **Pose:** the best two candidates and the speaker are re-scored in each act motion, since a character mid-gesture loses to a stranger standing still (Felt with her hands on her hips in 1042, 0.45–0.55 → 0.73–0.84). Their outfits scoring within 0.05 in the default pose are re-scored too, or an outfit wins by its pose alone: felt_beast01 (cat ears, really worn in 1006) took 1042 from plain felt01 when only it was tried with hands on hips.
  - **Empty screens:** an empty screen is applied when it scores 0.9, or leads every character by 0.15 however low it scores: dark scenes, the bubble and the next-line sparkle pull it down (narration in 1042 at 0.57 and 0.31 kept Subaru on screen; 8 of 8 sampled lines between 0.157 and 0.277 ahead were empty; 196 lines).
  - **Frames:** the browser's `seeked` event can fire before the new frame is shown, and headless runs then scored the previous line's frame now and then (1021 at 341 s: Felt from the line before, where the recording shows Subaru, 0.82 → Subaru 0.91). Detection waits for the frame itself (`requestVideoFrameCallback`). Lines whose result nearly equals the previous line's (152, of which about 1 in 8 had a different frame) were redone.

  Outfits come from the images too. The game has 775 models; chapter 1 casts name only base ones (ferris01, a knight's uniform, where 1015 shows ferris_dress01). Outfits of the families in chapter 1 are extracted when the recordings show them; event costumes (swimsuits, kimono, Christmas, festival…) and alternate idles of the same outfit are left out, since look-alikes only add ties. The motion check found one missing: Julius in Subaru's jersey (`julius_jersey01`, 1025), which had come out as julius_mantleoff01 (a dark jacket); with it, 21 lines in 1025 change and score 0.87–0.94. An outfit must beat its family's runner-up by 0.035: distinct outfits win by 0.039 or more, look-alikes sharing head and hair stay at 0.033 or less (emilia_nemaki03 vs emilia01). A model without a default pose is compared at the start of its first act motion. Placement refits judge each sample with the family's outfit that matches best.
- **Every model on every line; placement from the client (2026-11-18, `docs/notes/cards-all-models.md`).**
  - **Candidates.** Candidates taken from the server casts let a cast member beat a character the casts never name (a thug read as wilhelm_weapon02). Card detection now scores all 304 story models on every line (`&brute=1`). Two exclusions:
    - the `ui_subaru_*` models, which are interface models;
    - a model that changes under 5% of the card region on that background.
  - **Speed.** A model's default-pose render depends on the background, framing and model, not on the line, so it is rendered once per background and reused: 17 minutes for chapter 1 on 4 pages. A colour-histogram shortlist was measured and not adopted: 78% recall at 8.
  - **Placement.** The client sizes each model with `CH_top` of `AC_base_<id>.prefab` (`Stella.Common.Live2D.Util`), which with the model's moc3 canvas gives height, top and centre in card units. The card camera maps 266.67 px per unit (1440 / 5.4) about x 540, y 723.
    - That reproduces the 25 fitted family placements within about 2% (kan 1,820 against 1,850 fitted, ton 3,004 against 3,000). Only poor fits disagree (citizen_man, rowdy, chin).
    - Every model now has its own placement (`placement_client.json`, `viewer/tools/extract_placement.py`).
    - On 314 test lines, confident readings go from 140 to 174 against the fitted placement.
    - Newly found: green01, greenmama01, soldier01, citizen_beast01, rowdy01/02.
  - **Outside picks.** A pick from outside the line's cast families needs 0.8 (`OPEN_SET_MIN`, was 0.65).
  - **Still open:** Reinhard read as julius01 (1007:83); the hooded Felt (no model); the bald thug of 1002:26.
  - **Motions under client placement.** On real-client truth the D6 matcher picks better with client placement:
    - groups, every pick: ×1 93/99 (was 92), ×5 45/47 (was 42);
    - at lead 0.006 it is confident on more lines (×1 89/93 against 82/83, ×5 37/38 against 32/32), at a slightly lower ×1 precision.
    - On the story recordings, 2,979 of 5,201 lines are confident (was 3,245 of 5,148); the sighting leads are distributed as before.
- **Chapter 1 locked; outfits along the scene (2026-11-18, `docs/notes/ch1-lock.md`).**
  - Outfits flipped inside scenes 319 times: near-twins winning by 0.003 (subaru_petelgeuse01, mimi/elsa after20y01), and Emilia's pink outfits where the frames show her white one. With only the top two scores kept, the outfit shown was often not in the data at all (emilia01 trailed by 0.01-0.03).
  - `cards.json` keeps every outfit's score of the winner's family. Outfit groups are complete-linkage. A scene's outfit is a path over its lines (switch 0.1, non-base bias 0.005). Posed readings give no outfit evidence: only the best few outfits were posed. A run away from the base needs 2 readings leading it by `OUTFIT_TIE`. Outfit changes inside scenes: 319 -> 13.
  - felt_beast01 (cat ears) is right in 1006/1007: the "hooded Felt" with no model. It went in by hand, since the ears move the score only 0.01-0.05.
  - Chapter 0-1 is locked: hand corrections go in `analysis/overrides/lines.json`. `apply_detections.py` refuses to change a locked section unless run with `--relock` (`analysis/overrides/ch1_lock.json`). `ch1_review.py` lists what is left for the manual pass.
- **Lines the build dropped (2026-11-18, `docs/notes/d9-missing-lines.md`).**
  - The OCR reads a thought line's brackets as ASCII `( )`, the dots of a closing `……` as `…….` and a wave dash as `~`. `assemble.good_unit` (90% Japanese) dropped short lines for them (117 units: every death-loop thought in 1024-1029), and `build_sections.key` kept them, so two recordings' readings of a short line did not match (parallel copies, unlabelled forks). Both now treat them as punctuation: +91 lines, 15 old duplicates merged.
  - Story clips "heard nowhere" next to a movie line are the movie's voice-over (18 of the 46), not missing lines.
  - `find_dropped_units.py` lists reading units no published line holds; `rekey_ids.py` translates the ids every newer detection file stores after a rebuild.
- **Scene links, three-card cast, Latin and digit lines (2026-11-19, `docs/notes/manual-overrides.md`).**
  - 41 FINISH lines sat before their section's last scene. 11 are route jumps: a section in the master data's next list starts at the following scene (1002 scene 23 -> 1026 at 24), and the viewer follows them. 31 were gaps: in a 全選択肢 replay the recorder plays reply A, reloads, plays reply B and goes on, so A's path stopped. They are linked by override (`links` in `analysis/overrides/lines.json`): 12 twins (A's last line repeats a line on B's path), 15 parallel replies, 3 links the build lost, 1 from server data. Two gaps had been skipping ahead to the next section (1004:63, 1010:221). `find_dead_ends.py` lists jumps and gaps for any chapter; `links` can also drop a false branch (7: copies, the newer client's tutorial screens, line-1 forks).
  - Three characters on screen: the client's `UI_CharaPosition` Chara3 clip puts entries at x -1 / 0 / +1 (scale 0.5), about 0.25 / 0.5 / 0.75 of the panel; the server data never has more than two. 1001's thug trio (kan01, chin01, ton01, left to right) matches it in the frames (0.24 / 0.48 / 0.79). A `character` override marks the line `_src.shown`, so the viewer draws every entry.
  - `assemble.good_unit` now counts digits and all-capital Latin words as Japanese when the unit has a speaker tab (battle and menu text has none, or mixed case). +9 lines (「NPCモブ」 ×2, 「聖金貨5000枚」, 「2対2」, 「3人でしたけど」, 「4倍強かよ」 ×2, 「――？何言ってんだ？」, 「FOE」), nothing else changed. The OCR reads 「――」 as 「4」 (two lines fixed by hand).
  - `build_sections.py` reads only the recordings of `archive/playlist_sb.txt`: chapter 2's recordings share `archive/ocr_units` and must not reach chapter 1's build or its bigram corpus.
- **Motions:** the game plays a scenario motion once, then loops its `_w` variant. Per line, detection picks a newly started act motion, the previous motion carrying on, or none.
  - Correction (V3, 2026-11-16), from each model's AnimatorController:
    - the next state is whatever the controller names, which is not always `_w` (240 exits over 93 models; subaru01
      `act_unazuku` returns to `act_normal_w`);
    - acts crossfade in over 0.25 s and leave at 0.9 of the clip with a 0.1 s blend;
    - a card that comes on starts in `act_normal_w`.
  - The viewer follows `viewer/public/live2d/motion_graph.json` (`viewer/tools/extract_motion_graph.py`); see
    docs/notes/v3-motion-continuity.md.
  - D6 (2026-11-17), motions as trajectories (`docs/notes/d6-motions.md`):
    - **Speed mode.** The client sets `Time.timeScale` to 5 in speed mode, so straightbet's motions run five times
      faster in recording time. One-frame detection at 1 s of recording (5 s of game time) had compared the loop with
      the act at 1 s, on 3,922 of 5,161 card lines.
    - **The matcher.** A hypothesis is now a pose over game time: an act and its controller chain, the previous motion
      carrying on, the idle loop, or any loop. It is scored at 8 moments.
    - **Offsets.** The offset from a line's reference time belongs to the source: くりあ −0.3 s, straightbet +0.8,
      client ×1 captures +0.4.
    - **Applied** where the decision leads by 0.015:
      - truth from the real client (new captures `mlong_x1` / `mlong_x5`): 48/49 at ×1, 16/16 at ×5;
      - held-out くりあ against straightbet sightings: 57/60 agree;
      - 2,256 lines applied, 1,136 changed.
    - **The ×5 client.** On auto it shows each bubble for only ~0.1 s per line, and turning AUTO on resets speed mode.
    - **Second pass.** Every sighting of a line is scored, and a line takes the class its confident sightings agree on:
      - thresholds per speed: ×1 0.015, ×5 0.01;
      - one act dominating a card's lines in a recording is treated as a bias;
      - applied on 2,753 of 5,148 lines;
      - on the whole chapter, the two sources' confident sightings agree on 86%.
    - **Renderer-fidelity settings (2026-11-18).** The production run now renders with the clips' eased curves, the
      refitted client framing and half-size anti-aliased renders (`&ss=1&ssres=0.5&smooth=high`, 114 minutes). Same
      offsets and leads (the くりあ offset refit is flat under the new settings; the framing refit is confirmed on the ×5
      truth, 40/47 against 36/47). Applied on 2,321 lines (was 2,753): straightbet story footage clears its lead less
      often (51% → 41.5% of sightings), although on the ×5 truth the new renders are more confident. On truth the new
      renders keep their accuracy down to a lead of about 0.006 (docs/notes/d6-motions.md).
    - **Variant groups (2026-11-18).** Acts whose renders differ by at most 0.01 at the production moments are one class
      (`motion_variants.py`, 43 groups on 19 cards: exact twins such as odoroku/odoroku2 and the named variants), and the
      leads are 0.006 at both speeds. On real-client truth: x1 82/83, x5 32/32. Applied on 3,245 of 5,148 lines. The other 1,903 lines take D6's best too, marked low (truth below the lead: 10/16 and 10/15, against 9/16
      and 5/15 for one moment); they had kept the one-frame decision, which for straightbet read the wrong game time.
    - **Scoring variants did not help.** Pixel-weighted and mean-deviation scores gave no more coverage at the same
      agreement. The deviation scores are best on the clean client captures but disagree across sources.
    - **Noise compensation did not help.** Tried at matched coverage: blur against compression, per-channel
      normalisation, eyes and mouth as unknowns, per-line alignment, a per-recording shift/zoom calibration (43
      recordings, `archive/detect/motion_calib.json`), dropping choice-overlay moments. None beat the plain score on the
      held-out half. The real-client captures need no alignment and still fail only by near-ties, so the limit is how
      alike the acts render and how our renderer differs from the client, not recording noise.
    - **Framing per recording** (from the calibration): くりあ 06–08 sit 7 px higher than 01–05; about half the
      straightbet videos sit 8–12 px higher with 1–2% smaller zoom.
- **Empty screens against the recordings** (`viewer/src/bg_check.js`, `run.mjs detect "bgcheck=1&placement=keep"`,
  2026-11-17). On lines read as a settled empty screen, the recording 1 s in is correlated with the background rendered
  alone, on the card region; 155 lines, 80 per source:
  - **くりあ:** median 0.933 as card detection renders it, 0.980 with both images blurred (5×5).
  - **Straightbet:** 0.614 in the くりあ framing that card detection uses for every line, 0.915 in its client's framing
    (background zoom 1/0.9), 0.977 blurred. So card detection has scored straightbet's ~3,800 lines against a background
    11% too small.
  - **Blurred, all non-fog lines:** quantiles 0.91 / 0.95 / 0.977 / 0.992 / 0.996 (10 / 25 / 50 / 75 / 90%).
  - **The worst:** dark interiors (`adv_bg031b_stealshop` 0.956 median, 40 lines), the dark forest, and two anime stills
    (0.66, 0.88).
  - **Black fog lines:** 0.17–0.34; the fog's simulation is far from the client's.
  - **The per-recording motion calibration** (fitted on characters) lowers the empty-screen match (くりあ 0.933 to
    0.897). So its offsets are card placement, not background framing.
- **Screen effects:** the near-black lines while Subaru is dying are the previous background under `adv_ef_black_fog`, a Unity particle effect (black puffs on a ring). Its Animator states (light / heavy / stop) set particle parameters, decoded through Unity's CRC32 property hashes. Telling fog from a real black screen: any light in the middle of the frame.
- **Effect prefabs and playfx (D4, `docs/notes/d4-effects.md`):** the 79 `adv_ef_*` prefabs and `lensflare01` are inventoried by `viewer/tools/fx_inventory.py` (particle modules, materials, textures, animator clips, `ParticleAutoDestroy.m_keepTime`). Event residuals (frames unlike both the line's and the previous line's settled picture) of all 8,257 sightings are in `archive/detect/fx_events.json`; the card change dominates them (67% of plain card-change lines), so only one class separated cleanly: the **item cut-in**, `playfx,adv_cutin_item<NNN>` (the item's own picture, centred, `ADV_cutin_in` slides it in over 0.5 s), identified by template match against the 90 item pictures (44 sightings, 37 lines, 7 items, best 0.90-0.98 vs runner-up < 0.80; all 7 two-sighting pairs agree), slot 2, starting 0.108 s per character + 1.5 s after the line's key at x1. Applied (`commands.json` class `playfx_cutin`) and played by the viewer. White flash, slash, ice barrier and the other effects are unassigned (no prefab evidence; the prefabs share textures). The 'fade_white' whole-screen white fades are the newer straightbet client's, not script.
- **Commands played (V1, 2026-11-16, `docs/notes/v1-effects.md`):** `quake` moves the card view by the controller's clip curves (values from `adv_in_game_ui.prefab`). The nine playfx prefabs in the data are simulated by `viewer/src/fx.js` (Shuriken in 3D, mesh particles, sheet frames, sorting fudge, a dissolve stand-in), and each was checked frame by frame against the real client's library capture. explosion01's black smoke still draws under its yellow wash. The fog follows `playfxstate` (trigger 0 → state a, inferred).
  - flash02 is drawn under the UI: the client's buttons and bubble stay over its white.
  - Why commands drew nothing in the client:
    - `lensflare01`: its root is saved inactive, and nothing activates it.
    - `attack_02/03`: `playOnAwake` is off, and `PlayFX` never calls Play.
    - Wipes: they load only from `Resources/Prefabs/Transition`, which has 20 names and not `adv_ef_flower_wipe` or `adv_ef_black_fade`.
    - `profileset,off`: it sets PPS and CLUT to the literal name `off`. No such assets exist, so the CLUT is never reset.
    - Most of the other "no onset" classes do draw.
- **Background effects:** prefabs carry particle systems (dust, light rays, snow, rain) and flow-map / distortion shader quads (water, flags), simulated for all 25 backgrounds that have them.
- **UI:** scene title cards, the memory points bar (read per line from the recordings), the character-switch dissolve (blur hold ~0.3 s), choices (below), TextMeshPro line spacing and auto-size all reproduce the recordings to within a pixel.
- **Timing:** text types at 10 characters/s, auto mode waits `chars × 0.1 + 1.5 s`, and a voice is cut when its line advances. The slower wait-for-voice behaviour belongs to a full-voice mode the recordings don't use. The speed mode (×5 in straightbet's recordings) scales only the game's clock: clips play their full length (10203: 25.3 s, up 28.5 s), and voices and music match their files at ×1. Comparisons time a clip by its own length against the gap to the section's next line (its subtitles are text on screen too); at ×5 the clip time was counted five times over, which looked like clips stalling (122.7 s for a 23.4 s clip).

### Choices

- **Points and labels from the wiki (2026-11-12, D3, `docs/notes/d3-choices-wiki.md`):** 204 options got their `gain_points` and 12 their label from the fan wiki's list (`archive/external/choices_ch1.json`) through `archive/detect/choices_wiki.json`, only where the recordings confirm it: the bar's change equals the value (16 options, magnitude verified) or the bar's arrows show the same sign pattern (the rest; magnitudes are the wiki's). `_src.wiki_choice[index]` keeps the source URL, status, evidence and what the build had. 8 conflicts and 38 unverified options keep our values (listed in the note); where the arrows contradict the wiki ours stays.

Dialogue choices and route choices (分岐発生) are the same game UI (`ADVChoice` per option, `ADVHandle`, `ADVSlider`, driven by `ADVSliderManager` and `CardBehaviour`), checked frame by frame against 02 9:56–10:04 and 01 8:31–8:46. The viewer plays the game's own clips (76 extracted: `adv_subaru_tell_*`, `adv_choose_handle_*`, `adv_slider_base_*`, `adv_tell_large_*`, `adv_appearance_branch_*`, including the `_pressed` states):

1. **Open:** both options with labels above small portraits. The band spans the whole screen, wider than the SafeFrame. The handle is centred on it: the Slider stretches it over the band's height, at value 0.5. Labels carry the unread pink corner (the 既読 badge without its text). Route choices also show the 分岐発生 banner.
2. **Press** (1.8 s before the line goes out): the scene shrinks into a white-framed card (panel rows 188–1005 at 0.661, framed at x 140, y 360) over the blurred, darkened background, and the slider switches to its pressed clips.
3. **Drag:** the handle goes 576 GUI units out. Past an option's collider (340 out), its Subaru grows and its line opens in the large bubble (`adv_tell_large_l/r`, not a copy of the speaker panel).
4. **Release** (1.5 s): the card falls away and the slider leaves.
5. **Decide** (1.2 s): the bubble's flash and edge lines.
6. **After:** the bubbles go out, the screen stays blurred and empty for 1.9 s, then the next line's card comes back.

Fixes this needed in the UI layer:

- RectTransform rotations: the prefab dump now records `localRotation`. The decide lines run along the bubble's slanted edges, and 180° turns mirror nodes.
- Clips animating `m_SizeDelta.x` and `m_Pivot.x`.
- Scaling about the rect's pivot.
- The two layout groups laid out by hand: the label row (`HorizontalLayoutGroup`) and the reply text (`VerticalLayoutGroup`).
- The left label's stale grey prefab colour, which `ColorSelect` overrides at run time.

Route choices store their labels in `msg_quote_subject` and Subaru's line in `msg_quote`, as the server's 161 route branches do; `minor_choices.py` reads both kinds. On 1014 lines 1–40 the change moves only the choice line (scene 0.82 → 0.88); every other line scores the same.

## Client behaviour read from code

`libil2cpp.so` (APK 1.19.7, arm64) was decompiled with Ghidra 11.4.3 and the Il2CppDumper labels (2026-11-12). The full specification, with the function and address behind each claim, is `docs/client-spec.md`; the pseudo-C is in `analysis/decomp/` (git-ignored; `tools/ghidra_work/run.sh` regenerates it, on the JDK 21 bundled with Android Studio because Ghidra does not start on JDK 24). What it changes:

- **Commands:** a `command[i]` string is lower-cased, `<br>` becomes a newline, quotes are deleted, and each line is split on commas. Several commands can share a slot and run in sequence. `quake` is the command; `cardquake`, `cardquakemiddle`, `cardquakeloopon/off` are its first argument, followed by size `S/M/L` and direction `H/V`.
- **Slots:** `command[0]` runs after the line's background, music, sound and characters are set and before the card; `command[1]` after the card has come in and before the text; `command[2]` after the text is set and before the wait for the player. Nothing runs when a line is left. Read from the disassembly of `Director`.
  - `command[2]` starts when the typing ends, not with the text. Evidence: a slot-2 cut-in in `cl_lib_b00` shows at 1.37 s on a 13-character line, and a slot-2 `wait,N` gives an interval of 0.101 × chars + N + 0.05 s on 178 library lines (2026-11-16, `docs/notes/v1-effects.md`).
  - In the recordings the slot-2 effects come a further 0.9-2.0 s (median) after the typing, with the bubble still up, and their lines last typing + 4.1 s (plain lines + 2.2 s). Only `wait` gives that: `tap` hides the bubble and is never released in auto mode (`probe_tap`). `slot2_waits.py` writes `wait,<before><br>effects<br>wait,<after>` on the 18 lines with an x1 sighting (2026-11-16, `docs/notes/v1-followups.md`); 157 lines seen only at x5 have no measurable wait, and 15 effects that come after the bubble has gone belong to the next line's start (listed, not moved).
- **Wipes (2026-11-16, client probe `probe_wipe`, disassembly of `CommandUtil.Wipe` and `WipeMediator.Play`):** the prefab is `args[1]`. `wipe_adv_effect` plays the bundle prefab named in `args[2]` through `WipeMediator`, so the form is `wipeout,wipe_adv_effect,adv_ef_flower_wipe` (a pink petal wipe in the client). Any other name is one of the 20 built-in transitions in `Resources/Prefabs/Transition` (`WipeAPI`). An empty or unknown name draws nothing and the line goes on, which is why the 2026-11-15 library tests (bare `wipeout`, `wipe_adv_effect,fade_color_black`) showed no wipe. `wipe_side_l` is the recordings' mid-scene sweep: black comes in from the right and leaves the same way. It is a rule-texture fade (`UI-Fade-Texture`, `_Scale` 5, gradient in the alpha of `wipe_side_L`, 450×600) whose threshold eases over 0.65 s, with a 0.3 s black hold between `wipeout` and `wipein`. `cover = clamp((rule(x) − 1 + 1.2p) × 5, 0, 1)` reproduces every frame of the capture within 0.08. `adv_ef_black_fade` has no wipe component and draws nothing as a wipe.
- **Black fog states:** the controller's Any State transitions map trigger "0" to `ADV_ef_black_fog_a`, "1" to `_b`, "2" to `_c`. In the client, `playfx,adv_ef_black_fog` builds a vignette over about 4 s: the top and the right side go black, the centre stays clear, and the bubble and buttons stay over it. The next line without the command clears it at once (`cl_probe_fog`).
- **Characters:** an empty `character` hides everyone. A non-empty one hides every character not listed and keeps the listed ones. `talk_chara` only chooses who lip-syncs.
- **Live2D layers (2026-11-17, `Stella.Live2DMotion.Motion/LipMotion/MotionBehavior`, disassembly of `CalcTalkTime`, `SetAnimKey`, `StopAnim`; controller `AC_<id>_ver2`):** the controller has 10 layers, all override layers. Layer 0 `motion` has weight 1; `face`, `add_motion`, `cheek`, `talk` and `option`–`option05` default to 0.
  - `Motion.PlayMotion` splits a slot's motion on newlines (per character), then on commas (several names per character). It first sets `face`, `cheek` and `add_motion` back to weight 0 (`ClearLayerWeight`). Each name goes to the layer its name contains (act→motion, cheek, face, talk, option) at weight 1, with its trigger. For an act it also triggers the matching `face_*` state, but the face layer stays at weight 0, so that is invisible.
  - **Corrected 2026-11-24:** this entry used to say that the server data's motions are all `AC_<id>_act_*` (20,103 names, never two in one slot), so that only the act and talk layers are ever visible in the story. That is wrong. Face layers (`act,face` in one slot, or a face motion alone) are valid story data and are used; the review matches faces with them (`review_lines.py facelayers`). Do not use the old claim to rule out a face layer or a cheek layer. Blush is also part of many acts (`ParamCheek` in 1,821 of 2,321 act clips).
  - Text lip-sync (`LipMotion.PlayForText`): `StartAnim` sets the talk layer to weight 1 at once and triggers `talk_normal`. That state crossfades over 0.25 s (Any State) from `face_talk_off`, whose mouth is closed, to `face_talk_normal` (3 s loop, `ParamMouthOpenY` only).
  - The talk runs for `CalcTalkTime` = max(0.1 × characters, 0.5) / `ADVPlayer.GetTimeScale()` seconds of game time (`WaitForSeconds`; constant 0.1 read at RVA 0x2142f64). `GetTimeScale` is the speed mode's scale (5), or 1 when the speed mode is off or a card is being chosen. So at x5 the mouth moves for a fifth of the game time it moves at x1.
  - At the end, `StopAnim` triggers `talk_off` and sets the weight to 0 at once: the act's own mouth is back.
  - The `option` layers fade their weights with a sine ease (`MotionBehavior.ChangeLayerWeight`, 0.25 s); the story never uses them.
- **The option layer in the story: the prisoners' collar (2026-11-24, `docs/notes/face-gaps-investigation.md`,
  `collar-map-3056-3059.md`):** every prison model has `AC_<model>_option01_on/_off` (one PartOpacity curve hiding the
  leather collar; Subaru: `AC_subaru_prison01_face_option05_off`). The recordings take the collar off at 3053:131
  (Zelga), 3057:92 (Otto) and 3059 from #87; 3054 is collarless, 3056 and 3058 keep it. The data had no option
  names; the chapter 3 merge appends the option to each prison card's motion on those lines (`ch3-collar`, 288 lines,
  only models with "prison" in the id: `zelga01` and `rem_pokerface01` have an `option01` that is something else). The
  viewer now has the option layer: a name containing `option` goes to it (`Animator.playOption`), `clearFace` leaves
  it, it holds across lines, and the player plays a line's option names whatever it chose for the act (a rebuilt line
  with no detected act would otherwise drop them). Checked on 3053:132/133 renders: the collar is gone as in the
  recording.
- **Mid-section FINISH in chapter 3 (2026-11-24):** of the self-links noted after the review, six are route ends in
  END scenes (3041:97/140/170, 3051:164/262, 3211:141: a hub talk's last line); 3022:39 was a gap (reply A parallel
  to B's #40) and links to #41.
- **Choice face icon:** the stat with the largest absolute `gain_points` value decides it (ties go to the lowest index, order 知力, 勇気, ノリ, 魅力); positive is `up`, zero or negative `down`. Suffix `_01` while the option is being selected, `_02` at rest, `_03` on an IF route.
- **Voice:** starts when the text panel is set, between `command[1]` and `command[2]`. `stopbgm` fades over 1.0 s. `wait` is in milliseconds and is skipped in speed mode.
- **Viewport:** `ColorShiftSetter.Repaint` writes `_ViewportScale/ScaleY = 1` and `_ViewportOffset/OffsetY = 0` (checked in `Stella.Graph.ColorShiftSetter.c`). The fitted (0.7, 0) above therefore stands in for something else. `DearFadeInOut` holds the same four property IDs and has not been read; it may be the other writer.
- **Not found:** no reader for `quote_voice`, `position`, `is_root`, `battle_stage_id`, `BranchData.type`. Timing values that live in prefabs (text speeds, auto-mode margin, quake sizes, animation lengths) are listed in the specification and still have to be read from the prefabs.

## Measuring against the recordings

- **Renderer fidelity against the real client (2026-11-17, `docs/notes/renderer-fidelity.md`, `viewer/src/fidelity.js`).** On our own scenarios captured in the emulator, with the true motion and a ±0.4 s time search, comparing at 407×540: scene 0.976, card 0.971, face 0.932 on the held-out cl_mlong_x1. The normalisation ceiling (original 1080×1920 capture against the normalised recording) is 0.998.
  - Fixed: rendering at the client's own 1080×1440 and then scaling down removes the dotted, aliased outlines (scene 0.951 → 0.963). Detection still renders at 204×272.
  - Fixed: the client framing was refitted (background 1.1096, card layer 1.002, +1/−5 px; scene → 0.974) and is now `CLIENT_FRAME`'s default.
  - Fixed: the motion curves are now the clips' own eased cubics (`viewer/tools/rebuild_motions.py`, all 5,801 clips). The extractor's straight lines were off by up to 9.6% of each curve's range.
  - Left: the street background's animated flag (its phase is unknowable), and fine detail around the eyes (0.92) and mouth (0.86). Fitting every face parameter per frame gains only 0.008, so the cause is not parameter values.

`?compare=<items>` plays on auto at ×5 and compares each line with the recording: frames at several moments into the line (0.5, 1, 1.5 and 2 s of game time while the line is up in both; one frame alone mostly measures where a motion happens to be), text, speaker and on-screen duration. Items are whole sections (`1028`), line ranges (`1028:170-186`) or scenes (`1028@3`); ranges and scenes keep thumbnails, which `analysis/scripts/compare_sheet.py` draws, and `compare_delta.py` diffs a report against a full run.

Runs go through `viewer/tools/run.mjs` (`npm run compare --prefix viewer -- 1028@3,1029@2`): it builds the viewer, serves it and drives headless Chrome, so nothing depends on a browser window (a covered window throttles timers to ~1/s) or on the dev server (a reload restarts a run). Headless runs are several times faster than the browser pane (8 lines in ~12 s). Instead of full comparisons (hours), changes are checked scene by scene.

Last full run (v4, before the latest work), 1,354 lines:

| Check | Match |
| --- | --- |
| Speaker | 99% |
| Bubble image | 98% |
| Text | 93% |
| Timing (±25-33%) | 91% |
| Scene image (background + character) | 65% clear, mean correlation 0.74 |

Since then, re-checked on ranges (scene correlation, v4 → now): 1029:1–60 0.75 → 0.81, 1010:1–60 0.75 → 0.84, 1014:1–40 0.83 → 0.85, Puck lines in 1019 0.74 → 0.83, Ricardo lines in 1010 0.54 → 0.67, fog lines 0.49 → 0.58, the second route of 1002 (never reached by a full run) 0.69 → 0.78.

Remaining gaps:

- **Motions (fixed 2026-11-04).** Until then motion detection was mostly broken: a motion that once failed to load during a long run was cached as missing, scored as the unposed model, and the first motion in the list (`bikkuri`, a startle) won the tie, on 1,142 of 1,366 lines in the v4 detection. Two causes, both fixed: failed requests were cached (now retried and never cached; a motion that does not load is skipped), and a Live2D model instance can silently stop updating its drawn pose after many renders (detection now loads a fresh instance per line, with a per-line check that different motions render differently). Clean motions are applied; a motion that confirms the scenario's own is now played too, and a detected "no new motion" starts the idle motion, as detection assumed. On 1010, 1025 and 1029 (4 moments per line) this took lines with a clear scene match from 384 to 410 of 458.
- **Pose and expression within a line.** Beyond which motion: the motion phase, blinks and mouth differ. Picking a phase per line gains only ~0.03, and "no new motion" (idle) is often right but has to keep the previous loop playing rather than restart the idle motion.
- **Fog density.** The recordings' fog leaves the middle much darker than the particle simulation does; nothing in the effect's data explains it. (2026-11-16: largely the fog's main system not being drawn (noise NaN, V4) and state 1 missing from the data. What is left: fog lines 6–8 levels from the recordings against 3–5 elsewhere.)
- **Dark scenes** (the prologue forest) correlate poorly because there is little contrast to compare.
- **Choices:** the face suffixes `_01` (selecting) and `_03` (IF route) are not drawn (only `_02`; the faces come from `gain_points`, 204 options now have the wiki's values), the handle's glow, the points-bar sparkle after a choice and the Connecting mark are not reproduced; the card's shrink and fall are fitted to the recordings, not decoded from `CardBehaviour`; reply voices are unknown.
- **Branching sections** are only partly covered by a full run (it follows one route).

- **Baseline triage (2026-11-13, `docs/notes/v-baseline-triage.md`).** The low scene scores on straightbet references are mostly the comparison: the same 286 lines of 1019/1014/1021 pass 93% against くりあ and 47% against straightbet, and none passes against sb that fails against くりあ. The sb recordings show background and character about 1.11x larger about the panel centre on most videos (UI unchanged; kr/sb frame pairs fit best at scale 0.90 on 45 of 49 lines of 1019); `row.fit` measures it per video (sb pass 47% -> 65%, kr 89%). Of 60 failing sb lines, 18 are this framing, 11 are borderline lines that pass on a re-run (scene SD 0.07 per line), 7 choice UI/popups, 17 data errors (Subaru butler suit as the jacket, missing/stale cards, missing anime pictures: `archive/detect/compare_triage.json`), 4 pose. The text check compares verified text with OCR: its 7% failures are the OCR's (title dash, a sparkle read as `.`). `?compare=` gained `ref=sb|kr` (paired experiment), `~all` (every route; 1002 and 1004 fully covered, 578/578 lines) and `merge=`.

### First commands recovered (D4, 2026-11-12, `docs/notes/d4-junction-wipes.md`)

`archive/detect/commands.json` (from `detect_commands.py`) puts `setjunction` (24 lines, slot 2) and `wipeout` / `wipein` (8 lines, slots 0 / 1) into the data; apply_detections.py writes them (`_src.commands`, `_src.data_command`). The banner appears with the choice UI (client: `setjunction` only sets a flag that `View.ShowUI` reads), so timing cannot give the slot. 13 of the lines are route choices the rebuild had not marked (choices without a choice record). Wipes: only mid-scene black runs with a ramp and the text bubble held count (engine: clip lead-ins, scene and section changes, fades that take the bubble along); 8 of 9 wipe sightings are a black edge sweeping in from the right, prefab unassigned (bare `wipeout`/`wipein`), length fitted 0.55 s. The wipe starts when the previous line's auto interval ends, so it is command[0] of the following line. Viewer: `viewer/src/commands.js` runs the three slots.

### Outfits per scene, empty screens (D5, 2026-11-15, `docs/notes/d5-outfits.md`)

Outfits are decided per scene by vote of the confident card readings; outfits the detector cannot tell apart (they tie on
15% or more of the lines where either wins, e.g. Emilia's five) form a group that never switches. A tie used to go to the
server's id even when it was not one of the tied outfits, which showed Subaru in his jacket through the butler scenes
(799 lines changed; section 1016 scene 12/79 -> 30/79). A confident empty reading whose frame is settled
(`check_empty_settled.py`) clears the cast (98 lines). One `apply_detections.py` run now reproduces the published data;
`transplant_metadata.py` is retired.

### `character` is the card on screen (D5, 2026-11-17, `docs/notes/d5-shown-cards.md`)

Every line now lists at most one character, the card the recording shows. Before, 4,453 ch001 lines listed 2–4,
which the real client draws side by side. `apply_shown_cards` decides each line:
- a confident card reading: that card;
- a settled empty reading, an anime picture or narration: nobody;
- otherwise the speaker: their cast entry, or the section's most-read outfit of that character when the cast lacks it;
- a speaker label with no known character: the previous line's card.

The speaker's character comes from two sources:
- the readings (`speaker_families`): at least 3 clear-cut readings, and an outfit runner-up of the same character no
  longer counts against the margin;
- the server data's own speaker flags (`tagged_speakers`).

When they differ, the one the cast lists wins. On read lines, with the mapping learned on one half of the sections and
tested on the other, the speaker is the card 98.6–99.1% of the time when in the cast and 98.3–98.6% when not (it was
94% and 69–79% with the readings-only mapping and its margin bug). The viewer now draws rebuilt lines from `character`,
as the client does (so it shows the scene's voted outfit, not the per-line reading). On the 8 most-changed scenes, the
mean scene score on changed lines went from 0.549 to 0.567: speaker lines 0.315 → 0.381, narration 0.33 → 0.45. Card
lines dipped slightly, 0.692 → 0.685, from voted outfits against per-line readings.

### Story stills (2026-11-17, `docs/notes/stills.md`)

The game has 94 full-screen story CGs (`adv_still_*`, 3:4), besides the 455 square anime pictures (`adv_pic_*`).
Background detection never tried them. They are framed like backgrounds, and 16 appear in chapters 0–1, on 147 lines.
The client takes a still as a `bg_picture` (`NormalizeBGPath` → `Still,adv_still_NNN`) and shows its text in the
illustration panel (`ShowTextPanel` index 2). It does not hide characters there, but the recordings show none, so
still lines list nobody. On 1013@5's 22 still lines the scene check went from 0.085 to 0.65.

### Recording frames: a frame store, and straightbet's stretched frames (F4/F5, 2026-11-17, `docs/notes/f4-f5-frame-store-shards.md`)

- Detection and comparison read recording frames from `archive/frames` (`frame_store.py`, served at `/frames`), not
  by seeking video. Seeking cost 149 ms a frame, the store 11 ms. Card results match the seek path within run-to-run
  noise (257 lines: 256 same card, the other an exact tie; 253 same motion against a noise floor of 255).
- **The browser draws straightbet's normalised recordings stretched.** They carry SAR 405:407, so Chrome's natural
  size is 1920 × 1085, and the panel crop loses the bottom 5 rows. That covers every browser-side measurement of
  `sb_*` footage: detection, comparison, and the placement and framing fits. Python reading the stored pixels sees
  1920 × 1080. The store reproduces the browser (0.11–0.15 grey levels from its pixels before JPEG, 1.1 after).
- The browser shows frame floor(t · fps) at a seek time, decoded as BT.709 limited range.
- **Parallel pages.** `run.mjs --workers N` runs N pages. Full chapter card detection takes 13 minutes on 4; comparing
  3 scenes took 3.0 minutes on three pages against 7.6 on one, with the same results within noise. Detection is mostly
  rendering; comparison is mostly the viewer playing in real time.

### Publishing is a function of the build and the overlays (F2, 2026-11-17, `docs/notes/f2-f3-reproducible-publish.md`)

`apply_detections.py` used to edit the annotated files in place, so the published data carried history:
- cast entries from old card readings and outfits from old votes;
- a wiki overlay made against data that already held its values (87 options came out unapplied on a fresh build);
- an outfit tie broken by Python's hash seed.

It now starts from `archive/scenario_build` every run. `reconcile_choices.py` reads "ours" from `_src.pre_wiki`, and
ties go to the first by name. Two runs are identical, and an independently rebuilt skeleton plus apply equals the
published data. `pipeline.py status` lists stale stages; it found `empty_settled.json` behind the card re-detection.

### Effect library from the real client (S4/D4, 2026-11-15, `docs/notes/s4-fx-library.md`)
- The real client played every effect it has: 80 playfx prefabs, playfxstate 0/1/2, quakes, wipes, profiles,
  cut-ins and misc commands. That is 8 batches, 435 lines (`make_fx_library.py`, `fx_library.py`).
- Client behaviour seen:
  - a named playfxstate state hangs the client;
  - `playfx,adv_ef_flower_wipe` stops the next line;
  - `cardout` destroys playfxstate effects;
  - `profileset,off` left sepia on;
  - no wipe draws in the tutorial-mode client (the recordings do show sweep wipes);
  - a second section after `AdventureFinish` blocks.
- Line timing joins pieces split by text reflow. Every capture now gives exactly its expected line count (s1002_r1:
  155/155, was 181).
- V2 (2026-11-16, docs/notes/v2-client-calibration.md):
  - **Line dating.** Client lines are dated by their first ink, not by the end of the boundary, which on card or background
    changes came up to 0.9 s early. A capture that starts inside a line or stalls (a movie that never loads waits on SKIP)
    is aligned by duration. The cal_text "long speech lines" were a one-line misalignment.
  - **Line to line**, from the last settled frame to the next first ink:
    - no cards: 0.37 s;
    - same cast: 0.50 s;
    - any card or background change: 0.95–1.07 s, as one dim-and-blur dissolve.
  - **Slot 2.** `wait`, `cardout` and an item cut-in advance the line 0.05 s after the slot ends. Any other slot-2 command
    only delays the auto wait (`setjunction`: +0.27 s, its telop entry clip).
  - **Item cut-in.** It holds in clip 0.833 s + `CutinManager.AUTO_OUT_TIME` 3 s.
  - **Viewer at ×1**, start to start against the client: 9901 17/18 within 0.1 s, 9903 10/15, 9904 9/14. The misses are
    the emulator's 0.43 s cut-in load and one bare wipe.
  - **Measuring at ×5** adds about 0.2 s per line (every awaited frame is 5 frames of game time); `compare --query play=1`
    measures at ×1.
- V4 (2026-11-16, docs/notes/v4-fog.md): the black fog's triggers in the real client are 0 (vignette to about 0.72, centre
  untouched), 1 after 0 (closes over the centre, card included, to about 0.1-0.2 within the line) and 2 after 0 (lifts). A
  fresh 1 builds like 0; the same trigger again changes nothing.
  - The data had 0 on every fog line; the recordings' centres show state 1 on most of them. fog_states.py sets 1 on 60
    lines.
  - The viewer switches the running effect's state instead of rebuilding it.
  - Fog lines' level residual is now in line with other lines.
  - "Dark night backgrounds render about 15 levels too bright" was the recordings, not the viewer (2026-11-16). くりあ's uploads (01_–08_) hold full-range values flagged as limited range (bt709, range tv, like every recording), so decoded they come out expanded: y = (x − 16) · 255/219.
    - **Evidence:** background texture against recording, per pixel over the side strips of 1455 confidently detected lines. In くりあ a texture at 24 reads 7, 40 reads 26 and 232 reads 245, the same in all 8 videos within about 3 levels. straightbet follows the texture within 1–3 levels, and so do the client captures (0.94x + 3). An example is V4's 1009:78 against 05_: the viewer read 39.5 and the recording 26.4, which maps back to 38.7.
    - **Consequence:** the dark stealshop / ruins lines measured against 07_ / 08_ read 15 under the viewer, which draws the textures unlit, as the client does.
    - **Changes:** `compare.js` maps a 0N_ frame's absolute level back (`screenLevel`), and `fog_states.py` takes its ratios on the mapped grey. Correlations are not affected: an affine tone change cancels in a mean-free unit vector.
    - **Not redone:** the lighting viewport fit (`VIEWPORT`), which used absolute card colours from both sources.
  - **The fog's main system was never drawn until 2026-11-16.** `bgfx.js` multiplied the noise module's `positionAmount` and `scrollSpeed` (MinMaxCurve objects) as numbers, so every particle of a system with a noise module had a NaN position. Of the fog's two donuts, only "around" was drawn. Every earlier fog fit (`FOG_UNITS` 6.0, `EFFECT_UNITS` 5.4) was a fit of that half fog. Only the fog was affected: `fx.js`, which plays the other noise prefabs, read the curves correctly.
    - **Refit on the client probe** (section 9205, `cal_fogstate` against `cl_probe_state2`; `fog_series.py`): no size fits both states. State 0 wants about 5.0 world units to the screen's height, state 1 about 5.4–6.
    - **The fog is random:** four runs of the same code differ by up to 11 levels on state 0. Fits pool runs (`fog_series.py --pool`).
    - **Chosen:** 5.4, shared with the other screen effects (`FOG_UNITS` removed). State 1 holds 65 of the 73 published fog lines, and on it the pooled bias is +0.6. State 0 is 11 too dark.
    - **The difference that is left is in the dynamics:** the client closes state 1 to about 7 and partly reopens it, while the viewer holds about 30.
    - **Against the recordings** (fog lines, tone mapped): 1025 10.0 → 7.5, 1028 7.8 → 7.3, 1009 8.4 → 5.9 levels, with other lines at 3–5 (`docs/notes/v4-fog.md`).
- Matching recordings by residual image sequences at the matcher's own onsets. D4's global features do not transfer
  (0 cut-ins). Held-out validation: item cut-ins 47/51 lines, with 8% of plain card changes called an effect (thr 0.5,
  margin 0.05). くりあ 11/11; straightbet 29/40 at margin 0.1. Black fog 0/14: a slow fade needs a level-difference
  matcher.
- **19 cut-in lines lack their command** (chapter 1 has 37 with one). The 12 lines with `se: cutin_item01` and no
  cut-in command all show an item picture (item check: 0.96–0.99, runner-up item at most 0.82). Ranking the matcher's
  cut-in onsets found 7 more, with neither sound nor command (item006 the phone ×4, item002 ×3). Overlays
  `archive/detect/fx_se_cutin.json` and `fx_rank_cutin.json`, keyed by line key. **Applied 2026-11-16** after the user
  looked at the sheets: `detect_cutin.py commands` adds the accepted lines of both overlays to `commands.json`
  (`playfx_cutin`, slot 2), so chapter 1 now has 56 cut-in lines. Only `command` moved, on those 19 lines
  (`diff_fields.py`). s1026:34's line key is its misaligned copy (262.3 s, a choice screen); its two other copies show
  item002, so the line's `_src.t` itself points at the wrong moment.
- Review round 2 (2026-11-16, `docs/notes/s4-fx-library.md`): the client's `adv_ef_flash02` turns the whole panel
  white, top bar, bubble and UI bar included, for 0.1–0.2 s (flash01/03 leave the bars alone), so the recordings'
  whole-panel flashes are flash02: 20 lines reviewed (`fx_flash_review.json`), 1–8 s into the line (slot 2), about 160
  lines with short white runs in all. Of the level matcher's 70 darkenings, 5 are fog (4 lines), the rest scene and card
  changes. The fog labels: 3 of 12 runs start one line late, 1 is wrong (s1029:210), 5 are continuations of a fog whose
  middle lines lack the label. Sound names: julius01_special01 → juliusspecial01, magic_shion01 → shion_magic,
  explosion_l01 → smoke01, weapon_pose01/clash01 → zangeki01/02 on a white panel. Applied the same day through
  `review_commands.py` (classes `playfx_flash`, 20 lines, confidence medium; `playfx_effect`, 7 lines, low): slot 1 when
  the effect starts before the text, else slot 2, no `wait` written. Only `command` moved, on those 27 lines.
- flash02 sweep (2026-11-16, `fx_review.py whites`, `fx_white_review.json`): whole-panel white runs in the proxies
  (every region >= 200 grey for <= 5 frames at 15 fps after a darker picture, inside a non-movie line window) mark 157
  lines; the 21 already reviewed came back with the same verdict. Sheet verdicts: flash02 50, zangeki01 29 (its first
  frame whitens or darkens the panel, so the slash lines need no separate flash), zangeki02 7, **protect01 13** (the
  "yellow beam": beam, black frame with a dark blast, gold sparks, frame by frame as the library; 6 of them with
  iceshield01), explosion01 1; not commands: 30 straightbet title transitions, 12 battle screens; 8 "flash02 at line
  change" (white for 1-2 frames, then black and the next card, in the x1 recordings: line and slot not settled, not
  applied), 6 other or unclear. Applied through `review_commands.py`: 80 more lines (only `command` moved). Chapter 1
  now has 170 playfx commands on 162 lines: cut-ins 56, flash02 51, zangeki01 31, protect01 13, zangeki02 8, iceshield01 6,
  smoke01 2, juliusspecial01, shion_magic, explosion01.
- **Black fog in the client lasts only while every line repeats it** (probes 2026-11-16, `docs/client-spec.md`
  `playfxstate`): `playfxstate,adv_ef_black_fog,0` on a line starts or keeps it, the first line without it clears it.
  Six reviewed fog episodes in the Elsa fight (`fog_episodes.py`, `fog.json`: 69 lines, onset one line before the old
  label in three) now carry `playfxstate,adv_ef_black_fog,0` in slot 1 on every line (class `playfx_fog`), the fog
  label on every episode line and the scene background where the background step had read plain black (9 lines);
  s1029:210 lost its wrong label. State 0 is a choice: the recordings darken the sides to about 0.12 of their
  brightness, between the client's state 0 (0.33) and state 1 (0.01).
- **Quakes, cardout, profiles, lens flare, wait (2026-11-16, `docs/notes/d4-quake-cardout-profile-wait.md`).**
  - **Quake.** In the client, `cardquake` shakes the whole picture, background included, in a damped horizontal
    oscillation of about 0.3 s. So the event survey's `shake_x` (card and background together) were quakes.
  - **Detector** (`detect_quake.py`): 30 fps phase correlation. On the library, 39 of 40 events are on quake lines (the
    other is a cut-in slide) and 13 of 14 one-shot quakes are found. 0 events on the real client playing s1002 without
    quakes, and 0 on the 39 card motions.
  - **Applied.** Of 555 events in line windows, 466 were accepted on kymograph sheets. That puts `quake,cardquake` on
    262 lines (201 slot 1, 71 slot 2; 204 lines seen only in straightbet; size left at the default M,H). Only
    `command` moved. Of the other sightings of multi-sighting quake lines, 75% show the quake too.
  - **Held.** The loop quake (a smooth 1 s wobble) and three sustained jitters are held.
  - **cardout.** A narration line takes the card off by itself (probe). On 1,258 x1 card lines the card is still there
    1.5 s after its text, so no mid-line `cardout` is seen.
  - **profileset.** The library's battle/day/echidna/evening are within 5% of the base picture. The heartbeat pulse
    (dims 13% every 2.0 s) is found in the library and absent from the x1 recordings; sepia and negative are absent too.
  - **lensflare.** `lensflare01` draws nothing visible in the client.
  - **wait.** In the client a slot-2 `wait,N` replaces the auto-mode margin: interval = 0.101 × chars + N + 0.05 s
    (library lines with N = 1.5 / 3.0 sit at −0.57 / +0.93 s from the plain model). The x1 tail above +1 s on plain
    line pairs is mostly lines missing from the sighting index, black screens and scene charts, so no wait is written.
  None of cardout, profileset, lensflare or wait is written.
- `apply_detections.py` on a line that gets its first command writes `_src.data_command` in a different key position
  than the next run does: the second run reorders `_src` keys (same JSON value), the third changes nothing. The
  published scenario files are identical from the first run.
- A cut-in picture stays until the next line and slides out at its start. That is a third of the cut-in onsets on
  lines with no known cut-in.
- Decode once (`fx_proxy.py`): a 51×68, 15 fps proxy of every recording, bit-identical to the matcher's own resize
  path. A full scan now takes 5 minutes in one process (was 20–30 on 6–8). A development set (569 lines) re-validates
  in 20 s. Per source at 0.5 / 0.05: くりあ cut-ins 11/11, straightbet 35/42; cards called an effect 10% / 7%.
- The black-fog onset labels are unreliable: the darkening often starts with the previous line's card change, and two
  runs show no fog entering. A before/after level matcher that searches for the split (`fx_level.py`) gets fog 4/16
  sightings with 2/500 card changes; levels cannot tell the fog from `black_fade` or the tutorial dimmers. It calls
  75 darkenings over all lines, the review queue.
- Whole-panel white flashes (UI included) appear in both sources and are `adv_ef_flash02` (reviewed 2026-11-16, see "Effect library from the real client").

### Command channel survey (D4 step 0, 2026-11-12, `docs/notes/d4-event-survey.md`)

Per-frame signals over all 43 recordings (8,257 line sightings, nothing written to scenario data), thresholds read off histograms. Found: the 分岐発生 banner on 30 of 30 route-choice lines (setjunction; template, agreement between sightings 0.55); black fades of the whole screen including the UI bar, 0.7 s or more, on 116 sightings (84% of lines that precede an anime clip); white fades only in the straightbet client (34 of 35; never in くりあ, so not the script); strips-luminance flashes with fx (white flash plus magenta slash, ice barrier) on 373 sightings, agreement 0.6; no red, blue or yellow wipes; no sepia/negative profile seen. Not found: a quake. The large synchronous card-and-background oscillations (35 sightings) sit on the widest characters (ricardo01, rom01), so the strips are not a still reference; a rendered background is needed, on くりあ ×1 or the 60 fps originals. The bubble is at the top of the panel; the default card change dims the whole panel (UI included) to black for about 0.1 s at ×5 and 0.4-1 s at ×1 and is on 70% of lines. Auto-mode interval = 0.101 s x characters + 2.12 s (MAD 0.44); residuals are dominated by scene ends and clips.

### Section ends and gaps, seen from play mode (2026-11-18, `docs/notes/play-mode.md`)

Chapters 0–1 have 80 FINISH transitions:

- **41** lead to one next section (master `next_section_id`; the prologue leads to 1001).
- **3** lead to a choice between the main route and an IF route (1003, 1029, 1041).
- **9** end a route.
- **27** are gaps: a FINISH before the section's last scene that no next section continues. No recording carried the
  path on, mostly after a 全選択肢 replay reloaded a choice (for example 1003 line 53, a self-loop in scene 2; 1003 line
  70). In all 27, the next line in the file has other predecessors, so it belongs to another path, not to the
  continuation.

Where a section has several next sections, scene numbers tell the main-route versions apart: they run on from the scene
the path leaves. 1002 leaves at 23 for 1026 (24–27), at 38 for 1027 (39–42) and at 50 for 1025 (51–53); 1004 leaves at 4
for 1041 (5), and at 23 / 36 / 43 / 53 for 1048 / 1046 / 1047 / 1045. IF routes restart their scene numbers, so 1003
scene 2 → 1015 scene 3 is a coincidence. The 18 unlabelled two-way forks and the three-way fork at 1002 line 1 are not
offered as choices in play mode.

### The client's menu screens (2026-11-18, `docs/notes/launcher.md`)

- **Prefabs.** Home, story select, options and the in-game menu are UI prefabs in the APK's `assets/bin/Data`. Their
  resource paths are in `script.json` (`Prefabs/Scenes/Home/home_ui`, `Prefabs/Scenes/ADV/adv_select_ui`,
  `adv_section_select_ui`, `Prefabs/Scenes/menu/menu_home_chara_ui`, `menu_option_drama_dialog_ui`,
  `Prefabs/Scenes/Common/menu_dialog_ui`, `btn_back_home`). The older `apk_index.json` covered 2,111 of the 2,729 data
  files and missed most of them.
- **Split files.** `globalgamemanagers.assets` and `sharedassets0.assets` ship as `.split0..N`. Until they are joined,
  every MonoBehaviour's script pointer fails to resolve and the prefab dump shows bare `MonoBehaviour` components.
- **UI text.** The text table is the TextAsset `ab` in the bundle `ab.txt`: 2,025 keys, for example `adv_menu_resume`
  保存してホームへ, `adv_select_cell_title` 第{0}章, `menu_adv_text_speed_*`. The `setting_dialog_sound_*` names are not
  in it.
- **Home music.** `bgm_sim_home` (a literal in Stella.Scenes.Home2).
- **Home character.** What the home character says and does on a tap (CharaAction: motion, voice cue sheet, message)
  comes from the server's Home response, and none is cached. The `ac_base_home_<id>` prefabs hold only the eye and
  look-target rig. The shell's home character is an original mascot, not a game character.
- **No save slots.** The client has a single resume point (保存してホームへ, `adv_resume_*`). The shell's save slots are
  its own, drawn with the client's dialog parts.

### Live2D freeze (2026-11-22)

- **The Cubism Core heap moves, and the models loaded before stand still.** The core starts with a 16 MB heap and, when a
  model load needs more, copies it into a bigger buffer. Every model holds typed-array views of its parameters, parts and
  drawables (the core's, four cached by pixi-live2d-display's CubismModel, the Animator's), and those stay on the old
  copy: the pose is still computed and written, but the mesh never sees it. Every model loaded before the move freezes at
  once, until a reload. Fast skipping through chapter 2 loads models quickly (37 by 2711: heap 16 -> 32 -> 64 MB, 35 of
  them on dead copies). Fix: `Stage.rebindHeap` gives every older model views on the current heap after each load
  (`Animator.rebind`: new `Parameters` / `Parts` / `Drawables` / `CanvasInfo` from the model pointer), and the heap is
  reserved at 256 MB up front (`initializeAmountOfMemory(128 MB)`, which the core rounds up to the next power of two above
  the request). `?cubismmb=16` brings back the old size to test the move (45 models: 16 -> 32 MB, 17 models moved, all
  moving).
- **`AC_<id>__default` is not always missing.** Detection names the idle state `ac_<id>__default`; the player plays it on
  `card_idle` lines and card changes, and `Animator.play` was meant to leave the state as it is when no such file exists.
  18 models ship one (emilia01 and Emilia's other looks, mimi01 and Mimi's, rom01, lucas01, mild01, greenmama01,
  ram_childhood01): a 1 s static rest pose with nothing after it (`_default_w` does not exist). Played as an act, the
  character held that pose on every line until its next act, which looked like a model frozen until reload. `play()` now
  never loads `__default`; detection still renders the file as the rest pose.

### Progression locks and the chapter chart (2026-11-19, `docs/notes/viewer-locks-chart.md`)

- **Lock rules live on the server.** `AdventureSectionUnlockCondition` sends only `{id, text, type}`. The client's one
  use of `type` is `SectionIcon.HasUnknownType`: types 1 and 2 (clear the episode before) show the cell as `?`, the
  others show 開放条件. What each type asks for comes from the 231 texts: 1/2 clear a section; 3 clear it ending on a route
  (「…」でクリア); 7 clear a route (…ルートをクリア); 4 any of several; 5 a main quest; 8 hold a section key. All 231 resolve
  to sections of the same chapter. Branch keys (`AdventureScenarioBranchCondition`) are the prizes of
  `AdventureChallenge` (prize type 7, `prize_id` = key id). A key opens the choice option leading to the scene it is
  named after. Chapter conditions are main-quest battle stages (`QuestBattleStage` 200130 = 「1-30 謎の男」).
- **The chart's grid.** `Stella.Scenes.ADVSectionChartMap.Settings`: sections sit at x = 290·sec_pos_x and
  y = −100 − 325·sec_pos_y (scenes: 320 / −240). The section map opens at scale 1.15. Route lines are `RouteChip`
  pieces (`chart_map_line_A/B/C`, 30-unit chips with an 8-unit bar): #dbe1ef, and #34ffdb for a route passed.
- **Chapter 2's locks (2026-11-22, `viewer-locks-chart.md`, "Chapter 2").** The progression data is generic, but the
  rebuild decides whether it works. Four of chapter 2's route choices were read as plain lines (2012:69, 2031:106,
  2041:29), or had their targets swapped (2511:205). Each path ran straight into the IF scene its key locks, so 2012, 2031
  and 2041 could never end on 本編, and 2013, 2042 and the whole 姉妹/ペトラ branch stayed locked for good. 2031's 三度、
  使用人に (5010) was tagged scene 20 because its scene card was not read. The recording's own 分岐発生 banner
  (「…へ移行」) names the route an option enters. It is the best evidence for these.
- **Stat locks.** `AdventureScenarioBranchCondition` unlock_type 2 is a memory-point condition (「ノリ 75以上で選択可能」),
  with no scene named. The recording shows it on the option (2031:106 金！, locked panel `root_none_condition_one`: the
  condition line, no 入手方法). Its option comes from the frames (a `choices` override's `key`), and it opens on the
  player's points.
- **Chapter 1 had three conditions play mode could never meet** (`build_data.py` "no END on the route"): 1021 and 1028
  ask for 1002 cleared on 本編 / 本編：ラムVer., and 1042 for 1041 on 本編. In each case the route's last line ran on into
  a replay copy of the section's opening route choice. The recording reloads that choice to play the next route, after
  the section-end transition (white flash, the door). A `finish` on 1002:324, 1002:142 and 1041:54 restores the endings
  (relocked 2026-11-22). The same frames show 1041:53 引き止める locked by 魅力 40 (key 103101). The build had already
  flagged it (`_src.choice.locked`, `minor_choices.py`), and `build_data.py` now pairs such a flag with the stat key of
  that scene.
- **The game picks the next section; the player does not.** After a clear the chart marks one section NEXT
  (`AdventureSectionListViewResponse.next_section_id`, from the server) and offers only 次に進む. The route the section
  ended on decides it: the section whose unlock condition names that route. `next_section_id` in the master data is
  not enough: 1002's list leaves out 1021.

### Chapter 2's manual pass and lock (2026-11-22, `docs/notes/ch2-manual-pass.md`)

- **The review tools are chapter-unaware.** `fog_episodes.py`, `detect_quake.py review`, `fx_review.py flash /
  whites / sounds` and `review_commands.py` rebuild or rewrite every chapter's entries. Run for chapter 2, they moved
  chapter 1 (9 fog lines, 7 quakes) or dropped it (22 reviewed flashes) until the overlays were merged per chapter.
  The lock caught it at the apply.
- **The background step reads a black screen with a card as fog** over the previous picture. 39 of chapter 2's 41
  fog labels were black screens (Rem's nightmare and monologue, flashback voices); 1 run was real fog (2025:188-190).
- **Quakes at chapter scale.** A band from chapter 1's straightbet verdicts (peak-to-peak <= 11, 6-11 frames) holds
  96% quakes there. On chapter 2 a sample read on the sheets gave 23 of 24, so the band took 474 of 674 events and the
  other 200 were read.
- **2013 held 2012's 使用人の日々** (65 lines from 2012's recording); moved back by a rebuild. A section's scene numbers
  are not its play order: 2012 goes 40 -> 52 -> 51 on the エミリアたん path. `scene_cards.py` (next section only after an
  END scene) and `build_sections.py` (a first showing of a choice is not a reload) assumed they were.
- **`rekey_ids.py` treated every numeric section as chapter 1** (`ch001_s2012.json`): chapter 2+ ids stored as
  `{"sec": N}` were never re-keyed after a rebuild. Fixed.

### The manual checklist triaged into rules (2026-11-22, `docs/notes/x4-manual-triage-plan.md`)

- **Per-chapter review tools.** `fog_episodes.py`, `detect_quake.py review`, `fx_review.py flash / whites / sounds`,
  `review_commands.py` take `--chapter N` (or `--all`) and keep every other chapter's entries; `text_fix.py merge`
  replaces a chapter's text fixes and keeps reviewed ones. Each reproduced chapter 2's overlays unchanged.
- **Measured rules as a `reviews` stage.** Quake band (p2p <= 11, 6-11 frames: all 474 band accepts reproduced); events
  longer than 11 frames on a line playing an anime clip are its footage (24 rejects, all agreeing with the eye; a
  short event on such a line was a real quake after the clip). Whole-panel fx_flash02 onsets are flash02 (26 of 26). A
  white run with a scene card starting within 1.5 s is the title transition (55 of 55, 2 titles missed).
- **Wrong-section detector** (`chapter_report.py`): playlist titles name each straightbet recording's episode (route +
  第N話); a line whose every sighting is in recordings titled as other sections is misfiled. Old 2013: its 65 lines
  (122-186); chapters 1-2 now: none; chapter 3: 187 lines of 第12話 under 3046-3049.
- **Route end before a reload, as a build rule.** In a 全選択肢 recording, after a route's END the player reloads a
  choice from far back (1002's opening choice, 300 lines on, beyond `RELOAD_BACK`), so the build made a copy of the
  choice and ran the route on into it. `build_sections.py` now searches the whole play for a reloaded choice line (it
  shows 分岐発生) and never links a route's last line to a choice the play passed. On scratch builds of chapters 0-2
  only these moved: 1002:324, 1002:142 and 2041:130 end; their choice copies join the first showing; and a case no one
  had found: **1029's 本編 ran on into IF：フェルト** (「いったい、何が。」, then the reloaded 理由を言う / 理由は言わない
  choice). Fixed in chapter 1 by overrides (choice, remove, finish) and relocked. 2012:128 and 2031:107 are other
  shapes (the choice's first showing was not a node; a section-end narration) and keep their overrides.
- **A removed choice copy handed its `setjunction` to the reply after it** (1019:68, 1029:110). `apply_removals` no
  longer carries `setjunction`.
- **Fog rule dropped.** "A fog label with no level event on its first line or the one before is a black screen" fails
  on chapter 1: 1025 and 1026 fog in from black with no level event (2 of 6 episodes). Chapter 2's recordings were
  never level-matched, so it could not be validated there either. Single fog labels go to the Haiku stage instead
  (`review_lines.py verdict … fog|black` → `fog_review.json`, read by `fog_episodes.py`).
- **`build_sections.py` crashed on chapters 0-1** since the first-showing check (clip items have no text). Fixed.
- **Chapter 3's motions stage stopped on one line.** `motion_traj.py check` failed on "hypotheses alike 1": 3049:230,
  the thin guard's 1.2 s 「は、はぁ……」, carries `governor01`. The card is read 1 s into the line, which lands just after
  the cut on Godorov's card (0.857); the frame shows `prisonguard02`. Every governor act then scores the same against
  the guard. The check now allows ties on up to 0.1% of lines and lists them (a stray tie is a wrong card; broken
  renders tie every line), and the motions stage keeps a `motions.detected` mark so a failed check reruns only the
  check. The card fix belongs to chapter 3's manual pass, after the rebuild that moves 3049:176-245 (第12話) out.
  Other short lines whose card is the next line's with another speaker are mostly right (Subaru speaking off-screen
  while Otto's card stays); the guard lines 3059:180 and 3212:101 want a look.
- **Chapter 3's 第12話, a scoped rebuild instead of a chapter rebuild.** 3056 and 3058 had no file: their recordings'
  first cards (「脱獄計画」) matched 3046 / 3048's scene of the same name, and the rest followed the section chain. A
  recording's first card now prefers the sections its playlist title names (`scene_cards.py`; chapters 1-2 unchanged,
  chapter 3: only these 4 cards). The chapter was built to staging; 17 sections came out byte-identical, so only seven
  were placed: 3046-3049 (their 第12話 tails gone), 3056 and 3058 (91 and 97 lines, every one an existing line), and
  3051, where the reload rule ended Otto's route at 164 and gave choice 54 its リカード branch in place of copy 165.
  The detection records followed by sighting (`move_section_lines.py`, then `rekey_detections.py`, `rekey_ids.py`),
  so no heavy stage ran. Report: wrong-section lines 187 -> 0, gaps 20 -> 17, progression issues 6 -> 4.
  - Moved lines take 3056 / 3058's server metadata now (`talk_chara` on 151 lines, which the viewer does not read for
    rebuilt sections).
  - Outfit votes are per scene: 3047's scene 6070 kept 2 readings once the misfiled lines left, and the base-outfit
    bias turned Otto and Ricardo out of their prison clothes; the moved lines likewise. Six `scenes` overrides force
    the prison outfits the frames show. `subaru_gown01` is a grey robe, not the prison stripes (`subaru_prison01`):
    chapter 3's wide use of it is for its manual pass, as are 3048:75 / 95 (a cat-eared child in stripes read as Ram).
- **Chapter 3's robe was the prison stripes, everywhere.** subaru_gown01 (a grey robe) was on 1,261 lines, against 435
  subaru_prison01; scenes mixed both. A contact sheet of two frames from each of the 57 scenes with the robe showed the
  stripes in every one. The two share head and collar, so the card and outfit scores tie and the scene votes go either
  way. Fixed by one `outfit_swaps` override (new: one model for another over a glob of sections, acts carried over,
  "act,face" pairs part by part): 1,261 lines, nothing else moved. Rule for later chapters: a chapter-wide wrong value
  is fixed once from a per-scene sample, not line by line (x4-chapter-pipeline.md, manual step 2).

### Alternative matchers tested (2026-11-25, `docs/notes/match-algorithms.md`)

Cards by wd-eva02 tag logits on in-line frames: 0.98-1.00 exact outfit on 3011, 3046 and 3054 (raw detector 0.41-0.51), with a lead that marks the look-alike ties. Faces: the tagger fails (57% on client truth); GMSD on the card's mask names 82/83 client acts (correlation 78/83). On story lines a widened search (loop-only `_w` acts, face layers, any time, +-4 px) beat the published state on 25 of 28 blind comparisons. The raw detector's main errors are its sampling (t + 1.0 s overruns short lines, default pose only) and the skipped `_w` motions. The viewer lights cards wrongly on some backgrounds (154a 0.67x, 156a 0.75x, 159a 1.10x). Second test, faces: log-gradient GMSD inside the card's mask on a background-free pose atlas, then a per-face FFT shift search on rejected lines: 82/82 client states, 143/153 held-out pairs of the two chapter 1 recordings (some of which truly differ), 45 of 48 accepted fresh lines right by eye, 22% of lines left for review, 0.3 s a line. Third test: act + face-layer combinations and both collar states bring the review to 11%. Nothing applied.

### The matchers in the pipeline (2026-11-25, `docs/notes/match-algorithms.md`, Production)

Cards and outfits by the wd-eva02 tagger (`detect_tags.py`), faces / motions / options by the gradient state matcher (`detect_states.py`),
published by `matcher_rules.py`; the older card and D6 results stay as the fallback where the matchers do not decide. Stages `tags` and
`states` of `chapter_pipeline.py`; chapters 0-4 are redone once by `rematch`. Accepted states: 76% of 3046 + 3054, 90% of 1010 + 1028 + 4011;
the story channel's captures match as well. Zelga's collar is off on 25 lines of 3054. A PartOpacity option with a fade of 0 was NaN in the viewer.

### Flagged text read by a local model (2026-11-25, `docs/notes/text-qwen.md`)

The comparator also checks choice labels and replies (`verify_choices.py`); what it flags is read by a local vision model
(`text_qwen.py`) and published only if the comparator passes the reading. Chapter 1: 203 of 934 flagged dialogue lines
fixed; chapter 3: about 170 of 452. About half the replies of chapters 1-4 had half-width ! and ? from the OCR.

### Chapter 3's manual pass and lock (2026-11-23, `docs/notes/ch3-manual-pass.md`)

- Chapter 3 is locked (`ch00[0-3]`, 105 sections). Report: gaps 17 -> 0, progression issues 4 -> 0, hard errors 1 -> 0,
  Haiku items 225 -> 158.
- **A FINISH in an END scene is a route's ending** (`find_dead_ends.py`), unless a sibling branch has its twin. Seven of
  chapter 3's "gaps" were route ENDs in scenes numbered below the section's last.
- **Three route choices read as plain lines**, found by the forks hung off line 1 (3011's IF：監獄王 at 152, 3021:63) and
  a choice whose options both led to one line (3041:48). The IF's entry is on the frames of its own recording
  (ルートが変化した 17 s in).
- **A route is cleared on the most specific route its path passed** (inferred): 3021's True path runs from its
  本編：True scene into the 本編 END, and 3042 asks for 3021 cleared on True. `build_data.py` `refine_route`,
  `progress.js` `endRoute` with the play's scenes. No play change in chapters 0-2.
- **A key naming two scenes** (3041's 「脱獄の相談相手は……」, scenes 31 and 32) targets the one on another route than its
  source scene, as every other key does.
- **Speaker look-alikes, chapter-wide.** The skinny prisoner (prisoner02) read as Subaru in stripes on 75 lines, Tibby
  in stripes read as Ram, young Ram or the citizen girl on 64. Each checked on a frame of every line and fixed by an
  `outfit_swaps` entry with a `speaker` (new). Counting a speaker's cast across the chapter finds these quickly.
- **Fog in chapter 3**: three dark-cell death scenes are episodes; the sewer and the swim are black screens (61 labels).
- **Wiki choices for 新章1** (`archive/external/choices_ch3.json`): 70 options checked against the gain arrows, all
  agree.

- **Acts of the wrong model (2026-11-23).** 302 lines in chapters 1-3 played a motion named for another outfit (the
  outfit decided after the motion stage), which the viewer cannot load: a frozen card. `match_motions` in the apply now
  maps each part to the shown model's act of the same name, or drops it. Lines a manual pass leaves for the Haiku stage
  go in `archive/detect/review_hints.json`; `review_lines.py prefill` flags them.

- **Unplaced story clips, by their numbering (2026-11-23).** A clip's place in its scene's voice sequence bounds the
  lines it can belong to; with its speaker that pins down most grunts no text matches. `place_slot_clips.py --chapter N`
  placed 28 of chapter 3's 79 (`voice` only). Chapter 2 has 340 of 1,388 clips playing nowhere, not looked at yet. Two
  of chapter 3's leftovers led to lines the build dropped: an OCR junk row put the unit under `good_unit`'s 0.9
  Japanese share.

- **Lost lines put back by hand (2026-11-23).** `assemble.good_unit` drops a reading with a junk row (a misread first
  row, a name tab read as text) under its 0.9 Japanese share. Across every recording that is 8 units, 6 of them real
  lines (4 in chapter 3, 1 in chapter 1, 1 in an event chapter not built yet), so they are `insert` overrides (new)
  rather than a rule. The IF：監獄王 entry's two lines (before the recording's first scene card) went in the same way.

### Chapter 4's manual pass, effect review and lock (2026-11-29, `docs/notes/ch4-manual-pass.md`)

- Chapter 4 is locked (`ch00[0-4]`). Gaps 15 -> 0, progression 1 -> 0, both replay hard errors fixed; 26 unmatched
  cards set from the frames; 153 of 154 quakes and every white sweep decided on the sheets (no Haiku stage).
- **The build merges a repeated reading into its earlier copy** and leaves a false fork at the copy: a line said twice in
  one scene (4031's 「そろそろ…」, 4062's 「ラムに妹なんていないわ」, 4211's chant twice) loses its second showing.
  `insert` takes `to` for these.
- **The reader takes the points bar or the speed badge for a narration box's name tab** (「0000000」, 「X.5」, 「431」):
  a rule in the apply clears names mostly not Japanese or ending in an ASCII digit (73 lines in chapters 4-8).
- **A one-character title card can be missed** (4061's 霧, read 「家」 with no route row): `scene_cards.py` finds no
  card, no section takes the scene's ~60 lines. Open (a rebuild of 4061).
- **The Gamerch wiki has no 第3章前編 pages**: no wiki choice list exists for chapter 4 or later.

### Chapter 5's manual pass and lock (2026-12-01, `docs/notes/ch5-manual-pass.md`)

- Chapter 5 is locked (`ch00[0-5]`, 168 sections; 5183 lines). Gaps 0 (2 route ends), progression 0, structure 0 hard,
  4 story clips unplaced. The first phone-capture chapter: the note's table lists what its captures broke.
- **A reward popup under the points bar is the true reward.** The bar cannot show a loss while a stat is 0, and the
  recorder's memory crystal adds 90 to 知識 / 勇気 / 魅力 gains: bar-derived values were wrong on 25 of 103 options.
  Override list `gains` (`manual-overrides.md`); ノリ rewards reach 500.
- **AUTO play types every line**, so a stray reading breaks the typing chain and leaves half lines and false forks
  (`detect_partial.py`: 149 removed).
- **One story clip can sit in several sections' voice packs** (`voice_packs.py` reads the decoded folders).
- **`subaru_petelgeuse01` draws blood by default** (`Param_blood` 1); `AC_subaru_petelgeuse01_option02_on` hides it,
  `option02_off` shows it (viewer render). Chapter 5's possessed lines carry it; 4042 and 2513:125 do not.
- Hidden bubbles: a `???` name tab was read as narration, and dash bubbles on pale skies fell under the threshold; both
  fixed in the readers.

### Lines the reader missed, found from the recordings (2026-11-29, `docs/notes/line-gaps.md`)

- **The server's restored dash lines were partly invented.** Of the 17 lines `build_sections.py` restored from the server
  data in chapters 0-2 (dash-only bubbles with no sighting), 10 never appear on screen: the server repeats a dash line
  the recording shows once. They are removed (`dash-lines-unseen`); the other 7 are seen.
- **Missing lines are found from the bubble signal, not from the server.** A 15 fps cache of the bubble area per
  recording (`bubble_cache.py`) gives stable runs; a run between two held lines that looks like a bubble and that no
  line holds is a hidden line (`find_line_gaps.py`). Chapters 0-4: 1025 such bubbles, and 10 full lines in reading units
  that no line held and no file had.
- **Short bubbles are read by fit, not by the comparator's line threshold.** 2-6 character texts cannot reach TAU_LINE;
  among dash, ellipsis and cry patterns, the best fit that explains all ink and beats every rival that is not just the
  pick with more ink after it is right on every sheet checked (90 readings, `read_hidden_lines.py`).
- **838 lines added to chapters 1-4** (most of them ―/… bubbles), chapters 0-4 relocked. They carry the neighbour's card
  and no voice until the matchers and the voice stage run on them.
- **A gap with an unread reading unit still has its bubbles read** (2026-11-30). One verdict per gap hid them: 4012's
  two Emilia dash bubbles either side of Subaru's unheld 「――？ エミリアたん？」 were seen but never read (13 runs in 12
  gaps of chapters 0-4; 12 placed, all real on a sheet). The detector leaves inserted lines out, so a rerun keeps its
  gaps and keys (counting them gave 456 false 0.4 s runs); the apply places a reading among lines inserted since.
- **An `open` tagger entry falls back to the old card detector** (2026-11-30). Chapters 0-8 had 815 open entries; on
  the saved scores 36 re-decide (27 in chapters 0-4, 9 published cards changed, all right on a sheet: 4011:148-152 was
  roswaal_yukata01 for Wilhelm). Of the 8 chapter 0-4 lines left on old-detector cards, 2 were wrong (4092:35/37,
  overrides). Most open lines are empty screens and letters.
- **A closed voice slot pins its clip** when Whisper hears nothing: both neighbours placed, one line between them
  (4012's nine-sound 「ぬぐぐ……」 was over the short-line limit). A reading that disagrees still blocks it.
- **Backgrounds behind a wide card or a fog vignette have no reading** (2026-11-30). detect_bg compares only the side
  strips; Bossh's and Schiller's cards fill them (4512's hideout, adv_bg183a_slum, scored ≤ 0.48 on 10 lines and
  borrowed the alley or a weak whale match), and so does the white whale's fog (4102:81-83 is adv_bg147c_highroad).
  The white whale CG adv_pic_115020 resembles a fogged highroad: its only published sightings (4102:81-83,
  4512:81-83, from 0.69/0.71 matches) were all wrong; 13 overrides (tag `whale-cg`).
- **The Reinhard IF route splits inside 4112, as built** (2026-11-30): the game's flowchart in sb_FRVIct88s08
  (272-276 s) goes from 1030's 「……そっか、仕方ねぇな」 straight to 「IFルート：ラインハルト 事件発生！」 (scene 4010,
  chart position beside 1040), and 4411/4412 have no death or return before Reinhard is asked for help.
  The build had the section wrong around it: 1040's opener first with 1030 hung off it (play started in 1040), and
  the 「やだいやだいやだいっ！」 path (Emilia stays) tagged 4010 and ending in FINISH, so a clear on that path counted
  as the Reinhard route and opened 4411 without 4010 playing. Fixed by overrides (a new `links` `start`, a dropped fork,
  a link into 1040, a scene tag): ends are now 2010, 3010 and 4010 only, and key 1063 locks 「……そっか、仕方ねぇな」.

### Thought brackets (2026-11-23, `analysis/scripts/thought_text.py`, `thought_brackets.py`)

- The client does not lay out brackets. `TextPanel.SetText` trims line feeds and hands msg_text to TextMeshPro
  as it is; `TextInterPolator` only pads line feeds up to the line count, and the scenario text has no tags.
  (`SGNFW.uGUI.TextHyphenation` holds a `([（「【『“` line-break list, but it serves legacy uGUI Text, not the story
  panel.) So the review note's "the client indents wrapped rows under the bracket" was wrong about the mechanism.
- The frames show a thought opening with a full-width （ and closing with ） right after the last character.
  The later rows of most thoughts start one full-width cell in, under the first character after the （: measured
  in 3022:32/43/72, 1002:109/494 and 3031:17. Some rows start flush with the bracket instead: 2042:12, 2063:24, and
  4312:159's third row, which opens with 『. So the indent is a 　 written into the text, row by row, and only the frame
  says which rows have it. The font draws （ with its ink on the right half of a 37-unit cell, and 　 is 37 units wide.
- The OCR reads the brackets as ASCII ( ), drops the row-starting 　, reads the blank half of ！/？ before ） as
  `　)`, reads a final ） as 」, and loses the （ (30 lines) or the ） (75 lines), or reads the （ as 「.
- `thought_brackets.py` renders each style a thought may have with verify_text's renderer on the line's best
  frame. The styles are: indent per row, a restored （, a restored ）. Over chapters 1-4: 331 thoughts, 323 decided
  (median margin 0.88), 8 undecided (those get full-width brackets only). The overlay stores what the line is
  (opens, closes, indents per row), so the same decisions come out of the text before and after apply.
  `apply_detections.py` writes the style last, over text fixes and overrides. verify_text tries the styles as
  alternatives, and review_lines' text check judges a fix in its best-fitting style. The viewer and verify_text
  needed no layout change: they already draw a row-starting 　.
- Applied 2026-11-23 with --relock: msg_text on 415 + 76 lines in chapters 1-4, nothing else moved. Hard errors
  unchanged. Mid-text ASCII brackets such as `(追憶郷)` are untouched (not checked against frames).

- **Chapters 5-8 from the story channel (2026-11-24, `docs/notes/x5-story-channel.md`).** The phone captures (9:20, AUTO x1) are
  composed into straightbet's layout (`normalize_recording.py`, prefix `st_`): text and cards at 0.7067, backgrounds 0.664,
  pictures 0.941 of the 864-px phone, about the same middle. On 4011 built from them alone every stage scores as on
  straightbet's (OCR 0.928 / 0.926, cards 0.810 / 0.816, backgrounds 183/183, confident motions 36/40).
- **Chapter 5's cards failed the sanity check on readings the apply drops (2026-11-27).** `check_detect.py` failed 5041 on
  5 lines whose motions "rendered alike". Every flagged line in the chapter (9) was typhon01, an open-set guess at
  0.61-0.62 (runner-up green01 0.58-0.59) where the frame shows Subaru standing lower and further right than the centred
  render. Typhon is in no section's data. Against a frame without it, its motions score alike, so the canary fired.
  The apply never takes an open-set pick under `OPEN_SET_MIN` (0.8), so these readings were harmless. Chapter 5 itself is
  healthy: card score median 0.862 (chapter 4: 0.832), 95% confident (94%). The check now counts suspects only on lines
  whose card the apply would take, and prints the others as `(+n on unapplied cards)`. Chapter 4's results still pass.
  The cards stage resumed from the saved detection (`cards.detected`), so nothing was detected again.
- **Chapter 5's motions stage crashed rather than failing its check (2026-11-27).** Two of the four detect pages
  stopped with `TypeError: Failed to fetch` after about 70 minutes. By then 21 of 23 sections were saved; 5212 and
  5213 were left. Those two sections' frame packs match their indexes. Run alone (40 lines each, the same query), they
  pass in 2.3 minutes. So it is not the phone captures' data: a long-lived page lost a request. Its other warnings are
  Pixi deprecation stacks, harmless. `chapter_pipeline.py`'s motions stage now resumes from the shards a cut-off run
  leaves and detects only the missing sections.
- **The `???` speaker mapped to a card, learned across chapters (2026-11-27).** Chapter 6's cards apply stopped on the lock:
  ch000_s1:19 and ch001_s1009:83 would change subaru01 -> citizen_hood01. Both are `???` lines no matcher read. The apply's
  speaker rule casts such a line from the family its label usually shows (`speaker_families`, learned from every
  chapter's clear readings), and chapters 5-6's readings made `???` citizen_hood. `???` is whoever is not named yet,
  so it now maps to nobody (`UNNAMED`). Then the line keeps its cast from the data. On the frames: 19 shows a light orb
  (no card) and 83 shows Elsa as a black silhouette (tagger: empty 0.936; the server data lists nobody). Both have
  overrides with an empty cast (tag `unnamed-speaker`), applied with --relock. Only those two lines moved in chapters
  0-3. The structure check is unchanged, and two applies are identical.
- **Two command detectors did not fit the phone captures (2026-11-27, chapter 6's commands stage failed check_detect).**
  - setjunction: the 分岐発生 banner was on 85% of 33 route lines. All 5 misses were route lines seen on `st_` only, and every
    phone sighting tops out at 0.47-0.50 template correlation (straightbet and くりあ: 0.95-1.0). The phone client shows
    choices as a swipe picker and draws no banner: nothing appears in the -1..8 s window on the frames. `detect_commands.py`
    now marks phone sightings `phone` (no banner reading). A route line seen only there gets setjunction from its choice
    record (medium confidence). On straightbet and くりあ the banner was on 61 of 61 route sightings and 2 of 1,084
    dialogue-choice sightings. `check_detect.py` measures the banner only on sightings that can show it.
  - playfx cut-ins: 17 events scored in the 0.83-0.88 band that should be empty, all `st_`. The phone captures draw the
    item picture larger in the normalised frame: the best scale is 0.13, outside the 0.10-0.12 fitted on straightbet. At
    0.13 real phone cut-ins score 0.96-0.99, against 0.84-0.89 before, so some were missed under 0.85 (058's sword at
    0.841). False matches stay flat across scales (054 at 0.83 on every scale). `detect_cutin.py` scores `st_` events at
    0.12-0.14 and re-scores entries made at the old scales. On a sample of 334 phone events (the band ones plus 250
    random), the band empties: 0 in [0.83, 0.9). The scoring now runs in a process pool (1.8 s an event).
    The full re-score (5,749 phone events) left 2 in the band: item 039, the cat doll, the same cut-in on both choice
    paths of 6061. It sits under the library's sepia tint, which holds the colour match at 0.84. A grayscale match
    lifts it to 0.89 but lifts the false 082 / 054 matches to 0.83-0.86 too, so grayscale is no fix. Both are read by
    hand: `check_detect.CUTIN_READ` (out of the gap count) and `detect_cutin.HAND` (applied).
    Then the ambiguity check caught a second tinted cut-in: a book in the sepia hallway, seen on both choice paths.
    The colour match picks the blue book 084 (0.962 against 0.913). The shape match picks the red book 034 (grayscale
    0.985 against 0.972), and the strip's cover shows 034's plate. `HAND` names the item, so both sightings agree on
    034. Two sightings that disagree would make the line a conflict, and it would be dropped.
  - Chapter 7's commands failed the same gap check on a real cut-in (2026-11-28): the sealed letter 010 (its twin 042
    is the runner-up), applied at 0.875 on both choice paths. On the phone captures a plain, low-contrast picture
    scores 0.85-0.88. The lane went on after a hand entry. Then the gap check got a rule instead: a band event at or
    above the threshold that another recording of the same line confirms (the same item or its twin, at or above
    0.85) is not counted. Events under the threshold, the possible misses, still are. The hand entry was removed, and
    the check passes on chapters 0-7.
- **Chapter 8: points over 999 are real (2026-11-29).** The backgrounds stage failed the points check on 8313: 108 of 147
  readings rejected, all from one recording, all 魅力 = 1020. The frame shows 1020. The bar's boxes hold four digits, and
  the 999 limit (check_detect, apply_detections, reconcile_choices) assumed three. Now 9999. No earlier chapter has a value
  over 999, so locked chapters cannot change.
- **When the batch stops (2026-11-29).** A few single items failing a check (at most 2 sections, events or lines) no
  longer stop it. They are flagged (exit 3, `chN/flags.txt`) and the stage goes on. A real failure stops the stages
  that need it. The other stages of the chapter keep running, and the lane moves on to the next chapter
  (docs/notes/x4-chapter-pipeline.md).
  - A stopped chapter must not fail the others' checks (2026-11-30). Chapter 8's reviews stage stopped, and its 340
    unreviewed quake events and 130 unapplied verdicts then failed chapter 919's backgrounds check. `open_quakes()` now
    also counts a chapter that scanned its effects but has not finished its reviews stage as open and unapplied.
  - Chapter 8's reviews stopped because fx_review.py's whites read event mode's report (`scene_cards_st_ch919.report.json`)
    as recordings: the cards glob `scene_cards_s[bt]_ch*.json` matched it. That glob also feeds build_data.py and
    locate_voices.py. The report is now `archive/event_report_<src>_chN.json`.
  - Flags went to the wrong chapter (2026-11-30). check_detect.py checks every chapter's result files, so chapter 8's 8057
    was flagged in 918, 919 and 920 too, and 918's cards check failed on three sections of three chapters (over the
    2-item limit). chapter_pipeline.py now passes `REZ_CHAPTER`. Another chapter's few items are printed as notes and
    not counted, since that chapter's own check flagged them; a chapter with more than 2 still fails the check. The motion
    share needs 12 lines with a motion (920002: 6 lines, 3 smiles). 8057 (a battle, ikaru 51%) and the cut-in 073 were
    checked by hand (`CARDS_READ`, `CUTIN_READ`). `text_fix.py merge` no longer crashes on a chapter with no corrected line (920).
- **Chapter 8's frame store stopped on a full E: (2026-11-29).** 39 of 56 recordings failed with `No space left on device`
  after 29 minutes. Nothing half-written was left: a recording's pack is built in a temp folder and moved in when
  complete. The story channel's originals (`recordings_st`, 98 GB, all read) moved to F: behind a junction at the old
  path. The rerun wrote all 56 recordings (24.5 min), and E: has 88 GB free after it. The frame store stage now checks
  free space first (0.6 GB a recording still to build) and fails at once when it is short.
- **Event chapters build in event mode (2026-11-29, `docs/notes/x6-event-chapters.md`).** `event_cards.py` splits each
  recording into plays at its menus and matches each play to its section by text. Where versions of one episode are
  close, they are compared on their own lines. A short later play is a choice reload of the same section. The
  output is the scene-cards file the build already reads. Section names repeat (第8話 four times), and A/B parts are
  separate sections, so the playlist title cannot decide. Chapter 910: 27 sections, 1,662 lines, 0 hard errors.
  The earlier finding that one episode can be two recordings was wrong: 第12話A and B are two sections.
  - The commands stage keeps a `commands.detected` mark, and it merges only its own chapter's lines. So a detector
    change needs the marks of every chapter it touches cleared (here chapters 5 and 6: `commands.detected`,
    `commands.done`, `reviews.done`, `final.done`).
- **Event chapters cannot use the scene-card build (2026-11-23).** 910, 912, 915, 916 and 917 are read (122 recordings)
  but the master data has no `AdventureScene` entries for them: each event section is one scene (scene id = section id
  + 0001), and the cached `AdventureSceneProgress` flowcharts are empty. The recordings' title cards are the episode's
  own (「第12話A 大物よこい！」, then the subtitle), and one section's episode can come as A/B recordings. The build found
  no sections; it needs an event mode (recording -> section from the playlist title, one scene each). The chapters lane
  leaves them out; `build_chapter.sh` now fails when it builds nothing.

## What the reports did not list: the second pass over chapters 1-5 (2026-12-01, `docs/notes/ch5-followup.md`)

- **Sepia and negative.** The client grades the whole scene under `profileset,<name>` and keeps it until the next one
  (`ADVPlayer.SetPPSProfile`, line setup). Sepia is `x*(1-w) + w*lum(x)*colour` with w 0.829, colour (1, 0.816, 0.392),
  BT.709 luma in gamma space (fitted on the real-client capture cl_lib_b07, 3 levels MAE); negative inverts. The server
  data holds no `profileset` in any chapter seen, so flashbacks published in full colour. `detect_tint.py` finds them
  by the share of lit pixels the sepia formula can produce at all and by the side strips against every background under
  each profile. The share alone is not enough: dim warm rooms and black screens reach 0.985 too, so it counts only
  where no plain background fits about as well, on frames before the next line (`docs/notes/ch5-followup.md`).
- **Backgrounds are carried over where nothing measured them**: inserted lines (hidden bubbles took the previous
  line's picture), the line before a still (took the still), lines under wide cards, and rebuilt sections whose per-line
  background step never ran (4061: one picture published behind about ninety lines of carriage and road under the white
  whale fog). `check_backgrounds.py` lists candidates.
- **Narration with a speaker.** The build kept the matched server row's speaker on many narration lines (a dash bubble
  before them). The navy box on the frame decides; `check_boxes.py` lists candidates by the box outline.
- **Item cards.** The event-strip detector (`detect_cutin.py`) found 7 of chapter 5's cut-in lines on the phone
  captures; a whole-recording scan by the card's frame and picture, with the cue `cutin_item01` found by waveform
  correlation (0.8-0.99 against 0.1-0.2), found them all (`scan_cutins.py`).
- **Voices by waveform.** Normalised cross-correlation of a clip against a recording (200-5000 Hz) places it: 0.8-0.98
  where it plays, under 0.5 elsewhere. Three of chapter 5's four unplaced clips went in this way; the fourth is silent.
- **Possessed Subaru** is not always `subaru_petelgeuse01`: the cave in 4042 and 2513:125 are `subaru01` with its
  tear and hollow-eye motions (the state matcher accepts 17 of 22 lines for it; no frame shows the other model's blood).
- 5033:24's red burst is `adv_ef_attack_01`, frame for frame.

## Re-running the pipeline

Run Python scripts with `python -I` (isolated: a script folder must never shadow a standard module).

1. `segment_ocr.py` per recording (`process_sb.sh` for the straightbet set), then `build_sections.py archive/scenario_build archive/build_report.json`. Use `python -I -X utf8` when printing Japanese: `-I` ignores `PYTHONIOENCODING`, so the console otherwise gets cp932.
2. `minor_choices.py archive/scenario_build`, then `locate_voices.py` (only when recordings or packs change) and `apply_voices.py archive/scenario_build archive/voice/asr_ch01.json archive/voice_report.json`, in that order.
3. `finalize_rebuild.py archive/scenario_build` (publishes `archive/scenario` and `archive/rebuild/annotated`).
4. `detect_bg.py` (all sections, or named ones), `detect_points.py`, `detect_arrows.py <requests> archive/detect/arrows.json` (requests: `reconcile_choices.py --requests`), `detect_bgm.py` (by recording; independent of the scripts). `detect_faces.py` is retired.
5. `apply_detections.py` (since F2 it always starts from `archive/scenario_build`), then `viewer/tools/build_data.py` and `frame_store.py build` (the recording frames detection and comparison read), **before** card detection. Characters are rendered with their background's lighting, so cards detected over the server's backgrounds score 0–20% confident instead of ~95% (a 2026-11-04 run).
6. Card detection: `node viewer/tools/run.mjs detect "<query>"` (query: `files=…&out=…` for some sections, `placement=<families>` to refit placement, `cards=keep` for motions only; `--workers 4` with `placement=keep` runs four pages, about 13 minutes for chapter 1). Then `check_empty_settled.py`, which reads the new cards. It ends with `check_detect.py`, which fails the run when the results look broken: one motion on most lines, motions that rendered alike, or under 30% confident cards. Never apply results that failed it.
   Then motions (D6): `node viewer/tools/run.mjs detect "motions=traj&placement=keep&out=motions_d6.json" --workers 4` (about 25 minutes; reads the `_src.card` the card step applied, so an `apply_detections.py` run comes first), which ends with `motion_traj.py check`. The variant groups come from `run.mjs detect "motions=traj&variants=1&ss=1&ssres=0.5&smooth=high&out=motion_variants.json" --workers 4` and `motion_variants.py groups` (re-run when models or motions change). The production run uses `&sightings=all&ss=1&ssres=0.5&smooth=high` (about 115 minutes). Tuning the matcher goes through the score caches (`motions=cache`, `motion_traj.py score`), not full runs.
6b. Text: `verify_text.py run archive/detect/text_verify.json --native --workers 10` (about 45 minutes, CPU only), `text_fix.py build archive/detect/text_verify.json <precision.json> archive/detect/text_fix.json --workers 10` (precision table in `docs/notes/d2-text-fixes.md`; `--hold 'video|t=reason'` keeps a line out), `text_fix.py sheets archive/detect/text_fix.json archive/detect/text_review`. `apply_detections.py` applies `text_fix.json`. Redo it after any change of the line set (the overlay is keyed by `_src.video`/`t` and applies only to the text it was made against).
7. `reconcile_choices.py --arrows archive/detect/arrows.json` (writes `archive/detect/choices_wiki.json` from the wiki list, the arrows and the points; it reads "ours" from `_src.pre_wiki`, which `apply_detections.py` writes, so an apply run comes first), then `detect_commands.py detect` (needs the survey tracks; writes `commands_detect.json` and `commands.json`; `check_detect.py` checks it), then the reviewed commands in this order: `detect_cutin.py commands`, `fog_episodes.py`, `detect_quake.py review` (after `detect_quake.py scan`; the verdicts live in `quake_review.json` and are kept on a re-run), `review_commands.py` (flash, sound, white-sweep, fog and quake overlays into `commands.json`). Then `apply_detections.py` (applies its `apply` / `apply_label` options, derives the faces, writes the commands) and `viewer/tools/build_data.py` again. Since 2026-11-15 one `apply_detections.py` run reproduces the published data from the build and the overlays (a second run changes nothing); `transplant_metadata.py` is retired.

After a rebuild that changes the line set (2026-11-12, D1): `finalize_rebuild.py` drops all detection edits, so keep `archive/backup/annotated_before_*`, run `rekey_detections.py` on `faces.json`, `cards.json` and `bg.json` (they carry scenario ids), `apply_detections.py`, then `build_data.py`. `apply_voices.py` needs the system Python (`pykakasi`).
Since 2026-11-16, the following also apply:
- `segment_ocr.py` takes `--unread archive/detect/unread_lines.json`, for the dash- and dot-only lines (`docs/notes/d1-unread-lines.md`).
- The line-keyed review overlays carry the scenario id they were made for, so after the rebuild run `rekey_line_overlays.py archive/detect/fx_*_review.json archive/detect/fx_rank_cutin.json archive/detect/fx_se_cutin.json`. Do it before step 7, or `apply_detections` skips their commands as stale and `review_commands.py` stops.
- `fog_episodes.py` names its episodes by line key.
- Lines that are new to a quake window need verdicts (`detect_quake.py review --unreviewed`, then `--verdicts`), or `check_detect` fails.
- New lines need `verify_text.py run --keys` and `text_fix.py build`.
- `fog_states.py` reads each line's card, so it runs after card detection is applied, then `review_commands.py` and `apply_detections.py` again.
8. Check the affected scenes: `node viewer/tools/run.mjs compare <section>@<scene>,… [--workers N]`
9. `pipeline.py status` lists the stages whose inputs changed since they last ran.
10. A later chapter (2026-11-19, `docs/notes/x2-chapter2-build.md`): `fetch_sb.sh archive/playlist_sb_chN.txt <download dir>` (download, normalise, OCR, segment), extract and decode its voice packs, then `build_chapter.sh N` (scene cards, clips, Whisper, voice search, `build_sections.py --chapter N` into `archive/scenario_build_chN`, choices, voices, a scratch publish to `archive/rebuild_chN`, `check_structure.py --chapter N`). Publishing it (into `archive/scenario_build`, then the detection passes and `apply_detections.py`) is a separate step.

The project is a git repository: code, docs, the scenario archive, the rebuild and the current detection results are tracked; game files, recordings, caches and generated viewer data are ignored (`.gitignore`).

## Where everything lives

All paths are relative to the repository root.

| Path | Contents |
| --- | --- |
| `archive/scenario/` | One file per section, all 21 chapters; rebuilt ch0–1 sections plus `.videos.json` clip subtitles |
| `archive/server/` | Every raw server response, cached so nothing is fetched twice |
| `archive/rebuild/` | `REPORT.md`, and annotated copies with each line's source and detections (`_src`) |
| `archive/backup/` | Original server cache and scenario files, the full OCR run, the annotated files before detection |
| `archive/recordings/`, `ocr_raw/`, `ocr_units/` | The 8 videos and their OCR |
| `archive/movies/`, `archive/voice/` | Decrypted anime clips, decoded voices and transcriptions |
| `archive/detect/` | Detection results (`bg.json`, `cards.json`, `placement.json`, `points.json`) and comparison reports |
| `analysis/scripts/` | Pipeline: `rzclient.py`, `fetch_all_scenarios.py`, `ocr_video.py`, `scene_cards.py`, `build_sections.py`, `apply_voices.py`, `minor_choices.py`, `finalize_rebuild.py`, `detect_bg.py`, `detect_points.py`, `apply_detections.py`, `compare_*.py` |
| `viewer/` | The viewer (`npm run dev --prefix viewer`, port 5180); `viewer/tools/` extracts its data from the game assets |

### Chapter 6's manual pass and lock (2026-12-02, `docs/notes/ch6-manual-pass.md`)

- Chapter 6 is locked (`ch00[0-6]`, 192 sections; 5140 lines). 708 hidden bubbles inserted (1675 found; 83 read by
  hand), 234 half-typed or doubled lines removed, 38 choices, 222 + 6 voices, 185 + 4 sepia lines, 100 white sweeps and
  151 + 31 quakes decided on frames. Structure 0 hard, two applies identical, chapters 0-5 untouched.
- The viewer draws the speaker's card on a line with no card, no `_src.card` and no `_src.shown` (`player.js`). Inserted
  lines on stills and black screens hit it; `ch6-shown` overrides fix chapter 6's 42; chapters 4-5 have the same kind.
- An effect seen in a recording that lacks the next (hidden) bubble lands on the line before it, 5 s into the line:
  10 doubles in chapter 6, rejected by hand; `fx_review.py whites` now assigns a white before a line's text to that line.
- Fixed 2026-12-02: the viewer's speaker-card fallback no longer fires on lines with no card and no detection (`shown='empty'`); the purple lightning over Petelgeuse is `adv_ef_invisible_big_dark_smoke` and the undead's aura `adv_ef_invisible_dark_smoke` (docs/notes/ch6-manual-pass.md); the yellow-white burst is still unplaced (starburst texture of attack_01 / flash03).

## Chapter 8 manual pass and lock (2026-12-02)

Chapter 8 (第3章, 36 sections) is locked; details in `docs/notes/ch8-manual-pass.md`. New facts: a white fog vignette washes out
`detect_bg`'s colour comparison (it chose the Crusch garden for ~320 lines in 8032-8034), so `bg_vignette.py` compares
contrast-normalised side-strip structure instead; `apply_links` drop accepts a `branch` index for forks whose branches carry
the same label; a twin only works after a dead-end pred. Open: 8013:106 (path-dependent fork), key 104001, beast Tarco card
name, 14 held text fixes.

## Event chapters 910-920: manual pass and lock (2026-12-03 / 04, `docs/notes/x6-event-manual.md`)

All eleven event chapters were given the manual pass (quake / flash / sound / white verdicts from frame sheets, sepia runs,
item cut-ins, narration boxes, backgrounds, hidden-line reading, unmatched cards) and are locked (`LOCKED` in
`apply_detections.py` covers `ch91x` and `ch920`). 31 recordings the text match could not place are named in
`analysis/overrides/event_sections.json`; sections the staged build lacked were added in test mode. Check limits moved by
judgement: `check_detect` background switches that score >= 0.9 no longer count, marginal motion / state limits widened
(2% -> 2.5%, 40% -> 45%), and short sections with one dominant act are in `CARDS_READ`. Each decision with its reason is
in the note (items 1-27). Judgement caveats: quake verdicts came from thumbnails only; 'unread' hidden-line readings were
sampled in 916/919/920 only and left out elsewhere; some two-person / silhouette card lines stay as published.

## Cross-chapter gap audit and fixes (2026-12-05)

A zero-re-decode, existing-data-first audit (`analysis/scripts/audit_gaps.py`, `analysis/scripts/audit_tier3.py`) across all
718 locked sections (`ch000_s1`, `ch001–ch008`, `ch910–ch920`) found and fixed remaining Tier 1–3 gaps:

- **Tier 1 — Missing scenes & voice clusters:**
  - Restored `ch001_s1026` scene 24 (`交渉`, `本編：ヴィルヘルムVer.`, 23 lines + 3 choices) from `sb_byZulHjXgp4` 3.3–105.3 s
    (previously listed in `KNOWN_MISSING`); stage-rebuilt `ch001_s1026.json` (`136 -> 159` lines), scoped-rekeyed `1026`
    overlays, ran BG/points/cards/states on the 23 new lines, and verified gains/text on frames.
  - Restored `ch002_s2517` scene 5100 (`村へ`, `IFルート：姉妹`, `is_end=1`, 37 lines): lines were already present but tagged
    `5090` due to OCR misreading `IFルート` as `ドルート` on `sb_ilp3zN26koc` 234.7 s (`scene_tags` override). Empty master
    scenes dropped `3 -> 1` (only unrecorded/unreleased `8012@2010` remains).
  - Fixed `NAME` regex in `apply_voices.py` and `voice_skeleton.py` (`\d{2,3}` + optional `_\d+` suffix): previously dropped
    all 282 `_02hon_` clips in ch2 and 31 suffixed clips across ch1–ch6. Added 286 verified voice overrides + 58 slot-placed
    clips (`+45` ch2, `+13` ch1); ch2 unplaced clips dropped `297 (205 long, 11 clusters) -> 24 (8 long, 0 clusters)`.
  - **Ch5 source gap (verified, unfixable from current recordings):** ~58 `adv_movie_122xx..126xx` anime clips in
    `archive/movies/` are absent from the `リゼロス ストーリーなど` ch5 recordings (the uploader cut out anime movies, leaving
    only static `adv_pic_*` stills).
- **Tier 2 — Structure, forks & choices:**
  - Fixed `ch001_s1002` Wilhelm Ver. (`261`) and Mimi Ver. (`278`, scene 34) route choices (`key 103302` now locks properly;
    progression issues `2 -> 1`, only `104001` for `8012@2010` left) and dropped `1002:162 -> 163` skip so Julius Ver. plays
    all of scene 49 (`229..243`, Julius tracksuit disguise).
  - Unmerged 40 repeated-line / choice-collision unlabelled forks (`t2-fork-unmerge` + `t2-wave2`) and chained 4 `ch911`
    multi-skit compilations (`911003, 911073, 911169, 911174`), restoring ~1,500+ hidden/skipped lines (unlabelled forks
    `71 -> 22`). Removed `6261` unreachable duplicate hidden lines (`ch6` hard errors `2 -> 0`).
  - Enabled late `apply_choices`/`apply_gains` on inserted/hidden lines in `apply_detections.py` (restoring `2058:46735`
    choice) and single-option choice clearing (`1007:79` bogus `コノコノT/イ1ミヒ7コ` choice). Fixed garbled choice labels
    (`2514:18`, `2611:37`, `4072:41`), `1010:120` empty 3rd branch, `4023:31/37` reload duplicate, and removed `919002:137`
    (Skip confirmation dialog popup).
  - Updated `apply_rewards` for ch4 (`MAX_GAIN_PHONE = 500` + 3-line lookback): ch4 all-zero-gain choices `93 -> 75`.
- **Tier 3 — Visual, background, cut-in & speaker fixes (all visual overrides frame-verified on batched contact sheets):**
  - Fixed 4 wrong-character groups (20 lines): `ch911_s911053` Echidna (`echidna01`, was `julius_mantleoff01`), `6062`/`6161`
    witch cultists (`witchcult01` ×3, was `mimi01`), `920001` Hetaro (`hetaro01`, was `mimi01`), `915005`/`915007` Bitter
    (`bitter01`, was `ram01`).
  - Fixed 16 wrong-outfit / stray-character lines (`3053:43`, `8041:17424`, `919002:138` `emilia_magical01`, `7016:7`,
    `1045:168`, `913018:40`, 4 `adv_cutin_item061` cat-mabeast lines, and 6 empty/CG frames).
  - Fixed 87 single-line wrong backgrounds (`bg_score < 0.70` or `None` flanked by `p_score >= 0.90`, `102 -> 17` remaining).
  - Restored missing item cut-in `adv_cutin_item091` on `913002:75` (+3 `adv_cutin_item061` cut-ins in `916`/`917`), removed
    `1001:20` (`チュートリアルガチャ` UI screen; carried dropped-branch tracking through `apply_removals` -> `check_structure`),
    and fixed 128 unambiguous OCR speaker typos (`腎人/習人マイクロトフ -> 賢人マイクロトフ`, `習人/腎人ボルドー -> 賢人ボルドー`,
    `サテラ(？ -> サテラ(？)`, `タフネ -> ダフネ`, `レムからの手細 -> レムからの手紙`, etc.).
- **Verification:** Two `apply_detections.py` runs identical (`--relock` then lock-checking pass rc=0); `build_data.py` clean
  (0 unresolved conditions, 0 unreachable route ENDs); `check_structure.py` gives 0 hard errors on all 19 non-ch1 locked
  chapters and only the 2 known `1002` parallel-scene `c3a_replay` false positives on ch1.
- **Remaining known/deferred items:** `8012@2010` (`key 104001`, no recording); Ch5 missing anime movie placements (cut from
  source recordings); small `left_to_review` effect queues (`ch3`: 9, `ch7`: 1, `ch8`: 13); `scan_cutins.py` not yet run on
  ch1–ch4; minor OCR text polish (Tier 4).

### Follow-up: white fog, Ch5/Ch7 anime movies, Ch1–Ch4 cut-ins, SE-to-FX & `8012@2010` (2026-12-05)

- **`ch008_s8012@2010` (`剣聖讃歌[♪]`, `key 104001`) confirmed unreleased in the live game:** master data tags it
  `IFルート：Coming soon...` with `unlock_condition: "???"` (matching unreleased ch9 stubs `9011@2010`, `9022@3010`), `8012`
  has no follow-up IF sections in `AdventureSection`, no `1040` branch in server `branch_work_list`, 0 voice files, and no
  `adv_sc_80122010.png` thumbnail in the final 1.19.7 AssetBundle. Nothing is lost or missing from recordings.
- **White fog extracted & restored (`774` lines across ch4 & ch8):** extracted `adv_ef_white_fog01/02/03.prefab` (plus
  `eff_adv_fogsteam01.png` and `eff_adv_fog_line01.png`) into `viewer/public/bgfx/` and enabled `adv_ef_white_fog0[1-3]` on
  `playfx` / `playfxstate` in `viewer/src/commands.js` (same `ADV_ef_black_fog_a/b/c` states as `black_fog`). A full-archive
  `frame_store` white-border vignette scan + visual verification found white fog in both ch8 (`8032–8034`, `8313`: 555 lines)
  and ch4 (`4023` Rom's smoke bomb, `4061/4092/4101/4102` White Whale mist, using `adv_ef_white_fog02` radial streaks on
  `4102` falling-sky lines: 219 lines). Stored in `archive/detect/white_fog.json` and applied via `apply_white_fog` in
  `apply_detections.py`.
- **Recovered all 62 unused `adv_movie_12*` anime clips (`72/72` placed, 0 unused):** the ch5 `アニメシーンなし` recordings
  left 0.4–0.6 s pure-black edit splices at every removed clip. Fast `ffmpeg` black-cut detection across `ch005_s5011–5044`
  and `ch007_s7011–7016`, aligned against 3-frame contact sheets + Whisper transcripts, placed all 55 ch5 clips (`12105` +
  `12201–12518`), all 4 ch7 Memory Snow clips (`12601–12604`), and 3 missed ch4 Episode 20 clips (`12002, 12004, 12008`).
  Extended `apply_inserts` in `apply_detections.py` to support `clip` inserts, `FINISH` anchors, and late inserts after hidden
  lines.
- **Ch1–Ch4 item cut-ins (`scan_cutins.py 1 2 3 4`):** found and visually verified 26 new unpublished item cut-ins (`ch1` +3,
  `ch2` +8, `ch3` +12, `ch4` +3; ch1–ch4 total `84 -> 110`). `detect_tint.py 1 910 918 919 920` confirmed 0 missed sepia
  flashback runs.
- **Effect detector blind spots & missing viewer prefabs:** audited `fx_scan_ch4.json` (which had 0 entries in
  `fx_flash_review.json`), ch3's unreviewed queues, and `se_no_fx` lines whose short/localized effects fell below `fx_scan`'s
  lead threshold (`magic_iceshield01`, `magic_heal01`, `elec_hit02`, `wilhelm_attack01`, `magic_fire02/03`, `mimi_attack01`,
  `magic_wind01`). Visually verified and restored 97 `playfx` animations, and extracted all missing `adv_ef_*` prefabs to
  `viewer/public/bgfx/` (27/27 published `adv_ef_*` prefabs now present, 0 missing).
- **Verification:** two `apply_detections.py` runs identical (0 warnings, rc=0), `build_data.py` clean, `check_structure.py`
  0 hard errors on all 19 non-ch1 locked chapters (only ch1's 2 known `1002` `c3a_replay` false positives).

### Follow-up: low-confidence card clusters, `talk_chara` mismatches, remaining anime movies, `explosion_l01` FX & OCR junk (2026-12-05)

- **7 more unused anime movies recovered (`150/153` placed):** pixel-matched 7 of the 10 remaining unused clips in `sb_*`
  recordings (`adv_movie_10301` in `1042:120`, `10303` in `1043:25`, `11001` & `11005` in `2062:89/162`, `11701` in `4061:4`,
  `11801` in `4071:2`, `11901` in `4081:29`). Only `01004a/b` (unrebuilt ch0 tutorial) and `11705` (unused alternate AssetBundle
  clip before `4062:203` `11706`) remain unplaced.
- **`talk_chara='1'` mismatches & hidden-line card fixes (35 lines):** audited all 37 single-character `talk_chara='1'`
  speaker/model mismatches on batched contact sheets and fixed 35 confirmed bugs (plus 2 bonus neighbor multi-character lines):
  wrong single characters (`2041:60149` Rem, `2061:37284` Subaru, `3043:100` Otto, `3046:30715` guard, `3051:78208/83167` Zelga,
  `6022:18` Ram as `rem_pokerface01`, `6051:59861/63688` Elsa as 3 monkeys, `7511:14331` Wilhelm as `pack01`, `8024:75595` Tarco,
  `913020:10192` Kurara, `ch915` 4 Churro lines as `anastasia01`, `915025` burly man silhouette as `citizen_man01`), missing
  2-/3-character groups (`911151:26020` Alcor+Tesera, `913010` Ram+Rem/Beatrice, `914023:18079` Subaru+Al, `915002:62335/87609`,
  `915009:89469`), and 6 blank/fade/flash frames.
- **Low-confidence `open` card clusters (106 lines across 8 clusters):** clustering all 1,308 `tags='open'` lines surfaced major
  systematic misclassifications: **Regulus (`regulus01`) restored on all 20 lines** (`911075` 11 lines + `911082` 9 lines; was 0 in
  the entire archive); **21 RPG event lines of shirtless `subaru_prison02`** fixed (`916010/018/022` 18 lines -> `subaru_quest01`,
  `917017` 3 lines -> empty); `8034` 23 white-fog `subaru01` -> `subaru_kenkibanka01` (+ `8034:60894` -> `madara_summon01`);
  `916007/009` 18 Demon Lord (`魔王`) lines `citizen_hood01` -> `roswaal_quest01`; `7511` 16 empty blizzard narration lines
  `pack01` -> empty; `1006` 4 hooded Felt lines -> `citizen_hood01`; `912029` 4 Kan/Chin/Ton lines -> `kan01\nchin01\nton01`;
  `915025` remaining 5 father silhouette lines -> `citizen_man01`. Spot-checking all 23 `bg_score < 0.65` runs (>= 4 lines)
  confirmed 23/23 already have the right background asset.
- **`explosion_l01` animations (+36 `playfx`), stray-Latin OCR (9 lines), ghost speaker typos (10 lines) & ch8 fog (4 lines):**
  visually verified and restored 35 `adv_ef_explosion01` blasts and 1 `adv_ef_snow_attack` (`5023:34`) across 46 unchecked
  `explosion_l01` lines (`7 -> 43` with `playfx`); fixed all 9 garbled/truncated stray-Latin OCR lines (`5213:195` `'CI'`,
  `7011:138` `'TEU'`, `8061:27` `'0000000D00700D0'`, `911079:8`, `911112:1`, `911144:10`, `913013:26`, `914030:42`, `915009:58`),
  10 `ch912` `忘黒`/`忘需 -> 忘霊` speaker typos, and 4 `ch8` `adv_ef_black_fog` lines (`8045:172-174`, `8052:53`).
- **Verification:** `apply_detections.py --relock` + lock-check identical (`rc=0`, 0 warnings); `build_data.py` clean;
  `check_structure.py` 0 hard errors on all 19 non-ch1 chapters (ch1 has only the 2 known `1002` `c3a_replay` false positives).

### Pilot benchmark (`flash_lite` vs `flash`) & deterministic OCR/duplicate cleanup (2026-12-05)

- **Pilot test on 3 diverse sections (`ch002_s2514`, `ch004_s4061`, `ch008_s8013` — 491 lines):** ran `flash_lite` and `flash`
  side-by-side via `run_workflow` on compact script dumps and checked every unique flag on video frames:
  - **`flash_lite`** caught only **4 / 17** real bugs (24% recall; missed all 7 real bugs in `ch008_s8013`).
  - **`flash`** caught **17 / 17** real bugs (100% recall, ~100% real-bug precision once playback-order branch/hidden-ID layout
    is respected): subtle kanji/kana OCR typos (`MP関理 -> MP関連`, `うのが -> 今のが`, `香み込む -> 呑み込む`, `――――日目 -> ――一日目`,
    `災跋 -> 災厄`, `間の中で -> 闇の中で`, `レムリ、白崎 -> レム！　白鯨`), mismatched brackets (`「…』`, `〈…》`), trailing `く`
    UI-arrow artifacts (`けどく`, `ようですなく`), a mid-typing duplicate (`8013:99`), and wrong backgrounds (`2514:95`,
    `2514:173`, `4061:148-151`).
  - Visual verification also proved essential: `flash` caught the right buggy lines, while frame checks corrected 3 LLM guesses
    (`関連` not `管理`, `今のが` not `こういうのが`, `レム！` not `レム、`) and kept SEGA's own in-game typo (`4061:12` `暴荷台`).
- **Deterministic zero-token cleanup applied across all 20 chapters (inspired by pilot findings):**
  - Removed **37 visually verified mid-typing partial-typed duplicates** (preserving `7011:77`'s voice onto `7011:78`; 7 of 44
    candidates were real separate lines with continue-triangles/voices and kept).
  - Fixed **3 verified single-line outfit flips** (`6022:21` `subaru_after20y01`, `911053:10/25` `echidna_valentine01`).
  - Stripped **38 spurious trailing-`く` UI continue-arrow OCR artifacts** (`のよく`, `かなく`, `だよく`, `ぞく`, `けどく`, etc.)
    and fixed **200 unambiguous paired bracket mismatches** (`「…』`, `『…」`, `〈…》`, `《…〉`), plus all 13 pilot-verified
    text/BG fixes.
- **Verification:** two `apply_detections.py` runs identical (`rc=0`, 0 warnings), `build_data.py` clean, `check_structure.py`
  0 hard errors on all 19 non-ch1 chapters (ch1 still only the 2 known `1002` `c3a_replay` false positives).

### Full-archive two-stage `flash` script audit + visual verification (2026-12-05)

- **Pipeline (`analysis/scripts/audit_playback_prep.py` + `run_workflow` with `flash` workers):**
  - Dumped all 718 locked sections (72,686 lines) in true `branch_list` playback order (`#CHOICE`/`#BRANCH` markers) into 152
    compact chunks on disk.
  - **Stage 1 (`flash` script audit):** 152/152 chunks succeeded (0 failures), flagging 2,309 candidates (`1,866` OCR typos,
    `80` partial duplicates, `301` BG/flow, `62` character/outfit).
  - **Stage 2 (`flash` vision verification):** Rendered 192 high-res 12-tile contact sheets (`1,939` text crops + `356` full
    visual frames; `t_read` tuned to `+3.4 s` for `st_*` auto-speed and `+1.15 s` for `sb_*` fast-tap). 192/192 sheets
    verified (0 failures): `1,108` `fix_text`, `257` `confirm_bg`, `85` `fix_speaker`, `77` `remove_dup`, `40` `confirm_chara`,
    `72` `keep_as_is` (original SEGA in-game typos / false positives preserved), `656` `uncertain` (withheld for safety).
  - **Stage 3 QA & apply:** Automated guards confirmed 0 invalid BG IDs, 0 invalid Live2D IDs, 0 slash-corrupted strings, and
    spot-checks (`sheet_text_060`, `sheet_vis_015` — 24/24 exact) matched frames cleanly. Applied **1,556 visually verified
    overrides** to `analysis/overrides/lines.json` (`1,102` text fixes, `257` background fixes, `85` speaker nameplate fixes,
    `40` character/outfit fixes, `72` mid-typing duplicate removals with voice preservation).
- **Verification:** `apply_detections.py --relock` + lock-check pass identical across all 19 affected chapters (`rc=0`, 0
  warnings); `build_data.py` clean (`0` unresolved conditions, `0` unreachable route ENDs); `check_structure.py` 0 hard errors
  across all 19 non-ch1 chapters (ch1 still only the 2 known `1002` `c3a_replay` false positives).
- **Stage 2b peak-ink recovery, targeted GPU motion re-matching & residual cleanup (2026-12-05):**
  - **Stage 2b (`58` peak-ink / side-by-side sheets for the `656` previously `uncertain` items):** auto-selecting the
    max-text-ink dialogue-box frame inside `[t0+0.25 .. t_next-0.15]` dropped `uncertain` from `656 -> 95` (85.5% resolved)
    and recovered **543** more visually verified fixes (`500` OCR text, `34` speaker, `6` BG, `3` duplicate removals).
  - **Targeted GPU motion matching & matcher split (`detect_states.py --use-character`, `matcher_rules.py`,
    `apply_detections.py`):** split `strong` into `strong` (card overrides) vs `strong_motion` (explicit non-empty motion
    overrides) so `states.json` populates expressions on character-overridden lines, and ran `detect_states.py --use-character
    --keys` on 185 blank-motion overridden lines across 42 Live2D models (RTX 4070 SUPER, 1.9 min -> `184/185` matched, e.g.
    `regulus01` `19/20` lines now have real expressions; overall `motion set` +116 across overridden lines).
  - **Residual cross-field fixes:** fixed all **35** multi-character `talk_chara` slot-count mismatches (`tc_mismatch -> 0`),
    fixed all **9** case-sensitive motion filenames (`_face_option01_r -> _face_option01_R` in `4062`/`5012`/`5022` and
    `states.json`; `bad_mot_file -> 0`), and verified/restored **10** combat `playfx` animations (`8` `adv_ef_attack_01`
    starbursts on `rem_arm_hit_body01` + `2` `adv_ef_zangeki01/02` slashes on `weapon_stab01`).
  - **Final cross-archive sanity check (all 718 locked sections / 72,686 lines):** `bad_bg=0`, `bad_model=0`,
    `bad_mot_pref=0`, `bad_mot_file=0`, `tc_mismatch=0`; `apply_detections.py --relock` + lock-check identical (`rc=0`, 0
    warnings); `build_data.py` clean; `check_structure.py` 0 hard errors across all 19 non-ch1 chapters.

### Chapter 6 manual playthrough QA + archive-wide viewer & detector fixes (2026-12-06)

- **Viewer Live2D face-layer bugs fixed (applies to all 20 chapters):**
  - `viewer/tools/extract_motion_graph.py` previously extracted only Unity AnimatorController Layer 0 (`motion`), omitting
    Layer 1 (`face`). Because extracted `.motion3.json` clips all carry `Meta.Loop: true`, one-shot face clips without a
    same-name `*_w` file (`face_ikaru02 -> face_ikaru_w` on 79 models, `face_ikaru03 -> face_ikaru_w` on 79 models,
    `face_ikaru2/3 -> face_ikaru_w` on 2 models, plus terminal clips like `face_tameiki`, `face_unazuku`, `face_kangaeru02`
    — 383 lines archive-wide) looped forever back to `t=0` (high neutral brows / pinched mouth). Regenerated
    `viewer/public/live2d/motion_graph.json` with Layer 1 `face_next` for all 304 models, wired `nextFaceState()` in
    `viewer/src/live2d_motion.js`, and restricted looping to `_w` and `_face_talk_*` clips.
  - `stage.playMotion()` previously called `anim.clearFace()` unconditionally before `playFace()`, snapping darkened-eyes
    faces back to default bright eyes (`act_normal_w`) on consecutive `face_*` transitions and wiping faces on `option`-only
    lines. Updated `stage.js` to clear face only on act-without-face calls, added `faceFade` crossfading and duplicate
    face/loop guards in `live2d_motion.js`, and ensured `idle()` clears stale face state on re-entry.
  - Added `bgEffectLayer` (behind `cardLayer`) in `viewer/src/stage.js` and persistent effect handling in `commands.js` and
    `player.js` so `adv_ef_invisible_big_dark_smoke` / `adv_ef_invisible_dark_smoke` render behind Live2D cards and persist
    across consecutive lines.
- **Archive-wide systematic data fixes (applied via `analysis/overrides/lines.json`):**
  - **Character cards over CGs (15 lines archive-wide -> 0 remaining):** visually verified all 15 lines with
    `adv_still_*`/`adv_pic_*` and non-empty `character`; cleared 6 false cards over real CGs (including `ch006_s6021:45120`
    `adv_still_069`) and corrected 9 false CG BGs over real Live2D cards (`s2023`, `s2025`, `s3033`, `s910014`, `s912002`).
  - **Consecutive hidden dash duplicates (39 pairs removed archive-wide):** verified continuous-bubble dash duplicates
    (`dt <= 3 s`), including `ch006_s6022:47129` and `ch006_s6262:54527`.
  - **Missed `st_*` black curtain wipes (267 transitions recovered across 14 `st_*` chapters, 66 in Ch6):**
    `detect_commands.py:black_runs()` required `ustd < 6`, rejecting every wipe on `st_*` phone captures where bottom UI
    buttons remain drawn over the wipe (`ustd ≈ 72`). Fixed `black_runs()` for `is_phone(v)` and verified 267 vertical
    curtain wipes (`wipeout,wipe_side_l` + `wipein,wipe_side_l`, including `ch006_s6042:9` `――ビシトーの酒場・昼`).
- **Chapter 6 targeted audio, outfit & combat VFX fixes:**
  - **Rem `"い、きて"` voice (`ch006_s6011:53`):** replaced false-positive bark `vo_adv_rem,advg_rem_doui` (accepted despite
    `null = 0.862 > corr = 0.837`) with `advs_rem_006els_060707` (`corr = 0.985`).
  - **20-years-later bark banks (`subaru_after20y`, `ferris_after20y`, `beatrice_after20y`):** `detect_barks.py` mapped
    speaker names globally (`スバル -> subaru`, etc.) and ignored the 3 `*_after20y` banks (135 cues already cached),
    causing young-voice damage/death grunts (`advk_subaru_death`, `advk_subaru_kirare`) to match old-Subaru lines.
    Re-detecting all 46 Ch6 videos without bark subtraction and with a `null` guard upgraded 86 wrong young-voice barks
    (`0.80–0.998`, e.g. `6022:6` -> `advk_subaru_after20y_syazai` 0.968, `6021:70` -> `advg_subaru_after20y_patrasche`
    0.940), added 92 missing `after20y` barks, and cleared bad-null false positives.
  - **`subaru_after20y01/02/03` outfit flickering (22 lines across 10 Ch6 sections):** visually verified and locked all 22
    single-line outfit flickers (including `ch006_s6041:75`) and set `ch006_s6032:74` to held `face_ikaru2_w`.
  - **Black-BG fight VFX + SFX (`s6024`, `s6063`, `s6162`, `s6262`) & missing Ch6 SEs:** restored 56 visually verified
    `playfx` entries (`adv_ef_protect01`, `adv_ef_attack_01`, `adv_ef_zangeki01/02`, `adv_ef_invisible_big_dark_smoke`) and
    55 audio-verified missing SEs across the black-BG fights (`weapon_clash01`, `wilhelm_attack01`, `weapon_stab01`,
    `tumble01`, `slapping01`, `elsa_attack01`, `invisible_hand02`), library book-close/door (`6022:97` `bump01`, `6022:100`
    `door_lib_open01`), and Ch6 narration/walk lines.
- **Verification:** `apply_detections.py --relock` + lock-check identical (`rc=0`), `build_data.py` clean (`rc=0`),
  `vite build` clean (`rc=0`), `check_structure.py` 0 failures across all 18 non-ch1 chapters, and cross-archive sanity
  check 0 errors (`bad_bg=0, cg_cards=0, bad_model=0, bad_mot_pref=0, bad_mot_file=0, bad_voice=0, bad_se=0, bad_fx=0`).

### Full-archive 3-pass audio (barks + residual SFX) & linked VFX rework (2026-12-06)

- **Pass 1 — Full-archive bark re-detection across all 809 recordings and all 87 `vo_adv` banks (`audio_mix.py`, `detect_barks.py`):**
  - Fixed `audio_mix.py:load_data()` glob (`ch00*_s*[0-9].json` -> `ch*_s*[0-9].json`), which had excluded all 11 event
    chapters (`ch910–ch920`, 476 recordings) from audio mixing, bark detection, and residual SFX detection.
  - Updated `detect_barks.py` with explicit speaker-to-bank mappings and `banks_for_line()` routing all 87 cached
    `vo_adv` banks (`meleo`, `alcor`/`alcor_off`, `lilac`, `tesera`, `rem_pokerface`, `rem_ogre`, `rem_y`, `ram_y`,
    `wilhelm_y`, `subaru_after20y`, `ferris_after20y`, `beatrice_after20y`, `echidna`, `frederica`, `garfiel`, `theresia`,
    `mary`, `minerva`, `carmilla`, `sekhmet`, `typhon`, `milde`, `mild`, `russell`, `conwood`, `green`, generic NPC banks),
    excluded existing barks from subtraction on re-runs (`classes=('bgm', 'se', 'voice', 'movie')`), and added a `null`
    guard (`nl >= c - 0.10 or (nl >= 0.75 and c - nl < 0.15)`).
  - Scanned all 809 recordings (60,134 spoken line sightings): multi-recording pair agreement at `>= 0.80` reached **95.8%**
    (2,013/2,101; `meleo` 96%, `rem_pokerface` 100%, `subaru_after20y` 95%, `ferris_after20y` 100%, `beatrice_after20y` 100%).
    Published `archive/detect/voice_cues.json` lifted applied voice cues from **8,097 -> 13,264 (+5,167)**, including
    **4,327 new cues across `ch910–ch920`**, and allowed pruning 171 now-redundant Ch6 bark-only overrides from `lines.json`.
- **Pass 2 — Reworked full-archive residual SFX scanner (`detect_sfx_residual.py` -> `archive/detect/sfx_residual_hits.json`):**
  - Diagnosed why raw clamped log-mel residual correlation previously failed (D7 negative result above): 395 SE pairs had
    raw correlation `>= 0.80` due to shared attack-decay envelopes and 1/f spectral tilt, and `scan_one` lacked cross-effect
    winner-takes-all (WTA) suppression.
  - Replaced `scan_one` with **frequency-differenced (`np.diff(Rdb, axis=1)`) overlap-save block-FFT correlation**
    (`NFFT = 4096`) on active-envelope-trimmed SE templates + cross-effect WTA ranked by robust `z`-score (keeping UI SEs
    inside WTA so they absorb themselves before filtering). Mutual SE pairs `>= 0.50` dropped from 395 to 3 (`walk01` vs
    `walk01_loop`, `exp_sky_l01/m01`, `whitewhale_vo_damage01/roar01`), lifting true SE peaks from `z = 1.9–5.1` to
    `z = 10.1–58.4` across all 235 SEs (including loops like `crowd01_loop` and alias cues like `beat01`).
  - Scanned all 809 recordings (subtracting BGM + story voices + Pass-1 barks + movies -> 78,752 WTA events). Calibrated
    length-normalized thresholds (`act_s >= 0.35s`: `z >= 10.0, corr >= 0.19, z_margin >= 3.8, raw_corr >= 0.35`;
    `act_s < 0.35s`: `z >= 12.0, corr >= 0.40, z_margin >= 5.0, raw_corr >= 0.75`; plus multi-recording corroboration and
    relaxed VFX-paired lookup for lines already carrying a matching `playfx`, rejecting 340 post-scene-card / battle-gap
    hits) achieved **88–89% ±2-line multi-recording agreement** (vs `detect_sfx.py`'s 79%) and ~98–100% spot-check accuracy.
  - `sfx_residual_hits.json` (6,481 hits across 601 recordings: 6,159 global + 148 multi-rec + 174 VFX-paired) merged into
    `apply_detections.py:apply_sfx()` without overwriting confirmed `sfx_hits.json` hits, lifting total published SE
    placements from **2,876 -> 4,634 (+1,758)** (line-start `se`: 2,328; delayed slot-2 `se,`: 2,306).
- **Pass 3 — Frame-verified SE-linked VFX recovery (`archive/detect/vfx_se_linked.json`):**
  - Probed all 799 lines across all 20 chapters carrying a VFX-linked SE (old or Pass-2 recovered) with no `playfx`,
    extracting transient peak frames across centered 814×1080 panels (`681` visual spikes -> 35 contact sheets) and visually
    reviewing every panel across 5 parallel review shards.
  - Verified and restored **299 missing `playfx` commands** across 18 chapters (`adv_ef_iceshield01` ×79, `adv_ef_zangeki02`
    ×34, `adv_ef_explosion01` ×30, `adv_ef_protect01` ×30, `adv_ef_attack_01` ×22, `adv_ef_flash02` ×20, `adv_ef_flash01`
    ×16, `adv_ef_zangeki01` ×15, `adv_ef_premagic_enemy_s` ×12, `adv_ef_magic_light` ×10, `adv_ef_invisible_big_dark_smoke`
    ×5, `adv_ef_juliusspecial01` ×5, etc.), applied via `apply_vfx_se_linked()` in `apply_detections.py` (total archive
    `playfx` now 1,235).
- **Verification:** `apply_detections.py --relock` + lock-check identical (`rc=0`), `viewer/tools/build_data.py` clean (`rc=0`),
  cross-archive sanity check across all 718 sections / 72,904 lines: 0 errors (`bad_bg=0, bad_model=0, bad_mot_pref=0,
  bad_mot_file=0, bad_voice=0, bad_se=0, bad_fx=0`).

### Per-route key unlocks, Live2D placement & texture fixes, multi-card playback, and state re-detection (2026-12-06)

- **Per-route challenge key unlocks & unreachable exchange-key sections (`viewer/tools/build_data.py`, `viewer/src/shell/progress.js`):**
  - All 37 locked choices across Ch1–8 were already derived from `AdventureScenarioBranchCondition` + `AdventureChallenge` master data (not guessed), but `progress.js:onClear()` only checked `k.challenge.section === sid`, so clearing any single route of a splitting section (e.g. Beatrice's path in Ch6 `6042`) awarded all 5 keys of that section.
  - Added exact `scene` / `notScene` requirements in `build_data.py` for all 12 multi-route `AdventureChallenge` keys across the 6 splitting challenge sections (`1001`, `1010`, `1019`, `2012`, `3021`, `6042`), gated medal-exchange keys (`type >= 7`, no challenge) to runs that visited the key's `source` scene, marked unplaced keys (`104001` in `8012`) so they do not award spuriously, and updated `progress.js:condMet()` so shop/event-only section keys with no in-story key (`s4411`, `s5111`, `s5211`, `s5311`, `s5312`) no longer permanently deadlock those IF branches once their real story route prerequisite is met.
- **Systematic Live2D placement, texture, and low-face-box fixes (`extract_placement.py`, `detect_states.py`, `petelgeuse_undead02.model3.json`):**
  - Audited all 304 models in `states.json`: zero missing `.motion3.json` extractions (`majyu_monkey01` and `majyu_monkey_boss01` already had all 17 clips). The 15 models failing motion detection (`50–100% empty/review`) had wrong live framing or broken textures:
    - `extract_placement.py` dropped `CH_top.z` on 9 perspective-placed models (`D_CAM = 10.0`: `daphne01 z=-5.30`, `petelgeuse_undead01/02 z=-3.75`, `majyu_monkey_boss01 z=-1.73`, `tarco_beast01 z=+3.91`, `octopus01/shark01/torgaprios01/whitewhale02 z=+4.07`), and 15 models (`majyu_monkey01`, `majyu_monkey_boss01`, `edoww01`, `echidna_valentine01`, `typhon01`, `pack_costume01`, `daphne01`, `petelgeuse_undead01/02`, `tarco_beast01`, `octopus01`, `churro01`, `madara01`, `madara_summon01`, `priscilla_halloween01`) differed from raw `ac_base` due to perspective `z` or Sega scenario-level `:offset:scale` parameters. Added `D_CAM = 10.0` projection and multi-pose GPU-fitted `OVERRIDES` (plus `multi` slot overrides for `majyu_monkey01` ×2/×3 and `witchcult01` ×3).
    - `petelgeuse_undead02.model3.json` had `Default-ParticleSystem.png` (64×64) sorted ahead of `texture_00.png` (the only model in all 304 with a wrong slot-0 texture), turning it into a white blob; fixed to `["textures/texture_00.png"]`.
    - `detect_states.py` used a hardcoded `face[:, :, 30:128, 31:133]` box that missed low-positioned creatures like `majyu_monkey01` (rows `133..187`); added an automatic full-card fallback when `<25%` of a model's mask falls inside the default face box.
  - Re-rendered stale atlases and re-ran `detect_states.py` on all 1,066 lines of those 15 models: accepted detections jumped from **10 -> 834** (`+52 tie = 886/1,066` matched), including **9/9 (100%)** single `majyu_monkey01`, **12/12 (100%)** `majyu_monkey_boss01`, **480/538** `churro01`, **109/115** `edoww01`, **25/25** `daphne01`, **33/33** `echidna_valentine01`, **88/93** `madara01/madara_summon01`, and **28/32** `tarco_beast01`.
- **Multi-character placement & duplicate-ID motion playback (`stage.js`, `player.js`, `analysis/overrides/lines.json`):**
  - `stage.js:place()` now honors optional per-`n` `c.multi[n]` overrides (fixing floating 2×/3× `majyu_monkey01` and 3× `witchcult01` while preserving exact `ui_charaposition.prefab` placement for `cl_cal_cards`, `ram+rem`, `kan+chin+ton`, and `urugarumu01`).
  - `stage.js:cardFor/playMotion/playOptions/talkText` now accept `slot` (fixing duplicate-ID casts like 3× `majyu_monkey01` where `cast.find(...)` always returned `cast[0]`), and `player.js` now plays every slot's motion/options/lip-sync on multi-character rebuilt lines instead of only `ids[0]`/`motions[0]`.
  - Visually verified and assigned exact per-slot `act_ikaru` / `act_bikkuri` motions for all 11 Ch6 multi-monkey lines in `analysis/overrides/lines.json` (32/32 Ch6 monkey lines now animated).
- **Verification:** `apply_detections.py --relock` + lock-check (`rc=0`), `build_data.py` (`rc=0`), `vite build` (`rc=0`), `check_structure.py` (`0` hard errors across all 18 non-ch1 chapters), cross-archive sanity check (`model=0, mot_pref=0, mot_file=0`), headless Chrome Progression suite (13/13 assertions exact), and live viewer canvas screenshots of `6051:101/116/117/134` matching the real game frames.

### Systematic fixes: state `wide` early-frame leaks, residual SFX waveform verification & sidelobe dedup, and short voice-cue bias (2026-12-24)

- **State matcher (`detect_states.py` -> `archive/detect/states.json`):**
  - **Early-frame `wide` leak:** Diagnosed `ch915_s915012:136` (`subaru_butler01`, `……あぁ、わかった。\nじゃあ、チョコケーキはどうだ？`) showing `AC_subaru_butler01_act_zetsubou` (horrified despair face) instead of calm smiling `act_hohoemu,face_normal03_w`: `decide_on()`'s `wide` pass ran `face_search()` on settled recording frames (`r >= 0.8s`) against `self.sn`, which included pre-expression transition poses (`g = 0.0–0.4s`) of every `act_*`. At `g = 0.1s`, `act_zetsubou` renders a neutral open-eyed face (`fit = 0.9401`), beating real settled poses and blocking `combo`. Fixed `Model.__init__` to restrict `self.sn` for `kind == 'A'` to settled poses (`g >= 1.0` and face-gradient cosine similarity to `g = 5.0` `>= 0.90`, fallback `ix[-1]`). Re-scanning all 13,968 `wide`/`tie`/`review` lines across 260 models fixed **3,980** early-frame leaked entries (`3,266` state changes, including `23/25` `wide+zetsubou` leaks and `1,388` calm faces recovered from `tameiki`/`unazuku`/`shinken`/`ikaru`/`zetsubou`/`kyodatsu`).
  - **`first`-pass right-body / wrong-face combo block:** Diagnosed `ch915_s915012:44` (`subaru_butler01`, `……よし、完成だ。\nなんとか俺一人でも作れたぜ`) showing angry gritting-teeth `AC_subaru_butler01_act_kessin_w` (`win_fc = 0.7715`, `first_card = 0.9190`) instead of hands-on-hips + calm smile (`act_kessin,face_normal02_w`, `cfit = 0.9445`, `combo_card = 0.9594`): when `first_ok` held (`fit <= -0.30`), `decide_on()` gated `combo` with `oc[0][1] > fit + COMBO_GAIN`, comparing the combo face against `S`'s idle-body face-only score (`fit = 0.9382`, whose whole-card correlation was `-0.0186`) instead of `win_fc`, and also allowed `wide` to swap bodies without checking whole-card correlation. Patched `Model.decide_on()` so that when `first_ok` and `win_fc < 0.88`, a combo with `cfit >= FIT2 (0.93)` and `cfit >= win_fc + 0.06` upgrades cleanly if `combo_card >= 0.70` and either `S` has no comparable face or `combo_card >= top_card + 0.02`, while the `first_ok` `wide` fallback also checks `top_card >= 0.70` and `top_card >= first_card - 0.05`. Sweeping all 15,227 `first`-pass lines (`fit <= -0.30`) across 297 `(card, opts)` groups fixed **203** entries (`160` `first->combo`, `43` `first->wide`; 22/22 visual spot-checks verified across all buckets, including `ch915_s915012:44` -> `act_kessin,face_normal02_w` and `ch915_s915012:113` -> `act_kessin,face_shinken_w`, with negative control `ch915_s915012:47` untouched). Combined state fixes moved `3,574` published `motion` fields.
- **Residual SFX false positives & self-sidelobe duplicates (`detect_sfx_residual.py` -> `archive/detect/sfx_residual_hits.json`):**
  - Diagnosed 25/33 `notice01` (Return by Death vocal sting) occurrences as false positives — 23 triggered by the unsubtracted solo-piano intro (`t ≈ 1.8s` and `21.0s`, missed because `bgm_adv_heartwarm02_cd1_21`'s quiet intro exceeds `detect_bgm.py`'s `START_WITHIN = 40s`), plus 2 duplicate self-sidelobes at `+0.8s` (`ch008_s8022`, `ch008_s8033`).
  - Ran a full 234-SFX × 65-BGM collision scan and a phase-coherent waveform NCC audit across all 792 recordings (8 kHz on all 5,429 non-loop residual hits + 22.05 kHz full-band re-check on all 167 low-8k hits): dropped **130** confirmed false positives (`z22 < 13.5 & pk22 < 0.20`: `34 notice01`, `27 weapon_clash01` on `comical03`/`every07`, `11 morning_bird01`, `10 stomach_grumble01`, `8 special01_1`, `8 door_jail_open01`, `7 echidna_transform01`, etc.) and **96** verified exact-echo / sidelobe duplicates (`35 beat01` half-wav echoes, `15 wilhelm_attack01`, `10 wind02`, `9 magic_iceshield01`, `8 aura01`, `5 notice01`, `4 large_bell01`, `3 elsa_attack02`, `2 warn_bell01`, etc.), plus added non-loop sidelobe suppression to `detect_sfx_residual.py:decide()`.
  - Published `notice01` dropped from 33 to the **6** genuine recording-verified events (`ch004_s4102[72]`, `ch005_s5041[129]`, `ch005_s5114[164]`, `ch006_s6071[19]`, `ch008_s8022[45]`, `ch008_s8033[39]`); `95` total published SE placements (`51` `se` + `44` slot-2 `se,`) cleaned.
- **Short voice-cue sub-syllable bias (`detect_barks.py` -> `archive/detect/voice_cues.json`):**
  - Diagnosed `ch915_s915012:136` carrying `advk_subaru_kirare` (0.24s pain grunt at `lag = 0.453s`) instead of `advk_subaru_aiduchi05` (`わかった！`, 0.70s at `lag = -0.012s`): `detect_barks.py:search()` rescored unpadded `B = full[i]`, letting ~0.24s grunts match a single syllable inside a longer spoken word.
  - Fixed `detect_barks.py:search()` to rescore top-10 candidates with `FLOOR` silence padding on both sides (`pad_l = 10`, `min_win = 52`).
  - Phase-coherent 8 kHz waveform NCC audit across all 13,264 applied cues against each speaker's full `vo_adv` bank replaced **507** high-confidence wrong cues (`top1_z >= 25, top1_pk >= 0.35, z >= 1.8×old, pk >= old + 0.12`: `advk_subaru_kirare` ×122, `advg_subaru_kiduki` ×71, `advg_subaru_aiduchi` ×41, `advk_subaru_kirare02` ×34, `advg_emilia_aiduchi02` ×28, `advk_subaru_death` ×18, etc.) and cleared **27** 22.05 kHz-verified zero-voice short phantom cues (`dur <= 0.6s`, `z22 < 10`, `pk22 < 0.19`, no `ikigire` candidate), updating `504` published `voice` fields.
- **Late-intro BGM back-dating & reusable verifier (`analysis/scripts/verify_audio_wav.py`, `archive/detect/bgm_music.json`):**
  - Added reusable `analysis/scripts/verify_audio_wav.py` (`--sfx`, `--barks`, `--bgm`, `--video`, `--chapter`, `--apply`) for phase-coherent waveform verification of residual SFX, voice cues, and late-intro BGMs.
  - Waveform-verified and back-dated **26** late-intro BGM segments (`40 <= pos <= 65` after a quiet stretch, `z >= 18 & pk >= 0.25`: `bgm_adv_heartwarm02_cd1_21` ×16, `kinpaku02` ×4, `every07` ×3, `fuon04` ×1, `heartwarm01` ×1, `every02` ×1) where quiet intros exceeded `detect_bgm.py`'s `START_WITHIN = 40s`.
- **Verification:** Backed up to `archive/backup/2026-12-24_systematic_fixes/`; `apply_detections.py --relock` + lock-check (`rc=0`), `diff_fields.py` (`72,593` lines: only `motion`, `voice`, `se`, `bg_music`, `command`, 6 `empty`-refused `character` lines, and `_src` provenance moved), `viewer/tools/build_data.py` (`rc=0`), asset integrity check (`bad_mot=0, bad_se=0, bad_vo=0`).
