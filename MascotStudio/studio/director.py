"""Mascot Studio 1.9 - the director: hands / intensity / faces / cartoon moments for Lumo, per presence window.

Two brains, same output:
  * offline  - word rules (no network, instant). Always available, also the fallback.
  * gemini   - Gemini 3.5 Flash-Lite (free key of the user, OpenAI-compatible endpoint) with the text of the voice-over,
               the audio of each presence window and one background frame per window. Its answer is checked against
               the catalog and the timing rules, so a bad answer can never break the project.

Output items: {t, kind: hand|str|face|moment, v, why (Persian), src, auto}
  auto=True  (hands, intensity)  -> the app applies them at once (one button = take them all back)
  auto=False (faces, moments)    -> suggestions the user approves one by one (or all)

Lumo (character only): naive, eager, never hurt - he hears the narrator's insults as compliments; says few words and
often reacts silently; waves when he leaves (the exit wave is added by the pipeline, so not here).
"""
import base64, json, os, re, time, urllib.request, urllib.error

MODEL = 'gemini-3.5-flash-lite'
BASE = os.environ.get('MS_GEMINI_BASE') or 'https://generativelanguage.googleapis.com/v1beta'   # env: dev tests only
HAND_MIN = 1.5          # seconds between two hand changes (the user's rule)
EXIT_WAVE = 1.25        # the last part of a window belongs to the automatic goodbye wave
ENTRY = 0.3             # entry animation

INSULT = set('''stupid dumb idiot idiotic moron useless pathetic ugly gross disgusting weird boring slow tiny small
worthless annoying lame loser clueless brainless primitive ancient irrelevant nobody nothing failure disappointment
cockroach bug pest awful terrible worst ridiculous embarrassing hopeless sad pitiful dull obsolete simple'''.split())
DANGER = set('''dead die died dies death extinct extinction kill killed killing eaten eat eats predator danger dangerous
crushed crush pressure poison toxic burn burned frozen freeze explode exploded doom asteroid volcano shark'''.split())
GREET = {'hi', 'hello', 'hey', 'hiya', 'howdy', 'greetings', 'bye', 'goodbye'}
SELF = {'i', "i'm", 'im', 'me', 'my', 'mine', 'myself', "i've", "i'll"}
YOU = {'you', 'your', "you're", 'youre', 'yours'}
LOOK = {'look', 'see', 'there', 'that', 'this', 'over', 'behold', 'watch'}
STOP = {'no', 'stop', 'wait', 'nope', 'hold'}
YES = {'yes', 'yeah', 'yay', 'wow', 'woo', 'cool', 'awesome', 'amazing', 'great', 'nice', 'best', 'love', 'thanks', 'thank'}
NUM = set('one two three four five six seven eight nine ten hundred thousand million billion first second third'.split())
THINK = {'hmm', 'maybe', 'think', 'perhaps', 'wonder', 'guess'}


def _words(text):
    return re.findall(r"[a-z']+|\d+", text.lower())


def punctuate(words, script):
    """the aligned words are normalised (HELLO); give them back the script's ? ! . so the rules can read them"""
    if not script:
        return words
    txt = re.sub(r'\[[^\]]*\]', ' ', script)
    txt = re.sub(r'(?m)^\s*[A-Z][A-Z0-9 _-]{1,20}:\s*', ' ', txt)
    toks = [(re.sub(r"[^a-z0-9']", '', t.lower()), t) for t in txt.split()]
    toks = [x for x in toks if x[0]]
    out, j = [], 0
    for w in words:
        n = re.sub(r"[^a-z0-9']", '', str(w[2]).lower()); hit = None
        for k in range(j, min(j + 6, len(toks))):
            if toks[k][0] == n:
                hit = k; break
        if hit is None:
            out.append(list(w)); continue
        j = hit + 1; tail = re.findall(r'[?!.]+$', toks[hit][1])
        out.append([w[0], w[1], str(w[2]).lower() + (tail[0] if tail else '')])
    return out


