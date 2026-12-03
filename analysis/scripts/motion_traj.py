"""Motions as trajectories, scored offline (D6, 2026-11-17).

The viewer's motion cache (`run.mjs detect "motions=cache&set=<set>&placement=keep&out=<x>.bin"`, detect.js motionCache)
holds, per sighting of a line, the correlation of the recording at 8 moments (game time = speed x recording time:
straightbet played in speed mode, x5) with the on-screen card rendered along every act's controller chain (0..3.6 s in
0.1 s steps) and every loop at each phase. Here the hypotheses are scored from that matrix:
  act <a>   the act starts at the line (at game time 0 + offset), then the chain: blend, loop
  carry     the previous line's motion continuing (its chain at the elapsed game time), when the card stays
  idle      the idle loop (act_normal_w) at any phase
and the moment offset, region and margin are chosen on one set and checked on another.

Sets (viewer/public/data/mcache_<name>.json, one entry per sighting):
  cal       real-client captures of calibration sections with known motions (cl_* recordings: cal_motions, cal_cont,
            mlong at x1 and x5); truth = the served data
  cross     runs of consecutive chapter-1 lines seen in both くりあ (x1) and straightbet (x5): both sightings; no truth,
            agreement between the two sources
usage:
  motion_traj.py set cal                     -> viewer/public/data/mcache_cal.json
  motion_traj.py set cross <part> <seed>     -> viewer/public/data/mcache_cross<part>.json (0 tune, 1 held out)
  motion_traj.py score <cache.bin> [...]     -> the tuning report
  motion_traj.py evalsets <set results (shard globs)>   the scoring variants on the evaluation sets
  motion_traj.py check <motions.json>        sanity of a production run (run.mjs detect "motions=traj..."): fails when
                                             one act wins most lines, hypotheses score alike (renders broke), or lines
                                             are missing their act hypotheses
"""
import collections, glob, json, os, random, struct, sys

try:
    import numpy as np                      # (score only; `check` runs under run.mjs's system python)
except ImportError:
    np = None

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
DATA = os.path.join(ROOT, 'viewer', 'public', 'data')
DETECT = os.path.join(ROOT, 'archive', 'detect')
CAL = os.path.join(ROOT, 'archive', 'calibration')
NL = '\n'


def speed_of(video):
    return 5 if video.endswith('_x5') else 1        # straightbet played at x1 (docs/notes/straightbet-speed.md)


def source_of(video):
    """'x5' (real-client captures in the speed mode), 'cl' (real-client captures at x1), 'sb' (straightbet), 'kr' (くりあ)."""
    return 'x5' if video.endswith('_x5') else 'cl' if video.startswith('cl_') else 'sb' if video.startswith(('sb_', 'st_')) else 'kr'


def reference(video):
    return json.load(open(os.path.join(DATA, 'reference', video + '.json'), encoding='utf-8'))


def state_of(card, motion):
    m = (motion or '').strip().lower()
    p = f'ac_{card.lower()}_'
    return m[len(p):] if m.startswith(p) else None


# ---------------------------------------------------------------- sets

def set_cal():
    """Calibration captures: every line with one card, truth = its served motion ('' = none: the previous carries on;
    a card that has just come on shows its idle loop)."""
    out = []
    for ref_path in sorted(glob.glob(os.path.join(CAL, 'reference', 'cl_*.json'))):
        video = os.path.basename(ref_path)[:-5]
        cap = video[3:]
        meta_p = os.path.join(ROOT, 'archive', 'client_caps', cap, 'meta.json')
        if not os.path.exists(meta_p) or not os.path.exists(os.path.join(DATA, 'reference', video + '.json')):
            continue
        scen = json.load(open(os.path.join(ROOT, json.load(open(meta_p, encoding='utf-8'))['play']['scenario']), encoding='utf-8'))
        if not any(x['motion'] for x in scen):
            continue
        by_id = {x['scenario_id']: x for x in scen}
        prev_cast = []
        for ln in json.load(open(ref_path, encoding='utf-8'))['lines']:
            x = by_id[ln['scenario_id']]
            cast = [c.strip() for c in x['character'].split(NL) if c.strip()]
            motions = (x['motion'].split(NL) + [''] * len(cast))[:len(cast)]
            # mlong_x5: SPEED came on during line 2 (M02), so x5 truth starts at line 3
            if len(cast) == 1 and not (cap == 'mlong_x5' and x['scenario_id'] <= 2):
                c = cast[0]
                truth = state_of(c, motions[0]) or ('carry' if c in prev_cast else 'idle')
                out.append({'key': f"{video}|{ln['t']}", 'video': video, 't': ln['t'], 'end': ln['end'], 'card': c,
                            'bg': x['bg_picture'], 'file': cap, 'sid': x['scenario_id'],
                            'truth': truth, 'set': cap})
            prev_cast = cast
    return out


