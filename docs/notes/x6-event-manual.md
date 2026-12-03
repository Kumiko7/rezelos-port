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
