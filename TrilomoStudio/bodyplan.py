"""Trilomo 1.5 - body plans: which joints a character has, where they are, and how the picture is cut into rotating pieces.

Plans (the AI picks one from the picture + the storyboard, you can change it on the layers page):
  biped       neck, head, shoulders, elbows, wrists, hips (waist), knees, ankles   (people, apes, standing animals)
  quadruped   neck, head, 4 legs (shoulder/elbow/wrist, hip/knee/ankle), tail      (cats, dogs, horses ...)
  bird        neck, head, wings (shoulder/elbow/tip), legs, tail
  fish        head, 2 body segments, tail, dorsal + pectoral fins                  (fish, sharks, whales, sea creatures)
  arthropod   head + antennae, thorax, abdomen, 3 pairs of legs                    (insects, spiders, crabs)
  serpent     a chain of 8 segments                                                 (snakes, worms, eels)

Joints are found by (1) Gemini looking at the picture (when available), (2) fitting the plan's template into the
character's silhouette (always works, refined on the shape: limbs centred, tips at the silhouette's end),
(3) your drags in the joint editor (saved, never overwritten).
Bones are named like DUIK structures (Hips, Spine, Neck, Head, Humerus, Radius, Carpus, Femur, Tibia, Tarsus, Tail ...).
L / R = the screen side (front view); in side views L = the far limb (behind the body), R = the near one.
"""
import math, re
import numpy as np
from PIL import Image, ImageFilter

PLANS = ('biped', 'quadruped', 'bird', 'fish', 'arthropod', 'serpent')
PLAN_FA = {'biped': 'دوپا (انسان، میمون، حیوان ایستاده)', 'quadruped': 'چهارپا', 'bird': 'پرنده (بال)', 'fish': 'ماهی / آبزی (باله و دم)',
           'arthropod': 'بندپا (حشره، عنکبوت، خرچنگ)', 'serpent': 'مار / کرم (زنجیره)'}

# template joints: name -> (x, y) in the character's box (0..1). 'front' and 'side' (side = facing screen-LEFT)
T = {
    'biped': {
        'front': {'head_top': (.5, 0), 'head': (.5, .2), 'neck': (.5, .25), 'chest': (.5, .36), 'hips': (.5, .53),
                  'shoulder_L': (.37, .27), 'elbow_L': (.31, .41), 'wrist_L': (.28, .53), 'hand_L': (.27, .59),
                  'shoulder_R': (.63, .27), 'elbow_R': (.69, .41), 'wrist_R': (.72, .53), 'hand_R': (.73, .59),
                  'hip_L': (.44, .56), 'knee_L': (.43, .76), 'ankle_L': (.43, .94), 'toe_L': (.40, 1.0),
                  'hip_R': (.56, .56), 'knee_R': (.57, .76), 'ankle_R': (.57, .94), 'toe_R': (.60, 1.0)},
        'side': {'head_top': (.48, 0), 'head': (.5, .2), 'neck': (.52, .25), 'chest': (.52, .36), 'hips': (.52, .53),
                 'shoulder_L': (.54, .28), 'elbow_L': (.56, .41), 'wrist_L': (.52, .53), 'hand_L': (.5, .59),
                 'shoulder_R': (.5, .28), 'elbow_R': (.48, .41), 'wrist_R': (.45, .53), 'hand_R': (.43, .59),
                 'hip_L': (.54, .56), 'knee_L': (.52, .76), 'ankle_L': (.56, .94), 'toe_L': (.44, 1.0),
                 'hip_R': (.5, .56), 'knee_R': (.47, .76), 'ankle_R': (.5, .94), 'toe_R': (.38, 1.0)}},
    'quadruped': {
        'side': {'head_top': (.02, .22), 'head': (.14, .24), 'neck': (.22, .34), 'chest': (.32, .42), 'hips': (.72, .42),
                 'tail_1': (.82, .38), 'tail_2': (.92, .3), 'tail_tip': (1.0, .2),
                 'shoulder_L': (.34, .5), 'elbow_L': (.35, .68), 'wrist_L': (.34, .88), 'hand_L': (.32, 1.0),
                 'shoulder_R': (.28, .5), 'elbow_R': (.28, .68), 'wrist_R': (.27, .88), 'hand_R': (.25, 1.0),
                 'hip_L': (.76, .5), 'knee_L': (.78, .68), 'ankle_L': (.74, .87), 'toe_L': (.74, 1.0),
                 'hip_R': (.7, .5), 'knee_R': (.72, .68), 'ankle_R': (.68, .87), 'toe_R': (.68, 1.0)},
        'front': {'head_top': (.5, 0), 'head': (.5, .2), 'neck': (.5, .32), 'chest': (.5, .45), 'hips': (.5, .55),
                  'shoulder_L': (.38, .5), 'elbow_L': (.37, .68), 'wrist_L': (.37, .88), 'hand_L': (.36, 1.0),
                  'shoulder_R': (.62, .5), 'elbow_R': (.63, .68), 'wrist_R': (.63, .88), 'hand_R': (.64, 1.0)}},
    'bird': {
        'front': {'head_top': (.5, 0), 'head': (.5, .2), 'neck': (.5, .3), 'chest': (.5, .42), 'hips': (.5, .66),
                  'shoulder_L': (.33, .38), 'elbow_L': (.22, .5), 'hand_L': (.16, .66),
                  'shoulder_R': (.67, .38), 'elbow_R': (.78, .5), 'hand_R': (.84, .66),
                  'hip_L': (.44, .74), 'knee_L': (.44, .84), 'ankle_L': (.44, .95), 'toe_L': (.4, 1.0),
                  'hip_R': (.56, .74), 'knee_R': (.56, .84), 'ankle_R': (.56, .95), 'toe_R': (.6, 1.0)},
        'side': {'head_top': (.3, 0), 'head': (.32, .2), 'neck': (.38, .3), 'chest': (.44, .44), 'hips': (.56, .64),
                 'shoulder_L': (.5, .4), 'elbow_L': (.64, .5), 'hand_L': (.82, .62), 'shoulder_R': (.46, .42), 'elbow_R': (.6, .52), 'hand_R': (.78, .64),
                 'tail_1': (.7, .7), 'tail_tip': (.98, .8),
                 'hip_L': (.56, .72), 'knee_L': (.56, .84), 'ankle_L': (.56, .95), 'toe_L': (.48, 1.0),
                 'hip_R': (.52, .72), 'knee_R': (.52, .84), 'ankle_R': (.52, .95), 'toe_R': (.44, 1.0)}},
    'fish': {
        'side': {'head_top': (0.0, .5), 'head': (.26, .5), 'chest': (.42, .5), 'hips': (.62, .5), 'tail_1': (.8, .5), 'tail_tip': (1.0, .5),
                 'fin_d': (.45, .2), 'fin_d_tip': (.55, .0), 'fin_p': (.3, .62), 'fin_p_tip': (.4, .85)},
        # 1.5.1: a fish looking at us - a round face-body, the dorsal fin up, the tail fin under it, a side fin
        'front': {'head_top': (.5, .12), 'head': (.5, .62), 'chest': (.5, .7), 'hips': (.5, .8), 'tail_1': (.5, .88), 'tail_tip': (.5, 1.0),
                  'fin_d': (.5, .14), 'fin_d_tip': (.5, .0), 'fin_p': (.24, .5), 'fin_p_tip': (.02, .5)}},
    'arthropod': {
        'side': {'head_top': (0.0, .45), 'head': (.18, .45), 'chest': (.4, .45), 'hips': (.62, .45), 'tail_tip': (1.0, .45),
                 'ant_L': (.08, .3), 'ant_L_tip': (0.0, .0), 'ant_R': (.12, .3), 'ant_R_tip': (.1, .0),
                 'leg1': (.32, .55), 'leg1_k': (.24, .75), 'leg1_t': (.18, 1.0), 'leg2': (.4, .58), 'leg2_k': (.4, .78), 'leg2_t': (.4, 1.0),
                 'leg3': (.48, .55), 'leg3_k': (.58, .75), 'leg3_t': (.66, 1.0)}},
    'serpent': {'side': {}},
}
# bones: (name, from-joint, to-joint, parent, kind)  kind: core | limb | tip | head
B = {
    'biped': [('Hips', 'hips', 'chest', None, 'core'), ('Spine', 'chest', 'neck', 'Hips', 'core'), ('Neck', 'neck', 'head', 'Spine', 'core'),
              ('Head', 'head', 'head_top', 'Neck', 'head'),
              ('Humerus L', 'shoulder_L', 'elbow_L', 'Spine', 'limb'), ('Radius L', 'elbow_L', 'wrist_L', 'Humerus L', 'limb'), ('Carpus L', 'wrist_L', 'hand_L', 'Radius L', 'tip'),
              ('Humerus R', 'shoulder_R', 'elbow_R', 'Spine', 'limb'), ('Radius R', 'elbow_R', 'wrist_R', 'Humerus R', 'limb'), ('Carpus R', 'wrist_R', 'hand_R', 'Radius R', 'tip'),
              ('Femur L', 'hip_L', 'knee_L', 'Hips', 'limb'), ('Tibia L', 'knee_L', 'ankle_L', 'Femur L', 'limb'), ('Tarsus L', 'ankle_L', 'toe_L', 'Tibia L', 'tip'),
              ('Femur R', 'hip_R', 'knee_R', 'Hips', 'limb'), ('Tibia R', 'knee_R', 'ankle_R', 'Femur R', 'limb'), ('Tarsus R', 'ankle_R', 'toe_R', 'Tibia R', 'tip')],
    'quadruped': [('Hips', 'hips', 'chest', None, 'core'), ('Spine', 'chest', 'neck', 'Hips', 'core'), ('Neck', 'neck', 'head', 'Spine', 'core'),
                  ('Head', 'head', 'head_top', 'Neck', 'head'), ('Tail 1', 'tail_1', 'tail_2', 'Hips', 'limb'), ('Tail 2', 'tail_2', 'tail_tip', 'Tail 1', 'tip'),
                  ('Humerus L', 'shoulder_L', 'elbow_L', 'Spine', 'limb'), ('Radius L', 'elbow_L', 'wrist_L', 'Humerus L', 'limb'), ('Carpus L', 'wrist_L', 'hand_L', 'Radius L', 'tip'),
                  ('Humerus R', 'shoulder_R', 'elbow_R', 'Spine', 'limb'), ('Radius R', 'elbow_R', 'wrist_R', 'Humerus R', 'limb'), ('Carpus R', 'wrist_R', 'hand_R', 'Radius R', 'tip'),
                  ('Femur L', 'hip_L', 'knee_L', 'Hips', 'limb'), ('Tibia L', 'knee_L', 'ankle_L', 'Femur L', 'limb'), ('Tarsus L', 'ankle_L', 'toe_L', 'Tibia L', 'tip'),
                  ('Femur R', 'hip_R', 'knee_R', 'Hips', 'limb'), ('Tibia R', 'knee_R', 'ankle_R', 'Femur R', 'limb'), ('Tarsus R', 'ankle_R', 'toe_R', 'Tibia R', 'tip')],
    'bird': [('Hips', 'hips', 'chest', None, 'core'), ('Spine', 'chest', 'neck', 'Hips', 'core'), ('Neck', 'neck', 'head', 'Spine', 'core'),
             ('Head', 'head', 'head_top', 'Neck', 'head'), ('Tail 1', 'tail_1', 'tail_tip', 'Hips', 'tip'),
             ('Wing L', 'shoulder_L', 'elbow_L', 'Spine', 'limb'), ('Wing tip L', 'elbow_L', 'hand_L', 'Wing L', 'tip'),
             ('Wing R', 'shoulder_R', 'elbow_R', 'Spine', 'limb'), ('Wing tip R', 'elbow_R', 'hand_R', 'Wing R', 'tip'),
             ('Femur L', 'hip_L', 'knee_L', 'Hips', 'limb'), ('Tibia L', 'knee_L', 'ankle_L', 'Femur L', 'limb'), ('Tarsus L', 'ankle_L', 'toe_L', 'Tibia L', 'tip'),
             ('Femur R', 'hip_R', 'knee_R', 'Hips', 'limb'), ('Tibia R', 'knee_R', 'ankle_R', 'Femur R', 'limb'), ('Tarsus R', 'ankle_R', 'toe_R', 'Tibia R', 'tip')],
    'fish': [('Body 1', 'chest', 'head', None, 'core'), ('Head', 'head', 'head_top', 'Body 1', 'head'), ('Body 2', 'chest', 'hips', 'Body 1', 'core'),
             ('Tail 1', 'hips', 'tail_1', 'Body 2', 'limb'), ('Tail 2', 'tail_1', 'tail_tip', 'Tail 1', 'tip'),
             ('Fin dorsal', 'fin_d', 'fin_d_tip', 'Body 1', 'tip'), ('Fin pectoral', 'fin_p', 'fin_p_tip', 'Body 1', 'tip')],
    'arthropod': [('Thorax', 'chest', 'head', None, 'core'), ('Head', 'head', 'head_top', 'Thorax', 'head'), ('Abdomen', 'chest', 'hips', 'Thorax', 'core'),
                  ('Abdomen tip', 'hips', 'tail_tip', 'Abdomen', 'tip'),
                  ('Antenna L', 'ant_L', 'ant_L_tip', 'Head', 'tip'), ('Antenna R', 'ant_R', 'ant_R_tip', 'Head', 'tip'),
                  ('Leg 1', 'leg1', 'leg1_k', 'Thorax', 'limb'), ('Leg 1 end', 'leg1_k', 'leg1_t', 'Leg 1', 'tip'),
                  ('Leg 2', 'leg2', 'leg2_k', 'Thorax', 'limb'), ('Leg 2 end', 'leg2_k', 'leg2_t', 'Leg 2', 'tip'),
                  ('Leg 3', 'leg3', 'leg3_k', 'Thorax', 'limb'), ('Leg 3 end', 'leg3_k', 'leg3_t', 'Leg 3', 'tip')],
}
SEGS = 8
B['serpent'] = [('Head', 'seg0', 'head_top', None, 'head')] + [('Segment %d' % i, 'seg%d' % (i - 1), 'seg%d' % i, 'Head' if i == 1 else 'Segment %d' % (i - 1), 'limb')
                                                                for i in range(1, SEGS)]