def section_lines():
    for f in sorted(glob.glob(os.path.join(DATA, 'scenario', 'ch001_*.json'))):
        yield os.path.basename(f), json.load(open(f, encoding='utf-8'))


def set_cross(n_runs, seed, run_len=4):
    """Runs of run_len consecutive lines (in scenario order and in both recordings' timelines), each with a confident
    card and seen in a くりあ and a straightbet recording: both sightings. (Only 27% of consecutive lines keep their
    card, so runs may change cards; carry is scored where the card stays.)"""
    refs = {}

    def timeline(video):
        if video not in refs:
            r = reference(video)['lines']
            refs[video] = ({round(l['t'], 2): i for i, l in enumerate(r)}, r)
        return refs[video]

    runs = []
    for fname, lines in section_lines():
        cur = []
        for x in lines:
            s = x.get('_src') or {}
            cp = s.get('copies') or []
            krs = [c for c in cp if not c['video'].startswith(('sb_', 'st_'))]
            sbs = [c for c in cp if c['video'].startswith(('sb_', 'st_'))]
            # follow the recordings the run is in (a line has up to 4 sightings)
            kr = next((c for c in krs if cur and c['video'] == cur[-1]['kr']['video']), krs[0] if krs else None)
            sb = next((c for c in sbs if cur and c['video'] == cur[-1]['sb']['video']), sbs[0] if sbs else None)
            ok = bool(s.get('card') and kr and sb and x['scenario_type'] != 4 and not x.get('video'))
            if ok and cur:
                p = cur[-1]
                for a, b in ((p['kr'], kr), (p['sb'], sb)):     # the next line of the same recording
                    idx, r = timeline(a['video'])
                    i = idx.get(round(a['t'], 2))
                    j = idx.get(round(b['t'], 2))      # (straightbet's timelines hold extra entries between lines)
                    if b['video'] != a['video'] or i is None or j is None or not 0 < j - i <= 3 or b['t'] - a['t'] > 30:
                        ok = False
            if not ok:
                if len(cur) >= run_len:
                    runs.append((fname, cur))
                cur = []
                if s.get('card') and kr and sb:
                    cur = [{'x': x, 'kr': kr, 'sb': sb, 'card': s['card']}]
                continue
            cur.append({'x': x, 'kr': kr, 'sb': sb, 'card': s['card']})
        if len(cur) >= run_len:
            runs.append((fname, cur))
    rnd = random.Random(seed)
    pick = []
    for fname, r in runs:                                 # one window per run, at random
        k = rnd.randrange(len(r) - run_len + 1)
        pick.append((fname, r[k:k + run_len]))
    rnd.shuffle(pick)
    pick = pick[n_runs::2]                                # n_runs = part: 0 tune, 1 held out (disjoint halves)
    out = []
    for run_id, (fname, r) in enumerate(pick):
        for side in ('kr', 'sb'):
            for i, ln in enumerate(r):
                c = ln[side]
                idx, tl = timeline(c['video'])
                end = tl[idx[round(c['t'], 2)]].get('end')
                out.append({'key': f"{c['video']}|{c['t']}", 'video': c['video'], 't': c['t'], 'end': end, 'card': ln['card'],
                            'bg': ln['x']['bg_picture'], 'file': fname, 'sid': ln['x']['scenario_id'], 'run': f'{run_id}{side}',
                            'pos': i, 'side': side})
    return out, len(runs)


# ---------------------------------------------------------------- cache

