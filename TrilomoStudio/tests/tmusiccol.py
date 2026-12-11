"""1.5.6 music: ready-made collections + «downloaded but never reached the library» + «always: no suitable track».
No network: yt-dlp is a fake (search JSON + an MP3 made with ffmpeg); the Audio Library robot is a fake.
Checks:
  - music_collections.json: 2 x 200 real tracks, unique, valid moods, licence + credit line per track
  - choosing the right YouTube video: title / artist / official channel; never «1 hour», slowed, remix, a short, another song
  - one track: search -> download -> MP3 + <file>.json (licence, credit, source video) in music/collections/<col>/
  - the job: 3 tracks -> library (analysed, how=collection, credit kept), status «have», Audio Library tracks handed to the robot,
    YouTube «not a bot» stops after 2 tries with a clear Persian message
  - robot downloads: a file without .mp3 (GUID / .crdownload) / a zip / Chrome's own Downloads folder -> still in the library;
    the scan runs even when the run stopped with an error; loose title matching; picking works when the page gave no moods
  - the plan scans by itself when files are on disk but not indexed; state() reports them; UI + routes wired
Run: python3 tests/tmusiccol.py"""
import os, sys, json, types, tempfile, shutil, subprocess, zipfile, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tmusiccol_')
os.environ['TRILOMO_DOWNLOADS'] = os.path.join(TMP, 'Downloads')
os.makedirs(os.environ['TRILOMO_DOWNLOADS'])
import music as M
import musicbot as MB
import musiccol as COL

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


try:
    import imageio_ffmpeg
    FF = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FF = shutil.which('ffmpeg')


def mp3(path, secs=6, f=220):
    subprocess.run([FF, '-y', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=%d:duration=%d' % (f, secs), '-ac', '2', '-b:a', '128k', path],
                   check=True)
    return path


DATA = os.path.join(TMP, 'data')
CFG = {}
M.init(log=lambda *a: None, cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), data_home=lambda: DATA)
M.X['proxy'] = lambda: ''
BOT = []
FAKE_MB = types.SimpleNamespace(start=lambda kind, wants=None, *a, **k: BOT.append((kind, wants)) or {'ok': True})
COL.init(log=lambda *a: None, cfg=lambda: CFG, M=M, MB=FAKE_MB)
MB.init(log=lambda *a: None, cfg=lambda: CFG, M=M)

# ---- 1. the data
D = COL.data()
cs = {c['id']: c for c in D['collections']}
ok(set(cs) == {'yt_famous', 'no_copyright'} and all(len(c['items']) == 200 for c in cs.values()), 'two collections of 200 tracks')
allit = [i for c in cs.values() for i in c['items']]
ok(len({i['id'] for i in allit}) == 400, 'every track id is unique')
ok(all(i['mood'] in M.MOODS for i in allit), 'every mood is one the planner knows')
ok(all(i['lic'] in ('cc-by', 'credit', 'free', 'yal') for i in allit), 'licence per track')
ok(all(i['credit'] for i in cs['yt_famous']['items']) and all(i['lic'] in ('cc-by', 'credit') for i in cs['yt_famous']['items']),
   'famous YouTube tracks: all free with a credit line (kept per track)')
ok(all(i['lic'] in ('free', 'yal') and not i['credit'] for i in cs['no_copyright']['items']), 'no-copyright list: no credit needed at all')
ok(all(i['src'] == 'yal' for i in cs['no_copyright']['items'] if i['lic'] == 'yal') and sum(1 for i in allit if i['src'] == 'yal') >= 20,
   'Audio Library tracks go through the Studio robot (licence)')
km = next(i for i in allit if i['title'] == 'Monkeys Spinning Monkeys')
ok('Kevin MacLeod (incompetech.com)' in km['credit'] and 'by/4.0' in km['credit'], 'Kevin MacLeod: the exact CC BY credit line')
ok(any(i['artist'] == 'Alan Walker' and 'NoCopyrightSounds' in i['credit'] for i in allit), 'NCS: «Music provided by NoCopyrightSounds»')
ok(sum(1 for i in cs['no_copyright']['items'] if i['artist'].startswith('StreamBeats')) >= 150, 'StreamBeats (DMCA-free, no credit) is most of the second list')
ok(len({i['mood'] for i in allit}) >= 9, 'all kinds of moods (%d)' % len({i['mood'] for i in allit}))

