"""1.3.7 GapGPT robot Chrome, end to end in a real Chromium against a fake local GapGPT site (gapgpt.ir is never contacted):
login detection + token capture, model learning, test-chat cleanup, in-tab channel, typing fallback, 3 parallel, token renew.
Skips (passes) when Playwright / Chromium are not installed."""
import sys, os, glob
try:
    import playwright  # noqa
    import websockets  # noqa
    EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome')) or [''])[0]
except ImportError:
    EXE = ''
if not EXE:
    print('tgapweb: SKIP (no playwright/chromium here)'); sys.exit(0)
import asyncio, json, threading, time, sys, os, glob, tempfile, base64
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'core'))
import websockets, gapgpt as G, gapweb as GW
def jwt(exp, kind):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return b({'alg': 'HS256'}) + '.' + b({'exp': exp, 'token_type': kind}) + '.sigsigsigsig'
ACC, REF = jwt(time.time() + 3600, 'access'), jwt(time.time() + 9e5, 'refresh')
assert ACC.startswith('eyJ')
PAGE = """<!doctype html><html><body><textarea id=t></textarea><script>
function prof() { const a = localStorage.getItem('auth'); if (a) fetch('/api/v1/profile', {headers: {Authorization: 'Bearer ' + JSON.parse(a).access, 'X-Device-Id': 'DEV-123'}}); }
if (localStorage.getItem('auth')) prof();
setTimeout(() => { localStorage.setItem('auth', JSON.stringify({access: '%s', refresh: '%s'})); prof(); }, 1500);
function send(text, bot, mode) {
  const ws = new WebSocket('ws://127.0.0.1:8798/ws/salam');
  ws.onopen = () => ws.send(JSON.stringify({event: 'new_message', rid: 'site-' + Math.random(), version: 99, client_version: 'web-5',
     token: JSON.parse(localStorage.getItem('auth')).access, data: {device_kind: 'web', action: {type: 'text_message', version: 5, text, bot_name: bot, mode: mode, mode_extra: {reasoning_effort: 'high'}}}}));
  ws.onmessage = e => {};
}
if (location.search.includes('learn')) setTimeout(() => send('سلام', 'A-GEMINI', 'carbon'), 2500);
document.getElementById('t').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); send(e.target.value, 'A-GPT-6-ASTRA', ''); } });
</script></body></html>""" % (ACC, REF)
MODE = ['off']        # 1.3.10 device binding of the fake site: off | dev (Chrome's UA + X-Device-Id + cookie) | strict (only Chrome itself)
APIS = []
def device_ok(h, ws=False):
    if MODE[0] == 'off':
        return True
    if MODE[0] == 'never':
        return False
    ok = 'HeadlessChrome' in (h.get('User-Agent') or '') and 'sid=abc' in (h.get('Cookie') or '') and (ws or h.get('X-Device-Id') == 'DEV-123')
    if MODE[0] == 'strict':                                 # only a real browser sends these (the app never copies them)
        ok = ok and bool(h.get('Pragma') if ws else h.get('Sec-Fetch-Mode'))
    return ok
DENY = json.dumps({'detail': 'This session belongs to another device.', 'code': 'device_mismatch'}).encode()
class H(BaseHTTPRequestHandler):
    def api(self):
        ok = device_ok(self.headers)
        APIS.append((self.path, ok, 'Sec-Fetch-Mode' in self.headers))
        b = json.dumps({'subscription': {'subtype': 'pro'}, 'limits': {}}).encode() if ok else DENY
        self.send_response(200 if ok else 401); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0)); self.api()
    def do_GET(self):
        if self.path.startswith('/api/'):
            return self.api()
        b = PAGE.encode(); self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Set-Cookie', 'sid=abc; Path=/'); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', 8797), H).serve_forever, daemon=True).start()