def lines_of(ui):
    """[(t0, t1, speaker, text)] - the words grouped by who says them (spk ranges), else one line per sentence"""
    words = ui.get('words') or []
    spk = ui.get('spk') or []
    out = []
    if spk:
        for a, b, who, *_ in spk:
            ws = [w for w in words if w[0] >= a - 0.15 and w[1] <= b + 0.15]
            out.append((a, b, who, ' '.join(w[2] for w in ws)))
        return out
    lumo = ui.get('lumo') or []
    cur = None
    for w in words:
        who = 'lumo' if any(a - 0.05 <= w[0] <= b + 0.05 for a, b in lumo) else 'narrator'
        if cur and cur[2] == who and w[0] - cur[1] < 0.9:
            cur[1] = w[1]; cur[3] += ' ' + w[2]
        else:
            cur = [w[0], w[1], who, w[2]]; out.append(cur)
    return [tuple(c) for c in out]


def windows_of(ui):
    pres = ui.get('pres') or []
    if pres:
        return [(float(p[0]), float(p[0]) + float(p[1])) for p in pres]
    return [(0.0, float(ui.get('duration') or 0))]


def is_lumo(who, ui):
    ls = ui.get('lumoSpk') or ''
    return (who == ls) if ls else ('lumo' in str(who).lower())


# ------------------------------------------------------------------ offline
def lumo_hand(text):
    w = _words(text); s = set(w); excl = '!' in text; q = '?' in text
    if s & GREET: return 'wave', 'سلام کردن'
    if s & STOP: return 'stop', 'نه / صبر کن'
    if s & NUM or any(x.isdigit() for x in w): return 'count', 'شمردن'
    if s & YES and excl: return 'fist_pump', 'ذوق‌زده'
    if s & YES: return 'thumbs_up', 'تأیید'
    if s & THINK or q: return 'head_scratch', 'سؤال / فکر'
    if s & LOOK: return 'point_side', 'اشاره به چیزی'
    if w and w[0] in SELF or len(s & SELF) >= 2: return 'point_self', 'درباره‌ی خودش'
    if s & YOU: return 'point_cam', 'خطاب به بیننده'
    if excl: return 'both_up', 'هیجان'
    return 'explain', 'توضیح دادن'


def lumo_face(text):
    s = set(_words(text))
    if '?' in text or s & THINK: return 'thinking'
    if s & DANGER: return 'excited'          # Lumo is proud of surviving everything
    if '!' in text or s & YES: return 'excited'
    if s & SELF: return 'smug'
    return None


def plan_offline(ui, keep=None):
    """keep: {'pose': [t, ...]} times of the user's own picks - nothing automatic is put near them"""
    keep = keep or {}
    W, L = windows_of(ui), lines_of(ui)
    items = []
    best_ins = None
    for (w0, w1) in W:
        lo, hi = w0 + ENTRY, max(w0 + ENTRY, w1 - EXIT_WAVE)
        evs = []                                   # (t, kind, v, why, auto)
        first_lumo = next((l for l in L if is_lumo(l[2], ui) and w0 - 0.2 <= l[0] < w1), None)
        if not first_lumo or first_lumo[0] - w0 > 1.2:
            evs.append((lo, 'hand', 'relaxed', 'وارد صحنه می‌شود', True))
        for (a, b, who, text) in L:
            if b < w0 or a > w1 or not text.strip():
                continue
            if is_lumo(who, ui):
                h, why = lumo_hand(text)
                evs.append((max(lo, a - 0.25), 'hand', h, 'لومو: ' + why, True))
                if h not in ('explain', 'crossed', 'relaxed') and b + 0.6 < hi:
                    evs.append((b + 0.6, 'hand', 'crossed', 'دوباره گوش می‌دهد', True))
                excl = text.count('!')
                evs.append((max(lo, a - 0.1), 'str', 125 if excl else 105, 'لومو با هیجان' if excl else 'لومو حرف می‌زند', True))
                f = lumo_face(text)
                if f: evs.append((max(lo, a - 0.2), 'face', f, 'حالت جمله‌ی لومو', False))
            else:
                ws = set(_words(text)); ins = len(ws & INSULT); dan = len(ws & DANGER)
                t = b + 0.12
                if t > hi:                                 # the line goes on after he left: react mid-line or not at all
                    if a + 0.8 > hi:
                        continue
                    t = hi
                if ins:
                    evs.append((t, 'face', 'flattered', 'گوینده مسخره‌اش کرد ← لومو فکر می‌کند تعریف است', False))
                    evs.append((t, 'hand', 'thumbs_up' if ins < 2 else 'hips', 'به خودش می‌بالد', True))
                    evs.append((t, 'str', 120, 'واکنش پررنگ', True))
                    if not best_ins or ins > best_ins[0]: best_ins = (ins, t)
                elif dan:
                    evs.append((t, 'face', 'shocked', 'خطر! (ولی لومو همیشه زنده می‌ماند)', False))
                elif '?' in text:
                    evs.append((t, 'face', 'thinking', 'گوینده سؤال کرد', False))
                elif b - a > 2.5:
                    evs.append((a + 0.4, 'hand', 'crossed', 'گوش می‌دهد', True))
        items += [dict(t=round(e[0], 2), kind=e[1], v=e[2], why=e[3], src='offline', auto=e[4]) for e in evs]
    if best_ins and best_ins[0] >= 2:
        items.append(dict(t=round(best_ins[1] + 0.3, 2), kind='moment', v='hearts', why='بزرگ‌ترین «تعریف» (لحظه‌ی کارتونی نادر)', src='offline', auto=False))
    return clean(items, ui, keep)


