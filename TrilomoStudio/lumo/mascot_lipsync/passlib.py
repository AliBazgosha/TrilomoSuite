"""
passlib.py — builds all relight passes for ANY drawing of the mascot (any resolution).
  build(img_rgb_uint8) -> dict of arrays   |   save_passes(dict, out_dir, frame_name=None)

v2.1 changes:
  * eyes: each eyeball (white + pupil + lids) is ONE sphere (no separate volume for the pupil)
  * painted details (blush) are kept in the albedo
"""
import cv2, numpy as np, os

def depth_of(img_rgb):
    raise RuntimeError("passlib: a depth map is required (mascot_lipsync.passes supplies it)")

def find_eyes(img_rgb, fg):
    """Two eyeballs = the pair of strongest circles in the head area with similar height.
    Always detected at 1024 px (stable across resolutions), then scaled back."""
    k = img_rgb.shape[0] / 1024.0
    if abs(k - 1) > 1e-3:
        small = cv2.resize(img_rgb, (1024, 1024), interpolation=cv2.INTER_AREA)
        return [(x * k, y * k, r * k) for x, y, r in find_eyes(small, None)]
    S = img_rgb.shape[0]
    g = cv2.medianBlur(cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY), 5)
    y0, y1, x0, x1 = int(S * .15), int(S * .50), int(S * .18), int(S * .80)
    cs = cv2.HoughCircles(g[y0:y1, x0:x1], cv2.HOUGH_GRADIENT, dp=1.2, minDist=S * 0.12, param1=120, param2=32,
                          minRadius=int(S * 0.035), maxRadius=int(S * 0.085))
    if cs is None: return []
    cs = [(x + x0, y + y0, r) for x, y, r in cs[0][:8]]
    best = None
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            a, b = cs[i], cs[j]
            dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
            if S * 0.13 < dx < S * 0.30 and dy < S * 0.04 and S * 0.20 < (a[1] + b[1]) / 2 < S * 0.40:
                score = i + j
                if best is None or score < best[0]: best = (score, [a, b])
    return best[1] if best else []

