"""Trilomo Studio - finds a working way to Google (Gemini, YouTube API) and keeps using it.

From Iran a direct TLS connection to Google is cut mid-handshake ("SSL: UNEXPECTED_EOF_WHILE_READING",
"connection reset"), so every Google call goes through `open(req)`:
  1. the route that worked last time (remembered for the session),
  2. otherwise the routes are tried in order: the proxy from settings -> the Windows / system proxy -> direct ->
     the usual local ports of VPN apps (v2rayN, Clash, Clash Verge, Hiddify, NekoRay, v2rayA ...),
  3. a network failure (not an HTTP answer) drops the route, finds a new one and retries the same request once.
HTTP answers from Google (429, 403, 400 ...) are real answers and are passed through unchanged.
Only Google / API hosts use this; Trilomo's own 127.0.0.1 calls never do.
"""
import ssl, socket, time, threading, http.client, urllib.request, urllib.error, struct, os, sys, json, subprocess, ipaddress

PROBE = 'https://generativelanguage.googleapis.com/v1beta/models'   # any HTTP answer (403 without a key) = the road is open
PORTS = [10809, 10808, 7890, 7897, 2080, 12334, 20171, 20172, 1080, 8889, 8080, 9090, 3128]
S = {'route': None, 'label': '', 't': 0, 'cfg_px': '', 'last_err': '', 'last_try': 0, 'tried': [], 'busy': False}
_lock = threading.Lock()


class NetError(RuntimeError):
    """no route reached Google; str() = 'GEMINI_NET'"""
    def __init__(self, detail=''):
        RuntimeError.__init__(self, 'GEMINI_NET')
        self.detail = detail


def is_net_error(e):
    """a broken road (filtering, VPN off, timeout) - not an answer from the server"""
    if isinstance(e, urllib.error.HTTPError):
        return False
    return isinstance(e, (urllib.error.URLError, ssl.SSLError, ConnectionError, socket.timeout, TimeoutError,
                          http.client.RemoteDisconnected, http.client.IncompleteRead, OSError))


def _recvn(s, n):
    b = b''
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise ConnectionError('SOCKS5: proxy closed the connection')
        b += c
    return b


def _socks5(phost, pport, host, port, timeout):
    """open a TCP tunnel through a SOCKS5 port (v2rayN 10808 ...). The host NAME is sent, so the VPN resolves it:
    no local DNS (which can be poisoned) and no IPv6 leak"""
    s = socket.create_connection((phost, int(pport)), timeout)
    try:
        s.sendall(b'\x05\x01\x00')
        if _recvn(s, 2) != b'\x05\x00':
            raise ConnectionError('SOCKS5: not a SOCKS port (greeting refused)')
        hb = host.encode('idna')
        s.sendall(b'\x05\x01\x00\x03' + bytes([len(hb)]) + hb + struct.pack('>H', int(port)))
        r = _recvn(s, 4)
        if r[1] != 0:
            raise ConnectionError('SOCKS5: connect failed (code %d)' % r[1])
        _recvn(s, {1: 4, 4: 16}.get(r[3], 0) or _recvn(s, 1)[0])
        _recvn(s, 2)
        return s
    except Exception:
        s.close()
        raise


def _v4(host, port, timeout):
    """direct, but IPv4 only (an IPv6 route often bypasses Proxifier / the VPN and is cut by the filter)"""
    last = None
    for af, st, pr, _, sa in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        s = socket.socket(af, st, pr)
        s.settimeout(timeout)
        try:
            s.connect(sa)
            return s
        except OSError as e:
            last = e
            s.close()
    raise last or OSError('no IPv4 address for %s' % host)


class _Conn(http.client.HTTPSConnection):
    via = None                                           # ('socks', host, port) | ('v4',)

    def connect(self):
        t = self.timeout if isinstance(self.timeout, (int, float)) else 30
        raw = _socks5(self.via[1], self.via[2], self.host, self.port, t) if self.via[0] == 'socks' else _v4(self.host, self.port, t)
        ctx = getattr(self, '_context', None) or ssl.create_default_context()
        self.sock = ctx.wrap_socket(raw, server_hostname=self.host)


class _Handler(urllib.request.HTTPSHandler):
    def __init__(self, via):
        urllib.request.HTTPSHandler.__init__(self)
        self.via = via

    def https_open(self, req):
        via = self.via

        def make(host, **kw):
            c = _Conn(host, **kw)
            c.via = via
            return c
        return self.do_open(make, req, context=self._context)