# ------------------------------------------------------------------ rules for every plan (offline + Gemini)
def clean(items, ui, keep=None, cat=None):
    keep = keep or {}
    cat = cat or catalog()
    W = windows_of(ui)
    ok = {'hand': set(cat['poses']), 'face': set(cat['faces']), 'moment': set(cat['specials'])}
    inside = lambda t: next(((a, b) for a, b in W if a + ENTRY - 0.01 <= t <= b - 0.4), None)
    out = []
    for it in items:
        try:
            k, t = str(it.get('kind')), float(it.get('t'))
        except Exception:
            continue
        w = inside(t)
        if not w:                                          # a moment early (inside the entry animation): just after it
            w = next(((a, b) for a, b in W if a - 0.25 <= t < a + ENTRY), None)
            if not w:
                continue
            t = w[0] + ENTRY
        if k == 'str':
            try: v = max(60, min(150, int(round(float(it.get('v'))))))
            except Exception: continue
        elif k in ok:
            v = str(it.get('v', '')).strip().lower()
            if v not in ok[k] or (k == 'hand' and v == 'wave' and t > w[1] - EXIT_WAVE - 0.3):
                continue
            if k == 'hand' and t > w[1] - EXIT_WAVE:
                continue
        else:
            continue
        out.append(dict(t=round(t, 2), kind=k, v=v, why=str(it.get('why', ''))[:140], src=it.get('src', 'gemini'),
                        auto=k in ('hand', 'str')))
    out.sort(key=lambda x: x['t'])
    res, last = [], {}
    for it in out:
        k = it['kind']
        user = keep.get({'hand': 'pose', 'str': 'str', 'face': 'face'}.get(k, ''), [])
        if any(abs(it['t'] - u) < 0.6 for u in user):
            continue                                       # the user's own pick wins
        gap = HAND_MIN if k == 'hand' else (0.8 if k == 'face' else (0.6 if k == 'str' else 6.0))
        p = last.get(k)
        if p and (it['t'] - p['t'] < gap):
            if k in ('face', 'hand') and 'لومو' in it['why'] and 'لومو' not in p['why']:
                res.remove(p)                              # Lumo's own line beats a listening pose
            else:
                continue
        if p and p in res and p['v'] == it['v'] and k != 'moment':
            continue
        res.append(it); last[k] = it
    if sum(1 for x in res if x['kind'] == 'moment') > 2:   # cartoon moments stay rare
        ms = [x for x in res if x['kind'] == 'moment'][2:]
        res = [x for x in res if x not in ms]
    return res


_CAT = {}


