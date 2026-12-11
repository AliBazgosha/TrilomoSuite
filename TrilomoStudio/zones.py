"""Trilomo 1.5.10 - a living background, quietly: only the parts of the place that would move in real life move, and only a little.

  zones  = one label map per place (master plate): 1 foliage (trees / plants / grass sway), 2 water (3-4 near-identical states that
           morph into each other - cheap but reads as real water), 3 sky (clouds drift a few pixels), 4 dust (floating motes in the air),
           5 fire (flicker). Gemini finds them once per place; you fix them with a brush; without AI a colour/texture guess is used.
  animate = a seamless loop (frame N == frame 0) of the still plate with those zones moving. Same file feeds the native render and AE.

Pure numpy / Pillow (+ OpenCV when present, through rig.remap).
"""
import os, io, json, math, random, base64
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import rig as R
except ImportError:                                        # pragma: no cover
    from . import rig as R

KINDS = {'foliage': 1, 'water': 2, 'sky': 3, 'dust': 4, 'fire': 5}
NAMES = {v: k for k, v in KINDS.items()}
COLORS = {1: (60, 200, 80), 2: (40, 140, 255), 3: (180, 120, 255), 4: (255, 210, 90), 5: (255, 90, 40)}
FA = {'foliage': '🌿 درخت و گیاه', 'water': '💧 آب', 'sky': '☁️ آسمان و ابر', 'dust': '✨ گرد و غبار', 'fire': '🔥 آتش'}
# how much each zone moves at strength 1.0 (pixels at 1080 px wide) - kept small on purpose («نه زیاد»)
AMP = {'foliage': 2.2, 'water': 1.6, 'sky': 7.0, 'fire': 1.4}
WATER_STATES = 4

PROMPT = ('This is an EMPTY background plate for a short video. Find the regions that would move a little in real life. '
          'Return ONLY JSON: {"zones":[{"kind":"foliage|water|sky|dust|fire","poly":[[x,y],...]}]} with x,y from 0 to 1000 '
          '(0,0 = top-left). foliage = leaves, trees, bushes, grass, plants, reeds; water = sea, lake, river, pond, waterfall, puddles; '
          'sky = open sky with clouds; dust = a visible beam of light / hazy air where motes would float; fire = flames, candles. '
          'Trace each region tightly with 6 to 30 points; several polygons per kind are fine. Do NOT mark rocks, ground, buildings, '
          'tree trunks or anything solid. If nothing of a kind is there, leave it out. No text, only the JSON.')


# ---------------------------------------------------------------- masks
def _hsv(rgb):
    return np.asarray(Image.fromarray(rgb).convert('HSV')).astype(np.float32)


def _texture(gray, r=4):
    g = Image.fromarray(gray.astype(np.uint8))
    m = np.asarray(g.filter(ImageFilter.BoxBlur(r))).astype(np.float32)
    m2 = np.asarray(Image.fromarray(np.clip(gray.astype(np.float32) ** 2 / 255.0, 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(r))).astype(np.float32) * 255.0
    return np.sqrt(np.clip(m2 - m * m, 0, None))


def _clean(mask, k=5):
    im = Image.fromarray((mask * 255).astype(np.uint8))
    im = im.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))  # close, then open
    return np.asarray(im) > 127