def _hostport(px):
    hp = px.split('://', 1)[-1].strip('/').rsplit('@', 1)[-1]
    h, _, p = hp.rpartition(':')
    return h or '127.0.0.1', int(p or 1080)


def _opener(kind, px=''):
    if kind == 'system':
        return urllib.request.build_opener(urllib.request.ProxyHandler())     # env + Windows registry (VPN "system proxy")
    if kind == 'direct':
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if kind == 'direct4':
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _Handler(('v4',)))
    if kind == 'socks':
        h, p = _hostport(px)
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _Handler(('socks', h, p)))
    return urllib.request.build_opener(urllib.request.ProxyHandler({'http': px, 'https': px}))


def _has_v6(host='generativelanguage.googleapis.com'):
    try:
        return any(a[0] == socket.AF_INET6 for a in socket.getaddrinfo(host, 443, 0, socket.SOCK_STREAM))
    except OSError:
        return False


def _port_open(p):
    try:
        with socket.create_connection(('127.0.0.1', p), timeout=0.25):
            return True
    except OSError:
        return False


def candidates(cfg_px=''):
    out = []
    px = (cfg_px or S['cfg_px'] or '').strip()
    if px:
        if '://' not in px:
            px = 'http://' + px
        if px.lower().startswith('socks'):
            out.append(('socks', px, 'پراکسی تنظیمات (%s)' % px))
        else:
            out.append(('proxy', px, 'پراکسی تنظیمات (%s)' % px))
    try:
        sp = urllib.request.getproxies()
    except Exception:
        sp = {}
    if sp.get('https') or sp.get('http'):
        out.append(('system', '', 'پراکسی سیستم (%s)' % (sp.get('https') or sp.get('http'))))
    out.append(('direct', '', 'مستقیم (VPN سراسری / TUN / Proxifier)'))
    if _has_v6():
        out.append(('direct4', '', 'مستقیم فقط IPv4'))
    seen = {px} if px else set()
    socks = []
    for p in PORTS:
        u = 'http://127.0.0.1:%d' % p
        if u not in seen and _port_open(p):
            out.append(('proxy', u, 'پورت محلی VPN ‎127.0.0.1:%d (HTTP)' % p))
            socks.append(('socks', 'socks5://127.0.0.1:%d' % p, 'پورت محلی VPN ‎127.0.0.1:%d (SOCKS5)' % p))
    return out + [c for c in socks if c[1] not in seen]


def _probe(kind, px, timeout=7):
    try:
        with _opener(kind, px).open(urllib.request.Request(PROBE, headers={'User-Agent': 'TrilomoStudio'}), timeout=timeout) as r:
            r.read(64)
        return True, ''
    except urllib.error.HTTPError:
        return True, ''                                 # Google answered (e.g. 403 without a key): the road works
    except Exception as e:
        return False, str(e)[:160]


def discover(cfg_px='', force=False):
    """find a working route (cached). -> (kind, px, label) or None"""
    with _lock:
        if S['route'] and not force:
            return S['route']
        S['busy'] = True
        tried = []
        try:
            for kind, px, label in candidates(cfg_px):
                ok, err = _probe(kind, px)
                tried.append({'label': label, 'ok': ok, 'err': err})
                if ok:
                    S.update(route=(kind, px, label), label=label, t=time.time(), last_err='', tried=tried, last_try=time.time())
                    return S['route']
            S.update(route=None, label='', last_err=(tried[-1]['err'] if tried else ''), tried=tried, last_try=time.time())
            return None
        finally:
            S['busy'] = False


def open(req, timeout=60, cfg_px=None):
    """urlopen for Google/API hosts through the working route; one rediscovery + retry on a network failure"""
    if cfg_px is not None:
        cfg_px = (cfg_px or '').strip()
        if cfg_px != S['cfg_px']:                       # the proxy in settings changed: find the route again
            S['cfg_px'] = cfg_px
            S['route'] = None
    last = None
    for attempt in range(2):
        r = S['route'] or discover(S['cfg_px'], force=attempt > 0)
        if not r:
            raise NetError(S['last_err'] or (str(last)[:160] if last else ''))
        kind, px, _ = r
        try:
            return _opener(kind, px).open(req, timeout=timeout)
        except Exception as e:
            if not is_net_error(e):
                raise
            last = e
            with _lock:
                if S['route'] == r:
                    S['route'] = None                   # this road broke (VPN went off / changed): look again
            if req.data is not None and attempt == 0:
                time.sleep(1.0)
    raise NetError(str(last)[:160] if last else '')


