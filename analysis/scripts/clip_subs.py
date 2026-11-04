"""Read the subtitles shown during each matched anime clip.

During a clip the game draws subtitles centred near the bottom of the panel
(y >= SUB_Y), with the speaker on a first line in parentheses: "(銀髪の少女)".
Per clip (match_movies.py output) this collects the subtitle text per OCR
sample, groups consecutive identical/growing text into events, and writes
AdventureVideoData-shaped entries:
  {"name": clip, "command_list": [{"command", "speaker", "serif", "timeline_ms"}]}

usage: clip_subs.py <movies.json> <ocr_raw_dir> <out.json>
"""
import json, os, re, sys
from difflib import SequenceMatcher

SUB_Y = 880
SPEAKER = re.compile(r'^[（(](.+?)[)）]$')


def norm(s):
    return s.replace(' ', '').replace('!', '！').replace('?', '？')


def events(samples):
    ev = []
    for t, text in samples:
        flat = text.replace('\n', '')
        if ev and flat and (SequenceMatcher(None, ev[-1]['flat'], flat).ratio() >= 0.7
                            or flat.startswith(ev[-1]['flat'][:-1]) or ev[-1]['flat'].startswith(flat)) \
                and t - ev[-1]['end'] <= 0.5:
            ev[-1]['texts'].append(text); ev[-1]['end'] = t
            if len(flat) >= len(ev[-1]['flat']):
                ev[-1]['flat'] = flat
            continue
        if flat:
            ev.append({'start': t, 'end': t, 'texts': [text], 'flat': flat})
    out = []
    for e in ev:
        if len(e['texts']) < 3:                     # flicker / transition frames
            continue
        m = max(len(x.replace('\n', '')) for x in e['texts'])
        full = [x for x in e['texts'] if len(x.replace('\n', '')) >= 0.95 * m]
        text = max(dict.fromkeys(full), key=full.count)
        lines = text.split('\n')
        speaker = ''
        if lines and SPEAKER.match(lines[0]):
            speaker, lines = SPEAKER.match(lines[0]).group(1), lines[1:]
        out.append({'start': e['start'], 'speaker': speaker, 'serif': '\n'.join(lines)})
    return out


def main():
    movies = json.load(open(sys.argv[1], encoding='utf-8'))
    res = []
    for m in movies:
        samples = []
        with open(os.path.join(sys.argv[2], m['video'] + '.jsonl'), encoding='utf-8') as f:
            for line in f:
                r = json.loads(line)
                if r['t'] < m['start'] - 0.2:
                    continue
                if r['t'] > m['end'] + 0.2:
                    break
                sub = sorted((l for l in r['lines'] if l['box'][1] >= SUB_Y), key=lambda l: l['box'][1])
                samples.append((r['t'], '\n'.join(norm(l['text']) for l in sub)))
        cmds = [{'command': 'serif', 'speaker': e['speaker'], 'serif': e['serif'],
                 'timeline_ms': int(round((e['start'] - m['start']) * 1000))} for e in events(samples)]
        res.append(dict(m, command_list=cmds))
        print(m['clip'], len(cmds), 'subtitles')
    json.dump(res, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
