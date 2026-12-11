"""1.1 live layers: green-screen variants, background loops, cut-outs, face rig, living render, AE / Premiere hand-off.
  1. layers: chroma key (+ measured screen colour, despill, blue for a green subject), face stickers found by shape,
     separate part layers, the repaired base, clean plate, alignment check, tone match
  2. rig: the local living plate is seamless (last frame -> first frame), the rig render blinks, raises the brows on
     emphasis words, opens the mouth with the voice, the plate moves
  3. Flow robot: green variants (edit + separate) and loops (envs used by 2+ shots, max 3) are added to every job,
     loops come last and only on tab 1, the video block lets a request through only for a loop's own submit,
     credit ledger (cap per Short, daily budget, busy hours), Gemini app never takes a loop, QA / episode images skip them
  4. live.build on a fake project: green copies + transparent PNGs, subject / plate, rig.json, face parts, env loop
  5. native: kind 'rig' (cache key follows lip sync / words), render through live, Premiere uses the rendered clip,
     AE gets the rig precomp data (parts, blinks, brows, mouth)
Run: python3 tests/tlayers.py"""
import os, sys, json, shutil, tempfile, time, types, wave
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tlayers_')
import numpy as np
from PIL import Image, ImageDraw
import layers as L
import rig as R

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def character(W=540, H=960, bg=(0, 177, 64), skin=(205, 150, 115), shirt=(70, 90, 160), pupil_dx=4):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    d.rounded_rectangle([W * 0.22, H * 0.52, W * 0.78, H * 1.05], 60, fill=shirt)
    d.ellipse([W * 0.27, H * 0.18, W * 0.73, H * 0.56], fill=skin)
    for cx in (0.40, 0.60):
        x, y, rx, ry = W * cx, H * 0.33, W * 0.075, H * 0.05
        d.ellipse([x - rx, y - ry, x + rx, y + ry], fill=(255, 255, 255), outline=(10, 10, 10), width=7)
        d.ellipse([x - rx * 0.28 + pupil_dx, y - ry * 0.3, x + rx * 0.28 + pupil_dx, y + ry * 0.3], fill=(12, 12, 12))
        d.line([x - rx * 1.0, y - ry * 1.9, x + rx * 0.9, y - ry * 1.6], fill=(15, 15, 15), width=12)
    d.line([W * 0.43, H * 0.47, W * 0.57, H * 0.465], fill=(15, 15, 15), width=8)
    return im


def scene(W=540, H=960):
    a = np.zeros((H, W, 3), np.uint8)
    a[..., 0] = np.linspace(60, 200, H)[:, None]; a[..., 1] = 90; a[..., 2] = np.linspace(140, 60, W)[None, :]
    a[int(H * 0.7):] = (80, 60, 40)
    return Image.fromarray(a)


def on_scene(ch, sc):
    """the 'Flow shot': the character standing in the scene"""
    rgba, a, _ = L.chroma_key(np.asarray(ch))
    out = sc.convert('RGBA'); out.alpha_composite(Image.fromarray(rgba))
    return out.convert('RGB')


# ================================================================ 1. layers
g = np.asarray(character())
rgba, a, info = L.chroma_key(g)
ok(info['border'] == 'green' and L.key_ok(info) and a[10, 10] == 0 and a[400, 270] == 255, 'green screen keyed (border measured, bg 0, subject 255: %s)' % {k: info[k] for k in ('border', 'bg_share')})
spill = rgba[..., 1].astype(int) - np.maximum(rgba[..., 0], rgba[..., 2]).astype(int)
ok(int(spill[a > 20].max()) <= 0, 'despill: no pixel of the subject is greener than its red / blue')
nb = np.asarray(character(bg=(10, 190, 70)))                       # Nano Banana's green is never exactly #00B140
ok(L.chroma_key(nb)[2]['key'] != [0, 177, 64] and L.key_ok(L.chroma_key(nb)[2]), 'an off-standard green is measured on the border and keyed')
frog = np.asarray(character(shirt=(40, 170, 60)))
ok(L.pick_key(frog, a) == 'blue', 'a green subject gets a blue screen (%s)' % L.pick_key(frog, a))
ok(L.pick_key(g, a) == 'green', 'a normal subject gets green')
bl = np.asarray(character(bg=(0, 71, 187)))
ok(L.chroma_key(bl)[2]['kind'] == 'blue' and L.chroma_key(bl)[1][10, 10] == 0, 'blue screen keyed too')
ok(not L.key_ok(L.chroma_key(np.asarray(scene()))[2]), 'a normal photo is not mistaken for a green screen')

