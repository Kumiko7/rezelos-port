# Re:Zero Lost in Memories — Story Archive & Offline Viewer

An offline preservation archive and browser-based re-implementation of the ADV story viewer for **Re:Zero − Starting Life in Another World: Lost in Memories (リゼロス)**, reconstructed from the final game client assets, server master data, and 807 gameplay recordings across all 20 released story and event chapters.

- **724 playable sections** (696 recording-rebuilt + 28 server-preserved Ch 9 synopses; 718 source sections with split event branches merged) · **71,231 lines**
- **10,741 fully voiced story lines** (`advs_*`) · **12,734 character voice cues** (`advg_*` / `advk_*` grunts & barks across 69 banks) · **4,553 SFX** · **2,476 VFX** · **158 anime clips** · **302 Live2D story models**

<p align="center">
  <img src="docs/screenshot.jpg" alt="Re:Zero Lost in Memories offline ADV viewer" width="420">
</p>

---

## Chapters & Archive Coverage

| ID | Chapter | Sections (Playable) | Lines | Full Voice | Voice Cues | SFX | VFX | Anime Clips | Source | Status |
|---:|---|---:|---:|---:|---:|---:|---:|---:|:---:|---|
| 0 | プロローグ (Prologue) | 1 / 42 | 88 | 0 | 10 | 7 | 1 | 0 | `kr` | Rebuilt (`s1`; remaining 41 are tutorial/stub IDs) |
| 1 | 第1章 王都の一日編 | 34 / 34 | 6,711 | 1,163 | 2,434 | 514 | 282 | 28 | `sb` + `kr` | Complete · Locked |
| 2 | 第2章 屋敷の一週間編 | 46 / 46 | 7,845 | 1,439 | 2,205 | 586 | 81 | 20 | `sb` | Complete · Locked |
| 3 | 新章1 囚人番号459 ナツキ・スバル | 24 / 24 | 4,981 | 1,046 | 1,502 | 229 | 67 | 0 | `sb` | Complete · Locked |
| 4 | 第3章前編 失墜と迷走の王都 | 38 / 38 | 7,451 | 1,574 | 1,143 | 410 | 309 | 50 | `sb` | Complete · Locked |
| 5 | 第3章後編 激闘と再会の曠野 | 25 / 25 | 5,237 | 1,392 | 424 | 271 | 80 | 55 | `st` | Complete · Locked |
| 6 | 新章2 ゼロカラアガナウイセカイセイカツ | 24 / 24 | 5,137 | 1,110 | 323 | 537 | 283 | 0 | `st` | Complete · Locked (manually audited) |
| 7 | OVA第1弾 Memory Snow | 12 / 12 | 1,994 | 540 | 331 | 122 | 24 | 4 | `st` | Complete · Locked |
| 8 | 新章3 犬鬼挽歌 | 36 / 36 | 6,819 | 1,511 | 409 | 539 | 1,007 | 0 | `st` | Complete · Locked (`s8012@2010` unreleased before EoS) |
| 9 | 新章4 名探偵スバル | 28 / 28 | 179 | 0 | 0 | 0 | 0 | 0 | `server` | Unreleased before EoS (server notice & synopses only) |
| 910 | リゼロスサマーパーティ！ (Event) | 24 / 24 | 1,713 | 0 | 280 | 215 | 47 | 0 | `st` | Complete · Locked |
| 911 | ショートストーリー (Short Stories) | 224 / 224 | 4,749 | 0 | 1,145 | 157 | 22 | 0 | `st` | Complete · Locked |
| 912 | 追憶郷クエスト (Quest Mode) | 47 / 47 | 3,973 | 0 | 776 | 315 | 89 | 1 | `st` | Complete · Locked |
| 913 | ドキドキ遊園地デート!! (Event) | 35 / 35 | 3,292 | 0 | 349 | 118 | 12 | 0 | `st` | Complete · Locked |
| 914 | ドキドキ☆ホロゥパニック！ (Event) | 33 / 33 | 2,349 | 0 | 312 | 145 | 48 | 0 | `st` | Complete · Locked |
| 915 | リゼロス・ショコラパラダイス！ (Event) | 26 / 26 | 2,701 | 0 | 346 | 84 | 8 | 0 | `st` | Complete · Locked |
| 916 | 勇者エミリア 空と夢と希望の大地 (Event) | 28 / 28 | 2,260 | 516 | 257 | 125 | 63 | 0 | `st` | Complete · Locked |
| 917 | 勇者エミリア 集いし仲間たち (Event) | 16 / 16 | 1,268 | 449 | 124 | 72 | 36 | 0 | `st` | Complete · Locked |
| 918 | 剣聖と決戦！？リゼロス大球宴！ (Event) | 20 / 20 | 2,183 | 0 | 295 | 91 | 17 | 0 | `st` | Complete · Locked |
| 919 | チュートリアル (Tutorial) | 1 / 1 | 152 | 1 | 43 | 10 | 0 | 0 | `st` | Complete · Locked |
| 920 | 超越再現 (Transcendent Re-enactment) | 2 / 2 | 149 | 0 | 26 | 6 | 0 | 0 | `st` | Complete · Locked |
| **Total** | **21 chapters (20 story/event + Ch 9)** | **724 / 765** | **71,231** | **10,741** | **12,734** | **4,553** | **2,476** | **158** | **807 videos** | **718 rebuilt & locked sections** |

