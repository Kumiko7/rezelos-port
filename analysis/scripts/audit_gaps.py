"""Fast read-only cross-chapter gap audit (Tiers 1-2, zero video decoding).

Mines existing published/annotated scenarios, master Adv base data, sources.json,
OCR units, voice ASR transcripts, anime clip inventory, and detection overlays
to produce a concise, prioritized report of missing scenes/chunks (Tier 1) and
structural/route/choice issues (Tier 2).

usage: audit_gaps.py [--out archive/work/audit_t12.json]
"""
import bisect, collections, contextlib, glob, importlib.util, io, json, os, re, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'archive')
D = os.path.join(A, 'detect')
ANN = os.path.join(A, 'rebuild', 'annotated')
SCEN = os.path.join(A, 'scenario')
BASE_P = os.path.join(A, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_structure as cs  # noqa: E402
import chapter_report as cr   # noqa: E402

JP_RE = re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
MENU_RE = re.compile(r'^(第\d+話|開放済み|閲覧する|Complete|SKIP|AUTO|LOG|MENU|戻る|ホーム|スキップ|ストーリー|クエスト|イベント|ショートストーリー)$')


def load_all():
    base = json.load(open(BASE_P, encoding='utf-8'))
    sources = json.load(open(os.path.join(A, 'sources.json'), encoding='utf-8'))
    master_secs = {s['id']: (c['chapter_id'], s) for c in base['AdventureSection'] for s in c['section_list']}
    master_scenes = {s['section_id']: {x['scene_num']: x for x in s['scene_list']} for s in base['AdventureScene']}

    ann = {}
    vid_used_t = collections.defaultdict(list)
    vid_secs = collections.defaultdict(set)
    for p in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))):
        if p.endswith('.videos.json'):
            continue
        m = re.search(r'ch(\d+)_s(\d+)\.json$', os.path.basename(p))
        if not m:
            continue
        ch, sid = int(m.group(1)), int(m.group(2))
        lines = json.load(open(p, encoding='utf-8'))
        ann[sid] = (ch, lines)
        for ln in lines:
            src = ln.get('_src') or {}
            if src.get('video') and src.get('t') is not None:
                vid_used_t[src['video']].append(float(src['t']))
                vid_secs[src['video']].add(sid)
            for c in (src.get('copies') or []):
                if c.get('video') and c.get('t') is not None:
                    vid_used_t[c['video']].append(float(c['t']))
                    vid_secs[c['video']].add(sid)
    for v in vid_used_t:
        vid_used_t[v].sort()
    return base, sources, master_secs, master_scenes, ann, vid_used_t, vid_secs


def tier1_missing_scenes(sources, master_secs, master_scenes, ann):
    empty_scenes = []
    for sid, scmap in sorted(master_scenes.items()):
        if sid not in ann:
            continue
        ch, lines = ann[sid]
        cnt = collections.Counter((ln.get('_src') or {}).get('scene') for ln in lines)
        for snum, sinfo in sorted(scmap.items()):
            if cnt.get(snum, 0) == 0:
                src_entry = sources['sections'].get(str(sid), {})
                vids = [(x['channel'], x['id'], x.get('title', '')[:40]) for x in src_entry.get('sources', [])]
                empty_scenes.append({
                    'ch': ch, 'sec': sid, 'scene': snum,
                    'route': sinfo.get('route_name', ''), 'title': sinfo.get('title', ''),
                    'is_end': sinfo.get('is_end'), 'sources': vids,
                })
    return empty_scenes


