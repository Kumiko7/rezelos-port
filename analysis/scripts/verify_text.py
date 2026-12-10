"""Verify dialogue text by rendering it with the game's own font and comparing with the frame.

For a line (video, t) the full text is on screen some time after t. The candidate string is laid
out exactly like the viewer's TMPText (viewer/src/unityui.js: wrap, auto-size, 1.35 em pitch,
vertical middle) inside the adv_tell_chara / adv_tell_system text box (geometry from the
adv_in_game_ui prefab through the SafeFrame scale 0.75), every glyph is drawn from the extracted
atlas, and each glyph's window in the frame is scored against its render. Confusable substitutes
(small/large kana, dakuten, 一/ー, 間/聞, ...), deleted characters, added/removed brackets and the
line's other readings (OCR of other sightings, server text) are then tried, and one that fits the
frame clearly better than the current string replaces it (a "margin" test on the pixels where the
two renders differ).

usage (run with .venv/Scripts/python.exe -I -X utf8):
  verify_text.py lines  <section:index> | <text substring> ... [--native]   verify and print lines
  verify_text.py run    <out.json> [--keys keys.json] [--sections 1002,1003] [--native] [--workers N]
  verify_text.py sheet  <result.json> <out.png> [--verdict corrected] [--n 20] [--seed 1]

Method, constants and results: docs/notes/d2-text-verify.md.
"""
import json, os, re, subprocess, sys, time
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
from thought_text import variants as thought_variants

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
FONT_DIR = os.path.join(ROOT, 'viewer', 'public', 'fonts')
REC = os.path.join(ROOT, 'archive', 'recordings')
REC_SB = os.path.join(ROOT, 'archive', 'recordings_sb')
UNITS = os.path.join(ROOT, 'archive', 'ocr_units')
ANNOTATED = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'

# ---- geometry -----------------------------------------------------------------------------------
# The game screen is 1080x1440 (3:4). Its GUI is a 1080x1920 design frame scaled 0.75 and centred
# (viewer/src/player.js: k = min(W/1080, H/1920)). Text boxes are in GUI units, walked from the
# adv_in_game_ui prefab with the viewer's rectIn: root_tell sits 325 below the top, txt_tell 76 above
# its centre, pivot (0.5, 1): top-left (140, 249) in the GUI frame for adv_tell_chara, (140, 215) for
# adv_tell_system.
GUI_K, GUI_X, GUI_Y = 0.75, 135.0, 0.0
PANEL_W, PANEL_H = 1080, 1440
PANELS = {
    # adv_tell_chara/txt_tell: FOT-NewRodinProN-DB, auto-size 24..40, line spacing -24, middle-left, dark text
    'chara': dict(x=140.0, y=249.0, w=800.0, h=136.0, size=40.0, auto=True, min=24.0, spacing=-24.0, dark=True),
    # adv_tell_system/txt_tell: same font, fixed 40, middle-left, white text
    'system': dict(x=140.0, y=215.0, w=800.0, h=150.0, size=40.0, auto=False, min=40.0, spacing=-24.0, dark=False),
    # a choice (2026-11-25, verify_choices.py): the reply bubble (adv_tell_large_*/txt_tell: fixed 40, 810 wide, middle-left,
    # centred in root_position) and the option labels (root_subaru_*/txt_tell: 40, centred in a 350 x 50 row, no wrap).
    # A label already read is grey (norm: its ink scaled up), and its panel's lower left corner holds the 既読 badge or
    # the pink corner (mask: native px, x0, y0, x1, y1, left out of both the ink and the render)
    # (h: 176 of the area's 207, about the same middle: the bubble's edges are in the rest; floor: the scene's card shows
    # faintly through the bubble)
    'reply': dict(x=135.0, y=529.0, w=810.0, h=176.0, size=40.0, auto=False, min=40.0, spacing=-30.0, dark=True,
                  pad=(12, 14, 4, 4), floor=0.3),
    'label_l': dict(x=112.0, y=1204.0, w=350.0, h=50.0, size=40.0, auto=False, min=40.0, spacing=0.0, dark=True, center=True,
                    nowrap=True, pad=(4, 4, 4, 4), norm=True, floor=0.2, mask=(195, 924, 246, 960)),
    'label_r': dict(x=618.0, y=1204.0, w=350.0, h=50.0, size=40.0, auto=False, min=40.0, spacing=0.0, dark=True, center=True,
                    nowrap=True, pad=(4, 4, 4, 4), norm=True, floor=0.2, mask=(585, 924, 630, 960)),
}


def kind_of(line):
    return line.get('kind') or ('chara' if line['speaker'] else 'system')


KINSOKU = '、。」』）！？…ー'


class Geom:
    """Panel (1080x1440) coordinates -> frame pixels of the grabbed image: x = ox + X*fx, y = oy + Y*fy."""

    def __init__(self, fx, fy, ox, oy, crop):
        self.fx, self.fy, self.ox, self.oy, self.crop = fx, fy, ox, oy, crop   # crop: ffmpeg crop filter or None

    @property
    def f(self):
        return (self.fx + self.fy) / 2


G_NATIVE = Geom(1.0, 1.0, 0.0, 0.0, None)                       # recordings_sb: 1080x1440, 60 fps
G_SB = Geom(814 / 1080, 0.75, 0.0, 0.0, 'crop=814:1080:552:0')  # sb_* normalised: scale=814:1080 (not uniform)
# 01_-08_ (くりあ): the game screen is 810x1080 inside the 814-wide panel (uniform 0.75), 2 px in from the left of the panel crop plus a 1 px offset that the fit found (shift 1.0 in every verified line).
# Fitted on one video's lines and checked on the others (notes, "Geometry").
G_KURIA = Geom(0.75, 0.75, 3.0, 0.0, 'crop=814:1080:552:0')


REC_ST = os.environ.get('REZELOS_REC_ST', os.path.join(ROOT, 'archive', 'recordings_st'))
_ST = {}


def st_geometry(video):
    """The story channel's phone captures (864x1920 or 1080x2400): the text box is anchored to the top of the game area,
    78/2400 of the screen below its top, and drawn at straightbet's size on a screen 810 of its pixels wide
    (normalize_recording.py ST_W, ST_BAR)."""
    if video not in _ST:
        cap = cv2.VideoCapture(os.path.join(REC_ST, video[3:] + '.mp4'))
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        k = w / 810
        g = _ST[video] = Geom(k, k, -135 * k, 58.5 * k, None)
        g.size = (w, h)
    return _ST[video]


