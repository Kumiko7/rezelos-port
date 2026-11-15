# Client specification: how the Re:Zero LiM client consumes story scenario data

Source: `libil2cpp.so` of `apk/re-zero-lost-in-memories-1-19-7.apk` (arm64), decompiled with Ghidra 11.4.3 (see "Tooling"). Every claim names the function (IL2CPP name, RVA) and where to look. RVAs are `libil2cpp.so` addresses; `analysis/decomp/<Class>.c` holds the pseudo-C (git-ignored, regenerate with the commands below), `tools/ghidra_work/traces/` holds call/string skeletons.

Confidence tags: **C** = confirmed in code (read directly); **I** = inferred (from offsets, names, call structure, or a partly garbled decompile); **U** = unknown (not read from code). Anything not read from code is also in the open questions at the end.

Class names: `Stella.Scenes.ADV2.*` unless noted. `analysis/decomp/Stella.Scenes.ADV2.<X>.c` = class `<X>`.

## 0. Tooling and how reliable the decompile is

- Ghidra 11.4.3 does not start on JDK 24 (Felix/OSGi NPE). It runs on the JBR 21 shipped with Android Studio (`JAVA_HOME` is set inside `tools/ghidra_work/run.sh` only).
- Pipeline (`tools/ghidra_work/`): `run.sh label` (once; creates a function at every `script.json` method, labels methods, string slots `STR_<addr>_...`, metadata `META_/MM_`; project in `proj/`), `run.sh decomp <class-prefix[,..]> [hexRVA,..] [timeoutSec]` (pseudo-C into `analysis/decomp/`, then `merge.py` folds the `*.part_*.c` files into one `<class>.c`), `run.sh trace <outfile> <hexRVA,..>` + `tr.sh <Class> <name>` (skeleton of calls, string literals, immediates; works on switch-heavy functions), `run.sh dis <out> <addr> <n>` and `run.sh dis <out> tbl <base> <n>` (raw disassembly, jump tables), `run.sh xref <out> <hexRVA,..>` (callers). Helpers: `show.py`, `fields.py` (serialised-field lists from dump.cs), `str.py` (string slot -> value), `rvas.py`, `consts.py`, `failed.py`.
- Re-run for another class (one command): `tools/ghidra_work/run.sh decomp Stella.Scenes.ADV2.Foo "" 240 && .venv/Scripts/python.exe -I -X utf8 tools/ghidra_work/merge.py`.
- Decompile quality: IL2CPP tail jumps make Ghidra pull neighbouring/outlined code into functions, so many decompiles are 5-100x too long and contain unrelated code (shared multicast-invoke and string helpers). The first lines of a function are real; read with the `trace` tool when in doubt. State machines (`Director.*_Init`) are jump-table switches the decompiler cannot show cleanly; those were read from disassembly (marked below). 43 functions in `analysis/decomp/` timed out or exceeded the response buffer (`failed.py` lists them); the important ones (`CommandUtil.ExecCommand`, `Wipe`, `PlayFX`) were re-run with long timeouts and read from the merged output.
- Not decompiled in `analysis/decomp/` because the part files were overwritten by a tooling slip (traces/disassembly were used instead): about 150 `ADVPlayer` methods, `Director` bodies, 27 `CommandUtil` methods. Re-run the one-liner above to regenerate.

## 1. Command grammar

### 1.1 Tokenisation (C)

`CommandUtil.ExecCommand(string command, Action callback, int start_idx)` (RVA 0x1706370; decomp `CommandUtil.c`, merged from `CommandUtil.part_1706370`):

1. empty/null string: nothing runs, callback fires.
2. `command.ToLower()`, then `Replace("<br>", "\n")`, then `Replace("\"", "")` (every double quote is deleted), then `Split('\n')`. So one `command[i]` string can hold several commands separated by `<br>` (or a literal newline). Stored in `CommandUtil+0x10`; the index (`+0x18`) starts at `start_idx`.
3. Each line is `Split(',')`. `args[0]` is the command name, compared by string hash and `op_Equality` against the constants. There is **no trim** of `args[0]`: `"wait, 500"` works for the argument (it is trimmed later) but `" wait,500"` would not match. Arguments are trimmed individually where parsed.
4. Everything is **lower-cased**, so every asset name referenced from a command is looked up in lower case (matches the lower-case file names in the bundle).
5. Commands run one after another: when a handler calls its callback, `ExecNextCommand` (0x1708b70) advances `+0x18` and runs the next line; after the last, the outer callback runs (I; from `<>c__DisplayClass38_0.<ExecCommand>b__0` 0x1709754 jumping back into `ExecCommand`).
6. Helpers using the same format: `GetTargetCommnad(command, key)` (0x1706024) returns the first line that contains `key`; `ScenarioUtil.HasCommand(scenario, name, idx)` (0x170e1fc), `ScenarioUtil.GetTargetCommand` (0x1718418) scan `command[]` the same way.

Preload (`ADVAssetsLoader.<LoadCommandCoroutine>d__32.MoveNext` 0x1247bd4, `GetAssetName` 0x1246cf4, `HasAsset` 0x1246e40) (C): when a line is prepared and `command.Length >= 3`, each `command[i]` is lower-cased, split on `<br>`, and every line whose name token contains `wipe`, `playfx` or `profileset` (substring test, so also `wipein`, `wipeout`, `playfxstate`) is preloaded: asset name = `args[1]` with quotes removed; the loader tries `<name>.prefab`, else `<name>.png`, else `CLUT_<name>.asset` (existing asset wins in that order).

