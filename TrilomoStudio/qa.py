"""Trilomo Studio 0.10 - the QA pipeline (phases 10.2 + 10.3)

Images of each Short's own characters (Lumo is made by the Lumo studio and is not judged here):
  face-style kit (channel-wide: how the cartoon eyes / eyebrows / mouth look) + character bible per project
  (the chosen character sheet, a locked identity description, a style anchor = colours / light of the sheet)
  Gate 0  the character + location sheets themselves (everything else is compared with them)
  Gate 1  every shot: local measures (sharpness, exposure, colour distance to the anchor, duplicates) + optional CLIP
          similarity + the vision judge (identity, eyes / brows / mouth per the kit, real face, style, prompt, artifacts,
          room for the caption)
  regen   a failing shot is made again with the judge's own correction + the locked description + the sheets as refs,
          switching engine (Flow <-> Gemini app) between rounds; at most 4 rounds, then the best one is used and flagged
  Gate 2  the whole set side by side (one character, one design of eyes / brows / mouth, one colour grade); outliers are
          made again inside the same 4-round budget
  Flow credits are counted per day; hook shots go first; what does not fit today continues tomorrow (never silently).

Every station of the autopilot has its own gate (phase 10.3), each tries to repair itself first:
  script  claims checked, hook, length, tone (AI phrases), Lumo rules        -> repair: the writer's own improve pass
  voice   loudness, clipping, silence, Whisper words vs the script (WER)     -> repair: normalise / trim / render again
  edit    cuts per minute, caption sync, Lumo 2-3 times, safe area           -> repair: rhythm / re-time captions / cues
  output  the existing final QC + a vision judge on key frames               -> repair: caption style + render again
Report: <project>/10_export/<code>_qa.json (+ _qa.txt in Persian). Nothing is marked green without being checked.
"""
import os, re, io, json, time, glob, math, base64, shutil, hashlib, threading, subprocess
import hand as HANDS

X = {}
RUNS = {}               # pid -> live state of the image pipeline
LOCK = threading.RLock()

DEFAULTS = {
    'images': True,          # image QA in the autopilot (board station)
    'stations': True,        # gates of the other stations in the autopilot
    'max_rounds': 4,         # regenerations per shot, then best + flag
    'pass': 7.0,             # total score 0-10 needed
    'min_identity': 6, 'min_feature': 6, 'min_artifacts': 5, 'min_face_real': 5,
    'flow_daily': 50,        # Flow credits per day
    'flow_cost': 1,          # credits per generated image
    'hook_shots': 3,         # the first N shots are made first
    'gate2': True,
    'clip': True,            # CLIP similarity when the CLIP parts are installed
    'judge_cands': 3,        # candidates per judge call
    'script_fix_rounds': 2,
    'wer_max': 0.18,
    'cpm_min': 15,
    'narrator_presence': 80,   # 1.7: share of shots the on-camera narrator should be visible in
    'lumo_min': 2, 'lumo_max': 3,
    'video_judge': True,
}

FACE_KIT_DEFAULT = {
    'eyes': 'large white ovals with a thick black outline and small solid black round pupils; both eyes the same size; no iris colour, no eyelashes, no shading',
    'brows': 'simple thick solid black strokes, slightly curved, clearly separated from the eyes; same thickness on both sides',
    'mouth': 'one minimal solid black line or simple flat shape; no teeth detail, no lips, no shading',
    'face': 'the head and face stay PHOTOREALISTIC (real skin / fur / feathers, real nose or snout, real ears, real lighting); only the eyes, eyebrows and mouth are flat 2D cartoon stickers on top',
    'notes': '',
}


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('qa', *a)


def opts():
    o = dict(DEFAULTS)
    cfg = X['cfg']() or {}
    o.update({k: v for k, v in (cfg.get('qa') or {}).items() if k in DEFAULTS})
    if 'narrator_presence' in cfg:
        try:
            o['narrator_presence'] = max(0, min(100, int(float(cfg['narrator_presence']))))
        except (TypeError, ValueError):
            pass
    return o


def qa_home():
    d = os.path.join(X['data_home'](), 'qa')
    os.makedirs(d, exist_ok=True)
    return d


def _wj(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.%d.tmp' % threading.get_ident()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _rj(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return {} if default is None else default


def core(path, data=None, timeout=15):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout, data)


# ================================================================ face-style kit (channel-wide)
def kit():
    k = dict(FACE_KIT_DEFAULT)
    k.update({a: b for a, b in _rj(os.path.join(qa_home(), 'face_kit.json')).items() if a in FACE_KIT_DEFAULT or a == 'img'})
    ip = os.path.join(qa_home(), 'face_kit_img.jpg')
    k['has_img'] = os.path.isfile(ip)
    k['img_path'] = ip if k['has_img'] else ''
    return k


def kit_save(b):
    k = _rj(os.path.join(qa_home(), 'face_kit.json'))
    for a in FACE_KIT_DEFAULT:
        if a in b:
            v = str(b.get(a) or '').strip()[:600]
            if v:
                k[a] = v
            else:
                k.pop(a, None)
    _wj(os.path.join(qa_home(), 'face_kit.json'), k)
    return {'ok': True, 'kit': _kit_pub()}


def kit_img(data=None, from_path=None):
    ip = os.path.join(qa_home(), 'face_kit_img.jpg')
    if data is None and from_path:
        data = open(from_path, 'rb').read()
    if data is None:
        if os.path.isfile(ip):
            os.remove(ip)
        return {'ok': True, 'kit': _kit_pub()}
    j = _jpeg(data, 768)
    if not j:
        return {'ok': False, 'err': 'image'}
    with open(ip, 'wb') as f:
        f.write(j)
    return {'ok': True, 'kit': _kit_pub()}


def _kit_pub():
    k = kit()
    k.pop('img_path', None)
    return k


def kit_text(k=None):
    k = k or kit()
    return ('FACE-STYLE KIT (identical in every image): EYES: %s. EYEBROWS: %s. MOUTH: %s. FACE: %s.%s'
            % (k['eyes'], k['brows'], k['mouth'], k['face'], (' NOTE: ' + k['notes']) if k.get('notes') else ''))


# ================================================================ local image measures (Pillow; numpy not needed)
def _pil():
    try:
        from PIL import Image, ImageFilter, ImageStat
        return Image, ImageFilter, ImageStat
    except Exception:
        return None


def _open(src):
    P = _pil()
    if not P:
        return None
    try:
        im = P[0].open(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src)
        im.load()
        return im.convert('RGB')
    except Exception:
        return None


def _jpeg(src, side=640, q=86):
    """-> jpeg bytes (long side <= side). Without Pillow: the file itself if it is small enough."""
    im = _open(src)
    if im is None:
        try:
            b = src if isinstance(src, (bytes, bytearray)) else open(src, 'rb').read()
            return bytes(b) if len(b) < 2_500_000 else None
        except OSError:
            return None
    im.thumbnail((side, side))
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=q)
    return out.getvalue()


def metrics(path):
    """sharpness (Laplacian variance), exposure, saturation, colour histogram, difference hash"""
    P = _pil()
    im = _open(path)
    if not P or im is None:
        return {'ok': False}
    Image, ImageFilter, ImageStat = P
    w, h = im.size
    sm = im.copy()
    sm.thumbnail((512, 512))
    g = sm.convert('L')
    lap = g.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128))
    blur = ImageStat.Stat(lap).var[0]
    hist = g.histogram()
    n = float(sum(hist)) or 1.0
    lum = sum(i * c for i, c in enumerate(hist)) / n
    hi = sum(hist[250:]) / n
    lo = sum(hist[:6]) / n
    hsv = sm.convert('HSV')
    sat = ImageStat.Stat(hsv).mean[1]
    t = im.resize((64, 64))
    bins = [0] * 64
    for r, gg, b in t.getdata():
        bins[(r >> 6) * 16 + (gg >> 6) * 4 + (b >> 6)] += 1
    tot = float(sum(bins)) or 1.0
    bins = [round(x / tot, 4) for x in bins]
    d = im.convert('L').resize((9, 8))
    px = list(d.getdata())
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (1 if px[y * 9 + x] > px[y * 9 + x + 1] else 0)
    return {'ok': True, 'w': w, 'h': h, 'blur': round(blur, 1), 'lum': round(lum, 1), 'hi': round(hi, 4), 'lo': round(lo, 4),
            'sat': round(sat, 1), 'hist': bins, 'dhash': '%016x' % bits}


def hist_dist(a, b):
    if not a or not b:
        return None
    return round(0.5 * sum(abs(x - y) for x, y in zip(a, b)), 3)


def ham(a, b):
    try:
        return bin(int(a, 16) ^ int(b, 16)).count('1')
    except Exception:
        return 64


def local_verdict(m, anchor=None, aspect='9:16'):
    """-> (issues[], penalty) from the local measures"""
    if not m.get('ok'):
        return [], 0.0
    iss, pen = [], 0.0
    if m['blur'] < 25:
        iss.append(('bad', 'تصویر تار است (تیزی %.0f)' % m['blur'])); pen += 2.0
    elif m['blur'] < 60:
        iss.append(('warn', 'تیزی کم (%.0f)' % m['blur'])); pen += 0.7
    if m['lum'] < 35 or m['lo'] > 0.30:
        iss.append(('bad', 'خیلی تاریک (نور %.0f)' % m['lum'])); pen += 1.5
    elif m['lum'] > 222 or m['hi'] > 0.12:
        iss.append(('bad', 'سوخته / خیلی روشن (نور %.0f)' % m['lum'])); pen += 1.5
    want = (9, 16) if aspect == '9:16' else (16, 9)
    r = m['w'] / float(m['h'] or 1)
    if abs(r - want[0] / float(want[1])) > 0.08:
        iss.append(('warn', 'نسبت تصویر %dx%d است (باید %s باشد؛ برش می‌خورد)' % (m['w'], m['h'], aspect))); pen += 0.3
    if anchor and anchor.get('hist'):
        dd = hist_dist(m['hist'], anchor['hist'])
        if dd is not None and dd > 0.62:
            iss.append(('warn', 'رنگ و نور با برگه‌ی شخصیت فاصله دارد (%.2f)' % dd)); pen += 0.8
    return iss, pen


# ================================================================ CLIP (optional: only when the CLIP parts are installed)
def clip_sim(paths, ref):
    """cosine similarity of each image to the reference image (None = CLIP not available)"""
    if not opts().get('clip'):
        return None
    try:
        import sys
        E = sys.modules.get('engine')
        cm = E.clip_model() if E is not None else None
        if not cm:
            return None
        m, pre, tok, dev, torch = cm
        Image = _pil()[0]
        ims = [pre(Image.open(p).convert('RGB')).unsqueeze(0) for p in [ref] + list(paths)]
        with torch.no_grad():
            v = m.encode_image(torch.cat(ims).to(dev)).float()
            v = v / v.norm(dim=-1, keepdim=True)
            s = (v[1:] @ v[0:1].T).squeeze(1).tolist()
        return [round(float(x), 3) for x in s]
    except Exception as e:
        log('clip', repr(e)[:160])
        return None