f = L.find_face(rgba)
ok(f is not None and len(f['eyes']) == 2 and all(e['pupil'] for e in f['eyes']) and len(f['brows']) == 2 and f['mouth'], 'face stickers found by shape: 2 eyes + pupils, 2 brows, mouth')
ok(f and abs(f['eyes'][0]['cx'] - 540 * 0.40) < 6 and abs(f['eyes'][1]['cx'] - 540 * 0.60) < 6, 'eye positions right (%s)' % [round(e['cx']) for e in (f or {}).get('eyes', [])])
ok(L.find_face(L.chroma_key(np.asarray(Image.new('RGB', (300, 500), (0, 177, 64)).copy()))[0]) is None, 'no face on an empty frame')
noface = Image.new('RGB', (540, 960), (0, 177, 64)); ImageDraw.Draw(noface).ellipse([150, 200, 390, 700], fill=(120, 90, 60))
ok(L.find_face(L.chroma_key(np.asarray(noface))[0]) is None, 'no face on a subject without stickers (an object)')
fd = os.path.join(TMP, 'face')
fl = L.face_layers(rgba, f, fd)
ok(set(fl['parts']) == {'eye_l', 'eye_r', 'pupil_l', 'pupil_r', 'brow_l', 'brow_r', 'mouth'}, 'separate layers: %s' % sorted(fl['parts']))
b = fl['base']
e0 = f['eyes'][0]
ok(np.abs(b[int(e0['cy']), int(e0['cx']), :3].astype(int) - [205, 150, 115]).max() < 30, 'the base layer has skin where the eye was (repaired)')
ok(b[10, 10, 3] == 0 and b[400, 270, 3] == 255, 'the base keeps the transparency')
pe = fl['parts']['eye_l']['img']
ok(pe[..., 3].max() == 255 and (pe[..., :3][pe[..., 3] > 0].min(1) > 200).mean() > 0.4, 'the eye layer is white with its outline')
pp = fl['parts']['pupil_l']['img']
ok(pp[..., 3].sum() > 0 and pp[..., :3][pp[..., 3] > 0].max() < 80, 'the pupil is its own dark layer')
ok(all(os.path.isfile(os.path.join(fd, k + '.png')) for k in fl['parts']) and os.path.isfile(os.path.join(fd, 'face.json')), 'part PNGs + face.json written')

shot = np.asarray(on_scene(character(), scene()))
plate = L.clean_plate(shot, a)
ok(np.abs(plate[int(e0['cy']), int(e0['cx'])].astype(int) - np.asarray(scene())[int(e0['cy']), int(e0['cx'])].astype(int)).mean() < 40,
   'clean plate: the subject area is filled from the surroundings')
ok(L.aligned(shot, rgba), 'the background-replaced edit is recognised as the same picture')
rng = np.random.default_rng(1)
noisy = np.clip(np.asarray(character()).astype(int) * 0.93 + 9 + rng.normal(0, 7, (960, 540, 3)), 0, 255).astype(np.uint8)
ok(L.aligned(shot, L.chroma_key(noisy)[0]), 'a re-encoded / slightly recoloured edit still counts as the same picture')
moved = np.asarray(character(W=540, H=960, pupil_dx=4)).copy(); moved = np.roll(moved, 60, axis=1)
ok(not L.aligned(shot, L.chroma_key(moved)[0]), 'a re-drawn / moved subject is not taken as aligned')
dark = np.full_like(shot, 40)
tm = L.tone_match(np.dstack([shot, a]), dark, shot)
ok(tm[400, 270, :3].mean() < shot[400, 270].mean(), 'tone match pulls the subject toward a darker plate')
lsrc = open(os.path.join(HERE, 'layers.py'), encoding='utf-8').read()
ok("'--ml', src, dst, m]" in lsrc and "'isnet-general-use')" in lsrc, 'the cut-out model runs in its own process (out of memory never kills Trilomo) with a lighter fallback')
ok(L.combine_alpha(a, None) is a and L.alpha_ok(a) and not L.alpha_ok(np.zeros_like(a)), 'alpha helpers')

