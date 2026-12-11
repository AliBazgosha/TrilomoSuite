"""Trilomo Studio - phase 6: native render engine (no Adobe needed)

EDL (cut.json) -> MP4 with ffmpeg:
  1. every shot -> its own clip (Ken Burns / pan / punch / shake / parallax from the Photoshop cut-outs, transition-in,
     colour grade, vignette). Cached: changing one shot re-renders only that shot.
  2. audio: voice + SFX + meme audio + music (ducked under the voice) -> measured -> exact -14 LUFS (two-pass loudnorm)
  3. compose: memes / reactions (green-screen keyed), Lumo PNG sequence (alpha) from the built-in Lumo engine, word captions (ASS)
Preview = 540x960 fast; final = 1080x1920 (or 1920x1080 for long-form) H.264 + AAC, faststart.
"""
import os, re, json, time, glob, shutil, hashlib, subprocess, threading
from uuid import uuid4
import brand_grade

X = {}
RV = 'r5'
IMG = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff')
VID = ('.mp4', '.mov', '.m4v', '.mkv', '.webm', '.avi', '.gif')
GRADE = {
    'none': '',
    'warm': 'colorbalance=rs=0.05:gs=0.01:bs=-0.05:rm=0.03:bm=-0.03,eq=saturation=1.1:contrast=1.04',
    'teal': 'colorbalance=rs=-0.04:bs=0.05:rh=0.05:bh=-0.03,eq=saturation=1.06:contrast=1.06',
    'punchy': 'eq=contrast=1.12:saturation=1.28:brightness=0.01',
    'vintage': 'curves=preset=vintage,eq=saturation=0.85',
    'bw': 'hue=s=0,eq=contrast=1.12',
    'dark': 'eq=brightness=-0.05:contrast=1.1:saturation=0.95',
}
_ff = {'exe': None, 'probe': None, 'filters': None}


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('native', *a)


def _on_camera():
    """1.7: Lumo is the narrator inside the picture - the overlay/hand compositing is only for the old mode."""
    try:
        cut = X.get('CUT')
        return bool(cut and cut.on_camera())
    except Exception:
        return False


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return 0


def ffmpeg():
    c = (X['cfg']().get('ffmpeg_exe') or '').strip()
    if c and os.path.isfile(c):
        return c
    if _ff['exe'] and os.path.isfile(_ff['exe']):
        return _ff['exe']
    cands = []
    md = X['memevault_dir']() if X.get('memevault_dir') else ''
    if md:
        cands += [os.path.join(md, 'bin', 'ffmpeg.exe'), os.path.join(md, 'bin', 'ffmpeg')]
    try:
        import imageio_ffmpeg
        cands.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    cands.append(shutil.which('ffmpeg'))
    for x in cands:
        if x and os.path.isfile(x):
            _ff['exe'] = x
            return x
    return None


def ffprobe():
    f = ffmpeg()
    if not f:
        return None
    d, n = os.path.split(f)
    p = os.path.join(d, n.replace('ffmpeg', 'ffprobe'))
    return p if os.path.isfile(p) else shutil.which('ffprobe')


def has_filter(name):
    if _ff['filters'] is None:
        try:
            r = subprocess.run([ffmpeg(), '-hide_banner', '-filters'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
                               creationflags=0x08000000 if X['win'] else 0)
            _ff['filters'] = set(re.findall(r'^\s*\S+\s+(\w+)\s', r.stdout.decode('utf-8', 'replace'), re.M))
        except Exception:
            _ff['filters'] = set()
    return name in _ff['filters']


def run(args, cwd=None, dur=0, prog=None, job=None, timeout=3600):
    """ffmpeg with -progress -> prog(0..1); raises with the last stderr lines"""
    args = [ffmpeg(), '-hide_banner', '-nostdin', '-y'] + args
    if dur and prog:
        args[4:4] = ['-progress', 'pipe:1', '-nostats']
    pr = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          creationflags=0x08000000 if X['win'] else 0)
    if job is not None:
        job['_p'] = pr
    err = []

    def rd():
        for ln in iter(pr.stderr.readline, b''):
            err.append(ln.decode('utf-8', 'replace').rstrip())
            del err[:-40]
    th = threading.Thread(target=rd, daemon=True)
    th.start()
    t0 = time.time()
    for ln in iter(pr.stdout.readline, b''):
        m = re.match(rb'out_time_(?:us|ms)=(\d+)', ln)
        if m and dur and prog:
            prog(min(1.0, int(m.group(1)) / 1e6 / dur))
        if time.time() - t0 > timeout:
            pr.kill()
    rc = pr.wait()
    th.join(2)
    if job is not None:
        job.pop('_p', None)
        if job.get('cancel'):
            raise RuntimeError('CANCEL')
    if rc != 0:
        raise RuntimeError('ffmpeg: ' + ' | '.join([e for e in err if e.strip()][-6:])[-900:])


