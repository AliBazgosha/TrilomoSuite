"""Trilomo Studio - v0.9: the storyboard as a Trilomo page (no jump to another program)

GET  /api/board?id=                       shots of the project's storyboard + their images + the image robot's live state
POST /api/board/do {id, act, ...}         make (storyboard from the script) | images | redo | retry | pick | stop | continue | own_off
POST /api/board/upload?id=&key=&name=     your own image for one shot (raw body) -> 04_storyboard/shots/<key>.<ext>

Read only towards MemeVault's files; everything is done through MemeVault's own API (robot, pick, redo, storyboard).
Your own images never overwrite anything: an older own image goes to 04_storyboard/shots/_old/.
"""
import os, re, json, time, shutil

X = {}
IMG = ('.png', '.jpg', '.jpeg', '.webp')


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('board', *a)


def mv(path, data=None, timeout=8):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout, data)


def lumo_script(txt):
    return re.sub(r'(?m)^\s*LUMO\s*:\s*', 'LUMO: ', txt or '')


def _label(n, i):
    return str(n if n not in (None, '') else i + 1).zfill(2)


def images_ready(story):
    shots = story.get('shots') or []
    return bool(shots) and all(shot.get('img') and all(asset['rel'] for asset in shot.get('assets', [])
                                                    if asset.get('required', True)) for shot in shots)


def flow_counts(items):
    counts = {kind: {'total': 0, 'done': 0} for kind in ('shot', 'ref', 'extra')}
    for item in items:
        if item.get('status') == 'manual':
            continue
        kind = item.get('kind') or 'shot'
        bucket = counts[kind if kind in ('shot', 'ref') else 'extra']
        bucket['total'] += 1
        bucket['done'] += item.get('status') == 'done'
    return counts