# rotation limits (degrees, relative to the parent) - the prompt editor and the drag editor stay inside them
LIMITS = {'Neck': (-35, 35), 'Head': (-40, 40), 'Spine': (-30, 30), 'Hips': (-25, 25), 'Humerus': (-170, 170), 'Radius': (-150, 150),
          'Carpus': (-70, 70), 'Femur': (-100, 100), 'Tibia': (-140, 140), 'Tarsus': (-45, 45), 'Tail': (-60, 60), 'Wing': (-120, 120),
          'Wing tip': (-90, 90), 'Fin': (-45, 45), 'Body': (-30, 30), 'Antenna': (-40, 40), 'Leg': (-60, 60), 'Abdomen': (-25, 25),
          'Thorax': (-20, 20), 'Segment': (-45, 45)}
PLAN_FA = {'biped': 'دوپا (انسان‌نما)', 'quadruped': 'چهارپا', 'bird': 'پرنده', 'fish': 'ماهی / آبزی', 'arthropod': 'حشره / بندپا', 'serpent': 'مار / کرم'}
JOINT_FA = {'head_top': 'نوک سر', 'head': 'سر', 'neck': 'گردن', 'chest': 'سینه', 'hips': 'کمر / لگن', 'shoulder': 'شانه', 'elbow': 'آرنج',
            'wrist': 'مچ دست', 'hand': 'نوک دست', 'hip': 'ران', 'knee': 'زانو', 'ankle': 'مچ پا', 'toe': 'نوک پا', 'tail': 'دم', 'fin': 'باله',
            'ant': 'شاخک', 'leg': 'پا', 'seg': 'بند'}

_KW = [('serpent', r'snake|serpent|worm|eel|python|cobra|viper|caterpillar|larva|mار|مار|کرم'),
       ('fish', r'fish|shark|whale|dolphin|salmon|tuna|goldfish|seahorse|ray\b|manta|orca|ماهی|کوسه|نهنگ|دلفین'),
       ('arthropod', r'ant\b|ants\b|bee\b|beetle|spider|crab|lobster|shrimp|scorpion|insect|bug\b|fly\b|mosquito|cockroach|grasshopper|mantis|مورچه|زنبور|عنکبوت|خرچنگ|حشره|سوسک'),
       ('bird', r'bird|chicken|hen|rooster|duck|goose|owl|eagle|parrot|pigeon|crow|seagull|swan|flamingo|ostrich|penguin|پرنده|مرغ|خروس|اردک|جغد|عقاب|طوطی|کبوتر|پنگوئن'),
       ('quadruped', r'\bcat\b|kitten|dog|puppy|horse|cow|sheep|goat|pig|lion|tiger|wolf|fox|bear|deer|elephant|rhino|hippo|giraffe|camel|zebra|rabbit|mouse|rat\b|hamster|squirrel|crocodile|lizard|gecko|turtle|tortoise|گربه|سگ|اسب|گاو|گوسفند|بز|خوک|شیر|ببر|گرگ|روباه|خرس|آهو|فیل|زرافه|شتر|خرگوش|موش|سنجاب|تمساح|مارمولک|لاک ?پشت'),
       ('biped', r'man\b|woman|person|human|boy|girl|king|queen|soldier|knight|pharaoh|viking|caveman|scientist|monkey|ape|gorilla|chimp|kangaroo|meerkat|robot|مرد|زن|انسان|پسر|دختر|پادشاه|ملکه|سرباز|میمون|گوریل|کانگورو')]


def guess_type(text='', alpha=None):
    t = str(text or '').lower()
    for k, rx in _KW:
        if re.search(rx, t, re.I):
            # an anthropomorphic animal that stands like a person stays biped
            if k in ('quadruped',) and re.search(r'standing upright|on two legs|bipedal|wearing|holds?|holding|ایستاده', t):
                return 'biped'
            return k
    if alpha is not None:
        x0, y0, x1, y1 = bbox(alpha)
        if (x1 - x0) > 1.35 * (y1 - y0):
            return 'quadruped'
    return 'biped'


