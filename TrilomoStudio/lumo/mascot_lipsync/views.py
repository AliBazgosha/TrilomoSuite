"""1.6: front / back views and the drawn turn between all views.

Angles (seen from above, 0 = facing the viewer):  front 0, 3/4 +45, side +90, back-3/4 +135, back 180,
mirror -45, back-3/4 mirrored -135.  A turn walks the angle from one view to the other in quick drawn steps
(about 4-5 drawings per 90 deg at the drawing rate); each step shows the nearest drawn view (slightly
narrowed when it sits between two drawings).
Front view: 6 faces (normal, excited, smug, shocked, thinking, angry), 5 hands (crossed, relaxed, wave,
explain, point_cam), lip-sync with the drawn mouth sets, blink, gaze. Other faces / hands use the nearest.
Back / side / back-3/4: one drawing each (no face, no hands).
"""
import os, json
import cv2
import numpy as np

ANG = {'front': 0.0, '34': 45.0, 'mirror': -45.0, 'back': 180.0}
KEYS = [(0.0, 'front'), (45.0, '34'), (90.0, 'side'), (135.0, 'back34'), (180.0, 'back'),
        (-45.0, 'mirror'), (-90.0, 'side_m'), (-135.0, 'back34_m'), (-180.0, 'back')]
VIEWS = ('34', 'mirror', 'front', 'back')
FRONT_FACES = ('normal', 'excited', 'smug', 'shocked', 'thinking', 'angry')
FRONT_HANDS = ('crossed', 'relaxed', 'wave', 'explain', 'point_cam')
FACE_MAP = {'grumpy': 'angry', 'awkward': 'normal', 'disappointed': 'normal', 'flattered': 'excited',
            'kawaii': 'excited', 'scared': 'shocked', 'creepy': 'smug', 'sleepy': 'normal', 'gigachad': 'smug',
            'awkward_stare': 'shocked', 'crying': 'shocked', 'eyeroll': 'thinking',
            # Trilomo 1.3.5: the ten character faces (front / back views use the nearest drawn face)
            'proud': 'excited', 'adoring': 'excited', 'beaming': 'excited', 'curious': 'thinking', 'caught': 'shocked',
            'scheming': 'excited', 'ecstatic': 'excited', 'confused': 'thinking', 'nervous': 'shocked', 'cozy': 'normal',
            # Trilomo 1.5.11: the old-man set (nearest drawn front face)
            'weary': 'normal', 'skeptical': 'thinking', 'irritated': 'angry', 'defeated': 'normal',
            'hurt': 'shocked', 'fretful': 'shocked'}
HAND_MAP = {'point_side': 'explain', 'shrug': 'explain', 'both_up': 'explain', 'thumbs_up': 'relaxed',
            'chin': 'crossed', 'facepalm': 'crossed', 'head_scratch': 'crossed',
            'point_left': 'explain', 'point_up': 'explain', 'point_down': 'relaxed', 'think': 'crossed', 'count': 'explain',
            'stop': 'point_cam', 'fist_pump': 'wave', 'hips': 'relaxed', 'come_here': 'explain', 'present_both': 'explain',
            'shh': 'crossed', 'point_self': 'crossed'}
LOOK_FACES = ('normal', 'shocked', 'angry')        # faces whose pupils follow the gaze (the others look on their own)


def front_face(f):
    return f if f in FRONT_FACES else FACE_MAP.get(f, 'normal')


def front_hand(h):
    h = h.split('@')[0]
    if h.startswith('mix|'):
        return 'relaxed'
    return h if h in FRONT_HANDS else HAND_MAP.get(h, 'crossed')


def path(v0, v1):
    a0, a1 = ANG.get(v0, 45.0), ANG.get(v1, 45.0)
    if v1 == 'back':
        a1 = 180.0 if a0 >= 0 else -180.0
    if v0 == 'back':
        a0 = 180.0 if a1 >= 0 else -180.0
    return a0, a1