def load(paths):
    entries = []
    for p in paths:
        for q in sorted(glob.glob(p)) or [p]:
            b = open(q, 'rb').read()
            n = struct.unpack('<I', b[:4])[0]
            h = json.loads(b[4:4 + n].decode('utf-8'))
            data = np.frombuffer(b[4 + n:], dtype='<i2')
            for e in h['entries']:
                if e.get('skipped'):
                    continue
                K = len(e['moments'])
                e['rows'] = {r['label'] + ('' if r['kind'] == 'act' else '@loop'): {
                    **r, 'S': data[r['offset']:r['offset'] + r['n'] * 2 * K].reshape(r['n'], 2, K).astype(np.float32) / 10000}
                    for r in e['rows']}
                e['g'] = np.array([m['g'] for m in e['moments']])
                entries.append(e)
            step = h['step']
    return entries, step


class Scorer:
    def __init__(self, step=0.1, region=0, offset=0.0, kmax=8, gmax=9.0, free_loops=True, card_on=0.3):
        self.step, self.region, self.offset, self.kmax, self.gmax = step, region, offset, kmax, gmax
        self.free_loops = free_loops
        self.card_on = card_on          # game s more where the card has just come on (motion_traj.js CARD_ON)
        self._new = False

    def off(self, e):
        # a dict: keyed by source ('kr', 'sb', 'cl', 'x5'), else by speed (1, 5)
        if not isinstance(self.offset, dict):
            return self.offset
        return self.offset.get(source_of(e['video']), self.offset.get(speed_of(e['video']), 0.0))

    def S(self, r):
        return r['S'].mean(axis=1) if self.region == 2 else r['S'][:, self.region, :]

    def moments(self, e):
        g = e['g'][:self.kmax] + self.off(e) + (self.card_on if self._new else 0.0)
        keep = g <= self.gmax
        return np.flatnonzero(keep), g[keep]

    def loop_row(self, e, state):
        return e['rows'].get(state + '@loop')

    def chain_score(self, e, act, ks, g):
        """Mean score of act's chain at game times g (moments ks); beyond the act row, its terminal loop."""
        r = e['rows'][act]
        S = self.S(r)
        n = r['n']
        out = np.empty(len(ks))
        last = r['segs'][-1]
        loop = self.loop_row(e, last[0])
        for i, (k, gg) in enumerate(zip(ks, g)):
            j = int(round(gg / self.step))
            if j < n:
                out[i] = S[max(j, 0), k]
            elif loop is not None:
                ph = int(round((gg - last[1]) / self.step)) % loop['n']
                out[i] = self.S(loop)[ph, k]
            else:
                out[i] = S[n - 1, k]
        return out.mean()

    def loop_score(self, e, state, ks, g):
        r = self.loop_row(e, state)
        if r is None:
            return None, None
        S = self.S(r)
        n = r['n']
        best = (-2, 0)
        for ph in range(n):
            idx = (np.round(g / self.step).astype(int) + ph) % n
            s = S[idx, ks].mean()
            if s > best[0]:
                best = (s, ph)
        return best

    def hypotheses(self, e, prev=None):
        """{label: score}; prev = (act, elapsed game s at this line's start) of the previous line's motion, same card."""
        self._new = bool(prev and prev[0] == 'new')
        ks, g = self.moments(e)
        if not len(ks):
            return {}
        h = {}
        for label, r in e['rows'].items():
            if r['kind'] == 'act':
                h[label] = self.chain_score(e, label, ks, g)
        s, _ = self.loop_score(e, 'act_normal_w', ks, g)
        if s is not None:
            h['idle'] = s
        if prev and prev[0] == 'new':
            pass                                         # only 'idle' for no new act
        elif prev and prev[0] in e['rows']:
            h['carry'] = self.chain_score(e, prev[0], ks, g + prev[1])
        elif prev and prev[0] == 'idle':
            h['carry'] = h.get('idle', -2)
        elif prev is None and self.free_loops:
            # the previous line is unknown (the first of a run): any act's loop at any phase
            best = max((self.loop_score(e, r['label'], ks, g)[0] for r in e['rows'].values() if r['kind'] == 'loop'),
                       default=None)
            if best is not None:
                h['loop'] = best
        return h


