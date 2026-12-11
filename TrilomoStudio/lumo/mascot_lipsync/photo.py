"""Photo style ("collage"): turns a rendered Classic frame into the photo-texture look.

Geometry is identical to Classic, so every frame is rendered the Classic way first (all masks,
lip-sync, transitions, blink unchanged) and then re-skinned:
  * skin / shell / vest / watch  -> the registered photo plate (assets_photo/plate_*.png),
    shaded / tinted per channel by how this frame differs from the face-free Classic reference
    (blush, creepy shadow, cheek shading...);
  * eyes, brows, lids, mouth, gloves and effect symbols (tears, stars, Zzz, anger mark) keep the
    drawn Classic pixels (the only places that keep an outline);
  * new drawn creases on the skin become soft realistic folds (no line).
Everything is deterministic per pixel: identical input -> identical output (no flicker).
"""
import os, cv2, numpy as np

ROOT = None          # assets_photo dir
CLASSIC = None       # classic assets dir
_plates = {}
_refs = {}
LAST_K = None
CREASE_CUT = None     # 1.6.1: (1024,1024) uint8 - no fold shading from drawn creases there        # drawn parts kept from the Classic frame in the last stylize() (eyes, brows, mouth...)
LID = None           # closed-lid area of this frame (set by render): a clean skin patch, no plate seams

MOUTH_C, MOUTH_R = (482, 400), (150, 88)
ZE = (190, 95, 810, 400)               # eye / brow zone @1024 (x0, y0, x1, y1)


def init(photo_dir, classic_dir):
    global ROOT, CLASSIC
    if ROOT != photo_dir:
        _plates.clear(); _refs.clear(); _plab.clear()
    ROOT, CLASSIC = photo_dir, classic_dir


def available(photo_dir):
    return os.path.exists(os.path.join(photo_dir, 'plate_base.png'))


def _f32(p):
    return cv2.imread(p).astype(np.float32) / 255