### 1.2 Commands

`args` = comma-split tokens, `args[0]` the name. Callback column: does the next command / the line wait?

| Command | Syntax accepted | Behaviour | Blocks | Source | Conf |
| --- | --- | --- | --- | --- | --- |
| `wait` | `wait,<ms>` | `Convert.ToInt32(args[1].Trim('"'))` milliseconds, run as `Context.wait(ms/1000f)`; if `ADVPlayer.IsSpeedMode` (+0x99) the wait is skipped and the callback fires at once; fewer than 2 tokens: callback at once | yes (timed) | `CommandUtil.Wait` 0x1706a20 | C |
| `tap` | `tap` | `ADVPlayer.CardWaitUserTap()` then the callback is stored as the ScriptManager return callback (+0x78, flag +0x80=1): the sequence continues when the user taps the card. Without an `ADVPlayer` (tutorial) a `Tutorial2` wall with a click callback is used | yes (until tap) | `Tap` 0x1706c4c | C (flow), I (tutorial branch) |
| `se` | `se,<cue>` or `se,<cue>,loop` | `SetupSE(args[1])`, callback immediately. See 8 | no | `PlaySE` 0x1706e44, `SetupSE` 0x17088ac | C |
| `stopse` | `stopse` / `stopse,<cue>` | stops the named cue (`Sound.StopSound`, removes it from `mSECueList` `+0x20`); with no cue `StopAllSE` (0x1708ab4: `Player.StopSE(-1)`, clears channel cue names and the list) | no | `StopSE` 0x1706ee8 | I |
| `stopbgm` | `stopbgm` | if `args.Length > 0`: `Sound.Player.StopBGM(1.0f, ...)`: fade **1.0** (float immediate 0x3f800000); callback immediately | no | `StopBGM` 0x1706e94 | C |
| `wipeout` / `wipein` | `wipeout,<prefab>,<texture>,<n>` / `wipein,...` (arguments optional) | `Wipe(is_wipeout, args, cb)`. `args[1]` -> `wipe_prefab` (+0x28), `args[2]` -> `wipe_asset` (+0x30); empty values fall back to the values stored by the previous wipe (so `wipein` reuses what `wipeout` set); texture file = `<args[2]>.png`; default texture `fade_color_black.png` (`WIPE_OUT_DEFAULT`); `args[3]` (when 4+ tokens) = `Convert.ToInt32` -> float stored in the wipe request (+0x1c; unit not shown: U). If `args[1] == "wipe_adv_effect"` the prefab is `Resources.Load("Prefabs/Transition/" + args[1])`, instantiated under `/s_adv_assets/CardViewSpace` and played through `WipeMediator.Play`. Otherwise `WipeAPI.Play/Load` with `<prefab>.prefab`, data {texture, float arg3, is_wipeout flag} and a sort order constant 0x7d1 (2001, wipe) or -2 (wipein variant). `off` as args[1] clears the wipe (compares with `"off"`). Real client (tutorial-mode ADV on the local server, lib_b06/lib_b07, 2026-11-15): no wipe variant drew anything. Tested: default, the five fade_color textures, durations 250/1000/3000, `adv_ef_flower_wipe`, `wipe_adv_effect`, `wipeout` alone, and the same with a background change (which cross-fades as without a wipe). Lines kept their normal timing. The recordings do show mid-scene sweep wipes (D4, `docs/notes/d4-junction-wipes.md`), so the wipe layer is probably not set up when the ADV player opens from the tutorial path (U) | yes (callback on completion) | `Wipe` 0x17070a8, decompile `CommandUtil.part_1706370.c` | I for argument roles and the `off` branch, C for the strings |
| `cardout` | `cardout` | if `ADVPlayer.IsSkipInOutEffect` callback at once; else `ADVPlayer.CardOut()` (0x124f4ec) and the callback becomes the ScriptManager return callback: waits for the card-out animation | yes | `CardOut` 0x1707658 | C |
| `playfx` | `playfx,<prefab>[,<a>,<b>,<c>]` | `args[1]` (quotes removed, trimmed) is the effect name. Prefab path `<name>.prefab` via `AssetBundleLoader.LoadAssetSafety`; names containing `lensflare` are instantiated under `/s_adv_assets/CardViewSpace`; names containing `adv_cutin_item` set a cut-in flag. Up to three optional `Int32.Parse` arguments (`args[2..4]`, guarded by length) go into a Vector3 stored with the request (+0x20..0x28): offset x,y,z in UI units (order I). Effect objects are instantiated by `InstantiateAdvEffectObject(s)`: in `/s_adv_assets/CardViewSpace` (behind characters) or `/Context/SgnfwuGUIManager/adv_in_game_ui/Canvas(Back)` with sorting layer `FRONT`, scaled by `lossyScale`, particle scaling mode and max particle size adjusted | callback after load (I) | `PlayFX` 0x1707a74, `InstantiateAdvEffectObject(s)` 0x1708e14 / 0x1708fbc | C (strings, paths), I (arg roles) |
| `playfxstate` | `playfxstate,<fx-object>,<state>` | `args[1]`, `args[2]` trimmed of quotes; looks up the instantiated effect object (`GetAdvEffectObject`: `/s_adv_assets/CardViewSpace/<name>`, or under `Canvas(Back)`) and `PlayAnimFXState`: `Animator.SetTrigger`/state with `Int32.Parse` of the state when numeric; adds a `CardOutDestroy` component so it is destroyed on card out; `ADVPlayer.IsDestroyEffectState(name)` decides whether the object is destroyed (`Object.Destroy`) instead; falls back to loading `<name>.prefab` if the object does not exist. Real client (S4 `lib_test`, 2026-11-15): on `adv_ef_black_fog` the states `0`, `1`, `2` each make the fog denser; a state *name* (`ADV_ef_black_fog_b`) removed the fog and the line's command chain never finished (the client hung): state arguments must be numeric | callback after the animation call (I) | `PlayFxState` 0x1707db0, `PlayAnimFXState` 0x1708c9c, `ADVPlayer.IsDestroyEffectState` 0x12506dc | I |
| `quake` | `quake,<mode>[,<S|M|L>[,<H|V>]]` with `<mode>` one of `cardquake`, `cardquakemiddle`, `cardquakeloopon`, `cardquakeloopoff` | `Quake` (0x1708448): finds the `CardQuakeController` component at `/Context/SgnfwuGUIManager/adv_in_game_ui/Canvas(Card)/CardPos/CardTop`; q[0]=`args[1]` mode, q[1]=`args[2]` scale (`Enum.Parse`, `S/M/L`, ignore-case; default **M** from `GetDefaultScale` 0x17096cc), q[2]=`args[3]` direction (`H/V`; default from `GetDefaultDirection` 0x1709670: **V** if the mode is `cardquakemiddle`, else **H**). Plays trigger `normal` (`cardquake`), `middle` (`cardquakemiddle`), `loop_in` (`cardquakeloopon`), `loop_out` (`cardquakeloopoff`) via `CardQuakeController.PlayQuake(key, direction, scale)`. `cardquake*` are **not** top-level commands; only `quake` is. See 7 for amplitude | no (callback at once) | `ExecCommand` hash switch; `Quake`; `GetQuakeDirection` 0x1709408; `GetQuakeScale` 0x1709540 | C for structure and trigger names; I for which token is scale vs direction (read from array offsets 0x28/0x30) |
| `profileset` | `profileset,<name>` or `profileset,off` | `SetPPS` (0x17082c4): `name = args[1]`; unless `off`, PPS name = `pps_profile_<name>` (prefix added if missing) and CLUT name = `CLUT_<name>` (prefix added if missing); calls `ADVPlayer.SetPPS(path)` then `ADVPlayer.SetCLUT(path)` (0x124f248; needs `<path>.asset` to exist, otherwise the callback gets `false`). `UIController.SetPPSProfile` (0x168bcd4) loads `<path>.prefab` if it exists, else `<path>.asset`, else `PPS_Profile_default.asset`. `off` therefore ends on the default profile (I). Real client (lib_b07, 2026-11-15): after `profileset,sepia`, `profileset,off` left the picture sepia through the following cases. The profile case now ends with `profileset,default`, so this reading is not settled. Also executed implicitly at line start (see 6) | waits for the asset load | `SetPPS`, `ADVPlayer.SetPPSProfile` 0x124e558 | C / I |
| `lensflare` | `lensflare,<name>` / `lensflare,off` | `args[1]` trimmed of quotes; `off` -> callback; else `LoadAssetSafety("<name>.prefab")` then instantiate (callback b__0). Asset in the bundle: `lensflare01.prefab` | waits for load | `LensFlare` 0x1707814 | C (load), I (instantiation target) |
| `setjunction` | `setjunction` | `ADVPlayer.SetJunction` (0x1250534) -> `UIController.SetJunction(bool)` (0x1689738) -> `View.SetJunction` (0x1689754) -> `BranchTelop.Disp` (0x1254854): shows the branch-occurred telop (分岐発生). No arguments are read; then the callback | no (I) | `CommandUtil.SetJunction` 0x17079c0 | C for the chain, I for "non-blocking" |

