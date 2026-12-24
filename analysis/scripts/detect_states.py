"""Which face / motion a card shows, and its option layer (a collar off): the gradient state matcher (2026-11-25,
docs/notes/match-algorithms.md). Every pose of the model, rendered once without a background, against the line's frames
inside the card's own mask, on log-luminance gradients (a background's light is a slow gain, which they do not see).

  1 first   one shift of the card per line; GMSD of card and face along trajectories: each act from its start, each held
            loop at its own speed, each face layer on the idle body. Accepted with a lead over every state that looks different.
  2 wide    not accepted: every pose's face at its own best position (FFT).
  3 combo   body of one act under another's face layer.
  tie       the fit is good, the lead is not;   review: no pose fits (the list of chapter_report.py);   empty: no face there
Options: a model's option clips compared with the plain card where the two differ, decided over a section's run of lines.

The card is card_tags.json's where it decided, else the published one. Needs the frame store (frame_store.py build).
Output archive/detect/states.json {lines: {key: {section, sid, card, how, state, kind, motion, body, fit, lead, label, llead,
alike, alts, options}}}; apply_detections.apply_states turns them into motions.

usage (global python, torch): detect_states.py <N | section file ...> [--redo [--changed]]"""
import collections, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, torch, torch.nn.functional as F
import matcher_lib as ml

D = 'cuda' if torch.cuda.is_available() else 'cpu'
H, W, Y0, Y1 = 208, 164, 30, 192
OUT = os.path.join(ml.CACHE, 'states')
LEAD1, FIT1, FIT2, LEAD2, COMBO_GAIN, EMPTY_FIT, ALIKE = .015, -.45, .93, .01, .015, .35, .90
TAU = np.round(np.arange(-.5, .81, .1), 1)
ACCEPT = ('first', 'wide', 'combo')
OPT_PX, OPT_GAIN, OPT_SWITCH = 60, .05, .25      # an option's smallest visible area (half px); Viterbi evidence offset, switch cost

gk = torch.tensor([1., 2., 1.], device=D) / 4


def smooth(x):
    c = x.shape[1]
    return F.conv2d(F.conv2d(x, gk.view(1, 1, 1, 3).expand(c, 1, 1, 3), padding=(0, 1), groups=c),
                    gk.view(1, 1, 3, 1).expand(c, 1, 3, 1), padding=(1, 0), groups=c)


def grad(x):
    k = torch.tensor([[1., 0, -1]] * 3, device=D).view(1, 1, 3, 3) / 3
    return torch.cat((F.conv2d(x, k, padding=1), F.conv2d(x, k.transpose(2, 3), padding=1)), 1)


def target(lum):                 # [n,1,H,W] luminance 0..255
    return grad(smooth(torch.log(lum + 20)))


face = torch.zeros(1, 1, H, W, device=D)
face[:, :, 30:128, 31:133] = 1


# ---- poses and their renders
def names(cid, part):
    return [a.replace(f'ac_{cid}_', '') for a in ml.models()[cid] if part in a]


def face_names(cid):
    f = [x for x in names(cid, '_face_') if not re.match('face_(talk|cheek|option|normal_w)', x)]
    b = [x for x in f if not x.endswith('_w')]
    return b + [x for x in f if x.endswith('_w') and x[:-2] not in b]


def pose_list(cid, var):
    acts = names(cid, '_act_')
    base, loops = [a for a in acts if not a.endswith('_w')], [a for a in acts if a.endswith('_w')]
    if var == 'X':
        return [[a, g, {}, f] for a in base for f in face_names(cid) if f[5:].replace('_w', '') != a[4:] for g in (2.0, 4.0)]
    if var == 'O':                # the option test: the idle body and a few held acts
        return [['act_normal_w', g] for g in (0, 1.5) if 'act_normal_w' in loops] + [[a, 3.2] for a in base[:6]]
    G = [round(.1 * k, 1) for k in range(25)] + [2.8, 3.2, 4.0, 5.0]
    P = [[a, g, {}] for a in base for g in G]
    P += [[a, round(.25 * k if a == 'act_normal_w' else .5 * k, 2), {}] for a in loops for k in range(16 if a == 'act_normal_w' else 8)]
    if 'act_normal_w' in loops:
        P += [['act_normal_w', g, {}, f] for f in face_names(cid) for g in (1.0, 2.5, 4.0)]
    return P


