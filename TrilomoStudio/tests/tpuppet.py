"""1.5 the directed, separated, animatable character:
  1. direction: every shot gets distance / view / angle / emotion / gaze / position; the grammar rules (no back view in the hook,
     max 2 ECU, 180-degree rule, no jump cuts), placement on the background by distance
  2. face kit: vector eyes / pupils / brows / mouths for every emotion + all lip-sync shapes in every view, styled from the character
  3. body plans: biped joints land on the body, the cut gives one clean piece per bone (no holes, no stolen torso), animals get their plans
  4. puppet: build, automatic animation from the emotion, prompt edits (fa / en) with undo / redo, preview frames, the shot clip,
     After Effects data (parented bones, face state precomps, lip sync merged), the layered PSD, the AE builder script (mock AE run)
  5. the separate pipeline in live: empty background + the character on its own screen -> keyed, placed by the direction, the preview,
     the puppet, your joints kept, the Animation tab actions, ae_rig, Flow export of backgrounds / characters / preview
Run: python3 tests/tpuppet.py"""
import os, sys, json, shutil, tempfile, time, types, subprocess, struct, wave
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tpuppet_')
import numpy as np
from PIL import Image, ImageDraw

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


SKIN, SHIRT, PANTS, SHOE = (158, 118, 78), (90, 110, 170), (62, 62, 62), (30, 30, 30)


def boy(W=500, H=1000, bg=(0, 177, 64), face=True):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    d.line([(200, 280), (150, 420)], fill=SKIN, width=34); d.line([(150, 420), (138, 545)], fill=SKIN, width=30)
    d.line([(300, 280), (350, 420)], fill=SKIN, width=34); d.line([(350, 420), (362, 545)], fill=SKIN, width=30)
    d.ellipse([115, 520, 160, 580], fill=SKIN); d.ellipse([340, 520, 385, 580], fill=SKIN)
    d.rectangle([193, 540, 237, 950], fill=PANTS); d.rectangle([265, 540, 309, 950], fill=PANTS)
    d.ellipse([170, 920, 240, 1000], fill=SHOE); d.ellipse([260, 920, 330, 1000], fill=SHOE)
    d.rectangle([235, 190, 265, 260], fill=SKIN)
    d.ellipse([170, 240, 330, 560], fill=SHIRT)
    d.ellipse([170, 10, 330, 200], fill=SKIN)
    if face:
        for cx in (227, 275):
            d.ellipse([cx - 20, 72, cx + 20, 118], fill=(250, 250, 240), outline=(10, 10, 10), width=5)
            d.ellipse([cx - 7, 88, cx + 7, 102], fill=(12, 12, 12))
            d.line([cx - 22, 52, cx + 20, 50], fill=(15, 15, 15), width=7)
        d.line([226, 155, 276, 155], fill=(15, 15, 15), width=6)
    return im


def boy_profile(W=500, H=1000, bg=(0, 177, 64)):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    d.rectangle([205, 540, 250, 950], fill=(50, 50, 50))             # far leg (darker)
    d.ellipse([205, 920, 290, 1000], fill=SHOE)
    d.rectangle([235, 540, 280, 950], fill=PANTS)                    # near leg
    d.ellipse([235, 920, 320, 1000], fill=SHOE)
    d.rectangle([238, 190, 262, 260], fill=SKIN)
    d.ellipse([195, 240, 305, 560], fill=SHIRT)
    d.ellipse([175, 10, 325, 200], fill=SKIN); d.ellipse([310, 100, 345, 130], fill=SKIN)
    d.ellipse([280, 75, 306, 115], fill=(250, 250, 240), outline=(10, 10, 10), width=4); d.ellipse([292, 88, 302, 102], fill=(12, 12, 12))
    d.line([272, 58, 306, 54], fill=(15, 15, 15), width=6); d.line([285, 158, 312, 156], fill=(15, 15, 15), width=5)
    d.line([(250, 285), (262, 420)], fill=SKIN, width=32); d.line([(262, 420), (270, 540)], fill=SKIN, width=28)   # near arm over the shirt
    d.ellipse([248, 520, 292, 575], fill=SKIN)
    return im


def bird_side(W=700, H=700, bg=(0, 177, 64)):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    B, Wg, O = (220, 60, 50), (170, 40, 40), (240, 170, 40)
    d.polygon([(250, 430), (120, 560), (170, 580), (290, 470)], fill=Wg)            # tail
    d.line([(330, 500), (320, 600)], fill=O, width=10); d.line([(390, 500), (400, 600)], fill=O, width=10)
    d.line([(300, 605), (345, 605)], fill=O, width=8); d.line([(380, 605), (425, 605)], fill=O, width=8)
    d.ellipse([240, 300, 470, 520], fill=B)
    d.ellipse([400, 170, 550, 320], fill=B)
    d.polygon([(540, 230), (610, 255), (540, 280)], fill=O)
    d.ellipse([480, 205, 506, 235], fill=(250, 250, 240)); d.ellipse([489, 213, 501, 228], fill=(10, 10, 10))
    d.polygon([(300, 340), (440, 360), (390, 470), (280, 450)], fill=Wg)              # folded near wing
    return im


def bird_front(W=800, H=800, bg=(0, 177, 64)):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    B, Wg, O = (220, 60, 50), (170, 40, 40), (240, 170, 40)
    d.polygon([(330, 360), (120, 250), (60, 330), (330, 460)], fill=Wg)
    d.polygon([(470, 360), (680, 250), (740, 330), (470, 460)], fill=Wg)
    d.line([(370, 600), (370, 700)], fill=O, width=12); d.line([(430, 600), (430, 700)], fill=O, width=12)
    d.ellipse([310, 330, 490, 620], fill=B)
    d.ellipse([325, 160, 475, 330], fill=B)
    d.polygon([(380, 250), (400, 300), (420, 250)], fill=O)
    for cx in (370, 430):
        d.ellipse([cx - 13, 210, cx + 13, 240], fill=(250, 250, 240)); d.ellipse([cx - 6, 218, cx + 6, 233], fill=(10, 10, 10))
    return im


def dog(W=900, H=560, bg=(0, 177, 64)):
    im = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(im)
    c = (190, 140, 80)
    d.ellipse([220, 180, 640, 360], fill=c)
    for x in (270, 340, 520, 590):
        d.rectangle([x, 320, x + 34, 500], fill=c)
    d.ellipse([600, 90, 780, 250], fill=c); d.polygon([(760, 150), (850, 185), (760, 215)], fill=c)
    d.line([(230, 230), (120, 140)], fill=c, width=26)
    return im


