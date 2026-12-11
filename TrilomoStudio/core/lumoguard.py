"""Trilomo 1.0.3 - Lumo guard.

Lumo (the channel mascot) is NEVER drawn by Flow or the Gemini image engines: he is a separate 2D overlay that the
Lumo studio renders and the edit composites on top of the finished picture. This module keeps him out of every image:

  * clean_storyboard(res, script)  - after the storyboard AI answers (and once for old saved storyboards):
      a shot that only carries a LUMO line is merged into the neighbouring narrator shot (the picture holds while Lumo
      talks over it), and every prompt / character sheet / environment plate is scrubbed of Lumo / mascot mentions.
  * scrub(text)                    - removes Lumo / mascot phrases and clauses from one image prompt.
  * safe_prompts(items)            - last gate before the image robot: scrubs prompts, drops Lumo-only items.

Pure python, no dependencies; the original shots are kept in res['_pre_lumo_guard'] when anything changed (reversible).
"""
import re

VERSION = 2          # 1.5.4: old storyboards are checked again once (separate layers + a plain face)

# 1.7: Lumo is no longer a separate overlay - he IS the narrator and stands in front of the camera, so the guard stops
# removing him from the storyboard / prompts. The plain-face rule stays (his eyes / brows / mouth are animated layers).
ON_CAMERA = False


def set_on_camera(value):
    """True = Lumo is the on-camera narrator (do not scrub him out of the pictures)"""
    global ON_CAMERA
    ON_CAMERA = bool(value)
    return ON_CAMERA
# 1.5.4: the cartoon eyes / brows / mouth are NEVER drawn by an image engine: they are animated layers (facekit) added in the
# animation. Every picture of the protagonist (sheet, character alone, old combined shots) asks for a PLAIN face instead.
PLAIN_MARK = 'PLAIN face'
PLAIN_FACE = ('Face: photorealistic head (real skin / fur / feathers, real nose / snout / beak, real ears, real head shape) with a PLAIN face: '
              'NO eyes, NO eyebrows and NO mouth drawn at all - no cartoon stickers, no painted or drawn facial features; the skin / fur stays '
              'smooth and evenly lit where they would be (an animal keeps its real snout, muzzle or beak, closed). The eyes, brows and mouth are '
              'added later as separate animated layers.')
_STK = re.compile(r'sticker|cartoon|white ovals?|black outlines?|thick black|black pupils?', re.I)
_FACEISH = re.compile(r'photorealistic (face|head)|real (face|head)|no shading|3d on|do not cartoonize|as if pasted', re.I)
_FEAT = re.compile(r'\beyes?\b|eyebrows?|\bbrows?\b|\bmouths?\b|\bpupils?\b|\bface\b', re.I)
_TAIL = r"\s*(?:\([^)\n]{0,30}\)|\[[^\]\n]{0,30}\]|,\s*[a-z ]{0,20})?\s*\)?\s*[*_]*\s*:\s*[*_]*\s*"
LUMO_PREFIX = re.compile(r"^[\s*_>#\-\u2022\"']*\(?\s*lumo\b" + _TAIL, re.I)
NARR_PREFIX = re.compile(r"^[\s*_>#\-\u2022\"']*\(?\s*(?:narrator|narr|n|voice|vo|v\.o\.)" + _TAIL, re.I)
MASCOT = re.compile(r"\b(lumo|lumo's|mascots?|mascot's)\b", re.I)
# 1.3.5: "HAND: pat - ..." = the Narrator's hand, a SILENT stage direction (never spoken, never a shot, never a caption)
STAGE_RE = re.compile(r"^\s*[\*_\[\(>#\-\u2022]*\s*(?:narrator'?s?\s*)?hand\s*[\*_\]\)]*\s*(?::|\s[-\u2014]\s)", re.I)


def is_stage(line):
    return bool(STAGE_RE.match(line or ''))


def strip_stage(text):
    """the script without its HAND: lines"""
    if not text or 'hand' not in text.lower():
        return text or ''
    return '\n'.join(ln for ln in text.split('\n') if not STAGE_RE.match(ln))


