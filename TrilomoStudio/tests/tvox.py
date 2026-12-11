"""1.3.14: «why are there no VoxCPM2 chunks?» The voice step always went to Gemini (voice_prep was never a GapGPT task), so with
GapGPT writing and Gemini not answering the chunks came back empty - and anything but {"vox":[...]} was silently dropped.
Checks: rule-based chunks follow 06_voxcpm2 (speaker, <=180 chars, base instructions, numbers as words, cut-off insult, HAND silent);
any answer shape is accepted; make_vox falls back on error / empty / dropped text; voice_prep follows the script's GapGPT model;
/api/write/vox (re)makes chunks for a saved script; the UI has the button and the note."""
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


import voxchunk as VC
import engine as E
import gapgpt as G

# ---- 1. numbers as spoken words (06 rule 7)
W = VC.numbers_to_words
ok(W('You wake up in 1347.') == 'You wake up in thirteen forty-seven.', 'year after "in"')
ok(W('25 million people') == 'twenty-five million people', 'plain number')
ok(W('3,000 kg, 0.3 seconds') == 'three thousand kg, zero point three seconds', 'thousands separator + decimal')
ok(W('In 1347, it') == 'In thirteen forty-seven, it', 'comma after a year is kept')
ok(W('the 1990s') == 'the nineteen nineties' and W('the 1900s') == 'the nineteen hundreds', 'decades')
ok(W('3000 BC') == 'three thousand BC' and W('500 BC') == 'five hundred BC', 'BC years')
ok(W('$2.5 billion, 40%') == 'two point five billion dollars, forty percent', 'money + percent')
ok(W('the 21st time') == 'the twenty-first time' and W('3rd') == 'third' and W('12th') == 'twelfth', 'ordinals')
ok(W('1500 meters') == 'one thousand five hundred meters', 'a 4-digit amount that is not a year')
ok(W('1,250,000') == 'one million two hundred and fifty thousand', 'millions')

# ---- 2. rule chunks (06 rules)
S = '''You wake up in 1347. Your neighbour is coughing.

LUMO: Is it Tuesday?

Nobody asked. Get out of the frame, you

HAND: nudge - pushes Lumo out of frame

As we were saying. The rats did not care. By the end, one in three people was gone, and the doctors still blamed the planets, the air, the bad smells, and anyone who looked slightly different from everyone else in the whole town, every single day.'''
C = VC.rule_chunks(S)
ok(C and [c['i'] for c in C] == list(range(1, len(C) + 1)), 'numbered 1..n')
ok(all(len(c['text']) <= VC.MAX for c in C), 'every chunk <= 180 chars')
ok(not any('HAND' in c['text'] or 'nudge' in c['text'] for c in C), 'HAND: line is silent')
lumo = [c for c in C if c['speaker'] == 'lumo']
ok(len(lumo) == 1 and lumo[0]['text'] == 'Is it Tuesday?' and lumo[0]['instruction'].startswith('(' + VC.LUMO) and lumo[0]['takes'] == 2, 'Lumo chunk: base instruction, 2 takes')
ok(all(c['instruction'].startswith('(' + VC.NARR) for c in C if c['speaker'] == 'narrator'), 'narrator base instruction everywhere')
cut = [c for c in C if 'irritated' in c['instruction']]          # 1.4.8: the mild harsh line
ok(len(cut) == 1 and cut[0]['text'].endswith('you') and cut[0]['pause_after_ms'] == 0 and cut[0]['takes'] == 3 and cut[0].get('note'), 'cut-off insult: hard cut, 0 ms, 3 takes')
ok(C[0]['text'] == 'You wake up in thirteen forty-seven.' and C[0]['pause_after_ms'] == 200, 'hook: numbers as words, 200 ms after')
ok(not any(ch.isdigit() for c in C for ch in c['text']), 'no digits left')
ok(VC.coverage(S, C) == 1.0, 'rule chunks cover the whole script')
ok(all(c['cfg'] == 1.8 for c in C if len(c['text']) > 150), 'long chunks get cfg 1.8 (1.4.8)')
ok(VC.rule_chunks('') == [] and VC.rule_chunks('HAND: point - x') == [], 'empty / stage-only script -> no chunks')

# ---- 3. any answer shape
ok(VC.normalise({'vox': [{'text': 'a'}]})[0][0]['text'] == 'a', '{"vox": [...]}')
ok(VC.normalise({'chunks': [{'text': 'a', 'speaker': 'LUMO'}]})[0][0]['speaker'] == 'lumo', '{"chunks": [...]} + speaker case')
ok(VC.normalise([{'line': 'b'}])[0][0]['text'] == 'b', 'a bare list, "line" key')
ok(VC.normalise({'whatever': [{'text': 'c'}], 'voice_tips_fa': 'x'}) == ([{'text': 'c', 'i': 1, 'speaker': 'narrator', 'instruction': '', 'takes': 1, 'pause_after_ms': 200}], 'x'), 'unknown key with a list of chunks')
ok(VC.normalise({'vox': ['junk', {'text': ''}, {'text': 'HAND: nudge'}]})[0] == [], 'junk / empty / HAND dropped')

# ---- 4. make_vox: AI first, rules when it fails
ORIG_VOX = E.WEB.__class__.vox_chunks
seen = {}


def fake(ans=None, err=None):
    def f(self, ref, res, opts):
        seen['opts'] = opts; seen['n'] = seen.get('n', 0) + 1
        if err:
            raise err
        return ans
    return f


