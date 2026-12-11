"""1.3.5/1.3.6: the Narrator's hand (HAND: lines -> cues -> native render / AE keys / Premiere clips) and Lumo's character whitelist."""
import os, sys, json, math, tempfile, re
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


import hand as H
H.CACHE = os.path.join(TMP, 'hand')
cat = H.catalog()
ok(len(cat) >= 9, 'hand catalogue: %d poses with pictures (%s)' % (len(cat), ', '.join(cat)))
ok(all(set(v) >= {'kind', 'tone', 'dur', 'scale', 'motion', 'fa', 'en', 'w', 'h', 'edge', 'tip'} for v in cat.values()), 'every pose has its metadata')
ok(all(v['tone'] != 'harsh' or k in ('pinch', 'lift', 'shove', 'cover') for k, v in cat.items()), 'the only harsh poses are pinch/lift/shove (carry/push him out) and cover (the edit weapon) - no hitting')
from PIL import Image
ok(all(Image.open(H.path_of(k)).mode == 'RGBA' for k in cat), 'all pictures are transparent cut-outs')

# ---- script syntax
for s, want in (('HAND: pat', 'pat'), ('**HAND:** nudge - pushes him aside', 'nudge'), ('[HAND: mug]', 'mug'), ('(HAND) - pinch', 'pinch'),
                ("NARRATOR'S HAND: picks him up and carries him out", 'pinch'), ('HAND: sips coffee', 'mug')):
    m = H.STAGE_RE.match(s)
    ok(m and H.pose_of(m.group(2)) == want, 'stage line %r -> %s' % (s, want))
for s in ('Hand-picked fossils are rare.', 'Handy fact: no', 'NARRATOR: my hand hurts', 'LUMO: hand me that'):
    ok(not H.is_stage(s), 'not a stage line: %r' % s)
SCRIPT = """NARRATOR: You are a trilobite. It is 500 million years ago.
NARRATOR: Your eyes are made of rock. Literal rock.
NARRATOR: Calcite crystals, the same stuff as chalk.
LUMO: I have the best eyes in the ocean!
NARRATOR: You have the only eyes in the ocean.
HAND: nudge - pushes him out of the frame
NARRATOR: Anyway. Something with teeth is coming."""
ok('HAND' not in H.strip_stage(SCRIPT) and H.strip_stage(SCRIPT).count('\n') == 5, 'strip_stage removes only the HAND line')
p = H.parse(SCRIPT)
ok(len(p) == 1 and p[0]['pose'] == 'nudge' and p[0]['li'] == 5 and p[0]['note'].startswith('pushes'), 'parse: pose, line index, note')
ok(H.check(SCRIPT) == [], 'check: one hand inside a cameo is fine')
ok(any('حداکثر' in x for x in H.check(SCRIPT + '\nHAND: pat\n')), 'check: two hands in a Short are flagged')
ok(any('قلاب' in x for x in H.check('HAND: pat\n' + SCRIPT)), 'check: a hand in the hook is flagged')
ok(any('ناشناخته' in x for x in H.check(SCRIPT.replace('nudge - pushes him out of the frame', 'juggles three oranges'))), 'check: unknown move is flagged')