def probe(path):
    pp = ffprobe()
    if not pp or not path or not os.path.isfile(path):
        return {}
    try:
        r = subprocess.run([pp, '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height,r_frame_rate,codec_name',
                            '-of', 'json', path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
                           creationflags=0x08000000 if X['win'] else 0)
        j = json.loads(r.stdout.decode() or '{}')
        v = next((s for s in j.get('streams') or [] if s.get('codec_type') == 'video'), {})
        a = next((s for s in j.get('streams') or [] if s.get('codec_type') == 'audio'), None)
        fr = v.get('r_frame_rate') or '0/1'
        n, d = (fr.split('/') + ['1'])[:2]
        return {'dur': float((j.get('format') or {}).get('duration') or 0), 'w': v.get('width'), 'h': v.get('height'),
                'fps': round(float(n) / float(d or 1), 3) if float(d or 1) else 0, 'vcodec': v.get('codec_name'),
                'audio': a is not None, 'acodec': (a or {}).get('codec_name')}
    except Exception:
        return {}


# ================================================================ 1. shots
def _E(P):
    return '(({P})*({P})*(3-2*({P})))'.format(P=P)


def _grade_filter(shot, cache):
    if shot.get('grade') == brand_grade.PRESET:
        return brand_grade.ff_filter(cache, shot.get('grade_strength'))
    value = GRADE.get(shot.get('grade') or 'none', '')
    return value if not value.startswith('curves') or has_filter('curves') else ''


def _shot_graph(s, W, H, fps, N, q, kind, cache=None):
    """-> (inputs, filter, out_label)"""
    D = N / float(fps)
    up = 2.0 if q == 'final' else 1.5
    W2, H2 = int(W * up) // 2 * 2, int(H * up) // 2 * 2
    P = 'min(1,on/%d)' % max(1, N - 1)
    E = _E(P) if s.get('ease') != 'linear' else P
    if s.get('ease') == 'fast':
        E = '(1-pow(1-%s,3))' % P
    Z = max(1.0, float(s.get('zoom') or 1.15))
    mv = s.get('move') or 'in'
    if mv in ('left', 'right', 'up', 'down', 'shake'):
        Z = max(Z, 1.12)
    zexp = {'in': '1+%.4f*%s' % (Z - 1, E), 'out': '%.4f-%.4f*%s' % (Z, Z - 1, E), 'still': '1.03+0.02*%s' % E,
            'punch': '1+%.4f*min(1,on/5)+0.02*%s' % (Z - 1, E)}.get(mv, '%.4f' % Z)
    tr = s.get('trans') or 'cut'
    if tr == 'zoom':
        zexp = '(%s)*(1+0.28*pow(max(0,1-on/8),2))' % zexp
    fx, fy = float(s.get('fx', .5)), float(s.get('fy', .45))
    cx = '%.4f*iw-iw/zoom/2' % fx
    cy = '%.4f*ih-ih/zoom/2' % fy
    xm, ym = 'iw-iw/zoom', 'ih-ih/zoom'
    xexp = {'left': '(%s)*(1-%s)' % (xm, E), 'right': '(%s)*%s' % (xm, E)}.get(mv, cx)
    yexp = {'up': '(%s)*(1-%s)' % (ym, E), 'down': '(%s)*%s' % (ym, E)}.get(mv, cy)
    if mv == 'shake' or float(s.get('shake') or 0) > 0:
        A = 6 + 26 * float(s.get('shake') or 0.5)
        xexp = '(%s)+%.1f*sin(on*1.7)+%.1f*sin(on*3.3)' % (xexp, A, A / 2)
        yexp = '(%s)+%.1f*cos(on*2.1)' % (yexp, A * 0.7)
    if tr == 'whip':
        xexp = '(%s)+iw/zoom*0.55*pow(max(0,1-on/6),2)' % xexp
    xexp = 'max(0,min(%s,%s))' % (xm, xexp)
    yexp = 'max(0,min(%s,%s))' % (ym, yexp)
    post = []
    g = _grade_filter(s, cache)
    if g:
        post.append(g)
    if s.get('grade') != brand_grade.PRESET and float(s.get('vig') or 0) > 0:
        post.append('vignette=angle=%.3f' % (0.25 + 0.55 * float(s['vig'])))
    if tr == 'flash':
        post.append('fade=t=in:st=0:d=0.18:color=white')
    elif tr == 'fade':
        post.append('fade=t=in:st=0:d=0.3')
    elif tr == 'whip':
        post.append("boxblur=luma_radius=%d:luma_power=1:enable='lte(n,5)'" % (24 if q == 'final' else 12))
    elif tr == 'glitch' and has_filter('rgbashift'):
        post.append("rgbashift=rh=-16:bh=16:enable='lte(n,6)',noise=alls=40:allf=t:enable='lte(n,6)'")
    post.append('format=yuv420p')
    zp = "zoompan=z='%s':x='%s':y='%s':d=1:s=%dx%d:fps=%s" % (zexp, xexp, yexp, W, H, fps)
    cover = 'scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1' % (W2, H2, W2, H2)
    src = s.get('src') or ''
    if kind == 'parallax':
        dirn = -1 if (s.get('n', 1) % 2) else 1
        bgz = "zoompan=z='1+0.08*%s':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=%dx%d:fps=%s" % (E, W, H, fps)
        Et = _E('min(1,t/%.4f)' % D)
        fg = 'scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,format=rgba,scale=%d:-2' % (W, H, W, H, int(W * 1.07) // 2 * 2)
        inputs = ['-loop', '1', '-framerate', str(fps), '-i', s['plate'], '-loop', '1', '-framerate', str(fps), '-i', s['subject']]
        f = "[0:v]%s,%s[bg];[1:v]%s[fg];[bg][fg]overlay=x='(W-w)/2+%d*%.1f*%s':y='(H-h)/2+%.1f*%s':format=auto,%s[v]" % (
            cover, bgz, fg, dirn, W * 0.035, Et, H * 0.012, Et, ','.join(post))
        return inputs, f, '[v]'
    if kind == 'video':
        sp = float(s.get('speed') or 1)
        inputs = ['-stream_loop', '-1', '-ss', '%.3f' % float(s.get('vin') or 0), '-i', src]
        cover1 = 'scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1' % (int(W * 1.25) // 2 * 2, int(H * 1.25) // 2 * 2, int(W * 1.25) // 2 * 2, int(H * 1.25) // 2 * 2)
        f = '[0:v]setpts=(PTS-STARTPTS)/%.3f,fps=%s,%s,%s,%s[v]' % (sp, fps, cover1, zp, ','.join(post))
        return inputs, f, '[v]'
    if kind == 'missing':
        inputs = ['-f', 'lavfi', '-i', 'color=c=0x1b1724:s=%dx%d:r=%s' % (W, H, fps)]
        f = "[0:v]drawbox=x=%d:y=%d:w=%d:h=%d:color=0xF2A33A@0.5:t=6,drawgrid=w=%d:h=%d:t=1:c=white@0.06,format=yuv420p[v]" % (
            W // 8, H // 3, W * 3 // 4, H // 3, W // 12, W // 12)
        return inputs, f, '[v]'
    inputs = ['-loop', '1', '-framerate', str(fps), '-i', src]
    f = '[0:v]%s,%s,%s[v]' % (cover, zp, ','.join(post))
    return inputs, f, '[v]'


def shot_kind(s):
    src = s.get('src') or ''
    if s.get('scene'):
        return 'scene'
    if s.get('rig') and os.path.isfile(s['rig']):                 # 1.1: live layers (rig.json from live.py)
        return 'rig'
    if s.get('move') == 'parallax' and s.get('subject') and s.get('plate') and os.path.isfile(s['subject']) and os.path.isfile(s['plate']):
        return 'parallax'
    if not src or not os.path.isfile(src):
        return 'missing'
    return 'video' if src.lower().endswith(VID) else 'image'


def shot_key(s, W, H, fps, N, q):
    kind = shot_kind(s)
    keys = ('move', 'zoom', 'fx', 'fy', 'ease', 'trans', 'grade', 'grade_strength', 'vig', 'shake', 'speed', 'vin', 'n')
    if kind == 'rig':
        keys = keys + ('rig', 'rig_mt', 'rig_talk', 'rig_limbs', 'rig_strength', 'start')
        ws = [(w.get('t'), w.get('text')) for w in s.get('rig_words') or []]
        keys_x = [ws, s.get('rig_voice') if s.get('rig_talk') else '', _mt(s.get('rig_voice')) if s.get('rig_talk') else 0]
    else:
        keys_x = []
    blob = json.dumps([RV, kind, W, H, fps, N, q, {k: s.get(k) for k in keys}, keys_x, s.get('src'), _mt(s.get('src')),
                       s.get('subject') if kind == 'parallax' else '', _mt(s.get('subject')) if kind == 'parallax' else 0,
                       _mt(s.get('plate')) if kind == 'parallax' else 0], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:16], kind


def shot_requirements(board, prepared=None):
    from core.shorts_direction import poses
    out = {}
    for index, shot in enumerate(board or [], 1):
        try:
            key = 'shot_%02d' % int(shot.get('n') or index)
        except (ValueError, TypeError):
            continue
        out[key] = {'actor': shot.get('uses_character') is True or bool(shot.get('separate')),
                    'maps': bool(shot.get('map_plan')), 'scene': 'map_plan' in shot or bool(shot.get('actors') or shot.get('depth_planes')),
                    'multiplane': bool(shot.get('depth_planes')),
                    'poses': len(poses(shot)) if shot.get('look_prompt') else 0,
                    'duration': shot.get('seconds') if 'map_plan' in shot else None,
                    'layers': sum(isinstance(layer, dict) and layer.get('role') != 'background' and bool(layer.get('description'))
                                  for layer in (shot.get('environment_layers') or []))}
        planned = (prepared or {}).get(key)
        if planned is not None:
            multiplane = bool(planned.get('depth_planes'))
            out[key].update(maps=bool(planned.get('map_plan')), multiplane=multiplane,
                            scene=out[key]['scene'] or multiplane,
                            poses=len(planned.get('poses') or []), layers=2 if multiplane else planned.get('required_layers', 0))
    return out


def animation_problem(shot, requirement=None):
    requirement = requirement or {}
    kind = shot_kind(shot)
    if kind == 'missing':
        return 'تصویر شات پیدا نشد'
    if kind == 'scene':
        from shot_scene import Scene
        try:
            scene = Scene(shot['scene'], 32, 32)
            if requirement.get('actor') and not scene.data.get('actors'):
                return 'کات‌اوت شخصیت در صحنه وجود ندارد'
            if requirement.get('multiplane') and not scene.data.get('multiplane'):
                return 'سه عمق صحنه هنوز ساخته نشده‌اند'
            if len(scene.data.get('layers') or []) < requirement.get('layers', 0):
                return 'لایه‌های درخواستی صحنه کامل نیستند'
            if requirement.get('maps') and not scene.data.get('surface_maps'):
                return 'مپ‌های متریال این شات هنوز آماده نیستند'
            actors = scene.data.get('actors') or []
            if requirement.get('poses') and (not actors or
                    (not actors[0].get('rig_actor') and len(actors[0].get('poses') or []) <= requirement['poses'])):
                return 'پوزهای تکمیلی این شات هنوز کامل نیستند'
        except (OSError, ValueError, TypeError, KeyError) as error:
            return 'دارایی صحنه نامعتبر است: %s' % error
    elif requirement.get('layers') or requirement.get('scene'):
        return 'صحنهٔ لایه‌دار هنوز آماده نیست'
    elif requirement.get('actor') and kind != 'rig':
        return 'انیمیشن شخصیت هنوز آماده نیست'
    return ''


def scene_cache_key(s, scene, width, height, fps, frames, quality):
    keys = ('scene', 'scene_project', 'key', 'start', 'end', 'vin', 'speed', 'rig_mt', 'scene_timing',
            'rig_talk', 'rig_voice', 'rig_words', 'grade', 'grade_strength', 'vig', 'trans')
    signature = [RV, _mt(s['scene']), scene.sources, width, height, fps, frames, quality,
                 quality == 'final' or s.get('scene_light_preview', True),
                 {key: s.get(key) for key in keys}, _mt(s.get('rig_voice'))]
    return hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()[:20]


def animation_plan(pid, project, edl, preview_light=True):
    from shot_scene import location, Scene
    cut = X['CUT']
    board = cut.ctx_of(pid)['board'] if hasattr(cut, 'ctx_of') else []
    width, height, fps = int(edl['w']), int(edl['h']), int(edl.get('fps') or 30)
    live = X.get('LIVE')
    plan = live.plan(pid) if live and board else None
    prepared = {shot['key']: shot for shot in plan['shots']} if plan else {}
    rules = shot_requirements(board, prepared)
    shots = []
    for index, original in enumerate(edl['shots']):
        shot = dict(original)
        path = location(project, shot['key'])
        if os.path.isfile(path):
            shot.update(scene=path, scene_project=os.fspath(project), scene_light_preview=preview_light)
        if live:
            shot.update(live.shot_extra(project, shot, edl))
        requirement = rules.get(shot['key'])
        if requirement and requirement.get('duration'):
            shot['scene_timing'] = requirement['duration']
        shot['problem'] = animation_problem(shot, requirement)
        planned = prepared.get(shot['key'])
        if not shot['problem'] and planned and planned.get('sheet_rig'):
            if not live.sheet_current(plan, planned):
                shot['problem'] = 'ریگ پوز تأییدشدهٔ شیت برای این شات آماده نیست؛ ساخت لایه‌ها را اجرا کن.'
        if not shot['problem'] and requirement and requirement.get('scene') and live:
            if shot['key'] not in prepared or not live.scene_ready(project, prepared[shot['key']]):
                shot['problem'] = 'رفرنس، پوزها یا لایه‌های صحنه تغییر کرده‌اند؛ لایه‌ها را دوباره بساز'
        start = round(shot['start'] * fps)
        end = round((edl['shots'][index + 1]['start'] if index + 1 < len(edl['shots']) else edl['dur']) * fps)
        shot.update(segment=str(shot.get('id') or 's%d' % (index + 1)), frame_start=start, frame_end=end)
        count = max(1, end - start)
        if shot.get('scene') and not shot['problem']:
            signature = scene_cache_key(shot, Scene(path, 32, 32), width, height, fps, count, 'final')
        else:
            signature = shot_key(shot, width, height, fps, count, 'final')[0]
        shot['token'] = [shot['segment'], shot['key'], start, end, signature, requirement]
        if end <= start:
            shot['problem'] = 'طول قطعه در تایم‌لاین صفر است'
        shots.append(shot)
    return shots


def animation_manifest(project):
    return os.path.join(project, '08_premiere', 'native', 'animation.json')


def animation_clips(pid, project, edl, plan=None):
    plan = animation_plan(pid, project, edl) if plan is None else plan
    try:
        with open(animation_manifest(project), encoding='utf-8') as stream:
            manifest = json.load(stream)
    except (OSError, ValueError):
        manifest = {}
    records = {item['token'][0]: item for item in manifest.get('clips', [])
               if isinstance(item, dict) and {'token', 'path', 'size', 'mtime'} <= item.keys()
               and isinstance(item['token'], list) and item['token'] and isinstance(item['token'][0], str)}
    for shot in plan:
        shot['live_clip'] = ''
        if shot['problem']:
            continue
        record = records.get(shot['segment'], {})
        path = record.get('path')
        if record.get('token') == shot['token'] and isinstance(path, str) and _mt(path) == record['mtime']:
            try:
                if os.path.getsize(path) == record['size']:
                    shot['live_clip'] = path
            except OSError:
                pass
    return plan


def render_shot(s, W, H, fps, N, q, cache, job=None):
    if s.get('scene'):
        import shot_scene
        from rig import FF
        FF['exe'] = ffmpeg()
        scene = shot_scene.Scene(s['scene'], W, H)
        rig_actor = any(actor.get('rig_actor') for actor in scene.data.get('actors', []))
        key = scene_cache_key(s, scene, W, H, fps, N, q)
        out = os.path.join(cache, 'scene_' + key + '.mp4')
        if os.path.isfile(out) and os.path.getsize(out) > 1000:
            return out, True
        actor_frame = None
        if rig_actor and s.get('scene_project') and X.get('LIVE'):
            actor_ids = [actor['id'] for actor in scene.data['actors'] if actor.get('id')]
            actor_frame = X['LIVE'].scene_actor(s['scene_project'], s['key'], W, H, N / float(fps), fps, s.get('rig_voice') or '',
                                               s.get('rig_words'), s.get('start') or 0, s.get('rig_talk'), actor_ids=actor_ids)
        raw = out + '.raw.mp4'
        speed = s.get('speed') or 1
        offset = s.get('vin') or 0
        if not offset and speed == 1 and s.get('scene_timing') and N > 1:
            speed = float(s['scene_timing']) * fps / N
        shot_scene.render(s['scene'], raw, W, H, fps, N, q, enabled=s.get('scene_light_preview', True),
                          cancelled=lambda: bool((job or {}).get('cancel')), actor_frame=actor_frame,
                          offset=offset, speed=speed)
        return _finish_shot(s, fps, N, q, raw, out, job), False
    k, kind = shot_key(s, W, H, fps, N, q)
    out = os.path.join(cache, '%s_%s.mp4' % (q, k))
    if os.path.isfile(out) and os.path.getsize(out) > 1000:
        return out, True
    if kind == 'rig':
        return _render_rig(s, W, H, fps, N, q, out, job), False
    inputs, f, lab = _shot_graph(s, W, H, fps, N, q, kind, cache)
    enc = ['-c:v', 'libx264', '-preset', 'veryfast' if q == 'final' else 'ultrafast', '-crf', '17' if q == 'final' else '27',
           '-pix_fmt', 'yuv420p', '-r', str(fps), '-g', str(fps), '-bf', '0', '-video_track_timescale', '15360']
    tmp = out + '.part.mp4'
    run(inputs + ['-filter_complex', f, '-map', lab, '-frames:v', str(N), '-an'] + enc + [tmp], job=job)
    os.replace(tmp, out)
    return out, False


def _post(s, q, cache=None):
    post = []
    g = _grade_filter(s, cache)
    if g:
        post.append(g)
    if s.get('grade') != brand_grade.PRESET and float(s.get('vig') or 0) > 0:
        post.append('vignette=angle=%.3f' % (0.25 + 0.55 * float(s['vig'])))
    tr = s.get('trans') or 'cut'
    if tr == 'flash':
        post.append('fade=t=in:st=0:d=0.18:color=white')
    elif tr == 'fade':
        post.append('fade=t=in:st=0:d=0.3')
    elif tr in ('whip', 'zoom'):
        post.append("boxblur=luma_radius=%d:luma_power=1:enable='lte(n,5)'" % (24 if q == 'final' else 12))
    elif tr == 'glitch' and has_filter('rgbashift'):
        post.append("rgbashift=rh=-16:bh=16:enable='lte(n,6)',noise=alls=40:allf=t:enable='lte(n,6)'")
    return post


def _render_rig(s, W, H, fps, N, q, out, job=None):
    """1.1: the living shot (plate loop + subject + face stickers) drawn by live.py / rig.py, then grade / vignette / transition"""
    raw = out + '.rig.mp4'
    X['LIVE'].R.FF['exe'] = ffmpeg()
    X['LIVE'].render_rig(s, raw, W, H, fps, N, q)
    return _finish_shot(s, fps, N, q, raw, out, job)


def _finish_shot(s, fps, N, q, raw, out, job=None):
    post = _post(s, q, os.path.dirname(out))
    if not post:
        os.replace(raw, out)
        return out
    enc = ['-c:v', 'libx264', '-preset', 'veryfast' if q == 'final' else 'ultrafast', '-crf', '17' if q == 'final' else '27',
           '-pix_fmt', 'yuv420p', '-r', str(fps), '-g', str(fps), '-bf', '0', '-video_track_timescale', '15360']
    tmp = out + '.part.mp4'
    run(['-i', raw, '-filter_complex', '[0:v]%s,format=yuv420p[v]' % ','.join(post), '-map', '[v]', '-frames:v', str(N), '-an'] + enc + [tmp], job=job)
    os.replace(tmp, out)
    try:
        os.remove(raw)
    except OSError:
        pass
    return out


# ================================================================ 2. captions (ASS)
def _ass_col(hx, a=0):
    hx = hx.lstrip('#')
    return '&H%02X%s%s%s' % (a, hx[4:6], hx[2:4], hx[0:2])


def _ass_t(t):
    t = max(0, t)
    return '%d:%02d:%05.2f' % (int(t // 3600), int(t % 3600 // 60), t % 60)


def _ass_txt(s):
    return str(s).replace('\\', '').replace('{', '(').replace('}', ')').replace('\n', ' ')


def default_font():
    return 'Arial Black' if X['win'] else 'DejaVu Sans'


def ass(edl, W, H):
    cap = edl['cap']
    font = cap.get('font') or default_font()
    fs = int(cap['size'] * H)
    k = H / 1920.0
    ol = max(0, cap['stroke'] * k * (W / 1080.0 if W < H else 1))
    head = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: %d' % W, 'PlayResY: %d' % H, 'WrapStyle: 2', 'ScaledBorderAndShadow: yes', '',
            '[V4+ Styles]',
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
            'Style: Cap,%s,%d,%s,%s,&H00000000,&H7F000000,-1,0,0,0,100,100,1,0,1,%.1f,%.1f,5,20,20,20,1' % (
                font, fs, _ass_col(cap['color']), _ass_col(cap['hl']), ol, 2.5 * k),
            'Style: Title,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H7F000000,-1,0,0,0,100,100,1,0,1,%.1f,%.1f,5,20,20,20,1' % (
                font, int(fs * 0.8), ol, 2 * k),
            '', '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    ev = []
    X0, Y0 = W // 2, int(cap['y'] * H)
    hl = _ass_col(cap['hl'])
    words = cap['words']
    up = (lambda s: s.upper()) if cap.get('upper', True) else (lambda s: s)
    pop = cap.get('pop', True)
    if cap['mode'] == 'word':
        for i, w in enumerate(words):
            nxt = words[i + 1]['t'] if i + 1 < len(words) else w['e'] + 0.4
            e = min(nxt, w['e'] + 0.35) if nxt > w['t'] + 0.05 else w['t'] + 0.08
            txt = _ass_txt(up(w['w'].strip(' ,.;:"')))
            if not txt:
                continue
            st = '\\an5\\pos(%d,%d)' % (X0, Y0)
            if pop:
                big = 118 if w.get('em') else 106
                st += '\\fscx78\\fscy78\\t(0,70,\\fscx%d\\fscy%d)\\t(70,150,\\fscx100\\fscy100)' % (big, big)
            if w.get('em'):
                st += '\\c%s' % hl
            ev.append('Dialogue: 1,%s,%s,Cap,,0,0,0,,{%s}%s' % (_ass_t(w['t']), _ass_t(e), st, txt))
    elif cap['mode'] == 'phrase':
        groups, cur = [], []
        for w in words:
            if cur and (len(cur) >= 3 or w['t'] - cur[-1]['e'] > 0.35):
                groups.append(cur); cur = []
            cur.append(w)
        if cur:
            groups.append(cur)
        for gi, g in enumerate(groups):
            gend = min(g[-1]['e'] + 0.3, groups[gi + 1][0]['t']) if gi + 1 < len(groups) else g[-1]['e'] + 0.4
            for i, w in enumerate(g):
                e = g[i + 1]['t'] if i + 1 < len(g) else gend
                parts = []
                for j, x in enumerate(g):
                    t = _ass_txt(up(x['w'].strip(' ,.;:"')))
                    parts.append(('{\\c%s\\fscx112\\fscy112}%s{\\r}' % (hl, t)) if j == i else t)
                ev.append('Dialogue: 1,%s,%s,Cap,,0,0,0,,{\\an5\\pos(%d,%d)}%s' % (_ass_t(w['t']), _ass_t(max(e, w['t'] + 0.06)), X0, Y0, ' '.join(parts)))
    for o in edl['ov']:
        if o['kind'] == 'text' and (o.get('text') or '').strip():
            x, y = _pos_xy(o['pos'], W, H)
            ev.append('Dialogue: 2,%s,%s,Title,,0,0,0,,{\\an5\\pos(%d,%d)\\fad(120,120)}%s' % (
                _ass_t(o['t']), _ass_t(o['t'] + o['d']), x, y, _ass_txt(o['text'])))
    return '\n'.join(head + ev) + '\n'


def _pos_xy(pos, W, H):
    return {'center': (W // 2, int(H * 0.42)), 'top': (W // 2, int(H * 0.16)), 'bottom': (W // 2, int(H * 0.82)),
            'tl': (W // 4, int(H * 0.16)), 'tr': (W * 3 // 4, int(H * 0.16)), 'bl': (W // 4, int(H * 0.82)),
            'br': (W * 3 // 4, int(H * 0.82)), 'full': (W // 2, H // 2)}.get(pos, (W // 2, H // 2))


# ================================================================ 3. audio
def _cover_windows(edl):
    """1.5.11: the time windows of the Narrator's 'cover' hand cues -> [(start, end)]"""
    return [(float(h['t']), float(h['t'] + h['d'])) for h in (edl.get('hand') or {}).get('cues', [])
            if (h.get('v') or '') == 'cover']


def audio_mix(edl, work, dur, job=None):
    """voice + sfx + meme audio + ducked music -> mix.wav (not normalised) ; -> (path, loudnorm measure dict)"""
    ins, fl, labs = [], [], []
    k = 0
    v = edl['voice'].get('path')
    # 1.5.11: the Narrator's edit weapon - when the hand 'cover' presses on Lumo's mouth,
    # his voice dies mid-word: duck the whole voice track over the cue window.
    cover_windows = _cover_windows(edl)
    if v and os.path.isfile(v):
        ins += ['-i', v]
        chain = '[%d:a]aresample=48000,aformat=channel_layouts=stereo,volume=%.1fdB' % (k, edl['voice'].get('gain', 0))
        if cover_windows:                                       # 1.5.11: his voice dies while the hand covers his mouth
            parts = []
            for a, b in cover_windows:
                a = max(0.0, a); b = max(0.0, b)
                parts.append("if(between(t,%.3f,%.3f),0.08,1)" % (a + 0.05, b - 0.05))
            chain += ",volume='%s':eval=frame" % '*'.join(parts)
        fl.append(chain + '[va]')
        k += 1
        vlab = '[va]'
    else:
        ins += ['-f', 'lavfi', '-t', '%.3f' % dur, '-i', 'anullsrc=r=48000:cl=stereo']
        fl.append('[%d:a]anull[va]' % k)
        k += 1
        vlab = '[va]'
    mu = edl.get('music') or {}
    MU = X.get('MUSIC')
    msegs = MU.segs_of(edl) if MU else []
    duck = bool(msegs and mu.get('duck', True)) if MU else bool(mu.get('path') and os.path.isfile(mu['path']) and mu.get('duck', True))
    if duck:
        fl.append('[va]asplit=2[va1][vsc]')
        labs.append('[va1]')
    else:
        labs.append(vlab)
    for x in edl['sfx']:
        if not os.path.isfile(x['path']) or x['t'] >= dur:
            continue
        ins += ['-i', x['path']]
        ms = int(x['t'] * 1000)
        tr = ',atrim=0:%.3f' % x['d'] if x.get('d') else ''
        fl.append('[%d:a]aresample=48000,aformat=channel_layouts=stereo%s,volume=%.1fdB,adelay=%d|%d[s%d]' % (k, tr, x['gain'], ms, ms, k))
        labs.append('[s%d]' % k)
        k += 1
    for o in edl['ov']:
        if o['kind'] != 'video' or not o.get('audio') or not os.path.isfile(o.get('path') or ''):
            continue
        if not probe(o['path']).get('audio'):
            continue
        ins += ['-ss', '%.3f' % o.get('vin', 0), '-t', '%.3f' % o['d'], '-i', o['path']]
        ms = int(o['t'] * 1000)
        fl.append('[%d:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=out:st=%.3f:d=0.15,volume=%.1fdB,adelay=%d|%d[m%d]' % (
            k, max(0, o['d'] - 0.15), o.get('gain', -6), ms, ms, k))
        labs.append('[m%d]' % k)
        k += 1
    if MU and msegs:                                     # 1.2: Audio Library tracks with timed changes (crossfade / dip / hit)
        mi, mf, lab, k = MU.ff_music(msegs, k, dur)
        if lab:
            ins += mi
            fl += mf
            fl.append('%s[vsc]sidechaincompress=threshold=0.04:ratio=8:attack=15:release=350[mu]' % lab if duck else '%sanull[mu]' % lab)
            labs.append('[mu]')
        elif duck:
            fl.append('[vsc]anullsink')
    elif mu.get('path') and os.path.isfile(mu['path']):
        ins += ['-stream_loop', '-1', '-i', mu['path']]
        fl.append('[%d:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:%.3f,afade=t=out:st=%.3f:d=1.2,volume=%.1fdB[mu0]' % (
            k, dur, max(0, dur - 1.2), mu.get('gain', -20)))
        if duck:
            fl.append('[mu0][vsc]sidechaincompress=threshold=0.04:ratio=8:attack=15:release=350[mu]')
        else:
            fl.append('[mu0]anull[mu]')
        labs.append('[mu]')
        k += 1
    fl.append('%samix=inputs=%d:normalize=0:dropout_transition=0,atrim=0:%.3f,apad=whole_dur=%.3f[out]' % (''.join(labs), len(labs), dur, dur))
    out = os.path.join(work, 'mix.wav')
    run(ins + ['-filter_complex', ';'.join(fl), '-map', '[out]', '-c:a', 'pcm_s16le', '-ar', '48000', out], cwd=work, job=job)
    meas = measure_loud(out, json_mode=True)
    return out, meas


def measure_loud(path, json_mode=False):
    """loudnorm analysis (json) -> {input_i, input_tp, input_lra, input_thresh, target_offset}"""
    try:
        r = subprocess.run([ffmpeg(), '-hide_banner', '-nostdin', '-i', path, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600, creationflags=0x08000000 if X['win'] else 0)
        txt = r.stderr.decode('utf-8', 'replace')
        j = json.loads(txt[txt.rfind('{'):txt.rfind('}') + 1])
        return j
    except Exception as e:
        log('loudness measure failed', repr(e))
        return {}


# ================================================================ 4. compose
def lumo_seq(edl, p):
    d = os.path.join(p, '06_mascot', 'render', 'png')
    if _on_camera():            # 1.7: he is drawn inside the shots; there is no overlay sequence to composite
        return ''
    if edl['lumo'].get('on', True) and os.path.isfile(os.path.join(d, 'mascot_00000.png')):
        return os.path.join(d, 'mascot_%05d.png')
    return ''


def render(pid, q='preview', job=None):
    """-> {'ok', 'out', 'secs', 'cached'}"""
    animation_only = q == 'animation'
    if animation_only:
        q = 'final'
    cut = X['CUT']
    edl, p = cut.load(pid)
    if not ffmpeg():
        raise RuntimeError('NOFFMPEG')
    if not edl['shots']:
        raise RuntimeError('NOSHOTS')
    fps = int(edl.get('fps') or 30)
    W0, H0 = int(edl['w']), int(edl['h'])
    W, H = (W0, H0) if q == 'final' else ((W0 // 2) // 2 * 2, (H0 // 2) // 2 * 2)
    nd = cut.ndir(p)
    cache = os.path.join(nd, 'cache')
    work = os.path.join(nd, 'work_' + q)
    os.makedirs(cache, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    dur = float(edl['dur'])
    t0 = time.time()
    job = job if job is not None else {}

    def say(m, pct):
        job['msg'], job['pct'] = m, int(pct)

    # 1. shots
    clips, reused = [], 0
    plan = animation_plan(pid, p, edl, bool(job.get('scene_light_preview', True)))
    if q == 'final':
        blocked = [f"{shot['key']}: {shot['problem']}" for shot in plan if shot['problem']]
        if blocked:
            raise RuntimeError('ANIMATION_NOT_READY: ' + '؛ '.join(blocked))
        animation_clips(pid, p, edl, plan)
    record = []
    folder = os.path.join(nd, 'animation', uuid4().hex) if q == 'final' else ''
    for i, s in enumerate(plan):
        if job.get('cancel'):
            raise RuntimeError('CANCEL')
        N = max(1, s['frame_end'] - s['frame_start'])
        say('شات %d از %d…' % (i + 1, len(edl['shots'])), 3 + 50 * i / len(edl['shots']))
        if s.get('rig'):
            say('شات %d از %d (زنده: پلک، دهان، نفس)…' % (i + 1, len(edl['shots'])), 3 + 50 * i / len(edl['shots']))
        try:
            c = s.get('live_clip')
            if c:
                hit = True
            else:
                c, hit = render_shot(s, W, H, fps, N, q, cache, job)
            if q == 'final':
                target = c
                if not s.get('live_clip'):
                    os.makedirs(folder, exist_ok=True)
                    target = os.path.join(folder, '%04d.mp4' % (i + 1))
                    shutil.copyfile(c, target)
                record.append({'token': s['token'], 'path': target, 'size': os.path.getsize(target), 'mtime': _mt(target)})
        except Exception as e:
            if q == 'final' or not s.get('rig') or s.get('scene'):
                raise
            log('rig shot failed -> plain shot', s.get('key'), repr(e))
            s = {k: v for k, v in s.items() if not k.startswith('rig')}
            c, hit = render_shot(s, W, H, fps, N, q, cache, job)
        reused += hit
        clips.append(c)
    if q == 'final':
        manifest = animation_manifest(p)
        temporary = os.path.join(nd, 'animation-' + uuid4().hex + '.tmp')
        with open(temporary, 'w', encoding='utf-8') as stream:
            json.dump({'clips': record}, stream, ensure_ascii=False)
        if job.get('cancel'):
            raise RuntimeError('CANCEL')
        os.replace(temporary, manifest)
    if animation_only:
        say('کلیپ‌های انیمیشن برای تدوین آماده‌اند.', 100)
        return {'ok': True, 'shots': len(clips), 'cached': reused}
    lst = os.path.join(work, 'shots.txt')
    open(lst, 'w', encoding='utf-8').write(''.join("file '%s'\n" % c.replace('\\', '/').replace("'", "'\\''") for c in clips))
    # 2. audio
    say('صدا: میکس راوی، افکت‌ها، میم‌ها و موسیقی…', 55)
    mix, meas = audio_mix(edl, work, dur, job)
    ln = 'loudnorm=I=-14:TP=-1.5:LRA=11'
    if meas.get('input_i') not in (None, '-inf') and meas.get('input_thresh') not in (None, '-inf'):
        ln += ':measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true' % (
            meas['input_i'], meas['input_tp'], meas['input_lra'], meas['input_thresh'], meas.get('target_offset', '0'))
    # 3. compose
    ins = ['-f', 'concat', '-safe', '0', '-i', 'shots.txt', '-i', 'mix.wav']
    fl = ['[0:v]setpts=PTS-STARTPTS,format=yuv420p[b0]']
    cur, k = '[b0]', 2
    for j, o in enumerate(edl['ov']):
        if o['kind'] == 'text' or not os.path.isfile(o.get('path') or ''):
            continue
        isvid = o['path'].lower().endswith(VID)
        if isvid:
            ins += ['-stream_loop', '-1', '-ss', '%.3f' % o.get('vin', 0), '-t', '%.3f' % o['d'], '-i', o['path']]
        else:
            ins += ['-loop', '1', '-framerate', str(fps), '-t', '%.3f' % o['d'], '-i', o['path']]
        ch = ['fps=%d' % fps]
        if o.get('green'):
            ch.append('colorkey=0x00FF00:0.32:0.12' if has_filter('colorkey') else 'null')
        if o['pos'] == 'full':
            ch.append('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d' % (W, H, W, H))
            ch.append('format=rgba')
        else:
            tw = int(W * o['scale']) // 2 * 2
            ch.append('format=rgba')
            if o['anim'] == 'pop':
                ch.append("scale=w='trunc(%d*min(1,0.55+0.45*min(1,t/0.16)+0.06*sin(min(1,t/0.3)*3.14159))/2)*2':h=-2:eval=frame" % tw)
            else:
                ch.append('scale=%d:-2' % tw)
        if o['anim'] in ('fade', 'pop', 'slide'):
            ch.append('fade=t=in:st=0:d=%.2f:alpha=1' % (0.12 if o['anim'] != 'fade' else 0.25))
        ch.append('fade=t=out:st=%.3f:d=0.12:alpha=1' % max(0, o['d'] - 0.12))
        ch.append('setpts=PTS-STARTPTS+%.3f/TB' % o['t'])
        fl.append('[%d:v]%s[o%d]' % (k, ','.join(ch), k))
        x, y = _ov_xy(o, W, H)
        fl.append("%s[o%d]overlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)':eof_action=pass:format=auto[b%d]" % (
            cur, k, x, y, o['t'], o['t'] + o['d'], k))
        cur = '[b%d]' % k
        k += 1
    ls = lumo_seq(edl, p)
    # 1.3.5: the Narrator's hand (photo cut-outs with a ready motion; carrying / pushing moves Lumo too)
    hands = []
    if (edl.get('hand') or {}).get('on', True) and not _on_camera():
        HD = X.get('HAND')
        for hq in (edl.get('hand') or {}).get('cues') or []:
            try:
                if HD and hq.get('v') in HD.catalog():
                    hands.append((hq, HD.layout(hq['v'], W, H, edl['lumo']['pos'], edl['lumo']['scale'], *HD.flags(hq))))
            except Exception as e:
                log('hand layout failed', hq.get('v'), repr(e))
    if ls:
        ins += ['-framerate', str(fps), '-start_number', '0', '-i', ls]
        lw = int(W * edl['lumo']['scale']) // 2 * 2
        fl.append('[%d:v]format=rgba,scale=%d:-2[lu]' % (k, lw))
        lx, ly = {'br': ('W-w*0.95', 'H-h*0.98'), 'bl': ('-w*0.05', 'H-h*0.98'), 'tr': ('W-w*0.95', 'H*0.06'), 'tl': ('-w*0.05', 'H*0.06'),
                  'bottom': ('(W-w)/2', 'H-h*0.98'), 'center': ('(W-w)/2', '(H-h)/2')}[edl['lumo']['pos']]
        for hq, L in hands:
            off = X['HAND'].lumo_offset(L, hq['t'], hq['d'])
            if off:
                lx, ly = '(%s)+%s' % (lx, off[0]), '(%s)+%s' % (ly, off[1])
        fl.append("%s[lu]overlay=x='%s':y='%s':eof_action=pass:format=auto[bl]" % (cur, lx, ly))
        cur = '[bl]'
        k += 1
    for j, (hq, L) in enumerate(hands):
        hi, ch, lab = X['HAND'].ff_input_chain(L, k, hq['t'], hq['d'], fps)
        ins += hi
        fl.append(ch)
        x, y = X['HAND'].ff_xy(L, hq['t'], hq['d'])
        fl.append("%s%soverlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)':eof_action=pass:format=auto[hb%d]" % (
            cur, lab, x, y, hq['t'], hq['t'] + hq['d'], j))
        cur = '[hb%d]' % j
        k += 1
    has_cap = edl['cap']['mode'] != 'off' and edl['cap']['words'] or any(o['kind'] == 'text' for o in edl['ov'])
    if has_cap and has_filter('subtitles'):
        open(os.path.join(work, 'cap.ass'), 'w', encoding='utf-8').write(ass(edl, W, H))
        fl.append('%ssubtitles=cap.ass,format=yuv420p[vout]' % cur)
    else:
        fl.append('%sformat=yuv420p[vout]' % cur)
    fl.append('[1:a]%s,aresample=48000[aout]' % ln)
    if q == 'final':
        enc = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k']
    else:
        enc = ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '30', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '96k']
    code = edl['pid'].split('_', 1)[0]
    if q == 'final':
        out = os.path.join(p, '10_export', '%s_native.mp4' % code)
        if os.path.isfile(out):
            os.replace(out, os.path.join(p, '10_export', '%s_native_%s.mp4' % (code, time.strftime('%Y%m%d_%H%M%S', time.localtime(_mt(out))))))
    else:
        out = os.path.join(nd, 'preview.mp4')
    tmp = os.path.join(work, 'out.part.mp4')
    say('ترکیب نهایی: میم‌ها، لومو، کپشن…', 62)
    run(ins + ['-filter_complex', ';'.join(fl), '-map', '[vout]', '-map', '[aout]', '-r', str(fps), '-t', '%.3f' % dur] + enc +
        ['-movflags', '+faststart', tmp], cwd=work, dur=dur, prog=lambda x: say('ترکیب نهایی… %d%%' % int(x * 100), 62 + 37 * x), job=job)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    os.replace(tmp, out)
    secs = round(time.time() - t0, 1)
    info = {'q': q, 'out': out, 'secs': secs, 'reused': reused, 'shots': len(clips), 'at': time.time(), 'rev': edl.get('rev'), 'lumo': bool(ls),
            'hand': len(hands),
            'w': W, 'h': H}
    json.dump(info, open(os.path.join(nd, 'last_%s.json' % q), 'w', encoding='utf-8'), ensure_ascii=False)
    _gc(cache, edl, fps, dur)
    return info


def _ov_xy(o, W, H):
    if o['pos'] == 'full':
        return '0', '0'
    m = 0.05
    xy = {'center': ('(W-w)/2', '(H-h)/2-H*0.06'), 'top': ('(W-w)/2', 'H*0.1'), 'bottom': ('(W-w)/2', 'H-h-H*0.2'),
          'tl': ('W*%.2f' % m, 'H*0.1'), 'tr': ('W-w-W*%.2f' % m, 'H*0.1'), 'bl': ('W*%.2f' % m, 'H-h-H*0.2'), 'br': ('W-w-W*%.2f' % m, 'H-h-H*0.2')}
    x, y = xy.get(o['pos'], xy['center'])
    if o['anim'] == 'slide':
        x = '(%s)+W*pow(max(0,1-(t-%.3f)/0.22),2)' % (x, o['t'])
    elif o['anim'] == 'shake':
        x = '(%s)+10*sin(t*40)' % x
        y = '(%s)+7*cos(t*33)' % y
    return x, y


def _gc(cache, edl, fps, dur):
    """keep the cache small: clips older than 3 days that are not used now"""
    try:
        now = time.time()
        for f in glob.glob(os.path.join(cache, '*.mp4')):
            if now - _mt(f) > 3 * 86400:
                os.remove(f)
    except OSError:
        pass


def frame(pid, t, q='preview'):
    """one still of the rendered preview / final at time t (jpg bytes) - used by QC and thumbnails"""
    cut = X['CUT']
    edl, p = cut.load(pid)
    src = os.path.join(cut.ndir(p), 'preview.mp4') if q == 'preview' else os.path.join(p, '10_export', '%s_native.mp4' % edl['pid'].split('_', 1)[0])
    if not os.path.isfile(src):
        return None
    r = subprocess.run([ffmpeg(), '-hide_banner', '-nostdin', '-ss', '%.3f' % max(0, t), '-i', src, '-frames:v', '1', '-q:v', '3', '-f', 'image2', '-c:v', 'mjpeg', '-'],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, creationflags=0x08000000 if X['win'] else 0)
    return r.stdout or None