def catalog():
    if _CAT:
        return _CAT
    here = os.path.dirname(os.path.abspath(__file__))
    c = json.load(open(os.path.join(here, '..', 'ui', 'catalog.json'), encoding='utf-8'))
    specials = ['grossup', 'eyepop', 'rage', 'melt', 'squash', 'hearts', 'crack', 'soul']
    _CAT.update(poses=list(c['poses']), faces=[f for f in c['faces'] if f not in specials], specials=specials)
    return _CAT


# ------------------------------------------------------------------ Gemini
class AIError(Exception):
    def __init__(self, code, msg=''):
        Exception.__init__(self, code); self.code = code; self.msg = msg


def clean_key(k):
    """a pasted key: drop spaces, quotes and invisible marks (RTL/LTR marks, zero-width - Persian keyboards add them)"""
    k = re.sub(r'[\s\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff"\'`]', '', str(k or ''))
    return k


KEY_RE = re.compile(r'^[A-Za-z0-9._\-]{20,200}$')     # old keys "AIza...", AI Studio keys since May 2026 "AQ.Ab..."


def _native(body):
    """OpenAI-style body (what the callers build) -> Gemini native generateContent body.
    The native endpoint + x-goog-api-key header accepts BOTH key types; the OpenAI-compatible path can refuse new AQ. keys."""
    sys_txt, contents = [], []
    for m in body.get('messages') or []:
        c = m.get('content')
        if m.get('role') == 'system':
            sys_txt.append(c if isinstance(c, str) else ' '.join(p.get('text', '') for p in c)); continue
        parts = []
        for p in ([{'type': 'text', 'text': c}] if isinstance(c, str) else c):
            if p.get('type') == 'text':
                parts.append({'text': p['text']})
            elif p.get('type') == 'image_url':
                u = p['image_url']['url']; mt, data = re.match(r'data:([^;]+);base64,(.*)', u, re.S).groups()
                parts.append({'inline_data': {'mime_type': mt, 'data': data}})
            elif p.get('type') == 'input_audio':
                parts.append({'inline_data': {'mime_type': 'audio/' + p['input_audio'].get('format', 'wav'), 'data': p['input_audio']['data']}})
        contents.append({'role': 'model' if m.get('role') == 'assistant' else 'user', 'parts': parts})
    gc = {}
    if 'temperature' in body: gc['temperature'] = body['temperature']
    if (body.get('response_format') or {}).get('type') == 'json_object': gc['responseMimeType'] = 'application/json'
    out = {'contents': contents}
    if sys_txt: out['system_instruction'] = {'parts': [{'text': '\n\n'.join(sys_txt)}]}
    if gc: out['generationConfig'] = gc
    return out


def _gerr(txt):
    try:
        e = json.loads(txt).get('error') or {}
        return (e.get('status') or '') + ' ' + (e.get('message') or '')
    except Exception:
        return txt


