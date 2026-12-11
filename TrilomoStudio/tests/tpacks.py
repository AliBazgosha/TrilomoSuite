"""1.3.2: «کالکشن معروف 1» — a ready-made collection of 200 famous meme videos + 200 meme images.
Checks: the manifest (counts, unique ids, real URLs), the installer (files land in library/<folder>/videos|images,
re-running skips what is there, a dead video id falls back to the search query, failures are counted), the engine
(items get the collection tag + meme tags + red license, the section shows in tag_counts/search) and the HTTP routes,
and the library UI (sidebar section + install card) in content.js."""
import os, sys, json, tempfile, threading, time, re, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
os.environ['TRILOMO_CORE_HOME'] = TMP
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


# ---------------------------------------------------------------- manifest
import memepack as MP
packs = MP.list_packs()
P = next((p for p in packs if p.get('id') == 'famous_1'), None)
ok(P is not None and P['name'] == 'کالکشن معروف 1' and P['folder'] == 'کالکشن معروف 1', 'the collection is named and foldered «کالکشن معروف 1»')
V, I = P['videos'], P['images']
ok(len(V) == 200 and len(I) == 200, f'200 videos + 200 images (got {len(V)} + {len(I)})')
ok(len({v['id'] for v in V}) == 200 and all(re.fullmatch(r'[\w-]{11}', v['id']) for v in V), 'video ids are unique YouTube ids')
ok(all(v['url'] == 'https://www.youtube.com/watch?v=' + v['id'] and v.get('query') for v in V), 'each video has its url + a search query fallback')
ok(all(1 <= v['dur'] <= 75 or v.get('end') for v in V), 'videos are short clips (long uploads are cut to the first seconds)')
ok(len({i['url'] for i in I}) == 200 and all(re.fullmatch(r'https://i\.imgflip\.com/\w+\.(jpg|png|gif)', i['url']) for i in I), 'image URLs are unique direct imgflip files')
names = [MP.file_stem(k, x) for k, x in enumerate(V)] + [MP.file_stem(k, x) for k, x in enumerate(I)]
ok(all(not re.search(r'[\\/:*?"<>|]', s) for s in names), 'file names are Windows-safe')
ok({'Coffin Dance', 'Vine Boom', 'Rick Roll', 'Thanos Snap'} <= {v['name'] for v in V} and
   {'Drake Hotline Bling', 'Distracted Boyfriend', 'Surprised Pikachu', 'This Is Fine'} <= {i['name'] for i in I}, 'the famous ones are in')
ok(MP.safe_name('a/b:c*?"<>|d.') == 'a b c d', 'safe_name strips illegal characters')

# ---------------------------------------------------------------- local image server
PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 2000


class S(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if 'dead' in self.path:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Length', str(len(PNG))); self.end_headers(); self.wfile.write(PNG)


srv = ThreadingHTTPServer(('127.0.0.1', 0), S); threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}'
TP = {'id': 'tp', 'name': 'کالکشن معروف 1', 'folder': 'کالکشن معروف 1', 'tags': ['meme', 'famous1'],
      'images': [{'name': 'Drake Hotline Bling', 'url': BASE + '/a.png', 'tags': ['template']},
                 {'name': 'Two: Buttons?', 'url': BASE + '/b.jpg', 'tags': ['template']},
                 {'name': 'Dead One', 'url': BASE + '/dead.jpg', 'tags': []}],
      'videos': [{'name': 'Coffin Dance', 'id': 'AAAAAAAAAAA', 'url': 'https://www.youtube.com/watch?v=AAAAAAAAAAA', 'query': 'coffin dance', 'tags': ['ending']},
                 {'name': 'Vine Boom', 'id': 'BBBBBBBBBBB', 'url': 'https://www.youtube.com/watch?v=BBBBBBBBBBB', 'query': 'vine boom', 'tags': ['sfx']},
                 {'name': 'Gone Forever', 'id': 'CCCCCCCCCCC', 'url': 'https://www.youtube.com/watch?v=CCCCCCCCCCC', 'query': 'nothing', 'tags': []}]}
calls = []


def fake_ytdl(args, timeout):
    url = args[-1]; calls.append(url)
    tpl = args[args.index('-o') + 1]
    if 'BBBB' in url or url == 'ytsearch1:nothing' or 'CCCC' in url:  # Vine Boom id is dead -> search works; Gone Forever: both fail
        return 1, '', 'ERROR: Video unavailable', 'x'
    vid = 'SEARCHHIT01' if url.startswith('ytsearch') else url[-11:]
    fp = tpl.replace('%(id)s', vid).replace('%(ext)s', 'mp4').replace('%%', '%')
    open(fp, 'wb').write(b'\0' * 3000)
    return 0, fp + '\n', '', 'x'


fake_search_ok = lambda args, timeout: (fake_ytdl(args, timeout) if not args[-1].startswith('ytsearch1:vine') else
                                        _write(args))


def _write(args):
    calls.append(args[-1]); tpl = args[args.index('-o') + 1]
    fp = tpl.replace('%(id)s', 'SEARCHHIT01').replace('%(ext)s', 'mp4'); open(fp, 'wb').write(b'\0' * 3000)
    return 0, fp + '\n', '', 'x'


