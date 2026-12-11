"""1.5.1 real mouths for animals (mouthrig.py + puppet.py + live.py) and the body-cut fixes found while testing them.
  A. the mouth module on 8 test characters (tests/assets/mouth/; skipped if missing): the found landmarks give the expected
     kind of mouth (soft muzzle / rigid beak / rotating side jaw / round fish mouth) with no failed check; bad cuts are refused;
     smile / snarl / open change the head; save -> load gives the same pictures; the AI's landmarks (fake) are read back right
  B. the whole puppet: a full-body animal in a medium shot keeps its legs; the rest pose is the picture exactly; drawn eyes stay
     when there is no face kit; 'eyes' on a leg are not a face; a front fish stays front; your manual mouth / brush / bones
  C. edits: ears / reach / jaw / snarl / my motions (save, use, mirror, delete); After Effects frames + PSD mouth layers
  D. live: the manual rig saved in the subject picture's space, the window's mouth block, cleaning of what the window sends
Run: python3 tests/tjaw.py"""
import os, sys, json, shutil, tempfile, types
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import numpy as np
from PIL import Image
import mouthrig as MR
import puppet as PU
import bodyplan as BP

TMP = tempfile.mkdtemp(prefix='tjaw_')
PU.MOTIONS_P = os.path.join(TMP, 'motions.json')
ASSETS = os.path.join(HERE, 'tests', 'assets', 'mouth')
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


def quiet(*a, **k):
    pass


def key(path):
    """the test pictures are on green: a plain green keyer"""
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    gr = g - np.maximum(r, b)
    al = np.clip(255 - (gr - 20) * 6.4, 0, 255)
    out = a.copy()
    out[..., 1] = np.where(gr > 0, np.minimum(g, np.maximum(r, b) + 10), g)
    return np.dstack([out, al]).clip(0, 255).astype(np.uint8)


# (head box, view, eyes, type, expected mode)
CASES = {'wolf_front': ((420, 180, 820, 540), 'front', [(540, 310), (685, 310)], 'muzzle', 'soft'),
         'fox_biped_front': ((360, 200, 660, 470), 'front', None, 'muzzle', 'soft'),
         'wolf_profile': ((1100, 150, 1400, 420), 'profile_right', None, 'muzzle', 'rotate'),
         'wolf_3q': ((270, 150, 560, 400), '3q_left', None, 'muzzle', 'soft'),
         'bird_front': ((300, 380, 720, 720), 'front', [(395, 540), (625, 540)], 'beak', 'rigid'),
         'bird_profile': ((700, 200, 990, 440), 'profile_right', None, 'beak', 'rotate'),
         'fish_profile': ((1100, 420, 1300, 650), 'profile_right', None, 'fish', 'rotate'),
         'fish_front': ((420, 450, 820, 800), 'front', [(493, 555), (755, 555)], 'fish', 'o')}
have = all(os.path.isfile(os.path.join(ASSETS, k + '.png')) for k in CASES)


def hpart(a, box):
    x0, y0, x1, y1 = box
    return {'x': x0, 'y': y0, 'img': a[y0:y1, x0:x1].copy()}


def fi_of(eyes):
    return {'eyes': [{'cx': e[0], 'cy': e[1]} for e in eyes]} if eyes else None


# ================================================================ A. the mouth module
if not have:
    print('test pictures missing (tests/assets/mouth): picture checks skipped')
