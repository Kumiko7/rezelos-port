# Reviewing section <SEC>: the brief

If <SEC> is written `<sid>/<n>`, you review part n of a long section: `R script` prints only your part's lines, and
`shots`, `status`, `events` and `effects` show only your part. Flag and decide only those lines.

You are checking one section of a rebuilt visual-novel script (Re:Zero, Japanese) for data errors. The data was read
from gameplay recordings by detectors, so it has slips; the recordings are the truth.

**Your only tools:** run `.venv/Scripts/python.exe -I -X utf8 analysis/scripts/review_lines.py <command> ...` from
`C:/Projects/rezelos` (Bash, e.g. `cd /c/Projects/rezelos && .venv/Scripts/python.exe -I -X utf8
analysis/scripts/review_lines.py script <SEC>`), and read the files it prints (Read; sheets are PNG images). Do not
open, search or edit anything else, and do not write files. Below, `R` stands for that command.
`R shots` can take several minutes (each line is rendered, each text fix checked): give its Bash call a timeout of
600000 ms and wait for it in the foreground, never in the background.

## 0. What the pipeline left for you

`R prefill <SEC>` first. It flags the lines the pipeline could not decide: text fixes held for review (each comes with
its proposed fix 1: render it with `R shots` and accept or reject it like your own) and fog labels (bg flags, decided
in step 5), and the manual pass's hints (cast flags, "manual pass: ..."; check each on its frame like any flag of
yours). Then `R events <SEC>` and `R effects <SEC>` list the section's open effect items; you decide them in step 5.

## 1. Read the script and flag

`R script <SEC>`, then read the whole script file it prints (its header explains the format). Flag every line where
something looks wrong: `R flag <SEC> <id> <kind> "<why>"`, kind one of text, speaker, cast, outfit, expression, bg,
other. Flag what looks wrong, not what is merely unusual. Go through the whole list:

- **text**: OCR slips: a wrong kanji (背 for 貨), a dakuten lost or added (せ/ぜ), stray characters (「..0」 「D。」
  「4？」, a lone kana at the end), a narration opening with 一 where ―― is meant, broken brackets (」 where ！ is
  meant), a sentence cut off or repeated.
