"""1.3.12: «does it use the models' full capacity?» - the doctor scored only some of the 7 rules (its JSON example had one item
and nothing was validated), the doctor read no skill at all, the writer missed SKILL.md (workflow / self-check /
non-negotiables) and 08_evidence, and nothing showed whether the chosen effort really made the model think.
Checks: the writer + doctor read the whole skill; the doctor must score all 7 rules + every self-check item; whatever it
skips is asked again and anything still missing is shown as «not checked»; GapGPT answers carry time / thought / served model."""
import os, sys, json, tempfile, subprocess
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
import skill as SK
import websearch as WS
import gapgpt as G

# ---- 1. the writer pack = the whole skill
pk = SK.prompt_pack(E.story_state())
for f in ('SKILL.md', '01_channel.md', '02_characters.md', '03_formats.md', '04_humor.md', '05_facts.md', '08_evidence.md', 'STATE.md'):
    ok(('FILE: ' + f) in pk or ('FILE: references/' + f) in pk, 'writer pack contains ' + f)
ok('Self-check' in pk or 'self-check' in pk.lower(), 'pack has the SKILL.md self-check')
ok('NON-NEGOTIABLE' in pk.upper(), 'pack has the non-negotiables')
ok('{{EVIDENCE}}' not in pk and '{{CATEGORIES}}' not in pk, 'placeholders are filled')
ok('06_voxcpm2' not in pk.split('FILE: references/')[-1][:30] and 'FILE: references/06' not in pk and 'FILE: references/07' not in pk,
   '06/07 stay their own steps')
ok(not pk.lstrip('<!- FILE:SKILL.md>\n').startswith('---\nname'), 'front matter stripped')
ok(len(pk) > 45000, 'pack is the full skill (%d chars)' % len(pk))

# ---- 2. the doctor prompt: all 7 rules + checklist + whole skill
calls = []
replies = []


def fake(self, parts, **kw):
    calls.append(parts[0]['text'])
    return replies.pop(0) if replies else {}


WS.Web.gemini = fake
W = WS.Web.__new__(WS.Web)
W._q = lambda o: ['m']
script = 'You wake up in 1347.\n\nLUMO: Is it Tuesday?\n\nThe rats did not care.'
full = {'score': 80, 'verdict_fa': 'خوب', 'rules': [{'n': k, 'score': 8, 'issue_fa': 'x'} for k in range(1, 8)],
        'checklist': [{'k': k, 'ok': True} for k in range(1, len(WS.SELF_CHECK_FA) + 1)], 'banned_hits': []}
replies[:] = [json.loads(json.dumps(full))]
r = W.script_review(script, E.RULES_7, 'style', 50, 19, {}, pk)
p = calls[0]
ok('EXACTLY 7 objects' in p and 'n = 1,2,3,4,5,6,7' in p, 'prompt demands exactly 7 rules')
ok('<<<SKILL' in p and 'FILE: references/04_humor.md' in p, 'doctor reads the whole skill')
ok(all(('%d. ' % i) in p for i in range(1, len(WS.SELF_CHECK) + 1)) and 'checklist' in p, 'doctor gets the numbered self-check')
ok('banned_hits' in p and 'LITERALLY' in p, 'doctor scans banned phrases literally')
ok(len(calls) == 1 and not r['review_retry'] and r['rules_missing'] == [], 'complete answer: no second call')
ok([x['n'] for x in r['rules']] == list(range(1, 8)) and len(r['checklist']) == len(WS.SELF_CHECK_FA), 'all rules + items kept in order')
ok(all(x.get('name_fa') for x in r['rules']) and all(x.get('item_fa') for x in r['checklist']), 'names filled')
# backward compat: no pack
calls.clear(); replies[:] = [json.loads(json.dumps(full))]
W.script_review(script, E.RULES_7, 'style', 50, 19, {})
ok('<<<SKILL' not in calls[0], 'without a pack the old prompt still works')

# ---- 3. the model skips rules -> asked again, only for the missing ones
calls.clear()
part = {'score': 70, 'rules': [{'n': 1, 'score': 9}, {'n': '3', 'score': 4}, {'n': 9, 'score': 1}, 'junk'], 'checklist': [{'k': 2, 'ok': False}]}
fix = {'rules': [{'n': 2, 'score': 6}, {'n': 4, 'score': 7}, {'n': 5, 'score': 5}, {'n': 6, 'score': 8}, {'n': 1, 'score': 0}],
       'checklist': [{'k': k, 'ok': True} for k in range(1, len(WS.SELF_CHECK_FA) + 1)]}
replies[:] = [part, fix]
r = W.script_review(script, E.RULES_7, 'style', 50, 19, {}, pk)
ok(len(calls) == 2, 'second call made')
ok('MISSING RULES (judge each): [2, 4, 5, 6, 7]' in calls[1], 'second call asks only the missing rules')
ok(r['review_retry'] and r['rules_missing'] == [7], 'rule 7 still missing after retry')
ok([x['n'] for x in r['rules']] == list(range(1, 8)), 'result always has rules 1..7')
ok(r['rules'][0]['score'] == 9, 'the retry cannot overwrite a rule already answered')
ok(r['rules'][6]['status'] == 'unchecked' and r['rules'][6]['score'] is None and 'بررسی نکرد' in r['rules'][6]['issue_fa'],
   'missing rule shown as «not checked», not silently dropped')