# ================================================================ the vision judge
JUDGE_SHOT = """You are the strict image QA judge of a faceless YouTube Shorts channel. The images are AI storyboard frames.
CHANNEL LOOK: a photorealistic cinematic scene; the character's head and face stay PHOTOREALISTIC and ONLY the eyes, eyebrows and
mouth are flat 2D cartoon stickers. Vertical {aspect}. NO text, letters, logos or watermarks in the image.
{kit}
{bible}
REFERENCES (in this order): {refs}
SHOT PROMPT: <<<{prompt}>>>
Then come {n} CANDIDATE image(s) (candidate 1 = the first image after the references).
Score every candidate 0-10 (10 = perfect, be strict; 6 = usable with flaws, below 5 = reject):
- identity: the SAME character as the character sheet: species, body shape, colours, markings, clothing, proportions (= prompt if no sheet)
- eyes / brows / mouth: each one drawn exactly as the FACE-STYLE KIT says and like the sheet (same size, outline, pupil, stroke)
- face_real: the head / face itself is photorealistic, not cartoonized
- style: same colour grade, light and realism as the style reference / the other references
- prompt: shows the action, camera, location and expression the prompt asks for
- artifacts: clean = 10 (no extra limbs or eyes, no melted parts, no text, no logo, no duplicated character)
- caption: a calm area (upper or lower third) where a one-word caption can sit without covering the face
- n_chars: how many characters are visible
For each candidate also write "fix": ONE precise English instruction (max 35 words) that, added to the prompt, would fix the worst
problem (e.g. "Pupils must be small solid black dots inside large white ovals; eyebrows thick black strokes; keep the orange stripes
on the back exactly as on the sheet."). Empty if nothing to fix.
Return ONLY JSON: {{"cands":[{{"c":1,"identity":0,"eyes":0,"brows":0,"mouth":0,"face_real":0,"style":0,"prompt":0,"artifacts":0,
"caption":0,"n_chars":1,"issue_fa":"one short Persian sentence: the main problem, or empty","fix":""}}],"best":1}}"""

JUDGE_SHEET = """You are the strict QA judge of a CHARACTER / LOCATION SHEET for a faceless YouTube Shorts channel. Every later image is
generated from this sheet, so it must be a perfect reference.
{kit}
KIND: {kind}. SHEET PROMPT: <<<{prompt}>>>
Then come {n} candidate sheet image(s).
Score 0-10 each:
- sheet: a clean reference: for a character ONE character only, consistent views, plain background, whole body visible; for a location an
  empty establishing view with clear light and no people
- eyes / brows / mouth: (character only, else 10) exactly as the FACE-STYLE KIT
- face_real: (character only, else 10) photorealistic head / face, not cartoonized
- prompt: matches the sheet prompt
- artifacts: clean = 10 (no text, no extra limbs, no logos, no melted parts)
Also for the best candidate: "locked_en": a precise English identity description (max 70 words) of what must stay identical in every shot
(species, colours, markings, clothing, proportions, the exact eyes / brows / mouth look) - or of the location's fixed features.
"fix": one English instruction (max 35 words) that would fix the worst problem of the best candidate (empty if none).
Return ONLY JSON: {{"cands":[{{"c":1,"sheet":0,"eyes":0,"brows":0,"mouth":0,"face_real":0,"prompt":0,"artifacts":0,
"issue_fa":"short Persian sentence or empty"}}],"best":1,"locked_en":"","fix":""}}"""

JUDGE_SET = """You see the CHARACTER SHEET first, then {n} storyboard frames of ONE Short (frame 1 = the first image after the sheet).
They must look like one film: the SAME character (identical identity), the SAME design of the cartoon eyes / eyebrows / mouth, the
same colour grade and realism.
{kit}
Find the frames that break the set. Return ONLY JSON: {{"outliers":[{{"f":1,"why_fa":"short Persian reason","fix":"one English instruction, max 35 words"}}],
"consistency":0}}  (consistency 0-10 for the whole set; empty outliers if all match)"""


def _b64(b):
    return ('image/jpeg', base64.b64encode(b).decode())


def _num(x, d=0.0):
    try:
        return max(0.0, min(10.0, float(x)))
    except (TypeError, ValueError):
        return d


def shot_score(j, pen=0.0):
    feat = (_num(j.get('eyes')) + _num(j.get('brows')) + _num(j.get('mouth'))) / 3.0
    s = (0.25 * _num(j.get('identity')) + 0.20 * feat + 0.15 * _num(j.get('style')) + 0.15 * _num(j.get('prompt'))
         + 0.15 * _num(j.get('artifacts')) + 0.05 * _num(j.get('caption')) + 0.05 * _num(j.get('face_real')))
    return round(max(0.0, s - pen), 2)


def hard_fails(j, o, has_char=True):
    f = []
    if has_char and _num(j.get('identity'), 10) < o['min_identity']:
        f.append('شخصیت با برگه فرق دارد')
    if has_char:
        for k, fa in (('eyes', 'چشم‌ها'), ('brows', 'ابروها'), ('mouth', 'دهان')):
            if _num(j.get(k), 10) < o['min_feature']:
                f.append('%s طبق کیت نیست' % fa)
        if _num(j.get('face_real'), 10) < o['min_face_real']:
            f.append('صورت کارتونی شده')
    if _num(j.get('artifacts'), 10) < o['min_artifacts']:
        f.append('ایراد تصویری (اندام اضافه / نوشته / لوگو)')
    return f


def judge(prompt_tpl, fmt, refs, cands):
    """refs [(label_text, jpeg)], cands [jpeg] -> dict. Raises RuntimeError (quota / key) - the caller defers, never passes."""
    AI = X['AI']
    images = [_b64(b) for _, b in refs] + [_b64(b) for b in cands]
    return AI.ask(prompt_tpl.format(**fmt), True, 0.1, 'fast', images=images, task='image_qc')


# ================================================================ project data
def _paths(pid):
    pj, p = X['PJ']._load(pid)
    d = os.path.join(p, '04_storyboard', 'qa')
    os.makedirs(d, exist_ok=True)
    return pj, p, d


def bible(pid):
    return _rj(os.path.join(_paths(pid)[2], 'bible.json'))


def report_images(pid):
    return _rj(os.path.join(_paths(pid)[2], 'qa_images.json'))


def _lumo_shot(x):
    """1.0.3: a shot that only carries Lumo's line never goes to an image engine (he is an overlay added in the edit;
    the storyboard merges such lines into the narrator shot - this is the defensive twin of core/lumoguard.skip_shot)"""
    return (str(x.get('speaker') or '').lower() == 'lumo' or bool(x.get('lumo_slot'))
            or bool(re.match(r"^[\s*_>#\-\"']*\(?\s*lumo\b\s*(?:\([^)\n]{0,30}\)|\[[^\]\n]{0,30}\]|,\s*[a-z ]{0,20})?\s*\)?\s*[*_]*\s*:", str(x.get('line') or ''), re.I)))


def _labels(res):
    """shots of the storyboard: label, prompt, uses the character, env label, hook order"""
    out = []
    for i, x in enumerate([x for x in res.get('shots') or [] if isinstance(x, dict) and x.get('image_prompt') and not _lumo_shot(x)]):
        lab = str(x.get('n') if x.get('n') not in (None, '') else i + 1).zfill(2)
        role = 'plate' if x.get('separate') or x.get('uses_character') is False else 'composite'
        out.append({'label': lab, 'prompt': (x.get('bg_image_prompt') if role == 'plate' else None) or x['image_prompt'],
                    'role': role, 'char': role == 'composite', 'support': x.get('static_support') or [],
                    'env': re.split(r'[\s(]', str(x.get('env') or '').strip())[0], 'i': i})
    return out


def shot_judge_template(shot):
    if shot['role'] != 'plate':
        return JUDGE_SHOT
    return """Judge the clean background plate BEFORE animation. Vertical {aspect}.
All lead characters and independently animated actors MUST be absent. A stationary supporting actor is allowed
only if explicitly requested in the prompt. Follow its camera, light, environment, foreground and blocking space.
Do not grade the identity, eyes, expression or pose of a missing lead.
Prompt: {prompt}
References (before candidates): {refs}
For the {n} candidates give each a 0–10 score for style, prompt, artifacts and caption space. Identify whether a lead is visible
and whether there is an undescribed actor. A visible lead or undescribed actor makes the plate unusable.
Return only JSON: {{"cands":[{{"c":1,"style":0,"prompt":0,"artifacts":0,"caption":0,"lead_visible":false,
"unexpected_actor":false,"n_chars":0,"issue_fa":"","fix":""}}],"best":1}}"""


def _items(sid):
    """label -> (job, item) of the newest robot job that has the label (refs included)"""
    PJ = X['PJ']
    PJ.mv_data(force=True)
    by = {}
    for job in PJ.flow_jobs(sid):
        for it in job.get('items') or []:
            lab = str(it.get('label') or '')
            lab = lab.zfill(2) if lab.isdigit() else lab
            if lab not in by:
                by[lab] = (job, it)
    return by


def _files(job, it):
    out = []
    for f in it.get('files') or []:
        fp = f if os.path.isabs(f) else os.path.join(job.get('out') or '', f)
        if os.path.isfile(fp):
            out.append((f, fp))
    return out


def _own_image(p, label):
    sd = os.path.join(p, '04_storyboard', 'shots')
    key = 'shot_%02d' % int(label) if label.isdigit() else label
    for ext in ('.png', '.jpg', '.jpeg', '.webp'):
        fp = os.path.join(sd, key + ext)
        if os.path.isfile(fp):
            return fp
    return ''


# ================================================================ Flow credits (per day)
def _credits():
    p = os.path.join(qa_home(), 'credits.json')
    d = _rj(p)
    day = time.strftime('%Y-%m-%d')
    if d.get('day') != day:
        d = {'day': day, 'used': 0}
    return p, d


def credits_left():
    o = opts()
    _, d = _credits()
    return max(0, int(o['flow_daily']) - int(d.get('used') or 0))


def credits_use(n):
    with LOCK:
        p, d = _credits()
        d['used'] = int(d.get('used') or 0) + int(n)
        _wj(p, d)


def _gem_ready():
    return bool(((X['mv_cfg']() or {}).get('gem_url') or '').strip())


def _engine_for(rnd, base):
    """round 1: the usual engine; then switch between Flow and the Gemini app (only if the Gemini app is set up)"""
    base = base if base in ('flow', 'gemini') else 'flow'
    alt = 'gemini' if base == 'flow' else 'flow'
    if alt == 'gemini' and not _gem_ready():
        return base
    return base if rnd % 2 == 1 else alt