# ---- every other speaker-label reader skips HAND lines
import lumoguard as LG
ok(all(s in ('narrator', 'lumo') and 'pushes' not in t for s, t in LG.script_lines(SCRIPT)) and len(LG.script_lines(SCRIPT)) == 6, 'core lumoguard.script_lines skips it')
ok('pushes' not in LG.strip_stage(SCRIPT) and LG.is_stage('HAND: pat') and not LG.is_stage('Hand-made tools'), 'core strip_stage / is_stage')
ok(LG.hand_rule().startswith("NARRATOR'S HAND") and 'nudge' in LG.hand_rule(), 'core hand_rule lists the poses for the script writer')
import engine as E
ok('pushes' not in E._ntxt(SCRIPT) and all('pushes' not in c['text'] for c in E.naive_chunks(SCRIPT)), 'engine: voice text / naive chunks skip it')
import episode as EP
ok('pushes' not in ' '.join(EP.toks(SCRIPT)), 'episode.toks (alignment) skips it')
sys.path.insert(0, os.path.join(HERE, 'lumo'))
from mascot_lipsync import speakers as SP
clean, spk = SP.split_labels(SCRIPT)
ok('pushes' not in clean and 'hand' not in set(spk or []), 'Lumo studio: HAND is not a speaker and not spoken')
res = {'shots': [{'line': 'You are a trilobite.'}, {'line': 'HAND: nudge - pushes him out'}, {'line': 'Anyway.'}]}
LG.clean_storyboard(res, SCRIPT)
ok(len(res['shots']) == 2, 'storyboard: a HAND line never becomes a shot')
import websearch as WS
src = open(os.path.join(HERE, 'core', 'websearch.py'), encoding='utf-8').read()
ok('{LG.hand_rule()}' in src and 'HAND:' in WS.LUMO_SCRIPT_RULE and 'HURT BUT NEVER BROKEN' in WS.LUMO_SCRIPT_RULE, 'script writer / doctor get the HAND rule and Lumo\'s character (hurt but never broken)')

# ---- layout + motion: the same model for ffmpeg, AE and the preview
W, Hh = 1080, 1920
for pose in cat:
    for pos in ('br', 'bl', 'tr', 'center'):
        L = H.layout(pose, W, Hh, pos, 0.5)
        d = cat[pose]['dur']
        x0, y0 = H.pos_at(L, -1, 0, d)
        x9, y9 = H.pos_at(L, d + 1, 0, d)
        out0 = x0 + L['w'] <= 1 or x0 >= W - 1 or y0 + L['h'] <= 1 or y0 >= Hh - 1
        out9 = x9 + L['w'] <= 1 or x9 >= W - 1 or y9 + L['h'] <= 1 or y9 >= Hh - 1
        if not (out0 and out9):
            ok(False, 'hand %s/%s starts and ends outside the frame' % (pose, pos))
ok(True, 'every pose starts and ends outside the frame (4 Lumo positions)')
env = dict(clip=lambda v, a, b: min(b, max(a, v)), pow=pow, between=lambda v, a, b: 1.0 if a <= v <= b else 0.0, sin=math.sin, abs=abs,
           PI=math.pi, gte=lambda a, b: 1.0 if a >= b else 0.0, min=min)
mx = 0
for pose in cat:
    L = H.layout(pose, W, Hh, 'br', 0.5)
    d, T0 = cat[pose]['dur'], 7.0
    x, y = H.ff_xy(L, T0, d)
    lo = H.lumo_offset(L, T0, d)
    for i in range(80):
        t = T0 - 0.2 + i * (d + 1.2) / 80
        env['t'] = t
        px, py = H.pos_at(L, t, T0, d)
        mx = max(mx, abs(eval(x, env) - px), abs(eval(y, env) - py))
        if lo:
            a, b = H.lumo_offset_at(L, t, T0, d)
            mx = max(mx, abs(eval(lo[0], env) - a), abs(eval(lo[1], env) - b))