ok(r['checklist'][1]['ok'] is False and r['checklist'][0]['ok'] is True, 'checklist: first answer kept, gaps filled')
# retry crashes -> still 7 entries
calls.clear(); replies[:] = [{'rules': [{'n': 1, 'score': 5}]}]
WS.Web.gemini = lambda self, parts, **kw: (calls.append(1), (_ for _ in ()).throw(RuntimeError('x')) if len(calls) > 1 else {'rules': [{'n': 1, 'score': 5}]})[1]
r = W.script_review(script, E.RULES_7, 'style', 50, 19, {}, pk)
ok(len(r['rules']) == 7 and r['rules_missing'] == [2, 3, 4, 5, 6, 7], 'retry error: still 7 rows, 6 «not checked»')
WS.Web.gemini = fake

# ---- 4. the writer runs the self-check
calls.clear(); replies[:] = [{'script': 'x', 'self_check': [{'k': 1, 'ok': True}, {'k': 3, 'ok': False, 'note_fa': 'کوتاه'}, {'k': 'z'}]}]
W.models_for = lambda o: ['m']
r = W.write_script(pk, None, 'Black Death', None, 'short', 'F1', [], '', 'style', {})
ok('SELF-CHECK:' in calls[0] and '"self_check"' in calls[0] and 'SKILL.md steps 1-6' in calls[0], 'writer prompt: workflow + self-check')
ok(r['self_check'][1]['item_fa'] == WS.SELF_CHECK_FA[2], 'writer self-check labelled in Persian')

# ---- 4b. the joke writer reads the whole skill too (1.3.13)
calls.clear(); replies[:] = [{'jokes': []}]
W.humor_ref = SK.ref('04_humor.md')
W.jokes('Black Death', E.RULES_7, 'style', {}, pk)
ok('<<<SKILL' in calls[0] and 'FILE: SKILL.md' in calls[0] and 'FILE: references/02_characters.md' in calls[0], 'joke writer reads the whole skill')
calls.clear(); replies[:] = [{'jokes': []}]
W.jokes('x', E.RULES_7, 'style', {})
ok('<<<SKILL' not in calls[0], 'jokes without a pack still work')

# ---- 5. engine passes the whole skill to the doctor
src = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok('WEB.script_review(txt, RULES_7, style, len(words), round(len(words) / 2.6), opts, SK.prompt_pack(story_state()))' in src, 'engine sends the pack')
ok('WEB.jokes(txt, RULES_7, style, opts, SK.prompt_pack(story_state()))' in src, 'engine sends the pack to the joke writer')

# ---- 6. GapGPT collector: thought / time / served model
c = G.Collector()
c.acked = True; c.t_ack = 100.0
c.feed_event('reasoning_chunk', {}) if hasattr(c, 'feed_event') else None
m = {'response': [{'type': 'reasoning', 'content': 'hmm'}, {'type': 'text', 'content': 'hi'}], 'bot_name': 'claude-opus-5.5-x'}
try:
    c._final(m) if hasattr(c, '_final') else None
except Exception:
    pass
gsrc = open(os.path.join(HERE, 'core', 'gapgpt.py'), encoding='utf-8').read()
ok("'thought': bool(coll.thought or coll.reasoning)" in gsrc and "'think_secs'" in gsrc and "'served'" in gsrc, 'answer carries thought / secs / served')
ok("r.get('type') in ('reasoning', 'thinking')" in gsrc, 'reasoning blocks mark «thought»')
wsrc = open(os.path.join(HERE, 'core', 'websearch.py'), encoding='utf-8').read()
ok("'secs', 'thought', 'served')" in wsrc, 'used entries keep secs / thought / served')

# ---- 7. UI renders it (node)
for path, esc in (('web/content.js', 'cesc'), ('tools/core_ui_source.html', 'esc')):
    s = open(os.path.join(HERE, path), encoding='utf-8').read()
    i = s.index('function drawReview(r)'); j = s.index('\nfunction ', i + 10)
    fn = s[i:j]
    rev = {'score': 60, 'rules': r_ if (r_ := [{'n': k, 'name_fa': 'q', 'score': 7, 'evidence': 'You wake'} for k in range(1, 7)] +
                                        [{'n': 7, 'name_fa': 'q7', 'score': None, 'status': 'unchecked', 'issue_fa': 'نشد'}]) else [],
           'rules_missing': [7], 'review_retry': True, 'checklist': [{'k': 1, 'ok': True, 'item_fa': 'A'}, {'k': 2, 'ok': False, 'item_fa': 'B'}],
           'banned_hits': ['delve']}
    stub = "const %s=x=>String(x);const $=()=>({value:''}),fmtN=String,fmtD=String,fmtS=String,lintHtml=()=>'',factHtml=()=>'',cpBtn=()=>'';" % esc
    js = stub + "\n" + fn + "\nconsole.log(drawReview(" + json.dumps(rev, ensure_ascii=False) + "))"
    out = subprocess.run(['node', '-e', js], capture_output=True, text=True)
    h = out.stdout
    ok(out.returncode == 0 and '6/7 بررسی شد' in h and 'قانون 7 را' in h and '—' in h and '1/2 درست' in h and 'delve' in h and '«You wake»' in h,
       path + ': review shows count, «not checked», checklist, banned hits' + ('' if out.returncode == 0 else ' ' + out.stderr[-300:]))
    ok("x.thought?' · 🧠 فکر کرد'" in s and "x.secs?' · '+x.secs+' ث'" in s, path + ': used line shows time + thought')
    ok('خودبررسی نویسنده' in s, path + ': writer self-check shown')

print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
