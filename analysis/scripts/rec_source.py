"""Which recordings a chapter is built from (2026-11-24).

  sb   straightbet8095 (archive/playlist_sb_ch<N>.txt): every choice in one video, tapped through
  st   the story channel (archive/playlist_st_ch<N>.txt): one video per choice path, phone captures on AUTO at x1

A chapter with a straightbet playlist is built from it, the others (5-8) from the story channel. An event chapter
(910-920) is built from the story channel whenever it has a playlist there (2026-11-29): one video per section, every
section, where straightbet has part of them (912: 22 recordings for 47 sections). Both show the newer
client with voices on; they differ in how lines advance (straightbet's by hand) and in geometry (normalize_recording.py).

usage: rec_source.py <N>     prints sb or st
"""
import os, sys

A = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')


def chapter_source(n):
    if n >= 900 and os.path.exists(os.path.join(A, f'playlist_st_ch{n}.txt')):
        return 'st'
    return 'sb' if n <= 1 or os.path.exists(os.path.join(A, f'playlist_sb_ch{n}.txt')) else 'st'


def playlist(n, src=None):
    return os.path.join(A, 'playlist_sb.txt' if n <= 1 else f'playlist_{src or chapter_source(n)}_ch{n}.txt')


if __name__ == '__main__':
    print(chapter_source(int(sys.argv[1])))
