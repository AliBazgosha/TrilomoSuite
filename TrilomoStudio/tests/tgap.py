"""1.3.7/1.3.8 GapGPT: parser, payload, rules (3 parallel, no Fable, delete chats, memory off, stop at limit), token renew,
REST recovery, Chrome fallback order and the hook in Web.gemini. gapgpt.ir is never contacted: socket + HTTP are mocked."""
import sys, os, json, time, base64, tempfile, threading, io, urllib.error
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import gapgpt as G
import websearch as WS

n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1
    print('  ok', m)


def jwt(exp, kind='access'):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return 'eyJ' + b({'alg': 'HS256'})[3:] + '.' + b({'exp': exp, 'token_type': kind, 'user_id': 7}) + '.' + 'sig_abcdefgh123'


# ---------------------------------------------------------------- pure helpers
ok(G.is_banned('claude-fable-5.2') and G.is_banned('x', 'Fable-5.1') and not G.is_banned('claude-opus-5.5'), 'Fable detected anywhere')
ok(all(not G.is_banned(m['id'], m['name'], m['mode']) for m in G.MODELS), 'no Fable in the catalog')
t1 = jwt(time.time() + 3600)
ok(abs(G.jwt_exp(t1) - (time.time() + 3600)) < 5, 'jwt exp read')
a, r = G.classify_jwts(['junk', 'x=' + t1 + ';', json.dumps({'refresh': jwt(time.time() + 9e5, 'refresh')})])
ok(a == t1 and G.jwt_payload(r)['token_type'] == 'refresh', 'access/refresh found in storage strings')
now = 1_800_000_000
ok(G.parse_when(now + 60, now) == now + 60 and G.parse_when((now + 60) * 1000, now) == now + 60, 'next_message_time epoch s / ms')
ok(G.parse_when(900, now) == now + 900, 'small number = seconds from now')
ok(abs(G.parse_when('2026-11-25T18:00:00+03:30') - 1795617000) < 2, 'ISO time')
ok(G.parse_when('2026-11-25T18:00:00') == G.parse_when('2026-11-25T18:00:00+03:30'), 'naive time = Tehran')
ok(G.parse_json('```json\n{"a": 1}\n```') == {'a': 1} and G.parse_json('Sure! {"b": [1]} done') == {'b': [1]}, 'JSON from fences / prose')
try:
    G.parse_json('no json here'); ok(False, 'bad json')
except G.GapError as e:
    ok(e.code == 'GAP_BAD_JSON', 'bad JSON -> GapError (fallback)')
ok(G.clean_text('<thinking>plan</thinking>Answer') == 'Answer', 'thinking stripped')

# ---------------------------------------------------------------- payload = memory off, no files, exact shape
m = {'id': 'gemini-4-carbon', 'name': 'Gemini 4 Carbon', 'bot': 'A-GEMINI', 'mode': 'carbon'}
p = G.build_payload('hello', m, 'TOK')
ok(p['event'] == 'new_message' and p['version'] == 98 and p['token'] == 'TOK' and len(p['rid']) == 36, 'payload envelope')
ac = p['data']['action']
ok(ac['enable_user_memory'] is False and p['data']['enable_user_memory'] is False, 'memory off at both levels')
ok(ac['file_tokens'] == [] and ac['allow_downgrade'] is False and ac['chat_token'] == '' and p['data']['chat_token'] == '', 'no files, no downgrade, always a new chat')
ok(ac['mode_extra'] == {'model_mode': 'carbon', 'model_routing_preference': 'carbon', 'selected_simplified_model': 'A-GEMINI', 'routed_chat_model': 'A-GEMINI'}, 'mode_extra for a mode')
ok(G.build_payload('x', {'bot': 'A-GPT-6-ASTRA', 'mode': ''}, 't')['data']['action']['mode_extra'] == {}, 'no mode -> empty mode_extra')