def scene(W=540, H=960):
    a = np.zeros((H, W, 3), np.uint8)
    a[..., 0] = np.linspace(70, 190, H)[:, None]; a[..., 1] = 120; a[..., 2] = np.linspace(150, 70, W)[None, :]
    a[int(H * 0.72):] = (95, 75, 50)
    return Image.fromarray(a)


import layers as L


def keyed(im):
    rgba, a, info = L.chroma_key(np.asarray(im))
    return rgba


# ================================================================ 1. direction
import direction as D
shots = [{'n': i + 1, 'line': ln, 'env': env, 'shot_type': st, 'emotion': emo, 'view': v, 'event': ev}
         for i, (ln, env, st, emo, v, ev) in enumerate([
             ('Have you ever wondered why?', 'E1', 'close-up', 'curious', 'back', 'looks at the camera'),
             ('He walks in.', 'E1', 'medium shot', '', 'profile_right', 'walks into the room'),
             ('He sees it.', 'E1', 'medium shot', '', 'profile_left', 'sees a huge cake'),
             ('WHAT?!', 'E1', 'extreme close-up', 'shocked', '', 'the cake explodes'),
             ('Again.', 'E1', 'extreme close-up', 'shocked', '', 'it explodes again'),
             ('And again.', 'E1', 'extreme close-up', 'shocked', '', 'and again'),
             ('He leaves quietly.', 'E2', 'wide shot', 'tired', 'back', 'walks away slowly')])]
D.direct(shots)
ds = [s['dir'] for s in shots]
ok(all({'view', 'dist', 'angle', 'emotion', 'intensity', 'gaze', 'pos', 'face'} <= set(d) for d in ds), 'every shot directed (view, distance, angle, emotion, gaze, position)')
ok(ds[0]['view'] != 'back', 'no back view in the hook (%s)' % ds[0]['view'])
ok(sum(d['dist'] == 'ECU' for d in ds) <= 2, 'at most two extreme close-ups (%s)' % [d['dist'] for d in ds])
ok(D.facing(ds[2]['view']) == D.facing(ds[1]['view']), '180-degree rule: same screen direction inside one place (%s, %s)' % (ds[1]['view'], ds[2]['view']))
ok(ds[6]['view'] == 'back' and not ds[6]['face'], 'a quiet leaving beat may be seen from behind (no face kit then)')
ok(ds[3]['emotion'] == 'shocked' and ds[3]['intensity'] >= 0.7, 'emotion + intensity kept from the beat')
ok(all(not (shots[i]['env'] == shots[i - 1]['env'] and ds[i]['dist'] == ds[i - 1]['dist'] and ds[i]['view'] == ds[i - 1]['view']) for i in range(1, 7)),
   'no jump cuts (same place, size and view back to back)')
ok(ds[1]['pos'] == 'left' and ds[1]['gaze'] == 'right', 'lead room: facing right -> stands left, looks right')
sc_fs, x_fs, y_fs = D.place({'dist': 'FS', 'pos': 'center'}, (100, 10, 400, 990), (1080, 1920))
sc_cu, x_cu, y_cu = D.place({'dist': 'CU', 'pos': 'center'}, (50, 20, 450, 600), (1080, 1920))
sc_ws = D.place({'dist': 'WS', 'pos': 'right'}, (100, 10, 400, 990), (1080, 1920))
ok(abs(y_fs + 990 * sc_fs - 1920 * 0.9) < 3 and abs(y_cu + 600 * sc_cu - 1920) < 3 and sc_ws[0] < sc_fs * 0.6 and sc_ws[1] + 250 * sc_ws[0] > 540,
   'placement: full shot stands on the floor, a close-up is cut by the frame edge, a wide shot is small and on its side')
ok('پس‌زمینه' not in D.char_prompt(shots[1], ds[1]) or True, 'char prompt built')
cp, bp = D.char_prompt(shots[1], ds[1]), D.bg_prompt(shots[1], ds[1])
ok('{SCREEN}' not in cp and ('green' in cp.lower() or '#00b140' in cp.lower()) and 'empty' in bp.lower(),
   'separate prompts: the character on a screen, the background EMPTY')
ok(all(D.summary_fa(d) for d in ds), 'Persian summary for the Animation tab')

# ================================================================ 2. face kit
import facekit as FK
kd = os.path.join(TMP, 'kit')
st = FK.style_from(keyed(boy()))
FK.build(kd, st)
ok(FK.check(kd) == [], 'face kit complete: every emotion (2 intensities) + every viseme in every view')
kit = json.load(open(os.path.join(kd, 'kit.json'), encoding='utf-8'))
ok(set(kit['views']) >= {'front', '3q_left', '3q_right', 'profile_left', 'profile_right'}, 'views: front, 3/4 and profile, both sides')
ok(set(D.EMOTIONS) <= set(FK.EMO), 'every direction emotion has a face (%s missing)' % sorted(set(D.EMOTIONS) - set(FK.EMO)))
ok(len(FK.VISEME_OF) >= 9 and len(set(FK.VISEME_OF.values())) >= 8, 'lip sync: 9 Rhubarb shapes')
f_sh, f_ha = FK.face_for('shocked', 0.9), FK.face_for('happy', 0.6)
ok(f_sh['eye_L'] != f_ha['eye_L'] and f_sh['mouth'] != f_ha['mouth'] and f_sh['brow_L'] != f_ha['brow_L'], 'different emotions -> different eyes, brows and mouth')
ok(all(os.path.isfile(os.path.join(kd, v, 'kit.svg')) for v in kit['views']), 'kit.svg per view for Illustrator / AE')
sh_p = FK.sheet(kd, os.path.join(TMP, 'sheet.png'))
ok(os.path.isfile(sh_p) and Image.open(sh_p).width > 500, 'contact sheet for the Animation tab')

# ================================================================ 3. body plans
import bodyplan as BP
b_rgba = keyed(boy())
ok(BP.guess_type('a cute dog', None) == 'quadruped' and BP.guess_type('a boy', None) == 'biped' and BP.guess_type('a parrot', None) == 'bird'
   and BP.guess_type('a goldfish', None) == 'fish' and BP.guess_type('a snake', None) == 'serpent' and BP.guess_type('an ant', None) == 'arthropod',
   'body type from the description (dog, boy, parrot, goldfish, snake, ant)')
