"""Cut-out puppet rig (mascot tool copy; source: mascot_puppet/tools/rig.py): original armless body + procedural tube arms + glove sprites.

All coordinates in poses are in 1024-px base space. Rendering of the puppet layer is
done at 2x (SS) and area-downsampled, so lines stay crisp and anti-aliased.
"""
import cv2, numpy as np, json, os
from scipy.spatial import cKDTree

ROOT = None
POSES = {}
# 1.7b: the shoulders are fixed points on the body sides (where the original drawing has them) for every pose and move;
# the arms are always in front of the body (no more hiding the upper arm behind the shell)
ROOTS = {'L': [350.0, 496.0], 'R': [636.0, 502.0]}     # option A (chosen): the drawn shoulders on the body sides
ARM_TUCK = 0.0          # arc fraction of the arm (from the shoulder) tucked behind the body: the arm comes out of the side
_er = os.environ.get('MASCOT_ROOTS')               # dev: 'lx,ly,rx,ry' (shoulder options)
if _er:
    _v = [float(x) for x in _er.split(',')]; ROOTS = {'L': _v[:2], 'R': _v[2:4]}
if os.environ.get('MASCOT_ARM_TUCK'):
    ARM_TUCK = float(os.environ['MASCOT_ARM_TUCK'])
ARM_HOLE = None         # (rx, ry) px: the arm goes into the side of the body through an oval opening at the shoulder
if os.environ.get('MASCOT_ARM_HOLE'):
    ARM_HOLE = [float(x) for x in os.environ['MASCOT_ARM_HOLE'].split(',')]
FIXED_ROOTS = True
HOLD_FPS = 18          # moving holds / gesture loops are drawn at the hand frame rate (set by render.solve)

def init(puppet_dir):
    global ROOT, POSES, _body, _gl, _glmeta, _balpha
    if ROOT == puppet_dir:
        return
    ROOT = puppet_dir; _body = _gl = _glmeta = _balpha = None
    POSES = json.load(open(os.path.join(puppet_dir, 'poses.json')))
    for _n, _v in POSES.items():
        _v['_name'] = _n
        if FIXED_ROOTS:
            _v['behind'] = False
            for _s in ('L', 'R'):
                _v[_s]['root'] = list(ROOTS[_s]); _v[_s]['behind'] = False
    global SEP_TABLE
    _sp = os.path.join(puppet_dir, 'sep_table.json')
    SEP_TABLE = json.load(open(_sp)) if os.path.exists(_sp) else {}
    _SYN.clear(); _GMIR.clear()
    for _v in POSES.values():                      # which way each glove drawing faces on each side
        for _s in ('L', 'R'):
            g = _v[_s]['glove']
            if g.startswith('G_'):
                _GMIR.setdefault((g, _s), bool(_v[_s].get('mirror', False)))


# --- single-hand poses / glove swaps / manual rig (After Effects panel) ---------------------
# A hand state can be a plain pose name ('wave') or a composed name that is fully self-describing
# (so worker processes and caches need no extra data):
#   mix|L=wave|R=point_side|gL=fist|rR=640,560,700,420
#   L / R  = pose that drives that arm (screen left / screen right)
#   gL/gR  = glove drawing for that hand (see GLOVES)
#   rL/rR  = manual rig: elbow x,y , wrist x,y in 1024 px (the arm is bent through the elbow)
GLOVES = ['relaxed', 'open', 'two', 'three', 'fist', 'point', 'pointcam', 'thumb', 'palmup', 'palmup_in', 'present', 'chin',
          'palmface', 'scratch']
_SYN = {}
_GMIR = {}


def glove_mirror(g, side):
    """g = 'G_xxx'. Same orientation the drawn poses use on that side; else the mirror of the other side."""
    if (g, side) in _GMIR:
        return _GMIR[(g, side)]
    o = 'R' if side == 'L' else 'L'
    if (g, o) in _GMIR:
        return not _GMIR[(g, o)]
    return side == 'R'


def compose_name(L, R, gL=None, gR=None, rL=None, rR=None, mL=None, mR=None, tL=None, tR=None):
    if not (gL or gR or rL or rR) and L == R:
        return L
    parts = ['mix', 'L=' + L, 'R=' + R]
    if gL: parts.append('gL=' + gL)
    if gR: parts.append('gR=' + gR)
    if rL: parts.append('rL=' + ','.join(str(int(round(v))) for v in rL))
    if rR: parts.append('rR=' + ','.join(str(int(round(v))) for v in rR))
    if mL is not None: parts.append('mL=' + ('1' if mL else '0'))      # 1.7b: frozen in-betweens keep the glove side
    if mR is not None: parts.append('mR=' + ('1' if mR else '0'))
    if tL: parts.append('tL=%d' % int(round(tL)))                      # ... and its turn
    if tR: parts.append('tR=%d' % int(round(tR)))
    return '|'.join(parts)


def parse_name(name):
    d = {'L': name, 'R': name, 'gL': None, 'gR': None, 'rL': None, 'rR': None, 'mL': None, 'mR': None, 'tL': None, 'tR': None}
    if not name.startswith('mix|'):
        return d
    for it in name.split('|')[1:]:
        k, v = it.split('=', 1)
        d[k] = [float(x) for x in v.split(',')] if k in ('rL', 'rR') else (float(v) if k in ('tL', 'tR') else v)
    return d


def _synth(name):
    d = parse_name(name)
    for s in ('L', 'R'):
        if d[s] not in POSES:
            raise KeyError(f'hand pose "{d[s]}" unknown (known: {", ".join(POSES)})')
    out = {'_name': name, 'behind': not FIXED_ROOTS}
    crossed_kept = False
    for s in ('L', 'R'):
        src = POSES[d[s]]
        a = json.loads(json.dumps(src[s]))
        a['behind'] = bool(src.get('behind', True)) and s == 'L' and not FIXED_ROOTS
        g, r = d['g' + s], d['r' + s]
        if g:
            if g not in GLOVES:
                raise KeyError(f'glove "{g}" unknown (known: {", ".join(GLOVES)})')
            a['glove'] = 'G_' + g; a['mirror'] = glove_mirror('G_' + g, s)
            a.pop('gfix', None); a.pop('grot', None); a.pop('gscale', None)
        if r:
            ex, ey, wx, wy = [float(np.clip(v, 8, 1016)) for v in r]
            for k in ('m1', 'm2', 'mid'):
                a.pop(k, None)
            # 1.7: fixed arm length - the wrist dot is followed, the elbow dot only says which way the elbow bends
            e, w = ik(a['root'], [wx, wy], bend_side(a['root'], [ex, ey], [wx, wy]))
            a['elbow'] = [float(e[0]), float(e[1])]; a['wrist'] = [float(w[0]), float(w[1])]
            if a['glove'].startswith('O_'):              # drawn crossed-arm glove only fits its own spot
                a['glove'] = 'G_fist'; a['mirror'] = glove_mirror('G_fist', s); a.pop('grot', None)
            a.pop('gfix', None)
        if d.get('m' + s) is not None:
            a['mirror'] = d['m' + s] == '1'
        if d.get('t' + s) is not None:
            a['grot'] = d['t' + s]
        if a.get('gfix'):
            crossed_kept = True
        out[s] = a
    out['order'] = POSES['crossed']['order'] if crossed_kept else ['L', 'R']
    return out