def hand_poses():
    """pose -> info from TrilomoStudio/assets/hand/hand.json (only poses whose picture exists)"""
    import json, os
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'hand')
    try:
        cat = json.load(open(os.path.join(d, 'hand.json'), encoding='utf-8'))['poses']
    except (OSError, ValueError, KeyError):
        return {}
    return {k: v for k, v in cat.items() if os.path.isfile(os.path.join(d, v.get('file') or k + '.png'))}


def hand_rule():
    """the HAND line rule for the script writer / doctor / storyboard"""
    ps = hand_poses()
    if not ps:
        return ''
    return ("NARRATOR'S HAND (channel canon): the Narrator is never seen except for ONE hand (a man's hand, white sleeve rolled up) "
            "that sometimes deals with Lumo. Write it as its own line \"HAND: <pose> - <what happens>\" right after the line it reacts "
            "to; it is a SILENT stage direction (never spoken, never counted as words, never a shot). Use it in about 1 Short of 2, at most "
            "ONCE per Short, never in the hook, only inside a Lumo cameo, and it plays the Narrator's tone there: cold = nudge (pushes him "
            "out), fed up = pinch or lift (picks him up and carries him out; he may come back from the other side later), shove (shoves him out), ignoring = mug (sips "
            "coffee and carries on), go away = shoo, rare secret softness (about 1 Short in 6, then denied) = pat or thumbs_up. The edit gags - cover (palm over his mouth, voice dies), lift (he is lifted out of frame), shove (he is shoved out) - are the Narrator's weapons and are capped by the skill (cover at most once per Short and every 4-5 videos; lift/shove at most once per video). It never "
            "hits or hurts Lumo. The arm picks its side by itself; add \"- from the top\" / \"- from below\" / \"- from the other side\" "
            "only when the direction matters. "
            "Poses: " + '; '.join('%s = %s' % (k, v.get('en', '')) for k, v in ps.items()) + ".")
_PHRASE = re.compile(r"\s*,?\s*\b(?:and|with|next to|beside|besides|alongside|while|as|plus|together with|accompanied by|watched by|looking at|talking to)\s+"
                     r"(?:the\s+|a\s+|an\s+|little\s+|tiny\s+|small\s+|cute\s+|cartoon\s+|2d\s+|flat\s+|channel\s+|our\s+|his\s+|her\s+)*"
                     r"(?:lumo|mascot)(?:'s)?\b(?:\s*,?\s*(?:the|a|our)\s+(?:little\s+|cartoon\s+|channel\s+)*mascot\b)?", re.I)
_WORD = re.compile(r"[a-z0-9']+")


def _toks(s):
    return [w.strip("'") for w in _WORD.findall((s or '').lower()) if w.strip("'")]


def script_lines(script):
    """'LUMO: ...' / 'NARRATOR: ...' lines -> [(speaker, text)] (markdown labels and '(LUMO, excited):' tolerated)"""
    out = []
    for raw in (script or '').splitlines():
        s = raw.strip()
        if not s or STAGE_RE.match(s):
            continue
        m = LUMO_PREFIX.match(s)
        if m:
            t = s[m.end():].strip()
            if t:
                out.append(('lumo', t))
            continue
        m = NARR_PREFIX.match(s)
        out.append(('narrator', (s[m.end():] if m else s).strip()))
    return [x for x in out if x[1]]


def has_lumo(text):
    return bool(MASCOT.search(text or ''))


def scrub(text):
    """drop every phrase / clause that names Lumo or a mascot; the rest of the prompt stays word for word"""
    t = text or ''
    if ON_CAMERA:                                        # 1.7: he is the narrator on camera, his name belongs in the prompt
        return t
    if not MASCOT.search(t):
        return t
    t = _PHRASE.sub('', t)
    out = []
    for sent in re.split(r'(?<=[.!?;])\s+|\n+', t):
        if not MASCOT.search(sent):
            out.append(sent)
            continue
        parts = [p for p in re.split(r'\s*,\s*|\s+-\s+|\s*\(\s*|\s*\)\s*', sent) if p.strip()]
        keep = [p for p in parts if not MASCOT.search(p)]
        if keep and len(' '.join(keep)) >= 12:
            s2 = ', '.join(keep).strip(' ,')
            if sent.rstrip()[-1:] in '.!?;' and s2[-1:] not in '.!?;':
                s2 += sent.rstrip()[-1]
            out.append(s2)
    return re.sub(r'\s{2,}', ' ', ' '.join(o for o in out if o.strip())).strip()