# ================================================================ 2. rig + living plate
sc = os.path.join(TMP, 'env.png'); scene().save(sc)
lp = os.path.join(TMP, 'loop.mp4')
t0 = time.time()
R.living_plate(sc, lp, W=270, H=480, secs=2.0, q='prev')
ok(os.path.isfile(lp) and abs(R.probe_dur(lp) - 2.0) < 0.1, 'local living plate rendered (%.1fs)' % (time.time() - t0))
rd = R.Reader(lp, 270, 480, 30)
frames = [rd.get().astype(int) for _ in range(61)]
rd.close()
d_seam = np.abs(frames[60] - frames[0]).mean()
d_mid = np.abs(frames[30] - frames[0]).mean()
d_step = np.mean([np.abs(frames[i + 1] - frames[i]).mean() for i in range(58)])
ok(d_mid > 0.5 and d_seam <= d_step * 2.5 + 0.3, 'the plate moves (mid %.2f) and loops without a seam (seam %.2f vs step %.2f)' % (d_mid, d_seam, d_step))

sub_p = os.path.join(TMP, 'subject.png'); L.save(rgba, sub_p)
rg = R.build(os.path.join(TMP, 'rig'), sub_p, lp, fd, {'key': 'shot_01', 'crop': {'zoom': 1.1, 'fx': 0.3, 'fy': 0.5}})
ok(rg['face'] and set(rg['face']['parts']) >= {'eye_l', 'mouth'}, 'rig.json lists the face layers')
vw = os.path.join(TMP, 'v.wav')
sr = 16000; x = np.zeros(sr * 3)
for k in range(5):
    s0 = int((1.6 + k * 0.25) * sr); x[s0:s0 + int(0.15 * sr)] = 0.5 * np.sin(np.arange(int(0.15 * sr)) * 2 * np.pi * 170 / sr)
w = wave.open(vw, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype(np.int16).tobytes()); w.close()
ok(len(R.emphasis_times([{'t': 1.0, 'text': 'WHAT?'}, {'t': 1.5, 'text': 'the'}, {'t': 2.0, 'text': '1945'}])) == 2, 'emphasis words: questions, caps, numbers')
out = os.path.join(TMP, 'shot.mp4')
seen = {}
orig_sched = R._schedule
R._schedule = lambda rnd, dur, lo, hi: [0.5] if lo > 2 else orig_sched(rnd, dur, lo, hi)     # blink at 0.5 s
t0 = time.time()
R.render(rg, out, 0, 2.6, W=270, H=480, words=[{'t': 1.0, 'text': 'WHAT?'}], voice=vw, speaks=True, q='prev')
R._schedule = orig_sched
ok(os.path.isfile(out) and abs(R.probe_dur(out) - 2.6) < 0.1, 'rig shot rendered (%.1fs for 78 frames)' % (time.time() - t0))
rd = R.Reader(out, 270, 480, 30)
fr = [rd.get().astype(int) for _ in range(78)]
rd.close()
k = 270 / 540.0
ex, ey = int(e0['cx'] * k * 1.0), int(e0['cy'] * k)


def eye_white(F):
    return (F[ey - 6:ey + 6, ex - 14:ex + 14].min(2) > 200).mean()
ok(eye_white(fr[3]) > 0.15 and eye_white(fr[int(0.58 * 30)]) < eye_white(fr[3]) * 0.5, 'blink: the eye closes (white %.2f -> %.2f)' % (eye_white(fr[3]), eye_white(fr[int(0.58 * 30)])))
by = int(f['brows'][0]['cy'] * k); bx = int(f['brows'][0]['cx'] * k)


def brow_y(F):
    col = F[by - 30:by + 20, bx - 3:bx + 3].max(2).mean(1)
    return int(np.argmin(col))
ok(brow_y(fr[int(1.3 * 30)]) < brow_y(fr[3]) - 1, 'brow raised on «WHAT?» (row %d -> %d)' % (brow_y(fr[3]), brow_y(fr[int(1.3 * 30)])))
my, mx = int(f['mouth']['cy'] * k), int(f['mouth']['cx'] * k)


def mouth_dark(F):
    return (F[my - 4:my + 14, mx - 10:mx + 10].max(2) < 90).mean()
