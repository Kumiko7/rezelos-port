# Cards against every model (2026-11-18)

## Why

A sheet of 24 random low-confidence motion lines (`docs/notes/d6-motions.md`) showed 4 with the wrong character or outfit. Two of them were confident card readings: a thug read as wilhelm_weapon02 at 0.80 (1002:26), another as subaru_tshirt01 at 0.79 (1003:27). Three causes in card detection (`viewer/src/detect.js`):

- **Candidates came from the server data.** A line was scored against the section's families, the line's server cast, the mapped speaker and the previous card, plus generic NPCs when the speaker had no name. Every other model was tried only when the best scored under 0.6. So a cast member in the same scene beat a character the casts never named. The thug models (ton01 / chin01 / kan01, rowdy01/02) were extracted all along.
- **Straightbet in the wrong framing.** Every line was rendered in the くりあ framing (`KR_FRAME`). Straightbet's client zooms the background by 1/0.9 (bg_check: its empty screens match at 0.61 in the くりあ framing and 0.92 in its own).
- **Old renders.** Straight at compare size (aliased) and with the extractor's straight-line motion curves.

## Every story model

The viewer had 93 of the game's 304 story models (775 counting the home-screen `base_*` ones). The rest are now extracted (`extract_live2d.py --ids`), with the clips' eased curves (`rebuild_motions.py`: 10,522 clips written; 11 fail the check and keep the extractor's version, as anastasia01 act_nayamu did before) and the motion graph (`extract_motion_graph.py`, 304 models).
- `ajin01` hung the extractor on a first try. A model takes about 1 s, so the extractor now gives up on one after 120 s and goes on.
- New families have no fitted placement and use the stage default.

## The shortlist, measured and not adopted

The plan was a cheap pre-search: per background and framing, every model's signature (colour histograms, in three bands down the card region, of the pixels that differ from the background rendered alone), and the recording's signature against the same background render. The 8 closest models would join the candidates (`&short=8`).

Every 4th line of 1002, 1003, 1007 and 1029 (314 lines), all with per-source framing and half-size renders (`&ss=1&ssres=0.5&smooth=high`, `&motion=0`), `analysis/scripts/card_shortlist_eval.py`:

| Run | Time (1 page) | Same card as brute force |
| --- | --- | --- |
| brute force, every model (`&brute=1`) | 15.2 min (signatures included) | — |
| old candidates + shortlist of 8 | 7.4 min | 298/314 |
| old candidates (`&short=0`) | 5.7 min | 297/314 |

The brute-force winner ranks in the signature top 1 / 3 / 8 / 20 on 121 / 181 / 217 / 234 of 279 character lines; on confident lines, top 8 on 112/123. So the signature misses the winner too often to replace the search. Brute force costs about 2.7× the old candidate list, which is affordable for chapter 1. Production uses `&brute=1`, and the shortlist stays in the code, off by default (`&short=K`; `&sigrank=1` records ranks).

## Render cache: brute force at the shortlist's cost

A first full brute-force run rendered every model on every line: about 2 million renders, 42% done after 2 h 38 min (projected 6 h). I stopped it. With the default pose (`&motion=0`, fixed placement), a model's render depends on the background (and its lighting), the framing and the model, not the line. So `detect.js` now renders each model once per background and framing and reuses its card-region vector on every line there (the weak-line act poses too). That is the same per-background pre-render the shortlist needed for its signatures, except it keeps the whole vector, so the search stays exhaustive. It is kept for the last 4 backgrounds per page (a background's 305 vectors are about 96 MB). The empty background is still rendered on every line: cached, one unsettled render on a run's first line shifted nobody's score on that background. `&vcache=0` turns the cache off.

On the same 314 test lines: 178 s against 908 s uncached (18k renders against 106k). Against the uncached run:
- 281 scores are identical and 20 differ by 0.003 at most;
- every card that changed is a guard change (the uncached test ran before the invisible-model guard) or a near-tie (0.001).

## Placement from the client, for every model

A contact sheet of 20 doubtful changes from the first full run (`archive/detect/card_sheet.png`) showed confident wrong picks from outside the cast (0.68–0.75): Subaru as wilhelm_youngmantle01, the butler as citizen_oldman01, a knight as roswaal_nude01. The right models of new families (`green01`, `knight01`, …) lost because only 25 families had a placement, fitted on the recordings, and every other model was drawn at the stage default.

