"""1.5.10 YouTube sign-in from the top of the app + the meme cards' download button.
  - a «🔑 ورود یوتیوب» button always in the title bar (memes AND music use it); ✅ when signed in
  - sign-in: the robot Chrome first (real Chrome; signed in to Studio there = done at once), the app window only when that Chrome
    can't run, a cookies.txt file from your own browser as the last resort
  - ✅ دانلود has its own full row on finder / saved cards (v4 buttons squeezed it to nothing)
Run: python3 tests/tytsignin.py"""
import os, sys, json, re, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'core'))
W = os.path.join(HERE, 'web')
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# ---- core: cookies.txt import
TMP = tempfile.mkdtemp(prefix='tyts_'); os.environ['TRILOMO_CORE_HOME'] = TMP
import ytcookies as YC
r = YC.import_txt('hello world')
ok(not r['ok'] and 'Netscape' in r['msg'], 'not a cookies.txt -> clear message')
r = YC.import_txt('# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1900000000\tPREF\tf=1\n')
ok(not r['ok'] and not YC.have(), 'cookies without a YouTube sign-in -> refused, nothing written')
txt = ('# Netscape HTTP Cookie File\n#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1900000000\tLOGIN_INFO\tli\n.youtube.com\tTRUE\t/\tTRUE\t1900000000\tSAPISID\tzz\n'
       '.bank.example\tTRUE\t/\tTRUE\t1900000000\tsess\tSECRET\n')
r = YC.import_txt(txt)
body = open(YC.path(), encoding='utf-8').read()
ok(r['ok'] and YC.have() and 'SAPISID\tzz' in body and 'LOGIN_INFO' in body, 'a signed-in cookies.txt -> yt-dlp\'s file (HttpOnly lines too)')
ok('SECRET' not in body and 'bank' not in body, 'only YouTube / Google cookies are kept')
E = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("u.path == '/api/yt/import'" in E and 'YC.import_txt' in E, 'core route /api/yt/import')
M = open(os.path.join(HERE, 'musiccol.py'), encoding='utf-8').read() + open(os.path.join(W, 'music.js'), encoding='utf-8').read()
ok('صفحه‌ی میم‌ها' not in M and 'بالای برنامه' in M and 'ytLogin()' in M, 'music: the message points to the button at the top (+ a button right there)')

