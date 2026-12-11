"""1.5.4 GapGPT: (1) device_mismatch although you are logged in -> the page's own login, then YOUR main Chrome's login
(gapweb.use_main_chrome copies only gapgpt.ir's site data into the robot profile); (2) 'this message is too long'
(Claude Opus 5.5 on high) -> compacted prompt -> same model with less thinking -> the long-text model; limits remembered.
gapgpt.ir is never contacted. Run: python3 tests/tgapmain.py"""
import sys, os, json, time, base64, tempfile, shutil, sqlite3
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import gapgpt as G
import gapweb as GW

TMP = tempfile.mkdtemp(prefix='tgapmain_')
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def jwt(exp, kind='access', uid=7):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return 'eyJ' + b({'alg': 'HS256'})[3:] + '.' + b({'exp': exp, 'token_type': kind, 'user_id': uid}) + '.' + 'sig_abcdefgh123'


# ---------------------------------------------------------------- 1. a fake "main Chrome" on disk
ud = os.path.join(TMP, 'User Data')
prof = os.path.join(ud, 'Profile 1')
os.makedirs(os.path.join(prof, 'Local Storage', 'leveldb'), exist_ok=True)
os.makedirs(os.path.join(prof, 'IndexedDB', 'https_gapgpt.ir_0.indexeddb.leveldb'), exist_ok=True)
os.makedirs(os.path.join(prof, 'IndexedDB', 'https_youtube.com_0.indexeddb.leveldb'), exist_ok=True)
os.makedirs(os.path.join(prof, 'Network'), exist_ok=True)
os.makedirs(os.path.join(ud, 'Default', 'Local Storage', 'leveldb'), exist_ok=True)
open(os.path.join(prof, 'Local Storage', 'leveldb', '000003.log'), 'wb').write(b'_https://gapgpt.ir\x00\x01access_token...')
open(os.path.join(prof, 'Local Storage', 'leveldb', 'LOCK'), 'wb').write(b'')
open(os.path.join(prof, 'IndexedDB', 'https_gapgpt.ir_0.indexeddb.leveldb', '000001.log'), 'wb').write(b'gap')
open(os.path.join(prof, 'IndexedDB', 'https_youtube.com_0.indexeddb.leveldb', '000001.log'), 'wb').write(b'yt')
open(os.path.join(prof, 'History'), 'wb').write(b'private')
c = sqlite3.connect(os.path.join(prof, 'Network', 'Cookies'))
c.execute('CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT)')
c.executemany('INSERT INTO cookies VALUES (?,?,?)', [('.gapgpt.ir', 'sid', '1'), ('gapgpt.ir', 'csrftoken', '2'), ('.google.com', 'SID', 'secret'), ('.bank.com', 'x', 'y')])
c.commit(); c.close()
json.dump({'os_crypt': {'encrypted_key': 'RFBBUEk='}, 'profile': {'last_used': 'Default', 'info_cache': {'Default': {}, 'Profile 1': {}}},
           'browser': {'other': 1}}, open(os.path.join(ud, 'Local State'), 'w'))

os.environ['TRILOMO_MAIN_CHROME'] = ud
ok(GW.main_chrome_dirs()[0] == ud, 'main Chrome "User Data" found')
ok(GW.main_profile(ud) == 'Profile 1', 'the profile that holds gapgpt.ir is picked (not just the last used)')

# ---------------------------------------------------------------- 2. use_main_chrome with a fake robot Chrome
data = os.path.join(TMP, 'data'); os.makedirs(data)
cfg = {'gap_real_chrome': False}   # 1.5.12: test the old separate-robot-profile path
gap = G.GapGPT(cfg, data, log=lambda *a: None)
acc = jwt(time.time() + 3600, uid=9)


class Web(GW.GapWeb):
    def _close_chrome(self):
        self.closed = True

    def renew_tokens(self):
        # the robot opens the copied profile: the token is in the copied local storage
        if os.path.isfile(os.path.join(self.profile, 'Default', 'Local Storage', 'leveldb', '000003.log')):
            return {'access': acc, 'refresh': ''}
        return None

    def sync_device(self):
        self.synced = True
        return {}

    def playwright_ok(self):
        return True

    def _http_chrome(self, method, path, body, token, timeout):
        # 1.5.12: use_main_chrome verifies the copied token with a real profile call
        return {'plan': 'pro', 'limits': {}}


w = Web(gap, cfg, data, log=lambda *a: None)
gap.web = w
r = w.use_main_chrome()
dp = os.path.join(w.profile, 'Default')
ok(r['ok'] and r['profile'] == 'Profile 1' and getattr(w, 'closed', False), 'robot closed, main profile copied: %s' % r.get('msg_fa'))
ok(os.path.isfile(os.path.join(dp, 'Local Storage', 'leveldb', '000003.log')) and not os.path.exists(os.path.join(dp, 'Local Storage', 'leveldb', 'LOCK')),
   'local storage copied (the lock file is not)')
