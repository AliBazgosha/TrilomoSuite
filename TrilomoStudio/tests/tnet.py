"""Road to Google (core/netroute.py): what happens when a direct TLS connection is cut like the filtering in Iran.
  1. direct is cut ('SSL: UNEXPECTED_EOF_WHILE_READING') and a VPN app listens on 127.0.0.1:10809 -> the port is found and used
  2. a real Gemini call through that road gets Google's real answer (bad key -> GEMINI_BAD_KEY, not a network error)
  3. the road breaks in the middle -> it is dropped, found again, the same request is retried
  4. no road at all -> GEMINI_NET + a Persian message saying what to do (VPN / Proxy), everywhere (ai.err_fa, auto, content UI)
  5. the proxy from settings is tried first
Needs internet (the proxy really forwards to Google). Run: python3 tests/tnet.py"""
import os, sys, ssl, socket, select, threading, urllib.request, urllib.error, json
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import netroute as NR

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# ---- a tiny HTTP CONNECT proxy like v2rayN's http port
class Proxy:
    def __init__(self, port):
        self.port, self.hits, self.alive = port, 0, True
        self.s = socket.socket(); self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.bind(('127.0.0.1', port)); self.s.listen(20)
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(c,), daemon=True).start()

    def handle(self, c):
        try:
            head = b''
            while b'\r\n\r\n' not in head:
                d = c.recv(4096)
                if not d:
                    return
                head += d
            line = head.split(b'\r\n')[0].decode()
            if not self.alive or not line.startswith('CONNECT '):
                c.close(); return
            host, port = line.split()[1].rsplit(':', 1)
            u = socket.create_connection((host, int(port)), timeout=15)
            self.hits += 1
            c.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            socks = [c, u]
            while True:
                r, _, _ = select.select(socks, [], [], 20)
                if not r:
                    break
                for x in r:
                    d = x.recv(65536)
                    if not d:
                        raise EOFError
                    (u if x is c else c).sendall(d)
        except Exception:
            pass
        finally:
            try: c.close()
            except Exception: pass

    def stop(self):
        self.alive = False
        self.s.close()


# ---- the filter: a direct (or system) TLS connection to Google is cut mid-handshake
real_opener = NR._opener


class CutOpener:
    def open(self, req, timeout=None):
        raise urllib.error.URLError(ssl.SSLEOFError(8, 'EOF occurred in violation of protocol (_ssl.c:1032)'))


def filtered(kind, px=''):
    if kind in ('direct', 'system', 'direct4'):
        return CutOpener()
    return real_opener(kind, px)


NR._opener = filtered
NR.PORTS = [10809] + [p for p in NR.PORTS if p != 10809]
os.environ.pop('https_proxy', None); os.environ.pop('HTTPS_PROXY', None); os.environ.pop('http_proxy', None); os.environ.pop('HTTP_PROXY', None)

# 1. no road at all first (nothing on the port yet)
NR.S.update(route=None, cfg_px='')
try:
    NR.open(urllib.request.Request(NR.PROBE), timeout=10)
    ok(False, 'no road -> NetError')
except RuntimeError as e:
    ok(str(e) == 'GEMINI_NET', 'no road at all -> GEMINI_NET (got %s)' % e)
st = NR.state()
ok(not st['ok'] and any('مستقیم' in t['label'] for t in st['tried']), 'state lists what was tried: %s' % [t['label'] for t in st['tried']])

# Persian everywhere
import ai as AI
msg = AI.err_fa(RuntimeError('GEMINI_NET'))
ok('VPN' in msg and 'Proxy' in msg, 'ai.err_fa(GEMINI_NET) -> what to do (VPN / Proxy)')
raw = 'gemini-3.8-flash: <urlopen error [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1032)>'
ok(AI.err_fa(RuntimeError(raw)) == msg, 'the exact old error text is translated too')
import auto
ok(auto._emsg(RuntimeError(raw)) == msg, 'auto pipeline station shows the Persian message')
ok(auto._emsg(RuntimeError('something else')) == 'something else', 'other errors unchanged')
cj = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('GEMINI_NET' in cj and 'UNEXPECTED_EOF' in cj, 'content pages translate the network error')

