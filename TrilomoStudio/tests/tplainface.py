"""1.5.4 separate layers, plain face: the image engines never draw the cartoon eyes / brows / mouth, the place and the character
are always generated apart, and the face kit is put on in the animation (+ a stacked still and a face close-up before animating).
  1. plain_face: sticker sentences / clauses go, the rest stays word for word, the plain-face rule is added once (idempotent)
  2. direct_storyboard: separate also WITHOUT a character sheet; char prompt = plain face, emotion by body language only;
     the empty place has no sentence about the character (environment plate text is used); dir.plain marks the shot
  3. the robot list: safe_prompts / FlowBot.start (G item plain, background untouched, no '00' on it), the send text of
     Flow / the Gemini app, the review prompt, engine.sb_upgrade fixes an old list from the page
  4. the storyboard prompt (WEB.storyboard) asks for a plain face, never for stickers
  5. puppet.make: a plain face gets the kit (eyes / brows / mouth) without any stickers; eyes from the AI landmarks
  6. live.face_previews: preview/<shot>_full.png (background + character + face kit) and _face.png (close-up)
Run: python3 tests/tplainface.py"""
import os, sys, json, copy, tempfile, shutil, asyncio
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
TMP = tempfile.mkdtemp(prefix='tplain_')
os.environ['TRILOMO_CORE_HOME'] = TMP
import numpy as np
from PIL import Image, ImageDraw
import lumoguard as LG
import direction as D

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


OLD = 'photorealistic face, only the eyes, eyebrows and mouth are flat 2D cartoon stickers'
# ---------------------------------------------------------------- 1. plain_face
t = 'vertical 9:16, Percy holds a paper bag of popcorn, deadpan, warm light, ' + OLD
p1 = LG.plain_face(t)
ok('Percy holds a paper bag of popcorn, deadpan, warm light' in p1 and 'sticker' not in p1 and 'eyebrows' not in p1, 'stickers out, the rest word for word: %r' % p1)
p2 = LG.plain_face(t, add=True)
ok(p2.count(LG.PLAIN_MARK) == 1 and LG.plain_face(p2, add=True) == p2, 'plain-face rule added once (idempotent)')
ok(LG.plain_face('a 1950s kitchen, warm palette, no people') == 'a 1950s kitchen, warm palette, no people', 'a prompt without stickers is untouched')
long_rule = ("Reference sheet of a goat. ONLY three parts are flat 2D cartoon stickers placed on that real face: the EYES (large white ovals, thick black "
             "outline, small solid black pupils), the EYEBROWS and the MOUTH. Plain light background.")
p3 = LG.plain_face(long_rule)
ok('Reference sheet of a goat.' in p3 and 'Plain light background.' in p3 and 'sticker' not in p3, 'the long style-guide sticker rule is removed too')

# ---------------------------------------------------------------- 2. direct_storyboard
RES = {'title_fa': 't', 'environments': [{'id': 'E1', 'name': 'lab', 'sheet_prompt': 'Wide view of a 1945 radar lab, brass dials, warm lamps, empty, vertical 9:16'}],
       'shots': [{'n': 1, 'line': 'He made popcorn.', 'env': 'E1', 'emotion': 'smug', 'distance': 'MS', 'view': '3q_left',
                  'face_expression': 'half-closed eyes, one brow up, smirk',
                  'image_prompt': 'vertical 9:16, a 1945 radar lab with warm lamps. Percy holds a paper bag of popcorn and looks smug, ' + OLD + '. Brass dials glow behind.'},
                 {'n': 2, 'line': 'Today.', 'env': '', 'uses_character': False, 'image_prompt': 'a 1950s kitchen, no people, vertical 9:16'}]}
res = LG.direct_storyboard(copy.deepcopy(RES))
s1, s2 = res['shots']
ok(s1.get('separate') == LG.SEP_V == 2 and s1.get('bg_image_prompt') and s1.get('char_image_prompt'), 'separate even without a character sheet')
ok(not s2.get('separate') and s2.get('bg_image_prompt') and 'Percy' not in s2['bg_image_prompt'],
   'a shot without the character stays one picture (its plate is the empty place)')