def plain_face(text, add=False):
    """1.5.4: drop every sentence that asks for the flat cartoon eyes / brows / mouth stickers; add=True: + the PLAIN face rule
    (once). Idempotent; a prompt without sticker words and add=False comes back word for word."""
    t = text or ''
    if PLAIN_MARK in t:
        return t
    if _STK.search(t) and _FEAT.search(t):
        out = []
        for sent in re.split(r'(?<=[.!?;])\s+|\n+', t):
            if not (_STK.search(sent) and _FEAT.search(sent)):
                out.append(sent)
                continue
            # only the run of face clauses that holds the sticker words goes; the rest of the sentence stays word for word
            cl = re.split(r'\s*,\s*|\s+-\s+', sent)
            face = [bool(_STK.search(c) or _FEAT.search(c) or _FACEISH.search(c)) for c in cl]
            drop = set()
            i = 0
            while i < len(cl):
                if face[i]:
                    j = i
                    while j < len(cl) and face[j]:
                        j += 1
                    if any(_STK.search(cl[k]) for k in range(i, j)):
                        drop.update(range(i, j))
                    i = j
                else:
                    i += 1
            keep = [c for k, c in enumerate(cl) if k not in drop and c.strip()]
            if keep:
                s2 = ', '.join(keep).strip(' ,')
                end = sent.rstrip()[-1:]
                if end in '.!?;' and s2[-1:] not in '.!?;':
                    s2 += end
                out.append(s2)
        t = re.sub(r'\s{2,}', ' ', ' '.join(o for o in out if o.strip())).strip()
    if add:
        t = (t.rstrip() + (' ' if t.strip() else '') + PLAIN_FACE).strip()
    return t


def _cov(shot_t, line_t):
    if not shot_t or not line_t:
        return 0.0
    ls = set(line_t)
    return sum(1 for w in shot_t if w in ls) / len(shot_t)


def _is_lumo_shot(x, lumo, narr):
    if ON_CAMERA:                                        # 1.7: a Lumo line is simply his line, shown on camera
        return False
    if str(x.get('speaker') or '').lower() == 'lumo' or x.get('lumo_slot') or x.get('lumo'):
        return True
    line = str(x.get('line') or '')
    if LUMO_PREFIX.match(line):
        return True
    if not lumo:
        return False
    st = _toks(line)
    if not st:
        return False
    norm = ' '.join(st)
    if any(norm and norm in ' '.join(t) for t in lumo) and not any(norm in ' '.join(t) for t in narr):
        return True
    bl = max((_cov(st, t) for t in lumo), default=0)
    bn = max((_cov(st, t) for t in narr), default=0)
    return bl >= 0.7 and bl >= bn + 0.15


def _strip_label(line):
    s = str(line or '')
    m = LUMO_PREFIX.match(s) or NARR_PREFIX.match(s)
    return s[m.end():].strip() if m else s.strip()


