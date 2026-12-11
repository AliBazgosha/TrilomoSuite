"""Trilomo Studio 0.10 - the content core runs INSIDE Trilomo.

The library / script / storyboard / Flow / voice / episode code lives in TrilomoStudio/core (part of Trilomo, updated with
Trilomo). Its data lives in ONE place: TrilomoStudio/TrilomoData/core (config.json, data/, episodes/, models/, bin/).

First start after the update (once): the settings, keys, database, Flow jobs, episodes ... of the old separate program are
COPIED into TrilomoData/core. The old folder is only read - it stays untouched as a backup. The media library itself is not
copied (it can be many GB): the database keeps pointing at the same files, exactly like before. Whisper models are reused
from the old place when the new place has none (no 1.6 GB download, no copy).

mode 'inproc' (default): imported into this process and served on an internal loopback port (the window talks to it through
Trilomo, as before). mode 'process': the same core code in a child process of Trilomo (only a fallback, e.g. when a
Python package of the core breaks the window process).
"""
import os, sys, json, time, shutil, threading, traceback

X = {'log': print, 'cfg': lambda: {}, 'save_cfg': None}
ST = {'state': 'off', 'msg': '', 'err': '', 'port': 0, 'mode': '', 'mig': None, 'mod': None, 'proc': None}
_lock = threading.RLock()
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, 'core')

COPY_DIRS = ('data', 'episodes', 'bin', 'dashboard')     # copied once (small / medium); library + models are referenced
COPY_IGNORE = shutil.ignore_patterns('*.tmp', '__pycache__', 'webcache', 'Crashpad', 'GrShaderCache', 'ShaderCache',
                                     'Code Cache', 'GPUCache', 'DawnCache', 'DawnGraphiteCache', 'DawnWebGPUCache')


def init(log, cfg, save_cfg):
    X.update(log=log, cfg=cfg, save_cfg=save_cfg)


def data_home():
    d = (X['cfg']().get('data_dir') or '').strip()
    return os.path.abspath(d) if d else os.path.join(HERE, 'TrilomoData')


def home():
    return os.path.join(data_home(), 'core')


def cfg_path():
    return os.path.join(home(), 'config.json')


def read_cfg():
    m = ST.get('mod')
    if m is not None:
        return m.CFG
    try:
        return json.load(open(cfg_path(), encoding='utf-8'))
    except Exception:
        return {}


def models_dir():
    own = os.path.join(home(), 'models')
    old = (X['cfg']().get('core_models_from') or '').strip()
    if old and os.path.isdir(old) and not _has_files(own):
        return old
    return own


def _has_files(d):
    try:
        return any(os.scandir(d))
    except OSError:
        return False


def _size(d):
    n = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return n


# ---------------------------------------------------------------- one-time migration
def needs_migration():
    return not os.path.isfile(cfg_path())


def restore_legacy_library(old_dir):
    if not old_dir:
        return
    library = os.path.join(old_dir, 'library')
    if not _has_files(library):
        return
    cfg = read_cfg()
    folders = cfg.get('library_folders') or []
    restored = []
    keys = set()
    for folder in folders:
        candidates = [folder]
        if os.name == 'nt' and folder.startswith('/home/') and folder.rstrip('/').lower().endswith('/memevault/library'):
            candidates = [library, folder] if _has_files(folder) else [library]
        for candidate in candidates:
            key = os.path.normcase(os.path.abspath(candidate))
            if key not in keys:
                keys.add(key)
                restored.append(candidate)
    if restored and restored != folders:
        cfg['library_folders'] = restored
        _write_json(cfg_path(), cfg)


def migrate(old_dir):
    """copy the old program's user data into TrilomoData/core (never deletes or changes anything in old_dir)"""
    h = home(); os.makedirs(h, exist_ok=True)
    rep = {'from': old_dir or '', 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'copied': [], 'linked': [], 'errors': []}
    if not old_dir or not os.path.isdir(old_dir):
        rep['fresh'] = True
        _write_json(os.path.join(h, 'MIGRATION.json'), rep)
        return rep
    X['log']('core: first start - copying your data from', old_dir)
    oc = {}
    try:
        oc = json.load(open(os.path.join(old_dir, 'config.json'), encoding='utf-8'))
    except Exception as e:
        rep['errors'].append('config.json: %s' % e)
    libs = []
    for p in (oc.get('library_folders') or [os.path.join(old_dir, 'library')]):
        p = p if os.path.isabs(p) else os.path.join(old_dir, p)
        libs.append(os.path.abspath(p))
    oc['library_folders'] = libs                       # the media files stay where they are; the DB keeps its paths
    rep['linked'] += [{'what': 'library', 'path': p} for p in libs]
    for d in COPY_DIRS:
        src = os.path.join(old_dir, d)
        if not os.path.isdir(src):
            continue
        ST['msg'] = 'انتقال اطلاعات: ' + d
        try:
            dst = os.path.join(h, d)
            shutil.copytree(src, dst, ignore=COPY_IGNORE, dirs_exist_ok=True)
            rep['copied'].append({'what': d, 'bytes': _size(dst)})
        except Exception as e:
            rep['errors'].append('%s: %s' % (d, e))
            X['log']('core: copy failed', d, repr(e))
    om = os.path.join(old_dir, 'models')
    if _has_files(om):
        rep['linked'].append({'what': 'models', 'path': om})
        if X.get('save_cfg'):
            X['save_cfg']({'core_models_from': om})
    for f in os.listdir(old_dir):                      # loose user files next to the program (exports, notes)
        if f.lower().endswith(('.json', '.md', '.txt')) and f not in ('config.json',) and os.path.isfile(os.path.join(old_dir, f)) \
                and f.lower() not in ('requirements.txt', 'requirements_clip.txt', 'api_keys_guide_fa.md', 'readme.md', 'readme_fa.md'):
            try:
                os.makedirs(os.path.join(h, 'old_files'), exist_ok=True)
                shutil.copy2(os.path.join(old_dir, f), os.path.join(h, 'old_files', f))
            except OSError:
                pass
    oc.setdefault('port', 8765)
    _write_json(cfg_path(), oc)                        # last: its presence = migration finished
    _write_json(os.path.join(h, 'MIGRATION.json'), rep)
    X['log']('core: migration done', json.dumps({k: rep[k] for k in ('copied', 'linked', 'errors')}, ensure_ascii=False)[:600])
    return rep


