"""Trilomo 1.3.7 - the robot Chrome for GapGPT (fallback of gapgpt.py). Own Chrome profile (data/gap_chrome),
own debugging port (9334), no proxy (GapGPT is Iranian and goes direct). Normally the window sits off-screen.

    login()        visible window once: you log in with your phone number + SMS code. The robot reads the session token
                   and, while the window is open, learns the exact id of every model you send a «سلام» with.
    learn_done()   deletes those test chats and closes the window
    renew_tokens() hidden: opens gapgpt.ir in the robot profile and reads a fresh token (when the saved one expired)
    run(...)       hidden: sends one message from inside a real gapgpt.ir tab ('page'), or by typing it into the page ('ui')

Nothing here touches your normal Chrome, its profile or its history.
"""
import os, json, time, threading, asyncio, subprocess, urllib.request, urllib.parse, shutil, re, uuid

import gapgpt as GM
from gapgpt import classify_jwts, is_banned

COMPOSER_TEXT_JS = """el => {
    if (el.matches('textarea, input')) return {text: el.value};
    const children = Array.from(el.childNodes);
    const isText = node => node.nodeType === Node.TEXT_NODE;
    if (children.every(isText)) return {text: el.textContent};
    const head = children[0];
    const lines = children.slice(isText(head) ? 1 : 0);
    if (lines.every(line => line.nodeName === 'DIV' &&
        (Array.from(line.childNodes).every(isText) ||
         (line.childNodes.length === 1 && line.firstChild.nodeName === 'BR')))) {
        const text = (isText(head) ? [head.textContent] : []).concat(lines.map(line => line.textContent));
        return {text: text.join('\\n'), rendered: el.innerText};
    }
    return {text: el.innerText};
}"""
UPLOAD_BUSY_SEL = '[aria-busy="true"], [role="progressbar"], progress, .q-spinner'
MODEL_LABEL_JS = """el => {
    const holder = el.closest('.q-field') || el;
    const named = holder.querySelector('.q-field__native');
    return (el.getAttribute('aria-label') || (named || holder).innerText || el.value || '').trim();
}"""


def _wire_value(value):
    return value.strip().casefold() if isinstance(value, str) else ''


def _ui_label(value):
    return ' '.join(str(value or '').replace('\u200c', ' ').casefold().split())


def _wire_effort(*sources):
    return next((value for source in sources if isinstance(source, dict)
                 for key, raw in source.items() if 'effort' in key.lower()
                 if (value := _wire_value(raw))), '')


def _catalog_mode(bot, value):
    label = _wire_value(value)
    if label:
        for model in GM.MODELS:
            if _wire_value(model['bot']) == bot and label in {
                    _wire_value(model[key]) for key in ('id', 'name', 'mode')}:
                return _wire_value(model['mode'])
    return None


def _same_draft(actual, expected):
    if not isinstance(actual, str):
        return False
    actual, expected = actual.replace('\r\n', '\n'), expected.replace('\r\n', '\n')
    if actual == expected:
        return True
    if len(actual) != len(expected) + 1:
        return False
    if actual == '\n' + expected or actual == expected + '\n':
        return True
    return any(actual == expected[:index] + '\n' + expected[index:]
               for index in (match.start() for match in re.finditer(r'\n+', expected)))


def _rendered_draft(actual, expected):
    if not isinstance(actual, str):
        return None
    current, original = (re.split(r'(\n+)', value.replace('\r\n', '\n')) for value in (actual, expected))
    if (current[::2] == original[::2]
            and all(len(before) <= len(after) <= 2 * len(before) - 1
                    for after, before in zip(current[1::2], original[1::2]))):
        return actual
    return None


class _UploadBatch:
    def __init__(self, page):
        self.pending = {}
        self.completed = 0
        self.failed = False
        self.listeners = {'request': self._request, 'response': self._response,
                          'requestfinished': self._finished, 'requestfailed': self._failed}
        for event, callback in self.listeners.items():
            page.on(event, callback)

    def close(self, page):
        for event, callback in self.listeners.items():
            page.remove_listener(event, callback)

    def _request(self, request):
        if request.method not in ('POST', 'PUT', 'PATCH'):
            return
        path = urllib.parse.urlsplit(request.url).path.lower()
        mime = request.headers.get('content-type', '').lower()
        if (mime.startswith(('multipart/form-data', 'application/octet-stream'))
                or re.search(r'(?:^|[/_-])(?:uploads?|files?|attachments?|media)(?:$|[/_.-])', path)
                or (request.method == 'PUT' and request.resource_type in ('fetch', 'xhr'))):
            self.pending[request] = 0

    def _response(self, response):
        if response.request in self.pending:
            self.pending[response.request] = response.status

    def _finished(self, request):
        status = self.pending.pop(request, None)
        if status is not None:
            if 200 <= status < 300:
                self.completed += 1
            elif not 300 <= status < 400:
                self.failed = True

    def _failed(self, request):
        if self.pending.pop(request, None) is not None:
            self.failed = True

    @property
    def ready(self):
        return bool(self.completed and not self.pending and not self.failed)

PAGE_SEND_JS = """([qid, payload, url]) => {
  const q = window[qid] = [];
  try {
    const ws = new WebSocket(url);
    window[qid + '_ws'] = ws;
    ws.onopen = () => ws.send(JSON.stringify(payload));
    ws.onmessage = e => q.push(typeof e.data === 'string' ? e.data : '');
    ws.onclose = e => q.push('__closed__');
    ws.onerror = () => q.push('__closed__');
  } catch (e) { q.push('__closed__'); }
  return true;
}"""
PAGE_POLL_JS = "(qid) => (window[qid] || []).splice(0)"
PAGE_CLOSE_JS = "(qid) => { try { window[qid + '_ws'] && window[qid + '_ws'].close(); } catch (e) {} delete window[qid]; delete window[qid + '_ws']; return true; }"
STORAGE_JS = """() => { const o = [];
  try { for (let i = 0; i < localStorage.length; i++) o.push(localStorage.getItem(localStorage.key(i))); } catch (e) {}
  try { for (let i = 0; i < sessionStorage.length; i++) o.push(sessionStorage.getItem(sessionStorage.key(i))); } catch (e) {}
  try { o.push(document.cookie); } catch (e) {}
  return o; }"""
DEV_JS = "() => ({ua: navigator.userAgent, langs: navigator.languages || []})"
FETCH_JS = """async ([m, u, b, h, ms]) => {
  const o = {method: m, headers: {...h}, credentials: 'include'};
  if (b !== null && b !== undefined) { o.body = JSON.stringify(b); o.headers['Content-Type'] = 'application/json'; }
  const c = new AbortController(); const t = setTimeout(() => c.abort(), ms); o.signal = c.signal;
  try { const r = await fetch(u, o); return [r.status, await r.text()]; } finally { clearTimeout(t); } }"""


def accept_language(langs):
    out = []
    for i, l in enumerate([x for x in langs if x][:6]):
        out.append(l if i == 0 else '%s;q=%.1f' % (l, max(0.1, 1 - i * 0.1)))
    return ','.join(out)