res = {'script': S}
E.WEB.__class__.vox_chunks = fake(err=RuntimeError('GEMINI_NET: blocked'))
r = E.make_vox(res, {'tier': 'hydrogen', 'gap': 'claude-opus-5.5'})
ok(r['vox_auto'] and r['vox'] == C and 'GEMINI_NET' in r['vox_error'], 'model error -> rule chunks + the reason')
ok(seen['opts'] == {'tier': 'fast', 'gap': 'claude-opus-5.5'}, 'hydrogen -> fast, GapGPT pick passed on')
E.WEB.__class__.vox_chunks = fake({'vox': [], 'voice_tips_fa': ''})
r = E.make_vox(res, {})
ok(r['vox_auto'] and r['vox'] and 'برنگرداند' in r['vox_error'], 'empty answer -> rule chunks')
E.WEB.__class__.vox_chunks = fake({'vox': [{'i': 1, 'speaker': 'narrator', 'text': 'You wake up.'}], 'voice_tips_fa': ''})
r = E.make_vox(res, {})
ok(r['vox_auto'] and 'جا انداخت' in r['vox_error'] and r['vox_cover'] < 0.85, 'model dropped most of the script -> rule chunks')
good = [{'i': i, 'speaker': c['speaker'], 'instruction': c['instruction'] + ' ', 'text': c['text']} for i, c in enumerate(C, 1)]
E.WEB.__class__.vox_chunks = fake({'vox': good, 'voice_tips_fa': 'نکته'})
r = E.make_vox(res, {})
ok(not r['vox_auto'] and r['vox'] == good and r['voice_tips_fa'] == 'نکته' and r['vox_error'] == '', 'good answer is kept as is')
seen.clear()
r = E.make_vox({'script': 'HAND: nudge - x'}, {})
ok(r['vox'] == [] and not seen, 'nothing to voice -> no model call')

# ---- 5. the real vox_chunks normalises a non-standard answer
import websearch as WS
w = WS.Web.__new__(WS.Web)
w.models_for = lambda o: ['m']
orig_gem = WS.Web.gemini
WS.Web.gemini = lambda self, parts, **kw: {'chunks': [{'speaker': 'Narrator', 'text': 'Hi.'}], 'voice_tips_fa': 't'}
cur_vox = WS.Web.vox_chunks
WS.Web.vox_chunks = ORIG_VOX
out = ORIG_VOX(w, 'ref', {'script': 'Hi.'}, {})
ok(out['vox'] == [{'speaker': 'narrator', 'text': 'Hi.', 'i': 1, 'instruction': '', 'takes': 1, 'pause_after_ms': 200}] and out['voice_tips_fa'] == 't', 'vox_chunks accepts {"chunks"}')
WS.Web.gemini = orig_gem
WS.Web.vox_chunks = cur_vox

# ---- 6. voice_prep follows the script's GapGPT model
ok('voice_prep' in G.GAP_TASKS and G.FOLLOW['voice_prep'] == 'script', 'voice_prep is a follow task')
g = G.GapGPT.__new__(G.GapGPT)
g.enabled = lambda: True
g.models = lambda: [{'id': 'claude-opus-5.5'}, {'id': 'gemini-4-carbon'}]
ROUTES = {'script': 'gemini-4-carbon'}
g.routes = lambda: dict(ROUTES)
ok(g.model_for('voice_prep') == 'gemini-4-carbon', 'no pick -> the script route')
ok(g.model_for('voice_prep', 'claude-opus-5.5@high') == 'claude-opus-5.5', 'page pick -> the same model as the script')
ok(g.model_for('voice_prep', 'off') == '', '"Gemini only" stays Gemini')
ROUTES['script'] = ''
ok(g.model_for('voice_prep') == '', 'script on Gemini -> chunks on Gemini')
ROUTES['voice_prep'] = 'gemini-4-carbon'
ok(g.model_for('voice_prep') == 'gemini-4-carbon' and g.model_for('voice_prep', 'claude-opus-5.5') == 'claude-opus-5.5', 'own route used; a page pick still wins (like every task)')

# ---- 7. /api/write/vox on a real engine
E.WEB.__class__.vox_chunks = fake(err=RuntimeError('quota'))
sid = E.save_script('write', 'old', S, {'tier': 'fast'}, {'script': S, 'vox': []})
srv = E._Srv(('127.0.0.1', 0), E.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]


def post(path, body):
    rq = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(rq, timeout=20).read())


o = post('/api/write/vox', {'id': sid, 'opts': {'tier': 'fast'}})
ok(o.get('kind') == 'write' and len(o['result']['vox']) == len(C) and o['result']['vox_auto'], 'endpoint makes chunks for an old script')
c = E.db(); saved = json.loads(c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone()[0]); c.close()
ok(len(saved['vox']) == len(C) and saved['script'] == S, 'chunks are saved with the script')
sid2 = E.save_script('storyboard', 'sb', S, {}, {'shots': []})
o = post('/api/write/vox', {'id': sid2})
ok(len(o['result']['vox']) == len(C), 'a script without "script" in its result uses its input')
ok('error' in post('/api/write/vox', {'id': 999999}), 'unknown id -> error')
srv.shutdown()

# ---- 8. UI
for path in ('web/content.js', 'tools/core_ui_source.html'):
    s = open(os.path.join(HERE, path), encoding='utf-8').read()
    ok('voxRedo(this)' in s and 'async function voxRedo' in s and "/api/write/vox'" in s, path + ': 🎙 button + call')
    ok('r.vox_auto?' in s and 'قانون‌های اسکیل' in s, path + ': note when the rules made the chunks')

print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
