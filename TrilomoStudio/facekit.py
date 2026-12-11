"""Trilomo 1.5 - the vector FACE KIT: every eye / pupil / brow / mouth state as flat cartoon stickers, drawn by Trilomo.

The channel's faces are photorealistic with three flat 2D stickers on top (eyes, brows, mouth). This module draws
those stickers as vectors - so every emotion and every lip-sync shape exists, in every view, in the character's
own sticker style (outline colour + thickness, eye white, eye proportions, pupil size: measured on the sheet).
No AI, no quota, no internet.

  style_from(rgba)          measure the sticker style on the character sheet / a shot (layers.find_face)
  build(out_dir, style)     -> kit.json + <view>/<part>/<state>.png (+ _fill / _line for eyes) + <view>/kit.svg
  face_for(emotion, i)      emotion (+ intensity) -> {eye_L, eye_R, brow_L, brow_R, mouth, pupil, gaze}
  VISEME_OF                 Rhubarb / Preston Blair mouth shapes for lip sync (A..H, X)
  sheet(kit_dir, out)       one contact-sheet PNG to look at the whole kit

Views: front, 3q_left, 3q_right, profile_left, profile_right (right = mirrored left). Back view: no face parts.
Canonical part = the screen-LEFT one with its inner side toward +x; *_R parts are mirrors.
"""
import os, json, math, hashlib
import numpy as np
from PIL import Image, ImageDraw

KIT_VER = 3
U = 64                         # pixels per unit (an eye is ~2 units tall)
SS = 3                         # supersampling
VIEWS = ('front', '3q_left', '3q_right', 'profile_left', 'profile_right')
EYE_STATES = ('open', 'wide', 'half', 'squint', 'closed', 'happy', 'squeeze', 'sad', 'angry')
EYE_WHITE = {'open': True, 'wide': True, 'half': True, 'squint': True, 'closed': False, 'happy': False, 'squeeze': False, 'sad': True, 'angry': True}
PUPILS = {'normal': 0.30, 'small': 0.16, 'big': 0.44}
BROWS = {   # 4 bezier points (outer -> inner) in brow units + the raise of the whole brow (eye heights, - = up)
    'neutral': (((-1, .05), (-.4, -.18), (.4, -.18), (1, .02)), 0.0),
    'relaxed': (((-1, .08), (-.4, -.08), (.4, -.08), (1, .06)), 0.02),
    'raised': (((-1, .10), (-.4, -.30), (.4, -.32), (1, .05)), -0.18),
    'high': (((-1, .18), (-.4, -.42), (.4, -.44), (1, .12)), -0.34),
    'skeptical': (((-1, .0), (-.4, -.40), (.4, -.22), (1, .10)), -0.26),
    'focused': (((-1, .0), (-.4, -.04), (.4, -.04), (1, .06)), 0.08),
    'angry': (((-1, -.25), (-.3, -.15), (.4, .10), (1, .34)), 0.05),
    'furious': (((-1, -.36), (-.3, -.22), (.4, .20), (1, .52)), 0.10),
    'sad': (((-1, .30), (-.3, .14), (.4, -.12), (1, -.36)), -0.05),
    'worried': (((-1, .22), (-.3, -.06), (.3, .16), (1, -.30)), -0.12),
}
VISEMES = ('v_X', 'v_A', 'v_B', 'v_C', 'v_D', 'v_E', 'v_F', 'v_G', 'v_H')
MOUTHS = ('neutral', 'smile', 'happy', 'laugh', 'smirk', 'frown', 'cry', 'o', 'shock', 'scream', 'teeth', 'grimace', 'wavy', 'flat',
          'side', 'disgust') + VISEMES
VISEME_OF = {'X': 'v_X', 'A': 'v_A', 'B': 'v_B', 'C': 'v_C', 'D': 'v_D', 'E': 'v_E', 'F': 'v_F', 'G': 'v_G', 'H': 'v_H'}
# per view: (x-squash of the screen-left part, of the screen-right part, of the mouth); None = hidden
VIEW_SQ = {'front': (1.0, 1.0, 1.0), '3q_left': (0.62, 0.92, 0.80), 'profile_left': (0.56, None, 0.55)}

DEF_STYLE = {'line': (18, 16, 16), 'white': (250, 248, 242), 'pupil': (16, 14, 14), 'hi': (255, 255, 255), 'mouth_in': (52, 18, 20),
             'tongue': (196, 92, 98), 'teeth': (246, 243, 236), 'lw': 0.10, 'brow_w': 0.17, 'eye_ratio': 1.42, 'pupil_r': 0.30,
             'mouth_lw': 0.11}