# 2. a VPN app appears on 10809 -> found and used
px = Proxy(10809)
NR.S.update(route=None)
r = NR.discover(force=True)
ok(r is not None and r[1] == 'http://127.0.0.1:10809', 'direct cut -> local VPN port 10809 found (%s)' % (r and r[2]))

# a real Gemini call through the core client: Google answers 400 bad key -> GEMINI_BAD_KEY (an answer, not a network error)
import websearch as W, tempfile
w = W.Web({'keys': {'gemini': 'AIzaFAKE_KEY_FOR_TEST_000000000000000'}, 'gemini_models': ['gemini-2.5-flash']}, tempfile.mkdtemp())
h0 = px.hits
try:
    w._gemini_only([{'text': 'hi'}], json_mode=False, models=['gemini-2.5-flash'])
    ok(False, 'fake key accepted?')
except RuntimeError as e:
    ok(str(e) in ('GEMINI_BAD_KEY', 'GEMINI_LOCATION') or 'HTTP 4' in str(e), 'real Gemini call through the found road -> Google\'s real answer (%s)' % str(e)[:60])
ok(px.hits > h0, 'the request really went through the VPN port')
ok(w.test_key('AIzaFAKE') != 'اتصال به گوگل برقرار نشد (VPN / Proxy)', 'key test reaches Google through the road')

# 3. the road breaks mid-session, a second VPN port takes over -> found again, request retried
px.stop()
px2 = Proxy(7890)
NR.PORTS = [10809, 7890]
req = urllib.request.Request(NR.PROBE, data=b'{}', method='POST', headers={'Content-Type': 'application/json'})
try:
    NR.open(req, timeout=15)
except urllib.error.HTTPError as e:
    ok(e.code in (400, 403, 404, 405), 'road broke -> rediscovered and retried, Google answered HTTP %d' % e.code)
except Exception as e:
    ok(False, 'retry after a broken road failed: %r' % e)
ok('7890' in NR.state()['route'], 'now using port 7890: %s' % NR.state()['route'])

# 4. the proxy from settings comes first
NR.S.update(route=None)
c = NR.candidates('127.0.0.1:7890')
ok(c[0][0] == 'proxy' and c[0][1] == 'http://127.0.0.1:7890', 'settings proxy is tried first (scheme added): %s' % c[0][2])
ok(sum(1 for k in c if k[1] == 'http://127.0.0.1:7890') == 1, 'settings proxy not tried twice as a VPN port')
NR.S.update(route=('direct', '', 'x'))
try:
    NR.open(urllib.request.Request(NR.PROBE), timeout=10, cfg_px='127.0.0.1:7890')
except urllib.error.HTTPError:
    pass
ok(NR.state()['route'].startswith('پراکسی تنظیمات'), 'changing the proxy in settings drops the old road and uses the new one')

# 5. HTTP answers pass through untouched (429 must stay a quota answer, not trigger rediscovery)
ok(not NR.is_net_error(urllib.error.HTTPError('u', 429, 'x', {}, None)), 'HTTP 429 is an answer, not a broken road')
ok(NR.is_net_error(urllib.error.URLError(ssl.SSLEOFError(8, 'EOF'))), 'SSL EOF is a broken road')
ok(NR.is_net_error(ConnectionResetError()), 'connection reset is a broken road')

# health row
import updater as UP
UP.init(here=HERE, log=lambda *a: None, version='t', dirs={}, engines={}, adobe_status=lambda: {}, lumo=None, want_lumo=False) if hasattr(UP, 'init') else None
try:
    rows = UP.check()
    items = rows['items'] if isinstance(rows, dict) else rows
    g = [i for i in items if i['k'] == 'gnet']
    ok(g and g[0]['s'] == 'ok' and '7890' in g[0]['v'] and g[0]['fix'] == 'net_test', 'health row shows the road + a test button')
except Exception as e:
    ok(False, 'health row: %r' % e)
px2.stop()


