"""0.10.5 trial and error - standalone test (stub core / project / judge, no network): python3 tests/titerate.py"""
import os, sys, json, time, tempfile, copy
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import iterate as IT
import predict as PR

TMP = tempfile.mkdtemp()
CFG = {}
fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# ---------------------------------------------------------------- stubs
PR.init(log=lambda *a: None, cfg=lambda: {}, save_cfg=lambda d: None, data_home=lambda: TMP, http_json=lambda *a, **k: {}, mv_port=lambda: 1,
        active=lambda: '', AI=None)


class Core:
    """the content core: one script (sid 7) with versions; variants + rewrites"""
    def __init__(self):
        self.scripts = {7: {'result': {'title_options': ['Animals That Never Sleep'], 'script': 'NARRATOR: Some animals never sleep.\nNARRATOR: Here is why.',
                                       'versions': [{'script': 'v0'}], 'active': 0}}}
        self.calls = []
        self.quota_after = None
        self.left = 300

    def __call__(self, url, timeout=15, data=None):
        path = url.split(':1', 1)[1] if ':1/' in url else url
        self.calls.append(path)
        if path == '/api/route/info':
            return {'n_keys': 1, 'catalog': {'m1': {'free': True, 'rpd': self.left}}, 'usage': {'by_model': {}},
                    'tasks': [{'id': 'script', 'chain': ['m1'], 'cap': 0}, {'id': 'predict', 'chain': [], 'default': ['m1'], 'cap': 0}]}
        if path == '/api/write/variants':
            if data['kind'] == 'hooks':
                return {'items': [{'hook': 'Why do 3 animals never sleep?'}, {'hook': 'You will never guess who stays awake.'}, {'hook': 'Sleep is optional for some.'}]}
            n = len([c for c in self.calls if c == '/api/write/variants'])
            return {'items': [{'title': 'Never Sleeping Animal %d' % n, 'thumb': 'NO SLEEP'}, {'title': 'Who Stays Awake %d' % n, 'thumb': 'AWAKE?'}]}
        if path == '/api/write/rewrite':
            if self.quota_after is not None and len([c for c in self.calls if c == '/api/write/rewrite']) > self.quota_after:
                return {'error': 'QUOTA: free requests used up'}
            s = self.scripts[data['id']]['result']
            s['versions'].append({'script': 'v%d' % len(s['versions'])})
            s['active'] = len(s['versions']) - 1
            s['script'] = 'NARRATOR: rewritten %d\n' % s['active']
            return {'id': data['id'], 'result': copy.deepcopy(s)}
        if path == '/api/write/version':
            self.scripts[data['id']]['result']['active'] = data['v']
            return {'ok': True}
        return {}


CORE = Core()


class PJ:
    pj = {'id': 'E001_t', 'title': 'Animals That Never Sleep', 'format': 'short', 'links': {'mv_sid': 7}}
    linked, updates, notes = [], [], []

    @classmethod
    def _load(cls, pid):
        d = os.path.join(TMP, 'proj')
        os.makedirs(os.path.join(d, '02_script'), exist_ok=True)
        return cls.pj, d

    @classmethod
    def mv_script(cls, sid):
        return copy.deepcopy(CORE.scripts.get(sid))

    @staticmethod
    def mv_data(force=False):
        return {}

    @classmethod
    def link(cls, pid, sid):
        cls.linked.append(sid)

    @classmethod
    def update(cls, pid, d):
        cls.updates.append(d)
        cls.pj.update(d)

    @classmethod
    def note(cls, pid, m):
        cls.notes.append(m)

    @staticmethod
    def list_ids():
        return ['E001_t']


class AD:
    voice = False

    @classmethod
    def timeline(cls, pid):
        return {'voice': 'v.wav' if cls.voice else None}, ''


class CUT:
    X = {'AD': AD}
    edl = None
    saved = []

    @staticmethod
    def ctx_of(pid):
        pj, p = PJ._load(pid)
        res = CORE.scripts[7]['result']
        return {'pj': pj, 'p': p, 'sid': 7, 'res': res, 'script': res['script'], 'title': pj['title'], 'fmt': 'short'}

    @classmethod
    def load(cls, pid, seed_if_missing=True):
        return copy.deepcopy(cls.edl), ''

    @classmethod
    def save(cls, pid, e, note=''):
        cls.saved.append(e)
        cls.edl = e

    @staticmethod
    def _split_long(e, mx):
        out = []
        for s in e['shots']:
            if s['end'] - s['start'] > mx:
                m = (s['start'] + s['end']) / 2
                out += [dict(s, end=m), dict(s, start=m, id=s['id'] + 'b')]
            else:
                out.append(s)
        e['shots'] = out


