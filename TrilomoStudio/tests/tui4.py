"""1.4.0: design v4 «Prism Lagoon» — new porcelain light theme, refreshed night theme, motion layer (tilt, magnetic,
reveal, fireflies, circular theme switch, intro). Static checks + a real browser run (if Chromium is here):
no page errors, decorations applied, the theme switch really flips the theme, calm/off keep everything visible."""
import os, sys, re, subprocess, socket, time, asyncio, glob, shutil
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


W = lambda p: open(os.path.join(HERE, 'web', p), encoding='utf-8').read()
idx, css, js = W('index.html'), W('v4.css'), W('v4.js')
ok(idx.index('/web/v3.css') < idx.index('/web/v4.css') and idx.index('/web/motion.js') < idx.index('/web/v4.js'), 'v4 loads after v3 (css) and after motion.js (js)')
ok(os.path.getsize(os.path.join(HERE, 'web', 'img', 'hero_day.webp')) > 20000, 'day hero picture shipped')
light = css[css.index('html[data-theme=light]{'):]
light = light[:light.index('}')]
ok('--bg:#edf0e8' in light and '--panel:#f8f9f3' in light and '--text:#26332b' in light, '1.4.1 light = sage & lagoon (soft off-white, soft ink), not the old sand')
ok(not re.search(r'#0f86d6|#1f8fd6|15,134,214|#2ba7d8|#6948d6', light), '1.4.1: no blue / violet in the light tokens (green instead)')
lightrules = '\n'.join(l for l in css.split('\n') if l.startswith('html[data-theme=light]'))
ok(not re.search(r'background:#fff[;}]|#ffffff', lightrules), '1.4.1: no pure-white surfaces in the light rules (soft contrast)')
ok("'232,160,60' : '63,150,100'" in js, '1.4.1: day particles are green/amber, not blue')
ok(not re.search(r'#f6f1e7|#efe8da|rgba\(60,40,10', light), 'no warm sand tokens left in the v4 light theme')
ok('hero_day.webp' in css, 'light hero uses the morning picture')
for lv in ('calm', 'off'):
    ok('html[data-motion=%s]' % lv in css, 'motion level %s handled in css' % lv)
ok("H.dataset.motion" in js and 'off()' in js and 'full()' in js, 'v4.js checks the motion level')
ok('startViewTransition' in js and "pseudoElement: '::view-transition-new(root)'" in js and 'vt-theme' in css, 'circular theme reveal')
ok('url(' not in js.replace('url(/web/', '') or 'http' not in js, 'no network resources in v4.js')
ok(not re.search(r'https?://(?!www\.w3\.org/2000/svg)', css.replace("%3Csvg xmlns='http://www.w3.org/2000/svg'", '')), 'no network resources in v4.css (only the svg xmlns)')
node = shutil.which('node')
if node:
    ok(subprocess.run([node, '--check', os.path.join(HERE, 'web', 'v4.js')]).returncode == 0, 'node --check v4.js')

try:
    from playwright.async_api import async_playwright
    have = bool(glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium*')))
except Exception:
    have = False


def free():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


if not have:
    print('SKIP browser run (no playwright/chromium)')
else:
    # the real Trilomo server (already running on 8700, or started here without window/engines)
    import urllib.request
    BASE = 'http://127.0.0.1:8700'
    def up():
        try:
            return urllib.request.urlopen(BASE + '/web/v4.js', timeout=1.5).status == 200
        except Exception:
            return False
    proc = None
    if not up():
        proc = subprocess.Popen([sys.executable, os.path.join(HERE, 'trilomo.py'), '--no-window', '--no-autostart'], cwd=HERE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            if up():
                break
            time.sleep(0.25)
    port = 8700

    async def run():
        res = {}
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            for theme, motion in (('dark', 'full'), ('light', 'full'), ('light', 'calm'), ('dark', 'off')):
                ctx = await b.new_context(viewport={'width': 1366, 'height': 820})
                await ctx.add_init_script("localStorage.setItem('trilomo-theme','%s');localStorage.setItem('trilomo-motion',JSON.stringify({level:'%s',set:true}));sessionStorage.setItem('trilomo-v4-intro','1')" % (theme, motion))
                p = await ctx.new_page(); errs = []
                p.on('pageerror', lambda e: errs.append(str(e)))
                await p.goto('http://127.0.0.1:%d/' % port); await asyncio.sleep(2.2)
                r = await p.evaluate("""() => ({
                  v4: !!window.V4, grain: !!document.getElementById('v4grain'), prog: !!document.getElementById('v4prog'),
                  hero: !!document.querySelector('.hero #v4fx'), edge: document.querySelectorAll('.stagecard .v4edge').length,
                  tilt: document.querySelectorAll('.stagecard.v4t').length, mag: document.querySelectorAll('.btn.pri.v4m').length,
                  wm: document.querySelectorAll('.stagecard .v4wm').length, bg: getComputedStyle(document.body).backgroundColor,
                  hidden: [...document.querySelectorAll('.page.on .stagecard')].filter(e => { const s = getComputedStyle(e); return e.getBoundingClientRect().top < innerHeight && +s.opacity < .5 && !e.classList.contains('v3-in') }).length })""")
                if motion == 'full':
                    await p.click('#themeBtn'); await asyncio.sleep(1.9)
                    r['after'] = await p.evaluate("document.documentElement.dataset.theme")
                    r['vtleft'] = await p.evaluate("document.documentElement.classList.contains('vt-theme')")
                if motion != 'full':
                    await p.evaluate("document.querySelector('.page.on').scrollTop=99999"); await asyncio.sleep(1.2)
                    r['below'] = await p.evaluate("(()=>{const pr=document.querySelector('.page.on').getBoundingClientRect();return [...document.querySelectorAll('.page.on .v4-rv:not(.v4-in)')].filter(e=>{const b=e.getBoundingClientRect();return b.top<pr.bottom-40&&b.bottom>pr.top+40}).length})()")
                r['errs'] = errs
                res[(theme, motion)] = r
                await ctx.close()
            await b.close()
        return res
    R = asyncio.run(run())
    for (theme, motion), r in R.items():
        tag = '%s/%s' % (theme, motion)
        ok(not r['errs'], tag + ': no page errors %s' % (r['errs'][:2] or ''))
        ok(r['v4'] and r['grain'] and r['prog'], tag + ': v4 layers present')
        ok(r['hero'] and r['edge'] >= 9 and r['tilt'] >= 9 and r['wm'] >= 9 and r['mag'] >= 1, tag + ': hero canvas, prism edges, tilt, numbers, magnetic buttons')
        ok(r['hidden'] == 0, tag + ': nothing on screen is left invisible')
        if theme == 'light' and motion == 'calm':
            ok(r['bg'] in ('rgb(237, 240, 232)',), tag + ': sage background (%s)' % r['bg'])
        if 'after' in r:
            ok(r['after'] == ('light' if theme == 'dark' else 'dark') and not r['vtleft'], tag + ': theme button flips the theme (circular reveal) and cleans up (%s, vt=%s)' % (r['after'], r['vtleft']))
        if 'below' in r:
            ok(r['below'] == 0, tag + ': scrolled content is visible (reveal never hides it)')
    if proc:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()

print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
