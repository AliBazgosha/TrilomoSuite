"""Compose a drawn expression face (+ optional mouth) onto a drawn hand pose.

All drawings are 1024x1024, aligned to the same base K1 (= uploads/image-1.png).
  body  = hand-pose drawing     (H_*.png, or the base itself)
  face  = expression drawing    (E_*.png)  -> eyes, brows, cheeks, effects
  mouth = viseme drawing        (M_<set>_<shape>.png) -> mouth area only
Masks are derived automatically from differences against the base, so new
drawings work without hand-painted masks. Results are cached per drawing.
"""
import os, cv2, numpy as np

ROOT = None
BASE = None
CACHE = None

# fixed regions @1024 (measured on K1/K_normal)
FACE_BOX = (290, 165, 680, 470)     # x0,y0,x1,y1 eyes+brows+mouth area
MOUTH_C = (482, 400)                # mouth centre
MOUTH_R = (150, 88)                 # mouth ellipse radii (covers big OO / EE)
HEAD_BOTTOM = 470
MOUTHLESS = set()          # face drawings with the mouth removed: paste only the mouth itself
FACE_BOTTOM = {}          # per drawing: lower limit of the face patch (manifest 'mask_bottom')

def _cache_read(key, flag):
    """a cached mask, or None when it is missing or damaged (then it is simply made again)"""
    if not os.path.exists(key):
        return None
    try:
        return cv2.imread(key, flag)
    except Exception:
        return None


def _cache_write(key, img):
    """several render workers share the cache: write to a private temp file, then swap it in whole -
    another worker never sees a half-written PNG ("libpng error: Read Error")"""
    os.makedirs(os.path.dirname(key), exist_ok=True)
    tmp = '%s.%d.tmp.png' % (key[:-4] if key.lower().endswith('.png') else key, os.getpid())
    cv2.imwrite(tmp, img)
    try:
        os.replace(tmp, key)
    except OSError:              # another worker is reading / just wrote the same file: theirs is identical
        try:
            os.remove(tmp)
        except OSError:
            pass
    return True


_img_cache = {}


def load(path):
    if path not in _img_cache:
        if len(_img_cache) >= 8:                  # 2048px drawings are ~50 MB each: keep only the recent ones
            _img_cache.pop(next(iter(_img_cache)))
        _img_cache[path] = cv2.imread(path).astype(np.float32) / 255.0
    return _img_cache[path]


def _diff(a, b, thr=0.09):
    d = np.abs(a - b).max(2)
    m = (cv2.GaussianBlur(d, (0, 0), 1.2) > thr).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] >= 60:
            keep[lab == i] = 1
    return keep, lab, st


def _feather(m, grow=5, soft=3.0):
    m = m.astype(np.uint8)
    if grow > 0:
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1,) * 2))
    return np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), soft), 0, 1)


