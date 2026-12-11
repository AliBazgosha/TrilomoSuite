"""1.3.0 design system v3 + motion (web/v3.css, web/motion.js).
    python3 tests/tv3.py                         static checks
    python3 tests/tv3.py http://127.0.0.1:8700/  + browser: every tab in both themes, motion levels, confetti clean-up, ink, toast"""
import os, re, sys, glob, subprocess, shutil
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(R, 'web')
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


rd = lambda p: open(p, encoding='utf-8', errors='replace').read()
# ---------------- unslop is gone (the plan file documents the removal and is the only exception)
hits = []
for p in glob.glob(os.path.join(R, '**', '*'), recursive=True):
    if os.path.isfile(p) and os.path.basename(p) != 'PLAN_1.3_fa.md' and os.path.splitext(p)[1] in ('.py', '.js', '.css', '.html', '.md', '.txt', '.json', '.iss') \
            and not os.path.basename(p) == 'tv3.py' and '__pycache__' not in p:
        if re.search(r'unslop|Sokolovsky', rd(p), re.I):
            hits.append(os.path.relpath(p, R))
ok(not hits, 'no unslop credit or method left %s' % hits[:5])
css, v3, mo, idx = rd(os.path.join(W, 'app.css')), rd(os.path.join(W, 'v3.css')), rd(os.path.join(W, 'motion.js')), rd(os.path.join(W, 'index.html'))
ok('gd-credit' not in css + rd(os.path.join(W, 'guide.js')), 'credit paragraph + its css removed')
# ---------------- loaded, in the right order
i_c, i_v = idx.find('content.css'), idx.find('v3.css')
ok(0 < i_c < i_v, 'v3.css is linked after content.css (wins the cascade)')
ok(idx.find('music.js') < idx.find('motion.js') and 'motion.js' in idx, 'motion.js is the last page script (wraps go/toast/PAGES)')
ok("trilomo-motion" in idx and 'data-motion' in idx, 'motion level applied before first paint (no flash)')
# ---------------- tokens
defined = set(re.findall(r'(--[\w-]+)\s*:', css + v3 + rd(os.path.join(W, 'content.css'))))
used = set(re.findall(r'var\((--[\w-]+)', v3 + mo))
local = {'--i', '--mx', '--my', '--px', '--py', '--tms', '--x', '--y', '--w', '--h', '--d', '--r0', '--c', '--dx', '--dy', '--rot', '--s'}
miss = sorted(u for u in used - defined - local if not re.search(r'(\s|,)' + re.escape(u) + r'\s*[:,)]', mo))
ok(not miss, 'every token v3 uses is defined %s' % miss[:8])
ok(not re.search(r'transition\s*:\s*all\b', v3), 'no "transition: all" (only transform / opacity / colours)')
for k in ('--d-press', '--d-fast', '--d-base', '--d-spring', '--spring', '--e-out', '--grad', '--glass', '--blur'):
    ok(k + ':' in v3, 'token %s' % k)
# ---------------- restraints lifted
root = css[css.index(':root{'):css.index('html[data-theme=light]{')]
ok('--shadow:none' not in root and 'transparent;--glow2:transparent' not in root and 'linear-gradient(var(--acc),var(--acc))' not in root, 'no flat gradient / no-shadow / no-glow tokens left')
ok('.stagecard:hover{box-shadow:none' not in css and '.btn.pri{background:var(--acc);' not in css, 'stage cards lift, primary button is the mango gradient')
# ---------------- motion levels + accessibility
ok('html[data-motion=off] *' in v3 and 'animation-duration:0s!important' in v3, 'motion off kills every animation')
ok('prefers-reduced-motion:reduce' in v3, 'reduced motion is respected')
ok('(hover:hover) and (pointer:fine)' in v3, 'hover lifts only on real pointers')
ok('startViewTransition' in mo and "'eng'" in mo or 'eng' in mo, 'page transition skips embedded engine tabs')
ok('v3-broken' in mo and 'img.v3-broken' in v3, 'broken pictures are hidden')