def _post(key, body, timeout=90):
    key = clean_key(key)
    url = BASE.rstrip('/') + '/models/' + body.get('model', MODEL) + ':generateContent'
    req = urllib.request.Request(url, data=json.dumps(_native(body)).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:      # system proxy / VPN settings are used by urllib
            j = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', 'replace')[:1500]; txt = _gerr(raw)[:500]
        if e.code == 429: raise AIError('quota', txt)
        if re.search(r'location is not supported|not available in your (country|region)|unsupported.*(region|country)', txt, re.I): raise AIError('region', txt)
        if re.search(r'API_KEY_INVALID|API key not valid|API_KEY_SERVICE_BLOCKED|API key expired|invalid api key|API key.*(blocked|revoked|leaked)', txt, re.I): raise AIError('badkey', txt)
        if e.code == 401: raise AIError('badkey', txt)
        if e.code == 404: raise AIError('model', txt)
        if e.code == 403: raise AIError('perm', txt)
        raise AIError('http', '%d %s' % (e.code, txt))
    except (urllib.error.URLError, OSError) as e:
        raise AIError('net', str(e))
    cand = (j.get('candidates') or [{}])[0]
    text = ''.join(p.get('text', '') for p in ((cand.get('content') or {}).get('parts') or []) if not p.get('thought'))
    if not text and (j.get('promptFeedback') or {}).get('blockReason'):
        raise AIError('http', 'blocked: ' + str(j['promptFeedback']['blockReason']))
    u = j.get('usageMetadata') or {}
    return {'choices': [{'message': {'content': text}}], 'usage': {'total_tokens': u.get('totalTokenCount', 0)}}


def test_key(key, model=MODEL):
    r = _post(key, {'model': model, 'messages': [{'role': 'user', 'content': 'Reply with the single word OK.'}]}, timeout=30)
    return (r.get('choices') or [{}])[0].get('message', {}).get('content', '').strip()


SYSTEM = """You direct LUMO, a cartoon isopod mascot shown over a YouTube video, in After Effects.
Lumo's character: naive and eager, never feels hurt; he hears the grumpy unseen narrator's insults as compliments.
He says few words (0-8) and often reacts silently. He waves goodbye when he leaves (already automatic - do not add it).
You get the voice-over lines with speakers and times, the time windows where Lumo is on screen, an audio clip and a
background frame for each window. Choose what Lumo does INSIDE the windows:
- kind "hand": a pose from HANDS. At most one change every 1.5 s. Match his own lines and his silent reactions.
- kind "str": expression intensity 60-150 (100 normal). Use it for bigger reactions.
- kind "face": a face from FACES (the user approves these).
- kind "moment": a rare cartoon moment from MOMENTS, at most 1-2 in the whole video (the user approves these).
Times are seconds on the voice-over timeline. Prefer reactions slightly after the narrator's line ends.
"why" = a very short reason in PERSIAN (Farsi). Return JSON only: {"items":[{"t":0.0,"kind":"hand","v":"name","why":"..."}]}"""


def plan_gemini(ui, key, frame_fn=None, audio_fn=None, keep=None, model=MODEL, send_audio=True, send_frames=True, log=print):
    cat = catalog()
    W, L = windows_of(ui), lines_of(ui)
    draft = plan_offline(ui, keep)
    data = {'HANDS': cat['poses'], 'FACES': cat['faces'], 'MOMENTS': cat['specials'],
            'duration': ui.get('duration'), 'windows': [[round(a, 2), round(b, 2)] for a, b in W],
            'lines': [{'t0': round(a, 2), 't1': round(b, 2), 'speaker': ('LUMO' if is_lumo(w, ui) else str(w).upper()), 'text': t}
                      for a, b, w, t in L if t.strip()],
            'offline_draft': [{k: d[k] for k in ('t', 'kind', 'v')} for d in draft]}
    parts = [{'type': 'text', 'text': 'DATA:\n' + json.dumps(data, ensure_ascii=False)}]
    nmedia = 0
    for i, (a, b) in enumerate(W[:20]):
        if send_frames and frame_fn:
            try:
                jpg = frame_fn((a + b) / 2)
                if jpg:
                    parts.append({'type': 'text', 'text': 'Background frame of window %d (%.2f-%.2f s):' % (i + 1, a, b)})
                    parts.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(jpg).decode()}})
                    nmedia += 1
            except Exception as e:
                log('director: no frame for window', i + 1, e)
        if send_audio and audio_fn:
            try:
                wav = audio_fn(max(0, a - 1.5), b)
                if wav:
                    parts.append({'type': 'text', 'text': 'Audio of window %d (starts at %.2f s):' % (i + 1, max(0, a - 1.5))})
                    parts.append({'type': 'input_audio', 'input_audio': {'data': base64.b64encode(wav).decode(), 'format': 'wav'}})
                    nmedia += 1
            except Exception as e:
                log('director: no audio for window', i + 1, e)
    body = {'model': model, 'temperature': 0.4,
            'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': parts}],
            'response_format': {'type': 'json_object'}}
    t0 = time.time()
    r = _post(key, body)
    txt = (r.get('choices') or [{}])[0].get('message', {}).get('content', '') or ''
    m = re.search(r'\{.*\}', txt, re.S)
    try:
        items = json.loads(m.group(0) if m else txt).get('items') or []
    except Exception:
        raise AIError('badjson', txt[:300])
    for it in items:
        it['src'] = 'gemini'
    res = clean(items, ui, keep, cat)
    log('director: gemini %d items -> %d kept (%d media, %.1fs)' % (len(items), len(res), nmedia, time.time() - t0))
    return res, {'raw': len(items), 'kept': len(res), 'media': nmedia, 'sec': round(time.time() - t0, 1),
                 'usage': r.get('usage') or {}}


