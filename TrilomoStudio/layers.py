"""Trilomo 1.1 (phase 11.1) - layer kit: every shot -> transparent subject, clean background plate, face sticker layers.

  * chroma_key(img)        green / blue / magenta screen -> alpha + despill (the key colour is measured on the border)
  * pick_key(img, alpha)   which screen colour the subject does NOT contain (a green frog gets blue)
  * find_face(rgba)        our style puts flat 2D stickers on a photoreal face: big white eyes with a thick black outline,
                           black pupils, thick black brows, a one-line mouth -> they are found by shape, no AI needed
  * face_layers(...)       each sticker becomes its own layer; the skin under it is repaired (base layer)
  * clean_plate(img, a)    local fallback background when there is no environment plate / Flow loop / AI clean plate

Pure numpy + Pillow; OpenCV is used when present (faster, better inpaint) and never required.
"""
import os, sys, json, math
import numpy as np
from PIL import Image, ImageFilter

try:
    import cv2                                  # optional
except Exception:                               # pragma: no cover
    cv2 = None

KEYS = {'green': (0, 177, 64), 'blue': (0, 71, 187), 'magenta': (255, 0, 255)}
KEY_HEX = {'green': '#00B140', 'blue': '#0047BB', 'magenta': '#FF00FF'}


# ---------------------------------------------------------------- io
def load(path, mode='RGBA'):
    return np.asarray(Image.open(path).convert(mode)).copy()


