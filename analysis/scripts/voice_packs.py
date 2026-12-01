"""Which story voice packs hold each clip (2026-12-01).

Some clips are in several sections' packs (the same name, the same audio): 5311 and 5312 share 123, 062 / 162 / 262's
neighbours 70, 2052 / 2515 34. The speech reading (asr_chNN.json) keeps one `pack` per clip, so a script that asks it
which section a clip belongs to loses the clip in every other one: 5311 placed 94 of 222 lines' voices. The decoded
folders are the record: archive/voice/wav/<pack>/<clip>.wav.
"""
import collections, glob, os

WAV = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'voice', 'wav')


def by_pack(asr):
    """{pack: [clips]} for the clips of an asr table: every pack folder that holds the clip, else the table's `pack`."""
    held = collections.defaultdict(set)
    for p in glob.glob(os.path.join(WAV, 'advs_chapter*_section*', '*.wav')):
        held[os.path.basename(p)[:-4]].add(os.path.basename(os.path.dirname(p)))
    out = collections.defaultdict(list)
    for clip, v in asr.items():
        for pack in sorted(held.get(clip) or {v['pack']}):
            out[pack].append(clip)
    return out
