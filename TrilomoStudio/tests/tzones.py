"""1.5.10 a quiet living background: only foliage / water / sky / dust / fire move, and only a little.
  - zones found once per place (Gemini polygons, else a colour guess), your brush edit always wins
  - a shot cut from a shared master uses the master's zones, cut the same way
  - the loop is seamless, the rest of the plate does not move, the motion is small
  - live: the shot's plate_from is 'zones' and its rig plate is that loop (the native render AND After Effects use it)
Run: python3 tests/tzones.py"""
import os, sys, json, types, tempfile, subprocess, base64, io
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(HERE, 'core'), HERE]
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import zones as Z, rig as R, plates
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m, flush=True)
    if not c:
        fails.append(m)


TMP = tempfile.mkdtemp(prefix='tzones_')
W, H = 360, 640


def scene():
    rs = np.random.RandomState(3)
    a = np.zeros((H, W, 3), np.uint8)
    a[:250] = (150, 190, 235)                                    # sky
    a[250:450] = (120, 110, 100)                                 # rocks / ground (must stay still)
    a[450:] = (40, 110, 170)                                     # water
    a[450:] = np.clip(a[450:].astype(int) + rs.randint(-18, 18, (H - 450, W, 1)), 0, 255)
    im = Image.fromarray(a); d = ImageDraw.Draw(im)
    for _ in range(500):                                         # a leafy bush (textured green)
        x, y = rs.randint(20, 160), rs.randint(180, 330)
        d.ellipse([x, y, x + 9, y + 6], fill=(int(rs.randint(30, 80)), int(rs.randint(120, 190)), int(rs.randint(30, 70))))
    for _ in range(60):
        x, y = rs.randint(0, W), rs.randint(260, 440)
        d.rectangle([x, y, x + 6, y + 6], fill=(90, 85, 80))     # rock texture
    return im


src = os.path.join(TMP, 'plate.png'); scene().save(src)
lab = Z.auto_mask(np.asarray(scene()))
s = Z.summary(lab)
ok(s.get('foliage', 0) > 0.02 and s.get('sky', 0) > 0.2, 'colour guess finds the bush and the sky (%s)' % s)
ok((lab[300:440, 200:] == 0).mean() > 0.95, 'rocks / ground are not marked (they never move)')
fake = {'zones': [{'kind': 'sky', 'poly': [[0, 0], [1000, 0], [1000, 380], [0, 380]]}, {'kind': 'water', 'poly': [[0, 710], [1000, 710], [1000, 1000], [0, 1000]]},
                  {'kind': 'foliage', 'poly': [[40, 280], [460, 280], [460, 520], [40, 520]]}, {'kind': 'rock', 'poly': [[0, 0], [10, 0], [10, 10]]}]}
asked = []
lab2, how = Z.detect(src, lambda p, b: asked.append((p, b)) or json.dumps(fake), print)
s2 = Z.summary(lab2)
ok(how == 'gemini' and asked and 'JSON' in asked[0][0] and len(asked[0][1]) > 100, 'Gemini asked once with the picture')
ok(s2.get('water', 0) > 0.25 and s2.get('sky', 0) > 0.3 and s2.get('foliage', 0) > 0.01 and 'rock' not in s2, 'its polygons -> zones (unknown kinds ignored) %s' % s2)
lab3, how3 = Z.detect(src, lambda p, b: (_ for _ in ()).throw(RuntimeError('no net')), lambda *a: None)
ok(how3 == 'auto' and lab3.any(), 'Gemini fails -> colour guess')
rgba = Z.to_rgba(lab2)
ok((Z.from_rgba(rgba) == lab2).all(), 'brush overlay <-> labels round trip')
cut = Z.cut(lab2, {'z': 2.0, 'cx': 0.5, 'cy': 0.75, 'blur': 0.7, 'rot': 0}, (W, H))
ok(Z.summary(cut).get('water', 0) > 0.5, 'a zoomed shot of the lower half: mostly water, as cut from the master')

# the loop
out = os.path.join(TMP, 'loop.mp4')
Z.animate(src, lab2, out, W=W, H=H, fps=10, secs=2.0, strength=1.0, seed=2)