def state(pid):
    from core import cast_direction
    from core.shorts_direction import poses, uses_sheet_rig
    PJ, CUT, PS = X['PJ'], X['CUT'], X['PS']
    PJ.mv_data()
    c = CUT.ctx_of(pid)
    res, sid = c['res'] or {}, c['sid']
    cast = cast_direction.roster(res)
    puppet_enabled = X['LIVE'].C('live_puppet') if X.get('LIVE') else False
    extra_poses = X['LIVE'].C('live_pose_variants') if X.get('LIVE') else True
    surface_maps = X['LIVE'].C('live_surface_maps') if X.get('LIVE') else False
    depth_enabled = X['LIVE'].C('live_depth_planes') if X.get('LIVE') else True
    mv_on = X['mv_on']()
    fl = (PJ._mv.get('flow') or {}) if mv_on else {}
    job = fl.get('job') or {}
    live = job if str(job.get('source_id')) == str(sid) and sid is not None else {}
    running = bool(fl.get('running')) and bool(live)
    planned = {str(it.get('label') or '') for it in (live.get('items') or [])}   # 1.6: the picture budget may drop an extra - then it is not missing
    jobs = PJ.flow_jobs(sid) if sid is not None else []
    files = PJ._flow_files(sid, refs=True) if sid is not None else []
    ext = {}                                            # 1.1: green variants (G/K + shot) and loops (L + env) of each label
    for f in (PJ._flow_files(sid, extra='only') if sid is not None else []):
        ext.setdefault(str(f.get('label') or ''), f)
    by_lab = {}
    for f in files:
        by_lab.setdefault(str(f.get('label') or '').zfill(2), []).append(f)
    stat = {}                                           # label -> newest item status (any job)
    for jb in jobs:
        for it in jb.get('items') or []:
            lab = str(it.get('label') or '').zfill(2)
            if lab not in stat:
                stat[lab] = {'s': it.get('status') or '', 'err': it.get('err') or '', 'job': jb.get('id'), 'qc': it.get('qc')}
    try:
        _, _, epd, src = PS._sources(pid)
    except Exception:
        epd, src = '', {}
    try:
        psi = {x['key']: x for x in PS.shots(pid)[0]}
    except Exception:
        psi = {}
    shots = []
    for i, x in enumerate([x for x in res.get('shots') or [] if isinstance(x, dict)]):
        lab = _label(x.get('n'), i)
        key = 'shot_%02d' % int(lab) if lab.isdigit() else lab
        s = src.get(key)
        if not s and by_lab.get(lab):                    # no MemeVault episode folder yet: the robot's image (its pick first) is the shot's image
            f = by_lab[lab][0]
            s = {'rel': f['rel'], 'src': 'flow', 'mtime': f['mtime'], 'kind': 'flow'}
        p = psi.get(key) or {}
        st = stat.get(lab, {})
        sheet_rig = uses_sheet_rig(x.get('uses_character') is not False,
                                   cast_direction.actors(x, cast) if cast else [], puppet_enabled)
        asset_labels = (['R' + lab, 'G' + lab] + [f'P{index}_{lab}' for index, _ in enumerate(poses(x), 1)]) if x.get('look_prompt') else []
        assets = []
        for asset_label in asset_labels:
            candidates = by_lab.get(asset_label)
            asset = ext.get(asset_label) or (candidates[0] if candidates else {})
            assets.append({'label': asset_label, 'rel': asset.get('rel', ''), 'mtime': asset.get('mtime'),
                               'required': (asset_label == 'R' + lab or (not sheet_rig and (asset_label == 'G' + lab or extra_poses)))
                                           and (not planned or asset_label in planned),
                           'error': (stat.get(asset_label) or {}).get('err') or ''})
        shots.append({'n': x.get('n') or i + 1, 'label': lab, 'key': key, 'line': (x.get('line') or '')[:400], 'sec': x.get('seconds'),
                      'env': str(x.get('env') or '').split(' ')[0], 'char': x.get('uses_character') is not False,
                      'purpose': (x.get('purpose_fa') or '')[:240], 'prompt': x.get('image_prompt') or '', 'caption': x.get('caption') or '',
                      'camera': x.get('camera') or '', 'lumo': bool(x.get('lumo_over')),
                      'direction': {key: x.get(key) for key in ('scene_light', 'actor_blocking', 'environment_layers', 'static_support')},
                      'actors': x.get('actors') or [],
                      'assets': assets, 'map_plan': bool(surface_maps and x.get('uses_character') is not False and
                                                        ('map_plan' in x or res.get('production'))),
                      'depth_planes': bool(depth_enabled and (x.get('depth_planes') or res.get('production'))),
                      'img': ({'rel': s['rel'], 'src': s['src'], 'mtime': s['mtime'], 'from': s['kind']} if s else None),
                      'cands': [{'rel': f['rel'], 'f': f['f'], 'job': f['job'], 'pick': f['pick'], 'mtime': f['mtime']} for f in by_lab.get(lab, [])][:8],
                      's': ((live and next((it.get('status') for it in live.get('items') or [] if str(it.get('label')).zfill(2) == lab), '')) or st.get('s') or ''),
                      'err': st.get('err', ''), 'job': st.get('job'), 'psd': bool(p.get('psd')), 'png': bool(p.get('png')),
                      'green': [k for k in ('K', 'G') if ext.get(k + lab)]})
    refs = []
    if res.get('character_sheet_prompt'):
        refs.append({'label': '00', 'name': 'کاراکتر', 'prompt': res['character_sheet_prompt']})
    for k, e in enumerate([e for e in res.get('environments') or [] if isinstance(e, dict) and e.get('sheet_prompt')]):
        raw = str(e.get('id') or '')
        refs.append({'label': raw if re.match(r'^E\d{1,2}$', raw) else 'E%d' % (k + 1), 'name': e.get('name') or raw, 'prompt': e['sheet_prompt']})
    for r in refs:
        fs = by_lab.get(r['label'].zfill(2) if r['label'].isdigit() else r['label'], [])
        r['img'] = {'rel': fs[0]['rel'], 'src': 'flow', 'mtime': fs[0]['mtime']} if fs else None
        r['s'] = (stat.get(r['label']) or {}).get('s', '')
        r['loop'] = bool(ext.get('L' + r['label']))
    n_img = sum(1 for x in shots if x['img'])
    counts = flow_counts(live.get('items') or [])
    return {'ok': True, 'id': pid, 'sid': sid, 'mv_on': mv_on, 'title': res.get('title_fa') or c['title'], 'fmt': c['fmt'],
            'has_script': bool((c['script'] or '').strip()), 'shots': shots, 'refs': refs, 'n_img': n_img, 'epd': bool(epd),
            'production': res.get('production'),
            'robot': {'running': running, 'busy_other': bool(fl.get('running')) and not live, 'status': fl.get('status') or '',
                      'msg': fl.get('msg_fa') or '', 'job': live.get('id') or (jobs[0]['id'] if jobs else ''),
                      'done': sum(bucket['done'] for bucket in counts.values()), 'n': sum(bucket['total'] for bucket in counts.values()),
                      'counts': counts,
                      'chrome': bool((fl.get('chrome') or {}).get('alive')), 'engine': ((fl.get('gem') or {}).get('engine') or ''),
                      'log': (fl.get('log') or [])[-6:] if running else []},
            'making': dict(MAKING.get(pid) or {}), 'qa': _qa(pid)}


