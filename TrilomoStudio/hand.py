"""Trilomo Studio 1.3.6 - the Narrator's hand.

The Narrator is never seen, except for one hand (a man's hand, white shirt sleeve rolled up) that sometimes comes into the
frame to deal with Lumo: pushes him aside, picks him up, pats him once in a blue moon. The hand is a set of photo cut-outs
(assets/hand/*.png + hand.json); there is no animation to learn: every pose has a ready motion (slide in from the edge,
a small action, slide out).

Script syntax (one line, never spoken):   HAND: <pose> [- what happens]      e.g.  "HAND: pat - pats Lumo once, pulls back fast"

Used by: the native edit (cut.py plans the cues, native.py renders them with ffmpeg), After Effects (adobe.py passes keyframed
layers to the Trilomo bridge), Premiere (ready ProRes 4444 clips with alpha on their own video track), the voice / caption /
QA code (HAND lines are stage directions: strip_stage() removes them before anything is spoken, counted or aligned).
"""
import os, re, json, glob, math, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, 'assets', 'hand')
_CAT = None

# a stage direction line: "HAND: pat", "**HAND:** nudge", "(HAND) pinch", "[HAND: pat]"
STAGE_RE = re.compile(r'^\s*[\*_\[\(>#\-\u2022]*\s*(HAND|NARRATOR\s*HAND|NARRATOR\'S\s*HAND)\s*[\*_\]\)]*\s*(?::|\s[-\u2014]\s)\s*(.*?)\s*\]?\s*$', re.I)
ALIAS = {
    'pat': 'pat', 'pats': 'pat', 'patting': 'pat', 'pet': 'pat', 'pets': 'pat',
    'nudge': 'nudge', 'nudges': 'nudge', 'push': 'nudge', 'pushes': 'nudge', 'slide': 'nudge', 'slides': 'nudge', 'sweep': 'nudge',
    'pinch': 'pinch', 'pick': 'pinch', 'picks': 'pinch', 'carry': 'pinch', 'carries': 'pinch',
    'remove': 'pinch', 'removes': 'pinch', 'grab': 'pinch', 'grabs': 'pinch',
    # 1.5.11: the Narrator's edit gags - lift (carries him out) and shove (pushes him out)
    'lift': 'lift', 'lifts': 'lift',
    'shove': 'shove', 'shoves': 'shove', 'shoves_him': 'shove',
    'point': 'point', 'points': 'point', 'pointing': 'point',
    'stop': 'stop', 'palm': 'stop', 'halt': 'stop',
    'one_sec': 'one_sec', 'one-sec': 'one_sec', 'onesec': 'one_sec', 'finger': 'one_sec', 'wait': 'one_sec', 'moment': 'one_sec',
    'mug': 'mug', 'coffee': 'mug', 'sip': 'mug', 'sips': 'mug', 'tea': 'mug',
    'present': 'present', 'presents': 'present', 'offer': 'present', 'offers': 'present', 'gestures': 'present',
    'rest': 'rest', 'drum': 'rest', 'drums': 'rest', 'tap': 'rest', 'taps': 'rest',
    'thumbs_up': 'thumbs_up', 'thumbs-up': 'thumbs_up', 'thumb': 'thumbs_up', 'thumbs': 'thumbs_up',
    'shoo': 'shoo', 'shoos': 'shoo', 'wave_away': 'shoo', 'brush': 'shoo', 'brushes': 'shoo',
    'cover': 'cover', 'covers': 'cover', 'mute': 'cover', 'mutes': 'cover', 'smother': 'cover',
    'press': 'cover', 'presses': 'cover', 'silence': 'cover', 'silences': 'cover',
}
T_IN, T_OUT = 0.32, 0.28           # slide in / out (s)
HOOK_S = 3.0                       # never in the hook


def catalog(all_=False):
    """pose -> info (only poses whose picture exists, unless all_)"""
    global _CAT
    if _CAT is None:
        try:
            _CAT = json.load(open(os.path.join(DIR, 'hand.json'), encoding='utf-8'))['poses']
        except (OSError, ValueError, KeyError):
            _CAT = {}
    if all_:
        return dict(_CAT)
    return {k: v for k, v in _CAT.items() if os.path.isfile(os.path.join(DIR, v.get('file') or k + '.png'))}


