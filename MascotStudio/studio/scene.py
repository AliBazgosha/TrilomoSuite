"""Mascot Studio 1.10 - the picture behind Lumo: light, grain, focus (local, OpenCV) + cutting objects that stand in front.
All coordinates in / out: 0..1 of the picture (x of the width, y of the height)."""
import math
import cv2
import numpy as np

DRAW_H = 805.0          # Lumo's drawing height in the 1024 canvas (feet 921 - top 116)


def decode(jpg_bytes):
    im = cv2.imdecode(np.frombuffer(jpg_bytes, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise IOError('cannot decode the background frame')
    return im


def _lum(im):
    return cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0


def light(im):
    """where the light comes from (in the picture plane) + its colour.
    angle: degrees, 0 = from the right, 90 = from the top, 180 = from the left (counter-clockwise, like the AE angle)."""
    h, w = im.shape[:2]
    L = cv2.GaussianBlur(_lum(im), (0, 0), max(2.0, w / 120.0))
    thr = np.quantile(L, 0.95)
    m = (L >= thr).astype(np.float32) * (L - thr + 1e-3)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    s = m.sum()
    cx, cy = (float((m * xx).sum() / s), float((m * yy).sum() / s)) if s > 0 else (w / 2, 0)
    # the brightest area vs the middle of the picture; light from above when it is near the middle
    dx, dy = (cx - w / 2) / (w / 2), (h / 2 - cy) / (h / 2)
    if math.hypot(dx, dy) < 0.12:
        dx, dy = 0.0, 1.0
    ang = math.degrees(math.atan2(dy, dx)) % 360
    # colour: the brightest 2 % (not clipped white), normalised so the strongest channel is 1
    flat = im.reshape(-1, 3).astype(np.float32) / 255.0
    lum = flat.mean(1)
    sel = flat[(lum >= np.quantile(lum, 0.98)) & (flat.max(1) < 0.995)]
    if len(sel) < 20:
        sel = flat[lum >= np.quantile(lum, 0.98)]
    c = sel.mean(0)[::-1] if len(sel) else np.array([1, 1, 1], np.float32)     # BGR -> RGB
    c = c / max(1e-3, c.max())
    c = 0.35 + 0.65 * c                                                            # a hint of colour, never a filter
    contrast = float(np.quantile(L, 0.95) - np.quantile(L, 0.10))
    return {'angle': round(ang, 1), 'color': [round(float(v), 3) for v in c], 'hard': round(min(1.0, max(0.0, (contrast - 0.2) / 0.6)), 2),
            'src': 'local'}


def grain(im):
    """noise level in flat areas (8-bit units at this picture size) -> slider 0..100"""
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    hf = g - cv2.GaussianBlur(g, (0, 0), 1.0)
    gx, gy = cv2.Sobel(cv2.GaussianBlur(g, (0, 0), 2), cv2.CV_32F, 1, 0), cv2.Sobel(cv2.GaussianBlur(g, (0, 0), 2), cv2.CV_32F, 0, 1)
    flat = np.hypot(gx, gy) < np.quantile(np.hypot(gx, gy), 0.35)
    flat &= (g > 20) & (g < 235)
    v = hf[flat] if flat.sum() > 500 else hf.ravel()
    sigma = float(1.4826 * np.median(np.abs(v - np.median(v))))
    return {'sigma': round(sigma, 2), 'pct': int(round(min(100, max(0, (sigma - 0.6) * 22))))}


def sharp_map(im, n=24):
    """local detail (Laplacian energy) on an n x m grid, 0..1 of the sharpest cell"""
    g = _lum(im)
    lap = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 0.7), cv2.CV_32F))
    h, w = g.shape
    m = max(2, int(round(n * h / w)))
    e = cv2.resize(lap, (n, m), interpolation=cv2.INTER_AREA)
    tex = cv2.resize(cv2.GaussianBlur(g, (0, 0), 3), (n, m), interpolation=cv2.INTER_AREA)
    return e / max(1e-6, float(np.quantile(e, 0.97))), tex