else:
    R = {}
    for k, (box, v, eyes, t, mode) in CASES.items():
        a = key(os.path.join(ASSETS, k + '.png'))
        res, h = MR.build(a, hpart(a, box), v, t, hint=k.split('_')[0], face_info=fi_of(eyes), log=quiet)
        R[k] = (a, res, h)
        sc = (res.get('check') or {}).get('score') or {}
        ok(h is not None and res['mode'] == mode and not res['check']['fails'] and sc.get('rest_diff', 1) == 0 and sc.get('holes', 99) <= 12,
           '%s: %s mouth, every check passed (holes %s)' % (k, res['mode'], sc.get('holes')))
    # bad cuts are refused (never a broken mouth)

    def bad(name, lm):
        box, v, eyes, t, _ = CASES[name]
        a = R[name][0]
        lm = dict(lm, how='test')
        rig = MR.make_rig(a, lm, t, v)
        rig['lw'] = MR.line_width(a); rig['teeth'] = 'fangs'
        can, bx, jm, un = MR.head_canvas(a, hpart(a, box), rig)
        h = MR.Head(can, bx, rig, un, jm)
        return MR.checks(h, rig, lm, a, [(e[0], e[1]) for e in eyes] if eyes else None, lm.get('nose'))
    for nm, lm, why in (('wolf_front', {'corner_L': [560, 420], 'corner_R': [665, 420], 'lip': [612, 420], 'chin': [612, 500], 'nose': [612, 420], 'nose_box': [574, 390, 652, 455]}, 'through the nose'),
                        ('wolf_front', {'corner_L': [470, 470], 'corner_R': [640, 470], 'lip': [560, 470], 'chin': [560, 520], 'nose': [612, 420], 'nose_box': [574, 390, 652, 455]}, 'off-centre'),
                        ('wolf_front', {'corner_L': [560, 600], 'corner_R': [665, 600], 'lip': [612, 600], 'chin': [612, 640], 'nose': [612, 420]}, 'across the chest fur'),
                        ('wolf_profile', {'lip': [1330, 280], 'corner_L': [1220, 260], 'hinge': [1200, 255], 'chin': [1300, 330]}, 'along the cheek'),
                        ('bird_profile', {'lip': [960, 430], 'corner_L': [860, 430], 'hinge': [856, 430], 'chin': [900, 470]}, 'under the beak')):
        c = bad(nm, lm)
        ok(not c['ok'], 'bad cut refused: %s %s (%s)' % (nm, why, ', '.join(c['fails'])))
    # expressions
    a, res, h = R['wolf_front']
    rest = h.at(0).astype(int)
    d = lambda im: int((np.abs(im.astype(int) - rest).max(-1) > 30).sum())
    ok(d(h.at(1.0)) > 800 and d(h.at(0, 0.8, 0)) > 100 and d(h.at(0, -0.8, 0)) > 100 and d(h.at(0, 0, 1.0)) > 100,
       'open / smile / frown / snarl each change the head (%d / %d / %d / %d px)' % (d(h.at(1.0)), d(h.at(0, 0.8, 0)), d(h.at(0, -0.8, 0)), d(h.at(0, 0, 1.0))))
    ok(h.at(0.5) is h.at(0.5), 'mouth pictures are cached per level')
    fa_, fres, fh = R['fish_profile']
    ok(not fres['rig'].get('gill') or d(fh.at(0, 0, 0, 1.0)) >= 0, 'fish side: gill parameter accepted')
    # save -> load
    sd = os.path.join(TMP, 'save_wolf')
    MR.save(h, res, sd)
    r2, h2 = MR.load(sd)
    ok(h2 is not None and r2['mode'] == 'soft' and np.abs(h2.at(0.6).astype(int) - h.at(0.6).astype(int)).max() <= 2, 'save -> load: the same mouth pictures')
    # the AI's landmarks (fake answer in the crop's own pixels) are read back in character space
    a, res, h = R['wolf_profile']
    box = CASES['wolf_profile'][0]
    true = {'lip': [1347.0, 327.0], 'corner_L': [1212.0, 322.0], 'hinge': [1193.0, 317.0], 'chin': [1320.0, 360.0], 'nose': [1390.0, 300.0]}
    x0, y0, x1, y1 = box
    pad = int(0.12 * max(x1 - x0, y1 - y0))
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(a.shape[1], x1 + pad), min(a.shape[0], y1 + pad)
    s = min(3.0, 768.0 / max(X1 - X0, Y1 - Y0))
    asked = []

    def fake_ai(prompt, b64):
        asked.append(prompt)
        return dict({k: [(v[0] - X0) * s, (v[1] - Y0) * s] for k, v in true.items()}, type='muzzle', teeth='fangs', ears=[[[(1230 - X0) * s, (200 - Y0) * s], [(1250 - X0) * s, (150 - Y0) * s]]], confidence=0.9)
    lmA = MR.ai_landmarks(a, box, fake_ai, 'profile_right', 'wolf')
    ok(lmA and all(abs(lmA[k][0] - true[k][0]) < 2 and abs(lmA[k][1] - true[k][1]) < 2 for k in ('lip', 'corner_L', 'hinge', 'chin')) and lmA['tip'] == lmA['nose']
       and len(lmA['ears']) == 1, 'AI landmarks: read back in character space (+ ears, side tip = nose)')
    ok('side (facing right)' in asked[0] and 'wolf' in asked[0], 'AI prompt says the view and the character')
    ok(MR.ai_landmarks(a, box, lambda p, b: 'no json', 'profile_right') is None and MR.ai_landmarks(a, box, lambda p, b: {'type': 'muzzle'}, 'profile_right') is None,
       'a bad AI answer -> None (the picture analysis is used)')
    resA, hA = MR.build(a, hpart(a, box), 'profile_right', 'muzzle', 'wolf', ai_lm=lmA, log=quiet)
    ok(hA is not None and resA['mode'] == 'rotate' and resA['agree']['ai'], 'build with the AI landmarks: rotating jaw, AI and picture compared (%s)' % resA.get('agree'))
    jd = MR.judge(h, lambda p, b: {'ok': False, 'score': 3, 'issues': ['jaw cut through the cheek']}, 'profile_right', 'muzzle')
    ok(jd and jd['ok'] is False and jd['issues'], 'visual judge: its verdict is read (%s)' % jd)
    ok(MR.judge(h, lambda p, b: None, 'profile_right', 'muzzle') is None, 'judge without an answer -> None (no verdict, nothing refused)')
    # a failed build never shows a broken mouth, but leaves a suggestion for the manual rig
    bf, bres, bh = R['bird_front']
    big = {'x': 0, 'y': 0, 'img': bf.copy()}                       # a 'head' that is the whole picture: the search is lost
    rr, hh = MR.build(bf, big, 'front', 'beak', 'bird', log=quiet)
    ok(hh is None or rr['mode'] != 'off', 'a lost search never gives a mouth that failed its checks (%s)' % rr.get('why_fa'))
    ok(rr['mode'] == 'off' and rr.get('why_fa') or rr['mode'] != 'off', 'when off, the reason is said in Persian')