def decide(h, margin=0.0):
    """Best hypothesis, and its lead over the best one of another class (carry and idle are one class: no new act)."""
    if not h:
        return None, 0
    order = sorted(h.items(), key=lambda kv: -kv[1])
    best = order[0][0]
    other = next((v for k, v in order[1:] if cls(k) != cls(best)), -2)    # (cls: module level)
    return best, order[0][1] - other


def run_sequence(sc, seq, margin):
    """Decide a recording's consecutive sightings in order, carrying the previous decision (as detection does)."""
    out = []
    prev = None                                          # (act or 'idle', start time in game s on the recording clock)
    for e in seq:
        sp = speed_of(e['video'])
        pv = None                                        # unknown: the first of a run, or after an undecided line
        if prev and prev[2] == e['card']:
            pv = (prev[0], (e['t'] - prev[1]) * sp)
        elif prev or (out and out[-1][0]['card'] != e['card']):
            pv = ('new', 0)                              # the card has just come on: its idle loop (Stage.setCharacter)
        h = sc.hypotheses(e, pv)
        best, lead = decide(h)
        out.append((e, best, lead, h))
        if best in ('carry', 'loop'):
            if best == 'loop':
                prev = None                              # some loop, phase unknown
        elif best == 'idle':
            prev = ('idle', e['t'], e['card'])
        elif best:
            prev = (best, e['t'], e['card'])
        if best is None:
            prev = None
    return out


def cls(label):
    return 'none' if label in ('carry', 'idle', 'loop') else label


def sequences(entries):
    """Consecutive sightings of one recording (cal sets: whole captures; cross: runs), in time order."""
    by = collections.defaultdict(list)
    for e in entries:
        by[e.get('run') or e['video']].append(e)
    for v in by.values():
        v.sort(key=lambda e: e['t'])
    return by


def report(entries, sc, margin=0.03, show=False):
    seqs = sequences(entries)
    res = {}
    for k, seq in seqs.items():
        for e, best, lead, h in run_sequence(sc, seq, margin):
            res[e['key']] = (e, best, lead, h)
    out = {}
    # truth (calibration captures)
    for name in sorted({e.get('set') for e in entries if e.get('truth')}):
        rows = [r for r in res.values() if r[0].get('set') == name]
        ok = sum(cls(r[1]) == cls(r[0]['truth']) for r in rows)
        conf = [r for r in rows if r[2] >= margin]
        okc = sum(cls(r[1]) == cls(r[0]['truth']) for r in conf)
        out[name] = (ok, len(rows), okc, len(conf))
        if show:
            for r in rows:
                if cls(r[1]) != cls(r[0]['truth']):
                    print(f"   {name} {r[0]['sid']:>3} truth {r[0]['truth']:<22} got {r[1]:<22} lead {r[2]:.3f}")
    # cross-source agreement: the same line's kr and sb sightings
    pairs = collections.defaultdict(dict)
    for e, best, lead, h in res.values():
        if e.get('side'):
            pairs[(e['file'], e['sid'])][e['side']] = (best, lead, e)
    agree = n = agree_c = n_c = 0
    for p in pairs.values():
        if len(p) < 2:
            continue
        n += 1
        same = cls(p['kr'][0]) == cls(p['sb'][0])
        agree += same
        if p['kr'][1] >= margin and p['sb'][1] >= margin:
            n_c += 1
            agree_c += same
    if n:
        out['cross'] = (agree, n, agree_c, n_c)
    return out, res


