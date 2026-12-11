"""Frame state solver + renderer.

state(t) = hand mix, face mix, mouth shape, blink, look, tilt/tremble/breath
Transitions never cross-dissolve the eyes: an expression change happens
behind a blink (eyes closed for the middle of the transition), brows/cheeks/
mouth dissolve underneath. Hands change with a short dissolve (or drawn
in-betweens when the asset pack has them: hands.<a>__<b> entries).
"""
import os, json, math, hashlib
import numpy as np, cv2
from . import compose as C
from . import puppet as P
from . import photo as PH
from . import views as VW
from .timeline import value_at

STYLE = 'classic'        # 'classic' | 'photo' (env MASCOT_STYLE, set by lumo_app --style)
LAST_CLASSIC = None      # photo style: the Classic frame of the last render_state() (rgb, alpha) - passes use its geometry
_LAST_MOUTH = None


def photo_dir(assets_dir):
    return os.path.join(os.path.dirname(os.path.abspath(assets_dir)), 'assets_photo')


def set_style(style, assets_dir):
    global STYLE
    style = (style or 'classic').lower()
    if style == 'photo' and not PH.available(photo_dir(assets_dir)):
        raise RuntimeError('photo style files missing: ' + photo_dir(assets_dir))
    if style != STYLE:
        _comp_cache.clear(); _lay_cache.clear()
    STYLE = style if style == 'photo' else 'classic'
    if STYLE == 'photo':
        PH.init(photo_dir(assets_dir), assets_dir)


class Assets:
    def __init__(self, d):
        self.dir = d
        self.m = json.load(open(os.path.join(d, 'manifest.json'), encoding='utf-8'))
        SPECIAL_FACES.clear(); SPECIAL_FACES.update(self.m.get('specials', {}).keys())
        VW.init(d, os.path.join(os.path.dirname(os.path.abspath(d)), 'assets_photo'))
        from . import CACHE as _CACHE
        C.init(d, os.path.join(_CACHE, 'masks_v151'))
        P.init(os.path.join(d, 'puppet'))
        for fn, fd in self.m['faces'].items():
            if 'mask_bottom' in fd:
                C.FACE_BOTTOM[fd['file']] = int(fd['mask_bottom'])
            if fd.get('mouthless'):
                C.MOUTHLESS.add(fd['file'])
                C.FACE_ORIG[fd['file']] = os.path.join(d, 'face_orig', fd['file'])
                if 'mouth_offset' in fd:
                    C.MOUTH_OFFSET[fd['file']] = tuple(float(v) for v in fd['mouth_offset'])
        if 'normal' in self.m['faces'] and self.m['faces']['normal'].get('mouthless'):
            C.MOUTHLESS_BASE = os.path.join(d, self.m['faces']['normal']['file'])
        set_style(os.environ.get('MASCOT_STYLE', 'classic'), d)

    def path(self, f):
        return os.path.join(self.dir, f)

    def face(self, name):
        if name not in self.m['faces'] and name in self.m.get('specials', {}):
            # a special full drawing used as a face: no mouth / blink / gaze of its own
            return {'file': None, 'mouthset': 'neutral', 'blink': False, 'look': False, 'special': True}
        if name not in self.m['faces']:
            raise KeyError(f'face "{name}" not in asset pack ({", ".join(self.m["faces"])})')
        return self.m['faces'][name]

    def hand(self, name):
        if name not in self.m['hands']:
            raise KeyError(f'hand "{name}" not in asset pack ({", ".join(self.m["hands"])})')
        return self.m['hands'][name]

    def mouth(self, mset, shape):
        if shape in (None, 'X'):
            return None
        for s in (mset, self.m.get('fallback_mouthset', 'neutral')):
            f = self.m['mouths'].get(s, {}).get(shape)
            if f:
                return f
        if shape == 'Dm':
            return self.mouth(mset, 'D')
        if shape in ('OO', 'EE'):
            return self.mouth(mset, {'OO': 'E', 'EE': 'B'}[shape])
        return None


def _smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _segment(track, t, duration):
    """(start, end) of the value on screen at t: start = its cue, end = the next cue with another value"""
    t0, cur = 0.0, (track[0][1] if track else None)
    for tt, vv in track:
        if tt <= t + 1e-9:
            if vv != cur:
                t0 = tt
            cur = vv
        else:
            if vv != cur:
                return t0, tt
    return t0, duration


def _mix_track(track, t, trans_track, default_trans):
    """-> (prev, cur, weight_of_cur, blink_window_flag)"""
    if not track:
        return None, None, 1.0
    cur, prev, tc = track[0][1], track[0][1], track[0][0]
    for tt, vv in track:
        if tt <= t + 1e-9:
            prev, cur, tc = cur, vv, tt
        else:
            break
    d = float(value_at(trans_track, tc, default_trans) or default_trans)
    # look-ahead: an upcoming cue starts its transition d/2 before the cue time
    tn, vn = _next_change(track, t)
    if tn is not None and vn != cur:
        dn = float(value_at(trans_track, tn, default_trans) or default_trans)
        if dn > 0 and t >= tn - dn / 2:
            return cur, vn, _smooth((t - (tn - dn / 2)) / dn)
    if prev == cur or d <= 0:
        return cur, cur, 1.0
    w = _smooth((t - (tc - d / 2)) / d) if t < tc + d / 2 else 1.0
    return prev, cur, w


TURN_STEPS = 4       # 1.5: quick turn 3/4 <-> mirror = 4 in-between drawings at the drawing rate (~0.33 s at 12 fps)


def _view_state(track, t, anim=12):
    """-> (from view, to view, u) ; u in (0, 1) only during the quick turn centred on the cue"""
    if not track:
        return ('34', '34', 1.0)
    cur, prev, tc = track[0][1], track[0][1], track[0][0]
    for tt, vv in track:
        if tt <= t + 1e-9:
            prev, cur, tc = cur, vv, tt
        else:
            break
    def u_of(tcue, a, b):
        n = VW.turn_steps(a, b)
        k = math.floor((t - (tcue - n / 2 / anim)) * anim + 1e-6)
        return round((k + 0.5) / n, 3)
    def half(a, b):
        return VW.turn_steps(a, b) / 2 / anim
    tn, vn = _next_change(track, t)
    if tn is not None and vn != cur and t >= tn - half(cur, vn) - 1e-9:
        return (cur, vn, u_of(tn, cur, vn))
    if prev != cur and t < tc + half(prev, cur) - 1e-9:
        return (prev, cur, u_of(tc, prev, cur))
    return (cur, cur, 1.0)