def main_chrome_dirs():
    """1.5.4: the 'User Data' folders of your own (main) Chrome on this computer, most likely first"""
    env = os.environ.get
    c = []
    if env('TRILOMO_MAIN_CHROME'):
        c.append(env('TRILOMO_MAIN_CHROME'))
    if os.name == 'nt':
        for base in (env('LOCALAPPDATA'), ):
            if base:
                c += [os.path.join(base, 'Google', 'Chrome', 'User Data'), os.path.join(base, 'Google', 'Chrome Beta', 'User Data'),
                      os.path.join(base, 'Chromium', 'User Data')]
    else:
        h = os.path.expanduser('~')
        c += [os.path.join(h, '.config', 'google-chrome'), os.path.join(h, '.config', 'chromium'),
              os.path.join(h, 'Library', 'Application Support', 'Google', 'Chrome')]
    return [d for d in c if d and os.path.isfile(os.path.join(d, 'Local State'))]


SITE_KEYS = ('gapgpt',)                   # what marks a profile as the one you use GapGPT in


def _has_site(prof):
    """does this Chrome profile hold gapgpt.ir data (local storage / IndexedDB / cookies)?"""
    for sub in ('Local Storage', 'IndexedDB', 'Session Storage'):
        d = os.path.join(prof, sub)
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            if any(k in x.lower() for x in dirs + files for k in SITE_KEYS):
                return True
            for f in files:
                if f.endswith(('.log', '.ldb')):
                    try:
                        with open(os.path.join(root, f), 'rb') as fh:
                            if b'gapgpt.ir' in fh.read(8 << 20):
                                return True
                    except OSError:
                        pass
    return False


def main_profile(user_data):
    """-> the profile folder of your main Chrome to copy: the one with gapgpt.ir data, else the last used one"""
    try:
        ls = json.load(open(os.path.join(user_data, 'Local State'), encoding='utf-8'))
    except Exception:
        ls = {}
    last = ((ls.get('profile') or {}).get('last_used') or 'Default')
    names = [last] + [n for n in sorted(((ls.get('profile') or {}).get('info_cache') or {}).keys()) if n != last]
    names += [n for n in ('Default',) if n not in names]
    names = [n for n in names if os.path.isdir(os.path.join(user_data, n))]
    for n in names:
        if _has_site(os.path.join(user_data, n)):
            return n
    return names[0] if names else ''


# what is copied from the main profile: only the site data GapGPT needs (no history, passwords, bookmarks or extensions)
COPY_ITEMS = ('Local Storage', 'Session Storage', 'IndexedDB', os.path.join('Network', 'Cookies'), 'Cookies')
SKIP_FILES = ('LOCK', 'lockfile', 'SingletonLock', 'SingletonCookie', 'SingletonSocket')


def _small(v):
    return isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 200)


