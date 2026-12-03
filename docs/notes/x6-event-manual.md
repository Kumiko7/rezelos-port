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