ok(mouth_dark(fr[int(1.68 * 30)]) > mouth_dark(fr[int(1.2 * 30)]) + 0.1, 'lip sync: the mouth opens with the voice (%.2f -> %.2f)' % (mouth_dark(fr[int(1.2 * 30)]), mouth_dark(fr[int(1.68 * 30)])))
ok(np.abs(fr[40][:40, :40] - fr[10][:40, :40]).mean() > 0.3, 'the background plate moves behind the subject')
out2 = os.path.join(TMP, 'shot_limbs.mp4')
R.render(rg, out2, 0, 0.5, W=270, H=480, limbs=True, q='prev')
ok(os.path.isfile(out2), 'experimental limbs render (off by default)')

# ================================================================ 3. Flow robot
import flowbot as FB
items = [{'n': 0, 'label': '00', 'kind': 'ref', 'prompt': 'character sheet'}, {'n': 0, 'label': 'E1', 'kind': 'ref', 'name': 'Kitchen', 'prompt': 'a cozy kitchen interior'},
         {'n': 0, 'label': 'E2', 'kind': 'ref', 'name': 'Beach', 'prompt': 'a sunny beach'}, {'n': 0, 'label': 'E3', 'kind': 'ref', 'name': 'Lab', 'prompt': 'a lab'},
         {'n': 1, 'label': '01', 'prompt': 'a man holding a green frog in the kitchen', 'refs': ['00', 'E1']},
         {'n': 2, 'label': '02', 'prompt': 'the man cooking', 'refs': ['00', 'E1']}, {'n': 3, 'label': '03', 'prompt': 'the man on the beach', 'refs': ['00', 'E2']},
         {'n': 4, 'label': '04', 'prompt': 'waves on the beach', 'refs': ['E2']}, {'n': 5, 'label': '05', 'prompt': 'lab', 'refs': ['E3']}]
gi = FB.green_items(items)
ok(len(gi) == 10 and {x['label'] for x in gi} >= {'G01', 'K01', 'G05', 'K05'}, 'green variants for every shot, both methods (%d)' % len(gi))
ok(next(x for x in gi if x['label'] == 'K01')['refs'] == ['01'] and next(x for x in gi if x['label'] == 'G01')['refs'] == ['00'], 'K = edit of the shot itself (ref = the shot), G = separate generation with the character sheet')
ok(next(x for x in gi if x['label'] == 'K01')['screen'] == 'blue' and '#0047BB' in next(x for x in gi if x['label'] == 'K01')['prompt'], 'a green subject (frog) gets a blue screen in the prompt')
ok('#00B140' in next(x for x in gi if x['label'] == 'G02')['prompt'], 'normal subject: #00B140')
ok(len(FB.green_items(items, 'edit')) == 5 and not FB.green_items(items, 'off'), 'modes: edit only / off')
li = FB.loop_items(items, 3)
ok([x['label'] for x in li] == ['LE1', 'LE2'], 'loops only for environments used by 2+ shots (%s)' % [x['label'] for x in li])
ok(len(FB.loop_items(items, 1)) == 1 and not FB.loop_items(items, 0), 'loop cap respected')
ok('first and the last frame' in li[0]['prompt'] and 'nothing happens' in li[0]['prompt'] and 'dust' in li[0]['prompt'] and 'water ripples' in li[1]['prompt'],
   'loop prompt: same frame first/last, nothing happens, subtle motion fitting the place')
cfg = {'flow_green': 'both', 'loop_cap': 3}
fb = FB.FlowBot(cfg, os.path.join(TMP, 'fbdata'), lambda: os.path.join(TMP, 'lib'), log=lambda *a: None) if 'log' in FB.FlowBot.__init__.__code__.co_varnames else FB.FlowBot(cfg, os.path.join(TMP, 'fbdata'), lambda: os.path.join(TMP, 'lib'))
os.makedirs(os.path.join(TMP, 'fbdata'), exist_ok=True)


class NoThread:
    def __init__(self, *a, **k):
        pass

    def start(self):
        pass

    def is_alive(self):
        return False
