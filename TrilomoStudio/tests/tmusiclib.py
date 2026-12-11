"""1.5.2 the music robot on the 2026 YouTube Studio Audio Library (real Chromium, fake Studio built from the user's screenshots):
  - /music now shows the channel DASHBOARD: the robot must not read it as the library ("no track with this mood" before)
  - the library lives at /channel/UC…/creator_music with the tabs Discover · Music · Sound effects · Your library
  - when even that address shows the dashboard, the robot clicks «Audio library» in the left menu like a person
  - Discover has 5 tracks; the «Music» tab has the whole list, which grows when scrolled (no pages, no search box)
  - rows: "Bright, Happy, Pop" in one cell, "105 BPM", an attribution icon; artists like "NEFFEX, Bryce Savage" stay artists
  - catalogue -> picks -> the row is found again by scrolling -> «Download» -> mp3 + json proof
Run: python3 tests/tmusiclib.py"""
import os, sys, json, types, tempfile, shutil
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import musicbot as MB

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


# ---- parsing (no browser)
P = MB.parse_row({'cells': ['Spring In My Step', 'Silent Partner', 'Bright, Happy, Pop', '105 BPM', '1:59'], 'cc': False, 'i': 0})
ok(P['title'] == 'Spring In My Step' and P['artist'] == 'Silent Partner' and P['moods'] == ['bright', 'happy'] and P['genre'] == 'pop'
   and P['dur'] == 119 and P.get('bpm') == 105, '2026 row: title, artist, moods + genre from one cell, BPM, length (%s)' % P)
P = MB.parse_row({'cells': ['Statement', 'NEFFEX, Bryce Savage, Bran...', 'Dramatic, Hip-hop', '95 BPM', '3:07'], 'cc': False, 'i': 1})
ok(P['artist'].startswith('NEFFEX') and P['genre'] == 'hip hop & rap' and P['moods'] == ['dramatic'], 'artist list is not a tag cell; Hip-hop -> hip hop & rap')
P = MB.parse_row({'cells': ['Happy', 'Some Artist', 'Calm, Ambient', '2:00'], 'cc': False, 'i': 2})
ok(P['title'] == 'Happy' and P['moods'] == ['calm'], 'a track called «Happy» keeps its title')
P = MB.parse_row({'cells': ['Twin Lynches', 'Cinematic', 'Dark', 'Density & Time', '3:12', 'YouTube Audio Library License'], 'cc': False, 'i': 3})
ok(P['artist'] == 'Density & Time' and P['genre'] == 'cinematic' and P['moods'] == ['dark'], 'the old row layout still works')
P = MB.parse_row({'cells': ['Night Walk', 'X', 'Suspenseful, Epic, Cinematic', '2:40'], 'cc': False, 'i': 4})
ok(set(P['moods']) == {'dark', 'dramatic'} and P['genre'] == 'cinematic', 'new mood words map to the robot moods (suspenseful -> dark, epic -> dramatic)')

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print('playwright missing: browser part skipped'); print('%d/%d passed' % (n[0] - len(fails), n[0])); sys.exit(1 if fails else 0)

TMP = tempfile.mkdtemp(prefix='tmusiclib_')
said = []
MB._say = lambda m, status=None, pct=None: said.append((status, m))
MB._pause = lambda a=0, b=0: None
MB.X['M'] = types.SimpleNamespace(lib_dir=lambda: TMP, tracks=lambda full=False: ([], None), benchmark=lambda: {'artists': {}})
MODE = {'lib_at_creator': True}
CH = 'UCabcdefghij1234567890'
MOODS = ['Dark, Cinematic', 'Dramatic, Cinematic', 'Calm, Ambient', 'Bright, Happy, Pop', 'Funky, Jazz', 'Sad, Cinematic', 'Inspirational, Cinematic']
TRACKS = []
for i in range(120):
    tg = MOODS[i % len(MOODS)]
    if i == 101:
        tg = 'Angry, Rock'                                # the only angry track: far down the list
    TRACKS.append({'t': 'Track %03d' % i, 'a': 'Kevin MacLeod' if i % 9 == 0 else 'Artist %d' % (i % 13), 'g': tg, 'bpm': 80 + i % 60,
                   'd': '%d:%02d' % (1 + i % 3, (i * 7) % 60), 'cc': i % 9 == 0})