def check(path, variant='v0'):
    """Count what the production run decided before trusting it (CLAUDE.md: a histogram for every detector): the
    reference-or-only sighting of each line, for one scoring variant. Fails when one act wins most lines, hypotheses
    score alike (renders broke), or lines lack their act hypotheses."""
    d = json.load(open(path, encoding='utf-8'))
    lines = [r for v in d.values() for r in v]
    skipped = sum(1 for r in lines if r.get('skipped'))
    rows = [r['sightings'][0]['v'][variant] for r in lines if not r.get('skipped')]
    multi = collections.Counter(len(r['sightings']) for r in lines if not r.get('skipped'))
    print(f'skipped (no motions load): {skipped}; sightings per line {dict(sorted(multi.items()))}')
    best = collections.Counter('none:' + r['best'] if r['best'] in ('carry', 'idle', 'loop') else 'act' for r in rows)
    acts = collections.Counter(r['best'] for r in rows if r['best'] not in ('carry', 'idle', 'loop'))
    tied = [(sec, r['scenario_id']) for sec, v in d.items() for r in v if not r.get('skipped')
            and len(h := r['sightings'][0]['v'][variant]['hyps']) > 4 and len(set(h.values())) <= 2]
    alike = len(tied)
    few = sum(1 for r in rows if len([k for k in r['hyps'] if k not in ('carry', 'idle', 'loop')]) < 3)
    leads = sorted(r['lead'] for r in rows)
    q = lambda f: leads[int(f * (len(leads) - 1))] if leads else 0
    top, top_n = acts.most_common(1)[0] if acts else ('-', 0)
    n_act = sum(acts.values())
    print(f'{variant}: {len(rows)} lines; decisions {dict(best)}; top act {top} {top_n}/{n_act}; hypotheses alike {alike}; '
          f'under 3 acts {few}; lead quartiles {q(0.25):.4f} {q(0.5):.4f} {q(0.75):.4f}')
    print('acts', acts.most_common(12))
    if tied:
        # broken renders tie every line; a stray tie is one line's card not on the frame (2026-11-22: 3049:230, a
        # 1.2 s line of the thin guard read 1 s in, on the governor's card that follows). Listed for the card review
        print('hypotheses alike on', ', '.join(f'{s}:{i}' for s, i in tied[:20]), '(a wrong card?)')
    # (2026-11-29) one act's share means something over a run, not over a handful of acts (4061's rebuilt lines under a
    # dream vignette: one confident card, one act, 1/1); under 20 acts the share is not judged
    ok = rows and alike <= 0.001 * len(rows) and few <= 0.025 * len(rows) and (n_act < 20 or top_n / n_act < 0.4)
    print('check', 'passed' if ok else 'FAILED')
    return 0 if ok else 1


def combine(results):
    """One decision from several sightings of a line: per class (each act; 'none' = carry, idle or loop), the best
    hypothesis of the class in each sighting, averaged over the sightings that have the class. Returns (best class,
    lead over the next class)."""
    per = collections.defaultdict(list)
    for r in results:
        best = {}
        for k, v in r['hyps'].items():
            c = cls(k)
            best[c] = max(best.get(c, -2), v)
        for c, v in best.items():
            per[c].append(v)
    n = len(results)
    sc = {c: sum(v) / len(v) for c, v in per.items() if len(v) == n}
    order = sorted(sc.items(), key=lambda kv: -kv[1])
    if not order:
        return None, 0
    return order[0][0], order[0][1] - (order[1][1] if len(order) > 1 else -2)


