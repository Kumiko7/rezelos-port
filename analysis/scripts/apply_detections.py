"""Apply what was detected from the recordings to the rebuilt sections.

  archive/detect/bg.json         (detect_bg.py)    -> bg_picture, _src.effect (black fog)
  archive/detect/fog.json        (fog_episodes.py) -> reviewed fog episodes: _src.effect and the scene's bg_picture on
                                                      their lines, no fog where the label was wrong (after bg.json)
  archive/detect/cards.json      (viewer ?detect)  -> who is on screen, outfit, act motion
  archive/detect/motions_d6.json (viewer ?detect&motions=traj, D6) -> the act motion as a trajectory, speed mode
                                     handled: where it leads by D6_LEAD it replaces the card step's motion decision
                                     (an act into the card's motion slot; no new act empties the slot, so the previous
                                     motion carries on); _src.motion_d6 = [decision, how, sightings]
  archive/detect/placement.json  (viewer ?detect)  -> viewer/public/live2d/placement.json
  archive/detect/points.json     (detect_points.py) -> _src.points, the bar's values per line
  archive/detect/bgm_music.json  (detect_bgm.py)    -> bg_music where a track starts, stopbgm where it stops
  archive/detect/choices_wiki.json (reconcile_choices.py) -> branch gain_points / labels of the options whose wiki value
                                     the recordings confirm (apply / apply_label), with provenance in _src.wiki_choice
  (faces.json, detect_faces.py: no longer read. Its readings agree with the wiki's points no better than chance;
   _src.choice.faces now follows the client's rule from gain_points, see face_from_gain)
  archive/detect/sfx_hits.json   (detect_sfx.py)    -> se where an effect plays, stopse where a loop ends
  archive/detect/text_fix.json   (verify_text.py + text_fix.py) -> msg_text where the rendered-text check corrected it and
                                     every edit class has a measured precision of 95% or more (apply: true); the old text,
                                     the edit classes and the evidence level go to _src.text_fix. Lines whose text is not the
                                     one the overlay was made against are left alone (stale)
  archive/detect/thought_brackets.json (thought_brackets.py) -> msg_text of inner thoughts: full-width （）, a lost （
                                     restored and the 　 that starts later rows, as the frame shows; written last
  archive/detect/slot2_waits.json (slot2_waits.py) -> wait,<before> / wait,<after> around command[2] (after commands.json)
  archive/detect/commands.json   (detect_commands.py) -> command[slot] of the line (setjunction, wipeout, wipein) where the
                                     overlay says apply: true. Joined with <br> after what the slot already holds (stopbgm,
                                     stopse stay); each applied command goes to _src.commands (slot, command, class,
                                     confidence, the overlay's evidence) so a re-run first takes exactly those out again
                                     and transplant_metadata.py can put them back
  NAME_FIXES                                       -> speaker labels the OCR misread

Cards: _src.card is the model on screen (null = nobody) and _src.card_motion the
act motion started on that line, or _src.card_idle when it shows the idle loop;
the viewer follows these. In the game data an
outfit variant replaces its family's id in the cast (emilia01 -> emilia_hood01)
and a newly started motion goes into that character's motion slot. Only
confident results are applied (CARD_MARGIN / MOTION_MARGIN over the runner-up /
the data's own motion; a near-certain empty screen needs no margin).

Edits archive/rebuild/annotated in place (old values kept in _src.data_*), then
rewrites the clean copies in archive/scenario.
Every run starts from the build (archive/scenario_build, or --from <dir>) and writes the annotated and clean copies,
so the published data is a function of the build and the overlays (F2, 2026-11-17).
usage: apply_detections.py [--ann <annotated dir>] [--scenario <output dir>] [--detect <overlay dir>] [--from <build dir>]

With --ann and --scenario the annotated copies are read from and updated in <annotated dir> and the clean
copies go to <output dir>; the viewer's placement.json is left alone (a scratch run). --detect reads the
overlays (bg.json, cards.json, ...) from another directory than archive/detect.
"""
import fnmatch, collections, glob, hashlib, json, os, re, shutil, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
from thought_text import is_thought, thought_style

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
ANN = os.path.join(ARCHIVE, 'rebuild', 'annotated')
LIVE2D = os.path.join(ARCHIVE, '..', 'viewer', 'public', 'live2d')
OVERRIDES = os.path.join(ARCHIVE, '..', 'analysis', 'overrides', 'lines.json')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from matcher_rules import apply_matchers

# Chapter 1 is locked (2026-11-18, docs/notes/ch1-lock.md): its detections are final and corrections go in by hand
# (OVERRIDES). LOCK holds a hash of each locked section's published file; an apply that would change one stops before
# writing anything, unless run with --relock (after an intended change: new overrides, a rule meant for every chapter).
# --open-motions (2026-11-20) opens the lock for the motion field only: it records each locked file's hash with every
# line's motion blanked, and while open an apply may change motions there but stops on any other change. --relock
# closes it (docs/notes/ch1-lock.md, "Motions only").
LOCK = os.path.join(ARCHIVE, '..', 'analysis', 'overrides', 'ch1_lock.json')
LOCKED = re.compile(r'ch(00[0-8]|91[0-9]|920)_s\d+\.json$')        # event chapters 910-920 (2026-12-04: docs/notes/x6-event-manual.md); chapters 0-1 (2026-11-18), chapter 2 (2026-11-22), chapter 3 (2026-11-23), chapter 4 (2026-11-29), chapter 5 (2026-12-01), chapter 6 (2026-12-02), chapter 7 (2026-12-02), chapter 8 (2026-12-02)
GROUPS_LOCKED = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'overrides', 'outfit_groups_locked.json')
CARD_MIN, CARD_MARGIN = 0.6, 0.03
OPEN_SET_MIN = 0.8                      # a pick from outside the line's cast families needs more. 0.65 when the open set
                                        # was tried only on weak lines (of 10 confident ones, the 2 wrong scored 0.61 and
                                        # 0.63). Every model scored on every line (2026-11-18, cards-all-models.md) wins
                                        # more such lines; on 20 checked by eye the wrong ones scored 0.68-0.79 (typhon01
                                        # 0.794 on a narration screen), the right ones 0.86-0.97. A judgement on few lines
                                        # (a right subaru01 at 0.774 on a cast that omits him is lost)
EMPTY_MIN = 0.9
EMPTY_LEAD = 0.15                       # ... or an empty screen this far ahead of every character, however
                                        # low (dark scenes, the bubble and the next-line sparkle pull it down:
                                        # 8 of 8 sampled at 0.157-0.277 ahead were empty, 196 lines in all)
OUTFIT_TIE = 0.035                      # an outfit must beat its family's runner-up by this: distinct
                                        # outfits win by >= 0.039 (ferris_dress01 0.040, felt 0.039), look-alikes
                                        # sharing head and hair stay <= 0.033 (emilia_nemaki03 vs emilia01)
MOTION_MARGIN = 0.02
D6_VARIANT = 'v0'                       # motions_d6.json (D6, 2026-11-17): the scoring variant applied (face + card
                                        # correlation; the pixel-weighted and deviation variants gave no more coverage
                                        # at the same cross-source agreement, docs/notes/d6-motions.md)
D6_LEAD = {1: 0.006, 5: 0.006}          # a sighting's decision counts when it leads every hypothesis of another class by
                                        # this, per speed. Set 2026-11-18 on real-client truth with the renderer-fidelity
                                        # settings and the variant groups: x1 82/83, x5 32/32 at 0.006 (at the earlier
                                        # 0.015 / 0.01: 63/64, 28/28 of far fewer lines; docs/notes/d6-motions.md)
D6_GROUPS = {}                          # motion_groups.json (motion_variants.py groups): per card, acts whose renders differ
                                        # by at most 0.01 at the production moments. A group is one class: the lead is
                                        # taken against the best hypothesis outside it, and the line gets the group's act
                                        # scoring best over its confident sightings (the replay looks the same either way)
# Outfits are decided per scene, not per line (2026-11-15). A character keeps one outfit through a scene, and the
# detector separates some families' outfits cleanly (Subaru: butler scenes vote butler on nearly every line) but not
# others (Emilia: emilia01 / 02 / nemaki03 votes scatter within one scene, and frames showed emilia01 where nemaki03
# or pink01 won). So a scene's outfit for a family is the vote of its confident lines, applied only when one outfit
# group holds OUTFIT_SHARE of at least OUTFIT_VOTES votes; otherwise the data's outfit stays.
# Outfits that tie (within OUTFIT_TIE) on TIE_GROUP of the lines where either wins are one group, transitively: the
# detector cannot tell them apart (Emilia: 01-02 0.81, 01-nemaki03 0.18, nemaki01-pink01 0.49; Subaru butler01-02 0.89),
# while separable outfits tie rarely (subaru01-tshirt01 0.08). Frames: emilia01 shown on all 8 sampled nemaki03/pink01/02 picks.
OUTFIT_SHARE, OUTFIT_VOTES, TIE_GROUP = 0.75, 4, 0.15
# 2026-11-18: the scene's outfit is a path over its lines, not one vote. The vote left a scene undecided below
# OUTFIT_SHARE, and then each line kept its own pick, so Emilia flipped between pink01 / nemaki01 / 02 line by line (139
# changes in 30 scenes; subaru01 <-> subaru_petelgeuse01, a near-twin, 106). cards.json now keeps every outfit's score of
# the winner's family ('outfits'), and the groups are measured on them: on the lines the frames showed (white Emilia),
# emilia01 trailed the pink01 / nemaki01 pick by 0.01-0.03 (docs/notes/ch1-lock.md). Along a scene's lines a family is
# in one outfit group at a time; a line costs a group how far its best member trails the line's best outfit, a group
# without the base model (<family>01) costs OUTFIT_BIAS more, and changing group costs OUTFIT_SWITCH. Each run of lines
# in one group takes one outfit: the base if the group has it, else the member scoring best over the run. Groups are
# complete-linkage (every pair ties on TIE_GROUP of their lines). Posed readings give no outfit evidence, and a run
# away from the base needs OUTFIT_RUN_MIN readings leading the base by OUTFIT_TIE on average and on 75% of them.
OUTFIT_SWITCH, OUTFIT_BIAS, OUTFIT_RUN_MIN = 0.1, 0.005, 2
OUTFIT_RUNS = []                        # every non-base run outfit_path picked (for the report and tuning)
SPEAKER_TIE = 0.05                      # a runner-up this close that is the speaker wins
SPEAKER_MIN = 3                         # clear-cut readings a speaker label needs before it maps to a family
# labels that stand for whoever is not named yet: they map to no family. 2026-11-27: ??? had mapped to Subaru, then
# chapters 5-6's readings made it citizen_hood, which moved two locked lines (a light orb, Elsa's silhouette)
UNNAMED = re.compile(r'^[?？]+$')
BLACK, FOG, FOG_MIN = 'adv_bg001_black', 'adv_ef_black_fog:a', 0.005
# speaker labels OCR misread (each next to the correct label, which is far more frequent)
NAME_FIXES = {'コリウス': 'ユリウス', '巨大な体躯の老': '巨大な体躯の老人', '巨大な体躯の老ノ': '巨大な体躯の老人',
              '巨大な体躯の老〉': '巨大な体躯の老人'}
# 2026-12-01: names misread from chapter 6 on (the earlier chapters are locked as published)
NAME_FIXES_FROM6 = {'エルサ': 'エルザ', 'エルウ': 'エルザ', 'スパル': 'スバル', 'スハル': 'スバル', 'ペアトリス': 'ベアトリス', '三ミ': 'ミミ',
                    'ペテルギルス': 'ペテルギウス', 'パトラッシコ': 'パトラッシュ'}
NL = '\n'
# outfits share a family (emilia_hood01 -> emilia); generic NPCs are their own (citizen_girl01 -> citizen_girl)
family = lambda cid: re.sub(r'\d+$', '', cid) if re.match(r'(citizen|villager|yubisaki)_', cid) else re.match(r'[a-z]+', cid).group()


DETECT = os.path.join(ARCHIVE, 'detect')
BUILD = os.path.join(ARCHIVE, 'scenario_build')     # build_sections.py output, which finalize_rebuild.py publishes


def write_json(path, obj):
    """Write only when the content changes: a file's time then says when it last changed (pipeline.py status)."""
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if os.path.exists(path) and open(path, encoding='utf-8').read() == text:
        return
    open(path, 'w', encoding='utf-8').write(text)


def load(name):
    p = os.path.join(DETECT, name)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def line_outfits(r):
    """A card reading's outfit scores: every outfit of the winner's family when cards.json has them, else the top two."""
    o = {k: v for k, v in (r.get('outfits') or {}).items() if family(k) == family(r['card'])}
    o[r['card']] = max(o.get(r['card'], -1), r['card_score'])     # (the speaker rule may have swapped in the runner-up)
    ru = r.get('runner_up') or [None, -1]
    if ru[0] and family(ru[0]) == family(r['card']):
        o[ru[0]] = ru[1]
    return o


def outfit_groups(cards):
    """Outfits of one family that the detector cannot separate: a pair within OUTFIT_TIE of each other on at least
    TIE_GROUP of the confident lines where either is best. Returns id -> frozenset (only grouped ids)."""
    best, tie = collections.Counter(), collections.Counter()
    for rs in cards.values():
        for r in rs:
            if r.get('skipped') or not r.get('card') or (r.get('card_score') or 0) < CARD_MIN:
                continue
            best[r['card']] += 1
            for o, sc in line_outfits(r).items():
                if o != r['card'] and r['card_score'] - sc < OUTFIT_TIE:
                    tie[tuple(sorted((r['card'], o)))] += 1
    parent = {}

    def root(a):
        while parent.get(a, a) != a:
            a = parent[a]
        return a
    # complete linkage: two groups join only when every pair across them ties that often. Single linkage chained
    # separable outfits through rarely-best ones (anastasia_private01, the knit hat, into anastasia01 through dress01)
    alike = lambda a, b: tie[tuple(sorted((a, b)))] >= TIE_GROUP * (best[a] + best[b]) and tie[tuple(sorted((a, b)))] > 0
    members = sorted({o for k in tie for o in k})
    groups = {o: frozenset([o]) for o in members}
    for (a, b), n in sorted(tie.items(), key=lambda kv: (-kv[1], kv[0])):
        ga, gb = groups[a], groups[b]
        if ga is not gb and family(a) == family(b) and all(alike(x, y) for x in ga for y in gb):
            g = ga | gb
            for o in g:
                groups[o] = g
    return {a: g for a, g in groups.items() if len(g) > 1}


def motion_for(model, motion):
    """The same act motion on another outfit's model (AC_<old>_act_x -> AC_<new>_act_x), or '' if it has none."""
    m = re.match(r'(?i)AC_.+?_((?:act|face)_.*)$', motion.strip())
    if not m:
        return motion
    name = f'AC_{model}_{m.group(1)}'
    return name if os.path.exists(os.path.join(LIVE2D, model, 'motions', name + '.motion3.json')) else ''


def outfit_path(fam, seq, groups, forced=None, key=None):
    """seq: the family's readings in one scene, in line order, each an outfit -> score dict. Returns one outfit per
    reading (OUTFIT_SWITCH, OUTFIT_BIAS above). forced: an outfit for the whole scene (analysis/overrides/lines.json)."""
    if forced:
        return [forced] * len(seq)
    base = fam + '01'
    states = sorted({groups.get(o, frozenset([o])) for sc in seq for o in sc} | {groups.get(base, frozenset([base]))},
                    key=lambda g: (base not in g, sorted(g)))
    def cost(g, sc):
        top = max(sc.values())
        have = [sc[o] for o in g if o in sc]
        return (top - max(have) if have else OUTFIT_TIE) + (0 if base in g else OUTFIT_BIAS)
    # Viterbi; ties go to the earlier state (the base group first, then by name)
    acc = [cost(g, seq[0]) for g in states]
    back = []
    for sc in seq[1:]:
        prev = acc
        k_best = min(range(len(states)), key=lambda k: (prev[k], k))
        row, acc = [], []
        for j, g in enumerate(states):
            stay, move = prev[j], prev[k_best] + OUTFIT_SWITCH
            k = j if stay <= move else k_best
            row.append(k)
            acc.append(min(stay, move) + cost(g, sc))
        back.append(row)
    j = min(range(len(states)), key=lambda k: (acc[k], k))
    path = [j]
    for row in reversed(back):
        j = row[j]
        path.append(j)
    path.reverse()
    # one outfit per run of the same group
    out, i = [], 0
    while i < len(path):
        k = i
        while k < len(path) and path[k] == path[i]:
            k += 1
        g = states[path[i]]
        if base in g:
            pick = base
        else:
            tot = collections.Counter()
            for sc in seq[i:k]:
                for o in g:
                    tot[o] += sc.get(o, -1)
            pick = max(sorted(g), key=lambda o: tot[o])
        if pick != base:
            # a run away from the base outfit must earn it on its own lines (OUTFIT_RUN_MIN): one-line runs and runs
            # carried through lines the base wins were wrong in the frames (subaru_tshirt01 at a mean lead of -0.005)
            run = [sc for sc in seq[i:k] if base in sc and pick in sc]
            lead = sum(sc[pick] - sc[base] for sc in run) / len(run) if run else None
            beats = sum(sc[pick] > sc[base] for sc in run)
            kept = not any(base in sc for sc in seq) or (len(run) >= OUTFIT_RUN_MIN and lead >= OUTFIT_TIE and beats >= 0.75 * len(run))
            OUTFIT_RUNS.append({'family': fam, 'pick': pick, 'lines': k - i, 'key': key, 'lead': lead, 'beats': beats,
                                'of': len(run), 'kept': kept})
            if not kept:
                pick = base
        out += [pick] * (k - i)
        i = k
    return out