# ---------------------------------------------------------------- collector
C = G.Collector()
ok(C.feed({'event': 'text_response_chunk', 'data': {'text': 'early'}}) is None, 'chunks before ack ignored')
ok(C.feed({'event': 'ack_new_message', 'data': {'chat': {'token': 'CH1'}, 'message': {'token': 'M1'}, 'adv_messages_remaining': 250}}) == 'ack', 'ack')
ok(C.chat == 'CH1' and C.mtoken == 'M1' and C.remaining == 250, 'ack fields')
C.feed({'event': 'text_response_chunk', 'data': {'mtoken': 'M1', 'block_id': 'b', 'text': 'Hello ', 'start_ind': 0}})
C.feed({'event': 'text_response_chunk', 'data': {'mtoken': 'M1', 'block_id': 'b', 'text': 'world', 'start_ind': 6}})
C.feed({'event': 'text_response_chunk', 'data': {'mtoken': 'M1', 'block_id': 'b', 'text': 'Hello', 'start_ind': 0}})
C.feed({'event': 'text_response_chunk', 'data': {'mtoken': 'OTHER', 'block_id': 'b', 'text': 'XXX', 'start_ind': 0}})
ok(C.text() == 'Hello world', 'chunks merged, re-sent chunk never shrinks, other message ignored: %r' % C.text())
ok(C.feed({'event': 'new_message', 'data': {'message': {'token': 'M1', 'response': [{'type': 'reasoning', 'content': 'r'}, {'type': 'text', 'block_id': 'b', 'content': 'Hello world!'}], 'status': 'completed'}}}) == 'done', 'snapshot completes')
ok(C.text() == 'Hello world!' and C.reasoning == 'r', 'snapshot text + reasoning')
C2 = G.Collector()
ok(C2.feed({'event': 'ack_new_message', 'data': {'status': 'message_limit', 'next_message_time': 123, 'message': 'wait'}}) == 'limit' and C2.limit['next'] == 123, 'message_limit')
ok(G.Collector().feed({'event': 'ack_new_message', 'data': {'status': 'quota_exceeded'}}) == 'limit', 'quota_exceeded')
C3 = G.Collector()
ok(C3.feed({'event': 'ack_new_message', 'data': {'status': 'token_limit'}}) == 'error' and C3.error == 'GAP_TOO_LONG', 'token_limit')
ok(G.Collector().feed({'event': 'ack_new_message', 'data': {'status': 'token_expired'}}) == 'auth', 'auth status')
C4 = G.Collector(); C4.feed({'event': 'ack_new_message', 'data': {'chat_token': 'C'}})
ok(C4.feed({'event': 'new_message', 'data': {'message': {'token': 'Z', 'chat_token': 'C', 'response': [{'type': 'loading', 'icon': 'error', 'caption': 'boom'}]}}}) == 'error' and C4.error == 'boom', 'error card')

# ---------------------------------------------------------------- client with mocks
tmp = tempfile.mkdtemp()


class FakeWS:
    live = 0; peak = 0; lock = threading.Lock(); opened = 0

    def __init__(self, script, delay=0.0, sent=None):
        self.script, self.delay, self.sent = list(script), delay, sent if sent is not None else []
        with FakeWS.lock:
            FakeWS.live += 1; FakeWS.opened += 1; FakeWS.peak = max(FakeWS.peak, FakeWS.live)
        self.closed = False

    def send(self, s):
        self.sent.append(json.loads(s))

    def settimeout(self, t):
        pass

    def recv(self):
        if self.delay:
            time.sleep(self.delay)
        if not self.script:
            raise TimeoutError('timed out')
        x = self.script.pop(0)
        if isinstance(x, Exception):
            raise x
        return json.dumps(x) if isinstance(x, dict) else x

    def close(self):
        if not self.closed:
            self.closed = True
            with FakeWS.lock:
                FakeWS.live -= 1


def reply(chat, text, remaining=200, mt='M'):
    return [{'event': 'ack_new_message', 'data': {'chat': {'token': chat}, 'message': {'token': mt}, 'adv_messages_remaining': remaining}},
            {'event': 'text_response_chunk', 'data': {'mtoken': mt, 'text': text[:5], 'start_ind': 0}},
            {'event': 'new_message', 'data': {'message': {'token': mt, 'chat_token': chat, 'completed_at': 't',
                                                          'response': [{'type': 'text', 'content': text}]}}}]


HTTP = []


def mk(cfg=None, script_fn=None, http=None):
    d = tempfile.mkdtemp(dir=tmp)
    c = dict({'gap_gap_s': 0.01}, **(cfg or {}))
    g = G.GapGPT(c, d, log=lambda *a: None)
    g.sleep = lambda s: None
    sent = []
    g.sent = sent
    g.ws_factory = lambda url: FakeWS(script_fn(), sent=sent) if script_fn else FakeWS([])

    def h(method, path, body, token):
        HTTP.append((method, path, body, token))
        if http:
            return http(method, path, body, token)
        return {}
    g.http = h
    g.tokens.save(jwt(time.time() + 3600), jwt(time.time() + 9e5, 'refresh'), 'test')
    return g