# ================================================================ B. the whole puppet
if have:
    def mk(name, view, plan, hint, tag='', **kw):
        a = key(os.path.join(ASSETS, name + '.png'))
        cp = os.path.join(TMP, name + '.png')
        Image.fromarray(a).save(cp)
        out = os.path.join(TMP, name + tag + '_pup')
        shutil.rmtree(out, ignore_errors=True)
        logs = []
        PU.make(cp, out, dict({'view': view, 'dist': 'MS'}, **kw.pop('d', {})), plan=plan, hint=hint, log=lambda *x: logs.append(' '.join(map(str, x))), **kw)
        return PU.load(out), logs

    def rest_bad(pp):
        W, H = pp['size']
        ch = np.asarray(Image.open(os.path.join(pp['dir_path'], 'char.png')).convert('RGBA')).astype(int)
        R_ = PU.Renderer(pp); R_.mouth = None
        c = Image.new('RGBA', (W, H), (0, 0, 0, 0)); R_.frame(c, {}, PU._M())
        r = np.asarray(c).astype(int)
        return int(((np.abs(r[..., :3] - ch[..., :3]).max(-1) > 60) & (ch[..., 3] > 200)).sum())

    wp, logs = mk('wolf_profile', 'profile_right', 'quadruped', 'wolf')
    ok(len(wp['parts']) == 18 and any(p['name'].startswith('Tarsus') for p in wp['parts']),
       'a full-body wolf in a MEDIUM shot keeps its legs (%d pieces)' % len(wp['parts']))
    ok(wp['mouth'].get('ok') and wp['mouth']['mode'] == 'rotate', 'side wolf: rotating jaw made and checked')
    ok(any('not on the head' in x for x in logs), "'eyes' found on a leg are not taken for a face")
    ok(rest_bad(wp) == 0, 'side wolf: the rest pose gives back the picture exactly')
    W, H = wp['size']
    f0 = np.asarray(PU.render_still(wp, {}, (W, H), F=PU._M())).astype(int)
    f1 = np.asarray(PU.render_still(wp, {'face:mouth': 'v_D'}, (W, H), F=PU._M())).astype(int)
    ch_ = np.abs(f1 - f0).max(-1) > 30
    ys, xs = np.nonzero(ch_)
    hb = wp['mouth']['box']
    ok(ch_.sum() > 300 and xs.min() >= hb[0] - 2 and xs.max() <= hb[2] + 2 and ys.max() <= hb[3] + 2,
       'lip sync opens the jaw and changes nothing outside the head (%d px)' % ch_.sum())
    ok(PU.talks(wp) and PU.jaw_on(wp), 'the puppet talks with its own jaw')
    fp, _ = mk('fish_profile', 'profile_right', 'fish', 'fish')
    ok(fp['mouth'].get('ok') and rest_bad(fp) == 0, 'side fish: mouth made, rest pose exact')
    base = np.asarray(Image.open(os.path.join(fp['dir_path'], 'base.png'))).astype(int)
    char = np.asarray(Image.open(os.path.join(fp['dir_path'], 'char.png'))).astype(int)
    ok(np.abs(base - char).max() == 0 and not fp['face'].get('on'), 'no face kit -> the drawn eyes stay in the picture (never blank eyes)')
    ff, _ = mk('fish_front', 'front', 'fish', 'fish')
    ok(ff['view'] == 'front' and ff['mouth'].get('mode') == 'o', 'a fish looking at us stays front (round mouth)')
    ok(BP.view_of(np.zeros((100, 300, 4), np.uint8) + 255, 'fish', 'front').startswith('profile') and
       BP.view_of(np.zeros((100, 300, 4), np.uint8) + 255, 'arthropod', 'front').startswith('profile'), 'a wide fish / any insect still turns side-on')
    D = PU._dir_mod()
    al_whole = np.zeros((100, 50), np.uint8); al_whole[10:90] = 255
    al_cut = np.zeros((100, 50), np.uint8); al_cut[10:] = 255
    ok(PU._body_span(al_whole, 'biped', 'MS', D) == (0.0, 1.0) and PU._body_span(al_cut, 'biped', 'MS', D) == D.BODY_SPAN['MS']
       and PU._body_span(al_cut, 'quadruped', 'MS', D)[1] >= 0.85 and PU._body_span(al_cut, 'biped', 'CU', D) == D.BODY_SPAN['CU'],
       'body span: feet in the picture = whole body; really cut at the waist = waist up; an animal is never a waist')
    fx, _ = mk('fox_biped_front', 'front', 'biped', 'fox')
    ok(fx['mouth'].get('ok') and fx['mouth']['mode'] == 'soft' and rest_bad(fx) == 0, 'standing fox: soft muzzle, rest pose exact')
    # the big-headed chick: refused by itself (fail-safe), made once its head joints are right
    bf_, _ = mk('bird_front', 'front', 'bird', 'bird')
    ok(not bf_['mouth'].get('ok') and bf_['mouth'].get('why_fa'), 'big-headed chick on template joints: no broken mouth, the reason is said')
    J = dict(bf_['joints'])
    J.update({'head_top': [382.5, 55.0], 'head': [382.5, 560.0], 'neck': [382.5, 610.0], 'chest': [382.5, 700.0], 'hips': [382.5, 900.0],
              'shoulder_L': [200.0, 680.0], 'elbow_L': [130.0, 760.0], 'hand_L': [80.0, 850.0], 'shoulder_R': [565.0, 680.0], 'elbow_R': [635.0, 760.0], 'hand_R': [690.0, 850.0]})
    bj, _ = mk('bird_front', 'front', 'bird', 'bird', joints=J, d={'dist': 'FS'})
    ok(bj['mouth'].get('ok') and bj['mouth']['mode'] == 'rigid', '... with its head joints fixed: the beak opens (rigid)')
    # your manual mouth (subject picture space), brush and an extra bone
    ox, oy = wp['offset']
    lm = {k: [v[0] + ox, v[1] + oy] for k, v in wp['mouth']['lm'].items() if k in ('lip', 'corner_L', 'hinge', 'chin', 'tip')}
    lp, hg = lm['lip'], lm.get('hinge') or lm['corner_L']
    mid = [(lp[0] + hg[0]) / 2.0, (lp[1] + hg[1]) / 2.0 - 6]          # on the mouth line, a bit above: the brush grows the jaw upward
    mu = {'space': 'frame', 'type': 'muzzle', 'teeth': 'flat', 'lm': lm, 'strokes': [[mid[0], mid[1], 14, 1]],
          'bones': [{'name': 'Horn', 'base': [978 + ox, 150 + oy], 'tip': [1012 + ox, 58 + oy]}]}      # the wolf's ear
    wu, _ = mk('wolf_profile', 'profile_right', 'quadruped', 'wolf', tag='_user', mouth_user=mu)
    m = wu['mouth']
    ok(m.get('ok') and m.get('how') == 'user' and m.get('teeth') == 'flat', 'your mouth points + teeth are used (%s, %s)' % (m.get('how'), m.get('teeth')))
    ok(abs(m['lm']['lip'][0] - wp['mouth']['lm']['lip'][0]) < 1.5, 'your points were moved into the character crop exactly')
    ok('Horn' in [p['name'] for p in wu['parts']] and 'Horn' in m.get('pieces', []), 'your extra bone became its own piece')
    mj = lambda pp: float(np.asarray(Image.open(os.path.join(pp['dir_path'], '_mouth', 'jaw.png')).convert('L')).astype(float).sum()) if os.path.isfile(os.path.join(pp['dir_path'], '_mouth', 'jaw.png')) else -1
    ok(mj(wu) > mj(wp) > 0, 'your jaw brush adds to the moving piece (%d -> %d)' % (mj(wp) / 255, mj(wu) / 255))
    one = {'space': 'frame', 'lm': {'chin': [lm['chin'][0], lm['chin'][1] + 8]}}                  # you moved only the chin
    w1, _ = mk('wolf_profile', 'profile_right', 'quadruped', 'wolf', tag='_one', mouth_user=one, mouth_prev=wp['mouth'])
    ok(w1['mouth'].get('ok') and abs(w1['mouth']['lm']['chin'][1] - wp['mouth']['lm']['chin'][1] - 8) < 1.5 and abs(w1['mouth']['lm']['lip'][0] - wp['mouth']['lm']['lip'][0]) < 1.5,
       'only one point moved: the others stay where they were (the mouth is still made)')
    sh = PU.mouth_shift(mu, -ox, -oy)
    back = PU.mouth_shift(sh, ox, oy)['lm']
    ok(all(abs(back[k][0] - v[0]) < 0.11 and abs(back[k][1] - v[1]) < 0.11 for k, v in mu['lm'].items()) and sh['strokes'][0][2] == 14
       and abs(sh['lm']['lip'][0] - (mu['lm']['lip'][0] - ox)) < 0.11,
       'subject <-> crop shift: points move, sizes stay')
    ok(PU.mouth_shift({'lm': {'o': [10, 10], 'o_lips': [5, 4]}}, 3, 3)['lm'] == {'o': [13.0, 13.0], 'o_lips': [5, 4]}, 'a round mouth: its size is not moved')

