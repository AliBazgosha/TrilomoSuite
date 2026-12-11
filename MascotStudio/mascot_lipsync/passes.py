"""Relight passes for one rendered state (same maths as the approved light-test samples)."""
import os, math, hashlib, cv2
import numpy as np, cv2
from . import render as R
from . import passlib

EYES = [(372, 305, 66), (575, 304, 72)]
_D = {}


def base_depth(assets_dir):
    if assets_dir not in _D:
        d = np.load(os.path.join(assets_dir, 'relight', 'depth_1024.npz'))['depth'].astype(np.float32)
        _D[assets_dir] = d
    return _D[assets_dir]


_FW = {}


def face_soft(D):
    """The reference depth carries the ridges of the ORIGINAL face drawing; the 18 face drawings
    differ, so inside the face those ridges become stray light streaks. Soften them there."""
    if 'w' not in _FW:
        yy, xx = np.mgrid[0:1024, 0:1024].astype(np.float32)
        e = ((xx - 482) / 250) ** 2 + ((yy - 330) / 190) ** 2
        _FW['w'] = cv2.GaussianBlur(np.clip((1.25 - e) / 0.5, 0, 1), (0, 0), 15)
    w = _FW['w']
    return np.where(D > 1, D * (1 - w) + cv2.GaussianBlur(D, (0, 0), 10) * w, D)


def frame_depth(st, assets_dir):
    """base depth for the body; arms = tubes floating just in front of the body surface.
    1.5: mirror view / quick turn -> the same depth flipped / squashed like the frame"""
    if not R.is_puppet_view(st):         # 1.6: front / back drawings: their own plates (see view_depth)
        u = R.LAST_VIEW_CLASSIC
        return view_depth(u[0], u[1], assets_dir)
    xf = R.view_xform(st)
    if xf[0] or xf[1] < 0.999:
        return R.apply_xform(_frame_depth(st, assets_dir), st, xf)
    return _frame_depth(st, assets_dir)


_VD = {}