cp, bp = s1['char_image_prompt'], s1['bg_image_prompt']
ok(LG.PLAIN_MARK in cp and 'Expression (eyes' not in cp and 'smirk' not in cp and 'body language' in cp, 'char prompt: plain face, emotion only by body language')
ok('Only the main character of this scene' in cp and 'reference sheet' not in cp.lower(), 'no sheet: the character is described by the shot, not by a missing sheet')
ok('Percy' not in bp and 'popcorn' not in bp and 'sticker' not in bp and 'brass dials' in bp.lower() and 'EMPTY' in bp, 'empty place: no character sentence, the environment plate text is used')
ok(s1['dir'].get('plain') == 1 and not (s2.get('dir') or {}).get('plain'), 'dir.plain marks the separated shot')
ok(LG.PLAIN_MARK in s1['image_prompt'] and 'sticker' not in s1['image_prompt'].replace('no cartoon stickers', ''), 'the old combined prompt is plain too')
res_cs = LG.direct_storyboard(dict(copy.deepcopy(RES), character_sheet_prompt='Sheet of Percy, ' + OLD))
ok(LG.PLAIN_MARK in res_cs['character_sheet_prompt'] and OLD not in res_cs['character_sheet_prompt'], 'character sheet: plain face')
ok('Same character as the reference sheet' in res_cs['shots'][0]['char_image_prompt'], 'with a sheet the character points at it')
ok(json.dumps(LG.direct_storyboard(copy.deepcopy(res_cs))) == json.dumps(res_cs), 'idempotent')
ok(LG.direct_storyboard(dict(copy.deepcopy(RES), separate=False))['shots'][0].get('separate') is None, 'separate: False switches it off')

# ---------------------------------------------------------------- 3. the robot list
sp = LG.safe_prompts([{'label': '00', 'kind': 'ref', 'prompt': 'Sheet of Percy, ' + OLD},
                      {'label': '01', 'prompt': bp, 'refs': ['E1'], 'char': cp.replace(LG.PLAIN_FACE, OLD), 'sep': 1},
                      {'label': '03', 'prompt': 'Percy eats, same character as the reference sheet, ' + OLD, 'refs': ['00']}])
ok(LG.PLAIN_MARK in sp[0]['prompt'] and OLD not in sp[0]['prompt'], 'safe_prompts: the sheet gets the plain face')
ok(LG.PLAIN_MARK not in sp[1]['prompt'] and LG.PLAIN_MARK in sp[1]['char'] and OLD not in sp[1]['char'], 'safe_prompts: background untouched, the character plain')
ok(LG.PLAIN_MARK in sp[2]['prompt'] and OLD not in sp[2]['prompt'], 'safe_prompts: an old combined shot with the sheet gets the plain face')

import engine as E
fb = E.FB
started = {}


class NoThread:
    def __init__(self, *a, **k):
        pass

    def start(self):
        started['yes'] = True

    def is_alive(self):
        return False


