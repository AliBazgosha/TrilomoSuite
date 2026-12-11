"""1.0.3 Lumo guard: Lumo is never drawn by Flow or the Gemini image engines (he is an overlay added in the Lumo / edit stage).
  1. a storyboard answer that gave Lumo's lines their own shots + named Lumo in prompts -> the Lumo shots are merged into the
     narrator shot (no word of the script is lost, order kept), no prompt / sheet / plate mentions Lumo or a mascot, reversible
  2. the storyboard prompt itself tells the AI the Lumo rule (WEB.storyboard, real code path, AI answer faked)
  3. every road to the image robot skips / scrubs Lumo: sb_prompts, auto.flow_prompts, qa._labels, the Script Lab fbPrompts,
     FlowBot.start (Flow + Gemini app), the send points, QA redo prompts
  4. storyboards saved before 1.0.3 are fixed once at start (lumo_migrate), the original kept
Run: python3 tests/tlumoimg.py"""
import os, sys, re, json, copy, tempfile, shutil
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tlumoimg_')
os.environ['TRILOMO_CORE_HOME'] = TMP
import lumoguard as LG

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


SCRIPT = """LUMO: Is the microwave a tiny sun?
NARRATOR: No. The microwave was invented by accident in 1945, when a melted chocolate bar ruined Percy Spencer's pocket.
NARRATOR: He did not cry. He made popcorn.
LUMO: I would cry.
NARRATOR: Lumo thinks that is a compliment. It is not.
NARRATOR: Today, ninety percent of American homes own one.
**LUMO (excited):** Ninety percent of homes have a tiny sun!
NARRATOR: Go away."""

FACE = 'photorealistic face, only the eyes, eyebrows and mouth are flat 2D cartoon stickers'
AI = {
    'title_fa': 'مایکروویو',
    'character_sheet_prompt': 'Reference sheet of Percy Spencer, a 1940s engineer in a grey suit, front, 3/4 and side, ' + FACE + ', plain light background. Lumo the yellow mascot stands next to him.',
    'environments': [{'id': 'E1', 'name': 'Raytheon lab', 'sheet_prompt': 'Wide establishing view of a 1945 radar lab, empty, vertical 9:16, warm palette, no text'},
                     {'id': 'E2', 'name': 'Lumo corner', 'sheet_prompt': 'A cosy corner where the mascot Lumo lives, vertical 9:16'}],
    'shots': [
        {'n': 1, 'line': 'LUMO: Is the microwave a tiny sun?', 'seconds': 2, 'env': 'E2', 'uses_character': False,
         'image_prompt': 'Close-up of Lumo, a small yellow cartoon mascot, staring at a glowing microwave, vertical 9:16', 'caption': 'SUN'},
        {'n': 2, 'line': "No. The microwave was invented by accident in 1945, when a melted chocolate bar ruined Percy Spencer's pocket.", 'seconds': 4, 'env': 'E1',
         'image_prompt': 'vertical 9:16, Percy Spencer looks down at his melted chocolate pocket next to a radar magnetron, same character as the reference sheet, ' + FACE},
        {'n': 3, 'line': 'He did not cry. He made popcorn.', 'seconds': 3, 'env': 'E1',
         'image_prompt': 'vertical 9:16, Percy holds a paper bag of popcorn, deadpan, warm light, with Lumo the mascot watching from the shelf, ' + FACE,
         'video_prompt': 'popcorn pops, Lumo cheers in the corner, slow push-in'},
        {'n': 4, 'line': 'I would cry.', 'seconds': 2, 'env': 'E2', 'uses_character': False,
         'image_prompt': 'Lumo crying big cartoon tears, vertical 9:16', 'caption': 'CRY'},
        {'n': 5, 'line': 'Lumo thinks that is a compliment. It is not.', 'seconds': 3, 'env': 'E1',
         'image_prompt': 'vertical 9:16, Percy raises one eyebrow, unimpressed, same character as the reference sheet, ' + FACE},
        {'n': 6, 'line': 'Today, ninety percent of American homes own one.', 'seconds': 3, 'env': '',
         'image_prompt': 'vertical 9:16, a 1950s American kitchen with a chrome microwave, warm palette, no people'},
        {'n': 7, 'line': 'Ninety percent of homes have a tiny sun!', 'seconds': 2, 'env': 'E2', 'speaker': 'lumo',
         'image_prompt': 'Lumo jumping with joy, vertical 9:16'},
        {'n': 8, 'line': 'Go away.', 'seconds': 1, 'env': 'E1',
         'image_prompt': 'vertical 9:16, Percy points at the door, deadpan, ' + FACE},
    ]}


def toks(s):
    return re.findall(r"[a-z0-9]+", (s or '').lower())


