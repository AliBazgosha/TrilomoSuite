"""1.4.7 🍌 Gemini app robot against a FAKE Gemini share page + FAKE image API, in real Chromium over CDP.

Checks:
  1. login once: the account chooser is clicked by itself; tab 1 logs in first, the other tabs follow (no «ادامه» per tab)
  2. one «▶️ ادامه» releases every tab that waits for the same thing (shared wait)
  3. many tabs at the same time; Google's limit (429) halves the working tabs and re-queues the shot (no error)
  4. native 2K is asked for (imageSize), a model without it falls back to its own size
  5. reference sheet: 2 candidates, the AI picks the best (no pause); a shot that does not match the character sheet is made
     once more and the better one is picked
  6. background loops -> 🎬 manual card, and the phase ends (it never hangs on them)
  7. local 4K upscaler (1.5.10): every image becomes 2160x3840 in place (original in _orig/), refs sent later stay <= 1536 px
Run: python3 tests/tgemapp.py
"""
import asyncio
import os, sys, io, re, json, time, base64, socket, tempfile, threading, subprocess, glob, stat, shutil
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'core'), ROOT]
import numpy as np
from PIL import Image
import flowbot as FB

fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m, flush=True)
    if not c:
        fails.append(m)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def make_png(seed, w=768, h=1376):
    rng = np.random.default_rng(abs(hash(seed)) % (2 ** 32))
    a = (rng.random((h // 8, w // 8, 3)) * 255).astype('uint8')
    im = Image.fromarray(a).resize((w, h), Image.NEAREST)
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()


S = {'img': [], 'judge': [], 'active': 0, 'peak': 0, 'q429': 0, 'sizes': [], 'ref_px': [], 'login_hits': 0, 'chooser_clicks': 0}
LOCK = threading.Lock()
SHARE = '''<!doctype html><meta charset=utf-8><title>Gemini</title><body><div>Gemini app</div>
<iframe id=f src="/app" style="width:900px;height:600px"></iframe>'''
APP = '''<!doctype html><meta charset=utf-8><body><textarea id="prompt-input"></textarea><select id="ratio-input"><option>9:16</option></select>
<input type=file id="file-upload"><button id="btn-generate">Start rendering</button><div id="loading-overlay" class="hidden"></div><canvas id="main-canvas"></canvas>'''
CHOOSER = '''<!doctype html><meta charset=utf-8><title>Choose an account</title><body><h1>Choose an account</h1>
<div data-identifier="me@example.com" style="padding:10px;cursor:pointer" onclick="fetch('/api/login',{method:'POST'}).then(()=>location.href='/share')">Me · me@example.com</div>'''


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _out(self, code, body, ct='text/html; charset=utf-8', hdr=None):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
        for k, v in (hdr or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        ck = self.headers.get('Cookie') or ''
        if self.path.startswith('/share'):
            if 'sid=1' not in ck:
                with LOCK:
                    S['login_hits'] += 1
                return self._out(302, '', hdr={'Location': '/accounts.google.test/AccountChooser'})
            return self._out(200, SHARE)
        if self.path.startswith('/app'):
            return self._out(200, APP)
        if self.path.startswith('/accounts.google.test/'):
            return self._out(200, CHOOSER)
        self._out(404, 'no')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        if self.path == '/api/login':
            with LOCK:
                S['chooser_clicks'] += 1
            return self._out(200, '{}', 'application/json', {'Set-Cookie': 'sid=1; Path=/'})
        m = re.match(r'^/v1beta/models/([^:]+):generateContent', self.path)
        if not m:
            return self._out(404, 'no')
        model = m.group(1); j = json.loads(raw or b'{}')
        parts = j['contents'][0]['parts']; text = next((p['text'] for p in parts if 'text' in p), '')
        imgs = [p['inlineData'] for p in parts if 'inlineData' in p]
        gc = j.get('generationConfig') or {}
        if gc.get('responseMimeType') == 'application/json':          # the judge
            with LOCK:
                S['judge'].append({'model': model, 'n': len(imgs), 'kind': 'pick' if 'REFERENCE SHEET' in text else 'consist'})
            if 'REFERENCE SHEET' in text:
                ans = {'best': 2, 'why': 'cleaner'}
            else:
                wrong = any(b'WRONGCHAR' in base64.b64decode(x['data']) for x in imgs[1:])  # marker in the PNG text chunk
                ans = {'score': 3, 'issues': 'different face'} if wrong and not S.get('wrong_seen') else {'score': 9, 'issues': ''}
                if wrong:
                    S['wrong_seen'] = True
            return self._out(200, json.dumps({'candidates': [{'content': {'parts': [{'text': json.dumps(ans)}]}}]}), 'application/json')
        with LOCK:
            S['active'] += 1; S['peak'] = max(S['peak'], S['active'])
            S['img'].append({'model': model, 'text': text[:200], 'size': (gc.get('imageConfig') or {}).get('imageSize'), 'n_ref': len(imgs)})
            for x in imgs:
                try:
                    S['ref_px'].append(max(Image.open(io.BytesIO(base64.b64decode(x['data']))).size))
                except Exception:
                    pass
            burst = 'QUOTA' in text and S['q429'] < 4          # both models refuse both shots once
            if burst:
                S['q429'] += 1
        try:
            time.sleep(1.2)
            if burst:
                return self._out(429, json.dumps({'error': {'message': 'Resource has been exhausted (e.g. check quota).'}}), 'application/json')
            if model == 'nano-flash' and (gc.get('imageConfig') or {}).get('imageSize'):
                return self._out(400, json.dumps({'error': {'message': 'imageSize is not supported for this model'}}), 'application/json')
            if model == 'nano-pro' and 'FLASHONLY' in text:
                return self._out(500, json.dumps({'error': {'message': 'internal'}}), 'application/json')
            png = make_png(text + str(time.time()))
            if 'WRONGCHAR' in text:            # mark the picture so the fake judge can see which shot it is
                from PIL import PngImagePlugin
                im = Image.open(io.BytesIO(png)); info = PngImagePlugin.PngInfo(); info.add_text('c', 'WRONGCHAR')
                b = io.BytesIO(); im.save(b, 'PNG', pnginfo=info); png = b.getvalue()
            body = {'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': base64.b64encode(png).decode()}}]}, 'finishReason': 'STOP'}]}
            return self._out(200, json.dumps(body), 'application/json')
        finally:
            with LOCK:
                S['active'] -= 1


