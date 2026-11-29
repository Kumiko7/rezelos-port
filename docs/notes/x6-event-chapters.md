# X6: event chapters (910-920) in the pipeline (2026-11-29)

The event chapters could not be built: `scene_cards.py` maps each recording's title cards to (section, scene) through
the master data's `AdventureScene`, and the events have no entries there (their cached scene flowcharts are empty too).
Chapter 910 built 0 sections (2026-11-23).

## What an event recording is

- Each event section is one scene. Its server file holds only part of its lines, often garbled (910009: 8 lines; the
  recording shows about 20).
- A recording starts on the episode-select menu (`第N話`, extras 開放済み / 閲覧する), then the title card, the story,
  and ends on the event logo or the next episode's menu. `build_sections.good_unit` already rejects the menus.
- Section names repeat: four sections are called 第8話, two each 第7話, 第11話 and 第12話. A/B parts are separate
  sections (第12話A is 910010, B is 910001).
- A straightbet recording (全選択肢) can hold several plays, with the menu in between:
  - two episodes (第8話A: 910023, then 910026; 第8話B: 910008, then 910005; 第7話: 910021, then 910022);
  - an episode and then a reload of its choice to take the other option (第11話: units 2-21, then the choice line again
    with the other reply).
- Some sections are near-duplicate versions of one episode. 910009 and 910024 share most lines and differ in a few
  (910009 has a "coming soon" line; the replies after the choice differ). The recording shows one episode with both.

## Event mode (`event_cards.py`)

`build_chapter.sh` runs it instead of `scene_cards.py` for N >= 900. It writes `scene_cards_<src>_chN.json` in the same
format, so `build_sections.py` and everything after run unchanged.

1. A recording is split into plays at its menus.
2. The first play is matched to the section whose server lines it covers best (rapidfuzz ratio >= `SAME`). The server
   only donates the identity; the lines come from the recording.
3. Sections within `RIVAL` (0.25) of the best are versions of one episode. Each is scored again on its own lines only
   (those no rival has), and it must win by `MARGIN` (0.10). Under `MIN_COVER` (0.40), or without a margin, nothing is
   decided: printed `UNDECIDED`, and the play gets no cards.
4. A later play of at most `REPLAY_MAX` (8) story units, or one that decides nothing, is a choice reload. It gets the
   same section, and the build's replay logic makes it the choice's other branch.
5. Each play gets a card at its first story unit, naming (section, scene 1), and a CLEAR card after its last. The span
   widens from the first and last matched units to the neighbouring story units.
6. `<out>.report.json`: the versions passed over (`alternates`, not built), sections without a recording, and the
   undecided recordings.

## Chapter 910 from straightbet (24 recordings)

- 27 sections built, 1,662 lines; 910024 is an alternate of 910009; no section without a recording; nothing undecided.
- `check_structure.py`: 0 hard errors. 6 choices have empty labels (`c4_empty_label`): not looked at yet.
- Spot checks: 910009 starts on its narration (no menu text), and its choice line has both replies (18 / 20). 910005
  starts after the menu, on the second episode of its recording.

## Sources

- Straightbet has playlists for 910, 912, 915, 916 and 917, all read, but covers only part of each (910: 24 recordings
  for 28 sections; 912: 22 for 47; 916: 15 for 34).
- The story channel has one video per section for every event chapter (911: 224). Since 2026-11-29 its event
  chapters with no straightbet video (911, 913, 914, 918-920) are in `READ_ST` and are being read.
- `batch.sh` `CHAPTERS` runs 910, 912, 915, 916 and 917 (straightbet) after chapter 8, then the story-channel ones,
  which wait for their reading.

## Open

- A chapter builds from one source. Filling straightbet's missing event sections from the story channel needs a
  two-source build, or a switch of those chapters to the story channel once it is read.
- The heavy stages (voices, commands, reviews) have not run on an event chapter yet. With the 2026-11-29 failure
  handling, a stage that fails stops only what needs it, and the lane goes on.
- The empty choice labels of 910.
