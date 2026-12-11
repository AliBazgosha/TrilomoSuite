"""1.5.7 the robot's UI mode on the real Atelier v2 page (tools/nano_banana_atelier_v2.html, the multi-reference Gemini Canvas app):
  - the Atelier now ADDS uploads to a reference list -> the robot empties it before every shot (no pile-up from earlier shots)
  - all reference sheets are uploaded (not only the first), labelled in order
  - the robot's prompt reaches the image model untouched (no shot-type template, no translation, no '8K masterpiece')
  - no blank-canvas trick (the v2 no-reference path works), the ratio select gives the aspect (imageConfig)
  - an old single-reference app still gets one file / the blank canvas as before
Run: python3 tests/tgemui.py"""
import os, sys, json, base64, asyncio, tempfile, struct, zlib
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import gemapp as GA

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def png(w, h, rgb):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b'')


TMP = tempfile.mkdtemp(prefix='tgemui_')
SHEETS = []
for lab, col in (('00', (200, 60, 60)), ('E1', (60, 160, 80))):
    p = os.path.join(TMP, lab + '.png'); open(p, 'wb').write(png(64, 64, col)); SHEETS.append((lab, p, {'mime': 'image/png'}))
OUT = base64.b64encode(png(90, 160, (40, 40, 200))).decode()
CALLS = []


class Bot(GA.GemMixin):
    def __init__(self):
        self.cfg = {'gem_timeout': 30, 'flow_face_lock': False}; self.data_dir = TMP; self._stop = False; self.logs = []

    def log(self, m):
        self.logs.append(m)

    def _load(self, p, d):
        try:
            return json.load(open(p, encoding='utf-8'))
        except Exception:
            return d


async def route(r):
    u = r.request.url
    cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': 'POST, OPTIONS'}
    if 'generativelanguage' in u:
        if r.request.method == 'OPTIONS':
            return await r.fulfill(status=204, headers=cors)
        model = u.split('models/')[1].split(':')[0]; body = json.loads(r.request.post_data or '{}'); CALLS.append((model, body))
        if 'image' in model or 'banana' in model:
            return await r.fulfill(headers=cors, json={'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': OUT}}]}}]})
        return await r.fulfill(headers=cors, json={'candidates': [{'content': {'parts': [{'text': 'x'}]}}]})
    if u.startswith('file:'):
        return await r.continue_()
    return await r.fulfill(body='', status=200)


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        br = await p.chromium.launch(); pg = await br.new_page(viewport={'width': 1400, 'height': 900})
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)) if 'tailwind' not in str(e) else None)
        await pg.route('**/*', route)
        await pg.goto('file://' + os.path.join(HERE, 'tools', 'nano_banana_atelier_v2.html')); await asyncio.sleep(1.5)
        await pg.evaluate("TP.kind='char'; TP.rewrite=true; TP.translate=true; tpSave()")      # the user's own settings must not leak into robot shots
        bot = Bot(); job = {'aspect': '9:16'}
        it = {'label': '1', 'prompt': 'A pangolin walks across dry savanna at dawn, medium shot.', 'refs': ['00', 'E1']}
        b1 = await bot._gem_ui(pg, pg.main_frame, job, it, SHEETS, 0)
        imgs = [c for c in CALLS if 'image' in c[0] or 'banana' in c[0]]
        body = imgs[-1][1]; parts = body['contents'][0]['parts']; txt = parts[0]['text']
        ok(bool(b1) and len(b1) > 100, 'shot 1: image read back')
        ok(b1[:8] == b'\x89PNG\r\n\x1a\n' and b1 == base64.b64decode(OUT), "the model's own PNG is taken (not the canvas JPEG re-encode)")
        ok(any('gemini-' in m for m in bot.logs), 'the model that answered is logged %s' % bot.logs[-1:])
        ok(len([x for x in parts if 'inlineData' in x]) == 2, 'both reference sheets uploaded and sent (%d)' % len([x for x in parts if 'inlineData' in x]))
        ok(txt.startswith('Reference images in order: the character sheet, the environment sheet E1.') and 'A pangolin walks across dry savanna' in txt,
           'robot prompt reaches the model as written')
        ok('chroma screen' not in txt and 'PLAIN face' not in txt and '8k' not in txt.lower() and 'blank' not in txt, 'no shot-type template / 8K / blank-canvas text added')
        ok(not any(c for c in CALLS if not ('image' in c[0] or 'banana' in c[0])), 'no translation / rewrite call (user settings ignored for robot shots)')
        ok(body['generationConfig'].get('imageConfig', {}).get('aspectRatio') == '9:16', 'aspect 9:16 sent as imageConfig')
        it2 = {'label': '2', 'prompt': 'Close-up of the pangolin sniffing the ground.', 'refs': ['00']}
        await bot._gem_ui(pg, pg.main_frame, job, it2, SHEETS[:1], 1)
        parts = [c for c in CALLS if 'image' in c[0] or 'banana' in c[0]][-1][1]['contents'][0]['parts']
        ok(len([x for x in parts if 'inlineData' in x]) == 1 and await pg.evaluate('refImages.length') == 1, 'shot 2: old references cleared first (1 sheet, not 3)')
        it3 = {'label': '3', 'prompt': 'Wide view of the empty savanna.', 'refs': []}
        await bot._gem_ui(pg, pg.main_frame, job, it3, [], 2)
        parts = [c for c in CALLS if 'image' in c[0] or 'banana' in c[0]][-1][1]['contents'][0]['parts']
        ok(len([x for x in parts if 'inlineData' in x]) == 0 and 'blank' not in parts[0]['text'], 'no reference: no blank grey canvas any more')
        ok(await pg.evaluate("TP.kind") == 'char' and await pg.evaluate("TP.rewrite") is True, "the user's own Atelier settings stay as they were")
        ok(not errs, 'no page errors %s' % errs[:2])
        # an old app (no ATELIER_CAPS): one file + blank canvas as before
        await pg.evaluate("delete window.ATELIER_CAPS")
        ok(await pg.main_frame.evaluate(GA.ATELIER_V2_JS) == 0, 'old app detected -> previous behaviour')
        await br.close()


asyncio.run(main())
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