def bbox(alpha, thr=40):
    ys, xs = np.nonzero(alpha > thr)
    if not len(xs):
        return 0, 0, alpha.shape[1], alpha.shape[0]
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def dist_map(mask, max_iter=40):
    """approximate distance to the outside (number of erosions survived) - PIL MinFilter, fast, no scipy"""
    im = Image.fromarray(mask.astype(np.uint8) * 255)
    acc = np.zeros(mask.shape, np.float32)
    for _ in range(max_iter):
        a = np.asarray(im) > 0
        if not a.any():
            break
        acc += a
        im = im.filter(ImageFilter.MinFilter(3))
    return acc


def _view_kind(view):
    return 'side' if str(view or '').startswith(('profile', '3q', 'side')) else 'front'


def template(plan, view='front', span=(0.0, 1.0)):
    tv = T[plan]
    kind = _view_kind(view)
    tmpl = dict(tv.get(kind) or tv.get('side') or tv.get('front') or {})
    if str(view).startswith('3q') and 'front' in tv:
        # three-quarter: the front pose turned a little - the side away from the camera narrows, everything shifts toward the facing
        # side; left / right keep their front order (no crossed shoulders)
        dr = 1 if str(view).endswith('_right') else -1
        tmpl = {k: (0.5 + (x - 0.5) * (0.86 if (x - 0.5) * dr < 0 else 1.0) + 0.025 * dr, y) for k, (x, y) in tv['front'].items()}
        view = '3q'
    if str(view).endswith('_right'):
        tmpl = {k: (1 - x, y) for k, (x, y) in tmpl.items()}
    top, bot = span
    out = {}
    for k, (x, y) in tmpl.items():
        if y < top - 0.02 or y > bot + 0.02:
            continue                                 # outside the frame at this distance (a close-up has no knees)
        out[k] = (x, (y - top) / max(0.05, bot - top))
    return out


def view_of(rgba, plan, view='front', work=420):
    """the view the picture really shows: an animal drawn side-on faces where its head is (whatever the shot asked for)"""
    if plan not in ('quadruped', 'fish', 'arthropod', 'bird'):
        return view
    a = np.asarray(rgba)[..., 3] if np.asarray(rgba).ndim == 3 else np.asarray(rgba)
    H, W = a.shape
    s = min(1.0, work / float(max(H, W)))
    sm = np.asarray(Image.fromarray(a).resize((max(1, int(W * s)), max(1, int(H * s))), Image.BILINEAR)) > 100
    x0, y0, x1, y1 = bbox(sm.astype(np.uint8) * 255)
    if plan == 'bird' and _view_kind(view) != 'side':
        return view
    if (x1 - x0) > (y1 - y0) * 1.1 or _view_kind(view) == 'side' or plan == 'arthropod':   # 1.5.1: a fish facing us (taller than wide) stays front
        return 'profile_' + facing_of(sm, dist_map(sm), (x0, y0, x1, y1))
    return view


def fit(rgba, plan, view='front', span=(0.0, 1.0), work=420):
    """template -> the character's silhouette. -> {joint: [x, y]} in image pixels"""
    a = np.asarray(rgba)[..., 3] if np.asarray(rgba).ndim == 3 else np.asarray(rgba)
    H, W = a.shape
    s = min(1.0, work / float(max(H, W)))
    sm = np.asarray(Image.fromarray(a).resize((max(1, int(W * s)), max(1, int(H * s))), Image.BILINEAR)) > 100
    if plan == 'serpent':
        return {k: [x / s, y / s] for k, (x, y) in _chain(sm).items()}
    x0, y0, x1, y1 = bbox(sm.astype(np.uint8) * 255)
    dm = dist_map(sm)
    if plan in ('quadruped', 'fish', 'arthropod') or (plan == 'bird' and _view_kind(view) == 'side'):
        # animals: how the picture is really drawn wins over the shot's wish (a wide dog is side-on; its head is the thick end)
        if (x1 - x0) > (y1 - y0) * 1.1 or _view_kind(view) == 'side' or plan == 'arthropod':
            view = 'profile_' + facing_of(sm, dm, (x0, y0, x1, y1))
    tm = template(plan, view, span)
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    J = {k: [x0 + x * bw, y0 + y * bh] for k, (x, y) in tm.items()}
    r = max(3, int(0.05 * math.hypot(bw, bh)))
    fixed = set()
    if plan in ('biped', 'bird') and (_view_kind(view) == 'front' or (plan == 'biped' and str(view).startswith('3q'))):
        _extremities(sm, J, (x0, y0, x1, y1), plan)
    if plan == 'biped' and str(view).startswith(('profile', 'side')) and np.asarray(rgba).ndim == 3:
        rgb_sm = np.asarray(Image.fromarray(np.asarray(rgba)[..., :3]).resize((sm.shape[1], sm.shape[0]), Image.NEAREST)).astype(np.float32)
        fixed |= _profile_biped(rgb_sm, sm, dm, J, (x0, y0, x1, y1), 'right' if str(view).endswith('_right') else 'left')
    if _view_kind(view) == 'side' and plan in ('quadruped', 'bird', 'fish'):
        fc = 'right' if str(view).endswith('_right') else 'left'
        if plan == 'quadruped':
            _legs4(sm, J, (x0, y0, x1, y1), fc)
        _tail(sm, dm, J, (x0, y0, x1, y1), fc, 0.9 if plan == 'bird' else 0.7)
        if plan in ('quadruped', 'bird'):
            fixed |= _head_side(sm, dm, J, (x0, y0, x1, y1), fc)
        if plan == 'bird' and np.asarray(rgba).ndim == 3:
            rgb_sm = np.asarray(Image.fromarray(np.asarray(rgba)[..., :3]).resize((sm.shape[1], sm.shape[0]), Image.NEAREST)).astype(np.float32)
            fixed |= _side_wing(rgb_sm, sm, dm, J, (x0, y0, x1, y1), fc)
    tips = {b[2]: b[1] for b in B[plan] if b[4] in ('tip', 'head')}
    for k, (x, y) in list(J.items()):
        if k in tips and tips[k] in J and k not in fixed:   # a tip: march from its joint along the bone to the end of the silhouette
            px, py = J[tips[k]]
            dx, dy = x - px, y - py
            L = math.hypot(dx, dy) or 1
            dx, dy = dx / L, dy / L
            t, last = 0.0, (x, y)
            while t < 2.2 * L:
                qx, qy = int(px + dx * t), int(py + dy * t)
                if not (0 <= qx < sm.shape[1] and 0 <= qy < sm.shape[0]):
                    break
                if sm[qy, qx]:
                    last = (qx, qy)
                elif t > 0.4 * L:
                    break
                t += 1
            J[k] = [float(last[0]), float(last[1])]
            continue
        if (k.startswith('tail') and _view_kind(view) == 'side') or k in fixed:
            continue                                  # found along the tail itself / by the head finder
        xi, yi = int(round(x)), int(round(y))
        ya, yb, xa, xb = max(0, yi - r), min(sm.shape[0], yi + r + 1), max(0, xi - r), min(sm.shape[1], xi + r + 1)
        win = dm[ya:yb, xa:xb]
        if win.size and win.max() > 0:                # centre of the limb near the template point (closer = better)
            yy, xx = np.mgrid[ya:yb, xa:xb]
            sc = win - 1.0 * np.hypot(xx - x, yy - y)      # follow the limb's centre line, but only where it pays more than the move
            j = np.unravel_index(int(np.argmax(sc)), sc.shape)
            J[k] = [float(xa + j[1]), float(ya + j[0])]
    J = snap_inside(sm.astype(np.uint8) * 255, J, r=max(4, int(0.12 * max(bw, bh))))
    return {k: [round(v[0] / s, 1), round(v[1] / s, 1)] for k, v in J.items()}


def _runs(row):
    idx = np.nonzero(row)[0]
    if not len(idx):
        return []
    out, st = [], idx[0]
    for a, b in zip(idx, idx[1:]):
        if b != a + 1:
            out.append((st, a)); st = b
    out.append((st, idx[-1]))
    return out


def _legs4(sm, J, box, fc):
    """side-on four-legged animal: the legs are the separate columns under the belly -> front pair (head side) and hind pair"""
    x0, y0, x1, y1 = box
    bh = y1 - y0
    yb = int(y0 + 0.86 * bh)
    runs = [r for r in _runs(sm[yb]) if r[1] - r[0] >= 2]
    if len(runs) < 2:
        return
    cx = (x0 + x1) / 2.0
    head_side = (lambda r: (r[0] + r[1]) / 2.0 < cx) if fc == 'left' else (lambda r: (r[0] + r[1]) / 2.0 > cx)
    front = [r for r in runs if head_side(r)]
    hind = [r for r in runs if not head_side(r)]
    for grp, names in ((front, ('shoulder', 'elbow', 'wrist', 'hand')), (hind, ('hip', 'knee', 'ankle', 'toe'))):
        if not grp:
            continue
        grp = sorted(grp, key=lambda r: r[0])
        if len(grp) == 1:                       # both legs of the pair overlap: one column, L slightly behind
            m = (grp[0][0] + grp[0][1]) / 2.0; w = grp[0][1] - grp[0][0]
            xs = {'L': m + w * 0.12, 'R': m - w * 0.12}
        else:
            a, b = grp[0], grp[-1]
            xa, xb = (a[0] + a[1]) / 2.0, (b[0] + b[1]) / 2.0
            # the far leg (L) is the one further from the head
            xs = {'L': xb, 'R': xa} if fc == 'left' else {'L': xa, 'R': xb}
        for side, xv in xs.items():
            for n in names:
                k = n + '_' + side
                if k in J:
                    dxv = xv - J[names[-1] + '_' + side][0] if names[-1] + '_' + side in J else 0
                    J[k] = [J[k][0] + dxv if n == names[0] else xv, J[k][1]]
            # the top joint stays inside the body above its leg
            if names[0] + '_' + side in J:
                J[names[0] + '_' + side][0] = xv