def frames(p):
    r = subprocess.run([R.ffmpeg(), '-loglevel', 'error', '-i', p, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W, 3).astype(np.float32)


F = frames(out)
ok(len(F) == 20, '2 s at 10 fps = 20 frames (%d)' % len(F))
base = np.asarray(scene()).astype(np.float32)
rock = (slice(300, 440), slice(200, W))
d_rock = np.abs(F[:, rock[0], rock[1]] - base[rock]).mean()
ok(d_rock < 3.0, 'rocks / ground stay still (mean diff %.2f, codec noise only)' % d_rock)
d_wat = np.abs(F[:, 470:, :] - F[0, 470:, :]).mean()
d_fol = np.abs(F[:, 190:320, 30:150] - F[0, 190:320, 30:150]).mean()
ok(d_wat > 0.8 and d_fol > 0.8, 'water and leaves do move (%.2f / %.2f)' % (d_wat, d_fol))
ok(d_wat < 12 and d_fol < 14, '... but only a little («نه زیاد»)')
seam = np.abs(F[-1] - F[0]).mean(); step = np.mean([np.abs(F[i + 1] - F[i]).mean() for i in range(len(F) - 1)])
ok(seam < step * 2.0 + 0.5, 'seamless: last -> first is like any other step (%.2f vs %.2f)' % (seam, step))

# live: master + a shot cut from it
import live as LV, photoshop as PSm
P = os.path.join(TMP, 'proj'); os.makedirs(os.path.join(P, '04_storyboard', 'shots'))
flow = os.path.join(TMP, 'flow'); os.makedirs(flow)
scene().save(os.path.join(flow, 'shot_01a.png'))
plates.cut(os.path.join(flow, 'shot_01a.png'), os.path.join(flow, 'shot_02a.png'), {'z': 1.6, 'cx': 0.5, 'cy': 0.6, 'blur': 0.45, 'rot': 0})
g = Image.new('RGB', (270, 540), (0, 177, 64)); ImageDraw.Draw(g).ellipse([60, 80, 210, 500], fill=(200, 80, 30))
g.save(os.path.join(flow, 'green_gen_01a.png')); g.save(os.path.join(flow, 'green_gen_02a.png'))
dd = lambda dist: {'view': 'front', 'dist': dist, 'angle': 'eye', 'emotion': 'happy', 'intensity': 0.6, 'gaze': 'camera', 'pos': 'center'}
res = {'environments': [{'id': 'E1', 'sheet_prompt': 'a lake'}], 'shots': [
    {'n': 1, 'env': 'E1', 'uses_character': True, 'separate': 2, 'image_prompt': 'x', 'dir': dd('FS'), 'bg_master': 1},
    {'n': 2, 'env': 'E1', 'uses_character': True, 'separate': 2, 'image_prompt': 'x', 'dir': dd('MCU'), 'bg_from': '01'}]}
crop2 = {'z': 1.6, 'cx': 0.5, 'cy': 0.6, 'blur': 0.45, 'rot': 0}
files = [{'label': 'G01', 'rel': os.path.join(flow, 'green_gen_01a.png'), 'kind': 'green'}, {'label': 'G02', 'rel': os.path.join(flow, 'green_gen_02a.png'), 'kind': 'green'},
         {'label': '01', 'rel': os.path.join(flow, 'shot_01a.png'), 'kind': 'shot'},
         {'label': '02', 'rel': os.path.join(flow, 'shot_02a.png'), 'kind': 'shot', 'shared_from': '01', 'crop': crop2}]
PSfake = types.SimpleNamespace(_sources=lambda pid: ({}, P, '', {'shot_01': {'path': os.path.join(flow, 'shot_01a.png')}, 'shot_02': {'path': os.path.join(flow, 'shot_02a.png')}}), paths=PSm.paths, _key=PSm._key, X={})
PJfake = types.SimpleNamespace(mv_data=lambda: None, note=lambda *a: None, _flow_files=lambda sid, refs=False, extra=False: files)
CUTfake = types.SimpleNamespace(ctx_of=lambda pid: {'p': P, 'sid': 5, 'res': res, 'board': res['shots'], 'fmt': 'short', 'title': 't'}, load=lambda pid: ({'shots': []}, None))
CFG = {'live_ml': False, 'live_puppet': False, 'live_rig': False, 'live_zones': True, 'live_zones_ai': True}
calls = []
AIfake = types.SimpleNamespace(ask=lambda prompt, *a, **k: calls.append(prompt) or (fake if 'moving' in prompt or 'move a little' in prompt else {}), has_ai=lambda: True)
LV.init(PJ=PJfake, PS=PSfake, CUT=CUTfake, cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), log=lambda *a: None,
        http_json=lambda *a, **k: {}, mv_port=lambda: 1, AI=AIfake)