def path_of(pose):
    v = catalog(True).get(pose) or {}
    return os.path.join(DIR, v.get('file') or pose + '.png')


def pose_of(text):
    """'pat - pats Lumo' / 'gently pushes him aside' -> 'pat' / 'nudge' (None if nothing fits)"""
    cat = catalog()
    t = (text or '').strip().lower()
    first = re.split(r'[\s:,.\-\u2014]+', t, 1)[0] if t else ''
    if first in cat:
        return first
    if first in ALIAS and ALIAS[first] in cat:
        return ALIAS[first]
    for w in re.findall(r"[a-z_\-]+", t):
        if w in cat:
            return w
        if w in ALIAS and ALIAS[w] in cat:
            return ALIAS[w]
    return None


def is_stage(line):
    return bool(STAGE_RE.match(line or ''))


def strip_stage(text):
    """remove HAND: lines (stage directions are never spoken, counted, captioned or aligned)"""
    if not text or 'hand' not in text.lower():
        return text or ''
    return '\n'.join(ln for ln in text.split('\n') if not STAGE_RE.match(ln))


_W = re.compile(r"[A-Za-z0-9']+")


def _spoken_words(line):
    s = re.sub(r'^\s*\(?[A-Za-z ]{2,20}\)?\s*:\s*', '', line)       # speaker label
    s = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', s)                      # [face=..] codes, (style) notes
    return len(_W.findall(s))


def parse(script):
    """-> [{'pose', 'note', 'wi', 'li', 'line', 'raw'}]; wi / li = spoken words / non-empty lines before the HAND line"""
    out, wi, li = [], 0, 0
    for ln in (script or '').splitlines():
        m = STAGE_RE.match(ln)
        if m:
            body = m.group(2).strip()
            pose = pose_of(body)
            note = re.sub(r'^[a-z_\-]+\s*(?:[-:\u2014]\s*)?', '', body, 1, flags=re.I).strip() if pose and body.lower().startswith(pose.split('_')[0]) else body
            out.append({'pose': pose, 'note': note, 'wi': wi, 'li': li, 'line': ln.strip(), 'raw': body})
            continue
        if ln.strip():
            wi += _spoken_words(ln)
            li += 1
    return out


def script_flags(pose, text):
    """1.3.6: a direction written in the HAND line -> (fh, fv) for that pose
    'HAND: stop - from the top' / 'HAND: pat (from below)' / 'HAND: point - from the other side' / 'HAND: mug, mirrored'"""
    c = catalog(True).get(pose) or {}
    edge, t = c.get('edge', 'right'), (text or '').lower()
    fh = fv = False
    if edge in ('top', 'bottom'):
        if re.search(r'\bfrom (the )?(top|above)\b|\bcomes? down\b', t):
            fv = edge == 'bottom'
        elif re.search(r'\bfrom (the )?(bottom|below|underneath)\b|\bcomes? up\b', t):
            fv = edge == 'top'
        elif re.search(r'\b(upside[- ]down|flipped vertically)\b', t):
            fv = True
        if re.search(r'\b(mirrored|flipped horizontally|left hand)\b', t):
            fh = True
    else:
        if re.search(r'\bfrom the other side\b|\bmirrored\b|\bflipped horizontally\b', t):
            fh = True
        if re.search(r'\b(upside[- ]down|palm up|flipped vertically)\b', t):
            fv = True
    return fh, fv


def cues(script, words, dur=0.0):
    """HAND lines + word timing -> [{'t', 'd', 'v', 'note', 'by'}]; words = [{'t','e',..}] in spoken order"""
    out = []
    if not words:
        return out
    end = dur or words[-1].get('e') or words[-1]['t']
    cat = catalog()
    for h in parse(script):
        if not h['pose']:
            continue
        i = h['wi']
        t = (words[i]['t'] - 0.25) if i < len(words) else (words[-1].get('e', words[-1]['t']) + 0.1)
        t = max(HOOK_S, t)
        d = float(cat[h['pose']].get('dur') or 1.8)
        if end:
            t = min(t, max(0.0, end - d))
        q = {'t': round(t, 2), 'd': round(d, 2), 'v': h['pose'], 'note': h['note'], 'by': 'script'}
        fh, fv = script_flags(h['pose'], h['raw'])
        if fh:
            q['fh'] = True
        if fv:
            q['fv'] = True
        out.append(q)
    return out


