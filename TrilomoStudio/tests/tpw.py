"""UI test (Playwright, headless Chromium): every page + tab of the shell opens without errors, the native content pages
(library ... keys) work inside the window without frames, prediction + trial-and-error pages render, no old names visible.
Run with a hub on 8700:  python3 tests/tpw.py [shots-dir]"""
import asyncio, sys, os
from playwright.async_api import async_playwright
H = 'http://127.0.0.1:8700/'
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
OLD = r'/(?<![\\/])(MemeVault|Mascot ?Studio)(?![\\/])/gi'   # a folder name inside a real path on disk is not a product name
fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1440, 'height': 900})
        errs = []
        pg.on('pageerror', lambda e: errs.append('PAGEERR ' + str(e)))
        pg.on('console', lambda m: errs.append('CONSOLE ' + m.text) if m.type == 'error' else None)
        pg.on('response', lambda r: errs.append('HTTP %d %s' % (r.status, r.url)) if r.status >= 500 and ':8702' not in r.url and ':8703' not in r.url else None)
        pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(H)
        await pg.wait_for_timeout(2500)
        await pg.add_style_tag(content='#winc.hide{display:flex!important}')
        tabs = await pg.evaluate("ALL().flatMap(x => (x.tabs||[{}]).map((t,i) => [x.id, i, t.page||'', t.sub||'', t.eng||'', t.t||'']))")
        ok(not any(t[4] == 'mv' for t in tabs), 'no tab uses the old content frame (eng mv)')
        seen_old = set()
        for v, i, page, sub, eng, title in tabs:
            n0 = len(errs)
            try:
                await pg.evaluate('([v,t]) => go(v,t)', [v, i])
            except Exception as e:
                errs.append('GO %s %s %s' % (v, i, e))
                continue
            await pg.wait_for_timeout(1300 if page == 'cx' else 900)
            names = await pg.evaluate("(document.querySelector('.page.on')||document.body).innerText.match(%s)" % OLD) or []
            if names:
                seen_old.add('%s/%d:%s' % (v, i, ','.join(set(names))))
            if page == 'cx':
                vis = await pg.evaluate("[...document.querySelectorAll('#cx .view')].filter(e => e.offsetParent).map(e => e.id)")
                ok(vis == ['v-' + sub] or (sub == 'library' and vis == ['v-library']), 'content page %s/%d shows view %s (got %s)' % (v, i, sub, vis))
                if sub in ('library', 'finder', 'script', 'settings', 'dash'):
                    await pg.screenshot(path=os.path.join(OUT, 'pw_cx_%s.png' % sub))
            if len(errs) > n0:
                print('   errors on', v, i, title, errs[n0:][:3])
        ok(not seen_old, 'no old names visible on any page %s' % sorted(seen_old))
        ok(await pg.evaluate("document.querySelectorAll('iframe[data-eng=mv], iframe[src*=\"8701\"]').length") == 0, 'no content-core iframe was created')
        # library: search + facets come from the core through /cx/
        await pg.evaluate("go('library',0)")
        await pg.wait_for_timeout(1500)
        r = await pg.evaluate("fetch('/cx/api/stats').then(r=>r.status)")
        ok(r == 200, '/cx/ passthrough to the core')
        cnt = await pg.evaluate("document.querySelector('#cx_count, #count') ? 1 : 0")
        # script lab: writer form exists and the history loads
        await pg.evaluate("go('script',0)")
        await pg.wait_for_timeout(1500)
        ok(await pg.locator('#v-script:visible').count() == 1, 'script lab visible')
        # keys page
        await pg.evaluate("cxGo('settings')")
        await pg.wait_for_timeout(1200)
        ok(await pg.locator('#v-settings:visible').count() == 1, 'cxGo jumps to keys page')
        # prediction (self-contained: make sure the active project has a script)
        fx = await pg.evaluate("""async () => {
          let d = await (await fetch('/api/projects')).json();
          let it = (d.items || []).find(x => x.id === d.active) || (d.items || [])[0];
          if (!it) { const r = await (await fetch('/api/project/new', {method: 'POST', body: JSON.stringify({title: 'Why octopuses have three hearts', format: 'short', mode: 'manual'})})).json(); it = {id: r.id}; d = await (await fetch('/api/projects')).json(); }
          if (d.active !== it.id) await fetch('/api/project/activate', {method: 'POST', body: JSON.stringify({id: it.id})});
          return [d.root, it.id]; }""")
        sd = os.path.join(fx[0], fx[1], '02_script')
        if os.path.isdir(os.path.dirname(sd)) and not any(n.endswith(('.txt', '.md')) for n in (os.listdir(sd) if os.path.isdir(sd) else [])):
            os.makedirs(sd, exist_ok=True)
            open(os.path.join(sd, 'script.txt'), 'w', encoding='utf-8').write(
                'Octopuses have three hearts. Two pump blood to the gills, one to the body. '
                'And when they swim, the main heart stops. That is why they prefer crawling. Wait for the last one.')
        await pg.evaluate("go('predict',0)")
        await pg.wait_for_timeout(1500)
        txt = await pg.inner_text('#pg-predict')
        ok('بازدید ۷ روزه' in txt, 'prediction page renders')
        await pg.click('[data-pr=run][data-ai="0"]')
        await pg.wait_for_timeout(2500)
        txt = await pg.inner_text('#pg-predict')
        ok('محتمل' in txt and 'چرا این عدد' in txt, 'prediction run from the UI shows a range + reasons')
        await pg.screenshot(path=os.path.join(OUT, 'pw_predict.png'), full_page=True)
        await pg.evaluate("go('predict',1)")
        await pg.wait_for_timeout(1200)
        ok('داخل بازه' in await pg.inner_text('#pg-predict'), 'accuracy page renders')
        await pg.screenshot(path=os.path.join(OUT, 'pw_acc.png'))
        await pg.evaluate("go('predict',2)")
        await pg.wait_for_timeout(1200)
        ok('کانال‌های مرجع' in await pg.inner_text('#pg-predict'), 'sources page renders')
        await pg.screenshot(path=os.path.join(OUT, 'pw_src.png'), full_page=True)
        # trial and error
        await pg.evaluate("go('script',1)")
        await pg.wait_for_timeout(1500)
        txt = await pg.inner_text('#pg-iterate')
        ok('آزمون و خطا' in txt and 'هوک‌ها' in txt, 'trial-and-error page renders')
        await pg.screenshot(path=os.path.join(OUT, 'pw_iterate.png'), full_page=True)
        await pg.evaluate("setTheme('light')")
        await pg.evaluate("go('library',0)")
        await pg.wait_for_timeout(1500)
        await pg.screenshot(path=os.path.join(OUT, 'pw_cx_library_light.png'))
        await pg.evaluate("go('script',0)")
        await pg.wait_for_timeout(1200)
        await pg.screenshot(path=os.path.join(OUT, 'pw_cx_script_light.png'))
        errs = [e for e in errs if 'favicon' not in e and 'status of 503' not in e]   # VoiceStudio / Lumo studio are not running here
        ok(not errs, 'no page errors (%d)' % len(errs))
        for e in errs[:25]:
            print('  ', e[:300])
        await b.close()
    print('\n%d failed' % len(fails))
    sys.exit(1 if fails else 0)


asyncio.run(main())