ok(mx < 0.5, 'ffmpeg expressions == python motion (max %.3f px)' % mx)
L = H.layout('pinch', W, Hh, 'br', 0.5)
ok(L['rot'] != 0 and os.path.isfile(L['file']) and Image.open(L['file']).size == (L['w'], L['h']), 'pinch reaches Lumo on a slant (turned copy cached)')
lx, ly = H.lumo_offset_at(L, cat['pinch']['dur'] + 0.01, 0, cat['pinch']['dur'])
x0, y0, x1, y1 = H.lumo_box('br', 0.5, W, Hh)
ok(x0 + lx >= W or y1 + ly <= 0 or x1 + lx <= 0, 'pinch carries Lumo completely out of the frame')
L = H.layout('nudge', W, Hh, 'br', 0.5)
lx, _ = H.lumo_offset_at(L, cat['nudge']['dur'] + 0.6, 0, cat['nudge']['dur'])
ok(x0 + lx >= W, 'nudge: Lumo slides out after the push')
ok(H.lumo_offset(H.layout('pat', W, Hh, 'br', 0.5), 0, 2) is None, 'pat / mug / point do not move Lumo')
L = H.layout('point', W, Hh, 'br', 0.5)
ok(L['flip'] and L['x1'] < 0, 'Lumo on the right: the arm comes from the left (never across him), sleeve cut by the frame edge')
L2 = H.layout('point', W, Hh, 'bl', 0.5)
ok(not L2['flip'] and L2['x1'] + L2['w'] > W, 'Lumo on the left: the arm comes from the right')
ae = H.ae_layers([{'t': 12, 'd': 2.2, 'v': 'pinch'}, {'t': 30, 'd': 1.8, 'v': 'mug'}, {'t': 1, 'v': 'juggle'}], W, Hh, 'br', 0.5, 30)
ok(len(ae) == 2 and ae[0]['keys'][0][0] == 12 and ae[0]['lumo'] and not ae[1]['lumo'] and os.path.isfile(ae[0]['path']), 'AE layers: keys from t, Lumo-follow keys for the carry')
ok(abs(ae[0]['keys'][-1][0] - 14.2) < 1e-6 and len(ae[0]['keys']) > 30, 'AE keys cover the whole cue')
ok('HAND:' in H.prompt_block() and 'never' in H.prompt_block(), 'prompt block for the edit AI')

# ---- cut.py: plan from the script, Lumo presence, commands, ops, whitelist
import cut as C
C.init(log=lambda *a: None, lumo_res=lambda: '')
edl = {'v': 1, 'pid': 'x', 'dur': 30.0, 'w': W, 'h': Hh, 'shots': [{'start': 0, 'end': 30, 'src': ''}], 'ov': [], 'sfx': [],
       'lumo': {'on': True, 'pos': 'br', 'scale': 0.5, 'cues': []}, 'cap': {'words': []}, 'dir': {'notes_fa': []}, '_n': 0}
words, t = [], 0.0
for w in re.findall(r"[A-Za-z0-9']+", H.strip_stage(re.sub(r'(?m)^\s*(LUMO|NARRATOR)\s*:', '', SCRIPT))):
    words.append({'t': round(t, 2), 'e': round(t + 0.3, 2), 'w': w}); t += 0.42
ctx = {'script': SCRIPT, 'fmt': 'short'}
ok([s for s, _ in C.script_lines(SCRIPT)].count('narrator') == 5, 'cut.script_lines: the HAND line is not narrator speech')
edl['lumo']['cues'] = C.plan_lumo(edl, ctx, words)
hq, notes = C.plan_hand(edl, ctx, words)
ok(len(hq) == 1 and hq[0]['v'] == 'nudge' and hq[0]['t'] >= 3, 'plan_hand: one cue after the Narrator\'s put-down, not in the hook')
ws = [w['w'] for w in words]
put_down_end = words[len(ws) - 1 - ws[::-1].index('ocean')]['e']
ok(abs(hq[0]['t'] - (put_down_end + 0.08)) < 0.6, 'the hand comes right after the line it reacts to (%.2f vs %.2f)' % (hq[0]['t'], put_down_end))
edl['hand'] = {'on': True, 'cues': hq}
C.normalize(edl)
C.fit_lumo_to_hand(edl)
sh = [q for q in edl['lumo']['cues'] if q['kind'] == 'show']
h0 = edl['hand']['cues'][0]
cov = [q for q in sh if q['t'] <= h0['t'] and q['t'] + q['d'] >= h0['t'] + h0['d']]
ok(cov and cov[0]['out'] == 'cut', 'Lumo stays on screen during the push and leaves with it (no second exit)')
said = C.offline_command(edl, 'دست راوی نوازش ۲۰', 0)
ok(any(q['v'] == 'pat' and abs(q['t'] - 20) < 0.01 for q in edl['hand']['cues']) and 'نوازش' not in said[0] or 'دست راوی' in said[0], 'command: «دست راوی نوازش ۲۰»')
said = C.offline_command(edl, 'دست راوی رو حذف کن', 0)
ok(edl['hand']['cues'] == [] and 'برداشته' in said[0], 'command: remove the hand')
C.apply_ops(edl, [{'op': 'hand', 't': 15, 'v': 'mug'}])
ok(len(edl['hand']['cues']) == 1 and edl['hand']['cues'][0]['v'] == 'mug' and edl['hand']['cues'][0]['id'], 'AI op «hand»')
k, x = C.find(edl, edl['hand']['cues'][0]['id'])
ok(k == 'hand' and C.delete(edl, x['id']) and edl['hand']['cues'] == [], 'find / delete know the hand track')
edl['hand']['cues'] = [{'t': 5, 'v': 'juggle'}, {'t': 5, 'v': 'pat', 'd': 99}]
C.normalize(edl)
ok(len(edl['hand']['cues']) == 1 and edl['hand']['cues'][0]['d'] <= 6, 'normalize drops unknown poses and clamps the length')