ok(not os.path.relpath(mk().tokens.p, ROOT).startswith('core') and mk().tokens.p.startswith(tmp), 'token stored in the data home, not the app folder')
g = mk(script_fn=lambda: reply('CHAT1', 'The answer text'))
HTTP.clear()
res = g.ask('write it', 'gemini-4-carbon')
ok(res['text'] == 'The answer text' and res['via'] == 'ws' and res['name'] == 'Gemini 4 Carbon', 'happy path over the chat channel')
ok(('POST', '/api/v1/delete_chat/CHAT1', {'deleted': True}) == HTTP[-1][:3], 'the chat is deleted right after the job')
ok([h for h in HTTP if 'delete_chat' in h[1]] == [HTTP[-1]], 'only the chat the app created is deleted')
ok(g.sent[0]['data']['action']['bot_name'] == 'A-GEMINI' and g.sent[0]['data']['action']['mode'] == 'carbon', 'right model sent')
ok(g.status()['today'].get('gemini-4-carbon') == 1 and g.status()['remaining'] == 200, 'usage + remaining counted')

g = mk(script_fn=lambda: reply('CJ', 'Here you go:\n```json\n{"lines": [1, 2]}\n```'))
r = g.ask('json pls', 'claude-opus-5.5', json_mode=True)
ok(r['data'] == {'lines': [1, 2]} and 'Return ONLY the JSON' in g.sent[0]['data']['action']['text'], 'json mode: asks for JSON, parses it')

for bad in ('claude-fable-5.2', 'fable'):
    try:
        g.ask('x', bad); ok(False, 'fable')
    except G.GapError as e:
        ok(e.code == 'GAP_FABLE', 'Fable refused: ' + bad)
g.cfg['gap_routes'] = {}
g.set_routes({'script': 'claude-fable-5.2', 'director': 'claude-opus-5.5', 'qa': 'claude-opus-5.5'})
ok(g.routes()['script'] == 'gemini-4-carbon' and g.routes()['director'] == 'claude-opus-5.5' and 'qa' not in g.routes(), 'routes: Fable rejected, light tasks never routed')
g.learn('A-CLAUDE', 'fable-5.2')
ok(not any('fable' in x['id'] for x in g.models()), 'learning never adds Fable')
mid = g.learn('A-KIMI', 'k3')
ok(any(x['id'] == mid and x['ok'] for x in g.models()), 'learned new model appears')
g.learn('A-GEMINI', 'carbon')
ok(next(x for x in g.models() if x['id'] == 'gemini-4-carbon')['ok'], 'learned pair confirms a catalog model')
ok(g.model_for('qa') == '' and g.model_for('script') == 'gemini-4-carbon' and g.model_for('ideas') == 'gpt-6.2-astra', 'heavy on by default, ideas on too (1.5.12), light never')
g.cfg['gap_on'] = False
ok(g.model_for('script') == '', 'switch off -> nothing routed')

# limit -> stop until GapGPT's time, never retried around
until = time.time() + 5400
g = mk(script_fn=lambda: [{'event': 'ack_new_message', 'data': {'status': 'message_limit', 'next_message_time': until, 'message': 'سقف'}}])
try:
    g.ask('x', 'gemini-4-carbon'); ok(False, 'limit')
except G.GapLimit:
    ok(abs(g.status()['blocked_until'] - until) < 2, 'limit -> paused until next_message_time')
FakeWS.opened = 0
try:
    g.ask('x', 'gemini-4-carbon'); ok(False, 'blocked')
except G.GapLimit as e:
    ok(e.code == 'GAP_BLOCKED' and FakeWS.opened == 0, 'while paused nothing is sent')
ok(len(g.sent) == 1, 'no second model / retry after a limit')

# reserve for the user's own messages
g = mk({'gap_reserve': 20}, script_fn=lambda: reply('CR', 'fine', remaining=12))
ok(g.ask('x', 'gemini-4-carbon')['text'] == 'fine' and g.status()['blocked'], 'reserve reached -> answer kept, then paused')

# token renew
g = mk(script_fn=lambda: reply('CT', 'ok'), http=lambda m_, p_, b_, t_: {'access': NEW} if p_.endswith('token/refresh') else {})
NEW = jwt(time.time() + 7200)
g.tokens.save(jwt(time.time() - 10), jwt(time.time() + 9e5, 'refresh'))
ok(g.token_info()['state'] == 'renew', 'expired access + valid refresh = renew')
HTTP.clear(); g.ask('x', 'gemini-4-carbon')
ok(HTTP[0][1] == '/api/v1/token/refresh' and g.sent[0]['token'] == NEW and g.tokens.load()['access'] == NEW, 'token renewed before sending')
g.tokens.clear()
try:
    g.ask('x', 'gemini-4-carbon'); ok(False, 'login')
