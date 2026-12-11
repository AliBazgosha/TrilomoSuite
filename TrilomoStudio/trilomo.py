"""Trilomo Studio - one app for the whole video (phase 1: the shell + the engines).

    python trilomo.py              -> native desktop window (pywebview / WebView2), no browser
    python trilomo.py --no-window  -> only the servers (development, tests)

What runs where (everything only on this PC, 127.0.0.1):
    8700  the Trilomo window (shell UI + /api/*)
    8701  MemeVault        (proxy -> MemeVault's own port, usually 8765)
    8702  Lumo studio      (proxy -> the embedded Lumo studio, 8704)
    8703  VoiceStudio      (proxy -> http://127.0.0.1:3900, also WebSockets)

The engines are the existing, tested programs. Trilomo starts / watches them and shows them inside its window. Nothing in
their folders is changed: their files, keys, libraries and settings are only read.
"""
import os, sys, json, time, re, socket, threading, subprocess, shutil, mimetypes, http.client, glob, traceback, argparse
mimetypes.add_type('image/webp', '.webp'); mimetypes.add_type('font/woff2', '.woff2')
import urllib.request, urllib.parse, uuid, wave, io

def _utf8_console():  # 1.5.9: a Windows console (cp1252/cp1256) cannot print emoji / Persian -> print() raised 'charmap' errors mid-task
    for n in ('stdout', 'stderr'):
        s = getattr(sys, n, None)
        try:
            if s is not None and hasattr(s, 'reconfigure'):
                s.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


_utf8_console()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core_bridge as CORE
import lumo_bridge as LUMO
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

VERSION = '1.5.12'
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, 'web')
WIN = os.name == 'nt'
CFG_P = os.path.join(HERE, 'config.json')
LOGS = os.path.join(HERE, 'logs')
NOWIN = 0x08000000 if WIN else 0          # CREATE_NO_WINDOW

DEFAULTS = {
    'memevault_dir': '',                 # empty = search automatically
    'mascot_dir': '',                    # 1.0: the older separate Lumo folder (only read: drawings, models, one-time data copy)
    'lumo_res': '',                      # 1.0: Lumo drawings + models (empty = TrilomoData/lumo/res, else mascot_dir)
    'lumo_python': '',                   # 1.0: Python with the render packages (empty = automatic)
    'voicestudio_url': 'http://127.0.0.1:3900',
    'voicestudio_exe': '',               # optional: Trilomo can start VoiceStudio for you
    'voicestudio_key': '',               # only if you set OMNIVOICE_API_KEY
    'voices_out': '',                    # quick voice takes (empty = TrilomoStudio/voices)
    'projects_dir': '',                  # phase 2
    'autostart': {'memevault': True, 'mascot': True, 'voicestudio': False},
    'keep_engines': False,               # keep the engines running after Trilomo closes
    'guide': {'done': {}, 'seen': False, 'hide_strip': False},   # phase 7: in-app guide checkmarks
    'engine_skin': True,                 # phase 7: the core / Lumo pages take Trilomo's look inside the window (their files untouched)
    'ports': {'hub': 8700, 'mv': 8701, 'ms': 8702, 'vs': 8703, 'lumo': 8704},
    'theme': 'dark',
    'sidebar': 'full',
    'first_run_done': False,
    'active_project': '',                # phase 2: the video you are working on (folder name E012_...)
    'data_dir': '',                      # 0.10: empty = TrilomoStudio/TrilomoData (one folder for all user data)
    'core_mode': 'inproc',               # 0.10: inproc (default) | process (fallback: the same core in a child process)
    'core_models_from': '',              # 0.10: Whisper models reused from the old place (set by the one-time migration)
    'qa': {},                            # 0.10: QA pipeline options (qa.py DEFAULTS)
}


# ---------------------------------------------------------------- small helpers
def log(*a):
    line = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, 'trilomo.log'), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def write_atomic(p, data):
    os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
    tmp = p + '.%d.tmp' % os.getpid()
    with open(tmp, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
    os.replace(tmp, p)


def deep_merge(base, over):
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class C:
    cfg = {}
    lock = threading.RLock()


def load_cfg():
    try:
        user = json.load(open(CFG_P, encoding='utf-8'))
    except Exception:
        user = {}
    C.cfg = deep_merge(DEFAULTS, user)
    return C.cfg


def save_cfg(upd=None):
    with C.lock:
        if upd:
            C.cfg = deep_merge(C.cfg, upd)
        write_atomic(CFG_P, json.dumps(C.cfg, ensure_ascii=False, indent=2))
    return C.cfg


def http_json(url, timeout=2.0, data=None, headers=None, method=None):
    h = {'User-Agent': 'Trilomo/' + VERSION}
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode('utf-8'); h['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, headers=h, method=method or ('POST' if body else 'GET'))
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))        # local: never through a proxy
    with op.open(req, timeout=timeout) as r:
        raw = r.read()
        ct = r.headers.get('Content-Type', '')
    if 'json' in ct or raw[:1] in (b'{', b'['):
        return json.loads(raw.decode('utf-8', 'replace') or 'null')
    return raw