def pose(name):
    """pose dict for a plain or composed hand name; 'name@k' = drawing k of its moving hold (see LOOPS)"""
    if name in POSES:
        return POSES[name]
    if name not in _SYN:
        if len(_SYN) > 4000:
            _SYN.clear()
        if '@' in name:
            b, k = name.rsplit('@', 1)
            _SYN[name] = _hold_pose(pose(b), b, int(k))
        else:
            _SYN[name] = _synth(name)
    return _SYN[name]


# --- 1.7b moving holds: a held gesture keeps living (real gestures never freeze) ------------------
# kind 'osc': shoulder / elbow / glove-angle oscillation (degrees) on one side ('L', 'R' or 'LR');
# 'seq': glove drawings shown one after another (counting). period in s; cycles = None -> loops for ever.
IDLE = dict(period=3.2, dth=1.4, dbe=2.6, dg=0.0)          # breathing-like sway of every held arm
LOOPS = {
    'wave':         dict(kind='osc', side='L', period=0.52, dth=4.0, dbe=26.0, dg=6.0, bias=-0.4),
    'head_scratch': dict(kind='osc', side='L', period=0.30, dth=1.5, dbe=7.0, dg=10.0),
    'think':        dict(kind='osc', side='L', period=0.80, dth=1.0, dbe=5.0, dg=7.0),
    'come_here':    dict(kind='osc', side='R', period=0.62, dth=2.0, dbe=12.0, dg=26.0),
    'fist_pump':    dict(kind='osc', side='R', period=0.42, dth=21.0, dbe=-18.0, dg=-8.0, cycles=2, pulse=True),
    'explain':      dict(kind='osc', side='L', period=0.95, dth=3.0, dbe=8.0, dg=5.0),
    'stop':         dict(kind='osc', side='R', period=1.10, dth=2.0, dbe=5.0, dg=3.0, cycles=1),
    'shrug':        dict(kind='osc', side='LR', period=0.80, dth=4.0, dbe=3.0, dg=0.0, cycles=1),
    'count':        dict(kind='seq', side='L', period=0.55, gloves=['G_point', 'G_two', 'G_three'], dth=2.5, dbe=6.0),
}


def _loop_of(base):
    nm = parse_name(base)
    if nm['rL'] or nm['rR']:
        return None, None
    lp = LOOPS.get(base) if not base.startswith('mix|') else None
    return lp, nm


IDLE_LEVELS = 4          # the idle sway is drawn in 2*4+1 steps (few drawings, AE export stays small)
IDLE_BASE = 1000         # 'pose@1000+j' = idle drawing j (j = 0 .. 2*IDLE_LEVELS)


def _idle_level(kk):
    Ni = max(2, int(round(IDLE['period'] * HOLD_FPS)))
    a = min(1.0, kk / max(1.0, 0.6 * HOLD_FPS)) * np.sin(2 * np.pi * kk / Ni)
    return int(round(a * IDLE_LEVELS))


def _loop_len(lp):
    """drawings of the gesture part of a moving hold (None = it loops for ever)"""
    N = max(2, int(round(lp['period'] * HOLD_FPS)))
    if lp['kind'] == 'seq':
        return N * len(lp['gloves'])
    if lp.get('cycles'):
        return N * lp['cycles']
    return None


def canon_phase(base, k):
    """canonical drawing index of the moving hold of pose `base`, k drawings after it was reached
    (the same index -> the same drawing, so caches / the AE export de-duplicate). None = the pose itself."""
    try:
        p = pose(base)
    except KeyError:
        return None
    if '@' in base or p.get('still') or any(p[s].get('gfix') for s in ('L', 'R')):
        return None
    lp, nm = _loop_of(base)
    if nm is None:
        return None
    k = max(0, int(k))
    if lp is not None:
        n = _loop_len(lp)
        if n is None:
            N = max(2, int(round(lp['period'] * HOLD_FPS)))
            if lp.get('bias'):
                return (k if k < N else N + (k - N) % N) or None
            return k % N if k % N else None
        if k < n:
            return k or None
        if lp['kind'] == 'seq':
            return IDLE_BASE + 100 + _idle_level(k - n) + IDLE_LEVELS      # idle with the last glove
        k -= n
    j = _idle_level(k)
    return None if j == 0 else IDLE_BASE + j + IDLE_LEVELS


