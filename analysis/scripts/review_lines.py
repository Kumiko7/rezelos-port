"""The override review: a cheap model reads a section's script, flags lines that look wrong, checks them against the
recording on screenshots, proposes fixes and checks each fix on a fresh screenshot (docs/notes/override-review.md).

Everything the reviewer does goes through this script; its workspace is archive/review/<section id>/ (state.json,
script.txt, shots/). Accepted fixes are candidates: `export` turns them into analysis/overrides/lines.json entries for
a stronger model to check and apply (docs/notes/manual-overrides.md).

usage (section: 1019 or ch001_s1019.json):
  review_lines.py brief <section>                       the reviewer's instructions (review_brief.md)
  review_lines.py script <section>                      write the text script (script.txt) and print its path
  review_lines.py flag <section> <id> <kind> "<why>"    flag a line (kind: text speaker cast outfit expression bg other)
  review_lines.py shots <section>                       render what is pending: flagged lines, proposed fixes
  review_lines.py motions <model>                       the expressions (motions) a character model has
  review_lines.py outfits <family>                      the models (outfits) of a character family, as pictures
  review_lines.py faces <model>                         a model's expressions (motions), as pictures
  review_lines.py choice <section> <id>                 the choice screen of a choice line on the recording, per option
  review_lines.py frames <video> <t0> <t1> [n]          n frames of a recording between two times (the sheets show a line's own)
  review_lines.py bgs <section>                         the backgrounds of the section and its chapter
  review_lines.py fix <section> <id> field=value ... --why "<why>"   propose a fix (fields below; \\n = new line)
  review_lines.py decide <section> <id> <ok|accept|reject|escalate> "<note>"
  review_lines.py status <section>                      what is flagged, shot, fixed and decided
  review_lines.py reopen <section> <id>                 (stronger model) take an escalated line over: 3 more fixes
  review_lines.py export <section>                      accepted fixes as override entries (for the stronger model)

the pipeline's leftovers (2026-11-22, docs/notes/x4-manual-triage-plan.md): what no measured rule decided
  review_lines.py prefill <section>                     flag the lines the pipeline held: text fixes held for review (the
                                                        corrected text proposed as fix 1), fog labels with no decision (bg)
  review_lines.py events <section>                      quake events without a verdict: kymograph sheets, with references
  review_lines.py effects <section>                     flash, white-sweep, sound-effect and fog items left open: frame strips
  review_lines.py verdict <section> <item> <verdict> "<note>"   decide an item of events / effects (#number or key):
                                                        quake: accept | reject; fog: fog | black; flash, white, sound: a
                                                        library effect (fx_magic_light, ...), flash02, flash01, title
                                                        transition, battle, none, unclear

fix fields: msg_text, msg_character, talk_chara, character (model ids, up to 3, left to right, \\n between), motion (one per
character entry, AC_<model>_act_<name>, '' for the idle pose), talk_chara, bg_picture
"""
import collections, glob, json, os, re, subprocess, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
PUB = os.path.join(ROOT, 'viewer', 'public')
REVIEW = os.path.join(ROOT, 'archive', 'review')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
PANEL = (552, 814, 1080)          # x, w, h of the game panel in the normalised recordings
SPEED = {}                        # no story recording runs the x5 speed mode (straightbet: x1, docs/notes/straightbet-speed.md)
FIELDS = ('msg_text', 'msg_character', 'character', 'motion', 'talk_chara', 'bg_picture')
KINDS = ('text', 'speaker', 'cast', 'outfit', 'expression', 'bg', 'other')
MAX_FIXES = 3

# the motions' act names (romaji) in English, for the script and the motion lists
GLOSS = {
    'normal': 'neutral', 'talk': 'talking', 'egao': 'big smile/laugh', 'hohoemu': 'gentle smile', 'ikaru': 'angry',
    'punpun': 'pouting/annoyed', 'nayamu': 'troubled', 'odoroku': 'shocked', 'bikkuri': 'surprised',
    'tameiki': 'sigh', 'unazuku': 'nod', 'uru': 'teary', 'shinken': 'serious', 'kangaeru': 'thinking',
    'suneru': 'sulking', 'kanashimu': 'sad', 'doya': 'smug', 'cheek': 'blushing', 'kurushimu': 'in pain',
    'kurusimu': 'in pain', 'kanrui': 'moved to tears', 'sakebu': 'shouting', 'kyodatsu': 'dazed/drained',
    'komaru': 'perplexed', 'komatta': 'perplexed', 'zityou': 'self-mocking', 'zuboshi': 'caught out',
    'syosou': 'impatient', 'konwaku': 'confused', 'kessin': 'determined', 'zetsubou': 'despair', 'zetubou': 'despair',
    'oioi': 'exasperated', 'kandou': 'moved', 'kuyashii': 'frustrated', 'kuyasii': 'frustrated',
    'kuyashigaru': 'frustrated', 'kuyamu': 'regretful', 'aseru': 'flustered', 'aseri': 'flustered',
    'sumashi': 'composed', 'odoshi': 'threatening', 'kyun': 'smitten', 'gununu': 'grinding teeth', 'gekido': 'furious',
    'tere': 'embarrassed', 'tereru': 'embarrassed', 'kyoton': 'blank/puzzled', 'itazura': 'mischievous',
    'nedaru': 'pleading', 'kouyou': 'elated', 'akire': 'fed up', 'akireru': 'fed up', 'hukigen': 'displeased',
    'utsumuku': 'looking down', 'akirame': 'resigned', 'katsu': 'scolding', 'attack': 'attacking', 'damage': 'hurt',
    'tears': 'crying', 'naku': 'crying', 'shinpai': 'worried', 'huan': 'uneasy', 'kyohu': 'afraid', 'kyouhu': 'afraid',
    'ikaku': 'menacing', 'nakiikari': 'crying in anger', 'uresinaki': 'happy tears', 'daikanki': 'overjoyed',
    'shitoyaka': 'graceful', 'yubisashi': 'pointing', 'udekumi': 'arms folded', 'banzai': 'cheering',
    'shinitakunai': "doesn't want to die", 'tsurai': 'pained', 'akubi': 'yawning', 'perori': 'licking lips',
    'cyouhatu': 'taunting', 'kyorokyoro': 'looking around', 'koufun': 'excited', 'hoeru': 'roaring',
    'furueru': 'trembling', 'shock': 'shocked', 'metozi': 'eyes closed', 'metoji': 'eyes closed', 'option': 'option',
}


def py(*a):
    return [sys.executable, '-I', '-X', 'utf8', os.path.abspath(__file__), *a]


# ---- data ----

PART = None          # the scenario ids of the part being reviewed (<sid>/<n>), None for the whole section
PART_MAX, PART_TARGET = 200, 140     # lines: a section longer than PART_MAX is reviewed in parts of about PART_TARGET


