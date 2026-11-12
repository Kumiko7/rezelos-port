# S0 (part 2): external sources for リゼロス story data

Searched with a bounded budget (about 45 searches/fetches). "Opened" means the page was fetched and read through the fetch tool (which returns a model-written summary of the page, not raw HTML, so numbers were not re-checked against the raw page except where noted). "Snippet" means only a search-result summary was seen. Nothing but page text was fetched.

## 1. Choice lists with stats: FOUND, good

**Source: Gamerch リゼロス攻略Wiki (live, all opened).** One page per episode, titled `【リゼロス】1章N話「…」の分岐条件と選択肢`. Each has a flowchart of sections, both option labels per choice, the stat gain per option, route destinations and challenge thresholds.

Chapter 1 index (opened): https://gamerch.com/re-zero-rezelos/184305. Episode pages (all `https://gamerch.com/re-zero-rezelos/entry/<id>`):

| Episode | id | Opened |
| --- | --- | --- |
| 1 | 184885 | yes |
| 2 | 184988 | yes |
| 3 | 185014 | yes |
| 4 | 185105 | yes |
| 5 | 186027 | yes |
| 6 | 185211 | yes (route sub-sections not extracted) |
| 7 前編 | 186030 | yes |
| 7 後編 | 186652 | yes |
| 8 | 186656 | yes |
| 9 | 185401 | yes |
| 10 | 186144 | yes |
| 11 | 186473 | yes |
| 12 | 186478 | yes |
| 13 | 186485 | yes |
| ヴィルヘルム 7 / 10 | 190509 / 190512 | yes |
| ラム 7 / 10 | 190483 / 190489 | yes |
| ユリウス 7 / 10 | 190513 / 190531 | yes |
| ミミ 7前 / 7後 / 10 | 190523 / 190528 / 190596 | yes |
| オットー IF 11/12/13 | 190609 / 190618 / 190622 | NOT opened |
| クルシュ IF 9–13 | 189527 / 189536 / 189542 / 189606 / 189611 | NOT opened |
| フェルト IF | none ("未実装" on the wiki) | n/a |

Other chapters (opened only the overview/one page each, so only a sample): 第2章 index 185359 (links to per-episode pages, e.g. 2章2話 entry/185207, 2章7話 187147, both opened and in the same format, stats given), 新章1 index 187395 and 監獄王IF 2話 190929. The wiki's pages exist for 第2章, 新章, and IF routes; coverage of 第3章 and 追憶郷 was not checked. Last-updated dates are 2020 for the chapter indexes.

Extract saved: `archive/external/choices_ch1.json` (182 choices, chapter 1 main + 本編別Ver, source URL per entry; Otto/Kurusu IF not included).

**Caveats on the stat data**
- Scale: stats are small integers (+5, +10, +20, −2 typical). The gain order used in our data is [知力, 勇気, ノリ, 魅力]; the wiki writes 知識 for 知力.
- The page layout lists labels and then stat lines. For some episodes (1–6, 7前, 11, 12, parts of others) the stat is explicitly attached to an option. For others (7後, 9, 10, 13, and most 本編別Ver) the extractor reports "inferred by order (left, right)", and in several places the page gives one stat line for two options (marked ambiguous, gain = null in the JSON). Episode 8 has gaps ("知識+40" listed once for two choices).
- Sometimes left/right order on the wiki is the reverse of ours (ラム 7 lists モノはある on the left). Match by label, not by position.
- Comments on pages dispute a few values (ラム route totals; 監獄王 totals).
- Negative values (−2, −5) are present on the wiki; our detection mostly lacks them.

### Verification against our data

Our scenario files (`archive/scenario/ch001_s*.json`, `branch_list[].gain_points`) versus the wiki:

| Choice (ours) | Wiki | Ours (s1014/1019/1021) | Result |
| --- | --- | --- | --- |
| 呼び止める / 期待する | 勇+10 / ノリ+10, 魅−2 | [0,0,0,0] / [0,0,10,0] | labels match; 呼び止める stat missed, −2 missed |
| 強気にいく / 調子に乗る | 勇+7 魅+3 / 知−2 ノリ+10 | [0,7,0,3] / [0,0,10,0] | 強気 match; 調子に乗る missing −2 |
| しどろもどろに / 言い訳を考える | 魅+10 / ノリ+5 魅+5 | [0,0,0,10] / [−10,−10,3,5] | しどろもどろ match; 言い訳 is garbage in ours |
| 猫でがっかり / 猫でいいかも | ノリ−2 / ノリ+10 | [0,0,0,0] / [0,0,10,0] | labels match; −2 missed |
| 感情で押す / 理屈で押す | 魅+10 / 知+10 | [0,0,0,10] / [10,0,0,0] | match |
| カネはない / モノはある (7前) | 勇+5 魅+5 / 勇+5 ノリ+5 | [0,5,0,5] / [0,0,0,0] | カネはない match; モノはある missed |

All 12 labels you listed are present, spelled exactly as ours, on the matching episode and with the same option pair. The same labels reappear in other routes with different stats; our other scenes check out too: s1028 (ラム 7) has モノはある [10,10,0,0] and カネはない [0,10,10,0], equal to the wiki's ラム 7 line; s1027 (ミミ 7前) has モノはある [0,0,2,2], equal to the wiki's ミミ value (カネはない 勇+5 missing in ours). So the wiki's order-inferred mapping is consistent in all checked cases.

Takeaway: the wiki is a valid second witness for labels and stat values, including the negative ones and the ones our detector misses. Where ours disagrees on a nonzero value, the wiki is probably right; where ours is all zero, the wiki fills it.