pl = LV.plan('x')
s2_ = pl['shots'][1]
ok(s2_['bg_from'] == '01' and s2_['bg_crop'] == crop2 and s2_['bg_master'].endswith('shot_01a.png'), 'plan: shot 02 knows it is cut from 01 (and how)')
LV.X['cfg']()['live_zone_strength'] = 1.0
r = LV.build('x', job={})
rs = {x['key']: x for x in r['shots']}
ok(all(rs[k]['ok'] for k in rs), 'both shots built %s' % [(k, rs[k].get('why')) for k in rs])
zc = [c for c in calls if 'move a little' in c]
ok(len(zc) == 1, 'Gemini asked for the zones ONCE for the place (master + its cut share them): %d' % len(zc))
rg1 = json.load(open(LV.rig_json(P, 'shot_01'))); rg2 = json.load(open(LV.rig_json(P, 'shot_02')))
ok(rg1['plate_from'] == 'zones' and rg1['plate'].endswith('shot_01_bg.mp4') and os.path.isfile(rg1['plate']), 'shot 01: the rig plate is its quiet living loop (native render + AE use it)')
ok(rg2['plate_from'] == 'zones' and os.path.isfile(rg2['plate']), 'shot 02 (cut from 01): its own living loop with the master\'s zones cut the same way')
mz = LV.Z if hasattr(LV, 'Z') else Z
lab_m = Z.load(os.path.join(LV.zones_dir(P), 'shot_01.png'))
ok(lab_m is not None and Z.summary(lab_m).get('water', 0) > 0.25, 'zones saved once, under the master (shot_01)')
st = LV.state('x')
z2 = next(x for x in st['shots'] if x['key'] == 'shot_02')['zones']
ok(z2['key'] == 'shot_01' and z2['by'] == 'gemini' and z2['shared_from'] == '01' and z2['sum'].get('water'), 'state: shot 02 points to the place\'s zones (editor)')
# brush: paint everything as foliage-free, only the sky moves
paint = np.zeros((H, W, 4), np.uint8); paint[:200, :, :3] = Z.COLORS[3]; paint[:200, :, 3] = 140
bb = io.BytesIO(); Image.fromarray(paint).save(bb, 'PNG')
ra = LV.act('x', {'act': 'zones_save', 'key': 'shot_02', 'png': 'data:image/png;base64,' + base64.b64encode(bb.getvalue()).decode()})
ok(ra['ok'] and ra['key'] == 'shot_01' and set(ra['shots']) == {'shot_01', 'shot_02'} and list(ra['sum']) == ['sky'], 'brush edit saved for the whole place (%s)' % ra)
calls.clear()
r2 = LV.build('x', job={})
ok(not [c for c in calls if 'move a little' in c], 'your brush edit is kept: Gemini is not asked again')
m2 = json.load(open(LV.living_path(P, 'shot_01') + '.json'))
ok(m2['zones'] == Z.summary(Z.load(os.path.join(LV.zones_dir(P), 'shot_01.png'))) and list(m2['zones']) == ['sky'], 'the living loop was rebuilt from your zones')
rc = LV.act('x', {'act': 'zones_clear', 'key': 'shot_01'})
LV.build('x', job={})
rg1b = json.load(open(LV.rig_json(P, 'shot_01')))
ok(rc['ok'] and rg1b['plate_from'] == 'background', 'no zones at all -> the still plate (nothing moves)')
rai = LV.act('x', {'act': 'zones_ai', 'key': 'shot_01'})
ok(rai['ok'] and rai['by'] == 'gemini' and rai['sum'].get('water'), '«🤖 دوباره با Gemini» finds them again')
CFG['live_zones'] = False
LV.build('x', job={})
ok(json.load(open(LV.rig_json(P, 'shot_01')))['plate_from'] == 'background', 'switched off -> the old behaviour (still plate)')
J = open(os.path.join(HERE, 'web', 'live.js'), encoding='utf-8').read(); P6 = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok('zeOpen' in J and "'zones_save'" in P6 and 'data-lv="zones"' in J and "lvSw('live_zones'" in J, 'page: «🌿 ناحیه‌های متحرک» brush editor + switches')
A = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_ae.jsx'), encoding='utf-8').read()
ok("loopOut('cycle')" in A and 'R.plate' in A, 'After Effects: the rig plate (this loop) is looped under the shot')
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
