# Override review: a cheap model checks a section (2026-11-20)

A small model (Haiku) reads a section's script as text, flags lines that look wrong, then checks each flag against
the recording on screenshots, proposes fixes, and checks each fix on a fresh screenshot. What it accepts is a
candidate: a stronger model turns it into `analysis/overrides/lines.json` entries (`manual-overrides.md`) after
looking at the sheets itself.

The reviewer touches nothing but `analysis/scripts/review_lines.py` and the files it writes under
`archive/review/<section id>/`. If it cannot do the job with what that script gives it, the script is what gets
improved, not the reviewer's reach.

## Tools

- `analysis/scripts/review_lines.py`: every step (`script`, `flag`, `shots`, `motions`, `outfits`, `bgs`, `fix`,
  `decide`, `status`, `export`). State in `archive/review/<sid>/state.json`.
- `viewer/tools/review_shots.mjs`: the viewer, headless, playing chosen lines one at a time in compare mode with the
  section's lines patched as the override would set them (`apply_line_overrides`, plus the act motion played, which
  the viewer otherwise plays only where detection read one). Its own build (`viewer/dist-review`) and port (5187),
  so it runs beside `run.mjs` and the batch's chapter lane. Writes nothing into `archive/detect`.
- Sheets: recording | viewer now | viewer with fix, at 1 s of game time into the line and at its end, with the three
  bubbles at full size underneath. The recording frames are cut with ffmpeg from `archive/recordings` (the line's
  main sighting; 1 s of game time is 0.2 s in straightbet's ×5 recordings). A render takes ~10 s for a handful of
  lines once the build exists (first build ~25 s).

## The reviewer's brief

The prompt given to the subagent (model haiku), with `<SEC>` filled in:

> You are checking one section of a rebuilt visual-novel script (Re:Zero, Japanese) for data errors. You may only run
> `.venv/Scripts/python.exe -I -X utf8 analysis/scripts/review_lines.py <command> ...` from `C:/Projects/rezelos`
> (Bash) and read the files it prints (Read). Do not open, search or edit anything else, and do not write files.
>
> 1. `review_lines.py script <SEC>`, then read the script it prints. Look for lines where something seems wrong:
>    - text: OCR slips (wrong kanji, stray characters such as 「..0」 「D。」 「4？」, a line cut off or repeated);
>    - speaker: the name does not fit who is talking;
>    - cast: the character drawn does not fit (someone absent from the scene, the speaker missing when they should be
>      there);
>    - outfit: ▶OUTFIT changes that the story does not explain (a change of clothes mid-conversation);
>    - bg: ▶BG changes that the story does not explain (a room change mid-conversation, a background that flips for one
>      line and back). `adv_pic_*` are event pictures and `adv_bg001_black/white` fades: those are normal;
>    - expression: an act that clearly contradicts the line (laughing at bad news, angry while thanking).
>    Flag only what looks wrong, not what is merely unusual: `flag <SEC> <id> <kind> "<why>"`. 5-25 flags is typical.
> 2. `shots <SEC>`, then read every sheet it prints. The RECORDING is the truth: the data is right when the viewer
>    matches it, however odd the story. Ignore differences that are not data: the points bar numbers, the AUTO/SPEED
>    buttons, slight zoom or brightness, where the text sits vertically in the bubble, blinks, mouth and the phase of
>    a motion. Compare: bubble text (character by character), speaker name, which characters are on screen and their
>    clothes, background, facial expression.
>    - viewer matches the recording: `decide <SEC> <id> ok "<what you compared>"`;
>    - they differ: propose a fix with `fix <SEC> <id> field=value ... --why "<what the recording shows>"`. Fields:
>      `msg_text` (exactly as the recording's bubble, ／ is not used: write \n for a line break), `msg_character`,
>      `character` (model ids; `outfits <family>` lists them), `motion` (`motions <model>` lists them; one per
>      character), `bg_picture` (`bgs <SEC>` lists them). Then `shots <SEC>` and read the new sheet.
>    A line marked ⚠PARTIAL COPY is a half-typed reading of the next line: flag it (kind other) and escalate it
>    without a fix; its screenshot shows typing in progress, which is not its text.
> 3. For each fix sheet: accept only if the "with fix" column matches the recording in **every** field the fix sets
>    (`decide <SEC> <id> accept "<what now matches>"`). An expression matches only if it is clearly the same face
>    (eyes, brows, mouth), not merely closer. If one field matches and another does not, propose a new fix with only
>    the matching field, accept that, then `decide <SEC> <id> escalate "<what is left, e.g. the face: furrowed brows,
>    wide eyes; tried odoroku>"`. If you cannot get it right in 3 fixes, or the problem is not one these fields can
>    fix (a line that should not exist, a missing line, a wrong link), escalate it with what is wrong and what you
>    tried. A fix you judge wrong: `decide ... reject`.
> 4. Every flagged line ends with a decision (`status <SEC>` shows any left). Report: the counts (flags, ok, accepted,
>    escalated) and one line per accepted or escalated id; and anything the tools did not let you do.

## Test on 1019 (2026-11-20)

Two Haiku runs on 1019 (169 lines), each about 4 minutes and 130-160k tokens. Nothing was applied: the workspaces are
`archive/review/1019_run1` and `archive/review/1019` (run 2, with `overrides_proposed.json` and `escalated.json`).
Every accepted fix below was checked by hand, on its sheet and against `_src.server_text` where the line has one.

**Run 1** (first brief): 10 flags, 7 accepted, 3 ok. 4 accepted fixes are right (OCR slips: #70 一 → ――, #100
思うせ → 思うぜ and the small ぁ the screen shows, #110 じゃてね → じゃね, #154 a stray ぐ). 3 are wrong: #16, #61 and #149
are **half-typed copies of the next line** (「いやぁ、心当た」 before 「いやぁ、心当たりはねぇな…」, 0.8 s apart, same
speaker), and Haiku trimmed their text to match the frame, which shows typing in progress. #154's motion was accepted
as "close" while the face in the recording differs.

What changed after run 1:
- `script` marks partial copies (⚠PARTIAL COPY of #n: same speaker, the next line starts with this text, < 3 s
  apart), and `fix` refuses a text fix on them. Across chapters 0-1 the rule marks about a dozen lines (1001:47,
  1002:287, 1010:78, 1014:15, 1019:16/61/149, 1025:123, 1028:24, ...). That is a build artefact (a mid-typing reading
  kept as a line), so it should be fixed in the build rule rather than by overrides, then relocked.
- The brief requires every field of a fix to match, and an expression to be clearly the same face; a partial match
  is split (accept the matching field, escalate the rest).
- Fixes are cumulative: one after an accepted fix carries that fix's fields (a background, then the face).
- `export` also writes `escalated.json` (flags, notes, sheets) for the stronger model.

**Run 2** (current brief): 14 flags; 1 ok, 5 accepted, 8 escalated. All accepted fixes are right: the OCR slips
#70, #93 (尻尾」 → 尻尾！, the server agrees), #100, #110, and **three one-line background flips** (#72, #75, #96 show
adv_bg003a for one line inside a 022a scene; the recording shows 022a throughout). Text kept by escalated lines:
#83 (水路一 → 水路――) and #154. Escalated: the three partial copies; #72, #75, #83 and #154 for the face (described
for each: eyes closed and frowning, a worried frown, a hand to the mouth, wide eyes with furrowed brows); #67, where
the recording shows a choice after the line that the data does not have.

**Run 3** (2026-11-20, after the partial copies were removed; the brief now in `analysis/scripts/review_brief.md`
covers every field the script carries, with the expression and outfit atlases and the detail sheets): 16 flags,
4 ok, 6 accepted, 6 escalated, ~6.5 minutes and 170k tokens. The accepted fixes include the first **expression
fixes**: #119 `bikkuri` (a clear match on the details) and #75 `oioi` (brows and eyes match; the open mouth is the
viewer mouthing an unvoiced inner-thought line). The other accepted fixes are the text slips of run 2 and #75's
background. New escalations: #53 (Emilia answers a Subaru line the data lacks: a missing line) and #63 (a face).
Two were false (#15, #148: the script showed the gaps of removed lines as jumps; fixed). #154's face was left after
three tries: the matching motion (`normal_hai`, checked by hand on the atlas) was labelled "?", so the reviewer
skipped it; unknown variants are now glossed by their base ("neutral, a variant: look at it") and the brief says to
look at every picture.

### Escalations resolved, and 1019 applied (2026-11-20)

The stronger model's part, on run 3's escalations (tools: `frames <video> <t0> <t1>` for any stretch of a recording,
`reopen <sec> <id>` to take a line over):

- **#53 "missing line" and #67 "missing choice" were one thing:** #52 is a route choice (分岐発生, 路上へ / 酒場へ) the
  build read as a plain line. The frames between #52 and #53 show the banner, both options and both replies; #67 is
  the replay copy where the recording reloads the choice for 酒場へ. Fixed with the new `choices` override, #67
  removed, and #66 (the end of 路上へ) linked to #115 (scene 9's start, where the routes rejoin; inferred, since no
  recording plays on after #66, and the server data holds only the 酒場へ path).
- **Faces:** #63 and #72 `kangaeru`, #83 `bikkuri02`, checked on renders. #154's face matches none of the five tried
  (wide eyes and knitted brows held to the line's end); left as it is, its text fix applied.
- **The atlas showed each act 1.6 s in, but a line's end shows the pose the act settles into** (several game seconds
  later): `normal_hai` looked right on the atlas and lost its brows on the line. The atlas now shows each act at 1 s
  and its held pose at 4 s.
- #15 and #148 were the gaps of removed lines (the script showed them as jumps; fixed).
- Run 2's #96 background fix was re-checked on a render and added.

Applied: 11 line fixes (tag `review`), 1 choice, 1 link, 1 removal. Chapters 0-1 diff: 6 texts, 5 motions, 3
backgrounds, #52's branches and command, #66's link, #67 gone; hard errors still 2; `find_dead_ends.py` leaves only
1019:151's real jump to 1010; relocked, the second apply passes the lock.

### Second test: 1012 (2026-11-20)

Haiku, current brief: 25 lines flagged, 18 accepted, 2 ok, 5 escalated; ~11 minutes, 237k tokens. Checked by hand on
recording-vs-fix crops:

- **Text (10 accepted): 9 right, 1 incomplete.** Brackets 「』 → 『』 (22, 175, 180), lost closing parentheses (34,
  36, 37, 38), a stray 」 (49), 倉欲 → 貪欲 (127), 一 → ー (183), 服 → 腸 (175). #175 dropped the closing ―― the bubble
  shows. Its escalated #179 had the text wrong too (ゆ、夢か; the bubble reads ゆ、夢、か).
- **Backgrounds (3): all right.** A night slum for #38, the carriage for #68 (a one-line flip to the highroad), the
  hall for #168.
- **Faces (6 accepted): 2 right** (#167 `zetsubou`, #174 idle), **4 wrong** (#110, #117, #129, #138: a different face,
  "closer" than the data's). Of the 9 faces then retried by the stronger model, 7 match (#94 `kyouhu`, #110 `shinken`,
  #115 idle, #117 `oioi`, #125 `tameiki`, #129 idle, #138 `egao02`); #114 (a grin and a wink) and #179 (a wide stare)
  do not, and stay as they were.
- A rendering artefact: lines rendered one after another in one page carried a motion over (#115). Each line now gets
  its own page.

Applied: 22 line fixes (11 texts, 9 faces, 3 backgrounds); hard errors still 2; relocked, the second apply passes.

**What this says about the split:** Haiku is reliable on text and backgrounds and finds the face problems, but its
face fixes need the stronger model's check (4 of 6 wrong here). With the held-pose atlas the stronger model fixes most
of them in one batch of renders. The cost per section is a Haiku run plus ~15 minutes of checking.

### The text check, and a third test: 1005 (2026-11-20)

Haiku's text errors on 1012 (a dropped ――, a dropped 、) were small marks it did not compare. A pixel difference of the
two bubbles was tried and dropped: the bubble is translucent (the background shows through as ink) and the ×5
recordings misfire (thousands of pixels on a matching text). What works is `verify_text.py`'s renderer: the fix is laid
out in the game font as the client lays it out and scored on the recording's typed frame. On the known cases every
right fix leaves 0 px of the frame's text unexplained; the dropped ―― leaves 55, the dropped 、 224 (verify_text's own
threshold, 100, is for a whole chapter; the review uses 30). `shots` prints the check for each text fix and `accept`
refuses a failing one.

1005 (Haiku; 10 flags, ~8 minutes, 176k tokens): the text check could not run (`python -I` leaves the script's folder
off the import path; Haiku reported it, fixed), so Haiku escalated its two text fixes instead of accepting them,
as intended. Afterwards both passed the check: #32 (the bubble ends in ……, the data had ……――) and #63 (a stray 、,
つまんねー). Its accepted fixes were all right: #138's background, #32 `ikaru`, #139 and #151 `nayamu`. Of its 4
escalated faces the stronger model matched #108 (`hohoemu`) and #56 (`tameiki`, the closest); #4 and #99, a grin
with a wink like 1012:114, match no subaru01 act tried and stay as they were.

Applied: 7 line fixes (2 texts, 5 faces, 1 background). Haiku's accept rate improved over 1012: 4 of 4 right.

### Fourth test: 1020 (2026-11-20)

Haiku: 9 flags, 6 accepted, 1 ok, 2 escalated (~6 minutes, 152k tokens). Its `shots` calls passed Bash's 2-minute limit
and went to the background (the text check adds seconds per text fix); it waited for them correctly, and the brief now
asks for a 10-minute foreground call.

- **All 6 accepted fixes right.** Texts (renderer check passed): a stray `$` (#4), `.？` for `――？` (#22), `にー番` for
  `一番` (#90). **Two wrong characters drawn**, a new kind for this review: Roswaal on Emilia's line (#17) and Rom on
  Felt's (#108), each now the speaker with her face and mouth. One face, #107 `zityou`.
- Escalated: #34's face (stronger model: idle is the closest; the data's big smile was clearly wrong) and #133's jump,
  which is not an error (the second option's one-line reaction, stored at the end of the file, rejoining at #64).

Applied: 7 line fixes. Over the last two sections Haiku's accepted fixes were 10 of 10 right; faces it cannot match
still need the stronger model, and the wink grin (1005:4, 1005:99, 1012:114) matches no subaru01 act.

### Fifth test: 2022, the first chapter-2 section (2026-11-23)

Haiku, current brief (from `review_lines.py brief`), on 2022 (109 lines, no overrides before; prefill, events and
effects all empty): 8 flags, 5 accepted, 1 ok, 2 escalated; ~5.5 minutes, 152k tokens. Checked by hand on the sheets:

- **All 5 accepted fixes right.** Two trailing ぐ (#13, #22; the text check passed), `一？` → `――？` with `shinken`
  (#69, both fields match), #67 `hohoemu` for Ram's `ikaru` (close on both frames), and #33: flagged as an
  expression (a big smile on Ram's 「ぐう……すやぁ」), the recording shows **no card at all** (she sleeps off-screen),
  so Haiku set `character` to nobody, a fix of a different kind than its flag.
- Escalated: #59's face (the recording: eyes shut, brows knit in pain; kessin, tameiki02, ikaru_hai tried) and #97,
  the useful one: the choice 真面目に / 軽めに sends both options to #98 「……沈黙選ばれると」, which is the reply to
  **no** pick (a timed choice). The end-of-line frame shows Subaru's reply bubble 「俺の髪の毛、毛先揃えて整えて、
  軽く梳いてくれたら許す」 under a green timer bar: the option replies are missing from the data. Haiku described the
  bubble but called it the timeout result; the stronger model has to read the frames after #97 to rebuild the branch.
- Misses: three lines whose text differs from `_src.server_text` (#39 …？ vs ……？, #106 …？ vs ～？, #100 果れられる)
  were checked on frames: the data matches the recording in each, so nothing was missed there.
- Report quality: the counts did not add up (it listed #69's two accepted fixes as two lines), and it read "for each
  line" in step 2 as every line of the section and noted that `shots` renders only the flagged ones (as designed).

Nothing applied (chapter 2 is locked; `archive/review/2022/overrides_proposed.json` holds the 5 entries). Over the last
three sections Haiku's accepted fixes are 15 of 15 right; faces it cannot match and choice structure stay with the
stronger model.

Applied afterwards (2026-11-23): the 5 fixes, and #97 rebuilt from the recording (sb_lIK07jaA2-g 420-440 plays the
choice twice: 真面目に at 424, the reload at 429, 軽めに at 433). The option replies were in the data all along (as
`msg_quote`; Haiku took the reply bubble for a missing line), but 軽めに's ended in 」 for ！, and **Rem's silent
「…………」 after each reply was lost**: #98 「……沈黙選ばれると」 answers it. A `choices` entry (the reply fixed, gains
kept), an `insert` on branch 0 and a link from branch 1. `apply_choices` now keeps the build's `shown` time.

### Effect items: 3022 (quakes, flash, sound) and 4311 (fog) (2026-11-23)

No section had all three kinds open: fog items are left only in chapter 4. Haiku, current brief:

- **3022** (99 lines; 6 quakes, 1 flash, 1 sound open): 19 flags, 7 accepted, 2 ok, 8 escalated; ~11.5 minutes, 245k
  tokens. It put a `faces` render in the background against the brief, then found port 5187 held (by its own job) and
  stopped half-way, asking to kill the process; told to wait and run in the foreground, it finished. The brief for
  4311 repeated "foreground, one at a time" in the prompt, and that run had no trouble.
  - Quakes: 4 of 6 agree with frame-stepping. #2-#4 accepted (zigzag at the tick, as in the references), #1 rejected
    (the guard's card fades in; no shift frame to frame). **#8 rejected wrongly**: Subaru's card jumps sideways
    449.43-449.57. Its tile has a blue shape over the zigzag, and Haiku read the shape, not the rows. #5 (an electric
    shock with a yellow flash) not settled.
  - Flash and sound (#6, #7, both at 356.33): `fx_electric_shock01_l`, right (sparks on the body).
  - Accepted fixes, checked on 4 of 7 sheets: #27 (the pipeline's ぃ and `egao`), #59 (a title card: no name, nobody),
    #68 (`subaru_prison01`), #32 `shinken` right. **But #32's accept note says the bracketed text matches while the
    exported fix is the face only: the bubble's opening （ and 前回は、's 、 are still missing, and nothing escalates
    them.** #68's face (a frown; the data smiles) was left, unflagged.
  - It noticed the black fog over 91-99 that the viewer does not draw, with no fog item open (a fog the detector
    missed; worth a look in the chapter's fog pass).
- **4311** (99 lines; 1 fog item): 12 flags, 6 accepted, 1 ok, 4 escalated; ~7.5 minutes, 185k tokens. The fog item
  (#85) decided `black`: right, Subaru's card on plain black, nothing of the scene through it; its background fix to
  `adv_bg001_black` matches too. Accepted casts (Schiller `rowdy02` on 33/53, Bossh `rowdy01` on 46, nobody on 84) and
  texts (22, 84's ボッシコ → ボッシュ) read right from the notes; not checked on the sheets yet. Escalated #97 (a choice
  whose option reply it calls missing: as in 2022 it may be in `msg_quote`) and #99 (a wait-branch line jumping into
  the 加勢 branch), both unchecked.
- Tool gap, fixed: `character=''` was taken literally (Bash passes the quotes when they are inside a double-quoted argument); `fix` now reads `''` as empty and an escape typed for the full-width space (backslash, u3000) as the space itself.

Verdict on the effect stage: fog and library effects are easy for Haiku; quake tiles are not when something else moves
through the band. The quake verdicts need the stronger model's frame check, or the sheet should add a frame pair at the
tick (card position before and after).

**The escalations, taken over by the stronger model** (2026-11-23; `reopen`, atlas, one batch of renders per
section):
- Faces: 7 of 10 matched on the first or second render. 3022:44 `shinken`, :72 `kandou_kuzu` (with the prison card),
  :73 and :91 `kanashimu`, :76 `kandou_kuzu`; 2022:59 `kanashimu` (butler); 4311:85 `zuboshi`, which Haiku had found
  and dropped, saying the viewer played it with eyes shut (it does not). Left: 3022:80 (the data's `syosou` is the
  closest), 3022:97 (the guard's smirk: no prisonguard01 act; the cast fix applied) and 4311:93 (Mimi's small closed
  smile).
- **4311's two structural escalations are not errors**: #97-98 are Mimi's reaction to まだ様子を見る, and #99 rejoins
  #78, which the recording plays again at 261.0. But the choice was wrong in what Haiku did not look at: **both
  options' points were zeros** (加勢する +250 勇気; まだ様子を見る +250 知識 -50 勇気) and the replies lost a bracket and
  had `?`. A `choices` entry.
- **The 3022 text escalations are a bracket problem, not Haiku's misreading**: the server text (chapters 5-9, raw)
  writes 98 of 98 inner-thought lines with full-width （…）, no line breaks; the client wraps them and indents the
  later rows under the bracket. The rebuilt chapters have ~110 ASCII `(` from OCR, some brackets lost or read as 」,
  and neither the viewer nor `verify_text` lays out the indent, so a right text fails the text check (133-161 px).
  Six texts entered from the sheets (3022:32/44/73/76/91, and :92, whose 435 px is the speaker name read into the text
  plus two kanji, under the dark fog). The bracket style wants a build rule (ASCII → full-width brackets) and the
  indent in the viewer and the renderer; until then a bracketed text fix cannot pass the check.
- 3022's quake #8 corrected to accept in `quake_verdicts.json`; #5 left open.

Applied (2026-11-23, while the chapter 4 lane ran its motions detection; never during a stage that writes overlays,
which is how a first attempt caught the commands stage half-way and dropped 1,219 commands from chapters 0-3 until
it was restored from the backup): 2022 (6 line fixes, the choice, Rem's 「…………」 inserted as #110, the link), 3022
(13 line fixes, 6 of them texts entered from the sheets; quakes on 43, 48, 50, 86 through `detect_quake.py review`),
4311 (8 line fixes, the choice). Relocked twice; each time only the sections meant to change were reported (2022 and
3022, then 3022). `diff_fields.py` shows only those fields, plus `_src.choice.shown` back on three older choice
overrides (`apply_choices` keeps it now) and 20 chapter-4 commands from the lane's own commands-stage overlays. Hard
errors still 2; no dead ends in the three sections; the second apply passes the lock.

**Loop-only expressions** (2026-11-23): the three faces left above were looked at again on eight moments of the line
(`archive/review/facecheck/`). 3022:80's `syosou` is right. The other two were faces the review could not offer:
`motions`, `faces` and the atlas left out every `_w` file, but 218 models have 472 expressions that exist only as a
loop (`act_<x>_w` with no `act_<x>`: odoroku_w 145, hohoemu_w 90, egao_w 56, ...), and each model's controller
(`ac_<id>.prefab`, layer 0) enters them from Any State like any act. 3022:97's smirk is `AC_prisonguard01_act_egao_w`,
4311:93's small smile `AC_mimi01_act_hohoemu_w`; both match on the renders. No server line names a loop-only state
(4,309 motions in chapters 5-19, every one an act with its own clip), so the name is inferred from the controller (I),
and the viewer plays it as an act. `acts()` now lists them, marked "loop-only", in `motions` and the atlas. Worth a
second look with them: the wink grin no subaru01 act matched (1005:4, 1005:99, 1012:114) and other faces left as
"closest".

The two entries are in `lines.json` but not yet applied: an apply at 16:00 also took in the bracket session's
uncommitted `apply_thought_style` with a newer `thought_brackets.json` (105 texts in 44 locked sections), so the
published files and the lock were restored from `archive/backup/review_loopfaces_20261123`, and the entries go in with
that session's next relock.

**The fog's state** (2026-11-23): 3022:91-97 was labelled black fog and carried `playfxstate,adv_ef_black_fog,0` on
every line, the light state `review_commands.py` writes chapter-wide. The recording closes it: line ends measured on
the card area 27 (#91), 15.5, 3.0, then 0 on #94-96, with the characters gone; #97 is the guard lit (60) on plain black.
That is the client's closing state (a fog already on, given trigger "1", goes to about 0.01; `findings.md`, black fog
states). Applied as overrides: trigger 1 on #93-96, and on #97 no fog command with `adv_bg001_black`. Single-line
review renders cannot show it (each line starts a new fog, which the client always starts in the light state), so it
was checked on a continuous playback in the dev viewer: #93 darkens, #94-95 go mostly dark, #97 is the guard on black.
The viewer's particle fog stays a little lighter than the recording's full black on #94-96 (a viewer gap, not data).
Other episodes the chapter 3 review describes as going black (3012:125-127, 3033:237) may need the same.

For later reviews: `effects` lists a `fogstate` item for every line carrying the fog, decided `light`, `dense` or
`black`, and `export` writes `fog_state_overrides.json` (lines.json entries: trigger 1 for dense; no fog and
`adv_bg001_black` for black; trigger 0 for light where the data has another). With 3022's verdicts on the data as it
was, the export gives exactly the five entries applied here. Check them on a continuous playback before merging.

**Changes after these three runs** (`review_lines.py`, `review_brief.md`):
- `script` prints each option's reply (`「label」 reply 『...』 -> #n`), and the brief says the reply is part of the option.
  Both 2022:97 and 4311:97 escalated a "missing reply" that the data held as `msg_quote`.
- `accept` keeps a line open while a flagged kind has no accepted fix setting its field (text: msg_text, expression:
  motion, ...; nobody drawn covers the face): fix it, `ok` it or escalate it. Run over the old workspaces it catches
  3022:32 (the text left wrong under an accept note saying it matched). `flag` on a decided line reopens it for the
  new kind, and the brief asks for every field to be compared on every sheet (3022:68's face).
- `shots` / `faces` refuse to start while port 5187 is taken, with the reason (a render of yours still running: wait
  for it, never stop it). The brief's finish says the same.
- `status` ends in a `counts:` line, which the report copies (the 2022 report's counts did not add up).
- The quake brief: judge the rows at the tick, not the shapes; when something else moves in the tile, check the card
  on `frames` at t-0.07..t+0.13 (3022's #8).
- Tried and not used: the compare report's face score as a hint for faces left unflagged. 3022:68's frown against a
  smile scores `ok` (0.71).

### Faces no act matches (2026-11-20)

The models are complete (`findings.md`, "Missing expressions"). The viewer now plays the client's face layer, so a
`motion` entry may be `AC_<id>_act_x,AC_<id>_face_y` (`review_lines.py fix` accepts it), but no story data names one,
and `face_doya` did not improve the three wink lines on the compare scores. The reviewer's atlas therefore still offers
acts only; `face_` motions are for the stronger model, with evidence. `review_shots.mjs` keeps each line's compare
correlations (`<page>_<id>_report.json`: scene, card, face, bubble), so candidates can be ranked by numbers.

### What the script shows (and the reviewer checks)

Every published field a line carries, in words:

| Field | In the script | Checked for |
| --- | --- | --- |
| `msg_text` | the text, ／ for line breaks | OCR slips, cut-off or repeated text, same text as the line before (!!) |
| `msg_character` | the speaker | a name that does not fit, a garbled name, narration with a name |
| `character`, `motion` | `[model act(expression gloss)]`, left to right; the header lists every model with its outfit (bunny, swimsuit, nightwear, ...) | someone absent drawn, the speaker missing, an outfit the story does not explain, a face that contradicts the line |
| `talk_chara` | `*` on the card whose mouth moves (2+ cards) | the mouth on the wrong card |
| `bg_picture` | `>BG name (place, time of day)` at each change (a/b/c/d = day/evening/night/dark) | place or time against the title card and dialogue, one-line flips |
| `bg_music` | `>BGM name (mood)` | the mood against the scene; menu music (!!) |
| `voice` | `voice=owner` | a clip owned by someone else than the speaker (!!), a voice on narration (!!) |
| `se`, `command` | `>SE`, `{quake; playfx; wipein; stopbgm ...}` | an effect where nothing happens |
| `branch_list` | `-> #n` for a real jump; choices with their labels | missing labels (!!), replies that do not fit, a missing line, a missing choice |
| (derived) | `!! PARTIAL COPY` | a half-typed copy of the next line (now removable: `manual-overrides.md` `remove`) |

Fixable by the reviewer: `msg_text`, `msg_character`, `character`, `motion`, `talk_chara`, `bg_picture` (each checked on
a re-render). Music, voices, sound effects, commands and structure go to the escalation list: a screenshot cannot check
them.

### Verdict

Worth using as a first pass. The text read finds what the detectors leave: OCR slips the text verification left
alone, backgrounds that flip for one line, partial copies, a missing choice. The screenshots stop false fixes: run 1's
only false accepts came from one blind spot (frames mid-typing), and the tooling now handles it. Haiku's limits are
expressions (it can tell that a face differs and describe it, but does not find the matching motion) and anything
structural; both go to the escalation list.

Throughput: about 4 minutes and 150k Haiku tokens per 170-line section, plus a stronger model reading the sheets of
the accepted and escalated lines (~10-20 a section). Run 1 flagged 10 lines and run 2 flagged 14, with different
picks, so one pass does not catch everything.

### Taking the results in

1. `review_lines.py export <sec>`: `overrides_proposed.json` holds the accepted fixes as `lines.json` entries
   (tag `review`, the reason with the sheet).
2. Look at each sheet, then merge the entries into `analysis/overrides/lines.json` and apply them as
   `manual-overrides.md` section 4 describes (backup, `--relock`, `diff_fields.py`, `check_structure.py`, a second
   apply).
3. Escalations: faces through `fix` + `shots` (a stronger model picks the motion), partial copies through the build
   rule, missing choices and links as in `manual-overrides.md` section 3.
4. Effect items (2026-11-22, the pipeline's leftovers: `prefill`, `events`, `effects`, `verdict`): `export` also writes
   `quake_verdicts.json`, `effect_verdicts.json` and `fog_verdicts.json` in the workspace. Check them on their sheets,
   then: `detect_quake.py review --chapter N --verdicts <quake_verdicts.json> --reviewer "<who>"`, `fx_review.py
   flash|whites|sounds --chapter N --verdicts <effect_verdicts.json>` (each takes the keys it has),
   `fog_episodes.py --review <fog_verdicts.json>` then `fog_episodes.py --chapter N`, and `review_commands.py --chapter
   N`, before the apply. A locked chapter needs `--relock` and the diff.

### Chapter 3 run (2026-11-23): tool changes along the way

The whole chapter goes through Haiku, one main reviewer at a time, with a second Haiku agent re-reviewing lines that the
first one left open (3021's guard lines) in parallel.

- **Escalations kept what matched.** 3012:60/98/121: the card or text matched in a fix whose face did not, the line
  was escalated with nothing accepted, and the data kept the wrong card. `decide escalate` now refuses while a rendered
  fix exists and none is accepted, unless the note starts "none matched". A fix that only keeps fields an earlier fix
  tried is allowed past the three-fix cap (3021:176 could not keep its card otherwise).
- **Minor characters' families.** `R outfits guard` found nothing, so ten guard lines were escalated as "no model". The
  family is `prisonguard`. `outfits` now names the families that contain the word, and `R outfits list` prints them all.
- **Two reviewers render at once.** `render` takes the first free port of 5187-5194 (`REVIEW_PORT` to
  `review_shots.mjs`, which steps to the next port if the one it was given is taken by the time it binds; 3031:82 got a
  "missing" fix column from that race). A per-workspace `.render.lock` still refuses a second render of the same
  section (the background-render case). The atlas job file is per process.
- Misreadings that are not tool faults: `AC_rem01_act_nayamu,AC_rem01_face_ikaru03` (an act plus a face-layer motion)
  read as "malformed"; face-sheet labels read as "cut off".
- Out of Haiku's scope, taken over: a missed choice (3021:146, played twice in the recording, so both replies and the
  points are read off it), a mid-scene sweep wipe read as fog (3011:310-311, `wipeout,wipe_side_l` /
  `wipein,wipe_side_l` on the next line), voices on a title card and on an unvoiced prisoner (3011:90, 245).
- ゴドロフ (governor01) was drawn as emilia01 on 22 lines of 3011 and 5 of 3212; the other sections have governor01.
- **Face layers.** `R facelayers <model>` shows a model's `AC_<model>_face_<name>` motions on the idle body (367 of
  8,215 motions in chapters 0-3 carry one). Face re-reviews with them matched about half of the faces the first pass
  escalated (3049: 8 of 11; 3011: 6 of 7; 3031/3033: none).
- **Motions belong to the card.** `fix` refuses a motion of another model (3011:274 had `AC_chin01_...` on
  `chin_prison01`). A fix that changes the card without a motion sets the idle pose and says so (3043:164: Otto's act
  would have stayed on Subaru's card).
- `reopen <sec> <id> expression` flags the field again for a re-review; a reopened line renders once a fix is
  proposed. Ids may be written `#12`. Renders wait for another reviewer's render of the same pictures instead of
  failing.
- Large sections: decide each line after reading its sheet (3051's reviewer lost its early sheets and stopped).
- **Choice replies end in ！, not 」.** The reply reader turns the bubble's final ！ into 」. Every case checked on a
  recording was ！ (2022, 3042, 3048, 3051, 3052, 3211). Chapter 1 has 31 such replies, chapter 2 nine, chapter 4 one.

### After the chapter 3 pause (2026-11-24)

- **Faces: the closest one, flagged.** A face reviewer tries at most two faces, then keeps the closest with
  `decide <sec> <id> approx "<what differs>" --fix <n>`. It is exported with tag `review-approx` and the note in its
  reason, so it can be picked out when the viewer's gaps are fixed. Faces are no longer escalated and get no
  re-review. The re-reviews had cost about a third of the run's Haiku tokens (about 2.1M of 6.1M) for about 29 faces.
- **Faces sheet** (`line_<id>[_fix<n>]_face.png`): the recording's face and hands at 0.5 s, 1 s, the middle and the
  end of the line, then each viewer column at 1 s and at the end, at half size. A blink is one closed-eye frame among
  open ones. 3031:78 had been misread from the full sheet: `docs/notes/face-gaps-handover.md`.
- **Parts.** A section over 200 lines is reviewed in parts of about 140, cut at scene boundaries (`R parts <sid>`;
  `<sid>/<n>` in every command scopes script, shots, status and effect items to the part). 3057 and 3059 are the
  remaining long ones.
- `R options <model>`: the option layers (`face_option<NN>_on/_off`) on the idle body, for parts such as a collar.
- Systematic slips (an outfit across a scene, a name OCR slip) are fixed chapter-wide by me as soon as one review
  finds them, before the next section starts.
- `R music <sec> <id>` (2026-11-24): the data's track for a line against `bgm_music.json`'s detected track in each
  recording of it, with votes and votes per second (solid: 30 votes and 0.8/s; the 1,173 segments run 15-786 votes,
  median about 130). A music flag the recording agrees with is decided ok; a difference is escalated with the numbers.
  3057:189's "comical music in a serious scene" agrees (71 votes, 3.0/s).

### Chapter 3 applied (2026-11-24)

`analysis/scripts/merge_ch3_review.py` takes chapter 3's results into `analysis/overrides/lines.json`, tagged
`ch3-review`, `ch3-review-approx` (closest faces), `ch3-rule-hetaro`, `ch3-rule-name` and `ch3-followup`, then
`apply_detections.py --relock`. 3022 is skipped (applied earlier). It holds:
- every section's `overrides_proposed.json` and fog-state entries. A fixed motion is moved to the card it plays on
  (the same act on that model, else dropped to idle);
- chapter-wide rules found by the reviews:
  - a ヘータロー line drawn with Tibby's or a stand-in's card takes `hetaro_prison01`. Tibby wears a monocle and Hetaro
    does not. 3054:138 is the exception: the recording draws Subaru there;
  - the speaker OCR slips 牢名羊, ゼルカ, ゼルナ and ゴドロブ;
- the lead's follow-ups from `archive/review/ch3_followups.md`:
  - voices, wipes, item023 cut-ins, backgrounds and texts;
  - choice replies read with 」 for ！;
  - six merged roars split back out as inserts;
  - 3043's option-2 Otto line;
  - two library effects the flash review named (3033:228 `adv_ef_electric_shock01_l`, 3059:150 `adv_ef_flash01`).
    `review_commands.py` only turns that review's flash02 verdicts into commands.

The result:
- 875 line entries, 109 links, 15 inserts and 19 choices;
- the relock changed chapter 3 only;
- diff_fields shows only the intended fields moved;
- check_structure still reports its 2 known hard errors;
- a second apply without relock passes.

Two reproducibility traps hit on the way:
- **The merge read the published files.** A rule computed from them finds nothing once the first apply has published
  its fixes, so a re-merge reverted 25 lines. An appended command also stacked once per re-merge. The merge now reads
  its base values from the pre-merge snapshot (`archive/backup/ch3_review_merge_20261124/annotated`, git-ignored;
  the entries it wrote are in `lines.json`). Two merges in a row give identical files.
- **`apply_detections.speaker_families` read the last run's annotated files.** It took the speaker names from the
  previous output, so an override that changed a name changed the next run's speaker readings. 8 Zelga lines in
  3051-3054 lost their cards on the second apply. It now reads the build (`archive/scenario_build`), falling back to
  the annotated files only for a section the build lacks.

Also in `fx_review.py flash`: a sighting no line holds any more (a line removed or merged since the scan) is skipped
instead of raising a KeyError. Chapter 3's four onset verdicts were then set by hand in `fx_flash_review.json`.

Left for later:
- the face gaps (`docs/notes/face-gaps-handover.md`, `face-gaps-investigation.md`);
- the ！-read-as-」 slip on 41 replies in chapters 1, 2 and 4.

Done afterwards (2026-11-24): the collar (option layer, `ch3-collar`, findings "The option layer in the story") and the
mid-section self-links (3022:39 linked to #41; the six others are route ends in END scenes).

### Script marks from a play-through of chapter 3 (2026-11-24)

Your play-through found three kinds of slip that the reviews had passed. All three were plainly in the script the
reviewer read, so the script now marks them with `!!`, and the brief says what to do with each mark (`review_brief.md`,
step 1). The marks are counted on chapters 1-3: about 1 line in 80 (chapter 3, 4,844 lines: 8 choice, 19 outfit and
34 card marks).

- **Choices:**
  - an option with Latin letters or digits (3011:278 「お前らは、SWIPE」: SWIPE is the slider's hint);
  - a long label with no reply (the reply's second half read as a label);
  - options where some have a reply and others none.

  `R choice <sec> <id>` (new) shows the choice screen per option, from the end of the line to the line the option
  leads to. The reviewer escalates with the labels and replies it reads, and the lead turns them into a choices
  override.
- **Outfit outliers:** an outfit on at most a fifth of that character's lines in the scene, while another outfit is on
  3+ (3212:32, Subaru's robe in the prison canteen).
- **Cards:** a single card that is another speaker's usual card, flagged as "left over" when it is the previous line's
  card (3211:65, the guard speaking over Chin's card).

**Test: a fresh Haiku review of 3011/3** (#260-#388, in a test workspace, on the data that already carries the first
review's fixes). It found what the first review had missed:
- 3011:278's real labels (「お前らは！」 and 「誰だっけ？」);
- the fat guard's card on 270, 288, 289 and 308 (the data drew Subaru);
- Chin's and Kan's prison outfits on 323 and 324.

It used about 160k Haiku tokens and took 7 minutes.

Two things the test exposed:
- `R frames` needs the video and times, which `R status` does not print. That gap is why `R choice` was added.
- The prisoner01/prisoner02 swaps marked only as `>OUTFIT` were not checked.

The test's results are in `archive/review_test/3011/` and are not applied.

Applied (2026-11-24):
- The test's 3011/3 results: `archive/review_test/*/overrides_proposed.json`, merged after the first review so they
  win where both touched a line. Six cards and seven motions changed.
- 3011:278's choice, read on full-size frames:
  - option 1 「お前らは！」, reply 『おおー。いつも一緒の団体行動、／仲良しトンチンカンじゃねぇか』;
  - option 2 「誰だっけ？」, reply 『えーっと、どちら様でしたっけ？』.
- The choice mark now fires on any option without a reply. Nearly every option has one: chapter 1, 246 of 263
  choices; chapter 2, 99 of 112. The few without a reply include misreadings in the locked chapters too: 1004:502
  「A」, 1007:79 「コノコノT」 and 2611:37 「…SWIPE」.

Still open in 3011/3: #272 (the dash run fails the text check in every variant tried) and #310 (a fogged card).
