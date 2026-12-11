"""1.5.10 shared background plates: ONE background per place (and camera height), cut for the closer shots.
  - shots of one environment at eye level / dutch share the widest one's plate (zoom by lens, new centre, blur for close-ups, tilt for dutch)
  - high / low / bird / worm = a really different view -> its own plate (shared again by the same angle in that place)
  - the master's prompt asks for deep focus (it is cropped later); a sharer is never sent to an engine, it is cut when its master is done
  - a failed master -> the sharer is generated on its own; the export cuts again from the big (upscaled) master the user picked
Run: python3 tests/tbgshare.py"""
import os, sys, json, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(HERE, 'core'), HERE]
from PIL import Image, ImageDraw
import numpy as np
import direction as D, lumoguard as LG, plates, flowbot as FB
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def sb():
    sh = lambda k, env, dist, ang, extra='': {'n': k, 'env': env, 'distance': dist, 'angle': ang, 'uses_character': True, 'emotion': 'neutral', 'intensity': 0.9 if dist in ('CU', 'ECU') else 0.5,
                                            'image_prompt': 'The fox stands in the %s. %s' % (env, extra), 'line': 'x', 'view': '3/4 left' if k % 2 else '3/4 right'}
    return {'character_sheet_prompt': 'A red fox character sheet.', 'environments': [{'id': 'E1', 'sheet_prompt': 'A misty pine forest clearing at dawn.'},
                                                                                     {'id': 'E2', 'sheet_prompt': 'A rocky river bank at noon.'}],
            'shots': [sh(1, 'E1', 'WS', 'eye'), sh(2, 'E1', 'MCU', 'eye'), sh(3, 'E1', 'CU', 'eye'), sh(4, 'E1', 'MS', 'low'), sh(5, 'E1', 'FS', 'low'),
                      sh(6, 'E2', 'MS', 'eye'), sh(7, 'E1', 'MS', 'dutch'), sh(8, 'E2', 'MS', 'bird'), sh(9, '', 'MS', 'eye'), sh(10, '', 'CU', 'eye')]}


# ---- the plan
res = sb(); LG.direct_storyboard(res)
by = {str(x['n']).zfill(2): x for x in res['shots']}
plan = res.get('bg_plan') or {}
ok('01' in plan and set(plan['01']) >= {'02', '03'}, 'forest, eye level: the wide shot 01 is the master of 02 / 03 (%s)' % plan)
ok(by['07'].get('bg_from') == '01' and by['07']['bg_crop']['rot'] and by['07']['bg_crop']['z'] >= 1.3, 'dutch = eye level tilted: cut from 01 with a tilt + a little zoom')
lowm = [m for m, s in plan.items() if by[m]['dir']['angle'] == 'low']
ok(lowm and by[lowm[0]].get('bg_master') and all(by[x]['dir']['angle'] == 'low' for x in plan[lowm[0]]), 'low angle in the forest: its own plate, shared by the other low shot')
ok(not by['04'].get('bg_from') == '01' and not by['05'].get('bg_from') == '01', 'a low angle is never cut from the eye-level plate')
ok(not by['08'].get('bg_from') and not by['08'].get('bg_master'), "bird's-eye alone in its place: its own plate, nothing shared")
ok(not by['06'].get('bg_from') and not by['06'].get('bg_master'), 'one shot in the river place: its own plate')
ok(not by['09'].get('bg_from') and not by['10'].get('bg_from'), 'no known environment: nothing is shared (could be two places)')
c2, c3 = by['02']['bg_crop'], by['03']['bg_crop']
ok(1 < c2['z'] < c3['z'] <= D.SHARE_ZMAX and c3['blur'] > c2['blur'] > 0, 'closer lens = more zoom + more blur (MCU %s, CU %s)' % (c2, c3))
ok('deep focus: everything sharp' in by['01']['bg_image_prompt'] and 'reused' in by['01']['bg_image_prompt'], 'the master prompt asks for deep focus (it will be cropped)')
ok('EMPTY' in by['02']['bg_image_prompt'], 'a sharer keeps its own prompt (fallback when the master fails)')
again = json.loads(json.dumps(res)); LG.direct_storyboard(again)
ok(again.get('bg_plan') == plan and again['shots'][1].get('bg_crop') == by['02']['bg_crop'], 'idempotent (a second pass decides the same)')
off = sb(); off['bg_share'] = False; LG.direct_storyboard(off)
ok(not any(x.get('bg_from') for x in off['shots']) and not off.get('bg_plan'), 'switched off -> every shot its own plate (old behaviour)')

