# S0 part 1: is any original scenario data in the game files?

Conclusion: **found nothing.** No original scenario file, tutorial/sample scenario, or real ADV command string (with arguments) exists in the APKs, the downloaded asset bundles, or the cached server responses. The only hits are UI text and one prefab name.

## What was searched

Needles (UTF-8 and UTF-16LE): msg_text, msg_quote, talk_chara, scenario_id, bg_picture, msg_character, branch_list, playfx, playfxstate, wipeout, wipein, profileset, cardquake, cardquakemiddle, cardout, lensflare, setjunction, stopbgm, stopse, and the story strings 果物屋の店先を離れた, 誰かきた？, チュートリアルガチャ, 盗品蔵.

| Target | Scope | Result |
| --- | --- | --- |
| `apk/re-zero-lost-in-memories-1-19-7.apk` | all 3,451 extracted files (403 MB), raw bytes; the `.split0..` pieces of globalgamemanagers.assets and sharedassets0.assets also concatenated and rescanned | 1 hit (below) |
| `apk/rezelos_prefetch.apk` | 3,436 files (340 MB), raw | same single hit (same file) |
| `archive/files/AssetBundle/assets/` | all 31,466 bundles opened with UnityPy 1.25.4 (0 load errors), 896,386 objects; objects of type Texture2D, Sprite, Mesh, AudioClip, AnimationClip, Shader, Font, etc. skipped; the raw bytes of every other object (219,828 MonoBehaviour, 29,578 AssetBundle, GameObject, Material, ParticleSystem, ...) searched. Only 1 TextAsset exists (`ab.txt`) | 2 hits (below) |
| `archive/server/` (793 AdventureSceneProgress files plus Skit/BattleScenarioRead etc.) | JSON parsed; regex grep over all 15 subfolders | no command words anywhere |
| `analysis/dump.cs`, `stringliteral.json` | read `ADVTest`, Tutorial* classes, literals | see below |

Not searched / limits: `.acb .awb .usm .cpk .psd .tga` files are not Unity asset bundles (audio/video/images) and were not scanned. `libil2cpp.so` and `global-metadata.dat` returned zero hits even for the constants `playfx` / `scenario_id`, so the metadata is probably encrypted or obfuscated; I did not decode it (this is an assumption). Bundle objects were searched as raw bytes, so strings stored compressed inside an object would be missed.

## Hits

1. `apk/.../assets/bin/Data/27ce6ed8f0eead94f91abb0500a9d7ec` (identical in the prefetch APK). A UI prefab (`adv_section_detail_ui`: txt_title, txt_scene_value, ...). Contains a placeholder synopsis: 「――盗品蔵にいたはずなのに、気づけば昼間話した果物屋の前に立っていたスバル。その場を離れて辺りを見回すが……」. Section-detail dummy text, not scenario data.
2. `archive/files/AssetBundle/assets/ab.txt`: a UnityFS bundle with TextAsset `ab`, 104,403 chars, a JSON localisation table (`adv_knowledge_txt`: "知識", `downloading_name_10901001` ... `downloading_desc_...`). 盗品蔵 occurs in the Rom-jii card description. No scenario lines or commands.
3. `lensflare01.prefab` (AssetBundle object, name only). The word "lensflare" is the prefab name: asset `lensflare01` exists and is a valid `lensflare,<name>` target. Likewise the bundles `adv_ef_*`, `fade_color_*` exist as art, but no data refers to them.

No bundle contains msg_text, talk_chara, scenario_id, branch_list, playfx, wipeout, profileset, cardquake, setjunction or the tutorial strings.

## Code hints

- `ADVTest` (dump.cs ~344388) has only `string scriptUrl` and `GameObject[] deleteObjects`: a debug scene that downloads a scenario from a URL (the dbg endpoint `dbg/DbgAdventureScenarioRead.do`). No local file name.
- Tutorial: `TutorialSetting`, `tutorial_sequence`, `Prefabs/Tutorial/Tutorial` are UI/flow; the tutorial story is fetched by `TutorialAdventureBegin.do` from the server like normal scenarios. No local scenario asset paths in the string literals (`jsp_debug/version.json` and `/StreamingAssets/soundlist.json` only).

## Fan server raw data (archive/server)

793 AdventureSceneProgress files, 62,544 scenario lines:

| Field | Non-empty lines |
| --- | --- |
| `command` (3 slots) | **0** (distinct command strings: 0, histogram empty) |
| `position` | 0 |
| `character_image` | 0 |
| `se`, `video` | 0 |
| `character` | 52,697 (e.g. `subaru01`) |
| `motion` | 19,994 (e.g. `AC_subaru01_act_ikaru`) |
| `voice` | 7,370 |
| `bg_music` | 3,207 |

Skit/BattleScenarioRead caches: no non-empty command. So the server donated character, motion, voice and bgm only.

`archive/scenario/` (rebuilt, not original): 14 files contain command words, all `stopbgm` (20 occurrences); they come from the recordings pipeline and are not evidence of original syntax. The scenario files use a different key layout from the server, so the histogram script's `scenario_list` loop saw 0 lines there; the grep above is what counts.

## Verification status

Verified by running: APK raw scans, the full 31,466-bundle sweep, the server field histogram, the grep of archive/server. Assumed: that metadata encryption explains the empty il2cpp hits; that skipped object types cannot carry scenario text. Scripts and output: `C:\Users\edwin\AppData\Local\Temp\claude\f65cd2a248c9944a\3da6aa0e-849f-4170-95ca-2a7cc4320fe3\scratchpad\s0_local\` (`scripts/`, `sweep_full.jsonl`).
