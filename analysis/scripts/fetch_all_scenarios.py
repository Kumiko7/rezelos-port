"""Download every chapter's scenarios, the way the game finds them.

AdventureChapterListView.do         -> all chapters
AdventureSectionListView.do (ch)    -> that chapter's global section ids
AdventureSceneProgress.do (section) -> the section's full scenario_list
                                       (all branch routes are in one response)

Every raw response is cached under archive/server/ by rzclient, so re-running
only asks the server for what is missing. scenario_list copies are written to
<out_dir>/ch<chapter>_s<section>.json.

usage: fetch_all_scenarios.py <out_dir>
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rzclient


def main():
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    rzclient.call('common/GetUrl.do', [('check_code', 'BpRXQQDV'), ('platform', 2)])
    chapters = rzclient.call('AdventureChapterListView.do')['chapter_list']
    total = 0
    for ch in chapters:
        cid = ch['id']
        sections = rzclient.call('AdventureSectionListView.do', [('chapter_id', cid)])['section_list']
        print(f'chapter {cid} {ch["name"]}: {len(sections)} sections', flush=True)
        for sec in sections:
            sid = sec['section_id']
            res = rzclient.call('AdventureSceneProgress.do', [('chapter_id', cid), ('section_id', sid),
                                                              ('is_section_start', 1), ('deck_idx', 0)])
            scen = res.get('scenario_list') or []
            total += len(scen)
            with open(os.path.join(out_dir, f'ch{cid:03d}_s{sid}.json'), 'w', encoding='utf-8') as f:
                json.dump(scen, f, ensure_ascii=False, indent=2)
            if not scen:
                print(f'  section {sid}: EMPTY', flush=True)
    print(f'done: {len(chapters)} chapters, {total} scenario entries')


if __name__ == '__main__':
    main()
