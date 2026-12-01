"""Place story voice clips no line plays, by their numbering slot and their speech (2026-11-23).

A story clip is named advs_<speaker>_<CCC><route>_<EESS><n>: n is its place in the scene group's voice sequence (both
options of every choice included). voice_skeleton.py lists, for each unplaced clip, the lines between its placed
neighbours in that sequence (`candidates`). Most leftovers are grunts and breaths whose speech reading matches no text,
so chapter 1's text-only placement (ch1-lock.md) left them; the slot and the speaker pin many of them down.

Two passes, a line never takes two clips, and only lines with no story clip are filled (a generic cue vo_adv_* is
replaced, as the client plays one voice per line):
  slot  the clip's same-speaker candidates in its slot (a `mob` clip: lines of unnamed speakers, whom no clip family
        voices). A closed slot (both neighbours placed, no other clip missing there) with one line and no reading:
        placed whatever the text. One candidate otherwise: placed when its text is a short exclamation (<= SHORT characters) or reads like the
        clip (ratio >= TEXT_MIN). Several: the one whose text reads like the clip, TEXT_MIN and LEAD ahead.
  text  a clip with a real reading (>= 4 characters) and no slot placement: the same-speaker line of its section with no
        story clip whose text reads like it (TEXT_ANY, LEAD ahead). Catches a second take named _01 that belongs to the
        other option's path (3022's advs_subaru_101hon_020518_01 on line 99).
Readings Whisper invents on near-silence (ご視聴ありがとうございました, empty) count as no reading.

Writes `lines` overrides (set voice, tag voice-slot-chN) into analysis/overrides/lines.json, added to that tag's
entries. Run voice_skeleton.py first (system Python), then this, then apply_detections.py (--relock for a locked
chapter) and diff_fields.py: only `voice` may move.

usage: place_slot_clips.py --chapter N [--write]     (without --write: print what it would place)
"""
import argparse, collections, difflib, glob, json, os, re, sys, unicodedata

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SKEL = os.path.join(ROOT, 'archive', 'detect', 'voice_skeleton.json')
OVR = os.path.join(ROOT, 'analysis', 'overrides', 'lines.json')
SHORT, TEXT_MIN, LEAD = 8, 0.5, 0.2
TEXT_ANY = 0.7          # the text pass searches the whole section, so it asks for more
SLOT_MAX = 8            # a text pick inside a slot only among this many candidates (an open-ended slot runs to the
                        # section's end: 3051's had 104, and 「ちょうどいい」 picked 「(ちょろい……)」 at 0.60)
DIGITS = dict(zip('0123456789', ['ぜろ', 'いち', 'に', 'さん', 'し', 'ご', 'ろく', 'なな', 'はち', 'きゅう']))
NOISE = ('ご視聴ありがとうございました', 'ご視聴ありがとうございます', 'チャンネル登録')


def kana(s):
    """Normalised reading for comparison: NFKC, katakana as hiragana, no punctuation, long vowels and small tsu out."""
    s = unicodedata.normalize('NFKC', s or '')
    s = ''.join(DIGITS.get(c, c) for c in s)          # counting: 1、2 is いち、に
    s = ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)
    return re.sub(r'[\s\W_ーっ〜~…・]', '', s)