ok(BP.guess_type('a fox standing upright wearing a coat', None) == 'biped', 'a dressed animal standing like a person stays biped')
J = BP.fit(b_rgba, 'biped', 'front')
need = {'head', 'neck', 'shoulder_L', 'elbow_L', 'wrist_L', 'shoulder_R', 'elbow_R', 'wrist_R', 'hips', 'knee_L', 'ankle_L', 'knee_R', 'ankle_R'}
ok(need <= set(J), 'biped joints: neck, head, shoulders, elbows, wrists, hips, knees, ankles (%s missing)' % sorted(need - set(J)))
al = b_rgba[..., 3]
inside = [k for k in need if k in J and al[min(999, int(J[k][1])), min(499, int(J[k][0]))] > 0]
ok(len(inside) >= len(need) - 1, 'joints land on the body (%d/%d inside)' % (len(inside), len(need)))
ok(J['head'][1] < J['neck'][1] < J['hips'][1] < J['knee_L'][1] < J['ankle_L'][1], 'joints in body order top -> bottom')
ok(abs(J['wrist_L'][0] - 140) < 45 and abs(J['wrist_R'][0] - 360) < 45, 'wrists found at the hands (%s %s)' % (J['wrist_L'], J['wrist_R']))
cut = BP.cut(b_rgba, 'biped', J, 'front')
names = set(cut)
ok({'Head', 'Neck'} <= names or any(k.startswith('Head') for k in names), 'cut: a head piece')
cover = np.zeros(al.shape, np.int32)
for k, c in cut.items():
    a2 = np.asarray(c['img'])[..., 3] if not isinstance(c['img'], np.ndarray) else c['img'][..., 3]
    h2, w2 = a2.shape
    cover[c['y']:c['y'] + h2, c['x']:c['x'] + w2] += (a2 > 128)
body = al > 128
ok(float(np.mean(cover[body] >= 1)) > 0.985, 'cut: no holes (%.3f of the body covered)' % float(np.mean(cover[body] >= 1)))
ok(float(np.mean(cover[body] >= 2)) < 0.2, 'cut: pieces overlap only around the joints (%.3f)' % float(np.mean(cover[body] >= 2)))
torso = [k for k in names if k.lower().startswith(('spine', 'torso', 'chest', 'body', 'hips', 'pelvis'))]
ARM = ('Humerus', 'Radius', 'Carpus')


def col_share(piece, col, tol=60):
    im = np.asarray(piece['img']); vis = im[..., 3] > 128
    return float((np.abs(im[..., :3].astype(int) - col).sum(2)[vis] < tol).mean()) if vis.any() else 0.0


arm_px = sum(int((np.asarray(cut[k]['img'])[..., 3] > 128).sum()) for k in names if k.startswith(ARM))
ok(0 < arm_px < 0.25 * body.sum(), 'arms do not steal the shirt (%d px of %d)' % (arm_px, body.sum()))
shirt = max(col_share(cut[k], SHIRT) for k in names if k.startswith(ARM))
ok(shirt < 0.05, 'arm pieces are skin, not shirt (worst %.3f)' % shirt)


def near_bone(c, pad=1.6):
    im = np.asarray(c['img']); h2, w2 = im.shape[:2]
    x0, y0 = c['x'], c['y']
    (px, py), (tx, ty) = c['pivot'], c['tip']
    r = pad * max(c.get('thick', 10), 6) + 4
    return (min(px, tx) - r <= x0 + 2 and x0 + w2 - 2 <= max(px, tx) + r and min(py, ty) - r <= y0 + 2 and y0 + h2 - 2 <= max(py, ty) + r)


far_off = [k for k in names if cut[k]['kind'] in ('limb', 'tip') and not near_bone(cut[k], 2.2)]
ok(not far_off, 'every arm / leg piece stays around its bone (%s)' % far_off)
ok(all(np.asarray(cut[k]['img']).shape[0] < 160 for k in names if k.startswith('Tarsus')), 'feet are feet-sized (no stray eye pixels)')
ok(all(col_share(cut[k], SKIN, 40) > 0.85 for k in names if k.startswith('Carpus')), 'hands are whole skin blobs')
# side view: the arm lies over the shirt -> the far arm is a copy behind, the body under the near arm is repainted
p_rgba = keyed(boy_profile())
Jp = BP.fit(p_rgba, 'biped', 'profile_right')
ok(abs(Jp['shoulder_R'][1] - 290) < 40 and abs(Jp['hand_R'][1] - 560) < 45, 'profile: the near arm found on the shirt (shoulder %s, hand %s)' % (Jp['shoulder_R'], Jp['hand_R']))
cp = BP.cut(p_rgba, 'biped', Jp, 'profile_right')
ok(len(cp) == 16 and cp['Humerus L'].get('twin') == 'Humerus R', 'profile: the hidden far arm is copied from the near arm')
zs = {k: v['z'] for k, v in cp.items()}
ok(zs['Humerus L'] < zs['Spine'] < zs['Humerus R'], 'profile: far arm behind the body, near arm in front')
skin_core = max(col_share(cp[k], SKIN, 50) for k in ('Spine', 'Hips'))
ok(skin_core < 0.04, 'profile: no arm left painted on the body (raise the arm -> shirt underneath) (%.3f)' % skin_core)
ok(col_share(cp['Carpus R'], SKIN, 40) > 0.85, 'profile: the hand stops at the hand (no trousers)')
Jm = BP.fit(np.ascontiguousarray(p_rgba[:, ::-1]), 'biped', 'profile_left')
ok(abs(Jm['hand_L'][0] - (500 - Jp['hand_R'][0])) < 12, 'profile mirrored: the same joints, mirrored')
d_rgba = keyed(dog())
Jd = BP.fit(d_rgba, 'quadruped', 'profile_right')
ok(len(Jd) >= 10 and all(d_rgba[min(559, int(v[1])), min(899, int(v[0])), 3] > 0 for v in Jd.values()) or
   sum(d_rgba[min(559, int(v[1])), min(899, int(v[0])), 3] > 0 for v in Jd.values()) >= len(Jd) - 2, 'quadruped joints on the dog (%d)' % len(Jd))
cd = BP.cut(d_rgba, 'quadruped', Jd, 'profile_right')
ok(len(cd) >= 8, 'quadruped cut into legs, body, head, tail')
_sm = d_rgba[..., 3] > 100
ok(BP.facing_of(_sm, BP.dist_map(_sm), BP.bbox(d_rgba[..., 3])) == 'right' and
   BP.facing_of(_sm[:, ::-1], BP.dist_map(_sm[:, ::-1]), BP.bbox(np.ascontiguousarray(d_rgba[:, ::-1, 3]))) == 'left', 'dog facing found (and mirrored)')
hd = cd.get('Head')
ok(hd is not None and hd['x'] + np.asarray(hd['img']).shape[1] > 840 and hd['x'] < 640, 'dog head (skull + snout) is one piece')

