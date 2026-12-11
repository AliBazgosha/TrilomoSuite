"""Trilomo Studio - phase 6: the native edit ("Director")

One edit file per project: <project>/08_premiere/native/cut.json  (the EDL)
    shots   picture track (contiguous, cover the whole voice): image/video, camera move, focus, transition, grade
    ov      memes / reactions / pictures / text over the picture
    sfx     sound effects
    lumo    Lumo cues (face / hand / show / moment) -> Mascot Studio renders the PNG sequence
    hand    1.3.5: the Narrator's hand (photo cut-outs, ready motion): from the script's HAND: lines, or the AI / a command
    cap     word captions (Whisper timing) + style
Built from what already exists (MemeVault rough cut + storyboard + beats, Photoshop PNGs and cut-outs, voice),
directed by Gemini (MemeVault's keys) or, without AI, by the built-in rules. Adobe stays optional.
"""
import os, re, json, time, glob, shutil, difflib, threading, subprocess, urllib.parse, copy
import hand as HANDS

X = {}
FPS = 30
MOVES = ['in', 'out', 'left', 'right', 'up', 'down', 'still', 'punch', 'shake', 'parallax']
TRANS = ['cut', 'flash', 'fade', 'zoom', 'whip', 'glitch']
GRADES = ['none', 'warm', 'teal', 'punchy', 'vintage', 'bw', 'dark', 'trilomo']
POS = ['center', 'top', 'bottom', 'tl', 'tr', 'bl', 'br', 'full']
ANIMS = ['pop', 'slide', 'fade', 'shake', 'none']
# Lumo (Mascot Studio catalogue; the live list comes from the running studio when it is on)
LUMO_FACES = ['normal', 'excited', 'smug', 'shocked', 'thinking', 'angry', 'grumpy', 'awkward', 'disappointed', 'flattered', 'kawaii',
              'scared', 'creepy', 'sleepy', 'gigachad', 'awkward_stare', 'crying', 'eyeroll']
LUMO_HANDS = ['crossed', 'relaxed', 'wave', 'explain', 'point_cam', 'point_side', 'shrug', 'both_up', 'thumbs_up', 'chin', 'facepalm',
              'head_scratch', 'point_left', 'point_up', 'point_down', 'think', 'count', 'stop', 'fist_pump', 'hips', 'come_here',
              'present_both', 'shh', 'point_self']
LUMO_MOMENTS = ['grossup', 'eyepop', 'rage', 'melt', 'squash', 'hearts', 'crack', 'soul']
# 1.3.5: ten faces made for his character; 1.5.11: six more for the washed-up, hurt-but-composed Lumo
LUMO_FACES_NEW = ['proud', 'adoring', 'beaming', 'curious', 'caught', 'scheming', 'ecstatic', 'confused', 'nervous', 'cozy',
                  'weary', 'skeptical', 'irritated', 'defeated', 'hurt', 'fretful']
LUMO_FACES += LUMO_FACES_NEW
FACE_FALLBACK = {'proud': 'flattered', 'adoring': 'kawaii', 'beaming': 'flattered', 'curious': 'thinking', 'caught': 'awkward',
                 'scheming': 'excited', 'ecstatic': 'excited', 'confused': 'thinking', 'nervous': 'scared', 'cozy': 'sleepy',
                 'weary': 'sleepy', 'skeptical': 'thinking', 'irritated': 'confused', 'defeated': 'confused',
                 'hurt': 'awkward', 'fretful': 'scared'}
# 1.5.11 whitelist: Lumo is a dry, washed-up last trilobite — hurt but never broken. Hard bans stay; angry/grumpy/disappointed
# now map to the situational old-man faces (aimed at the situation, never at the Narrator's worth).
LUMO_BANNED = {'smug': 'proud', 'gigachad': 'proud', 'creepy': 'curious', 'eyeroll': 'confused', 'angry': 'irritated',
               'grumpy': 'irritated', 'disappointed': 'defeated', 'rage': 'eyepop', 'facepalm': 'head_scratch', 'crossed': 'relaxed'}
LUMO_TOPIC_FEAR = {'crying': 'nervous', 'crack': 'eyepop', 'melt': 'eyepop'}      # only when the TOPIC is scary
LUMO_DIRECT_RULE = ('LUMO WHITELIST (channel canon, 1.5.11): Lumo is a dry, low-energy, washed-up last trilobite — hurt but never '
                    'broken. He feels the knock, hides it behind pride, and tries again. Good faces: proud (of a wrong fact), curious, '
                    'caught, scheming (to get into the shot), confused (took it literally), nervous (scared of the TOPIC only), cozy (home), '
                    'and the old-man set: weary (tired, "we\'re still here"), skeptical (doubt, side-eye), hurt (the hit, hidden), '
                    'irritated (anger at the edge, only at a stupid act), defeated (after a cut gag, quickly collected), fretful (worried, '
                    'only at the topic). kawaii / adoring / beaming / ecstatic are RARE now — he is dry, not adoring. Good hands: wave, '
                    'point_self, present_both, count (wrong facts), thumbs_up, relaxed, explain, crossed (his own rare rest). Entries: roll, '
                    'peek, pop, slide. Moment hearts = the Narrator accidentally said something nice. NEVER: smug, gigachad, creepy, '
                    'eyeroll (the Narrator\'s), rage, facepalm; crying / crack / melt only for fear of the topic, never because of the '
                    'Narrator. irritated / defeated / hurt are aimed at the SITUATION, never at the Narrator\'s worth and never as '
                    'resentment — a face that reads as "I hate the narrator" is wrong.')
LUMO_PRES = ['slide', 'peek', 'jump', 'depth', 'rise', 'pop', 'fade', 'cut', 'roll', 'drop', 'poof']
LOCK = threading.RLock()
JOBS = {}           # pid -> {'kind', 'running', 'msg', 'pct', 'err', 'at'}


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('cut', *a)


def on_camera():
    """1.7: Lumo is the narrator drawn inside the shots (Pinicore style). The old 2D overlay track - and the
    photo hand that deals with it - only exist when this is off."""
    try:
        cfg = X.get('cfg')
        cfg = cfg() if callable(cfg) else (cfg or {})
        return bool((cfg or {}).get('narrator_on_camera', True))
    except Exception:
        return True


def cut_profile():
    """1.7: which reference channel the edit imitates - 'pinicore' cuts every ~2 s, 'mack' holds ~4.5 s"""
    try:
        cfg = X.get('cfg')
        cfg = cfg() if callable(cfg) else (cfg or {})
        return str((cfg or {}).get('cut_profile') or 'pinicore')
    except Exception:
        return 'pinicore'


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return 0


def ndir(p):
    d = os.path.join(p, '08_premiere', 'native')
    os.makedirs(d, exist_ok=True)
    return d


def cut_path(p):
    return os.path.join(ndir(p), 'cut.json')


def _uid(edl, pre):
    edl['_n'] = edl.get('_n', 0) + 1
    return '%s%d' % (pre, edl['_n'])


# ================================================================ words / lines
def toks(s):
    return re.findall(r"[a-z0-9']+", (s or '').lower().replace('\u2019', "'"))


def words_of(tl, epd):
    """[{t,e,w}] - Whisper word timing: MemeVault's build cache (exact) or words.srt"""
    if epd:
        try:
            c = json.load(open(os.path.join(epd, '_build_cache.json'), encoding='utf-8'))
            lst = (c.get('words') or {}).get('list') or []
            if lst:
                return [{'t': round(float(w['s']), 3), 'e': round(float(max(w['e'], w['s'] + 0.08)), 3), 'w': str(w.get('raw') or w.get('w') or '').strip()}
                        for w in lst if str(w.get('raw') or w.get('w') or '').strip()]
        except Exception:
            pass
    return [{'t': round(w['t'], 3), 'e': round(w['e'], 3), 'w': w['text']} for w in tl.get('words') or []]


def locate(lines, words, dur):
    """time range of each text line inside the heard words (difflib over tokens); proportional fallback"""
    W = [(toks(w['w']) or [''])[0] for w in words]
    L, own = [], []
    for i, ln in enumerate(lines):
        for t in toks(ln):
            L.append(t); own.append(i)
    out = [None] * len(lines)
    if W and L:
        sm = difflib.SequenceMatcher(None, L, W, autojunk=False)
        hit = {}
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                hit.setdefault(own[a + k], []).append(b + k)
        for i in range(len(lines)):
            if hit.get(i):
                out[i] = (words[min(hit[i])]['t'], words[max(hit[i])]['e'])
    total = max(1, len(L))
    acc = 0
    for i, ln in enumerate(lines):
        n = len(toks(ln))
        if out[i] is None and dur:
            out[i] = (dur * acc / total, dur * (acc + n) / total)
        acc += n
    return out


def script_lines(script):
    """'LUMO: ...' / 'NARRATOR: ...' lines -> [(speaker, text)]"""
    out = []
    for raw in (script or '').splitlines():
        s = raw.strip()
        if not s or HANDS.is_stage(s):           # 1.3.5: HAND: lines are silent stage directions
            continue
        m = re.match(r'^\s*\(?([A-Za-z ]{2,20})\)?\s*:\s*(.+)$', s)
        if m and m.group(1).strip().lower() in ('lumo', 'narrator', 'narr', 'n', 'voice', 'vo'):
            out.append(('lumo' if m.group(1).strip().lower() == 'lumo' else 'narrator', m.group(2).strip()))
        else:
            out.append(('narrator', s))
    return out


# ================================================================ MemeVault library (through its API)
def mv_get(path, timeout=6):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout)


def lib_search(q, kind='', limit=8):
    try:
        r = mv_get('/api/search?' + urllib.parse.urlencode({'q': q, 'kind': kind, 'limit': limit}), 6)
        return [i for i in (r.get('items') or []) if i.get('license') != 'red']
    except Exception:
        return []


def lib_item(iid):
    try:
        r = mv_get('/api/item?id=%d' % int(iid), 5)
        return r if r and r.get('path') else None
    except Exception:
        return None


def lib_pub(i):
    return {k: i.get(k) for k in ('id', 'name', 'kind', 'ext', 'duration', 'license', 'tags', 'green', 'has_audio', 'width', 'height', 'thumb', 'source')}


# ================================================================ load / save
def load(pid, seed_if_missing=True):
    pj, p = X['PJ']._load(pid)
    fp = cut_path(p)
    if os.path.isfile(fp):
        try:
            edl = json.load(open(fp, encoding='utf-8'))
            if isinstance(edl, dict) and edl.get('shots') is not None:
                return edl, p
        except ValueError:
            log('cut.json unreadable, rebuilding', pid)
    if not seed_if_missing:
        return None, p
    edl = seed(pid)
    save(pid, edl, note='seed')
    return edl, p