def port_open(port, host='127.0.0.1', t=0.25):
    s = socket.socket()
    s.settimeout(t)
    try:
        s.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def appdata():
    if WIN:
        return os.environ.get('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
    return os.path.expanduser('~/.mascotstudio_appdata')        # same rule as Mascot Studio itself


def venv_python(folder, gui=False):
    cands = [os.path.join(folder, '.venv', 'Scripts', 'python.exe'), os.path.join(folder, '.venv', 'bin', 'python')]
    for c in cands:
        if os.path.isfile(c):
            return c
    return sys.executable


# ---------------------------------------------------------------- where are the programs?
def _search_roots():
    home = os.path.expanduser('~')
    roots = [os.path.dirname(HERE), HERE, home, os.path.join(home, 'Desktop'), os.path.join(home, 'Downloads'),
             os.path.join(home, 'Documents'), os.path.join(home, 'OneDrive', 'Desktop')]
    if WIN:
        for d in 'CDEFGH':
            if os.path.isdir(d + ':\\'):
                roots.append(d + ':\\')
    return [r for r in dict.fromkeys(roots) if os.path.isdir(r)]


def _find(marker_rel, names, depth=3):
    """breadth-first, shallow: <root>/<...>/<name containing one of names>/<marker_rel>"""
    for root in _search_roots():
        seen = 0                                   # budget per place, so a big home folder never hides D:\ or E:\
        frontier = [root]
        for _ in range(depth):
            nxt = []
            for d in frontier:
                try:
                    subs = os.listdir(d)
                except OSError:
                    continue
                for s in subs:
                    if s.startswith(('.', '$')) or s in ('node_modules', 'Windows', 'Program Files', 'Program Files (x86)', 'ProgramData', 'AppData'):
                        continue
                    p = os.path.join(d, s)
                    if not os.path.isdir(p):
                        continue
                    seen += 1
                    if seen > 3000:
                        break
                    if any(n in s.lower() for n in names) and os.path.isfile(os.path.join(p, marker_rel)):
                        return p
                    nxt.append(p)
            frontier = nxt
    return ''


_found = {}


def legacy_core_dir():
    """the old separate library program (only read once: its data is copied into TrilomoData on the first start)"""
    d = C.cfg.get('memevault_dir')
    if d and os.path.isfile(os.path.join(d, 'memevault.py')):
        return d
    if 'mv' not in _found:
        _found['mv'] = _find('memevault.py', ('memevault',))
    return _found['mv']


def memevault_dir():
    """(internal name) the data home of the built-in content core: TrilomoData/core"""
    return CORE.home()


def mascot_dir():
    """(internal name) the folder of the older separate Lumo tool: only read (its drawings/models + a one-time copy of
    its data). Empty when it is not on this PC - then Lumo uses TrilomoData/lumo/res."""
    d = C.cfg.get('mascot_dir')
    if d and os.path.isfile(os.path.join(d, 'studio', 'studio_server.py')):
        return d
    if 'ms' not in _found:
        _found['ms'] = _find(os.path.join('studio', 'studio_server.py'), ('mascot',))
    return _found['ms']


def mv_cfg():
    return CORE.read_cfg() or {}


def mv_port():
    if CORE.ST.get('port'):
        return CORE.ST['port']
    try:
        return int(mv_cfg().get('port') or 8765)
    except (TypeError, ValueError):
        return 8765


def core_call(path, data=None, timeout=30):
    """call the built-in core (same process, internal loopback port)"""
    if CORE.status()['state'] != 'on':
        return {'ok': False, 'err': 'core_off', 'msg': 'هسته‌ی محتوا هنوز روشن نشده'}
    try:
        return http_json('http://127.0.0.1:%d%s' % (mv_port(), path), timeout, data=data)
    except Exception as e:
        return {'ok': False, 'err': 'core_error', 'msg': str(e)[:300]}


def vs_base():
    u = (C.cfg.get('voicestudio_url') or '').strip().rstrip('/') or mv_cfg().get('vs_url') or 'http://127.0.0.1:3900'
    u = u.rstrip('/')
    return u[:-3] if u.endswith('/v1') else u


def ms_bridge():
    return LUMO.bridge()


# ---------------------------------------------------------------- Lumo <-> Trilomo (keys, model router, quota)
def _web():
    try:
        import ai as AI
        return AI._mv_web()
    except Exception:
        return None


def lumo_key():
    w = _web()
    return w.key('gemini') if w is not None else ''


def lumo_route(kind):
    """the Lumo director = task 'director' of settings › models (its chain, free-only)"""
    w = _web()
    if w is None:
        return ''
    try:
        for m in w.route('director')['chain']:
            if w.free_ok(m):
                return m
    except Exception:
        pass
    return ''


def lumo_count():
    w = _web()
    if w is None:
        return
    try:
        ws = sys.modules.get('websearch')
        with ws.task_scope('director'):
            w._tcount(lumo_route('model') or 'gemini-3.5-flash-lite')
    except Exception:
        pass


LUMO_OPEN = {'t': 0}


def lumo_open(page):
    """the panel's Studio button: bring the window up; the page polls status and switches to Lumo"""
    LUMO_OPEN['t'] = int(time.time() * 1000)
    try:
        w = WINDOW.get('w')
        if w is not None:
            w.restore(); w.show()
    except Exception:
        pass


# ---------------------------------------------------------------- engines
class Engine:
    def __init__(self, key, title):
        self.key, self.title = key, title
        self.proc = None
        self.started_by_us = False
        self.msg = ''
        self.err = ''
        self.port = 0
        self.version = ''
        self.t_start = 0
        self.lock = threading.Lock()

    def logfile(self):
        os.makedirs(LOGS, exist_ok=True)
        return os.path.join(LOGS, self.key + '.log')

    def spawn(self, args, cwd, minimized=False):
        lf = open(self.logfile(), 'ab')
        lf.write(('\n==== %s start: %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), ' '.join(args))).encode('utf-8'))
        lf.flush()
        kw = {}
        if WIN:
            kw['creationflags'] = NOWIN
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        self.proc = subprocess.Popen(args, cwd=cwd, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **kw)
        self.started_by_us = True
        self.t_start = time.time()

    def stop(self):
        with self.lock:
            p = self.proc
            if p and p.poll() is None:
                try:
                    p.terminate(); p.wait(6)
                except Exception:
                    try:
                        p.kill()
                    except Exception:
                        pass
            self.proc = None
            self.started_by_us = False
            return {'ok': True}

    def tail(self, n=120):
        try:
            with open(self.logfile(), 'rb') as f:
                f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 60000))
                return '\n'.join(f.read().decode('utf-8', 'replace').splitlines()[-n:])
        except OSError:
            return ''


class MemeVaultEngine(Engine):
    """the built-in content core (library, scripts, storyboard, Flow, voice, episodes): runs inside Trilomo"""
    def ping(self):
        st = CORE.status()
        if st['state'] != 'on':
            return False
        try:
            r = http_json('http://127.0.0.1:%d/api/version' % st['port'], 1.2)
            if isinstance(r, dict) and 'v' in r:
                self.port, self.version = st['port'], str(r.get('core') or r.get('v'))
                return True
        except Exception:
            pass
        return False

    def status(self):
        st = CORE.status()
        on = self.ping()
        state = 'on' if on else {'starting': 'starting', 'migrating': 'starting', 'crashed': 'crashed'}.get(st['state'], 'off')
        if st['state'] == 'on' and not on:
            state = 'starting' if time.time() - (CORE.ST.get('t') or 0) < 20 else 'crashed'
        return {'key': self.key, 'title': self.title, 'state': state, 'found': True, 'dir': st['home'], 'port': st['port'],
                'version': self.version if on else '', 'ours': True, 'busy_by': '', 'builtin': True, 'msg': st['msg'],
                'err': st['err'], 'mode': st['mode'], 'proxy': C.cfg['ports']['mv'], 'missing': CORE.missing_packages()}

    def start(self):
        self.started_by_us = True
        return CORE.start(legacy_core_dir, C.cfg.get('core_mode') or 'inproc', sys.executable)

    def stop(self):
        self.started_by_us = False
        return CORE.stop()

    def logfile(self):
        os.makedirs(LOGS, exist_ok=True)
        return os.path.join(LOGS, 'trilomo.log' if (C.cfg.get('core_mode') or 'inproc') == 'inproc' else 'core.log')


class LumoEngine(Engine):
    """Lumo studio (rig, faces, lip-sync, director, moments, light, scene): built in since 1.0 - lumo_bridge runs it on a
    thread of Trilomo; the After Effects panel "Trilomo Lumo" talks to it through %APPDATA%/Trilomo/lumo/bridge"""
    def find_port(self):
        return LUMO.ST['port'] if LUMO.ST['state'] == 'on' else 0

    def panel(self):
        return LUMO.panel_state()

    def status(self):
        st = LUMO.status()
        self.port = st['port']
        self.version = st['version']
        return {'key': self.key, 'title': self.title, 'state': st['state'], 'found': True, 'builtin': True,
                'dir': st['res'], 'port': st['port'], 'version': st['version'], 'ours': True, 'panel': st['panel'],
                'panel_age': st['panel_age'], 'proxy': C.cfg['ports']['ms'], 'msg': st['msg'], 'err': st['err'],
                'res_ok': st['res_ok'], 'res_own': st['res_own'], 'models_ok': st['models_ok'], 'python': st['python'],
                'panel_version': st['panel_version'], 'data': st['data'], 'copy': st['copy'], 'open_t': st['open_t']}

    def start(self):
        self.started_by_us = True
        return LUMO.start(int(C.cfg['ports'].get('lumo') or 8704))

    def stop(self):
        self.started_by_us = False
        return LUMO.stop()

    def logfile(self):
        os.makedirs(LOGS, exist_ok=True)
        return os.path.join(LOGS, 'trilomo.log')


def vs_exe():
    """VoiceStudio.exe: the path in settings (a file OR its folder), else the usual install places on every drive
    (e.g. G:\\Program Files\\VoiceStudio, %LOCALAPPDATA%\\Programs\\VoiceStudio)"""
    def pick(d):
        try:
            exes = [f for f in os.listdir(d) if f.lower().endswith('.exe')]
        except OSError:
            return ''
        for f in exes:
            if f.lower() in ('voicestudio.exe', 'voice studio.exe', 'voice-studio.exe'):
                return os.path.join(d, f)
        good = [f for f in exes if not re.search(r'unins|update|crash|helper|elevate|squirrel', f, re.I)]
        return os.path.join(d, good[0]) if len(good) == 1 else ''
    c = (C.cfg.get('voicestudio_exe') or '').strip().strip('"')
    if c:
        if os.path.isfile(c):
            return c
        if os.path.isdir(c):
            return pick(c)
    if not WIN:
        return ''
    cands = [os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', n) for n in ('VoiceStudio', 'voicestudio', 'Voice Studio')]
    for drv in 'CDEFGH':
        for pf in ('Program Files', 'Program Files (x86)', ''):
            cands.append(os.path.join(drv + ':' + os.sep, pf, 'VoiceStudio') if pf else os.path.join(drv + ':' + os.sep, 'VoiceStudio'))
    for d in cands:
        if os.path.isdir(d):
            e = pick(d)
            if e:
                return e
    return ''


class VoiceEngine(Engine):
    def headers(self):
        k = (C.cfg.get('voicestudio_key') or mv_cfg().get('vs_key') or '').strip()
        return {'Authorization': 'Bearer ' + (k or 'local')}

    def status(self, deep=False):
        out = {'key': self.key, 'title': self.title, 'url': vs_base(), 'state': 'off', 'version': '', 'device': '',
               'exe': vs_exe(), 'proxy': C.cfg['ports']['vs'], 'has_ui': False}
        try:
            h = http_json(vs_base() + '/health', 1.5, headers=self.headers())
            out['state'] = 'on'
            if isinstance(h, dict):
                out['version'] = str(h.get('version') or '')
                out['device'] = str(h.get('device') or '')
        except Exception as e:
            out['err'] = str(e)[:120]
            if self.proc and self.proc.poll() is None and time.time() - self.t_start < 180:
                out['state'] = 'starting'
            return out
        out['has_ui'] = vs_has_ui()
        return out

    def start(self):
        with self.lock:
            exe = vs_exe()
            if not exe or not os.path.exists(exe):
                return {'ok': False, 'err': 'noexe'}
            kw = {}
            if WIN:
                si = subprocess.STARTUPINFO(); si.dwFlags |= 1; si.wShowWindow = 7       # SW_SHOWMINNOACTIVE
                kw['startupinfo'] = si
            self.proc = subprocess.Popen([exe], cwd=os.path.dirname(exe), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            self.started_by_us, self.t_start = True, time.time()
            return {'ok': True}


_vs_ui = {'t': 0, 'v': False}


def vs_has_ui():
    if time.time() - _vs_ui['t'] < 20:
        return _vs_ui['v']
    v = False
    try:
        u = urlparse(vs_base())
        c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=2)
        c.request('GET', '/', headers={'Accept': 'text/html'})
        r = c.getresponse()
        v = r.status == 200 and 'html' in (r.getheader('Content-Type') or '')
        c.close()
    except Exception:
        v = False
    _vs_ui.update(t=time.time(), v=v)
    return v


ENG = {'memevault': MemeVaultEngine('memevault', 'هسته‌ی محتوا'), 'mascot': LumoEngine('mascot', 'استودیو لومو'),
       'voicestudio': VoiceEngine('voicestudio', 'VoiceStudio')}


def autostart():
    a = C.cfg.get('autostart') or {}
    r = ENG['memevault'].start(); log('core start:', r)          # built in: always on
    if a.get('mascot', True):
        r = ENG['mascot'].start(); log('lumo studio start:', r)
    if a.get('voicestudio') and vs_exe():
        r = ENG['voicestudio'].start(); log('VoiceStudio start:', r)


# ---------------------------------------------------------------- phase 2: projects (one video = one folder)
import projects as PJ
PJ.init(cfg=lambda: C.cfg, memevault_dir=lambda: memevault_dir(), mv_port=lambda: mv_port(), http_json=lambda *a, **k: http_json(*a, **k),
        write_atomic=lambda *a: write_atomic(*a), log=lambda *a: log(*a), win=WIN, here=HERE)
_psum = {}

# ---------------------------------------------------------------- phase 3: live Photoshop (COM, no plugin)
import photoshop as PS

# ---------------------------------------------------------------- phase 4 + 5: live Premiere (UXP/CEP panel) + After Effects (panel + aerender)
import adobe as AD

# ---------------------------------------------------------------- phase 6: Director (native edit + render), autopilot, QC
import phase6 as P6

# ---------------------------------------------------------------- phase 8: updates from a file + install health
import updater as UP
RUN = {'no_window': False}


def quit_app(restart=False):
    """close Trilomo (the Setup asks this before replacing files); restart=True starts a fresh one first"""
    if restart:
        args = [sys.executable, os.path.join(HERE, 'trilomo.py'), '--after-update'] + (['--no-window'] if RUN['no_window'] else [])
        kw = {'creationflags': 0x00000008 | 0x00000200} if WIN else {'start_new_session': True}      # DETACHED | NEW_GROUP
        subprocess.Popen(args, cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kw)
    log('relaunch after update' if restart else 'quit requested')

    def bye():
        time.sleep(0.8)
        if not C.cfg.get('keep_engines'):
            for e in ENG.values():
                if e.started_by_us and e.key != 'voicestudio':
                    e.stop()
        try:
            if WINDOW.get('w'):
                WINDOW['w'].destroy()
        except Exception:
            pass
        time.sleep(0.5)
        os._exit(0)
    threading.Thread(target=bye, daemon=True).start()
    return {'ok': True}


def relaunch():
    return quit_app(True)


def proj_summary(pid, fresh=False):
    c = _psum.get(pid)
    if c and not fresh and time.time() - c[0] < 8:
        return c[1]
    v = PJ.summary(pid, deep=True)
    _psum[pid] = (time.time(), v)
    return v


def proj_list():
    out = []
    for pid in PJ.list_ids():
        try:
            out.append(proj_summary(pid))
        except Exception as e:
            log('project', pid, 'unreadable', repr(e))
    out.sort(key=lambda x: -(x.get('mtime') or 0))
    return out


def active_project():
    a = C.cfg.get('active_project') or ''
    if a and a in PJ.list_ids():
        return a
    return ''


# ---------------------------------------------------------------- Adobe status (which apps are installed / running)
_adobe = {'t': 0, 'v': None}
ADOBE_APPS = [('ps', 'Photoshop', 'Adobe Photoshop', 'photoshop.exe'),
              ('ae', 'After Effects', 'Adobe After Effects', 'afterfx.exe'),
              ('pr', 'Premiere Pro', 'Adobe Premiere Pro', 'adobe premiere pro.exe')]


def adobe_status():
    if time.time() - _adobe['t'] < 4 and _adobe['v']:
        return _adobe['v']
    running = set()
    if WIN:
        try:
            r = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, creationflags=NOWIN)
            for line in r.stdout.decode('mbcs', 'replace').splitlines():
                m = re.match(r'"([^"]+)"', line)
                if m:
                    running.add(m.group(1).lower())
        except Exception:
            pass
    roots = []
    if WIN:
        for env in ('ProgramFiles', 'ProgramW6432'):
            if os.environ.get(env):
                roots.append(os.path.join(os.environ[env], 'Adobe'))
    out = {}
    for key, title, prefix, exe in ADOBE_APPS:
        vers = []
        for r in dict.fromkeys(roots):
            for p in glob.glob(os.path.join(r, prefix + ' *')):
                m = re.search(r'(20\d\d)', os.path.basename(p))
                if m and (' (Beta)' not in p):
                    vers.append(m.group(1))
        if key == 'ae' and WIN:
            vers = [version for version in (AD.ae_version(d) for d in AD.ae_support_dirs(exe in running)) if version]
        out[key] = {'title': title, 'installed': sorted(set(vers)), 'running': exe in running if WIN else None}
    pst, age = ENG['mascot'].panel()
    out['ae']['mascot_panel'] = pst
    out['ae']['mascot_panel_age'] = None if age is None else round(age, 1)
    out['win'] = WIN
    _adobe.update(t=time.time(), v=out)
    return out


# ---------------------------------------------------------------- VoiceStudio quick voice (native page)
def voices_out():
    d = (C.cfg.get('voices_out') or '').strip() or os.path.join(HERE, 'voices')
    os.makedirs(d, exist_ok=True)
    return d


def vs_voices():
    v = http_json(vs_base() + '/v1/audio/voices', 8, headers=ENG['voicestudio'].headers())
    lst = v.get('voices') if isinstance(v, dict) else v
    if isinstance(v, dict) and lst is None:
        lst = v.get('data') or []
    out = []
    for x in lst or []:
        if isinstance(x, dict) and (x.get('voice_id') or x.get('id')):
            out.append({'id': x.get('voice_id') or x.get('id'), 'name': x.get('name') or x.get('voice_id') or x.get('id'),
                        'lang': x.get('language') or x.get('lang') or ''})
    mc = mv_cfg()
    return {'voices': out, 'narrator': mc.get('vs_voice_narrator') or '', 'lumo': mc.get('vs_voice_lumo') or '',
            'engine': mc.get('vs_engine') or 'voxcpm2', 'style_mode': mc.get('vs_style') or 'field'}


def vs_models():
    try:
        m = http_json(vs_base() + '/v1/models', 6, headers=ENG['voicestudio'].headers())
        return [x.get('id') for x in (m.get('data') if isinstance(m, dict) else m or []) if isinstance(x, dict)]
    except Exception:
        return []


def wav_seconds(b):
    try:
        with wave.open(io.BytesIO(b)) as w:
            return round(w.getnframes() / float(w.getframerate()), 2)
    except Exception:
        return None


def vs_speak(b):
    text = (b.get('text') or '').strip()
    if not text:
        return {'ok': False, 'err': 'notext'}
    voice = (b.get('voice') or '').strip()
    if not voice:
        return {'ok': False, 'err': 'novoice'}
    style = (b.get('style') or '').strip().strip('()')
    body = {'model': b.get('model') or mv_cfg().get('vs_engine') or 'voxcpm2', 'voice': voice, 'input': text,
            'response_format': 'wav', 'speed': float(b.get('speed') or 1.0)}
    if style:
        if (b.get('style_mode') or mv_cfg().get('vs_style') or 'field') == 'inline':
            body['input'] = '(%s) %s' % (style, text)
        else:
            body['instructions'] = style
    if b.get('seed') not in (None, ''):
        try:
            body['seed'] = int(b['seed'])
        except ValueError:
            pass
    t0 = time.time()
    raw = http_json(vs_base() + '/v1/audio/speech', 900, data=body, headers=ENG['voicestudio'].headers())
    if not isinstance(raw, (bytes, bytearray)) or raw[:4] != b'RIFF':
        return {'ok': False, 'err': 'badaudio', 'msg': str(raw)[:300]}
    name = time.strftime('%Y%m%d_%H%M%S_') + re.sub(r'[^\w\-]+', '_', (b.get('label') or voice))[:30] + '.wav'
    p = os.path.join(voices_out(), name)
    write_atomic(p, raw)
    meta = {'file': name, 'text': text, 'voice': voice, 'style': style, 'seed': body.get('seed'), 'model': body['model'],
            'sec': wav_seconds(raw), 'gen_sec': round(time.time() - t0, 1), 't': int(time.time())}
    hist = vs_history()
    hist.insert(0, meta)
    write_atomic(os.path.join(voices_out(), '_history.json'), json.dumps(hist[:300], ensure_ascii=False, indent=1))
    return dict(ok=True, **meta)


def vs_history():
    try:
        h = json.load(open(os.path.join(voices_out(), '_history.json'), encoding='utf-8'))
        return [x for x in h if os.path.isfile(os.path.join(voices_out(), x.get('file', '')))]
    except Exception:
        return []


# ---------------------------------------------------------------- home: recent work of the engines
def recent_work():
    out = []
    d = memevault_dir()
    if d:
        ep = os.path.join(d, 'episodes')
        try:
            for n in os.listdir(ep):
                p = os.path.join(ep, n)
                if os.path.isdir(p):
                    files = []
                    for r, _, fs in os.walk(p):
                        files += [os.path.join(r, f) for f in fs]
                        if len(files) > 400:
                            break
                    mt = max([os.path.getmtime(f) for f in files] + [os.path.getmtime(p)])
                    m = re.match(r'([^_]+)_(.*)', n)
                    out.append({'src': 'memevault', 'id': m.group(1) if m else n, 'title': (m.group(2) if m else n).replace('_', ' '),
                                'mtime': int(mt), 'files': len(files),
                                'has': {k: any(k in os.path.basename(f).lower() for f in files) for k in ('voice', 'wav', 'xml', 'srt', 'mp4')}})
        except OSError:
            pass
    out.sort(key=lambda x: -x['mtime'])
    return out[:12]


# ---------------------------------------------------------------- reverse proxies for the engines (same-origin roots)
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailers', 'transfer-encoding', 'upgrade'}
EMBED_TAG = b'<script src="/__trilomo/embed.js?e=%s" data-hub="%d" data-skin="%d"></script>'


def proxy_target(eng):
    if eng == 'mv':
        return ('127.0.0.1', mv_port())
    if eng == 'ms':
        p = ENG['mascot'].port or ENG['mascot'].find_port()
        return ('127.0.0.1', p) if p else None
    if eng == 'vs':
        u = urlparse(vs_base())
        return (u.hostname or '127.0.0.1', u.port or 80)
    return None


def make_proxy(eng):
    class P(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def _offline(self):
            if 'text/html' not in (self.headers.get('Accept') or ''):
                self.send_response(503); self.send_header('Content-Length', '0'); self.send_header('Cache-Control', 'no-store'); self.end_headers()
                return
            body = ('<!doctype html><meta charset=utf-8><body style="background:#0e1412;color:#e9e2d4;font:15px sans-serif;'
                    'display:grid;place-items:center;height:100vh;margin:0"><div style="text-align:center">'
                    '<div style="font-size:42px">⏳</div><p>این بخش هنوز روشن نیست…</p>'
                    '<script>setTimeout(()=>location.reload(),2500)</script></div>').encode('utf-8')
            self.send_response(503)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _asset(self):
            rel = urlparse(self.path).path[len('/__trilomo/'):]
            fp = os.path.normpath(os.path.join(WEB, rel))
            try:
                if not fp.startswith(WEB):
                    raise OSError
                body = open(fp, 'rb').read()
            except OSError:
                body = b''
            ct = mimetypes.guess_type(fp)[0] or 'application/octet-stream'
            if fp.endswith('.js'):
                ct = 'application/javascript; charset=utf-8'
            if fp.endswith('.woff2'):
                ct = 'font/woff2'
            self.send_response(200 if body else 404)
            self.send_header('Content-Type', ct)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(body)

        def _tunnel(self, tgt):
            """WebSocket / any Upgrade: raw two-way pipe"""
            try:
                up = socket.create_connection(tgt, timeout=10)
            except OSError:
                return self._offline()
            lines = ['%s %s %s' % (self.command, self.path, self.request_version)]
            for k, v in self.headers.items():
                if k.lower() == 'host':
                    v = '%s:%d' % tgt
                elif k.lower() == 'origin':
                    v = 'http://%s:%d' % tgt
                lines.append('%s: %s' % (k, v))
            up.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            cl = self.connection
            up.settimeout(None); cl.settimeout(None)

            def pipe(a, b):
                try:
                    while True:
                        d = a.recv(65536)
                        if not d:
                            break
                        b.sendall(d)
                except OSError:
                    pass
                finally:
                    for s in (a, b):
                        try:
                            s.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
            t = threading.Thread(target=pipe, args=(up, cl), daemon=True); t.start()
            pipe(cl, up)
            t.join(2)
            self.close_connection = True

        def _go(self):
            if self.path.startswith('/__trilomo/'):
                return self._asset()
            if eng == 'ms' and self.path.startswith('/api/bye'):
                # an embedded frame reloading must never shut Mascot Studio down (your own Studio window is not affected)
                self.send_response(204); self.send_header('Content-Length', '0'); self.end_headers()
                return
            tgt = proxy_target(eng)
            if not tgt:
                return self._offline()
            if 'upgrade' in (self.headers.get('Connection') or '').lower():
                return self._tunnel(tgt)
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n) if n else None
            hdr = {}
            for k, v in self.headers.items():
                kl = k.lower()
                if kl in HOP or kl in ('host', 'accept-encoding', 'content-length'):
                    continue
                if kl == 'origin':
                    v = 'http://%s:%d' % tgt
                if kl == 'referer':
                    v = re.sub(r'^https?://[^/]+', 'http://%s:%d' % tgt, v)
                hdr[k] = v
            hdr['Host'] = '%s:%d' % tgt
            if body is not None:
                hdr['Content-Length'] = str(len(body))
            r = None
            script_request = self.command == 'POST' and (self.path == '/api/write' or self.path.startswith(('/api/script/', '/api/write/')))
            for attempt in range(3):            # a busy engine (small listen backlog, many images at once): retry, never fake "offline"
                try:
                    c = http.client.HTTPConnection(tgt[0], tgt[1], timeout=2700 if script_request else 900)
                    c.request(self.command, self.path, body=body, headers=hdr)
                    r = c.getresponse()
                    break
                except (ConnectionRefusedError, socket.timeout, OSError, http.client.HTTPException) as error:
                    try:
                        c.close()
                    except Exception:
                        pass
                    if (script_request and not isinstance(error, ConnectionRefusedError)) or attempt == 2 or not port_open(tgt[1], tgt[0], 0.5):
                        break
                    time.sleep(0.15 * (attempt + 1))
            if r is None:
                return self._offline()
            ct = (r.getheader('Content-Type') or '').lower()
            inject = 'text/html' in ct and self.command == 'GET' and r.status == 200 and not getattr(self, '_via_cx', False)
            self.send_response(r.status, r.reason)
            for k, v in r.getheaders():
                kl = k.lower()
                if kl in HOP or kl == 'x-frame-options' or (inject and kl == 'content-length'):
                    continue
                if kl == 'content-security-policy':
                    v = re.sub(r'frame-ancestors[^;]*;?', '', v).strip()
                    if not v:
                        continue
                if kl == 'location':
                    v = re.sub(r'^https?://(127\.0\.0\.1|localhost):%d' % tgt[1], '', v)
                    if getattr(self, '_via_cx', False) and v.startswith('/'):
                        v = '/cx' + v
                self.send_header(k, v)
            if inject:
                data = r.read()
                tag = EMBED_TAG % (eng.encode(), C.cfg['ports']['hub'], 1 if C.cfg.get('engine_skin', True) else 0)
                low = data.lower()
                i = low.find(b'</head>')
                data = data[:i] + tag + data[i:] if i >= 0 else tag + data
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                c.close()
                return
            length = r.getheader('Content-Length')
            chunked = length is None and self.command != 'HEAD' and r.status not in (204, 304)
            if chunked:
                self.send_header('Transfer-Encoding', 'chunked')
            self.end_headers()
            try:
                while self.command != 'HEAD':
                    d = r.read1(65536) if hasattr(r, 'read1') else r.read(65536)
                    if not d:
                        break
                    if chunked:
                        self.wfile.write(b'%x\r\n%s\r\n' % (len(d), d))
                    else:
                        self.wfile.write(d)
                    self.wfile.flush()
                if chunked:
                    self.wfile.write(b'0\r\n\r\n')
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True
            finally:
                c.close()

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _go
    return P


# 0.10.6: the native content pages call the built-in content core through the hub itself (/cx/... -> core, same origin)
CXP = make_proxy('mv')


def ok(**k):
    return dict(ok=True, **k)


class Hub(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.path.startswith('/api/bridge/'):            # the Premiere panels (CEP page = file:// origin)
            self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def file(self, p, ctype=None):
        if not os.path.isfile(p):
            return self.send(404, 'not found', 'text/plain')
        size = os.path.getsize(p)
        ctype = ctype or mimetypes.guess_type(p)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype.endswith('javascript'):
            ctype += '; charset=utf-8'
        rng = self.headers.get('Range')
        a, b = 0, size - 1
        code = 200
        if rng:
            m = re.match(r'bytes=(\d*)-(\d*)', rng)
            if m:
                if m.group(1):
                    a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else size - 1
                else:
                    a = max(0, size - int(m.group(2) or 0))
                b = min(b, size - 1); code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(b - a + 1))
        self.send_header('Cache-Control', 'no-cache')
        if code == 206:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, size))
        self.end_headers()
        if self.command == 'HEAD':
            return
        with open(p, 'rb') as f:
            f.seek(a); left = b - a + 1
            while left > 0:
                d = f.read(min(65536, left))
                if not d:
                    break
                self.wfile.write(d); left -= len(d)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode('utf-8') or '{}')
        except ValueError:
            return {}

    _offline, _tunnel, _asset = CXP._offline, CXP._tunnel, CXP._asset

    def _cx(self):
        self._via_cx = True
        self.path = self.path[3:] or '/'
        return CXP._go(self)

    def do_HEAD(self):
        if self.path.startswith('/cx/'):
            return self._cx()
        self.do_GET()

    def do_OPTIONS(self):                                  # CORS preflight - only for the panel bridge
        self.send_response(204 if self.path.startswith('/api/bridge/') else 403)
        if self.path.startswith('/api/bridge/'):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.send_header('Access-Control-Max-Age', '600')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/cx/'):
            return self._cx()
        u = urlparse(self.path)
        p, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if p == '/' or p == '/index.html':
                return self.file(os.path.join(WEB, 'index.html'))
            if p.startswith('/web/'):
                fp = os.path.normpath(os.path.join(WEB, p[5:]))
                if not fp.startswith(WEB):
                    return self.send(403, 'no', 'text/plain')
                return self.file(fp)
            if p == '/api/ping':
                return self.send(200, {'app': 'Trilomo', 'v': VERSION})
            if p == '/api/state':
                return self.send(200, api_state())
            if p == '/api/engines':
                return self.send(200, {k: e.status() for k, e in ENG.items()})
            if p == '/api/adobe':
                return self.send(200, adobe_status())
            if p == '/api/log':
                e = ENG.get(q.get('e', ''))
                if q.get('e') == 'trilomo':
                    try:
                        txt = '\n'.join(open(os.path.join(LOGS, 'trilomo.log'), encoding='utf-8', errors='replace').read().splitlines()[-150:])
                    except OSError:
                        txt = ''
                    return self.send(200, {'text': txt})
                return self.send(200, {'text': e.tail() if e else ''})
            if p == '/api/log/bundle':  # 1.4.8: 📋 copy log
                return self.send(200, log_bundle(q.get('n') or 400))
            if p == '/api/config':
                return self.send(200, C.cfg)
            if p == '/api/models':
                return self.send(200, core_call('/api/route/info'))
            if p == '/api/core/info':
                return self.send(200, ok(core=CORE.status(), migration=CORE.migration_report(), data_home=CORE.data_home(),
                                         models_dir=CORE.models_dir(), missing=CORE.missing_packages()))
            if p == '/api/update/state':
                return self.send(200, UP.state())
            if p == '/api/setup/check':
                r = UP.check(); r['env'] = dict(UP.ENVJOB)
                return self.send(200, r)
            if p == '/api/recent':
                return self.send(200, {'items': recent_work()})
            if p == '/api/vs/voices':
                try:
                    return self.send(200, ok(**vs_voices(), models=vs_models()))
                except Exception as e:
                    return self.send(200, {'ok': False, 'err': 'offline', 'msg': str(e)[:200]})
            if p == '/api/vs/history':
                return self.send(200, {'items': vs_history()})
            if p == '/api/vs/audio':
                fn = os.path.basename(q.get('f', ''))
                return self.file(os.path.join(voices_out(), fn), 'audio/wav')
            if p == '/api/projects':
                return self.send(200, {'root': PJ.root(), 'active': active_project(), 'items': proj_list()})
            if p == '/api/project':
                try:
                    d = PJ.detail(q.get('id', ''))
                    _psum.pop(d['id'], None)
                    return self.send(200, ok(**d))
                except (FileNotFoundError, ValueError):
                    return self.send(200, {'ok': False, 'err': 'notfound'})
            if p == '/api/project/file':
                try:
                    fp = PJ.file_path(q.get('id', ''), q.get('p', ''), q.get('src', ''))
                except (FileNotFoundError, ValueError):
                    return self.send(404, 'not found', 'text/plain')
                return self.file(fp)
            if p == '/api/downloads':
                return self.send(200, PJ.downloads_recent())
            if p == '/api/ps/state':
                return self.send(200, PS.state(q.get('id') or active_project()))
            if p == '/api/pr/state':
                return self.send(200, AD.pr_state(q.get('id') or active_project()))
            if p == '/api/ae/state':
                return self.send(200, AD.ae_state(q.get('id') or active_project()))
            if p == '/api/bridge/info':
                return self.send(200, AD.bridge_info())
            if p == '/api/bridge/pr/next':
                return self.send(200, AD.pr_next(q.get('panel', '')))
            if p == '/api/mv/choices':
                return self.send(200, PJ.mv_choices())
            if (p.startswith('/api/cut') or p == '/api/live' or p.startswith('/api/qa') or p.startswith('/api/predict') or p.startswith('/api/iterate') or p.startswith('/api/music') or p == '/api/policy' or p in ('/api/auto', '/api/qc', '/api/activity', '/api/board', '/api/auto/cats')) and P6.get(self, p, q):
                return
            if p == '/api/parity':
                fp = os.path.join(HERE, 'PARITY.json')
                return self.file(fp, 'application/json') if os.path.isfile(fp) else self.send(200, {})
            return self.send(404, 'not found', 'text/plain')
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            log('GET', p, 'failed', repr(e), traceback.format_exc()[-600:])
            try:
                self.send(500, {'ok': False, 'err': 'server', 'msg': str(e)})
            except Exception:
                pass

    def do_POST(self):
        if self.path.startswith('/cx/'):
            return self._cx()
        u = urlparse(self.path)
        p = u.path
        if p == '/api/project/upload':                 # raw file body (drag & drop into the drawer)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                rel = PJ.save_upload(q.get('id', ''), q.get('name', ''), q.get('dest', ''), self.rfile, int(self.headers.get('Content-Length') or 0))
                _psum.pop(q.get('id', ''), None)
                return self.send(200, ok(rel=rel))
            except Exception as e:
                log('upload failed', repr(e))
                self.close_connection = True
                return self.send(200, {'ok': False, 'err': 'upload', 'msg': str(e)[:200]})
        if p == '/api/predict/csv':                    # 0.10.4: YouTube Studio export (zip / csv, raw body)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                r = P6.PRED.import_csv(self.rfile.read(min(n, 60 * 1024 * 1024)), q.get('name', ''))
            except Exception as e:
                r = {'ok': False, 'err': 'upload', 'msg': str(e)[:200]}
            return self.send(200, r)
        if p == '/api/qa/kit/upload':                  # 0.10: the face-style kit image (raw body)
            try:
                r = P6.QA.upload_kit(self.rfile, int(self.headers.get('Content-Length') or 0))
            except Exception as e:
                r = {'ok': False, 'err': 'upload', 'msg': str(e)[:200]}
            return self.send(200, r)
        if p == '/api/board/upload':                   # v0.9: your own image for one storyboard shot (raw body)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                r = P6.BOARD.upload(q.get('id', ''), q.get('key', ''), q.get('name', ''), self.rfile, int(self.headers.get('Content-Length') or 0))
            except Exception as e:
                log('board upload failed', repr(e))
                r = {'ok': False, 'err': 'upload', 'msg': str(e)[:200]}
            if not r.get('ok'):
                self.close_connection = True
            return self.send(200, r)
        if p == '/api/update/upload':                  # raw zip body (drop a package on the window)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            n = int(self.headers.get('Content-Length') or 0)
            name = re.sub(r'[^\w.\-]+', '_', os.path.basename(q.get('name') or 'package.zip'))[-120:] or 'package.zip'
            if not name.lower().endswith('.zip') or n <= 0 or n > 2_000_000_000:
                self.close_connection = True
                return self.send(200, {'ok': False, 'err': 'notzip', 'msg': 'فقط فایل زیپ آپدیت'})
            dst = os.path.join(UP.incoming_dir(), name)
            try:
                with open(dst, 'wb') as f:
                    left = n
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        f.write(chunk); left -= len(chunk)
                return self.send(200, UP.inspect(dst))
            except Exception as e:
                log('update upload failed', repr(e))
                self.close_connection = True
                return self.send(200, {'ok': False, 'err': 'upload', 'msg': str(e)[:200]})
        b = self.body()
        try:
            if p == '/api/ytwin':                       # 1.5.5: YouTube sign-in in a window of this app
                r = yt_window(bool(b.get('start')))
                if r['state'] != 'nowin':
                    r['have'] = bool(core_call('/api/yt/login', {'start': 0}).get('have'))
                return self.send(200, r)
            if p == '/api/update/inspect':
                return self.send(200, UP.inspect(b.get('path') or ''))
            if p == '/api/update/apply':
                return self.send(200, UP.apply(b.get('pkg') or ''))
            if p == '/api/update/rollback':
                return self.send(200, UP.rollback(b.get('id') or ''))
            if p == '/api/update/restart':
                return self.send(200, relaunch())
            if p == '/api/app/quit':
                return self.send(200, quit_app(False))
            if p == '/api/setup/fix':
                if b.get('k') == 'settings':
                    return self.send(200, {'ok': True, 'go': 'settings'})
                return self.send(200, UP.fix(b.get('k') or ''))
            if p == '/api/engine':
                e = ENG.get(b.get('e', ''))
                if not e:
                    return self.send(400, {'ok': False, 'err': 'noengine'})
                act = b.get('do')
                if act == 'start':
                    return self.send(200, e.start())
                if act == 'stop':
                    return self.send(200, e.stop())
                if act == 'restart':
                    e.stop(); time.sleep(0.6)
                    return self.send(200, e.start())
                return self.send(400, {'ok': False, 'err': 'noaction'})
            if p == '/api/models/save':
                return self.send(200, core_call('/api/route/save', b))
            if p.startswith('/api/gap/'):  # 1.3.7 GapGPT (the test can wait for one real answer)
                return self.send(200, core_call(p, b, timeout=900 if p == '/api/gap/test' else 200))
            if p == '/api/config':
                allowed = {k: v for k, v in b.items() if k in DEFAULTS}
                for k in ('memevault_dir', 'mascot_dir'):
                    if k in allowed:
                        _found.pop('mv' if k.startswith('meme') else 'ms', None)
                save_cfg(allowed)
                LUMO.write_paths()
                return self.send(200, ok(cfg=C.cfg))
            if p == '/api/redetect':
                _found.clear()
                LUMO.write_paths()
                return self.send(200, ok(mv=memevault_dir(), ms=LUMO.res_dir()))
            if p == '/api/mv/fixport':
                # 0.10: the core is built in and picks a free port itself -> just restart it
                ENG['memevault'].stop()
                return self.send(200, ok(old=0, new=0, start=ENG['memevault'].start()))
            if p == '/api/vs/speak':
                try:
                    return self.send(200, vs_speak(b))
                except urllib.error.HTTPError as e:
                    return self.send(200, {'ok': False, 'err': 'http%d' % e.code, 'msg': e.read().decode('utf-8', 'replace')[:300]})
                except Exception as e:
                    return self.send(200, {'ok': False, 'err': 'offline', 'msg': str(e)[:200]})
            if p == '/api/vs/delete':
                fn = os.path.basename(b.get('f', ''))
                fp = os.path.join(voices_out(), fn)
                if fn and os.path.isfile(fp):
                    os.remove(fp)
                return self.send(200, ok())
            if p.startswith('/api/lumo/'):
                act = p[len('/api/lumo/'):]
                if act == 'install_panel':
                    return self.send(200, LUMO.install_panel(str(b.get('ae') or '')))
                if act == 'copy_res':
                    return self.send(200, LUMO.copy_resources())
                if act == 'paths':
                    return self.send(200, ok(paths=LUMO.write_paths()))
                if act == 'status':
                    return self.send(200, ok(**LUMO.status()))
                return self.send(404, {'ok': False, 'err': 'unknown'})
            if p == '/api/open':
                # open a folder/file in Explorer (only folders Trilomo knows)
                what = b.get('what')
                if what == 'url':                             # Google sign-in for the read-only Analytics link: system browser
                    u = str(b.get('url') or '')
                    if not re.match(r'^https://(accounts\.google\.com/|(www\.|m\.)?youtube\.com/(watch\?v=|shorts/)|youtu\.be/)', u):  # 1.5.9: + a YouTube video (big preview «↗ in my browser»)
                        return self.send(200, {'ok': False, 'err': 'url'})
                    import webbrowser
                    webbrowser.open(u)
                    return self.send(200, ok())
                target = {'memevault': memevault_dir(), 'data': CORE.data_home(), 'mascot': LUMO.res_dir() or LUMO.data_dir(), 'lumo': LUMO.data_dir(), 'voices': voices_out(), 'logs': LOGS,
                          'trilomo': HERE, 'projects': PJ.root(create=True)}.get(what, '')
                try:
                    if what == 'project':                     # a project folder, or one of its stage folders
                        base = PJ._pdir(b.get('id', ''))
                        target = PJ._inside(base, b.get('sub') or '.')
                        os.makedirs(target, exist_ok=True)
                    elif what in ('file', 'reveal'):          # a file of the project / of the linked MemeVault episode
                        target = PJ.file_path(b.get('id', ''), b.get('p', ''), b.get('src', ''))
                        if what == 'reveal' and WIN and os.path.exists(target):
                            subprocess.Popen(['explorer', '/select,', os.path.normpath(target)])
                            return self.send(200, ok(path=target))
                except (FileNotFoundError, ValueError):
                    target = ''
                if target and os.path.exists(target):
                    if WIN:
                        os.startfile(target)
                    return self.send(200, ok(path=target))
                return self.send(200, {'ok': False, 'err': 'nopath'})
            if p.startswith('/api/project/'):
                return self.send(200, project_post(p[len('/api/project/'):], b))
            if p in ('/api/pr/do', '/api/ae/do'):
                if not b.get('id') and b.get('act') not in ('install', 'ping', 'cancel', 'cfg'):
                    b['id'] = active_project()
                return self.send(200, AD.do(p[5:7], b))
            if p == '/api/bridge/pr/hello':
                return self.send(200, AD.pr_hello(b))
            if p == '/api/bridge/pr/done':
                return self.send(200, AD.pr_done(b))
            if p == '/api/ps/do':
                if not b.get('id') and b.get('act') not in ('launch', 'ping', 'actions', 'cancel', 'cfg'):
                    b['id'] = active_project()
                return self.send(200, PS.do(b))
            r6 = P6.post(p, b) if (p in ('/api/cut/do', '/api/auto/do', '/api/board/do', '/api/live/do', '/api/music/do', '/api/policy/do') or p.startswith('/api/qa/') or p.startswith('/api/predict') or p.startswith('/api/iterate')) else None
            if r6 is not None:
                return self.send(200, r6)
            if p == '/api/pick_folder':
                return self.send(200, pick_folder(b.get('title') or ''))
            if p == '/api/pick_file':
                return self.send(200, pick_file(b.get('title') or ''))
            return self.send(404, {'ok': False, 'err': 'notfound'})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            log('POST', p, 'failed', repr(e), traceback.format_exc()[-600:])
            try:
                self.send(500, {'ok': False, 'err': 'server', 'msg': str(e)})
            except Exception:
                pass