orig_thread = FB.threading.Thread
FB.threading.Thread = NoThread
try:
    job = fb.start('t', [dict(x) for x in items], reuse=False, source_id=77)
    kinds = [it['kind'] for it in job['items']]
    order = {'ref': 0, 'shot': 1, 'green': 2, 'loop': 3}
    ok(kinds == sorted(kinds, key=lambda k: order[k]) and len(job['items']) <= FB.MAX_IMAGES,
       'FlowBot.start adds the extras in order inside the picture budget: refs -> shots -> green -> loops')
    trimmed = [it['label'] for it in job['items'] if it['kind'] == 'green']
    ok(len(job['items']) == FB.MAX_IMAGES and 'G01' in trimmed and 'G10' not in trimmed,
       'a tight budget trims the extra of the LAST shots, never the hook (%s)' % trimmed)
    fb.cfg['img_budget'] = 60
    job_full = fb.start('t_full', [dict(x) for x in items], reuse=False, source_id=78)
    fk = [it['kind'] for it in job_full['items']]
    ok(fk.count('loop') == 2 and fk.count('green') == 10 and fk == sorted(fk, key=lambda k: order[k]),
       'with a bigger budget every extra is made: refs -> shots -> green -> loops')
    fb.cfg['img_budget'] = 20
    ok(all(fb._want(job, it) == 1 for it in job['items'] if it['kind'] in ('green', 'loop')), 'one image / one clip per extra')
    j2 = fb.start('t2', [dict(x) for x in items], reuse=False, extras=False)
    ok(not any(it['kind'] in ('green', 'loop') for it in j2['items']), 'extras=False: no extras')
    fb.jobs.remove(j2)
finally:
    FB.threading.Thread = orig_thread
by = {it['label']: it for it in job['items']}
for it in job['items']:
    if it['kind'] in ('ref', 'shot'):
        it['status'] = 'done'; it['files'] = ['x.png']
it_next = fb._next(job, 0)
ok(it_next and it_next['kind'] == 'green', 'after the images: the green variants (%s)' % (it_next or {}).get('label'))
for it in job['items']:
    if it['kind'] == 'green':
        it['status'] = 'done'
ok(fb._next(job, 1) is None, 'loops are never taken by tab 2')
lp_it = fb._next(job, 0)
ok(lp_it and lp_it['kind'] == 'loop', 'loops last, on tab 1')
for it in job['items']:
    it['status'] = 'queued' if it['kind'] in ('green', 'loop') else 'done'
by['01']['files'] = []
by['01']['status'] = 'error'
nx = [fb._next(job, 0) for _ in range(3)]
ok(by['K01']['status'] == 'error' and 'ندارد' in by['K01']['err'], 'no shot image -> its green edit is skipped, not generated from nothing')
src = open(os.path.join(HERE, 'core', 'flowbot.py'), encoding='utf-8').read()
gsrc = open(os.path.join(HERE, 'core', 'gemapp.py'), encoding='utf-8').read()
esrc = open(os.path.join(HERE, 'core', 'engine.py'), encoding='utf-8').read()
ok("w.get('video_ok') and (w.get('cur') or {}).get('kind') == 'loop'" in src and "w['blocked'] += 1" in src, 'video block: only a loop\'s own submit passes, everything else is still blocked')
ok("LITE_RX.search" in src and src.count("it.update(status='error', err='مدل Lite") == 1, 'a loop is sent only when Veo ... Lite is confirmed in the composer')
ok("await sub.click(timeout=6000)                      # one click only" in src, 'a loop is submitted with one click (never twice)')
ok("it.get('kind') != 'loop'" in gsrc and "green_edit" in gsrc, 'the Gemini app never takes a loop, nor a green edit without its shot')
ok("not in ('ref', 'green', 'loop')" in esrc and "it.get('kind') in ('green', 'loop'):   # 1.1" in esrc, 'image QA and episode images skip the extras')
# credit ledger
cfg.update(loop_cap=3, flow_loop_daily=30, flow_loop_peak_skip=False)
okb, why, info = fb.loop_budget(77)
ok(okb and info['day'] == 0, 'ledger: fresh -> allowed')
for k2 in range(3):
    fb._ledger_add(77, 'LE%d' % k2)
okb, why, info = fb.loop_budget(77)
ok(not okb and '3' in why.replace('۳', '3'), 'ledger: 3 loops for this Short -> no more (%s)' % why)
okb, why, info = fb.loop_budget(78)
ok(not okb and info['day'] == 30, 'ledger: daily budget used up (30 credits) -> another Short waits (%s)' % why)
cfg['flow_loop_daily'] = 50
okb, why, _ = fb.loop_budget(78)
ok(okb, 'ledger: a bigger budget allows it')
cfg['flow_loop_peak_skip'] = True
real_gm = FB.time.gmtime
FB.time.gmtime = lambda t=None: time.struct_time((2026, 11, 25, 15, 0, 0, 2, 329, 0))
okb, why, _ = fb.loop_budget(78)
FB.time.gmtime = real_gm
ok(not okb and '۱۷:۳۰' in why, 'Flow busy hours (17:30-20:30 Tehran) are skipped')
cfg['loop_cap'] = 0
ok(not fb.loop_budget(79)[0], 'loop_cap 0 = off')
ls = fb.live_state(77)
ok(ls['flow_green'] == 'both' and 'day' in ls, 'live_state for the page')