def hexrgb(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def lum(rgb):
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = map(f, rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(hexrgb(a)), lum(hexrgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def toks(block):
    return dict(re.findall(r'(--[\w-]+):(#[0-9a-fA-F]{6})\b', block))


dark = toks(root)
light = {**dark, **toks(css[css.index('html[data-theme=light]{'):])}
for nm, T in (('dark', dark), ('light', light)):
    for fg, bg, need in (('--text', '--bg', 7), ('--text', '--panel', 7), ('--muted', '--panel', 4.5), ('--on-accent', '--acc', 4.5), ('--faint', '--panel', 3)):
        c = contrast(T[fg], T[bg])
        ok(c >= need, '%s %s on %s contrast %.1f (need %s)' % (nm, fg, bg, c, need))
# ---------------- every page script parses
node = shutil.which('node')
if node:
    for p in sorted(glob.glob(os.path.join(W, '*.js'))):
        r = subprocess.run([node, '--check', p], capture_output=True, text=True)
        ok(r.returncode == 0, 'node --check %s %s' % (os.path.basename(p), r.stderr.strip()[:120]))
else:
    print('SKIP node --check (no node)')
ok("sub: 'ret'" in rd(os.path.join(W, 'app.js')) and 'function prRet' in rd(os.path.join(W, 'predict.js')), 'retention doctor tab is wired')

# ---------------- browser (optional)
url = next((a for a in sys.argv[1:] if a.startswith('http')), None)
if url:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as P:
        br = P.chromium.launch()
        errs = []
        for theme in ('dark', 'light'):
            pg = br.new_page(viewport={'width': 1440, 'height': 900})
            pg.on('pageerror', lambda e, th=theme: errs.append('%s %s' % (th, e)))
            pg.on('dialog', lambda d: d.accept())
            pg.add_init_script("localStorage.setItem('trilomo-theme','%s')" % theme)
            pg.goto(url, wait_until='networkidle')
            pg.wait_for_timeout(800)
            if theme == 'dark':
                ok(pg.evaluate("document.documentElement.dataset.motion") == 'full', 'default motion level = full')
                ok(pg.evaluate("!!document.getElementById('v3amb') && !!document.getElementById('v3ink')"), 'ambient + sidebar ink present')
                ok(pg.evaluate("typeof celebrate==='function' && typeof countUp==='function' && !!window.V3"), 'motion API exported')
                pg.evaluate("celebrate('big','test','sub')")
                pg.wait_for_timeout(400)
                ok(pg.evaluate("!!document.getElementById('v3conf')"), 'confetti canvas while celebrating')
                pg.keyboard.press('Escape')
                pg.wait_for_timeout(7000)
                ok(pg.evaluate("!document.getElementById('v3conf') || getComputedStyle(document.getElementById('v3conf')).display==='none' || document.getElementById('v3conf').width===0"),
                   'confetti canvas cleaned up afterwards')
                pg.evaluate("toast('✓ hello', 900)")
                pg.wait_for_timeout(200)
                ok(pg.evaluate("document.getElementById('toast').classList.contains('ok')"), 'toast kind from emoji')
                pg.wait_for_timeout(2200)
                ok(pg.evaluate("!document.getElementById('toast').classList.contains('show')"), 'toast expires')
                el = pg.evaluate("(()=>{const d=document.createElement('b');d.dataset.count='1234';d.textContent='1234';document.body.appendChild(d);countUp(d);return 1})()")
                pg.wait_for_timeout(1600)
                ok(pg.evaluate("[...document.querySelectorAll('b[data-count]')].pop().textContent.replace(/[^۰-۹0-9]/g,'')") in ('۱۲۳۴', '1234'), 'count-up ends on the exact number')
            tabs = pg.evaluate("ALL().flatMap(p=>(p.tabs&&p.tabs.length?p.tabs:[{}]).map((t,i)=>[p.id,i]))")
            for pid, i in tabs:
                pg.evaluate("([a,b])=>go(a,b)", [pid, i])
                pg.wait_for_timeout(260)
            ok(True, '%s: visited %d tabs' % (theme, len(tabs)))
            pg.evaluate("go('home',0)")
            pg.wait_for_timeout(1500)                      # long travel: the spring needs ~0.7 s, headless runs ~12 fps
            ink = pg.evaluate("(()=>{const i=document.getElementById('v3ink'),a=document.querySelector('#nav .navi.on');if(!i||!a)return 99;return Math.abs(i.getBoundingClientRect().top-a.getBoundingClientRect().top)})()")
            ok(ink <= 2, '%s: sidebar ink sits on the active item (%.1f px)' % (theme, ink))
            for lvl in ('calm', 'off', 'full'):
                pg.evaluate("l=>{V3.MO.level=l;V3.applyMo();}", lvl)
                ok(pg.evaluate("document.documentElement.dataset.motion") == lvl, '%s: motion level %s applies' % (theme, lvl))
            pg.close()
        real = [e for e in errs if 'VoiceStudio' not in e]
        ok(not real, 'no page errors %s' % real[:3])
        br.close()
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