class GapWeb:
    def __init__(self, gap, cfg, data_dir, log=print):
        self.gap, self.cfg, self.logp = gap, cfg, log
        self.profile = os.path.join(data_dir, 'gap_chrome')
        self.flag_p = os.path.join(data_dir, 'gap_chrome_ok.json')
        self.main_p = os.path.join(data_dir, 'gap_main_chrome.json')     # 1.5.4: when the robot was last copied from your main Chrome
        # 1.5.12: when True (default), the robot Chrome uses YOUR REAL Chrome profile (the taskbar one)
        # instead of a separate robot profile. Same login, no re-login loop, no "different email".
        # UI-only operation must use the user's actual Chrome, never a blank robot profile.
        self.real_chrome = bool(cfg.get('gap_real_chrome', True) or cfg.get('gap_ui_only', False))
        self.st = {'status': 'idle', 'msg_fa': '', 'learned': [], 'visible': False}
        self._loop = None
        self._thr = None
        self._pw = self._br = None
        self._learn_chats = []
        self._watch = None
        self._sinks = {}                  # rid -> Collector (ui transport)
        self._reply_tabs = {}
        self._reply_by_page = {}
        self._rid_chat = {}
        self._lk = threading.Lock()
        self._hooked = set()
        self._ui_lk = None
        self._connect_lock = None
        self._last_use = 0.0
        self._reaper = None
        self._dev = {}                    # 1.3.10: what the robot Chrome sends (User-Agent, headers, cookies, channel, msg version)
        self._dev_hit = 0.0
        self._own_rids = set()
        self._img_chats = set()           # 1.4.5: chats of the 🟣 image robot (same Chrome): never fed to a writing task

    # ---------------------------------------------------------- basics
    def log(self, m):
        try:
            self.logp('[GapGPT-Chrome] ' + m)
        except Exception:
            pass

    @property
    def port(self):
        return int(self.cfg.get('gap_cdp_port') or 9334)

    def has_profile(self):
        if self.real_chrome:
            return bool(self._br and self._br.is_connected() and self.st.get('status') == 'ready')
        return os.path.exists(self.flag_p)

    def _main_endpoint(self):
        candidates = set()
        for user_data in main_chrome_dirs():
            try:
                with open(os.path.join(user_data, 'DevToolsActivePort'), encoding='ascii') as file:
                    port, route = file.read(256).splitlines()[:2]
                if port.isascii() and port.isdigit() and 0 < int(port) < 65536 and re.fullmatch(r'/devtools/browser(?:/[a-zA-Z0-9-]+)?', route):
                    candidates.add(f'ws://127.0.0.1:{int(port)}{route}')
            except (OSError, ValueError):
                continue
        if len(candidates) > 1:
            raise GM.GapError('GAP_CHROME_MULTIPLE')
        if not candidates:
            raise GM.GapError('GAP_CHROME_PERMISSION')
        return candidates.pop()

    def require_main_endpoint(self):
        if not self.alive():
            self._main_endpoint()

    def _mark(self, ok):
        # 1.5.12: with real_chrome there is no robot profile to mark; the login lives in the
        # user's real Chrome. We keep a small marker only for the non-real-chrome path.
        if self.real_chrome:
            return
        if ok:
            json.dump({'t': time.time()}, open(self.flag_p, 'w'))
        else:
            try:
                os.remove(self.flag_p)
            except OSError:
                pass

    def chrome_path(self):
        p = self.cfg.get('gap_chrome') or self.cfg.get('flow_chrome') or ''
        if p and os.path.exists(p):
            return p
        try:
            from flowbot import chrome_candidates
            c = chrome_candidates()
        except Exception:
            c = [shutil.which(n) for n in ('google-chrome', 'chromium', 'chrome', 'msedge')]
        return next((x for x in c if x and os.path.exists(x)), '')

    def playwright_ok(self):
        import importlib.util
        try:
            return importlib.util.find_spec('playwright') is not None
        except Exception:
            return False

    def state(self):
        return {**self.st, 'available': bool(self.chrome_path()) and self.playwright_ok(), 'logged': self.has_profile(),
                'alive': self.alive(), 'chrome': self.chrome_path(), 'real_chrome': self.real_chrome}

    def _set(self, status, msg_fa=''):
        self.st.update(status=status, msg_fa=msg_fa)
        self.log('%s %s' % (status, msg_fa))

    def alive(self):
        if self.real_chrome:
            return bool(self._br and self._br.is_connected())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/json/version' % self.port, timeout=1.2) as r:
                return 'webSocketDebuggerUrl' in r.read().decode('utf-8', 'ignore')
        except Exception:
            return False

    def _launch(self, visible):
        if self.real_chrome:
            self.require_main_endpoint()
            return True
        else:
            if self.alive():
                if visible == self.st.get('visible'):
                    return True
                self._close_chrome()
        exe = self.chrome_path()
        if not exe:
            raise RuntimeError('CHROME_NOT_FOUND')
        os.makedirs(self.profile, exist_ok=True)
        args = [exe, '--remote-debugging-port=%d' % self.port, '--remote-debugging-address=127.0.0.1',
                '--user-data-dir=' + self.profile, '--no-first-run', '--no-default-browser-check', '--disable-features=Translate']
        if self.cfg.get('gap_route', 'direct') != 'system':
            args.append('--no-proxy-server')
        args[1:1] = list(self.cfg.get('gap_chrome_args') or [])
        if not visible:
            args += ['--window-position=-32000,-32000', '--window-size=1200,900']
        args.append(GM.BASE + '/')
        kw = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
        if os.name == 'nt':
            kw['creationflags'] = 0x00000008 | 0x00000200
        subprocess.Popen(args, **kw)
        for _ in range(60):
            if self.alive():
                self.st['visible'] = visible
                return True
            time.sleep(0.5)
        raise RuntimeError('CHROME_NO_DEBUG_PORT')

    # ---------------------------------------------------------- the asyncio worker that owns Playwright
    def _ensure_loop(self):
        with self._lk:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thr = threading.Thread(target=self._loop.run_forever, daemon=True, name='gapweb')
                self._thr.start()

    def _call(self, coro, timeout=120):
        self._ensure_loop()
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    async def _ctx(self):
        if self.real_chrome:
            if self._connect_lock is None:
                self._connect_lock = asyncio.Lock()
            async with self._connect_lock:
                if not self.alive():
                    from playwright.async_api import async_playwright
                    if self._pw is None:
                        self._pw = await async_playwright().start()
                    endpoint = self._main_endpoint()
                    try:
                        self._br = await self._pw.chromium.connect_over_cdp(endpoint, timeout=40_000, no_defaults=True)
                    except Exception:
                        raise GM.GapError('GAP_CHROME_PERMISSION') from None
                if not self._br.contexts:
                    raise GM.GapError('GAP_CHROME_PERMISSION')
                return self._br.contexts[0]
        from playwright.async_api import async_playwright
        if self._pw is None:
            self._pw = await async_playwright().start()
        if self._br is None or not self._br.is_connected():
            self._br = await self._pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % self.port)
            self._hooked = set()
            from flowbot import chrome_downloads_normal                 # 1.3.16: your own downloads keep their names
            await chrome_downloads_normal(self._br)
        ctx = self._br.contexts[0] if self._br.contexts else await self._br.new_context()
        if id(ctx) not in self._hooked:
            self._hooked.add(id(ctx))
            ctx.on('page', self._hook_page)
            ctx.on('request', self._on_req)
            for p in ctx.pages:
                self._hook_page(p)
        return ctx

    async def _background_page(self, ctx):
        marker = 'about:blank#trilomo-' + uuid.uuid4().hex
        session = None
        target = None
        claimed = False
        try:
            session = await self._br.new_browser_cdp_session()
            target = (await session.send('Target.createTarget', {'url': marker, 'background': True}))['targetId']
            until = time.monotonic() + 5
            while time.monotonic() < until:
                for page in ctx.pages:
                    if not page.is_closed() and page.url == marker:
                        claimed = True
                        return page
                await asyncio.sleep(0.05)
        except Exception:
            pass
        finally:
            if session is not None:
                if target and not claimed:
                    try:
                        await session.send('Target.closeTarget', {'targetId': target})
                    except Exception:
                        pass
                try:
                    await session.detach()
                except Exception:
                    pass
        raise GM.GapError('GAP_CHROME_BACKGROUND', 'could not open a background tab; message was not sent')

    async def _gap_page(self, ctx, fresh=False, background=False):
        if not fresh:
            for p in ctx.pages:
                if p.url.startswith(GM.BASE):
                    return p
        p = await self._background_page(ctx) if background else await ctx.new_page()
        try:
            if self.real_chrome:
                self._hook_page(p)
            await p.goto(GM.BASE + '/', wait_until='domcontentloaded', timeout=45000)
        except Exception:
            await p.close()
            raise
        return p

    async def _tokens(self, page):
        vals = []
        try:
            vals = await page.evaluate(STORAGE_JS)
        except Exception:
            pass
        try:
            vals += [c.get('value', '') for c in await page.context.cookies(GM.BASE)]
        except Exception:
            pass
        return classify_jwts(vals)

    # ---------------------------------------------------------- frames of the real site (learning + 'ui' transport)
    def _hook_page(self, page):
        page.on('websocket', lambda ws: self._hook_ws(ws, page))

    # ---------------------------------------------------------- device identity (what this Chrome sends)
    def _on_req(self, req):
        try:
            u = urllib.parse.urlparse(req.url or '')
            if u.netloc != urllib.parse.urlparse(GM.BASE).netloc or '/api/' not in u.path:
                return
            asyncio.ensure_future(self._grab_req(req))
        except Exception:
            pass

    async def _grab_req(self, req):
        try:
            h = await req.all_headers()
        except Exception:
            return
        auth = h.get('authorization') or ''
        if not auth:
            return
        keep = {k: v for k, v in h.items() if not k.startswith(':') and k.lower() not in GM.DROP_H}
        self._dev['headers'] = keep
        if ' ' in auth:
            self._dev['auth_scheme'] = auth.split(' ', 1)[0]
        if keep.get('user-agent'):
            self._dev['ua'] = keep['user-agent']
        if keep.get('accept-language'):
            self._dev['lang'] = keep['accept-language']
        self._dev_hit = time.time()

    async def _page_dev(self, page):
        try:
            info = await page.evaluate(DEV_JS)
            if not (self._dev.get('headers') or {}).get('user-agent'):
                self._dev['ua'] = info.get('ua') or self._dev.get('ua', '')
            if not self._dev.get('lang') and info.get('langs'):
                self._dev['lang'] = accept_language(info['langs'])
        except Exception:
            pass
        try:
            cks = await page.context.cookies(GM.BASE)
            if cks:
                self._dev['cookie'] = '; '.join('%s=%s' % (c['name'], c['value']) for c in cks if c.get('name'))
        except Exception:
            pass

    def _save_dev(self):
        try:
            if self._dev:
                self.gap.save_device(dict(self._dev))
        except Exception as e:
            self.log('device save failed: %s' % e)

    def sync_device(self):
        """open the site in the robot Chrome (hidden), let it make its own API calls and copy what it sends"""
        if not self.has_profile() or not self.playwright_ok():
            return None
        self._launch(self.st.get('visible', False) and self.alive())
        self._touch()

        async def go():
            ctx = await self._ctx()
            t0 = time.time()
            p = await self._gap_page(ctx)
            if not (self.st.get('visible') and self.st.get('status') in ('need_login', 'learning')):   # never reload under the user's hands
                try:
                    await p.reload(wait_until='domcontentloaded', timeout=45000)
                except Exception:
                    pass
            for _ in range(24):                    # up to ~12 s for the site's own API calls (they carry its headers)
                if self._dev_hit > t0:
                    break
                await asyncio.sleep(0.5)
            await asyncio.sleep(0.3)
            await self._page_dev(p)
        self._call(go(), 80)
        self._save_dev()
        return self.gap.device()

    def fetch(self, method, url, body, headers, timeout=20):
        """one API call made by the robot Chrome itself -> (status, text)"""
        self._launch(self.st.get('visible', False) and self.alive())
        self._touch()

        async def go():
            ctx = await self._ctx()
            p = await self._gap_page(ctx)
            return await p.evaluate(FETCH_JS, [method, url, body, headers, int(timeout * 1000)])
        st, txt = self._call(go(), timeout + 60)
        return int(st), txt

    def _hook_ws(self, ws, page=None):
        hostname = urllib.parse.urlsplit(ws.url or '').hostname or ''
        if hostname != 'gapgpt.ir' and not hostname.endswith('.gapgpt.ir'):
            return
        if self.real_chrome:
            ws.on('framesent', lambda payload: self._on_sent(payload, page, ws))
            ws.on('framereceived', lambda payload: self._on_recv(payload, page, ws))
            return
        if ws.url and 'eyJ' not in ws.url:
            self._dev['ws_url'] = ws.url
        ws.on('framesent', lambda payload: self._on_sent(payload, page, ws))
        ws.on('framereceived', lambda payload: self._on_recv(payload, page, ws))

    def _on_sent(self, payload, page=None, ws=None):
        try:
            j = json.loads(payload if isinstance(payload, str) else payload.decode('utf-8', 'ignore'))
        except Exception:
            return
        if j.get('event') != 'new_message':
            return
        data = j.get('data') or {}
        a = data.get('action') or {}
        sink = self._sinks.get(page)
        pending = self._reply_by_page.get(page)
        if pending:
            pending['owned'] = False
        if sink and sink.get('rid'):
            sink['owned'] = False
        if (sink and sink.get('sending') and not sink['rid']
                and (_same_draft(a.get('text'), sink['text'])
                     or (sink.get('rendered_text') is not None and a.get('text') == sink['rendered_text']))):
            sink['rid'], sink['ws'] = j.get('rid'), ws
            sink['owned'] = bool(sink['rid']) and not (sink.get('other_send') or a.get('chat_token') or data.get('chat_token') or data.get('message_token'))
            expected = sink['action']
            actual_extra = a.get('mode_extra') or {}
            expected_extra = expected.get('mode_extra') or {}
            expected_effort = _wire_effort(expected_extra, expected)
            actual_effort = _wire_effort(actual_extra, a)
            bot = _wire_value(expected.get('bot_name'))
            mode = _wire_value(expected.get('mode'))
            outgoing_modes = {_catalog_mode(bot, value) for value in (
                actual_extra.get('model_mode'), actual_extra.get('model_routing_preference'), a.get('mode'))}
            outgoing_modes.discard(None)
            mismatches = []
            if _wire_value(a.get('bot_name')) != bot:
                mismatches.append('model')
            if outgoing_modes - {mode}:
                mismatches.append('mode')
            if expected_effort and expected_effort != actual_effort and not sink['coll'].ui_effort_unavailable:
                mismatches.append('effort')
            if mismatches:
                sink['coll'].ui_route_unverified = True
            else:
                variant = bool(mode) or any(_wire_value(model['bot']) == bot and model['mode'] for model in GM.MODELS)
                if variant:
                    sink['coll'].ui_route = (bot, mode, mode in outgoing_modes)
            if sink['attachments']:
                files = a.get('file_tokens')
                if not isinstance(files, list) or len(files) != sink['attachments'] or not all(files):
                    sink['coll'].ui_validation = ('GAP_ATTACHMENTS_UNCONFIRMED', '')
        elif sink:
            sink['other_send'] = True
        if self.real_chrome:
            return
        if j.get('rid') not in self._own_rids:       # a message the site itself sent: copy its version / client fields
            try:                                        # 1.3.11: + the effort level the site sent with this model
                for src in (a.get('mode_extra') or {}, a):
                    if not isinstance(src, dict):
                        continue
                    k = next((k for k, v in src.items() if 'effort' in str(k).lower() and isinstance(v, str) and v), None)
                    if k and a.get('bot_name') and not is_banned(a.get('bot_name'), a.get('mode')):
                        self.gap.learn_effort(a.get('bot_name'), a.get('mode') or '', src[k], k)
                        break
            except Exception:
                pass
            try:
                self._dev['frame'] = {k: v for k, v in j.items() if k not in ('event', 'rid', 'data', 'token') and _small(v) and GM.DEV_KEY.search(k)}
                self._dev['data_extra'] = {k: v for k, v in (j.get('data') or {}).items() if k not in GM.KNOWN_DATA and _small(v) and GM.DEV_KEY.search(k)}
                if a.get('version') is not None:
                    self._dev['action'] = {'version': a.get('version')}
                self._save_dev()
            except Exception:
                pass
        if j.get('token'):
            try:
                self.gap.save_tokens(j['token'], '', 'chrome')
                self._mark(True)
            except Exception:
                pass
        if self.st.get('status') in ('need_login', 'learning') and a.get('bot_name'):
            if is_banned(a.get('bot_name'), a.get('mode')):
                return
            mid = self.gap.learn(a.get('bot_name'), a.get('mode') or '')
            if mid and mid not in self.st['learned']:
                self.st['learned'].append(mid)
            self._rid_chat[j.get('rid')] = 'learn'
        elif self._sinks:
            self._rid_chat[j.get('rid')] = 'ui'

    def _on_recv(self, payload, page=None, ws=None):
        try:
            j = json.loads(payload if isinstance(payload, str) else payload.decode('utf-8', 'ignore'))
        except Exception:
            return
        d = j.get('data') or {}
        if self._img_chats:
            try:
                from gapimg import frame_chat
                if frame_chat(j) in self._img_chats:
                    return
            except Exception:
                pass
        if j.get('event') == 'ack_new_message' and self.st.get('status') in ('need_login', 'learning'):
            ch = (d.get('chat') or {}).get('token') or d.get('chat_token')
            if ch and ch not in self._learn_chats:
                self._learn_chats.append(ch)
        sink = self._sinks.get(page)
        if not sink or sink['ws'] is not ws or not sink['rid']:
            return
        if j.get('rid') and j['rid'] != sink['rid']:
            return
        sink['coll'].feed(j)

    # ---------------------------------------------------------- login + model learning (visible window)
    async def _wait_main_login(self, page):
        try:
            await page.get_by_text('حساب کاربری', exact=True).first.wait_for(state='attached', timeout=12_000)
        except Exception:
            raise GM.GapAuth('GAP_LOGIN') from None

    async def _check_main_login(self):
        context = await self._ctx()
        page = await self._gap_page(context, fresh=True)
        try:
            await self._wait_main_login(page)
        finally:
            await page.close()
        self._set('ready', 'Trilomo به حساب GapGPT در Chrome اصلی متصل شد.')

    def login(self):
        if not self.playwright_ok():
            return {'ok': False, 'err': 'NO_PLAYWRIGHT', 'msg_fa': 'Playwright نصب نیست (همان که ربات تصویر لازم دارد).'}
        if self.real_chrome:
            try:
                self._call(self._check_main_login(), 105)
            except GM.GapError as error:
                self._set('error', GM.GapGPT.err_fa(error))
                return {'ok': False, 'err': error.code, 'msg_fa': self.st['msg_fa']}
            self.gap.reset_network_pause()
            return {'ok': True, **self.state()}
        try:
            self._launch(True)
        except RuntimeError as e:
            message = ('Chrome اصلی باز است، اما اتصال کنترلی لازم برای Trilomo در دسترس نیست. اتصال این برنامه به Chrome واردشده هنوز برقرار نشده است.'
                       if str(e) == 'MAIN_CHROME_CLOSE_FIRST' else 'Chrome اصلی پیدا نشد یا اتصال کنترلی برقرار نشد: ' + str(e))
            return {'ok': False, 'err': str(e), 'msg_fa': message}
        self.st['learned'] = []; self._learn_chats = []
        if self.real_chrome:
            self._set('need_login', 'کدام کروم را باز کردم؟ اگر در کروم اصلی‌ات وارد GapGPT شدی، در همین پنجره لاگین را انجام بده. '
                                    'بعد از ورود، اگر خواستی هر مدلی را انتخاب کن و یک «سلام» بفرست. آخر کار «تمام» را بزن.')
        else:
            self._set('need_login', 'در پنجره‌ی Chrome ربات با شماره‌ات و کد پیامکی وارد GapGPT شو. بعد از ورود، اگر خواستی هر مدلی را که '
                                    'می‌خواهی انتخاب کن و یک «سلام» بفرست تا شناسه‌اش یاد گرفته شود. آخر کار «تمام» را بزن (چت‌های تست پاک می‌شوند).')
        self._ensure_loop()
        self._watch = asyncio.run_coroutine_threadsafe(self._login_watch(), self._loop)
        return {'ok': True, **self.state()}

    async def _login_watch(self):
        t_end = time.time() + 1800
        try:
            ctx = await self._ctx()
            while time.time() < t_end and self.st['status'] in ('need_login', 'learning'):
                for p in list(ctx.pages):
                    if not p.url.startswith(GM.BASE):
                        continue
                    acc, ref = await self._tokens(p)
                    if acc or ref:
                        self.gap.save_tokens(acc, ref, 'chrome')
                        self._mark(True)
                        await self._page_dev(p)
                        self._save_dev()
                        if self.st['status'] == 'need_login':
                            self._set('learning', 'وارد شدی ✓ — اگر می‌خواهی شناسه‌ی مدل‌ها یاد گرفته شود، در همین پنجره هر مدل را انتخاب کن و «سلام» بفرست. بعد «تمام».')
                        break
                await asyncio.sleep(2)
        except Exception as e:
            self._set('error', 'خطای Chrome ربات: %s' % str(e)[:120])

    def learn_done(self):
        n = 0
        for c in list(self._learn_chats):
            if self.gap.delete_chat(c):
                n += 1
        self._learn_chats = []
        logged = self.has_profile()
        fa_n = str(n).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))
        self._set('ready' if logged else 'idle', ('آماده ✓ — %s چت تست پاک شد.' % fa_n) if logged else 'ورود انجام نشد.')
        try:
            self._close_chrome()
        except Exception:
            pass
        return {'ok': logged, 'deleted': n, 'learned': list(self.st['learned']), **self.state()}

    def _close_chrome(self):
        # 1.5.12: with real_chrome this is YOUR Chrome — we must NOT close it.
        # We only drop the Playwright connection; the browser stays open on your taskbar.
        if self.real_chrome:
            self.disconnect()
            return
        async def go():
            try:
                br = self._br
                if br is None or not br.is_connected():
                    await self._ctx(); br = self._br
                s = await br.new_browser_cdp_session()
                await s.send('Browser.close')
            except Exception:
                pass
            self._br = None
        try:
            self._call(go(), 20)
        except Exception:
            pass
        for _ in range(20):
            if not self.alive():
                break
            time.sleep(0.3)
        self.st['visible'] = False

    # ---------------------------------------------------------- 1.5.4: your own (main) Chrome
    def disconnect(self):
        if not self.real_chrome:
            return

        async def stop_driver():
            if self._connect_lock is None:
                self._connect_lock = asyncio.Lock()
            async with self._connect_lock:
                driver = self._pw
                self._pw = self._br = None
                if driver is not None:
                    await driver.stop()

        if self._pw is not None:
            self._call(stop_driver(), 15)
        self._set('idle')

    def main_state(self):
        try:
            return json.load(open(self.main_p, encoding='utf-8'))
        except Exception:
            return {}

    def use_main_chrome(self, src=None):
        """1.5.4: GapGPT said device_mismatch although you are logged in: the robot becomes a copy of YOUR main Chrome for gapgpt.ir
        (its local storage / IndexedDB / cookies + the key that unlocks the cookies), so GapGPT sees the device you logged in on.
        Nothing is written into your Chrome; only GapGPT's site data is copied. -> {'ok', 'profile', 'copied', 'skipped', 'token', 'msg_fa'}"""
        if self.real_chrome:
            return self.login()
        dirs_ = [src] if src else main_chrome_dirs()
        if not dirs_:
            return {'ok': False, 'msg_fa': 'Chrome اصلی‌ات روی این کامپیوتر پیدا نشد.'}
        ud = dirs_[0]
        prof = main_profile(ud)
        if not prof:
            return {'ok': False, 'msg_fa': 'پروفایل Chrome اصلی پیدا نشد.'}
        if os.path.normcase(os.path.abspath(ud)) == os.path.normcase(os.path.abspath(self.profile)):
            return {'ok': False, 'msg_fa': 'این همان Chrome ربات است.'}
        try:
            self._close_chrome()
        except Exception:
            pass
        src_p = os.path.join(ud, prof)
        dst_p = os.path.join(self.profile, 'Default')
        copied, skipped = [], []
        # 1.5.12 BUGFIX: always wipe the robot's old GapGPT site data BEFORE copying. The old loop only
        # cleared an item when the source had it, so when the main Chrome never visited gapgpt.ir
        # (no Local Storage / IndexedDB / Cookies for it), the robot's stale expired tokens survived
        # and renew_tokens() read them -> false "connected via your main Chrome".
        for item in COPY_ITEMS:
            _d = os.path.join(dst_p, item)
            if os.path.isdir(_d):
                shutil.rmtree(_d, ignore_errors=True)
            elif os.path.isfile(_d):
                try:
                    os.remove(_d)
                except OSError:
                    pass
        for item in COPY_ITEMS:
            s, d = os.path.join(src_p, item), os.path.join(dst_p, item)
            if os.path.isdir(s):
                shutil.rmtree(d, ignore_errors=True)
                for root, _, files in os.walk(s):
                    rel = os.path.relpath(root, s)
                    if item == 'IndexedDB' and rel != '.' and not any(k in rel.lower() for k in SITE_KEYS):
                        continue                          # only GapGPT's own databases
                    os.makedirs(os.path.join(d, rel), exist_ok=True)
                    for f in files:
                        if f in SKIP_FILES:
                            continue
                        try:
                            shutil.copy2(os.path.join(root, f), os.path.join(d, rel, f))
                        except OSError:
                            skipped.append(os.path.join(item, rel, f))
                copied.append(item)
            elif os.path.isfile(s):
                os.makedirs(os.path.dirname(d), exist_ok=True)
                try:
                    shutil.copy2(s, d); copied.append(item)
                except OSError:
                    skipped.append(item)              # Chrome keeps its cookie file locked while it is open
        for ck in (os.path.join(dst_p, 'Network', 'Cookies'), os.path.join(dst_p, 'Cookies')):
            if os.path.isfile(ck):                    # only gapgpt.ir cookies stay in the copy
                try:
                    import sqlite3
                    c = sqlite3.connect(ck)
                    c.execute("DELETE FROM cookies WHERE " + ' AND '.join("host_key NOT LIKE '%%%s%%'" % k for k in SITE_KEYS))
                    c.commit(); c.execute('VACUUM'); c.close()
                except Exception as e:
                    self.log('cookie filter: %s' % e)
        try:                                          # the key that unlocks the cookies; the robot opens the copied profile
            ls = json.load(open(os.path.join(ud, 'Local State'), encoding='utf-8'))
            keep = {k: ls[k] for k in ('os_crypt',) if k in ls}
            keep['profile'] = {'last_used': 'Default', 'info_cache': {'Default': {'name': 'Trilomo GapGPT'}}}
            os.makedirs(self.profile, exist_ok=True)
            json.dump(keep, open(os.path.join(self.profile, 'Local State'), 'w', encoding='utf-8'))
            copied.append('Local State')
        except Exception as e:
            skipped.append('Local State (%s)' % str(e)[:60])
        self._mark(True)
        self._dev = {}
        json.dump({'t': time.time(), 'from': ud, 'profile': prof, 'copied': copied, 'skipped': skipped[:20]}, open(self.main_p, 'w', encoding='utf-8'))
        tok = None
        try:
            tok = self.renew_tokens()
            if tok and tok.get('access'):
                self.gap.save_tokens(tok['access'], tok.get('refresh') or '', 'main-chrome')
                try:
                    self.sync_device()
                except Exception as e:
                    self.log('device sync after main chrome: %s' % e)
        except Exception as e:
            self.log('main chrome token: %s' % e)
        ok = bool(tok and tok.get('access'))
        # 1.5.12 BUGFIX: a token in storage is not proof the login works. Verify with a real API call
        # (profile) before claiming success — otherwise stale/expired tokens make the test lie.
        # An auth error means the token is genuinely bad; a network/connection error means we
        # couldn't verify right now (keep the token, the user can retry the test).
        if ok:
            try:
                self.gap._http_chrome('GET', '/api/v1/profile', None, tok['access'], 20)
            except Exception as e:
                code = getattr(e, 'code', '') or ''
                if code in ('GAP_LOGIN', 'GAP_DEVICE'):
                    self.log('main chrome verify failed (auth): %s' % e)
                    ok = False
                    tok = None
                else:
                    self.log('main chrome verify unreachable (keeping token): %s' % e)
        if ok:
            self._set('idle', '')
        msg = ('✅ Chrome ربات حالا همان ورود Chrome اصلی‌ات (%s) را دارد و تست شد.' % prof) if ok else (
            'ورود GapGPT در Chrome اصلی خوانده نشد' + ('؛ فایل کوکی قفل بود: Chrome اصلی را یک لحظه کامل ببند و دوباره بزن.' if any('Cookies' in x for x in skipped)
                                                       else '؛ مطمئن شو در Chrome اصلی‌ات وارد gapgpt.ir شده‌ای.'))
        self.log('main chrome: %s (%s) copied=%s skipped=%d token=%s' % (ud, prof, copied, len(skipped), ok))
        return {'ok': ok, 'profile': prof, 'from': ud, 'copied': copied, 'skipped': skipped[:20], 'token': ok, 'msg_fa': msg}

    def forget(self):
        """logout: with real_chrome we only drop the Playwright link (your Chrome stays open);
        with a separate robot profile we close it and clear the profile folder."""
        try:
            self._close_chrome()
        except Exception:
            pass
        self._mark(False)
        self._dev = {}
        if not self.real_chrome:
            shutil.rmtree(self.profile, ignore_errors=True)
        self._set('idle', '')

    # ---------------------------------------------------------- hidden work
    def _touch(self):
        """the hidden window closes itself after a while without work (default 10 min)"""
        self._last_use = time.time()
        if self._reaper is None:
            self._reaper = threading.Thread(target=self._reap, daemon=True, name='gapweb-idle')
            self._reaper.start()

    def _reap(self):
        while True:
            time.sleep(30)
            # 1.5.12: never auto-close YOUR real Chrome (real_chrome mode). Only the
            # separate hidden robot window (old mode) is closed when idle.
            if self.real_chrome:
                continue
            idle = float(self.cfg.get('gap_chrome_idle_s') or 600)
            if (not self.st.get('visible') and self.st.get('status') not in ('need_login', 'learning')
                    and self._last_use and time.time() - self._last_use > idle and not self._sinks and self.alive()):
                self.log('closing the idle hidden window')
                self._close_chrome()
                self._last_use = 0.0

    def renew_tokens(self):
        if self.real_chrome:
            return None
        if not self.has_profile() or not self.playwright_ok():
            return None
        try:
            self._launch(self.st.get('visible', False) and self.alive())
            self._touch()

            async def go():
                ctx = await self._ctx()
                p = await self._gap_page(ctx)
                acc = ref = ''
                for _ in range(8):
                    acc, ref = await self._tokens(p)
                    if acc:
                        break
                    await asyncio.sleep(1.5)
                if acc:
                    await self._page_dev(p)
                return acc, ref
            acc, ref = self._call(go(), 60)
            self._save_dev()
        except Exception as e:
            self.log('renew failed: %s' % e)
            return None
        if not acc and not ref:
            self._mark(False)
            self._set('need_login', 'ورود GapGPT در Chrome ربات تمام شده؛ دوباره «ورود به GapGPT» را بزن.')
            return None
        return {'access': acc, 'refresh': ref}

    def run(self, payload, coll, deadline, transport='page'):
        """same return codes as GapGPT._ws_run"""
        from gapgpt import GapNet
        if not self.playwright_ok():
            raise GapNet('GAP_NET', 'no playwright')
        if self.real_chrome and transport != 'ui':
            raise GM.GapError('GAP_UI_REQUIRED')
        try:
            # A native file chooser needs a visible, user-accessible window. Never place attachment UI off-screen.
            visible = bool(payload.get('attachment_paths')) or transport == 'ui' or (self.st.get('visible', False) and self.alive())
            self._launch(visible)
        except RuntimeError as e:
            raise GapNet('GAP_NET', str(e))
        self._touch()
        coro = self._run_page(payload, coll, deadline) if transport == 'page' else self._run_ui(payload, coll, deadline)
        try:
            return self._call(coro, max(30, deadline - time.time() + 15))
        except (GapNet, GM.GapError):
            raise
        except Exception as e:
            raise GapNet('GAP_NET', 'chrome: %s' % str(e)[:150])

    async def _run_page(self, payload, coll, deadline):
        ctx = await self._ctx()
        page = await self._gap_page(ctx)
        acc, _ref = await self._tokens(page)
        if acc:
            payload = {**payload, 'token': acc}
        self._own_rids.add(payload['rid'])
        qid = '__trq_' + payload['rid'].replace('-', '')
        await page.evaluate(PAGE_SEND_JS, [qid, payload, GM.WS_URL])
        idle_t = time.time() + float(self.cfg.get('gap_idle_s') or 120)
        try:
            while time.time() < deadline:
                got = await page.evaluate(PAGE_POLL_JS, qid)
                if got:
                    idle_t = time.time() + float(self.cfg.get('gap_idle_s') or 120)
                for raw in got:
                    if raw == '__closed__':
                        return 'closed'
                    try:
                        r = coll.feed(json.loads(raw))
                    except ValueError:
                        continue
                    if r in ('done', 'limit', 'auth', 'error'):
                        return r
                if time.time() > idle_t:
                    return 'idle'
                await asyncio.sleep(0.4)
            return 'deadline'
        finally:
            try:
                await page.evaluate(PAGE_CLOSE_JS, qid)
            except Exception:
                pass

    async def _run_ui(self, payload, coll, deadline):
        if self._ui_lk is None:
            self._ui_lk = asyncio.Lock()
        async with self._ui_lk:                          # one typed message at a time (frames are matched by order)
            if time.time() >= deadline:
                raise GM.GapError('GAP_TIMEOUT', 'request expired while waiting for the browser; message was not sent')
            return await self._run_ui1(payload, coll, deadline)

    async def _wait_upload(self, surface, batch, names, deadline):
        stable = 0
        while time.time() < deadline:
            if batch.failed:
                break
            chips = all([await surface.get_by_text(name, exact=True).first.is_visible()
                         or await surface.get_by_title(name, exact=True).first.is_visible() for name in names])
            busy = any([await marker.is_visible() for marker in await surface.locator(UPLOAD_BUSY_SEL).all()])
            stable = stable + 1 if batch.ready and chips and not busy else 0
            if stable >= 3:
                return
            await asyncio.sleep(0.25)
        raise GM.GapError('GAP_UPLOAD_FAILED', 'the page did not confirm all uploads finished; message was not sent')

    async def _prepare_send(self, box, send, text, deadline):
        entered = None
        for use_fill in (True, False):
            check_until = min(deadline, time.time() + 6)
            if time.time() >= check_until:
                break
            try:
                if use_fill:
                    await box.fill(text, timeout=2000)
                else:
                    await box.click(timeout=2000)
                    await box.press('ControlOrMeta+a', timeout=2000)
                    await box.press('Backspace', timeout=2000)
                    await box.page.keyboard.insert_text(text)
            except Exception:
                continue
            stable = 0
            while time.time() < check_until:
                try:
                    entered = (await box.evaluate(COMPOSER_TEXT_JS, timeout=1000))['text']
                    if _same_draft(entered, text) and await send.is_visible() and await send.is_enabled(timeout=1000):
                        stable += 1
                        if stable == 2:
                            return
                    else:
                        stable = 0
                except Exception:
                    stable = 0
                await asyncio.sleep(0.25)
        if _same_draft(entered, text):
            raise GM.GapError('GAP_SEND_NOT_READY', 'the send button did not become ready; message was not sent')
        lengths = '%s/%s characters' % (len(entered) if isinstance(entered, str) else '?', len(text))
        raise GM.GapError('GAP_INPUT_MISMATCH', 'the site did not retain the entire request (%s); message was not sent' % lengths)

    async def _choose_ui_model(self, page, name, action, deadline):
        def timeout():
            return max(1, min(6500, int((deadline - time.time()) * 1000)))

        picker = page.get_by_role('combobox').first
        menu = page.locator('[role="listbox"]:visible').first
        routing = page.get_by_role('button', name='انتخاب حالت پاسخ', exact=True).first
        catalog = page.get_by_role('navigation', name='نوع مدل‌ها', exact=True).first
        bot = _wire_value(action.get('bot_name'))
        mode = _wire_value(action.get('mode'))
        family = {'a-gemini': 'Gemini', 'a-claude': 'Claude', 'a-gpt-6-astra': 'GPT-6.2 Astra', 'a-grok': 'Grok'}.get(bot)
        labels = {_ui_label(mode), _ui_label(name)} - {''}
        if bot == 'a-gemini' and _ui_label(name) == 'gemini 3.8 flash':
            labels.add('flash')

        async def current():
            label = _ui_label(await picker.evaluate(MODEL_LABEL_JS, timeout=timeout()))
            if label == _ui_label(name):
                return True
            if not family or label != _ui_label(family) or not await routing.is_visible():
                return False
            route = _ui_label(await routing.inner_text(timeout=timeout())).removesuffix(' expand_more')
            return route in labels

        try:
            if not name:
                raise ValueError('missing model name')
            await picker.wait_for(state='visible', timeout=timeout())
            if not await current():
                if not await menu.is_visible():
                    await picker.click(timeout=timeout())
                await menu.wait_for(state='visible', timeout=timeout())
                choice = menu.get_by_role('option').filter(has=page.get_by_text(name, exact=True)).first
                if not await choice.is_visible():
                    choice = menu.get_by_role('option', name=name, exact=True).first
                if await choice.is_visible():
                    await choice.click(timeout=timeout())
                else:
                    await menu.get_by_text(re.compile(r'^مدل[\s\u200c-]*های بیشتر$|^more models$', re.I)).first.click(timeout=timeout())
                    await menu.wait_for(state='hidden', timeout=timeout())
                    card = page.locator('.model-card:visible').filter(has=page.get_by_role('img', name=name, exact=True)).first
                    await card.get_by_role('button', name='انتخاب', exact=True).click(timeout=timeout())
                    await catalog.wait_for(state='hidden', timeout=timeout())
            if await menu.is_visible():
                await page.keyboard.press('Escape')
            await menu.wait_for(state='hidden', timeout=timeout())
            await picker.wait_for(state='visible', timeout=timeout())
            for _attempt in range(12):
                if time.time() >= deadline:
                    break
                if await current():
                    return
                await asyncio.sleep(.2)
        except Exception:
            try:
                if await menu.is_visible():
                    await page.keyboard.press('Escape')
            except Exception:
                pass
        raise GM.GapError('GAP_MODEL_SELECT', f'the GapGPT page did not confirm {name or "the requested model"}; message was not sent')

    async def _set_ui_effort(self, page, effort, deadline):
        def timeout():
            return max(1, min(3000, int((deadline - time.time()) * 1000)))

        control = page.get_by_role('button', name='انتخاب حالت پاسخ', exact=True).first
        slider = page.get_by_role('slider', name='میزان تفکر', exact=True).first
        opened = False
        try:
            if not await slider.is_visible() and await control.is_visible():
                if await control.get_attribute('aria-expanded', timeout=timeout()) != 'true':
                    await control.click(timeout=timeout())
                opened = True
                try:
                    await slider.wait_for(state='visible', timeout=min(800, timeout()))
                except Exception:
                    return False
            if not await slider.is_visible():
                return False
            maximum = int(await slider.get_attribute('max', timeout=timeout()) or
                          await slider.get_attribute('aria-valuemax', timeout=timeout()) or 0)
            levels = {2: ('low', 'medium', 'high'), 3: ('low', 'medium', 'high', 'xhigh')}
            if effort not in levels.get(maximum, ()):
                return False
            index = levels[maximum].index(effort)
            await slider.press('Home', timeout=timeout())
            for _step in range(index):
                await slider.press('ArrowRight', timeout=timeout())
            try:
                value = await slider.input_value(timeout=timeout())
            except Exception:
                value = await slider.get_attribute('aria-valuenow', timeout=timeout())
            if value != str(index):
                raise GM.GapError('GAP_MODEL_SELECT', 'the site did not retain the selected thinking level')
            return True
        finally:
            if opened and await control.get_attribute('aria-expanded', timeout=timeout()) == 'true':
                await page.keyboard.press('Escape')
                if await control.get_attribute('aria-expanded', timeout=timeout()) == 'true':
                    await control.click(timeout=timeout())

    async def _wait_ui_reply(self, page, coll, deadline):
        ack_until = min(deadline, time.time() + 45)
        while True:
            if coll.limit:
                return 'limit'
            if coll.error:
                return 'auth' if GM.is_device_err(coll.error) else 'error'
            if coll.acked and coll.done and coll.text():
                if coll.ui_validation:
                    raise GM.GapError(*coll.ui_validation)
                if coll.ui_route:
                    bot, mode, outgoing_confirmed = coll.ui_route
                    final_modes = {_catalog_mode(bot, value) for value in coll.served.values()}
                    final_modes.discard(None)
                    coll.ui_route_unverified = bool(final_modes - {mode}) or (not outgoing_confirmed and mode not in final_modes)
                return 'done'
            if not coll.acked and (page.is_closed() or time.time() >= ack_until):
                raise GM.GapError('GAP_SEND_UNCONFIRMED', 'the server did not confirm receipt; check Chrome before retrying')
            if page.is_closed() or time.time() >= deadline:
                raise GM.GapError('GAP_REPLY_TIMEOUT', 'the server accepted the message but no complete reply was received')
            await asyncio.sleep(0.25)

    def _await_delivery(self, page, chat, owned):
        receipt = uuid.uuid4().hex
        if len(self._reply_tabs) >= 128:
            self._forget_delivery(next(iter(self._reply_tabs)))
        entry = {'page': page, 'chat': chat, 'owned': owned, 'busy': False}
        self._reply_tabs[receipt] = entry
        self._reply_by_page[page] = entry
        page.once('close', lambda *_: self._forget_delivery(receipt))
        return receipt

    def _forget_delivery(self, receipt):
        entry = self._reply_tabs.pop(receipt, None)
        if entry and self._reply_by_page.get(entry['page']) is entry:
            self._reply_by_page.pop(entry['page'], None)

    async def _delete_delivered_chat(self, entry):
        page, chat = entry['page'], entry['chat']
        if not entry['owned'] or not isinstance(chat, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,128}', chat):
            return False
        chat_path = '/chat/' + chat
        chat_url = GM.BASE + chat_path
        if page.is_closed() or page.url != chat_url:
            return False
        link = page.locator(f'a[href="{chat_path}"], a[href="{chat_url}"]')
        if await link.count() != 1:
            return False
        await link.locator('..').get_by_role('button', name='گزینه‌های گفت‌وگو', exact=True).click(timeout=3500)
        command = page.locator('.q-menu:visible').get_by_text('حذف', exact=True)
        if not entry['owned'] or page.url != chat_url:
            return False
        def is_delete(response):
            return response.url == GM.BASE + '/api/v1/delete_chat/' + chat and response.request.method == 'POST'
        async with page.expect_response(is_delete, timeout=9000) as deletion:
            await command.click(timeout=3500)
            confirm = page.locator('.q-dialog:visible').get_by_role('button', name=re.compile(r'^حذف(?: گفت‌وگو)?$'))
            try:
                await confirm.wait_for(state='visible', timeout=2000)
            except Exception:
                pass
            else:
                if not entry['owned'] or page.url != chat_url:
                    return False
                await confirm.click(timeout=2500)
        response = await deletion.value
        return response.ok

    async def _close_delivered(self, receipts):
        async def cleanup(entry, receipt):
            try:
                if await self._delete_delivered_chat(entry):
                    await entry['page'].close()
                    self._forget_delivery(receipt)
                    return True
            except Exception:
                pass
            finally:
                entry['busy'] = False
            return False

        jobs = []
        for receipt in receipts:
            entry = self._reply_tabs.get(receipt)
            if entry and not entry['busy']:
                entry['busy'] = True
                jobs.append(cleanup(entry, receipt))
        outcomes = await asyncio.gather(*jobs)
        return {'deleted': sum(outcomes), 'kept': len(outcomes) - sum(outcomes)}

    def confirm_delivery(self, receipts):
        if self._loop is None or not isinstance(receipts, list):
            return {'deleted': 0, 'kept': 0}
        valid = tuple(receipt for receipt in receipts[:128]
                      if isinstance(receipt, str) and re.fullmatch(r'[a-f0-9]{32}', receipt))
        return self._call(self._close_delivered(valid), 20) if valid else {'deleted': 0, 'kept': 0}

    async def _run_ui1(self, payload, coll, deadline):
        ctx = await self._ctx()
        if time.time() >= deadline:
            raise GM.GapError('GAP_TIMEOUT', 'request expired before opening the chat; message was not sent')
        page = await self._gap_page(ctx, fresh=True, background=self.real_chrome)
        action = payload['data']['action']
        attachments = [os.path.abspath(str(path)) for path in (payload.get('attachment_paths') or [])]
        sink = {'coll': coll, 'rid': '', 'ws': None, 'text': action['text'], 'action': action,
                'attachments': len(attachments), 'sending': False}
        self._sinks[page] = sink
        batch = None
        try:
            if self.real_chrome:
                await self._wait_main_login(page)
                if not self.has_profile():
                    self._set('ready', 'Trilomo به حساب GapGPT در Chrome اصلی متصل شد.')
            surface = page.locator('.composer-surface').filter(has=page.get_by_role('textbox', name='پیام به گپ', exact=True))
            box = surface.get_by_role('textbox', name='پیام به گپ', exact=True)
            send = surface.locator('button.submit-btn-v2')
            try:
                await box.wait_for(state='visible', timeout=15000)
            except Exception:
                raise GM.GapError('GAP_INPUT_MISMATCH', 'the GapGPT message editor did not appear; message was not sent') from None
            await self._choose_ui_model(page, payload.get('_ui_model_name', ''), action, deadline)
            effort = payload.get('_ui_effort', '')
            if effort and not await self._set_ui_effort(page, effort, deadline):
                coll.ui_effort_unavailable = True
                self.log('GapGPT UI: the selected model exposes no matching thinking control; using site default')
            await box.wait_for(state='visible', timeout=5000)
            if attachments:
                if len(attachments) > 5:
                    raise GM.GapError('GAP_UPLOAD_FAILED', 'at most five attachments are allowed per request')
                allowed_ext = {'.md', '.txt', '.csv', '.json', '.docx', '.xlsx', '.png', '.jpg', '.jpeg', '.webp', '.pdf',
                               '.mp3', '.wav', '.ogg', '.mp4', '.mov'}
                total_size = 0
                for path in attachments:
                    if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in allowed_ext:
                        raise GM.GapError('GAP_UPLOAD_FAILED', 'missing file or unsupported attachment type')
                    total_size += os.path.getsize(path)
                if total_size > 20 * 1024 * 1024:
                    raise GM.GapError('GAP_UPLOAD_FAILED', 'attachments exceed the local 20 MiB safety limit')
                try:
                    await surface.get_by_role('button', name='افزودن فایل یا ابزار', exact=True).click(timeout=8000)
                    item = page.get_by_text('افزودن فایل و تصویر', exact=True)
                    batch = _UploadBatch(page)
                    async with page.expect_file_chooser(timeout=8000) as fc_info:
                        await item.click(timeout=8000)
                    chooser = await fc_info.value
                    if time.time() >= deadline:
                        raise GM.GapError('GAP_UPLOAD_FAILED', 'request expired before upload; message was not sent')
                    await chooser.set_files(attachments)
                except Exception:
                    raise GM.GapError('GAP_UPLOAD_FAILED', 'file chooser or upload did not start; message was not sent') from None
                names = [os.path.basename(path) for path in attachments]
                upload_until = min(deadline, time.time() + 120)
                await self._wait_upload(surface, batch, names, upload_until)
            await self._prepare_send(box, send, action['text'], deadline)
            if batch:
                await self._wait_upload(surface, batch, names, upload_until)
            if time.time() >= deadline:
                raise GM.GapError('GAP_SEND_NOT_READY', 'request expired before sending; message was not sent')
            try:
                draft = await box.evaluate(COMPOSER_TEXT_JS, timeout=1000)
            except Exception:
                draft = {}
            if not _same_draft(draft.get('text'), action['text']):
                raise GM.GapError('GAP_INPUT_MISMATCH', 'the draft changed before sending; message was not sent')
            sink['rendered_text'] = _rendered_draft(draft.get('rendered'), action['text'])
            sink['sending'] = True
            try:
                await send.click(timeout=2000)
            except Exception:
                if not sink['rid']:
                    raise GM.GapError('GAP_SEND_UNCONFIRMED', 'the send action could not be confirmed; check Chrome before retrying') from None
            outcome = await self._wait_ui_reply(page, coll, deadline)
            if outcome == 'done':
                coll.ui_receipt = self._await_delivery(page, coll.chat, sink.get('owned', False))
            return outcome
        finally:
            self._sinks.pop(page, None)
            if batch:
                batch.close(page)
