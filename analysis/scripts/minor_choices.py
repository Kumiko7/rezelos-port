"""Recover the dialogue choices the recordings show (Subaru's replies).

Besides the route choices (分岐発生, build_sections.py), most scenes ask Subaru to
pick one of two replies: a slider between two small Subaru portraits, each with
an option label (msg_quote_subject: 確認する / 予言する). The option under the
slider is the current one; its label is hidden and its reply (msg_quote) shows in
a second, unnamed bubble below the speaker's. On confirm the reply flashes and
the scene goes on. Only the taken path is recorded, so:

  - the line's OCR unit shows exactly two short option labels in its extras
  - in the last raw sample before the choice closes, the visible label is the one
    NOT taken; the reply bubble then holds the taken option's reply
  - a reply seen while the other label was hidden is the other option's reply

The line gets branch_list = [left option, right option] (portrait order), both
continuing to the recorded next line; _src.choice records what was taken and how
long the line stayed up (the player's pace, which auto playback reproduces).

usage: minor_choices.py <build_dir>
"""
import glob, json, os, re, sys

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
UI_WORDS = {'MENU', '分岐発生', '既読', 'NEXT', 'SKIP', 'AUTO', 'LOG', 'SWIPE', 'スタート地点', '現在地', '次に進む', '本編'}
LABEL = re.compile(r'[^、。！？!?…―\s]{2,10}')
REPLY_Y = (270, 450)          # the reply bubble's text rows (recording panel px)
LABEL_Y = (430, 700)          # the option labels beside the portraits


def labels_of(unit):
    ex = [e for e in unit['extras'] if e not in UI_WORDS and not re.fullmatch(r'[A-Za-z0-9 ]+', e)]
    lab = [e for e in ex if LABEL.fullmatch(e)]
    return lab if len(lab) == 2 else None


def samples(video, t0, t1, cache={}):
    if video not in cache:
        cache[video] = [json.loads(l) for l in open(os.path.join(ARCHIVE, 'ocr_raw', video + '.jsonl'), encoding='utf-8')]
    return [r for r in cache[video] if t0 <= r['t'] <= t1]


def read_choice(unit, video, labels):
    """(taken index, replies[2]) from the raw samples of the unit, or None."""
    rows = samples(video, unit['start'], unit['end'] + 0.5)
    seen, readings, last_visible = [], [[], []], None
    for r in rows:
        vis = [i for i, lab in enumerate(labels)
               if any(l['text'] == lab and LABEL_Y[0] <= l['box'][1] <= LABEL_Y[1] for l in r['lines'])]
        reply = '\n'.join(l['text'] for l in sorted(r['lines'], key=lambda l: l['box'][1])
                        if REPLY_Y[0] <= l['box'][1] <= REPLY_Y[1] and l['box'][0] < 300)
        if len(vis) == 1:
            last_visible = vis[0]
            current = 1 - vis[0]                    # the hidden label is the one under the slider
            if len(reply) >= 2:
                readings[current].append(reply)
        seen.append(vis)
    if last_visible is None:
        return None
    # a reply slides in and out with the slider: take the most frequent of the full-length
    # readings, not one caught mid-animation
    def settle(rs):
        if not rs:
            return None
        m = max(len(r) for r in rs)
        full = [r for r in rs if len(r) >= 0.9 * m]
        return max(set(full), key=full.count)
    return 1 - last_visible, [settle(r) for r in readings]


def branch(nxt, uid, subject, quote):
    return {'uniq_id': 0, 'branch_id': 0, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
            'msg_quote': quote or '', 'msg_quote_subject': subject,
            'transition_list': [{'uniq_id': uid, 'transition_id': 1, 'next_scenario_id': nxt, 'next_section_id': 0,
                                 'next_scene_id': 0, 'next_scenario_label': ''}]}


def main():
    build = sys.argv[1]
    units = {os.path.basename(p)[:-5]: {round(u['start'], 2): u for u in json.load(open(p, encoding='utf-8'))}
             for p in glob.glob(os.path.join(ARCHIVE, 'ocr_units', '*.json'))}
    total = 0
    for p in sorted(glob.glob(os.path.join(build, 'ch*_s*[0-9].json'))):
        lines = json.load(open(p, encoding='utf-8'))
        found = []
        for x in lines:
            src = x.get('_src') or {}
            # re-runnable: a line already holding a dialogue choice is read again
            if (len(x['branch_list']) != 1 and 'choice' not in src) or src.get('t') is None or x['video']:
                continue
            u = units.get(src['video'], {}).get(round(src['t'], 2))
            labels = u and labels_of(u)
            if not labels:
                continue
            res = read_choice(u, src['video'], labels)
            if not res:
                continue
            taken, replies = res
            # the unit's steady extras hold the taken reply cleanly (it stays up while the
            # choice closes): prefer them when the sampled reading is missing or garbled
            steady = '\n'.join(e for e in u['extras'] if e not in labels and e not in UI_WORDS and len(e) > 1)
            if steady and 'スワイプ' not in steady and (not replies[taken] or re.search(r'[A-Za-z0-9]', replies[taken])):
                replies[taken] = steady
            nxt = x['branch_list'][0]['transition_list'][0]['next_scenario_id']
            x['branch_list'] = [branch(nxt, x['scenario_id'], labels[i], replies[i]) for i in range(2)]
            # how long the line stayed up in the recording: the player took this long to choose
            src['choice'] = {'labels': labels, 'taken': taken, 'replies': replies,
                             'shown': round(u['end'] - u['start'] + 1 / 6, 2)}
            found.append(f"{x['scenario_id']}:{labels[taken]}")
        json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        total += len(found)
        print(os.path.basename(p), len(found), ' '.join(found))
    print(total, 'dialogue choices')


if __name__ == '__main__':
    main()
