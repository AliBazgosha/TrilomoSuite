"""Trilomo 1.5 - shot direction: camera distance, character view, angle, emotion -> face state, per beat.

The storyboard AI proposes view / distance / angle / emotion / event for every shot; this module
  * understands free wording ("medium close-up", "3/4 left", "from behind", "MCU", "low angle", ...)
  * repairs the whole sequence like a director would (variety, no jump cuts, 180-degree rule, lead room,
    back view only where the face does not matter, extreme close-ups only for strong beats)
  * turns it into prompt phrases: the character on a chroma screen and the EMPTY background, separately
  * tells the compositor where the character goes and how big (proportion per distance)

Pure python, no AI. Shared by the core (storyboard) and the layers page (compositing / face kit / puppet).
"""
import re

VIEWS = ('front', '3q_left', '3q_right', 'profile_left', 'profile_right', 'back')
DISTS = ('ECU', 'CU', 'MCU', 'MS', 'MLS', 'FS', 'WS', 'EWS')          # tight -> wide
ANGLES = ('eye', 'low', 'high', 'bird', 'worm', 'dutch')
GAZES = ('camera', 'left', 'right', 'up', 'down', 'target')
EMOTIONS = ('neutral', 'happy', 'joy', 'laugh', 'smug', 'sly', 'proud', 'love', 'relieved', 'sad', 'cry', 'angry', 'furious',
            'surprised', 'shocked', 'scared', 'worried', 'disgust', 'confused', 'skeptical', 'thinking', 'bored', 'tired',
            'embarrassed', 'determined', 'pain', 'deadpan', 'excited')

VIEW_FA = {'front': 'رو به دوربین', '3q_left': 'سه‌رخ (رو به چپ)', '3q_right': 'سه‌رخ (رو به راست)', 'profile_left': 'نیم‌رخ (رو به چپ)',
           'profile_right': 'نیم‌رخ (رو به راست)', 'back': 'از پشت'}
DIST_FA = {'ECU': 'خیلی نزدیک (فقط چشم‌ها)', 'CU': 'نمای نزدیک (صورت)', 'MCU': 'نزدیک متوسط (سر و سینه)', 'MS': 'متوسط (تا کمر)',
           'MLS': 'متوسط باز (تا زانو)', 'FS': 'تمام‌قد', 'WS': 'باز (کاراکتر کوچک در محیط)', 'EWS': 'خیلی باز (محیط غالب)'}
ANGLE_FA = {'eye': 'هم‌سطح چشم', 'low': 'از پایین (قدرت)', 'high': 'از بالا (کوچکی)', 'bird': 'از بالای سر', 'worm': 'از کف زمین', 'dutch': 'کج (آشفتگی)'}
EMO_FA = {'neutral': 'خنثی', 'happy': 'خوشحال', 'joy': 'شادی زیاد', 'laugh': 'خنده', 'smug': 'از خود راضی', 'sly': 'موذی', 'proud': 'مغرور',
          'love': 'عاشق', 'relieved': 'خیالش راحت', 'sad': 'غمگین', 'cry': 'گریه', 'angry': 'عصبانی', 'furious': 'خشمگین',
          'surprised': 'متعجب', 'shocked': 'شوکه', 'scared': 'ترسیده', 'worried': 'نگران', 'disgust': 'چندش', 'confused': 'گیج',
          'skeptical': 'شکاک', 'thinking': 'در فکر', 'bored': 'بی‌حوصله', 'tired': 'خسته', 'embarrassed': 'خجالت‌زده',
          'determined': 'مصمم', 'pain': 'درد', 'deadpan': 'بی‌حالت (دِدپن)', 'excited': 'هیجان‌زده'}

VIEW_EN = {'front': 'facing the camera straight on (front view)',
           '3q_left': 'three-quarter view, head and body turned toward screen-left (we see the right side of the face more)',
           '3q_right': 'three-quarter view, head and body turned toward screen-right (we see the left side of the face more)',
           'profile_left': 'full side profile facing screen-left, only one eye visible',
           'profile_right': 'full side profile facing screen-right, only one eye visible',
           'back': 'seen from behind (back view), the face is not visible, the head may turn slightly'}
DIST_EN = {'ECU': 'extreme close-up: the eyes and brows fill the frame', 'CU': 'close-up: the head fills the frame, cut at the neck',
           'MCU': 'medium close-up: head and chest, cut at mid-chest', 'MS': 'medium shot: from the waist up',
           'MLS': 'medium long shot: from the knees up', 'FS': 'full shot: the whole body head to feet with a little space around',
           'WS': 'wide shot: the whole body small in the scene, the place dominates', 'EWS': 'extreme wide shot: a tiny figure in a vast place'}
