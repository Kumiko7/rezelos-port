"""Place the story voice clips fingerprints could not (D7): search the mix residual.

The unplaced clips (apply_voices.py's report) are mostly grunts and breaths, too short for
landmark fingerprints. Their place in the scene's voice sequence bounds where they can play:
after the line of the previous placed clip of their group, before the next one's. In every
straightbet recording (voices on) that shows that stretch, the clip is correlated with the
residual (audio_mix.py: recording minus music, effects, placed voices, voice cues, anime clips)
at every frame of the stretch; the same clip at NULL random places of the recording gives the
null. A hearing counts at z >= Z_MIN and corr >= CORR_MIN.

The clip belongs to the line on screen when it starts, or to one OCR first sees within EARLY s
(as in apply_voices.py), if that line lies between the neighbours' lines, has no voice yet, is
spoken by the clip's speaker (or by nobody named) and, for a sentence-length transcript, agrees
with it. One clip per line, strongest hearing first.

Output: archive/detect/voice_grunts.json
  {"placed": [{clip, sec, sid, video, t (line key: the sighting's t), at (clip start, s), corr, z, ...}],
   "unplaced": [{clip, sec, reason, ...}]}
usage: locate_grunts.py [report.json]       (default: every chapter's report, voice_report.json + voice_report_ch*.json)
       locate_grunts.py validate               (precision on short clips the fingerprints placed)
"""
import collections, glob, json, os, random, re, sys
import numpy as np
from rapidfuzz import fuzz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('AUDIO_PRE_OVERLAY', 'grunts')       # never mix this script's own published output
import audio_mix as am                                   # noqa: E402
from audio_cache import FPS, ARCHIVE, load as cached     # noqa: E402

FLOOR = -40.0
NULL = 300
MAXLEN = 3.0            # s of a clip compared
Z_MIN, CORR_MIN = 5.0, 0.55
LEAD = 0.5              # s: a clip may start this long before its line's first sighting
EARLY = 4.0             # s: a line OCR first sees this long after the clip started may be its line
TEXT_MIN = 40           # rapidfuzz ratio a sentence-length transcript needs against its line
HALLUCINATION = ('ご視聴ありがとうございました',)     # Whisper on near-silent clips
NAME = re.compile(r'advs_(.+?)_(\d{3})([a-z]+)_(\d{4})(\d*)$')
PUNCT = re.compile(r'[\s　…―ー、。！？!?「」『』・〜～.,（）()]')


def parse(c):
    m = NAME.match(c)
    return m and {'speaker': m.group(1), 'group': m.group(3) + m.group(4), 'n': int(m.group(5) or 0)}


def norm(t):
    return PUNCT.sub('', t or '')


def sliding_corr(R, C):
    """Pearson correlation of C (n, b) with every window of R (N, b): (N - n + 1,). FFT correlation
    and cumulative sums (memory linear in N), float64, clamp floor moved to 0; flat windows score 0."""
    n = len(C)
    if len(R) < n:
        return np.zeros(0)
    R = R.astype(np.float64) - FLOOR
    Cz = C.astype(np.float64) - C.mean()
    Cz /= np.linalg.norm(Cz) + 1e-9
    K = len(R) - n + 1
    nfft = 1 << int(np.ceil(np.log2(len(R) + n)))
    num = np.fft.irfft(np.fft.rfft(R, nfft, axis=0) * np.conj(np.fft.rfft(Cz, nfft, axis=0)), nfft, axis=0).sum(1)[:K]
    N = n * R.shape[1]
    s1 = np.concatenate([[0], np.cumsum(R.sum(1))])
    s2 = np.concatenate([[0], np.cumsum((R ** 2).sum(1))])
    m = (s1[n:n + K] - s1[:K]) / N
    var = np.maximum(s2[n:n + K] - s2[:K] - N * m ** 2, 0)
    out = num / np.sqrt(np.maximum(var, 1e-9))
    out[var < N * 1.0] = 0.0                          # window flatter than 1 dB rms: nothing to match
    return out


def all_asr():
    """Every chapter's transcripts (asr_ch01.json, asr_ch02.json, ...), one dict keyed by clip (2026-11-20: was ch01 only)."""
    out = {}
    for p in sorted(glob.glob(os.path.join(ARCHIVE, 'voice', 'asr_ch0*.json'))):
        out.update(json.load(open(p, encoding='utf-8')))
    return out


