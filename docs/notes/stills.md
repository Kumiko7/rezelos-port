# Story stills (2026-11-17)

## What the game has

- **`adv_pic_*` (455).** Anime screenshots, framed like the anime clips: a square on black with the ANIME tag.
  Background detection matched these already.
- **`adv_still_*` (94).** Full-screen story CGs at the screen's 3:4: 1536 × 2048 mostly, 15 at 2880 × 3840. The odd one
  is `adv_still_001`, 1536 × 4616 with an `adv_still_001_pan_up.prefab`. `convert_media.py` already extracted them to
  `viewer/public/bg/`, but nothing ever matched them against the recordings, so lines showing a still got whatever
  background came closest (1013's market composite was read as `adv_bg013a_street`, with Emilia drawn on top).
- **`gallery_still_*` (81).** The gallery's copies; not used.
- **Names.** The files are numbered only. The cached server data has no still or gallery list (only
  `gallery_priority` on chapters), and the server is gone.

## How the client shows one (decompiled, `ScenarioUtil`, `View`)

- **Naming.** A still is a `bg_picture` value. `NormalizeBGPath` lowercases it and, when the name contains "still",
  makes it `Still,adv_still_NNN` (adding the `adv` prefix if missing). `IsStill` tests for `Still`.
- **Text panel.** `View.ShowTextPanel` picks the text panel by line kind: speaker 0 (`adv_tell_chara`), system 1,
  still 2 (`adv_tell_illiustration`), monster 3, monster on a still 4. The illustration panel has its own base image
  (`img_tell_base_06`) but the `adv_tell_chara` animator.
- **Characters.** `IsStill` does not hide them: the client draws whatever `character` lists. The recordings show no card
  on a still (the whole panel matches the still at ≥ 0.99), so a still line lists nobody.
- **Pans.** The strings `_pan_up`, `_pan_down` and `is_pan` point to pan prefabs chosen by suffix. Not needed for
  chapters 0–1 (adv_still_001 does not appear); not read further.

## Detection

- **Scan.** Every recorded line's frame at +1 s from the frame store was scored against the stills: 14,153 frames,
  about a minute, no video decoding.
- **Framing.** Stills are framed like backgrounds, stretched to the screen with 13% overscan; straightbet shows them
  1.11× larger, as it does backgrounds (`SB_BG_W`).
- **Separation.** 164 line sightings scored ≥ 0.95 against a still and none between 0.8 and 0.95; 17 stills appear.
- **`detect_bg.py`.** The stills are now candidates like any background. The full run changed 147 lines, all to a
  still, and nothing else. 16 stills are used; 140 of the 142 scored lines are ≥ 0.98. The rest are the first lines of
  still runs, where the +1 s frame is still a fade, and the smoothing gives them the next lines' still.

## Applied

`apply_shown_cards`: a still line lists nobody (`_src.shown` = `still`), whatever the card step read: those readings
were made against the wrong background. Published changes against `archive/backup/stills_before/`: `bg_picture` 148,
`character` 142, `motion` 41. A second run changes nothing; `check_structure.py` is unchanged.

## Viewer

`player.js` uses the illustration panel for a speaker's line on a still (narration keeps the system panel). The
background code already drew `adv_still_*` correctly.

## Measured

On 1013@5, 22 still lines, against the D5 run:
- scene check 0.085 → 0.65;
- zoom-corrected fit 0.11 → 0.93 (the scene check is low on straightbet footage because of its 1.11× framing);
- the whole scene: 0.37 → 0.59, 20 → 42 of 59 lines passing the fit.

By my reading of the sheet (a candidate), the viewer shows the same still and bubble as the recording.

## Open

- Pans (`adv_still_001_pan_up`) for later chapters.
- Card detection ran against the old backgrounds on these lines; it doesn't matter, as still lines list nobody.
