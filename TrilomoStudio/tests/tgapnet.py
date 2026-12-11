"""1.3.9 GapGPT network layer, live against local fake servers (gapgpt.ir is never contacted):
direct -> app proxy fallback, certificate errors (default -> truststore -> certifi), a server that closes the chat channel
with a code, a refused handshake, the «🩺 عیب‌یابی» report (never contains the token) and the Persian reason with details.
Needs the 'websockets' package (fake chat server); prints SKIP and exits 0 without it."""
import sys, os, json, time, base64, tempfile, threading, socket, subprocess, select, asyncio, http.server, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))
try:
    import websockets.asyncio.server as WSS
    from websockets.http11 import Response
    from websockets.datastructures import Headers
    __import__('websocket')     # websocket-client, the app's own client
except Exception as e:
    print('tgapnet: SKIP (%s)' % e)
    sys.exit(0)
import gapgpt as G

n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1
    print('  ok', m)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close()
    return p


def jwt(exp, kind='access'):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return b({'alg': 'HS256'}) + '.' + b({'exp': exp, 'token_type': kind, 'user_id': 7}) + '.' + 'sig' * 6


tmp = tempfile.mkdtemp(prefix='tgapnet_')
P_HTTP, P_HTTPS, P_WS, P_PX = free_port(), free_port(), free_port(), free_port()
HITS = {'proxy': 0}


# ---------------------------------------------------------------- fake site (REST)
class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _j(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Server', 'FakeArvan')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == '/api/v1/profile':
            return self._j(200, {'subscription': {'subtype': 'P'}, 'limits': {'message_limited': False}})
        return self._j(200, {'page': 'home'})

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        return self._j(200, {})


class TS(http.server.ThreadingHTTPServer):
    daemon_threads = True


threading.Thread(target=TS(('127.0.0.1', P_HTTP), Site).serve_forever, daemon=True).start()

# self-signed HTTPS twin (certificate checks must fail in all three modes)
have_ssl = False
try:
    import ssl
    crt, key = os.path.join(tmp, 'c.pem'), os.path.join(tmp, 'k.pem')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', crt, '-days', '2',
                    '-subj', '/CN=127.0.0.1'], capture_output=True, timeout=60, check=True)
    hs = TS(('127.0.0.1', P_HTTPS), Site)
    cx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); cx.load_cert_chain(crt, key)
    hs.socket = cx.wrap_socket(hs.socket, server_side=True)
    threading.Thread(target=hs.serve_forever, daemon=True).start()
    have_ssl = True
except Exception as e:
    print('  (no openssl: certificate checks skipped: %s)' % e)


# ---------------------------------------------------------------- fake chat channel
async def chat(ws):
    path = ws.request.path
    async for raw in ws:
        m = json.loads(raw)
        if path.startswith('/ws/close'):
            await ws.close(4001, 'bad version')
            return
        ok_tok = m.get('token', '').count('.') == 2
        await ws.send(json.dumps({'event': 'ack_new_message', 'data': {'chat': {'token': 'CH'}, 'message': {'token': 'M'},
                                                                       'adv_messages_remaining': 150}}))
        await ws.send(json.dumps({'event': 'new_message', 'data': {'message': {
            'token': 'M', 'chat_token': 'CH', 'completed_at': 't',
            'response': [{'type': 'text', 'content': 'pong' if ok_tok else 'no token'}]}}}))


def gate(conn, req):
    if req.path.startswith('/ws/deny'):
        return Response(403, 'Forbidden', Headers([('Content-Length', '6')]), b'denied')
    return None


def ws_main():
    async def go():
        async with WSS.serve(chat, '127.0.0.1', P_WS, process_request=gate):
            await asyncio.Future()
    asyncio.run(go())


threading.Thread(target=ws_main, daemon=True).start()


# ---------------------------------------------------------------- tiny proxy: resolves gapgpt.test itself (direct cannot)
def pipe(a, b):
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 30)
            if not r:
                break
            for s in r:
                d = s.recv(65536)
                if not d:
                    return
                (b if s is a else a).sendall(d)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.close()
            except OSError:
                pass


def px_client(c):
    try:
        head = b''
        while b'\r\n\r\n' not in head:
            d = c.recv(4096)
            if not d:
                return c.close()
            head += d
        line = head.split(b'\r\n', 1)[0].decode()
        meth, target, _ = line.split(' ', 2)
        HITS['proxy'] += 1
        if meth == 'CONNECT':
            h, p = target.rsplit(':', 1)
            up = socket.create_connection(('127.0.0.1' if h == 'gapgpt.test' else h, int(p)), timeout=10)
            c.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            rest = head.split(b'\r\n\r\n', 1)[1]
            if rest:
                up.sendall(rest)
            return pipe(c, up)
        u = urllib.parse.urlparse(target)
        up = socket.create_connection(('127.0.0.1' if u.hostname == 'gapgpt.test' else u.hostname, u.port or 80), timeout=10)
        path = (u.path or '/') + ('?' + u.query if u.query else '')
        up.sendall(head.replace(target.encode(), path.encode(), 1))
        pipe(c, up)
    except Exception:
        try:
            c.close()
        except OSError:
            pass


def px_main():
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', P_PX)); s.listen(20)
    while True:
        c, _ = s.accept()
        threading.Thread(target=px_client, args=(c,), daemon=True).start()