# emotion -> sticker states. (low intensity, high intensity) where they differ.
EMO = {
    'neutral': dict(eye='open', brow='neutral', mouth='neutral'),
    'happy': dict(eye=('open', 'happy'), brow=('relaxed', 'raised'), mouth=('smile', 'happy')),
    'joy': dict(eye='happy', brow='raised', mouth='laugh'),
    'laugh': dict(eye='squeeze', brow='raised', mouth='laugh'),
    'excited': dict(eye='wide', brow='high', mouth='laugh', pupil='big'),
    'smug': dict(eye='half', brow='neutral', brow_R='skeptical', mouth='smirk'),
    'sly': dict(eye='half', brow='angry', mouth='smirk', gaze=(0.6, 0.0)),
    'proud': dict(eye='half', brow='raised', mouth=('smile', 'happy')),
    'love': dict(eye='open', brow='raised', mouth='smile', pupil='big'),
    'relieved': dict(eye='closed', brow='relaxed', mouth='smile'),
    'sad': dict(eye='sad', brow='sad', mouth=('frown', 'frown'), gaze=(0.0, 0.5)),
    'cry': dict(eye=('sad', 'squeeze'), brow='sad', mouth='cry'),
    'angry': dict(eye='angry', brow='angry', mouth=('flat', 'teeth')),
    'furious': dict(eye='angry', brow='furious', mouth=('teeth', 'scream'), pupil='small'),
    'surprised': dict(eye='wide', brow='high', mouth='o'),
    'shocked': dict(eye='wide', brow='high', mouth='shock', pupil='small'),
    'scared': dict(eye='wide', brow='worried', mouth=('grimace', 'scream'), pupil='small'),
    'worried': dict(eye='open', brow='worried', mouth='wavy'),
    'disgust': dict(eye='squint', brow='angry', brow_R='neutral', mouth='disgust'),
    'confused': dict(eye='open', eye_R='half', brow='skeptical', brow_R='worried', mouth='wavy'),
    'skeptical': dict(eye='half', brow='neutral', brow_R='skeptical', mouth='side', gaze=(0.5, 0.0)),
    'thinking': dict(eye='open', brow='focused', brow_R='skeptical', mouth='side', gaze=(0.45, -0.6)),
    'bored': dict(eye='half', brow='relaxed', mouth='flat'),
    'tired': dict(eye=('half', 'closed'), brow='sad', mouth='flat'),
    'embarrassed': dict(eye='open', brow='worried', mouth=('wavy', 'grimace'), gaze=(0.3, 0.6)),
    'determined': dict(eye='squint', brow='focused', mouth='flat'),
    'pain': dict(eye='squeeze', brow='worried', mouth='grimace'),
    'deadpan': dict(eye='half', brow='neutral', mouth='flat'),
}
GAZE_OF = {'camera': (0.0, 0.0), 'left': (-0.75, 0.0), 'right': (0.75, 0.0), 'up': (0.0, -0.7), 'down': (0.0, 0.7), 'target': (0.5, 0.0)}


def face_for(emotion, intensity=0.6, gaze=None):
    e = EMO.get(emotion) or EMO['neutral']
    hi = float(intensity if intensity is not None else 0.6) >= 0.7
    pick = lambda v: (v[1] if hi else v[0]) if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) else v
    eye = pick(e['eye']); brow = pick(e['brow'])
    g = GAZE_OF.get(gaze) if isinstance(gaze, str) else gaze
    if g is None:
        g = e.get('gaze', (0.0, 0.0))
    return {'eye_L': eye, 'eye_R': pick(e.get('eye_R', eye)), 'brow_L': brow, 'brow_R': pick(e.get('brow_R', brow)),
            'mouth': pick(e['mouth']), 'pupil': e.get('pupil', 'normal'), 'gaze': [round(float(g[0]), 2), round(float(g[1]), 2)]}


# ---------------------------------------------------------------- style from a picture
_LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def _tone(rgb, target_lum):
    """the same hue, moved to a target luminance (keeps a brown character's outline brown-black)"""
    rgb = np.asarray(rgb, np.float32)
    lum = float(rgb @ _LUM)
    if lum <= 1e-3:
        return tuple(int(v) for v in np.clip(rgb, 0, 255))
    return tuple(int(v) for v in np.clip(rgb * (target_lum / lum), 0, 255))