def all_reports():
    """Every chapter's apply_voices.py report (voice_report.json is chapter 1's, voice_report_chN.json the later ones),
    the lists joined (2026-11-20: was chapter 1's only)."""
    out = {}
    for p in [os.path.join(ARCHIVE, 'voice_report.json')] + sorted(glob.glob(os.path.join(ARCHIVE, 'voice_report_ch*.json'))):
        if os.path.exists(p):
            for k, v in json.load(open(p, encoding='utf-8')).items():
                if isinstance(v, list):
                    out.setdefault(k, []).extend(v)
                else:
                    out.setdefault(k, v)
    return out


# VOICE_CHAPTER=N (chapter_pipeline.py's voices stage, 2026-11-20): only chapter N's clips are searched, and the other
# chapters' entries of the output are kept as they were, so a locked chapter's results never move.
VOICE_CHAPTER = int(os.environ['VOICE_CHAPTER']) if os.environ.get('VOICE_CHAPTER') else None


def in_chapter(sec):
    return VOICE_CHAPTER is None or int(sec) // 1000 == VOICE_CHAPTER


def keep_other_chapters(path, new):
    """With VOICE_CHAPTER: every list in `new` keeps its chapter's entries, the old file gives the others'."""
    if VOICE_CHAPTER is None or not os.path.exists(path):
        return new
    old = json.load(open(path, encoding='utf-8'))
    for k, v in new.items():
        if isinstance(v, list) and isinstance(old.get(k), list):
            new[k] = [x for x in old[k] if not in_chapter(x['sec'])] + [x for x in v if in_chapter(x['sec'])]
    return new