# ---------------------------------------------------------------- engine integration
try:
    import engine as E
    LIB = os.path.join(TMP, 'lib'); os.makedirs(LIB, exist_ok=True)
    E.CFG['library_folders'] = [LIB]
    E.full_index = lambda: True  # no whisper/clip in the test
    E.MP.list_packs = lambda: [TP]
    E.PACKS.ytdl_run = fake_search_ok
    ok(E.PACKS.start(TP, 'all'), 'install starts')
    ok(not E.PACKS.start(TP, 'all'), 'a second install while one runs is refused')
    t0 = time.time()
    while E.PACKS.state['running'] and time.time() - t0 < 30:
        time.sleep(0.1)
    st = E.PACKS.state
    root = os.path.join(LIB, 'کالکشن معروف 1')
    imgs = sorted(os.listdir(os.path.join(root, 'images'))); vids = sorted(os.listdir(os.path.join(root, 'videos')))
    ok(imgs == ['001 Drake Hotline Bling.png', '002 Two Buttons.jpg'], f'images land in «کالکشن معروف 1/images» with clean names: {imgs}')
    ok(vids == ['001 Coffin Dance [AAAAAAAAAAA].mp4', '002 Vine Boom [SEARCHHIT01].mp4'], f'videos land in «…/videos»; a dead id falls back to search: {vids}')
    ok(st['ok'] == 4 and st['fail'] == 2 and st['done'] == st['total'] == 6, f"counts ok/fail/done: {st['ok']}/{st['fail']}/{st['done']}")
    ok(len(st['errors']) == 2 and any('Dead One' in e for e in st['errors']) and any('Gone Forever' in e for e in st['errors']), 'failures are listed by name')
    ok(not any(f.endswith('.tmp') for f in imgs), 'no half-written image is left')
    c = E.db(); rows = {r['name']: r for r in c.execute('SELECT name,tags,license,source,folder,kind FROM items')}; c.close()
    ok(len(rows) == 4, f'4 items indexed ({len(rows)})')
    r = rows.get('001 Coffin Dance [AAAAAAAAAAA]') or {}
    tg = (r['tags'] if r else '').split(',')
    ok('کالکشن معروف 1' in tg and 'videos' in tg and {'meme', 'famous1', 'video', 'ending'} <= set(tg), f'video tags: {tg}')
    ok(r and r['license'] == 'red' and r['source'].endswith('AAAAAAAAAAA'), 'video: red license + YouTube source')
    r2 = rows.get('002 Vine Boom [SEARCHHIT01]')
    ok(r2 and r2['source'] == 'ytsearch1:vine boom', 'a fallback download records what it actually fetched')
    ri = rows.get('001 Drake Hotline Bling')
    ok(ri and {'کالکشن معروف 1', 'images', 'image', 'template', 'meme'} <= set(ri['tags'].split(',')) and ri['kind'] == 'image', 'image tags + kind')
    tc = dict(E.tag_counts('memes')['tags'])
    ok(tc.get('کالکشن معروف 1') == 4, 'the collection shows as a library section (tag) with 4 items')
    res = E.search({'tag': 'کالکشن معروف 1', 'shelf': 'memes', 'kind': 'video'})
    ok(len(res['items']) == 2, 'section + kind filter → the 2 videos')
    # re-run: only the missing ones are tried again
    calls.clear(); E.PACKS.start(TP, 'all'); t0 = time.time()
    while E.PACKS.state['running'] and time.time() - t0 < 30:
        time.sleep(0.1)
    st = E.PACKS.state
    ok(st['skip'] == 4 and st['ok'] == 0 and st['fail'] == 2, f"re-run skips what is there: skip {st['skip']} fail {st['fail']}")
    ok(calls == ['https://www.youtube.com/watch?v=CCCCCCCCCCC', 'ytsearch1:nothing'], f're-run only retries the missing video: {calls}')
    s = E.PACKS.status(TP)
    ok(s['have_videos'] == 2 and s['have_images'] == 2 and s['videos'] == 3 and s['images'] == 3, 'status counts what is on disk')
    # stop flag
    E.PACKS.stop_flag = False
    E.PACKS.state['running'] = False

    # HTTP routes on the real handler
    hs = ThreadingHTTPServer(('127.0.0.1', 0), E.H); threading.Thread(target=hs.serve_forever, daemon=True).start()
    U = f'http://127.0.0.1:{hs.server_port}'
    g = json.loads(urllib.request.urlopen(U + '/api/packs', timeout=10).read())
    ok(g['packs'] and g['packs'][0]['name'] == 'کالکشن معروف 1' and g['packs'][0]['have_images'] == 2, 'GET /api/packs')
    post = lambda path, body: json.loads(urllib.request.urlopen(urllib.request.Request(U + path, json.dumps(body).encode(),
                                                                                       {'Content-Type': 'application/json'}), timeout=10).read())
    ok(post('/api/packs/install', {'id': 'nope'}).get('error') == 'NO_PACK', 'unknown collection → NO_PACK')
    ok(post('/api/packs/install', {'id': 'tp', 'what': 'images'}).get('ok') is True, 'POST /api/packs/install (images only)')
    t0 = time.time()
    while E.PACKS.state['running'] and time.time() - t0 < 30:
        time.sleep(0.1)
    ok(E.PACKS.state['what'] == 'images' and E.PACKS.state['total'] == 3, 'images-only job touches only the 3 images')
    ok(post('/api/packs/stop', {}).get('ok') is True, 'POST /api/packs/stop')
    hs.shutdown()
except Exception:
    import traceback; traceback.print_exc(); ok(False, 'engine integration crashed')

# ---------------------------------------------------------------- UI
cj = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('navPacks' in cj and 'packcard' in cj and '/api/packs/install' in cj and 'کالکشن‌ها' in cj, 'library UI: sidebar «کالکشن‌ها» + install card')
ok('openPack' in cj and 'packPoll' in cj and 'فقط عکس‌ها' in cj, 'UI: open section, progress polling, images-only button')
src = open(os.path.join(HERE, 'tools', 'core_ui_source.html'), encoding='utf-8').read()
ok('id="navPacks"' in src and 'id="packcard"' in src, 'the change lives in core_ui_source.html (content.js is generated)')

print(f'\n{n - bad}/{n} passed')
sys.exit(1 if bad else 0)
