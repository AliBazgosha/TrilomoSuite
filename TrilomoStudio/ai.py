"""Trilomo Studio - AI helper (phase 6)

Uses the built-in core's Gemini client (core/websearch.Web, same process) so the key chain, the daily-quota memory, the
model router (settings › models: a chain + daily cap per task) and the NVIDIA fallback are shared by every part of Trilomo.
If the core can't be imported, a small fallback client with the same keys is used.
Never installs a global proxy opener (that would also send Trilomo's local 127.0.0.1 calls through the proxy).
"""
import os, sys, json, re, time, types, importlib.util, urllib.request, urllib.error, threading

X = {}
_web = {'mod': None, 'obj': None, 'dir': None, 'mt': 0}
_lock = threading.Lock()
LAST = {'model': '', 'at': 0, 'err': ''}


def init(mv_dir, mv_cfg, log):
    X.update(mv_dir=mv_dir, mv_cfg=mv_cfg, log=log)


def _nr():
    """core/netroute.py: the shared road to Google (settings proxy -> system proxy -> direct -> local VPN ports, retry)"""
    m = sys.modules.get('netroute')
    if m is None:
        code = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core')
        if code not in sys.path:
            sys.path.append(code)
        import netroute as m
    return m


class _Op:
    def __init__(self, cfg):
        self.px = (cfg.get('proxy') or '').strip()

    def open(self, req, timeout=60):
        if 'googleapis.com' in req.full_url:
            return _nr().open(req, timeout=timeout, cfg_px=self.px)
        h = urllib.request.ProxyHandler({'http': self.px, 'https': self.px} if self.px else None)
        return urllib.request.build_opener(h).open(req, timeout=timeout)


def _opener(cfg):
    return _Op(cfg)


def _post_with(cfg):
    op = _opener(cfg)

    def post(self, url, body, headers=None, timeout=60):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST',
                                     headers={'User-Agent': 'TrilomoStudio', 'Content-Type': 'application/json', **(headers or {})})
        with op.open(req, timeout=timeout) as r:
            return json.loads(r.read())
    return post


def _mv_web():
    """the built-in core's own Gemini client (same process): one key chain, one quota memory, one model router"""
    m = sys.modules.get('engine')
    if m is not None and getattr(m, 'WEB', None) is not None:
        return m.WEB
    d = X['mv_dir']() if X.get('mv_dir') else ''
    code = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core')
    if not os.path.isfile(os.path.join(code, 'websearch.py')):
        return None
    cfg = X['mv_cfg']() or {}
    with _lock:
        if _web['mod'] is None:
            if code not in sys.path:
                sys.path.append(code)
            import importlib
            _web['mod'] = importlib.import_module('websearch')
        data = os.path.join(d, 'data') if d else os.path.join(code, '..', 'TrilomoData', 'core', 'data')
        os.makedirs(data, exist_ok=True)
        w = _web['mod'].Web(cfg, data)
        w._post = types.MethodType(_post_with(cfg), w)
        return w


def keys_count():
    cfg = X['mv_cfg']() or {}
    ks = [(cfg.get('keys') or {}).get('gemini', '')] + list(cfg.get('gemini_extra') or [])
    return len([k for k in dict.fromkeys(str(x).strip() for x in ks) if k])


def has_ai():
    cfg = X['mv_cfg']() or {}
    engine = sys.modules.get('engine')
    gap = getattr(engine, 'GAP', None)
    configured_gap = cfg.get('gap_on', True) and (cfg.get('gap_routes') or {}).get('director', 'gpt-6.2-astra')
    return bool((gap and gap.model_for('director')) or configured_gap) or keys_count() > 0 or bool(((cfg.get('keys') or {}).get('nvidia') or '').strip())


def _strip(txt):
    txt = (txt or '').strip()
    txt = re.sub(r'^```(?:json)?\s*|\s*```$', '', txt)
    a, b = txt.find('{'), txt.rfind('}')
    return txt[a:b + 1] if a >= 0 and b > a else txt