def check(script, fmt='short'):
    """QA of the HAND lines -> list of Persian problems (empty = fine)"""
    hs = parse(script)
    probs = []
    if not hs:
        return probs
    cat = catalog()
    unknown = [h['raw'] for h in hs if not h['pose']]
    if unknown:
        probs.append('حرکت دست ناشناخته: %s (مجاز: %s)' % ('، '.join(unknown[:3]), ', '.join(cat)))
    cap = 1 if fmt == 'short' else 4
    if len(hs) > cap:
        probs.append('دست راوی %d بار آمده؛ حداکثر %d بار در هر %s' % (len(hs), cap, 'Short' if fmt == 'short' else 'ویدیوی بلند'))
    if hs and hs[0]['wi'] < 7:
        probs.append('دست راوی در قلاب (۳ ثانیه‌ی اول) آمده؛ دست فقط بعد از قلاب و کنار حضور لومو')
    soft = [h for h in hs if h['pose'] and cat.get(h['pose'], {}).get('tone') == 'soft']
    if fmt == 'short' and len(soft) > 1:
        probs.append('بیش از یک حرکت مهربان (pat / present / thumbs_up) در یک Short؛ لحظه‌ی دل‌نازکی باید کمیاب بماند')
    return probs


# ------------------------------------------------------------------ layout + motion (one model, used by ffmpeg, AE and the clips)
CACHE = os.path.join(HERE, 'TrilomoData', 'cache', 'hand')     # rotated / scaled copies (trilomo.py points it at the real data dir)


def lumo_box(pos, scale, W, H):
    """where the native edit draws Lumo (same formulas as native.render; his frames are square) -> x0, y0, x1, y1"""
    w = W * (scale or 0.5)
    h = w
    x = {'br': W - w * 0.95, 'bl': -w * 0.05, 'tr': W - w * 0.95, 'tl': -w * 0.05, 'bottom': (W - w) / 2, 'center': (W - w) / 2}.get(pos, W - w * 0.95)
    y = {'tr': H * 0.06, 'tl': H * 0.06, 'center': (H - h) / 2}.get(pos, H - h * 0.98)
    return x, y, x + w, y + h


def _rot(p, c, nc, th):
    """point p of an image (centre c) after a visual counter-clockwise turn by th radians (PIL expand=True, new centre nc)"""
    dx, dy = p[0] - c[0], p[1] - c[1]
    return (nc[0] + dx * math.cos(th) + dy * math.sin(th), nc[1] - dx * math.sin(th) + dy * math.cos(th))


def _clear(x, y, w, h, ox, oy, W, H):
    """smallest distance along (ox, oy) that moves the box completely out of the frame"""
    ds = []
    if ox > 1e-6:
        ds.append((W - x) / ox)
    if ox < -1e-6:
        ds.append((x + w) / -ox)
    if oy > 1e-6:
        ds.append((H - y) / oy)
    if oy < -1e-6:
        ds.append((y + h) / -oy)
    ds = [v for v in ds if v > 0]
    return (min(ds) if ds else max(W, H)) + 12


def flags(q):
    """1.3.6: a cue's own mirrors -> (fh, fv)  (fh = mirror left/right, fv = mirror up/down)"""
    q = q or {}
    return bool(q.get('fh')), bool(q.get('fv'))


def lay_key(pose, fh=False, fv=False):
    """1.3.6: the key of one (pose, mirrors) layout in the UI: 'pat', 'pat|h', 'pat|v', 'pat|hv'"""
    m = ('h' if fh else '') + ('v' if fv else '')
    return pose + ('|' + m if m else '')


