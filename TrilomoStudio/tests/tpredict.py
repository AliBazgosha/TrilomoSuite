"""0.10.4 prediction - standalone test (no hub, no network, no AI): python3 tests/tpredict.py"""
import os, sys, io, json, time, math, random, tempfile, zipfile, threading
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import predict as P

TMP = tempfile.mkdtemp()
CFG = {'ports': {'hub': 8700}}
FEED = {'subs': 4000, 'channel': '@me', 'videos': [], 'scripts': [], 'refs': []}
random.seed(3)
WORDS = 'octopus falcon badger walrus gecko heron lynx otter bison koala lemur moose panda quokka raven sloth tapir viper wombat yak zebra camel dingo eagle ferret'.split()
for i in range(25):
    FEED['videos'].append({'id': 'vid%08d' % i, 'title': 'Why the %s does this strange thing' % WORDS[i], 'kind': 'short', 'first': '', 'ts': time.time() - 86400 * (10 + i),
                           'dur': 50, 'v7': int(800 * math.exp(random.gauss(0, 0.4))), 'v_now': 0, 'age': 10 + i})


class AI:
    LAST = {'model': 'stub'}
    calls = []
    reply = {}

    @classmethod
    def ask(cls, prompt, json_mode=True, temperature=0.2, tier='fast', images=None, task=''):
        cls.calls.append(task)
        return cls.reply


def http_json(url, timeout=15, data=None):
    if '/api/predict/feed' in url:
        return FEED
    if '/api/refs' in url:
        return {'channels': [], 'job': {}, 'builtin': 0}
    return {}


def save_cfg(d):
    CFG.update(d)


P.init(log=lambda *a: None, cfg=lambda: CFG, save_cfg=save_cfg, data_home=lambda: TMP, http_json=http_json, mv_port=lambda: 1,
       active=lambda: '', AI=AI, PJ=None, CUT=None, QA=None)
fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# 1 hook features
f = P.hook_feats('Why do 3 animals you know never sleep?', 'Animals that never sleep')
ok(f['gap'] and f['num'] and f['you'] and f['echo'], 'hook features: gap, number, you, echo %s' % {k: f[k] for k in ('gap', 'num', 'you', 'echo')})
f2 = P.hook_feats('This is a video about some animals and the habits that they have when it gets dark outside at night time', '')
ok(not f2['gap'] and f2['hook_words'] > 14, 'flat long hook has no gap and is long')

# 2 ridge recovers known weights
Xs = [[random.random(), random.random()] for _ in range(200)]
ys = [0.5 + 1.2 * a - 0.7 * b for a, b in Xs]
w = P.ridge(Xs, ys, lam=0.01)
ok(abs(w[0] - 0.5) < 0.05 and abs(w[1] - 1.2) < 0.05 and abs(w[2] + 0.7) < 0.05, 'ridge recovers weights %s' % [round(x, 2) for x in w])

# 3 range from own channel, ordered
RES = {'title_options': ['Animals That Never Sleep'], 'script': 'NARRATOR: Why do 3 animals never sleep?\nNARRATOR: The first one is the bullfrog.\nLUMO: wait what\nNARRATOR: Scientists found it rests with eyes open.\nLUMO: me too\nNARRATOR: So why do 3 animals never sleep? Now you know.',
       'beats': [{} for _ in range(16)], 'lumo_cameos': [1, 2]}
r = P.predict_text(RES, {'fmt': 'short'}, use_ai=False)
ok(r['lo'] < r['mid'] < r['hi'] and r['base_how'] == 'own' and r['n_own'] == 25, 'range from own channel: %d < %d < %d (base %s, %d videos)' % (r['lo'], r['mid'], r['hi'], r['base_how'], r['n_own']))
ok(all('fa' in v and 'x' in v for v in r['parts'].values()), 'every part of the multiplier is explained (%d parts)' % len(r['parts']))

# 4 the rubric judge moves the number in the right direction and is cached
AI.reply = {'hook': 9, 'gap': 9, 'clarity': 8, 'payoff': 8, 'pace': 8, 'humor': 7, 'title_match': 9, 'loop': 8, 'overall': 8.5,
            'critique_fa': ['خوب'], 'fixes_en': ['Cut line 3'], 'hook_fix_en': 'Three animals never sleep. One is in your house.'}
hi_r = P.predict_text(RES, {'fmt': 'short'}, use_ai=True)
n_calls = len(AI.calls)
P.predict_text(RES, {'fmt': 'short'}, use_ai=True)
ok(len(AI.calls) == n_calls, 'rubric is cached (no second AI call)')
AI.reply = dict(AI.reply, overall=3.0)
RES2 = dict(RES, script=RES['script'] + '\nNARRATOR: bye.')
lo_r = P.predict_text(RES2, {'fmt': 'short'}, use_ai=True)
ok(hi_r['mid'] > lo_r['mid'] and hi_r['rubric']['fixes_en'] == ['Cut line 3'], 'judge 8.5 > judge 3.0 (%d > %d), fixes kept' % (hi_r['mid'], lo_r['mid']))

