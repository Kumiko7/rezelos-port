"""Attach voice clips to rebuilt scenario lines (run after minor_choices.py).

Voice packs are per section (advs_chapterCC_sectionSSS.cpk, section id =
CC*1000+SSS). Each clip is named advs_<speaker>_<CCC><route>_<EESS><n>: a scene
group (route + EESS) and the clip's place in that scene's voice sequence (n, not
zero-padded). The sequence runs through the scene in script order and includes
both options of every choice: the choice line, the reply for each option (in
option order), the lines after each option, and so on.

Clips are placed with three kinds of evidence, strongest first:
  1. heard: locate_voices.py found the clip in a recording (archive/detect/
     voice_hits.json). It belongs to the line on screen when it starts; a Subaru
     clip starting well after a choice line appeared is that choice's reply
     (branch quote_voice), the option chosen by its text.
  2. order: an unheard clip lies between its heard neighbours in the sequence, so
     only lines between theirs are candidates; among them its whisper text
     (asr_voices.py) and speaker decide.
  3. text: no heard neighbour in the scene: whisper text and speaker over the
     section, as before 2026-11-04.

usage: apply_voices.py <build_dir> <asr.json> <report.json>
"""
import collections, glob, json, os, re, sys
import pykakasi
from rapidfuzz import fuzz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import voice_packs  # noqa: E402

KKS = pykakasi.kakasi()
THRESH = 70
ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
SERVER = os.path.join(ARCHIVE, 'backup', 'scenario_20261028')
LEAD = 0.5          # s: a voice may start this long before its line's first OCR sample
REACH = 12.0        # s: and at most this long after it
EARLY = 4.0         # s: a line OCR first sees this long after its voice started (1.5 missed
                    # 5 lines whose transcript matched the next line at 92-100)
MISSING = 30        # a heard clip whose words match no candidate line this well is left out:
                    # its line is probably not in the build (a Ferris clip on an Emilia line)
REPLY_AFTER = 1.2   # s: a Subaru clip this long into a choice line is a reply
STRONG = 12         # votes: a hearing that places a clip on its own; weaker ones (short
                    # grunts) only between their neighbours in the sequence
NAME = re.compile(r'advs_(.+?)_(\d{2,3})([a-z]+)_(\d{4})(\d*)(?:_(\d+))?$')


def kana(s):
    s = re.sub(r'[\s　…―ー、。！？!?「」『』・〜～.,]', '', s)
    return ''.join(x['hira'] for x in KKS.convert(s))


def parse(clip):
    m = NAME.match(clip)
    return m and {'speaker': m.group(1), 'group': m.group(3) + m.group(4),
                  'n': int(m.group(5) or 0) + int(m.group(6) or 0) / 10}


