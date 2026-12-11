"""Trilomo Studio - Lumo (the mascot studio, built in since 1.0).

The code lives in <TrilomoStudio>/lumo (rig, faces, lip-sync, moments, render, the After Effects panel "Trilomo Lumo").
What it needs from outside the code:
  res     the drawings + models: assets/, assets_photo/, ui/, nltk_data/, models/torch/. Either the folder of the older
          separate tool (read in place, never changed) or TrilomoData/lumo/res after "copy resources into Trilomo".
  python  a Python that has the render packages (torch, g2p_en ...): settings > lumo_python, else the .venv of the
          older tool (already complete), else Trilomo's own .venv.
  data    TrilomoData/lumo  (ai.json, projects of unsaved After Effects files, MIGRATION.json)
  bridge  %APPDATA%/Trilomo/lumo/bridge  (the same folder the panel uses: server.json, state.json, cmd_/ack_, open_ui.json)

At every start Trilomo writes <lumo>/paths.json with these keys (the panel and lumo_app.py read it), copies the small
data of the older tool once (copy, never move), and runs the Studio server on a thread (port 8704+, behind proxy 8702).
"""
import os, sys, json, time, shutil, threading, traceback, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
LUMO = os.path.join(HERE, 'lumo')
X = {'log': lambda *a: None, 'cfg': lambda: {}, 'data_home': lambda: os.path.join(HERE, 'TrilomoData'),
     'old_dir': lambda: '', 'venv_python': lambda d: sys.executable, 'key': lambda: '', 'route': lambda kind: '',
     'count': lambda: None, 'on_open': lambda page: None}
ST = {'state': 'off', 'port': 0, 'err': '', 'msg': '', 't': 0, 'mod': None, 'mig': None, 'open_t': 0, 'open_seen': 0,
      'copy': None}
_lock = threading.Lock()
RES_DIRS = ('assets', 'assets_photo', 'ui', 'nltk_data', os.path.join('models', 'torch'))
WIN = os.name == 'nt'


def init(**kw):
    X.update({k: v for k, v in kw.items() if v is not None})


