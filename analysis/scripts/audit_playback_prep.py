"""Prepare playback-order compact script chunks and high-res verification sheets for the flash audit pipeline.

Usage:
  .venv/Scripts/python.exe -I -X utf8 analysis/scripts/audit_playback_prep.py dump [--chapters 1 2 ...]
  .venv/Scripts/python.exe -I -X utf8 analysis/scripts/audit_playback_prep.py sheets <flags_json> <out_dir>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCEN = ROOT / "archive" / "scenario"
ANNOT = ROOT / "archive" / "rebuild" / "annotated"
DEFAULT_WORK = ROOT / "archive" / "work" / "flash_audit"


def walk_playback_order(lines: list[dict]) -> list[str]:
    """Walk a section's lines in playback order via branch_list, emitting compact text rows."""
    by_id = {ln["scenario_id"]: ln for ln in lines}
    visited: set[int] = set()
    out: list[str] = []

    def fmt_line(ln: dict) -> str:
        sid = ln["scenario_id"]
        spk = (ln.get("msg_character") or "").strip()
        ch = (ln.get("character") or "").replace("\n", "+")
        bg = (ln.get("bg_picture") or "").replace("adv_bg", "bg")
        vid = (ln.get("video") or "").strip()
        txt = (ln.get("msg_text") or "").replace("\n", " / ")
        if vid:
            txt = f"[MOVIE:{vid}]" if not txt else f"[MOVIE:{vid}] {txt}"
        return f"{sid}|{spk}|{ch}|{bg}|{txt}"

    def next_targets(ln: dict) -> list[tuple[str, int]]:
        res: list[tuple[str, int]] = []
        for br in ln.get("branch_list") or []:
            label = (br.get("msg_quote") or "").replace("\n", " ").strip()
            for tr in br.get("transition_list") or []:
                nid = tr.get("next_scenario_id")
                if nid and nid in by_id:
                    res.append((label, nid))
        return res

    def dfs(start_id: int) -> None:
        cur = start_id
        while cur in by_id and cur not in visited:
            visited.add(cur)
            ln = by_id[cur]
            out.append(fmt_line(ln))
            targets = next_targets(ln)
            if not targets:
                break
            if len(targets) == 1:
                cur = targets[0][1]
            else:
                # Choice or multi-branch: list choices, then visit each branch cleanly
                labels = [lbl or f"branch{i+1}" for i, (lbl, _) in enumerate(targets)]
                out.append(f"#CHOICE: {' / '.join(labels)}")
                for lbl, nid in targets:
                    if nid not in visited:
                        if lbl:
                            out.append(f"#BRANCH [{lbl}]")
                        dfs(nid)
                break

    # Start from is_root=1 or first line, then cover any remaining unvisited roots/lines
    roots = [ln["scenario_id"] for ln in lines if ln.get("is_root")]
    if not roots and lines:
        roots = [lines[0]["scenario_id"]]
    for r in roots:
        if r not in visited:
            dfs(r)
    for ln in lines:
        sid = ln["scenario_id"]
        if sid not in visited:
            out.append("#UNREACHED_OR_ALT_ROOT")
            dfs(sid)
    return out


def cmd_dump(chapters: list[str] | None, out_dir: Path, target_lines: int = 500) -> None:
    chunks_dir = out_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    annot_stems = sorted(p.stem for p in ANNOT.glob("ch*.json") if not p.name.endswith(".videos.json"))

    by_ch: dict[str, list[str]] = {}
    for stem in annot_stems:
        ch = stem.split("_")[0]
        if chapters and ch not in chapters and ch.replace("ch", "").lstrip("0") not in chapters:
            continue
        if (SCEN / f"{stem}.json").exists():
            by_ch.setdefault(ch, []).append(stem)

    manifest = []
    for ch, stems in sorted(by_ch.items()):
        cur_secs: list[str] = []
        cur_blocks: list[str] = []
        cur_count = 0
        chunk_idx = 0

        def flush() -> None:
            nonlocal cur_secs, cur_blocks, cur_count, chunk_idx
            if not cur_secs:
                return
            chunk_idx += 1
            cid = f"{ch}_c{chunk_idx:02d}"
            p = chunks_dir / f"{cid}.txt"
            p.write_text("\n\n".join(cur_blocks) + "\n", "utf-8")
            manifest.append({
                "chunk_id": cid,
                "chapter": ch,
                "sections": cur_secs,
                "lines": cur_count,
                "path": str(p),
            })
            cur_secs, cur_blocks, cur_count = [], [], 0

        for stem in stems:
            sl = json.loads((SCEN / f"{stem}.json").read_text("utf-8"))
            rows = walk_playback_order(sl)
            block = f"=== SECTION {stem} ({len(sl)} lines) ===\n" + "\n".join(rows)
            if cur_count > 0 and cur_count + len(sl) > target_lines + 150:
                flush()
            cur_secs.append(stem)
            cur_blocks.append(block)
            cur_count += len(sl)
            if cur_count >= target_lines:
                flush()
        flush()

    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    tot_secs = sum(len(m["sections"]) for m in manifest)
    tot_lines = sum(m["lines"] for m in manifest)
    print(f"Dumped {tot_secs} sections ({tot_lines} lines) into {len(manifest)} chunks across {len(by_ch)} chapters -> {out_dir}")