FAKE_UP = r'''#!/usr/bin/env python3
import sys
from PIL import Image
a = sys.argv; i = a[a.index('-i') + 1]; o = a[a.index('-o') + 1]; s = int(a[a.index('-s') + 1]) if '-s' in a else 4
im = Image.open(i); im.resize((im.width * s, im.height * s), Image.BICUBIC).save(o)
'''


async def wait_join_test():
    """3 tabs wait for the same login; one press releases all of them"""
    bot = FB.FlowBot({}, tempfile.mkdtemp(), lambda: tempfile.mkdtemp(), log=lambda m: None)
    bot._loop = asyncio.get_running_loop(); bot._wait_lock = asyncio.Lock(); bot._stop = False
    done = []

    async def tab(k):
        await bot._wait_continue('need_login', 'login', join=True); done.append(k)
    ts = [asyncio.ensure_future(tab(k)) for k in range(3)]
    await asyncio.sleep(0.5)
    bot.cont()
    await asyncio.wait_for(asyncio.gather(*ts), 15)
    return sorted(done), bot


def main():
    done, _ = asyncio.run(wait_join_test())
    ok(done == [0, 1, 2], 'one «▶️ ادامه» released all 3 tabs waiting for the same login (shared wait)')

    tmp = tempfile.mkdtemp(prefix='tgemapp_')
    web = free_port(); cdp = free_port()
    srv = ThreadingHTTPServer(('127.0.0.1', web), H); srv.handle_error = lambda *a: None; threading.Thread(target=srv.serve_forever, daemon=True).start()
    chrome = sorted(glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome')))
    if not chrome:
        print('SKIP: no playwright chromium'); return 0
    up = os.path.join(tmp, 'fake-realesrgan'); open(up, 'w').write(FAKE_UP); os.chmod(up, os.stat(up).st_mode | stat.S_IEXEC)
    os.makedirs(os.path.join(tmp, 'models'), exist_ok=True)
    for ext in ('.param', '.bin'):          # the real model files are never downloaded in the test
        open(os.path.join(tmp, 'models', 'high-fidelity-4x' + ext), 'wb').write(b'x' * 2000)
    proc = subprocess.Popen([chrome[-1], '--headless=new', f'--remote-debugging-port={cdp}', f'--user-data-dir={tmp}/prof', '--no-sandbox',
                             '--no-first-run', '--disable-gpu', '--window-size=1300,900', '--disable-dev-shm-usage', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    logs = []
    base = f'http://127.0.0.1:{web}'
    cfg = {'flow_cdp_port': cdp, 'img_engine': 'gemini', 'gem_url': base + '/share', 'gem_api_base': base, 'gem_tabs': 12, 'gem_mode': 'direct',
           'gem_models': ['nano-pro', 'nano-flash'], 'gem_judge_models': ['judge-flash'], 'gem_pause': 0.2, 'flow_face_lock': False,
           'up_exe': up, 'loop_cap': 0, 'gem_quota_cool': 3, 'gem_quota_hold': 4}
    try:
        for _ in range(50):
            try:
                import urllib.request
                urllib.request.urlopen(f'http://127.0.0.1:{cdp}/json/version', timeout=1); break
            except Exception:
                time.sleep(0.2)
        bot = FB.FlowBot(cfg, os.path.join(tmp, 'data'), lambda: os.path.join(tmp, 'lib'), log=lambda m: logs.append(m))
        bot.ensure_playwright = lambda: None
        prompts = [{'label': '00', 'kind': 'ref', 'prompt': 'character turnaround sheet of a small orange fox, front side back views, plain backdrop'},
                   {'label': 'E1', 'kind': 'ref', 'name': 'Lake', 'prompt': 'a misty mountain lake at dawn, empty, no animals'}]
        for k in range(1, 13):
            extra = ' QUOTA' if k in (3, 4) else ' WRONGCHAR' if k == 5 else ' FLASHONLY' if k == 6 else ''
            prompts.append({'label': str(k), 'refs': ['00', 'E1'], 'prompt': f'the orange fox scene number {k} at the misty lake, cinematic{extra}'})
        prompts.append({'label': 'LE1', 'kind': 'loop', 'name': 'loop_E1', 'refs': ['E1'], 'prompt': 'seamless loop of the lake'})
        job = bot.start('Gem test', prompts, tabs=2, extras=False, engine='gemini', pick_auto=True)
        t0 = time.time()
        while bot._thread.is_alive() and time.time() - t0 < 400:
            time.sleep(1)
        el = time.time() - t0
        st = {it['label']: it for it in job['items']}
        print(f'   run took {int(el)} s; statuses:', {k: (v['status'], (v.get('err') or '')[:50]) for k, v in st.items()}, flush=True)
        print('   images:', len(S['img']), 'peak parallel:', S['peak'], 'judge calls:', len(S['judge']), 'login hits:', S['login_hits'], flush=True)
        ok(not bot._thread.is_alive(), f'the run ended by itself ({int(el)} s) - it never hangs on loops or on other phases')
        ok(all(st[x]['status'] == 'done' for x in st if x != 'LE1'), 'every image done (incl. the two that hit Google\'s limit)')
        ok(st['LE1']['status'] == 'manual', 'the background loop went to the 🎬 card (manual in Flow)')
        ok(S['chooser_clicks'] == 1, f"the account chooser was clicked by the robot itself, once ({S['chooser_clicks']})")
        ok(not any('need_login' in l for l in logs), 'no «ادامه» was needed for the login')
        ok(S['peak'] >= 3, f"several tabs worked at the same time (peak {S['peak']})")
        ok(any('در 12 تب' in l for l in logs), 'more than 10 tabs allowed (12 asked, 12 used)')
        ok(any('Google limit' in l for l in logs) and all(st[x]['status'] == 'done' for x in ('3', '4')), 'Google\'s 429: fewer tabs for a while, the shots were re-queued, not failed')
        ok(any(x['size'] == '2K' and x['model'] == 'nano-pro' for x in S['img']), 'native 2K asked for (imageSize 2K)')
        ok(any('has no 2K size' in l for l in logs) and st['6']['status'] == 'done', 'a model without 2K falls back to its own size (and the upscaler makes 2K)')
        r0 = st['00']
        ok(len(r0['files']) == 2 and r0.get('pick') == r0['files'][1] and r0.get('pick_auto'), f"sheet: 2 candidates, the AI picked #2 ({r0.get('files')}, pick {r0.get('pick')})")
        ok(not any('paused' in l for l in logs), 'no pause for picking the sheets')
        s5 = st['5']
        ok(len(s5['files']) == 2 and s5.get('pick') == s5['files'][1] and s5.get('gcheck'), f"shot 5 (other character, 3/10) was made once more and the better one picked ({s5.get('gscore')})")
        ok(all(len(st[x]['files']) == 1 for x in ('1', '2', '7', '8')), 'matching shots: one image each (no extra work)')
        ok(any(j['kind'] == 'consist' and j['n'] == 2 for j in S['judge']), 'the judge saw the character sheet + the new frame')
        # upscaler
        bot.upq().wait(240)
        sizes = {}
        for it in job['items']:
            for f in it.get('files') or []:
                sizes[f] = Image.open(os.path.join(job['out'], f)).size
        print('   sizes:', sorted(set(sizes.values())), flush=True)
        ok(sizes and all(v == (2160, 3840) for v in sizes.values()), '1.5.10: every image is 2160x3840 (4K) after the local upscaler %s' % set(sizes.values()))
        ok(all(os.path.isfile(os.path.join(job['out'], '_orig', f)) for f in sizes), 'originals kept in _orig/')
        ok(all(f in (it.get('up_done') or []) for it in job['items'] for f in it.get('files') or []), 'items remember what was upscaled')
        ok(max(S['ref_px'] or [0]) <= 1536, f"references sent to Gemini stay <= 1536 px (max {max(S['ref_px'] or [0])})")
        stt = bot.state()
        ok(stt['up']['on'] and stt['up']['left'] == 0, 'state shows the upscaler (on, nothing left)')
        ok(not any('⬇️' in l for l in logs), 'nothing was downloaded (binary + models already there)')
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    if os.environ.get('TGA_V'):
        print('\n'.join(logs[-200:]))
    print(f'\n{len(fails)} FAIL' if fails else '\nALL OK')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