Names without a handler in `ExecCommand`: what the chain does with an unknown name is not established (U). Names that other code looks for inside `command[]`: `ghost` / `silhouette` (`ScenarioUtil.HasSpCLUT` 0x1717d2c), `loop` as a second `se` token, `cardquakeloopon/off` (`ScenarioUtil.SetScriptParamater` 0x1717e50). `ghost` and `silhouette` have no handler in `ExecCommand`; they act through `HasSpCLUT` (special lighting) (I).

Movie commands `Subtitle`, `Interval` (`UIController.MOVIE_CMD_SUBTITLE`, `AdventureVideoCommand`) belong to movie data, not to `command[]`; not read here (U).

Example strings (grammar as the code accepts it): `wait,500`; `se,se_adv_door,loop`; `stopse,se_adv_door`; `stopbgm`; `wipeout,adv_ef_flower_wipe,fade_color_black,1000<br>wipein`; `playfx,adv_ef_slash01,0,0,0`; `playfxstate,adv_ef_smoke01,1`; `quake,cardquake,M,H`; `quake,cardquakeloopon,L,V<br>quake,cardquakeloopoff`; `profileset,evening` (assets `pps_profile_evening`, `clut_evening`... see U-list: the CLUT name derived from the profile name is unusual); `lensflare,lensflare01`; `cardout`; `tap`; `setjunction`.

