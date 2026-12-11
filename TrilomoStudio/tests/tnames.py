"""1.0 name gate: the old product names must never be visible. Blocks the build (exit code 1) on any hit.

  python3 tests/tnames.py            rendered: a running hub on 8700, headless Chromium opens EVERY page + tab of the
                                     window (also the Lumo studio frame, the command palette, document titles, tooltips,
                                     placeholders, alt texts) and scans what a user can see
  python3 tests/tnames.py --static   no browser (the Windows build): scans every user-facing string of the UI sources
                                     (web/, lumo/studio/web/, the After Effects panel, Python messages sent to the UI)

A folder name inside a real path on disk (F:\\...\\MascotStudio\\...) is not a product name and is allowed.
The After Effects layer name MASCOT (all capitals, kept for existing projects) is not the product name either.
"""
import os, re, sys, json
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAT = r'(?<![\\/A-Za-z])(MemeVault|Mascot ?Studio|Mascot)(?![\\/A-Za-z])'
RX = re.compile(PAT)
hits = []


def hit(where, txt):
    for m in RX.finditer(txt):
        a = max(0, m.start() - 40)
        hits.append('%s: ...%s...' % (where, txt[a:m.end() + 40].replace('\n', ' ')))


# ------------------------------------------------------------------ static
STR = re.compile(r"""'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`""", re.S)


def strip_js_comments(s):
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    return re.sub(r'(?m)(^|[^:\\\'"])//[^\n]*', r'\1', s)


def static():
    files = []
    for d, exts in (('web', ('.js', '.html')), ('lumo/studio/web', ('.js', '.html')), ('lumo/AE', ('.jsx',)), ('adobe', ('.jsx', '.js', '.html'))):
        base = os.path.join(HERE, d)
        for root, _, fs in os.walk(base):
            files += [os.path.join(root, f) for f in fs if f.endswith(exts)]
    for fp in sorted(files):
        s = open(fp, encoding='utf-8', errors='replace').read()
        rel = os.path.relpath(fp, HERE)
        if fp.endswith('.html'):
            s2 = re.sub(r'<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->', '', s, flags=re.S)
            for t in re.findall(r'>([^<]+)<', s2) + re.findall(r'(?:title|placeholder|alt|aria-label)="([^"]*)"', s2):
                hit(rel, t)
            for sc in re.findall(r'<script\b[^>]*>(.*?)</script>', s, flags=re.S):
                for m in STR.finditer(strip_js_comments(sc)):
                    hit(rel, next(g for g in m.groups() if g is not None))
            continue
        code = strip_js_comments(s)
        for m in STR.finditer(code):
            t = next(g for g in m.groups() if g is not None)
            if fp.endswith('.jsx') and t in ('MascotStudio', 'MascotData', 'MASCOT_STUDIO'):
                continue                             # internal: the old settings section / data folder read once
            hit(rel, t)
    # Python: Persian / English messages that reach the window (ok(... msg=...), 'msg': ..., toast texts)
    for fp in ['trilomo.py', 'lumo_bridge.py', 'updater.py', 'cut.py', 'auto.py', 'qa.py', 'qc.py', 'board.py', 'native.py', 'adobe.py',
               'photoshop.py', 'phase6.py', 'predict.py', 'iterate.py', 'projects.py', 'lumo/studio/studio_server.py', 'lumo/studio/director.py']:
        p = os.path.join(HERE, fp)
        if not os.path.isfile(p):
            continue
        for ln, line in enumerate(open(p, encoding='utf-8', errors='replace'), 1):
            if re.search(r"'msg'|msg=|notes\.append|raise Need|add\(|'t':|title", line) and not line.lstrip().startswith('#'):
                for m in re.finditer(r"'((?:[^'\\]|\\.)*)'", line):
                    hit('%s:%d' % (fp, ln), m.group(1))


# ------------------------------------------------------------------ rendered
async def rendered(url):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1440, 'height': 900})
        pg.on('dialog', lambda d: d.dismiss())
        await pg.goto(url)
        await pg.wait_for_timeout(2500)
        grab = """() => { const out = [document.title, document.body ? document.body.innerText : ''];
          document.querySelectorAll('[title],[placeholder],[alt],[aria-label]').forEach(e => ['title','placeholder','alt','aria-label'].forEach(a => { const v = e.getAttribute(a); if (v) out.push(v); }));
          return out.join('\\n'); }"""
        tabs = await pg.evaluate("ALL().flatMap(x => (x.tabs||[{}]).map((t,i) => [x.id, i, t.t||'', t.eng||'']))")
        n = 0
        for v, i, title, eng in tabs:
            try:
                await pg.evaluate('([v,t]) => go(v,t)', [v, i])
            except Exception as e:
                hits.append('GO %s/%s failed: %s' % (v, i, e))
                continue
            await pg.wait_for_timeout(2600 if eng else 1100)
            for fr in pg.frames:
                try:
                    hit('%s/%d %s%s' % (v, i, title, '' if fr == pg.main_frame else ' [frame %s]' % fr.url[:40]), await fr.evaluate(grab))
                except Exception:
                    pass
            n += 1
        await pg.evaluate("openPal()")
        await pg.wait_for_timeout(500)
        hit('command palette', await pg.evaluate("document.querySelector('#pal').innerText"))
        await b.close()
        print('scanned %d page tabs (+ frames, palette)' % n)


if __name__ == '__main__':
    if '--static' in sys.argv:
        static()
        mode = 'static'
    else:
        import asyncio
        asyncio.run(rendered(next((a for a in sys.argv[1:] if a.startswith('http')), 'http://127.0.0.1:8700/')))
        mode = 'rendered'
    seen = list(dict.fromkeys(hits))
    for h in seen[:40]:
        print('HIT  ' + h)
    print('%s name scan: %s' % (mode, 'PASS (0 hits)' if not seen else 'FAIL (%d hits) - the build is blocked' % len(seen)))
    sys.exit(1 if seen else 0)