def save(pid, edl, note=''):
    pj, p = X['PJ']._load(pid)
    with LOCK:
        fp = cut_path(p)
        vd = os.path.join(ndir(p), 'versions')
        os.makedirs(vd, exist_ok=True)
        if os.path.isfile(fp) and note not in ('auto',):
            shutil.copyfile(fp, os.path.join(vd, time.strftime('cut_%Y%m%d_%H%M%S') + '_%03d.json' % (int(time.time() * 1000) % 1000)))
            vs = sorted(glob.glob(os.path.join(vd, 'cut_*.json')))
            for old in vs[:-25]:
                try:
                    os.remove(old)
                except OSError:
                    pass
        edl['rev'] = int(edl.get('rev') or 0) + 1
        edl['saved'] = time.time()
        normalize(edl)
        tmp = fp + '.tmp'
        json.dump(edl, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(tmp, fp)
    try:
        X['inval'](pid)
    except Exception:
        pass
    return edl


def versions(pid):
    pj, p = X['PJ']._load(pid)
    vd = os.path.join(ndir(p), 'versions')
    return [{'f': os.path.basename(f), 't': _mt(f)} for f in sorted(glob.glob(os.path.join(vd, 'cut_*.json')))[::-1][:25]]


def restore(pid, f):
    pj, p = X['PJ']._load(pid)
    fp = os.path.join(ndir(p), 'versions', os.path.basename(f))
    edl = json.load(open(fp, encoding='utf-8'))
    cur, _ = load(pid, seed_if_missing=False)
    edl['rev'] = (cur or {}).get('rev') or edl.get('rev') or 0     # restoring is a new revision, never a step back
    return save(pid, edl, note='restore')


def _f(v, d, lo=None, hi=None):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = d
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def normalize(edl):
    """keep the EDL valid whatever the UI / AI sent: shots contiguous from 0, known values, items inside the video"""
    sh = [s for s in edl.get('shots') or [] if isinstance(s, dict)]
    sh.sort(key=lambda s: _f(s.get('start'), 0))
    dur = _f(edl.get('dur'), 0, 0)
    t = 0.0
    for i, s in enumerate(sh):
        s['id'] = s.get('id') or _uid(edl, 's')
        s['n'] = i + 1
        s['start'] = round(t, 3)
        e = _f(s.get('end'), t + 2.0)
        if i == len(sh) - 1 and dur:
            e = max(e, dur) if e < dur else e
        s['end'] = round(max(t + 0.2, e), 3)
        t = s['end']
        s['move'] = s.get('move') if s.get('move') in MOVES else 'in'
        s['trans'] = s.get('trans') if s.get('trans') in TRANS else 'cut'
        s['grade'] = s.get('grade') if s.get('grade') in GRADES else 'none'
        if s['grade'] == 'trilomo' or 'grade_strength' in s:
            from brand_grade import strength
            s['grade_strength'] = strength(s.get('grade_strength'))
        s['zoom'] = round(_f(s.get('zoom'), 1.15, 1.0, 2.5), 3)
        s['fx'] = round(_f(s.get('fx'), 0.5, 0, 1), 3)
        s['fy'] = round(_f(s.get('fy'), 0.45, 0, 1), 3)
        s['ease'] = s.get('ease') if s.get('ease') in ('smooth', 'linear', 'fast') else 'smooth'
        s['vig'] = round(_f(s.get('vig'), 0, 0, 1), 2)
        s['shake'] = round(_f(s.get('shake'), 0, 0, 1), 2)
        s['speed'] = round(_f(s.get('speed'), 1, 0.25, 4), 2)
        s['vin'] = round(_f(s.get('vin'), 0, 0), 3)
        if 'live' in s:                                 # 1.1: live layers on/off for this shot (default on)
            s['live'] = bool(s['live'])
        if s.get('talk') is not None:                   # 1.1: lip sync for this shot (default: settings)
            s['talk'] = bool(s['talk'])
    edl['shots'] = sh
    if sh:
        edl['dur'] = round(max(dur, sh[-1]['end']) if not dur else sh[-1]['end'], 3)
    D = edl.get('dur') or 0
    ov = []
    for o in edl.get('ov') or []:
        if not isinstance(o, dict) or (not o.get('path') and o.get('kind') != 'text'):
            continue
        o['id'] = o.get('id') or _uid(edl, 'o')
        o['t'] = round(_f(o.get('t'), 0, 0, max(0, D - 0.1)), 3)
        o['d'] = round(_f(o.get('d'), 1.5, 0.2, 30), 3)
        if D and o['t'] + o['d'] > D:
            o['d'] = round(max(0.2, D - o['t']), 3)
        o['kind'] = o.get('kind') if o.get('kind') in ('meme', 'image', 'video', 'text') else 'image'
        o['pos'] = o.get('pos') if o.get('pos') in POS else 'center'
        o['anim'] = o.get('anim') if o.get('anim') in ANIMS else 'pop'
        o['scale'] = round(_f(o.get('scale'), 0.7, 0.1, 1.5), 3)
        o['gain'] = round(_f(o.get('gain'), -4, -40, 12), 1)
        o['vin'] = round(_f(o.get('vin'), 0, 0), 3)
        ov.append(o)
    edl['ov'] = sorted(ov, key=lambda o: o['t'])
    sfx = []
    for x in edl.get('sfx') or []:
        if not isinstance(x, dict) or not x.get('path'):
            continue
        x['id'] = x.get('id') or _uid(edl, 'x')
        x['t'] = round(_f(x.get('t'), 0, 0, max(0, D - 0.05)), 3)
        x['gain'] = round(_f(x.get('gain'), -6, -40, 12), 1)
        x['d'] = round(_f(x.get('d'), 0, 0, 30), 3)
        sfx.append(x)
    edl['sfx'] = sorted(sfx, key=lambda x: x['t'])
    lu = edl.setdefault('lumo', {})
    lu.setdefault('on', True)
    lu['pos'] = lu.get('pos') if lu.get('pos') in ('br', 'bl', 'tr', 'tl', 'bottom', 'center') else 'br'
    lu['scale'] = round(_f(lu.get('scale'), 0.5, 0.15, 1.2), 3)
    lu['rest'] = lu.get('rest') if lu.get('rest') in LUMO_HANDS else 'relaxed'     # 1.3.5: his rest pose (crossed arms = the Narrator's mood)
    cues = []
    for c in lu.get('cues') or []:
        if not isinstance(c, dict):
            continue
        k = c.get('kind')
        ok = (k == 'face' and c.get('v') in LUMO_FACES + LUMO_MOMENTS) or (k == 'hand' and c.get('v') in LUMO_HANDS) or \
             (k == 'moment' and c.get('v') in LUMO_MOMENTS) or k == 'show'
        if not ok:
            continue
        c['id'] = c.get('id') or _uid(edl, 'l')
        c['t'] = round(_f(c.get('t'), 0, 0, max(0, D)), 2)
        c['d'] = round(_f(c.get('d'), 0 if k in ('face',) else (3.0 if k == 'show' else 1.2), 0, 60), 2)
        if k == 'show':
            c['inn'] = c.get('inn') if c.get('inn') in LUMO_PRES else 'slide'
            c['out'] = c.get('out') if c.get('out') in LUMO_PRES else 'slide'
            c['d'] = max(0.3, c['d'])
        cues.append(c)
    lu['cues'] = sorted(cues, key=lambda c: c['t'])
    hd = edl.setdefault('hand', {})                      # 1.3.5: the Narrator's hand
    hd['on'] = bool(hd.get('on', True))
    poses = HANDS.catalog()
    hq = []
    for c in hd.get('cues') or []:
        if not isinstance(c, dict) or c.get('v') not in poses:
            continue
        c['id'] = c.get('id') or _uid(edl, 'h')
        c['d'] = round(_f(c.get('d'), poses[c['v']].get('dur') or 1.8, 0.9, 6), 2)
        c['t'] = round(_f(c.get('t'), 0, 0, max(0, D - c['d']) if D else None), 2)
        for k in ('fh', 'fv'):                           # 1.3.6: the user's own mirrors (left-right / up-down)
            if c.get(k) in (True, 1, '1', 'true'):
                c[k] = True
            else:
                c.pop(k, None)
        hq.append(c)
    hd['cues'] = sorted(hq, key=lambda c: c['t'])
    cap = edl.setdefault('cap', {})
    cap['mode'] = cap.get('mode') if cap.get('mode') in ('word', 'phrase', 'off') else 'word'
    cap['size'] = round(_f(cap.get('size'), 0.075, 0.03, 0.2), 4)
    cap['y'] = round(_f(cap.get('y'), 0.68, 0.1, 0.92), 3)
    cap['stroke'] = round(_f(cap.get('stroke'), 7, 0, 20), 1)
    for k, d in (('color', '#FFFFFF'), ('hl', '#F2A33A')):
        cap[k] = cap.get(k) if re.match(r'^#[0-9A-Fa-f]{6}$', str(cap.get(k) or '')) else d
    cap.setdefault('font', '')
    cap['upper'] = bool(cap.get('upper', True))
    cap['pop'] = bool(cap.get('pop', True))
    ws = []
    for w in cap.get('words') or []:
        if isinstance(w, dict) and str(w.get('w') or '').strip():
            t0 = _f(w.get('t'), 0, 0)
            ws.append({'t': round(t0, 3), 'e': round(max(t0 + 0.06, _f(w.get('e'), t0 + 0.3)), 3), 'w': str(w['w'])[:40], 'em': bool(w.get('em'))})
    cap['words'] = sorted(ws, key=lambda w: w['t'])
    mu = edl.setdefault('music', {})
    mu['gain'] = round(_f(mu.get('gain'), -20, -40, 0), 1)
    mu['duck'] = bool(mu.get('duck', True))
    segs = []                                            # 1.2: several Audio Library tracks with timed changes
    for s in mu.get('segs') or []:
        if not isinstance(s, dict) or not s.get('path'):
            continue
        t, e = _f(s.get('t'), 0, 0), _f(s.get('end'), 0, 0)
        if e - t < 0.5:
            continue
        s2 = dict(s)
        s2.update(t=round(t, 3), end=round(e, 3), a=round(_f(s.get('a'), t, 0), 3), b=round(_f(s.get('b'), e, 0), 3),
                  fi=round(_f(s.get('fi'), 0, 0, 8), 3), fo=round(_f(s.get('fo'), 0.5, 0, 8), 3), src_in=round(_f(s.get('src_in'), 0, 0), 3),
                  src_at_a=round(_f(s.get('src_at_a'), _f(s.get('src_in'), 0, 0), 0), 3), gain=round(_f(s.get('gain'), mu['gain'], -40, 0), 1),
                  loop=bool(s.get('loop')), lock=bool(s.get('lock')))
        segs.append(s2)
    mu['segs'] = sorted(segs, key=lambda s: s['t'])
    vo = edl.setdefault('voice', {})
    vo['gain'] = round(_f(vo.get('gain'), 0, -20, 12), 1)
    return edl


# ================================================================ seed: from what the project already has
def _camera_move(cam, k):
    c = (cam or '').lower()
    for pat, mv in ((r'push|zoom.?in|dolly.?in|slow in|close in', 'in'), (r'pull|zoom.?out|dolly.?out|reveal', 'out'),
                    (r'pan.?left|move left|truck left', 'left'), (r'pan.?right|move right|truck right', 'right'),
                    (r'tilt.?up|crane.?up|rise', 'up'), (r'tilt.?down|crane.?down', 'down'), (r'shake|handheld|chaos', 'shake'),
                    (r'static|locked|still', 'still'), (r'parallax|depth|2\.5d', 'parallax')):
        if re.search(pat, c):
            return mv
    return ['in', 'out', 'left', 'in', 'right', 'out'][k % 6]


def ctx_of(pid):
    """everything the directors need: storyboard + beats + script + words"""
    PJ = X['PJ']
    pj, p = PJ._load(pid)
    sid = (pj.get('links') or {}).get('mv_sid')
    s = PJ.mv_script(sid) if sid is not None else None
    res = (s or {}).get('result') or {}
    epd = PJ.mv_ep_dir(sid) if sid is not None else ''
    script = res.get('script') or ((s or {}).get('input') or '' if (s or {}).get('kind') == 'storyboard' else '')
    if not script:
        for f in sorted(glob.glob(os.path.join(p, '02_script', '*.txt')) + glob.glob(os.path.join(p, '02_script', '*.md')), key=_mt)[-1:]:
            try:
                script = open(f, encoding='utf-8').read()
            except OSError:
                pass
    return {'pj': pj, 'p': p, 'sid': sid, 'res': res, 'epd': epd, 'script': script,
            'board': [x for x in res.get('shots') or [] if isinstance(x, dict) and (x.get('line') or '').strip()],
            'beats': [b for b in res.get('beats') or [] if isinstance(b, dict) and (b.get('line') or '').strip()],
            'fmt': pj.get('format') or 'short', 'title': pj.get('title') or pid}


def seed(pid):
    AD = X['AD']
    tl, p = AD.timeline(pid)
    c = ctx_of(pid)
    W, H = tl['w'], tl['h']
    edl = {'v': 1, 'pid': pid, 'title': tl['title'], 'w': W, 'h': H, 'fps': FPS, 'dur': round(tl['dur'] or 0, 3), '_n': 0,
           'voice': {'path': tl['voice'] or '', 'gain': 0}, 'music': {'path': '', 'gain': -20, 'duck': True},
           'shots': [], 'ov': [], 'sfx': [],
           'lumo': {'on': not on_camera(), 'pos': 'br', 'scale': 0.5, 'cues': []},   # 1.7: on-camera narrator -> no overlay
           'hand': {'on': True, 'cues': []},
           'cap': {'mode': 'word', 'size': 0.075, 'y': 0.68, 'color': '#FFFFFF', 'hl': '#F2A33A', 'stroke': 7, 'font': '', 'upper': True, 'pop': True, 'words': []},
           'dir': {'by': 'seed', 'at': time.time(), 'notes_fa': []}, 'created': time.time()}
    board = c['board']
    for i, s in enumerate(tl['shots']):
        b = board[i] if i < len(board) else {}
        edl['shots'].append({'id': _uid(edl, 's'), 'start': s['start'], 'end': s['end'], 'src': s.get('path') or '', 'key': s.get('key'),
                             'subject': s.get('subject') or '', 'plate': s.get('plate') or '', 'line': (b.get('line') or '')[:300],
                             'caption': b.get('caption') or '', 'move': 'parallax' if (s.get('subject') and s.get('plate')) and i % 3 == 1 else _camera_move(b.get('camera'), i),
                             'zoom': 1.15, 'fx': 0.5, 'fy': 0.42, 'trans': 'cut', 'grade': 'warm', 'note': b.get('purpose_fa') or ''})
    if not edl['shots'] and board:                     # no voice / rough cut yet: plan on estimated times
        t = 0.0
        for i, b in enumerate(board):
            d = _f(b.get('seconds'), max(1.5, len(toks(b.get('line'))) / 3.0), 0.8, 12)
            edl['shots'].append({'id': _uid(edl, 's'), 'start': round(t, 3), 'end': round(t + d, 3), 'src': '', 'key': 'shot_%02d' % (i + 1),
                                 'line': b.get('line', '')[:300], 'caption': b.get('caption') or '', 'move': _camera_move(b.get('camera'), i),
                                 'zoom': 1.15, 'fx': 0.5, 'fy': 0.42, 'trans': 'cut', 'grade': 'warm', 'note': b.get('purpose_fa') or ''})
            t += d
        edl['dur'] = round(t, 3)
        edl['dir']['notes_fa'].append('هنوز صدا / راف‌کات نیست؛ زمان شات‌ها تخمینی است. بعد از صدا «از نو بچین» را بزن.')
    for x in tl.get('sfx') or []:
        edl['sfx'].append({'id': _uid(edl, 'x'), 't': round(x['start'], 3), 'path': x['path'], 'name': x.get('name') or os.path.basename(x['path']), 'gain': -6})
    words = words_of(tl, c['epd'])
    if tl.get('source') == 'even' and words and len(board) == len(edl['shots']) > 1:
        # no MemeVault rough cut yet: cut on the sentences (storyboard line -> heard words) instead of equal pieces
        rng = locate([b.get('line') or '' for b in board], words, edl['dur'])
        cuts = []
        for i in range(1, len(rng)):
            a, b = rng[i - 1][1], rng[i][0]
            cuts.append(round((a + b) / 2 if b >= a else b, 3))
        if all(cuts[i] < cuts[i + 1] for i in range(len(cuts) - 1)) and cuts and 0.3 < cuts[0] and cuts[-1] < edl['dur'] - 0.3:
            for i, s in enumerate(edl['shots']):
                s['start'] = 0 if i == 0 else cuts[i - 1]
                s['end'] = cuts[i] if i < len(cuts) else edl['dur']
            edl['dir']['notes_fa'].append('برش‌ها روی جمله‌ها چیده شد (از زمان کلمه‌های Whisper).')
    caps = {re.sub(r'[^a-z0-9]', '', (b.get('caption') or '').lower()) for b in board} - {''}
    edl['cap']['words'] = [{'t': w['t'], 'e': w['e'], 'w': w['w'], 'em': re.sub(r'[^a-z0-9]', '', w['w'].lower()) in caps} for w in words]
    edl['_words'] = len(words)
    normalize(edl)
    return edl


def reseed(pid):
    previous, _ = load(pid, seed_if_missing=False)
    fresh = seed(pid)
    if not previous:
        return fresh
    fresh['_n'] = max(fresh.get('_n', 0), previous.get('_n', 0))
    fresh['rev'] = previous.get('rev', 0)
    for track in ('ov', 'sfx'):
        fresh[track] += [item for item in previous.get(track) or [] if item.get('lock') or item.get('by') == 'user']
    for track in ('cap', 'music', 'lumo', 'hand', 'voice'):
        settings = previous.get(track) or {}
        fresh[track].update({field: value for field, value in settings.items()
                             if field not in ('words', 'cues') and (track != 'voice' or field != 'path')})
        if 'cues' in settings:
            fresh[track]['cues'] = [cue for cue in settings['cues'] if cue.get('lock') or cue.get('by') == 'user']
    old_shots = previous.get('shots') or []
    picture_keys = lambda shots: list(dict.fromkeys((shot.get('key'), shot.get('line', '')) for shot in shots))
    same_story = picture_keys(old_shots) == picture_keys(fresh['shots'])
    if same_story:
        existing = {shot['key']: shot for shot in old_shots if shot.get('key') and shot.get('lock')}
        if existing and abs(fresh['dur'] - previous['dur']) < .05:
            sources = {shot['key']: shot for shot in fresh['shots']}
            fresh['shots'] = [{**shot, **{field: sources[shot['key']].get(field, '') for field in ('src', 'subject', 'plate')}}
                              for shot in old_shots]
        else:
            for shot in fresh['shots']:
                saved = existing.get(shot['key'])
                if saved:
                    shot.update({field: saved[field] for field in ('lock', 'move', 'zoom', 'fx', 'fy', 'trans', 'grade',
                                'grade_strength', 'ease', 'note', 'live', 'talk', 'speed', 'vin') if field in saved})
    normalize(fresh)
    return fresh


# ================================================================ offline director (rules, no AI)
INSULT = {'idiot', 'stupid', 'dumb', 'moron', 'fool', 'clown', 'loser', 'useless', 'pathetic', 'genius', 'brilliant', 'disaster', 'mess', 'tiny', 'weird'}
DANGER = {'die', 'died', 'dead', 'death', 'kill', 'killed', 'poison', 'poisonous', 'deadly', 'explode', 'exploded', 'fire', 'attack', 'eaten', 'venom'}
GREET = {'hi', 'hello', 'hey', 'bye', 'goodbye'}
YES = {'yes', 'yeah', 'yay', 'great', 'awesome', 'love', 'best', 'win', 'won'}
THINK = {'why', 'how', 'what', 'wait', 'hmm', 'maybe', 'think'}


def _faces_ok():
    """faces the installed Lumo drawings really have (new 1.3.5 faces fall back to the nearest old one when missing)"""
    try:
        cat = catalog()
        return set(cat['faces']) if cat.get('live') else set(LUMO_FACES) - set(LUMO_FACES_NEW)
    except Exception:
        return set(LUMO_FACES) - set(LUMO_FACES_NEW)


def face_ok(v, have=None):
    have = _faces_ok() if have is None else have
    if v in have or v in LUMO_MOMENTS:
        return v
    return FACE_FALLBACK.get(v, 'normal') if FACE_FALLBACK.get(v, 'normal') in have else 'normal'


def lumo_policy(edl, script=''):
    """1.3.5: the whitelist on every cue the directors (rules / AI) made - the user's own picks are never changed -> notes"""
    scary = bool(set(toks(script)) & DANGER)
    have, fixed = _faces_ok(), []
    for q in edl['lumo']['cues']:
        if q.get('by') == 'user' or q.get('lock') or q.get('kind') not in ('face', 'hand', 'moment'):
            continue
        v = q.get('v')
        nv = LUMO_BANNED.get(v, v)
        if v in LUMO_TOPIC_FEAR and not scary:
            nv = LUMO_TOPIC_FEAR[v]
        if q['kind'] in ('face', 'moment'):
            if nv in LUMO_MOMENTS:
                q['kind'], q['d'] = 'moment', q.get('d') or 1.2
            else:
                nv = face_ok(nv, have)
                q['kind'] = 'face'
        if nv != v:
            fixed.append('%s→%s' % (v, nv))
            q['v'] = nv
    return ['قانون شخصیت لومو: %s' % '، '.join(fixed[:6])] if fixed else []


def lumo_hand(text):
    w = set(toks(text))
    if w & GREET: return 'wave'
    if w & {'no', 'stop', 'wait'}: return 'stop'
    if any(x.isdigit() for x in w): return 'count'
    if w & YES and '!' in text: return 'fist_pump'
    if w & YES: return 'thumbs_up'
    if w & THINK or '?' in text: return 'head_scratch'
    if w & {'i', 'me', 'my', "i'm", 'myself'}: return 'point_self'
    if w & {'you', 'your', "you're"}: return 'point_cam'
    if '!' in text: return 'both_up'
    return 'explain'


def lumo_face(text):
    """1.3.5: his character - curious / confused, scared only of the topic, proud of his (wrong) facts, adoring the Narrator"""
    w = set(toks(text))
    if w & DANGER: return face_ok('nervous')
    if '?' in text: return face_ok('curious')
    if w & THINK: return face_ok('confused')
    if w & YES and '!' in text: return face_ok('ecstatic')
    if w & GREET: return face_ok('beaming')
    if w & {'friend', 'best', 'buddy', 'love', 'miss'} or w & {'you', 'your', "you're"} and '!' in text: return face_ok('adoring')
    if w & {'i', 'me', 'my', "i'm", 'actually', 'fact', 'technically'}: return face_ok('proud')
    if '!' in text or w & YES: return 'excited'
    return 'normal'


def plan_lumo(edl, c, words):
    lines = script_lines(c['script'])
    if not lines:
        return []
    rng = locate([t for _, t in lines], words, edl['dur'])
    cues, shows = [], []
    for (spk, text), r in zip(lines, rng):
        if not r:
            continue
        a, b = r
        if spk == 'lumo':
            shows.append([max(0, a - 0.6), min(edl['dur'], b + 0.9)])
            cues.append({'t': round(max(0, a - 0.2), 2), 'kind': 'face', 'v': lumo_face(text), 'why': 'حالت جمله‌ی لومو'})
            cues.append({'t': round(max(0, a - 0.25), 2), 'd': round(min(2.5, b - a + 0.3), 2), 'kind': 'hand', 'v': lumo_hand(text), 'why': 'دست هنگام حرف زدن'})
        else:
            w = set(toks(text))
            if w & INSULT and any(s0 - 1.5 <= b <= s1 + 2 for s0, s1 in shows):
                cues.append({'t': round(b + 0.12, 2), 'kind': 'face', 'v': face_ok('beaming'), 'why': 'راوی مسخره‌اش کرد ← لومو فکر می‌کند تعریف است'})
                cues.append({'t': round(b + 0.12, 2), 'd': 1.4, 'kind': 'hand', 'v': 'thumbs_up', 'why': 'به خودش می‌بالد'})
    merged = []
    for s in sorted(shows):
        if merged and s[0] - merged[-1][1] < 1.2:
            merged[-1][1] = max(merged[-1][1], s[1])
        else:
            merged.append(list(s))
    kinds = [('slide', 'slide'), ('peek', 'poof'), ('pop', 'roll'), ('rise', 'drop')]
    for i, (a, b) in enumerate(merged):
        ki, ko = kinds[i % len(kinds)]
        cues.append({'t': round(a, 2), 'd': round(b - a, 2), 'kind': 'show', 'inn': ki, 'out': ko, 'why': 'لومو وارد صحنه می‌شود (حضور %d)' % (i + 1)})
    return cues


def plan_hand(edl, c, words):
    """1.3.5: the script's HAND: lines -> hand cues (right after the line before them; never in the hook) and the Lumo
    presence stretched so the hand always has Lumo to deal with. Returns (cues, notes_fa)"""
    hs = [h for h in HANDS.parse(c.get('script') or '') if h['pose']]
    if not hs:
        return [], []
    lines = script_lines(c['script'])
    rng = locate([t for _, t in lines], words, edl['dur']) if lines else []
    poses = HANDS.catalog()
    out, notes = [], []
    cap = 1 if c.get('fmt') != 'long' else 6
    for h in hs[:cap]:
        d = float(poses[h['pose']].get('dur') or 1.8)
        li = h['li']
        if li > 0 and li - 1 < len(rng) and rng[li - 1]:
            t = rng[li - 1][1] + 0.08                       # right after the line it reacts to
            spk = lines[li - 1][0] if li - 1 < len(lines) else ''
        elif rng and rng[0]:
            t, spk = rng[0][0], ''
        else:
            continue
        t = max(HANDS.HOOK_S, t)
        if edl['dur']:
            t = min(t, max(0, edl['dur'] - d - 0.1))
        out.append({'t': round(t, 2), 'd': round(d, 2), 'v': h['pose'], 'note': h['note'][:160], 'by': 'script',
                    'why': 'خط HAND در متن (%s)' % ('بعد از جمله‌ی لومو' if spk == 'lumo' else 'بعد از جمله‌ی راوی')})
    if len(hs) > cap:
        notes.append('متن %d خط HAND دارد؛ فقط %d تا استفاده شد (قانون: دست راوی حداکثر یک بار در هر Short).' % (len(hs), cap))
    return out, notes


def fit_lumo_to_hand(edl):
    """Lumo must be on screen while the hand deals with him; carried / pushed out = his presence ends with the hand"""
    if not edl['lumo'].get('on', True):
        return
    poses = HANDS.catalog()
    shows = [q for q in edl['lumo']['cues'] if q.get('kind') == 'show']
    for h in edl.get('hand', {}).get('cues') or []:
        p = poses.get(h['v']) or {}
        if p.get('kind') != 'lumo':
            continue
        a, b = h['t'], h['t'] + h['d']
        s = min(shows, key=lambda q: 0 if q['t'] <= a <= q['t'] + q['d'] else min(abs(q['t'] - a), abs(q['t'] + q['d'] - a)), default=None)
        if s is None or not (s['t'] - 2.5 <= a <= s['t'] + s['d'] + 2.5):
            s = {'t': round(max(0, a - 1.2), 2), 'd': 0, 'kind': 'show', 'inn': 'peek', 'out': 'cut', 'by': 'hand', 'why': 'حضور لومو برای دست راوی'}
            edl['lumo']['cues'].append(s)
            shows.append(s)
        if s['t'] > a - 0.6:
            s['d'] = round(s['d'] + (s['t'] - max(0, a - 0.6)), 2)
            s['t'] = round(max(0, a - 0.6), 2)
        if p.get('motion') in ('carry', 'push'):
            s['d'] = round(b + 0.7 - s['t'], 2)               # he leaves with the hand (no second exit animation)
            s['out'] = 'cut'
        elif s['t'] + s['d'] < b + 0.3:
            s['d'] = round(b + 0.3 - s['t'], 2)


def _split_long(edl, max_len):
    """cut-in on the same picture so the rhythm stays >= 15 cuts / minute (a long shot becomes wide + close)"""
    out = []
    for s in edl['shots']:
        d = s['end'] - s['start']
        if d > max_len and not s.get('lock'):
            n = int(d // max_len) + 1
            step = d / n
            for k in range(n):
                s2 = dict(s)
                if k:
                    s2['id'] = _uid(edl, 's')
                    s2['zoom'] = round(min(1.6, s['zoom'] + 0.18 * k), 3)
                    s2['fx'] = round(min(0.8, max(0.2, s['fx'] + (0.12 if k % 2 else -0.12))), 3)
                    s2['move'] = ['punch', 'out', 'in', 'left'][k % 4] if s['move'] != 'parallax' else 'in'
                    s2['trans'] = 'cut'
                    s2['note'] = 'کات‌این روی همان تصویر (ریتم)'
                s2['start'] = round(s['start'] + k * step, 3)
                s2['end'] = round(s['start'] + (k + 1) * step, 3)
                out.append(s2)
        else:
            out.append(s)
    edl['shots'] = out


def offline_direct(edl, c, opts=None):
    opts = opts or {}
    words = edl['cap']['words']
    dur = edl['dur'] or 1
    beats = c['beats']
    # 1) rhythm: >= 15 cuts / minute (Shorts) -> no shot longer than 4 s (long-form: 7 s)
    storyboard_directed = bool((c.get('res') or {}).get('production'))
    # 1.6: even a directed storyboard is only a handful of PICTURES - the reference channels cut every ~3 s, so a long
    # picture is turned into a wide + close cut-in of the SAME image here. No extra picture is generated for the rhythm.
    try:
        import refprofile as _RP
    except ImportError:
        _RP = None
    _split_long(edl, 7.0 if c['fmt'] == 'long' else (_RP.split_seconds(cut_profile()) if _RP else 4.0))
    # 2) moves / transitions / grade
    br = locate([b['line'] for b in beats], [{'t': w['t'], 'e': w['e'], 'w': w['w']} for w in words], dur) if beats else []
    hot = []                                   # hook / punchline moments
    for b, r in zip(beats, br):
        if r and (b.get('beat_type') in ('hook', 'punchline', 'joke', 'escalation') or b.get('needs') in ('meme', 'reaction')):
            hot.append((r[0], r[1], b))
    for i, s in enumerate(edl['shots']):
        if s.get('lock') or storyboard_directed:
            continue
        if i == 0:
            s['trans'], s['move'], s['zoom'] = 'cut', 'punch' if s['move'] not in ('parallax',) else 'parallax', 1.2
        elif any(abs(s['start'] - a) < 0.35 for a, _, _ in hot):
            s['trans'] = 'flash' if i % 2 else 'zoom'
        elif s['trans'] == 'cut' and i % 5 == 4:
            s['trans'] = 'whip'
        s['grade'] = s.get('grade') if s.get('grade') not in (None, 'none') else 'warm'
    # 3) Lumo first (memes never cover him)
    if opts.get('lumo', True) and not on_camera():      # 1.7: on-camera narrator -> no overlay cues at all
        user = [q for q in edl['lumo']['cues'] if q.get('lock') or q.get('by') == 'user']
        edl['lumo']['cues'] = user + plan_lumo(edl, c, [{'t': w['t'], 'e': w['e'], 'w': w['w']} for w in words])
        edl['dir'].setdefault('notes_fa', []).extend(lumo_policy(edl, c.get('script') or ''))
    if opts.get('hand', True) and not on_camera():        # 1.3.5/1.7: the photo hand only exists to deal with the overlay
        hd = edl.setdefault('hand', {'on': True, 'cues': []})
        keep = [q for q in hd.get('cues') or [] if q.get('lock') or q.get('by') == 'user']
        hq, hn = plan_hand(edl, c, [{'t': w['t'], 'e': w['e'], 'w': w['w']} for w in words])
        hd['cues'] = keep + ([] if keep else hq)
        edl['dir'].setdefault('notes_fa', []).extend(hn)
        fit_lumo_to_hand(edl)
    shows = [(q['t'] - 0.3, q['t'] + q['d'] + 0.3) for q in edl['lumo']['cues'] if q['kind'] == 'show'] if edl['lumo'].get('on', True) else []
    # 4) memes / reactions on the beats that ask for one (MemeVault library; max one every ~6 s)
    last = -99
    keep_ov = [o for o in edl['ov'] if o.get('lock') or o.get('by') == 'user']
    edl['ov'] = keep_ov
    for a, b_, b in hot:
        if b.get('needs') not in ('meme', 'reaction') or a - last < 6:
            continue
        at = next((t0 for t0 in (b_ + 0.05, a + (b_ - a) * 0.45) if not any(s0 < t0 + 2.0 and t0 < s1 for s0, s1 in shows)
                   and (t0 == b_ + 0.05 or b_ - a > 2.4)), None)
        if at is None:
            continue
        qs = (b.get('lib_queries') or []) + (b.get('tags') or [])[:1]
        hit = None
        for q in qs[:3]:
            for it in lib_search(q, '', 6):
                if it.get('kind') in ('video', 'image', 'gif'):
                    hit = it; break
            if hit:
                break
        if not hit:
            continue
        full = lib_item(hit['id'])
        if not full:
            continue
        d = min(2.2, max(1.0, (hit.get('duration') or 1.6))) if hit.get('kind') == 'video' else 1.4
        edl['ov'].append({'t': round(at, 3), 'd': round(d, 2), 'kind': 'video' if hit.get('kind') == 'video' else 'image', 'item': hit['id'],
                          'path': full['path'], 'name': hit.get('name'), 'pos': 'center', 'scale': 0.78, 'anim': 'pop',
                          'audio': bool(hit.get('has_audio')), 'gain': -6, 'green': bool(hit.get('green')), 'why': b.get('visual_fa') or b.get('emotion') or ''})
        last = a
    # 4) SFX: a whoosh on flash / whip transitions when the library has one
    if opts.get('sfx', True) and not any(x.get('by') == 'dir' for x in edl['sfx']):
        wh = next((i for i in lib_search('whoosh', 'audio', 5) if (i.get('duration') or 9) < 3), None)
        whp = lib_item(wh['id']) if wh else None
        if whp:
            for s in edl['shots']:
                if s['trans'] in ('whip', 'flash') and s['start'] > 0.3:
                    edl['sfx'].append({'t': round(max(0, s['start'] - 0.12), 3), 'path': whp['path'], 'item': wh['id'], 'name': wh.get('name'), 'gain': -10, 'by': 'dir'})
    # 6) caption emphasis: the storyboard's one bold word + numbers
    caps = {re.sub(r'[^a-z0-9]', '', (b.get('caption') or '').lower()) for b in c['board'] + c['beats']} - {''}
    for w in words:
        k = re.sub(r'[^a-z0-9]', '', w['w'].lower())
        w['em'] = bool(w.get('em') or k in caps or (k.isdigit() and len(k) >= 2))
    edl['dir'] = {'by': 'offline', 'at': time.time(), 'model': '', 'notes_fa': [
        'کارگردانی آفلاین (قانون‌ها): ریتم ≥ ۱۵ کات در دقیقه با کات‌این، فلش روی هوک و پانچ‌لاین، میم روی بیت‌هایی که میم می‌خواهند، لومو دور جمله‌های خودش.']}
    normalize(edl)
    return edl


# ================================================================ AI director (Gemini, MemeVault keys)
STYLE = """Channel "trilomo": Pinicore-style faceless English Shorts (animated history / nature / science facts), deadpan humour.
Visuals: realistic AI scenes; real faces with only cartoon eyes/brows/mouth. One bold single-word caption at a time.
Narrator = a harsher Squidward who cuts insults off mid-word. Mascot LUMO = naive, SpongeBob-like, takes insults as compliments,
appears 2-3 times per Short (never the whole time). Jokes must feel like real successful YouTubers, never AI-like.
Rhythm: >= 15 cuts per minute, hook in the first 1.5 s, the loop at the end. Loudness -14 LUFS."""


def _compact(edl, c):
    sh = [{'n': s['n'], 'start': round(s['start'], 2), 'end': round(s['end'], 2), 'line': s.get('line', '')[:160], 'caption': s.get('caption', ''),
           'has_image': bool(s.get('src')), 'cutout': bool(s.get('subject') and s.get('plate')), 'move': s['move'], 'lock': bool(s.get('lock'))} for s in edl['shots']]
    words = ' '.join('%s@%.2f' % (w['w'], w['t']) for w in edl['cap']['words'])[:9000]
    return sh, words


def candidates(c, edl, per=5):
    """library items for each beat (what the AI may pick from) - ids only come from here"""
    cand, seen = [], set()
    qs = []
    for b in c['beats'][:30]:
        for q in (b.get('lib_queries') or [])[:2] + (b.get('sfx') or [])[:1]:
            qs.append((q, b.get('line', '')[:60]))
    for s in c['board'][:30]:
        for q in (s.get('sfx') or [])[:1]:
            qs.append((q, s.get('line', '')[:60]))
    qs += [('whoosh', 'transitions'), ('boom impact', 'punchline'), ('record scratch', 'surprise'), ('pop', 'caption')]
    for q, why in qs[:40]:
        for it in lib_search(q, '', per):
            if it['id'] in seen:
                continue
            seen.add(it['id'])
            cand.append({'id': it['id'], 'name': (it.get('name') or '')[:60], 'kind': it.get('kind'), 'dur': round(it.get('duration') or 0, 1),
                         'tags': (it.get('tags') or '')[:60], 'green': bool(it.get('green')), 'audio': bool(it.get('has_audio')), 'for': q})
    return cand[:120]


def ai_direct(pid, opts=None):
    opts = opts or {}
    edl, p = load(pid)
    c = ctx_of(pid)
    storyboard_directed = bool((c.get('res') or {}).get('production'))
    base = offline_direct(copy.deepcopy(edl), c, {'lumo': True, 'sfx': False})   # rhythm + Lumo base the AI improves
    sh, words = _compact(base, c)
    cand = candidates(c, base)
    beats = [{k: b.get(k) for k in ('line', 'beat_type', 'emotion', 'needs', 'visual_fa', 'caption') if b.get(k)} for b in c['beats']][:40]
    hs = (base.get('hand') or {}).get('cues') or []
    if hs:
        hand_rule = 'already placed from the script (%s) - keep it, do not return "hand".' % ', '.join('%s@%.1fs' % (q['v'], q['t']) for q in hs)
    else:
        hand_rule = ('optional: at most ONE cue, only at the end of a Lumo cameo where the Narrator puts him down / ignores him (or, rarely, '
                     'is secretly kind), never in the first 3 s. Poses: %s.' % '; '.join('%s=%s [%s]' % (k, p.get('en', ''), p.get('tone', ''))
                                                                                     for k, p in HANDS.catalog().items()))
    prompt = f"""You are the film director AND editor of a YouTube Short. Direct the whole edit: camera moves, transitions, colour,
memes/reactions over the picture, sound effects, the mascot's acting and which caption words pop.
{STYLE}
Format: {'Shorts 9:16, 42-62 s' if c['fmt'] != 'long' else 'long-form 16:9, 8-12 min'}; duration now {base['dur']:.1f} s.
SHOTS (picture track, already timed to the voice): {json.dumps(sh, ensure_ascii=False)}
BEATS: {json.dumps(beats, ensure_ascii=False)[:6000]}
HEARD WORDS (word@seconds): {words}
SCRIPT: <<<{c['script'][:5000]}>>>
LIBRARY CANDIDATES (memes / reactions / sfx you may use - ONLY these ids): {json.dumps(cand, ensure_ascii=False)[:9000]}
LUMO CATALOGUE: faces={LUMO_FACES} hands={LUMO_HANDS} moments={LUMO_MOMENTS} entries/exits={LUMO_PRES}
{LUMO_DIRECT_RULE}
NARRATOR'S HAND: {hand_rule}
Values: move in {MOVES} (parallax only when cutout=true), trans in {TRANS}, grade in {GRADES}, pos in {POS}, anim in {ANIMS}.
Rules: keep shot count and timing (you may ask to split a shot longer than 3.5 s with split_at seconds); never change locked shots;
{('The storyboard has already directed the scene: do not change framing, camera motion or cut boundaries.' if storyboard_directed else '')}
memes max one every ~6 s and never more than 2.2 s; no meme while Lumo is on screen; Lumo on screen 2-3 times, each 2-6 s, around HIS lines;
sfx sparingly (whoosh on whips, boom on punchlines); emphasise 1 word per sentence (numbers, the punch word).
Return ONLY JSON: {{"shots":[{{"n":1,"move":"in","zoom":1.15,"focus":[0.5,0.4],"trans":"cut","grade":"warm","split_at":null,"why_fa":"Persian, short"}}],
"overlays":[{{"t":12.3,"d":1.6,"item":123,"pos":"center","scale":0.75,"anim":"pop","audio":true,"why_fa":"..."}}],
"sfx":[{{"t":4.1,"item":45,"gain":-8,"why_fa":"..."}}],
"lumo":[{{"t":10.2,"d":3.5,"kind":"show","in":"slide","out":"poof"}},{{"t":10.4,"kind":"face","v":"smug"}},{{"t":10.6,"d":1.5,"kind":"hand","v":"point_self"}},{{"t":15,"d":1.2,"kind":"moment","v":"hearts"}}],
"hand":[],
"emphasis":[3.42, 7.9],
"notes_fa":["2-4 Persian sentences: the directing idea, rhythm, what to check"]}}"""
    AI = X['AI']
    try:
        r = AI.ask(prompt, True, 0.6, opts.get('tier') or 'quality')
    except RuntimeError as e:
        base['dir']['notes_fa'].insert(0, AI.err_fa(e))
        base['dir']['ai_err'] = str(e)[:200]
        return save(pid, base, note='direct'), False
    ids = {x['id']: x for x in cand}
    by_n = {s['n']: s for s in base['shots']}
    splits = []
    for a in r.get('shots') or []:
        s = by_n.get(int(_f(a.get('n'), -1)))
        if not s or s.get('lock'):
            continue
        if not storyboard_directed and a.get('move') in MOVES and (a['move'] != 'parallax' or (s.get('subject') and s.get('plate'))):
            s['move'] = a['move']
        if a.get('trans') in TRANS: s['trans'] = a['trans']
        if a.get('grade') in GRADES and s.get('grade') != 'trilomo': s['grade'] = a['grade']
        if not storyboard_directed and a.get('zoom') is not None: s['zoom'] = _f(a['zoom'], s['zoom'], 1.0, 1.8)
        f = a.get('focus')
        if not storyboard_directed and isinstance(f, list) and len(f) == 2:
            s['fx'], s['fy'] = _f(f[0], .5, 0, 1), _f(f[1], .45, 0, 1)
        if a.get('why_fa'): s['note'] = str(a['why_fa'])[:200]
        sp = _f(a.get('split_at'), 0)
        if not storyboard_directed and s['start'] + 0.8 < sp < s['end'] - 0.8:
            splits.append((s['id'], sp))
    for sid_, t in splits:
        split(base, sid_, t)
    keep = [o for o in base['ov'] if o.get('lock') or o.get('by') == 'user']
    base['ov'] = keep
    for o in (r.get('overlays') or [])[:20]:
        it = ids.get(int(_f(o.get('item'), -1)))
        if not it or it['kind'] not in ('video', 'image', 'gif'):
            continue
        full = lib_item(it['id'])
        if not full:
            continue
        base['ov'].append({'t': _f(o.get('t'), 0, 0), 'd': _f(o.get('d'), 1.5, 0.4, 2.4), 'kind': 'video' if it['kind'] == 'video' else 'image',
                           'item': it['id'], 'path': full['path'], 'name': it['name'], 'pos': o.get('pos'), 'scale': _f(o.get('scale'), 0.75),
                           'anim': o.get('anim'), 'audio': bool(o.get('audio', it['audio'])), 'gain': -6, 'green': it['green'], 'why': str(o.get('why_fa') or '')[:200], 'by': 'ai'})
    base['sfx'] = [x for x in base['sfx'] if x.get('lock') or x.get('by') in ('user', None)]
    for x in (r.get('sfx') or [])[:30]:
        it = ids.get(int(_f(x.get('item'), -1)))
        if not it or it['kind'] != 'audio':
            continue
        full = lib_item(it['id'])
        if full:
            base['sfx'].append({'t': _f(x.get('t'), 0, 0), 'item': it['id'], 'path': full['path'], 'name': it['name'], 'gain': _f(x.get('gain'), -8, -30, 6),
                                'why': str(x.get('why_fa') or '')[:200], 'by': 'ai'})
    lc = []
    for q in (r.get('lumo') or [])[:40]:
        k = q.get('kind')
        lc.append({'t': _f(q.get('t'), 0, 0), 'd': _f(q.get('d'), 0, 0), 'kind': k, 'v': q.get('v'), 'inn': q.get('in'), 'out': q.get('out'),
                   'why': str(q.get('why_fa') or '')[:160], 'by': 'ai'})
    if any(q['kind'] == 'show' for q in lc):
        base['lumo']['cues'] = [q for q in base['lumo']['cues'] if q.get('lock') or q.get('by') == 'user'] + lc
    pol = lumo_policy(base, c.get('script') or '')                 # 1.3.5: the character whitelist, whatever the model chose
    if not hs:                                 # 1.3.5: at most one narrator hand from the AI
        for q in (r.get('hand') or [])[:1]:
            v = q.get('v') if isinstance(q, dict) and q.get('v') in HANDS.catalog() else None
            t0 = _f((q or {}).get('t'), 0, 0) if isinstance(q, dict) else 0
            if v and t0 >= HANDS.HOOK_S:
                base.setdefault('hand', {'on': True, 'cues': []})['cues'] = [
                    {'t': t0, 'd': HANDS.catalog()[v].get('dur') or 1.8, 'v': v, 'by': 'ai', 'why': str(q.get('why_fa') or '')[:160]}]
    fit_lumo_to_hand(base)
    if base['lumo'].get('on', True):        # enforce the rules the model may ignore: no meme over Lumo, memes >= 4 s apart
        shows = [(q['t'] - 0.2, q['t'] + _f(q.get('d'), 3) + 0.2) for q in base['lumo']['cues'] if q.get('kind') == 'show']
        dropped = [o for o in base['ov'] if o.get('by') == 'ai' and any(a0 < o['t'] + o['d'] and o['t'] < a1 for a0, a1 in shows)]
        base['ov'] = [o for o in base['ov'] if o not in dropped]
    last, kept = -99, []
    for o in sorted(base['ov'], key=lambda o: o['t']):
        if o.get('by') == 'ai' and o['t'] - last < 4:
            continue
        kept.append(o); last = o['t']
    base['ov'] = kept
    for t in r.get('emphasis') or []:
        t = _f(t, -1)
        w = min(base['cap']['words'], key=lambda w: abs(w['t'] - t), default=None)
        if w and abs(w['t'] - t) < 0.4:
            w['em'] = True
    base['dir'] = {'by': 'ai', 'at': time.time(), 'model': X['AI'].LAST.get('model', ''), 'notes_fa': [str(n)[:300] for n in (r.get('notes_fa') or [])][:6] + pol}
    return save(pid, base, note='direct'), True


# ================================================================ edit operations (shared by UI, AI command and offline command)
def find(edl, iid):
    for k in ('shots', 'ov', 'sfx'):
        for x in edl.get(k) or []:
            if x.get('id') == iid:
                return k, x
    for x in edl['lumo'].get('cues') or []:
        if x.get('id') == iid:
            return 'lumo', x
    for x in (edl.get('hand') or {}).get('cues') or []:
        if x.get('id') == iid:
            return 'hand', x
    return None, None


def split(edl, sid_, t):
    for i, s in enumerate(edl['shots']):
        if s['id'] == sid_ and s['start'] + 0.15 < t < s['end'] - 0.15:
            s2 = dict(s)
            s2['id'] = _uid(edl, 's')
            s2['start'], s['end'] = round(t, 3), round(t, 3)
            s2['zoom'] = round(min(1.6, s['zoom'] + 0.15), 3)
            s2['move'] = 'punch' if s['move'] != 'punch' else 'out'
            s2['trans'] = 'cut'
            s2['vin'] = round(s.get('vin', 0) + (t - s['start']) * s.get('speed', 1), 3)
            edl['shots'].insert(i + 1, s2)
            return s2
    return None


def delete(edl, iid):
    k, x = find(edl, iid)
    if k == 'shots':
        i = edl['shots'].index(x)
        if len(edl['shots']) <= 1:
            return False
        nb = edl['shots'][i - 1] if i else edl['shots'][1]
        if i:
            nb['end'] = x['end']
        else:
            nb['start'] = 0
        edl['shots'].remove(x)
    elif k == 'lumo':
        edl['lumo']['cues'].remove(x)
    elif k == 'hand':
        edl['hand']['cues'].remove(x)
    elif k:
        edl[k].remove(x)
    return bool(k)


def add_lib(edl, kind, item, t, d=None, extra=None):
    """add a MemeVault library item (meme / picture / video / sound) at time t"""
    full = lib_item(item)
    if not full:
        return None
    if full.get('kind') == 'audio':
        x = {'t': t, 'item': full['id'], 'path': full['path'], 'name': full.get('name'), 'gain': -6, 'by': 'user'}
        x.update(extra or {})
        edl['sfx'].append(x)
        return x
    o = {'t': t, 'd': d or (min(2.2, full.get('duration') or 1.6) if full.get('kind') == 'video' else 1.5),
         'kind': 'video' if full.get('kind') == 'video' else 'image', 'item': full['id'], 'path': full['path'], 'name': full.get('name'),
         'pos': 'center', 'scale': 0.75, 'anim': 'pop', 'audio': bool(full.get('has_audio')), 'gain': -6, 'green': bool(full.get('green')), 'by': 'user'}
    if kind == 'shot':                                 # replace / fill the picture of a shot
        return None
    o.update(extra or {})
    edl['ov'].append(o)
    return o


MOVE_FA = {'زوم این': 'in', 'زوم‌این': 'in', 'نزدیک': 'in', 'زوم اوت': 'out', 'زوم‌اوت': 'out', 'دور': 'out', 'چپ': 'left', 'راست': 'right',
           'بالا': 'up', 'پایین': 'down', 'ثابت': 'still', 'پانچ': 'punch', 'ضربه': 'punch', 'لرزش': 'shake', 'لرزان': 'shake', 'پارالاکس': 'parallax'}
TRANS_FA = {'فلش': 'flash', 'محو': 'fade', 'فید': 'fade', 'زوم': 'zoom', 'ویپ': 'whip', 'شلاقی': 'whip', 'گلیچ': 'glitch', 'کات': 'cut'}
FACE_FA = {'ذوق مرگ': 'ecstatic', 'ذوق‌مرگ': 'ecstatic', 'سرمست': 'ecstatic', 'مغرور': 'proud', 'افتخار': 'proud', 'به خودش می‌بالد': 'proud',
           'عاشق': 'adoring', 'دلداده': 'adoring', 'شیفته': 'adoring', 'نیش باز': 'beaming', 'کیفور': 'beaming', 'کنجکاو': 'curious', 'سرک': 'curious',
           'لو رفت': 'caught', 'گیر افتاد': 'caught', 'خجالت': 'caught', 'نقشه': 'scheming', 'گیج': 'confused', 'سردرگم': 'confused',
           'نگران': 'nervous', 'ترسیده': 'nervous', 'خواب آلود': 'cozy', 'خواب‌آلود': 'cozy', 'خونه': 'cozy',
           'خوشحال': 'excited', 'ذوق': 'excited', 'شوکه': 'shocked', 'شوک': 'shocked', 'متفکر': 'thinking', 'فکر': 'thinking', 'عصبانی': 'angry',
           'مغرور': 'smug', 'غرور': 'smug', 'ترسیده': 'scared', 'گریه': 'crying', 'خواب': 'sleepy', 'تعریف': 'flattered', 'عادی': 'normal', 'چشم': 'eyeroll'}
HAND_FA = {'دست تکان': 'wave', 'سلام': 'wave', 'لایک': 'thumbs_up', 'شست': 'thumbs_up', 'اشاره به خودش': 'point_self', 'اشاره به دوربین': 'point_cam',
           'شانه': 'shrug', 'کف دست': 'facepalm', 'فکر': 'think', 'شمردن': 'count', 'ایست': 'stop', 'دست به کمر': 'hips', 'هیس': 'shh'}
FA_DIG = str.maketrans('۰۱۲۳۴۵۶۷۸۹٫', '0123456789.')


HAND_POSE_FA = {'نوازش': 'pat', 'ناز': 'pat', 'دست بکشد': 'pat', 'هل': 'nudge', 'کنار بزند': 'nudge', 'بزند کنار': 'nudge', 'پرت': 'nudge',
                'بردارد': 'pinch', 'بلند کند': 'pinch', 'ببرد': 'pinch', 'بیرون ببرد': 'pinch', 'برش دارد': 'pinch', 'اشاره': 'point',
                'ایست': 'stop', 'نگه': 'stop', 'یک لحظه': 'one_sec', 'یه لحظه': 'one_sec', 'صبر': 'one_sec', 'قهوه': 'mug', 'ماگ': 'mug',
                'لیوان': 'mug', 'چای': 'mug', 'معرفی': 'present', 'تعارف': 'present', 'انگشت روی میز': 'rest', 'ضرب': 'rest', 'منتظر': 'rest',
                'لایک': 'thumbs_up', 'شست': 'thumbs_up', 'کیش': 'shoo', 'برو': 'shoo', 'پش': 'shoo'}


# 1.3.6: mirrors of a narrator-hand cue from a Persian command
MIR_H = r'آینه\s*(ی\s*)?افقی|افقی|از\s*(طرف|سمت)\s*(دیگر|دیگه)|از\s*(اون|آن)\s*طرف|چپ\s*و\s*راست|از\s*(سمت\s*)?(چپ|راست)|flip\s*h|mirror\s*h'
MIR_V = r'آینه\s*(ی\s*)?عمودی|عمودی|از\s*بالا|از\s*پایین|وارونه|سر\s*و\s*ته|flip\s*v|mirror\s*v'
MIR_0 = r'بدون\s*آینه|آینه\s*(را|رو)?\s*(بردار|خاموش|نباشد)|جهت\s*خودکار|خودکار\s*بیاید'


def hand_mirror_asked(t):
    return bool(re.search(MIR_H + '|' + MIR_V + '|' + MIR_0 + r'|آینه|برعکس|فلیپ', t, re.I))


def hand_mirror_apply(q, t, edl):
    """set fh / fv of one hand cue from the words of a command -> a Persian line saying what it does now"""
    c = HANDS.catalog().get(q.get('v')) or {}
    edge = c.get('edge', 'right')
    side = edge == 'right'
    if re.search(MIR_0, t):
        q.pop('fh', None)
        q.pop('fv', None)
    else:
        m = re.search(r'از\s*(سمت\s*)?(چپ|راست)', t)
        if m and side:                                   # «از چپ بیاید»: against the automatic side
            want = 'left' if m.group(2) == 'چپ' else 'right'
            auto = HANDS.layout(q['v'], int(edl.get('w') or 1080), int(edl.get('h') or 1920), edl['lumo']['pos'], edl['lumo']['scale'])['edge']
            q['fh'] = auto != want
        elif re.search(r'از\s*بالا', t) and not side:
            q['fv'] = edge == 'bottom'
        elif re.search(r'از\s*پایین', t) and not side:
            q['fv'] = edge == 'top'
        else:
            h, v = bool(re.search(MIR_H, t, re.I)), bool(re.search(MIR_V, t, re.I))
            if not h and not v:                          # only «برعکس / آینه / فلیپ»: the natural flip of that pose
                h, v = (True, False) if side else (False, True)
            if h:
                q['fh'] = not q.get('fh')
            if v:
                q['fv'] = not q.get('fv')
        for k in ('fh', 'fv'):
            if not q.get(k):
                q.pop(k, None)
    fh, fv = HANDS.flags(q)
    if side:
        now = ('از طرف دیگر' if fh else 'از طرف خودکار (دور از لومو)') + ('، وارونه' if fv else '')
    else:
        now = ('از بالا' if (edge == 'top') != fv else 'از پایین') + ('، چپ‌وراست برعکس' if fh else '')
    return '✋ %s روی %.1f ثانیه: %s' % (q['v'], q['t'], now)


def offline_command(edl, text, now=0.0):
    """small Persian command parser (works without AI): 'شات ۳ زوم اوت'، 'حذف شات ۲'، 'میم شوکه روی ۱۲'، 'صدای بوم ۸'، 'لومو شوکه'، 'کپشن خاموش'"""
    t = (text or '').translate(FA_DIG).replace('\u200c', ' ').replace('ي', 'ی').replace('ك', 'ک').strip()
    t = re.sub(r'^(لطفا|لطفاً|خب|یه|یک)\s+', '', t)
    done = []
    WORDN = {'یک': 1, 'دو': 2, 'سه': 3, 'چهار': 4, 'پنج': 5, 'شش': 6, 'هفت': 7, 'هشت': 8, 'نه': 9, 'ده': 10}
    t = re.sub(r'شات\s+(%s)(?=\s|$)' % '|'.join(WORDN), lambda m: 'شات %d' % WORDN[m.group(1)], t)
    t = re.sub(r'\bshot\s*(\d+)', r'شات \1', t, flags=re.I)
    # global rhythm / undo-free helpers
    if re.search(r'ریتم|سرعت تدوین|کات', t) and re.search(r'تند|سریع|بیشتر', t) and not re.search(r'شات\s*\d', t):
        mx = 3.5 if edl.get('fmt') != 'long' else 6
        cur = max((s['end'] - s['start'] for s in edl['shots']), default=mx)
        _split_long(edl, max(1.4, min(mx, cur * 0.7)))
        return ['ریتم تندتر شد: %d شات (%.0f کات در دقیقه)' % (len(edl['shots']), 60 * len(edl['shots']) / max(1, edl['dur']))]
    if re.search(r'ریتم|سرعت تدوین', t) and re.search(r'آرام|کند|کمتر', t):
        out = []
        for s in edl['shots']:
            if out and s.get('note', '').startswith('کات‌این') and out[-1].get('src') == s.get('src') and not s.get('lock') \
                    and not out[-1].get('_m'):
                out[-1]['end'] = s['end']; out[-1]['_m'] = 1
            else:
                out.append(s)
        for s in out:
            s.pop('_m', None)
        n0 = len(edl['shots']); edl['shots'] = out
        return ['ریتم آرام‌تر شد: %d → %d شات' % (n0, len(out))] if len(out) < n0 else ['کات‌اینی برای ادغام نبود']
    if re.search(r'موزیک|موسیقی|آهنگ', t):
        mu = edl.setdefault('music', {})
        if re.search(r'خاموش|حذف|نباشد|قطع', t): mu['path'] = ''; mu['segs'] = []; return ['موسیقی برداشته شد']
        MU = X.get('MUSIC')
        if MU and re.search(r'پیشنهاد|عوض|مناسب|خودکار|بچین|انتخاب کن', t):
            pl = MU.plan(edl.get('pid') or '', use_ai=False)
            if any(s.get('item') for s in pl['segs']):
                segs = [s for s in pl['segs'] if s.get('item')]
                mu['segs'] = [{k: s.get(k) for k in ('t', 'end', 'a', 'b', 'fi', 'fo', 'src_in', 'src_at_a', 'item', 'path', 'title', 'artist', 'mood',
                                                      'trans', 'gain', 'loop', 'bpm', 'key', 'camelot', 'license', 'credit')} for s in segs]
                mu['path'], mu['plan_at'] = segs[0]['path'], pl['at']
                return ['موسیقی زمینه: ' + ' → '.join('«%s» %d–%d ث' % (s.get('title'), s['t'], s['end']) for s in segs)]
            return ['در کتابخانه‌ی Audio Library آهنگ مناسبی نیست؛ «موسیقی زمینه» › ربات یا پوشه‌ی inbox']
        if re.search(r'کم|آرام|پایین', t): mu['gain'] = max(-40, _f(mu.get('gain'), -20) - 4); return ['موسیقی آرام‌تر (%.0f dB)' % mu['gain']]
        if re.search(r'زیاد|بلند|بالا', t): mu['gain'] = min(-6, _f(mu.get('gain'), -20) + 4); return ['موسیقی بلندتر (%.0f dB)' % mu['gain']]
        hits = [i for i in lib_search(re.sub(r'(موزیک|موسیقی|آهنگ|بذار|بگذار|اضافه کن|زمینه|یه|یک|رو|را)', ' ', t).strip() or 'background music', 'audio', 8)
                if (i.get('duration') or 0) > 15]
        if hits:
            it = lib_item(hits[0]['id']) or hits[0]
            if it.get('path'):
                mu.update({'path': it['path'], 'item': it.get('id'), 'name': it.get('name'), 'segs': [], 'by': 'user'}); return ['موسیقی زمینه: «%s»' % it.get('name')]
        return ['موسیقی بلندتر از ۱۵ ثانیه در کتابخانه پیدا نشد']
    tm = re.search(r'(?:ثانیه|روی|در|at)\s*(\d+(?:\.\d+)?)', t)
    at = float(tm.group(1)) if tm else now
    m = re.search(r'شات\s*(\d+)', t)
    shot = next((s for s in edl['shots'] if s['n'] == int(m.group(1))), None) if m else None
    if shot is None and re.search(r'این شات|شات فعلی', t):
        shot = next((s for s in edl['shots'] if s['start'] <= now < s['end']), None)
    if shot and re.search(r'حذف|پاک', t):
        delete(edl, shot['id']); return ['شات %d حذف شد' % shot['n']]
    if shot and re.search(r'نصف|برش|اسپلیت|دو تا|دو تکه', t):
        split(edl, shot['id'], (shot['start'] + shot['end']) / 2); return ['شات %d دو تکه شد' % shot['n']]
    if shot and re.search(r'کوتاه|بلند|طولانی', t):
        dm = re.search(r'(\d+(?:\.\d+)?)\s*ثانیه', t)
        dd = float(dm.group(1)) if dm else 0.5
        dd = -dd if re.search(r'کوتاه', t) else dd
        old = shot['end'] - shot['start']
        if shot is edl['shots'][-1]:
            retime(edl, shot['id'], shot['start'] - dd, None)
        else:
            retime(edl, shot['id'], None, shot['end'] + dd)
        return ['شات %d: %.1f → %.1f ثانیه' % (shot['n'], old, shot['end'] - shot['start'])]
    if shot and re.search(r'زوم', t) and re.search(r'(\d+(?:\.\d+)?)\s*(?:x|برابر|٪|درصد)', t):
        zm = re.search(r'(\d+(?:\.\d+)?)\s*(x|برابر|٪|درصد)', t)
        z = float(zm.group(1))
        if zm.group(2) in ('٪', 'درصد'):
            z = z / 100 if z >= 100 else 1 + z / 100
        shot['zoom'] = round(min(2.0, max(1.0, z)), 2); return ['زوم شات %d: %.2f' % (shot['n'], shot['zoom'])]
    if shot:
        for k, v in sorted(MOVE_FA.items(), key=lambda kv: -len(kv[0])):
            if k in t and not re.search('ترنزیشن|انتقال', t):
                shot['move'] = v; done.append('حرکت شات %d: %s' % (shot['n'], v)); break
        for k, v in TRANS_FA.items():
            if re.search('(ترنزیشن|انتقال|ورود)\\s*' + k, t):
                shot['trans'] = v; done.append('ترنزیشن شات %d: %s' % (shot['n'], v)); break
        for k, v in (('گرم', 'warm'), ('سرد', 'teal'), ('تیل', 'teal'), ('سیاه سفید', 'bw'), ('قدیمی', 'vintage'), ('تاریک', 'dark'), ('پررنگ', 'punchy')):
            if k in t and 'رنگ' in t:
                shot['grade'] = v; done.append('رنگ شات %d: %s' % (shot['n'], v)); break
        if done:
            return done
    FA_EN = {'شوکه': 'shocked', 'شوک': 'shocked', 'تعجب': 'surprised', 'خنده': 'laugh', 'خندیدن': 'laugh', 'گریه': 'crying', 'عصبانی': 'angry',
             'گربه': 'cat', 'سگ': 'dog', 'شیطانی': 'evil', 'شیطان': 'evil', 'مغرور': 'smug', 'پوزخند': 'smug grin', 'خجالت': 'awkward', 'ناراحت': 'sad',
             'غمگین': 'sad', 'ترس': 'scared', 'ترسیده': 'scared', 'رقص': 'dance', 'دست زدن': 'clap', 'تشویق': 'applause', 'گیج': 'confused',
             'فکر': 'thinking', 'انفجار': 'explosion', 'بوم': 'boom', 'ووش': 'whoosh', 'سکوت': 'crickets', 'جیرجیرک': 'crickets', 'زنگ': 'ding',
             'دینگ': 'ding', 'شلاق': 'whip', 'ضربه': 'impact', 'پاپ': 'pop', 'برنگ': 'bruh', 'اسکرچ': 'record scratch', 'تیک تاک': 'tick',
             'سبز': 'green screen', 'پرده سبز': 'green screen', 'واکنش': 'reaction', 'عینک': 'sunglasses', 'پیروزی': 'win', 'شکست': 'fail'}

    def en(q):
        for k in sorted(FA_EN, key=len, reverse=True):
            q = q.replace(k, ' ' + FA_EN[k] + ' ')
        return re.sub(r'\s+', ' ', q).strip()
    FILL = r'(بذار|بگذار|اضافه کن|اضافه|روی|ثانیه|اینجا|این جا|اون|را|رو|کن|بیار|\bدر\b|\d+(\.\d+)?)'
    if re.search(r'^(میم|ری ?اکشن|meme)', t) or re.search(r'(^|\s)(میم|ری ?اکشن)(\s|$)', t):
        q = re.sub(FILL, ' ', re.sub(r'(میم|ری ?اکشن|meme)', ' ', t))
        q = en(re.sub(r'\s+', ' ', q).strip()) or 'reaction'
        hits = [i for i in lib_search(q, '', 6) if i.get('kind') in ('video', 'image', 'gif')]
        if hits and add_lib(edl, 'ov', hits[0]['id'], at):
            return ['میم «%s» روی %.1f ثانیه' % (hits[0].get('name'), at)]
        return ['میمی برای «%s» در کتابخانه پیدا نشد' % q]
    if re.search(r'(^|\s)(صدای|صدا|افکت|sfx)(\s|$)', t) and not re.search(r'صدای? (راوی|لومو)', t):
        q = re.sub(FILL, ' ', re.sub(r'(صدای|صدا|افکت|sfx)', ' ', t))
        q = en(re.sub(r'\s+', ' ', q).strip()) or 'boom'
        hits = lib_search(q, 'audio', 6)
        if hits and add_lib(edl, 'sfx', hits[0]['id'], at):
            return ['صدای «%s» روی %.1f ثانیه' % (hits[0].get('name'), at)]
        return ['صدایی برای «%s» پیدا نشد' % q]
    if re.search(r'دست\s*(ی\s*)?راوی|narrator\s*hand|^hand\b', t, re.I):       # 1.3.5: the Narrator's hand
        hd = edl.setdefault('hand', {'on': True, 'cues': []})
        if re.search(r'نباشد|حذف|خاموش|بردار(?!د)', t) and not re.search(r'لومو (را|رو) بردار', t) and not re.search(MIR_0, t):
            n = len(hd.get('cues') or [])
            hd['cues'] = []
            return ['دست راوی برداشته شد (%d)' % n]
        named = next((HAND_POSE_FA[k] for k in sorted(HAND_POSE_FA, key=len, reverse=True) if k in t and HAND_POSE_FA[k] in HANDS.catalog()), None) \
            or HANDS.pose_of(t)
        if hand_mirror_asked(t) and not named:               # 1.3.6: «دست راوی از بالا بیاید» / «آینه افقی» on the cue(s) already there
            cs = hd.get('cues') or []
            if not cs:
                return ['هنوز دست راوی‌ای در تدوین نیست؛ اول یک حرکت بگذار (مثلاً «دست راوی ایست»)']
            pick = cs if re.search(r'همه', t) else [min(cs, key=lambda q: abs(q['t'] - at))]
            out = []
            for q in pick:
                out.append(hand_mirror_apply(q, t, edl))
            return out
        v = named
        if not v or v not in HANDS.catalog():
            return ['کدام حرکت؟ ' + '، '.join('%s (%s)' % (k, p.get('fa', '')) for k, p in HANDS.catalog().items())]
        d = float(HANDS.catalog()[v].get('dur') or 1.8)
        hd['cues'] = [q for q in hd.get('cues') or [] if not (q['t'] - 0.5 < at + d and at < q['t'] + q['d'] + 0.5)]
        c = {'t': round(max(0, at), 2), 'd': d, 'v': v, 'by': 'user'}
        hd['cues'].append(c)
        hd['on'] = True
        msg = ['دست راوی: %s روی %.1f ثانیه' % (HANDS.catalog()[v].get('fa') or v, at)]
        if hand_mirror_asked(t):
            msg.append(hand_mirror_apply(c, t, edl))
        fit_lumo_to_hand(edl)
        return msg
    if t.startswith('لومو') or 'لومو' in t:
        if re.search(r'نباشد|حذف|خاموش', t):
            edl['lumo']['on'] = False; return ['لومو از تدوین برداشته شد']
        if re.search(r'روشن|بیاید|برگرد', t) and not re.search(r'بیاید .*ثانیه', t):
            edl['lumo']['on'] = True
        for k, v in HAND_FA.items():
            if k in t:
                edl['lumo']['cues'].append({'t': at, 'd': 1.5, 'kind': 'hand', 'v': v, 'by': 'user'}); done.append('دست لومو: %s' % v); break
        for k, v in FACE_FA.items():
            if k in t:
                edl['lumo']['cues'].append({'t': at, 'kind': 'face', 'v': v, 'by': 'user'}); done.append('چهره‌ی لومو: %s' % v); break
        if re.search(r'بیاید|ظاهر|حضور', t):
            edl['lumo']['cues'].append({'t': at, 'd': 3, 'kind': 'show', 'inn': 'slide', 'out': 'slide', 'by': 'user'}); done.append('حضور لومو از %.1f' % at)
        return done or ['لومو روشن است']
    if 'کپشن' in t or 'زیرنویس' in t:
        if re.search(r'خاموش|حذف|نباشد', t):
            edl['cap']['mode'] = 'off'; return ['کپشن خاموش شد']
        if re.search(r'عبارت|چند کلمه', t):
            edl['cap']['mode'] = 'phrase'; return ['کپشن عبارتی']
        edl['cap']['mode'] = 'word'
        if re.search(r'بالا', t): edl['cap']['y'] = 0.25
        if re.search(r'پایین', t): edl['cap']['y'] = 0.78
        if re.search(r'وسط', t): edl['cap']['y'] = 0.5
        if re.search(r'بزرگ', t): edl['cap']['size'] = min(0.12, edl['cap']['size'] * 1.2)
        if re.search(r'کوچک', t): edl['cap']['size'] = max(0.04, edl['cap']['size'] / 1.2)
        return ['کپشن تک‌کلمه‌ای تنظیم شد']
    if 'همه' in t and 'رنگ' in t:
        for k, v in (('گرم', 'warm'), ('سرد', 'teal'), ('سیاه سفید', 'bw'), ('قدیمی', 'vintage'), ('بدون', 'none'), ('پررنگ', 'punchy')):
            if k in t:
                for s in edl['shots']:
                    s['grade'] = v
                return ['رنگ همه‌ی شات‌ها: ' + v]
    return []


def ai_command(pid, edl, text, now=0.0):
    """natural-language edit: Gemini returns operations; without AI the Persian rule parser above"""
    e2 = copy.deepcopy(edl)
    AI = X['AI']
    if AI.has_ai():
        brief = {'dur': e2['dur'], 'playhead': round(now, 2),
                 'shots': [{'id': s['id'], 'n': s['n'], 'start': s['start'], 'end': s['end'], 'move': s['move'], 'trans': s['trans'], 'grade': s['grade'],
                            'zoom': s['zoom'], 'line': s.get('line', '')[:80]} for s in e2['shots']],
                 'ov': [{'id': o['id'], 't': o['t'], 'd': o['d'], 'name': o.get('name'), 'pos': o['pos'], 'scale': o['scale']} for o in e2['ov']],
                 'sfx': [{'id': x['id'], 't': x['t'], 'name': x.get('name'), 'gain': x['gain']} for x in e2['sfx']],
                 'lumo': {'on': e2['lumo']['on'], 'pos': e2['lumo']['pos'], 'scale': e2['lumo']['scale'],
                          'cues': [{'id': q['id'], 't': q['t'], 'd': q.get('d'), 'kind': q['kind'], 'v': q.get('v')} for q in e2['lumo']['cues']]},
                 'hand': [dict({'id': q['id'], 't': q['t'], 'd': q['d'], 'v': q['v']}, **{k: True for k in ('fh', 'fv') if q.get(k)})
                          for q in (e2.get('hand') or {}).get('cues') or []],
                 'cap': {k: e2['cap'][k] for k in ('mode', 'size', 'y', 'color', 'hl', 'stroke', 'upper', 'pop')}}
        prompt = f"""You edit a video by operations. The user (Persian) says: <<<{text}>>>
EDIT NOW: {json.dumps(brief, ensure_ascii=False)[:12000]}
Allowed values: move {MOVES}, trans {TRANS}, grade {GRADES}, pos {POS}, anim {ANIMS}, lumo faces {LUMO_FACES + LUMO_MOMENTS}, hands {LUMO_HANDS}, entries {LUMO_PRES},
narrator hand poses {list(HANDS.catalog())} (the Narrator's real hand that deals with Lumo; max 1 per Short; never in the first 3 s).
"this shot" / "here" = the shot under the playhead. Times in seconds.
Return ONLY JSON {{"ops":[
 {{"op":"set","id":"s3","props":{{"move":"out","zoom":1.3,"trans":"flash","grade":"warm","fx":0.5,"fy":0.4,"start":1.2,"end":3.4,"t":5,"d":1.5,"pos":"top","scale":0.6,"gain":-6}}}},
 {{"op":"split","id":"s3","t":4.2}}, {{"op":"delete","id":"o2"}},
 {{"op":"add_meme","t":12.0,"d":1.6,"query":"english library search words","pos":"center"}},
 {{"op":"add_sfx","t":8.0,"query":"boom","gain":-8}},
 {{"op":"lumo","t":10,"d":2,"kind":"face|hand|show|moment","v":"smug","in":"slide","out":"poof"}},
 {{"op":"lumo_set","props":{{"on":true,"pos":"br","scale":0.5}}}},
 {{"op":"hand","t":14.2,"v":"pat","fh":false,"fv":false}} (the narrator hand; remove one with delete + its id; fh = mirror left-right: a side arm comes from the other side;
   fv = mirror up-down: a top / bottom arm comes from the opposite edge. Use them only when the user asks for a direction),
 {{"op":"cap","props":{{"mode":"word","y":0.7,"size":0.08,"color":"#FFFFFF","hl":"#F2A33A"}}}},
 {{"op":"all_shots","props":{{"grade":"warm"}}}}],
 "say_fa":"one short Persian sentence: what you changed"}}"""
        try:
            r = AI.ask(prompt, True, 0.3, 'fast')
            said = apply_ops(e2, r.get('ops') or [])
            if said:
                return e2, [str(r.get('say_fa') or '')] + said, True
        except RuntimeError as e:
            log('ai command failed, offline parser', str(e)[:120])
    said = offline_command(e2, text, now)
    return e2, said, False


def apply_ops(edl, ops):
    said = []
    SAFE = {'move', 'zoom', 'trans', 'grade', 'fx', 'fy', 'start', 'end', 't', 'd', 'pos', 'scale', 'gain', 'anim', 'v', 'vig', 'shake', 'ease', 'audio', 'lock', 'speed'}
    for op in ops[:40]:
        if not isinstance(op, dict):
            continue
        o = op.get('op')
        if o == 'set':
            k, x = find(edl, op.get('id'))
            if x:
                pr = {a: b for a, b in (op.get('props') or {}).items() if a in SAFE}
                if k == 'shots' and ('start' in pr or 'end' in pr):
                    retime(edl, x['id'], pr.pop('start', None), pr.pop('end', None))
                x.update(pr); said.append('✓ ' + op.get('id'))
        elif o == 'split':
            if split(edl, op.get('id'), _f(op.get('t'), -1)):
                said.append('✂ ' + str(op.get('id')))
        elif o == 'delete':
            if delete(edl, op.get('id')):
                said.append('🗑 ' + str(op.get('id')))
        elif o in ('add_meme', 'add_sfx'):
            hits = lib_search(str(op.get('query') or ''), 'audio' if o == 'add_sfx' else '', 6)
            hits = [h for h in hits if (h.get('kind') == 'audio') == (o == 'add_sfx')]
            if hits:
                x = add_lib(edl, 'sfx' if o == 'add_sfx' else 'ov', hits[0]['id'], _f(op.get('t'), 0, 0), _f(op.get('d'), 0) or None)
                if x:
                    for a in ('pos', 'scale', 'gain', 'anim'):
                        if op.get(a) is not None:
                            x[a] = op[a]
                    said.append('+ ' + str(hits[0].get('name')))
            else:
                said.append('در کتابخانه پیدا نشد: ' + str(op.get('query')))
        elif o == 'lumo':
            edl['lumo']['cues'].append({'t': _f(op.get('t'), 0, 0), 'd': _f(op.get('d'), 0, 0), 'kind': op.get('kind'), 'v': op.get('v'),
                                        'inn': op.get('in'), 'out': op.get('out'), 'by': 'user'})
            said.append('🦐 ' + str(op.get('v') or op.get('kind')))
        elif o == 'hand':                                    # 1.3.5: the Narrator's hand
            v = op.get('v') if op.get('v') in HANDS.catalog() else HANDS.pose_of(str(op.get('v') or ''))
            if v:
                hd = edl.setdefault('hand', {'on': True, 'cues': []})
                d = _f(op.get('d'), HANDS.catalog()[v].get('dur') or 1.8, 0.9, 6)
                t0 = _f(op.get('t'), 0, 0)
                hd['cues'] = [q for q in hd.get('cues') or [] if not (q['t'] - 0.5 < t0 + d and t0 < q['t'] + q['d'] + 0.5)]
                c = {'t': t0, 'd': d, 'v': v, 'by': 'user'}
                for k in ('fh', 'fv'):                       # 1.3.6: mirrors
                    if op.get(k) in (True, 1, '1', 'true'):
                        c[k] = True
                hd['cues'].append(c)
                fit_lumo_to_hand(edl)
                said.append('✋ ' + HANDS.lay_key(v, *HANDS.flags(c)))
        elif o == 'lumo_set':
            for a, b in (op.get('props') or {}).items():
                if a in ('on', 'pos', 'scale'):
                    edl['lumo'][a] = b
            said.append('🦐 ✓')
        elif o == 'cap':
            for a, b in (op.get('props') or {}).items():
                if a in ('mode', 'y', 'size', 'color', 'hl', 'stroke', 'upper', 'pop', 'font'):
                    edl['cap'][a] = b
            said.append('Aa ✓')
        elif o == 'all_shots':
            pr = {a: b for a, b in (op.get('props') or {}).items() if a in ('move', 'trans', 'grade', 'vig', 'ease')}
            for s in edl['shots']:
                if not s.get('lock'):
                    s.update(pr)
            said.append('✓ همه‌ی شات‌ها')
    normalize(edl)
    return said


def retime(edl, sid_, start=None, end=None):
    """move a cut point: the neighbour shot grows / shrinks, nothing overlaps"""
    sh = edl['shots']
    i = next((k for k, s in enumerate(sh) if s['id'] == sid_), None)
    if i is None:
        return
    s = sh[i]
    if start is not None and i > 0:
        st = _f(start, s['start'], sh[i - 1]['start'] + 0.2, s['end'] - 0.2)
        sh[i - 1]['end'] = s['start'] = round(st, 3)
    if end is not None and i < len(sh) - 1:
        en = _f(end, s['end'], s['start'] + 0.2, sh[i + 1]['end'] - 0.2)
        sh[i + 1]['start'] = s['end'] = round(en, 3)


# ================================================================ Lumo: timeline for Mascot Studio + render
def _tc(t):
    t = max(0.0, t)
    return '%02d:%05.2f' % (int(t // 60), t - 60 * int(t // 60))


def lumo_timeline(edl):
    lines = ['# Trilomo Studio - Lumo cues from the Director (%s)' % time.strftime('%Y-%m-%d %H:%M')]
    rest = edl['lumo'].get('rest') or 'relaxed'
    have = _faces_ok()
    if rest != 'crossed':                                # 1.3.5: free, eager hands are his rest pose
        lines.append('%s  hand=%s' % (_tc(0), rest))
    for c in edl['lumo']['cues']:
        k, t, d = c['kind'], c['t'], c.get('d') or 0
        rng = ('%s-%s' % (_tc(t), _tc(t + d))) if d else _tc(t)
        if k == 'show':
            lines.append('%s  show in=%s out=%s' % (rng, c.get('inn') or 'slide', c.get('out') or 'slide'))
        elif k == 'face':
            lines.append('%s  face=%s' % (rng, face_ok(c['v'], have)))
        elif k == 'hand':
            lines.append('%s  hand=%s' % (rng, c['v']))
        elif k == 'moment':
            lines.append('%s-%s  face=%s' % (_tc(t), _tc(t + (d or 1.2)), c['v']))
    return '\n'.join(lines) + '\n'


def lumo_dir(p):
    return os.path.join(p, '06_mascot', 'render')


def lumo_info(p, edl=None):
    d = lumo_dir(p)
    pngs = os.path.join(d, 'png')
    n = len(glob.glob(os.path.join(pngs, 'mascot_*.png'))) if os.path.isdir(pngs) else 0
    info = {'dir': d, 'frames': n, 'done': os.path.isfile(os.path.join(d, 'done.txt')) and n > 0, 'pres': [], 'sig': '', 'at': _mt(os.path.join(d, 'done.txt'))}
    try:
        j = json.load(open(os.path.join(d, 'mascot_lipsync.json'), encoding='utf-8'))
        info['pres'] = [[float(a[0]), float(a[1])] for a in (j.get('presence') or [])]
    except Exception:
        pass
    try:
        info['sig'] = open(os.path.join(d, 'trilomo_sig.txt'), encoding='utf-8').read().strip()
    except OSError:
        pass
    if edl is not None:
        info['stale'] = bool(info['done'] and info['sig'] != lumo_sig(edl))
    return info


def lumo_sig(edl):
    import hashlib
    return hashlib.sha1((lumo_timeline(edl).split('\n', 1)[1] + '|' + str(edl['voice'].get('path')) + '|' + str(_mt(edl['voice'].get('path')))).encode('utf-8')).hexdigest()[:16]


def lumo_render(pid, opts=None):
    """the built-in Lumo engine (lumo/lumo_app.py) renders Lumo (alpha PNG sequence) with the Director's cues - the same
    engine the After Effects panel uses, same quality"""
    opts = opts or {}
    edl, p = load(pid)
    if JOBS.get(pid, {}).get('running'):
        return {'ok': False, 'err': 'busy'}
    md = X['lumo_dir']() if X.get('lumo_dir') else ''
    if not md or not os.path.isfile(os.path.join(md, 'lumo_app.py')):
        return {'ok': False, 'err': 'nomascot'}
    if X.get('lumo_ready') and not X['lumo_ready']():
        return {'ok': False, 'err': 'nolumores'}
    voice = edl['voice'].get('path')
    if not voice or not os.path.isfile(voice):
        return {'ok': False, 'err': 'novoice'}
    c = ctx_of(pid)
    out = lumo_dir(p)
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, 'png', 'mascot_*.png')):
        try:
            os.remove(f)
        except OSError:
            pass
    tlp = os.path.join(p, '06_mascot', 'trilomo_cues.txt')
    open(tlp, 'w', encoding='utf-8').write(lumo_timeline(edl))
    scp = os.path.join(p, '06_mascot', 'script.txt')
    open(scp, 'w', encoding='utf-8').write(c['script'] or '')
    py = X['lumo_python']()
    args = [py, '-u', 'lumo_app.py', '--audio', voice, '--timeline', tlp, '--out', out, '--fps', str(edl.get('fps') or FPS),
            '--size', str(int(opts.get('size') or 1024)), '--style', opts.get('style') or 'photo', '--ae2', '--no_preview',
            '--presence', 'auto' if not any(q['kind'] == 'show' for q in edl['lumo']['cues']) else 'always']
    if c['script'].strip():
        args += ['--script', scp]
    vdir = os.path.join(p, '03_voice')
    if os.path.isdir(os.path.join(vdir, 'lumo')) and any(os.scandir(os.path.join(vdir, 'lumo'))):
        args += ['--voices', vdir, '--lumo_spk', 'lumo']
    sig = lumo_sig(edl)
    JOBS[pid] = {'kind': 'lumo', 'running': True, 'msg': 'شروع رندر لومو…', 'pct': 0, 'err': '', 'at': time.time()}

    def run():
        j = JOBS[pid]
        try:
            pr = subprocess.Popen(args, cwd=md, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  creationflags=0x08000000 if X['win'] else 0)
            j['_p'] = pr
            tail = []
            for raw in iter(pr.stdout.readline, b''):
                ln = raw.decode('utf-8', 'replace').strip()
                if ln:
                    tail = (tail + [ln])[-30:]
                try:
                    s = open(os.path.join(out, 'status.txt'), encoding='utf-8').read().split('|', 2)
                    j['pct'], j['msg'] = round(float(s[1])), 'لومو: ' + s[2][:100]
                except (OSError, IndexError, ValueError):
                    pass
            rc = pr.wait()
            if rc == 0 and os.path.isfile(os.path.join(out, 'done.txt')):
                open(os.path.join(out, 'trilomo_sig.txt'), 'w').write(sig)
                j.update(msg='✅ لومو رندر شد (%d فریم)' % len(glob.glob(os.path.join(out, 'png', '*.png'))), pct=100)
                X['PJ'].note(pid, '🦐 لومو داخل Trilomo رندر شد')
            else:
                err = ''
                try:
                    err = open(os.path.join(out, 'error.txt'), encoding='utf-8').read()[:600]
                except OSError:
                    err = '\n'.join(tail[-6:])
                j.update(err=err or 'استودیو لومو خطا داد', msg='رندر لومو نشد')
        except Exception as e:
            j.update(err=repr(e), msg='رندر لومو نشد')
        finally:
            j['running'] = False
            j.pop('_p', None)
            try:
                X['inval'](pid)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()
    return {'ok': True}


def cancel(pid):
    j = JOBS.get(pid) or {}
    if j.get('kind') == 'lumo':
        try:
            pj, p = X['PJ']._load(pid)
            open(os.path.join(lumo_dir(p), 'cancel.txt'), 'w').write('1')
        except Exception:
            pass
    pr = j.get('_p')
    if pr:
        try:
            pr.terminate()
        except Exception:
            pass
    if j.get('_cancel'):
        j['_cancel']()
    return True


def catalog():
    """live Lumo catalogue from the Lumo resources (ui/catalog.json), else the built-in one"""
    out = {'faces': LUMO_FACES, 'hands': LUMO_HANDS, 'moments': LUMO_MOMENTS, 'pres': LUMO_PRES, 'moves': MOVES, 'trans': TRANS,
           'grades': GRADES, 'pos': POS, 'anims': ANIMS, 'live': False}
    md = X['lumo_res']() if X.get('lumo_res') else ''
    if md:
        try:
            c = json.load(open(os.path.join(md, 'ui', 'catalog.json'), encoding='utf-8'))
            sp = set(LUMO_MOMENTS)
            out['faces'] = [f for f in c.get('faces') or [] if f not in sp] or LUMO_FACES
            out['hands'] = list(c.get('poses') or []) or LUMO_HANDS
            out['live'] = True
        except Exception:
            pass
    return out