ANGLE_EN = {'eye': 'eye-level camera', 'low': 'low-angle camera looking up (the character feels big)', 'high': 'high-angle camera looking down (the character feels small)',
            'bird': "bird's-eye camera from straight above", 'worm': "worm's-eye camera from the ground", 'dutch': 'dutch angle, camera tilted about 12 degrees'}
LENS = {'ECU': 100, 'CU': 85, 'MCU': 70, 'MS': 50, 'MLS': 40, 'FS': 35, 'WS': 24, 'EWS': 18}
DOF = {'ECU': 'very shallow depth of field, background a soft blur', 'CU': 'shallow depth of field, background softly blurred',
       'MCU': 'shallow depth of field', 'MS': 'moderate depth of field', 'MLS': 'moderate depth of field', 'FS': 'deep focus',
       'WS': 'deep focus', 'EWS': 'deep focus'}
# what part of the body the frame shows: (top, bottom) as a fraction of the full figure height (0 = top of the head, 1 = feet)
BODY_SPAN = {'ECU': (0.04, 0.10), 'CU': (0.0, 0.17), 'MCU': (0.0, 0.30), 'MS': (0.0, 0.52), 'MLS': (0.0, 0.76), 'FS': (0.0, 1.0),
             'WS': (0.0, 1.0), 'EWS': (0.0, 1.0)}
# full-figure distances: figure height as a share of the frame height, and where the feet stand (frame y)
FIGURE = {'FS': (0.66, 0.90), 'WS': (0.34, 0.84), 'EWS': (0.15, 0.80)}

# ---------------------------------------------------------------- understanding free wording
_V = [(r'\b(back|behind|rear|from the back|over the shoulder)\b|از پشت|پشت به', 'back'),
      (r'(profile|side view|side-on|from the side)|نیم ?رخ|از کنار', 'profile'),
      (r'(three[- ]quarter|3/4|3-4|¾|34 view|3q)|سه ?رخ', '3q'),
      (r'\b(front|frontal|facing (the )?camera|straight on|head-on|to camera|into (the )?lens)\b|رو به دوربین|از روبرو', 'front')]
_SIDE_L = re.compile(r'(screen[- ]?left|\bleft\b|to the left|facing left|چپ)', re.I)
_SIDE_R = re.compile(r'(screen[- ]?right|\bright\b|to the right|facing right|راست)', re.I)
_D = [(r'\b(ecu|xcu|bcu|extreme close[- ]?up|macro|big close[- ]?up)\b|خیلی نزدیک', 'ECU'),
      (r'\b(mcu|medium close[- ]?up|med close[- ]?up|head and (chest|shoulders)|chest up)\b|سر و سینه', 'MCU'),
      (r'\b(cu|close[- ]?up|closeup|tight shot|head shot|headshot)\b|نمای نزدیک|کلوزآپ', 'CU'),
      (r'\b(mls|medium long|medium wide|cowboy|knees up|3/4 shot|american shot)\b|تا زانو', 'MLS'),
      (r'\b(ms|medium shot|mid shot|mid-shot|waist up|waist-up)\b|تا کمر|نمای متوسط', 'MS'),
      (r'\b(ews|xws|extreme wide|extreme long|establishing aerial|vast)\b|خیلی باز', 'EWS'),
      (r'\b(fs|full shot|full body|full-body|full figure|head to (toe|feet))\b|تمام ?قد', 'FS'),
      (r'\b(ws|wide shot|wide|long shot|ls|establishing)\b|نمای باز', 'WS')]
_A = [(r"(bird'?s?[- ]?eye|top[- ]?down|overhead|from (straight )?above)|از بالای سر", 'bird'),
      (r"(worm'?s?[- ]?eye|ground level|from the floor)|از کف", 'worm'),
      (r'(dutch|canted|tilted (camera|frame)|oblique)|کج', 'dutch'),
      (r'(low[- ]?angle|looking up at|from below)|از پایین', 'low'),
      (r'(high[- ]?angle|looking down (at|on)|from above)|از بالا', 'high'),
      (r'(eye[- ]?level|straight)|هم ?سطح', 'eye')]
