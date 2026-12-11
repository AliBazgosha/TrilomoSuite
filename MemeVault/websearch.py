"""
websearch.py — "describe what you want" → AI plan (Gemini) → search copyright-safe sources in parallel
→ AI re-rank by looking at thumbnails → user approves → download into the MemeVault library.

Sources (all have explicit licences that allow commercial YouTube use):
  video : Pexels (Pexels License), Pixabay (Pixabay Content License), Wikimedia Commons (PD/CC0/CC BY), NASA (PD*)
  image : Pexels, Pixabay, Openverse (CC0/PDM/CC BY), Wikimedia Commons
  audio : Freesound (CC0/CC BY), Openverse audio (CC0/PDM/CC BY)
Excluded on purpose: CC BY-SA, CC BY-NC, CC BY-ND, GFDL, GIPHY/Tenor (mostly copyrighted), anything without a clear licence.
"""
import json, os, re, time, hashlib, base64, threading, urllib.request, urllib.parse, urllib.error, subprocess, shutil, html
from concurrent.futures import ThreadPoolExecutor

UA = 'MemeVault/1.0 (personal meme library; contact: local user)'
BROWSER_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
TIMEOUT = 15
# v11.1 FACE RULE: the face stays REAL; only eyes + eyebrows + mouth are flat cartoon stickers (overrides older wording)
FACE_RULE = ('FACE RULE (strict, overrides any other wording): the protagonist\'s head and face stay PHOTOREALISTIC - real skin/fur/feathers/scales, '
             'real nose/snout/beak, real ears, real head shape, real lighting and texture; do NOT cartoonize, stylize, simplify or flatten the face or head. '
             'ONLY three parts are flat 2D cartoon stickers placed on that real face: the EYES (large white ovals, thick black outline, small solid black pupils), '
             'the EYEBROWS (simple thick black strokes) and the MOUTH (a minimal single black line/shape). No shading or 3D on those three parts.')
FACE_SHORT = 'photorealistic face/head; only the eyes, eyebrows and mouth are flat 2D cartoon stickers'


