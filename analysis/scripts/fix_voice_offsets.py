"""Realign off-by-one advs_ voices caused by post-voice hidden-line insertions or short-line timing bias.

Fixes three verified systematic failure modes across archive/rebuild/annotated/ch00*_s*.json:
  1. Narration line (msg_character == '') holding an advs_ voice whose ASR does not match the narration
     text, adjacent to a matching-speaker line (typically a hidden line inserted after apply_voices.py)
     that has no advs_ voice.
  2. Spoken line whose advs_ voice hit timestamp is at/after the next line's start (or whose Whisper
     ASR clearly matches the next line instead of the current line), shifting the clip onto the next
     line (including 2-step cascades like ch006_s6071 0101129/130/131).
  3. Unplaced sequence-neighbor advs_ clips whose ASR matches a line vacated by a shift or an
     unvoiced/grunt-only matching-speaker line between its placed neighbours.

usage: fix_voice_offsets.py [--apply] [--write-overlay] [--ann <dir>]
"""
import collections, glob, json, os, re, sys
from rapidfuzz import fuzz

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
ANN = os.path.join(ARCHIVE, 'rebuild', 'annotated')
OVERLAY = os.path.join(ARCHIVE, 'detect', 'voice_offsets.json')
NAME = re.compile(r'advs_(.+?)_(\d{2,3})([a-z]+)_(\d{4})(\d+)(?:_(\d+))?$')


def norm(s):
    return re.sub(r'[\s　…―ー、。！？!?「」『』・〜～.,]', '', s or '')


def parse(clip):
    m = NAME.match(clip or '')
    if not m:
        return None
    return {'speaker': m.group(1), 'chap': int(m.group(2)), 'group': m.group(3) + m.group(4),
            'n': int(m.group(5)), 'sub': int(m.group(6) or 0)}


def next_single(line, by):
    nx = [t['next_scenario_id'] for b in line.get('branch_list', []) for t in (b.get('transition_list') or [])
          if t.get('next_scenario_label') != 'FINISH' and t.get('next_scenario_id') in by]
    return by[nx[0]] if len(nx) == 1 else None


def prev_map(lines):
    by = {x['scenario_id']: x for x in lines}
    p = collections.defaultdict(list)
    for x in lines:
        for b in x.get('branch_list', []):
            for t in b.get('transition_list') or []:
                nid = t.get('next_scenario_id')
                if t.get('next_scenario_label') != 'FINISH' and nid in by:
                    p[nid].append(x)
    return {sid: xs[0] for sid, xs in p.items() if len(xs) == 1}


def hit_time(vh, clip, line):
    vid = (line.get('_src') or {}).get('video')
    if not vid:
        return None
    for h in vh.get(clip) or []:
        if h.get('video') == vid:
            return h.get('t')
    return None