# ---- browser
idx = open(os.path.join(W, 'index.html'), encoding='utf-8').read()
head = idx[idx.index('<header id="title"'):idx.index('</header>') + 9]
PAGE = ('<html><head><meta charset=utf-8>' + ''.join('<link rel=stylesheet href="/web/%s">' % c for c in ('app.css', 'content.css', 'v3.css', 'v4.css')) +
        '</head><body>' + head + '<div id="pg-cx"></div><script>window.S={st:{native:true}};window.PAGES={};window.$=q=>document.querySelector(q);'
        'window.$$=q=>[...document.querySelectorAll(q)];window.CALLS=[];window.HUB={core:[],have:false,win:[]};'
        'function api(u,b){CALLS.push(["hub",u,b]);return Promise.resolve(HUB.win.length?HUB.win.shift():{state:"nowin"})}</script>'
        '<script src="/web/content.js"></script></body></html>')
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    br = pw.chromium.launch(); pg = br.new_page(viewport={'width': 1300, 'height': 900})
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))

    def route(rq):
        u = rq.request.url
        if u.startswith('https://app.local/web/'):
            f = os.path.join(W, u.split('/web/')[1].split('?')[0])
            if os.path.exists(f):
                return rq.fulfill(body=open(f, 'rb').read(), content_type='text/css; charset=utf-8' if f.endswith('.css') else 'application/javascript; charset=utf-8')
            return rq.fulfill(status=404, body='')
        if '/cx/api/yt/' in u:
            b = json.loads(rq.request.post_data or '{}')
            pg_calls.append([u.split('/cx')[1], b])
            if u.endswith('/import'):
                return rq.fulfill(json={'ok': True, 'msg': 'imported', 'have': True})
            q = state['core']
            if b.get('start') == 1 or b.get('start') == 0:
                return rq.fulfill(json=q.pop(0) if q else {'state': 'idle', 'msg': '', 'have': state['have']})
        if '/cx/api/' in u:
            return rq.fulfill(json={})
        if u == 'https://app.local/':
            return rq.fulfill(body=PAGE, content_type='text/html; charset=utf-8')
        return rq.fulfill(body='')
    pg_calls = []; state = {'core': [], 'have': False}
    pg.route('**/*', route); pg.goto('https://app.local/'); pg.wait_for_timeout(2200)
    b = pg.query_selector('#title #ytBtn')
    ok(b is not None and b.is_visible(), 'a «🔑 ورود یوتیوب» button in the title bar of the app (every page)')
    ok(b and 'ورود یوتیوب' in b.inner_text(), 'not signed in -> «🔑 ورود یوتیوب» (%s)' % (b.inner_text() if b else ''))
    bb = b.bounding_box() if b else None
    ok(bb and bb['width'] > 80 and bb['height'] >= 24, 'clearly visible (%s)' % bb)
    # robot Chrome path: working -> need_login -> done
    pg.evaluate("window.setTimeout0=window.setTimeout;window.setTimeout=(f,t)=>window.setTimeout0(f,Math.min(t||0,40))")
    state['core'] = [{'state': 'working', 'msg': 'opening Chrome'}, {'state': 'need_login', 'msg': 'sign in in the robot Chrome'}, {'state': 'done', 'msg': 'ورود یوتیوب انجام شد ✓', 'have': True}]
    state['have'] = True
    pg.click('#ytBtn'); pg.wait_for_timeout(900)
    starts = [c for c in pg_calls if c[1].get('start') == 1]
    ok(starts and starts[0][0] == '/api/yt/login', 'click -> the robot Chrome sign-in first')
    ok(not [c for c in pg.evaluate('CALLS') if c[1] == '/api/ytwin'], 'robot Chrome worked -> no app window')
    pg.wait_for_timeout(600)
    ok('وصل' in pg.inner_text('#ytBtn') and '✅' in pg.inner_text('#ytlbar'), 'signed in -> «✅ یوتیوب وصل است» + message')
    # no Chrome on the PC -> the app window
    pg_calls.clear(); pg.evaluate("CALLS.length=0; HUB.win=[{state:'need_login',msg:'app window'},{state:'done',msg:'ok via window'}]")
    state['core'] = [{'state': 'error', 'msg': 'Google Chrome پیدا نشد؛ آن را نصب کن.'}]
    pg.evaluate('ytLogin()'); pg.wait_for_timeout(900)
    ok(any(c[1] == '/api/ytwin' and c[2] == {'start': 1} for c in pg.evaluate('CALLS')), 'no Chrome -> the app\'s own sign-in window')
    # the robot Chrome window was closed by you -> no surprise second window, cookies.txt offered
    pg.wait_for_timeout(300); pg_calls.clear(); pg.evaluate("CALLS.length=0")
    state['core'] = [{'state': 'error', 'msg': 'پنجره‌ی Chrome ربات بسته شد؛ دوباره «ورود یوتیوب» را بزن.'}]
    pg.evaluate('ytLogin()'); pg.wait_for_timeout(700)
    ok(not [c for c in pg.evaluate('CALLS') if c[1] == '/api/ytwin'] and 'cookies.txt' in pg.inner_text('#ytlbar'), 'robot window closed -> message + «📄 فایل cookies.txt», no extra window')
    # cookies.txt from your own browser
    pg.evaluate('ytCookieFile()'); ck = os.path.join(TMP, 'cookies.txt'); open(ck, 'w').write(txt)
    pg.set_input_files('#ytckfile', ck); pg.wait_for_timeout(500)
    imp = [c for c in pg_calls if c[0] == '/api/yt/import']
    ok(imp and 'SAPISID' in imp[0][1]['txt'], 'cookies.txt file -> sent to the core')
    # the download button on finder cards
    pg.evaluate("document.querySelectorAll('#cx .view').forEach(v=>v.classList.remove('on'));document.getElementById('v-finder').classList.add('on')")
    res = [{'rid': 'yt:a', 'source': 'youtube', 'kind': 'video', 'title': 'Shocked cat', 'author': 'x', 'thumb': '', 'page': 'https://www.youtube.com/watch?v=abcdefghijk', 'lic': 'ref'},
           {'rid': 'pex:1', 'source': 'pexels', 'kind': 'video', 'title': 'Forest', 'author': 'y', 'thumb': '', 'page': 'https://pexels.com/1', 'lic': 'cc0'}]
    pg.evaluate("(r)=>{F.res=r;F.have={};F.plan={plan:{},counts:{YouTube:1}};F.sel=new Set();F.kind='';drawFinder()}", res); pg.wait_for_timeout(300)
    for k, c in enumerate(pg.query_selector_all('#fres .wcard')):
        btn = c.query_selector('.acts > .btn:first-child'); acts = c.query_selector('.acts')
        w, aw = btn.bounding_box()['width'], acts.bounding_box()['width']
        ok('دانلود' in btn.inner_text() and w > aw * 0.8, 'card %d: «✅ دانلود» on its own full row (%d of %d px)' % (k, w, aw))
    ok(not pg.query_selector('.ytbig'), 'no preview button on the cards')
    ok(not errs, 'no page errors %s' % errs[:2])
    br.close()
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