except G.GapAuth as e:
    ok(e.code == 'GAP_LOGIN', 'no token -> GAP_LOGIN (Gemini takes over)')

# socket drops after ack -> REST recovery (no second send)
def drop():
    return [reply('CD', '')[0], {'event': 'text_response_chunk', 'data': {'mtoken': 'M', 'text': 'part', 'start_ind': 0}}, ConnectionResetError('reset')]


snap = {'messages': [{'token': 'M', 'completed_at': 'x', 'response': [{'type': 'text', 'content': 'partial and the rest'}]}]}
g = mk(script_fn=drop, http=lambda m_, p_, b_, t_: snap if 'get_chat' in p_ else {})
FakeWS.opened = 0
r = g.ask('x', 'gemini-4-carbon')
ok(r['text'] == 'partial and the rest' and FakeWS.opened == 1, 'socket drop after ack -> finished from the chat, not resent')

# delete failure -> queued and retried later
fail = {'on': True}


def http_del(m_, p_, b_, t_):
    if 'delete_chat' in p_ and fail['on']:
        raise G.GapNet('GAP_NET', 'down')
    return {}


g = mk(script_fn=lambda: reply('CQ', 'ok'), http=http_del)
g.ask('x', 'gemini-4-carbon'); time.sleep(0.05)
ok(g.status()['pending_delete'] == 1, 'failed delete is queued')
fail['on'] = False
ok(g.flush_pending() == 1 and g.status()['pending_delete'] == 0, 'queued chat deleted later')

# 3 at the same time, never more (and fewer when set)
for par, want in ((None, 3), (2, 2)):
    FakeWS.peak = 0; FakeWS.live = 0
    g = mk({'gap_parallel': par} if par else {}, script_fn=lambda: reply('CP', 'ok'))
    g.ws_factory = lambda url: FakeWS(reply('CP', 'ok'), delay=0.03)
    ths = [threading.Thread(target=lambda: g.ask('x', 'gemini-4-carbon')) for _ in range(8)]
    [t.start() for t in ths]; [t.join() for t in ths]
    ok(FakeWS.peak == want, 'peak parallel chats = %d (want %d)' % (FakeWS.peak, want))
g.cfg['gap_parallel'] = 9
ok(g.parallel() == 3, 'config can never raise it above 3')

# network failures: Chrome fallback order, then cool-down
class FakeWeb:
    def __init__(self, ans):
        self.calls, self.ans = [], ans

    def has_profile(self):
        return True

    def state(self):
        return {'available': True}

    def run(self, payload, coll, deadline, transport):
        self.calls.append(transport)
        if transport in self.ans:
            for x in reply('CW', 'from chrome'):
                coll.feed(x)
            return 'done'
        raise G.GapNet('GAP_NET', 'page broke')


def broken(url):
    raise G.GapNet('GAP_NET', 'refused')


g = mk(); g.ws_factory = broken; g.web = FakeWeb({'ui'})
r = g.ask('x', 'gemini-4-carbon')
ok(r['via'] == 'ui' and g.web.calls == ['page', 'ui'], 'socket broken -> Chrome tab channel -> Chrome typing')
ok(HTTP[-1][1] == '/api/v1/delete_chat/CW', 'Chrome chat deleted too')
g.cfg['gap_browser'] = False; g.web.calls = []
try:
    g.ask('x', 'gemini-4-carbon'); ok(False, 'x')
except G.GapNet:
    ok(g.web.calls == [], 'Chrome fallback can be switched off')
for _ in range(2):
    try:
        g.ask('x', 'gemini-4-carbon')
    except G.GapNet as e:
        assert e.code != 'GAP_COOL'
try:
    g.ask('x', 'gemini-4-carbon'); ok(False, 'cool')
except G.GapNet as e:
    ok(e.code == 'GAP_COOL', '3 network failures in a row -> 10 min rest')

# ---------------------------------------------------------------- hook in Web.gemini
wd = tempfile.mkdtemp(dir=tmp)
wcfg = {'free_only': True, 'nim_fallback': False}
W = WS.Web(wcfg, wd)
W.gemini_keys = lambda: ['AIzaFAKE1']
W.key = lambda nm: ''
gcalls = []