def parts_of(lines):
    """A long section in parts, cut at scene boundaries near every PART_TARGET lines (2026-11-24: 3051's 360 lines and
    39 flags outran its reviewer's context; 3011's 370 lines only just fit)."""
    n = len(lines)
    if n <= PART_MAX:
        return [lines]
    k = -(-n // PART_TARGET)
    scene = lambda c: (lines[c].get('_src') or {}).get('scene')
    cuts = []
    for j in range(1, k):
        want = round(j * n / k)
        cut = next((c for d in range(41) for c in (want - d, want + d) if 0 < c < n and scene(c - 1) != scene(c)), want)
        cuts.append(cut)
    b = [0] + sorted(set(cuts)) + [n]
    return [lines[a:z] for a, z in zip(b, b[1:]) if z > a]


def in_part(i):
    return PART is None or int(i) in PART


def section(sec):
    global PART
    sec = str(sec)
    part = None
    m = re.fullmatch(r'(\d+)/(\d+)', sec)
    if m:
        sec, part = m.group(1), int(m.group(2))
    pat = sec if sec.endswith('.json') else f'ch*_s{sec}.json'
    p = glob.glob(os.path.join(ANN, pat))
    if not p:
        sys.exit(f'no section {sec}')
    name = os.path.basename(p[0])
    sid = int(re.search(r'_s(\d+)', name).group(1))
    lines = [x for x in json.load(open(p[0], encoding='utf-8')) if 'scenario_id' in x]
    if part:
        ps = parts_of(lines)
        if part > len(ps):
            sys.exit(f'section {sid} has {len(ps)} part(s)')
        PART = {x['scenario_id'] for x in ps[part - 1]}
    return name, sid, lines


def cmd_parts(sec):
    name, sid, lines = section(sec)
    ps = parts_of(lines)
    if len(ps) == 1:
        print(f'{sid}: {len(lines)} lines, one part (review it whole)')
        return
    print(f'{sid}: {len(lines)} lines, review it in {len(ps)} parts (one reviewer each, one after another):')
    for k, q in enumerate(ps, 1):
        print(f'  {sid}/{k}: #{q[0]["scenario_id"]}-#{q[-1]["scenario_id"]} ({len(q)} lines)')


def workspace(sid):
    # REVIEW_WS moves the per-section workspaces (state, flags, fixes, sheets, export) elsewhere, e.g. a local model's
    # run (local_review.py), so it never touches the Claude reviews in archive/review; atlas and frames stay shared
    d = os.path.join(os.environ.get('REVIEW_WS') or REVIEW, str(sid))
    os.makedirs(os.path.join(d, 'shots'), exist_ok=True)
    return d


def load_state(sid):
    p = os.path.join(workspace(sid), 'state.json')
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    return {'section': sid, 'lines': {}}


def save_state(sid, st):
    p = os.path.join(workspace(sid), 'state.json')
    json.dump(st, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def models():
    return set(os.listdir(os.path.join(PUB, 'live2d')))


def family(model):
    return re.match(r'[a-z]+', model).group(0) if model else ''


def act(motion):
    m = re.match(r'(?i)AC_.+?_(?:act|face)_(.*)$', (motion or '').strip())
    return m.group(1) if m else ''


def gloss(name):
    base = re.sub(r'(_w|_soft|\d+)+$', '', name).rstrip('_')
    base = re.sub(r'_soft$', '', base)
    if base in GLOSS:
        return GLOSS[base]
    head = base.split('_')[0]           # normal_hai, egao_kuzu: a variant of the expression its name starts with
    return f'{GLOSS[head]}, a variant: look at it' if head in GLOSS else ''


def nxt(b):
    t = (b.get('transition_list') or [{}])[0]
    return t.get('next_scenario_label') or t.get('next_scenario_id')


def one_line(s):
    return (s or '').replace('\n', '／')


# ---- script ----

def cast_text(x):
    """The cast the viewer draws: `character` for lines whose card was read or set, else the speaker's model."""
    chars = [c.strip() for c in x['character'].split('\n') if c.strip()]
    mots = (x.get('motion') or '').split('\n')
    out = []
    for i, c in enumerate(chars):
        a = act(mots[i] if i < len(mots) else '')
        out.append(c + (f' {a}({gloss(a)})' if a else ''))
    return ' + '.join(out) if out else 'nobody'


def norm(s):
    return re.sub(r'\s', '', s or '')


def partial_copy(x, by):
    """The line that follows x when x looks like a partly typed copy of it: same speaker, a shorter text that the next
    one starts with (its first glyphs; a frame taken mid-typing), seen less than 4 s before it. The build made a line
    of the half-typed reading (2026-11-20: about a dozen in chapters 0-1). Not fixable by a field: the line should go."""
    br = x['branch_list']
    if len(br) != 1:
        return None
    y = by.get(nxt(br[0]))
    if not y or y['msg_character'] != x['msg_character']:
        return None
    a, b = norm(x['msg_text']), norm(y['msg_text'])
    head = 4 if len(a) >= 4 else len(a)
    ta, tb = (x.get('_src') or {}).get('t'), (y.get('_src') or {}).get('t')
    if head >= 2 and len(a) < len(b) and b.startswith(a[:head]) and ta is not None and tb is not None and 0 < tb - ta < 4:
        return y['scenario_id']
    return None


# what the script shows about each field, in words (the names are the game's own)
TIME = {'a': 'day', 'b': 'evening', 'c': 'night', 'd': 'night/dark'}
MOOD = {'every': 'everyday', 'comical': 'comical', 'fuon': 'ominous', 'kinpaku': 'tense', 'battle': 'battle',
        'heartwarm': 'heartwarming', 'only': 'emotional theme', 'btl_adv_win': 'victory jingle',
        'sim_': 'MENU MUSIC (not story music)'}
OUTFIT_WORDS = {'swimsuit': 'swimsuit', 'mizugi': 'swimsuit', 'bunny': 'bunny girl', 'nemaki': 'nightwear',
                'xmas': 'Christmas', 'wedding': 'wedding dress', 'spa': 'hot-spring yukata', 'hood': 'hooded',
                'dress': 'dress', 'queen': 'queen', 'magical': 'magical girl', 'girl_festival': 'festival',
                'kenkibanka': 'event costume', 'pink': 'pink costume', 'quest': 'adventurer', '2ndidle': 'idol',
                'beast': 'animal ears', 'butler': 'butler suit', 'formal': 'formal wear', 'tshirt': 't-shirt',
                'maid': 'maid', 'kimono': 'kimono', 'chocolatier': 'chocolatier', 'yukata': 'yukata'}


def bg_words(bg):
    """adv_bg010a_backstreet -> 'backstreet, day'; event pictures and fades named as such."""
    m = re.match(r'adv_bg\d+([a-z])\d*_(.+)$', bg or '')
    if m:
        return f'{m.group(2)}, {TIME.get(m.group(1), "variant " + m.group(1))}'
    if (bg or '').startswith('adv_pic_'):
        return 'event picture: fills the screen, no character card'
    if (bg or '').startswith('adv_still_'):
        return 'still illustration'
    if 'black' in (bg or '') or 'white' in (bg or ''):
        return 'plain fade'
    return ''


def bgm_words(m):
    return next((v for k, v in MOOD.items() if k in (m or '')), '')


def outfit_words(model):
    rest = model[len(family(model)):].strip('_')
    if re.fullmatch(r'\d+', rest):
        return 'base outfit' if rest == '01' else f'outfit {rest}: see outfits {family(model)}'
    return next((v for k, v in OUTFIT_WORDS.items() if k in rest), rest)


def voice_owner(v):
    """vo_adv_<bank>,<cue> (a generic cue of that character) or advs_<speaker>_... (a story clip)."""
    m = re.match(r'vo_adv_([a-z]+)|advs_([a-z]+)_', v or '')
    return (m.group(1) or m.group(2)) if m else ''


def cast_checks(lines):
    """!! marks on the cast (2026-11-24, from a play-through of chapter 3: 3212:32 Subaru in his robe in the prison,
    3211:65 the guard speaking with Chin's card left from the line before, which the reviews had passed):
    - an outfit that a character wears on at most a fifth of their lines in the scene, while another one is worn on 3+;
    - a single card that is another speaker's usual one (the family drawn most on that speaker's lines in the
      section), on a speaker usually drawn otherwise; "left over" when it is the previous line's card.
    Counted on chapters 1-3: about 1 line in 80 is marked (ch3 4,844 lines: 19 outfit, 34 card)."""
    cards = lambda x: [c.strip() for c in x['character'].split('\n') if c.strip()]
    sf = collections.defaultdict(collections.Counter)
    for x in lines:
        c = cards(x)
        if len(c) == 1 and x['msg_character'] and not x.get('video'):
            sf[x['msg_character']][family(c[0])] += 1
    usual = {k: v.most_common(1)[0] for k, v in sf.items()}
    owner = collections.defaultdict(set)
    for k, (f, n) in usual.items():
        owner[f].add(k)
    so = collections.defaultdict(collections.Counter)
    for x in lines:
        for c in cards(x):
            so[((x.get('_src') or {}).get('scene'), family(c))][c] += 1
    out = collections.defaultdict(list)
    prev = None
    for x in lines:
        if x.get('video'):
            continue
        c = cards(x)
        for m in c:
            cnt = so[((x.get('_src') or {}).get('scene'), family(m))]
            top, n = cnt.most_common(1)[0]
            if top != m and cnt[m] <= 0.2 * sum(cnt.values()) and n >= 3:
                out[x['scenario_id']].append(f'OUTFIT {m} ({outfit_words(m)}) here, {top} ({outfit_words(top)}) on {n} '
                                             f'other lines of this scene: check the clothes on the frame')
        sp = x['msg_character']
        if len(c) == 1 and sp and sp in usual and usual[sp][1] >= 2:
            f = family(c[0])
            if f != usual[sp][0] and owner.get(f) and sp not in owner[f]:
                left = prev is not None and cards(prev) == c and prev['msg_character'] != sp
                out[x['scenario_id']].append(
                    f'CARD {c[0]} is usually {"/".join(sorted(owner[f]))}\'s card, while {sp} is usually drawn as '
                    f'{usual[sp][0]}' + (f'; it is the card of #{prev["scenario_id"]} ({prev["msg_character"]}): '
                                         f'left over from the line before?' if left else '') +
                    ': check who the frame shows')
        prev = x
    return out


def cmd_script(sec):
    name, sid, lines = section(sec)
    by = {x['scenario_id']: x for x in lines}
    spk = json.load(open(os.path.join(PUB, 'data', 'speakers.json'), encoding='utf-8'))
    out = []
    names = collections.OrderedDict()
    for x in lines:
        if x['msg_character']:
            names.setdefault(x['msg_character'], spk.get(x['msg_character']) or '')
    used = collections.OrderedDict()
    for x in lines:
        for c in [c.strip() for c in x['character'].split('\n') if c.strip()]:
            used.setdefault(c, outfit_words(c))
    out.append(f'# section {sid} ({name}): {len(lines)} lines' + (
        f'; YOUR PART: {len(PART)} of them (flag only the lines printed here; the other parts have their own '
        f'reviewer)' if PART else ''))
    out.append('# speakers (name -> usual model): ' + ', '.join(f'{k}={v or "?"}' for k, v in names.items()))
    out.append('# models drawn (outfit): ' + ', '.join(f'{k} ({v})' for k, v in used.items()))
    out.append('# format: #id speaker: text   [cast drawn, left to right: model act(expression); * = the one whose mouth')
    out.append('#   moves]  voice=owner: whose voice clip plays   ／ = line break in the bubble')
    out.append('# > marks a change: BG (background: place, time of day), OUTFIT (a model differs from its last')
    out.append('#   appearance), BGM (music: its mood), SE (sound effect); {...} = screen effects (quake = the screen')
    out.append('#   shakes, playfx = an effect or cut-in, wipein/wipeout = a transition, stopbgm = music stops)')
    out.append('# lines run in id order unless "-> #n" says where the next line is; a choice lists its options')
    out.append('# !! marks what the script itself finds odd: check each one')
    out.append('')
    # the next line in the file (ids have gaps where a line was removed): a jump is shown only when the story goes elsewhere
    following = {a['scenario_id']: b['scenario_id'] for a, b in zip(lines, lines[1:])}
    odd_cast = cast_checks(lines)
    bg, scene, outfit, bgm = None, None, {}, None
    for x in lines:
        src = x.get('_src') or {}
        marks, warn = [], []
        show = in_part(x['scenario_id'])
        if src.get('scene') != scene:
            scene = src.get('scene')
            if show:
                out.append(f'== scene {scene} ==')
        if x.get('bg_picture') and x['bg_picture'] != bg:
            marks.append(f'>BG {x["bg_picture"]} ({bg_words(x["bg_picture"])})' + ('' if bg is None else f' was {bg}'))
            bg = x['bg_picture']
        if x.get('bg_music') and x['bg_music'] != bgm:
            marks.append(f'>BGM {x["bg_music"]} ({bgm_words(x["bg_music"])})')
            bgm = x['bg_music']
            if 'sim_' in x['bg_music']:
                warn.append('menu music in the story')
        if x.get('se'):
            marks.append(f'>SE {x["se"]}')
        cast = [c.strip() for c in x['character'].split('\n') if c.strip()]
        for c in cast:
            f = family(c)
            if f in outfit and outfit[f] != c:
                marks.append(f'>OUTFIT {f}: {outfit[f]} -> {c} ({outfit_words(c)})')
            outfit[f] = c
        if x.get('video'):
            if show:
                out.append(f'#{x["scenario_id"]} [anime clip {x["video"]}]' + (' ' + ' '.join(marks) if marks else ''))
            continue
        cmds = [part for c in x.get('command') or [] for part in c.split('<br>')
                if part and part.split(',')[0] not in ('setjunction', 'wait', 'se', 'stopse')]
        sp = x['msg_character'] or '(narration)'
        talk = [t.strip() for t in (x.get('talk_chara') or '').split('\n')]
        ct = cast_text(x).split(' + ')
        if len(cast) > 1:
            ct = [c + ('*' if i < len(talk) and talk[i] not in ('', '0') else '') for i, c in enumerate(ct)]
        s = f'#{x["scenario_id"]} {sp}: {one_line(x["msg_text"])}   [{" + ".join(ct)}]'
        vo = voice_owner(x.get('voice'))
        if vo:
            s += f'  voice={vo}'
            usual = family(spk.get(x['msg_character']) or '')
            if usual and vo != usual and x['msg_character']:
                warn.append(f"the voice is {vo}'s, the speaker is usually {usual}")
            if not x['msg_character']:
                warn.append('a voice on narration')
        if marks:
            s += '  ' + ' '.join(marks)
        if cmds:
            s += '  {' + '; '.join(cmds) + '}'
        warn += odd_cast.get(x['scenario_id'], [])
        p = partial_copy(x, by)
        if p:
            warn.append(f'PARTIAL COPY of #{p}? (a half-typed reading of the next line: escalate, do not fix the text)')
        prev = next((a for a, b in zip(lines, lines[1:]) if b is x), None)
        if prev and norm(prev['msg_text']) == norm(x['msg_text']) and prev['msg_character'] == x['msg_character']:
            warn.append(f'same text as #{prev["scenario_id"]}')
        br = x['branch_list']
        targets = [nxt(b) for b in br]
        if len(br) > 1:
            labels = [one_line(b.get('msg_quote_subject') or b.get('msg_quote')) for b in br]
            # the reply is the option's own bubble (msg_quote, Subaru's words once it is picked): not a line of its own
            s += '\n    choice: ' + ' | '.join(
                f'「{l}」' + (f' reply 『{one_line(b["msg_quote"])}』' if b.get('msg_quote') and b.get('msg_quote_subject')
                             else '') + f' -> #{t}' for l, b, t in zip(labels, br, targets))
            if not all(labels):
                warn.append('a choice option without a label')
            for b in br:
                lab, rep_ = b.get('msg_quote_subject') or '', b.get('msg_quote') or ''
                if re.search(r'[A-Za-z0-9]', lab + rep_):
                    warn.append(f'latin letters or digits in an option ({one_line(lab or rep_)}): an OCR slip (SWIPE is the '
                                f'slider\'s hint, not a label)')
            # nearly every option has its reply bubble (ch1 246 of 263 choices, ch2 99 of 112); the few without one were
            # misreadings (3011:278: the reply's second half read as the label; 1007:79 「コノコノT」)
            missing = [k + 1 for k, b in enumerate(br) if not b.get('msg_quote')]
            if missing:
                warn.append(f'option {", ".join(map(str, missing))} has no reply: read the choice on the recording (R choice)')
        elif targets and targets[0] != following.get(x['scenario_id']):
            s += f'   -> #{targets[0] or "END"}'
        if warn:
            s += '\n    !! ' + '; '.join(warn)
        if show:
            out.append(s)
    p = os.path.join(workspace(sid), 'script.txt' if not PART else f'script_part{min(PART)}.txt')
    open(p, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print(p)
    print(f'{len(PART) if PART else len(lines)} lines')
    if not PART and len(parts_of(lines)) > 1:
        print(f'!! this section is long: it is meant to be reviewed in parts ({len(parts_of(lines))}; R parts {sid})')


# ---- flags, fixes, decisions ----

def line_by_id(lines, i):
    for x in lines:
        if x['scenario_id'] == i:
            return x
    sys.exit(f'no line {i}')


def cmd_flag(sec, i, kind, why):
    name, sid, lines = section(sec)
    x = line_by_id(lines, int(i))
    if kind not in KINDS:
        sys.exit(f'kind must be one of {KINDS}')
    st = load_state(sid)
    e = st['lines'].setdefault(str(i), {'flags': [], 'fixes': [], 'decision': None})
    e['flags'].append({'kind': kind, 'why': why})
    if e['decision'] and kind in FLAG_FIELDS and kind in uncovered(e):
        e['decision'] = None        # a difference seen on a decided line's sheet (a face on an outfit flag): open again
    save_state(sid, st)
    note = '' if (x.get('_src') or {}).get('video') else ' (this line has no recording: no screenshots)'
    print(f'flagged #{i} ({kind}){note}')


def validate(field, value, x):
    have = models()
    if field == 'character':
        for c in [c.strip() for c in value.split('\n') if c.strip()]:
            if c not in have:
                fam = [m for m in sorted(have) if family(m) == family(c)]
                return f'no model {c!r}; models of {family(c)!r}: {", ".join(fam) or "none"}'
        if value.count('\n') > 2:
            return 'at most 3 characters'
    if field == 'motion':
        # per character (\n): an act and optionally a face_ motion for the face layer, comma-separated
        for m in [m.strip() for e in value.split('\n') for m in e.split(',') if m.strip()]:
            mm = re.match(r'AC_(.+?)_((?:act|face)_.*)$', m)
            if not mm or not os.path.exists(os.path.join(PUB, 'live2d', mm.group(1), 'motions', m + '.motion3.json')):
                return f'no motion {m!r} (list them with: motions <model>)'
    if field == 'bg_picture' and value and not os.path.exists(os.path.join(PUB, 'bg', value + '.png')):
        return f'no background {value!r} (list them with: bgs <section>)'
    return None


def cmd_fix(sec, i, args):
    name, sid, lines = section(sec)
    x = line_by_id(lines, int(i))
    why = None
    if '--why' in args:
        k = args.index('--why')
        why = args[k + 1] if k + 1 < len(args) else None
        args = args[:k] + args[k + 2:]
    if not why:
        sys.exit('a fix needs --why "<what the recording shows>"')
    p = partial_copy(x, {y['scenario_id']: y for y in lines})
    if p and any(a.startswith('msg_text=') for a in args):
        sys.exit(f'#{i} looks like a partly typed copy of #{p}: the recording shows the text while it is typed. '
                 f'Do not fix its text; escalate it: decide {sid} {i} escalate "partial copy of #{p}"')
    sets = {}
    for a in args:
        if '=' not in a:
            sys.exit(f'not field=value: {a!r}')
        f, v = a.split('=', 1)
        if f not in FIELDS:
            sys.exit(f'field must be one of {FIELDS}')
        # '' or "" (quotes a shell passed through) means empty; 　 typed as an escape is the full-width space
        v = '' if v in ("''", '""') else v.replace('\\n', '\n').replace('\\u3000', '　')
        err = validate(f, v, x)
        if err:
            sys.exit(err)
        sets[f] = v
    if 'character' in sets and 'motion' in sets and sets['motion'] and \
            len(sets['motion'].split('\n')) != len([c for c in sets['character'].split('\n') if c.strip()]):
        sys.exit('give one motion per character entry (\\n between, \'\' for idle)')
    st = load_state(sid)
    e = st['lines'].setdefault(str(i), {'flags': [], 'fixes': [], 'decision': None})
    # each motion belongs to the model drawn at its position (2026-11-23, 3011:274: AC_chin01_act_... on chin_prison01)
    base0 = next((f['set'] for f in reversed(e['fixes']) if f['status'] == 'accepted'), {})
    chars = [c.strip() for c in sets.get('character', base0.get('character', x['character'])).split('\n') if c.strip()]
    def owner_ok(mot):
        for k, entry in enumerate((mot or '').split('\n')):
            for m in [m.strip() for m in entry.split(',') if m.strip()]:
                mm = re.match(r'AC_(.+?)_(?:act|face)_', m)
                if mm and k < len(chars) and mm.group(1) != chars[k]:
                    return m, mm.group(1), chars[k]
        return None
    if 'motion' in sets:
        bad = owner_ok(sets['motion'])
        if bad:
            sys.exit(f'{bad[0]} is a motion of {bad[1]}, but the card at that place is {bad[2]}: use '
                     f'AC_{bad[2]}_act_<name> (R faces {bad[2]}, R facelayers {bad[2]})')
    elif 'character' in sets and owner_ok(base0.get('motion', x.get('motion') or '')):
        # a new card with the old card's motion (3043:164, Otto's act on Subaru's card): the idle pose, said aloud
        sets['motion'] = ''
        print('(the line\'s motion belonged to the old card: this fix sets the idle pose, motion=\'\')')
    # fixes build on the line's accepted one (a background fixed, then the face): the new fix carries its fields too
    base = next((f['set'] for f in reversed(e['fixes']) if f['status'] == 'accepted'), {})
    sets = {**base, **sets}
    # a fix that only keeps fields an earlier fix tried (the card that matched, without the face that did not) is
    # always allowed: the escalation needs it (2026-11-23, 3021:176)
    narrows = all(k == 'talk_chara' or (k == 'motion' and v == '') or any(f['set'].get(k) == v for f in e['fixes'])
                  for k, v in sets.items() if base.get(k) != v)
    if not narrows and sum(f['status'] not in ('accepted', 'superseded') for f in e['fixes']) >= MAX_FIXES:
        sys.exit(f'#{i} has had {MAX_FIXES} fixes: decide it (accept the best one or escalate)')
    if e['fixes'] and e['fixes'][-1].get('status') == 'proposed' and not e['fixes'][-1].get('shot'):
        e['fixes'].pop()           # an unrendered proposal is replaced
    e['fixes'].append({'n': len(e['fixes']) + 1, 'set': sets, 'why': why, 'status': 'proposed', 'shot': None})
    e['decision'] = None
    save_state(sid, st)
    print(f'fix {len(e["fixes"])} for #{i} recorded: {json.dumps(sets, ensure_ascii=False)}; run shots to see it')


def cmd_decide(sec, i, what, note, fix_n=None):
    name, sid, lines = section(sec)
    st = load_state(sid)
    e = st['lines'].get(str(i))
    if not e:
        sys.exit(f'#{i} is not flagged')
    if what not in ('ok', 'accept', 'reject', 'escalate', 'approx'):
        sys.exit('decide: ok | accept | approx | reject | escalate')
    if what == 'approx':
        # the closest face when none matches (2026-11-24): kept and tagged instead of escalated, so the data is nearer
        # than the idle pose and the line can be looked at again once the viewer's gaps are fixed
        tried = [f for f in e['fixes'] if f.get('shot') and 'motion' in f['set']]
        f = next((f for f in tried if f['n'] == int(fix_n)), None) if fix_n else (tried[-1] if tried else None)
        if not f:
            sys.exit('approx keeps the closest face you tried: decide <sec> <id> approx "<what still differs>" '
                     '--fix <n>, with n a fix whose sheet was rendered and that sets motion')
        if 'msg_text' in f['set'] and not text_check_ok(f.get('text_check')):
            sys.exit(f'#{i}: fix {f["n"]} carries a text whose check fails: fix the text first')
        for g in e['fixes']:
            if g['status'] == 'accepted' and g is not f:
                g['status'] = 'superseded'
        f['status'] = 'accepted'
        e['decision'] = {'what': 'approx', 'note': f'fix {f["n"]}: {note}'}
        save_state(sid, st)
        print(f'#{i}: approx (fix {f["n"]} kept as the closest face)')
        return
    if what == 'accept':
        if not e['fixes'] or not e['fixes'][-1].get('shot'):
            sys.exit('accept takes the latest fix after its screenshots were rendered (run shots)')
        if 'msg_text' in e['fixes'][-1]['set'] and not text_check_ok(e['fixes'][-1].get('text_check')):
            sys.exit(f'#{i}: the text check fails ({text_check_note(e["fixes"][-1].get("text_check"))}). Propose a corrected '
                     'fix, or escalate the line')
        e['fixes'][-1]['status'] = 'accepted'
        left = uncovered(e)
        if left:
            # a partial fix (2026-11-23, 3022:32: the face accepted, the flagged text left wrong with an accept note
            # saying it matched): the line stays open until each flagged field is fixed, judged ok or escalated
            save_state(sid, st)
            print(f'#{i}: fix {e["fixes"][-1]["n"]} accepted ({", ".join(e["fixes"][-1]["set"])}). Still open: the '
                  f'{" and ".join(left)} you flagged, which no accepted fix sets. Propose a fix for it (it keeps the '
                  f'accepted fields), or decide {sid} {i} ok "<it matches the recording after all>" or escalate')
            return
    if (what == 'escalate' and any(f.get('shot') for f in e['fixes'])
            and not any(f['status'] == 'accepted' for f in e['fixes']) and not note.lower().startswith('none matched')):
        # 2026-11-23, 3012:60/98/121: the text, card or outfit matched in a fix whose face did not, and the escalation
        # dropped them; the data kept the wrong card
        sys.exit(f'#{i}: before escalating, keep what matched. If a field of one of your fixes matched the recording '
                 f'(the text, the card, the outfit), fix the line again with only those fields (R fix {sid} {i} '
                 f'field=value ...), run R shots, accept it, then escalate what is still wrong. If no field matched, '
                 f'escalate again with a note starting "none matched: ..."')
    if what == 'reject' and e['fixes']:
        e['fixes'][-1]['status'] = 'rejected'
    e['decision'] = {'what': what, 'note': note}
    save_state(sid, st)
    print(f'#{i}: {what}')


FLAG_FIELDS = {'text': ('msg_text',), 'speaker': ('msg_character',), 'cast': ('character', 'talk_chara'),
               'outfit': ('character',), 'expression': ('motion',), 'bg': ('bg_picture',)}


def uncovered(e):
    """The flag kinds of a line that no accepted fix sets a field for (other: none, it is escalated by design)."""
    acc = [f for f in e['fixes'] if f['status'] == 'accepted']
    done = {k for f in acc for k in f['set']}
    if acc and acc[-1]['set'].get('character') == '':
        done |= {'motion', 'talk_chara'}        # nobody drawn: no face or mouth left to be wrong (2022:33)
    kinds = dict.fromkeys(f['kind'] for f in e['flags'] if f['kind'] in FLAG_FIELDS)
    return [k for k in kinds if not done & set(FLAG_FIELDS[k])]


def cmd_reopen(sec, i, kind=None):
    """For the stronger model taking an escalated line over: clears the decision and lets 3 more fixes be tried (the
    unaccepted ones so far are marked superseded; an accepted fix stays and later fixes build on it)."""
    name, sid, lines = section(sec)
    st = load_state(sid)
    e = st['lines'].get(str(i))
    if not e:
        sys.exit(f'#{i} is not flagged')
    for f in e['fixes']:
        if f['status'] != 'accepted':
            f['status'] = 'superseded'
    e['decision'] = None
    # reopen 3046 106 expression: a line whose card was accepted and whose face was escalated has no open flag left,
    # so shots would render nothing; the kind flags it again (2026-11-23)
    if kind and kind in FLAG_FIELDS and kind not in uncovered(e):
        e['flags'].append({'kind': kind, 'why': 'reopened for a re-review of this field'})
    save_state(sid, st)
    print(f'#{i} reopened' + (f' for {kind}' if kind else ''))


# ---- screenshots ----

def reference(video):
    p = os.path.join(PUB, 'data', 'reference', video + '.json')
    return json.load(open(p, encoding='utf-8'))['lines'] if os.path.exists(p) else []


def rec_times(x):
    """The recording and the times of its frames that match the viewer's two shots: 1 s of game time into the line,
    and the end of the line (text in full)."""
    src = x.get('_src') or {}
    v, t = src.get('video'), src.get('t')
    if not v or t is None:
        return None
    ref = reference(v)
    u = min(ref, key=lambda r: abs(r['t'] - t)) if ref else {'t': t, 'end': t + 2}
    speed = next((k for p, k in SPEED.items() if v.startswith(p)), 1)
    end = max(u['t'], u['end'] - 0.15)
    return v, min(u['t'] + 1 / speed, end), end


def render(job):
    """review_shots.mjs on a job, on the first free port of 5187-5194 (two reviewers can render at once, 2026-11-23).
    A render of the same workspace still running (a shots or faces call put in the background: 3022's reviewer got
    sheets with every fix column "missing" and asked to kill the process, its own) is refused with the reason."""
    import socket
    lock = os.path.join(os.path.dirname(os.path.abspath(job)), '.render.lock')
    # the atlas folder is shared by every reviewer (faces, facelayers, outfits): wait for the render holding it
    # instead of refusing (2026-11-23: a face re-review gave up on another reviewer's atlas render)
    import time
    t_end = time.time() + 480
    while os.path.exists(lock):
        try:
            pid = int(open(lock).read().strip() or 0)
        except (ValueError, OSError):
            pid = 0
        if not pid or not pid_alive(pid):
            break
        if time.time() > t_end:
            sys.exit('another render of the same pictures has been running for 8 minutes: wait, then run this command '
                     'again in the foreground (Bash timeout 600000 ms). Do not stop any process')
        time.sleep(3)
    port = None
    for p in range(5187, 5195):
        with socket.socket() as so:
            if so.connect_ex(('127.0.0.1', p)) != 0:
                port = p
                break
    if port is None:
        sys.exit('every render port (5187-5194) is taken: wait for a render to finish and run this command again')
    open(lock, 'w').write(str(os.getpid()))
    try:
        return subprocess.run(['node', os.path.join(ROOT, 'viewer', 'tools', 'review_shots.mjs'), job], cwd=ROOT,
                              capture_output=True, text=True, encoding='utf-8', errors='replace',
                              env={**os.environ, 'REVIEW_PORT': str(port)})
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


def pid_alive(pid):
    if os.name == 'nt':
        r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace')
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def grab(video, t, out):
    if os.path.exists(out):
        return True
    rec = os.path.join(ROOT, 'archive', 'recordings', video + '.mp4')
    x, w, h = PANEL
    r = subprocess.run([FFMPEG, '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', rec, '-frames:v', '1',
                        '-vf', f'crop={w}:{h}:{x}:0', out], capture_output=True)
    return r.returncode == 0 and os.path.exists(out)


BUBBLE = (0, 76, 814, 330)        # the speech bubble in the panel (x0, y0, x1, y1), shown full size in the details
FACE = (247, 300, 567, 660)        # head and shoulders of a centred card, full size in the details


def text_verdict(x, new_text):
    """A text fix against the recording, with verify_text.py's renderer (the game's font laid out as the client lays it
    out, scored on the frame where the line is fully typed): unexplained = the largest patch of the frame's ink the fix
    does not account for (a dropped ―― or 、 leaves one), better = the fix fits the frame better than the current text.
    None when the line cannot be checked (no reading unit, a clip)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
    import verify_text as vt
    s = x.get('_src') or {}
    if not s.get('video') or x.get('video'):
        return None
    line = dict(video=s['video'], t=s['t'], section=0, index=0, text=x['msg_text'], speaker=x['msg_character'], clip=False, alts=[])
    native = s['video'].startswith('sb_') and os.path.exists(os.path.join(vt.REC_SB, s['video'][3:] + '.mp4'))
    try:
        bf = vt.best_frame(line, native)
    except Exception as e:                  # a recording without a reading unit, an unreadable frame
        return {'error': str(e)[:80]}
    if bf is None:
        return None
    cur, _ = bf
    # a thought is published in the bracket style its frame shows (thought_brackets.py, applied after the overrides),
    # so a fix typed with ASCII brackets or without the rows' indent is judged in its best-fitting style
    styles = [vt.plain(t) for t in vt.thought_variants(new_text).values()]
    if styles:
        new_text = min(styles + [vt.plain(new_text)], key=lambda t: vt.Fit(cur.fr, t).E)
    fit = vt.Fit(cur.fr, vt.plain(new_text))
    blob, left = fit.blob(), fit.leftover()
    m = vt.pair_margin(cur.fr, vt.plain(new_text), cur.text) if vt.plain(new_text) != cur.text else 0.0
    return {'unexplained': round(blob), 'leftover': round(left, 3), 'better': round(m, 3),
            'ok': blob <= vt.TAU_BLOB and left <= vt.TAU_LEFT and m >= 0}


REVIEW_BLOB = 30    # native px^2 of the frame's text a text fix may leave unexplained (right fixes: 0; a dropped ―― 55, 、 224)


def sheet(cols, out, title):
    """A grid: one column per (label, [early, full] image paths); rows: 1 s into the line, the line's end. Under it,
    each column's bubble at the line's end at full size, to read the text."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, HEAD = 407, 540, 34
    try:
        font = ImageFont.truetype('meiryo.ttc', 20)
    except OSError:
        font = ImageFont.load_default()
    grid_h = HEAD * 2 + H * 2
    img = Image.new('RGB', (W * len(cols), grid_h), (30, 30, 30))
    d = ImageDraw.Draw(img)
    d.text((8, 6), title, fill=(255, 255, 255), font=font)
    for c, (label, paths) in enumerate(cols):
        d.text((c * W + 8, HEAD + 6), label, fill=(255, 220, 120), font=font)
        for r, p in enumerate(paths):
            if p and os.path.exists(p):
                img.paste(Image.open(p).convert('RGB').resize((W, H)), (c * W, HEAD * 2 + r * H))
            else:
                d.text((c * W + 8, HEAD * 2 + r * H + 8), 'missing', fill=(255, 80, 80), font=font)
        if c:
            d.line([(c * W, HEAD), (c * W, grid_h)], fill=(200, 200, 200), width=2)
    d.line([(0, HEAD * 2 + H), (W * len(cols), HEAD * 2 + H)], fill=(200, 200, 200), width=2)
    img.save(out)
    # the details, full size: per column its bubble at the line's end, and the face 1 s in and at the end
    bw, bh = BUBBLE[2] - BUBBLE[0], BUBBLE[3] - BUBBLE[1]
    fw, fh = FACE[2] - FACE[0], FACE[3] - FACE[1]
    heights = [HEAD + max(bh, fh)] * len(cols)
    det = Image.new('RGB', (bw + 2 * fw, HEAD + sum(heights)), (30, 30, 30))
    d = ImageDraw.Draw(det)
    d.text((8, 6), title + '   details: bubble at the end | face 1 s in | face at the end', fill=(255, 255, 255), font=font)
    y = HEAD
    for c, (label, paths) in enumerate(cols):
        d.text((8, y + 6), label, fill=(255, 220, 120), font=font)
        for p, box, x in ((paths[-1], BUBBLE, 0), (paths[0], FACE, bw), (paths[-1], FACE, bw + fw)):
            if p and os.path.exists(p):
                det.paste(Image.open(p).convert('RGB').crop(box), (x, y + HEAD))
        y += heights[c]
    det.save(out.replace('.png', '_detail.png'))


def face_sheet(i, x, rec_frames, cols, out, title):
    """Faces only, small: the recording at four moments of the line (a blink is one closed-eye frame among open
    ones), then each viewer column at 1 s and at the end. About a third of a full sheet's pixels (2026-11-24)."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('meiryo.ttc', 16)
    n_cards = len([c for c in (x.get('character') or '').split('\n') if c.strip()])
    box = (187, 330, 627, 860) if n_cards <= 1 else (0, 300, 814, 800)     # face, mouth and hands
    sc = 0.5 if n_cards <= 1 else 0.3
    tw, th = int((box[2] - box[0]) * sc), int((box[3] - box[1]) * sc)
    rows = [('RECORDING', rec_frames)] + cols
    img = Image.new('RGB', (130 + 4 * tw, 28 + len(rows) * (th + 22)), (30, 30, 30))
    d = ImageDraw.Draw(img)
    d.text((6, 4), title, fill=(255, 255, 255), font=font)
    for r, (label, frames) in enumerate(rows):
        y = 28 + r * (th + 22)
        d.text((6, y + th // 2), label, fill=(255, 220, 120), font=font)
        for k, (cap, q) in enumerate(frames):
            if q and os.path.exists(q):
                im = Image.open(q).convert('RGB')
                if im.width != 814:
                    im = im.resize((814, 1080))
                img.paste(im.crop(box).resize((tw, th)), (130 + k * tw, y + 20))
            d.text((130 + k * tw + 4, y + 2), cap, fill=(200, 200, 200), font=font)
    img.save(out)


def rec_moments(i, x, sd):
    v, te, tf = rec_times(x)
    out = []
    for cap, t in (('0.5 s', te - 0.5), ('1 s', te), ('middle', (te + tf) / 2), ('end', tf)):
        q = os.path.join(sd, f'rec_{i}_{t:.2f}.png')
        grab(v, max(t, 0), q)
        out.append((cap, q))
    return out


def text_check_ok(v):
    return v is None or 'error' in v or (v['unexplained'] <= REVIEW_BLOB and v['better'] >= 0)


def text_check_note(v):
    if v is None or 'error' in v:
        return 'TEXT CHECK: not possible here (judge the bubble yourself)'
    if text_check_ok(v):
        return 'TEXT CHECK: passes (the game font renders the fix as the recording shows it)'
    if v['unexplained'] > REVIEW_BLOB:
        return (f"TEXT CHECK: FAILS: the recording's bubble has text this fix does not have ({v['unexplained']} px): "
                'a dropped mark (、 。 ―― ……), bracket or character; read the bubble again')
    return 'TEXT CHECK: FAILS: the current text fits the recording better than this fix'


def cmd_shots(sec):
    name, sid, lines = section(sec)
    st = load_state(sid)
    d = workspace(sid)
    sd = os.path.join(d, 'shots')
    by = {x['scenario_id']: x for x in lines}
    orig, fixes = [], []
    for k, e in st['lines'].items():
        i = int(k)
        if e.get('decision') or not in_part(i):
            continue
        if not rec_times(by[i]) or by[i].get('video'):
            continue
        if not e.get('shot'):
            orig.append(i)
        f = e['fixes'][-1] if e['fixes'] else None
        if f and f['status'] == 'proposed' and not f.get('shot'):
            fixes.append((i, f))
            if not os.path.exists(os.path.join(sd, f'orig_{i}_full.png')):
                orig.append(i)
    orig = sorted(set(orig))
    if not orig and not fixes:
        print('nothing pending: flag a line or propose a fix first (a reopened line keeps its sheet; propose a fix to see it)')
        return
    # one page per line: a line played after another in the same page starts from that one's card and motion (a motion
    # carried over from the previous fix showed on 1012:115), which the real playback never does
    pages = [{'name': 'orig', 'ids': [i], 'patch': {}} for i in orig]
    pages += [{'name': 'fixes', 'ids': [i], 'patch': {str(i): f['set']}} for i, f in fixes]
    job = os.path.join(d, 'job.json')
    json.dump({'sid': sid, 'file': name, 'out': sd, 'pages': pages}, open(job, 'w', encoding='utf-8'))
    r = render(job)
    if r.returncode:
        print('render problems:', (r.stdout + r.stderr).strip()[-1500:])
    for i in orig:
        v, te, tf = rec_times(by[i])
        rec = [os.path.join(sd, f'rec_{i}_{k}.png') for k in ('early', 'full')]
        grab(v, te, rec[0]) and grab(v, tf, rec[1])
        out = os.path.join(sd, f'line_{i}.png')
        sheet([('RECORDING (truth)', rec), ('VIEWER (current data)', [os.path.join(sd, f'orig_{i}_{k}.png') for k in ('early', 'full')])],
              out, f'#{i}  top: 1 s into the line   bottom: end of the line')
        st['lines'][str(i)]['shot'] = out
        face_sheet(i, by[i], rec_moments(i, by[i], sd),
                   [('VIEWER now', [('1 s', os.path.join(sd, f'orig_{i}_early.png')),
                                    ('end', os.path.join(sd, f'orig_{i}_full.png'))])],
                   out[:-4] + '_face.png', f'#{i} faces')
        print(f'#{i}: {out}  details: {out[:-4]}_detail.png  faces: {out[:-4]}_face.png')
    for i, f in fixes:
        n = f['n']
        for k in ('early', 'full'):
            p = os.path.join(sd, f'fixes_{i}_{k}.png')
            if os.path.exists(p):
                os.replace(p, os.path.join(sd, f'fix{n}_{i}_{k}.png'))
        rec = [os.path.join(sd, f'rec_{i}_{k}.png') for k in ('early', 'full')]
        out = os.path.join(sd, f'line_{i}_fix{n}.png')
        sheet([('RECORDING (truth)', rec),
               ('VIEWER now', [os.path.join(sd, f'orig_{i}_{k}.png') for k in ('early', 'full')]),
               (f'VIEWER with fix {n}', [os.path.join(sd, f'fix{n}_{i}_{k}.png') for k in ('early', 'full')])],
              out, f'#{i} fix {n}: ' + ', '.join(f'{k}={v!r}'[:60] for k, v in f['set'].items()))
        st['lines'][str(i)]['fixes'][n - 1]['shot'] = out
        face_sheet(i, by[i], rec_moments(i, by[i], sd),
                   [('VIEWER now', [('1 s', os.path.join(sd, f'orig_{i}_early.png')),
                                    ('end', os.path.join(sd, f'orig_{i}_full.png'))]),
                    (f'fix {n}', [('1 s', os.path.join(sd, f'fix{n}_{i}_early.png')),
                                  ('end', os.path.join(sd, f'fix{n}_{i}_full.png'))])],
                   out[:-4] + '_face.png', f'#{i} fix {n} faces: {f["set"].get("motion", "(motion unchanged)")}')
        note = ''
        if 'msg_text' in f['set']:
            v = text_verdict(by[i], f['set']['msg_text'])
            st['lines'][str(i)]['fixes'][n - 1]['text_check'] = v
            note = '  ' + text_check_note(v)
        print(f'#{i} fix {n}: {out}  details: {out[:-4]}_detail.png  faces: {out[:-4]}_face.png{note}')
    save_state(sid, st)


def cmd_choice(sec, i):
    """The choice screen of a choice line on the recording (2026-11-24, 3011:278's test reviewer could not find the
    times for frames): for each option, a strip from the end of the line to the start of the line it leads to, when
    that line was recorded after it in the same video (a replay of every option plays one, reloads, plays the next).
    The labels sit over the slider; the reply bubble opens once an option is picked."""
    name, sid, lines = section(sec)
    by = {x['scenario_id']: x for x in lines}
    x = line_by_id(lines, int(i))
    br = x['branch_list']
    if len(br) < 2:
        sys.exit(f'#{i} is not a choice')
    seen = []
    for c in ((x.get('_src') or {}).get('copies') or [{'video': (x.get('_src') or {}).get('video'), 't': (x.get('_src') or {}).get('t')}]):
        y = dict(x, _src={**(x.get('_src') or {}), 'video': c.get('video'), 't': c.get('t')})
        rt = rec_times(y)
        if rt:
            seen.append(rt)
    if not seen:
        sys.exit(f'#{i} has no recording time')
    for k, b in enumerate(br, 1):
        lab, rep = one_line(b.get('msg_quote_subject')), one_line(b.get('msg_quote'))
        to = nxt(b)
        tgt = by.get(to) if isinstance(to, int) else None
        print(f'option {k}: data label 「{lab}」 reply 『{rep}』 -> #{to}')
        done = False
        for v, te, tf in seen:
            ts = [cc.get('t') for cc in (((tgt or {}).get('_src') or {}).get('copies') or [(tgt or {}).get('_src') or {}])
                  if cc.get('video') == v and cc.get('t') is not None and cc['t'] > tf]
            if ts:
                t1 = min(ts)
                if t1 - tf > 40:
                    continue
                print(f'  {v} {tf:.2f}-{t1:.2f} s (the end of #{i} to the start of #{to}):')
                cmd_frames(v, f'{tf:.2f}', f'{t1:.2f}', '12')
                done = True
                break
        if not done:
            v, te, tf = seen[0]
            print(f'  #{to} was not recorded right after #{i}: the 12 s after the line instead ({v} {tf:.2f}-{tf + 12:.2f} s):')
            cmd_frames(v, f'{tf:.2f}', f'{tf + 12:.2f}', '12')


def cmd_frames(video, t0, t1, n='12'):
    """A strip of the recording between two times: n frames, evenly spaced, with their times (what happened between
    two lines; a moment the line sheets did not catch)."""
    from PIL import Image, ImageDraw, ImageFont
    t0, t1, n = float(t0), float(t1), max(2, int(n))
    d = os.path.join(REVIEW, 'frames')
    os.makedirs(d, exist_ok=True)
    W, H, HEAD, cols = 271, 360, 26, 6
    font = ImageFont.truetype('meiryo.ttc', 16)
    times = [t0 + (t1 - t0) * k / (n - 1) for k in range(n)]
    rows = (n + cols - 1) // cols
    img = Image.new('RGB', (cols * W, rows * (H + HEAD)), (30, 30, 30))
    dr = ImageDraw.Draw(img)
    for k, t in enumerate(times):
        f = os.path.join(d, f'{video}_{t:.2f}.png')
        x, y = (k % cols) * W, (k // cols) * (H + HEAD)
        dr.text((x + 4, y + 3), f'{video} {t:.2f}s', fill=(255, 220, 120), font=font)
        if grab(video, t, f):
            img.paste(Image.open(f).convert('RGB').resize((W, H)), (x, y + HEAD))
    out = os.path.join(d, f'strip_{video}_{t0:.1f}-{t1:.1f}.png')
    img.save(out)
    print(out)
    print('one frame at full size: ' + ', '.join(os.path.join(d, f'{video}_{t:.2f}.png') for t in times[:2]) + ', ...')
    return out


# ---- atlases: what a model's expressions and a family's outfits look like ----

ATLAS = os.path.join(REVIEW, 'atlas')
BOOT = (1019, 'ch001_s1019.json', 11)        # any line: the viewer needs one played before it renders a model alone
FACE_CROP = (200, 230, 614, 700)             # head and shoulders of a centred card in the 814 x 1080 panel
BODY_CROP = (60, 120, 754, 1080)


def acts(model):
    """A model's act motions: every act, and the loop-only ones (act_<x>_w with no act_<x>, the idle loop act_normal_w
    left out). The controller enters those from Any State like any act (ac_<id>.prefab, layer 0: prisonguard01's
    act_egao_w, mimi01's act_hohoemu_w / act_banzai_w / act_odoroku_w), and some faces exist only that way: 3022:97's
    smirk and 4311:93's small smile were matched by them (2026-11-23), after the list had left every _w file out."""
    p = os.path.join(PUB, 'live2d', model, 'motions')
    names = {n[:-len('.motion3.json')] for n in os.listdir(p) if '_act_' in n and n.endswith('.motion3.json')}
    plain = {n for n in names if not n.endswith('_w')}
    loop_only = {n for n in names if n.endswith('_w') and n[:-2] not in plain and not n.endswith('_act_normal_w')}
    return sorted(plain | loop_only)


def render_atlas(items):
    """items: [(file name, model, motion or None)]; renders those not cached into archive/review/atlas/."""
    os.makedirs(ATLAS, exist_ok=True)
    todo = [{'name': n, 'model': m, **({'motion': mo} if mo else {})} for n, m, mo in items
            if not os.path.exists(os.path.join(ATLAS, n + '.png'))]
    if todo:
        job = os.path.join(ATLAS, f'job_{os.getpid()}.json')     # two reviewers may render the atlas at once
        json.dump({'sid': BOOT[0], 'file': BOOT[1], 'out': ATLAS, 'pages': [], 'atlas': {'line': BOOT[2], 'items': todo}},
                  open(job, 'w', encoding='utf-8'))
        r = render(job)
        if r.returncode:
            print('render problems:', (r.stdout + r.stderr).strip()[-800:])


def tiles(entries, crop, tile, cols, rows, out_base, title):
    """entries: [(image path, label)] -> pages of labelled tiles; returns the page paths."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('meiryo.ttc', 17)
    big = ImageFont.truetype('meiryo.ttc', 22)
    tw, th = tile
    per = cols * rows
    pages = []
    for k in range(0, len(entries), per):
        part = entries[k:k + per]
        n_rows = (len(part) + cols - 1) // cols
        img = Image.new('RGB', (cols * tw, 36 + n_rows * (th + 26)), (30, 30, 30))
        d = ImageDraw.Draw(img)
        d.text((8, 6), f'{title}  (page {k // per + 1} of {(len(entries) + per - 1) // per})', fill=(255, 255, 255), font=big)
        for j, (p, label) in enumerate(part):
            x, y = (j % cols) * tw, 36 + (j // cols) * (th + 26)
            d.text((x + 4, y + 2), label, fill=(255, 220, 120), font=font)
            if os.path.exists(p):
                img.paste(Image.open(p).convert('RGB').crop(crop).resize((tw, th)), (x, y + 26))
        out = f'{out_base}_{k // per + 1}.png'
        img.save(out)
        pages.append(out)
    return pages


def cmd_faces(model):
    if model not in models():
        sys.exit(f'no model {model!r}')
    names = acts(model)
    render_atlas([(f'{model}__idle', model, None)] + [(n, model, n) for n in names])
    # each expression twice: 1 s in (the act) and 4 s in (the pose it holds, what the end of a line shows)
    entries = []
    for n, name, g in [(f'{model}__idle', "''", 'idle')] + [(n, act(n), gloss(act(n)).split(',')[0] or '?') for n in names]:
        entries += [(os.path.join(ATLAS, n + '.png'), f'{name} 1s'), (os.path.join(ATLAS, n + '__held.png'), f'({g}) held')]
    for p in tiles(entries, FACE_CROP, (230, 260), 6, 4, os.path.join(ATLAS, f'faces_{model}'),
                   f'{model}: expressions (motion AC_{model}_act_<name>): each 1 s in, then the pose it holds'):
        print(p)


def face_layers(model):
    """A model's face-layer motions (AC_<model>_face_<x>: eyes, brows and mouth over the body's act), the loop-only
    ones included as in acts(); cheek on/off toggles left out."""
    p = os.path.join(PUB, 'live2d', model, 'motions')
    names = {n[:-len('.motion3.json')] for n in os.listdir(p) if '_face_' in n and n.endswith('.motion3.json')}
    names = {n for n in names if 'cheek' not in n and '_face_option' not in n}
    plain = {n for n in names if not n.endswith('_w')}
    return sorted(plain | {n for n in names if n.endswith('_w') and n[:-2] not in plain})


def cmd_facelayers(model):
    """367 of 8,215 motions in chapters 0-3 carry a face layer (2026-11-23): faces no act shows (3031:78)."""
    if model not in models():
        sys.exit(f'no model {model!r}')
    names = face_layers(model)
    if not names:
        sys.exit(f'{model} has no face-layer motions')
    render_atlas([(f'{model}__idle', model, None)] + [(n, model, n) for n in names])
    entries = [(os.path.join(ATLAS, f'{model}__idle__held.png'), "'' (idle)")]
    entries += [(os.path.join(ATLAS, n + '__held.png'), n.split('_face_', 1)[1]) for n in names]
    for p in tiles(entries, FACE_CROP, (230, 260), 6, 4, os.path.join(ATLAS, f'facelayers_{model}'),
                   f'{model}: face layers (motion AC_{model}_face_<name>), on the idle body'):
        print(p)


def cmd_options(model):
    """A model's option layers (AC_<model>_face_option<NN>_on / _off: parts switched on or off, rem01's horn), each on
    the idle body, to find a part the recording lacks or adds (a collar, 3053; a choker, 3054)."""
    if model not in models():
        sys.exit(f'no model {model!r}')
    q = os.path.join(PUB, 'live2d', model, 'motions')
    names = sorted(n[:-len('.motion3.json')] for n in os.listdir(q) if '_face_option' in n and n.endswith('.motion3.json'))
    if not names:
        sys.exit(f'{model} has no option layers')
    render_atlas([(f'{model}__idle', model, None)] + [(n, model, n) for n in names])
    entries = [(os.path.join(ATLAS, f'{model}__idle__held.png'), "'' (idle)")]
    entries += [(os.path.join(ATLAS, n + '__held.png'), n.split('_face_', 1)[1]) for n in names]
    for t in tiles(entries, BODY_CROP, (260, 360), 6, 3, os.path.join(ATLAS, f'options_{model}'),
                   f'{model}: option layers (motion AC_{model}_face_<name>), on the idle body'):
        print(t)


MUSIC_VOTES, MUSIC_RATE = 30, 0.8    # a solid detection: votes over the segment, and votes per second (2026-11-24:
                                     # 1,173 segments; votes 15-786, median ~130; rate 0.2-23, median ~2.7)


def data_track(lines, x):
    """The music playing on line x by the data: the last bg_music set at or before it in file order (None after a
    stopbgm)."""
    cur = None
    for y in lines:
        m = y.get('bg_music') or ''
        if m:
            cur = None if 'stopbgm' in m else m
        if y is x:
            return cur
    return cur


def cmd_music(sec, i):
    """The music check for one line (2026-11-24, 3057:189's "comical music in a serious scene" flag, which screenshots
    cannot judge): the track the data plays, against the track bgm_music.json detected in each recording of the line,
    with its votes. AGREES: every sighting found the same track with solid votes. DIFFERS or NO DETECTION: escalate,
    with the numbers."""
    name, sid, lines = section(sec)
    x = line_by_id(lines, int(i))
    want = data_track(lines, x)
    det = json.load(open(os.path.join(DETECT, 'bgm_music.json'), encoding='utf-8'))
    s = x.get('_src') or {}
    sights = s.get('copies') or ([{'video': s.get('video'), 't': s.get('t')}] if s.get('video') else [])
    print(f'#{i}: the data plays {want or "no music"}')
    verdicts = []
    for c in sights:
        v, t = c.get('video'), c.get('t')
        d = det.get(v)
        if not d or t is None:
            print(f'  {v} {t}: this recording was not scanned for music')
            verdicts.append('none')
            continue
        segs = [g for g in d['segments'] if g['start'] - 0.5 <= t <= g['end'] + 0.5]
        quiet = [q for q in d.get('quiet', []) if q['start'] <= t <= q['end']]
        if not segs:
            what = ('silence' if any(q['silent'] for q in quiet) else 'unrecognised sound') if quiet else 'nothing detected'
            print(f'  {v} {t:.1f}: {what}')
            verdicts.append('quiet' if quiet and any(q['silent'] for q in quiet) and not want else 'none')
            continue
        for g in segs:
            rate = g['votes'] / max(g['end'] - g['start'], 1)
            solid = g['votes'] >= MUSIC_VOTES and rate >= MUSIC_RATE
            same = g['track'] == want
            print(f"  {v} {t:.1f}: {g['track']} ({g['start']:.0f}-{g['end']:.0f} s, {g['votes']} votes, {rate:.1f}/s"
                  f"{', solid' if solid else ', weak'}){'  = the data' if same else '  != the data'}")
            verdicts.append('agree' if same and solid else 'weak' if same else 'differ')
    if verdicts and all(v in ('agree', 'quiet') for v in verdicts):
        print('AGREES: the recording plays what the data plays: decide the music flag ok, quoting this line')
    elif any(v == 'differ' for v in verdicts):
        print('DIFFERS: the recording plays another track: escalate with these numbers')
    else:
        print('NO DETECTION (or a weak one): escalate with these numbers')


def cmd_outfits(fam):
    if fam == 'list':
        print(' '.join(sorted({family(m) for m in models()})))
        return
    ms = [m for m in sorted(models()) if family(m) == fam]
    if not ms:
        # 2026-11-23, 3021: the guard is family prisonguard, not guard
        near = sorted({family(m) for m in models() if fam.lower() in family(m).lower()})
        sys.exit(f'no family {fam!r}' + (f'; families containing it: {", ".join(near)}' if near else
                                         '; R outfits list prints every family'))
    render_atlas([(f'{m}__idle', m, None) for m in ms])
    for m in ms:
        print(m)
    for p in tiles([(os.path.join(ATLAS, f'{m}__idle.png'), m) for m in ms], BODY_CROP, (260, 360), 5, 3,
                   os.path.join(ATLAS, f'outfits_{fam}'), f'{fam}: outfits (character model ids)'):
        print(p)


# ---- lists ----

def cmd_motions(model):
    p = os.path.join(PUB, 'live2d', model, 'motions')
    if not os.path.isdir(p):
        sys.exit(f'no model {model!r}')
    for n in acts(model):
        loop = ', a loop-only expression: use the name as it is' if n.endswith('_w') else ''
        print(f'{n}  ({gloss(act(n)) or "?"}{loop})')
    print(f"(and '' for the idle pose)")


def cmd_bgs(sec):
    name, sid, lines = section(sec)
    here = collections.Counter(x['bg_picture'] for x in lines if x.get('bg_picture'))
    print('in this section:', ', '.join(f'{k} ({v} lines)' for k, v in here.most_common()))
    ch = name.split('_')[0]
    other = collections.Counter()
    for p in glob.glob(os.path.join(ANN, f'{ch}_s*.json')):
        if p.endswith('.videos.json'):
            continue
        for x in json.load(open(p, encoding='utf-8')):
            if x.get('bg_picture') and x['bg_picture'] not in here:
                other[x['bg_picture']] += 1
    print('elsewhere in the chapter:', ', '.join(k for k, _ in other.most_common()))


def cmd_status(sec):
    name, sid, lines = section(sec)
    st = load_state(sid)
    mine = {k: e for k, e in st['lines'].items() if in_part(k)}
    for k, e in sorted(mine.items(), key=lambda kv: int(kv[0])):
        fl = '; '.join(f'{f["kind"]}: {f["why"]}' for f in e['flags'])
        fx = ' | '.join(f'fix{f["n"]} {f["status"]}{" (shot)" if f.get("shot") else ""}' for f in e['fixes'])
        dec = e['decision'] and f'{e["decision"]["what"]}: {e["decision"]["note"]}'
        if not dec and any(f['status'] == 'accepted' for f in e['fixes']):
            dec = f'UNDECIDED (a fix accepted; still open: {", ".join(uncovered(e))})'
        print(f'#{k}: {fl}\n    shot: {"yes" if e.get("shot") else "no"}  {fx}  -> {dec or "UNDECIDED"}')
    # the counts the report asks for, by line (a line with two accepted fixes is one accepted line)
    c = collections.Counter((e['decision'] or {}).get('what', 'undecided') for e in mine.values())
    acc = sum(any(f['status'] == 'accepted' for f in e['fixes']) for e in mine.values())
    items = st.get('items') or {}
    its = [it for it in open_items(name, lines) if in_part(it['id'])]
    print(f'counts{" (your part)" if PART else ""}: {len(mine)} lines flagged '
          f'({sum(len(e["flags"]) for e in mine.values())} flags); decided ok {c["ok"]}, accept {c["accept"]}, approx '
          f'{c["approx"]}, escalate {c["escalate"]}, reject {c["reject"]}, undecided {c["undecided"]}; lines with an '
          f'accepted fix {acc}; effect items with a verdict {sum(it["key"] in items for it in its)}, left '
          f'{sum(it["key"] not in items for it in its)}')


def cmd_export(sec):
    name, sid, lines = section(sec)
    st = load_state(sid)
    by = {x['scenario_id']: x for x in lines}
    out = []
    for k, e in sorted(st['lines'].items(), key=lambda kv: int(kv[0])):
        acc = [f for f in e['fixes'] if f['status'] == 'accepted']      # (a line escalated after a fix keeps it)
        if not acc:
            continue
        x = by[int(k)]
        s = x['_src']
        c = (s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}])[0]
        approx = (e.get('decision') or {}).get('what') == 'approx'
        out.append({'section': name, 'scenario_id': x['scenario_id'], 'video': c['video'], 't': round(c['t'], 2),
                    'set': acc[-1]['set'], 'tag': 'review-approx' if approx else 'review',
                    'reason': (f'review, closest face, not exact ({e["decision"]["note"]})' if approx else
                               f'review ({acc[-1]["why"]})') + f'; checked on {os.path.relpath(acc[-1]["shot"], ROOT)}'})
    p = os.path.join(workspace(sid), 'overrides_proposed.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{len(out)} entries: {p}')
    esc = [{'id': int(k), 'flags': e['flags'], 'note': e['decision']['note'], 'sheets': [e.get('shot')] + [f.get('shot') for f in e['fixes']]}
           for k, e in sorted(st['lines'].items(), key=lambda kv: int(kv[0])) if (e.get('decision') or {}).get('what') == 'escalate']
    p = os.path.join(workspace(sid), 'escalated.json')
    json.dump(esc, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{len(esc)} escalated: {p}')
    export_items(name, sid, st, lines)
    left = [it for it in open_items(name, lines) if it['key'] not in (st.get('items') or {})]
    if left:
        print(f'{len(left)} items without a verdict (events / effects list them)')


# ---- the pipeline's leftovers: items no measured rule decided (2026-11-22) ----

DETECT = os.path.join(ROOT, 'archive', 'detect')
EFFECT_WORDS = ('title transition', 'battle', 'flash02', 'flash01', 'none', 'unclear')


def overlay(name):
    p = os.path.join(DETECT, name)
    return json.load(open(p, encoding='utf-8'))['lines'] if os.path.exists(p) else {}


def effect_names():
    """The effect library's names (fx_templates.npz), the words a flash / white / sound verdict may use."""
    import numpy as np
    z = np.load(os.path.join(ROOT, 'archive', 'calibration', 'fx_templates.npz'), allow_pickle=True)
    return sorted({str(n).split('|')[0] for n in z['names'] if str(n).startswith('fx_')})


def line_of(lines, key):
    """The line a line key (video|t) or sighting key names: its own key or one of its copies."""
    v, t = key.rsplit('|', 1)
    t = float(t.split('@')[0])
    for x in lines:
        s = x.get('_src') or {}
        for c in [{'video': s.get('video'), 't': s.get('t')}] + (s.get('copies') or []):
            if c.get('video') == v and c.get('t') is not None and abs(c['t'] - t) < 0.02:
                return x
    return None


def open_items(name, lines):
    """[{n, kind, key, id, video, t, what}] of the section's items the pipeline left: quake events without a verdict
    (or held), flash onsets / white runs / sound lines unreviewed or unclear, fog labels with no fog decision."""
    out = []
    for v in overlay('quake_review.json').values():
        if v['section'] == name:
            for e in v['events']:
                if (e.get('review') or {}).get('verdict') in (None, 'hold'):
                    out.append({'kind': 'quake', 'key': e['event'], 'id': v['scenario_id'], 'ax': e['ax'], 't': e['t'],
                                'video': e['event'].rsplit('|', 1)[0],
                                'what': f"p2p {e.get('p2p')}, {e.get('nframes')} frames, axis {e['ax']}"})
    for v in overlay('fx_flash_review.json').values():
        if v['section'] == name:
            for o in v['evidence'].get('onsets', []):
                if not o.get('review'):
                    out.append({'kind': 'flash', 'key': o['key'], 'id': v['scenario_id'], 't': o['onset'],
                                'video': o['sighting'].rsplit('|', 1)[0],
                                'what': f"{v['evidence']['rule'].split(' ')[0]} onset, whole panel {o.get('whole_panel')}"})
    for k, v in overlay('fx_white_review.json').items():
        if v['section'] == name and v.get('status') in ('unreviewed', 'unclear'):
            r = v['evidence']['runs'][0]
            out.append({'kind': 'white', 'key': k, 'id': v['scenario_id'], 'video': r['sighting'].rsplit('|', 1)[0],
                        't': r['t'], 'what': f"white run of {r['run']} frames (peak {r['peak']})"})
    for k, v in overlay('fx_sound_review.json').items():
        if v['section'] == name and v.get('status') == 'unreviewed':
            ev = v['evidence']
            out.append({'kind': 'sound', 'key': k, 'id': v['scenario_id'], 'video': ev['sighting'].rsplit('|', 1)[0],
                        't': ev['onset'], 'what': f"se {v['se']}; best library match {(ev.get('top') or [['?']])[0][0]}"})
    fog = overlay('fog.json')
    for x in lines:
        s = x.get('_src') or {}
        k = f"{s.get('video')}|{s.get('t')}"
        if 'black_fog' in str(s.get('effect', '')) and k not in fog:
            out.append({'kind': 'fog', 'key': k, 'id': x['scenario_id'], 'video': s['video'], 't': s['t'],
                        'what': 'fog label: the black fog over the scene, or a black screen with a card?'})
    # the fog's state on every line that carries it (2026-11-23): review_commands.py writes state 0 (light) on every episode
    # line, but some episodes close to black (3022:93-96: the cards swallowed, the client's _b after trigger "1") or end
    # with the card lit on plain black and no fog (3022:97); nothing asked how dark an episode gets
    for x in lines:
        s = x.get('_src') or {}
        m = re.search(r'playfxstate,adv_ef_black_fog,(\d+)', ' '.join(x.get('command') or []))
        if m and s.get('video'):
            out.append({'kind': 'fogstate', 'key': f"{s['video']}|{s['t']}@fogstate", 'id': x['scenario_id'],
                        'video': s['video'], 't': s['t'], 'state': int(m.group(1)),
                        'what': f"the fog's state (data: {m.group(1)}): light = the scene shows through the dark; dense = "
                                f"it closes to black and swallows the characters; black = a character lit on plain black, "
                                f"no fog"})
    out.sort(key=lambda it: (it['id'], it['kind'], it['t']))
    for n, it in enumerate(out, 1):
        it['n'] = n
    return out


def cmd_prefill(sec):
    """Flags for what the pipeline held for this stage: text fixes held for review (fix 1 = the corrected text), fog
    labels with no decision (bg), and the manual pass's hints (archive/detect/review_hints.json, 2026-11-23: {"lines":
    {line key: {section, kind, why}}}, lines a person left for a per-line look, e.g. a speaker's cast the chapter-wide
    fix did not cover). A line flagged before keeps its flags; a hint adds its flag once."""
    name, sid, lines = section(sec)
    st = load_state(sid)
    n_text = n_fog = n_hint = 0
    for k, v in overlay('text_fix.json').items():
        rv = v.get('review') or []
        if str(v.get('section')) != str(sid) or v['apply'] or 'dash' in rv or any(':' in str(r) for r in rv):
            continue
        x = line_of(lines, k)
        if not x or str(x['scenario_id']) in st['lines']:
            continue
        st['lines'][str(x['scenario_id'])] = {
            'flags': [{'kind': 'text', 'by': 'prefill', 'why': f"pipeline: text fix held for review ({'+'.join(map(str, rv))}): "
                                                              f"{', '.join(v.get('edits') or [])}"}],
            'fixes': [{'n': 1, 'set': {'msg_text': v['final']}, 'status': 'proposed', 'shot': None,
                       'why': "the text stage's correction (text_fix.py), held for review: compare it with the bubble"}],
            'decision': None}
        n_text += 1
    for it in open_items(name, lines):
        if it['kind'] == 'fog' and str(it['id']) not in st['lines']:
            st['lines'][str(it['id'])] = {'flags': [{'kind': 'bg', 'by': 'prefill', 'why': 'pipeline: fog label with no '
                                                     f'decision. Decide it with: verdict {sid} #{it["n"]} fog|black (effects '
                                                     'shows its frames)'}], 'fixes': [], 'decision': None}
            n_fog += 1
    for k, v in overlay('review_hints.json').items():
        if str(v.get('section')) != str(sid):
            continue
        x = line_of(lines, k)
        if not x:
            continue
        e = st['lines'].setdefault(str(x['scenario_id']), {'flags': [], 'fixes': [], 'decision': None})
        why = 'manual pass: ' + v['why']
        if not any(f.get('why') == why for f in e['flags']):
            e['flags'].append({'kind': v.get('kind', 'cast'), 'by': 'prefill', 'why': why})
            n_hint += 1
    save_state(sid, st)
    print(f'prefilled {n_text} text flags (each with its proposed fix), {n_fog} fog flags and {n_hint} manual-pass hints')


def cmd_events(sec):
    name, sid, lines = section(sec)
    items = [it for it in open_items(name, lines) if it['kind'] == 'quake' and in_part(it['id'])]
    if not items:
        print('no quake events left for review in', name)
        return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
    import detect_quake
    d = os.path.join(workspace(sid), 'shots')
    print('references (what a card quake looks like, and what is not one):',
          os.path.join(ROOT, detect_quake._sheet(detect_quake.REFS, os.path.join(d, 'events_ref.jpg'))))
    for i in range(0, len(items), 12):
        rows = [(it['video'], it['t'], it['ax'], f"#{it['n']} line {it['id']} {it['t']:.2f}") for it in items[i:i + 12]]
        print('sheet:', os.path.join(ROOT, detect_quake._sheet(rows, os.path.join(d, f'events_{i // 12:02d}.jpg'))))
    print('Each tile is one band of the picture per frame, stacked down in time (the red tick: the event). A quake is a '
          'zigzag of the whole picture across the band, as in the references. Decide each: '
          f'verdict {sid} #<n> accept|reject "<what the tile shows>"')
    for it in items:
        print(f"  #{it['n']}  line {it['id']}  {it['key']}  {it['what']}")


def cmd_effects(sec):
    name, sid, lines = section(sec)
    items = [it for it in open_items(name, lines) if it['kind'] != 'quake' and in_part(it['id'])]
    if not items:
        print('no effect items left for review in', name)
        return
    for it in items:
        t0, span = (it['t'], 3.0) if it['kind'] in ('fog', 'fogstate') else (it['t'] - 0.4, 1.6)
        print(f"#{it['n']}  {it['kind']}  line {it['id']}  {it['key']}  {it['what']}")
        cmd_frames(it['video'], f'{t0:.2f}', f'{t0 + span:.2f}', '12')
    print('verdicts: fog: fog | black; fogstate: light | dense | black; flash, white, sound: one of', ', '.join(EFFECT_WORDS), 'or a library effect:',
          ', '.join(effect_names()))


def cmd_verdict(sec, item, verdict, note):
    name, sid, lines = section(sec)
    it = next((x for x in open_items(name, lines) if item.lstrip('#') == str(x['n']) or item == x['key']), None)
    if not it:
        sys.exit(f'{item}: not an open item of {name} (events / effects list them)')
    ok = {'quake': ('accept', 'reject'), 'fog': ('fog', 'black'), 'fogstate': ('light', 'dense', 'black')}.get(it['kind'])
    if ok and verdict not in ok:
        sys.exit(f"a {it['kind']} verdict is one of {ok}")
    if not ok and not all(v in EFFECT_WORDS or v in effect_names() for v in verdict.split('+')):
        sys.exit(f'{verdict}: not a library effect nor one of {EFFECT_WORDS} (effects lists them)')
    st = load_state(sid)
    st.setdefault('items', {})[it['key']] = {'kind': it['kind'], 'id': it['id'], 'verdict': verdict, 'note': note}
    if it['kind'] == 'fog' and str(it['id']) in st['lines']:
        st['lines'][str(it['id'])]['decision'] = {'what': 'ok', 'note': f'fog verdict: {verdict} ({note})'}
    save_state(sid, st)
    print(f"#{it['n']} {it['kind']} {it['key']}: {verdict}")


def export_items(name, sid, st, lines=None):
    """The item verdicts as the tools' inputs (candidates for the stronger model to check): quake_verdicts.json for
    detect_quake.py review --verdicts, effect_verdicts.json for fx_review.py --verdicts, fog_verdicts.json for
    fog_episodes.py --review."""
    items = st.get('items') or {}
    by = collections.defaultdict(dict)
    for k, v in items.items():
        by[v['kind']][k] = [v['verdict'], f"review_lines ({v['note']})"]
    outs = {'quake_verdicts.json': by['quake'],
            'effect_verdicts.json': {**by['flash'], **by['white'], **by['sound']},
            'fog_verdicts.json': {'lines': {k: {'section': name, 'scenario_id': items[k]['id'], 'fog': v[0] == 'fog',
                                                'reason': v[1]} for k, v in by['fog'].items()}}}
    # fog states as lines.json entries (the stronger model checks them on a continuous playback, then merges them): dense
    # sets trigger 1 (the client's _b: a fog already on closes to about 0.01), black drops the fog (the first line without
    # it clears it) and sets the plain black background, light sets 0 where the data has another state
    by_id = {x['scenario_id']: x for x in lines or []}
    states = []
    for k, v in items.items():
        x = by_id.get(v['id'])
        if v['kind'] != 'fogstate' or not x:
            continue
        cmd = list(x['command'])
        want = {'light': '0', 'dense': '1'}.get(v['verdict'])
        new = [re.sub(r'(<br>)?playfxstate,adv_ef_black_fog,\d+(<br>)?',
                      lambda m: (f'{m.group(1) or ""}playfxstate,adv_ef_black_fog,{want}{m.group(2) or ""}' if want else
                                 ('<br>' if m.group(1) and m.group(2) else '')), c) for c in cmd]
        sets = {'command': new} if new != cmd else {}
        if v['verdict'] == 'black' and x.get('bg_picture') != 'adv_bg001_black':
            sets['bg_picture'] = 'adv_bg001_black'
        if sets:
            s = x['_src']
            c = (s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}])[0]
            states.append({'section': name, 'scenario_id': x['scenario_id'], 'video': c['video'], 't': round(c['t'], 3),
                           'set': sets, 'tag': 'review', 'reason': f"review (fog state {v['verdict']}: {v['note']})"})
    outs['fog_state_overrides.json'] = states
    for f, o in outs.items():
        p = os.path.join(workspace(sid), f)
        json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f"{len(o.get('lines', o) if isinstance(o, dict) else o)} item verdicts: {p}")


