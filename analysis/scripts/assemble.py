"""Rebuild scenario sections from server data + aligned OCR of gameplay video.

For each section touched by the alignment (align_units.py output):
  * server lines matched by a video line get the video's text (cleaned) and
    speaker name; everything else (bg, music, character, motion, voice,
    branches) is kept from the server line
  * between two matched lines, server lines the video skipped and video lines
    the server lacks are paired up: similar ones become replacements, extra
    video lines are inserted, dash-only server lines ("――――。", which OCR
    can't read) are kept as-is
  * scenario ids are renumbered and transitions rewired around insertions
Optional annotations (voices, movies) are applied by apply_extras().

usage: assemble.py <aligned.json> <server_scenario_dir> <out_dir> <report.json>
"""
import copy, glob, json, os, re, sys
from rapidfuzz import fuzz

DASHES = re.compile(r'―+')
CONFUSABLE = {('カ', '力'), ('ロ', '口'), ('二', 'ニ'), ('ニ', '二'), ('工', 'エ'), ('エ', '工'), ('夕', 'タ'),
              ('タ', '夕'), ('へ', 'ヘ'), ('ヘ', 'へ'), ('べ', 'ベ'), ('ベ', 'べ'), ('ぺ', 'ペ'), ('ペ', 'ぺ'),
              ('一', 'ー'), ('ー', '一'), ('ハ', '八'), ('八', 'ハ'), ('卜', 'ト'), ('ト', '卜'), ('力', 'カ'),
              ('口', 'ロ'), ('つ', 'っ'), ('っ', 'つ'), ('ゃ', 'や'), ('や', 'ゃ'), ('ょ', 'よ'), ('よ', 'ょ'),
              ('ゅ', 'ゆ'), ('ゆ', 'ゅ'), ('ぁ', 'あ'), ('あ', 'ぁ'), ('ぇ', 'え'), ('え', 'ぇ'), ('ッ', 'ツ'),
              ('ツ', 'ッ'), ('シ', 'ツ'), ('ツ', 'シ'), ('ソ', 'ン'), ('ン', 'ソ'), ('.', '…'), ('・', '…')}
JP = re.compile(r'[ぁ-んァ-ヶ一-龯々〆ー―…、。！？「」『』（）・〜～\u3000\n]')


def flat(s):
    return re.sub(r'[\s\u3000]', '', s.replace('!', '！').replace('?', '？'))


def is_dash_only(s):
    return bool(s) and not re.sub(r'[―ー。、！？…\s\u3000]', '', s)


def good_unit(u):
    """A unit that is plausibly a real dialogue line (not battle/menu UI)."""
    t = flat(u['text'])
    x0, y0 = u['box']
    # dialogue bubbles/narration start at x≈150-240, y≈95-200; battle skill
    # names and tutorial popups sit elsewhere
    if len(t) < 2 or u["samples"] < 4 or not (140 <= x0 <= 300 and 90 <= y0 <= 260):
        return False
    # (D9, 2026-11-18) the OCR reads a thought line's brackets as ASCII ( ) and the dots of a closing …… as …. ; on a
    # short line those two or three characters took the share under 0.9 (and a wave dash read as ~), and 117 units were
    # dropped, among them
    # Subaru's thoughts at every death in 1024-1029 ("(……あ、死んだ)"). They count as Japanese punctuation here.
    t = re.sub(r'(?<=…)\.+', '', t.replace('(', '（').replace(')', '）').replace('~', '〜'))
    if sum(1 for c in t if JP.match(c)) / len(t) >= 0.9:
        return True
    # (2026-11-19) Digits and all-capital Latin words are part of some lines (「聖金貨5000枚」, 「NPCモブ」, 「FOE」,
    # 「2対2」); they count as Japanese when the unit has a speaker tab. Battle and menu text (「Complete」, 「X1.0」,
    # 「本編:ミミVerへ移行」, tab-less tutorial captions) has none, or mixed-case words, and still fails.
    if not speaker_tab(u.get('name')):
        return False
    t = re.sub(r'[A-ZＡ-Ｚ]{2,}(?![a-zａ-ｚ])', lambda m: '漢' * len(m.group()), t)
    t = re.sub(r'[0-9０-９]', '漢', t)
    return sum(1 for c in t if JP.match(c)) / len(t) >= 0.9