threading.Thread(target=px_main, daemon=True).start()
time.sleep(0.8)


def mk(cfg=None):
    g = G.GapGPT(dict({'gap_gap_s': 0.01, 'gap_connect_s': 4}, **(cfg or {})), tempfile.mkdtemp(dir=tmp), log=lambda *a: None)
    g.tokens.save(jwt(time.time() + 3600), jwt(time.time() + 9e5, 'refresh'), 'test')
    return g


def reset(g):
    g._put(cool_until=0, fails=0)


def code_of(fn):
    try:
        fn()
    except G.GapError as e:
        return e
    return None


# ---------------------------------------------------------------- 1. everything fine
G.BASE, G.WS_URL = 'http://127.0.0.1:%d' % P_HTTP, 'ws://127.0.0.1:%d/ws/salam' % P_WS
g = mk()
r = g.ask('Reply pong', 'gemini-4-carbon')
ok(r['text'] == 'pong' and r['via'] == 'ws', 'real websocket-client + urllib against the fake site: answer arrives')
ok((g._state().get('net') or {}).get('route') == 'direct', 'the way that worked is remembered (direct)')
d = g.diagnose()
ks = {x['k']: x['ok'] for x in d['steps']}
ok(d['ok'] and ks.get('dns') and ks.get('tcp') and ks.get('https_direct') and ks.get('token') and ks.get('profile') and ks.get('ws'),
   'diagnosis: dns, tcp, site, token, profile, chat channel all OK')
tok = g.tokens.load()['access']
ok(tok not in d['text'] and tok.split('.')[1] not in json.dumps(d) and 'channel open' in d['text'], 'diagnosis text never contains the token')
ok(os.path.exists(os.path.join(g.data, 'gapgpt_diag.txt')) and not ks.get('chrome'), 'report saved; Chrome backup reported as not set up')

# ---------------------------------------------------------------- 2. server closes the channel with a code
G.WS_URL = 'ws://127.0.0.1:%d/ws/close' % P_WS
reset(g)
e = code_of(lambda: g.ask('x', 'gemini-4-carbon'))
ok(e is not None and e.code == 'GAP_REJECT' and '4001 bad version' in e.detail and 'chrome: backup not set up' in e.detail,
   'channel closed before accepting -> GAP_REJECT with the close code + note about Chrome backup')
fa = G.GapGPT.err_fa(e)
ok('نپذیرفت' in fa and '4001' in fa, 'Persian reason carries the technical detail: ' + fa[:70])

# ---------------------------------------------------------------- 3. handshake refused
G.WS_URL = 'ws://127.0.0.1:%d/ws/deny' % P_WS
reset(g)
e = code_of(lambda: g.ask('x', 'gemini-4-carbon'))
ok(e is not None and e.code == 'GAP_WS_HTTP' and 'HTTP 403' in e.detail, 'refused handshake -> GAP_WS_HTTP with HTTP 403')
d = g.diagnose()
ok(not d['ok'] and [x for x in d['steps'] if x['k'] == 'ws'][0]['ok'] is False and 'HTTP 403' in d['text'], 'diagnosis points at the chat channel (403)')

# ---------------------------------------------------------------- 4. certificate not trusted
if have_ssl:
    G.BASE = 'https://127.0.0.1:%d' % P_HTTPS
    g4 = mk()
    e = code_of(g4.profile)
    ok(e is not None and e.code == 'GAP_CERT' and 'default' in e.detail and 'certifi' in e.detail,
       'self-signed site -> GAP_CERT after trying default, truststore and certifi')
    d = g4.diagnose()
    ok([x for x in d['steps'] if x['k'] == 'tls'][0]['ok'] is False and 'CERTIFICATE_VERIFY_FAILED' in d['text'].upper(), 'diagnosis: tls step shows the certificate error')

# ---------------------------------------------------------------- 5. direct impossible, the app's proxy works
G.BASE, G.WS_URL = 'http://gapgpt.test:%d' % P_HTTP, 'ws://gapgpt.test:%d/ws/salam' % P_WS
g5 = mk({'proxy': 'http://127.0.0.1:%d' % P_PX})
h0 = HITS['proxy']
r = g5.ask('Reply pong', 'claude-opus-5.5')
ok(r['text'] == 'pong' and HITS['proxy'] > h0 and (g5._state().get('net') or {}).get('route') == 'proxy',
   'direct fails (DNS) -> same request through the app proxy works, and that way is remembered')
t0 = time.time(); r = g5.ask('Reply pong', 'claude-opus-5.5')
ok(r['text'] == 'pong', 'next request goes the remembered way first (%.1f s)' % (time.time() - t0))
d = g5.diagnose()
ok(any(x['k'] == 'https_proxy' and x['ok'] for x in d['steps']) and 'پراکسی' in d['verdict'], 'diagnosis: direct broken, proxy fine -> verdict says the app uses the proxy')

# ---------------------------------------------------------------- 6. nothing works
g6 = mk({'proxy': 'http://127.0.0.1:%d' % free_port()})
e = code_of(g6.profile)
ok(e is not None and e.code in ('GAP_DNS', 'GAP_NET') and 'direct/' in e.detail and 'proxy/' in e.detail, 'no way works -> both ways listed in the detail (%s)' % e.code)

print('tgapnet: %d/%d OK' % (n, n))
sys.stdout.flush()
os._exit(0)                 # server threads are daemons; do not wait for them
