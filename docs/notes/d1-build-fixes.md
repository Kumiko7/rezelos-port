# D1 build fixes (scratch-verified, not applied)

The three structural defects from `d1-structure-triage.md` are fixed in the build scripts. Everything below was built and checked in a scratch tree (`C:\Users\edwin\AppData\Local\Temp\claude\f65cd2a248c9944a\3da6aa0e-849f-4170-95ca-2a7cc4320fe3\scratchpad\d1b\`). `archive/scenario`, `archive/rebuild/annotated` and `archive/detect` were not touched, nothing was refetched, no GPU run was made.

## Check totals, published vs scratch

`check_structure.py archive/scenario` against `check_structure.py <scratch>/final_out/scenario` (35 sections). The scratch baseline (the unchanged scripts through build, `minor_choices`, `apply_voices` and finalize, no detections) reproduces the published totals and the published line set exactly (6,474 lines, every `(video, t)` key and text equal), so the difference below is the change and nothing else.

| Check | Published | Scratch |
| --- | --- | --- |
| lines | 6,474 | 6,452 |
| c1 ids / transitions | 0 / 0 | 0 / 0 |
| c2 unreachable / cycles | 1 / 1 | 0 / 0 |
| c3a reload replays | 17 | 2 |
| c3b same text in other routes | 62 | 65 |
| c3c same text on one path | 106 | 99 |
| c4 empty label (options) | 92 | 36 |
| c4 identical labels | 1 | 1 |
| c4 no reply (options) | 132 | 53 |
| c4 garbage label (options) | 19 | 7 |
| c4 `!?` half width | 278 | 278 |
| c4 `_src` disagrees with the file | 0 | 3 (by design, see `minor_choices.py`) |
| c5 brackets / stray / `一` / Latin / UI word / name tab | 215 / 1 / 16 / 7 / 1 / 2 | 214 / 1 / 16 / 7 / 1 / 2 |
| c6 missing scenes / lines with no sighting | 2 / 16 | 2 / 16 |
| c7 links | 0 | 0 |
| **hard errors** | **19** (+2 known missing) | **2** (+2 known missing) |

Lines ending in `FINISH`: 88 → 79 (1002 and 1045 gain one each, see "Still unfixed"). Choice lines with an empty label: 44 → 19.

Raw rows (`check_structure.py` last two lines of each run):

```
published  6474  0 0 1 1 17 62 106 92 1 132 19 278 0 215 1 16 7 1 2 2 16 0   hard errors: 19 (+2 known missing scenes)
scratch    6452  0 0 0 0  2 65  99 36 1  53  7 278 3 214 1 16 7 1 2 2 16 0   hard errors: 2 (+2 known missing scenes)
```

## What changed in each script

### `build_sections.py`

**1. Reload replays** (`merge()`, `same()`). A line from a straightbet recording that shows a passed line again joins that line when
- it is the same text (scene labels may differ), and
- both showings show the same two option buttons (`option_labels`, `shows_options`: two different short strings of one are found in the other at ratio 80), and
- the reply bubble differs (`reply_text`: what the extras hold besides the buttons and UI text, ratio under 90). The player took the other option, so the other reply shows.

The triage patch was re-created and removed 23 lines: the 14 it reported plus 9 others (the triage said 6). Each of the 9 was looked at (text, recordings, timestamps, neighbours):
- Right (6): 1002/535, 1004/72, 1010/226, 1029/99 (reloaded choices, three of them route choices that start the next replay) and 1029/266, 1029/267 (the reloaded route's tail, which is the same two lines the other option's route reaches). Rows in the table below.
- Wrong (3): **1002/458** `あ、ダンチョー！` had the "buttons" `XX` and `00` (UI noise); excluded by `BUTTON_NOISE` and by dropping strings of digits or Latin letters. **1004/110 and 1004/112** `「白鯨に」` are Rom's toast: the line is said three times with the same two buttons and nothing else on screen, each time in another place of a retry loop (大鼠に → 白鯨に → 我らが…, then 大鼠に again). Viewed: 白鯨に has the buttons 「釣り針」/「くそったれ」, 大鼠に has 「釣り針」/「毒」. Merging them makes a hub with three successors and a dead-end second `「大鼠に」`. The "reply differs" condition keeps them apart (nothing but buttons on screen in all three).

The scene-label guard stays for every ordinary merge. It is relaxed only inside the reload rule: a reloaded line is labelled with the scene of the card that follows (scenes differ by one card in 1002/535, 1004/72, 1010/214, 1010/226, 1029/99, 1045/137).

The search for a rejoin from a distance (same scene label, not in this play's last 80 lines) accepts the same rule as an alternative to `sure()`. That merges 1001/99 (the second path reaches the same choice, same scene) and removes the 1001 cycle.

The 2 remaining c3a findings (1002 549/206 and 552/311) are not reload copies. The master has separate scenes 4, 37 and 50 (4 and 37 even share the title 異世界の味), and 9 of the 21 lines of scene 37 recur in scene 50 as runs (scratch ids 545–551, 557, 577 against 200–209, 217). They are the script lines of other routes with the same words, which is what the scene guard is for. The checker flags them because their buttons match; `check_structure.py` should skip pairs in different scenes (not changed here).

**2. False forks** (`collapse_false_forks`, after `restore_invisible_lines`). A line with two successors, no `分岐発生` and no two option buttons in any sighting, where one successor's chain of at most 3 single-successor lines (each at most 24 characters) reaches the other, becomes the straight sequence: the line, then the extra lines, then what both reach. The extra line is kept. 8 forks collapse this way (1002 `ふむ……`, 1009 an empty invisible line, 1021 two lines, 1025 one, 1028 four short interjections). The other 15 of the 23 forks that went away (table "fork collapsed") disappear because fix 1 removed the duplicate that made them. Every collapse is in `report['collapsed']`, every reload merge in `report['reloads']` of the build report (138 merges, 19 by the new option-button rule).

Not collapsed, still 19 lines with an empty label, because they are not "one branch is the other plus short lines": the entry lines of other plays attached to line 1 (1002/1, 1010/1, 1045/1); forks whose two branches are OCR variants of one line (1009/95 `どめこと？`/`どゆこと？`, 1009/79, 1010/155, 1029/77, 1002/285 a place card); forks that jump ahead into lines the straightbet player tapped past (1009/41, 1010/6, 1010/62, 1025/2, 1025/137); a fork across scenes (1002/154: scene 48 goes to 50 in one recording and to 49 in the other); and 1048/210 (two different reply lines that rejoin, a real choice with unread labels). Each needs its own rule. The 3 unlabelled third branches of the real three-successor choices are in the 19.

### `minor_choices.py`

**3. Labels.**
- `LABEL_WIDE` accepts `！？!?`. A string ending that way counts as a label only when it is read at the buttons' height (`LABEL_Y`) in at least 2 raw samples of the unit (`へ？` is a reply fragment, `スナック？` is a label). Strings with Latin letters or digits, tutorial popup text (`TUTORIAL`), the flowchart screen (`CHART`: `Complete`, `現在地`, …) and a pair where one label contains the other (`覚えてる`/`覚えてる？`) are rejected. Without them, a scene title card (1002/298) and the flowchart (1041/34) became choices in a first version.
- Matching a label to the raw rows is fuzzy (`same_label`: ratio 80, or one character off at equal length, because 疑う/弄う has ratio 50). The labels stay those of the first recording whose buttons read exactly as they stand (the originals come first); fuzzy readings only add replies and votes, and only for a line that already has two successors or a choice, because a fuzzy match alone makes choices out of noise.
- When recordings read one label differently, `pick_labels` takes the reading that occurs in the game's own text (all server scenario text), else the first. It decided 不満がある, 手堅く, ざっくり, 攻撃について. A prior over text, not evidence from the picture.
- Three successors are no longer skipped. `assign()` gives the two options the pair of different successors with the most votes (a vote is a recording that took an option and the line it showed next). A successor no option claims keeps an unlabelled branch (`_src.choice.extra`), so no line becomes unreachable. This also removed the 1029 orphan: in 1029/27 two recordings both read "taken = ツッコむ" but went to different lines, and the old first-match rule sent both options to one line.
- Route choices (`read_route`): a route whose branches got no label from the build (1003/32), or whose labels differ from the unit's two buttons (fused labels: 1004/33, 1004/35, 1010/15), is read from the unit's buttons, and the votes decide which branch each option is (`read_route_unlabelled`). With no vote for one option nothing is guessed and the line stays as it was.

The 3 real dialogue choices and the route choice of the triage now have labels: 1001/7 `子供を動かす / 竜車を止める`, 1004/62 `カづけられる / 乗っかる`, 1010/117 `理解する / 自虐する`, 1003/32 `苦悶する / 助けを願う`. The three keep their third successor as an unlabelled branch (still c4 empty label, and the c4 mismatch: `_src` holds 2 labels, the file 3 branches). 1004/62's first label is an OCR misread (the frame shows 力づけられる) and stays flagged.

### `finalize_rebuild.py`, `apply_detections.py`

Output options only, defaults unchanged. `finalize_rebuild.py <build> --out <dir>` writes `<dir>/scenario` and `<dir>/rebuild/annotated` and skips the OCR backup and `REPORT.md`. `apply_detections.py --ann <dir> --scenario <dir> --detect <dir>` reads and writes elsewhere and leaves the viewer's `placement.json` alone. `check_structure.py` already took a path (`<dir>/scenario`, with the annotated copies in `<dir>/rebuild/annotated`).

### `rekey_detections.py` (new)

Translates the scenario ids in `faces.json` through the line they named (old id → `(video, t)` of that line in the old annotated copy → id of the line holding that sighting in the new one). Needed because `faces.json` is applied by scenario id (next section).

## Verification

- `(video, t)` diff of published vs scratch, all 35 sections: **22 lines removed, 0 added, 0 texts changed**. For every removed line there is a kept line whose `_src.copies` contains the removed line's `(video, t)` and whose text is the same (100% for 20, 98.5% for 1010/226, 94% for 1029/267: OCR marks). So each removed line is a second sighting of a kept line.
- Label readings checked by viewing the recording (4-frame contact sheets) against the OCR strings: 1016/46 (驚く / 警戒する; the reply bubbles differ, which is the reload evidence), 1025/11 (落ち着け / 俺におう？; the published `ねぇんだからよ` was a reply fragment), 1010/15 (スナックを出す / コインを出す), 1029/33 (理由を言う / locked 理由は言わない), 1004/62 (second label right, first misread), 1004/489 (the toast line: the buttons carry both brackets, 「釣り針」/「くそったれ」; the build leaves it unlabelled). 1001/7, 1003/32 and 1010/117 agree with the triage's contact sheets and the OCR strings; I did not look at them again. 不満がある, 手堅く, ざっくり, 攻撃について, ヤバい？ / 有名人？ (1049/14) are OCR plus the text prior; no frame was looked at.
- The 3 lines whose options swapped targets with the labels unchanged (1006/37, 1011/24, 1041/14) agree with the new mapping when each sighting's reply text is read against the line that followed (1006/37: 驚く → 言ったじゃろう…, 疑う → いや、事の大きさを考えれば…). That is a reading of text, a candidate; the old mapping had them the other way round.
- 9 lines changed only in their replies (table below). Not looked at.
- `minor_choices.py` run twice on its own output changes the same 5 sections with the old script and with the new one (not idempotent before either).
- The rebuild has not been played in the game client.

## Removed lines (22), no line added, no text changed

Published ids. Each row is a second sighting of the kept line.

| Section | Published line | Recording @ t | Text | Kept line (id, recording @ t) | Reason |
| --- | --- | --- | --- | --- | --- |
| 1001 | 99 | sb_wSUBxqpD8 @ 177.17 | で、リンガ、どうだ？ | 16, 01_72eR71cgL @ 585.67 | same scene, same text, same two buttons: the choice reached again by the second path (看板を見る), not a new line |
| 1002 | 535 | sb_67a3cQQTx @ 2353.67 | 今日はこのあと約束があってな。 上物が持ち込 | 533, sb_67a3cQQTx @ 2339.83 | dialogue choice reloaded (展開に喜ぶ / 展開を考える); scene label 36 vs 37 |
| 1004 | 72 | sb_HqK3QuLww @ 438.83 | ……さて、問題はエルザだ。 あいつをどう攻略 | 31, sb_HqK3QuLww @ 129.17 | route choice (分岐発生, とにかく武器 / まず情報整理) reloaded as the start of the next replay; the replies differ (まずは冷静に… vs 衛兵に頼めば…) |
| 1004 | 217 | sb_HqK3QuLww @ 1848.33 | 誰かと思えば……！ | 90, sb_HqK3QuLww @ 1837.67 | dialogue choice 忙しい / うんざり reloaded; reply bubble differs |
| 1006 | 194 | sb_62yh94R-X @ 610.17 | そういうこったな？ | 191, sb_62yh94R-X @ 597.83 | dialogue choice 肯定する / 否定する reloaded; reply bubble differs |
| 1007 | 13 | sb_yeVhNXSE5 @ 36.67 | つーことは……？ | 10, sb_yeVhNXSE5 @ 25.67 | dialogue choice 強がる / 落胆する reloaded; reply bubble differs |
| 1010 | 214 | sb_2t1DbGJ84 @ 855.33 | それはわかったけど……。 現場に戻って、どう | 144, 04__mvM4cpWQ @ 789.5 | dialogue choice 聞き込み / 痕跡探し reloaded (first showing in the 04 recording, scene 11 vs 12) |
| 1010 | 226 | sb_2t1DbGJ84 @ 164.17 | えっと、その、泣かないで？ お姉ちゃんはあな | 15, 04__mvM4cpWQ @ 98.5 | route choice (分岐発生, スナックを出す / コインを出す) reloaded as a replay start (scene 10 vs 11) |
| 1012 | 133 | sb_ZLg3RiCXx @ 412.5 | 商会ねぇ…… | 130, sb_ZLg3RiCXx @ 400.0 | dialogue choice 儲けを気にする / 代表が気になる reloaded; reply bubble differs |
| 1014 | 83 | sb_UuABn8FUQ @ 311.33 | やって……くれやがったな | 52, 02_l329-FAlr @ 773.33 | dialogue choice 状況を見て / 魔法を見て reloaded (the triage's example) |
| 1016 | 49 | sb_eCKsMuUu1 @ 162.17 | ――ッ！？ | 46, sb_eCKsMuUu1 @ 148.5 | dialogue choice 驚く / 警戒する reloaded; viewed: the same line with another reply bubble (誰かいるのか！？ / うわあっ！？) |
| 1026 | 14 | sb_byZulHjXg @ 157.0 | 初めて見る代物じゃが…… | 10, sb_byZulHjXg @ 142.17 | dialogue choice 意表を突く / 説明する reloaded; reply bubble differs |
| 1027 | 42 | sb_UhB9pbKJf @ 162.5 | いーや、まだだ | 39, sb_UhB9pbKJf @ 151.17 | dialogue choice 欲張りだ / 不誠実だ reloaded; reply bubble differs |
| 1029 | 99 | sb_dPJL3kF3a @ 800.17 | ……そういえば、あなたはその徽章を 手に入れ | 33, 06_aoO02XVDR @ 673.0 | route choice (分岐発生, 理由を言う / 理由は言わない) reloaded as a replay start, 127 s later (scene 9 vs 10) |
| 1029 | 148 | sb_dPJL3kF3a @ 980.5 | ――あなた、誰なの？ | 150, sb_dPJL3kF3a @ 968.17 | dialogue choice 冗談だと思う / 素で驚く reloaded; reply bubble differs |
| 1029 | 265 | sb_dPJL3kF3a @ 241.83 | よけろ！ | 39, 06_aoO02XVDR @ 715.5 | dialogue choice 驚く / 従う reloaded; reply bubble differs |
| 1029 | 266 | sb_dPJL3kF3a @ 250.17 | ――ククリナイフ！？ | 40, 06_aoO02XVDR @ 726.0 | tail of the reloaded route: the line the other option's route already reaches, rejoined instead of copied |
| 1029 | 267 | sb_dPJL3kF3a @ 253.5 | ざっけんな！ テメー、何のつもりだ」 | 41, 06_aoO02XVDR @ 728.83 | same, OCR differs by one mark (94%) |
| 1029 | 272 | sb_dPJL3kF3a @ 83.5 | ……二十枚ちょうどか | 11, 06_aoO02XVDR @ 530.17 | dialogue choice 悲観する / 楽観する reloaded; reply bubble differs |
| 1041 | 61 | sb_IP058TxVC @ 305.0 | 衛兵？ ずいぶんと唐突ね | 58, sb_IP058TxVC @ 291.0 | dialogue choice 手口の話 / 容姿の話 reloaded; reply bubble differs |
| 1045 | 137 | sb_GSQbZ7Wsv @ 522.33 | 成り行きか、運命の導きでしょう。 ですが、こ | 135, sb_GSQbZ7Wsv @ 505.83 | dialogue choice 忘れてた / 同意だ reloaded (scene 57 vs 58) |
| 1049 | 6 | sb_dHJ7Dsjag @ 20.5 | ――大丈夫かい？ | 3, sb_dHJ7Dsjag @ 9.5 | dialogue choice 思い出す / 安心する reloaded; reply bubble differs |

15 of the 17 c3a copies are in this table (1001/99, 1004/217, 1006/194, 1007/13, 1010/214, 1012/133, 1014/83, 1026/14, 1027/42, 1029/148, 265, 272, 1041/61, 1045/137, 1049/6). The other 7 are the choice reloads the c3a check did not list (1002/535, 1004/72, 1010/226, 1016/49, 1029/99) and the two rejoined tail lines (1029/266, 267).

## Changed lines (text and line set unchanged; choices and branches, 74)

`id` is the published id → the scratch id (ids shift in 19 of the 35 sections). "Before" and "after" are `label→target`, the target as `recording@t`. An empty label is `(none)`.

**labels read where there were none (5)**

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1001 | 7 → 7 | 01_72eR7 @ 538.33 | ――きた！　これはおそら | (none)→01_72eR7@548 / (none)→wSUBx@133.33 / (none)→wSUBx@141.83 | 子供を動かす→wSUBx@141.83 / 竜車を止める→01_72eR7@548 / (none)→wSUBx@133.33 |
| 1003 | 32 → 32 | sb_f6PX- @ 170.67 | ち、ちげーよ！　こいつが | (none)→f6PX-@176.83 / (none)→f6PX-@290.33 | 苦悶する→f6PX-@176.83 / 助けを願う→f6PX-@290.33 |
| 1004 | 62 → 62 | sb_HqK3Q @ 309.33 | 赤髪に……龍の爪痕の刻ま | (none)→HqK3Q@320.67 / (none)→HqK3Q@348.0 / (none)→HqK3Q@369.33 | カづけられる→HqK3Q@320.67 / 乗っかる→HqK3Q@369.33 / (none)→HqK3Q@348.0 |
| 1010 | 117 → 117 | 04__mvM4 @ 616.67 | あの子も助けてあげて、 | (none)→04__mvM4@630 / (none)→2t1Db@708.83 / (none)→2t1Db@722.5 | 理解する→04__mvM4@630 / 自虐する→2t1Db@722.5 / (none)→2t1Db@708.83 |
| 1049 | 16 → 14 | sb_dHJ7D @ 70.17 | それだけ特徴があれば、 | (none)→dHJ7D@77.33 / (none)→dHJ7D@88.0 | ヤバい？→dHJ7D@77.33 / 有名人？→dHJ7D@88.0 |

**fork collapsed, 2 branches → 1 (23)**: 8 by the collapse rule (1002/119, 1009/32, 1021/51, 1025/42, 1028/101, 1028/129, 1028/131, 1028/165; the extra line is kept), 15 because the duplicate that forked them is gone.

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1002 | 119 → 119 | 07_E4zK5 @ 812.5 | ああ、わかってる。 けど | (none)→07@821.67 / (none)→67a3c@1002.6 | (none)→67a3c@1002.6 |
| 1004 | 216 → 92 | sb_HqK3Q @ 1846.83 | ハッ！　、椿やしねえよ。 | (none)→HqK3Q@1837.6 / (none)→HqK3Q@1859.8 | (none)→HqK3Q@1859.8 |
| 1006 | 193 → 193 | sb_62yh9 @ 608.17 | こうしちやいらんねー。 | (none)→62yh9@597.83 / (none)→62yh9@622.83 | (none)→62yh9@622.83 |
| 1007 | 12 → 12 | sb_yeVhN @ 34.83 | とりあえず、一刻も早く | (none)→yeVhN@25.67 / (none)→yeVhN@47.0 | (none)→yeVhN@47.0 |
| 1009 | 32 → 32 | 05_XBX05 @ 213.33 | 精霊と仲良くしたいの？ | (none)→05_XBX05@224 / (none)→5fbYc@221.83 | (none)→5fbYc@221.83 |
| 1010 | 39 → 39 | 04__mvM4 @ 208.17 | ふふっ。ええ、いきましょ | (none)→04__mvM4@211 / (none)→04__mvM4@98.5 | (none)→04__mvM4@211 |
| 1010 | 145 → 145 | 04__mvM4 @ 804.5 | サデラ 手掛かりとは言え | (none)→04__mvM4@815 / (none)→04__mvM4@789.5 | (none)→04__mvM4@815 |
| 1012 | 132 → 132 | sb_ZLg3R @ 410.67 | ちなみに、 今、目を付け | (none)→ZLg3R@400.0 / (none)→ZLg3R@424.0 | (none)→ZLg3R@424.0 |
| 1014 | 54 → 54 | 02_l329- @ 785.67 | ふざけやがって……」 テ | (none)→02_l329-@835 / (none)→02_l329-@773.33 | (none)→02_l329-@835 |
| 1016 | 48 → 48 | sb_eCKsM @ 156.83 | そうか、そりゃそうだ。 | (none)→eCKsM@148.5 / (none)→eCKsM@173.67 | (none)→eCKsM@173.67 |
| 1021 | 51 → 51 | 06_aoO02 @ 309.67 | いや、聖金貨は素材が希少 | (none)→06_aoO02@316 / (none)→oPKAP@239.17 | (none)→oPKAP@239.17 |
| 1025 | 42 → 42 | 08_WvmNE @ 809.33 | 結局、兄ちゃんたちは何者 | (none)→08_WvmNE@820 / (none)→voYBV@214.67 | (none)→voYBV@214.67 |
| 1026 | 13 → 13 | sb_byZul @ 154.67 | まあまあ、落ち着け、深呼 | (none)→byZul@142.17 / (none)→byZul@171.5 | (none)→byZul@171.5 |
| 1027 | 41 → 41 | sb_UhB9p @ 160.33 | つまり、アタシの交渉相手 | (none)→UhB9p@151.17 / (none)→UhB9p@174.67 | (none)→UhB9p@174.67 |
| 1028 | 101 → 101 | 07_E4zK5 @ 1395.5 | ……何とか隙を作るわ。 | (none)→07@1404.83 / (none)→a6Bpg@387.17 | (none)→a6Bpg@387.17 |
| 1028 | 128 → 129 | 07_E4zK5 @ 1531.0 | くっ！ | (none)→07@1536.5 / (none)→a6Bpg@468.83 | (none)→a6Bpg@468.83 |
| 1028 | 129 → 131 | 07_E4zK5 @ 1536.5 | (足が、足が痛ぇ……焼け | (none)→07@1544.83 / (none)→a6Bpg@473.17 | (none)→a6Bpg@473.17 |
| 1028 | 162 → 165 | 07_E4zK5 @ 1693.17 | ――？　何かしら。 言い | (none)→07@1702.17 / (none)→a6Bpg@594.17 | (none)→a6Bpg@594.17 |
| 1029 | 13 → 13 | 06_aoO02 @ 545.5 | この『ミーティア』は、最 | (none)→06_aoO02@551 / (none)→06_aoO02@530.17 | (none)→06_aoO02@551 |
| 1029 | 42 → 42 | 06_aoO02 @ 732.67 | あら。避けられてしまった | (none)→06_aoO02@737 / (none)→06_aoO02@715.5 | (none)→06_aoO02@737 |
| 1029 | 147 → 152 | sb_dPJL3 @ 978.17 | 俺と会ったことを忘れてる | (none)→dPJL3@968.17 / (none)→dPJL3@993.83 | (none)→dPJL3@993.83 |
| 1041 | 60 → 60 | sb_IP058 @ 302.5 | とにかく！　ヤバいもんは | (none)→IP058@291.0 / (none)→IP058@319.67 | (none)→IP058@319.67 |
| 1049 | 5 → 5 | sb_dHJ7D @ 18.33 | 僕なりに動いてはいたけど | (none)→dHJ7D@9.5 / (none)→dHJ7D@34.0 | (none)→dHJ7D@34.0 |

**same labels and targets, replies only (9)**: 1002/150→151, 1003/16, 1009/55→56, 1014/65, 1021/41, 1029/192→195, 1041/11, 1043/42, 1046/16. The fuzzy label match recovers replies the exact match missed. Not looked at.

**label text changed (15)**

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1002 | 311 → 311 | 05_XBX05 @ 1071.83 | しかし、さっきから気にな | まだ出してもいねぇのに、 / なかなか目ざとい爺さんだな」 | ケータイ？ / スナック？ |
| 1002 | 519 → 519 | sb_67a3c @ 2282.0 | なに、兄ちゃんがええなら | 本当に助かったよ。ありがとな大丈夫だ。 / ああ、もう大丈夫だ。 | 大丈夫だ！ / 大丈夫かな？ |
| 1002 | 553 → 552 | sb_67a3c @ 2399.17 | しかし、さっきから気にな | なかなか目ざとい爺さんだな」 / まだ出してもいねぇのに、 | スナック？ / ケータイ？ |
| 1003 | 59 → 59 | sb_f6PX- @ 346.0 | で、気分は？　どっか変な | 路地裏じゃねぇ…… / ネコミミだ」 | ここどこだ？ / ネコミミだ」 |
| 1004 | 33 → 33 | sb_HqK3Q @ 137.67 | 持ち物の中だと、 このス | 記憶の確認時間がない / ひとまず置いとこうまぁ、こいつは関係ないか。 | 時間がない / 記憶の確認 |
| 1004 | 35 → 35 | sb_HqK3Q @ 147.5 | この次、 俺が何してたか | コンビニ袋チンピラに遭う / そこの路地に入った。そうすると、俺はたぶん、 | チンピラに遭う / コンビニ袋 |
| 1004 | 76 → 457 | sb_HqK3Q @ 457.5 | 危険人物だと……？ もう | 言い張るもっともらしくSWIPE / 貧民街で聞いたんですよ。困ってるって話で | 言い張る / もっともらしく |
| 1006 | 107 → 107 | sb_62yh9 @ 319.5 | ま、なんにせよ。 無事に | 満足する / 不満かある | 満足する / 不満がある |
| 1010 | 93 → 93 | 04__mvM4 @ 464.0 | ところでやけど、兄ちやん | 本人の許可も得ないで / そんなことしねぇよ可愛いけど逸材だが | 可愛いけど / 逸材だが |
| 1015 | 167 → 167 | sb__vjVi @ 724.67 | いつそ、このまま庭師とし | ありがたいけど / SWIPE | ありがたいけど / マジで？ |
| 1025 | 11 → 11 | 08_WvmNE @ 622.33 | 特にそっちの奴 アタシの | ねぇんだからよ / 落ち着け | 落ち着け / 俺におう？ |
| 1029 | 205 → 208 | sb_dPJL3 @ 1225.33 | 話の通じね一奴に付き合っ | フェルトに聞く / サテラ？に言う | サテラ？に言う / フェルトに間く |
| 1042 | 87 → 87 | sb_cypyg @ 511.17 | なかなかどうして、 紙一 | 防御について / 攻璧について | 防御について / 攻撃について |
| 1046 | 67 → 67 | sb_2PaYC @ 266.83 | ふふ……そうね、 想像し | 勢いで / 手撃く | 勢いで / 手堅く |
| 1049 | 57 → 55 | sb_dHJ7D @ 243.17 | ……もう大丈夫。合図をお | さっくり / 細かく | ざっくり / 細かく |

1029/208 got **worse** in one label: `フェルトに間く` (OCR `間`, the published `聞く` was right). Neither full label occurs in the server text, so the prior cannot choose; flagged for D2/D3. 1003/59 keeps `ネコミミだ」` (by eye ネコミミだ！), a stray bracket (c5).

**same labels, a target changed: reload merged or rejoined (15)**: the second option now leads to its own follow-up line instead of the same line as the first.

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1002 | 533 → 533 | sb_67a3c @ 2339.83 | 今日はこのあと約束があっ | 展開に喜ぶ→67a3c@2348.5 / 展開を考える→67a3c@2348.5 | 展開に喜ぶ→67a3c@2348.5 / 展開を考える→67a3c@2361.17 |
| 1004 | 214 → 90 | sb_HqK3Q @ 1837.67 | 誰かと思えば……！ | うんざり→@1844.33 / 忙しい→@1844.33 | うんざり→@1844.33 / 忙しい→@1855.33 |
| 1006 | 191 → 191 | sb_62yh9 @ 597.83 | そういうこったな？ | 肯定する→@605.0 / 否定する→@605.0 | 肯定する→@605.0 / 否定する→@617.0 |
| 1007 | 10 → 10 | sb_yeVhN @ 25.67 | つーことは……？ | 強がる→@32.17 / 落胆する→@32.17 | 強がる→@32.17 / 落胆する→@43.0 |
| 1010 | 144 → 144 | 04__mvM4 @ 789.5 | それはわかったけど……。 | 聞き込み→04@804 / 痕跡探し→04@804 | 聞き込み→2t1Db@864.0 / 痕跡探し→04@804 |
| 1012 | 130 → 130 | sb_ZLg3R @ 400.0 | 商会ねぇ…… | 儲けを気にする→@407.5 / 代表が気になる→@407.5 | 儲けを気にする→@407.5 / 代表が気になる→@419.83 |
| 1014 | 52 → 52 | 02_l329- @ 773.33 | やって……くれやがったな | 状況を見て→02@780 / 魔法を見て→02@780 | 状況を見て→UuABn@319.33 / 魔法を見て→02@780 |
| 1026 | 10 → 10 | sb_byZul @ 142.17 | 初めて見る代物じゃが…… | 意表を突く→@149.67 / 説明する→@149.67 | 意表を突く→@149.67 / 説明する→@164.17 |
| 1027 | 39 → 39 | sb_UhB9p @ 151.17 | いーや、まだだ | 欲張りだ→@157.83 / 不前実だ→@157.83 | 欲張りだ→@157.83 / 不前実だ→@168.83 |
| 1029 | 11 → 11 | 06_aoO02 @ 530.17 | ……二十枚ちょうどか | 悲観する→06@540 / 楽観する→06@540 | 悲観する→06@540 / 楽観する→dPJL3@90.67 |
| 1029 | 27 → 27 | 06_aoO02 @ 637.17 | ともかく、交渉は終わった | 合わせる→06@648 / ツッコむ→06@648 | 合わせる→06@648 / ツッコむ→dPJL3@179.67 |
| 1029 | 145 → 150 | sb_dPJL3 @ 968.17 | ――あなた、誰なの？ | 冗談だと思う→@975.5 / 素で驚く→@975.5 | 冗談だと思う→@988.0 / 素で驚く→@975.5 |
| 1041 | 58 → 58 | sb_IP058 @ 291.0 | 衛兵？ ずいぶんと唐突ね | 手口の話→@299.5 / 容姿の話→@299.5 | 手口の話→@299.5 / 容姿の話→@313.5 |
| 1045 | 135 → 135 | sb_GSQbZ @ 505.83 | 成り行きか、運命の導きで | 忘れてた→@514.83 / 同意だ→@514.83 | 忘れてた→@514.83 / 同意だ→@529.67 |
| 1049 | 3 → 3 | sb_dHJ7D @ 9.5 | ――大丈夫かい？ | 思い出す→@16.17 / 安心する→@16.17 | 思い出す→@16.17 / 安心する→@26.67 |

**single line became a 2-option choice (4)**

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1004 | 31 → 31 | sb_HqK3Q @ 129.17 | ……さて、問題はエルザだ | (none)→HqK3Q@135.0 | まず情報整理→HqK3Q@135.0 / とにかく武器→HqK3Q@445.0 |
| 1010 | 15 → 15 | 04__mvM4 @ 98.5 | えっと、その、泣かないで | (none)→04__mvM4@110 | コインを出す→04__mvM4@110 / スナックを出す→2t1Db@171.33 |
| 1016 | 46 → 46 | sb_eCKsM @ 148.5 | ――ッ！？ | (none)→eCKsM@154.67 | 驚く→eCKsM@154.67 / 警戒する→eCKsM@168.33 |
| 1029 | 33 → 33 | 06_aoO02 @ 673.0 | ……そういえば、あなたは | (none)→06_aoO02@686 | 理由は言わない→06_aoO02@686 / 理由を言う→dPJL3@810.17 |

**same labels, same targets, options swapped (3)**

| Section | Line | Recording @ t | Text | Before | After |
| --- | --- | --- | --- | --- | --- |
| 1006 | 37 → 37 | sb_62yh9 @ 117.67 | 間が悪かったな。 お前さ | 驚く→@138.83 / 疑う→@125.17 | 驚く→@125.17 / 疑う→@138.83 |
| 1011 | 24 → 24 | sb_Fn74W @ 64.17 | あなた、誰だか知らないけ | 落ち着いてくれ→@93.5 / 話を聞いてくれ→@76.0 | 落ち着いてくれ→@76.0 / 話を聞いてくれ→@93.5 |
| 1041 | 14 → 14 | sb_IP058 @ 66.83 | ああ……家が少しだけ特殊 | 話題を進める→@85.83 / 表情を気にする→@73.83 | 話題を進める→@73.83 / 表情を気にする→@85.83 |

## Which overlays are keyed by line index

Checked in `apply_detections.py` and against the 35 sections (19 of them renumber lines or drop one: 1001 1002 1004 1006 1007 1009 1010 1012 1014 1016 1021 1025 1026 1027 1028 1029 1041 1045 1049; 1004 moves 507 of 580 ids).

| Overlay | Keyed by | After this build |
| --- | --- | --- |
| `bg.json`, `cards.json` | `t` (rounded) through `line_of`; `scenario_id` only to separate two lines of one section with the same `t` (16 such cases before and after) | valid. 22 + 22 records belong to the 22 removed lines and are dropped. 16 bg and 41 card records have no `t` (invisible lines) and were never applied |
| `points.json` | `(video, t)` | valid |
| `bgm_music.json`, `sfx_hits.json` | per video, applied through each line's `_src.copies` | valid |
| `voice_hits.json` | per clip; `apply_voices.py` recomputes placement in the build | valid (2 lines gain a voice: 1029/40 and 41) |
| `placement.json` | not line keyed | valid |
| **`faces.json`** | **`scenario_id`** (`apply_faces`) | **invalid: 183 of 613 records would land on another line** (34 of 238 choice lines get wrong faces). `rekey_detections.py` maps all 613 (430 unchanged, 183 re-keyed, 0 dropped); after it, 6 of 238 choice lines differ from published, all merged reload lines that now also collect the reads of the removed copy |
| `speaker_families()` (uses `cards.json` `scenario_id` and the annotated ids) | ids | effect negligible (speaker→family counts), not re-run |
| `compare_*.json` reports | line ranges / ids | stale, they are reports |

So the roll-out needs `faces.json` re-keyed first; nothing else needs a detection to be re-run.

**A second finding about the roll-out.** `finalize_rebuild.py` replaces `archive/rebuild/annotated` and `archive/scenario` with the build, which drops every detection edit; `apply_detections.py` then has to rebuild them from the overlays. Published is a fixpoint of `apply_detections.py` (running it on the published annotated files changes nothing) but it is **not reproducible from the build**: re-applying all overlays to the unchanged baseline build gives 202 different `motion` and 35 different `character` fields in 25 sections (the published files carry earlier runs, e.g. motion-only card runs). With this change added, a from-scratch roll-out differs from published on 470 matching lines: `character` 284, `motion` 260, `talk_chara` 12, `bg_picture` 7, `bg_music` 3, `voice` 2, `command` 1. About 35 + 202 of those are the history effect that exists without this change. The rest is the order effect: lines with no server donor inherit `bg`, `character`, `motion`, `bg_music` from the line before them in depth-first order (`to_scenario`, `last_meta`), and the order changed in 19 sections. Whether that carry is right is not settled (it should follow each line's own recording, not the depth-first order). So an approved roll-out by finalize + apply changes visual metadata of lines this work did not mean to touch.

## Still unfixed

- c3a 2: 1002 549/206 and 552/311 (different scenes; false positive of the checker, see above).
- c2: none left, but the replay tails are still not rejoined where the other route's line differs: 1002 and 1045 gain a `FINISH` leaf (1002/534 `気の早い小僧じゃな…`, the reply of the first option of 533; 1045/136), the other 10 changed sections lose one.
- 1004 toast loop (白鯨に ×3, 大鼠に ×2): left as copies on purpose, c3c still lists them. A loop would need a back edge, which the checker treats as an error.
- 19 empty-label lines (classes above), 53 options without a reply, 7 garbage labels (1001/19 tutorial popup, 1004/37 fused route labels, 1004/492 `A`, 1007/76 flare noise), and wrong characters inside labels (`カづけられる`, `フェルトに間く`, `不前実だ`, stray `」` in 1003/59 and 1004/489). The text prior and fuzzy matching cannot fix a misread that is also in no other recording.
- c5 (brackets, `一`, Latin), `!?` width, c6 no-sighting lines, 1001 scene 20 and 1026 scene 24: untouched.
- OCR-variant duplicates of one line (`どめこと？`/`どゆこと？`) are not merged; `same()` demands ratio 92 for lines under 10 characters.
- Metadata carry in depth-first order (above).
- `apply_voices.py` needs `pykakasi`, which the project's `.venv` lacks; it ran with the system Python 3.10 (`C:\Users\edwin\AppData\Local\Programs\Python\Python310\python.exe`, which also has `rapidfuzz`).

## Applying to `archive/` (once approved)

Nothing below has been run. Decide first about the second roll-out finding (metadata of about 470 lines changes); the commands apply the build as the pipeline defines it.

```bash
cd /c/Projects/rezelos
# 0. keep what will be replaced (annotated is needed for the re-key; a commit is the better backup)
cp -r archive/rebuild/annotated archive/backup/annotated_before_d1b
cp -r archive/scenario archive/backup/scenario_before_d1b
cp archive/detect/faces.json archive/detect/faces_before_d1b.json

# 1. rebuild into archive/scenario_build (overwritten), choices, voices
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/build_sections.py archive/scenario_build archive/build_report.json
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/minor_choices.py archive/scenario_build
"C:/Users/edwin/AppData/Local/Programs/Python/Python310/python.exe" -I -X utf8 analysis/scripts/apply_voices.py archive/scenario_build archive/voice/asr_ch01.json archive/voice_report.json

# 2. publish (writes archive/scenario and archive/rebuild/annotated, backs up the OCR run)
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/finalize_rebuild.py archive/scenario_build

# 3. faces.json: translate the ids to the new lines
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/rekey_detections.py archive/backup/annotated_before_d1b archive/rebuild/annotated archive/detect/faces_before_d1b.json archive/detect/faces.json

# 4. detections and the viewer's data
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/apply_detections.py
.venv/Scripts/python.exe -I -X utf8 viewer/tools/build_data.py

# 5. check (expected: hard errors 2 plus the 2 known missing scenes, 6,452 lines)
.venv/Scripts/python.exe -I -X utf8 analysis/scripts/check_structure.py archive/scenario
```

The scratch run of steps 1 to 4 (with `--out`, `--ann`, `--scenario`, `--detect` and a scratch overlay directory instead of `archive/`) gave the check totals above. To compare a roll-out with the published files line by line, match on `(_src.video, _src.t)` (`server_pos` for the 16 invisible lines), not on the line index.

## Applied (2026-11-12)

Backups first: `archive/backup/annotated_before_d1b`, `scenario_before_d1b`, `scenario_build_before_d1b`, `build_report_before_d1b.json`, and `archive/detect/{faces,cards,bg}_before_d1b.json`.

What ran: steps 1 and 2 of the list above (build, `minor_choices`, `apply_voices` with the system Python, `finalize_rebuild`), then `rekey_detections.py` for `faces.json`, `cards.json` and `bg.json` (cards and bg carry ids that feed `speaker_families()`; without re-keying 29 lines got another card), `apply_detections.py`, **`transplant_metadata.py archive/backup/annotated_before_d1b`**, `viewer/tools/build_data.py`. No GPU run, nothing committed.

`transplant_metadata.py` (new, repeatable) puts the published `bg_picture bg_music se character character_image motion voice video talk_chara command position msg_text msg_character` and the detection fields of `_src` (`card*`, `bg_score`, `effect`, `data_*`, `se_heard`, `music`) back on every line present in both, matched by `(_src.video, _src.t)` (`server_pos` for the invisible lines), in `archive/rebuild/annotated` and then in `archive/scenario`. It exists because the published motion/character values come from runs the overlays no longer reproduce; retire it when a clean re-detection replaces them. It put back `character` 284, `motion` 260, `bg_picture` 7, `talk_chara` 12, `bg_music` 3, `command` 1 (the first apply, before the cards re-key, needed the same; the second only `bg_music` 3 and `command` 1).

Results:
- `check_structure.py archive/scenario`: 6,452 lines, hard errors 2 (+2 known missing), totals row identical to the scratch row above.
- Key-matched diff, backup vs new, 6,452 matching lines (annotated and scenario copies): only `voice` differs, on 1029/40 and 41 (the two lines that gain a voice). Zero differences in the other listed fields, so no extra exceptions to list.
- `build_data.py` ran (787 sections, 43 recordings). `node viewer/tools/run.mjs compare 1016:44-50` loaded the data and compared 7 lines: text 7/7, speaker 7/7, bubble 6/7 (the page logged two 404s for resources, not looked into).
- **1029/208**: the label is `フェルトに聞く` again, via `analysis/overrides/choice_labels.json` (key `video@t` of the first sighting) applied by `minor_choices.py`. A general rule "prefer the published label" is not possible in the build, which has no access to the published file; the override is the entry, no hand edit.
- **Fixpoint**: not complete. Re-running `apply_detections.py` on the published files changes 4 lines: 1004/31 `command` (stopbgm), 1029/33, 1029/150 and 1049/3 `bg_music`. They are merged reload lines whose `_src.copies` now include the removed copy's sightings, so the music detection decides differently. Everything else (all card, character, motion, bg, se) is a fixpoint. Until that is decided, re-run `transplant_metadata.py` after any `apply_detections.py`.