# ================================================================ the image pipeline
def img_state(pid):
    r = dict(RUNS.get(pid) or {})
    r.pop('stop', None)
    rep = report_images(pid)
    return {'ok': True, 'run': r, 'report': rep, 'kit': _kit_pub(), 'bible': bible(pid), 'credits_left': credits_left(),
            'opts': opts(), 'pil': bool(_pil())}


def img_start(pid, mode='full'):
    with LOCK:
        if (RUNS.get(pid) or {}).get('running'):
            return {'ok': False, 'err': 'busy'}
        RUNS[pid] = {'running': True, 'mode': mode, 'msg': 'شروع…', 'phase': 'start', 'at': time.time(), 'stop': False, 'err': ''}
    threading.Thread(target=_img_thread, args=(pid, mode), daemon=True).start()
    return {'ok': True}


def img_stop(pid):
    r = RUNS.get(pid)
    if r:
        r['stop'] = True
    return {'ok': True}


def _img_thread(pid, mode):
    r = RUNS[pid]
    try:
        out = run_images(pid, mode, lambda m: r.update(msg=m), lambda: r.get('stop'))
        r.update(result={k: out.get(k) for k in ('status', 'summary', 'flags', 'deferred')}, msg=out.get('summary') or '')
    except Exception as e:
        r['err'] = str(e)[:300]
        log('image qa failed', repr(e))
    finally:
        r['running'] = False
        r['end'] = time.time()
        try:
            X['inval'](pid)
        except Exception:
            pass


class Deferred(Exception):
    pass


def _wait_robot(say, stopped, limit=3 * 3600):
    t0 = time.time()
    time.sleep(2)
    while time.time() - t0 < limit:
        if stopped():
            raise InterruptedError()
        f = core('/api/flow/state', None, 8) or {}
        j = f.get('job') or {}
        dn = sum(1 for i in j.get('items') or [] if i.get('status') == 'done')
        say('ساخت دوباره: %s · %d از %d' % (f.get('msg_fa') or f.get('status') or '', dn, len(j.get('items') or [])))
        if f.get('status') in ('need_login', 'teach'):
            say('منتظر ورود تو در Chrome روبات تصویر…')
        if not f.get('running'):
            return f
        time.sleep(4)
    raise RuntimeError('robot_timeout')