def speaker_tab(name):
    """A name tab that is a speaker: Japanese, not the battle / skip UI the OCR reads in the tab's place."""
    name = (name or '').strip()
    return bool(name) and not re.search(r'[A-Za-z0-9]', name) and sum(1 for c in name if JP.match(c)) >= len(name) / 2


def fix_dashes(t):
    """Dashes come in pairs (――, ――――). OCR often reads ―― as one ―, and
    sometimes as 一一 (kanji 'one'); restore even-length runs."""
    t = re.sub(r'(?<=[ぁ-んァ-ヶ、。！？…])一{2,}|一{2,}(?=[ぁ-んァ-ヶ、。！？…―])', lambda m: '―' * len(m.group()), t)
    return DASHES.sub(lambda m: '―' * max(2, len(m.group()) + len(m.group()) % 2), t)


BIGRAMS = None          # optional {bigram: count}; set by the caller to arbitrate 1-char disagreements


def plausible(seg, ctx_l, ctx_r):
    if not BIGRAMS:
        return 0
    s = ctx_l[-1:] + seg + ctx_r[:1]
    return sum(BIGRAMS.get(s[i:i + 2], 0) for i in range(len(s) - 1))


def fix_text(ocr, server=''):
    """Clean OCR text; borrow from the server line where OCR is known-weak."""
    t = ocr.replace('!', '！').replace('?', '？')
    t = re.sub(r'(…+)[.・]+', r'\1', t)              # "……." -> "……"
    t = fix_dashes(t)
    # single-character confusions: trust the server when it is otherwise the same line
    srv = server.replace('\u3000', '').replace(' ', '').replace('\n', '')
    if srv and fuzz.ratio(t.replace('\n', ''), srv) >= 85:
        from difflib import SequenceMatcher
        flatt = t.replace('\n', '')
        out, sm = [], SequenceMatcher(None, flatt, srv, autojunk=False)
        for op, a0, a1, b0, b1 in sm.get_opcodes():
            seg = flatt[a0:a1]
            if op == 'replace' and a1 - a0 == b1 - b0 and all((x, y) in CONFUSABLE for x, y in zip(seg, srv[b0:b1])):
                seg = srv[b0:b1]
            elif op == 'replace' and a1 - a0 == b1 - b0 == 1:
                # one character differs: keep whichever reads like real Japanese in context
                if plausible(srv[b0:b1], flatt[:a0], flatt[a1:]) > 3 * plausible(seg, flatt[:a0], flatt[a1:]) + 2:
                    seg = srv[b0:b1]
            out.append(seg)
        fixed = ''.join(out)
        if len(fixed) == len(flatt):               # re-insert the bubble line breaks
            res, k = [], 0
            for ch in t:
                if ch == '\n':
                    res.append('\n')
                else:
                    res.append(fixed[k]); k += 1
            t = ''.join(res)
    # mid-line ！/？ followed by more text gets an ideographic space (house style)
    t = re.sub(r'([！？]+)(?=[^！？\n」』）\u3000])', '\\1\u3000', t)
    return t


def best_by_line(aligned):
    """server (sec, idx) -> best unit across all videos."""
    best = {}
    for vid, units in aligned.items():
        for u in units:
            if u['sec'] is None:
                continue
            k = (u['sec'], u['idx'])
            if k not in best or (u['score'], u['samples']) > (best[k]['score'], best[k]['samples']):
                best[k] = dict(u, video=vid)
    return best


def gaps(aligned):
    """(sec, idx_a, idx_b) -> list of good unmatched units seen between two matched lines."""
    out = {}
    for vid, units in aligned.items():
        last = None
        pend = []
        for u in units:
            if u['sec'] is None:
                if good_unit(u):
                    pend.append(dict(u, video=vid))
                continue
            if last and last['sec'] == u['sec'] and u['idx'] > last['idx'] and pend:
                k = (u['sec'], last['idx'], u['idx'])
                if k not in out or len(pend) > len(out[k]):
                    out[k] = pend
            last, pend = u, []
    return out