# 1.7b: timing of real gestures (18 tracked reference clips, 82 moves): duration grows with the square
# root of the wrist travel; progress follows the measured curve (fast start, long soft landing)
REF_PROG = [0, .030, .067, .109, .180, .251, .346, .430, .510, .593, .667, .713, .750, .803, .849, .893, .923,
            .948, .969, .988, 1.0]
REF_SW = 153.0          # px of one shoulder width of the reference people on the mascot


def ref_ease(u):
    u = min(1.0, max(0.0, float(u)))
    return float(np.interp(u, np.linspace(0, 1, len(REF_PROG)), REF_PROG))


def move_dur(a, b, opt, fps):
    """seconds of a move a -> b, whole drawings"""
    pa, pb = P.pose(a), P.pose(b)
    d = max(float(np.hypot(*np.subtract(pa[s]['wrist'], pb[s]['wrist']))) for s in ('L', 'R')) / REF_SW   # wrist displacement (as measured)
    T = 0.25 + 0.42 * math.sqrt(max(d, 0.0))     # reference: T ~ sqrt(d); cartoon-snappy for the long mascot arms
    # long arcs (elbow flips): slower, no big steps
    T = max(0.4, min(1.1, T), min(1.5, hand_travel(a, b) / 530.0)) * 560.0 / opt.get('hand_speed', 560.0)
    return math.ceil(T * fps - 1e-6) / fps


_HCUES = {}


def _hand_cues(tracks):
    """effective hand cues [(t, name, dur)]: a cue that arrives while the arms are still moving starts from
    exactly where the arms are (frozen in-between), a cue during a moving hold from that drawing."""
    key = (tuple((t_, v_) for t_, v_ in tracks['hand']), tuple(tracks.get('_hsnap', ())),
           tuple((t_, v_) for t_, v_ in tracks.get('trans', ())), P.HOLD_FPS)
    if key in _HCUES:
        return _HCUES[key]
    tr = tracks['hand']; snaps = tracks.get('_hsnap', ())
    is_snap = lambda t_: any(abs(t_ - s_) < 1e-6 for s_ in snaps)
    fps = P.HOLD_FPS
    out = []                        # (t, src, dst, dur, snap)
    for k, (tt, vv) in enumerate(tr):
        if k == 0:
            out.append((tt, vv, vv, 0.0, is_snap(tt))); continue
        pt, psrc, pdst, pdur, psnap = out[-1]
        src = pdst
        if not psnap and not is_snap(tt):
            el = tt - pt
            if pdur > 0 and el < pdur - 1e-6:            # interrupted move -> start from the in-between
                u = math.floor(el * fps + 1e-6) / fps / pdur
                src = P.freeze_name(P.lerp_pose(P.pose(psrc), P.pose(pdst), ref_ease(u)), pdst)
            elif pdst != vv:                              # from the drawing of the moving hold on screen
                kk = int(math.floor((el - pdur) * fps + 1e-6))
                ph = P.canon_phase(pdst, kk)
                if ph is not None:
                    src = pdst + '@' + str(ph)
        if is_snap(tt) or src == vv:
            dur = 0.0
        else:
            tv = next((v for t_, v in tracks['trans'] if abs(t_ - tt) < 1e-6), None)
            dur = max(float(tv), 1.0 / fps) if tv not in (None, '') else move_dur(src, vv, {}, fps)
        out.append((tt, src, vv, dur, is_snap(tt)))
    if len(_HCUES) > 8:
        _HCUES.clear()
    _HCUES[key] = out
    return out


def _hand_state(tracks, ta, opt):
    """puppet arms: (from_pose, to_pose, u). Geometry is interpolated (every frame a real in-between with
    exactly two arms); a reached pose keeps living ('pose@k' drawings of its moving hold)."""
    tr = tracks['hand']
    if not tr:
        return 'crossed', 'crossed', 1.0
    cues = _hand_cues(tracks)
    k = max([i for i, c in enumerate(cues) if c[0] <= ta + 1e-3] or [0])
    tc, src, dst, dur, snap = cues[k]
    fps = P.HOLD_FPS
    if snap:
        # manual rig animation: AE already interpolated it. But if the move INTO the rig is
        # still running, keep it going with a moving target (no jump when the rig switches on)
        ks = k
        while ks > 0 and cues[ks][4]:
            ks -= 1
        if ks > 0 and not cues[ks][4]:
            t0, p0, r0, d0 = cues[ks][0], cues[ks][1], cues[ks][2], cues[ks][3]
            u0 = (ta - t0) / max(d0, 1e-3)
            if p0 != r0 and d0 > 0 and 0 < u0 < 1.0 - 1e-6:
                return p0, dst, round(ref_ease(u0), 4)
        return dst, dst, 1.0
    if ta < tc:
        return src, src, 1.0
    if dur > 0 and ta - tc < dur - 1e-6:
        u = (ta - tc) / dur
        return src, dst, round(ref_ease(u), 4)
    if not opt.get('moving_holds', True):
        return dst, dst, 1.0
    kk = int(math.floor((ta - tc - dur) * fps + 1e-6))
    ph = P.canon_phase(dst, kk)
    h = dst if ph is None else dst + '@' + str(ph)
    return h, h, 1.0


def _eyes_at(tracks, ta, assets, f0, f1):
    """eye lock at this time (None = off / not possible with these faces)"""
    e = value_at(tracks.get('eyes', []), ta, None)
    if not e or e == 'off':
        return None
    if eyes_path_of(assets, e, f0) is None and eyes_path_of(assets, e, f1) is None:
        return None
    return e


def ease5(u):
    """quintic ease in/out (approved hand sample)"""
    return u * u * u * (u * (6 * u - 15) + 10)


def hand_travel(a, b):
    pa, pb = P.pose(a), P.pose(b)
    pl = P.path_len(pa, pb)
    if pl is not None:
        return pl
    return max(float(np.hypot(*np.subtract(pa[s]['wrist'], pb[s]['wrist']))) for s in ('L', 'R'))


def _next_change(track, t):
    for tt, vv in track:
        if tt > t:
            return tt, vv
    return None, None


