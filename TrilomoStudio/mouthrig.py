"""Trilomo 1.5.1 - mouths that are not stickers: jaws (muzzles), beaks and fish mouths for the puppet.

  type     muzzle (wolf, dog, fox, cat, horse ...) · beak · fish · serpent · cartoon (a flat face: the kit's sticker mouth) · none
  where    two independent finders - the AI marks the landmarks; the picture itself (the dark mouth line under the nose, the beak's
           seam) - and they must agree. The cut then follows the real line pixel by pixel (the cheapest dark path between the corners,
           never through the nose).
  how      front / 3q (soft): one continuous warp - the lower face slides down from the lip line, the cheeks stretch, below the chin
           it fades out again (no seam anywhere); front beak (rigid): only the lower beak slides, more in the middle (a triangle
           opens); side: the jaw / lower beak turns round its hinge, the head under it is painted in (under-paint).
  inside   drawn (vector, in the character's own colours): dark mouth, tongue, teeth by species - or taken from an AI open-mouth
           picture of the same character (optional, checked; see open_ref).
  checks   at rest = the original pixel for pixel · no holes when open · the cut lies on the line · front: symmetric · size ·
           nose and eyes above the cut · inside the silhouette · + an AI judge of a 4-frame sheet. Anything that fails: the jaw
           does not move (safe) and the best guess waits in the manual rig editor with ⚠.
Everything is numpy + PIL. Coordinates are the puppet's character space (char.png) unless a name ends in _l (local to a canvas).
"""
import os, re, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MV = 1
TYPES = ('muzzle', 'beak', 'fish', 'serpent', 'cartoon', 'none')
TYPE_FA = {'muzzle': 'پوزه و فک (گرگ، سگ، گربه، اسب…)', 'beak': 'منقار', 'fish': 'دهان ماهی', 'serpent': 'فک مار',
           'cartoon': 'دهان کارتونی (کیت چهره)', 'none': 'بدون دهان متحرک'}
TEETH = ('fangs', 'flat', 'rodent', 'many', 'none')
TEETH_FA = {'fangs': 'نیش (گوشت‌خوار)', 'flat': 'دندان صاف (علف‌خوار)', 'rodent': 'دو دندان جلو (جونده)', 'many': 'ردیف دندان تیز (کوسه)', 'none': 'بدون دندان'}
_KW = [('beak', r'bird|chick|chicken|hen|rooster|duck|goose|owl|eagle|hawk|parrot|pigeon|crow|raven|seagull|swan|flamingo|ostrich|penguin|'
                r'toucan|sparrow|robin|turkey|پرنده|جوجه|مرغ|خروس|اردک|غاز|جغد|عقاب|شاهین|طوطی|کبوتر|کلاغ|مرغ ?دریایی|قو\b|فلامینگو|شترمرغ|پنگوئن|گنجشک|بوقلمون|منقار'),
       ('fish', r'fish|shark|whale|dolphin|salmon|tuna|goldfish|clownfish|piranha|ماهی|کوسه|نهنگ|دلفین|پیرانا'),
       ('serpent', r'snake|serpent|python|cobra|viper|eel|مار\b|افعی|کبری|مارماهی'),
       ('none', r'insect|\bant\b|\bbee\b|beetle|spider|butterfly|caterpillar|worm|snail|crab|lobster|حشره|مورچه|زنبور|سوسک|عنکبوت|پروانه|کرم|حلزون|خرچنگ'),
       ('muzzle', r'wolf|dog|puppy|fox|\bcat\b|kitten|lion|tiger|leopard|cheetah|panther|bear|horse|pony|donkey|zebra|cow|bull|ox\b|sheep|goat|'
                  r'deer|camel|llama|pig|boar|rabbit|bunny|mouse|\brat\b|hamster|squirrel|beaver|otter|raccoon|hyena|crocodile|alligator|dinosaur|'
                  r'dragon|lizard|گرگ|سگ|توله|روباه|گربه|بچه ?گربه|شیر\b|ببر|پلنگ|یوزپلنگ|خرس|اسب|کره ?اسب|الاغ|خر\b|گورخر|گاو|گوساله|گوسفند|بز|آهو|گوزن|شتر|'
                  r'خوک|گراز|خرگوش|موش|همستر|سنجاب|سمور|راکون|کفتار|تمساح|دایناسور|اژدها|مارمولک')]
_TEETH_KW = [('many', r'shark|crocodile|alligator|dinosaur|dragon|piranha|کوسه|تمساح|دایناسور|اژدها|پیرانا'),
             ('rodent', r'rabbit|bunny|mouse|\brat\b|hamster|squirrel|beaver|خرگوش|موش|همستر|سنجاب|سمور'),
             ('flat', r'horse|pony|donkey|zebra|cow|bull|ox\b|sheep|goat|deer|camel|llama|اسب|الاغ|خر\b|گورخر|گاو|گوسفند|بز|آهو|گوزن|شتر'),
             ('fangs', r'wolf|dog|puppy|fox|\bcat\b|kitten|lion|tiger|leopard|cheetah|panther|bear|hyena|raccoon|otter|pig|boar|snake|cobra|viper|python|'
                       r'گرگ|سگ|روباه|گربه|شیر\b|ببر|پلنگ|خرس|کفتار|راکون|خوک|گراز|مار\b|افعی|کبری')]
AMAX = {'muzzle': 24.0, 'beak': 20.0, 'fish': 16.0, 'serpent': 42.0}       # side view: the widest jaw angle (degrees)
DROP = {'muzzle': 0.46, 'beak': 0.40, 'fish': 0.62, 'serpent': 0.5}         # front: the widest drop, x the mouth width
# open level (0 shut .. 1 widest) of every sticker mouth state and lip-sync shape (Rhubarb A..H, X)
OPEN_OF = {'neutral': 0.0, 'smile': 0.06, 'happy': 0.3, 'laugh': 0.72, 'smirk': 0.04, 'frown': 0.0, 'cry': 0.5, 'o': 0.55, 'shock': 0.82,
           'scream': 1.0, 'teeth': 0.2, 'grimace': 0.16, 'wavy': 0.04, 'flat': 0.0, 'side': 0.03, 'disgust': 0.14,
           'v_X': 0.0, 'v_A': 0.0, 'v_B': 0.2, 'v_C': 0.45, 'v_D': 0.8, 'v_E': 0.5, 'v_F': 0.26, 'v_G': 0.12, 'v_H': 0.36}
JAW_AREA = {('muzzle', 'side'): (0.012, 0.15), ('serpent', 'side'): (0.012, 0.2), ('beak', 'side'): (0.008, 0.12),
            ('fish', 'side'): (0.006, 0.12), ('beak', 'front'): (0.006, 0.12), ('beak', '3q'): (0.006, 0.12), ('fish', 'front'): (0.004, 0.15)}
LEVELS = 24                                                               # the preview / render caches this many open levels
AE_LEVELS = 9                                                             # After Effects gets this many (a time-remapped sequence)
DEF_COL = {'line': (18, 16, 16), 'mouth_in': (52, 18, 20), 'tongue': (196, 92, 98), 'teeth': (246, 243, 236)}


def mouth_type(hint='', plan='biped', ai=None):
    """-> one of TYPES. The AI's word wins, then the species words, then the body plan."""
    if ai in TYPES:
        return ai
    t = str(hint or '')
    for k, rx in _KW:
        if re.search(rx, t, re.I):
            return k
    return {'bird': 'beak', 'fish': 'fish', 'serpent': 'serpent', 'arthropod': 'none', 'quadruped': 'muzzle'}.get(plan, 'cartoon')


def teeth_of(hint='', mtype='muzzle', ai=None):
    if ai in TEETH:
        return ai
    if mtype in ('beak', 'none', 'cartoon'):
        return 'none'
    t = str(hint or '')
    for k, rx in _TEETH_KW:
        if re.search(rx, t, re.I):
            return k
    return {'fish': 'none', 'serpent': 'fangs'}.get(mtype, 'fangs')


def view_kind(view):
    v = str(view or 'front')
    return 'back' if v.startswith('back') else 'side' if v.startswith(('profile', 'side')) else '3q' if v.startswith('3q') else 'front'


def facing_of(view):
    v = str(view or '')
    return -1 if v.endswith('_left') else 1 if v.endswith('_right') else 0


def open_of(state):
    if state is None:
        return 0.0
    try:
        return max(0.0, min(1.0, float(state)))
    except (TypeError, ValueError):
        return OPEN_OF.get(str(state), 0.0)


# ================================================================ picture features
def _lum(rgb):
    rgb = rgb.astype(np.float32)
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def ink(rgba):
    """0..1: how much each pixel is a dark drawn line (darker than its surroundings, or plainly dark)"""
    a = np.asarray(rgba)
    L = _lum(a[..., :3])
    al = a[..., 3] if a.shape[2] == 4 else np.full(L.shape, 255, np.uint8)
    r = max(3, int(round(max(L.shape) / 70.0)))
    Lb = np.asarray(Image.fromarray(np.where(al > 100, L, 200).clip(0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(r)), np.float32)
    rel = (Lb - L) / np.maximum(35.0, Lb * 0.55)
    absd = (95.0 - L) / 95.0
    v = np.clip(np.maximum(rel, absd * 0.9), 0, 1)
    return (v * (al > 100)).astype(np.float32)


def edges(rgba):
    a = np.asarray(rgba)[..., :3].astype(np.float32)
    gx = np.zeros(a.shape[:2], np.float32); gy = np.zeros(a.shape[:2], np.float32)
    gx[:, 1:-1] = np.abs(a[:, 2:] - a[:, :-2]).sum(2)
    gy[1:-1] = np.abs(a[2:] - a[:-2]).sum(2)
    return np.clip(np.maximum(gx, gy) / 240.0, 0, 1)


def _components(mask, max_n=64):
    """tiny connected-component labelling (4-neighbour, union-find on runs) -> (labels, n)"""
    H, W = mask.shape
    lab = np.zeros((H, W), np.int32)
    parent = [0]

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for y in range(H):
        row = mask[y]
        if not row.any():
            continue
        xs = np.nonzero(row)[0]
        starts = np.r_[xs[0], xs[1:][np.diff(xs) > 1]]
        ends = np.r_[xs[:-1][np.diff(xs) > 1], xs[-1]]
        for s, e in zip(starts, ends):
            ups = set(lab[y - 1, s:e + 1][lab[y - 1, s:e + 1] > 0].tolist()) if y else set()
            if ups:
                roots = sorted({find(u) for u in ups})
                r0 = roots[0]
                for r in roots[1:]:
                    parent[r] = r0
                lab[y, s:e + 1] = r0
            else:
                parent.append(len(parent))
                lab[y, s:e + 1] = len(parent) - 1
    if len(parent) == 1:
        return lab, 0
    roots = np.array([find(i) for i in range(len(parent))])
    uniq = {r: k for k, r in enumerate(sorted(set(roots[1:].tolist())), 1)}
    remap = np.array([0] + [uniq[r] for r in roots[1:]], np.int32)
    return remap[lab], len(uniq)


def _erode(m, r):
    if r < 1:
        return m
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(2 * int(r) + 1))) > 0


def _dilate(m, r):
    if r < 1:
        return m
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * int(r) + 1))) > 0


def nose_blob(rgba, box, axis_x=None, below_y=None, near=None):
    """the nose pad: the biggest compact dark blob in the box (thin drawn lines are eroded away first, so the mouth lines that
    touch the nose do not join it). near = (x, y): prefer blobs close to it (side view: the snout tip).
    -> (mask full size, (cx, cy), (x0, y0, x1, y1)) or None"""
    a = np.asarray(rgba)
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(a.shape[1], x1), min(a.shape[0], y1)
    if x1 - x0 < 6 or y1 - y0 < 6:
        return None
    sub = a[y0:y1, x0:x1]
    L = _lum(sub[..., :3])
    op = sub[..., 3] > 100
    if not op.any():
        return None
    dark = (L < 85) & op
    lw = line_width(a)
    core = _erode(dark, max(1, int(round(lw * 0.75))))
    lab, n = _components(core)
    best, bs = None, 0.0
    for k in range(1, n + 1):
        m = lab == k
        ar = int(m.sum())
        if ar < 6:
            continue
        mm = _dilate(m, max(1, int(round(lw * 0.75)))) & dark
        ys, xs = np.nonzero(mm)
        bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
        if bw < 2.5 * lw or bh < 2 * lw:
            continue
        fill = mm.sum() / float(bw * bh)
        if fill < 0.4:
            continue
        cx, cy = xs.mean() + x0, ys.mean() + y0
        if below_y is not None and cy < below_y:
            continue
        sc = float(mm.sum()) * fill
        if axis_x is not None:
            sc /= 1.0 + (abs(cx - axis_x) / max(8.0, 0.18 * (x1 - x0))) ** 2
        if near is not None:
            sc /= 1.0 + (math.hypot(cx - near[0], cy - near[1]) / max(8.0, 0.2 * (x1 - x0))) ** 2
        if sc > bs:
            bs, best = sc, (mm, cx, cy, (xs.min() + x0, ys.min() + y0, xs.max() + x0 + 1, ys.max() + y0 + 1))
    if not best:
        return None
    full = np.zeros(a.shape[:2], bool)
    full[y0:y1, x0:x1] = best[0]
    return full, (float(best[1]), float(best[2])), tuple(float(v) for v in best[3])


_LW = {}