def job(cid, var, opts=()):
    name = f'{var}_{cid}' + ''.join('-' + o for o in opts)
    j = {'name': name, 'id': cid, 'bgs': ['nop'], 'poses': pose_list(cid, var), 'half': 1}
    if opts:
        j['option'] = [f'AC_{cid}_{o}' for o in opts]
    return j


def atlas_path(j):
    return os.path.join(OUT, 'atlas', j['name'] + '.npz')


def render(jobs):
    """Render the atlases that are not there (or whose pose list changed), a few models at a time."""
    os.makedirs(os.path.join(OUT, 'atlas'), exist_ok=True)
    todo = []
    for j in jobs:
        p = atlas_path(j)
        if not j['poses']:
            continue
        if os.path.exists(p):
            with np.load(p) as d:
                if str(d['key']) == repr(j['poses']):
                    continue
        todo.append(j)
    while todo:
        b, n = [], 0
        while todo and (not b or n + len(todo[0]['poses']) <= 12000):
            b.append(todo.pop(0))
            n += len(b[-1]['poses'])
        t = time.time()
        ml.dump(b, 'states')
        for j in b:
            x = ml.parts(j, 'nop').reshape(len(j['poses']), H, W, 3)
            p = atlas_path(j)
            with open(p + '.tmp', 'wb') as f:
                np.savez(f, x=x, key=repr(j['poses']))
            os.replace(p + '.tmp', p)
        print(f'  rendered {len(b)} atlases, {n} poses in {time.time() - t:.0f} s; {len(todo)} to go', flush=True)


def load(j):
    """G [n][2][h][w] gradients, zero outside the eroded card mask, and M [n][1][h][w]."""
    with np.load(atlas_path(j)) as d:
        x = torch.from_numpy(d['x'])
    G, M = [], []
    for c in range(0, len(x), 64):
        y = x[c:c + 64].to(D).float().permute(0, 3, 1, 2)
        m = (y[:, 2:] > 240).float()
        m = -F.max_pool2d(-m, 5, 1, 2)
        G.append((target((y[:, :1] * 256 + y[:, 1:2]) / 256) * m)[:, :, Y0:Y1])
        M.append(m[:, :, Y0:Y1])
    return torch.cat(G), torch.cat(M)


# ---- scores
def corr(G, M, t):                # the whole card's gradient correlation, t [2][h][w]
    n = len(G)
    T = t.reshape(-1)
    return (G.reshape(n, -1) @ T) / ((G ** 2).sum((1, 2, 3)) * (M.reshape(n, -1) @ (t ** 2).sum(0).reshape(-1))).sqrt().clamp(min=1e-9)


def gmsd(G, M, mr, t, fm=face, C=0.0004):  # -(gradient-magnitude similarity deviation) of card plus face
    mt = (t ** 2).sum(0, keepdim=True)[None].sqrt()
    q = (2 * mr * mt + C) / (mr * mr + mt * mt + C)
    out = 0
    for w in (M, M * fm[:, :, Y0:Y1]):
        s = w.sum((2, 3)).clamp(min=1)
        mu = (q * w).sum((2, 3)) / s
        out = out - (((q * q * w).sum((2, 3)) / s - mu ** 2).clamp(min=0).sqrt())[:, 0]
    return out


def search(G, M, t, RY, RX, w=1):
    """Masked correlation of every template over shifts: [n][k][2RY+1][2RX+1]. t [k][2][H][W]; templates are rows Y0..Y1."""
    size, off, out = (256, 256), 24, []
    T = t[:, :, Y0 - off:]
    tf, t2 = torch.fft.rfft2(T, size), torch.fft.rfft2((T ** 2).sum(1), size)
    ys, xs = torch.arange(off - RY, off + RY + 1, device=D) % 256, torch.arange(-RX, RX + 1, device=D) % 256
    for c in range(0, len(G), 48):
        g, m = G[c:c + 48] * w, (M[c:c + 48] * w)[:, 0]
        e = (g * g).sum((1, 2, 3)).clamp(min=1e-9)
        gf, mf = torch.fft.rfft2(g, size).conj(), torch.fft.rfft2(m, size).conj()
        r = []
        for k in range(len(T)):
            num = torch.fft.irfft2((gf * tf[k][None]).sum(1), size)
            den = torch.fft.irfft2(mf * t2[k][None], size).clamp(min=1e-6)
            r.append((num / (den * e[:, None, None]).sqrt())[:, ys][:, :, xs])
        out.append(torch.stack(r, 1))
    return torch.cat(out)