def solve(tracks, mouth_keys, duration, opt, assets):
    """Returns list of per-frame state dicts at opt['fps'] with stepped animation timing."""
    fps = opt['fps']
    anim = opt.get('anim_fps', 12)            # faces / hands / body
    lip = opt.get('lip_fps', 18)              # mouth
    trans = opt.get('transition', 0.25)
    rng = np.random.default_rng(opt.get('seed', 7))
    # automatic blinks
    blinks, t = [], 1.2
    rate = opt.get('blink_rate', 1.0)
    while t < duration and rate > 0:
        blinks.append(t)
        t += rng.uniform(2.4, 5.0) / rate
    frames = []
    n = int(math.ceil(duration * fps))
    for i in range(n):
        t = i / fps
        ta = math.floor(t * anim + 1e-6) / anim          # stepped time for body/face
        tl = math.floor(t * lip + 1e-6) / lip            # stepped time for mouth
        f0, f1, wf = _mix_track(tracks['face'], ta, tracks['trans'], trans)
        sp_ph = None
        if f0 in SPECIAL_FACES or f1 in SPECIAL_FACES:
            # 1.7: a special is a whole drawing: hard cut on the cue (no dissolve with a face), then IN / HOLD / OUT
            f0 = f1 = (f1 if wf >= 0.5 else f0); wf = 1.0
            if f1 in SPECIAL_FACES:
                t0, t1 = _segment(tracks['face'], ta, duration)
                sp_ph = special_phase(t, t0, t1)
        hf = opt.get('hand_fps', 18)                     # 1.7: hands 18 drawings / s (smoother arms)
        P.HOLD_FPS = hf
        th_ = math.floor(t * hf + 1e-6) / hf
        h0, h1, wh = _hand_state(tracks, th_, dict(opt, anim_fps=hf))
        ey = _eyes_at(tracks, ta, assets, f0, f1)
        mshape = value_at(mouth_keys, tl, 'X')
        mset = value_at(tracks['mouthset'], ta, None) or assets.face(f1)['mouthset']
        hold = value_at(tracks.get('mouth', []), tl, None)
        if hold:                                   # "Mouth hold": one drawn mouth, lip-sync paused
            if hold == 'closed':
                mshape = 'X'
            else:
                mset, mshape = hold.split(':')
        # blink: during face transitions (hides the eye change) + automatic blinks
        blink = 0.0
        fsnap = False
        fa = assets.face(f1)
        if f0 != f1 and 0.0 < wf < 1.0:
            # eyes switch at the midpoint; close them over the half whose face can blink
            ok0, ok1 = assets.face(f0).get('blink', True), fa.get('blink', True)
            if (wf < 0.5 and ok0) or (wf >= 0.5 and ok1):
                blink = 1.0
            fsnap = ok0 or ok1          # the blink hides the switch -> clean snap, no dissolve
        if blink == 0.0 and tracks.get('eyes'):
            # eye lock starts / ends / changes: switch the eyes behind a short blink
            shown = f1 if wf >= 0.5 else f0
            e_now = eye_face(assets, ey, shown)
            for dt in (-1.0 / anim, 1.0 / anim):
                fb0, fb1, wfb = _mix_track(tracks['face'], ta + dt, tracks['trans'], trans)
                sb = fb1 if wfb >= 0.5 else fb0
                e_o = eye_face(assets, _eyes_at(tracks, ta + dt, assets, fb0, fb1), sb)
                if e_o != e_now and sb == shown:
                    if assets.face(e_now).get('blink', True) and assets.face(e_o).get('blink', True):
                        blink = 1.0
        efa = assets.face(eye_face(assets, ey, f1))
        if efa.get('blink', True) and blink == 0.0:
            br = efa.get('blink_rate', 1.0)
            for b in blinks:
                if b <= ta < b + (2 / anim) / max(br, 0.3):
                    blink = 1.0
        look = value_at(tracks['look'], ta, '0,0')
        lx, ly = [float(v) for v in str(look).split(',')] if ',' in str(look) else (0.0, 0.0)
        trem = float(value_at(tracks['tremble'], ta, fa.get('tremble', 0)) or 0) * opt.get('tremble', 1.0)
        tilt = float(value_at(tracks['tilt'], ta, 0) or 0)
        inten = float(value_at(tracks['intensity'], ta, 1.0) or 1.0) * opt.get('intensity', 1.0)
        inten = min(1.0, max(0.6, inten))      # below 60 % the colour mix would show ghosts of tears / blush
        breath = opt.get('breath', 1.0) * math.sin(2 * math.pi * ta / 3.6)
        k = int(round(ta * anim))
        jx, jy = (rng.normal(0, 1, 2) * 2.5 * trem) if trem > 0 else (0, 0)
        vw = _view_state(tracks.get('view', []), ta, anim)
        st = dict(t=round(t, 4), hand=(h0, h1, round(wh, 3)), face=(f0, f1, round(wf, 3)), eyes=ey, view=vw,
                  mouth=mshape, mset=mset, blink=blink, fsnap=fsnap, look=(lx, ly), tilt=tilt, intensity=inten,
                  breath=round(breath, 3), jitter=(round(float(jx), 2), round(float(jy), 2)))
        if sp_ph:
            st['sp'] = sp_ph
            st['blink'] = 0.0; st['fsnap'] = False; st['look'] = (0.0, 0.0)
        frames.append(st)
    return frames


# --------------------------------------------------------------- pixel side
_comp_cache = {}


def eyes_path_of(assets, eyes, face):
    """drawing path of a valid eye lock for this face, else None"""
    if not eyes or eyes == face or eyes not in assets.m['faces'] or face not in assets.m['faces']:
        return None
    ep, fp = assets.path(assets.face(eyes)['file']), assets.path(assets.face(face)['file'])
    return ep if C.eyelock_ok(ep, fp) else None