Recommendation: worth using. Use it as (a) a spelling oracle for choice labels, (b) a stat prior: if the detected gain disagrees with the wiki for the same label in the same episode, prefer the wiki after spot-checking one video example. Do not apply it blindly to the "inferred by order" and ambiguous entries.

Not found: Wayback copies were not needed (pages are live). GameWith, Altema, AppMedia, 神ゲー攻略, wikiwiki not searched deeply: searches returned Gamerch and 電撃オンライン only, so no second wiki was confirmed.

## 2. Route/branch conditions: FOUND, partial

Opened: https://gamerch.com/re-zero-rezelos/189100 ("IFルートの進み方と開放条件まとめ", last updated 2020/10/13, partly outdated). Three unlock mechanisms:
1. A key ("開放の鍵") earned in a scenario of the same chapter unlocks a locked option in the scenario just before the IF branch (keys unlock the choice, not the scenario).
2. Meeting a stat threshold in the preceding scenario (the choice is selectable only with the points).
3. A key from an event reward.

Stat thresholds listed (page 189100 plus episode pages):
- IF オットー: 本編 第10話, 魅力 40 or more (confirmed on the 10話 page: section 足止め selectable at 魅力40以上).
- IF ラインハルト (第2章): 第7話, ノリ 75 or more (confirmed on 2章7話 page, option 金！ needs ノリ75).
- IF 監獄王 (新章1): 第1話, 勇気 15 or more.
- 監獄王 IF 2話: 俺の出所 needs 勇気 110 (page 190929, opened).
- IF クルシュ: key from the エルザ討伐 event, and 本編 第8話 option 助けを願う (the 8話 page calls it unimplemented/unselectable).
- IF フェルト: 本編 第7話後編 option 理由は言わない, unimplemented.
- 本編別Ver routes (ラム/ヴィルヘルム/ユリウス/ミミ): from 第6話 and 第9話 via keys that come from earlier episodes: ラム 'key from 第1話', ヴィルヘルム 'key from 第3話', ユリウス 'key from 第4話', ミミ 'key from 第4話' (6話 page); on 9話 the Ver 7 keys.
- Challenge thresholds (clear with N points) are separate and also listed per episode.

Open question the sources do not settle: whether the threshold is the running total in the current scenario or the total of the episode up to that point (the pages say "in the preceding scenario"). The 40/75/110 values fit "points gained so far in this scenario", but this is not verified. The junction mechanism in our data should be compared with these three numbers first (魅力40 at 第10話, ノリ75 at 2章7話, 勇気110/15).

Recommendation: use as the reference for what the junction conditions should be; it gives concrete numbers to test the data against.

## 3. Fan transcripts of story text: NOT FOUND

Searched Japanese terms for 全文/書き起こし/テキスト for chapter 1. Results were news pages (Game Watch image galleries of the IF stories, 電撃オンライン articles) and the Syosetu web novel (original story, different text, not the game script). No blog, note.com or wiki transcript of the game's chapter 1 dialogue was found. Gamerch pages carry choices and stats, not dialogue. Game Watch image galleries (e.g. the 第1章 フェルトIFストーリー gallery, 29 screenshots) exist but were not opened and would be only a few screens. Nothing usable as a second text witness.

## 4. Other recordings, datamines: little

- YouTube (snippets from one extended search; the pages themselves could not be read through the fetch tool, so channel and coverage are UNVERIFIED): official videos with titles 『Re:ゼロから始める異世界生活 Lost in Memories』（リゼロス）新章1 本編（前編）https://www.youtube.com/watch?v=PKUt12F35wU, 新章1 本編（後編）https://www.youtube.com/watch?v=MRnFOoyLH_A, 新章1 本編：オットーver. https://www.youtube.com/watch?v=K5hDWqxZ1sM, 新章1 IFルート：監獄王 https://www.youtube.com/watch?v=jnZk3vdX6M8, 新章1 IFルート：ラインハルト https://www.youtube.com/watch?v=yU8P6nBAsEs, 本編別Ver.ラムルート プレイ動画 https://www.youtube.com/watch?v=VHfjvknvZYM, 追憶郷シナリオ 本編 第一～二節 https://www.youtube.com/watch?v=xdA6Ef3Dxc8, 新章ダイジェスト https://www.youtube.com/watch?v=7DiWBMY0-BY. Probably the official channel's promo/playthrough uploads. Only the ラムルート one is chapter 1; it is a single route and, being a promotional upload, likely partial. Resolution, voices and whether they are complete are unknown.
- No full 第1章 第1話 or ヴィルヘルムVer. 第7話 recording from another channel was found. No niconico or bilibili results appeared.
- Datamines, private servers, raw scenario JSON: nothing found (searches for GitHub/datamine returned only news and Wikipedia pages). The Chinese fan wiki (rezero.fandom.com/zh, snippet only) has just an overview.

Recommendation: do not spend more time here. If another full recording is needed, check the official channel's playlist manually.

## Summary

| Item | Result | Worth using |
| --- | --- | --- |
| Choice lists + stats | Gamerch per-episode pages, chapter 1 complete (IF オットー/クルシュ pages not read), other chapters exist | Yes: labels and stat priors |
| Route conditions | One Gamerch page, stat thresholds for a few IF routes | Yes: test our junction data against 40/75/110 |
| Fan transcripts | Nothing | n/a |
| Other recordings / datamines | Only official promo-style videos (unverified) | No |