# 5 rank_texts -> (score, why) pairs, missing items stay None
AI.reply = {'scores': [{'i': 0, 's': 8, 'why_fa': 'الف'}, {'i': 2, 's': 4, 'why_fa': 'ب'}]}
rk = P.rank_texts('hook', ['a', 'b', 'c'])
ok(rk == [(8.0, 'الف'), (None, ''), (4.0, 'ب')], 'rank_texts pairs %s' % rk)

# 6 log -> resolve by title -> accuracy
rec = dict(hi_r, pid='E010_test', at=time.time() - 86400 * 20, stage='script')
rec['feats'] = dict(rec['feats'], title='Why the walrus does this strange thing')
P._log_add(rec)
ch = P.resolve()
A = P.accuracy()
ok(ch and A['n'] == 1 and A['rows'][0]['linked'] == 'title' and A['rows'][0]['actual'] == FEED['videos'][3]['v7'], 'resolved by title, actual = 7-day views (%s)' % A['rows'][0].get('actual'))
ok('hit' in A and 'err_x' in A and 'bias' in A, 'accuracy numbers: hit %s, err ×%s, bias ×%s' % (A.get('hit'), A.get('err_x'), A.get('bias')))
ok(P.link('E010_test', 'https://youtube.com/shorts/vid00000003')['ok'], 'link by URL accepted')

# 7 retrain: >= 20 measured videos -> ridge, and the prediction uses it
m = P.retrain()
ok(m.get('kind') == 'ridge' and len(m.get('w') or []) == len(P.VEC) + 1, 'ridge model from %s own videos' % m.get('n'))
r3 = P.predict_text(RES, {'fmt': 'short'}, use_ai=False)
ok(r3['learned'], 'prediction uses the learned model')
CFG['predict'] = {'learn_min': 99}
ok(P.retrain().get('kind') == 'rubric+refs', 'below learn_min -> back to rubric + references')

# 8 Studio CSV (plain + zip)
csv = 'Content,Video title,Video publish time,Duration,Views,Average view duration,Average percentage viewed (%),Subscribers gained,Impressions,Impressions click-through rate (%)\n' \
      'Total,,,,9999,,,,,\nabcdefghijk,My first short,"Mar 3, 2026",52,1234,0:00:31,61.5,12,20000,4.2\nzyxwvutsrqp,Second,"Mar 9, 2026",48,567,0:00:20,40.1,3,9000,3.1\n'
r = P.import_csv(csv.encode())
an = json.load(open(os.path.join(TMP, 'predict', 'analytics.json'), encoding='utf-8'))['videos']
ok(r['ok'] and r['n'] == 2 and an['abcdefghijk']['views'] == 1234 and an['abcdefghijk']['avd'] == 31 and an['abcdefghijk']['kind'] == 'short', 'CSV import: 2 videos, total row skipped, durations parsed')
bz = io.BytesIO()
with zipfile.ZipFile(bz, 'w') as z:
    z.writestr('Table data.csv', csv)
    z.writestr('Chart data.csv', 'x,y\n')
ok(P.import_csv(bz.getvalue(), 'export.zip')['ok'], 'CSV import from the Studio zip')
ok(P.import_csv(b'a,b\n1,2\n')['err'] == 'columns', 'unknown CSV -> columns error')
ok(any(v['id'] == 'abcdefghijk' and v.get('avp') == 61.5 for v in P.own()['videos']), 'CSV-only rows join own videos with retention fields')

# 9 opts + OAuth
r = P.post('/api/predict/do', {'act': 'opts', 'opts': {'learn_min': '25', 'ai_rubric': False, 'oauth_client_id': ' cid ', 'oauth_client_secret': 'sec'}})
ok(r['ok'] and CFG['predict']['learn_min'] == 25 and CFG['predict']['ai_rubric'] is False and CFG['predict']['oauth_client_id'] == 'cid', 'options saved and typed')
ok(r['opts']['oauth_client_secret'] is True, 'secret is never sent back to the page')
u = P.oauth_url()
ok(u['ok'] and 'yt-analytics.readonly' in u['url'] and 'youtube.readonly' in u['url'] and 'redirect_uri=http%3A%2F%2F127.0.0.1%3A8700' in u['url'], 'OAuth URL read-only scopes + local redirect')
ok(P.oauth_cb({'code': 'x', 'state': 'wrong'})[0] is False, 'OAuth callback rejects a wrong state')


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


P.X['opener'] = lambda req, timeout=30: FakeResp(json.dumps({'access_token': 'AT', 'refresh_token': 'RT', 'expires_in': 3600}).encode())
st = json.load(open(os.path.join(TMP, 'predict', 'oauth_state.json')))['state']
_th = threading.Thread
threading.Thread = lambda *a, **k: type('T', (), {'start': lambda s: None})()   # no sync in the test
res = P.oauth_cb({'code': 'abc', 'state': st})
threading.Thread = _th
ok(res == (True, '') and json.load(open(os.path.join(TMP, 'predict', 'yt_token.json')))['refresh_token'] == 'RT', 'OAuth callback stores the token')
ok(P.sources()['oauth']['connected'], 'sources: connected')
print('\n%d failed' % len(fails))
sys.exit(1 if fails else 0)
