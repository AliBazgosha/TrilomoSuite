"""Trilomo 1.1 - "live layers": every storyboard shot -> layers that can move (local, free, no Adobe needed).

For each shot:
  1. the green-screen variants Flow made (K = the shot with its background replaced, G = a separate generation on a screen)
     are copied to 05_photoshop/green/ (+ a transparent PNG of each) - ready for Photoshop
  2. the subject is cut out: the keyed K variant when it is the same picture, + the local cut-out model (BiRefNet) when installed
  3. the background plate: the environment's live loop (Flow Veo Lite, or a local seamless loop) -> env sheet -> repaired shot
     (each shot uses a different crop of the shared background; the subject's colours are pulled toward the plate, contact shadow)
  4. the cartoon face stickers (eyes, pupils, brows, mouth) become separate layers -> 05_photoshop/rig/<shot>/
  5. rig.json - the native renderer (kind 'rig') and After Effects build from it

Files: cutouts/<shot>_subject.png + _plate.png keep the old parallax / AE paths working.
"""
import os, re, json, time, glob, shutil, threading
import numpy as np
from PIL import Image, ImageOps

import layers as L
import rig as R

X = {}
LOCK = threading.RLock()          # 1.6: reentrant - build() may approve the sheet poses itself while it holds the lock
DEF = {'live_on': True, 'live_rig': True, 'live_limbs': False, 'live_talk': True, 'live_local_loops': False, 'live_ml': True, 'live_strength': 1.0,
       'live_puppet': True, 'live_ai_joints': True, 'live_scene_masks': False, 'live_auto_poses': True,
       'live_depth_planes': True, 'live_surface_maps': False, 'live_pose_variants': False, 'live_flow_loops': False,
       'live_zones': False, 'live_zones_ai': True, 'live_zone_strength': 1.0}


def init(**kw):
    X.update(kw)


def log(*a):
    try:
        X['log']('live', *a)
    except Exception:
        pass


def C(k):
    v = (X['cfg']() or {}).get(k)
    return DEF.get(k) if v is None else v


def opts():
    return {k: C(k) for k in DEF}


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return 0


def dirs(p):
    d = os.path.join(p, '05_photoshop')
    return {'green': os.path.join(d, 'green'), 'cut': os.path.join(d, 'cutouts'), 'rig': os.path.join(d, 'rig'), 'live': os.path.join(d, 'live')}


# ---------------------------------------------------------------- what the project has
def _env_label(res_envs, raw):
    ev = re.split(r'[\s(]', str(raw or '').strip())[0]
    for k, e in enumerate(res_envs):
        rid = str(e.get('id') or '')
        lab = rid if re.match(r'^E\d{1,2}$', rid) else 'E%d' % (k + 1)
        if ev and (ev == rid or ev == lab):
            return lab
    return ''


def plan(pid):
    """-> dict with shots (key, label, src, env, uses_character, green files) and envs (label, sheet, flow loop, uses)"""
    from core.shorts_direction import MAPS, poses, uses_sheet_rig
    from core import cast_direction
    CUT, PJ, PS = X['CUT'], X['PJ'], X['PS']
    c = CUT.ctx_of(pid)
    p, sid, res = c['p'], c['sid'], c['res'] or {}
    production = bool(res.get('production'))
    depth_planes, use_maps, use_variants = (C(key) for key in ('live_depth_planes', 'live_surface_maps', 'live_pose_variants'))
    cast = cast_direction.roster(res)
    try:
        _, _, _, src = PS._sources(pid)
    except Exception:
        src = {}
    envs_raw = [e for e in res.get('environments') or [] if isinstance(e, dict) and e.get('sheet_prompt')]
    files = []
    if sid is not None:
        try:
            PJ.mv_data()
        except Exception:
            pass
        files = PJ._flow_files(sid, refs=True, extra=True)
    by = {}
    for f in files:                                     # newest job first, pick first -> the first one per label wins
        by.setdefault(str(f.get('label') or ''), f)
    shots, use = [], {}
    for i, b in enumerate(c['board']):
        n = b.get('n', i + 1)
        try:
            lab = str(int(n)).zfill(2)
        except (TypeError, ValueError):
            lab = str(n).zfill(2)
        key = PS._key(lab)
        P = PS.paths(p, key)
        s0 = (src.get(key) or {}).get('path') or ''
        img = P['png'] if os.path.isfile(P['png']) and _mt(P['png']) >= _mt(s0) else s0
        env = _env_label(envs_raw, b.get('env'))
        if env:
            use[env] = use.get(env, 0) + 1
        shots.append({'key': key, 'label': lab, 'i': i, 'src': img if img and os.path.isfile(img) else '', 'env': env,
                      'char': b.get('uses_character') is not False, 'line': b.get('line') or '', 'shot_type': b.get('shot_type') or '',
                      'green_edit': (by.get('K' + lab) or {}).get('rel', ''), 'green_gen': (by.get('G' + lab) or {}).get('rel', ''),
                      'look_required': bool(b.get('look_prompt')), 'look': (by.get('R' + lab) or {}).get('rel', ''),
                      'poses': [{**pose, 'src': (by.get(f'P{index}_{lab}') or {}).get('rel', '')}
                                for index, pose in enumerate(poses(b), 1)] if use_variants and b.get('look_prompt') else [],
                      'map_plan': (b.get('map_plan') or dict(MAPS)) if use_maps and b.get('uses_character') is not False
                                   and ('map_plan' in b or production) else ({} if 'map_plan' in b else None),
                      'depth_planes': bool(depth_planes and (production or b.get('depth_planes'))), 'seconds': b.get('seconds') or 2.5,
                      'actors': cast_direction.actors(b, cast) if cast else [],
                      'dir': {k: v for k, v in (b.get('dir') or {}).items() if k != 'why'}, 'sep': bool(b.get('separate')),
                      'bg': (by.get(lab) or {}).get('rel', ''),
                      'bg_from': (by.get(lab) or {}).get('shared_from') or '', 'bg_crop': (by.get(lab) or {}).get('crop') or None,
                      'bg_master': (by.get(str((by.get(lab) or {}).get('shared_from') or '')) or {}).get('rel', '') if (by.get(lab) or {}).get('shared_from') else '',
                      'scene_notes': json.dumps({k: b.get(k) for k in ('environment_layers', 'actor_blocking', 'actors', 'scene_light', 'camera', 'static_support', 'seconds')}, ensure_ascii=False),
                      'required_layers': sum(isinstance(layer, dict) and layer.get('role') != 'background' and bool(layer.get('description'))
                                             for layer in (b.get('environment_layers') or [])),
                      'hint': ' '.join(str(b.get(k) or '') for k in ('char_prompt', 'image_prompt'))[:600]})
    have = {sh['key'] for sh in shots}
    for key in sorted((k for k in src if re.match(r'^shot_\d+$', k) and k not in have), key=lambda k: int(k[5:])):
        P = PS.paths(p, key)                            # images without a storyboard line (added by hand / older projects)
        s0 = src[key].get('path') or ''
        img = P['png'] if os.path.isfile(P['png']) and _mt(P['png']) >= _mt(s0) else s0
        lab = key[5:].zfill(2)
        shots.append({'key': key, 'label': lab, 'i': len(shots), 'src': img if img and os.path.isfile(img) else '', 'env': '', 'char': True,
                      'line': '', 'shot_type': '', 'green_edit': (by.get('K' + lab) or {}).get('rel', ''), 'green_gen': (by.get('G' + lab) or {}).get('rel', ''),
                      'dir': {}, 'sep': False, 'bg': '', 'hint': ''})
    shots.sort(key=lambda sh: int(sh['key'][5:]) if re.match(r'^shot_\d+$', sh['key']) else 999)
    envs = []
    for k, e in enumerate(envs_raw):
        rid = str(e.get('id') or '')
        lab = rid if re.match(r'^E\d{1,2}$', rid) else 'E%d' % (k + 1)
        envs.append({'label': lab, 'name': e.get('name') or lab, 'uses': use.get(lab, 0), 'sheet': (by.get(lab) or {}).get('rel', ''),
                     'flow_loop': (by.get('L' + lab) or {}).get('rel', '')})
    sheet = (by.get('00') or {}).get('rel', '')
    sheet_ok = bool(sheet and os.path.isfile(sheet))
    poses = []
    if sheet_ok:
        try:
            import sheet_rig
            poses = sheet_rig.approved(p, sheet)
        except Exception as e:
            log('sheet poses', repr(e))
    for shot in shots:
        # 1.6: the sheet rig needs the sheet AND an approved pose for this angle; otherwise the shot keeps its own cut-out
        shot['sheet_rig'] = bool(sheet_ok and uses_sheet_rig(shot['char'], shot.get('actors'), C('live_puppet'))
                                 and _pose_ready(shot, poses))
    return {'p': p, 'sid': sid, 'shots': shots, 'envs': envs, 'fmt': c['fmt'], 'title': c['title'], 'characters': cast,
            'sheet': sheet if sheet and os.path.isfile(sheet) else '',
            'protagonist': str(res.get('character_sheet_prompt') or '')[:400]}


def _pose_ready(shot, poses):
    """is there an approved sheet pose for every view this shot needs?"""
    if not poses:
        return False
    if shot.get('actors'):
        return all(any(pose['view'] == actor['view'] and pose.get('actor', 'lead') == actor['id'] for pose in poses)
                   for actor in shot['actors'])
    view = (shot.get('dir') or {}).get('view') or 'front'
    return any(pose['view'] == view for pose in poses)


def uses_sheet_rig_local(shot, pl):
    """would this shot want the sheet rig if the poses existed? (used to decide whether reading the sheet is worth it)"""
    from core.shorts_direction import uses_sheet_rig
    return bool(shot.get('char') and uses_sheet_rig(True, shot.get('actors') or [], C('live_puppet')))


def size_of(pl):
    return (1080, 1920) if pl.get('fmt') != 'long' else (1920, 1080)


def loop_path(p, env):
    return os.path.join(dirs(p)['live'], '%s_loop.mp4' % env)


def rig_json(p, key):
    return os.path.join(dirs(p)['rig'], key, 'rig.json')


def crop_for(i):
    """a different framing of the shared background for every shot"""
    return [{'zoom': 1.0, 'fx': 0.5, 'fy': 0.5}, {'zoom': 1.18, 'fx': 0.3, 'fy': 0.45}, {'zoom': 1.1, 'fx': 0.72, 'fy': 0.55},
            {'zoom': 1.28, 'fx': 0.5, 'fy': 0.35}][i % 4]


# ---------------------------------------------------------------- environments
def build_env(pl, e, force=False, say=None):
    """-> loop path or '' . Flow loop (seamless cross-fade + its sound as ambience) or a local living plate"""
    p = pl['p']
    out = loop_path(p, e['label'])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    W, H = size_of(pl)
    if e.get('flow_loop') and os.path.isfile(e['flow_loop']):
        meta = out + '.json'
        try:
            old = json.load(open(meta, encoding='utf-8'))
        except Exception:
            old = {}
        if force or old.get('src') != e['flow_loop'] or not os.path.isfile(out):
            say and say('پس‌زمینه‌ی زنده‌ی %s (Flow) بی‌درز می‌شود…' % e['name'])
            try:
                R.seamless(e['flow_loop'], out)
                amb = R.ambience(e['flow_loop'], os.path.join(os.path.dirname(out), '%s_ambience.wav' % e['label']))
                json.dump({'src': e['flow_loop'], 'by': 'flow', 'amb': amb or '', 'at': time.time()}, open(meta, 'w', encoding='utf-8'))
            except Exception as ex:
                log('seamless failed', e['label'], repr(ex))
                shutil.copyfile(e['flow_loop'], out)
                json.dump({'src': e['flow_loop'], 'by': 'flow', 'at': time.time()}, open(meta, 'w', encoding='utf-8'))
        return out
    if C('live_zones'):                                  # 1.5.10: every shot gets its own quiet living background from ITS plate (zones)
        return out if os.path.isfile(out) and _loop_by(out) == 'flow' else ''
    if not (C('live_local_loops') and e.get('sheet') and os.path.isfile(e['sheet']) and e.get('uses', 0) >= 2):
        return out if os.path.isfile(out) else ''
    meta = out + '.json'
    try:
        old = json.load(open(meta, encoding='utf-8'))
    except Exception:
        old = {}
    if old.get('by') == 'flow' and os.path.isfile(out):
        return out
    if force or old.get('src') != e['sheet'] or old.get('mt') != _mt(e['sheet']) or old.get('w') != W or not os.path.isfile(out):
        say and say('پس‌زمینه‌ی زنده‌ی محلی برای %s…' % e['name'])
        R.living_plate(e['sheet'], out, W=W, H=H, secs=8.0, seed=sum(map(ord, e['label'])), strength=float(C('live_strength') or 1))
        json.dump({'src': e['sheet'], 'mt': _mt(e['sheet']), 'by': 'local', 'w': W, 'at': time.time()}, open(meta, 'w', encoding='utf-8'))
    return out


# ---------------------------------------------------------------- 1.5.10 zones: a quiet living background per shot
def _loop_by(path):
    try:
        return json.load(open(path + '.json', encoding='utf-8')).get('by', '')
    except Exception:
        return ''


def zones_dir(p):
    return os.path.join(dirs(p)['live'], 'zones')


def zone_src(pl, sh):
    """-> (key of the plate the zones belong to, its image). A shot cut from a shared master uses the MASTER's zones (once per place)"""
    if sh.get('bg_from') and sh.get('bg_master') and os.path.isfile(sh['bg_master']):
        return X['PS']._key(str(sh['bg_from'])), sh['bg_master']
    P = X['PS'].paths(pl['p'], sh['key'])
    cands = (sh.get('bg') or '', P['plate']) if sh.get('sep') else (P['plate'],)   # separate: the robot's EMPTY place (= the file its cuts use)
    for c in cands + (os.path.join(pl['p'], '05_photoshop', 'backgrounds', sh['key'] + '.png'),):
        if c and os.path.isfile(c) and not _is_preview(pl['p'], c):
            return sh['key'], c
    return sh['key'], ''


def zone_file(pl, sh):
    try:
        return os.path.join(zones_dir(pl['p']), zone_src(pl, sh)[0] + '.png')
    except Exception:
        return ''


def _zmeta(zp):
    try:
        return json.load(open(zp + '.json', encoding='utf-8'))
    except Exception:
        return {}


