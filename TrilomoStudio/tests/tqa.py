import sys, os, json, tempfile
sys.path.insert(0, '/home/user/TrilomoStudio')
import qa
from PIL import Image, ImageDraw, ImageFilter
tmp = tempfile.mkdtemp(dir='/opt/b')
cfg = {}
qa.init(log=lambda *a: None, cfg=lambda: cfg, save_cfg=lambda u: cfg.update(u), data_home=lambda: tmp, mv_cfg=lambda: {})
def mk(name, size=(576, 1024), col=(150, 110, 70), blur=0, bright=None):
    im = Image.new('RGB', size, col); d = ImageDraw.Draw(im)
    for i in range(0, size[0], 24): d.line([(i, 0), (size[0] - i, size[1])], fill=(20, 40, 60), width=3)
    d.ellipse([200, 300, 380, 480], fill=(240, 240, 240), outline=(0, 0, 0), width=6)
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    if bright is not None: im = Image.new('RGB', size, (bright,) * 3)
    p = os.path.join(tmp, name); im.save(p, quality=92); return p
ok = 0
def check(c, msg):
    global ok
    assert c, msg; ok += 1; print('  ok', msg)
m = qa.metrics(mk('sharp.jpg')); print('sharp', {k: m[k] for k in ('blur','lum','sat','dhash')})
check(m['ok'] and m['w'] == 576 and len(m['hist']) == 64 and abs(sum(m['hist']) - 1) < 0.01, 'metrics shape')
iss, pen = qa.local_verdict(m); check(pen == 0, 'sharp 9:16 image passes local checks %s' % iss)
mb = qa.metrics(mk('blur.jpg', blur=8)); iss, pen = qa.local_verdict(mb); print('blur', mb['blur'], iss)
check(pen >= 0.7 and any('تیز' in x[1] or 'تار' in x[1] for x in iss), 'blurred image penalised')
md = qa.metrics(mk('dark.jpg', bright=10)); iss, pen = qa.local_verdict(md); check(any('تاریک' in x[1] for x in iss), 'dark image flagged')
mw = qa.metrics(mk('wide.jpg', size=(1024, 576))); iss, pen = qa.local_verdict(mw); check(any('نسبت' in x[1] for x in iss), 'wrong aspect flagged')
mc = qa.metrics(mk('blue.jpg', col=(20, 60, 230))); iss, _ = qa.local_verdict(mc, anchor=m); print('colour dist', qa.hist_dist(mc['hist'], m['hist']), iss)
check(qa.ham(m['dhash'], qa.metrics(mk('sharp2.jpg'))['dhash']) <= 5, 'identical images -> same dhash')
w, miss = qa.wer('Three animals that punish rule breakers', 'three animals that punish rule breakers'); check(w == 0, 'wer 0')
w, miss = qa.wer('Three animals that punish rule breakers', 'tree animals punish rules breakers'); print('wer', w, miss); check(0.4 <= w <= 0.7 and 'that' in miss, 'wer substitutions/deletions')
j = dict(identity=9, eyes=8, brows=8, mouth=8, style=9, prompt=8, artifacts=9, caption=10, face_real=9)
s = qa.shot_score(j); check(8 <= s <= 9.5, 'shot_score %s' % s)
check(qa.shot_score(j, pen=2) == round(s - 2, 2), 'penalty subtracts')
o = qa.opts(); check(qa.hard_fails(j, o) == [], 'good judge -> no hard fails')
jb = dict(j, brows=3, face_real=2); hf = qa.hard_fails(jb, o); check(len(hf) == 2, 'hard fails %s' % hf)
check(qa.hard_fails(dict(identity=2), o, has_char=False) == [], 'no char -> identity ignored')
c = {'a': {'hard': ['x'], 'score': 9}, 'b': {'hard': [], 'score': 6}}; check(qa._best(c) == 'b', 'best prefers no hard fail')
fp = qa._fix_prompt('a fox in a desert [QA] old fix', 'brows thinner', 'KIT eyes...', 'red fox, white chest')
check(fp.startswith('a fox in a desert [QA] LOCKED') and fp.count('[QA]') == 1 and 'FIX: brows thinner' in fp, '_fix_prompt replaces old QA block')
check(qa.credits_left() == 50, 'credits start 50'); qa.credits_use(7); check(qa.credits_left() == 43, 'credits used')
cfg['qa'] = {'flow_daily': 10}; check(qa.credits_left() == 3, 'credits follow options')
check(qa._engine_for(1, 'flow') == 'flow' and qa._engine_for(2, 'flow') == 'flow', 'no Gemini app -> stays on Flow')
qa.X['mv_cfg'] = lambda: {'gem_url': 'https://gemini.google.com/gem/x'}
check(qa._engine_for(2, 'flow') == 'gemini' and qa._engine_for(3, 'flow') == 'flow', 'alternates when Gemini app is set')
rep = {'shots': {'01': {'best': 'f1', 'cands': {'f1': {'m': {'dhash': m['dhash']}}}}, '02': {'best': 'f2', 'cands': {'f2': {'m': {'dhash': m['dhash']}}}}}}
qa._dupes(rep); check(rep['shots']['02'].get('dupe_of') == '01', 'duplicate shot detected')
# audio
sys.path.insert(0,'/home/user/TrilomoStudio'); import native; native.X['cfg'] = lambda: {}; native.X.setdefault('log', lambda *a: None); qa.X['NATIVE'] = native; qa.X['win'] = False; ff = qa._ff(); print('ffmpeg', ff)
if ff:
    import subprocess
    wav = os.path.join(tmp, 'a.wav')
    subprocess.run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=220:duration=3', '-af', 'volume=0.3,apad=pad_dur=2', '-ar', '44100', wav], check=True)
    a = qa.audio_scan(wav); print('audio', {k: a[k] for k in ('lufs', 'tp', 'dur', 'silence')})
    check(a['lufs'] is not None and 4.5 < a['dur'] < 5.5 and a['silence'] and a['silence'][-1][0] > 2.5, 'audio_scan loudness + trailing silence')
print('PASS', ok)