orig = E.FLOWB.threading.Thread
E.FLOWB.threading.Thread = NoThread
try:
    fb._thread = None
    j = fb.start('t', [{'label': '00', 'kind': 'ref', 'prompt': 'Sheet of Percy, ' + OLD}] + E.sb_prompts(res_cs)[1:], reuse=False, extras={'green': 'both', 'loops': 0})
    it = {x['label']: x for x in j['items']}
    ok(it['01'].get('sep') == 1 and '00' not in it['01']['refs'] and LG.PLAIN_MARK not in it['01']['prompt'], 'job: the place alone, no character sheet attached')
    ok('G01' in it and it['G01'].get('sep') == 1 and LG.PLAIN_MARK in it['G01']['prompt'] and '{SCREEN}' not in it['G01']['prompt'], 'job: the character alone on a screen, plain face')
    ok('K01' not in it, 'job: no "edit the shot" variant for a separate shot')
    fb.jobs.remove(j)
    # the send text (Gemini app) of each item
    job = {'aspect': '9:16'}
    gm = E.FLOWB.GemMixin
    t_bg = gm._gem_text(fb, job, it['01'], [])
    t_ch = gm._gem_text(fb, job, it['G01'], [('00', '', '')])
    ok(LG.PLAIN_MARK not in t_bg and 'sticker' not in t_bg, 'Gemini app: the empty place gets no face text')
    ok(t_ch.count(LG.PLAIN_MARK) == 1 and OLD not in t_ch, 'Gemini app: the character gets the plain face once')
    # an old list from the page (combined shot) is fixed by the server
    sid = E.save_script('storyboard', 'old', 'x', {}, copy.deepcopy(dict(RES, character_sheet_prompt='Sheet of Percy, ' + OLD)))
    old_list = [{'label': '00', 'kind': 'ref', 'prompt': 'Sheet'}, {'n': 1, 'label': '01', 'prompt': RES['shots'][0]['image_prompt'], 'refs': ['00', 'E1']}]
    up = E.sb_upgrade(old_list, sid)
    ok(up[1].get('sep') == 1 and up[1].get('char') and up[1]['refs'] == ['E1'] and up[1]['dir'].get('plain') == 1, 'sb_upgrade: an old combined shot is split on the server')
    ok(up[0] == old_list[0], 'sb_upgrade: the sheet item is left alone')
finally:
    E.FLOWB.threading.Thread = orig
    fb._thread = None
src = {p: open(os.path.join(HERE, p), encoding='utf-8').read() for p in ('core/flowbot.py', 'core/gemapp.py', 'core/gapimg.py', 'core/engine.py')}
ok('LG.plain_face(txt, add=True)' in src['core/flowbot.py'] and 'flat 2D cartoon stickers - do not cartoonize' not in src['core/flowbot.py'], 'Flow send text: plain face, no sticker words')
ok('flat cartoon eyes / brows / mouth style' not in src['core/gemapp.py'], 'consistency judge does not ask for stickers')
ok('plain photorealistic face for later animation' in src['core/gapimg.py'] and 'sticker' not in src['core/gapimg.py'],
   'GapGPT review knows a plain face is right')
ok('sb_upgrade(pr' in src['core/engine.py'], '/api/flow/start passes the list through sb_upgrade')
ok(LG.VERSION >= 2, 'old saved storyboards are checked again at start (lumo_migrate)')

# ---------------------------------------------------------------- 4. storyboard prompt
import websearch as WS
seen = {}


class FakeWeb(WS.Web):
    def __init__(self):
        pass

    def gemini(self, parts, **k):
        seen['p'] = parts[0]['text']
        return copy.deepcopy(RES)

    def _q(self, o):
        return None


try:
    FakeWeb().storyboard('NARRATOR: He made popcorn.', 'style', {})
except Exception as e:
    seen.setdefault('err', repr(e))
pp_ = seen.get('p', '')
ok(pp_ and 'PLAIN face' in pp_ and 'ONLY three parts are flat 2D cartoon stickers' not in pp_ and 'ONLY eyes/eyebrows/mouth as flat 2D cartoon stickers' not in pp_,
   'storyboard prompt asks for a plain face (%s)' % seen.get('err', ''))

# ---------------------------------------------------------------- 5. puppet with a plain face
import puppet as PU
import facekit as FK


def plain_boy(W=600, H=1000):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((240, 330, 360, 650), fill=(60, 90, 160, 255))         # body
    d.rectangle((250, 650, 290, 960), fill=(40, 40, 60, 255)); d.rectangle((310, 650, 350, 960), fill=(40, 40, 60, 255))
    d.rectangle((190, 340, 235, 600), fill=(60, 90, 160, 255)); d.rectangle((365, 340, 410, 600), fill=(60, 90, 160, 255))
    d.rectangle((285, 280, 315, 335), fill=(225, 180, 150, 255))       # neck
    d.ellipse((220, 100, 380, 290), fill=(228, 184, 152, 255))          # a plain head: no eyes, no brows, no mouth
    return im


