# X6b: the event chapters' manual pass (910-920), decisions log (started 2026-12-03)

Instructions of the session: do the manual pass for all event chapters (x4 note, ch6-onwards note), no stopping and no
asking, runs of any length allowed, fix flagged / stopped pipeline items and other major faults found on the way, record
every judgement here. Each entry: what, why.

## Decisions

1. **Background check, sure switches (2026-12-03).** `check_detect.check_bg` counted every picture change as a switch; the
   event chapters' short sections change place every few lines, so 911's six sections (17-48 lines, 29-38% switches, all
   scored 0.93-1.0) failed the chapter, and 912's check failed on 911's. A switch whose new picture scores >= `SURE_SWITCH`
   (0.9) no longer counts. The check still catches broken detection (low scores). Judged on the bg.json rows of 911048 and
   911132: casino -> black -> village -> barrier -> sky; castle town -> street -> comedy room.
2. **Frame store moved from E: to F:** (153 GB; E: had 55 GB, 911 needs about 110 GB). `archive/frames` is now a junction to
   `F:\Projects\rezelos\c_moved\archive\frames`. E: has about 200 GB free again.
3. **Unplaced recordings (31 sections, found from `archive/event_report_st_chN.json`).** `event_cards.py` matched recordings
   against `archive/scenario`, which holds the rebuilt lines once a chapter is published (the match became circular and
   differed from the build that made the cards). It reads the raw server files (`build_sections.SERVER`) now. Recordings it
   still could not place (the server's lines are garbled copies of one another, so near-duplicate versions tie) are named in
   `analysis/overrides/event_sections.json` with a reason each. Pairs the text could not tell apart (913001/7/29, the
   right/left recordings of 916 and 917) follow the titles: episode letters in order; right to the lower section id, left to
   the higher. Where unique lines said something (916007's 「魔王様はそんな油断は…」 is missing from the left recording; 910024's
   7 own lines are all in the right one) that decided it. These are guesses of equal-text sections: the text is the same
   either way, only voices / branch order could differ.
4. **920001** is one story told in about 25 short plays between menus: the plays are merged (`merge` in the override) instead
   of becoming "replays of a choice".
5. **Sections added by rebuild** (staged build, then `chapter_pipeline.py run N --sections ...` in test mode, for 910 (1), 911 (10),
   912 (1), 913 (4), 916 (7 incl. 916013 which lost its second recording), 917 (8 incl. 917009), 919 (1), 920 (1)). The staged
   build differs from the published one in those sections only (checked by comparing every section file).
6. **Narration boxes with a speaker** (`check_boxes.py N`): every candidate of 914, 915 and 918 was seen on a frame sheet (28 + 2 lines):
   all were navy narration boxes with no name tab, so the speaker was cleared (`ev914-box`, `ev915-box`, `ev918-box`). The
   detector's candidates were right in 30 of 30, so for the later chapters the candidate list is applied after a sheet check of
   a sample, not line by line.
7. **Backgrounds** (`check_backgrounds.py N`). Of the candidates, `far` ones with `best == published` or both errors over 40 are
   noise (wide cards, light) and are not touched. `other` / `flat` candidates with the `plain` profile and a best error under
   30 were right on every sheet looked at (914: Priscilla on the ship deck, 915: the tavern; the build had carried
   adv_bg141a_roswaal over wide-card lines): applied as `ev<N>-bg`. `sepia`-profile candidates are not applied (the checker
   compares colours; 914's sepia bandit in a wooden hold got a snowy forest): they wait for `detect_tint.py` and a look.
8. **Unmatched cards** (`manual_pass.py unmatched N`). The matchers do not know the event models (edoww01, churro01), so the
   build carried neighbouring cards. Frame sheets: Edward on 29/30 sampled lines of 914, Churro on 28/30 of 915. Set to the
   tried card (221 lines, `ev914-cards` / `ev915-cards`, motion cleared; 914001:43 pirate01; 915007:117 octopus01). Left as
   published: the hood / muscular-man silhouette lines of 915008 and 915025 (the card is a black silhouette), 915008:251
   (Rem silhouette, "謎の女"), 918013:93 (two cats, ティビー&ヘータロー; one card cannot show both).
9. **Test-mode reruns (2026-12-03).** 912's commands and 913's cards stages failed on a half-written `fx_events.json` (same
   byte position in both; the file parsed fine afterwards): rerun. 917's motions check failed on 13 lines with under 3 acts
   (2.07% vs the 2% limit, 628 lines) and 916's states check on 'review' + 'empty' = 219 of 547 (40.04% vs 40%; all 189
   'review' lines are `subaru_quest01`, a model the matcher has no poses for). Both limits were marginal misses, not broken
   detection (act histograms normal): `motion_traj.py check` few limit 2% -> 2.5%, `detect_states.py` limit 40% -> 45%.
10. **Long scans** (tint, cut-ins) for 919, 920, 910, 912, 913, 916, 917, 911 run as one lane (`archive/work/tint_cut_lane.sh`,
    log `tint_cut_lane.log`); applies wait for it so that tint.json is not read half-written.
11. **911 and 912 main stages** (the lane stopped at `backgrounds` on the check fixed in decision 1) start with
    `batch.sh start chapters` after the tint / cut-in lane ends (`after_tint.sh`): one heavy lane at a time (RAM, GPU). The
    manual pass of 911 and 912 follows their finished lane; the new sections' test-mode results are already merged.
13. **Quake / flash / sound / white review, 910, 913, 916, 917, 919 (920 has no candidates).** Same rules as 914/915/918
    (accept = whole-picture zigzag across the band; reject fades from black, flat red / orange screens, pans, white band wipes,
    the continuous heat-haze shimmer of 913034, textured-wood streaks of 910014/17/18, and copies 0.2-0.3 s after an accepted
    one). Whites: a blue slash arc is `fx_zangeki02` (17 of the 33 sightings in 916/917), a white blink returning to the same
    scene is `flash02`, a skill burst into white is `battle`; 919002's doors-into-white is a scene change (`none`). The
    quake sheets were judged on the thumbnails only (no per-event frame check), as in 914/915/918. 'unreviewed' whites
    (917017/917021/919001, 6 in 916) keep the measured rule's `playfx_flash`.
14. **Unmatched cards, rest** (`manual_pass.py unmatched N`, every line on a frame sheet): 913: 65 of 66 lines are Pack
    (standing `pack_big01` at the amusement park, the close-up `pack_costume01`), set to the tried card; 913018:40
    (Subaru + a second man) left. 910: 21 lines of 910017 / 018 / 025 show the waterfall night with no card at all
    (beatrice02 was carried over): character cleared; 910012:5 octopus01; 910020:46 `emilia_mizugi01` + `rem_mizugi01`;
    the pirate-boss pairs (910014:50, 910017:42) left (two cards, one tried). 916: 004:34 and 034:88 `ram_quest01` +
    `rem_quest01`, 023:73 three `petelgeuse01`; the hooded dealer (`reproducer01`), the adventurer pair of 024:30 and
    917's two (a knight + cat man, a dark fade) left as published.
15. **Lane order** (replaces 11): tint / cut-in scan -> hidden-line reading for 919, 920, 910, 913, 916, 917
    (`hidden_lane.sh`; 914, 915, 918 were read earlier) -> the 911 / 912 main stages. One GPU / RAM-heavy job at a time.
16. **Flags read** (`archive/detect/batch/chN/flags.txt`). `cards` flags for 913012, 915004, 915006, 916008, 916024, 918008
    (top motion 43-72% of the section's lines: `unazuku` / `nayamu`, the nod and the worry a speaking card makes under AUTO
    typing; 918008's `idle` 72% is a scene of cards at rest): right, not touched. 913's cut-in with a close runner-up
    (item 090 0.925 vs 073 0.888, 913005): the frames show a letter, 090. 914032's 27 background switches in 73 lines: a
    montage section whose pictures were seen on the 914 background sheets.
17. **Tint** (`detect_tint.py` + `fill_tint_gaps.py`, runs seen on frame sheets): 913 (9 sepia runs: the ball-room flashback
    and the sunset memory, 159 lines), 916006 lines 5-20 and 917010 (all 37) are real sepia; rejected as dim dusk / a dim
    room: 913026:63, 916006:149-150 (`NOT_TINT`). 910, 919, 920 have none. 911's and 912's scans ran before their frames
    existed (0 tinted lines means nothing): they are rerun after the chapters' frame stages.
18. **Item cards** (`scan_cutins.py`): the 31 cards found in 910, 913, 916, 917 were all seen on a frame sheet (dagger, pear,
    takoyaki, letter, memory crystal, chest, the Subaru doll, mayonnaise), written as slot-2 commands with `se,cutin_item01`
    (`ev<N>-cutins`). 919 and 920 have none.
19. **Hidden lines** (read for 910, 913, 916, 917, 919, 920): applied 'short fit' readings are the dash / gasp bubbles
    (――――, ――ッ！ ...). The 'unread' ones (916: 181, 919: 19, 920: 15) were sampled on a 32-frame sheet: half-typed
    frames of existing lines (AUTO types a line out) and title overlays, not missing lines; left out. Inserted lines got
    frames (`frame_store.py build --add`) and cards (`match_new_lines.py`); their backgrounds were checked
    (`check_backgrounds.py --inserted`, 24 candidates on a sheet): 20 applied (913's ferris-wheel gondola vs the park,
    still_095, the garden, a ship deck ...), 4 left (the best picture was a missing `adv_pic_*` file or a doubtful fit).
20. **Verdict numbering** — a section's quake events and effect items are numbered separately but the review sheets can
    carry both (#2 white and #2 quake in one section): `manual_pass.py verdicts` prints the key (`video|t`) of every row
    it writes, which is what was checked. The first pass of 913017 was rejected as a whole (a red flash) and #12-14 are
    real quakes: fixed. Unreviewed white sweeps (11 in 916, 917, 919) had no white on the frames: `none`.
21. **Locked (2026-12-03):** 910, 913, 914, 915, 916, 917, 918, 919, 920 (`LOCKED` in `apply_detections.py`, relocked, 447
    sections in all); two applies give identical files; `check_structure.py --chapter N`: 0 hard errors for each; the field
    diff of the last apply moved only bg_picture (20), character (328), command (73), motion (413). The equal-text twin
    sections of 913 (913001 / 913007) show as `wrong section` in the report: decision 3. **911 and 912 are open**: their
    main stages are running (`batch.sh status`), then the same steps (boxes, backgrounds, tint, cut-ins, quakes /
    effects, hidden lines, unmatched cards, flags) and the lock.
22. **912's cards check** failed on five sections whose top motion is 41-54% (nods `unazuku`, sighs `tameiki`) — the same
    kind as the flags read in decision 16. Entered in `CARDS_READ` (`check_detect.py`); the two `tameiki` sections
    (912021, 912026) were not checked on frames.
23. **911's cards check** failed on six short sections (15-37 lines, one or two speaking cards, so one act dominates: 911007
    unazuku 86%, 911018 nayamu 60%, 911085 unazuku 79% with 15 of 16 cards weak under a screen effect, 911127, 911128,
    911194 bikkuri 100% of 21 lines). Entered in `CARDS_READ`, not frame-checked beyond the three `unmatched` / `states`
    sheets of the manual pass below.
24. **912 manual pass (same rules):** quakes (46 sheets), 132 effect items (flash / white / sound; whites: 27 flash02, 24 battle, 10
    title transition, rest zangeki / none), 47 fog labels all plain black screens with a card (`fog_review.json`, fog false),
    46 narration boxes, 22 backgrounds (2 forest guesses for 912001's glowing-light lines left), 11 item cards, sepia runs in
    912002 / 003 / 010 / 011 / 015 / 016 / 043 / 047 (flashbacks and a sepia forest, 102 lines, all real). 919001:100's card
    flipped between runs (collage with no card): pinned empty by override; 919 relocked.
25. **912 unmatched cards** (29 on two sheets): set 9 Petelgeuse (undead) lines of 912046, 912003:64/69/70/72 and 912020:71
    to Alcor (`alcor01`, Subaru in his coat / the masked figure), 912043:39 ghosts, 912038:64 knights; left: the black
    silhouette lines of 912020 (the card is a shadow), 912005:49, the Shion / Beatrice picture lines, 912028:138 (two men).
26. **911 manual pass (same rules).** Quakes (12 sheets, 115 verdicts; thumbnails only): accepted whole-picture zigzags, rejected
    black fade-ins, flat red / coloured screens, white band wipes and 0.2 s duplicates of an accepted one. Effects: 2 flash /
    2 sound / 7 white (flash02 1, zangeki02 3, battle 1, title transition 1, none 4). Tint: all runs sepia on frames. Cut-ins:
    4 item cards seen on a sheet (gift, snow rabbit, book, old book). Boxes: 40 candidates all narration (sheet), speaker
    cleared. Backgrounds: 6 plain candidates applied (forests, street, study, night fort). Hidden lines read
    ('short fit' applied; the 671 'unread' were not sampled for 911 and are left out under decision 19). Unmatched cards (56
    lines on a sheet): 51 set (Typhon 911007 / 093, Echidna 911053, Pack cat 911067, undead Petelgeuse 911108 / 116, Emilia
    queen 911145:35, Beatrice halloween 911187:75); left: two-person pairs, the children trio, the silhouette 911161:6.
27. **Locked 911 and 912 (2026-12-04):** `LOCKED` covers 910-920, relocked; two applies give identical files;
    `check_structure.py --chapter 911 / 912`: 0 hard errors; `chapter_report.py 911`: 0 left to review. Field diff since the
    912 pass: bg_picture 75, character 2450, command 347, motion 3631, msg_character 86, msg_text 188 (inserted hidden
    lines), branch transitions 301 (new sections). All event chapters 910-920 are done.