def run_images(pid, mode='full', say=None, stopped=None):
    """mode full = check + regenerate + gate 2; check = only judge (no new images)"""
    say = say or (lambda m: None)
    stopped = stopped or (lambda: False)
    o = opts()
    pj, p, qd = _paths(pid)
    c = X['CUT'].ctx_of(pid)
    sid, res = c['sid'], c['res'] or {}
    aspect = '9:16' if c['fmt'] != 'long' else '16:9'
    shots = _labels(res)
    if sid is None or not shots:
        raise RuntimeError('noboard')
    rp = os.path.join(qd, 'qa_images.json')
    rep = _rj(rp) or {}
    rep.setdefault('shots', {})
    rep.setdefault('sheets', {})
    rep['started'] = time.time()
    rep['deferred'] = ''
    k = kit()
    ktxt = kit_text(k)
    kit_ref = [('the FACE-STYLE KIT reference (how eyes / brows / mouth must look)', _jpeg(k['img_path'], 512))] if k['has_img'] else []
    kit_ref = [x for x in kit_ref if x[1]]
    base_engine = (X['mv_cfg']() or {}).get('img_engine') or 'auto'
    base_engine = 'gemini' if base_engine == 'gemini' else 'flow'

    def save():
        rep['at'] = time.time()
        _wj(rp, rep)

    # ------------------------------------------------ Gate 0: the sheets
    by = _items(sid)
    if not any(_files(*by[s['label']]) for s in shots if s['label'] in by) and not any(_own_image(p, s['label']) for s in shots):
        raise RuntimeError('noimages')
    bib = bible(pid)
    bib.setdefault('envs', {})
    sheets = [('00', 'character', res.get('character_sheet_prompt') or '')] if res.get('character_sheet_prompt') else []
    for kk, e in enumerate([e for e in res.get('environments') or [] if isinstance(e, dict) and e.get('sheet_prompt')]):
        raw = str(e.get('id') or '')
        sheets.append((raw if re.match(r'^E\d{1,2}$', raw) else 'E%d' % (kk + 1), 'location', e['sheet_prompt']))
    for lab, kind, prompt in sheets:
        if stopped():
            raise InterruptedError()
        if lab not in by:
            continue
        say('دروازه‌ی ۰: برگه‌ی %s' % ('شخصیت' if kind == 'character' else 'محیط ' + lab))
        rec = rep['sheets'].setdefault(lab, {'kind': kind, 'rounds': 0, 'cands': {}})
        for rnd in range(0, o['max_rounds'] + 1):
            job, it = _items(sid).get(lab, by[lab])
            fs = _files(job, it)
            todo = [(f, fp) for f, fp in fs if f not in rec['cands']]
            if todo:
                try:
                    v = judge(JUDGE_SHEET, {'kit': ktxt if kind == 'character' else '', 'kind': kind, 'prompt': prompt[:1500],
                                            'n': len(todo[:o['judge_cands']])}, kit_ref if kind == 'character' else [],
                              [_jpeg(fp) for _, fp in todo[:o['judge_cands']]])
                except RuntimeError as e:
                    rep['deferred'] = 'judge:' + str(e)[:80]
                    save()
                    raise Deferred('داور تصویر امروز در دسترس نیست (%s)؛ فردا ادامه می‌دهم' % X['AI'].err_fa(e))
                for x in (v.get('cands') or [])[:len(todo)]:
                    ci = int(_num(x.get('c'), 1)) - 1
                    if not 0 <= ci < len(todo):
                        continue
                    m = metrics(todo[ci][1])
                    li, pen = local_verdict(m, None, aspect)
                    j = dict(x)
                    j['identity'] = j.get('sheet')
                    j['style'] = 10
                    j['caption'] = 10
                    sc = shot_score(j, pen)
                    hf = hard_fails({**j, 'identity': j.get('sheet')}, o, kind == 'character')
                    if _num(j.get('sheet')) < 6:
                        hf.append('برگه‌ی مرجع تمیز نیست')
                    rec['cands'][todo[ci][0]] = {'score': sc, 'j': {kk2: x.get(kk2) for kk2 in ('sheet', 'eyes', 'brows', 'mouth', 'face_real', 'prompt', 'artifacts')},
                                                 'issue_fa': str(x.get('issue_fa') or '')[:200], 'hard': hf, 'local': li, 'm': _mpub(m),
                                                 'path': todo[ci][1]}
                if v.get('locked_en') and kind == 'character':
                    rec['locked_en'] = str(v['locked_en'])[:700]
                rec['fix'] = str(v.get('fix') or '')[:300]
            best = _best(rec['cands'])
            rec['best'] = best
            ok = bool(best and rec['cands'][best]['score'] >= o['pass'] and not rec['cands'][best]['hard'])
            rec['s'] = 'ok' if ok else ('flag' if rnd >= o['max_rounds'] else 'bad')
            save()
            if ok or mode != 'full' or rnd >= o['max_rounds'] or not fs:
                break
            fix = rec.get('fix') or ''
            newp = _fix_prompt(prompt, fix, ktxt if kind == 'character' else '', '')
            if not _regen(job, [lab], {lab: newp}, rnd + 1, base_engine, rep, say, stopped, save):
                break
            rec['rounds'] = rnd + 1
        if rec.get('best'):
            _apply_pick(sid, lab, rec['best'])
            if kind == 'character':
                bp = rec['cands'][rec['best']]['path']
                m = metrics(bp)
                bib['char'] = {'label': '00', 'file': bp, 'locked_en': rec.get('locked_en') or prompt[:600], 'score': rec['cands'][rec['best']]['score']}
                bib['anchor'] = {'hist': m.get('hist'), 'lum': m.get('lum'), 'sat': m.get('sat'), 'from': 'sheet'}
            else:
                bib['envs'][lab] = {'file': rec['cands'][rec['best']]['path']}
    bib['at'] = time.time()
    _wj(os.path.join(qd, 'bible.json'), bib)
    locked = (bib.get('char') or {}).get('locked_en') or ''
    sheet_jpg = _jpeg(bib['char']['file'], 512) if bib.get('char') and os.path.isfile(bib['char']['file']) else None

    # ------------------------------------------------ Gate 1 (+ regeneration)
    order = sorted(shots, key=lambda s: (0 if s['i'] < o['hook_shots'] else 1, s['i']))
    style_ref = None
    for rnd in range(0, o['max_rounds'] + 1):
        if stopped():
            raise InterruptedError()
        by = _items(sid)
        fails = []
        for s in order:
            lab = s['label']
            rec = rep['shots'].setdefault(lab, {'rounds': 0, 'cands': {}})
            if rec.get('role') != s['role']:
                rec.clear()
                rec.update(role=s['role'], rounds=0, cands={})
            own = _own_image(p, lab)
            if own and s['role'] == 'plate':
                import live
                if live._is_preview(p, own):
                    own = ''
            rec['own'] = bool(own)
            if lab in by:
                job, it = by[lab]
                fs = _files(job, it)
            else:
                job, it, fs = None, None, []
            if own:
                fs = [('own:' + os.path.basename(own), own)]
            todo = [(f, fp) for f, fp in fs if f not in rec['cands']]
            if todo:
                say('دروازه‌ی ۱: شات %s (%d تصویر تازه)' % (lab, len(todo)))
                refs = []
                if sheet_jpg and s['char']:
                    refs.append(('the CHARACTER SHEET', sheet_jpg))
                refs += kit_ref if s['char'] else []
                env = bib['envs'].get(s['env']) if s['env'] else None
                if env and os.path.isfile(env['file']):
                    ej = _jpeg(env['file'], 448)
                    if ej:
                        refs.append(('the LOCATION PLATE ' + s['env'], ej))
                if style_ref and style_ref[0] != lab:
                    refs.append(('the STYLE REFERENCE (an approved frame of this Short)', style_ref[1]))
                for a in range(0, len(todo), o['judge_cands']):
                    part = todo[a:a + o['judge_cands']]
                    try:
                        v = judge(shot_judge_template(s), {'aspect': aspect, 'kit': ktxt if s['char'] else '', 'n': len(part),
                                               'prompt': (s['prompt'] + (' | Allowed stationary actors: ' + str(s['support'])[:450] if s['support'] else ''))[:2200],
                                               'bible': ('LOCKED CHARACTER (must stay identical): ' + locked) if (locked and s['char']) else '',
                                               'refs': ', '.join(t for t, _ in refs) or 'none (judge prompt and cleanliness only)'},
                                  refs, [_jpeg(fp) for _, fp in part])
                    except RuntimeError as e:
                        rep['deferred'] = 'judge:' + str(e)[:80]
                        save()
                        raise Deferred('داور تصویر امروز در دسترس نیست (%s)؛ فردا ادامه می‌دهم' % X['AI'].err_fa(e))
                    sims = clip_sim([fp for _, fp in part], bib['char']['file']) if (bib.get('char') and s['char']) else None
                    for x in (v.get('cands') or [])[:len(part)]:
                        ci = int(_num(x.get('c'), 1)) - 1
                        if not 0 <= ci < len(part):
                            continue
                        f, fp = part[ci]
                        m = metrics(fp)
                        li, pen = local_verdict(m, bib.get('anchor'), aspect)
                        if not s['char']:
                            x = {**x, 'identity': x.get('prompt'), 'eyes': 10, 'brows': 10, 'mouth': 10, 'face_real': 10}
                        sim = sims[ci] if sims and ci < len(sims) else None
                        if sim is not None and sim < 0.62:
                            li.append(('warn', 'شباهت CLIP به برگه کم است (%.2f)' % sim))
                            pen += 0.6
                        hard = hard_fails(x, o, s['char'])
                        if s['role'] == 'plate' and (x.get('lead_visible') is True or x.get('unexpected_actor') is True
                                                     or (not s['support'] and _num(x.get('n_chars')) > 0)):
                            hard.append('بازیگر متحرک یا شخصیت خارج از طرح در پس‌زمینه دیده می‌شود')
                        rec['cands'][f] = {'score': shot_score(x, pen), 'hard': hard,
                                           'j': {kk2: x.get(kk2) for kk2 in ('identity', 'eyes', 'brows', 'mouth', 'face_real', 'style', 'prompt', 'artifacts', 'caption', 'n_chars')},
                                           'issue_fa': str(x.get('issue_fa') or '')[:200], 'fix': str(x.get('fix') or '')[:300], 'local': li,
                                           'm': _mpub(m), 'path': fp, 'clip': sim, 'round': rec['rounds'], 'at': time.time()}
                save()
            # duplicates across shots (the same picture used for two different shots)
            best = _best(rec['cands'])
            rec['best'] = best
            if best:
                b = rec['cands'][best]
                ok = b['score'] >= o['pass'] and not b['hard']
                rec['s'] = 'ok' if ok else ('flag' if (rec['rounds'] >= o['max_rounds'] or own or job is None) else 'bad')
                rec['score'] = b['score']
                if ok and style_ref is None and s['char']:
                    sj = _jpeg(b['path'], 448)
                    style_ref = (lab, sj) if sj else None
                if not ok and not own and job is not None and rec['rounds'] < o['max_rounds']:
                    fails.append((s, job, b))
            else:
                rec['s'] = 'none'
        _dupes(rep)
        save()
        if mode != 'full' or not fails:
            break
        # ---- regenerate the failing shots (hook shots first, inside today's credits)
        groups = {}
        for s, job, b in fails:
            groups.setdefault(job['id'], (job, []))[1].append((s, b))
        did = False
        for jid, (job, lst) in groups.items():
            lst.sort(key=lambda sb: (0 if sb[0]['i'] < o['hook_shots'] else 1, sb[0]['i']))
            labs, prompts = [], {}
            for s, b in lst:
                rec = rep['shots'][s['label']]
                newp = _fix_prompt(s['prompt'], b.get('fix') or '', ktxt if s['char'] else '', locked if s['char'] else '')
                labs.append(s['label'])
                prompts[s['label']] = newp
            r_ = max(rep['shots'][l]['rounds'] for l in labs) + 1
            if _regen(job, labs, prompts, r_, base_engine, rep, say, stopped, save):
                for l in labs:
                    if l in (rep.get('_last_regen') or []):
                        rep['shots'][l]['rounds'] += 1
                did = True
        if not did:
            break

    # ------------------------------------------------ pick the best of every shot
    for s in shots:
        rec = rep['shots'].get(s['label']) or {}
        if rec.get('best') and not rec.get('own') and not rec['best'].startswith('own:'):
            _apply_pick(sid, s['label'], rec['best'], p)

    # ------------------------------------------------ Gate 2: the set side by side
    if o['gate2'] and sheet_jpg and mode in ('full', 'check'):
        chosen = [(s['label'], rep['shots'][s['label']]['cands'][rep['shots'][s['label']]['best']]['path'])
                  for s in shots if s['char'] and (rep['shots'].get(s['label']) or {}).get('best')]
        outl = []
        if len(chosen) >= 3:
            say('دروازه‌ی ۲: یکدستی کل مجموعه (%d شات)' % len(chosen))
            try:
                for a in range(0, len(chosen), 8):
                    part = chosen[a:a + 8]
                    v = judge(JUDGE_SET, {'n': len(part), 'kit': ktxt}, [('sheet', sheet_jpg)], [_jpeg(fp, 384) for _, fp in part])
                    rep['set_consistency'] = _num(v.get('consistency'))
                    for x in v.get('outliers') or []:
                        fi = int(_num(x.get('f'), 0)) - 1
                        if 0 <= fi < len(part):
                            outl.append({'label': part[fi][0], 'why_fa': str(x.get('why_fa') or '')[:200], 'fix': str(x.get('fix') or '')[:300]})
            except RuntimeError as e:
                rep['gate2_err'] = X['AI'].err_fa(e)
            # local colour outliers (mean + 2 sd of the distance to the set's average histogram)
            hs = [(lab, (rep['shots'][lab]['cands'][rep['shots'][lab]['best']].get('m') or {}).get('hist')) for lab, _ in chosen]
            hs = [(l, h) for l, h in hs if h]
            if len(hs) >= 4:
                avg = [sum(h[i] for _, h in hs) / len(hs) for i in range(64)]
                ds = [(l, hist_dist(h, avg)) for l, h in hs]
                mu = sum(d for _, d in ds) / len(ds)
                sd = math.sqrt(sum((d - mu) ** 2 for _, d in ds) / len(ds))
                for l, d in ds:
                    if d > mu + 2 * sd and d > 0.35 and not any(x['label'] == l for x in outl):
                        outl.append({'label': l, 'why_fa': 'رنگ و نور این شات با بقیه‌ی مجموعه فرق دارد', 'fix': 'Match the colour grade, light direction and realism of the reference images exactly.'})
            rep['outliers'] = outl
            save()
            if mode == 'full' and outl:
                by = _items(sid)
                groups = {}
                for x in outl:
                    rec = rep['shots'].get(x['label']) or {}
                    if rec.get('own') or rec.get('rounds', 0) >= o['max_rounds'] or x['label'] not in by:
                        rec['s'] = 'flag' if rec else 'flag'
                        rec['set_issue'] = x['why_fa']
                        continue
                    s = next(s for s in shots if s['label'] == x['label'])
                    job = by[x['label']][0]
                    groups.setdefault(job['id'], (job, {}))[1][x['label']] = _fix_prompt(s['prompt'], x['fix'], ktxt, locked)
                    rec['set_issue'] = x['why_fa']
                for jid, (job, prompts) in groups.items():
                    r_ = max(rep['shots'][l]['rounds'] for l in prompts) + 1
                    if _regen(job, list(prompts), prompts, r_, base_engine, rep, say, stopped, save):
                        by2 = _items(sid)
                        for l in prompts:
                            rec = rep['shots'][l]
                            rec['rounds'] += 1
                            j2, it2 = by2.get(l, (None, None))
                            new = [(f, fp) for f, fp in (_files(j2, it2) if j2 else []) if f not in rec['cands']]
                            if new:      # judge the new ones with the same shot judge, prefer them only if not worse
                                s = next(s for s in shots if s['label'] == l)
                                try:
                                    v = judge(JUDGE_SHOT, {'aspect': aspect, 'kit': ktxt, 'n': len(new[:3]), 'prompt': s['prompt'][:1500],
                                                           'bible': 'LOCKED CHARACTER (must stay identical): ' + locked if locked else '',
                                                           'refs': 'the CHARACTER SHEET'}, [('sheet', sheet_jpg)], [_jpeg(fp) for _, fp in new[:3]])
                                    for x in (v.get('cands') or [])[:3]:
                                        ci = int(_num(x.get('c'), 1)) - 1
                                        if 0 <= ci < len(new[:3]):
                                            m = metrics(new[ci][1])
                                            li, pen = local_verdict(m, bib.get('anchor'), aspect)
                                            rec['cands'][new[ci][0]] = {'score': shot_score(x, pen) + 0.3, 'hard': hard_fails(x, o, True), 'j': x, 'path': new[ci][1],
                                                                        'issue_fa': str(x.get('issue_fa') or '')[:200], 'local': li, 'm': _mpub(m), 'round': rec['rounds'], 'set_fix': True}
                                except RuntimeError as e:
                                    rep['gate2_err'] = X['AI'].err_fa(e)
                            rec['best'] = _best(rec['cands'])
                            b = rec['cands'][rec['best']]
                            rec['s'] = 'ok' if (b['score'] >= o['pass'] and not b['hard']) else 'flag'
                            rec['score'] = b['score']
                            _apply_pick(sid, l, rec['best'], p)
                save()

    # ------------------------------------------------ summary
    vals = [rep['shots'][s['label']] for s in shots if s['label'] in rep['shots']]
    n_ok = sum(1 for r in vals if r.get('s') == 'ok')
    flags = [s['label'] for s in shots if (rep['shots'].get(s['label']) or {}).get('s') in ('flag', 'bad')]
    none = [s['label'] for s in shots if (rep['shots'].get(s['label']) or {}).get('s') in (None, 'none')]
    rep['status'] = 'deferred' if rep.get('deferred') else ('ok' if not flags and not none else 'flag')
    rep['flags'] = flags
    rep['missing'] = none
    rep['summary'] = '%d از %d شات قبول' % (n_ok, len(shots)) + (' · علامت‌دار: ' + '، '.join(flags) if flags else '') + \
                     (' · بدون تصویر: ' + '، '.join(none) if none else '') + \
                     (' · یکدستی مجموعه %.1f/10' % rep['set_consistency'] if rep.get('set_consistency') is not None else '')
    rep['n'] = len(shots)
    rep['n_ok'] = n_ok
    rep.pop('_last_regen', None)
    save()
    station_write(pid, 'images', {'s': 'ok' if rep['status'] == 'ok' else 'warn', 'score': round(sum(r.get('score') or 0 for r in vals) / max(1, len(vals)), 2),
                                  'items': [{'t': 'شات %s' % l, 's': 'warn', 'v': ((rep['shots'][l]['cands'].get(rep['shots'][l].get('best') or '') or {}).get('issue_fa') or rep['shots'][l].get('set_issue') or 'به حد قبولی نرسید'),
                                             'fix': 'در استوری‌بورد تصویر دیگری انتخاب کن یا تصویر خودت را بگذار'} for l in flags],
                                  'summary': rep['summary']})
    return rep


def _mpub(m):
    return {k: m.get(k) for k in ('w', 'h', 'blur', 'lum', 'sat', 'hi', 'lo', 'hist', 'dhash')} if m and m.get('ok') else {}


def _best(cands):
    if not cands:
        return None
    return max(cands, key=lambda f: (not cands[f]['hard'], cands[f]['score']))


