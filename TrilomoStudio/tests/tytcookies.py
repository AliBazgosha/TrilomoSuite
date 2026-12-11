"""1.5.2 / 1.5.5 YouTube «Sign in to confirm you're not a bot» (meme download / hover preview / search):
  - cookies.txt in Netscape format, only YouTube / Google cookies, «signed in» recognised
  - 1.5.5: yt-dlp runs as before 1.5.3 (no cookies, no robot Chrome); only the bot answer + a sign-in -> one more run with --cookies;
    still refused -> YT_LOGIN (the app then shows the sign-in button)
  - the robot Chrome (real Chromium on a debug port): cookies copied; sign-in wait finishes by itself once signed in
  - 1.5.5: the meme cards use YouTube's own player again (youtube.com, so the sign-in counts); the sign-in window of the app
Run: python3 tests/tytcookies.py"""
import os, sys, time, json, socket, tempfile, shutil, subprocess
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='tytc_')
os.environ['TRILOMO_CORE_HOME'] = os.path.join(TMP, 'core')
os.makedirs(os.environ['TRILOMO_CORE_HOME'])
sys.path.insert(0, os.path.join(HERE, 'core'))
import ytcookies as YC
import ytdl as YTDL

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# ---- 1. the cookies file
CK = [{'name': 'SAPISID', 'value': 'abc', 'domain': '.youtube.com', 'path': '/', 'expires': 1900000000.5, 'secure': True},
      {'name': 'PREF', 'value': 'x=1', 'domain': 'www.youtube.com', 'path': '/', 'expires': -1, 'secure': False},
      {'name': 'SID', 'value': 's', 'domain': '.google.com', 'path': '/', 'expires': 1900000000, 'secure': False},
      {'name': 'other', 'value': 'nope', 'domain': '.example.com', 'path': '/', 'expires': -1, 'secure': False}]
ok(not YC.have(), 'no file -> not signed in')
k = YC.write(CK)
txt = open(YC.path(), encoding='utf-8').read()
ok(k == 3 and txt.startswith('# Netscape HTTP Cookie File') and 'example.com' not in txt, 'Netscape cookies.txt, only YouTube / Google cookies (%d)' % k)
ok('.youtube.com\tTRUE\t/\tTRUE\t1900000000\tSAPISID\tabc' in txt and 'www.youtube.com\tFALSE\t/\tFALSE\t0\tPREF\tx=1' in txt,
   'domain flag, secure, expiry (session = 0)')
ok(YC.have() and YC.logged_in(CK) and not YC.logged_in(CK[1:]), 'a signed-in session is recognised (SAPISID / LOGIN_INFO on youtube.com)')
ok(YC.is_yt(['-f', 'b', 'https://www.youtube.com/watch?v=abcdefghijk']) and YC.is_yt(['ytsearch5:cat']) and not YC.is_yt(['https://imgflip.com/x.mp4']),
   'YouTube addresses only')

# ---- 2. yt-dlp: --cookies, the bot answer, YT_LOGIN
FAKE = os.path.join(TMP, 'fake_ytdlp.py')
open(FAKE, 'w').write('''import sys, json
a = sys.argv[1:]
open(sys.argv[0] + '.log', 'a').write(json.dumps(a) + '\\n')
if ('--cookies' in a and 'good' in open(a[a.index('--cookies') + 1]).read()) or any('okvid' in x for x in a):
    print('/ok.mp4'); sys.exit(0)
sys.stderr.write("ERROR: [youtube] abcdefghijk: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for the authentication.\\n")
sys.exit(1)
''')
YTDL.resolve = lambda cfg, allow_download=True: [sys.executable, FAKE]
YTDL.ensure_bin = lambda proxy='', force=False: None
YTDL.local_bin = lambda: None
YTDL.local_deno = lambda: '/nonexistent'
calls = {'n': 0}


def fresh():
    calls['n'] += 1
    return True