def state():
    return {'route': S['label'], 'ok': bool(S['route']), 'since': S['t'], 'last_err': S['last_err'], 'tried': S['tried'],
            'last_try': S['last_try'], 'busy': S['busy']}


def why(err):
    """low-level error -> short Persian reason (what the health page and the report show)"""
    e = str(err or '')
    el = e.lower()
    if 'unexpected_eof' in el or 'eof occurred' in el:
        return 'وسط دست‌دادن TLS قطع شد (ترافیک از VPN رد نشد و فیلترینگ قطعش کرد)'
    if 'reset' in el or '10054' in el or '10053' in el or 'forcibly closed' in el:
        return 'اتصال ریست شد (فیلترینگ)'
    if 'certificate_verify_failed' in el or 'certificate verify' in el:
        return 'گواهی امنیتی قبول نشد (آنتی‌ویروس یا برنامه‌ای HTTPS را باز می‌کند)'
    if 'getaddrinfo' in el or 'name or service' in el or '11001' in el or 'nodename' in el or 'temporary failure in name' in el:
        return 'نام سایت پیدا نشد (DNS)'
    if 'tunnel connection failed' in el:
        return 'پورت VPN باز است اما خودش به گوگل نرسید (VPN وصل نیست یا این آدرس را رد می‌کند): ' + e.split('failed:')[-1].strip(' >')[:40]
    if 'socks5' in el:
        return 'SOCKS: ' + e.split('SOCKS5:')[-1].strip()[:60]
    if 'refused' in el or '10061' in el:
        return 'پورت بسته است (کسی گوش نمی‌دهد)'
    if 'timed out' in el or 'timeout' in el:
        return 'جوابی نیامد (timeout)'
    if 'unknown url type' in el:
        return 'آدرس پراکسی اشتباه نوشته شده'
    return e[:90]


def summary():
    """one line per tried road: 'label: reason'"""
    return ' · '.join('%s: %s' % (t['label'], 'OK' if t['ok'] else why(t['err'])) for t in S['tried'])


MSG_FA = ('اتصال به گوگل وسط راه قطع شد (فیلترینگ یا VPN خاموش). Trilomo پراکسی تنظیمات، پراکسی سیستم، اتصال مستقیم و '
          'پورت‌های رایج v2rayN / Clash / Hiddify / NekoRay را امتحان کرد و هیچ‌کدام به گوگل نرسید. VPN را روشن کن '
          '(حالت «پراکسی سیستم» یا TUN/سراسری)، یا آدرس پراکسی را در «کلیدها و کتابخانه › Proxy» بنویس (مثلاً http://127.0.0.1:10809)؛ '
          'Trilomo خودش دوباره امتحان می‌کند.')


# ============================================================== full diagnosis (health page button + NetCheck.bat)
HOST = 'generativelanguage.googleapis.com'
IRAN_BLOCK_IPS = ('10.10.34.34', '10.10.34.35', '10.10.34.36')
VPN_APPS = ('proxifier', 'v2rayn', 'xray', 'v2ray', 'sing-box', 'clash', 'mihomo', 'nekoray', 'nekobox', 'hiddify', 'v2raya', 'outline',
            'psiphon', 'windscribe', 'proton', 'warp', 'lantern')


def _mask(k):
    k = str(k or '')
    return (k[:4] + '…' + k[-4:]) if len(k) > 10 else '***'


def _processes():
    """names of VPN / proxy apps running now (Windows: tasklist)"""
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=10,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
            names = {ln.split('","')[0].strip('"').lower() for ln in out.splitlines() if ln.strip()}
        else:
            out = subprocess.run(['ps', '-eo', 'comm'], capture_output=True, text=True, timeout=10).stdout
            names = {x.strip().lower() for x in out.splitlines()}
    except Exception:
        return None
    return sorted(n for n in names if any(v in n for v in VPN_APPS))