def apply_scene_outfits(lines, readings, groups, stats, forced=None, name=None):
    """Set each family's outfit along each scene from its confident lines' outfit scores (outfit_path). Lines without a
    reading of the family take the outfit of the nearest reading before them in the scene (after, at its start)."""
    forced = forced or {}
    at = {}             # id(line) -> family -> outfit
    span = {}
    for (scene, fam), seq in readings.items():
        outs = outfit_path(fam, [sc for _, sc in seq], groups, forced.get((scene, fam)), (name, scene))
        for (x, _), o in zip(seq, outs):
            at.setdefault(id(x), {})[fam] = o
        span[(scene, fam)] = (seq, outs)
    cur = {}            # (scene, family) -> outfit of the latest reading so far
    for x in lines:
        if not x.get('character'):
            continue
        src = x.setdefault('_src', {})
        scene = src.get('scene')
        for fam, o in at.get(id(x), {}).items():
            cur[(scene, fam)] = o
        cast = x['character'].split(NL)
        motions = (x['motion'].split(NL) if x.get('motion') else []) + [''] * len(cast)
        motions = motions[:len(cast)]
        changed = False
        for i, c in enumerate(cast):
            c = c.strip()
            key = (scene, family(c)) if c else None
            new = cur.get(key) or (span[key][1][0] if key in span else None)
            if not new:
                if c and motions[i].strip() and not motions[i].strip().lower().startswith(f'ac_{c.lower()}_'):
                    motions[i], changed = motion_for(c, motions[i]), True
                continue
            src.setdefault('outfit_vote', {})[family(c)] = {'outfit': new, 'forced': True} if key in forced else {'outfit': new}
            if new != c:
                src.setdefault('data_character', x['character'])
                cast[i], changed = new, True
                stats[f'{c}->{new}'] += 1
            if motions[i].strip() and not motions[i].strip().lower().startswith(f'ac_{new.lower()}_'):
                src.setdefault('data_motion', x.get('motion', ''))
                motions[i], changed = motion_for(new, motions[i]), True
        if changed:
            x['character'] = NL.join(cast)
            if any(m.strip() for m in motions):
                x['motion'] = NL.join(motions)


def apply_outfit_swaps(lines, entries, stats):
    """'outfit_swaps' overrides (2026-11-22): {"sections": "<glob of section files>", "from": model, "to": model,
    "reason"}. Every cast entry `from` becomes `to`, its act carried over (motion_for), after the scene outfit votes.
    For a look-alike the cards confuse all through a part of the story, checked on a frame of every scene it is in
    (chapter 3: subaru_gown01, a grey robe, on 1,261 lines that show the prison stripes). Single lines that really
    wear `from` take a 'lines' override, which applies after this. Optional "speaker" (2026-11-23): only the lines that
    name speaker (msg_character), for a speaker whose card the detector reads as another (chapter 3: 痩せた囚人, prisoner02,
    read as subaru_prison01). Entries apply in order."""
    for e in entries:
        for x in lines:
            if e.get('speaker') and x.get('msg_character') != e['speaker']:
                continue
            cast = x['character'].split(NL) if x.get('character') else []
            if e['from'] not in [c.strip() for c in cast]:
                continue
            motions = (x['motion'].split(NL) if x.get('motion') else []) + [''] * len(cast)
            motions = motions[:len(cast)]
            src = x.setdefault('_src', {})
            src.setdefault('data_character', x['character'])
            for i, c in enumerate(cast):
                if c.strip() == e['from']:
                    cast[i] = e['to']
                    if motions[i].strip():
                        src.setdefault('data_motion', x.get('motion', ''))
                        # an "act,face" pair maps part by part (motion_for takes one name)
                        parts = [motion_for(e['to'], m) for m in motions[i].split(',')]
                        motions[i] = ','.join(m for m in parts if m)
            x['character'] = NL.join(cast)
            # (2026-11-23) also when no part survives: the old model's act would stay on the new model
            x['motion'] = NL.join(motions) if any(m.strip() for m in motions) else ''
            src.setdefault('override', {}).setdefault('outfit_swap', e['reason'])
            stats[f"outfit swap {e['from']} -> {e['to']}"] += 1


def match_motions(lines, stats):
    """Last step (2026-11-23): every motion part names the model it plays on. An outfit chosen after the motion stage
    (the scene votes, a swap, an override) left acts of the old outfit (AC_otto01_act_nayamu on otto_prison01); the viewer
    and the client look the name up on the shown model, so it fails and the card stands frozen. Each such part becomes
    the shown model's act of the same name (motion_for), or goes when it has none. _src.data_motion keeps the old value."""
    for x in lines:
        if not x.get('motion') or not x.get('character'):
            continue
        cast = [c.strip() for c in x['character'].split(NL)]
        motions = x['motion'].split(NL)
        changed = False
        for i, m in enumerate(motions):
            if i >= len(cast) or not cast[i] or not m.strip():
                continue
            parts = []
            for part in m.split(','):
                part = part.strip()
                if part and re.match(r'(?i)AC_', part) and not part.lower().startswith(f'ac_{cast[i].lower()}_'):
                    new = motion_for(cast[i], part)
                    stats['motion part mapped' if new else 'motion part dropped'] += 1
                    changed = True
                    part = new
                if part:
                    parts.append(part)
            motions[i] = ','.join(parts)
        if changed:
            x.setdefault('_src', {}).setdefault('data_motion', x['motion'])
            x['motion'] = NL.join(motions) if any(m.strip() for m in motions) else ''


def tagged_speakers():
    """Speaker label -> model id as the viewer has it (viewer/tools/build_data.py, same rule): the server's own speaker
    flags (talk_chara on the original server data) where they agree, then archive/detect/speakers_learned.json. Names
    labels that speaker_families leaves out (アナスタシア, 紫髪の少女): on lines with a confident reading whose label only
    this maps, it names the card's family on 19 of 20 (odd sections) and 43 of 46 (even)."""
    flagged = collections.defaultdict(collections.Counter)
    for p in sorted(glob.glob(os.path.join(ARCHIVE, 'backup', 'scenario_20261028', 'ch*_s*.json'))):
        for x in json.load(open(p, encoding='utf-8')):
            cast = [c.strip() for c in x.get('character', '').split(NL)]
            talk = x.get('talk_chara', '').split(NL)
            if not x.get('msg_character') or len(cast) != len(talk):
                continue
            on = [c for c, t in zip(cast, talk) if t.strip() == '1' and c]
            if len(on) == 1:
                flagged[x['msg_character']][on[0]] += 1
    out = {}
    for name, c in flagged.items():
        best, n = c.most_common(1)[0]
        if n >= 2 and n >= 0.6 * sum(c.values()):
            out[name] = best
    for name, v in (load('speakers_learned.json') or {}).items():
        out.setdefault(name, v['id'])
    return out


def apply_shown_cards(lines, speaker_fam, tagged, stats):
    """`character` = the one card the recording shows (D5, 2026-11-17).

    The real client draws every `character` entry side by side (capture s1002_r0); the recordings show one card. The
    rebuilt casts are the server's plus the detected card, 2-3 entries on most ch001 lines. Each line keeps one entry:
      card      a confident card reading (the card step put its family in the cast): that entry
      (empty)   a settled empty reading (the card step cleared the cast) or an empty cast: nobody
      still     a story still (adv_still_*) is the background: nobody, whatever was read
      picture   an anime picture fills the screen and no card was read over it: nobody
      speaker   otherwise, on a line whose speaker label maps to a family (speaker_families, else tagged_speakers):
                that family's entry, or the section's most
                read outfit of it (<family>01 if never read) when the cast lacks it
      narration no speaker: nobody
      carry     a speaker label with no family (passers-by): the previous line's card
    Measured on the lines that have a confident reading, the reading hidden and the original cast used (fit = odd
    sections, val = even): the speaker matches the card on 94% / 94% of lines whose cast has the speaker and 69% / 79%
    of the rest (carrying the previous card: 25% / 20%, the cast's first entry 7%); narration with a cast shows nobody on
    68 of 74 read lines. Runs before apply_scene_outfits, which then gives every entry its scene's outfit. Clip lines
    are left alone (the client hides the cards for a movie)."""
    have = set(os.listdir(LIVE2D)) if os.path.isdir(LIVE2D) else set()
    read = collections.defaultdict(collections.Counter)         # family -> confident card ids in this section
    for x in lines:
        c = (x.get('_src') or {}).get('card')
        if c:
            read[family(c)][c] += 1
    idx = {x['scenario_id']: i for i, x in enumerate(lines)}
    pred = collections.defaultdict(list)
    for i, x in enumerate(lines):
        for b in x.get('branch_list') or []:
            for t in b.get('transition_list') or []:
                j = idx.get(t['next_scenario_id'])
                if j is not None and j > i and not t.get('next_section_id'):
                    pred[j].append(i)
    for i, x in enumerate(lines):
        if x.get('video'):
            continue
        src = x.setdefault('_src', {})
        cast = [c.strip() for c in x['character'].split(NL)] if x['character'] else []
        motions = ((x.get('motion') or '').split(NL) + [''] * len(cast))[:len(cast)]
        card = src.get('card')
        # the speaker's family: from the readings (speaker_families) or the server's speaker flags (tagged_speakers);
        # the one the cast lists when they differ (on read lines: 2,185 -> 2,301 right of 2,446 odd, 2,541 -> 2,627
        # of 2,762 even sections, before the speaker_families fix)
        maps = [f for f in (speaker_fam.get(x['msg_character']),
                            family(tagged[x['msg_character']]) if x['msg_character'] in tagged else None) if f]
        spk = next((f for f in maps if any(c and family(c) == f for c in cast)), maps[0] if maps else None)
        picture = x['bg_picture'].startswith('adv_pic_')
        # a story still (adv_still_*) fills the screen with no card on it in the recordings (matched over the whole
        # panel at >= 0.99), and the client draws every `character` entry, so a still line lists nobody; a card
        # reading there was made against the wrong background
        still = x['bg_picture'].startswith('adv_still_')
        # an empty cast stays empty unless a mapped speaker talks over a screen not read as settled-empty (the speaker
        # is on screen on 86% / 93% of such lines that have a confident reading); a label from the run that emptied
        # a line stays
        if not cast and (not spk or src.get('empty_settled') or picture or still):
            # nobody on screen, decided here: say so, or the viewer (which falls back to the speaker's card on a rebuilt
            # line with no `shown`) draws a card over the still / black screen (chapter 6, 2026-12-02: 42 lines)
            src['shown'] = 'empty'
            stats['empty'] += 1
            continue
        src.pop('shown', None)
        pick, motion, by = None, '', None
        slot = next((k for k, c in enumerate(cast) if c and family(c) == family(card)), None) if card else None
        if still:
            by = 'still'
        elif slot is not None:
            pick, motion, by = cast[slot], motions[slot], 'card'
        elif picture:
            by = 'picture'
        elif spk:
            slot = next((k for k, c in enumerate(cast) if c and family(c) == spk), None)
            if slot is not None:
                pick, motion = cast[slot], motions[slot]
            else:
                pick = read[spk].most_common(1)[0][0] if read[spk] else (spk + '01' if spk + '01' in have else None)
            by = 'speaker'
        elif not x['msg_character']:
            by = 'narration'
        else:
            prev = [lines[j] for j in pred[i]]
            pick = next((p['character'] for p in prev if (p.get('_src') or {}).get('scene') == src.get('scene')), prev[0]['character'] if prev else '')
            pick = pick or None
            by = 'carry'
        src['shown'] = by
        stats[by] += 1
        new = pick or ''
        if new != x['character']:
            src.setdefault('data_character', x['character'])
            if x.get('motion'):
                src.setdefault('data_motion', x['motion'])
            x['character'] = new
            x['motion'] = motion if pick else ''
            stats[f'{by} changed'] += 1


def speaker_families(cards, source=None):
    """Who each speaker label usually is on screen, from the clear-cut detections
    (ユリウス -> julius): breaks near-ties between look-alikes (Julius without his
    mantle wears a jacket much like Subaru's tracksuit)."""
    seen = {}
    for name, recs in cards.items():
        # the speaker names of the build, not of the last run's annotated output: an override's corrected name fed back
        # into the next run (2026-11-24: ゼルカ fixed to ゼルガ on 8 lines; the second apply then dropped their cards)
        p = os.path.join(source or BUILD, name)
        if not os.path.exists(p):
            p = os.path.join(ANN, name)
        if not os.path.exists(p):
            continue
        by_id = {x['scenario_id']: x['msg_character'] for x in json.load(open(p, encoding='utf-8'))}
        for r in recs:
            # the margin is about *who*: a runner-up outfit of the same character doesn't count against it. Until
            # 2026-11-17 it did, which dropped most of Emilia's readings (emilia01 / 02 tie) and mapped エミリア to
            # Roswaal, 銀髪の少女 to Rom and サテラ to Subaru
            runner_id, runner = r.get('runner_up') or [None, -1]
            if runner_id and r.get('card') and family(runner_id) == family(r['card']):
                runner = -1
            if r.get('card') and r['card_score'] >= 0.7 and r['card_score'] - runner >= SPEAKER_TIE and by_id.get(r['scenario_id']):
                seen.setdefault(by_id[r['scenario_id']], collections.Counter())[family(r['card'])] += 1
    # at least SPEAKER_MIN clear-cut readings: 痩せぎすなチンピラ -> Subaru and トン -> Wilhelm rested on 2 each, and the
    # frames of unread 痩せぎすなチンピラ lines (1003) show the thug, as the server's speaker flags say (2026-11-17)
    return {who: c.most_common(1)[0][0] for who, c in seen.items()
            if not UNNAMED.match(who) and c.most_common(1)[0][1] >= 0.5 * sum(c.values()) and sum(c.values()) >= SPEAKER_MIN}


STOP, UNKNOWN = 'stop', None
# sounds of the game's own UI (the points bar, choices, cards, battles), not the scenario's
SYSTEM_SE = {'point_get', 'point_get1', 'point_get2', 'point_get3', 'card_draw', 'card_discard',
             'branch_in01', 'challenge_clear', 'battle_start', 'gage_burst', 'gage_move', 'panel_open',
             'zone_title', 'zone_result'}
SE_REACH = 15.0             # s: an effect this long after its line's start belongs to it
LOOP_GAP = 45.0             # s: hearings of a loop this close are one run


def apply_sfx(lines, sfx, res_sfx=None):
    """Sound effects heard in the recordings (detect_sfx.py confirmed hits + detect_sfx_residual.py
    fdiff residual hits). An effect goes to the line on screen when it starts; a *_loop effect's run
    of hearings starts on one line and gets stopse on the line where it was last heard. Existing
    sfx_hits.json detections take priority; sfx_residual_hits.json fills lines without an effect."""
    if not sfx and not res_sfx:
        return 0
    sights = collections.defaultdict(list)
    for x in lines:
        s = x.get('_src') or {}
        for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
            if (sfx and c['video'] in sfx) or (res_sfx and c['video'] in res_sfx):
                sights[c['video']].append((c['t'], x['scenario_id']))
    by_id = {x['scenario_id']: x for x in lines}
    decided = set()                                   # lines an original recording shows
    for v in sights:
        if not v.startswith(('sb_', 'st_', 'sega_')) and sfx and v in sfx:
            decided.update(sid for _, sid in sights[v])
    starts, stops, onset, extra = {}, {}, {}, {}

    def _run_pass(src_map, src_name, respect_decided):
        if not src_map:
            return
        for v in sorted(sights, key=lambda v: (v.startswith(('sb_', 'st_', 'sega_')), v)):
            if v not in src_map:
                continue
            tl = sorted(sights[v])

            def line_at(t):
                c = [(lt, sid) for lt, sid in tl if lt <= t + 0.5]
                return c[-1] if c and t - c[-1][0] <= SE_REACH else (None, None)
            after = {sid: tl[k + 1][1] for k, (_, sid) in enumerate(tl[:-1])}
            runs = {}
            for h in src_map[v]:
                if not h.get('ok') or h['effect'] in SYSTEM_SE or ';' in h['effect']:
                    continue
                lt, sid = line_at(h['t'])
                if sid is None or (respect_decided and v.startswith(('sb_', 'st_', 'sega_')) and sid in decided):
                    continue
                if h['effect'].endswith('_loop'):
                    r = runs.get(h['effect'])
                    if r and h['t'] - r['last'] <= LOOP_GAP:
                        r['last'], r['end'] = h['t'], sid
                        continue
                    if r:
                        stops.setdefault(r['end'], set()).add(h['effect'])
                    runs[h['effect']] = {'last': h['t'], 'end': sid}
                off = round(h['t'] - lt, 2)
                if sid not in starts:
                    starts[sid] = h['effect']
                    onset[sid] = {'video': v, 'offset': off, 'source': src_name}
                elif sid not in extra and not h['effect'].endswith('_loop'):
                    cur_off = onset[sid]['offset']
                    # Keep both a line-start SFX (<0.7s) and a later slot-2 SFX (>=1.0s) when both are confirmed
                    if cur_off >= 1.0 and off < 0.7 and h['effect'] != starts[sid]:
                        extra[sid] = {'effect': starts[sid], **onset[sid]}
                        starts[sid] = h['effect']
                        onset[sid] = {'video': v, 'offset': off, 'source': src_name}
                    elif cur_off < 0.7 and off >= 1.0 and (h['effect'] != starts[sid] or off - cur_off >= 1.5):
                        extra[sid] = {'effect': h['effect'], 'video': v, 'offset': off, 'source': src_name}
            for e, r in runs.items():
                stops.setdefault(r['end'], set()).add(e)
            for sid in list(stops):
                if sid in starts and sid in after and after[sid] not in starts:
                    stops.setdefault(after[sid], set()).update(stops.pop(sid))

    _run_pass(sfx, 'archive/detect/sfx_hits.json', respect_decided=True)
    _run_pass(res_sfx, 'archive/detect/sfx_residual_hits.json', respect_decided=False)
    for x in lines:
        src = x.setdefault('_src', {})
        src.setdefault('data_se', x['se'])
        x['se'] = starts.get(x['scenario_id'], '')
        x['command'] = [c for c in x['command'] if c != 'stopse'] + [''] * x['command'].count('stopse')
        if x['scenario_id'] in stops and x['scenario_id'] not in starts and '' in x['command']:
            x['command'][x['command'].index('')] = 'stopse'
        src.pop('se_onset', None)
        src.pop('se_extra', None)
        if x['se']:
            src['se_heard'] = True
            src['se_onset'] = onset[x['scenario_id']]
        if x['scenario_id'] in extra:
            src['se_extra'] = extra[x['scenario_id']]
    return len(starts)