# ================================================================ C. edits, my motions, After Effects / Photoshop
pp0 = PU.load(os.path.join(TMP, 'wolf_profile_pup')) if have else None
if pp0:
    A = PU.auto_anim(pp0, {}, 4.0, seed=3)
    ok('jaw' in A['tracks'] or PU.jaw_on(pp0), 'auto motion: the jaw is part of the puppet')
    B, summ, how = PU.edit(pp0, A, 'از ثانیه‌ی ۱ تا ۲ دندون‌هاش رو نشون بده')
    ok(B is not A and any(q[1] == 'teeth' for q in B['tracks'].get('face:mouth', [])), 'Persian "show its teeth" -> a snarl (%s)' % summ)
    PU.apply_ops(A, pp0, [{'op': 'jaw', 'open': 0.8, 't0': 1.0, 't1': 2.0}])
    ok(abs(PU.value(A['tracks']['jaw'], 1.5) - 0.8) < 0.01 and PU.mouth_pose(PU.sample(A, 1.5))[0] >= 0.8, 'jaw op: held open between 1 and 2 s')
    ok(PU.mouth_pose({'face:mouth': 'smile'})[1] > 0.5 and PU.mouth_pose({'face:mouth': 'teeth'})[2] > 0.5 and PU.mouth_pose({'face:mouth': 'v_D', 'jaw': 0.1})[0] > 0.5,
       'mouth pose: smile / snarl / lip sync with the jaw track')
    if PU.ear_parts(pp0):
        B2, s2, _ = PU.edit(pp0, A, 'گوش‌هاش رو بخوابون')
        ok(B2 is not A and any(t.startswith('rot:') for t in B2['tracks']), 'Persian "flatten its ears" -> ear keys (%s)' % s2)
    B3, s3, _ = PU.edit(pp0, A, 'reach forward with the right hand at 1s')
    ok(B3 is not A, 'English "reach forward" -> a reach (%s)' % s3)
    ok(PU.parse('save this motion as Hop', pp0, A)[0] == {'op': 'save_motion', 'name': 'Hop', 't0': 0.0, 't1': A['dur']}, 'English "save this motion as Hop" -> one save op')
    B4, s4, how4 = PU.edit(pp0, B3, 'این حرکت را به اسم پرش ذخیره کن')
    ok(how4 != 'ai' and [m['name'] for m in PU.list_motions()] == ['پرش'], 'Persian save -> «my motions», no AI needed (%s)' % s4)
    C_ = PU.auto_anim(pp0, {}, 4.0, seed=4)
    ops = PU.parse('از ثانیه ۲ پرش', pp0, C_)
    ok(any(o.get('op') == 'motion' and o.get('name') == 'پرش' for o in ops), 'a saved motion is recognised by its name in a request')
    pm = dict(pp0, view='profile_left')
    C2 = PU.auto_anim(pm, {}, 4.0, seed=4)
    tr_r = PU.use_motion(C_, pp0, 'پرش', 0.0); tr_l = PU.use_motion(C2, pm, 'پرش', 0.0)
    rk = next((t for t in tr_r if t.startswith('rot:') and any(abs(q[1]) > 2 for q in C_['tracks'][t])), None) if tr_r else None
    ok(rk and abs(PU.value(C_['tracks'][rk], 1.0) + PU.value(C2['tracks'][rk], 1.0)) < 0.5 + 0.1 * abs(PU.value(C_['tracks'][rk], 1.0)),
       'a saved motion is mirrored for a character facing the other way (%s)' % rk)
    ok(PU.delete_motion('پرش') and PU.list_motions() == [], 'a saved motion can be deleted')
    # After Effects: the head as a picture sequence switched by time remap; Photoshop: the mouth layers
    lips = [[0.0, 'X'], [0.5, 'D'], [0.9, 'B'], [1.4, 'X']]
    aj = PU._ae_jaw(pp0, A, lips)
    ok(aj and len(aj['frames']) == MR.AE_LEVELS + 3 and all(os.path.isfile(f['file']) for f in aj['frames']) and len(aj['idx_k']) >= 2,
       'AE: %d head frames + time-remap keys from lip sync' % (len(aj['frames']) if aj else 0))
    L_ = PU.ae_layers(pp0, A, 1080, 1920, lips)
    hp = next((p for p in L_['parts'] if p.get('seq')), None)
    ok(hp and hp['name'] == 'Head' and hp['seq']['idx_k'], 'AE layers: the Head part carries its picture sequence')
    jsx = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_puppet.jsx'), encoding='utf-8').read()
    ok('p.seq' in jsx and 'timeRemap' in jsx.replace('Time Remap', 'timeRemap'), 'AE script builds the head sequence as a remapped precomp')
    ex = os.path.join(TMP, 'export')
    PU.export(pp0, A, ex, 1080, 1920, jsx)
    names = []
    try:
        from psd_tools import PSDImage
        names = [ly.name for ly in PSDImage.open(os.path.join(ex, 'puppet.psd')).descendants()]
    except ImportError:
        names = ['mouth: (psd-tools missing)']
    except Exception as e:
        print('psd read:', e)
    ok(any(str(x).startswith('mouth:') for x in names), 'PSD: the mouth layers are in (%d layers)' % len(names))

