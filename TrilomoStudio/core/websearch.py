"""
websearch.py — "describe what you want" → AI plan (Gemini) → search copyright-safe sources in parallel
→ AI re-rank by looking at thumbnails → user approves → download into the Trilomo library.
Also the model router (Trilomo 0.10): every AI task has its own model chain, daily cap and usage counter.

Sources (all have explicit licences that allow commercial YouTube use):
  video : Pexels (Pexels License), Pixabay (Pixabay Content License), Wikimedia Commons (PD/CC0/CC BY), NASA (PD*)
  image : Pexels, Pixabay, Openverse (CC0/PDM/CC BY), Wikimedia Commons
  audio : Freesound (CC0/CC BY), Openverse audio (CC0/PDM/CC BY)
Excluded on purpose: CC BY-SA, CC BY-NC, CC BY-ND, GFDL, GIPHY/Tenor (mostly copyrighted), anything without a clear licence.
"""
import json, os, re, time, hashlib, base64, threading, urllib.request, urllib.parse, urllib.error, subprocess, shutil, html, tempfile
from concurrent.futures import ThreadPoolExecutor
import lumoguard as LG                   # 1.0.3: Lumo is never drawn by Flow / Gemini (he is an overlay added in the edit)
try:
    import netroute                     # finds a working road to Google (settings proxy / system proxy / direct / VPN ports)
except Exception:                       # pragma: no cover
    netroute = None

UA = 'TrilomoStudio/1.0 (personal media library; contact: local user)'
BROWSER_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
TIMEOUT = 15
GAP_INLINE_BYTES = 16_000
# v11.1 FACE RULE: the face stays REAL. 1.5.4: the flat cartoon eyes + eyebrows + mouth of the final video are the ANIMATED face kit,
# added in the animation - no image draws them (every picture of the character has a plain face). Overrides older wording.
FACE_RULE = ('FACE RULE (strict, overrides any other wording, also the style guide): the protagonist\'s head and face stay PHOTOREALISTIC - '
             'real skin/fur/feathers/scales, real nose/snout/beak, real ears, real head shape, real lighting and texture; do NOT cartoonize, '
             'stylize, simplify or flatten the face or head. The flat cartoon EYES, EYEBROWS and MOUTH of the channel look are separate ANIMATED '
             'layers added later in the animation, so NO image draws them: every picture of the protagonist (character sheet, image_prompt, '
             'char_prompt) shows a PLAIN face - no eyes, no eyebrows, no mouth drawn, no cartoon stickers (an animal keeps its real snout, '
             'muzzle or beak, closed). Never write sticker / cartoon-eye words in an image prompt; put the expression in face_expression and '
             'emotion (they drive the animated face) and show it in the body pose.')
FACE_SHORT = 'photorealistic head with a PLAIN face - no eyes, eyebrows or mouth drawn (they are animated later)'



# ---------------------------------------------------------------- model router (Trilomo 0.10)
# One row per AI task. 'tier' = the chain the code used before the router existed (empty route = exactly that).
TASKS = [
    {'id': 'script',     'fa': 'نوشتن و بهبود اسکریپت',            'tier': 'per-call', 'kind': 'text'},
    {'id': 'ideas',      'fa': 'ایده‌ها، موضوع‌ها و داستان لومو',      'tier': 'per-call', 'kind': 'text'},
    {'id': 'factcheck',  'fa': 'راستی‌آزمایی و بازبینی اسکریپت',       'tier': 'fast',     'kind': 'text'},
    {'id': 'jokes',      'fa': 'شوخی‌ها',                            'tier': 'per-call', 'kind': 'text'},
    {'id': 'storyboard', 'fa': 'استوری‌بورد و پرامپت تصویر',            'tier': 'per-call', 'kind': 'text'},
    {'id': 'image_qc',   'fa': 'داور کیفیت تصویر (یکدستی شخصیت)',      'tier': 'fast',     'kind': 'vision'},
    {'id': 'search',     'fa': 'جست‌وجوی میم و منبع',                  'tier': 'fast',     'kind': 'text'},
    {'id': 'tagging',    'fa': 'برچسب‌زنی کتابخانه (با دیدن تصویر)',    'tier': 'fast',     'kind': 'vision'},
    {'id': 'match',      'fa': 'میم برای هر خط اسکریپت',               'tier': 'fast',     'kind': 'text'},   # 1.3.15: text only -> GapGPT too
    {'id': 'voice_prep', 'fa': 'آماده‌سازی متن برای صدا',               'tier': 'per-call', 'kind': 'text'},
    {'id': 'pack',       'fa': 'بسته‌ی آپلود (عنوان، توضیح، تگ)',      'tier': 'per-call', 'kind': 'text'},
    {'id': 'director',   'fa': 'دستیار کارگردان و تدوین',              'tier': 'quality',  'kind': 'text'},
    {'id': 'qa',         'fa': 'داور QA ایستگاه‌ها (اسکریپت، صدا، ویدیو)', 'tier': 'fast',     'kind': 'vision'},
    {'id': 'predict',    'fa': 'پیش‌بینی و آزمون‌وخطا (داور، منتقد، نسخه‌ها)', 'tier': 'fast', 'kind': 'text'},
    {'id': 'other',      'fa': 'سایر کارها',                           'tier': 'per-call', 'kind': 'text'},
]
TASK_IDS = [t['id'] for t in TASKS]
METHOD_TASK = {
    'plan': 'search', 'fetch': 'search', 'similar': 'search', 'copyright_check': 'search', 'topic_queries': 'ideas',
    'ai_tag_batch': 'tagging', 'script_match': 'match', 'meme_pick': 'match', 'studio': 'director',
    'storyboard': 'storyboard', 'script_review': 'factcheck', 'verify_claims': 'factcheck', 'jokes': 'jokes',
    'write_ideas': 'ideas', 'story_propose': 'ideas', 'lore_parse': 'ideas',
    'write_script': 'script', 'fix_script': 'script', 'improve_script': 'script', 'shorts_from_long': 'script',
    'vox_chunks': 'voice_prep', 'image_qc': 'image_qc', 'upload_pack': 'pack', 'variants': 'predict',
}
# what we know about the free tier (requests per day per key; None = unknown). 'free': False = paid only -> blocked by free-only
MODEL_CATALOG = {
    'gemini-3.5-flash-lite': {'free': True, 'rpd': 500, 'vision': True},
    'gemini-3.1-flash-lite': {'free': True, 'rpd': 500, 'vision': True},
    'gemini-3.8-flash': {'free': True, 'rpd': 20, 'vision': True},
    'gemini-4-hydrogen': {'free': True, 'rpd': 20, 'vision': True},
    'gemini-3.6-flash': {'free': True, 'rpd': None, 'vision': True},
    'gemini-2.5-flash': {'free': True, 'rpd': 250, 'vision': True},
    'gemini-2.5-flash-lite': {'free': True, 'rpd': 1000, 'vision': True},
    'gemini-3-pro': {'free': False, 'rpd': 0, 'vision': True},
    'gemini-3.8-pro': {'free': False, 'rpd': 0, 'vision': True},
    'gemini-3-pro-image': {'free': False, 'rpd': 0, 'vision': True},
}
_TL = threading.local()


class CapReached(RuntimeError):
    """the task's own daily cap (settings › models) is used up -> same handling as an empty quota, no NVIDIA fallback"""


def current_task():
    return getattr(_TL, 'task', None) or 'other'


class task_scope:
    """with task_scope('qa'): ...  -> every Gemini / NVIDIA call inside uses the 'qa' route (nesting: the outer task wins)"""
    def __init__(self, task):
        self.task = task if task in TASK_IDS else 'other'

    def __enter__(self):
        self.prev = getattr(_TL, 'task', None)
        if not self.prev:
            _TL.task = self.task
        return self

    def __exit__(self, *a):
        _TL.task = self.prev


class gap_scope:
    """1.3.8: with gap_scope('claude-opus-5.5' | 'off' | ''): the model picked on the page for this one job.
    '' / None = the routes in settings › models; 'off' = only Gemini; a model id = that GapGPT model for every heavy task inside.
    Nesting: the outer pick wins."""
    def __init__(self, pick):
        self.pick = None if pick is None else str(pick).strip()[:60]

    def __enter__(self):
        self.prev = getattr(_TL, 'gap', None)
        if self.pick is not None and self.prev is None:
            _TL.gap = self.pick
        return self

    def __exit__(self, *a):
        _TL.gap = self.prev


def current_gap():
    return getattr(_TL, 'gap', None)


def _opts_gap(a, k):
    """the per-call pick travels inside the usual opts dict: {'tier': 'quality', 'gap': 'gemini-4-carbon'}"""
    for v in list(a) + list(k.values()):
        if isinstance(v, dict) and isinstance(v.get('gap'), str):
            return v['gap']
    return None


def used_begin():
    """1.3.8: collect every model that answers inside this request (-> «انجام شد با: …» under the result)"""
    _TL.used = []
    _TL.gap_receipts = []


def gap_receipts_take():
    receipts, _TL.gap_receipts = getattr(_TL, 'gap_receipts', None), None
    return receipts or []


def _utf8_size(value):
    return len(value.encode('utf-8'))


def _gap_excerpt(body, budget, keywords):
    sentences = list(dict.fromkeys(part.strip() for part in re.split(r'(?<=[.!?])\s+|\n+', body) if part.strip()))
    priorities = []
    for index, sentence in enumerate(sentences):
        words = set(re.findall(r'[^\W\d_]{4,}', sentence.casefold()))
        score = 3 * len(words & keywords) + int(bool(re.search(r'\d', sentence))) + int(index == 0)
        priorities.append((-score, index, sentence))
    picked = {}
    for _, index, sentence in sorted(priorities):
        size = _utf8_size(sentence) + 1
        if size <= budget:
            picked[index] = sentence
            budget -= size
    return '\n'.join(picked[index] for index in sorted(picked)) or '(No complete excerpt fits this request.)'