SE_SLOT2_X1 = 0.5           # s after the typing (x1 recordings): a later effect is a slot-2 command
SE_SLOT2_SB = 0.7           # s after the line's start (straightbet, tapped through): the same
SE_WAIT = 2.0               # s: the wait of a slot-2 effect only straightbet shows (speed mode skips waits)


def apply_tint(lines, overlay, stats):
    """archive/detect/tint.json (detect_tint.py): the screens the recordings show in sepia or negative get
    profileset,<name> in slot 0, every one of them (the viewer holds a profile for its line only), and the first line after
    them profileset,off, which is how the client's grammar ends one (ADVPlayer.SetPPSProfile keeps a profile until the
    next profileset). Runs once the links and removals are in, so "after" is the published graph."""
    tinted = {}
    for x in lines:
        src = x.get('_src') or {}
        e = overlay.get(f"{src.get('video')}|{src.get('t')}")
        if not e:
            continue
        if e['scenario_id'] != x['scenario_id']:
            stats['tint: stale'] += 1
            continue
        cmd = f"profileset,{e['profile']}"
        src.setdefault('data_command', list(x['command']))
        join_command(x['command'], 0, cmd)
        src.setdefault('commands', []).append({'slot': 0, 'command': cmd, 'class': 'profileset', 'source': 'archive/detect/tint.json',
                                              'evidence': {k: e.get(k) for k in ('share', 'plain', 'sepia', 'negative', 'samples')}})
        tinted[x['scenario_id']] = e['profile']
        stats[cmd] += 1
    # Hidden/inserted lines were never measured by tint.json: when a hidden line sits inside a tinted run
    # (predecessor and successor share the same profile with no wipeout), inherit that profile instead of
    # flashing profileset,off in the middle of a sepia flashback.
    preds = collections.defaultdict(list)
    succs = collections.defaultdict(list)
    by_id = {x['scenario_id']: x for x in lines}
    for x in lines:
        for b in x.get('branch_list') or []:
            for t in (b.get('transition_list') or [])[:1]:
                if not t.get('next_scenario_label') and t.get('next_scenario_id') in by_id:
                    nid = t['next_scenario_id']
                    preds[nid].append(x['scenario_id'])
                    succs[x['scenario_id']].append(nid)
    has_wipe = lambda x: any(tok.startswith('wipeout') for tok in cell_tokens((x.get('command') or [''])[0]))
    changed = True
    while changed:
        changed = False
        for x in lines:
            sid = x['scenario_id']
            if sid in tinted or has_wipe(x):
                continue
            src = x.get('_src') or {}
            if not (src.get('override') or {}).get('inserted'):
                continue
            p_profs = {tinted[p] for p in preds[sid] if p in tinted}
            # walk through consecutive unmeasured inserted lines to check the next measured/tinted successor
            s_profs = set()
            seen = {sid}
            stack = list(succs[sid])
            while stack:
                nxt = stack.pop()
                if nxt in seen:
                    continue
                seen.add(nxt)
                if nxt in tinted:
                    if not has_wipe(by_id[nxt]):
                        s_profs.add(tinted[nxt])
                elif (by_id[nxt].get('_src') or {}).get('override', {}).get('inserted') and not has_wipe(by_id[nxt]):
                    stack.extend(succs[nxt])
            common = p_profs & s_profs
            if len(common) == 1:
                prof = next(iter(common))
                cmd = f'profileset,{prof}'
                src.setdefault('data_command', list(x['command']))
                join_command(x['command'], 0, cmd)
                src.setdefault('commands', []).append({'slot': 0, 'command': cmd, 'class': 'profileset',
                                                      'source': 'apply_tint: hidden-bridge'})
                tinted[sid] = prof
                stats[f'{cmd} (hidden)'] += 1
                changed = True
    after = {t.get('next_scenario_id') for x in lines if x['scenario_id'] in tinted for b in x['branch_list']
             for t in (b.get('transition_list') or [])[:1] if not t.get('next_scenario_label')}
    for x in lines:
        if x['scenario_id'] in after - set(tinted):
            if any(t.startswith('profileset,') and t != 'profileset,off' for t in cell_tokens(x['command'][0])):
                continue                    # an override already gives this line its own profile (8041:24)
            src = x.setdefault('_src', {})
            src.setdefault('data_command', list(x['command']))
            join_command(x['command'], 0, 'profileset,off')
            src.setdefault('commands', []).append({'slot': 0, 'command': 'profileset,off', 'class': 'profileset_off',
                                                  'source': 'archive/detect/tint.json'})
            stats['profileset,off'] += 1


def apply_white_fog(lines, overlay, stats):
    """archive/detect/white_fog.json: frame-verified white fog vignette runs (adv_ef_white_fog02/03, 2026-12-05).
    Writes playfxstate,<effect>,<state> in slot 1 on every line of a run (matching black_fog's grammar so the viewer
    keeps the fog active across consecutive lines and clears it automatically on the first line without playfxstate)."""
    for x in lines:
        if x.get('video'):
            continue
        src = x.get('_src') or {}
        e = overlay.get(f"{src.get('video')}|{src.get('t')}")
        if not e:
            continue
        if any(t.startswith('playfxstate,') for c in (x.get('command') or []) for t in cell_tokens(c)):
            continue
        cmd = f"playfxstate,{e['effect']},{e.get('state', 0)}"
        src.setdefault('data_command', list(x['command']))
        join_command(x['command'], 1, cmd)
        src.setdefault('commands', []).append({'slot': 1, 'command': cmd, 'class': 'white_fog',
                                              'source': 'archive/detect/white_fog.json'})
        stats[cmd] += 1


def apply_vfx_se_linked(lines, overlay, stats):
    """archive/detect/vfx_se_linked.json: frame-verified SE-linked playfx recovered across all 20 chapters
    (Pass 3). Writes playfx,<fx> into slot 0 (dark smoke bg layer), slot 2 (when delayed or alongside slot-2 se),
    or slot 1 (line start), skipping lines that already carry a playfx command."""
    for x in lines:
        if x.get('video'):
            continue
        src = x.get('_src') or {}
        e = overlay.get(f"{src.get('video')}|{src.get('t')}")
        if not e:
            continue
        if e.get('scenario_id') != x['scenario_id']:
            stats['vfx_se_linked: stale'] += 1
            continue
        if any(t.startswith('playfx,') for c in (x.get('command') or []) for t in cell_tokens(c)):
            continue
        fx = e['fx']
        slot = e.get('slot', 1)
        # If the line's SE was moved to slot 2 and this isn't a bg-layer dark smoke, sync VFX into slot 2
        if slot == 1 and any(t.startswith('se,') for t in cell_tokens(x['command'][2])):
            slot = 2
        cmd = f"playfx,{fx}"
        src.setdefault('data_command', list(x['command']))
        join_command(x['command'], slot, cmd)
        src.setdefault('commands', []).append({'slot': slot, 'command': cmd, 'class': 'vfx_se_linked',
                                              'source': 'archive/detect/vfx_se_linked.json'})
        stats[cmd] += 1


def apply_se_slot2(lines, stats):
    """An effect heard after the typing is a slot-2 command, not the line's `se` field: the client plays the field
    at line setup (SetupSE in InitScenario) and command[2] when the typing ends. In the くりあ recordings (x1) the
    heard data effects split into two groups with nothing between: 21 start with the line (onset - typing <= 0)
    and 43 come 0.6-7 s after the typing (median 2.0 s); in straightbet the line-start ones come within 0.3 s of
    the line's start and the others 0.9 s or later (D7, 2026-11-17). So x['se'] moves into command[2] as
    wait,<onset - typing><br>se,<cue>, merged with the slot-2 waits already there (apply_slot2_waits): one that
    comes with the slot's visual effects goes after their lead wait, a later one after what the slot holds. The
    onset is the detector's hit (apply_sfx, _src.se_onset)."""
    def _place_slot2(x, src, eff, on, clear_field):
        typing = 0.1 * len(re.sub(r'\s', '', x.get('msg_text') or ''))
        if on['video'].startswith('sb_'):
            if on['offset'] < SE_SLOT2_SB:
                return
            before = SE_WAIT
        else:
            before = on['offset'] - typing
            if before < SE_SLOT2_X1:
                if clear_field:
                    return
                before = max(0.5, on['offset'] - typing)
        before = round(max(0.1, before), 1)
        se = f'se,{eff}'
        toks = cell_tokens(x['command'][2])
        if se in toks:
            if clear_field:
                x['se'] = ''
            return
        lead = int(toks[0].split(',')[1]) / 1000 if toks and toks[0].startswith('wait,') else 0.0
        if lead and before <= lead + 0.5:                     # with the slot's visual effects (after its lead wait)
            add, toks = [se], toks[:1] + [se] + toks[1:]
        else:                                                 # after what the slot holds
            w = f'wait,{round(max(0.1, before - lead) * 1000)}'
            add, toks = [w, se], toks + [w, se]
        src.setdefault('data_command', list(x['command']))
        if clear_field:
            src['data_se_field'] = x['se']
            x['se'] = ''
        x['command'][2] = '<br>'.join(toks)
        for cmd in add:
            src.setdefault('commands', []).append({'slot': 2, 'command': cmd, 'class': 'se_slot2', 'confidence': 'medium',
                                                  'evidence': {'onset': on, 'typing': round(typing, 1)},
                                                  'source': on.get('source', 'archive/detect/sfx_hits.json')})
        stats['se_slot2' if clear_field else 'se_slot2_extra'] += 1

    for x in lines:
        src = x.get('_src') or {}
        on = src.get('se_onset')
        if x['se'] and on:
            _place_slot2(x, src, x['se'], on, clear_field=True)
        ex = src.get('se_extra')
        if ex:
            _place_slot2(x, src, ex['effect'], ex, clear_field=False)


def apply_voice_overlays(lines, cues, grunts, stats, gaps=()):
    """D7 voice overlays (docs/notes/d7-audio.md).

    - quote_voice: always empty. The client has no reader for it, the server leaves it empty on all 322
      options, and none of the reply clips apply_voices.py put there is heard in the recordings that
      replay both options. The build's value stays in _src.data_quote_voice.
    - Story clips placed on the audio residual (locate_grunts.py, voice_grunts.json `placed`, keyed by a
      sighting's (video, t)) go to lines without a voice.
    - Voice cues (detect_barks.py decide, voice_cues.json, keyed by the line's own `video|t`) go to lines
      that still have no voice. Written as `vo_adv_<bank>,<cue>`: ADVUtil.PlayVoiceFromScript splits on
      ',' and takes cue sheet and cue from the two parts (GetCueSheetName returns part 0 when there are
      two). With one part the sheet comes from the name's second '_' token, which fails for banks whose
      cues are named otherwise (vo_adv_elsa holds advg_elza_*). No 'advs_', so IsFullVoice is false and
      the cue plays through PlayNormalVoice.
    - D7 gaps (score_voice_gaps.py, voice_gaps.json `placed`, keyed by a sighting's (video, t); 2026-11-18): unplaced
      story clips scored at the line starts the clip numbering allows, against the speaker's cues (27; blind
      validation 43 right, 0 wrong). Placed before the cues, like the grunts: a line with a cue gets the clip, which
      the newer client plays (IsFullVoice), and the cue is kept in the overlay as `older_client`, not applied.
    Each line's voice before these overlays stays in _src.voice_pre, so detection can mix the
    pre-overlay state (the overlays must not be computed from what they publish)."""
    for x in lines:
        for b in x['branch_list']:
            if b.get('quote_voice'):
                x.setdefault('_src', {}).setdefault('data_quote_voice', []).append(b['quote_voice'])
                b['quote_voice'] = ''
                stats['quote_voice cleared'] += 1
    if not cues and not grunts:
        return
    by_key, by_sight = {}, {}
    for x in lines:
        s = x.get('_src') or {}
        if s.get('t') is not None:
            by_key[f"{s['video']}|{round(s['t'], 3)}"] = x
        for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
            by_sight[(c['video'], round(c['t'], 3))] = x
    for g in grunts:
        x = by_sight.get((g['video'], round(g['t'], 3)))
        if x is None or x['scenario_id'] != g['sid']:
            stats['grunt line not found'] += 1
            continue
        if x['voice'].strip():
            stats['grunt line has a voice'] += 1
            continue
        src = x.setdefault('_src', {})
        src['voice_pre'] = x['voice']
        x['voice'] = g['clip']
        src['voice_overlay'] = {'how': 'residual', 'video': g['video'], 'at': g['at'], 'corr': g['corr'], 'z': g['z']}
        stats['grunts placed'] += 1
    for g in gaps:
        x = by_sight.get((g['video'], round(g['t'], 3)))
        if x is None or x['scenario_id'] != g['sid']:
            stats['gap line not found'] += 1
            continue
        if x['voice'].strip():
            stats['gap line has a voice'] += 1
            continue
        src = x.setdefault('_src', {})
        src['voice_pre'] = x['voice']
        x['voice'] = g['clip']
        src['voice_overlay'] = {'how': 'residual', 'src': 'voice_gaps', 'video': g['video'], 'z': g['z'], 'corr': g['corr'],
                                'cue_corr': g['cue_corr'], 'confidence': g['confidence']}
        stats['gap clips placed'] += 1
    for key, c in cues.items():
        if not c.get('applied'):
            continue
        v, t = key.rsplit('|', 1)
        x = by_key.get(f'{v}|{round(float(t), 3)}')
        if x is None or x['scenario_id'] != c['sid']:
            stats['cue line not found'] += 1
            continue
        if x['voice'].strip():
            ov = (x.get('_src') or {}).get('voice_overlay') or {}
            if ov.get('src') == 'voice_gaps':
                ov['older_client'] = f"vo_adv_{c['bank']},{c['cue']}"
                stats['cue kept as older_client (gap clip)'] += 1
            else:
                stats['cue line has a voice'] += 1
            continue
        src = x.setdefault('_src', {})
        src['voice_pre'] = x['voice']
        x['voice'] = f"vo_adv_{c['bank']},{c['cue']}"
        src['voice_overlay'] = {'how': 'cue', 'corr': c['corr'], 'video': c['video'], 'sightings': c['sightings'],
                                'agree': c['agree']}
        stats['cues placed'] += 1


STAT_NAMES = ['int', 'courage', 'nori', 'charm']


def face_from_gain(gain):
    """ADVChoice.GetSelectIconName (docs/client-spec.md section 4): the stat with the largest |value| (ties to the
    lowest index); up when that value is >= 1, else down (an all-zero option shows int_down). No gain_points: int_up."""
    if gain is None:
        return 'int_up'
    best = 0
    for i in range(1, 4):
        if abs(gain[i]) > abs(gain[best]):
            best = i
    return STAT_NAMES[best] + ('_up' if gain[best] >= 1 else '_down')


def apply_faces(lines):
    """_src.choice.faces: each option's face from its gain_points. The detected faces (faces.json) are not used."""
    for x in lines:
        c = (x.get('_src') or {}).get('choice')
        if c and len(x['branch_list']) >= 2:
            c['faces'] = [face_from_gain(b['gain_points']) for b in x['branch_list'][:2]]


def apply_wiki(lines, entries, stats):
    """archive/detect/choices_wiki.json: options the recordings confirm (apply) get the wiki's gain_points, and
    (apply_label) its spelling. Not applied where the arrows contradict the wiki (arrows_check absent or
    attribution_disagrees: ours stays). Provenance goes to _src.wiki_choice[index]."""
    by_key = {}
    for x in lines:
        s = x.get('_src') or {}
        if len(x['branch_list']) > 1 and s:
            # what the choice holds before the wiki: reconcile_choices.py compares the wiki with this, so its overlay
            # does not depend on an earlier run having applied it (it did: 58 options came out unapplied from a fresh build)
            s['pre_wiki'] = {'gain_points': [list(b['gain_points']) for b in x['branch_list']],
                             'labels': [b['msg_quote_subject'] for b in x['branch_list']],
                             'faces': list((s.get('choice') or {}).get('faces') or [])}
        if s.get('t') is not None:
            by_key.setdefault((s['video'], round(s['t'], 2)), []).append(x)
    for e in entries.values():
        xs = [x for x in by_key.get((e['video'], round(e['t'], 2)), []) if x['scenario_id'] == e['scenario_id']]
        if not xs:
            stats['line_not_found'] += 1
            continue
        x = xs[0]
        c = x['_src'].get('choice') or {}          # lines without a read choice get no choice record from here
        for o in e['options']:
            k = o['index']
            if k >= len(x['branch_list']):
                continue
            b = x['branch_list'][k]
            ok_arrows = o.get('arrows_check') not in ('absent', 'attribution_disagrees')
            rec = None
            if o['apply'] and ok_arrows:
                if b['gain_points'] not in (o['ours']['gain_points'], o['gain_points']):
                    stats['stale'] += 1                      # the line changed since the overlay was made
                    continue
                rec = {'gain_points': o['gain_points'], 'ours_gain_points': o['ours']['gain_points']}
                b['gain_points'] = list(o['gain_points'])
                stats['gain'] += 1
            elif o['apply'] and not ok_arrows:
                stats['kept_ours_arrows'] += 1
            if o['apply_label'] and (b['msg_quote_subject'] or '') in (o['ours']['label'], o['label']):
                rec = rec or {}
                rec.update(label=o['label'], ours_label=o['ours']['label'])
                b['msg_quote_subject'] = o['label']
                if k < len(c.get('labels', [])):
                    c['labels'][k] = o['label']
                stats['label'] += 1
            if rec:
                rec.update(source=o['source'], status=o['status'], evidence=o.get('evidence'), magnitude_verified=o.get('magnitude_verified'))
                x['_src'].setdefault('wiki_choice', {})[str(k)] = rec