def line_width(rgba):
    """the typical drawn line width of the picture (px)"""
    a = np.asarray(rgba)
    k = (a.shape, int(a[::37, ::41].sum()))
    if k in _LW:
        return _LW[k]
    L = _lum(a[..., :3])
    d = (L < 70) & (a[..., 3] > 100)
    runs = []
    for row in d[::max(1, a.shape[0] // 60)]:
        if not row.any():
            continue
        e = np.diff(np.r_[0, row.astype(np.int8), 0])
        s, t = np.nonzero(e == 1)[0], np.nonzero(e == -1)[0]
        runs += (t - s).tolist()
    w = float(np.median([r for r in runs if 1 < r < 40])) if runs else 3.0
    _LW[k] = max(2.0, min(14.0, w))
    return _LW[k]


# ================================================================ paths
def dp_path(cost, a, b, band=None, through=(), maxstep=2):
    """the cheapest left->right path from a to b (x strictly increasing, |dy| <= maxstep per column), optionally through points.
    cost: HxW (low = on the line). -> Nx2 float array of (x, y), one point per column."""
    pts = sorted([tuple(map(float, a)), tuple(map(float, b))] + [tuple(map(float, p)) for p in through or ()], key=lambda p: p[0])
    out = []
    for p, q in zip(pts[:-1], pts[1:]):
        seg = _dp_seg(cost, p, q, band, maxstep)
        if out:
            seg = seg[1:]
        out += seg
    return np.array(out, np.float32)


def _dp_seg(cost, p, q, band, maxstep):
    H, W = cost.shape
    xa, xb = int(round(p[0])), int(round(q[0]))
    ya, yb = int(round(p[1])), int(round(q[1]))
    if xb <= xa:
        return [(float(xa), float(ya))]
    n = xb - xa + 1
    if band is None:
        band = max(6, int(0.35 * n))
    ys_line = ya + (yb - ya) * (np.arange(n) / max(1, n - 1))
    lo = np.clip(np.floor(np.minimum(ys_line, np.minimum(ya, yb)) - band), 0, H - 1).astype(int)
    hi = np.clip(np.ceil(np.maximum(ys_line, np.maximum(ya, yb)) + band), 0, H - 1).astype(int)
    Y0, Y1 = int(lo.min()), int(hi.max())
    R = Y1 - Y0 + 1
    INF = 1e9
    acc = np.full((n, R), INF, np.float64)
    back = np.zeros((n, R), np.int16)
    ok = np.zeros((n, R), bool)
    for i in range(n):
        ok[i, lo[i] - Y0:hi[i] - Y0 + 1] = True
    c = np.full((n, R), INF)
    xs = np.clip(np.arange(xa, xb + 1), 0, W - 1)
    c[:, :] = cost[Y0:Y1 + 1, xs].T
    c[~ok] = INF
    acc[0, ya - Y0 if 0 <= ya - Y0 < R else 0] = c[0, min(R - 1, max(0, ya - Y0))]
    for i in range(1, n):
        best = np.full(R, INF); arg = np.zeros(R, np.int16)
        for s in range(-maxstep, maxstep + 1):
            sh = np.full(R, INF)
            if s >= 0:
                sh[s:] = acc[i - 1, :R - s] if s else acc[i - 1]
            else:
                sh[:s] = acc[i - 1, -s:]
            pen = sh + 0.04 * abs(s)                    # a straighter line when the cost is equal
            bt = pen < best
            best[bt] = pen[bt]; arg[bt] = s
        acc[i] = best + c[i]
        back[i] = arg
    j = min(R - 1, max(0, yb - Y0))
    path = []
    for i in range(n - 1, -1, -1):
        path.append((float(xa + i), float(j + Y0)))
        j = j - back[i, j] if i else j
        j = int(min(R - 1, max(0, j)))
    return path[::-1]


def path_y(path, x):
    """y of the path at x (clamped to its ends)"""
    P = np.asarray(path, np.float32)
    o = np.argsort(P[:, 0])
    return np.interp(x, P[o, 0], P[o, 1])


def snap(inkm, p, r):
    """the most ink-like pixel near p (weighted to stay close)"""
    H, W = inkm.shape
    x, y = int(round(p[0])), int(round(p[1]))
    r = int(max(1, r))
    y0, y1, x0, x1 = max(0, y - r), min(H, y + r + 1), max(0, x - r), min(W, x + r + 1)
    if y1 <= y0 or x1 <= x0:
        return [float(p[0]), float(p[1])]
    sub = inkm[y0:y1, x0:x1]
    gy, gx = np.mgrid[y0:y1, x0:x1]
    sc = sub - 0.35 * np.hypot(gx - p[0], gy - p[1]) / r
    j = np.unravel_index(int(np.argmax(sc)), sc.shape)
    if sub[j] < 0.25:
        return [float(p[0]), float(p[1])]
    return [float(gx[j]), float(gy[j])]


# ================================================================ landmarks: the picture
def _axis(rgba, box, eyes):
    """the face's vertical axis (front): between the eyes, else the mirror symmetry of the head"""
    if eyes and len(eyes) >= 2:
        E = sorted(eyes, key=lambda e: e[0])
        return (E[0][0] + E[-1][0]) / 2.0
    a = np.asarray(rgba)
    x0, y0, x1, y1 = [int(v) for v in box]
    sub = a[max(0, y0):y1, max(0, x0):x1]
    if sub.size == 0:
        return (x0 + x1) / 2.0
    L = _lum(sub[..., :3]) * (sub[..., 3] > 100)
    w = sub.shape[1]
    best, bx = -1e18, w / 2.0
    for cx in np.linspace(0.3 * w, 0.7 * w, 41):
        h = int(min(cx, w - cx))
        if h < 4:
            continue
        lft = L[:, int(cx) - h:int(cx)]
        rgt = L[:, int(cx):int(cx) + h][:, ::-1]
        k = min(lft.shape[1], rgt.shape[1])
        s = -np.abs(lft[:, -k:] - rgt[:, -k:]).mean() + 0.02 * k
        if s > best:
            best, bx = s, cx
    return x0 + bx


def trace(inkm, start, d0, maxlen, thr=0.3, step=1.5, gap=4, turn=55, stop=None, back_x=True, steep=None):
    """follow a drawn line from start, heading d0 (dx, dy), as far as it goes. Turns of up to `turn` degrees per step; it ends
    where the line ends (more than `gap` empty steps), turns back (back_x: its x direction reverses) or stop(x, y) says so.
    -> list of [x, y] on the line (start first)"""
    H, W = inkm.shape
    p = np.array(start, np.float64)
    d = np.array(d0, np.float64); d /= max(1e-9, np.hypot(*d))
    sx = np.sign(d[0]) if abs(d[0]) > 0.3 else 0.0
    pts = [[float(p[0]), float(p[1])]]
    miss = 0
    angs = np.radians(np.arange(-turn, turn + 1, 7.5))

    def v(q):
        x, y = int(round(q[0])), int(round(q[1]))
        return inkm[y, x] if 0 <= x < W and 0 <= y < H else -1.0
    n = 0
    while n < maxlen / step:
        n += 1
        best, bq, bd = -1.0, None, None
        for t in angs:
            c, s = math.cos(t), math.sin(t)
            dd = np.array([d[0] * c - d[1] * s, d[0] * s + d[1] * c])
            q = p + step * dd
            val = v(q) - 0.002 * abs(math.degrees(t))
            if val > best:
                best, bq, bd = val, q, dd
        if best < thr:                                 # a sharp corner of the line (the mouth line meets the cheek fold)
            for t in np.radians(np.r_[np.arange(-100, -turn, 7.5), np.arange(turn + 7.5, 101, 7.5)]):
                c, s = math.cos(t), math.sin(t)
                dd = np.array([d[0] * c - d[1] * s, d[0] * s + d[1] * c])
                q = p + 2 * step * dd
                val = v(q) - 0.003 * abs(math.degrees(t))
                if val > best:
                    best, bq, bd = val, q, dd
        if best >= thr:
            nrm = np.array([-bd[1], bd[0]])            # re-centre on the stroke
            vals = [(v(bq + k * nrm), k) for k in (-2, -1, 0, 1, 2)]
            mx = max(vals)[0]
            ks = [k for val, k in vals if val >= mx - 0.05]
            bq = bq + nrm * (sum(ks) / len(ks)) * 0.5
            d = 0.65 * d + 0.35 * bd
            d /= max(1e-9, np.hypot(*d))
            p = bq
            miss = 0
            if back_x and sx and d[0] * sx < -0.35:
                break
            if steep is not None and abs(d[1]) > steep:
                break
            if stop is not None and stop(p[0], p[1]):
                break
            pts.append([float(p[0]), float(p[1])])
        else:
            miss += 1
            if miss > gap:
                break
            p = p + step * d
    return pts


def _trace(inkm, start, direction, maxlen, thr=0.3, maxstep=2, gap=3):
    pts = trace(inkm, start, (direction, 0), maxlen, thr=thr)
    return pts[-1]


def _runs(v, thr):
    """[(start, end)] of the runs where v >= thr"""
    e = np.diff(np.r_[0, (np.asarray(v) >= thr).astype(np.int8), 0])
    return list(zip(np.nonzero(e == 1)[0].tolist(), (np.nonzero(e == -1)[0] - 1).tolist()))


def analyze(rgba, head_box, view, eyes=None, mtype='muzzle'):
    """the landmarks from the picture alone. head_box = (x0, y0, x1, y1) of the head. eyes = [(cx, cy), ...]. -> lm or None
    lm also carries 'line': the traced mouth line (a list of points, left to right)"""
    a = np.asarray(rgba)
    inkm = ink(a)
    x0, y0, x1, y1 = [float(v) for v in head_box]
    hw, hh = x1 - x0, y1 - y0
    vk = view_kind(view)
    fc = facing_of(view)
    al = a[..., 3] > 100
    lw = line_width(a)
    ey = max((e[1] for e in eyes), default=None) if eyes else None
    if vk == 'front':
        ax = _axis(a, head_box, eyes)
        top = (ey + 0.02 * hh) if ey is not None else y0 + 0.3 * hh
        if mtype == 'beak':
            return _beak_front(a, inkm, head_box, ax, top)
        if mtype == 'fish':
            return _fish_front(a, inkm, head_box, ax, top)
        nb = nose_blob(a, (ax - 0.25 * hw, top, ax + 0.25 * hw, y1), ax)
        start_y = int(nb[2][3]) if nb else int(top)
        nm = nb[0] if nb else None
        best = None
        col = inkm[:, int(round(ax)) - 1:int(round(ax)) + 2].max(1)
        for yy in range(start_y, int(min(a.shape[0] - 1, y1))):
            if col[yy] < 0.3 or (nm is not None and nm[yy, int(ax)]):
                continue
            stop = (lambda x, y: nm[int(round(y)) % nm.shape[0], int(round(x)) % nm.shape[1]]) if nm is not None else None
            tl = trace(inkm, (ax, yy), (-1, 0), 0.6 * hw, stop=stop)
            tr = trace(inkm, (ax, yy), (1, 0), 0.6 * hw, stop=stop)
            cl, cr = tl[-1], tr[-1]
            wdt = cr[0] - cl[0]
            if wdt >= 0.12 * hw and abs((cr[0] - ax) - (ax - cl[0])) < 0.4 * wdt:
                best = (tl, tr, yy)
                break
        if not best:
            return None
        tl, tr, yy = best
        cl, cr = tl[-1], tr[-1]
        line = tl[::-1] + tr[1:]
        # the chin: under the lip line's own stroke, the next line down the axis (or the end of the head)
        runs = [r for r in _runs(col[yy:int(min(a.shape[0], y1 + 0.3 * hh))], 0.35)]
        chin = None
        if len(runs) >= 2:
            r2 = runs[1]
            cy = yy + (r2[0] + r2[1]) / 2.0
            if cy - yy <= 0.9 * (cr[0] - cl[0]):
                chin = [ax, cy]
        if chin is None:
            chin = [ax, yy + 0.4 * (cr[0] - cl[0])]
        lm = {'corner_L': cl, 'corner_R': cr, 'lip': [float(ax), float(yy)], 'chin': chin, 'how': 'image', 'view': vk, 'line': line}
        if nb:
            lm['nose'] = list(nb[1]); lm['nose_box'] = list(nb[2])
        return lm
    if fc == 0:
        return None
    # side / 3q: the tip is the farthest point of the head on the facing side
    Y0, Y1, X0, X1 = int(max(0, y0)), int(min(a.shape[0], y1)), int(max(0, x0)), int(min(a.shape[1], x1))
    sub = al[Y0:Y1, X0:X1]
    if not sub.any():
        return None
    cols = np.nonzero(sub.any(0))[0]
    xt = (cols.max() if fc > 0 else cols.min()) + X0
    rows = np.nonzero(al[Y0:Y1, xt])[0] + Y0
    yt = float(rows.mean()) if len(rows) else (y0 + y1) / 2.0
    lm = {'tip': [float(xt), yt], 'how': 'image', 'view': vk}
    if mtype == 'beak':
        r = _beak_side(a, inkm, head_box, (xt, yt), fc)
        if r:
            lm.update(r)
            return lm
        return None
    nb = None
    if mtype in ('muzzle', 'serpent'):
        nb = nose_blob(a, (xt - 0.3 * hw, yt - 0.2 * hh, xt + 0.3 * hw, yt + 0.2 * hh), near=(xt, yt))
        if nb and abs(nb[1][0] - xt) > 0.2 * hw:
            nb = None
    nm = nb[0] if nb else np.zeros(al.shape, bool)
    ystart = int(nb[2][3]) - int(lw) if nb else int(yt - 0.08 * hh)
    xa = (nb[2][2] if fc > 0 else nb[2][0]) if nb else xt
    outl = _outline_band(al, max(2, int(round(0.9 * lw))))
    best = None
    for yy in range(max(0, ystart), int(min(a.shape[0] - 1, yt + 0.3 * hh))):
        for dx in range(int(lw), int(0.25 * hw)):
            xx = int(round(xa - fc * dx))
            if not (0 <= xx < a.shape[1]) or nm[yy, xx] or outl[yy, xx] or inkm[yy, xx] < 0.45:
                continue
            back = trace(inkm, (xx, yy), (-fc, 0), 0.8 * hw, stop=lambda x, y: bool(nm[int(round(y)), int(round(x))]), steep=0.8)
            if abs(back[-1][0] - xx) < 0.1 * hw:
                continue
            fwd = trace(inkm, (xx, yy), (fc, 0), 0.25 * hw, turn=70, stop=lambda x, y: bool(nm[int(round(y)), int(round(x))]))
            # 1.5.1: a mouth stays under the eye and reaches the snout's front (not a line climbing the head's outline)
            if ey is not None and min(p[1] for p in fwd + back) < ey:
                continue
            if abs(fwd[-1][0] - xa) > 0.2 * hw:
                continue
            best = (fwd, back)
            break
        if best:
            break
    if not best:
        return None
    fwd, back = best
    line = fwd[::-1] + back[1:]                      # tip end -> corner
    s, e = line[0], line[-1]
    lm['lip'] = s
    lm['corner_R' if fc < 0 else 'corner_L'] = e
    L = abs(s[0] - e[0])
    lm['hinge'] = [e[0] - fc * 0.15 * L, e[1] - 0.04 * L]
    if fc < 0:
        line = line[::-1]
    lm['line'] = line
    # the chin: under the line, the next drawn line or the end of the head (looked for in the front half of the mouth)
    xm = int(round(s[0] - fc * 0.3 * L))
    c2 = inkm[:, max(0, xm - 1):xm + 2].max(1)
    ly = int(round(path_y(np.asarray(line), xm)))
    runs = _runs(c2[ly:int(min(a.shape[0], ly + 0.6 * L))], 0.35)
    gaps = np.nonzero(~al[ly:int(min(a.shape[0], ly + 0.6 * L)), xm])[0]
    cand = []
    if len(runs) >= 2:
        cand.append(runs[1][0] + (runs[1][1] - runs[1][0]) / 2.0)
    if len(gaps):
        cand.append(float(gaps[0]))
    cy = ly + (min(cand) if cand else 0.25 * L)
    cy = min(cy, ly + (0.35 if mtype == 'fish' else 0.6) * L)
    lm['chin'] = [float(xm), float(max(cy, ly + 2 * lw))]
    if nb:
        lm['nose'] = list(nb[1]); lm['nose_box'] = list(nb[2])
    return lm


def _outline_band(al, r):
    """pixels within r of the silhouette's edge"""
    return al & _dilate(~al, r)


def _on_outline(al, x, y, r=2):
    """a pixel right at the silhouette's edge (the snout's outline, not the mouth line)"""
    H, W = al.shape
    y0, y1, x0, x1 = max(0, y - r), min(H, y + r + 1), max(0, x - r), min(W, x + r + 1)
    return not al[y0:y1, x0:x1].all()


def _colour_region(a, seed, inkm, limit_box, tol=60):
    """flood fill of the colour at seed, stopped by lines and by the box -> bool mask"""
    H, W = a.shape[:2]
    x0, y0, x1, y1 = [int(round(v)) for v in limit_box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    sx, sy = int(round(seed[0])), int(round(seed[1]))
    if not (x0 <= sx < x1 and y0 <= sy < y1):
        return np.zeros((H, W), bool)
    sub = a[y0:y1, x0:x1, :3].astype(np.float32)
    col = np.median(a[max(0, sy - 1):sy + 2, max(0, sx - 1):sx + 2, :3].reshape(-1, 3).astype(np.float32), 0)
    okm = (np.abs(sub - col).sum(2) < tol) & (inkm[y0:y1, x0:x1] < 0.45) & (a[y0:y1, x0:x1, 3] > 100)
    lab, n = _components(okm)
    k = lab[sy - y0, sx - x0]
    out = np.zeros((H, W), bool)
    if k:
        out[y0:y1, x0:x1] = lab == k
    return out


def _beak_front(a, inkm, box, ax, top):
    """a beak seen from the front: down the face's axis, two runs of the beak's colour (upper / lower beak) with a drawn line
    between them = the seam; the corners = the widest points of the beak at the seam's height"""
    x0, y0, x1, y1 = box
    hw, hh = x1 - x0, y1 - y0
    al = a[..., 3] > 100
    X = int(round(ax))
    fy0, fy1 = int(max(0, y0 + 0.15 * hh)), int(max(1, top))
    face = np.median(a[fy0:fy1, int(ax - 0.3 * hw):int(ax + 0.3 * hw), :3].reshape(-1, 3).astype(np.float32), 0)
    ys = np.arange(int(top), int(min(a.shape[0], y1 + 0.1 * hh)))
    colv = a[ys, X, :3].astype(np.float32)
    inkv = inkm[ys, X]
    other = (np.abs(colv - face).sum(1) > 90) & (inkv < 0.35) & al[ys, X]
    runs = [r for r in _runs(other.astype(np.float32), 0.5) if r[1] - r[0] >= 3]
    for r1, r2 in zip(runs[:-1], runs[1:]):
        c1 = np.median(colv[r1[0]:r1[1] + 1], 0); c2 = np.median(colv[r2[0]:r2[1] + 1], 0)
        if np.abs(c1 - c2).sum() > 120:
            continue
        mid = ys[r1[1]] + 1, ys[r2[0]] - 1
        seg = inkv[r1[1] + 1:r2[0]]
        if not len(seg) or seg.max() < 0.35 or (mid[1] - mid[0]) > 0.08 * hh:
            continue
        sy = mid[0] + int(np.argmax(seg))
        upper = _colour_region(a, (X, ys[(r1[0] + r1[1]) // 2]), inkm, (ax - 0.5 * hw, top - 0.1 * hh, ax + 0.5 * hw, y1 + 0.1 * hh))
        lower = _colour_region(a, (X, ys[(r2[0] + r2[1]) // 2]), inkm, (ax - 0.5 * hw, top - 0.1 * hh, ax + 0.5 * hw, y1 + 0.1 * hh))
        if lower.sum() < 30 or upper.sum() < 30:
            continue
        both = _dilate(upper | lower, int(line_width(a)) + 1) & al
        yy, xx = np.nonzero(both)
        iL, iR = np.argmin(xx), np.argmax(xx)
        cl, cr = [float(xx[iL]), float(yy[iL])], [float(xx[iR]), float(yy[iR])]
        ly, lx = np.nonzero(lower)
        return {'corner_L': cl, 'corner_R': cr, 'lip': [float(ax), float(sy)], 'chin': [float(ax), float(ly.max())],
                'nose': [float(ax), float(np.nonzero(upper)[0].min())], 'how': 'image', 'view': 'front',
                'region_box': [float(xx.min()), float(yy.min()), float(xx.max()), float(yy.max())]}
    return None


def _fish_front(a, inkm, box, ax, top):
    """fish lips from the front: the dark opening near the axis, and the lips round it (rays out to the second drawn line)"""
    x0, y0, x1, y1 = box
    hw, hh = x1 - x0, y1 - y0
    L = _lum(a[..., :3])
    sub_y0, sub_y1 = int(top), int(min(a.shape[0], y1))
    sx0, sx1 = int(max(0, ax - 0.3 * hw)), int(min(a.shape[1], ax + 0.3 * hw))
    if sub_y1 - sub_y0 < 6:
        return None
    # the opening: a blob darker than the face round it (not necessarily black: a dark red mouth)
    reg = a[sub_y0:sub_y1, sx0:sx1]
    Ls = L[sub_y0:sub_y1, sx0:sx1]
    face = np.median(Ls[reg[..., 3] > 100]) if (reg[..., 3] > 100).any() else 128
    dark = (Ls < face * 0.62) & (reg[..., 3] > 100) & (inkm[sub_y0:sub_y1, sx0:sx1] < 0.9)
    lw = line_width(a)
    core = _erode(dark, max(1, int(round(lw * 0.75))))
    lab, n = _components(core)
    best, bs = None, 0
    for k in range(1, n + 1):
        m = lab == k
        ys, xs = np.nonzero(m)
        if len(xs) < 8:
            continue
        cx = xs.mean() + sx0
        bw, bh = int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1
        fill = len(xs) / float(bw * bh)
        if fill < 0.45 or bw > 0.5 * hw:
            continue
        sc = len(xs) * fill / (1 + (abs(cx - ax) / (0.1 * hw)) ** 2)
        if sc > bs:
            bs, best = sc, (xs.mean() + sx0, ys.mean() + sub_y0, bw / 2.0 + lw, bh / 2.0 + lw)
    if not best:
        return None
    cx, cy, hrx, hry = best
    rad = []
    for t in np.linspace(0, 2 * math.pi, 24, endpoint=False):
        c, s = math.cos(t), math.sin(t)
        r0 = math.hypot(hrx * c, hry * s)
        rs = np.arange(r0, r0 + 0.25 * hw)
        xs = np.clip((cx + rs * c).astype(int), 0, a.shape[1] - 1); ys = np.clip((cy + rs * s).astype(int), 0, a.shape[0] - 1)
        runs = _runs(inkm[ys, xs], 0.4)
        runs = [r for r in runs if r[1] - r[0] <= 3 * lw]
        if runs:
            rad.append((t, rs[runs[-1][1]] if len(runs) <= 2 else rs[runs[1][1]]))
    if len(rad) < 12:
        return None
    rx = float(np.median([abs(r * math.cos(t)) for t, r in rad if abs(math.cos(t)) > 0.8]))
    ry = float(np.median([abs(r * math.sin(t)) for t, r in rad if abs(math.sin(t)) > 0.8]))
    if not (hrx < rx < 0.45 * hw and hry < ry < 0.45 * hh):
        return None
    return {'o': [float(cx), float(cy)], 'o_hole': [float(hrx), float(hry)], 'o_lips': [rx + lw / 2.0, ry + lw / 2.0],
            'corner_L': [float(cx - rx), float(cy)], 'corner_R': [float(cx + rx), float(cy)], 'lip': [float(cx), float(cy)],
            'chin': [float(cx), float(cy + ry)], 'how': 'image', 'view': 'front'}


def _beak_side(a, inkm, box, tip, fc):
    """a beak from the side: the seam starts at the tip and runs back into the head between the two halves (not on the outline)"""
    xt, yt = tip
    x0, y0, x1, y1 = box
    hw, hh = x1 - x0, y1 - y0
    al = a[..., 3] > 100
    lw = line_width(a)
    outl = _outline_band(al, max(2, int(round(0.9 * lw))))
    best = None
    for k in np.linspace(0.04, 0.2, 9):
        xx = int(round(xt - fc * k * hw))
        if not (0 <= xx < a.shape[1]):
            continue
        for yy in range(int(max(0, yt - 0.15 * hh)), int(min(a.shape[0], yt + 0.15 * hh))):
            if inkm[yy, xx] < 0.45 or outl[yy, xx]:
                continue
            back = trace(inkm, (xx, yy), (-fc, 0), 0.7 * hw, steep=0.7)
            fwd = trace(inkm, (xx, yy), (fc, 0), 0.3 * hw, turn=40, steep=0.7)
            ln = abs(back[-1][0] - fwd[-1][0])
            if ln >= 0.12 * hw and (best is None or ln > best[0]):
                best = (ln, fwd, back)
        if best:
            break
    if not best:
        return None
    _, fwd, back = best
    line = fwd[::-1] + back[1:]
    s, e = line[0], line[-1]
    L = abs(s[0] - e[0])
    mx = (s[0] + e[0]) / 2.0
    my = float(path_y(np.asarray(sorted(line)), mx))
    reg = _colour_region(a, (mx, my + lw + 2), inkm, (min(s[0], e[0]) - 4, my - 2, max(s[0], e[0]) + 4, my + L))
    chin = [mx, my + 0.3 * L]
    if reg.sum() > 10:
        ry, rx = np.nonzero(reg)
        chin = [float(rx[np.argmax(ry)]), float(ry.max())]
    if fc < 0:
        line = line[::-1]
    return {'lip': [float(s[0]), float(s[1])], ('corner_R' if fc < 0 else 'corner_L'): e, 'hinge': [e[0] - fc * 0.03 * L, e[1]], 'chin': chin, 'line': line}


# ================================================================ landmarks: the AI
AI_PROMPT = """This is the HEAD of a cartoon character cut-out ({w}x{h} px), seen {view}. I will animate its mouth as a cut-out puppet.
Mark the mouth exactly. Return ONLY JSON:
{{"type": "muzzle|beak|fish|serpent|cartoon|none", "teeth": "fangs|flat|rodent|many|none",
 "nose": [x, y],          // front/3q: centre of the nose pad (beak: top of the beak); side: the tip of the snout / beak
 "corner_L": [x, y] or null, "corner_R": [x, y] or null,   // the two ends of the mouth line (screen left / right). Side view: only the visible corner
 "lip": [x, y],           // a point ON the mouth line (front: right under the nose, where the line from the nose meets the lips)
 "chin": [x, y],          // the lowest point of the lower jaw / lower lip / lower beak
 "hinge": [x, y] or null, // side / 3q: where the lower jaw turns (behind the mouth corner)
 "eyes": [[x, y], ...],   // the centre of each visible eye
 "gill": [[x, y], [x, y]] or null,   // fish only: the top and bottom end of the gill cover line
 "ears": [[[bx, by], [tx, ty]], ...],   // each ear: its base centre and its tip (empty if no separate ears)
 "confidence": 0-1}}
type: muzzle = an animal snout with a jaw (dog, wolf, cat, horse...); beak = bird; fish = fish lips; cartoon = a flat cartoon face with a drawn mouth (no snout).
x, y are pixels of THIS image."""


def ai_landmarks(rgba, head_box, ask, view, hint=''):
    """the AI marks the mouth on the head crop. ask(prompt, png_b64) -> dict. -> lm (character space) or None"""
    import base64, io
    a = np.asarray(rgba)
    x0, y0, x1, y1 = [int(round(v)) for v in head_box]
    pad = int(0.12 * max(x1 - x0, y1 - y0))
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(a.shape[1], x1 + pad), min(a.shape[0], y1 + pad)
    im = Image.fromarray(a[Y0:Y1, X0:X1]).convert('RGBA')
    s = min(3.0, 768.0 / max(im.size))
    sm = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    bg = Image.new('RGB', sm.size, (255, 255, 255)); bg.paste(sm, (0, 0), sm)
    buf = io.BytesIO(); bg.save(buf, 'PNG')
    vk = view_kind(view)
    vw = {'front': 'from the front', '3q': 'in three-quarter view (facing %s)' % ('left' if facing_of(view) < 0 else 'right'),
          'side': 'from the side (facing %s)' % ('left' if facing_of(view) < 0 else 'right')}.get(vk, 'from the front')
    try:
        r = ask(AI_PROMPT.format(w=sm.width, h=sm.height, view=vw) + ('\nThe character: ' + hint[:120] if hint else ''), base64.b64encode(buf.getvalue()).decode())
    except Exception:
        return None
    if not isinstance(r, dict):
        return None

    def P(v):
        try:
            x, y = float(v[0]) / s + X0, float(v[1]) / s + Y0
            return [round(x, 1), round(y, 1)] if 0 <= x < a.shape[1] and 0 <= y < a.shape[0] else None
        except (TypeError, ValueError, IndexError):
            return None
    lm = {'how': 'ai', 'view': vk, 'type': r.get('type') if r.get('type') in TYPES else None, 'teeth': r.get('teeth') if r.get('teeth') in TEETH else None}
    try:
        g = r.get('gill')
        if g and P(g[0]) and P(g[1]):
            lm['gill'] = [P(g[0]), P(g[1])]
    except (TypeError, IndexError):
        pass
    for k in ('nose', 'corner_L', 'corner_R', 'lip', 'chin', 'hinge'):
        if r.get(k) is not None:
            p = P(r[k])
            if p:
                lm[k] = p
    lm['eyes'] = [p for p in (P(e) for e in (r.get('eyes') or [])[:2]) if p]
    ears = []
    for e in r.get('ears') or []:
        try:
            b, t = P(e[0]), P(e[1])
            if b and t:
                ears.append([b, t])
        except (TypeError, IndexError):
            pass
    lm['ears'] = ears[:2]
    if vk == 'side' and 'nose' in lm:
        lm['tip'] = lm['nose']
    try:
        lm['conf'] = float(r.get('confidence') or 0.5)
    except (TypeError, ValueError):
        lm['conf'] = 0.5
    if 'lip' not in lm or not (lm.get('corner_L') or lm.get('corner_R')):
        return None
    return lm


def agree(A, B, scale):
    """do two landmark sets describe the same mouth? -> (ok, worst distance / scale)"""
    if not A or not B:
        return False, 9.0
    ds = []
    for k in ('corner_L', 'corner_R', 'lip'):
        if A.get(k) and B.get(k):
            ds.append(math.hypot(A[k][0] - B[k][0], A[k][1] - B[k][1]) / max(1.0, scale))
    if len(ds) < 2:
        return False, 9.0
    w = max(ds)
    return w <= 0.12, round(w, 3)


# ================================================================ the rig
def _corners(lm, vk, fc):
    """-> (left end, right end) of the mouth line in x order; side / 3q: the tip end and the corner"""
    if vk == 'front':
        cl, cr = lm.get('corner_L'), lm.get('corner_R')
        if not cl or not cr:
            return None
        return (cl, cr) if cl[0] <= cr[0] else (cr, cl)
    c = lm.get('corner_L') or lm.get('corner_R')
    t = lm.get('lip') or lm.get('tip')
    if not c or not t:
        return None
    return (t, c) if t[0] <= c[0] else (c, t)


def make_rig(rgba, lm, mtype, view, inkm=None, nose_mask=None):
    """landmarks -> the rig: the exact cut path (pixel by pixel on the line), the corners, chin, hinge, how far it opens. None if impossible"""
    a = np.asarray(rgba)
    vk, fc = view_kind(view), facing_of(view)
    if vk == 'back':
        return None
    if vk == 'front' and mtype == 'fish' and lm.get('o') and lm.get('o_lips'):
        c, lr, hr = lm['o'], lm['o_lips'], lm.get('o_hole') or [lm['o_lips'][0] * 0.35, lm['o_lips'][1] * 0.25]
        xs = np.arange(int(c[0] - lr[0]), int(c[0] + lr[0]) + 1, dtype=np.float32)
        return {'v': MV, 'type': mtype, 'vk': vk, 'face': 0, 'mode': 'o', 'gshape': 'o', 'o': [float(c[0]), float(c[1])],
                'o_lips': [float(lr[0]), float(lr[1])], 'o_hole': [float(hr[0]), float(hr[1])],
                'path': [[float(x), float(c[1])] for x in xs], 'L': [float(c[0] - lr[0]), float(c[1])], 'R': [float(c[0] + lr[0]), float(c[1])],
                'chin': [float(c[0]), float(c[1] + lr[1])], 'D': float(lr[1])}
    ends = _corners(lm, vk, fc)
    if not ends:
        return None
    if inkm is None:
        inkm = ink(a)
    edg = edges(a)
    cost = 1.0 - np.maximum(inkm, 0.55 * edg) + 0.02
    if nose_mask is not None:
        cost = np.where(nose_mask, 50.0, cost)          # the cut never goes through the nose
    L_, R_ = ends
    span = max(4.0, R_[0] - L_[0])
    via = []
    if vk == 'front' and lm.get('lip') and L_[0] + 2 < lm['lip'][0] < R_[0] - 2:
        via = [snap(inkm, lm['lip'], max(2, 0.04 * span))]
    for p in lm.get('via') or []:
        if L_[0] + 1 < p[0] < R_[0] - 1:
            via.append(list(p))
    band = max(5, int(0.32 * span))
    line = lm.get('line')
    if line and len(line) >= 3 and abs(line[0][0] - L_[0]) < 3 and abs(line[-1][0] - R_[0]) < 3:
        path = mono_path(line)                          # the traced line itself: already on the drawn stroke
    else:
        path = dp_path(cost, L_, R_, band=band, through=via, maxstep=3)
    if len(path) < 3:
        return None
    chin = lm.get('chin')
    lipmid = float(path_y(path, (L_[0] + R_[0]) / 2.0))
    if not chin:
        chin = [(L_[0] + R_[0]) / 2.0, lipmid + 0.5 * span]
    if vk == 'front':
        mode = 'rigid' if mtype == 'beak' else 'soft'
        gshape = 'tent' if mtype == 'beak' else 'ellipse'
    elif vk == '3q':
        mode, gshape = ('rigid' if mtype == 'beak' else 'soft'), 'wedge'
    else:
        mode, gshape = 'rotate', 'wedge'
    D = max(4.0, chin[1] - float(path_y(path, chin[0])))
    gL, gR = gap_ends(path, (lm['lip'][0] if vk == 'front' and lm.get('lip') else None))
    if vk != 'front':                                   # the gap runs all the way to the snout's tip end
        if fc < 0:
            gL = float(path[0][0])
        else:
            gR = float(path[-1][0])
    rig = {'v': MV, 'type': mtype, 'vk': vk, 'face': fc, 'mode': mode, 'gshape': gshape, 'gL': gL, 'gR': gR,
           'path': [[round(float(x), 1), round(float(y), 1)] for x, y in path], 'L': [float(L_[0]), float(L_[1])], 'R': [float(R_[0]), float(R_[1])],
           'chin': [float(chin[0]), float(chin[1])], 'D': round(D, 1)}
    if vk == 'front':
        rig['d'] = round(DROP.get(mtype, 0.45) * span, 1)
    elif vk == '3q':
        rig['d'] = round(DROP.get(mtype, 0.45) * span * 0.75, 1)
        rig['tip_x'] = float(L_[0] if fc < 0 else R_[0])
    else:
        h = lm.get('hinge')
        c = L_ if fc > 0 else R_                        # facing right: the tip is the right end -> the corner is the left end
        if not h:
            h = [c[0] - fc * 0.18 * span, c[1] - 0.05 * span]
        rig['hinge'] = [float(h[0]), float(h[1])]
        rig['amax'] = AMAX.get(mtype, 20.0)
        rig['tip_x'] = float(R_[0] if fc > 0 else L_[0])
    return rig


def mono_path(line):
    """a traced line -> one point per column, x increasing (small backward wiggles of the trace dropped)"""
    P = np.asarray(line, np.float64)
    if P[0, 0] > P[-1, 0]:
        P = P[::-1]
    keep = [P[0]]
    for p in P[1:]:
        if p[0] > keep[-1][0] + 1e-3:
            keep.append(p)
    K = np.asarray(keep)
    xs = np.arange(int(math.ceil(K[0, 0])), int(math.floor(K[-1, 0])) + 1, dtype=np.float64)
    if len(xs) < 2:
        return K.astype(np.float32)
    return np.c_[xs, np.interp(xs, K[:, 0], K[:, 1])].astype(np.float32)


def gap_ends(path, mid_x=None, slope=1.1):
    """the part of the cut that really opens: the flat run of the line round its middle (the steep cheek folds at its ends only stretch)"""
    P = np.asarray(path, np.float32)
    n = len(P)
    if n < 5:
        return float(P[0, 0]), float(P[-1, 0])
    k = 3
    dy = np.abs(np.r_[[0] * k, (P[2 * k:, 1] - P[:-2 * k, 1]) / np.maximum(1e-3, P[2 * k:, 0] - P[:-2 * k, 0]), [0] * k])
    flat = dy <= slope
    i = int(np.argmin(np.abs(P[:, 0] - (mid_x if mid_x is not None else (P[0, 0] + P[-1, 0]) / 2.0))))
    if not flat[i]:
        return float(P[0, 0]), float(P[-1, 0])
    a = i
    while a > 0 and flat[a - 1]:
        a -= 1
    b = i
    while b < n - 1 and flat[b + 1]:
        b += 1
    if P[b, 0] - P[a, 0] < 0.3 * (P[-1, 0] - P[0, 0]):
        return float(P[0, 0]), float(P[-1, 0])
    return float(P[a, 0]), float(P[b, 0])


# ================================================================ the head canvas + masks
def _poly_mask(shape, pts, ss=2):
    H, W = shape
    im = Image.new('L', (W * ss, H * ss), 0)
    if len(pts) >= 3:
        ImageDraw.Draw(im).polygon([(float(x) * ss, float(y) * ss) for x, y in pts], fill=255)
    return np.asarray(im.resize((W, H), Image.BOX), np.float32) / 255.0


def jaw_mask(rgba, rig, inkm=None):
    """the moving piece of a rigid / rotating mouth (lower beak, side jaw), in character space -> float 0..1 mask"""
    a = np.asarray(rgba)
    H, W = a.shape[:2]
    if inkm is None:
        inkm = ink(a)
    al = a[..., 3] > 100
    P = np.asarray(rig['path'], np.float32)
    L_, R_ = rig['L'], rig['R']
    chin = rig['chin']
    if rig['mode'] == 'rotate':
        fc = rig['face']
        h = rig['hinge']
        corner = L_ if fc > 0 else R_
        tipx = rig['tip_x']
        low = max(chin[1], corner[1] + 0.6 * rig['D'])
        # tip -> along the cut -> corner -> round the hinge -> down to the throat -> under the chin -> back to the tip
        seq = P[::-1] if fc > 0 else P                  # from the tip end to the corner
        r = max(3.0, 0.5 * (low - h[1]))
        throat = [h[0], low]
        under = [chin[0], chin[1] + 0.25 * rig['D']]
        poly = [list(map(float, p)) for p in seq] + [[float(h[0]) - fc * r * 0.6, float(h[1])], throat, under, [float(tipx) + fc * 4, float(chin[1] + 0.25 * rig['D'])],
                                                     [float(tipx) + fc * 4, float(seq[0][1])]]
        m = _poly_mask((H, W), poly)
        if rig['type'] == 'beak':                     # the lower beak: its own colour region under the seam
            reg = _colour_region(a, ((L_[0] + R_[0]) / 2.0, path_y(P, (L_[0] + R_[0]) / 2.0) + 3), inkm,
                                 (min(L_[0], R_[0]) - 6, min(L_[1], R_[1]) - 2, max(L_[0], R_[0]) + 6, chin[1] + 6))
            if reg.sum() > 0.25 * m.sum():
                m = np.maximum(m * 0, _grow_with_lines(reg, inkm, P, 4).astype(np.float32))
        m = m * al
        return _below_cut(m, P)
    # rigid (front beak): the lower beak region under the seam
    xc = (L_[0] + R_[0]) / 2.0
    reg = _colour_region(a, (xc, path_y(P, xc) + max(3, 0.15 * rig['D'])), inkm, (L_[0] - 6, min(L_[1], R_[1]) - 2, R_[0] + 6, chin[1] + 6))
    if reg.sum() < 20:
        pts = [list(map(float, p)) for p in P] + [[R_[0], R_[1]]] + [[xc + (R_[0] - xc) * math.cos(t), path_y(P, xc) + rig['D'] * math.sin(t)]
                                                                      for t in np.linspace(0, math.pi, 24)]
        return _below_cut(_poly_mask((H, W), pts) * al, P)
    return _below_cut(_grow_with_lines(reg, inkm, P, 4).astype(np.float32) * al, P)


def _grow_with_lines(reg, inkm, P, r):
    """a colour region + the drawn outline around it (the outline moves with the piece)"""
    g = np.asarray(Image.fromarray(reg.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * r + 1))) > 0
    return reg | (g & (inkm > 0.25))


def _below_cut(m, P):
    """keep only what lies under the cut path (between its ends): the cut runs through the middle of the line"""
    H, W = m.shape
    xs = np.arange(W)
    py = path_y(P, xs)
    x0, x1 = P[:, 0].min(), P[:, 0].max()
    yy = np.arange(H)[:, None]
    keep = (yy >= py[None, :] + 0.0) & (xs[None, :] >= x0 - 1) & (xs[None, :] <= x1 + 1)
    return m * keep


class Head:
    """the head with its mouth: rest picture + how to open it. All in a local canvas whose top-left is box[:2] (character space)."""

    def __init__(self, img, box, rig, under=None, jmask=None, style=None, inside_tex=None):
        self.img = np.asarray(img, np.float32)          # local canvas RGBA (rest)
        self.box = [int(v) for v in box]
        self.rig = rig
        self.under = None if under is None else np.asarray(under, np.float32)
        self.jm = None if jmask is None else np.asarray(jmask, np.float32)
        self.col = dict(DEF_COL, **{k: tuple(v) for k, v in (style or {}).items() if k in DEF_COL})
        self.tex = inside_tex
        self.cache = {}
        ox, oy = self.box[:2]
        self.P = np.asarray(rig['path'], np.float32) - [ox, oy]
        self.L = np.array(rig['L']) - [ox, oy]; self.R = np.array(rig['R']) - [ox, oy]
        self.chin = np.array(rig['chin']) - [ox, oy]

    # ---------------------------------------------------------------- shapes
    def _g(self, xs, o):
        """the gap height per column at open level o"""
        r = self.rig
        d = r.get('d', 0.0) * o
        xL = r.get('gL', r['L'][0]) - self.box[0]
        xR = r.get('gR', r['R'][0]) - self.box[0]
        u = np.clip((xs - xL) / max(1.0, xR - xL), 0, 1)
        if r['gshape'] == 'ellipse':
            s = np.sqrt(np.clip(1 - (2 * u - 1) ** 2, 0, 1))
        elif r['gshape'] == 'tent':
            s = 1 - np.abs(2 * u - 1)
        else:                                           # wedge: 0 at the inner corner -> 1 at the tip side (and beyond it: open to the front)
            tipx = r.get('tip_x', self.rig['R'][0]) - self.box[0]
            s = u if tipx >= (xL + xR) / 2 else 1 - u
        inside = (xs >= xL) & (xs <= xR)
        return d * s * inside

    def _w(self, xs):
        """how much each column of the lower face follows the jaw (1 under the mouth, fading out on the cheeks)"""
        xL, xR = self.L[0], self.R[0]
        span = max(4.0, xR - xL)
        F = 0.75 * span
        w = np.ones_like(xs, dtype=np.float32)
        dl = np.clip((xL - xs) / F, 0, 1); dr = np.clip((xs - xR) / F, 0, 1)
        w = np.where(xs < xL, 0.5 * (1 + np.cos(np.pi * dl)), w)
        w = np.where(xs > xR, 0.5 * (1 + np.cos(np.pi * dr)), w)
        if self.rig['vk'] == '3q':                     # beyond the snout's tip end there is only the upper lip's front: it stays
            tipx = self.rig.get('tip_x', self.rig['R'][0]) - self.box[0]
            Ft = max(2.0, 0.06 * span)
            if tipx <= xL + 1:
                w = np.where(xs < xL, 0.5 * (1 + np.cos(np.pi * np.clip((xL - xs) / Ft, 0, 1))), w)
            else:
                w = np.where(xs > xR, 0.5 * (1 + np.cos(np.pi * np.clip((xs - xR) / Ft, 0, 1))), w)
        return w

    def lip_y(self, xs):
        return path_y(self.P, np.clip(xs, self.P[:, 0].min(), self.P[:, 0].max()))

    # ---------------------------------------------------------------- posing
    def at(self, o, smile=0.0, snarl=0.0, gill=0.0):
        """the head at open level o (0..1), smile (-1 frown .. 1), snarl (0..1), gill (0..1, fish) -> uint8 RGBA local canvas (cached)"""
        o = max(0.0, min(1.0, float(o)))
        gk = int(round(max(0.0, min(1.0, float(gill or 0))) * 4)) if self.rig.get('gill') else 0
        if self.rig['mode'] != 'soft':
            smile = 0.0
            if snarl and self.rig['mode'] == 'rotate' and self.rig['type'] in ('muzzle', 'serpent'):
                o = max(o, 0.14 * snarl)
            snarl = 0.0
        k = (int(round(o * (LEVELS - 1))), int(round(max(-1, min(1, smile)) * 4)), int(round(max(0, min(1, snarl)) * 4)), gk)
        if k not in self.cache:
            if len(self.cache) > 3 * LEVELS:
                self.cache.clear()
            im = self._pose(k[0] / float(LEVELS - 1), k[1] / 4.0, k[2] / 4.0)
            if gk:
                im = self._gill(im, gk / 4.0)
            self.cache[k] = im
        return self.cache[k]

    def _gill(self, out, a):
        """a fish breathes: the gill cover (the line the AI marked) lifts away a little"""
        g = self.rig.get('gill')
        ox, oy = self.box[:2]
        p0, p1 = np.array(g[0], np.float32) - [ox, oy], np.array(g[1], np.float32) - [ox, oy]
        L = float(np.hypot(*(p1 - p0)))
        if L < 4:
            return out
        H, W = out.shape[:2]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        v = p1 - p0
        t = np.clip(((xx - p0[0]) * v[0] + (yy - p0[1]) * v[1]) / (L * L), 0, 1)
        d2 = (xx - p0[0] - t * v[0]) ** 2 + (yy - p0[1] - t * v[1]) ** 2
        f = a * 0.07 * L * np.exp(-d2 / (2 * (0.16 * L) ** 2)) * np.sin(np.pi * t)
        fc = self.rig.get('face') or 1
        return _sample_xy(out.astype(np.float32), xx + fc * f, yy).clip(0, 255).astype(np.uint8)

    def _pose(self, o, sm=0.0, sn=0.0):
        if o <= 1e-4 and not sm and not sn:
            return self.img.clip(0, 255).astype(np.uint8)
        m = self.rig['mode']
        if m == 'soft':
            out, cov = self._soft(o, sn)
            if sm:
                out = self._smile(out, sm)
        elif m == 'o':
            out, cov = self._o(o)
        elif m == 'rigid':
            out, cov = self._rigid(o)
        else:
            out, cov = self._rotate(o)
        return out

    def _smile(self, out, sm):
        """the mouth corners up (smile) or down (frown): a soft lift round each corner"""
        H, W = out.shape[:2]
        span = max(4.0, self.R[0] - self.L[0])
        A, rr = 0.075 * span * sm, 0.3 * span
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        f = np.zeros((H, W), np.float32)
        for c in (self.L, self.R):
            f += np.exp(-((xx - c[0]) ** 2 + (yy - c[1]) ** 2) / (2 * rr * rr))
        return _sample_rows(out.astype(np.float32), yy + A * f).clip(0, 255).astype(np.uint8)

    def _soft(self, o, sn=0.0):
        img = self.img
        H, W = img.shape[:2]
        r = self.rig
        d = r['d'] * o
        xs = np.arange(W, dtype=np.float32)
        lip = self.lip_y(xs)
        g = self._g(xs, o)
        span = max(4.0, self.R[0] - self.L[0])
        gu = self._g(xs, 1.0) / max(1e-6, r['d']) * 0.12 * span * sn if sn else np.zeros(W, np.float32)   # snarl: the upper lip lifts
        Lup = 0.5 * span
        w = self._w(xs)
        D = max(4.0, r['D'])
        xc = (self.L[0] + self.R[0]) / 2.0
        hw = max(2.0, (self.R[0] - self.L[0]) / 2.0)
        u = np.clip((xs - xc) / hw, -1, 1)
        Dx = D * np.where((xs >= self.L[0]) & (xs <= self.R[0]), 0.55 + 0.45 * np.sqrt(np.clip(1 - u * u, 0, 1)), 0.55)
        chin = lip + Dx
        Ldec = max(2.2 * r['d'], 0.9 * D)
        dj = d * w                                      # where the chin ends up
        ys = np.arange(H, dtype=np.float32)[:, None]
        t1 = np.clip((ys - lip[None, :]) / Dx[None, :], 0, 1)
        t2 = np.clip((ys - chin[None, :]) / Ldec, 0, 1)
        s2 = t2 * t2 * (3 - 2 * t2)
        dy = np.where(ys < lip[None, :], 0.0, np.where(ys <= chin[None, :], g[None, :] + (dj - g)[None, :] * t1, dj[None, :] * (1 - s2)))
        Y = ys + dy                                     # forward map of every source row
        out = np.zeros_like(img)
        cov = np.zeros((H, W), np.float32)
        sy_all = np.full((H, W), -1.0, np.float32)
        yo = np.arange(H, dtype=np.float32)
        for x in range(W):
            if dj[x] < 0.05 and g[x] < 0.05 and gu[x] < 0.05:
                sy_all[:, x] = yo
                continue
            lx, gx = lip[x], g[x]
            ux = gu[x]
            low = ys[:, 0] >= lx
            Yl = Y[low, x]; yl = ys[low, 0]
            if not len(yl):
                sy_all[:, x] = yo
                continue
            Yl = np.r_[lx + gx, Yl]; yl = np.r_[lx, yl]
            if ux > 0.05:                               # above the lip: lifted by ux at the lip, fading out over Lup
                ya = np.arange(0, int(math.ceil(lx)) + 1, dtype=np.float32)
                ya = ya[ya <= lx]
                tt = np.clip(1 - (lx - ya) / Lup, 0, 1)
                Ya = ya - ux * tt * tt * (3 - 2 * tt)
                Ya = np.r_[Ya, lx - ux]; ya = np.r_[ya, lx]
                sy = np.where(yo < lx - ux, np.interp(yo, Ya, ya), np.interp(yo, Yl, yl, right=np.nan))
                gap = (yo >= lx - ux) & (yo < lx + gx)
            else:
                sy = np.where(yo < lx, yo, np.interp(yo, Yl, yl, right=np.nan))
                gap = (yo >= lx) & (yo < lx + gx)
            sy[gap] = lx                                # under the inside's soft edge: the lip itself (never see-through)
            sy_all[:, x] = np.nan_to_num(sy, nan=-1.0)
            if (gx + ux) > 0.05 and img[int(min(H - 1, max(0, lx))), x, 3] > 100:
                cov[:, x] = np.clip(np.minimum(yo + 1, lx + gx) - np.maximum(yo, lx - ux), 0, 1)
        out = _sample_rows(img, sy_all)
        return self._with_inside(out, cov, o), cov

    def _rigid(self, o):
        img, jm = self.img, self.jm
        H, W = img.shape[:2]
        xs = np.arange(W, dtype=np.float32)
        g = self._g(xs, o)
        lip = self.lip_y(xs)
        base = self.under if self.under is not None else _cutout(img, 1 - jm)
        jaw = _cutout(img, jm)
        yo = np.arange(H, dtype=np.float32)
        sy = yo[:, None] - g[None, :]
        moved = _sample_rows(jaw, sy)
        cov = np.clip(np.minimum(yo[:, None] + 1, lip[None, :] + g[None, :]) - np.maximum(yo[:, None], lip[None, :]), 0, 1) * ((xs >= self.L[0]) & (xs <= self.R[0]))[None, :]
        cov = cov.astype(np.float32)
        out = _over(self._with_inside(base, cov, o), moved)
        return out, cov

    def _rotate(self, o):
        img, jm = self.img, self.jm
        H, W = img.shape[:2]
        r = self.rig
        hx, hy = r['hinge'][0] - self.box[0], r['hinge'][1] - self.box[1]
        th = math.radians(r['amax'] * o) * r['face']
        base = self.under if self.under is not None else _cutout(img, 1 - jm)
        jaw = _cutout(img, jm).clip(0, 255).astype(np.uint8)
        c, s = math.cos(th), math.sin(th)
        # inverse map for PIL: output -> source
        a_, b_ = c, s
        inv = (a_, b_, hx - a_ * hx - b_ * hy, -s, c, hy + s * hx - c * hy)
        moved = np.asarray(Image.fromarray(jaw).transform((W, H), Image.AFFINE, inv, resample=Image.BILINEAR), np.float32)
        P = self.P
        fc = r['face']
        seq = P[::-1] if fc > 0 else P                  # tip -> corner
        rot = np.c_[hx + (seq[:, 0] - hx) * c - (seq[:, 1] - hy) * s, hy + (seq[:, 0] - hx) * s + (seq[:, 1] - hy) * c]
        poly = [tuple(p) for p in seq] + [tuple(p) for p in rot[::-1]]
        cov = _poly_mask((H, W), poly)
        sil = np.maximum(img[..., 3], moved[..., 3]) / 255.0
        sil = np.asarray(Image.fromarray((sil * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)), np.float32) / 255.0
        cov = cov * sil
        if r['type'] == 'beak':                        # a beak's front opening shows what is behind it, the inside only near the base
            xs = np.arange(W, dtype=np.float32)
            u = np.clip((xs - hx) * fc / max(1.0, abs(r['tip_x'] - r['hinge'][0])), 0, 1)
            cov = cov * np.clip((0.85 - u) / 0.25, 0, 1)[None, :]
        out = _over(self._with_inside(base, cov, o), moved)
        return out, cov

    def _o(self, o):
        """fish lips from the front: the lips grow into a rounder O, the dark opening grows inside them"""
        img, jm = self.img, self.jm
        H, W = img.shape[:2]
        r = self.rig
        cx, cy = r['o'][0] - self.box[0], r['o'][1] - self.box[1]
        sx, sy = 1.0 - 0.06 * o, 1.0 + 0.32 * o
        base = self.under if self.under is not None else _cutout(img, 1 - jm)
        lips = _cutout(img, jm).clip(0, 255).astype(np.uint8)
        inv = (1 / sx, 0, cx - cx / sx, 0, 1 / sy, cy - cy / sy)
        moved = np.asarray(Image.fromarray(lips).transform((W, H), Image.AFFINE, inv, resample=Image.BILINEAR), np.float32)
        out = _over(base, moved).astype(np.float32)
        hx, hy = r['o_hole'][0] * sx * (1 + 0.35 * o), r['o_hole'][1] * sy * (1 + 1.3 * o)
        lx, ly = r['o_lips'][0] * sx, r['o_lips'][1] * sy
        hx, hy = min(hx, 0.7 * lx), min(hy, 0.7 * ly)
        yy, xx = np.mgrid[0:H, 0:W]
        e = ((xx + 0.5 - cx) / max(1.0, hx)) ** 2 + ((yy + 0.5 - cy) / max(1.0, hy)) ** 2
        lw = max(1.5, self.rig.get('lw', 3.0))
        cov = np.clip((1.0 - e) * min(hx, hy) / 1.5, 0, 1).astype(np.float32)
        out = self._with_inside(out, cov, o).astype(np.float32)
        ring = np.clip(1 - np.abs(np.sqrt(e) - 1) * min(hx, hy) / (lw / 2.0), 0, 1)[..., None]
        out[..., :3] = out[..., :3] * (1 - ring) + np.array(self.col['line'], np.float32) * ring
        return out.clip(0, 255).astype(np.uint8), cov

    # ---------------------------------------------------------------- the inside of the mouth
    def _with_inside(self, base, cov, o):
        if cov.max() <= 0.01:
            return base.clip(0, 255).astype(np.uint8) if base.dtype != np.uint8 else base
        ins = self.inside(cov, o)
        a = (ins[..., 3:4] / 255.0)
        out = base.astype(np.float32).copy()
        out[..., :3] = out[..., :3] * (1 - a) + ins[..., :3] * a
        out[..., 3:4] = np.maximum(out[..., 3:4], ins[..., 3:4])
        if self.rig['mode'] != 'o':                    # the inner edge of the lips, in the character's own line
            r = max(1, int(round(0.45 * self.rig.get('lw', 3.0))))
            g = Image.fromarray((cov > 0.5).astype(np.uint8) * 255)
            ring = np.asarray(g.filter(ImageFilter.MaxFilter(2 * r + 1)).filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255.0
            ring = np.clip(ring - cov, 0, 1) * (out[..., 3] / 255.0)
            out[..., :3] = out[..., :3] * (1 - ring[..., None]) + np.array(self.col['line'], np.float32) * ring[..., None]
        return out.clip(0, 255).astype(np.uint8)

    def inside(self, cov, o):
        """the mouth's inside for this gap: dark, shaded, tongue, teeth by species (or the AI picture's own inside)"""
        H, W = cov.shape
        ys, xs = np.nonzero(cov > 0.02)
        out = np.zeros((H, W, 4), np.float32)
        if not len(xs):
            return out
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        sub = cov[y0:y1, x0:x1]
        top = np.full(x1 - x0, np.nan, np.float32); bot = np.full(x1 - x0, np.nan, np.float32)
        on = sub > 0.02
        anyc = on.any(0)
        idx = np.arange(y1 - y0, dtype=np.float32)
        top[anyc] = np.array([idx[on[:, i]].min() for i in np.nonzero(anyc)[0]])
        bot[anyc] = np.array([idx[on[:, i]].max() + 1 for i in np.nonzero(anyc)[0]])
        ss = 2
        Wc, Hc = (x1 - x0) * ss, (y1 - y0) * ss
        im = Image.new('RGBA', (Wc, Hc), self.col['mouth_in'] + (255,))
        dr = ImageDraw.Draw(im)
        if self.tex is not None:                        # the inside from the AI's open-mouth picture, fitted to the gap
            t = Image.fromarray(self.tex).convert('RGBA').resize((Wc, Hc), Image.LANCZOS)
            im.alpha_composite(t)
        else:
            self._draw_inside(dr, top * ss, bot * ss, Wc, Hc, ss, x0)
        arr = np.asarray(im.resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32)
        # depth: a darker band under the upper edge
        tt = (idx[:, None] - np.nan_to_num(top)[None, :]) / np.maximum(1.0, np.nan_to_num(bot - top, nan=1.0))[None, :]
        shade = (0.55 + 0.45 * np.clip(tt * 2.2, 0, 1))[..., None]
        arr[..., :3] *= shade
        arr[..., 3] = arr[..., 3] * sub
        out[y0:y1, x0:x1] = arr
        return out

    def _draw_inside(self, dr, top, bot, Wc, Hc, ss, x0):
        r = self.rig
        teeth = r.get('teeth', 'none')
        col = self.col
        lw = max(1, int(round(ss * max(1.0, 0.012 * (self.R[0] - self.L[0])))))
        n = len(top)
        good = ~np.isnan(top)
        if not good.any():
            return
        xs = np.arange(n) * ss
        span = bot - top

        def at(u):                                      # column index at fraction u (0..1) along the gap
            i = int(round(u * (n - 1)))
            i = min(n - 1, max(0, i))
            if not good[i]:
                j = np.nonzero(good)[0]
                i = int(j[np.argmin(np.abs(j - i))])
            return i
        side = r['vk'] != 'front'
        tipx = r.get('tip_x', r['R'][0]) - self.box[0] - x0
        tip_right = tipx >= n / 2.0
        uu = (lambda f: 1 - f) if not tip_right else (lambda f: f)   # side: f = 0 at the corner .. 1 at the tip
        # tongue
        if r['type'] in ('muzzle', 'serpent', 'beak'):
            if side:
                fs = np.linspace(0.12, 0.8, 18)
                pts_top = [(xs[at(uu(f))], bot[at(uu(f))] - span[at(uu(f))] * (0.5 if r['type'] != 'beak' else 0.3)) for f in fs]
                pts_bot = [(xs[at(uu(f))], bot[at(uu(f))] + ss) for f in fs[::-1]]
                dr.polygon(pts_top + pts_bot, fill=tuple(int(c * (0.8 if r['type'] == 'beak' else 1)) for c in col['tongue']) + (255,))
            else:
                ic = at(0.5)
                h = span[ic]
                rx = 0.36 * n * ss / 2.0 * 2
                dr.ellipse([xs[ic] - rx, bot[ic] - 0.5 * h, xs[ic] + rx, bot[ic] + 0.45 * h], fill=col['tongue'] + (255,))
                dr.line([(xs[ic], bot[ic] - 0.36 * h), (xs[ic], bot[ic])], fill=tuple(int(c * 0.7) for c in col['tongue']) + (255,), width=max(1, lw))
        if teeth == 'none' or r['type'] in ('beak',):
            return
        tc = col['teeth'] + (255,)
        lc = col['line'] + (255,)

        def fang(u, down, hfrac, wfrac):
            i = at(u)
            h = span[i] * hfrac
            if h < 1.5 * ss:
                return
            wdt = max(2.0 * ss, n * ss * wfrac)
            x = xs[i]
            if down:
                y = top[i]
                pts = [(x - wdt / 2, y - ss), (x + wdt / 2, y - ss), (x, y + h)]
            else:
                y = bot[i]
                pts = [(x - wdt / 2, y + ss), (x + wdt / 2, y + ss), (x, y - h)]
            dr.polygon(pts, fill=tc, outline=lc)
            dr.line(pts[1:] + pts[:1], fill=lc, width=lw)
        if teeth == 'fangs':
            if side:
                fang(uu(0.86), True, 0.55, 0.06); fang(uu(0.55), True, 0.3, 0.05); fang(uu(0.78), False, 0.4, 0.05)
            else:
                for u in (0.24, 0.76):
                    fang(u, True, 0.48, 0.09)
                for u in (0.33, 0.67):
                    fang(u, False, 0.34, 0.07)
        elif teeth == 'many':
            k = 9 if side else 11
            for j in range(k):
                u = (j + 0.5) / k
                fang(uu(u) if side else u, True, 0.3, 0.7 / k)
                fang(uu(u) if side else u, False, 0.26, 0.7 / k)
        elif teeth in ('flat', 'rodent'):
            us = (0.42, 0.58) if teeth == 'rodent' else tuple(np.linspace(0.28, 0.72, 5))
            if side:
                us = tuple(uu(f) for f in ((0.9, 0.96) if teeth == 'rodent' else (0.72, 0.8, 0.88, 0.95)))
            wd = (0.13 if teeth == 'rodent' else 0.09) * n * ss
            for u in us:
                i = at(u)
                h = span[i] * (0.45 if teeth == 'rodent' else 0.26)
                if h < 1.5 * ss:
                    continue
                dr.rectangle([xs[i] - wd / 2, top[i] - ss, xs[i] + wd / 2, top[i] + h], fill=tc, outline=lc, width=lw)


def _cutout(img, m):
    """img with its alpha multiplied by mask m (colours untouched - no dark fringe at the piece's soft edge)"""
    out = np.asarray(img, np.float32).copy()
    out[..., 3] *= np.clip(m, 0, 1)
    return out


def _sample_xy(img, sx, sy):
    """bilinear sample of img at (sx, sy) per output pixel (outside = transparent)"""
    H, W = img.shape[:2]
    valid = (sx >= 0) & (sx <= W - 1) & (sy >= 0) & (sy <= H - 1)
    x = np.clip(sx, 0, W - 1); y = np.clip(sy, 0, H - 1)
    x0 = np.floor(x).astype(np.int32); y0 = np.floor(y).astype(np.int32)
    x1 = np.minimum(x0 + 1, W - 1); y1 = np.minimum(y0 + 1, H - 1)
    fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    out = (img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy) + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy
    out[~valid] = 0
    return out


def _sample_rows(img, sy):
    """per column, sample img at fractional rows sy (H_out x W); sy < 0 = transparent"""
    H, W = img.shape[:2]
    sy = np.asarray(sy, np.float32)
    valid = sy >= 0
    s = np.clip(sy, 0, H - 1)
    y0 = np.floor(s).astype(np.int32)
    y1 = np.minimum(y0 + 1, H - 1)
    f = (s - y0)[..., None]
    xs = np.broadcast_to(np.arange(W)[None, :], sy.shape)
    out = img[y0, xs] * (1 - f) + img[y1, xs] * f
    out[~valid] = 0
    return out


def _over(base, top):
    b = base.astype(np.float32); t = top.astype(np.float32)
    ta = t[..., 3:4] / 255.0
    ba = b[..., 3:4] / 255.0
    oa = ta + ba * (1 - ta)
    rgb = (t[..., :3] * ta + b[..., :3] * ba * (1 - ta)) / np.maximum(oa, 1e-6)
    return np.concatenate([rgb, oa * 255.0], 2).clip(0, 255).astype(np.uint8)


# ================================================================ building the head canvas
def head_canvas(base, head_part, rig, inkm=None):
    """the Head part + everything of the lower face that moves (taken from the full character), on a canvas with room to open.
    -> (canvas RGBA float, box [x0, y0, x1, y1] character space, jaw mask local or None, under-paint local or None)"""
    a = np.asarray(base).astype(np.float32)
    H, W = a.shape[:2]
    hp = head_part
    hx, hy = int(hp['x']), int(hp['y'])
    himg = np.asarray(hp['img']).astype(np.float32)
    hh, hw = himg.shape[:2]
    P = np.asarray(rig['path'], np.float32)
    L_, R_ = rig['L'], rig['R']
    span = max(4.0, R_[0] - L_[0])
    if rig['mode'] == 'o':
        c, lr = rig['o'], rig['o_lips']
        lw = rig.get('lw', 3.0)
        H_, W_ = a.shape[:2]
        yy, xx = np.mgrid[0:H_, 0:W_]
        jm_full = ((((xx + 0.5 - c[0]) / (lr[0] + lw)) ** 2 + ((yy + 0.5 - c[1]) / (lr[1] + lw)) ** 2) <= 1.0).astype(np.float32)
        grow = (int(c[0] - lr[0] - lw) - 2, int(c[1] - lr[1] - lw) - 2, int(c[0] + lr[0] + lw) + 3, int(c[1] + lr[1] + lw) + 3)
        pad_b = int(math.ceil(0.32 * lr[1])) + 4
    elif rig['mode'] == 'soft':
        d, D = rig['d'], rig['D']
        Ldec = max(2.2 * d, 0.9 * D)
        F = 0.75 * span
        lx0 = L_[0] - F; lx1 = R_[0] + F
        if rig['vk'] == '3q':
            if rig.get('tip_x', R_[0]) <= L_[0] + 1:
                lx0 = L_[0] - 0.4 * span
            else:
                lx1 = R_[0] + 0.4 * span
        ly0 = min(L_[1], R_[1], P[:, 1].min()) - 2
        ly1 = max(rig['chin'][1], P[:, 1].max()) + D * 0.55 + Ldec + 2
        grow = (int(lx0), int(ly0), int(math.ceil(lx1)), int(math.ceil(ly1)))
        pad_b = int(math.ceil(d)) + 4
    else:
        jm_full = jaw_mask(base, rig, inkm)
    if rig['mode'] in ('rigid', 'rotate'):
        ys, xs = np.nonzero(jm_full > 0.02)
        if not len(xs):
            return None
        grow = (int(xs.min()) - 2, int(ys.min()) - 2, int(xs.max()) + 3, int(ys.max()) + 3)
        if rig['mode'] == 'rotate':
            L = math.hypot(rig['tip_x'] - rig['hinge'][0], rig['chin'][1] - rig['hinge'][1]) + span
            pad_b = int(math.ceil(L * math.sin(math.radians(rig['amax'])))) + 6
        else:
            pad_b = int(math.ceil(DROP.get(rig['type'], 0.4) * span)) + 6
    X0 = min(hx, grow[0]); Y0 = min(hy, grow[1])
    X1 = max(hx + hw, grow[2]); Y1 = max(hy + hh, grow[3]) + pad_b
    X0, Y0 = max(-64, X0), max(-64, Y0)
    can = np.zeros((Y1 - Y0, X1 - X0, 4), np.float32)
    can[hy - Y0:hy - Y0 + hh, hx - X0:hx - X0 + hw] = himg
    global _LAST_FROM_PART
    _LAST_FROM_PART = np.zeros(can.shape[:2], bool)
    _LAST_FROM_PART[hy - Y0:hy - Y0 + hh, hx - X0:hx - X0 + hw] = himg[..., 3] > 0
    # the moving lower face: from the full character where the Head part does not already have it
    gx0, gy0, gx1, gy1 = max(0, grow[0]), max(0, grow[1]), min(W, grow[2]), min(H, grow[3])
    if gx1 > gx0 and gy1 > gy0:
        src = a[gy0:gy1, gx0:gx1]
        dst = can[gy0 - Y0:gy1 - Y0, gx0 - X0:gx1 - X0]
        if rig['mode'] == 'soft':
            xs = np.arange(gx0, gx1, dtype=np.float32)
            lip = path_y(P, np.clip(xs, P[:, 0].min(), P[:, 0].max()))
            yy = np.arange(gy0, gy1, dtype=np.float32)[:, None]
            region = (yy >= lip[None, :] - 1).astype(np.float32)
            fade = np.clip((gy1 - 1 - yy) / 12.0, 0, 1)     # the added strip fades out at its bottom (no hard edge over the neck)
            region = region * fade
            take = src[..., 3:4] * region[..., None] > dst[..., 3:4]
            dst[:] = np.where(take, np.concatenate([src[..., :3], src[..., 3:4] * region[..., None]], 2), dst)
        else:
            jm = jm_full[gy0:gy1, gx0:gx1][..., None]
            take = (jm > 0.02) & (src[..., 3:4] > dst[..., 3:4])
            dst[:] = np.where(take, src, dst)
    jm_l = under = None
    if rig['mode'] != 'soft':
        jm_l = np.zeros(can.shape[:2], np.float32)
        jm_l[max(0, -Y0):H - Y0, max(0, -X0):W - X0][:jm_full.shape[0], :jm_full.shape[1]] = 0
        yy0, xx0 = max(0, Y0), max(0, X0)
        yy1, xx1 = min(H, Y1), min(W, X1)
        jm_l[yy0 - Y0:yy1 - Y0, xx0 - X0:xx1 - X0] = jm_full[yy0:yy1, xx0:xx1]
        jm_l = np.minimum(jm_l, (can[..., 3] > 8).astype(np.float32))
        under = underpaint(can, jm_l)
    return can, [X0, Y0, X1, Y1], jm_l, under


_LAST_FROM_PART = None


def underpaint(can, jm):
    """the head under the moving jaw, painted in from around it (no dark lines smeared in)"""
    import bodyplan as BP
    hole = jm > 0.05
    if not hole.any():
        return can.copy()
    inkm = ink(can.clip(0, 255).astype(np.uint8))
    known = (can[..., 3] > 200) & ~hole & (inkm < 0.3)
    ys, xs = np.nonzero(hole)
    y0, y1 = max(0, ys.min() - 20), min(can.shape[0], ys.max() + 21)
    x0, x1 = max(0, xs.min() - 20), min(can.shape[1], xs.max() + 21)
    sub = can[y0:y1, x0:x1, :3].clip(0, 255).astype(np.uint8)
    filled = BP._inpaint(sub, known[y0:y1, x0:x1], hole[y0:y1, x0:x1], iters=120)
    out = can.copy()
    h = hole[y0:y1, x0:x1] & ((inkm[y0:y1, x0:x1] >= 0.3) | (can[y0:y1, x0:x1, 3] <= 200))
    h = np.asarray(Image.fromarray(h.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3)), bool) & hole[y0:y1, x0:x1]
    reg = out[y0:y1, x0:x1]
    reg[h, :3] = filled[h]
    h = hole[y0:y1, x0:x1]
    # the under-paint sits only inside the head: where the jaw was over the background, it stays background
    inside = _fill_holes(can[..., 3] > 100)[y0:y1, x0:x1]
    reg[h & inside, 3] = 255
    reg[h & ~inside, 3] = 0
    return out


def _fill_holes(m):
    """the mask with every enclosed hole filled (flood from the border)"""
    H, W = m.shape
    bg = ~m
    lab, n = _components(bg)
    border = set(lab[0].tolist()) | set(lab[-1].tolist()) | set(lab[:, 0].tolist()) | set(lab[:, -1].tolist())
    border.discard(0)
    outside = np.isin(lab, list(border)) if border else np.zeros_like(m)
    return ~outside


# ================================================================ checks
def checks(head, rig, lm, rgba, eyes=None, nose=None, inkm=None):
    """hard checks of one rigged mouth -> {'ok', 'fails': [...], 'fa': [...], 'score': {...}}"""
    fails, fa, sc = [], [], {}
    a = np.asarray(rgba)
    if inkm is None:
        inkm = ink(a)
    H, W = a.shape[:2]
    P = np.asarray(rig['path'], np.float32)
    ox, oy = head.box[:2]
    # 1. at rest it IS the picture
    rest = head.at(0).astype(np.float32)
    dif = np.abs(rest - head.img.clip(0, 255).astype(np.uint8)).max()
    X0, Y0, X1, Y1 = head.box                          # and the rest picture is the original character's own pixels
    cx0, cy0, cx1, cy1 = max(0, X0), max(0, Y0), min(W, X1), min(H, Y1)
    if cx1 > cx0 and cy1 > cy0:
        rr = rest[cy0 - Y0:cy1 - Y0, cx0 - X0:cx1 - X0]
        oo = a[cy0:cy1, cx0:cx1].astype(np.float32)
        solid = (rr[..., 3] > 250) & (oo[..., 3] > 250)
        fp = getattr(head, 'from_part', None)            # the Head piece's own pixels are the body cut's (they may be repainted there)
        if fp is not None:
            solid &= ~fp[cy0 - Y0:cy1 - Y0, cx0 - X0:cx1 - X0]
        if solid.any():
            dif = max(dif, float(np.abs(rr[..., :3] - oo[..., :3]).max(2)[solid].max()))
    sc['rest_diff'] = round(float(dif), 2)
    if dif > 3:
        fails.append('rest'); fa.append('در حالت بسته با عکس اصلی یکی نیست')
    # 2. no holes when wide open
    op = head.at(1.0)
    al0 = head.img[..., 3] > 100
    al1 = op[..., 3] > 100
    filled1 = _fill_holes(al1)
    holes = filled1 & ~al1 & ~(_fill_holes(al0) & ~al0)
    hn = int(holes.sum())
    sc['holes'] = hn
    if hn > max(4, 0.002 * al0.sum()):
        fails.append('holes'); fa.append('با باز شدن دهن جای خالی (سوراخ) پیدا می‌شود')
    # 3. the cut lies on a drawn line (or a colour seam)
    xi = np.clip(P[:, 0].astype(int), 0, W - 1); yi = np.clip(P[:, 1].astype(int), 0, H - 1)
    on = np.maximum(inkm[yi, xi], 0.8 * edges(a)[yi, xi])
    sc['on_line'] = round(float(on.mean()), 3) if rig['mode'] != 'o' else 1.0
    if rig['mode'] != 'o' and on.mean() < 0.4:
        fails.append('line'); fa.append('برش روی خط دهن نیست')
    # 4. inside the silhouette
    insd = (a[yi, xi, 3] > 100).mean()
    sc['inside'] = round(float(insd), 3)
    if insd < 0.9:
        fails.append('outside'); fa.append('خط برش از بدن بیرون زده')
    span = rig['R'][0] - rig['L'][0]
    hb = rig.get('hbox') or head.box
    hw = max(1.0, (hb[2] - hb[0]))
    # 5. size
    rel = span / hw
    sc['width_rel'] = round(rel, 3)
    lo, hi = {'front': (0.06, 0.8), '3q': (0.06, 0.8), 'side': (0.08, 0.9)}[rig['vk']]
    if not (lo <= rel <= hi):
        fails.append('size'); fa.append('اندازهٔ دهن نسبت به سر غیرعادی است')
    if rig['D'] > 0.6 * (hb[3] - hb[1]):
        fails.append('jaw_deep'); fa.append('فک بیش از حد بزرگ بریده شده')
    # 6. front: symmetric round the face's axis
    if rig['vk'] == 'front' and eyes and len(eyes) >= 2 and rig['mode'] != 'o':
        ax = (min(e[0] for e in eyes) + max(e[0] for e in eyes)) / 2.0
        mid = (rig['L'][0] + rig['R'][0]) / 2.0
        asym = abs(mid - ax) / max(1.0, span)
        sc['asym'] = round(asym, 3)
        tilt = abs(rig['L'][1] - rig['R'][1]) / max(1.0, span)
        sc['tilt'] = round(tilt, 3)
        if asym > 0.2 or tilt > 0.25:
            fails.append('asym'); fa.append('دهن نسبت به وسط صورت قرینه نیست')
    # 7. the nose and the eyes stay above the cut
    for nm, p in (('nose', nose),) + tuple(('eye', e) for e in (eyes or [])):
        if p is None:
            continue
        if P[:, 0].min() - 2 <= p[0] <= P[:, 0].max() + 2 and p[1] >= path_y(P, p[0]) - 1:
            fails.append(nm); fa.append('بینی زیر خط برش افتاده' if nm == 'nose' else 'چشم زیر خط برش افتاده')
            break
    if nose is not None and rig['mode'] != 'rotate':
        nb = lm.get('nose_box')
        if nb:
            xs = np.arange(int(nb[0]), int(nb[2]))
            xs = xs[(xs >= P[:, 0].min()) & (xs <= P[:, 0].max())]
            if len(xs) and (path_y(P, xs) < nb[3] - 1).any():
                fails.append('nose_cut'); fa.append('برش از روی بینی رد شده')
    if rig['vk'] != 'front' and lm.get('nose_box'):    # side / 3q: the mouth starts under the nose, not above it
        tipend = P[-1] if rig['face'] > 0 else P[0]
        nbx = lm['nose_box']
        sc['under_nose'] = round(float(tipend[1] - (nbx[1] + nbx[3]) / 2.0), 1)
        if tipend[1] < (nbx[1] + nbx[3]) / 2.0:
            fails.append('above_nose'); fa.append('خط برش بالاتر از بینی است')
    if head.jm is not None:
        ja = float((head.jm > 0.5).sum())
        bx0, by0 = int(max(0, hb[0] - head.box[0])), int(max(0, hb[1] - head.box[1]))
        bx1, by1 = int(max(0, hb[2] - head.box[0])), int(max(0, hb[3] - head.box[1]))
        ha = float((head.img[by0:by1, bx0:bx1, 3] > 100).sum()) or 1.0
        sc['jaw_area'] = round(ja / ha, 4)
        lo, hi = JAW_AREA.get((rig['type'], rig['vk']), (0.004, 0.4))
        if not (lo <= ja / ha <= hi):
            fails.append('jaw_area'); fa.append('تکهٔ فک خیلی کوچک یا خیلی بزرگ است')
    return {'ok': not fails, 'fails': fails, 'fa': fa, 'score': sc}


def sheet(frames, size=256):
    """frames -> one strip picture (white background) for the AI judge"""
    ims = []
    for f in frames:
        im = Image.fromarray(np.asarray(f).clip(0, 255).astype(np.uint8)).convert('RGBA')
        k = size / float(max(im.size))
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        bg = Image.new('RGB', (size, size), (255, 255, 255))
        bg.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
        ims.append(bg)
    out = Image.new('RGB', (size * len(ims) + 8 * (len(ims) - 1), size), (200, 200, 200))
    for i, im in enumerate(ims):
        out.paste(im, (i * (size + 8), 0))
    return out


JUDGE_PROMPT = """These {n} frames show the head of a cut-out puppet ({kind}, seen {view}) whose mouth I opened by CUTTING the picture:
1) closed (the original), 2) half open, 3) wide open, 4) wide open with the head tilted.
Judge strictly like an animation supervisor:
- does the cut follow the real mouth line? (not through the nose, eyes, cheek or chin; nothing torn)
- does the open mouth look like a natural mouth of this animal from this view (a jaw that drops, a beak that opens, fish lips)?
- any hole, doubled outline, floating piece, smeared colour or broken silhouette?
Return ONLY JSON: {{"ok": true|false, "score": 0-10, "issues": ["short", ...]}}"""


def judge(head, ask, view, mtype, tilt_frame=None):
    """the AI looks at closed / half / open / open+tilted. ask(prompt, png_b64) -> dict. -> {'ok', 'score', 'issues'} or None"""
    import base64, io
    fr = [head.at(0), head.at(0.5), head.at(1.0)]
    op = Image.fromarray(head.at(1.0))
    fr.append(np.asarray(tilt_frame) if tilt_frame is not None else np.asarray(op.rotate(14, resample=Image.BICUBIC, expand=True)))
    im = sheet(fr)
    buf = io.BytesIO(); im.save(buf, 'PNG')
    vw = {'front': 'from the front', '3q': 'in three-quarter view', 'side': 'from the side'}.get(view_kind(view), '')
    try:
        r = ask(JUDGE_PROMPT.format(n=len(fr), kind=TYPE_FA.get(mtype, mtype) + ' / ' + mtype, view=vw), base64.b64encode(buf.getvalue()).decode())
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    try:
        s = float(r.get('score'))
    except (TypeError, ValueError):
        s = 0.0
    return {'ok': bool(r.get('ok')) and s >= 6, 'score': s, 'issues': [str(x)[:120] for x in (r.get('issues') or [])][:5]}


# ================================================================ build (called by the puppet)
def head_box(head_part, a=None):
    """the box of the head itself: the Head piece's box, clamped to 1.7 x its bone round the pivot when the piece is far too big"""
    hx, hy = head_part['x'], head_part['y']
    hh, hw = np.asarray(head_part['img']).shape[:2]
    box = [float(hx), float(hy), float(hx + hw), float(hy + hh)]
    pv, tp = head_part.get('pivot'), head_part.get('tip')
    if pv and tp:
        L = math.hypot(tp[0] - pv[0], tp[1] - pv[1])
        if L > 8 and max(hw, hh) > 3.4 * L:             # only a piece that swallowed the body is clamped;
            cx, cy = pv[0], pv[1]                         # round the pivot: a muzzle / chin hangs BELOW the head joint
            r = 1.7 * L
            box = [max(box[0], cx - r), max(box[1], cy - r), min(box[2], cx + r), min(box[3], cy + r)]
    return tuple(box)


def _eyes_of(face_info, lm):
    E = []
    if face_info and face_info.get('eyes'):
        E = [(float(e['cx']), float(e['cy'])) for e in face_info['eyes']]
    return E


def build(base, head_part, view, mtype, hint='', face_info=None, ask=None, judge_ask=None, user=None, teeth=None, style=None, log=print, ai_lm=None):
    """-> (result dict, Head or None). result: {'type', 'mode' ('soft'|'rigid'|'rotate'|'off'), 'rig', 'lm', 'check', 'judge', 'how',
    'suggest' (the best guess when it failed), 'why_fa', 'ears'}"""
    a = np.asarray(base)
    vk = view_kind(view)
    res = {'v': MV, 'type': mtype, 'mode': 'off', 'view': vk, 'how': '', 'why_fa': []}
    if mtype in ('cartoon', 'none') or vk == 'back' or head_part is None:
        res['why_fa'] = ['نمای پشت: دهن دیده نمی‌شود'] if vk == 'back' else []
        return res, None
    hbox = head_box(head_part, a)
    hw, hh = hbox[2] - hbox[0], hbox[3] - hbox[1]
    inkm = ink(a)
    eyes = [e for e in _eyes_of(face_info, None) if hbox[0] <= e[0] <= hbox[2] and hbox[1] <= e[1] <= hbox[3]]   # an 'eye' off the head is not one
    cands = []
    lmA = None
    if user and user.get('lm'):
        u = dict(user['lm']); u['how'] = 'user'
        cands.append(u)
    else:
        import copy as _copy
        lmA = _copy.deepcopy(ai_lm) if ai_lm else (ai_landmarks(a, hbox, ask, view, hint) if ask is not None else None)
        res['ai_lm'] = _copy.deepcopy(lmA)
        if lmA and lmA.get('type') and lmA['type'] != mtype and not (user or {}).get('type'):
            if lmA['type'] in ('cartoon', 'none'):
                res.update(type=lmA['type'], why_fa=['هوش مصنوعی: این صورت دهان کارتونی دارد'])
                return res, None
            mtype = lmA['type']; res['type'] = mtype
        if lmA and not eyes and lmA.get('eyes'):
            eyes = lmA['eyes']
        lmB = analyze(a, hbox, view, eyes, mtype)
        if lmA and lmA.get('ears'):
            res['ears'] = lmA['ears']
        scale = hw
        ok, dist = agree(lmA, lmB, scale)
        res['agree'] = {'ok': ok, 'dist': dist, 'ai': bool(lmA), 'image': bool(lmB)}
        if lmA and lmB and ok:
            m = dict(lmA)
            for k in ('corner_L', 'corner_R'):          # the picture's corners are pixel-exact; the AI's are the meaning
                if lmB.get(k) and m.get(k):
                    m[k] = lmB[k]
            m['how'] = 'ai+image'
            if lmB.get('nose_box'):
                m['nose_box'] = lmB['nose_box']
            cands.append(m)
        else:
            if lmA:
                for k in ('corner_L', 'corner_R', 'lip'):
                    if lmA.get(k):
                        lmA[k] = snap(inkm, lmA[k], max(2, 0.03 * hw))
                cands.append(lmA)
            if lmB:
                cands.append(lmB)
            if lmA and lmB:
                res['why_fa'].append('هوش مصنوعی و تحلیل تصویر روی جای دهن توافق نداشتند')
    teeth = teeth or (user or {}).get('teeth') or (cands[0].get('teeth') if cands else None)
    teeth = teeth_of(hint, mtype, teeth)
    best, best_head, best_score = None, None, -1e9
    for lm in cands:
        nb = None
        if vk != 'side' and lm.get('nose'):
            nbx = nose_blob(a, (lm['nose'][0] - 0.2 * hw, lm['nose'][1] - 0.15 * hh, lm['nose'][0] + 0.2 * hw, lm['nose'][1] + 0.15 * hh), lm['nose'][0])
            if nbx and mtype != 'beak':
                nb = nbx[0]
                lm.setdefault('nose_box', [float(v) for v in nbx[2]])
        rig = make_rig(a, lm, mtype, view, inkm, nb)
        if not rig:
            continue
        rig['lw'] = round(line_width(a), 1)
        rig['hbox'] = [round(float(v), 1) for v in hbox]
        if mtype == 'fish' and vk == 'side' and (lm.get('gill') or (lmA or {}).get('gill') if not (user and user.get('lm')) else lm.get('gill')):
            rig['gill'] = lm.get('gill') or lmA.get('gill')
        rig['teeth'] = teeth
        try:
            hc = head_canvas(a, head_part, rig, inkm)
        except Exception as e:
            log('mouth canvas', repr(e)); hc = None
        if not hc:
            continue
        can, box, jm, under = hc
        if user and user.get('strokes') and jm is not None:
            jm = apply_strokes(jm, user['strokes'], box)
            under = underpaint(can, jm)
        H_ = Head(can, box, rig, under, jm, style)
        H_.from_part = _LAST_FROM_PART
        chk = checks(H_, rig, lm, a, eyes or lm.get('eyes'), lm.get('nose') if vk != 'side' else None, inkm)
        sc_ = (10 if chk['ok'] else 0) - len(chk['fails']) + chk['score'].get('on_line', 0) + (2 if lm.get('how') in ('ai+image', 'user') else 0)
        jd = None
        if chk['ok'] and judge_ask is not None:
            jd = judge(H_, judge_ask, view, mtype)
            if jd is not None:
                sc_ += jd['score'] / 2.0
                if not jd['ok']:
                    sc_ -= 10
        if sc_ > best_score:
            best_score, best, best_head = sc_, {'lm': lm, 'rig': rig, 'check': chk, 'judge': jd}, H_
    if not best:
        res['why_fa'].append('جای دهن پیدا نشد')
        return res, None
    chk, jd = best['check'], best['judge']
    passed = chk['ok'] and (jd is None or jd['ok'])
    forced = bool(user and user.get('lm'))
    res.update(lm=best['lm'], rig=best['rig'], check=chk, judge=jd, how=best['lm'].get('how', ''), teeth=teeth)
    if passed or forced:
        res['mode'] = best['rig']['mode']
        if forced and not passed:
            res['why_fa'] += ['⚠ ریگ دستی با این هشدارها ذخیره شد: ' + '، '.join(chk['fa'] + ((jd or {}).get('issues') or []))]
        return res, best_head
    res['suggest'] = {'lm': best['lm']}
    res['why_fa'] += chk['fa'] + (['داور تصویری: ' + '، '.join(jd['issues'] or ['قبول نکرد'])] if jd and not jd['ok'] else [])
    return res, None


def apply_strokes(jm, strokes, box):
    """brush fixes of the jaw piece: [[x, y, r, +1 | -1], ...] in character space"""
    out = jm.copy()
    H, W = out.shape
    yy, xx = np.mgrid[0:H, 0:W]
    for s in strokes or []:
        try:
            x, y, r, sg = float(s[0]) - box[0], float(s[1]) - box[1], max(1.0, float(s[2])), 1 if float(s[3]) > 0 else -1
        except (TypeError, ValueError, IndexError):
            continue
        y0, y1, x0, x1 = int(max(0, y - r)), int(min(H, y + r + 1)), int(max(0, x - r)), int(min(W, x + r + 1))
        if y1 <= y0 or x1 <= x0:
            continue
        d = (xx[y0:y1, x0:x1] - x) ** 2 + (yy[y0:y1, x0:x1] - y) ** 2 <= r * r
        out[y0:y1, x0:x1][d] = 1.0 if sg > 0 else 0.0
    return out


def save(head, res, out_dir):
    """the files of a moving mouth: parts/Head.png = rest, _mouth/{jaw.png, under.png}, mouth.json"""
    md = os.path.join(out_dir, '_mouth')
    os.makedirs(md, exist_ok=True)
    if head is not None:
        Image.fromarray(head.img.clip(0, 255).astype(np.uint8)).save(os.path.join(md, 'rest.png'))
        if head.jm is not None:
            Image.fromarray((head.jm * 255).clip(0, 255).astype(np.uint8)).save(os.path.join(md, 'jaw.png'))
        if head.under is not None:
            Image.fromarray(head.under.clip(0, 255).astype(np.uint8)).save(os.path.join(md, 'under.png'))
        if head.tex is not None:
            Image.fromarray(head.tex).save(os.path.join(md, 'inside.png'))
        res['box'] = head.box
    json.dump(_jsonable(res), open(os.path.join(md, 'mouth.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return md


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def load(out_dir, style=None):
    """-> (result dict, Head or None) from a puppet folder"""
    md = os.path.join(out_dir, '_mouth')
    try:
        res = json.load(open(os.path.join(md, 'mouth.json'), encoding='utf-8'))
    except Exception:
        return None, None
    if res.get('mode') in (None, 'off') or not res.get('rig') or not os.path.isfile(os.path.join(md, 'rest.png')):
        return res, None
    img = np.asarray(Image.open(os.path.join(md, 'rest.png')).convert('RGBA'))
    jm = under = tex = None
    if os.path.isfile(os.path.join(md, 'jaw.png')):
        jm = np.asarray(Image.open(os.path.join(md, 'jaw.png')).convert('L'), np.float32) / 255.0
    if os.path.isfile(os.path.join(md, 'under.png')):
        under = np.asarray(Image.open(os.path.join(md, 'under.png')).convert('RGBA'))
    if os.path.isfile(os.path.join(md, 'inside.png')) and res.get('inside') == 'ai':
        tex = np.asarray(Image.open(os.path.join(md, 'inside.png')).convert('RGBA'))
    h = Head(img, res['box'], res['rig'], under, jm, style, tex)
    if res.get('swap'):
        h.swap = [os.path.join(md, f) for f in res['swap']]
    return res, h


# ================================================================ ears
EAR_LIMIT = (-35, 35)


def ear_parts(base, head_part, ears, view=None):
    """each ear (base, tip) -> a separate piece cut on the line through its base (perpendicular to the ear), only the protrusion
    connected to the tip. -> [{'name', 'img', 'x', 'y', 'pivot', 'tip', 'limit'}], head image with the ears removed + painted under"""
    hp = head_part
    himg = np.asarray(hp['img']).copy()
    hx, hy = hp['x'], hp['y']
    H, W = himg.shape[:2]
    out = []
    al = himg[..., 3] > 100
    for i, it in enumerate(ears or []):
        nm = None
        if isinstance(it, dict):
            b, t, nm = it.get('base'), it.get('tip'), it.get('name')
        else:
            b, t = it
        if not b or not t:
            continue
        bx, by = b[0] - hx, b[1] - hy
        tx, ty = t[0] - hx, t[1] - hy
        L = math.hypot(tx - bx, ty - by)
        if L < 6:
            continue
        ux, uy = (tx - bx) / L, (ty - by) / L
        yy, xx = np.mgrid[0:H, 0:W]
        along = (xx - bx) * ux + (yy - by) * uy
        side = (along >= 0) & (along <= L * 1.15)
        across = np.abs(-(xx - bx) * uy + (yy - by) * ux)
        cand = side & (across <= 0.9 * L) & al
        lab, n = _components(cand)
        ti, tj = int(round(min(H - 1, max(0, ty - uy * 2)))), int(round(min(W - 1, max(0, tx - ux * 2))))
        k = lab[ti, tj]
        if not k:
            win = lab[max(0, ti - 4):ti + 5, max(0, tj - 4):tj + 5]
            vals = win[win > 0]
            k = int(np.bincount(vals).argmax()) if len(vals) else 0
        if not k:
            continue
        m = lab == k
        if m.sum() < 20 or m.sum() > 0.35 * al.sum():
            continue
        # a round joint at the base so it can turn without a gap
        r = max(3.0, 0.22 * L)
        disc = ((xx - bx) ** 2 + (yy - by) ** 2 <= r * r) & al
        piece = m | (disc & (along >= -r * 0.3))
        ys, xs = np.nonzero(piece)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = himg[y0:y1, x0:x1].copy()
        img[..., 3] = (img[..., 3] * piece[y0:y1, x0:x1]).astype(np.uint8)
        if nm:
            name = str(nm)[:24]
        else:
            sidename = 'L' if tx < W / 2.0 else 'R'
            if any(o['name'] == 'Ear ' + sidename for o in out):
                sidename = 'R' if sidename == 'L' else 'L'
            name = 'Ear ' + sidename
        if any(o['name'] == name for o in out):
            name += ' 2'
        out.append({'name': name, 'img': img, 'x': int(x0 + hx), 'y': int(y0 + hy), 'pivot': [float(b[0]), float(b[1])],
                    'tip': [float(t[0]), float(t[1])], 'limit': list(EAR_LIMIT), 'mask': m})
    if not out:
        return [], himg
    # the head under the ears: painted in, only inside the head's own round shape (outside the head it becomes background)
    import bodyplan as BP
    allm = np.zeros((H, W), bool)
    for o in out:
        allm |= o.pop('mask')
    head_only = al & ~allm
    hull = _fill_holes(np.asarray(Image.fromarray(head_only.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))) > 0)
    newimg = himg.copy()
    newimg[allm & ~hull, 3] = 0
    inside = allm & hull
    if inside.any():
        newimg[..., :3] = BP._inpaint(himg[..., :3], head_only & (ink(himg) < 0.3), inside, iters=60)
        newimg[inside, 3] = 255
    return out, newimg
