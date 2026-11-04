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
continuing to the recorded next line, unless recordings took both options (the
straightbet 全選択肢 videos reload the choice) and the build kept the replies that
followed each: then each option continues to its own; _src.choice records what was taken and how
long the line stayed up (the player's pace, which auto playback reproduces).

usage: minor_choices.py <build_dir>
"""
import glob, json, os, re, sys

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
UI_WORDS = {'MENU', '分岐発生', '既読', 'NEXT', 'SKIP', 'AUTO', 'LOG', 'SWIPE', 'スタート地点', '現在地', '次に進む', '本編'}
LABEL = re.compile(r'[^、。！？!?…―\s]{2,10}')
REPLY_Y = (270, 450)          # the reply bubble's text rows (recording panel px)
LABEL_Y = (430, 700)          # the option labels beside the portraits
# the first choices come with tutorial popups over the reply bubble (1014: メモリーPT)
TUTORIAL = re.compile(r'メモリー|PT|TUTORIAL|チュートリアル')
POPUP = re.compile(r'ここでは|場合によって|変動|選択肢|ストーリー')


def junk(reply):
    """Lines of a reply reading that are not the reply: tutorial popup text, fragments."""
    return sum(1 for l in reply.split('\n') if len(l) <= 3 or TUTORIAL.search(l) or POPUP.search(l))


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
                        if REPLY_Y[0] <= l['box'][1] <= REPLY_Y[1] and l['box'][0] < 300
                        and not TUTORIAL.search(l['text']))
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
        return max(dict.fromkeys(full), key=full.count)
    return 1 - last_visible, [settle(r) for r in readings]


def branch(nxt, uid, subject, quote):
    return {'uniq_id': 0, 'branch_id': 0, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
            'msg_quote': quote or '', 'msg_quote_subject': subject,
            'transition_list': [{'uniq_id': uid, 'transition_id': 1, 'next_scenario_id': nxt, 'next_section_id': 0,
                                 'next_scene_id': 0, 'next_scenario_label': ''}]}


def read_route(x, src, sightings, units):
    """A route choice (分岐発生) shows the same slider: its labels are the branches'
    msg_quote_subject (msg_quote in builds before 2026-11-04), and the line Subaru says
    for the option under the slider shows in the large bubble. Fills each branch's
    msg_quote with it (as the server data's route branches are shaped) and records the
    option taken."""
    labels = [b['msg_quote_subject'] or b['msg_quote'] for b in x['branch_list']]
    if not all(labels):
        return False
    taken, replies, shown = None, [None, None], None
    for video, t, _ in sightings:
        u = units.get(video, {}).get(round(t, 2))
        res = u and read_choice(u, video, labels)
        if not res:
            continue
        if taken is None:
            taken, shown = res[0], round(u['end'] - u['start'] + 1 / 6, 2)
        replies = [replies[i] or res[1][i] for i in range(2)]
    if taken is None:
        return False
    # a locked option (event condition) shows the lock notice instead of a line, and its
    # label picks up the lock icon as a digit
    locked = [bool(r and '開放条件' in r) for r in replies]
    replies = [None if lk else r for r, lk in zip(replies, locked)]
    labels = [re.sub(r'^\d+', '', lab) if lk else lab for lab, lk in zip(labels, locked)]
    for b, label, reply in zip(x['branch_list'], labels, replies):
        b['msg_quote_subject'], b['msg_quote'] = label, reply or ''
    src['choice'] = {'labels': labels, 'taken': taken, 'replies': replies, 'shown': shown, 'route': True}
    if any(locked):
        src['choice']['locked'] = locked
    return True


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
            succ = [b['transition_list'][0]['next_scenario_id'] for b in x['branch_list']]
            if src.get('t') is None or x['video']:
                continue
            sightings = [(c['video'], c['t'], c['next']) for c in src.get('copies', [])] or [(src['video'], src['t'], None)]
            first = units.get(src['video'], {}).get(round(src['t'], 2))
            if first and '分岐発生' in first['extras'] and len(succ) == 2:
                if read_route(x, src, sightings, units):
                    found.append(f"{x['scenario_id']}:route")
                continue
            # re-runnable: a line already holding a dialogue choice is read again; a line the
            # build gave two successors may be a dialogue choice whose options both were recorded
            if len(succ) > 2 or (len(succ) == 2 and 'choice' not in src and not src.get('copies')):
                continue
            reads = []                           # (taken, replies, next line) per recording of the line
            for video, t, nxt in sightings:
                u = units.get(video, {}).get(round(t, 2))
                labels = u and labels_of(u)
                if not labels or '分岐発生' in u['extras']:
                    continue
                res = read_choice(u, video, labels)
                if not res:
                    continue
                taken, replies = res
                # the unit's steady extras hold the taken reply cleanly (it stays up while the
                # choice closes): prefer them when the sampled reading is missing or garbled
                steady = '\n'.join(e for e in u['extras'] if e not in labels and e not in UI_WORDS and len(e) > 1)
                if steady and 'スワイプ' not in steady and (not replies[taken] or re.search(r'[A-Za-z0-9]', replies[taken])):
                    replies[taken] = steady
                reads.append((labels, taken, replies, u, nxt))
            if not reads:
                continue
            labels, taken, replies, u, _ = reads[0]
            reads = [r for r in reads if r[0] == labels]
            # each option's reply from the cleanest reading among the recordings (a tutorial
            # popup can cover the bubble in one of them)
            replies = [min((r[2][i] for r in reads if r[2][i]), key=junk, default=None) for i in range(2)]
            # each option continues to the line that followed it in a recording that took it
            nxt = [next((r[4] for r in reads if r[1] == i and r[4] in succ), None) for i in range(2)]
            if len(succ) == 2 and None in nxt:
                nxt = [n if n is not None else next((s for s in succ if s not in nxt), succ[0]) for n in nxt]
            nxt = [n if n is not None else succ[0] for n in nxt]
            x['branch_list'] = [branch(nxt[i], x['scenario_id'], labels[i], replies[i]) for i in range(2)]
            # how long the line stayed up in the recording: the player took this long to choose
            src['choice'] = {'labels': labels, 'taken': taken, 'replies': replies,
                             'shown': round(u['end'] - u['start'] + 1 / 6, 2)}
            if len(set(nxt)) > 1:
                src['choice']['next'] = nxt
            found.append(f"{x['scenario_id']}:{labels[taken]}{'*' if len(set(nxt)) > 1 else ''}")
        json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        total += len(found)
        print(os.path.basename(p), len(found), ' '.join(found))
    print(total, 'dialogue choices')


if __name__ == '__main__':
    main()