_E = [('furious', r'furious|rage|enraged|livid|seething|خشم'), ('angry', r'angry|annoyed|irritat|mad\b|grumpy|scowl|frown(ing)? hard|عصبانی|اخم'),
      ('laugh', r'laugh|cackl|giggl|guffaw|خنده|قهقهه'), ('joy', r'\bjoy|ecstatic|elated|overjoyed|thrilled|شادی'),
      ('excited', r'excit|eager|hyped|هیجان'), ('cry', r'\bcry|crying|sob|tear|weep|گریه'), ('sad', r'\bsad|unhappy|gloomy|downcast|mourn|heartbroken|disappoint|غمگین|ناراحت'),
      ('shocked', r'shock|stunned|horrified|aghast|jaw[- ]?drop|شوکه|وحشت'), ('surprised', r'surpris|astonish|amazed|wide[- ]?eyed|realiz|startl|متعجب|تعجب'),
      ('scared', r'scared|afraid|fear|terrif|panic|frighten|ترس'), ('worried', r'worr|anxious|nervous|uneasy|tense|concern|نگران|استرس'),
      ('disgust', r'disgust|gross|repuls|revolt|yuck|nause|چندش'), ('confused', r'confus|puzzl|baffl|bewilder|perplex|گیج'),
      ('skeptical', r'skeptic|sceptic|doubt|suspicious|unconvinc|side[- ]?eye|raised (one )?eyebrow|شک'),
      ('thinking', r'think|ponder|wonder|consider|calculat|فکر'), ('bored', r'bored|unimpress|meh|indifferent|yawn|بی ?حوصله'),
      ('tired', r'tired|exhaust|sleepy|weary|drowsy|خسته'), ('embarrassed', r'embarrass|sheepish|awkward|blush|ashamed|خجالت'),
      ('determined', r'determin|focused|resolute|steely|serious|confident|مصمم'), ('pain', r'\bpain|hurt|ouch|wince|ow\b|درد'),
      ('smug', r'smug|self[- ]?satisf|pleased with (him|her|it)self|از خود راضی'), ('sly', r'\bsly|sneaky|mischiev|scheming|evil grin|موذی|شیطون'),
      ('proud', r'proud|triumph|victorious|heroic|مغرور|افتخار'), ('love', r'\blove|adoring|smitten|heart eyes|عاشق'),
      ('relieved', r'relie|phew|calm(ed)? down|خیالش راحت'), ('deadpan', r'deadpan|blank|expressionless|poker face|unbothered|stoic|دد ?پن|بی ?حالت'),
      ('happy', r'happy|smil|cheer|glad|content|delight|grin|خوشحال|لبخند'), ('neutral', r'neutral|calm|plain|normal|خنثی')]
# what happens to the character -> the emotion it causes (when the AI gave no emotion)
_EV = [(r'fall|trip|slip|crash|hit|bump|smash|collid|explod|افتاد|خورد', 'shocked'), (r'win|succeed|discover|find|get|receive|بُرد|پیدا', 'joy'),
       (r'lose|lost|fail|miss|drop|break|broke|باخت|شکست', 'sad'), (r'chase|attack|hunt|threat|danger|predator|فرار|حمله', 'scared'),
       (r'eat|food|feast|taste|خورد(ن)?', 'happy'), (r'realiz|learn|notice|reveal|فهمید', 'surprised'), (r'wait|queue|again|still|منتظر', 'bored'),
       (r'stink|smell|rot|slime|poop|بو', 'disgust'), (r'argue|fight|steal|insult|دعوا', 'angry')]
INTENSE = {'laugh', 'furious', 'shocked', 'cry', 'joy', 'scared', 'pain', 'excited'}
QUIET = {'neutral', 'deadpan', 'bored', 'tired', 'thinking'}


def _match(rx_list, text):
    for rx, v in rx_list:
        if re.search(rx, text, re.I):
            return v
    return ''


def norm_view(v, text=''):
    s = str(v or '').strip().lower().replace('-', '_').replace(' ', '_')
    if s in VIEWS:
        return s
    al = {'three_quarter_left': '3q_left', '3/4_left': '3q_left', 'threequarter_left': '3q_left', 'three_quarter_right': '3q_right',
          '3/4_right': '3q_right', 'side_left': 'profile_left', 'side_right': 'profile_right', 'left_profile': 'profile_left',
          'right_profile': 'profile_right', 'rear': 'back', 'behind': 'back', 'frontal': 'front'}
    if s in al:
        return al[s]
    t = (str(v or '') + ' ' + str(text or '')).strip()
    k = _match(_V, t)
    if not k:
        return ''
    if k in ('front', 'back'):
        return k
    side = 'left' if _SIDE_L.search(t) and not _SIDE_R.search(t) else 'right' if _SIDE_R.search(t) else 'left'
    return '%s_%s' % (k, side)


