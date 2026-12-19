"""The matchers' overlays turned into published fields (2026-11-25; called by apply_detections.py after the overrides, inserts and
removals, before match_motions). Card from card_tags.json, motion from states.json. A line the matchers did not decide keeps
what the older detectors and the weak overrides (analysis/overrides/lines.json "weak": true, the model-made reviews) gave it;
a line with a strong override of character or motion is not touched (its picture still counts as the previous line's)."""
import glob, json, os, re

LIVE2D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'viewer', 'public', 'live2d')
ACCEPT = ('first', 'wide', 'combo')
TIE_NEAR, LABEL_LEAD = .012, .01
_SEVERE_FX_RE = re.compile(r'(eye_shadow|namida|tear|yami|kage_face)', re.I)
_SEVERE_CACHE = {}


def has(cid, clip):
    return os.path.exists(os.path.join(LIVE2D, cid, 'motions', f'AC_{cid}_{clip}.motion3.json'))


def _curve_max(segs):
    if len(segs) < 2:
        return 0.0
    mx = float(segs[1])
    i, n = 2, len(segs)
    while i < n:
        if segs[i] == 1:
            if i + 6 < n:
                mx = max(mx, float(segs[i + 6]))
            i += 7
        else:
            if i + 2 < n:
                mx = max(mx, float(segs[i + 2]))
            i += 3
    return mx


def is_severe_fx(cid, clip):
    if cid not in _SEVERE_CACHE:
        found = set()
        prefix = f'AC_{cid}_'
        for fp in glob.glob(os.path.join(LIVE2D, cid, 'motions', '*.motion3.json')):
            fn = os.path.basename(fp)
            if not fn.startswith(prefix) or 'option' in fn.lower():
                continue
            name = fn[len(prefix):-len('.motion3.json')]
            try:
                d = json.load(open(fp, encoding='utf-8'))
            except Exception:
                continue
            for c in d.get('Curves', ()):
                if c.get('Target') == 'Parameter' and _SEVERE_FX_RE.search(c.get('Id', '')) and _curve_max(c.get('Segments', ())) >= 0.4:
                    found.add(name)
                    break
        _SEVERE_CACHE[cid] = found
    return clip in _SEVERE_CACHE[cid]


def clean_body(cid, b):
    if b.endswith('_hai'):
        base = b[:-4]
        if has(cid, 'act_' + base) and not is_severe_fx(cid, 'act_' + base):
            return base
    return 'normal'


def st(clip):
    return re.sub(r'^(act|face)_', '', clip).replace('_w', '')


def shown_state(motion, cid):
    """(state, body act) a motion entry leaves on screen; None where it names no act or face of this card."""
    state = body = None
    for p in (motion or '').split(','):
        m = re.match(rf'(?i)AC_{re.escape(cid)}_((act|face)_.*)$', p.strip())
        if not m or 'option' in p.lower():
            continue
        state = st(m[1])
        if m[2].lower() == 'act':
            body = state
    return state, body


def without_options(motion):
    return ','.join(p.strip() for p in (motion or '').split(',') if p.strip() and 'option' not in p.lower())