def no_lumo(res):
    bad = []
    for x in res.get('shots') or []:
        for f in ('image_prompt', 'video_prompt', 'face_expression'):
            if LG.has_lumo(x.get(f)):
                bad.append((x.get('n'), f, x.get(f)))
    if LG.has_lumo(res.get('character_sheet_prompt')):
        bad.append(('sheet', res['character_sheet_prompt']))
    for e in res.get('environments') or []:
        if LG.has_lumo(e.get('sheet_prompt')):
            bad.append(('env', e.get('id'), e['sheet_prompt']))
    return bad


# ---- 1. clean_storyboard
res = LG.clean_storyboard(copy.deepcopy(AI), SCRIPT)
labs = [x['n'] for x in res['shots']]
ok(labs == [2, 3, 5, 6, 8], 'Lumo-only shots (labelled, unlabelled, speaker=lumo, first line) are gone: %s' % labs)
ok(res['lumo_guard']['merged'] == 3, 'three Lumo shots merged (%s)' % res['lumo_guard'])
want = toks(' '.join(t for _, t in LG.script_lines(SCRIPT)))
got = toks(' '.join(x['line'] for x in res['shots']))
ok(got == want, 'every word of the script is still on a shot, in order (the picture holds while Lumo talks)')
ok(res['shots'][0]['line'].startswith('Is the microwave a tiny sun?') and res['shots'][0].get('lumo_over'), 'Lumo speaking first -> his line opens the first narrator shot')
ok(res['shots'][1]['line'].endswith('I would cry.') and res['shots'][1].get('lumo_over'), 'Lumo line after a narrator shot -> appended to it')
ok(res['shots'][1]['seconds'] == 5, 'the merged shot is held for both lines (3 + 2 s)')
ok(any(x['line'].startswith('Lumo thinks that is a compliment') for x in res['shots']), "a NARRATOR line that only names Lumo keeps its own shot")
ok(not no_lumo(res), 'no prompt, character sheet or environment plate mentions Lumo / a mascot %s' % no_lumo(res)[:2])
ok('Percy holds a paper bag of popcorn' in res['shots'][1]['image_prompt'] and 'deadpan' in res['shots'][1]['image_prompt'], 'scrubbing keeps the rest of the prompt word for word')
ok(res['character_sheet_prompt'].startswith('Reference sheet of Percy Spencer') and LG.PLAIN_MARK in res['character_sheet_prompt'] and FACE not in res['character_sheet_prompt'], 'the character sheet stays the protagonist (1.5.4: plain face, no stickers)')
ok(len(res['_pre_lumo_guard']['shots']) == 8, 'the original shots are kept (reversible)')
again = LG.clean_storyboard(copy.deepcopy(res), SCRIPT)
ok(again['shots'] == res['shots'] and again['lumo_guard']['merged'] == 0, 'idempotent: a second pass changes nothing')
ok(LG.script_lines('(LUMO, sad): oh no\nV.O.: fine\nLumo thinks: nothing') == [('lumo', 'oh no'), ('narrator', 'fine'), ('narrator', 'Lumo thinks: nothing')],
   'speaker labels: markdown / parenthesis tolerated, a narrator sentence starting with "Lumo" is not a Lumo line')
ok(LG.scrub('A man and Lumo stare at a microwave, vertical 9:16.') == 'A man stare at a microwave, vertical 9:16.', '"and Lumo" phrase removed')
ok(LG.scrub('Close-up of Lumo, a small yellow mascot, grinning.') == '', 'a prompt that is only about Lumo becomes empty')
ok(LG.safe_prompts([{'label': '01', 'prompt': 'Lumo waving, a mascot.'}, {'label': '02', 'prompt': 'a cat, with Lumo, vertical 9:16'}, {'label': '03', 'prompt': 'x' * 20, 'lumo': True}])
   == [{'label': '02', 'prompt': 'a cat, vertical 9:16'}], 'robot gate: Lumo-only prompts dropped, others scrubbed')

# ---- 2. WEB.storyboard (real path, AI answer faked)
import websearch as WS
seen = {}


def fake_gemini(self, parts, **kw):
    seen['p'] = parts[0]['text']
    return copy.deepcopy(AI)


WS.Web.gemini = fake_gemini
w = WS.Web.__new__(WS.Web)
w._q = lambda o: ['m']
r = WS.Web.storyboard(w, re.sub(r'(?m)^\s*\**LUMO[^:]*:\**\s*', 'LUMO: ', SCRIPT), 'style', {})
ok('LUMO RULE' in seen.get('p', '') and 'overlay' in seen['p'] and 'do NOT make a shot for a LUMO line' in seen['p'], 'the storyboard AI is told: Lumo is an overlay, no shot, never drawn')
ok([x['n'] for x in r['shots']] == [2, 3, 5, 6, 8] and not no_lumo(r), 'WEB.storyboard returns the guarded storyboard')
ok('LUMO RULE' in WS.Web.STUDIO_PROMPT, 'the prompt studio knows the Lumo rule too')