def project_post(act, b):
    pid = b.get('id', '')
    try:
        if act == 'new':
            if b.get('sid') not in (None, ''):
                have = PJ.linked_sids().get(int(b['sid']))
                if have:                                   # this MemeVault episode already has a project: just open it
                    save_cfg({'active_project': have})
                    return ok(id=have, existed=True)
                if not (b.get('title') or '').strip():
                    s0 = PJ.mv_script(int(b['sid']))
                    b['title'] = PJ._title_of(s0) if s0 else ''
            new = PJ.create(b.get('title', ''), b.get('format', 'short'), b.get('mode', 'auto'), b.get('checkpoints'),
                            b.get('sid'), b.get('topic', ''))
            save_cfg({'active_project': new})
            return ok(id=new)
        if act == 'activate':
            if pid and pid not in PJ.list_ids():
                return {'ok': False, 'err': 'notfound'}
            save_cfg({'active_project': pid})
            return ok()
        if act == 'update':
            PJ.update(pid, {k: v for k, v in b.items() if k != 'id'})
        elif act == 'stage':
            PJ.set_stage(pid, b.get('stage'), b.get('manual'))
        elif act == 'link':
            PJ.link(pid, b.get('sid'))
        elif act == 'dismiss':
            PJ.dismiss(pid, b.get('sid'))
        elif act == 'migrate':
            made = PJ.migrate()
            if made and not active_project():
                save_cfg({'active_project': made[-1]})
            return ok(made=made)
        elif act == 'move':
            rel = PJ.inbox_move(pid, b.get('rel', ''), b.get('dest', ''))
            _psum.pop(pid, None)
            return ok(rel=rel)
        elif act == 'pull':
            n = PJ.pull_downloads(pid, b.get('names') or [])
            _psum.pop(pid, None)
            return ok(n=n)
        else:
            return {'ok': False, 'err': 'noaction'}
        _psum.pop(pid, None)
        return ok()
    except FileNotFoundError:
        return {'ok': False, 'err': 'notfound'}
    except ValueError as e:
        return {'ok': False, 'err': 'bad', 'msg': str(e)}
    except OSError as e:
        return {'ok': False, 'err': 'disk', 'msg': str(e)[:200]}