def layout(pose, W, H, lumo_pos='br', lumo_scale=0.5, fh=False, fv=False):
    """-> placement of one pose in a W x H frame:
    file (picture to draw, already flipped / turned), w, h, x1, y1 (top-left when in place), ox, oy (unit vector towards the
    side the arm comes from), din / dout (slide distances), act (dx, dy of the small action), motion, carry, lumo_out (dx, dy)

    1.3.6 mirrors (the user's own choice per cue, on top of the automatic side):
      fh  side arms (rest/point/nudge/mug/present/shoo): comes in from the OTHER side than the automatic one
          top / bottom arms: the hand is mirrored left-right (a free pose also moves to the other half of the frame)
      fv  top / bottom arms: comes from the opposite edge (a bottom 'stop' comes down from the top, a top 'pat' comes up)
          side arms: the hand is mirrored up-down (palm up instead of palm down)"""
    c = catalog(True)[pose]
    fh, fv = bool(fh), bool(fv)
    s = float(c.get('scale') or 0.62) * W / 1080.0
    cw, ch = float(c['w']), float(c['h'])
    ctx, cty = float(c['tip'][0]), float(c['tip'][1])
    edge, kind = c['edge'], c.get('kind')
    mx = my = False                                            # mirrors of the source picture (before any turn)
    if fv:
        my, cty = True, ch - cty
        if edge in ('top', 'bottom'):
            edge = 'bottom' if edge == 'top' else 'top'
    if fh and edge in ('top', 'bottom'):
        mx, ctx = True, cw - ctx
    w, h, tx, ty = cw * s, ch * s, ctx * s, cty * s
    lx0, ly0, lx1, ly1 = lumo_box(lumo_pos, lumo_scale, W, H)
    lw = lx1 - lx0
    head = (lx0 + lw * 0.5, ly0 + lw * 0.30)                   # top of Lumo's head (his drawing has air above him)
    right_side = (lx0 + lx1) / 2 > W / 2
    th, short = 0.0, False
    if edge == 'right':                                        # horizontal arm: from the side away from Lumo, never across him
        from_left = right_side != fh                           # fh: the user wants the other side
        if from_left:
            mx, edge, tx = not mx, 'left', w - tx
        if kind == 'lumo':
            gap = -W * 0.004
            tip = ((lx0 + lw * 0.22 - gap) if from_left else (lx1 - lw * 0.22 + gap), head[1] + lw * 0.22)
            room = tip[0] if from_left else (W - tip[0])
            if from_left != right_side and room < W * 0.28:
                # mirrored onto Lumo's own side, which is too close to the frame edge: reach in over to the top of his head
                tip = (head[0], ly0 + lw * 0.20)
        else:
            tip = (W * (0.56 if from_left else 0.44), H * 0.58)
        need = (tip[0] + 2) if from_left else (W - tip[0] + 2)       # arm length from the frame edge to the fingertip
        have = tx if from_left else (w - tx)
        if kind == 'lumo' and have < need:
            k = min(1.35, need / max(1.0, have))
            s, w, h, tx, ty = s * k, w * k, h * k, tx * k, ty * k
        x1, y1 = tip[0] - tx, tip[1] - ty
        x1 = min(x1, -2) if from_left else max(x1, W - w + 2)  # the sleeve stays cut by the frame edge
        y1 = min(max(y1, -h * 0.2), H - h * 0.8)
        ox, oy = (-1.0, 0.0) if from_left else (1.0, 0.0)
    elif edge == 'top':
        if kind == 'lumo':
            # 1.5.11: the 'cover' pose presses on Lumo's MOUTH (lower), not the top of his head
            if pose == 'cover':
                tip = (head[0], ly0 + lw * 0.66)
            else:
                tip = (head[0], head[1] - lw * 0.02)
        else:
            tip = (W * 0.5, H * 0.42)
        if kind == 'lumo' and tip[1] > ty * 0.97:
            # the arm is not long enough to reach Lumo from the top edge: it comes in on a slant from his side instead
            sgn = 1 if right_side else -1
            for deg in range(15, 91, 5):
                t_ = -sgn * math.radians(deg)
                nw = abs(w * math.cos(t_)) + abs(h * math.sin(t_))
                nh = abs(w * math.sin(t_)) + abs(h * math.cos(t_))
                cc, nc = (w / 2, h / 2), (nw / 2, nh / 2)
                tp = _rot((tx, ty), cc, nc, t_)
                xx, yy = tip[0] - tp[0], tip[1] - tp[1]
                cs = [_rot(p, cc, nc, t_) for p in ((0, 0), (w, 0))]
                if all((xx + p[0] >= W - 2) or (yy + p[1] <= 2) or (xx + p[0] <= 2) for p in cs):
                    th = t_
                    break
            else:
                th = -sgn * math.pi / 2
        if th:
            nw = abs(w * math.cos(th)) + abs(h * math.sin(th))
            nh = abs(w * math.sin(th)) + abs(h * math.cos(th))
            tp = _rot((tx, ty), (w / 2, h / 2), (nw / 2, nh / 2), th)
            x1, y1 = tip[0] - tp[0], tip[1] - tp[1]
            ox, oy = -math.sin(th), -math.cos(th)
            w, h = nw, nh
        else:
            x1, y1 = tip[0] - tx, min(tip[1] - ty, -2)
            ox, oy = 0.0, -1.0
    else:  # bottom
        if kind == 'lumo':                                     # (only a mirrored top pose): up to Lumo's chin ...
            tip = (head[0], ly0 + lw * 0.80)
            if H - tip[1] < h * 0.45:                          # ... or, with no room under him, up beside him
                tip = ((lx0 + lw * 0.16) if right_side else (lx1 - lw * 0.16), head[1] + lw * 0.12)
        else:
            away = W * 0.30 if right_side else W * 0.70        # free poses: the half of the frame away from Lumo
            tip = ((W - away) if fh else away, H * 0.52)
        short = kind == 'lumo' and tip[1] - ty < H - h + 2 - H * 0.03   # the arm is too short to reach him from below
        x1, y1 = tip[0] - tx, max(tip[1] - ty, H - h + 2)
        ox, oy = 0.0, 1.0
    W2, H2 = int(round(w)) // 2 * 2, int(round(h)) // 2 * 2
    mo = c.get('motion') or 'pop'
    sgn = (1 if right_side else -1) if abs(ox) < 0.5 else (-1 if ox > 0 else 1)   # side arms act away from their edge
    act = (0.0, 0.0)
    if mo == 'push':
        act = (W * 0.09 * sgn, 0.0)
    elif mo == 'jab':
        act = (-ox * W * 0.03, -oy * W * 0.03)
    elif mo == 'press':                                        # 1.5.11: the cover - presses down toward Lumo and holds
        act = (0.0, -oy * W * 0.035)
    elif mo == 'pat':
        act = (-ox * H * 0.022, -oy * H * 0.022)
    elif mo == 'tap':
        act = (0.0, H * 0.008)
    elif mo == 'sip':
        act = (0.0, -H * 0.025)
    elif mo == 'offer':
        act = (-ox * W * 0.025, -H * 0.008)
    elif mo == 'shoo':
        act = (W * 0.04 * sgn, 0.0)
    din = _clear(x1, y1, W2, H2, ox, oy, W, H)
    dout = _clear(x1 + act[0], y1 + act[1], W2, H2, ox, oy, W, H) if mo == 'push' else din   # a push stays pushed while leaving
    lumo_out = (0.0, 0.0)
    if mo == 'carry':                                          # leaves the way it came, with Lumo in its fingers
        dl = _clear(lx0, ly0, lw, lw, ox, oy, W, H)
        dout = max(din, dl)
        lumo_out = (ox * dout, oy * dout)
    elif mo == 'push':                                         # a shove, then Lumo slides out of the frame by himself
        dl = (W - lx0 + 12) if sgn > 0 else (lx1 + 12)
        lumo_out = (dl * sgn, 0.0)
    return {'pose': pose, 'src': path_of(pose), 'flip': mx, 'flipv': my, 'fh': fh, 'fv': fv, 'key': lay_key(pose, fh, fv), 'short': short, 'rot': round(math.degrees(th), 2), 'w': W2, 'h': H2,
            'x1': round(x1, 1), 'y1': round(y1, 1), 'ox': round(ox, 4), 'oy': round(oy, 4), 'din': round(din, 1), 'dout': round(dout, 1),
            'act': (round(act[0], 1), round(act[1], 1)), 'motion': mo, 'carry': mo == 'carry', 'lumo_out': lumo_out,
            'tout': 0.55 if mo == 'carry' else T_OUT, 'edge': edge, 'tone': c.get('tone'), 'kind': kind, 'sx': round(s, 5), 'file': _variant(pose, mx, th, W2, H2, my)}