def _write_json(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def migration_report():
    try:
        return json.load(open(os.path.join(home(), 'MIGRATION.json'), encoding='utf-8'))
    except Exception:
        return None


# ---------------------------------------------------------------- start / stop
def _env():
    os.environ['TRILOMO_CORE_HOME'] = home()
    os.environ['TRILOMO_CORE_MODELS'] = models_dir()
    np_ = [x for x in (os.environ.get('no_proxy') or os.environ.get('NO_PROXY') or '').split(',') if x.strip()]
    for h in ('127.0.0.1', 'localhost'):          # the core's optional internet proxy must never catch local calls
        if h not in np_:
            np_.append(h)
    os.environ['no_proxy'] = os.environ['NO_PROXY'] = ','.join(np_)


def start(old_dir_fn, mode='inproc', python=None):
    with _lock:
        if ST['state'] in ('on', 'starting', 'migrating'):
            return {'ok': True, 'already': True}
        ST.update(state='starting', err='', msg='')
    threading.Thread(target=_start, args=(old_dir_fn, mode, python), name='core-start', daemon=True).start()
    return {'ok': True}


def _start(old_dir_fn, mode, python):
    try:
        if needs_migration():
            ST.update(state='migrating', msg='انتقال یک‌باره‌ی اطلاعات به Trilomo…')
            ST['mig'] = migrate(old_dir_fn() if old_dir_fn else '')
        if ST['mod'] is None and old_dir_fn:
            restore_legacy_library(old_dir_fn())
        _env()
        if mode == 'process':
            return _start_process(python)
        if CODE not in sys.path:
            sys.path.append(CODE)                    # after Trilomo's own folder: Trilomo modules always win a name clash
        if ST['mod'] is None:
            ST['msg'] = 'بارگذاری هسته…'
            import importlib
            ST['mod'] = importlib.import_module('engine')
        port = ST['mod'].start_embedded(int(read_cfg().get('port') or 8765))
        ST.update(state='on', port=port, mode='inproc', msg='', t=time.time())
        X['log']('core: running inside Trilomo on 127.0.0.1:%d (data: %s)' % (port, home()))
    except Exception as e:
        ST.update(state='crashed', err=repr(e)[:400], msg='')
        X['log']('core: start failed', traceback.format_exc()[-1500:])


def _start_process(python):
    import subprocess, socket
    port = 0
    for p in [int(read_cfg().get('port') or 8765)] + list(range(8765, 8800)):
        s = socket.socket()
        try:
            s.bind(('127.0.0.1', p)); port = p; break
        except OSError:
            continue
        finally:
            s.close()
    c = read_cfg(); c['port'] = port; _write_json(cfg_path(), c)
    logs = os.path.join(HERE, 'logs'); os.makedirs(logs, exist_ok=True)
    lf = open(os.path.join(logs, 'core.log'), 'ab')
    kw = {'creationflags': 0x08000000} if os.name == 'nt' else {}
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    ST['proc'] = subprocess.Popen([python or sys.executable, '-u', os.path.join(CODE, 'engine.py'), 'serve', '--no-browser'],
                                  cwd=CODE, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **kw)
    ST.update(state='on', port=port, mode='process', t=time.time())


def stop():
    with _lock:
        try:
            if ST['mode'] == 'inproc' and ST['mod'] is not None:
                ST['mod'].stop_embedded()
            p = ST.get('proc')
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(6)
                except Exception:
                    p.kill()
        except Exception as e:
            X['log']('core: stop', repr(e))
        ST.update(state='off', port=0, proc=None)
    return {'ok': True}


def status():
    p = ST.get('proc')
    if ST['mode'] == 'process' and p is not None and p.poll() is not None and ST['state'] == 'on':
        ST['state'] = 'crashed'
    return {'state': ST['state'], 'msg': ST['msg'], 'err': ST['err'], 'port': ST['port'], 'mode': ST['mode'],
            'home': home(), 'version': getattr(ST.get('mod'), 'CORE_VERSION', '0.10') if ST['state'] == 'on' else ''}


def missing_packages():
    """heavy optional parts of the core (Whisper, Flow robot, images); the rest works without them"""
    import importlib.util
    need = {'faster_whisper': 'faster-whisper', 'numpy': 'numpy', 'playwright': 'playwright', 'PIL': 'pillow', 'yt_dlp': 'yt-dlp',
            'imageio_ffmpeg': 'imageio-ffmpeg', 'websocket': 'websocket-client', 'truststore': 'truststore'}   # 1.3.8: GapGPT's direct chat channel
    return [pip for mod, pip in need.items() if importlib.util.find_spec(mod) is None]