# ---------------------------------------------------------------- 1.4.8: 📋 copy log (Settings) - one text with everything needed for help
_SECRET_K = re.compile(r'(api_?key|apikey|^key$|keys$|_key$|token|secret|passw|cookie|auth|session|bearer|cred)', re.I)
_SECRET_V = [(re.compile(r'AIza[0-9A-Za-z_\-]{20,}'), 'AIza***'), (re.compile(r'\bsk-[A-Za-z0-9_\-]{12,}'), 'sk-***'),
             (re.compile(r'\bnvapi-[A-Za-z0-9_\-]{12,}'), 'nvapi-***'), (re.compile(r'(?i)(bearer\s+)[A-Za-z0-9._\-]{12,}'), r'\1***'),
             (re.compile(r'(?i)\b((?:api_?key|token|key|password|secret)=)[^&\s"\']+'), r'\1***'),
             (re.compile(r'\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]+'), 'jwt***'),
             (re.compile(r'[A-Za-z0-9._%+\-]{2,}@[A-Za-z0-9.\-]+\.[a-z]{2,}'), '***@***')]


def mask_secrets(o, k='', inherit=False):
    """config without keys / tokens / cookies: a secret becomes '***' (+ its last 3 characters so you can tell keys apart)"""
    sec = inherit or bool(_SECRET_K.search(k))
    if isinstance(o, dict):
        return {kk: mask_secrets(v, str(kk), sec) for kk, v in o.items()}
    if sec and not isinstance(o, (bool, int, float)) and o not in (None, ''):
        if isinstance(o, list):
            return ['***' + (str(x)[-3:] if len(str(x)) > 12 else '') for x in o]
        return '***' + (str(o)[-3:] if len(str(o)) > 12 else '')
    if isinstance(o, list):
        return [mask_secrets(v, k) for v in o]
    if isinstance(o, str):
        return mask_text(o)
    return o