def face_mask(face_path):
    """Area to take from an expression drawing: the face box + any effect strokes
    (sweat drops, stars, Zzz, tears, shadow) that differ from the base."""
    bottom = FACE_BOTTOM.get(os.path.basename(face_path), HEAD_BOTTOM + 40)
    key = os.path.join(CACHE, f'F{bottom}_' + os.path.basename(face_path))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    B, E = load(BASE), load(face_path)
    d, lab, st = _diff(E, B)
    m = np.zeros(d.shape, np.uint8)
    x0, y0, x1, y1 = FACE_BOX
    m[y0:y1, x0:x1] = 1
    if bottom > HEAD_BOTTOM + 40:
        # a redrawn jaw that reaches lower: take the whole skin area enclosed by the
        # drawing's own outline (so the patch edge IS a drawn line, no fade)
        nonline = (E.mean(2) > 0.30).astype(np.uint8)
        nonline[bottom:] = 0
        nonline[:, :x0 - 30] = 0; nonline[:, x1 + 30:] = 0
        n_, lab_, st_, _ = cv2.connectedComponentsWithStats(nonline, connectivity=4)
        seeds = [(480, 440), (440, 450), (520, 450)]
        jaw = np.zeros_like(m)
        for sx, sy in seeds:
            if lab_[sy, sx] > 0:
                jaw |= (lab_ == lab_[sy, sx]).astype(np.uint8)
        jaw[:y1 - 40] = 0
        jaw = cv2.dilate(jaw, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
        jaw[bottom:] = 0
        m |= jaw
        f = np.clip(cv2.GaussianBlur(cv2.dilate(m, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 1.2), 0, 1)
        os.makedirs(CACHE, exist_ok=True)
        _cache_write(key, (f * 255).astype(np.uint8))
        return f
    m |= d * (np.arange(1024)[:, None] < HEAD_BOTTOM + 40).astype(np.uint8)
    # soften the box edges where they cross unchanged skin (invisible seam)
    f = _feather(m, 4, 6.0)
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (f * 255).astype(np.uint8))
    return f


def mouth_mask(mouth_path, tight=False):
    """The mouth drawing's own shape: every changed stroke group that touches the mouth
    core, filled inside its outline and grown by one line width -> the patch edge sits on
    plain skin just outside the drawn lips (no faded / cut lines)."""
    key = os.path.join(CACHE, ('MT_' if tight else 'M2_') + os.path.basename(mouth_path))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    B, M = load(BASE), load(mouth_path)
    d, lab, st = _diff(M, B, 0.07)
    core = np.zeros(d.shape, np.uint8)
    cv2.ellipse(core, MOUTH_C, MOUTH_R, 0, 0, 360, 1, -1)
    zone = np.zeros(d.shape, np.uint8)
    zone[372:520, 270:700] = 1                     # below the eyes, above the arms
    cv2.ellipse(zone, MOUTH_C, MOUTH_R, 0, 0, 360, 1, -1)
    eyes = np.zeros(d.shape, np.uint8)
    for x, y, r in [(372, 305, 74), (575, 304, 80)]:
        cv2.circle(eyes, (x, y), r, 1, -1)
    m = np.zeros(d.shape, np.uint8)
    grp = cv2.morphologyEx(d & zone, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, l2, s2, _ = cv2.connectedComponentsWithStats(grp)
    for i in range(1, n):
        comp = (l2 == i).astype(np.uint8)
        if s2[i, cv2.CC_STAT_AREA] < 40 or not (comp & core).any():
            continue
        cn, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(m, cn, -1, 1, -1)
    if not tight:
        # always include the neutral mouth line area so the old mouth is erased
        cv2.ellipse(m, (480, 400), (66, 34), 0, 0, 360, 1, -1)
    k = 5 if tight else 9
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    m &= (1 - eyes)
    f = np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.6), 0, 1)
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (f * 255).astype(np.uint8))
    return f


def expr_mouth_mask(face_path):
    key = os.path.join(CACHE, 'EM_' + os.path.basename(face_path))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    B, E = load(BASE), load(face_path)
    d, lab, st = _diff(E, B, 0.07)
    ell = np.zeros(d.shape, np.uint8)
    cv2.ellipse(ell, MOUTH_C, MOUTH_R, 0, 0, 360, 1, -1)
    f = _feather(d & ell, 8, 4.0) * _feather(ell, 0, 6.0)
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (f * 255).astype(np.uint8))
    return f


def occluder_mask(body_path):
    """Parts of a hand-pose drawing that lie in front of the face (hands/arms).
    = changed regions that are connected to something below the head."""
    key = os.path.join(CACHE, 'O_' + os.path.basename(body_path))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    B, P = load(BASE), load(body_path)
    d, lab, st = _diff(P, B, 0.12)
    occ = np.zeros_like(d)
    for i in range(1, lab.max() + 1):
        if st[i, cv2.CC_STAT_AREA] < 60:
            continue
        top, h = st[i, cv2.CC_STAT_TOP], st[i, cv2.CC_STAT_HEIGHT]
        x, w = st[i, cv2.CC_STAT_LEFT], st[i, cv2.CC_STAT_WIDTH]
        reaches_face = top < HEAD_BOTTOM and x < FACE_BOX[2] and x + w > FACE_BOX[0]
        from_below = top + h > HEAD_BOTTOM + 30 or h > 160
        if reaches_face and from_below:
            occ[lab == i] = 1
    # keep only hand/arm coloured pixels (glove white, sleeve green, their outline)
    lum = P.mean(2); sat = P.max(2) - P.min(2)
    core = ((lum > 0.72) & (sat < 0.18)) | ((P[..., 1] > P[..., 2] + 0.04) & (P[..., 1] > P[..., 0]))
    core = core.astype(np.uint8)
    near = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    occ = occ & (core | ((lum < 0.3) & (near > 0)).astype(np.uint8))
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(occ)
    for i in range(1, n2):
        if st2[i, cv2.CC_STAT_AREA] < 150:
            occ[lab2 == i] = 0
    occ = cv2.morphologyEx(occ, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    # fill holes: a white glove over a white eyeball shows no difference inside
    # the glove outline, so fill every enclosed hole of the occluder
    ff = occ.copy() * 255
    h, w = ff.shape
    cv2.floodFill(ff, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 128)
    occ = ((ff == 0) | (occ == 1)).astype(np.uint8)
    f = _feather(occ, 3, 1.5)
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (f * 255).astype(np.uint8))
    return f