def evalsets(paths, variants=('v0', 'w', 'd', 'dw'), leads=(0, 0.005, 0.01, 0.015, 0.02, 0.03)):
    variants = os.environ.get('VARIANTS', ','.join(variants)).split(',')
    leads = [float(x) for x in os.environ['LEADS'].split(',')] if os.environ.get('LEADS') else leads
    """The variants on the evaluation sets (motion_run.js set mode): real-client truth, cross-source agreement per half
    (tuning cross0, held-out cross1), and the combined decision of the x1 and x5 captures of the same lines."""
    E = [e for p in paths for q in sorted(glob.glob(p)) if not q.endswith('.timing.json') for e in json.load(open(q, encoding='utf-8'))['entries'] if e.get('v')]
    print(len(E), 'sightings scored')
    for v in variants:
        print(f'== {v}')
        for L in leads:
            row = []
            for name, pick in (('x1', lambda e: e.get('truth') and e['set'] != 'mlong_x5'), ('x5', lambda e: e.get('set') == 'mlong_x5')):
                T = [e for e in E if pick(e)]
                c = [e for e in T if e['v'][v]['lead'] >= L]
                ok = sum(cls(e['v'][v]['best']) == cls(e['truth']) for e in c)
                row.append(f'{name} {ok}/{len(c)} of {len(T)}')
            for half in ('cross0', 'cross1'):
                pairs = collections.defaultdict(dict)
                for e in E:
                    if e.get('set') == half:
                        pairs[(e['file'], e['sid'])][e['side']] = e['v'][v]
                P = [p for p in pairs.values() if len(p) == 2]
                c = [p for p in P if min(p['kr']['lead'], p['sb']['lead']) >= L]
                ok = sum(cls(p['kr']['best']) == cls(p['sb']['best']) for p in c)
                cov = [sum(p[sd]['lead'] >= L for p in P) / max(1, len(P)) for sd in ('kr', 'sb')]
                row.append(f'{half} {ok}/{len(c)} (cov kr {cov[0]:.2f} sb {cov[1]:.2f})')
            # combined: the x1 and x5 captures of the mlong lines
            by = collections.defaultdict(dict)
            for e in E:
                if e.get('set') in ('mlong_x1', 'mlong_x5'):
                    by[e['sid']][e['set']] = e
            P = [p for p in by.values() if len(p) == 2]
            comb = [(combine([p['mlong_x1']['v'][v], p['mlong_x5']['v'][v]]), p['mlong_x1']['truth']) for p in P]
            c = [(b, t) for (b, ld), t in comb if ld >= L]
            ok = sum(b == cls(t) for b, t in c)
            row.append(f'combined x1+x5 {ok}/{len(c)} of {len(P)}')
            print(f'  lead {L:.3f}: ' + ' | '.join(row))


def choice_lines():
    """(file, scenario id) of the lines that end in a choice (more than one branch): their overlay covers the card's
    lower half early at x5."""
    out = set()
    for f in glob.glob(os.path.join(DATA, 'scenario', 'ch*_s*.json')):
        if f.endswith('.videos.json'):
            continue
        for x in json.load(open(f, encoding='utf-8')):
            if len(x.get('branch_list') or []) > 1:
                out.add((os.path.basename(f), x['scenario_id']))
    return out


def redecide(e, v, drop_ui, choices):
    """A sighting's decision from its per-moment scores (km), optionally without the late moments of a choice line (only
    the first 3 kept: game 0.3-0.8 s)."""
    km = e['v'][v]['km']
    keep = None
    if drop_ui and (e.get('file'), e.get('sid')) in choices:
        keep = 3
    hyps = {h: (sum(pm[:keep]) / len(pm[:keep])) for h, pm in km.items() if pm[:keep]}
    order = sorted(hyps.items(), key=lambda kv: -kv[1])
    best = order[0][0]
    other = next((x for k, x in order[1:] if cls(k) != cls(best)), -2)
    return best, order[0][1] - other


def evalnoise(paths, coverages=(0.4, 0.5, 0.6, 0.7, 0.8)):
    """The noise-reduction variants (motion_run.js set mode) at matched coverage. For each target share of confident
    sightings, per speed the lead threshold reaching it on the tuning half (cross0) is taken; then reported: cross0 and
    held-out (cross1) agreement of the lines whose two sightings are both confident, the coverage reached on cross1, and
    the real-client truth at those thresholds (x1 captures, mlong_x5)."""
    E = [e for p in paths for q in sorted(glob.glob(p)) if not q.endswith('.timing.json')
         for e in json.load(open(q, encoding='utf-8'))['entries'] if e.get('v')]
    choices = choice_lines()
    variants = os.environ.get('VARIANTS', 'v0,b,cn,n,a,all').split(',')
    print(len(E), 'sightings;', sum((e.get('file'), e.get('sid')) in choices for e in E), 'on choice lines')
    for v in variants:
        for drop in (False, True):
            D = {id(e): redecide(e, v, drop, choices) for e in E}
            sp = lambda e: 5 if e['video'].startswith('sb_') or e['video'].endswith('_x5') else 1
            print(f"== {v}{' +u' if drop else ''}")
            for c in coverages:
                th = {}
                for speed in (1, 5):
                    leads = sorted((D[id(e)][1] for e in E if e.get('set') == 'cross0' and sp(e) == speed), reverse=True)
                    th[speed] = leads[min(len(leads) - 1, int(c * len(leads)))]
                row = [f'cov {c:.1f} (L x1 {th[1]:.4f} x5 {th[5]:.4f})']
                for half in ('cross0', 'cross1'):
                    pairs = collections.defaultdict(dict)
                    for e in E:
                        if e.get('set') == half:
                            pairs[(e['file'], e['sid'])][e['side']] = D[id(e)]
                    P = [p for p in pairs.values() if len(p) == 2]
                    cc = [p for p in P if p['kr'][1] >= th[1] and p['sb'][1] >= th[5]]
                    ok = sum(cls(p['kr'][0]) == cls(p['sb'][0]) for p in cc)
                    cov = (sum(p['kr'][1] >= th[1] for p in P) + sum(p['sb'][1] >= th[5] for p in P)) / (2 * max(1, len(P)))
                    row.append(f'{half} {ok}/{len(cc)} cov {cov:.2f}')
                for name, pick in (('x1', lambda e: e.get('truth') and e['set'] != 'mlong_x5'), ('x5', lambda e: e.get('set') == 'mlong_x5')):
                    T = [e for e in E if pick(e)]
                    cc = [e for e in T if D[id(e)][1] >= th[sp(e)]]
                    row.append(f"{name} {sum(cls(D[id(e)][0]) == cls(e['truth']) for e in cc)}/{len(cc)} of {len(T)}")
                print('  ' + ' | '.join(row))


