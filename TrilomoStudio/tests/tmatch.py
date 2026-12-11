"""1.3.4: smart tagging no longer crashes on odd Gemini answers ("'list' object has no attribute 'get'"), and
«میم برای هر خط» understands what the memes MEAN: the script AI knows which memes are in the library, every beat gets
full-text candidates (meme names + intent + queries + tags), then one AI pass reads the whole script + what every
candidate means and picks per beat (or says "keep it clean"). Gemini is mocked here."""
import os, sys, json, tempfile, time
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


import engine as E
W = E.WEB
R = W._rows
ok(R([{'id': 1}, 'x', {'id': 2}]) == [{'id': 1}, {'id': 2}], '_rows: a bare JSON list is accepted')
ok(R({'items': [{'id': 1}]}) == [{'id': 1}] and R([{'items': [{'id': 3}]}]) == [{'id': 3}], '_rows: {"items":[..]} and [{"items":[..]}]')
ok(R({'result': [{'id': 4}]}) == [{'id': 4}] and R({'id': 5, 'tags': []}) == [{'id': 5, 'tags': []}] and R('oops') == [], '_rows: other wrappers / a single object / junk')

calls = []


def fake(answer):
    def g(parts, json_mode=True, temperature=0.4, models=None):
        calls.append(''.join(p.get('text', '') for p in parts if isinstance(p, dict)))
        if isinstance(answer, Exception):
            raise answer
        return answer(calls[-1]) if callable(answer) else answer
    return g


items = [{'id': 11, 'name': 'a', 'folder': 'f', 'kind': 'image', 'tags': '', 'notes': 'Use: x', 'transcript': '', 'img': None},
         {'id': 12, 'name': 'b', 'folder': 'f', 'kind': 'image', 'tags': '', 'notes': '', 'transcript': '', 'img': None}]
W.gemini = fake([{'id': '11', 'tags': ['smug']}, {'id': 12, 'tags': 'sad,crying'}])
r = W.ai_tag_batch(items)
ok(set(r) == {11, 12}, f'ai_tag_batch: bare list + string ids work ({sorted(r)})')
ok('notes=' in calls[-1] and 'meaning' in calls[-1], 'the tagger sees the "Use:" note and is asked what the meme MEANS')
W.gemini = fake({'items': [{'tags': ['x']}, {'tags': ['y']}]})
r = W.ai_tag_batch(items)
ok(r.get(11, {}).get('tags') == ['x'] and r.get(12, {}).get('tags') == ['y'], 'ai_tag_batch: missing ids -> same order as asked')