def turn_steps(v0, v1):
    """drawings in a turn: ~4.5 per 90 deg, at least 3"""
    a0, a1 = path(v0, v1)
    return max(3, int(round(abs(a1 - a0) / 90.0 * 4.5)))


def shown(v0, v1, u):
    """-> (drawing key, horizontal scale) for turn progress u (0..1)"""
    if v0 == v1 or u >= 1:
        return (v1 if v1 in ANG else '34'), 1.0
    if u <= 0:
        return (v0 if v0 in ANG else '34'), 1.0
    a0, a1 = path(v0, v1)
    a = a0 + (a1 - a0) * u
    best = None
    for ka, k in KEYS:
        d = abs(a - ka)
        # ties go to the drawing towards the target
        score = d - (0.01 if (a1 - a0) * (ka - a) > 0 else 0)
        if best is None or score < best[0]:
            best = (score, k, d)
    _, k, d = best
    return k, round(1.0 - 0.3 * min(1.0, d / 45.0), 3)


# ------------------------------------------------------------------------------------------- drawings
AXIS = 511.5          # the axis between the 3/4 and the mirror drawing (@1024): front / back sit on it
SHIFT = {'front': -9.2, 'back': -9.2}
_C = {}
ROOT = None
PHOTO_ROOT = None


def init(assets_dir, photo_dir=None):
    global ROOT, PHOTO_ROOT
    ROOT = os.path.join(assets_dir, 'views')
    PHOTO_ROOT = os.path.join(photo_dir, 'views') if photo_dir else None
    _C.clear()


def available():
    return ROOT is not None and os.path.exists(os.path.join(ROOT, 'views.json'))


def meta():
    if 'meta' not in _C:
        _C['meta'] = json.load(open(os.path.join(ROOT, 'views.json')))
    return _C['meta']


def _img(name, style='classic'):
    k = (name, style)
    if k not in _C:
        p = None
        if style == 'photo' and PHOTO_ROOT and os.path.exists(os.path.join(PHOTO_ROOT, name)):
            p = os.path.join(PHOTO_ROOT, name)
        if p is None:
            p = os.path.join(ROOT, name)
        im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        _C[k] = None if im is None else im.astype(np.float32) / 255
    return _C[k]


def _eyes0():          # drawing space (before the axis shift)
    return [tuple(e) for e in meta()['eyes']]


def eyes():
    return [(e[0] + SHIFT['front'], e[1], e[2]) for e in meta()['eyes']]


def _paste(out, patch):
    a = patch[..., 3:4]
    return out * (1 - a) + patch[..., :3] * a


