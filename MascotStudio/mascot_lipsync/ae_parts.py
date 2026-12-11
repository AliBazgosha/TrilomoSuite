"""Cut the drawn asset pack into RGBA layers for the After Effects rig.

ae_parts/
  body_base.png          the original drawing (crossed arms) with alpha
  body_armless.png       the same body with the arms removed (puppet arms go on top)
  face_<face>.png        expression patch, pupils removed (sclera repainted)
  pupils_<face>.png      pupils only (moved by the Look control)
  eyematte_<face>.png    visible eyeball area (track matte for the pupils)
  mouthErase_<face>.png  base skin over the expression's own mouth (on while talking)
  mouth_<set>_<shape>.png  lip-sync mouth patches
  blink.png              closed eyes
  parts.json             index for the AE panel
"""
import os, json
import numpy as np, cv2
from . import compose as C
from .render import Assets, alpha_matte


def _save(path, rgb, a):
    bgra = np.dstack([rgb, a]) if rgb.ndim == 3 else rgb
    cv2.imwrite(path, (np.clip(bgra, 0, 1) * 255 + 0.5).astype(np.uint8))


def pupil_split(img):
    """-> (img without pupils, pupil alpha, eye matte)"""
    out = img.copy()
    pa = np.zeros(img.shape[:2], np.float32)
    em = np.zeros(img.shape[:2], np.float32)
    for (x, y, r) in C.EYES:
        r0 = r - 12
        x0, y0 = x - r, y - r
        crop = out[y0:y0 + 2 * r, x0:x0 + 2 * r]
        lum = crop.mean(2)
        disc = np.zeros(lum.shape, np.uint8); cv2.circle(disc, (r, r), r0, 1, -1)
        white = ((lum > 0.80) & (disc > 0)).astype(np.uint8)
        dark = ((lum < 0.35) & (disc > 0)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(dark)
        if n < 2:
            continue
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[i, cv2.CC_STAT_AREA] < 150 or white.sum() < 200:
            continue
        cnts, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        hull = np.zeros_like(white); cv2.drawContours(hull, [cv2.convexHull(cnts[0])], -1, 1, -1)
        hull = cv2.dilate(hull, np.ones((3, 3), np.uint8))
        scl = np.median(crop[white > 0], 0)
        h = cv2.GaussianBlur(hull.astype(np.float32), (3, 3), 0.7)
        pa[y0:y0 + 2 * r, x0:x0 + 2 * r] = np.maximum(pa[y0:y0 + 2 * r, x0:x0 + 2 * r], h)
        vis = (cv2.dilate(white, np.ones((3, 3), np.uint8)) | hull) * disc
        em[y0:y0 + 2 * r, x0:x0 + 2 * r] = np.maximum(em[y0:y0 + 2 * r, x0:x0 + 2 * r],
                                                      cv2.GaussianBlur(vis.astype(np.float32), (3, 3), 0.7))
        crop[:] = crop * (1 - h[..., None]) + scl * h[..., None]
    return out, pa, em


def export(assets_dir, out_dir, log=print):
    A = Assets(assets_dir)
    os.makedirs(out_dir, exist_ok=True)
    base = C.load(C.BASE)
    idx = {'size': 1024, 'hands': [], 'faces': [], 'mouths': [{'name': 'X', 'file': None}], 'blink': 'blink.png',
           'eyes': C.EYES, 'specials': []}
    ex = C.arm_zone(A.path('puppet/arm_mask_orig.png'))
    _save(os.path.join(out_dir, 'body_base.png'), base, alpha_matte(base))
    arm = C.load(A.path('puppet/body_armless.png'))
    aa = cv2.imread(A.path('puppet/body_armless_alpha.png'), 0).astype(np.float32) / 255
    _save(os.path.join(out_dir, 'body_armless.png'), arm, aa)
    idx['bodies'] = ['body_base.png', 'body_armless.png']
    idx['hands'] = [{'name': h} for h in A.m['hands']]
    for f, d in A.m['faces'].items():
        p = A.path(d['file']); img = C.load(p)
        fm = C.face_alpha(p, ex)[..., 0]
        look = d.get('look', True)
        if look:
            nop, pa, em = pupil_split(img)
        else:
            nop, pa, em = img, np.zeros_like(fm), np.zeros_like(fm)
        _save(os.path.join(out_dir, f'face_{f}.png'), nop, fm * alpha_matte(img) if fm.max() else fm)
        has_p = bool(pa.max() > 0.5)
        if has_p:
            _save(os.path.join(out_dir, f'pupils_{f}.png'), img, pa)
            _save(os.path.join(out_dir, f'eyematte_{f}.png'), np.ones_like(img), em)
        _save(os.path.join(out_dir, f'mouthErase_{f}.png'), base, C.expr_mouth_mask(p))
        idx['faces'].append({'name': f, 'face': f'face_{f}.png', 'pupils': f'pupils_{f}.png' if has_p else None,
                             'eyematte': f'eyematte_{f}.png' if has_p else None, 'erase': f'mouthErase_{f}.png',
                             'mouthset': d['mouthset'], 'blink': d.get('blink', True)})
        log('face ' + f)
    seen = {}
    for s, shapes in A.m['mouths'].items():
        for sh, fn in shapes.items():
            if fn in seen:
                continue
            p = A.path(fn); img = C.load(p)
            name = f'mouth_{s}_{sh}'
            _save(os.path.join(out_dir, name + '.png'), img, C.mouth_mask(p) * (1 - ex))
            seen[fn] = name
            idx['mouths'].append({'name': f'{s}:{sh}', 'file': name + '.png', 'src': fn})
    b = C.load(A.path(A.m['blink']))
    _save(os.path.join(out_dir, 'blink.png'), b, C.eyes_mask())
    for sname, d in A.m.get('specials', {}).items():
        img = cv2.imread(A.path(d['file'])).astype(np.float32) / 255
        img = cv2.resize(img, (1024, 1024))
        _save(os.path.join(out_dir, f'special_{sname}.png'), img, alpha_matte(img))
        idx['specials'].append({'name': sname, 'file': f'special_{sname}.png'})
    json.dump(idx, open(os.path.join(out_dir, 'parts.json'), 'w'), indent=1)
    log(f'AE parts -> {out_dir}')
    return idx


def export_arms(frames, out_dir, log=print):
    """Puppet arms for AE: unique arm drawings as two PNG sequences (behind / in front of
    the body). index 0 = empty, 1..12 = the static poses (used by the Hand override),
    then every in-between that the timeline needs. Returns (meta, per-frame index list)."""
    from . import render as R, puppet as P
    os.makedirs(out_dir, exist_ok=True)
    names = list(P.POSES)
    states = [None] + [(n, n, 1.0) for n in names]
    index = {s: i for i, s in enumerate(states)}
    per = []
    for st in frames:
        h = tuple(st['hand'])
        if R.body_kind(st) == 'base':
            per.append(0); continue
        if h[0] == h[1] or h[2] >= 1:
            h = (h[1], h[1], 1.0)
        if h not in index:
            index[h] = len(states); states.append(h)
        per.append(index[h])
    empty = np.zeros((1024, 1024, 4), np.float32)
    for i, s in enumerate(states):
        if s is None:
            back = front = empty
        else:
            back, front = R.arm_layers({'hand': s})
        for nm, lay in (('back', back), ('front', front)):
            a_ = lay[..., 3:]
            rgb = np.where(a_ > 1e-4, lay[..., :3] / 255.0 / np.maximum(a_, 1e-4), 0)
            _save(os.path.join(out_dir, f'arms_{nm}_{i:04d}.png'), rgb, lay[..., 3])
        if i % 10 == 0:
            log(f'arms {i + 1}/{len(states)}')
    meta = {'dir': os.path.abspath(out_dir), 'count': len(states), 'static': {n: i + 1 for i, n in enumerate(names)},
            'back_first': f'arms_back_{0:04d}.png', 'front_first': f'arms_front_{0:04d}.png'}
    return meta, per


def ae_keys(data, parts, arms_index=None):
    """Convert solved frames into hold-keyframe lists (index based) for the panel."""
    hands = [h['name'] for h in parts['hands']]
    faces = [f['name'] for f in parts['faces']] + [s['name'] for s in parts['specials']]
    msrc = {m['src']: i for i, m in enumerate(parts['mouths']) if m.get('src')}
    from .render import Assets, body_kind
    keys = {'hand': [], 'face': [], 'mouth': [], 'blink': [], 'arms': [], 'body': []}

    def push(k, t, v):
        if not keys[k] or keys[k][-1][1] != v:
            keys[k].append([round(t, 4), v])
    A = Assets(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets'))
    for n, fr in enumerate(data['frames']):
        h0, h1, wh = fr['hand']; f0, f1, wf = fr['face']
        push('hand', fr['t'], hands.index(h1 if wh >= 0.5 else h0))
        push('body', fr['t'], 0 if body_kind(fr) == 'base' else 1)
        if arms_index is not None:
            push('arms', fr['t'], arms_index[n])
        fc = f1 if wf >= 0.5 else f0
        push('face', fr['t'], faces.index(fc))
        mi = 0
        if fr['mouth'] not in (None, 'X') and fc in A.m['faces']:
            fn = A.mouth(fr['mset'], fr['mouth'])
            mi = msrc.get(fn, 0)
        push('mouth', fr['t'], mi)
        push('blink', fr['t'], 1 if fr['blink'] > 0.5 else 0)
    return {'hands': hands, 'faces': faces, 'mouths': [m['name'] for m in parts['mouths']], 'keys': keys}
