import sys, os, json, tempfile, time
sys.path.insert(0, '/home/user/TrilomoStudio')
import qa
from PIL import Image, ImageDraw
time.sleep = lambda s: None
T = tempfile.mkdtemp(dir='/opt/b'); P = os.path.join(T, 'proj'); OUT = os.path.join(T, 'flow'); EPD = os.path.join(T, 'ep')
for d in (P, OUT, os.path.join(EPD, 'images')): os.makedirs(d, exist_ok=True)
GOOD, BAD = (60, 160, 90), (200, 40, 40)
def img(name, col):
    im = Image.new('RGB', (576, 1024), col); dr = ImageDraw.Draw(im)
    for i in range(0, 576, 18): dr.line([(i, 0), (576 - i, 1024)], fill=(20, 20, 20), width=2)
    dr.text((40, 40), name, fill=(255, 255, 255)); im.save(os.path.join(OUT, name), quality=90); return name
# shot 02 bad twice then good; shot 04 always bad; others good
PLAN = {'02': [BAD, BAD, GOOD], '04': [BAD] * 20}
gen = {}
def colour_for(lab):
    seq = PLAN.get(lab); k = gen.get(lab, 0); gen[lab] = k + 1
    return (seq[min(k, len(seq) - 1)] if seq else GOOD)
items = []
for lab in ['00', '1', '2', '3', '4', '5']:
    key = lab.zfill(2)
    items.append({'label': lab, 'status': 'done', 'files': [img('%s_a.jpg' % key, colour_for(key))], 'prompt': 'p' + key})
JOB = {'id': 'j1', 'out': OUT, 'per': 1, 'items': items}
calls = []
def core(path, data=None, timeout=15):
    calls.append((path, data and {k: v for k, v in data.items() if k != 'prompts'}))
    if path == '/api/flow/state': return {'running': False, 'job': JOB}
    if path == '/api/flow/redo':
        for l in data['labels']:
            it = next(i for i in items if i['label'].zfill(2) == l)
            it['files'].append(img('%s_r%d.jpg' % (l, len(it['files'])), colour_for(l)))
            assert '[QA]' in data['prompts'][l] and 'LOCKED CHARACTER' in data['prompts'][l], 'regen prompt carries the bible'
        return {'ok': True}
    if path == '/api/flow/pick':
        next(i for i in items if i['label'] == data['label'])['pick'] = data['f']; return {'ok': True}
    return {}
qa.core = core
def judge(tpl, fmt, refs, cands):
    from io import BytesIO
    out = []
    for i, b in enumerate(cands):
        r, g, _ = Image.open(BytesIO(b)).convert('RGB').resize((1, 1)).getpixel((0, 0))
        good = g > r
        sc = dict(identity=9 if good else 4, eyes=9 if good else 3, brows=9 if good else 2, mouth=8, style=9, prompt=8, artifacts=9, caption=10, face_real=9, sheet=9)
        out.append({'c': i + 1, **sc, 'issue_fa': '' if good else 'ابروها نازک‌اند', 'fix': '' if good else 'thick black brows exactly like the kit'})
    if tpl is qa.JUDGE_SET: return {'consistency': 8.5, 'outliers': []}
    v = {'cands': out}
    if tpl is qa.JUDGE_SHEET: v['locked_en'] = 'red fox, white chest, amber fur'
    return v
qa.judge = judge
class PJ:
    _load = staticmethod(lambda pid: ({}, P)); mv_data = staticmethod(lambda force=False: None)
    flow_jobs = staticmethod(lambda sid: [JOB]); mv_ep_dir = staticmethod(lambda sid: EPD)
shots = [{'n': i, 'image_prompt': 'shot %d of the fox' % i, 'line': 'l', 'env': ''} for i in range(1, 6)]
class CUT:
    ctx_of = staticmethod(lambda pid: {'sid': 7, 'res': {'shots': shots, 'character_sheet_prompt': 'fox sheet'}, 'fmt': 'short', 'script': ''})
class AI:
    err_fa = staticmethod(lambda e: str(e))
cfg = {}
qa.init(log=lambda *a: print('   log', *a), cfg=lambda: cfg, save_cfg=lambda u: cfg.update(u), data_home=lambda: T, mv_cfg=lambda: {}, PJ=PJ, CUT=CUT, AI=AI, inval=lambda p: None)
img('shot_01_old.jpg', BAD); os.rename(os.path.join(OUT, 'shot_01_old.jpg'), os.path.join(EPD, 'images', 'shot_01.jpg'))
msgs = []
rep = qa.run_images('E1', 'full', msgs.append, lambda: False)
print('summary:', rep['summary']); print('status', rep['status'], 'flags', rep['flags'])
for l, r in sorted(rep['shots'].items()): print(' ', l, r['s'], 'rounds', r['rounds'], 'best', r['best'], r['cands'][r['best']]['score'])
regens = [c for c in calls if c[0] == '/api/flow/redo']; print('regens', [(c[1]['labels'], c[1]['engine']) for c in regens])
n = 0
def ok(c, m):
    global n; assert c, m; n += 1; print('  ok', m)
ok(rep['shots']['02']['s'] == 'ok' and rep['shots']['02']['best'].startswith('02_r'), 'shot 02 fixed by regeneration')
ok(rep['shots']['02']['rounds'] == 2, 'shot 02 needed 2 rounds')
ok(rep['shots']['04']['s'] == 'flag' and rep['shots']['04']['rounds'] == 4, 'shot 04 flagged after 4 rounds (max)')
ok(rep['flags'] == ['04'] and rep['status'] == 'flag', 'only 04 flagged')
ok(all(rep['shots'][l]['rounds'] == 0 for l in ('01', '03', '05')), 'good shots never regenerated')
ok(qa.credits_left() == 50 - 6, 'credits used = regenerated images (%d left)' % qa.credits_left())
ok(next(i for i in items if i['label'] == '2')['pick'].startswith('02_r'), 'best image picked in the robot job')
ok(os.path.isdir(os.path.join(EPD, 'images', '_old_qa')), 'replaced episode image kept in _old_qa')
b = qa.bible('E1'); ok(b['char']['locked_en'].startswith('red fox'), 'bible locked from the sheet')
bd = qa.board_badges('E1'); ok(bd['04']['s'] in ('flag', 'bad') and bd['01']['s'] == 'ok', 'board badges %s' % {k: v['s'] for k, v in bd.items()})
ok(rep.get('set_consistency') == 8.5, 'gate 2 ran')
# credits run out -> deferred, hook shots first
PLAN['03'] = [BAD] * 9; gen['03'] = 0
for i in items:
    if i['label'] == '3': i['files'] = [img('03_x.jpg', BAD)]
rp = os.path.join(P, '04_storyboard', 'qa', 'qa_images.json'); R = json.load(open(rp)); R['shots'].pop('03'); json.dump(R, open(rp, 'w'))
cfg['qa'] = {'flow_daily': 6}
try:
    qa.run_images('E1', 'full', msgs.append, lambda: False); ok(False, 'should defer')
except qa.Deferred as e:
    ok('Flow' in str(e) and qa.report_images('E1')['deferred'] == 'credits', 'out of credits -> Deferred (continue tomorrow)')
print('PASS', n)