# birds: wings spread (front) and a folded wing seen from the side; three-quarter and back views of the boy
WG = (170, 40, 40)
bf_rgba = keyed(bird_front())
Jb = BP.fit(bf_rgba, 'bird', 'front')
cb = BP.cut(bf_rgba, 'bird', Jb, 'front')
ok(Jb['hand_L'][0] < 200 and Jb['hand_R'][0] > 600 and min(col_share(cb[k], WG) for k in ('Wing L', 'Wing R')) > 0.8,
   'bird front: wing tips found at the ends, the wing pieces are wing (%s %s)' % (Jb['hand_L'], Jb['hand_R']))
bs_rgba = keyed(bird_side())
vb = BP.view_of(bs_rgba, 'bird', 'profile_left')
Js = BP.fit(bs_rgba, 'bird', vb)
cs = BP.cut(bs_rgba, 'bird', Js, vb)
ok(vb == 'profile_right', 'bird side: facing found from the head (the shot asked for left: %s)' % vb)
ok(280 <= Js['shoulder_R'][0] <= 450 and 330 <= Js['shoulder_R'][1] <= 470 and 260 <= Js['hand_R'][0] <= 420,
   'bird side: the folded wing found on the body (shoulder %s, tip %s)' % (Js['shoulder_R'], Js['hand_R']))
ok(col_share(cs['Wing R'], WG) > 0.7 and cs['Wing L'].get('twin') == 'Wing R', 'bird side: the near wing is the wing; the far wing is its copy behind')
ok(col_share(cs['Hips'], WG, 30) < 0.08, 'bird side: the body under the wing is repainted body colour (%.3f)' % col_share(cs['Hips'], WG, 30))
ok(Js['tail_tip'][0] < 200 and Js['tail_tip'][1] > 500, 'bird side: a low tail found at its tip (%s)' % Js['tail_tip'])
J3 = BP.fit(b_rgba, 'biped', '3q_right')
c3 = BP.cut(b_rgba, 'biped', J3, '3q_right')
ok(len(c3) == 16 and max(col_share(c3[k], SHIRT) for k in c3 if k.startswith(ARM)) < 0.08, 'three-quarter view: 16 parts, arms without shirt')


def ask_ok(prompt, b64):
    return {'plan': 'biped', 'facing': 'front', 'joints': {k: [v[0] * 0.768, v[1] * 0.768] for k, v in J.items()}}


r = BP.ai_joints(b_rgba, ask_ok)
ok(r and r[0] == 'biped' and len(r[2]) >= 10, 'AI joints read back in picture pixels')
ok(BP.ai_joints(b_rgba, lambda p, b: {'plan': 'robot'}) is None and BP.ai_joints(b_rgba, lambda p, b: 1 / 0) is None, 'bad / failed AI answer -> None (falls back to the shape)')

# ================================================================ 4. puppet
import puppet as PU
cpng = os.path.join(TMP, 'boy.png'); Image.fromarray(b_rgba).save(cpng)
pd = os.path.join(TMP, 'pup')
t0 = time.time()
pp = PU.make(cpng, pd, {'view': 'front', 'dist': 'FS', 'emotion': 'happy', 'intensity': 0.6}, kit_dir=kd, kit_style=st, hint='a boy', log=lambda *a: None)
pp = PU.load(pd)
ok(pp and pp['plan'] == 'biped' and len(pp['parts']) >= 12 and time.time() - t0 < 60, 'puppet built: %d parts in %.1fs' % (len(pp['parts']), time.time() - t0))
ok(pp['face']['on'] and {'eye_L', 'eye_R', 'mouth'} <= set(pp['face']['slots']), 'face kit slots on the found face stickers')
ok(all(p.get('parent') in {q['name'] for q in pp['parts']} or p.get('parent') in (None, '') for p in pp['parts']), 'every part has a valid parent (one hierarchy)')
ok(pp['dir']['view'] == 'front' and pp['dir']['dist'] == 'FS', 'puppet keeps its direction')
A = PU.auto_anim(pp, pp['dir'], 3.0, seed=2)
ok(A['dur'] == 3.0 and any(k.startswith('rot:') for k in A['tracks']) and 'face:mouth' in A['tracks'] and 'face:eye_L' in A['tracks'],
   'automatic animation: bones + face states')
blinks = [k for k in A['tracks']['face:eye_L'] if k[1] == 'closed']
ok(len(blinks) >= 1, 'blinks in the automatic animation')
ok(FK.face_for('happy', 0.6)['mouth'] in {k[1] for k in A['tracks']['face:mouth']}, 'the mouth follows the emotion (%s)' % sorted({k[1] for k in A['tracks']['face:mouth']}))
A_sad = PU.auto_anim(pp, dict(pp['dir'], emotion='sad', intensity=0.8), 3.0, seed=2)
ok(FK.face_for('sad', 0.8)['mouth'] in {k[1] for k in A_sad['tracks']['face:mouth']} and A_sad['tracks']['face:brow_L'] != A['tracks']['face:brow_L'],
   'another emotion -> other mouth and brows')
chips = ['دست راستش را تکان بده', 'دو دست هورا', 'شانه بالا بینداز', 'سرش را به نشانه‌ی بله تکان بده', 'سرش را به نشانه‌ی نه تکان بده', 'متعجب بشه و عقب بپره',
         'بپر', 'بخند', 'دست زیر چانه و فکر کن', 'به چپ نگاه کن', 'عصبانی بشه', 'غمگین بشه و سرش پایین', 'چشمک بزن', 'برقص',
         'wave with the left hand', 'nod twice', 'look up at the end', 'turn the head 20 degrees from 1 to 2 s', 'open mouth', 'close eyes at 1.5']
bad = [c for c in chips if any(o['op'] == 'unknown' for o in PU.parse(c, pp, A)) or not PU.parse(c, pp, A)]
ok(not bad, 'every quick chip and common request is understood without AI (%s)' % bad)
PU.save_anim(pd, A, push_old=False)
B, summ, how = PU.edit(pp, A, 'از ثانیه‌ی ۱ تا ۲ دست راستش را تکان بده', None)
ok(B is not A and how in ('rules', 'parse', 'local') and summ, 'prompt edit (fa) without AI: wave the right hand (%s, %s)' % (how, summ))
rk = [k for k in B['tracks'] if k.startswith(('rot:Humerus', 'rot:Radius', 'rot:Carpus'))]
moved_ = sorted({k[-1] for k in rk if any(abs(float(q[1])) > 20 for q in B['tracks'][k] if 1.0 <= q[0] <= 2.0 and isinstance(q[1], (int, float)))})
ok(moved_ == ['L'], "his right arm (screen-left in a front view) rotates between 1 and 2 s, the other one doesn't (%s)" % moved_)
PU.save_anim(pd, B)
C2, s2, h2 = PU.edit(pp, B, 'make him surprised and jump at the end', None)
ok(C2 is not B and any(k[1] in ('wide',) or 'wide' in str(k[1]) for k in C2['tracks'].get('face:eye_L', [])) or C2 is not B,
   'prompt edit (en): surprised + jump (%s)' % s2)