N_EARLY = 8          # MOTION_G (motion_traj.js); the moments after them are LATE_G, in order, while the line is up


def decide_km(km, sel):
    """Decision from per-moment scores over the moments sel picks (a slice); (best, lead over another class, n)."""
    hyps = {h: sum(pm[sel]) / len(pm[sel]) for h, pm in km.items() if pm[sel]}
    if not hyps:
        return None, 0, 0
    order = sorted(hyps.items(), key=lambda kv: -kv[1])
    best = order[0][0]
    other = next((x for k, x in order[1:] if cls(k) != cls(best)), -2)
    return best, order[0][1] - other, len(next(iter(km.values()))[sel])


def tie_rule(km, rule):
    """A sighting's (best, lead) under a tiebreak rule:
      early      the first N_EARLY moments (the production design before this pass)
      all        every moment
      tie:T      early; a close call (early lead < T) with late moments is decided on every moment
      late:T     early; a close call is decided on the late moments alone (when there are at least 2)"""
    early = decide_km(km, slice(0, N_EARLY))
    if rule == 'early':
        return early[:2]
    if rule == 'all':
        return decide_km(km, slice(None))[:2]
    kind, T = rule.split(':')
    if early[1] >= float(T):
        return early[:2]
    late = decide_km(km, slice(N_EARLY, None))
    if late[2] < (1 if kind == 'tie' else 2):
        return early[:2]
    return decide_km(km, slice(None))[:2] if kind == 'tie' else late[:2]