def _builtin(parts, json_mode, temperature, models):
    cfg = X['mv_cfg']() or {}
    ks = [(cfg.get('keys') or {}).get('gemini', '')] + list(cfg.get('gemini_extra') or [])
    keys = [k for k in dict.fromkeys(str(x).strip() for x in ks) if k]
    if not keys:
        raise RuntimeError('NO_GEMINI_KEY')
    op = _opener(cfg)
    last = 'GEMINI_FAILED'
    for m in models:
        for k in keys:
            body = {'contents': [{'role': 'user', 'parts': parts}],
                    'generationConfig': {'temperature': temperature, **({'responseMimeType': 'application/json'} if json_mode else {})}}
            req = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent' % m,
                                         data=json.dumps(body).encode(), method='POST',
                                         headers={'Content-Type': 'application/json', 'x-goog-api-key': k})
            try:
                with op.open(req, timeout=120) as r:
                    j = json.loads(r.read())
                txt = ''.join(p.get('text', '') for p in j['candidates'][0]['content']['parts'])
                LAST.update(model=m)
                return json.loads(_strip(txt)) if json_mode else txt
            except urllib.error.HTTPError as e:
                msg = e.read().decode('utf-8', 'ignore')[:300]
                if 'location is not supported' in msg.lower():
                    raise RuntimeError('GEMINI_LOCATION')
                last = 'GEMINI_QUOTA' if e.code == 429 else '%s: HTTP %d' % (m, e.code)
                if e.code == 404:
                    break
            except Exception as e:
                if str(e) == 'GEMINI_NET':
                    raise RuntimeError('GEMINI_NET')
                last = '%s: %s' % (m, e)
    raise RuntimeError(last)


def ask(prompt, json_mode=True, temperature=0.5, tier='quality', images=None, task='director'):
    """-> parsed JSON (json_mode) or text. images: list of (mime, base64) - sent to Gemini only (NVIDIA gets text).
    task = the row of settings › models that decides the model chain / daily cap (director, qa, image_qc, ...)."""
    parts = [{'text': prompt}] + [{'inline_data': {'mime_type': m, 'data': b}} for m, b in (images or [])]
    cfg = X['mv_cfg']() or {}
    base = list(cfg.get('gemini_models') or ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.8-flash'])
    models = (['gemini-3.8-flash'] + [m for m in base if m != 'gemini-3.8-flash']) if tier == 'quality' else base
    t0 = time.time()
    try:
        w = None
        try:
            w = _mv_web()
        except Exception as e:
            X['log']('ai: core client not loaded', repr(e))
        if w is not None:
            if getattr(w, 'gap', None) is None and cfg.get('gap_on', True):
                import gapgpt
                route = (cfg.get('gap_routes') or {}).get(task, gapgpt.DEFAULT_ROUTES.get(task, ''))
                if route:
                    raise RuntimeError('GAPGPT_CORE_UNAVAILABLE: configured GapGPT router is not running')
            ws = sys.modules.get(type(w).__module__)
            with ws.task_scope(task):
                res = w.gemini(parts, json_mode, temperature, models)
            LAST.update(model=(getattr(w, 'last_used', None) or {}).get('model', ''), at=time.time(), err='')
        else:
            if cfg.get('gap_on', True) and task in ('director', 'script', 'storyboard', 'factcheck', 'ideas'):
                raise RuntimeError('GAPGPT_CORE_UNAVAILABLE: configured GapGPT router is not running')
            res = _builtin(parts, json_mode, temperature, models)
            LAST.update(at=time.time(), err='')
        X['log']('ai: ok', LAST['model'], '%.1fs' % (time.time() - t0))
        return res
    except RuntimeError as e:
        LAST.update(err=str(e), at=time.time())
        X['log']('ai: failed', str(e)[:200])
        raise


ERR_FA = {'NO_GEMINI_KEY': 'کلید Gemini تنظیم نشده (تنظیمات › کلیدها و مدل‌ها)', 'PAID_MODEL_BLOCKED': 'مدل این کار پولی است و «فقط رایگان» روشن است (تنظیمات › مدل‌ها)',
          'GEMINI_QUOTA': 'سهمیه‌ی امروز Gemini تمام شد؛ نسخه‌ی آفلاین استفاده شد',
          'GEMINI_BAD_KEY': 'کلید Gemini نامعتبر است',
          'GEMINI_LOCATION': 'Gemini از این منطقه جواب نمی‌دهد؛ پراکسی را در تنظیمات › کلیدها بگذار'}
NET_RX = re.compile(r'GEMINI_NET|UNEXPECTED_EOF|EOF occurred in violation|urlopen error|timed out|Connection (reset|aborted|refused)|'
                    r'RemoteDisconnected|getaddrinfo failed|Network is unreachable|WinError 100(5[34]|60)', re.I)


def net_fa():
    return _nr().MSG_FA


def err_fa(e):
    s = str(e)
    if NET_RX.search(s):                    # a broken road to Google, not a model problem
        try:
            return net_fa()
        except Exception:
            return 'اتصال به گوگل قطع شد؛ VPN یا Proxy را چک کن'
    for k, v in ERR_FA.items():
        if k in s:
            return v
    return 'هوش مصنوعی جواب نداد (%s)' % s[:120]
