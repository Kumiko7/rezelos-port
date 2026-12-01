"""Find where each story voice clip plays in the recordings (audio fingerprints).

The original recordings were made with voices off; the straightbet8095 ones
(sb_*) have them on. Each section's voice pack is fingerprinted (audio_fp.py:
landmark peak pairs) and every recording showing the section is searched once:
votes are counted per (clip, start frame) over the whole recording, so a clip
heard twice (全選択肢 replays) gives two peaks.

Output: archive/detect/voice_hits.json
  {clip: [{"video", "t" (s, clip start in the recording), "votes"}...]}   best first

usage: locate_voices.py [section...]     (no sections: chapters 0-1; existing hits of other clips are kept)
"""
import collections, glob, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_fp import load, peaks, pairs, SR, HOP   # noqa: E402

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
MIN_VOTES = 6           # kept: 12+ places a clip alone, 6-11 only next to its neighbours (apply_voices)
SEP = 1.0               # s: peaks of one clip closer than this are one hearing
FPS = SR / HOP


def recordings_of(sec):
    """sb recordings whose scene cards show the section."""
    cards = {}
    for f in glob.glob(os.path.join(ARCHIVE, 'scene_cards_s[bt]*.json')):     # chapters 0-1, and scene_cards_sb_chN.json
        cards.update(json.load(open(f, encoding='utf-8')))
    return sorted(v for v, ev in cards.items() if any(e.get('sec') == sec for e in ev))


def main():
    out_path = os.path.join(ARCHIVE, 'detect', 'voice_hits.json')
    if '--out' in sys.argv:                # a test: its own file
        i = sys.argv.index('--out')
        out_path = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    hits = json.load(open(out_path, encoding='utf-8')) if os.path.exists(out_path) else {}
    want = {int(s) for s in sys.argv[1:]}
    # chapters 0-1 by default; named sections from any chapter (2026-11-19: 2011 ...)
    packs = sorted(glob.glob(os.path.join(ARCHIVE, 'voice', 'wav', 'advs_chapter*_section*' if want else 'advs_chapter0[01]_section*')))
    for pack in packs:
        name = os.path.basename(pack)
        sec = int(name[12:14]) * 1000 + int(name[-3:])
        if want and sec not in want:
            continue
        clips = sorted(glob.glob(os.path.join(pack, '*.wav')))
        table = collections.defaultdict(list)
        names = [os.path.basename(c)[:-4] for c in clips]
        for k, c in enumerate(clips):
            for h, t in pairs(peaks(load(c))):
                table[h].append((k, t))
        found = collections.defaultdict(list)
        searched = recordings_of(sec)
        for video in searched:
            votes = collections.Counter()
            for h, tq in pairs(peaks(load(os.path.join(ARCHIVE, 'recordings', video + '.mp4')))):
                for k, tr in table.get(h, ()):
                    votes[(k, int(tq - tr))] += 1
            # per clip: peaks over start frames, merging neighbours within SEP
            per = collections.defaultdict(list)
            for (k, start), n in votes.items():
                if n >= MIN_VOTES // 2:
                    per[k].append((start, n))
            for k, cand in per.items():
                cand.sort()
                merged = []
                for start, n in cand:
                    if merged and start - merged[-1][0] <= SEP * FPS:
                        if n > merged[-1][1]:
                            merged[-1] = [start, n + merged[-1][1] // 2]
                        else:
                            merged[-1][1] += n // 2
                    else:
                        merged.append([start, n])
                for start, n in merged:
                    if n >= MIN_VOTES:
                        found[names[k]].append({'video': video, 't': round(start / FPS, 2), 'votes': int(n)})
        for c in names:
            # a clip can be in several sections' packs (voice_packs.py): the hearings in other sections' recordings
            # stay (2026-12-01: 5312's search replaced 5311's of their 123 shared clips)
            other = [h for h in hits.get(c, []) if h['video'] not in searched]
            hits[c] = sorted(other + found.get(c, []), key=lambda h: -h['votes'])
        n_found = sum(1 for c in names if hits[c])
        print(f"{sec} {len(names)} clips, {n_found} heard in {len(recordings_of(sec))} recordings", flush=True)
    json.dump(hits, open(out_path, 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