SEEN = []
async def handler(ws):
    try:
        while True:
            msg = json.loads(await ws.recv()); SEEN.append(msg)
            if not device_ok(ws.request.headers, ws=True) or (MODE[0] != 'off' and msg.get('version') != 99):
                await ws.send(json.dumps({'event': 'error', 'data': json.loads(DENY)})); await ws.close(); return
            a = msg['data']['action']; chat = 'C-' + str(msg['rid'])[-6:]
            await ws.send(json.dumps({'event': 'ack_new_message', 'data': {'chat': {'token': chat}, 'message': {'token': 'M' + chat}, 'adv_messages_remaining': 77}}))
            out = 'echo: ' + a['text'][:40]
            await ws.send(json.dumps({'event': 'text_response_chunk', 'data': {'mtoken': 'M' + chat, 'block_id': 'b', 'text': out[:4], 'start_ind': 0}}))
            await asyncio.sleep(0.3)
            await ws.send(json.dumps({'event': 'new_message', 'data': {'message': {'token': 'M' + chat, 'chat_token': chat, 'completed_at': 1, 'response': [{'type': 'text', 'block_id': 'b', 'content': out}]}}}))
    except websockets.ConnectionClosed:
        pass
async def wsmain():
    async with websockets.serve(handler, '127.0.0.1', 8798):
        await asyncio.Future()
threading.Thread(target=lambda: asyncio.run(wsmain()), daemon=True).start(); time.sleep(0.8)

G.BASE = 'http://127.0.0.1:8797'; G.WS_URL = 'ws://127.0.0.1:8798/ws/salam'
exe = EXE
d = tempfile.mkdtemp()
cfg = {'gap_gap_s': 0.01, 'gap_chrome': exe, 'gap_chrome_args': ['--headless=new', '--no-sandbox'], 'gap_cdp_port': 9444}
g = G.GapGPT(cfg, d, log=lambda m: print('   ', m)); HTTP = []
g.http = lambda m, p, b, t: HTTP.append(p) or {}
g.web = GW.GapWeb(g, cfg, d, log=lambda m: print('   ', m))
# 1) login + learning (the fake site "logs in" after 1.5 s and sends one message with Gemini 4 Carbon)
G.BASE = 'http://127.0.0.1:8797'
orig = G.BASE
GW.GM.BASE = orig + '/?learn=1'   # open the learning page first
r = g.web.login(); print('login', r)
GW.GM.BASE = orig
for _ in range(30):
    time.sleep(1)
    if g.web.st['status'] == 'learning' and g.web.st['learned'] and g.web._learn_chats:
        break
print('status', g.web.st['status'], 'learned', g.web.st['learned'], 'chats', g.web._learn_chats, 'token', g.token_info()['state'], g.token_info()['refresh'])
r = g.web.learn_done(); print('learn_done', r['ok'], 'deleted', r['deleted'], HTTP, 'alive after close', g.web.alive())
assert r['ok'] and r['deleted'] == 1 and 'gemini-4-carbon' in r['learned']
assert next(m for m in g.models() if m['id'] == 'gemini-4-carbon')['ok']
mc = next(m for m in g.models() if m['id'] == 'gemini-4-carbon'); print('effort learned:', mc['efforts_site'], mc['eff_src'])
assert mc['efforts_site'] == ['high'] and mc['eff_src'] == 'site'      # 1.3.11: effort level seen on the site
# 2) socket path broken -> page transport (in-tab channel)
def broken(url): raise G.GapNet('GAP_NET', 'refused')
g.ws_factory = broken; HTTP.clear()
t0 = time.time(); res = g.ask('hello from page', 'gemini-4-carbon', timeout=60)
print('page ->', res['via'], repr(res['text']), HTTP, '%.1fs' % (time.time() - t0))
assert res['via'] == 'page' and res['text'] == 'echo: hello from page' and SEEN[-1]['data']['action']['mode'] == 'carbon'
assert SEEN[-1]['token'] == ACC and SEEN[-1]['data']['action']['enable_user_memory'] is False
# 3) ui transport directly (type + Enter, answer read from the page frames)
coll = G.Collector(); pl = G.build_payload('typed message', g.model('gemini-4-carbon'), ACC)
r = g.web.run(pl, coll, time.time() + 40, 'ui'); print('ui ->', r, repr(coll.text()), coll.chat)
assert r == 'done' and coll.text() == 'echo: typed message' and coll.chat
# 4) 3 in parallel through the tab
outs = []
ths = [threading.Thread(target=lambda i=i: outs.append(g.ask('par %d' % i, 'gemini-4-carbon', timeout=60)['text'])) for i in range(4)]
[t.start() for t in ths]; [t.join() for t in ths]; print('parallel', sorted(outs))
assert sorted(outs) == ['echo: par %d' % i for i in range(4)]
# 5) renew tokens from the profile (hidden)
assert g.web.renew_tokens()['access'] == ACC; print('renew ok')
# 6) 1.3.10 «This session belongs to another device»: GapGPT binds the login to the Chrome it was made in
dv = g.device(); print('device learned at login:', sorted(dv), dv.get('frame'), dv.get('data_extra'), dv.get('action'))
assert 'HeadlessChrome' in dv['ua'] and dv['frame'] == {'version': 99, 'client_version': 'web-5'} and dv['data_extra'] == {'device_kind': 'web'}
assert dv['action'] == {'version': 5} and 'sid=abc' in dv['cookie']
keep = {k: dv[k] for k in ('frame', 'action', 'data_extra')}                 # identity gone (= the user's 1.3.9 state), message shape kept
json.dump(keep, open(g.dev_p, 'w')); g.web._dev = {}; g._dev_try = 0; g.http = None; MODE[0] = 'dev'; APIS.clear()
h0 = g._hdrs('T'); assert h0['User-Agent'] != G.UA and 'Chrome/' in h0['User-Agent'] and h0['Authorization'] == 'Bearer T'
try:
    g._http1('GET', '/api/v1/profile', token=ACC); raise SystemExit('should be refused')
