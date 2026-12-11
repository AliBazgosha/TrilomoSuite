import sys, os, json, tempfile, threading, urllib.error, io
sys.path.insert(0, '/home/user/TrilomoStudio/core')
import websearch as WS
d = tempfile.mkdtemp(dir='/opt/b')
cfg = {'gemini_keys': ['AIzaFAKE1'], 'nvidia_key': 'nv', 'free_only': True}
W = WS.Web(cfg, d)
W.gemini_keys = lambda: ['AIzaFAKE1']
W.key = lambda n: 'nv' if n == 'nvidia' else ''
calls = []
def fake_post(url, body, hdr, timeout=90):
    m = url.split('/models/')[1].split(':')[0]; calls.append(m)
    if m in FAIL: raise urllib.error.HTTPError(url, 429, 'q', {}, io.BytesIO(b'quota per day'))
    return {'candidates': [{'content': {'parts': [{'text': '{"ok": 1}'}]}}]}
W._post = fake_post
W.nim = lambda parts, j=True, t=0.4, models=None: (calls.append('NIM'), {'nim': 1})[1]
FAIL = set(); n = 0
def ok(c, m):
    global n; assert c, m; n += 1; print('  ok', m)
ok(WS.current_task() == 'other', 'default task = other')
with WS.task_scope('qa'):
    ok(WS.current_task() == 'qa', 'scope sets task')
    with WS.task_scope('script'):
        ok(WS.current_task() == 'qa', 'outer scope wins')
ok(WS.current_task() == 'other', 'scope restored')
res = []
def th():
    res.append(WS.current_task())
with WS.task_scope('qa'):
    t = threading.Thread(target=th); t.start(); t.join()
ok(res == ['other'], 'thread-local')
cfg['model_routes'] = {'qa': {'chain': ['gemini-3-pro', 'gemini-2.5-flash'], 'cap': 3, 'nim': False}}
with WS.task_scope('qa'):
    calls.clear(); W.gemini([{'text': 'x'}]); ok(calls == ['gemini-2.5-flash'], 'free-only drops paid model, task chain used: %s' % calls)
cfg['model_routes']['qa']['chain'] = ['gemini-3-pro']
with WS.task_scope('qa'):
    try: W.gemini([{'text': 'x'}]); ok(False, 'should block')
    except RuntimeError as e: ok(str(e) == 'PAID_MODEL_BLOCKED', 'only paid -> PAID_MODEL_BLOCKED (no NVIDIA)')
cfg['free_only'] = False
with WS.task_scope('qa'):
    calls.clear(); W.gemini([{'text': 'x'}]); ok(calls == ['gemini-3-pro'], 'free_only off allows it')
cfg['free_only'] = True
cfg['model_routes']['qa']['chain'] = ['gemini-2.5-flash']
with WS.task_scope('qa'):
    W.gemini([{'text': 'x'}])
    try: W.gemini([{'text': 'x'}]); ok(False, 'cap')
    except WS.CapReached: ok(W.task_used('qa') == 3, 'cap 3 reached -> CapReached, usage counted per task')
u = W.routes_info(); q = [r for r in u if r['id'] == 'qa'][0]; ok(q['used_n'] == 3 and q['used'] == {'gemini-3-pro': 1, 'gemini-2.5-flash': 2}, 'routes_info usage %s' % q['used'])
# quota on the route's models -> NVIDIA only when route allows
cfg['model_routes']['script'] = {'chain': ['gemini-2.5-flash-lite'], 'cap': 0, 'nim': True}
FAIL = {'gemini-2.5-flash-lite'}
with WS.task_scope('script'):
    calls.clear(); r = W.gemini([{'text': 'x'}]); ok(r == {'nim': 1} and calls[-1] == 'NIM', 'quota -> NVIDIA backup (route nim on)')
cfg['model_routes']['script']['nim'] = False
W._kstate_cache = None
with WS.task_scope('script'):
    try: W.gemini([{'text': 'x'}]); ok(False, 'x')
    except RuntimeError as e: ok('GEMINI_QUOTA' in str(e), 'route nim off -> no NVIDIA: %s' % e)
ok(WS.METHOD_TASK['image_qc'] == 'image_qc' and set(WS.METHOD_TASK.values()) <= set(WS.TASK_IDS), 'method map valid')
# 1.2.2: the «three tiers» button of settings › models (web/models.js) covers every task and routes as promised
import re as _re
js = open(os.path.join(os.path.dirname(os.path.abspath(WS.__file__)), '..', 'web', 'models.js'), encoding='utf-8').read()
tiers = {k: _re.findall(r"'([\w.\-]+)'", v) for k, v in _re.findall(r"(\w+): \[([^\]]+)\]", js.split('const MD_TIERS')[1].split('};')[0])}
preset = dict(_re.findall(r"(\w+): '(\w+)'", js.split('const MD_PRESET')[1].split('};')[0]))
ok(set(preset) == set(WS.TASK_IDS) and set(preset.values()) == {'hy', 'q', 'f'}, 'three-tier preset covers every task: %s' % sorted(set(WS.TASK_IDS) ^ set(preset)))
ok(tiers['hy'][0] == 'gemini-4-hydrogen' and tiers['q'][0] == 'gemini-3.8-flash' and tiers['f'][0] == 'gemini-3.5-flash-lite', 'tier heads: %s' % tiers)
ok(all(m in WS.MODEL_CATALOG and WS.MODEL_CATALOG[m]['free'] for c in tiers.values() for m in c), 'every preset model is known and free')
cfg2 = {'gemini_keys': ['AIzaFAKE2'], 'free_only': True, 'model_routes': {t: {'chain': tiers[v], 'cap': 0, 'nim': True} for t, v in preset.items()}}
W2 = WS.Web(cfg2, tempfile.mkdtemp(dir='/opt/b')); W2.gemini_keys = lambda: ['AIzaFAKE2']; W2.key = lambda n: ''; W2._post = fake_post
FAIL = set()
for task, want in (('script', 'gemini-4-hydrogen'), ('ideas', 'gemini-3.8-flash'), ('search', 'gemini-3.5-flash-lite'), ('qa', 'gemini-3.5-flash-lite')):
    with WS.task_scope(task):
        calls.clear(); W2.gemini([{'text': 'x'}], models=['gemini-3.1-flash-lite'])   # the per-call ⚡ tier is overridden by the row
        ok(calls == [want], '%s -> %s' % (task, calls))
FAIL = {'gemini-4-hydrogen'}
with WS.task_scope('storyboard'):
    calls.clear(); W2.gemini([{'text': 'x'}]); ok(calls == ['gemini-4-hydrogen', 'gemini-3.8-flash'], 'Hydrogen daily quota used up -> 3.8: %s' % calls)
    calls.clear(); W2.gemini([{'text': 'x'}]); ok(calls == ['gemini-3.8-flash'], 'exhausted Hydrogen is skipped until the reset: %s' % calls)
FAIL = {'gemini-4-hydrogen', 'gemini-3.8-flash'}
with WS.task_scope('pack'):
    calls.clear(); W2.gemini([{'text': 'x'}]); ok(calls[-1] == 'gemini-3.5-flash-lite', 'both big models used up -> Flash-Lite: %s' % calls)
print('PASS', n)