def movie_anchors(aligned, movies):
    """(sec, idx) -> movies that start after that line (last matched line before the clip)."""
    out = {}
    for m in movies:
        prev = None
        for u in aligned.get(m['video'], []):
            if u['start'] >= m['start']:
                break
            if u['sec'] is not None:
                prev = u
        if prev is None:
            continue
        out.setdefault((prev['sec'], prev['idx']), []).append(m)
    return out


def rebuild(sec, lines, best, gap_units, report, movies=None):
    """Return the new scenario_list for one section."""
    entries = []           # (kind, server_line or None, unit or None, insert_after_entry_index)
    matched = sorted(i for (s, i) in best if s == sec)
    used_gap = set()
    for i, line in enumerate(lines):
        u = best.get((sec, i))
        entries.append({'kind': 'matched' if u else 'kept', 'line': line, 'unit': u})
    # fill gaps between consecutive matched lines
    inserts = {}           # entry index -> [units inserted after it]
    for a, b in zip(matched, matched[1:]):
        units = gap_units.get((sec, a, b), [])
        skipped = [i for i in range(a + 1, b) if not is_dash_only(lines[i]['msg_text'])]
        ui = 0
        for i in skipped:
            if ui >= len(units):
                break
            # pair the next unit with this skipped line if they look alike, or if
            # counts line up one-to-one (truncated server lines)
            sim = fuzz.ratio(flat(units[ui]['text']), flat(lines[i]['msg_text']))
            if sim >= 40 or len(units) - ui == len(skipped) - skipped.index(i):
                entries[i] = {'kind': 'replaced', 'line': lines[i], 'unit': units[ui]}
                report['replaced'].append({'sec': sec, 'server': lines[i]['msg_text'], 'video': units[ui]['text']})
                ui += 1
        rest = units[ui:]
        if rest:
            # insert after the last entry before b that was shown (matched/replaced), else after a
            anchor = max([a] + [i for i in skipped if entries[i]['kind'] == 'replaced'])
            inserts.setdefault(anchor, []).extend(rest)
            for u in rest:
                report['inserted'].append({'sec': sec, 'after': lines[anchor]['msg_text'], 'video': u['text'],
                                           'name': u['name'], 't': u['start'], 'v': u['video']})
    # anime clips play after the last line shown before them
    for (s, i), ms in (movies or {}).items():
        if s != sec:
            continue
        for m in ms:
            inserts.setdefault(i, []).append({'movie': m, 'start': m['start']})
            report['movies'].append({'sec': sec, 'after': lines[i]['msg_text'], 'clip': m['clip'], 't': m['start'], 'v': m['video']})
    # emit in order, with inserted lines/clips after their anchor in time order
    out = []
    for i, e in enumerate(entries):
        out.append(e)
        for u in sorted(inserts.get(i, []), key=lambda u: u['start']):
            if 'movie' in u:
                out.append({'kind': 'movie', 'line': None, 'unit': None, 'movie': u['movie'], 'after': i})
            else:
                out.append({'kind': 'inserted', 'line': None, 'unit': u, 'after': i})
    return finish(sec, out, report)