def apply_matchers(lines, tags, states, strong, motion_for, family, stats, strong_motion=None):
    """strong: keys (video|t) with a strong character override. strong_motion: keys with a strong explicit motion override."""
    if strong_motion is None:
        strong_motion = strong
    used = {}                     # (scene, card) -> option clips on somewhere in the scene
    for e in states.values():
        for o in e['options']:
            used.setdefault((e['section'], e['scene'], e['card']), set()).add(o)
    card = scene = state = body = None
    for x in lines:
        s = x.get('_src') or {}
        key = f"{s.get('video')}|{s.get('t')}"
        if s.get('scene') != scene:
            card = state = body = None
            scene = s.get('scene')
        for k in ('tags', 'state', 'matched_from'):
            s.pop(k, None)
        g, e = tags.get(key), states.get(key)
        g = g if g and g['sid'] == x['scenario_id'] else None
        e = e if e and e['sid'] == x['scenario_id'] else None
        if g and e and e['how'] == 'empty' and e['card'] == g['card']:
            g = None              # no pose of that card has its face there: not its picture
            stats['card refused: no face there'] += 1
        cast = [c.strip() for c in x['character'].split('\n') if c.strip()]
        free = key not in strong and len(cast) < 2
        if g and g['how'] == 'open' and g['top'][0][0] == '' and g['top'][0][1] >= .5 and ((e and e['how'] == 'empty' and [e['card']] == cast) or (e is None and len(cast) == 1)):
            g = {**g, 'card': '', 'how': 'best'}        # likeliest nobody, and states has no face there (empty or absent)
            stats['card emptied by both matchers'] += 1
        was = [x['character'], x.get('motion') or '']
        if g:
            s['tags'] = [g['card'], g['how'], g['lead']]
        if free and g and g['how'] != 'open' and (cast[0] if cast else '') != g['card']:
            old = cast[0] if cast else ''
            x['character'] = g['card']
            m = x.get('motion') or ''
            x['motion'] = ','.join(filter(None, (motion_for(g['card'], p.strip()) for p in m.split(','))))\
                if g['card'] and old and family(old) == family(g['card']) and '\n' not in m else ''
            s['shown'] = 'tags'
            stats['card ' + ('emptied' if not g['card'] else 'added' if not old else 'outfit' if family(old) == family(g['card']) else 'other character')] += 1
        elif g and g['how'] != 'open' and not g['card'] and not cast and not s.get('shown') and not x.get('video'):
            # the tagger settled on nobody and the cast is empty: say so, or the viewer draws the speaker's card on a
            # line the build gave no `shown` (an inserted line: the shown-card step runs before the inserts). Chapter 6:
            # 13 of 13 such lines had nobody on screen (2026-12-02)
            s['shown'] = 'tags'
            stats['nobody settled: shown'] += 1
        now = x['character'].strip() if len(cast) < 2 else None
        if not now:
            if now == '' or not e:
                card = state = body = None
            continue
        new = now != card
        if new:
            state = body = None
        free_motion = key not in strong_motion and len(cast) < 2
        ok = free_motion and e and e['card'] == now and '\n' not in (x.get('motion') or '')
        if ok:
            s['state'] = [e['how'], e.get('body'), e['state'], e['kind'], round(e['lead'], 3), round(e['fit'], 3)]
            alike = set(e['alike']) | {e['state']}
            how, n = e['how'], e['state']
            act = without_options(x.get('motion'))
            if how in ('tie', 'review') and e['fit'] >= .5 and (how == 'tie' or e['fit'] >= .7 or e['lead'] >= .03):
                # the likeliest state, unless the one already shown is as likely
                near = alike | {a for a, v in e.get('alts', []) if v >= e['alts'][0][1] - TIE_NEAR}
                old = shown_state(act, now)[0]
                if (old or (None if new else state)) in near:
                    stats[e['how'] + ': shown one as likely'] += 1
                    how = None
                else:
                    stats[e['how'] + ': likeliest taken'] += 1
            elif how not in ACCEPT:
                stats[f'{how}: kept'] += 1
                how = None
            if how and not e.get('body') and e['kind'] == 'F' and e['fit'] < -0.35 and e['lead'] < 0.04 and is_severe_fx(now, e['motion']):
                stats['low-lead neg-fit severe-fx face: refused'] += 1
                how = None
            if how:
                sure = e['llead'] > LABEL_LEAD and e['how'] == 'first'
                lab = e['label'] if e['label'] != 'none' and (sure or e['how'] == 'first') else None
                began = lab if lab and sure and st(lab) in alike else None       # an act seen starting on this line
                if not e.get('body') and e['kind'] == 'A' and e['fit'] < 0 and is_severe_fx(now, 'act_' + n):
                    n = clean_body(now, n)
                    if began and is_severe_fx(now, began):
                        began = None
                    stats['body-only low-fit severe-fx: cleaned'] += 1
                if e.get('body'):
                    eff_body = e['body']
                    if is_severe_fx(now, 'act_' + eff_body) and not is_severe_fx(now, e['motion']):
                        eff_body = clean_body(now, eff_body)
                        stats['severe body + clean face: cleaned'] += 1
                    face = f"AC_{now}_{e['motion']}"
                    if not new and body == eff_body and state in alike:
                        act = ''
                    elif eff_body == 'normal':
                        act = face if (new or body in (None, 'normal')) else (f'AC_{now}_act_normal_w,{face}' if has(now, 'act_normal_w') else face)
                    else:
                        act = face if not new and body == eff_body else f"AC_{now}_act_{eff_body},{face}"
                    body = eff_body
                elif began and e['kind'] == 'A':
                    act, body = f'AC_{now}_{began}', st(began)
                    n = st(began)
                elif not new and state in alike:
                    act = ''
                    n = state
                elif n == 'normal':
                    act = '' if new else f'AC_{now}_act_normal_w' if has(now, 'act_normal_w') else ''
                    body = 'normal'
                elif e['kind'] == 'F' and not has(now, 'act_' + n):
                    act = f"AC_{now}_{e['motion']}"
                    if not new and body not in (None, 'normal') and has(now, 'act_normal_w'):
                        act = f'AC_{now}_act_normal_w,' + act
                    body = 'normal'
                elif e['kind'] == 'F' and not (lab and st(lab) == n):
                    act = f"AC_{now}_{e['motion']}"
                    if not new and body not in (None, 'normal') and has(now, 'act_normal_w'):
                        act = f'AC_{now}_act_normal_w,' + act
                    body = 'normal'
                else:
                    base = 'act_' + n
                    clip = e['motion'] if e['kind'] != 'L' or not has(now, base) or (e['label'] == 'none' and sure) else base
                    act, body = f'AC_{now}_{clip}', n
                state = n
                stats['state ' + e['how']] += 1
                stats['motion set' if act else 'motion none'] += 1
            else:
                k = shown_state(act, now)
                state, body = k[0] or state, k[1] or body
            parts = [act] if act else []
            # the option layer: on every line of a scene that uses it, switched back on the others
            for o in sorted(used.get((e['section'], e['scene'], now), ())):
                if o in e['options']:
                    parts.append(f'AC_{now}_{o}')
                elif re.search(r'_(on|off)$', o):
                    parts.append(f"AC_{now}_{o[:-3] + 'on' if o.endswith('_off') else o[:-2] + 'off'}")
            x['motion'] = ','.join(parts)
        else:
            k = shown_state(x.get('motion'), now)
            state, body = k[0] or state, k[1] or body
        card = now
        if [x['character'], x.get('motion') or ''] != was:
            s['matched_from'] = was
            stats['lines changed'] += 1