def norm_dist(v, text=''):
    s = str(v or '').strip().upper()
    if s in DISTS:
        return s
    al = {'XCU': 'ECU', 'BCU': 'ECU', 'LS': 'WS', 'XWS': 'EWS', 'MWS': 'MLS', 'MFS': 'MLS'}
    if s in al:
        return al[s]
    return _match(_D, (str(v or '') + ' ' + str(text or '')).strip())


def norm_angle(v, text=''):
    s = str(v or '').strip().lower()
    if s in ANGLES:
        return s
    al = {'eye-level': 'eye', 'eye level': 'eye', 'low angle': 'low', 'high angle': 'high', 'overhead': 'bird', 'top': 'bird', 'canted': 'dutch'}
    if s in al:
        return al[s]
    return _match(_A, (str(v or '') + ' ' + str(text or '')).strip())


def norm_emotion(v, text=''):
    s = str(v or '').strip().lower()
    if s in EMOTIONS:
        return s
    al = {'happiness': 'happy', 'sadness': 'sad', 'anger': 'angry', 'fear': 'scared', 'surprise': 'surprised', 'shock': 'shocked',
          'disgusted': 'disgust', 'smirk': 'smug', 'calm': 'neutral', 'afraid': 'scared', 'crying': 'cry', 'laughing': 'laugh', 'curious': 'thinking'}
    if s in al:
        return al[s]
    return _match([(r, e) for e, r in _E], (str(v or '') + ' ' + str(text or '')).strip())


def emotion_from_event(text):
    return _match(_EV, str(text or ''))


def facing(view):
    """screen direction the character looks: -1 left, +1 right, 0 front/back"""
    return -1 if view.endswith('_left') else 1 if view.endswith('_right') else 0


def mirror_view(view):
    return view.replace('_left', '_X').replace('_right', '_left').replace('_X', '_right')