class Locator:
    def __init__(self):
        self.D = am.load_data()
        self.D['pending']['voice'] = {}                   # never mix this script's own previous output
        self.asr = all_asr()
        self.where = {}
        self.names = collections.defaultdict(set)         # speaker token -> display names
        for sec, lines in self.D['secs'].items():
            for i, x in enumerate(lines):
                for v in filter(None, re.split(r'[\n,]', x['voice'])):
                    self.where[v.strip()] = (sec, i)
                    if x['msg_character']:
                        self.names[v.split('_')[1]].add(x['msg_character'])
                for b in x['branch_list']:
                    if b.get('quote_voice'):
                        self.where.setdefault(b['quote_voice'], (sec, i))
        self.groups = collections.defaultdict(list)
        for c in self.asr:
            p = parse(c)
            if p:
                self.groups[(self.asr[c]['pack'], p['group'])].append(c)
        for g in self.groups.values():
            g.sort(key=lambda c: parse(c)['n'])
        self.mixes = {}
        self.rng = random.Random(7)

    def mix(self, v):
        if v not in self.mixes:
            if len(self.mixes) > 3:
                self.mixes.pop(next(iter(self.mixes)))
            self.mixes[v] = am.Mix(v)
        return self.mixes[v]

    def residual(self, mx, a, b, add_back=None):
        """clamped residual dB of frames [a, b); add_back: a placed clip taken out of the mix (validation)."""
        M = mx.M[a:b]
        if add_back:
            M = M.copy()
            for e in mx.placed:
                if e['kind'] == 'voice' and e['name'] == add_back and e.get('f') is not None:
                    S = 10 ** (cached('voice', add_back) / 10) * mx.gain['voice'] * mx.eq
                    lo, hi = max(a, e['f']), min(b, e['f'] + min(e['frames'], len(S)))
                    if lo < hi:
                        M[lo - a:hi - a] -= S[lo - e['f']:hi - e['f']]
            M = np.maximum(M, 0)
        return np.maximum(10 * np.log10(np.maximum(mx.X[a:b] - M, 0) + 1e-6), FLOOR).astype(np.float32)

    def bounds(self, c, sec):
        p = parse(c)
        seq = self.groups[(self.asr[c]['pack'], p['group'])]
        j = seq.index(c)
        prev = next((self.where[d] for d in reversed(seq[:j]) if d in self.where and self.where[d][0] == sec), None)
        nxt = next((self.where[d] for d in seq[j + 1:] if d in self.where and self.where[d][0] == sec), None)
        n = len(self.D['secs'][sec])
        lo, hi = (prev[1] if prev else 0), (nxt[1] if nxt else n - 1)
        if lo > hi:                                       # neighbours on different branches
            lo, hi = 0, n - 1
        return lo, hi

    def search(self, c, sec, lo, hi, add_back=False):
        """best hearing of clip c over every straightbet showing of lines lo..hi of sec."""
        C = cached('voice', c)
        if C is None:
            return None
        C = np.maximum(C[:int(MAXLEN * FPS)], FLOOR)
        stretch = set(range(lo, hi + 1))
        best = None
        for v, sl in self.D['seen'].items():
            if not v.startswith(('sb_', 'st_')):
                continue
            mine = [s for s in sl if s['sec'] == sec and s['i'] in stretch]
            if not mine:
                continue
            runs, cur = [], [mine[0]]                     # each showing of the stretch (replays repeat it)
            for s in mine[1:]:
                if s['t'] - cur[-1]['t'] > 60:
                    runs.append(cur)
                    cur = [s]
                else:
                    cur.append(s)
            runs.append(cur)
            mx = self.mix(v)
            null = []
            for _ in range(NULL):
                r = self.rng.randrange(0, mx.n - len(C))
                null.append(float(sliding_corr(self.residual(mx, r, r + len(C)), C)[0]))
            mu, sd = float(np.mean(null)), float(np.std(null)) + 1e-9
            for run in runs:
                a = max(0, int((run[0]['t'] - 2.0) * FPS))
                b = min(mx.n, int((run[-1]['t'] + 12.0) * FPS) + len(C))
                cc = sliding_corr(self.residual(mx, a, b, c if add_back else None), C)
                if not len(cc):
                    continue
                k = int(cc.argmax())
                z = (float(cc[k]) - mu) / sd
                if best is None or z > best['z']:
                    best = {'video': v, 'at': round((a + k) / FPS, 2), 'corr': round(float(cc[k]), 3), 'z': round(z, 1)}
        return best

    def line_for(self, c, sec, lo, hi, hit, taken=()):
        """(sighting, None) of the line a hearing belongs to, or (None, reason)."""
        sl = self.D['seen'][hit['video']]
        before = [s for s in sl if s['t'] <= hit['at'] + LEAD][-1:]
        after = [s for s in sl if hit['at'] + LEAD < s['t'] <= hit['at'] + EARLY]
        words = norm(self.asr[c]['text'])
        sentence = len(set(words)) >= 6 and not any(h in self.asr[c]['text'] for h in HALLUCINATION)
        names = self.names.get(parse(c)['speaker'], set())
        why = []
        for s in before + after:
            if s['sec'] != sec:
                why.append("heard outside the section's lines")
                continue
            x = self.D['secs'][sec][s['i']]
            if not (lo <= s['i'] <= hi):
                why.append('heard on a line outside its sequence bounds')
            elif x['voice'].strip() or (sec, s['i']) in taken:
                why.append('heard on a line that has a voice already')
            elif names and x['msg_character'] not in names and x['msg_character'] not in ('', '???'):
                why.append('heard on a line another character speaks')
            elif sentence and fuzz.ratio(words, norm(x['msg_text'])) < TEXT_MIN:
                why.append('its words match no line there (line missing from the build?)')
            else:
                return s, None
        return None, (why[0] if why else 'no line on screen')


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'validate':
        return validate()
    rep = json.load(open(sys.argv[1], encoding='utf-8')) if len(sys.argv) > 1 else all_reports()
    L = Locator()
    todo = sorted((u for u in rep['unplaced'] if u['clip'] not in L.where and in_chapter(u['sec'])), key=lambda u: u['sec'])
    found = []
    out = {'placed': [], 'unplaced': []}
    for u in todo:
        c, sec = u['clip'], u['sec']
        lo, hi = L.bounds(c, sec)
        C = cached('voice', c)
        base = {'clip': c, 'sec': sec, 'asr': L.asr[c]['text'], 'dur': L.asr[c]['dur'],
                'level': round(float(10 * np.log10((10 ** (C[:int(MAXLEN * FPS)] / 10)).mean())), 1) if C is not None else None,
                'stretch': [L.D['secs'][sec][lo]['scenario_id'], L.D['secs'][sec][hi]['scenario_id']]}
        hit = L.search(c, sec, lo, hi)
        if hit is None:
            out['unplaced'].append({**base, 'reason': 'no voiced recording shows its stretch'})
        elif hit['z'] < Z_MIN or hit['corr'] < CORR_MIN:
            out['unplaced'].append({**base, **hit, 'reason': 'not heard in the residual of its stretch'})
        else:
            found.append((base, hit, lo, hi))
    taken = set()
    for base, hit, lo, hi in sorted(found, key=lambda f: -f[1]['z']):     # one clip per line, strongest first
        s, why = L.line_for(base['clip'], base['sec'], lo, hi, hit, taken)
        if s is None:
            out['unplaced'].append({**base, **hit, 'reason': why})
            continue
        x = L.D['secs'][base['sec']][s['i']]
        taken.add((base['sec'], s['i']))
        out['placed'].append({**base, **hit, 't': s['t'], 'sid': x['scenario_id'], 'text': x['msg_text'],
                              'speaker': x['msg_character']})
    # why each unplaced clip stays unplaced, in the words of the D7 note
    for u in out['unplaced']:
        c, sec = u['clip'], u['sec']
        lo, hi = L.bounds(c, sec)
        lines = L.D['secs'][sec]
        words = norm(u['asr'])
        sentence = len(set(words)) >= 6 and not any(h in u['asr'] for h in HALLUCINATION)
        free = [i for i in range(lo, hi + 1) if not lines[i]['voice'].strip() and (sec, i) not in taken]
        match = max(((fuzz.ratio(words, norm(lines[i]['msg_text'])), i) for i in free), default=(0, None))
        r = u['reason']
        if r.startswith('heard'):
            u['why'] = 'line missing'
            u['detail'] = r + ': its own line is probably missing from the build (D9)'
        elif r.startswith('its words'):
            u['why'] = 'line missing'
            u['detail'] = r
        elif r.startswith('no voiced'):
            u['why'] = 'no voiced recording'
            u['detail'] = r
        elif sentence and match[0] < TEXT_MIN:
            u['why'] = 'line missing'
            u['detail'] = 'not heard, and its words match no unvoiced line between its neighbours: line missing from the build (D9)'
        elif sentence:
            u['why'] = 'not played'
            u['detail'] = (f"not heard, though line {lines[match[1]]['scenario_id']} matches its words ({match[0]:.0f}): "
                           'the recordings do not play it there')
            u['text_match'] = {'sid': lines[match[1]]['scenario_id'], 'score': round(match[0])}
        elif not free:
            u['why'] = 'line missing'
            u['detail'] = 'no unvoiced line between its neighbours: line missing from the build (D9)'
        else:
            u['why'] = 'too short to hear'
            u['detail'] = (f"grunt or breath ({u['dur']:.2f} s) not distinguishable in the residual of its stretch "
                           f"(best z {u.get('z')}, {len(free)} candidate lines)")
    out = keep_other_chapters(os.path.join(ARCHIVE, 'detect', 'voice_grunts.json'), out)
    json.dump(out, open(os.path.join(ARCHIVE, 'detect', 'voice_grunts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('placed', len(out['placed']), 'unplaced', dict(collections.Counter(u['why'] for u in out['unplaced'])), flush=True)


def validate(n=80):
    """precision on short clips the fingerprints placed: each is taken out of the mix, its own
    placement forgotten, and searched like an unplaced clip."""
    L = Locator()
    rep = all_reports()
    heard = [h for h in rep['heard'] if not h.get('weak') and h['clip'] in L.where
             and L.asr.get(h['clip'], {}).get('dur', 9) <= 1.2]
    random.Random(3).shuffle(heard)
    res = collections.Counter()
    for h in heard[:n]:
        c = h['clip']
        sec, i = L.where.pop(c)
        lo, hi = L.bounds(c, sec)
        hit = L.search(c, sec, lo, hi, add_back=True)
        if hit is None or hit['z'] < Z_MIN or hit['corr'] < CORR_MIN:
            res['missed'] += 1
            print(c, 'missed', hit and hit['z'])
        else:
            x = L.D['secs'][sec][i]
            voice, x['voice'] = x['voice'], ''                          # its own line is free again
            s, why = L.line_for(c, sec, lo, hi, hit)
            x['voice'] = voice
            ok = s is not None and s['sec'] == sec and s['i'] == i
            k = 'right' if ok else ('refused' if s is None else 'wrong')
            res[k] += 1
            print(c, k, why or '', hit['z'], hit['corr'])
        L.where[c] = (sec, i)
    print('validation', dict(res), 'precision', round(res['right'] / max(1, res['right'] + res['wrong']), 3), flush=True)


if __name__ == '__main__':
    main()