DISCOVER = [{'t': 'Spring In My Step', 'a': 'Silent Partner', 'g': 'Bright, Happy, Pop', 'bpm': 105, 'd': '1:59', 'cc': False},
            {'t': 'Statement', 'a': 'NEFFEX, Bryce Savage, Bran...', 'g': 'Dramatic, Hip-hop', 'bpm': 95, 'd': '3:07', 'cc': False},
            {'t': 'Hall of the Mountain King', 'a': 'Kevin MacLeod', 'g': 'Dramatic, Classical', 'bpm': 109, 'd': '2:33', 'cc': True},
            {'t': 'If I Had a Chicken', 'a': 'Kevin MacLeod', 'g': 'Bright, Happy', 'bpm': 128, 'd': '2:31', 'cc': True},
            {'t': 'Jazz In Paris', 'a': 'Media Right Productions', 'g': 'Bright, Happy, Jazz', 'bpm': 115, 'd': '1:43', 'cc': False}]
SIDE = ('<nav><a href="/channel/%s">Dashboard</a><a href="/channel/%s/videos">Content</a><a href="/channel/%s/creator_music?nav=1">Audio library</a></nav>' % (CH, CH, CH))
DASH = '<html><body>%s<h1>Channel dashboard</h1><div>Channel analytics</div><div>Current subscribers</div><div>0</div><div>Views</div><div>0</div></body></html>' % SIDE
LIB = r'''<html><head><style>.row{display:flex;gap:14px;height:52px;align-items:center}.row .dl{visibility:hidden}.row:hover .dl{visibility:visible}
#list{height:500px;overflow:auto}</style></head><body>%s
<div role="tablist"><span role="tab" id="t_d">Discover</span><span role="tab" id="t_m">Music</span><span role="tab">Sound effects</span><span role="tab">Your library</span></div>
<div id="ban">By using this audio library, you agree to the terms. <button onclick="this.parentNode.remove()">Got it</button></div>
<div id="main"></div>
<script>
const D=%s, T=%s; let shown=0;
function row(x,i){return `<div class="row"><img width=40 height=40><div><div>${x.t}</div><div>${x.a}</div></div>`+(x.cc?'<span aria-label="Attribution required" title="Attribution required">ⓘ</span>':'')+
 `<div>${x.g}</div><div>${x.bpm} BPM</div><div>${x.d}</div><button class="dl" aria-label="Download" onclick="dl(${i})">⤓</button><button aria-label="More actions">⋮</button></div>`}
function dl(i){const x=i<1000?T[i]:D[i-1000];const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([new Uint8Array(2000)],{type:'audio/mpeg'}));
 a.download=x.t+' - '+x.a.split(',')[0]+'.mp3';document.body.appendChild(a);a.click();a.remove()}  /* (Playwright cannot route download requests: a blob) */
function discover(){document.getElementById('main').innerHTML='<h2>Explore</h2><button>View all</button>'+D.map((x,i)=>row(x,1000+i)).join('')+'<h2>Moods</h2>'}
function more(){const L=document.getElementById('list');for(let k=0;k<30&&shown<T.length;k++,shown++)L.insertAdjacentHTML('beforeend',row(T[shown],shown))}
function music(){shown=0;document.getElementById('main').innerHTML='<div id="list"></div>';more();
 document.getElementById('list').addEventListener('scroll',e=>{const L=e.target;if(L.scrollTop+L.clientHeight>=L.scrollHeight-5)setTimeout(more,150)})}
document.getElementById('t_d').onclick=discover;document.getElementById('t_m').onclick=()=>setTimeout(music,300);discover();
</script></body></html>''' % (SIDE, json.dumps(DISCOVER), json.dumps(TRACKS))


def route(r):
    u = r.request.url
    if 'creator_music' in u and (MODE['lib_at_creator'] or 'nav=1' in u):
        return r.fulfill(body=LIB, content_type='text/html')
    return r.fulfill(body=DASH, content_type='text/html')    # /music, /channel/UC… and anything else: the dashboard