def _composite(assets, body_kind, face, mouth, mset, intensity, eyes=None):
    key = (body_kind, face, mouth, mset, round(intensity, 2), eyes)
    global _LAST_MOUTH
    if key in _comp_cache:
        img, _LAST_MOUTH = _comp_cache[key]
        return img
    body = assets.path('_base.png') if body_kind == 'base' else assets.path('puppet/body_armless.png')
    fpath = assets.path(assets.face(face)['file'])
    mfile = None if mouth == '_none' else assets.mouth(mset, mouth)
    ex = None if body_kind == 'base' else C.arm_zone(assets.path('puppet/arm_mask_orig.png'))
    ep = eyes_path_of(assets, eyes, face)
    img = C.compose(body, fpath, assets.path(mfile) if mfile else None, exclude=ex, rest=(mouth != '_none'), eyes_path=ep)
    mouth_m = C.LAST_MOUTH
    if intensity < 0.999 and face != 'normal':
        base = C.compose(body, assets.path(assets.face('normal')['file']), assets.path(mfile) if mfile else None, exclude=ex,
                         eyes_path=eyes_path_of(assets, eyes, 'normal'))
        # ghost-free: line art, eyes and mouth come from ONE drawing (never two pairs of eyes / double lines);
        # only colour (blush, tint, shading) is mixed between the expression and the plain face
        fm = C.face_mask(fpath)[..., None]
        src = img if intensity >= 0.5 else base
        lines = ((img.mean(2) < 0.42) | (base.mean(2) < 0.42)).astype(np.uint8)
        keep = cv2.dilate(lines, np.ones((5, 5), np.uint8)).astype(np.float32)
        keep = np.maximum(keep, cv2.dilate(C.eyes_mask(), np.ones((11, 11), np.uint8)))
        keep = np.maximum(keep, C.mouth_region())
        keep = cv2.GaussianBlur(keep, (0, 0), 1.2)[..., None]
        mix = img * intensity + base * (1 - intensity)
        if src is base:      # the mouth is always the current one
            src = src * (1 - C.mouth_region()[..., None]) + img * C.mouth_region()[..., None]
        img = img * (1 - fm) + (mix * (1 - keep) + src * keep) * fm
    if len(_comp_cache) > 5:                 # ~50 MB per entry: a few are enough (jobs come sorted by face)
        _comp_cache.pop(next(iter(_comp_cache)))
    _comp_cache[key] = (img, mouth_m)
    _LAST_MOUTH = mouth_m
    return img


def _shift_pupils(img, face_img, lx, ly, max_px=(34, 24)):
    """Move pupils inside the visible eyeball: detect the dark pupil blob inside
    each eye, repaint sclera, paste the pupil shifted, clip to the visible white."""
    if abs(lx) < 0.02 and abs(ly) < 0.02:
        return img
    out = img.copy()
    dx, dy = int(round(lx * max_px[0])), int(round(ly * max_px[1]))
    for (x, y, r) in C.EYES:
        r0 = r - 12
        x0, y0 = x - r, y - r
        crop = out[y0:y0 + 2 * r, x0:x0 + 2 * r]
        lum = crop.mean(2)
        disc = np.zeros(lum.shape, np.uint8); cv2.circle(disc, (r, r), r0, 1, -1)
        sat = crop.max(2) - crop.min(2)
        white = ((lum > 0.80) & (disc > 0)).astype(np.uint8)
        eyew = ((lum > 0.60) & (sat < 0.16) & (disc > 0)).astype(np.uint8)      # sclera incl. its soft shading
        dark = ((lum < 0.35) & (disc > 0)).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(dark)
        if n < 2:
            continue
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[i, cv2.CC_STAT_AREA] < 150:
            continue
        pm = (lab == i).astype(np.uint8)
        # include glints inside the pupil
        cnts, _ = cv2.findContours(pm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        hull = np.zeros_like(pm); cv2.drawContours(hull, [cv2.convexHull(cnts[0])], -1, 1, -1)
        hull = cv2.dilate(hull, np.ones((3, 3), np.uint8))
        visible = cv2.dilate(eyew, np.ones((3, 3), np.uint8)) | hull
        scl = np.median(crop[white > 0], 0) if white.sum() > 20 else np.array([0.95, 0.96, 0.97])
        base = crop.copy()
        base[hull > 0] = scl
        # go as far as this eye allows: the pupil stays (almost) fully on the white, never slides behind lids / the head ridge
        area = float(hull.sum()) or 1.0
        t = 1.0
        while t > 0.05:
            Mt = np.float32([[1, 0, dx * t], [0, 1, dy * t]])
            ins = (cv2.warpAffine(hull.astype(np.float32), Mt, crop.shape[1::-1]) * visible * disc).sum() / area
            if ins >= 0.93:
                break
            t -= 0.08
        if t <= 0.05:
            continue
        M = np.float32([[1, 0, dx * t], [0, 1, dy * t]])
        pc = cv2.warpAffine(crop, M, crop.shape[1::-1], borderMode=cv2.BORDER_REPLICATE)
        ph = cv2.warpAffine(hull.astype(np.float32), M, crop.shape[1::-1])
        a = (ph * visible * disc)[..., None]
        a = cv2.GaussianBlur(a, (3, 3), 0.7)[..., None] if a.ndim == 3 else a
        out[y0:y0 + 2 * r, x0:x0 + 2 * r] = base * (1 - a) + pc * a
    return out


def eye_face(assets, eyes, face):
    """the drawing whose eyes are on screen"""
    return eyes if eyes_path_of(assets, eyes, face) else face


def body_kind(st):
    h0, h1, u = st['hand']
    # 1.7c: the crossed HOLD is the original drawing itself (the user's choice: "the original is the best");
    # every move in / out of it is the rig, whose crossed pose is fitted onto the drawn arms (dev/arms/make_poses.py)
    if (h0 == h1 == 'crossed') or (u >= 1 and h1 == 'crossed') or (u <= 0 and h0 == 'crossed'):
        return 'base'          # the original drawing itself, untouched arms
    return 'armless'


def pose_of(st):
    h0, h1, u = st['hand']
    if h0 == h1 or u >= 1:
        return P.pose(h1)
    return P.lerp_pose(P.pose(h0), P.pose(h1), u)


_lay_cache = {}
_last_under = None
LAST_ARM_INFO = {}


def arm_layers(st, style=None):
    style = style or STYLE
    key = tuple(st['hand']) + (style, STYLE)
    P.WIDE = (STYLE == 'photo')                # 1.7: photo sleeves (and their Classic twin for the passes)
    if key not in _lay_cache:
        if len(_lay_cache) > 3:              # big arrays (photo style keeps a Classic + a photo set); the jobs of one hand state come one after another
            _lay_cache.pop(next(iter(_lay_cache)))
        P.set_photo(os.path.join(PH.ROOT, 'sleeve_tex.png') if style == 'photo' else None)
        lay = P.render_layers(pose_of(st))
        _lay_cache[key] = (lay, json.loads(json.dumps(P.LAST_INFO)))
    global LAST_ARM_INFO
    LAST_ARM_INFO = _lay_cache[key][1]
    return _lay_cache[key][0]


MIRROR = False       # rendering the mirror view: bodies without the near-side pocket watch (then flipped)
_WATCH = {}


SPECIAL_FACES = set()     # specials are 3/4 drawings: always shown in 3/4


def view_key(st):
    """1.6 -> (drawing shown for this state: '34' 'mirror' 'front' 'side' 'back34' 'back34_m' 'back', horizontal scale)"""
    vw = st.get('view') or ('34', '34', 1.0)
    if st.get('face') and st['face'][1] in SPECIAL_FACES:
        return '34', 1.0
    v0, v1, u = vw[0], vw[1], float(vw[2])
    if v0 == '_k':                       # canonical form from norm_state: the drawing + its scale
        return v1, u
    if not VW.available():                                  # old asset pack: the quick 2D turn 3/4 <-> mirror
        v0 = v0 if v0 in ('34', 'mirror') else '34'; v1 = v1 if v1 in ('34', 'mirror') else '34'
        if v0 == v1 or u >= 1:
            return v1, 1.0
        return (v0 if u < 0.5 else v1), max(0.42, abs(1 - 2 * u))
    return VW.shown(v0, v1, u)


def view_xform(st):
    """-> (mirror?, horizontal squash 0..1) of the drawing shown for this state"""
    k, sx = view_key(st)
    return k == 'mirror', sx


def is_puppet_view(st):
    """the 3/4 drawing system (faces, puppet arms, photo plates) draws this frame"""
    return view_key(st)[0] in ('34', 'mirror')


VIEW_CX = 490.0      # turn axis (body centre) @1024


def apply_xform(x, st, xf=None):
    """flip / squash any 1024 image or map like the frame of this state"""
    mir, sx = xf if xf is not None else view_xform(st)
    if mir:
        x = x[:, ::-1].copy()
    if sx < 0.999:
        M = np.float32([[sx, 0, VIEW_CX * (1 - sx)], [0, 1, 0]])
        x = cv2.warpAffine(x, M, (x.shape[1], x.shape[0]), flags=cv2.INTER_AREA if x.ndim == 3 else cv2.INTER_LINEAR,
                           borderValue=0)
    return x


def xform_eyes(eyes, st):
    k, sx = view_key(st)
    if k == 'front':
        eyes = VW.eyes()
    elif k not in ('34', 'mirror'):
        return []
    mir = k == 'mirror'
    out = []
    for x, y, r in eyes:
        if mir:
            x = 1023 - x
        out.append((VIEW_CX + (x - VIEW_CX) * sx, y, r * max(sx, 0.3)))
    return out


def _watch_mask(assets):
    if 'm' not in _WATCH:
        a = cv2.imread(assets.path('_base_m.png')).astype(np.float32) / 255
        b = C.load(assets.path('_base.png'))
        m = (np.abs(a - b).max(2) > 0.02).astype(np.uint8)
        m = cv2.dilate(m, np.ones((5, 5), np.uint8))
        _WATCH['m'] = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.0)[..., None]
        _WATCH['base'] = a
        _WATCH['armless'] = cv2.imread(assets.path('puppet/body_armless_m.png')).astype(np.float32) / 255
    return _WATCH['m']