def _qa(pid):
    QA = X.get('QA')
    if not QA:
        return {}
    try:
        st = QA.img_state(pid)
        rep = st['report'] or {}
        return {'badges': QA.board_badges(pid), 'run': st['run'], 'summary': rep.get('summary') or '', 'status': rep.get('status') or '',
                'flags': rep.get('flags') or [], 'outliers': rep.get('outliers') or [], 'set': rep.get('set_consistency'),
                'credits_left': st['credits_left'], 'deferred': rep.get('deferred') or '', 'at': rep.get('at'), 'kit': st['kit'],
                'locked': ((st['bible'] or {}).get('char') or {}).get('locked_en') or '', 'pil': st['pil']}
    except Exception as e:
        return {'err': str(e)[:200]}


MAKING = {}         # pid -> {'running', 'msg', 'err'}  (storyboard being written by MemeVault)


def make_storyboard(pid, say=None, wait=True):
    """the project's script -> MemeVault storyboard (shots, character + location sheets) -> linked to the project"""
    PJ, CUT = X['PJ'], X['CUT']
    c = CUT.ctx_of(pid)
    txt = (c['script'] or '').strip()
    if not txt:
        raise RuntimeError('NO_SCRIPT')
    if not X['mv_on']():
        raise RuntimeError('MV_OFF')
    (say or (lambda m: None))('هسته‌ی محتوا استوری‌بورد را می‌نویسد: شات‌ها، برگه‌ی کاراکتر و محیط‌ها…')
    opts = {'tier': 'fast', 'format': c['fmt']}
    if X.get('LIVE'):
        opts.update(extra_poses=X['LIVE'].C('live_pose_variants'), surface_maps=X['LIVE'].C('live_surface_maps'))
    try:
        import adobe
        timeline, _ = adobe.timeline(pid)
        if timeline.get('voice') and timeline.get('dur'):
            opts['duration'] = timeline['dur']
    except (OSError, ValueError, TypeError, KeyError):
        pass
    if c['sid'] is not None:
        opts['src_id'] = c['sid']
    r = mv('/api/script/storyboard', {'script': lumo_script(txt)[:8000], 'opts': opts}, 900)
    if not isinstance(r, dict) or r.get('error') or not r.get('id'):
        raise RuntimeError('MemeVault: %s' % ((r or {}).get('error') if isinstance(r, dict) else 'no answer'))
    PJ.mv_data(force=True)
    PJ.link(pid, r['id'])
    PJ.note(pid, '🎬 استوری‌بورد ساخته شد (اپیزود #%s، %d شات)' % (r['id'], len((r.get('result') or {}).get('shots') or [])))
    try:
        X['inval'](pid)
    except Exception:
        pass
    return r['id']


def start_images(pid, only_missing=True):
    """the same call the autopilot makes: MemeVault's robot (Flow / Gemini app, automatic) with the character + location sheets as refs"""
    from auto import flow_prompts
    c = X['CUT'].ctx_of(pid)
    if c['sid'] is None or not (c['res'] or {}).get('shots'):
        return {'ok': False, 'err': 'noboard'}
    live = X.get('LIVE')
    pr = flow_prompts(c['res'], live.C('live_puppet'), live.C('live_pose_variants')) if live else flow_prompts(c['res'])
    if not pr:
        return {'ok': False, 'err': 'noprompts'}
    fs = mv('/api/flow/state', None, 6) or {}
    if fs.get('running'):
        return {'ok': False, 'err': 'busy'}
    r = mv('/api/flow/start', {'title': (c['res'] or {}).get('title_fa') or c['title'], 'source_id': c['sid'], 'prompts': pr, 'tabs': 2, 'per': 1,
                               'aspect': '9:16' if c['fmt'] != 'long' else '16:9', 'pick_pause': False, 'reuse': bool(only_missing),
                               'generate_loops': live.C('live_flow_loops') if live else True,
                               'depth_planes': live.C('live_depth_planes') if live else None}, 20)
    if isinstance(r, dict) and r.get('error'):
        return {'ok': False, 'err': r['error']}
    X['PJ'].mv_data(force=True)
    return {'ok': True}