def face_alpha(face_path, exclude=None):
    """Alpha (H,W,1) of an expression drawing over the body, shared by the renderer and the AE export."""
    keep = 1.0 if exclude is None else (1 - exclude)[..., None]
    fk = keep
    if exclude is not None and os.path.basename(face_path) in FACE_BOTTOM:
        # keep the drawing's own jaw outline even where the old arms were
        E = load(face_path); fmm = face_mask(face_path)
        ring = cv2.dilate((fmm > 0.5).astype(np.uint8), np.ones((5, 5), np.uint8)) & \
               (cv2.erode((fmm > 0.5).astype(np.uint8), np.ones((21, 21), np.uint8)) == 0)
        dark = (E.mean(2) < 0.35).astype(np.uint8)
        jl = cv2.dilate(dark & ring, np.ones((3, 3), np.uint8)).astype(np.float32)
        # ...and its own skin + inner lines inside the jaw (no old body lines showing through)
        r_, g_ = E[..., 2], E[..., 1]
        lum = E.mean(2)
        skin = ((r_ > g_ * 1.25) & (lum > 0.22) & (lum < 0.72)).astype(np.uint8)
        glove = ((lum > 0.72) | (g_ > r_ * 0.9)).astype(np.uint8)
        sk = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        sk = sk & (1 - cv2.dilate(glove, np.ones((3, 3), np.uint8))) & (fmm > 0.5).astype(np.uint8)
        jl = np.maximum(jl, cv2.GaussianBlur(sk.astype(np.float32), (0, 0), 0.8))
        fk = np.maximum(keep, jl[..., None]) if not np.isscalar(keep) else keep
    return face_mask(face_path)[..., None] * fk


def eye_protect(face_path=None):
    """Area no mouth layer may touch: the eye circles plus this face's own eye strokes
    (lids, lashes, tears...) that overlap them."""
    key = os.path.join(CACHE, 'EP2_' + (os.path.basename(face_path) if face_path else 'base'))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    m = np.zeros((1024, 1024), np.uint8)
    for x, y, r in EYES:
        cv2.circle(m, (x, y), r + 8, 1, -1)
    if face_path:
        B, E = load(BASE), load(face_path)
        d, lab, st = _diff(E, B, 0.07)
        big = np.zeros_like(m)
        for x, y, r in EYES:
            cv2.circle(big, (x, y), r + 16, 1, -1)
        mz = np.zeros_like(m); cv2.ellipse(mz, MOUTH_C, (120, 70), 0, 0, 360, 1, -1)
        mz[:MOUTH_C[1] - 25] = 0                 # lower mouth core: never treated as eye
        m |= (d & big & (1 - mz)).astype(np.uint8)
        m = cv2.dilate(m, np.ones((7, 7), np.uint8))
    f = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.2)
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (np.clip(f, 0, 1) * 255).astype(np.uint8))
    return f


# ---------------------------------------------------------------- eye lock
# "eyes=X": the eye area (eyes, brows, lids + every stroke that starts there: tears, sweat,
# stars, blush) comes from drawing X, the rest (mouth set, lower face) from the current face.
EYE_ZB = 385                 # bottom of the eye area @1024 (seam runs through plain cheek skin)
NO_EYELOCK = {'E_creepy.png', 'E_gigachad.png'}   # whole-face redraws (dark tint / new jaw)