def ratio(a, b):
    a, b = kana(a), kana(b)
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def real_reading(t):
    t = (t or '').strip()
    return bool(kana(t)) and not any(n in t for n in NOISE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chapter', type=int, required=True)
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    n = a.chapter
    tag = f'voice-slot-ch{n}'
    ann = {}
    for p in glob.glob(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', f'ch{n:03d}_s*[0-9].json')):
        ann[int(re.search(r'_s(\d+)\.json$', p)[1])] = {x['scenario_id']: x for x in json.load(open(p, encoding='utf-8'))}
    has_story = lambda x: 'advs_' in (x.get('voice') or '')
    # speakers some clip family voices (a line of theirs with a non-mob story clip): a mob clip goes to anyone else
    named = {x['msg_character'] for by in ann.values() for x in by.values()
             if has_story(x) and not re.search(r'advs_mob_', x['voice'])}
    skel = [u for u in json.load(open(SKEL, encoding='utf-8'))['unplaced'] if u['sec'] // 1000 == n and u['sec'] in ann]
    taken, out, why_not = set(), [], collections.Counter()

    def free(sec, sid):
        x = ann[sec].get(sid)
        return x is not None and not has_story(x) and (sec, sid) not in taken

    def ok_speaker(u, x, same):
        return same if u['speaker'] != 'mob' else (x['msg_character'] not in named)

    def place(u, sec, sid, how, score):
        taken.add((sec, sid))
        x = ann[sec][sid]
        s = x['_src']
        c = (s.get('copies') or [{'video': s['video'], 't': s['t']}])[0]
        out.append({'section': f'ch{n:03d}_s{sec}.json', 'scenario_id': sid, 'video': c['video'], 't': c['t'],
                    'set': {'voice': u['clip']}, 'tag': tag,
                    'reason': f"{how}: {u['clip']} (reading {u['asr']!r}, {u['dur']:.1f} s) between {u['prev']} and "
                              f"{u['next']}; line {x['msg_text'][:20]!r}" + (f', text {score:.2f}' if score is not None else '')
                              + (f"; replaces the cue {x['voice']}" if x.get('voice') else '')})

    left = []
    for u in skel:          # slot pass
        cands = [c for c in u['candidates'] if free(u['sec'], c['sid'])
                 and ok_speaker(u, ann[u['sec']][c['sid']], c['same_speaker'])]
        reading = u['asr'] if real_reading(u['asr']) else ''
        if len(cands) == 1:
            t = cands[0]['text']
            r = ratio(reading, t) if reading else 0.0
            # a closed slot: both neighbours placed, this the only clip missing between them, one line there, and no reading
            # to contradict it (2026-11-30: 4012's 「ぬぐぐぐぐぐぐぐぐ……」 between Julius's 010412 and 010414 is nine sounds,
            # and Whisper hears nothing in it). A real reading that differs still blocks: 4022's 「またね。」 on a dash
            # bubble, 4042's 「ふふ」 on a narration line labelled スバル.
            if (u['prev'] and u['next'] and len(u.get('unplaced_between') or [u['clip']]) == 1 and len(u['candidates']) == 1
                    and not reading and not (len(kana(t)) > 8 and u['dur'] < 0.06 * len(kana(t)))):
                # (the last condition: a clip far too short to say the line is not its voice, 5313:49's 0.5 s on 16 sounds)
                place(u, u['sec'], cands[0]['sid'], 'slot, the one line of a closed slot', r if reading else None)
                continue
            if len(kana(t)) <= SHORT or r >= TEXT_MIN:
                place(u, u['sec'], cands[0]['sid'], 'slot, the one same-speaker line', r if reading else None)
                continue
            why_not['slot: one candidate, long line, reading differs'] += 1
        elif 1 < len(cands) <= SLOT_MAX and reading:
            sc = sorted(((ratio(reading, c['text']), c['sid']) for c in cands), reverse=True)
            if sc[0][0] >= TEXT_MIN and sc[0][0] - sc[1][0] >= LEAD:
                place(u, u['sec'], sc[0][1], f'slot, best of {len(cands)} by text', sc[0][0])
                continue
            why_not['slot: several candidates, text undecided'] += 1
        else:
            why_not['slot: no free same-speaker line' if not cands else 'slot: too many candidates' if len(cands) > SLOT_MAX
                    else 'slot: several candidates, no reading'] += 1
        left.append(u)
    for u in left:          # text pass
        if not real_reading(u['asr']) or len(kana(u['asr'])) < 4:
            why_not['text: no usable reading'] += 1
            continue
        by = ann[u['sec']]
        sc = sorted(((ratio(u['asr'], x['msg_text']), sid) for sid, x in by.items() if free(u['sec'], sid)
                     and ok_speaker(u, x, x['msg_character'] and u['speaker'] in speaker_names(x))), reverse=True)
        if sc and sc[0][0] >= TEXT_ANY and (len(sc) == 1 or sc[0][0] - sc[1][0] >= LEAD):
            place(u, u['sec'], sc[0][1], 'text, anywhere in the section', sc[0][0])
        else:
            why_not['text: no line reads like it'] += 1
    print(f'chapter {n}: {len(skel)} unplaced clips, {len(out)} placed; not placed: {dict(why_not)}')
    for e in out:
        print(f"  {e['section'][7:11]}:{e['scenario_id']:<4} {e['reason'][:150]}")
    if a.write:
        # added to the tag's earlier entries, not in place of them: a clip an earlier run placed is applied, so the
        # skeleton counts it as placed and this run does not place it again (2026-11-29: a rerun for the 838 new lines
        # would have dropped chapters 3-4's 53 placements). An earlier entry for the same line wins.
        o = json.load(open(OVR, encoding='utf-8'))
        line = lambda e: (e['section'], e.get('scenario_id'), e.get('video'), e.get('t'))
        have = {line(e) for e in o['lines'] if e.get('tag') == tag}
        o['lines'] += [e for e in out if line(e) not in have]
        tmp = OVR + '.tmp'
        json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(tmp, OVR)
        print('->', OVR, len([e for e in out if line(e) not in have]), 'added')


_SPEAKERS = None


def speaker_names(x):
    """The clip speaker ids a line's speaker can carry: from the lines whose story clip names both (subaru <- スバル)."""
    global _SPEAKERS
    if _SPEAKERS is None:
        _SPEAKERS = collections.defaultdict(set)
        for p in glob.glob(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', 'ch*_s*[0-9].json')):
            for y in json.load(open(p, encoding='utf-8')):
                m = re.match(r'advs_(.+?)_\d{3}', y.get('voice') or '')
                if m and y['msg_character']:
                    _SPEAKERS[y['msg_character']].add(m.group(1))
    return _SPEAKERS.get(x['msg_character'], set())


if __name__ == '__main__':
    sys.exit(main())
