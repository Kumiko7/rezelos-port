"""The card and state matchers on the lines read_hidden_lines.py added, and on nothing else (2026-11-29).

A finished chapter's matcher results stay as they are: the tagger decides outfit ties per scene, so a run over a whole
section can move a card on a line nobody touched. Here both matchers get `--keys` (matcher_lib.only_keys): they score
the new lines only (the tagger's decision still reads the section's saved scores, so a scene's ties have their context)
and write only those lines' entries; every other entry of card_tags.json and states.json is checked to be the one
before.

New lines: inserted lines (_src.override.inserted) the tagger has no entry for yet. Needs their frames:
build_data.py (puts them in the reference timelines) and frame_store.py build <their recordings> --add first.

  1 tags     detect_tags.py <sections> --keys <keys.json>   (venv python)
  2 states   detect_states.py <sections> --keys <keys.json>   (system python, torch)
  then apply_detections.py (--relock for a locked chapter) and diff_fields.py: only the new lines may move.

usage: match_new_lines.py [--chapters 1,2,3,4] [--dry]
"""
import glob, json, os, re, shutil, subprocess, sys, time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DETECT = os.path.join(ROOT, 'archive', 'detect')
VENV = os.path.join(ROOT, '.venv', 'Scripts', 'python.exe')
SYS_PY = 'python'


def new_lines(chapters):
    """{section file: [line key]} of the inserted lines (read_hidden_lines.py's and the hand inserts) the tagger has
    no entry for yet: matched lines are left alone, so a second run takes only what was added since."""
    p = os.path.join(DETECT, 'card_tags.json')
    have = set(json.load(open(p, encoding='utf-8'))['lines']) if os.path.exists(p) else set()
    out = {}
    for c in chapters:
        for p in sorted(glob.glob(os.path.join(ANN, f'ch{c:03d}_s*[0-9].json'))):
            keys = []
            for x in json.load(open(p, encoding='utf-8')):
                s = x.get('_src') or {}
                k = f"{s.get('video')}|{s.get('t')}"
                if (s.get('override') or {}).get('inserted') and k not in have:
                    keys.append(k)
            if keys:
                out[os.path.basename(p)] = keys
    return out


def unchanged(name, before, keys):
    """Every entry of name that is not a new line's is the one before; returns how many new lines have one."""
    now = json.load(open(os.path.join(DETECT, name), encoding='utf-8'))['lines']
    old = json.load(open(before, encoding='utf-8'))['lines']
    moved = [k for k in set(old) | set(now) if k not in keys and old.get(k) != now.get(k)]
    if moved:
        sys.exit(f'{name}: {len(moved)} entries of other lines changed (e.g. {moved[:3]}); the backup is {before}')
    return sum(k in now for k in keys)


def main():
    a = sys.argv[1:]
    chapters = [int(c) for c in a[a.index('--chapters') + 1].split(',')] if '--chapters' in a else [1, 2, 3, 4]
    by = new_lines(chapters)
    keys = {k for ks in by.values() for k in ks}
    print(f'{len(keys)} new lines in {len(by)} sections', flush=True)
    if '--dry' in a or not keys:
        return
    bk = os.path.join(ROOT, 'archive', 'backup', f'match_new_{time.strftime("%Y%m%d_%H%M")}')
    os.makedirs(bk, exist_ok=True)
    for name in ('card_tags.json', 'states.json'):
        shutil.copy2(os.path.join(DETECT, name), bk)
    files = sorted(by)
    kp = os.path.join(bk, 'keys.json')
    json.dump(sorted(keys), open(kp, 'w', encoding='utf-8'), ensure_ascii=False)
    t = time.time()
    subprocess.run([VENV, '-I', '-X', 'utf8', os.path.join(ROOT, 'analysis', 'scripts', 'detect_tags.py'), *files, '--keys', kp],
                   check=True, cwd=ROOT)
    print(f'tags: {unchanged("card_tags.json", os.path.join(bk, "card_tags.json"), keys)} new lines ({time.time() - t:.0f} s)', flush=True)
    t = time.time()
    subprocess.run([SYS_PY, '-I', '-X', 'utf8', os.path.join(ROOT, 'analysis', 'scripts', 'detect_states.py'), *files, '--keys', kp],
                   check=True, cwd=ROOT)
    print(f'states: {unchanged("states.json", os.path.join(bk, "states.json"), keys)} new lines ({time.time() - t:.0f} s)', flush=True)
    print('backup', os.path.relpath(bk, ROOT))


if __name__ == '__main__':
    main()