def finish(sec, entries, report):
    # new ids, metadata, text
    old2new = {}
    for n, e in enumerate(entries, 1):
        if e['line'] is not None:
            old2new[e['line']['scenario_id']] = n
    res = []
    for n, e in enumerate(entries, 1):
        if e['line'] is not None:
            x = copy.deepcopy(e['line'])
        else:
            x = copy.deepcopy(res[-1]) if res else {}
            x.update(voice='', video='', command=['', '', ''], scenario_type=1, battle_stage_id=0, is_root=0)
            x['branch_list'] = copy.deepcopy(res[-1]['branch_list']) if res else []
        if e['kind'] == 'movie':
            # CardSetMovie: the line's video plays (bg forced to black); subtitles come from video_list
            x.update(msg_text='', msg_character='', character='', character_image='', motion='', talk_chara='0',
                     video=e['movie']['clip'], bg_picture='adv_bg001_black')
            x['_src'] = {'video': e['movie']['video'], 't': e['movie']['start'], 'kind': 'movie',
                         'match_score': e['movie']['score']}
        u = e['unit']
        if u is not None:
            x['msg_text'] = fix_text(u['text'], e['line']['msg_text'] if e['line'] else '')
            if u.get('name'):
                x['msg_character'] = u['name'].replace('?', '？') if u['name'] not in ('???', '？？？') else '???'
            x['_src'] = {'video': u['video'], 't': u['start'], 'kind': e['kind'], 'ocr': u['text']}
            if u.get('extras'):
                x['_src']['choices'] = u['extras']
        x['scenario_id'] = n
        x['uniq_id'] = sec * 10 ** 8 + 1 * 10 ** 4 + n          # every section is scene 1 on this server
        res.append(x)
    # rewire transitions
    for n, (e, x) in enumerate(zip(entries, res), 1):
        for b in x['branch_list']:
            for t in b['transition_list']:
                if t['next_scenario_label'] == 'FINISH':
                    t['next_scenario_id'] = n
                elif t.get('next_scenario_id') in old2new and e['kind'] not in ('inserted', 'movie'):
                    t['next_scenario_id'] = old2new[t['next_scenario_id']]
                t['uniq_id'] = n
    # an inserted line takes over its predecessor's outgoing transitions;
    # the predecessor now points at the inserted line
    for n, e in enumerate(entries, 1):
        if e['kind'] not in ('inserted', 'movie'):
            continue
        prev, cur = res[n - 2], res[n - 1]
        cur['branch_list'] = copy.deepcopy(prev['branch_list'])
        for b in cur['branch_list']:
            for t in b['transition_list']:
                t['uniq_id'] = n
                if t['next_scenario_label'] == 'FINISH':
                    t['next_scenario_id'] = n
        prev['branch_list'] = [{'uniq_id': 0, 'branch_id': 0, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
                                'msg_quote': '', 'msg_quote_subject': '',
                                'transition_list': [{'uniq_id': n - 1, 'transition_id': 1, 'next_scenario_id': n,
                                                     'next_section_id': 0, 'next_scene_id': 0,
                                                     'next_scenario_label': ''}]}]
    return res


def main():
    aligned = json.load(open(sys.argv[1], encoding='utf-8'))
    src, out_dir, rep_path = sys.argv[2], sys.argv[3], sys.argv[4]
    movies = json.load(open(sys.argv[5], encoding='utf-8')) if len(sys.argv) > 5 else []
    os.makedirs(out_dir, exist_ok=True)
    best, gap_units = best_by_line(aligned), gaps(aligned)
    anchors = movie_anchors(aligned, movies)
    report = {'replaced': [], 'inserted': [], 'movies': [], 'sections': {}}
    for sec in sorted({s for s, _ in best}):
        path = glob.glob(os.path.join(src, f'ch*_s{sec}.json'))[0]
        lines = json.load(open(path, encoding='utf-8'))
        new = rebuild(sec, lines, best, gap_units, report, anchors)
        vids = [{'name': x['video'], 'command_list': [dict(c, serif=fix_text(c['serif'])) for c in m['command_list']]}
                for x in new if x['video'] for m in movies if m['clip'] == x['video']]
        if vids:
            json.dump(vids, open(os.path.join(out_dir, os.path.basename(path).replace('.json', '.videos.json')), 'w',
                                 encoding='utf-8'), ensure_ascii=False, indent=2)
        kinds = {}
        for x in new:
            k = x.get('_src', {}).get('kind', 'kept')
            kinds[k] = kinds.get(k, 0) + 1
        report['sections'][sec] = {'server_lines': len(lines), 'new_lines': len(new), **kinds}
        json.dump(new, open(os.path.join(out_dir, os.path.basename(path)), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)
    json.dump(report, open(rep_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for s, r in report['sections'].items():
        print(s, r)


if __name__ == '__main__':
    main()