def _palette_style(rgba):
    """1.6: a PLAIN face carries no stickers to measure, so the kit takes its outline / pupil colour from the
    character itself (its darkest 30%) and a tinted off-white from its brightest pixels. None when the picture
    has too little opaque material to judge."""
    a = np.asarray(rgba)
    if a.ndim != 3 or a.shape[2] < 4:
        return None
    px = a.reshape(-1, a.shape[2])[:, :4]
    px = px[px[:, 3] >= 160]
    if len(px) < 200:
        return None
    rgb = px[:, :3].astype(np.float32)
    lum = rgb @ _LUM
    st = {}
    dark = rgb[lum <= float(np.quantile(lum, .30))]
    if len(dark) >= 20:
        st['line'] = st['pupil'] = _tone(np.median(dark, 0), 34.0)
    light = rgb[lum >= float(np.quantile(lum, .85))]
    if len(light) >= 20:
        white = np.median(light, 0)
        if float(white @ _LUM) < 200:
            white = np.asarray(DEF_STYLE['white'], np.float32)
        st['white'] = _tone(white, 232.0)
    return st or None


def style_from(rgba):
    """measure the sticker style on a character picture -> style dict (defaults where nothing is found)"""
    st = dict(DEF_STYLE)
    try:
        import layers as L
        f = L.find_face(rgba)
    except Exception:
        f = None
    if not f or not f.get('eyes'):
        derived = _palette_style(rgba)
        if derived:
            st.update(derived)
            st['derived'] = 'palette'
        return st
    a = np.asarray(rgba)
    E = f['eyes']
    eh = float(np.mean([e['h'] for e in E])); ew = float(np.mean([e['w'] for e in E]))
    st['eye_ratio'] = round(max(0.8, min(2.2, eh / max(1.0, ew))), 3)
    st['lw'] = round(max(0.05, min(0.2, f.get('ring', 2) / max(4.0, eh))), 3)
    ps = [e['pupil']['r'] for e in E if e.get('pupil')]
    if ps:
        st['pupil_r'] = round(max(0.12, min(0.5, float(np.mean(ps)) / max(1.0, ew / 2.0))), 3)
    whites, darks = [], []
    for e in E:
        y0, y1, x0, x1 = int(e['y0']), int(e['y1']), int(e['x0']), int(e['x1'])
        sub = a[max(0, y0):y1, max(0, x0):x1, :3].reshape(-1, 3).astype(np.int16)
        if sub.size:
            m = sub.min(1) > 190
            if m.any():
                whites.append(np.median(sub[m], 0))
        ring = f.get('ring', 2)
        band = a[max(0, y0 - ring - 2):max(0, y0), max(0, int(e['cx']) - 3):int(e['cx']) + 3, :3].reshape(-1, 3).astype(np.int16)
        if band.size:
            m = band.max(1) < 90
            if m.any():
                darks.append(np.median(band[m], 0))
    if whites:
        st['white'] = tuple(int(v) for v in np.median(np.array(whites), 0))
    if darks:
        c = tuple(int(v) for v in np.median(np.array(darks), 0))
        st['line'] = c; st['pupil'] = c
    if f.get('brows'):
        b = f['brows'][0]
        st['brow_w'] = round(max(0.08, min(0.35, (b['y1'] - b['y0']) / max(4.0, eh) * 0.8)), 3)
    if f.get('mouth'):
        m = f['mouth']
        st['mouth_lw'] = round(max(0.06, min(0.25, (m['y1'] - m['y0']) / max(4.0, ew * 1.2) * 0.9)), 3)
    st['found'] = True
    return st


def style_key(st):
    keep = {k: (list(v) if isinstance(v, tuple) else v) for k, v in sorted(st.items()) if k != 'found'}
    return hashlib.sha1(json.dumps([KIT_VER, keep], sort_keys=True).encode()).hexdigest()[:10]


# ---------------------------------------------------------------- geometry helpers (unit coordinates)
def _bez(p0, p1, p2, p3, n=28):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.array(p, float) for p in (p0, p1, p2, p3))
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + (t ** 3) * p3


def _ell(cx, cy, rx, ry, n=96):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.stack([cx + rx * np.cos(t), cy + ry * np.sin(t)], 1)


def _ribbon(pts, w0, w1=None, taper=0.55, n_cap=8):
    """a stroke with round caps as one closed polygon. widths: w0 in the middle, taper*w at the ends"""
    pts = np.asarray(pts, float)
    n = len(pts)
    w1 = w0 if w1 is None else w1
    s = np.linspace(0, 1, n)
    w = (w0 * (1 - s) + w1 * s) * (taper + (1 - taper) * np.sin(math.pi * s) ** 0.6) / 2.0
    d = np.gradient(pts, axis=0)
    ln = np.maximum(1e-9, np.hypot(d[:, 0], d[:, 1]))
    nx, ny = -d[:, 1] / ln, d[:, 0] / ln
    left = pts + np.stack([nx * w, ny * w], 1)
    right = pts - np.stack([nx * w, ny * w], 1)

    a_end = math.atan2(ny[-1], nx[-1])
    a_start = math.atan2(-ny[0], -nx[0])
    return np.concatenate([left, _arc(pts[-1], w[-1], a_end, -1, n_cap), right[::-1], _arc(pts[0], w[0], a_start, -1, n_cap)])