# ---- the pixels
TMP = tempfile.mkdtemp(prefix='tbgs_')
W, H = 900, 1600
im = Image.new('RGB', (W, H), (40, 90, 50)); dr = ImageDraw.Draw(im)
for k in range(0, W, 30):
    dr.line([(k, 0), (k, H)], fill=(200, 220, 120), width=3)
dr.rectangle([W // 2 - 40, H // 2 - 40, W // 2 + 40, H // 2 + 40], fill=(255, 0, 0))
m = os.path.join(TMP, 'master.png'); im.save(m)
o = plates.cut(m, os.path.join(TMP, 'cu.png'), c3)
a = Image.open(o)
ok(a.size == (W, H), 'the cut keeps the master size (a 4K master gives a 4K shot): %s' % (a.size,))
sharp = np.abs(np.diff(np.asarray(im.convert('L'), float), axis=1)).mean(); soft = np.abs(np.diff(np.asarray(a.convert('L'), float), axis=1)).mean()
ok(soft < sharp * 0.6, 'close-up cut is softened like a long lens (%.1f -> %.1f)' % (sharp, soft))
red = (np.asarray(a)[:, :, 0] > 180) & (np.asarray(a)[:, :, 1] < 80)
ok(red.mean() > (80 * 80) / (W * H) * 2, 'zoomed in: the centre object is bigger (%.3f)' % red.mean())
t = plates.cut(m, os.path.join(TMP, 'dutch.png'), by['07']['bg_crop'])
ok(np.asarray(Image.open(t))[:8, :8].mean() > 10, 'dutch tilt: no empty (black) corner')
plates.cut(m, os.path.join(TMP, 'small.jpg'), c2, size=(450, 800))
ok(Image.open(os.path.join(TMP, 'small.jpg')).size == (450, 800), 'an explicit output size is honoured')

# ---- the robot: prompts -> job -> cut, never sent
import engine as E
pr = E.sb_prompts(res)
p2 = next(p for p in pr if p['label'] == '02')
ok(p2.get('bg_from') == '01' and p2.get('crop') == c2 and p2.get('char'), 'robot list: 02 carries bg_from=01 + its crop (and its own character)')
ok(not next(p for p in pr if p['label'] == '01').get('bg_from'), 'the master is a normal generation')
J = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok("it.bg_from=String(x.bg_from);it.crop=x.bg_crop" in J and "ck('fb_share',true)" in J and 'id="fb_share"' in J, 'the page twin (fbPrompts) does the same + a switch «🖼️ یک پس‌زمینه برای هر محیط»')


class NoThread:
    def __init__(self, *a, **k):
        pass

    def start(self):
        pass

    def is_alive(self):
        return False


cfg = {'flow_green': 'off', 'loop_cap': 0, 'up_on': False, 'img_budget': 40}   # this test is about the shared plate, not the picture budget
fb = FB.FlowBot(cfg, os.path.join(TMP, 'fbdata'), lambda: os.path.join(TMP, 'lib'), log=lambda *a: None)
os.makedirs(os.path.join(TMP, 'fbdata'), exist_ok=True)
orig = FB.threading.Thread; FB.threading.Thread = NoThread
try:
    job = fb.start('t', [dict(p) for p in pr], reuse=False, source_id=5)
finally:
    FB.threading.Thread = orig
J2 = {it['label']: it for it in job['items']}
ok(J2['02'].get('bg_from') == '01' and J2['02'].get('crop'), 'the job keeps the plan')
for it in job['items']:
    if it['kind'] == 'ref':
        it.update(status='done', files=['r.png'])
seen = []
for _ in range(30):
    x = fb._next(job, 0)
    if not isinstance(x, dict):
        break
    seen.append(x['label'])
    if x['label'] == '01':
        break
    x.update(status='done', files=['x.png'])
ok('01' in seen and not any(J2[s].get('bg_from') for s in seen), 'sharers are never handed to an engine (%s)' % seen)
more = []
for _ in range(30):
    x = fb._next(job, 0)
    if not isinstance(x, dict):
        break
    more.append(x['label']); x.update(status='done', files=['x.png']) if x['kind'] != 'shot' or x['label'] != lowm[0] else x.update(status='typing')
ok(J2['02']['status'] == 'queued' and not any(J2[s].get('bg_from') for s in more) and fb._next(job, 0) == 'wait',
   'while the master is being made the sharers wait (the rest goes on: %s)' % more)
shutil = __import__('shutil'); shutil.copyfile(m, os.path.join(job['out'], 'shot_01a.png'))
J2['01'].update(status='done', files=['shot_01a.png'])
nx = fb._next(job, 0)
ok(J2['02']['status'] == 'done' and J2['02'].get('shared_from') == '01' and J2['02']['engine'] == 'shared'
   and os.path.isfile(os.path.join(job['out'], J2['02']['files'][0])), 'master done -> 02 / 03 / 07 are cut from it at once (no generation)')
ok(all(J2[s]['status'] == 'done' for s in plan['01']), 'every sharer of 01 is done')
# a failed master -> its sharers are generated after all
lm = lowm[0]; ls = plan[lm][0]
J2[lm].update(status='error', err='x')
fb._derive_shared(job)
ok(not J2[ls].get('bg_from') and J2[ls]['status'] == 'queued', 'failed master -> the sharer is made on its own')
# export: cut again from the big master the user picked
for it in job['items']:
    if it['kind'] == 'green' and it['label'] != 'G02':
        it.update(status='error', files=[])
    if it['kind'] == 'green' and it['label'] == 'G02':
        g = Image.new('RGB', (300, 600), (0, 177, 64)); ImageDraw.Draw(g).ellipse([80, 100, 220, 500], fill=(200, 80, 30)); g.save(os.path.join(job['out'], 'green_gen_02a.png'))
        it.update(status='done', files=['green_gen_02a.png'])
big = Image.new('RGB', (1800, 3200), (10, 10, 200)); big.save(os.path.join(job['out'], 'shot_01b.png'))
J2['01']['files'] = ['shot_01a.png', 'shot_01b.png']; J2['01']['pick'] = 'shot_01b.png'
dest = os.path.join(TMP, 'exp'); os.makedirs(dest, exist_ok=True)
said = []
r = fb._export_sep(job, dest, {}, said.append)
bg2 = os.path.join(dest, 'backgrounds', 'shot_02.png')
ok(os.path.isfile(bg2) and Image.open(bg2).size == (1800, 3200) and np.asarray(Image.open(bg2))[..., 2].mean() > 150,
   'export: 02 cut again from the picked big master (1800x3200, blue) %s' % ((Image.open(bg2).size,) if os.path.isfile(bg2) else ''))
ok(any('پس‌زمینه‌ی مشترک' in x for x in said), 'export says which plate it was cut from')
F = open(os.path.join(HERE, 'core', 'flowbot.py'), encoding='utf-8').read(); G = open(os.path.join(HERE, 'core', 'gapimg.py'), encoding='utf-8').read()
ok("or it.get('shared_from'):" in F, 'the upscaler skips sharers (they are cut from the upscaled master)')
ok("self._derive_shared(job)" in G and "bool(x.get('bg_from'))" in G, 'GapGPT engine: sharers last, cut instead of sent')
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