The client has a placement per model.
- `Stella.Common.Live2D.Util` loads `AC_base_{0}.prefab` and puts the model under its `CH_top` node (`ChildNodeName`). The model prefab's own transforms are all identity.
- `CH_top`'s local scale and position, with the model's canvas (moc3 `CanvasInfo`: pixels per unit, origin, size), give the canvas in card units:
  - height = scale · canvasH / ppu;
  - top = y + scale · originY / ppu;
  - centre = x + scale · (canvasW / 2 − originX) / ppu.
- Examples: subaru01 has scale 5 at (0.06, −3.5), kan01 4, pack01 2.5, kadomon01 6.2.
- `viewer/tools/extract_placement.py` reads all 304 (every model has one) and writes `viewer/public/live2d/placement_client.json`.
- Three constants map card units to stage pixels: K, X0, Y0, the card camera's scale and centre.
  - They are the medians over the 25 fitted families: K 266.67 px/unit (1440 / 5.4), X0 540 (the panel centre), Y0 723.
  - K agrees with the slot spacing fitted on the real client (`ppu` 270).
  - With them, the client reproduces most fitted families within about 2% in height and 10–20 px in top: kan 1,820 against 1,850 fitted, ton 3,004 against 3,000, emilia 2,750 exactly.
  - The fits that disagree are poor ones: citizen_man (fit score 0.40), rowdy (fitted 2,150 at top 600, client 2,965 at 249), and chin (2,550 fitted, client 2,900).
- `Stage.place` uses the client placement first, per model (outfits get their own), and the fitted family placement only as a fallback; `?placesrc=fit` restores the old.

On the 314 test lines, against fitted placement:
- confident readings: 174 against 140;
- same-character scores: mostly up (ricardo +0.077, chin +0.029, wilhelm +0.029, felt +0.022), rom −0.029, reinhard −0.018.

On the 20 doubtful lines:
- the green-haired girl in 1010 is `green01` (0.971 and 0.915; was ram_nemaki01);
- the woman next to her is `greenmama01` (0.963);
- the knight in 1010:159 is `soldier01` (0.902; was roswaal_nude01);
- the bearded man in 1013:128 is `rowdy01` (0.858; was pirateboss01);
- chin01 0.903 → 0.951;
- the hooded Felt of 1007 (no such model) is a near-tie between citizen_hood01 and reproducer01 (unconfident).