def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def build(img_rgb, depth=None, eyes=None, color_only=False):
    """eyes: optional [(x, y, r), ...] override (closed-eye drawings: reuse the open-eye key)
    color_only: skip the geometry (normals / height) - for the colour passes, which do not use them"""
    src = img_rgb.astype(np.float32)
    H, W, _ = src.shape
    s = W / 2048.0                                              # all pixel constants were tuned at 2048
    lum = src @ np.array([0.299, 0.587, 0.114], np.float32)
    hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    hue, sat, val = hsv[..., 0] * 2, hsv[..., 1] / 255, hsv[..., 2] / 255

    # ---- alpha
    bgc = ((lum > 222) & (np.maximum(np.maximum(src[..., 0], src[..., 1]), src[..., 2]) - np.minimum(np.minimum(src[..., 0], src[..., 1]), src[..., 2]) < 28)).astype(np.uint8)
    n, lab = cv2.connectedComponents(bgc, connectivity=4)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fg = (~np.isin(lab, list(border))).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cnts, _ = cv2.findContours(fg, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    keep = np.zeros_like(fg)
    cv2.drawContours(keep, [c for c in cnts if cv2.contourArea(c) > 400 * s * s], -1, 1, -1)
    fg = fg & keep
    alpha = np.clip((cv2.GaussianBlur(fg.astype(np.float32), (0, 0), max(0.5, 0.8 * s)) - 0.15) / 0.7, 0, 1)
    fgb = fg.astype(bool)
    dist_in = cv2.distanceTransform(fg, cv2.DIST_L2, 5)

    # ---- line art
    line = np.clip((100 - lum) / 45, 0, 1) * fg
    line = np.maximum(line, (dist_in < 3 * s + 0.5).astype(np.float32) * fg)
    line_hard = (lum < 92) & fgb

    # ---- regions
    sep = cv2.dilate(line_hard.astype(np.uint8), np.ones((3, 3), np.uint8))
    interior = (fgb & (sep == 0) & (dist_in > 2 * s)).astype(np.uint8)
    nreg, reg, stats, _ = cv2.connectedComponentsWithStats(interior, connectivity=4)

    green = (hue > 55) & (hue < 110) & (sat > 0.22)
    gold = (hue >= 30) & (hue <= 55) & (sat > 0.45) & (val > 0.55)
    cream = (sat < 0.30) & (val > 0.62)

    albedo = np.zeros_like(src); gloss = np.zeros((H, W), np.float32); L_reg = np.zeros((H, W), np.float32)
    for i in range(1, nreg):                      # each region only inside its bounding box (same result, ~20x faster)
        bx, by, bw, bh = stats[i, 0], stats[i, 1], stats[i, 2], stats[i, 3]
        ys_, xs_ = slice(by, by + bh), slice(bx, bx + bw)
        m = reg[ys_, xs_] == i
        pix = src[ys_, xs_][m]; l = lum[ys_, xs_][m]
        lo, hi_ = np.percentile(l, 30), np.percentile(l, 70)
        band = pix[(l >= lo) & (l <= hi_)]
        base = np.median(band if len(band) else pix, axis=0)
        albedo[ys_, xs_][m] = base
        L_reg[ys_, xs_][m] = base @ np.array([0.299, 0.587, 0.114])
        gr, gd, cr = green[ys_, xs_][m].mean(), gold[ys_, xs_][m].mean(), cream[ys_, xs_][m].mean()
        gloss[ys_, xs_][m] = 1.0 if gd > 0.5 else 0.35 if cr > 0.5 else 0.8 if gr > 0.5 else 1.0
    known = interior
    idx = cv2.distanceTransformWithLabels(1 - known, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]
    ys, xs = np.nonzero(known)
    lut = np.zeros((idx.max() + 1, 2), np.int64); lut[idx[ys, xs]] = np.stack([ys, xs], 1)
    ny_, nx_ = lut[idx, 0], lut[idx, 1]
    unk = known == 0
    albedo[unk] = albedo[ny_, nx_][unk]; gloss[unk] = gloss[ny_, nx_][unk]

    # ---- keep painted details: blush (pink, clearly different hue from the orange shell)
    blush = (((hue < 8) | (hue > 320)) & (sat > 0.2) & (sat < 0.65) & (val > 0.72) & fgb).astype(np.float32)
    blush = cv2.GaussianBlur(cv2.dilate(blush, np.ones((3, 3), np.uint8)), (0, 0), 2 * s + 0.5)
    blush = np.clip(blush * 1.5, 0, 1)
    albedo = albedo * (1 - blush[..., None]) + src * blush[..., None]
    gloss = gloss * (1 - blush * 0.6)

    # ---- AO from the artist's darker shapes
    dark = np.clip((L_reg - lum) / np.maximum(L_reg, 1), 0, 1) * interior
    dark = np.where(lum < L_reg - 18, dark, 0)
    ao = np.clip(1 - cv2.GaussianBlur(dark.astype(np.float32), (0, 0), 3 * s) * 0.9, 0.45, 1)
    albedo[~fgb] = 0

    if color_only:
        return dict(src=img_rgb, albedo=np.clip(albedo, 0, 255).astype(np.uint8), alpha=alpha, line=line.astype(np.float32),
                    ao=ao.astype(np.float32), gloss=gloss)
    # ---- normals: depth (volume) + per-region domes (segments) + rim roll-off + EYE SPHERES
    D = depth_of(img_rgb) if depth is None else depth
    dv = D[fgb]; D = (D - np.percentile(dv, 1)) / (np.percentile(dv, 99.5) - np.percentile(dv, 1))
    D = cv2.bilateralFilter((np.clip(D, 0, 1.05) * fg).astype(np.float32), 9, 0.05, 6 * s)
    dt = cv2.distanceTransform(interior, cv2.DIST_L2, 5)
    dome = np.zeros((H, W), np.float32)
    for i in range(1, nreg):
        if stats[i, cv2.CC_STAT_AREA] < 150 * s * s: continue
        bx, by, bw, bh = stats[i, 0], stats[i, 1], stats[i, 2], stats[i, 3]
        ys_, xs_ = slice(by, by + bh), slice(bx, bx + bw)
        m = reg[ys_, xs_] == i; dtm = dt[ys_, xs_][m]; mx = dtm.max()
        t = dtm / (mx + 1e-6)
        dome[ys_, xs_][m] = np.sqrt(np.clip(1 - (1 - t) ** 2, 0, 1)) * min(mx, 45.0 * s)
    dome = cv2.GaussianBlur(dome, (0, 0), 2.0 * s + 0.3)
    R = 70.0 * s
    roll = np.sqrt(np.clip(dist_in / R, 0, 1)) * R
    Hpx = D * 950.0 * s + dome * 0.45 + roll * 0.9

    eyes = find_eyes(img_rgb, fg) if eyes is None else eyes
    eye_mask = np.zeros((H, W), np.float32)
    for (ex, ey, er) in eyes:
        er = er * 1.04
        # only the eyeball's square changes (outside it w = 0): same result as the full frame, much faster
        y0_, y1_ = max(0, int(np.floor(ey - er)) - 2), min(H, int(np.ceil(ey + er)) + 3)
        x0_, x1_ = max(0, int(np.floor(ex - er)) - 2), min(W, int(np.ceil(ex + er)) + 3)
        if y1_ <= y0_ or x1_ <= x0_:
            continue
        yy, xx = np.mgrid[y0_:y1_, x0_:x1_].astype(np.float32)
        rr = np.sqrt((xx - ex) ** 2 + (yy - ey) ** 2) / er
        inside = rr < 1
        Hc = Hpx[y0_:y1_, x0_:x1_]
        sphere = np.sqrt(np.clip(1 - rr ** 2, 0, 1)) * er * 0.9         # one ball, pupil included
        base_h = np.median(Hc[inside & (rr > 0.9)]) if (inside & (rr > 0.9)).any() else Hc[inside].mean()
        w = smoothstep(1.0, 0.85, rr)                                    # soft blend at the eyeball edge
        Hpx[y0_:y1_, x0_:x1_] = Hc * (1 - w) + (base_h + sphere) * w
        eye_mask[y0_:y1_, x0_:x1_] = np.maximum(eye_mask[y0_:y1_, x0_:x1_], w)
    Hpx = cv2.GaussianBlur(Hpx, (0, 0), 1.5 * s + 0.2)

    def normals(h):
        gx = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8; gy = cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8
        N = np.dstack([-gx, gy, np.ones_like(gx)]); N /= np.linalg.norm(N, axis=2, keepdims=True)
        N[~fgb] = [0, 0, 1]; return N
    N = normals(Hpx)
    Ns = normals(cv2.GaussianBlur(D * 950.0 * s + roll * 0.9, (0, 0), 6 * s))
    return dict(src=img_rgb, albedo=np.clip(albedo, 0, 255).astype(np.uint8), alpha=alpha, line=line.astype(np.float32),
                ao=ao.astype(np.float32), gloss=gloss, normal=N.astype(np.float32), normal_s=Ns.astype(np.float32),
                height=Hpx, eyes=eyes, eye_mask=eye_mask)

def _save(path, rgb, a=None):
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    if rgb.ndim == 2: rgb = np.dstack([rgb] * 3)
    img = rgb if a is None else np.dstack([rgb, (np.clip(a, 0, 1) * 255).astype(np.uint8)])
    cv2.imwrite(path, img[..., [2, 1, 0, 3]] if img.shape[2] == 4 else img[..., ::-1])
def _save16(path, n, a):
    rgb = np.clip((n * 0.5 + 0.5) * 65535, 0, 65535).astype(np.uint16)
    cv2.imwrite(path, np.dstack([rgb[..., ::-1], (np.clip(a, 0, 1) * 65535).astype(np.uint16)]))

PASS_NAMES = ['00_original_cutout', '01_albedo_flat', '02_lineart', '03_ao', '04_normal', '05_normal_smooth', '06_gloss_alpha']

def save_passes(P, out_dir, frame=None):
    """frame=None -> out_dir/<pass>.png (still)   frame=int -> out_dir/<pass>/<pass>_0001.png (sequence)"""
    def path(name):
        if frame is None:
            os.makedirs(out_dir, exist_ok=True); return os.path.join(out_dir, name + '.png')
        d = os.path.join(out_dir, name); os.makedirs(d, exist_ok=True)
        return os.path.join(d, f'{name}_{frame:04d}.png')
    a = P['alpha']
    _save(path('00_original_cutout'), P['src'], a)
    _save(path('01_albedo_flat'), P['albedo'], a)
    _save(path('02_lineart'), np.zeros_like(P['src']) + [22, 14, 11], P['line'] * a)
    _save(path('03_ao'), P['ao'] * 255, a)
    _save16(path('04_normal'), P['normal'], a)
    _save(path('05_normal_smooth'), (P['normal_s'] * 0.5 + 0.5) * 255, a)      # 8-bit is enough for the rim
    _save(path('06_gloss_alpha'), np.full_like(P['src'], 255), P['gloss'] * a)