def _variant(pose, flip, th, w, h, flipv=False):
    """the picture as it is drawn (mirrored left-right / up-down, turned, scaled); cached in CACHE"""
    src = path_of(pose)
    if not flip and not th and not flipv:
        return src
    try:
        st = os.stat(src)
        key = '%s_%d%s%s_r%d_%dx%d_%d.png' % (pose, int(st.st_mtime), 'f' if flip else '', 'v' if flipv else '', int(round(math.degrees(th) * 10)), w, h, st.st_size % 9973)
    except OSError:
        return src
    out = os.path.join(CACHE, key)
    if os.path.isfile(out):
        return out
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return src
    im = Image.open(src).convert('RGBA')
    if flip:
        im = ImageOps.mirror(im)
    if flipv:
        im = ImageOps.flip(im)
    if th:
        im = im.rotate(math.degrees(th), resample=Image.BICUBIC, expand=True)
    im = im.resize((w, h), Image.LANCZOS)
    os.makedirs(CACHE, exist_ok=True)
    tmp = out + '.part.png'
    im.save(tmp)
    os.replace(tmp, out)
    return out


def _ein_v(t, T0):
    u = min(1.0, max(0.0, (t - T0) / T_IN))
    return 1 - (1 - u) ** 3


def _eout_v(t, T1, to=T_OUT):
    u = min(1.0, max(0.0, (t - (T1 - to)) / to))
    return u ** 3