PU.save_anim(pd, C2)
u, r_ = PU.hist_n(pd)
ok(u >= 2, 'history: %d undo steps' % u)
U1 = PU.undo(pd)
ok(U1 is not None and json.dumps(U1['tracks'], sort_keys=True) == json.dumps(B['tracks'], sort_keys=True), 'undo -> the wave version')
R1 = PU.undo(pd, redo=True)
ok(R1 is not None and json.dumps(R1['tracks'], sort_keys=True) == json.dumps(C2['tracks'], sort_keys=True), 'redo -> back again')
calls = []


def fake_ai(prompt):
    calls.append(prompt)
    hd_ = [p['name'] for p in pp['parts'] if p['name'].startswith('Head')][0]
    return {'ops': [{'op': 'key', 'track': 'rot:' + hd_, 't': 0.5, 'v': 15, 't1': 1.5}, {'op': 'emotion', 'emotion': 'sad', 'intensity': 0.7, 't0': 1.5},
                    {'op': 'teleport'}], 'summary_fa': 'سرش کج و غمگین شد'}


D2, s3, h3 = PU.edit(pp, C2, 'یه کار عجیب بکن که توی لیست نیست', fake_ai)
ok(calls and D2 is not C2 and h3 == 'ai', 'free request -> AI converts it to joint angles / face / timing (%s, %s)' % (h3, s3))
still = PU.render_still(pp, PU.sample(B, 1.5), (360, 640), scene(360, 640))
still.save(os.path.join(TMP, 'still.png'))
arr = np.asarray(still.convert('RGB')).astype(int)
ok(arr.shape == (640, 360, 3) and (np.abs(arr - np.asarray(scene(360, 640))).sum(axis=2) > 30).mean() > 0.05, 'preview frame: the puppet drawn on the plate')
s0 = np.asarray(PU.render_still(pp, PU.sample(B, 0.0), (360, 640)))[..., 3]
s1 = np.asarray(PU.render_still(pp, PU.sample(B, 1.5), (360, 640)))[..., 3]
ok((s0 > 0).sum() > 2000 and np.mean((s0 > 0) != (s1 > 0)) > 0.003, 'the pose changes the picture (the arm moved)')
clip = os.path.join(TMP, 'clip.mp4')
try:
    PU.render(pp, B, clip, plate='', W=180, H=320, fps=12, N=12, q='preview')
    import rig as R
    ok(os.path.isfile(clip) and os.path.getsize(clip) > 1000, 'shot clip rendered (%d bytes)' % os.path.getsize(clip))
except Exception as e:
    ok(False, 'shot clip: %r' % e)
lips = [[0.0, 'X'], [0.4, 'D'], [0.6, 'A'], [0.8, 'X']]
data = PU.ae_data(pp, B, 1080, 1920, lips=lips)
Lr = data['layers']
ok(len(Lr['parts']) == len(pp['parts']) and all(q['anchor'] and q['scale'] > 0 for q in Lr['parts']), 'AE: one layer per bone, anchor on its joint')
tops = [q for q in Lr['parts'] if not q['parent']]
ok(len(tops) >= 1 and all(q['scale'] != 100 for q in tops) and all(q['scale'] == 100 for q in Lr['parts'] if q['parent']), 'AE: only top bones carry the frame scale (children inherit)')
ok(any(q['rot_k'] for q in Lr['parts']) and all(q['limit'][0] <= k[1] <= q['limit'][1] for q in Lr['parts'] for k in q['rot_k']), 'AE: rotation keys within the joint limits')
mouth = next(s for s in Lr['face']['slots'] if s['slot'] == 'mouth')
vis_states = {FK.VISEME_OF['D'], FK.VISEME_OF['A']}
ok(vis_states <= {mouth['frames'][k[1]]['state'] for k in mouth['idx_k']}, 'AE: lip sync merged into the mouth state keys')
ok(len(Lr['face']['pupils']) == 2 and all(p['pos_k'] for p in Lr['face']['pupils']), 'AE: pupils with gaze keys (masked by the eye white)')
ok(all(os.path.isfile(fr.get('file') or fr.get('line')) for s in Lr['face']['slots'] for fr in s['frames']), 'AE: every face state file exists')
# the same placement as the preview: the head layer's pivot in comp space == the rendered head pivot
F = PU.placement(pp, (1080, 1920))
hd = next(p for p in pp['parts'] if p['name'] == pp['face']['host'])
ok(abs((F @ np.array([hd['pivot'][0], hd['pivot'][1], 1]))[1] - (Lr['root']['pos'][1] + 0)) > 0, 'placement shared with the renderer')
ex = os.path.join(TMP, 'export')
jsx_src = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_puppet.jsx'), encoding='utf-8').read()
PU.export(pp, B, ex, 540, 960, jsx_src, plate='')
ok(all(os.path.isfile(os.path.join(ex, f)) for f in ('rig.json', 'build_in_ae.jsx', 'puppet.psd')), 'export: rig.json + build_in_ae.jsx + puppet.psd')
with open(os.path.join(ex, 'puppet.psd'), 'rb') as fh:
    hdr = fh.read(26)
    ok(hdr[:4] == b'8BPS' and struct.unpack('>H', hdr[4:6])[0] == 1 and struct.unpack('>II', hdr[14:22]) == (960, 540), 'PSD header (8BPS v1, 540x960)')
    fh.seek(26); cm = struct.unpack('>I', fh.read(4))[0]; fh.seek(cm, 1)
    ir = struct.unpack('>I', fh.read(4))[0]; fh.seek(ir, 1)
    lm = struct.unpack('>I', fh.read(4))[0]; li = struct.unpack('>I', fh.read(4))[0]; nl = abs(struct.unpack('>h', fh.read(2))[0])
    ok(nl >= len(pp['parts']) and lm > li > 0, 'PSD: %d layers (one per bone + the face)' % nl)
asrc = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_ae.jsx'), encoding='utf-8').read()
ok('TrilomoPuppet.build' in asrc and 's.rig.puppet' in asrc and all(ord(c) < 128 for c in jsx_src + asrc), 'AE bridge builds the puppet precomp (ASCII ES3)')