cdir = os.path.join(TMP, 'pup')
src_png = os.path.join(TMP, 'boy.png'); plain_boy().save(src_png)
kd = os.path.join(TMP, 'kit')
pp = PU.make(src_png, cdir, {'view': 'front', 'dist': 'FS', 'emotion': 'happy', 'plain': 1}, plan='biped', kit_dir=kd, log=lambda *a: None)
ok(pp['face'].get('on') and {'eye_L', 'eye_R', 'brow_L', 'brow_R', 'mouth'} <= set(pp['face']['slots']), 'plain face + dir.plain -> the face kit is on (eyes, brows, mouth)')
pp0 = PU.make(src_png, os.path.join(TMP, 'pup0'), {'view': 'front', 'dist': 'FS'}, plan='biped', kit_dir=kd, log=lambda *a: None)
ok(not pp0['face'].get('on'), 'without dir.plain an old picture with no stickers keeps no face (unchanged)')
head = next(p for p in pp['parts'] if p['name'] == 'Head')
lm = [[round(head['x'] + head['w'] * .35, 1), round(head['y'] + head['h'] * .45, 1)],
      [round(head['x'] + head['w'] * .65, 1), round(head['y'] + head['h'] * .45, 1)]]
fi = PU._plain_eyes({'ai_lm': {'eyes': lm}}, head)
ok(fi and len(fi['eyes']) == 2 and abs(fi['eyes'][0]['cx'] - lm[0][0]) < 1 and abs(fi['eyes'][0]['cy'] - lm[0][1]) < 1
   and head['h'] * .08 - .5 <= fi['eyes'][0]['h'] <= head['h'] * .20 + .5, 'eyes from the AI landmarks, sized from the head')
ok(PU._plain_eyes({}, head) is None, 'no landmarks -> head geometry is used')

# ---------------------------------------------------------------- 6. previews
import live as LV
LV.init(log=lambda *a: None, cfg=lambda: {})
proj = os.path.join(TMP, 'proj'); key = 'shot_01'
pd = LV.puppet_dir(proj, key)
plate = os.path.join(TMP, 'plate.png'); Image.new('RGB', (600, 1000), (30, 120, 70)).save(plate)
pp2 = PU.make(src_png, pd, {'view': 'front', 'dist': 'FS', 'emotion': 'happy', 'plain': 1}, plan='biped', kit_dir=LV.kit_dir(proj), log=lambda *a: None)
outp = LV.face_previews(proj, key, pp2, plate, write_shot=True)
ok(os.path.isfile(outp.get('full', '')) and os.path.isfile(outp.get('face', '')), 'full still + face close-up written (%s)' % sorted(outp))
if outp.get('full'):
    full = np.asarray(Image.open(outp['full']).convert('RGB')).astype(int)
    noface = np.asarray(PU.render_still(dict(pp2, face={'on': False}, dir_path=pd), {}, (600, 1000), Image.open(plate)).convert('RGB')).astype(int)
    diff = np.abs(full - noface).sum(axis=2) > 60
    ys, xs = np.nonzero(diff)
    ok(diff.sum() > 200 and ys.size and ys.mean() < 320, 'the still shows the face kit on the head (%d px changed, y~%.0f)' % (diff.sum(), ys.mean() if ys.size else -1))
    ok(tuple(full[20, 20]) == (30, 120, 70) and tuple(full[500, 300]) != (30, 120, 70), 'background + character stacked')
    ok(os.path.isfile(os.path.join(proj, '04_storyboard', 'shots', key + '.png')), 'the stacked still becomes the storyboard picture of the shot')
if outp.get('face'):
    fim = Image.open(outp['face'])
    ok(max(fim.size) == 512, 'face close-up 512 px')
lsrc = open(os.path.join(HERE, 'web', 'live.js'), encoding='utf-8').read()
ok("['full_prev', 'پیش‌نمایش کامل']" in lsrc and "['face_prev', 'چهره']" in lsrc, 'Animation tab shows both previews first')

shutil.rmtree(TMP, ignore_errors=True) if not os.environ.get("KEEP") else print(TMP)
print('\n%d checks, %d failed' % (n[0], len(fails)))
sys.exit(1 if fails else 0)