# ---- 2. picking the right video
it = {'title': 'Fade', 'artist': 'Alan Walker', 'q': 'Alan Walker - Fade NCS'}
E = [{'id': 'a', 'title': 'Alan Walker - Fade [1 Hour Version]', 'channel': 'Loops', 'duration': 3600},
     {'id': 'b', 'title': 'Alan Walker - Fade (slowed + reverb)', 'channel': 'x', 'duration': 290},
     {'id': 'c', 'title': 'Alan Walker - Faded (Official Music Video)', 'channel': 'Alan Walker', 'duration': 212},
     {'id': 'd', 'title': 'Alan Walker - Fade [NCS Release]', 'channel': 'NoCopyrightSounds', 'duration': 264},
     {'id': 'e', 'title': 'Fade #shorts', 'channel': 'y', 'duration': 15}]
ok((COL.pick_result(it, E) or {}).get('id') == 'd', 'NCS: the official release, not the 1-hour loop / slowed / «Faded» / a short')
it = {'title': 'Investigations', 'artist': 'Kevin MacLeod'}
E = [{'id': 'a', 'title': 'Investigations - Kevin MacLeod', 'channel': 'Kevin MacLeod', 'duration': 191},
     {'id': 'b', 'title': 'Investigations Kevin MacLeod REMIX', 'channel': 'DJ x', 'duration': 200}]
ok((COL.pick_result(it, E) or {}).get('id') == 'a', 'Kevin MacLeod: his own upload, not a remix')
ok(COL.pick_result({'title': 'Ambient Gold', 'artist': 'StreamBeats by Harris Heller'},
                   [{'id': 'z', 'title': 'Lofi Hip Hop Radio 24/7', 'channel': 'Lofi', 'duration': 0}]) is None, 'nothing similar -> no download')
ok((COL.pick_result({'title': 'Ambient Gold', 'artist': 'StreamBeats by Harris Heller'},
                    [{'id': 'g', 'title': 'Ambient Gold', 'channel': 'StreamBeats by Harris Heller - Topic', 'duration': 163}]) or {}).get('id') == 'g',
   'StreamBeats «Topic» upload is found')

# ---- 3. one track with a fake yt-dlp
CALLS = []
MODE = {'bot': False}


class FakeYT:
    @staticmethod
    def run(cfg, args, timeout=900, nowin=0):
        CALLS.append(args)
        if MODE['bot']:
            return 1, '', 'ERROR: [youtube] Sign in to confirm you’re not a bot\nERROR: YT_LOGIN', 'yt-dlp'
        if '--flat-playlist' in args:
            q = args[-1].split(':', 1)[1]
            title = q.split(' - ', 1)[-1].replace(' NCS', '')
            art = q.split(' - ', 1)[0].replace('StreamBeats Harris Heller', 'StreamBeats by Harris Heller')
            return 0, json.dumps({'entries': [{'id': 'x1', 'title': '%s - %s (1 hour)' % (art, title), 'channel': 'loops', 'duration': 3600},
                                              {'id': 'x2', 'title': '%s - %s' % (art, title), 'channel': art + ' - Topic', 'duration': 180}]}), '', 'yt-dlp'
        o = args[args.index('-o') + 1]
        mp3(o.replace('%(ext)s', 'mp3'), 5)
        return 0, '', '', 'yt-dlp'


COL._yt = lambda: FakeYT
items = cs['yt_famous']['items']
dest = os.path.join(M.lib_dir(), 'collections', 'yt_famous')
os.makedirs(dest, exist_ok=True)
fp = COL.fetch_yt(items[0], dest)
meta = json.load(open(fp + '.json', encoding='utf-8'))
ok(fp.endswith('.mp3') and os.path.getsize(fp) > 10000 and os.path.dirname(fp) == dest, 'one track -> MP3 in music/collections/yt_famous')
ok(meta['col_id'] == items[0]['id'] and meta['license'] == 'cc-by' and 'incompetech' in meta['attribution'] and meta['url'].endswith('x2'),
   'sidecar json: licence, credit line, the chosen video (not the 1-hour one)')
ok('--ffmpeg-location' in CALLS[-1] and '-x' in CALLS[-1] and 'mp3' in CALLS[-1], 'yt-dlp: audio only, MP3, the app ffmpeg')
ok(not os.listdir(os.path.join(dest, 'yt_tmp')), 'the temp folder is left empty')