def _profile_biped(rgb, sm, dm, J, box, fc):
    """a person seen from the side: the silhouette hides the limbs, the colours show them.
    near arm = the elongated patch over the torso whose colour is not the torso's (skin / sleeve) -> shoulder at its top, hand at its bottom;
    legs = the columns under the hips, split by colour when the two legs overlap (the far leg is usually darker)"""
    x0, y0, x1, y1 = box
    bh = max(1, y1 - y0)
    got = set()
    cx = J['chest'][0]
    ys_ = int(J['neck'][1] + 0.02 * bh) if 'neck' in J else int(y0 + 0.26 * bh)
    yh = int(J['hips'][1]) if 'hips' in J else int(y0 + 0.53 * bh)
    # the torso colour: the middle of the chest
    tx0, tx1 = int(cx - 0.04 * bh), int(cx + 0.04 * bh)
    patch = rgb[int(ys_ + 0.06 * bh):yh, max(0, tx0):tx1][sm[int(ys_ + 0.06 * bh):yh, max(0, tx0):tx1]]
    rows = np.arange(sm.shape[0])[:, None]
    band = sm & (rows >= ys_) & (rows <= yh + 0.12 * bh)
    if len(patch) > 20 and band.any():
        tcol = np.median(patch, 0)
        cand = band & (np.abs(rgb - tcol).sum(2) > 80)
        upper = cand & (rows <= (ys_ + yh) / 2.0)
        if upper.sum() > 15:
            acol = np.median(rgb[upper], 0)
            arm = cand & (np.abs(rgb - acol).sum(2) < 60)
            yy, xx = np.nonzero(arm)
            if len(yy) > 20 and (yy.max() - yy.min()) > 0.15 * bh:
                top = yy <= yy.min() + 0.03 * bh
                bot = yy >= yy.max() - 0.03 * bh
                sh = [float(xx[top].mean()), float(yy.min() + 0.02 * bh)]
                hd = [float(xx[bot].mean()), float(yy.max())]
                def at(f):
                    y = sh[1] + (hd[1] - sh[1]) * f
                    r = np.abs(yy - y) <= 0.012 * bh
                    return [float(xx[r].mean()) if r.any() else sh[0] + (hd[0] - sh[0]) * f, float(y)]
                near, far = ('R', 'L') if fc == 'right' else ('L', 'R')    # the screen-side arm is in front
                for side, dx in ((near, 0.0), (far, -0.03 * bh if fc == 'right' else 0.03 * bh)):
                    for k, f in (('shoulder', 0.0), ('elbow', 0.47), ('wrist', 0.86), ('hand', 1.0)):
                        if k + '_' + side in J:
                            q = sh if f == 0.0 else hd if f == 1.0 else at(f)
                            J[k + '_' + side] = [q[0] + dx, q[1]]
                            got.add(k + '_' + side)
    # legs
    yk = int(y0 + 0.76 * bh)
    runs = [r for r in _runs(sm[yk]) if r[1] - r[0] >= 2]
    if runs:
        if len(runs) >= 2:
            runs = sorted(runs, key=lambda r: r[1] - r[0])[-2:]
            cols = sorted(((r[0] + r[1]) / 2.0) for r in runs)
        else:
            r0, r1 = runs[0]
            row = rgb[yk, r0:r1 + 1]
            jump = np.abs(np.diff(row, axis=0)).sum(1) if len(row) > 2 else np.zeros(1)
            j = int(np.argmax(jump)) if len(jump) else 0
            if len(jump) and jump[j] > 25 and 0.2 < j / float(max(1, r1 - r0)) < 0.8:
                cols = [(r0 + r0 + j) / 2.0, (r0 + j + 1 + r1) / 2.0]
            else:
                w = r1 - r0
                cols = [(r0 + r1) / 2.0 - w * 0.12, (r0 + r1) / 2.0 + w * 0.12]
        # the leg nearer the facing side is the near (screen) leg
        near, far = ('R', 'L') if fc == 'right' else ('L', 'R')
        xs = {near: cols[-1], far: cols[0]} if fc == 'right' else {near: cols[0], far: cols[-1]}
        for side, xv in xs.items():
            for k in ('hip', 'knee', 'ankle'):
                if k + '_' + side in J:
                    J[k + '_' + side][0] = xv
                    got.add(k + '_' + side)
            if 'toe_' + side in J:
                J['toe_' + side] = [xv + (0.06 if fc == 'right' else -0.06) * bh, J['toe_' + side][1]]
    return got


def _mode(px):
    """the most common colour (quantised) of a set of pixels"""
    q = (np.asarray(px, np.int32) // 24)
    key = q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]
    u, cnt = np.unique(key, return_counts=True)
    return np.asarray(px, np.float32)[key == u[int(np.argmax(cnt))]].mean(0)


def _side_wing(rgb, sm, dm, J, box, fc):
    """a bird seen from the side: the folded near wing is the patch of another colour lying deep inside the body.
    shoulder = its front-top end, wing tip = its far end (back / down); the far wing is a copy behind (see cut)"""
    x0, y0, x1, y1 = box
    bh = max(1, y1 - y0)
    deep = dm >= max(2.0, 0.3 * float(dm.max()))
    if not deep.any():
        return set()
    cx, cy = J['chest'] if 'chest' in J else ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    hx, hy = J['hips'] if 'hips' in J else (cx, cy)
    yy_, xx_ = np.mgrid[0:sm.shape[0], 0:sm.shape[1]]
    near_body = deep & (np.hypot(xx_ - (cx + hx) / 2.0, yy_ - (cy + hy) / 2.0) < 0.35 * bh)
    if near_body.sum() < 30:
        return set()
    body = _mode(rgb[sm])                              # the bird's main colour (a median would mix body and wing)
    mx, my = (cx + hx) / 2.0, (cy + hy) / 2.0
    R = 0.95 * float(dm[near_body].max())               # the body's own radius: the tail / head of the same colour lie outside it
    cand = sm & (np.abs(rgb - body).sum(2) > 70) & (np.hypot(xx_ - mx, yy_ - my) < max(R, 0.2 * bh))
    if 'head' in J:                                   # the head (eye, beak) is not the wing
        cand &= np.hypot(xx_ - J['head'][0], yy_ - J['head'][1]) > 0.18 * bh
    if cand.sum() < 0.01 * sm.sum():
        return set()
    wc = _mode(rgb[cand])
    wing = cand & (np.abs(rgb - wc).sum(2) < 60)
    ys, xs = np.nonzero(wing)
    if len(ys) < 20:
        return set()
    sgn = 1 if fc == 'right' else -1                  # front = the facing side
    # the wing's own long axis (through its middle): shoulder = the front end, tip = the back end
    c = np.array([xs.mean(), ys.mean()])
    P = np.stack([xs - c[0], ys - c[1]], 1).astype(np.float64)
    w_, v_ = np.linalg.eigh(P.T @ P)
    ax = v_[:, int(np.argmax(w_))]
    if ax[0] * sgn < 0:
        ax = -ax                                      # pointing to the front
    pr = P @ ax
    sh = (float(c[0] + ax[0] * np.percentile(pr, 94)), float(c[1] + ax[1] * np.percentile(pr, 94)))
    tip = (float(c[0] + ax[0] * np.percentile(pr, 3)), float(c[1] + ax[1] * np.percentile(pr, 3)))
    el = (sh[0] + (tip[0] - sh[0]) * 0.5, sh[1] + (tip[1] - sh[1]) * 0.5)
    near = 'R' if fc == 'right' else 'L'
    far = 'L' if near == 'R' else 'R'
    got = set()
    for side, dx in ((near, 0.0), (far, -sgn * 0.03 * bh)):
        for k, q in (('shoulder', sh), ('elbow', el), ('hand', tip)):
            J[k + '_' + side] = [q[0] + dx, q[1] - (0.01 * bh if side == far else 0.0)]
            got.add(k + '_' + side)
    return got


def _head_side(sm, dm, J, box, fc):
    """side-on animal: the head = the thickest blob at the facing end; head joint where it meets the neck, neck between it and the chest"""
    x0, y0, x1, y1 = box
    bw = x1 - x0
    za, zb = (x0, int(x0 + 0.32 * bw)) if fc == 'left' else (int(x1 - 0.32 * bw), x1)
    zone = dm[:, za:zb].copy()
    yb = int(y0 + 0.62 * (y1 - y0))                  # not the legs
    zone[yb:] = 0
    if zone.max() <= 0:
        return set()
    hy, hx = np.unravel_index(int(np.argmax(zone)), zone.shape)
    hx += za
    rh = float(dm[hy, hx])
    cx, cy = J.get('chest', [(x0 + x1) / 2.0, (y0 + y1) / 2.0])
    vx, vy = cx - hx, cy - hy
    L = math.hypot(vx, vy) or 1.0
    vx, vy = vx / L, vy / L
    hx, hy = float(hx), float(hy)
    head = [hx + vx * rh * 0.75, hy + vy * rh * 0.75]
    J['head'] = head
    if 'neck' in J:
        J['neck'] = [(head[0] + cx) / 2.0, (head[1] + cy) / 2.0]
    if 'head_top' in J:                              # from the joint through the centre: the tip march finds the snout / crown
        J['head_top'] = [hx - vx * rh, hy - vy * rh]
    return {'head', 'neck'}