def do(b):
    import threading
    pid = b.get('id') or X['active']()
    if not pid:
        return {'ok': False, 'err': 'noproject'}
    a = b.get('act')
    if a in ('images', 'redo', 'retry', 'pick', 'stop', 'continue') and not X['mv_on']():
        return {'ok': False, 'err': 'mv_off'}
    try:
        if a == 'make':
            if (MAKING.get(pid) or {}).get('running'):
                return {'ok': False, 'err': 'busy'}
            j = MAKING[pid] = {'running': True, 'msg': 'شروع…', 'err': '', 'at': time.time()}

            def run():
                try:
                    make_storyboard(pid, lambda m: j.update(msg=m))
                    j['msg'] = 'استوری‌بورد آماده شد'
                    if b.get('images'):
                        r = start_images(pid)
                        if not r.get('ok'):
                            j['err'] = r.get('err') or ''
                except Exception as e:
                    j['err'] = str(e)[:300]
                    log('storyboard failed', repr(e))
                finally:
                    j['running'] = False
            threading.Thread(target=run, daemon=True).start()
            return {'ok': True}
        if a == 'images':
            return start_images(pid, not b.get('all'))
        if a == 'redo':
            labs = [str(x) for x in b.get('labels') or []]
            r = mv('/api/flow/redo', {'job': b.get('job', ''), 'labels': labs}, 15)
        elif a == 'retry':
            r = mv('/api/flow/retry', {'job': b.get('job', '')}, 15)
        elif a == 'pick':
            r = mv('/api/flow/pick', {'job': b.get('job', ''), 'label': str(b.get('label', '')), 'f': b.get('f', '')}, 10)
        elif a == 'stop':
            r = mv('/api/flow/stop', {}, 10)
        elif a == 'continue':
            r = mv('/api/flow/continue', {}, 10)
        elif a == 'own_off':
            return own_off(pid, b.get('key', ''))
        else:
            return {'ok': False, 'err': 'noaction'}
    except Exception as e:
        return {'ok': False, 'err': str(e)[:200]}
    X['PJ'].mv_data(force=True)
    if isinstance(r, dict) and r.get('error'):
        return {'ok': False, 'err': r['error']}
    try:
        X['inval'](pid)
    except Exception:
        pass
    return {'ok': True}


def _safe_key(k):
    k = re.sub(r'[^\w\-]+', '_', str(k or '')).strip('_')[:40]
    if not k:
        raise ValueError('bad key')
    return k


def _retire(p, key):
    sd = os.path.join(p, '04_storyboard', 'shots')
    moved = 0
    for f in os.listdir(sd) if os.path.isdir(sd) else []:
        fp = os.path.join(sd, f)
        st, ext = os.path.splitext(f)
        if os.path.isfile(fp) and st == key and ext.lower() in IMG:
            od = os.path.join(sd, '_old')
            os.makedirs(od, exist_ok=True)
            shutil.move(fp, os.path.join(od, '%s_%s%s' % (key, time.strftime('%Y%m%d_%H%M%S'), ext.lower())))
            moved += 1
    return moved


def own_off(pid, key):
    """back to the robot's image: your own image of this shot goes to _old (kept)"""
    pj, p = X['PJ']._load(pid)
    n = _retire(p, _safe_key(key))
    X['inval'](pid)
    return {'ok': True, 'moved': n}


def upload(pid, key, name, rfile, length):
    if length <= 0 or length > 60 * 1024 * 1024:
        return {'ok': False, 'err': 'size'}
    ext = os.path.splitext(name or '')[1].lower()
    if ext not in IMG:
        return {'ok': False, 'err': 'type'}
    key = _safe_key(key)
    pj, p = X['PJ']._load(pid)
    sd = os.path.join(p, '04_storyboard', 'shots')
    os.makedirs(sd, exist_ok=True)
    tmp = os.path.join(sd, '.%s.part' % key)
    left = length
    with open(tmp, 'wb') as f:
        while left > 0:
            chunk = rfile.read(min(1 << 20, left))
            if not chunk:
                break
            f.write(chunk)
            left -= len(chunk)
    if left:
        os.remove(tmp)
        return {'ok': False, 'err': 'short'}
    _retire(p, key)
    dst = os.path.join(sd, key + ext)
    os.replace(tmp, dst)
    X['PJ'].note(pid, '🖼 تصویر خودت برای %s' % key)
    X['inval'](pid)
    return {'ok': True, 'rel': '04_storyboard/shots/' + key + ext}