def blur_at(im, x, y):
    """how soft the picture is around a point -> blur radius as a part of the picture HEIGHT (0 = sharp; the app turns it
    into comp pixels with the size of the background layer). Plain walls / floors without texture count as sharp."""
    e, _ = sharp_map(im)
    m, n = e.shape
    i, j = min(m - 1, max(0, int(y * m))), min(n - 1, max(0, int(x * n)))
    win = e[max(0, i - 2):i + 1, max(0, j - 1):j + 2]          # the floor around the feet, a little above
    g = _lum(im); h, w = g.shape
    y0, y1 = int(max(0, (y - 0.12)) * h), int(min(1, y + 0.02) * h)
    x0, x1 = int(max(0, x - 0.06) * w), int(min(1, x + 0.06) * w)
    patch = g[y0:y1, x0:x1]
    textured = patch.size and float(patch.std()) > 0.045
    local = float(np.max(win)) if win.size else 1.0
    if not textured or local >= 0.55:
        return 0.0
    sig = 2.2 * math.sqrt(max(0.0, 0.55 / max(local, 0.04) - 1))     # Laplacian energy falls ~1/sigma^2
    return round(min(0.012, sig / max(1, im.shape[0])), 5)


def analyze_local(im):
    return {'light': light(im), 'grain': grain(im), 'w': im.shape[1], 'h': im.shape[0]}


def cut(im, boxes, iters=4):
    """GrabCut inside each box (0..1) -> mask uint8 (255 = in front), the size of im"""
    h, w = im.shape[:2]
    out = np.zeros((h, w), np.uint8)
    for b in boxes or []:
        x0, y0, x1, y1 = [float(v) for v in b[:4]]
        x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
        X0, Y0, X1, Y1 = int(x0 * w), int(y0 * h), int(math.ceil(x1 * w)), int(math.ceil(y1 * h))
        X0, Y0 = max(0, X0), max(0, Y0); X1, Y1 = min(w, X1), min(h, Y1)
        if X1 - X0 < 6 or Y1 - Y0 < 6:
            continue
        # a wide margin around the box gives GrabCut real background to learn from
        pad = int(0.5 * max(X1 - X0, Y1 - Y0)) + 4
        cx0, cy0, cx1, cy1 = max(0, X0 - pad), max(0, Y0 - pad), min(w, X1 + pad), min(h, Y1 + pad)
        crop = im[cy0:cy1, cx0:cx1]
        mask = np.full(crop.shape[:2], cv2.GC_BGD, np.uint8)
        rx, ry = X0 - cx0, Y0 - cy0
        mask[ry:ry + (Y1 - Y0), rx:rx + (X1 - X0)] = cv2.GC_PR_FGD
        # boxes on the frame edge have little outside: inside pixels whose colour looks more like the outside start as
        # "probably background" (floor / wall behind a plant), the rest as "probably the object"
        try:
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            outm = (mask == cv2.GC_BGD).astype(np.uint8)
            if outm.sum() > 200:
                ho = cv2.calcHist([hsv], [0, 1], outm, [30, 32], [0, 180, 0, 256]); cv2.normalize(ho, ho, 0, 255, cv2.NORM_MINMAX)
                hi = cv2.calcHist([hsv], [0, 1], 1 - outm, [30, 32], [0, 180, 0, 256]); cv2.normalize(hi, hi, 0, 255, cv2.NORM_MINMAX)
                bo = cv2.calcBackProject([hsv], [0, 1], ho, [0, 180, 0, 256], 1).astype(np.float32)
                bi = cv2.calcBackProject([hsv], [0, 1], hi, [0, 180, 0, 256], 1).astype(np.float32)
                mask[(bo > bi) & (mask == cv2.GC_PR_FGD)] = cv2.GC_PR_BGD
            if not (mask == cv2.GC_PR_FGD).any():
                mask[ry:ry + (Y1 - Y0), rx:rx + (X1 - X0)] = cv2.GC_PR_FGD
            bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
            cv2.grabCut(crop, mask, None, bgd, fgd, max(iters, 6), cv2.GC_INIT_WITH_MASK)
            m = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        except cv2.error:
            m = np.zeros(crop.shape[:2], np.uint8); m[ry:ry + (Y1 - Y0), rx:rx + (X1 - X0)] = 255
        # clean: biggest parts only, small holes closed
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        if n > 1:
            big = st[1:, cv2.CC_STAT_AREA].max()
            keep = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= max(30, 0.08 * big)]
            m = np.isin(lab, keep).astype(np.uint8) * 255
        out[cy0:cy1, cx0:cx1] = np.maximum(out[cy0:cy1, cx0:cx1], m)
    return out


def full_size_mask(mask, w, h):
    """the edited mask (app size) -> the size of the background source, soft 1-2 px edge"""
    m = cv2.resize(mask, (int(w), int(h)), interpolation=cv2.INTER_LINEAR)
    k = max(0.6, 0.8 * w / max(1, mask.shape[1]))
    return cv2.GaussianBlur(m, (0, 0), k)