def _tail(sm, dm, J, box, fc, low=0.7):
    """the tail = the thin part that sticks out on the side away from the head (a bird's hangs low: low=0.9)"""
    if 'hips' not in J or 'tail_tip' not in J:
        return
    x0, y0, x1, y1 = box
    yb = int(y0 + low * (y1 - y0))
    band = sm[y0:yb]
    cols = np.nonzero(band.any(0))[0]
    if not len(cols):
        return
    xe = cols.max() if fc == 'left' else cols.min()
    rows = np.nonzero(band[:, xe])[0]
    tip = (float(xe), float(y0 + rows.mean()))
    hx, hy = J['hips']
    body = float(dm[int(min(dm.shape[0] - 1, max(0, hy))), int(min(dm.shape[1] - 1, max(0, hx)))]) or 1.0
    # walk back from the tip along the thin part (follow the ridge of the distance map) until it gets thick
    path = [tip]
    x, y = tip
    for _ in range(int(2 * (x1 - x0))):
        xi, yi = int(x), int(y)
        best, bv = None, -1e9
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = xi + dx, yi + dy
                if (dx or dy) and 0 <= nx < sm.shape[1] and 0 <= ny < sm.shape[0] and sm[ny, nx]:
                    toward = -((nx - hx) ** 2 + (ny - hy) ** 2) ** 0.5
                    v = dm[ny, nx] * 2.0 + toward
                    if v > bv and (nx, ny) not in path[-6:]:
                        bv, best = v, (nx, ny)
        if best is None:
            break
        x, y = best
        path.append((float(x), float(y)))
        if dm[int(y), int(x)] > body * 0.55:
            break
    if len(path) < 6:
        return
    base = path[-1]
    J['tail_tip'] = [tip[0], tip[1]]
    if 'tail_1' in J:
        J['tail_1'] = [base[0], base[1]]
    if 'tail_2' in J:
        mid = path[len(path) // 2]
        J['tail_2'] = [mid[0], mid[1]]


def facing_of(sm, dm=None, box=None):
    """'left' | 'right': the side of the silhouette that carries the head (the thicker upper end)"""
    dm = dist_map(sm) if dm is None else dm
    x0, y0, x1, y1 = box or bbox(sm.astype(np.uint8) * 255)
    bw = max(1, x1 - x0)
    q = max(1, int(bw * 0.2))                         # the outer fifth: a head is a blob there, a tail is a thin line
    yb = y0 + int((y1 - y0) * 0.75)
    L = dm[y0:yb, x0:x0 + q]; R = dm[y0:yb, x1 - q:x1]
    l = float(L.max()) if L.size else 0.0
    r = float(R.max()) if R.size else 0.0

    def top(c0, c1):                                  # a head usually rises above the back
        cols = sm[y0:yb, c0:c1]
        rows = np.nonzero(cols.any(1))[0]
        return float(rows[0]) if len(rows) else float(yb - y0)
    q2 = max(1, int(bw * 0.25))
    tl, tr = top(x0, x0 + q2), top(x1 - q2, x1)
    l += max(0.0, tr - tl) * 0.25
    r += max(0.0, tl - tr) * 0.25
    return 'right' if r > l * 1.08 else 'left'


def _extremities(sm, J, box, plan):
    """front view: the hands are the silhouette's far left / right points at arm height, the feet its lowest points;
    elbows and wrists are then spread between shoulder and hand"""
    x0, y0, x1, y1 = box
    bh = y1 - y0
    cx = (x0 + x1) / 2.0
    ya, yb = int(y0 + 0.28 * bh), int(y0 + 0.78 * bh)
    band = sm[ya:yb]
    for side, sgn in (('L', -1), ('R', 1)):
        if 'hand_' + side in J and 'shoulder_' + side in J and band.any():
            cols = np.nonzero(band.any(0))[0]
            xe = cols.min() if sgn < 0 else cols.max()
            rows = np.nonzero(band[:, xe])[0]
            if len(rows) and abs(xe - cx) > abs(J['hand_' + side][0] - cx) * 0.9:
                hx, hy = float(xe), float(ya + rows.mean())
                sx, sy = J['shoulder_' + side]
                J['hand_' + side] = [hx, hy]
                if 'wrist_' + side in J:
                    J['wrist_' + side] = [hx + (sx - hx) * 0.14, hy + (sy - hy) * 0.14]
                if 'elbow_' + side in J:
                    J['elbow_' + side] = [sx + (hx - sx) * 0.5, sy + (hy - sy) * 0.5]
        if 'toe_' + side in J:
            half = sm[:, :int(cx)] if sgn < 0 else sm[:, int(cx):]
            rws = np.nonzero(half.any(1))[0]
            if len(rws):
                yl = rws.max()
                xs_ = np.nonzero(half[yl])[0]
                fx = float(xs_.mean() + (0 if sgn < 0 else int(cx)))
                J['toe_' + side] = [fx, float(yl)]
                if 'ankle_' + side in J:
                    J['ankle_' + side] = [J['ankle_' + side][0], min(J['ankle_' + side][1], yl - 0.04 * bh)]


def _chain(sm):
    """snake / worm: points along the body (principal axis, centre of each slice)"""
    ys, xs = np.nonzero(sm)
    if len(xs) < 20:
        return {}
    P = np.stack([xs, ys], 1).astype(np.float32)
    c = P.mean(0)
    u, sv, vt = np.linalg.svd(P - c, full_matrices=False)
    ax = vt[0]
    t = (P - c) @ ax
    lo, hi = t.min(), t.max()
    out = {}
    for i in range(SEGS):
        a, b = lo + (hi - lo) * i / SEGS, lo + (hi - lo) * (i + 1) / SEGS
        m = (t >= a) & (t <= b)
        q = P[m].mean(0) if m.any() else c + ax * (a + b) / 2
        out['seg%d' % i] = (float(q[0]), float(q[1]))
    e = c + ax * lo
    out['head_top'] = (float(e[0]), float(e[1]))
    # the head is the thicker end
    dm = dist_map(sm)
    def thick_at(q):
        x, y = int(q[0]), int(q[1])
        return float(dm[max(0, y - 3):y + 4, max(0, x - 3):x + 4].max()) if 0 <= y < dm.shape[0] and 0 <= x < dm.shape[1] else 0.0
    if thick_at(out['seg%d' % (SEGS - 1)]) > thick_at(out['seg0']) * 1.15:
        segs = [out['seg%d' % i] for i in range(SEGS)][::-1]
        e = c + ax * hi
        out = {'seg%d' % i: q for i, q in enumerate(segs)}
        out['head_top'] = (float(e[0]), float(e[1]))
    return out


AI_PROMPT = """Look at this cartoon / photo character cut-out ({w}x{h} px). Find its skeleton for animation.
Body plan candidates: biped, quadruped, bird, fish, arthropod, serpent. Pick the plan that fits how it is DRAWN (an animal standing upright like a person = biped).
Return ONLY JSON: {{"plan": "...", "facing": "front|left|right|back", "joints": {{"<name>": [x, y], ...}}}}
x, y in pixels of this image. Use exactly these joint names for the plan you pick (skip joints that are not visible):
{names}"""


def ai_joints(rgba, ask, hint_plan=None):
    """Gemini finds the plan and the joints. ask(prompt, png_b64) -> dict. -> (plan, facing, joints) or None"""
    import base64, io
    im = Image.fromarray(np.asarray(rgba)) if not isinstance(rgba, Image.Image) else rgba
    im = im.convert('RGBA')
    s = min(1.0, 768.0 / max(im.size))
    sm = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))))
    bg = Image.new('RGB', sm.size, (255, 255, 255)); bg.paste(sm, (0, 0), sm)
    buf = io.BytesIO(); bg.save(buf, 'PNG')
    names = '\n'.join('%s: %s' % (p, ', '.join(sorted({j for b in B[p] for j in b[1:3]}))) for p in PLANS if p != 'serpent')
    try:
        r = ask(AI_PROMPT.format(w=sm.width, h=sm.height, names=names), base64.b64encode(buf.getvalue()).decode())
    except Exception:
        return None
    if not isinstance(r, dict) or r.get('plan') not in PLANS:
        return None
    a = np.asarray(im)[..., 3]
    J = {}
    valid = {j for b in B[r['plan']] for j in b[1:3]}
    for k, v in (r.get('joints') or {}).items():
        try:
            x, y = float(v[0]) / s, float(v[1]) / s
        except (TypeError, ValueError, IndexError):
            continue
        if k in valid and 0 <= x < im.width and 0 <= y < im.height:
            J[k] = [round(x, 1), round(y, 1)]
    if len(J) < 4:
        return None
    J = snap_inside(a, J)
    fc = r.get('facing') if r.get('facing') in ('front', 'left', 'right', 'back') else 'front'
    return r['plan'], fc, J