def geometry(video, native):
    if video.startswith('st_') and native:
        return st_geometry(video)
    if video.startswith(('sb_', 'st_')):
        return G_NATIVE if native else G_SB
    return G_KURIA


REC_SB_LATER = os.environ.get('REZELOS_REC_SB', os.path.join(ROOT, 'archive', 'recordings_sb'))


def video_path(video, native):
    if video.startswith('st_') and native:
        return os.path.join(REC_ST, video[3:] + '.mp4')
    if video.startswith('sb_') and native:
        p = os.path.join(REC_SB, video[3:] + '.mp4')
        return p if os.path.exists(p) else os.path.join(REC_SB_LATER, video[3:] + '.mp4')
    return os.path.join(REC, video + '.mp4')


def grab(video, times, native=False):
    """Frames (BGR) at the given times: native sb 1080x1440, or the 814x1080 panel crop."""
    g = geometry(video, native)
    path = video_path(video, native)
    w, h = getattr(g, 'size', None) or ((PANEL_W, PANEL_H) if g is G_NATIVE else (814, 1080))
    out = []
    for t in times:
        cmd = [FFMPEG, '-v', 'error', '-ss', f'{max(t, 0):.3f}', '-i', path, '-frames:v', '1']
        if g.crop:
            cmd += ['-vf', g.crop]
        cmd += ['-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
        raw = subprocess.run(cmd, capture_output=True).stdout
        out.append(np.frombuffer(raw, np.uint8).reshape(h, w, 3) if len(raw) == w * h * 3 else None)
    return out


# ---- font ---------------------------------------------------------------------------------------
class Font:
    def __init__(self, name='FOT-NewRodinProN-DB'):
        txt = open(os.path.join(FONT_DIR, name + '.fnt'), encoding='utf8').read()
        self.size = float(re.search(r'<info [^>]*size="([\d.]+)"', txt).group(1))
        self.line_height = float(re.search(r'lineHeight="([\d.]+)"', txt).group(1))
        self.chars = {}
        for m in re.finditer(r'<char id="(\d+)" x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" xoffset="([-\d.]+)" '
                             r'yoffset="([-\d.]+)" xadvance="([-\d.]+)"', txt):
            self.chars[int(m.group(1))] = (int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)),
                                           float(m.group(6)), float(m.group(7)), float(m.group(8)))
        self.atlas = np.array(Image.open(os.path.join(FONT_DIR, name + '.png')))[..., 3]
        self._cells = {}

    def adv(self, ch):
        c = self.chars.get(ord(ch))
        return c[6] if c else self.size

    def cell(self, ch):
        if ch not in self._cells:
            c = self.chars.get(ord(ch))
            self._cells[ch] = None if not c or c[2] == 0 else self.atlas[c[1]:c[1] + c[3], c[0]:c[0] + c[2]].astype(np.float32) / 255
        return self._cells[ch]


_FONT = None


def font():
    global _FONT
    if _FONT is None:
        _FONT = Font()
    return _FONT


# ---- layout: a port of TMPText.wrap / layout / reveal -------------------------------------------
def wrap(text, size, p, f):
    scale, lines = size / f.size, []
    for para in text.split('\n'):
        line, w = '', 0.0
        for ch in para:
            adv = f.adv(ch) * scale
            if w + adv > p['w'] and line and not p.get('nowrap'):
                if ch in KINSOKU:
                    line += ch; w += adv; continue
                lines.append(line); line, w = '', 0.0
            line += ch; w += adv
        lines.append(line)
    return lines


class Glyph:
    __slots__ = ('ch', 'x', 'y', 'sc', 'cell')

    def __init__(self, ch, x, y, sc, cell):
        self.ch, self.x, self.y, self.sc, self.cell = ch, x, y, sc, cell


def layout(text, kind):
    """Glyph quads in panel (1080x1440) pixels, the auto-fitted size and the wrapped lines."""
    p, f = PANELS[kind], font()
    size = p['size']
    while True:
        lines = wrap(text, size, p, f)
        lh = (f.line_height + p['spacing']) * (size / f.size)
        if (len(lines) - 1) * lh + size <= p['h'] + 0.5 or size <= p['min'] or not p['auto']:
            break
        size -= 0.25
    scale = size / f.size
    top = (p['h'] - ((len(lines) - 1) * lh + size)) / 2
    out = []
    for i, l in enumerate(lines):
        x = (p['w'] - sum(f.adv(ch) for ch in l) * scale) / 2 if p.get('center') else 0.0
        for ch in l:
            c = f.chars.get(ord(ch))
            gx = GUI_X + GUI_K * (p['x'] + x + (c[4] * scale if c else 0))
            gy = GUI_Y + GUI_K * (p['y'] + top + i * lh + (c[5] * scale if c else 0))
            cell = (GUI_X + GUI_K * (p['x'] + x), GUI_Y + GUI_K * (p['y'] + top + i * lh),
                    GUI_X + GUI_K * (p['x'] + x + f.adv(ch) * scale), GUI_Y + GUI_K * (p['y'] + top + i * lh + size))
            out.append(Glyph(ch, gx, gy, scale * GUI_K, cell))
            x += f.adv(ch) * scale
    return out, size, lines


# ---- ink and rendering --------------------------------------------------------------------------
BLUR = 0.7          # px (x scale): the video is softer than the atlas
INK_FLOOR = 0.12    # ink below this is background texture
_PATCH = {}