def view_depth(img, a, assets_dir):
    """front / side / back drawings (no puppet geometry): a soft pillow from the silhouette plus a low dome for
    every plate between the drawn lines (head shield, vest halves, body segments, legs, gloves) - like the
    3/4 depth: cel bands follow the plates, no medial-axis ridges of one big silhouette dome"""
    smooth = R.STYLE == 'photo'
    key = (smooth, hashlib.md5(np.ascontiguousarray(a[::8, ::8]).tobytes()).hexdigest(),
           hashlib.md5(np.ascontiguousarray(img[::8, ::8]).tobytes()).hexdigest())
    if key in _VD:
        return _VD[key]
    ref = base_depth(assets_dir)
    top = float(np.percentile(ref[ref > 1], 95)) if (ref > 1).any() else 300.0
    fg = (a > 0.5).astype(np.uint8)
    # pillow: blurred silhouette (no ridge), steep only near the outline
    dt = cv2.distanceTransform(fg, cv2.DIST_L2, 5)
    pil = cv2.GaussianBlur(np.sqrt(np.clip(dt / 60.0, 0, 1)), (0, 0), 6) * 0.55 + cv2.GaussianBlur(fg.astype(np.float32), (0, 0), 70) * 0.45
    pil = pil / max(float(pil.max()), 1e-3)
    # plates between the line art
    lum = img.mean(2)
    lines = ((lum < 0.30) & (fg > 0)).astype(np.uint8)
    lines = cv2.dilate(lines, np.ones((3, 3), np.uint8))
    # 1.6.1: the rib lines drawn on the round green shorts are seams on one soft pouch, not separate plates
    # (one dome per rib gave stripes under the light)
    hs = cv2.cvtColor((np.clip(img, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    grn = ((hs[..., 0] > 25) & (hs[..., 0] < 50) & (hs[..., 1] > 60)).astype(np.uint8)
    grn = cv2.morphologyEx(grn, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    grn = cv2.morphologyEx(grn, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))   # big pouch only
    lines[cv2.erode(grn, np.ones((9, 9), np.uint8)) > 0] = 0
    reg = (fg > 0) & (lines == 0)
    n, L, S, _ = cv2.connectedComponentsWithStats(reg.astype(np.uint8), connectivity=4)
    bump = np.zeros((1024, 1024), np.float32)
    for i in range(1, n):
        ar = S[i, cv2.CC_STAT_AREA]
        if ar < 120:
            continue
        x, y, w, h = S[i, :4]
        sub = (L[y:y + h, x:x + w] == i).astype(np.uint8)
        d = cv2.distanceTransform(np.pad(sub, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
        hgt = min(1.0, math.sqrt(ar) / 160.0)
        if smooth:
            # 1.6.1 photo: a ROUND plate - a distance-transform dome is a pyramid (sharp crest along the middle of
            # every plate: hard light lines on the head / back shell). In-plate normalised blur of it removes the
            # crest; a soft bevel brings it down to the plate border (a rounded groove, no knife edge).
            sg = max(3.0, 0.22 * math.sqrt(ar))
            pad = int(3 * sg) + 2
            sp = np.pad(sub, pad).astype(np.float32); dp = np.pad(d, pad)
            u = cv2.GaussianBlur(dp * sp, (0, 0), sg) / np.maximum(cv2.GaussianBlur(sp, (0, 0), sg), 1e-4)
            u = u[pad:-pad, pad:-pad]
            u = cv2.GaussianBlur(u, (0, 0), sg * 0.5)
            bev = np.clip(d / max(5.0, 0.09 * math.sqrt(ar)), 0, 1)
            bev = bev * bev * (3 - 2 * bev)
            b = np.sqrt(np.clip(u / max(float(u[sub > 0].max()), 1.0), 0, 1)) * bev * hgt
        else:
            b = np.sqrt(d / max(float(d.max()), 1.0)) * hgt
        bump[y:y + h, x:x + w] = np.maximum(bump[y:y + h, x:x + w], b * sub)
    bump = cv2.GaussianBlur(bump, (0, 0), 4.0 if smooth else 2.0)
    D = (pil * 0.8 + bump * 0.2) * top
    D = np.where(fg > 0, np.maximum(D, 2.0), 0).astype(np.float32)
    if len(_VD) > 40:
        _VD.clear()
    _VD[key] = D
    return D


def _frame_depth(st, assets_dir):
    D = face_soft(base_depth(assets_dir))
    if R.body_kind(st) == 'base':
        return D
    back, front = R.arm_layers(st)
    fa = cv2.resize(front[..., 3], (1024, 1024), interpolation=cv2.INTER_AREA)
    ba = cv2.resize(back[..., 3], (1024, 1024), interpolation=cv2.INTER_AREA)
    arm = np.maximum(fa, ba * (D < 1).astype(np.float32))
    m = (arm > 0.5).astype(np.uint8)
    if m.sum() == 0:
        return D
    body_front = cv2.dilate(D, np.ones((41, 41), np.uint8))
    ref = np.where(D > 1, body_front, np.percentile(D[D > 1], 60))
    ref = cv2.GaussianBlur(ref, (0, 0), 40)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    tube = np.sqrt(np.clip(dt / 14.0, 0, 1)) * 22.0
    Darm = ref + 10.0 + tube
    w = cv2.GaussianBlur(arm, (0, 0), 1.0)
    return D * (1 - w) + Darm * w


def dome_depth(a, assets_dir):
    """special full drawings (no puppet geometry): soft dome from the silhouette"""
    m = (a > 0.5).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    ref = base_depth(assets_dir)
    top = float(np.percentile(ref[ref > 1], 95)) if (ref > 1).any() else 300.0
    return (np.sqrt(dt / max(dt.max(), 1.0)) * top).astype(np.float32)


_BA = {}


def special_photo_depth(a, assets_dir):
    """photo-style special (its own silhouette, but the same body): the character's real depth inside it.
    A silhouette dome gives huge flat sides -> a giant rim light / ghost cel bands on the photo texture."""
    if assets_dir not in _BA:
        b8 = cv2.imread(os.path.join(assets_dir, '_base.png'))[..., ::-1].copy()
        k = (passlib.build(b8, color_only=True)['alpha'] > 0.5).astype(np.uint8)
        _BA[assets_dir] = cv2.erode(k, np.ones((5, 5), np.uint8))
    known = _BA[assets_dir]
    D0 = face_soft(base_depth(assets_dir)).astype(np.float32)
    m = (a > 0.5).astype(np.uint8)
    idx = cv2.distanceTransformWithLabels(1 - known, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]
    ys, xs = np.nonzero(known)
    lut = np.zeros((idx.max() + 1, 2), np.int64); lut[idx[ys, xs]] = np.stack([ys, xs], 1)
    Df = D0[lut[idx, 0], lut[idx, 1]]                       # outside the body: nearest body depth,
    ease = np.sqrt(np.clip(cv2.distanceTransform(m, cv2.DIST_L2, 5) / 40.0, 0, 1))   # eased toward the edge
    D = np.where(known > 0, D0, Df * ease) * m
    return (cv2.GaussianBlur(D, (0, 0), 3) * m).astype(np.float32)


def build(rgb, a, st, assets_dir, special=False, color_only=False):
    """rgb: render_state() output (BGR float 0..1, full frame), a: alpha. -> passlib dict
    color_only: only what the colour passes need (no depth / normals) - same pixels, faster"""
    img8 = (np.clip(rgb * a[..., None] + (1 - a[..., None]) * 0.98, 0, 1) * 255).astype(np.uint8)[..., ::-1].copy()
    if color_only:
        P = passlib.build(img8, depth=None, eyes=None if special else R.xform_eyes(EYES, st), color_only=True)
        P['alpha'] = np.minimum(P['alpha'], a.astype(np.float32))
        return P
    if special == 'photo':
        D, ey = (special_photo_depth(a, assets_dir) if R.view_key(st) == ('34', 1.0) else dome_depth(a, assets_dir)), []
    else:
        if not special and not R.is_puppet_view(st):
            D, ey = frame_depth(st, assets_dir), R.xform_eyes(EYES, st)
        else:
            D, ey = (dome_depth(a, assets_dir) if special else frame_depth(st, assets_dir)), (None if special else R.xform_eyes(EYES, st))
    P = passlib.build(img8, depth=D, eyes=ey)
    P['alpha'] = np.minimum(P['alpha'], a.astype(np.float32))
    return P


def photo_swap(P, photo, classic, a):
    """photo style: geometry / regions / alpha come from the Classic frame (same shapes); the colour from
    the photo frame. Line art = only the strokes the photo frame still shows (eyes, brows, mouth, gloves)."""
    to8 = lambda x: (np.clip(x * a[..., None] + (1 - a[..., None]) * 0.98, 0, 1) * 255).astype(np.uint8)[..., ::-1].copy()
    p8 = to8(photo)
    P['src'] = p8
    # albedo: the photo texture with its large-scale (baked) shading replaced by the Classic albedo level,
    # so the After Effects light does the shading (no double shading, no washed-out lit side)
    lum = lambda x: x.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    m = (a > 0.5).astype(np.float32)
    def mblur(x, sg):
        return cv2.GaussianBlur(x * m, (0, 0), sg) / np.maximum(cv2.GaussianBlur(m, (0, 0), sg), 1e-3)
    ca = lum(P['albedo']); pl = lum(p8)
    gain = np.clip(mblur(ca, 4) / np.maximum(mblur(pl, 10), 1.0), 0.55, 1.35)
    if R.STYLE == 'photo':
        # 1.5.1: keep the photo's own tone and wet glints (the approved test picture); only a light correction
        gain = 1 + (gain - 1) * 0.3
    alb = np.clip(p8.astype(np.float32) * gain[..., None], 0, 255).astype(np.uint8)
    # 1.5: gloves / eye whites: the Classic albedo, no gain (the glove colour never changes)
    w = R.white_mask(classic)[..., None]
    alb = np.clip(alb * (1 - w) + P['albedo'].astype(np.float32) * w, 0, 255).astype(np.uint8)
    alb[a < 0.02] = 0
    P['albedo'] = alb
    same = (np.abs(photo - classic).max(2) < 0.06).astype(np.float32)
    P['line'] = P['line'] * cv2.GaussianBlur(same, (0, 0), 0.6)
    return P


def rim_edge_only(P, a):
    """1.5.1 Photo: the rim is an EDGE light - inside the body the rim normal turns to the camera."""
    m8 = (a > 0.5).astype(np.uint8)
    dist_in = cv2.distanceTransform(m8, cv2.DIST_L2, 5)
    ef = (0.25 + 0.75 * (1 - np.clip(cv2.GaussianBlur(dist_in, (0, 0), 2) / 45.0, 0, 1)))[..., None]
    Ns = P['normal_s'].copy()
    Ns[..., :2] *= ef
    Ns /= np.maximum(np.linalg.norm(Ns, axis=2, keepdims=True), 1e-6)
    P['normal_s'] = Ns.astype(np.float32)
    return P


def photo_geom(P, photo, classic, a, st, assets_dir):
    """1.5 photo geometry: the maps are built from the PHOTO texture (not from the Classic drawing):
      depth        = the character's volume (same body depth as Classic, arms as tubes)
      displacement = height from the photo texture: plate / segment forms (mid band) + pores (fine band)
      roughness    = glossy wet chitin + polished brass (1.5.1, like the approved test picture), matte fabric
      AO           = cavities of the photo texture (between plates, under segments)
    The drawn parts that keep their Classic look (eyes, brows, mouth, gloves) keep the Classic normals."""
    m8 = (a > 0.5).astype(np.uint8)
    fg = m8 > 0
    lum = (photo[..., 0] * 0.114 + photo[..., 1] * 0.587 + photo[..., 2] * 0.299).astype(np.float32)
    # masked blurs (no halo from the background)
    mf = m8.astype(np.float32)
    def mb(x, sg):
        return cv2.GaussianBlur(x * mf, (0, 0), sg) / np.maximum(cv2.GaussianBlur(mf, (0, 0), sg), 1e-3)
    from . import photo as PH
    mn_ = np.minimum(np.minimum(photo[..., 0], photo[..., 1]), photo[..., 2])
    mx_ = np.maximum(np.maximum(photo[..., 0], photo[..., 1]), photo[..., 2])
    white = (mn_ > 0.6) & (mx_ - mn_ < 0.2)                     # gloves, eye whites, teeth
    feat = (white | ((PH.LAST_K > 0) if PH.LAST_K is not None else False)) & fg
    feat = cv2.dilate(feat.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    lb = np.where(feat, mb(lum, 6), lum)                  # features do not displace the skin around them
    # 1.5.1: smooth glossy plates like the test picture: the plate forms come from a SMOOTHED texture (the pores and
    # speckles are colour, not bumps - bumpy normals look like hammered metal under a glossy light)
    # the photo's own baked glints are light, not shape: clip them before deriving height (else glint-on-glint)
    lb = np.minimum(lb, mb(lb, 6) + 0.04)
    ls = cv2.bilateralFilter(lb.astype(np.float32), 9, 0.08, 4)
    h_mid = mb(ls, 4.0) - mb(ls, 22)                      # plate edges, segment rolls
    h_fine = lb - mb(lb, 2.0)                             # pores (tiny dents only)
    # volume (depth) exactly as the Classic passes, rim roll-off from the silhouette
    D = frame_depth(st, assets_dir)
    dv = D[fg]
    if dv.size:
        D = (D - np.percentile(dv, 1)) / max(1e-3, np.percentile(dv, 99.5) - np.percentile(dv, 1))
    D = cv2.bilateralFilter((np.clip(D, 0, 1.05) * m8).astype(np.float32), 9, 0.05, 3)
    dist_in = cv2.distanceTransform(m8, cv2.DIST_L2, 5)
    roll = np.sqrt(np.clip(dist_in / 35.0, 0, 1)) * 35.0
    Hd = D * 475.0 + roll * 0.9
    H = Hd + np.clip(h_mid, -0.2, 0.2) * 28.0 + np.clip(h_fine, -0.12, 0.0) * 2.0
    H = cv2.GaussianBlur(H, (0, 0), 1.2)
    gx = cv2.Sobel(H, cv2.CV_32F, 1, 0, ksize=3) / 8; gy = cv2.Sobel(H, cv2.CV_32F, 0, 1, ksize=3) / 8
    N = np.dstack([-gx, gy, np.ones_like(gx)]); N /= np.linalg.norm(N, axis=2, keepdims=True)
    N[~fg] = [0, 0, 1]
    w = cv2.GaussianBlur(feat.astype(np.float32), (0, 0), 1.0)[..., None]
    Nn = P['normal'] * w + N * (1 - w)
    Nn /= np.maximum(np.linalg.norm(Nn, axis=2, keepdims=True), 1e-6)
    P['normal'] = Nn.astype(np.float32)
    P['height'] = H
    # rim normal: the smooth photo volume only (the Classic one carries the cartoon vest highlight shapes)
    Hs = cv2.GaussianBlur(Hd, (0, 0), 3.0)
    sx = cv2.Sobel(Hs, cv2.CV_32F, 1, 0, ksize=3) / 8; sy = cv2.Sobel(Hs, cv2.CV_32F, 0, 1, ksize=3) / 8
    # a rim is an EDGE light: inside the body the rim normal faces the camera (no broad washed patches on the vest)
    ef = 0.25 + 0.75 * (1 - np.clip(cv2.GaussianBlur(dist_in, (0, 0), 2) / 45.0, 0, 1))
    Ns = np.dstack([-sx * ef, sy * ef, np.ones_like(sx)]); Ns /= np.linalg.norm(Ns, axis=2, keepdims=True)
    Ns[~fg] = [0, 0, 1]
    if 'normal_s' in P:
        Ns = P['normal_s'] * w + Ns * (1 - w)
        Ns /= np.maximum(np.linalg.norm(Ns, axis=2, keepdims=True), 1e-6)
    P['normal_s'] = Ns.astype(np.float32)
    # AO from the cavities of the photo texture (soft, never black)
    cav = np.clip((mb(lb, 6) - lb) / 0.18, 0, 1)
    ao = np.clip(1 - 0.45 * cv2.GaussianBlur(cav, (0, 0), 1.5), 0.6, 1)
    P['ao'] = np.where(feat, 1 - (1 - P['ao']) * 0.35, ao).astype(np.float32)
    # roughness -> gloss alpha (the light's highlight strength): matte everywhere
    hsv = cv2.cvtColor((np.clip(photo, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[..., 0].astype(np.float32) * 2, hsv[..., 1] / 255.0, hsv[..., 2] / 255.0
    brass = (hue >= 30) & (hue <= 50) & (sat > 0.4) & (val > 0.58)
    green = (hue > 50) & (hue < 150) & (sat > 0.15)
    # 1.5.1: the vest / sleeves from the clean Classic drawing (the photo vest has light flecks that are not 'green')
    hc = cv2.cvtColor((np.clip(classic, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    gc = ((hc[..., 0].astype(np.float32) * 2 > 50) & (hc[..., 0].astype(np.float32) * 2 < 150) & (hc[..., 1] > 40)).astype(np.uint8)
    gc = cv2.morphologyEx(gc, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    green = green | (gc > 0)
    brass = brass & ~(cv2.dilate(green.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & (val > 0.6)
    # 1.5.1: GLOSSY wet chitin like the approved test picture (low roughness); the vest stays matte fabric
    rough = np.full(lum.shape, 0.08, np.float32)          # chitin: wet gloss
    rough[green] = 0.95                                    # fabric
    rough[brass] = 0.05                                    # watch: polished metal
    rough[feat] = 0.55                                     # drawn eyes / gloves: a soft cartoon sheen
    rough = cv2.GaussianBlur(rough, (0, 0), 1.5)
    P['rough'] = rough
    P['gloss'] = np.clip((1 - rough) * 1.1, 0, 1).astype(np.float32)
    return P


def _imwrite(path, img):
    """write next to the target, then rename: a stopped run never leaves a half-written picture"""
    tmp = f'{path[:-4]}.{os.getpid()}.tmp.png'
    if not cv2.imwrite(tmp, img):
        raise IOError(f'could not write {path}')
    os.replace(tmp, path)


def _rgba8(path, rgb, a):
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    if rgb.ndim == 2:
        rgb = np.dstack([rgb] * 3)
    _imwrite(path, np.dstack([rgb[..., ::-1], (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)]))


def _normal16(path, n, a):
    rgb = np.clip((n * 0.5 + 0.5) * 65535, 0, 65535).astype(np.uint16)
    _imwrite(path, np.dstack([rgb[..., ::-1], (np.clip(a, 0, 1) * 65535).astype(np.uint16)]))


COLOR_PASSES = ['C_original', 'C_albedo', 'C_line']
GEOM_PASSES = ['G_ao', 'G_normal', 'G_normal_smooth', 'G_gloss']


def save_color(P, out_dir, idx):
    a = P['alpha']
    f = lambda n: os.path.join(out_dir, n, f'{n}_{idx + 1:05d}.png')
    _rgba8(f('C_original'), P['src'], a)
    _rgba8(f('C_albedo'), P['albedo'], a)
    _rgba8(f('C_line'), np.zeros_like(P['src']) + [22, 14, 11], P['line'] * a)


def save_geom(P, out_dir, idx):
    a = P['alpha']
    f = lambda n: os.path.join(out_dir, n, f'{n}_{idx + 1:05d}.png')
    _rgba8(f('G_ao'), P['ao'] * 255, a)
    _normal16(f('G_normal'), P['normal'], a)
    _rgba8(f('G_normal_smooth'), (P['normal_s'] * 0.5 + 0.5) * 255, a)
    _rgba8(f('G_gloss'), np.full_like(P['src'], 255), P['gloss'] * a)