def face_search(G, M, t, fm=face):
    return search(G, M, t, 12, 14, fm[:, :, Y0:Y1]).amax((2, 3))


def shift_of(G, M, t):            # the card's shift on one frame
    top = corr(G[::2], M[::2], t[:, Y0:Y1]).topk(min(40, (len(G) + 1) // 2)).indices * 2
    s = search(G[top], M[top], t[None], 6, 4).amax((0, 1))
    k = int(s.argmax())
    return k // s.shape[1] - 6, k % s.shape[1] - 4


# ---- one model
def st(n):
    return re.sub(r'^(act|face)_', '', n).replace('_w', '')


_dur = {}


def duration(cid, n):
    if (cid, n) not in _dur:
        p = os.path.join(ml.ROOT, 'viewer', 'public', 'live2d', cid, 'motions', f'AC_{cid}_{n}.motion3.json')
        _dur[cid, n] = max(.5, ml.jload(p)['Meta']['Duration'])
    return _dur[cid, n]


def trim(v, q=.2):                # mean over frames without the worst share (blinks, effects)
    v = np.sort(v, -1)
    return v[..., int(v.shape[-1] * q):].mean(-1)


class Model:
    def __init__(self, cid, opts=()):
        self.cid = cid
        js, jx = job(cid, 'S', opts), job(cid, 'X', opts)
        render([js, jx])
        self.P, self.PX, self.jx = js['poses'], jx['poses'], jx
        self.G, self.M = load(js)
        m_avg = self.M.mean(0, keepdim=True)
        if (m_avg * face[:, :, Y0:Y1]).sum() < 0.25 * m_avg.sum():
            self.fm = torch.zeros(1, 1, H, W, device=D)
            self.fm[:, :, Y0:Y1, 16:148] = 1
        else:
            self.fm = face
        self.mr = (self.G ** 2).sum(1, keepdim=True).sqrt()
        d = collections.defaultdict(dict)
        for k, p in enumerate(self.P):
            d['F' if len(p) > 3 else 'L' if p[0].endswith('_w') else 'A', p[3] if len(p) > 3 else p[0]][p[1]] = k
        self.ix = {h: (np.array(sorted(v)), np.array([v[g] for g in sorted(v)])) for h, v in d.items()}
        # Restrict wide face_search to settled poses for acts (g >= 1.0 and face-similar to g=5.0)
        # so pre-expression transition frames (e.g. act_zetsubou@0.1s neutral face) cannot win on settled lines
        fg_all = (self.G * self.fm[:, :, Y0:Y1]).reshape(len(self.G), -1)
        fg_all = fg_all / fg_all.norm(dim=1, keepdim=True).clamp(min=1e-9)
        settled_idx = set()
        for (k, n), (g, ix) in self.ix.items():
            if k != 'A':
                settled_idx.update(int(x) for x in ix)
            else:
                c_end = (fg_all[ix] @ fg_all[int(ix[-1])]).cpu().numpy()
                keep = [int(ix[j]) for j in range(len(ix)) if g[j] >= 1.0 and c_end[j] >= 0.90]
                settled_idx.update(keep or [int(ix[-1])])
        sn_all = self.groups([st(p[3] if len(p) > 3 else p[0]) for p in self.P])
        self.sn_all = sn_all
        self.sn = {s_name: [idx for idx in idxs if idx in settled_idx]
                   for s_name, idxs in sn_all.items() if any(idx in settled_idx for idx in idxs)}
        # states whose settled pictures coincide
        rep = {}
        for (k, n), (g, ix) in self.ix.items():
            rep.setdefault(st(n), int(ix[-1] if k == 'A' else ix[len(ix) // 4]))
        ns = list(rep)
        g = fg_all[[rep[n] for n in ns]]
        c = (g @ g.T).cpu().numpy()
        self.eq = {(a, b) for i, a in enumerate(ns) for j, b in enumerate(ns) if i == j or c[i, j] > ALIKE}
        self.X = None

    @staticmethod
    def groups(ns):
        d = collections.defaultdict(list)
        for k, n in enumerate(ns):
            d[n].append(k)
        return d

    def same(self, a, b):
        return a == b or (a, b) in self.eq

    def combos(self):
        if self.X is None:
            self.X = load(self.jx) if self.PX else (None, None)
            self.cf = self.groups([p[3][5:].replace('_w', '') for p in self.PX])
            self.ca = [p[0][4:] for p in self.PX]
        return self.X

    def first(self, t, r, off):
        """t [k][2][H][W] shifted; r seconds into the line"""
        S = torch.stack([gmsd(self.G, self.M, self.mr, q[:, Y0:Y1], self.fm) for q in t], 1).cpu().numpy()
        h, k = {}, np.arange(len(r))
        for (kind, n), (g, ix) in self.ix.items():
            if kind == 'A':
                h[kind, n] = max(float(trim(S[ix[np.abs(np.clip(r + off + x, 0, 5)[:, None] - g[None]).argmin(1)], k])) for x in TAU)
            elif kind == 'L':
                du = duration(self.cid, n)
                h[kind, n] = max(float(trim(S[ix[np.abs(((p0 + r) % du)[:, None] - g[None]).argmin(1)], k]))
                                 for p0 in np.arange(0, min(du, 4), g[1] - g[0] if len(g) > 1 else .5))
            else:
                h[kind, n] = float(trim(S[ix].max(0)))
        s = {}
        for (kind, n), v in h.items():
            if v > s.get(st(n), (-9,))[0]:
                s[st(n)] = (v, kind, n)
        o = sorted(s.items(), key=lambda x: -x[1][0])
        a = o[0]
        lead = a[1][0] - next((x[1][0] for x in o[1:] if not self.same(a[0], x[0])), a[1][0] - 1)
        al = sorted(((v, n) for (kind, n), v in h.items() if kind == 'A'), reverse=True)
        nl = max((v for (kind, n), v in h.items() if kind != 'A'), default=-9)
        lab = al[0][1] if al and al[0][0] > nl else 'none'
        ll = abs((al[0][0] if al else -9) - nl) if lab == 'none' else min(al[0][0] - nl, al[0][0] - (al[1][0] if len(al) > 1 else -9))
        return dict(state=a[0], kind=a[1][1], motion=a[1][2], lead=lead, fit=a[1][0], label=lab, llead=min(ll, 9.), h=h,
                    alike=sorted(n for n in s if n != a[0] and self.same(a[0], n)), alts=[[n, round(v[0], 3)] for n, v in o[:4]])

    @staticmethod
    def by(V, groups):
        out = {}
        for n, k in groups.items():
            v = np.sort(V[k].max(0))
            out[n] = float(v[len(v) // 4:].mean())
        return out

    def decide(self, t0, shift, r, off):
        """All frames; when that is not accepted, without the frames no pose fits (a reply bubble, a wipe, a flash)."""
        e = self.decide_on(t0, shift, r, off)
        if e['how'] not in ACCEPT and len(r) > 2:
            q = frame_fit(self, torch.roll(t0, (-shift[0], -shift[1]), (2, 3)))
            k = np.where(q >= q.max() - .15)[0]
            if len(k) < len(r):
                f = self.decide_on(t0[torch.from_numpy(k).to(D)], shift, r[k], off)
                if f['how'] in ACCEPT or f['fit'] > e['fit']:
                    return {**f, 'frames': [int(len(k)), len(r)]}
        return e

    def decide_on(self, t0, shift, r, off):
        t = torch.roll(t0, (-shift[0], -shift[1]), (2, 3))
        d = self.first(t, r, off)
        h = d.pop('h')
        e = dict(d, how='first', body=None, gm=d['fit'])
        first_ok = d['lead'] > LEAD1 and d['fit'] > FIT1
        if first_ok and d['fit'] > -0.30:
            return e
        q = [k for k in range(len(r)) if r[k] >= .8] or [len(r) - 1]
        q = [q[k] for k in sorted({int(round(x * (len(q) - 1))) for x in (.1, .35, .65, .9)})]
        s = self.by(face_search(self.G, self.M, t0[q], self.fm).cpu().numpy(), self.sn)
        win_fc = s.get(d['state'], -1.)
        if first_ok and win_fc >= FIT2:
            return e
        o = sorted(s.items(), key=lambda x: -x[1])
        top, fit = o[0]
        lead = fit - next((v for n, v in o[1:] if not self.same(top, n)), fit - 1)
        # the clip that shows this state, as the trajectories read it
        kinds = sorted(((v, k, n) for (k, n), v in h.items() if st(n) == top), reverse=True)
        e2 = dict(e, state=top, fit=fit, lead=lead, alike=sorted(n for n in s if n != top and self.same(top, n)),
                  alts=[[n, round(v, 3)] for n, v in o[:4]], kind=kinds[0][1], motion=kinds[0][2])
        if not first_ok and fit < EMPTY_FIT:
            return {**e2, 'how': 'empty'}
        cs = None
        if first_ok and win_fc < .88:
            CS = torch.stack([corr(self.G, self.M, t[k][:, Y0:Y1]) for k in q], 1).cpu().numpy()
            cs = self.by(CS, self.sn)
        GX, MX = self.combos()
        if GX is not None:
            f = self.by(face_search(GX, MX, t0[q], self.fm).cpu().numpy(), self.cf)
            oc = sorted(f.items(), key=lambda x: -x[1])
            c, cfit = oc[0]
            bad_first = (first_ok and not self.same(c, d['state'])
                         and win_fc < .88 and cfit >= FIT2 and cfit >= win_fc + .06)
            if cfit > fit + COMBO_GAIN or bad_first:
                B = torch.stack([corr(GX[self.cf[c]], MX[self.cf[c]], t[k][:, Y0:Y1]) for k in q], 1).cpu().numpy()
                b = {a: float(B[[j for j, k in enumerate(self.cf[c]) if self.ca[k] == a]].max(0).mean())
                     for a in {self.ca[k] for k in self.cf[c]}}
                ob = sorted(b.items(), key=lambda x: -x[1])
                l2 = cfit - max([v for n, v in oc[1:] if not self.same(c, n)] + [fit])
                how = ('combo' if l2 > LEAD2 else 'tie') if cfit > FIT2 else 'review'
                take = cfit > fit + COMBO_GAIN and (not first_ok or (how == 'combo' and cfit > win_fc + .04))
                if not take and bad_first:
                    s_has_face = not self.same(top, d['state']) and fit >= cfit - COMBO_GAIN
                    if ob[0][1] >= .70 and (not s_has_face or ob[0][1] >= cs.get(top, -1.) + .02):
                        take, how = True, 'combo'
                        l2 = cfit - max([v for n, v in oc[1:] if not self.same(c, n)] + [win_fc])
                if take:
                    return {**e2, 'how': how, 'state': c, 'kind': 'F', 'body': ob[0][0], 'fit': cfit, 'lead': l2,
                            'motion': next(p[3] for p in self.PX if p[3][5:].replace('_w', '') == c),
                            'blead': ob[0][1] - (ob[1][1] if len(ob) > 1 else 0), 'alts': [[n, round(v, 3)] for n, v in oc[:4]],
                            'alike': sorted(n for n in self.sn if n != c and self.same(c, n))}
        if first_ok:
            if (not self.same(top, d['state']) and lead > LEAD2 and fit > win_fc + .06
                    and (fit > FIT2 or (win_fc < .78 and fit > .85))
                    and (cs is None or (cs.get(top, -1.) >= .70 and cs.get(top, -1.) >= cs.get(d['state'], -1.) - .05))):
                return {**e2, 'how': 'wide'}
            return e
        if fit > FIT2 and lead <= LEAD2 and len(r) >= 2:
            # Break settled-frame face ties using early+mid+late frames and whole-card (body + face) correlation
            cands = [n for n, v in o if v >= fit - .015 and n in self.sn]
            if any(not self.same(cands[0], c) for c in cands[1:]):
                q_all = sorted({int(round(x * (len(r) - 1))) for x in (0., .25, .5, .75, 1.)})
                g_sub = {c: self.sn[c] for c in cands}
                C_body = torch.stack([corr(self.G, self.M, t[qi][:, Y0:Y1]) for qi in q_all], 1).cpu().numpy()
                body_sc = self.by(C_body, g_sub)
                face_sc = self.by(face_search(self.G, self.M, t0[q_all], self.fm).cpu().numpy(), g_sub)
                comb = {c: .5 * face_sc[c] + .5 * body_sc[c] for c in cands}
                oc2 = sorted(comb.items(), key=lambda x: -x[1])
                win = oc2[0][0]
                lead_c = oc2[0][1] - next((v for n, v in oc2[1:] if not self.same(win, n)), oc2[0][1] - 1)
                lead_b = body_sc[win] - max((body_sc[n] for n in cands if not self.same(win, n)), default=body_sc[win] - 1)
                if lead_c >= .012 or lead_b >= .025:
                    kw = sorted(((v, k, n) for (k, n), v in h.items() if st(n) == win), reverse=True)
                    return {**e2, 'how': 'wide', 'state': win, 'fit': s[win], 'lead': max(lead_c, lead_b),
                            'kind': kw[0][1], 'motion': kw[0][2],
                            'alike': sorted(n for n in s if n != win and self.same(win, n)),
                            'alts': [[n, round(comb[n], 3)] for n, _ in oc2[:4]]}
        return {**e2, 'how': ('wide' if lead > LEAD2 else 'tie') if fit > FIT2 else 'review'}


def frame_fit(m, t):
    return np.array([float(corr(m.G[::4], m.M[::4], x[:, Y0:Y1]).max()) for x in t])


def read(sight, invert=False):
    video, t = sight
    ms = [g for g in ml.moments(t, ml.line_end(video, t)) if g <= 5] or [.3]
    if len(ms) > 11:
        ms = [g for g in ms if g not in (.55, 1.0, 1.4)][:11]
    out = []
    for g in ms:
        im = ml.frames(video).frame(t + g)
        if im is not None:
            y = im.astype(np.float32) @ np.array([.299, .587, .114], np.float32)
            if invert:
                y = np.clip(255.0 - y, 0.0, 255.0)
            out.append((g, (y[::2, ::2] + y[1::2, ::2] + y[::2, 1::2] + y[1::2, 1::2]) / 4))
    if not out:
        return None
    return np.array([g for g, _ in out]), target(torch.from_numpy(np.stack([y for _, y in out])).to(D)[:, None])


def offset(video):                # the stamped start of a line against its motion's start (measured per recording kind)
    return .4 if video.startswith('cl_') else -.3


class Options:
    """Evidence of each visible option clip: gradient correlation where the option changes the picture."""
    def __init__(self, cid):
        opts = [o for o in names(cid, 'option') if not (cid.startswith('subaru') and re.match('face_option0[13]_on', o))]   # (by the tagger)
        self.cid, self.v = cid, []
        if not opts or not pose_list(cid, 'O'):
            return
        render([job(cid, 'O')] + [job(cid, 'O', (o,)) for o in opts])
        with np.load(atlas_path(job(cid, 'O'))) as d:
            b = d['x'].astype(np.int32)
        self.G0, self.M0 = load(job(cid, 'O'))
        for o in opts:
            with np.load(atlas_path(job(cid, 'O', (o,)))) as d:
                x = d['x'].astype(np.int32)
            dl = np.abs(x[..., 0] - b[..., 0]) * ((x[..., 2] > 240) | (b[..., 2] > 240)) + np.abs(x[..., 2] - b[..., 2])
            reg = torch.from_numpy((dl > 12).astype(np.float32)).to(D)[:, None, Y0:Y1]
            area = float(reg.sum((1, 2, 3)).median())
            if area < OPT_PX:
                continue
            G, M = load(job(cid, 'O', (o,)))
            self.v.append((o, G, M, F.max_pool2d(reg, 5, 1, 2), area))

    def overlap(self, a, b):      # two options that change the same part: only one can be on
        r = {v[0]: (v[3].amax(0) > 0) for v in self.v}
        return bool((r[a] & r[b]).sum() > .3 * min(int(r[a].sum()), int(r[b].sum())))

    def evidence(self, t):        # t [k][2][H][W] at the card's shift -> {option: gain of the variant over the plain card}
        out = {}
        for o, G, M, reg, area in self.v:
            best = []
            for q in sorted({len(t) // 2, len(t) - 1}):
                tq = t[q][:, Y0:Y1]
                i = int(torch.maximum(corr(self.G0, self.M0, tq), corr(G, M, tq)).argmax())
                r = reg[i:i + 1]
                best.append(float(corr(G[i:i + 1] * r, M[i:i + 1] * r, tq)[0] - corr(self.G0[i:i + 1] * r, self.M0[i:i + 1] * r, tq)[0]))
            out[o] = float(np.mean(best))
        return out


def viterbi(x):                   # per line evidence for "on" -> bool per line
    a, b, back = 0., -OPT_SWITCH, []
    for v in x:
        v = float(np.clip(v - OPT_GAIN, -.3, .3))
        na, nb = (a, 0), (b, 1)
        if b - OPT_SWITCH > a:
            na = (b - OPT_SWITCH, 1)
        if a - OPT_SWITCH > b:
            nb = (a - OPT_SWITCH, 0)
        back.append((na[1], nb[1]))
        a, b = na[0], nb[0] + v
    s, out = int(b > a), []
    for p in reversed(back):
        out.append(bool(s))
        s = p[s]
    return out[::-1]


@torch.no_grad()
def detect(files):
    t0 = time.time()
    redo = '--redo' in sys.argv or '--recheck-first' in sys.argv or '--recheck-ties' in sys.argv
    recheck_first = '--recheck-first' in sys.argv
    recheck_ties = '--recheck-ties' in sys.argv
    fast_recheck = recheck_first or recheck_ties
    old = ml.jload(os.path.join(ml.DETECT, 'states.json'))['lines'] if redo else {}
    tp = os.path.join(ml.DETECT, 'card_tags.json')
    tags = ml.jload(tp)['lines'] if os.path.exists(tp) else {}
    tint_p = os.path.join(ml.DETECT, 'tint.json')
    neg_keys = {k for k, v in ml.jload(tint_p).get('lines', {}).items() if v.get('profile') == 'negative'} if os.path.exists(tint_p) else set()
    by, entries = collections.defaultdict(list), {}
    keys = ml.only_keys()              # --keys: only these lines (the others keep their entries)
    for l in ml.lines(files):
        if keys is not None and l['key'] not in keys:
            continue
        g = tags.get(l['key'])
        l['card'] = l['character'] if '--use-character' in sys.argv else (g['card'] if g and g['how'] != 'open' else l['character'])
        if l['card'] in ml.models() and pose_list(l['card'], 'S'):
            by[l['card']].append(l)
    n = sum(map(len, by.values()))
    print(f'{len(files)} sections: {n} lines with a card, {len(by)} models', flush=True)
    render([j for c in by for j in (job(c, 'S'), job(c, 'X'))])
    done, hist, optn = 0, collections.Counter(), collections.Counter()
    for cid, L in sorted(by.items()):
        keep = {l['key']: old[l['key']] for l in L if old.get(l['key'], {}).get('card') == cid and old[l['key']]['sid'] == l['sid']
                and (old[l['key']]['how'] in ACCEPT or '--changed' in sys.argv or fast_recheck)
                and not (recheck_first and old[l['key']]['how'] == 'first' and old[l['key']].get('fit', 0) <= -0.30)
                and not (recheck_ties and old[l['key']]['how'] == 'tie')}
        if fast_recheck and len(keep) == len(L):
            entries.update(keep)
            continue
        op = Options(cid) if not fast_recheck else None
        if not fast_recheck and len(keep) == len(L) and not op.v and all(list(e['options']) == [x for x in [tags.get(k, {}).get('opt')] if x] for k, e in keep.items()):
            entries.update(keep)
            continue
        m = Model(cid)
        for l in L:
            if l['key'] in keep or (fast_recheck and old.get(l['key'], {}).get('card') == cid and 'shift' in old[l['key']]):
                e = old[l['key']]
                l['sight'] = tuple(e.get('sight') or l['sights'][0])
                l['shift'], l['ev'] = e['shift'], e.get('opt_ev', {})
                if fast_recheck:
                    l['on'] = tuple(e.get('options') or ())
                continue                                   # shift and option evidence, from the first sighting with frames
            for s in l['sights']:
                fr = read(s, invert=(l['key'] in neg_keys))
                if fr:
                    l['sight'] = s
                    q = frame_fit(m, fr[1])
                    k = len(q) // 2 if q[len(q) // 2] >= q.max() - .15 else int(q.argmax())
                    l['shift'] = shift_of(m.G, m.M, fr[1][k])
                    fr = (fr[0], fr[1][torch.from_numpy(np.where(q >= q.max() - .15)[0]).to(D)])
                    if op and op.v:
                        l['ev'] = op.evidence(torch.roll(fr[1], (-l['shift'][0], -l['shift'][1]), (2, 3)))
                    break
        got = [l for l in L if 'sight' in l]
        if fast_recheck:
            for l in got:
                l.setdefault('on', ())
        else:
            for l in got:
                l['on'] = ()
            for o in (x[0] for x in op.v):
                for f in dict.fromkeys(l['file'] for l in got):
                    R = [l for l in got if l['file'] == f]
                    for l, on in zip(R, viterbi([l['ev'].get(o, 0.) for l in R])):
                        if on and not any(op.overlap(o, x) and l['ev'].get(x, 0.) >= l['ev'].get(o, 0.) for x in l['on']):
                            l['on'] = tuple(x for x in l['on'] if not op.overlap(o, x))
                            l['on'] += (o,)
            for l in got:
                o = tags.get(l['key'], {}).get('opt')
                if o and tags[l['key']]['card'] == cid:
                    l['on'] += (o,)
        for v in sorted({l['on'] for l in got}, key=len):
            todo = [x for x in got if x['on'] == v and not (x['key'] in keep and tuple(keep[x['key']]['options']) == v)]
            for x in got:
                if x['on'] == v and x['key'] in keep and tuple(keep[x['key']]['options']) == v:
                    entries[x['key']] = keep[x['key']]
            if not todo:
                continue
            mv = m if not v else Model(cid, v)
            for l in todo:
                best = None
                for s in [l['sight']] + [s for s in l['sights'] if s != l['sight']]:
                    fr = read(s, invert=(l['key'] in neg_keys))
                    if not fr:
                        continue
                    if s == l['sight'] and not v:
                        sh = l['shift']
                    else:
                        q = frame_fit(mv, fr[1])
                        sh = shift_of(mv.G, mv.M, fr[1][len(q) // 2 if q[len(q) // 2] >= q.max() - .15 else int(q.argmax())])
                    e = mv.decide(fr[1], sh, fr[0], offset(s[0]))
                    if best is None or e['how'] in ACCEPT:
                        best = {**e, 'shift': list(sh), **({'sight': list(s)} if s != l['sights'][0] else {})}
                    if e['how'] in ACCEPT:
                        break
                entries[l['key']] = {'section': l['file'], 'sid': l['sid'], 'scene': l['scene'], 'card': cid,
                                     **{k: round(x, 4) if isinstance(x, float) else x for k, x in best.items()}, 'options': list(v)}
                if l.get('ev'):
                    entries[l['key']]['opt_ev'] = {k: round(x, 3) for k, x in l['ev'].items()}
                hist[best['how']] += 1
                for o in v:
                    optn[cid, o] += 1
                done += 1
            if v:
                del mv
        del m, op
        torch.cuda.empty_cache()
        print(f'  {cid}: {len(got)} of {len(L)} lines; {done}/{n}, {time.time() - t0:.0f} s', flush=True)
    ml.merge_overlay('states.json', files, entries, 'Face / motion per line (detect_states.py; docs/notes/match-algorithms.md)')
    print(f'{len(entries)} lines in {(time.time() - t0) / 60:.1f} min: {dict(hist)}; options {dict(optn)}')
    c = collections.Counter(e['state'] for e in entries.values() if e['how'] in ACCEPT)
    print('most read:', c.most_common(8))
    if len(entries) >= 200:
        if hist['review'] + hist['empty'] > .45 * len(entries):
            sys.exit('check failed: more than 45% of the lines fit no pose')
        if c and c.most_common(1)[0][1] > .7 * sum(c.values()):
            sys.exit(f'check failed: one state on more than 70% of the lines: {c.most_common(1)}')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    detect([f for x in ml.plain_args() for f in (ml.chapter_files(int(x)) if x.isdigit() else [x])])