# ---- 4. the job
r = COL.start('yt_famous', n=3)
for _ in range(400):
    if not COL.JOB['running']:
        break
    time.sleep(0.1)
J = COL.JOB
ok(r['ok'] and r['n'] == 3 and len(J['done']) == 3 and not J['fail'], 'job: «next 20» style -> 3 new tracks (the one already there is skipped) %s' % J['msg'])
ts, _ = M.tracks()
cts = [t for t in ts if t.get('how') == 'collection']
ok(len(cts) == 4 and all(t.get('a') for t in cts), 'all 4 are in the library and analysed (%d)' % len(cts))
ok(all(M.needs_credit(t) and 'Kevin MacLeod' in M.credit_line(t) for t in cts), 'their credit lines go to the release pack')
st = COL.status()
ok(next(c for c in st['collections'] if c['id'] == 'yt_famous')['have'] == 4, 'status: 4 of 200 marked «in library»')
ok(COL.start('nope')['err'] == 'NO_COLLECTION', 'unknown collection refused')
ids = [i['id'] for i in cs['no_copyright']['items'] if i['src'] == 'yal'][:2] + [i['id'] for i in cs['no_copyright']['items'] if i['src'] == 'yt'][:1]
r = COL.start('no_copyright', ids=ids)
for _ in range(400):
    if not COL.JOB['running']:
        break
    time.sleep(0.1)
ok(r['n'] == 3 and len(COL.JOB['done']) == 1 and BOT and BOT[-1][0] == 'list' and len(BOT[-1][1]) == 2 and BOT[-1][1][0].get('col') == 'no_copyright',
   'selected: 1 StreamBeats via yt-dlp, 2 Audio Library tracks handed to the robot')
sb = [t for t in M.tracks()[0] if t.get('collection') == 'no_copyright']
ok(sb and not M.needs_credit(sb[0]) and sb[0]['license'] == 'free', 'StreamBeats track: no credit needed')
MODE['bot'] = True
CALLS.clear()
COL.start('yt_famous', n=5)
for _ in range(400):
    if not COL.JOB['running']:
        break
    time.sleep(0.1)
ok(len(COL.JOB['fail']) == 2 and 'ورود یوتیوب' in COL.JOB['fail'][0]['why'] and 'متوقف' in COL.JOB['msg'] and 'ورود یوتیوب' in COL.JOB['msg'],
   'YouTube «not a bot»: stops after 2 tries and says to sign in once (%s)' % COL.JOB['msg'][:60])
MODE['bot'] = False

# ---- 5. robot downloads that never reached the library (1.5.3 bug)
al = os.path.join(M.lib_dir(), 'audiolibrary')
guid = os.path.join(al, '3f2a9c1e-77aa-4b1e-9d1c-0f00ba5e1234')
subprocess.run([FF, '-y', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=330:duration=4', '-metadata', 'title=Space Walk', '-metadata', 'artist=Silent Partner',
                guid + '.mp3'], check=True); os.replace(guid + '.mp3', guid)
cr = os.path.join(al, 'Blue Skies - Silent Partner.mp3.crdownload')
mp3(os.path.join(TMP, 'b.mp3'), 4, 440); shutil.copy(os.path.join(TMP, 'b.mp3'), cr)
ok(MB.sniff_ext(guid) == '.mp3', 'a GUID download is recognised as MP3 by its bytes')
st = M.state('')
ok('unindexed' in st and 'broken' in st, 'state() reports unindexed / broken files')
r = M.scan()
names = sorted(os.path.basename(t['path']) for t in M.tracks()[0] if t.get('how') == 'robot')
ok(len(names) == 2 and all(x.endswith('.mp3') for x in names) and 'Blue Skies - Silent Partner.mp3' in names,
   'scan: the GUID file and the .crdownload become .mp3 and are indexed (%s)' % names)
ok(any(t.get('title') == 'Space Walk' and t.get('artist') == 'Silent Partner' for t in M.tracks(False)[0]), 'GUID-named MP3: title / artist read from its tags')
z = os.path.join(al, 'pack')
with zipfile.ZipFile(z, 'w') as zz:
    zz.write(os.path.join(TMP, 'b.mp3'), 'Ether - Silent Partner.mp3')