def _dupes(rep):
    seen = []
    for lab, rec in sorted(rep['shots'].items()):
        b = rec.get('best')
        h = ((rec.get('cands') or {}).get(b) or {}).get('m', {}).get('dhash') if b else None
        if not h:
            continue
        for l2, h2 in seen:
            if ham(h, h2) <= 5:
                rec['dupe_of'] = l2
                rec['cands'][b].setdefault('local', []).append(['warn', 'تقریباً همان تصویر شات %s است' % l2])
                break
        seen.append((lab, h))


def _fix_prompt(prompt, fix, ktxt, locked):
    base = re.sub(r'\s*\[QA\].*$', '', prompt or '', flags=re.S).strip()
    add = []
    if locked:
        add.append('LOCKED CHARACTER - identical to the character sheet: ' + locked)
    if ktxt:
        add.append(ktxt)
    if fix:
        add.append('FIX: ' + fix)
    add.append('Keep the exact style, colour grade and realism of the reference images. No text, no letters, no logos.')
    return (base + ' [QA] ' + ' '.join(add))[:3800]


def _regen(job, labels, prompts, rnd, base_engine, rep, say, stopped, save):
    """one regeneration round for some labels of one robot job (credits, engine switch, wait). -> True if images were made"""
    o = opts()
    eng = _engine_for(rnd, base_engine)
    per = max(1, int(job.get('per') or 1))
    need = len(labels) * per * int(o['flow_cost'])
    if eng == 'flow':
        left = credits_left()
        if left < need:
            if _gem_ready():
                eng = 'gemini'
            else:
                fit = max(0, left // max(1, per * int(o['flow_cost'])))
                if fit == 0:
                    rep['deferred'] = 'credits'
                    save()
                    raise Deferred('اعتبار امروز Flow تمام شد؛ بقیه‌ی شات‌ها فردا دوباره ساخته می‌شوند (اول شات‌های هوک)')
                labels = labels[:fit]
                prompts = {l: prompts[l] for l in labels}
                need = len(labels) * per * int(o['flow_cost'])
    f = core('/api/flow/state', None, 8) or {}
    t0 = time.time()
    while f.get('running'):
        if stopped():
            raise InterruptedError()
        say('روبات تصویر مشغول کار دیگری است؛ صبر می‌کنم…')
        time.sleep(5)
        f = core('/api/flow/state', None, 8) or {}
        if time.time() - t0 > 2 * 3600:
            raise RuntimeError('robot_busy')
    say('ساخت دوباره‌ی %s (دور %d، %s)' % ('، '.join(labels), rnd, 'Flow' if eng == 'flow' else 'اپ Gemini'))
    r = core('/api/flow/redo', {'job': job['id'], 'labels': labels, 'prompts': prompts, 'engine': eng}, 20)
    if isinstance(r, dict) and r.get('error'):
        log('redo failed', r.get('error'))
        rep.setdefault('errors', []).append('redo %s: %s' % (','.join(labels), r.get('error')))
        save()
        return False
    if eng == 'flow':
        credits_use(need)
    rep['_last_regen'] = labels
    rep.setdefault('regen_log', []).append({'at': time.time(), 'labels': labels, 'round': rnd, 'engine': eng})
    save()
    _wait_robot(say, stopped)
    return True


def _apply_pick(sid, label, f, p=None):
    """make the chosen image the one the robot / the edit uses (the episode folder copy too, kept in _old_qa)"""
    try:
        by = _items(sid)
        if label not in by:
            return
        job, it = by[label]
        if f not in (it.get('files') or []):
            return
        if it.get('pick') != f:
            core('/api/flow/pick', {'job': job['id'], 'label': it['label'], 'f': f}, 10)
        epd = X['PJ'].mv_ep_dir(sid)
        if epd and label.isdigit():
            key = 'shot_%02d' % int(label)
            src = f if os.path.isabs(f) else os.path.join(job.get('out') or '', f)
            for old in glob.glob(os.path.join(epd, 'images', key + '.*')):
                if os.path.getsize(old) == os.path.getsize(src):
                    continue
                od = os.path.join(epd, 'images', '_old_qa')
                os.makedirs(od, exist_ok=True)
                shutil.move(old, os.path.join(od, '%s_%s%s' % (key, time.strftime('%Y%m%d_%H%M%S'), os.path.splitext(old)[1])))
                shutil.copyfile(src, os.path.join(epd, 'images', key + os.path.splitext(src)[1].lower()))
    except Exception as e:
        log('apply pick', label, repr(e)[:200])


def board_badges(pid):
    """label -> {s, score, issue} for the storyboard cards"""
    rep = report_images(pid)
    out = {}
    for lab, rec in (rep.get('shots') or {}).items():
        b = (rec.get('cands') or {}).get(rec.get('best') or '') or {}
        out[lab] = {'s': rec.get('s'), 'score': rec.get('score'), 'rounds': rec.get('rounds', 0), 'issue': b.get('issue_fa') or rec.get('set_issue') or '',
                    'hard': b.get('hard') or [], 'local': [x[1] for x in b.get('local') or []][:3], 'dupe': rec.get('dupe_of') or ''}
    for lab, rec in (rep.get('sheets') or {}).items():
        b = (rec.get('cands') or {}).get(rec.get('best') or '') or {}
        out[lab] = {'s': rec.get('s'), 'score': b.get('score'), 'rounds': rec.get('rounds', 0), 'issue': b.get('issue_fa') or '', 'hard': b.get('hard') or []}
    return out


# ================================================================ station gates (10.3)
def _report_path(pid):
    pj, p = X['PJ']._load(pid)
    return os.path.join(p, '10_export', '%s_qa.json' % pid.split('_', 1)[0])


def report(pid):
    r = _rj(_report_path(pid))
    r.setdefault('stations', {})
    return r


def station_write(pid, k, d):
    with LOCK:
        r = report(pid)
        d['at'] = time.time()
        r['stations'][k] = d
        ss = [v.get('s') for v in r['stations'].values()]
        r['overall'] = 'bad' if 'bad' in ss else ('warn' if 'warn' in ss or 'pending' in ss else 'ok')
        r['v'] = 1
        _wj(_report_path(pid), r)
        try:
            _txt(pid, r)
        except Exception:
            pass
    return r


NAMES = {'script': 'اسکریپت', 'images': 'تصویرها', 'voice': 'صدا', 'edit': 'تدوین', 'output': 'خروجی'}


def _txt(pid, r):
    L = ['گزارش QA - %s' % pid, '=' * 40]
    for k in ('script', 'images', 'voice', 'edit', 'output'):
        v = r['stations'].get(k)
        if not v:
            continue
        L.append('\n[%s] %s %s' % (NAMES[k], {'ok': '✔', 'warn': '⚠', 'bad': '✖', 'pending': '…'}.get(v.get('s'), '?'), v.get('summary') or ''))
        for f in v.get('fixed') or []:
            L.append('  ✓ خودکار درست شد: ' + f)
        for it in v.get('items') or []:
            if it.get('s') != 'ok':
                L.append('  - %s: %s%s' % (it.get('t'), it.get('v') or '', (' → ' + it['fix']) if it.get('fix') else ''))
    with open(_report_path(pid)[:-5] + '.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')


def _sig(*parts):
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:16]


def gate(pid, station, s=None, say=None):
    """called by the autopilot after a station. -> {'s': ok|warn|bad|pending, 'msg', 'need'}"""
    say = say or (lambda m: None)
    o = opts()
    if station == 'board':
        if not o['images']:
            return {'s': 'ok', 'msg': 'QA تصویر خاموش است'}
        say('QA تصویرها: برگه‌ها، هر شات، یکدستی مجموعه…')
        try:
            rep = run_images(pid, 'full', say, lambda: bool((X['auto_run'](pid) or {}).get('stop')))
        except Deferred as e:
            return {'s': 'pending', 'msg': str(e), 'retry': True}
        except RuntimeError as e:
            if str(e) in ('noboard', 'noimages'):
                return {'s': 'warn', 'msg': 'QA تصویر: استوری‌بورد یا تصویری از روبات نیست (تصویرهای خودت فقط بررسی می‌شوند)'}
            raise
        return {'s': 'ok' if rep['status'] == 'ok' else 'warn', 'msg': 'QA تصویر: ' + rep['summary']}
    if not o['stations']:
        return {'s': 'ok', 'msg': ''}
    fn = {'script': gate_script, 'analyze': gate_voice, 'lumo': gate_edit, 'qc': gate_output}.get(station)
    if not fn:
        return {'s': 'ok', 'msg': ''}
    return fn(pid, say, o)


# ---------------------------------------------------------------- script
CURSES = r"\b(fuck\w*|shit\w*|bitch\w*|bastard\w*|asshole\w*|damn\w*|crap)\b"


