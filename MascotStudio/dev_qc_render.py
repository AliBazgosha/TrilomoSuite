"""Developer test: render a timeline through the real renderer and QC every frame.
usage: python dev_qc_render.py out_dir [seconds]
(no audio needed; mouth keys are synthetic)"""
import sys, os, json, time
import numpy as np, cv2
from mascot_lipsync import render as R, timeline as TL, qc as Q, compose as C

out = sys.argv[1]; dur = float(sys.argv[2]) if len(sys.argv) > 2 else 26.0
os.makedirs(out, exist_ok=True); os.makedirs(os.path.join(out, 'fail'), exist_ok=True)
A = R.Assets(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets'))
hands = list(A.m['hands'])
tl = []
t = 0.6
seq = ['relaxed', 'wave', 'crossed', 'point_cam', 'point_side', 'chin', 'shrug', 'thumbs_up', 'crossed', 'facepalm',
       'head_scratch', 'both_up', 'explain', 'relaxed', 'crossed']
faces = ['normal', 'kawaii', 'normal', 'smug', 'grumpy', 'thinking', 'awkward', 'excited', 'normal', 'disappointed',
         'awkward', 'excited', 'normal', 'flattered', 'normal']
for h, f in zip(seq, faces):
    tl.append(f'{int(t // 60):02d}:{t % 60:05.2f} hand={h} face={f}')
    t += 1.7
tracks, forced = TL.build_tracks(TL.parse_text('\n'.join(tl)), dur, {'face': 'normal', 'hand': 'crossed'})
shapes = ['X', 'A', 'C', 'D', 'B', 'E', 'F', 'C', 'H', 'D', 'G', 'X']
mouth = [(round(i / 6, 3), shapes[i % len(shapes)]) for i in range(int(dur * 6))]
opt = dict(fps=12, anim_fps=12, lip_fps=6, transition=0.25, hand_transition=0.33, blink_rate=1.0, intensity=1.0,
           tremble=1.0, breath=0.0, seed=3)
frames = R.solve(tracks, mouth, dur, opt, A)
reps = []; t0 = time.time()
import imageio_ffmpeg
vw = imageio_ffmpeg.write_frames(os.path.join(out, 'qc_preview.mp4'), (720, 720), fps=12, quality=8, macro_block_size=8)
vw.send(None)
for i, st in enumerate(frames):
    img, a = R.render_state(A, st, opt)
    bk = R.body_kind(st)
    if bk == 'base' or A.m.get('specials', {}).get(st['face'][1]):
        rep = {'ok': True, 'fail': [], 'gloves': 2, 'glove_pos': [], 'wrists': [list(map(float, R.P.POSES['crossed'][s]['wrist'])) for s in ('L', 'R')]}
    else:
        # recompute the pre-arms composite for the check
        back, front = R.arm_layers(st)
        rep = Q.check_frame(R._last_under[0], img, back, front, under_a=R._last_under[1], out_a=a, info=R.LAST_ARM_INFO)
    rep['i'] = i; rep['hand'] = st['hand']; rep['face'] = st['face']
    reps.append(rep)
    bg = np.array([0.3, 0.75, 0.2], np.float32)
    v = img * a[..., None] + bg * (1 - a[..., None])
    v = cv2.resize(v, (720, 720), interpolation=cv2.INTER_AREA)
    if not rep['ok']:
        cv2.putText(v, 'QC FAIL', (10, 40), 0, 1.2, (0, 0, 1), 3)
        cv2.imwrite(os.path.join(out, 'fail', f'f{i:04d}.png'), (np.clip(v, 0, 1) * 255).astype(np.uint8))
    vw.send(np.ascontiguousarray((np.clip(v[..., ::-1], 0, 1) * 255).astype(np.uint8)))
vw.close()
seqf = Q.check_sequence(reps)
bad = [r for r in reps if not r['ok']]
summary = {'frames': len(reps), 'failed': len(bad), 'seq_fail': seqf, 'secs': round(time.time() - t0, 1),
           'fails': [{'i': r['i'], 'hand': r['hand'], 'why': r['fail']} for r in bad][:60],
           'stroke_range': [min([r['stroke'] for r in reps if r.get('stroke')] or [0]), max([r['stroke'] for r in reps if r.get('stroke')] or [0])],
           'palette_bad_max': max([r.get('palette_bad', 0) for r in reps])}
json.dump(summary, open(os.path.join(out, 'qc_report.json'), 'w'), indent=1, default=str)
print(json.dumps({k: v for k, v in summary.items() if k != 'fails'}, default=str))
for f in summary['fails'][:20]:
    print(f)