def _act_v(L, t, T0, T1):
    """python twin of _act()"""
    a, b = T0 + T_IN, T1 - L['tout']
    if b <= a:
        return 0.0
    u = min(1.0, max(0.0, (t - a) / (b - a)))
    on = 1.0 if a <= t <= b else 0.0
    mo = L['motion']
    if mo in ('pat', 'tap'):
        return on * abs(math.sin(u * (2 if mo == 'pat' else 4) * math.pi))
    if mo == 'push':
        return (1.0 if t >= a else 0.0) * min(1.0, u / 0.6)
    if mo == 'press':                                          # 1.5.11: the cover - presses down and holds
        return on * min(1.0, u / 0.5)
    if mo == 'shoo':
        return on * abs(math.sin(u * 3 * math.pi))
    if mo in ('jab', 'sip', 'offer'):
        return on * math.sin(u * math.pi)
    return 0.0


def pos_at(L, t, T0, d):
    """top-left of the hand at time t (python twin of ff_xy)"""
    T1 = T0 + d
    k = L['din'] * (1 - _ein_v(t, T0)) + L['dout'] * _eout_v(t, T1, L['tout'])
    a = _act_v(L, t, T0, T1)
    return L['x1'] + L['ox'] * k + L['act'][0] * a, L['y1'] + L['oy'] * k + L['act'][1] * a


def _ein(T0):
    return "(1-pow(1-clip((t-%.3f)/%.3f,0,1),3))" % (T0, T_IN)


def _eout(T1, to=T_OUT):
    return "pow(clip((t-%.3f)/%.3f,0,1),3)" % (T1 - to, to)


def _act(L, T0, T1):
    a, b = T0 + T_IN, T1 - L['tout']
    if b <= a:
        return '0'
    u = "clip((t-%.3f)/%.3f,0,1)" % (a, b - a)
    on = "between(t,%.3f,%.3f)" % (a, b)
    mo = L['motion']
    if mo in ('pat', 'tap'):
        return "(%s*abs(sin(%s*%d*PI)))" % (on, u, 2 if mo == 'pat' else 4)
    if mo == 'push':
        return "(gte(t,%.3f)*min(1,%s/0.6))" % (a, u)
    if mo == 'press':                                          # 1.5.11: the cover - presses down and holds
        return "(%s*min(1,%s/0.5))" % (on, u)
    if mo == 'shoo':
        return "(%s*abs(sin(%s*3*PI)))" % (on, u)
    if mo in ('jab', 'sip', 'offer'):
        return "(%s*sin(%s*PI))" % (on, u)
    return '0'


def ff_xy(L, T0, d):
    """ffmpeg overlay x / y expressions (global time t) for a cue that starts at T0"""
    T1 = T0 + d
    k = "(%.1f*(1-%s)+%.1f*%s)" % (L['din'], _ein(T0), L['dout'], _eout(T1, L['tout']))
    a = _act(L, T0, T1)
    x = "%.1f+%.4f*%s+%.1f*%s" % (L['x1'], L['ox'], k, L['act'][0], a)
    y = "%.1f+%.4f*%s+%.1f*%s" % (L['y1'], L['oy'], k, L['act'][1], a)
    return x.replace('+-', '-'), y.replace('+-', '-')