class QA:
    @staticmethod
    def board_badges(pid):
        return {'01': {'score': 6.0}, '02': {'score': 9.0}, '03': {'score': 7.0}}

    @staticmethod
    def opts():
        return {'hook_shots': 3}


class Pred:
    """the real feature code + a controllable score: script values follow a list, then stay flat"""
    hook_of = staticmethod(PR.hook_of)
    hook_feats = staticmethod(PR.hook_feats)
    features = staticmethod(PR.features)
    parts_of = staticmethod(PR.parts_of)
    NUMW, GAP, toks = PR.NUMW, PR.GAP, staticmethod(PR.toks)
    seq = []
    err = ''

    @staticmethod
    def rank_texts(what, items, ctx=''):
        return [(9.0 - i, 'رتبه %d' % i) for i in range(len(items))]

    @classmethod
    def predict_text(cls, res, ctx=None, use_ai=None, data=None):
        v = cls.seq.pop(0) if cls.seq else 0.1
        return {'lo': 100, 'mid': 300, 'hi': 900, 'value': v, 'mult': 1.0, 'conf': 'کم', 'parts': {'gap': {'x': v, 'fa': 'x'}},
                'rubric': {'overall': 7, 'fixes_en': ['Tighten line 2'], 'hook_fix_en': '', 'critique_fa': ['نقد']}, 'ai_err': cls.err}


IT.init(log=lambda *a: None, cfg=lambda: CFG, save_cfg=lambda d: CFG.update(d), http_json=CORE, mv_port=lambda: 1, active=lambda: 'E001_t',
        PJ=PJ, CUT=CUT, QA=QA, PRED=Pred)

# ---------------------------------------------------------------- 1 quota -> plan
p0, p1 = IT.plan(10), IT.plan(400)
ok(p0['hooks'] == 4 and p0['top'] == 1 and p0['script_rounds'] == 1 and p1['hooks'] == 10 and p1['top'] == 3 and p1['script_rounds'] == 6, 'variants adapt to the quota (10 left: %s | 400 left: %s)' % (p0, p1))
ok(IT.budget() == 300, 'budget from today\'s usage of the free models (%s)' % IT.budget())
CORE.left = 0
ok(IT.budget() == 0, 'no quota left -> 0')
CORE.left = 300

# ---------------------------------------------------------------- 2 full run: improves twice, then 3 flat rounds = plateau
# hooks: 3 written + the current one; scripts: top 3 hooks (one is the current = no rewrite) then the critic rounds
Pred.seq = [0.10, 0.12, 0.11] + [0.20, 0.30, 0.30, 0.31, 0.29]
r = IT.run('E001_t', ['hooks', 'scripts', 'titles'], None, True)
H, S, T = r['stages']['hooks'], r['stages']['scripts'], r['stages']['titles']
ok(r['status'] == 'done' and len(H['variants']) == 4 and H['variants'][0]['current'], 'hooks: the current first line + 3 new, all kept (%d)' % len(H['variants']))
ok(S['plateau'] == 3 and S['rounds'] == 5, 'scripts: stopped after 3 rounds without improvement (rounds %d, plateau %d)' % (S['rounds'], S['plateau']))
best = max(S['variants'], key=lambda v: v['value'])
ok(r['chosen']['scripts']['id'] == best['id'] and r['chosen']['scripts']['by'] == 'auto' and PJ.linked[-1] == 7, 'best script applied automatically (%s, value %.2f)' % (best['id'], best['value']))
ok(CORE.scripts[7]['result']['active'] == best['ver'], 'the core\'s active version = the best variant (v%s)' % best['ver'])
ok(len(T['variants']) >= 4 and r['chosen'].get('titles') and PJ.pj.get('thumb_text'), 'titles + thumbnail text: %d variants, best applied ("%s" / %s)' % (len(T['variants']), PJ.pj['title'], PJ.pj.get('thumb_text')))
ok(all('value' in v and 'id' in v for k in ('hooks', 'scripts', 'titles') for v in r['stages'][k]['variants']), 'every variant is saved with an id and a score')
ok(json.load(open(os.path.join(TMP, 'proj', '02_script', 'iterate', 'run.json'), encoding='utf-8'))['status'] == 'done', 'run record on disk')

# ---------------------------------------------------------------- 3 pick by hand wins over auto
other = min(S['variants'], key=lambda v: v['value'])
ok(IT.pick('E001_t', 'scripts', other['id'])['ok'] and IT.load('E001_t')['chosen']['scripts']['by'] == 'user', 'pick: your choice is applied and remembered')
IT.start('E001_t', ['scripts'])
for _ in range(50):
    time.sleep(0.1)
    if not IT.RUNS.get('E001_t', {}).get('busy'):
        break
ok(IT.load('E001_t')['chosen']['scripts']['id'] == other['id'], 'another run never overrides your pick')
ok(not IT.pick('E001_t', 'scripts', 'nope')['ok'], 'unknown variant -> error')