def clean_storyboard(res, script=None):
    """idempotent; mutates and returns res. res['lumo_guard'] = {'v', 'merged', 'scrubbed'}"""
    if not isinstance(res, dict):
        return res
    lines = script_lines(script)
    lumo = [_toks(t) for s, t in lines if s == 'lumo']
    narr = [_toks(t) for s, t in lines if s != 'lumo']
    shots = [x for x in (res.get('shots') or []) if isinstance(x, dict)]
    orig = {'shots': [dict(x) for x in shots], 'character_sheet_prompt': res.get('character_sheet_prompt'),
            'environments': [dict(e) for e in res.get('environments') or [] if isinstance(e, dict)]}
    merged, scrubbed, kept, pending = 0, 0, [], []
    for x in shots:
        ln = str(x.get('line') or '')
        if STAGE_RE.match(ln):                       # 1.3.5: a HAND: stage direction is never a shot
            merged += 1
            continue
        if '\n' in ln and any(STAGE_RE.match(p) for p in ln.split('\n')):
            x['line'] = strip_stage(ln).strip()
        if _is_lumo_shot(x, lumo, narr):
            t = _strip_label(x.get('line'))
            merged += 1
            if kept:
                k = kept[-1]
                k['line'] = (str(k.get('line') or '').rstrip() + ' ' + t).strip()
                try:
                    k['seconds'] = round(float(k.get('seconds') or 0) + float(x.get('seconds') or 0), 1) or k.get('seconds')
                except (TypeError, ValueError):
                    pass
                k['lumo_over'] = True
            else:
                pending.append(x)
            continue
        if pending:                                  # the video opens with Lumo: his line goes before the first narrator shot
            x['line'] = (' '.join(_strip_label(p.get('line')) for p in pending) + ' ' + str(x.get('line') or '')).strip()
            try:
                x['seconds'] = round(float(x.get('seconds') or 0) + sum(float(p.get('seconds') or 0) for p in pending), 1) or x.get('seconds')
            except (TypeError, ValueError):
                pass
            x['lumo_over'] = True; pending = []
        if LUMO_PREFIX.match(str(x.get('line') or '')):
            x['line'] = _strip_label(x['line'])
        kept.append(x)
    for x in kept:
        for f in ('image_prompt', 'video_prompt', 'face_expression', 'shot_type', 'camera'):
            v = x.get(f)
            if isinstance(v, str) and MASCOT.search(v):
                x[f] = scrub(v); scrubbed += 1
        if str(x.get('caption') or '').strip().lower() in ('lumo', 'mascot'):
            x['caption'] = ''
    v = res.get('character_sheet_prompt')
    if isinstance(v, str) and MASCOT.search(v):
        res['character_sheet_prompt'] = scrub(v); scrubbed += 1
    for e in res.get('environments') or []:
        if isinstance(e, dict):
            for f in ('sheet_prompt', 'name'):
                if isinstance(e.get(f), str) and MASCOT.search(e[f]):
                    e[f] = scrub(e[f]); scrubbed += 1
    if merged or scrubbed:
        res.setdefault('_pre_lumo_guard', orig)
    if 'shots' in res:
        res['shots'] = kept
    res['lumo_guard'] = {'v': VERSION, 'merged': merged, 'scrubbed': scrubbed}
    direct_storyboard(res)
    return res


SEP_V = 2          # 1.5.4: always separate (also without a character sheet) + a plain face