def fake_post(url, body, hdr, timeout=90):
    gcalls.append(url.split('/models/')[1].split(':')[0])
    return {'candidates': [{'content': {'parts': [{'text': '{"from": "gemini"}'}]}}]}


W._post = fake_post
g = mk(script_fn=lambda: reply('CH', '{"from": "gapgpt"}'))
W.gap = g
with WS.task_scope('script'):
    out = W.gemini([{'text': 'write'}])
ok(out == {'from': 'gapgpt'} and not gcalls and W.last_used['model'] == 'GapGPT · Gemini 4 Carbon', 'heavy task -> GapGPT first, Gemini not called')
with WS.task_scope('qa'):
    out = W.gemini([{'text': 'judge'}])
ok(out == {'from': 'gemini'} and len(gcalls) == 1, 'light task stays on Gemini')
with WS.task_scope('script'):
    out = W.gemini([{'text': 'look'}, {'inline_data': {'mime_type': 'image/png', 'data': 'AA=='}}])
ok(out == {'from': 'gemini'} and len(gcalls) == 2, 'images never go to GapGPT')
g.ws_factory = broken; g.web = None
with WS.task_scope('script'):
    out = W.gemini([{'text': 'write'}])
ok(out == {'from': 'gemini'} and 'refused' in W.gap_last.get('err', ''), 'GapGPT down -> Gemini answers, error kept for the UI')
wcfg['model_routes'] = {'script': {'chain': [], 'cap': 1, 'nim': True}}
ok(W.task_used('script') == 2 and W.task_usage()['tasks']['script'].get('gapgpt/gemini-4-carbon') == 1, 'GapGPT answers are counted but not against the Gemini cap')
ok(W.routes_info()[[t['id'] for t in WS.TASKS].index('script')]['gap'] == 'gemini-4-carbon', 'models table shows the GapGPT model')

# ---------------------------------------------------------------- wiring (static)
eng = open(os.path.join(ROOT, 'core', 'engine.py'), encoding='utf-8').read()
ok('WEB.gap = GAP' in eng and "'/api/gap/'" in eng and 'gap_save(j.get(\'gap\'))' in eng, 'engine wires GapGPT + routes + save')
ok("p.startswith('/api/gap/')" in open(os.path.join(ROOT, 'trilomo.py'), encoding='utf-8').read(), 'app forwards /api/gap/*')
js = open(os.path.join(ROOT, 'web', 'models.js'), encoding='utf-8').read()
ok('تست اتصال' in js and "data-ga=\"login\"" in js and 'mdGapCollect' in js, 'settings: switch, models, test, login')
ok('websocket-client' in open(os.path.join(ROOT, 'requirements.txt'), encoding='utf-8').read(), 'requirements has websocket-client')
gw = open(os.path.join(ROOT, 'core', 'gapweb.py'), encoding='utf-8').read()
ok("'gap_chrome'" in gw and '--no-proxy-server' in gw and '--window-position=-32000,-32000' in gw, 'robot Chrome: own profile, direct, off-screen')
# ---------------------------------------------------------------- 1.3.8: model picked on the page + «انجام شد با: …»
g2 = mk(script_fn=lambda: reply('CH2', '{"from": "gapgpt"}'))
ok(g2.model_for('script') == 'gemini-4-carbon' and g2.model_for('script', 'claude-opus-5.5') == 'claude-opus-5.5', 'page pick overrides the settings model')
ok(g2.model_for('script', 'off') == '' and g2.model_for('qa', 'claude-opus-5.5') == '', "pick 'off' = only Gemini; light tasks never use a pick")
ok(g2.model_for('jokes', 'claude-opus-5.5') == 'claude-opus-5.5', 'explicit page pick enables an optional task even when its saved route is off')
ok(g2.model_for('ideas', 'gemini-4-carbon') == 'gemini-4-carbon', 'the idea page selection reaches GapGPT even if ideas route is blank')
ok(g2.model_for('script', 'claude-fable-5.2') == 'gemini-4-carbon' and g2.model_for('script', 'nope-1') == 'gemini-4-carbon', 'Fable / unknown pick ignored')
g2.set_routes({'script': ''})
ok(g2.model_for('script') == '' and g2.model_for('script', 'gpt-6.2-astra') == 'gpt-6.2-astra', 'heavy task set to Gemini in settings, but picked on the page -> GapGPT')
g2.set_routes({'script': 'gemini-4-carbon'})
pi = g2.pick_info()
ok(pi['ready'] and pi['routes']['script'] == 'gemini-4-carbon' and not any('fable' in m['id'] for m in pi['models']) and 'heavy' in pi, 'pick_info for the page menus')
ok('GapGPT' in G.GapGPT.err_fa(G.GapNet('GAP_NET', 'x')) and 'GapGPT' in G.GapGPT.err_fa(RuntimeError('weird')), 'Persian reason when GapGPT did not answer')
W.gap = g2; del gcalls[:]; wcfg['model_routes'] = {}
job = WS._routed(lambda self, text, opts: self.gemini([{'text': text}]), 'script')
WS.used_begin(); out = job(W, 'write', {'tier': 'quality', 'gap': 'claude-opus-5.5'}); used = WS.used_take()
ok(out == {'from': 'gapgpt'} and W.last_used['model'] == 'GapGPT · Claude Opus 5.5' and not gcalls, 'opts gap = model id -> that GapGPT model')
ok(used == [{'task': 'script', 'model': 'GapGPT · Claude Opus 5.5', 'via': 'ws'}] and WS.used_take() == [], 'used list = what answered (then cleared)')
WS.used_begin(); out = job(W, 'write', {'tier': 'quality', 'gap': 'off'}); used = WS.used_take()
ok(out == {'from': 'gemini'} and len(gcalls) == 1 and used[0]['model'].startswith('gemini') and used[0]['task'] == 'script', "opts gap 'off' -> Gemini only")
with WS.gap_scope('off'):
    out = job(W, 'write', {'gap': 'claude-opus-5.5'})
