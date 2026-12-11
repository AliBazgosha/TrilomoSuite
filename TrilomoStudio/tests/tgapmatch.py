"""1.3.15: «why can't I find memes for my script with GapGPT, without Gemini?» Both AI steps of «میم برای هر خط»
(script_match = beats, meme_pick = the editor's pick) ran as the 'tagging' task, and tagging never goes to GapGPT because
library tagging sends pictures. Both steps are text only -> own task 'match' that follows the script's GapGPT model.
Checks: routing tables, model_for, and a full /api/script/match run with GapGPT and NO Gemini key."""
import os, sys, json, tempfile, threading, urllib.request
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


import websearch as WS
import gapgpt as G
import engine as E

# ---- 1. tables
ok(WS.METHOD_TASK['script_match'] == 'match' and WS.METHOD_TASK['meme_pick'] == 'match', 'both steps run as task "match"')
ok(WS.METHOD_TASK['ai_tag_batch'] == 'tagging', 'library tagging (pictures) stays "tagging"')
row = next((t for t in WS.TASKS if t['id'] == 'match'), None)
ok(row and row['kind'] == 'text' and 'match' in WS.TASK_IDS, '"match" is a text task in the router')
ok(G.FOLLOW.get('match') == 'script' and 'match' in G.GAP_TASKS, '"match" follows the script model on GapGPT')
ok('tagging' not in G.GAP_TASKS, 'tagging is still never sent to GapGPT')

# ---- 2. model_for
g = G.GapGPT.__new__(G.GapGPT)
g.enabled = lambda: True
g.models = lambda: [{'id': 'claude-opus-5.5'}, {'id': 'gemini-4-carbon'}]
R = {'script': 'gemini-4-carbon'}
g.routes = lambda: dict(R)
ok(g.model_for('match') == 'gemini-4-carbon', 'no pick -> the script route')
ok(g.model_for('match', 'claude-opus-5.5@high') == 'claude-opus-5.5', 'page pick -> that model')
ok(g.model_for('match', 'off') == '', '"Gemini only" -> Gemini')
ok(g.model_for('tagging', 'claude-opus-5.5') == '', 'tagging ignores a GapGPT pick')

# ---- 3. a full «میم برای هر خط» run: GapGPT answers both steps, Gemini has no key
asked = []


class FakeGap:
    def model_for(self, task, pick=None):
        return 'claude-opus-5.5' if task in ('match', 'script') else ''

    def effort_for(self, task, mid, pick=None):
        return ''

    def effort_label(self, e):
        return e

    def name_of(self, mid):
        return 'Claude Opus 5.5'

    def err_fa(self, e):
        return str(e)

    def ask(self, text, mid, json_mode=True, task='', effort=''):
        asked.append(task)
        if 'Split this voice-over script into editing BEATS' in text:
            data = {'beats': [{'line': 'You wake up in 1347.', 'intent': 'shock', 'meme_names': ['surprised man'], 'lib_queries': ['surprised'],
                               'tags': ['shocked'], 'beat_type': 'hook'},
                              {'line': 'The rats did not care.', 'intent': 'deadpan', 'lib_queries': ['rat'], 'tags': ['rat']}],
                    'title_fa': 'تست'}
        else:
            data = {'picks': []}
        return {'text': json.dumps(data), 'data': data, 'model': mid, 'name': 'Claude Opus 5.5', 'via': 'app', 'effort': ''}


E.WEB.gap = FakeGap()
E.WEB.cfg['gemini_key'] = ''; E.WEB.cfg['gemini_keys_extra'] = ''
E.WEB.cfg['api_keys'] = {}
gem_calls = []
_orig = WS.Web._gemini_only
WS.Web._gemini_only = lambda self, *a, **k: gem_calls.append(1) or (_ for _ in ()).throw(RuntimeError('NO_GEMINI_KEY'))
srv = E._Srv(('127.0.0.1', 0), E.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
rq = urllib.request.Request('http://127.0.0.1:%d/api/script/match' % srv.server_address[1],
                            json.dumps({'script': 'You wake up in 1347.\n\nThe rats did not care.', 'opts': {'tier': 'quality', 'gap': 'claude-opus-5.5'}}).encode(),
                            {'Content-Type': 'application/json'})
o = json.loads(urllib.request.urlopen(rq, timeout=30).read())
srv.shutdown()
ok('error' not in o and o.get('kind') == 'match', 'the run finishes without Gemini' + ('' if 'error' not in o else ' (' + str(o.get('error')) + ')'))
ok(len((o.get('result') or {}).get('beats') or []) == 2, 'beats come from GapGPT')
ok(asked and asked[0] == 'match', 'GapGPT asked as task "match"')
ok(not gem_calls, 'Gemini was never called')
used = o.get('used') or []
ok(any('GapGPT' in str(x.get('model')) and x.get('task') == 'match' for x in used), '"used" shows GapGPT for «میم برای هر خط»')
WS.Web._gemini_only = _orig

# ---- 4. UI labels
for path in ('web/content.js', 'tools/core_ui_source.html'):
    s = open(os.path.join(HERE, path), encoding='utf-8').read()
    ok("match:'میم برای هر خط'" in s, path + ': task label')
ok("match: 'f'" in open(os.path.join(HERE, 'web', 'models.js'), encoding='utf-8').read(), 'models.js: Gemini preset for "match"')

print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