def _port_kinds(p):
    """what a local port speaks: 'socks' and/or 'http' (a v2rayN 'mixed' port speaks both)"""
    kinds = []
    try:
        with socket.create_connection(('127.0.0.1', p), timeout=1.5) as s:
            s.settimeout(1.5)
            s.sendall(b'\x05\x01\x00')
            if s.recv(2) == b'\x05\x00':
                kinds.append('socks')
    except OSError:
        pass
    try:
        with socket.create_connection(('127.0.0.1', p), timeout=4) as s:
            s.settimeout(6)
            s.sendall(('CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n' % (HOST, HOST)).encode())
            r = s.recv(64)
            if r.startswith(b'HTTP/') and b' 200' in r[:16]:
                kinds.append('http')
            elif r.startswith(b'HTTP/'):
                kinds.append('http(%s)' % r[9:12].decode('latin-1', 'ignore'))
    except OSError:
        pass
    return kinds


def _http(op, url, data=None, headers=None, timeout=12):
    """-> (status or None, body text, error text, ms)"""
    t0 = time.time()
    req = urllib.request.Request(url, data=data, method='POST' if data is not None else 'GET',
                                 headers={'User-Agent': 'TrilomoStudio-netcheck', **({'Content-Type': 'application/json'} if data is not None else {}),
                                          **(headers or {})})
    try:
        with op.open(req, timeout=timeout) as r:
            return r.status, r.read(400000).decode('utf-8', 'ignore'), '', int((time.time() - t0) * 1000)
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode('utf-8', 'ignore')
        except Exception:
            body = ''
        return e.code, body, '', int((time.time() - t0) * 1000)
    except Exception as e:
        return None, '', '%s: %s' % (type(e).__name__, str(e)[:200]), int((time.time() - t0) * 1000)


def _key_verdict(code, body):
    b = (body or '').lower()
    if code == 200:
        return 'ok', 'کلید سالم است و کار می‌کند'
    if code == 429 or 'resource_exhausted' in b or 'quota' in b:
        return 'quota', 'سهمیه‌ی امروز این کلید تمام شده (کلید بلاک نیست؛ فردا یا با کلید پشتیبان)'
    if 'location is not supported' in b or 'user location' in b or 'failed_precondition' in b:
        return 'location', 'گوگل کشورِ سرور VPN را برای Gemini API قبول نمی‌کند (کلید سالم است؛ سرور VPN را عوض کن)'
    if 'api key not valid' in b or 'api_key_invalid' in b or 'api key expired' in b:
        return 'bad', 'کلید نامعتبر یا منقضی است (در AI Studio کلید تازه بساز)'
    if code == 403 and ('suspended' in b or 'consumer' in b or 'permission_denied' in b or 'has been disabled' in b or 'blocked' in b):
        return 'blocked', 'کلید یا پروژه‌ی گوگلش مسدود/غیرفعال شده (این همان «API بلاک شده» است؛ در AI Studio پروژه و کلید تازه بساز)'
    return 'http', 'جواب HTTP %s از گوگل: %s' % (code, (body or '')[:160].replace('\n', ' '))