def direct_storyboard(res):
    """1.5: every shot is DIRECTED (distance, view, angle, emotion, gaze - direction.direct) and, when the protagonist is in it, made
    SEPARATELY: bg_image_prompt = the empty place with the same camera, char_image_prompt = the character alone on a chroma screen
    ({SCREEN} / {HEX} are filled by the image robot with the colour the character does not contain). Idempotent."""
    try:
        try:
            import direction as D
        except ImportError:
            from . import direction as D
    except Exception:
        return res
    shots = [x for x in (res.get('shots') or []) if isinstance(x, dict)]
    if not shots:
        return res
    try:
        D.direct(shots)
    except Exception:
        return res
    try:
        from . import cast_direction
    except ImportError:
        import cast_direction
    cast_direction.bind(res)
    sep = bool(res.get('production')) or res.get('separate') is not False
    sheet = bool(res.get('character_sheet_prompt'))
    if isinstance(res.get('character_sheet_prompt'), str) and res['character_sheet_prompt'].strip():
        res['character_sheet_prompt'] = plain_face(res['character_sheet_prompt'], add=True)
    envs = {}
    for k, e in enumerate([e for e in res.get('environments') or [] if isinstance(e, dict)]):
        for lab in (str(e.get('id') or ''), 'E%d' % (k + 1)):
            if lab:
                envs.setdefault(lab, str(e.get('sheet_prompt') or ''))
    for x in shots:
        x.pop('bg_from', None); x.pop('bg_crop', None); x.pop('bg_master', None)
        if isinstance(x.get('image_prompt'), str):
            x['image_prompt'] = plain_face(x['image_prompt'], add=x.get('uses_character') is not False)
        if isinstance(x.get('char_prompt'), str):
            x['char_prompt'] = plain_face(x['char_prompt'])
        d = x.get('dir') or {}
        if not d.get('view'):
            continue
        if sep and x.get('uses_character') is not False and x.get('image_prompt'):
            ev = re.split(r'[\s(]', str(x.get('env') or '').strip())[0]
            bp = D.bg_prompt(x, d, envs.get(ev, ''))
            x['bg_image_prompt'] = scrub(bp) if MASCOT.search(bp) else bp
            cp = D.char_prompt(x, d, '{SCREEN}', '{HEX}', sheet=sheet)
            x['char_image_prompt'] = scrub(cp) if MASCOT.search(cp) else cp
            x['separate'] = SEP_V
            d['plain'] = 1                               # the face kit is always put on in the animation
            if 'map_plan' in x:
                look = ('Use the first attachment as the exact clean plate: preserve its aspect ratio, background pixels, '
                        'camera framing, perspective, horizon, focus and existing supporting actors. Reference only: '
                        'composite each directed character from their identity reference into that plate. Match its camera and lens, '
                        'with correct foot contact, depth, occlusion, light direction, color and contact shadow. '
                        'Character framing: %s. Action: %s. Lighting and placement: %s %s' %
                        (D.char_phrase(d), str(x.get('char_prompt') or x.get('line') or '')[:450],
                         str(x.get('scene_light') or '')[:450], str(x.get('actor_blocking') or '')[:350]))
                staging = cast_direction.describe(x)
                x['look_prompt'] = plain_face(scrub(look + (' Cast direction: ' + staging if staging else '')), add=True)
        else:
            x.pop('bg_image_prompt', None); x.pop('char_image_prompt', None); x.pop('separate', None)
            x.pop('look_prompt', None)
            d.pop('plain', None)
            if x.get('uses_character') is False:
                ev = re.split(r'[\s(]', str(x.get('env') or '').strip())[0]
                x['bg_image_prompt'] = D.bg_prompt(x, d, envs.get(ev, ''))
    # 1.5.10: one background per place (and camera height), cropped for the closer shots - not a new plate for every shot
    try:
        sepd = [x for x in shots if x.get('separate') and x.get('bg_image_prompt')]
        plan = D.share_plan(sepd, on=res.get('bg_share') is not False)
        for x in sepd:
            if x.get('bg_master'):
                ev = re.split(r'[\s(]', str(x.get('env') or '').strip())[0]
                bp = D.bg_prompt(x, x['dir'], envs.get(ev, ''), master=True)
                x['bg_image_prompt'] = scrub(bp) if MASCOT.search(bp) else bp
        res['bg_plan'] = plan
    except Exception:
        res.pop('bg_plan', None)
    return res


def skip_shot(x):
    """a shot that must never reach an image engine (defensive: a guarded storyboard has none)"""
    if ON_CAMERA:
        return False
    return isinstance(x, dict) and (str(x.get('speaker') or '').lower() == 'lumo' or bool(x.get('lumo_slot'))
                                    or bool(LUMO_PREFIX.match(str(x.get('line') or ''))))


def safe_prompts(items):
    """last gate before Flow / the Gemini app: [{'prompt', ...}] -> scrubbed, Lumo-only items dropped"""
    out = []
    for p in items or []:
        if not isinstance(p, dict) or (not ON_CAMERA and (p.get('lumo') or p.get('lumo_slot'))):
            continue
        t = str(p.get('prompt') or '')
        if MASCOT.search(t):
            t = scrub(t)
            if len(t.strip()) < 12:
                continue
            p = {**p, 'prompt': t}
        # 1.5.4: no cartoon face stickers in any picture; the sheet and every picture of the character get the plain face
        who = str(p.get('label')) == '00' or '00' in [str(r) for r in (p.get('refs') or [])]
        t2 = plain_face(t, add=who and str(p.get('kind') or 'shot') in ('ref', 'shot', 'green') and not p.get('char'))
        if t2 != t:
            p = {**p, 'prompt': t2}
        if isinstance(p.get('char'), str):
            c2 = plain_face(scrub(p['char']) if MASCOT.search(p['char']) else p['char'], add=True)
            if c2 != p['char']:
                p = {**p, 'char': c2}
        out.append(p)
    return out