## 2. The three command slots (C; from disassembly of `Director`)

`Director` (0x17117cc..0x1712a2c) is the per-line state machine; `Director.ExecCommand(idx, cb)` (0x1711db8) runs `CurrentScenario.command[Clamp(idx)]` through `CommandUtil.ExecCommand`. Phases `Init Main End Title Card Movie Battle Tutorial`; each `*_Init` switches on `mProcStep` (+0x20) with a jump table.

| Slot | When (Card phase unless noted) | Source |
| --- | --- | --- |
| line setup (not a slot) | `ADVPlayer.SendScenarioID` (0x124d4c4) -> `UpdateCurrentScenario` -> `SetBG` (0x124d698) -> `InitScenario` (0x124d7b0): `SetupBGM(bg_music)`, `SetupSE(se)` (not for title lines), card image mode, anime view, `UIController.SetLive2DChara(scenario)`, UI show/hide, `StackLog` | I (call order read from the trace) |
| `command[0]` | `Main_Init` step 1 (0x1711bd8), before the card exists: runs after the BG/BGM/SE/characters of the new line are set and before the phase switch | C |
| (card) | `Card_Init` (0x171227c; table 0x22dc77c) step 0: if `ScenarioUtil.GetImageAssetName` non-empty, `ADVPlayer.CardSetImage` then wait; step 1: `ADVPlayer.CardIn` | C |
| `command[1]` | `Card_Init` step 2: after the card has come in, before the text | C |
| text | step 3: `ADVPlayer.SetTextPanel` (text, voice start via `UIController.ShowTextPanel`: `IsFullVoice` ? `PlayFullVoice` : `PlayNormalVoice`) | C |
| `command[2]` | step 4: after the text panel is set (text is typing / shown), before waiting for the user | C |
| wait for user | step 5: `StartUserOperation` (tap / drop / auto timer / choice) | C |
| leaving | step 6: `ChangePhase` back to Main for the next line (`PlayNextPage` 0x1712124). No command runs on leaving | C |

Several commands can share a slot (1.1: `<br>`-separated, run sequentially, a blocking one such as `wait`/`tap`/`cardout`/`wipe*` holds the rest and the whole phase). The same applies to `Title_Init` (0x171212c: `SetTitle`, wait, `ExecCommand(2)`) and `Movie_Init` (0x1712720: `CardIn`, `ExecCommand(1)`, `SetTextPanel`, `CardSetMovie`). Phase for a line is chosen in `Main_Init` step 2 from `scenario_type` (jump table 0x22dc750): 0 -> Title, 1 and 2 -> Card, 3 -> Movie, 4 -> Battle, 5 -> Tutorial, above 5 -> Card (C). `End_Init` (0x1711f50): `GetNextTransition`, label `FINISH` -> `ADVFinish`, `FAILD`/`FAILED` -> `ADVFailure`, else `FinishedScene` -> next scene/section (C).

Implicit command execution at line setup (not through `Director`): `ADVPlayer.SetPPSProfile` (0x124e558) scans `command[]` of the line for `profileset` and runs `ProfileSet,<name>` (C); `SetLoopSE` (0x124e1b8) re-issues `se` commands that contain `loop` (I); `SetScriptParamater` (0x1717e50) passes `cardquakeloop*`, `stopbgm`+`loop`, `profileset` into the ScriptManager script parameters (I).

## 3. `ScenarioData` fields (offsets from dump.cs)