def mask_text(t):
    for rx, rep in _SECRET_V:
        t = rx.sub(rep, t)
    return t


def _tail_file(fp, n):
    try:
        with open(fp, 'rb') as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 400000))
            return '\n'.join(f.read().decode('utf-8', 'replace').splitlines()[-n:])
    except OSError:
        return ''


def log_bundle(n=400):
    import platform
    n = max(50, min(3000, int(n or 400)))
    out = ['=== Trilomo log bundle ===', 'Trilomo %s · %s' % (VERSION, time.strftime('%Y-%m-%d %H:%M:%S')),
           'OS: %s · Python %s · %s' % (platform.platform(), platform.python_version(), 'frozen' if getattr(sys, 'frozen', False) else sys.executable),
           'folder: %s' % HERE]
    out.append('\n--- engines ---')
    for k, e in ENG.items():
        try:
            st = e.status()
            out.append('%-12s %-9s v%s port %s %s%s' % (k, st.get('state'), st.get('version') or '-', st.get('port') or '-',
                                                       ('err: ' + str(st.get('err'))[:200]) if st.get('err') else '',
                                                       (' missing: ' + ', '.join(st.get('missing') or [])) if st.get('missing') else ''))
        except Exception as ex:
            out.append('%-12s status failed: %s' % (k, ex))
    try:
        out.append('\n--- core ---\n' + json.dumps(mask_secrets(CORE.status()), ensure_ascii=False, default=str)[:3000])
    except Exception as ex:
        out.append('core status failed: %s' % ex)
    try:
        v = core_call('/api/vox/status', timeout=4)
        if isinstance(v, dict) and 'engine_pref' in v:
            out.append('\n--- voice ---\n' + json.dumps({k: v.get(k) for k in ('engine_pref', 'engine', 'why', 'local', 'install', 'profile', 'py')},
                                                         ensure_ascii=False, default=str)[:3000])
    except Exception:
        pass
    out.append('\n--- config (secrets hidden) ---\n' + json.dumps(mask_secrets(C.cfg), ensure_ascii=False, indent=1, default=str)[:20000])
    out.append('\n--- trilomo.log (last %d lines) ---\n' % n + _tail_file(os.path.join(LOGS, 'trilomo.log'), n))
    if os.path.isfile(os.path.join(LOGS, 'core.log')):
        out.append('\n--- core.log (last %d lines) ---\n' % n + _tail_file(os.path.join(LOGS, 'core.log'), n))
    for k, e in ENG.items():
        try:
            fp = e.logfile()
        except Exception:
            continue
        if fp and os.path.basename(fp) not in ('trilomo.log', 'core.log') and os.path.isfile(fp):
            out.append('\n--- %s log (last 120 lines) ---\n' % k + e.tail(120))
    if os.path.isfile(os.path.join(LOGS, 'env_trilomo.log')):
        out.append('\n--- env_trilomo.log (last 40 lines) ---\n' + _tail_file(os.path.join(LOGS, 'env_trilomo.log'), 40))
    txt = mask_text('\n'.join(out))
    if len(txt) > 600000:
        txt = txt[:100000] + '\n\n[... cut ...]\n\n' + txt[-480000:]
    return {'text': txt, 'name': 'trilomo_log_%s_%s.txt' % (VERSION, time.strftime('%Y%m%d_%H%M')), 'lines': txt.count('\n') + 1}