REWARD_LINES = 4            # lines after a choice the bar's change is looked for in
MAX_GAIN = 50
# The story channel's phone captures add the recorder's own memory crystal after each reward: first the choice's value
# pops up, then 「90 記憶結晶」 on each gaining stat but ノリ, and the bar moves by both. Chapter 5, 2026-12-01: popups at
# 5012:42, 5013:44, 5023:14, 5041:72 and 5312:13; the other options' bar changes fit it. {chapter: (bonus, stats)}.
# Chapters not listed keep the plain reading (MAX_GAIN then rejects the larger ones).
CRYSTAL = {5: (90, (0, 1, 3))}
MAX_GAIN_PHONE = 500        # 5044:8 and 5313:7 give ノリ 500 (popups)


def apply_rewards(lines, reads, crystal=None, chapter=None):
    by_vt = {(r.get('video'), round(r['t'], 2)): r['points'] for r in reads}
    timeline = collections.defaultdict(list)          # video -> [(t, scenario_id)]
    for x in lines:
        s = x.get('_src') or {}
        for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
            timeline[c['video']].append((c['t'], x['scenario_id']))
    for v in timeline:
        timeline[v].sort()
    by_id = {x['scenario_id']: x for x in lines}
    for x in lines:
        s = x.get('_src') or {}
        c = s.get('choice')
        if not c or len(x['branch_list']) != 2:
            continue
        nexts = [b['transition_list'][0]['next_scenario_id'] for b in x['branch_list']]
        for cp in s.get('copies') or [{'video': s['video'], 't': s['t'], 'next': None}]:
            tl = timeline[cp['video']]
            i = next((j for j, (t, sid) in enumerate(tl) if abs(t - cp['t']) < 0.01), None)
            before = by_vt.get((cp['video'], round(cp['t'], 2)))
            if before is None and chapter == 4 and i is not None:
                # ch4 straightbet choices often occlude the bar on the choice line itself; look back up to 3 lines
                for j in range(i - 1, max(-1, i - 4), -1):
                    if (by_id[tl[j][1]].get('_src') or {}).get('choice'):
                        break
                    b = by_vt.get((cp['video'], round(tl[j][0], 2)))
                    if b is not None:
                        before = b
                        break
            if before is None:
                continue
            # the option this recording took: the one leading where it went next
            k = nexts.index(cp['next']) if cp.get('next') in nexts and nexts.count(cp['next']) == 1 else \
                (c['taken'] if cp['video'] == s.get('video') and abs(cp['t'] - s.get('t', -1)) < 0.01 else None)
            if k is None:
                continue
            for t, sid in tl[i + 1:i + 1 + REWARD_LINES] if i is not None else []:
                after = by_vt.get((cp['video'], round(t, 2)))
                if (by_id[sid].get('_src') or {}).get('choice'):
                    break
                if after and after != before:
                    gain = [b - a for a, b in zip(before, after)]
                    limit = MAX_GAIN_PHONE if chapter == 4 else MAX_GAIN
                    if crystal and cp['video'].startswith('st_'):
                        bonus, boosted = crystal
                        if any(0 < gain[j] <= bonus for j in boosted):
                            break                       # not a change with the bonus in it: a misreading
                        gain = [g - bonus if j in boosted and g > 0 else g for j, g in enumerate(gain)]
                        limit = MAX_GAIN_PHONE
                    if all(-limit <= g <= limit for g in gain) and any(gain):
                        x['branch_list'][k]['gain_points'] = gain
                        s.setdefault('reward_from', {})[str(k)] = cp['video']
                    break


def apply_text(lines, fixes, stats):
    """archive/detect/text_fix.json: corrected msg_text of the lines marked apply. Keyed by (video, t) of the
    line's first sighting. A line is changed only while its text is the one the fix was made against
    ('text'); if it already is the fix ('final') only the provenance is kept, anything else is stale."""
    for x in lines:
        src = x.get('_src') or {}
        if src.get('t') is None or not src.get('video'):
            continue
        fx = fixes.get(f"{src['video']}|{src['t']}")
        if not fx or not fx.get('apply'):
            continue
        if x['msg_text'] == fx['text']:
            x['msg_text'] = fx['final']
            stats['text_fixed'] += 1
        elif x['msg_text'] != fx['final']:
            stats['text_stale'] += 1
            continue
        src['text_fix'] = {'old': fx['text'], 'classes': fx['classes'], 'evidence': fx['evidence']}


def apply_choice_text(lines, entries, stats):
    """archive/detect/choice_text.json (verify_choices.py + text_qwen.py choices): an option's label and reply as the
    recording shows them, keyed "video|t|option|label or reply". As apply_text: only while the text is the one it was made
    against; a choice override (apply_choices) comes later and wins."""
    for x in lines:
        src = x.get('_src') or {}
        if len(x.get('branch_list') or []) < 2 or not src.get('video'):
            continue
        for i, b in enumerate(x['branch_list'][:2]):
            for what, field, lst in (('label', 'msg_quote_subject', 'labels'), ('reply', 'msg_quote', 'replies')):
                e = entries.get(f"{src['video']}|{src['t']}|{i}|{what}")
                if not e or not e.get('apply'):
                    continue
                if b[field] != e['text']:
                    stats['choice_stale'] += b[field] != e['final']
                    continue
                b[field] = e['final']
                stats['choice_fixed'] += 1
                c = (src.get('choice') or {}).get(lst)
                if c and len(c) > i and c[i] == e['text']:
                    c[i] = e['final']
                src.setdefault('choice_text', {})[f'{i} {what}'] = e['text']


def apply_thought_style(lines, decisions, stats):
    """archive/detect/thought_brackets.json (thought_brackets.py): an inner thought's bracket style as its frame shows
    it, written last over whatever text the line has by then (text fixes and overrides included). A decided line gets
    its （ and ） back where the OCR lost them and the 　 its later rows start with (row by row); any other thought only gets
    full-width brackets (thought_text.py). The overlay holds decisions, not texts, so it does not go stale."""
    for x in lines:
        t = x.get('msg_text') or ''
        if not is_thought(t):
            continue
        src = x.get('_src') or {}
        d = decisions.get(f"{src.get('video')}|{src.get('t')}")
        if d and d.get('decided'):
            new = thought_style(t, d['indent'], d['opener'], d.get('closer', False))
            stats['thought styled'] += 1
        else:
            new = thought_style(t)
        if new != t:
            x['msg_text'] = new
            stats['thought text changed'] += 1


bgm_stats = collections.Counter()


def apply_bgm(lines, music):
    """Music from the recordings' audio (detect_bgm.py). The game names a track only on
    the line where it starts (later lines leave bg_music empty) and stops it with the
    stopbgm command. Each recording gives the state on screen at each of its lines (a
    track, stopped, or unknown when the audio can't tell); walking its lines in time
    order, a line where the state changes gets the change. The original recordings
    decide first (voices off, auto pace), straightbet fills in. Returns the number of
    changes; a section no recording's music covers keeps its data."""
    if not music:
        return 0
    sights = collections.defaultdict(list)
    for x in lines:
        s = x.get('_src') or {}
        for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
            if c['video'] in music:
                sights[c['video']].append((c['t'], x['scenario_id']))
    changes = {}
    # quiet stretches the くりあ recordings show at cue-and-effect level, below any music (music_stops.py,
    # D7): the music stopped there, though detect_bgm.py did not call them digital silence
    stopped = {(v, q['start']) for v, qs in (load('bgm_quiet.json') or {}).items() for q in qs if q['stopped']}

    def state(v, t):
        segs, quiet = music[v]['segments'], music[v]['quiet']
        on = [g for g in segs if g['start'] - 0.5 <= t < g['end']]
        if on:
            return max(on, key=lambda g: g['start'])['track']
        q = next((q for q in quiet if q['start'] <= t < q['end']), None)
        return STOP if q and (q['silent'] or (v, q['start']) in stopped) else UNKNOWN
    for v in sorted(sights, key=lambda v: (v.startswith(('sb_', 'st_', 'sega_')), v)):
        cur = UNKNOWN
        for t, sid in sorted(sights[v]):
            st = state(v, t)
            if st is UNKNOWN:
                continue
            if st != cur and sid not in changes and (cur is not UNKNOWN or st != STOP):
                changes[sid] = st
            cur = st
    # D7 gaps (docs/notes/d7-audio-gaps.md, music_fixes.py): a recording that shows a line with the track continuing
    # recorded nothing above, so it could not veto a change straightbet hears there (tapped through at x5 and
    # replaying every choice, straightbet hears a change a line or more early). An original showing the line with the
    # state it had at its previous sighting (no change), a state other than the new one, now outranks it; the change
    # moves to the first later line, in that straightbet recording's order, that no original shows with another state
    # and that has no change of its own. States as music_fixes.py reads them: 1 s into the line.
    for v in sights:
        sights[v].sort()
    prev_of = {(v, b[0]): a[0] for v, sl in sights.items() for a, b in zip(sl, sl[1:])}
    by_id = {x['scenario_id']: x for x in lines}
    sight_of = lambda x: (x.get('_src') or {}).get('copies') or ([{'video': x['_src']['video'], 't': x['_src']['t']}] if (x.get('_src') or {}).get('t') is not None else [])
    orig = lambda c: not c['video'].startswith(('sb_', 'st_', 'sega_')) and c['video'] in music
    for sid, new in [(x['scenario_id'], changes[x['scenario_id']]) for x in lines if x['scenario_id'] in changes]:
        x = by_id[sid]
        contra = [c for c in sight_of(x) if orig(c) and (c['video'], c['t']) in prev_of
                  and state(c['video'], c['t'] + 1.0) is not UNKNOWN
                  and state(c['video'], c['t'] + 1.0) == state(c['video'], prev_of[(c['video'], c['t'])] + 1.0) != new]
        if not contra:
            continue
        del changes[sid]
        bgm_stats['vetoed'] += 1
        moved = None
        for c in sight_of(x):
            v = c['video']
            if not v.startswith(('sb_', 'st_', 'sega_')) or v not in music:
                continue
            for t, sid2 in [q for q in sights[v] if q[0] > c['t']]:
                if sid2 in changes or state(v, t + 1.0) != new:
                    break
                if not [d for d in sight_of(by_id[sid2]) if orig(d) and state(d['video'], d['t'] + 1.0) not in (UNKNOWN, new)]:
                    moved = sid2
                    break
            if moved is not None:
                break
        if moved is not None:
            changes[moved] = new
            bgm_stats['moved'] += 1
            by_id[moved].setdefault('_src', {})['music_moved_from'] = sid
    # stops no detector marks (music_fixes.py, medium confidence): runs of spans where the data plays a track and
    # neither the spectra nor the fingerprints hear one, 3-6 dB above bgm_quiet's stop level, under ambience. Keyed
    # by the line's (video, t); a line with a change of its own keeps it
    key_of = {(x['_src']['video'], round(x['_src']['t'], 3)): x for x in lines if (x.get('_src') or {}).get('t') is not None}
    for f in (load('music_fixes.json') or {}).get('fixes', []):
        if f['set'] != 'stopbgm' or 'no track heard' not in f['why']:
            continue
        x = key_of.get((f['key'][0], round(f['key'][1], 3)))
        if x is None or x['scenario_id'] != f['sid']:
            continue
        if x['scenario_id'] not in changes:
            changes[x['scenario_id']] = STOP
            x['_src']['music_stop_from'] = 'music_fixes'
            bgm_stats['stops added'] += 1
    if not changes:
        return 0
    for x in lines:
        src = x.setdefault('_src', {})
        src.setdefault('data_bg_music', x['bg_music'])
        x['bg_music'] = ''
        x['command'] = [c for c in x['command'] if c != 'stopbgm'] + [''] * (x['command'].count('stopbgm'))
        st = changes.get(x['scenario_id'])
        if st == STOP:
            free = x['command'].index('') if '' in x['command'] else None
            if free is not None:
                x['command'][free] = 'stopbgm'
        elif st:
            x['bg_music'] = st
        if st:
            src['music'] = st
    return len(changes)


def cell_tokens(cell):
    return [t for t in (cell or '').split('<br>') if t != '']


JP_CHAR = re.compile(r'[぀-ヿ㐀-鿿ｦ-ﾟ々ー]')


def clean_speakers(lines, stats):
    """A narration box has no name tab, and the reader sometimes takes the points bar or a battle counter above it for
    one (2026-11-29, chapter 4: 「0000000」 ×7, 「431」, 「KAL」, 「X.5」, 「白鯨2」; every frame checked shows no tab). A name
    that is mostly not Japanese, or that ends in an ASCII digit, is no speaker. 「Complete」 (a scene's Complete banner
    read as a line) is left: that line is not a line at all. The read name stays in _src.data_speaker."""
    for x in lines:
        n = x.get('msg_character') or ''
        if not n or n.startswith('Compl') or n in ('???', '？？？'):
            continue
        jp = len(JP_CHAR.findall(n))
        if jp * 2 < len(n.replace(' ', '')) or re.search(r'[0-9]$', n):
            x.setdefault('_src', {})['data_speaker'] = n
            x['msg_character'] = ''
            stats['junk speaker cleared'] += 1


def strip_commands(lines):
    """Take the commands an earlier run applied (_src.commands) out of their slots, so applying is a fixpoint and
    apply_bgm / apply_sfx see only what they own."""
    for x in lines:
        done = (x.get('_src') or {}).get('commands')
        if not done:
            continue
        for c in done:
            toks = [t for t in cell_tokens(x['command'][c['slot']]) if t != c['command']]
            x['command'][c['slot']] = '<br>'.join(toks)
        x['_src'].pop('commands')


def join_command(cmds, slot, command):
    """Put `command` into cmds[slot], after what is there (<br> between commands, as the client's grammar reads it)."""
    toks = cell_tokens(cmds[slot])
    if command not in toks:
        toks.append(command)
    cmds[slot] = '<br>'.join(toks)


def apply_commands(lines, overlay, stats):
    """archive/detect/commands.json: {lines: {"video|t": {scenario_id, commands: [{slot, command, class, evidence,
    confidence, apply}]}}}, keyed by the line's _src.video / _src.t. Only apply: true entries are written; a line whose
    scenario id is not the one the overlay was made for is left alone (stale)."""
    for x in lines:
        src = x.get('_src') or {}
        if src.get('t') is None or not src.get('video'):
            continue
        e = overlay.get(f"{src['video']}|{src['t']}")
        if not e:
            continue
        todo = [c for c in e['commands'] if c['apply']]
        if not todo:
            continue
        if e['scenario_id'] != x['scenario_id']:
            stats['stale'] += 1
            continue
        src.setdefault('data_command', list(x['command']))
        for c in sorted(todo, key=lambda c: c['slot']):
            join_command(x['command'], c['slot'], c['command'])
            src.setdefault('commands', []).append({'slot': c['slot'], 'command': c['command'], 'class': c['class'],
                                                  'confidence': c['confidence'], 'evidence': c['evidence'],
                                                  'source': 'archive/detect/commands.json'})
            stats[c['command']] += 1


def apply_slot2_waits(lines, overlay, stats):
    """archive/detect/slot2_waits.json (slot2_waits.py): a line whose slot-2 effects come later than the typing in the x1
    recordings gets command[2] = wait,<before><br>...<br>wait,<after>. Keyed like commands.json; stale scenario ids are skipped."""
    for x in lines:
        src = x.get('_src') or {}
        e = overlay.get(f"{src.get('video')}|{src.get('t')}")
        if not e or 'before_ms' not in e:
            continue
        if e['scenario_id'] != x['scenario_id']:
            stats['stale'] += 1
            continue
        toks = cell_tokens(x['command'][2])
        if not toks:
            continue
        src.setdefault('data_command', list(x['command']))
        add = [('before', f"wait,{e['before_ms']}")] + ([('after', f"wait,{e['after_ms']}")] if e['after_ms'] else [])
        toks = [add[0][1]] + toks + ([add[1][1]] if len(add) > 1 else [])
        x['command'][2] = '<br>'.join(toks)
        for pos, cmd in add:
            src.setdefault('commands', []).append({'slot': 2, 'command': cmd, 'class': 'wait_slot2', 'position': pos,
                                                  'confidence': 'medium', 'evidence': {k: e[k] for k in ('sightings', 'after_note')},
                                                  'source': 'archive/detect/slot2_waits.json'})
            stats['wait_slot2'] += 1


d6_dominant = set()                     # (video, card, act): see d6_dominance
D6_FACE_LEAD = 0.02                     # a face motion with the line's act (motion_run.js face): its gain over the act alone
                                        # on every sighting that chose that act (set 2026-11-20, docs/notes/d6-faces.md)