def _arc(c, r, a0, sgn, n):
    t = a0 + sgn * np.linspace(0, math.pi, n)
    return np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1)


def _lid(pts, top=None, bottom=None):
    """clip an outline by an upper lid line y = top(x) and a lower lid line y = bottom(x) (points beyond are moved onto the line)"""
    out = pts.copy()
    if top is not None:
        y = top(out[:, 0]); out[:, 1] = np.maximum(out[:, 1], y)
    if bottom is not None:
        y = bottom(out[:, 0]); out[:, 1] = np.minimum(out[:, 1], y)
    return out


def _line_fn(x0, y0, x1, y1):
    return lambda x: y0 + (y1 - y0) * (np.asarray(x) - x0) / float(x1 - x0)


# ---------------------------------------------------------------- parts as shape lists: (kind, points, colour-key)
# kind: 'fill' polygon, 'mask' = the eye white region (for pupils), 'clipfill' = drawn only inside the previous fill
def eye_shapes(state, st):
    rx, ry = 1.0 / st['eye_ratio'], 1.0
    lw = st['lw'] * 2 * ry
    E = _ell(0, 0, rx, ry)
    if state == 'wide':
        E = _ell(0, 0, rx * 1.12, ry * 1.1)
    if state in ('open', 'wide'):
        return [('white', E), ('line', _ring(E, lw))], E
    if state == 'half':
        P = _lid(E, top=_line_fn(-rx, -0.02, rx, -0.08))
        return [('white', P), ('line', _ring(P, lw)), ('line', _ribbon(np.array([[-rx * 1.02, -0.02], [rx * 1.02, -0.08]]), lw * 1.5, taper=0.9))], P
    if state == 'squint':
        P = _lid(E, top=_line_fn(-rx, 0.18, rx, 0.12), bottom=_line_fn(-rx, 0.62, rx, 0.62))
        return [('white', P), ('line', _ring(P, lw))], P
    if state == 'sad':
        P = _lid(E, top=_line_fn(-rx, 0.08, rx, -0.62))
        return [('white', P), ('line', _ring(P, lw)), ('line', _ribbon(np.array([[-rx * 1.04, 0.08], [rx * 1.04, -0.62]]), lw * 1.4, taper=0.9))], P
    if state == 'angry':
        P = _lid(E, top=_line_fn(-rx, -0.72, rx, -0.04))
        return [('white', P), ('line', _ring(P, lw)), ('line', _ribbon(np.array([[-rx * 1.04, -0.72], [rx * 1.04, -0.04]]), lw * 1.4, taper=0.9))], P
    if state == 'closed':
        return [('line', _ribbon(_bez((-rx * 1.05, 0.05), (-rx * 0.4, 0.42), (rx * 0.4, 0.42), (rx * 1.05, 0.05)), lw * 1.5))], None
    if state == 'happy':
        return [('line', _ribbon(_bez((-rx * 1.05, 0.25), (-rx * 0.4, -0.32), (rx * 0.4, -0.32), (rx * 1.05, 0.25)), lw * 1.5))], None
    if state == 'squeeze':                               # ">" pointing to the nose (canonical = screen-left eye, inner side +x)
        pts = np.array([[-rx * 0.9, -0.45], [rx * 0.8, 0.02], [-rx * 0.9, 0.45]])
        pts = np.concatenate([np.linspace(pts[0], pts[1], 14), np.linspace(pts[1], pts[2], 14)[1:]])
        return [('line', _ribbon(pts, lw * 1.55, taper=0.7))], None
    raise KeyError(state)


def _ring(P, lw):
    """outline of a closed polygon as a stroke polygon pair (drawn with even-odd: outer + inner)"""
    return ('ring', P, lw)


def pupil_shapes(size, st):
    r = PUPILS.get(size, st.get('pupil_r', 0.3)) * (st.get('pupil_r', 0.3) / 0.30 if size == 'normal' else 1.0) / st['eye_ratio'] * 1.0
    r = max(0.08, r)
    return [('pupil', _ell(0, 0, r, r * 1.08)), ('hi', _ell(-r * 0.36, -r * 0.4, r * 0.3, r * 0.3))], r


def brow_shapes(state, st):
    pts, _ = BROWS[state]
    P = _bez(*[(x, y) for x, y in pts], n=34)
    w = st['brow_w'] * 2 * 1.25
    return [('line', _ribbon(P, w, w * 1.15, taper=0.5))]