# ---------------------------------------------------------------- the director pass over the whole storyboard
def direct(shots, protagonist=''):
    """mutates and returns shots: every shot gets 'dir' = {view, dist, angle, emotion, intensity, gaze, event, pos, why[]}.
    The AI's choices are kept when they are valid; only what breaks the grammar is changed (each change is explained)."""
    S = [s for s in shots or [] if isinstance(s, dict)]
    n = len(S)
    last_face_view = {}
    backs = ecus = dutch = 0
    for i, s in enumerate(S):
        old = s.get('dir') if isinstance(s.get('dir'), dict) else {}
        d = {'why': []}
        d['view'] = norm_view(s.get('view') or old.get('view'), str(s.get('shot_type') or '') + ' ' + str(s.get('camera') or '') + ' ' + str(s.get('image_prompt') or '')[:300])
        d['dist'] = norm_dist(s.get('distance') or s.get('dist') or old.get('dist'), str(s.get('shot_type') or '') + ' ' + str(s.get('camera') or ''))
        d['angle'] = norm_angle(s.get('angle') or old.get('angle'), str(s.get('camera') or '') + ' ' + str(s.get('shot_type') or ''))
        ev = str(s.get('event') or old.get('event') or '')
        d['event'] = ev[:200]
        emo = norm_emotion(s.get('emotion') or old.get('emotion'), str(s.get('face_expression') or ''))
        if not emo:
            emo = emotion_from_event(ev + ' ' + str(s.get('line') or '')) or 'neutral'
            d['why'].append('emotion from the event')
        d['emotion'] = emo
        try:
            it = float(s.get('intensity') if s.get('intensity') is not None else old.get('intensity'))
        except (TypeError, ValueError):
            it = 0.85 if emo in INTENSE else 0.35 if emo in QUIET else 0.6
        d['intensity'] = round(max(0.0, min(1.0, it)), 2)
        g = str(s.get('gaze') or old.get('gaze') or '').lower()
        d['gaze'] = g if g in GAZES else ''
        chars = s.get('uses_character') is not False
        key = bool(s.get('key_shot')) or i == 0 or i == n - 1
        # defaults by beat
        if not d['dist']:
            d['dist'] = ('MCU' if i == 0 else 'MS' if i == n - 1 else 'CU' if d['intensity'] >= 0.8 else 'FS' if not chars else 'MS')
            d['why'].append('distance by beat')
        if not chars and d['dist'] in ('ECU', 'CU', 'MCU'):
            d['dist'] = 'WS'; d['why'].append('no character -> wide')
        if not d['angle']:
            d['angle'] = ('low' if emo in ('proud', 'determined', 'smug', 'furious') else 'high' if emo in ('scared', 'sad', 'cry', 'embarrassed', 'tired')
                          else 'eye')
        # extreme close-ups only for strong beats, at most two per video
        if d['dist'] == 'ECU':
            if d['intensity'] < 0.7 or ecus >= 2:
                d['dist'] = 'CU'; d['why'].append('ECU kept for strong beats')
            else:
                ecus += 1
        # back view: never in the hook, never when the emotion carries the beat, at most once
        if not d['view']:
            d['view'] = 'front' if (i == 0 or d['dist'] in ('ECU', 'CU')) else ('3q_left' if i % 2 else '3q_right')
            d['why'].append('view by beat')
        if d['view'] == 'back':
            if i == 0 or backs >= 1 or (emo not in QUIET and d['intensity'] >= 0.5) or d['dist'] in ('ECU', 'CU'):
                d['view'] = '3q_left' if i % 2 else '3q_right'; d['why'].append('back view would hide the face here')
            else:
                backs += 1
        if d['view'].startswith('profile') and d['dist'] == 'ECU':
            d['view'] = d['view'].replace('profile', '3q'); d['why'].append('ECU needs both eyes')
        # 180-degree rule: inside one location keep the screen direction (unless the event turns the character)
        env = str(s.get('env') or '').split(' ')[0]
        f = facing(d['view'])
        turn = re.search(r'\b(turn|spin|whirl|looks? back|walks? away)\b|برگشت|چرخید', ev + ' ' + str(s.get('line') or ''), re.I)
        if f and env in last_face_view and last_face_view[env] and f != last_face_view[env] and not turn and chars:
            d['view'] = mirror_view(d['view']); d['why'].append('180-degree rule')
            f = -f
        if f:
            last_face_view[env] = f
        if d['angle'] == 'dutch':
            if dutch >= 1 and emo not in ('confused', 'scared', 'shocked'):
                d['angle'] = 'eye'
            else:
                dutch += 1
        d['key'] = key
        s['_dir_old'] = old
        s['dir'] = d
    # rhythm: no jump cuts (same place, same size, same view back to back) and no three identical sizes in a row
    for i in range(1, n):
        a, b = S[i - 1]['dir'], S[i]['dir']
        same_env = str(S[i - 1].get('env') or '') == str(S[i].get('env') or '')
        if same_env and a['dist'] == b['dist'] and a['view'] == b['view']:
            b['dist'] = _step(b['dist'], -2 if DISTS.index(b['dist']) >= 4 else 2)
            b['why'].append('no jump cut: size changed by two steps')
        if i >= 2 and S[i - 2]['dir']['dist'] == a['dist'] == b['dist']:
            b['dist'] = _step(b['dist'], 1 if DISTS.index(b['dist']) < 5 else -1)
            b['why'].append('variety: three equal sizes')
    # 1.6: the face kit must not freeze - three beats of the same emotion at the same intensity get a different intensity
    for i in range(2, n):
        a, b, c = S[i - 2]['dir'], S[i - 1]['dir'], S[i]['dir']
        if (a['emotion'] == b['emotion'] == c['emotion'] and abs(a['intensity'] - b['intensity']) < 1e-6
                and abs(b['intensity'] - c['intensity']) < 1e-6):
            c['intensity'] = round(max(0.0, min(1.0, c['intensity'] + (0.15 if c['intensity'] < 0.8 else -0.15))), 2)
            c['why'].append('expression variety: the third beat of the same emotion gets another intensity')
    for s in S:
        d = s['dir']
        f = facing(d['view'])
        if d['dist'] in ('ECU', 'CU'):
            d['pos'] = 'center'
        else:                                            # lead room: the character sits on the third behind its look
            d['pos'] = 'left' if f > 0 else 'right' if f < 0 else 'center'
        if not d['gaze']:
            d['gaze'] = 'camera' if d['view'] == 'front' else ('left' if f < 0 else 'right' if f > 0 else 'down')
        d['face'] = d['view'] != 'back' and d['dist'] not in ('EWS',)
        old = s.pop('_dir_old', None) or {}
        if old.get('why') and not d['why'] and all(old.get(k) == v for k, v in d.items() if k != 'why'):
            d['why'] = list(old['why'])               # a second pass that decides the same keeps the reasons (idempotent)
    return shots


def _step(dist, k):
    i = DISTS.index(dist) + k
    return DISTS[max(0, min(len(DISTS) - 1, i))]


