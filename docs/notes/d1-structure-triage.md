# D1 structure triage (read-only half)

Run on `archive/scenario` (ch000_s1 + ch001_s*, 35 sections, 6,474 lines) with the annotated copies in `archive/rebuild/annotated`.
Checker: `analysis/scripts/check_structure.py` (`--sections`, `--json`, `-v` lists every offender). Nothing else was changed.
Scratch material (frames, experiments): `C:\Users\edwin\AppData\Local\Temp\claude\f65cd2a248c9944a\3da6aa0e-849f-4170-95ca-2a7cc4320fe3\scratchpad\` (`d1\*.jpg` are 2x2 contact sheets of the choice while it is open, `exp\` the patched build).

## How the files encode structure (found by looking at data + master data)

- A line continues through `branch_list[*].transition_list[0].next_scenario_id`. Ids are 1..n in depth-first order, so a line is only reachable from earlier ids except through a back edge.
- A **section end** is a transition with `next_scenario_label == 'FINISH'` that points at its own line. A section can have several (route ends and loose tails: 1002 has 7). No transition carries `next_section_id` (0 everywhere, 6,789 transitions). The next section is picked on the chart map (`AdventureSection.next_section_id`), not by the script, so check 7 can only test: a FINISH exists when the master continues, a FINISH lies in a scene the master flags `is_end`, no transition names a foreign section. All hold.
- Dialogue choices and route choices (分岐発生) are the same shape. Only 5 lines carry `_src.choice.route`.
- Master scenes: 1001 has scene numbers 1, 16, 20 (not 1..3); `_src.scene` uses the master's numbers.

## Totals (35 sections)

Hard errors: 19 (1 unreachable, 1 cycle, 17 reload replays), plus the 2 known missing scenes. Exit code 1.

| Check | Findings | Lines | Note |
| --- | --- | --- | --- |
| 1 duplicate ids / dangling transitions | 0 / 0 | | |
| 2 unreachable / cycles | 1 / 1 | | 1029 line 270 (orphan tail of a straightbet replay, its successor 29 is fine); 1001 line 99 (both options point at 99 itself, a replay copy of line 16) |
| 3a reload-replay duplicates | 17 | 17 | list below (13 near, 4 far) |
| 3b same text in different routes (neither reaches the other) | 62 | 49 | not errors in themselves, includes real loops and more replay tails |
| 3c same text again on one path | 106 | 88 | includes choice/plain pairs (a reload copy that lost its choice: 1002 12/317, 21/259, 199/303, 533/535) and short interjections; not triaged |
| 4 empty label | 92 options | 44 | audit said 44 |
| 4 option without reply | 132 options | 70 | audit said 70 |
| 4 garbage label | 19 options | 12 | audit "12+" |
| 4 identical labels / `_src` disagrees with published | 0 / 0 | | disagreement is impossible: labels are copied into `_src` |
| 4 no reply and one target | 1 | 1 | 1007 line 78 (noise "choice") |
| 4 half-width `!?` in a reply | 278 | 189 | width not verified, see below |
| 5 unbalanced brackets | 215 | 200 | 「」『』()（） together; the audit counted 136 for 「」 alone |
| 5 stray leading/trailing bracket | 1 | 1 | 1011 line 74 |
| 5 `一` for `ー` | 16 | 15 | rule skips `だ/り/を/が/は/に/も/の` + `一つ` (ただ一つ, 借り一つ); audit said 26 |
| 5 Latin letters | 7 | 7 | NPC, OK (real), and OCR noise (I, D, y, m) |
| 5 UI word | 1 | 1 | 1001 line 19 (the tutorial gacha popup) |
| 5 name tab read as text | 2 | 2 | 1002 line 212 (巨大な体躯の老が), 1018 line 54 (クルシュ様) |
| 6 missing scenes | 2 (both known) | | 1001 scene 20, 1026 scene 24 |
| 6 lines with no sighting | 16 | 16 | all `server_invisible` (dash-only bubbles, empty line): 8 in the prologue, 8 elsewhere |
| 7 section links | 0 | | |

The 311 choice lines split as: 249 read as dialogue choices (`_src.choice`), 5 read as route choices, 57 never read (`_src.choices` only).

## Reload-replay duplicates (3a): why they were not merged

Instances (section: first line / replay copy), all choices with identical label sets:
1001: 16/99 (far); 1002: 205/550 (far), 311/553 (far); 1004: 214/217; 1006: 191/194; 1007: 10/13; 1010: 144/214; 1012: 130/133; 1014: 52/83; 1026: 10/14; 1027: 39/42; 1029: 11/272, 39/265, 145/148; 1041: 58/61; 1045: 135/137; 1049: 3/6.

Mechanism, read from `build_sections.py` `merge()` and checked on 1014 (`02_l329` + `sb_UuABn8`): after reply A and the common line (53, 54 "ふざけやがって") the straightbet player reloads the choice, so the recording shows line 52 again (t=311.3), then reply B's own follow-up (84 "まだ続けるの？"), then 54 again. The second showing of 52 must be found as a reload: `back = next(n in passed[-80:] if same(n, it) and sure(n))`. It is not found because:

1. **13 of 17: the line is short.** `sure(n)` is `distinctive(it)` (key length at least 12) or "the line the recording shows next is also a successor of the candidate". The choice lines are 4–11 characters (やって……くれやがったな is 10, よけろ！ 4). The escape clause fails by construction: what follows a reloaded choice is the *other* option's follow-up, which is not yet a successor of the old node. So the line is added as a new node.
2. **4 of 17 (1002 205/550, 311/553, 1010 144/214, 1045 135/137): `same()` rejects different scene labels.** The reloaded choice line is labelled with the scene of the route card that follows (or None), the first showing with its own scene. The long lines would pass `distinctive`.
3. The replay's tail is then never re-joined to the original line (the `back` branch of `merge()` sets `cur, pending = n, []` without a link from the tail), so it ends as a FINISH leaf (1014 line 84, 1029 line 270).

`minor_choices.py` is downstream of this and cannot merge anything: it only reads labels per line and distributes options to the lines that followed in each sighting (`_src.copies`). A duplicate choice line is a different node with its own two options, so it is read twice and kept.

### Smallest fix (not applied)

Treat a line that shows option buttons again, equal to a passed line that showed them, as a reload of that choice, whatever its length and scene label:

```diff
--- a/analysis/scripts/build_sections.py
+++ b/analysis/scripts/build_sections.py
@@ def same(a, b):
-def same(a, b):
-    if None not in (a.get('scene'), b.get('scene')) and a.get('scene') != b.get('scene'):
+def same(a, b, any_scene=False):
+    if not any_scene and None not in (a.get('scene'), b.get('scene')) and a.get('scene') != b.get('scene'):
         return False