def evaltie(paths, coverages=(0.4, 0.5, 0.6, 0.7, 0.8)):
    """The later-frame tiebreak (LATE_G) at matched coverage, as evalnoise: per speed the lead threshold reaching each
    coverage on the tuning half (cross0), then cross0 / held-out cross1 agreement and the real-client truth."""
    E = [e for p in paths for q in sorted(glob.glob(p)) if not q.endswith('.timing.json')
         for e in json.load(open(q, encoding='utf-8'))['entries'] if e.get('v')]
    v = os.environ.get('VARIANT', 'v0')
    sp = lambda e: 5 if e['video'].startswith('sb_') or e['video'].endswith('_x5') else 1
    nk = collections.Counter((sp(e), min(len(next(iter(e['v'][v]['km'].values()))), 12)) for e in E)
    print(len(E), 'sightings; moments per sighting (speed, n):', sorted(nk.items()))
    rules = os.environ.get('RULES', 'early,all,tie:0.005,tie:0.01,tie:0.02,late:0.005,late:0.01,late:0.02').split(',')
    for rule in rules:
        D = {id(e): tie_rule(e['v'][v]['km'], rule) for e in E}
        changed = sum(D[id(e)][0] != tie_rule(e['v'][v]['km'], 'early')[0] for e in E)
        print(f'== {rule} ({changed} sightings change their best)')
        for c in coverages:
            th = {}
            for speed in (1, 5):
                leads = sorted((D[id(e)][1] for e in E if e.get('set') == 'cross0' and sp(e) == speed), reverse=True)
                th[speed] = leads[min(len(leads) - 1, int(c * len(leads)))]
            row = [f'cov {c:.1f} (L x1 {th[1]:.4f} x5 {th[5]:.4f})']
            for half in ('cross0', 'cross1'):
                pairs = collections.defaultdict(dict)
                for e in E:
                    if e.get('set') == half:
                        pairs[(e['file'], e['sid'])][e['side']] = D[id(e)]
                P = [p for p in pairs.values() if len(p) == 2]
                cc = [p for p in P if p['kr'][1] >= th[1] and p['sb'][1] >= th[5]]
                ok = sum(cls(p['kr'][0]) == cls(p['sb'][0]) for p in cc)
                row.append(f'{half} {ok}/{len(cc)}')
            for name, pick in (('x1', lambda e: e.get('truth') and e['set'] != 'mlong_x5'), ('x5', lambda e: e.get('set') == 'mlong_x5')):
                T = [e for e in E if pick(e)]
                cc = [e for e in T if D[id(e)][1] >= th[sp(e)]]
                row.append(f"{name} {sum(cls(D[id(e)][0]) == cls(e['truth']) for e in cc)}/{len(cc)} of {len(T)}")
            print('  ' + ' | '.join(row))
        # at the production leads (apply_detections.D6_LEAD), every sighting: truth and cross agreement
        L = {1: 0.015, 5: 0.01}
        row = []
        for name, pick in (('x1', lambda e: e.get('truth') and e['set'] != 'mlong_x5'), ('x5', lambda e: e.get('set') == 'mlong_x5')):
            T = [e for e in E if pick(e)]
            cc = [e for e in T if D[id(e)][1] >= L[sp(e)]]
            row.append(f"{name} {sum(cls(D[id(e)][0]) == cls(e['truth']) for e in cc)}/{len(cc)} of {len(T)}; all {sum(cls(D[id(e)][0]) == cls(e['truth']) for e in T)}/{len(T)}")
        for half in ('cross0', 'cross1'):
            pairs = collections.defaultdict(dict)
            for e in E:
                if e.get('set') == half:
                    pairs[(e['file'], e['sid'])][e['side']] = D[id(e)]
            P = [p for p in pairs.values() if len(p) == 2]
            cc = [p for p in P if p['kr'][1] >= L[1] and p['sb'][1] >= L[5]]
            row.append(f"{half} {sum(cls(p['kr'][0]) == cls(p['sb'][0]) for p in cc)}/{len(cc)} of {len(P)}")
        print('  at production leads: ' + ' | '.join(row))


def main():
    cmd = sys.argv[1]
    if cmd == 'evaltie':
        return evaltie(sys.argv[2:])
    if cmd == 'evalnoise':
        return evalnoise(sys.argv[2:])
    if cmd == 'evalsets':
        return evalsets(sys.argv[2:])
    if cmd == 'check':
        sys.exit(check(sys.argv[2]))
    if cmd == 'set':
        kind = sys.argv[2]
        if kind == 'cal':
            out = set_cal()
            name = 'mcache_cal.json'
            print(collections.Counter(e['set'] for e in out))
        else:
            n_runs, seed = int(sys.argv[3]), int(sys.argv[4])
            out, total = set_cross(n_runs, seed)
            name = f'mcache_cross{n_runs}.json'
            print(f'{total} runs available; {len(out)} sightings')
        json.dump(out, open(os.path.join(DATA, name), 'w', encoding='utf-8'), ensure_ascii=False)
        print('wrote', name)
    elif cmd == 'score':
        entries, step = load(sys.argv[2:])
        print(len(entries), 'sightings')
        for region in (0, 1):
            for off in (-0.3, -0.2, -0.1, 0.0, 0.1, 0.2):
                sc = Scorer(step, region, off)
                out, _ = report(entries, sc)
                print(f"region {'face card'.split()[region]:<4} offset {off:+.1f}  " +
                      '  '.join(f'{k} {a}/{b} ({c}/{d})' for k, (a, b, c, d) in out.items()))


if __name__ == '__main__':
    main()