def script_checks(c, o):
    txt = c['script'] or ''
    res = c['res'] or {}
    short = c['fmt'] != 'long'
    items = []

    def add(k, t, s, v, fix='', auto=''):
        items.append({'k': k, 't': t, 's': s, 'v': v, 'fix': fix, 'auto': auto})
    spoken = re.sub(r'(?mi)^\s*(LUMO|NARRATOR|N)\s*:\s*', '', HANDS.strip_stage(txt))
    spoken = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', spoken)
    words = re.findall(r"[A-Za-z0-9']+", spoken)
    nw = len(words)
    lo, hi = (150, 240) if short else (1200, 1900)
    add('len', 'طول متن', 'ok' if lo <= nw <= hi else ('warn' if lo * 0.85 <= nw <= hi * 1.1 else 'bad'),
        '%d کلمه (هدف %d تا %d)' % (nw, lo, hi), 'کوتاه / بلندتر شود', 'pace')
    first = next((ln.strip() for ln in txt.splitlines() if ln.strip()), '')
    first = re.sub(r'^\s*\w+\s*:\s*', '', first)
    fw = len(re.findall(r"[A-Za-z0-9']+", first))
    hook_bits = sum([bool(re.search(r'\byou\b', first, re.I)), bool(re.search(r'\d|one|two|three|ten|hundred|thousand|million', first, re.I)),
                     bool(re.search(r'\b(never|worst|only|most|deadliest|smallest|biggest|impossible)\b', first, re.I))])
    hs = 'ok' if (fw <= 14 and hook_bits >= 1) else ('warn' if fw <= 20 else 'bad')
    add('hook', 'هوک (جمله‌ی اول)', hs, '«%s» · %d کلمه' % (first[:90], fw), 'جمله‌ی اول کوتاه (زیر ۱۲ کلمه) و با وعده‌ی عنوان', 'hook_echo')
    cl = res.get('claims') or []
    bad = [x for x in cl if isinstance(x, dict) and x.get('status') in ('unsupported', 'contradicted')]
    part = [x for x in cl if isinstance(x, dict) and x.get('status') == 'partial']
    if cl:
        add('facts', 'درستی ادعاها', 'bad' if bad else ('warn' if part else 'ok'),
            '%d ادعا · رد: %d · نیمه: %d' % (len(cl), len(bad), len(part)), 'ادعاهای رد شده اصلاح یا حذف شوند', 'facts')
    else:
        add('facts', 'درستی ادعاها', 'warn', 'فکت‌چکی برای این متن ثبت نشده', 'متن از نویسنده‌ی Trilomo بیاید یا داوری فکت را بزن', '')
    lint = []
    try:
        import sys
        SK = sys.modules.get('skill')
        if SK is not None:
            lint = SK.lint(txt)
    except Exception:
        lint = []
    if not lint:
        for ph in ('dive into', 'journey', 'fascinating', 'buckle up', 'mind-blowing', 'did you know', 'in this video', 'let\'s explore', 'uncover'):
            if ph in txt.lower():
                lint.append({'phrase': ph})
    add('tone', 'لحن (بدون عبارت‌های AI)', 'ok' if not lint else ('warn' if len(lint) <= 1 else 'bad'),
        'تمیز' if not lint else 'عبارت‌ها: ' + '، '.join(dict.fromkeys(x['phrase'] for x in lint[:6])), 'خشک و کوتاه، بدون کلیشه', 'tone')
    if short:
        nl = len(re.findall(r'(?mi)^\s*LUMO\s*:', txt))
        add('lumo', 'لومو ۲ تا ۳ بار', 'ok' if o['lumo_min'] <= nl <= o['lumo_max'] else 'warn', '%d جمله‌ی لومو' % nl, 'لومو در هر Short ۲ تا ۳ بار', 'lumo_rules')
        if HANDS.is_stage(txt) or any(HANDS.is_stage(ln) for ln in txt.splitlines()):      # 1.3.5: the Narrator's hand
            hp = HANDS.check(txt)
            add('hand', 'دست راوی (HAND:)', 'warn' if hp else 'ok', '، '.join(hp[:3]) if hp else 'یک بار، داخل حضور لومو، بیرون از قلاب',
                'حداکثر یک خط HAND: در هر Short، داخل حضور لومو و نه در ۳ ثانیه‌ی اول', '')
    full = re.findall(CURSES, txt, re.I)
    add('curse', 'فحش‌ها نیمه‌کاره قطع شوند', 'bad' if full else 'ok', ('کامل نوشته شده: ' + '، '.join(full[:4])) if full else 'درست',
        'فحش وسط کلمه با خط تیره قطع شود (ba—)', 'lumo_rules')
    return items


def gate_script(pid, say, o):
    c = X['CUT'].ctx_of(pid)
    if not (c['script'] or '').strip():
        return station_write(pid, 'script', {'s': 'pending', 'summary': 'اسکریپت نیست', 'items': []}) and {'s': 'pending', 'msg': ''}
    sig = _sig(c['script'], (c['res'] or {}).get('claims'))
    old = report(pid)['stations'].get('script') or {}
    if old.get('sig') == sig and old.get('s') == 'ok':
        return {'s': 'ok', 'msg': ''}
    say('QA اسکریپت: ادعاها، هوک، طول، لحن، قانون‌های لومو…')
    items = script_checks(c, o)
    fixed = []
    for rnd in range(o['script_fix_rounds']):
        need = [i for i in items if i['s'] != 'ok' and i.get('auto')]
        if not need or c['sid'] is None or (X['PJ'].mv_script(c['sid']) or {}).get('kind') != 'write':
            break
        ids = list(dict.fromkeys(i['auto'] for i in need))
        say('QA اسکریپت: درست کردن خودکار (%s)…' % '، '.join(i['t'] for i in need))
        try:
            r = core('/api/write/improve', {'id': c['sid'], 'ids': ids, 'opts': {'tier': 'fast'}}, 900)
        except Exception as e:
            r = {'error': str(e)}
        if not isinstance(r, dict) or r.get('error'):
            items.append({'k': 'fix_err', 't': 'درست کردن خودکار', 's': 'warn', 'v': str((r or {}).get('error') if isinstance(r, dict) else r)[:160], 'fix': ''})
            break
        fixed += [i['t'] for i in need]
        X['PJ'].mv_data(force=True)
        try:
            pj, p = X['PJ']._load(pid)
            sp = os.path.join(p, '02_script', 'script.txt')
            nt = ((r.get('result') or {}).get('script') or '')
            if nt and os.path.isfile(sp):
                od = os.path.join(p, '02_script', '_old')
                os.makedirs(od, exist_ok=True)
                shutil.copyfile(sp, os.path.join(od, 'script_%s.txt' % time.strftime('%Y%m%d_%H%M%S')))
                open(sp, 'w', encoding='utf-8').write(nt)
        except Exception:
            pass
        c = X['CUT'].ctx_of(pid)
        items = script_checks(c, o)
    st = 'bad' if any(i['s'] == 'bad' for i in items) else ('warn' if any(i['s'] == 'warn' for i in items) else 'ok')
    score = round(10 * sum({'ok': 1, 'warn': 0.5, 'bad': 0}[i['s']] for i in items) / max(1, len(items)), 1)
    station_write(pid, 'script', {'s': st, 'score': score, 'items': items, 'fixed': fixed, 'sig': _sig(c['script'], (c['res'] or {}).get('claims')),
                                  'summary': '%s/10' % score + (' · خودکار درست شد: ' + '، '.join(dict.fromkeys(fixed)) if fixed else '')})
    return {'s': st, 'msg': 'QA اسکریپت %s/10' % score + ('' if st == 'ok' else ' · ' + '، '.join(i['t'] for i in items if i['s'] != 'ok'))}


# ---------------------------------------------------------------- voice
def _ff():
    return X['NATIVE'].ffmpeg()


def _run(args, t=600):
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=t, creationflags=0x08000000 if X['win'] else 0)
    return r.returncode, r.stderr.decode('utf-8', 'replace')


def audio_scan(path):
    ff = _ff()
    if not ff:
        return {'err': 'noffmpeg'}
    code, t = _run([ff, '-hide_banner', '-nostdin', '-i', path, '-af', 'ebur128=peak=true,astats=metadata=0,silencedetect=n=-45dB:d=0.5', '-f', 'null', '-'])
    out = {}
    summ = t[t.rfind('Summary:'):] if 'Summary:' in t else t
    m = re.search(r'I:\s*(-?[\d.]+|-inf)\s*LUFS', summ)
    out['lufs'] = float(m.group(1)) if m and m.group(1) != '-inf' else None
    m = re.search(r'Peak:\s*(-?[\d.]+|-inf)\s*dBFS', summ)
    out['tp'] = float(m.group(1)) if m and m.group(1) != '-inf' else None
    pc = re.findall(r'Peak count:\s*([\d.]+)', t)
    pl = re.findall(r'Peak level dB:\s*(-?[\d.]+|-inf)', t)
    out['peak_count'] = int(float(pc[-1])) if pc else 0
    out['peak_db'] = float(pl[-1]) if pl and pl[-1] != '-inf' else None
    m = re.search(r'Duration:\s*(\d+):(\d+):([\d.]+)', t)
    out['dur'] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0
    sil, st = [], None
    for k, v in re.findall(r'silence_(start|end):\s*(-?[\d.]+)', t):
        if k == 'start':
            st = max(0.0, float(v))
        elif st is not None:
            sil.append((st, float(v)))
            st = None
    if st is not None:
        sil.append((st, out['dur']))
    out['silence'] = sil
    return out


def wer(ref, hyp):
    r = re.findall(r"[a-z0-9']+", (ref or '').lower())
    h = re.findall(r"[a-z0-9']+", (hyp or '').lower())
    if not r:
        return None, []
    prev = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        cur = [i] + [0] * len(h)
        for j in range(1, len(h) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r[i - 1] != h[j - 1]))
        prev = cur
    hs = set(h)
    miss = [w for w in dict.fromkeys(r) if w not in hs and len(w) > 3][:12]
    return round(prev[-1] / float(len(r)), 3), miss


def _voice_file(pid):
    tl, _ = X['AD'].timeline(pid)
    return tl.get('voice') or '', tl