def main():
    a = [x[1:] if x[:1] == '#' and x[1:].isdigit() else x for x in sys.argv[1:]]     # '#12' as 12 (3041's reviewer)
    if len(a) < 2:
        sys.exit(__doc__)
    cmd = a[0]
    if cmd == 'script': cmd_script(a[1])
    elif cmd == 'flag' and len(a) == 5: cmd_flag(a[1], a[2], a[3], a[4])
    elif cmd == 'shots': cmd_shots(a[1])
    elif cmd == 'motions': cmd_motions(a[1])
    elif cmd == 'outfits': cmd_outfits(a[1])
    elif cmd == 'faces': cmd_faces(a[1])
    elif cmd == 'facelayers': cmd_facelayers(a[1])
    elif cmd == 'frames' and len(a) >= 4: cmd_frames(*a[1:5])
    elif cmd == 'brief': print(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'review_brief.md'), encoding='utf-8').read().replace('<SEC>', a[1]))
    elif cmd == 'bgs': cmd_bgs(a[1])
    elif cmd == 'fix' and len(a) >= 4: cmd_fix(a[1], a[2], a[3:])
    elif cmd == 'decide' and len(a) == 5: cmd_decide(a[1], a[2], a[3], a[4])
    elif cmd == 'decide' and len(a) == 7 and a[5] == '--fix': cmd_decide(a[1], a[2], a[3], a[4], a[6])
    elif cmd == 'parts': cmd_parts(a[1])
    elif cmd == 'choice' and len(a) == 3: cmd_choice(a[1], a[2])
    elif cmd == 'music' and len(a) == 3: cmd_music(a[1], a[2])
    elif cmd == 'options': cmd_options(a[1])
    elif cmd == 'status': cmd_status(a[1])
    elif cmd == 'reopen' and len(a) in (3, 4): cmd_reopen(*a[1:4])
    elif cmd == 'export': cmd_export(a[1])
    elif cmd == 'prefill': cmd_prefill(a[1])
    elif cmd == 'events': cmd_events(a[1])
    elif cmd == 'effects': cmd_effects(a[1])
    elif cmd == 'verdict' and len(a) == 5: cmd_verdict(a[1], a[2], a[3], a[4])
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