def auto_mask(rgb):
    """no AI: a careful colour / texture guess (better too little than too much - you can paint the rest)"""
    rgb = np.asarray(rgb)[..., :3]
    H, W = rgb.shape[:2]
    small = max(1, int(round(W / 360.0)))
    im = Image.fromarray(rgb).resize((max(8, W // small), max(8, H // small)), Image.BILINEAR) if small > 1 else Image.fromarray(rgb)
    a = np.asarray(im)
    h, s, v = [x[..., 0] for x in np.split(_hsv(a), 3, axis=2)]
    gray = np.asarray(im.convert('L')).astype(np.float32)
    tex = _texture(gray, 3)
    hh, ww = gray.shape
    yy = np.mgrid[0:hh, 0:ww][0] / float(hh)
    lab = np.zeros((hh, ww), np.uint8)
    # PIL hue 0..255: green ~ 60..120
    fol = (h > 45) & (h < 125) & (s > 55) & (v > 30) & (tex > 7)
    lab[_clean(fol)] = KINDS['foliage']
    sky = (yy < 0.6) & (tex < 9) & (v > 120) & (((h > 120) & (h < 185) & (s > 25)) | (s < 30))
    sky = _clean(sky)
    seed = np.zeros_like(sky); seed[:max(2, hh // 30)] = sky[:max(2, hh // 30)]
    sky = _flood(sky, seed)                              # sky touches the top of the frame
    lab[sky & (lab == 0)] = KINDS['sky']
    wat = (yy > 0.35) & (h > 115) & (h < 175) & (s > 40) & (v > 40) & (tex > 2.5) & (tex < 30)
    wat = _clean(wat, 7)
    if wat.mean() > 0.02:
        lab[wat & (lab == 0)] = KINDS['water']
    if small > 1:
        lab = np.asarray(Image.fromarray(lab).resize((W, H), Image.NEAREST))
    return lab


def _flood(mask, seed):
    """the parts of mask connected to seed (4-neighbour, numpy dilation steps)"""
    cur = seed & mask
    for _ in range(4000):
        nx = cur.copy()
        nx[1:] |= cur[:-1]; nx[:-1] |= cur[1:]; nx[:, 1:] |= cur[:, :-1]; nx[:, :-1] |= cur[:, 1:]
        nx &= mask
        if (nx == cur).all():
            break
        cur = nx
    return cur


def _json(t):
    if isinstance(t, dict):
        return t
    s = str(t or '')
    i, j = s.find('{'), s.rfind('}')
    try:
        return json.loads(s[i:j + 1]) if i >= 0 else {}
    except Exception:
        return {}


def poly_mask(zones, W, H):
    lab = Image.new('L', (W, H), 0)
    dr = ImageDraw.Draw(lab)
    order = ['sky', 'dust', 'water', 'foliage', 'fire']    # later kinds win where they overlap (leaves in front of the sky)
    for kind in order:
        for z in zones or []:
            if not isinstance(z, dict) or z.get('kind') != kind:
                continue
            pts = [(float(p[0]) * W / 1000.0, float(p[1]) * H / 1000.0) for p in (z.get('poly') or []) if isinstance(p, (list, tuple)) and len(p) >= 2]
            if len(pts) >= 3:
                dr.polygon(pts, fill=KINDS[kind])
    return np.asarray(lab)


def detect(img_path, ask=None, log=None):
    """-> (label map uint8 HxW, how). Gemini once (ask(prompt, b64) -> dict), refined by colour inside its shapes; else auto_mask"""
    im = Image.open(img_path).convert('RGB')
    rgb = np.asarray(im)
    H, W = rgb.shape[:2]
    if ask is not None:
        try:
            sm = im.copy(); sm.thumbnail((768, 768))
            b = io.BytesIO(); sm.save(b, 'PNG')
            ans = _json(ask(PROMPT, base64.b64encode(b.getvalue()).decode()))
            zs = [z for z in (ans.get('zones') or []) if isinstance(z, dict) and z.get('kind') in KINDS]
            if zs:
                lab = poly_mask(zs, W, H)
                guess = auto_mask(rgb)
                fol = (lab == KINDS['foliage'])
                if fol.mean() > 0.002 and (guess == KINDS['foliage'])[fol].mean() > 0.25:
                    lab = lab.copy(); lab[fol & (guess != KINDS['foliage']) & (_texture(np.asarray(im.convert('L')).astype(np.float32), 3) < 4)] = 0
                return lab, 'gemini'
            if 'zones' in ans:
                return np.zeros((H, W), np.uint8), 'gemini'
        except Exception as e:
            log and log('zones: gemini failed', repr(e))
    return auto_mask(rgb), 'auto'


def save(lab, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.fromarray(np.asarray(lab, np.uint8)).save(path)
    return path


def load(path):
    return np.asarray(Image.open(path).convert('L')).copy() if path and os.path.isfile(path) else None


def to_rgba(lab):
    """the label map as a see-through colour overlay (the brush editor shows / edits this)"""
    lab = np.asarray(lab)
    out = np.zeros(lab.shape + (4,), np.uint8)
    for k, c in COLORS.items():
        m = lab == k
        out[m, :3] = c; out[m, 3] = 140
    return out


def from_rgba(rgba):
    """the brush editor's painting back to labels (nearest of the zone colours; transparent = nothing)"""
    a = np.asarray(rgba).astype(np.int32)
    H, W = a.shape[:2]
    lab = np.zeros((H, W), np.uint8)
    on = a[..., 3] > 40
    best = np.full((H, W), 10 ** 9, np.int64)
    for k, c in COLORS.items():
        d = ((a[..., :3] - np.array(c)) ** 2).sum(2)
        m = on & (d < best)
        lab[m] = k; best[m] = d[m]
    return lab


def cut(lab, crop, size):
    """the master's zones for a shot that was cut from it (same zoom / centre / tilt as plates.cut, nearest neighbour)"""
    c = crop or {}
    z = max(1.0, float(c.get('z') or 1.0))
    im = Image.fromarray(np.asarray(lab, np.uint8))
    W0, H0 = im.size
    W, H = size
    if c.get('rot'):
        im = im.rotate(float(c['rot']), resample=Image.NEAREST, expand=False)
    cw, ch = W0 / z, H0 / z
    tw, th = (cw, cw * H / W) if cw * H / W <= ch else (ch * W / H, ch)
    cx, cy = float(c.get('cx', 0.5)) * W0, float(c.get('cy', 0.5)) * H0
    x0 = min(max(0.0, cx - tw / 2), W0 - tw); y0 = min(max(0.0, cy - th / 2), H0 - th)
    return np.asarray(im.resize((int(W), int(H)), Image.NEAREST, box=(x0, y0, x0 + tw, y0 + th))).copy()


# ---------------------------------------------------------------- the loop
def _soft(m, r):
    if not m.any():
        return np.zeros(m.shape, np.float32)
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255.0


def _noise(H, W, scale, rnd):
    """smooth random field 0..1 (a few octaves of blurred noise)"""
    gh, gw = max(2, int(H / scale)), max(2, int(W / scale))
    a = np.asarray(Image.fromarray((np.random.RandomState(rnd.randint(0, 10 ** 6)).rand(gh, gw) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(np.float32)
    return a / 255.0


def summary(lab):
    lab = np.asarray(lab)
    return {NAMES[k]: round(float((lab == k).mean()), 4) for k in NAMES if (lab == k).any()}


def _bbox(m, pad, H, W):
    ys, xs = np.nonzero(m)
    if not len(ys):
        return None
    return (max(0, ys.min() - pad), min(H, ys.max() + pad + 1), max(0, xs.min() - pad), min(W, xs.max() + pad + 1))


def _warp(img, X, Y):
    """bilinear sample of img (float32 HxWxC) at X, Y (small displacements; OpenCV when present)"""
    if R.cv2 is not None:
        return R.cv2.remap(img, X.astype(np.float32), Y.astype(np.float32), R.cv2.INTER_LINEAR, borderMode=R.cv2.BORDER_REFLECT)
    H, W = img.shape[:2]
    X = np.clip(X, 0, W - 1.001); Y = np.clip(Y, 0, H - 1.001)
    x0 = X.astype(np.int32); y0 = Y.astype(np.int32)
    fx = (X - x0)[..., None]; fy = (Y - y0)[..., None]
    a = img[y0, x0]; b = img[y0, x0 + 1]; c = img[y0 + 1, x0]; d = img[y0 + 1, x0 + 1]
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def _shift_x(img, d):
    """img shifted right by d pixels (sub-pixel, edge pixels repeated) - the cheap cloud drift"""
    k = int(math.floor(d)); f = d - k

    def sh(n):
        if n == 0:
            return img
        out = np.empty_like(img)
        if n > 0:
            out[:, n:] = img[:, :-n]; out[:, :n] = img[:, :1]
        else:
            out[:, :n] = img[:, -n:]; out[:, n:] = img[:, -1:]
        return out
    return sh(k) * (1 - f) + sh(k + 1) * f if f > 1e-3 else sh(k)


def animate(img_path, lab, out, W=1080, H=1920, fps=None, secs=8.0, strength=1.0, seed=1, q='final', progress=None):
    """seamless loop of the plate: foliage sways, water morphs through near-identical states, clouds drift, motes float, flames flicker.
    strength 1.0 = subtle (what the user asked for); everything is periodic in `secs`. Only the boxes around the zones are computed."""
    fps = fps or R.FPS
    rnd = random.Random(seed)
    src = Image.open(img_path).convert('RGB')
    if src.size != (W, H):
        im, _, ox, oy = R.cover(src, W, H)
        src = im.crop((-ox, -oy, -ox + W, -oy + H))
    base = np.asarray(src, np.uint8).astype(np.float32)
    lab = np.asarray(lab)
    if lab.shape != (H, W):
        lab = np.asarray(Image.fromarray(lab.astype(np.uint8)).resize((W, H), Image.NEAREST))
    sc = W / 1080.0
    s = float(strength) * sc
    N = max(2, int(round(secs * fps)))
    fol, wat, sky, dus, fir = (lab == KINDS[k] for k in ('foliage', 'water', 'sky', 'dust', 'fire'))
    pad = int(14 * sc) + 2

    def zone(m, blur):
        bb = _bbox(m, pad, H, W)
        if bb is None:
            return None
        y0, y1, x0, x1 = bb
        return {'bb': bb, 'sl': (slice(y0, y1), slice(x0, x1)), 'm': _soft(m[y0:y1, x0:x1], blur * sc)[..., None],
                'yy': np.mgrid[y0:y1, x0:x1][0].astype(np.float32), 'xx': np.mgrid[y0:y1, x0:x1][1].astype(np.float32)}
    zf, zw, zs, zr = zone(fol, 3), zone(wat, 4), zone(sky, 6), zone(fir, 4)
    if zf:                                                 # foliage: slow sway (2 cycles / loop) + a smaller flutter (5), bent by smooth noise
        h_, w_ = zf['m'].shape[:2]
        zf['n1'] = _noise(h_, w_, 90 * sc, rnd) * 6.283; zf['n2'] = _noise(h_, w_, 35 * sc, rnd) * 6.283
    states = []
    if zw:                                                 # water: WATER_STATES near-identical ripple states, made once, morphed in a circle
        yy, xx = zw['yy'], zw['xx']; mw = zw['m'][..., 0]
        h_, w_ = mw.shape
        for k in range(WATER_STATES):
            ph = 2 * math.pi * k / WATER_STATES
            n1 = _noise(h_, w_, 26 * sc, rnd)
            dx = AMP['water'] * s * 0.8 * np.sin(yy / (7.0 * sc) + ph + 6 * n1)
            dy = AMP['water'] * s * 0.5 * np.sin(xx / (19.0 * sc) - ph + 4 * n1)
            st = _warp(base, xx + dx * mw, yy + dy * mw)
            states.append(st * (1 + 0.025 * strength * (n1 - 0.5))[..., None])
    motes = []
    dz = dus if dus.any() else None
    nm = int((26 if dz is not None else 10) * strength)
    tries = 0
    while len(motes) < nm and tries < nm * 40:
        tries += 1
        x0, y0 = rnd.uniform(0, W), rnd.uniform(0, H)
        if dz is not None and not dz[int(y0) % H, int(x0) % W]:
            continue
        motes.append((x0, y0, rnd.uniform(1.0, 2.6) * sc, rnd.uniform(0.08, 0.22 if dz is not None else 0.14),
                      rnd.uniform(8, 30) * sc, rnd.uniform(14, 50) * sc, rnd.choice((1, 1, 2)), 1, rnd.uniform(0, 6.283), rnd.uniform(0, 6.283)))
    spr = {}
    wr = R.Writer(out, W, H, fps, q)
    try:
        for i in range(N):
            ph = 2 * math.pi * i / N
            fr = base.copy()
            if zs:                                         # clouds drift there and back once per loop (a few pixels)
                sl = zs['sl']; b = base[sl]
                fr[sl] = b + (_shift_x(b, AMP['sky'] * s * math.sin(ph)) - b) * zs['m']
            if zf:
                sl = zf['sl']; m = zf['m'][..., 0]
                sway = np.sin(2 * ph + zf['n1']) * 0.75 + np.sin(5 * ph + zf['n2']) * 0.25
                dx = AMP['foliage'] * s * sway * m
                dy = AMP['foliage'] * s * 0.25 * np.sin(3 * ph + zf['n2']) * m
                fr[sl] = fr[sl] * (1 - zf['m']) + _warp(base, zf['xx'] - dx, zf['yy'] - dy) * zf['m']
            if states:
                u = WATER_STATES * i / float(N)
                k0 = int(u) % WATER_STATES; k1 = (k0 + 1) % WATER_STATES
                t = u - int(u); t = t * t * (3 - 2 * t)
                sl = zw['sl']
                fr[sl] = fr[sl] * (1 - zw['m']) + (states[k0] * (1 - t) + states[k1] * t) * zw['m']
            if zr:
                sl = zr['sl']; m = zr['m'][..., 0]
                dy = AMP['fire'] * s * np.sin(9 * ph + zr['yy'] / (9.0 * sc)) * m
                fl = 1 + 0.06 * strength * (math.sin(11 * ph) * 0.6 + math.sin(17 * ph + 1.3) * 0.4)
                fr[sl] = fr[sl] * (1 - zr['m']) + _warp(base, zr['xx'], zr['yy'] - dy) * fl * zr['m']
            for (x0, y0, r, a, ax, ay, kx, ky, p1, p2) in motes:
                x = (x0 + ax * math.sin(kx * ph + p1)) % W
                y = (y0 + ay * math.sin(ky * ph + p2)) % H
                rr = max(1, int(round(r)))
                if rr not in spr:
                    g = np.mgrid[-2 * rr:2 * rr + 1, -2 * rr:2 * rr + 1]
                    spr[rr] = np.exp(-(g[0] ** 2 + g[1] ** 2) / (2.0 * rr * rr)).astype(np.float32)
                sp = spr[rr]
                xi, yi = int(x) - 2 * rr, int(y) - 2 * rr
                y0_, y1_, x0_, x1_ = max(0, yi), min(H, yi + sp.shape[0]), max(0, xi), min(W, xi + sp.shape[1])
                if y0_ < y1_ and x0_ < x1_:
                    aa = (sp[y0_ - yi:y1_ - yi, x0_ - xi:x1_ - xi] * a)[..., None]
                    fr[y0_:y1_, x0_:x1_] = fr[y0_:y1_, x0_:x1_] * (1 - aa) + 255 * aa
            wr.put(np.clip(fr, 0, 255).astype(np.uint8))
            if progress and i % 30 == 0:
                progress(i, N)
    except Exception:
        try:
            wr.p.kill()
        except Exception:
            pass
        raise
    return wr.close()