except G.GapAuth as e:
    assert e.code == 'GAP_DEVICE' and 'another device' in e.detail and 'دستگاه دیگری' in g.err_fa(e)
    print('  ok refused without the device:', e.code)
pr = g.profile(); print('profile ->', pr['plan'], '| via', g._via, '| api calls', APIS)
assert pr['plan'] == 'pro' and g._via.startswith('app, after learning') and APIS[-1] == ('/api/v1/profile', True, False)
dv = g.device(); assert dv['headers'].get('x-device-id') == 'DEV-123' and dv['auth_scheme'] == 'Bearer' and 'HeadlessChrome' in dv['ua']
print('  ok device learned from the robot Chrome; the app itself now passes (not through Chrome)')
# the app's own chat channel now also passes (UA + cookie in the handshake, message version 99 + client fields)
g.ws_factory = None; SEEN.clear()
res = g.ask('hello device', 'gemini-4-carbon', timeout=60); print('ws ->', res['via'], repr(res['text']))
assert res['via'] == 'ws' and res['text'] == 'echo: hello device'
m = SEEN[-1]; assert m['version'] == 99 and m['client_version'] == 'web-5' and m['data']['device_kind'] == 'web' and m['data']['action']['version'] == 5
print('  ok own channel: version / client fields copied from the site')
# strict: nothing the app sends itself is accepted -> HTTP and chat go through the robot Chrome
MODE[0] = 'strict'; APIS.clear(); g._dev_try = 0
pr = g.profile(); print('strict profile ->', pr['plan'], '| via', g._via, APIS)
assert pr['plan'] == 'pro' and g._via.startswith('chrome') and APIS[-1] == ('/api/v1/profile', True, True)
res = g.ask('hello strict', 'gemini-4-carbon', timeout=90); print('strict ask ->', res['via'], repr(res['text']))
assert res['via'] == 'page' and res['text'] == 'echo: hello strict'
# a refusal everywhere ends as a login problem (GAP_DEVICE), never as «GapGPT خطا داد»
MODE[0] = 'never'; g._dev_try = 0
try:
    g.ask('nobody passes', 'gemini-4-carbon', timeout=60); raise SystemExit('should fail')
except G.GapAuth as e:
    print('  never ->', e.code, e.detail[:160]); assert e.code == 'GAP_DEVICE' and 'ws:' in e.detail and 'page:' in e.detail
MODE[0] = 'strict'
d2 = g.diagnose(); print(d2['text'])
st = {x['k']: x for x in d2['steps']}
assert st['device']['ok'] and 'x-device-id' in st['device']['info'] and 'sid' in st['device']['info'] and 'abc' not in d2['text']
assert st['profile']['ok'] and 'via chrome' in st['profile']['info'] and 'Chrome' in d2['verdict']
# collector: the error event is a login problem, not «GapGPT خطا داد»
c = G.Collector(); assert c.feed({'event': 'error', 'data': json.loads(DENY)}) == 'auth' and G.is_device_err(c.error)
MODE[0] = 'off'
g.web._close_chrome(); assert not g.web.alive(); print('closed'); print('tgapweb: 17/17 OK (learn, effort, cleanup, page, ui, parallel, renew, device: learn, refuse, sync, own http, own ws, strict http, strict chat, diagnose, close)')