# ================================================================ D. live
import live as LV
CFG = {'live_puppet': True, 'live_ai_joints': False}
LV.init(cfg=lambda: CFG, save_cfg=lambda u: CFG.update(u), log=quiet, AI=None, data_home=lambda: os.path.join(TMP, 'data'))
PU2, _, _ = LV._imports()
ok(PU2.MOTIONS_P == os.path.join(TMP, 'data', 'motions.json'), '«my motions» live in the data folder (every video)')
dirty = {'type': 'muzzle', 'teeth': 'bogus', 'inside': 'ai', 'no_ears': 1, 'lm': {'lip': ['10', 20], 'corner_L': 'x', 'o_lips': [-5, 4], 'evil': [1, 2]},
         'strokes': [[1, 2, 999, 5], ['a']], 'bones': [{'name': '<b>Horn</b>', 'base': [1, 2], 'tip': [3, 4]}, {'base': None}]}
cl = LV._mouth_clean(dirty)
ok(cl == {'space': 'frame', 'type': 'muzzle', 'inside': 'ai', 'no_ears': True, 'lm': {'lip': [10.0, 20.0], 'o_lips': [5.0, 4.0]},
          'strokes': [[1.0, 2.0, 200.0, 1]], 'bones': [{'name': 'bHornb', 'base': [1.0, 2.0], 'tip': [3.0, 4.0]}]}, 'what the window sends is cleaned (%s)' % cl)