# ------------------------------------------------------------------ a Persian sentence -> actions (palette, when no ready command matches)
CMD_SYSTEM = """You turn a short instruction (usually Persian/Farsi) for the cartoon mascot LUMO into actions in After Effects.
Possible actions (JSON): {"t": seconds, "kind": "face"|"hand"|"moment"|"show"|"str", "v": name or number, "dur": seconds (show/moment)}
face from FACES, hand from HANDS, moment from MOMENTS (rare cartoon moments), show = Lumo is on screen from t for dur seconds
(v = entry kind: slide|peek|jump|depth|rise|pop|fade|cut|roll|drop|poof; roll = rolled up as a ball, drop = falls from above with a squash, poof = in a smoke cloud), str = expression intensity 60-150.
"now" / no time given = the cursor time NOW. Times like 1:05 mean 65 s. Return JSON only: {"items":[...], "say":"short Persian summary"}"""


def command(key, text, now, ui, model=MODEL):
    cat = catalog()
    data = {'NOW': round(now, 2), 'duration': ui.get('duration'), 'FACES': cat['faces'], 'HANDS': cat['poses'], 'MOMENTS': cat['specials'],
            'instruction': text[:400]}
    r = _post(key, {'model': model, 'temperature': 0.2, 'response_format': {'type': 'json_object'},
                    'messages': [{'role': 'system', 'content': CMD_SYSTEM}, {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)}]}, timeout=40)
    txt = (r.get('choices') or [{}])[0].get('message', {}).get('content', '') or ''
    m = re.search(r'\{.*\}', txt, re.S)
    try:
        j = json.loads(m.group(0) if m else txt)
    except Exception:
        raise AIError('badjson', txt[:300])
    dur = float(ui.get('duration') or 0) or 1e9
    ok = {'hand': set(cat['poses']), 'face': set(cat['faces']), 'moment': set(cat['specials'])}
    kinds = ('slide', 'peek', 'jump', 'depth', 'rise', 'pop', 'fade', 'cut', 'roll', 'drop', 'poof')
    out = []
    for it in (j.get('items') or [])[:12]:
        try:
            k, t = str(it.get('kind')), max(0.0, min(dur, float(it.get('t', now))))
        except Exception:
            continue
        v = it.get('v')
        if k in ok:
            v = str(v or '').strip().lower()
            if v not in ok[k]:
                continue
        elif k == 'show':
            v = str(v or 'slide').lower(); v = v if v in kinds else 'slide'
        elif k == 'str':
            try: v = max(60, min(150, int(float(v))))
            except Exception: continue
        else:
            continue
        o = {'t': round(t, 2), 'kind': k, 'v': v}
        if k in ('show', 'moment'):
            try: o['dur'] = max(0.5, min(30.0, float(it.get('dur') or (3 if k == 'show' else 1.45))))
            except Exception: o['dur'] = 3.0
        out.append(o)
    return {'items': out, 'say': str(j.get('say') or '')[:200]}