# 6. 1.2.1: v2rayN's SOCKS5 port (Proxifier setups: python not tunnelled, only SOCKS listening) + the full diagnosis
class Socks:
    """a tiny SOCKS5 server like v2rayN's 10808 (domain names resolved on the 'VPN' side)"""
    def __init__(self, port):
        self.port, self.hits, self.names = port, 0, []
        self.s = socket.socket(); self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.bind(('127.0.0.1', port)); self.s.listen(20)
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(c,), daemon=True).start()

    def handle(self, c):
        try:
            g = c.recv(3)
            if not g.startswith(b'\x05'):
                c.close(); return
            c.sendall(b'\x05\x00')
            h = c.recv(4)
            if h[3] != 3:
                c.close(); return
            ln = c.recv(1)[0]
            name = c.recv(ln).decode(); port = int.from_bytes(c.recv(2), 'big')
            self.names.append(name)
            u = socket.create_connection((name, port), timeout=15)
            self.hits += 1
            c.sendall(b'\x05\x00\x00\x01' + b'\x00' * 6)
            socks = [c, u]
            while True:
                r, _, _ = select.select(socks, [], [], 20)
                if not r:
                    break
                for x in r:
                    d = x.recv(65536)
                    if not d:
                        raise EOFError
                    (u if x is c else c).sendall(d)
        except Exception:
            pass
        finally:
            try: c.close()
            except Exception: pass

    def stop(self):
        self.s.close()


sk = Socks(10808)
NR.PORTS = [10808]
NR.S.update(route=None, cfg_px='')
r = NR.discover(force=True)
ok(r is not None and r[0] == 'socks' and r[1] == 'socks5://127.0.0.1:10808', 'direct cut, only a SOCKS5 port -> found and used (%s)' % (r and r[2]))
ok(sk.hits >= 1 and 'generativelanguage.googleapis.com' in sk.names, 'the host NAME went to the VPN (no local DNS, no IPv6 leak)')
try:
    NR.open(urllib.request.Request(NR.PROBE), timeout=10)
except urllib.error.HTTPError as e:
    ok(e.code in (400, 403), 'a request through SOCKS5 gets Google\'s answer (HTTP %d)' % e.code)
c = NR.candidates('socks5://127.0.0.1:10808')
ok(c[0][0] == 'socks' and sum(1 for k in c if k[1] == 'socks5://127.0.0.1:10808') == 1, 'socks5:// in settings works (and is not tried twice)')
# the health row explains WHY each road failed
NR.PORTS = [10899]
NR.S.update(route=None)
NR.discover(force=True)
sm = NR.summary()
ok('وسط دست‌دادن TLS قطع شد' in sm and 'مستقیم' in sm, 'summary says why each road failed: %s' % sm[:120])
try:
    rows = UP.check()
    items = rows['items'] if isinstance(rows, dict) else rows
    g = [i for i in items if i['k'] == 'gnet']
    ok(g and g[0]['s'] == 'bad' and 'TLS' in g[0]['v'], 'health row (no road) shows the reasons, not only the generic text')
    ok(any(i['k'] == 'gdiag' and i['fix'] == 'net_diag' for i in items), 'health page has the «full network check» button')
except Exception as e:
    ok(False, 'health row: %r' % e)
# full diagnosis: direct cut, SOCKS works, a fake key -> the verdict names the cause in Persian
NR.PORTS = [10808]
d = NR.diagnose(['AIzaFAKE_KEY_FOR_TEST_000000000000000'], '')
V = '\n'.join(d['verdict'])
ok(d['ok'] and 'SOCKS5' in d['route'], 'diagnosis finds the SOCKS road (%s)' % d['route'])
ok('Proxifier' in V and 'v2rayN' in V, 'verdict: direct cut + VPN port works -> Proxifier does not tunnel Trilomo (and it is handled)')
ok(d['keys'] and d['keys'][0]['st'] in ('bad', 'location') and 'AIza…0000' == d['keys'][0]['key'], 'key tested separately, masked in the report: %s' % d['keys'])
ok('road direct ' in d['text'] and 'FAIL' in d['text'] and 'open local VPN ports: 10808=socks' in d['text'], 'technical part lists every road + what each port speaks')
ok('AIzaFAKE_KEY_FOR_TEST' not in d['text'], 'the full key never appears in the report')
sk.stop()
NR.PORTS = [10899]
d2 = NR.diagnose([], '')
ok(not d2['ok'] and 'مرورگر' in '\n'.join(d2['verdict']), 'no road at all -> verdict + the browser test link')
ok(os.path.isfile(os.path.join(HERE, 'tools', 'netcheck.py')) and os.path.isfile(os.path.join(HERE, 'Trilomo_NetCheck.bat')), 'double-click network check exists')
print('\n%d checks, %d failed' % (n[0], len(fails)))
sys.exit(1 if fails else 0)