# ---------------------------------------------------------------- prompts
def char_phrase(d):
    return '%s; %s; %s; %s mm lens' % (VIEW_EN[d['view']], DIST_EN[d['dist']], ANGLE_EN[d['angle']], LENS[d['dist']])


def _plain():
    try:
        from lumoguard import PLAIN_FACE, plain_face
    except ImportError:
        from .lumoguard import PLAIN_FACE, plain_face
    return PLAIN_FACE, plain_face


_CHAR_RX = re.compile(r"\b(character|protagonist|he|she|his|her|him|they|their|eyes?|eyebrows?|brows?|mouth|face|expression|smil\w*|frown\w*|"
                      r"grin\w*|pose|posing|holding|holds|standing|stands|sitting|sits|looking|looks|staring|stares|wearing|wears|sticker\w*)\b", re.I)


def _no_char(text):
    """1.5.4: the old combined shot description without the sentences about the character (the place keeps its light, set, palette)"""
    t = re.sub(r'\b(same character as the reference sheet[,.]?)', '', str(text or ''), flags=re.I)
    keep = [x for x in re.split(r'(?<=[.!?;])\s+|\n+', t) if x.strip() and not _CHAR_RX.search(x)]
    return ' '.join(keep).strip()


def _only_char(text):
    """1.5.4: the sentences of a combined shot description that are about the character (else the whole text)"""
    t = re.sub(r'\b(same character as the reference sheet[,.]?)', '', str(text or ''), flags=re.I)
    keep = [x for x in re.split(r'(?<=[.!?;])\s+|\n+', t) if x.strip() and _CHAR_RX.search(x)]
    return (' '.join(keep) or t).strip()


def char_prompt(shot, d, screen='green', hexv='#00B140', sheet=True):
    """the character alone on a flat chroma screen, framed exactly like the shot (a CU is generated as a CU: more face pixels).
    1.5.4: the face is PLAIN (no cartoon eyes / brows / mouth - they are the animated face kit); the emotion is body language only"""
    PLAIN_FACE, plain_face = _plain()
    who = plain_face(str(shot.get('char_prompt') or '').strip())
    act = str(shot.get('body_pose') or '').strip()
    if who:
        base = who
    elif sheet:
        base = 'Same character as the reference sheet.'
    else:                                                # no sheet: the character is described by the shot itself
        base = 'Only the main character of this scene: %s' % _only_char(plain_face(str(shot.get('image_prompt') or '')).replace(PLAIN_FACE, ''))[:500]
    span = BODY_SPAN[d['dist']]
    cut = ('the frame cuts the body at the %s; ' % ('neck' if span[1] < 0.2 else 'chest' if span[1] < 0.35 else 'waist' if span[1] < 0.6 else 'knees')
           if span[1] < 0.95 else 'the whole body from head to feet with margin on every side, nothing cropped; ')
    return ('%s Camera: %s. %sPose: %s. Emotion %s shown ONLY by body language (head tilt, shoulders, arms, hands). %s '
            'Only this one character, nothing else: no props unless held, no floor, no scenery, no cast shadow. '
            'Background: a perfectly flat uniform solid %s chroma screen (%s) filling the whole frame, no %s on the character, crisp clean edges, '
            'Neutral fill, no hard baked highlights; preserve the scene key direction: %s. Vertical 9:16.') % (
        base, char_phrase(d), cut, act or 'natural pose that fits the beat', d['emotion'], PLAIN_FACE, screen, hexv, screen,
        str(shot.get('scene_light') or 'match the environment, with soft fill')[:450])