Still wrong:
- 1007:83, Reinhard read as julius01 (0.71; the same uniform, different hair; Julius is in the scene's families);
- 1025:69/85, Subaru in a dark room read as citizen_oldman01 (0.69, margin 0.02, unconfident);
- 1002:26, the bald thug still wilhelm_weapon02.

Models the old placement left off-frame now draw: urugarumuboss01 and petelgeuse_undead02 cover 12–75% of the card region.

Two more changes:
- The `ui_subaru_*` models (interface, not story cards) are left out of the candidates.
- **The bar for picks from outside the cast rises to 0.8** (`OPEN_SET_MIN`, was 0.65). On the 20 lines the wrong outside picks scored 0.68–0.79 (typhon01 0.794 on a narration screen) and the right ones 0.86–0.97. On the 314 test lines, 7 outside picks pass 0.65, mostly Subaru and Felt on lines whose server cast omits them; the 0.774 one is lost at 0.8. A judgement on few lines.

The story data cannot narrow the candidates: across the server's 801 scenario files `character` names 67 models, and right finds such as green01 and greenmama01 are not among them.

The settled-background render (a discarded render after each background change) did not move 1004:29. Nobody still scores 0.58 there, so the cause is not an unsettled render. Probably the narration window, which reaches into the top of the card region on that frame (not checked). The render stays: it costs one render per background change.

## What brute force changes, and two guards

On the known lines (`&ids=`):
- 1003:27 becomes chin01 (0.903; was subaru_tshirt01 0.792).
- 1002:26 stays wilhelm_weapon02 (0.831): the bald thug's model does not win; open.
- 1007:14 (a hooded Felt; no such model) becomes a 0.001 near-tie between unrelated models, which the margin leaves unconfident.
- 1029:192: Emilia's outfits tie (emilia_pink01 0.810, emilia01 0.807); the scene vote decides outfits.
- With the new framing and renders, the same cards score higher: 1007:13 0.844 → 0.973, 1003:28 0.81 → 0.923.

Guards:
- **Models that draw nothing in the card region** (off-frame monsters: majyu_monkey01, petelgeuse_undead02) tied with nobody on empty screens. A model whose render correlates above 0.99 with the empty background is not a candidate.
- **Coverage.** The first full run showed the correlation guard is not enough. `urugarumuboss01` tied with `majyu_monkey01` (margin 0) and edged out nobody on 129 lines, and `petelgeuse_undead02` still won 21. So each model's render now also gets a coverage figure: the share of card-region pixels it changes from the empty background (colour distance > 40). A model below `COVER_MIN` (0.05, `&covermin=`) on that background is not a candidate.
  - On the 314 test lines, the off-frame models' highest coverage is: `urugarumuboss01` 0.019, `majyu_monkey01` 0.020, `urugarumu01` 0.044.
  - `petelgeuse_undead02` and `pack_true01` drop to 0.012 and 0.017 on some backgrounds.
  - The smallest real characters stay at 0.09 or more on every background (`ghost01`, `ghost02`, `citizen_girl01`), and `whitewhale02` at 0.061 or more.
  - The timing file lists each model's coverage range (`cover`).
- **A winner from outside the line's cast families** counts as an open-set pick (`open_set`), so the apply step asks it for `OPEN_SET_MIN` (0.65), as before.

## Motions on the new cards

D6 motions were re-run on the new cards with client placement (`motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high`, 4 pages, 93 min). `motion_traj.py check` passes: 5,201 lines, 2,687 acts, 1,988 idle; act_nayamu is the top act at 479.

Against the previous run, keyed by section and scenario id:
- 4,973 lines are in both; 675 have a different card.
- On the 4,298 with the same card, 1,156 picks changed. They are near-ties:

| Smaller lead of the two runs | Lines | Changed |
| --- | --- | --- |
| under 0.005 | 1,830 | 46% |
| 0.005–0.01 | 809 | 25% |
| 0.01–0.02 | 746 | 10% |
| 0.02–0.05 | 705 | 5% |
| 0.05 or more | 208 | 1 line |

So the confident picks hold. The ones that changed are the near-ties the variant groups exist for. The variant groups were re-run on the new models.

**On real-client truth** (`motion_variants.py eval mtraj_ss05 mtraj_ss05_pc`; the D6 evaluation set re-run with client placement, `archive/detect/mtraj_ss05_pc_eval.txt`; groups, right/confident):

| Lead | ×1 fitted | ×1 client | ×5 fitted | ×5 client |
| --- | --- | --- | --- | --- |
| 0 (every pick) | 92/99 | 93/99 | 42/47 | 45/47 |
| 0.006 (applied) | 82/83 | 89/93 | 32/32 | 37/38 |
| 0.01 | 74/75 | 85/88 | 28/28 | 32/32 |

So client placement picks better overall and is confident on more truth lines, at a slightly lower precision at ×1 (96% at 0.006, was 99%). The lead stays 0.006.

**Applied** (backup `archive/backup/cards_client_before/`, cards were applied from it first):
- D6: every one of 5,201 lines takes a decision. 2,979 are confident (was 3,245 of 5,148); 2,058 are below the lead and 164 have confident sightings disagreeing. The sighting leads are distributed as before (≥ 0.006: 3,948 of 6,724 against 4,024 of 6,643), so the drop comes from lines whose card changed and from the near-tie churn above. On truth, the new placement is confident more often, not less.
- Shown cards: card 5,200, speaker 837, carry 30, narration 38, picture 13, still 14.
- With the D7 gap rules (`docs/notes/d7-audio-gaps.md`): 27 gap clips, 12 cues kept as `older_client`, music 7 vetoed / 3 moved / 3 stops added.
- `check_structure.py`: 2 hard errors, as before.
- `diff_fields.py` against the backup: character 479, motion 1,875, voice 27, bg_music 8, command 5 (four stops added, the 1014/66 stop moved to 67), and their `_src` keys. Nothing else moved.
- Two apply runs are identical.