| Field (offset) | Parsing and effect | Source | Conf |
| --- | --- | --- | --- |
| `scenario_type` (0x20) | Selects the phase (section 2): 0 title, 1/2 normal card, 3 movie, 4 battle, 5 tutorial. `IsTitleType` ==0 (0x170f6c0), `IsBattleType` ==4 (0x1717388), `IsTutorialType` ==5 (0x1717374); `IsStackLog` (0x1717b90): a line is logged only when it has text and type is not 0 or 4. Server data seen: 1 (normal) and 4 only | `Director.Main_Init`, `ScenarioUtil` | C |
| `battle_stage_id` (0x28) | not read by the ADV classes decompiled; presumably passed to the battle scene by `ADVPlayer.ChangeSceneBattle` (0x1250954) for type 4 | | U/I |
| `is_root` (0x30) | no reader found in the ADV classes. `ADVPlayer.IsRootScene` (0x1250dbc) reads a flag (+0x44 == 1) of the **scene** record (`ADVUtil.GetSceneBase`), not of `ScenarioData` | | U |
| `position` (0x38) | no reader found in the decompiled classes (empty in all server data). Character placement comes from the `character` entries (below) | | U |
| `bg_picture` (0x40) | `ScenarioUtil.GetBgName/GetBgAssetName` (0x1718c84, 0x17177b0): path normalised (`NormalizeBGPath` 0x17175e4); a `Still,` prefix marks still images (`IsStill` 0x171756c, `IsBgBlack` 0x1717728 for `adv_bg001_black`). `UIController.SetBG` (0x16895e4): `<bg>.prefab` if it exists (`SetBGPrefabCoroutine`, animated BG), else `<bg>.png` (`SetBGCoroutine`); `IsPanBG` (`pan_up`/`pan_down` names) and `IsAdjustBGScale` adjust scale. After the texture loads, a CLUT is loaded (6) | | C (paths), I (still handling) |
| `bg_music` (0x48) | `SetupBGM` (0x17087e0): if the string contains `stopbgm` it is executed as a command (`ExecCommand`), otherwise `Sound.Player.PlayBGM(...)`. Fade/crossfade and same-track handling live in `Sound.Player.PlayBGM` (not read) | `InitScenario` | C / U |
| `se` (0x50) | `SetupSE` (0x17088ac): contains `stopse` -> executed as a command; else trimmed, quotes removed, `loop` anywhere -> looping SE registered in `mSECueList`/channel cue names; `Sound.Player.PlaySE(name, -1)` | | C |
| `character` (0x58) | `ADVUtil.SetLive2D(_pathList=character, _motion=motion, cb)` (0x1dee348): lower-case, `<br>` -> newline, **Split('\n')** = up to 4 characters. Each entry `SplitLive2DParam` (0x1ded6f0: `Regex.Split(entry, "\s*:\s*")`): `name[:p1[:p2[:p3[:p4[:p5]]]]]`; `GetLive2DName` (0x1ded76c) strips spaces and any path before `//`, maps `live2d_ac` -> `live2d/ac_`; the character object is `Chara<name>` placed on `/s_adv_assets/CardViewSpace/UI_CharaPosition/Pos<N>` (N from the first numeric parameter, `Int32.Parse`). `p2..p4` go through `ADVUtil.ParseVector3` (0x1deeab8: three comma floats, i.e. offset/scale/rotation vectors, roles I); the last (`p5`) is `Single.TryParse` -> shader parameter `intensity`. A keyword `always` is compared in the same function (meaning U). Motion is started by `Live2D.Util.Play` | | C for splitting and object paths, I for parameter roles |
| empty `character` | `View.ShowLive2D` (0x1689268): `!HasLive2DChara` or `IsMovie` -> `ADVUtil.HideAllLive2D` = **all characters are hidden**; it does not keep the previous ones. Non-empty: `SwitchLive2D` (0x1dee8f8) hides every Live2D object whose name is **not** in the new list, keeps the ones that are (so a character present in consecutive lines is not reloaded) | | C |
| `character_image` (0x60) | `IsImage` (0x1717940) = non-empty; `GetImageAssetName` (0x1712440, timed out, U) gives the card image asset; `Card_Init` step 0 calls `CardSetImage` only when it is non-empty. `IsAnimeAsset` (0x17178a0): video non-empty (and not `dive01_`) or image non-empty -> anime view | | C (use) / U (name rule) |
| `motion` (0x68) | second argument of `SetLive2D`; newline list matched to `character` entries by position. The `_w` loop suffix is not handled in the ADV classes (it is in `Live2D.Util.Play`, not read) | | I / U |
| `voice` (0x70) | `ShowTextPanel`: `IsFullVoice` (0x1717dd0: voice contains `advs_`) -> `PlayFullVoice`; else `PlayNormalVoice` (0x1688c80) = `ADVUtil.PlayVoiceFromScript` (0x1dedb78: split `,`, `GetCueSheetName` 0x1dedc74 = `vo_adv`+..., `PlayVoiceSafety` 0x1deddbc: loads the cue sheet if needed, `Sound.Player.PlayVoice`) and, if the line has characters, `ADVUtil.PlayLipMotion` | | C |
| `video` (0x78) | `IsMovie` (0x170b734) non-empty; `IsDoorMovie` contains `dive01_`; used as anime/movie asset by `CardSetMovie` (0x124efe4). Movie phase is chosen by `scenario_type` 3 | | C / I |
| `talk_chara` (0x80) | `ADVUtil.PlayLipMotion(scenario, ...)` (0x1ded324): lower-case, `<br>` -> newline, split; each entry `SplitLive2DParam` + `GetLive2DName`; entry `0` = nobody; otherwise the matching `Pos<N>` object gets `Live2D.Util.PlayLipMotion` with the serif text. So `talk_chara` selects who **talks** (lip-sync), not which card is shown | | C for use, I for the entry format |
| `msg_text` (0x88) | `HasText` (0x1717a24): non-empty and not `未設定`; `[Monster]` marks monster text (`IsMonsterText`) | | C |
| `msg_character` (0x90) | `IsSystemText` (0x1717aa0): `未設定` = system/no speaker | | I |
| `command[3]` (0x98) | sections 1, 2 | | C |
| `branch_list` (0xA0) | section 4 | | C |

How many characters are shown: up to the number of entries (observed lists of up to 4); positions are the `Pos<N>` anchors, not computed. When the card changes: `Card_Init` step 0 on every Card line that has a `character_image`; a line without an image keeps the previous card? (`IsSameNextImage/Chara/BG` getters at 0x124bd48/0x124bdc0/0x124be48 decide skipping re-initialisation; bodies not read: U).

## 4. `BranchData`