def _eye_zone():
    """discs around both eyes (reach the highest brows), cut at the cheek line"""
    z = np.zeros((1024, 1024), np.uint8)
    for x, y, r in EYES:
        cv2.circle(z, (x, y), r + 85, 1, -1)
    z[EYE_ZB:] = 0
    return z


_eyeparts = {}


def eye_parts(face_path):
    """-> (eye strokes, decorations) of this drawing vs the base.
    eye strokes: lids, brows, tears, blush touching the eye area.
    decorations (stay with the CURRENT face): stars / sweat on the background, anger mark, sweat drops."""
    if face_path in _eyeparts:
        return _eyeparts[face_path]
    # reference = the mouthless normal face (vs the base, the removed mouth would join the eye strokes)
    B, E = load(MOUTHLESS_BASE or BASE), load(face_path)
    d, lab, st = _diff(E, B, 0.07)
    zone = _eye_zone()
    lum = B.mean(2); bg = (lum > 0.86) & ((B.max(2) - B.min(2)) < 0.09)
    discs = np.zeros(d.shape, np.uint8)
    for x, y, r in EYES:
        cv2.circle(discs, (x, y), r, 1, -1)
    n, l2, s2, cen = cv2.connectedComponentsWithStats(d)
    eyes = np.zeros_like(d); deco = np.zeros_like(d)
    for i in range(1, n):
        comp = l2 == i
        bgf = bg[comp].mean()
        b_, g_, r_ = E[comp].mean(0)
        l_ = (b_ + g_ + r_) / 3
        on_eye = (comp & (discs > 0)).any()
        is_deco = (bgf > 0.6 and l_ > 0.45) or (r_ > 3 * g_ and r_ > 0.45) or \
                  (not on_eye and b_ >= 0.9 * r_ and l_ > 0.4 and s2[i, cv2.CC_STAT_AREA] < 4000) or \
                  (not on_eye and r_ > 0.7 and b_ > 0.72 * g_ and r_ > 1.3 * g_)          # blush
        if is_deco:
            deco |= comp.astype(np.uint8)
        elif (comp & (zone > 0)).sum() >= 30:
            eyes |= comp.astype(np.uint8)
    _eyeparts[face_path] = (eyes, deco)
    return eyes, deco


def _tears(face_path):
    """light-blue tear streams below the eyes (+ their outline)"""
    E = load(face_path)
    b_, g_, r_ = E[..., 0], E[..., 1], E[..., 2]
    t = ((b_ >= 0.9 * r_) & (b_ > g_ * 0.95) & (E.mean(2) > 0.45) & (b_ > 0.55)).astype(np.uint8)
    t[:EYE_ZB - 40] = 0; t[600:] = 0; t[:, :240] = 0; t[:, 740:] = 0
    n, l2, s2, _ = cv2.connectedComponentsWithStats(t)
    keep = np.zeros_like(t)
    for i in range(1, n):
        if s2[i, cv2.CC_STAT_AREA] >= 150 and s2[i, cv2.CC_STAT_TOP] < EYE_ZB:
            keep[l2 == i] = 1
    return cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 27)))


def eyelock_mask(eyes_path, face_path):
    key = os.path.join(CACHE, 'EL7_%s__%s' % (os.path.basename(eyes_path)[:-4], os.path.basename(face_path)))
    _im = _cache_read(key, 0)
    if _im is not None:
        return _im.astype(np.float32) / 255
    ea, da = eye_parts(eyes_path)
    eb, db = eye_parts(face_path)
    e = np.maximum(ea, eb)
    e[EYE_ZB:] = 0                         # below the cheek line everything is the current face...
    m = np.maximum(_eye_zone(), cv2.dilate(e, np.ones((7, 7), np.uint8)))
    m[EYE_ZB:] = 0
    m = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 4)
    tt = np.maximum(_tears(eyes_path), _tears(face_path))      # ...except tear streams (follow the eyes)
    m = np.maximum(m, cv2.GaussianBlur(tt.astype(np.float32), (0, 0), 3.0))
    # decorations of either drawing: always taken from the current face
    dd = cv2.GaussianBlur(cv2.dilate(np.maximum(da, db), np.ones((9, 9), np.uint8)).astype(np.float32), (0, 0), 1.5)
    m = np.clip(m, 0, 1) * (1 - np.clip(dd, 0, 1))
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, (m * 255).astype(np.uint8))
    return m