def lumo_offset(L, T0, d):
    """how Lumo moves because of the hand -> (x_expr, y_expr) to add to his overlay position, or None"""
    T1 = T0 + d
    lx, ly = L['lumo_out']
    if L['carry']:
        return "(%.1f*%s)" % (lx, _eout(T1, L['tout'])), "(%.1f*%s)" % (ly, _eout(T1, L['tout']))
    if L['motion'] == 'push':
        a, b = T0 + T_IN, T1 - L['tout']
        sh = "(%.1f*%s)" % (L['act'][0], _act(L, T0, T1))
        slide = "(%.1f*(1-pow(1-clip((t-%.3f)/0.45,0,1),2)))" % (lx, a + (b - a) * 0.6)
        return "(%s+%s)" % (sh, slide), '0'
    return None


def lumo_offset_at(L, t, T0, d):
    T1 = T0 + d
    lx, ly = L['lumo_out']
    if L['carry']:
        e = _eout_v(t, T1, L['tout'])
        return lx * e, ly * e
    if L['motion'] == 'push':
        a, b = T0 + T_IN, T1 - L['tout']
        u = min(1.0, max(0.0, (t - (a + (b - a) * 0.6)) / 0.45))
        return L['act'][0] * _act_v(L, t, T0, T1) + lx * (1 - (1 - u) ** 2), 0.0
    return 0.0, 0.0


def ff_input_chain(L, idx, T0, d, fps):
    """ffmpeg input args + filter chain for one cue -> (input_args, chain, label)"""
    ins = ['-loop', '1', '-framerate', str(fps), '-t', '%.3f' % (T0 + d + 0.05), '-i', L['file']]
    return ins, '[%d:v]format=rgba,scale=%d:%d[hd%d]' % (idx, L['w'], L['h'], idx), '[hd%d]' % idx