def tier1_recording_coverage(sources, master_secs, ann, vid_used_t, vid_secs):
    # Map video_id -> list of (ch, sid, channel, title) from sources.json
    vid_to_src = collections.defaultdict(list)
    for sid_s, entry in sources['sections'].items():
        sid = int(sid_s)
        ch = master_secs.get(sid, (-1, {}))[0]
        for x in entry.get('sources', []):
            pref = 'sb_' if x['channel'] == 'straightbet8095' else 'st_' if x['channel'] == 'rezeros_story' else ''
            if pref:
                vid_to_src[pref + x['id']].append((ch, sid, x['channel'], x.get('title', '')))

    unused_by_ch = collections.Counter()
    unused_non_ev_sb = []
    contiguous_gaps = []

    for fp in sorted(glob.glob(os.path.join(A, 'ocr_units', '*.json'))):
        vid = os.path.splitext(os.path.basename(fp))[0]
        units = json.load(open(fp, encoding='utf-8'))
        if isinstance(units, dict):
            units = units.get('units', [])
        story = []
        for u in units:
            if not isinstance(u, dict):
                continue
            txt = (u.get('text') or '').strip()
            name = (u.get('name') or '').strip()
            if len(JP_RE.findall(txt)) >= 4 and not MENU_RE.match(txt) and 'Complete' not in txt and 'WAVE' not in txt:
                t = float(u.get('start', u.get('t', 0)))
                story.append((t, name, txt))
        if len(story) < 5:
            continue

        ut = vid_used_t.get(vid, [])
        if not ut:
            mapped = vid_to_src.get(vid, [])
            chs = sorted({c for c, _, _, _ in mapped}) or [-1]
            for c in chs:
                unused_by_ch[(c, vid[:2])] += 1
            # Flag unused videos NOT simply superseded sb_ event videos (910-920)
            if not (vid.startswith('sb_') and all(c >= 900 for c in chs if c != -1) and chs != [-1]):
                unused_non_ev_sb.append({
                    'vid': vid, 'story_units': len(story), 'chs': chs,
                    'secs': sorted({s for _, s, _, _ in mapped})[:5],
                    'title': mapped[0][3][:50] if mapped else '',
                })
            continue

        # Find contiguous runs of unused story units (not within 3.5s of any used sighting)
        run = []
        def flush(r):
            if len(r) >= 10:
                secs = sorted(vid_secs[vid])
                ch = master_secs.get(secs[0], (-1, {}))[0] if secs else -1
                contiguous_gaps.append({
                    'ch': ch, 'vid': vid, 'secs': secs, 'count': len(r),
                    'total_story': len(story), 't0': round(r[0][0], 1), 't1': round(r[-1][0], 1),
                    'first': f"{r[0][1]}: {r[0][2][:28]}", 'last': f"{r[-1][1]}: {r[-1][2][:28]}",
                })
        for item in story:
            t = item[0]
            idx = bisect.bisect_left(ut, t)
            hit = any(0 <= j < len(ut) and abs(ut[j] - t) <= 3.5 for j in (idx - 1, idx))
            if not hit:
                run.append(item)
            else:
                flush(run)
                run = []
        flush(run)

    contiguous_gaps.sort(key=lambda x: (-x['count'], x['ch'], x['vid']))
    return dict(unused_by_ch), unused_non_ev_sb, contiguous_gaps


def tier1_voices_and_movies(ann):
    voice_clusters = {}
    for fp in sorted(glob.glob(os.path.join(A, 'voice', 'asr_ch*.json'))):
        m = re.search(r'asr_ch(\d+)\.json$', fp)
        if not m:
            continue
        cn = int(m.group(1))
        asr = json.load(open(fp, encoding='utf-8'))
        used = set()
        for sid, (ch, lines) in ann.items():
            if ch != cn:
                continue
            for x in lines:
                for v in [x.get('voice') or ''] + [b.get('quote_voice') or '' for b in x.get('branch_list', [])]:
                    used |= {c.strip() for c in v.replace('\n', ',').split(',') if c.strip()}
        unp = sorted(set(asr) - used)
        # Group by (prefix before last 2 digits / scene group): advs_<spk>_<chroute>_<eess><nn>
        by_grp = collections.defaultdict(list)
        for k in unp:
            txt = asr[k].get('text', '') if isinstance(asr[k], dict) else str(asr[k])
            parts = k.split('_')
            # e.g. advs_rem_002hon_040201 -> grp 002hon_0402
            grp = '_'.join(parts[2:4])[:-2] if len(parts) >= 4 else k
            is_long = len(txt) >= 10 and 'ご視聴' not in txt and 'ありがとう' not in txt
            by_grp[grp].append((k, is_long, txt[:30]))
        clusters = []
        for grp, items in sorted(by_grp.items(), key=lambda kv: -sum(1 for _, l, _ in kv[1] if l)):
            n_long = sum(1 for _, l, _ in items if l)
            if n_long >= 3 or len(items) >= 8:
                clusters.append({'grp': grp, 'total': len(items), 'long': n_long, 'sample': items[0][0] + ': ' + items[0][2]})
        voice_clusters[cn] = {'total_unp': len(unp), 'total_clips': len(asr), 'long_unp': sum(1 for g in by_grp.values() for _, l, _ in g if l), 'clusters': clusters}

    # Check stage packs
    stage_packs = []
    for d in sorted(glob.glob(os.path.join(A, 'voice', 'wav', 'advs_stage*'))):
        wavs = glob.glob(os.path.join(d, '*.wav'))
        stage_packs.append((os.path.basename(d), len(wavs)))

    # Anime movies check
    all_movies = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(A, 'movies', '*.mkv'))}
    used_movies = collections.Counter()
    for sid, (ch, lines) in ann.items():
        for x in lines:
            v = (x.get('video') or '').strip()
            if v:
                used_movies[v] += 1
    unused_movies = sorted(all_movies - set(used_movies))
    return voice_clusters, stage_packs, len(all_movies), len(used_movies), unused_movies


