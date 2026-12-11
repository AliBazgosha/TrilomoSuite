"""Trilomo 1.5 - the character PUPPET of a shot: cut-out pieces on joints + the vector face kit + keyframes.

  make(char_png, out_dir, d, ...)    the keyed character -> puppet.json + parts/*.png (+ the face kit placed on the face)
  auto_anim(pp, d, dur)              breathing, idle sway, blinks, eye darts, the emotion's face, its body accent
  edit(pp, anim, text, ask=None)     "wave with the right hand from 1 to 2 s, then look surprised" -> keyframes (AI or rules)
  sample(anim, t) / frame(...)       pose at a time / one rendered frame (numpy, PIL)
  render(...)                        the shot clip for the native renderer (plate + puppet)
  ae_data(...)                       the same keyframes for After Effects (parts parented on the joints, face states time-remapped)
  history: push / undo / redo        every edit can be taken back

Tracks of anim.json:  rot:<Part> degrees (clockwise +, relative to the parent) · pos:<Part> / pos:root [dx, dy] px ·
scale:root [sx, sy] · face:eye_L|eye_R|brow_L|brow_R|mouth|pupil state names · gaze [x, y] (-1..1) · turn (-1..1, head turn)
"""
import os, re, json, math, time, random, copy
import numpy as np
from PIL import Image

import bodyplan as BP
import facekit as FK
import mouthrig as MR

PV = 2
FACE_SLOTS = ('eye_L', 'eye_R', 'brow_L', 'brow_R', 'mouth')
FACE_TRACKS = ('face:eye_L', 'face:eye_R', 'face:brow_L', 'face:brow_R', 'face:mouth', 'face:pupil')


def _dir_mod():
    try:
        import direction as D
    except ImportError:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
        import direction as D
    return D


def _safe(n):
    return re.sub(r'[^A-Za-z0-9_\-]+', '_', n).strip('_')


# ================================================================ build
LM_PTS = ('corner_L', 'corner_R', 'lip', 'chin', 'nose', 'tip', 'hinge', 'o')
LM_LISTS = ('via', 'line')


def mouth_shift(mu, dx, dy):
    """your manual mouth (landmarks, brush, bones) moved by (dx, dy): the subject picture <-> the character crop.
    Sizes (o_lips, o_hole, brush radius) stay as they are"""
    def p(v):
        try:
            return [round(float(v[0]) + dx, 1), round(float(v[1]) + dy, 1)]
        except (TypeError, ValueError, IndexError):
            return v
    mu = json.loads(json.dumps(mu or {}))
    lm = mu.get('lm')
    if isinstance(lm, dict):
        for k in LM_PTS:
            if lm.get(k):
                lm[k] = p(lm[k])
        for k in LM_LISTS:
            if isinstance(lm.get(k), list):
                lm[k] = [p(q) for q in lm[k]]
        if isinstance(lm.get('nose_box'), list) and len(lm['nose_box']) == 4:
            b = lm['nose_box']
            lm['nose_box'] = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]
    st = []
    for s in mu.get('strokes') or []:
        try:
            st.append([round(float(s[0]) + dx, 1), round(float(s[1]) + dy, 1), float(s[2]), 1 if float(s[3]) > 0 else -1])
        except (TypeError, ValueError, IndexError):
            pass
    if 'strokes' in mu:
        mu['strokes'] = st
    for b in mu.get('bones') or []:
        for k in ('base', 'tip'):
            if b.get(k):
                b[k] = p(b[k])
    return mu


def _eyes_on_head(f, J):
    """every found eye lies near the head bone (neck end -> top of the head)"""
    E = [(float(e['cx']), float(e['cy'])) for e in (f or {}).get('eyes') or []]
    if not E or 'head' not in J or 'head_top' not in J:
        return True
    (ax, ay), (bx, by) = J['head'], J['head_top']
    L = math.hypot(bx - ax, by - ay) or 1.0
    for x, y in E:
        t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / (L * L)))
        if math.hypot(x - (ax + t * (bx - ax)), y - (ay + t * (by - ay))) > 1.3 * L:
            return False
    return True


def _body_span(al, plan, dist, D):
    """1.5.1: how much of the body the picture holds. The shot distance says it (MS = waist up), but a cut-out
    character that does not touch the bottom edge is whole (its feet are in the picture) whatever the shot is,
    and an animal is never cut 'at the waist' (a side-on wolf in a medium shot still has its legs)"""
    sp = D.BODY_SPAN.get(dist, (0, 1))
    if tuple(sp) == (0, 1) or sp[0] > 0:
        return sp
    try:
        rows = np.nonzero((al > 40).any(axis=1))[0]
        bottom = int(rows[-1]) if rows.size else al.shape[0] - 1
        if bottom < al.shape[0] - 3:                     # a gap under the feet: nothing is cut off
            return (0.0, 1.0)
        if plan not in ('biped', None):                  # cut at the bottom edge, but not a 'waist': most of the animal
            return (0.0, max(sp[1], 0.85))
    except Exception:
        pass
    return sp


