"""Fast read-only cross-chapter Tier 3 visual & feature gap audit (zero video decoding).

Mines published/annotated scenarios and existing overlays (card_tags.json, states.json,
bg.json) to rank obvious casual-user errors:
  3A. Chapter-wide (speaker, shown_character) anomalies (look-alike swaps)
  3B. Intra-scene outfit flips (minority outfit runs)
  3C. Unresolved/fallback cards (open/missing card_tags + review/empty states)
  3D. Single-line background blips (A -> B -> A in same scene, non-black/pic)
  3E. High-impact SE without visual FX/quake + cutin_item01 without cut-in command
  3F. Probable OCR speaker-name typos (edit-distance 1 from common speakers) & UI/junk text

usage: audit_tier3.py [--ann archive/rebuild/annotated] [--out archive/work/audit_t3.json]
"""
import collections, difflib, glob, json, os, re, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'archive')
D = os.path.join(A, 'detect')


def fam_of(model):
    if not model:
        return ''
    m = model.split('_')[0]
    return re.sub(r'\d+$', '', m)


def main():
    ann_dir = os.path.join(A, 'rebuild', 'annotated')
    out_p = os.path.join(A, 'work', 'audit_t3.json')
    if '--ann' in sys.argv:
        ann_dir = sys.argv[sys.argv.index('--ann') + 1]
    if '--out' in sys.argv:
        out_p = sys.argv[sys.argv.index('--out') + 1]

    card_tags = json.load(open(os.path.join(D, 'card_tags.json'), encoding='utf-8')).get('lines', {})
    states = json.load(open(os.path.join(D, 'states.json'), encoding='utf-8')).get('lines', {})

    # Pass 1: learn global speaker -> modal character family & speaker frequency
    spk_fam_global = collections.defaultdict(collections.Counter)
    spk_counts = collections.Counter()
    files = [p for p in sorted(glob.glob(os.path.join(ann_dir, 'ch*_s*.json'))) if not p.endswith('.videos.json')]
    corpus = {}
    for p in files:
        m = re.search(r'ch(\d+)_s(\d+)\.json$', os.path.basename(p))
        if not m:
            continue
        ch, sid = int(m.group(1)), int(m.group(2))
        lines = json.load(open(p, encoding='utf-8'))
        corpus[(ch, sid)] = lines
        for x in lines:
            spk = (x.get('msg_character') or '').strip()
            if spk:
                spk_counts[spk] += 1
            ch_str = (x.get('character') or '').strip()
            if spk and ch_str and '\n' not in ch_str:
                spk_fam_global[spk][fam_of(ch_str)] += 1

    # Global expected family per speaker (when speaker has >=10 lines and one non-subaru family >= 50%, or subaru >= 70%)
    expected_fam = {}
    for spk, cnt in spk_fam_global.items():
        tot = sum(cnt.values())
        if tot < 10 or spk in ('???', '？？？'):
            continue
        top_f, top_n = cnt.most_common(1)[0]
        if top_n / tot >= 0.55:
            expected_fam[spk] = top_f

    # Pass 2: collect anomalies
    spk_ch_model = collections.defaultdict(collections.Counter)   # (ch, spk) -> Counter(model)
    outfit_flips = []
    bg_blips = []
    weak_cards_by_ch = collections.Counter()
    weak_card_models = collections.Counter()
    se_no_fx = []
    cutin_se_no_cmd = []
    ui_junk = []

    IMPACT_SE = re.compile(r'(slash|zangeki|explosion|bomb|magic_|fire|ice|thunder|lightning|attack|sword|stab|impact|crash|punch|kick)', re.I)

    for (ch, sid), lines in sorted(corpus.items()):
        byid = {x['scenario_id']: x for x in lines}
        preds = collections.defaultdict(list)
        for x in lines:
            for b in x.get('branch_list') or []:
                for t in b.get('transition_list') or []:
                    if t.get('next_scenario_label') != 'FINISH':
                        preds[t['next_scenario_id']].append(x['scenario_id'])

        # Scene outfit tracking
        sc_fam_models = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))

        for x in lines:
            lid = x['scenario_id']
            src = x.get('_src') or {}
            sc = src.get('scene')
            spk = (x.get('msg_character') or '').strip()
            ch_str = (x.get('character') or '').strip()
            v, t = src.get('video'), src.get('t')
            key = f'{v}|{t}' if v and t is not None else None

            if spk and ch_str and '\n' not in ch_str:
                spk_ch_model[(ch, spk)][ch_str] += 1

            if ch_str:
                for c in ch_str.split('\n'):
                    c = c.strip()
                    if c:
                        sc_fam_models[sc][fam_of(c)][c] += 1

            # 3C: weak/unresolved cards (shown char != '' AND tagger open/missing AND state review/empty/missing AND no char override)
            if ch_str and key and not (src.get('override') or {}).get('was', {}).get('character') and src.get('shown') != 'override':
                tg = card_tags.get(key)
                st = states.get(key)
                tg_bad = (tg is None) or (tg.get('how') == 'open')
                st_bad = (st is None) or (st.get('how') in ('review', 'empty'))
                if tg_bad and st_bad:
                    weak_cards_by_ch[ch] += 1
                    weak_card_models[(ch, ch_str)] += 1

            # 3D: 1-line BG blip A -> B -> A
            ps = preds.get(lid, [])
            succs = [tr['next_scenario_id'] for b in (x.get('branch_list') or []) for tr in (b.get('transition_list') or [])
                     if tr.get('next_scenario_label') != 'FINISH']
            if len(ps) == 1 and len(succs) == 1 and ps[0] in byid and succs[0] in byid:
                p, n = byid[ps[0]], byid[succs[0]]
                if (p.get('_src') or {}).get('scene') == sc == (n.get('_src') or {}).get('scene'):
                    pb, cb, nb = p.get('bg_picture', ''), x.get('bg_picture', ''), n.get('bg_picture', '')
                    if pb and pb == nb and cb and cb != pb and 'black' not in cb and 'white' not in cb and not cb.startswith(('adv_pic', 'adv_still')):
                        bg_blips.append({
                            'ch': ch, 'sec': sid, 'id': lid, 'sc': sc,
                            'pub': cb, 'nbr': pb, 'bg_score': src.get('bg_score'),
                            'p_score': (p.get('_src') or {}).get('bg_score'),
                            'vid': v, 't': t, 'inserted': bool((src.get('override') or {}).get('inserted')),
                        })

            # 3E: SE without FX
            se = (x.get('se') or '').strip()
            cmds = ' '.join(c for c in (x.get('command') or []) if c)
            if se == 'cutin_item01' and 'cutin' not in cmds:
                cutin_se_no_cmd.append({'ch': ch, 'sec': sid, 'id': lid, 'vid': v, 't': t, 'txt': x['msg_text'][:25]})
            elif se and IMPACT_SE.search(se) and 'playfx' not in cmds and 'quake' not in cmds:
                se_no_fx.append({'ch': ch, 'sec': sid, 'id': lid, 'se': se, 'vid': v, 't': t, 'txt': x['msg_text'][:25]})

            # 3F: UI junk text
            txt = x.get('msg_text') or ''
            if any(w in txt for w in ('SWIPE', 'Complete', 'チュートリアル', 'SKIP', '通信に失敗')):
                ui_junk.append({'ch': ch, 'sec': sid, 'id': lid, 'spk': spk, 'txt': txt[:35]})

        # Collect intra-scene outfit flips
        for sc, fams in sc_fam_models.items():
            for fam, mcnt in fams.items():
                if len(mcnt) > 1:
                    items = mcnt.most_common()
                    maj_m, maj_n = items[0]
                    min_n = sum(n for _, n in items[1:])
                    outfit_flips.append({
                        'ch': ch, 'sec': sid, 'sc': sc, 'fam': fam,
                        'maj': maj_m, 'maj_n': maj_n, 'min_n': min_n,
                        'all': items,
                    })

    # 3A: Chapter-wide speaker-vs-character anomalies
    spk_anomalies = []
    for (ch, spk), mcnt in sorted(spk_ch_model.items()):
        exp = expected_fam.get(spk)
        tot = sum(mcnt.values())
        if not exp or tot < 5:
            continue
        for mod, n in mcnt.most_common():
            f = fam_of(mod)
            # Flag non-expected family (ignore subaru as listener unless >50% and >=10 lines)
            if f != exp and (f != 'subaru' or (n / tot >= 0.5 and n >= 10)) and n >= 5:
                spk_anomalies.append({'ch': ch, 'spk': spk, 'exp_fam': exp, 'shown': mod, 'n': n, 'tot': tot, 'pct': round(n / tot, 2)})
    spk_anomalies.sort(key=lambda r: (-r['n'], r['ch']))

    # 3F: Speaker-name OCR typos (rare speaker <=15 occurrences within edit distance 1 of a >=50 speaker)
    common_spks = [s for s, n in spk_counts.items() if n >= 50 and len(s) >= 2]
    spk_typos = []
    for spk, n in spk_counts.items():
        if n > 15 or len(spk) < 2 or '・' in spk or '＆' in spk or '&' in spk or 'の声' in spk:
            continue
        for cs in common_spks:
            if abs(len(spk) - len(cs)) <= 1 and spk != cs:
                # check Levenshtein == 1
                sm = difflib.SequenceMatcher(None, spk, cs)
                if sm.ratio() >= 0.75 and sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal') == 1:
                    spk_typos.append((spk, n, cs, spk_counts[cs]))
                    break
    spk_typos.sort(key=lambda r: -r[1])

    outfit_flips.sort(key=lambda r: (r['min_n'], -r['maj_n']))

    res = {
        'spk_anomalies': spk_anomalies,
        'outfit_flips': outfit_flips,
        'bg_blips': bg_blips,
        'weak_cards_by_ch': dict(sorted(weak_cards_by_ch.items())),
        'weak_card_top_models': [(f'ch{c}:{m}', n) for (c, m), n in weak_card_models.most_common(30)],
        'cutin_se_no_cmd': cutin_se_no_cmd,
        'se_no_fx_count': len(se_no_fx),
        'se_no_fx_by_se': collections.Counter(x['se'] for x in se_no_fx).most_common(20),
        'spk_typos': spk_typos,
        'ui_junk': ui_junk,
    }
    os.makedirs(os.path.dirname(out_p), exist_ok=True)
    json.dump(res, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print(f'=== 3A: CHAPTER-WIDE SPEAKER vs CHARACTER ANOMALIES ({len(spk_anomalies)}) ===')
    for a in spk_anomalies[:25]:
        print(f"  ch{a['ch']:<3} spk={a['spk']:<12} (exp {a['exp_fam']:<10}) shown={a['shown']:<22} {a['n']:>3}/{a['tot']} ({a['pct']:.0%})")

    print(f"\n=== 3B: INTRA-SCENE OUTFIT FLIPS ({len(outfit_flips)} total; 1-3 line minority: {sum(1 for x in outfit_flips if x['min_n']<=3)}) ===")
    print('  by ch:', dict(sorted(collections.Counter(x['ch'] for x in outfit_flips).items())))
    for x in outfit_flips[:20]:
        print(f"  ch{x['ch']:<3} {x['sec']} sc={x['sc']} {x['fam']:<10} {x['all']}")

    print(f"\n=== 3C: WEAK/UNRESOLVED CARDS (open/missing tags + review/empty/missing states): {sum(weak_cards_by_ch.values())} ===")
    print('  by ch:', res['weak_cards_by_ch'])
    print('  top (ch:model):', res['weak_card_top_models'][:15])

    print(f"\n=== 3D: 1-LINE BG BLIPS A->B->A ({len(bg_blips)}, inserted={sum(1 for b in bg_blips if b['inserted'])}) ===")
    print('  by ch:', dict(sorted(collections.Counter(b['ch'] for b in bg_blips).items())))

    print(f"\n=== 3E: CUTIN_SE_NO_CMD ({len(cutin_se_no_cmd)}), IMPACT SE WITHOUT FX/QUAKE ({len(se_no_fx)}) ===")
    for c in cutin_se_no_cmd:
        print('  cutin_se:', c)
    print('  top impact SE without FX:', res['se_no_fx_by_se'][:12])

    print(f"\n=== 3F: SPEAKER NAME TYPOS ({len(spk_typos)}), UI JUNK ({len(ui_junk)}) ===")
    for t in spk_typos[:20]:
        print(f"  {t[0]} ({t[1]}) -> {t[2]} ({t[3]})")
    for u in ui_junk[:10]:
        print('  ui:', u)
    print('\nwrote', out_p)


if __name__ == '__main__':
    main()