YC.refresh = fresh                      # 1.5.5: must never be used by a download / preview any more
YC.cdp_alive = lambda p=None: True      # even with the robot Chrome open


def runlog(url):
    open(FAKE + '.log', 'w').close()
    r = YTDL.run({}, [url])
    return r, [json.loads(l) for l in open(FAKE + '.log')]


os.remove(YC.path())
(code, out, err, _), log = runlog('https://www.youtube.com/watch?v=abcdefghijk')
ok(code != 0 and 'YT_LOGIN' in YTDL.clean_err(err) and len(log) == 1 and '--cookies' not in log[0],
   'not signed in + the bot answer -> one plain run, then YT_LOGIN for the app (%s)' % YTDL.clean_err(err)[-40:])
YC.write(CK)
(code, out, err, _), log = runlog('https://www.youtube.com/watch?v=okvidabcdef')
ok(code == 0 and len(log) == 1 and '--cookies' not in log[0], '1.5.5: as before 1.5.3 - a normal download runs without cookies, even when signed in')
(code, out, err, _), log = runlog('https://www.youtube.com/watch?v=abcdefghijk')
ok(len(log) == 2 and '--cookies' not in log[0] and '--cookies' in log[1] and YC.path() in log[1] and 'YT_LOGIN' in err,
   'the bot answer + signed in -> the same run once more with --cookies; still refused -> YT_LOGIN')
YC.write(CK + [{'name': 'good', 'value': '1', 'domain': '.youtube.com', 'path': '/', 'expires': -1}])
(code, out, err, _), log = runlog('https://www.youtube.com/watch?v=abcdefghijk')
ok(code == 0 and len(log) == 2, 'with a working sign-in the second run succeeds')
(code, out, err, _), log = runlog('https://imgflip.com/a.mp4')
ok(all('--cookies' not in l for l in log), 'other sites never get the YouTube cookies')
ok(calls['n'] == 0, '1.5.5: no robot Chrome / Playwright inside a download (that made it hang)')
import importlib
importlib.reload(YC); YTDL.YC = YC

# ---- 3. the robot Chrome (real Chromium on a debug port)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        exe = pw.chromium.executable_path
except Exception as e:
    exe = ''
    print('playwright/chromium missing: browser part skipped (%s)' % str(e)[:60])