def make(char_png, out_dir, d=None, plan=None, joints=None, kit_dir=None, kit_style=None, ask=None, hint='', log=print, face_mode='auto', joints_frame=None,
         mouth_ask=None, mouth_user=None, mouth_prev=None, lock_view=False):
    """the keyed character picture -> a puppet. joints = your edited joints (kept); ask = Gemini vision for the joints.
    1.5.1: mouth_ask = vision for the mouth landmarks + the judge; mouth_user = your manual rig (type, teeth, landmarks, brush, bones);
    mouth_prev = the last build's mouth (the AI's landmarks are reused for the same picture)"""
    import layers as L
    D = _dir_mod()
    d = dict(d or {})
    view = d.get('view') or 'front'
    dist = d.get('dist') or 'FS'
    os.makedirs(os.path.join(out_dir, 'parts'), exist_ok=True)
    src = np.asarray(Image.open(char_png).convert('RGBA')).copy()
    al = src[..., 3]
    x0, y0, x1, y1 = BP.bbox(al, 20)
    pad = int(0.04 * max(x1 - x0, y1 - y0)) + 4
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(src.shape[1], x1 + pad), min(src.shape[0], y1 + pad)
    rgba = src[y0:y1, x0:x1].copy()
    H, W = rgba.shape[:2]
    span = _body_span(al, plan or BP.guess_type(hint, al), dist, D)
    Image.fromarray(rgba).save(os.path.join(out_dir, 'char.png'))
    # face stickers: found on the picture -> removed from the base, their places become the kit's slots
    face_info, base = None, rgba
    face_on = view != 'back' and d.get('face', True) is not False and face_mode != 'off'
    if face_mode == 'auto' and d.get('plain'):          # 1.5.4: made with a PLAIN face -> the kit always puts the eyes / brows / mouth on
        face_mode = 'on'
    mu = dict(mouth_user or {})
    if mu.pop('space', None) == 'frame':                 # 1.5.1: your manual mouth is kept in the subject picture's space
        mu = mouth_shift(mu, -x0, -y0)
    mtype = mu.get('type') if mu.get('type') in MR.TYPES else MR.mouth_type(hint, plan or BP.guess_type(hint, al))
    if face_on:
        try:
            f = L.find_face(rgba)
            if f and f.get('eyes') and f.get('score', 0) >= (1.0 if view.startswith('profile') and len(f['eyes']) == 1 else 1.6):
                if mtype not in ('cartoon',) and f.get('mouth'):
                    f = dict(f, mouth=None)                  # a snout / beak / fish mouth is NOT a sticker: it stays in the picture
                face_info = f
                base = L.face_layers(rgba, f)['base']
        except Exception as e:
            log('puppet: face', repr(e))
    kit_ok = False
    if face_on and kit_dir and (face_info or face_mode == 'on'):   # 1.5.1: the kit first: stickers are only taken off a face that gets the kit back
        try:
            FK.build(kit_dir, kit_style or (FK.style_from(rgba) if face_info else None))
            kit_ok = True
        except Exception as e:
            log('puppet: kit', repr(e)); kit_dir = None
    face_seen = face_info                                # the found eyes still guide the mouth search
    if face_info is not None and not kit_ok:
        face_info, base = None, rgba                     # no kit: the drawn eyes stay in the picture (never blank eyes)
    # body plan + joints
    how = 'given'
    if not plan:
        plan = BP.guess_type(hint, al)
    J = None
    if joints_frame:                                     # your joints are kept in the subject picture's space (they survive a new crop)
        joints = {k: [float(v[0]) - x0, float(v[1]) - y0] for k, v in joints_frame.items()}
    if joints:
        J = {k: [float(v[0]), float(v[1])] for k, v in joints.items()}
    elif ask is not None:
        r = BP.ai_joints(base, ask, plan)
        if r:
            plan, facing, J = r
            how = 'ai'
            if facing == 'back' and not lock_view:
                face_on, face_info, base = False, None, rgba   # seen from behind: no face, the head only turns
                view = 'back'
            elif facing in ('left', 'right') and view in ('front', 'back') and not lock_view:
                view = '3q_' + facing
            # what the AI could not see comes from the template
            tf = BP.fit(base, plan, view, span)
            for k, v in tf.items():
                J.setdefault(k, v)
    if J is None:
        if not lock_view:
            view = BP.view_of(base, plan, view)
        J = BP.fit(base, plan, view, span)
        how = 'fit'
    if face_seen and not _eyes_on_head(face_seen, J):   # 1.5.1: 'eyes' found on a leg / the body are not a face
        log('puppet: the found eyes are not on the head - no face stickers')
        face_seen = None
        if face_info is not None:
            face_info, base = None, rgba
    parts = BP.cut(base, plan, J, view)
    if not parts:                                        # nothing fits: the whole character is one piece
        parts = {'Body': {'img': base, 'x': 0, 'y': 0, 'pivot': [W / 2.0, H * 0.9], 'tip': [W / 2.0, 0], 'parent': None, 'z': 0, 'kind': 'core',
                          'limit': [-20, 20], 'thick': 10}}
    if not mu.get('type') and mtype == 'cartoon' and plan != 'biped':
        mtype = MR.mouth_type(hint, plan)
    if mtype == 'cartoon' and face_info and face_info.get('mouth'):
        mouth_ask = None                                  # a flat face with a found sticker mouth: nothing to ask
    mouth = {'type': mtype, 'mode': 'off'}
    try:
        import hashlib
        sig = (hashlib.md5(base.tobytes()).hexdigest()[:16], hashlib.md5(json.dumps(mu, sort_keys=True, default=str).encode()).hexdigest()[:12])
        mouth = _mouth(base, parts, view, mtype, mu, hint, face_seen, mouth_ask, mouth_prev, out_dir, kit_style, log, sig)
    except Exception as e:
        log('puppet: mouth', repr(e))
        mouth = {'type': mtype, 'mode': 'off', 'why_fa': ['خطا در ساخت دهان: ' + repr(e)[:120]]}
    P = []
    for name, v in parts.items():
        fn = 'parts/%s.png' % _safe(name)
        Image.fromarray(v['img']).save(os.path.join(out_dir, fn), optimize=True)
        P.append({'name': name, 'file': fn, 'x': v['x'], 'y': v['y'], 'w': int(v['img'].shape[1]), 'h': int(v['img'].shape[0]),
                  'pivot': [round(v['pivot'][0], 1), round(v['pivot'][1], 1)], 'tip': [round(v['tip'][0], 1), round(v['tip'][1], 1)],
                  'parent': v['parent'], 'z': v['z'], 'kind': v['kind'], 'limit': v['limit']})
    P.sort(key=lambda p: p['z'])
    Image.fromarray(base).save(os.path.join(out_dir, 'base.png'))
    # face kit
    face = {'on': False}
    if face_on:
        head = next((p for p in P if p['name'] == 'Head'), None)
        kv = view if view in FK.VIEWS else 'front'
        fi, by = face_info, 'ai'
        if fi is None and d.get('plain'):                # 1.5.4: a plain face: the eye places the AI marked (mouth landmarks) guide the kit
            fi = _plain_eyes(mouth, head)
            by = 'plain-ai' if (fi or {}).get('eyes') else 'head'
        elif fi is None:
            by = 'head'
        head_img = (parts.get('Head') or {}).get('img')
        slots = _slots(fi, head, J, kv, W, H, None if head_img is None else head_img[:, :, 3])
        if slots and mouth.get('type') not in ('cartoon',):
            slots.pop('mouth', None)                     # the real mouth moves (or stays still): no sticker mouth on top
        if slots and kit_ok and (face_info or face_mode == 'on'):
            face = {'on': True, 'kit': kit_dir, 'view': kv, 'slots': slots, 'found': bool(face_info), 'by': by,
                    'host': 'Head' if head else P[-1]['name']}
    pp = {'ver': PV, 'size': [W, H], 'offset': [x0, y0], 'src_size': [int(src.shape[1]), int(src.shape[0])], 'plan': plan, 'how': how,
          'view': view, 'dist': dist, 'joints': {k: [round(v[0], 1), round(v[1], 1)] for k, v in J.items()}, 'parts': P, 'face': face, 'mouth': mouth,
          'dir': dict({k: d.get(k) for k in ('angle', 'emotion', 'intensity', 'gaze', 'pos', 'event') if d.get(k) is not None}, view=view, dist=dist),
          'made': time.time()}
    json.dump(pp, open(os.path.join(out_dir, 'puppet.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return pp


def _mouth(base, parts, view, mtype, mu, hint, face_info, ask, prev, out_dir, style, log, sig=('', '')):
    """1.5.1: ears / your extra bones become their own pieces; a snout / beak / fish mouth is cut, checked and saved (_mouth/).
    -> the puppet.json 'mouth' block. parts is changed in place (Head picture, new pieces)."""
    import shutil
    md = os.path.join(out_dir, '_mouth')
    if os.path.isdir(md):
        shutil.rmtree(md, ignore_errors=True)
    hp = parts.get('Head')
    out = {'type': mtype, 'mode': 'off', 'why_fa': [], 'src': sig[0], 'usig': sig[1]}
    if hp is None or view == 'back':
        if view == 'back':
            out['why_fa'] = ['نمای پشت: دهن دیده نمی‌شود']
        return out
    box = MR.head_box(hp, base)                           # the head itself (a piece that swallowed the body is clamped)
    ai_lm = None
    same = bool(prev and sig[0] and prev.get('src') == sig[0])
    if prev and 'ai_lm' in prev and same:
        ai_lm = prev.get('ai_lm')                         # the AI already looked at this exact picture
        ask_j = None
    else:
        ask_j = ask
        if ask is not None and not (mu.get('lm') and mu.get('type')):
            ai_lm = MR.ai_landmarks(base, box, ask, view, hint)
    if ai_lm and ai_lm.get('type') in MR.TYPES and not mu.get('type'):
        if mtype == 'cartoon' and ai_lm['type'] not in ('cartoon',):
            if not (face_info and face_info.get('mouth')):
                mtype = ai_lm['type']
        elif mtype not in ('cartoon',) and ai_lm['type'] == 'cartoon':
            mtype = 'none' if face_info is not None else 'cartoon'
    out['type'] = mtype
    # extra pieces: the ears the AI marked + your own bones (two clicks in the manual rig)
    items = []
    if ai_lm and ai_lm.get('ears') and not mu.get('no_ears') and not any(str(b.get('name', '')).startswith('Ear') for b in mu.get('bones') or []):
        items += [{'name': None, 'base': e[0], 'tip': e[1], 'host': 'Head'} for e in ai_lm['ears']]
    for b in mu.get('bones') or []:
        if b.get('base') and b.get('tip'):
            items.append({'name': b.get('name') or None, 'base': b['base'], 'tip': b['tip'], 'host': b.get('parent') or _host_at(parts, b['base'])})
    extra = []
    for host in sorted({i['host'] for i in items if i['host'] in parts}):
        hpart = parts[host]
        pcs, newimg = MR.ear_parts(base, hpart, [i for i in items if i['host'] == host], view)
        if pcs:
            hpart['img'] = newimg
            for pc in pcs:
                nm = pc['name'] if pc['name'] not in parts else pc['name'] + ' +'
                parts[nm] = {'img': pc['img'], 'x': pc['x'], 'y': pc['y'], 'pivot': pc['pivot'], 'tip': pc['tip'], 'parent': host,
                             'z': hpart['z'] + 0.3, 'kind': 'tip', 'limit': pc['limit'], 'thick': 4}
                extra.append(nm)
    out['pieces'] = extra
    if mtype in ('cartoon', 'none'):
        out['ai_lm'] = ai_lm
        return out
    user = None
    if mu.get('lm') or mu.get('strokes'):
        ulm = dict(mu.get('lm') or {})
        old = (prev or {}).get('lm') or ((prev or {}).get('suggest') or {}).get('lm') or {}
        if ulm and old and same and (not mu.get('type') or mu.get('type') == (prev or {}).get('type')):
            for k in LM_PTS + ('o_lips',):                # only some points moved: the rest stay where they were shown
                if k in old and k not in ulm and not (k in ('corner_L', 'corner_R') and (ulm.get('corner_L') or ulm.get('corner_R')) and MR.view_kind(view) != 'front'):
                    ulm[k] = old[k]
        user = {'lm': ulm or None, 'strokes': mu.get('strokes'), 'type': mu.get('type')}
    res, head = MR.build(base, parts['Head'], view, mtype, hint, face_info, ask=None, judge_ask=ask_j, user=user, teeth=mu.get('teeth'),
                         style=_mouth_style(style), log=log, ai_lm=ai_lm)
    if prev and same and prev.get('usig') == sig[1] and prev.get('judge') and res.get('rig'):
        res['judge'] = prev['judge']
    elif same and ask is not None and res.get('rig') and res.get('judge') is None and head is not None:
        jd = MR.judge(head, ask, view, mtype)              # your manual change gets its own look by the judge
        if jd is not None:
            res['judge'] = jd
            if not jd['ok'] and not (user and user.get('lm')):
                res['why_fa'] = (res.get('why_fa') or []) + ['داور تصویری: ' + '، '.join(jd['issues'] or ['قبول نکرد'])]
                res['suggest'] = {'lm': res.get('lm')}
                res['mode'] = 'off'
                head = None
    res['src'], res['usig'] = sig
    res['ai_lm'] = ai_lm
    res['pieces'] = extra
    res['ok'] = head is not None
    if head is not None:
        if mu.get('inside') == 'ai' and os.path.isfile(os.path.join(out_dir, '..', 'mouth_inside.png')):
            try:
                head.tex = np.asarray(Image.open(os.path.join(out_dir, '..', 'mouth_inside.png')).convert('RGBA'))
                res['inside'] = 'ai'
            except Exception:
                pass
        MR.save(head, res, out_dir)
        hpart = parts['Head']
        hpart['img'] = head.img.clip(0, 255).astype(np.uint8)
        hpart['x'], hpart['y'] = int(head.box[0]), int(head.box[1])
        res['part'] = 'Head'
    else:
        MR.save(None, res, out_dir)
    return {k: v for k, v in res.items() if k != 'v'}


def _mouth_style(st):
    if not st:
        return None
    out = {}
    if st.get('line'):
        out['line'] = tuple(st['line'])
    if st.get('mouth_in'):
        out['mouth_in'] = tuple(st['mouth_in'])
    return out


def _host_at(parts, p):
    """the top-most piece with an opaque pixel at p"""
    best = None
    for n, v in parts.items():
        x, y = int(round(p[0] - v['x'])), int(round(p[1] - v['y']))
        im = v['img']
        if 0 <= y < im.shape[0] and 0 <= x < im.shape[1] and im[y, x, 3] > 100:
            if best is None or v['z'] > parts[best]['z']:
                best = n
    return best or 'Head'


def jaw_on(pp):
    m = pp.get('mouth') or {}
    return m.get('mode') not in (None, 'off') and bool(m.get('ok', True))


def talks(pp):
    """does this puppet have a mouth that lip sync / emotions can drive (a sticker mouth or a real jaw)?"""
    return bool(pp['face'].get('on')) or jaw_on(pp)


SMILE_OF = {'smile': 0.7, 'happy': 0.85, 'laugh': 1.0, 'smirk': 0.4, 'frown': -0.7, 'cry': -0.5, 'wavy': -0.15}
SNARL_OF = {'teeth': 0.9, 'grimace': 0.6, 'disgust': 0.55, 'scream': 0.35}


def mouth_pose(pose):
    """pose -> (open 0..1, smile -1..1, snarl 0..1) for a real jaw: from the mouth state (lip sync / emotion) + the jaw / snarl tracks"""
    st = pose.get('face:mouth')
    o = MR.open_of(st)
    if _num(pose.get('jaw')):
        o = max(o, min(1.0, float(pose['jaw'])))       # the jaw track adds (fish breathing, a held-open mouth) - lip sync still shows
    sm = SMILE_OF.get(str(st), 0.0)
    sn = SNARL_OF.get(str(st), 0.0)
    if _num(pose.get('snarl')):
        sn = max(0.0, min(1.0, float(pose['snarl'])))
    gl = max(0.0, min(1.0, float(pose['gill']))) if _num(pose.get('gill')) else 0.0
    return o, sm, sn, gl


# 1.6: a plain face carries no drawn features, so the kit has to be placed from the head box alone.
# These fractions are the pinned layout: eyes slightly above the middle of the head, mouth between the eye
# line and the chin, and every slot clamped inside the head so the kit never lands beside the face.
HEAD_EYE_LINE = 0.44
HEAD_MOUTH_LINE = 0.74
HEAD_EYE_SIZE = 0.15
HEAD_EYE_GAP = 0.32


def _clamp(value, low, high):
    return min(high, max(low, value))


def _silhouette_rows(head, mask):
    """-> [(row, left, right)] of the head's real outline (alpha > 96), in character pixels. [] when there is no usable mask."""
    if mask is None:
        return []
    try:
        a = np.asarray(mask)
    except Exception:
        return []
    if a.ndim == 3:
        a = a[:, :, -1]
    if a.ndim != 2 or a.shape[0] < 8 or a.shape[1] < 8:
        return []
    solid = a > 96
    cols = np.where(solid.any(0))[0]
    rows = np.where(solid.any(1))[0]
    if not len(cols) or not len(rows):
        return []
    out = []
    x0, y0 = float(head['x']), float(head['y'])
    for row in range(int(rows[0]), int(rows[-1]) + 1):
        hit = np.where(solid[row])[0]
        if len(hit) >= 2:
            out.append((row + y0, hit[0] + x0, hit[-1] + x0))
    return out


def face_geometry(head, view, mask=None):
    """eye / brow / mouth slot centres + sizes (character pixels) for a PLAIN face.
    1.6: the head's own silhouette decides the eye line (its widest band), the eye inset from each edge and the
    mouth row; the head box is only the fallback, so the kit follows the real face instead of a rectangle."""
    if not head:
        return {}
    x, y = float(head['x']), float(head['y'])
    w, h = max(1.0, float(head['w'])), max(1.0, float(head['h']))
    kind = 'profile' if view.startswith('profile') else '3q' if view.startswith('3q') else 'front'
    turn = -1.0 if view.endswith('_left') else 1.0 if view.endswith('_right') else 0.0
    rows = _silhouette_rows(head, mask)
    slots = {}
    if len(rows) >= max(8, int(h * 0.3)):
        top, bottom = rows[0][0], rows[-1][0]
        span = max(1.0, bottom - top)
        band = [r for r in rows if top + span * 0.28 <= r[0] <= top + span * 0.60]
        widest = max(r[2] - r[1] for r in (band or rows))
        # among the (almost) widest rows of the eye band take the one nearest 45% of the head: a big hair mass
        # at the top must not drag the eyes up
        eye_row = min((r for r in (band or rows) if (r[2] - r[1]) >= widest * 0.92),
                      key=lambda r: abs(r[0] - (top + span * 0.45)))
        eye_y = eye_row[0]
        left, right = eye_row[1], eye_row[2]
        face_w = max(4.0, right - left)
        eye_h = _clamp(0.18 * face_w, 4.0, h * 0.20)
        if kind == 'profile':
            ex = left + face_w * 0.30 if turn < 0 else right - face_w * 0.30
            eyes = [('L' if turn < 0 else 'R', ex)]
        elif kind == '3q':
            eyes = [('L', left + face_w * 0.26), ('R', right - face_w * 0.14)]
        else:
            eyes = [('L', left + face_w * 0.22), ('R', right - face_w * 0.22)]
        for side, ex in eyes:
            slots['eye_' + side] = {'cx': ex, 'cy': eye_y, 'h': eye_h, 'w': eye_h * 0.8, 'k': eye_h / (2.0 * FK.U)}
            slots['brow_' + side] = {'cx': ex, 'cy': eye_y - eye_h * 0.95, 'h': eye_h, 'k': eye_h * 0.9 / (2.0 * FK.U)}
        mouth_y = _clamp(eye_y + (bottom - eye_y) * 0.55, eye_y + eye_h * 0.6, bottom - h * 0.06)
        near = min(rows, key=lambda r: abs(r[0] - mouth_y))
        mouth_cx = (near[1] + near[2]) / 2.0 + (turn * (near[2] - near[1]) * 0.05 if kind != 'front' else 0.0)
        slots['mouth'] = {'cx': mouth_cx, 'cy': mouth_y, 'h': eye_h, 'w': eye_h * 0.8, 'k': eye_h * 1.1 / (1.04 * FK.U)}
        return slots
    shift = turn * w * (0.20 if kind == 'profile' else 0.08 if kind == '3q' else 0.0)
    narrow = 0.55 if kind == 'profile' else 0.85 if kind == '3q' else 1.0
    eye_h = _clamp(h * HEAD_EYE_SIZE, 4.0, h * 0.20)
    gap = w * HEAD_EYE_GAP * narrow
    cx, eye_y = x + w / 2.0 + shift, y + h * HEAD_EYE_LINE
    for side, sign in (('L', -1.0), ('R', 1.0)):
        if kind == 'profile' and ((turn < 0 and side == 'R') or (turn > 0 and side == 'L')):
            continue                                     # a profile shows one eye only
        ex = cx + sign * gap / 2.0
        slots['eye_' + side] = {'cx': ex, 'cy': eye_y, 'h': eye_h, 'w': eye_h * 0.8, 'k': eye_h / (2.0 * FK.U)}
        slots['brow_' + side] = {'cx': ex, 'cy': eye_y - eye_h * 0.95, 'h': eye_h, 'k': eye_h * 0.9 / (2.0 * FK.U)}
    slots['mouth'] = {'cx': cx, 'cy': y + h * HEAD_MOUTH_LINE, 'h': eye_h, 'w': eye_h * 0.8, 'k': eye_h * 1.1 / (1.04 * FK.U)}
    return slots


def _plain_eyes(mouth, head):
    """1.5.4: the eyes of a plain face = where the AI said they belong (its mouth landmarks carry them), but only
    marks that really sit inside the head and are far enough apart; the size always follows the head."""
    lm = (mouth or {}).get('ai_lm') or (mouth or {}).get('lm') or ((mouth or {}).get('suggest') or {}).get('lm') or {}
    E = [e for e in (lm.get('eyes') or []) if isinstance(e, (list, tuple)) and len(e) >= 2]
    if not E or not head:
        return None
    x, y = float(head['x']), float(head['y'])
    w, h = max(1.0, float(head['w'])), max(1.0, float(head['h']))
    E = [e for e in E if x <= float(e[0]) <= x + w and y <= float(e[1]) <= y + h]
    E = sorted(E, key=lambda e: float(e[0]))[:2]
    if len(E) == 2 and abs(float(E[0][0]) - float(E[1][0])) < w * 0.06:
        E = E[:1]                                        # two marks on one spot are one eye, not two
    if not E:
        return None
    eh = _clamp(h * HEAD_EYE_SIZE, 4.0, h * 0.20)
    if len(E) == 2:
        eh = _clamp(0.55 * abs(float(E[0][0]) - float(E[1][0])), h * 0.08, h * 0.20)
    return {'eyes': [{'cx': float(e[0]), 'cy': float(e[1]), 'h': eh, 'w': eh * 0.8} for e in E[:2]], 'brows': [], 'mouth': None}


def _slots(f, head, J, view, W, H, mask=None):
    """kit slot centres + sizes in character pixels (from the stickers that were found, else from the head)"""
    S = {}
    if f and f.get('eyes'):
        E = sorted(f['eyes'], key=lambda e: e['cx'])
        if len(E) == 1:                                  # profile: the one visible eye is the screen-side one of the kit
            side = 'R' if view.endswith('_right') else 'L'
            E = {side: E[0]}
        else:
            E = {'L': E[0], 'R': E[1]}
        for s, e in E.items():
            S['eye_' + s] = {'cx': e['cx'], 'cy': e['cy'], 'h': float(e['h']), 'k': float(e['h']) / (2.0 * FK.U)}
        eh = float(np.mean([e['h'] for e in E.values()]))
        for b in f.get('brows') or []:
            side = list(E)[b['eye']] if b.get('eye') is not None and b['eye'] < len(E) else None
            if side:
                S['brow_' + side] = {'cx': b['cx'], 'cy': b['cy'], 'h': eh, 'k': max(1.0, b['x1'] - b['x0']) / (2.0 * FK.U)}
        for s, e in E.items():                           # a brow that was not found: above its eye
            S.setdefault('brow_' + s, {'cx': e['cx'], 'cy': e['cy'] - e['h'] * 0.85, 'h': eh, 'k': float(e['w']) * 1.15 / (2.0 * FK.U)})
        m = f.get('mouth')
        ex = float(np.mean([e['cx'] for e in E.values()])); ey = float(np.mean([e['cy'] for e in E.values()]))
        if m:
            S['mouth'] = {'cx': m['cx'], 'cy': m['cy'], 'h': eh, 'k': max(1.0, m['x1'] - m['x0']) / (1.04 * FK.U)}
        else:
            S['mouth'] = {'cx': ex, 'cy': ey + eh * 1.6, 'h': eh, 'k': eh * 1.2 / (1.04 * FK.U)}
        return S
    if not head:
        return {}
    return face_geometry(head, view, mask)


def load(out_dir):
    try:
        pp = json.load(open(os.path.join(out_dir, 'puppet.json'), encoding='utf-8'))
        pp['dir_path'] = out_dir
        return pp
    except Exception:
        return None


def part(pp, name):
    return next((p for p in pp['parts'] if p['name'] == name), None)


def side_parts(pp, prefix):
    return [p['name'] for p in pp['parts'] if p['name'].startswith(prefix)]


# ================================================================ keyframes
def _k(anim, track, t, v, ease='ease'):
    L = anim['tracks'].setdefault(track, [])
    L[:] = [k for k in L if abs(k[0] - t) > 1e-3]
    L.append([round(float(t), 3), v, ease])
    L.sort(key=lambda k: k[0])


def _clear(anim, track, t0, t1):
    if track in anim['tracks']:
        anim['tracks'][track] = [k for k in anim['tracks'][track] if not (t0 - 1e-3 <= k[0] <= t1 + 1e-3)]


def _num(v):
    return isinstance(v, (int, float))


def value(track_keys, t, default=None):
    if not track_keys:
        return default
    if t <= track_keys[0][0]:
        return track_keys[0][1]
    for a, b in zip(track_keys, track_keys[1:]):
        if a[0] <= t < b[0]:
            if not (_num(a[1]) or isinstance(a[1], list)) or a[2] == 'hold':
                return a[1]
            u = (t - a[0]) / max(1e-6, b[0] - a[0])
            if a[2] != 'lin':
                u = u * u * (3 - 2 * u)
            if isinstance(a[1], list):
                return [x + (y - x) * u for x, y in zip(a[1], b[1])]
            return a[1] + (b[1] - a[1]) * u
    return track_keys[-1][1]


def sample(anim, t):
    return {k: value(v, t) for k, v in anim['tracks'].items()}


def new_anim(dur, fps=30):
    return {'v': 1, 'dur': round(float(dur), 3), 'fps': fps, 'tracks': {}, 'auto_talk': True, 'user': False, 'log': []}


def base_face(pp, d):
    f = FK.face_for((d or {}).get('emotion') or 'neutral', (d or {}).get('intensity'), (d or {}).get('gaze'))
    if ((d or {}).get('view') or '').startswith('profile'):
        f['gaze'] = [0.6 if d['view'].endswith('right') else -0.6, f['gaze'][1]]
    return f


def auto_anim(pp, d, dur, fps=30, seed=1):
    """the default life of a shot"""
    rnd = random.Random(seed)
    A = new_anim(dur, fps)
    d = d or pp.get('dir') or {}
    f = base_face(pp, d)
    # face states at t=0 (the still already shows this emotion)
    if pp['face'].get('on'):
        for s in FACE_SLOTS:
            if s == 'mouth' or s in pp['face']['slots']:
                _k(A, 'face:' + s, 0, f[s], 'hold')
        _k(A, 'face:pupil', 0, f['pupil'], 'hold')
        _k(A, 'gaze', 0, f['gaze'])
        # eye darts
        t = rnd.uniform(0.8, 1.6)
        g0 = f['gaze']
        while t < dur - 0.3:
            g = [round(max(-1, min(1, g0[0] + rnd.uniform(-0.18, 0.18))), 2), round(max(-1, min(1, g0[1] + rnd.uniform(-0.12, 0.12))), 2)]
            _k(A, 'gaze', t, g0); _k(A, 'gaze', t + 0.08, g)
            g0 = g; t += rnd.uniform(1.1, 2.2)
        # blinks (only when the eyes are open)
        if FK.EYE_WHITE.get(f['eye_L'], True):
            t = rnd.uniform(0.4, 1.8)
            while t < dur - 0.2:
                for s in ('eye_L', 'eye_R'):
                    if s in pp['face']['slots']:
                        _k(A, 'face:' + s, t, 'closed', 'hold'); _k(A, 'face:' + s, t + 0.1, f[s], 'hold')
                t += rnd.uniform(2.4, 4.6)
    if jaw_on(pp) and not pp['face'].get('on'):
        _k(A, 'face:mouth', 0, f['mouth'], 'hold')       # a real jaw follows the same mouth states (emotion, lip sync)
    ears(A, pp, ear_of(d.get('emotion')), 0.0, None, rnd)
    if jaw_on(pp) and (pp.get('mouth') or {}).get('type') == 'fish':   # a fish breathes: the mouth and the gills open a little, slowly
        t = 0.0
        while t <= dur + 0.01:
            _k(A, 'jaw', t, 0.0); _k(A, 'jaw', min(dur, t + 0.8), 0.16)
            _k(A, 'gill', t, 0.0); _k(A, 'gill', min(dur, t + 0.8), 1.0)
            t += 1.6
    # breathing + idle sway
    core = next((p['name'] for p in pp['parts'] if p['name'] in ('Spine', 'Body 1', 'Thorax', 'Body', 'Segment 1')), None)
    t, k = 0.0, 0
    per = rnd.uniform(3.2, 4.0)
    while t <= dur + 0.01:
        _k(A, 'scale:root', t, [1.0, 1.0 + (0.012 if k % 2 else 0.0)])
        if core:
            _k(A, 'rot:' + core, t, round((1.0 if k % 2 else -0.6) * (0.8 + 0.4 * rnd.random()), 2))
        if part(pp, 'Head'):
            _k(A, 'rot:Head', t + 0.3, round((-1.5 if k % 2 else 1.2) * rnd.uniform(0.6, 1.2), 2))
        t += per / 2; k += 1
    for name in ('Tail 1', 'Tail 2', 'Wing tip L', 'Wing tip R', 'Antenna L', 'Antenna R', 'Fin dorsal', 'Fin pectoral'):
        if part(pp, name):
            t, k = 0.0, 0
            while t <= dur + 0.01:
                _k(A, 'rot:' + name, t, (6 if k % 2 else -6) * (1.5 if name.startswith('Tail') else 1)); t += 0.7; k += 1
    if pp['plan'] == 'serpent':
        for i in range(1, 8):
            n = 'Segment %d' % i
            if part(pp, n):
                t = 0.0
                while t <= dur + 0.01:
                    _k(A, 'rot:' + n, t, round(7 * math.sin(2 * math.pi * (t / 1.6) - i * 0.8), 2)); t += 0.2
    # the emotion's body accent
    acc = {'laugh': ('laugh', 0.2), 'joy': ('cheer', 0.2), 'excited': ('bounce', 0.2), 'shocked': ('recoil', 0.1), 'surprised': ('recoil', 0.15),
           'scared': ('tremble', 0.1), 'sad': ('head_down', 0.2), 'cry': ('head_down', 0.1), 'tired': ('head_down', 0.3), 'angry': ('lean_in', 0.2),
           'furious': ('tremble', 0.1), 'proud': ('chest_up', 0.2), 'thinking': ('think', 0.3), 'confused': ('tilt', 0.2), 'skeptical': ('tilt', 0.3),
           'embarrassed': ('head_down', 0.3), 'happy': ('bounce', 0.3)}.get(d.get('emotion'))
    if acc and pp['plan'] in ('biped', 'bird', 'quadruped'):
        it = float(d.get('intensity') or 0.6)
        try:
            preset(A, pp, acc[0], 'auto', acc[1], min(dur, acc[1] + 1.4), amp=0.6 + 0.6 * it)
        except Exception:
            pass
    A['log'] = []
    return A


# ================================================================ presets (also used by the prompt editor)
def out_sign(pp, side):
    """+1 = clockwise lifts this arm outward / forward"""
    v = pp.get('view') or 'front'
    if v.startswith(('profile', '3q')):
        return 1 if v.endswith('_left') else -1
    return 1 if side == 'L' else -1


def _world_rest(pp, name):
    p = part(pp, name)
    return (p['pivot'], p['tip']) if p else (None, None)


def ik2(pp, upper, lower, target, side):
    """two-bone IK in the rest pose -> (upper deg, lower deg) relative rotations that bring the lower bone's tip to target"""
    pu, pl = part(pp, upper), part(pp, lower)
    if not pu or not pl:
        return None
    S, E0, W0 = np.array(pu['pivot']), np.array(pl['pivot']), np.array(pl['tip'])
    l1, l2 = float(np.linalg.norm(E0 - S)) or 1, float(np.linalg.norm(W0 - E0)) or 1
    P = np.array(target, float)
    v = P - S
    dd = max(abs(l1 - l2) + 1e-3, min(l1 + l2 - 1e-3, float(np.linalg.norm(v)) or 1e-3))
    base = math.atan2(v[1], v[0])
    a = math.acos(max(-1, min(1, (l1 * l1 + dd * dd - l2 * l2) / (2 * l1 * dd))))
    bend = -out_sign(pp, side)                          # elbows bend away from the body / knees forward
    th1 = base + bend * a
    E = S + l1 * np.array([math.cos(th1), math.sin(th1)])
    th2 = math.atan2(P[1] - E[1], P[0] - E[0])
    r1 = math.atan2(E0[1] - S[1], E0[0] - S[0]); r2 = math.atan2(W0[1] - E0[1], W0[0] - E0[0])
    du = math.degrees(th1 - r1); dl = math.degrees((th2 - r2) - (th1 - r1))
    norm = lambda x: (x + 180) % 360 - 180
    return round(norm(du), 1), round(norm(dl), 1)


PRESETS = ('wave', 'raise', 'point', 'cheer', 'clap', 'shrug', 'facepalm', 'think', 'nod', 'shake', 'tilt', 'look', 'head_down', 'recoil',
           'lean_in', 'chest_up', 'bow', 'jump', 'bounce', 'walk', 'laugh', 'tremble', 'dance', 'blink', 'wink', 'talk_hands', 'turn', 'kick',
           'flap', 'tail_wag', 'rest')
PRESET_FA = {'wave': 'دست تکان دادن', 'raise': 'دست بالا', 'point': 'اشاره', 'cheer': 'هورا (دو دست بالا)', 'clap': 'دست زدن', 'shrug': 'شانه بالا انداختن',
             'facepalm': 'دست روی صورت', 'think': 'دست زیر چانه', 'nod': 'سر تکان دادن (بله)', 'shake': 'سر تکان دادن (نه)', 'tilt': 'کج کردن سر',
             'look': 'نگاه کردن', 'head_down': 'سر پایین', 'recoil': 'عقب پریدن از تعجب', 'lean_in': 'جلو خم شدن', 'chest_up': 'سینه سپر کردن',
             'bow': 'تعظیم / خم شدن', 'jump': 'پریدن', 'bounce': 'بالا پایین شدن', 'walk': 'راه رفتن درجا', 'laugh': 'لرزش خنده', 'tremble': 'لرزیدن',
             'dance': 'رقصیدن', 'blink': 'پلک زدن', 'wink': 'چشمک', 'talk_hands': 'دست‌ها حین حرف زدن', 'turn': 'چرخاندن سر', 'kick': 'لگد',
             'flap': 'بال زدن', 'tail_wag': 'تکان دادن دم', 'rest': 'برگشت به حالت عادی'}


def _osc(A, track, t0, t1, center, amp, hz, phase=0.0, step=None):
    step = step or max(0.04, 1.0 / (hz * 4))
    t = t0
    while t <= t1 + 1e-6:
        _k(A, track, t, round(center + amp * math.sin(2 * math.pi * hz * (t - t0) + phase), 2), 'lin' if hz > 3 else 'ease')
        t += step


def _arm(pp, side):
    up = 'Humerus ' + side if part(pp, 'Humerus ' + side) else 'Wing ' + side if part(pp, 'Wing ' + side) else None
    lo = 'Radius ' + side if part(pp, 'Radius ' + side) else 'Wing tip ' + side if part(pp, 'Wing tip ' + side) else None
    return up, lo


def _sides(side, pp):
    if side in ('both', 'LR'):
        return ['L', 'R']
    if side in ('L', 'R'):
        return [side]
    return ['R'] if part(pp, 'Humerus R') or part(pp, 'Wing R') else ['L']


def _hold_edges(A, tracks, t0, t1, dur):
    """before a preset writes into [t0, t1]: keep what was there right before and right after (the motion returns)"""
    for tr in tracks:
        keys = A['tracks'].get(tr) or []
        if not keys:                                    # untouched until now: the rest pose around the motion
            rest = [0.0, 0.0] if tr.startswith(('pos:', 'gaze')) else [1.0, 1.0] if tr.startswith('scale:') else 0.0
            _k(A, tr, max(0, t0 - 0.01), rest); _k(A, tr, min(dur, t1 + 0.25), rest)
            continue
        v0, v1 = value(keys, t0), value(keys, min(dur, t1 + 0.25))
        _clear(A, tr, t0, t1 + 0.25)
        if _num(v0) or isinstance(v0, list):
            _k(A, tr, max(0, t0 - 0.01), v0)
            _k(A, tr, min(dur, t1 + 0.25), v1)


def preset(A, pp, name, side='auto', t0=0.3, t1=None, amp=1.0, speed=1.0, target=None):
    """write one named motion into [t0, t1]. Returns the list of tracks it touched."""
    dur = A['dur']
    t1 = min(dur, t1 if t1 is not None else t0 + 1.5)
    t0 = max(0.0, min(t0, dur - 0.1))
    if t1 <= t0:
        t1 = min(dur, t0 + 0.8)
    a = float(amp or 1.0); sp = float(speed or 1.0)
    head = 'Head' if part(pp, 'Head') else None
    neck = 'Neck' if part(pp, 'Neck') else head
    core = next((p['name'] for p in pp['parts'] if p['name'] in ('Spine', 'Body 1', 'Thorax', 'Body')), None)
    sides = _sides(side, pp)
    touched = []
    fwd = -1 if (pp.get('view') or '').endswith('_left') else 1 if (pp.get('view') or '').endswith('_right') else 0

    def arm_to(s, tx, ty, wob=0.0, hz=2.5):
        up, lo = _arm(pp, s)
        if not up or not lo:
            return
        r = ik2(pp, up, lo, (tx, ty), s)
        if not r:
            return
        _hold_edges(A, ['rot:' + up, 'rot:' + lo], t0, t1, dur)
        rise = min(0.35, (t1 - t0) / 3)
        _k(A, 'rot:' + up, t0 + rise, r[0])
        _k(A, 'rot:' + up, t1 - rise, r[0])
        if wob:
            _osc(A, 'rot:' + lo, t0 + rise, t1 - rise, r[1], wob * a, hz * sp)
        else:
            _k(A, 'rot:' + lo, t0 + rise, r[1]); _k(A, 'rot:' + lo, t1 - rise, r[1])
        touched.extend(['rot:' + up, 'rot:' + lo])

    def shoulder(s):
        up, _ = _arm(pp, s)
        return part(pp, up)['pivot'] if up else None

    def arm_len(s):
        up, lo = _arm(pp, s)
        if not up or not lo:
            return 0
        pu, pl = part(pp, up), part(pp, lo)
        return math.dist(pu['pivot'], pu['tip']) + math.dist(pl['pivot'], pl['tip'])

    W, H = pp['size']
    hc = None
    if head:
        hp = part(pp, 'Head'); hc = ((hp['pivot'][0] + hp['tip'][0]) / 2, (hp['pivot'][1] + hp['tip'][1]) / 2)
    if name in ('wave', 'raise', 'point', 'cheer', 'talk_hands', 'flap'):
        for s in (sides if name not in ('cheer', 'flap') else ['L', 'R']):
            S0 = shoulder(s)
            if not S0:
                continue
            L = arm_len(s) * 0.92
            o = out_sign(pp, s)
            dx = -1 if o > 0 else 1                      # outward direction on screen for this arm
            if (pp.get('view') or '').startswith(('profile', '3q')):
                dx = fwd or dx
            if name == 'wave':
                arm_to(s, S0[0] + dx * L * 0.55, S0[1] - L * 0.75, wob=28, hz=2.4)
            elif name == 'raise':
                arm_to(s, S0[0] + dx * L * 0.25, S0[1] - L * 0.96)
            elif name == 'point':
                arm_to(s, S0[0] + dx * L, S0[1] - L * 0.05)
            elif name == 'cheer':
                arm_to(s, S0[0] + dx * L * 0.45, S0[1] - L * 0.88, wob=10, hz=3)
            elif name == 'flap':
                if fwd and (pp.get('view') or '').startswith('profile'):   # side-on: both wings rise over the back together
                    arm_to(s, S0[0] - fwd * L * 0.35, S0[1] - L * 0.85, wob=30, hz=4)
                else:
                    arm_to(s, S0[0] + dx * L * 0.8, S0[1] - L * 0.4, wob=35, hz=4)
            else:
                arm_to(s, S0[0] + dx * L * 0.55, S0[1] + L * 0.25, wob=14, hz=1.6)
    elif name in ('clap', 'facepalm', 'think') and hc:
        for s in (['L', 'R'] if name == 'clap' else sides[:1]):
            S0 = shoulder(s)
            if not S0:
                continue
            L = arm_len(s)
            if name == 'clap':
                arm_to(s, W / 2.0 + (-1 if s == 'L' else 1) * L * 0.08, S0[1] + L * 0.35, wob=9, hz=3.2)
            elif name == 'facepalm':
                arm_to(s, hc[0], hc[1])
            else:
                arm_to(s, hc[0] + (part(pp, 'Head')['w'] * 0.15 * (1 if s == 'R' else -1)), part(pp, 'Head')['pivot'][1])
        if name == 'facepalm' and pp['face'].get('on'):
            for e in ('eye_L', 'eye_R'):
                _face_window(A, pp, 'face:' + e, 'closed', t0 + 0.3, t1 - 0.2)
    elif name == 'shrug':
        for s in ('L', 'R'):
            S0 = shoulder(s)
            if S0:
                L = arm_len(s)
                o = out_sign(pp, s)
                arm_to(s, S0[0] + (-1 if o > 0 else 1) * L * 0.55, S0[1] + L * 0.3)
        if head:
            _hold_edges(A, ['pos:Head'], t0, t1, dur); _k(A, 'pos:Head', t0 + 0.2, [0, H * 0.012]); _k(A, 'pos:Head', t1 - 0.2, [0, H * 0.012]); touched.append('pos:Head')
        if pp['face'].get('on'):
            _face_window(A, pp, 'face:brow_L', 'raised', t0, t1); _face_window(A, pp, 'face:brow_R', 'raised', t0, t1)
            _face_window(A, pp, 'face:mouth', 'flat', t0, t1)
    elif name in ('nod', 'shake', 'tilt', 'head_down', 'turn', 'look') and head:
        if name == 'nod':
            _hold_edges(A, ['pos:Head', 'rot:' + head], t0, t1, dur)
            n = max(2, int(round((t1 - t0) * 2.2 * sp)))
            for i in range(n + 1):
                tt = t0 + (t1 - t0) * i / n
                _k(A, 'pos:Head', tt, [0, (H * 0.018 * a) if i % 2 else 0])
            touched += ['pos:Head']
        elif name == 'shake':
            _hold_edges(A, ['turn'], t0, t1, dur)
            _osc(A, 'turn', t0, t1, 0, 0.55 * a, 2.4 * sp); _k(A, 'turn', t1, 0)
            _osc(A, 'rot:' + head, t0, t1, 0, 2.5 * a, 2.4 * sp, math.pi / 2)
            touched += ['turn', 'rot:' + head]
        elif name == 'tilt':
            sg = -1 if sides[0] == 'L' else 1
            _hold_edges(A, ['rot:' + head], t0, t1, dur)
            _k(A, 'rot:' + head, t0 + 0.3, sg * 12 * a); _k(A, 'rot:' + head, t1 - 0.2, sg * 12 * a); touched.append('rot:' + head)
        elif name == 'head_down':
            _hold_edges(A, ['pos:Head', 'rot:' + neck], t0, t1, dur)
            _k(A, 'pos:Head', t0 + 0.4, [0, H * 0.02 * a]); _k(A, 'pos:Head', t1, [0, H * 0.02 * a])
            _k(A, 'rot:' + neck, t0 + 0.4, 4 * fwd * a if fwd else 0); _k(A, 'rot:' + neck, t1, 4 * fwd * a if fwd else 0)
            if pp['face'].get('on'):
                _hold_edges(A, ['gaze'], t0, t1, dur); _k(A, 'gaze', t0 + 0.3, [0, 0.7]); _k(A, 'gaze', t1, [0, 0.7])
            touched += ['pos:Head', 'rot:' + neck]
        else:                                           # turn / look: target direction
            tgt = target or ('left' if sides[0] == 'L' else 'right')
            g = FK.GAZE_OF.get(tgt, (0, 0))
            _hold_edges(A, ['turn', 'gaze', 'rot:' + head], t0, t1, dur)
            _k(A, 'turn', t0 + 0.25, round(g[0] * 0.6 * a, 2)); _k(A, 'turn', t1, round(g[0] * 0.6 * a, 2))
            _k(A, 'gaze', t0 + 0.12, [g[0], g[1]]); _k(A, 'gaze', t1, [g[0], g[1]])
            if g[1]:
                _k(A, 'rot:' + head, t0 + 0.25, -g[1] * 6 * (fwd or 1)); _k(A, 'rot:' + head, t1, -g[1] * 6 * (fwd or 1))
            touched += ['turn', 'gaze']
    elif name in ('recoil', 'lean_in', 'chest_up', 'bow') and core:
        ang = {'recoil': -7, 'lean_in': 6, 'chest_up': -4, 'bow': 28}[name] * a * (fwd or 1)
        _hold_edges(A, ['rot:' + core, 'pos:root'], t0, t1, dur)
        rise = 0.12 if name == 'recoil' else 0.35
        _k(A, 'rot:' + core, t0 + rise, round(ang, 1)); _k(A, 'rot:' + core, t1 - 0.1, round(ang * (0.5 if name == 'recoil' else 1), 1))
        if name == 'recoil':
            _k(A, 'pos:root', t0 + rise, [-(fwd or 0) * W * 0.02, -H * 0.015]); _k(A, 'pos:root', t1, [0, 0])
        if name == 'bow' and fwd == 0:
            _k(A, 'pos:Head', t0 + 0.4, [0, H * 0.05 * a]); _k(A, 'pos:Head', t1 - 0.1, [0, H * 0.05 * a]); touched.append('pos:Head')
        touched += ['rot:' + core, 'pos:root']
    elif name in ('jump', 'bounce'):
        _hold_edges(A, ['pos:root', 'scale:root'], t0, t1, dur)
        if name == 'jump':
            m = (t0 + t1) / 2
            _k(A, 'scale:root', t0 + 0.12, [1.04, 0.93]); _k(A, 'pos:root', t0 + 0.12, [0, 0])
            hr = _headroom(pp)                          # the head never leaves the frame: a tight shot gets a small hop
            st_ = 1 + min(0.05, 0.3 * hr / float(H))
            lift = min(H * 0.16 * a, max(0.0, 0.85 * hr - H * (st_ - 1)))
            if lift < H * 0.04:
                # a tight shot (the figure fills the frame): the camera "pulls back" at the top of the jump - the figure
                # shrinks a little around its feet, so it can leave the ground while the head stays inside the frame
                lift = H * 0.06 * a
                _k(A, 'pos:root', m, [0, -lift]); _k(A, 'scale:root', m, [0.88, 0.9])
            else:
                _k(A, 'pos:root', m, [0, -lift]); _k(A, 'scale:root', m, [0.97, st_])
            _k(A, 'pos:root', t1 - 0.1, [0, 0]); _k(A, 'scale:root', t1 - 0.1, [1.04, 0.94]); _k(A, 'scale:root', t1, [1, 1])
            for s in ('L', 'R'):
                for nm, ang in (('Femur ', 12), ('Tibia ', -24)):
                    if part(pp, nm + s):
                        # side view: both knees forward (the facing side), the shins fold back; front view: a small outward tuck
                        sg = -fwd if fwd else ((1 if s == 'L' else -1) * 0.6)
                        _k(A, 'rot:' + nm + s, t0 + 0.12, ang * sg * 0.5); _k(A, 'rot:' + nm + s, m, ang * sg); _k(A, 'rot:' + nm + s, t1, 0)
        else:
            n = max(2, int((t1 - t0) * 3 * sp))
            for i in range(n + 1):
                _k(A, 'pos:root', t0 + (t1 - t0) * i / n, [0, (-H * 0.02 * a) if i % 2 else 0])
        touched += ['pos:root', 'scale:root']
    elif name in ('walk', 'kick'):
        for s, ph in (('L', 0), ('R', math.pi)):
            if part(pp, 'Femur ' + s):
                if name == 'walk':
                    _hold_edges(A, ['rot:Femur ' + s, 'rot:Tibia ' + s], t0, t1, dur)
                    _osc(A, 'rot:Femur ' + s, t0, t1, 0, 18 * a, 1.1 * sp, ph)
                    _osc(A, 'rot:Tibia ' + s, t0, t1, -8 * (fwd or 1), 10 * a, 1.1 * sp, ph + 1.2)
                    touched += ['rot:Femur ' + s, 'rot:Tibia ' + s]
                elif s == sides[0]:
                    _hold_edges(A, ['rot:Femur ' + s], t0, t1, dur)
                    _k(A, 'rot:Femur ' + s, t0 + 0.15, -10 * (fwd or 1)); _k(A, 'rot:Femur ' + s, t0 + 0.35, 55 * a * (fwd or (1 if s == 'R' else -1)) * -1)
                    _k(A, 'rot:Femur ' + s, t1, 0); touched.append('rot:Femur ' + s)
        if name == 'walk':
            n = max(2, int((t1 - t0) * 2.2 * sp))
            _hold_edges(A, ['pos:root'], t0, t1, dur)
            for i in range(n + 1):
                _k(A, 'pos:root', t0 + (t1 - t0) * i / n, [0, (-H * 0.01) if i % 2 else 0])
    elif name in ('laugh', 'tremble', 'dance') and core:
        hz, am = {'laugh': (4.2, 3.0), 'tremble': (9.0, 1.0), 'dance': (1.6, 8.0)}[name]
        _hold_edges(A, ['rot:' + core], t0, t1, dur)
        _osc(A, 'rot:' + core, t0, t1, 0, am * a, hz * sp); _k(A, 'rot:' + core, t1, 0)
        touched.append('rot:' + core)
        if head:
            _hold_edges(A, ['rot:' + head], t0, t1, dur)
            _osc(A, 'rot:' + head, t0, t1, 0, am * 0.7 * a, hz * sp, 1.0); _k(A, 'rot:' + head, t1, 0); touched.append('rot:' + head)
        if name == 'dance':
            for s, ph in (('L', 0), ('R', math.pi)):
                up, lo = _arm(pp, s)
                if up:
                    _hold_edges(A, ['rot:' + up], t0, t1, dur)
                    _osc(A, 'rot:' + up, t0, t1, out_sign(pp, s) * 60 * a, 30 * a, 1.6 * sp, ph); _k(A, 'rot:' + up, t1, 0); touched.append('rot:' + up)
    elif name in ('blink', 'wink') and pp['face'].get('on'):
        for e in (['eye_L', 'eye_R'] if name == 'blink' else ['eye_' + sides[0]]):
            _face_window(A, pp, 'face:' + e, 'closed' if name == 'blink' else 'happy', t0, t0 + (0.11 if name == 'blink' else 0.45))
    elif name == 'tail_wag':
        for n in ('Tail 1', 'Tail 2'):
            if part(pp, n):
                _hold_edges(A, ['rot:' + n], t0, t1, dur); _osc(A, 'rot:' + n, t0, t1, 0, 22 * a, 3 * sp); touched.append('rot:' + n)
    elif name == 'rest':
        for tr in list(A['tracks']):
            if tr.startswith(('rot:', 'pos:')):
                _hold_edges(A, [tr], t0, t1, dur)
                _k(A, tr, t0 + 0.3, [0, 0] if tr.startswith('pos:') else 0); _k(A, tr, t1, [0, 0] if tr.startswith('pos:') else 0)
                touched.append(tr)
    else:
        raise KeyError(name)
    return touched


EAR_OF = {'angry': -1.0, 'furious': -1.0, 'scared': -1.0, 'sad': -0.7, 'cry': -0.7, 'embarrassed': -0.6, 'tired': -0.5, 'pain': -0.8,
          'disgust': -0.5, 'worried': -0.4, 'surprised': 1.0, 'shocked': 0.9, 'excited': 0.7, 'thinking': 0.5, 'happy': 0.3, 'joy': 0.4,
          'love': 0.2, 'confused': 0.4, 'skeptical': 0.2, 'determined': 0.4}


def ear_of(emotion):
    return EAR_OF.get(str(emotion or ''), 0.0)


def ear_parts(pp):
    return [p['name'] for p in pp['parts'] if p['name'].startswith('Ear')]


def ear_deg(pp, name, v):
    """v: -1 = flat back (fear / anger), 0 = rest, +1 = up and alert -> the ear's rotation in degrees"""
    view = pp.get('view') or 'front'
    if view.startswith(('profile', '3q')):
        bs = -1 if view.endswith('_right') else 1
    else:
        p = part(pp, name)
        hp = part(pp, 'Head')
        cx = (hp['pivot'][0] + hp['tip'][0]) / 2.0 if hp else pp['size'][0] / 2.0
        bs = -1 if (p and p['pivot'][0] < cx) else 1
    return round(bs * (-v) * (28.0 if v < 0 else 10.0), 1)


def ears(A, pp, v, t0=0.0, t1=None, rnd=None, twitch=True):
    """the ears' pose from t0 (to t1, then back), + a little twitch now and then"""
    names = ear_parts(pp)
    if not names:
        return []
    dur = A['dur']
    for n in names:
        tr = 'rot:' + n
        d0 = ear_deg(pp, n, v)
        if t1 is None or t1 >= dur - 0.02:
            _clear(A, tr, t0, dur)
            _k(A, tr, t0, value(A['tracks'].get(tr) or [], t0, 0.0) if t0 > 0 else d0)
            _k(A, tr, min(dur, t0 + 0.25), d0)
            if twitch and rnd is not None:
                t = t0 + rnd.uniform(1.2, 2.6)
                while t < dur - 0.3:
                    _k(A, tr, t, d0); _k(A, tr, t + 0.08, d0 + (6 if rnd.random() < 0.5 else -6)); _k(A, tr, t + 0.2, d0)
                    t += rnd.uniform(2.5, 5.0)
        else:
            _hold_edges(A, [tr], t0, t1, dur)
            _k(A, tr, min(t1, t0 + 0.2), d0); _k(A, tr, max(t0, t1 - 0.15), d0)
    return ['rot:' + n for n in names]


def _face_window(A, pp, track, state, t0, t1):
    """a face state from t0 to t1, then back to what it was"""
    keys = A['tracks'].get(track) or []
    before = value(keys, max(0, t0 - 0.001)) if keys else None
    after = value(keys, t1 + 0.001) if keys else before
    _clear(A, track, t0, t1)
    _k(A, track, t0, state, 'hold')
    if t1 < A['dur'] - 0.02 and after:
        _k(A, track, t1, after, 'hold')


def set_emotion(A, pp, emotion, intensity=0.7, t0=0.0, t1=None, gaze=None):
    f = FK.face_for(emotion, intensity, gaze)
    t1 = A['dur'] if t1 is None else t1
    for s in FACE_SLOTS:
        if s == 'mouth' or s in pp['face'].get('slots', {}):
            if t1 >= A['dur'] - 0.02:
                _clear(A, 'face:' + s, t0, A['dur'])
                _k(A, 'face:' + s, t0, f[s], 'hold')
            else:
                _face_window(A, pp, 'face:' + s, f[s], t0, t1)
    if t1 < A['dur'] - 0.02:
        _face_window(A, pp, 'face:pupil', f['pupil'], t0, t1)
    else:
        _clear(A, 'face:pupil', t0, A['dur']); _k(A, 'face:pupil', t0, f['pupil'], 'hold')
    if gaze or emotion in ('thinking', 'sad', 'embarrassed', 'sly', 'skeptical'):
        _k(A, 'gaze', t0 + 0.1, f['gaze'])
    ears(A, pp, ear_of(emotion) * (0.6 + 0.5 * float(intensity or 0.7)), t0, t1, twitch=False)


# ================================================================ 1.5.1: reach (IK to a point) + my motions (saved, reusable)
def reach(A, pp, side, target, t0, t1=None, amp=1.0):
    """the hand (or wing tip) goes to a point and stays there until t1: target = up | down | forward | out | camera | high |
    [x, y] (0..1 of the character box, or pixels). Solved with the two-bone IK. -> tracks touched"""
    dur = A['dur']
    t1 = min(dur, t1 if t1 is not None else t0 + 1.8)
    if t1 <= t0 + 0.2:
        t1 = min(dur, t0 + 0.8)
    s = _sides(side, pp)[0]
    up, lo = _arm(pp, s)
    if not up or not lo:
        return []
    pu, pl = part(pp, up), part(pp, lo)
    S0 = np.array(pu['pivot'], float)
    L = math.dist(pu['pivot'], pu['tip']) + math.dist(pl['pivot'], pl['tip'])
    W, H = pp['size']
    if isinstance(target, (list, tuple)) and len(target) == 2:
        tx, ty = float(target[0]), float(target[1])
        P = (tx * W, ty * H) if max(abs(tx), abs(ty)) <= 1.5 else (tx, ty)
    else:
        v = pp.get('view') or 'front'
        fwd = -1 if v.endswith('_left') else 1 if v.endswith('_right') else 0
        ox = -1 if S0[0] < W / 2.0 else 1
        dirs = {'up': (ox * 0.25, -1.0), 'high': ((fwd or ox) * 0.7, -0.75), 'down': (ox * 0.35, 0.9), 'forward': ((fwd or ox) * 1.0, -0.12),
                'out': (ox * 1.0, -0.05), 'camera': (ox * 0.45, 0.2)}
        dv = np.array(dirs.get(str(target), dirs['forward']), float)
        dv /= max(1e-6, float(np.linalg.norm(dv)))
        P = tuple(S0 + 0.93 * L * max(0.4, min(1.0, float(amp or 1.0))) * dv)
    r = ik2(pp, up, lo, P, s)
    if not r:
        return []
    tr = ['rot:' + up, 'rot:' + lo]
    _hold_edges(A, tr, t0, t1, dur)
    rise = min(0.45, (t1 - t0) / 3)
    for n, val in zip(tr, r):
        _k(A, n, t0 + rise * 0.8, round(val * 1.06, 1))     # a small overshoot, then settle
        _k(A, n, t0 + rise, val)
        _k(A, n, max(t0 + rise, t1 - 0.12), val)
    hp = part(pp, 'Head')
    if hp and pp['face'].get('on'):
        hx = (hp['pivot'][0] + hp['tip'][0]) / 2.0
        g = [round(max(-0.8, min(0.8, (P[0] - hx) / max(1.0, W * 0.4))), 2), round(max(-0.6, min(0.6, (P[1] - hp['pivot'][1]) / max(1.0, H * 0.4))), 2)]
        _hold_edges(A, ['gaze'], t0, t1, dur)
        _k(A, 'gaze', t0 + 0.1, g); _k(A, 'gaze', max(t0 + 0.1, t1 - 0.1), g)
        tr.append('gaze')
    return tr


MOTIONS_P = os.path.join(os.path.expanduser('~'), '.trilomo_motions.json')     # live.py points it into TrilomoData


def _motions():
    try:
        return json.load(open(MOTIONS_P, encoding='utf-8'))
    except Exception:
        return {}


def list_motions():
    return [{'name': k, 'len': v.get('len'), 'plan': v.get('plan'), 'tracks': len(v.get('tracks') or {})} for k, v in sorted(_motions().items())]


def save_motion(name, A, pp, t0=0.0, t1=None):
    """the keys of [t0, t1] of this shot -> a named motion you can put on any character in any video"""
    name = re.sub(r'\s+', ' ', str(name or '')).strip()[:40]
    if not name:
        return False
    t1 = A['dur'] if t1 is None else t1
    if t1 <= t0 + 0.05:
        return False
    tr = {}
    for k, keys in A['tracks'].items():
        if k in ('pos:root', 'scale:root') and not any(t0 <= q[0] <= t1 for q in keys):
            continue
        inside = [q for q in keys if t0 - 1e-3 <= q[0] <= t1 + 1e-3]
        if not inside:
            continue
        v0, v1 = value(keys, t0), value(keys, t1)
        L = [[0.0, v0, 'ease']] + [[round(q[0] - t0, 3), q[1], q[2] if len(q) > 2 else 'ease'] for q in inside] + [[round(t1 - t0, 3), v1, 'ease']]
        seen, out = set(), []
        for q in L:
            if q[0] not in seen:
                seen.add(q[0]); out.append(q)
        tr[k] = out
    if not tr:
        return False
    M = _motions()
    M[name] = {'plan': pp['plan'], 'view': pp.get('view'), 'len': round(t1 - t0, 3), 'tracks': tr, 'made': time.time()}
    try:
        os.makedirs(os.path.dirname(MOTIONS_P) or '.', exist_ok=True)
        tmp = MOTIONS_P + '.tmp'
        json.dump(M, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(tmp, MOTIONS_P)
    except Exception as e:
        print('motions save:', repr(e))
        return False
    return True


def delete_motion(name):
    M = _motions()
    if name not in M:
        return False
    del M[name]
    json.dump(M, open(MOTIONS_P, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return True


def use_motion(A, pp, name, t0=0.0, speed=1.0):
    """put a saved motion on this puppet from t0 (only the tracks this character has)"""
    m = _motions().get(name)
    if not m:
        low = {k.lower(): k for k in _motions()}
        m = _motions().get(low.get(str(name).lower(), ''))
    if not m:
        return []
    sp = max(0.25, min(4.0, float(speed or 1.0)))
    dur = A['dur']
    ln = float(m.get('len') or 1.0) / sp
    t1 = min(dur, t0 + ln)
    touched = []
    mirror = (m.get('view') or 'front')[-5:] != (pp.get('view') or 'front')[-5:] and (pp.get('view') or '').endswith(('_left', '_right')) \
        and (m.get('view') or '').endswith(('_left', '_right'))
    for k, keys in (m.get('tracks') or {}).items():
        if k.startswith(('rot:', 'pos:')) and k not in ('pos:root',) and not part(pp, k[4:]):
            continue
        if k.startswith('face:') and not talks(pp):
            continue
        _hold_edges(A, [k], t0, t1, dur)
        for q in keys:
            t = t0 + float(q[0]) / sp
            if t > dur + 1e-3:
                break
            v = q[1]
            if mirror and k.startswith('rot:') and _num(v):
                v = -v                                      # facing the other way: the same motion, mirrored
            _k(A, k, t, v, q[2] if len(q) > 2 else 'ease')
        touched.append(k)
    return touched


_REACH_RX = r'\breach|grab|pick (it )?up|take (the|a|it)|stretch (out )?(his |her |its )?(arm|hand)|دست(ش)? (را |رو )?دراز|دراز کن|برداره?\b|بردار|بگیره?\b|دستش برسه|برس(ه)?\b'
_EAR_RX = [('back', r'ears? (back|down|flat)|flatten|گوش(ها)?(ش|هاش)? (را |رو )?(عقب|بخوابون|خوابون|بخواب|پایین)|گوش خوابوند'),
           ('up', r'ears? up|perk|گوش(ها)?(ش|هاش)? (را |رو )?(بالا|تیز)|گوش تیز'), ('twitch', r'twitch|گوش(ش|هاش)? (را |رو )?(تکان|تکون)')]
_SAVE_RX = r'save (this |it )?(motion |move )?as\s+["«]?([^"»]+)["»]?|(?:به اسم|با اسم|به نام|با نام)\s+["«]?([^"»]+?)["»]?\s+ذخیره|ذخیره(?:ش)? کن (?:به اسم|با اسم|به نام|با نام)\s+["«]?([^"»]+)["»]?'


# ================================================================ the prompt editor
FA_DIG = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫', '01234567890123456789.')
_PRE_RX = [('wave', r'wave|waving|hello|hi\b|bye|دست تکان|دست تکون|دست[^.،]{0,22}(تکان|تکون)|سلام|خداحافظ|بای\b'), ('cheer', r'cheer|hooray|celebrat|both (hands|arms) up|هورا|جشن|دو ?دست(ش)? (را |رو )?بالا'),
           ('raise', r'raise|lift|put up|hand up|arm up|بالا ?بیار|بالا ?ببر|دست(ش)? (را |رو )?بالا|دست بالا'), ('point', r'point|اشاره'),
           ('clap', r'clap|applau|دست بزن|دست زدن|کف بزن|تشویق'), ('shrug', r'shrug|\bشانه|\bشونه'), ('facepalm', r'facepalm|hand on (the )?face|دست روی صورت|کف دست روی'),
           ('think', r'think|chin|hmm|فکر|چانه|چونه'), ('nod', r'\bnod|\byes\b|agree|سر تکان.*(بله|آره|تایید)|تایید|بله|آره|سر(ش)? (را |رو )?تکان'),
           ('shake', r'shake (the |his |her |its )?head|\bno\b|\bنه\b|مخالف'), ('tilt', r'tilt|کج'), ('head_down', r'head down|look down|hang (his|her|its)? ?head|سر(ش)? پایین|سربه ?زیر'),
           ('look', r'look|glance|stare|gaze|نگاه|ببینه|زل'), ('recoil', r'recoil|jump back|flinch|startle|عقب بپر|جا بخور|یکه'),
           ('lean_in', r'lean (in|forward)|جلو خم'), ('chest_up', r'chest (out|up)|proud stance|سینه سپر|سینه جلو'), ('bow', r'\bbow|bend (over|down)|crouch|تعظیم|خم شو|خم بشه|دولا'),
           ('jump', r'jump|hop|leap|بپر|پرش|بپره|جهش'), ('bounce', r'bounce|bob|بالا پایین'), ('walk', r'walk|step|march|راه برو|راه بره|قدم'),
           ('kick', r'kick|لگد|شوت'), ('laugh', r'laugh|giggle|bursts? out|بخند|خنده|قهقهه'), ('tremble', r'trembl|shiver|shak(e|ing) with|بلرز|لرز'),
           ('dance', r'dance|groove|برقص|رقص'), ('wink', r'wink|چشمک'), ('blink', r'blink|پلک'), ('flap', r'flap|بال بزن|بال زدن'),
           ('tail_wag', r'wag|دم(ش)? (را |رو )?تکان|دم تکون'), ('talk_hands', r'gesture|explain(ing)? with hands|دست.*حرف|ژست'),
           ('rest', r'reset|neutral pose|stand still|still\b|rest\b|عادی|آروم بایست|بی ?حرکت')]
_PART_RX = [('Carpus', r'wrist|مچ دست|کف دست|\bhand\b(?! up)'), ('Radius', r'forearm|ساعد'), ('Humerus', r'\barm|بازو|دست'), ('Tarsus', r'ankle|foot|مچ پا|کف پا'),
            ('Tibia', r'knee|shin|زانو|ساق'), ('Femur', r'\bleg|thigh|ران\b|پا\b|پاش'), ('Neck', r'neck|گردن'), ('Head', r'head|سر\b|سرش'),
            ('Spine', r'body|torso|spine|chest|back\b|بدن|تنه|کمر|سینه'), ('Tail 1', r'tail|\bدم\b'), ('Wing', r'wing|بال')]
_FACE_RX = [('face:mouth', 'o', r'open (the |his |her )?mouth|mouth open|دهان(ش)? باز|دهن(ش)? باز'), ('face:mouth', 'neutral', r'close (the |his |her )?mouth|دهان(ش)? (را |رو )?ببند|دهن(ش)? بسته'),
            ('face:mouth', 'smile', r'\bsmile|لبخند'), ('face:mouth', 'teeth', r'teeth|grit|دندان'), ('eyes', 'closed', r'close (the |his |her )?eyes|eyes closed|چشم(ها|اش|هاش)? (را |رو )?ببند|چشم(ها)?ش? بسته'),
            ('eyes', 'wide', r'wide eyes|eyes wide|چشم(ها)?ش? گرد|چشم(ها)?ش? درشت'), ('eyes', 'squint', r'squint|چشم(ها)?ش? (را |رو )?تنگ|ریز کن'),
            ('brows', 'raised', r'raise (the |his |her )?(eye)?brows|brows up|ابرو(ها)?ش? (را |رو )?بالا'), ('brows', 'angry', r'frown|furrow|اخم')]
_SIDE_L = r'\bleft\b|چپ'
_SIDE_R = r'\bright\b|راست'


def _times(t, dur):
    """-> (t0, t1, whole) from words like 'from 1 to 2 s', 'at 1.5', 'start', 'end', 'whole shot', 'از ۱ تا ۲ ثانیه'"""
    s = t.translate(FA_DIG).replace('\u200c', '')
    m = re.search(r'(?:from|از|بین)\s*(?:(?:the\s*)?(?:second|sec)|ثانیه(?:\s*ی)?)?\s*(\d+(?:\.\d+)?)\s*(?:s|sec|ثانیه)?\s*(?:to|until|till|-|تا|و)\s*(\d+(?:\.\d+)?)', s, re.I)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return max(0, min(a, b)), min(dur, max(a, b)), False
    m = re.search(r'(?:at|در|ثانیه(?:\s*ی)?|second)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:s\b|sec|ثانیه)', s, re.I)
    if m and not re.search(r'(\d+(?:\.\d+)?)\s*(?:deg|degree|درجه|°)', s[m.start():m.end() + 8], re.I):
        a = float(m.group(1) or m.group(2))
        return min(a, dur - 0.2), None, False
    if re.search(r'whole|all the time|entire|throughout|تمام|کل\b|همه ?ی? شات|تا آخر', s, re.I):
        return 0.0, dur, True
    if re.search(r'\bend\b|at the end|last|آخر|انتها|پایان', s, re.I):
        return max(0, dur - 1.3), dur, False
    if re.search(r'middle|وسط', s, re.I):
        return max(0, dur / 2 - 0.7), min(dur, dur / 2 + 0.7), False
    if re.search(r'\bstart|beginning|first|اول|ابتدا|شروع', s, re.I):
        return 0.0, min(dur, 1.3), False
    return None, None, False


def parse(text, pp, A):
    """rules for Persian / English requests -> ops. Several requests: split by 'then', 'and then', 'بعد', '،', ';'"""
    D = _dir_mod()
    dur = A['dur']
    ops = []
    chunks = [c.strip() for c in re.split(r'\bthen\b|\band then\b|;|\n|،|\bبعد(?:ش)?\b|\bسپس\b|\bو بعد\b', text, flags=re.I) if c.strip()]
    cursor = 0.3
    sv = re.search(_SAVE_RX, text, re.I)
    if sv:                                              # "save this motion as my wave" - the whole request is the save
        t0, t1, whole = _times(text.lower(), dur)
        nm = next(g for g in sv.groups()[2:] if g)
        return [{'op': 'save_motion', 'name': nm.strip(' .،'), 't0': t0 or 0.0, 't1': t1 or dur}]
    mine = sorted((m['name'] for m in list_motions()), key=len, reverse=True)
    for c in chunks:
        lo = c.lower().replace('\u200c', '')                # «دندون‌هاش» typed with a half-space = «دندونهاش» for the rules
        t0, t1, whole = _times(lo, dur)
        mm = next((n for n in mine if n.lower().replace('\u200c', '') in lo), None)
        if mm:
            a0 = t0 if t0 is not None else cursor
            ops.append({'op': 'motion', 'name': mm, 't0': round(a0, 2)})
            cursor = min(dur - 0.3, a0 + 1.0)
            continue
        if re.search(_REACH_RX, lo, re.I):
            sd = 'L' if re.search(_SIDE_L, lo) else 'R' if re.search(_SIDE_R, lo) else 'auto'
            if sd in ('L', 'R') and (pp.get('view') or 'front') == 'front':
                sd = 'R' if sd == 'L' else 'L'
            tg = 'up' if re.search(r'\bup\b|above|shelf|بالا|سقف|قفسه', lo) else 'down' if re.search(r'down|floor|ground|پایین|زمین|کف', lo) else \
                'camera' if re.search(r'camera|viewer|\bus\b|دوربین|بیننده|ما\b', lo) else 'out' if re.search(r'side|out\b|کنار|بغل', lo) else 'forward'
            a0 = t0 if t0 is not None else cursor
            ops.append({'op': 'reach', 'side': sd, 'target': tg, 't0': round(a0, 2), 't1': round(t1, 2) if t1 else round(min(dur, a0 + 1.8), 2)})
            cursor = min(dur - 0.3, (t1 or a0 + 1.8) + 0.1)
            continue
        ear = next((p for p, rx in _EAR_RX if re.search(rx, lo, re.I)), None)
        if ear and re.search(r'ear|گوش', lo):
            a0 = t0 if t0 is not None else 0.0 if whole else cursor
            ops.append({'op': 'ears', 'pose': ear, 't0': round(a0, 2), 't1': round(t1, 2) if t1 else None})
            continue
        if re.search(r'snarl|growl|bare (its |his |her )?teeth|غرش|غر(ّ)? بزن|خرخر|دندون(هاش)? (را |رو )?نشون|دندان(هایش)? (را )?نشان', lo):
            a0 = t0 if t0 is not None else 0.0 if whole else cursor
            ops.append({'op': 'face', 'slot': 'face:mouth', 'state': 'teeth', 't0': round(a0, 2), 't1': round(t1, 2) if t1 else None})
            continue
        amp = 1.5 if re.search(r'\bmore\b|bigger|lots|very|a lot|خیلی|زیاد|بیشتر|محکم', lo) else 0.6 if re.search(r'subtle|little|less|slightly|کم\b|کمی|آروم|آرام|یواش|ملایم', lo) else 1.0
        spd = 1.6 if re.search(r'fast|quick|rapid|سریع|تند', lo) else 0.6 if re.search(r'slow|آهسته|یواش|آروم', lo) else 1.0
        side = 'both' if re.search(r'both|two hands|هر دو|دو ?دست|دو ?پا', lo) else ('L' if re.search(_SIDE_L, lo) else 'R' if re.search(_SIDE_R, lo) else 'auto')
        if side in ('L', 'R') and (pp.get('view') or 'front') == 'front':
            side = 'R' if side == 'L' else 'L'           # "his right hand" = the screen-left one in a front view
        neg = re.search(r'remove|delete|no more|stop|without|حذف|پاک|بدون|نکن|نباشه', lo)
        if neg:
            pr = next((p for p, rx in _PART_RX if re.search(rx, lo, re.I)), None)
            tr = [k for k in A['tracks'] if pr and k.startswith('rot:' + pr)] or ([k for k in A['tracks'] if k.startswith('face:')] if re.search(r'face|صورت|چهره', lo) else [])
            if tr:
                ops.append({'op': 'clear', 'tracks': tr, 't0': t0 or 0, 't1': t1 or dur})
                continue
        emo = None
        for e, fa in D.EMO_FA.items():
            if fa and fa in c:
                emo = e
        if not emo:
            emo = D.norm_emotion('', lo) if re.search(r'look(s)? |feel|be |become|get |عصبانی|خوشحال|غمگین|متعجب|ترس|نگران|گیج|بخند|حالت|چهره|قیافه|surpris|angry|happy|sad|scared|shock|worr|confus|disgust|bored|proud|smug', lo) else None
        deg = re.search(r'(-?\d+(?:\.\d+)?)\s*(?:deg|degree|degrees|درجه|°)', lo.translate(FA_DIG))
        found = False
        for name, rx in _PRE_RX:
            if re.search(rx, lo, re.I) and not (name == 'look' and emo and re.search(r'look(s)? (surpris|angry|happy|sad|scared|shock|worr|confus)', lo)):
                if name in ('raise', 'tilt') and deg:
                    continue
                a0 = t0 if t0 is not None else cursor
                b0 = t1 if t1 is not None else min(dur, a0 + (0.25 if name in ('blink',) else 1.6 / spd if name not in ('jump',) else 0.9))
                tgt = None
                if name == 'look':
                    tgt = 'up' if re.search(r'\bup\b|بالا', lo) else 'down' if re.search(r'down|پایین', lo) else 'camera' if re.search(r'camera|دوربین|us\b|ما', lo) else \
                        ('left' if re.search(_SIDE_L, lo) else 'right' if re.search(_SIDE_R, lo) else 'right')
                ops.append({'op': 'preset', 'name': name, 'side': side, 't0': round(a0, 2), 't1': round(b0, 2), 'amp': amp, 'speed': spd, 'target': tgt})
                cursor = min(dur - 0.3, b0 + 0.1)
                found = True
                break
        for tr, stt, rx in _FACE_RX:
            if re.search(rx, lo, re.I):
                a0 = t0 if t0 is not None else 0.0 if whole else cursor
                ops.append({'op': 'face', 'slot': tr, 'state': stt, 't0': round(a0, 2), 't1': round(t1, 2) if t1 else None})
                found = True
        if emo and emo != 'neutral' or (emo == 'neutral' and re.search(r'neutral|خنثی|عادی', lo)):
            a0 = t0 if t0 is not None else (0.0 if whole or not found else cursor)
            ops.append({'op': 'emotion', 'emotion': emo, 'intensity': 0.9 if amp > 1 else 0.4 if amp < 1 else 0.7, 't0': round(a0, 2), 't1': round(t1, 2) if t1 else None})
            found = True
        if deg:
            pr = next((p for p, rx in _PART_RX if re.search(rx, lo, re.I)), None)
            if pr:
                names = [p['name'] for p in pp['parts'] if p['name'].startswith(pr)]
                if pr not in ('Head', 'Neck', 'Spine', 'Tail 1'):
                    names = [n for n in names if n.endswith(' ' + (side if side in ('L', 'R') else 'R'))] or names[:1]
                for n in names[:2]:
                    a0 = t0 if t0 is not None else cursor
                    ops.append({'op': 'key', 'track': 'rot:' + n, 't': round(a0, 2), 'v': float(deg.group(1)), 't1': round(t1, 2) if t1 else None})
                found = True
        if not found:
            ops.append({'op': 'unknown', 'text': c})
    return ops


AI_EDIT = """You animate a 2D cut-out puppet for a YouTube Short. Convert the user's request (Persian or English) into edit operations.
Puppet: body plan {plan}, view {view} (screen side L/R; in a front view the character's own right hand is the screen-LEFT side "L"),
parts (rotate around their joint, degrees clockwise, relative to the parent): {parts}
Face slots: {face}. Eye states {eyes}; brow states {brows}; mouth states {mouths}; pupils normal|small|big.
Emotions: {emos}. Ready motions (presets): {presets}.
Shot length {dur} s. Current keyframes (summary): {summary}
Request: <<<{text}>>>
Return ONLY JSON: {{"ops": [ ...one or more of:
 {{"op":"preset","name":"<preset>","side":"L|R|both|auto","t0":sec,"t1":sec,"amp":0.3-2,"speed":0.3-2,"target":"left|right|up|down|camera (look only)"}},
 {{"op":"key","track":"rot:<part>","t":sec,"v":degrees,"t1":sec or null (hold until)}},
 {{"op":"face","slot":"face:eye_L|face:eye_R|face:brow_L|face:brow_R|face:mouth|face:pupil|eyes|brows","state":"<state>","t0":sec,"t1":sec or null}},
 {{"op":"emotion","emotion":"<emotion>","intensity":0-1,"t0":sec,"t1":sec or null}},
 {{"op":"gaze","x":-1..1,"y":-1..1,"t0":sec,"t1":sec or null}},
 {{"op":"clear","tracks":["rot:<part>", ...],"t0":sec,"t1":sec}},
 {{"op":"reach","side":"L|R|auto","target":"up|high|forward|out|down|camera" or [x, y] (0..1 of the character box),"t0":sec,"t1":sec}},
 {{"op":"ears","pose":"back|up|rest|twitch","t0":sec,"t1":sec or null}}   (only if the puppet has Ear parts),
 {{"op":"jaw","open":0-1,"t0":sec,"t1":sec or null}}   (an animal jaw held open; talking is automatic),
 {{"op":"motion","name":"<one of the saved motions>","t0":sec,"speed":0.3-3}},
 {{"op":"save_motion","name":"<name>","t0":sec,"t1":sec}}
], "summary_fa": "one short Persian sentence: what you changed"}}
Saved motions you can reuse by name: {mine}. Snarl = mouth state "teeth".
Stay inside the shot length. Prefer presets; use keys only for exact angles."""


def ai_ops(text, pp, A, ask):
    summ = '; '.join('%s: %d keys' % (k, len(v)) for k, v in sorted(A['tracks'].items()))[:900]
    prompt = AI_EDIT.format(plan=pp['plan'], view=pp.get('view'), parts=', '.join('%s %s' % (p['name'], p['limit']) for p in pp['parts']),
                            face=', '.join(pp['face'].get('slots', {}).keys()) or 'none (back view or no face)', eyes='|'.join(FK.EYE_STATES),
                            brows='|'.join(FK.BROWS), mouths='|'.join(FK.MOUTHS), emos='|'.join(FK.EMO), presets='|'.join(PRESETS), dur=A['dur'],
                            summary=summ or 'only the automatic idle motion', text=text[:600],
                            mine=', '.join(m['name'] for m in list_motions()) or 'none yet')
    r = ask(prompt)
    if not isinstance(r, dict):
        return None, ''
    return [o for o in (r.get('ops') or []) if isinstance(o, dict)], str(r.get('summary_fa') or '')[:300]


def apply_ops(A, pp, ops):
    """validated, clamped -> (done list, skipped list)"""
    done, skip = [], []
    dur = A['dur']
    clampt = lambda x, d=0.0: max(0.0, min(dur, float(x if x is not None else d)))
    for o in ops:
        try:
            k = o.get('op')
            if k == 'preset' and o.get('name') in PRESETS:
                t0 = clampt(o.get('t0'), 0.3)
                t1 = clampt(o.get('t1'), t0 + 1.5) if o.get('t1') is not None else None
                tr = preset(A, pp, o['name'], o.get('side') or 'auto', t0, t1, max(0.2, min(2.5, float(o.get('amp') or 1))),
                            max(0.2, min(3, float(o.get('speed') or 1))), o.get('target'))
                done.append(('preset', o['name'], tr))
            elif k == 'key' and str(o.get('track', '')).startswith('rot:') and part(pp, o['track'][4:]):
                p = part(pp, o['track'][4:])
                v = max(p['limit'][0], min(p['limit'][1], float(o['v'])))
                t = clampt(o.get('t'), 0.3)
                tr = 'rot:' + p['name']
                prev = value(A['tracks'].get(tr) or [], t, 0)
                if o.get('t1') is not None:
                    t1 = clampt(o['t1'])
                    _hold_edges(A, [tr], t, t1, dur)
                    _k(A, tr, t + 0.25, v); _k(A, tr, t1, v)
                else:
                    _k(A, tr, max(0, t - 0.25), prev); _k(A, tr, t, v)
                done.append(('key', tr, v))
            elif k == 'face':
                slot, stt = str(o.get('slot') or ''), str(o.get('state') or '')
                slots = {'eyes': ['face:eye_L', 'face:eye_R'], 'brows': ['face:brow_L', 'face:brow_R']}.get(slot, [slot])
                ok = False
                for s in slots:
                    valid = FK.EYE_STATES if 'eye' in s else tuple(FK.BROWS) if 'brow' in s else FK.MOUTHS if 'mouth' in s else tuple(FK.PUPILS) if 'pupil' in s else ()
                    if stt in valid and (pp['face'].get('on') or ('mouth' in s and jaw_on(pp))):
                        t0 = clampt(o.get('t0'), 0)
                        t1 = clampt(o['t1']) if o.get('t1') is not None else dur
                        if t1 >= dur - 0.02:
                            _clear(A, s, t0, dur); _k(A, s, t0, stt, 'hold')
                        else:
                            _face_window(A, pp, s, stt, t0, t1)
                        ok = True
                if 'mouth' in slot and ok and o.get('t1') is None and clampt(o.get('t0'), 0) == 0:
                    A['auto_talk'] = False                  # a mouth for the whole shot: no automatic lip sync over it
                (done if ok else skip).append(('face', slot, stt))
            elif k == 'emotion' and o.get('emotion') in FK.EMO:
                if not talks(pp) and not ear_parts(pp):
                    skip.append(('emotion', o['emotion'], 'no face (back view)')); continue
                t0 = clampt(o.get('t0'), 0); t1 = clampt(o['t1']) if o.get('t1') is not None else None
                set_emotion(A, pp, o['emotion'], float(o.get('intensity') or 0.7), t0, t1)
                done.append(('emotion', o['emotion'], ''))
            elif k == 'gaze':
                t0 = clampt(o.get('t0'), 0)
                g = [max(-1, min(1, float(o.get('x') or 0))), max(-1, min(1, float(o.get('y') or 0)))]
                t1 = clampt(o['t1']) if o.get('t1') is not None else None
                if t1:
                    _hold_edges(A, ['gaze'], t0, t1, dur)
                _k(A, 'gaze', t0 + 0.1, g)
                if t1:
                    _k(A, 'gaze', t1, g)
                done.append(('gaze', g, ''))
            elif k == 'ears' and ear_parts(pp):
                t0 = clampt(o.get('t0'), 0); t1 = clampt(o['t1']) if o.get('t1') is not None else None
                v = {'back': -1.0, 'flat': -1.0, 'down': -0.8, 'up': 1.0, 'alert': 1.0, 'rest': 0.0, 'neutral': 0.0}.get(str(o.get('pose') or ''), None)
                if o.get('pose') == 'twitch':
                    for n in ear_parts(pp):
                        tr = 'rot:' + n
                        d0 = value(A['tracks'].get(tr) or [], t0, 0.0) or 0.0
                        _k(A, tr, t0, d0); _k(A, tr, t0 + 0.08, d0 + 8); _k(A, tr, t0 + 0.18, d0 - 3); _k(A, tr, t0 + 0.3, d0)
                    done.append(('ears', 'twitch', ''))
                elif v is not None:
                    ears(A, pp, v, t0, t1, twitch=False)
                    done.append(('ears', o.get('pose'), ''))
                else:
                    skip.append(('ears', o.get('pose'), ''))
            elif k == 'jaw' and jaw_on(pp):
                t0 = clampt(o.get('t0'), 0); t1 = clampt(o['t1']) if o.get('t1') is not None else None
                v = max(0.0, min(1.0, float(o.get('open') if o.get('open') is not None else 0.6)))
                tr = 'jaw'
                if t1 is not None:
                    _hold_edges(A, [tr], t0, t1, dur)
                    _k(A, tr, min(t1, t0 + 0.15), v); _k(A, tr, max(t0, t1 - 0.1), v)
                else:
                    _clear(A, tr, t0, dur); _k(A, tr, t0, value(A['tracks'].get(tr) or [], t0, 0.0) or 0.0); _k(A, tr, min(dur, t0 + 0.15), v)
                done.append(('jaw', v, ''))
            elif k == 'reach':
                tr = reach(A, pp, o.get('side') or 'auto', o.get('target') or 'forward', clampt(o.get('t0'), 0.3),
                           clampt(o['t1']) if o.get('t1') is not None else None, float(o.get('amp') or 1.0))
                (done if tr else skip).append(('reach', str(o.get('target'))[:30], tr))
            elif k == 'motion':
                tr = use_motion(A, pp, str(o.get('name') or ''), clampt(o.get('t0'), 0.0), float(o.get('speed') or 1.0))
                (done if tr else skip).append(('motion', o.get('name'), tr))
            elif k == 'save_motion':
                ok = save_motion(str(o.get('name') or ''), A, pp, clampt(o.get('t0'), 0.0), clampt(o['t1']) if o.get('t1') is not None else dur)
                (done if ok else skip).append(('save_motion', o.get('name'), ''))
            elif k == 'clear':
                for tr in o.get('tracks') or []:
                    if tr in A['tracks']:
                        _clear(A, tr, clampt(o.get('t0'), 0), clampt(o.get('t1'), dur))
                done.append(('clear', o.get('tracks'), ''))
            else:
                skip.append((k, o.get('name') or o.get('text') or '', ''))
        except Exception as e:
            skip.append((o.get('op'), str(e)[:80], ''))
    return done, skip


def describe_fa(done, skip):
    out = []
    for k, a, b in done:
        if k == 'preset':
            out.append(PRESET_FA.get(a, a))
        elif k == 'emotion':
            out.append('حالت چهره: ' + _dir_mod().EMO_FA.get(a, a))
        elif k == 'face':
            out.append('%s → %s' % ({'face:mouth': 'دهان', 'eyes': 'چشم‌ها', 'brows': 'ابروها'}.get(a, a), b))
        elif k == 'key':
            out.append('%s %d درجه' % (a[4:], b))
        elif k == 'gaze':
            out.append('جهت نگاه')
        elif k == 'clear':
            out.append('حذف حرکت')
        elif k == 'reach':
            out.append('دراز کردن دست (%s)' % {'up': 'بالا', 'high': 'بالا جلو', 'forward': 'جلو', 'out': 'کنار', 'down': 'پایین', 'camera': 'به سمت دوربین'}.get(a, a))
        elif k == 'ears':
            out.append('گوش‌ها: ' + {'back': 'عقب', 'flat': 'خوابیده', 'up': 'تیز و بالا', 'rest': 'عادی', 'twitch': 'تکان کوچک'}.get(a, str(a)))
        elif k == 'jaw':
            out.append('فک باز (%d٪)' % int(float(a) * 100))
        elif k == 'motion':
            out.append('حرکت من: ' + str(a))
        elif k == 'save_motion':
            out.append('ذخیره شد در «حرکت‌های من»: ' + str(a))
    txt = '، '.join(out)
    if skip:
        txt += (' · ' if txt else '') + 'نفهمیدم: ' + '، '.join(str(s[1])[:40] for s in skip)
    return txt


def edit(pp, A, text, ask=None):
    """-> (new anim, summary_fa, how). Short clear requests: rules (instant). The rest: the AI, rules as the fallback."""
    B = copy.deepcopy(A)
    ops = parse(text, pp, B)
    known = [o for o in ops if o['op'] != 'unknown']
    how = 'rules'
    summary = ''
    if ask is not None and (not known or len(ops) != len(known) or len(text.split()) > 9) and not any(o['op'] == 'save_motion' for o in ops):
        try:
            aops, summary = ai_ops(text, pp, B, ask)
            if aops:
                ops, how = aops, 'ai'
        except Exception:
            pass
    done, skip = apply_ops(B, pp, ops if how == 'ai' else known + [o for o in ops if o['op'] == 'unknown'])
    if not done:
        return A, describe_fa(done, skip) or 'چیزی تغییر نکرد', how
    B['user'] = True
    B.setdefault('log', []).append({'t': time.time(), 'text': text[:300], 'how': how})
    return B, (summary if how == 'ai' and summary else describe_fa(done, skip)), how


# ================================================================ history
def _hist_p(d):
    return os.path.join(d, 'anim_hist.json')


def save_anim(d, A, push_old=True):
    p = os.path.join(d, 'anim.json')
    if push_old and os.path.isfile(p):
        try:
            h = json.load(open(_hist_p(d), encoding='utf-8'))
        except Exception:
            h = {'undo': [], 'redo': []}
        h['undo'] = (h.get('undo') or [])[-29:] + [json.load(open(p, encoding='utf-8'))]
        h['redo'] = []
        json.dump(h, open(_hist_p(d), 'w', encoding='utf-8'))
    json.dump(A, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    return A


def load_anim(d):
    try:
        return json.load(open(os.path.join(d, 'anim.json'), encoding='utf-8'))
    except Exception:
        return None


def undo(d, redo=False):
    try:
        h = json.load(open(_hist_p(d), encoding='utf-8'))
    except Exception:
        return None
    src, dst = ('redo', 'undo') if redo else ('undo', 'redo')
    if not h.get(src):
        return None
    cur = load_anim(d)
    A = h[src].pop()
    if cur:
        h.setdefault(dst, []).append(cur)
    json.dump(h, open(_hist_p(d), 'w', encoding='utf-8'))
    json.dump(A, open(os.path.join(d, 'anim.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    return A


def hist_n(d):
    try:
        h = json.load(open(_hist_p(d), encoding='utf-8'))
        return len(h.get('undo') or []), len(h.get('redo') or [])
    except Exception:
        return 0, 0


# ================================================================ lip sync
def visemes(env, fps, words=None, t0=0.0):
    """voice envelope (per frame, 0..1) + word timings -> mouth shape per frame (Rhubarb letters)"""
    out = []
    W = []
    ws = sorted((w for w in (words or []) if isinstance(w, dict) and w.get('t') is not None), key=lambda w: float(w['t']))
    for j, w in enumerate(ws):                           # words with or without an end time (caption words carry only the start)
        st = float(w['t'])
        en = w.get('e', w.get('end'))
        if en is None:
            nx = float(ws[j + 1]['t']) if j + 1 < len(ws) else st + 0.45
            en = min(nx, st + 0.12 + 0.07 * len(str(w.get('text') or w.get('w') or '')))
        W.append((st - t0, float(en) - t0, str(w.get('text') or w.get('w') or '').lower()))
    for i, a in enumerate(env):
        t = i / float(fps)
        w = next((x for x in W if x[0] - 0.03 <= t <= x[1]), None)
        if a < 0.1:
            out.append('X'); continue
        txt = w[2] if w else ''
        first = w is not None and t - w[0] < 0.07
        if first and re.match(r'[mbp]', txt):
            out.append('A'); continue
        if first and re.match(r'[fv]', txt):
            out.append('G'); continue
        if first and re.match(r'l', txt):
            out.append('H'); continue
        if re.search(r'oo|ou|w|u', txt) and a < 0.55:
            out.append('F' if a < 0.3 else 'E'); continue
        if re.search(r'o', txt) and a >= 0.3:
            out.append('E'); continue
        out.append('B' if a < 0.25 else 'C' if a < 0.5 else 'D')
    # no single-frame flicker
    for i in range(1, len(out) - 1):
        if out[i - 1] == out[i + 1] != out[i]:
            out[i] = out[i - 1]
    return out


# ================================================================ rendering
def _M(tx=0.0, ty=0.0, deg=0.0, sx=1.0, sy=1.0):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c * sx, -s * sy, tx], [s * sx, c * sy, ty], [0, 0, 1.0]])


def world(pp, pose):
    """part name -> 3x3 matrix (character space -> character space, posed)"""
    Wd = {}
    byn = {p['name']: p for p in pp['parts']}
    rs = pose.get('scale:root') or [1.0, 1.0]
    rp = pose.get('pos:root') or [0.0, 0.0]
    W, H = pp['size']
    feet = (W / 2.0, H)
    root_m = _M(rp[0], rp[1]) @ _M(feet[0], feet[1]) @ _M(sx=rs[0], sy=rs[1]) @ _M(-feet[0], -feet[1])

    def get(n):
        if n in Wd:
            return Wd[n]
        p = byn[n]
        par = get(p['parent']) if p.get('parent') in byn else root_m
        px, py = p['pivot']
        r = float(pose.get('rot:' + n) or 0.0)
        lo, hi = p.get('limit') or (-180, 180)
        r = max(lo, min(hi, r))
        tr = pose.get('pos:' + n) or [0.0, 0.0]
        Wd[n] = par @ _M(px + tr[0], py + tr[1]) @ _M(deg=r) @ _M(-px, -py)
        return Wd[n]
    for n in byn:
        get(n)
    return Wd


class Renderer:
    """keeps the part pictures and the kit pictures in memory"""
    def __init__(self, pp):
        self.pp = pp
        d = pp['dir_path']
        self.parts = {p['name']: Image.open(os.path.join(d, p['file'])).convert('RGBA') for p in pp['parts']}
        self.kit = {}
        self.mouth, self.mpart, self._mimg = None, None, {}
        if jaw_on(pp):
            try:
                _, self.mouth = MR.load(d)
                self.mpart = (pp.get('mouth') or {}).get('part') or 'Head'
            except Exception as e:
                print('puppet mouth load:', repr(e)); self.mouth = None

    def head_img(self, pose):
        """the head with its mouth as the pose wants it (open / smile / snarl / gill)"""
        mp = mouth_pose(pose)
        arr = self.mouth.at(*mp)
        k = id(arr)
        if k not in self._mimg:
            if len(self._mimg) > 80:
                self._mimg.clear()
            self._mimg[k] = (arr, Image.fromarray(arr))
        return self._mimg[k][1]

    def kimg(self, view, part_, state, layer=''):
        k = (view, part_, state, layer)
        if k not in self.kit:
            f = FK.part_file(self.pp['face']['kit'], view, part_, state, layer)
            self.kit[k] = Image.open(f).convert('RGBA') if os.path.isfile(f) else None
        return self.kit[k]

    def eye(self, view, side, state, pupil, gaze):
        fill = self.kimg(view, 'eye_' + side, state, 'fill')
        if fill is None:
            return self.kimg(view, 'eye_' + side, state)
        line = self.kimg(view, 'eye_' + side, state, 'line')
        im = fill.copy()
        pu = self.kimg(view, 'pupil_' + side, pupil or 'normal')
        if pu is not None:
            kit = FK.U
            sq = 1.0
            try:
                sq = float(json.load(open(os.path.join(self.pp['face']['kit'], 'kit.json')))['views'][view]['sq'][side] or 1)
            except Exception:
                pass
            rx = getattr(self, '_rx', None)
            if rx is None:
                try:
                    self._rx = rx = json.load(open(os.path.join(self.pp['face']['kit'], 'kit.json')))['eye_rx']
                except Exception:
                    self._rx = rx = 0.7
            cx = im.width / 2.0 + gaze[0] * rx * 0.5 * kit * sq
            cy = im.height / 2.0 + gaze[1] * 0.42 * kit
            layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
            layer.paste(pu, (int(round(cx - pu.width / 2.0)), int(round(cy - pu.height / 2.0))), pu)
            la = np.asarray(layer).copy()
            la[..., 3] = (la[..., 3].astype(np.uint16) * np.asarray(fill)[..., 3] // 255).astype(np.uint8)
            im.alpha_composite(Image.fromarray(la))
        if line is not None:
            im.alpha_composite(line)
        return im

    def draw(self, canvas, img, M):
        """affine-paste img (its own pixel space) with matrix M (img px -> canvas px) onto the RGBA canvas"""
        w, h = img.size
        C = M @ np.array([[0, w, 0, w], [0, 0, h, h], [1, 1, 1, 1.0]])
        x0, y0 = int(math.floor(C[0].min())), int(math.floor(C[1].min()))
        x1, y1 = int(math.ceil(C[0].max())), int(math.ceil(C[1].max()))
        X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(canvas.width, x1), min(canvas.height, y1)
        if X1 <= X0 or Y1 <= Y0:
            return
        inv = np.linalg.inv(M) @ _M(X0, Y0)
        reg = img.transform((X1 - X0, Y1 - Y0), Image.AFFINE, tuple(inv[0]) + tuple(inv[1]), resample=Image.BICUBIC)
        canvas.alpha_composite(reg, (X0, Y0))

    def frame(self, canvas, pose, F):
        """draw the posed puppet onto canvas; F = character space -> canvas matrix"""
        pp = self.pp
        Wd = world(pp, pose)
        host = pp['face'].get('host') if pp['face'].get('on') else None
        for p in pp['parts']:
            img = self.head_img(pose) if self.mouth is not None and p['name'] == self.mpart else self.parts[p['name']]
            self.draw(canvas, img, F @ Wd[p['name']] @ _M(p['x'], p['y']))
            if p['name'] == host:
                self.face(canvas, pose, F @ Wd[host])

    def face(self, canvas, pose, M):
        pp = self.pp
        fc = pp['face']
        view = fc['view']
        turn = float(pose.get('turn') or 0.0)
        hp = part(pp, fc['host'])
        shift = turn * (hp['w'] if hp else 100) * 0.16
        g = pose.get('gaze') or [0, 0]
        for slot in ('brow_L', 'brow_R', 'eye_L', 'eye_R', 'mouth'):
            S = fc['slots'].get(slot)
            if not S:
                continue
            st = pose.get('face:' + slot)
            if not st:
                continue
            if slot.startswith('eye'):
                img = self.eye(view, slot[-1], st, pose.get('face:pupil'), g)
                dy = 0.0
            elif slot.startswith('brow'):
                img = self.kimg(view, slot, st)
                dy = FK.BROWS.get(st, (None, 0.0))[1] * S['h']
            else:
                img = self.kimg(view, 'mouth', st)
                dy = 0.0
            if img is None:
                continue
            k = S['k']
            far = (turn < 0 and slot.endswith('_R')) or (turn > 0 and slot.endswith('_L'))
            sx = k * (1 - abs(turn) * (0.28 if far else 0.08))
            Mm = M @ _M(S['cx'] + shift * (0.8 if far else 1.0), S['cy'] + dy) @ _M(sx=sx, sy=k) @ _M(-img.width / 2.0, -img.height / 2.0)
            self.draw(canvas, img, Mm)


def placement(pp, frame_wh, d=None):
    """character space -> frame matrix. 'cover' (default): the subject picture IS the frame (already placed by the compositor),
    scaled to cover the output like the plate; 'direct': placed by the direction (distance, side)"""
    W, H = pp['size']
    ox, oy = pp.get('offset') or [0, 0]
    sw, sh = pp.get('src_size') or [W, H]
    if pp.get('place', 'cover') == 'cover':
        FW, FH = frame_wh
        k = max(FW / float(sw), FH / float(sh))
        return _M((FW - sw * k) / 2.0, (FH - sh * k) / 2.0) @ _M(sx=k, sy=k) @ _M(ox, oy)
    D = _dir_mod()
    d = d or pp.get('dir') or {}
    al = np.asarray(Image.open(os.path.join(pp['dir_path'], 'char.png')))[..., 3]
    bx0, by0, bx1, by1 = BP.bbox(al, 40)
    dist = d.get('dist') or pp.get('dist') or 'MS'
    if pp.get('sheet_pose') and dist in {'ECU', 'CU', 'MCU', 'MS', 'MLS'}:
        height = by1 - by0
        fraction = {'ECU': .18, 'CU': .29, 'MCU': .43, 'MS': .61, 'MLS': .84}[dist]
        if dist == 'ECU':
            by0 += round(.07 * height)
        by1 = by0 + max(1, round(height * fraction))
        head = part(pp, 'Head')
        if head and dist in {'ECU', 'CU', 'MCU'}:
            bx0 = min(max(bx0, head['x']), bx1 - 1)
            bx1 = max(bx0 + 1, min(bx1, head['x'] + head['w']))
    sc, x, y = D.place({'dist': dist, 'pos': d.get('pos') or 'center', 'angle': d.get('angle')},
                       (bx0, by0, bx1, by1), frame_wh)
    return _M(x, y) @ _M(sx=sc, sy=sc)


def _headroom(pp):
    """how far (character pixels) the head can rise before it leaves the frame (a jump never cuts the head off)"""
    W, H = pp['size']
    try:
        al = np.asarray(Image.open(os.path.join(pp['dir_path'], 'char.png')))[..., 3]
        top = BP.bbox(al, 40)[1]
        sw, sh = pp.get('src_size') or [W, H]
        best = None
        for fw in ((int(sw), int(sh)), (1080, 1920)):  # the source frame and the Shorts frame (cover crops a little)
            F = placement(pp, fw)
            y = float((F @ np.array([W / 2.0, top, 1.0]))[1])
            k = math.hypot(F[0][0], F[1][0]) or 1.0
            best = y / k if best is None else min(best, y / k)
        return max(0.0, best)
    except Exception:
        return H * 0.16


def render_still(pp, pose, frame_wh, plate=None, F=None):
    R = Renderer(pp)
    W, H = frame_wh
    can = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    R.frame(can, pose, F if F is not None else placement(pp, frame_wh))
    if plate is not None:
        bg = plate.convert('RGBA').resize((W, H))
        bg.alpha_composite(can)
        return bg
    return can


def render(pp, A, out, plate='', W=1080, H=1920, fps=30, N=None, t0=0.0, voice='', words=None, talk=False, q='final', crop=None, progress=None):
    """the shot clip: plate (loop video or still) + the puppet with its keyframes (+ lip sync from the voice)"""
    import rig as R
    N = int(N or max(1, round(A['dur'] * fps)))
    Rr = Renderer(pp)
    F = placement(pp, (W, H))
    crop = crop or {}
    cz, cfx, cfy = float(crop.get('zoom', 1.0)), float(crop.get('fx', .5)), float(crop.get('fy', .5))
    rd = R.Reader(plate, W, H, fps, start=t0 % max(0.1, R.probe_dur(plate) or 8), zoom=cz, fx=cfx, fy=cfy) \
        if plate and plate.lower().endswith(('.mp4', '.mov', '.webm', '.m4v')) and os.path.isfile(plate) else None
    still = None
    if rd is None:
        if plate and os.path.isfile(plate):
            im, _, px, py = R.cover(Image.open(plate).convert('RGB'), W, H, cz, cfx, cfy)
            still = im.crop((-px, -py, -px + W, -py + H)).convert('RGBA')
        else:
            still = Image.new('RGBA', (W, H), (40, 40, 40, 255))
    vis = None
    if talk and A.get('auto_talk', True) and talks(pp):
        env = R.voice_env(voice, fps)
        if env is not None:
            a, b = int(t0 * fps), int(t0 * fps) + N
            seg = env[a:b] if a < len(env) else np.zeros(0)
            vis = visemes(seg, fps, words, t0) if len(seg) else None
    wr = R.Writer(out, W, H, fps, q)
    try:
        for i in range(N):
            t = i / float(fps)
            pose = sample(A, min(t, A['dur']))
            if vis is not None and i < len(vis) and vis[i] != 'X':
                pose['face:mouth'] = FK.VISEME_OF[vis[i]]
            bg = Image.fromarray(rd.get()).convert('RGBA') if rd is not None else still.copy()
            Rr.frame(bg, pose, F)
            wr.put(np.asarray(bg)[..., :3])
            if progress and i % 15 == 0:
                progress(i, N)
    finally:
        if rd is not None:
            rd.close()
    return wr.close()


# ================================================================ After Effects
def ae_data(pp, A, W, H, t_off=0.0, jsx='', lips=None):
    """everything the AE builder needs: parts (file, anchor = joint, parent, z, rotation keys), face slots (state sequences + keys)"""
    F = placement(pp, (W, H))
    sc = float(F[0, 0])
    d = pp['dir_path']
    parts = []
    for p in pp['parts']:
        px, py = p['pivot']
        cp = F @ np.array([px, py, 1.0])
        keys = [[round(k[0], 3), round(float(k[1]), 2)] for k in A['tracks'].get('rot:' + p['name']) or [] if _num(k[1])]
        pos = [[round(k[0], 3), [round(k[1][0] * sc, 2), round(k[1][1] * sc, 2)]] for k in A['tracks'].get('pos:' + p['name']) or [] if isinstance(k[1], list)]
        parts.append({'name': p['name'], 'file': os.path.join(d, p['file']), 'anchor': [round(px - p['x'], 2), round(py - p['y'], 2)],
                      'pos': [round(cp[0], 2), round(cp[1], 2)], 'scale': round(sc * 100, 3), 'parent': p.get('parent'), 'z': p['z'],
                      'rot': keys, 'move': pos, 'limit': p['limit']})
    root = {'pos': [[round(k[0], 3), [round(k[1][0] * sc, 2), round(k[1][1] * sc, 2)]] for k in A['tracks'].get('pos:root') or [] if isinstance(k[1], list)],
            'scale': [[round(k[0], 3), [round(k[1][0] * 100, 2), round(k[1][1] * 100, 2)]] for k in A['tracks'].get('scale:root') or [] if isinstance(k[1], list)],
            'feet': [round(float((F @ np.array([pp['size'][0] / 2.0, pp['size'][1], 1]))[0]), 2), round(float((F @ np.array([pp['size'][0] / 2.0, pp['size'][1], 1]))[1]), 2)]}
    face = []
    fc = pp['face']
    if fc.get('on'):
        kd, view = fc['kit'], fc['view']
        for slot in ('brow_L', 'brow_R', 'eye_L', 'eye_R', 'mouth'):
            S = fc['slots'].get(slot)
            if not S:
                continue
            keys = [k for k in A['tracks'].get('face:' + slot) or []]
            states = []
            for k in keys:
                if k[1] not in states:
                    states.append(k[1])
            if slot == 'mouth':
                states += [v for v in FK.VISEME_OF.values() if v not in states]
            pdir = slot if not slot.startswith('eye') else slot
            seq = []
            for stt in states:
                if slot.startswith('eye'):
                    fl = FK.part_file(kd, view, pdir, stt, 'fill')
                    seq.append({'state': stt, 'fill': fl if os.path.isfile(fl) else '', 'line': FK.part_file(kd, view, pdir, stt, 'line') if os.path.isfile(fl) else FK.part_file(kd, view, pdir, stt),
                                'white': os.path.isfile(fl)})
                else:
                    seq.append({'state': stt, 'file': FK.part_file(kd, view, pdir, stt)})
            c = F @ np.array([S['cx'], S['cy'], 1.0])
            bro = [[round(k[0], 3), round(FK.BROWS.get(k[1], (None, 0))[1] * S['h'] * sc, 2)] for k in keys] if slot.startswith('brow') else []
            face.append({'slot': slot, 'seq': seq, 'keys': [[round(k[0], 3), states.index(k[1])] for k in keys], 'pos': [round(c[0], 2), round(c[1], 2)],
                         'scale': round(S['k'] * sc * 100, 3), 'raise': bro, 'host': fc['host']})
        pk = A['tracks'].get('gaze') or []
        pupil = {'states': {s: FK.part_file(kd, view, 'pupil_L', s) for s in FK.PUPILS}, 'files_R': {s: FK.part_file(kd, view, 'pupil_R', s) for s in FK.PUPILS},
                 'gaze': [[round(k[0], 3), [round(k[1][0], 2), round(k[1][1], 2)]] for k in pk if isinstance(k[1], list)],
                 'travel': [round(0.35 * FK.U, 2), round(0.42 * FK.U, 2)], 'size': [[round(k[0], 3), k[1]] for k in A['tracks'].get('face:pupil') or []]}
        face_turn = [[round(k[0], 3), round(float(k[1]), 3)] for k in A['tracks'].get('turn') or [] if _num(k[1])]
    else:
        pupil, face_turn = None, []
    return {'v': 1, 'name': os.path.basename(os.path.dirname(d.rstrip('/\\'))) or 'puppet', 'parts': parts, 'root': root, 'face': face, 'pupil': pupil,
            'turn': face_turn, 'dur': A['dur'], 'fps': A.get('fps', 30), 'plan': pp['plan'], 'view': pp.get('view'), 't_off': t_off, 'jsx': jsx,
            'visemes': FK.VISEME_OF, 'layers': ae_layers(pp, A, W, H, lips)}


def _key_times(A, tracks, extra=()):
    T = {0.0, round(float(A['dur']), 3)}
    for tr in tracks:
        for k in A['tracks'].get(tr) or []:
            T.add(round(float(k[0]), 3))
    T.update(round(float(t), 3) for t in extra)
    return sorted(t for t in T if 0 <= t <= A['dur'] + 1e-6)


def _kit_meta(kd):
    try:
        return json.load(open(os.path.join(kd, 'kit.json'), encoding='utf-8'))
    except Exception:
        return {}


def _ae_jaw(pp, A, lips=None):
    """the head with its moving mouth for After Effects: a short picture sequence (open levels + smile / frown / snarl), switched by
    time remap - the exact pixels of the preview. -> {'frames': [{'state', 'file'}], 'idx_k': [[t, i]], 'hinge'} or None"""
    d = pp['dir_path']
    try:
        res, h = MR.load(d)
    except Exception:
        return None
    if h is None:
        return None
    sd = os.path.join(d, '_mouth', 'ae')
    os.makedirs(sd, exist_ok=True)
    N = MR.AE_LEVELS
    spec = [('open_%02d' % i, i / float(N - 1), 0.0, 0.0) for i in range(N)] + [('smile', 0.0, 0.8, 0.0), ('frown', 0.0, -0.8, 0.0), ('snarl', 0.15, 0.0, 1.0)]
    frames = []
    for nm, o, sm, sn in spec:
        f = os.path.join(sd, nm + '.png')
        if not os.path.isfile(f) or os.path.getmtime(f) < os.path.getmtime(os.path.join(d, '_mouth', 'mouth.json')):
            Image.fromarray(h.at(o, sm, sn)).save(f, optimize=True)
        frames.append({'state': nm, 'file': f})
    tk = A['tracks']
    lips = [[round(float(t), 3), str(v)] for t, v in (lips or [])]
    T = _key_times(A, ('face:mouth', 'jaw', 'snarl'), [t for t, _ in lips])
    idx, last = [], None
    for t in T:
        st = value(tk.get('face:mouth'), t)
        cur = None
        for lt, lv in lips:
            if lt <= t + 1e-6:
                cur = lv
            else:
                break
        if cur and cur != 'X':
            st = FK.VISEME_OF.get(cur, st)
        o, sm, sn, _ = mouth_pose({'face:mouth': st, 'jaw': value(tk.get('jaw'), t), 'snarl': value(tk.get('snarl'), t)})
        if sn > 0.3:
            i = N + 2
        elif abs(sm) > 0.3 and o < 0.12:
            i = N if sm > 0 else N + 1
        else:
            i = int(round(o * (N - 1)))
        if i != last:
            idx.append([t, i]); last = i
    rig = res.get('rig') or {}
    return {'frames': frames, 'idx_k': idx or [[0.0, 0]], 'hinge': rig.get('hinge'), 'mode': rig.get('mode')}


def ae_layers(pp, A, W, H, lips=None):
    """1.5: the puppet baked for After Effects layer by layer - parented parts (anchor = joint, rotation keys = the same keys as the
    preview), face slots as state-switching precomps (time remap, hold keys), pupils masked by the eye white, lip sync merged in.
    Positions are in the parent's space: a root null at the feet (comp px), top parts relative to it, child parts in their parent's pixels."""
    F = placement(pp, (W, H))
    sc = float(F[0, 0])
    d = pp['dir_path']
    Wc, Hc = pp['size']
    byn = {p['name']: p for p in pp['parts']}
    feet = F @ np.array([Wc / 2.0, Hc, 1.0])
    fx, fy = float(feet[0]), float(feet[1])
    rt = _key_times(A, ('pos:root', 'scale:root'))
    root = {'pos': [round(fx, 2), round(fy, 2)],
            'pos_k': [[t, [round(fx + (value(A['tracks'].get('pos:root'), t, [0, 0]) or [0, 0])[0] * sc, 2),
                           round(fy + (value(A['tracks'].get('pos:root'), t, [0, 0]) or [0, 0])[1] * sc, 2)]] for t in rt] if A['tracks'].get('pos:root') else [],
            'scale_k': [[t, [round((value(A['tracks'].get('scale:root'), t, [1, 1]) or [1, 1])[0] * 100, 2),
                             round((value(A['tracks'].get('scale:root'), t, [1, 1]) or [1, 1])[1] * 100, 2)]] for t in rt] if A['tracks'].get('scale:root') else []}
    parts = []
    for p in sorted(pp['parts'], key=lambda q: q['z']):
        px, py = p['pivot']
        top = p.get('parent') not in byn
        if top:
            c = F @ np.array([px, py, 1.0])
            base, k = [float(c[0]) - fx, float(c[1]) - fy], sc
        else:
            par = byn[p['parent']]
            base, k = [px - par['x'], py - par['y']], 1.0
        lo, hi = p.get('limit') or (-180, 180)
        rk = [[round(float(q[0]), 3), round(max(lo, min(hi, float(q[1]))), 2), q[2] if len(q) > 2 else 'ease']
              for q in A['tracks'].get('rot:' + p['name']) or [] if _num(q[1])]
        mk = [[round(float(q[0]), 3), [round(base[0] + q[1][0] * k, 2), round(base[1] + q[1][1] * k, 2)], q[2] if len(q) > 2 else 'ease']
              for q in A['tracks'].get('pos:' + p['name']) or [] if isinstance(q[1], list)]
        parts.append({'name': p['name'], 'file': os.path.join(d, p['file']), 'parent': '' if top else p['parent'], 'z': p['z'],
                      'anchor': [round(px - p['x'], 2), round(py - p['y'], 2)], 'pos': [round(base[0], 2), round(base[1], 2)],
                      'scale': round(k * 100, 4), 'rot_k': rk, 'pos_k': mk, 'kind': p.get('kind', ''), 'limit': [lo, hi]})
        if jaw_on(pp) and p['name'] == ((pp.get('mouth') or {}).get('part') or 'Head'):
            sq = _ae_jaw(pp, A, lips)
            if sq:
                parts[-1]['seq'] = sq
    out = {'v': 2, 'w': W, 'h': H, 'fps': A.get('fps', 30), 'dur': A['dur'], 'plan': pp['plan'], 'view': pp.get('view'), 'root': root,
           'parts': parts, 'face': None}
    fc = pp['face']
    if not fc.get('on') or fc.get('host') not in byn:
        return out
    kd, view, host = fc['kit'], fc['view'], byn[fc['host']]
    meta = _kit_meta(kd)
    rx = float(meta.get('eye_rx') or 0.7)
    sqv = ((meta.get('views') or {}).get(view) or {}).get('sq') or {}
    hx, hy = host['x'], host['y']
    tk = A['tracks']
    lips = [[round(float(t), 3), str(v)] for t, v in (lips or [])]
    slots = []
    for slot in ('brow_L', 'brow_R', 'eye_L', 'eye_R', 'mouth'):
        S = fc['slots'].get(slot)
        if not S or not tk.get('face:' + slot):
            continue
        kind = slot.split('_')[0]
        T = _key_times(A, ('face:' + slot, 'turn'), [t for t, _ in lips] if slot == 'mouth' else ())

        def st_at(t, slot=slot):
            v = value(tk.get('face:' + slot), t)
            if slot == 'mouth' and lips:
                cur = None
                for lt, lv in lips:
                    if lt <= t + 1e-6:
                        cur = lv
                    else:
                        break
                if cur and cur != 'X':
                    v = FK.VISEME_OF.get(cur, v)
            return v
        states = []
        seq = [(t, st_at(t)) for t in T]
        for _, v in seq:
            if v and v not in states:
                states.append(v)
        if slot == 'mouth':
            states += [v for v in FK.VISEME_OF.values() if v not in states]     # every lip-sync shape is ready in AE
        fr = []
        for v in states:
            if kind == 'eye':
                fl = FK.part_file(kd, view, slot, v, 'fill')
                has = os.path.isfile(fl)
                fr.append({'state': v, 'fill': fl if has else '', 'line': FK.part_file(kd, view, slot, v, 'line') if has else FK.part_file(kd, view, slot, v)})
            else:
                fr.append({'state': v, 'file': FK.part_file(kd, view, slot, v)})
        idx, pos_k, sc_k = [], [], []
        last = None
        for t, v in seq:
            i = states.index(v) if v in states else 0
            if i != last:
                idx.append([t, i]); last = i
            turn = float(value(tk.get('turn'), t, 0.0) or 0.0)
            shift = turn * host['w'] * 0.16
            far = (turn < 0 and slot.endswith('_R')) or (turn > 0 and slot.endswith('_L'))
            dy = FK.BROWS.get(v, (None, 0.0))[1] * S['h'] if kind == 'brow' else 0.0
            pos_k.append([t, [round(S['cx'] + shift * (0.8 if far else 1.0) - hx, 2), round(S['cy'] + dy - hy, 2)]])
            sc_k.append([t, [round(S['k'] * (1 - abs(turn) * (0.28 if far else 0.08)) * 100, 3), round(S['k'] * 100, 3)]])
        slots.append({'slot': slot, 'kind': kind, 'frames': fr, 'idx_k': idx, 'pos_k': pos_k, 'scale_k': sc_k,
                      'pos': pos_k[0][1], 'scale': sc_k[0][1], 'hold_pos': kind == 'brow'})
    pupils = []
    for sd in ('L', 'R'):
        S = fc['slots'].get('eye_' + sd)
        if not S or not tk.get('face:eye_' + sd):
            continue
        T = _key_times(A, ('gaze', 'turn', 'face:pupil'))
        sizes = list(FK.PUPILS)
        idx, pos_k, sc_k, last = [], [], [], None
        sq = float(sqv.get(sd) or 1.0)
        for t in T:
            g = value(tk.get('gaze'), t, [0, 0]) or [0, 0]
            turn = float(value(tk.get('turn'), t, 0.0) or 0.0)
            far = (turn < 0 and sd == 'R') or (turn > 0 and sd == 'L')
            shift = turn * host['w'] * 0.16 * (0.8 if far else 1.0)
            sx = S['k'] * (1 - abs(turn) * (0.28 if far else 0.08))
            pos_k.append([t, [round(S['cx'] + shift + g[0] * rx * 0.5 * FK.U * sq * sx - hx, 2), round(S['cy'] + g[1] * 0.42 * FK.U * S['k'] - hy, 2)]])
            sc_k.append([t, [round(sx * 100, 3), round(S['k'] * 100, 3)]])
            pz = value(tk.get('face:pupil'), t, 'normal') or 'normal'
            i = sizes.index(pz) if pz in sizes else (sizes.index('normal') if 'normal' in sizes else 0)
            if i != last:
                idx.append([t, i]); last = i
        pupils.append({'side': sd, 'frames': [{'state': z, 'file': FK.part_file(kd, view, 'pupil_' + sd, z)} for z in sizes],
                       'idx_k': idx, 'pos_k': pos_k, 'scale_k': sc_k, 'pos': pos_k[0][1], 'scale': sc_k[0][1]})
    out['face'] = {'host': fc['host'], 'view': view, 'slots': slots, 'pupils': pupils}
    return out


def _duik_chains(layers):
    parts = {piece['name']: piece for piece in layers['parts']}
    parents = {piece['parent'] for piece in parts.values() if piece['parent']}
    limbs = []
    for name, piece in parts.items():
        if name in parents or piece.get('kind') not in ('limb', 'tip'):
            continue
        chain = []
        cursor = piece
        while cursor and cursor.get('kind') in ('limb', 'tip') and cursor['name'] not in chain:
            chain.append(cursor['name'])
            cursor = parts.get(cursor.get('parent'))
        if chain:
            limbs.append(chain)
    return limbs


def _export_duik(pp, animation, out_dir, width, height, builder, plate):
    import hashlib

    neutral = new_anim(animation['dur'], animation.get('fps', 30))
    for slot, state in base_face(pp, pp.get('dir') or {}).items():
        if 'face:' + slot in FACE_TRACKS:
            _k(neutral, 'face:' + slot, 0, state, 'hold')
    data = ae_data(pp, neutral, width, height)
    token = hashlib.sha256(os.path.abspath(out_dir).encode('utf-8')).hexdigest()[:16]
    data.update(plate=plate, w=width, h=height, duik_id='TrilomoDuik:' + token,
                name='Duik ' + data['name'])
    if not data['layers']['parts']:
        return
    chains = _duik_chains(data['layers'])
    if not chains:
        return
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'adobe', 'ae')
    with open(os.path.join(root, 'select_duik_limb.jsx'), encoding='utf-8') as source:
        selector = source.read()
    with open(os.path.join(out_dir, 'build_duik_setup.jsx'), 'w', encoding='utf-8') as output:
        output.write(builder + '\nTrilomoPuppet.standalone(' + json.dumps(data, ensure_ascii=True) + ');\n')
    payload = {'id': data['duik_id'], 'chains': chains}
    with open(os.path.join(out_dir, 'select_duik_limb.jsx'), 'w', encoding='utf-8') as output:
        output.write(selector + '\nTrilomoDuikSelect(' + json.dumps(payload, ensure_ascii=True) + ');\n')


def export(pp, A, out_dir, W, H, jsx_src, plate=''):
    """standalone files for After Effects / Photoshop: rig.json (+ the parts and the kit it points to), build_in_ae.jsx, puppet.psd"""
    os.makedirs(out_dir, exist_ok=True)
    data = ae_data(pp, A, W, H)
    data['plate'] = plate or ''
    data['w'], data['h'] = W, H
    json.dump(data, open(os.path.join(out_dir, 'rig.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    js = jsx_src + '\n\n// ---- this shot ----\nTrilomoPuppet.standalone(' + json.dumps(data, ensure_ascii=False) + ');\n'
    with open(os.path.join(out_dir, 'build_in_ae.jsx'), 'w', encoding='utf-8') as fh:
        fh.write(js)
    if jsx_src:
        _export_duik(pp, A, out_dir, W, H, jsx_src, plate)
    try:
        import psdw
        layers = []
        F = placement(pp, (W, H))
        Rr = Renderer(pp)
        pose0 = sample(A, 0)
        for p in pp['parts']:
            can = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            Rr.draw(can, Rr.parts[p['name']], F @ _M(p['x'], p['y']))
            layers.append((p['name'], can))
            if jaw_on(pp) and p['name'] == ((pp.get('mouth') or {}).get('part') or 'Head'):
                try:
                    _, mh = MR.load(pp['dir_path'])
                    if mh is not None:
                        bx = mh.box
                        extra = []
                        if mh.under is not None:
                            extra.append(('mouth: head under the jaw', Image.fromarray(mh.under.clip(0, 255).astype(np.uint8))))
                        if mh.jm is not None:
                            jaw = mh.img.copy(); jaw[..., 3] *= mh.jm
                            extra.append(('mouth: jaw (hinge %s)' % (pp['mouth'].get('rig', {}).get('hinge') or '-'), Image.fromarray(jaw.clip(0, 255).astype(np.uint8))))
                        extra.append(('mouth: open', Image.fromarray(mh.at(1.0))))
                        for nm, im in extra:
                            can3 = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                            Rr.draw(can3, im, F @ _M(bx[0], bx[1]))
                            layers.append((nm, can3))
                except Exception as e:
                    print('puppet psd mouth:', repr(e))
            if p['name'] == pp['face'].get('host'):
                can2 = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                Rr.face(can2, pose0, F)
                layers.append(('face (kit)', can2))
        bg = Image.open(plate).convert('RGBA').resize((W, H)) if plate and os.path.isfile(plate) and not plate.lower().endswith(('.mp4', '.mov')) else None
        psdw.write(os.path.join(out_dir, 'puppet.psd'), W, H, ([('background', bg)] if bg else []) + layers)
    except Exception as e:
        print('puppet psd:', repr(e))
    return out_dir