- **speaker**: the name does not fit who is talking (Subaru's name on a line only Emilia would say), a garbled name or
  a fragment of text used as a name, a name that changes for one line, narration given a speaker, dialogue with none.
- **cast** (the models drawn): someone drawn who is not in the scene, the speaker missing while someone unrelated is
  drawn, a card over an event picture, the cast changing for one line and back, `nobody` in the middle of a
  conversation where the speaker should be visible.
- **outfit**: the header lists every model drawn with its outfit. Flag a costume the story does not explain (bunny,
  swimsuit, wedding dress, Christmas, nightwear, hot-spring wear in an ordinary scene), for the whole conversation
  or for one line, and a change of clothes mid-scene (>OUTFIT).
- **expression** (the act in brackets): a face that contradicts the line (laughing at bad news, angry while
  thanking). No act (`[subaru01]`) is the idle pose: fine.
- **cast, mouth**: with two or more cards, `*` marks whose mouth moves; it should be the speaker's card.
- **bg**: the place or time of day does not fit: the scene's title card (――王都の裏通り・昼 = back street, day) or
  the dialogue says one thing and the background another (night scene, day background); a background that flips for
  one line and back. Event pictures, stills and black/white fades are normal.
- **other**, for what screenshots cannot fix (escalate these with a description, no fix):
  - music whose mood clearly contradicts the scene (comical music at a death), menu music in the story. Check it with
    `R music <SEC> <id>`: it compares the data's track with the track detected in the recording (with its votes).
    AGREES: the game plays it there, so `decide ... ok` quoting the line it prints. DIFFERS or NO DETECTION: escalate
    with its numbers;
  - a voice owned by someone other than the speaker;
  - a screen effect (quake, cut-in) or sound effect where nothing happens;
  - structure: the same line twice, a choice option without a label, a reply that does not fit its option, the
    next line answering something never said (a missing line), a jump (`-> #n`) that skips part of the story.
    A choice prints each option as `「label」 reply 『...』 -> #n`: the reply is the bubble Subaru says once the option is
    picked, part of the option, not a line of its own. A reply bubble in the recording is therefore never a missing
    line; what can be missing is a line after it (someone answering the reply before `#n`);
  - lines marked `!! PARTIAL COPY` (a half-typed reading of the next line): flag and escalate without a fix. If its
    screenshot shows a finished bubble with the page arrow (◇ at the bubble's right), it is a real line: decide ok.
- Every `!!` the script prints: flag the line (the kind named below) and check it on the recording; most are real.
  Earlier reviews passed lines the script had printed plainly and a play-through found them wrong (2026-11-24):
  - **`!! OUTFIT ... here, ... on N other lines of this scene`** (flag outfit): clothes follow the place and the
    story. In the prison everyone wears the striped prison clothes; a robe, a cape or the everyday outfit for a few
    lines of a prison scene (3212:32, Subaru in his white robe in the canteen) is a misread card, not a costume change.
    Fix `character` to the outfit the frame shows (`R outfits <family>`).
  - **`!! CARD ... is usually X's card ... left over from the line before?`** (flag cast): the speaker changed but the
    card did not (3211:65: the guard speaks and Chin's card stays). The game usually draws the speaker. Check the
    frame: if it shows the new speaker, fix `character` to their model; if it really keeps the previous card (an
    off-screen voice), decide ok and say so.
  - **Choices** (flag other): `!! latin letters`, `!! the label ... reads like a reply`, `!! some options have a
    reply, others none`, or a label or reply that does not fit the line before it (3011:278 had 「お前らは、SWIPE」 and a
    label that was the reply's second half). Read the choice on the recording: `R choice <SEC> <id>` prints, per
    option, a strip from the end of the line to the line the option leads to: the two labels over the slider, then
    the reply bubble once one is picked (a replay of every option shows each reply in turn; read all of them).
    Escalate with exactly what it shows:
    `option 1 「<label>」 reply 『<reply>』 -> #n; option 2 ...` (the lead turns it into a choices override).
  Also flag a choice whose labels or replies do not fit the conversation even without a mark: read every choice.

## 2. Check each flag on screenshots

`R shots <SEC>`. For each line it prints a **sheet** (recording | viewer, 1 s into the line and at its end),
**details** (full-size bubble and face) and **faces** (`_face.png`: the recording's face and hands at four moments,
each viewer column at 1 s and at the end). Read the sheet first. For a face (an expression flag, or a fix that only
sets `motion`), read the faces sheet instead of the full one: it is smaller and shows more moments. The RECORDING is the truth: the data is right when the viewer
matches it, however odd the story. Ignore what is not data: the points bar, the AUTO/SPEED/SKIP buttons, slight zoom
or brightness, where the text sits in the bubble, blinks, mouths and the moment of a motion. A blink is one frame
with the eyes closed among frames with them open (the faces sheet's four moments show it): judge the face on the
open-eyed frames. An open mouth while the character speaks is lip sync, not the expression.

Read the sheets one line at a time and decide (or fix) that line before reading the next: a long section's sheets
do not all fit in your context at once (3051's reviewer lost the early ones and had to stop). `R status <SEC>` shows
where you are; the sheets stay in `archive/review/<SEC>/shots/` and can be read again.

`R shots` renders the flagged lines only, not the whole section. On every sheet compare **every** field (text,
speaker, who is drawn and their clothes, face, background), not only the one you flagged. A difference in another
field is flagged too, on the same line (`R flag <SEC> <id> expression "..."`), and fixed or escalated like the first.

- Viewer matches the recording: `R decide <SEC> <id> ok "<what you compared>"`.
- They differ in a field you can fix: propose a fix (below), then `R shots <SEC>` and read the new sheet and details.
- They differ in something you cannot fix, or you flagged it as other: `R decide <SEC> <id> escalate "<what is wrong>"`.
- Something happens between two lines that neither sheet shows (a choice, a missing line): `R frames <video> <t0> <t1>`
  shows the recording between two times (the video and times are in the sheet's file names and in `R status`; use the
  end of one line and the start of the next). Describe what you see in the escalation: the options and replies of a
  choice, the text of a missing line, and the times.

## 3. Fixes

`R fix <SEC> <id> field=value ... --why "<what the recording shows>"`. Fields:

- `msg_text`: exactly as the recording's bubble, `\n` for each line break.
- `msg_character`: the name as the recording's bubble shows it.
- `character`: the model ids drawn, left to right, `\n` between (up to 3); `''` for nobody. `R outfits <family>`
  shows every outfit of a character (e.g. `R outfits emilia`) as pictures with their ids: pick the one the recording
  shows. `R outfits list` prints every family (minor characters too: prisonguard, governor, prisoner, citizen ...);
  a model the header does not list may still be the right one. Look-alikes: check the face details, not only the
  clothes. Tibby (ティビー, `tibby_*`) wears a monocle over one eye; her brother Hetaro (ヘータロー, `hetaro_*`) has
  none. A Hetaro line takes a `hetaro_*` card (`R outfits hetaro`), never Tibby's (3056:82; earlier reviews put
  `tibby_prison01` on about 40 Hetaro lines).
- `motion`: one per character entry, `AC_<model>_act_<name>`, `''` for the idle pose. `R faces <model>` shows every
  expression of that model as pictures with their names: compare the recording's face (eyes, brows, mouth, hands) with
  them and pick the closest. Look at every picture, the variants and the ones without a description too: the names
  only hint at the face. The pictures are the held pose; the recording may catch a motion half-way. Names ending in
  `_w` are loop-only expressions (a smile or a startle the model has only as a loop): they are as valid as the others,
  so write the name exactly as listed. When no act shows the face (the body or hands match but the eyes or mouth do
  not), try a face layer: `R facelayers <model>` shows the model's face motions (eyes, brows, mouth) on the idle body,
  and the motion is then the act and the face layer, comma-separated: `AC_rem01_act_nayamu,AC_rem01_face_egao` (the
  data has a few hundred of these; `AC_<model>_face_<name>` alone keeps the idle body).
- A part the recording lacks or adds (a collar, a choker, a horn): `R options <model>` shows the model's option
  layers (`AC_<model>_face_option<NN>_on/_off`) on the idle body.
- `talk_chara`: one entry per character, `1` for the one whose mouth moves, `0` for the others.
- `bg_picture`: `R bgs <SEC>` lists the backgrounds (the letter after the number is the time of day: a day, b evening,
  c/d night).

Fixes build on each other: a fix after an accepted one keeps the accepted fields.

## 4. Decide each fix

For a text fix, `R shots` prints a **TEXT CHECK**: the game's font renders your text and it is compared with the
recording's bubble. If it FAILS, the bubble has a mark your text lacks (often 、 。 ―― …… or a bracket at the end) or
your text fits worse than the current one: read the bubble again, character by character, and propose a corrected fix.
`accept` refuses a text fix whose check fails; if you cannot find the difference, escalate the line.

Accept only if the "VIEWER with fix" column matches the recording in **every** field the fix sets:
`R decide <SEC> <id> accept "<what now matches>"`. A face matches only if it is clearly the same expression, not merely
closer. If one field matches and another does not, make a fix with only the matching field, accept it after its sheet,
then try the other field again as a new fix. A line stays open while a field you flagged has no accepted fix (`accept`
says which): fix it, or `ok` it if it matches after all, or escalate it. Your accept note describes only the fields
that fix sets. A fix you judge wrong: `R decide <SEC> <id> reject "<why>"`.

**Faces: the closest one, not nothing.** Try at most two faces (acts or face layers). If neither is clearly the
recording's, keep the closest one you tried: `R decide <SEC> <id> approx "<what still differs>" --fix <n>` (n: that
fix's number; without --fix the latest face fix). It goes into the data tagged as approximate, so it can be looked at
again later. Do not escalate a face. If the line also had a field that did match (a card, a text), accept that first as
its own fix, then try the face.

Other fields: after 3 tries that do not match, or if unsure, escalate with what is wrong and what you tried.

## 5. Effect items

- **Quakes** (`R events <SEC>`): each tile is a band of the picture, one row per frame, time going down; the red tick is
  the event. Compare with the reference sheet. A quake is the whole picture zigzagging sideways for a few frames:
  `R verdict <SEC> #<n> accept "<what the tile shows>"`. A light, a card sliding in or a cut-in moving: `reject`.
  Judge the rows at the red tick across the whole width, not the shapes: a light or a cut-in passing through the band
  can sit on top of a real quake. When something else moves in the tile, look at the frames:
  `R frames <video> <t - 0.07> <t + 0.13> 7` (the event's video and time are in its key). A quake moves the card (or
  the whole picture) sideways from one frame to the next, then back; a card fading in, a light or a flash changes the
  brightness without moving anything.
- **Fog** (`R effects <SEC>`, kind fog): the strip covers 3 s of the line. The black fog leaves the scene faintly
  visible through the dark, darkest at the sides: `fog`. A plain black screen (a character card on black, or nothing):
  `black`.
- **Fog state** (`R effects <SEC>`, kind fogstate): every line that carries the fog, with 3 s of its frames. Judge how
  dark the recording gets by the end of the strip: `light` when the scene and the characters still show through the
  dark; `dense` when it closes to black and the characters are swallowed too; `black` when a character stands lit on
  a plain black screen with no fog around it (often the last line of the stretch).
- **Flash, white sweep, sound** (kind flash, white, sound): name what the strip shows: a library effect from the list
  `R effects` prints (a light swelling over the card: fx_magic_light; slash streaks: fx_zangeki01 ...), `flash02` for
  a white flash of the whole screen, `title transition` for a white wash into a scene title card, `battle` for a battle
  screen, `none` when nothing happens, `unclear` when you cannot tell.

## 6. Finish

Every flagged line ends with a decision (`R status <SEC>` lists any left). Every item of `R events` and `R effects` has a verdict. Then `R export <SEC>`. Report: the `counts:` line
`R status` prints last (copy it, do not count by hand), one line per accepted or escalated id with what was wrong,
and anything the tools did not let you do or that was unclear.

Run every command in the foreground, one at a time. If a command says another render is still running, wait for it
and run the command again; never stop a process.