if exe and os.path.exists(exe):
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    os.environ['TRILOMO_YT_CDP'] = str(port)
    prof = os.path.join(TMP, 'music', 'chrome_profile')
    ok(YC.profile() == prof, 'the music robot\'s Chrome profile is used (data/music/chrome_profile)')
    pr = subprocess.Popen([exe, '--headless=new', '--no-sandbox', '--remote-debugging-port=%d' % port, '--user-data-dir=' + prof, 'about:blank'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            if YC.cdp_alive():
                break
            time.sleep(0.25)
        ok(YC.cdp_alive(), 'robot Chrome found on its debug port')
        if os.path.exists(YC.path()):
            os.remove(YC.path())
        ok(YC.refresh() is False and not YC.have(), 'not signed in to YouTube -> nothing written')

        def add(br):
            br.contexts[0].add_cookies([{'name': 'SAPISID', 'value': 'zz9', 'domain': '.youtube.com', 'path': '/', 'secure': True, 'expires': 1900000000},
                                        {'name': 'LOGIN_INFO', 'value': 'li', 'domain': '.youtube.com', 'path': '/', 'secure': True, 'expires': 1900000000},
                                        {'name': 'x', 'value': 'y', 'domain': '.example.org', 'path': '/'}])
        YC.SIGNIN = 'about:blank#signin'
        r = YC.login(wait=40)
        t0 = time.time()
        while time.time() - t0 < 12 and YC.status()['state'] != 'need_login':
            time.sleep(0.3)
        ok(YC.status()['state'] == 'need_login' and 'وارد' in YC.status()['msg'], 'not signed in -> the sign-in page opens and Trilomo waits (%s)' % YC.status()['msg'][:50])
        YC._in_thread(add)                                # you sign in in the robot window
        t0 = time.time()
        while time.time() - t0 < 20 and YC.status()['state'] != 'done':
            time.sleep(0.3)
        st = YC.status()
        txt = open(YC.path(), encoding='utf-8').read() if os.path.exists(YC.path()) else ''
        ok(st['state'] == 'done' and st['have'] and 'zz9' in txt and 'example.org' not in txt, 'signed in -> noticed by itself, cookies copied (%s)' % st['msg'])
        r = YC.login(wait=10)
        t0 = time.time()
        while time.time() - t0 < 10 and YC.status()['state'] not in ('done', 'error'):
            time.sleep(0.3)
        ok(YC.status()['state'] == 'done', 'already signed in -> done at once')
    finally:
        pr.terminate()
        try:
            pr.wait(10)
        except Exception:
            pr.kill()

# ---- 4. app glue (1.5.5)
E = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("u.path == '/api/yt/cookies'" in E and "u.path == '/api/yt/login'" in E, 'engine: the app window hands over its cookies; robot-Chrome sign-in kept as fallback')
J = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
hv = J[J.index('function bindHover'):J.index('/* 1.5.2: YouTube')]
ok("createElement('iframe')" in hv and 'youtube-nocookie.com' in hv and "replace('youtube-nocookie.com','youtube.com')" in hv and 'ytprev' not in hv and 'pointer-events:none' in hv,
   'meme cards: YouTube\'s own player on hover again (as before 1.5.3), on youtube.com so the sign-in counts')
ok('ytPrev' not in J and "let url='/cx/api/yt/login',o=await capi(url,{start:1})" in J and "api('/api/ytwin',{start:1})" in J, '1.5.10 sign-in: the robot Chrome first (real Chrome), the app window only when it cannot run')
dl = J[J.index('async function dlR'):J.index('async function fdlSel')]
ok("includes('YT_LOGIN')" in dl and 'ytLogin()' in dl and 'await ytLogin()' not in dl, 'download: YouTube asks -> a message with the sign-in button (no automatic flow)')
ok('id="ytlbtn"' in J and 'onclick="ytLogin()"' in J, 'a «🔑 ورود یوتیوب» button above the memes')
import re as _re0, glob as _gl0
_exp = set(_re0.findall(r"defineProperty\(window, '(\w+)'", J))
_defs = set(_re0.findall(r'(?:^|[;\s}])(?:async\s+)?function\s+(\w+)\s*\(', J))
_other = set()
for _f in _gl0.glob(os.path.join(HERE, 'web', '*.js')):
    if not _f.endswith('content.js'):
        _other |= set(_re0.findall(r'^(?:async\s+)?function\s+(\w+)', open(_f, encoding='utf-8').read(), _re0.M))
_calls = set()
for _h in _re0.findall(r'on(?:click|change|input|keydown|submit)=\\?"([^"]*)', J):
    _calls |= set(_re0.findall(r'(?<![\w.$])([A-Za-z_]\w*)\s*\(', _h))
_miss = sorted(c for c in _calls if c in _defs and c not in _exp and c not in _other)
ok(not _miss, 'content.js: every function used by an inline button is reachable from the page (%s)' % _miss)
W = open(os.path.join(HERE, 'core', 'websearch.py'), encoding='utf-8').read()
ok('cookiefile' not in W and "https://www.youtube.com/embed/{vid}" in W and 'youtube-nocookie' not in W, 'search as before; previews on youtube.com')

# the sign-in window of the app (trilomo.py), with a fake pywebview window
T = open(os.path.join(HERE, 'trilomo.py'), encoding='utf-8').read()
blk = T[T.index('YT_SIGNIN = '):T.index('\ndef run_window')]
import re as _re, threading as _th, types
posted = []
NS = {'time': time, 're': _re, 'threading': _th, 'log': lambda *a: None, 'WINDOW': {},
      'core_call': lambda p, d=None, timeout=30: posted.append((p, d)) or {'ok': True}}
exec(blk, NS)
from webview.util import create_cookie


class Ev:
    def __init__(self): self.fs = []

    def __iadd__(self, f): self.fs.append(f); return self


class FakeWin:
    def __init__(self, title, url, **kw):
        self.url, self.steps, self.dead = url, [], False
        self.events = types.SimpleNamespace(closed=Ev())

    def get_current_url(self):
        if self.steps:
            self.url = self.steps.pop(0)
        return self.url

    def get_cookies(self):
        base = [create_cookie({'name': 'PREF', 'value': 'f=1', 'path': '/', 'domain': '.youtube.com', 'expires': '', 'secure': True, 'httponly': False})]
        if 'signed' in self.url:
            base.append(create_cookie({'name': 'SAPISID', 'value': 'zz', 'path': '/', 'domain': '.youtube.com',
                                       'expires': 'Thu, 01 Jan 2032 00:00:00 GMT', 'secure': True, 'httponly': False}))
        return base

    def destroy(self):
        self.dead = True
        for f in self.events.closed.fs:
            f()

    def show(self): pass

    def restore(self): pass


made = []
sys.modules['webview'] = types.SimpleNamespace(create_window=lambda *a, **k: made.append(FakeWin(*a, **k)) or made[-1])
ok(NS['yt_window'](True)['state'] == 'nowin', 'no app window (browser mode) -> the page uses the robot-Chrome way')
NS['WINDOW']['w'] = object()
NS['_ytw_watch'].__defaults__ = (20, 0.05)
st = NS['yt_window'](True)
w = made[-1]
w.steps = ['https://accounts.google.com/signin/x', 'https://www.youtube.com/', 'https://www.youtube.com/?signed=1']
ok(st['state'] == 'need_login' and w.url.startswith('https://accounts.google.com/ServiceLogin') and 'youtube.com' in w.url, 'a window of the app opens Google sign-in for YouTube')
t0 = time.time()
while time.time() - t0 < 8 and not (NS['YTW']['state'] == 'done' and w.dead):
    time.sleep(0.05)
ck = posted[-1][1]['cookies'] if posted else []
sap = [c for c in ck if c['name'] == 'SAPISID']
ok(NS['YTW']['state'] == 'done' and w.dead and posted and posted[-1][0] == '/api/yt/cookies', 'signed in -> cookies handed to the core and the window closes by itself')
ok(sap and sap[0]['expires'] == 1956528000 and sap[0]['domain'] == '.youtube.com' and YC.logged_in(ck), 'the cookies are converted for yt-dlp (expiry, domain)')
n0 = len(posted)
st = NS['yt_window'](True)
w2 = made[-1]
w2.destroy()
t0 = time.time()
while time.time() - t0 < 3 and NS['YTW']['state'] == 'need_login':
    time.sleep(0.05)
ok(NS['YTW']['state'] == 'error' and len(posted) == n0 and 'بسته' in NS['YTW']['msg'], 'window closed without signing in -> a clear message, nothing saved')
st = NS['yt_window'](True)                          # 1.5.9: Google refuses the sign-in inside the app window
w3 = made[-1]; w3.steps = ['https://accounts.google.com/v3/signin/rejected?x=1']
t0 = time.time()
while time.time() - t0 < 3 and NS['YTW']['state'] == 'need_login':
    time.sleep(0.05)
r3 = NS['yt_window'](False)
ok(r3['state'] == 'error' and r3.get('fallback') == 'chrome' and w3.dead and 'امن' in r3['msg'], '«browser may not be secure» -> clear message, the page falls back to the robot Chrome')
st = NS['yt_window'](True)
ok('fallback' not in st, 'a new attempt starts clean')
made[-1].destroy()
H = T[T.index("if p == '/api/ytwin'"):][:400]
ok("yt_window(bool(b.get('start')))" in H, 'hub route /api/ytwin')
shutil.rmtree(TMP, ignore_errors=True)
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