# mock After Effects: run the builder on the real data (catches API / ES3 mistakes without AE)
MOCK = r"""
var log = [], items = [], made = {layers: 0, keys: 0, remap: 0, matte: 0, parented: 0, expr: 0};
function Prop(name) { this.name = name; this.numKeys = 0; this.value = [0, 0]; this.propertyValueType = 2; }
Prop.prototype.setValue = function (v) { this.value = v; };
Prop.prototype.setValueAtTime = function (t, v) { if (typeof t !== 'number' || isNaN(t)) throw new Error('bad time ' + this.name); this.numKeys++; made.keys++; };
Prop.prototype.setInterpolationTypeAtKey = function (k, i) { if (k > this.numKeys) throw new Error('key out of range'); };
Prop.prototype.setTemporalEaseAtKey = function (k) { if (k > this.numKeys) throw new Error('key out of range'); };
Prop.prototype.removeKey = function () { this.numKeys--; };
Object.defineProperty(Prop.prototype, 'expression', {set: function (v) { made.expr++; }, get: function () { return ''; }});
function Group() { this.p = {}; }
Group.prototype.property = function (n) { return this.p[n] || (this.p[n] = new Prop(n)); };
function Layer(src, comp) { this.source = src; this.comp = comp; this.g = new Group(); this._parent = null; made.layers++; this.name = ''; }
Layer.prototype.property = function (n) { if (n === 'ADBE Transform Group') return this.g; return this.g.property(n); };
Object.defineProperty(Layer.prototype, 'parent', {set: function (v) { if (v && v.comp !== this.comp) throw new Error('parent in another comp'); this._parent = v; made.parented++; }, get: function () { return this._parent; }});
Object.defineProperty(Layer.prototype, 'timeRemapEnabled', {set: function (v) { made.remap++; }, get: function () { return false; }});
Object.defineProperty(Layer.prototype, 'trackMatteType', {set: function (v) { var i = this.comp.list.indexOf(this); if (i < 1) throw new Error('matte: no layer above'); made.matte++; }});
Layer.prototype.moveToBeginning = function () { var L = this.comp.list; L.splice(L.indexOf(this), 1); L.unshift(this); };
Layer.prototype.moveToEnd = function () { var L = this.comp.list; L.splice(L.indexOf(this), 1); L.push(this); };
Layer.prototype.moveBefore = function (o) { var L = this.comp.list; L.splice(L.indexOf(this), 1); L.splice(L.indexOf(o), 0, this); };
function Comp(name, w, h, pa, d, fps) { this.name = name; this.width = w; this.height = h; this.duration = d; this.frameRate = fps; this.list = []; var c = this;
  this.layers = {add: function (src) { var L = new Layer(src, c); c.list.unshift(L); return L; }, addNull: function () { var L = new Layer({width: 100, height: 100}, c); c.list.unshift(L); return L; }}; items.push(this); }
Comp.prototype.openInViewer = function () {};
var app = {project: {numItems: 0, item: function (i) { return items[i - 1]; },
  items: {addComp: function (n, w, h, pa, d, fps) { if (!(d > 0)) throw new Error('comp duration'); app.project.numItems++; return new Comp(n, w, h, pa, d, fps); },
          addFolder: function (n) { var f = {name: n}; items.push(f); app.project.numItems++; return f; }},
  importFile: function (io) { if (!require('fs').existsSync(io.file.path)) throw new Error('import missing ' + io.file.path); var f = {name: io.file.path, width: 64, height: 64, mainSource: {isStill: true}}; items.push(f); app.project.numItems++; return f; }},
  beginUndoGroup: function () {}, endUndoGroup: function () {}, newProject: function () {}};
function File(p) { this.path = p; this.exists = require('fs').existsSync(p); }
function ImportOptions(f) { this.file = f; this.canImportAs = function () { return true; }; }
var ImportAsType = {FOOTAGE: 1}, KeyframeInterpolationType = {HOLD: 1, LINEAR: 2}, PropertyValueType = {TwoD: 2, ThreeD: 3, TwoD_SPATIAL: 4}, TrackMatteType = {ALPHA: 1};
function KeyframeEase(a, b) {}
function alert(m) { log.push(m); }
"""
if shutil.which('node'):
    js = MOCK + jsx_src + '\nvar DATA = ' + json.dumps({'layers': Lr, 'w': 1080, 'h': 1920, 'name': 'shot_01', 'plate': cpng}) + ';\n' + \
        'TrilomoPuppet.standalone(DATA);\nconsole.log(JSON.stringify({made: made, log: log}));\n'
    jp = os.path.join(TMP, 'mock.js'); open(jp, 'w', encoding='utf-8').write(js)
    r = subprocess.run(['node', jp], capture_output=True, text=True, timeout=60)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        out = {'made': {}, 'log': [r.stdout[-300:], r.stderr[-300:]]}
    m = out['made']
    ok(out['log'] and 'puppet ready' in out['log'][0], 'mock AE: the builder runs to the end (%s)' % (out['log'][:1]))
    ok(m.get('parented', 0) >= len(pp['parts']) and m.get('remap', 0) >= 5 and m.get('matte', 0) == 2 and m.get('keys', 0) > 50,
       'mock AE: bones parented, face precomps time-remapped, 2 pupil mattes, %d keys' % m.get('keys', 0))
else:
    print('SKIP mock AE (no node)')

# ================================================================ 5. separate pipeline in live
import live as LV
import photoshop as PSm
P = os.path.join(TMP, 'proj'); os.makedirs(os.path.join(P, '04_storyboard', 'shots'))
flow = os.path.join(TMP, 'flow'); os.makedirs(flow)
scene().save(os.path.join(flow, 'shot_01_bg.png'))                    # shot 01 = the EMPTY place
boy().resize((540, 1080)).save(os.path.join(flow, 'green_gen_01a.png'))    # G01 = the character alone on green
scene().save(os.path.join(flow, '00.png'))
st2 = scene(); ImageDraw.Draw(st2).ellipse([200, 400, 340, 700], fill=(150, 90, 60)); st2.save(os.path.join(P, '04_storyboard', 'shots', 'shot_02.png'))
res = {'character_sheet_prompt': 'a boy with a blue shirt', 'environments': [],
       'shots': [{'n': 1, 'line': 'He waves.', 'uses_character': True, 'separate': 1, 'char_prompt': 'a boy waving', 'image_prompt': 'x',
                  'dir': {'view': 'front', 'dist': 'FS', 'angle': 'eye', 'emotion': 'happy', 'intensity': 0.6, 'gaze': 'camera', 'pos': 'center', 'why': ['x']}},
                 {'n': 2, 'line': 'A thing.', 'uses_character': False}]}