def d6_face(e, act):
    """The face motion for the line's act: the face every sighting that chose this act agrees on, each gaining at least
    D6_FACE_LEAD over the act alone (motions_d6.json face, 2026-11-20); None otherwise."""
    faces = []
    for sg in e['sightings']:
        res = sg['v'][D6_VARIANT]
        f = res.get('face')
        if res['best'] != act and d6_class(e['card'], res['best']) != d6_class(e['card'], act):
            continue
        if not f or f.get('act') != res['best'] or f['gain'] < D6_FACE_LEAD:
            return None
        faces.append(f['name'])
    return faces[0] if faces and len(set(faces)) == 1 else None


def d6_class(card, h):
    """A hypothesis's class: 'none' for carry / idle / loop, the group's first act for a grouped act (D6_GROUPS)."""
    if h in ('carry', 'idle', 'loop'):
        return 'none'
    for g in D6_GROUPS.get(card, []):
        if h in g:
            return g[0]
    return h


def d6_sighting(card, res):
    """A sighting's (best hypothesis, its class, its lead over the best hypothesis of another class), from its scores."""
    order = sorted(res['hyps'].items(), key=lambda kv: -kv[1])
    best = order[0][0]
    c = d6_class(card, best)
    other = next((x for k, x in order[1:] if d6_class(card, k) != c), -2)
    return best, c, order[0][1] - other


def d6_dominance(d6_all):
    """(video, card, class) where one act class takes at least half of five or more confident decisions of that card in
    that recording. Such a run looks like a bias, not a reading: straightbet's Elsa wins act_nayamu on 9 of 12 confident
    lines of sb_voYBV1xjY, and over the chapter these decisions agree with the くりあ sightings of the same lines on
    7/12 against 356/414 for the others. They do not count as confident."""
    by = collections.defaultdict(collections.Counter)
    for rows in d6_all.values():
        for r in rows:
            for sg in r.get('sightings', []):
                _, c, lead = d6_sighting(r['card'], sg['v'][D6_VARIANT])
                if lead >= D6_LEAD[5 if sg['video'].endswith('_x5') else 1]:
                    by[(sg['video'], r['card'])][c] += 1
    out = set()
    for (video, card), c in by.items():
        n = sum(c.values())
        for act, m in c.items():
            if act != 'none' and n >= 5 and m / n >= 0.5:
                out.add((video, card, act))
    return out


def d6_decision(e, src):
    """A line's motion from motions_d6.json (D6): each sighting's D6_VARIANT decision, where it leads by its speed's
    D6_LEAD; the class all those confident sightings agree on ('none' = carry / idle / loop; a variant group = the act
    of the group scoring best summed over those sightings). Without such agreement ('below lead', 'conflict') the line
    still takes a decision, the one of its sighting leading most (one the dominance filter flags only when it is the
    only one), marked low: on real-client truth those are right on 10/16 (x1) and 10/15 (x5) against 9/16 and 5/15 for
    one moment alone, and the card step's one-frame decision they replace read straightbet's frames at the wrong game
    time (2026-11-18). Returns (class or act, 'confident' / 'low: below lead' / 'low: conflict', the reference
    sighting's own best hypothesis: idle or not for 'none').
    """
    sure, own, total, every = [], None, collections.Counter(), []
    for sg in e['sightings']:
        res = sg['v'][D6_VARIANT]
        best, c, lead = d6_sighting(e['card'], res)
        if (sg['video'], round(sg['t'], 2)) == (src.get('video'), round(src.get('t', -1), 2)):
            own = best
        speed = 5 if sg['video'].endswith('_x5') else 1
        dominated = (sg['video'], e['card'], c) in d6_dominant
        every.append((dominated, -lead, sg['video'], best, c))
        if lead >= D6_LEAD[speed] and not dominated:
            sure.append(c)
            for h, x in res['hyps'].items():
                if d6_class(e['card'], h) == c:
                    total[h] += x
    if not sure or len(set(sure)) > 1:
        how = 'low: below lead' if not sure else 'low: conflict'
        _, _, _, best, c = min(every)
        return ('none' if c == 'none' else best), how, own
    if sure[0] == 'none':
        return 'none', 'confident', own
    return max(sorted(total), key=lambda h: total[h]), 'confident', own


class LineKeys(dict):
    """{(video, t): line}, the first line with that sighting; .all: every line with it (two clip lines can share one,
    4082:114-115)."""
    def __init__(self):
        super().__init__()
        self.all = collections.defaultdict(list)


def line_keys(lines):
    """{(video, t): line} over every sighting: a rebuild may move a line's first sighting to another recording."""
    by_key = LineKeys()
    for x in lines:
        s = x.get('_src') or {}
        for c in s.get('copies') or ([{'video': s.get('video'), 't': s['t']}] if s.get('t') is not None else []):
            k = (c['video'], round(c['t'], 2))
            by_key.setdefault(k, x)
            by_key.all[k].append(x)
    return by_key


def find_line(by_key, e, stats, what):
    k = (e['video'], round(e['t'], 2))
    x = by_key.get(k)
    if x and 'scenario_id' in e and x['scenario_id'] != e['scenario_id']:
        # another line with the same sighting may be the one named (2026-11-29: the order of 4082's two clip lines
        # at 619.5 s changed once hidden lines took ids of their own)
        x = next((y for y in getattr(by_key, 'all', {}).get(k, []) if y['scenario_id'] == e['scenario_id']), x)
    if not x or ('scenario_id' in e and x['scenario_id'] != e['scenario_id']):
        stats[f'{what} not found'] += 1
        print(f'override: no {what}', e.get('section'), e['video'], e['t'], e.get('scenario_id'))
        return None
    return x


def apply_links(lines, entries, stats):
    """Scene links (analysis/overrides/lines.json 'links', 2026-11-19): where a path ends in FINISH because no recording
    carried it on (a 全選択肢 replay reloaded the choice), the line it rejoins; or a false branch to drop. 'to' names the
    target line like the line itself (video, t, scenario_id). Without 'branch', the one branch that ends in FINISH is
    relinked. 'drop' names the target of a branch to remove (a copy of another branch, a tutorial screen read as a
    line). The transitions replaced go to _src.override."""
    by_key = line_keys(lines)
    for e in entries:
        x = find_line(by_key, e, stats, 'link line')
        if not x:
            continue
        was = json.loads(json.dumps(x['branch_list']))
        if e.get('start'):
            # the section starts at this line: the client, the viewer and the local server play from the file's first
            # line (4112: the build put 1040's opener first and hung the real start, 1030's, off it; the server's
            # section start is 1030's opener). Ids and branches stay; only the order moves
            lines.remove(x)
            lines.insert(0, x)
            stats['section start moved'] += 1
            src = x.setdefault('_src', {})
            src.setdefault('override', {})['start'] = True
            src['override']['reason'] = '; '.join(r for r in (src['override'].get('reason'), e['reason']) if r)
            continue
        if e.get('finish'):
            # the path ends here (the section's end, or a route that continues in another section): its one branch
            if len(x['branch_list']) != 1:
                stats['finish: not one branch'] += 1
                print('override: finish needs one branch', e['section'], x['scenario_id'])
                continue
            t = x['branch_list'][0]['transition_list'][0]
            t['next_scenario_id'], t['next_scenario_label'] = x['scenario_id'], 'FINISH'
            stats['finished'] += 1
        elif e.get('drop'):
            y = find_line(by_key, e['drop'], stats, 'dropped target')
            keep = [b for b in x['branch_list'] if (b.get('transition_list') or [{}])[0].get('next_scenario_id') != (y or {}).get('scenario_id')]
            if y and 'branch' in e and len(keep) != len(x['branch_list']) - 1:
                # two branches lead to the target (a copy merged into it, a hidden line put in front of the other one):
                # 'branch' says which of them goes (2026-12-02, 8059:60, 91, 197, 8313:53)
                # (the branch may still name a line the build merged into the target later: it goes by its index)
                b = x['branch_list'][e['branch']]
                keep = [c for c in x['branch_list'] if c is not b]
            if not y or len(keep) != len(x['branch_list']) - 1:
                stats['drop: no such branch'] += 1
                print('override: no branch to drop', e['section'], x['scenario_id'], e['drop'])
                continue
            x['branch_list'] = keep
            stats['branch dropped'] += 1
        else:
            y = find_line(by_key, e['to'], stats, 'link target')
            if not y:
                continue
            if 'branch' in e:
                bs = [x['branch_list'][e['branch']]]
            else:
                bs = [b for b in x['branch_list'] if (b.get('transition_list') or [{}])[0].get('next_scenario_label') == 'FINISH']
            if len(bs) != 1:
                stats['link: no single FINISH branch'] += 1
                print('override: no single FINISH branch', e['section'], x['scenario_id'])
                continue
            t = bs[0]['transition_list'][0]
            t['next_scenario_id'], t['next_scenario_label'] = y['scenario_id'], ''
            stats['linked'] += 1
        src = x.setdefault('_src', {})
        src.setdefault('override', {}).setdefault('was', {})['branch_list'] = was
        src['override']['reason'] = '; '.join(r for r in (src['override'].get('reason'), e['reason']) if r)


def apply_choices(lines, entries, stats):
    """Choices the build missed (analysis/overrides/lines.json 'choices', 2026-11-20): the line becomes a choice with the
    options the recording shows. Each option: 'label' (msg_quote_subject), 'reply' (Subaru's line, msg_quote), 'to'
    (its first line, named like the line itself), 'gain' (gain_points, default none). 'route': a route choice (分岐発生:
    setjunction in command slot 2). 'taken': the option the first recording took. The old branches go to
    _src.override.was, and the line gets a choice record as minor_choices.py writes one."""
    by_key = line_keys(lines)
    for e in entries:
        x = find_line(by_key, e, stats, 'choice line')
        if not x:
            continue
        targets = [find_line(by_key, o['to'], stats, 'choice target') for o in e['options']]
        if not all(targets):
            continue
        was = json.loads(json.dumps(x['branch_list']))
        x['branch_list'] = [{'uniq_id': 0, 'branch_id': 0, 'gain_points': list(o.get('gain') or [0, 0, 0, 0]),
                             'quote_voice': '', 'type': 0, 'msg_quote': o['reply'], 'msg_quote_subject': o['label'],
                             'transition_list': [{'uniq_id': x['scenario_id'], 'transition_id': 1,
                                                  'next_scenario_id': y['scenario_id'], 'next_section_id': 0,
                                                  'next_scene_id': 0, 'next_scenario_label': ''}]}
                            for o, y in zip(e['options'], targets)]
        src = x.setdefault('_src', {})
        old_cmd = list(x['command'])
        if e.get('route') and not x['command'][2]:
            x['command'][2] = 'setjunction'
        if len(e['options']) == 1 and not e['options'][0].get('label'):
            src.pop('choice', None)
        else:
            # 'shown' (when the options came up, read by minor_choices.py) stays when the build already made the line a choice
            src['choice'] = {'labels': [o['label'] for o in e['options']], 'taken': e.get('taken', 0),
                             'replies': [o['reply'] for o in e['options']],
                             'shown': (src.get('choice') or {}).get('shown'), 'route': bool(e.get('route')),
                             'next': [y['scenario_id'] for y in targets],
                             'faces': [face_from_gain(b['gain_points']) for b in x['branch_list'][:2]]}
            if any('key' in o for o in e['options']):
                # an option the recording shows locked (ic_lock, 開放条件が未達成です): its AdventureScenarioBranchCondition id,
                # read by the viewer's progression (build_data.py progression: locks)
                src['choice']['keys'] = [o.get('key') for o in e['options']]
        ov = src.setdefault('override', {})
        ov.setdefault('was', {}).update({'branch_list': was, **({'command': old_cmd} if old_cmd != x['command'] else {})})
        ov['reason'] = '; '.join(r for r in (ov.get('reason'), e['reason']) if r)
        stats['choice made'] += 1


def apply_gains(lines, entries, stats):
    """Choice rewards read off the recording's popups ('gains' overrides, 2026-12-01). The points bar cannot show a loss on
    a stat that is at 0, and a phone capture's bar also carries the recorder's memory crystal, so a gain worked out from
    the bar can be wrong where the popup under the bar is not (chapter 5: 25 of 103 options). {"section", "scenario_id",
    "video", "t" (the choice line), "gains": {"<option index>": [知識, 勇気, ノリ, 魅力]}, "reason"}. After the choices,
    which carry their own gain."""
    by_key = line_keys(lines)
    for e in entries:
        x = find_line(by_key, e, stats, 'gain line')
        if not x:
            continue
        src = x.setdefault('_src', {})
        for k, g in e['gains'].items():
            if int(k) >= len(x['branch_list']):
                stats['gain: no such option'] += 1
                print('override: no such option', e['section'], x['scenario_id'], k)
                continue
            b = x['branch_list'][int(k)]
            if b['gain_points'] == g:
                continue
            ov = src.setdefault('override', {})
            ov.setdefault('was', {}).setdefault('gain_points', {})[k] = b['gain_points']
            ov['reason'] = '; '.join(r for r in (ov.get('reason'), e['reason']) if r)
            b['gain_points'] = list(g)
            stats['gain set'] += 1
        if src.get('choice'):
            src['choice']['faces'] = [face_from_gain(b['gain_points']) for b in x['branch_list'][:2]]


def apply_scene_tags(lines, entries, stats):
    """Scene tags (analysis/overrides/lines.json 'scene_tags', 2026-11-22): lines the build put in the wrong scene (_src.scene),
    where the recording's scene card was not read. 'from' names the first line, 'until' the last (both like the line
    itself); every line reachable from 'from' up to 'until' gets 'scene'. The scene decides the route a section is cleared
    on (the viewer's progression) and which options a choice key locks. The old tag goes to _src.override.was."""
    by_key = line_keys(lines)
    by_id = {x['scenario_id']: x for x in lines}
    for e in entries:
        a = find_line(by_key, e['from'], stats, 'scene tag start')
        b = find_line(by_key, e.get('until') or e['from'], stats, 'scene tag end')
        if not a or not b:
            continue
        todo, seen = [a['scenario_id']], set()
        while todo:
            i = todo.pop()
            if i in seen or i not in by_id:
                continue
            seen.add(i)
            if i == b['scenario_id']:
                continue
            todo += [t['next_scenario_id'] for br in by_id[i]['branch_list'] for t in br.get('transition_list') or []
                     if t.get('next_scenario_label') != 'FINISH']
        if b['scenario_id'] not in seen:
            stats['scene tag: end not reached'] += 1
            print('override: scene tag end not reached from start', e['section'], a['scenario_id'], b['scenario_id'])
            continue
        for i in sorted(seen):
            src = by_id[i].setdefault('_src', {})
            if src.get('scene') == e['scene']:
                continue
            ov = src.setdefault('override', {})
            ov.setdefault('was', {})['scene'] = src.get('scene')
            ov['reason'] = '; '.join(r for r in (ov.get('reason'), e['reason']) if r)
            src['scene'] = e['scene']
            stats['scene tagged'] += 1


CARRY = ('voice', 'bg_music', 'se')        # what a removed line hands on to its successor when that one has none


def insert_first(lines, e, sec_id, stats):
    """An 'insert' entry with "before": a line put ahead of the section's first line (apply_inserts)."""
    y = find_line(line_keys(lines), e['before'], stats, 'insert anchor')
    if not y:
        return
    if lines.index(y) != 0:
        stats['insert: before a line that is not the first'] += 1
        print('override: insert before', y['scenario_id'], 'on', e['section'], ': not the first line')
        return
    used = {x['scenario_id'] for x in lines}
    nid = max(used) + 1
    L = e['line']
    new = json.loads(json.dumps({k: v for k, v in y.items() if k != '_src'}))
    new.update(scenario_id=nid, uniq_id=sec_id * 100000000 + 10000 + nid, msg_character=L.get('msg_character', ''),
               msg_text=L.get('msg_text', ''), character=L.get('character', ''), motion=L.get('motion', ''),
               voice=L.get('voice', ''), video=L.get('clip', ''), bg_music='', se='', command=['', '', ''],
               talk_chara=L.get('talk_chara', '0'))
    if 'bg_picture' in L:
        new['bg_picture'] = L['bg_picture']
    br = json.loads(json.dumps(y['branch_list'][0]))
    br.update(branch_id=0, gain_points=[0, 0, 0, 0], quote_voice='', type=0, msg_quote='', msg_quote_subject='')
    br['transition_list'] = [dict(t, next_scenario_id=y['scenario_id'], next_section_id=0, next_scene_id=0,
                                  next_scenario_label='') for t in (br.get('transition_list') or [])[:1]]
    new['branch_list'] = [br]
    new['_src'] = {'video': L['video'], 't': L['t'], 'scene': L.get('scene', (y.get('_src') or {}).get('scene')),
                   'override': {'inserted': e['reason'], 'before': y['scenario_id']}}
    if L.get('clip'):
        new['_src']['kind'] = 'movie'
    lines.insert(0, new)
    stats['line inserted'] += 1