ok(out == {'from': 'gemini'} and WS.current_gap() is None, 'outer pick wins and is restored after the job')
out = job(W, 'write', {'tier': 'fast'})
ok(out == {'from': 'gapgpt'} and W.last_used['model'] == 'GapGPT · Gemini 4 Carbon', 'no pick -> the model from settings')
g2.ws_factory = broken; g2.web = None
WS.used_begin(); out = job(W, 'write', {'gap': ''}); used = WS.used_take()
ok(out == {'from': 'gemini'} and used[0].get('fail') and used[0]['model'] == 'GapGPT · Gemini 4 Carbon' and used[1]['model'].startswith('gemini') and not used[1].get('fail'),
   'GapGPT failed -> the page sees «GapGPT did not answer, Gemini did» with the reason')
eng = open(os.path.join(ROOT, 'core', 'engine.py'), encoding='utf-8').read()
ok('WS.used_begin()' in eng and 'WS.used_take()' in eng and "'/api/gap/pick'" in eng and "**gpk}" in eng, 'engine: used list on every answer, /api/gap/pick, batch keeps the pick')
for fn in ('web/content.js', 'tools/core_ui_source.html'):
    u = open(os.path.join(ROOT, fn), encoding='utf-8').read()
    ok('function gapMenus' in u and u.count("tierOpts('#wr_tier'") >= 4 and "tierOpts('#sc_tier')" in u and "tierOpts('#s_tier')" in u
       and u.count('usedShow(') >= 6 and "opts:{tier:$('#wr_tier').value}" not in u and 'فقط Gemini (بدون GapGPT)' in u
       and "<span class=\"spin\"></span> Gemini…" not in u, fn + ': model menus show GapGPT + «فقط Gemini», result shows who answered')