*Sources: `kr` = くりあ recordings, `sb` = straightbet8095 recordings, `st` = story channel recordings, `server` = preserved server master data.*
*Audio columns: **Full Voice** = dedicated story dialogue clips (`advs_*`); **Voice Cues** = generic character reactions/grunts/barks (`advg_*` / `advk_*`).*

---

## How to Play (Portable Standalone Viewer)

The `viewer/` folder is completely **self-contained** — you can copy `viewer/` on its own to another PC and play offline with **no Python, Node.js, or extra software installed**.

### Windows 10 / 11 (Zero Installs)
1. Double-click **`viewer\play.bat`** (or **`run.bat`** from the repository root).
2. A local server starts automatically on `http://127.0.0.1:5180/` (using Windows' built-in PowerShell/.NET, with full HTTP Range streaming for audio and video) and opens the game in **Google Chrome** (recommended for best voice audio quality) or your default browser.
3. Keep the launcher console window open while playing; close it when done.

### macOS / Linux
```bash
node viewer/serve.mjs
```
Then open `http://127.0.0.1:5180/` in Chrome or Chromium. (`serve.mjs` uses only Node's built-in `http`/`fs` modules — no `npm install` needed.)

### Controls & Features
- **Click / Space / Enter**: advance line (or complete typing) · **Backspace**: step back one line
- **A**: Auto mode · **S**: ×5 speed · **T**: text speed · **L / scroll up**: backlog · **Esc**: in-game menu · **F**: fullscreen
- **← / →** or **1 / 2**: pick a branch choice (or drag the choice card)
- Full **Home Screen**, **Chapter / Section Flowchart**, **Save / Load slots**, **Memory Points**, and authentic **per-route Story Locks** (can be toggled in Settings)

---

## Viewer Contents (`viewer/`)

When copying `viewer/` to another machine, include `dist/`, `public/`, `play.bat`, `serve.ps1` (and `serve.mjs` for macOS/Linux):

| Path | Size | Purpose |
|---|---:|---|
| `viewer/play.bat`, `viewer/serve.ps1`, `viewer/serve.mjs` | < 10 KB | Zero-dependency standalone launchers & HTTP Range server |
| `viewer/dist/` | ~1.2 MB | Pre-built Vite production bundle (`index.html`, JS, CSS) |
| `viewer/public/data/` | ~196 MB | Compiled scenarios, `index.json`, `progression.json`, speakers, reference timelines |
| `viewer/public/voice/`, `bgm/`, `se/` | ~1.68 GB | Story voices, character cues, looping BGM, and ADV sound effects (`.ogg`) |
| `viewer/public/live2d/` | ~604 MB | All 304 Live2D Cubism 4 models, motions, and placement data |
| `viewer/public/bg/`, `bgfx/`, `pic/`, `cutin/`, `movie/` | ~910 MB | Backgrounds, Shuriken particle VFX, stills, item cut-ins, anime `.webm` clips |
| `viewer/public/ui/`, `fonts/`, `gallery/`, `lib/` | ~192 MB | Game UI atlas, bitmap fonts, gallery assets, and `live2dcubismcore.min.js` |

*(Total portable `viewer/` runtime footprint: ~3.6 GB. `viewer/node_modules/`, `viewer/src/`, and `viewer/tools/` are only needed for development.)*

---

## Repository Layout

- **`viewer/`** — PixiJS + Live2D Cubism 4 web player (`src/`), asset extractors (`tools/`), and portable launcher (`play.bat`, `serve.ps1`, `serve.mjs`).
- **`archive/scenario/`** — Final published scenario JSONs for all 718 rebuilt sections (generated deterministically by `analysis/scripts/apply_detections.py`).
- **`archive/rebuild/annotated/`** — Annotated rebuilds retaining source video timestamps, OCR provenance, and detection metadata.
- **`archive/detect/`** — Detection overlays (backgrounds, Live2D cards/motions/states, BGM, voices/barks, residual SFX, VFX/fog/quakes/wipes, points, text fixes).
- **`analysis/`** — Reconstruction pipeline (`analysis/scripts/`), human-verified overrides (`analysis/overrides/lines.json`), and lock checksums (`analysis/overrides/ch1_lock.json`).
- **`docs/`** — Reverse-engineered client specification ([`docs/client-spec.md`](docs/client-spec.md)), technical findings ([`docs/findings.md`](docs/findings.md)), and investigation notes (`docs/notes/`).

---

## Development & Rebuilding

Requirements (only for modifying source code or re-running pipeline scripts, not for playing):
- **Node.js 20+** for Vite dev/build (`cd viewer && npm install && npm run dev` or `npm run build`).
  - Open `http://localhost:5180/?dev=1` (or `?dev=1#s=6051&l=116`) for the developer sidebar and recording comparison view.
- **Python 3.10+** (`.venv`) for scenario assembly and data build:
  ```bash
  .venv/Scripts/python.exe -I -X utf8 analysis/scripts/apply_detections.py
  .venv/Scripts/python.exe -I -X utf8 viewer/tools/build_data.py
  ```
- Raw gameplay videos, extracted frame packs, video proxies, and detection caches are excluded from Git and stored outside the repository (or linked into `archive/` via symlinks/junctions).