def apply_inserts(lines, entries, sec_id, stats):
    """Lines the build lost, put back by hand ('insert' overrides, 2026-11-23): a line the OCR read in a recording that
    no published line holds (a junk row put the reading under assemble.good_unit's Japanese share; 8 units in all the
    recordings, so a rule and a rebuild are not worth it). {"section", "after": {scenario_id, video, t}, "branch": i
    (optional, default 0), "line": {"video", "t", "msg_character", "msg_text", "character", "bg_picture", "voice",
    "motion", "talk_chara" (optional)}, "reason"}. The new line takes the next free scenario id and sits on the after
    line's branch i: that branch now leads to it, and it leads where the branch led. Its scene is the after line's;
    music, sound and commands are empty (the music plays on). Entries apply in order, so a second insert can name the
    first as its after line (by the first's sighting). "to" (optional): the line the new one leads to instead. Applied
    after the choices, before the links.

    "before" in place of "after" (2026-12-02): the new line opens the section, ahead of the line named (the section's
    first): it goes first in the file, where the player starts, and leads to that line. Its scene is "line.scene" (else
    the named line's), and "line.clip" makes it a clip line (video, no text: 1001's anime opening, scene 20, which the
    build had no reading for)."""
    for e in entries:
        if e.get('before'):
            insert_first(lines, e, sec_id, stats)
            continue
        x = find_line(line_keys(lines), e['after'], stats, 'insert anchor')
        if not x:
            continue
        b = e.get('branch', 0)
        if b >= len(x['branch_list']):
            stats['insert: no such branch'] += 1
            print('override: insert, no branch', b, 'on', e['section'], x['scenario_id'])
            continue
        new = json.loads(json.dumps({k: v for k, v in x.items() if k != '_src'}))
        used = {y['scenario_id'] for y in lines}
        if e.get('id') is not None:
            # (2026-11-29) a hidden line's id comes from its sighting (hidden_inserts), so adding a line elsewhere does
            # not move it; the next free id from there if taken
            nid = e['id']
            while nid in used:
                nid += 1
        else:
            nid = max(used) + 1
        L = e['line']
        new.update(scenario_id=nid, uniq_id=sec_id * 100000000 + 10000 + nid, msg_character=L.get('msg_character', ''),
                   msg_text=L.get('msg_text', ''), character=L.get('character', ''), motion=L.get('motion', ''),
                   voice=L.get('voice', ''), video=L.get('clip', ''), bg_music='', se='', command=['', '', ''],
                   talk_chara=L.get('talk_chara', '1' if L.get('character') and L.get('msg_character') else '0'))
        if 'bg_picture' in L:
            new['bg_picture'] = L['bg_picture']
        old = json.loads(json.dumps(x['branch_list'][b]))
        br = json.loads(json.dumps(old))
        br.update(branch_id=0, gain_points=[0, 0, 0, 0], quote_voice='', type=0, msg_quote='', msg_quote_subject='')
        if e.get('to'):
            # (2026-11-29) the line the new one leads to, where it is not the branch's old target: the after line ended
            # in FINISH (a reading the build had merged into an earlier copy, which a 'links' entry could not name by
            # its sighting: that sighting is the copy's)
            y = find_line(line_keys(lines), e['to'], stats, 'insert target')
            if not y:
                continue
            for t in br.get('transition_list') or []:
                t.update(next_scenario_id=y['scenario_id'], next_section_id=0, next_scene_id=0, next_scenario_label='')
        else:
            for t in br.get('transition_list') or []:
                if t.get('next_scenario_label') == 'FINISH':
                    t['next_scenario_id'] = nid
        new['branch_list'] = [br]
        for t in x['branch_list'][b].get('transition_list') or []:
            t.update(next_scenario_id=nid, next_section_id=0, next_scene_id=0, next_scenario_label='')
        ch = (x.get('_src') or {}).get('choice')
        if ch and ch.get('next') and b < len(ch['next']):
            ch['next'][b] = nid
        new['_src'] = {'video': L['video'], 't': L['t'], 'scene': (x.get('_src') or {}).get('scene'),
                       'override': {'inserted': e['reason'], 'after': x['scenario_id'], 'branch': b}}
        if L.get('clip'):
            new['_src']['kind'] = 'movie'
        if L.get('character') or (L.get('character') == '' and str(new.get('bg_picture') or '').startswith('adv_still_')):
            new['_src']['shown'] = 'override'
        lines.append(new)
        stats['line inserted'] += 1


HIDDEN_ID_BASE, HIDDEN_ID_SPAN = 10000, 80000


def hidden_inserts(lines, entries, stats, passing=()):
    """The bubbles no line held (find_line_gaps.py -> read_hidden_lines.py -> archive/detect/hidden_lines.json, 2026-11-29),
    as insert entries: each goes between the two lines it was seen between, in the order the recording shows them, when
    the first's branch leads straight to the second, or through inserted lines only (each reading then after the last
    of those the recording shows before it). Only entries whose text the comparator verified (apply). `passing`: ids of
    half-typed lines the removals take out later, which a path may run through too (5114:147 -> 148 -> 149)."""
    by_key = line_keys(lines)
    groups = collections.defaultdict(list)
    for e in entries:
        if e.get('apply'):
            groups[(e['after']['video'], e['after']['t'], e['before']['t'])].append(e)
    out, done = [], set()
    # one recording per pair of neighbours: two recordings of the same play show the same bubble, and both inserted on
    # A's branch would leave the first unreachable (1010:100-101, 2026-11-29). The one that saw the most is taken.
    for _, es in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        es.sort(key=lambda e: e['start'])
        a = find_line(by_key, es[0]['after'], stats, 'hidden line anchor')
        b = find_line(by_key, es[0]['before'], stats, 'hidden line target')
        if not a or not b:
            continue
        if (a['scenario_id'], b['scenario_id']) in done:
            stats['hidden line: seen in another recording too'] += len(es)
            continue
        done.add((a['scenario_id'], b['scenario_id']))
        succ = lambda x: [t.get('next_scenario_id') for y in x['branch_list'] for t in (y.get('transition_list') or [])[:1]
                          if not t.get('next_scenario_label')]
        nxt = set(succ(a))
        if b['scenario_id'] not in nxt:
            # B's sighting may be shared (two clip lines on one moment, 4082:114-115): the one A leads to
            b = next((y for y in by_key.all.get((es[0]['before']['video'], round(es[0]['before']['t'], 2)), [])
                      if y['scenario_id'] in nxt), b)
        # lines inserted between A and B since the gap was found (find_line_gaps.py leaves inserted lines out, so its gap
        # spans them: 4012:167-168 holds the hand insert 515, with a bubble either side, 2026-11-30): the path A -> B
        # through them, and each reading goes after the last of them that the recording shows before it
        by_id = {x['scenario_id']: x for x in lines}
        path = [a]
        while b['scenario_id'] not in succ(path[-1]):
            n = succ(path[-1])
            y = by_id.get(n[0]) if len(n) == 1 else None
            if not y or y in path or not (((y.get('_src') or {}).get('override') or {}).get('inserted')
                                          or y['scenario_id'] in passing):
                path = None
                break
            path.append(y)
        if path is None:
            stats['hidden line: neighbours not adjacent'] += 1
            continue
        path.append(b)
        video = es[0]['after']['video']

        def seen_at(x):
            s = x.get('_src') or {}
            ts = [c['t'] for c in s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}]
                  if c.get('video') == video and c.get('t') is not None]
            return ts[0] if ts else None
        prev, k_prev = None, None
        for e in es:
            k = max(i for i in range(len(path) - 1) if i == 0 or (seen_at(path[i]) is not None and seen_at(path[i]) <= e['start']))
            anchor, target = path[k], path[k + 1]
            if k != k_prev:
                prev = dict(scenario_id=anchor['scenario_id'], video=video,
                            t=es[0]['after']['t'] if k == 0 else seen_at(anchor))
                br = next((i for i, x in enumerate(anchor['branch_list']) for t in (x.get('transition_list') or [])[:1]
                           if t.get('next_scenario_id') == target['scenario_id'] and not t.get('next_scenario_label')), 0)
                first = True
            k_prev = k
            # a stable id: from the sighting, above every id the build or a hand insert gives (HIDDEN_ID_BASE), so a
            # line read later elsewhere in the section does not renumber this one (2026-11-29: 45 lines read in a
            # second pass shifted 114 ids, and the voice overrides naming them missed)
            hid = HIDDEN_ID_BASE + zlib.crc32(f"{e['after']['video']}|{e['start']}".encode()) % HIDDEN_ID_SPAN
            to_v, to_t = (e['before']['video'], e['before']['t']) if target is b else (video, seen_at(target))
            if to_t is None:            # a half-typed line on the path that only another recording shows
                to_v, to_t = target['_src']['video'], target['_src']['t']
            out.append(dict(section=e['section'], after=prev, branch=br if first else 0, id=hid,
                            to=dict(scenario_id=target['scenario_id'], video=to_v, t=to_t),
                            line=dict(video=e['after']['video'], t=e['start'], msg_character=e['speaker'], msg_text=e['text'],
                                      character=e['cast']),
                            reason=f"hidden line (find_line_gaps.py, read_hidden_lines.py {e['status']}): "
                                   f"{'a reading unit' if e.get('unit') else 'a bubble'} at {e['start']}-{e['end']} s that "
                                   f"no line held"))
            prev, first = dict(video=e['after']['video'], t=e['start']), False
            stats['hidden line inserted'] += 1
    return out


def apply_removals(lines, entries, stats):
    """Lines to take out (analysis/overrides/lines.json 'remove', 2026-11-20): a half-typed reading of the next line that
    the build kept as a line of its own (docs/notes/override-review.md). The line goes from the file; every transition to
    it continues at its one successor; its voice, music and sound effect and its non-empty command slots go to the
    successor where that has none. The successor's _src.override.removed keeps the line. Returns the lines left."""
    by_key = line_keys(lines)
    gone, fold = {}, set()
    for e in entries:
        if e.get('video') is None:
            # a line no recording names (restored from the server data) that the recording shows is not there (2026-11-29,
            # find_line_gaps.py: the server repeats a dash line the screen shows once): by scenario_id and text
            x = next((y for y in lines if y['scenario_id'] == e['scenario_id'] and y['msg_text'] == e['text']), None)
            if not x:
                stats['removed line not found'] += 1
                print('override: no removed line', e.get('section'), e['scenario_id'], repr(e['text']))
        else:
            x = find_line(by_key, e, stats, 'removed line')
        if not x:
            continue
        nxt = [(b.get('transition_list') or [{}])[0].get('next_scenario_id') for b in x['branch_list']]
        # one successor; a replay copy of a choice whose options both lead to one line counts (3041:141, 2026-11-23)
        y = next((z for z in lines if z['scenario_id'] == nxt[0]), None) if len(set(nxt)) == 1 else None
        if e.get('into'):          # a partly typed line whose own path does not go on to the full one (detect_partial.py)
            y = find_line(by_key, e['into'], stats, 'full line')
        if not y or y is x or (x.get('is_root') and not e.get('allow_root')):
            stats['remove: not one successor'] += 1
            print('override: cannot remove', e['section'], x['scenario_id'], '(a root, or not exactly one successor)')
            continue
        if x.get('is_root') and e.get('allow_root'):
            y['is_root'] = 1
        gone[x['scenario_id']] = (x, y, e['reason'])
        if e.get('partial'):
            fold.add(x['scenario_id'])
    for i, (x, y, reason) in gone.items():
        while y['scenario_id'] in gone:            # two removed in a row: the first continues past the second
            y = gone[y['scenario_id']][1]
        moved = {}
        for k in CARRY:
            if x.get(k) and not y.get(k):
                y[k] = moved[k] = x[k]
        for s, c in enumerate(x.get('command') or []):
            # a junction belongs to its choice line: a removed replay copy of a choice keeps it off the reply after it
            # (2026-11-22: 1019:68 and 1029:110 had taken the copy's setjunction)
            if c and not y['command'][s] and c != 'setjunction':
                y['command'][s] = c
                moved[f'command[{s}]'] = c
        for z in lines:
            rewired = False
            for b in z['branch_list']:
                for t in b.get('transition_list') or []:
                    if t.get('next_scenario_id') == i and not t.get('next_scenario_label'):
                        t['next_scenario_id'] = y['scenario_id']
                        rewired = True
            if i in fold and rewired:       # a fork between a half line and the full one is no fork any more
                seen, kept = set(), []
                for b in z['branch_list']:
                    k = tuple((t.get('next_scenario_id'), t.get('next_scenario_label')) for t in b.get('transition_list') or [])
                    if b.get('msg_quote_subject') or k not in seen:
                        kept.append(b)
                    seen.add(k)
                z['branch_list'] = kept
            ch = (z.get('_src') or {}).get('choice')
            if ch and ch.get('next'):
                ch['next'] = [y['scenario_id'] if n == i else n for n in ch['next']]
        ov = y.setdefault('_src', {}).setdefault('override', {})
        rem_entry = {'scenario_id': i, 'msg_text': x['msg_text'], 'video': x['_src'].get('video'),
                     't': x['_src'].get('t'), 'moved': moved, 'reason': reason}
        was_br = ((x['_src'].get('override') or {}).get('was') or {}).get('branch_list')
        if was_br:
            rem_entry['was_branch_list'] = was_br
        ov.setdefault('removed', []).append(rem_entry)
        stats['line removed'] += 1
    return [x for x in lines if x['scenario_id'] not in gone]


def apply_voice_offsets(lines, entries, stats):
    """Apply deterministic advs_ voice realignments & adjacent-dup clears from archive/detect/voice_offsets.json."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            stats['voice_offset: not found'] += 1
            continue
        old = x.get('voice') or ''
        new = e.get('voice') or ''
        if old != new:
            x['voice'] = new
            stats[f"voice_offset: {e.get('reason', 'set')}"] += 1


def apply_missing_wipes(lines, entries, stats):
    """Apply verified missing black wipeout/wipein transitions from archive/detect/missing_wipes.json."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            stats['missing_wipe: not found'] += 1
            continue
        cmds = x.setdefault('command', ['', '', ''])
        if any('wipe' in (c or '') for c in cmds[:2]):
            continue
        src = x.setdefault('_src', {})
        src.setdefault('data_command', list(cmds))
        join_command(cmds, 0, e['wipeout'])
        join_command(cmds, 1, e['wipein'])
        src.setdefault('commands', []).append({
            'slot': 0, 'command': e['wipeout'], 'class': 'wipe_audit',
            'source': 'archive/detect/missing_wipes.json',
        })
        src['commands'].append({
            'slot': 1, 'command': e['wipein'], 'class': 'wipe_audit',
            'source': 'archive/detect/missing_wipes.json',
        })
        stats[f"missing_wipe:{e['wipeout']}"] += 1


def apply_visual_audit_chars(lines, entries, strong, strong_motion, stats):
    """Apply visually verified character overrides before apply_matchers so states.json scores their motions."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        s = e.get('set') or {}
        if 'character' not in s and 'motion' not in s:
            continue
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            continue
        src = x.setdefault('_src', {})
        key = f"{src.get('video')}|{src.get('t')}"
        if 'character' in s:
            v = s['character']
            if x.get('character') != v:
                src.setdefault('data_character', x.get('character'))
                x['character'] = v
                stats['visual_audit:character'] += 1
            strong.add(key)
            if not v:
                x['motion'] = ''
                x['talk_chara'] = ''
            elif '\n' in v:
                x['motion'] = ''
                x['talk_chara'] = '\n'.join(['1'] * len(v.split('\n'))) if x.get('msg_character') else ''
        if 'motion' in s:
            v = s['motion']
            if x.get('motion') != v:
                src.setdefault('data_motion', x.get('motion'))
                x['motion'] = v
                stats['visual_audit:motion'] += 1
            strong_motion.add(key)


def apply_visual_audit(lines, entries, stats):
    """Apply visually verified character, BG/CG, and tint fixes from archive/detect/visual_audit_fixes.json."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            stats['visual_audit: not found'] += 1
            continue
        s = e.get('set') or {}
        for k, v in s.items():
            if x.get(k) != v:
                x.setdefault('_src', {}).setdefault(f'data_{k}', x.get(k))
                x[k] = v
                stats[f'visual_audit:{k}'] += 1
        if 'character' in s:
            if not s['character']:
                x['motion'] = ''
                x['talk_chara'] = ''
            elif '\n' in s['character']:
                x['motion'] = ''
                x['talk_chara'] = '\n'.join(['1'] * len(s['character'].split('\n'))) if x.get('msg_character') else ''
        if e.get('profileset'):
            cmds = x.setdefault('command', ['', '', ''])
            prof_cmd = f"profileset,{e['profileset']}"
            if prof_cmd not in (cmds[0] or ''):
                # Strip conflicting profileset in slot 0
                toks = [t for t in cell_tokens(cmds[0]) if not t.startswith('profileset,')]
                cmds[0] = '<br>'.join([prof_cmd] + toks)
                stats[f"visual_audit:{prof_cmd}"] += 1
        if e.get('playfx'):
            cmds = x.setdefault('command', ['', '', ''])
            fx_slot = int(e.get('slot', 1))
            fx_cmd = f"playfx,{e['playfx']}"
            if fx_cmd not in (cmds[fx_slot] or ''):
                src = x.setdefault('_src', {})
                src.setdefault('data_command', list(cmds))
                join_command(cmds, fx_slot, fx_cmd)
                stats[f"visual_audit:{fx_cmd}"] += 1
        if e.get('branch'):
            bl = x.get('branch_list') or []
            for bi_str, fields in e['branch'].items():
                bi = int(bi_str)
                if 0 <= bi < len(bl):
                    for bk, bv in fields.items():
                        if bl[bi].get(bk) != bv:
                            x.setdefault('_src', {}).setdefault('data_branch', {})[f'{bi}.{bk}'] = bl[bi].get(bk)
                            bl[bi][bk] = bv
                            stats[f'visual_audit:branch.{bk}'] += 1
        if e.get('playfxstate'):
            cmds = x.setdefault('command', ['', '', ''])
            fx_slot = int(e.get('slot', 1))
            fx_cmd = f"playfxstate,{e['playfxstate']}"
            if fx_cmd not in (cmds[fx_slot] or ''):
                src = x.setdefault('_src', {})
                src.setdefault('data_command', list(cmds))
                join_command(cmds, fx_slot, fx_cmd)
                stats[f"visual_audit:{fx_cmd}"] += 1