def bg_prompt(shot, d, env='', master=False):
    """the EMPTY place for this shot: same camera, the character's spot left clear.
    1.5.4: without a bg_prompt the place comes from the environment plate's text + the shot description WITHOUT its character sentences
    1.5.10 master=True: this ONE plate is reused (cropped / zoomed) by the closer shots of the same place -> everything sharp, centre clear"""
    bp = str(shot.get('bg_prompt') or '').strip()
    where = {'left': 'the left third', 'right': 'the right third', 'center': 'the centre'}[d.get('pos') or 'center']
    if master:
        where = 'the centre and both thirds'
    room = ('leave %s of the frame calm and uncluttered where the character will be composited later%s' %
            (where, ', with a clear floor area for the feet' if d['dist'] in ('FS', 'WS', 'EWS', 'MLS') or master else ''))
    dof = (MASTER_DOF if master else DOF[d['dist']])
    cam = '%s; %s mm lens framing as for a %s; %s' % (ANGLE_EN[d['angle']], LENS[d['dist']], DIST_EN[d['dist']].split(':')[0], dof)
    body = bp or ' '.join(x for x in (_no_char(env), _no_char(shot.get('image_prompt'))) if x) or 'the location of the reference plate.'

    support = shot.get('static_support')
    cast = '; '.join(value[:180] for value in support[:5] if isinstance(value, str)) if isinstance(support, list) else ''
    layers = shot.get('environment_layers')
    depth = '; '.join(str(value.get('description') or '')[:180] for value in layers[:6] if isinstance(value, dict)) if isinstance(layers, list) else ''
    if shot.get('depth_planes'):
        depth += ' Show clear silhouettes on three distinct depth planes: foreground, midground behind it, and distant background.'
    cast_rule = 'Only these necessary stationary supporting actors may appear: ' + cast if cast else 'EMPTY of people, animals and character silhouettes.'
    return ('Background plate ONLY. No lead characters or independently animated actors. %s No text. Camera: %s. Composition: %s. '
            'Same location as the reference plate. Scene: %s. Light: %s. Depth and foreground: %s. Vertical 9:16.') % (
        cast_rule, cam, room, body[:900], str(shot.get('scene_light') or 'consistent with the location')[:450], depth or 'as directed by the composition')


# ---------------------------------------------------------------- 1.5.10 shared background plates
MASTER_DOF = ('deep focus: everything sharp from the foreground to the horizon, rich fine detail and texture everywhere '
              '(this one plate is reused, cropped and zoomed, for the closer shots of this place)')
ANGLE_GROUP = {'eye': 'eye', 'dutch': 'eye', 'low': 'low', 'high': 'high', 'bird': 'bird', 'worm': 'worm'}
SHARE_ZMAX = 3.2                       # deeper than this the crop gets too soft even from a 4K plate -> capped (close-ups blur it anyway)
SHARE_BLUR = {'ECU': 0.9, 'CU': 0.7, 'MCU': 0.45, 'MS': 0.2}


def env_of(shot):
    return re.split(r'[\s(]', str(shot.get('env') or '').strip())[0]


def share_plan(shots, on=True):
    """1.5.10: ONE master background per place and camera height. Shots of the same environment whose angle is eye-level / dutch share
    the plate of the widest of them (cropped, zoomed, softened for close-ups, tilted for dutch); a high / low / bird / worm angle is a
    really different view -> its own plate (again shared by every shot of that angle in that place).
    shots = directed shots that are made separately (bg_image_prompt). Sets x['bg_from'] (label of the master) + x['bg_crop'] on the
    sharers and x['bg_master'] = number of sharers on masters. Idempotent. -> {master_label: [sharer labels]}"""
    for x in shots:
        for k in ('bg_from', 'bg_crop', 'bg_master'):
            x.pop(k, None)
    if not on:
        return {}
    groups = {}
    for x in shots:
        d = x.get('dir') or {}
        ev = env_of(x)
        if not ev or not d.get('dist') or any(x.get(key) for key in ('bg_prompt_own', 'environment_layers', 'static_support', 'actor_blocking')):
            continue                                     # no known place -> nothing to share safely
        light = ' '.join(str(x.get('scene_light') or '').casefold().split())
        groups.setdefault((ev, ANGLE_GROUP.get(d.get('angle'), 'eye'), light), []).append(x)
    plan = {}
    for xs in groups.values():
        if len(xs) < 2:
            continue
        m = min(xs, key=lambda x: (-DISTS.index(x['dir']['dist']), xs.index(x)))   # the widest (the earliest on a tie)
        ml = str(m.get('n')).zfill(2)
        sh = []
        side = 1
        for x in xs:
            if x is m:
                continue
            x['bg_from'] = ml
            x['bg_crop'] = crop_spec(x['dir'], m['dir'], side)
            side = -side
            sh.append(str(x.get('n')).zfill(2))
        m['bg_master'] = len(sh)
        plan[ml] = sh
    return plan


def crop_spec(d, md, side=1):
    """how a sharer is cut out of its master plate: zoom z (focal length ratio), centre (cx, cy as fractions), blur (0..1, depth of field
    of the closer lens), rot (degrees, dutch)"""
    z = max(1.0, min(SHARE_ZMAX, LENS[d['dist']] / float(LENS[md['dist']])))
    rot = 0.0
    if d.get('angle') == 'dutch' and md.get('angle') != 'dutch':
        rot = 7.0 * side; z = max(z, 1.3)              # a tilted crop needs a little zoom so no corner is empty
    room = 0.5 - 0.5 / z                                 # how far the centre may move and stay inside the plate
    pos = {'left': 1, 'right': -1}.get(d.get('pos'), 0) or side * 0.3
    cx = 0.5 + pos * room * 0.55                         # the character's side gets the plate's other half: same place, new view
    cy = 0.5 - room * (0.35 if d['dist'] in ('ECU', 'CU', 'MCU') else 0.0) + room * (0.3 if d['dist'] in ('FS', 'MLS') else 0.0)
    return {'z': round(z, 3), 'cx': round(cx, 3), 'cy': round(cy, 3), 'blur': SHARE_BLUR.get(d['dist'], 0.0), 'rot': rot}


