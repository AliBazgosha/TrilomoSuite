"""1.3.3: «کالکشن معروف 2» + «کالکشن معروف 3» (200 meme videos + 200 meme images each) and
«کالکشن افکت‌های صوتی معروف» (famous sound effects, audio only, in category folders).
Checks: every manifest is valid, no video / image / sound is repeated across collections, every item carries
English matching tags + a "Use: …" note, the installer saves sounds as audio into sounds/<category>/, the note
reaches the library notes (full-text search), and the script matcher can ask for sounds separately (kinds filter)."""
import os, sys, json, tempfile, time, re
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


import memepack as MP
packs = {p['id']: p for p in MP.list_packs()}
ok({'famous_1', 'famous_2', 'famous_3', 'sfx_1'} <= set(packs), f'4 collections ship: {sorted(packs)}')
for pid, title in (('famous_2', 'کالکشن معروف 2'), ('famous_3', 'کالکشن معروف 3')):
    P = packs.get(pid) or {}
    V, I = P.get('videos', []), P.get('images', [])
    ok(P.get('name') == P.get('folder') == title, f'{pid} is named «{title}»')
    ok(len(V) == 200 and len(I) == 200, f'{pid}: 200 videos + 200 images (got {len(V)} + {len(I)})')
    ok(all(re.fullmatch(r'[\w-]{11}', v['id']) and v['url'].endswith(v['id']) and v.get('query') for v in V), f'{pid}: YouTube ids + search fallback')
    ok(all(1 <= v['dur'] <= 75 or v.get('end') for v in V), f'{pid}: short clips (long uploads are cut)')
    ok(all(re.fullmatch(r'https://i\.imgflip\.com/\w+\.(jpg|png|gif)', i['url']) for i in I), f'{pid}: direct image files')
S = packs.get('sfx_1') or {}
SN = S.get('sounds', [])
ok(S.get('name') == 'کالکشن افکت‌های صوتی معروف' and not S.get('videos') and not S.get('images'), 'sfx_1 is a sounds-only collection')
ok(len(SN) >= 200, f'sfx_1 has at least 200 sounds ({len(SN)})')
ok(all(re.fullmatch(r'[\w-]{11}', s['id']) and s.get('sub') and (s['dur'] <= 30 or s.get('end')) for s in SN), 'sounds: ids, a category folder, short (long ones are cut)')
ok(len({s['sub'] for s in SN}) >= 8, f"sounds are sorted into categories: {sorted({s['sub'] for s in SN})}")
ok({'vine boom', 'bruh', 'record scratch', 'sad trombone'} <= {s['name'].lower() for s in SN}, 'the famous sounds are in')

# across collections: nothing twice
vids = [v['id'] for p in packs.values() for v in p.get('videos', [])]
imgs = [i['url'].rsplit('/', 1)[1].split('.')[0] for p in packs.values() for i in p.get('images', [])]
snds = [s['id'] for p in packs.values() for s in p.get('sounds', [])]
ok(len(vids) == len(set(vids)), f'no video is in two collections ({len(vids)} total)')
ok(len(imgs) == len(set(imgs)), f'no image is in two collections ({len(imgs)} total)')
ok(len(snds) == len(set(snds)), f'no sound is repeated ({len(snds)})')
names = [(p['id'], k, x['name']) for p in packs.values() for k in ('videos', 'images', 'sounds') for x in p.get(k, [])]
ok(len({(k, nm.lower()) for _, k, nm in names}) == len(names), 'no name is repeated inside a media type')

# AI matching data
allit = [x for p in packs.values() for k in ('videos', 'images', 'sounds') for x in p.get(k, [])]
ok(all(x.get('tags') and all(re.fullmatch(r'[a-z0-9_]+', t) for t in x['tags']) for x in allit), 'every item has lowercase english tags')
withuse = sum(1 for x in allit if (x.get('use') or '').startswith('Use: '))
ok(withuse / len(allit) > 0.8, f'"Use: …" notes on most items ({withuse}/{len(allit)})')
beats = {'hook', 'punchline', 'escalation', 'loop', 'transition'}
clips = [x for p in packs.values() for k in ('videos', 'sounds') for x in p.get(k, [])]
ok(sum(1 for x in clips if beats & set(x['tags'])) / len(clips) > 0.4, 'many clips/sounds carry a beat tag (hook/punchline/escalation/loop/transition)')
by = {x['name']: x for x in allit}
ok({'impact', 'hook'} <= set(by['Vine Boom']['tags']) and {'choice', 'temptation'} <= set(by['Distracted Boyfriend']['tags'])
   and 'record_scratch' in by['Record Scratch']['tags'] and 'fail' in by['Sad Trombone']['tags'], 'famous items carry the right meaning tags')
ok(all('sfx' in s['tags'] for s in SN), 'every sound is tagged sfx')