def ink_map(img, dark, scale=None):
    """Text ink in [0,1]: how much darker (dark text) or lighter (white text) than the local background."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    k = max(9, int(round((img.shape[1] / PANEL_W if scale is None else scale) * 40)) | 1)
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    if dark:
        bg = cv2.GaussianBlur(cv2.dilate(g, se), (0, 0), k / 4)
        return np.clip((bg - g) / np.maximum(bg - 60.0, 40.0), 0, 1)
    bg = cv2.GaussianBlur(cv2.erode(g, se), (0, 0), k / 4)
    return np.clip((g - bg) / np.maximum(250.0 - bg, 40.0), 0, 1)


class Frame:
    """One frame's text region as an ink map, ready to score candidate strings against."""

    def __init__(self, img, kind, geom):
        if kind.startswith('label') and hasattr(geom, 'size'):
            # a phone capture: the option buttons hang in its middle (normalize_recording.py: rows 209 up), 113 panel px lower
            # than straightbet's (ocr_video.py OPTION_ROWS); the reply bubble is in the top strip, as the text
            geom, base = Geom(geom.fx, geom.fy, geom.ox, (209 + 113 / 0.75) * geom.fy, None), geom
            geom.size = base.size
        self.kind, self.g = kind, geom
        p = PANELS[kind]
        pl, pr, pt, pb = p.get('pad', (12, 14, 14, 14))
        x0 = int(geom.ox + (GUI_X + GUI_K * p['x'] - pl) * geom.fx)
        x1 = int(geom.ox + (GUI_X + GUI_K * (p['x'] + p['w']) + pr) * geom.fx)
        y0 = int(geom.oy + (GUI_Y + GUI_K * p['y'] - pt) * geom.fy)
        y1 = int(geom.oy + (GUI_Y + GUI_K * (p['y'] + p['h']) + pb) * geom.fy)
        self.roi = (max(x0, 0), max(y0, 0), min(x1, img.shape[1]), min(y1, img.shape[0]))
        ink = ink_map(img, p['dark'], geom.f if hasattr(geom, 'size') else None)[self.roi[1]:self.roi[3], self.roi[0]:self.roi[2]]
        if p.get('norm'):
            strong = ink[ink > 0.2]
            ink = np.clip(ink / max(np.percentile(strong, 95), 0.3), 0, 1) if strong.size else ink
        self.ink = np.where(ink < p.get('floor', INK_FLOOR), 0, ink).astype(np.float32)
        self.mask = None
        if p.get('mask'):
            mx0, my0, mx1, my1 = p['mask']
            self.mask = np.ones(self.ink.shape, np.float32)
            self.mask[max(int(geom.oy + my0 * geom.fy) - self.roi[1], 0):max(int(geom.oy + my1 * geom.fy) - self.roi[1], 0),
                      max(int(geom.ox + mx0 * geom.fx) - self.roi[0], 0):max(int(geom.ox + mx1 * geom.fx) - self.roi[0], 0)] = 0
            self.ink *= self.mask
        self.crop = img[self.roi[1]:self.roi[3], self.roi[0]:self.roi[2]]
        # the text box itself (the page arrow / voice icon sit just outside it)
        self.box = np.zeros(self.ink.shape, bool)
        bx0 = int(geom.ox + (GUI_X + GUI_K * p['x']) * geom.fx - self.roi[0])
        bx1 = int(geom.ox + (GUI_X + GUI_K * (p['x'] + p['w'])) * geom.fx - self.roi[0])
        by0 = int(geom.oy + (GUI_Y + GUI_K * p['y'] - 6) * geom.fy - self.roi[1])
        by1 = int(geom.oy + (GUI_Y + GUI_K * (p['y'] + p['h']) + 6) * geom.fy - self.roi[1])
        self.box[max(by0, 0):max(by1, 0), max(bx0, 0):max(bx1, 0)] = True

    def render(self, gl, dx=0.0, dy=0.0):
        """Blurred coverage of the glyphs in ROI pixels, shifted by (dx, dy) frame px."""
        g, f = self.g, font()
        R = np.zeros(self.ink.shape, np.float32)
        H, W = R.shape
        for q in gl:
            cell = f.cell(q.ch)
            if cell is None:
                continue
            sx, sy = q.sc * g.fx, q.sc * g.fy
            x0 = g.ox + q.x * g.fx + dx - self.roi[0]
            y0 = g.oy + q.y * g.fy + dy - self.roi[1]
            ix, iy = int(np.floor(x0)), int(np.floor(y0))
            # offsets quantised to 1/4 px so resampled glyphs are reused across lines and shifts
            fx, fy = round((x0 - ix) * 4) / 4, round((y0 - iy) * 4) / 4
            key = (q.ch, round(sx, 4), round(sy, 4), fx, fy)
            patch = _PATCH.get(key)
            if patch is None:
                h, w = cell.shape
                patch = _PATCH[key] = cv2.warpAffine(cell, np.float32([[sx, 0, fx], [0, sy, fy]]),
                                                     (int(np.ceil(w * sx)) + 2, int(np.ceil(h * sy)) + 2))
            oh, ow = patch.shape
            ys, xs, ye, xe = max(iy, 0), max(ix, 0), min(iy + oh, H), min(ix + ow, W)
            if ye > ys and xe > xs:
                np.maximum(R[ys:ye, xs:xe], patch[ys - iy:ye - iy, xs - ix:xe - ix], out=R[ys:ye, xs:xe])
        if self.mask is not None:
            R *= self.mask
        sg = BLUR * g.f
        return cv2.GaussianBlur(R, (0, 0), sg) if sg > 0.1 else R

    def window(self, q, m=1.5):
        """A glyph's window in ROI px: its atlas quad (cell if blank) grown by m native px."""
        g, c = self.g, font().chars.get(ord(q.ch))
        if c and c[2]:
            x0, y0, w, h = q.x, q.y, c[2] * q.sc, c[3] * q.sc
        else:
            x0, y0, w, h = q.cell[0], q.cell[1], q.cell[2] - q.cell[0], q.cell[3] - q.cell[1]
        a = int(np.floor(g.ox + (x0 - m) * g.fx - self.roi[0])); b = int(np.ceil(g.ox + (x0 + w + m) * g.fx - self.roi[0]))
        c0 = int(np.floor(g.oy + (y0 - m) * g.fy - self.roi[1])); d = int(np.ceil(g.oy + (y0 + h + m) * g.fy - self.roi[1]))
        H, W = self.ink.shape
        return max(a, 0), max(c0, 0), min(b, W), min(d, H)


def dice(I, R):
    s = I.sum() + R.sum()
    return 1.0 if s < 1e-6 else float(2 * np.minimum(I, R).sum() / s)


def ncc(I, R):
    a, b = I - I.mean(), R - R.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return 0.0 if d < 1e-6 else float((a * b).sum() / d)


SHIFT_G = [(dx, dy) for dy in (-2, -1, 0, 1, 2, 3) for dx in (-3, -2, -1, 0, 1, 2, 3, 4)]   # frame px
SHIFT_A = [(dx, dy) for dy in (-0.5, 0, 0.5) for dx in (-0.5, 0, 0.5)]   # half-pixel refinement