def render_state(assets, st, opt):
    """-> (rgb float 0..1, alpha 0..1). 1.5: views (3/4, mirror) and the quick turn between them."""
    global MIRROR, LAST_CLASSIC, _last_under, LAST_VIEW_A, LAST_VIEW_CLASSIC, _LAST_MOUTH
    xf = view_xform(st)
    vk = view_key(st)[0]
    if vk not in ('34', 'mirror'):
        # 1.6: front / side / back drawings (their own faces / hands / mouths), then the turn's narrowing
        PH.LID = None; PH.LAST_K = None
        img, mo, ci, K = VW.render_view(assets, st, vk, STYLE)
        _LAST_MOUTH = apply_xform(mo, st, xf) if mo is not None else None
        ca = alpha_matte(ci)                 # the silhouette always comes from the Classic drawing
        if VW.LAST_CUT is not None:          # 1.6.1 photo: minus the drawing's pixels that have no photo behind them
            ca = ca * (1 - np.clip(VW.LAST_CUT, 0, 1))
        a = apply_xform(ca, st, xf)
        img = apply_xform(img, st, xf)
        _last_under = (img, a)
        LAST_CLASSIC = None
        if STYLE == 'photo':
            LAST_CLASSIC = (apply_xform(ci, st, xf), a)
            if K is not None:
                PH.LAST_K = (apply_xform(K, st, xf) > 0.5).astype(np.uint8)
        LAST_VIEW_A = a
        LAST_VIEW_CLASSIC = LAST_CLASSIC if LAST_CLASSIC is not None else (img, a)
        return np.clip(img, 0, 1), np.clip(a, 0, 1)
    MIRROR = xf[0] and os.path.exists(assets.path('_base_m.png'))
    try:
        img, a = _render_state_34(assets, st, opt)
    finally:
        mir = MIRROR
        MIRROR = False
    if not xf[0] and xf[1] >= 0.999:
        return img, a
    img, a = apply_xform(img, st, xf), apply_xform(a, st, xf)
    if LAST_CLASSIC is not None:
        LAST_CLASSIC = (apply_xform(LAST_CLASSIC[0], st, xf), apply_xform(LAST_CLASSIC[1], st, xf))
    if _last_under is not None:
        _last_under = (apply_xform(_last_under[0], st, xf), apply_xform(_last_under[1], st, xf))
    if PH.LAST_K is not None:
        PH.LAST_K = apply_xform(PH.LAST_K, st, xf)
    return np.clip(img, 0, 1), np.clip(a, 0, 1)


LAST_VIEW_A = None
LAST_VIEW_CLASSIC = None


def _front_features(cl, a):
    """photo front: the drawn parts that keep their cartoon look (eyes, brows, mouth, gloves) = white blobs + ink in the face"""
    mn = _cmin(cl); mx = _cmax(cl)
    white = ((mn > 0.62) & (mx - mn < 0.2)).astype(np.uint8)
    ink = (cl.mean(2) < 0.3).astype(np.uint8)
    k = cv2.dilate(white, np.ones((7, 7), np.uint8)) & ink | white
    return (k > 0).astype(np.uint8)