def gate_voice(pid, say, o):
    vp, tl = _voice_file(pid)
    if not vp or not os.path.isfile(vp):
        station_write(pid, 'voice', {'s': 'pending', 'summary': 'صدا هنوز نیست', 'items': []})
        return {'s': 'pending', 'msg': ''}
    sig = _sig(vp, os.path.getmtime(vp))
    old = report(pid)['stations'].get('voice') or {}
    if old.get('sig') == sig and old.get('s') == 'ok':
        return {'s': 'ok', 'msg': ''}
    say('QA صدا: بلندی، کلیپ شدن، سکوت، مقایسه‌ی کلمه‌ها با متن (Whisper)…')
    items, fixed = [], []
    a = audio_scan(vp)
    if a.get('err'):
        station_write(pid, 'voice', {'s': 'warn', 'summary': 'ffmpeg پیدا نشد؛ صدا اندازه‌گیری نشد', 'items': []})
        return {'s': 'warn', 'msg': 'QA صدا: ffmpeg پیدا نشد'}
    # ---- repairs on a copy (the original stays as *.before_qa.*)
    filt = []
    lead = a['silence'][0][1] if a['silence'] and a['silence'][0][0] <= 0.05 else 0
    if lead > 0.6:
        filt.append('atrim=start=%.2f,asetpts=PTS-STARTPTS' % max(0, lead - 0.15))
    clip = (a.get('peak_db') is not None and a['peak_db'] >= -0.1 and a.get('peak_count', 0) > 40)
    if a.get('lufs') is not None and not -24 <= a['lufs'] <= -10 or (a.get('tp') is not None and a['tp'] > -0.5):
        filt.append('loudnorm=I=-16:TP=-1.5:LRA=11')
    if filt and _ff():
        bk = os.path.splitext(vp)[0] + '.before_qa' + os.path.splitext(vp)[1]
        tmp = os.path.splitext(vp)[0] + '.qa_tmp.wav'
        try:
            if not os.path.isfile(bk):
                shutil.copyfile(vp, bk)
            code, _ = _run([_ff(), '-hide_banner', '-nostdin', '-y', '-i', bk if os.path.isfile(bk) else vp, '-af', ','.join(filt), '-ar', '48000', tmp])
            if code == 0 and os.path.isfile(tmp) and os.path.getsize(tmp) > 1000:
                if vp.lower().endswith('.wav'):
                    os.replace(tmp, vp)
                else:
                    code, _ = _run([_ff(), '-hide_banner', '-nostdin', '-y', '-i', tmp, vp])
                    os.remove(tmp)
                fixed.append('بلندی / سکوت اول صدا (%s)' % ('، '.join(f.split('=')[0] for f in filt)))
                a = audio_scan(vp)
        except Exception as e:
            items.append({'k': 'fix', 't': 'درست کردن صدا', 's': 'warn', 'v': repr(e)[:160], 'fix': ''})
    L = a.get('lufs')
    items.append({'k': 'lufs', 't': 'بلندی صدای راوی', 's': 'ok' if L is not None and -24 <= L <= -10 else 'warn', 'v': '%.1f LUFS' % L if L is not None else '—',
                  'fix': 'رندر نهایی دوباره روی ۱۴− نرمال می‌کند'})
    items.append({'k': 'clip', 't': 'کلیپ شدن (دیستورشن)', 's': 'bad' if clip else 'ok',
                  'v': ('%d نمونه روی سقف' % a.get('peak_count', 0)) if clip else 'ندارد', 'fix': 'صدا دوباره رندر یا ضبط شود (کلیپ با نرمال کردن درست نمی‌شود)' if clip else ''})
    gaps = [g for g in a['silence'] if g[0] > 0.3 and g[1] < a['dur'] - 0.3 and g[1] - g[0] > 1.4]
    items.append({'k': 'sil', 't': 'سکوت وسط روایت', 's': 'warn' if gaps else 'ok', 'v': ('%d جا: ' % len(gaps) + '، '.join('%.1f' % g[0] for g in gaps[:5])) if gaps else 'ندارد',
                  'fix': 'تحلیل اپیزود مکث‌ها را تنگ می‌کند (tighten)'})
    c = X['CUT'].ctx_of(pid)
    words = X['CUT'].words_of(tl, c['epd'])
    if words and c['script']:
        ref = re.sub(r'(?m)^\s*(LUMO|NARRATOR|N)\s*:\s*', '', HANDS.strip_stage(c['script']))
        ref = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', ref)
        w, miss = wer(ref, ' '.join(x['w'] for x in words))
        bad = w is not None and w > o['wer_max']
        if bad and not old.get('vs_redo') and c['sid'] is not None:
            try:
                vs = core('/api/vs/status', None, 6) or {}
                if (vs.get('ok') or vs.get('online') or vs.get('up')) and vs.get('narrator'):
                    say('QA صدا: کلمه‌ها با متن نمی‌خوانند (WER %.0f%%)؛ صدا دوباره ساخته می‌شود…' % (w * 100))
                    core('/api/vs/render', {'id': c['sid'], 'opts': {}}, 15)
                    fixed.append('صدا دوباره رندر شد (WER %.0f%%)' % (w * 100))
                    old['vs_redo'] = True
            except Exception:
                pass
        items.append({'k': 'wer', 't': 'کلمه‌ها مطابق متن (Whisper)', 's': 'bad' if bad else ('warn' if w and w > o['wer_max'] * 0.6 else 'ok'),
                      'v': 'WER %.0f%%' % (w * 100) + (' · جاافتاده: ' + '، '.join(miss[:8]) if miss and w > 0.05 else ''),
                      'fix': 'جمله‌های جاافتاده را دوباره بگو / رندر کن' if bad else ''})
    else:
        items.append({'k': 'wer', 't': 'کلمه‌ها مطابق متن (Whisper)', 's': 'pending', 'v': 'زمان‌بندی کلمه‌ها هنوز نیست', 'fix': 'ایستگاه «زمان‌بندی کلمه‌ها»'})
    st = 'bad' if any(i['s'] == 'bad' for i in items) else ('warn' if any(i['s'] in ('warn', 'pending') for i in items) else 'ok')
    score = round(10 * sum({'ok': 1, 'warn': 0.5, 'pending': 0.5, 'bad': 0}[i['s']] for i in items) / max(1, len(items)), 1)
    station_write(pid, 'voice', {'s': st, 'score': score, 'items': items, 'fixed': fixed, 'sig': _sig(vp, os.path.getmtime(vp)), 'vs_redo': old.get('vs_redo', False),
                                 'summary': '%s/10' % score + (' · خودکار: ' + '، '.join(fixed) if fixed else '')})
    return {'s': st, 'msg': 'QA صدا %s/10' % score}