# ---- 3. every road to the image robot
raw = copy.deepcopy(AI)                                   # an unguarded storyboard (e.g. hand-edited)
import auto, qa
ap = auto.flow_prompts(raw)
ok(not any(p.get('label') in ('01',) for p in ap), 'auto.flow_prompts skips a "LUMO:" shot')
ok(not any(x['label'] in ('01', '07') for x in qa._labels(raw)), 'qa._labels (regen) skips Lumo shots')
src = {p: open(os.path.join(HERE, p), encoding='utf-8').read() for p in ('core/flowbot.py', 'core/gemapp.py', 'core/engine.py', 'tools/core_ui_source.html', 'web/content.js')}
ok('LG.safe_prompts(prompts)' in src['core/flowbot.py'], 'FlowBot.start passes every prompt through the Lumo gate')
ok("LG.scrub(it['prompt'])" in src['core/flowbot.py'] and "LG.scrub(it['prompt'])" in src['core/gemapp.py'], 'Flow and the Gemini app scrub the prompt again right before sending')
ok(src['web/content.js'].count('Lumo is an overlay, never an image') == 1 and "x.speaker==='lumo'" in src['tools/core_ui_source.html'], 'Script Lab robot (fbPrompts) skips Lumo shots')

import engine as E
sp = E.sb_prompts(raw)
ok(not any(p['label'] in ('01',) for p in sp), 'engine.sb_prompts (night batch) skips a "LUMO:" shot')
sp2 = E.sb_prompts(LG.clean_storyboard(copy.deepcopy(AI), SCRIPT))
ok([p['label'] for p in sp2 if p.get('kind') != 'ref'] == ['02', '03', '05', '06', '08'] and not any(LG.has_lumo(p['prompt']) for p in sp2), 'guarded storyboard -> robot list has no Lumo image at all')


class J:
    pass


fb = E.FB
job = {'id': 'tj', 'items': [{'label': '03', 'prompt': 'old', 'status': 'done'}]}
fb.jobs.append(job)
fb.retry_failed = lambda *a, **k: None
E.flow_redo('tj', ['03'], {'03': 'Percy eats popcorn, Lumo the mascot cheers beside him, vertical 9:16'})
ok(job['items'][0]['prompt'] == 'Percy eats popcorn, vertical 9:16', 'a QA redo prompt can not bring Lumo back (%s)' % job['items'][0]['prompt'])
fb.jobs.remove(job)

# FlowBot.start with a Lumo prompt (no thread really started)
started = {}
fb._thread = None
orig_thread = E.FLOWB.threading.Thread


class NoThread:
    def __init__(self, *a, **k):
        pass

    def start(self):
        started['yes'] = True

    def is_alive(self):
        return False


E.FLOWB.threading.Thread = NoThread
try:
    j2 = fb.start('t', [{'label': '01', 'prompt': 'Lumo the mascot waving'}, {'label': '02', 'prompt': 'a cat on a roof, beside Lumo, vertical 9:16'}], reuse=False)
    labs2 = [it['label'] for it in j2['items'] if it['kind'] == 'shot']
    ok(labs2 == ['02'] and not any(LG.has_lumo(it['prompt']) for it in j2['items']), 'FlowBot.start: Lumo-only item dropped, the other scrubbed - green variants too (%s)' % [it['label'] for it in j2['items']])
    fb.jobs.remove(j2)
except Exception as e:
    ok(False, 'FlowBot.start: %r' % e)
finally:
    E.FLOWB.threading.Thread = orig_thread
    fb._thread = None

# ---- 4. old storyboards fixed once at start
sid = E.save_script('storyboard', 'old', SCRIPT, {}, copy.deepcopy(AI))
sid2 = E.save_script('write', 'w', SCRIPT, {}, {'script': SCRIPT})
nm = E.lumo_migrate()
r2 = json.loads(E._row(sid)['result'])
ok(nm >= 1 and [x['n'] for x in r2['shots']] == [2, 3, 5, 6, 8] and not no_lumo(r2), 'lumo_migrate fixes an old saved storyboard')
ok(len(r2['_pre_lumo_guard']['shots']) == 8, 'old storyboard: original shots kept')
ok(json.loads(E._row(sid2)['result']) == {'script': SCRIPT}, 'other script kinds are not touched')
ok(E.lumo_migrate() == 0, 'runs once (second start changes nothing)')

shutil.rmtree(TMP, ignore_errors=True)
print('\n%d checks, %d failed' % (n[0], len(fails)))
sys.exit(1 if fails else 0)