def _mouth_open(top, bot, st, teeth=None, tongue=None, mid=False):
    """open mouth = top curve (left->right) + bottom curve (right->left); inside dark, teeth band at the top, tongue at the bottom"""
    P = np.concatenate([top, bot[::-1][1:-1]])
    lw = st['mouth_lw'] * 1.6
    sh = [('mouth_in', P)]
    ys = P[:, 1]; xs = P[:, 0]
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    if teeth:
        h = (y1 - y0) * teeth
        sh.append(('teeth_clip', np.array([[x0 - 1, y0 - 1], [x1 + 1, y0 - 1], [x1 + 1, y0 + h], [x0 - 1, y0 + h]])))
    if tongue:
        cx = (x0 + x1) / 2
        sh.append(('tongue_clip', _ell(cx, y1, (x1 - x0) * 0.3 * tongue, (y1 - y0) * 0.42 * tongue)))
    if mid:
        sh.append(('line_clip', _ribbon(np.array([[x0, (y0 + y1) / 2], [x1, (y0 + y1) / 2]]), lw * 0.5, taper=1.0)))
    sh.append(('line', _ring(P, lw)))
    return sh


def mouth_shapes(state, st):
    lw = st['mouth_lw'] * 1.6
    B = lambda a, b, c, d, n=30: _bez(a, b, c, d, n)
    L = lambda pts, k=1.0, taper=0.55: [('line', _ribbon(pts, lw * k, taper=taper))]
    if state in ('neutral', 'v_X'):
        return L(B((-.52, 0), (-.2, .03), (.2, .03), (.52, 0)))
    if state == 'smile':
        return L(B((-.62, -.14), (-.32, .26), (.32, .26), (.62, -.14)))
    if state == 'frown':
        return L(B((-.55, .16), (-.25, -.16), (.25, -.16), (.55, .16)))
    if state == 'smirk':
        return L(B((-.48, .06), (-.12, .13), (.32, .08), (.62, -.22)))
    if state == 'flat':
        return L(np.linspace((-.42, 0), (.42, 0), 12), 1.15, 0.85)
    if state == 'side':
        return L(B((-.08, .03), (.12, .03), (.32, .0), (.52, -.07)), 1.05, 0.7)
    if state == 'wavy':
        x = np.linspace(-.55, .55, 40)
        return L(np.stack([x, 0.07 * np.sin(x * 2 * math.pi / 0.55)], 1), 1.0, 0.7)
    if state == 'v_A':                                    # M B P: lips pressed
        return L(B((-.46, 0), (-.2, .05), (.2, .05), (.46, 0)), 1.5, 0.75)
    if state == 'happy':
        return _mouth_open(B((-.7, -.16), (-.3, -.04), (.3, -.04), (.7, -.16)), B((-.7, -.16), (-.5, .72), (.5, .72), (.7, -.16)), st, teeth=0.26)
    if state == 'laugh':
        return _mouth_open(B((-.76, -.26), (-.3, -.2), (.3, -.2), (.76, -.26)), B((-.76, -.26), (-.62, .96), (.62, .96), (.76, -.26)), st, teeth=0.2, tongue=1.0)
    if state == 'cry':
        return _mouth_open(B((-.6, .26), (-.36, -.42), (.36, -.42), (.6, .26)), B((-.6, .26), (-.2, .16), (.2, .16), (.6, .26)), st)
    if state in ('o', 'v_E'):
        r = (.28, .34) if state == 'o' else (.30, .33)
        P = _ell(0, 0.02, *r)
        return [('mouth_in', P), ('tongue_clip', _ell(0, .3, .18, .12)), ('line', _ring(P, lw))]
    if state == 'v_F':
        P = _ell(0, 0, .16, .17)
        return [('mouth_in', P), ('line', _ring(P, lw * 1.15))]
    if state == 'shock':
        P = _ell(0, .08, .44, .66)
        return [('mouth_in', P), ('tongue_clip', _ell(0, .7, .3, .24)), ('line', _ring(P, lw))]
    if state == 'scream':
        P = _ell(0, .06, .6, .72)
        return [('mouth_in', P), ('teeth_clip', np.array([[-1, -1], [1, -1], [1, -.5], [-1, -.5]])), ('tongue_clip', _ell(0, .74, .36, .26)), ('line', _ring(P, lw))]
    if state == 'teeth':
        top = B((-.62, -.2), (-.3, -.26), (.3, -.26), (.62, -.2)); bot = B((-.62, .24), (-.3, .3), (.3, .3), (.62, .24))
        P = np.concatenate([top, np.array([[.66, .02]]), bot[::-1], np.array([[-.66, .02]])])
        sh = [('teeth', P)]
        for x in (-.32, 0, .32):
            sh.append(('line_clip', _ribbon(np.array([[x, -.3], [x, .32]]), lw * 0.45, taper=1.0)))
        sh.append(('line_clip', _ribbon(np.array([[-.7, .02], [.7, .02]]), lw * 0.5, taper=1.0)))
        sh.append(('line', _ring(P, lw)))
        return sh
    if state == 'grimace':
        return _mouth_open(B((-.72, 0), (-.3, -.24), (.3, -.24), (.72, 0)), B((-.72, 0), (-.3, .24), (.3, .24), (.72, 0)), st, teeth=1.0, mid=True)
    if state == 'disgust':
        return _mouth_open(B((-.6, .04), (-.2, -.16), (.25, -.02), (.6, -.12)), B((-.6, .04), (-.2, .28), (.3, .16), (.6, -.12)), st, teeth=0.45)
    if state == 'v_B':                                    # K S T EE: teeth, barely open
        return _mouth_open(B((-.5, -.04), (-.2, -.1), (.2, -.1), (.5, -.04)), B((-.5, -.04), (-.2, .12), (.2, .12), (.5, -.04)), st, teeth=1.0, mid=True)
    if state == 'v_C':                                    # EH AE: open
        return _mouth_open(B((-.48, -.06), (-.2, -.2), (.2, -.2), (.48, -.06)), B((-.48, -.06), (-.3, .34), (.3, .34), (.48, -.06)), st, teeth=0.3)
    if state == 'v_D':                                    # AA: wide open
        return _mouth_open(B((-.56, -.12), (-.24, -.3), (.24, -.3), (.56, -.12)), B((-.56, -.12), (-.42, .66), (.42, .66), (.56, -.12)), st, teeth=0.18, tongue=0.9)
    if state == 'v_G':                                    # F V: top teeth on the lower lip
        return _mouth_open(B((-.46, -.08), (-.2, -.16), (.2, -.16), (.46, -.08)), B((-.46, -.08), (-.2, .16), (.2, .16), (.46, -.08)), st, teeth=0.75)
    if state == 'v_H':                                    # L: open, tongue up
        return _mouth_open(B((-.48, -.08), (-.2, -.22), (.2, -.22), (.48, -.08)), B((-.48, -.08), (-.3, .36), (.3, .36), (.48, -.08)), st, teeth=0.18, tongue=1.25)
    raise KeyError(state)