# ---------------------------------------------------------------- edit
def edit_checks(pid, o):
    CUT = X['CUT']
    edl, p = CUT.load(pid, seed_if_missing=False)
    if not edl:
        return None, [], p
    c = CUT.ctx_of(pid)
    short = c['fmt'] != 'long'
    items = []
    dur = edl.get('dur') or 1
    cuts = len(edl['shots']) - 1 + sum(1 for x in edl['ov'] if x.get('kind') != 'text') * 2
    cpm = cuts / dur * 60
    need = o['cpm_min'] if short else 6
    items.append({'k': 'cpm', 't': 'ریتم (کات در دقیقه)', 's': 'ok' if cpm >= need else 'bad', 'v': '%.1f (حداقل %d)' % (cpm, need), 'auto': 'rhythm'})
    if short and CUT.on_camera():          # 1.7: the narrator stands in the picture - he must actually be in the coverage
        shots = [s for s in (c.get('res') or {}).get('shots') or [] if isinstance(s, dict)]
        def has_lead(s):
            if s.get('uses_character') is False:
                return False
            actors = s.get('actors')
            if not isinstance(actors, list) or not actors:
                return True                      # no cast list -> the shot is the lead by default
            return any((a.get('id') if isinstance(a, dict) else a) in ('lead', '') for a in actors)
        lead = [s for s in shots if has_lead(s)]
        share = len(lead) / max(1, len(shots))
        try:
            want = max(0, min(100, int(float(o.get('narrator_presence', 80) or 0))))
        except (TypeError, ValueError):
            want = 80
        got = share * 100
        off = abs(got - want)
        items.append({'k': 'oncam', 't': 'حضور فیزیکی راوی', 's': 'ok' if off <= 15 else ('warn' if off <= 25 else 'bad'),
                      'v': '%d از %d شات (%.0f%%؛ هدف %d%%)' % (len(lead), len(shots), got, want),
                      'fix': '' if off <= 15 else 'استوری‌بورد را دوباره بساز یا «مدت حضور راوی» را در تنظیمات عوض کن'})
        try:
            import refprofile as _RP
        except ImportError:
            _RP = None
        if _RP:
            ok, warn, text = _RP.check(CUT.cut_profile(), cuts, dur)
            items.append({'k': 'refrhythm', 't': 'ریتم نزدیک به کانال مرجع', 's': 'ok' if ok else ('warn' if warn else 'bad'),
                          'v': text, 'auto': '' if ok else 'rhythm'})
    tl, _ = X['AD'].timeline(pid)
    words = CUT.words_of(tl, c['epd'])
    cw = edl['cap'].get('words') or []
    if edl['cap'].get('mode') != 'off':
        if not cw:
            items.append({'k': 'cap', 't': 'هماهنگی کپشن با صدا', 's': 'bad' if words else 'warn', 'v': 'کپشن کلمه ندارد', 'auto': 'cap' if words else ''})
        elif words:
            n = min(len(cw), len(words))
            off = sorted(abs(cw[i]['t'] - words[i]['t']) for i in range(n))
            med = off[n // 2] if n else 0
            drift = abs(len(cw) - len(words)) / float(max(1, len(words)))
            ok = med <= 0.12 and drift <= 0.08
            items.append({'k': 'cap', 't': 'هماهنگی کپشن با صدا', 's': 'ok' if ok else 'bad', 'v': 'اختلاف میانه %.2f ثانیه · تعداد %d/%d' % (med, len(cw), len(words)), 'auto': '' if ok else 'cap'})
        y = edl['cap'].get('y', 0.68)
        sz = edl['cap'].get('size', 0.075)
        safe = (0.18 <= y <= 0.72) if short else (0.1 <= y <= 0.9)
        items.append({'k': 'safe', 't': 'کپشن در محدوده‌ی امن', 's': 'ok' if safe and sz <= 0.1 else 'warn', 'v': 'ارتفاع %.2f · اندازه %.3f' % (y, sz), 'auto': '' if safe and sz <= 0.1 else 'safe'})
    if short and edl['lumo'].get('on', True):
        li = CUT.lumo_info(p, edl)
        shows = [q for q in edl['lumo'].get('cues') or [] if q.get('kind') == 'show'] or [{'t': a} for a, b in li.get('pres') or []]
        n = len(shows)
        items.append({'k': 'lumo', 't': 'لومو ۲ تا ۳ بار', 's': 'ok' if o['lumo_min'] <= n <= o['lumo_max'] else 'bad', 'v': '%d بار' % n, 'auto': '' if o['lumo_min'] <= n <= o['lumo_max'] else 'lumo'})
        if edl['lumo'].get('pos') in ('br', 'bottom') and float(edl['lumo'].get('scale') or 0.5) > 0.45:
            items.append({'k': 'lumo_safe', 't': 'لومو زیر دکمه‌های یوتیوب نیست', 's': 'warn', 'v': 'پایین راست با اندازه‌ی %.2f' % float(edl['lumo'].get('scale') or 0.5),
                          'fix': 'در Shorts دکمه‌های لایک و کامنت سمت راست پایین است؛ کمی کوچک‌تر یا جای دیگر (تصمیم با تو)'})
    return edl, items, p


def gate_edit(pid, say, o):
    CUT = X['CUT']
    edl, items, p = edit_checks(pid, o)
    if edl is None:
        station_write(pid, 'edit', {'s': 'pending', 'summary': 'تدوین هنوز نیست', 'items': []})
        return {'s': 'pending', 'msg': ''}
    say('QA تدوین: ریتم، کپشن، لومو، محدوده‌ی امن…')
    fixed = []
    need = [i for i in items if i['s'] != 'ok' and i.get('auto')]
    if need:
        changed = False
        relumo = False
        for i in need:
            if i['auto'] == 'rhythm':
                for mx in (3.0, 2.4, 2.0):
                    CUT._split_long(edl, mx)
                    cuts = len(edl['shots']) - 1 + sum(1 for x in edl['ov'] if x.get('kind') != 'text') * 2
                    if cuts / (edl.get('dur') or 1) * 60 >= o['cpm_min']:
                        break
                fixed.append('ریتم (تقسیم شات‌های بلند)')
                changed = True
            elif i['auto'] == 'cap':
                fresh = CUT.seed(pid)
                if fresh['cap'].get('words'):
                    edl['cap']['words'] = fresh['cap']['words']
                    fixed.append('زمان کپشن‌ها از روی Whisper')
                    changed = True
            elif i['auto'] == 'safe':
                edl['cap']['y'] = min(0.70, max(0.2, float(edl['cap'].get('y') or 0.68)))
                edl['cap']['size'] = min(0.095, float(edl['cap'].get('size') or 0.075))
                fixed.append('کپشن به محدوده‌ی امن')
                changed = True
            elif i['auto'] == 'lumo':
                shows = sorted([q for q in edl['lumo']['cues'] if q.get('kind') == 'show'], key=lambda q: q['t'])
                if len(shows) > o['lumo_max']:
                    drop = sorted(shows, key=lambda q: q.get('d') or 0)[:len(shows) - o['lumo_max']]
                    ids = {id(q) for q in drop if not q.get('lock') and q.get('by') != 'user'}
                    edl['lumo']['cues'] = [q for q in edl['lumo']['cues'] if id(q) not in ids]
                    fixed.append('حضور اضافه‌ی لومو کم شد')
                    changed = relumo = True
                elif len(shows) < o['lumo_min']:
                    d = edl.get('dur') or 50
                    taken = [(q['t'], q['t'] + (q.get('d') or 2)) for q in shows]
                    for frac in (0.62, 0.35, 0.82):
                        if len([q for q in edl['lumo']['cues'] if q.get('kind') == 'show']) >= o['lumo_min']:
                            break
                        t = round(d * frac, 2)
                        if all(not (a - 2 < t < b + 2) for a, b in taken):
                            edl['lumo']['cues'].append({'t': t, 'd': 1.6, 'kind': 'show', 'inn': 'peek', 'out': 'poof', 'why': 'QA: حضور کوتاه بی‌کلام (قانون ۲ تا ۳ بار)', 'by': 'qa'})
                            taken.append((t, t + 1.6))
                    fixed.append('حضور کوتاه بی‌کلام لومو اضافه شد')
                    changed = relumo = True
        if changed:
            CUT.save(pid, edl, note='qa')
            if relumo:
                say('QA تدوین: رندر دوباره‌ی لومو…')
                try:
                    r = CUT.lumo_render(pid)
                    if r.get('ok'):
                        t0 = time.time()
                        while (CUT.JOBS.get(pid) or {}).get('running') and time.time() - t0 < 3600:
                            time.sleep(2)
                except Exception as e:
                    items.append({'k': 'lumo_err', 't': 'رندر لومو', 's': 'warn', 'v': repr(e)[:160]})
            edl, items, p = edit_checks(pid, o)
    st = 'bad' if any(i['s'] == 'bad' for i in items) else ('warn' if any(i['s'] == 'warn' for i in items) else 'ok')
    score = round(10 * sum({'ok': 1, 'warn': 0.5, 'bad': 0}.get(i['s'], 0.5) for i in items) / max(1, len(items)), 1)
    station_write(pid, 'edit', {'s': st, 'score': score, 'items': items, 'fixed': fixed, 'summary': '%s/10' % score + (' · خودکار: ' + '، '.join(fixed) if fixed else '')})
    return {'s': st, 'msg': 'QA تدوین %s/10' % score}


# ---------------------------------------------------------------- output (existing final QC + key-frame judge)
JUDGE_VIDEO = """You check {n} key frames of a finished vertical YouTube Short (faceless channel; realistic AI scenes where only the eyes,
eyebrows and mouth are flat cartoon stickers; one bold single-word caption; a small trilobite mascot may appear in a corner).
Frame 1 is the HOOK frame (first second).
{kit}
Judge 0-10: hook (would it stop a scroller), caption_readable (contrast, size), caption_safe (inside the middle area, not under the bottom
UI or the right-side buttons), character_consistent (same character design and eyes/brows/mouth across frames), style_consistent,
clean (no black / empty / broken / stretched frames, no stray text). Return ONLY JSON:
{{"hook":0,"caption_readable":0,"caption_safe":0,"character_consistent":0,"style_consistent":0,"clean":0,
"frames":[{{"f":1,"issue_fa":"short Persian or empty"}}],"fix_fa":"one Persian sentence: the most important fix, or empty"}}"""


def keyframes(video, edl, n=7, tmpdir=None):
    ff = _ff()
    if not ff or not os.path.isfile(video):
        return []
    ts = [0.6]
    sh = edl.get('shots') or []
    if sh:
        step = max(1, len(sh) // (n - 1))
        ts += [round((x['start'] + x['end']) / 2, 2) for x in sh[step::step]][:n - 1]
    out = []
    tmpdir = tmpdir or os.path.join(os.path.dirname(video), '_qa_frames')
    os.makedirs(tmpdir, exist_ok=True)
    for i, t in enumerate(ts):
        fp = os.path.join(tmpdir, 'f%02d.jpg' % i)
        code, _ = _run([ff, '-hide_banner', '-nostdin', '-y', '-ss', '%.2f' % t, '-i', video, '-frames:v', '1', '-vf', 'scale=-2:640', fp], 120)
        if code == 0 and os.path.isfile(fp):
            out.append((t, fp))
    return out


def gate_output(pid, say, o):
    CUT, QC = X['CUT'], X['QC']
    edl, p = CUT.load(pid, seed_if_missing=False)
    q = QC.last(pid) or {}
    items = [{'k': 'qc_' + i['k'], 't': i['t'], 's': i['s'], 'v': i.get('v', ''), 'fix': i.get('fix', '')} for i in q.get('items') or []]
    fixed = []
    vid = QC.target_video(pid, p, edl) if edl else ''
    vj = None
    if o['video_judge'] and vid and edl and X['AI'].has_ai():
        say('QA خروجی: داوری فریم‌های کلیدی ویدیو…')
        fr = keyframes(vid, edl)
        if fr:
            try:
                vj = X['AI'].ask(JUDGE_VIDEO.format(n=len(fr), kit=kit_text()), True, 0.1, 'fast',
                                 images=[_b64(_jpeg(fp, 512)) for _, fp in fr if _jpeg(fp, 512)], task='qa')
            except RuntimeError as e:
                items.append({'k': 'vj', 't': 'داور فریم‌های ویدیو', 's': 'pending', 'v': X['AI'].err_fa(e), 'fix': 'فردا یا با کلید دیگر'})
            if vj:
                for k2, fa in (('hook', 'قدرت فریم هوک'), ('caption_readable', 'خوانایی کپشن'), ('caption_safe', 'کپشن در محدوده‌ی امن'),
                               ('character_consistent', 'یکدستی شخصیت در ویدیو'), ('style_consistent', 'یکدستی سبک'), ('clean', 'فریم خراب / سیاه')):
                    v = _num(vj.get(k2), 0)
                    items.append({'k': 'vj_' + k2, 't': fa, 's': 'ok' if v >= 7 else ('warn' if v >= 5 else 'bad'), 'v': '%.0f/10' % v,
                                  'fix': (vj.get('fix_fa') or '') if v < 7 else ''})
                bad_cap = _num(vj.get('caption_readable'), 10) < 6 or _num(vj.get('caption_safe'), 10) < 6
                if bad_cap and not (report(pid)['stations'].get('output') or {}).get('cap_fixed'):
                    e2 = edl
                    e2['cap']['stroke'] = max(8, int(e2['cap'].get('stroke') or 7) + 2)
                    e2['cap']['size'] = min(0.09, float(e2['cap'].get('size') or 0.075) * 1.1)
                    e2['cap']['y'] = min(0.70, max(0.22, float(e2['cap'].get('y') or 0.68)))
                    CUT.save(pid, e2, note='qa')
                    fixed.append('کپشن خواناتر و در محدوده‌ی امن (رندر نهایی دوباره لازم است)')
        else:
            items.append({'k': 'vj', 't': 'داور فریم‌های ویدیو', 's': 'warn', 'v': 'فریمی گرفته نشد (ffmpeg)', 'fix': ''})
    elif not vid:
        items.append({'k': 'vid', 't': 'فایل ویدیو', 's': 'pending', 'v': 'هنوز رندر نشده', 'fix': ''})
    st = 'bad' if any(i['s'] == 'bad' for i in items) else ('warn' if any(i['s'] in ('warn', 'pending') for i in items) else 'ok')
    score = round(10 * sum({'ok': 1, 'warn': 0.5, 'pending': 0.5, 'bad': 0}.get(i['s'], 0.5) for i in items) / max(1, len(items)), 1)
    station_write(pid, 'output', {'s': st, 'score': score, 'items': items, 'fixed': fixed, 'cap_fixed': bool(fixed), 'judge': vj,
                                  'summary': '%s/10' % score + (' · خودکار: ' + '، '.join(fixed) if fixed else '')})
    return {'s': st, 'msg': 'QA خروجی %s/10' % score, 'rerender': bool(fixed)}


# ================================================================ HTTP
def get(path, q):
    pid = q.get('id') or X['active']()
    if path == '/api/qa':
        if not pid:
            return {'ok': False, 'err': 'noproject'}
        return {'ok': True, 'id': pid, 'report': report(pid), 'images': img_state(pid), 'opts': opts()}
    if path == '/api/qa/kit':
        return {'ok': True, 'kit': _kit_pub(), 'default': FACE_KIT_DEFAULT}
    if path == '/api/qa/kit/img':
        k = kit()
        return ('file', k['img_path']) if k['has_img'] else None
    return None


def post(path, b):
    pid = b.get('id') or X['active']()
    a = b.get('act')
    if path == '/api/qa/kit':
        if b.get('from_shot'):
            pj, p = X['PJ']._load(pid)
            rep = report_images(pid)
            rec = (rep.get('shots') or {}).get(str(b['from_shot'])) or (rep.get('sheets') or {}).get(str(b['from_shot'])) or {}
            fp = ((rec.get('cands') or {}).get(rec.get('best') or '') or {}).get('path')
            if not fp or not os.path.isfile(fp):
                return {'ok': False, 'err': 'noimage'}
            return kit_img(from_path=fp)
        if b.get('img_off'):
            return kit_img(None)
        return kit_save(b)
    if path == '/api/qa/opts':
        cur = dict((X['cfg']() or {}).get('qa') or {})
        for k, v in (b.get('opts') or {}).items():
            if k in DEFAULTS:
                d = DEFAULTS[k]
                try:
                    cur[k] = bool(v) if isinstance(d, bool) else (float(v) if isinstance(d, float) else int(v))
                except (TypeError, ValueError):
                    pass
        X['save_cfg']({'qa': cur})
        return {'ok': True, 'opts': opts()}
    if path == '/api/qa/do':
        if not pid:
            return {'ok': False, 'err': 'noproject'}
        if a in ('unify', 'check'):
            if not X['mv_on']():
                return {'ok': False, 'err': 'core_off'}
            return img_start(pid, 'full' if a == 'unify' else 'check')
        if a == 'stop':
            return img_stop(pid)
        if a == 'gate':
            st = b.get('k')
            if st not in ('script', 'analyze', 'lumo', 'qc'):
                return {'ok': False, 'err': 'nostation'}

            def run():
                RUNS.setdefault('gate:' + pid, {})['running'] = True
                try:
                    gate(pid, st, None, lambda m: RUNS['gate:' + pid].update(msg=m))
                except Exception as e:
                    RUNS['gate:' + pid]['err'] = str(e)[:300]
                    log('gate failed', st, repr(e))
                finally:
                    RUNS['gate:' + pid]['running'] = False
            threading.Thread(target=run, daemon=True).start()
            return {'ok': True}
        return {'ok': False, 'err': 'noaction'}
    return None


def upload_kit(rfile, length):
    if length <= 0 or length > 30 * 1024 * 1024:
        return {'ok': False, 'err': 'size'}
    return kit_img(rfile.read(length))
