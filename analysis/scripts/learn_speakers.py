"""Learn which model each speaker name is, from who the recordings show when they speak.

Proper names come from the game's own speaker tags (talk_chara, viewer/tools/
build_data.py). The descriptions used before a character is introduced (猫耳の少女,
黒衣の女性, 金髪の小柄な少女) are never tagged in the server data; for them the card
detection decides: over the lines a name speaks, the confident cards (CARD_MIN,
CARD_MARGIN over the runner-up) count per model, and the name maps to the model on
at least MIN_SHARE of them (the speaker is often off screen while the listener
shows, so a majority is required, over at least MIN_LINES lines).

Then the whole map (tags + learned) is checked against analysis/expected_speakers.json,
the hand list it replaces: a disagreement is reported, never silently overridden.

Output: archive/detect/speakers_learned.json = {name: {id, lines, share}}
usage: learn_speakers.py [cards.json]
"""
import collections, glob, json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
CARD_MIN, CARD_MARGIN = 0.7, 0.05
MIN_LINES, MIN_SHARE = 3, 0.6


def base(cid):
    m = re.match(r'(citizen_[a-z]+|villager_[a-z]+|[a-z]+)', cid)
    b = m.group(1) + '01'
    return b if os.path.isdir(os.path.join(ROOT, 'viewer', 'public', 'live2d', b)) else cid


def main():
    cards = json.load(open(sys.argv[1] if sys.argv[1:] else os.path.join(ARCHIVE, 'detect', 'cards.json'), encoding='utf-8'))
    tagged = json.load(open(os.path.join(ROOT, 'viewer', 'public', 'data', 'speakers.json'), encoding='utf-8'))
    seen = collections.defaultdict(collections.Counter)
    for f, rs in cards.items():
        p = os.path.join(ARCHIVE, 'rebuild', 'annotated', f)
        if not os.path.exists(p):
            continue
        name_of = {x['scenario_id']: x['msg_character'] for x in json.load(open(p, encoding='utf-8'))}
        for r in rs:
            name = name_of.get(r.get('scenario_id'))
            if not name or r.get('skipped') or not r.get('card'):
                continue
            runner = (r.get('runner_up') or [None, -1])[1]
            if r['card_score'] >= CARD_MIN and r['card_score'] - runner >= CARD_MARGIN:
                # a name is a character, not an outfit: its family's base model (outfits are
                # all tried for a family anyway)
                seen[name][base(r['card'])] += 1
    learned = {}
    for name, c in seen.items():
        if name in tagged:
            continue
        best, n = c.most_common(1)[0]
        total = sum(c.values())
        if total >= MIN_LINES and n >= MIN_SHARE * total:
            learned[name] = {'id': best, 'lines': total, 'share': round(n / total, 2)}
    json.dump(learned, open(os.path.join(ARCHIVE, 'detect', 'speakers_learned.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    # check against the hand list
    expected = json.load(open(os.path.join(ROOT, 'analysis', 'expected_speakers.json'), encoding='utf-8'))
    fam = lambda i: re.match(r'[a-z]+', i).group()
    agree, differ, missing = [], [], []
    for name, want in expected.items():
        got = tagged.get(name) or (learned.get(name) or {}).get('id')
        if not got:
            missing.append(name)
        elif fam(got) == fam(want):
            agree.append(name)
        else:
            differ.append((name, want, got, dict(seen.get(name, {}))))
    print(f'learned {len(learned)} names from the recordings:',
          ', '.join(f"{k}->{v['id']} ({v['lines']}, {v['share']:.0%})" for k, v in sorted(learned.items(), key=lambda kv: -kv[1]['lines'])))
    print(f'against the hand list: {len(agree)} agree, {len(differ)} differ, {len(missing)} not learned')
    for d in differ:
        print('  DIFFER', d)
    if missing:
        print('  not learned:', ', '.join(f"{m} ({sum(seen.get(m, {}).values())} confident lines)" for m in missing))


if __name__ == '__main__':
    main()