def zones_of(pl, sh, force_ai=False, say=None):
    """the master's zones (found once: Gemini, else a colour guess; your brush edit always wins) -> (labels for the master, key, src)"""
    import zones as Z
    mk, src = zone_src(pl, sh)
    if not src:
        return None, mk, ''
    zp = os.path.join(zones_dir(pl['p']), mk + '.png')
    old = _zmeta(zp)
    if not force_ai and os.path.isfile(zp) and (old.get('by') == 'brush' or old.get('src_mt') == _mt(src)):
        return Z.load(zp), mk, src
    say and say('ناحیه‌های متحرک پس‌زمینه‌ی %s (درخت، آب، ابر…)…' % mk.replace('shot_', 'شات '))
    ask = _ask_vision('live_zones_ai')
    lab, how = Z.detect(src, ask, log)
    Z.save(lab, zp)
    json.dump({'src': src, 'src_mt': _mt(src), 'by': how, 'at': time.time(), 'sum': Z.summary(lab)}, open(zp + '.json', 'w', encoding='utf-8'))
    return lab, mk, src


def living_path(p, key):
    return os.path.join(dirs(p)['live'], '%s_bg.mp4' % key)


def living_bg(pl, sh, plate_path, say=None, force=False):
    """the shot's own plate with only its zones moving (8 s, seamless) -> path or '' (no zones = the plate stays still)"""
    if not C('live_zones') or not plate_path or not os.path.isfile(plate_path):
        return ''
    import zones as Z
    p, key = pl['p'], sh['key']
    lab, mk, src = zones_of(pl, sh, say=say)
    if lab is None or not lab.any():
        return ''
    pw, ph = Image.open(plate_path).size
    if mk != key:                                        # cut from the master: its zones cut the same way
        lab = Z.cut(lab, sh.get('bg_crop'), (pw, ph))
    elif lab.shape != (ph, pw):
        lab = np.asarray(Image.fromarray(lab).resize((pw, ph), Image.NEAREST))
    if not lab.any():
        return ''
    W, H = size_of(pl)
    out = living_path(p, key)
    zp = os.path.join(zones_dir(p), mk + '.png')
    sig = [plate_path, _mt(plate_path), _mt(zp), sh.get('bg_crop'), W, H, float(C('live_zone_strength') or 1), 3]
    try:
        old = json.load(open(out + '.json', encoding='utf-8'))
    except Exception:
        old = {}
    if not force and old.get('sig') == sig and os.path.isfile(out):
        return out
    say and say('پس‌زمینه‌ی زنده‌ی %s (آرام)…' % key.replace('shot_', 'شات '))
    Z.animate(plate_path, lab, out, W=W, H=H, secs=8.0, strength=float(C('live_zone_strength') or 1), seed=sum(map(ord, mk)))
    json.dump({'sig': sig, 'by': 'zones', 'zones': Z.summary(lab), 'master': mk, 'at': time.time()}, open(out + '.json', 'w', encoding='utf-8'))
    return out


def _plate_src(pl, sh, loop, plate, say=None):
    """what moves behind the character: a real Flow loop of the place > the shot's own plate with its zones moving > the still plate.
    (zones off: the old local env loop, else the still plate) -> (path, 'loop' | 'zones' | 'background')"""
    if loop and os.path.isfile(loop) and (_loop_by(loop) == 'flow' or not C('live_zones')):
        return loop, 'loop'
    try:
        zl = living_bg(pl, sh, plate, say)
    except Exception as e:
        log('living bg', sh['key'], repr(e)); zl = ''
    return (zl, 'zones') if zl else (plate, 'background')


# ---------------------------------------------------------------- one shot
def _rgb(path, size=None):
    im = Image.open(path).convert('RGB')
    if size and im.size != size:
        im = im.resize(size, Image.LANCZOS)
    return np.asarray(im).copy()


def green_copies(pl, sh):
    """Flow's green variants -> 05_photoshop/green/<key>_green_edit.png / _green_gen.png + transparent _cut.png versions"""
    d = dirs(pl['p'])['green']
    out = {}
    for kind in ('green_edit', 'green_gen'):
        srcp = sh.get(kind)
        if not srcp or not os.path.isfile(srcp):
            continue
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, '%s_%s.png' % (sh['key'], kind))
        cut = os.path.join(d, '%s_%s_cut.png' % (sh['key'], kind))
        if _mt(dst) < _mt(srcp) or not os.path.isfile(cut):
            g = _rgb(srcp)
            Image.fromarray(g).save(dst)
            rgba, a, info = L.chroma_key(g)
            if L.key_ok(info):
                L.save(rgba, cut)
            else:
                log('green key not trusted', sh['key'], kind, info)
        out[kind] = dst
        if os.path.isfile(cut):
            out[kind + '_cut'] = cut
    return out


def sheet_pose(pl, sh, poses=None):
    import sheet_rig
    if poses is None:
        poses = sheet_rig.approved(pl['p'], pl.get('sheet'))
    return sheet_rig.selection(pl['p'], sh['key'], (sh.get('dir') or {}).get('view') or 'front', poses)


def sheet_cast(pl, sh, poses=None):
    import sheet_rig

    if poses is None:
        poses = sheet_rig.approved(pl['p'], pl.get('sheet'))
    return {actor['id']: (actor, sheet_rig.selection(pl['p'], sh['key'], actor['view'], poses, actor['id']))
            for actor in sh.get('actors') or []}


def sheet_current(pl, sh, pose=None, cast=None):
    cast = sheet_cast(pl, sh) if cast is None else cast
    if cast:
        if any(not selected for actor, selected in cast.values()):
            return False
        expected = {key: selected['id'] for key, (actor, selected) in cast.items()}
        try:
            with open(rig_json(pl['p'], sh['key']), encoding='utf-8') as source:
                rig = json.load(source)
            return rig.get('cast_poses') == expected and rig.get('cast_direction') == [actor for actor, _ in cast.values()] and all(
                os.path.isfile(os.path.join(actor_folder(pl['p'], sh['key'], key), 'puppet.json')) for key in expected)
        except (OSError, ValueError):
            return False
    pose = pose or sheet_pose(pl, sh)
    return bool(pose and _current_sheet_rig(pl['p'], sh['key'], pose))


def actor_folder(project, key, actor=''):
    folder = puppet_dir(project, key)
    return os.path.join(folder, 'actors', actor) if actor else folder


def _current_sheet_rig(project, key, pose):
    try:
        with open(rig_json(project, key), encoding='utf-8') as source:
            return json.load(source).get('sheet_pose') == pose['id']
    except (OSError, ValueError):
        return False


def _make_sheet_pose(source, destination, view, character=None, hint='', joints=None):
    import sheet_rig
    PU = _imports()[0]
    character = character or {}
    hint = ' '.join(str(character.get(field) or '') for field in ('species', 'sheet_prompt')).strip() or hint
    ask = _ask_vision() if joints is None else None
    pose = PU.make(source, destination, {'view': view, 'dist': 'FS', 'plain': True},
                   plan=character.get('plan') or None, joints_frame=joints,
                   kit_dir=os.path.join(destination, 'facekit'), ask=ask, hint=hint,
                   log=log, mouth_ask=ask, lock_view=True)
    if len(pose['parts']) < 2 or not any(part['name'] == 'Head' for part in pose['parts']):
        raise ValueError('ریگ این پوز کامل نشد؛ کادر یک پوز تمام‌قد را انتخاب کن.')
    if view != 'back' and not pose['face'].get('on'):
        raise ValueError('کیت چهره روی این پوز قرار نگرفت؛ کادر و جهت سر را بررسی کن.')
    pose['face']['kit'] = 'facekit' if pose['face'].get('on') else None
    sheet_rig.registration(destination, pose)
    sheet_rig._write(sheet_rig.Path(destination) / 'puppet.json', pose)


def approve_sheet(pid, specifications):
    import sheet_rig
    with LOCK:
        pl = plan(pid)

        def build_pose(source, destination, view, character=None):
            _make_sheet_pose(source, destination, view, character, pl.get('protagonist', ''))

        poses = sheet_rig.approve(pl['p'], pl.get('sheet'), specifications, build_pose, pl.get('characters') or ())
        return {'ok': True, 'count': len(poses)}


# ---------------------------------------------------------------- 1.6: the sheet poses without drawing boxes by hand
POSE_VIEWS = ('front', '3q_left', '3q_right', 'profile_left', 'profile_right', 'back')
POSE_PROMPT = (
    'You are looking at a character reference sheet of a cartoon/animated cast. Every figure is a full body turnaround '
    'pose (front, three-quarter, profile, back); there may also be a strip of separate limb pieces (arms, legs, hands) or '
    'extra expression heads - those are NOT poses. Find the FULL BODY figures only. Return ONLY JSON: '
    '{"poses":[{"actor":"<character id from the list>","view":"front|3q_left|3q_right|profile_left|profile_right|back",'
    '"box":[x,y,w,h]}]} where box = the figure bounding box as fractions of the image (0..1, x/y = top-left), the whole '
    'figure with a small margin. One entry per figure. Characters: {cast}')


def _regions(mask):
    """connected regions of a boolean mask (4-neighbour, row runs + union find) -> [(x0, y0, x1, y1, area)].
    Pure numpy/Python: the sheet fallback must work on a machine without OpenCV too."""
    height, width = mask.shape[:2]
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    runs, previous = [], []
    for row in range(height):
        line = mask[row]
        if not line.any():
            previous = []
            continue
        edges = np.flatnonzero(np.diff(np.concatenate(([0], line.view(np.int8), [0]))))
        current = []
        for start, stop in zip(edges[0::2], edges[1::2]):
            index = len(runs)
            runs.append([row, int(start), int(stop), row, int(start), int(stop), int(stop - start)])
            parent[index] = index
            for other in previous:
                if runs[other][1] < stop and start < runs[other][2]:
                    union(index, other)
            current.append(index)
        previous = current
    boxes = {}
    for index, run in enumerate(runs):
        root = find(index)
        box = boxes.get(root)
        if box is None:
            boxes[root] = [run[1], run[0], run[2], run[3] + 1, run[6]]
        else:
            box[0] = min(box[0], run[1]); box[1] = min(box[1], run[0])
            box[2] = max(box[2], run[2]); box[3] = max(box[3], run[3] + 1); box[4] += run[6]
    return [tuple(box) for box in boxes.values()]


def _flat_bg_mask(rgb, tol=26):
    """1.6: a character sheet is often a JPG on a plain white / grey / pastel backdrop, not a chroma screen.
    -> boolean mask of everything that is NOT the backdrop, or None when the backdrop is not flat enough to trust."""
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[0] < 16 or a.shape[1] < 16:
        return None
    step = max(1, int(max(a.shape[0], a.shape[1]) / 900))     # a big 4K sheet: read every n-th pixel
    small = a[::step, ::step].astype(np.int16)
    h, w = small.shape[:2]
    edge = max(2, int(min(h, w) * 0.02))
    border = np.concatenate([small[:edge].reshape(-1, 3), small[-edge:].reshape(-1, 3),
                             small[:, :edge].reshape(-1, 3), small[:, -edge:].reshape(-1, 3)])
    if not len(border):
        return None
    bg = np.median(border, axis=0)
    spread = float(np.median(np.abs(border - bg)))            # a busy border (a drawn scene) is not a backdrop
    if spread > tol:
        return None
    diff = np.abs(small - bg).max(axis=2)
    mask = diff > tol
    if step > 1:                                              # back to the sheet's own size (nearest is enough)
        mask = np.repeat(np.repeat(mask, step, axis=0), step, axis=1)[:a.shape[0], :a.shape[1]]
    return mask


def _pose_boxes_local(image):
    """fallback when no vision model is set: full-body blobs on a transparent / flat-backdrop sheet, left to right"""
    rgba = np.asarray(image.convert('RGBA'))
    alpha = rgba[:, :, 3]
    mask = alpha > 96
    erode = 0
    if float(np.mean(mask)) > 0.98:                       # an opaque sheet: the flat backdrop is the background
        mask = _flat_bg_mask(rgba[:, :, :3])
        if mask is None:
            try:
                _, alpha, _ = L.chroma_key(rgba[:, :, :3])
                mask = alpha > 96
            except Exception:
                return []
        else:
            erode = max(2, int(mask.shape[1] * 0.007))    # a drawn sheet: cut the thin bridges between two figures
        share = float(np.mean(mask))
        if share < 0.02 or share > 0.95:                  # nothing separated: do not invent boxes
            return []
    if erode:
        for _ in range(erode):
            thin = mask.copy()
            thin[1:, :] &= mask[:-1, :]; thin[:-1, :] &= mask[1:, :]
            thin[:, 1:] &= mask[:, :-1]; thin[:, :-1] &= mask[:, 1:]
            mask = thin
    height, width = mask.shape[:2]
    boxes = []
    for left, top, right, bottom, area in _regions(mask):
        box_w, box_h = right - left, bottom - top
        if box_h < height * 0.22 or box_w < width * 0.03 or area < height * width * 0.004:
            continue
        if left <= 0 or top <= 0 or right >= width or bottom >= height:
            continue                                      # the figure runs off the sheet: it cannot be cut out whole
        if box_h < box_w * 1.15:                          # a head or a limb strip is wider than tall
            continue
        boxes.append((left, top, box_w, box_h))
    pad = 0.015
    spans = []
    for left, top, box_w, box_h in boxes:
        spans.append([max(0.0, left / width - pad), max(0.0, top / height - pad),
                      min(1.0, (left + box_w) / width + pad), min(1.0, (top + box_h) / height + pad)])
    for index, first in enumerate(spans):                 # two figures standing close IN THE SAME ROW: the margin stops halfway
        for second in spans[index + 1:]:
            if first[3] <= second[1] or second[3] <= first[1]:   # another row: their x overlap means nothing
                continue
            if first[2] > second[0] and first[0] < second[2]:
                middle = (first[2] + second[0]) / 2.0
                if middle > first[0] + 0.004 and middle < second[2] - 0.004:
                    first[2], second[0] = middle, middle
    return [[round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)]
            for x0, y0, x1, y1 in spans if x1 - x0 > 0.035 and y1 - y0 > 0.01]