def ffmpeg_bin():
    for c in (os.environ.get('TRILOMO_FFMPEG'), 'ffmpeg'):
        if not c:
            continue
        try:
            subprocess.run([c, '-hide_banner', '-version'], capture_output=True, timeout=10)
            return c
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def render_clip(pose, out, W=1080, H=1920, fps=30, d=None, ff=None, lumo_pos='br', lumo_scale=0.5, lead=0.0, fh=False, fv=False):
    """one ready clip (ProRes 4444 + alpha, full frame) -> out path. lead = transparent seconds before the hand comes in."""
    ff = ff or ffmpeg_bin()
    if not ff:
        raise RuntimeError('NOFFMPEG')
    c = catalog()[pose]
    d = float(d or c.get('dur') or 1.8)
    L = layout(pose, W, H, lumo_pos, lumo_scale, fh, fv)
    total = lead + d
    x, y = ff_xy(L, lead, d)
    ins, chain, lab = ff_input_chain(L, 1, lead, d, fps)
    fl = 'color=c=black@0.0:s=%dx%d:r=%d:d=%.3f,format=rgba[bg];%s;[bg]%soverlay=x=\'%s\':y=\'%s\':format=auto:eof_action=pass,format=yuva444p10le[v]' % (
        W, H, fps, total, chain, lab, x, y)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + '.part.mov'
    args = [ff, '-y', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=black@0.0:s=16x16:d=0.1'] + ins + [
        '-filter_complex', fl, '-map', '[v]', '-t', '%.3f' % total, '-c:v', 'prores_ks', '-profile:v', '4444', '-pix_fmt', 'yuva444p10le',
        '-vendor', 'apl0', '-an', '-f', 'mov', tmp]
    r = subprocess.run(args, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not os.path.isfile(tmp):
        raise RuntimeError('ffmpeg: ' + (r.stderr or '')[-400:])
    os.replace(tmp, out)
    return out


def library_clips(out_dir, W=1080, H=1920, fps=30, ff=None, lumo_pos='br', progress=None):
    """one ready clip per pose (drag into any editor) -> list of paths"""
    res = []
    cat = catalog()
    for i, pose in enumerate(cat):
        if progress:
            progress(i, len(cat), pose)
        res.append(render_clip(pose, os.path.join(out_dir, '%s_%dx%d.mov' % (pose, W, H)), W, H, fps, ff=ff, lumo_pos=lumo_pos))
    return res


def ae_layers(cs, W, H, lumo_pos='br', lumo_scale=0.5, fps=30):
    """cues -> layer specs for the Trilomo AE bridge: the picture is already flipped / turned / scaled (100%), position keys
    are sampled from the same motion as the native edit (top-left anchor). lumo = offset keys for the Lumo layer (or [])"""
    out = []
    step = 1.0 / max(12, min(30, fps))
    for q in cs:
        if q.get('v') not in catalog():
            continue
        L = layout(q['v'], W, H, lumo_pos, lumo_scale, *flags(q))
        T0, d = float(q['t']), float(q.get('d') or 1.8)
        n = int(math.ceil(d / step))
        keys, lk = [], []
        for i in range(n + 1):
            t = min(T0 + d, T0 + i * step)
            x, y = pos_at(L, t, T0, d)
            keys.append([round(t, 3), round(x, 1), round(y, 1)])
            if L['carry'] or L['motion'] == 'push':
                ox, oy = lumo_offset_at(L, t, T0, d)
                lk.append([round(t, 3), round(ox, 1), round(oy, 1)])
        if lk:                                                     # push: Lumo is still sliding out after the hand left
            for t in (T0 + d + 0.25, T0 + d + 0.5):
                ox, oy = lumo_offset_at(L, t, T0, d)
                lk.append([round(t, 3), round(ox, 1), round(oy, 1)])
        out.append({'path': L['file'], 'name': 'Narrator hand: %s' % lay_key(q['v'], *flags(q)), 'start': round(T0, 3), 'end': round(T0 + d, 3),
                    'w': L['w'], 'h': L['h'], 'keys': keys, 'lumo': lk, 'pose': q['v']})
    return out


def project_clips(cs, out_dir, W, H, fps=30, ff=None, lumo_pos='br', lumo_scale=0.5):
    """one clip per cue (named with its time) for Premiere -> [{'path','start','end','pose'}]"""
    res = []
    for i, q in enumerate(cs):
        if q.get('v') not in catalog():
            continue
        fh, fv = flags(q)
        tag = ('_m' + ('h' if fh else '') + ('v' if fv else '')) if (fh or fv) else ''
        p = os.path.join(out_dir, 'hand_%02d_%s%s_%06.2fs.mov' % (i + 1, q['v'], tag, q['t']))
        if not os.path.isfile(p):
            for old in glob.glob(os.path.join(out_dir, 'hand_%02d_*.mov' % (i + 1))):
                try:
                    os.remove(old)
                except OSError:
                    pass
            render_clip(q['v'], p, W, H, fps, q.get('d'), ff, lumo_pos, lumo_scale, fh=fh, fv=fv)
        res.append({'path': p, 'start': q['t'], 'end': round(q['t'] + float(q.get('d') or 1.8), 3), 'pose': q['v']})
    return res


def prompt_block():
    """the HAND rule every script-side AI gets (built from the poses that exist)"""
    cat = catalog()
    if not cat:
        return ''
    poses = '; '.join('%s = %s [%s]' % (k, v.get('en', ''), v.get('tone', '')) for k, v in cat.items())
    return ("NARRATOR'S HAND (channel canon): the Narrator is never seen, except for ONE hand (white shirt sleeve rolled up) that "
            "sometimes deals with Lumo. Write it as its own line \"HAND: <pose> - <what happens>\"; it is a silent stage direction, "
            "never spoken. At most 1 HAND line per Short (long-form: at most 1 per chapter), never in the hook (first 3 s), always "
            "inside a Lumo cameo (right after his line or during it), and it plays the Narrator's tone of that cameo. The hand never "
            "hits, flicks or hurts Lumo; it removes, ignores, or (rarely) is kind and then denies it. Soft poses (pat, present, thumbs_up) "
            "at most about 1 Short in 6. The arm picks its side by itself; only if a direction matters add it after the dash: "
            "\"- from the top\" / \"- from below\" (top / bottom arms) or \"- from the other side\" (side arms). Poses: " + poses + ".")