| Item | Finding | Source | Conf |
| --- | --- | --- | --- |
| selection index | `GetSelectedBranchData(scenario, SelectValue)` (0x17185c8): `SelectValue` 0 = left, 1 = right, 2 = none; value 2 maps to index 0; requires `branch_list.Length >= 2` else null | | C |
| `type` | not read in the classes decompiled (U) | | U |
| `quote_voice` | **no reader found** in `ADVChoice*`, `ADVPlayer`, `UIController`, `View` (only the line `voice` goes through `PlayVoiceFromScript`; choices only call `Sound.Player.PlaySE` with cue sheets `locked/skip/entry`) | traces `Choice.txt`, `UIController.txt` | C that these classes do not play it; U whether any other code does |
| `gain_points` order | dump table built in `ADVChoice.GetFaceIconNameTable` (0x124a9cc): rows `int`, `courage`, `nori`, `charm` = `gain_points[0..3]` (知力, 勇気, ノリ, 魅力) | | C |
| face sprite rule | `SetFaceIcon(is_selecting)` (0x12491f0) -> `GetSelectIconName` (0x124a0d8): take `gp = branch.gain_points`; `best = |gp[0]|`, `idx = 0`; for `i = 1..3`: if `|gp[i]| > best` (strictly greater) then `idx = i`; column = `up` if `gp[idx] >= 1`, else `down` (**zero gives `down`**, so an all-zero branch shows `int_down`); name = `ADV_SEL_subaru_` + `<stat>_<up/down>` + suffix: `_01` when `is_selecting` (the option being dragged/selected), otherwise `_02`, or `_03` when `mIsIFRoot` (+0x17a) is set. All three suffixed variants exist as `adv_sel_subaru_<stat>_<up/down>_0N.png` in the bundle. When `gain_points` is null: `ADV_SEL_subaru_int_up_02` (I: fallback path of the same function) | `analysis/decomp/Stella.Scenes.ADV2.ADVChoice.c`, `traces/Choice.txt` | C |

This confirms `docs/findings.md` for the stat/up-down naming and refines it: the dominant stat is the one with the largest absolute change (ties to the lowest index), and `_02` is the resting variant, `_01` the selecting variant, `_03` an IF-route variant.

## 5. `TransitionData`

- `ScenarioUtil.GetTransition(scenario, select)` (0x17174a0): `branch_list[select].transition_list[0]`. `GetNextScenarioID(branch)` (0x1718c38): `transition_list[0].next_scenario_id`. `ADVPlayer.GetNextTransition` (0x124de90): `LastSelectValue` -> `GetSkippedScenario` / `GetTransition` -> `CurrentTransition` (C).
- `next_scenario_label`: `FINISH` ends the ADV (`IsFinishLabel` 0x171739c, `ADVFinish` 0x125072c), `FAILD`/`FAILED` = failure (`IsFailedLabel` 0x171740c, `ADVFailure` 0x12508fc) (C). Other labels are not interpreted in the decompiled classes (U).
- `next_scenario_id`: `GetTransitionTargetScenario` (0x17188b0) finds the target line in the section's list (C). `next_section_id`, `next_scene_id`: consumed by `Control`/`ChangeSceneADVInterval` (0x1250b18) and the scene-progress request (`RequestScenarioData` 0x124ea4c); semantics not decoded (U).
- `setjunction` has no relation to the transition data: it only shows the branch-occurred telop (`BranchTelop.Disp`), triggered by the command (section 1). Which lines carry it is data, not code.

## 6. Lighting and post-processing

- CLUT / lighting: after a background texture loads (`UIController.<>c__DisplayClass89_0.<SetBGCoroutine>b_0` 0x168ea60, and the prefab path 88_0 `b_1`) the client builds `"clut_" + <bg asset name> + ".asset"` and calls `UIController.LoadCLUT` (0x168b910: `IsExist` then `LoadAssetSafety`); the code is guarded by a `still` check (`IndexOf("still")`, polarity I: stills get no CLUT). `ADVPlayer.SetCLUT(path)` (0x124f248) is the same loader reached from `profileset`. The loaded `ADVLightingScriptableObject` goes through `ColorShiftSetter.SetLightingSetting` (0x1de84ec). `ColorShiftSetter.GetBackgroundLightingInfoName` (0x1de8298) builds `"CULT"`+name+`.asset` (a typo; most likely dead code; I). `mBgScriptStore` (ADVPlayer +0x68) was not traced (U).
- `profileset` (section 1) selects `pps_profile_<name>` (+ `CLUT_<name>`); `ADVPlayer.SetPPSProfile` runs it from the line's `command[]` at line setup; default `PPS_Profile_default` (`UIController.PPS_PROFILE_DEFAULT`).
- `ColorShiftSetter.Repaint` (0x1de8728), called from `SetLightingSetting`: `Shader.SetGlobalFloat` **`_ViewportScale = 1.0`, `_ViewportOffset = 0.0`, `_ViewportScaleY = 1.0`, `_ViewportOffsetY = 0.0`** (constants in code; the ColorShiftSetter writes no other values). Also: `GlobalFade` = `m_fade` (+0x70), `GlobalOffset` = `m_fadeOffset` (+0x74), `GlobalColorScale` = `m_colorScale` (+0x78), `GlobalScale` = `m_scale` (+0x7c); `GlobalColor` / `GlobalFadeColor` = `m_color` (+0x50) / `m_fadeColor` (+0x60), swapped when `m_reverse` (+0x80); `GlobalBlendColor` = `m_blendColor` (+0x40); ghost (+0x81) / shadow (+0x82) toggles; the LUT texture is a global texture with a parameter vector `(1/width, 1/height, height-1, 0)` (the LUT is a 2-D strip). `SetLightingSetting` copies these from the lighting asset: fade `+0x20`, fadeOffset `+0x28`, colorScale `+0x24`, color `+0x3c`, fadeColor `+0x4c`, scale `+0x5c`, reverse `+0x60`, blend `+0x2c`, ghost `+0x62`, shadow `+0x63`, LUT `+0x18`. `SetDefault` (0x1de837c) resets fade=1, offset=0, colorScale=1, scale=1. (C for Repaint values; copy offsets I)
  - **Contradiction with `docs/findings.md`**: findings fit `_ViewportScaleY/OffsetY` to (0.7, 0) etc. The code sets the globals to the identity (1, 0) and no other writer was found in the classes read; the fitted values are probably compensating for something else (an unported shader or colour-space step). Note a card or shader may still apply its own viewport at draw time (U). `DearFadeInOut` (dump.cs ~305585) holds static `_ViewportScale/ScaleY/Offset/OffsetY` property IDs and was not decompiled: it is the likely second writer and should be read first (U).