class Fit:
    """A candidate string rendered against a Frame at its best shift."""

    def __init__(self, fr, text, shift=None, refine=True):
        self.fr, self.text = fr, text
        self.gl, self.size, self.lines = layout(text, fr.kind)
        if shift is not None and not refine:
            self.shift = shift
            self.R = fr.render(self.gl, *shift)
            self.E = float(np.abs(fr.ink - self.R).sum())
            return
        if shift is None:
            shift = max(SHIFT_G, key=lambda s: ncc(fr.ink, fr.render(self.gl, *s)))
        best = None
        for dx, dy in SHIFT_A:
            R = fr.render(self.gl, shift[0] + dx, shift[1] + dy)
            E = float(np.abs(fr.ink - R).sum())
            if best is None or E < best[0]:
                best = (E, (shift[0] + dx, shift[1] + dy), R)
        self.E, self.shift, self.R = best

    def glyph_scores(self):
        """Window overlap (Dice) per glyph of the string; None for a glyph the font lacks."""
        out = []
        for q in self.gl:
            if q.ch in ' 　	':
                out.append(1.0)                  # a space has no ink to score
                continue
            if font().cell(q.ch) is None:
                out.append(None)
                continue
            a, b, c, d = self.fr.window(q)
            out.append(0.0 if c <= a or d <= b else dice(self.fr.ink[b:d, a:c], self.R[b:d, a:c]))
        return out

    def leftover(self):
        """Share of frame ink with no rendered ink within 2.5 native px (a dropped character leaves some)."""
        k = max(3, int(round(2.5 * self.fr.g.f)) * 2 + 1)
        near = cv2.dilate((self.R > 0.15).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
        m = (self.fr.ink > 0.4) & self.fr.box
        return float((m & ~near).sum()) / (float(m.sum()) + 1)


def _blob(self):
    """Area (native px^2) of the largest connected patch of frame ink with no rendered ink within 2.5 native px:
    a dropped character leaves one, however thin (a trailing dash) or small."""
    k = max(3, int(round(2.5 * self.fr.g.f)) * 2 + 1)
    near = cv2.dilate((self.R > 0.15).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    m = ((self.fr.ink > 0.4) & self.fr.box & ~near).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    return float(st[1:, cv2.CC_STAT_AREA].max() / (self.fr.g.fx * self.fr.g.fy)) if n > 1 else 0.0


Fit.blob = _blob


def margin(cur, alt):
    """How much better the current string fits the frame than the alternative, per unit of rendered
    difference: +1 means the frame is exactly the current render, 0 a tie, negative the alternative wins."""
    D = float(np.abs(cur.R - alt.R).sum())
    return (alt.E - cur.E) / D if D > 1e-3 else 1.0


# ---- confusable alternatives --------------------------------------------------------------------
def _pairs(*groups):
    """groups: strings of mutually confusable characters."""
    t = {}
    for g in groups:
        for a in g:
            t.setdefault(a, set()).update(b for b in g if b != a)
    return t


_SMALL = 'ぁあ ぃい ぅう ぇえ ぉお っつ ゃや ゅゆ ょよ ゎわ ァア ィイ ゥウ ェエ ォオ ッツ ャヤ ュユ ョヨ ヮワ ヵカ ヶケ'.split()
_VOICE_SETS = []
for _g in ['かがカガ', 'きぎキギ', 'くぐクグ', 'けげケゲ', 'こごコゴ', 'さざサザ', 'しじシジ', 'すずスズ', 'せぜセゼ', 'そぞソゾ',
           'ただタダ', 'ちぢチヂ', 'つづツヅ', 'てでテデ', 'とどトド', 'うゔウヴ']:
    _VOICE_SETS += [_g[:2], _g[2:]]
for _g in ['はばぱ', 'ひびぴ', 'ふぶぷ', 'へべぺ', 'ほぼぽ', 'ハバパ', 'ヒビピ', 'フブプ', 'ヘベペ', 'ホボポ']:
    _VOICE_SETS.append(_g)
CONFUSABLE = _pairs(
    *_SMALL, *_VOICE_SETS,
    '一ー―－', '間聞門', '力カ', '口ロ', '二ニ', 'へヘ', '夕タ', '工エ', '卜ト', '八ハ', 'ソン', 'シツ',
    '!！', '?？', '、。', '…・', '〜～', '己巳', '未末', '人入', '日目', '士土', '大犬太',
    '」！', '」？', '」。', '~〜～', 'ぬめ', 'われ', 'ねれ', 'ほは', 'いり', 'ちら', 'スヌ', 'クタ', 'ウワ', 'コユ', 'マム', '0０', '1１', '2２',
)


def alternatives(text):
    """Single edits at every position: (pos, kind, new_text). Substitutions from the confusion table,
    deletion of a character (an extra one), and 「 / 」 added at paragraph edges."""
    out = []
    for i, ch in enumerate(text):
        for a in sorted(CONFUSABLE.get(ch, ())):
            out.append((i, 'sub', text[:i] + a + text[i + 1:]))
        if ch != '\n':
            out.append((i, 'del', text[:i] + text[i + 1:]))
    pos = 0
    for p in text.split('\n'):
        if p and p[0] not in '「…':
            out.append((pos, 'ins', text[:pos] + '「' + text[pos:]))
        if p and p[-1] != '」':
            out.append((pos + len(p), 'ins', text[:pos + len(p)] + '」' + text[pos + len(p):]))
        for e in '！？。、':                     # a final mark the reading dropped (a trailing ！ is often misread as 」 or lost)
            if p and p[-1] != e:
                out.append((pos + len(p), 'ins', text[:pos + len(p)] + e + text[pos + len(p):]))
        pos += len(p) + 1
    # a thought's bracket style: full-width brackets, the 　 that starts its later rows, a lost （ (thought_text.py)
    out += [(0, 'style', t) for t in thought_variants(text).values() if t != text]
    return out


# ---- data ---------------------------------------------------------------------------------------
_UNITS = {}


def units(video):
    if video not in _UNITS:
        p = os.path.join(UNITS, video + '.json')
        _UNITS[video] = json.load(open(p, encoding='utf8')) if os.path.exists(p) else []
    return _UNITS[video]


def unit_at(video, t):
    best = None
    for u in units(video):
        if abs(u['start'] - t) < 0.01:
            return u
        if u['start'] - 0.5 <= t <= u['end'] + 0.5 and (best is None or abs(u['start'] - t) < abs(best['start'] - t)):
            best = u
    return best


def load_lines(sections=None):
    """Every rebuilt line with a sighting: key, current text, speaker, other readings of the same line."""
    out = []
    for fn in sorted(os.listdir(ANNOTATED)):
        m = re.fullmatch(r'ch(\d+)_s(\d+)\.json', fn)
        if not m:
            continue
        sec = int(m.group(2))
        if sections and sec not in sections:
            continue
        for i, l in enumerate(json.load(open(os.path.join(ANNOTATED, fn), encoding='utf8'))):
            s = l.get('_src') or {}
            if not s.get('video'):
                continue
            alts = [s.get('ocr'), s.get('server_text')]
            for c in s.get('copies') or []:
                u = unit_at(c['video'], c['t'])
                if u:
                    alts.append(u['text'])
            out.append(dict(video=s['video'], t=s['t'], section=sec, index=i, text=l['msg_text'], speaker=l['msg_character'],
                            clip=bool(l.get('video')), alts=[a for a in dict.fromkeys(alts) if a and a != l['msg_text']]))
    return out


def plain(text):
    return re.sub(r'<[^>]+>', '', text)


def frame_times(u, n=4):
    """Times at which the line's text may be fully typed: the last OCR samples of its unit (6/s), plus two
    inner ones for long units (the typed plateau can end before the fade-out frames, and the middle alone can
    fall inside the typing: the first full run did that and ate line tails, d2-text-fixes.md)."""
    s, e = u['start'], u['end']
    ts = [e - k / 6 for k in range(n) if e - k / 6 >= s - 1e-6]
    if e - s > 1.0:
        ts += [s + f * (e - s) for f in (0.9, 0.8, 0.65, 0.5)]
    out = []
    for t in ts:
        if all(abs(t - x) > 0.05 for x in out):
            out.append(t)
    return out or [e]


def late_times(u, n=3):
    """The last n distinct sample times of the unit: where the text is typed, whatever the frame choice was."""
    s, e = u['start'], u['end']
    return [e - k / 6 for k in range(n) if e - k / 6 >= s - 1e-6] or [e]


def unit_times(u, n=8):
    """Times spread over the whole unit (and its last samples): used to look for glyphs that appear at any time."""
    s, e = u['start'], u['end']
    ts = [s + (e - s) * i / (n - 1) for i in range(n)] if e > s else [e]
    return sorted({round(t, 3) for t in ts + late_times(u)})


LOOKALIKE = set('卜ト力カ口ロ二ニ工エ夕タ八ハへヘソンシツ己巳未末人入日目士土大犬太0０1１2２一ー―－')


# ---- verdicts -----------------------------------------------------------------------------------
# Thresholds from the dev histograms (docs/notes/d2-text-verify.md, "Thresholds").
TAU_FIX = -0.30     # an alternative whose margin is below this replaces the current reading
TAU_OK = 0.05       # a position passes only if every alternative's margin is at least this
TAU_DICE = 0.45     # a glyph whose window overlap is below this fails on its own
TAU_LEFT = 0.03     # share of frame ink with no rendered ink nearby
TAU_BLOB = 100      # native px^2 of the largest unexplained patch of ink (calib: right lines p99 = 100, a dropped character p10 = 75, median 173)
TAU_LINE = 0.60     # whole-line correlation
MAX_ROUNDS = 6
LOCAL_BELOW = 0.8   # substitutions closer than this get the local-shift margin


LOCAL = [(dx, dy) for dy in (-1, -0.5, 0, 0.5, 1) for dx in (-1, -0.5, 0, 0.5, 1)]


def local_margin(fr, cur, gi, alt_gl):
    """Margin of a one-glyph substitution when the glyph and its neighbours may sit up to 1 px off the
    line's shift (video resampling and Unity's glyph snapping): each variant takes its best local shift."""
    lo, hi = max(gi - 1, 0), gi + 2
    a, b, c, d = fr.window(cur.gl[gi], 2.5)
    I = fr.ink[b:d, a:c]
    ec, ea = [], []
    for dx, dy in LOCAL:
        s = (cur.shift[0] + dx, cur.shift[1] + dy)
        rc, ra = fr.render(cur.gl[lo:hi], *s)[b:d, a:c], fr.render(alt_gl[lo:hi], *s)[b:d, a:c]
        ec.append((float(np.abs(I - rc).sum()), rc)); ea.append((float(np.abs(I - ra).sum()), ra))
    c0, a0 = min(ec, key=lambda e: e[0]), min(ea, key=lambda e: e[0])
    D = float(np.abs(c0[1] - a0[1]).sum())
    return (a0[0] - c0[0]) / D if D > 1e-3 else 1.0


def evaluate(fr, cur, others):
    """Margins of every alternative against the current fit: [(margin, pos, kind, text)] ascending."""
    res = []
    # a changed length moves every later glyph, so a fit that compensated for a wrong string by shifting the
    # whole line must not judge it: such alternatives (and the current string) are also tried at the source's
    # own shift (0, 0), and each side takes its better fit
    cur0 = cur if cur.shift == (0, 0) else Fit(fr, cur.text, (0, 0), refine=False)
    cur_best = cur if cur.E <= cur0.E else cur0
    for pos, kind, alt in alternatives(cur.text) + [(-1, 'src', o) for o in others]:
        if not alt.strip():
            continue
        f = Fit(fr, alt, cur.shift, refine=False)
        if kind != 'sub' and cur.shift != (0, 0):
            f0 = Fit(fr, alt, (0, 0), refine=False)
            f = f if f.E <= f0.E else f0
        m = margin(cur_best if kind != 'sub' else cur, f)
        if kind == 'sub' and m < LOCAL_BELOW and len(f.gl) == len(cur.gl):
            gi = len(cur.text[:pos].replace(chr(10), ''))
            if all(abs(x.x - y.x) < 1e-6 for x, y in zip(cur.gl[gi + 1:], f.gl[gi + 1:])):
                m = local_margin(fr, cur, gi, f.gl)
        res.append((m, pos, kind, alt, f.E))
    res.sort(key=lambda r: r[0])
    return res


def flags_of(cur, res):
    """Glyphs of the current string that fail: low overlap, a missing glyph, or a close/better alternative."""
    dc = cur.glyph_scores()
    gidx, g = {}, 0
    for i, ch in enumerate(cur.text):
        if ch != '\n':
            gidx[i] = g
            g += 1
    bad = {}
    for gi, s in enumerate(dc):
        if s is None:
            bad.setdefault(gi, []).append(('noglyph', 0))
        elif s < TAU_DICE:
            bad.setdefault(gi, []).append(('dice', round(s, 2)))
    for m, pos, kind, alt, _e in res:
        if m >= TAU_OK:
            break
        if kind == 'sub' and pos >= 0 and cur.text[pos] in LOOKALIKE and alt[pos] in LOOKALIKE:
            continue            # near-identical glyphs: the text decides, only a clear win (TAU_FIX) changes them
        gi = gidx.get(min(pos, len(cur.text) - 1)) if pos >= 0 else None
        if gi is not None:
            bad.setdefault(gi, []).append((kind, round(m, 2), (cur.text[pos] + '>' + alt[pos]) if kind == 'sub' else ''))
    return bad, dc


def best_frame(line, native, nframes=4):
    """The frame in which the line's current text fits best: (Fit, time) or None. Candidates are the last
    samples and inner points of the unit (frame_times); the best correlation wins. Whether the line was
    really typed in that frame is checked afterwards (tail_seen, confirm)."""
    text = plain(line['text'])
    kind = kind_of(line)
    geom = geometry(line['video'], native)
    ts = line.get('times') or frame_times(unit_at(line['video'], line['t']), nframes)
    fits = []
    for t, im in zip(ts, grab(line['video'], ts, native)):
        if im is not None:
            fr = Frame(im, kind, geom)
            f = Fit(fr, text)
            fits.append((ncc(fr.ink, f.R), t, f))
    if not fits:
        return None
    _, t, f = max(fits, key=lambda x: x[0])
    return f, t


def pair_margin(fr, A, B):
    """>0: string A fits the frame better than B (each at its own best shift and at the other's, and at 0)."""
    fa, fb = Fit(fr, A), Fit(fr, B)
    cands_a = [fa, Fit(fr, A, fb.shift, False), Fit(fr, A, (0, 0), False)]
    cands_b = [fb, Fit(fr, B, fa.shift, False), Fit(fr, B, (0, 0), False)]
    ra, rb = min(cands_a, key=lambda f: f.E), min(cands_b, key=lambda f: f.E)
    D = float(np.abs(ra.R - rb.R).sum())
    return (rb.E - ra.E) / D if D > 1e-3 else 0.0


def char_ops(a, b):
    """Character diff a -> b: [{tag, x (old), y (new), i1, i2, j1, j2, cls, end}]. cls names the edit
    ('、' inserted: 'ins:、'; 。 -> 、: '。>、'; deletion at the very end of the line: 'del:…@end')."""
    import difflib
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        x, y = a[i1:i2], b[j1:j2]
        c = ('del:' + x) if tag == 'delete' else ('ins:' + y) if tag == 'insert' else (f'{x}>{y}' if len(x) == len(y) else f'rep:{x}>{y}')
        end = tag == 'delete' and i2 == len(a)
        out.append(dict(tag=tag, x=x, y=y, i1=i1, i2=i2, j1=j1, j2=j2, cls=c + ('@end' if end else ''), end=end))
    return out


def presence(fit, gi):
    """Share of a glyph's rendered ink that the frame has: 1 = all of it is there, 0 = none."""
    a, b, c, d = fit.fr.window(fit.gl[gi], 0.5)
    if c <= a or d <= b:
        return 0.0
    R = fit.R[b:d, a:c]
    return float(np.minimum(fit.fr.ink[b:d, a:c], R).sum() / (R.sum() + 1e-6))


def tail_seen(line, text, n_del, native):
    """Largest presence, over frames spread across the whole unit, of the last n_del glyphs of `text`: a tail
    that is typed in any frame of the unit exists (a frame taken earlier just did not have it yet)."""
    kind = kind_of(line)
    geom = geometry(line['video'], native)
    ts = line.get('times') or unit_times(unit_at(line['video'], line['t']))
    best = 0.0
    for t, im in zip(ts, grab(line['video'], ts, native)):
        if im is None:
            continue
        fr = Frame(im, kind, geom)
        f = Fit(fr, text)
        if ncc(fr.ink, f.R) < 0.3:
            continue
        idx = [i for i, q in enumerate(f.gl) if q.ch not in ' 　	'][-n_del:]
        if idx:
            best = max(best, float(np.mean([presence(f, i) for i in idx])))
    return best


def confirm(line, text, final, native):
    """Margin of the corrected string over the one it replaces on the last three samples of the unit
    (frames where the line is typed): [] when none is usable."""
    kind = kind_of(line)
    geom = geometry(line['video'], native)
    ts = (line.get('times') or late_times(unit_at(line['video'], line['t'])))[:4 if line.get('times') else 3]
    out = []
    for t, im in zip(ts, grab(line['video'], ts, native)):
        if im is None:
            continue
        fr = Frame(im, kind, geom)
        a, b = Fit(fr, final), Fit(fr, text)
        if max(ncc(fr.ink, a.R), ncc(fr.ink, b.R)) < 0.5:
            continue
        out.append(round(pair_margin(fr, final, text), 2))
    return out


# guards added after the first full run (2026-11-12, docs/notes/d2-text-fixes.md): each one refuses an edit
# the evidence does not support and leaves the line `unresolved` with the reason in `why`
TAU_TAIL_SEEN = 0.6     # a tail glyph with this much of its ink in any frame of the unit exists
TAU_CONFIRM = 0.05      # the corrected string must beat the old one by this on every typed late frame
TAU_PRESENCE = 0.30     # a low-ink mark (、。) put into the line needs this much of its ink in the frame
LOW_INK = '、。・'
MAX_DEL = 2             # more deleted characters than this need a dash/dot run (……―― -> ……)


def verify_line(line, native=False, nframes=4, detail=False):
    t0 = time.time()
    out = dict(video=line['video'], t=line['t'], section=line['section'], index=line['index'], text=line['text'], native=bool(native))
    if line.get('clip'):
        return dict(out, verdict='skipped', why='clip subtitle')
    text = plain(line['text'])
    if not (line.get('times') or unit_at(line['video'], line['t'])) or not text.strip():
        return dict(out, verdict='skipped', why='no ocr unit')
    bf = best_frame(line, native, nframes)
    if bf is None:
        return dict(out, verdict='skipped', why='no frame')
    cur, tf = bf
    fr, cur0 = cur.fr, cur
    if ncc(fr.ink, cur.R) < 0.3:                      # nothing like the text is on screen (menu, flowchart, fade)
        return dict(out, verdict='unresolved', why='no dialogue text on the frame', reasons=['no_dialogue'], ncc=round(ncc(fr.ink, cur.R), 3), frame_t=round(tf, 3))
    others = [plain(a) for a in line['alts']]
    edits = []
    res = evaluate(fr, cur, others)
    for _ in range(MAX_ROUNDS):
        win = [r for r in res if r[0] < TAU_FIX]
        if not win:
            break
        m, pos, kind_, alt, _e = min(win, key=lambda r: r[4])      # the edit that explains the frame best
        edits.append(dict(kind=kind_, pos=pos, margin=round(m, 3), to=alt))
        cur = Fit(fr, alt, cur.shift)            # re-fitted: the shift is half-pixel accurate for the new string
        res = evaluate(fr, cur, [o for o in others + [text] if o != cur.text])
    bad, dc = flags_of(cur, res)
    left, ln = cur.leftover(), ncc(fr.ink, cur.R)
    blob = cur.blob()
    ok = not bad and left <= TAU_LEFT and blob <= TAU_BLOB and ln >= TAU_LINE
    reasons = []
    if not ok:
        for g, fl in bad.items():
            for f_ in fl:
                reasons.append('noglyph' if f_[0] == 'noglyph' else 'dice' if f_[0] == 'dice' else 'ambiguous')
        if left > TAU_LEFT:
            reasons.append('left')
        if blob > TAU_BLOB:
            reasons.append('blob')
        if ln < TAU_LINE:
            reasons.append('ncc')
    final = cur.text
    extra = {}
    if edits and ok:
        final = final.rstrip('\n') if not text.endswith('\n') else final
        ops = char_ops(text, final)
        # never delete more than the evidence supports
        deleted = ''.join(o['x'] for o in ops if o['tag'] == 'delete')
        if len(deleted) > MAX_DEL and not all(ch in '―…・' for ch in deleted):
            reasons.append('many_deletions')
        # a deleted tail that is typed in any frame of the unit is real (the chosen frame was early)
        for o in ops:
            if o['end'] and o['x'].strip():
                n = len([c for c in o['x'] if c not in ' \u3000\t\n'])
                seen = tail_seen(line, text, n, native)
                extra['tail_seen'] = round(seen, 2)
                if seen >= TAU_TAIL_SEEN:
                    reasons.append('tail_seen')
        # the corrected string must also win on the other typed late frames
        conf = confirm(line, text, final, native)
        extra['confirm'] = conf
        if not conf or min(conf) < TAU_CONFIRM:
            reasons.append('frames_disagree')
        elif len(conf) < 2 and any(o['end'] for o in ops):
            reasons.append('one_frame')
        # low-ink marks put into the line must have ink in the frame
        fin = Fit(fr, final, cur.shift, False)
        pres = []
        for o in ops:
            if o['y'] and all(ch in LOW_INK for ch in o['y']):
                for k_ in range(len(o['y'])):
                    gi = len(final[:o['j1'] + k_].replace('\n', ''))
                    if gi < len(fin.gl):
                        pres.append(round(presence(fin, gi), 2))
        if pres:
            extra['presence'] = pres
            if min(pres) < TAU_PRESENCE:
                reasons.append('low_ink')
    elif edits is not None and not edits and ok:
        pass
    ok = ok and not reasons
    cls = [o['cls'] for o in char_ops(text, final)] if final != text else []
    out.update(frame_t=round(tf, 3), shift=[float(v) for v in cur.shift], size=cur.size, final=final, edits=edits, classes=cls,
               min_dice=round(min([s for s in dc if s is not None] or [0]), 3), left=round(left, 3), blob=round(blob), ncc=round(ln, 3),
               worst=[[round(r[0], 2), r[1], r[2]] for r in res[:3]], flags={str(k): v for k, v in bad.items()},
               verdict=('verified' if not edits else 'corrected') if ok else 'unresolved', sec=round(time.time() - t0, 2), **extra)
    if not ok:
        out['reasons'] = sorted(set(reasons))
    if detail:
        out['dice'] = [None if s is None else round(s, 2) for s in dc]
    return out


def key(r):
    return f"{r['video']}|{r['t']}"


# ---- CLI ----------------------------------------------------------------------------------------
def _work(args):
    line, native = args
    try:
        return verify_line(line, native and line['video'].startswith(('sb_', 'st_')))
    except Exception as e:                                   # one bad line must not stop a run
        return dict(video=line['video'], t=line['t'], section=line['section'], index=line['index'], text=line['text'],
                    verdict='error', why=repr(e)[:200])


def _arg(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


def cmd_run(argv):
    out, args = argv[0], argv[1:]
    native = '--native' in args
    secs = {int(s) for s in _arg(args, '--sections').split(',')} if _arg(args, '--sections') else None
    lines = load_lines(secs)
    if _arg(args, '--keys'):
        want = {tuple(k) for k in json.load(open(_arg(args, '--keys'), encoding='utf8'))}
        lines = [l for l in lines if (l['video'], l['t']) in want]
    workers = int(_arg(args, '--workers', 1))
    t0 = time.time()
    if workers > 1:
        import multiprocessing as mp
        with mp.Pool(workers) as pool:
            res = pool.map(_work, [(l, native) for l in lines], chunksize=4)
    else:
        res = [_work((l, native)) for l in lines]
    json.dump({key(r): r for r in res}, open(out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    from collections import Counter
    print(len(res), 'lines', dict(Counter(r['verdict'] for r in res)), f'{time.time() - t0:.0f}s')


def cmd_lines(argv):
    native = '--native' in argv
    lines = load_lines()
    for a in [x for x in argv if x != '--native']:
        if re.fullmatch(r'\d+:\d+', a):
            s, i = map(int, a.split(':'))
            sel = [l for l in lines if l['section'] == s and l['index'] == i]
        else:
            sel = [l for l in lines if a in l['text']]
        for l in sel:
            r = verify_line(l, native and l['video'].startswith(('sb_', 'st_')), detail=True)
            print(r['verdict'], f"{r.get('sec')}s", l['video'], l['t'], repr(l['text']))
            if r.get('final') is not None and r['final'] != l['text']:
                print('   ->', repr(r['final']), r['edits'])
            if r.get('flags'):
                print('   flags', r['flags'])


def overlay(fr, fit, scale=2):
    """Frame ink (green) and the render (red): yellow where they agree."""
    v = np.zeros(fr.ink.shape + (3,), np.uint8)
    v[..., 2] = np.clip(fit.R * 255, 0, 255)
    v[..., 1] = np.clip(fr.ink * 255, 0, 255)
    return cv2.resize(v, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)


def label(lines, width, size=22):
    from PIL import ImageDraw, ImageFont
    f = ImageFont.truetype(r'C:\Windows\Fonts\YuGothM.ttc', size)
    im = Image.new('RGB', (width, int(size * 1.5) * len(lines) + 6), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for i, (txt, col) in enumerate(lines):
        d.text((6, 3 + i * int(size * 1.5)), txt, font=f, fill=col)
    return np.array(im)[..., ::-1].copy()


def cmd_sheet(argv):
    """Contact sheet: for each chosen result, the frame text region, the overlay of the line as it stands
    (red render over green ink; yellow = agreement) and, when it was changed, the overlay of the corrected string."""
    import random
    res, out, args = json.load(open(argv[0], encoding='utf8')), argv[1], argv[2:]
    verdict, n, seed = _arg(args, '--verdict'), int(_arg(args, '--n', 20)), int(_arg(args, '--seed', 1))
    keys = _arg(args, '--keys')
    rows = [r for r in res.values() if (not verdict or r['verdict'] == verdict) and 'shift' in r]
    if keys:
        want = set(json.load(open(keys, encoding='utf8')))
        rows = [r for r in res.values() if key(r) in want and 'shift' in r]
    else:
        random.Random(seed).shuffle(rows)
        rows = rows[:n]
    tiles = []
    for r in rows:
        native = r['native']
        g = geometry(r['video'], native)
        l = [x for x in load_lines({r['section']}) if x['video'] == r['video'] and x['t'] == r['t']][0]
        im = grab(r['video'], [r['frame_t']], native)[0]
        fr = Frame(im, 'chara' if l['speaker'] else 'system', g)
        sc = 900 / fr.ink.shape[1]
        base = cv2.resize(fr.crop, None, fx=sc, fy=sc)
        a = Fit(fr, plain(r['text']), tuple(r['shift']), False)
        parts = [base, cv2.resize(overlay(fr, a, 1), None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)]
        lab = [(f"{key(r)} s{r['section']}:{r['index']}  {r['verdict'].upper()}  ncc {r.get('ncc')} dice>={r.get('min_dice')}", (0, 0, 0)),
               ('now:   ' + plain(r['text']).replace('\n', ' / '), (120, 0, 0))]
        if r['final'] != plain(r['text']):
            b = Fit(fr, r['final'], tuple(r['shift']), False)
            parts.append(cv2.resize(overlay(fr, b, 1), None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST))
            lab.append(('final: ' + r['final'].replace('\n', ' / '), (0, 110, 0)))
        if r.get('flags'):
            lab.append(('flags ' + json.dumps(r['flags'], ensure_ascii=False), (160, 80, 0)))
        tiles.append(np.vstack([label(lab, 900)] + parts))
    cols = 2
    h = max(t.shape[0] for t in tiles)
    rows_ = []
    for i in range(0, len(tiles), cols):
        row = [np.pad(t, ((0, h - t.shape[0]), (0, 6), (0, 0)), constant_values=255) for t in tiles[i:i + cols]]
        while len(row) < cols:
            row.append(np.full((h, 906, 3), 255, np.uint8))
        rows_.append(np.hstack(row))
    cv2.imwrite(out, np.vstack(rows_))
    print(out, len(tiles), 'tiles')




def cmd_calib(argv):
    """Score histograms on lines whose true text is known (argv: truth.json {key: text}, out.json, [--native]).
    right = the true string: per-glyph Dice and, per position, the smallest margin against any alternative
    (split: lookalike pairs, other substitutions, deletions/brackets). wrong = the same lines with one random
    confusable substitution: per-glyph Dice of the wrong glyph and the margin of the true string against it."""
    import random
    truth, out, args = json.load(open(argv[0], encoding='utf8')), argv[1], argv[2:]
    native = '--native' in args
    rng = random.Random(7)
    lines = {f"{l['video']}|{l['t']}": l for l in load_lines()}
    H = dict(right_dice=[], wrong_dice=[], right_sub=[], right_look=[], right_del=[], wrong_fix=[], per_line=[])
    for k, T in truth.items():
        l = lines[k]
        nat = native and l['video'].startswith(('sb_', 'st_'))
        u = unit_at(l['video'], l['t'])
        kind = 'chara' if l['speaker'] else 'system'
        g = geometry(l['video'], nat)
        # the frame where the true text fits best
        bf = best_frame(dict(l, text=T), nat)
        if not bf:
            continue
        cur, _ = bf
        fr = cur.fr
        H['right_dice'] += [s for s in cur.glyph_scores() if s is not None]
        mins = {}
        for pos, kd, alt in alternatives(T):
            m = margin(cur, Fit(fr, alt, cur.shift, refine=False))
            cls = 'del' if kd in ('del', 'ins') else ('look' if T[pos] in LOOKALIKE else 'sub')
            if (pos, cls) not in mins or m < mins[(pos, cls)]:
                mins[(pos, cls)] = m
        for (pos, cls), m in mins.items():
            H['right_' + cls].append(m)
        # synthetic errors
        cand = [(i, a) for i, ch in enumerate(T) for a in sorted(CONFUSABLE.get(ch, ())) if ch not in LOOKALIKE]
        rng.shuffle(cand)
        for i, a in cand[:6]:
            C = T[:i] + a + T[i + 1:]
            f = Fit(fr, C, cur.shift, refine=True)
            gidx = len(T[:i].replace(chr(10), ''))
            H['wrong_dice'].append(f.glyph_scores()[gidx])
            H['wrong_fix'].append(margin(f, Fit(fr, T, f.shift, refine=False)))
        H['per_line'].append(k)
    json.dump(H, open(out, 'w'), indent=0)
    def q(v):
        v = np.array([x for x in v if x is not None])
        return f"n={len(v)} min={v.min():.2f} p1={np.percentile(v,1):.2f} p5={np.percentile(v,5):.2f} p50={np.percentile(v,50):.2f} p95={np.percentile(v,95):.2f} max={v.max():.2f}"
    for name in ('right_dice', 'wrong_dice', 'right_sub', 'right_look', 'right_del', 'wrong_fix'):
        print(f"{name:11s}", q(H[name]))


if __name__ == '__main__':
    cmds = dict(run=cmd_run, lines=cmd_lines, sheet=cmd_sheet, calib=cmd_calib)
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](sys.argv[2:])