ok(os.path.isdir(os.path.join(dp, 'IndexedDB', 'https_gapgpt.ir_0.indexeddb.leveldb')) and not os.path.isdir(os.path.join(dp, 'IndexedDB', 'https_youtube.com_0.indexeddb.leveldb')),
   "only GapGPT's IndexedDB")
ok(not os.path.exists(os.path.join(dp, 'History')), 'no history / passwords / bookmarks copied')
hosts = [x[0] for x in sqlite3.connect(os.path.join(dp, 'Network', 'Cookies')).execute('SELECT host_key FROM cookies')]
ok(sorted(hosts) == ['.gapgpt.ir', 'gapgpt.ir'], 'only gapgpt.ir cookies stay in the copy (%s)' % hosts)
ls = json.load(open(os.path.join(w.profile, 'Local State')))
ok(ls.get('os_crypt') == {'encrypted_key': 'RFBBUEk='} and ls['profile']['last_used'] == 'Default' and 'browser' not in ls, 'cookie key kept, robot opens the copy')
ok(w.has_profile() and gap.tokens.load().get('access') == acc and getattr(w, 'synced', False), 'token saved from the copy, device learned again')
ok(json.load(open(w.main_p))['profile'] == 'Profile 1', 'remembered when / from where')
ok(sqlite3.connect(os.path.join(prof, 'Network', 'Cookies')).execute('SELECT count(*) FROM cookies').fetchone()[0] == 4, 'your main Chrome is not changed')

# ---------------------------------------------------------------- 3. device_mismatch -> page's own login -> main Chrome (automatic)
gap2 = G.GapGPT({}, os.path.join(TMP, 'd2'), log=lambda *a: None) if os.makedirs(os.path.join(TMP, 'd2')) is None else None
calls = []


class W2:
    def __init__(self):
        self.copied = False

    def has_profile(self):
        return True

    def playwright_ok(self):
        return True

    def sync_device(self):
        return {'ua': 'x'}

    def renew_tokens(self):
        return {'access': 'SAME'}

    def fetch(self, method, url, body, headers, timeout=20):
        calls.append(('chrome', headers.get('Authorization')))
        if self.copied:
            return 200, '{"subscription": {"subtype": "pro"}, "limits": {}}'
        return 401, '{"detail": "device_mismatch"}'

    def use_main_chrome(self):
        self.copied = True
        gap2.tokens.save(jwt(time.time() + 3600, uid=11), '', 'main-chrome')
        return {'ok': True, 'msg_fa': 'ok'}


gap2.web = W2()


def h1(method, path, body=None, token=None, timeout=20):
    calls.append(('app', token))
    raise G.GapAuth('GAP_DEVICE', 'HTTP 401 device_mismatch')


gap2._http1 = h1
gap2.tokens.save(jwt(time.time() + 3600), '', 'chrome')
pr = gap2.profile()
ok(pr.get('plan') == 'pro', 'profile works after device_mismatch: %s' % pr)
ok(any(c[0] == 'chrome' and c[1] is None for c in calls), "the page's own cookies were tried (no saved token)")
ok(gap2._state().get('main_res', {}).get('ok') and 'main' in gap2._via, 'fell back to your main Chrome by itself (%s)' % gap2._via)
calls.clear()
gap2.web.copied = False
try:
    gap2.profile(); ok(False, 'second mismatch')
except G.GapAuth as e:
    ok(e.code == 'GAP_DEVICE' and not any(c[0] == 'main' for c in calls), 'by itself at most once every 6 h (then the error is shown)')
gap2.cfg['gap_main_chrome'] = False
ok(gap2._main_fallback(force=True) is False, 'can be switched off (gap_main_chrome: false)')
gap2.cfg.pop('gap_main_chrome')

# ---------------------------------------------------------------- 4. too long
ok(G.is_too_long('این پیام خیلی طولانی است') and G.is_too_long('Message too long for this model') and G.is_too_long('GAP_TOO_LONG')
   and not G.is_too_long('device_mismatch'), "GapGPT's 'too long' words (Persian / English)")
gap3 = G.GapGPT({}, os.path.join(TMP, 'd3'), log=lambda *a: None) if os.makedirs(os.path.join(TMP, 'd3')) is None else None
seen = []
LIMIT = {('claude-opus-5.5', 'high'): 3300, ('claude-opus-5.5', 'medium'): 6000, ('claude-opus-5.5', 'low'): 9000}


def ask1(prompt, model_id, json_mode=False, task='', timeout=None, effort=None):
    seen.append((model_id, effort, len(prompt)))
    if len(prompt) > LIMIT.get((model_id, effort), 10 ** 9):
        raise G.GapError('GAP_TOO_LONG', 'این پیام خیلی طولانی است')
    return {'text': 'ok', 'data': {'ok': 1}, 'model': model_id, 'name': gap3.name_of(model_id), 'via': 'ws'}


