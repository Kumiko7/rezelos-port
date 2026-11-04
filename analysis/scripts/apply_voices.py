"""Attach voice clips to rebuilt scenario lines.

Voice packs are per section (advs_chapterCC_sectionSSS.cpk, section id =
CC*1000+SSS). Each clip is named advs_<speaker>_<route>_<SSCCNN> and was
transcribed by asr_voices.py. A clip is matched to the line in its section
whose text reads the same (compared as hiragana) and whose speaker agrees with
the clip's speaker token; lines the server already voiced are kept.

usage: apply_voices.py <fixed_dir> <asr.json> <report.json>
"""
import collections, glob, json, os, re, sys
import pykakasi
from rapidfuzz import fuzz

KKS = pykakasi.kakasi()
THRESH = 70
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'backup', 'scenario_20261028')


def kana(s):
    s = re.sub(r'[\s　…―ー、。！？!?「」『』・〜～.,]', '', s)
    return ''.join(x['hira'] for x in KKS.convert(s))


def speaker(clip):
    return clip.split('_')[1]


def main():
    fixed, asr, rep_path = sys.argv[1], json.load(open(sys.argv[2], encoding='utf-8')), sys.argv[3]
    by_pack = collections.defaultdict(list)
    for clip, v in asr.items():
        by_pack[v['pack']].append(clip)
    files = {int(re.findall(r'_s(\d+)', p)[0]): p for p in glob.glob(os.path.join(fixed, 'ch*_s*.json'))
             if not p.endswith('.videos.json')}
    # speaker token -> display names, learned from lines the server voiced
    tok2name = collections.defaultdict(collections.Counter)
    for p in glob.glob(os.path.join(SERVER, 'ch*_s*.json')):
        for x in json.load(open(p, encoding='utf-8')):
            for v in filter(None, x['voice'].split('\n')):
                tok2name[speaker(v)][x['msg_character']] += 1
    report = {'added': [], 'unplaced': [], 'kept': 0}
    for sec, path in sorted(files.items()):
        pack = f'advs_chapter{sec // 1000:02d}_section{sec % 1000:03d}'
        clips = sorted(by_pack.get(pack, []), key=lambda c: c.rsplit('_', 1)[1])
        if not clips:
            continue
        lines = json.load(open(path, encoding='utf-8'))
        used = {v for x in lines for v in x['voice'].split('\n') if v}
        report['kept'] += len(used)
        lk = [kana(x['msg_text']) for x in lines]
        pairs = []
        for c in clips:
            if c in used:
                continue
            ck = kana(asr[c]['text'])
            names = tok2name.get(speaker(c))
            for i, x in enumerate(lines):
                if x['voice'] or not lk[i]:
                    continue
                s = fuzz.ratio(ck, lk[i])
                agrees = bool(names) and x['msg_character'] in names
                if names:
                    s += 10 if agrees else (-25 if x['msg_character'] not in ('', '???') else 0)
                # short lines/interjections ("うっ……") look alike: need the speaker to agree too
                if min(len(ck), len(lk[i])) < 8 and not (agrees and s >= 80):
                    continue
                if s >= THRESH:
                    pairs.append((s, c, i))
        taken_c, taken_l = set(), set()
        for s, c, i in sorted(pairs, reverse=True):
            if c in taken_c or i in taken_l:
                continue
            taken_c.add(c); taken_l.add(i)
            lines[i]['voice'] = c
            lines[i].setdefault('_src', {})['voice_match'] = {'asr': asr[c]['text'], 'score': round(s, 1)}
            report['added'].append({'sec': sec, 'clip': c, 'line': lines[i]['msg_text'], 'asr': asr[c]['text'], 'score': round(s, 1)})
        for c in clips:
            if c not in used and c not in taken_c:
                report['unplaced'].append({'sec': sec, 'clip': c, 'asr': asr[c]['text']})
        json.dump(lines, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    json.dump(report, open(rep_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('kept', report['kept'], 'added', len(report['added']), 'unplaced', len(report['unplaced']))


if __name__ == '__main__':
    main()
