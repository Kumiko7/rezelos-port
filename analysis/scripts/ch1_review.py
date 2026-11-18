"""Lists for the manual pass over locked chapter 1 (docs/notes/ch1-lock.md): what the rules cannot settle, one entry per
line, keyed by first sighting (_src video, t) so a correction goes straight into analysis/overrides/lines.json.

  outfit_changes   a family's outfit changes inside a scene (a real change, or a rule that went wrong)
  blips            a character (family) on exactly one line of its scene: a one-line stranger is often a misread
  unvoiced         a speaker line without voice in a section where that speaker is voiced on most lines
  unplaced_clips   voice clips of the section's pack the gap search could not place (voice_gaps.json), with the reason
  motion_conflict  lines whose confident motion sightings disagree (D6 'low: conflict'); listed, not for this pass

usage: ch1_review.py   -> archive/detect/ch1_review.json and a summary
"""
import collections, glob, json, os, re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DETECT = os.path.join(ROOT, 'archive', 'detect')
NL = '\n'
VOICED_SHARE = 0.8      # a speaker counts as voiced in a section from this share of their lines
family = lambda cid: re.sub(r'\d+$', '', cid) if re.match(r'(citizen|villager|yubisaki)_', cid) else re.match(r'[a-z]+', cid).group()


def ref(name, x):
    s = x.get('_src') or {}
    return {'section': name, 'scenario_id': x['scenario_id'], 'video': s.get('video'), 't': s.get('t'),
            'scene': s.get('scene'), 'speaker': x.get('msg_character', ''), 'text': (x.get('msg_text') or '')[:40]}


def main():
    out = collections.defaultdict(list)
    for p in sorted(glob.glob(os.path.join(ANN, 'ch00[01]_s*.json'))):
        name = os.path.basename(p)
        if name.endswith('.videos.json'):
            continue
        lines = json.load(open(p, encoding='utf-8'))
        last, scene = {}, None
        for x in lines:
            s = x.get('_src') or {}
            if s.get('scene') != scene:
                scene, last = s.get('scene'), {}
            for c in (x.get('character') or '').split(NL):
                c = c.strip()
                if not c:
                    continue
                f = family(c)
                if f in last and last[f] != c:
                    out['outfit_changes'].append({**ref(name, x), 'from': last[f], 'to': c})
                last[f] = c
            if (s.get('motion_d6') or [None, ''])[1] == 'low: conflict':
                out['motion_conflict'].append({**ref(name, x), 'motion': x.get('motion', '')})
        fams = collections.defaultdict(list)
        for x in lines:
            for c in (x.get('character') or '').split(NL):
                if c.strip():
                    fams[((x.get('_src') or {}).get('scene'), family(c.strip()))].append((x, c.strip()))
        for (sc, f), xs in fams.items():
            if len(xs) == 1:
                out['blips'].append({**ref(name, xs[0][0]), 'character': xs[0][1],
                                     'shown': (xs[0][0].get('_src') or {}).get('shown'), 'card_score': (xs[0][0].get('_src') or {}).get('card_score')})
        # voiced speakers: lines with a speaker name, by whether they carry a voice
        n, v = collections.Counter(), collections.Counter()
        for x in lines:
            spk = x.get('msg_character')
            if spk and (x.get('msg_text') or '').strip():
                n[spk] += 1
                v[spk] += bool((x.get('voice') or '').strip())
        for x in lines:
            spk = x.get('msg_character')
            if spk and (x.get('msg_text') or '').strip() and not (x.get('voice') or '').strip() and n[spk] >= 5 and v[spk] >= VOICED_SHARE * n[spk]:
                out['unvoiced'].append({**ref(name, x), 'voiced': f'{v[spk]}/{n[spk]}'})
    gaps = json.load(open(os.path.join(DETECT, 'voice_gaps.json'), encoding='utf-8'))
    for u in gaps.get('unplaced', []):
        out['unplaced_clips'].append({k: u.get(k) for k in ('clip', 'sec', 'asr', 'why', 'detail', 'candidates')})
    path = os.path.join(DETECT, 'ch1_review.json')
    json.dump({'_doc': __doc__.strip().split(NL)[0], **out}, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for k, v in out.items():
        print(f'{k:16s} {len(v):5d}')
    pairs = collections.Counter((e['from'], e['to']) for e in out['outfit_changes'])
    print('outfit changes by pair:', pairs.most_common(10))
    print('unplaced clips by reason:', collections.Counter(e['why'] for e in out['unplaced_clips']).most_common())
    print('->', os.path.relpath(path, ROOT))


if __name__ == '__main__':
    main()