def tier2_structure_and_choices(base, master_secs, master_scenes, ann):
    # Live progression check
    spec = importlib.util.spec_from_file_location('build_data', os.path.join(ROOT, 'viewer', 'tools', 'build_data.py'))
    bd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bd)
    rebuilt = {os.path.basename(p) for p in glob.glob(os.path.join(ANN, 'ch*_s*.json')) if not p.endswith('.videos.json')}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bd.progression(base, rebuilt)
    prog_lines = [l.strip() for l in buf.getvalue().splitlines()[1:] if l.strip()]

    # Live graph / structure / fork / choice / scene-order checks
    hard_issues = collections.defaultdict(list)
    unlabelled_forks = []
    choice_issues = collections.defaultdict(list)
    scene_order_jumps = []
    event_choice_ocr = collections.Counter()

    # Load points.json to diagnose ch4 0Gain
    pts = json.load(open(os.path.join(D, 'points.json'), encoding='utf-8')) if os.path.exists(os.path.join(D, 'points.json')) else {}
    pts_lines = pts.get('lines', pts) if isinstance(pts, dict) else {}

    ch4_zero_diag = collections.Counter()

    for sid, (ch, lines) in sorted(ann.items()):
        dup, bad, unreach, back, S = cs.graph_checks(lines)
        byid = {l['scenario_id']: l for l in lines}
        # Filter dropped unreachable
        dropped_ids = set()
        for l in lines:
            if (l.get('_src') or {}).get('override', {}).get('links_drop'):
                pass
        if dup: hard_issues[ch].append((sid, 'dup_id', dup))
        if bad: hard_issues[ch].append((sid, 'bad_trans', bad[:3]))
        if back: hard_issues[ch].append((sid, 'cycle', back[:3]))
        if unreach: hard_issues[ch].append((sid, 'unreach', len(unreach), unreach[:5]))

        dups = cs.duplicates(lines, S)
        if dups['a']:
            hard_issues[ch].append((sid, 'c3a_replay', [(a, b, tag) for a, b, _, _, tag in dups['a']]))

        # Scene order check along linear links (same route)
        sc_meta = master_scenes.get(sid, {})
        for l in lines:
            bl = l.get('branch_list') or []
            src = l.get('_src') or {}
            if len(bl) >= 2:
                lbls = [(b.get('msg_quote_subject') or '').strip() for b in bl]
                reps = [(b.get('msg_quote') or '').strip() for b in bl]
                tgts = [b['transition_list'][0]['next_scenario_id'] for b in bl if b.get('transition_list')]
                if not any(lbls):
                    unlabelled_forks.append({
                        'ch': ch, 'sec': sid, 'id': l['scenario_id'], 'scene': src.get('scene'),
                        'spk': l.get('msg_character', ''), 'txt': (l.get('msg_text') or '').replace('\n', ' ')[:30],
                        'tgts': tgts, 'vid': src.get('video'), 't': src.get('t'),
                        'has_src_choice': bool(src.get('choice')),
                    })
                else:
                    if any(not x for x in lbls):
                        choice_issues['empty_label'].append((ch, sid, l['scenario_id'], lbls))
                    if any(not x for x in reps):
                        choice_issues['missing_reply'].append((ch, sid, l['scenario_id'], lbls))
                    if len(set(tgts)) == 1 and not any(reps):
                        choice_issues['same_target_noreply'].append((ch, sid, l['scenario_id'], lbls, tgts))
                    if ch == 4:
                        gs = [b.get('gain_points') or [0, 0, 0, 0] for b in bl]
                        if all(all(g == 0 for g in gp) for gp in gs):
                            k = f"{src.get('video')}|{src.get('t')}"
                            if k in pts_lines:
                                ch4_zero_diag['in_points_json'] += 1
                            else:
                                ch4_zero_diag['missing_from_points_json'] += 1
                            if src.get('points'):
                                ch4_zero_diag['has_src_points'] += 1
                            else:
                                ch4_zero_diag['no_src_points'] += 1
                            if (src.get('choice') or {}).get('arrows'):
                                ch4_zero_diag['has_arrows'] += 1
                            else:
                                ch4_zero_diag['no_arrows'] += 1
            elif len(bl) == 1 and bl[0].get('transition_list'):
                t0 = bl[0]['transition_list'][0]
                if t0.get('next_scenario_label') != 'FINISH':
                    nxt = byid.get(t0['next_scenario_id'])
                    if nxt:
                        s1, s2 = src.get('scene'), (nxt.get('_src') or {}).get('scene')
                        if s1 and s2 and s1 != s2 and s2 < s1:
                            # check if same route in master_scenes
                            r1 = (sc_meta.get(s1) or {}).get('route_name', '')
                            r2 = (sc_meta.get(s2) or {}).get('route_name', '')
                            if r1 == r2 and r1:
                                scene_order_jumps.append((ch, sid, l['scenario_id'], s1, s2, r1))

    # Wrong sections across all chapters
    wrong_secs = {}
    for ch in sorted({c for c, _ in ann.values()}):
        ws = cr.wrong_sections(ANN, ch)
        if ws:
            wrong_secs[ch] = [(s, len(b), w) for s, b, w in ws]

    return prog_lines, dict(hard_issues), unlabelled_forks, dict(choice_issues), scene_order_jumps, wrong_secs, dict(ch4_zero_diag)