def snap_inside(alpha, J, r=40):
    """a joint the AI put just outside the silhouette moves to the nearest pixel inside"""
    m = alpha > 100
    H, W = m.shape
    out = {}
    for k, (x, y) in J.items():
        xi, yi = int(min(W - 1, max(0, x))), int(min(H - 1, max(0, y)))
        if m[yi, xi]:
            out[k] = [x, y]; continue
        ya, yb, xa, xb = max(0, yi - r), min(H, yi + r + 1), max(0, xi - r), min(W, xi + r + 1)
        yy, xx = np.nonzero(m[ya:yb, xa:xb])
        if len(xx):
            i = int(np.argmin((xx + xa - x) ** 2 + (yy + ya - y) ** 2))
            out[k] = [float(xx[i] + xa), float(yy[i] + ya)]
        else:
            out[k] = [x, y]
    return out


def bones_of(plan, J):
    """bones whose two joints exist"""
    return [b for b in B[plan] if b[1] in J and b[2] in J]


def limit_of(bone):
    for k in sorted(LIMITS, key=len, reverse=True):
        if bone.startswith(k):
            return LIMITS[k]
    return (-60, 60)


def _seg_dist(xx, yy, a, b):
    ax, ay = a; bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy or 1e-6
    t = np.clip(((xx - ax) * dx + (yy - ay) * dy) / L2, 0, 1)
    return np.hypot(xx - (ax + t * dx), yy - (ay + t * dy))


def z_order(plan, view, names):
    """back to front"""
    side = _view_kind(view) == 'side'
    fs = 'R' if str(view).endswith('_left') else 'L'    # the side away from the camera (facing right -> L is behind)
    def z(n):
        far = n.endswith(' ' + fs) and side
        near = n.endswith(' ' + ('L' if fs == 'R' else 'R')) and side
        base = {'Femur': 2, 'Tibia': 2, 'Tarsus': 2, 'Tail': 1, 'Fin pectoral': 9, 'Fin dorsal': 1, 'Hips': 4, 'Body 2': 4, 'Abdomen': 4,
                'Spine': 5, 'Body 1': 5, 'Thorax': 5, 'Humerus': 7, 'Radius': 7, 'Carpus': 7, 'Wing': 7, 'Leg': 6, 'Neck': 8, 'Head': 10,
                'Antenna': 9, 'Segment': 5}
        v = next((base[k] for k in sorted(base, key=len, reverse=True) if n.startswith(k)), 5)
        if plan == 'serpent' and n.startswith('Segment'):
            v = 5 - int(n.split()[-1]) * 0.01
        if far:
            v -= 3.5
        elif near:
            v += 0.5
        if n.startswith(('Radius', 'Tibia', 'Wing tip', 'Leg 1 end', 'Leg 2 end', 'Leg 3 end')):
            v += 0.1
        if n.startswith(('Carpus', 'Tarsus')):
            v += 0.2
        return v
    return sorted(names, key=z)


def _outline(kn, sil):
    """the outline of a part whose edge is partly hidden by a limb: each row's left / right edge where it is a real edge
    (next to the background), interpolated from the neighbouring rows where the limb covers it"""
    H, W = kn.shape
    rows = np.nonzero(kn.any(1))[0]
    out = np.zeros_like(kn)
    if len(rows) < 3:
        return kn.copy()
    y0, y1 = rows.min(), rows.max()
    Ls, Rs, okL, okR = [], [], [], []
    for y in range(y0, y1 + 1):
        xs_ = np.nonzero(kn[y])[0]
        if not len(xs_):
            Ls.append(0); Rs.append(0); okL.append(False); okR.append(False)
            continue
        l, r = xs_.min(), xs_.max()
        Ls.append(l); Rs.append(r)
        okL.append(l == 0 or not sil[y, l - 1])
        okR.append(r == W - 1 or not sil[y, r + 1])
    yy = np.arange(y0, y1 + 1)
    Ls, Rs, okL, okR = np.array(Ls, float), np.array(Rs, float), np.array(okL), np.array(okR)
    if okL.sum() >= 2:
        Ls = np.where(okL, Ls, np.interp(yy, yy[okL], Ls[okL]))
    if okR.sum() >= 2:
        Rs = np.where(okR, Rs, np.interp(yy, yy[okR], Rs[okR]))
    gx = np.arange(W)[None, :]
    out[y0:y1 + 1] = (gx >= Ls[:, None] - 1) & (gx <= Rs[:, None] + 1)
    return out & sil


def _inpaint(rgb, known, hole, iters=80):
    """fill the hole from the known pixels around it (colour diffusion, no extra libraries)"""
    col = rgb.astype(np.float32) * known[..., None]
    w = known.astype(np.float32)
    out = rgb.astype(np.float32).copy()
    todo = hole.copy()
    for _ in range(iters):
        if not todo.any():
            break
        pc = np.pad(col, ((1, 1), (1, 1), (0, 0))); pw = np.pad(w, 1)
        sc = sum(pc[dy:dy + col.shape[0], dx:dx + col.shape[1]] for dy in range(3) for dx in range(3))
        sw = sum(pw[dy:dy + w.shape[0], dx:dx + w.shape[1]] for dy in range(3) for dx in range(3))
        new = todo & (sw > 0)
        if not new.any():
            break
        out[new] = sc[new] / sw[new][:, None]
        col[new] = out[new]; w[new] = 1.0
        todo &= ~new
    if todo.any():
        m = known | ~todo
        out[todo] = np.median(out[m], 0) if m.any() else 128
    return out.clip(0, 255).astype(np.uint8)


def _rest_exact(out, a, reach=3):
    """1.5.1: at rest the pieces give back the picture exactly. Painted fill (under a limb, round a pivot) stays only where
    a piece in front covers it. A seen pixel that is not the picture's: right by a piece in front it is that piece's own edge
    (it goes there - a raised arm takes its edge along, no skin left on the shirt); elsewhere this piece shows the original"""
    H, W = a.shape[:2]
    oal = a[..., 3]
    names = sorted(out, key=lambda n: -out[n]['z'])             # front -> back
    covered = np.zeros((H, W), bool)
    for i, k in enumerate(names):
        v = out[k]
        img = v['img']
        h, w = img.shape[:2]
        x0, y0 = v['x'], v['y']
        op = img[..., 3] > 200
        vis = op & ~covered[y0:y0 + h, x0:x0 + w]
        if vis.any():
            src = a[y0:y0 + h, x0:x0 + w]
            oa = oal[y0:y0 + h, x0:x0 + w]
            diff = vis & (oa > 200) & (np.abs(img[..., :3].astype(np.int16) - src[..., :3]).max(2) > 24)
            img = img.copy()
            if diff.any() and i > 0:
                ys, xs = np.nonzero(diff)
                gy, gx = ys + y0, xs + x0
                moved = np.zeros(len(ys), bool)
                for j in range(i):                                # the pieces in front, nearest z first
                    f = out[names[j]]
                    fh, fw = f['img'].shape[:2]
                    fx0, fy0 = f['x'], f['y']
                    cand = ~moved & (gx >= fx0) & (gx < fx0 + fw) & (gy >= fy0) & (gy < fy0 + fh)
                    if not cand.any():
                        continue
                    fop = f['img'][..., 3] > 200
                    if fop.sum() < 12:
                        continue
                    near = _dilate_n(fop, reach)                  # its anti-aliased edge: whatever the colour
                    loc = np.zeros((fh, fw), bool)                # ... and the run of its own colour that touches it
                    loc[gy[cand] - fy0, gx[cand] - fx0] = True
                    fcol = np.median(f['img'][fop][:, :3].astype(np.float32), 0)
                    same = loc & (np.abs(a[fy0:fy0 + fh, fx0:fx0 + fw, :3].astype(np.float32) - fcol).sum(2) < 70)
                    g = fop.copy()
                    for _ in range(80):
                        g2 = _dilate_n(g, 1) & (fop | same)
                        if (g2 == g).all():
                            break
                        g = g2
                    near |= g
                    hit = np.zeros(len(ys), bool)
                    hit[cand] = near[gy[cand] - fy0, gx[cand] - fx0] & loc[gy[cand] - fy0, gx[cand] - fx0]
                    if hit.any():
                        fi = f['img'].copy()
                        fi[gy[hit] - fy0, gx[hit] - fx0] = a[gy[hit], gx[hit]]
                        f['img'] = fi
                        moved |= hit
                if moved.any():                                   # it now lives in the piece in front; the paint here stays
                    diff[ys[moved], xs[moved]] = False             # under it (seen when that limb moves away)
            img[diff, :3] = src[diff, :3]
            gone = vis & (oa < 20)                                  # nothing there in the picture
            img[gone, 3] = 0
            v['img'] = img
        covered[y0:y0 + h, x0:x0 + w] |= op


def _dilate_n(m, n):
    o = m.copy()
    for _ in range(n):
        p = o.copy()
        p[1:] |= o[:-1]; p[:-1] |= o[1:]; p[:, 1:] |= o[:, :-1]; p[:, :-1] |= o[:, 1:]
        o = p
    return o


