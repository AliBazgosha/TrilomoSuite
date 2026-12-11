"""1.5.1 the music robot's sign-in wait (YouTube Studio), in a real Chromium with fake Google / Studio pages:
  - the dashboard open in ANOTHER tab of the robot's Chrome is found
  - the channel id is read from the page when the address bar has no /channel/UC…
  - «ادامه» while still on Google sign-in -> a clear message (never silence), and the wait goes on
  - the dashboard reached later (new tab) is picked up without another click
  - Studio's channel picker -> "choose your channel"
  - the Audio Library of that channel is opened
Run: python3 tests/tmusiclogin.py"""
import os, sys, threading, types, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import musicbot as MB

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print('playwright missing: skipped'); print('0/0 passed'); sys.exit(0)

TMP = tempfile.mkdtemp(prefix='tmusiclogin_')
said = []
MB._say = lambda m, status=None, pct=None: said.append((status, m))
MB.X['M'] = types.SimpleNamespace(lib_dir=lambda: TMP)
MB._pause = lambda a=0, b=0: None


def html(body, cfg=''):
    return '<html><head><script>%s</script></head><body>%s</body></html>' % (cfg, body)


def later(sec, f):
    t = threading.Timer(sec, f); t.daemon = True; t.start()


def route(r):
    u = r.request.url
    if 'accounts.google' in u:
        r.fulfill(body=html('Sign in'), content_type='text/html')
    elif '/channel/UC' in u:
        r.fulfill(body=html('Channel dashboard'), content_type='text/html')
    elif 'cfg' in u:
        r.fulfill(body=html('Dashboard', "window.ytcfg={data_:{CHANNEL_ID:'UCabcdefghij1234567890'}}"), content_type='text/html')
    else:
        r.fulfill(body=html('Choose a channel'), content_type='text/html')


try:
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception as e:
            print('chromium missing: skipped (%s)' % str(e)[:80]); print('0/0 passed'); sys.exit(0)
        ctx = br.new_context()
        ctx.route('**/*', route)
        MB.STUDIO = 'https://studio.youtube.com/'
        p1 = ctx.new_page(); p1.goto('https://studio.youtube.com/')
        p2 = ctx.new_page(); p2.goto('https://studio.youtube.com/channel/UCzzzzzzzzzz1234567890')
        ok(MB._wait_login(p1, 'need') == 'UCzzzzzzzzzz1234567890', 'the dashboard open in another tab is found at once')
        p2.close()
        p1.goto('https://studio.youtube.com/cfg')
        ok(MB._wait_login(p1, 'need') == 'UCabcdefghij1234567890', 'the channel id is read from the page when the address has none')
        # still on sign-in: «ادامه» -> a clear message; then the dashboard shows up in a new tab -> picked up by itself
        p1.goto('https://accounts.google.com/signin'); said.clear(); MB.STUDIO = 'https://accounts.google.com/again'
        snaps = []

        def snap(page, tag):
            snaps.append(tag)
            if len(snaps) == 1:
                ctx.new_page().goto('https://studio.youtube.com/channel/UCyyyyyyyyyy1234567890')
        MB._snap = snap
        later(1, MB.cont); later(17, MB.cont)
        c = MB._wait_login(p1, 'need')
        ok(any('ورود گوگل' in m for s, m in said), '«ادامه» while still signing in -> a clear message (not silence)')
        ok(snaps == ['login'], 'a screenshot is kept for that case')
        ok(c == 'UCyyyyyyyyyy1234567890', 'a dashboard opened later in a new tab is picked up')
        for p in ctx.pages:
            if p is not p1:
                p.close()
        MB.STUDIO = 'https://studio.youtube.com/'; p1.goto('https://studio.youtube.com/'); said.clear(); MB._snap = lambda p, t: None
        later(1, MB.cont); later(16, lambda: (MB.STOP.set(), MB.CONT.set()))
        ok(MB._wait_login(p1, 'need') == '', 'stopped while waiting -> no channel')
        MB.STOP.clear()
        ok(any('انتخاب' in m for s, m in said), 'Studio\'s channel picker -> "choose your channel"')
        r = MB._goto_library(p1, 'UCqqqqqqqqqq1234567890')
        ok(r is False and '/channel/UCqqqqqqqqqq1234567890/' in p1.url, 'the Audio Library of that channel is tried; a dashboard is not taken for it (tmusiclib: the real page)')
        br.close()
finally:
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
src = open(os.path.join(HERE, 'musicbot.py'), encoding='utf-8').read()
ok('chan = _wait_login(' in src and '_goto_library(page, chan)' in src, 'the robot uses the channel the wait found')
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