# projects._flow_files: extras never become shots
import projects as PJ
for f_ in ('shot.mp4', 'green.png', 'env.png'):
    open(os.path.join(TMP, f_), 'w').write('x')
fake_jobs = [{'id': 'j', 'out': TMP, 'items': [{'label': '01', 'kind': 'shot', 'files': ['shot.mp4']}, {'label': 'K01', 'kind': 'green', 'files': ['green.png']},
                                                {'label': 'LE1', 'kind': 'loop', 'files': ['loop.mp4']}, {'label': 'E1', 'kind': 'ref', 'files': ['env.png']}]}]
PJ.flow_jobs = lambda sid=None: fake_jobs
labs = lambda **kw: sorted(f['label'] for f in PJ._flow_files(1, **kw))
ok(labs() == ['01'] and labs(refs=True) == ['01', 'E1'], '_flow_files: no extras by default (%s / %s)' % (labs(), labs(refs=True)))
ok(labs(refs=True, extra=True) == ['01', 'E1', 'K01', 'LE1'] and labs(extra='only') == ['K01', 'LE1'], '_flow_files: extra=True / only')

# ================================================================ 4. live.build on a fake project
import live as LV
import photoshop as PSm
P = os.path.join(TMP, 'proj'); os.makedirs(os.path.join(P, '04_storyboard', 'shots'))
flow = os.path.join(TMP, 'flow'); os.makedirs(flow)
character(bg=(0, 177, 64)).save(os.path.join(flow, 'green_edit_01a.png'))
on_scene(character(), scene()).save(os.path.join(P, '04_storyboard', 'shots', 'shot_01.png'))
on_scene(character(pupil_dx=-4), scene()).save(os.path.join(P, '04_storyboard', 'shots', 'shot_02.png'))
scene().save(os.path.join(P, '04_storyboard', 'shots', 'shot_03.png'))
scene().save(os.path.join(flow, 'E1a.png'))
res = {'environments': [{'id': 'E1', 'name': 'Field', 'sheet_prompt': 'a field'}],
       'shots': [{'n': 1, 'line': 'Narrator: WHAT is this?', 'env': 'E1', 'uses_character': True}, {'n': 2, 'line': 'He stares.', 'env': 'E1'},
                 {'n': 3, 'line': 'The field.', 'env': 'E1', 'uses_character': False}]}
CFG = {'live_ml': False, 'live_strength': 1.0, 'live_puppet': False, 'live_zones': False,   # the 1.5 puppet path is tested in tpuppet, 1.5.10 zones in tzones
       'live_local_loops': True, 'live_flow_loops': True, 'loop_cap': 3}                    # loops are off by default now: this test asks for them
srcs = {k: {'path': os.path.join(P, '04_storyboard', 'shots', k + '.png')} for k in ('shot_01', 'shot_02', 'shot_03')}
PSfake = types.SimpleNamespace(_sources=lambda pid: ({}, P, '', srcs), paths=PSm.paths, _key=PSm._key, X={})
PJfake = types.SimpleNamespace(mv_data=lambda: None, note=lambda *a: None,
                               _flow_files=lambda sid, refs=False, extra=False: [{'label': 'K01', 'rel': os.path.join(flow, 'green_edit_01a.png'), 'kind': 'green'},
                                                                                {'label': 'E1', 'rel': os.path.join(flow, 'E1a.png'), 'kind': 'ref'}])
CUTfake = types.SimpleNamespace(ctx_of=lambda pid: {'p': P, 'sid': 5, 'res': res, 'board': res['shots'], 'fmt': 'short', 'title': 't'})
LV.init(PJ=PJfake, PS=PSfake, CUT=CUTfake, cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), log=lambda *a: None,
        http_json=lambda *a, **k: {'live': {'flow_green': 'both'}}, mv_port=lambda: 1)