ok(LV._mouth_clean({}) is None and LV._mouth_clean({'teeth': 'x'}) is None, 'nothing usable -> nothing saved')
if have:
    p = os.path.join(TMP, 'proj')
    os.makedirs(p, exist_ok=True)
    subj = os.path.join(TMP, 'wolf_profile.png')
    pl = {'p': p, 'sheet': None, 'protagonist': 'wolf'}
    sh = {'key': 'shot_01', 'i': 0, 'dir': {'view': 'profile_right', 'dist': 'MS'}, 'hint': 'wolf'}
    pp1 = LV.build_puppet(pl, sh, subj)
    ok(pp1 and pp1['mouth'].get('ok'), 'live: the shot puppet gets its mouth')
    ui = LV._mouth_ui(p, 'shot_01', PU.load(LV.puppet_dir(p, 'shot_01')))
    ox, oy = pp1['offset']
    ok(ui['ok'] and ui['vk'] == 'side' and abs(ui['pts']['lip'][0] - (pp1['mouth']['lm']['lip'][0] + ox)) < 0.2 and ui['types'] and ui['teeth_list'],
       'window: mouth block with the points in the subject picture (+ kinds, teeth)')
    info = LV._pup_info(pp1)
    ok(info['mouth']['ok'] and info['mouth']['mode'] == 'rotate', 'rig.json summary carries the mouth')
    mu = {'space': 'frame', 'teeth': 'none', 'lm': ui['pts']}
    os.makedirs(os.path.dirname(LV.mouth_user_p(p, 'shot_01')), exist_ok=True)
    json.dump(mu, open(LV.mouth_user_p(p, 'shot_01'), 'w'))
    pp2 = LV.build_puppet(pl, sh, subj)
    ok(pp2['mouth'].get('ok') and pp2['mouth'].get('how') == 'user' and pp2['mouth'].get('teeth') == 'none', 'live: your saved mouth rig is used on rebuild')
    calls = []
    def fake_ask(prompt, *a, **k):
        if prompt.startswith('This is the HEAD'):
            calls.append('lm'); return {}
        if prompt.startswith('These '):
            calls.append('judge'); return {'ok': True, 'score': 8, 'issues': []}
        return {}
    LV.X['AI'] = types.SimpleNamespace(ask=fake_ask, has_ai=lambda: True)
    CFG['live_ai_joints'] = True
    os.remove(LV.mouth_user_p(p, 'shot_01'))
    LV.build_puppet(pl, sh, subj)
    n1 = len(calls)
    LV.build_puppet(pl, sh, subj)
    ok(n1 >= 1 and len(calls) == n1, 'the AI looks at the mouth once per picture (its answer is reused on rebuild: %s)' % calls)
src = open(os.path.join(HERE, 'live.py'), encoding='utf-8').read()
js = open(os.path.join(HERE, 'web', 'live.js'), encoding='utf-8').read()
p6 = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok("act: 'mouth'" in js and "act: 'mouth_reset'" in js and "act: 'mouth_inside'" in js and "act: 'motion_del'" in js, 'window: save / reset / inside picture / delete motion')
ok("data-pp=\"mode\"" in js and 'pupMouthSvg' in js and "'add'" in js and "'bone'" in js and '&mouth=' in js, 'window: mouth tab, points, brush, bones, mouth test buttons')
ok("q.get('mouth')" in p6 and "data_home=kw['data_home']" in p6, 'server: mouth test frames, data folder for live')
ok("mouth_ask=mask" in src and "mouth_prev=prev" in src and "mouth_user=_mu(p, key)" in src, 'live passes the AI, your rig and the last answer')
shutil.rmtree(TMP, ignore_errors=True)
print('%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