def _hold_pose(p, base, k):
    lp, nm = _loop_of(base)
    out = json.loads(json.dumps(p)); out['_name'] = base + '@' + str(k)
    off = {'L': [0.0, 0.0, 0.0], 'R': [0.0, 0.0, 0.0]}

    def idle_amp(a, sides):
        for s_ in sides:
            sg = 1.0 if s_ == 'L' else -1.0
            off[s_][0] += sg * IDLE['dth'] * a; off[s_][1] += sg * IDLE['dbe'] * a
    if k >= IDLE_BASE:                                   # quantised idle sway (both arms)
        j = k - IDLE_BASE
        if j >= 100 and lp is not None and lp['kind'] == 'seq':
            j -= 100
            for s_ in lp['side']:
                out[s_]['glove'] = lp['gloves'][-1]
        idle_amp((j - IDLE_LEVELS) / float(IDLE_LEVELS), 'LR')
    elif lp is not None:
        N = max(2, int(round(lp['period'] * HOLD_FPS)))
        sides = lp['side']
        if lp['kind'] == 'seq':
            g = lp['gloves'][min(len(lp['gloves']) - 1, k // N)]
            kk = k % N; a = np.sin(np.pi * kk / N) ** 2         # a little push with each new finger
            for s_ in sides:
                out[s_]['glove'] = g
                off[s_][0] += lp['dth'] * a; off[s_][1] -= lp['dbe'] * a
        else:
            a = min(1.0, k / max(1.0, 0.5 * N)) if _loop_len(lp) else 1.0
            b_ = lp.get('bias', 0.0)          # one-sided swing (e.g. the waving glove stays off the eye)
            if lp.get('pulse'):               # 0 -> 1 -> 0 each period (fist pump: pull down and back up)
                a = np.sin(np.pi * k / N) ** 2
            else:
                a *= b_ * min(1.0, k / 2.0) + (1 - abs(b_)) * np.sin(2 * np.pi * k / N)
            for s_ in sides:
                sg = 1.0 if (s_ == 'L' or lp['side'] != 'LR') else -1.0
                off[s_][0] += sg * lp['dth'] * a; off[s_][1] += sg * lp['dbe'] * a; off[s_][2] += lp['dg'] * a
    for s_ in ('L', 'R'):
        th, be, dg = off[s_]
        if abs(th) + abs(be) + abs(dg) < 1e-6:
            continue
        a_ = out[s_]
        t0, b0 = angles(a_)
        E, W = fk(a_['root'], t0 + th, b0 + be)
        a_['elbow'] = [float(E[0]), float(E[1])]; a_['wrist'] = [float(W[0]), float(W[1])]
        a_['grot'] = a_.get('grot', 0.0) + dg
    return out


def freeze_name(st_pose, src):
    """a fixed hand name for an in-between arm pose (a move interrupted by the next cue continues from
    exactly where the arms are). src = the pose the arms were heading to (gives shoulder / glove data)."""
    nm = parse_name(src.split('@')[0])
    parts = {}
    for s in ('L', 'R'):
        a = st_pose[s]
        g = a.get('glove', 'G_relaxed')
        g = g[2:] if g.startswith('G_') else 'fist'
        parts['g' + s] = g
        parts['r' + s] = [a['elbow'][0], a['elbow'][1], a['wrist'][0], a['wrist'][1]]
        parts['m' + s] = bool(a.get('mirror', False))
        parts['t' + s] = float(a.get('grot', 0.0)) or None
    L = nm['L'] if not nm['L'].startswith('mix|') else 'relaxed'
    R = nm['R'] if not nm['R'].startswith('mix|') else 'relaxed'
    return compose_name(L, R, **parts)


def elbow_wrist(p, side):
    """(elbow, wrist) of an arm in 1024 px - elbow = middle of the drawn tube"""
    if 'elbow' in p[side]:
        return [float(v) for v in p[side]['elbow']], [float(v) for v in p[side]['wrist']]
    pts, _, _ = bezier(None, None, None, a=p[side])
    return [float(v) for v in pts[len(pts) // 2]], [float(v) for v in p[side]['wrist']]

SS = 2.0
# --- palette measured from the original drawing (BGR, 0..255) -------------------------
OUTLINE = np.array([20, 29, 45], np.float32)
SLEEVE_MID = np.array([70, 144, 134], np.float32)
SLEEVE_SHADOW = np.array([54, 114, 103], np.float32)
SLEEVE_HI = np.array([76, 153, 145], np.float32)
STROKE = 5.73                     # outline width of the original (1024 px)
W_ROOT, W_WRIST = 27.0, 23.0      # green width (without outline) at root / wrist
LIGHT = np.array([-0.30, -0.85, 0.45]); LIGHT /= np.linalg.norm(LIGHT)
PHOTO_TEX = None        # photo style: tileable fabric texture (BGR float 0..255) for the sleeves; None = Classic
WIDE = False            # 1.7: the main style is Photo -> sleeves have the shape of the static photo sleeves (both the photo
                        #      frame and its Classic twin for the light passes, so the passes fit)
# 1.7: photo sleeve = the sleeves of the static photo drawing (plate_base), measured across the front forearm:
# half widths (1024 px, incl. the thin rim) root / elbow / wrist + puff of each segment
PW_ROOT, PW_ELBOW, PW_WRIST, PW_PUFF = 18.0, 17.0, 14.0, 2.6
SHOULDER_PUFF = 3.5
# colour across the sleeve (RGB), lit edge -> shadow edge: bright middle, core shadow, bounce light at the far edge
_PROF_RGB = np.array([[121, 113, 74], [130, 128, 74], [129, 127, 72], [129, 127, 72], [129, 127, 71], [131, 129, 73],
                      [131, 129, 72], [134, 131, 75], [134, 132, 76], [134, 132, 76], [134, 132, 76], [135, 132, 77],
                      [133, 130, 76], [129, 126, 74], [122, 119, 69], [111, 108, 62], [101, 98, 55], [92, 89, 48],
                      [92, 89, 48], [103, 101, 55], [115, 112, 63], [121, 117, 66], [118, 108, 63]], np.float32)
_PROF = _PROF_RGB[:, ::-1].copy()                       # BGR
_PROF_X = np.linspace(-1, 1, len(_PROF))
RIM_BGR = np.array([30, 50, 72], np.float32)             # thin dark-brown edge of the photo sleeves
STITCH_X, STITCH_W, STITCH_P, STITCH_ON = 0.70, 0.75, 7.0, 4.0   # stitched seam: |across| , half width px, period, dash
_DETAIL = None
L2D = np.array([-0.30, -0.85]); L2D /= np.linalg.norm(L2D)


def _prof(x):
    x = np.clip(x, -1, 1)
    return np.stack([np.interp(x, _PROF_X, _PROF[:, c]) for c in range(3)], 1)


def _detail():
    """weave of the photo sleeve (the texture without its colour / shading), ~1.0 mean"""
    global _DETAIL
    if _DETAIL is None or _DETAIL[0] is not PHOTO_TEX:
        h_, w_ = PHOTO_TEX.shape[:2]                     # tileable: blur a 3x3 tiling, keep the middle
        lo = cv2.GaussianBlur(np.tile(PHOTO_TEX, (3, 3, 1)), (0, 0), 6)[h_:2 * h_, w_:2 * w_]
        d = (PHOTO_TEX / np.maximum(lo, 1.0)).mean(2)
        d = cv2.resize(d.astype(np.float32), (w_ * 9 // 20, h_ * 9 // 20), interpolation=cv2.INTER_AREA)   # the static sleeves' weave is ~2.2x finer
        d = d / d.mean()
        _DETAIL = (PHOTO_TEX, np.clip(1.0 + (d - 1.0) * 1.6, 0.6, 1.4).astype(np.float32))
    return _DETAIL[1]


def set_photo(tex_path):
    """photo style sleeves on/off (None). The layer cache key must include the style (render does)."""
    global PHOTO_TEX
    PHOTO_TEX = None if not tex_path else cv2.imread(tex_path).astype(np.float32)

_body = None; _gl = None; _glmeta = None

def body():
    global _body
    if _body is None:
        _body = cv2.imread(os.path.join(ROOT, 'body_armless.png')).astype(np.float32)
    return _body

def gloves():
    global _gl, _glmeta
    if _gl is None:
        _glmeta = json.load(open(os.path.join(ROOT, 'gloves/gloves.json')))
        _gl = {}
        for k in _glmeta:
            _gl[k] = cv2.imread(os.path.join(ROOT, f'gloves/{k}.png'), cv2.IMREAD_UNCHANGED).astype(np.float32)
        # original gloves (cut from the source drawing) for the crossed pose
        for k in ['O_left', 'O_right']:
            p = os.path.join(ROOT, f'gloves/{k}.png')
            if os.path.exists(p) and k not in _gl:
                _gl[k] = cv2.imread(p, cv2.IMREAD_UNCHANGED).astype(np.float32)
    return _gl, _glmeta

# --- curve ----------------------------------------------------------------------------
# --- 1.7: real two-bone arms ---------------------------------------------------------------
# upper arm + forearm of FIXED length with one soft (rounded) elbow - no more rubber-hose curves.
L_UP, L_FORE = 104.0, 118.0      # 1024 px, shoulder->elbow, elbow->wrist
ELBOW_R_WIDE = 30.0              # photo sleeves: softer fabric elbow
ELBOW_R = 22.0                   # rounding radius of the elbow (soft, not a sharp corner)


def ik(root, wrist, side_sign, l1=None, l2=None):
    """elbow for a shoulder at root reaching for wrist (bent to side_sign = +1/-1). returns (elbow, wrist) -
    the wrist is pulled in when it is out of reach (the arm never stretches)."""
    l1 = L_UP if l1 is None else l1; l2 = L_FORE if l2 is None else l2
    R0, W = np.asarray(root, float), np.asarray(wrist, float)
    v = W - R0; d = float(np.hypot(*v)); u = v / max(d, 1e-6)
    d = float(np.clip(d, abs(l1 - l2) + 8.0, l1 + l2 - 0.5))
    W = R0 + u * d
    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d); h = np.sqrt(max(l1 * l1 - x * x, 0.0))
    n = np.array([-u[1], u[0]])
    return R0 + u * x + n * h * (1 if side_sign >= 0 else -1), W


def bend_side(root, elbow, wrist):
    v = np.asarray(wrist, float) - root; e = np.asarray(elbow, float) - root
    return 1 if (-v[1] * e[0] + v[0] * e[1]) >= 0 else -1


def fk(root, th, be, l1=None, l2=None):
    """shoulder angle th, elbow bend be (degrees, relative) -> elbow, wrist"""
    l1 = L_UP if l1 is None else l1; l2 = L_FORE if l2 is None else l2
    R0 = np.asarray(root, float); t1 = np.radians(th); t2 = np.radians(th + be)
    E = R0 + l1 * np.array([np.cos(t1), np.sin(t1)])
    return E, E + l2 * np.array([np.cos(t2), np.sin(t2)])


def angles(a):
    R0, E, W = (np.asarray(a[k], float) for k in ('root', 'elbow', 'wrist'))
    th = float(np.degrees(np.arctan2(*(E - R0)[::-1])))
    ph = float(np.degrees(np.arctan2(*(W - E)[::-1])))
    return th, (ph - th + 180.0) % 360.0 - 180.0


def _elbow_path(a, n):
    R0, E, W = (np.asarray(a[k], float) for k in ('root', 'elbow', 'wrist'))
    l1, l2 = np.hypot(*(E - R0)), np.hypot(*(W - E))
    u1, u2 = (E - R0) / max(l1, 1e-6), (W - E) / max(l2, 1e-6)
    turn = np.arccos(np.clip(np.dot(u1, u2), -1, 1))
    t = float(min((ELBOW_R_WIDE if WIDE else ELBOW_R) * np.tan(turn / 2), 0.45 * min(l1, l2)))
    A_, B_ = E - u1 * t, E + u2 * t
    s = np.linspace(0, 1, 40)[:, None]
    arc = (1 - s) ** 2 * A_ + 2 * (1 - s) * s * E + s ** 2 * B_
    pts = np.vstack([np.linspace(R0, A_, 60, endpoint=False), arc, np.linspace(B_, W, 61)[1:]])
    return pts


def ctrl(a):
    """4 control points root, m1, m2, wrist (m1/m2 derived from 'mid' if absent)."""
    P0, P3 = np.array(a['root'], float), np.array(a['wrist'], float)
    if 'elbow' in a:
        E = np.array(a['elbow'], float)
        return np.array([P0, E, E, P3])
    if 'm1' in a:
        return np.array([P0, a['m1'], a['m2'], P3], float)
    M = np.array(a['mid'], float); C = 2 * M - 0.5 * (P0 + P3)
    q = lambda t: (1 - t) ** 2 * P0 + 2 * (1 - t) * t * C + t ** 2 * P3
    return np.array([P0, q(1 / 3), q(2 / 3), P3])

def bezier(root, mid, wrist, n=400, a=None):
    """centripetal Catmull-Rom through the 4 control points, resampled by arc length."""
    if a is not None and 'elbow' in a:
        pts = _elbow_path(a, n)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); L = np.concatenate([[0], np.cumsum(seg)])
        u = np.linspace(0, L[-1], n)
        pts = np.stack([np.interp(u, L, pts[:, 0]), np.interp(u, L, pts[:, 1])], 1)
        tan = np.gradient(pts, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True) + 1e-9
        return pts, tan, u / max(L[-1], 1e-6)
    C = ctrl(a if a is not None else {'root': root, 'mid': mid, 'wrist': wrist})
    P = np.vstack([2 * C[0] - C[1], C, 2 * C[-1] - C[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        t0 = 0; t1 = t0 + np.linalg.norm(p1 - p0) ** 0.5 + 1e-6; t2 = t1 + np.linalg.norm(p2 - p1) ** 0.5 + 1e-6; t3 = t2 + np.linalg.norm(p3 - p2) ** 0.5 + 1e-6
        tt = np.linspace(t1, t2, 60, endpoint=False)[:, None]
        A1 = (t1 - tt) / (t1 - t0) * p0 + (tt - t0) / (t1 - t0) * p1
        A2 = (t2 - tt) / (t2 - t1) * p1 + (tt - t1) / (t2 - t1) * p2
        A3 = (t3 - tt) / (t3 - t2) * p2 + (tt - t2) / (t3 - t2) * p3
        B1 = (t2 - tt) / (t2 - t0) * A1 + (tt - t0) / (t2 - t0) * A2
        B2 = (t3 - tt) / (t3 - t1) * A2 + (tt - t1) / (t3 - t1) * A3
        out.append((t2 - tt) / (t2 - t1) * B1 + (tt - t1) / (t2 - t1) * B2)
    pts = np.vstack(out + [C[-1:]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); L = np.concatenate([[0], np.cumsum(seg)])
    u = np.linspace(0, L[-1], n)
    pts = np.stack([np.interp(u, L, pts[:, 0]), np.interp(u, L, pts[:, 1])], 1)
    tan = np.gradient(pts, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True) + 1e-9
    return pts, tan, u / max(L[-1], 1e-6)

def render_arm(canvas, a, extend=12.0, back=None):
    """draw one tube arm onto premultiplied RGBA canvas (SS scale). returns wrist tangent."""
    pts, tan, t = bezier(None, None, None, a=a)
    # extend a little beyond the wrist so the sleeve tucks under the glove
    ext = pts[-1] + tan[-1] * np.linspace(0, extend, 12)[1:, None]
    pts = np.vstack([pts, ext]); tan = np.vstack([tan, np.repeat(tan[-1:], 11, 0)]); t = np.concatenate([t, np.ones(11)])
    P = pts * SS
    wr = a.get('w_root', W_ROOT) * a.get('wscale', 1.0); ww = a.get('w_wrist', W_WRIST) * a.get('wscale', 1.0)
    bul = a.get('bulge', 4.0) * a.get('wscale', 1.0)
    half = (wr + (ww - wr) * t + bul * np.sin(np.pi * np.clip(t, 0, 1))) * SS / 2   # half green width per sample
    photo_sleeve = WIDE and 'elbow' in a
    if photo_sleeve:
        l1 = float(np.hypot(*np.subtract(a['elbow'], a['root']))); l2 = float(np.hypot(*np.subtract(a['wrist'], a['elbow'])))
        te = l1 / max(l1 + l2, 1e-6); tt = np.clip(t, 0, 1); ws = a.get('wscale', 1.0)
        tu = np.clip(tt / max(te, 1e-6), 0, 1); tf = np.clip((tt - te) / max(1 - te, 1e-6), 0, 1)
        up = PW_ROOT + (PW_ELBOW - PW_ROOT) * tu + PW_PUFF * np.sin(np.pi * tu)
        if FIXED_ROOTS:              # 1.7b: a soft shoulder (the sleeve starts round and full on the chest)
            up = up + SHOULDER_PUFF * np.exp(-(tt * (l1 + l2) / 14.0) ** 2)
        fo = PW_ELBOW + (PW_WRIST - PW_ELBOW) * tf + PW_PUFF * np.sin(np.pi * tf)
        half = np.where(tt < te, up, fo) * ws * SS
    so = STROKE * SS
    if photo_sleeve and PHOTO_TEX is None:      # Classic twin of a photo frame (light passes): same outer silhouette
        half = np.maximum(half - so, 2.0 * SS)
    R = half.max() + so + 3
    x0, y0 = np.floor(P.min(0) - R).astype(int); x1, y1 = np.ceil(P.max(0) + R).astype(int)
    H, W = canvas.shape[:2]
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return tan[-1]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    q = np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], 1)
    d, i = cKDTree(P).query(q)
    nrm = np.stack([-tan[i, 1], tan[i, 0]], 1)
    rel = q - P[i]
    sd = (rel * nrm).sum(1)                         # signed distance across
    along = (rel * tan[i]).sum(1)
    hw = half[i]
    # rounded caps: at the root, distance is radial
    dist = np.where((i == 0) & (along < 0), d, np.abs(sd))
    dist = np.where((i == len(P) - 1) & (along > 0), d, dist)
    s = np.clip(sd / hw, -1, 1)
    # 3D tube normal -> cel lighting
    nz = np.sqrt(np.clip(1 - s ** 2, 0, 1))
    n3 = np.stack([s * nrm[:, 0], s * nrm[:, 1], nz], 1)
    lit = n3 @ LIGHT
    if PHOTO_TEX is None:
        col = np.where((lit < a.get('shadow_th', 0.15))[:, None], SLEEVE_SHADOW, SLEEVE_MID)
        hi = (lit > a.get('hi_th', 0.93))
        col = np.where(hi[:, None], SLEEVE_HI, col)
        edge_col = OUTLINE
    elif photo_sleeve:
        # 1.7: exactly the static photo sleeves: their colour profile across the sleeve (lit side from the light
        # direction), their weave, a stitched seam on both sides, a thin dark-brown rim, rounded soft ends
        seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        u = (seg[i] + along) / SS
        sx = np.clip(sd / np.maximum(hw, 1e-3), -1, 1)
        k = nrm @ L2D                                   # >0: the +side of the sleeve faces the light
        w = np.clip(np.abs(k) / 0.45, 0, 1); w = w * w * (3 - 2 * w)
        lit_x = -sx * np.sign(k + 1e-9)
        col = w[:, None] * _prof(lit_x) + (1 - w[:, None]) * 0.5 * (_prof(sx) + _prof(-sx))
        # rounded ends: the cap region is shaded like the sleeve edge (pillow end, not a cut tube)
        capd = np.where(dist > np.abs(sd) + 0.5, np.clip(dist / np.maximum(hw, 1e-3), 0, 1), 0.0)
        col = col * (1 - 0.18 * capd ** 2)[:, None]
        if not a.get('_split', 0.0):
            # the shoulder end comes out from under the shell: soft occlusion there (no loose sausage end on the body)
            ar = seg[i] / SS + along * (i == 0) / SS
            col = col * (1 - 0.42 * np.clip(1 - ar / 16.0, 0, 1) ** 1.6)[:, None]
        det = _detail(); th, tw = det.shape
        v = (sd + hw) / SS
        col = col * det[v.astype(np.int64) % th, u.astype(np.int64) % tw][:, None]
        # stitched seam
        dpx = np.abs(np.abs(sd) - STITCH_X * hw) / SS
        on = np.where(np.mod(u, STITCH_P) < STITCH_ON, 1.0, 0.55) * (dist <= np.abs(sd) + 0.5)    # seam groove + stitches
        st_a = np.clip(STITCH_W + 0.5 - dpx, 0, 1) * on
        col = col * (1 - 0.42 * st_a)[:, None]
        edge_col = RIM_BGR
        rim = 1.5 * SS
        a_all_p = np.clip(hw - dist + 0.5, 0, 1)
        a_fill_p = np.clip(hw - rim - dist + 0.5, 0, 1)
    else:
        # photo fabric: weave texture laid along the arm (u = arc length, v = across), smooth tube shading,
        # a soft darker fold at the edge instead of an outline
        seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        u = seg[i] + along
        v = sd + hw
        th, tw = PHOTO_TEX.shape[:2]
        tex = PHOTO_TEX[(v.astype(np.int64) % th), (u.astype(np.int64) % tw)]
        shade = np.clip(0.50 + 1.05 * lit, 0.42, 1.22) / (0.50 + 1.05 * LIGHT[2])
        edge = np.clip((np.abs(sd) / np.maximum(hw, 1e-3) - 0.72) / 0.28, 0, 1)
        col = tex * (shade * (1 - 0.35 * edge ** 1.5))[:, None]
        edge_col = col * 0.55
        so_p = so * 0.35
        a_all_p = np.clip(hw + so_p - dist + 0.5, 0, 1)
    # coverage (anti-aliased)
    a_fill = np.clip(hw - dist + 0.5, 0, 1) if not (photo_sleeve and PHOTO_TEX is not None) else a_fill_p
    a_all = np.clip(hw + so - dist + 0.5, 0, 1) if PHOTO_TEX is None else a_all_p
    rgb = col * a_fill[:, None] + edge_col * (1 - a_fill[:, None])
    src = np.concatenate([rgb * a_all[:, None], a_all[:, None]], 1).reshape(y1 - y0, x1 - x0, 4)
    split = a.get('_split', 0.0)
    hole = a.get('_hole')
    if back is not None and hole:
        # shoulder in an oval opening of the body side: inside it the arm is behind the body (still seen
        # outside the silhouette), just outside it a soft contact shadow on the sleeve
        cx, cy = np.asarray(a['root'], float) * SS; rx, ry = hole[0] * SS, hole[1] * SS
        e = np.sqrt(((q[:, 0] - cx) / rx) ** 2 + ((q[:, 1] - cy) / ry) ** 2)
        near = t[i] < 0.45
        wb = (np.clip((1 - e) * min(rx, ry) + 0.5, 0, 1) * near).reshape(y1 - y0, x1 - x0, 1)
        occ = (np.clip(1 - (e - 1) / 0.45, 0, 1) ** 1.6 * 0.5 * near).reshape(y1 - y0, x1 - x0, 1)
        src = np.concatenate([src[..., :3] * (1 - occ), src[..., 3:]], 2)
        db = back[y0:y1, x0:x1]; sb = src * wb
        db[:] = sb + db * (1 - sb[..., 3:])
        src = src * (1 - wb)
    elif back is not None and split > 0:
        isb = (t[i] < split).reshape(y1 - y0, x1 - x0, 1)
        db = back[y0:y1, x0:x1]; sb = src * isb
        db[:] = sb + db * (1 - sb[..., 3:])
        src = src * (~isb)
    dst = canvas[y0:y1, x0:x1]
    dst[:] = src + dst * (1 - src[..., 3:])
    return tan[-len(ext) - 1]

def place_glove(canvas, a, wtan):
    gl, meta = gloves()
    name = a['glove']; spr = gl[name]; m = meta.get(name, {})
    spr = spr.copy()
    wrist = np.array(m.get('wrist', [spr.shape[1] / 2, spr.shape[0] / 2]), float)
    sdir = np.array(m.get('sleeve_dir', [0, 1]), float)
    if a.get('mirror'):
        spr = spr[:, ::-1].copy(); wrist[0] = spr.shape[1] - 1 - wrist[0]; sdir[0] = -sdir[0]
    # want sprite sleeve_dir to point back along the arm (-wtan)
    want = -np.asarray(wtan, float)
    ang = np.degrees(np.arctan2(want[1], want[0]) - np.arctan2(sdir[1], sdir[0])) + a.get('grot', 0.0)
    sc = a.get('gscale', 1.0) * m.get('size_fix', 1.0)
    if a.get('gfix') and 'origin_1024' in m:            # original glove, exactly where it was drawn
        M = np.float32([[1, 0, m['origin_1024'][0] * SS], [0, 1, m['origin_1024'][1] * SS]])
    else:
        target = np.array(a['wrist'], float) * SS
        M = cv2.getRotationMatrix2D((float(wrist[0]), float(wrist[1])), -ang, sc)
        M[:, 2] += target - wrist
    H, W = canvas.shape[:2]
    pm = spr.copy(); al = pm[..., 3:] / 255.0
    pm = np.concatenate([pm[..., :3] * al, al], 2)
    warped = cv2.warpAffine(pm, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    canvas[:] = warped + canvas * (1 - warped[..., 3:])
    return warped[..., 3]

_balpha = None
LAST_INFO = {}

def body_alpha():
    global _balpha
    if _balpha is None:
        _balpha = cv2.imread(os.path.join(ROOT, 'body_armless_alpha.png'), 0).astype(np.float32) / 255
    return _balpha

_bcore = None


def body_alpha_core():
    """1.7: body silhouette without the thin antennae (an arm in front of an antenna is still out of the body)"""
    global _bcore
    if _bcore is None:
        m = (body_alpha() > 0.02).astype(np.uint8)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
        _bcore = cv2.morphologyEx(m, cv2.MORPH_OPEN, k).astype(np.float32)
    return _bcore


def auto_split(a):
    """curve parameter after which the arm is in front: first point where the tube is
    completely outside the body silhouette (so the hand-over from behind->front is invisible)."""
    pts, tan, t = bezier(None, None, None, a=a)
    A = body_alpha() if 'elbow' not in a else body_alpha_core()
    r = (a.get('w_root', W_ROOT) + 2 * STROKE + a.get('bulge', 4.0)) / 2 + 2
    out = []
    for p, tg in zip(pts, tan):
        nrm = np.array([-tg[1], tg[0]])
        ok = True
        for k in np.linspace(-r, r, 7):
            x, y = p + nrm * k
            xi, yi = int(np.clip(x, 0, 1023)), int(np.clip(y, 0, 1023))
            if A[yi, xi] > 0.02: ok = False; break
        out.append(ok)
    out = np.array(out)
    if not out.any():
        return 0.0
    if 'elbow' in a:                 # 1.7: the arm comes out from behind the body for good (not in a gap between shell plates)
        K = 30
        run = np.convolve(out.astype(int), np.ones(K, int), 'full')[K - 1:]
        okk = np.nonzero(run >= K)[0]
        j = int(okk[0]) if len(okk) else int(np.argmax(out))
        return float(t[min(len(t) - 1, j + 3)])
    j = int(np.argmax(out))
    return float(t[min(len(t) - 1, j + 3)])

def render_layers(pose):
    """returns (back, front) premultiplied RGBA float layers at 1024 (rgb 0..255, alpha 0..1).
    back = arm parts that are behind the body (visible only outside the silhouette).
    LAST_INFO gets per-glove visible fraction and wrist positions (for QC)."""
    H = W = int(1024 * SS)
    back = np.zeros((H, W, 4), np.float32)
    order = pose.get('order', ['L', 'R'])         # first = back; 'L' = arm+glove, or 'L.arm' / 'L.glove'
    items = []
    for o in order:
        items += [o + '.arm', o + '.glove'] if '.' not in o else [o]
    canvas = np.zeros((H, W, 4), np.float32)
    wt = {}
    stack = []                                     # (kind, side, item alpha @ quarter res)
    q = lambda m: cv2.resize(m, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    for it in items:
        side, part = it.split('.')
        a = pose[side]
        a0 = canvas[..., 3].copy()
        if part == 'arm':
            a = dict(a)
            a['_split'] = auto_split(a) if (not FIXED_ROOTS and pose.get('behind', True) and a.get('behind', side == 'L')) else ARM_TUCK
            if FIXED_ROOTS and ARM_HOLE:
                a['_hole'] = ARM_HOLE
            wt[side] = render_arm(canvas, a, back=back)
            ia = np.clip((canvas[..., 3] - a0) / np.maximum(1 - a0, 1e-3), 0, 1)
            stack.append(('arm', side, q(ia)))
        else:
            if side not in wt:
                wt[side] = bezier(None, None, None, a=a)[1][-1]
            stack.append(('glove', side, q(place_glove(canvas, a, wt[side]))))
    cover = np.zeros_like(stack[0][2]); info = {}
    for kind, side, ia in reversed(stack):
        if kind == 'glove':
            tot = float(ia.sum()) + 1e-6
            info[side] = {'visible': float((ia * (1 - cover)).sum()) / tot, 'area': tot * 16 / SS / SS,
                          'wrist': list(map(float, pose[side]['wrist']))}
        cover = cover + ia * (1 - cover)
    LAST_INFO.clear(); LAST_INFO.update(info)
    r = lambda c: cv2.resize(c, (1024, 1024), interpolation=cv2.INTER_AREA)
    return r(back), r(canvas)


def render_layer(pose):
    return render_layers(pose)[1]

def composite(pose, base=None, base_alpha=None):
    """body (opaque inside its silhouette) with arms; returns rgb (0..255) and alpha (0..1)."""
    b = body() if base is None else base
    A = body_alpha() if base_alpha is None else base_alpha
    back, front = render_layers(pose)
    # back arms under the body: premultiplied over
    rgb = b * A[..., None] + back[..., :3] * (1 - A[..., None])
    al = A + back[..., 3] * (1 - A)
    rgb = front[..., :3] + rgb * (1 - front[..., 3:])
    al = front[..., 3] + al * (1 - front[..., 3])
    return rgb / np.maximum(al[..., None], 1e-4) * (al[..., None] > 0), al

# --- pose interpolation ---------------------------------------------------------------
HEAD_C, HEAD_R = np.array([485.0, 318.0]), np.array([195.0 + 85, 152.0 + 70])   # head + glove clearance


def _bow(wa, wb):
    """Arc offset (at mid-transition) so a wrist travelling from wa to wb goes around the
    head instead of straight across the face. Zero when the straight path is clear."""
    wa, wb = np.asarray(wa, float), np.asarray(wb, float)
    best = np.zeros(2)
    for u in np.linspace(0.2, 0.8, 7):
        pnt = (1 - u) * wa + u * wb
        d = (pnt - HEAD_C) / HEAD_R
        r = float(np.hypot(*d))
        if r < 1.0:
            n = d / max(r, 1e-3)
            push = (HEAD_C + n * HEAD_R - pnt) / max(np.sin(np.pi * u), 0.5)
            if np.hypot(*push) > np.hypot(*best):
                best = push
    return best


SEP_TABLE = {}         # 'from>to': [sign, px]  (assets/puppet/sep_table.json, measured offline)
SEP_OVERRIDE = None    # used by the offline optimiser
GLOVE_SEP = 125.0     # min. distance between the two wrists while arms (un)cross


def _cross_sep(p, q, u):
    """When both wrists pass the same spot (arms crossing / uncrossing) push them apart
    vertically around that moment, so the two gloves never merge into one blob."""
    zero = {'L': np.zeros(2), 'R': np.zeros(2)}
    def gc(c):                        # approx. glove centre: past the wrist along the forearm
        v = c[3] - c[2]
        return c[3] + v / max(np.hypot(*v), 1e-3) * 42.0
    CLa, CLb, CRa, CRb = ctrl(p['L']), ctrl(q['L']), ctrl(p['R']), ctrl(q['R'])
    lb, rb = CLb[3], CRb[3]
    ts = np.linspace(0, 1, 41)
    d = []
    for t in ts:
        cl = gc((1 - t) * CLa + t * CLb); cr = gc((1 - t) * CRa + t * CRb)
        d.append(np.hypot(*(cl - cr)))
    k = int(np.argmin(d)); dmin, tc = d[k], ts[k]
    key = f"{p.get('_name', '?')}>{q.get('_name', '?')}"
    tab = SEP_TABLE.get(key) if SEP_OVERRIDE is None else SEP_OVERRIDE
    if dmin >= GLOVE_SEP and not tab:
        return zero
    w = float(np.exp(-((u - tc) / 0.26) ** 2))
    if tab:                           # measured best direction / strength for this pose pair
        s, need = float(tab[0]), float(tab[1])
    else:                             # default: the wrist that ends lower goes below
        need = (GLOVE_SEP - dmin) / 2.0
        s = 1.0 if lb[1] >= rb[1] else -1.0
    return {'L': np.array([0.0, s * need * w]), 'R': np.array([0.0, -s * need * w])}


MAX_GLOVE_TURN = 40.0   # degrees a glove may turn away from its drawn angle during a move


def _wtan(a):
    return bezier(None, None, None, a=a)[1][-1]


def _ang(t):
    return float(np.degrees(np.arctan2(t[1], t[0])))


_swap_cache = {}


def _glove_swap_u(A, B):
    """u at which the target glove fits the current forearm angle better than the source one."""
    key = (json.dumps(A, sort_keys=True, default=str), json.dumps(B, sort_keys=True, default=str))
    if key in _swap_cache:
        return _swap_cache[key]
    us = 0.5
    if A.get('glove') != B.get('glove') or A.get('mirror') != B.get('mirror'):
        ta, tb = _ang(_wtan(A)), _ang(_wtan(B))
        CA, CB = ctrl(A), ctrl(B)
        for u in np.linspace(0.2, 0.8, 25):
            CC = (1 - u) * CA + u * CB
            cur = _ang(_wtan({'root': CC[0], 'm1': CC[1], 'm2': CC[2], 'wrist': CC[3]}))
            da = abs((cur - ta + 180) % 360 - 180); db = abs((cur - tb + 180) % 360 - 180)
            if db < da:
                us = float(u); break
        else:
            us = 0.8
    _swap_cache[key] = us
    return us


_plan_cache = {}
LEAD = 0.15             # one arm may start a little later (classic overlap) when that keeps the gloves apart


def _gc(E, W):
    v = np.asarray(W, float) - E
    return np.asarray(W, float) + v / max(np.hypot(*v), 1e-3) * 42.0


OVERSHOOT = 1.2          # 1.7b: the arm swings ~4 % past the target and settles (real moves overshoot 1.5-3 %)
EX_REF = 0.45            # 1.7b: tracked reference moves - the elbow bend leads the shoulder turn


def _over(u):
    return u + OVERSHOOT * u ** 4 * (1.0 - u)


def _arm_at(pl, u, tab=None, over=False):
    th0, dth, be0, be1, r0, r1, ex, o = pl
    if o:
        u = float(np.clip((u - o) / (1 - o), 0, 1))
    if tab is not None:              # even speed along the arc (the ease-in / ease-out stays)
        u = float(np.interp(u, tab[1], tab[0]))
    root = (1 - u) * np.asarray(r0, float) + u * np.asarray(r1, float)
    if over:
        u = _over(u)
    ub = u + ex * u * (1.0 - u)      # the elbow may open / close a little before or after the shoulder turns
    E, W = fk(root, th0 + dth * u, (1 - ub) * be0 + ub * be1)
    return root, E, W


def _plan(p, q):
    """how the two arms move from pose p to pose q: shoulder turn direction + which arm leads.
    Chosen so the gloves do not sweep through the head and do not run into each other."""
    key = (json.dumps([p['L'], p['R']], sort_keys=True, default=str), json.dumps([q['L'], q['R']], sort_keys=True, default=str))
    if key in _plan_cache:
        return _plan_cache[key]
    opts = {}
    for side in ('L', 'R'):
        A, B = p[side], q[side]
        tA, bA = angles(A); tB, bB = angles(B)
        d = (tB - tA + 180.0) % 360.0 - 180.0
        ds = [d] + ([d - 360.0 * np.sign(d)] if abs(d) > 100 else [])
        moving = np.hypot(*(np.subtract(A['wrist'], B['wrist']))) > 6 or abs(d) > 3
        bs = [bB] + ([bB - 360.0 * np.sign(bB - bA)] if bA * bB < 0 and abs(bB - bA) > 60 else [])   # elbow flips side: straight through, or folded through (hand passes in front of the shoulder)
        opts[side] = [(tA, x, bA, b_, A['root'], B['root'], ex) for x in ds for b_ in bs for ex in ((EX_REF, 0.0, 1.0, -0.5) if moving else (0.0,))], moving
    leads = [(0.0, 0.0)] + ([(x, 0.0) for x in (LEAD, 2 * LEAD)] + [(0.0, x) for x in (LEAD, 2 * LEAD)]
                            if opts['L'][1] and opts['R'][1] else [])
    hp = lambda c: max(0.0, 1.0 - float(np.hypot(*((c - HEAD_C) / HEAD_R))))
    us = np.linspace(0.05, 0.95, 19)
    best = None
    for oL in opts['L'][0]:
        for oR in opts['R'][0]:
            for lL, lR in leads:
                pl = {'L': oL + (lL,), 'R': oR + (lR,)}
                g = {s_: [_gc(*_arm_at(pl[s_], uu)[1:]) for uu in (0.0, 1.0)] for s_ in ('L', 'R')}
                d0, d1 = np.hypot(*(g['L'][0] - g['R'][0])), np.hypot(*(g['L'][1] - g['R'][1]))
                cost = 0.0; prev = None
                for uu in us:
                    c = {}
                    for s_ in ('L', 'R'):
                        _, E, W = _arm_at(pl[s_], uu); c[s_] = _gc(E, W)
                        e0, e1 = hp(g[s_][0]), hp(g[s_][1])
                        cost += 2500.0 * max(0.0, hp(c[s_]) - max((1 - uu) * e0 + uu * e1, 0.9 * max(e0, e1)))
                        cost += 1.5 * max(0.0, c[s_][1] - max(g[s_][0][1], g[s_][1][1]) - 15.0)      # no big dip below both ends
                    dd = np.hypot(*(c['L'] - c['R']))
                    cost += 8.0 * max(0.0, min(GLOVE_SEP, (1 - uu) * d0 + uu * d1) - dd)
                    if prev is not None:
                        cost += 0.3 * sum(np.hypot(*(c[s_] - prev[s_])) for s_ in ('L', 'R'))
                    prev = c
                cost += 6.0 * (lL + lR) / LEAD          # overlap only when it helps
                cost += 4.0 * ((pl['L'][6] not in (0.0, EX_REF)) + (pl['R'][6] not in (0.0, EX_REF))) + 1.5 * ((pl['L'][6] == 0.0 and opts['L'][1]) + (pl['R'][6] == 0.0 and opts['R'][1]))
                if best is None or cost < best[0]:
                    best = (cost, pl)
    if len(_plan_cache) > 2000:
        _plan_cache.clear()
    for s_ in ('L', 'R'):
        uu = np.linspace(0, 1, 61); o = best[1][s_][-1]
        q_ = [(_arm_at(best[1][s_], x * (1 - o) + o if o else x)[1:]) for x in uu]
        pts = np.array([_gc(E, W) for E, W in q_]); el = np.array([E for E, W in q_])
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1) + 0.5 * np.linalg.norm(np.diff(el, axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        best[1]['tab' + s_] = (uu, cum / cum[-1]) if cum[-1] > 4 else None
    # which glove passes below when they come close (decided once per move -> no flip in between)
    ds_ = []
    for x in np.linspace(0.02, 0.98, 49):
        gg = {s_: _gc(*_arm_at(best[1][s_], x, best[1].get('tab' + s_))[1:]) for s_ in ('L', 'R')}
        v_ = gg['R'] - gg['L']; ds_.append((float(np.hypot(*v_)), v_[1]))
    dm = min(ds_)
    best[1]['pass_sign'] = 1.0 if dm[1] >= 0 else -1.0
    _plan_cache[key] = best[1]
    return best[1]


def _lerp_fk(p, q, u):
    out = {'order': (p if u < 0.5 else q).get('order', ['L', 'R']), 'behind': (p if u < 0.5 else q).get('behind', True)}
    pl = _plan(p, q)
    for side in ('L', 'R'):
        A, B = p[side], q[side]
        root, E, W = _arm_at(pl[side], u, pl.get('tab' + side), over=True)
        c = {'root': [float(root[0]), float(root[1])], 'elbow': [float(E[0]), float(E[1])], 'wrist': [float(W[0]), float(W[1])]}
        uu = float(np.clip((u - pl[side][-1]) / (1 - pl[side][-1]), 0, 1)) if pl[side][-1] else u
        for k in ['gscale', 'wscale']:
            c[k] = (1 - uu) * A.get(k, 1.0) + uu * B.get(k, 1.0)
        # glove drawing swaps when the forearm points more like the target pose than like the start pose
        fa = lambda a_: _ang(np.subtract(a_['wrist'], a_['elbow']))
        cur = _ang(W - E)
        dA = abs((cur - fa(A) + 180) % 360 - 180); dB = abs((cur - fa(B) + 180) % 360 - 180)
        src = A if (uu < 0.5 if A.get('glove') == B.get('glove') and A.get('mirror') == B.get('mirror') else (dA <= dB and uu < 0.8) or uu < 0.2) else B
        c['glove'] = src['glove']; c['mirror'] = src.get('mirror', False); c['grot'] = src.get('grot', 0.0)
        c['gfix'] = src.get('gfix', False) and (u in (0.0, 1.0))
        if 'behind' in src:
            c['behind'] = src['behind']
        if 0.0 < u < 1.0 and not src['glove'].startswith('O_'):
            d = cur - fa(src)
            d = (d + 180.0) % 360.0 - 180.0
            if abs(d) > MAX_GLOVE_TURN:
                c['grot'] = c['grot'] - (d - np.sign(d) * MAX_GLOVE_TURN)
        for k in ['w_root', 'w_wrist', 'shadow_th']:
            if k in A or k in B: c[k] = (1 - uu) * A.get(k, {'w_root': W_ROOT, 'w_wrist': W_WRIST, 'shadow_th': 0.08}[k]) + uu * B.get(k, {'w_root': W_ROOT, 'w_wrist': W_WRIST, 'shadow_th': 0.08}[k])
        out[side] = c
    if 0.0 < u < 1.0:
        # gloves passing each other (arms crossing / uncrossing): push them apart, arms keep their length (IK)
        EL, WL = np.array(out['L']['elbow']), np.array(out['L']['wrist'])
        ER, WR = np.array(out['R']['elbow']), np.array(out['R']['wrist'])
        v = _gc(ER, WR) - _gc(EL, WL); d = float(np.hypot(*v))
        need = PASS_SEP - d
        if need > 0:
            n = np.array([0.0, pl['pass_sign']])        # open them vertically (one passes over the other), fixed per move
            for side, sg, E_, W_ in (('L', -1.0, EL, WL), ('R', 1.0, ER, WR)):
                c = out[side]
                e2, w2 = ik(c['root'], W_ + sg * n * need * 0.5, bend_side(np.array(c['root'], float), E_, W_))
                c['elbow'] = [float(e2[0]), float(e2[1])]; c['wrist'] = [float(w2[0]), float(w2[1])]
    return out


PASS_SEP = 105.0         # min. distance of the glove centres while the arms move


def path_len(p, q):
    """1.7: how far each glove really travels on the planned (arc) move - the hand timing uses it"""
    if not all('elbow' in x[s_] for x in (p, q) for s_ in ('L', 'R')):
        return None
    pl = _plan(p, q); best = 0.0
    for s_ in ('L', 'R'):
        pts = [_arm_at(pl[s_], uu)[2] for uu in np.linspace(0, 1, 49)]
        best = max(best, float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1))) / (1.0 - pl[s_][-1]))   # a late arm moves faster
    return best


def lerp_pose(p, q, u):
    """u in 0..1 (already eased). gloves swap at u=0.5; geometry interpolates."""
    if all('elbow' in x[s_] for x in (p, q) for s_ in ('L', 'R')):
        return _lerp_fk(p, q, u)
    out = {'order': (p if u < 0.5 else q).get('order', ['L', 'R']), 'behind': (p if u < 0.5 else q).get('behind', True)}
    sep = _cross_sep(p, q, u)
    for side in ['L', 'R']:
        A, B = p[side], q[side]; c = {}
        CA, CB = ctrl(A), ctrl(B); CC = (1 - u) * CA + u * CB
        CC = CC + np.sin(np.pi * u) * _bow(CA[3], CB[3])[None, :] * np.array([[0], [0.3], [0.65], [1.0]])
        CC = CC + sep[side][None, :] * np.array([[0], [0.25], [0.6], [1.0]])
        c['root'], c['m1'], c['m2'], c['wrist'] = [list(x) for x in CC]
        for k in ['gscale', 'wscale']:
            c[k] = (1 - u) * A.get(k, 1.0) + u * B.get(k, 1.0)
        us = _glove_swap_u(A, B)
        src = A if u < us else B
        c['glove'] = src['glove']; c['mirror'] = src.get('mirror', False); c['grot'] = src.get('grot', 0.0)
        c['gfix'] = src.get('gfix', False) and (u in (0.0, 1.0))
        if 'behind' in src:
            c['behind'] = src['behind']
        if 0.0 < u < 1.0 and not src['glove'].startswith('O_'):
            # keep the glove near its drawn angle (thumb stays on the right side): the wrist bends instead
            d = _ang(_wtan(c)) - _ang(_wtan(src))
            d = (d + 180.0) % 360.0 - 180.0
            if abs(d) > MAX_GLOVE_TURN:
                c['grot'] = c['grot'] - (d - np.sign(d) * MAX_GLOVE_TURN)
        for k in ['w_root', 'w_wrist', 'shadow_th']:
            if k in A or k in B: c[k] = (1 - u) * A.get(k, {'w_root': W_ROOT, 'w_wrist': W_WRIST, 'shadow_th': 0.08}[k]) + u * B.get(k, {'w_root': W_ROOT, 'w_wrist': W_WRIST, 'shadow_th': 0.08}[k])
        out[side] = c
    return out

def ease(u):
    return u * u * (3 - 2 * u)


def travel(p, q):
    """largest distance a wrist / elbow travels between two poses (1024 px)."""
    d = 0.0
    for side in ['L', 'R']:
        a_, b_ = ctrl(p[side]), ctrl(q[side])
        lin = float(np.linalg.norm(a_ - b_, axis=1).max())
        bw = float(np.hypot(*_bow(a_[3], b_[3])))
        d = max(d, float(np.hypot(lin, 2.0 * bw)))     # arc length (approx.)
    return d