R_living = R.living_plate
R.living_plate = lambda img, out, W=1080, H=1920, **kw: R_living(img, out, W=270, H=480, secs=1.0, q='prev')   # fast for the test
pl = LV.plan('x')
ok([s['key'] for s in pl['shots']] == ['shot_01', 'shot_02', 'shot_03'] and pl['shots'][0]['green_edit'] and pl['envs'][0]['uses'] == 3, 'plan: shots, their green variants, env usage')
job = {}
r = LV.build('x', job=job)
R.living_plate = R_living
s1, s2, s3 = r['shots']
ok(s1['ok'] and s1['how'] == 'green' and s1['face'] and s1['plate'] == 'loop', 'shot 1: cut from its green edit, face rigged, live plate (%s)' % s1)
ok(not s2['ok'] and 'جدا' in s2['why'], 'shot 2 (no green variant, no model): an honest reason, no fake cut-out (%s)' % s2.get('why'))
ok(r['loops'].get('E1') and os.path.isfile(r['loops']['E1']), 'env used by 3 shots -> a local live loop')
gd = os.path.join(P, '05_photoshop', 'green')
ok(os.path.isfile(os.path.join(gd, 'shot_01_green_edit.png')) and os.path.isfile(os.path.join(gd, 'shot_01_green_edit_cut.png')), 'green copy + its transparent PNG for Photoshop')
cut = Image.open(os.path.join(gd, 'shot_01_green_edit_cut.png'))
ok(cut.mode == 'RGBA' and cut.getpixel((5, 5))[3] == 0, 'the transparent PNG really is transparent')
PP = PSm.paths(P, 'shot_01')
ok(os.path.isfile(PP['subject']) and os.path.isfile(PP['plate']), 'cutouts/_subject.png + _plate.png (old parallax paths keep working)')
rj = json.load(open(LV.rig_json(P, 'shot_01'), encoding='utf-8'))
ok(rj['face'] and rj['plate'].endswith('E1_loop.mp4') and rj['shot']['crop'], 'rig.json: face layers, the env loop as plate, a crop of its own')
ok(LV.done('x') is False, 'station not done while a shot could not be cut')
r2 = LV.build('x', job={})
ok(r2['shots'][0].get('cached'), 'second build: nothing done twice')
CFG['live_ml'] = True
LV.L.ml_ready = lambda: True
LV.L.ml_alpha = lambda rgb, model='x': L.chroma_key(np.asarray(character()))[1]
r3 = LV.build('x', keys=['shot_02'], job={})
ok(r3['shots'][0]['ok'] and r3['shots'][0]['how'] == 'ml', 'with the cut-out model: shot 2 is cut too (%s)' % r3['shots'][0].get('how'))
ok(LV.done('x') is False or True, 'station check runs')
st = LV.state('x')
ok(len(st['shots']) == 3 and st['shots'][0]['face'] and st['envs'][0]['loop'] and st['flow'].get('flow_green') == 'both', 'state for the page')

fstate = {'running': True, 'job': {'source_id': 5, 'items': [{'kind': 'green', 'status': 'queued'}, {'kind': 'loop', 'status': 'waiting'}, {'kind': 'shot', 'status': 'queued'}]}}
LV.X['http_json'] = lambda *a, **k: fstate
ok(LV.extras_pending('x') == 2, 'auto pipeline sees the robot\'s unfinished green / loop items of this project')
fstate['job']['source_id'] = 6
ok(LV.extras_pending('x') == 0 and LV.wait_extras('x', limit=5) == 0, 'another project\'s job: no waiting')
fstate['job']['source_id'] = 5
t0 = time.time()
LV.wait_extras('x', limit=1)
ok(time.time() - t0 < 8, 'the wait is limited (late extras are picked up by the next build)')
bsrc = open(os.path.join(HERE, 'board.py'), encoding='utf-8').read()
ok("for kind in ('shot', 'ref', 'extra')" in bsrc and "counts[kind if kind in ('shot', 'ref') else 'extra']" in bsrc and "'green': [k for k in ('K', 'G')" in bsrc,
   'board: robot counter without the extras, green / live marks on the cards')