def main():
    out_p = os.path.join(A, 'work', 'audit_t12.json')
    if '--out' in sys.argv:
        out_p = sys.argv[sys.argv.index('--out') + 1]
    base, sources, master_secs, master_scenes, ann, vid_used_t, vid_secs = load_all()

    empty_scenes = tier1_missing_scenes(sources, master_secs, master_scenes, ann)
    unused_by_ch, unused_non_ev_sb, contiguous_gaps = tier1_recording_coverage(sources, master_secs, ann, vid_used_t, vid_secs)
    voice_clusters, stage_packs, n_all_mov, n_used_mov, unused_movies = tier1_voices_and_movies(ann)
    prog_lines, hard_issues, unlabelled_forks, choice_issues, scene_order_jumps, wrong_secs, ch4_zero_diag = tier2_structure_and_choices(
        base, master_secs, master_scenes, ann)

    res = {
        'tier1': {
            'empty_scenes': empty_scenes,
            'unused_ocr_by_ch_src': {f'ch{c}_{s}': n for (c, s), n in sorted(unused_by_ch.items())},
            'unused_non_ev_sb': unused_non_ev_sb,
            'contiguous_recording_gaps': contiguous_gaps,
            'voice_clusters': voice_clusters,
            'stage_packs': stage_packs,
            'movies': {'total': n_all_mov, 'used': n_used_mov, 'unused': unused_movies},
        },
        'tier2': {
            'progression': prog_lines,
            'hard_issues': hard_issues,
            'wrong_sections': wrong_secs,
            'unlabelled_forks': unlabelled_forks,
            'choice_issues': choice_issues,
            'ch4_zero_diag': ch4_zero_diag,
            'scene_order_back_jumps': scene_order_jumps,
        },
    }
    os.makedirs(os.path.dirname(out_p), exist_ok=True)
    json.dump(res, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # Concise stdout summary
    print('=== TIER 1A: EMPTY MASTER SCENES ===')
    for e in empty_scenes:
        print(f"  ch{e['ch']} s{e['sec']} sc{e['scene']} ({e['route']} / {e['title']}) sources={len(e['sources'])}")

    print('\n=== TIER 1B: UNUSED OCR FILES ===')
    print('  by (ch, src):', res['tier1']['unused_ocr_by_ch_src'])
    print(f"  non-event-sb unused ({len(unused_non_ev_sb)}):")
    for u in unused_non_ev_sb[:15]:
        print(f"    {u['vid']} units={u['story_units']} chs={u['chs']} secs={u['secs']} {u['title']}")

    print(f"\n=== TIER 1B2: CONTIGUOUS UNUSED RECORDING BLOCKS (>=10 story units): {len(contiguous_gaps)} ===")
    for g in contiguous_gaps[:30]:
        print(f"  ch{g['ch']:<3} {g['vid']} secs={g['secs']} {g['count']:>3}/{g['total_story']:<3} [{g['t0']}-{g['t1']}s] {g['first']} -> {g['last']}")

    print('\n=== TIER 1C: UNPLACED VOICE CLUSTERS (>=3 long or >=8 total) ===')
    for cn, vc in sorted(voice_clusters.items()):
        if vc['clusters'] or vc['long_unp'] >= 3:
            print(f"  ch{cn:02d}: {vc['total_unp']}/{vc['total_clips']} unp ({vc['long_unp']} long) | {len(vc['clusters'])} clusters")
            for cl in vc['clusters'][:8]:
                print(f"    {cl['grp']}: {cl['total']} ({cl['long']} long) e.g. {cl['sample']}")
    print(f"  stage packs (advs_stage*): {len(stage_packs)} packs, {sum(n for _, n in stage_packs)} wavs")

    print(f"\n=== TIER 1D: ANIME MOVIES: {n_used_mov}/{n_all_mov} used, {len(unused_movies)} unused ===")
    # Group unused movies by chapter prefix (adv_movie_1xx, 2xx, etc.)
    mov_grp = collections.Counter(re.sub(r'\d{2}$', 'xx', m) for m in unused_movies)
    print('  unused movie prefixes:', dict(sorted(mov_grp.items())))

    print(f"\n=== TIER 2A: PROGRESSION ({len(prog_lines)}), HARD ({sum(len(v) for v in hard_issues.values())}), WRONG_SEC ({len(wrong_secs)}) ===")
    for l in prog_lines:
        print('  PROG:', l)
    for ch, items in sorted(hard_issues.items()):
        print(f'  HARD ch{ch}: {items}')
    for ch, items in sorted(wrong_secs.items()):
        print(f'  WRONG_SEC ch{ch}: {items}')

    print(f"\n=== TIER 2B: UNLABELLED FORKS ({len(unlabelled_forks)}) ===")
    by_ch = collections.Counter(f['ch'] for f in unlabelled_forks)
    print('  by ch:', dict(sorted(by_ch.items())))
    for f in unlabelled_forks[:25]:
        print(f"    ch{f['ch']} {f['sec']}:{f['id']} sc={f['scene']} -> {f['tgts']} src_ch={f['has_src_choice']} {f['spk']}: {f['txt']}")

    print('\n=== TIER 2C: CHOICE ISSUES ===')
    for k, v in choice_issues.items():
        print(f'  {k}: {len(v)} (by ch: {dict(sorted(collections.Counter(x[0] for x in v).items()))})')
    print('  ch4_zero_diag:', ch4_zero_diag)

    print(f"\n=== TIER 2E: SAME-ROUTE BACKWARD SCENE JUMPS ({len(scene_order_jumps)}) ===")
    for j in scene_order_jumps[:15]:
        print(' ', j)
    print('\nwrote', out_p)


if __name__ == '__main__':
    main()