def apply_visual_audit_post(lines, entries, stats):
    """Apply post-motion visual audit fixes (set_motion / append_motion) after match_motions()."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        sm = e.get('set_motion')
        am = e.get('append_motion')
        if sm is None and not am:
            continue
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            continue
        if sm is not None and x.get('motion') != sm:
            x.setdefault('_src', {}).setdefault('data_motion', x.get('motion'))
            x['motion'] = sm
            stats['visual_audit:set_motion'] += 1
        if am:
            cur = (x.get('motion') or '').strip()
            parts = [p.strip() for p in cur.split(',') if p.strip()]
            if am not in parts:
                parts.append(am)
                x['motion'] = ','.join(parts)
                stats[f'visual_audit:append_motion:{am}'] += 1


def apply_sfx_audit(lines, entries, stats):
    """Apply verified missing transient SFX from archive/detect/sfx_audit_fixes.json."""
    if not entries:
        return
    by_sid = {x['scenario_id']: x for x in lines}
    by_key = line_keys(lines)
    for e in entries:
        x = by_sid.get(e.get('scenario_id'))
        if x is None and e.get('video') is not None:
            x = by_key.get(f"{e['video']}|{e['t']}")
        if x is None:
            stats['sfx_audit: not found'] += 1
            continue
        eff = e['se']
        cmds = x.setdefault('command', ['', '', ''])
        if (x.get('se') or '').strip() == eff or f'se,{eff}' in (cmds[2] or ''):
            continue
        if e.get('slot') == 'se' and not (x.get('se') or '').strip():
            x.setdefault('_src', {}).setdefault('data_se', x.get('se') or '')
            x['se'] = eff
            stats['sfx_audit:se'] += 1
        else:
            wait_ms = int(e.get('wait_ms', 500))
            toks = cell_tokens(cmds[2])
            lead = int(toks[0].split(',')[1]) if toks and toks[0].startswith('wait,') else 0
            if lead and wait_ms <= lead + 500:
                toks = toks[:1] + [f'se,{eff}'] + toks[1:]
            else:
                rem = max(200, wait_ms - lead)
                toks = toks + [f'wait,{rem}', f'se,{eff}']
            x.setdefault('_src', {}).setdefault('data_command', list(cmds))
            cmds[2] = '<br>'.join(toks)
            stats['sfx_audit:slot2'] += 1


TEXT_WATERMARK_RE = re.compile(r'\n2020年I[ト八][「！][^\n]*$')


def apply_text_polish(lines, stats):
    """High-confidence OCR punctuation & watermark cleanup across msg_text."""
    for x in lines:
        t = x.get('msg_text') or ''
        if not t:
            continue
        t2 = t
        if '2020年I' in t2:
            t2 = TEXT_WATERMARK_RE.sub('', t2)
        if '~' in t2:
            t2 = t2.replace('~', '〜')
        if '!' in t2 or '?' in t2:
            t2 = t2.replace('!', '！').replace('?', '？')
        if t2 != t:
            x['msg_text'] = t2
            stats['text polish'] += 1


def apply_monster_panels(lines, overlay, name, stats):
    """Dark jagged monster speech bubble (adv_tell_monster / adv_tell_monster_illiustration) from monster_panels.json."""
    if not overlay:
        return
    entries = [e for e in overlay.values() if e.get('section') == name]
    if not entries:
        return
    by_key = line_keys(lines)
    by_id = {x['scenario_id']: x for x in lines}
    for e in entries:
        x = find_line(by_key, e, stats, 'monster panel') or by_id.get(e.get('scenario_id'))
        if x and x.get('msg_character'):
            x.setdefault('_src', {})['panel'] = e.get('panel', 'monster')
            stats['monster panel'] += 1


def apply_line_overrides(lines, entries, stats):
    """Hand corrections (analysis/overrides/lines.json 'lines'), applied last. Each names a line by its sighting (video, t)
    and checks its scenario_id; 'set' gives published fields. The value it replaced is kept in _src.override. A character
    set without a motion takes the line's motion over to the new model (motion_for)."""
    by_key = line_keys(lines)
    for e in entries:
        if e.get('video') is None:
            # a line no recording sighting names (a dash-only bubble restored from the server data, 2026-11-26): its
            # scenario_id, checked against the line's text (ids move when a rebuild finds or merges a line)
            x = next((y for y in lines if y['scenario_id'] == e['scenario_id'] and y['msg_text'] == e['text']), None)
            if not x:
                stats['line not found'] += 1
                print('override: no line', e.get('section'), e['scenario_id'], repr(e['text']))
        else:
            x = find_line(by_key, e, stats, 'line')
        if not x:
            continue
        src = x.setdefault('_src', {})
        old = {}
        for k, v in e['set'].items():
            if x.get(k) != v:
                old[k] = x.get(k)
                x[k] = v
                stats[f'set {k}'] += 1
        if 'character' in e['set']:
            src['shown'] = 'override'       # the cast is what the frames show: the viewer draws every entry, as the client
        if 'character' in old and 'motion' not in e['set'] and x.get('motion'):
            cast, motions = x['character'].split(NL), x['motion'].split(NL)
            moved = NL.join(motion_for(c.strip(), m) if c.strip() and m.strip() else m for c, m in zip(cast, motions + [''] * len(cast)))
            if moved.strip() != x['motion'].strip():
                old['motion'], x['motion'] = x['motion'], moved
        if old:
            ov = src.setdefault('override', {})
            ov.setdefault('was', {}).update(old)
            ov['reason'] = '; '.join(r for r in (ov.get('reason'), e['reason']) if r)