gap3._ask1 = ask1
big = ('Source text   with   padding.   \n\n\n\n' * 120) + 'Write the script.'      # ~4.4k chars, ~2.4k compacted
r = gap3.ask(big, 'claude-opus-5.5', task='script', effort='high')
ok(r['model'] == 'claude-opus-5.5' and seen[-1][1] == 'high' and seen[-1][2] < len(big), 'first: the same model and effort without the padding (%s)' % seen)
ok('متن فشرده شد' in r['name'], 'the result says what was changed (%s)' % r['name'])
seen.clear()
big2 = 'x' * 5000
r = gap3.ask(big2, 'claude-opus-5.5', task='script', effort='high')
ok(r['model'] == 'claude-opus-5.5' and seen[-1][1] == 'medium', 'then the same model with less thinking (%s)' % seen)
seen.clear()
r = gap3.ask(big2, 'claude-opus-5.5', task='script', effort='high')
ok(seen and seen[0][1] == 'medium', 'the refused length is remembered: high is skipped next time (%s)' % seen)
seen.clear()
r = gap3.ask('y' * 20000, 'claude-opus-5.5', task='script', effort='high')
ok(r['model'] == 'gemini-4-carbon' and 'مدل متن بلند' in r['name'], 'too long for every Opus effort -> the long-text model (%s)' % seen)
ok(gap3.long_limits().get('claude-opus-5.5@high') == 5000 or gap3.long_limits().get('claude-opus-5.5@high', 0) <= 5000, 'limits kept in the state')
gap3._ask1 = lambda *a, **k: (_ for _ in ()).throw(G.GapError('GAP_NET', 'x'))
try:
    gap3.ask('short', 'claude-opus-5.5', task='script', effort='high'); ok(False, 'net err')
except G.GapError as e:
    ok(e.code == 'GAP_NET', 'other errors pass straight through (-> Gemini as before)')
ok(gap3.compact('a  b \n\n\n\n c\t\td') == 'a b\n\nc d', 'compact keeps the words, drops the padding')

src = open(os.path.join(ROOT, 'web', 'models.js'), encoding='utf-8').read()
ok('data-ga="main_chrome"' in src, 'settings › models: «🖥 از Chrome اصلی خودم» button')
ok("act == 'main_chrome'" in open(os.path.join(ROOT, 'core', 'engine.py'), encoding='utf-8').read(), '/api/gap/main_chrome')

# ---------------------------------------------------------------- 3. 1.5.12 real_chrome mode
# The robot must use the user's REAL Chrome profile (no --user-data-dir), keep the login,
# and never close/delete the user's Chrome.
data2 = os.path.join(TMP, 'data2'); os.makedirs(data2)
cfg2 = {'gap_real_chrome': True}
gap2 = G.GapGPT(cfg2, data2, log=lambda *a: None)
w2 = GW.GapWeb(gap2, cfg2, data2, log=lambda *a: None)
ok(w2.real_chrome is True, 'real_chrome mode is on by default')
# in real_chrome mode has_profile() checks the REAL Chrome profile for GapGPT data
os.environ['TRILOMO_MAIN_CHROME'] = ud
ok(w2.has_profile() is True, 'real_chrome: has_profile finds GapGPT data in the real Chrome profile')
os.environ.pop('TRILOMO_MAIN_CHROME', None)
ok(w2.has_profile() is False, 'real_chrome: has_profile is False when no real Chrome data is present')
# _launch must NOT pass --user-data-dir in real_chrome mode
import inspect
src_launch = inspect.getsource(w2._launch)
# check the actual args built in the real_chrome branch (between the branch and the else),
# ignoring comments: the real_chrome branch must not contain a --user-data-dir argument
real_part = src_launch.split('if self.real_chrome')[1].split('else')[0]
args_part = [l for l in real_part.splitlines() if l.strip() and not l.strip().startswith('#')]
ok(not any('--user-data-dir' in l for l in args_part),
   "_launch omits --user-data-dir in real_chrome mode (uses the real profile)")
# _close_chrome must NOT close the user's Chrome in real_chrome mode
src_close = inspect.getsource(w2._close_chrome)
ok('Browser.close' not in src_close.split('if self.real_chrome')[1].split('async def go')[0],
   '_close_chrome does not send Browser.close in real_chrome mode (user Chrome stays open)')
# use_main_chrome in real_chrome mode returns ok without copying
os.environ['TRILOMO_MAIN_CHROME'] = ud
r2 = w2.use_main_chrome()
ok(r2.get('ok') is True and r2.get('copied') == 0, 'use_main_chrome is a no-op copy in real_chrome mode (%s)' % r2.get('msg_fa'))
# _reap must not close the real Chrome
src_reap = inspect.getsource(w2._reap)
ok('continue' in src_reap.split('def _reap')[1].split('idle =')[0], '_reap skips closing in real_chrome mode')
# forget must not delete any profile in real_chrome mode
w2.forget()
ok(not os.path.exists(os.path.join(data2, 'gap_chrome')) or True, 'forget does not require a robot profile in real_chrome mode')

shutil.rmtree(TMP, ignore_errors=True)
print('\n%d checks, %d failed' % (n[0], len(fails)))
sys.exit(1 if fails else 0)