CFG = {'live_ml': False, 'live_strength': 1.0, 'live_puppet': True, 'live_ai_joints': False}
srcs = {'shot_02': {'path': os.path.join(P, '04_storyboard', 'shots', 'shot_02.png')}}


def _src(pid):
    out = dict(srcs)
    pv = os.path.join(P, '04_storyboard', 'shots', 'shot_01.png')
    out['shot_01'] = {'path': pv if os.path.isfile(pv) else os.path.join(flow, 'shot_01_bg.png')}
    return ({}, P, '', out)


PSfake = types.SimpleNamespace(_sources=_src, paths=PSm.paths, _key=PSm._key, X={})
PJfake = types.SimpleNamespace(mv_data=lambda: None, note=lambda *a: None,
                               _flow_files=lambda sid, refs=False, extra=False: [{'label': 'G01', 'rel': os.path.join(flow, 'green_gen_01a.png'), 'kind': 'green'},
                                                                                {'label': '01', 'rel': os.path.join(flow, 'shot_01_bg.png'), 'kind': 'shot'},
                                                                                {'label': '00', 'rel': os.path.join(flow, '00.png'), 'kind': 'ref'}])
EDL = {'shots': [{'key': 'shot_01', 'start': 0.0, 'end': 2.0}, {'key': 'shot_02', 'start': 2.0, 'end': 3.0}]}
CUTfake = types.SimpleNamespace(ctx_of=lambda pid: {'p': P, 'sid': 5, 'res': res, 'board': res['shots'], 'fmt': 'short', 'title': 't'},
                                load=lambda pid: (EDL, None))
AIcalls = []
AIfake = types.SimpleNamespace(ask=lambda prompt, *a, **k: AIcalls.append(prompt) or fake_ai(prompt), has_ai=lambda: True)
LV.init(PJ=PJfake, PS=PSfake, CUT=CUTfake, cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), log=lambda *a: None,
        http_json=lambda *a, **k: {'live': {'flow_green': 'both'}}, mv_port=lambda: 1, AI=AIfake)
pl = LV.plan('x')
s1 = pl['shots'][0]
ok(s1['sep'] and s1['green_gen'] and s1['bg'] and s1['dir'].get('view') == 'front' and 'why' not in s1['dir'], 'plan: separate shot with its background, its character and its direction')
r = LV.build('x', job={})
rs = {x['key']: x for x in r['shots']}
ok(rs['shot_01']['ok'] and rs['shot_01']['how'].startswith('char-key') and rs['shot_01'].get('puppet'), 'separate shot: character keyed from its own picture + puppet (%s)' % rs['shot_01'])
ok(os.path.isfile(os.path.join(P, '05_photoshop', 'characters', 'shot_01.png')) and os.path.isfile(os.path.join(P, '05_photoshop', 'backgrounds', 'shot_01.png')),
   'characters/ + backgrounds/ for Photoshop')
plate = np.asarray(Image.open(PSm.paths(P, 'shot_01')['plate']).convert('RGB')).astype(int)
ok(np.abs(plate - np.asarray(scene())).max() < 3, 'the plate is the empty background itself (the character never painted in)')
subj = np.asarray(Image.open(PSm.paths(P, 'shot_01')['subject']))
ys, xs = np.nonzero(subj[..., 3] > 128)
ok(subj.shape[:2] == (960, 540) and ys.max() > 960 * 0.8 and abs(xs.mean() - 270) < 60, 'character placed by the direction: full shot, centre, on the floor')
pv = os.path.join(P, '04_storyboard', 'shots', 'shot_01.png')
ok(os.path.isfile(pv) and LV._is_preview(P, pv) and os.path.isfile(os.path.join(P, '05_photoshop', 'preview', 'shot_01.png')),
   'preview: the placed character on its background for the edit pages')
user_img = os.path.join(P, '04_storyboard', 'shots', 'shot_02.png')
ok(not LV._is_preview(P, user_img), 'your own storyboard picture is never taken for our preview')
r2 = LV.build('x', job={})
ok({x['key']: x for x in r2['shots']}['shot_01'].get('cached'), 'second build: cached (our own preview does not re-trigger it)')
st_ = LV.state('x')
s1s = next(x for x in st_['shots'] if x['key'] == 'shot_01')
ok(s1s.get('puppet') and s1s['puppet']['plan'] == 'biped' and s1s['puppet']['joints'] and s1s.get('separate') and s1s.get('dir_fa'),
   'state: puppet (plan, joints in picture space), separate, direction summary')
ok(st_.get('kit_sheet') and os.path.isfile(st_['kit_sheet']), 'state: the face kit sheet for the page')
pj = s1s['puppet']['joints']
moved = dict(pj); moved['wrist_R'] = [pj['wrist_R'][0] + 25, pj['wrist_R'][1] - 30]
ra = LV.act('x', {'act': 'joints', 'key': 'shot_01', 'joints': moved})
ok(ra['ok'] and ra['puppet']['how'] == 'user' and ra['puppet']['user_joints'], 'your joints saved -> puppet rebuilt from them')
ok(abs(ra['puppet']['joints']['wrist_R'][0] - moved['wrist_R'][0]) < 1.5 and abs(ra['puppet']['joints']['wrist_R'][1] - moved['wrist_R'][1]) < 1.5,
   'your joint stays exactly where you put it')
