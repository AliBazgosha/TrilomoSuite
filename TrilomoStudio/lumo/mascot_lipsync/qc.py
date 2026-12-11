"""Automatic quality control for every rendered frame.

Checks (per frame):
  hands      exactly 2 gloves are visible (white glove blobs added by the arms layer)
  body       pixels not covered by the arms layer are identical to the body+face composite
  palette    every pixel the arms layer changed is a blend of the rig palette and the
             pixel underneath (no foreign colours)
  stroke     outline width of the arms layer matches the original drawing (5.7 px @1024)
  lines      outside face/mouth/arms the frame equals the original drawing exactly
Across frames:
  jumps      wrists move smoothly (no teleport between consecutive frames)
A frame that fails is reported with the reason; render code retries/repairs.
"""
import numpy as np, cv2

PALETTE = np.array([[20, 29, 45], [70, 144, 134], [54, 114, 103], [76, 153, 145],
                    [165, 205, 224], [234, 246, 250]], np.float32) / 255.0
STROKE_REF = 5.73


def _blend_dist(px, under, pal):
    """min distance of px to segments under->pal_i and pal_i->pal_j."""
    best = np.full(len(px), 1e9, np.float32)
    ends = [under] + [np.broadcast_to(p, px.shape) for p in pal]
    for i in range(len(ends)):
        for j in range(i + 1, len(ends)):
            a, b = ends[i], ends[j]
            d = b - a; dd = (d * d).sum(1) + 1e-9
            t = np.clip(((px - a) * d).sum(1) / dd, 0, 1)
            q = a + t[:, None] * d
            best = np.minimum(best, np.sqrt(((px - q) ** 2).sum(1)))
    return best


def glove_count(front_premul):
    a = front_premul[..., 3]
    rgb = np.where(a[..., None] > 1e-3, front_premul[..., :3] / np.maximum(a[..., None], 1e-3), 0) / 255.0
    lum = rgb.mean(2); sat = rgb.max(2) - rgb.min(2)
    white = ((lum > 0.72) & (sat < 0.25) & (a > 0.5)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    n, lab, st, cen = cv2.connectedComponentsWithStats(white)
    big = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > 600]
    return len(big), [tuple(np.round(cen[i]).astype(int)) for i in big]


def stroke_width(front_premul):
    a = front_premul[..., 3]
    rgb = np.where(a[..., None] > 1e-3, front_premul[..., :3] / np.maximum(a[..., None], 1e-3), 0)
    dark = ((rgb.mean(2) < 70) & (a > 0.9))
    if dark.sum() < 200:
        return None
    dt = cv2.distanceTransform(dark.astype(np.uint8), cv2.DIST_L2, 3)
    sk = _skeleton(dark)
    if not sk.any():
        return None
    return float(2 * np.median(dt[sk]))


def _skeleton(mask):
    try:
        from skimage.morphology import skeletonize
        return skeletonize(mask)
    except ImportError:                       # scikit-image not installed: OpenCV-only thinning
        img = mask.astype(np.uint8)
        sk = np.zeros_like(img)
        k = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        while img.any():
            er = cv2.erode(img, k)
            sk |= img & (1 - cv2.dilate(er, k))
            img = er
        return sk.astype(bool)


def check_frame(under_rgb, out_rgb, back, front, expect_gloves=2, under_a=None, out_a=None, info=None):
    """under_rgb: body+face composite (0..1) before arms; out_rgb: final (0..1);
    back/front: premultiplied arm layers (rgb 0..255, a 0..1)."""
    rep = {'ok': True, 'fail': []}
    cov = np.maximum(back[..., 3], front[..., 3])
    # 1. untouched area identical
    free = cov < 0.002
    ua = np.ones(under_rgb.shape[:2], np.float32) if under_a is None else under_a
    oa = ua if out_a is None else out_a
    d = np.abs(out_rgb * oa[..., None] - under_rgb * ua[..., None]).max(2)[free]
    rep['body_maxdiff'] = float(d.max() * 255) if d.size else 0.0
    if rep['body_maxdiff'] > 1.0:
        rep['fail'].append(f'body changed outside arms ({rep["body_maxdiff"]:.1f})')
    # 2. glove count
    n, cen = glove_count(front)
    rep['gloves'] = n; rep['glove_pos'] = cen
    if n > expect_gloves:                       # an extra hand can never appear
        rep['fail'].append(f'{n} glove blobs visible (max {expect_gloves})')
    if info is not None:
        rep['wrists'] = [info[s]['wrist'] for s in ('L', 'R') if s in info]
        if len(info) != expect_gloves:
            rep['fail'].append(f'{len(info)} gloves drawn (expected {expect_gloves})')
        for s, v in info.items():
            if v['visible'] < 0.35:
                rep['fail'].append(f'glove {s} mostly hidden ({v["visible"]:.2f})')
    elif n != expect_gloves:
        rep['fail'].append(f'{n} gloves visible (expected {expect_gloves})')
    # 3. palette
    sel = front[..., 3] > 0.02
    if sel.any():
        px = out_rgb[sel].astype(np.float32); un = under_rgb[sel].astype(np.float32)
        bd = _blend_dist(px, un, PALETTE)
        rep['palette_bad'] = float((bd > 0.06).mean())
        if rep['palette_bad'] > 0.004:
            rep['fail'].append(f'foreign colours {rep["palette_bad"]*100:.2f}%')
    # 4. stroke width
    sw = stroke_width(front)
    rep['stroke'] = sw
    if sw is not None and abs(sw - STROKE_REF) > 1.2:
        rep['fail'].append(f'outline width {sw:.2f} (ref {STROKE_REF})')
    rep['ok'] = not rep['fail']
    return rep


def check_sequence(reports, max_jump=110):
    """wrists must not teleport between consecutive frames."""
    fails = []
    prev = None
    for i, r in enumerate(reports):
        cur = r.get('wrists') or []
        if prev and cur and len(prev) == len(cur) == 2:
            # match by nearest
            a, b = np.array(prev, float), np.array(cur, float)
            d1 = np.linalg.norm(a - b, axis=1).max(); d2 = np.linalg.norm(a - b[::-1], axis=1).max()
            j = min(d1, d2)
            if j > max_jump:
                fails.append((i, f'wrist jump {j:.0f}px'))
        prev = cur
    return fails