# ---------------------------------------------------------------- rendering
def _xf(P, sq, mirror, cx, cy, s):
    P = np.asarray(P, float).copy()
    if mirror:
        P[:, 0] = -P[:, 0]
    P[:, 0] *= sq
    return [(cx + x * s, cy + y * s) for x, y in P]


def _ring_poly(P, lw):
    """outer and inner offset of a closed polygon by lw/2"""
    P = np.asarray(P, float)
    d = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    ln = np.maximum(1e-9, np.hypot(d[:, 0], d[:, 1]))
    nrm = np.stack([d[:, 1] / ln, -d[:, 0] / ln], 1)
    c = P.mean(0)
    sgn = np.sign(((P - c) * nrm).sum(1).mean()) or 1
    return P + nrm * sgn * lw / 2, P - nrm * sgn * lw / 2


def render(shapes, st, box, sq=1.0, mirror=False, size=None):
    """shapes -> RGBA PIL image. box = half extent in units (bx, by)"""
    bx, by = box
    W, H = size or (int(2 * bx * U), int(2 * by * U))
    s = U * SS * (W / float(2 * bx * U))
    im = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
    cx, cy = W * SS / 2.0, H * SS / 2.0
    col = lambda k: tuple(st[k]) + (255,)
    clip = None
    for sh in shapes:
        kind, P = sh[0], sh[1]
        if isinstance(P, tuple) and P and P[0] == 'ring':
            _, poly, lw = P
            sq_lw = lw * (0.7 + 0.3 * sq)
            outer, inner = _ring_poly(poly, sq_lw)
            m = Image.new('L', im.size, 0); d = ImageDraw.Draw(m)
            d.polygon(_xf(outer, sq, mirror, cx, cy, s), fill=255)
            d.polygon(_xf(inner, sq, mirror, cx, cy, s), fill=0)
            im.paste(Image.new('RGBA', im.size, col('line')), (0, 0), m)
            continue
        key = {'white': 'white', 'line': 'line', 'pupil': 'pupil', 'hi': 'hi', 'mouth_in': 'mouth_in', 'teeth': 'teeth',
               'teeth_clip': 'teeth', 'tongue_clip': 'tongue', 'line_clip': 'line'}[kind]
        m = Image.new('L', im.size, 0)
        ImageDraw.Draw(m).polygon(_xf(P, sq, mirror, cx, cy, s), fill=255)
        if kind.endswith('_clip') and clip is not None:
            m = Image.fromarray((np.asarray(m, np.uint16) * np.asarray(clip, np.uint16) // 255).astype(np.uint8))
        if kind in ('mouth_in', 'teeth', 'white'):
            clip = m
        im.paste(Image.new('RGBA', im.size, col(key)), (0, 0), m)
    return im.resize((W, H), Image.LANCZOS)


def _svg_path(P, sq, mirror, s, cx, cy):
    pts = _xf(P, sq, mirror, cx, cy, s)
    return 'M' + ' L'.join('%.1f %.1f' % p for p in pts) + ' Z'


def svg_group(gid, shapes, st, box, sq=1.0, mirror=False):
    bx, by = box
    s = U; cx, cy = bx * U, by * U
    hexc = lambda k: '#%02x%02x%02x' % tuple(st[k])
    out = ['<g id="%s">' % gid]
    cid = 0
    for sh in shapes:
        kind, P = sh[0], sh[1]
        if isinstance(P, tuple) and P and P[0] == 'ring':
            _, poly, lw = P
            out.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-linejoin="round"/>' % (
                _svg_path(poly, sq, mirror, s, cx, cy), hexc('line'), lw * (0.7 + 0.3 * sq) * s))
            continue
        key = {'white': 'white', 'line': 'line', 'pupil': 'pupil', 'hi': 'hi', 'mouth_in': 'mouth_in', 'teeth': 'teeth',
               'teeth_clip': 'teeth', 'tongue_clip': 'tongue', 'line_clip': 'line'}[kind]
        if kind in ('mouth_in', 'teeth', 'white'):
            cid += 1
            out.append('<clipPath id="%s_c%d"><path d="%s"/></clipPath>' % (gid, cid, _svg_path(P, sq, mirror, s, cx, cy)))
        clip = ' clip-path="url(#%s_c%d)"' % (gid, cid) if kind.endswith('_clip') and cid else ''
        out.append('<path d="%s" fill="%s"%s/>' % (_svg_path(P, sq, mirror, s, cx, cy), hexc(key), clip))
    out.append('</g>')
    return '\n'.join(out)