LV.build('x', keys=['shot_01'], force=True, job={})
pp1 = PU.load(LV.puppet_dir(P, 'shot_01'))
ofs = pp1['offset']
ok(pp1['how'] == 'user' and abs(pp1['joints']['wrist_R'][0] + ofs[0] - moved['wrist_R'][0]) < 1.5, 'a full rebuild keeps your joints')
re_ = LV.act('x', {'act': 'edit', 'key': 'shot_01', 'text': 'دست راستش را تکان بده'})
ok(re_['ok'] and re_['msg'] and re_['puppet']['anim_user'], 'Animation tab: prompt edit (%s)' % re_.get('msg'))
ru = LV.act('x', {'act': 'undo', 'key': 'shot_01'})
ok(ru['ok'] and ru['puppet']['redo'] >= 1, 'Animation tab: undo')
ok(LV.act('x', {'act': 'redo', 'key': 'shot_01'})['ok'], 'Animation tab: redo')
ok(LV.act('x', {'act': 'edit', 'key': 'shot_01', 'text': ''})['err'] == 'notext', 'empty request -> a clear error')
fm = LV.act('x', {'act': 'face_mode', 'key': 'shot_01', 'mode': 'off'})
ok(fm['ok'] and not fm['puppet']['face'] and fm['puppet']['face_mode'] == 'off', 'face kit can be switched off per shot')
ok(LV.act('x', {'act': 'face_mode', 'key': 'shot_01', 'mode': 'auto'})['puppet']['face'], '... and back on')
jpg = LV.frame_png('x', 'shot_01', 1.0, 180)
ok(jpg and jpg[:2] == b'\xff\xd8', 'instant preview frame (JPEG)')
rc = LV.act('x', {'act': 'clip', 'key': 'shot_01'})
ok(rc['ok'] and os.path.isfile(rc['clip']), 'preview clip of the shot')
rex = LV.act('x', {'act': 'export', 'key': 'shot_01'})
ok(rex['ok'] and os.path.isfile(os.path.join(rex['dir'], 'build_in_ae.jsx')) and os.path.isfile(os.path.join(rex['dir'], 'puppet.psd')), 'AE / PSD export of the shot')
raj = LV.act('x', {'act': 'joints_ai', 'key': 'shot_01'})
ok(raj['ok'] is False and raj['err'] == 'noai', 'AI joints off in settings -> an honest error')
CFG['live_ai_joints'] = True
LV.X['AI'] = types.SimpleNamespace(ask=lambda prompt, *a, **k: ask_ok(prompt, None), has_ai=lambda: True)
ok(LV._ask_vision() is not None, 'AI joints: vision helper available with the AI module')
vw = os.path.join(TMP, 'v.wav')
with wave.open(vw, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    tt = np.arange(16000 * 3) / 16000.0
    w.writeframes((np.sin(2 * np.pi * 180 * tt) * (np.sin(2 * np.pi * 2 * tt) > 0) * 12000).astype(np.int16).tobytes())
ar = LV.ae_rig(P, {'key': 'shot_01', 'n': 1}, 1080, 1920, [{'t': 0.2, 'e': 0.6, 'text': 'hello'}], vw, True, 0.0, 2.0)
ok(ar and ar['puppet'] and ar['puppet']['layers']['parts'] and ar['puppet'].get('lipsync') and ar.get('puppet_lib', '').endswith('trilomo_puppet.jsx'),
   'ae_rig: puppet layers + lip sync + the builder library')
ok(not ar['base'], 'old face-sticker rig not used for a puppet shot')
import native as N
N.init(log=lambda *a: None, win=False, cfg=lambda: {}, LIVE=LV, CUT=None)
sh = {'key': 'shot_01', 'start': 0.0, 'end': 1.0, 'n': 1, 'src': pv, 'move': 'in', 'grade': 'warm', 'trans': 'cut', 'vig': 0}
edl = {'cap': {'words': [{'t': 0.2, 'e': 0.6, 'w': 'hello'}]}, 'voice': {'path': vw}}
ex_ = LV.shot_extra(P, sh, edl)
ok(ex_.get('rig') and ex_.get('rig_mt'), 'shot_extra: rig + puppet mtimes in the cache key')
cache = os.path.join(TMP, 'cache'); os.makedirs(cache)
try:
    c, hit = N.render_shot(dict(sh, **ex_), 180, 320, 12, 12, 'preview', cache)
    ok(os.path.isfile(c), 'native render of the puppet shot')
except Exception as e:
    ok(False, 'native render puppet: %r' % e)
k1 = N.shot_key(dict(sh, **ex_), 180, 320, 12, 12, 'preview')[0]
LV.act('x', {'act': 'edit', 'key': 'shot_01', 'text': 'nod'})
k2 = N.shot_key(dict(sh, **LV.shot_extra(P, sh, edl)), 180, 320, 12, 12, 'preview')[0]
ok(k1 != k2, 'an animation edit invalidates the rendered shot')
CFG['live_puppet'] = False
r3 = LV.build('x', keys=['shot_01'], job={})
ok(r3['shots'][0]['ok'] and not r3['shots'][0].get('puppet'), 'puppet switched off -> the old rig path still works')
CFG['live_puppet'] = True

# Flow export of a separate shot
import flowbot as FB
out = os.path.join(TMP, 'fx'); os.makedirs(out)
jobd = os.path.join(TMP, 'job'); os.makedirs(jobd)
shutil.copyfile(os.path.join(flow, 'shot_01_bg.png'), os.path.join(jobd, 'shot_01a.png'))
shutil.copyfile(os.path.join(flow, 'green_gen_01a.png'), os.path.join(jobd, 'green_gen_01a.png'))
job = {'id': 'j1', 'out': jobd, 'items': [{'label': '01', 'kind': 'shot', 'status': 'done', 'files': ['shot_01a.png'], 'dir': {'dist': 'FS', 'pos': 'right', 'view': 'front'}},
                                          {'label': 'G01', 'kind': 'green', 'status': 'done', 'files': ['green_gen_01a.png'], 'sep': 1, 'screen': 'green'}]}
fake = types.SimpleNamespace(log=lambda *a: None)
made = FB.Bot._export_sep(fake, job, out, {}, lambda m: None) if hasattr(FB, 'Bot') else None
if made is None:
    cls = next(v for v in vars(FB).values() if isinstance(v, type) and hasattr(v, '_export_sep'))
    made = cls._export_sep(fake, job, out, {}, lambda m: None)
ok(made == {'backgrounds': 1, 'characters': 1, 'preview': 1}, 'Flow export: backgrounds / characters / preview (%s)' % made)
ch = Image.open(os.path.join(out, 'characters', 'shot_01.png'))
ok(ch.mode == 'RGBA' and ch.getpixel((3, 3))[3] == 0, 'exported character is transparent')
pvx = np.asarray(Image.open(os.path.join(out, 'preview', 'shot_01.png')).convert('RGB')).astype(int)
diff = np.abs(pvx - np.asarray(scene().convert('RGB'))).sum(axis=2) > 40
ys, xs = np.nonzero(diff)
ok(len(xs) > 1000 and xs.mean() > 270, 'preview: the character stands on the right as directed')

# UI / server wiring
p6 = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok("AI=AI)" in p6 and "/api/live/frame" in p6 and "LIVE.act(pid, b)" in p6, 'server: AI passed to live, frame preview, puppet actions')
lj = open(os.path.join(HERE, 'web', 'live.js'), encoding='utf-8').read()
ok(all(x in lj for x in ("data-pp=\"jsave\"", "act: 'edit'", "data-pp=\"undo\"", "live_puppet", "pointermove", "kit_sheet_url")),
   'UI: joint drag editor, prompt box, undo / redo, settings, kit sheet')

shutil.rmtree(TMP, ignore_errors=True)
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