# ---------------------------------------------------------------- 4 quota mid-run -> paused, best so far applied, resume tomorrow
PJ.pj['links'] = {'mv_sid': 7}
CORE.quota_after = len([c for c in CORE.calls if c == '/api/write/rewrite']) + 1
Pred.seq = [0.4, 0.5]
r = IT.start('E001_t', ['restart'])
for _ in range(80):
    time.sleep(0.1)
    if not IT.RUNS.get('E001_t', {}).get('busy'):
        break
r = IT.load('E001_t')
ok(r['status'] == 'paused' and r['stop_reason'] == 'quota' and r['resume_day'] > IT._pday(), 'quota -> paused, resumes on %s (Pacific day after %s)' % (r['resume_day'], IT._pday()))
CORE.quota_after = None

# ---------------------------------------------------------------- 5 time cap
CFG['iterate'] = {'minutes': 0}
r = IT.run('E001_t', ['titles'], None, True)
ok(r['status'] == 'done' and r['stop_reason'] == 'time', 'time cap stops the run (%s)' % r['stop_reason'])
CFG['iterate'] = {}

# ---------------------------------------------------------------- 6 after the voice: no automatic swap, base version restored
AD.voice = True
n0 = len(PJ.linked)
ok(IT.apply_script('E001_t', {'sid': 7, 'ver': 1}) is False and len(PJ.linked) == n0, 'voice exists -> script is not swapped automatically')
ok(IT.apply_script('E001_t', {'sid': 7, 'ver': 1}, force=True) is True, 'a hand pick may still swap it')
rr = IT.load('E001_t')
rr['ctx'] = dict(rr.get('ctx') or {}, base_sid=7, base_ver=0)
rr['chosen'].pop('scripts', None)
CORE.scripts[7]['result']['active'] = 3
IT._restore_base('E001_t', rr)
ok(CORE.scripts[7]['result']['active'] == 0, 'rewrites after the voice: the voiced version is made active again')
AD.voice = False

# ---------------------------------------------------------------- 7 edit variants (local, no quota)
CUT.edl = {'title': 'Animals That Never Sleep', 'rev': 4, 'shots': [{'id': 's1', 'start': 0, 'end': 2, 'src': 'a.png', 'key': 'shot01', 'line': 'one'},
                                                                   {'id': 's2', 'start': 2, 'end': 6, 'src': 'b.png', 'key': 'shot02', 'line': 'two'},
                                                                   {'id': 's3', 'start': 6, 'end': 12, 'src': 'c.png', 'key': 'shot03', 'line': 'three'}],
           'cap': {'mode': 'word', 'words': [{'t': 0.2, 'e': 0.5, 'w': 'Three'}, {'t': 0.6, 'e': 0.9, 'w': 'animals'}, {'t': 1.0, 'e': 1.3, 'w': 'never'}, {'t': 1.4, 'e': 1.8, 'w': 'the'}]},
           'dir': {'at': time.time()}}
n_core = len(CORE.calls)
r = IT.run('E001_t', ['edit'], None, True)
E = r['stages']['edit']
b = next(v for v in E['variants'] if v['id'] == E['best'])
ok(len(E['variants']) >= 6 and len(CORE.calls) - n_core <= 2, 'edit: %d variants scored locally' % len(E['variants']))
ok(b['hook'] == 1, 'the sharpest image (QA 9/10) becomes the first shot (hook=%s)' % b['hook'])
sv = CUT.saved[-1]
ok(sv['shots'][0]['src'] == 'b.png' and sv['iter']['max'] == b['max'] and any(w.get('em') for w in sv['cap']['words']) and r['chosen']['edit']['by'] == 'auto', 'best edit applied: hook shot swapped, caption word emphasised, rhythm set')
ok(os.path.isfile(os.path.join(TMP, 'proj', '02_script', 'iterate', 'edl_base.json')), 'the edit before trial and error is kept (edl_base.json)')
alt = next(v for v in E['variants'] if v['hook'] == 0)
ok(IT.pick('E001_t', 'edit', alt['id'])['ok'] and CUT.saved[-1]['shots'][0]['src'] == 'a.png', 'picking another edit variant starts again from the kept base')

# ---------------------------------------------------------------- 8 HTTP
g = IT.get('/api/iterate', {})
ok(g['ok'] and g['pid'] == 'E001_t' and 'plan_now' in g and 'budget' in g, 'GET /api/iterate (active project)')
ok(IT.post('/api/iterate/do', {'act': 'opts', 'opts': {'plateau': '4', 'on': False}})['opts']['plateau'] == 4 and CFG['iterate']['on'] is False, 'opts saved and typed')
print('\n%d failed' % len(fails))
sys.exit(1 if fails else 0)