def save(arr, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.fromarray(arr.astype(np.uint8)).save(path)
    return path


def _ycc(rgb):
    r, g, b = [rgb[..., i].astype(np.float32) for i in range(3)]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return y, (b - y) * 0.564, (r - y) * 0.713


def _smooth(x, a, b):
    t = np.clip((x - a) / max(1e-6, b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- screen colour
def hue_share(rgb, alpha=None):
    """share of clearly green / blue / magenta pixels in the subject"""
    px = rgb.reshape(-1, 3).astype(np.int16)
    if alpha is not None:
        px = px[alpha.reshape(-1) > 128]
    if not len(px):
        return {'green': 0.0, 'blue': 0.0, 'magenta': 0.0}
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    sat = px.max(1) - px.min(1)
    s = sat > 60
    return {'green': float(np.mean(s & (g > r + 25) & (g > b + 15))),
            'blue': float(np.mean(s & (b > r + 30) & (b > g + 10))),
            'magenta': float(np.mean(s & (r > g + 50) & (b > g + 50)))}


def pick_key(rgb, alpha=None):
    """the screen colour the subject has least of (green first: Nano Banana keys it best)"""
    h = hue_share(rgb, alpha)
    if h['green'] < 0.04:
        return 'green'
    return min(('blue', 'magenta', 'green'), key=lambda k: (h[k] >= 0.04, h[k]))


def border_key(rgb, band=6):
    """measured screen colour on the image border (Nano Banana's green is rarely exactly #00B140) or None"""
    H, W = rgb.shape[:2]
    b = np.concatenate([rgb[:band].reshape(-1, 3), rgb[-band:].reshape(-1, 3), rgb[:, :band].reshape(-1, 3), rgb[:, -band:].reshape(-1, 3)]).astype(np.int16)
    sat = b.max(1) - b.min(1)
    b = b[sat > 70]
    if len(b) < 0.3 * (2 * band * (H + W)):
        return None, None
    med = np.median(b, 0)
    r, g, bl = med
    kind = 'green' if g > r + 40 and g > bl + 20 else 'blue' if bl > r + 40 and bl > g + 10 else 'magenta' if r > g + 60 and bl > g + 60 else None
    return kind, tuple(int(v) for v in med)


def chroma_key(rgb, key=None, tol=None):
    """-> (rgba with despilled colours, alpha uint8, info). key = 'green'|'blue'|'magenta'|(r,g,b)|None (measure the border)"""
    rgb = rgb[..., :3]
    kind, col = None, None
    if isinstance(key, str):
        kind = key
    elif key is not None:
        col = tuple(key)
    bk, bcol = border_key(rgb)
    if kind is None and col is None:
        kind, col = bk, bcol
    if col is None:
        col = bcol if (bk == kind and bcol) else KEYS.get(kind or 'green')
    kind = kind or 'green'
    _, kcb, kcr = _ycc(np.array(col, np.float32).reshape(1, 1, 3))
    y, cb, cr = _ycc(rgb)
    d = np.sqrt((cb - kcb[0, 0]) ** 2 + (cr - kcr[0, 0]) ** 2)
    kd = math.hypot(float(kcb[0, 0]), float(kcr[0, 0]))          # chroma distance key <-> grey
    lo, hi = (tol or (0.22, 0.48))
    a = _smooth(d, kd * lo, kd * hi)
    rgbf = rgb.astype(np.float32)
    r, g, b = rgbf[..., 0], rgbf[..., 1], rgbf[..., 2]
    if kind == 'green':                          # despill: a pixel may not be greener than its own red / blue
        g = np.minimum(g, np.maximum(r, b))
    elif kind == 'blue':
        b = np.minimum(b, np.maximum(r, g))
    else:
        sp = np.maximum(0, np.minimum(r, b) - g)
        r, b = r - sp, b - sp
    out = np.dstack([r, g, b, a * 255]).clip(0, 255).astype(np.uint8)
    alpha = out[..., 3]
    info = {'kind': kind, 'key': list(col), 'border': bk, 'bg_share': float(np.mean(alpha < 16)), 'semi': float(np.mean((alpha > 16) & (alpha < 240)))}
    return out, alpha, info


def key_ok(info):
    """a trustworthy key: the border really was a screen and the background is a real share of the picture"""
    return bool(info.get('border')) and 0.08 < info['bg_share'] < 0.97 and info['semi'] < 0.12


def combine_alpha(a_key, a_ml):
    """screen key for hair-fine edges, the cut-out model to stop holes where the subject has screen-like colours"""
    if a_ml is None:
        return a_key
    if a_key is None:
        return a_ml
    ml = np.asarray(Image.fromarray(a_ml).filter(ImageFilter.MaxFilter(5)), np.float32) / 255
    k = a_key.astype(np.float32) / 255
    inner = np.asarray(Image.fromarray(a_ml).filter(ImageFilter.MinFilter(9)), np.float32) / 255
    return (np.maximum(k * ml, inner) * 255).clip(0, 255).astype(np.uint8)


# ---------------------------------------------------------------- connected components
def components(mask, min_area=4):
    """-> list of {'area','x0','y0','x1','y1','cx','cy','lab'} and the label image"""
    m = mask.astype(np.uint8)
    if cv2 is not None:
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        out = []
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a >= min_area:
                out.append({'lab': i, 'area': int(a), 'x0': int(x), 'y0': int(y), 'x1': int(x + w), 'y1': int(y + h), 'cx': float(cen[i][0]), 'cy': float(cen[i][1])})
        return out, lab
    H, W = m.shape
    lab = np.zeros((H, W), np.int32)
    out, cur = [], 0
    ys, xs = np.nonzero(m)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if lab[sy, sx]:
            continue
        cur += 1
        st = [(sy, sx)]; lab[sy, sx] = cur; pts = []
        while st:
            y, x = st.pop(); pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W and m[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = cur; st.append((yy, xx))
        if len(pts) >= min_area:
            P = np.array(pts)
            out.append({'lab': cur, 'area': len(pts), 'x0': int(P[:, 1].min()), 'y0': int(P[:, 0].min()), 'x1': int(P[:, 1].max() + 1),
                        'y1': int(P[:, 0].max() + 1), 'cx': float(P[:, 1].mean()), 'cy': float(P[:, 0].mean())})
    return out, lab


# ---------------------------------------------------------------- face stickers
def find_face(rgba, max_side=640):
    """-> {'eyes':[{x0,y0,x1,y1,cx,cy,w,h,pupil:{cx,cy,r}|None}], 'brows':[...], 'mouth':{...}|None, 'ring':px, 'score'} or None
    coordinates in the original image."""
    H0, W0 = rgba.shape[:2]
    s = min(1.0, max_side / float(max(H0, W0)))
    im = Image.fromarray(rgba[..., :4] if rgba.shape[2] == 4 else rgba)
    if s < 1:
        im = im.resize((max(1, int(W0 * s)), max(1, int(H0 * s))), Image.BILINEAR)
    a = np.asarray(im.convert('RGBA'), np.int16)
    rgb, al = a[..., :3], a[..., 3]
    H, W = al.shape
    mx, mn = rgb.max(2), rgb.min(2)
    on = al > 128
    white = on & (mn > 205) & (mx - mn < 40)
    dark = on & (mx < 70)
    area = float(on.sum()) or float(H * W)
    comps, lab = components(white, 6)
    cands = []
    for c in comps:
        w, h = c['x1'] - c['x0'], c['y1'] - c['y0']
        fill = c['area'] / float(max(1, w * h))
        if not (0.0004 * area <= c['area'] <= 0.06 * area and 0.45 <= w / float(max(1, h)) <= 2.3 and 0.5 <= fill <= 0.95):
            continue
        # outline test: rays from the centre; after leaving the white they must hit black soon (a thick cartoon outline)
        hits, rays = 0, 16
        for k in range(rays):
            ang = 2 * math.pi * k / rays
            dx, dy = math.cos(ang), math.sin(ang)
            x, y, st, left, lim = c['cx'], c['cy'], 0, None, 0.75 * max(w, h)
            while st < lim:
                x += dx; y += dy; st += 1
                xi, yi = int(round(x)), int(round(y))
                if not (0 <= xi < W and 0 <= yi < H):
                    break
                if left is None:
                    if not white[yi, xi] and not dark[yi, xi] and st > 0.6 * min(w, h) / 2:
                        left = st
                    elif not white[yi, xi] and dark[yi, xi] and st > 0.45 * min(w, h) / 2:
                        hits += 1; break
                elif st - left > 2:
                    break
                if left is not None and dark[yi, xi]:
                    hits += 1; break
        ring_dark = hits / float(rays)
        inner = dark[c['y0']:c['y1'], c['x0']:c['x1']]
        pup = float(inner.mean())
        if ring_dark < 0.6:
            continue
        cands.append(dict(c, w=w, h=h, ring_dark=ring_dark, pup=pup, score=ring_dark + (0.4 if 0.01 < pup < 0.55 else 0) + (0.2 if 0.65 < fill < 0.88 else 0)))
    best, bscore = None, 0
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            p, q = cands[i], cands[j]
            if max(p['area'], q['area']) / float(min(p['area'], q['area'])) > 2.2:
                continue
            dy, dx = abs(p['cy'] - q['cy']), abs(p['cx'] - q['cx'])
            mw = max(p['w'], q['w'])
            if dy > 0.7 * max(p['h'], q['h']) or not (0.9 * mw <= dx <= 5 * mw):
                continue
            sc = p['score'] + q['score'] + 0.5
            if sc > bscore:
                best, bscore = sorted([p, q], key=lambda e: e['cx']), sc
    if best is None:
        single = [c for c in cands if c['score'] > 0.7]
        if not single:
            return None
        best, bscore = [max(single, key=lambda e: e['score'])], max(single, key=lambda e: e['score'])['score']
    eyes = []
    ring_px = []
    for e in best:
        sub = dark[e['y0']:e['y1'], e['x0']:e['x1']].copy()
        # pupil = dark blob inside the white (not touching the bbox edge = not the outline)
        sub[:1, :] = sub[-1:, :] = False; sub[:, :1] = sub[:, -1:] = False
        pc, _ = components(sub, 3)
        pc = [p for p in pc if p['x0'] > 0 and p['y0'] > 0 and p['x1'] < sub.shape[1] and p['y1'] < sub.shape[0]]
        pupil = None
        if pc:
            p = max(pc, key=lambda z: z['area'])
            pupil = {'cx': e['x0'] + p['cx'], 'cy': e['y0'] + p['cy'], 'r': max(p['x1'] - p['x0'], p['y1'] - p['y0']) / 2.0}
        # outline thickness: from the white's edge outwards (4 directions), skip anti-aliasing, count the black run
        runs = []
        for (x, y, dx, dy) in ((e['x0'] - 1, int(e['cy']), -1, 0), (e['x1'], int(e['cy']), 1, 0), (int(e['cx']), e['y0'] - 1, 0, -1), (int(e['cx']), e['y1'], 0, 1)):
            t = skip = 0
            while 0 <= x < W and 0 <= y < H and t < 60:
                if dark[y, x]:
                    t += 1
                elif t == 0 and skip < 2:
                    skip += 1
                else:
                    break
                x += dx; y += dy
            runs.append(t + skip)
        t = int(np.median(runs))
        ring_px.append(t)
        eyes.append({'x0': e['x0'], 'y0': e['y0'], 'x1': e['x1'], 'y1': e['y1'], 'cx': e['cx'], 'cy': e['cy'], 'w': e['w'], 'h': e['h'], 'pupil': pupil})
    ring = max(1, int(np.median(ring_px))) if ring_px else 2
    # brows: elongated dark blobs above each eye; mouth: elongated dark blob below the eyes, between them
    dcomps, _ = components(dark, 6)
    eh = float(np.mean([e['h'] for e in eyes])); ew = float(np.mean([e['w'] for e in eyes]))
    brows = []
    for e in eyes:
        cs = [c for c in dcomps if c['y1'] <= e['y0'] - ring * 0.5 and c['y1'] >= e['y0'] - 1.9 * eh and c['cx'] > e['x0'] - 0.6 * ew and c['cx'] < e['x1'] + 0.6 * ew
              and (c['x1'] - c['x0']) >= 1.6 * (c['y1'] - c['y0']) and (c['x1'] - c['x0']) >= 0.4 * ew]
        if cs:
            c = max(cs, key=lambda z: z['area'])
            brows.append({k: c[k] for k in ('x0', 'y0', 'x1', 'y1', 'cx', 'cy')} | {'eye': len(brows)})
    mouth = None
    ex = float(np.mean([e['cx'] for e in eyes])); eb = max(e['y1'] for e in eyes)
    cs = [c for c in dcomps if c['y0'] >= eb + 0.25 * eh and c['y0'] <= eb + 4 * eh and abs(c['cx'] - ex) <= (1.2 * ew if len(eyes) == 2 else 2.5 * ew)
          and (c['x1'] - c['x0']) >= 1.4 * (c['y1'] - c['y0']) and (c['x1'] - c['x0']) >= 0.35 * ew]
    if cs:
        c = min(cs, key=lambda z: z['y0'])
        mouth = {k: c[k] for k in ('x0', 'y0', 'x1', 'y1', 'cx', 'cy')}
    inv = 1.0 / s

    def S(d):
        if d is None:
            return None
        o = {}
        for k, v in d.items():
            o[k] = S(v) if isinstance(v, dict) else (round(v * inv, 1) if isinstance(v, float) else (int(round(v * inv)) if isinstance(v, int) and k not in ('eye',) else v))
        return o
    return {'eyes': [S(e) for e in eyes], 'brows': [S(b) for b in brows], 'mouth': S(mouth), 'ring': max(1, int(round(ring * inv))),
            'score': round(float(bscore), 2), 'size': [W0, H0]}


def _mask_box(H, W, d, pad):
    m = np.zeros((H, W), bool)
    m[max(0, int(d['y0'] - pad)):min(H, int(d['y1'] + pad)), max(0, int(d['x0'] - pad)):min(W, int(d['x1'] + pad))] = True
    return m


def _near(mask, px):
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(px | 1))) > 0


def inpaint(rgb, mask, radius=6):
    """repair masked pixels from their surroundings (OpenCV Telea if present, else diffusion)"""
    if not mask.any():
        return rgb.copy()
    if cv2 is not None:
        return cv2.inpaint(np.ascontiguousarray(rgb[..., :3]), mask.astype(np.uint8) * 255, radius, cv2.INPAINT_TELEA)
    out = rgb[..., :3].astype(np.float32).copy()
    known = ~mask
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = max(0, ys.min() - 2), ys.max() + 3, max(0, xs.min() - 2), xs.max() + 3
    o, k = out[y0:y1, x0:x1], known[y0:y1, x0:x1].astype(np.float32)
    o[k == 0] = (o[k > 0].mean(0) if (k > 0).any() else 128)
    for _ in range(max(40, 3 * max(y1 - y0, x1 - x0))):
        p = np.pad(o, ((1, 1), (1, 1), (0, 0)), mode='edge')
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
        o = np.where(k[..., None] > 0, o, avg)
    out[y0:y1, x0:x1] = o
    return out.clip(0, 255).astype(np.uint8)


def face_layers(rgba, face, out_dir=None):
    """-> {'base': rgba without stickers, 'parts': {name: {'img': rgba crop, 'x','y' (top-left), 'cx','cy'}}}"""
    H, W = rgba.shape[:2]
    rgb, al = rgba[..., :3], rgba[..., 3]
    mx, mn = rgb.max(2).astype(np.int16), rgb.min(2).astype(np.int16)
    dark = (mx < 80) & (al > 100)
    white = (mn > 200) & (mx - mn < 45) & (al > 100)
    ring = face.get('ring', 2)
    parts, kill = {}, np.zeros((H, W), bool)

    def crop(name, d, keep, pad):
        x0, y0 = max(0, int(d['x0'] - pad)), max(0, int(d['y0'] - pad))
        x1, y1 = min(W, int(d['x1'] + pad)), min(H, int(d['y1'] + pad))
        m = keep[y0:y1, x0:x1]
        img = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        img[..., :3] = rgb[y0:y1, x0:x1]
        img[..., 3] = (m * al[y0:y1, x0:x1]).astype(np.uint8)
        parts[name] = {'img': img, 'x': x0, 'y': y0, 'cx': float(d.get('cx', (x0 + x1) / 2)), 'cy': float(d.get('cy', (y0 + y1) / 2)),
                       'w': x1 - x0, 'h': y1 - y0}
        kill[y0:y1, x0:x1] |= m

    for i, e in enumerate(face['eyes']):
        side = 'l' if i == 0 else 'r'
        pad = ring + 3
        box = _mask_box(H, W, e, pad)
        crop('eye_' + side, e, box & (white | dark), pad)
        img = parts['eye_' + side]['img']
        p = e.get('pupil')
        if p:                                           # the eye layer gets a clean white where the pupil was; pupil = own layer
            r = p['r'] * 1.25
            yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
            pm = ((xx + parts['eye_' + side]['x'] - p['cx']) ** 2 + (yy + parts['eye_' + side]['y'] - p['cy']) ** 2) <= r * r
            pm &= dark[parts['eye_' + side]['y']:parts['eye_' + side]['y'] + img.shape[0], parts['eye_' + side]['x']:parts['eye_' + side]['x'] + img.shape[1]]
            # only the pupil blob, not the outline: stay inside the white's bbox
            inner = np.zeros_like(pm); ox, oy = e['x0'] - parts['eye_' + side]['x'], e['y0'] - parts['eye_' + side]['y']
            inner[max(0, oy + 1):oy + e['h'] - 1, max(0, ox + 1):ox + e['w'] - 1] = True
            pm &= inner
            pup = np.zeros_like(img); pup[..., :3] = img[..., :3]; pup[..., 3] = pm * 255
            parts['pupil_' + side] = {'img': pup, 'x': parts['eye_' + side]['x'], 'y': parts['eye_' + side]['y'], 'cx': p['cx'], 'cy': p['cy'],
                                      'w': img.shape[1], 'h': img.shape[0], 'r': p['r']}
            wv = img[..., :3][(img[..., :3].min(2) > 205) & (img[..., 3] > 0)]
            img[pm, :3] = np.median(wv, 0).astype(np.uint8) if len(wv) else 255
    for b in face.get('brows') or []:
        side = 'l' if b.get('eye', 0) == 0 else 'r'
        pad = 3
        crop('brow_' + side, b, _mask_box(H, W, b, pad) & dark, pad)
    if face.get('mouth'):
        m = face['mouth']
        crop('mouth', m, _mask_box(H, W, m, 3) & dark, 3)
    grow = np.asarray(Image.fromarray(kill.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))) > 0
    base = rgba.copy()
    hole = grow & (al > 0)
    src = rgb.copy()
    src[al < 200] = 0
    # colours only from the solid subject; a sticker that stuck out over the background becomes background again (alpha repaired too)
    solid_hole = hole | (al < 200)
    base[..., :3] = inpaint(np.where((al >= 200)[..., None], rgb, np.uint8(0)), solid_hole & _near(hole, 25), 7)
    a3 = np.dstack([al, al, al])
    base[..., 3] = np.where(hole, inpaint(a3, hole, 7)[..., 0], al)
    base[..., 3][hole & (base[..., 3] < 140)] = 0
    res = {'base': base, 'parts': parts}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        save(base, os.path.join(out_dir, 'base.png'))
        meta = {}
        for k, v in parts.items():
            save(v['img'], os.path.join(out_dir, k + '.png'))
            meta[k] = {kk: vv for kk, vv in v.items() if kk != 'img'}
        json.dump({'face': face, 'parts': meta}, open(os.path.join(out_dir, 'face.json'), 'w'), indent=1)
    return res


# ---------------------------------------------------------------- background plate
def clean_plate(rgb, alpha, grow=0.02):
    """local fallback: the subject's area repaired from the surroundings (soft; the subject covers most of it anyway)"""
    H, W = alpha.shape
    s = min(1.0, 480.0 / max(H, W))
    sm = Image.fromarray(rgb[..., :3]).resize((max(1, int(W * s)), max(1, int(H * s))), Image.BILINEAR)
    am = Image.fromarray(alpha).resize(sm.size, Image.BILINEAR)
    k = max(3, int(max(sm.size) * grow) | 1)
    m = np.asarray(am.filter(ImageFilter.MaxFilter(k))) > 24
    fixed = inpaint(np.asarray(sm), m, 9)
    big = np.asarray(Image.fromarray(fixed).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2)), np.float32)
    a = np.asarray(Image.fromarray(alpha).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 255
    return (rgb[..., :3] * (1 - a) + big * a).clip(0, 255).astype(np.uint8)


def subject_from(shot_rgb, green_rgb=None, ml_alpha=None):
    """best transparent subject: the green variant keyed (if trustworthy) + the cut-out model; -> (rgba, how)"""
    if green_rgb is not None:
        g = green_rgb
        if g.shape[:2] != shot_rgb.shape[:2]:
            g = np.asarray(Image.fromarray(g[..., :3]).resize((shot_rgb.shape[1], shot_rgb.shape[0]), Image.BICUBIC))
        out, a, info = chroma_key(g)
        if key_ok(info):
            if ml_alpha is not None:
                a = combine_alpha(a, ml_alpha)
                out[..., 3] = a
            return out, 'green' + ('+ml' if ml_alpha is not None else '')
    if ml_alpha is not None:
        return np.dstack([shot_rgb[..., :3], ml_alpha]).astype(np.uint8), 'ml'
    return None, ''


# ---------------------------------------------------------------- optional cut-out model (rembg + BiRefNet, local, free)
_ML = {}


def ml_ready():
    import importlib.util
    return importlib.util.find_spec('rembg') is not None


def _ml_inproc(rgb, model):
    from rembg import new_session, remove
    if model not in _ML:
        _ML.clear()                                     # one model in memory at a time
        _ML[model] = new_session(model)
    out = remove(Image.fromarray(rgb[..., :3]), session=_ML[model], only_mask=True)
    return np.asarray(out.convert('L').resize((rgb.shape[1], rgb.shape[0]), Image.BILINEAR)).copy()


def ml_alpha(rgb, model='birefnet-general-lite', timeout=600):
    """subject alpha from the local cut-out model, or None when rembg is not installed / fails.
    The model runs in its own process: if the PC runs out of memory only that process dies, never Trilomo
    (BiRefNet needs ~2 GB; on failure the lighter isnet model is tried)."""
    if not ml_ready():
        return None
    import subprocess, sys, tempfile
    d = tempfile.mkdtemp(prefix='trilomo_ml_')
    src, dst = os.path.join(d, 'in.png'), os.path.join(d, 'out.png')
    try:
        Image.fromarray(np.ascontiguousarray(rgb[..., :3])).save(src)
        for m in (model, 'isnet-general-use') if model != 'isnet-general-use' else (model,):
            try:
                r = subprocess.run([sys.executable, os.path.abspath(__file__), '--ml', src, dst, m], capture_output=True, timeout=timeout,
                                   creationflags=0x08000000 if os.name == 'nt' else 0)
            except Exception:
                continue
            if r.returncode == 0 and os.path.isfile(dst):
                a = np.asarray(Image.open(dst).convert('L').resize((rgb.shape[1], rgb.shape[0]), Image.BILINEAR)).copy()
                return a
        return None
    finally:
        for f in (src, dst):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.rmdir(d)
        except OSError:
            pass


def alpha_ok(a):
    """a usable cut-out: the subject is a real part of the frame, not nothing and not everything"""
    if a is None:
        return False
    share = float(np.mean(a > 128))
    return 0.02 <= share <= 0.9


def aligned(shot_rgb, keyed_rgba, tol=38.0):
    """is the background-replaced edit the SAME picture (same pose / framing)? compares the solid subject pixels"""
    a = keyed_rgba[..., 3] > 250
    if a.mean() < 0.02:
        return False
    d = np.abs(shot_rgb[..., :3].astype(np.int16) - keyed_rgba[..., :3].astype(np.int16)).mean(2)
    inner = np.asarray(Image.fromarray(a.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(7))) > 0
    if inner.mean() < 0.01:
        return False
    if float(np.median(d[inner])) >= tol or float(np.percentile(d[inner], 80)) >= tol * 1.6:
        return False
    # the outlines must sit in the same place too (a flat shirt matches itself even when shifted)
    def edges(x):
        g = x[..., :3].astype(np.float32).mean(2)
        return np.abs(np.diff(g, axis=1))[:-1] + np.abs(np.diff(g, axis=0))[:, :-1]
    ea, eb = edges(shot_rgb), edges(keyed_rgba)
    m = inner[:-1, :-1]
    strong = m & (eb > 40)
    if strong.sum() < 50:
        return True
    return float((ea[strong] > 20).mean()) > 0.55


def tone_match(sub_rgba, plate_rgb, shot_rgb, k=0.35):
    """light matching: pull the subject a little toward the colour of the plate it now stands on"""
    a = sub_rgba[..., 3]
    bg = shot_rgb[..., :3][a < 10]
    if len(bg) < 100:
        return sub_rgba
    ys, xs = np.nonzero(a > 128)
    if not len(ys):
        return sub_rgba
    H, W = a.shape
    y0, y1 = max(0, ys.min() - H // 10), min(H, ys.max() + H // 10)
    x0, x1 = max(0, xs.min() - W // 10), min(W, xs.max() + W // 10)
    pl = plate_rgb[y0:y1, x0:x1, :3].reshape(-1, 3)
    g = np.clip((pl.mean(0) + 1) / (bg.mean(0) + 1), 0.6, 1.6) ** k
    out = sub_rgba.copy()
    out[..., :3] = np.clip(sub_rgba[..., :3].astype(np.float32) * g, 0, 255).astype(np.uint8)
    return out


if __name__ == '__main__' and len(sys.argv) == 5 and sys.argv[1] == '--ml':      # the cut-out worker (see ml_alpha)
    _a = _ml_inproc(np.asarray(Image.open(sys.argv[2]).convert('RGB')), sys.argv[4])
    Image.fromarray(_a).save(sys.argv[3])