# ---- the real job against the library db
c = E.db()
for i, (nm, kind, tags, notes) in enumerate([
        ('001 Surprised Pikachu', 'image', 'meme,shock,surprise,hook', 'Use: right after a shocking fact, twist or impossible number.'),
        ('002 This Is Fine', 'image', 'meme,fire,disaster,denial', 'Use: denial, pretending everything is fine.'),
        ('003 Visible Confusion [AAAAAAAAAAA]', 'video', 'meme_video,confused,thinking', 'Use: a fact that makes no sense, a confusing rule or question.'),
        ('004 Crickets [BBBBBBBBBBB]', 'audio', 'sfx,silence,awkward,punchline', 'Use: dead silence after a bad joke.'),
        ('005 Vine Boom [CCCCCCCCCCC]', 'audio', 'sfx,impact,shock,hook', 'Use: a hard hit or a strong cut on a key word.'),
        ('006 Shocked Cat [DDDDDDDDDDD]', 'video', 'meme_video,shock,surprise,cat,hook', 'Use: right after a shocking fact.')]):
    c.execute("INSERT INTO items(path,name,folder,kind,ext,size,mtime,tags,notes,status,added) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (os.path.join(TMP, f'x{i}'), nm, 'کالکشن تست', kind, '.x', 1, 0, tags, notes, 'done', time.time()))
    E.fts_sync(c, c.execute('SELECT last_insert_rowid()').fetchone()[0])
c.commit(); c.close()
E.CFG['ai_rpm'] = 6000
W.gemini = fake(lambda txt: [{'id': int(t.split('id=')[1].split()[0]), 'tags': ['tagged_ok'], 'desc': 'd', 'meaning': 'm'}
                             for t in txt.split('\nITEM ')[1:]])
E.ai_tag_job(None, True)
c = E.db(); rows = c.execute('SELECT tags, ai_desc, ai_done FROM items').fetchall(); c.close()
ok(E.AI['error'] == '' and all(r['ai_done'] == 1 and 'tagged_ok' in r['tags'] for r in rows), f"smart tagging finishes with a bare-list answer (error={E.AI['error']!r})")
ok(all('meaning: m' in r['ai_desc'] for r in rows), 'the meme meaning is stored in the searchable AI description')
W.gemini = fake(lambda txt: (_ for _ in ()).throw(AttributeError("'list' object has no attribute 'get'")))
E.ai_tag_job(None, True)
ok(not E.AI['running'] and 'AttributeError' in E.AI['error'], 'an unexpected error in one batch is reported, the job ends cleanly')

# ---- library names for the script AI
names = E.lib_names(50)
ok('Visible Confusion' in names and 'Surprised Pikachu' in names and not any('[' in x or x[:3].isdigit() for x in names), f'lib_names are clean meme names: {names}')
W.gemini = fake([{'line': 'A shrimp can punch at 80 km/h.', 'beat_type': 'hook'}])
r = W.script_match('A shrimp can punch at 80 km/h.', 'style', {'lib_names': names})
ok(isinstance(r, dict) and r['beats'][0]['beat_type'] == 'hook', 'script_match: a bare list answer becomes {"beats": [...]}')
ok('MEMES IN THE LIBRARY' in calls[-1] and 'Visible Confusion' in calls[-1] and '"meme_names"' in calls[-1] and '"intent"' in calls[-1],
   'the script AI knows which memes are in the library and gives meme names + intent per beat')

# ---- match_memes: candidates + AI pick
beats = [{'line': 'A mantis shrimp punches at 80 km/h.', 'beat_type': 'hook', 'emotion': 'shock', 'intent': 'disbelief at an absurd number',
          'meme_names': ['surprised pikachu'], 'lib_queries': ['shocked face'], 'tags': ['shock', 'surprise'], 'sfx': ['vine boom']},
         {'line': 'Scientists still do not know why.', 'beat_type': 'punchline', 'emotion': 'awkward', 'intent': 'awkward silence',
          'meme_names': ['visible confusion'], 'lib_queries': ['confused'], 'tags': ['confused', 'awkward'], 'sfx': ['crickets']}]
ids = {}
c = E.db()
for r_ in c.execute('SELECT id,name FROM items'):
    ids[r_['name'].split(' [')[0][4:]] = r_['id']
c.close()


def pick_answer(txt):
    return {'picks': [{'beat': 0, 'visual': [ids['Shocked Cat'], 999999], 'sfx': ids['Vine Boom'], 'fit': 9, 'why_fa': 'شوک واقعی'},
                      {'beat': '1', 'visual': [], 'sfx': ids['Crickets'], 'fit': 3, 'why_fa': 'سکوت بهتر است'}]}


W.gemini = fake(pick_answer)
res = E.match_memes({'beats': json.loads(json.dumps(beats))}, 'script text', {})
b0, b1 = res['beats']
ok(res['ai_pick'] and b0['lib'][0]['name'].startswith('006 Shocked Cat') and b0['lib'][0].get('pick'), 'the AI pick comes first and is marked')
ok(all(x['kind'] != 'audio' for x in b0['lib']) and b0['lib_sfx'] and b0['lib_sfx'][0]['name'].startswith('005 Vine Boom') and b0['lib_sfx'][0].get('pick'),
   'visuals and sounds are separate; the picked sound comes first')
ok(not any(x['id'] == 999999 for x in b0['lib']), 'ids that were not candidates are ignored')
ok(b0['pick_why_fa'] == 'شوک واقعی' and b0['pick_fit'] == 9, 'the reason (Persian) and fit score are kept')
ok(b1.get('pick_none') and b1['lib_sfx'][0]['name'].startswith('004 Crickets'), '"keep this line clean" is passed on, the SFX still picked')
txt = calls[-1]
ok('Use: right after a shocking fact' in txt and 'disbelief at an absurd number' in txt and 'MEANING' in txt,
   'the picker sees what every candidate means ("Use:" notes) and what the viewer should feel')
ok(any(x['name'].startswith('001 Surprised Pikachu') for x in E.lib_match(['surprised pikachu'], [], kinds=('image',))), 'meme names find the template')
W.gemini = fake(RuntimeError('GEMINI_QUOTA'))
res = E.match_memes({'beats': json.loads(json.dumps(beats))}, 'script', {})
ok(not res['ai_pick'] and 'GEMINI_QUOTA' in res.get('ai_pick_error', '') and res['beats'][0]['lib'], 'if the AI pass fails, the plain search order stays')
res = E.match_memes({'beats': [beats[0], 'junk', None]}, 'script', {'ai_pick': False})
ok(len(res['beats']) == 1 and len(res['beats'][0]['lib']) <= 6 and len(res['beats'][0]['lib_sfx']) <= 3, 'junk beats are dropped; lists are trimmed')

cj = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('pick_why_fa' in cj and 'pickb' in cj and 'بدون میم بهتر است' in cj, 'UI: AI pick badge, reason and "no meme" advice per line')
print(f'\n{n - bad}/{n} passed')
sys.exit(1 if bad else 0)