def diagnose(keys=(), cfg_px='', on_line=None):
    """test every road to Google separately, then the keys, then a big upload and a tiny generation.
    -> {'ok', 'route', 'verdict': [Persian lines], 'lines': [technical lines], 'text'}"""
    L, V = [], []

    def line(x):
        L.append(x)
        if on_line:
            try:
                on_line(x)
            except Exception:
                pass
    line('Trilomo network check  %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
    line('python: %s  (%s)' % (sys.executable, '.'.join(map(str, sys.version_info[:3]))))
    base = getattr(sys, '_base_executable', '') or ''
    if base and os.path.normcase(base) != os.path.normcase(sys.executable):
        line('python (real exe behind the venv): %s' % base)
    procs = _processes()
    line('VPN / proxy apps running: %s' % (', '.join(procs) if procs else ('none found' if procs is not None else 'unknown')))
    env = {k: os.environ[k] for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy') if os.environ.get(k)}
    line('proxy env vars: %s' % (env or 'none'))
    try:
        sp = urllib.request.getproxies()
    except Exception:
        sp = {}
    line('system proxy (Windows settings): %s' % (sp or 'off'))
    line('proxy in Trilomo settings: %s' % (cfg_px or 'empty'))
    # ---- DNS
    v4, v6, dns_err = [], [], ''
    try:
        for a in socket.getaddrinfo(HOST, 443, 0, socket.SOCK_STREAM):
            (v6 if a[0] == socket.AF_INET6 else v4).append(a[4][0])
    except OSError as e:
        dns_err = str(e)
    v4, v6 = sorted(set(v4)), sorted(set(v6))
    line('DNS %s -> IPv4 %s | IPv6 %s%s' % (HOST, v4 or '-', v6 or '-', (' | error: ' + dns_err) if dns_err else ''))
    poisoned = [ip for ip in v4 if ip in IRAN_BLOCK_IPS or ip.startswith('0.') or ip.startswith('127.')]
    fake = [ip for ip in v4 if ip not in poisoned and ipaddress.ip_address(ip).is_private]
    # ---- local ports
    ports = {}
    for p in PORTS:
        if _port_open(p):
            ports[p] = _port_kinds(p)
    line('open local VPN ports: %s' % (', '.join('%d=%s' % (p, '+'.join(k) or '?') for p, k in ports.items()) or 'none'))
    # ---- every road
    cands = candidates(cfg_px)
    if not any(c[0] == 'direct4' for c in cands):
        cands.insert([i for i, c in enumerate(cands) if c[0] == 'direct'][0] + 1, ('direct4', '', 'مستقیم فقط IPv4'))
    res = []
    for kind, px, label in cands:
        code, body, err, ms = _http(_opener(kind, px), 'https://%s/v1beta/models' % HOST, timeout=10)
        okr = code is not None
        res.append({'kind': kind, 'px': px, 'label': label, 'ok': okr, 'code': code, 'err': err, 'ms': ms})
        line('road %-8s %-34s %s' % (kind, px or '-', ('OK (Google answered HTTP %s in %d ms)' % (code, ms)) if okr else ('FAIL %s  [%s]' % (err, why(err)))))
    good = [r for r in res if r['ok']]
    by = {r['kind']: r for r in res}
    # ---- keys + upload + generation through the first good road
    key_res = []
    if good:
        g = good[0]
        S.update(route=(g['kind'], g['px'], g['label']), label=g['label'], t=time.time(), last_err='', last_try=time.time(),
                 tried=[{'label': r['label'], 'ok': r['ok'], 'err': r['err']} for r in res])
        op = _opener(g['kind'], g['px'])
        models = []
        for k in [k for k in dict.fromkeys(str(x).strip() for x in keys or []) if k][:4]:
            code, body, err, ms = _http(op, 'https://%s/v1beta/models?pageSize=200' % HOST, headers={'x-goog-api-key': k}, timeout=15)
            if code is None:
                key_res.append((k, 'net', 'وسط راه قطع شد: ' + why(err)))
                line('key %s: FAIL %s' % (_mask(k), err))
                continue
            kv = _key_verdict(code, body)
            key_res.append((k,) + kv)
            line('key %s: HTTP %s -> %s' % (_mask(k), code, kv[0]))
            if kv[0] == 'ok' and not models:
                try:
                    models = [m['name'].split('/')[-1] for m in json.loads(body).get('models', [])
                              if 'generateContent' in (m.get('supportedGenerationMethods') or [])]
                except Exception:
                    models = []
                line('models for this key: %d (%s…)' % (len(models), ', '.join(models[:6])))
        okk = [x for x in key_res if x[1] == 'ok']
        if okk:
            k = okk[0][0]
            mdl = next((m for m in ('gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.0-flash') if m in models), None) or \
                next((m for m in models if 'flash' in m), models[0] if models else 'gemini-2.5-flash')
            big = json.dumps({'contents': [{'role': 'user', 'parts': [{'text': 'trilomo network test ' * 15000}]}]}).encode()
            code, body, err, ms = _http(op, 'https://%s/v1beta/models/%s:countTokens' % (HOST, mdl), data=big, headers={'x-goog-api-key': k}, timeout=40)
            up_ok = code is not None
            line('big upload (%d KB, countTokens): %s' % (len(big) // 1024, ('HTTP %s in %d ms' % (code, ms)) if up_ok else ('FAIL ' + err)))
            small = json.dumps({'contents': [{'role': 'user', 'parts': [{'text': 'Reply with the single word: ok'}]}]}).encode()
            code2, body2, err2, ms2 = _http(op, 'https://%s/v1beta/models/%s:generateContent' % (HOST, mdl), data=small, headers={'x-goog-api-key': k}, timeout=60)
            line('generate (%s): %s' % (mdl, ('HTTP %s in %d ms' % (code2, ms2)) if code2 is not None else ('FAIL ' + err2)))
        else:
            up_ok, code2, err2, ms2 = True, None, '', 0
    # ---- verdict (Persian, most important first)
    direct_bad = not by.get('direct', {}).get('ok')
    port_good = [r for r in good if r['px'].startswith(('http://127.0.0.1', 'socks5://127.0.0.1'))]
    if not good:
        V.append('❌ هیچ راهی به سرور Gemini API (generativelanguage.googleapis.com) نرسید؛ حتی پورت خود VPN.')
        if poisoned:
            V.append('• DNS آدرس گوگل را به آی‌پی فیلترینگ (%s) برگرداند. در Proxifier: Profile › Name Resolution › تیک «Resolve hostnames through proxy» را بزن.' % ', '.join(poisoned))
        if ports and all(not r['ok'] for r in res if r['kind'] in ('proxy', 'socks')):
            V.append('• پورت‌های VPN باز هستند (%s) اما از خودشان هم به این آدرس نمی‌رسند: مشکل در خود VPN است، نه Trilomo. '
                     'یعنی v2rayN این آدرس را مستقیم می‌فرستد (Routing) یا سرور/کانفیگ این آدرس را رد می‌کند. '
                     'در v2rayN: Routing را روی «Global» بگذار و یک سرور دیگر امتحان کن.' % ', '.join(map(str, ports)))
        if not ports and not procs:
            V.append('• هیچ برنامه‌ی VPN یا پورت پراکسی‌ای روشن پیدا نشد.')
        V.append('• تست سریع: در مرورگر همین آدرس را باز کن: https://%s/v1beta/models  — اگر مرورگر هم باز نکرد، ایراد از VPN است.' % HOST)
    else:
        V.append('✅ راه به گوگل پیدا شد: %s. Trilomo از همین حالا از این راه استفاده می‌کند.' % good[0]['label'])
        if direct_bad and port_good:
            if by.get('direct4', {}).get('ok'):
                V.append('• اتصال مستقیم با IPv6 قطع می‌شود ولی با IPv4 درست است: IPv6 از Proxifier/VPN رد نمی‌شود. (Trilomo حالا خودش IPv4 را انتخاب می‌کند؛ '
                         'برای همه‌ی برنامه‌ها: IPv6 کارت شبکه را خاموش کن یا در Proxifier › Advanced › تیک IPv6 را بزن.)')
            else:
                V.append('• اتصال «مستقیم» پایتونِ Trilomo قطع می‌شود ولی پورت v2rayN کار می‌کند: یعنی Proxifier ترافیک Trilomo را تونل نمی‌کند%s. '
                         'Trilomo حالا مستقیم از پورت v2rayN می‌رود و مشکلی نیست. اگر خواستی Proxifier هم بگیردش، در Rules این فایل را اضافه کن: %s'
                         % (' یا DNS آن را از اینترنت ایران می‌گیرد' if (poisoned or fake) else '', base or sys.executable))
        for k, st, msg in key_res:
            V.append('• کلید %s: %s' % (_mask(k), msg))
        if not keys:
            V.append('• کلید Gemini وارد نشده؛ بخش کلیدها را در تنظیمات پر کن تا کلید هم تست شود.')
        if key_res and any(x[1] == 'ok' for x in key_res):
            if not up_ok:
                V.append('• درخواست کوچک رد می‌شود ولی ارسال حجیم (عکس/متن بلند) وسط راه قطع می‌شود: تنظیم «Fragment» یا «Mux» در v2rayN را خاموش کن یا سرور را عوض کن.')
            elif code2 is None:
                V.append('• ساخت متن جواب نداد (%s). اگر timeout بود، مدل کند است؛ مدل را روی ⚡ سریع بگذار.' % why(err2))
            elif code2 == 200:
                V.append('✅ یک درخواست واقعی Gemini هم جواب گرفت (%d ms). اتصال و کلید هر دو سالم‌اند.' % ms2)
    txt = '\n'.join(V) + '\n\n---- technical ----\n' + '\n'.join(L)
    return {'ok': bool(good), 'route': good[0]['label'] if good else '', 'road': ('%s %s' % (good[0]['kind'], good[0]['px'])).strip() if good else '', 'verdict': V, 'lines': L, 'text': txt,
            'keys': [{'key': _mask(k), 'st': st, 'msg': m} for k, st, m in key_res], 'at': time.time()}