def _mouth_core(rgb, a):
    """keep only the mouth itself (lines, lips, inside, teeth, tongue): the 3/4 sprites carry some 3/4 skin
    and cheek hatching around the mouth that do not belong on the front snout"""
    from . import compose as C
    sel = a > 0.5
    if sel.sum() < 30:
        return a
    lab = cv2.cvtColor((np.clip(rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    ring = sel & ~cv2.erode(sel.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    skin = np.median(lab[ring if ring.sum() > 20 else sel], 0)
    d = np.sqrt(((lab - skin) ** 2).sum(2))
    non = (sel & (d > 38)).astype(np.uint8)
    # only the parts connected to the mouth centre (cheek hatching = separate strokes)
    n, L, S, cen = cv2.connectedComponentsWithStats(cv2.dilate(non, np.ones((3, 3), np.uint8)))
    if n < 2:
        return a
    cx, cy = C.MOUTH_C
    rx, ry = C.MOUTH_R
    keep = np.zeros_like(non)
    big = 1 + int(np.argmax(S[1:, cv2.CC_STAT_AREA]))
    for i in range(1, n):
        x, y, w, h, ar = S[i]
        near = abs(cen[i][0] - cx) < rx * 0.55 and abs(cen[i][1] - cy) < ry * 0.6
        if i == big or (near and ar > 40 and w * h < 6 * ar):
            keep[L == i] = 1
    # holes (the mouth inside drawn in skin-like reds) are part of the mouth
    cnts, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    fill = np.zeros_like(keep); cv2.drawContours(fill, cnts, -1, 1, -1)
    m = cv2.GaussianBlur(cv2.dilate(fill, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 1.0)
    return np.minimum(a, np.clip(m * 1.4, 0, 1))


_MC = {}


def _mouth_xf(rgb, a, key=None, core=False):
    """3/4 mouth sprite -> front mouth position (scaled about the 3/4 mouth centre)"""
    from . import compose as C
    if key is not None and key in _MC:
        return _MC[key]
    if core:
        a = _mouth_core(rgb, a)
    m = meta()
    s = float(m['mouth_scale'])
    cx, cy = m['mouth_c']
    M = np.float32([[s, 0, cx - s * C.MOUTH_C[0]], [0, s, cy - s * C.MOUTH_C[1]]])
    rgb = cv2.warpAffine(rgb, M, (1024, 1024), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    a = cv2.warpAffine(a, M, (1024, 1024), flags=cv2.INTER_LINEAR, borderValue=0)
    if key is not None:
        if len(_MC) > 64:
            _MC.clear()
        _MC[key] = (rgb, a)
    return rgb, a


def _lid(b):
    lid = np.zeros((1024, 1024), np.float32); line = np.zeros((1024, 1024), np.float32)
    yy, xx = np.mgrid[0:1024, 0:1024].astype(np.float32)
    for (x, y, r) in _eyes0():
        rr = r - 4
        u = np.clip((xx - x) / rr, -1, 1)
        edge = (y - rr) + 2 * rr * b * 0.92 + 0.16 * rr * (1 - u * u)
        disc = ((xx - x) ** 2 + (yy - y) ** 2) <= (r + 6) ** 2
        lid = np.maximum(lid, (disc & (yy <= edge)).astype(np.float32))
        inner = ((xx - x) ** 2 + (yy - y) ** 2) <= (r - 6) ** 2
        line = np.maximum(line, (inner & (np.abs(yy - edge) <= 3.0)).astype(np.float32))
    return cv2.GaussianBlur(lid, (0, 0), 0.8), np.clip(cv2.GaussianBlur(line, (0, 0), 0.7) * 1.3, 0, 1)


def shift(img, key):
    dx = SHIFT.get(key, 0.0)
    if not dx:
        return img
    M = np.float32([[1, 0, dx], [0, 1, 0]])
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                          borderValue=(1, 1, 1) if img.ndim == 3 else 0)


def render_front(assets, st, style='classic'):
    """front drawing for a frame state -> rgb (1024, float 0..1, on the turn axis) and the mouth alpha"""
    out, ma, h, b = _front(assets, st)
    return shift(out, 'front'), (shift(ma, 'front') if ma is not None else None)


def _front(assets, st):
    """Classic front drawing in the drawing space -> (rgb, mouth alpha, hand drawing, blink)"""
    style = 'classic'
    from . import compose as C
    h0, h1, u = st['hand']
    h0, h1 = front_hand(h0), front_hand(h1)
    if h0 == h1 or u >= 1:
        h = h1
    elif u <= 0:
        h = h0
    elif 'relaxed' in (h0, h1):
        h = h0 if u < 0.5 else h1
    else:                                  # a drawn breakdown pose between two gestures (never a dissolve)
        h = h0 if u < 0.34 else ('relaxed' if u < 0.67 else h1)
    out = _img('F_hand_%s.png' % h, style)[..., :3].copy()
    f0, f1, wf = st['face']
    f = front_face(f1 if wf >= 0.5 else f0)
    if f != 'normal':
        out = _paste(out, _img('F_face_%s.png' % f, style))
    # gaze
    lx, ly = st.get('look', (0, 0))
    if (abs(lx) > 0.02 or abs(ly) > 0.02) and f in LOOK_FACES and st.get('blink', 0) < 0.5:
        from . import render as R
        keep = C.EYES
        try:
            C.EYES = [(int(round(x)), int(round(y)), int(round(r))) for x, y, r in _eyes0()]
            out = R._shift_pupils(out, None, lx, ly, max_px=(26, 18))
        finally:
            C.EYES = keep
    # mouth: the drawn mouth sets (lip-sync) or the face's own rest mouth
    mouth, ma = st.get('mouth', 'X'), None
    if mouth != '_none':
        if mouth in (None, 'X'):
            if f == 'normal':
                p = _img('F_mouth_rest.png', style)
                if p is not None:
                    out = _paste(out, p); ma = p[..., 3]
            else:
                fp = assets.path(assets.face(f)['file'])
                r = C.face_mouth(fp) if os.path.basename(fp) in C.MOUTHLESS else None
                if r is not None:
                    rgb, a = _mouth_xf(r[0], r[1], ('face', fp), core=True)
                    out = out * (1 - a[..., None]) + rgb * a[..., None]; ma = a
        else:
            mf = assets.mouth(st.get('mset', 'neutral'), mouth)
            if mf:
                rgb, a, _ = C.mouth_sprite(assets.path(mf))
                rgb, a = _mouth_xf(rgb, a, ('m', mf))
                out = out * (1 - a[..., None]) + rgb * a[..., None]; ma = a
    # blink: the drawn closed eyes; half-way = the closed lid down to the blink height
    b = float(st.get('blink', 0) or 0)
    if b > 0:
        cl = _img('F_blink.png', style)
        if b >= 0.999:
            out = _paste(out, cl)
        else:
            lid, line = _lid(b)
            a = (lid * cl[..., 3])[..., None]
            out = out * (1 - a) + cl[..., :3] * a
            ll = line[..., None]
            out = out * (1 - ll) + np.array([0.08, 0.09, 0.13], np.float32) * ll
    return np.clip(out, 0, 1), ma, h, b


def _static(key, style='classic'):
    if key.endswith('_m'):           # the other side's in-between drawings: their mirror about the body centre
        im = _img('V_%s.png' % key[:-2], style)[..., :3]
        cx = 2 * AXIS
        M = np.float32([[-1, 0, cx], [0, 1, 0]])
        return cv2.warpAffine(im, M, (1024, 1024), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(1, 1, 1))
    return shift(_img('V_%s.png' % key, style)[..., :3].copy(), key)


def render_static(key, style='classic'):
    return _static(key, 'classic')


# ------------------------------------------------------------------------------------------- photo style
def photo_ready():
    return PHOTO_ROOT is not None and os.path.exists(os.path.join(PHOTO_ROOT, 'plate_front_crossed.png'))


_EZ = {}


def _ez(kind):
    g = 'front' if kind.startswith('front') else kind
    if g not in _EZ:
        m = cv2.imread(os.path.join(PHOTO_ROOT, 'ez_%s.png' % g), 0)
        _EZ[g] = np.zeros((1024, 1024), np.uint8) if m is None else (m > 127).astype(np.uint8)
    return _EZ[g]


def _snout_cut():
    """1.6.1: the front faces' snout / forehead-ridge strokes (angry etc.) give no dark fold on the photo shell:
    the round snout and the central ridge stay smooth (user request). Drawing space."""
    if 'snout' not in _EZ:
        m = np.zeros((1024, 1024), np.uint8)
        ex, ey, er = _eyes0()[0][0], _eyes0()[0][1], _eyes0()[0][2]
        mx, my = (_eyes0()[0][0] + _eyes0()[1][0]) / 2, ey
        cv2.ellipse(m, (int(mx), int(ey + 100)), (125, 72), 0, 0, 360, 1, -1)       # snout
        cv2.rectangle(m, (int(mx - 70), 150), (int(mx + 70), int(ey + 40)), 1, -1)    # central ridge
        m[cv2.dilate(_ez('front'), np.ones((9, 9), np.uint8)) > 0] = 0                  # eyes / brows keep theirs
        _EZ['snout'] = m
    return _EZ['snout']


def _stylize(F, kind, mouth=None, lid=None):
    """photo.stylize with this view's plate / reference / eye zone (drawing space)"""
    from . import photo as PH
    keep = (PH.ROOT, PH.EZ_M, PH.LID, PH.CREASE_CUT)
    try:
        PH.ROOT = PHOTO_ROOT
        PH.EZ_M = _ez(kind)
        PH.LID = lid
        PH.CREASE_CUT = _snout_cut() if kind.startswith('front') else None
        out = PH.stylize(F, kind, mouth, None)
        K = PH.LAST_K
    finally:
        PH.ROOT, PH.EZ_M, PH.LID, PH.CREASE_CUT = keep
    return out, K


LAST_CUT = None        # 1.6.1: photo views - drawing pixels with no photo behind them (cut from the alpha), drawing space


def _plate_sil(kind):
    k = ('psil', kind)
    if k not in _C:
        P = cv2.imread(os.path.join(PHOTO_ROOT, 'plate_%s.png' % kind))
        if P is None:
            _C[k] = None
        else:
            P = P.astype(np.float32) / 255
            mn = P.min(2); mx = P.max(2)
            m = ((mn < 0.90) | (mx - mn > 0.10)).astype(np.uint8)
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            _C[k] = cv2.dilate(m, np.ones((3, 3), np.uint8))
    return _C[k]


def _pockets(F, kind, mouth=None):
    """1.6.1: small closed gaps of page white inside the drawing (between a leg, the shorts and the tail fan).
    They are background, not a part of the character -> transparent in both styles (never a white patch over the
    footage, never kept as a 'white feature' in the photo look). Gloves / eyeballs are shaded cream, these are pure white."""
    from . import photo as PH
    from .render import alpha_matte
    h, s_, v = PH._hsv(F)
    mn = F.min(2)
    white = ((mn > 0.60) & (s_ < 0.30)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    excl = _ez(kind) > 0
    if mouth is not None:
        excl = excl | (cv2.dilate((mouth > 0.2).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
    sil = alpha_matte(F) > 0.5
    n, l, st_, _ = cv2.connectedComponentsWithStats(white)
    pk = np.zeros(white.shape, np.uint8)
    for i in range(1, n):
        if not (60 <= st_[i, 4] <= 4000):
            continue
        comp = l == i
        if (comp & sil).sum() < 0.9 * st_[i, 4] or (comp & excl).any():
            continue
        if mn[comp].mean() > 0.94:
            pk[comp] = 1
    if pk.any():
        pk = cv2.dilate(pk, np.ones((3, 3), np.uint8))
    return pk


def _photo_fix(F, out, K, kind, mouth=None):
    """1.6.1 photo views: (1) the white cartoon gloves always stay the drawing's gloves (also the hanging hands at the
    silhouette edge, which photo.features skips), (2) drawing pixels with no photo behind them (gaps between the
    legs where the drawing's thighs are wider) are cut from the alpha instead of showing the white plate."""
    from . import photo as PH
    h, s_, v = PH._hsv(F)
    mn = F.min(2)
    white = ((mn > 0.60) & (s_ < 0.30)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ez = _ez(kind)
    excl = (ez > 0) if ez is not None else np.zeros(white.shape, bool)
    if mouth is not None:
        excl = excl | (cv2.dilate((mouth > 0.2).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
    from .render import alpha_matte
    sil = alpha_matte(F) > 0.5
    n, l, st_, _ = cv2.connectedComponentsWithStats(white)
    ok = np.zeros(n, bool)
    for i in range(1, n):
        if st_[i, 4] < 300:
            continue
        comp = l == i
        if mn[comp].mean() > 0.94:           # page-white gap, not a glove
            continue
        if (comp & excl).mean() > 0 and (comp & excl).sum() > 0.2 * st_[i, 4]:
            continue
        # a glove sits on the character (touches the silhouette interior), not the white page
        if (comp & sil).sum() < 0.9 * st_[i, 4]:
            continue
        ok[i] = True
    G = ok[l].astype(np.uint8)
    if G.any():
        G = cv2.morphologyEx(G, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        cnt, _ = cv2.findContours(G, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        G = np.zeros_like(G); cv2.drawContours(G, cnt, -1, 1, -1)       # finger lines inside
        G = cv2.dilate(G, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))   # + the ink outline
        G &= sil.astype(np.uint8)
        g = cv2.GaussianBlur(G.astype(np.float32), (0, 0), 0.8)[..., None]
        out = out * (1 - g) + F * g
        K = np.maximum(K.astype(np.float32), G.astype(np.float32))
    ps = _plate_sil(kind)
    cut = None
    if ps is not None:
        keep = (ps > 0) | (G > 0) | (cv2.dilate((K > 0.5).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        hole = (sil & ~keep).astype(np.uint8)
        n, l, st_, _ = cv2.connectedComponentsWithStats(hole)
        okh = st_[:, 4] >= 25; okh[0] = False
        hole = okh[l].astype(np.float32)
        if hole.any():
            cut = cv2.GaussianBlur(hole, (0, 0), 0.8)
    return out, K, cut


def render_view(assets, st, key, style='classic'):
    """-> (rgb shown, mouth alpha, classic rgb, photo feature mask K or None), all on the turn axis (before the turn's narrowing)"""
    global LAST_CUT
    LAST_CUT = None
    if key == 'front':
        F, ma, h, b = _front(assets, st)
        pk = _pockets(F, 'front_' + h, ma)
        if style != 'photo' or not photo_ready():
            LAST_CUT = shift(pk.astype(np.float32), 'front') if pk.any() else None
        if style == 'photo' and photo_ready():
            lid = None
            if b > 0:
                cl = _img('F_blink.png', 'classic')
                lid = (_lid(b)[0] * cl[..., 3]) if b < 0.999 else cl[..., 3].copy()
            Fs_ = F
            if pk.any():                      # the gaps are not 'white features' for the photo look
                Fs_ = F.copy(); Fs_[pk > 0] = np.median(F[cv2.dilate(pk, np.ones((9, 9), np.uint8)) > pk], axis=0)
            out, K = _stylize(Fs_, 'front_' + h, ma, lid)
            out, K, cut = _photo_fix(F, out, K, 'front_' + h, ma)
            cut = pk.astype(np.float32) if cut is None else np.maximum(cut, pk.astype(np.float32))
            LAST_CUT = shift(cut, 'front') if cut.any() else None
            return shift(out, 'front'), (shift(ma, 'front') if ma is not None else None), shift(F, 'front'), shift(K.astype(np.float32), 'front')
        Fs = shift(F, 'front')
        return Fs, (shift(ma, 'front') if ma is not None else None), Fs, None
    base = key[:-2] if key.endswith('_m') else key
    F = _img('V_%s.png' % base, 'classic')[..., :3].copy()
    out, K = F, None
    pk = _pockets(F, base)
    LAST_CUT = pk.astype(np.float32) if pk.any() else None
    if style == 'photo' and photo_ready():
        Fs_ = F
        if pk.any():
            Fs_ = F.copy(); Fs_[pk > 0] = np.median(F[cv2.dilate(pk, np.ones((9, 9), np.uint8)) > pk], axis=0)
        out, K = _stylize(Fs_, base)
        out, K, cut = _photo_fix(F, out, K, base)
        K = K.astype(np.float32)
        if cut is not None:
            LAST_CUT = cut if LAST_CUT is None else np.maximum(cut, LAST_CUT)
    def place(x):
        if x is None:
            return None
        if key.endswith('_m'):
            M = np.float32([[-1, 0, 2 * AXIS], [0, 1, 0]])
            bv = (1, 1, 1) if x.ndim == 3 else 0
            return cv2.warpAffine(x, M, (1024, 1024), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=bv)
        return shift(x, base)
    if LAST_CUT is not None:
        LAST_CUT = place(LAST_CUT)
    return place(out), None, place(F), place(K)
