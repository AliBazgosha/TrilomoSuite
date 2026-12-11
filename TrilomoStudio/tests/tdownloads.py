"""1.3.16: a picture downloaded by hand in the robot's Chrome (Flow) came out as a GUID file with no extension, double-click did
nothing and «Show in folder» did nothing. Cause: Playwright's connect_over_cdp sets Browser.setDownloadBehavior(allowAndName) into
its own temp folder. Every robot now gives Chrome its normal download handling back. Real Chromium test when available."""
import os, sys, glob, time, tempfile, threading, subprocess, asyncio
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


src = {p: open(os.path.join(HERE, p), encoding='utf-8').read() for p in ('core/flowbot.py', 'core/gapweb.py', 'musicbot.py')}
ok("await chrome_downloads_normal(browser)" in src['core/flowbot.py'] and "'Browser.setDownloadBehavior', {'behavior': 'default'}" in src['core/flowbot.py'],
   'Flow robot: normal downloads right after connecting')
ok("await chrome_downloads_normal(self._br)" in src['core/gapweb.py'], 'GapGPT robot: same')
ok("finally:\n                chrome_downloads_normal(br)" in src['musicbot.py'] and "'behavior': 'default'" in src['musicbot.py'],
   'music robot: needs downloads while it runs, gives them back when it ends (also on errors)')
ok('expect_download' in src['musicbot.py'] and 'expect_download' not in src['core/flowbot.py'], 'only the music robot uses Chrome downloads itself')


class FakeSession:
    def __init__(self, log, fail=False):
        self.log, self.fail = log, fail

    async def send(self, m, p):
        if self.fail:
            raise RuntimeError('closed')
        self.log.append((m, p))

    async def detach(self):
        self.log.append('detach')


class FakeBrowser:
    def __init__(self, fail=False):
        self.log, self.fail = [], fail

    async def new_browser_cdp_session(self):
        return FakeSession(self.log, self.fail)


import flowbot as FB
b = FakeBrowser()
ok(asyncio.run(FB.chrome_downloads_normal(b)) is True and b.log == [('Browser.setDownloadBehavior', {'behavior': 'default'}), 'detach'], 'sends behavior=default, detaches')
ok(asyncio.run(FB.chrome_downloads_normal(FakeBrowser(fail=True))) is False, 'a failure never stops the robot')

# real Chromium: without the fix a GUID file lands in Playwright's temp folder, with it Chrome handles the download itself
try:
    from playwright.async_api import async_playwright
    exe = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/chrome-*/chrome-headless-shell'))
           or glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium-*/chrome-linux/chrome')))
except Exception:
    exe = []
if not exe:
    print('SKIP real Chromium (no playwright/chromium here)')
else:
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/f.png':
                body = b'\x89PNG\r\n\x1a\n' + b'0' * 64
                self.send_response(200); self.send_header('Content-Type', 'image/png')
                self.send_header('Content-Disposition', 'attachment; filename="pic.png"')
            else:
                body = b'<a id=a href="/f.png">x</a>'
                self.send_response(200); self.send_header('Content-Type', 'text/html')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/' % srv.server_address[1]

    async def run(fix, port):
        prof = tempfile.mkdtemp()
        p = subprocess.Popen([exe[0], '--remote-debugging-port=%d' % port, '--user-data-dir=' + prof, '--no-sandbox', 'about:blank'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    import urllib.request
                    urllib.request.urlopen('http://127.0.0.1:%d/json/version' % port, timeout=1); break
                except Exception:
                    time.sleep(0.25)
            async with async_playwright() as pw:
                br = await pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % port)
                before = set(glob.glob(tempfile.gettempdir() + '/playwright-artifacts-*/*'))
                if fix:
                    await FB.chrome_downloads_normal(br)
                page = await br.contexts[0].new_page()          # a tab opened after connecting, like the robot's
                await page.goto(url); await page.click('#a'); await asyncio.sleep(2)
                new = set(glob.glob(tempfile.gettempdir() + '/playwright-artifacts-*/*')) - before
                await br.close()
                return new
        finally:
            p.kill()
    bad_files = asyncio.run(run(False, 9361))
    ok(len(bad_files) == 1 and '.' not in os.path.basename(next(iter(bad_files))), 'without the fix: GUID file without extension in Playwright temp (the bug)')
    ok(len(asyncio.run(run(True, 9362))) == 0, 'with the fix: Playwright does not take the download, Chrome saves it itself')

print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
