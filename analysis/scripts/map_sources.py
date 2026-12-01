"""X1 coverage audit (2026-11-19): map every section of the master data to the YouTube recordings that show it.

Sources (listings saved with yt-dlp --flat-playlist, "id|duration|title" per line, in archive/external/):
  straightbet8095        yt_straightbet8095.txt       全選択肢 (every choice both ways), tapped through at ×5, 1080×1440;
                                                      chapter 1's own list is archive/playlist_sb.txt
  リゼロス　ストーリーなど  yt_rezeros_story_channel.txt   one video per section and choice path (選択肢左 / 右), every
                                                      chapter, the OVA, short stories, events, quests, tutorial; the
                                                      master data's own section names for short stories, quests and
                                                      the tutorial are this channel's titles
A video is matched to a section by its chapter (title token), episode (第N話 with -前編 / -後編 / A-C, or 幕間:<who>),
route (本編, 本編：<x>Ver., IFルート：<x>) and, where the master data names a section by a full title, by that title.

Writes archive/sources.json {section id: {chapter, name, route, desc, sources: [{channel, id, title, duration}]}} and,
per chapter that has straightbet uploads, archive/playlist_sb_ch<N>.txt; per chapter, archive/playlist_st_ch<N>.txt
(the story channel). Prints a histogram of sections by number of sources and the videos it could not place.

usage: map_sources.py [--write-playlists]
"""
import collections, json, os, re, sys
from rapidfuzz import fuzz

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
BASE = os.path.join(ROOT, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json')
CHANNELS = {'straightbet8095': 'yt_straightbet8095.txt', 'rezeros_story': 'yt_rezeros_story_channel.txt'}
CHAPTER_TOKENS = [            # (pattern in a title, chapter id); first hit wins
    (r'ショートストーリー', 911),                          # first: short stories name the chapters they announce
    (r'第1章', 1), (r'第2章', 2), (r'新章[1１]', 3), (r'第3章前編', 4), (r'第3章後編', 5), (r'新章[2２]', 6),
    (r'OVA第1弾|Memory\s*Snow', 7), (r'新章[3３]', 8), (r'新章[4４]', 9), (r'サマーパーティ', 910),
    (r'追憶郷クエスト', 912), (r'遊園地デート', 913), (r'ホロゥパニック', 914),
    (r'ショコラパラダイス', 915), (r'空と夢と希望の大地', 916), (r'集いし仲間たち', 917),
    (r'イベント\s*勇者エミリア', (916, 917)),              # straightbet: one series for both parts
    (r'大球宴', 918),
    (r'チュートリアル\s*ストーリー', 919), (r'超越再現\s*ストーリー', 920), (r'追憶郷\】?\s*プロローグ|プロローグ・チュートリアル', 0),
]
SKIP = re.compile(r'まとめ|キャラ獲得時|キャラ強化時|ホーム画面|イラスト|スチル|ボイス集|ループ|放送|PV|攻略|bgm|BGM|一覧|オープニング|その他|サービス終了')


def norm(s):
    s = (s or '').replace('[♪]', '').replace(':', '：').replace('ver.', 'Ver.').replace('ｖｅｒ', 'Ver')
    return re.sub(r'[\s　]', '', s)


def episode(title):
    m = re.search(r'第(\d+)話(?:[-‐ー]?(前編|後編)|([A-Z]))?(-\d)?', title)
    if m:
        return f'第{m.group(1)}話' + (f'-{m.group(2)}' if m.group(2) else '') + (m.group(3) or '') + (m.group(4) or '')
    m = re.search(r'幕間[:：]\s*([^\s　【]+)', title)
    return f'幕間：{m.group(1)}' if m else None


def route(title):
    t = norm(title)
    m = re.search(r'(IFルート：[^【（]+?|本編：[^【（]+?|本編)(?=選択肢|一部|フル|アニメ|【|（|第|$)', t)
    return m.group(1) if m else None


def main():
    base = json.load(open(BASE, encoding='utf-8'))
    secs = {}
    for c in base['AdventureSection']:
        for s in c['section_list']:
            secs[s['id']] = dict(s, chapter=c['chapter_id'])
    scene_names = {x['section_id']: [norm(y['name']) for y in x['scene_list']] for x in base['AdventureScene']}
    scene_routes = {x['section_id']: {norm(y.get('route_name')) for y in x['scene_list']} for x in base['AdventureScene']}
    by_ch = collections.defaultdict(list)
    for s in secs.values():
        by_ch[s['chapter']].append(s)
    out = {sid: {'chapter': s['chapter'], 'name': s['name'], 'route': s['route_name'], 'desc': s.get('desc', ''),
                 'sources': []} for sid, s in secs.items()}
    unplaced = collections.defaultdict(list)
    for ch_name, f in CHANNELS.items():
        for line in open(os.path.join(ROOT, 'external', f), encoding='utf-8'):
            parts = line.rstrip('\n').split('|', 2)
            if len(parts) < 3 or not parts[0] or parts[0].startswith(('Deprecated', 'WARNING')):
                continue
            vid, dur, title = parts
            if SKIP.search(title):
                continue
            chapter = next((c for p, c in CHAPTER_TOKENS if re.search(p, title)), None)
            if chapter is None:
                unplaced[ch_name].append(f'no chapter: {title}')
                continue
            cands = [s for c in (chapter if isinstance(chapter, tuple) else (chapter,)) for s in by_ch.get(c, [])]
            ep, rt = episode(title), route(title)
            best, how = None, ''
            # 1. a section the master data names by a full title (short stories, quests, 幕間, tutorial)
            full = [(fuzz.ratio(norm(s['name']), norm(title)), s) for s in cands if len(norm(s['name'])) > 12]
            if full:
                sc, s = max(full, key=lambda x: x[0])
                if sc >= 85:
                    best, how = s, f'title {sc:.0f}'
            # 1b. a quest by its code (「4-30」), an interlude by whose it is (「幕間：レム」)
            code = re.search(r'(?<![\d-])(\d+-\d+)(?![\d-])', title) if chapter == 912 else None
            if best is None and (code or (ep or '').startswith('幕間')):
                pat = re.compile(rf'(?<![\d-]){re.escape(code.group(1))}(?![\d-])') if code else None
                hits = [s for s in cands if (pat.search(norm(s['name'])) if pat else ep in norm(s['name']))]
                if len(hits) == 1:
                    best, how = hits[0], 'quest code' if code else 'interlude'
            # 2. episode + route; the episode's own title (desc, scene names) breaks ties
            if best is None and ep:
                hits = [s for s in cands if norm(s['name']) == norm(ep)]
                if not hits:            # event variants: 第15話A / 第26話-1 are sections named 第15話 / 第26話
                    hits = [s for s in cands if norm(s['name']) == re.sub(r'話[A-Z]?(-\d)?$', '話', norm(ep))]
                if rt and len(hits) > 1:
                    # last, a route's opening inside a shared section: 5011 (本編) holds the IFルート：プリシラ scene its 第1話
                    # videos play, while the master data names 5312 「IFルート：パーティ プリシラver.」 (2026-12-01)
                    narrowed = [s for s in hits if norm(s['route_name']) == rt] or \
                               [s for s in hits if rt and (rt in norm(s['route_name']) or norm(s['route_name']) in rt)] or \
                               [s for s in hits if rt in scene_routes.get(s['id'], ())]
                    hits = narrowed or hits
                if len(hits) > 1:
                    t = norm(title)
                    score = lambda s: max([fuzz.partial_ratio(norm(s.get('desc')), t) if s.get('desc') else 0] +
                                          [fuzz.partial_ratio(n, t) for n in scene_names.get(s['id'], []) if n])
                    hits = sorted(hits, key=score, reverse=True)
                    if score(hits[0]) > score(hits[1]):
                        hits = hits[:1]
                if len(hits) == 1:
                    best, how = hits[0], 'episode'
                elif hits and all(s['chapter'] >= 910 for s in hits):
                    # event episodes come as unlabelled variant sections (第15話 ×3 for 15A-C), with no scene names in
                    # the master data: every candidate gets the video, to be settled by the video's text
                    for s in hits:
                        out[s['id']]['sources'].append({'channel': ch_name, 'id': vid, 'title': title, 'duration': dur,
                                                        'match': f'one of {[x["id"] for x in hits]}'})
                    continue
                elif hits:
                    unplaced[ch_name].append(f'ambiguous {[s["id"] for s in hits]}: {title}')
                    continue
            if best is None:
                unplaced[ch_name].append(f'no section (ch {chapter}, {ep}, {rt}): {title}')
                continue
            out[best['id']]['sources'].append({'channel': ch_name, 'id': vid, 'title': title, 'duration': dur, 'match': how})
    # chapter 1's own straightbet map and the original recordings, as the pipeline used them
    sbs = json.load(open(os.path.join(ROOT, 'sb_sections.json'), encoding='utf-8'))
    for vid, v in sbs.items():
        for sid in v['sections']:
            if sid in out and not any(x['id'] == vid for x in out[sid]['sources']):
                out[sid]['sources'].append({'channel': 'straightbet8095', 'id': vid, 'title': v['title'],
                                            'duration': v['duration'], 'match': 'sb_sections.json'})
    json.dump({'_doc': __doc__.split('\n\n')[0], 'sections': out}, open(os.path.join(ROOT, 'sources.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    # report
    ch_names = {c['id']: c['name'] for c in base['AdventureChapter']}
    print(f"{'chapter':34s} secs  sb  st  none")
    for ch in sorted(by_ch):
        ss = [out[s['id']] for s in by_ch[ch]]
        n_sb = sum(1 for x in ss if any(y['channel'] == 'straightbet8095' for y in x['sources']))
        n_st = sum(1 for x in ss if any(y['channel'] == 'rezeros_story' for y in x['sources']))
        none = [s['id'] for s, x in zip(by_ch[ch], ss) if not x['sources']]
        print(f'{ch:4d} {ch_names.get(ch, "")[:28]:28s} {len(ss):5d} {n_sb:3d} {n_st:3d} {len(none):5d}  {none[:8]}')
    hist = collections.Counter(min(len(x['sources']), 5) for x in out.values())
    print('sections by number of sources (5 = 5+):', dict(sorted(hist.items())))
    with open(os.path.join(ROOT, 'detect', 'sources_unplaced.txt'), 'w', encoding='utf-8') as fh:
        for ch_name, u in unplaced.items():
            print(f'unplaced {ch_name}: {len(u)} (archive/detect/sources_unplaced.txt)')
            fh.write(''.join(f'{ch_name}\t{x}\n' for x in u))
    if '--write-playlists' in sys.argv:
        for ch in sorted(by_ch):
            for chan, pre in (('straightbet8095', 'sb'), ('rezeros_story', 'st')):
                if ch <= 1 and pre == 'sb':
                    continue                               # chapter 0-1: archive/playlist_sb.txt, by hand
                vids = {}
                for s in sorted(by_ch[ch], key=lambda s: s['id']):
                    for x in out[s['id']]['sources']:
                        if x['channel'] == chan:
                            vids.setdefault(x['id'], f"{x['id']}|{x['duration']}|{x['title']}")
                if vids:
                    p = os.path.join(ROOT, f'playlist_{pre}_ch{ch}.txt')
                    if pre == 'sb' and ch == 2 and os.path.exists(p):
                        continue                           # chapter 2's is being fetched; keep its order
                    open(p, 'w', encoding='utf-8').write('\n'.join(vids.values()) + '\n')


if __name__ == '__main__':
    main()