def api_state():
    mc = mv_cfg()
    keys = mc.get('keys') or {}
    gem = 1 if (keys.get('gemini') or '').strip() else 0
    gem += len([k for k in (mc.get('gemini_extra') or []) if str(k).strip()])
    return {'v': VERSION, 'win': WIN, 'native': bool(WINDOW.get('w')), 'engines': {k: e.status() for k, e in ENG.items()},
            'adobe': adobe_status(), 'gemini_keys': gem, 'cfg': {k: C.cfg.get(k) for k in ('theme', 'sidebar', 'first_run_done', 'ports')},
            'mv_subs': mc.get('subs', 0), 'mv_phase': mc.get('story_phase', ''), 'project': _state_project(), 'bridges': _bridges()}


def _bridges():
    try:
        b = AD.ae_beat() or {}
        return {'pr': sorted(AD.pr_alive()), 'ae': bool(b.get('alive')), 'jobs': len(AD.PRQ.busy()) + len(AD.AEQ.busy()) + len(AD.RQ.busy())}
    except Exception:
        return {'pr': [], 'ae': False, 'jobs': 0}


def _state_project():
    a = active_project()
    out = {'root': PJ.root(), 'active': None, 'suggest': None, 'count': len(PJ.list_ids())}
    if a:
        try:
            out['active'] = proj_summary(a)
            out['suggest'] = PJ.suggest_link(a)
        except Exception as e:
            log('active project', a, repr(e))
    return out