def _row_views(boxes):
    """1.6: a sheet is drawn in rows, one row per character; inside a row the views come in the order the sheet prompt
    asks for (front, both 3/4, both profiles, back). -> [(view, box)] ; a row of another length keeps '' (unknown)."""
    rows = []
    for box in sorted(boxes, key=lambda b: (b[1], b[0])):
        centre = box[1] + box[3] * 0.5
        for row in rows:
            if abs(row['c'] - centre) < max(box[3], row['h']) * 0.45:
                row['boxes'].append(box)
                row['c'] = (row['c'] + centre) / 2.0
                row['h'] = max(row['h'], box[3])
                break
        else:
            rows.append({'c': centre, 'h': box[3], 'boxes': [box]})
    out = []
    for row in rows:
        line = sorted(row['boxes'], key=lambda b: b[0])
        views = (POSE_VIEWS if len(line) >= 6 else ('front', '3q_left', '3q_right', 'profile_left', 'back') if len(line) == 5
                 else POSE_VIEWS[:len(line)] if len(line) >= 2 else ())
        for index, box in enumerate(line):
            out.append((views[index] if index < len(views) else '', box))
    seen, unique = set(), []                              # one pose per view: the top row wins (the local path knows no actors)
    for view, box in out:
        if view and view not in seen:
            seen.add(view)
            unique.append((view, box))
    return unique


def _clean_boxes(raw, cast):
    """AI / local boxes -> [{actor, view, box}] that really sit inside the sheet and do not overlap each other"""
    out = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        try:
            x, y, w, h = (float(v) for v in item.get('box') or [])
        except (TypeError, ValueError):
            continue
        if not all(np.isfinite(v) for v in (x, y, w, h)) or w < 0.03 or h < 0.10:
            continue
        if x < -0.01 or y < -0.01 or x + w > 1.01 or y + h > 1.01:
            continue                                      # a box that runs off the sheet is a bad detection
        x, y = max(0.0, min(0.97, x)), max(0.0, min(0.97, y))
        w, h = min(w, 1.0 - x), min(h, 1.0 - y)
        if h < w * 1.1:                                   # a pose is taller than wide
            continue
        if any(abs(x - row['box'][0]) < 0.02 and abs(y - row['box'][1]) < 0.02 for row in out):
            continue                                      # the same figure twice
        actor = str(item.get('actor') or '')
        actor = actor if actor in cast else (next(iter(cast)) if cast else '')
        view = str(item.get('view') or '')
        out.append({'actor': actor, 'view': view if view in POSE_VIEWS else '',
                    'box': [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]})
    return out


def auto_poses(pid, say=None):
    """1.6: read the poses straight off the character sheet (vision first, local blobs after) so the automatic mode
    can rig without a human drawing boxes. Returns how many poses were approved."""
    pl = plan(pid)
    sheet = pl.get('sheet')
    if not sheet or not os.path.isfile(sheet):
        return 0
    cast = {row['id']: row for row in pl.get('characters') or []} or {'lead': {}}
    say and say('پیدا کردن پوزهای کاراکترشیت…')
    raw = []
    ask = _ask_vision('live_auto_poses')
    if ask is not None:
        try:
            import base64, io
            with Image.open(sheet) as source:
                image = ImageOps.exif_transpose(source).convert('RGBA')
            scale = min(1.0, 1024.0 / max(image.size))
            small = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.Resampling.LANCZOS)
            plate = Image.new('RGB', small.size, (255, 255, 255)); plate.paste(small, (0, 0), small)
            buffer = io.BytesIO(); plate.save(buffer, 'PNG')
            answer = ask(POSE_PROMPT.format(cast=', '.join(f"{key} ({row.get('name') or key})" for key, row in cast.items())),
                         base64.b64encode(buffer.getvalue()).decode())
            raw = (answer or {}).get('poses') if isinstance(answer, dict) else []
        except Exception as e:
            log('auto poses: vision', repr(e))
            raw = []
    boxes = _clean_boxes(raw, cast)
    if len(boxes) < 2:
        try:
            with Image.open(sheet) as source:
                local = _pose_boxes_local(ImageOps.exif_transpose(source))
        except Exception as e:
            log('auto poses: local', repr(e))
            local = []
        seen = {tuple(row['box']) for row in boxes}
        for view, box in _row_views(local):
            if tuple(box) in seen:
                continue
            boxes.append({'actor': next(iter(cast)), 'view': view, 'box': box})
    import sheet_rig
    existing = sheet_rig.approved(pl['p'], sheet)
    have = {(pose.get('actor', 'lead'), pose['view']) for pose in existing}
    fresh = [row for row in boxes if row['view'] and (row['actor'], row['view']) not in have]
    if not fresh:
        log('auto poses: every needed view is already approved')
        return 0
    def corners(box):                                     # our boxes are [x, y, w, h]; sheet_rig wants [x0, y0, x1, y1]
        return [box[0], box[1], round(box[0] + box[2], 4), round(box[1] + box[3], 4)]

    specifications = [{'actor': pose.get('actor', 'lead'), 'view': pose['view'], 'box': corners(pose['box']), 'name': pose.get('name') or ''}
                      for pose in existing]
    specifications += [{'actor': row['actor'], 'view': row['view'], 'box': corners(row['box']), 'name': 'auto'} for row in fresh]
    try:
        result = approve_sheet(pid, specifications)
    except Exception as e:
        log('auto poses: approve', repr(e))
        return 0
    return len(fresh) if (result or {}).get('ok') else 0


def calibrate_sheet(pid, body, job):
    import math
    import sheet_rig
    from core.cast_direction import LEAD

    key, actor_id = str(body.get('key') or ''), str(body.get('actor') or '')
    with LOCK:
        project, shot = _shot_of(pid, key)
        cast = sheet_cast(project, shot)
        if actor_id not in (set(cast) or {''}) or not sheet_current(project, shot, cast=cast):
            raise ValueError('ریگ فعلی شات آماده نیست.')
        pose = cast[actor_id][1] if actor_id else sheet_pose(project, shot)
        current = sheet_rig._read(sheet_rig.root(project['p']) / pose['id'] / 'puppet.json')
        if pose['id'] != body.get('pose') or not isinstance(body.get('joints'), dict) or not current:
            raise ValueError('پوز انتخاب‌شده تغییر کرده؛ دوباره پنجرهٔ انیمیشن را باز کن.')
        raw = body['joints']
        offset, size = current['offset'], current['size']
        joints = {}
        for name, old in current['joints'].items():
            value = raw.get(name, [old[index] + offset[index] for index in range(2)])
            if not isinstance(value, (list, tuple)) or len(value) != 2 or not all(
                    isinstance(point, (int, float)) and math.isfinite(point) and
                    offset[index] <= point <= offset[index] + size[index] for index, point in enumerate(value)):
                raise ValueError('مفصل خارج از کادر پوز است: ' + name)
            joints[name] = [round(point, 1) for point in value]
        character = next((item for item in project.get('characters', []) if item['id'] == actor_id), {})
        character = {**character, 'plan': current['plan']}

        def rebuild(source, destination, view):
            _make_sheet_pose(source, destination, view, character, project.get('protagonist', ''), joints)

        job['msg'] = 'برش دوبارهٔ قطعه‌ها از تصویر اصلی و بررسی هم‌ترازی…'
        revised = sheet_rig.revise(project['p'], project.get('sheet'), pose, joints, rebuild)
        sheet_rig.set_selection(project['p'], key, revised['id'], actor_id or LEAD)
    return build(pid, [key], force=True, job=job)


def choose_sheet_pose(pid, key, token, actor=''):
    import sheet_rig
    from core.cast_direction import LEAD
    with LOCK:
        pl, sh = _shot_of(pid, key)
        cast = sheet_cast(pl, sh)
        if cast and actor not in cast:
            return {'ok': False, 'err': 'actor', 'msg': 'شخصیت این شات را انتخاب کن.'}
        view = cast[actor][0]['view'] if actor in cast else (sh.get('dir') or {}).get('view') or 'front'
        actor = actor or LEAD
        if not any(item['id'] == token and item['view'] == view and item.get('actor', LEAD) == actor
                   for item in sheet_rig.approved(pl['p'], pl.get('sheet'))):
            return {'ok': False, 'err': 'pose', 'msg': 'برای همین زاویه یک پوز تأییدشده انتخاب کن.'}
        sheet_rig.set_selection(pl['p'], key, token, actor)
    return {'ok': True}


def build_issue(shot, pose=None, cast=None):
    if not shot['src']:
        return 'تصویر شات آماده نیست؛ در استوری‌بورد بساز یا وارد کن.'
    if shot.get('sheet_rig'):
        if not shot.get('sep'):
            return 'شات به پس‌زمینهٔ خالی نیاز دارد؛ نسخهٔ جدا را در استوری‌بورد آماده کن.'
        if cast:
            missing = [f"{actor['id']} ({actor['view']})" for actor, selected in cast.values() if not selected]
            if missing:
                return 'از کاراکترشیت برای این شخصیت‌ها پوز تأیید کن: ' + '، '.join(missing)
        elif not pose:
            return 'برای زاویهٔ این شات از کاراکترشیت پوز تأیید کن.'
    if shot.get('look_required') and scene_required(shot) and not os.path.isfile(shot.get('look') or ''):
        return 'رفرنس ترکیبی با شخصیت در استوری‌بورد آماده نیست.'
    return ''