# ---------------------------------------------------------------- installer + engine
TP = {'id': 'ts', 'name': 'افکت تست', 'folder': 'افکت تست', 'tags': ['sfx', 'sfx1'], 'videos': [], 'images': [],
      'sounds': [{'name': 'Vine Boom', 'id': 'VVVVVVVVVVV', 'url': 'https://www.youtube.com/watch?v=VVVVVVVVVVV', 'query': 'vine boom sound effect',
                  'sub': 'meme', 'tags': ['sfx', 'sound_effect', 'meme', 'impact', 'shock', 'hook'], 'use': 'Use: right after a shocking fact, twist or impossible number.'},
                 {'name': 'Whoosh', 'id': 'WWWWWWWWWWW', 'url': 'https://www.youtube.com/watch?v=WWWWWWWWWWW', 'query': 'whoosh', 'sub': 'transition', 'end': 12,
                  'tags': ['sfx', 'transition', 'whoosh'], 'use': 'Use: fast movement or a swipe transition.'}]}
seen_args = []


def fake(args, timeout):
    seen_args.append(args); tpl = args[args.index('-o') + 1]
    fp = tpl.replace('%(id)s', args[-1][-11:]).replace('%(ext)s', 'mp3').replace('%%', '%')
    open(fp, 'wb').write(b'\0' * 3000)
    return 0, fp + '\n', '', ''


try:
    import engine as E
    LIB = os.path.join(TMP, 'lib'); os.makedirs(LIB, exist_ok=True)
    E.CFG['library_folders'] = [LIB]
    E.full_index = lambda: True
    E.PACKS.ytdl_run = fake
    ok(E.PACKS.start(TP, 'sounds'), 'sounds install starts')
    t0 = time.time()
    while E.PACKS.state['running'] and time.time() - t0 < 30:
        time.sleep(0.1)
    root = os.path.join(LIB, 'افکت تست', 'sounds')
    ok(sorted(os.listdir(root)) == ['meme', 'transition'], 'sounds land in category folders')
    ok(os.listdir(os.path.join(root, 'meme')) == ['001 Vine Boom [VVVVVVVVVVV].mp3'], 'audio-only mp3 with a clean name')
    a = seen_args[0]
    ok('-x' in a and a[a.index('--audio-format') + 1] == 'mp3', 'yt-dlp is asked for audio only (mp3)')
    ok('*0-12' in seen_args[1], 'long sounds are cut to the useful seconds')
    st = E.PACKS.status(TP)
    ok(st['sounds'] == 2 and st['have_sounds'] == 2 and st['kind'] == 'sfx', 'status counts sounds on disk')
    c = E.db(); rows = {r['name']: r for r in c.execute('SELECT name,tags,notes,kind,license FROM items')}; c.close()
    r = rows.get('001 Vine Boom [VVVVVVVVVVV]')
    ok(r and r['kind'] == 'audio' and r['license'] == 'red', 'indexed as audio, red license')
    ok(r and {'sfx', 'audio', 'impact', 'hook', 'meme'} <= set(r['tags'].split(',')), f"sound tags: {r and r['tags']}")
    ok(r and 'Use: right after a shocking fact' in r['notes'], 'the "Use:" note is stored in the library notes')
    m = E.lib_match(['shocking fact twist'], [], limit=5)
    ok(m and m[0]['name'].startswith('001 Vine Boom'), 'full-text search finds a sound by its "Use:" note')
    m = E.lib_match(['swipe'], ['transition'], limit=5, kinds=('audio',))
    ok(m and m[0]['name'].startswith('002 Whoosh'), 'lib_match(kinds=audio) returns sounds')
    ok(E.lib_match(['vine boom'], ['sfx'], limit=5, kinds=('video', 'image')) == [], 'visual matching does not return sounds')
    calls = len(seen_args); E.PACKS.start(TP, 'all'); t0 = time.time()
    while E.PACKS.state['running'] and time.time() - t0 < 30:
        time.sleep(0.1)
    ok(E.PACKS.state['skip'] == 2 and len(seen_args) == calls, 're-install skips sounds already there')
except Exception:
    import traceback; traceback.print_exc(); ok(False, 'engine integration crashed')

src = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("b['lib_sfx'] = lib_match(" in src and "'videos', 'sounds')" in src, 'script match gives each beat its own sound suggestions; install accepts what=sounds')
ws = open(os.path.join(HERE, 'core', 'websearch.py'), encoding='utf-8').read()
ok('prefer these library tags' in ws and 'vine boom' in ws, 'the matcher prompt knows the library tag vocabulary + famous SFX names')
cj = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('فقط صداها' in cj and 'lib_sfx' in cj and 'have_sounds' in cj, 'UI: sounds count, sounds-only button, SFX suggestions per beat')

print(f'\n{n - bad}/{n} passed')
sys.exit(1 if bad else 0)