try:
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception as e:
            print('chromium missing: skipped (%s)' % str(e)[:80]); print('%d/%d passed' % (n[0] - len(fails), n[0])); sys.exit(1 if fails else 0)
        ctx = br.new_context(accept_downloads=True, viewport={'width': 1400, 'height': 900})
        ctx.route('**/*', route)
        pg = ctx.new_page()
        pg.goto('https://studio.youtube.com/channel/%s/music' % CH)
        ok(not MB._on_library(pg) and not MB._rows(pg), 'the dashboard (what /music shows now) is not taken for the Audio Library')
        r = MB._goto_library(pg, CH)
        ok(r and '/creator_music' in pg.url, 'the robot opens /creator_music (%s)' % pg.url)
        rows = MB._rows(pg)
        ok(len(rows) >= 30 and rows[0]['title'] == 'Track 000', 'the «Music» tab is opened: the whole list, not the 5 of Discover (%d rows)' % len(rows))
        ok(not pg.locator('#ban').count(), 'the terms banner is closed with «Got it»')
        cc = [x for x in rows if x['artist'] == 'Kevin MacLeod']
        ok(cc and all(x['license'] == 'cc-by' for x in cc) and all(x['license'] == 'yal' for x in rows if x['artist'] != 'Kevin MacLeod'),
           'the attribution icon -> Creative Commons; the others Audio Library licence')
        MODE['lib_at_creator'] = False                    # even /creator_music shows the dashboard -> the left menu
        pg.goto('https://studio.youtube.com/channel/%s' % CH)
        r = MB._goto_library(pg, CH)
        ok(r and 'nav=1' in pg.url and len(MB._rows(pg)) >= 30, 'still the dashboard -> «Audio library» in the left menu is clicked')
        MODE['lib_at_creator'] = True
        cat = MB._catalog(pg, 12)
        tr = cat['tracks']
        ok(len(tr) == 120, 'the growing list is read to its end by scrolling (%d tracks)' % len(tr))
        t101 = next((t for t in tr if t['title'] == 'Track 101'), {})
        ok(t101.get('moods') == ['angry'] and t101.get('genre') == 'rock' and cat['v'] == MB.CAT_V, 'moods / genre saved in the catalogue (v%s)' % cat.get('v'))
        pg.reload(); MB._open_music_tab(pg)                # back to the first 30 rows: track 101 is not on screen
        MB.ST['done'] = []
        MB._shop(pg, cat, [{'mood': 'angry', 'genre': 'rock', 'min_dur': 30, 'n': 1}, {'mood': 'dark', 'genre': 'cinematic', 'min_dur': 60, 'n': 1}], 2)
        files = sorted(os.listdir(os.path.join(TMP, 'audiolibrary')))
        ok(any(f.startswith('Track 101') and f.endswith('.mp3') for f in files), 'a track far down the list is found by scrolling and downloaded (%s)' % files)
        mp3 = [f for f in files if f.endswith('.mp3')]
        ok(len(mp3) == 2 and all(f + '.json' in files for f in mp3), 'two tracks, each with its json proof')
        meta = json.load(open(os.path.join(TMP, 'audiolibrary', next(f for f in mp3 if f.startswith('Track 101')) + '.json'), encoding='utf-8'))
        ok(meta['source'] == 'YouTube Studio Audio Library' and meta['moods'] == ['angry'] and meta['title'] == 'Track 101', 'proof: title, moods, source')
        ok(not any('پیدا نشد' in m for s, m in said), 'no «nothing found» message on a working library')
        # empty catalogue (the page could not be read) -> a clear message + screenshot, never «no track with this mood»
        said.clear()
        MB._shop(pg, {'tracks': []}, [{'mood': 'dark'}], 2)
        ok(any('آهنگ تازه‌ای با این حال‌وهوا نبود' in m and '(0 آهنگ)' in m for s, m in said), 'an empty catalogue says how many tracks it had')
        br.close()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
src = open(os.path.join(HERE, 'musicbot.py'), encoding='utf-8').read()
ok("'creator_music'" in src and 'ردیف آهنگ‌ها را نخواند' in src, 'robot: new address + a clear message when the rows cannot be read')
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
