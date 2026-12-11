"""Thumbnails + index for the visual After Effects panel (tool/ui/).

    python -m mascot_lipsync.ui_catalog            (writes ../ui/catalog.json and the PNGs)

The panel shows these in its catalogue: whole poses, single hands (screen left / right),
gloves, faces, eyes, mouth sets and single mouths.
"""
import os, json, sys
import numpy as np, cv2
from . import render as R, puppet as P

BG = np.array([0.16, 0.16, 0.16], np.float32)        # After Effects panel grey (BGR)
CARD = np.array([0.24, 0.24, 0.24], np.float32)


def st(hand='crossed', face='normal', mouth='X', mset=None, eyes=None, A=None):
    return dict(hand=(hand, hand, 1.0), face=(face, face, 1.0), eyes=eyes, mouth=mouth,
                mset=mset or (A.face(face)['mouthset'] if face in A.m['faces'] else 'neutral'), blink=0.0, fsnap=False, look=(0.0, 0.0), intensity=1.0)


def shot(A, s, box, size, bg=CARD):
    """render a state, crop box=(x0,y0,x1,y1) in 1024 px, fit into size=(w,h) on a card"""
    img, a = R.render_state(A, s, {})
    o = img * a[..., None] + bg * (1 - a[..., None])
    x0, y0, x1, y1 = box
    c = o[y0:y1, x0:x1]
    w, h = size
    k = min(w / c.shape[1], h / c.shape[0])
    c = cv2.resize(c, (max(1, int(c.shape[1] * k)), max(1, int(c.shape[0] * k))), interpolation=cv2.INTER_AREA)
    out = np.tile(bg, (h, w, 1)).astype(np.float32)
    oy, ox = (h - c.shape[0]) // 2, (w - c.shape[1]) // 2
    out[oy:oy + c.shape[0], ox:ox + c.shape[1]] = c
    return out


def save(path, im):
    cv2.imwrite(path, (np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8))


def glove_card(name, side, size):
    gl, meta = P.gloves()
    spr = gl[name].astype(np.float32) / 255.0
    if P.glove_mirror(name, side):
        spr = spr[:, ::-1]
    a = spr[..., 3:]
    rgb = spr[..., :3] * a + CARD * (1 - a)
    w, h = size
    k = min((w - 6) / rgb.shape[1], (h - 6) / rgb.shape[0])
    rgb = cv2.resize(rgb, (int(rgb.shape[1] * k), int(rgb.shape[0] * k)), interpolation=cv2.INTER_AREA)
    out = np.tile(CARD, (h, w, 1)).astype(np.float32)
    oy, ox = (h - rgb.shape[0]) // 2, (w - rgb.shape[1]) // 2
    out[oy:oy + rgb.shape[0], ox:ox + rgb.shape[1]] = rgb
    return out


def auto_card(text, size, sub=''):
    w, h = size
    out = np.tile(CARD, (h, w, 1)).astype(np.float32)
    u8 = (out * 255).astype(np.uint8)
    cv2.putText(u8, text, (int(w * 0.5 - len(text) * 4.3), h // 2 + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
    if sub:
        cv2.putText(u8, sub, (int(w * 0.5 - len(sub) * 3.2), h // 2 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (170, 170, 170), 1, cv2.LINE_AA)
    return u8.astype(np.float32) / 255


def build(tool_dir, log=print):
    A = R.Assets(os.path.join(tool_dir, 'assets'))
    out = os.path.join(tool_dir, 'ui')
    os.makedirs(out, exist_ok=True)
    TS = (64, 64)
    cat = {'version': 1, 'thumb': list(TS), 'poses': [], 'sideL': [], 'sideR': [], 'glovesL': [], 'glovesR': [],
           'faces': [], 'eyes': [], 'msets': [], 'mouths': [], 'geom': {}}
    # avatar placeholder (before the first Build)
    av = shot(A, st(A=A), (0, 0, 1024, 1024), (240, 240), bg=BG)
    save(os.path.join(out, 'avatar.png'), av)
    full = (150, 100, 874, 940)
    for h in A.m['hands']:
        save(os.path.join(out, f'pose_{h}.png'), shot(A, st(h, A=A), full, TS))
        cat['poses'].append(h)
        p = P.pose(h)
        g = {}
        for s in ('L', 'R'):
            e, w = P.elbow_wrist(p, s)
            g[s] = [[round(e[0]), round(e[1])], [round(w[0]), round(w[1])], [round(v) for v in p[s]['root']]]
        cat['geom'][h] = g
        # single hand: this arm from the pose, the other one relaxed; crop that half
        for s, box in (('L', (110, 180, 560, 760)), ('R', (440, 180, 890, 760))):
            nm = P.compose_name(h if s == 'L' else 'relaxed', h if s == 'R' else 'relaxed')
            save(os.path.join(out, f'side{s}_{h}.png'), shot(A, st(nm, A=A), box, TS))
            cat['side' + s].append(h)
    log('poses + single hands ok')
    for g in P.GLOVES:
        for s in ('L', 'R'):
            save(os.path.join(out, f'glove{s}_{g}.png'), glove_card('G_' + g, s, (48, 48)))
            cat['gloves' + s].append(g)
    head = (250, 150, 720, 560)
    for f in list(A.m['faces']) + list(A.m.get('specials', {})):
        save(os.path.join(out, f'face_{f}.png'), shot(A, st(face=f, A=A), head if f in A.m['faces'] else (0, 0, 1024, 1024), TS))
        cat['faces'].append(f)
    eyebox = (285, 205, 670, 400)
    for f in A.m['faces']:
        if f in ('creepy', 'gigachad'):
            continue
        save(os.path.join(out, f'eyes_{f}.png'), shot(A, st(face=f, A=A), eyebox, (64, 34)))
        cat['eyes'].append(f)
    save(os.path.join(out, 'eyes_off.png'), auto_card('off', (64, 34)))
    mbox = (380, 380, 590, 520)
    rep = {'happy': 'C', 'neutral': 'C', 'upset': 'B'}
    for ms in A.m['mouths']:
        save(os.path.join(out, f'mset_{ms}.png'), shot(A, st(mouth=rep.get(ms, 'C'), mset=ms, A=A), mbox, (64, 42)))
        cat['msets'].append(ms)
    save(os.path.join(out, 'mouth_closed.png'), shot(A, st(A=A), mbox, (64, 42)))
    cat['mouths'].append('closed')
    seen = set()
    for ms, shapes in A.m['mouths'].items():
        for sh, fn in shapes.items():
            if (ms, fn) in seen:
                continue
            seen.add((ms, fn))
            save(os.path.join(out, f'mouth_{ms}_{sh}.png'), shot(A, st(mouth=sh, mset=ms, A=A), mbox, (64, 42)))
            cat['mouths'].append(f'{ms}:{sh}')
    for nm, sz in (('auto', TS), ('auto_g', (48, 48)), ('auto_e', (64, 34)), ('auto_m', (64, 42))):
        save(os.path.join(out, f'{nm}.png'), auto_card('auto', sz, 'timeline'))
    json.dump(cat, open(os.path.join(out, 'catalog.json'), 'w'), indent=1)
    log(f'ui catalogue -> {out} ({len(os.listdir(out))} files)')
    return cat


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from mascot_lipsync import RES as _RES
    build(sys.argv[1] if len(sys.argv) > 1 else _RES)