def _hsv(im):
    h = cv2.cvtColor((np.clip(im, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    return h[..., 0] * 2, h[..., 1] / 255, h[..., 2] / 255


def _lum(im):
    return im[..., 0] * 0.114 + im[..., 1] * 0.587 + im[..., 2] * 0.299


def _fill(m):
    m = m.astype(np.uint8)
    ff = m.copy(); h = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, h, (0, 0), 1)
    return m | (1 - ff)


def _sil(im):
    m = (np.minimum(np.minimum(im[..., 0], im[..., 1]), im[..., 2]) < 0.92).astype(np.uint8)
    n, l, s, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return m
    k = 1 + np.argmax(s[1:, 4])
    return _fill(l == k)


def _skin(im):
    h, s, v = _hsv(im)
    return (h >= 3) & (h <= 38) & (s > 0.28) & (v > 0.25)


def _ellipse(c, r):
    m = np.zeros((1024, 1024), np.uint8); cv2.ellipse(m, c, r, 0, 0, 360, 1, -1); return m


MZ_M = _ellipse(MOUTH_C, MOUTH_R)
EYES = [(372, 305, 66), (575, 304, 72)]
EZ_M = np.zeros((1024, 1024), np.uint8)          # eye / brow zone: discs around the eyes, cut at the cheek line
for _x, _y, _r in EYES:
    cv2.circle(EZ_M, (_x, _y), _r + 85, 1, -1)
EZ_M[385:] = 0


_fink = {}


def _face_ink(path):
    """ink of the (mouthless) face drawing: its chin / jaw contour is face, not mouth"""
    if path not in _fink:
        if len(_fink) > 8:
            _fink.pop(next(iter(_fink)))
        im = cv2.imread(path)
        _fink[path] = None if im is None else cv2.dilate((_lum(im.astype(np.float32) / 255) < 0.36).astype(np.uint8),
                                                         np.ones((11, 11), np.uint8)) > 0
    return _fink[path]


def features(F, ref_ink, mouth=None, face_ink=None):
    """-> soft mask (0..1) of the drawn parts that stay Classic, and the 'new crease' mask."""
    lum = _lum(F)
    h, s, v = _hsv(F)
    sil = _sil(F)
    inner = cv2.erode(sil, np.ones((21, 21), np.uint8)) > 0
    away = cv2.distanceTransform((1 - cv2.dilate(sil, np.ones((3, 3), np.uint8))), cv2.DIST_L2, 3) > 12
    bgl = cv2.GaussianBlur(cv2.morphologyEx(lum, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8)), (0, 0), 2)
    ink = (lum < 0.33) & (lum < 0.62 * bgl)          # dark relative to its surroundings (works under the creepy shadow)
    sk = _skin(F)
    newink = ink & ~ref_ink
    # white blobs: eyeballs, gloves, teeth (filled -> pupils / finger lines included)
    mn = np.minimum(np.minimum(F[..., 0], F[..., 1]), F[..., 2])
    white = ((mn > 0.60) & (s < 0.30)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(white)
    area = np.maximum(st[:, 4], 1).astype(np.float64)
    fin = np.bincount(l.ravel(), inner.ravel().astype(np.float64), n) / area
    fs = np.bincount(l.ravel(), s.ravel().astype(np.float64), n) / area
    fgr = np.bincount(l.ravel(), (F[..., 1] - F[..., 2]).ravel().astype(np.float64), n) / area   # BGR: green above red
    ok = (st[:, 4] >= 120) & (fin > 0.85) & (fs < 0.16) & (fgr < 0.015); ok[0] = False   # 1.5.1: not the vest's cartoon glints
    wb = _fill(ok[l])
    nearw = cv2.dilate(wb, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))) > 0
    # effect symbols: tears / sweat (light blue), stars (yellow), anger mark (red), Zzz (ink off the body)
    sym = (((h >= 165) & (h <= 240) & (s > 0.12) & (v > 0.45)) |
           ((h >= 40) & (h <= 66) & (s > 0.55) & (v > 0.6)) |       # 1.5.1: 0.55 - not the vest cartoon glints
           (((h < 8) | (h > 345)) & (s > 0.6) & (v > 0.5))) & (inner | away)
    sym = cv2.morphologyEx(sym.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(sym)
    ok = st[:, 4] >= 40; ok[0] = False
    sym = _fill(ok[l])
    nears = cv2.dilate(sym, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
    # drawn strokes that stay: every new stroke in the eye/brow zone and the mouth zone, strokes around
    # white blobs and symbols, strokes off the body (Zzz)
    mA = np.zeros(lum.shape, bool) if mouth is None else (mouth > 0.35)
    mAd = cv2.dilate(mA.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ez = (EZ_M > 0) & ~mAd
    mink = ink & mA
    if face_ink is not None:          # the mouth patch also carries the face's own chin contour: not a mouth line
        mink = mink & ~face_ink
    lip_ = (h >= 12) & (h <= 38) & (s > 0.3) & (v > 0.3)
    mi = (mA & ~lip_ & ~ink).astype(np.uint8)      # inside of an open mouth (teeth, tongue, dark)
    mi = cv2.morphologyEx(mi, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if mi.sum() > 400:                # open mouth: its strokes hug the inside; the dropped-jaw contour lower down does not
        near = cv2.dilate(_fill(mi), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 27))) > 0
        mink = mink & near
        mouth_in = mA & ~lip_ & near                  # teeth, tongue, inside of the mouth
    else:
        mouth_in = mi > 0             # closed mouth: no dark "inside" - its strokes come only from mink
    keep_ink = (newink & ez & inner) | (ink & nearw) | (ink & nears) | (ink & away) | mink
    keep_ink = keep_ink.astype(np.uint8)
    # areas enclosed by kept strokes in the eye zone that are not skin (dark / tinted eyeballs)
    enc = (_fill(keep_ink & ez) > 0) & ~keep_ink.astype(bool) & ~sk & ez
    enc = enc.astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(enc)
    ok = st[:, 4] <= 20000; ok[0] = False
    enc = ok[l].astype(np.uint8)
    # mouth: everything enclosed by the mouth strokes that is not skin (teeth, tongue, inside)
    K = (wb > 0) | (sym > 0) | (keep_ink > 0) | (enc > 0) | mouth_in
    K = K & (inner | away | (wb > 0))
    K = K.astype(np.uint8)
    n, l, st, _ = cv2.connectedComponentsWithStats(K)
    ok = st[:, 4] >= 20; ok[0] = False
    K = ok[l].astype(np.uint8)
    Ka = np.clip(cv2.GaussianBlur(K.astype(np.float32), (0, 0), 0.6) * 1.35, 0, 1)
    crease = newink & ~(K > 0) & inner
    return Ka, crease, K


def _ref(kind):
    """face-free Classic reference for a body kind: (rgb, structural-ink mask)."""
    if kind in _refs:
        return _refs[kind]
    R = _f32(os.path.join(ROOT, 'ref_' + kind + '.png'))
    ink = cv2.imread(os.path.join(ROOT, 'struct_' + kind + '.png'), 0) > 0
    _refs[kind] = (R, ink)
    return _refs[kind]


def _plate(kind):
    if kind not in _plates:
        _plates[kind] = _f32(os.path.join(ROOT, 'plate_' + kind + '.png'))
    return _plates[kind]


_plab = {}


def _plate_lab(kind):
    if kind not in _plab:
        _plab[kind] = cv2.cvtColor(_plate(kind), cv2.COLOR_BGR2LAB)
    return _plab[kind]


def _nconv(x, w, sig):
    num = cv2.GaussianBlur(x * w[..., None], (0, 0), sig)
    den = cv2.GaussianBlur(w, (0, 0), sig)[..., None]
    return num / np.maximum(den, 1e-4), den[..., 0]


def plate_kind(body_kind, face=None):
    """plate name for a body kind ('base' / 'armless') and the face on screen (faces with their own photo plate)."""
    if face and os.path.exists(os.path.join(ROOT, 'plate_%s_%s.png' % (body_kind, face))):
        return '%s_%s' % (body_kind, face)
    return body_kind


_lidp = {}


def _lid_plate(P, kind):
    """the plate with a smooth skin lid over the eyeballs (blurred colour + fine speckle, no seams)"""
    if kind not in _lidp:
        sm = cv2.GaussianBlur(P, (0, 0), 9)
        lum = _lum(P)
        det = np.clip(lum / np.maximum(cv2.GaussianBlur(lum, (0, 0), 4), 0.02), 0.8, 1.2)
        det = 1 + (det - 1) * 0.6
        _lidp[kind] = (sm * det[..., None]).astype(np.float32)
    L = cv2.GaussianBlur(cv2.dilate(LID, np.ones((5, 5), np.uint8)), (0, 0), 1.5)[..., None]
    return P * (1 - L) + _lidp[kind] * L


def _pink(im):
    h, s_, v = _hsv(im)
    return ((h <= 22) | (h >= 340)) & (s_ > 0.18) & (s_ < 0.58) & (v > 0.80)


def _blush(out, F, R, P, K):
    pk = _pink(F) & ~(cv2.dilate(_pink(R).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (K == 0)
    pk = cv2.morphologyEx(pk.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(pk)
    if n < 2:
        return out
    ok = st[:, 4] >= 150; ok[0] = False
    pk = ok[l].astype(np.float32)
    if pk.max() == 0:
        return out
    bm = np.clip(cv2.GaussianBlur(pk, (0, 0), 3.0) * 1.2, 0, 1)[..., None] * 0.85
    # colour: the drawing's pink hue (a touch pinker), lightness = the photo's own (+ a little), photo detail kept
    Lp = cv2.cvtColor(np.clip(P, 0, 1).astype(np.float32), cv2.COLOR_BGR2LAB)[..., 0]
    Lps = cv2.GaussianBlur(Lp, (0, 0), 6)
    Lc = cv2.cvtColor(cv2.GaussianBlur(F, (0, 0), 2.0).astype(np.float32), cv2.COLOR_BGR2LAB)
    Lt = np.clip(Lps, 56, 70) + 6 + np.clip(Lp - Lps, -12, 12) * 0.6       # mid lightness (not the glint), photo detail
    Lb = np.dstack([np.clip(Lt, 0, 100), Lc[..., 1] + 8, Lc[..., 2] - 6]).astype(np.float32)
    col = cv2.cvtColor(Lb, cv2.COLOR_LAB2BGR)
    return out * (1 - bm) + np.clip(col, 0, 1) * bm


def stylize(F, kind='base', mouth=None, face_path=None):
    """F: Classic frame (bgr float 0..1, 1024) -> photo frame. kind: plate name (see plate_kind)."""
    R, ref_ink = _ref(kind)
    P = _plate(kind)
    if LID is not None and LID.max() > 0.01:
        P = _lid_plate(P, kind)
    Ka, crease, K = features(F, ref_ink, mouth, _face_ink(face_path) if face_path else None)
    global LAST_K
    LAST_K = K
    lumF = _lum(F)
    # per-channel shading / tint ratio from line-free, feature-free pixels of both images
    w = ((K == 0) & ~crease & ~ref_ink & (lumF > 0.04)).astype(np.float32)
    w = cv2.erode(w, np.ones((3, 3), np.uint8))
    # ratio maps at half resolution (they are smooth): ~4x faster, same look
    hs = lambda x: cv2.resize(x, (512, 512), interpolation=cv2.INTER_AREA)
    up = lambda x: cv2.resize(x, (1024, 1024), interpolation=cv2.INTER_LINEAR)
    wh = hs(w)
    fb, den = _nconv(hs(F), wh, 1.25)
    rb, _ = _nconv(hs(R), wh, 1.25)
    # Lab transfer: lightness scales, colour shifts (blush / creepy shadow tint the texture, keep its detail)
    lab = lambda x: cv2.cvtColor(np.clip(x, 0, 1).astype(np.float32), cv2.COLOR_BGR2LAB)
    Lf, Lr = lab(fb), lab(rb)
    ok = den > 0.05
    dL = np.clip((Lf[..., 0] + 4) / (Lr[..., 0] + 4), 0.3, 1.6)
    da = np.clip(Lf[..., 1] - Lr[..., 1], -60, 60); db = np.clip(Lf[..., 2] - Lr[..., 2], -60, 60)
    same = ~ok | ((np.abs(dL - 1) < 0.025) & (np.abs(da) < 2.0) & (np.abs(db) < 2.0))
    if (~same).any():
        dL[same] = 1.0; da[same] = 0.0; db[same] = 0.0
        same_f = up(same.astype(np.float32)) > 0.999
        ys, xs = np.nonzero(~same_f)
        y0, y1, x0, x1 = max(0, ys.min() - 4), min(1024, ys.max() + 5), max(0, xs.min() - 4), min(1024, xs.max() + 5)
        Lp = _plate_lab(kind)[y0:y1, x0:x1]
        dLu, dau, dbu = up(dL)[y0:y1, x0:x1], up(da)[y0:y1, x0:x1], up(db)[y0:y1, x0:x1]
        Lo = np.dstack([Lp[..., 0] * dLu, Lp[..., 1] + dau, Lp[..., 2] + dbu])
        out = P.copy()
        roi = cv2.cvtColor(Lo.astype(np.float32), cv2.COLOR_LAB2BGR)
        # strong recolouring (creepy shadow): the drawing's own colour + the photo's texture detail
        bigh = np.clip((np.maximum(np.abs(da), np.abs(db)) - 10) / 18, 0, 1)
        if bigh.max() > 0.01:
            big = cv2.GaussianBlur(up(bigh), (0, 0), 3)[y0:y1, x0:x1, None]
            Pr = P[y0:y1, x0:x1]
            det = np.clip(Pr / np.maximum(cv2.GaussianBlur(Pr, (0, 0), 5), 0.02), 0.55, 1.6)
            roi = roi * (1 - big) + up(fb)[y0:y1, x0:x1] * det * big
        out[y0:y1, x0:x1] = roi
    else:
        out = P.copy()
    # 1.6: drawn blush (pink cheeks) -> the drawing's pink with the photo's texture detail (a Lab shift alone reads
    # as a pale glare on the glossy shell)
    out = _blush(out, F, R, P, K)
    # new creases: a sharp fold (dark core + soft shadow + faint light edge), never an ink line
    # (1.5: no dark core any more - that read as a drawn line. A fold = shadow just below the crease,
    #  a faint light edge above it: shading only)
    c = crease.astype(np.float32)
    if CREASE_CUT is not None:          # 1.6.1: zones where a drawn crease gets no fold (front snout)
        c = c * (1 - CREASE_CUT.astype(np.float32))
    soft = cv2.GaussianBlur(c, (0, 0), 3.0)
    dn = np.roll(soft, 3, axis=0)
    lite = np.clip(np.roll(soft, -3, axis=0) - dn, 0, 1)
    shade = np.clip(1 - 0.30 * np.clip(dn * 2.4, 0, 1), 0.55, 1)
    out = out * shade[..., None] + lite[..., None] * 0.08
    out = out * (1 - Ka[..., None]) + F * Ka[..., None]
    # background stays as in the Classic frame (alpha is taken from the Classic frame)
    bg = 1 - _sil(F).astype(np.float32)
    bg = np.clip(bg - ((Ka > 0.01) & (bg > 0)), 0, 1)
    out = out * (1 - bg[..., None]) + F * bg[..., None]
    return np.clip(out, 0, 1)