def compact_gap_prompt(text):
    from skill import compact_gap_skill

    text = re.sub(r'(?ms)^<<<SKILL\n(.*?)\nSKILL>>>$',
                  lambda match: '<<<SKILL\n' + compact_gap_skill(match[1]) + '\nSKILL>>>', text)
    output_index = text.rfind('\nReturn ONLY JSON')
    if output_index < 0:
        return text
    source_headers = list(re.finditer(r'(?m)^SOURCES(?: \(short\))?:[ \t]*', text[:output_index]))
    if not source_headers:
        return text
    header = source_headers[-1]
    body = text[header.end():output_index]
    entries = list(re.finditer(r'(?ms)^\[(S\d+)\] ([^\n]+)\n(.*?)(?=^\[S\d+\] |\Z)', body.lstrip()))
    if not entries:
        return text
    context = '\n'.join(re.findall(r'(?mi)^(?:TOPIC / TITLE|CREATOR NOTES|CLAIMS):[^\n]+', text[:header.start()]))
    keywords = set(re.findall(r'[^\W\d_]{4,}', context.casefold()))
    intro = '\nVerbatim excerpts. Only cite facts supported by these quotations.\n'
    headings = [f'[{entry[1]}] {entry[2]}\n' for entry in entries]
    overhead = _utf8_size(text[:header.end()] + intro + '\n'.join(headings) + '\n' + text[output_index:])
    budget = max(0, min(4_800, GAP_INLINE_BYTES - 256 - overhead) // len(entries) - 64)
    if _utf8_size(body) <= budget * len(entries):
        return text
    excerpts = [heading + _gap_excerpt(entry[3], budget, keywords) for heading, entry in zip(headings, entries)]
    return text[:header.end()].rstrip() + intro + '\n\n'.join(excerpts) + '\n' + text[output_index:]


def used_take():
    u, _TL.used = getattr(_TL, 'used', None), None
    out, seen = [], set()
    for e in u or []:
        key = (e.get('task'), e.get('model'), e.get('fail', ''))
        if key not in seen:
            seen.add(key); out.append(e)
    return out[:12]


def _note_used(e):
    u = getattr(_TL, 'used', None)
    if u is not None and len(u) < 60:
        u.append({k: v for k, v in e.items() if k in ('task', 'model', 'via', 'fail', 'fallback', 'secs', 'thought', 'served', 'route_unverified', 'effort_unavailable')})


def _routed(fn, task):
    def w(*a, **k):
        previous = getattr(_TL, 'script_reply_kind', None)
        _TL.script_reply_kind = {'write_script': 'write', 'write_ideas': 'ideas', 'shorts_from_long': 'shorts',
                                 'improve_script': 'write', 'script_match': 'match', 'storyboard': 'storyboard',
                                 'script_review': 'review', 'jokes': 'jokes', 'fix_script': 'write',
                                 'story_propose': 'story'}.get(fn.__name__)
        try:
            with task_scope(task), gap_scope(_opts_gap(a, k)):
                return fn(*a, **k)
        finally:
            _TL.script_reply_kind = previous
    w.__name__, w.__doc__, w.__wrapped__ = fn.__name__, fn.__doc__, fn
    return w


def _pday():
    return time.strftime('%Y-%m-%d', time.gmtime(time.time() - 8 * 3600))


# 1.3.1: every script-side AI (doctor, jokes) gets the cameo rules from core/skill/references/02_characters.md, so the
# picture rule in the style guide ("the mascot is never drawn") is never read as "no Lumo in the script"
RULE_NAMES_FA = ['قلاب زیر ۲ ثانیه با موقعیت غیرممکن «تو»', 'تضاد دو دنیا', 'نردبان عددی', 'موقعیت → بدتر می‌شود → شوخی خشک',
                 'بالا رفتن خطر هر چند ثانیه', 'یک فکت واقعی و قابل‌بررسی در هر پله', 'پایان چرخشی (خط آخر به خط اول برمی‌گردد)']
# 1.3.12: the self-check of SKILL.md (workflow step 6 + non-negotiables), item by item - the reviewer must judge each
SELF_CHECK = [
    ('Every specific claim is true and could be backed by a source quote (no restated myth; a hypothetical "you" is fine).', 'هر ادعا درست و قابل‌استناد است (افسانه تکرار نشده)'),
    ('No banned AI phrase from 04_humor section 4 appears, not even once.', 'هیچ عبارت ممنوعه‌ی هوش مصنوعی (۰۴_humor بخش ۴) نیست'),
    ('Word count is 180-240 and the read time 45-60 s.', 'تعداد کلمه ۱۸۰ تا ۲۴۰ و زمان ۴۵ تا ۶۰ ثانیه'),
    ('The hook lands in under 2 seconds.', 'قلاب زیر ۲ ثانیه می‌نشیند'),
    ('The last line loops into the first line.', 'خط آخر به خط اول وصل می‌شود'),
    ('The first spoken line states the promise of the title.', 'خط اول، قول عنوان را می‌گوید'),
    ("Insults are cut off before the bad word (advertiser-safe); no profanity, gore, smoking or drugs.", 'توهین‌ها قبل از کلمه‌ی بد قطع می‌شوند (امن برای تبلیغ)'),
    ('At most ONE harsh narrator moment; the narrator insults the interruption, never Lumo\'s worth.', 'حداکثر یک لحظه‌ی تند راوی؛ راوی هرگز به ارزش لومو توهین نمی‌کند'),
    ('Lumo: 2-3 cameos of max ~3 s, never in the hook, inside the topic, each doubles as a joke beat; Lumo is a dry, washed-up last trilobite, hurt but never broken — never goofy, childish, smug or mean.', 'لومو: ۲-۳ حضور کوتاه، نه در قلاب، داخل موضوع؛ یک تریلوبیتِ کهنه‌کارِ خشک، آسیب‌دیده اما تسلیم‌نشده — هرگز احمقانه/کودکانه/بدجنس'),
    ('HAND line: at most one, only inside a Lumo cameo, not in the first 3 s, never violent.', 'خط HAND: حداکثر یکی، فقط داخل حضور لومو، نه در ۳ ثانیه‌ی اول'),
    ('The Short stands alone: a first-time viewer understands everything.', 'شورت مستقل است؛ بیننده‌ی تازه همه‌چیز را می‌فهمد'),
    ("No '!' in narrator lines; most lines are plain facts told flatly (deadpan).", "در خط‌های راوی '!' نیست؛ لحن خشک و بی‌هیجان"),
]
SELF_CHECK_EN = '\n'.join('%d. %s' % (i, x[0]) for i, x in enumerate(SELF_CHECK, 1))
SELF_CHECK_FA = [x[1] for x in SELF_CHECK]

LUMO_SCRIPT_RULE = """LUMO RULE (channel canon, overrides any other reading of the style guide): Lumo, a naive cartoon trilobite, is the channel's
recurring mascot and a REQUIRED part of every Short. Lines starting with "LUMO:" are his cameos. A Short has 2-3 cameos, each at most
about 3 seconds and 12 spoken words including the Narrator's dry reaction; never in the hook (first 3 s); the first after the 2nd rung
(about 12-20 s), the second around the middle, an optional third as a silent gag or a wave in the last frame that must not break the
loop. Each cameo sits inside the current rung and IS the deadpan joke beat. "Never a mascot" in the style guide is a PICTURE rule (the
image protagonist is never the mascot; Lumo is a 2D overlay added in the edit) - it is NOT a script rule. NEVER flag Lumo's presence as
a problem and NEVER remove LUMO lines; judge only whether the cameos follow these rules (count, length, timing, inside the topic) and
fix them if not. If the script has no LUMO line, add 2 that follow the rules.
LUMO'S CHARACTER (1.5.11 canon): a dry, low-energy, washed-up last trilobite - a former apex predator who refuses to accept that
his era is over. He is HURT BUT NEVER BROKEN: when the Narrator knocks him down, his face shows it for one beat, then he catches
himself out of pride, puts his deadpan face back on, and tries again. He is proud, stubborn and dry, not naive-childish and not
adoring. Sharp tongue and deadpan belong to the Narrator only; Lumo is never smug, gigachad, creepy, eyeroll, rage or facepalm, and
never resents the Narrator. He gets facts wrong with total confidence (and once in a while turns out to be right, which embarrasses
the Narrator), and is only ever scared of the TOPIC (a predator, a disaster), never of the Narrator. His childish vocabulary (yay,
hi mom, best friend, nickname, hehe, wow) is banned, and his lines never carry an exclamation mark. The Narrator's cruelest weapon
is control of the edit (the cut gag), not volume.
Lines starting with "HAND:" are silent stage directions for the Narrator's hand: keep them as they are (never count them as words,
never voice them, at most one per Short)."""

class Web:
    def __init__(self, cfg, data_dir, ffmpeg='ffmpeg', nowin=0):
        self.cfg, self.ffmpeg, self.nowin = cfg, ffmpeg, nowin
        self.apply_proxy()
        self.cache = os.path.join(data_dir, 'webcache'); os.makedirs(self.cache, exist_ok=True)
        self.usage_p = os.path.join(data_dir, 'gemini_usage.json')
        self.kstate_p = os.path.join(data_dir, 'gemini_keys_state.json')
        self.last_used = {}
        self.last_plan = None
        self.tusage_p = os.path.join(data_dir, 'model_usage.json')
        self._tlock = threading.Lock()
        self.gap = None            # 1.3.7: gapgpt.GapGPT, set by the engine (heavy text tasks go there before Gemini)
        self.gap_last = {}

    # ------------------------------------------------------------ model router
    def route(self, task=None):
        r = (self.cfg.get('model_routes') or {}).get(task or current_task()) or {}
        return {'chain': [m for m in (r.get('chain') or []) if str(m).strip()], 'cap': int(r.get('cap') or 0),
                'nim': r.get('nim', True) is not False}

    def free_ok(self, m):
        if not self.cfg.get('free_only', True):
            return True
        return (MODEL_CATALOG.get(m) or {}).get('free', True) is not False

    def _route_models(self, models):
        """the task's own chain replaces the default one; free-only removes paid models; a daily cap stops the task"""
        task = current_task(); r = self.route(task)
        if r['cap'] and self.task_used(task) >= r['cap']:
            raise CapReached('GEMINI_QUOTA')
        ms = r['chain'] or list(models or self.models_for())
        ok = [m for m in ms if self.free_ok(m)]
        if not ok:
            raise RuntimeError('PAID_MODEL_BLOCKED')
        return ok

    def task_usage(self):
        day = _pday()
        try:
            u = json.load(open(self.tusage_p, encoding='utf-8'))
        except Exception:
            u = {}
        return u if u.get('day') == day else {'day': day, 'tasks': {}}

    def task_used(self, task):
        """Gemini/NVIDIA requests of the task today (GapGPT answers do not use the Gemini daily cap)"""
        return sum(n for m, n in (self.task_usage().get('tasks', {}).get(task) or {}).items() if not str(m).startswith('gapgpt/'))

    def _tcount(self, model):
        with self._tlock:
            u = self.task_usage(); t = u['tasks'].setdefault(current_task(), {}); t[model] = t.get(model, 0) + 1
            try:
                tmp = self.tusage_p + '.tmp'; json.dump(u, open(tmp, 'w', encoding='utf-8')); os.replace(tmp, self.tusage_p)
            except Exception:
                pass

    def routes_info(self):
        u = self.task_usage().get('tasks', {})
        rows = []
        for t in TASKS:
            r = self.route(t['id'])
            default = self.models_for({'tier': 'quality'}) if t['tier'] == 'quality' else self.models_for({'tier': 'fast'})
            rows.append({**t, 'chain': r['chain'], 'cap': r['cap'], 'nim': r['nim'], 'default': default,
                         'used': u.get(t['id']) or {}, 'used_n': self.task_used(t['id']),
                         'gap': self.gap.model_for(t['id']) if self.gap is not None else ''})
        return rows

    # ------------------------------------------------------------ http helpers
    def _get(self, url, headers=None, ttl=86400, raw=False):
        key = hashlib.sha1((url + json.dumps(headers or {}, sort_keys=True)).encode()).hexdigest()
        cp = os.path.join(self.cache, key + ('.bin' if raw else '.json'))
        if ttl and os.path.exists(cp) and time.time() - os.path.getmtime(cp) < ttl:  # Pixabay asks for 24h caching
            b = open(cp, 'rb').read(); return b if raw else json.loads(b)
        req = urllib.request.Request(url, headers={'User-Agent': UA, **(headers or {})})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            b = r.read()
        if ttl:
            open(cp, 'wb').write(b)
        return b if raw else json.loads(b)

    def _post(self, url, body, headers=None, timeout=60):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST',
                                     headers={'User-Agent': UA, 'Content-Type': 'application/json', **(headers or {})})
        if netroute is not None and 'googleapis.com' in url:
            with netroute.open(req, timeout=timeout, cfg_px=self.cfg.get('proxy') or '') as r:
                return json.loads(r.read())
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    def apply_proxy(self):
        """optional proxy (e.g. http://127.0.0.1:10809 from v2rayN / Clash) — Gemini rejects Iranian IPs"""
        px = (self.cfg.get('proxy') or '').strip()
        h = urllib.request.ProxyHandler({'http': px, 'https': px} if px else None)  # None = use system/env proxy
        urllib.request.install_opener(urllib.request.build_opener(h))

    def gemini_keys(self):
        """main key + backup keys from other accounts, in the order they are used"""
        ks = [(self.cfg.get('keys') or {}).get('gemini', '')] + list(self.cfg.get('gemini_extra') or [])
        return [k for k in dict.fromkeys(str(x).strip() for x in ks) if k]

    def key(self, name):
        if name == 'gemini':
            g = self.gemini_keys(); return g[0] if g else ''
        return (self.cfg.get('keys') or {}).get(name, '').strip()

    # ---- per-key / per-model quota memory (resets with Google's Pacific day)
    _klock = threading.Lock()

    def _kstate(self):
        day = time.strftime('%Y-%m-%d', time.gmtime(time.time() - 8 * 3600))
        try:
            st = json.load(open(self.kstate_p, encoding='utf-8'))
        except Exception:
            st = {}
        if st.get('day') != day:
            st = {'day': day, 'ex': {}, 'bad': st.get('bad', {}), 'cool': {}, 'use': {}}
        return st

    def _ksave(self, st):
        try:
            json.dump(st, open(self.kstate_p, 'w', encoding='utf-8'))
        except Exception:
            pass

    def key_status(self):
        st = self._kstate(); out = []
        for i, k in enumerate(self.gemini_keys()):
            hk = _hk(k)
            out.append({'n': i + 1, 'masked': '•' * 8 + k[-4:], 'used': st['use'].get(hk, {}), 'total': sum(st['use'].get(hk, {}).values()),
                        'exhausted': sorted(x.split('|', 1)[1] for x in st['ex'] if x.startswith(hk + '|')), 'bad': st['bad'].get(hk, '')})
        return out

    def test_key(self, k):
        m = (self.cfg.get('gemini_models') or ['gemini-3.5-flash-lite'])[0]
        try:
            self._post(f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent',
                       {'contents': [{'role': 'user', 'parts': [{'text': 'Reply: ok'}]}]}, {'x-goog-api-key': k}, timeout=40)
            st = self._kstate(); st['bad'].pop(_hk(k), None); self._ksave(st)
            return 'ok'
        except urllib.error.HTTPError as e:
            msg = e.read().decode('utf-8', 'ignore')
            if 'location' in msg.lower():
                return 'GEMINI_LOCATION'
            return {429: 'HTTP 429 · سهمیه پر', 400: 'HTTP 400 · کلید نامعتبر', 403: 'HTTP 403 · دسترسی ندارد'}.get(e.code, f'HTTP {e.code}')
        except Exception as e:
            if str(e) == 'GEMINI_NET':
                return 'اتصال به گوگل برقرار نشد (VPN / Proxy)'
            return str(e)[:100]

    def test_nim(self):
        if not self.key('nvidia'):
            return 'no key'
        try:
            r = self.nim([{'text': 'Reply with the single word: ok'}], json_mode=False, models=[self.nim_models()[-1]], timeout=60)
            return 'ok' if r else 'empty'
        except RuntimeError as e:
            return str(e)[:140]

    def models_for(self, opts=None):
        o = opts or {}
        tier = o.get('tier') or ('quality' if o.get('quality') else 'fast')
        base = list(self.cfg.get('gemini_models') or ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.8-flash'])
        if tier == 'hydrogen':
            return ['gemini-4-hydrogen', 'gemini-3.8-flash'] + [m for m in base if m != 'gemini-3.8-flash']
        if tier == 'quality':
            return ['gemini-3.8-flash'] + [m for m in base if m != 'gemini-3.8-flash']
        return base

    # ------------------------------------------------------------ Gemini
    def usage(self):
        """Gemini requests made today (Pacific day = when Google resets the free quota)"""
        day = time.strftime('%Y-%m-%d', time.gmtime(time.time() - 8 * 3600))
        try:
            u = json.load(open(self.usage_p, encoding='utf-8'))
        except Exception:
            u = {}
        return day, (u if u.get('day') == day else {'day': day, 'n': 0, 'by_model': {}})

    def _count(self, model):
        day, u = self.usage()
        u['n'] = u.get('n', 0) + 1; u.setdefault('by_model', {})[model] = u['by_model'].get(model, 0) + 1
        try:
            json.dump(u, open(self.usage_p, 'w', encoding='utf-8'))
        except Exception:
            pass

    # ------------------------------------------------------------ NVIDIA NIM (free, ~40 RPM): backup + jury
    NIM_URL = 'https://integrate.api.nvidia.com/v1/chat/completions'
    NIM_DEFAULT = ['moonshotai/kimi-k3.1-pro', 'deepseek-ai/deepseek-v4.1-flash', 'z-ai/glm-5.3-flash']
    _nim_cool = {}

    def nim_models(self):
        return [m for m in (self.cfg.get('nim_models') or self.NIM_DEFAULT) if m]

    def nim(self, parts, json_mode=True, temperature=0.4, models=None, timeout=170):
        """OpenAI-compatible call to build.nvidia.com free endpoints. Text parts only."""
        k = self.key('nvidia')
        if not k:
            raise RuntimeError('NO_NIM_KEY')
        text = '\n'.join(p['text'] for p in parts if isinstance(p, dict) and p.get('text'))
        if json_mode:
            text += '\n\nReturn ONLY one valid JSON object. No markdown fences, no commentary before or after.'
        last = None
        for m in (models or self.nim_models()):
            if self._nim_cool.get(m, 0) > time.time():
                last = f'{m}: cooling'; continue
            body = {'model': m, 'messages': [{'role': 'user', 'content': text}], 'temperature': temperature, 'max_tokens': 16384, 'stream': False}
            try:
                j = self._post(self.cfg.get('nim_url') or self.NIM_URL, body, {'Authorization': 'Bearer ' + k, 'Accept': 'application/json'}, timeout=timeout)
            except urllib.error.HTTPError as e:
                msg = e.read().decode('utf-8', 'ignore')[:300]
                if e.code in (401, 403) and re.search(r'auth|key|forbidden|unauthori', msg, re.I):
                    raise RuntimeError('NIM_BAD_KEY')
                if e.code == 429:
                    self._nim_cool[m] = time.time() + 65
                last = f'{m}: HTTP {e.code} {msg[:120]}'; continue
            except Exception as e:
                last = f'{m}: {e}'; continue
            try:
                txt = j['choices'][0]['message'].get('content') or ''
            except Exception:
                last = f'{m}: bad response'; continue
            txt = re.sub(r'<think>.*?</think>', '', txt, flags=re.S).strip()
            self.last_used = {'model': '⚡ NVIDIA · ' + m.split('/')[-1], 'key': 'NIM', 'fallback': True, 'task': current_task()}; _note_used(self.last_used)
            self._tcount('nvidia/' + m.split('/')[-1])
            if not json_mode:
                return txt
            try:
                return json.loads(_strip_fence(txt))
            except Exception:
                a_, b_ = txt.find('{'), txt.rfind('}')
                if a_ >= 0 and b_ > a_:
                    try:
                        return json.loads(txt[a_:b_ + 1])
                    except Exception:
                        pass
                last = f'{m}: JSON نامعتبر'; continue
        raise RuntimeError(last or 'NIM_FAILED')

    def _gap_try(self, parts, json_mode):
        """1.3.7: a heavy text task with a GapGPT model chosen -> GapGPT first. None = not used / failed (-> Gemini)."""
        gp = self.gap
        if gp is None:
            return None
        task = current_task()
        try:
            mid = gp.model_for(task, current_gap())
        except Exception:
            return None
        if not mid:
            return None
        if not parts:
            return None
        text_parts, attachment_paths, temp_paths = [], [], []
        mime_ext = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp',
                    'application/pdf': '.pdf', 'text/plain': '.txt', 'text/markdown': '.md', 'text/csv': '.csv',
                    'application/json': '.json', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': '.xlsx',
                    'audio/mpeg': '.mp3', 'audio/wav': '.wav', 'audio/ogg': '.ogg',
                    'video/mp4': '.mp4', 'video/quicktime': '.mov'}
        for part in parts:
            if not isinstance(part, dict):
                raise RuntimeError(f'GAPGPT_MEDIA_UNSUPPORTED[{task}]: unsupported input part')
            if isinstance(part.get('text'), str):
                text_parts.append(part['text']); continue
            inline = part.get('inline_data') or part.get('inlineData')
            path = part.get('file_path') or part.get('path')
            if inline and isinstance(inline, dict):
                mime = str(inline.get('mime_type') or inline.get('mimeType') or '').lower()
                ext = mime_ext.get(mime)
                if not ext or not inline.get('data'):
                    raise RuntimeError(f'GAPGPT_MEDIA_UNSUPPORTED[{task}]: unsupported MIME type {mime or "unknown"}')
                try:
                    raw = base64.b64decode(re.sub(r'\s+', '', str(inline['data'])))
                    fd, path = tempfile.mkstemp(prefix='trilomo_gap_media_', suffix=ext)
                    with os.fdopen(fd, 'wb') as f: f.write(raw)
                    temp_paths.append(path)
                except Exception as e:
                    raise RuntimeError(f'GAPGPT_MEDIA_UNSUPPORTED[{task}]: could not stage attachment: {str(e)[:100]}')
            if path:
                ext = os.path.splitext(str(path))[1].lower()
                if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.pdf', '.txt', '.md') or not os.path.isfile(path):
                    raise RuntimeError(f'GAPGPT_MEDIA_UNSUPPORTED[{task}]: unsupported or missing file {ext or "(no extension)"}')
                attachment_paths.append(os.path.abspath(str(path)))
                continue
            raise RuntimeError(f'GAPGPT_MEDIA_UNSUPPORTED[{task}]: unrecognized file/image input')
        text = '\n\n'.join(text_parts).strip()
        if not text and not attachment_paths:
            return None
        try:
            eff = gp.effort_for(task, mid, current_gap())            # 1.3.11: effort picked on the page / saved for the task
        except Exception:
            eff = ''
        tag = (' · تلاش ' + gp.effort_label(eff)) if eff else ''
        try:
            request_text = compact_gap_prompt(text)
            size = _utf8_size(request_text)
            if size > GAP_INLINE_BYTES - (128 if json_mode else 0):
                raise RuntimeError(f'GAP_TOO_LONG: compact message is {size} bytes; shorten the custom input')
            if not text and attachment_paths:
                request_text = 'Read the attached file(s) and complete the task implied by the surrounding workflow. If no task is clear, describe the files briefly.'
            reply_kind = getattr(_TL, 'script_reply_kind', None)
            raw_opt = {'keep_raw': True} if reply_kind else {}
            r = gp.ask(request_text, mid, json_mode=json_mode, task=task, effort=eff,
                       attachment_paths=attachment_paths or None, **raw_opt)
        except Exception as e:
            self.gap_last = {'task': task, 'model': mid, 'err': str(e)[:200], 't': time.time()}
            try:
                fa = gp.err_fa(e)
            except Exception:
                fa = str(e)[:160]
            _note_used({'task': task, 'model': 'GapGPT · ' + gp.name_of(mid) + tag, 'fail': fa})
            for tmp in temp_paths:
                try: os.unlink(tmp)
                except OSError: pass
            return None
        for tmp in temp_paths:
            try: os.unlink(tmp)
            except OSError: pass
        # 1.3.12: how long it really worked, whether it thought, what the server says answered (shown under the result)
        self.last_used = {'model': 'GapGPT · ' + r['name'] + tag, 'key': 'GapGPT', 'via': r.get('via'), 'task': task, 'effort': eff}
        for k in ('secs', 'thought', 'served', 'route_unverified', 'effort_unavailable'):
            if r.get(k):
                self.last_used[k] = r[k]
        _note_used(self.last_used)
        self.gap_last = {'task': task, 'model': mid, 'ok': True, 't': time.time()}
        self._tcount('gapgpt/' + mid)
        receipts = getattr(_TL, 'gap_receipts', None)
        if receipts is not None and r.get('_ui_receipt'):
            receipts.append(r['_ui_receipt'])
        data = r['data']
        if reply_kind and json_mode:
            from script_import import structured_reply
            return structured_reply(reply_kind, data, r['text'])
        return data

    def gemini(self, parts, json_mode=True, temperature=0.4, models=None):
        """GapGPT-first for routed jobs. A per-job explicit GapGPT pick is fail-closed:
        if GapGPT cannot answer, do not silently send the job to Gemini/NVIDIA. Unselected jobs keep the legacy fallback chain."""
        selected = current_gap()
        task = current_task()
        strict = bool(selected and selected != 'off')
        gp = getattr(self, 'gap', None)
        if strict:
            # Validate a page choice before attempting. An empty model before @effort means
            # «use this task's saved GapGPT model, but override its effort» (e.g. @high).
            mid = str(selected).strip().partition('@')[0]
            try:
                resolved = gp.model_for(task, selected)
                if not resolved:
                    raise RuntimeError('No GapGPT model is configured for this task')
                if mid:
                    gp.model(mid)  # explicit page model must exist; never substitute another model
                else:
                    gp.model(resolved)
            except Exception as e:
                raise RuntimeError(f'GAPGPT_ONLY_MODEL[{task}]: {str(e)[:240]}')
        elif selected != 'off' and gp is not None:
            # A model saved in Settings > Models is also a deliberate provider choice.
            try:
                strict = bool(gp.model_for(task, None))
            except Exception:
                strict = False
        g = self._gap_try(parts, json_mode)
        if g is not None:
            return g
        if strict:
            # A selected GapGPT model is a hard provider choice, not a preference.
            # This prevents a Gemini/NVIDIA answer from being mislabeled as a GapGPT result.
            last = getattr(self, 'gap_last', {}) or {}
            reason = last.get('err') or last.get('reason') or 'GapGPT did not return a completed response'
            raise RuntimeError(f'GAPGPT_ONLY_FAILED[{task}]: {str(reason)[:300]}')
        try:
            return self._gemini_only(parts, json_mode, temperature, models)
        except RuntimeError as e:
            text_only = all(isinstance(p, dict) and set(p) <= {'text'} for p in parts)
            if selected == 'off' or str(e) == 'PAID_MODEL_BLOCKED' or isinstance(e, CapReached):
                raise
            if not (text_only and self.cfg.get('nim_fallback', True) and self.key('nvidia') and self.route()['nim']):
                raise
            try:
                return self.nim(parts, json_mode, temperature)
            except RuntimeError as e2:
                raise RuntimeError(f'{e} | NVIDIA: {e2}')

    def _gemini_only(self, parts, json_mode=True, temperature=0.4, models=None):
        """Model chain x key chain. For each model (best first) try the keys in order; a key that hit its DAILY
        quota for that model is skipped until Google's reset, a per-minute limit only cools it for 65 s."""
        keys = self.gemini_keys()
        if not keys:
            raise RuntimeError('NO_GEMINI_KEY')
        models = self._route_models(models)
        last, quota, badkeys = None, False, 0
        for m in models:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent'
            body = {'contents': [{'role': 'user', 'parts': parts}],
                    'generationConfig': {'temperature': temperature, **({'responseMimeType': 'application/json'} if json_mode else {})}}
            for idx, k in enumerate(keys):
                hk = _hk(k); slot = f'{hk}|{m}'
                with self._klock:
                    st = self._kstate()
                if st['bad'].get(hk):
                    badkeys += 1; continue
                if st['ex'].get(slot) or st['cool'].get(slot, 0) > time.time():
                    quota = True; continue
                try:
                    j = self._post(url, body, {'x-goog-api-key': k}, timeout=180 if 'hydrogen' in m else 90)
                except urllib.error.HTTPError as e:
                    msg = e.read().decode('utf-8', 'ignore')[:600]
                    if 'location is not supported' in msg.lower() or ('FAILED_PRECONDITION' in msg and 'location' in msg.lower()):
                        raise RuntimeError('GEMINI_LOCATION')
                    with self._klock:
                        st = self._kstate()
                        if e.code == 429:
                            quota = True
                            if re.search(r'per.?day|PerDay|daily|limit: 0', msg, re.I):
                                st['ex'][slot] = 1
                            else:
                                st['cool'][slot] = time.time() + 65
                            self._ksave(st); last = 'GEMINI_QUOTA'; continue
                        if e.code in (400, 401, 403) and re.search(r'API key not valid|API_KEY_INVALID|key expired|API key expired', msg, re.I):
                            st['bad'][hk] = msg[:160]; self._ksave(st); last = 'GEMINI_BAD_KEY'; badkeys += 1; continue
                        if e.code == 403:  # model not allowed for this key/tier -> skip this key for this model today
                            st['ex'][slot] = 1; self._ksave(st); last = f'{m}: HTTP 403'; continue
                    if e.code == 404:
                        last = f'{m}: model not available'; break
                    last = f'{m}: HTTP {e.code} {msg[:200]}'; continue
                except Exception as e:
                    if str(e) == 'GEMINI_NET':          # no road to Google at all: other models / keys would fail the same way
                        raise RuntimeError('GEMINI_NET')
                    last = f'{m}: {e}'; continue
                with self._klock:
                    st = self._kstate(); u = st['use'].setdefault(hk, {}); u[m] = u.get(m, 0) + 1; self._ksave(st)
                self._count(m); self._tcount(m); self.last_used = {'model': m, 'key': idx + 1, 'task': current_task()}; _note_used(self.last_used)
                try:
                    txt = ''.join(p.get('text', '') for p in j['candidates'][0]['content']['parts'])
                    return json.loads(_strip_fence(txt)) if json_mode else txt
                except Exception as e:
                    last = f'{m}: bad response ({e})'; break  # try the next model
        if quota:
            raise RuntimeError('GEMINI_QUOTA')
        if last == 'GEMINI_BAD_KEY' or (badkeys and not last):
            raise RuntimeError('GEMINI_BAD_KEY')
        raise RuntimeError(last or 'GEMINI_FAILED')

    PLAN_PROMPT = """You are the search brain of "Trilomo Studio", a meme/b-roll finder for a faceless English YouTube channel
(Pinicore-style animated history & nature facts Shorts, deadpan humour, audience US/UK/CA/AU).
The user (who usually writes in Persian) describes what they need for an edit. Understand the *comedic or emotional beat*
behind the request and turn it into searches for COPYRIGHT-SAFE stock libraries (Pexels, Pixabay, Wikimedia Commons,
Freesound, Openverse, NASA). These libraries do NOT contain famous memes, movie or TV clips, so translate the *feeling*
into literal, visual, stock-style descriptions (e.g. "Surprised Pikachu" -> "shocked man open mouth close up";
"vine boom" -> "deep boom impact hit"; "sad violin" -> "sad violin short sting").

User request: <<<{q}>>>
Kinds the user ticked: {kinds}

Return ONLY JSON with this schema:
{{
 "understood_fa": "one short Persian sentence: what you understood they need and for what beat",
 "video_queries": ["2-3 short English stock-video queries, 2-5 words each, most likely first"],
 "image_queries": ["2 short English queries for photos / illustrations / reaction images"],
 "audio_queries": ["2-3 short English sound-effect queries, Freesound style (e.g. 'boom impact', 'crowd gasp', 'cartoon slide whistle')"],
 "archival": true/false (true if historical/old footage or real historical events/people would fit, e.g. 1930s soldiers, old film),
 "archival_queries": ["0-2 English queries for public-domain archival film or photos (Wikimedia Commons style)"],
 "space": true/false (true if space / rockets / planets fit),
 "tags": ["3-6 lowercase english tags for the library, e.g. shocked, reaction, punchline"],
 "meme_queries": ["2-4 names of REAL popular memes / reaction GIFs / meme templates that fit, written the way people search meme sites (e.g. 'grinch grin', 'evil kermit', 'mr burns excellent', 'evil grin')"],
 "youtube_queries": ["2-3 YouTube searches that find SHORT meme clips: green screen templates, reaction clips, meme sound effects (e.g. 'evil grin meme green screen', 'evil laugh meme template')"],
 "meme_sound_queries": ["1-2 very short searches for a meme soundboard like MyInstants (e.g. 'evil laugh', 'vine boom', 'bruh')"],
 "famous_memes": [
   {{"name": "exact well-known meme name that fits this beat",
     "why_fa": "one Persian sentence why it fits",
     "kym": "search words for knowyourmeme.com",
     "recreate_prompt": "English image/video-generation prompt to make an ORIGINAL copyright-free version in our style: realistic AI-generated scene + a photorealistic character whose face stays real and plain (no eyes, eyebrows or mouth drawn - the cartoon face is animated later) + one bold single-word caption. Describe the situation, pose, emotion and camera; DO NOT name or depict the real person, actor, show or copyrighted character."}}
 ]
}}
Give 2-4 famous_memes. meme_queries/youtube_queries must target the actual well-known memes (the user wants real memes too). Keep queries concrete and visual. No markdown."""

    def plan(self, q, kinds):
        has_fa = bool(re.search(r'[\u0600-\u06FF]', q))
        try:
            p = self.gemini([{'text': self.PLAN_PROMPT.format(q=q, kinds=', '.join(kinds))}])
            p['_ai'] = True
        except RuntimeError as e:
            err = str(e)
            base = q if not has_fa else ''
            p = {'understood_fa': '', 'video_queries': [base] if base else [], 'image_queries': [base] if base else [],
                 'audio_queries': [base] if base else [], 'archival': False, 'archival_queries': [], 'space': False,
                 'tags': [], 'famous_memes': [], '_ai': False, '_error': err,
                 'meme_queries': [base] if base else [], 'youtube_queries': [base + ' meme green screen', base + ' meme'] if base else [],
                 'meme_sound_queries': [base] if base else []}
        if not p.get('_ai') and re.search(r'space|rocket|nasa|planet|moon|astronaut|galaxy|mars|orbit', q, re.I):
            p['space'] = True
        for k in ('video_queries', 'image_queries', 'audio_queries', 'archival_queries', 'youtube_queries', 'meme_sound_queries'):
            p[k] = [s.strip()[:100] for s in (p.get(k) or []) if isinstance(s, str) and s.strip()][:3]
        p['meme_queries'] = [s.strip()[:80] for s in (p.get('meme_queries') or []) if isinstance(s, str) and s.strip()][:4]
        # famous meme names are great search terms for meme sites too
        for m in p.get('famous_memes') or []:
            nm = (m.get('name') or '').strip() if isinstance(m, dict) else ''
            if nm and nm.lower() not in [x.lower() for x in p['meme_queries']] and len(p['meme_queries']) < 5:
                p['meme_queries'].append(nm[:80])
        self.last_plan = p
        return p

    # ------------------------------------------------------------ licences
    def allow_by(self):
        return self.cfg.get('allow_cc_by', True)

    @staticmethod
    def lic(code, url='', label=''):
        """→ (color, label). green = no attribution needed, yellow = attribution required / verify"""
        m = {'cc0': ('green', 'CC0 — public domain'), 'pdm': ('green', 'Public Domain'), 'pexels': ('green', 'Pexels License'),
             'pixabay': ('green', 'Pixabay Content License'), 'by': ('green', 'CC BY — credit required'),
             'nasa': ('green', 'NASA — public domain'), 'meme': ('red', '© copyrighted meme — reference / own risk'), 'nasa?': ('yellow', 'NASA site, 3rd-party credit — verify')}
        c, l = m.get(code, ('red', label or code))
        return c, (label or l)

    # ------------------------------------------------------------ sources
    def pexels_video(self, q, n=12):
        k = self.key('pexels')
        if not k:
            return []
        qs = urllib.parse.urlencode({'query': q, 'per_page': n})
        try:
            j = self._get(f'https://api.pexels.com/v1/videos/search?{qs}', {'Authorization': k})
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            j = self._get(f'https://api.pexels.com/videos/search?{qs}', {'Authorization': k})
        out = []
        for v in j.get('videos', []):
            files = [f for f in v.get('video_files', []) if 'mp4' in (f.get('file_type') or '') and f.get('link')]
            if not files:
                continue
            files.sort(key=lambda f: (f.get('height') or 0))
            best = [f for f in files if (f.get('height') or 0) <= 1080 and (f.get('width') or 0) <= 1920] or files
            small = [f for f in files if (f.get('height') or 0) >= 240] or files
            u = v.get('user') or {}
            out.append(self._r('pexels', v['id'], 'video', _title_from_url(v.get('url', '')) or q, _pexels_img(v.get('image', ''), 360),
                               small[0]['link'], best[-1]['link'], best[-1].get('width'), best[-1].get('height'), v.get('duration'),
                               u.get('name', ''), u.get('url', ''), v.get('url', ''), 'pexels', 'https://www.pexels.com/license/', q))
        return out

    def pexels_image(self, q, n=10):
        k = self.key('pexels')
        if not k:
            return []
        j = self._get('https://api.pexels.com/v1/search?' + urllib.parse.urlencode({'query': q, 'per_page': n}), {'Authorization': k})
        out = []
        for p in j.get('photos', []):
            s = p.get('src', {})
            out.append(self._r('pexels', p['id'], 'image', p.get('alt') or q, s.get('medium') or s.get('small'), s.get('large'),
                               s.get('large2x') or s.get('original'), p.get('width'), p.get('height'), 0,
                               p.get('photographer', ''), p.get('photographer_url', ''), p.get('url', ''), 'pexels', 'https://www.pexels.com/license/', q))
        return out

    def pixabay_video(self, q, n=12):
        k = self.key('pixabay')
        if not k:
            return []
        j = self._get('https://pixabay.com/api/videos/?' + urllib.parse.urlencode({'key': k, 'q': q[:100], 'per_page': max(3, n), 'safesearch': 'true'}))
        out = []
        for h in j.get('hits', []):
            vs = h.get('videos', {})
            dl = vs.get('medium') if (vs.get('medium') or {}).get('url') else vs.get('small')
            pv = vs.get('tiny') if (vs.get('tiny') or {}).get('url') else dl
            if not dl or not dl.get('url'):
                continue
            out.append(self._r('pixabay', h['id'], 'video', h.get('tags') or q, pv.get('thumbnail') or dl.get('thumbnail'), pv['url'], dl['url'],
                               dl.get('width'), dl.get('height'), h.get('duration'), h.get('user', ''),
                               f"https://pixabay.com/users/{h.get('user', '')}-{h.get('user_id', '')}/", h.get('pageURL', ''), 'pixabay',
                               'https://pixabay.com/service/license-summary/', q, tags=h.get('tags', '')))
        return out

    def pixabay_image(self, q, n=10):
        k = self.key('pixabay')
        if not k:
            return []
        j = self._get('https://pixabay.com/api/?' + urllib.parse.urlencode({'key': k, 'q': q[:100], 'per_page': max(3, n), 'safesearch': 'true'}))
        return [self._r('pixabay', h['id'], 'image', h.get('tags') or q, h.get('webformatURL') or h.get('previewURL'), h.get('webformatURL'),
                        h.get('largeImageURL'), h.get('imageWidth'), h.get('imageHeight'), 0, h.get('user', ''),
                        f"https://pixabay.com/users/{h.get('user', '')}-{h.get('user_id', '')}/", h.get('pageURL', ''), 'pixabay',
                        'https://pixabay.com/service/license-summary/', q, tags=h.get('tags', ''))
                for h in j.get('hits', [])]

    def freesound(self, q, n=15):
        k = self.key('freesound')
        if not k:
            return []
        flt = 'license:("Creative Commons 0" OR "Attribution")' if self.allow_by() else 'license:"Creative Commons 0"'
        params = {'query': q, 'filter': flt, 'fields': 'id,name,tags,username,license,previews,duration,url', 'page_size': n, 'token': k}
        try:
            j = self._get('https://freesound.org/apiv2/search/?' + urllib.parse.urlencode(params))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            j = self._get('https://freesound.org/apiv2/search/text/?' + urllib.parse.urlencode(params))
        out = []
        for s in j.get('results', []):
            lu = s.get('license', '')
            code = 'cc0' if 'zero' in lu else 'by' if '/by/' in lu else None
            if not code or (code == 'by' and not self.allow_by()):
                continue
            pv = (s.get('previews') or {}).get('preview-hq-mp3')
            if not pv:
                continue
            out.append(self._r('freesound', s['id'], 'audio', s.get('name') or q, '', pv, pv, 0, 0, s.get('duration'),
                               s.get('username', ''), f"https://freesound.org/people/{s.get('username', '')}/", s.get('url', ''), code, lu, q,
                               tags=' '.join(s.get('tags') or [])[:200]))
        return out

    def openverse(self, q, media='images', n=12):
        lic = 'cc0,pdm,by' if self.allow_by() else 'cc0,pdm'
        params = {'q': q, 'license': lic, 'page_size': n, 'mature': 'false'}
        if media == 'images':
            params['extension'] = 'jpg,jpeg,png,webp'
        j = self._get(f'https://api.openverse.org/v1/{media}/?' + urllib.parse.urlencode(params))
        out = []
        for r in j.get('results', []):
            code = r.get('license', '')
            if code not in ('cc0', 'pdm', 'by'):
                continue
            kind = 'image' if media == 'images' else 'audio'
            dur = (r.get('duration') or 0) / 1000 if kind == 'audio' else 0
            out.append(self._r('openverse:' + (r.get('provider') or r.get('source') or ''), r['id'], kind, r.get('title') or q,
                               r.get('thumbnail') if kind == 'image' else '', r.get('url'), r.get('url'), r.get('width'), r.get('height'), dur,
                               r.get('creator') or '', r.get('creator_url') or '', r.get('foreign_landing_url') or '', code,
                               r.get('license_url') or '', q, tags=' '.join(t.get('name', '') for t in (r.get('tags') or [])[:12]),
                               attribution=r.get('attribution') or ''))
        return out

    def wikimedia(self, q, kind='video', n=10):
        ft = {'video': 'filetype:video', 'image': 'filetype:bitmap', 'audio': 'filetype:audio'}[kind]
        params = {'action': 'query', 'generator': 'search', 'gsrsearch': f'{ft} {q}', 'gsrnamespace': 6, 'gsrlimit': n,
                  'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime|size', 'iiurlwidth': 360, 'format': 'json'}
        j = self._get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(params))
        out = []
        for pg in sorted((j.get('query') or {}).get('pages', {}).values(), key=lambda p: p.get('index', 99)):
            ii = (pg.get('imageinfo') or [{}])[0]; md = ii.get('extmetadata') or {}
            short = _strip_html((md.get('LicenseShortName') or {}).get('value', '')).strip()
            code = _wm_code(short)
            if not code or (code == 'by' and not self.allow_by()):
                continue
            if (ii.get('mime') or '').endswith('svg+xml'):
                continue
            artist = _strip_html((md.get('Artist') or {}).get('value', ''))[:120]
            title = pg.get('title', '').replace('File:', '')
            url = (ii.get('url') or '').split('?')[0]
            attrib = f'"{title}" by {artist or "unknown"}, {short}, via Wikimedia Commons ({ii.get("descriptionurl", "")})' if code == 'by' else ''
            out.append(self._r('wikimedia', pg.get('pageid'), kind, title, ii.get('thumburl', ''), url, url, ii.get('width'), ii.get('height'),
                               ii.get('duration') or 0, artist, '', ii.get('descriptionurl', ''), code,
                               (md.get('LicenseUrl') or {}).get('value', ''), q, label=short, attribution=attrib))
            out[-1]['bytes'] = ii.get('size') or 0
        return out

    def nasa(self, q, n=6):
        j = self._get('https://images-api.nasa.gov/search?' + urllib.parse.urlencode({'q': q, 'media_type': 'video', 'page_size': n}))
        items = (j.get('collection') or {}).get('items', [])[:n]

        def one(it):
            d = (it.get('data') or [{}])[0]
            try:
                files = self._get(it['href'])
            except Exception:
                return None
            mp4 = [f for f in files if isinstance(f, str) and f.lower().endswith('.mp4')]
            pick = lambda *names: next((f for nm in names for f in mp4 if nm in f), mp4[0] if mp4 else None)
            dl, pv = pick('~large', '~medium', '~orig'), pick('~mobile', '~small', '~medium')
            if not dl:
                return None
            thumb = next((l.get('href') for l in it.get('links', []) if l.get('render') == 'image'), '')
            credit = ' '.join(str(d.get(k, '')) for k in ('photographer', 'secondary_creator', 'center'))
            code = 'nasa' if (not d.get('photographer') or 'nasa' in credit.lower()) else 'nasa?'
            return self._r('nasa', d.get('nasa_id'), 'video', d.get('title') or q, thumb, pv.replace('http://', 'https://'),
                           dl.replace('http://', 'https://'), 0, 0, 0, d.get('photographer') or d.get('center') or 'NASA', '',
                           f"https://images.nasa.gov/details/{urllib.parse.quote(d.get('nasa_id', ''))}", code,
                           'https://www.nasa.gov/nasa-brand-center/images-and-media/', q,
                           tags=' '.join(d.get('keywords') or [])[:200],
                           attribution='' if code == 'nasa' else f"Credit: {d.get('photographer')} (via NASA) — verify usage rights")
        with ThreadPoolExecutor(6) as ex:
            return [r for r in ex.map(one, items) if r]

    # ---------- real memes (copyrighted → always red) ----------
    def youtube(self, q, n=12):
        """YouTube search through yt-dlp (no key). Short clips first; long ones dropped."""
        maxd = float(self.cfg.get('meme_max_seconds', 90) or 90)
        ck = os.path.join(self.cache, 'yt_' + hashlib.sha1(f'{q}|{n}'.encode()).hexdigest() + '.json')
        if os.path.exists(ck) and time.time() - os.path.getmtime(ck) < 86400:
            entries = json.load(open(ck, encoding='utf-8'))
        else:
            entries = None
            import ytdl as YTDL  # v10: standalone binary first when present (it is newer and has its own Python)
            if not YTDL.local_bin() and YTDL.py_ok():
                try:
                    import yt_dlp
                    opts = {'quiet': True, 'no_warnings': True, 'extract_flat': True, 'skip_download': True}
                    if (self.cfg.get('proxy') or '').strip():
                        opts['proxy'] = self.cfg['proxy'].strip()
                    with yt_dlp.YoutubeDL(opts) as y:
                        entries = (y.extract_info(f'ytsearch{n}:{q}', download=False) or {}).get('entries') or []
                except Exception:
                    entries = None
            if entries is None:
                code, out, err, _ = YTDL.run(self.cfg, ['--flat-playlist', '-J', '--no-warnings', f'ytsearch{n}:{q}'], timeout=90, nowin=self.nowin)
                try:
                    entries = json.loads(out).get('entries') or []
                except Exception:
                    raise RuntimeError('yt-dlp: ' + (YTDL.clean_err(err) or f'exit code {code}'))
            entries = [{k: e.get(k) for k in ('id', 'title', 'duration', 'channel', 'uploader', 'view_count')} for e in entries if e and e.get('id')]
            json.dump(entries, open(ck, 'w', encoding='utf-8'))
        out = []
        for e in entries:
            d = e.get('duration') or 0
            if not d or d > maxd:
                continue
            vid = e['id']; t = e.get('title') or q
            r = self._r('youtube', vid, 'video', t, f'https://i.ytimg.com/vi/{vid}/mqdefault.jpg', '', f'https://www.youtube.com/watch?v={vid}',
                        0, 0, d, e.get('channel') or e.get('uploader') or '', '', f'https://www.youtube.com/watch?v={vid}', 'meme', '', q)
            r['embed'] = f'https://www.youtube.com/embed/{vid}?autoplay=1&mute=1&controls=0&loop=1&playlist={vid}&modestbranding=1&playsinline=1'  # 1.5.5: not -nocookie, so your YouTube sign-in counts
            r['views'] = e.get('view_count') or 0
            r['gs'] = bool(re.search(r'green ?screen|chroma|blue ?screen', t, re.I))
            out.append(r)
        return out

    def imgflip(self, q, n=16):
        """Imgflip meme-template search (no key). Animated templates → mp4, static → jpg."""
        h = self._get('https://imgflip.com/memesearch?' + urllib.parse.urlencode({'q': q}), {'User-Agent': BROWSER_UA}, raw=True).decode('utf-8', 'ignore')
        out = []
        for b in re.split(r'<div class="mt-box">', h)[1:]:
            t = re.search(r'href="(/meme/(\d+)/[^"]+)">([^<]+)</a>', b)
            im = re.search(r'src="//i\.imgflip\.com/\d+/([a-z0-9]+)\.(\w+)"', b)
            if not (t and im):
                continue
            animated = 'mt-animated-label' in b
            code, ext = im.group(1), im.group(2)
            thumb = 'https:' + re.search(r'src="(//i\.imgflip\.com/[^"]+)"', b).group(1)
            full = f'https://i.imgflip.com/{code}.mp4' if animated else f'https://i.imgflip.com/{code}.{ext}'
            title = html.unescape(t.group(3)).strip()
            r = self._r('imgflip', t.group(2), 'video' if animated else 'image', title, thumb, full if animated else thumb, full, 0, 0, 0,
                        'Imgflip template', '', 'https://imgflip.com' + t.group(1), 'meme', '', q)
            if not animated:  # original may be .png / .jpg / .gif — try in order; small thumb as last resort
                r['alt'] = [f'https://i.imgflip.com/{code}.{e}' for e in ('png', 'jpg', 'gif') if e != ext] + [thumb]
            out.append(r)
            if len(out) >= n:
                break
        return out

    def myinstants(self, q, n=12):
        """MyInstants meme-soundboard search (no key)."""
        h = self._get('https://www.myinstants.com/en/search/?' + urllib.parse.urlencode({'name': q}), {'User-Agent': BROWSER_UA}, raw=True).decode('utf-8', 'ignore')
        out = []
        for b in re.split(r'<div class="instant">', h)[1:]:
            mp3 = re.search(r"play\('(/media/sounds/[^']+\.mp3)'", b)
            a = re.search(r'href="(/en/instant/([^"/]+)/)"[^>]*class="instant-link[^"]*">([^<]+)<', b)
            if not (mp3 and a):
                continue
            url = 'https://www.myinstants.com' + mp3.group(1)
            out.append(self._r('myinstants', a.group(2), 'audio', html.unescape(a.group(3)).strip(), '', url, url, 0, 0, 0,
                               'MyInstants', '', 'https://www.myinstants.com' + a.group(1), 'meme', '', q))
            if len(out) >= n:
                break
        return out

    def _r(self, src, sid, kind, title, thumb, preview, download, w, h, dur, author, author_url, page, code, lic_url, q, tags='', label='', attribution=''):
        color, lab = self.lic(code, lic_url, label if code == 'by' else '')
        if code == 'by' and not attribution:
            attribution = f'"{_clean_title(title)}" by {author or "unknown"} — {lab or "CC BY"} — {page}'
        return {'rid': f'{src.split(":")[0]}:{sid}', 'source': src, 'kind': kind, 'title': _clean_title(title)[:140], 'thumb': thumb or '',
                'preview': preview or '', 'download': download or '', 'width': w or 0, 'height': h or 0, 'duration': round(float(dur or 0), 1),
                'author': author or '', 'author_url': author_url or '', 'page': page or '', 'license_code': code, 'license': lab,
                'license_url': lic_url or '', 'color': color, 'attribution': attribution, 'query': q, 'tags': tags or ''}

    # ------------------------------------------------------------ orchestrate
    def search(self, q, kinds=('video', 'image', 'audio')):
        t0 = time.time(); kinds = list(kinds)
        p = self.plan(q, kinds)
        jobs = []
        if 'video' in kinds:
            for vq in p['video_queries'][:3]:
                jobs += [('Pexels', self.pexels_video, (vq,)), ('Pixabay', self.pixabay_video, (vq,))]
            if p['video_queries']:
                jobs.append(('Wikimedia', self.wikimedia, (p['video_queries'][0], 'video', 6)))
        if 'image' in kinds:
            for iq in p['image_queries'][:2]:
                jobs += [('Pexels', self.pexels_image, (iq,)), ('Pixabay', self.pixabay_image, (iq,)), ('Openverse', self.openverse, (iq, 'images', 10))]
        if 'audio' in kinds:
            for aq in p['audio_queries'][:3]:
                jobs += [('Freesound', self.freesound, (aq,)), ('Openverse', self.openverse, (aq, 'audio', 10))]
        if p.get('archival'):
            for xq in p.get('archival_queries', [])[:2]:
                if 'video' in kinds:
                    jobs.append(('Wikimedia', self.wikimedia, (xq, 'video', 8)))
                if 'image' in kinds:
                    jobs.append(('Wikimedia', self.wikimedia, (xq, 'image', 8)))
        if p.get('space') and 'video' in kinds and p['video_queries']:
            jobs.append(('NASA', self.nasa, (p['video_queries'][0],)))
        if 'meme' in kinds:
            for yq in p.get('youtube_queries', [])[:3]:
                jobs.append(('YouTube', self.youtube, (yq,)))
            for mq in p.get('meme_queries', [])[:4]:
                jobs.append(('Imgflip', self.imgflip, (mq, 10)))
            for sq in p.get('meme_sound_queries', [])[:2]:
                jobs.append(('MyInstants', self.myinstants, (sq,)))
        errors, results, counts = {}, [], {}

        def run(job):
            name, fn, args = job
            try:
                return name, fn(*args)
            except urllib.error.HTTPError as e:
                return name, f'HTTP {e.code}'
            except Exception as e:
                return name, str(e)[:160]
        with ThreadPoolExecutor(8) as ex:
            for name, res in ex.map(run, jobs):
                if isinstance(res, str):
                    errors[name] = res
                else:
                    results += res; counts[name] = counts.get(name, 0) + len(res)
        seen, uniq = set(), []
        # interleave by query order so the best query's hits come first, de-duplicate
        for r in results:
            if r['rid'] in seen or not r['download']:
                continue
            seen.add(r['rid']); uniq.append(r)
        missing = [n for n, k in (('Pexels', 'pexels'), ('Pixabay', 'pixabay'), ('Freesound', 'freesound'), ('Gemini', 'gemini')) if not self.key(k)]
        out = {'plan': p, 'results': uniq, 'errors': errors, 'missing_keys': missing, 'counts': counts, 'ms': int((time.time() - t0) * 1000)}
        if p.get('_ai') and self.cfg.get('ai_rerank', True) and uniq:
            self.rerank(q, p, uniq, out)
        else:
            for r in uniq:
                r['score'] = None
        out['ms'] = int((time.time() - t0) * 1000)
        return out

    def _thumb_bytes(self, url):
        b = self._get(url, ttl=86400, raw=True)
        if len(b) > 60000 and (shutil.which(self.ffmpeg) or os.path.exists(self.ffmpeg)):
            r = subprocess.run([self.ffmpeg, '-v', 'error', '-i', 'pipe:0', '-vf', 'scale=256:-2', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-q:v', '5', 'pipe:1'],
                               input=b, capture_output=True, timeout=30, creationflags=self.nowin)
            if r.stdout:
                b = r.stdout
        return b

    def rerank(self, q, p, items, out, max_visual=40, max_audio=36):
        vis = [r for r in items if r['kind'] in ('video', 'image') and r['thumb']][:max_visual]
        aud = [r for r in items if r['kind'] == 'audio'][:max_audio]
        parts = [{'text': f"""User need (may be Persian): <<<{q}>>>\nUnderstood as: {p.get('understood_fa', '')}
Rate how well each candidate fits this need for a comedic/emotional beat in a YouTube Short. 0 = useless, 10 = perfect.
Judge images/videos mainly by the picture (expression, action, clarity, no watermark/text clutter, works as a quick reaction insert).
Judge sounds by title, tags and duration (short punchy is usually better for meme beats).
Real, recognisable memes that match the beat exactly deserve high scores; unrelated or long/low-quality clips low scores.
Return ONLY JSON: {{"scores": [{{"id": "<id>", "s": 0-10, "why_fa": "max 8 Persian words"}}]}} covering every id."""}]
        idx = {}

        def fetch(r):
            try:
                return r, base64.b64encode(self._thumb_bytes(r['thumb'])).decode()
            except Exception:
                return r, None
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(fetch, vis))
        n = 0
        for r, b64 in got:
            if not b64:
                continue
            n += 1; cid = f'v{n}'; idx[cid] = r
            parts.append({'text': f'id {cid} ({r["kind"]}, {r["duration"] or ""}s, "{r["title"][:60]}"):'})
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': b64}})
        lines = []
        for i, r in enumerate(aud, 1):
            cid = f'a{i}'; idx[cid] = r; lines.append(f'id {cid}: "{r["title"][:70]}" | {r["duration"]}s | tags: {r["tags"][:120]}')
        if lines:
            parts.append({'text': 'Sounds:\n' + '\n'.join(lines)})
        if not idx:
            return
        try:
            j = self.gemini(parts, temperature=0.1)
            for s in j.get('scores', []):
                r = idx.get(str(s.get('id')))
                if r:
                    r['score'] = float(s.get('s', 0)); r['why'] = s.get('why_fa', '')
            out['reranked'] = True
        except Exception as e:
            out['errors']['AI rerank'] = str(e)[:160]
        for r in items:
            r.setdefault('score', None)
        items.sort(key=lambda r: -(r['score'] if r['score'] is not None else 4.5))

    # ------------------------------------------------------------ prompt studio
    STUDIO_PROMPT = """You are the senior prompt engineer of a faceless YouTube Shorts channel. Write production-ready prompts for
GOOGLE FLOW (labs.google/fx/tools/flow): images with Nano Banana (2.1 / Pro), video with Veo 3.1 Lite (8 s, native sound) or Omni Flash.

CHANNEL STYLE GUIDE (follow strictly):
<<<{style}>>>
FACE RULE (strict, overrides any other wording): the protagonist's head and face stay PHOTOREALISTIC - real skin/fur/feathers/scales, real nose/snout/beak, real ears, real head shape, real lighting and texture; do NOT cartoonize, stylize, simplify or flatten the face or head. The flat 2D cartoon EYES, EYEBROWS and MOUTH are a separate animated face kit (face_kit_prompt), so image_prompt and video_prompt show a PLAIN face - no eyes, no eyebrows, no mouth drawn (an animal keeps its real snout, muzzle or beak, closed). Never write sticker / cartoon-eye words in image_prompt or video_prompt; the expression goes in face.*.

SOURCE / REFERENCE: {src}
{img_note}
USER NOTES (may be Persian): <<<{notes}>>>
OPTIONS: target={target}; protagonist={protagonist}; setting/era={setting}; duration={duration}s; variants={variants}

LEGAL RULE: if the reference is a famous meme, film, show, cartoon or real person, recreate ONLY the comedic beat, emotion,
pose logic and camera grammar with an ORIGINAL protagonist from our world (animal / historical person type). Never name or
describe the original character, actor, show, logo, costume or exact frame. The result must be 100% ours.
LUMO RULE: the channel mascot Lumo is a separate 2D overlay added in the edit - never draw, describe or name Lumo or any mascot in a prompt.

Be extremely specific and visual (materials, lens, light direction, micro-expressions, timing). Write all prompts in English.
Return ONLY JSON with this exact schema:
{{
 "title_fa": "short Persian title",
 "idea_fa": "2 Persian sentences: the shot and why it lands the beat",
 "legal_fa": "1 Persian sentence: what makes it original vs the reference",
 "flow": {{"image_model": "...", "video_model": "...", "aspect_ratio": "9:16", "duration_s": {duration},
          "steps_fa": ["4-6 short Persian steps: what to do in Flow (ingredients/reference image, frames-to-video, extend...) and in Photoshop/After Effects"]}},
 "prompt_json": {{
   "shot_type": "...",
   "scene": {{"location": "...", "era": "...", "time_of_day": "...", "weather_atmosphere": "...", "set_dressing": ["..."]}},
   "subject": {{"identity": "...", "appearance": "...", "wardrobe_props": ["..."], "pose": "...", "action": "..."}},
   "face": {{"style": "photorealistic plain face/head in the images; the cartoon eyes, eyebrows and mouth are the separate animated face kit", "expression": "...", "eyes": "...", "pupils_gaze": "...", "brows": "...", "mouth": "...", "timing": "..."}},
   "camera": {{"framing": "...", "angle": "...", "lens_mm": 0, "depth_of_field": "...", "movement": "...", "composition_notes": "leave top/bottom third clear for the caption"}},
   "lighting": {{"key": "...", "fill_rim": "...", "mood": "...", "color_grade": "...", "palette": ["#hex", "..."]}},
   "motion_timeline": [{{"t": "0.0-2.0s", "action": "...", "camera": "..."}}],
   "audio": {{"ambience": "...", "sfx": [{{"t": "...", "sound": "..."}}], "music": "none", "dialogue": "none"}},
   "on_screen_text": "none (caption is added in After Effects)",
   "negative": ["text", "subtitles", "watermark", "logo", "real celebrity likeness", "copyrighted character", "extra fingers", "deformed hands", "drawn eyes, eyebrows or mouth on the face", "cartoonized or stylized face/head", "..."]
 }},
 "image_prompt": "one dense paragraph for Nano Banana = the START FRAME (include 'vertical 9:16')",
 "video_prompt": "one dense paragraph for Veo/Omni: motion, camera move, timing per second, sound design; refers to the start frame",
 "face_kit_prompt": "prompt to generate ONLY the flat cartoon eye/eyebrow/mouth stickers for this exact expression (two eyes, two brows, one mouth) as clean flat vector-like stickers on plain pure white background, thick black outlines, no shading — for cut-out in Photoroom",
 "caption_options": ["3 single bold English words for the caption"],
 "sfx_search": ["2-3 short sound searches for this beat, e.g. 'evil laugh', 'deep boom'"],
 "variants": [{{"label_fa": "...", "change": "English: what to change in the prompts for this alternative"}}]
}}
variants: give exactly {variants_minus} items (0 = empty list). Keep JSON valid."""

    def studio(self, src, opts, style, image_bytes=None):
        o = {'target': opts.get('target') or 'both', 'protagonist': opts.get('protagonist') or 'choose the funniest fitting one',
             'setting': opts.get('setting') or 'choose', 'duration': int(opts.get('duration') or 8), 'variants': max(1, min(4, int(opts.get('variants') or 1)))}
        desc = '; '.join(f'{k}: {v}' for k, v in src.items() if k in ('type', 'name', 'title', 'why', 'source', 'tags', 'transcript') and v)
        parts = [{'text': self.STUDIO_PROMPT.format(style=style, src=desc or 'none (use only the notes)',
                                                    img_note='The attached image is the REFERENCE (study pose, framing, emotion; do NOT copy the character).' if image_bytes else '',
                                                    notes=opts.get('notes') or '', variants_minus=o['variants'] - 1, **o)}]
        if image_bytes:
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(image_bytes).decode()}})
        return self.gemini(parts, temperature=0.7, models=self.models_for(opts))

    # ------------------------------------------------------------ AI toolkit (same Gemini key)
    def _q(self, opts):
        return self.models_for(opts)

    @staticmethod
    def _rows(r, key='items'):
        """Gemini sometimes answers a bare list ([{...}]) or wraps it differently ({"result":[...]}) -> always a list of dicts"""
        if isinstance(r, dict):
            v = r.get(key)
            if v is None:
                v = [r] if ('id' in r or 'line' in r or 'beat' in r) else next((x for x in r.values() if isinstance(x, list)), [])
            r = v
        if isinstance(r, list) and len(r) == 1 and isinstance(r[0], dict) and isinstance(r[0].get(key), list):
            r = r[0][key]
        return [x for x in (r or []) if isinstance(x, dict)] if isinstance(r, list) else []

    @staticmethod
    def _int(v):
        try:
            return int(str(v).strip().lstrip('#'))
        except (TypeError, ValueError):
            return None

    def ai_tag_batch(self, items):
        """items: [{id,name,folder,kind,tags,transcript,img(bytes|None)}] -> {id: {...}}"""
        parts = [{'text': """You tag a video editor's meme / stock / SFX library so it can be searched by emotion and situation.
For EVERY item below return tags. Look carefully at the attached frame (if any) plus name, folder and speech transcript.
Return ONLY JSON: {"items":[{"id":<id>,
 "tags":["10-16 lowercase english tags, single words or snake_case: emotion (smug, shocked, awkward, angry, sad, triumphant...),
         action (laughing, staring, walking_away, facepalm...), subject (cat, man, crowd, emperor...), objects, setting,
         reaction type (reaction, punchline, transition, sfx, ambience...), camera (closeup, zoom_in...), green_screen if solid green bg,
         and the well-known meme name in snake_case if you are SURE (e.g. evil_kermit, distracted_boyfriend)"],
 "desc":"one precise English sentence describing what happens / the vibe and when an editor would use it",
 "meaning":"if this is a known meme / sound: what it MEANS and how people use it online (e.g. 'used when someone pretends everything is fine during a disaster'); else empty",
 "desc_fa":"the same in one Persian sentence",
 "use_for":["2-3 short English editing situations, e.g. 'after a plan works', 'awkward silence'"]}]}"""}]
        for it in items:
            parts.append({'text': f"\nITEM id={it['id']} kind={it['kind']} name={it['name']!r} folder={it['folder']!r} "
                                  f"existing_tags={it.get('tags','')!r} notes={(it.get('notes') or '')[:160]!r} transcript={(it.get('transcript') or '')[:220]!r}" +
                                  (' frame:' if it.get('img') else ' (no image)')})
            if it.get('img'):
                parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(it['img']).decode()}})
        r = self.gemini(parts, temperature=0.2)
        rows = self._rows(r, 'items')
        if len(rows) == len(items) and not any(self._int(x.get('id')) in {it['id'] for it in items} for x in rows):
            for x, it in zip(rows, items):  # ids missing / renumbered 1..n -> same order as asked
                x['id'] = it['id']
        return {self._int(x.get('id')): x for x in rows if self._int(x.get('id')) is not None}

    def script_match(self, script, style, opts):
        names = [str(x) for x in ((opts or {}).get('lib_names') or [])][:300]
        lib = ('\nMEMES IN THE LIBRARY (pick by what they MEAN; the editor can use these directly): ' + '; '.join(names)) if names else ''
        p = f"""You are the editor of a faceless YouTube Shorts channel. Split this voice-over script into editing BEATS
(one beat per sentence or strong clause, keep the original wording EXACTLY) and pick the perfect meme / reaction / SFX moment for each.
Channel style: <<<{style}>>>
SCRIPT:
<<<{script}>>>{lib}
Return ONLY JSON: {{"beats":[{{"line":"exact text of this beat",
 "beat_type":"hook|setup|fact|escalation|joke|punchline|loop",
 "emotion":"1-2 english words",
 "needs":"meme|reaction|sfx|broll|none",
 "visual_fa":"Persian: what should be on screen at this moment (1 short sentence)",
 "intent":"what the viewer should FEEL right after this line, in English (e.g. 'disbelief at an absurd number', 'smug told-you-so', 'awkward silence after a dumb fact')",
 "meme_names":["0-3 famous meme / reaction / template names whose MEANING fits this exact moment (e.g. 'surprised pikachu', 'this is fine', 'visible confusion', 'vine boom'); only if they really fit — prefer names from MEMES IN THE LIBRARY"],
 "lib_queries":["3 short english search phrases a library of memes/reactions/sfx would match, e.g. 'smug grin', 'evil laugh', 'record scratch'"],
 "tags":["3-5 english emotion/situation tags — prefer these library tags: hook, punchline, escalation, loop, transition, shock, surprise, disbelief, confused, thinking, awkward, cringe, nervous, laugh, sad, loss, win, celebration, fail, disaster, dramatic, suspense, reveal, sarcasm, smug, anger, fear, panic, chaos, cute, cool, epic, evil, plan, run, money, science, space, history, war, ocean, dinosaur, animal, tech, error, idea, magic, creepy, mystery, game, time, impact, whoosh, explosion"],
 "sfx":["0-2 short english sound searches using famous SFX names when they fit, e.g. 'vine boom', 'record scratch', 'bruh', 'whoosh', 'dun dun dun', 'sad trombone', 'ding', 'crickets', 'cash register', 'airhorn', 'wrong buzzer', 'tick tock', 'heartbeat', 'thunder'"],
 "web_query_fa":"Persian description to search the internet for this meme/asset",
 "caption":"ONE bold English word for the on-screen caption or empty"}}],
 "notes_fa":"2 Persian sentences of editing advice for rhythm"}}"""
        r = self.gemini([{'text': p}], temperature=0.4, models=self._q(opts))
        if not isinstance(r, dict) or not isinstance(r.get('beats'), list):
            r = {**(r if isinstance(r, dict) else {}), 'beats': self._rows(r, 'beats')}
        return r

    def meme_pick(self, script, beats, cands, opts):
        """Second pass of «میم برای هر خط»: the editor AI reads the whole script and the library candidates found for every
        beat (with what each meme MEANS) and picks the one that fits the feeling + context, or none.
        cands: {beat_index: [{id, kind, name, dur, tags, about}]}  ->  {beat_index: {visual:[ids], sfx:id|None, why_fa, fit}}"""
        lines = []
        for i, b in enumerate(beats):
            lines.append(f"\nBEAT {i} [{b.get('beat_type', '')}] \"{b.get('line', '')}\"  feel: {b.get('intent') or b.get('emotion') or ''}")
            for c in cands.get(i, []):
                lines.append(f"  #{c['id']} {c['kind']} {c['dur']}s \"{c['name']}\" tags: {c['tags']} | {c['about']}")
            if not cands.get(i):
                lines.append('  (no candidates)')
        p = f"""You are the meme editor of a faceless YouTube Shorts channel (deadpan narrator, absurd-but-true facts).
For each BEAT below, choose from ITS OWN candidate list the library items that fit best.
Judge by MEANING, not by matching words: what the meme / reaction / sound means culturally and how people use it, versus
what the viewer should feel at that exact line and what the joke is. A meme that only shares a keyword but has the wrong
emotion is WRONG. Prefer reactions that land the punchline / disbelief / awkward beat; the hook needs something that grabs in
under 1 second; do not put a meme on every beat (a flat fact or setup line can stay clean: return no visual); use each item
at most once in the whole video; SFX only where a sound really adds (impact on a reveal, record scratch, crickets after a dumb fact...).
FULL SCRIPT (for context):
<<<{script[:4000]}>>>
BEATS + CANDIDATES (#id kind duration "name" tags | what it is / means):
{chr(10).join(lines)[:24000]}
Return ONLY JSON: {{"picks":[{{"beat":<beat number>,"visual":[<best id>, <optional 2nd id>],"sfx":<sound id or null>,
 "fit":<0-10 how well the best visual fits>,"why_fa":"one short Persian sentence: why this meme fits this moment (or why no meme)"}}]}}
Use only ids from that beat's list. visual may be [] when nothing fits well (fit < 5)."""
        r = self.gemini([{'text': p}], temperature=0.2, models=self._q(opts))
        out = {}
        for x in self._rows(r, 'picks'):
            bi = self._int(x.get('beat'))
            if bi is None:
                continue
            ok_ids = {c['id'] for c in cands.get(bi, [])}
            vis = [self._int(v) for v in (x.get('visual') or [] if isinstance(x.get('visual'), list) else [x.get('visual')])]
            sfx = self._int(x.get('sfx'))
            try:
                fit = float(x.get('fit') or 0)
            except (TypeError, ValueError):
                fit = 0.0
            out[bi] = {'visual': [v for v in vis if v in ok_ids][:2], 'sfx': sfx if sfx in ok_ids else None,
                       'why_fa': str(x.get('why_fa') or '')[:300], 'fit': fit}
        return out

    def storyboard(self, script, style, opts):
        try:
            from . import shorts_direction
        except ImportError:
            import shorts_direction
        paced = opts.get('format') in ('short', 'shorts')
        seconds = shorts_direction.duration(script, opts)
        low, target, high = shorts_direction.bounds(seconds)
        rhythm = (f'Estimated duration {seconds:.1f}s. Return exactly {target} shots (minimum {low}, HARD MAXIMUM {high}). '
                  'A Short is edited from a few strong pictures, not a cut every two seconds: hold each shot about 5-6 seconds. '
                  'This is the reference-channel look: flat, deadpan, one clean composition per shot - NOT a cinematic trailer. Camera work '
                  'stays small and physical and you pick exactly ONE per shot: a slow push-in, a snap punch-in on the reveal word, a slight '
                  'parallax between the layered planes, or a locked-off frame. No dutch angles, no whip pans, no drifting handheld, no rack '
                  'focus, no lens flares and no hero angles unless the line truly needs one. Never repeat a framing back to back, '
                  'never use more than one ECU in the whole video, and keep the same screen direction inside one place. '
                  'Split long clauses without repeating or omitting dialogue. Show the action and the reaction inside the same held '
                  'picture instead of adding another cut. Reuse approved sheet poses and describe shifts of weight, silhouette, '
                  'moving joints and the single moment of contact or reveal.'
                  if paced else 'Choose a small number of long, held shots for the long video; keep the camera simple and mostly static.')
        try:
            import direction as _D
            DIR_RULES = _D.PROMPT_RULES
        except Exception:
            DIR_RULES = ''
        on_camera = bool(opts.get('narrator_on_camera', self.cfg.get('narrator_on_camera', True)))
        LG.set_on_camera(on_camera)                      # 1.7: the guard must not scrub the narrator out of his own pictures
        lumo_rule = ('NARRATOR ON CAMERA (hard, overrides the style guide and everything else): Lumo - the channel\'s own cartoon narrator - '
                     'IS the protagonist and speaks every line. He stands in the picture like the narrator of the reference channels: visible in most '
                     'shots, in front of the camera, reacting, pointing, holding props, walking into and out of frame. He is drawn by the image engine '
                     'like any other character (his own character sheet, exactly the same design in every shot) - he is NEVER a separate overlay that '
                     'is composited in the edit. Therefore: (0) the style guide\'s line that the protagonist of the images is never the mascot is '
                     'void here - while he is on camera Lumo IS the protagonist; (1) every shot that carries a spoken line shows Lumo, or his point of view when the line '
                     'describes what he is looking at; (2) his silhouette, colours, clothes and props stay identical to his sheet in every shot; '
                     '(3) a line marked "LUMO:" is still his own line - keep its words exactly, just write them without the label; '
                     '(4) his face stays PLAIN in every picture: the eyes, brows and mouth are animated layers added later, so put the acting in '
                     'face_expression and emotion and show it in the body pose (no drawn cartoon eyes, no sticker mouth); '
                     '(5) a line starting with "HAND:" is a silent stage direction - never a shot, never part of a "line", never in an image prompt.'
                     if on_camera else
                     'LUMO RULE (hard, overrides the style guide and everything else): lines that start with "LUMO:" are spoken by Lumo, the channel\'s '
                     '2D cartoon mascot. Lumo is NOT generated in Flow or Gemini - he is a separate animated overlay that the editor composites on top of the '
                     'finished picture later. Therefore: (1) never draw, describe, name or hint at Lumo, a mascot or any cartoon creature standing in for him '
                     'in ANY image_prompt, video_prompt, character sheet or environment plate; (2) do NOT make a shot for a LUMO line - append its words to the '
                     '"line" of the previous narrator shot (or of the next one when Lumo speaks first), so that picture simply holds while Lumo talks over it, '
                     'and keep that shot\'s image about the narrator\'s beat only (leave calm, uncluttered space in a lower corner for the overlay); '
                     '(3) the protagonist is never Lumo or a mascot, and nobody in a shot looks at or reacts to an invisible mascot; '
                     '(4) write "line" without the "LUMO:" / "NARRATOR:" labels; '
                     '(5) a line starting with "HAND:" is a silent stage direction (the Narrator\'s real hand that deals with Lumo, added in the edit): never a '
                     'shot, never part of any "line", never in an image or video prompt - just skip it.')
        cast_rule = ('Lumo is the lead actor: give him the id "lead" in the cast of every shot where he is visible and let the other actors '
                     'react to him.' if on_camera else 'Never include Lumo in the cast.')
        look = str(opts.get('lumo_look') or self.cfg.get('lumo_look') or '').strip()
        look_rule = ('LUMO LOOK (fixed - identical in every episode; put it into his sheet_prompt word for word and never redesign him): '
                     + look[:1200] if (on_camera and look) else '')
        try:
            pres = int(float(opts.get('narrator_presence', self.cfg.get('narrator_presence', 80)) or 0))
        except (TypeError, ValueError):
            pres = 80
        pres = max(0, min(100, pres))
        pres_rule = ('NARRATOR SCREEN TIME (hard): Lumo is physically visible in about %d%% of the shots - roughly %d of the %d shots. '
                     'The other shots are his point of view, a close detail, or an insert of the thing he is talking about. '
                     'He is always in the hook and in the payoff shot.' % (pres, max(1, round(target * pres / 100.0)), target)
                     if on_camera else '')
        p = f"""You are the director + prompt engineer of a faceless YouTube Shorts channel that generates every shot in GOOGLE FLOW
(Nano Banana 2.1 for start frames, Veo 3.1 Lite 8s clips with native sound, Omni Flash up to 15s).
Channel style guide (follow strictly): <<<{style}>>>
Turn this voice-over script into a shot-by-shot storyboard. {rhythm}
{'The protagonist is Lumo himself: the "characters" list starts with him as "lead" (his sheet_prompt describes his cartoon design, materials and clothes) and the character sheet is HIS sheet.' if on_camera else 'Keep ONE consistent protagonist across all shots unless the script needs others.'}
{lumo_rule}
{look_rule}
{pres_rule}
Group the shots into 1-4 recurring LOCATIONS ("environments"). The character sheet and each environment plate are generated first and then
attached to every shot as reference images, so each shot's image_prompt must describe the action/camera/expression and say
"same character as the reference sheet, same location as the reference plate" instead of re-inventing them.
{FACE_RULE}
{DIR_RULES}
PRODUCTION RULES: every lead and every independently moving actor is a separate cutout for animation. Never put them in the plate. Necessary stationary supporting actors may be baked into the appropriate environment layer. Plan one camera and one light setup for both plate and cutouts; describe light direction, color and softness. Use foreground occluders and variable actor depth only when the action needs them; specify at what point an actor moves in front of or behind a layer.
Protagonist preference: {opts.get('protagonist') or 'choose the funniest fitting one'}; setting: {opts.get('setting') or 'from the script'}.
LEGAL: everything must be original - no real celebrities, no copyrighted characters, no logos, no text in images.
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{
 "title_fa":"short Persian title",
 "characters":[{{"id":"lead", "name":"character name", "species":"real species or human", "plan":"biped|quadruped|bird|fish|arthropod|serpent", "sheet_prompt":"consistent distinctive identity and materials; six full-body neutral views, plain eyes/brows area"}}],
 "character_sheet_prompt":"ONE transparent character sheet (fully transparent or flat uniform chroma backdrop, no scenery, no text, no watermark, no extra panels) that lines up ALL moving characters as separate clean rows: each character appears once per row with full body front, both 3/4 views, both profiles and back, all at the same scale in a neutral articulated pose, plus a separate strip of segmented cutout limbs (upper arm, forearm, hand; thigh, shin, foot) beside that character's views. Keep every panel fully separate with generous empty margins so each figure can be cut out exactly. Do not add extra expressions, extra characters or duplicate sheets.",
 "environments":[{{"id":"E1","name":"short English location name","sheet_prompt":"Nano Banana prompt for an ENVIRONMENT REFERENCE PLATE of this location: wide establishing view, EMPTY of characters, vertical 9:16, same palette/light/style as the shots, no text"}}],
 "consistency_fa":"Persian tips to keep the character consistent in Flow",
 "shots":[{{"n":1,"line":"exact script text for this shot","seconds":3,"env":"E1 (id of the environment this shot happens in, or empty)","uses_character":true,
   "purpose_fa":"Persian: why this shot / which beat",
   "beat":"hook|setup|escalation|action|reaction|reveal|payoff|detail",
   "shot_type":"...", "camera":"angle + lens mm + movement",
   "face_expression":"precise expression of the ANIMATED cartoon eyes, pupils, eyebrows and mouth (drives the face kit; never drawn in the images)",
   "event":"what HAPPENS to the character in this beat, in plain English (e.g. 'finds out the coin is fake')",
   "emotion":"one of the emotion words below", "intensity":0.6,
   "distance":"ECU|CU|MCU|MS|MLS|FS|WS|EWS", "view":"front|3q_left|3q_right|profile_left|profile_right|back", "angle":"eye|low|high|bird|worm|dutch",
   "gaze":"camera|left|right|up|down|target",
   "body_pose":"English: the body pose and hand / arm / leg positions of the character in this frame (what the joints do)",
   "char_prompt":"English: ONLY the protagonist (same character as the reference sheet) - pose, action, expression; NO place, NO background words",
   "bg_prompt":"English: ONLY the place of this shot with matching camera and light, no animated actors",
   "static_support":["English description and position of each necessary non-moving supporting actor, or empty list"],
   "scene_light":"English: key direction, tint, softness, ambient fill and nearby shadow sources shared by all assets",
   "environment_layers":[{{"role":"foreground|midground|background","description":"distinct content of this plane and its exact placement"}}],
   "actor_blocking":"English: who moves, change of distance and when foreground order changes; empty when unnecessary",
   "actors":[{{"id":"lead","view":"front|3q_left|3q_right|profile_left|profile_right|back","dist":"FS","pos":"left|center|right","emotion":"neutral","intensity":0.6,"gaze":"camera","eye":"optional eye state","brow":"optional brow state","action":"individual physical acting beat and pose dictated by the script","speaks":false,"dialogue":"","blocking":[{{"at":0.0,"x":0.3,"y":0.95,"depth":0.6}}]}}],
   "pose_variants":[{{"at":0.65,"pose":"English: a distinctly different pose later in the shot, only when the action needs it; at is a fraction of the shot"}}],
   "image_prompt":"dense English Nano Banana prompt for the START FRAME, includes 'vertical 9:16', the protagonist description, scene, light, palette and the phrase '{FACE_SHORT}'",
   "video_prompt":"dense English Veo prompt: motion per second, camera move, sound design (ambience + sfx), no dialogue unless the line is spoken by the character",
   "key_shot":false,
   "caption":"ONE bold English word or empty",
   "sfx":["0-2 english sound searches"]}}],
 "edit_notes_fa":["3-5 Persian notes for After Effects / Premiere assembly"]}}
Direct each scene before any image or layer is generated: use the same camera, lens, key light and scale for the plate and cutouts. Plan three registered planes in every shot: distinct foreground silhouettes, readable midground shapes extending beneath the foreground, and a continuous background behind both. Keep those depths legible even in close shots. State how foreground order changes during the shot. A stationary supporting actor may remain in the scene only if required.
Return pose_variants: [] unless explicitly requested. New image variants requested: {bool(opts.get('extra_poses'))}.
Set shot lengths by the beat: enter the hook fast, escalate on new information or a physical change, and leave time to read the reaction and payoff. Change framing to reveal information, show an action or catch a reaction; avoid alternating wide and close shots mechanically. Reuse the same location and preserve screen direction between cuts.
    Cast 1–3 independently animated leads only when the story needs them. Keep stable distinct IDs, list only visible leads in each shot (or actors: []), and give each their own action, expression, view and direction. {cast_rule} Blocking times are fractions of the shot, x is screen center of the actor and y is foot/bottom contact, depth 0 is far and 1 is nearest. Only set speaks for the on-screen owner of the actual spoken line; never lip-sync narration on other actors. Give non-speaking actors intentional reactions.
key_shot = true ONLY for the 2-4 shots that carry the video (the hook, the biggest reveal / payoff, the last shot); their places get a short animated background loop. Most shots are cut-outs animated in After Effects (hands, limbs, face parts), not videos."""
        result = LG.clean_storyboard(self.gemini([{'text': p}], temperature=0.6, models=self._q(opts)), script)
        if paced:
            result = shorts_direction.pace(result, LG.script_lines(script), seconds, make_maps=bool(opts.get('surface_maps')))
            if isinstance(result, dict):
                LG.direct_storyboard(result)
        return result

    def script_review(self, script, rules, style, wc, secs, opts, pack=''):
        """1.3.12: reads the WHOLE skill, scores EVERY one of the 7 rules (quoted evidence) and every self-check item; whatever the
        model still skipped is asked again (same model), and anything left is shown as «not checked» - never silently dropped"""
        p = f"""You are a ruthless YouTube Shorts script doctor for a deadpan history/nature facts channel (US/UK/CA/AU audience).
{('Read the WHOLE channel skill first - it is the standard you judge against:' + chr(10) + '<<<SKILL' + chr(10) + pack + chr(10) + 'SKILL>>>') if pack else ''}
Channel style: <<<{style}>>>
THE 7 RULES of this channel (judge EVERY one):
{rules}
{LUMO_SCRIPT_RULE}
SELF-CHECK of the skill (judge EVERY item):
{SELF_CHECK_EN}
Measured: {wc} words, about {secs} seconds at 2.6 words/s (target 45-60 s, 180-240 words).
Also check: retention risk points, fact claims that need a source, words too hard for a global audience, and the July 2026
YouTube 'inauthentic content' policy (template content with no story arc is not monetizable).
HOW TO WORK - completeness matters more than speed, take the time you need:
1. Go through the 7 rules one by one, in order 1 to 7. For each, find the exact words in the script that meet or break it and quote them.
   Never skip, merge or summarise rules. A rule that is not met at all gets score 0 and says so.
2. Go through the self-check list item by item in the same way.
3. Scan every narrator line LITERALLY against the banned phrase list in 04_humor section 4 and list every hit.
4. Only then write the verdict, the fixes and the rewrite.
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{"score":0-100,"verdict_fa":"2 Persian sentences",
 "rules":[EXACTLY 7 objects, n = 1,2,3,4,5,6,7 in this order: {{"n":1,"name_fa":"Persian rule name","score":0-10,"status":"pass|partial|fail","evidence":"the exact words from the script (or 'missing')","issue_fa":"Persian: what is wrong or good","fix":"English: exact rewrite suggestion (empty if it passes)"}}],
 "checklist":[EXACTLY {len(SELF_CHECK_FA)} objects, k = 1..{len(SELF_CHECK_FA)} in the order of the self-check list: {{"k":1,"ok":true,"note_fa":"Persian: short reason, quote if it fails"}}],
 "banned_hits":["every banned phrase found, exactly as written in the script (empty list if none)"],
 "retention_risks_fa":["Persian: where viewers will swipe away and why"],
 "fact_checks":[{{"claim":"English claim","risk_fa":"Persian: why to verify"}}],
 "hook_options":["3 English hooks under 2 seconds (max 12 words), impossible 'you' framing"],
 "loop_options":["2 English last lines that loop back into the first line"],
 "top_fixes_fa":["3 most important Persian fixes"],
 "lumo_fa":"Persian: are the Lumo cameos right (count, length, timing, inside the topic)? what to change",
 "rewritten":"the full improved English script (keep facts, 180-240 words, apply all rules, keep the LUMO: lines - fix them, never drop them)"}}"""
        res = self.gemini([{'text': p}], temperature=0.4, models=self._q(opts))
        return self._review_complete(res, script, rules, pack, opts, retry=self.last_used.get('key') != 'GapGPT')

    def _review_complete(self, res, script, rules, pack, opts, retry=True):
        if not isinstance(res, dict) or res.get('raw_reply'):
            return res

        def collect(items, key, top):
            got = {}
            for x in items or []:
                if not isinstance(x, dict):
                    continue
                try:
                    k = int(x.get(key))
                except (TypeError, ValueError):
                    continue
                if 1 <= k <= top and k not in got:
                    got[k] = {**x, key: k}
            return got
        R = collect(res.get('rules'), 'n', 7)
        C = collect(res.get('checklist'), 'k', len(SELF_CHECK_FA))
        miss_r = [k for k in range(1, 8) if k not in R]
        miss_c = [k for k in range(1, len(SELF_CHECK_FA) + 1) if k not in C]
        res['review_retry'] = bool(retry and (miss_r or miss_c))
        if res['review_retry']:
            p = f"""You reviewed this channel script but skipped part of the checklist. Do ONLY the missing parts now, carefully, quoting the script.
{('<<<SKILL' + chr(10) + pack + chr(10) + 'SKILL>>>') if pack else ''}
THE 7 RULES:
{rules}
{LUMO_SCRIPT_RULE}
SELF-CHECK LIST:
{SELF_CHECK_EN}
MISSING RULES (judge each): {miss_r or 'none'}
MISSING SELF-CHECK ITEMS (judge each): {miss_c or 'none'}
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{"rules":[one object per missing rule: {{"n":<rule number>,"name_fa":"Persian rule name","score":0-10,"status":"pass|partial|fail","evidence":"exact words or 'missing'","issue_fa":"Persian","fix":"English rewrite or empty"}}],
 "checklist":[one object per missing item: {{"k":<item number>,"ok":true,"note_fa":"Persian"}}]}}"""
            try:
                r2 = self.gemini([{'text': p}], temperature=0.3, models=self._q(opts))
                if isinstance(r2, dict):
                    R.update({k: v for k, v in collect(r2.get('rules'), 'n', 7).items() if k in miss_r})
                    C.update({k: v for k, v in collect(r2.get('checklist'), 'k', len(SELF_CHECK_FA)).items() if k in miss_c})
            except Exception:
                pass
        res['rules_missing'] = [k for k in range(1, 8) if k not in R]
        for k in res['rules_missing']:
            R[k] = {'n': k, 'name_fa': RULE_NAMES_FA[k - 1], 'score': None, 'status': 'unchecked',
                    'issue_fa': 'این قانون در پاسخ بررسی نشده است.'}
        for k, x in R.items():
            x.setdefault('name_fa', RULE_NAMES_FA[k - 1])
        res['rules'] = [R[k] for k in sorted(R)]
        res['checklist'] = [{**C.get(k, {'ok': None, 'note_fa': 'بررسی نشد'}), 'k': k, 'item_fa': SELF_CHECK_FA[k - 1]}
                            for k in range(1, len(SELF_CHECK_FA) + 1)]
        if not isinstance(res.get('banned_hits'), list):
            res['banned_hits'] = []
        return res

    def jokes(self, topic, rules, style, opts, pack=''):
        """1.3.13: the joke writer also reads the whole skill automatically (characters, formats, facts, banned phrases, STATE)"""
        p = f"""You write deadpan comedy for a faceless YouTube Shorts channel (history & nature facts, US/UK/CA/AU audience).
{('Read the WHOLE channel skill first - every joke must fit it:' + chr(10) + '<<<SKILL' + chr(10) + pack + chr(10) + 'SKILL>>>') if pack else ''}
Channel style: <<<{style}>>>
Channel script rules: {rules}
{LUMO_SCRIPT_RULE}
HUMOUR GUIDE (follow it strictly - jokes must read like the real human examples, never like AI):
<<<{getattr(self, 'humor_ref', '')}>>>
Use techniques T1-T13 and tag each joke with the technique id in "type". Zero banned phrases, no exclamation marks, no puns, no explaining.
TOPIC / FACT (may be Persian): <<<{topic}>>>
Return ONLY JSON: {{"fact_fa":"Persian: the core real fact you used + a note if it needs verification",
 "hooks":["6 English hooks under 2 seconds, impossible 'you' framing (e.g. 'You are a sardine. Your whole family is lunch.')"],
 "two_worlds":["3 English 'two worlds' contrasts (ancient vs modern, tiny vs huge...)"],
 "ladder":["5 English numeric ladder rungs that escalate (each with a real number)"],
 "jokes":[{{"setup":"English","punchline":"English deadpan punchline","type":"understatement|absurd comparison|callback|modern analogy|dark"}}],
 "captions":["8 single bold English words for on-screen captions"],
 "titles":["5 English Shorts titles under 60 characters"],
 "loop_endings":["3 English last lines that loop to the first line"]}}
Give 8 jokes. Avoid offensive content about real ethnic/religious groups."""
        return self.gemini([{'text': p}], temperature=0.9, models=self._q(opts))

    def similar(self, src, image=None):
        parts = [{'text': f"""A video editor wants assets SIMILAR to this one (same emotion / comedic use / vibe), from his meme library and the web.
ASSET: {json.dumps(src, ensure_ascii=False)[:900]}
{'The attached image is a frame of it.' if image else ''}
Return ONLY JSON: {{"what_fa":"Persian: what this asset is and when it is used (1 sentence)",
 "queries":["6 short English search phrases for similar assets (synonyms, same emotion, alternative memes)"],
 "tags":["5 english tags"],
 "web_fa":"Persian description to search the internet for similar assets",
 "alt_memes":["3 other well-known meme names with the same vibe"]}}"""}]
        if image:
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(image).decode()}})
        return self.gemini(parts, temperature=0.4)

    def copyright_check(self, items, note):
        p = f"""You are a YouTube copyright & monetization advisor (Content ID, fair use is NOT a safe harbour, 3 strikes in 90 days =
termination, July 2026 inauthentic-content rules, AI/synthetic content disclosure). The creator makes faceless Shorts with
AI-generated scenes (Google Flow) and adds memes/SFX from his library. Each item has a risk label from its license:
green = CC0/PD/Pexels/Pixabay/own, yellow = CC BY (attribution required), red / meme = copyrighted reference.
HOW HE USES THEM (may be Persian): <<<{note or 'not specified'}>>>
ITEMS: {json.dumps(items, ensure_ascii=False)[:6000]}
Return ONLY JSON: {{"overall":"low|medium|high","verdict_fa":"2 Persian sentences",
 "items":[{{"id":<id>,"risk":"low|medium|high","reason_fa":"Persian","action_fa":"Persian: keep / shorten to N s / transform / replace with a CC0 alternative / recreate in Flow"}}],
 "credits_needed":true,
 "disclosure_fa":"Persian: whether to tick 'altered or synthetic content' in YouTube Studio and why",
 "tips_fa":["3-5 Persian practical tips"]}}"""
        return self.gemini([{'text': p}], temperature=0.2)

    # ------------------------------------------------------------ script writer (fact-grounded)
    def wiki(self, queries, max_articles=4, chars=5000):
        """free, keyless sources: English Wikipedia search + plain-text article (refs/see-also cut)"""
        titles = []
        for q in [x for x in queries if x][:5]:
            try:
                j = self._get('https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(
                    {'action': 'query', 'list': 'search', 'srsearch': q, 'srlimit': 2, 'format': 'json', 'utf8': 1}), ttl=7 * 86400)
            except Exception:
                continue
            for h in (j.get('query') or {}).get('search', []):
                if h['title'] not in titles:
                    titles.append(h['title'])
        src = []
        for t in titles[:max_articles]:
            try:
                j = self._get('https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(
                    {'action': 'query', 'prop': 'extracts', 'explaintext': 1, 'redirects': 1, 'titles': t, 'format': 'json'}), ttl=7 * 86400)
                pg = list(j['query']['pages'].values())[0]
            except Exception:
                continue
            txt = re.split(r'\n==+ ?(See also|References|Notes|Further reading|External links|Bibliography|Sources|Citations) ?==+', pg.get('extract') or '')[0]
            txt = re.sub(r'\n{3,}', '\n\n', txt).strip()
            if len(txt) < 300:
                continue
            src.append({'id': f'S{len(src) + 1}', 'title': pg['title'], 'url': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(pg['title'].replace(' ', '_')),
                        'text': txt[:chars]})
        return src

    def write_ideas(self, pack, cat, topic, fmt, fmt_id, past, opts):
        cat_txt = f"CATEGORY: {cat['emoji']} {cat['scope']}" if cat else 'CATEGORY: any of the 12 categories (pick the strongest).'
        fx = f"FORMAT: {fmt_id} (see formats)" if fmt == 'short' and fmt_id else ('FORMAT: Shorts, mix F1/F2/F3' if fmt == 'short' else 'FORMAT: long-form 8-12 min')
        p = f"""You are the head of content of this channel. Here is the channel's full skill and current state:
<<<SKILL
{pack}
SKILL>>>
{cat_txt}
{fx}
USER TOPIC HINT (optional, may be Persian): <<<{topic or 'none'}>>>
ALREADY MADE OR WRITTEN - never repeat or closely copy: {' | '.join(past) if past else 'nothing yet'}
Give 6 video ideas: evergreen, factually solid (well-documented on Wikipedia), a natural real-number ladder, using the proven
formats in fresh ways (not the saturated ones). For each idea suggest where Lumo fits (excuse id).
Return ONLY JSON: {{"ideas":[{{"title":"English title (<50 chars)","format_id":"F1|F2|F3|LONG","hook":"first spoken line, under 2 s",
 "angle_fa":"Persian: the idea in one sentence","why_fa":"Persian: why it should work (pattern + data)","pattern":"which proven pattern",
 "ladder":"the numeric/time ladder in 5 short English rungs","lumo_fa":"Persian: Lumo's cameo idea","wiki_queries":["3 English Wikipedia search queries that cover the facts"],
 "fact_risk":"low|medium|high"}}]}}"""
        return self.gemini([{'text': p}], temperature=0.9, models=self.models_for(opts))

    def topic_queries(self, topic, cat):
        p = f"""Turn this video topic (may be Persian) into research queries. Topic: <<<{topic}>>> Category: {cat['scope'] if cat else 'any'}
Return ONLY JSON: {{"title":"English working title","wiki_queries":["3-4 English Wikipedia search queries (article-title style)"]}}"""
        return self.gemini([{'text': p}], temperature=0.2)

    def write_script(self, pack, cat, title, idea, fmt, fmt_id, sources, notes, style, opts, extra_jokes=False, ep_no=1):
        S = '\n\n'.join(f"[{x['id']}] {x['title']}\n{x['text']}" for x in sources)
        if fmt == 'short':
            shape = ('"beats":[{"line":"exact sentence(s) for this beat","speaker":"narrator|lumo","caption":"ONE bold English word","visual":"English: what is on screen (realistic AI scene; real plain face, the cartoon eyes/brows/mouth are animated later)"}],')
            task = f"Write YouTube Short episode {ep_no} in format {fmt_id}. Follow that format's beat map, the 7 rules, the length budget, the cameo rules and the CURRENT PHASE in STATE."
        else:
            shape = ('"chapters":[{"title":"chapter title","start":"m:ss estimate","summary_fa":"Persian 1 line"}],'
                     '"beats":[{"line":"exact sentence(s)","speaker":"narrator|lumo","caption":"ONE bold English word","visual":"English: what is on screen"}],'
                     '"thumbnail_prompt":"Nano Banana prompt for a 16:9 thumbnail in our style (no text in image)","thumb_text":"2-4 word thumbnail text",')
            task = f"Write long-form episode {ep_no} (8-12 minutes, 1300-1900 words) with chapters, re-hooks and the Lumo B-story, following the long-form rules and the CURRENT PHASE in STATE."
        humor = ('EXTRA JOKES: ON - the creator asked for more jokes: about 1 joke per 5 seconds using techniques T1-T13. Never at the cost of a fact.'
                 if extra_jokes else 'EXTRA JOKES: OFF - native humour only (deadpan verdicts, contrast, Lumo cameos). Most lines are plain facts told flatly.')
        p = f"""You are the head writer of this channel. Read the whole skill and current state first:
<<<SKILL
{pack}
SKILL>>>
VISUAL STYLE GUIDE (creator's current version): <<<{style}>>>
TASK: {task}
CATEGORY: {cat['id'] + ' - ' + cat['scope'] if cat else 'pick from the 12 categories'}
TOPIC / TITLE: {title}
{('IDEA: ' + json.dumps(idea, ensure_ascii=False)) if idea else ''}
CREATOR NOTES (may be Persian): <<<{notes or 'none'}>>>
{humor}
HARD RULES: no banned phrase from 04_humor section 4 (not even once); no '!' in narrator lines; insults cut off before the bad word;
max 1 harsh narrator moment; Lumo never sad; each Short stands alone; every claim backed by the SOURCES below with a verbatim quote
(max 35 words); facts you cannot support go to "unverified" and must be hedged or removed in the script; never restate myths.
In "script", prefix non-narrator lines with "LUMO: " on their own line.
{LG.hand_rule()}
WORK LIKE THE SKILL'S WORKFLOW (SKILL.md steps 1-6), not in one pass - quality matters more than speed:
pick the format from 03_formats, draft, then run the SELF-CHECK below item by item and rewrite until every item passes.
Fill "self_check" honestly: one entry per item, ok=false with a reason if you could not make it pass.
SELF-CHECK:
{SELF_CHECK_EN}
SOURCES:
{S or '(no sources found - write carefully and put every specific fact into "unverified")'}

Return ONLY JSON: {{"title_options":["3 English titles <50 chars"],"format_id":"{fmt_id if fmt == 'short' else 'LONG'}","hook":"first line",
 "script":"the full narration, paragraphs separated by blank lines",
 {shape}
 "lumo_cameos":[{{"beat":<beat index>,"excuse":"one excuse id","narrator_tone":"harsh|cold|ignore|soft","what_fa":"Persian: what happens"}}],
 "claims":[{{"claim":"short English claim as said in the script","source":"S1","quote":"verbatim supporting sentence from that source"}}],
 "unverified":["claims you could not support"],
 "description":"2 hooky lines + 'Sources:' list (source titles) + 'Some scenes are AI-generated.'",
 "tags":["8-12 tags"],"pinned_comment":"one pinned comment in the Narrator's voice",
 "pronunciations":[{{"word":"hard name","say":"respelling e.g. moh-suh-SOR-us"}}],
 "lumo_canon":["new facts about Lumo/Narrator established in this episode (English, short) or empty"],
 "planned_done":[<ids of planned story events from STATE this episode delivers, or empty>],
 "self_check":[{len(SELF_CHECK_FA)} objects in self-check order: {{"k":1,"ok":true,"note_fa":"Persian, short"}}],
 "notes_fa":"Persian: 2 short notes for the editor (rhythm, which beat is the punchline)"}}"""
        res = self.gemini([{'text': p}], temperature=0.8, models=self.models_for(opts))
        if isinstance(res, dict) and isinstance(res.get('self_check'), list):      # 1.3.12: label the writer's own self-check
            for x in res['self_check']:
                try:
                    if isinstance(x, dict):
                        x['item_fa'] = SELF_CHECK_FA[int(x.get('k')) - 1]
                except (TypeError, ValueError, IndexError):
                    pass
        return res

    def verify_claims(self, items, sources):
        S = '\n\n'.join(f"[{x['id']}] {x['title']}\n{x['text']}" for x in sources)
        p = f"""Fact-check each claim strictly against the SOURCES (not your memory).
CLAIMS: {json.dumps(items, ensure_ascii=False)}
SOURCES:
{S}
Return ONLY JSON: {{"results":[{{"i":<index>,"status":"supported|partial|unsupported|contradicted","source":"S#",
 "evidence":"short verbatim quote from a source or empty","fix":"English: corrected wording if not fully supported, else empty"}}]}}"""
        return self.gemini([{'text': p}], temperature=0.0)

    def fix_script(self, pack, res, problems, sources, fmt, opts):
        S = '\n\n'.join(f"[{x['id']}] {x['title']}\n{x['text']}" for x in sources)
        p = f"""Revise this channel script. Keep the style, rhythm, hook, loop, Lumo cameos and structure. Change ONLY what is needed to fix
these problems (false/unsupported facts -> fix, hedge or remove; AI-sounding phrases -> rewrite as plain deadpan human lines per 04_humor):
{json.dumps(problems, ensure_ascii=False)}
<<<SKILL
{pack}
SKILL>>>
CURRENT SCRIPT JSON: {json.dumps({k: res.get(k) for k in ('script', 'beats', 'claims', 'unverified', 'chapters', 'lumo_cameos')}, ensure_ascii=False)}
SOURCES:
{S}
Return ONLY JSON with the same keys: {{"script":"...","beats":[...],"claims":[{{"claim":"...","source":"S#","quote":"verbatim"}}],"unverified":[...],"chapters":[...],"lumo_cameos":[...],"changes_fa":["Persian: what you changed"]}}"""
        return self.gemini([{'text': p}], temperature=0.4, models=self.models_for(opts))

    def vox_chunks(self, vox_ref, res, opts):
        p = f"""You are the voice director. Convert this final script into VoxCPM2 chunks following the reference exactly
(one speaker per chunk, 8-15 seconds of the same paragraph per chunk, EMPTY instruction except the single mild harsh line, cut-off
insult handling, pauses, takes, cfg, numbers written as spoken words in "text", no parentheses inside "text" - use em dashes). Cover the WHOLE script in order, nothing added, nothing dropped (except converting numbers to words).
<<<VOXCPM2 REFERENCE
{vox_ref}
REFERENCE>>>
SCRIPT: {LG.strip_stage(res.get('script', ''))}
(Lines starting with "HAND:" are silent stage directions for the edit - they are already removed above; never voice them.)
BEATS: {json.dumps(res.get('beats') or [], ensure_ascii=False)[:9000]}
CAMEOS: {json.dumps(res.get('lumo_cameos') or [], ensure_ascii=False)}
Return ONLY JSON: {{"vox":[{{"i":1,"speaker":"narrator|lumo","instruction":"","text":"...","takes":3,"cfg":2.0,"pause_after_ms":200,"note":"optional edit note"}}],
 "voice_tips_fa":"Persian: 1-2 tips for recording/rendering this episode"}}"""
        import voxchunk as VC
        ans = self.gemini([{'text': p}], temperature=0.3, models=self.models_for(opts))
        vox, tips = VC.normalise(ans)                                  # 1.3.14: list / {"chunks"} / ... all accepted
        return {**(ans if isinstance(ans, dict) else {}), 'vox': vox, 'voice_tips_fa': tips}

    def shorts_from_long(self, pack, res, sources, opts):
        S = '\n\n'.join(f"[{x['id']}] {x['title']}\n{x['text'][:2500]}" for x in sources)
        p = f"""Cut this long-form script into 3 stand-alone YouTube Shorts (each must work without the long video and make viewers want it).
Use F1/F2/F3 beat maps, the 7 rules, 2 Lumo cameos each (follow the CURRENT PHASE), native humour only, no banned phrases.
Reuse only facts already in the claims/sources.
<<<SKILL
{pack}
SKILL>>>
LONG SCRIPT: {res.get('script', '')[:9000]}
CLAIMS: {json.dumps(res.get('claims', []), ensure_ascii=False)[:4000]}
SOURCES (short): {S}
Return ONLY JSON: {{"shorts":[{{"title":"<50 chars","format_id":"F1|F2|F3","script":"140-190 words + cameo lines prefixed LUMO:",
 "beats":[{{"line":"...","speaker":"narrator|lumo","caption":"ONE word","visual":"..."}}],
 "lumo_cameos":[{{"beat":0,"excuse":"id","narrator_tone":"harsh|cold|ignore|soft","what_fa":"..."}}],
 "claims":[{{"claim":"...","source":"S#","quote":"verbatim"}}],"why_fa":"Persian: which part of the long video and why it works alone"}}]}}"""
        return self.gemini([{'text': p}], temperature=0.7, models=self.models_for(opts))

    JURY_PROMPT = """You are judge {j} of {n} on an independent panel for a faceless English YouTube Shorts channel
(Pinicore-style animated nature/history facts, deadpan narrator, audience US/UK/CA/AU, 13-34). Judge alone; do not be polite.
A) TITLES - rank them from most to least likely to be clicked in the Shorts feed WITHOUT being a lie about the video:
{titles}
B) SCRIPT LINES - numbered:
{lines}
Pick the up-to-3 STRONGEST lines (funniest, most surprising, most re-watchable) and the up-to-3 WEAKEST lines.
Weak = boring, filler, or sounds AI-written (generic phrasing, 'imagine', 'buckle up', 'in a world', puns, rule-of-three lists,
explaining the joke, motivational endings). For each weak line give a rewrite in the SAME voice and similar length (keep facts identical).
Return ONLY JSON: {{"title_rank":[title numbers, best first],"title_why":"one short English sentence",
"best_lines":[{{"i":line number,"why":"short"}}],"weak_lines":[{{"i":line number,"why":"short","fix":"rewrite"}}]}}"""

    def jury(self, titles, lines, gemini_judge=True):
        """Several different models judge independently, in parallel; results are aggregated (Borda for titles, votes for lines)."""
        judges = []
        if self.key('nvidia'):
            judges += [('nim', m) for m in self.nim_models()[:3]]
            if gemini_judge and self.gemini_keys():
                judges.append(('gemini', None))  # one Gemini judge (fast chain)
        elif self.gemini_keys():  # no NVIDIA key: three different Gemini models judge separately
            judges += [('gemini', m) for m in ('gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite')]
        if not judges:
            raise RuntimeError('NO_JUDGES')
        T = '\n'.join(f'{i + 1}. {t}' for i, t in enumerate(titles)) or '(none)'
        L = '\n'.join(f'{i + 1}. {l}' for i, l in enumerate(lines))
        out = [None] * len(judges)

        def run(ix, kind, m):
            p = [{'text': self.JURY_PROMPT.format(j=ix + 1, n=len(judges), titles=T, lines=L)}]
            t0 = time.time()
            try:
                if kind == 'nim':
                    r = self.nim(p, True, 0.5, models=[m], timeout=150); name = m.split('/')[-1]
                else:
                    r = self._gemini_only(p, True, 0.5, [m] if m else self.models_for({'tier': 'fast'})); name = m or (self.last_used or {}).get('model', 'gemini')
                out[ix] = {'model': name, 'ok': True, 'r': r, 's': round(time.time() - t0, 1)}
            except Exception as e:
                out[ix] = {'model': (m or 'gemini').split('/')[-1], 'ok': False, 'err': str(e)[:160]}
        th = [threading.Thread(target=run, args=(i, k, m), daemon=True) for i, (k, m) in enumerate(judges)]
        [t.start() for t in th]; [t.join(200) for t in th]
        out = [o or {'model': judges[i][1] or 'gemini', 'ok': False, 'err': 'timeout'} for i, o in enumerate(out)]
        ok = [o for o in out if o['ok']]
        pts = {i: 0 for i in range(len(titles))}; first = {i: 0 for i in range(len(titles))}
        best, weak = {}, {}
        for o in ok:
            r = o['r'] if isinstance(o['r'], dict) else {}
            rank = [int(x) - 1 for x in (r.get('title_rank') or []) if str(x).strip().lstrip('-').isdigit() and 0 < int(x) <= len(titles)]
            rank = list(dict.fromkeys(rank))
            for pos, ti in enumerate(rank):
                pts[ti] += len(titles) - pos
            if rank:
                first[rank[0]] += 1
            for b in r.get('best_lines') or []:
                try:
                    i = int(b.get('i')) - 1
                except Exception:
                    continue
                if 0 <= i < len(lines):
                    best.setdefault(i, {'i': i, 'line': lines[i], 'votes': 0, 'why': []}); best[i]['votes'] += 1; best[i]['why'].append(f"{o['model']}: {b.get('why', '')}")
            for w in r.get('weak_lines') or []:
                try:
                    i = int(w.get('i')) - 1
                except Exception:
                    continue
                if 0 <= i < len(lines):
                    weak.setdefault(i, {'i': i, 'line': lines[i], 'votes': 0, 'why': [], 'fixes': []}); weak[i]['votes'] += 1
                    weak[i]['why'].append(f"{o['model']}: {w.get('why', '')}")
                    if w.get('fix'): weak[i]['fixes'].append(str(w['fix'])[:300])
        tl = sorted([{'t': titles[i], 'points': pts[i], 'first': first[i]} for i in pts], key=lambda x: (-x['points'], -x['first']))
        return {'judges': [{k: v for k, v in o.items() if k != 'r'} for o in out], 'n_ok': len(ok), 'titles': tl,
                'best': sorted(best.values(), key=lambda x: -x['votes'])[:5], 'weak': sorted(weak.values(), key=lambda x: -x['votes'])[:6], 'at': time.time()}

    def improve_script(self, pack, res, instructions, sources, opts):
        S = '\n\n'.join(f"[{x['id']}] {x['title']}\n{x['text']}" for x in sources)
        p = f"""You are the head writer. Apply ONLY these evidence-based improvements to the script below. Keep everything else
(facts, Lumo cameos, narrator tone, humour, loop) as it is. All non-negotiables of the skill still apply (no banned phrases,
no '!' in narrator lines, cut-off insults, every claim backed by SOURCES with a verbatim quote).
IMPROVEMENTS:
{chr(10).join('- ' + i for i in instructions)}
<<<SKILL
{pack}
SKILL>>>
CURRENT: {json.dumps({k: res.get(k) for k in ('title_options', 'format_id', 'script', 'beats', 'lumo_cameos', 'claims', 'unverified')}, ensure_ascii=False)}
SOURCES:
{S or '(none)'}
Return ONLY JSON: {{"title_options":["3"],"format_id":"F1|F2|F3|F4|LONG","script":"...","beats":[{{"line":"...","speaker":"narrator|lumo","caption":"ONE word","visual":"..."}}],
 "lumo_cameos":[{{"beat":0,"excuse":"id","narrator_tone":"harsh|cold|ignore|soft","what_fa":"..."}}],
 "claims":[{{"claim":"...","source":"S#","quote":"verbatim"}}],"unverified":[],"changes_fa":["Persian: what you changed"]}}"""
        return self.gemini([{'text': p}], temperature=0.5, models=self.models_for(opts))

    # ------------------------------------------------------------ Trilomo 0.10.5: variants for the trial-and-error loop
    def variants(self, pack, kind, ctx, n, opts):
        n = max(2, min(12, int(n or 6)))
        if kind == 'titles':
            task = (f"Write {n} DIFFERENT YouTube {'Short' if ctx.get('fmt') != 'long' else 'video'} titles for the script below, each with a 2-4 word "
                    "thumbnail text that does NOT repeat the title. Vary the angle (curiosity gap, number, direct 'you', contrast, list). "
                    "Never clickbait beyond what the script delivers. Titles 30-55 characters.")
            shape = '{"items":[{"title":"...","thumb":"2-4 words","angle":"gap|number|you|contrast|list|other"}]}'
        else:
            task = (f"Write {n} DIFFERENT opening hooks (the first 1-2 seconds, max 14 words, narrator voice) for this topic. Each must make the viewer "
                    "need the next sentence: curiosity gap, a surprising number, a direct 'you', or a flat contradiction. No questions that can be "
                    "answered with 'no'. True to the facts. Vary the technique.")
            shape = '{"items":[{"hook":"...","technique":"gap|number|you|contradiction|list|other","why_fa":"Persian, one line"}]}'
        p = f"""You are the head writer of this channel. Follow the skill (voice, non-negotiables, banned phrases).
<<<SKILL
{pack[:24000]}
SKILL>>>
TASK: {task}
CONTEXT: {json.dumps(ctx, ensure_ascii=False)[:9000]}
Return ONLY JSON: {shape}"""
        r = self.gemini([{'text': p}], temperature=0.95, models=self.models_for(opts))
        items = [x for x in (r.get('items') if isinstance(r, dict) else r) or [] if isinstance(x, dict)]
        return {'items': items[:n]}

    # ------------------------------------------------------------ v11: auto QC (package 2) + upload pack (package 3)
    def judges(self):
        """same panel rule as the jury: up to 3 NVIDIA models (+1 Gemini), else three different Gemini models."""
        J = []
        if self.key('nvidia'):
            J += [('nim', m) for m in self.nim_models()[:3]]
            if self.gemini_keys():
                J.append(('gemini', None))
        elif self.gemini_keys():
            J += [('gemini', m) for m in ('gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite')]
        return J

    def panel(self, prompt_fn, temperature=0.2, timeout=200):
        """run the same (text) prompt on every judge in parallel -> [{'model','ok','r'|'err'}]"""
        J = self.judges()
        if not J:
            raise RuntimeError('NO_JUDGES')
        out = [None] * len(J)

        def run(ix, kind, m):
            p = [{'text': prompt_fn(ix + 1, len(J))}]
            try:
                if kind == 'nim':
                    r = self.nim(p, True, temperature, models=[m], timeout=150); name = m.split('/')[-1]
                else:
                    r = self._gemini_only(p, True, temperature, [m] if m else self.models_for({'tier': 'fast'})); name = m or (self.last_used or {}).get('model', 'gemini')
                out[ix] = {'model': name, 'ok': True, 'r': r if isinstance(r, dict) else {}}
            except Exception as e:
                out[ix] = {'model': (m or 'gemini').split('/')[-1], 'ok': False, 'err': str(e)[:160]}
        th = [threading.Thread(target=run, args=(i, k, m), daemon=True) for i, (k, m) in enumerate(J)]
        [t.start() for t in th]; [t.join(timeout) for t in th]
        return [o or {'model': J[i][1] or 'gemini', 'ok': False, 'err': 'timeout'} for i, o in enumerate(out)]

    FACT_JURY_PROMPT = """You are fact-checker {j} of {n} on an independent panel. Work ALONE and be strict but fair.
A faceless YouTube Shorts channel will publish the numbered script lines below. The ONLY allowed evidence is the
Wikipedia excerpts that follow (do not use your memory to approve a claim; you may use it only to suspect one).
For every line that states a checkable FACT (numbers, names, dates, causes, superlatives, "only", "first", "never"):
- supported: the excerpts clearly say it (do not list these)
- partial: roughly right but a detail (number, unit, who, when, "always/never") is off or overstated
- unsupported: the excerpts do not say it
- contradicted: the excerpts say otherwise
Jokes, opinions, second-person role-play ("You are a hagfish") and obvious comic exaggeration of the CHARACTER are NOT facts.
LINES:
{lines}
WIKIPEDIA EXCERPTS:
{src}
Return ONLY JSON: {{"flags":[{{"i":<line number>,"status":"partial|unsupported|contradicted","why":"max 20 words, English, quote the excerpt if it contradicts","source":"S1|S2|..","fix":"the same line rewritten so it is true, same tone and similar length (English)"}}]}}
Return {{"flags":[]}} if every factual line is supported."""

    def fact_jury(self, lines, sources):
        L = '\n'.join(f'{i + 1}. {l}' for i, l in enumerate(lines))
        per = max(2500, 26000 // max(1, len(sources)))
        S = '\n\n'.join(f"[{s['id']}] {s['title']}\n{s['text'][:per]}" for s in sources) or '(no sources found)'
        out = self.panel(lambda j, n: self.FACT_JURY_PROMPT.format(j=j, n=n, lines=L, src=S))
        ok = [o for o in out if o['ok']]
        agg = {}
        for o in ok:
            seen = set()
            for f in (o['r'].get('flags') or []):
                try:
                    i = int(f.get('i')) - 1
                except Exception:
                    continue
                if not (0 <= i < len(lines)) or i in seen or f.get('status') not in ('partial', 'unsupported', 'contradicted'):
                    continue
                seen.add(i)
                a = agg.setdefault(i, {'i': i + 1, 'line': lines[i], 'votes': 0, 'status': {}, 'why': [], 'fix': [], 'models': []})
                a['votes'] += 1; a['status'][f['status']] = a['status'].get(f['status'], 0) + 1; a['models'].append(o['model'])
                if f.get('why'): a['why'].append(str(f['why'])[:220])
                if f.get('fix'): a['fix'].append(str(f['fix'])[:400])
        flags = []
        for a in agg.values():
            st = max(a['status'], key=lambda k: (a['status'][k], {'contradicted': 3, 'unsupported': 2, 'partial': 1}[k]))
            a['status'] = st
            a['level'] = 'bad' if (a['votes'] >= 2 or st == 'contradicted') else 'maybe'
            a['why'] = a['why'][:3]; a['fix'] = a['fix'][:1]
            flags.append(a)
        flags.sort(key=lambda a: (a['level'] != 'bad', a['i']))
        return {'flags': flags, 'judges': [{'model': o['model'], 'ok': o['ok'], 'err': o.get('err', '')} for o in out], 'n_ok': len(ok),
                'sources': [{'id': s['id'], 'title': s['title'], 'url': s['url']} for s in sources], 'at': time.time()}

    IMG_QC_PROMPT = """You are the quality checker of AI-generated storyboard images for a faceless YouTube Shorts channel
(Pinicore style: realistic scene; the face stays photorealistic and PLAIN - no eyes, eyebrows or mouth drawn, they are animated later, so a plain face is CORRECT; vertical 9:16, NO text in images).
{refs_note}
The shot prompt was: <<<{prompt}>>>
Then come {n} CANDIDATE image(s), in order (candidate 1 = first image after the references).
For each candidate judge 0-10:
- match: same character as the character sheet (species/shape/colours/face style) and same location as the environment plate
- prompt: shows the action, camera and expression the prompt asks for
- clean: no text/letters/watermarks, no extra limbs or melted faces, no logos or real celebrities, and the face/head is NOT cartoonized (only eyes/brows/mouth may be cartoon)
Return ONLY JSON: {{"cands":[{{"c":1,"match":0,"prompt":0,"clean":0,"issue_fa":"one short Persian sentence: the main problem, or empty"}}],
 "best":<candidate number>, "redo":true/false (true only if even the best one is unusable: match<5 or clean<5)}}"""

    def scene_masks(self, images, brief, multiplane=False):
        prompt = """Return registered polygons on the provided references; never redraw the inputs.
Image 1 is the exact clean plate. Image 2, when present, is the exact transparent cutout over neutral gray.
Return JSON {layers:[{role:"foreground",polygon:[[x,y],...],depth:0.7}], materials:[{name:"skin",polygon:[[x,y],...]}],
pose_materials:[[{name:"cloth",polygon:[[x,y],...]}]],
actor_materials:{"actor_id":[{name:"fur",polygon:[[x,y],...]}]},
blocking:[{t:0, x:0.5, y:0.9, scale:0.45, depth:0.5, angle:0}],
camera:[{t:0,x:0.5,y:0.5,zoom:1}], shade:[{rect:[0.2,0.3,0.4,0.9],strength:0.55,feather:0.05,behind:0.7}],
light:[{t:0, x:0.25, y:0.25, z:0.65, r:1, g:0.94, b:0.86, power:0.8, ambient:0.35}]}.
Coordinates are normalized from 0 to 1, origin top left, and silhouettes must follow the visible edges.
Return one polygon layer per required foreground, midground or background object named in the brief, matching its exact outline on image 1, with distinct depth values as directed. Do not invent objects. If no required object is visible, return an empty list. Material names: skin, cloth, wool, fur,
hair, leather, metal. Blocking uses normalized coordinates, feet as the anchor, scale as fraction of frame height and increasing depth closer to camera.
Give blocking keyframes only if the shot brief specifically directs motion. Keep characters registered at the start. Omit uncertain regions.
Give a separate set of material polygons for each alternate cutout identified in the brief, measured on that image, in attachment order.
If a cast order with IDs is present, return actor_materials keyed by those IDs, using coordinates measured on each respective cutout.
Use seconds within the planned shot for all keys. Camera starts on the approved plate; describe pan/zoom only if directed.
Use shade zones only for visible or directed shadow casters, with maximum actor depth affected in behind. Lighting positions use the same frame.
Colors are normalized RGB. """
        if multiplane:
            prompt += ("Multiplane override: find distinct real foreground and midground silhouettes in the clean plate and label "
                       "every polygon exactly 'foreground' or 'midground'. Return at least one polygon per role. Keep uncovered "
                       "area for the back plane, which is rebuilt from the original, so never return a background polygon. "
                       "Where a middle shape continues behind the foreground, extend its outline slightly under that foreground. "
                       "Use the intended foreground as an occluder and do not include the character in any mask. "
                       "If unsure about an edge, trace the visible outline and let the renderer extend it. ")
        prompt += 'Shot brief: ' + brief[:5200]
        parts = [{'text': prompt}] + [{'inline_data': {'mime_type': 'image/png', 'data': data}} for data in images]
        return self._gemini_only(parts, True, .1, self.models_for({'tier': 'fast'}))

    def image_qc(self, prompt, refs, cands, opts=None):
        """refs: [(label, jpeg bytes)], cands: [jpeg bytes] -> Gemini vision verdict"""
        try:
            from .shot_assets import judge_rules
        except ImportError:
            from shot_assets import judge_rules
        role = (opts or {}).get('asset_role', 'composite')
        if role in ('plate', 'layer'):
            refs = [(label, data) for label, data in refs if label != '00']
        note = []
        parts = []
        for lab, b in refs:
            note.append('character sheet' if lab == '00' else f'environment plate {lab}')
        refs_note = (f'First come {len(refs)} REFERENCE image(s): ' + ', '.join(note) + '.') if refs else 'There are no reference images; judge prompt and clean only (match = prompt).'
        parts.append({'text': self.IMG_QC_PROMPT.format(refs_note=refs_note, prompt=prompt[:1500], n=len(cands))
                     + '\nRole rules override the generic scoring instructions: ' + judge_rules(role)})
        for _, b in refs:
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(b).decode()}})
        for b in cands:
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(b).decode()}})
        return self._gemini_only(parts, True, 0.1, self.models_for(opts or {'tier': 'fast'}))

    UPLOAD_PROMPT = """You prepare the YouTube upload text for one video of a faceless English channel (audience US/UK/CA/AU).
Channel voice: deadpan, dry, specific, short sentences. It must read like a real successful creator wrote it
(think Sam O'Nella / Bernard / Pinicore descriptions), NEVER like AI: no "dive into", "journey", "fascinating", "uncover",
"buckle up", "mind-blowing", no emoji chains, no rhetorical "Did you know", no exclamation marks in a row.
FORMAT: {fmt}. Title ideas already written: {titles}
EVIDENCE (our own data on 4,195 Shorts): titles of 30-45 characters do best; "Animals that...", body-horror words,
never/don't, "How ...", a leading number, superlatives and "you" lift views; hashtags and era words in the title hurt.
{lumo_rule}
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{
 "titles":["5 options, no hashtags, no clickbait lies, max 60 chars"],
 "description":"2-3 short lines that continue the joke or add one true extra fact from the script (no sources, no hashtags here)",
 "hashtags":["exactly 3, lowercase, e.g. #shorts #history #animals - topical, no spam"],
 "tags":["8-12 search tags, lowercase"],
 "pinned_comment":"{pin_who}",
 "pinned_alt":["2 alternative pinned comments, same rules"],
 "thumb_text":"for long-form only: 2-4 word thumbnail text, else empty"
}}"""

    def upload_pack(self, script, titles, fmt, lumo_on, opts=None):
        if lumo_on:
            lumo = 'Lumo is the tiny trilobite mascot who sneaks into every video; the Narrator always throws him out. He is naive, sweet, over-eager, never sad.'
            pin = ('pinned comment written BY LUMO (the mascot) in character: max 18 words, naive and proud, lowercase is fine, '
                   'refers to something specific from THIS video, may ask the viewer one tiny question; not an ad, no "like and subscribe"')
        else:
            lumo = 'Lumo (the mascot) is currently absent from the videos - do NOT mention him.'
            pin = 'pinned comment by the Narrator: max 18 words, dry, refers to something specific from THIS video; no "like and subscribe"'
        p = self.UPLOAD_PROMPT.format(fmt='YouTube Short (45-60 s)' if fmt != 'long' else 'long-form video (8-12 min)', titles='; '.join(titles[:8]) or 'none',
                                      lumo_rule=lumo, script=script[:9000], pin_who=pin)
        return self.gemini([{'text': p}], temperature=0.8, models=self.models_for(opts or {'tier': 'fast'}))

    def lore_parse(self, text, state_md):
        p = f"""The creator describes what happened in the channel's story (Persian or English), or pastes a STATE UPDATE block.
Turn it into clean log entries. Keep facts exactly as the creator said; do not invent.
CURRENT STATE: <<<{state_md[:6000]}>>>
CREATOR TEXT: <<<{text}>>>
Return ONLY JSON: {{"entries":[{{"kind":"canon|lesson|planned","ep_from":<int or null>,"ep_to":<int or null>,"text":"short English sentence",
 "text_fa":"same in Persian"}}],"subs":<int or null if not mentioned>,"made_titles":["episode titles the creator says were made, if any"],
 "phase":"P0|P1|P2|P2b|P3|P4|P5 or null if not changed","summary_fa":"Persian: one line of what you recorded"}}
kind: canon = something that happened/was established about Lumo/Narrator; lesson = what worked/didn't (performance, style);
planned = a future event the creator wants."""
        return self.gemini([{'text': p}], temperature=0.1)

    def story_propose(self, pack, nxt, opts):
        p = f"""You are the story editor. Using the skill and current state, propose 3 alternative ways to deliver the next story beat
{('(milestone ' + nxt['id'] + ' ' + nxt['name'] + ': ' + nxt['do'] + ')') if nxt else '(a small recurring-gag evolution)'}.
Each must work inside ONE normal Short (max 2 extra lines of dialogue), stand alone for new viewers, keep the Narrator grumpy-not-hateful
and Lumo never sad, and be advertiser-safe.
<<<SKILL
{pack}
SKILL>>>
Return ONLY JSON: {{"proposals":[{{"title_fa":"Persian short title","text":"English: exactly what happens and the key lines",
 "text_fa":"Persian explanation","best_format":"F1|F2|F3","phase":"{nxt['id'] if nxt else ''}"}}]}}"""
        return self.gemini([{'text': p}], temperature=0.9, models=self.models_for(opts))

    def ref_image(self, url):
        try:
            return self._thumb_bytes(url)
        except Exception:
            return None

    # ------------------------------------------------------------ download
    def download(self, r, dest_root):
        """download one approved result → returns final local path"""
        kind = r['kind']; src = r['source'].split(':')[0]
        top = 'memes' if r.get('license_code') == 'meme' else 'web'
        folder = os.path.join(dest_root, top, {'video': 'videos', 'image': 'images', 'audio': 'sounds'}[kind], src)
        os.makedirs(folder, exist_ok=True)
        url = r['download']
        ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or {'video': '.mp4', 'image': '.jpg', 'audio': '.mp3'}[kind]
        if ext == '.jpeg':
            ext = '.jpg'
        slug = re.sub(r'[^A-Za-z0-9]+', '_', r['title'])[:50].strip('_') or 'item'
        base = f"{slug}__{src}_{str(r['rid']).split(':')[-1][:24]}"
        tmp = os.path.join(folder, base + ext + '.part')
        hdr = {'User-Agent': BROWSER_UA if r.get('license_code') == 'meme' else UA}
        cands, last = [url] + list(r.get('alt') or []), None
        for cu in cands:
            try:
                with urllib.request.urlopen(urllib.request.Request(cu, headers=hdr), timeout=120) as resp, open(tmp, 'wb') as f:
                    shutil.copyfileobj(resp, f, 1 << 20)
                if cu != url:  # real extension of the file we actually got
                    e2 = os.path.splitext(urllib.parse.urlparse(cu).path)[1].lower()
                    if e2 and e2 != ext:
                        nt = os.path.join(folder, base + e2 + '.part'); os.replace(tmp, nt); tmp, ext = nt, e2
                last = None; break
            except urllib.error.HTTPError as e:
                last = e
                if e.code != 404:
                    break
        if last:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise last
        final = os.path.join(folder, base + ext)
        # make everything Premiere-friendly
        conv = None
        if kind == 'video' and ext not in ('.mp4', '.mov'):
            conv = ('.mp4', ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart'])
        elif kind == 'audio' and ext not in ('.mp3', '.wav', '.aif', '.aiff', '.m4a'):
            conv = ('.wav', ['-c:a', 'pcm_s16le'])
        elif kind == 'image' and ext in ('.webp', '.tif', '.tiff', '.gif'):
            conv = ('.png', [])
        if conv:
            final = os.path.join(folder, base + conv[0])
            rr = subprocess.run([self.ffmpeg, '-y', '-v', 'error', '-i', tmp, *conv[1], final], capture_output=True, timeout=1800, creationflags=self.nowin)
            os.remove(tmp)
            if rr.returncode != 0 or not os.path.exists(final):
                raise RuntimeError('convert failed: ' + rr.stderr.decode('utf-8', 'ignore')[-300:])
        else:
            os.replace(tmp, final)
        meta = {k: r.get(k) for k in ('rid', 'source', 'title', 'author', 'author_url', 'page', 'license', 'license_code', 'license_url', 'attribution', 'query')}
        meta['downloaded'] = time.strftime('%Y-%m-%d %H:%M')
        open(final + '.license.json', 'w', encoding='utf-8').write(json.dumps(meta, ensure_ascii=False, indent=1))  # licence proof next to the file
        return final


# ------------------------------------------------------------ small utils
def _hk(k):
    return hashlib.sha1(k.encode()).hexdigest()[:10]


def _strip_fence(t):
    t = t.strip()
    if t.startswith('```'):
        t = re.sub(r'^```[a-zA-Z]*\n?', '', t); t = re.sub(r'```\s*$', '', t)
    return t


def _strip_html(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()


def _wm_code(short):
    s = short.lower().replace('-', ' ')
    if not s or any(x in s for x in (' sa', 'sharealike', ' nc', ' nd', 'gfdl', 'fair use', 'copyrighted', 'all rights')):
        return None
    if 'cc0' in s or 'cc zero' in s:
        return 'cc0'
    if s.startswith('public domain') or s.startswith('pd') or 'pd us' in s or 'no restrictions' in s:
        return 'pdm'
    if re.match(r'^cc by( \d(\.\d)?)?$', s):
        return 'by'
    return None


def _clean_title(t):
    t = re.sub(r'\.(webm|ogv|ogg|jpg|jpeg|png|mp4|tif|tiff|wav|mp3|flac)$', '', str(t or ''), flags=re.I)
    return re.sub(r'\s+', ' ', t.replace('_', ' ')).strip()


def _title_from_url(u):
    m = re.search(r'/video/([a-z0-9-]+?)-\d+/?$', u or '')
    return m.group(1).replace('-', ' ') if m else ''


def _pexels_img(u, w):
    if not u:
        return ''
    base = u.split('?')[0]
    return f'{base}?auto=compress&cs=tinysrgb&w={w}'


for _n, _t in METHOD_TASK.items():          # every AI feature runs inside its own route
    if hasattr(Web, _n):
        setattr(Web, _n, _routed(getattr(Web, _n), _t))