ok(MB.fix_audio_name(z) and os.path.isfile(os.path.join(al, 'Ether - Silent Partner.mp3')) and not os.path.exists(z), 'a zip is unpacked into the library')
tiny = os.path.join(al, 'broken'); open(tiny, 'wb').write(b'x' * 100)
ok(MB.fix_audio_name(tiny) is None and not os.path.exists(tiny), 'an empty / broken download is removed, not indexed')
t0 = time.time()
shutil.copy(os.path.join(TMP, 'b.mp3'), os.path.join(os.environ['TRILOMO_DOWNLOADS'], 'Days Are Long - Silent Partner.mp3'))
got = MB._from_downloads_folder({'title': 'Days Are Long', 'artist': 'Silent Partner'}, t0, al, wait=2)
ok(got and os.path.dirname(got) == al and not os.listdir(os.environ['TRILOMO_DOWNLOADS']), 'Chrome saved it in Downloads itself -> moved into the library')
ok(MB._from_downloads_folder({'title': 'X'}, time.time() + 5, al, wait=1) is None, 'nothing new in Downloads -> None (no old file taken)')
MB.ST['done'] = [{'title': 'a'}]; MB.ST['status'] = 'error'; MB.ST['msg'] = 'خطای ربات موسیقی: page closed'
MB._index_new()
ok(len([t for t in M.tracks()[0] if t.get('how') == 'robot']) == 4 and 'در کتابخانه' in MB.ST['msg'], 'after an error the downloads are still indexed (%s)' % MB.ST['msg'][-50:])
ok(MB.same_track({'title': 'Is this really happening', 'artist': 'TrackTribe'}, {'title': 'Is This Really Happening?', 'artist': 'TrackTribe'}),
   'loose match: case + punctuation')
ok(MB.same_track({'title': 'Heroes Tonight', 'artist': 'Janji, Johnning'}, {'title': 'Heroes Tonight (feat. Johnning)', 'artist': 'Janji'}),
   'loose match: «(feat. …)» and artist lists')
ok(not MB.same_track({'title': 'Faded', 'artist': 'Alan Walker'}, {'title': 'Fade', 'artist': 'Alan Walker'}), 'short titles stay strict (Fade ≠ Faded)')
ok(not MB.same_track({'title': 'Blue Skies', 'artist': 'Other'}, {'title': 'Blue Skies', 'artist': 'Silent Partner'}), 'same title, other artist -> no')
cat = {'tracks': [{'title': 'T%d' % k, 'artist': 'A', 'dur': 120, 'moods': [], 'genre': '', 'license': 'yal'} for k in range(10)]}
p = MB.pick_from_catalog(cat, [{'mood': 'dark', 'genre': 'cinematic', 'min_dur': 60, 'n': 2}, {'mood': 'calm', 'n': 2}], set(), {}, 10)
ok(len(p) == 4, 'the page gave no moods at all -> still picks long tracks (was: «no track with this mood»)')

# ---- 6. plan scans by itself; UI + routes
open(os.path.join(M.lib_dir(), 'inbox', 'Own Track - Me.mp3'), 'wb').write(open(os.path.join(TMP, 'b.mp3'), 'rb').read())
ok(M.state('')['unindexed'] == 1, 'state(): 1 file on disk the index does not know yet')
ok(M.disk_audio() == len(M.tracks(False)[0]) + 1, 'disk_audio counts the music folders')
src = open(os.path.join(HERE, 'music.py'), encoding='utf-8').read()
ok('if not ts and (tracks(False)[0] or disk_audio()):' in src, 'plan: files there but not indexed -> scan first (no false «no suitable track»)')
mj = open(os.path.join(HERE, 'web', 'music.js'), encoding='utf-8').read()
ok('function muCols' in mj and "act: 'cols'" in mj and "'col_get'" in mj and 'data-mu-colsel' in mj and 'r.unindexed > 0' in mj,
   'music page: collections tab (tick / next 20 / all), auto-add of new files')
aj = open(os.path.join(HERE, 'web', 'app.js'), encoding='utf-8').read()
ok("sub: 'cols'" in aj, 'app tab «📦 مجموعه‌های آماده»')
p6 = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok("if a == 'cols':" in p6 and "if a == 'col_get':" in p6 and 'MCOL.init(' in p6 and "st['col']" in p6, 'routes: cols / col_get / col_stop + job in /api/music')
r = subprocess.run(['node', '--check', os.path.join(HERE, 'web', 'music.js')], capture_output=True)
ok(r.returncode == 0, 'music.js parses')

shutil.rmtree(TMP, ignore_errors=True)
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