_sp_cache = {}
SPECIAL_IN = 0.125        # 1.7: an animated special = IN drawing (3 frames at 24 fps) -> HOLD -> the IN drawing again (OUT)
SPECIAL_HOLD = 1.2        # default hold when the timeline gives no end (the user's choice)


def special_drawing(assets, special, phase='hold'):
    """(BGR 0..1, alpha or None) of a special full drawing. 1.7 specials have 'frames' {in, hold, out} as RGBA
    files of the Photo look (assets_photo/specials) - Classic shows the same drawing."""
    fn = special.get('frames', {}).get(phase) or special.get('frames', {}).get('hold') or special['file']
    key = (STYLE, fn)
    if key not in _sp_cache:
        cands = [os.path.join(photo_dir(assets.dir), fn), assets.path(fn)]
        if STYLE != 'photo':
            cands.reverse()
        p = next((c for c in cands if os.path.exists(c)), cands[0])
        im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        if im is None:
            raise FileNotFoundError('special drawing missing: ' + p)
        if im.ndim == 3 and im.shape[2] == 4:
            a = im[..., 3].astype(np.float32) / 255
            rgb = im[..., :3].astype(np.float32) / 255
            # straight colour (the passes / AE use straight alpha); white where fully transparent like every drawing
            img = np.where(a[..., None] > 0.004, rgb, 1.0).astype(np.float32)
            _sp_cache[key] = (img, a)
        else:
            _sp_cache[key] = (im[..., :3].astype(np.float32) / 255, None)
        if len(_sp_cache) > 24:
            _sp_cache.pop(next(iter(_sp_cache)))
    img, a = _sp_cache[key]
    return img.copy(), (None if a is None else a.copy())


def special_phase(t, t0, t1):
    """'in' / 'hold' / 'out' of an animated special shown from t0 to t1"""
    if t1 - t0 <= 3 * SPECIAL_IN:
        return 'hold'
    if t < t0 + SPECIAL_IN - 1e-6:
        return 'in'
    if t >= t1 - SPECIAL_IN - 1e-6:
        return 'out'
    return 'hold'


def _render_state_34(assets, st, opt):
    PH.LID = None
    PH.LAST_K = None
    f0, f1, wf = st['face']
    m, ms, it = st['mouth'], st['mset'], st['intensity']
    special = assets.m.get('specials', {}).get(f1)
    bk = 'base' if special else body_kind(st)
    shown = f1
    sp_alpha = None
    if special:
        img, sp_alpha = special_drawing(assets, special, st.get('sp', 'hold'))
    else:
        ey = st.get('eyes')
        img = _composite(assets, bk, f1, m, ms, it, ey)
        if wf < 1:
            prev = _composite(assets, bk, f0, m, assets.face(f0)['mouthset'], it, ey)
            if opt.get('face_mode', 'blink') == 'blink' and (st['blink'] > 0 or st.get('fsnap')):
                # snap behind the closed eyes: old face for the first half, new after
                if wf < 0.5:
                    img = prev
            else:
                # dissolve brows/cheeks only; eyes switch at the midpoint (never two pairs of
                # eyes on screen) and the mouth is always the current one (no ghost lips)
                snap = img if wf >= 0.5 else prev
                em = cv2.dilate(C.eyes_mask(), np.ones((9, 9), np.uint8))
                em = cv2.GaussianBlur(em, (0, 0), 2.0)[..., None]
                mm = (C.mouth_region() * (1 - em[..., 0]))[..., None]     # the mouth patch must not reach into the eyes
                dis = img * wf + prev * (1 - wf)
                img = dis * (1 - em) + snap * em
                img = img * (1 - mm) + _composite(assets, bk, f1, m, ms, it, ey) * mm
        if st['look'] != (0, 0) and assets.face(eye_face(assets, ey, f1)).get('look', True) and st['blink'] < 0.5:
            img = _shift_pupils(img, None, *st['look'])
        shown = f1 if wf >= 0.5 else f0
        if st['blink'] > 0 and assets.face(eye_face(assets, ey, shown)).get('blink', True):
            b = C.load(assets.path(assets.m['blink']))
            em = C.eyes_mask() * st['blink']
            if st['blink'] < 0.999:      # 1.5: both styles (a 50 % dissolve = ghost eyes)
                # photo style: a real half-closed lid (upper part closed lid, lower part the open eye, a drawn
                # lid edge between) - a 50 % dissolve shows as a ghost on the photo texture
                em, lid_line = _half_lid(img, st['blink'])
            else:
                lid_line = None
            if bk != 'base':
                az = 1 - C.arm_zone(assets.path('puppet/arm_mask_orig.png'))
                em = em * az
                if lid_line is not None:
                    lid_line = lid_line * az
            PH.LID = em.copy()
            em = em[..., None]
            img = img * (1 - em) + b * em
            if lid_line is not None:
                ll = lid_line[..., None]
                img = img * (1 - ll) + np.array([0.08, 0.09, 0.13], np.float32) * ll
    if MIRROR and not special:
        # mirror view: the pocket watch hangs on the character's left = the far side -> hidden behind the body
        wm = _watch_mask(assets)
        img = img * (1 - wm) + _WATCH[bk] * wm
    a = alpha_matte(img) if sp_alpha is None else sp_alpha
    global _last_under, LAST_CLASSIC
    _last_under = (img, a)
    if STYLE == 'photo' and not special and opt.get('geom'):
        # geometry passes only need the Classic shapes: skip the photo re-skin (faster, same passes)
        LAST_CLASSIC = (img, a) if bk == 'base' else _with_arms(st, img, a, 'classic')
        return LAST_CLASSIC
    if STYLE == 'photo' and not special:
        mouth = _LAST_MOUTH if _LAST_MOUTH is not None else None
        fpp = assets.path(assets.face(shown)['file']) if shown in assets.m['faces'] else None
        pk = PH.plate_kind(bk, shown)
        if MIRROR and os.path.exists(os.path.join(PH.ROOT, 'plate_%s_m.png' % pk)):
            pk += '_m'
        under_p = PH.stylize(img, pk, mouth, fpp)
        under_p = keep_white(under_p, img)
        if bk == 'base':
            LAST_CLASSIC = (img, a)
            return under_p, a
        LAST_CLASSIC = _with_arms(st, img, a, 'classic')
        return _with_arms(st, under_p, a, 'photo')
    LAST_CLASSIC = None
    if bk == 'base':
        return img, a
    return _with_arms(st, img, a)