# whitelist
e2 = {'lumo': {'cues': [{'kind': 'face', 'v': 'smug', 't': 1}, {'kind': 'face', 'v': 'angry', 't': 2}, {'kind': 'hand', 'v': 'facepalm', 't': 3},
                        {'kind': 'hand', 'v': 'crossed', 't': 4}, {'kind': 'moment', 'v': 'rage', 't': 5}, {'kind': 'face', 'v': 'crying', 't': 6},
                        {'kind': 'face', 'v': 'smug', 't': 7, 'by': 'user'}]}}
C.lumo_policy(e2, 'a calm fact about shells')
v = [q['v'] for q in e2['lumo']['cues']]
ok('smug' not in v[:6] and 'angry' not in v and 'facepalm' not in v and 'crossed' not in v and 'rage' not in v and 'crying' not in v, 'whitelist: %s' % v)
ok(v[6] == 'smug', 'the user\'s own pick is never changed')
e3 = {'lumo': {'cues': [{'kind': 'face', 'v': 'crying', 't': 6}]}}
C.lumo_policy(e3, 'the predator will eat you, it is deadly')
ok(e3['lumo']['cues'][0]['v'] == 'crying', 'crying is allowed when the TOPIC is scary')
ok(C.lumo_face('I am basically a fish, actually') in ('proud', 'flattered') and C.lumo_face('Is that a shark?') in ('curious', 'thinking'),
   'lumo_face: proud of his wrong fact / curious (fallback when the new drawings are not installed)')
ok(C.lumo_face('It will kill us!') in ('nervous', 'scared'), 'lumo_face: scared of the topic')
ok(all(C.lumo_face(s) not in C.LUMO_BANNED for s in ('I know everything', 'you are mean', 'whatever', 'no!', 'me me me')), 'auto faces never banned')
e4 = {'lumo': {'on': True, 'pos': 'br', 'scale': 0.5, 'rest': '', 'cues': [{'kind': 'face', 'v': 'proud', 't': 2}]}}
tl = C.lumo_timeline(e4)
ok('hand=relaxed' in tl.split('\n')[1] and 'face=flattered' in tl, 'timeline: rest pose relaxed; a face that is not installed falls back')
src = open(os.path.join(HERE, 'cut.py'), encoding='utf-8').read()
ok('{LUMO_DIRECT_RULE}' in src and "NARRATOR'S HAND: {hand_rule}" in src, 'AI director prompt has the whitelist and the hand rule')