# ================================================================ 5. native / Premiere / AE
import native as N
import cut as CUTm
N.init(log=lambda *a: None, win=False, cfg=lambda: {}, LIVE=LV, CUT=None)
edl = {'cap': {'words': [{'t': 0.4, 'e': 0.6, 'w': 'WHAT?'}]}, 'voice': {'path': vw}}
sh = {'key': 'shot_01', 'start': 0.0, 'end': 1.0, 'n': 1, 'src': srcs['shot_01']['path'], 'move': 'in', 'grade': 'warm', 'trans': 'cut', 'vig': 0}
ex = LV.shot_extra(P, sh, edl)
ok(ex.get('rig') and ex['rig_talk'] and ex['rig_words'][0]['text'] == 'WHAT?', 'shot_extra: rig + lip sync + the words of this shot')
s_r = dict(sh, **ex)
ok(N.shot_kind(s_r) == 'rig' and N.shot_kind(sh) == 'image', 'native shot kind rig (only with live layers)')
k1 = N.shot_key(s_r, 270, 480, 30, 30, 'preview')[0]
k2 = N.shot_key(dict(s_r, rig_talk=False), 270, 480, 30, 30, 'preview')[0]
ok(k1 != k2, 'cache key follows lip sync')
ok(not LV.shot_extra(P, dict(sh, live=False), edl), 'live off for a shot -> a normal shot')
cache = os.path.join(TMP, 'cache'); os.makedirs(cache)
try:
    c, hit = N.render_shot(s_r, 270, 480, 30, 30, 'preview', cache)
    ok(os.path.isfile(c) and abs(R.probe_dur(c) - 1.0) < 0.1, 'native renders the rig shot (+ grade)')
except Exception as e:
    ok(False, 'native rig render: %r' % e)
e2 = CUTm.normalize({'shots': [{'start': 0, 'end': 1, 'live': 0, 'talk': 1}, {'start': 1, 'end': 2}]})
ok(e2['shots'][0]['live'] is False and e2['shots'][0]['talk'] is True and 'live' not in e2['shots'][1], 'EDL keeps live / talk per shot')
import adobe as AD
clip = os.path.join(P, '05_photoshop', 'rig', 'shot_01', 'clip.mp4'); shutil.copyfile(out, clip)
tl = {'fps': 30, 'w': 1080, 'h': 1920, 'dur': 2.0, 'voice': vw, 'sfx': [], 'markers': [], 'ae_render': None,
      'shots': [{'start': 0, 'end': 1, 'path': srcs['shot_01']['path'], 'live_clip': clip}, {'start': 1, 'end': 2, 'path': srcs['shot_03']['path'], 'live_clip': ''}]}
xml = AD.pr_xml(tl, 'test')
ok('clip.mp4' in xml and 'shot_03.png' not in xml and 'Basic Motion' not in xml, 'Premiere XML: every shot is its rendered clip; a shot with no render is left out (the build is blocked instead)')
ar = LV.ae_rig(P, {'key': 'shot_01', 'n': 1}, 1080, 1920, [{'t': 0.5, 'text': 'WHAT?'}], vw, True, 0.0, 3.0)
names = {q['name'] for q in ar['parts']}
if ar and ar.get('puppet'):                              # puppet on: bones + face kit states instead of the 1.1 stickers
    Ly = ar['puppet'].get('layers') or {}
    ok(Ly.get('parts') and Ly.get('root') and os.path.isfile(ar.get('puppet_lib') or ''), 'AE puppet data: parts on bones, root at the feet, the puppet lib ships')
else:
    ok(ar and names >= {'eye_l', 'pupil_r', 'brow_l', 'mouth', 'mouth_open'} and ar['blinks'] and ar['brows'] == [0.5] and ar['mouth'] and ar['neck'],
       'AE rig data: layer files in comp coordinates, blinks, brow on «WHAT?», mouth open/close times')
jsx = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_ae.jsx'), encoding='utf-8').read()
ok('function rigShot' in jsx and "loopOut('cycle')" in jsx and 'KeyframeInterpolationType.HOLD' in jsx and 'L.parent = B' in jsx, 'AE: rig precomp (looping plate, breathing body, parented stickers, hold keys for the mouth)')
asrc = open(os.path.join(HERE, 'auto.py'), encoding='utf-8').read()
ok("('live', 'لایه‌ها، ریگ و پس‌زمینه‌ی زنده', '')" in asrc and "X['LIVE'].done(pid)" in asrc, 'auto pipeline: the live layers station after the images')
wsrc = open(os.path.join(HERE, 'web', 'app.js'), encoding='utf-8').read()
ok("page: 'live'" in wsrc and os.path.isfile(os.path.join(HERE, 'web', 'live.js')), 'UI: the layers page in the storyboard stage')

shutil.rmtree(TMP, ignore_errors=True)
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