## 7. Timing and constants

Constants in code:

| Constant | Value | Source |
| --- | --- | --- |
| `wait` command unit | milliseconds (`Convert.ToInt32` / 1000f), skipped in speed mode | `Wait` 0x1706a20 |
| `stopbgm` fade | 1.0 s | `StopBGM` 0x1706e94 |
| Auto-mode wait | `ADVPlayer.GetWaitTimeAutoMode` (0x124cf1c): `base = ADVUtil.CalcWaitTimeAutoMode(scenario)` (0x1ded1f8; about 0.1 s x serif character count, adjusted by the text-speed option; remaining terms not decoded, I); not full voice: `base <= 0 ? 2*margin : base + margin`; full voice (`voice` contains `advs_`): `margin` only | C structure, I for `base` |
| Speed mode | `GetTimeScale` (0x124cedc) = `mSpeedModeTimeScale` (+0x1c) while `IsSpeedMode` and not selecting a card, else 1; `UpdateTimeScale` (0x124c8fc) writes it to `TimeScaleManager` and `Time.timeScale` | C |
| `CardBehaviour` defaults (ctor 0x12577c4; only non-serialised fields keep them) | `mCardAlphaSpeed` 15.0, `mDropEndLine` -400.0, `mGoToCenterSpeed` 10.0, `mSelectRecogniizeX` 60.0, `mFallSpeed` 5.0; `mCanDrop` true, `mIsDriveSelf` true. The public fields `MaskWidth` (1920), `AnchorPosY` (-160), `mDragLimit` (80) are set here too but are serialised, so the prefab value wins. Card animation names: `CardInit`, `CardTouch`, `CardTouchCinema` | C |
| Fade coroutine | `View.<FadeCoroutine>d__143.MoveNext` (0x1693c54) uses 0.25 s and 1.0; `TextPanel.<CalcTextInfoCoroutine>d__36.MoveNext` (0x1687198) 0.25; `Control.OnClickSkip/OnSkip` (0x170e9b0, 0x170ed2c) 0.2; `Control.OnClickHideUI` (0x170e5a0) 0.5 (purposes I) | `consts.py` |
| Wipe sort order | 2001 / -2 | `Wipe` |

Not in code (animator clips, prefab fields): card in/out, press/release/decide animations of `ADVChoice`/`ADVHandle`/`ADVSlider`, card fall and dissolve curves (animator-driven; the code sets parameters and calls `Play`).

`[SerializeField]` / serialised values to read from prefabs (`viewer/tools/prefab_dump.py`); do not guess:

- `ADVPlayer`: `mSpeedModeTimeScale` (0x1c), `mTextSpeedMiddle` (0x20), `mTextSpeedHigh` (0x24), `mWaitTalkingMargin` (0x28), `mSlideSpeedMax` (0x2c).
- `CardBehaviour`: `TouchParam` (0x1c), `QuakeParam` (0x20), `MaskWidth`, `AnchorPosY`, `mDragLimit`.
- `CardQuakeController`: `SmallScale` (0x18), `MiddleScale` (0x1c), `LargeScale` (0x20), `MagnitudeH` (0x24), `MagnitudeV` (0x28), plus the animator that drives `QuakeParam`/`QuakeParamSub`.
- `CardScaler`: `min`, `max`; `CardUVSetter`: `setRatio`, `wh`, `v`; `CardViewSpaceBase/BG`: `dispScale`.
- `ColorShiftSetter`: `m_fade`, `m_fadeOffset`, `m_colorScale`, `m_scale`, colours, `m_default`, `lookupTable(2)` (and the whole `clut_<bg>.asset` files).
- Quake amplitude: `CardQuakeController.LateUpdate` (0x1257c1c) offsets `mImg` and `mImgBack` `anchoredPosition` by, for direction H: `(QuakeParam*MagnitudeH*scale, QuakeParamSub*MagnitudeV*scale)`; for V: `(QuakeParamSub*MagnitudeH*scale, QuakeParam*MagnitudeV*scale)`, `scale` = Small/Middle/Large for S/M/L (C). `PlayQuake` (0x12579b8) zeroes both params, stores direction/scale, enables the Animator, resets all triggers and fires the trigger named by the mode (I for the trigger call). Duration and shape are the animator clips (U).

## 8. Audio