def cut(rgba, plan, J, view='front'):
    """the character -> one RGBA piece per bone (overlapping round joints so rotations never open a gap).
    -> {bone: {'img': rgba crop, 'x', 'y' (top-left in the character image), 'pivot': [x, y], 'parent', 'z'}}"""
    a = np.asarray(rgba)
    H, W = a.shape[:2]
    al = a[..., 3]
    bones = bones_of(plan, J)
    if not bones:
        return {}
    m = al > 8
    ys, xs = np.nonzero(m)
    s = min(1.0, 360.0 / max(H, W))
    sm = np.asarray(Image.fromarray(al).resize((max(1, int(W * s)), max(1, int(H * s))), Image.BILINEAR)) > 100
    dm = dist_map(sm)
    thick = {}
    for b in bones:
        (ax, ay), (bx, by) = J[b[1]], J[b[2]]
        vals = []
        for t in ((0.3, 0.5, 0.7) if b[4] != 'tip' else (0.0, 0.2, 0.4, 0.6, 0.8)):   # a hand / foot: its blob, not its far edge
            qx, qy = int((ax + (bx - ax) * t) * s), int((ay + (by - ay) * t) * s)
            if 0 <= qx < dm.shape[1] and 0 <= qy < dm.shape[0]:
                vals.append(dm[qy, qx])
        # a limb is as thick as its thinnest sampled point (where it crosses the body the distance map measures the body)
        thick[b[0]] = max(2.0, ((min(vals) if b[4] == 'limb' else max(vals)) if vals else 3.0) / s)
        if b[4] == 'tip':
            thick[b[0]] = max(thick[b[0]], 0.45 * math.hypot(bx - ax, by - ay))
    fx, fy = xs.astype(np.float32), ys.astype(np.float32)
    cores = [i for i, b in enumerate(bones) if b[4] in ('core', 'head')] or list(range(len(bones)))
    # side view: the far arm hides behind the body -> it is not cut out of the picture (it would take the shirt) but copied from the near arm
    twin = {}
    if plan in ('biped', 'bird') and str(view).startswith(('profile', 'side')):
        far = 'L' if str(view).endswith('_right') else 'R'
        near = 'R' if far == 'L' else 'L'
        byn = {b[0]: i for i, b in enumerate(bones)}
        for nm in (('Humerus', 'Radius', 'Carpus') if plan == 'biped' else ('Wing', 'Wing tip')):
            fi, ni = byn.get(nm + ' ' + far), byn.get(nm + ' ' + near)
            if fi is not None and ni is not None:
                twin[fi] = ni
    use = [i for i in range(len(bones)) if i not in twin]
    cores = [i for i in cores if i not in twin] or use

    def pass_(idx):
        D = np.full(len(xs), np.inf, np.float32); lab = np.full(len(xs), -1, np.int16)
        for i in idx:
            b = bones[i]
            d = _seg_dist(fx, fy, J[b[1]], J[b[2]]) / thick[b[0]] ** (0.75 if b[4] == 'head' else 0.65)
            if b[4] == 'head':
                d = d * 0.85
            better = d < D
            D[better] = d[better]; lab[better] = i
        return lab
    lab = pass_(use)
    core_lab = pass_(cores)
    own = {}
    rgbf = a[ys, xs, :3].astype(np.float32)
    med = {}
    order_i = sorted(range(len(bones)), key=lambda i: 0 if bones[i][4] in ('core', 'head') else 1)
    kind_of0 = {b[0]: b[4] for b in bones}
    parent_of0 = {b[0]: b[3] for b in bones}
    idx_of0 = {b[0]: i for i, b in enumerate(bones)}
    limbzone = np.zeros(len(xs), bool)                 # where a limb lies (over the body): not the body's colour sample
    for i, b in enumerate(bones):
        if b[4] in ('limb', 'tip') and i not in twin:
            limbzone |= _seg_dist(fx, fy, J[b[1]], J[b[2]]) <= 1.0 * thick[b[0]]
    for i in order_i:                                  # each part's own colour, from its middle (never its joints); cores first
        b = bones[i]
        (ax, ay), (bx, by) = J[b[1]], J[b[2]]
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        near = (lab == i) & ((fx - mx) ** 2 + (fy - my) ** 2 <= (max(thick[b[0]], 0.3 * math.hypot(bx - ax, by - ay))) ** 2)
        if b[4] in ('core', 'head'):                   # the body's colour = its most common one away from the limbs on it
            reg = (lab == i) & ~limbzone
            if reg.sum() > max(12, 0.15 * (lab == i).sum()):
                med[i] = _mode(rgbf[reg])
                continue
        if b[4] == 'tip':                              # a hand / foot: the colour at the heart of its blob
            core_ = (lab == i) & ((fx - mx) ** 2 + (fy - my) ** 2 <= (0.4 * thick[b[0]]) ** 2)
            if core_.sum() > 12:
                med[i] = np.median(rgbf[core_], 0)
                continue
        if b[4] in ('limb', 'tip'):                    # a limb crossing the body: its own colour is what is NOT the body's colour there
            near = (_seg_dist(fx, fy, (ax, ay), (bx, by)) <= thick[b[0]] * 0.9) & ((fx - mx) ** 2 + (fy - my) ** 2 <= (0.5 * math.hypot(bx - ax, by - ay) + thick[b[0]]) ** 2)
            cl = core_lab[near]
            body = np.array([med.get(int(c)) if med.get(int(c)) is not None else [np.nan] * 3 for c in cl], np.float32).reshape(-1, 3)
            dif = np.nansum(np.abs(rgbf[near] - body), 1)
            notbody = dif > 70
            root = b[3]                                # ... nor the colour of the body part the limb hangs from (shirt under a shoulder)
            while root and kind_of0.get(root) in ('limb', 'tip'):
                root = parent_of0.get(root)
            ri = idx_of0.get(root)
            if ri is not None and med.get(ri) is not None:
                notbody &= np.abs(rgbf[near] - med[ri]).sum(1) > 70
            if notbody.sum() > max(12, 0.2 * near.sum()):
                med[i] = np.median(rgbf[near][notbody], 0)
                continue
            if ri is not None and med.get(ri) is not None:   # the bone runs a little inside the shirt: look wider for the limb itself
                wide = (_seg_dist(fx, fy, (ax, ay), (bx, by)) <= thick[b[0]] * 2.0 + 6) & (lab != ri) & \
                       (np.abs(rgbf - med[ri]).sum(1) > 70) & ((fx - mx) ** 2 + (fy - my) ** 2 <= (0.6 * math.hypot(bx - ax, by - ay) + thick[b[0]]) ** 2)
                if wide.sum() > max(12, 0.1 * near.sum()):
                    med[i] = _mode(rgbf[wide])
                    continue
        med[i] = np.median(rgbf[near], 0) if near.sum() > 12 else None
    cdist = lambda i: np.abs(rgbf - med[i]).sum(1) if med[i] is not None else np.zeros(len(xs), np.float32)
    # a limb lying over the body (a folded wing, an arm on the shirt): the distance map measures the body there, so its width
    # comes from its own colour instead - the pixels around the bone that look more like it than like the body
    cmeds = [med[c] for c in cores if med.get(c) is not None]
    for i, b in enumerate(bones):
        if b[4] not in ('limb', 'tip') or i in twin or med[i] is None or not cmeds:
            continue
        if min(np.abs(cm - med[i]).sum() for cm in cmeds) < 40:
            continue                                   # same colour as the body: nothing to tell them apart by
        raw = _seg_dist(fx, fy, J[b[1]], J[b[2]])
        ci = cdist(i)
        cb = np.min([np.abs(rgbf - cm).sum(1) for cm in cmeds], 0)
        mine = (raw <= thick[b[0]] * 1.35) & (ci + 10 < cb)
        if mine.sum() > 20:
            thick[b[0]] = min(thick[b[0]], max(2.0, float(np.percentile(raw[mine], 92)) * 1.08))
    for i, b in enumerate(bones):
        if i in twin:
            own[i] = np.zeros(len(xs), bool)
            continue
        raw = _seg_dist(fx, fy, J[b[1]], J[b[2]])
        if b[4] in ('limb', 'tip'):
            sel = (lab == i) & (raw <= thick[b[0]] * (1.6 if b[4] == 'tip' else 1.35))
            if med[i] is not None:                     # a sleeve-less arm on a shirt: the shirt stays on the body
                ci = cdist(i)
                for pi in cores:                       # any body colour (shirt next to the neck too) that is not the limb's own
                    con = np.abs(med[pi] - med[i]).sum() if med[pi] is not None else 0
                    if con > 40:                       # (margins scale with how different the two colours are)
                        sel &= ~((cdist(pi) + min(25, 0.3 * con) < ci) & (cdist(pi) < min(70, 0.6 * con)))
                for pi in set(core_lab[sel].tolist()):
                    if pi < 0:
                        continue
                    pb = bones[pi]
                    inside = (core_lab == pi) & (_seg_dist(fx, fy, J[pb[1]], J[pb[2]]) <= thick[pb[0]] * 1.1)
                    sel &= ~(inside & (ci > 95) & (raw > thick[b[0]] * 0.45))
        else:                                          # the body stays whole under the limbs (no hole when an arm moves)
            extra = (core_lab == i) & (raw <= thick[b[0]] * 1.05)
            if med[i] is not None:
                extra &= cdist(i) < 70                 # ... but a hand resting on the hip is not body
            mine = lab == i
            if med[i] is not None:
                mine &= (raw <= thick[b[0]] * 0.7) | (cdist(i) < 70)
            sel = mine | extra
        own[i] = sel
    claimed = np.zeros(len(xs), bool)
    for v in own.values():
        claimed |= v
    rest = ~claimed                                    # the rest (edges, hands, feet): the nearest bone by plain distance
    if rest.any():
        Dr = np.full(int(rest.sum()), np.inf, np.float32); Lr = np.zeros(int(rest.sum()), np.int16)
        bodyish = np.zeros(int(rest.sum()), bool)
        cbody = np.full(int(rest.sum()), np.inf, np.float32)
        for pi in cores:
            if med[pi] is not None:
                cdp = np.abs(rgbf[rest] - med[pi]).sum(1)
                bodyish |= cdp < 50
                cbody = np.minimum(cbody, cdp)
        for i, b in enumerate(bones):
            if i in twin:
                continue
            dd = _seg_dist(fx[rest], fy[rest], J[b[1]], J[b[2]])
            if med[i] is not None:                     # ... that also looks like it (capped: a dark brow never flies to the dark shoes)
                ci_ = np.abs(rgbf[rest] - med[i]).sum(1)
                dd = dd * (1.0 + np.minimum(6.0, (ci_ / 45.0) ** 2))
                if b[4] in ('limb', 'tip'):            # body-coloured leftovers (the shirt by the shoulder) never go to an arm
                    dd = np.where(((ci_ > 90) & bodyish) | (ci_ > cbody + 20), np.inf, dd)
            bt = dd < Dr
            Dr[bt] = dd[bt]; Lr[bt] = i
        idx = np.nonzero(rest)[0]
        for i in range(len(bones)):
            own[i][idx[Lr == i]] = True
    # far strays (a speck that only matches by colour): to the nearest bone by plain distance
    Dn = np.full(len(xs), np.inf, np.float32); Ln = np.zeros(len(xs), np.int16)
    for i, b in enumerate(bones):
        if i in twin:
            continue
        dd = _seg_dist(fx, fy, J[b[1]], J[b[2]]) / thick[b[0]]
        bt = dd < Dn
        Dn[bt] = dd[bt]; Ln[bt] = i
    for i, b in enumerate(bones):
        far = own[i] & (_seg_dist(fx, fy, J[b[1]], J[b[2]]) > thick[b[0]] * 3.0 + 0.35 * math.hypot(J[b[2]][0] - J[b[1]][0], J[b[2]][1] - J[b[1]][1])) & (Ln != i)
        if far.any():
            own[i] &= ~far
            for j in set(Ln[far].tolist()):
                own[j] |= far & (Ln == j)
    # a hand / foot keeps only what looks like it (no trouser or shirt corner under a resting hand)
    for i, b in enumerate(bones):
        if b[4] != 'tip' or i in twin or med[i] is None or not own[i].any():
            continue
        bad = own[i] & (cdist(i) > 90)
        if bad.sum() > 0.6 * own[i].sum():
            continue                                   # a mitten of many colours: leave it
        if bad.any():
            Do = np.full(len(xs), np.inf, np.float32); Lo = np.full(len(xs), -1, np.int16)
            for j in use:
                if j == i:
                    continue
                bj = bones[j]
                dd = _seg_dist(fx[bad], fy[bad], J[bj[1]], J[bj[2]]) / thick[bj[0]]
                if med[j] is not None:
                    dd = dd * (1.0 + np.minimum(6.0, (np.abs(rgbf[bad] - med[j]).sum(1) / 45.0) ** 2))
                full = np.full(len(xs), np.inf, np.float32); full[bad] = dd
                bt = full < Do
                Do[bt] = full[bt]; Lo[bt] = j
            own[i] &= ~bad
            for j in set(Lo[bad].tolist()) - {-1}:
                own[j] |= bad & (Lo == j)
    # what lies UNDER an arm / leg: the body (or the other leg) behind it gets those pixels too, painted in its own colour,
    # so a limb that moves away never leaves a hole (a side view: the arm in front of the shirt)
    under = {i: np.zeros(len(xs), bool) for i in range(len(bones))}
    kids = {}
    for i, b in enumerate(bones):
        kids.setdefault(b[3], []).append(i)

    def chain(i):
        out_, st_ = [], [i]
        while st_:
            k = st_.pop(); out_.append(k)
            st_ += kids.get(bones[k][0], [])
        return out_
    kind_of = {b[0]: b[4] for b in bones}
    roots = [i for i, b in enumerate(bones) if b[4] in ('limb', 'tip') and i not in twin and kind_of.get(b[3], 'core') in ('core', 'head')]
    roots += [i for i, b in enumerate(bones) if b[4] == 'head' and b[3]]   # 1.5.1: a turning head never opens a hole in the neck
    for r in roots:
        C = set(chain(r)) - set(twin)
        P = np.zeros(len(xs), bool)
        for i in C:
            P |= own[i] | ((_seg_dist(fx, fy, J[bones[i][1]], J[bones[i][2]]) <= thick[bones[i][0]] * 1.15) & (cdist(i) < 60))
        if not P.any():
            continue
        px_, py_ = fx[P], fy[P]
        idx = np.nonzero(P)[0]
        for j in use:                                  # every body part the limb lies over (both halves of a torso)
            if j in C or bones[j][4] not in ('core', 'head'):
                continue
            bj = bones[j]
            ok_ = _seg_dist(px_, py_, J[bj[1]], J[bj[2]]) <= thick[bj[0]] * 1.05
            under[j][idx[ok_]] = True
    out = {}
    order = z_order(plan, view, [b[0] for b in bones])
    for i, b in enumerate(bones):
        if i in twin:
            continue
        sel = own[i]
        piece = np.zeros((H, W), bool)
        piece[ys[sel], xs[sel]] = True
        paint = np.zeros((H, W), bool)
        un = under[i]
        if med[i] is not None:                         # repaint only what does not already look like this part
            un = un & ((cdist(i) > 60) | ~sel)
        paint[ys[un], xs[un]] = True
        if b[3]:                                       # round overlap at the pivot (taken from whatever is under it)
            px, py = J[b[1]]
            pk = next((bb[4] for bb in bones if bb[0] == b[3]), 'core')
            r = thick[b[0]] * (1.0 if pk in ('limb', 'tip') else 0.85)
            yy0, yy1, xx0, xx1 = int(max(0, py - r)), int(min(H, py + r + 1)), int(max(0, px - r)), int(min(W, px + r + 1))
            if yy1 > yy0 and xx1 > xx0:
                gy, gx = np.mgrid[yy0:yy1, xx0:xx1]
                disc = ((gx - px) ** 2 + (gy - py) ** 2 <= r * r) & m[yy0:yy1, xx0:xx1]
                if sel.sum() > 30:                                  # only what looks like the part itself (no shirt wedge)
                    col = np.median(a[ys[sel], xs[sel], :3].astype(np.float32), 0)
                    dc = np.abs(a[yy0:yy1, xx0:xx1, :3].astype(np.float32) - col).sum(2)
                    disc &= dc < 70
                piece[yy0:yy1, xx0:xx1] |= disc
        if not piece.any():
            continue
        if paint.any():                                # repaint only INSIDE the part's own outline (a hand sticking out of the shirt is not shirt)
            inside = _outline(piece & ~paint, m)
            piece &= ~(paint & ~inside)                # what sticks out leaves this piece altogether
            paint &= inside
        whole = piece | paint
        piece &= ~paint
        py_, px_ = np.nonzero(whole)
        x0, x1, y0, y1 = px_.min(), px_.max() + 1, py_.min(), py_.max() + 1
        img = a[y0:y1, x0:x1].copy()
        pc = paint[y0:y1, x0:x1]
        if pc.any():
            img[..., :3] = _inpaint(img[..., :3], piece[y0:y1, x0:x1], pc)
            img[pc, 3] = 255
        img[..., 3] = (img[..., 3] * whole[y0:y1, x0:x1]).astype(np.uint8)
        # soften the cut edge a little inside the silhouette (no hard seams)
        out[b[0]] = {'img': img, 'x': int(x0), 'y': int(y0), 'pivot': [float(J[b[1]][0]), float(J[b[1]][1])], 'tip': [float(J[b[2]][0]), float(J[b[2]][1])],
                     'parent': b[3], 'z': order.index(b[0]), 'kind': b[4], 'limit': list(limit_of(b[0])), 'thick': round(thick[b[0]], 1)}
    for fi, ni in twin.items():                        # the far arm = the near arm, a little darker, behind the body
        src = out.get(bones[ni][0])
        if not src:
            continue
        img = src['img'].copy()
        img[..., :3] = (img[..., :3].astype(np.float32) * 0.8).astype(np.uint8)
        b = bones[fi]
        out[b[0]] = dict(src, img=img, parent=b[3], z=order.index(b[0]), twin=bones[ni][0])
    _rest_exact(out, a)
    # a parent that lost its piece (tiny) -> its children hang on the grandparent
    for k, v in out.items():
        p = v['parent']
        while p and p not in out:
            p = next((b[3] for b in bones if b[0] == p), None)
        v['parent'] = p
    return out