ok("task='other'" in open(os.path.join(ROOT, 'music.py'), encoding='utf-8').read(), 'music segments never spend GapGPT messages')
ok("'websocket': 'websocket-client'" in open(os.path.join(ROOT, 'core_bridge.py'), encoding='utf-8').read(), 'missing package check knows websocket-client')
# ---------------------------------------------------------------- 1.3.11: reasoning effort per model / task, presets
g3 = mk(script_fn=lambda: reply('CE', '{"from": "gapgpt"}'))
M3 = {m['id']: m for m in g3.models()}
ok(M3['claude-opus-5.5']['efforts'] == ['low', 'medium', 'high'] and M3['claude-opus-5.5']['eff_src'] == 'guess', 'Opus: effort levels (guess)')
ok(M3['gemini-3.8-flash']['efforts'] == [] and M3['deepseek-v4']['efforts'] == [] and 'xhigh' in M3['gpt-6.2-astra']['efforts'], 'Flash / DeepSeek: no effort; GPT-6.2: up to xhigh')
ok(g3.effort_for('factcheck', 'claude-opus-5.5') == '', 'nothing chosen -> nothing sent (site default)')
g3.set_efforts({'factcheck': 'high', 'script': 'xhigh', 'jokes': 'medium', 'nope': 'high', 'director': 'b@d'})
ok(g3.task_efforts() == {'factcheck': 'high', 'script': 'xhigh', 'jokes': 'medium'}, 'effort saved per task (unknown task / bad value ignored)')
ok(g3.effort_for('factcheck', 'claude-opus-5.5') == 'high', 'saved effort used')
ok(g3.effort_for('script', 'gemini-4-carbon') == '' and g3.effort_for('script', 'gpt-6.2-astra') == 'xhigh', 'a level the model does not take is not sent')
ok(g3.effort_for('factcheck', 'gemini-3.8-flash') == '', 'model without effort -> never sent')
ok(g3.effort_for('factcheck', 'claude-opus-5.5', 'claude-opus-5.5@low') == 'low' and g3.effort_for('factcheck', 'claude-opus-5.5', '@medium') == 'medium', 'page pick model@effort / @effort wins')
ok(g3.effort_for('factcheck', 'claude-opus-5.5', '@default') == '', 'page pick «site default» wins over the saved one')
ok(g3.model_for('factcheck', 'claude-sonnet-5.5@low') == 'claude-sonnet-5.5' and g3.model_for('factcheck', '@high') == 'claude-opus-5.5', 'model_for understands model@effort / @effort')
g3.cfg['gap_effort'] = 'medium'
ok(g3.effort_for('director', 'gpt-6.2-astra') == 'medium', 'old global effort setting still the last fallback')
g3.cfg['gap_effort'] = ''
# your own list per model
g3.set_model_efforts({'gemini-3.8-flash': ['low', 'high'], 'claude-opus-5.5': [], 'nope': ['low'], 'grok-4.7': ['HIGH', 'b@d', 'max']})
M3 = {m['id']: m for m in g3.models()}
ok(M3['gemini-3.8-flash']['efforts'] == ['low', 'high'] and M3['gemini-3.8-flash']['eff_src'] == 'custom', 'settings: give a model effort levels')
ok(M3['claude-opus-5.5']['efforts'] == [] and g3.effort_for('factcheck', 'claude-opus-5.5') == '', 'settings: empty list = this model has no effort choice')
ok(M3['grok-4.7']['efforts'] == ['high', 'max'], 'custom levels cleaned + sorted (unknown names allowed, last)')
g3.set_model_efforts({'claude-opus-5.5': None})
ok({m['id']: m for m in g3.models()}['claude-opus-5.5']['eff_src'] == 'guess', 'reset -> back to the guess')
# learned from the site (robot Chrome saw a frame with mode_extra.reasoning_effort)
g3.learn_effort('A-QWEN-3', '', 'high')
g3.learn_effort('A-CLAUDE', 'opus', 'max', 'thinking_effort')
M3 = {m['id']: m for m in g3.models()}
ok(M3['qwen-3.8']['efforts'] == ['high'] and M3['qwen-3.8']['eff_src'] == 'site' and M3['qwen-3.8']['ok'], 'level seen on the site -> model gets it (✓)')
ok(M3['claude-opus-5.5']['efforts'] == ['low', 'medium', 'high', 'max'] and M3['claude-opus-5.5']['effort_key'] == 'thinking_effort', 'site level added to the guess, site key remembered')
p3 = G.build_payload('x', M3['claude-opus-5.5'], 't', 'max')
ok(p3['data']['action']['mode_extra'].get('thinking_effort') == 'max' and 'reasoning_effort' not in p3['data']['action']['mode_extra'], 'payload uses the key the site uses')
ok(G.build_payload('x', M3['gpt-6.2-astra'], 't', 'high')['data']['action']['mode_extra'] == {'reasoning_effort': 'high'}, 'default key reasoning_effort')
# ask -> payload carries it; the page sees it in «انجام شد با»
g3.set_routes({'factcheck': 'claude-opus-5.5'}); g3.cfg['gap_model_efforts'] = {}
del g3.sent[:]
r3 = g3.ask('check', 'claude-opus-5.5', task='factcheck')
me = g3.sent[-1]['data']['action']['mode_extra']
ok(r3['effort'] == 'high' and me.get('thinking_effort') == 'high', 'ask: saved task effort goes into the message')
del g3.sent[:]
r3 = g3.ask('check', 'claude-opus-5.5', task='factcheck', effort='')
ok(r3['effort'] == '' and not any('effort' in k for k in g3.sent[-1]['data']['action']['mode_extra']), "ask(effort='') -> nothing sent")
del g3.sent[:]
g3.ask('check', 'gemini-3.8-flash', task='factcheck', effort='high')
ok(not any('effort' in k for k in g3.sent[-1]['data']['action']['mode_extra']), 'effort for a model without it is dropped')
W.gap = g3; wcfg['model_routes'] = {}
jobf = WS._routed(lambda self, text, opts: self.gemini([{'text': text}]), 'factcheck')
WS.used_begin(); out = jobf(W, 'verify', {'tier': 'quality', 'gap': 'claude-opus-5.5@low'}); used = WS.used_take()
ok(out == {'from': 'gapgpt'} and used[0]['model'] == 'GapGPT · Claude Opus 5.5 · تلاش کم' and g3.sent[-1]['data']['action']['mode_extra'].get('thinking_effort') == 'low',
   'page pick model@effort -> sent + shown «… · تلاش کم»')