EYE_BOX, PUP_BOX, BROW_BOX, MOUTH_BOX = (1.0, 1.3), (0.5, 0.5), (1.25, 0.75), (1.0, 1.05)


def _view_sq(view):
    base = view.replace('_right', '_left')
    sqL, sqR, sqM = VIEW_SQ[base]
    mir = view.endswith('_right')
    if mir:                                              # facing right = the mirror image: the screen-right part is the squashed one
        sqL, sqR = sqR, sqL
    return sqL, sqR, sqM, mir


def build(out_dir, style=None, progress=None, views=VIEWS):
    """draw the whole kit. Re-uses an existing kit with the same style (kit.json 'key'). -> kit dict"""
    st = dict(DEF_STYLE); st.update(style or {})
    key = style_key(st)
    kp = os.path.join(out_dir, 'kit.json')
    try:
        old = json.load(open(kp, encoding='utf-8'))
        if old.get('key') == key and all(os.path.isdir(os.path.join(out_dir, v)) for v in views):
            return old
    except Exception:
        pass
    os.makedirs(out_dir, exist_ok=True)
    kit = {'ver': KIT_VER, 'key': key, 'style': {k: (list(v) if isinstance(v, tuple) else v) for k, v in st.items()}, 'u': U,
           'boxes': {'eye': EYE_BOX, 'pupil': PUP_BOX, 'brow': BROW_BOX, 'mouth': MOUTH_BOX}, 'views': {},
           'eye_states': list(EYE_STATES), 'eye_white': EYE_WHITE, 'pupils': list(PUPILS), 'brows': {k: v[1] for k, v in BROWS.items()},
           'mouths': list(MOUTHS), 'visemes': VISEME_OF, 'emotions': {e: face_for(e, 0.5) for e in EMO},
           'emotions_hi': {e: face_for(e, 0.9) for e in EMO}, 'eye_rx': round(1.0 / st['eye_ratio'], 4)}
    for vi, view in enumerate(views):
        sqL, sqR, sqM, mir = _view_sq(view)
        vd = os.path.join(out_dir, view)
        svg = []
        info = {'eye_L': sqL is not None, 'eye_R': sqR is not None, 'sq': {'L': sqL, 'R': sqR, 'M': sqM}, 'mirror': mir}
        for side, sq in (('L', sqL), ('R', sqR)):
            if sq is None:
                continue
            m = side == 'R'                              # canonical = screen-left; the right one is its mirror
            for stt in EYE_STATES:
                shapes, white = eye_shapes(stt, st)
                d = os.path.join(vd, 'eye_' + side); os.makedirs(d, exist_ok=True)
                fill = [x for x in shapes if x[0] == 'white']
                line = [x for x in shapes if x[0] != 'white']
                render(shapes, st, EYE_BOX, sq, m).save(os.path.join(d, stt + '.png'))
                if fill:
                    render(fill, st, EYE_BOX, sq, m).save(os.path.join(d, stt + '_fill.png'))
                    render(line, st, EYE_BOX, sq, m).save(os.path.join(d, stt + '_line.png'))
                svg.append(svg_group('%s_eye_%s_%s' % (view, side, stt), shapes, st, EYE_BOX, sq, m))
            for ps in PUPILS:
                shapes, r = pupil_shapes(ps, st)
                d = os.path.join(vd, 'pupil_' + side); os.makedirs(d, exist_ok=True)
                render(shapes, st, PUP_BOX, sq, False).save(os.path.join(d, ps + '.png'))
                svg.append(svg_group('%s_pupil_%s_%s' % (view, side, ps), shapes, st, PUP_BOX, sq))
            for stt in BROWS:
                d = os.path.join(vd, 'brow_' + side); os.makedirs(d, exist_ok=True)
                render(brow_shapes(stt, st), st, BROW_BOX, sq, m).save(os.path.join(d, stt + '.png'))
                svg.append(svg_group('%s_brow_%s_%s' % (view, side, stt), brow_shapes(stt, st), st, BROW_BOX, sq, m))
        d = os.path.join(vd, 'mouth'); os.makedirs(d, exist_ok=True)
        for stt in MOUTHS:
            render(mouth_shapes(stt, st), st, MOUTH_BOX, sqM, mir).save(os.path.join(d, stt + '.png'))
            svg.append(svg_group('%s_mouth_%s' % (view, stt), mouth_shapes(stt, st), st, MOUTH_BOX, sqM, mir))
        with open(os.path.join(vd, 'kit.svg'), 'w', encoding='utf-8') as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d">\n<!-- Trilomo face kit · %s · every state is a <g id> -->\n%s\n</svg>'
                     % (int(2 * MOUTH_BOX[0] * U), int(2 * MOUTH_BOX[1] * U), view, '\n'.join(svg)))
        kit['views'][view] = info
        progress and progress((vi + 1) / float(len(views)))
    json.dump(kit, open(kp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return kit


def part_file(kit_dir, view, part, state, layer=''):
    """part = eye_L|eye_R|pupil_L|pupil_R|brow_L|brow_R|mouth ; layer '' | 'fill' | 'line' (eyes)"""
    return os.path.join(kit_dir, view, part, state + ('_' + layer if layer else '') + '.png')


def sheet(kit_dir, out, view='front'):
    """a contact sheet of one view (eyes + brows + mouths), for the layers page"""
    kit = json.load(open(os.path.join(kit_dir, 'kit.json'), encoding='utf-8'))
    tiles = []
    for stt in kit['eye_states']:
        tiles.append(('eye ' + stt, part_file(kit_dir, view, 'eye_L', stt)))
    for stt in kit['brows']:
        tiles.append(('brow ' + stt, part_file(kit_dir, view, 'brow_L', stt)))
    for stt in kit['mouths']:
        tiles.append((stt, part_file(kit_dir, view, 'mouth', stt)))
    cols, tw, th = 9, 112, 112
    rows = (len(tiles) + cols - 1) // cols
    bg = tuple(int(c) for c in (200, 186, 160))
    im = Image.new('RGB', (cols * tw, rows * th), bg)
    d = ImageDraw.Draw(im)
    for i, (lab, f) in enumerate(tiles):
        if not os.path.isfile(f):
            continue
        t = Image.open(f).convert('RGBA'); t.thumbnail((tw - 12, th - 26))
        x, y = (i % cols) * tw, (i // cols) * th
        im.paste(t, (x + (tw - t.width) // 2, y + 4 + (th - 26 - t.height) // 2), t)
        d.text((x + 4, y + th - 18), lab[:16], fill=(40, 40, 36))
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    im.save(out)
    return out


def check(kit_dir):
    """every emotion of direction.EMOTIONS and every viseme has its pictures in every view -> list of missing files"""
    kit = json.load(open(os.path.join(kit_dir, 'kit.json'), encoding='utf-8'))
    miss = []
    for view, info in kit['views'].items():
        for e in EMO:
            for hi in (0.3, 0.9):
                f = face_for(e, hi)
                for side in ('L', 'R'):
                    if not info['eye_' + side]:
                        continue
                    for part, stt in (('eye_' + side, f['eye_' + side]), ('brow_' + side, f['brow_' + side]), ('pupil_' + side, f['pupil'])):
                        p = part_file(kit_dir, view, part, stt)
                        if not os.path.isfile(p):
                            miss.append(p)
                p = part_file(kit_dir, view, 'mouth', f['mouth'])
                if not os.path.isfile(p):
                    miss.append(p)
        for v in VISEME_OF.values():
            p = part_file(kit_dir, view, 'mouth', v)
            if not os.path.isfile(p):
                miss.append(p)
    return sorted(set(miss))