def white_mask(classic):
    """white / low-saturation drawn parts of the Classic frame (gloves, eye whites) -> soft 0..1 mask"""
    mn, mx = classic.min(2), classic.max(2)
    # never the vest / sleeves: greenish pixels (BGR: green channel above red) are excluded
    greenish = (classic[..., 1] > classic[..., 2] + 0.02)
    w = ((mn > 0.62) & (mx - mn < 0.16) & ~greenish).astype(np.uint8)
    w = cv2.morphologyEx(w, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n0, l0, stt, _ = cv2.connectedComponentsWithStats(w, connectivity=4)
    big = np.zeros(n0, bool); big[1:] = stt[1:, cv2.CC_STAT_AREA] >= 120     # gloves / eye whites, not small cartoon glints
    w = big[l0].astype(np.uint8)
    # grow into the cream glove shading that touches the white (stops at the black outline)
    cand = ((mn > 0.42) & (mx - mn < 0.34) & ~greenish).astype(np.uint8)
    n, lab = cv2.connectedComponents(cand, connectivity=4)
    keep = np.unique(lab[(w > 0) & (cand > 0)])
    keep = keep[keep > 0]
    if len(keep):
        w = np.maximum(w, np.isin(lab, keep).astype(np.uint8))
    w = cv2.dilate(w, np.ones((3, 3), np.uint8))
    return cv2.GaussianBlur(w.astype(np.float32), (0, 0), 0.8)


def keep_white(photo, classic):
    """1.5: gloves keep exactly their Classic colour in the photo style (no warm cast from the plate)"""
    w = white_mask(classic)[..., None]
    return photo * (1 - w) + classic * w


def _half_lid(img, b):
    """mask of the closed-lid part for a blink amount b (0..1) and the lid edge line, per eyeball.
    The lid comes down from the top of the eyeball; its edge is a soft downward arc."""
    lid = np.zeros((1024, 1024), np.float32); line = np.zeros((1024, 1024), np.float32)
    yy, xx = np.mgrid[0:1024, 0:1024].astype(np.float32)
    lum = img.mean(2)
    for (x, y, r) in C.EYES:
        rr = r - 6
        u = np.clip((xx - x) / rr, -1, 1)
        edge = (y - rr) + 2 * rr * b * 0.92 + 0.16 * rr * (1 - u * u)      # lid edge height per column
        disc = ((xx - x) ** 2 + (yy - y) ** 2) <= r * r
        lid = np.maximum(lid, (disc & (yy <= edge)).astype(np.float32))
        eyeball = disc & (((xx - x) ** 2 + (yy - y) ** 2) <= (r - 9) ** 2) & (lum > 0.25)
        line = np.maximum(line, (eyeball & (np.abs(yy - edge) <= 3.0)).astype(np.float32))
    lid = cv2.GaussianBlur(lid, (0, 0), 0.8) * C.eyes_mask()
    line = np.clip(cv2.GaussianBlur(line, (0, 0), 0.7) * 1.3, 0, 1)
    return lid, line


_SOCK = None


def _socket_mask():
    global _SOCK
    if _SOCK is None:
        m = np.zeros((1024, 1024), np.float32)
        for s_ in ('L', 'R'):
            x, y = P.ROOTS[s_]
            if P.ARM_HOLE:           # the oval opening the arm goes into: darker inside, soft rim around
                cv2.ellipse(m, (int(round(x)), int(round(y))), (int(P.ARM_HOLE[0] + 3), int(P.ARM_HOLE[1] + 3)), 0, 0, 360, 1.0, -1, cv2.LINE_AA)
            else:
                cv2.circle(m, (int(round(x + 1)), int(round(y + 4))), int(P.PW_ROOT + P.SHOULDER_PUFF + 6), 1.0, -1, cv2.LINE_AA)
        _SOCK = cv2.GaussianBlur(m, (0, 0), 4.0 if P.ARM_HOLE else 6.0) * 1.15
    return _SOCK


def _with_arms(st, img, a, style=None):
    # puppet arms: back parts go under the body (visible only outside it), front on top
    back, front = arm_layers(st, style)
    bb, fb = back[..., :3] / 255.0, front[..., :3] / 255.0
    ba, fa = back[..., 3], front[..., 3]
    if (style or STYLE) == 'photo':
        # 1.7: soft contact shadow of the sleeves on the shell (as under the arms of the static photo drawing)
        sh = cv2.GaussianBlur(np.roll(np.roll(fa, 5, 0), 2, 1), (0, 0), 5.0)
        if P.FIXED_ROOTS:
            # 1.7b: the shoulder sits in a soft socket on the chest (the arm grows out of the body, not glued on)
            sock = _socket_mask()
            if P.ARM_HOLE:           # only where the arm goes in (a contact shadow, not a dark patch)
                sock = sock * np.clip(cv2.GaussianBlur(np.minimum(fa + ba, 1.0), (0, 0), 7.0) * 2.5, 0, 1)
            sh = np.maximum(sh, sock)
        img = img * (1 - (0.38 * sh * (1 - fa) * a))[..., None]
    rgb = img * a[..., None] + bb * (1 - a[..., None])        # premultiplied
    al = a + ba * (1 - a)
    rgb = fb + rgb * (1 - fa[..., None])
    al = fa + al * (1 - fa)
    out = np.where(al[..., None] > 1e-4, rgb / np.maximum(al[..., None], 1e-4), img)
    return np.clip(out, 0, 1), np.clip(al, 0, 1)


def _cmax(x):          # per-pixel max over the 3 colour channels (same as x.max(2), ~5x faster)
    return np.maximum(np.maximum(x[..., 0], x[..., 1]), x[..., 2])


def _cmin(x):
    return np.minimum(np.minimum(x[..., 0], x[..., 1]), x[..., 2])


def alpha_matte(img):
    """Background = off-white region touching the border, plus enclosed pockets of
    pure background colour (e.g. between an antenna, an arm and the body)."""
    lum = img.mean(2)
    sat = _cmax(img) - _cmin(img)
    bgc = (lum > 0.86) & (sat < 0.09)
    m = (bgc * 255).astype(np.uint8)
    h, w = m.shape
    ff = m.copy()
    mask = np.zeros((h + 2, w + 2), np.uint8)
    for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0)]:
        if ff[seed[1], seed[0]] == 255:
            cv2.floodFill(ff, mask, seed, 128)
    bg = (ff == 128)
    ref = np.median(img[bg], 0) if bg.sum() > 100 else np.array([0.98, 0.99, 0.99])
    n, lab, st, _ = cv2.connectedComponentsWithStats((ff == 255).astype(np.uint8))
    dist = _cmax(np.abs(img - ref))
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 400:
            continue
        sel = lab == i
        if (dist[sel] < 0.02).mean() > 0.93 and np.median(dist[sel]) < 0.010:
            bg |= sel
    bg = cv2.morphologyEx(bg.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    a = 1 - cv2.GaussianBlur(bg.astype(np.float32), (0, 0), 0.8)
    return np.clip(a, 0, 1)


def transform(img, a, st, opt, out_size):
    """tilt / breathing / tremble, then scale to output size. Returns BGRA float."""
    H, W = img.shape[:2]
    pivot = (W * 0.5, H * 0.92)
    sy = 1 + 0.006 * st['breath']
    M = cv2.getRotationMatrix2D(pivot, -st['tilt'], 1.0)
    M[1, :] *= sy; M[1, 2] += pivot[1] * (1 - sy)
    M[0, 2] += st['jitter'][0]; M[1, 2] += st['jitter'][1]
    rgba = np.dstack([img * a[..., None], a])            # premultiplied
    rgba = cv2.warpAffine(rgba, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    if out_size != W:
        rgba = cv2.resize(rgba, (out_size, out_size), interpolation=cv2.INTER_AREA)
    al = rgba[..., 3:4]
    rgb = np.where(al > 1e-4, rgba[..., :3] / np.maximum(al, 1e-4), 0)
    return np.dstack([rgb, al])


def state_key(st):
    s = json.dumps({k: v for k, v in st.items() if k != 't'}, sort_keys=True)
    return hashlib.md5(s.encode()).hexdigest()[:16]


# --------------------------------------------------------------- AE pass export keys
def norm_state(st, assets=None):
    """Canonical render state: only what changes the pixels of render_state().
    breath / tilt / tremble are applied live in After Effects."""
    mset = st['mset']
    h0, h1, u = st['hand']
    if h0 == h1 or u >= 1:
        hand = (h1, h1, 1.0)
    elif u <= 0:
        hand = (h0, h0, 1.0)
    else:
        hand = (h0, h1, round(float(u), 3))
    f0, f1, wf = st['face']
    if f0 == f1 or wf >= 1:
        face = (f1, f1, 1.0)
    elif st['blink'] > 0 or st.get('fsnap'):
        sh = f1 if wf >= 0.5 else f0
        face = (sh, sh, 1.0)
        if sh == f0 and assets is not None:      # old face keeps its own mouth set (as render_state does)
            mset = assets.face(f0)['mouthset']
    else:
        face = (f0, f1, round(float(wf), 2))
    lx, ly = st.get('look', (0, 0))
    ey = st.get('eyes')
    if assets is not None and ey and all(eyes_path_of(assets, ey, f) is None for f in set(face[:2])):
        ey = None
    vw = st.get('view') or ('34', '34', 1.0)
    vw = (vw[1], vw[1], 1.0) if (vw[0] == vw[1] or vw[2] >= 1) else (vw[0], vw[1], round(float(vw[2]), 3))
    out = dict(hand=hand, face=face, eyes=ey, mouth=st['mouth'], mset=mset, blink=round(float(st['blink']), 2),
               fsnap=False, look=(round(float(lx), 2), round(float(ly), 2)),
               intensity=round(float(st.get('intensity', 1.0)), 2), **({'gz': 2} if (lx, ly) != (0, 0) else {}),
               **({'view': list(vw)} if vw != ('34', '34', 1.0) else {}))
    if face[1] in SPECIAL_FACES:
        # a special replaces the whole mascot: arms / mouth / eyes do not change its pixels, the drawing phase does
        out.update(hand=('crossed', 'crossed', 1.0), face=(face[1], face[1], 1.0), eyes=None, mouth='X', mset='neutral',
                   blink=0.0, look=(0.0, 0.0), intensity=1.0)
        out.pop('gz', None)
        ph = st.get('sp') or 'hold'
        if assets is not None:
            fr = assets.m['specials'][face[1]].get('frames', {})
            ph = next((k for k in ('in', 'hold', 'out') if fr.get(k) and fr.get(k) == fr.get(ph)), 'hold') if fr else 'hold'
        if ph != 'hold':
            out['sp'] = ph
    if vw != ('34', '34', 1.0) and VW.available() and face[1] not in SPECIAL_FACES:
        k, sx = view_key(out)
        if k == 'front':          # only what the front drawings show (fewer renders)
            def fh(h):
                return VW.front_hand(h)
            h0, h1, u = hand
            h0, h1 = fh(h0), fh(h1)
            out['hand'] = (h1, h1, 1.0) if h0 == h1 else (h0, h1, u)
            f0, f1, wf = face
            sh = VW.front_face(f1 if wf >= 0.5 else f0)
            out['face'] = (sh, sh, 1.0); out['eyes'] = None; out['intensity'] = 1.0
            if sh not in VW.LOOK_FACES or out['blink'] >= 0.5:
                out['look'] = (0.0, 0.0); out.pop('gz', None)
            out['view'] = ['front', 'front', 1.0] if sx >= 0.999 else ['_k', 'front', sx]
        elif k not in ('34', 'mirror'):          # one drawing: nothing else matters
            out.update(hand=('crossed', 'crossed', 1.0), face=('normal', 'normal', 1.0), eyes=None, mouth='X',
                       mset='neutral', blink=0.0, look=(0.0, 0.0), intensity=1.0)
            out.pop('gz', None)
            out['view'] = ['_k', k, sx]
    return out


def geom_state(ns):
    """Geometry passes (normals / AO / gloss) ignore mouth, blink and gaze -> far fewer renders,
    and no mouth line can ever leave a bump in the highlights."""
    g = dict(ns)
    g.update(mouth='_none', mset='neutral', blink=0.0, look=(0.0, 0.0))
    g.pop('gz', None)
    return g


ASSET_REV = '1.10'      # bump when drawings change: old passes of a previous build are never reused


def key_of(d):
    return hashlib.md5((ASSET_REV + json.dumps(d, sort_keys=True)).encode()).hexdigest()[:16]