# ---- native render + Premiere XML wiring
nsrc = open(os.path.join(HERE, 'native.py'), encoding='utf-8').read()
ok("X['HAND'].ff_xy" in nsrc and "X['HAND'].lumo_offset" in nsrc, 'native render draws the hand and moves Lumo with it')
import adobe as AD
tl = {'fps': 30, 'w': W, 'h': Hh, 'dur': 20, 'shots': [], 'voice': os.path.join(TMP, 'v.wav'), 'sfx': [], 'markers': [], 'ae_render': None,
      'hand_clips': [{'path': H.path_of('pat'), 'start': 5, 'end': 7, 'pose': 'pat'}]}
import wave
with wave.open(tl['voice'], 'wb') as wv:
    wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(48000); wv.writeframes(b'\0\0' * 4800)
AD.X.setdefault('log', lambda *a: None)
xml = AD.pr_xml(tl, 'x', 'stills', False)
ok(xml.count('<track>') >= 3 and 'hand-0' in xml and '<start>150</start><end>210</end>' in xml, 'Premiere XML: V2 = the hand clips at their times')
jsx = open(os.path.join(HERE, 'adobe', 'ae', 'trilomo_ae.jsx'), encoding='utf-8').read()
ok('a.hands' in jsx and 'Lumo follows the hand' in jsx, 'AE bridge builds the hand layers (+ a follow null for Lumo)')
ff = H.ffmpeg_bin()
if ff:
    out = H.render_clip('pat', os.path.join(TMP, 'pat.mov'), 270, 480, 15)
    ok(os.path.getsize(out) > 1000, 'ready ProRes 4444 clip with alpha (%d KB)' % (os.path.getsize(out) // 1024))
else:
    print('skip: no ffmpeg here (clip export)')
# ---- 1.3.5: Lumo's ten character faces (installed into the Lumo resources; Photo look re-skins them)
import lumo_bridge as LB
pk = json.load(open(os.path.join(HERE, 'lumo', 'faces_pack', 'faces.json'), encoding='utf-8'))
NEWF = ['proud', 'adoring', 'beaming', 'curious', 'caught', 'scheming', 'ecstatic', 'confused', 'nervous', 'cozy',
        'weary', 'skeptical', 'irritated', 'defeated', 'hurt', 'fretful']
ok(list(pk['faces']) == NEWF and NEWF == C.LUMO_FACES_NEW, 'faces pack = the sixteen approved faces, same names as the director')
ok(all(os.path.isfile(os.path.join(HERE, 'lumo', 'faces_pack', f[k]['file'])) for f in pk['faces'].values() for k in ('patch', 'orig_patch')),
   'every face has its patch + resting-mouth patch')
ok(all(f['manifest']['mouthset'] in ('happy', 'neutral', 'upset') for f in pk['faces'].values()) and
   all(f['manifest']['mouthless'] for f in pk['faces'].values() if f['manifest']['file'].startswith('E_') and
       f['manifest']['file'][2:-4] in NEWF[:10]) and
   all(not f['manifest']['mouthless'] for f in pk['faces'].values() if f['manifest']['file'][2:-4] in NEWF[10:]),
   'manifest entries: the ten classic faces are mouthless + a mouth set; the six old-man faces bake their own mouth')
ok(not set(NEWF) & set(C.LUMO_BANNED), 'none of the new faces is on the banned list')
res = os.path.join(TMP, 'res')
os.makedirs(os.path.join(res, 'assets')); os.makedirs(os.path.join(res, 'ui'))
Image.new('RGB', (1024, 1024), (200, 90, 50)).save(os.path.join(res, 'assets', 'E_normal.png'))
json.dump({'faces': {'normal': {'file': 'E_normal.png', 'mouthset': 'neutral', 'mouthless': True}}, 'specials': {'hearts': {}}},
          open(os.path.join(res, 'assets', 'manifest.json'), 'w'))
json.dump({'faces': ['normal', 'hearts'], 'eyes': ['normal']}, open(os.path.join(res, 'ui', 'catalog.json'), 'w'))
r1 = LB.install_faces(res)
r2 = LB.install_faces(res)
m = json.load(open(os.path.join(res, 'assets', 'manifest.json')))
cat = json.load(open(os.path.join(res, 'ui', 'catalog.json')))
ok(r1['ok'] and r1['added'] == NEWF and r2['ok'] and r2['added'] == [], 'install_faces: adds the ten once (idempotent)')
ok(all(n in m['faces'] for n in NEWF) and os.path.isfile(os.path.join(res, 'assets', 'face_orig', 'E_proud.png')), 'manifest + face_orig written')
ok(cat['faces'][-1] == 'hearts' and all(n in cat['faces'] for n in NEWF) and os.path.isfile(os.path.join(res, 'ui', 'face_cozy.png')),
   'panel catalogue: faces before the cartoon moments, thumbnails copied')
im = Image.open(os.path.join(res, 'assets', 'E_ecstatic.png'))
ok(im.size == (1024, 1024) and im.getpixel((5, 1000)) == (200, 90, 50) and sum(1 for px in im.crop((250, 100, 750, 520)).getdata() if px != (200, 90, 50)) > 10000, 'face = patch over E_normal (body untouched)')
ok("'proud': 'excited'" in open(os.path.join(HERE, 'lumo', 'mascot_lipsync', 'views.py'), encoding='utf-8').read(), 'front / back views map the new faces')
jsx = open(os.path.join(HERE, 'lumo', 'AE', 'TrilomoLumo.jsx'), encoding='utf-8').read()
ok(jsx.index('"soul",') < jsx.index('"proud", "adoring"'), 'AE dropdowns: new faces appended (old keyframes keep their meaning)')
C.init(log=lambda *a: None, lumo_res=lambda: res)
ok(C.face_ok('proud') == 'proud' and C.lumo_face('Is that a shark?') == 'curious', 'with the faces installed the director uses them directly')
C.init(log=lambda *a: None, lumo_res=lambda: '')
# ---- 1.3.6: thumbs_up / shoo + the user's own mirrors (fh = left-right, fv = up-down)
import numpy as np
from PIL import ImageOps
cat = H.catalog()
ok({'thumbs_up', 'shoo', 'cover', 'lift', 'shove'} <= set(cat) and len(cat) == 14, '1.5.11: thumbs_up, shoo, cover, lift, shove pictures exist (14 poses)')
ok(cat['thumbs_up']['tone'] == 'soft' and cat['shoo']['motion'] == 'shoo' and cat['thumbs_up']['edge'] == 'bottom', 'new poses: soft thumbs up from below, shoo from the side')
ok(H.pose_of('thumbs up - fine, that was good') == 'thumbs_up' and H.pose_of('shoos him away') == 'shoo', 'pose_of knows the new poses')
# 1.5.11: the cover pose (the Narrator's edit weapon) + its press motion + the voice duck
ok(H.pose_of('cover his mouth - his voice dies') == 'cover' and H.pose_of('silence him') == 'cover', 'pose_of knows the cover pose')
cov = H.layout('cover', 1080, 1920, 'br', 0.5)
ok(cov['motion'] == 'press' and cov['tone'] == 'harsh' and cov['kind'] == 'lumo' and cov['edge'] == 'top', 'cover: press motion, harsh, lumo, from the top')
ok(cov['act'][1] > 0, 'cover presses DOWN toward Lumo (positive y)')
ok(H.parse('HAND: cover - the palm comes down over his mouth')[0]['pose'] == 'cover', 'the script parser reads HAND: cover')
probs = H.check('HAND: cover - covers his mouth')
ok(any('قلاب' in p for p in probs), 'cover in the hook is flagged (hands only after the hook)')
bad0 = 0
for pose in cat:
    for pos in ('br', 'bl', 'tr', 'tl', 'center'):
        if H.layout(pose, W, Hh, pos, 0.5) != H.layout(pose, W, Hh, pos, 0.5, False, False):
            bad0 += 1
        for fh, fv in ((1, 0), (0, 1), (1, 1)):
            L = H.layout(pose, W, Hh, pos, 0.5, fh, fv)
            d = cat[pose]['dur']
            x0, y0 = H.pos_at(L, -1, 0, d)
            x9, y9 = H.pos_at(L, d + 1, 0, d)
            vis = max(0, min(W, L['x1'] + L['w']) - max(0, L['x1'])) * max(0, min(Hh, L['y1'] + L['h']) - max(0, L['y1']))
            if not ((x0 + L['w'] <= 1 or x0 >= W - 1 or y0 + L['h'] <= 1 or y0 >= Hh - 1) and
                    (x9 + L['w'] <= 1 or x9 >= W - 1 or y9 + L['h'] <= 1 or y9 >= Hh - 1)) or vis < L['w'] * L['h'] * 0.12:
                bad0 += 1
                print('   mirror problem', pose, pos, fh, fv, vis)
ok(bad0 == 0, 'mirrors: every pose x 3 mirrors x 5 Lumo positions slides in from outside, is clearly visible, slides out; no mirror = old layout')
A = H.layout('point', W, Hh, 'br', 0.5)
B = H.layout('point', W, Hh, 'br', 0.5, fh=True)
ok(A['edge'] == 'left' and B['edge'] == 'right' and B['ox'] == 1.0 and B['x1'] + B['w'] > W, 'fh on a side arm: comes from the other side (sleeve still cut by the edge)')
A = H.layout('stop', W, Hh, 'br', 0.5)
B = H.layout('stop', W, Hh, 'br', 0.5, fv=True)
ok(A['edge'] == 'bottom' and B['edge'] == 'top' and B['oy'] == -1.0 and B['y1'] < 0 and B['flipv'], 'fv on a bottom arm: «stop» comes down from the top')
B = H.layout('pat', W, Hh, 'br', 0.5, fv=True)
ok(B['edge'] == 'bottom' and B['oy'] == 1.0 and not B['short'], 'fv on a top arm: «pat» comes up from below (reaches Lumo at the bottom)')
ok(H.layout('pat', W, Hh, 'tr', 0.5, fv=True)['short'], 'from below to a Lumo at the top: flagged as too short (the panel warns)')
A, B = H.layout('thumbs_up', W, Hh, 'br', 0.5), H.layout('thumbs_up', W, Hh, 'br', 0.5, fh=True)
ok(A['x1'] + A['w'] / 2 < W / 2 < B['x1'] + B['w'] / 2 and B['flip'], 'fh on a free bottom pose: mirrored and moved to the other half')
im = np.asarray(Image.open(H.layout('stop', W, Hh, 'br', 0.5, fv=True)['file']))[..., 3].astype(float)
ref = np.asarray(ImageOps.flip(Image.open(H.path_of('stop')).convert('RGBA')).resize((im.shape[1], im.shape[0])))[..., 3].astype(float)
ok(np.abs(im - ref).mean() < 6, 'the mirrored picture really is turned upside down (cached copy)')
ok(H.lay_key('pat') == 'pat' and H.lay_key('pat', 1, 1) == 'pat|hv' and H.flags({'fv': 1}) == (False, True), 'lay_key / flags')
cs = H.cues('NARRATOR: one two three four five six seven eight nine ten.\nHAND: stop - from the top\nNARRATOR: eleven twelve.',
            [{'t': i * 0.5, 'e': i * 0.5 + 0.4} for i in range(12)])
ok(len(cs) == 1 and cs[0]['v'] == 'stop' and cs[0].get('fv') and not cs[0].get('fh'), 'script: «HAND: stop - from the top» -> mirrored cue')
ok(H.script_flags('point', 'points from the other side') == (True, False) and H.script_flags('pat', 'pats him') == (False, False), 'script_flags')
ok('from the top' in H.prompt_block() and 'thumbs_up' in H.prompt_block(), 'the script AI knows the optional direction')
edl['hand']['cues'] = [{'t': 6, 'v': 'stop', 'fv': 1, 'fh': 0}, {'t': 12, 'v': 'pat', 'fh': 'junk'}]
C.normalize(edl)
q1, q2 = edl['hand']['cues']
ok(q1.get('fv') is True and 'fh' not in q1 and 'fh' not in q2, 'normalize keeps real mirrors, drops false / junk')
edl['hand']['cues'] = [{'id': 'h1', 't': 6, 'd': 1.6, 'v': 'stop'}]
said = C.offline_command(edl, 'دست راوی از بالا بیاید', 6)
ok(edl['hand']['cues'][0].get('fv') is True and 'از بالا' in said[0], 'command: «دست راوی از بالا بیاید» (bottom pose -> from the top)')
said = C.offline_command(edl, 'دست راوی آینه افقی', 6)
ok(edl['hand']['cues'][0].get('fh') is True and edl['hand']['cues'][0].get('fv'), 'command: «دست راوی آینه افقی» adds the left-right mirror')
said = C.offline_command(edl, 'دست راوی بدون آینه', 6)
ok(len(edl['hand']['cues']) == 1 and not H.flags(edl['hand']['cues'][0]) != (False, False), 'command: «دست راوی بدون آینه» clears the mirrors (the hand stays)')
edl['hand']['cues'] = []
said = C.offline_command(edl, 'دست راوی ایست از بالا ۱۰', 10)
ok(len(edl['hand']['cues']) == 1 and edl['hand']['cues'][0]['v'] == 'stop' and edl['hand']['cues'][0].get('fv'), 'command: a new pose with a direction in one go')
edl['hand']['cues'] = [{'id': 'h1', 't': 6, 'd': 1.8, 'v': 'point'}]
C.offline_command(edl, 'دست راوی از طرف دیگر', 6)
ok(edl['hand']['cues'][0].get('fh') is True, 'command: «از طرف دیگر» on a side arm')
edl['hand']['cues'] = []
C.apply_ops(edl, [{'op': 'hand', 't': 15, 'v': 'pat', 'fv': True}])
ok(edl['hand']['cues'][0].get('fv') is True, 'AI op «hand» with a mirror')
ae = H.ae_layers([{'t': 8, 'd': 1.6, 'v': 'stop', 'fv': True}], W, Hh, 'br', 0.5)
ok(ae and ae[0]['name'].endswith('stop|v') and os.path.isfile(ae[0]['path']) and ae[0]['keys'][0][2] < 0, 'AE layers follow the mirror (comes from the top)')
js = open(os.path.join(HERE, 'web', 'director.js'), encoding='utf-8').read()
p6 = open(os.path.join(HERE, 'phase6.py'), encoding='utf-8').read()
ok('dHKey' in js and 'data-set="fh"' in js and 'data-set="fv"' in js and 'handmir0' in js and '/api/cut/handlay' in js and "'/api/cut/handlay'" in p6,
   'editor: mirror buttons + on-demand mirrored layouts')
# 1.5.11: the cover hand ducks Lumo's voice over its window (the Narrator's edit weapon)
import native as NAT
_w = NAT._cover_windows
ok(_w({'hand': {'cues': [{'t': 4.0, 'd': 1.8, 'v': 'cover'}, {'t': 10.0, 'd': 1.6, 'v': 'pat'}]}}) == [(4.0, 5.8)],
   'cover_windows: only the cover cue gives a duck window')
ok(_w({'hand': {'cues': [{'t': 2.0, 'd': 1.5, 'v': 'nudge'}]}}) == [], 'non-cover cues give no duck window')
ok(_w({'hand': {}}) == [] and _w({}) == [], 'no hand cues -> no duck windows')
# 1.5.11: the narrator's sigh SFX over Lumo 'sigh' beats (wired in the episode builder)
ep = open(os.path.join(HERE, 'core', 'episode.py'), encoding='utf-8').read()
ok('narrator_sigh.wav' in ep and "lumo_cameos" in ep and 'excuse' in ep and "'sigh'" in ep,
   'episode builder: the narrator sigh SFX is wired over Lumo sigh beats')
print('thand: %d/%d' % (n - bad, n))
sys.exit(1 if bad else 0)