def main():
    global ANN, DETECT
    scenario, scratch = os.path.join(ARCHIVE, 'scenario'), False
    args = sys.argv[1:]
    source = BUILD
    for flag in ('--ann', '--scenario', '--detect', '--from'):
        if flag in args:
            i = args.index(flag)
            if flag == '--ann':
                ANN = args[i + 1]
            elif flag == '--detect':
                DETECT = args[i + 1]
            elif flag == '--from':
                source = args[i + 1]
            else:
                scenario = args[i + 1]
            scratch = True
    os.makedirs(scenario, exist_ok=True)
    os.makedirs(ANN, exist_ok=True)
    bg, cards, points, music = load('bg.json'), load('cards.json'), load('points.json'), load('bgm_music.json')
    d6_all = load('motions_d6.json') or {}
    D6_GROUPS.update(load('motion_groups.json') or {})
    d6 = {(sg['video'], round(sg['t'], 2)): r for v in d6_all.values() for r in v for sg in r.get('sightings', [])}
    d6_dominant.update(d6_dominance(d6_all))
    d6_stats = collections.Counter()
    wiki = (json.load(open(os.path.join(DETECT, 'choices_wiki.json'), encoding='utf-8')) if os.path.exists(os.path.join(DETECT, 'choices_wiki.json')) else {'entries': {}})['entries']
    wiki_by_section = collections.defaultdict(dict)
    for k, e in wiki.items():
        wiki_by_section['ch%03d_s%d.json' % (e['section'] // 1000, e['section'])][k] = e     # 1001 -> ch001, 2011 -> ch002
    wiki_stats = collections.Counter()
    sfx = load('sfx_hits.json')
    res_sfx = load('sfx_residual_hits.json')
    voice_cues = load('voice_cues.json') or {}
    voice_grunts = (load('voice_grunts.json') or {}).get('placed', [])
    voice_gaps = (load('voice_gaps.json') or {}).get('placed', [])
    voice_offsets = (load('voice_offsets.json') or {}).get('sections', {})
    voice_audit_fixes = (load('voice_audit_fixes.json') or {}).get('sections', {})
    missing_wipes = (load('missing_wipes.json') or {}).get('sections', {})
    visual_audit_fixes = (load('visual_audit_fixes.json') or {}).get('sections', {})
    sfx_audit_fixes = (load('sfx_audit_fixes.json') or {}).get('sections', {})
    voice_stats = collections.Counter()
    text_fix =(load('text_fix.json') or {}).get('lines', {})
    text_qwen = (load('text_qwen.json') or {}).get('lines', {})          # the flagged lines a model read and the comparator passed
    choice_text = (load('choice_text.json') or {}).get('lines', {})
    text_stats = collections.Counter()
    thought = (load('thought_brackets.json') or {}).get('lines', {})
    cmd_overlay = (load('commands.json') or {}).get('lines', {})
    tint_overlay = (load('tint.json') or {}).get('lines', {})
    white_fog_overlay = (load('white_fog.json') or {}).get('lines', {})
    vfx_se_overlay = (load('vfx_se_linked.json') or {}).get('lines', {})
    monster_panels = (load('monster_panels.json') or {}).get('lines', {})
    waits_overlay = (load('slot2_waits.json') or {}).get('lines', {})
    fog = (load('fog.json') or {}).get('lines', {})
    cmd_stats = collections.Counter()
    speaker_fam = speaker_families(cards, source)
    tagged = tagged_speakers()
    groups = outfit_groups(cards)
    # locked chapters vote with the groups frozen at their lock (2026-11-23): the groups are measured over every chapter's
    # cards, so chapter 4's merge flipped Anastasia's outfit in 1013, 3048 and 3212. GROUPS_LOCKED holds them;
    # --refreeze-groups rewrites it from today's cards (then --relock, after the diff)
    if '--refreeze-groups' in args or not os.path.exists(GROUPS_LOCKED):
        json.dump({'_doc': 'apply_detections.py: outfit groups the locked chapters vote with (frozen at the lock)',
                   'groups': sorted(sorted(g) for g in set(groups.values()))},
                  open(GROUPS_LOCKED, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    groups_locked = {o: frozenset(g) for g in json.load(open(GROUPS_LOCKED, encoding='utf-8'))['groups'] for o in g}
    settled = (load('empty_settled.json') or {}).get('lines', {})
    outfit_stats = collections.Counter()
    shown_stats = collections.Counter()
    # hand corrections (analysis/overrides/lines.json): a scene's outfit for a family, and published fields of single lines
    ovr = json.load(open(OVERRIDES, encoding='utf-8')) if os.path.exists(OVERRIDES) else {}
    scene_forced = collections.defaultdict(dict)
    for e in ovr.get('scenes', []):
        scene_forced[e['section']][(e['scene'], e['family'])] = e['outfit']
    swaps = ovr.get('outfit_swaps', [])     # a model the cards confuse with another across a run of sections
    line_ovr, link_ovr = collections.defaultdict(list), collections.defaultdict(list)
    for e in ovr.get('lines', []):
        line_ovr[e['section']].append(e)
    for e in ovr.get('links', []):
        link_ovr[e['section']].append(e)
    remove_ovr = collections.defaultdict(list)
    for e in ovr.get('remove', []):
        remove_ovr[e['section']].append(e)
    choice_ovr = collections.defaultdict(list)
    for e in ovr.get('choices', []):
        choice_ovr[e['section']].append(e)
    gain_ovr = collections.defaultdict(list)
    for e in ovr.get('gains', []):
        gain_ovr[e['section']].append(e)
    scene_tag_ovr = collections.defaultdict(list)
    for e in ovr.get('scene_tags', []):
        scene_tag_ovr[e['section']].append(e)
    insert_ovr = collections.defaultdict(list)
    for e in ovr.get('insert', []):
        insert_ovr[e['section']].append(e)
    # lines that are another line caught while it typed (detect_partial.py): taken out as a `remove` entry would
    for e in (load('partial_typed.json') or {}).get('lines', {}).values():
        remove_ovr[e['section']].append(dict(e, partial=True, reason=f"partly typed (detect_partial.py): the full line is {e['to']}"))
    hidden_by = collections.defaultdict(list)
    for e in (load('hidden_lines.json') or {}).get('lines', {}).values():
        hidden_by[e['section']].append(e)
    tags_by, states_by, match_stats = collections.defaultdict(dict), collections.defaultdict(dict), collections.Counter()
    for f, to in (('card_tags.json', tags_by), ('states.json', states_by)):
        for k, e in (load(f) or {}).get('lines', {}).items():
            to[e['section']][k] = e
    ovr_stats = collections.Counter()
    if load('placement.json') and not scratch:
        os.makedirs(LIVE2D, exist_ok=True)
        shutil.copy2(os.path.join(ARCHIVE, 'detect', 'placement.json'), os.path.join(LIVE2D, 'placement.json'))
    pending = []        # (annotated path, text, published path, text), written after the lock check
    if source and os.path.isdir(source):
        for vp in sorted(glob.glob(os.path.join(source, 'ch*_s*.videos.json'))):
            vname = os.path.basename(vp)
            with open(vp, 'rb') as vf:
                vdata = vf.read()
            for dst_dir in (ANN, scenario):
                dst = os.path.join(dst_dir, vname)
                if not os.path.exists(dst) or open(dst, 'rb').read() != vdata:
                    shutil.copy2(vp, dst)
    ann_files = [f for f in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))) if not f.endswith('.videos.json')]
    if not ann_files and source:
        ann_files = [os.path.join(ANN, os.path.basename(b))
                     for b in sorted(glob.glob(os.path.join(source, 'ch*_s*.json')))
                     if not b.endswith('.videos.json')]
    for p in ann_files:
        name = os.path.basename(p)
        if name.endswith('.videos.json'):
            continue
        # every run starts from the build (F2, 2026-11-17): the published data is a function of the build and the overlays,
        # not of earlier runs (cast entries appended by old card readings, outfits kept from an earlier vote)
        built = os.path.join(source, name) if source else None
        lines = json.load(open(built if built and os.path.exists(built) else p, encoding='utf-8'))
        # detections are matched by the recording time of the line, which survives a rebuild
        # that renumbers lines (scenario ids shift when the OCR finds or merges a line)
        # (a section spanning two recordings can repeat a time: then the id decides)
        by_t = {}
        for x in lines:
            if x.get('_src', {}).get('t') is not None:
                by_t.setdefault(round(x['_src']['t'], 2), []).append(x)

        def line_of(r):
            same = by_t.get(round(r['t'], 2), []) if r.get('t') is not None else []
            return same[0] if len(same) == 1 else next((x for x in same if x['scenario_id'] == r.get('scenario_id')), None)
        n_bg = n_card = 0
        flat = set()                    # lines whose frame is plain (no card can be seen against it)
        scene_bg = None                 # the last real background: what a black fog darkens
        names = {**NAME_FIXES, **(NAME_FIXES_FROM6 if int(name[2:5]) >= 6 else {})}
        for x in lines:
            if x['msg_character'] in names:
                x.setdefault('_src', {}).setdefault('data_msg_character', x['msg_character'])
                x['msg_character'] = names[x['msg_character']]
        # memory points on screen per line (detect_points.py): a new value counts once two
        # readings in a row agree (one misread digit must not flash a wrong value)
        all_reads = [r for r in points.get(name, []) if all(v is not None and v <= 9999 for v in r['points'])]  # the bar's boxes hold four digits: 魅力 reaches 1020 in chapter 8 (2026-11-29; the limit was 999)
        reads = [r for r in all_reads if (lambda x: x and r.get('video', x['_src'].get('video')) == x['_src'].get('video'))(line_of(r))]
        shown = None
        for prev, r in zip([None] + reads, reads):
            if shown is None or (prev and prev['points'] == r['points'] and r['points'] != shown):
                shown = r['points']
            x = line_of(r)
            if x:
                x.setdefault('_src', {})['points'] = shown
        for r in bg.get(name, []):
            x = line_of(r)
            if not x:
                continue
            src = x.setdefault('_src', {})
            src.setdefault('data_bg', x['bg_picture'])          # first value the rebuild had
            src['bg_score'] = r['score']
            best = r['best']
            src.pop('effect', None)
            if 'flat' in r:
                flat.add(id(x))
            # near-black with the scene still faintly there: the previous background under the fog
            if best == BLACK and r.get('fog', 0) >= FOG_MIN and scene_bg:
                best, src['effect'] = scene_bg, FOG
            elif best != BLACK:
                scene_bg = best
            if x['bg_picture'] != best:
                x['bg_picture'] = best
                n_bg += 1
        # reviewed fog episodes (fog_episodes.py): the fog on every line of an episode, with the scene's background
        # (the background step reads a fog line whose card fills the middle as plain black); no fog where it was wrong
        for x in lines:
            src = x.get('_src') or {}
            e = fog.get(f"{src.get('video')}|{src.get('t')}") if src.get('t') is not None else None
            if not e or e['scenario_id'] != x['scenario_id']:
                continue
            if e['fog']:
                src['effect'] = FOG
                if e.get('bg') and x['bg_picture'] != e['bg']:      # bg None: a black lead-in line keeps its black
                    src.setdefault('data_bg', x['bg_picture'])
                    x['bg_picture'] = e['bg']
                    n_bg += 1
            else:
                src.pop('effect', None)
                if e.get('bg') and x['bg_picture'] != e['bg']:      # a black screen the fog label had given a scene picture
                    src.setdefault('data_bg', x['bg_picture'])
                    x['bg_picture'] = e['bg']
                    n_bg += 1
            src['fog_source'] = 'archive/detect/fog.json'
        readings = collections.defaultdict(list)    # (scene, family) -> [(line, outfit -> score)] of confident lines
        for r in cards.get(name, []):
            x = line_of(r)
            if not x or r.get('skipped'):
                continue
            src = x.setdefault('_src', {})
            for k in ('card', 'card_score', 'card_motion', 'card_idle', 'empty_settled'):   # nothing stale from an earlier run
                src.pop(k, None)
            cid = r['card']
            runner_id, runner = r.get('runner_up') or [None, -1]
            spk = speaker_fam.get(x['msg_character'])
            by_speaker = bool(cid and runner_id and spk and family(runner_id) == spk != family(cid) and r['card_score'] - runner < SPEAKER_TIE)
            if by_speaker:
                r = {**r, 'card': runner_id, 'card_score': runner, 'runner_up': [cid, r['card_score']], 'motion': None}
                cid, (runner_id, runner) = runner_id, r['runner_up']
            same_family = cid and runner_id and family(runner_id) == family(cid)
            # the margin is about *who*: a runner-up outfit of the same character doesn't count against it
            # (a near-perfect empty screen needs no margin: a runner-up that close renders next to nothing)
            empty = not cid and r['card_score'] >= EMPTY_MIN
            clear = not cid and r['card_score'] - runner >= EMPTY_LEAD
            favoured = bool(cid and spk and family(cid) == spk)    # the speaker: a near-tie goes their way
            if not clear and (r['card_score'] < (OPEN_SET_MIN if r.get('open_set') else CARD_MIN) or (not empty and not same_family and not favoured and r['card_score'] - runner < CARD_MARGIN)):
                # a plain frame where no card scores: nobody is on screen (the speaker is off in the dark)
                if id(x) in flat and r['card_score'] < CARD_MIN:
                    src['card'], src['card_score'] = None, r['card_score']
                continue
            cast = x['character'].split(NL) if x['character'] else []
            src['card'], src['card_score'] = cid, r['card_score']
            if not cid:
                # nobody on screen, and the frame is settled (not the card-switch hold: check_empty_settled.py). The client
                # hides every character when `character` is empty (View.ShowLive2D), so the cast goes.
                if (settled.get(f"{src.get('video')}|{src.get('t')}") or {}).get('settled'):
                    src['empty_settled'] = True         # (also on an empty cast: apply_shown_cards keeps it empty)
                if x['character'] and src.get('empty_settled'):
                    src.setdefault('data_character', x['character'])
                    if x.get('motion'):
                        src.setdefault('data_motion', x['motion'])
                    x['character'], x['motion'], src['empty_settled'] = '', '', True
                    n_card += 1
                continue
            if not r.get('posed'):
                # (a posed reading scored only the best few outfits in their act poses, the rest standing: on such
                # lines subaru_kenkibanka01 / winter01 / shirt01 beat a subaru01 the frames showed, by 0.4-0.6)
                readings[(src.get('scene'), family(cid))].append((x, line_outfits(r)))
            # who is on screen is decided here; which outfit, per scene (apply_scene_outfits). Until 2026-11-15 the
            # outfit was decided per line, and a tie went to the cast's id even when it was not one of the two tied
            # outfits: butler01 0.834 / butler02 0.833 became subaru01, the jacket, on about 200 lines.
            slot = next((i for i, c in enumerate(cast) if family(c.strip()) == family(cid)), None)
            if slot is None:
                cast.append(cid)
                slot = len(cast) - 1
                src.setdefault('data_character', x['character'])
                n_card += 1
            cid = cast[slot].strip()
            x['character'] = NL.join(cast)
            beats_data = r.get('motion_score', -1) - r.get('data_motion_score', -1) >= MOTION_MARGIN
            if r.get('idle') and not r.get('carry') and beats_data:
                src['card_idle'] = True         # no act motion: the idle loop (not a game motion name)
            # (the motion is named on the model it was detected with; apply_scene_outfits renames it to the scene's outfit)
            elif (r.get('motion') or '').startswith(f"ac_{r['card']}_") and not r.get('carry') and (beats_data or r['motion'] == r.get('data_motion')):
                # the motion that starts on this line (confirming the data's own, or replacing it)
                src['card_motion'] = r['motion']
                motions = (x['motion'].split(NL) if x['motion'] else []) + [''] * len(cast)
                motions = motions[:len(cast)]
                game_name = 'AC_' + r['motion'][3:]
                if motions[slot].strip().lower() not in {r['motion'], motion_for(cid, game_name).lower()} - {''}:
                    src.setdefault('data_motion', x['motion'])
                    motions[slot] = game_name
                    n_card += 1
                x['motion'] = NL.join(motions)
            # D6: the trajectory decision, where it is confident, replaces the one-frame motion decision above
            e = d6.get((src.get('video'), round(src.get('t', -1), 2)))
            src.pop('motion_d6', None)
            if e and not e.get('skipped') and e['card'] == r['card']:
                best, how, own = d6_decision(e, src)
                src['motion_d6'] = [best, how, len(e['sightings'])]
                if best:
                    motions = ((x['motion'].split(NL) if x['motion'] else []) + [''] * len(cast))[:len(cast)]
                    if best == 'none':
                        src.pop('card_motion', None)
                        if own == 'idle':
                            src['card_idle'] = True
                        else:
                            src.pop('card_idle', None)
                        new = ''
                    else:
                        src.pop('card_idle', None)
                        src['card_motion'] = f"ac_{e['card']}_{best}"
                        new = motion_for(cid, f"AC_{e['card']}_{best}") or f"AC_{e['card']}_{best}"
                        face = d6_face(e, best) if how == 'confident' else None
                        src.pop('motion_face', None)
                        if face and motion_for(cid, f"AC_{e['card']}_{face}"):
                            new += ',' + motion_for(cid, f"AC_{e['card']}_{face}")
                            src['motion_face'] = face
                            d6_stats['face'] += 1
                    if motions[slot].strip() != new:
                        src.setdefault('data_motion', x['motion'])
                        motions[slot] = new
                        d6_stats['changed'] += 1
                    x['motion'] = NL.join(motions) if any(m.strip() for m in motions) else ''
                    d6_stats['applied'] += 1
                    d6_stats[f'applied, {how}'] += 1
                    if how == 'confident':
                        d6_stats[f'confident, {len(e["sightings"])} sighting(s)'] += 1
        apply_shown_cards(lines, speaker_fam, tagged, shown_stats)
        apply_scene_outfits(lines, readings, groups_locked if LOCKED.search(name) else groups, outfit_stats,
                            scene_forced.get(name), name)
        apply_outfit_swaps(lines, [e for e in swaps if fnmatch.fnmatch(name, e['sections'])], ovr_stats)
        strip_commands(lines)           # (before apply_bgm / apply_sfx, which rebuild stopbgm / stopse in the free slots)
        # a choice's reward: what the points bar gained across it, in each recording that took
        # an option (straightbet took both). The bar counts up during the following line, so
        # the reward is the first change in the next few lines that recording showed.
        apply_rewards(lines, all_reads, CRYSTAL.get(int(name[2:5])), int(name[2:5]))
        apply_wiki(lines, wiki_by_section.get(name, {}), wiki_stats)
        apply_faces(lines)
        apply_voice_overlays(lines, voice_cues, voice_grunts, voice_stats, voice_gaps)
        n_bgm = apply_bgm(lines, music)
        n_se = apply_sfx(lines, sfx, res_sfx)
        apply_text(lines, text_fix, text_stats)
        apply_text(lines, text_qwen, text_stats)
        apply_choice_text(lines, choice_text, text_stats)
        apply_commands(lines, cmd_overlay, cmd_stats)
        apply_slot2_waits(lines, waits_overlay, cmd_stats)
        apply_se_slot2(lines, cmd_stats)
        apply_vfx_se_linked(lines, vfx_se_overlay, cmd_stats)
        clean_speakers(lines, text_stats)
        # lines the inserts below add do not exist yet: their own line overrides (a voice place_slot_clips.py gave one) and
        # their commands (a quake during the hidden bubble) are applied right after the inserts (2026-11-29)
        hidden_keys = {f"{e['after']['video']}|{e['start']}" for e in hidden_by.get(name, []) if e.get('apply')}
        late = {f"{e['line']['video']}|{e['line']['t']}" for e in insert_ovr.get(name, [])} | hidden_keys
        is_late = lambda e: e.get('video') is not None and f"{e['video']}|{e['t']}" in late
        is_hidden_after = lambda e: e.get('after') is not None and f"{e['after'].get('video')}|{e['after'].get('t')}" in hidden_keys
        apply_line_overrides(lines, [e for e in line_ovr.get(name, []) if not is_late(e)], ovr_stats)
        apply_choices(lines, [e for e in choice_ovr.get(name, []) if not is_late(e)], ovr_stats)
        apply_gains(lines, [e for e in gain_ovr.get(name, []) if not is_late(e)], ovr_stats)
        before = {id(x) for x in lines}
        sec_num = int(re.search(r'_s(\d+)\.json$', name)[1])
        if insert_ovr.get(name):
            apply_inserts(lines, [e for e in insert_ovr[name] if not is_hidden_after(e)], sec_num, ovr_stats)
        if hidden_by.get(name):
            apply_inserts(lines, hidden_inserts(lines, hidden_by[name], ovr_stats,
                                               {e['scenario_id'] for e in remove_ovr.get(name, []) if e.get('partial')}), sec_num, ovr_stats)
        if insert_ovr.get(name):
            apply_inserts(lines, [e for e in insert_ovr[name] if is_hidden_after(e)], sec_num, ovr_stats)
        added = [x for x in lines if id(x) not in before]
        if added:
            apply_commands(added, cmd_overlay, cmd_stats)
            apply_line_overrides(added, [e for e in line_ovr.get(name, []) if is_late(e)], ovr_stats)
            apply_choices(lines, [e for e in choice_ovr.get(name, []) if is_late(e)], ovr_stats)
            apply_gains(lines, [e for e in gain_ovr.get(name, []) if is_late(e)], ovr_stats)
        apply_links(lines, link_ovr.get(name, []), ovr_stats)
        apply_scene_tags(lines, scene_tag_ovr.get(name, []), ovr_stats)
        if remove_ovr.get(name):
            lines[:] = apply_removals(lines, remove_ovr[name], ovr_stats)
        apply_voice_offsets(lines, voice_offsets.get(name, []), voice_stats)
        apply_voice_offsets(lines, voice_audit_fixes.get(name, []), voice_stats)
        apply_missing_wipes(lines, missing_wipes.get(name, []), cmd_stats)
        apply_tint(lines, tint_overlay, cmd_stats)
        apply_white_fog(lines, white_fog_overlay, cmd_stats)
        apply_thought_style(lines, thought, text_stats)
        apply_text_polish(lines, text_stats)
        apply_monster_panels(lines, monster_panels, name, cmd_stats)
        # the card and face matchers (2026-11-25, matcher_rules.py): they win over the older detectors and the weak overrides
        strong = {f"{e['video']}|{e['t']}" for e in line_ovr.get(name, []) if not e.get('weak') and ('character' in e['set'] or 'motion' in e['set'])}
        strong_motion = {f"{e['video']}|{e['t']}" for e in line_ovr.get(name, []) if not e.get('weak') and e['set'].get('motion')}
        # a hand insert's card was read on its frame like a line override's (2026-11-29: match_new_lines.py runs the
        # matchers on inserted lines; an insert left without a card is theirs)
        strong |= {f"{e['line']['video']}|{e['line']['t']}" for e in insert_ovr.get(name, []) if e['line'].get('character')}
        strong_motion |= {f"{e['line']['video']}|{e['line']['t']}" for e in insert_ovr.get(name, []) if e['line'].get('motion')}
        apply_visual_audit_chars(lines, visual_audit_fixes.get(name, []), strong, strong_motion, cmd_stats)
        apply_matchers(lines, tags_by.get(name, {}), states_by.get(name, {}), strong, motion_for, family, match_stats, strong_motion=strong_motion)
        apply_visual_audit(lines, visual_audit_fixes.get(name, []), cmd_stats)
        apply_sfx_audit(lines, sfx_audit_fixes.get(name, []), cmd_stats)
        match_motions(lines, ovr_stats)
        apply_visual_audit_post(lines, visual_audit_fixes.get(name, []), cmd_stats)
        ann_text = json.dumps(lines, ensure_ascii=False, indent=2)
        for x in lines:
            x.pop('_src', None)
        pub_text = json.dumps(lines, ensure_ascii=False, indent=2)
        pending.append((p, ann_text, os.path.join(scenario, name), pub_text))
        print(f'{name:24s} bg changed {n_bg:4d}, card fields changed {n_card:4d}, music changes {n_bgm}, effects {n_se}')

    # the chapter-1 lock, checked before anything is written
    lock = json.load(open(LOCK, encoding='utf-8')) if os.path.exists(LOCK) else {'sections': {}}
    digest = lambda text: hashlib.sha256(text.encode('utf-8')).hexdigest()

    def no_motion(text):                        # the published file with every line's motion blanked
        ls = json.loads(text)
        for x in ls:
            x['motion'] = ''
        return digest(json.dumps(ls, ensure_ascii=False, indent=2))
    # a matcher run over locked sections (card_tags.json / states.json differ from those the lock was taken with) may change
    # their characters and motions, nothing else; the lock is taken again by itself
    def matchers_of(n):
        return digest(json.dumps([sorted((k, e['card'], e['how']) for k, e in tags_by.get(n, {}).items()),
                                  sorted((k, e['card'], e['how'], e.get('body'), e['state'], e['options']) for k, e in states_by.get(n, {}).items())],
                                 ensure_ascii=False, default=str))

    # the same for the text overlays (text_qwen.json, choice_text.json; 2026-11-25): a new one may change texts, nothing else
    def texts_of(n):
        sec = int(re.search(r'_s(\d+)', n)[1]) if n else -1
        return digest(json.dumps(sorted((k, e['final']) for o in (text_qwen, choice_text) for k, e in o.items()
                                        if e.get('apply') and e['section'] == sec), ensure_ascii=False))

    def without(text, cards, texts):
        ls = json.loads(text)
        for x in ls:
            if cards:
                x['motion'] = x['character'] = ''
            if texts:
                x['msg_text'] = ''
                for b in x.get('branch_list') or []:
                    b['msg_quote'] = b['msg_quote_subject'] = ''
        return ls
    rematched = []
    if not scratch and '--relock' not in args:
        for _, _, q, t in pending:
            n = os.path.basename(q)
            if not LOCKED.search(q) or n not in lock['sections'] or lock['sections'][n] == digest(t):
                continue
            cards = lock.get('matchers', {}).get(n, matchers_of('')) != matchers_of(n)
            texts = lock.get('texts', {}).get(n, texts_of('')) != texts_of(n)
            if not (cards or texts) or not os.path.exists(q):
                continue
            before = open(q, encoding='utf-8').read()
            if digest(before) == lock['sections'][n] and without(before, cards, texts) == without(t, cards, texts):
                rematched.append(n)
                lock['sections'][n] = digest(t)
    if '--open-motions' in args and not scratch and lock.get('open') != 'motions':
        # taken from the files as published now, before this apply
        lock['motions_only'] = {n: no_motion(open(os.path.join(scenario, n), encoding='utf-8').read())
                                for n in lock['sections'] if os.path.exists(os.path.join(scenario, n))}
        lock['open'] = 'motions'
        write_json(LOCK, dict(sorted(lock.items())))
        print('lock opened for motions on', len(lock['motions_only']), 'sections')
    moved = [os.path.basename(q) for _, _, q, t in pending
             if LOCKED.search(q) and os.path.basename(q) in lock['sections'] and lock['sections'][os.path.basename(q)] != digest(t)]
    if lock.get('open') == 'motions' and '--relock' not in args:
        beyond = [n for n in moved if lock['motions_only'].get(n) != no_motion(next(t for _, _, q, t in pending if os.path.basename(q) == n))]
        if beyond and not scratch:
            sys.exit(f'locked sections would change beyond their motions: {", ".join(beyond)} (the lock is open for motions '
                     'only; nothing written)')
        if moved:
            print(f'lock open for motions: {len(moved)} locked sections change their motions only')
        moved = []
    if moved and not scratch and '--relock' not in args:
        sys.exit(f'locked sections would change: {", ".join(moved)} (nothing written; see docs/notes/ch1-lock.md, '
                 'or --relock after an intended change)')
    for ann_p, ann_text, pub_p, pub_text in pending:
        for path, text in ((ann_p, ann_text), (pub_p, pub_text)):
            if not (os.path.exists(path) and open(path, encoding='utf-8').read() == text):
                open(path, 'w', encoding='utf-8').write(text)
    if not scratch and (rematched or '--relock' in args):
        lock['matchers'] = {os.path.basename(q): matchers_of(os.path.basename(q)) for _, _, q, _ in pending if LOCKED.search(q)}
        lock['texts'] = {os.path.basename(q): texts_of(os.path.basename(q)) for _, _, q, _ in pending if LOCKED.search(q)}
        if rematched:
            write_json(LOCK, dict(sorted(lock.items())))
            print(f'lock: {len(rematched)} sections re-matched (characters, motions) or re-read (texts) only')
    if '--relock' in args and not scratch:
        lock['sections'] = {os.path.basename(q): digest(t) for _, _, q, t in pending if LOCKED.search(q)}
        lock.pop('open', None)
        lock.pop('motions_only', None)
        lock['_doc'] = 'Hashes of the locked chapter-0/1 published files (apply_detections.py LOCK). Rewritten by --relock.'
        write_json(LOCK, dict(sorted(lock.items())))
        print('relocked', len(lock['sections']), 'sections' + (f' ({len(moved)} changed: {", ".join(moved)})' if moved else ''))
    print('wiki overlay:', dict(wiki_stats))
    print('text overlay:', dict(text_stats))
    print('shown cards:', dict(sorted(shown_stats.items())))
    print('D6 motions:', dict(sorted(d6_stats.items())))
    print('scene outfits:', dict(outfit_stats.most_common()))
    print('commands overlay:', dict(cmd_stats))
    print('voice overlays:', dict(voice_stats))
    print('music rules:', dict(bgm_stats))
    print('matchers:', dict(sorted(match_stats.items())))
    print('overrides:', dict(ovr_stats), 'scene outfits forced:', sum(len(v) for v in scene_forced.values()))
    if not scratch:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        __import__('pipeline').stamp('publish')


if __name__ == '__main__':
    main()