# ---------------------------------------------------------------- native window
WINDOW = {}

# ---------------------------------------------------------------- 1.5.5: YouTube sign-in inside the app's own window
# A small window of THIS app opens Google's sign-in for YouTube. It shares the app's browser storage, so the YouTube
# previews of the meme cards are signed in too (YouTube stops asking «are you a bot»). When you are in, the window
# closes by itself and its YouTube cookies are also handed to yt-dlp (only used when YouTube refuses a download).
YT_SIGNIN = 'https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F'
YT_NEED = ('SAPISID', '__Secure-3PAPISID', '__Secure-1PAPISID', 'LOGIN_INFO')
YTW = {'state': 'idle', 'msg': '', 'closed': False, 'win': None}


def yt_cookie_list(raw):
    """pywebview get_cookies() (a list of SimpleCookie) -> plain dicts for the core's ytcookies.write"""
    import email.utils
    out = []
    for sc in raw or []:
        for name, m in sc.items():
            exp = 0
            try:
                if m['expires']:
                    exp = int(email.utils.parsedate_to_datetime(str(m['expires'])).timestamp())
            except Exception:
                exp = 0
            out.append({'name': name, 'value': m.value, 'domain': m['domain'] or '.youtube.com', 'path': m['path'] or '/',
                        'secure': bool(m['secure']), 'expires': exp})
    return out


def _ytw_watch(win, wait=900, step=2.0):
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(step)
        if YTW.get('closed'):
            if YTW['state'] != 'done':
                YTW.update(state='error', msg='پنجره‌ی ورود بسته شد. هر وقت خواستی دوباره «🔑 ورود یوتیوب» را بزن.')
            return
        try:
            url = win.get_current_url() or ''
            if re.match(r'^https://accounts\.google\.com/.*(/rejected|/disallowed|deniedsigninrejected)', url):   # 1.5.9: «this browser or app may not be secure»
                YTW.update(state='error', fallback='chrome',
                           msg='گوگل ورود داخل پنجره‌ی برنامه را قبول نکرد («این مرورگر امن نیست»). ورود از راه کروم روبات باز می‌شود: دانلود میم‌ها درست می‌شود؛ پیش‌نمایش را با «↗ در مرورگر خودم» ببین.')
                try:
                    win.destroy()
                except Exception:
                    pass
                return
            if not re.match(r'^https://(www\.|m\.)?youtube\.com/', url):
                continue
            cks = yt_cookie_list(win.get_cookies())
        except Exception as e:
            log('yt sign-in window:', repr(e))
            continue
        if not any(c['name'] in YT_NEED for c in cks):
            continue                                       # on youtube.com but not signed in yet
        r = core_call('/api/yt/cookies', {'cookies': cks})
        YTW.update(state='done', msg='ورود یوتیوب انجام شد ✓ پیش‌نمایش و دانلود میم‌ها از همین حساب استفاده می‌کنند.' if r.get('ok') else
                   'وارد شدی ✓ پیش‌نمایش‌ها درست می‌شوند. (برای دانلود ذخیره نشد: %s)' % str(r.get('msg') or r.get('error') or '')[:80])
        time.sleep(1.2)
        try:
            win.destroy()
        except Exception:
            pass
        return
    YTW.update(state='error', msg='ورود تا ۱۵ دقیقه تمام نشد. هر وقت آماده بودی دوباره بزن.')
    try:
        win.destroy()
    except Exception:
        pass


def yt_window(start=False):
    """start (or show) the sign-in window; without the app window -> state 'nowin' (the page then uses the old robot-Chrome way)"""
    if start:
        if not WINDOW.get('w'):
            return {'state': 'nowin', 'msg': ''}
        if YTW['state'] == 'need_login' and YTW.get('win') and not YTW.get('closed'):
            try:
                YTW['win'].show(); YTW['win'].restore()
            except Exception:
                pass
            return {k: YTW[k] for k in ('state', 'msg')}
        import webview
        YTW.update(state='need_login', closed=False, fallback='',
                   msg='در پنجره‌ی «ورود یوتیوب» با حساب گوگلت وارد شو. بعد از ورود خودش بسته می‌شود.')
        w = webview.create_window('ورود یوتیوب · Trilomo', YT_SIGNIN, width=520, height=780)
        YTW['win'] = w

        def closed():
            YTW['closed'] = True
        try:
            w.events.closed += closed
        except Exception:
            pass
        threading.Thread(target=_ytw_watch, args=(w,), daemon=True, name='yt-signin').start()
    r = {k: YTW[k] for k in ('state', 'msg')}
    if YTW.get('fallback'):
        r['fallback'] = YTW['fallback']
    return r


def pick_folder(title):
    w = WINDOW.get('w')
    if not w:
        return {'ok': False, 'err': 'nowindow'}
    import webview
    r = w.create_file_dialog(getattr(webview, 'FOLDER_DIALOG', 20))
    return ok(path=(r[0] if r else ''))


def pick_file(title):
    w = WINDOW.get('w')
    if not w:
        return {'ok': False, 'err': 'nowindow'}
    import webview
    r = w.create_file_dialog(getattr(webview, 'OPEN_DIALOG', 10), allow_multiple=False)
    return ok(path=(r[0] if r else ''))


class WinApi:
    """called from the custom title bar (window.pywebview.api.*)"""

    def minimize(self):
        WINDOW['w'].minimize()

    def toggle_max(self):
        w = WINDOW['w']
        if WINDOW.get('max'):
            w.restore(); WINDOW['max'] = False
        else:
            w.maximize(); WINDOW['max'] = True
        return WINDOW['max']

    def close(self):
        WINDOW['w'].destroy()

    def fullscreen(self):
        WINDOW['w'].toggle_fullscreen()