def cmd_sheets(flags_path: Path, out_dir: Path, tiles_per_sheet: int = 12) -> None:
    import cv2
    from PIL import Image, ImageDraw, ImageFont

    flags = json.loads(flags_path.read_text("utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)

    # Index videos once
    vid_map: dict[str, Path] = {}
    for base in [ROOT / "archive" / "videos", ROOT / "videos", ROOT / "archive"]:
        if not base.exists():
            continue
        for ext in ("*.mp4", "*.mkv", "*.webm"):
            for p in base.rglob(ext):
                if "movies" in p.parts:
                    continue
                vid_map.setdefault(p.stem, p)

    from collections import OrderedDict
    _caps: OrderedDict[str, cv2.VideoCapture] = OrderedDict()
    def read_frame(vid: str, t_sec: float, w: int = 760):
        vp = vid_map.get(vid)
        if not vp:
            return Image.new("RGB", (w, int(w * 9 / 16)), (55, 20, 20))
        ps = str(vp)
        cap = _caps.get(ps)
        if cap is None:
            while len(_caps) >= 4:
                _, old_cap = _caps.popitem(last=False)
                old_cap.release()
            cap = cv2.VideoCapture(ps)
            _caps[ps] = cap
        else:
            _caps.move_to_end(ps)
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t_sec) * 1000.0)
        ok, f = cap.read()
        if not ok or f is None:
            return Image.new("RGB", (w, int(w * 9 / 16)), (55, 20, 20))
        rgb = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        h, fw = rgb.shape[:2]
        return Image.fromarray(cv2.resize(rgb, (w, max(1, int(h * w / fw))), interpolation=cv2.INTER_AREA))

    # Deduplicate by (section, scenario_id)
    dedup: dict[tuple[str, int], dict] = {}
    for item in flags:
        sec = item["section"].replace(".json", "")
        sid = int(item["scenario_id"])
        key = (sec, sid)
        if key not in dedup:
            dedup[key] = dict(item, section=sec, scenario_id=sid)

    # Load annotated + scenario maps lazily
    amaps: dict[str, tuple[list, dict]] = {}
    smaps: dict[str, dict] = {}
    def get_line_ctx(sec: str, sid: int):
        if sec not in amaps:
            ap = ANNOT / f"{sec}.json"
            sp = SCEN / f"{sec}.json"
            al = json.loads(ap.read_text("utf-8")) if ap.exists() else []
            sl = json.loads(sp.read_text("utf-8")) if sp.exists() else []
            amaps[sec] = (al, {x["scenario_id"]: x for x in al})
            smaps[sec] = {x["scenario_id"]: x for x in sl}
        al, amap = amaps[sec]
        sl_ln = smaps[sec].get(sid) or {}
        al_ln = amap.get(sid) or {}
        src = al_ln.get("_src") or {}
        vid, t0 = src.get("video") or "", float(src.get("t") or 0.0)
        # Estimate completed-text read time from next line in same video
        t_next = t0 + 3.5
        for x in al:
            s2 = x.get("_src") or {}
            t2 = s2.get("t")
            if s2.get("video") == vid and t2 is not None and t0 + 0.5 < float(t2) < t_next:
                t_next = float(t2)
        t_read = min(t0 + 2.4, max(t0 + 0.7, t_next - 0.35))
        return vid, t0, t_read, sl_ln

    # Separate visual (chara/bg) vs text (ocr/dup) so crops are razor-sharp and uniform!
    text_items = []
    vis_items = []
    for key in sorted(dedup):
        it = dedup[key]
        vid, t0, t_read, sl_ln = get_line_ctx(it["section"], it["scenario_id"])
        if not sl_ln or not vid:
            continue
        it["video"] = vid
        it["t"] = round(t0, 3)
        it["t_read"] = round(t_read, 3)
        it["cur_msg_text"] = sl_ln.get("msg_text") or ""
        it["cur_msg_character"] = sl_ln.get("msg_character") or ""
        it["cur_character"] = sl_ln.get("character") or ""
        it["cur_bg_picture"] = sl_ln.get("bg_picture") or ""
        if it["kind"] in ("chara_or_outfit", "bg_or_flow"):
            vis_items.append(it)
        else:
            text_items.append(it)

    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msgothic.ttc", 13)
    except Exception:
        font = ImageFont.load_default()

    sheet_manifest = []

    def render_batches(items: list[dict], prefix: str, full_frame: bool):
        cols = 3
        tw = 460 if full_frame else 520
        th = 296 if full_frame else 210
        hdr = 36
        for b_idx in range(0, len(items), tiles_per_sheet):
            batch = items[b_idx:b_idx + tiles_per_sheet]
            rows = (len(batch) + cols - 1) // cols
            canvas = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
            draw = ImageDraw.Draw(canvas)
            batch_meta = []
            for i, it in enumerate(batch):
                t_use = it["t"] if full_frame else it["t_read"]
                im = read_frame(it["video"], t_use, w=780)
                if not full_frame:
                    W, H = im.size
                    im = im.crop((int(W * 0.24), int(H * 0.02), int(W * 0.76), int(H * 0.31)))
                r, c = divmod(i, cols)
                canvas.paste(im.resize((tw - 4, th - hdr - 2), Image.Resampling.LANCZOS), (c * tw + 2, r * th + hdr))
                draw.rectangle([c * tw, r * th, c * tw + tw - 1, r * th + hdr - 1], fill=(26, 26, 36))
                lbl1 = f"[{i:02d}] {it['section']}:{it['scenario_id']} ({it['kind']}) @{t_use:.1f}s"
                lbl2 = f"{it.get('current','')[:24]} -> {it.get('suggested','')[:24]}"
                draw.text((c * tw + 4, r * th + 2), lbl1, fill=(245, 245, 200), font=font)
                draw.text((c * tw + 4, r * th + 18), lbl2, fill=(190, 230, 255), font=font)
                batch_meta.append(dict(it, tile=i))
            sid_name = f"{prefix}_{b_idx // tiles_per_sheet + 1:03d}"
            img_path = out_dir / f"{sid_name}.png"
            meta_path = out_dir / f"{sid_name}.json"
            canvas.save(img_path)
            meta_path.write_text(json.dumps(batch_meta, ensure_ascii=False, indent=2), "utf-8")
            sheet_manifest.append({
                "sheet_id": sid_name,
                "mode": "visual" if full_frame else "text",
                "image": str(img_path),
                "meta": str(meta_path),
                "count": len(batch_meta),
            })

    render_batches(text_items, "sheet_text", full_frame=False)
    render_batches(vis_items, "sheet_vis", full_frame=True)
    for c in _caps.values():
        c.release()

    (out_dir / "sheets_manifest.json").write_text(json.dumps(sheet_manifest, ensure_ascii=False, indent=2), "utf-8")
    print(f"Rendered {len(sheet_manifest)} sheets ({len(text_items)} text, {len(vis_items)} visual) -> {out_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_dump = sub.add_parser("dump")
    p_dump.add_argument("--chapters", nargs="*", default=None)
    p_dump.add_argument("--out", type=Path, default=DEFAULT_WORK)
    p_dump.add_argument("--target-lines", type=int, default=500)

    p_sh = sub.add_parser("sheets")
    p_sh.add_argument("flags", type=Path)
    p_sh.add_argument("out", type=Path)
    p_sh.add_argument("--tiles", type=int, default=12)

    args = ap.parse_args()
    if args.cmd == "dump":
        cmd_dump(args.chapters, args.out, args.target_lines)
    elif args.cmd == "sheets":
        cmd_sheets(args.flags, args.out, args.tiles)