# ---------------------------------------------------------------- compositing
def place(d, bbox, frame):
    """where the keyed character goes on the background.
    bbox = (x0, y0, x1, y1) of the character's visible pixels in its own image, frame = (W, H)
    -> (scale, x, y) : resize the character image by scale and paste its top-left at (x, y)"""
    W, H = frame
    x0, y0, x1, y1 = bbox
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    dist = d.get('dist') or 'MS'
    cx = {'left': W * 0.36, 'right': W * 0.64, 'center': W * 0.5}[d.get('pos') or 'center']
    if dist in FIGURE:                                   # whole figure standing on the floor
        hf, feet = FIGURE[dist]
        sc = H * hf / bh
        if d.get('angle') == 'high':
            feet -= 0.04
        x, y = cx - (x0 + bw / 2.0) * sc, H * feet - y1 * sc
    else:                                                # framed body: the cut edge sits on the bottom of the frame
        fill = {'ECU': 1.0, 'CU': 0.62, 'MCU': 0.60, 'MS': 0.66, 'MLS': 0.78}[dist]
        sc = min(H * fill / bh, W * (1.05 if dist in ('ECU', 'CU') else 0.95) / bw)
        x, y = cx - (x0 + bw / 2.0) * sc, H - y1 * sc
        if dist == 'ECU':
            y = H * 0.5 - (y0 + bh / 2.0) * sc
    return sc, x, y


def summary_fa(d):
    return '%s · %s · %s · %s' % (DIST_FA.get(d.get('dist'), ''), VIEW_FA.get(d.get('view'), ''), ANGLE_FA.get(d.get('angle'), ''), EMO_FA.get(d.get('emotion'), ''))


PROMPT_RULES = """DIRECTION RULES (each shot is directed, not just illustrated):
- KEEP IT SIMPLE AND MOSTLY STATIC. This channel is a deadpan, locked-off look: one clean composition per shot, camera still or with a very
  slight push. No dutch angles, no whip pans, no zooms, no rack focus, no lens flares, no showy moves. A cut has to earn its place.
- distance: ECU (eyes only, at most one in the whole video), CU (face - reactions, punchlines), MCU (head+chest - talking beats, the hook),
  MS (waist up - actions with hands), MLS (knees up), FS (whole body - movement, body comedy), WS (character small - new place, isolation),
  EWS (tiny figure - scale jokes). Change the size between consecutive shots in the same place (no jump cuts) but never chase variety:
  two shots at the same size are fine when nothing new is revealed.
- view: front (direct address, the hook), 3q_left / 3q_right (default for acting), profile_left / profile_right (walking, confronting, looking at
  something), back (only for a quiet beat where the face does not matter - leaving, looking at a huge thing; at most once, never the hook).
  Keep the screen direction inside one location (180-degree rule) unless the character turns in that beat.
- angle: eye is the default for almost every shot; low (power, pride, threat) and high (small, lost, sad, scared) only when the line needs it;
  bird / worm for scale jokes only; never dutch.
- emotion: pick from neutral, happy, joy, laugh, smug, sly, proud, love, relieved, sad, cry, angry, furious, surprised, shocked, scared, worried,
  disgust, confused, skeptical, thinking, bored, tired, embarrassed, determined, pain, deadpan, excited - it must follow from the line AND from
  what happens to the character ("event"). intensity 0-1. The cartoon eyes / brows / mouth are chosen from it automatically and are ADDED
  IN THE ANIMATION - no image ever draws them: every picture of the character has a plain face (no eyes, brows or mouth drawn). Give the emotion
  room to differ between shots (do not return the same expression for every beat) and keep the eye/brow/mouth geometry tied to the head so the
  kit lands on the face, not next to it.
- the character and the background are generated SEPARATELY: char_prompt = only the character (pose, expression, view, framing) - no place;
  bg_prompt = only the place with the same camera, EMPTY of any character, with calm space where the character will stand."""