def run_window(url):
    try:
        import webview
    except ImportError:
        log('pywebview is not installed: run INSTALL_TRILOMO.bat. Opening an app window instead.')
        return fallback_window(url)
    try:
        webview.settings['ALLOW_DOWNLOADS'] = True
        webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    except Exception:
        pass
    w = webview.create_window('Trilomo Studio', url, js_api=WinApi(), width=1680, height=1000, min_size=(1180, 720),
                              frameless=True, easy_drag=False, background_color='#0b1110', text_select=True)
    WINDOW['w'] = w
    store = os.path.join(os.environ.get('LOCALAPPDATA') or HERE, 'TrilomoStudio', 'webview')
    os.makedirs(store, exist_ok=True)
    try:
        webview.start(gui='edgechromium' if WIN else None, private_mode=False, storage_path=store, debug=False)
    except TypeError:
        webview.start(private_mode=False, storage_path=store)
    return True


def fallback_window(url):
    import webbrowser
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        for rel in (('Microsoft', 'Edge', 'Application', 'msedge.exe'),):          # never Chrome
            if base and os.path.isfile(os.path.join(base, *rel)):
                prof = os.path.join(os.environ.get('LOCALAPPDATA') or HERE, 'TrilomoStudio', 'appwin')
                subprocess.Popen([os.path.join(base, *rel), '--app=' + url, '--user-data-dir=' + prof, '--window-size=1680,1000'])
                return False
    webbrowser.open(url)
    return False


# ---------------------------------------------------------------- main
def serve(port, handler, name):
    for k in range(5):
        try:
            s = ThreadingHTTPServer(('127.0.0.1', port + k), handler)
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, kwargs={'poll_interval': 0.3}, daemon=True, name=name).start()
            return s, port + k
        except OSError:
            continue
    raise SystemExit('no free port for ' + name)


def main():
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(os.devnull, 'w')
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-window', action='store_true')
    ap.add_argument('--no-autostart', action='store_true')
    ap.add_argument('--after-update', action='store_true')         # started by the updater: wait for the old Trilomo to close
    ap.add_argument('--setup-engines', action='store_true')        # installer: the heavy parts of the core (+ Lumo with --lumo)
    ap.add_argument('--lumo', action='store_true')                 # installer component "Lumo render engine" (torch CPU ...)
    ap.add_argument('--base-python', default='')
    ap.add_argument('--post-install', action='store_true')         # Setup / INSTALL_TRILOMO.bat: save folders + mark the install
    ap.add_argument('--memevault', default='')
    ap.add_argument('--mascot', default='')
    ap.add_argument('--by', default='')
    ap.add_argument('--import-from', default='')                   # a previous Trilomo folder (zip install): copy its settings once
    a = ap.parse_args()
    load_cfg()
    CORE.init(log=lambda *x: log(*x), cfg=lambda: C.cfg, save_cfg=lambda u: save_cfg(u))
    LUMO.init(log=lambda *x: log(*x), cfg=lambda: C.cfg, data_home=lambda: CORE.data_home(), old_dir=lambda: mascot_dir(),
              venv_python=lambda d: venv_python(d), key=lumo_key, route=lumo_route, count=lumo_count, on_open=lumo_open)
    RUN['no_window'] = a.no_window
    UP.init(here=HERE, log=lambda *x: log(*x), version=VERSION, dirs={'memevault': memevault_dir, 'mascot': mascot_dir},
            engines=ENG, adobe_status=lambda: adobe_status(), lumo=LUMO, want_lumo=a.lumo)
    if a.post_install:
        old = (a.import_from or '').strip().strip('"').rstrip('\\/')
        oc = os.path.join(old, 'config.json') if old else ''
        if oc and os.path.normcase(os.path.abspath(old)) != os.path.normcase(HERE) and os.path.isfile(oc):
            try:
                prev = json.load(open(oc, encoding='utf-8'))
                prev.pop('active_project', None) if not os.path.isdir(os.path.join(prev.get('projects_dir') or '', prev.get('active_project') or '')) else None
                save_cfg(prev)
                print('  - settings imported from %s' % old)
            except Exception as e:
                print('  - could not import settings: %r' % e)
        upd = {}
        for key, val, marker in (('memevault_dir', a.memevault, 'memevault.py'), ('mascot_dir', a.mascot, os.path.join('studio', 'studio_server.py'))):
            val = (val or '').strip().strip('"').rstrip('\\/')
            if val and os.path.isfile(os.path.join(val, marker)):
                upd[key] = val
            elif val:
                print('  - not a %s folder, skipped: %s' % (key.split('_')[0], val))
        if upd:
            save_cfg(upd)
        os.makedirs(os.path.join(HERE, 'installer'), exist_ok=True)
        with open(os.path.join(HERE, 'installer', 'installed.json'), 'w', encoding='utf-8') as f:
            json.dump({'by': a.by or 'setup', 'version': VERSION, 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                       'python': sys.version.split()[0], 'exe': sys.executable}, f, ensure_ascii=False, indent=1)
        print('Trilomo Studio %s: folders %s' % (VERSION, json.dumps(upd, ensure_ascii=False) if upd else 'unchanged'))
        if not a.setup_engines:
            return
    if a.setup_engines:
        UP.cli_setup_engines(a.base_python or None)
        return
    if a.after_update:
        for _ in range(60):
            try:
                if (http_json('http://127.0.0.1:%d/api/ping' % C.cfg['ports']['hub'], 0.8) or {}).get('app') != 'Trilomo':
                    break
            except Exception:
                break
            time.sleep(0.5)
    # one Trilomo at a time: a second start only brings up a window for the first one
    hp = C.cfg['ports']['hub']
    try:
        if (http_json('http://127.0.0.1:%d/api/ping' % hp, 1) or {}).get('app') == 'Trilomo':
            log('Trilomo is already running')
            if not a.no_window:
                run_window('http://127.0.0.1:%d/' % hp)
            return
    except Exception:
        pass
    _, hp = serve(hp, Hub, 'hub')
    C.cfg['ports']['hub'] = hp
    for key in ('mv', 'ms', 'vs'):
        _, pp = serve(C.cfg['ports'][key], make_proxy(key), 'proxy-' + key)
        C.cfg['ports'][key] = pp
    log('Trilomo Studio %s on http://127.0.0.1:%d/  (data %s, lumo studio %s)' % (VERSION, hp, CORE.data_home() or '?', mascot_dir() or '?'))
    LUMO.write_paths()                     # the After Effects panel reads lumo/paths.json even before the studio is up
    LUMO.watch()
    if not a.no_autostart:
        threading.Thread(target=autostart, daemon=True).start()

    def _deps():                           # a package of requirements.txt is missing (an older pip that failed): repair it once, in the background
        time.sleep(4)
        try:
            UP.auto_repair(log)
        except Exception as e:
            log('deps repair failed', repr(e))
        try:                               # find the road to Google once (VPN / proxy) so the first Gemini call is quick
            r = UP.net_test(sync=True)
            log('net: ' + ('route ' + UP._netroute().state()['route'] if r.get('ok') else 'no route to Google'))
        except Exception as e:
            log('net test failed', repr(e))
    if not a.post_install and C.cfg.get('auto_deps', True):
        threading.Thread(target=_deps, daemon=True, name='deps').start()

    def _parity():
        try:
            sys.path.insert(0, HERE)
            import parity
            r = parity.build(CORE.CODE, mascot_dir() or '')
            log('parity: %d/%d mapped, %d missing' % (r['mapped'], r['total'], r['missing']))
        except Exception as e:
            log('parity failed', repr(e))
    threading.Thread(target=_parity, daemon=True).start()
    PS.init(here=HERE, cfg=lambda: C.cfg, save_cfg=lambda u: save_cfg(u), log=lambda *a: log(*a), win=WIN, pj=PJ,
            adobe_status=lambda: adobe_status(), active_project=lambda: active_project(), invalidate=lambda pid: _psum.pop(pid, None))
    AD.init(here=HERE, cfg=lambda: C.cfg, save_cfg=lambda u: save_cfg(u), log=lambda *a: log(*a), win=WIN, pj=PJ, ps=PS,
            adobe_status=lambda: adobe_status(), active_project=lambda: active_project(), invalidate=lambda pid: _psum.pop(pid, None), port=hp)
    P6.init(log=lambda *a: log(*a), win=WIN, PJ=PJ, AD=AD, PS=PS, http_json=lambda *a, **k: http_json(*a, **k), mv_port=lambda: mv_port(),
            inval=lambda pid: _psum.pop(pid, None), memevault_dir=lambda: memevault_dir(), mv_cfg=lambda: mv_cfg(), mascot_dir=lambda: mascot_dir(),
            lumo_dir=lambda: LUMO.LUMO, lumo_python=lambda: LUMO.python(), lumo_res=lambda: LUMO.res_dir(),
            lumo_ready=lambda: LUMO.status()['res_ok'], venv_python=lambda d: venv_python(d), cfg=lambda: C.cfg, active=lambda: active_project(), mv_on=lambda: port_open(mv_port()),
            eng_start=lambda k: ENG[k].start(), save_cfg=lambda u: save_cfg(u), data_home=lambda: CORE.data_home())
    url = 'http://127.0.0.1:%d/' % hp
    try:
        if a.no_window:
            while True:
                time.sleep(3600)
        native = run_window(url)
        if not native:                      # fallback window: keep the servers until Ctrl+C
            while True:
                time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        if not C.cfg.get('keep_engines'):
            for e in ENG.values():
                if e.started_by_us and e.key != 'voicestudio':
                    e.stop()


if __name__ == '__main__':
    main()