def build_shot(pl, sh, env_loops, force=False, say=None):
    """-> {'ok', 'key', 'how', 'face', 'plate', 'rig', 'why'}"""
    PS = X['PS']
    p, key = pl['p'], sh['key']
    r = {'ok': False, 'key': key, 'how': '', 'face': False, 'plate': '', 'rig': '', 'why': ''}
    pose, cast = None, {}
    if sh['src'] and sh.get('sheet_rig'):
        cast = sheet_cast(pl, sh)
        if not cast:
            pose = sheet_pose(pl, sh)
    r['why'] = build_issue(sh, pose, cast)
    if r['why']:
        return r
    if not sh['char']:
        return {**r, 'ok': True, 'how': 'background', 'plate': sh['src']}
    g = green_copies(pl, sh) if not pose and not cast else {}
    P = PS.paths(p, key)
    rj = rig_json(p, key)
    loop = env_loops.get(sh['env'], '') if sh['env'] else ''
    sep = bool(sh.get('sep') and (pose or cast or g.get('green_gen')) and (sh.get('bg') or sh['src']))
    if sh.get('look_required') and not sep:
        r['why'] = 'عکس تمیز یا کروما و پوز اصلی شات آماده نیست'
        return r
    ju = joints_user_p(p, key)
    if sep:                                             # the background file decides; our own composed preview never re-triggers a build
        src_sig = ['sep'] if sh.get('bg') or _is_preview(p, sh['src']) else ['sep', sh['src'], _mt(sh['src'])]
    else:
        src_sig = [sh['src'], _mt(sh['src'])]
    zf = zone_file(pl, sh)
    sig = json.dumps([src_sig, g, {k: _mt(v) for k, v in g.items()}, loop, _mt(loop), sh['char'], L.ml_ready() and C('live_ml'), 4,
                      sep, sh.get('bg'), _mt(sh.get('bg')), sh.get('dir'), _mt(ju), bool(C('live_puppet')),
                      bool(C('live_zones')), _zmeta(zf).get('at') if _zmeta(zf).get('manual') else 0, C('live_zone_strength'), sh.get('bg_crop'),
                      (pose or {}).get('id'), [(actor, selected['id']) for actor, selected in cast.values()]])
    try:
        old = json.load(open(rj, encoding='utf-8'))
    except Exception:
        old = {}
    if not force and old.get('sig') == sig and os.path.isfile(P['subject']) and (
            not sh.get('sheet_rig') or sheet_current(pl, sh, pose, cast)):
        return {**r, 'ok': True, 'how': old.get('how', ''), 'face': bool(old.get('face')), 'plate': old.get('plate', ''), 'rig': rj, 'cached': True}
    say and say('لایه‌های %s…' % key.replace('shot_', 'شات '))
    if sep:
        return _build_sep(pl, sh, g, P, rj, loop, sig, r, say, pose=pose, cast=cast)
    shot = _rgb(sh['src'])
    H, W = shot.shape[:2]
    rgba, how = None, ''
    if g.get('green_edit'):
        ge = _rgb(g['green_edit'], (W, H))
        k_rgba, a, info = L.chroma_key(ge)
        if L.key_ok(info) and L.alpha_ok(a) and L.aligned(shot, k_rgba):
            sub = k_rgba.copy()
            solid = a >= 250
            sub[solid, :3] = shot[solid]                 # inside: the real shot's pixels; edges: the despilled key
            rgba, how = sub, 'green'
    ml = L.ml_alpha(shot) if C('live_ml') and L.ml_ready() else None
    if ml is not None and L.alpha_ok(ml):
        if rgba is not None:
            rgba[..., 3] = L.combine_alpha(rgba[..., 3], ml)
            how = 'green+ml'
        else:
            rgba, how = np.dstack([shot, ml]).astype(np.uint8), 'ml'
    if rgba is None and os.path.isfile(P['subject']) and _mt(P['subject']) >= _mt(sh['src']):
        rgba, how = np.asarray(Image.open(P['subject']).convert('RGBA').resize((W, H))).copy(), 'photoshop'
    if rgba is None:
        r['why'] = 'سوژه جدا نشد (نسخه‌ی سبز Flow نیست / مدل جداکننده نصب نیست)'
        return r
    # plate: env sheet (a different crop per shot) -> repaired shot
    sheet = next((e['sheet'] for e in pl['envs'] if e['label'] == sh['env'] and e.get('sheet') and os.path.isfile(e['sheet'])), '')
    if sheet:
        cp = crop_for(sh['i'])
        im, _, ox, oy = R.cover(Image.open(sheet).convert('RGB'), W, H, cp['zoom'], cp['fx'], cp['fy'])
        plate = np.asarray(im.crop((-ox, -oy, -ox + W, -oy + H))).copy()
        rgba = L.tone_match(rgba, plate, shot)
        pfrom = 'env'
    else:
        plate = L.clean_plate(shot, rgba[..., 3])
        pfrom = 'repair'
    os.makedirs(os.path.dirname(P['subject']), exist_ok=True)
    L.save(rgba, P['subject'])
    L.save(plate, P['plate'])
    face_dir = ''
    if sh['char'] and C('live_rig'):
        f = L.find_face(rgba)
        if f and f.get('score', 0) >= 1.6 and len(f.get('eyes') or []) >= 1:
            face_dir = os.path.dirname(rj)
            L.face_layers(rgba, f, face_dir)
    if not face_dir and os.path.isdir(os.path.dirname(rj)):
        for fp in glob.glob(os.path.join(os.path.dirname(rj), '*.png')) + [os.path.join(os.path.dirname(rj), 'face.json')]:
            try:
                os.remove(fp)
            except OSError:
                pass
    plate_src, pf2 = _plate_src(pl, sh, loop, P['plate'], say)
    shot_info = {'key': key, 'env': sh['env'], 'breathe': bool(sh['char']), 'crop': crop_for(sh['i']) if plate_src == loop else {'zoom': 1.0, 'fx': .5, 'fy': .5}}
    rgj = R.build(os.path.dirname(rj), P['subject'], plate_src, face_dir or None, shot_info)
    pp = build_puppet(pl, sh, P['subject'], say) if sh['char'] else None
    try:
        face_previews(p, key, pp, P['plate'])
    except Exception as e:
        log('previews', key, repr(e))
    rgj.update(sig=sig, how=how, plate_from=(pf2 if pf2 != 'background' else pfrom), plate=plate_src, at=time.time(), puppet=_pup_info(pp))
    json.dump(rgj, open(rj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return {**r, 'ok': True, 'how': how, 'face': bool(face_dir) or bool(pp and pp['face'].get('on')), 'plate': rgj['plate_from'], 'rig': rj,
            'puppet': bool(pp)}


# ---------------------------------------------------------------- 1.5: separate character + background, the puppet
def joints_user_p(p, key):
    return os.path.join(dirs(p)['rig'], key, 'joints_user.json')


def puppet_dir(p, key):
    return os.path.join(dirs(p)['rig'], key, 'puppet')


def kit_dir(p):
    return os.path.join(p, '05_photoshop', 'facekit')


def _imports():
    import puppet as PU
    import facekit as FK
    import bodyplan as BP
    if X.get('data_home') and not getattr(PU, '_mp_set', False):   # 1.5.1: «my motions» live with your data (every video, every character)
        try:
            mp = os.path.join(X['data_home'](), 'motions.json')
            old = PU.MOTIONS_P
            if not os.path.isfile(mp) and old and os.path.isfile(old):
                import shutil
                os.makedirs(os.path.dirname(mp), exist_ok=True)
                shutil.copy(old, mp)
            PU.MOTIONS_P = mp
            PU._mp_set = True
        except Exception as e:
            log('motions path', repr(e))
    return PU, FK, BP


def mouth_user_p(p, key):
    return os.path.join(dirs(p)['rig'], key, 'mouth_user.json')


def _mu(p, key):
    try:
        return json.load(open(mouth_user_p(p, key), encoding='utf-8'))
    except Exception:
        return None


def _ask_vision(flag='live_ai_joints'):
    """Gemini with one picture -> dict (for the joints / 1.5.10 the moving zones). None when no AI is configured"""
    A = X.get('AI')
    if A is None or not C(flag):
        return None
    try:
        if hasattr(A, 'has_ai') and not A.has_ai():
            return None
    except Exception:
        return None

    def ask(prompt, b64):
        return A.ask(prompt, True, 0.2, 'quality', images=[('image/png', b64)], task='image_qc')
    return ask


def _kit_style(pl, subject_png):
    """the face kit's colours / line widths: from the character sheet (the reference), else from this shot"""
    PU, FK, BP = _imports()
    for src in (pl.get('sheet'), subject_png):
        if src and os.path.isfile(src):
            try:
                st = FK.style_from(np.asarray(Image.open(src).convert('RGBA')))
                if st != FK.DEF_STYLE:
                    return st
            except Exception as e:
                log('kit style', repr(e))
    return None


def build_puppet(pl, sh, subject_png, say=None, ai=None, force_ai=False):
    """the subject (frame space) -> 05_photoshop/rig/<key>/puppet/ (parts, puppet.json). Your edited joints are always used."""
    if not C('live_puppet'):
        return None
    PU, FK, BP = _imports()
    p, key = pl['p'], sh['key']
    out = puppet_dir(p, key)
    ju = joints_user_p(p, key)
    joints, plan_ = None, None
    if os.path.isfile(ju):
        try:
            u = json.load(open(ju, encoding='utf-8'))
            joints, plan_ = u.get('joints'), u.get('plan')
        except Exception:
            joints = None
    ask = None
    if not joints:
        old = PU.load(out)
        if old and old.get('how') == 'ai' and not force_ai and old.get('src_mt') == _mt(subject_png) and (not plan_ or plan_ == old.get('plan')):
            joints, plan_ = old['joints'], old['plan']          # the AI already looked at this exact picture
        else:
            ask = ai if ai is not None else _ask_vision()
    say and say('مفصل‌ها و قطعه‌های %s…' % key.replace('shot_', 'شات '))
    d = dict(sh.get('dir') or {})
    prev = (PU.load(out) or {}).get('mouth')               # 1.5.1: the AI's mouth answer for this exact picture is reused
    mask = ai if ai is not None else _ask_vision()
    try:
        user = os.path.isfile(ju) and bool(joints)
        pp = PU.make(subject_png, out, d, plan=plan_, joints=None if user else joints, joints_frame=joints if user else None, kit_dir=kit_dir(p),
                     kit_style=_kit_style(pl, subject_png), ask=ask, hint=(sh.get('hint') or '') + ' ' + (pl.get('protagonist') or ''), log=log,
                     face_mode=_face_mode(p, key), mouth_ask=mask, mouth_user=_mu(p, key), mouth_prev=prev)
    except Exception as e:
        log('puppet failed', key, repr(e))
        if force_ai:
            raise
        return None
    if user:
        pp['how'] = 'user'
    pp['src_mt'] = _mt(subject_png)
    json.dump(pp, open(os.path.join(out, 'puppet.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return pp


def _face_mode(p, key):
    try:
        return json.load(open(joints_user_p(p, key), encoding='utf-8')).get('face_mode') or 'auto'
    except Exception:
        return 'auto'


def _pup_info(pp):
    if not pp:
        return None
    m = pp.get('mouth') or {}
    return {'plan': pp['plan'], 'how': pp['how'], 'parts': len(pp['parts']), 'face': bool(pp['face'].get('on')), 'view': pp.get('view'),
            'mouth': {'type': m.get('type'), 'mode': m.get('mode'), 'ok': bool(m.get('ok')), 'why_fa': (m.get('why_fa') or [])[:4],
                      'suggest': bool(m.get('suggest'))}}


def _mouth_ui(p, key, pp):
    """1.5.1: the mouth block of the puppet window: what was made / why not, the points (subject picture space), your manual rig"""
    import mouthrig as MR
    PU = _imports()[0]
    m = pp.get('mouth') or {}
    ox, oy = pp.get('offset') or [0, 0]
    lm = m.get('lm') or (m.get('suggest') or {}).get('lm') or {}
    pts = PU.mouth_shift({'lm': {k: v for k, v in lm.items() if k in PU.LM_PTS + ('o_lips',)}}, ox, oy)['lm'] if lm else {}
    mu = _mu(p, key) or {}
    vk = MR.view_kind(pp.get('view') or 'front')
    return {'type': m.get('type'), 'mode': m.get('mode') or 'off', 'ok': bool(m.get('ok')), 'why_fa': m.get('why_fa') or [],
            'suggest': bool(m.get('suggest')) and not m.get('ok'), 'from': 'found' if m.get('lm') else ('suggest' if lm else ''),
            'how': m.get('how') or '', 'judge': (m.get('judge') or {}).get('issues') if m.get('judge') else None,
            'teeth': m.get('teeth'), 'inside': m.get('inside') or 'drawn', 'pieces': m.get('pieces') or [], 'vk': vk,
            'pts': pts, 'user': mu, 'has_inside_pic': os.path.isfile(os.path.join(dirs(p)['rig'], key, 'mouth_inside.png')),
            'types': [[t, MR.TYPE_FA[t]] for t in MR.TYPES], 'teeth_list': [[t, MR.TEETH_FA[t]] for t in MR.TEETH]}


def _place_char(char_rgba, d, W, H):
    """the keyed character (its own frame) -> a W x H transparent layer, placed by the direction (distance, side)"""
    try:
        import direction as D
    except ImportError:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
        import direction as D
    im = Image.fromarray(char_rgba)
    bb = im.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()
    can = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if not bb:
        return np.asarray(can).copy()
    d = dict(d or {})
    if not d.get('dist'):
        x0, y0, x1, y1 = bb
        d['dist'] = 'FS' if (y1 - y0) > im.height * 0.7 and y1 < im.height - 4 else 'MS'
    sc, x, y = D.place(d, bb, (W, H))
    c2 = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
    can.paste(c2, (int(round(x)), int(round(y))), c2)
    return np.asarray(can).copy()


PREV_MARK = '.trilomo_preview.json'


def _write_preview(p, key, img):
    """the composed picture -> 05_photoshop/preview/<key>.png, and 04_storyboard/shots/<key>.png for the edit / Photoshop pages
    (a picture you put there yourself is never overwritten)"""
    d = os.path.join(p, '05_photoshop', 'preview')
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, key + '.png')
    img.save(out)
    sd = os.path.join(p, '04_storyboard', 'shots')
    mk = os.path.join(sd, PREV_MARK)
    try:
        mark = json.load(open(mk, encoding='utf-8'))
    except Exception:
        mark = {}
    dst = os.path.join(sd, key + '.png')
    mine = key in mark and abs(_mt(dst) - mark[key]) < 2
    if not os.path.isfile(dst) or mine:
        os.makedirs(sd, exist_ok=True)
        img.save(dst)
        mark[key] = _mt(dst)
        json.dump(mark, open(mk, 'w', encoding='utf-8'))
    return out


def prev_paths(p, key):
    """1.5.4: full = background + character + face kit (the shot as it will look before any motion), face = a close-up of the face kit
    on the character's head"""
    d = os.path.join(p, '05_photoshop', 'preview')
    return {'full': os.path.join(d, key + '_full.png'), 'face': os.path.join(d, key + '_face.png')}


def face_previews(p, key, pp, plate_png, write_shot=False):
    """1.5.4: the layers stacked once, still (rest pose, the shot's emotion on the face kit) -> preview/<key>_full.png + _face.png.
    write_shot: the full picture also becomes the storyboard picture of the shot (never one you put there yourself)"""
    if not pp or not plate_png or not os.path.isfile(plate_png):
        return {}
    PU = _imports()[0]
    pp = PU.load(puppet_dir(p, key)) or pp
    if not pp.get('dir_path'):
        return {}
    plate = Image.open(plate_png).convert('RGB')
    W, H = plate.size
    A = PU.auto_anim(pp, pp.get('dir') or {}, 2.0)
    pose = dict(PU.sample(A, 0.0))                       # t=0 = the shot's own expression (eyes open, mouth at rest)
    pose.setdefault('gaze', [0, 0])
    img = PU.render_still(pp, pose, (W, H), plate).convert('RGB')
    out = prev_paths(p, key)
    os.makedirs(os.path.dirname(out['full']), exist_ok=True)
    img.save(out['full'])
    if write_shot:
        _write_preview(p, key, img)
    fc = pp.get('face') or {}
    S = [v for v in (fc.get('slots') or {}).values() if isinstance(v, dict)]
    if fc.get('on') and S:
        try:
            F = PU.placement(pp, (W, H))
            host = fc.get('host') or 'Head'
            Wd = PU.world(pp, pose)
            M = F @ Wd[host] if host in Wd else F
            pts = [M @ np.array([float(v['cx']), float(v['cy']), 1.0]) for v in S]
            k = float(np.hypot(M[0][0], M[1][0])) or 1.0
            hmax = max(float(v.get('h') or 20) for v in S) * k
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
            half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2.0 + 2.2 * hmax
            box = (int(max(0, cx - half)), int(max(0, cy - half)), int(min(W, cx + half)), int(min(H, cy + half)))
            if box[2] - box[0] > 8 and box[3] - box[1] > 8:
                fimg = img.crop(box)
                sc = 512.0 / max(fimg.size)
                fimg.resize((max(1, int(fimg.width * sc)), max(1, int(fimg.height * sc))), Image.LANCZOS).save(out['face'])
        except Exception as e:
            log('face preview', key, repr(e))
    elif os.path.isfile(out['face']):
        try:
            os.remove(out['face'])
        except OSError:
            pass
    return {k: v for k, v in out.items() if os.path.isfile(v)}


def _is_preview(p, path):
    """True when this storyboard picture is our own composed preview (then the plate must come from the background, not from it)"""
    try:
        mark = json.load(open(os.path.join(p, '04_storyboard', 'shots', PREV_MARK), encoding='utf-8'))
    except Exception:
        return False
    if os.path.normcase(os.path.abspath(os.path.dirname(path or ''))) != os.path.normcase(os.path.abspath(os.path.join(p, '04_storyboard', 'shots'))):
        return False
    k = os.path.splitext(os.path.basename(path or ''))[0]
    return k in mark and abs(_mt(path) - mark[k]) < 2


def _actor_depth(actor):
    return next((point['depth'] for point in actor.get('blocking') or [] if 'depth' in point and point['at'] == 0), .5)


def _build_sep(pl, sh, g, P, rj, loop, sig, r, say=None, pose=None, cast=None):
    """1.5: the background is EMPTY (made alone) and the character was made alone on a screen:
    character = chroma key (+ the cut-out model) of its own picture, placed by the direction; plate = the empty background as it is"""
    p, key = pl['p'], sh['key']
    bgp = sh.get('bg') if sh.get('bg') and os.path.isfile(sh['bg']) else sh['src']
    if _is_preview(p, bgp):                             # never our own composed picture as the plate (the character would be there twice)
        old_bg = os.path.join(p, '05_photoshop', 'backgrounds', key + '.png')
        if not os.path.isfile(old_bg):
            r['why'] = 'پس‌زمینه‌ی خالی این شات پیدا نشد'
            return r
        bgp = old_bg
    plate = _rgb(bgp)
    H, W = plate.shape[:2]
    pp = None
    if cast:
        import sheet_rig
        PU = _imports()[0]
        actors = Image.new('RGBA', (W, H))
        for actor, selected in sorted(cast.values(), key=lambda entry: _actor_depth(entry[0])):
            folder = actor_folder(p, key, actor['id'])
            puppet = sheet_rig.place(p, selected, folder, actor, (W, H), key)
            face = PU.base_face(puppet, puppet['dir'])
            still = PU.render_still(puppet, {'face:' + name: value for name, value in face.items()}, (W, H))
            still.save(os.path.join(folder, 'shot-subject.png'))
            actors.alpha_composite(still)
            pp = pp or puppet
        sub = np.array(actors)
        k_rgba = sub
        how = 'sheet'
    elif pose:
        import sheet_rig
        PU = _imports()[0]
        pp = sheet_rig.place(p, pose, puppet_dir(p, key), sh.get('dir') or {}, (W, H), key)
        k_rgba = np.asarray(Image.open(os.path.join(pp['dir_path'], 'char.png')).convert('RGBA'))
        face = PU.base_face(pp, pp['dir'])
        sub = np.asarray(PU.render_still(pp, {'face:' + name: value for name, value in face.items()}, (W, H))).copy()
        how = 'sheet'
    else:
        gsrc = _rgb(g['green_gen'])
        k_rgba, a, info = L.chroma_key(gsrc)
        how = 'char-key'
        ml = L.ml_alpha(gsrc) if C('live_ml') and L.ml_ready() else None
        if ml is not None and L.alpha_ok(ml):
            if L.key_ok(info) and L.alpha_ok(a):
                k_rgba[..., 3] = L.combine_alpha(a, ml); how = 'char-key+ml'
            else:
                k_rgba = np.dstack([gsrc, ml]).astype(np.uint8); how = 'char-ml'
        elif not (L.key_ok(info) and L.alpha_ok(a)):
            log('separate character: key not trusted', key, info)
            if not L.alpha_ok(a):
                r['why'] = 'پرده‌ی پشت شخصیت یکدست نبود و مدل جداکننده هم نصب نیست'
                return r
        sub = _place_char(k_rgba, sh.get('dir'), W, H)
        sub = L.tone_match(sub, plate, plate) if hasattr(L, 'tone_match') else sub
    cd = os.path.join(p, '05_photoshop', 'characters'); bd = os.path.join(p, '05_photoshop', 'backgrounds')
    os.makedirs(cd, exist_ok=True); os.makedirs(bd, exist_ok=True)
    L.save(k_rgba, os.path.join(cd, key + '.png'))
    L.save(plate, os.path.join(bd, key + '.png'))
    os.makedirs(os.path.dirname(P['subject']), exist_ok=True)
    L.save(sub, P['subject'])
    L.save(plate, P['plate'])
    comp = Image.fromarray(plate).convert('RGBA')
    comp.alpha_composite(Image.fromarray(sub))
    _write_preview(p, key, comp.convert('RGB'))
    plate_src, pf2 = _plate_src(pl, sh, loop, P['plate'], say)
    shot_info = {'key': key, 'env': sh['env'], 'breathe': True, 'crop': crop_for(sh['i']) if plate_src == loop else {'zoom': 1.0, 'fx': .5, 'fy': .5}}
    face_dir = ''
    if C('live_rig') and not C('live_puppet'):
        f = L.find_face(sub)
        if f and f.get('score', 0) >= 1.6 and len(f.get('eyes') or []) >= 1:
            face_dir = os.path.dirname(rj)
            L.face_layers(sub, f, face_dir)
    rgj = R.build(os.path.dirname(rj), P['subject'], plate_src, face_dir or None, shot_info)
    if not pose and not cast:
        pp = build_puppet(pl, sh, P['subject'], say)
    try:                                                 # 1.5.4: one still of all the layers stacked (+ the face kit) before animating
        if not cast:
            face_previews(p, key, pp, P['plate'], write_shot=True)
    except Exception as e:
        log('previews', key, repr(e))
    rgj.update(sig=sig, how=how, plate_from=pf2, plate=plate_src, at=time.time(), puppet=_pup_info(pp),
               separate=True, sheet_pose=(pose or {}).get('id'),
               cast_poses={actor_id: selected['id'] for actor_id, (_, selected) in (cast or {}).items()},
               cast_direction=[actor for actor, _ in (cast or {}).values()])
    json.dump(rgj, open(rj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return {**r, 'ok': True, 'how': how, 'face': bool(pp and pp['face'].get('on')) or bool(face_dir), 'plate': rgj['plate_from'], 'rig': rj,
            'puppet': bool(pp)}


# ---------------------------------------------------------------- waiting for the robot's extras (auto pipeline)
def extras_pending(pid):
    """green variants / loops of this project the image robot has not finished yet (0 = nothing to wait for)"""
    try:
        sid = X['CUT'].ctx_of(pid)['sid']
        st = X['http_json']('http://127.0.0.1:%d/api/flow/state' % X['mv_port'](), timeout=4) or {}
    except Exception:
        return 0
    job = st.get('job') or {}
    if sid is None or str(job.get('source_id')) != str(sid) or not st.get('running'):
        return 0
    kinds = (('loop',) if C('live_flow_loops') else ()) + (() if C('live_puppet') else ('green',))
    return sum(1 for it in job.get('items') or [] if (it.get('kind') in kinds or it.get('name') == 'shot_look')
               and it.get('status') in ('queued', 'typing', 'waiting', 'running', 'review'))


def wait_extras(pid, say=None, stop=None, limit=900):
    t0 = time.time()
    while time.time() - t0 < limit:
        n = extras_pending(pid)
        if not n or (stop and stop()):
            return n
        say and say('منتظر روبات: %d نسخه‌ی سبز / پس‌زمینه‌ی زنده مانده (حداکثر %d دقیقه)…' % (n, limit // 60))
        time.sleep(5)
    return extras_pending(pid)


# ---------------------------------------------------------------- the local cut-out model (optional, one-time install)
def ensure_ml(say=None):
    """rembg (+ onnxruntime) once; a failed try is not repeated for 3 days (offline / no VPN must never block the pipeline)"""
    if L.ml_ready() or not C('live_ml'):
        return L.ml_ready()
    t = float((X['cfg']() or {}).get('live_ml_tried') or 0)
    if time.time() - t < 3 * 86400:
        return False
    X['save_cfg']({'live_ml_tried': time.time()})
    import subprocess, sys, importlib
    for spec in ('rembg[cpu]', 'rembg'):              # CPU build: works on every PC (the GPU build needs a matching CUDA)
        say and say('نصب یک‌باره‌ی مدل جداکننده‌ی سوژه (%s)…' % spec)
        try:
            r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', spec], capture_output=True, timeout=900,
                               creationflags=0x08000000 if os.name == 'nt' else 0)
        except Exception as e:
            log('rembg install', repr(e))
            continue
        importlib.invalidate_caches()
        if r.returncode == 0 and L.ml_ready():
            return True
    return False


# ---------------------------------------------------------------- the whole project
def build(pid, keys=None, force=False, job=None):
    job = job if job is not None else {}

    def say(m, pct=None):
        job['msg'] = m
        if pct is not None:
            job['pct'] = int(pct)
    with LOCK:
        pl = plan(pid)
        todo = [shot for shot in pl['shots'] if not keys or shot['key'] in keys]
        if not todo:
            say('برای ساخت لایه‌ها شاتی پیدا نشد.', 100)
            return {'ok': False, 'shots': [], 'loops': {}}
        # 1.6: automatic mode - the sheet poses are read off the character sheet instead of waiting for drawn boxes
        if C('live_auto_poses') and C('live_puppet') and pl.get('sheet') and any(shot['char'] and shot['src'] for shot in todo):
            needed = [shot for shot in todo if shot['char'] and not shot.get('sheet_rig')
                      and uses_sheet_rig_local(shot, pl)]
            if needed:
                n = auto_poses(pid, say)
                if n:
                    say('پوزهای کاراکترشیت خودکار پیدا شد (%d پوز)؛ ریگ ساخته می‌شود…' % n)
                    pl = plan(pid)
                    todo = [shot for shot in pl['shots'] if not keys or shot['key'] in keys]
        if any(sh['src'] and sh.get('char') and not sh.get('sheet_rig') and not sh['green_edit'] for sh in todo):
            ensure_ml(say)                              # without a green variant the model is the only automatic cut-out
        say('پس‌زمینه‌های زنده…', 2)
        loops = {}
        needed_envs = {shot['env'] for shot in todo if shot['src']}
        envs = [env for env in pl['envs'] if env['label'] in needed_envs]
        for k, e in enumerate(envs):
            if job.get('cancel'):
                raise RuntimeError('CANCEL')
            try:
                lp = build_env(pl, e, force and not keys, say)
                if lp:
                    loops[e['label']] = lp
            except Exception as ex:
                log('env failed', e['label'], repr(ex))
            say(job.get('msg'), 2 + 25 * (k + 1) / max(1, len(envs)))
        out = []
        for k, sh in enumerate(todo):
            if job.get('cancel'):
                raise RuntimeError('CANCEL')
            try:
                built = build_shot(pl, sh, loops, force, say)
                if built.get('ok') and scene_required(sh):
                    if force or not scene_ready(pl['p'], sh):
                        use_gemini = bool(sh.get('depth_planes') or sh.get('required_layers') or sh.get('map_plan') or C('live_scene_masks'))
                        prepare_scene(pid, sh['key'], use_gemini, job, prepared=(pl, sh))
                out.append(built)
            except Exception as ex:
                log('shot failed', sh['key'], repr(ex))
                out.append({'ok': False, 'key': sh['key'], 'why': str(ex)[:200]})
            say(job.get('msg'), 27 + 70 * (k + 1) / max(1, len(todo)))
        n_ok = sum(1 for x in out if x.get('ok'))
        n_face = sum(1 for x in out if x.get('face'))
        summary = 'لایه‌ها آماده: %d از %d شات · %d چهرهٔ ریگ‌شده · %d پس‌زمینهٔ زنده' % (n_ok, len(todo), n_face, len(loops))
        say('✓ ' + summary if n_ok == len(todo) else '⚠ ' + summary, 100)
        try:
            X['PJ'].note(pid, '🎭 لایه‌ها و پس‌زمینه‌ی زنده (%d شات، %d ریگ)' % (n_ok, n_face))
        except Exception:
            pass
        return {'ok': bool(todo) and n_ok == len(todo), 'shots': out, 'loops': loops}


def done(pid):
    """the auto-pipeline station: every shot with an image has been looked at (rig.json or a reason)"""
    try:
        pl = plan(pid)
    except Exception:
        return False
    if not pl['shots']:
        return False
    for sh in pl['shots']:
        if not sh['src']:
            return False
        if sh.get('char') and not os.path.isfile(rig_json(pl['p'], sh['key'])) and not scene_ready(pl['p'], sh):
            return False
        if sh.get('sheet_rig'):
            if not sheet_current(pl, sh):
                return False
        if scene_required(sh) and not scene_ready(pl['p'], sh):
            return False
    return True


def scene_required(shot):
    return bool(shot.get('depth_planes') or shot.get('actors') or shot.get('map_plan') is not None or shot.get('required_layers') or
                (C('live_scene_masks') and (shot.get('sep') or not shot.get('char'))))


def scene_plate(shot, paths):
    background = shot.get('bg') or ''
    return background if os.path.isfile(background) else paths['plate'] if shot.get('char') else shot['src']


def scene_ready(project, shot, validate_pixels=True):
    import shot_scene
    manifest = shot_scene.location(project, shot['key'])
    paths = X['PS'].paths(project, shot['key'])
    try:
        if validate_pixels:
            data = shot_scene.Scene(manifest, 32, 32).data
        else:
            with open(manifest, encoding='utf-8') as stream:
                data = json.load(stream)
        if shot.get('char') and not data.get('actors'):
            return False
        if bool(data.get('multiplane')) != bool(shot.get('depth_planes')):
            return False
        if not shot.get('depth_planes') and len(data.get('layers') or []) < shot.get('required_layers', 0):
            return False
        if bool(shot.get('map_plan')) != bool(data.get('surface_maps')):
            return False
        if shot.get('look_required') and not os.path.isfile(shot.get('look', '')):
            return False
        variants = [] if shot.get('sheet_rig') else shot.get('poses') or []
        if shot.get('sheet_rig') and (not data['actors'][0].get('rig_actor') or len(data['actors'][0].get('poses') or []) > 1):
            return False
        if shot.get('sheet_rig') and shot.get('actors'):
            if {item.get('id') for item in data['actors']} != {actor['id'] for actor in shot['actors']}:
                return False
            if not all(item.get('rig_actor') for item in data['actors']):
                return False
        if variants and (not all(os.path.isfile(pose['src']) for pose in variants) or
                         len(data['actors'][0].get('poses') or []) != len(variants) + 1):
            return False
        inputs = [scene_plate(shot, paths)]
        if not os.path.isfile(inputs[0]):
            return False
        if shot.get('char'):
            inputs.append(paths['subject'])
        if shot.get('sheet_rig'):
            inputs.extend(os.path.join(actor_folder(project, shot['key'], actor['id']), 'shot-subject.png')
                          for actor in shot.get('actors') or [])
        inputs.extend(pose['src'] for pose in variants)
        if shot.get('look'):
            inputs.append(shot['look'])
        inputs.extend(glob.glob(os.path.join(os.path.dirname(manifest), 'maps', '*.png')))
        if data.get('brief') is not None and data['brief'] != shot.get('scene_notes'):
            return False
        return _mt(manifest) >= max(_mt(path) for path in inputs)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def state(pid):
    import sheet_rig
    pl = plan(pid)
    p = pl['p']
    poses = [{**pose, 'atlas': str(sheet_rig.root(p) / pose['id'] / 'parts-atlas.png')}
             for pose in sheet_rig.approved(p, pl.get('sheet'))]
    shots = []
    for sh in pl['shots']:
        rj = rig_json(p, sh['key'])
        try:
            rg = json.load(open(rj, encoding='utf-8'))
        except Exception:
            rg = {}
        cast = sheet_cast(pl, sh, poses)
        if sh.get('sheet_rig'):
            pose = sheet_pose(pl, sh, poses) if not cast else None
            if not sheet_current(pl, sh, pose, cast):
                rg = {}
        else:
            pose = None
        P = X['PS'].paths(p, sh['key'])
        gd = dirs(p)['green']
        it = {k: sh[k] for k in ('key', 'label', 'env', 'char')}
        it['sheet_rig'] = sh['sheet_rig']
        it.update(src=sh['src'], green_edit=os.path.join(gd, '%s_green_edit.png' % sh['key']) if sh['green_edit'] else '',
                  green_gen=os.path.join(gd, '%s_green_gen.png' % sh['key']) if sh['green_gen'] else '',
                  subject=P['subject'] if os.path.isfile(P['subject']) else '', plate=P['plate'] if os.path.isfile(P['plate']) else '',
                  rig=bool(rg), face=bool(rg.get('face')), how=rg.get('how', ''), plate_from=rg.get('plate_from', ''),
                  parts=sorted((rg.get('face') or {}).get('parts', {}).keys()), separate=bool(rg.get('separate')), dir=sh.get('dir') or {})
        it['sheet_pose'] = pose['id'] if pose else ''
        it['actors'] = [{**actor, 'pose': selected['id'] if selected else ''} for actor, selected in cast.values()]
        it['face_editors'] = [editor for actor_id in (list(cast) or [''])
                              if (editor := face_state(p, sh['key'], actor_id))] if rg and sh['sheet_rig'] else []
        it['build_issue'] = build_issue(sh, pose, cast)
        has_scene = scene_required(sh)
        it['ready'] = bool((rg or not sh['char']) and sh['src'] and not it['build_issue'] and
                           (not has_scene or scene_ready(p, sh, validate_pixels=False)))
        if has_scene:
            it.update(scene_ready=it['ready'], maps_planned=bool(sh.get('map_plan')), depth_planes=bool(sh.get('depth_planes')),
                      **({'pose_count': len(sh.get('poses') or []),
                          'pose_ready': sum(os.path.isfile(variant['src']) for variant in sh.get('poses') or [])}
                         if not sh['sheet_rig'] else {}))
            if it['ready'] and sh.get('depth_planes'):
                import shot_scene
                from pathlib import Path
                manifest = Path(shot_scene.location(p, sh['key']))
                try:
                    data = json.loads(manifest.read_text(encoding='utf-8'))
                    it['planes'] = {role: str(manifest.parent / name) for role, name in
                                    [('background', data['plate']), *((item['role'], item['image']) for item in data['layers'])]}
                except (OSError, ValueError, KeyError):
                    it['planes'] = {}
        try:                                            # 1.5.10: the moving zones of this shot's place (brush editor) + its living background
            mk, zsrc = zone_src(pl, sh)
            zp = os.path.join(zones_dir(p), mk + '.png')
            zm = _zmeta(zp)
            lp = living_path(p, sh['key'])
            it['zones'] = {'key': mk, 'src': zsrc, 'file': zp if os.path.isfile(zp) else '', 'by': zm.get('by', ''), 'sum': zm.get('sum') or {},
                           'shared_from': sh.get('bg_from') or ''}
            it['living'] = lp if os.path.isfile(lp) else ''
        except Exception as e:
            log('zones state', sh['key'], repr(e)); it['zones'] = None; it['living'] = ''
        pv = prev_paths(p, sh['key'])                   # 1.5.4: the stacked still + the face close-up
        it.update(full_prev=pv['full'] if os.path.isfile(pv['full']) else '', face_prev=pv['face'] if os.path.isfile(pv['face']) else '')
        try:
            it['puppets'] = {actor_id: puppet for actor_id in cast
                             if (puppet := pup_state(p, sh['key'], actor=actor_id))} if rg.get('puppet') else {}
            own = pup_state(p, sh['key']) if rg.get('puppet') else None
            it['puppet'] = next(iter(it['puppets'].values()), None) or own
        except Exception as e:
            log('pup_state', sh['key'], repr(e)); it['puppet'] = None
        if sh.get('dir'):
            try:
                import direction as D
            except ImportError:
                import sys
                sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
                import direction as D
            it['dir_fa'] = D.summary_fa(sh['dir'])
        shots.append(it)
    envs = []
    for e in pl['envs']:
        lp = loop_path(p, e['label'])
        try:
            meta = json.load(open(lp + '.json', encoding='utf-8'))
        except Exception:
            meta = {}
        envs.append({**e, 'loop': lp if os.path.isfile(lp) else '', 'loop_by': meta.get('by', ''), 'amb': meta.get('amb', '')})
    flow = {}
    try:
        st = X['http_json']('http://127.0.0.1:%d/api/flow/state' % X['mv_port'](), timeout=4) or {}
        flow = st.get('live') or {}
    except Exception:
        pass
    kit = kit_dir(p)
    if poses:
        sample_pose = next((pose for pose in poses if pose['view'] == 'front'), poses[0])
        kit = str(sheet_rig.root(p) / sample_pose['id'] / 'facekit')
    else:
        sample_pose = {'view': 'front'}
    kit_sheet = ''
    if os.path.isfile(os.path.join(kit, 'kit.json')):
        view = sample_pose['view']
        ks = os.path.join(kit, 'sheet_' + view + '.png')
        try:
            if _mt(ks) < _mt(os.path.join(kit, 'kit.json')):
                _imports()[1].sheet(kit, ks, view)
            kit_sheet = ks
        except Exception as e:
            log('kit sheet', repr(e))
    return {'ok': True, 'shots': shots, 'envs': envs, 'opts': opts(), 'flow': flow, 'ml': L.ml_ready(), 'cv2': L.cv2 is not None,
            'character_sheet': pl.get('sheet'), 'sheet_poses': poses, 'characters': pl.get('characters') or [],
            'kit': kit if kit_sheet else '', 'kit_sheet': kit_sheet}


def save_opts(o):
    up = {}
    for k, v in (o or {}).items():
        if k in DEF:
            up[k] = max(0.2, min(2.0, float(v))) if k in ('live_strength', 'live_zone_strength') else bool(v)
    if up:
        X['save_cfg'](up)
    fl = {k: o[k] for k in ('flow_green', 'loop_cap', 'img_budget', 'flow_loop_daily', 'flow_loop_peak_skip') if k in (o or {})}
    if fl:
        try:
            X['http_json']('http://127.0.0.1:%d/api/flow/gem' % X['mv_port'](), 6, fl)
        except Exception as e:
            return {'ok': False, 'err': 'core', 'msg': str(e)[:200]}
    return {'ok': True}


# ---------------------------------------------------------------- for the native renderer / AE
def shot_extra(p, s, edl):
    """fields the native renderer needs for a 'rig' shot (empty when live layers are off for it)"""
    if not C('live_on') or s.get('live') is False or not s.get('key'):
        return {}
    rj = rig_json(p, s['key'])
    if not os.path.isfile(rj):
        return {}
    t0, t1 = float(s.get('start') or 0), float(s.get('end') or 0)
    words = [{'t': w['t'], 'e': w['e'], 'text': w['w']} for w in (edl.get('cap') or {}).get('words') or [] if t0 - 0.3 <= w['t'] <= t1]
    try:
        rg = json.load(open(rj, encoding='utf-8'))
    except Exception:
        return {}
    talk = s.get('talk')
    if talk is None:
        talk = bool(C('live_talk')) and (bool(rg.get('face')) or bool((rg.get('puppet') or {}).get('face')))
    pd = puppet_dir(p, s['key'])
    mt = max(_mt(rj), _mt(os.path.join(pd, 'puppet.json')), _mt(os.path.join(pd, 'anim.json'))) if rg.get('puppet') and C('live_puppet') else _mt(rj)
    return {'rig': rj, 'rig_mt': mt, 'rig_words': words, 'rig_voice': (edl.get('voice') or {}).get('path') or '', 'rig_talk': bool(talk),
            'rig_limbs': bool(C('live_limbs')), 'rig_strength': float(C('live_strength') or 1)}


def anim_for(pd, pp, dur, seed=1):
    """the shot's keyframes: yours (prompt edits) when there are any, else the automatic life for this length"""
    PU = _imports()[0]
    A = PU.load_anim(pd)
    if A and A.get('user'):
        return A
    A2 = PU.auto_anim(pp, pp.get('dir') or {}, max(0.5, float(dur)), seed=seed)
    if pp.get('sheet_pose'):
        A2['sheet_context'] = [pp['sheet_pose'], pp['dir']]
    if A and abs(float(A.get('dur') or 0) - A2['dur']) < 0.05 and A.get('sheet_context') == A2.get('sheet_context'):
        return A
    if pp.get('dir', {}).get('id') and pp['dir'].get('event'):
        operations = PU.parse(pp['dir']['event'], pp, A2)
        PU.apply_ops(A2, pp, [entry for entry in operations if entry.get('op') not in ('unknown', 'save_motion', 'motion')])
    PU.save_anim(pd, A2, push_old=False)
    return A2


def render_rig(s, out, W, H, fps, N, q):
    rg = json.load(open(s['rig'], encoding='utf-8'))
    pd = os.path.join(os.path.dirname(s['rig']), 'puppet')
    if rg.get('puppet') and C('live_puppet') and os.path.isfile(os.path.join(pd, 'puppet.json')):
        PU = _imports()[0]
        pp = PU.load(pd)
        if pp:
            dur = N / float(fps)
            A = anim_for(pd, pp, dur, int(s.get('n') or 1))
            return PU.render(pp, A, out, plate=rg.get('plate') or '', W=W, H=H, fps=fps, N=N, t0=float(s.get('start') or 0),
                             voice=s.get('rig_voice') or '', words=s.get('rig_words'), talk=bool(s.get('rig_talk')), q=q,
                             crop=(rg.get('shot') or {}).get('crop') or {})
    return R.render(rg, out, t0=float(s.get('start') or 0), dur=N / float(fps), W=W, H=H, fps=fps, words=s.get('rig_words'),
                    voice=s.get('rig_voice'), speaks=s.get('rig_talk'), limbs=s.get('rig_limbs'), seed=int(s.get('n') or 1),
                    strength=float(s.get('rig_strength') or 1), q=q)


def ae_rig(p, s, W, H, edl_words, voice, talk, t0, t1, fps=30):
    """per-shot data for the After Effects build: layer files in comp coordinates + blink / brow / mouth keyframe times"""
    rj = rig_json(p, s['key'])
    if not os.path.isfile(rj):
        return None
    rg = json.load(open(rj, encoding='utf-8'))
    pd = puppet_dir(p, s['key'])
    if rg.get('puppet') and C('live_puppet') and os.path.isfile(os.path.join(pd, 'puppet.json')):
        PU = _imports()[0]                               # 1.5: the puppet: parts on joints (DUIK names) + face kit states + keyframes
        pp = PU.load(pd)
        if pp:
            A = anim_for(pd, pp, max(0.5, t1 - t0), int(s.get('n') or 1))
            seq = []
            if talk and pp['face'].get('on') and A.get('auto_talk', True):
                env = R.voice_env(voice, fps)
                if env is not None:
                    a, b = int(t0 * fps), int(t1 * fps)
                    vis = PU.visemes(env[a:b], fps, edl_words, t0) if a < len(env) else []
                    prev = None
                    for i, v in enumerate(vis):
                        if v != prev:
                            seq.append([round(i / float(fps), 3), v]); prev = v
            data = PU.ae_data(pp, A, W, H, lips=seq)
            data['lipsync'] = seq
            lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'adobe', 'ae', 'trilomo_puppet.jsx').replace('\\', '/')
            return {'plate': rg.get('plate') or '', 'crop': (rg.get('shot') or {}).get('crop') or {}, 'puppet': data, 'puppet_lib': lib,
                    'base': '', 'scale': 100, 'parts': [], 'blinks': [], 'brows': [], 'mouth': [], 'neck': None}
    import random
    rnd = random.Random(int(s.get('n') or 1))
    sub = Image.open(rg['face']['base'] if rg.get('face') else rg['subject'])
    k = max(W / float(sub.width), H / float(sub.height))
    ox, oy = (W - sub.width * k) / 2.0, (H - sub.height * k) / 2.0
    out = {'plate': rg.get('plate') or '', 'base': rg['face']['base'] if rg.get('face') else rg['subject'], 'scale': round(k * 100, 3),
           'crop': (rg.get('shot') or {}).get('crop') or {}, 'parts': [], 'blinks': [], 'brows': [], 'mouth': [], 'neck': None}
    if rg.get('face'):
        fd = rg['face']['dir']
        for name, m in rg['face']['parts'].items():
            out['parts'].append({'name': name, 'path': os.path.join(fd, name + '.png'), 'x': round(ox + (m['x'] + m['w'] / 2.0) * k, 2),
                                 'y': round(oy + (m['y'] + m['h'] / 2.0) * k, 2)})
        mo = rg['face']['parts'].get('mouth')
        if mo and talk:                                  # an open-mouth sticker for AE (the native renderer draws it live)
            mp = os.path.join(fd, 'mouth_open.png')
            mw, mh = int(mo['w']), int(mo['h'])
            oh = max(4, int(mw * 0.36))
            if not os.path.isfile(mp):
                from PIL import ImageDraw
                im = Image.new('RGBA', (mw, mh + oh), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
                dd.ellipse([mw * 0.14, mh * 0.5 - oh * 0.15, mw * 0.86, mh * 0.5 + oh], fill=(14, 12, 12, 255))
                dd.ellipse([mw * 0.34, mh * 0.5 + oh * 0.45, mw * 0.66, mh * 0.5 + oh * 0.92], fill=(150, 52, 58, 255))
                im.save(mp)
            out['parts'].append({'name': 'mouth_open', 'path': mp, 'x': round(ox + (mo['x'] + mo['w'] / 2.0) * k, 2),
                                 'y': round(oy + (mo['y'] + (mh + oh) / 2.0) * k, 2)})
        E = rg['face']['info'].get('eyes') or []
        if E:
            ex = sum(e['cx'] for e in E) / len(E); ey = sum(e['cy'] for e in E) / len(E); eh = sum(e['h'] for e in E) / len(E)
            out['neck'] = [round(ox + ex * k, 2), round(oy + (ey + eh * 3.0) * k, 2)]
        d = t1 - t0
        t = rnd.uniform(0.3, 2.2)
        while t < d:
            out['blinks'].append(round(t, 3)); t += rnd.uniform(2.2, 5.0)
        out['brows'] = [round(x - t0, 3) for x in R.emphasis_times(edl_words) if t0 <= x <= t1]
        if talk:
            env = R.voice_env(voice, fps)
            if env is not None:
                a, b = int(t0 * fps), int(t1 * fps)
                prev = None
                for i in range(a, min(b, len(env))):
                    o = 1 if env[i] > 0.18 else 0
                    if o != prev:
                        out['mouth'].append([round(i / float(fps) - t0, 3), o]); prev = o
    return out


# ---------------------------------------------------------------- 1.5: the Animation tab - joints editor, prompt edits, preview, AE / PSD
def pup_state(p, key, with_joints=True, actor=''):
    PU, FK, BP = _imports()
    pd = actor_folder(p, key, actor)
    pp = PU.load(pd)
    if not pp:
        return None
    A = PU.load_anim(pd)
    u, r = PU.hist_n(pd)
    ox, oy = pp.get('offset') or [0, 0]
    out = {'plan': pp['plan'], 'plan_fa': BP.PLAN_FA.get(pp['plan'], pp['plan']), 'how': pp['how'],
           'view': pp.get('view'), 'face': bool(pp['face'].get('on')), 'face_found': bool(pp['face'].get('found')),
           'face_by': pp['face'].get('by', ''), 'face_mode': _face_mode(p, key),
           'parts': [x['name'] for x in pp['parts']], 'size': pp['size'], 'img': os.path.join(pd, 'char.png'),
           'user_joints': os.path.isfile(joints_user_p(p, key)) and bool((_ju(p, key) or {}).get('joints')),
           'anim_user': bool(A and A.get('user')), 'log': [x.get('text') for x in (A or {}).get('log') or []][-6:], 'undo': u, 'redo': r,
           'dur': (A or {}).get('dur'), 'clip': os.path.join(pd, 'preview.mp4') if os.path.isfile(os.path.join(pd, 'preview.mp4')) else '',
           'dir': pp.get('dir') or {}, 'mouth': _mouth_ui(p, key, pp), 'motions': PU.list_motions(), 'sheet_pose': pp.get('sheet_pose')}
    if with_joints:
        out['joints'] = {k: [round(v[0] + ox, 1), round(v[1] + oy, 1)] for k, v in pp['joints'].items()}   # subject picture space
        out['offset'] = [ox, oy]
        out['bones'] = [[b[0], b[1], b[2]] for b in BP.bones_of(pp['plan'], pp['joints'])]
        out['joint_fa'] = {k: BP.JOINT_FA.get(re.sub(r'(_[LR]|_tip|_k|_t|\d+)+$', '', k), k) for k in pp['joints']}
        out['subject_size'] = pp.get('src_size')
    return out


def _ju(p, key):
    try:
        return json.load(open(joints_user_p(p, key), encoding='utf-8'))
    except Exception:
        return None


def _shot_of(pid, key):
    pl = plan(pid)
    sh = next((x for x in pl['shots'] if x['key'] == key), None)
    if not sh:
        raise RuntimeError('NOSHOT')
    return pl, sh


def import_plane_masks(pid, key, data, job):
    if not isinstance(data, dict) or not isinstance(data.get('layers'), list) or not 2 <= len(data['layers']) <= 12:
        raise ValueError('فایل باید JSON و شامل فهرست layers با ماسک‌های foreground و midground باشد.')
    with LOCK:
        return prepare_scene(pid, key, False, job, manual=data)


def prepare_scene(pid, key, use_gemini, job, prepared=None, manual=None):
    import board
    import shot_scene
    from pathlib import Path

    plan_data, shot = prepared or _shot_of(pid, key)
    project = plan_data['p']
    paths = X['PS'].paths(project, key)
    if manual is not None and not shot.get('depth_planes'):
        raise ValueError('اول سه عمق صحنه را در تنظیمات لایه‌ها روشن کن.')
    if shot.get('sheet_rig'):
        if not sheet_current(plan_data, shot):
            raise ValueError('ابتدا پوز هم‌زاویهٔ همهٔ شخصیت‌های شات را تأیید و ساخت لایه‌ها را اجرا کن.')
    plate_path = scene_plate(shot, paths)
    if not plate_path or not os.path.isfile(plate_path):
        if shot.get('char'):
            raise ValueError('SCENE_CLEAN_PLATE_REQUIRED')
        plate_path = shot.get('src')
    if not plate_path or not os.path.isfile(plate_path):
        raise ValueError('SCENE_PLATE_REQUIRED')
    with Image.open(plate_path) as image:
        plate = image.convert('RGB')
    subject = None
    if shot.get('char'):
        if not os.path.isfile(paths['subject']):
            raise ValueError('SCENE_CUTOUT_REQUIRED')
        with Image.open(paths['subject']) as image:
            subject = image.convert('RGBA')
    if shot.get('look_required') and not os.path.isfile(shot.get('look', '')):
        raise ValueError('SCENE_SHOT_LOOK_REQUIRED')
    variants = []
    cast = []
    if shot.get('sheet_rig') and shot.get('actors'):
        for actor in shot['actors']:
            with Image.open(os.path.join(actor_folder(project, key, actor['id']), 'shot-subject.png')) as image:
                actor_image = image.convert('RGBA')
            cast.append((actor['id'], actor_image, [{**point, 't': point['at'] * float(shot['seconds'])}
                                                    for point in actor['blocking']]))
        subject = None
    for pose in ([] if shot.get('sheet_rig') else shot.get('poses') or []):
        if not os.path.isfile(pose['src']):
            raise ValueError('SCENE_POSE_REQUIRED: %.0f%%' % (pose['at'] * 100))
        rgba, alpha, info = L.chroma_key(_rgb(pose['src']))
        if not L.key_ok(info) or not L.alpha_ok(alpha):
            raise ValueError('SCENE_POSE_CHROMA_FAILED: %.0f%%' % (pose['at'] * 100))
        width, height = plate.size
        image = Image.fromarray(_place_char(rgba, shot.get('dir'), width, height)).convert('RGBA')
        variants.append((pose['at'] * float(shot['seconds']), image))
    manifest = Path(shot_scene.location(project, key))
    manual_path = manifest.with_name('planes-manual.json')
    plate_stamp = [os.path.abspath(plate_path), os.stat(plate_path).st_mtime_ns]
    masks = {}
    if shot.get('depth_planes'):
        if manual is not None:
            masks = {field: manual[field] for field in ('layers', 'light', 'shade', 'camera') if field in manual}
            try:
                previous = json.loads(manifest.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                previous = {}
            for field in ('light', 'shade', 'camera'):
                if field in previous:
                    masks.setdefault(field, previous[field])
        elif manual_path.is_file():
            previous = json.loads(manual_path.read_text(encoding='utf-8'))
            if previous.get('plate') == plate_stamp:
                masks = previous['masks']
    description = str(shot.get('scene_notes') or shot.get('hint') or '')
    if use_gemini and not masks:
        job['msg'] = 'Gemini: پیدا کردن مرز لایه‌ها و متریال‌ها…'
        refs = [shot_scene.reference(plate)]
        if subject is not None:
            refs.append(shot_scene.reference(subject))
        if cast:
            refs.extend(shot_scene.reference(image) for _, image, _ in cast)
            description += '\nThe cutout images are in this actor order: ' + ', '.join(actor_id for actor_id, _, _ in cast)
        refs.extend(shot_scene.reference(image) for _, image in variants)
        if shot.get('look'):
            with Image.open(shot['look']) as look:
                refs.append(shot_scene.reference(look))
            description += '\nThe final image is the with-character shot reference; use it only for placement and lighting.'
        if variants:
            description += f'\nImages 3 through {len(variants) + 2} are alternate cutout poses in order.'
        masks = board.mv('/api/scene/masks', {'images': refs, 'brief': description, 'multiplane': bool(shot.get('depth_planes'))}, 120)
        if not isinstance(masks, dict) or masks.get('error') or not {'layers', 'materials'} <= masks.keys():
            raise ValueError(str(masks.get('error') or 'SCENE_MASKS_FAILED') if isinstance(masks, dict) else 'SCENE_MASKS_FAILED')
    if job.get('cancel'):
        raise RuntimeError('CANCEL')
    puppet = os.path.join(puppet_dir(project, key), 'puppet.json')
    if not shot.get('depth_planes') and shot.get('required_layers', 0) and len(masks.get('layers') or []) < shot['required_layers']:
        raise ValueError('SCENE_REQUIRED_LAYERS_MISSING')
    materials = masks.get('pose_materials') or []
    actor_materials = masks.get('actor_materials')
    actor_materials = actor_materials if isinstance(actor_materials, dict) else {}
    mapped_poses = [(time_at, image, materials[index] if index < len(materials) and isinstance(materials[index], list) else [])
                    for index, (time_at, image) in enumerate(variants)]
    result = shot_scene.prepare(manifest, plate, subject, masks, rig_actor=os.path.isfile(puppet),
                                brief=shot.get('scene_notes'), variants=mapped_poses, make_maps=bool(shot.get('map_plan')),
                                depth_planes=bool(shot.get('depth_planes')),
                                cast=[(actor_id, image, blocking, actor_materials.get(actor_id, [])
                                       if isinstance(actor_materials.get(actor_id), list) else [])
                                      for actor_id, image, blocking in cast])
    if manual is not None:
        temporary = manual_path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'plate': plate_stamp, 'masks': masks}), encoding='utf-8')
        os.replace(temporary, manual_path)
    job['msg'] = 'صحنه آماده شد؛ مرز لایه‌ها را در پیش‌نمایش بررسی کن.'
    return {'ok': True, 'layers': len(result['layers']), 'actors': len(result['actors'])}


def zones_act(pid, b):
    """1.5.10 the zones editor: zones_ai (Gemini again) · zones_save (your brush painting, PNG data URL) · zones_clear"""
    import zones as Z, base64
    a, key = b.get('act'), str(b.get('key') or '')
    pl, sh = _shot_of(pid, key)
    p = pl['p']
    mk, src = zone_src(pl, sh)
    if not src:
        return {'ok': False, 'err': 'noplate'}
    zp = os.path.join(zones_dir(p), mk + '.png')
    if a == 'zones_ai':
        if not LOCK.acquire(timeout=2):
            return {'ok': False, 'err': 'busy'}
        try:
            lab, mk, src = zones_of(pl, sh, force_ai=True)
        finally:
            LOCK.release()
        how = _zmeta(zp).get('by', '')
        try:
            m = _zmeta(zp); m['manual'] = True
            json.dump(m, open(zp + '.json', 'w', encoding='utf-8'))
        except Exception:
            pass
    else:
        W0, H0 = Image.open(src).size
        if a == 'zones_clear':
            lab = np.zeros((H0, W0), np.uint8)
        else:
            d = str(b.get('png') or '')
            if ',' not in d:
                return {'ok': False, 'err': 'nopng'}
            import io
            im = Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1]))).convert('RGBA')
            if im.size != (W0, H0):
                im = im.resize((W0, H0), Image.NEAREST)
            lab = Z.from_rgba(np.asarray(im))
        Z.save(lab, zp)
        how = 'brush'
        json.dump({'src': src, 'src_mt': _mt(src), 'by': how, 'at': time.time(), 'sum': Z.summary(lab), 'manual': True}, open(zp + '.json', 'w', encoding='utf-8'))
    users = [x['key'] for x in pl['shots'] if zone_src(pl, x)[0] == mk]
    return {'ok': True, 'key': mk, 'by': how, 'sum': Z.summary(lab) if lab is not None else {}, 'shots': users}


def act(pid, b):
    """the Animation tab's puppet actions"""
    if str(b.get('act') or '').startswith('zones_'):
        return zones_act(pid, b)
    PU, FK, BP = _imports()
    a, key = b.get('act'), str(b.get('key') or '')
    pl, sh = _shot_of(pid, key)
    p = pl['p']
    P = X['PS'].paths(p, key)
    actor = str(b.get('actor') or '')
    available = {entry['id'] for entry in sh.get('actors') or []}
    if actor not in (available or {''}):
        return {'ok': False, 'err': 'actor', 'msg': 'شخصیت شات را انتخاب کن.'}
    pd = actor_folder(p, key, actor)
    if sh.get('sheet_rig') and a in ('mouth', 'mouth_reset', 'mouth_inside', 'joints', 'joints_reset', 'joints_ai', 'face_mode', 'rebuild'):
        return {'ok': False, 'err': 'sheet', 'msg': 'مفصل‌ها و کیت چهره از پوز مشترک شیت می‌آیند. پوز را در صفحهٔ لایه‌ها عوض کن.'}
    if a in ('mouth', 'mouth_reset', 'mouth_inside'):          # 1.5.1: your manual mouth rig -> saved, the puppet is cut again
        if not os.path.isfile(P['subject']):
            return {'ok': False, 'err': 'nosubject'}
        mp = mouth_user_p(p, key)
        os.makedirs(os.path.dirname(mp), exist_ok=True)
        if a == 'mouth_inside':
            import base64
            try:
                raw = base64.b64decode(str(b.get('png') or '').split(',', 1)[-1])
                im = Image.open(__import__('io').BytesIO(raw)).convert('RGBA')
                im.thumbnail((1024, 1024))
                im.save(os.path.join(os.path.dirname(mp), 'mouth_inside.png'))
            except Exception:
                return {'ok': False, 'err': 'badimage', 'msg': 'عکس خوانده نشد'}
            u = _mu(p, key) or {}
            u.update(inside='ai', space='frame')
            json.dump(u, open(mp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        elif a == 'mouth_reset':
            if os.path.isfile(mp):
                os.remove(mp)
        else:
            u = _mouth_clean(b.get('mouth') or {})
            if u:
                json.dump(u, open(mp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            elif os.path.isfile(mp):
                os.remove(mp)
        with LOCK:
            pp = build_puppet(pl, sh, P['subject'])
        if not pp:
            return {'ok': False, 'err': 'puppet'}
        _touch_rig(p, key, pp)
        return {'ok': True, 'puppet': pup_state(p, key)}
    if a == 'motion_del':
        ok_ = PU.delete_motion(str(b.get('name') or ''))
        return {'ok': bool(ok_), 'err': '' if ok_ else 'nomotion', 'motions': PU.list_motions()}
    if a in ('joints', 'joints_reset', 'joints_ai', 'face_mode', 'rebuild'):
        if not os.path.isfile(P['subject']):
            return {'ok': False, 'err': 'nosubject'}
        ju = joints_user_p(p, key)
        u = _ju(p, key) or {}
        if a == 'joints':
            J = {}
            for k, v in (b.get('joints') or {}).items():
                try:
                    J[str(k)[:24]] = [round(float(v[0]), 1), round(float(v[1]), 1)]
                except (TypeError, ValueError, IndexError):
                    pass
            if len(J) < 2:
                return {'ok': False, 'err': 'nojoints'}
            u.update(joints=J, plan=b.get('plan') if b.get('plan') in BP.PLANS else (PU.load(pd) or {}).get('plan'), at=time.time())
        elif a == 'joints_reset':
            u.pop('joints', None); u.pop('plan', None)
        elif a == 'face_mode':
            u['face_mode'] = b.get('mode') if b.get('mode') in ('auto', 'on', 'off') else 'auto'
        if a == 'joints' and b.get('plan') in BP.PLANS:
            u['plan'] = b['plan']
        if a == 'rebuild' and b.get('plan') in BP.PLANS:
            u.pop('joints', None); u['plan'] = b['plan']
        os.makedirs(os.path.dirname(ju), exist_ok=True)
        if u:
            json.dump(u, open(ju, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        elif os.path.isfile(ju):
            os.remove(ju)
        ask = _ask_vision() if a == 'joints_ai' else None
        if a == 'joints_ai' and ask is None:
            return {'ok': False, 'err': 'noai'}
        if a == 'joints_ai':
            u.pop('joints', None)
            if u:
                json.dump(u, open(ju, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            elif os.path.isfile(ju):
                os.remove(ju)
        with LOCK:
            pp = build_puppet(pl, sh, P['subject'], ai=ask, force_ai=a == 'joints_ai')
        if not pp:
            return {'ok': False, 'err': 'puppet'}
        _touch_rig(p, key, pp)
        return {'ok': True, 'puppet': pup_state(p, key)}
    pp = PU.load(pd)
    if not pp:
        return {'ok': False, 'err': 'nopuppet'}
    dur = float(b.get('dur') or 0) or _shot_dur(pid, key) or 3.0
    if a == 'edit':
        text = str(b.get('text') or '').strip()[:600]
        if not text:
            return {'ok': False, 'err': 'notext'}
        A = anim_for(pd, pp, dur, int(sh['i']) + 1)
        ask = None
        Ai = X.get('AI')
        if Ai is not None:
            try:
                if not hasattr(Ai, 'has_ai') or Ai.has_ai():
                    ask = lambda prompt: Ai.ask(prompt, True, 0.2, 'quality', task='director')
            except Exception:
                ask = None
        B, summary, how = PU.edit(pp, A, text, ask)
        if B is A:
            return {'ok': False, 'err': 'nochange', 'msg': summary}
        PU.save_anim(pd, B)
        _touch_rig(p, key, pp)
        return {'ok': True, 'msg': summary, 'how': how, 'puppet': pup_state(p, key, False, actor)}
    if a in ('undo', 'redo'):
        A = PU.undo(pd, redo=a == 'redo')
        if A is None:
            return {'ok': False, 'err': 'nohistory'}
        _touch_rig(p, key, pp)
        return {'ok': True, 'puppet': pup_state(p, key, False, actor)}
    if a == 'anim_reset':
        A = PU.auto_anim(pp, pp.get('dir') or {}, dur, seed=int(sh['i']) + 1)
        PU.save_anim(pd, A)
        _touch_rig(p, key, pp)
        return {'ok': True, 'puppet': pup_state(p, key, False, actor)}
    if a == 'clip':                                         # a short low-res preview clip of the shot with its keyframes
        A = anim_for(pd, pp, dur, int(sh['i']) + 1)
        rg = {}
        try:
            rg = json.load(open(rig_json(p, key), encoding='utf-8'))
        except Exception:
            pass
        out = os.path.join(pd, 'preview.mp4')
        PU.render(pp, A, out, plate=rg.get('plate') or P['plate'], W=360, H=640, fps=24, q='preview', crop=(rg.get('shot') or {}).get('crop') or {})
        return {'ok': True, 'clip': out, 'puppet': pup_state(p, key, False, actor)}
    if a == 'export':                                       # After Effects + Photoshop files of this shot
        A = anim_for(pd, pp, dur, int(sh['i']) + 1)
        jsx = ''
        jp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'adobe', 'ae', 'trilomo_puppet.jsx')
        if os.path.isfile(jp):
            jsx = open(jp, encoding='utf-8').read()
        W, H = size_of(pl)
        rg = {}
        try:
            rg = json.load(open(rig_json(p, key), encoding='utf-8'))
        except Exception:
            pass
        out = os.path.join(p, '05_photoshop', 'ae_puppets', key)
        if actor:
            out = os.path.join(out, actor)
        face_states = _face_override(pp, pd) if pp.get('sheet_pose') else {}
        if face_states:
            A = {**A, 'tracks': {**A['tracks'], **{track: [[0, value, 'hold']]
                                                      for track, value in face_states.items()}}}
        PU.export(pp, A, out, W, H, jsx, plate=P['plate'] if os.path.isfile(P['plate']) else rg.get('plate') or '')
        return {'ok': True, 'dir': out}
    return {'ok': False, 'err': 'noaction'}


def _mouth_clean(m):
    """what the window sends -> the saved manual rig (subject picture space); only known fields, numbers checked"""
    import mouthrig as MR

    def pt(v):
        try:
            return [round(float(v[0]), 1), round(float(v[1]), 1)]
        except (TypeError, ValueError, IndexError):
            return None
    u = {'space': 'frame'}
    if m.get('type') in MR.TYPES:
        u['type'] = m['type']
    if m.get('teeth') in MR.TEETH:
        u['teeth'] = m['teeth']
    if m.get('inside') in ('drawn', 'ai'):
        u['inside'] = m['inside']
    if m.get('no_ears'):
        u['no_ears'] = True
    lm = {}
    for k, v in (m.get('lm') or {}).items():
        if k in ('corner_L', 'corner_R', 'lip', 'chin', 'tip', 'hinge', 'o', 'nose') and pt(v):
            lm[k] = pt(v)
        elif k in ('o_lips', 'o_hole') and pt(v):
            lm[k] = [abs(x) for x in pt(v)]
    if lm:
        u['lm'] = lm
    st = []
    for s in (m.get('strokes') or [])[:400]:
        try:
            st.append([round(float(s[0]), 1), round(float(s[1]), 1), max(1.0, min(200.0, float(s[2]))), 1 if float(s[3]) > 0 else -1])
        except (TypeError, ValueError, IndexError):
            pass
    if st:
        u['strokes'] = st
    bones = []
    for bn in (m.get('bones') or [])[:12]:
        bb, tt = pt(bn.get('base')), pt(bn.get('tip'))
        if bb and tt:
            bones.append({'name': re.sub(r'[^\w \-+]', '', str(bn.get('name') or ''))[:24] or None, 'base': bb, 'tip': tt})
    if bones:
        u['bones'] = bones
    return u if len(u) > 1 else None


def _touch_rig(p, key, pp):
    rj = rig_json(p, key)
    try:
        rg = json.load(open(rj, encoding='utf-8'))
    except Exception:
        return
    rg['puppet'] = _pup_info(pp)
    rg['at'] = time.time()
    json.dump(rg, open(rj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def _shot_dur(pid, key):
    try:
        edl, _ = X['CUT'].load(pid)
        for s in edl.get('shots') or []:
            if s.get('key') == key:
                return max(0.5, float(s.get('end') or 0) - float(s.get('start') or 0))
    except Exception:
        pass
    return 0.0


def face_state(project, key, actor=''):
    import sheet_rig

    folder = actor_folder(project, key, actor)
    puppet = _imports()[0].load(folder)
    if not puppet or not puppet.get('sheet_pose') or not puppet['face'].get('on'):
        return None
    stored = sheet_rig._read(sheet_rig.Path(folder) / 'face-override.json')
    origin = puppet.get('sheet_origin') or puppet['sheet_pose']
    overrides = (stored.get('slots') or {}) if stored.get('pose') in {origin, puppet['sheet_pose']} else {}
    return {'actor': actor, 'view': puppet['view'], 'pose': puppet['sheet_pose'], 'slots': {
        name: overrides.get(name, {}) for name in puppet['face']['slots'] if name.startswith(('eye_', 'brow_')) or name == 'mouth'},
        'eyes': list(_imports()[1].EYE_STATES), 'brows': list(_imports()[1].BROWS)}


def save_face(pid, body):
    import sheet_rig
    from core.cast_direction import number

    with LOCK:
        project, shot = _shot_of(pid, str(body.get('key') or ''))
        actor = str(body.get('actor') or '')
        cast = sheet_cast(project, shot)
        if actor not in (list(cast) or ['']) or not sheet_current(project, shot, cast=cast):
            return {'ok': False, 'msg': 'اول پوز تأییدشدهٔ شات را بساز.'}
        editor = face_state(project['p'], shot['key'], actor)
        if not editor or body.get('pose') != editor['pose'] or not isinstance(body.get('slots'), dict):
            return {'ok': False, 'msg': 'این نمای صورت دیگر در شات فعال نیست.'}
        slots = {}
        for name, value in body['slots'].items():
            if name not in editor['slots'] or not isinstance(value, dict):
                continue
            states = editor['eyes'] if name.startswith('eye_') else editor['brows'] if name.startswith('brow_') else ()
            slots[name] = {'state': value.get('state') if value.get('state') in states else '',
                           'dx': number(value.get('dx'), 0, -3, 3), 'dy': number(value.get('dy'), 0, -3, 3),
                           'scale': number(value.get('scale'), 1, .25, 3), 'hidden': value.get('hidden') is True}
        folder = actor_folder(project['p'], shot['key'], actor)
        rig = sheet_rig._read(sheet_rig.Path(folder) / 'puppet.json')
        sheet_rig._write(sheet_rig.Path(folder) / 'face-override.json', {'pose': rig.get('sheet_origin') or editor['pose'], 'slots': slots})
        os.utime(rig_json(project['p'], shot['key']), None)
        return {'ok': True}


def _face_override(puppet, folder):
    import sheet_rig

    stored = sheet_rig._read(sheet_rig.Path(folder) / 'face-override.json')
    origin = puppet.get('sheet_origin') or puppet.get('sheet_pose')
    manual = (stored.get('slots') or {}) if origin and stored.get('pose') in {origin, puppet.get('sheet_pose')} else {}
    face = puppet['face']
    states = {}
    FK = _imports()[1]
    for name, slot in list((face.get('slots') or {}).items()):
        value = manual.get(name) or {}
        if value.get('hidden'):
            del face['slots'][name]
            continue
        slot['cx'] += value.get('dx', 0) * slot['h']
        slot['cy'] += value.get('dy', 0) * slot['h']
        for field in ('k', 'h'):
            slot[field] *= value.get('scale', 1)
        kind = 'eye' if name.startswith('eye_') else 'brow' if name.startswith('brow_') else ''
        choices = FK.EYE_STATES if kind == 'eye' else FK.BROWS if kind == 'brow' else ()
        state = value.get('state') or puppet.get('dir', {}).get(kind)
        if state in choices:
            states['face:' + name] = state
    return states


def scene_actor(project, key, width, height, duration, fps=30, voice='', words=None, start=0, talk=False, actor_ids=()):
    if actor_ids:
        by_actor = {actor_id: _scene_actor_one(project, key, width, height, duration, fps, voice, words, start, talk, actor_id)
                    for actor_id in actor_ids}

        def resolve(time, actor_id=None):
            render = by_actor.get(actor_id)
            return render(time) if render else None

        return resolve
    return _scene_actor_one(project, key, width, height, duration, fps, voice, words, start, talk)


def _scene_actor_one(project, key, width, height, duration, fps, voice, words, start, talk, actor_id=''):
    PU = _imports()[0]
    folder = actor_folder(project, key, actor_id)
    puppet = PU.load(folder)
    if not puppet:
        return None
    animation = anim_for(folder, puppet, duration)
    face_states = _face_override(puppet, folder)
    renderer = PU.Renderer(puppet)
    size = (width, height)
    placement = PU.placement(puppet, size)
    speaks = puppet.get('dir', {}).get('speaks') is True if actor_id else True
    levels = R.voice_env(voice, fps) if talk and speaks and animation.get('auto_talk', True) and PU.talks(puppet) else None
    if levels is not None:
        begin = round(start * fps)
        visemes = PU.visemes(levels[begin:begin + round(duration * fps)], fps, words or [], start)
    else:
        visemes = []

    def render(time):
        canvas = Image.new('RGBA', size)
        pose = PU.sample(animation, min(time, animation['dur']))
        pose.update(face_states)
        index = round(time * fps)
        if index < len(visemes) and visemes[index] != 'X':
            pose['face:mouth'] = PU.FK.VISEME_OF[visemes[index]]
        renderer.frame(canvas, pose, placement)
        return canvas

    return render


def frame_png(pid, key, t, w=360, mouth='', scene_light=True):
    """one frame of the shot (plate + puppet pose at t) -> PNG bytes (instant preview while editing)"""
    import io
    PU = _imports()[0]
    pl, sh = _shot_of(pid, key)
    p = pl['p']
    import shot_scene
    scene_path = shot_scene.location(p, key)
    W = min(1080, max(64, int(w)))
    H = int(round(W * 16 / 9.0)) if pl.get('fmt') != 'long' else int(round(W * 9 / 16.0))
    if os.path.isfile(scene_path):
        scene = shot_scene.Scene(scene_path, W, H)
        actor_ids = [actor['id'] for actor in scene.data['actors'] if actor.get('id')]
        img = scene.frame(max(0, float(t)), scene_light, scene_actor(p, key, W, H, _shot_dur(pid, key) or 3.0, actor_ids=actor_ids))
        buf = io.BytesIO()
        img.convert('RGB').save(buf, 'JPEG', quality=85)
        return buf.getvalue()
    if sh.get('actors') and sheet_current(pl, sh):
        paths = X['PS'].paths(p, key)
        with Image.open(paths['plate']) as plate:
            img = ImageOps.fit(plate.convert('RGBA'), (W, H))
        actor_ids = [actor['id'] for actor in sh['actors']]
        render = scene_actor(p, key, W, H, _shot_dur(pid, key) or 3.0, actor_ids=actor_ids)
        for actor in sorted(sh['actors'], key=_actor_depth):
            layer = render(max(0, float(t)), actor['id'])
            if layer is not None:
                img.alpha_composite(layer)
        buf = io.BytesIO()
        img.convert('RGB').save(buf, 'JPEG', quality=85)
        return buf.getvalue()
    pd = puppet_dir(p, key)
    pp = PU.load(pd)
    if not pp:
        return None
    A = PU.load_anim(pd) or PU.auto_anim(pp, pp.get('dir') or {}, _shot_dur(pid, key) or 3.0)
    P = X['PS'].paths(p, key)
    plate = None
    if os.path.isfile(P['plate']):
        im, _, ox, oy = R.cover(Image.open(P['plate']).convert('RGB'), W, H)
        plate = im.crop((-ox, -oy, -ox + W, -oy + H))
    pose = PU.sample(A, max(0.0, min(float(t), A['dur'])))
    if pp.get('sheet_pose'):
        pose.update(_face_override(pp, pd))
    if mouth in ('open', 'smile', 'snarl', 'shut'):          # 1.5.1: try the mouth in the puppet window
        pose = dict(pose)
        pose['face:mouth'] = {'open': 'v_D', 'smile': 'smile', 'snarl': 'teeth', 'shut': 'rest'}[mouth]
        pose['jaw'] = 1.0 if mouth == 'open' else 0.0
    img = PU.render_still(pp, pose, (W, H), plate)
    buf = io.BytesIO()
    img.convert('RGB').save(buf, 'JPEG', quality=85)
    return buf.getvalue()