def eyelock_ok(eyes_path, face_path):
    return bool(eyes_path and face_path and eyes_path != face_path and
                os.path.basename(eyes_path) not in NO_EYELOCK and os.path.basename(face_path) not in NO_EYELOCK)


LAST_MOUTH = None        # mouth-pixel mask of the last compose() (used by the photo style)


def compose(body_path, face_path, mouth_path=None, mouth_mix=1.0, exclude=None, rest=True, eyes_path=None):
    global LAST_MOUTH
    LAST_MOUTH = np.zeros((1024, 1024), np.float32)
    P = load(body_path).copy()
    out = P
    keep = 1.0 if exclude is None else (1 - exclude)[..., None]
    if face_path:
        fm = face_alpha(face_path, exclude)
        out = out * (1 - fm) + load(face_path) * fm
    if not eyelock_ok(eyes_path, face_path):
        eyes_path = None
    if eyes_path:
        fa = face_alpha(eyes_path, exclude)
        eyes_img = P * (1 - fa) + load(eyes_path) * fa
        em = eyelock_mask(eyes_path, face_path)[..., None] * keep
        out = out * (1 - em) + eyes_img * em
    eyes_of = eyes_path or face_path
    if face_path and os.path.basename(face_path) in MOUTHLESS and face_mouth(face_path) is not None:
        # v3: mouthless face + mouth sprite at the face's own mouth position
        if mouth_path:
            rgb, a, _ = mouth_sprite(mouth_path)
            dx, dy = mouth_offset(face_path)
        elif rest:                              # rest: the face's own drawn mouth
            rgb, a, _ = face_mouth(face_path); dx = dy = 0.0
            if eyes_path:
                # the cut-out also carries copies of this face's skin around the mouth; over locked
                # eyes those copies would show -> keep only what really differs (the mouth itself)
                d = np.abs(rgb - load(face_path)).max(2)
                own = cv2.dilate((d > 0.04).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
                a = a * np.clip(cv2.GaussianBlur(own, (0, 0), 1.0), 0, 1)
        else:                                   # no mouth at all (relight geometry pass)
            rgb = None
        if rgb is not None:
            a = a * (1 - eye_protect(eyes_of))
            out = paste_sprite(out, rgb, a, dx, dy, keep)
            am = a
            if abs(dx) > 0.01 or abs(dy) > 0.01:
                am = cv2.warpAffine(a, np.float32([[1, 0, dx], [0, 1, dy]]), (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderValue=0)
            LAST_MOUTH = am * (keep if np.isscalar(keep) else keep[..., 0])
        mouth_path = None
    if mouth_path:
        clean = bool(face_path) and os.path.basename(face_path) in MOUTHLESS
        mm = mouth_mask(mouth_path, tight=clean)
        if face_path and not clean:   # also erase the expression's own mouth
            mm = np.maximum(mm, expr_mouth_mask(face_path))
        mm = mm * (1 - eye_protect(eyes_of))      # never touch the eyes
        mm = mm[..., None] * mouth_mix * keep
        out = out * (1 - mm) + load(mouth_path) * mm
        LAST_MOUTH = np.maximum(LAST_MOUTH, mm[..., 0])
    if body_path != BASE and exclude is None:
        om = occluder_mask(body_path)[..., None]
        out = out * (1 - om) + P * om
    return np.clip(out, 0, 1)


if __name__ == '__main__':
    import sys
    a = sys.argv[1:]
    img = compose(*[x if x != '-' else None for x in a[:3]])
    cv2.imwrite(a[3] if len(a) > 3 else 'out.png', (img * 255).astype(np.uint8))


def init(assets_dir, cache_dir=None):
    global ROOT, BASE, CACHE
    ROOT = assets_dir
    BASE = os.path.join(assets_dir, '_base.png')
    CACHE = cache_dir or os.path.join(assets_dir, '_masks')


EYES = [(372, 305, 66), (575, 304, 72)]   # eyeball discs @1024 (+ outline)


def eyes_mask():
    m = np.zeros((1024, 1024), np.uint8)
    for x, y, r in EYES:
        cv2.circle(m, (x, y), r, 1, -1)
    return _feather(m, 2, 2.5)


def mouth_region():
    m = np.zeros((1024, 1024), np.uint8)
    cv2.ellipse(m, MOUTH_C, MOUTH_R, 0, 0, 360, 1, -1)
    return _feather(m, 0, 6.0)


_zone = {}


def arm_zone(path):
    """soft mask of where the original crossed arms were drawn (never take pixels from
    expression / mouth drawings there when the arms are removed)."""
    if path not in _zone:
        m = (cv2.imread(path, 0) > 0).astype(np.uint8)
        _zone[path] = _feather(m, 6, 2.0)
    return _zone[path]


# ---------------------------------------------------------------- mouth sprites (v3)
# Mouth drawings are full images of the base face with a new mouth. A patch cut from them also
# carries base-face lines (snout / chin contours) onto other faces -> cut / doubled lines.
# v3: extract ONLY the mouth's own pixels (new outline + everything inside it) as an RGBA
# sprite, and place it on a mouthless face at that face's own mouth position.
SKIN_LIPS = {'M_n_F.png': (70, 55), 'M_n_OO.png': (95, 115)}  # mouths whose lips are drawn in skin colour
FACE_ORIG = {}            # face file -> path of the original drawing (with its own mouth)


def _new_ink(M, B):
    lm = M.mean(2); lb = B.mean(2)
    return ((lm < 0.33) & (lb > 0.36)).astype(np.uint8)


def _skin(im):
    hsv = cv2.cvtColor((np.clip(im, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s_, v = hsv[..., 0] * 2, hsv[..., 1] / 255, hsv[..., 2] / 255
    return (h >= 9) & (h <= 32) & (s_ > 0.45) & (v > 0.33) & (im.mean(2) > 85 / 255)


FL_R = 5
MOUTHLESS_BASE = None   # path of the mouthless base face (set by render.Assets)


def _own_pixels(M, B, core_r=(110, 60), zone_r=None, extra=None, face_lines=None, no_blush=False):
    """non-skin pixels of drawing M that belong to its mouth (changed vs B, or inside the core), holes filled."""
    zone_r = zone_r or (MOUTH_R[0] + 20, MOUTH_R[1] + 30)
    d = cv2.GaussianBlur(np.abs(M - B).max(2), (0, 0), 0.8)
    zone = np.zeros(d.shape, np.uint8); cv2.ellipse(zone, MOUTH_C, zone_r, 0, 0, 360, 1, -1)
    for x, y, r in [(372, 300, 64), (575, 298, 68)]:
        cv2.circle(zone, (x, y), r, 0, -1)
    core = np.zeros(d.shape, np.uint8); cv2.ellipse(core, MOUTH_C, core_r, 0, 0, 360, 1, -1)
    ns = (~_skin(M)).astype(np.uint8)
    if no_blush:            # cheek blush (pale pink) is not part of a mouth
        hsv = cv2.cvtColor((np.clip(M, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        hh, ss, vv = hsv[..., 0] * 2, hsv[..., 1] / 255, hsv[..., 2] / 255
        blush = ((hh >= 320) | (hh < 14)) & (ss > 0.12) & (ss < 0.5) & (vv > 0.72)
        blush = cv2.dilate(blush.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        ns = ns & ~blush.astype(np.uint8) if False else (ns & (~blush).astype(np.uint8))
    if face_lines is not None:      # face-structure lines (present in the mouthless face) never belong to the mouth
        fl = (face_lines.mean(2) < 85 / 255).astype(np.uint8)
        fl = cv2.dilate(fl, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * FL_R + 1,) * 2))
        nsz = ns & zone
        # thick non-skin blobs (mouth inside / teeth / tongue) + the outline hugging them always belong to the mouth
        thick = cv2.morphologyEx(nsz, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
        n0, l0, st0, _ = cv2.connectedComponentsWithStats(thick)
        inner = np.zeros(d.shape, np.uint8)
        for i in range(1, n0):
            if st0[i, 4] >= 80 and (core[l0 == i] > 0).any():
                inner[l0 == i] = 1
        hug = np.zeros(d.shape, np.uint8)
        if inner.any():
            dist = cv2.distanceTransform(1 - inner, cv2.DIST_L2, 5)
            hug = (nsz & (dist <= 8)).astype(np.uint8)
        is_open = int(inner.sum()) >= 600
        cand = hug if is_open else (nsz & (1 - fl))
    else:
        cand = ns & zone & (((d > 0.10).astype(np.uint8)) | core)
    if extra is not None:
        cand |= extra
    cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    g = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(g)
    ids = [i for i in range(1, n) if st[i, 4] >= 30 and (core[l == i] > 0).any()]
    if face_lines is not None:
        if is_open:         # open mouth: only what is connected to the mouth inside
            ind = cv2.dilate(inner, np.ones((5, 5), np.uint8)) > 0
            ids = [i for i in ids if ind[l == i].any()]
        else:               # closed mouth (lines only): drop small ticks and pale shading lines (snout contours)
            lumM = M.mean(2)
            ids = [i for i in ids if st[i, 4] >= 120 and ((lumM[l == i] < 0.25).mean() > 0.35 or
                                                          (~_skin(M)[l == i] & (lumM[l == i] > 0.55)).mean() > 0.2)]
    m = np.zeros(d.shape, np.uint8)
    if ids:
        big = max(ids, key=lambda i: st[i, 4]); x, y, w, h = st[big, :4]
        for i in ids:
            cx, cy = st[i, 0] + st[i, 2] / 2, st[i, 1] + st[i, 3] / 2
            if i == big or (x - 15 <= cx <= x + w + 15 and y - 12 <= cy <= y + h + 12):
                m |= (l == i).astype(np.uint8)
    ff = m.copy(); msk = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, msk, (0, 0), 1)
    m = m | (1 - ff)
    if face_lines is not None and is_open:     # detached small ticks next to the mouth
        n2, l2, st2, _ = cv2.connectedComponentsWithStats(m)
        for i in range(1, n2):
            if st2[i, 4] < 0.08 * st2[1:, 4].max():
                m[l2 == i] = 0
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    return np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.6), 0, 1) * (cv2.dilate(m, np.ones((3, 3), np.uint8)) > 0)


def _top_centre(a, rgb):
    ink = (a > 0.5) & (rgb.mean(2) < 0.33)
    ys, xs = np.nonzero(ink)
    return (float(xs.mean()), float(ys.min())) if len(xs) else (float(MOUTH_C[0]), float(MOUTH_C[1]))


def _cached(key, build):
    im = _cache_read(key, cv2.IMREAD_UNCHANGED)
    if im is not None and im.ndim == 3 and im.shape[2] == 4:
        im = im.astype(np.float32) / 255
        return im[..., :3], im[..., 3]
    rgb, a = build()
    os.makedirs(CACHE, exist_ok=True)
    _cache_write(key, np.dstack([(np.clip(rgb, 0, 1) * 255).astype(np.uint8), (a * 255).astype(np.uint8)]))
    return rgb, a


def mouth_sprite(mouth_path):
    """-> (rgb, alpha, top_centre) of the mouth drawing's own pixels (no skin, no base-face lines)."""
    key = os.path.join(CACHE, 'MSe_' + os.path.basename(mouth_path))
    def build():
        B, M = load(BASE), load(mouth_path)
        NB = load(MOUTHLESS_BASE) if MOUTHLESS_BASE else None
        if os.path.basename(mouth_path) in SKIN_LIPS:     # puckered lips are skin coloured: convex hull of the new lines
            d = cv2.GaussianBlur(np.abs(M - B).max(2), (0, 0), 0.8)
            ink = ((M.mean(2) < 85 / 255) & (d > 0.12)).astype(np.uint8)
            core = np.zeros(d.shape, np.uint8); cv2.ellipse(core, MOUTH_C, SKIN_LIPS[os.path.basename(mouth_path)], 0, 0, 360, 1, -1)
            if NB is not None:
                fl = cv2.dilate((NB.mean(2) < 85 / 255).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
                ink = ink & (1 - fl)
            n, l, st, _ = cv2.connectedComponentsWithStats(ink & core)
            pts = [np.stack(np.nonzero(l == i)[::-1], 1) for i in range(1, n) if st[i, 4] >= 40]
            hull = np.zeros(d.shape, np.uint8)
            if pts:
                cv2.fillConvexPoly(hull, cv2.convexHull(np.concatenate(pts).astype(np.int32)), 1)
                hull = cv2.dilate(hull, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
            a = cv2.GaussianBlur(hull.astype(np.float32), (0, 0), 1.5) * (cv2.dilate(hull, np.ones((5, 5), np.uint8)) > 0)
        else:
            a = _own_pixels(M, B, face_lines=NB)
        return M, a
    rgb, a = _cached(key, build)
    return rgb, a, _top_centre(a, rgb)


# rest = the original pixels (faces whose mouthless version matches the original outside the mouth, or whose mouth is the chin)
CHIN_MOUTH = {'E_shocked.png', 'E_excited.png', 'E_crying.png', 'E_creepy.png', 'E_kawaii.png', 'E_flattered.png',
              'E_scared.png', 'E_awkward_stare.png', 'E_normal.png', 'E_sleepy.png',
              # Trilomo 1.3.5 faces: their face_orig = the face + a borrowed resting mouth, nothing else differs
              'E_proud.png', 'E_adoring.png', 'E_beaming.png', 'E_curious.png', 'E_caught.png', 'E_scheming.png',
              'E_ecstatic.png', 'E_confused.png', 'E_nervous.png', 'E_cozy.png'}
REST_CLIP = {'E_disappointed.png': ((488, 396), (72, 32))}   # the mouth outline IS the chin -> rest = original pixels


def face_mouth(face_path):
    """the face's own drawn mouth for the rest pose (rgb, alpha, top_centre); None if not mouthless."""
    fn = os.path.basename(face_path)
    orig = FACE_ORIG.get(fn)
    if not orig or not os.path.exists(orig):
        return None
    key = os.path.join(CACHE, 'FMf_' + fn)
    def build():
        O, E = load(orig), load(face_path)
        d = np.abs(O - E).max(2)
        if fn in CHIN_MOUTH:
            a = np.clip(cv2.GaussianBlur((d > 0.03).astype(np.float32), (0, 0), 1.0) * 1.3, 0, 1)
            a = np.maximum(a, (d > 0.03).astype(np.float32))
        else:
            a = _own_pixels(O, E, core_r=(120, 70), zone_r=(185, 125), face_lines=E, no_blush=True)
            if fn in REST_CLIP:
                c = np.zeros(a.shape, np.float32); cv2.ellipse(c, REST_CLIP[fn][0], REST_CLIP[fn][1], 0, 0, 360, 1, -1)
                a = a * cv2.GaussianBlur(c, (0, 0), 1.0)
                n2, l2, st2, _ = cv2.connectedComponentsWithStats((a > 0.3).astype(np.uint8))
                for i in range(1, n2):
                    if st2[i, 4] < 0.08 * st2[1:, 4].max():
                        a[cv2.dilate((l2 == i).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 0
        return O, a
    rgb, a = _cached(key, build)
    return rgb, a, _top_centre(a, rgb)


_BASE_TC = None
MOUTH_OFFSET = {}


def mouth_offset(face_path):
    """shift that moves base-placed mouths to this face's mouth (top-centre of its own mouth)."""
    global _BASE_TC
    if _BASE_TC is None:
        B = load(BASE); E0 = None
        ink = (B.mean(2) < 0.33).astype(np.uint8)
        core = np.zeros(ink.shape, np.uint8); cv2.ellipse(core, (480, 400), (66, 34), 0, 0, 360, 1, -1)
        ys, xs = np.nonzero(ink & core)
        _BASE_TC = (float(xs.mean()), float(ys.min()))
    # mouth drawings are registered to the base face; the mouthless faces share its snout -> no shift
    # unless the manifest gives one (faces[f].mouth_offset = [dx, dy])
    return MOUTH_OFFSET.get(os.path.basename(face_path), (0.0, 0.0))


def paste_sprite(out, rgb, a, dx=0.0, dy=0.0, keep=1.0):
    if abs(dx) > 0.01 or abs(dy) > 0.01:
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        rgb = cv2.warpAffine(rgb, M, (rgb.shape[1], rgb.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        a = cv2.warpAffine(a, M, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderValue=0)
    a = a[..., None] * keep
    return out * (1 - a) + rgb * a