def main():
    build, asr, rep_path = sys.argv[1], json.load(open(sys.argv[2], encoding='utf-8')), sys.argv[3]
    hits = json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_hits.json'), encoding='utf-8'))
    by_pack = voice_packs.by_pack(asr)                   # a clip can be in several sections' packs
    # speaker token -> display names, learned from lines the server voiced
    tok2name = collections.defaultdict(collections.Counter)
    for p in glob.glob(os.path.join(SERVER, 'ch*_s*.json')):
        for x in json.load(open(p, encoding='utf-8')):
            for v in filter(None, x['voice'].split('\n')):
                tok2name[v.split('_')[1]][x['msg_character']] += 1
    files = {int(re.findall(r'_s(\d+)', p)[0]): p for p in glob.glob(os.path.join(build, 'ch*_s*[0-9].json'))}
    report = {'heard': [], 'order': [], 'text': [], 'replies': [], 'unplaced': []}
    for sec, path in sorted(files.items()):
        pack = f'advs_chapter{sec // 1000:02d}_section{sec % 1000:03d}'
        clips = [c for c in by_pack.get(pack, []) if parse(c)]
        if not clips:
            continue
        lines = json.load(open(path, encoding='utf-8'))
        for x in lines:                                   # re-runnable: placements are recomputed
            if (x.get('_src') or {}).get('kind') != 'server_invisible':
                x['voice'] = ''
            for b in x['branch_list']:
                b['quote_voice'] = ''
        order = {x['scenario_id']: i for i, x in enumerate(lines)}
        lk = [kana(x['msg_text']) for x in lines]
        # every sighting of a line: (video, t) -> line index
        seen = collections.defaultdict(list)
        for i, x in enumerate(lines):
            s = x.get('_src') or {}
            for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
                seen[c['video']].append((c['t'], i))
        for v in seen:
            seen[v].sort()

        def text_score(c, i, quote=None):
            names = tok2name.get(parse(c)['speaker'])
            sp = lines[i]['msg_character']
            sp_bonus = 0
            if quote is None and names:
                if sp in names:
                    sp_bonus = 15
                elif sp == '':
                    sp_bonus = -30
                elif sp != '???':
                    sp_bonus = -25
            ck, target = kana(asr[c]['text']), kana(quote) if quote is not None else lk[i]
            if not ck or not target:
                return sp_bonus
            s = fuzz.ratio(ck, target)
            if quote is None and names and min(len(ck), len(target)) < 8 and not (sp in names and s >= 80):
                return sp_bonus
            return s + sp_bonus

        # 1. heard clips: the line on screen when the clip starts. Voices start 0.14-0.31 s
        # after OCR first sees their line (5-95%), but 5% start earlier (a late OCR start), so
        # the line before and one appearing within EARLY s compete, text and speaker deciding
        def on_screen(h):
            sl = seen.get(h['video'], [])
            before = [(t, i) for t, i in sl if t <= h['t'] + LEAD and h['t'] - t <= REACH][-2:]
            after = [(t, i) for t, i in sl if h['t'] + LEAD < t <= h['t'] + EARLY][:2]
            return [(10, t, i) for t, i in before[-1:]] + [(0, t, i) for t, i in before[:-1] + after]

        own, reply = {}, {}                               # line -> (votes, clip); (line, option) -> clip
        misfit = {}                                      # heard clips no hearing of fits a line
        for c in clips:
            for h in hits.get(c, []):
                if h['votes'] < STRONG:
                    continue
                cands = on_screen(h)
                if not cands:
                    continue
                _, t, i = max(cands, key=lambda z: z[0] + text_score(c, z[2]))
                words = kana(asr[c]['text'])
                # (words alone: a speaker described before being named, 紫髪の騎士 for Julius,
                # would cost the speaker term and fail lines that are right)
                if len(set(words)) >= 6 and max(fuzz.ratio(words, lk[z[2]]) for z in cands) < MISSING:
                    misfit.setdefault(c, h)          # another hearing (a replay) may fit
                    continue
                misfit.pop(c, None)
                x = lines[i]
                opts = [b['msg_quote_subject'] for b in x['branch_list']]
                if len(x['branch_list']) == 2 and all(opts) and parse(c)['speaker'] == 'subaru'                         and h['t'] - t > REPLY_AFTER:
                    k = max(range(2), key=lambda j: text_score(c, i, x['branch_list'][j]['msg_quote'] or opts[j]))
                    reply.setdefault((i, k), c)
                    break
                if h['votes'] > own.get(i, (0, None))[0]:
                    own[i] = (h['votes'], c)
                break                                     # the best hearing decides
        for c, h in misfit.items():
            if not any(c == oc for _, oc in own.values()) and c not in reply.values():
                report.setdefault('missing', []).append({'sec': sec, 'clip': c, 'asr': asr[c]['text'],
                                                         'video': h['video'], 't': h['t']})
        placed = {c: i for i, (_, c) in own.items()}      # clips that lost a line to a stronger one stay free
        placed.update({c: i for (i, _), c in reply.items()})
        for i, (_, c) in own.items():
            lines[i]['voice'] = c
            report['heard'].append({'sec': sec, 'clip': c, 'line': lines[i]['scenario_id'], 'text': lines[i]['msg_text']})
        for (i, k), c in reply.items():
            lines[i]['branch_list'][k]['quote_voice'] = c
            report['replies'].append({'sec': sec, 'clip': c, 'line': lines[i]['scenario_id'], 'option': k,
                                      'asr': asr[c]['text'], 'reply': lines[i]['branch_list'][k]['msg_quote']})
        # 2./3. unheard clips: whisper text, between their heard neighbours in the sequence
        groups = collections.defaultdict(list)
        for c in clips:
            groups[parse(c)['group']].append(c)
        for g, cs in groups.items():
            cs.sort(key=lambda c: parse(c)['n'])
            # replies are never heard (the game plays no quote voice; 1001 sb 2:44-2:50 is
            # silent between the choice and the next line), but they follow their choice in
            # the sequence: unheard Subaru clips after a choice line, before the next placed
            # clip's line, are its options' replies (by text, else in option order)
            for j, c in enumerate(cs):
                if c in placed or parse(c)['speaker'] != 'subaru':
                    continue
                prev = next((placed[d] for d in reversed(cs[:j]) if d in placed), None)
                nxt = next((placed[d] for d in cs[j + 1:] if d in placed), None)
                lo = order[lines[prev]['scenario_id']] if prev is not None else 0
                hi = order[lines[nxt]['scenario_id']] if nxt is not None else len(lines) - 1
                choices = [i for i in range(min(lo, hi), max(lo, hi) + 1)
                           if len(lines[i]['branch_list']) == 2 and all(b['msg_quote_subject'] for b in lines[i]['branch_list'])]
                every = [i for i, x in enumerate(lines)
                         if len(x['branch_list']) == 2 and all(b['msg_quote_subject'] for b in x['branch_list'])]
                score = lambda i, k, b: text_score(c, i, b['msg_quote'] or b['msg_quote_subject']) - (0 if i in choices else 25)
                best = max(((score(i, k, b), i, k) for i in every for k, b in enumerate(lines[i]['branch_list'])
                            if (i, k) not in reply), default=(0, None, None))   # outside the bound: near-exact text only
                if best[0] < 55:              # (by order alone it caught grunts: text must agree)
                    continue
                _, i, k = best
                reply[(i, k)] = c
                placed[c] = i
                b = lines[i]['branch_list'][k]
                b['quote_voice'] = c
                report['replies'].append({'sec': sec, 'clip': c, 'line': lines[i]['scenario_id'], 'option': k,
                                          'asr': asr[c]['text'], 'reply': b['msg_quote'], 'score': best[0]})
            for j, c in enumerate(cs):
                if c in placed:
                    continue
                prev = next((placed[d] for d in reversed(cs[:j]) if d in placed), None)
                nxt = next((placed[d] for d in cs[j + 1:] if d in placed), None)
                lo = order[lines[prev]['scenario_id']] if prev is not None else 0
                hi = order[lines[nxt]['scenario_id']] if nxt is not None else len(lines) - 1
                weak = None
                for h in (hits.get(c, []) if (prev is not None or nxt is not None) and lo <= hi else []):
                    cands = [(t, i) for t, i in seen.get(h['video'], []) if t <= h['t'] + LEAD]
                    names = tok2name.get(parse(c)['speaker'])
                    if cands and h['t'] - cands[-1][0] <= REACH and lo <= cands[-1][1] <= hi                             and not lines[cands[-1][1]]['voice']                             and (not names or lines[cands[-1][1]]['msg_character'] in names
                                 or lines[cands[-1][1]]['msg_character'] in ('', '???')):
                        weak = cands[-1][1]
                        break
                if weak is not None:
                    lines[weak]['voice'] = c
                    placed[c] = weak
                    own[weak] = (0, c)
                    report['heard'].append({'sec': sec, 'clip': c, 'line': lines[weak]['scenario_id'],
                                            'text': lines[weak]['msg_text'], 'weak': True})
                    continue
                nxt = next((placed[d] for d in cs[j + 1:] if d in placed), None)
                lo = order[lines[prev]['scenario_id']] if prev is not None else 0
                hi = order[lines[nxt]['scenario_id']] if nxt is not None else len(lines) - 1
                bounded = prev is not None or nxt is not None
                if lo > hi:                               # neighbours on different branches: no bound
                    lo, hi, bounded = 0, len(lines) - 1, False
                best = max(((text_score(c, i), i) for i in range(lo, hi + 1)
                            if not lines[i]['voice'] and lk[i]), default=(0, None))
                if best[1] is None or best[0] < THRESH:
                    report['unplaced'].append({'sec': sec, 'clip': c, 'asr': asr[c]['text']})
                    continue
                i = best[1]
                lines[i]['voice'] = c
                placed[c] = i
                report['order' if bounded else 'text'].append({'sec': sec, 'clip': c, 'line': lines[i]['scenario_id'],
                                                               'asr': asr[c]['text'], 'text': lines[i]['msg_text'],
                                                               'score': best[0]})
        for i, x in enumerate(lines):
            if x['voice'] and x['voice'] in asr:
                x.setdefault('_src', {})['voice_match'] = {'asr': asr[x['voice']]['text'],
                                                           'how': 'heard' if i in own else 'text'}
        json.dump(lines, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print(sec, f"heard {len(own)} replies {len(reply)} by text {sum(1 for c in clips if c in placed) - len(own) - len(reply)}"
                   f" unplaced {sum(1 for u in report['unplaced'] if u['sec'] == sec)}", flush=True)
    json.dump(report, open(rep_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('heard', len(report['heard']), 'replies', len(report['replies']), 'order', len(report['order']),
          'text', len(report['text']), 'unplaced', len(report['unplaced']))


if __name__ == '__main__':
    main()
