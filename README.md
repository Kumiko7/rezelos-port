# Re:Zero Lost in Memories — Story Archive & Offline Viewer

An offline preservation archive and browser-based re-implementation of the ADV story viewer for **Re:Zero − Starting Life in Another World: Lost in Memories (リゼロス)**, reconstructed from the final game client assets, server master data, and 809 gameplay recordings across all 20 released story and event chapters.

- **746 playable sections** (718 recording-rebuilt + 28 server-preserved Ch 9 synopses) · **72,904 lines**
- **22,692 voiced lines** (story full-voice + 13,264 matched character voice cues across 87 banks) · **4,634 SFX** · **2,099 VFX** · **158 anime clips** · **304 Live2D story models**

<p align="center">
  <img src="docs/screenshot.jpg" alt="Re:Zero Lost in Memories offline ADV viewer" width="420">
</p>

---

## Chapters & Archive Coverage

| ID | Chapter | Sections (Playable) | Lines | Voiced | SFX | VFX | Anime Clips | Source | Status |
|---:|---|---:|---:|---:|---:|---:|---:|:---:|---|
| 0 | プロローグ (Prologue) | 1 / 42 | 242 | 10 | 7 | 1 | 0 | `kr` | Rebuilt (`s1`; remaining 41 are tutorial/stub IDs) |
| 1 | 第1章 王都の一日編 | 34 / 34 | 6,716 | 3,583 | 513 | 298 | 28 | `sb` + `kr` | Complete · Locked |
| 2 | 第2章 屋敷の一週間編 | 46 / 46 | 7,848 | 3,629 | 583 | 80 | 20 | `sb` | Complete · Locked |
| 3 | 新章1 囚人番号459 ナツキ・スバル | 24 / 24 | 4,981 | 2,523 | 229 | 64 | 0 | `sb` | Complete · Locked |
| 4 | 第3章前編 失墜と迷走の王都 | 38 / 38 | 7,458 | 2,690 | 407 | 266 | 50 | `sb` | Complete · Locked |
| 5 | 第3章後編 激闘と再会の曠野 | 25 / 25 | 5,239 | 1,821 | 270 | 62 | 55 | `st` | Complete · Locked |
| 6 | 新章2 ゼロカラアガナウイセカイセイカツ | 24 / 24 | 5,136 | 1,391 | 537 | 227 | 0 | `st` | Complete · Locked (manually audited) |
| 7 | OVA第1弾 Memory Snow | 12 / 12 | 1,996 | 869 | 124 | 24 | 4 | `st` | Complete · Locked |
| 8 | 新章3 犬鬼挽歌 | 36 / 36 | 6,829 | 1,898 | 543 | 770 | 0 | `st` | Complete · Locked (`s8012@2010` unreleased before EoS) |
| 9 | 新章4 名探偵スバル | 28 / 28 | 179 | 0 | 0 | 0 | 0 | `server` | Unreleased before EoS (server notice & synopses only) |
| 910 | リゼロスサマーパーティ！ (Event) | 28 / 28 | 1,756 | 286 | 228 | 38 | 0 | `st` | Complete · Locked |
| 911 | ショートストーリー (Short Stories) | 224 / 224 | 4,757 | 1,147 | 158 | 22 | 0 | `st` | Complete · Locked |
| 912 | 追憶郷クエスト (Quest Mode) | 47 / 47 | 3,977 | 778 | 315 | 91 | 1 | `st` | Complete · Locked |
| 913 | ドキドキ遊園地デート!! (Event) | 37 / 37 | 3,397 | 362 | 121 | 11 | 0 | `st` | Complete · Locked |
| 914 | ドキドキ☆ホロゥパニック！ (Event) | 34 / 34 | 2,432 | 318 | 156 | 45 | 0 | `st` | Complete · Locked |
| 915 | リゼロス・ショコラパラダイス！ (Event) | 26 / 26 | 2,702 | 346 | 84 | 7 | 0 | `st` | Complete · Locked |
| 916 | 勇者エミリア 空と夢と希望の大地 (Event) | 34 / 34 | 2,828 | 400 | 143 | 48 | 0 | `st` | Complete · Locked |
| 917 | 勇者エミリア 集いし仲間たち (Event) | 23 / 23 | 1,819 | 249 | 100 | 29 | 0 | `st` | Complete · Locked |
| 918 | 剣聖と決戦！？リゼロス大球宴！ (Event) | 21 / 21 | 2,206 | 298 | 91 | 16 | 0 | `st` | Complete · Locked |
| 919 | チュートリアル (Tutorial) | 2 / 2 | 257 | 68 | 19 | 0 | 0 | `st` | Complete · Locked |
| 920 | 超越再現 (Transcendent Re-enactment) | 2 / 2 | 149 | 26 | 6 | 0 | 0 | `st` | Complete · Locked |
| **Total** | **21 chapters (20 story/event + Ch 9)** | **746 / 787** | **72,904** | **22,692** | **4,634** | **2,099** | **158** | **809 videos** | **718 rebuilt & locked sections** |

*Sources: `kr` = くりあ recordings, `sb` = straightbet8095 recordings, `st` = story channel recordings, `server` = preserved server master data.*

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