class Web:
    def __init__(self, cfg, data_dir, ffmpeg='ffmpeg', nowin=0):
        self.cfg, self.ffmpeg, self.nowin = cfg, ffmpeg, nowin
        self.apply_proxy()
        self.cache = os.path.join(data_dir, 'webcache'); os.makedirs(self.cache, exist_ok=True)
        self.usage_p = os.path.join(data_dir, 'gemini_usage.json')
        self.kstate_p = os.path.join(data_dir, 'gemini_keys_state.json')
        self.last_used = {}
        self.last_plan = None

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
            self.last_used = {'model': '⚡ NVIDIA · ' + m.split('/')[-1], 'key': 'NIM', 'fallback': True}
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

    def gemini(self, parts, json_mode=True, temperature=0.4, models=None):
        """Gemini first (unchanged behaviour). Only if Gemini cannot answer (quota / no key / region / all models failed)
        and an NVIDIA key is set and the backup is on: the same prompt goes to the NVIDIA models (text-only prompts)."""
        try:
            return self._gemini_only(parts, json_mode, temperature, models)
        except RuntimeError as e:
            text_only = all(isinstance(p, dict) and set(p) <= {'text'} for p in parts)
            if not (text_only and self.cfg.get('nim_fallback', True) and self.key('nvidia')):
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
        models = models or self.models_for()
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
                    last = f'{m}: {e}'; continue
                with self._klock:
                    st = self._kstate(); u = st['use'].setdefault(hk, {}); u[m] = u.get(m, 0) + 1; self._ksave(st)
                self._count(m); self.last_used = {'model': m, 'key': idx + 1}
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

    PLAN_PROMPT = """You are the search brain of "MemeVault", a meme/b-roll finder for a faceless English YouTube channel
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
     "recreate_prompt": "English image/video-generation prompt to make an ORIGINAL copyright-free version in our style: realistic AI-generated scene + a photorealistic character whose face stays real, with only the eyes, eyebrows and mouth as flat 2D cartoon stickers + one bold single-word caption. Describe the situation, pose, emotion and camera; DO NOT name or depict the real person, actor, show or copyrighted character."}}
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
            r['embed'] = f'https://www.youtube-nocookie.com/embed/{vid}?autoplay=1&mute=1&controls=0&loop=1&playlist={vid}&modestbranding=1'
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
FACE RULE (strict, overrides any other wording): the protagonist's head and face stay PHOTOREALISTIC - real skin/fur/feathers/scales, real nose/snout/beak, real ears, real head shape, real lighting and texture; do NOT cartoonize, stylize, simplify or flatten the face or head. ONLY three parts are flat 2D cartoon stickers placed on that real face: the EYES, the EYEBROWS and the MOUTH.

SOURCE / REFERENCE: {src}
{img_note}
USER NOTES (may be Persian): <<<{notes}>>>
OPTIONS: target={target}; protagonist={protagonist}; setting/era={setting}; duration={duration}s; variants={variants}

LEGAL RULE: if the reference is a famous meme, film, show, cartoon or real person, recreate ONLY the comedic beat, emotion,
pose logic and camera grammar with an ORIGINAL protagonist from our world (animal / historical person type). Never name or
describe the original character, actor, show, logo, costume or exact frame. The result must be 100% ours.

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
   "face": {{"style": "photorealistic face/head; ONLY eyes, eyebrows and mouth are flat 2D cartoon stickers", "expression": "...", "eyes": "...", "pupils_gaze": "...", "brows": "...", "mouth": "...", "timing": "..."}},
   "camera": {{"framing": "...", "angle": "...", "lens_mm": 0, "depth_of_field": "...", "movement": "...", "composition_notes": "leave top/bottom third clear for the caption"}},
   "lighting": {{"key": "...", "fill_rim": "...", "mood": "...", "color_grade": "...", "palette": ["#hex", "..."]}},
   "motion_timeline": [{{"t": "0.0-2.0s", "action": "...", "camera": "..."}}],
   "audio": {{"ambience": "...", "sfx": [{{"t": "...", "sound": "..."}}], "music": "none", "dialogue": "none"}},
   "on_screen_text": "none (caption is added in After Effects)",
   "negative": ["text", "subtitles", "watermark", "logo", "real celebrity likeness", "copyrighted character", "extra fingers", "deformed hands", "3D-shaded cartoon eyes", "cartoonized or stylized face/head", "..."]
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
 "desc_fa":"the same in one Persian sentence",
 "use_for":["2-3 short English editing situations, e.g. 'after a plan works', 'awkward silence'"]}]}"""}]
        for it in items:
            parts.append({'text': f"\nITEM id={it['id']} kind={it['kind']} name={it['name']!r} folder={it['folder']!r} "
                                  f"existing_tags={it.get('tags','')!r} transcript={(it.get('transcript') or '')[:220]!r}" +
                                  (' frame:' if it.get('img') else ' (no image)')})
            if it.get('img'):
                parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(it['img']).decode()}})
        r = self.gemini(parts, temperature=0.2)
        return {int(x['id']): x for x in (r.get('items') or []) if str(x.get('id', '')).isdigit() or isinstance(x.get('id'), int)}

    def script_match(self, script, style, opts):
        p = f"""You are the editor of a faceless YouTube Shorts channel. Split this voice-over script into editing BEATS
(one beat per sentence or strong clause, keep the original wording EXACTLY) and pick the perfect meme / reaction / SFX moment for each.
Channel style: <<<{style}>>>
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{"beats":[{{"line":"exact text of this beat",
 "beat_type":"hook|setup|fact|escalation|joke|punchline|loop",
 "emotion":"1-2 english words",
 "needs":"meme|reaction|sfx|broll|none",
 "visual_fa":"Persian: what should be on screen at this moment (1 short sentence)",
 "lib_queries":["3 short english search phrases a library of memes/reactions/sfx would match, e.g. 'smug grin', 'evil laugh', 'record scratch'"],
 "tags":["3-5 english emotion/situation tags"],
 "sfx":["0-2 short english sound searches"],
 "web_query_fa":"Persian description to search the internet for this meme/asset",
 "caption":"ONE bold English word for the on-screen caption or empty"}}],
 "notes_fa":"2 Persian sentences of editing advice for rhythm"}}"""
        return self.gemini([{'text': p}], temperature=0.4, models=self._q(opts))

    def storyboard(self, script, style, opts):
        p = f"""You are the director + prompt engineer of a faceless YouTube Shorts channel that generates every shot in GOOGLE FLOW
(Nano Banana 2.1 for start frames, Veo 3.1 Lite 8s clips with native sound, Omni Flash up to 15s).
Channel style guide (follow strictly): <<<{style}>>>
Turn this voice-over script into a shot-by-shot storyboard. One shot per beat (usually 1 sentence), 2-5 s each,
fast Shorts rhythm, 9:16. Keep ONE consistent protagonist across all shots unless the script needs others.
Group the shots into 1-4 recurring LOCATIONS ("environments"). The character sheet and each environment plate are generated first and then
attached to every shot as reference images, so each shot's image_prompt must describe the action/camera/expression and say
"same character as the reference sheet, same location as the reference plate" instead of re-inventing them.
{FACE_RULE}
Protagonist preference: {opts.get('protagonist') or 'choose the funniest fitting one'}; setting: {opts.get('setting') or 'from the script'}.
LEGAL: everything must be original - no real celebrities, no copyrighted characters, no logos, no text in images.
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{
 "title_fa":"short Persian title",
 "character_sheet_prompt":"Nano Banana prompt for a reference sheet of the protagonist (front, 3/4, side; photorealistic head and face, ONLY eyes/eyebrows/mouth as flat 2D cartoon stickers, neutral expression) on plain light background - use it as the ingredient/reference image for every shot",
 "environments":[{{"id":"E1","name":"short English location name","sheet_prompt":"Nano Banana prompt for an ENVIRONMENT REFERENCE PLATE of this location: wide establishing view, EMPTY of characters, vertical 9:16, same palette/light/style as the shots, no text"}}],
 "consistency_fa":"Persian tips to keep the character consistent in Flow",
 "shots":[{{"n":1,"line":"exact script text for this shot","seconds":3,"env":"E1 (id of the environment this shot happens in, or empty)","uses_character":true,
   "purpose_fa":"Persian: why this shot / which beat",
   "shot_type":"...", "camera":"angle + lens mm + movement",
   "face_expression":"precise expression of the cartoon EYES, pupils, EYEBROWS and MOUTH only (the rest of the face stays photorealistic)",
   "image_prompt":"dense English Nano Banana prompt for the START FRAME, includes 'vertical 9:16', the protagonist description, scene, light, palette and the phrase '{FACE_SHORT}'",
   "video_prompt":"dense English Veo prompt: motion per second, camera move, sound design (ambience + sfx), no dialogue unless the line is spoken by the character",
   "caption":"ONE bold English word or empty",
   "sfx":["0-2 english sound searches"]}}],
 "edit_notes_fa":["3-5 Persian notes for After Effects / Premiere assembly"]}}"""
        return self.gemini([{'text': p}], temperature=0.6, models=self._q(opts))

    def script_review(self, script, rules, style, wc, secs, opts):
        p = f"""You are a ruthless YouTube Shorts script doctor for a deadpan history/nature facts channel (US/UK/CA/AU audience).
Channel style: <<<{style}>>>
THE 7 RULES of this channel:
{rules}
Measured: {wc} words, about {secs} seconds at 2.6 words/s (target 45-60 s, 180-240 words).
Also check: retention risk points, fact claims that need a source, words too hard for a global audience, and the July 2026
YouTube 'inauthentic content' policy (template content with no story arc is not monetizable).
SCRIPT:
<<<{script}>>>
Return ONLY JSON: {{"score":0-100,"verdict_fa":"2 Persian sentences",
 "rules":[{{"n":1,"name_fa":"Persian rule name","score":0-10,"issue_fa":"Persian: what is wrong or good, quote the words","fix":"English: exact rewrite suggestion"}}],
 "retention_risks_fa":["Persian: where viewers will swipe away and why"],
 "fact_checks":[{{"claim":"English claim","risk_fa":"Persian: why to verify"}}],
 "hook_options":["3 English hooks under 2 seconds (max 12 words), impossible 'you' framing"],
 "loop_options":["2 English last lines that loop back into the first line"],
 "top_fixes_fa":["3 most important Persian fixes"],
 "rewritten":"the full improved English script (keep facts, 180-240 words, apply all rules)"}}"""
        return self.gemini([{'text': p}], temperature=0.5, models=self._q(opts))

    def jokes(self, topic, rules, style, opts):
        p = f"""You write deadpan comedy for a faceless YouTube Shorts channel (history & nature facts, US/UK/CA/AU audience).
Channel style: <<<{style}>>>
Channel script rules: {rules}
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
            shape = ('"beats":[{"line":"exact sentence(s) for this beat","speaker":"narrator|lumo","caption":"ONE bold English word","visual":"English: what is on screen (realistic AI scene; real face with only cartoon eyes/brows/mouth)"}],')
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
 "notes_fa":"Persian: 2 short notes for the editor (rhythm, which beat is the punchline)"}}"""
        return self.gemini([{'text': p}], temperature=0.8, models=self.models_for(opts))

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
(one speaker + one emotion per chunk, base instructions per character + max 3 delta words, cut-off insult handling, pauses, takes, cfg,
numbers written as spoken words in "text"). Cover the WHOLE script in order, nothing added, nothing dropped (except converting numbers to words).
<<<VOXCPM2 REFERENCE
{vox_ref}
REFERENCE>>>
SCRIPT: {res.get('script', '')}
BEATS: {json.dumps(res.get('beats') or [], ensure_ascii=False)[:9000]}
CAMEOS: {json.dumps(res.get('lumo_cameos') or [], ensure_ascii=False)}
Return ONLY JSON: {{"vox":[{{"i":1,"speaker":"narrator|lumo","instruction":"(...)","text":"...","takes":1,"cfg":2.0,"pause_after_ms":200,"note":"optional edit note"}}],
 "voice_tips_fa":"Persian: 1-2 tips for recording/rendering this episode"}}"""
        return self.gemini([{'text': p}], temperature=0.3, models=self.models_for(opts))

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
(Pinicore style: realistic scene; the face stays photorealistic and ONLY the eyes, eyebrows and mouth are flat cartoon stickers; vertical 9:16, NO text in images).
{refs_note}
The shot prompt was: <<<{prompt}>>>
Then come {n} CANDIDATE image(s), in order (candidate 1 = first image after the references).
For each candidate judge 0-10:
- match: same character as the character sheet (species/shape/colours/face style) and same location as the environment plate
- prompt: shows the action, camera and expression the prompt asks for
- clean: no text/letters/watermarks, no extra limbs or melted faces, no logos or real celebrities, and the face/head is NOT cartoonized (only eyes/brows/mouth may be cartoon)
Return ONLY JSON: {{"cands":[{{"c":1,"match":0,"prompt":0,"clean":0,"issue_fa":"one short Persian sentence: the main problem, or empty"}}],
 "best":<candidate number>, "redo":true/false (true only if even the best one is unusable: match<5 or clean<5)}}"""

    def image_qc(self, prompt, refs, cands, opts=None):
        """refs: [(label, jpeg bytes)], cands: [jpeg bytes] -> Gemini vision verdict"""
        note = []
        parts = []
        for lab, b in refs:
            note.append('character sheet' if lab == '00' else f'environment plate {lab}')
        refs_note = (f'First come {len(refs)} REFERENCE image(s): ' + ', '.join(note) + '.') if refs else 'There are no reference images; judge prompt and clean only (match = prompt).'
        parts.append({'text': self.IMG_QC_PROMPT.format(refs_note=refs_note, prompt=prompt[:1500], n=len(cands))})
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