- `bg_music`: `SetupBGM` at line setup (section 3). Same-track handling and crossfade: `Sound.Player.PlayBGM` not read (U). `stopbgm` command: fade 1.0 s.
- `se` field vs command: the field goes through `SetupSE` at line setup (before `command[0]`); `se,<cue>` inside `command[i]` goes through the same `SetupSE` at slot time. `loop` keeps the cue in `mSECueList` and `SetLoopSE` (0x124e1b8) re-issues loops at line setup; `stopse` removes one, no argument stops all (`StopAllSE`). The cue is played on cue sheet from `Sound.Player.GetCueSheetString` (cue `entry/locked/skip` for choice UI) (C for the flow, I for loop re-issue).
- Voice: started when the text panel is set (`command[1]` has run, `command[2]` not yet), not by a command. `SetLive2DChara` (0x16891e0) calls `HcaPlayer.Stop` at line setup, so the full-voice stream of the previous line is cut when the next line is set up (C); whether a normal (non-HCA) voice is cut when the line advances is not shown (`PlayVoiceSafety` has no explicit stop; U). Full-voice mode: `IsFullVoice` (voice contains `advs_`): `UIController.PlayFullVoice` + `ObserrveFullVoice` coroutine (0x16899d0) polling `ADVUtil.IsPlayingVoice` (sets `IsDoneFullVoice`) so auto mode waits for the voice; margin handled by `GetWaitTimeAutoMode`. `ADVPlayer.SetSilent/ResetSilent/InitVolume` (0x124cf80, 0x124d04c, 0x124d1bc) set voice volume through `OptionManager.GetVoiceRate`.
- `mWaitTalkingMargin` is serialised (section 7).

## 9. Other per-line behaviour (brief)

- Cut-ins: `playfx` names containing `adv_cutin`/`adv_cutin_item`; `CutinManager` (8 methods) and `Battle.Cutin*` are the battle-side players, not traced.
- Lip-sync: `ADVUtil.PlayLipMotion` from `talk_chara` (section 3); `StopLipMotion` (0x1ded878).
- Auto mode: `UIController.PlayAutoMode` / `ClickAuto` coroutine (`<ClickAuto>d__121`) uses `GetWaitTimeAutoMode`; `StopAutoMode`, `ResetAutoSpeedMode`; options in `AdvOptionManager.TextSpeed` (levels 0 slow, `mTextSpeedMiddle`, `mTextSpeedHigh`; U for exact mapping).
- Skip: `Control.OnClickSkip` (0.2 s), `ADVPlayer.SetupSkip`, `IsSkipInOutEffect` (skip removes `cardout` and wipe effects), `ScenarioUtil.GetSkippedScenario` (0x1718710).
- Log: `StackLog` per line with text.
- Branch UI: `ADVHandle`, `ADVSlider(Manager)`, `ADVChoice` (`DispSmall/DispLarge/Drag`), `ADVSelectedCell.Disp`, memory points (`PointAnimation`, `MemoryPoint`, `UIController.SetForcastMemoryPT`).

## 10. Open questions (code alone cannot answer, with how to settle)

1. Prefab/asset values: all serialised fields listed in section 7 (`mWaitTalkingMargin`, text speeds, speed time scale, quake magnitudes/scales, ColorShiftSetter fade params, animator clip lengths) -> `viewer/tools/prefab_dump.py` on the ADV prefabs / `adv_in_game_ui`.
2. `GetImageAssetName` (0x1712440) and `GetBgAssetName` rules, `IsSameNext*` getters, `UpdateScenarioData` and other timed-out functions -> re-run `run.sh decomp ... "" 400` for those RVAs (failed list: `failed.py`).
3. `quote_voice`: not played by any ADV2 class read; check with a real-client capture whether a spoken quote plays when an option is shown, or search other callers of `Sound.Player.PlayVoice` (`xref`).
4. `position`, `is_root`, `battle_stage_id`, `BranchData.type`, `next_section_id`, `next_scene_id`: readers not found; trace `ADVPlayer.RequestScenarioData`, `Control.ChangeSceneADVInterval` or capture the real client.
5. `character` entry parameters `p1..p5` and the `always` keyword; `motion` format and `_w` loop handling (`Live2D.Util.Play`, `Stella.Common.Live2D.Util`); decompile those and test with a real-client capture.
6. Wipe: unit and role of `args[3]`, the meaning of `off`, exact `WipeAPI` behaviour; `playfx` optional integers (roles x/y/z assumed); `playfxstate` state argument; whether `setjunction`, `quake`, `playfx` block. Settle with the real client (S4/S5 capture) or by decompiling `WipeAPI.Play/Load` and `WipeMediator.Play`.
7. `BGM` start/crossfade/same-track and `se` channel details: decompile `Sound.Player.PlayBGM/PlaySE`.
8. Viewport: code writes identity globals; why the fitted (0.7, 0) works needs a render comparison with the real client; check the `Rigel-Unlit` shader and the card render path for any other viewport write.
9. CLUT name from profile (`CLUT_<name>`) vs from background (`clut_<bg>`): confirm against assets (`clut_*.asset` vs `CLUT_*.asset` files; the bundle has 317 `clut_` files) and the polarity of the `still` guard.
10. Unhandled command names: behaviour of an unknown command in `ExecCommand` (does the chain continue?) and of lines in `command[]` with whitespace around names.
11. Voice cut on advance for non-full voices; auto-wait `base` formula details (`CalcWaitTimeAutoMode` text-speed branch).