# ------------------------------------------------------------------ 1.10: the picture behind Lumo (one frame, once per picture)
SCENE_SYSTEM = """You look at ONE frame of a video or photo. A small cartoon mascot (an orange pill-bug character, LUMO) will be
composited into it, standing on a floor / table / ground surface. Answer with JSON only:
{"spots": [{"x": 0-1000, "y": 0-1000, "h": 0-1000, "why": "few words"}],
 "light": {"angle": degrees, "color": "#rrggbb", "hard": 0-1},
 "nocover": [{"box": [x0, y0, x1, y1], "what": "few words"}],
 "front": [{"box": [x0, y0, x1, y1], "what": "few words"}],
 "grain": 0-1, "say": "one short Persian (Farsi) sentence about the place and its light"}
Coordinates: 0-1000 of the image width (x) and height (y), origin top-left.
spots: up to 3 good places, best first. x,y = the point where his FEET touch a horizontal surface (floor, table top),
in free space, not covering anything important. h = how tall he should look there (0-1000 of the image height): a believable
size for a small creature about knee-high to a person (30-45 cm) at that distance - smaller further away (perspective).
light: where the main light COMES FROM in the image plane: 0 = from the right, 90 = from the top, 180 = from the left,
270 = from below (e.g. a window on the left = about 160-180). color = the colour of that light. hard: 0 = very soft/cloudy, 1 = hard sun.
nocover: what the mascot must never hide (faces, people, text, logos, the main subject / product).
front: real objects close to the camera that stand IN FRONT of the floor area of the spots (plants, chair/table edges, railings,
furniture corners), which he could walk behind. Tight boxes around each whole object. Empty list if none.
grain: how much visible film grain / sensor noise the picture has."""


def scene(key, jpg, model=MODEL):
    """Gemini looks at one background frame -> spots / light / nocover / front / grain (all checked, 0..1 coordinates)"""
    body = {'model': model, 'temperature': 0.2, 'response_format': {'type': 'json_object'},
            'messages': [{'role': 'system', 'content': SCENE_SYSTEM},
                         {'role': 'user', 'content': [{'type': 'text', 'text': 'The frame:'},
                                                      {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(jpg).decode()}}]}]}
    r = _post(key, body, timeout=60)
    txt = (r.get('choices') or [{}])[0].get('message', {}).get('content', '') or ''
    m = re.search(r'\{.*\}', txt, re.S)
    try:
        j = json.loads(m.group(0) if m else txt)
    except Exception:
        raise AIError('badjson', txt[:300])
    return scene_clean(j)


def scene_clean(j):
    def n(v, lo=0.0, hi=1000.0):
        try:
            return min(hi, max(lo, float(v)))
        except Exception:
            return None

    def box(b):
        if not isinstance(b, (list, tuple)) or len(b) != 4:
            return None
        v = [n(x) for x in b]
        if None in v:
            return None
        x0, x1 = sorted((v[0], v[2])); y0, y1 = sorted((v[1], v[3]))
        if x1 - x0 < 5 or y1 - y0 < 5:
            return None
        return [round(x0 / 1000, 4), round(y0 / 1000, 4), round(x1 / 1000, 4), round(y1 / 1000, 4)]
    out = {'spots': [], 'nocover': [], 'front': []}
    for s in (j.get('spots') or [])[:3]:
        if not isinstance(s, dict):
            continue
        x, y, hh = n(s.get('x')), n(s.get('y')), n(s.get('h'), 20, 800)
        if x is None or y is None:
            continue
        out['spots'].append({'x': round(x / 1000, 4), 'y': round(y / 1000, 4), 'h': round((hh or 300) / 1000, 4), 'why': str(s.get('why') or '')[:60]})
    for k in ('nocover', 'front'):
        for o in (j.get(k) or [])[:8]:
            b = box(o.get('box')) if isinstance(o, dict) else None
            if b:
                out[k].append({'box': b, 'what': str(o.get('what') or '')[:40]})
    L = j.get('light') or {}
    a = n(L.get('angle'), -720, 720)
    if a is not None:
        col = None
        mm = re.match(r'^#?([0-9a-fA-F]{6})$', str(L.get('color') or '').strip())
        if mm:
            col = [round(int(mm.group(1)[i:i + 2], 16) / 255.0, 3) for i in (0, 2, 4)]
        out['light'] = {'angle': round(a % 360, 1), 'color': col, 'hard': n(L.get('hard'), 0, 1), 'src': 'gemini'}
    g = n(j.get('grain'), 0, 1)
    if g is not None:
        out['grain'] = g
    out['say'] = str(j.get('say') or '')[:200]
    return out
