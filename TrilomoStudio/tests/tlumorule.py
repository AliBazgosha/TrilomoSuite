"""1.3.1: the script doctor said "Lumo breaks the channel's main rule (no mascot)". Cause: the picture style guide said
"Each video has its own protagonist - NEVER a channel mascot" (meant: the image protagonist is never the mascot, Lumo is an
overlay) and the doctor prompt had no Lumo rule. Checks: the style sentence is unambiguous, a saved config is migrated
(custom styles keep everything else), and the doctor + joke writer get the cameo rules and must keep LUMO lines."""
import os, sys, json, tempfile, shutil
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


OLD = 'Each video has its own protagonist (an animal or a historical person type) - NEVER a channel mascot.'
CUSTOM = 'My own look: neon palette. ' + OLD + ' Extra rule: always vertical.'
json.dump({'style_guide': CUSTOM}, open(os.path.join(TMP, 'config.json'), 'w', encoding='utf-8'))
try:
    import engine as E
    ok(OLD not in E.STYLE_DEFAULT and 'picture rule only' in E.STYLE_DEFAULT and 'required part of every Short' in E.STYLE_DEFAULT,
       'default style: the mascot sentence is a picture rule, cameos are required in the script')
    cfg = E.load_cfg()
    ok(cfg['style_guide'] == CUSTOM.replace(OLD, E.STYLE_MASCOT_NEW), 'a saved custom style: only that sentence is replaced, the rest stays')
    ok(json.load(open(os.path.join(TMP, 'config.json'), encoding='utf-8'))['style_guide'] == cfg['style_guide'], 'the migration is saved')
    old_v11 = E.STYLE_V11.replace(E.STYLE_MASCOT_NEW, OLD)
    json.dump({'style_guide': old_v11}, open(os.path.join(TMP, 'config.json'), 'w', encoding='utf-8'))
    ok(E.load_cfg()['style_guide'] == E.STYLE_DEFAULT, 'the untouched old v11 default still becomes the current default')
    json.dump({'style_guide': E.STYLE_V153}, open(os.path.join(TMP, 'config.json'), 'w', encoding='utf-8'))
    ok(E.load_cfg()['style_guide'] == E.STYLE_DEFAULT and 'sticker' not in E.STYLE_DEFAULT and 'PLAIN face' in E.STYLE_DEFAULT,
       '1.5.4: the untouched 1.5.3 default (sticker face) becomes the plain-face default')
    json.dump({'style_guide': 'Totally custom, no mascot words.'}, open(os.path.join(TMP, 'config.json'), 'w', encoding='utf-8'))
    ok(E.load_cfg()['style_guide'] == 'Totally custom, no mascot words.', 'a style without that sentence is never touched')

    import websearch as WS
    seen = {}
    WS.Web.gemini = lambda self, parts, **kw: seen.setdefault('p', parts[0]['text']) and {}   # first prompt (1.3.12 may ask again)
    w = WS.Web.__new__(WS.Web)
    w._q = lambda o: ['m']
    WS.Web.script_review(w, 'You are a sardine.\nLUMO: Hi!\nNARRATOR: No.', E.RULES_7, E.STYLE_DEFAULT, 190, 73, {})
    p = seen['p']
    ok(WS.LUMO_SCRIPT_RULE in p, 'the script doctor gets the Lumo cameo rules')
    ok('NEVER flag Lumo' in p and 'NEVER remove LUMO lines' in p and 'PICTURE rule' in p, 'it is told the style sentence is a picture rule and must keep Lumo')
    ok('"lumo_fa"' in p and 'keep the LUMO: lines' in p, 'it reports on the cameos and its rewrite keeps the LUMO lines')
    ok('2-3 cameos' in WS.LUMO_SCRIPT_RULE and 'never in the hook' in WS.LUMO_SCRIPT_RULE and 'must not break the' in WS.LUMO_SCRIPT_RULE,
       'cameo rules match the skill (count, not in the hook, loop-safe)')
    seen.clear()
    WS.Web.jokes(w, 'sardines', E.RULES_7, E.STYLE_DEFAULT, {})
    ok(WS.LUMO_SCRIPT_RULE in seen['p'], 'the joke writer gets the Lumo rule too')
    ch = open(os.path.join(HERE, 'core', 'channel.py'), encoding='utf-8').read()
    ok('never a channel mascot' not in ch and '2-3 short cameos' in ch, 'channel brain text says the same')
    ui = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
    ok('r.lumo_fa?' in ui, 'Script Lab shows the doctor\'s Lumo note')
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