def appdata():
    if WIN:
        return os.environ.get('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
    return os.path.expanduser('~/.trilomo_appdata')


def localdata():
    if WIN:
        return os.environ.get('LOCALAPPDATA') or appdata()
    return appdata()


def old_appdata():
    """data folders of the older separate tool (read once)"""
    if WIN:
        a = os.environ.get('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
        l = os.environ.get('LOCALAPPDATA') or a
    else:
        a = l = os.path.expanduser('~/.mascotstudio_appdata')
    return os.path.join(a, 'MascotStudio'), os.path.join(l, 'MascotStudio')


def lumo_app_dir(*sub):
    return os.path.join(appdata(), 'Trilomo', 'lumo', *sub)


def bridge():
    return lumo_app_dir('bridge')


def data_dir(*sub):
    return os.path.join(X['data_home'](), 'lumo', *sub)


def own_res():
    return data_dir('res')


def _has_res(d):
    return bool(d) and os.path.isdir(os.path.join(d, 'assets'))


def res_dir():
    c = X['cfg']() or {}
    for d in ((c.get('lumo_res') or '').strip(), own_res(), X['old_dir']() or '', LUMO):
        if _has_res(d):
            return os.path.abspath(d)
    return ''


def python():
    c = X['cfg']() or {}
    p = (c.get('lumo_python') or '').strip()
    if p and os.path.isfile(p):
        return p
    od = X['old_dir']() or ''
    for d in (od, HERE):
        if d:
            for rel in (('.venv', 'Scripts', 'python.exe'), ('.venv', 'bin', 'python')):
                fp = os.path.join(d, *rel)
                if os.path.isfile(fp):
                    return fp
    return X['venv_python'](HERE) or sys.executable


def paths():
    r = res_dir()
    return {'python': python(), 'res': r or LUMO,
            'nltk': os.path.join(r, 'nltk_data') if r else '', 'models': os.path.join(r, 'models', 'torch') if r else '',
            'data': data_dir(), 'cache': os.path.join(localdata(), 'Trilomo', 'lumo', 'cache'),
            'studio_cache': os.path.join(localdata(), 'Trilomo', 'lumo', 'studio_cache'), 'bridge': bridge(),
            'trilomo': HERE, 'written': int(time.time())}


FACES_PACK = os.path.join(LUMO, 'faces_pack')


def install_faces(res=None, force=False):
    """1.3.5: the ten faces made for Lumo's character -> <res>/assets/E_<name>.png (patch over E_normal.png, lossless),
    manifest.json entries, ui/catalog.json thumbnails. Idempotent; the Photo look re-skins Classic faces by itself.
    -> {'ok', 'added': [...], 'err'}"""
    res = res or res_dir()
    rep = {'ok': False, 'added': [], 'err': ''}
    try:
        pk = json.load(open(os.path.join(FACES_PACK, 'faces.json'), encoding='utf-8'))
    except Exception as e:
        rep['err'] = 'nopack'
        return rep
    ad = os.path.join(res or '', 'assets')
    mp = os.path.join(ad, 'manifest.json')
    if not res or not os.path.isfile(mp):
        rep['err'] = 'nores'
        return rep
    try:
        from PIL import Image
        m = json.load(open(mp, encoding='utf-8'))
        faces = m.setdefault('faces', {})
        changed = False
        for name, f in pk['faces'].items():
            e = dict(f['manifest'])
            dst = os.path.join(ad, e['file'])
            if force or not os.path.isfile(dst):
                base = os.path.join(ad, f['patch']['base'])
                if not os.path.isfile(base):
                    continue
                im = Image.open(base).convert('RGB')
                pt = Image.open(os.path.join(FACES_PACK, f['patch']['file'])).convert('RGBA')
                im.paste(pt.convert('RGB'), tuple(f['patch']['xy']), pt.split()[3].point(lambda v: 255 if v else 0))
                im.save(dst + '.tmp.png')
                os.replace(dst + '.tmp.png', dst)
                rep['added'].append(name)
            op = f.get('orig_patch')                  # the same face with its own resting mouth (shown when Lumo is silent)
            od = os.path.join(ad, 'face_orig', e['file'])
            if op and os.path.isfile(dst) and (force or not os.path.isfile(od)):
                os.makedirs(os.path.dirname(od), exist_ok=True)
                im = Image.open(dst).convert('RGB')
                pt = Image.open(os.path.join(FACES_PACK, op['file'])).convert('RGBA')
                im.paste(pt.convert('RGB'), tuple(op['xy']), pt.split()[3].point(lambda v: 255 if v else 0))
                im.save(od + '.tmp.png')
                os.replace(od + '.tmp.png', od)
            if faces.get(name) != e:
                faces[name] = e; changed = True
        if changed:
            with open(mp + '.tmp', 'w', encoding='utf-8') as fh:
                json.dump(m, fh, ensure_ascii=False, indent=1)
            os.replace(mp + '.tmp', mp)
        cp = os.path.join(res, 'ui', 'catalog.json')
        if os.path.isfile(cp):
            cat = json.load(open(cp, encoding='utf-8'))
            fl, ey, cc = list(cat.get('faces') or []), list(cat.get('eyes') or []), False
            sp = [x for x in fl if x in (m.get('specials') or {})]
            for name in pk['faces']:
                if name in faces and name not in fl:
                    fl.insert(len(fl) - len(sp) if sp and fl[-len(sp):] == sp else len(fl), name); cc = True
                if name in faces and name not in ey:
                    ey.append(name); cc = True
                for kind in ('face', 'eyes'):
                    s, d = os.path.join(FACES_PACK, '%s_%s.png' % (kind, name)), os.path.join(res, 'ui', '%s_%s.png' % (kind, name))
                    if os.path.isfile(s) and (force or not os.path.isfile(d)):
                        shutil.copyfile(s, d)
            if cc:
                cat['faces'], cat['eyes'] = fl, ey
                with open(cp + '.tmp', 'w', encoding='utf-8') as fh:
                    json.dump(cat, fh, indent=1)
                os.replace(cp + '.tmp', cp)
        rep['ok'] = True
        if rep['added']:
            X['log']('lumo: new faces', ', '.join(rep['added']))
    except Exception as e:
        rep['err'] = repr(e)[:300]
        X['log']('lumo: faces', rep['err'])
    return rep


def write_paths():
    p = paths()
    if p.get('res'):
        install_faces(p['res'])                # 1.3.5: Lumo's ten character faces (idempotent, fast when done)
    try:
        os.makedirs(p['data'], exist_ok=True)
        os.makedirs(p['bridge'], exist_ok=True)
        fp = os.path.join(LUMO, 'paths.json')
        old = {}
        try:
            old = json.load(open(fp, encoding='utf-8'))
        except Exception:
            pass
        if {k: v for k, v in old.items() if k != 'written'} != {k: v for k, v in p.items() if k != 'written'}:
            tmp = fp + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(p, f, ensure_ascii=False, indent=1)
            os.replace(tmp, fp)
    except Exception as e:
        X['log']('lumo: paths.json', repr(e))
    return p


# ---------------------------------------------------------------- one-time copy of the older tool's data
def mig_path():
    return data_dir('MIGRATION.json')


def needs_migration():
    return not os.path.isfile(mig_path())


def _copy_tree(src, dst, rep):
    n = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        td = os.path.join(dst, rel) if rel != '.' else dst
        os.makedirs(td, exist_ok=True)
        for f in files:
            if f.endswith(('.tmp', '.part')):
                continue
            s, d = os.path.join(root, f), os.path.join(td, f)
            if os.path.exists(d):
                continue                                   # never overwrite what Trilomo already has
            try:
                shutil.copy2(s, d); n += 1
            except OSError as e:
                rep['errors'].append('%s: %s' % (s, e))
    return n


def migrate():
    """copy (never move) the small data of the older tool. The old folders stay as they were."""
    rep = {'t': int(time.time()), 'copied': {}, 'errors': [], 'from': {}}
    a_old, l_old = old_appdata()
    od = X['old_dir']() or ''
    jobs = [(os.path.join(a_old, 'occ'), lumo_app_dir('occ'), 'occ'),
            (os.path.join(od, 'projects') if od else '', data_dir('projects'), 'projects')]
    for src, dst, k in jobs:
        if src and os.path.isdir(src):
            rep['from'][k] = src
            rep['copied'][k] = _copy_tree(src, dst, rep)
    for src, dst, k in ((os.path.join(l_old, 'ai.json'), data_dir('ai.json'), 'ai.json'),
                        (os.path.join(a_old, 'panel_log.txt'), lumo_app_dir('panel_log_old.txt'), 'panel_log')):
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst); rep['copied'][k] = 1; rep['from'][k] = src
            except OSError as e:
                rep['errors'].append('%s: %s' % (src, e))
    os.makedirs(data_dir(), exist_ok=True)
    with open(mig_path() + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    os.replace(mig_path() + '.tmp', mig_path())               # written last: a crash halfway copies again next time
    X['log']('lumo: migration', json.dumps(rep, ensure_ascii=False)[:600])
    return rep


def copy_resources():
    """settings > Lumo: copy the drawings + models into TrilomoData/lumo/res (then the older folder is not needed)"""
    src = res_dir()
    if not src or os.path.abspath(src) == os.path.abspath(own_res()):
        return {'ok': False, 'err': 'nores' if not src else 'already'}
    if ST.get('copy') and ST['copy'].get('state') == 'running':
        return {'ok': True, 'already': True}
    ST['copy'] = {'state': 'running', 'done': 0, 'from': src, 'err': ''}

    def run():
        rep = {'errors': []}
        try:
            n = 0
            for sub in RES_DIRS:
                s = os.path.join(src, sub)
                if os.path.isdir(s):
                    n += _copy_tree(s, os.path.join(own_res(), sub), rep)
                    ST['copy']['done'] = n
            ST['copy'].update(state='done' if not rep['errors'] else 'errors', err='; '.join(rep['errors'][:3]))
            write_paths()
        except Exception as e:
            ST['copy'].update(state='errors', err=repr(e)[:300])
    threading.Thread(target=run, name='lumo-copy-res', daemon=True).start()
    return {'ok': True}


# ---------------------------------------------------------------- the Studio server (inside Trilomo)
def _studio():
    if ST['mod'] is None:
        for p in (os.path.join(LUMO, 'studio'), LUMO):
            if p not in sys.path:
                sys.path.append(p)                 # appended: Trilomo modules always win a name clash
        import importlib
        ST['mod'] = importlib.import_module('studio_server')
    return ST['mod']


def start(port=8704):
    with _lock:
        if ST['state'] in ('on', 'starting'):
            return {'ok': True, 'already': True}
        ST.update(state='starting', err='', msg='')
    threading.Thread(target=_start, args=(port,), name='lumo-start', daemon=True).start()
    return {'ok': True}


def _start(port):
    try:
        if needs_migration():
            ST['msg'] = 'انتقال یک‌باره‌ی اطلاعات لومو…'
            ST['mig'] = migrate()
        p = write_paths()
        ST['msg'] = 'بارگذاری استودیو لومو…'
        m = _studio()
        hook = {'key': lambda: X['key'](), 'route': lambda kind: X['route'](kind), 'count': lambda: X['count']()}
        got = m.start_embedded(port, bridge=p['bridge'], cache=p['studio_cache'], data=p['data'], hook=hook)
        ST.update(state='on', port=got, msg='', t=time.time())
        X['log']('lumo: studio inside Trilomo on 127.0.0.1:%d (res %s)' % (got, p['res']))
    except Exception as e:
        ST.update(state='crashed', err=repr(e)[:400], msg='')
        X['log']('lumo: start failed', traceback.format_exc()[-1500:])


def stop():
    with _lock:
        try:
            if ST['mod'] is not None:
                ST['mod'].stop_embedded()
        except Exception as e:
            X['log']('lumo: stop', repr(e))
        ST.update(state='off', port=0)
    return {'ok': True}


def panel_state():
    b = bridge()
    best = 0
    for n in ('ae.json', 'state.json'):
        try:
            best = max(best, os.path.getmtime(os.path.join(b, n)))
        except OSError:
            pass
    op = ''
    try:
        op = json.load(open(os.path.join(b, 'ae.json'), encoding='utf-8')).get('op') or ''
    except Exception:
        pass
    age = (time.time() - best) if best else None
    if op == 'closed':
        return 'closed', age
    if age is None:
        return 'never', None
    return ('ok' if age < 4 else 'busy' if age < 45 else 'off'), age


def version():
    try:
        import re
        s = open(os.path.join(LUMO, 'studio', 'studio_server.py'), encoding='utf-8').read()
        m = re.search(r"VERSION\s*=\s*'([^']+)'", s)
        return m.group(1) if m else ''
    except OSError:
        return ''


def panel_version():
    try:
        import re
        s = open(os.path.join(LUMO, 'AE', 'TrilomoLumo.jsx'), encoding='utf-8').read()
        m = re.search(r'var VERSION = "([0-9.]+)"', s)
        return m.group(1) if m else ''
    except OSError:
        return ''


def status():
    pst, age = panel_state()
    r = res_dir()
    return {'state': ST['state'], 'port': ST['port'], 'msg': ST['msg'], 'err': ST['err'], 'version': version(),
            'panel_version': panel_version(), 'panel': pst, 'panel_age': None if age is None else round(age, 1),
            'res': r, 'res_ok': bool(r) and all(os.path.isdir(os.path.join(r, d)) for d in ('assets', 'ui')),
            'res_own': bool(r) and os.path.abspath(r) == os.path.abspath(own_res()),
            'models_ok': bool(r) and os.path.isdir(os.path.join(r, 'models', 'torch')),
            'python': python(), 'data': data_dir(), 'bridge': bridge(), 'mig': ST.get('mig'), 'copy': ST.get('copy'),
            'open_t': ST['open_t']}


# ---------------------------------------------------------------- the panel's "Studio" button -> the Lumo page of Trilomo
def check_open():
    """bridge/open_ui.json {"t": ms, "page": "lumo"} written by the panel. Returns the page once per new request."""
    fp = os.path.join(bridge(), 'open_ui.json')
    try:
        mt = os.path.getmtime(fp)
    except OSError:
        return None
    if mt <= ST['open_seen']:
        return None
    ST['open_seen'] = mt
    try:
        j = json.load(open(fp, encoding='utf-8-sig'))
    except Exception:
        j = {}
    if time.time() - mt > 120:                     # an old request (written while Trilomo was closed long ago)
        return None
    ST['open_t'] = int(time.time() * 1000)
    return str(j.get('page') or 'lumo')


def watch():
    def run():
        while True:
            try:
                pg = check_open()
                if pg:
                    X['log']('lumo: the panel asked for the studio page')
                    X['on_open'](pg)
            except Exception as e:
                X['log']('lumo: watch', repr(e))
            time.sleep(0.7)
    threading.Thread(target=run, name='lumo-open-ui', daemon=True).start()


# ---------------------------------------------------------------- After Effects panel
def install_panel(ae_path=''):
    ps1 = os.path.join(LUMO, 'AE', 'install_panel.ps1')
    if not os.path.isfile(ps1):
        return {'ok': False, 'err': 'missing'}
    if not WIN:
        return {'ok': False, 'err': 'windows_only'}
    args = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps1]
    if ae_path:
        args.append(ae_path)
    try:
        subprocess.Popen(args, cwd=LUMO, creationflags=0x00000010)        # CREATE_NEW_CONSOLE: the user sees the result
        return {'ok': True}
    except Exception as e:
        return {'ok': False, 'err': 'start', 'msg': str(e)[:200]}