def main():
    apply_changes = '--apply' in sys.argv
    write_overlay = '--write-overlay' in sys.argv
    ann_dir = ANN
    if '--ann' in sys.argv:
        ann_dir = sys.argv[sys.argv.index('--ann') + 1]
    asr = {}
    for p in sorted(glob.glob(os.path.join(ARCHIVE, 'voice', 'asr_ch0*.json'))):
        asr.update(json.load(open(p, encoding='utf-8')))
    vh = json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_hits.json'), encoding='utf-8'))

    files = sorted(glob.glob(os.path.join(ann_dir, 'ch00*_s*[0-9].json')))
    # Build speaker token -> known msg_character display names
    tok_cnt = collections.defaultdict(collections.Counter)
    for p in files:
        for x in json.load(open(p, encoding='utf-8')):
            v, sp = x.get('voice') or '', (x.get('msg_character') or '').strip()
            if v.startswith('advs_') and sp and sp != '???':
                tok_cnt[v.split('_')[1]][sp] += 1
    tok_names = {t: {n for n, c in d.items() if c >= 3 or len(d) == 1} for t, d in tok_cnt.items()}

    # Build group -> sorted clips from ASR (for recovering vacated/shifted clips)
    by_group = collections.defaultdict(list)
    for clip in asr:
        pc = parse(clip)
        if pc:
            by_group[(pc['chap'], pc['group'])].append(clip)
    for g in by_group.values():
        g.sort(key=lambda c: (parse(c)['n'], parse(c)['sub']))

    total_moves = 0
    total_fills = 0
    total_dedups = 0
    changed_files = 0
    overlay_sections = {}

    for p in files:
        fn = os.path.basename(p)
        lines = json.load(open(p, encoding='utf-8'))
        orig_voice = {x['scenario_id']: (x.get('voice') or '') for x in lines}
        by = {x['scenario_id']: x for x in lines}
        pmap = prev_map(lines)
        changes = []
        reasons = {}

        def sp_matches(clip, line):
            sp = (line.get('msg_character') or '').strip()
            if not sp:
                return False
            names = tok_names.get(clip.split('_')[1], set())
            return sp in names or sp == '???'

        # Pass 1: Narration lines stealing an adjacent unvoiced/grunt-only matching-speaker line's voice
        for x in lines:
            v = x.get('voice') or ''
            if not v.startswith('advs_') or (x.get('msg_character') or '').strip():
                continue
            ak = norm(asr.get(v, {}).get('text', ''))
            ck = norm(x.get('msg_text', ''))
            if len(ak) >= 4 and ck and fuzz.ratio(ak, ck) >= 55:
                continue  # genuine voiced monologue/flashback on narration box
            t_cur = (x.get('_src') or {}).get('t')
            t_hit = hit_time(vh, v, x)
            cands = []
            for label_dir, adj in (('next', next_single(x, by)), ('prev', pmap.get(x['scenario_id']))):
                if not adj or not sp_matches(v, adj):
                    continue
                av = adj.get('voice') or ''
                if av.startswith('advs_'):
                    continue
                t_adj = (adj.get('_src') or {}).get('t')
                if t_hit is not None and t_cur is not None and t_adj is not None:
                    # Must be closer to adj than to cur (or within 0.6s before adj)
                    if label_dir == 'next' and not (t_hit >= t_adj - 0.6 or abs(t_hit - t_adj) < abs(t_hit - t_cur)):
                        continue
                    if label_dir == 'prev' and not (t_hit <= t_cur - 0.5 and abs(t_hit - t_adj) < abs(t_hit - t_cur)):
                        continue
                # Prefer next over prev when hit_t is None (hidden line inserted after narration)
                pri = 0 if label_dir == 'next' else 1
                dist = abs(t_hit - t_adj) if (t_hit is not None and t_adj is not None) else 999
                cands.append((pri, dist, label_dir, adj))
            if cands:
                cands.sort(key=lambda z: (z[0], z[1]))
                _, _, ldir, adj = cands[0]
                changes.append(f"  [narr->{ldir}] sid={x['scenario_id']} -> sid={adj['scenario_id']} ({adj.get('msg_character')}) {v}")
                x['voice'] = ''
                adj['voice'] = v
                reasons[x['scenario_id']] = f'narr->{ldir}'
                reasons[adj['scenario_id']] = f'narr->{ldir}'
                total_moves += 1

        # Pass 2: Spoken lines whose voice belongs to the next line (by hit_t or strong ASR mismatch)
        # Process in reverse playback order so 2-step shifts (A->B, B->C) cascade cleanly!
        # Walk lines in reverse index / link order by repeating until convergence (max 3 passes).
        for _ in range(3):
            moved_any = False
            for x in reversed(lines):
                v = x.get('voice') or ''
                if not v.startswith('advs_') or not (x.get('msg_character') or '').strip():
                    continue
                nxt = next_single(x, by)
                if not nxt or not sp_matches(v, nxt):
                    continue
                nv = nxt.get('voice') or ''
                if nv.startswith('advs_'):
                    continue  # target still occupied (may clear on an earlier reverse step)
                t_cur = (x.get('_src') or {}).get('t')
                t_nxt = (nxt.get('_src') or {}).get('t')
                t_hit = hit_time(vh, v, x)
                ak = norm(asr.get(v, {}).get('text', ''))
                ck = norm(x.get('msg_text', ''))
                nk = norm(nxt.get('msg_text', ''))
                sc_c = fuzz.ratio(ak, ck) if ak and ck else 0
                sc_n = fuzz.ratio(ak, nk) if ak and nk else 0
                by_asr = len(ak) >= 4 and sc_n >= 75 and sc_n >= sc_c + 30
                by_hit = (t_hit is not None and t_cur is not None and t_nxt is not None
                          and t_nxt > t_cur and t_hit >= t_nxt - 0.15 and sc_c < 60)
                if by_asr or by_hit:
                    reason = 'asr' if by_asr else 'hit_t'
                    changes.append(f"  [spoken->next:{reason}] sid={x['scenario_id']}({x.get('msg_character')}) -> sid={nxt['scenario_id']}({nxt.get('msg_character')}) {v} (asr={asr.get(v,{}).get('text','')[:18]!r})")
                    x['voice'] = ''
                    nxt['voice'] = v
                    reasons[x['scenario_id']] = f'spoken->next:{reason}'
                    reasons[nxt['scenario_id']] = f'spoken->next:{reason}'
                    total_moves += 1
                    moved_any = True
            if not moved_any:
                break

        # Pass 3: Recover unplaced sequence-neighbor clips for lines between placed n-1 and n+1
        # (fixes both vacated lines from Pass 2 like 6071 sid=178/0101129 and shifted runs like 6071 121-123/010193-95)
        placed = {x['voice']: x for x in lines if (x.get('voice') or '').startswith('advs_')}
        # First check exact-length shifted runs of same speaker (e.g. sid=121 grunt, 122=93, 123=94 with 95 unplaced!)
        for x in lines:
            v = x.get('voice') or ''
            if not v.startswith('advs_'):
                continue
            pv = parse(v)
            if not pv:
                continue
            grp_clips = by_group.get((pv['chap'], pv['group']), [])
            # Check if clip n+1 is unplaced and has strong ASR match to x, while clip n matches prev(x)
            nxt_clip = next((c for c in grp_clips if parse(c)['n'] == pv['n'] + 1 and parse(c)['sub'] == 0 and c not in placed), None)
            if not nxt_clip:
                continue
            # Walk backwards to find a contiguous run of lines of the same group where prev has no advs_
            run = [x]
            cur_x = x
            while True:
                pr = pmap.get(cur_x['scenario_id'])
                if not pr:
                    break
                pr_v = pr.get('voice') or ''
                if pr_v.startswith('advs_'):
                    ppr = parse(pr_v)
                    if ppr and ppr['group'] == pv['group'] and ppr['n'] == parse(cur_x['voice'])['n'] - 1:
                        run.append(pr)
                        cur_x = pr
                        continue
                    break
                if sp_matches(cur_x['voice'], pr):
                    run.append(pr)
                break
            run.reverse()  # [unvoiced_first, ..., x]
            if len(run) >= 2 and not (run[0].get('voice') or '').startswith('advs_'):
                # Candidate clips for run: [run[1].voice, ..., x.voice, nxt_clip]
                cands = [r['voice'] for r in run[1:]] + [nxt_clip]
                if all(sp_matches(c, r) for c, r in zip(cands, run)):
                    # Check ASR improvement on x (the last line getting nxt_clip)
                    ak_old = norm(asr.get(x['voice'], {}).get('text', ''))
                    ak_new = norm(asr.get(nxt_clip, {}).get('text', ''))
                    xk = norm(x.get('msg_text', ''))
                    if len(ak_new) >= 3 and xk and fuzz.ratio(ak_new, xk) >= 75 and fuzz.ratio(ak_new, xk) >= fuzz.ratio(ak_old, xk) + 20:
                        for r, c in zip(run, cands):
                            old_v = r.get('voice', '')
                            r['voice'] = c
                            placed[c] = r
                            reasons[r['scenario_id']] = 'seq-shift'
                            changes.append(f"  [seq-shift] sid={r['scenario_id']} {old_v or '-'} -> {c} ({r.get('msg_text','')[:18]!r})")
                            total_fills += 1

        # Finally: fill any single unvoiced matching-speaker line bounded by placed n-1 and n+1 with unplaced clip n!
        for x in lines:
            if (x.get('voice') or '').startswith('advs_') or not (x.get('msg_character') or '').strip():
                continue
            pr = pmap.get(x['scenario_id'])
            nx = next_single(x, by)
            # Walk across narration lines to find nearest placed advs_ before and after (max 3 hops)
            for _ in range(3):
                if pr and not (pr.get('voice') or '').startswith('advs_') and not (pr.get('msg_character') or '').strip():
                    pr = pmap.get(pr['scenario_id'])
            for _ in range(3):
                if nx and not (nx.get('voice') or '').startswith('advs_') and not (nx.get('msg_character') or '').strip():
                    nx = next_single(nx, by)
            if not pr or not nx:
                continue
            pp, pn = parse(pr.get('voice') or ''), parse(nx.get('voice') or '')
            if not pp or not pn or pp['group'] != pn['group'] or pn['n'] != pp['n'] + 2:
                continue
            mid = next((c for c in by_group.get((pp['chap'], pp['group']), [])
                        if parse(c)['n'] == pp['n'] + 1 and parse(c)['sub'] == 0 and c not in placed), None)
            if mid and sp_matches(mid, x):
                old_v = x.get('voice', '')
                x['voice'] = mid
                placed[mid] = x
                reasons[x['scenario_id']] = 'seq-fill'
                changes.append(f"  [seq-fill] sid={x['scenario_id']}({x.get('msg_character')}) {old_v or '-'} -> {mid} (asr={asr.get(mid,{}).get('text','')[:18]!r} txt={x.get('msg_text','')[:18]!r})")
                total_fills += 1

        # Pass 4: Clear duplicate advs_ clips placed on two adjacent lines (narration or punctuation-only line next to the real line)
        for x in lines:
            v = (x.get('voice') or '').strip()
            if not v.startswith('advs_'):
                continue
            nxt = next_single(x, by)
            if not nxt or nxt['scenario_id'] == x['scenario_id'] or (nxt.get('voice') or '').strip() != v:
                continue
            x_sp, n_sp = (x.get('msg_character') or '').strip(), (nxt.get('msg_character') or '').strip()
            x_tx, n_tx = norm(x.get('msg_text', '')), norm(nxt.get('msg_text', ''))
            drop = None
            if not x_sp and n_sp:
                drop = x
            elif x_sp and not n_sp:
                drop = nxt
            elif not x_tx and n_tx:
                drop = x
            elif x_tx and not n_tx:
                drop = nxt
            if drop is not None:
                drop['voice'] = ''
                reasons[drop['scenario_id']] = 'adj-dup-clear'
                changes.append(f"  [adj-dup] cleared {v} from sid={drop['scenario_id']} ({drop.get('msg_character','')!r} {drop.get('msg_text','')[:18]!r})")
                total_dedups += 1

        if changes:
            changed_files += 1
            print(f"{fn}: {len(changes)} fixes")
            for ch in changes:
                print(ch)
            entries = []
            for x in lines:
                sid = x['scenario_id']
                now_v = x.get('voice') or ''
                if now_v != orig_voice[sid]:
                    src = x.get('_src') or {}
                    entries.append({
                        'scenario_id': sid,
                        'video': src.get('video'),
                        't': src.get('t'),
                        'voice': now_v,
                        'was': orig_voice[sid],
                        'reason': reasons.get(sid, 'offset'),
                    })
            if entries:
                overlay_sections[fn] = entries
            if apply_changes:
                json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    if write_overlay:
        doc = {
            '_doc': 'Deterministic advs_ voice offset & duplicate fixes generated by analysis/scripts/fix_voice_offsets.py --write-overlay.',
            'sections': overlay_sections,
        }
        json.dump(doc, open(OVERLAY, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print(f"Wrote overlay {OVERLAY} ({len(overlay_sections)} sections, {sum(len(v) for v in overlay_sections.values())} line edits)")

    print(f"\nSummary ({'APPLIED' if apply_changes else 'OVERLAY' if write_overlay else 'DRY-RUN'}): {changed_files} files, {total_moves} moves, {total_fills} sequence fills/shifts, {total_dedups} adj-dups cleared")


if __name__ == '__main__':
    main()