WS.used_begin(); out = jobf(W, 'verify', {'gap': ''}); used = WS.used_take()
ok(used[0]['model'] == 'GapGPT · Claude Opus 5.5 · تلاش زیاد', 'no pick -> model + effort saved for the task')
pi = g3.pick_info()
ok(pi['efforts']['factcheck'] == 'high' and next(m for m in pi['models'] if m['id'] == 'claude-opus-5.5')['efforts'][-1] == 'max' and pi['effort_fa']['high'] == 'زیاد', 'pick_info has efforts for the page menus')
# presets
g3.set_routes({'script': 'gpt-6.2-astra', 'director': 'claude-opus-5.5'}); g3.set_efforts({'script': 'high'})
r = g3.preset('save', '  کیفیت   بالا ')
ok(r['presets'] == ['کیفیت بالا'] and r['preset'] == 'کیفیت بالا', 'preset saved (name cleaned) and active')
g3.set_routes({'script': 'gemini-3.8-flash', 'director': ''}); g3.set_efforts({'script': '', 'factcheck': 'low'})
g3.preset('save', 'صرفه‌جویی')
g3.preset('load', 'کیفیت بالا')
ok(g3.routes()['script'] == 'gpt-6.2-astra' and g3.routes()['director'] == 'claude-opus-5.5' and g3.task_efforts() == {'factcheck': 'high', 'script': 'high', 'jokes': 'medium'}, 'load -> routes + efforts back exactly')
g3.preset('load', 'صرفه‌جویی')
ok(g3.routes()['script'] == 'gemini-3.8-flash' and g3.routes()['director'] == '' and g3.task_efforts().get('factcheck') == 'low' and 'script' not in g3.task_efforts(), 'switch preset')
ok(g3.preset('delete', 'صرفه‌جویی')['presets'] == ['کیفیت بالا'] and g3.cfg['gap_preset'] == '', 'delete preset (active cleared)')
try:
    g3.preset('load', 'nope'); ok(False, 'unknown preset')
except G.GapError as e:
    ok(e.code == 'GAP_PRESET', 'unknown preset -> GAP_PRESET')
st3 = g3.status()
ok(st3['presets'] == ['کیفیت بالا'] and 'efforts' in st3 and st3['effort_fa']['xhigh'] == 'خیلی زیاد', 'status has presets + efforts for settings')
eng = open(os.path.join(ROOT, 'core', 'engine.py'), encoding='utf-8').read()
ok("act == 'preset'" in eng and "GAP.set_efforts(g['efforts'])" in eng and "GAP.set_model_efforts(g['model_efforts'])" in eng, 'engine: preset endpoint + save efforts')
js = open(os.path.join(ROOT, 'web', 'models.js'), encoding='utf-8').read()
ok('data-ge=' in js and 'data-mel=' in js and 'data-ga="psave"' in js and 'model_efforts' in js, 'settings UI: effort per task, levels per model, presets')
for fn in ('web/content.js', 'tools/core_ui_source.html'):
    u = open(os.path.join(ROOT, fn), encoding='utf-8').read()
    ok('function gapEffSync' in u and "gap:v.slice(4)+(e?'@'+e:'')" in u and 'function gapTaskSave' in u and '/api/gap/save' in u, fn + ': effort menu + save-as-default on the writing pages')
gw = open(os.path.join(ROOT, 'core', 'gapweb.py'), encoding='utf-8').read()
ok('learn_effort' in gw, 'robot Chrome learns effort levels from the site')
print('tgap: %d/%d OK' % (n, n))