@@ before def distinctive(it):
+def shows_choice(extras):
+    return len([e for e in extras if e not in CHOICE_NOISE and re.fullmatch(r'[^、。！？!?…―\s]{2,14}', e)]) >= 2
+
+
+def reload_of_choice(node, it):
+    """a line that shows option buttons again, equal to a passed line that showed them: the choice reloaded"""
+    return shows_choice(it.get('extras', [])) and any(shows_choice(c) for c in node.get('extras_copies', []))
+
+
@@ in merge(), the reload search
-                back = next((n for n in reversed(passed[-RELOAD_BACK:]) if same(g.nodes[n], it) and sure(n)), None)
+                back = next((n for n in reversed(passed[-RELOAD_BACK:]) if same(g.nodes[n], it, any_scene=True)
+                             and (sure(n) or reload_of_choice(g.nodes[n], it))), None)
```

With `back` set, `cur` becomes the original choice node and reply B's follow-up becomes its second child, which is what `minor_choices` expects (`_src.choice.next` per option).

**Tested in a scratch copy only** (`exp\bs_patch.py`, 14 sections rebuilt into `exp\out_patch`, nothing in `archive/` touched; the unpatched copy reproduces the published line counts, e.g. 1029 = 275). Result: 14 of the 17 replay copies disappear (all 13 short ones and 1010 144/214 and 1045 135/137 are among them; remaining: 1001 99, 1002 550, 1002 553, the "far" ones, whose first showing is more than 80 passed lines back or in another play). Line counts 3,192 to 3,169; six more lines vanish in 1002/1004/1010/1029 that look like further reload copies (「白鯨に」 twice, ざっけんな！…, 今日はこのあと約束があってな). Not verified: that none of those 6 is a real repeat, and what the downstream scripts do with the changed graph (`minor_choices.py`, `apply_*` were not rerun). The far ones need `RELOAD_BACK` raised or the search widened to the section's earlier plays.

## Empty labels and options without a reply: what the game shows

Method: for each case, 4 frames from the recording between the line's `_src.t` + 0.5 and its unit end + 3 s, cropped to the game panel (x 552..1366, y 40..720). 13 empty-label lines and 8 no-reply lines were looked at (all frames viewed). The 44 empty-label lines were also classified by OCR evidence (`ocr_units` extras of each sighting: two option-label strings, or 分岐発生).

### Empty labels (44 lines)

| Class | Lines | Verdict |
| --- | --- | --- |
| Spurious fork: no option buttons in any sighting (OCR) | 40 (39 two-successor, 1 three-successor: 1002 line 1) | **Not a choice.** Viewed 10 of them: nothing but a line (and the next line or a fade) |
| Real dialogue choice skipped by minor_choices (three successors) | 3: 1001/7, 1004/62, 1010/117 | **Real, defect** |
| Real route choice whose labels are in the OCR extras but not in the build | 1: 1003/32 | **Real, defect** |

Viewed (the game shows):

| Line | Recording @ t | What the game shows |
| --- | --- | --- |
| 1001/7 | 01 @538 | Subaru, buttons 子供を動かす / 竜車を止める, reply bubble 止まれ――っ！ after the slide. Real choice; `minor_choices.py` line 142 `len(succ) > 2: continue` skipped it (3 successors: 8, 100, 102) |
| 1004/62 | sb_HqK @309 | トン's line with buttons 力づけられる / 乗っかる; the next line (赤髪の青年, dash text) has 乗っかる / 安心する. Real, 3 successors |
| 1010/117 | 04 @616 | サテラ line, buttons 理解する / 自虐する; the reply 「確かに、これで『迷子の女の子を見捨ててきたけど、…』って言わずに済むもんな！」 shows while 理解する is up. Real, 3 successors |
| 1003/32 | sb_f6P @170.7 | 分岐発生 banner, buttons 苦悶する / 助けを願う (read by eye), reply bubble 「だれ……か……たすけ……」. Real route choice; the unit's extras hold both labels but `read_route` takes its labels from the build's branch fields, which were empty, and gives up |
| 1002/119 | 07 @812.5 and sb_67a @999.3 | No buttons at all. Line, then 巨大な体躯の老人「ふむ……」, then ラム「待ちなさい、バルス」. The original recording's OCR missed the short 「ふむ……」, so the two plays fork there. **Spurious** |
| 1006/193 | sb_62y @608 | Felt's line, no buttons. The real choice (肯定する / 否定する, reply 「ああ、その通りだ」) is the next line, which is 191/194 in the replay list. **Spurious** |
| 1009/32, 1014/54, 1021/51, 1025/136, 1028/101, 1029/77, 1045/1, 1049/5 | various | No buttons. 1014/54 runs into a battle WAVE card, 1025/136, 1028/101, 1029/77 into fades to black, 1045/1 is a narration box, 1049/5 is the line before the real choice (大丈夫かい？ = 1049 line 3/6). **Spurious** |

Where the defect arises: the forks are made in `build_sections.merge()` (a play that skips or sees a short line the other did not, or battle/fade transitions), then `to_scenario()` writes every fork as a choice with empty labels. `minor_choices.main()` finds no labels (`labels_of` None) and leaves them. The three-successor real choices die at `minor_choices.py:142`; the route one at `read_route` (`if not all(labels): return False`, line 95).

### Options without a reply (70 lines; 57 are the never-read lines above, 12 dialogue, 1 route)

Viewed (the game shows):

| Line | What the game shows | Verdict |
| --- | --- | --- |
| 1002/150 | Julius, buttons 会ったはず / 名乗った… (right label faded); while the left label is up the reply 「名乗ってなかったっけ？ 他の衛兵から聞いたんだっけ？ どっちでもいいや、それどころじゃねぇ！」 shows | Option 2's reply was on screen, **missed** |
| 1029/265 | 驚く / 従う; both replies appear in the same sighting: 「えっ……！？」 and 「お、おうっ！」 | **Missed** (published has only the first) |
| 1011/56 | 損失を整理 / 強硬に抗議 (published 抗蔚); 「いや、ケータイが手に入ったし、お前だって大損ってわけじゃねぇだろ？」 shows with 強硬に抗議 up | **Missed**: the published reply 「俺ばっか悪者にすんなよ」」 is the other option's. A misread label cannot match the raw OCR text (`read_choice` uses `l['text'] == lab`) |
| 1021/41 | 欲張りだ / 不誠実だ; 「お前、まだ俺から搾り取る気なのか？ これ以上は逆さに振っても何も出ねぇよ」 shows with 不誠実だ up | **Missed** |
| 1003/69 | 偉い人に感謝 / フェリスに驚嘆 (published 感期 / エリス); the reply 「そ、っか……あとで、屋敷の偉い人にも礼を言わなきゃな。…」 shows with フェリスに驚嘆 up, so it belongs to 偉い人に感謝 | Published puts it under the second option: probable **swap**, caused by the misread label (to verify) |
| 1041/11 | 問い返す / 納得する; 「ラインハルトって、衛兵なの？ 全然そうは見えないけど」 for 問い返す; no bubble for 納得する in the 4 frames (blur, next line) | **Undetermined**: the other reply may be in another sighting (not looked at) |
| 1006/107 | 満足する / 不満がある (published 不満かある); no reply bubble in any frame | **Undetermined** |
| 1041/51 | Route choice 別れる / 引き止める with a lock icon: 「開放条件が未達成です  魅力 40以上で選択可能」 | **Real**: a locked option has no reply (already handled by `read_route`'s `locked`) |

Conclusion: no option "genuinely without a reply" except locked ones. Dialogue options missing a reply are read failures (labels misread, or the reply visible in only part of the sighting). A published reply may sit under the wrong option when a label is misread.

## Garbage labels (12 lines): looked at every one

Corrections are **read by eye, to be verified** (D2/D3). The game's frame shows the label on the button.

| Line | Published | Game shows (read by eye) | Cause |
| --- | --- | --- | --- |
| 1001/19 | 「スバルさんの長い旅の、お供を呼び出しましょう。」 / 「…実行確認チュートリアルガチャボックスに送られます閉じる・無料4回引く」 | **Not a choice.** Tutorial gacha screen, popup 実行確認 with 閉じる / 4回引く | UI popup text taken as option labels |
| 1002/311 and 553 | 「まだ出してもいねぇのに、」 / 「なかなか目ざとい爺さんだな」」 | スナック？ / ケータイ？ (reply for the taken one: 「ん？ ああ、コンポタのことか！ こいつは俺のお気に入り、ベストフードだ」) | Reply fragments used as labels; `LABEL` excludes `？` |
| 1002/519 | 「本当に助かったよ。ありがとな大丈夫だ。」 / 「ああ、もう大丈夫だ。」 | 大丈夫だ！ / 大丈夫かな？ | Reply + label fused / reply as label; `LABEL` excludes `！？` |
| 1003/59 | 「路地裏じゃねぇ……」 / 「ネコミミだ」」 | ここどこだ？ / ネコミミだ！ (route choice with 分岐発生) | Reply as label; `？！` |
| 1004/33 | 「記憶の確認時間がない」 / 「ひとまず置いとこうまぁ、こいつは関係ないか。」 | 記憶の確認 / 時間がない (route, 分岐発生) | Two labels fused; the reply text in the extras made a third |
| 1004/35 | 「コンビニ袋チンピラに遭う」 / 「そこの路地に入った。そうすると、俺はたぶん、」 | コンビニ袋 / チンピラに遭う (route) | Two labels fused |
| 1004/37 | 「考え事に気を取られて、」 / 「あの子を捜す同じ道をたどる」 | あの子を捜す / 同じ道をたどる (route) | Two labels fused |
| 1004/76 | 「言い張るもっともらしくSWIPE」 / 「貧民街で聞いたんですよ。困ってるって話で」 | 言い張る / もっともらしく | Two labels + UI word fused |
| 1004/111 | 「A」 / 「くそったれ」」 | 「毒」 / 「くそったれ」 (the next line, 110/112: 「釣り針」 / 「くそったれ」, published 釣り針 / くそったれ」) | The brackets are part of the label; the opening 「 was read as `A` / dropped |
| 1007/78 | 「コノコノT」 / 「イ1ミヒ7コ」 | **Not a choice.** Lens-flare sparkle on the right of the frame; both branches lead to 79. The real choice 助け船を出す / はぐらかす is line 81 and is already right | OCR noise taken as labels, `minor_choices` wrote both options to the same target (see below) |
| 1010/93 | 「本人の許可も得ないで」 / 「そんなことしねぇよ可愛いけど逸材だが」 | 可愛いけど / 逸材だが | Reply fragment as label, fused |
| 1015/167 | 「ありがたいけど」 / 「SWIPE」 | ありがたいけど / マジで？ | `？` excluded; `SWIPE` not in `CHOICE_NOISE` of `build_sections.buttons()` |

Also looked at: 1029/205 (フェルトに聞く / サテラ？に言う): labels already correct; only replies are missing (「ま、待ってくれ！ 俺は泥棒なんかじゃねぇ！」 is on screen).

Where in `minor_choices.py` the defect arises:
- `LABEL = [^、。！？!?…―\s]{2,10}`: a real label containing `！`/`？` (スナック？, 大丈夫だ！, マジで？, サテラ？に言う) can never match, so `labels_of` gets 1 or 0 labels and returns None.
- `labels_of` takes any two 2–10-character extras of the unit, with no position test; a third candidate (a short reply, a fragment) makes it None (1004/33). `read_choice` has the position test (`LABEL_Y`) but runs after.
- When `labels_of` fails, the build's own `buttons()`/`join_options()` labels stay (fused neighbours: `join_options` merges the shortest adjacent pair). That is where fused labels come from (`build_sections.py` 404–427).
- `read_choice` matches labels by exact text to raw OCR (`l['text'] == lab`): one OCR slip in the label (抗蔚, 感期) loses the sighting, hence missing or swapped replies.
- Noise (a flare) passes `labels_of`; the nxt fix-up at lines 168–171 then gives both options `succ[0]` when no sighting has a `next` (`next((s for s in succ if s not in nxt), succ[0])` reads the old `nxt`).

## Prioritised fixes

Safe, mechanical:
1. `build_sections.py` `merge()` + `same()`: the diff above (reload of a choice). Verify on all sections, then rerun `minor_choices.py` and the pipeline after it.
2. `build_sections.py` `CHOICE_NOISE` / `buttons()`: add `SWIPE`, `XX`, `チュートリアル`, `閉じる`, `実行確認`; drop candidates containing Latin letters or digits. Removes 1015/167 and the noise in 1007/78.
3. `minor_choices.py` line 168–171: use the already-updated `nxt` (`nxt = [...]` built in a loop) so two options cannot both fall back to `succ[0]` silently; mark such a line as "no choice" instead.
4. `check_structure.py` in the pipeline right after `build_sections.py` (exit 1 on the hard checks).

Needs design:
1. Spurious forks (40 lines). Collapse a fork when no sighting shows two option labels and not 分岐発生, and the alternative path is only a skipped/extra line that rejoins within a few lines: make it linear (insert the extra line, keep the reference play's order). Touches `merge()` and `to_scenario()`; changes line sets, so before D2.
2. `minor_choices.py` line 142: three-successor choices (1001/7, 1004/62, 1010/117). Probably fixed in part by fix 1 (the third successor was a replay copy). Otherwise map options to successors via `_src.copies[*].next`.
3. `minor_choices.py` `labels_of` / `LABEL`: allow `！？`, take labels from the raw rows at `LABEL_Y` (as `read_choice` does) and fuzzy-match them (rapidfuzz ratio ≥ 80) instead of equality; labels with 「」 stay whole. Also read route choices' labels (1003/32) from the extras instead of the empty branch fields. This is the D3 route (fixed rects + verifier); a stopgap would be lookup of the 12 corrected labels above as overrides.
4. Tutorial gacha (1001/19): drop the choice and the popup text; the popup is a UI overlay, not a line.
5. Dialogue replies that were on screen but not read (1002/150, 1029/265, 1011/56, 1021/41): rescan the sightings with fuzzy label matching and both-label states, then recheck swaps (1003/69).
6. 1001 line 99 (cycle) and 1029 line 270 (orphan): resolved or not by fix 1; recheck after the rebuild.

## What was verified how

- **By looking at frames:** the 13 empty-label lines, the 8 no-reply lines, all 12 garbage-label lines and 1029/205 (contact sheets in `d1\`); the label readings above are mine, not evidence. The unit-extras classification of the other 31 empty-label lines is inference from OCR, not seen.
- **By running code:** the checker totals; the replay patch in a scratch copy (14 of 17 copies gone, line counts, texts removed).
- **Inferred from reading the code, not run:** the `minor_choices.py` mechanisms (exact-match labels, `LABEL` excluding `！？`, `nxt` fallback), the swap in 1003/69, the 4 scene-label cases.
- **Not checked:** whether `!`/`?` in replies are half-width in the game (1029/265 shows `えっ……！？`, which looks full-width, published as `!?`); the `一` and bracket findings against frames; 3b/3c; the 16 no-sighting lines beyond their kind.
