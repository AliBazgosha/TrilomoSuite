"""Trilomo Lumo - the Studio server (1.11.0, part of Trilomo Studio)

Runs inside Trilomo (lumo_bridge.py starts it on a thread; the window is the Lumo page of Trilomo, served through the hub proxy on 8702).
Standalone (debug): python studio_server.py [--open].
It talks to the After Effects panel (Trilomo Lumo.jsx) through files in the bridge folder:

    server.json    heartbeat of this server (every second) - the panel sees that the app is open
    cmd_<n>.json   a command for the panel (pick, move, slider, marker, build ...)
    ack_<n>.json   the panel's answer
    state.json     comp / time / picks / sliders / markers / background layers (written by the panel)

and it serves the window: the drawings + relight passes of the mascot, the voice-over (audio), the frames of the
video under the mascot (decoded with ffmpeg, cached), the script.

    python studio_server.py [--port 8765] [--open] [--host 127.0.0.1] [--bridge DIR] [--stay]
"""
import os, sys, json, time, threading, hashlib, re, argparse, shutil, subprocess, webbrowser, mimetypes, socket
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote

VERSION = '1.11.0'
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)          # 1.9: director.py
if TOOL not in sys.path:
    sys.path.insert(0, TOOL)          # 1.11: mascot_lipsync (paths of the resources)
try:
    from mascot_lipsync import RES, PATHS
except Exception:                     # pragma: no cover
    RES, PATHS = TOOL, {}
WEB = os.path.join(HERE, 'web')
UI = os.path.join(RES, 'ui')
JSX = os.path.join(TOOL, 'AE', 'TrilomoLumo.jsx')
PASSES = ['C_original', 'C_albedo', 'C_line', 'G_ao', 'G_normal', 'G_normal_smooth', 'G_gloss']
BGFPS = 12            # background preview frames per second (cached)
WIN = os.name == 'nt'


def appdata():
    if WIN:
        return os.environ.get('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
    return os.path.expanduser('~/.trilomo_appdata')


def localdata():
    if WIN:
        return os.environ.get('LOCALAPPDATA') or appdata()
    return appdata()


def lumo_dir(*sub):               # 1.11: %APPDATA%\\Trilomo\\lumo (the same folder the After Effects panel uses)
    return os.path.join(appdata(), 'Trilomo', 'lumo', *sub)


HOOK = {}                         # 1.11, set by Trilomo: key() = its Gemini key, route(kind) = model of the Lumo task, count()


class G:                       # server-wide state
    bridge = ''
    cache = ''
    port = 8765
    state = None               # last state.json of the panel (dict)
    sv = 0                     # state version (long poll)
    state_mtime = 0
    cond = threading.Condition()
    seq = int(time.time() * 10) % 100000000
    seq_lock = threading.Lock()
    last_client = 0.0
    had_client = False
    stay = False
    stop = False
    data_cache = {}            # data dir -> (stamp, payload bytes)
    prep = {'run': False, 'done': 0, 'total': 0, 'msg': ''}
    ff_sem = threading.Semaphore(3)
    log_path = ''
    t0 = 0.0
    seen = 0.0                 # last time a new state arrived
    proc_at = 0.0
    proc_ok = None
    ae_st = 'off'
    waiting = 0                # commands waiting for After Effects
    embedded = False           # 1.11: running inside Trilomo -> never stops the process
    data = ''                  # 1.11: TrilomoData/lumo (ai.json)
    occ = ''


def log(*a):
    msg = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
    try:
        print(msg, flush=True)
    except Exception:
        pass
    try:
        with open(G.log_path, 'a', encoding='utf-8') as f:
            f.write(msg + '\n')
    except Exception:
        pass


# ---------------------------------------------------------------- bridge
def write_atomic(path, data, binary=False):
    tmp = path + '.%d.part' % os.getpid()
    with open(tmp, 'wb' if binary else 'w', **({} if binary else {'encoding': 'utf-8'})) as f:
        f.write(data)
    os.replace(tmp, path)


_NUDGE = {'at': 0.0, 'scan': 0.0, 'hw': [], 'err': False}


def nudge_ae(force=False):
    """1.10.3 (Windows): After Effects runs the panel's timers only while its own windows receive messages - when you work
    in the Studio app window, AE can sit idle and a command waits until you move the mouse over AE. A WM_NULL message
    ("wake up", it does nothing else) to the After Effects windows lets the panel take the command at once."""
    if not WIN:
        return 0
    now = time.time()
    if not force and now - _NUDGE['at'] < 0.12:
        return 0
    _NUDGE['at'] = now
    try:
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        if not _NUDGE.get('typed'):                                       # 64-bit safe handles
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            _NUDGE['proc'] = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            u32.EnumWindows.argtypes = [_NUDGE['proc'], wintypes.LPARAM]
            _NUDGE['typed'] = True
        if now - _NUDGE['scan'] > 5 or not _NUDGE['hw']:
            _NUDGE['scan'] = now
            hw, names = [], {}
            k32.OpenProcess.restype = wintypes.HANDLE

            def cb(h, l):
                pid = wintypes.DWORD()
                u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                p = pid.value
                if p not in names:
                    names[p] = ''
                    hp = k32.OpenProcess(0x1000, False, p)          # PROCESS_QUERY_LIMITED_INFORMATION
                    if hp:
                        buf = ctypes.create_unicode_buffer(600); n = wintypes.DWORD(600)
                        if k32.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(n)):
                            names[p] = buf.value.lower()
                        k32.CloseHandle(hp)
                if names[p].endswith('afterfx.exe'):
                    hw.append(h)
                return True
            cbp = _NUDGE['proc'](cb)
            u32.EnumWindows(cbp, 0)
            _NUDGE['hw'] = hw
        for h in _NUDGE['hw']:
            u32.PostMessageW(h, 0, 0, 0)                            # WM_NULL
        return len(_NUDGE['hw'])
    except Exception as e:
        if not _NUDGE['err']:
            _NUDGE['err'] = True; log('nudge failed (harmless):', e)
        return 0


def heartbeat():
    p = os.path.join(G.bridge, 'server.json')
    while not G.stop:
        try:
            write_atomic(p, json.dumps({'app': 'TrilomoLumo', 'v': VERSION, 'pid': os.getpid(), 'port': G.port,
                                        't': int(time.time() * 1000)}))
        except Exception as e:
            log('heartbeat failed', e)
        # idle: the window was closed a while ago -> stop (the panel button / the .bat start it again)
        if G.embedded:
            pass                      # 1.11: inside Trilomo the studio lives as long as Trilomo
        elif not G.stay and not G.had_client and time.time() - G.t0 > 300:
            log('no window opened in 5 minutes - stopping')
            G.stop = True
            break
        elif not G.stay and G.had_client and time.time() - G.last_client > 90:
            log('no window for 90 s - stopping')
            G.stop = True
            break
        janitor()
        # 1.10.3: the app window is open and the panel has been quiet for a moment -> wake After Effects (Windows)
        if G.had_client and time.time() - G.last_client < 5 and G.state and ae_busy_op() != 'closed' and ae_age() > 0.9:
            nudge_ae()
        time.sleep(1.0)
    try:
        os.remove(p)
    except Exception:
        pass
    if not G.embedded:
        os._exit(0)


def janitor():
    """old answers / frames nobody picked up"""
    now = time.time()
    try:
        for n in os.listdir(G.bridge):
            if n.startswith('ack_') or n.endswith('.part'):
                fp = os.path.join(G.bridge, n)
                if now - os.path.getmtime(fp) > 60:
                    os.remove(fp)
        fd = os.path.join(G.bridge, 'frames')
        if os.path.isdir(fd):
            for n in os.listdir(fd):
                fp = os.path.join(fd, n)
                if now - os.path.getmtime(fp) > 120:
                    os.remove(fp)
    except Exception:
        pass


def read_state_loop():
    p = os.path.join(G.bridge, 'state.json')
    bad = 0
    while not G.stop:
        try:
            mt = os.path.getmtime(p) if os.path.exists(p) else 0
            if mt and mt != G.state_mtime:
                with open(p, 'rb') as f:
                    raw = f.read().decode('utf-8', 'replace')
                try:
                    st = json.loads(raw, strict=False)
                except ValueError:
                    st = None           # the panel is writing it right now: next round
                if st is not None:
                    G.state_mtime = mt
                    G.seen = time.time()
                    with G.cond:
                        G.state = st
                        G.sv += 1
                        G.cond.notify_all()
            bad = 0
        except (OSError, IOError):      # the panel is replacing the file at this moment (Windows locks): next round
            bad += 1
            if bad == 200:
                log('state.json could not be read for a while (locked by another program?)')
        except Exception as e:
            log('state read', e)
        time.sleep(0.06)


def ae_age():
    """seconds since the panel last showed a sign of life (heartbeat ae.json or state.json)"""
    best = 0
    for n in ('ae.json', 'state.json'):
        try:
            best = max(best, os.path.getmtime(os.path.join(G.bridge, n)))
        except OSError:
            pass
    return (time.time() - best) if best else 1e9


def ae_running():
    """is After Effects running at all? (Windows: tasklist, cached 3 s; elsewhere: unknown -> None)"""
    if not WIN:
        return None
    now = time.time()
    if now - G.proc_at < 3:
        return G.proc_ok
    G.proc_at = now
    try:
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq AfterFX.exe', '/NH'], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=4, creationflags=0x08000000)
        G.proc_ok = b'afterfx' in r.stdout.lower()
    except Exception:
        G.proc_ok = None
    return G.proc_ok


def ae_status():
    """'ok' = the panel answers now; 'busy' = After Effects is calculating (no answer for a few seconds);
    'stuck' = After Effects runs but the panel has not answered for a long time; 'off' = not connected;
    'closed' = (1.10.1) the Lumo panel was closed in After Effects (it said so in ae.json)"""
    if not G.state:
        st = 'off'
    elif ae_busy_op() == 'closed':
        st = 'closed'
    else:
        age = ae_age()
        if age < 3.5:
            st = 'ok'
        else:
            run = ae_running() if age > 6 else True
            if run is False:
                st = 'off'
            elif age < 45 or (age < 900 and ae_busy_op()):   # a command is running (bake can take minutes)
                st = 'busy'
            elif run:
                st = 'stuck'
            else:
                st = 'off'
    if st != G.ae_st:
        log('After Effects: %s -> %s (silent %.1f s)' % (G.ae_st, st, ae_age() if G.state else -1))
        G.ae_st = st
    return st


def ae_alive():
    return ae_status() in ('ok', 'busy')


def ae_busy_op():
    try:
        with open(os.path.join(G.bridge, 'ae.json'), 'rb') as f:
            return json.loads(f.read().decode('utf-8', 'replace')).get('op') or ''
    except Exception:
        return ''


# how long a command may wait for After Effects (it is often busy calculating a frame: then the command simply waits)
OP_TIMEOUT = {'bake': 300, 'build': 60, 'style': 60, 'frame': 20, 'time': 4, 'batch': 120}
DEFAULT_WAIT = 45


def send_cmd(cmd, timeout=None):
    if G.state and ae_busy_op() == 'closed':          # 1.10.1: nobody would take it
        return {'ok': False, 'err': 'nopanel', 'msg': 'nopanel'}
    with G.seq_lock:
        G.seq += 1
        seq = G.seq
    cmd = dict(cmd)
    p = os.path.join(G.bridge, 'cmd_%d.json' % seq)
    tmp = os.path.join(G.bridge, 'tmp_%d.part' % seq)
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cmd, f, ensure_ascii=False)
    os.replace(tmp, p)
    ack = os.path.join(G.bridge, 'ack_%d.json' % seq)
    t0 = time.time()
    t_end = t0 + (timeout or OP_TIMEOUT.get(cmd.get('op'), DEFAULT_WAIT))
    G.waiting += 1
    try:
        return _wait_ack(p, ack, t0, t_end, cmd)
    finally:
        G.waiting -= 1


def _wait_ack(p, ack, t0, t_end, cmd):
    claimed = False
    while time.time() < t_end:
        if not claimed and not os.path.exists(p):
            claimed = True              # the panel took the command: it is running now, keep waiting for the answer
            t_end = max(t_end, time.time() + 300)
        if not claimed and time.time() - t0 > 0.08:
            nudge_ae()                  # 1.10.3: After Effects in the background takes it at once
        if not claimed and time.time() - t0 > 3 and ae_status() == 'off':
            break                       # After Effects is gone: do not wait any longer
        if os.path.exists(ack):
            for _ in range(10):
                try:
                    r = json.loads(open(ack, 'rb').read().decode('utf-8', 'replace'), strict=False)
                    break
                except ValueError:
                    time.sleep(0.03)
            else:
                r = {'ok': False, 'err': 'badack'}
            for _ in range(20):
                try:
                    os.remove(ack)
                    break
                except OSError:
                    time.sleep(0.05)
            dt = time.time() - t0
            if dt > 5:
                log('slow answer: %s took %.1f s' % (cmd.get('op'), dt))
            return r
        time.sleep(0.025)
    # not picked up: take it back so it does not run much later
    try:
        os.remove(p)
        log('command not taken by the panel: %s (%.1f s, After Effects %s)' % (cmd.get('op'), time.time() - t0, G.ae_st))
        return {'ok': False, 'err': 'noae' if G.ae_st == 'off' else 'aebusy', 'msg': 'After Effects did not take the command'}
    except OSError:
        return {'ok': False, 'err': 'timeout', 'msg': 'After Effects is still working on it'}


# ---------------------------------------------------------------- shared constants from the panel (one source of truth)
_consts = {'mt': 0, 'js': ''}


def consts_js():
    mt = os.path.getmtime(JSX)
    if mt == _consts['mt']:
        return _consts['js']
    s = open(JSX, encoding='utf-8').read()
    a = s.index('    var DEF_STYLE')
    b = s.index('    // ------------------------------------------------------------------ the panel')
    head = s[a:b]
    c = s.index('    var ST_FACE_LEX')
    d = s.index('    function buildRig(')
    st = s[c:d]
    ver = re.search(r'var VERSION = "([0-9.]+)"', s)
    names = ['DEF_STYLE', 'STYLE_LOOK', 'FACES', 'SPECIALS', 'SPECIAL_LEN', 'EYELOCK', 'DEF_FACES', 'HANDS', 'GLOVES', 'MSETS',
             'MHOLD', 'CTL', 'VIEWS', 'VIEW_ITEMS', 'EMPH', 'KCAT', 'NICE', 'ITEMS', 'MOODS', 'SPEEDS', 'TABKEYS', 'LIGHT_MAIN',
             'LIGHT_MAN', 'LIGHT_ADV', 'CHAR_SL', 'LIGHT_DEF', 'STYLE_REL', 'PRESETS', 'BODY',
             'ST_parse', 'ST_compose', 'ST_auto', 'ST_hasCodes', 'ST_words', 'ST_tagText', 'ST_parseTag']
    js = ('(function(){\n"use strict";\nfunction getS(k,d){return d;}function setS(){}function eff(){return null;}\n' + head + st +
          '\nwindow.MSC={VERSION:"%s",%s};\n})();\n' % (ver.group(1) if ver else '?', ','.join('%s:%s' % (n, n) for n in names)))
    js = js.replace('"use strict";\n', '')
    _consts.update(mt=mt, js=js)
    return js


# ---------------------------------------------------------------- media helpers
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which('ffmpeg') or 'ffmpeg'


def _run(cmd, timeout=120):
    kw = {}
    if WIN:
        kw['creationflags'] = 0x08000000          # CREATE_NO_WINDOW
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout, **kw)


def file_key(path, extra=''):
    try:
        stt = os.stat(path)
        k = '%s|%d|%d|%s' % (os.path.normcase(os.path.abspath(path)), stt.st_size, int(stt.st_mtime), extra)
    except OSError:
        k = path + extra
    return hashlib.md5(k.encode('utf-8')).hexdigest()[:16]


def bg_layer(sid):
    st = G.state or {}
    for b in ((st.get('m') or {}).get('bg') or []):
        if str(b.get('sid')) == str(sid) and b.get('file'):
            return b
    return None


def bg_frame(path, kind, st, w):
    """jpg bytes of the source file at source time st (cached at BGFPS)"""
    import cv2
    w = max(160, min(1920, int(w)))
    d = os.path.join(G.cache, 'bg', file_key(path), str(w))
    os.makedirs(d, exist_ok=True)
    if kind == 'still':
        out = os.path.join(d, 'still.jpg')
        if not os.path.exists(out):
            im = cv2.imread(path, cv2.IMREAD_COLOR)
            if im is None:
                raise IOError('cannot read ' + path)
            h = int(round(im.shape[0] * w / im.shape[1] / 2) * 2)
            im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
            cv2.imwrite(out, im, [cv2.IMWRITE_JPEG_QUALITY, 88])
        return open(out, 'rb').read()
    idx = max(0, int(round(st * BGFPS)))
    out = os.path.join(d, 'f_%d.jpg' % idx)
    if not os.path.exists(out):
        with G.ff_sem:
            if not os.path.exists(out):
                tmp = os.path.join(d, 'one_%d_%d.jpg' % (idx, threading.get_ident()))
                r = _run([ffmpeg_exe(), '-v', 'error', '-y', '-ss', '%.4f' % (idx / BGFPS), '-i', path, '-frames:v', '1',
                          '-vf', 'scale=%d:-2' % w, '-q:v', '3', tmp], timeout=40)
                if r.returncode != 0 or not os.path.exists(tmp):
                    # past the end of the clip: the last frame
                    r = _run([ffmpeg_exe(), '-v', 'error', '-y', '-sseof', '-0.2', '-i', path, '-frames:v', '1',
                              '-vf', 'scale=%d:-2' % w, '-q:v', '3', tmp], timeout=40)
                if not os.path.exists(tmp):
                    raise IOError('ffmpeg could not read ' + path + ': ' + r.stderr.decode('utf-8', 'replace')[-300:])
                os.replace(tmp, out)
    return open(out, 'rb').read()


# ---------------------------------------------------------------- 1.10 the picture behind Lumo
def scene_frame(sid, st, w=960):
    """(background layer, jpg, cache key, source time) of the picture under Lumo"""
    b = bg_layer(sid)
    if not b or not os.path.isfile(b.get('file') or ''):
        raise IOError('nobg')
    stq = 0.0 if b.get('kind') == 'still' else round(max(0.0, float(st or 0)) * BGFPS) / BGFPS
    jpg = bg_frame(b['file'], b.get('kind'), stq, w)
    return b, jpg, file_key(b['file'], '%s|%.3f|%d' % (b.get('kind'), stq, w)), stq


def scene_dir():
    d = os.path.join(G.cache, 'scene')
    os.makedirs(d, exist_ok=True)
    return d


def occ_dir():                    # the masks After Effects imports: must stay (not in the cache)
    d = G.occ or lumo_dir('occ')
    os.makedirs(d, exist_ok=True)
    return d


def bg_prepare(w):
    """decode every background frame the mascot needs once (fast scrubbing / playback afterwards)"""
    st = G.state or {}
    m = st.get('m') or {}
    if not m:
        G.prep.update(run=False, msg='nomascot')
        return
    dur = float((m.get('voice') or {}).get('dur') or (m.get('outp', 0) - m.get('start', 0)) or 10)
    t_a, t_b = float(m.get('start', 0)), float(m.get('start', 0)) + dur
    jobs = []
    for b in m.get('bg') or []:
        if b.get('kind') != 'video' or not b.get('file') or b.get('remap') or not os.path.exists(b['file']):
            continue
        a, z = max(t_a, b['inp']), min(t_b, b['outp'])
        if z <= a:
            continue
        k = 100.0 / (b.get('stretch') or 100)
        s0, s1 = (a - b['start']) * k, (z - b['start']) * k
        jobs.append((b['file'], max(0, min(s0, s1)), abs(s1 - s0)))
    G.prep.update(run=True, done=0, total=int(sum(j[2] for j in jobs) * BGFPS) + 1, msg='')
    import glob
    try:
        for path, s0, ln in jobs:
            d = os.path.join(G.cache, 'bg', file_key(path), str(int(w)))
            os.makedirs(d, exist_ok=True)
            n0 = int(round(s0 * BGFPS))
            tmpd = os.path.join(d, '_prep_%d' % os.getpid())
            shutil.rmtree(tmpd, ignore_errors=True)
            os.makedirs(tmpd)
            cmd = [ffmpeg_exe(), '-v', 'error', '-y', '-ss', '%.4f' % (n0 / BGFPS), '-t', '%.3f' % (ln + 1.0 / BGFPS), '-i', path,
                   '-vf', 'fps=%d,scale=%d:-2' % (BGFPS, int(w)), '-q:v', '4', '-start_number', str(n0),
                   os.path.join(tmpd, 'f_%d.jpg')]
            kw = {'creationflags': 0x08000000} if WIN else {}
            pr = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            base = G.prep['done']
            while pr.poll() is None:
                time.sleep(0.4)
                G.prep['done'] = base + len(os.listdir(tmpd))
            for fp in glob.glob(os.path.join(tmpd, 'f_*.jpg')):
                dst = os.path.join(d, os.path.basename(fp))
                if not os.path.exists(dst):
                    os.replace(fp, dst)
            shutil.rmtree(tmpd, ignore_errors=True)
            G.prep['done'] = base + int(ln * BGFPS)
        G.prep.update(msg='ok')
    except Exception as e:
        log('bg prepare', e)
        G.prep.update(msg='error: %s' % e)
    finally:
        G.prep['run'] = False


def pass_png(data_dir, name, idx, size):
    """one relight pass as an 8-bit PNG at <size> px (cached outside the project folder)"""
    src = os.path.join(data_dir, 'passes', name, '%s_%05d.png' % (name, idx + 1))
    if not os.path.exists(src):
        return None
    size = int(size)
    d = os.path.join(G.cache, 'passes', hashlib.md5(os.path.normcase(data_dir).encode('utf-8')).hexdigest()[:12], str(size))
    out = os.path.join(d, '%s_%05d.png' % (name, idx + 1))
    try:
        if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
            return out
    except OSError:
        pass
    import cv2
    import numpy as np
    from mascot_lipsync.png_io import read_png, write_png
    im = read_png(src)
    if im is None:
        return None
    if im.dtype == np.uint16:
        im = (im.astype(np.float32) / 257.0 + 0.5).astype(np.uint8)
    if im.shape[1] != size:
        im = cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)
    os.makedirs(d, exist_ok=True)
    write_png(out, im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    return out


def read_text(path):
    raw = open(path, 'rb').read()
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16')
    return raw.decode('utf-8-sig', 'replace')


# ------------------------------------------------------------------ 1.9 director (offline rules + Gemini)
def ai_cfg_path():
    return os.path.join(G.data or lumo_dir(), 'ai.json')


def ai_cfg():
    try:
        return json.load(open(ai_cfg_path(), encoding='utf-8'))
    except Exception:
        return {}


def ai_save(c):
    os.makedirs(os.path.dirname(ai_cfg_path()), exist_ok=True)
    write_atomic(ai_cfg_path(), json.dumps(c))


def ai_day():                 # the free quota resets at midnight Pacific time
    return time.strftime('%Y-%m-%d', time.gmtime(time.time() - 8 * 3600))


def ai_key(c):
    """1.11: own key of the Lumo director, else the Gemini key of Trilomo (settings › keys)"""
    k = c.get('key') or ''
    if not k and HOOK.get('key'):
        try:
            k = HOOK['key']() or ''
        except Exception:
            k = ''
    return k


def ai_model(c, kind):
    """1.11: the model picked here, else the one of the Lumo task in Trilomo › models, else Flash-Lite"""
    m = c.get(kind) or ''
    if not m and HOOK.get('route'):
        try:
            m = HOOK['route'](kind) or ''
        except Exception:
            m = ''
    return m or 'gemini-3.5-flash-lite'


def ai_public():
    c = ai_cfg(); k = ai_key(c)
    used = c.get('used', 0) if c.get('day') == ai_day() else 0
    return {'ok': True, 'hasKey': bool(k), 'tail': k[-4:] if k else '', 'model': ai_model(c, 'model'),
            'fast': ai_model(c, 'fast'), 'keyFrom': 'own' if c.get('key') else ('trilomo' if k else ''), 'models': c.get('models') or [list(x) for x in __import__('director').MODELS],
            'used': used, 'limit': 500, 'send': c.get('send') or {'audio': True, 'frames': True}}


def ai_try(fn, model, info=None):
    """1.10.3: run a Gemini call with the chosen model; when that model is busy (503) or not available for this key,
    try once more with Flash-Lite (info['fellback'] tells the app)"""
    import director as DR
    try:
        return fn(model)
    except DR.AIError as e:
        if e.code in ('busy', 'model') and model != DR.MODEL:
            log('ai: %s -> %s (%s), trying %s' % (model, e.code, e.msg[:120], DR.MODEL))
            if info is not None:
                info['fellback'] = model; info['why'] = e.code
            return fn(DR.MODEL)
        raise


def ai_count():
    c = ai_cfg(); d = ai_day()
    if c.get('day') != d:
        c['day'] = d; c['used'] = 0
    c['used'] = c.get('used', 0) + 1; ai_save(c)
    if HOOK.get('count'):
        try:
            HOOK['count']()
        except Exception:
            pass


def director_inputs():
    """ui_state (+ the script's punctuation), the user's own picks, frame / audio readers"""
    import director as DR
    d = data_dir()
    if not d:
        raise IOError('nodata')
    ui = json.load(open(os.path.join(d, 'ui_state.json'), encoding='utf-8'))
    m = (G.state or {}).get('m') or {}
    sc = m.get('script') or ''
    if sc and os.path.isfile(sc):
        ui['words'] = DR.punctuate(ui.get('words') or [], read_text(sc))
    keep = {}
    for k in m.get('keys') or []:
        if k[1] in ('pose', 'face', 'str', 'handL', 'handR'):
            keep.setdefault('pose' if k[1] in ('handL', 'handR') else k[1], []).append(float(k[0]))
    start = float(m.get('start') or 0)

    def frame_fn(t, size=768):
        ct = start + t
        for b in m.get('bg') or []:
            if not (b.get('inp', 0) - 1e-6 <= ct < b.get('outp', 1e9)) or not os.path.isfile(b.get('file') or ''):
                continue
            st = 0 if b.get('kind') == 'still' else max(0.0, (ct - b.get('start', 0)) * 100 / (b.get('stretch') or 100))
            return bg_frame(b['file'], b.get('kind'), st, size)
        return None

    vf = (m.get('voice') or {}).get('file') or ''

    def audio_fn(a, b, rate=16000):
        if not os.path.isfile(vf):
            return None
        r = subprocess.run([ffmpeg_exe(), '-v', 'error', '-ss', '%.3f' % a, '-t', '%.3f' % max(0.3, b - a), '-i', vf, '-ac', '1',
                            '-ar', str(int(rate)), '-f', 'wav', '-'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
                           **({'creationflags': 0x08000000} if WIN else {}))
        return r.stdout if r.returncode == 0 and len(r.stdout) > 1000 else None
    return ui, keep, frame_fn, audio_fn


def make_diag():
    """1.9: one zip with everything needed to find a problem (logs, bridge state, the data files of this voice) - no API key"""
    import zipfile, platform
    home = os.path.expanduser('~')
    out_dir = next((d for d in (os.path.join(home, 'Desktop'), os.path.join(home, 'Downloads'), G.cache) if os.path.isdir(d)), G.cache)
    zp = os.path.join(out_dir, 'TrilomoLumo_diag_%s.zip' % time.strftime('%Y%m%d_%H%M%S'))
    root = os.path.dirname(G.bridge)
    files = [(os.path.join(root, n), n) for n in ('studio_log.txt', 'panel_log.txt')]
    files += [(os.path.join(G.bridge, n), 'bridge/' + n) for n in ('state.json', 'ae.json', 'server.json')]
    d = data_dir()
    if d:
        for n in ('log.txt', 'console.txt', 'error.txt', 'status.txt', 'done.txt', 'qc_report.json', 'speakers.json', 'mascot_lipsync.json',
                  'ui_state.json', 'mascot_map.json', 'states.json', 'markers.json', 'overrides.json', 'run_mascot.bat'):
            files.append((os.path.join(d, n), 'data/' + n))
    info = {'studio': VERSION, 'python': sys.version, 'platform': platform.platform(), 'tool': TOOL, 'bridge': G.bridge, 'data': d,
            'ae_status': ae_status(), 'ae_age': round(min(ae_age(), 9999), 1), 'ffmpeg': '', 'ai': {k: v for k, v in ai_public().items() if k != 'tail'}}
    try:
        info['ffmpeg'] = ffmpeg_exe()
    except Exception as e:
        info['ffmpeg'] = 'missing: %s' % e
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('info.json', json.dumps(info, indent=1, ensure_ascii=False))
        for fp, arc in files:
            try:
                if os.path.isfile(fp) and os.path.getsize(fp) < 40 * 1024 * 1024:
                    z.write(fp, arc)
            except OSError:
                pass
    return zp


def data_dir():
    m = (G.state or {}).get('m') or {}
    d = m.get('data') or ''
    return d if d and os.path.isdir(d) else ''


def allowed_file(path):
    """only files the panel told us about (voice, background clips, data folder, script)"""
    if not path:
        return False
    st = G.state or {}
    m = st.get('m') or {}
    ap = os.path.normcase(os.path.abspath(path))
    ok = set()
    for p in [(m.get('voice') or {}).get('file'), m.get('script'), m.get('timeline')] + [b.get('file') for b in m.get('bg') or []]:
        if p:
            ok.add(os.path.normcase(os.path.abspath(p)))
    if ap in ok:
        return True
    d = data_dir()
    return bool(d) and ap.startswith(os.path.normcase(os.path.abspath(d)) + os.sep)


# ---------------------------------------------------------------- http
class H(BaseHTTPRequestHandler):
    server_version = 'TrilomoLumo/' + VERSION
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *a):
        pass

    # -- replies
    def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, str):
            body = body.encode('utf-8')
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-cache')
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def js(self, obj, code=200):
        self.send(code, json.dumps(obj, ensure_ascii=False, separators=(',', ':')))

    def file(self, path, ctype=None, cache='no-cache'):
        if not path or not os.path.isfile(path):
            return self.send(404, 'not found', 'text/plain')
        ctype = ctype or mimetypes.guess_type(path)[0] or 'application/octet-stream'
        stt = os.stat(path)
        etag = '"%x-%x"' % (int(stt.st_mtime * 1000), stt.st_size)
        if self.headers.get('If-None-Match') == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        size = stt.st_size
        rng = self.headers.get('Range')
        a, b = 0, size - 1
        code = 200
        if rng:
            m = re.match(r'bytes=(\d*)-(\d*)', rng)
            if m:
                if m.group(1):
                    a = int(m.group(1))
                    if m.group(2):
                        b = min(size - 1, int(m.group(2)))
                elif m.group(2):
                    a = max(0, size - int(m.group(2)))
                code = 206
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', cache)
            if code == 206:
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, size))
            self.send_header('Content-Length', str(b - a + 1))
            self.end_headers()
            if self.command == 'HEAD':
                return
            with open(path, 'rb') as f:
                f.seek(a)
                left = b - a + 1
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        try:
            return json.loads(raw.decode('utf-8') or '{}')
        except ValueError:
            return {}

    # -- routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        p = u.path
        try:
            if p in ('/', '/index.html'):
                return self.file(os.path.join(WEB, 'index.html'), 'text/html; charset=utf-8')
            if p.startswith('/web/'):
                fp = os.path.normpath(os.path.join(WEB, p[5:]))
                if not fp.startswith(WEB):
                    return self.send(403, 'no', 'text/plain')
                return self.file(fp)
            if p.startswith('/ui/'):
                fp = os.path.normpath(os.path.join(UI, os.path.basename(p[4:])))
                return self.file(fp, cache='max-age=3600')
            if p == '/api/ping':
                return self.js({'app': 'TrilomoLumo', 'v': VERSION, 'pid': os.getpid()})
            if p == '/api/consts.js':
                return self.send(200, consts_js(), 'application/javascript; charset=utf-8')
            if p == '/api/state':
                return self.api_state(q)
            if p == '/api/data':
                return self.api_data()
            if p == '/api/pass':
                d = data_dir()
                n = q.get('n', '')
                if not d or n not in PASSES:
                    return self.send(404, 'no data', 'text/plain')
                fp = pass_png(d, n, int(q.get('i', '0')), int(q.get('s', '512')))
                return self.file(fp, 'image/png')
            if p == '/api/thumb':
                d = data_dir()
                fp = os.path.join(d, 'thumbs', 'c_%05d.png' % (int(q.get('i', '0')) + 1)) if d else ''
                return self.file(fp, 'image/png')
            if p == '/api/audio':
                m = (G.state or {}).get('m') or {}
                fp = (m.get('voice') or {}).get('file') or ''
                return self.file(fp if os.path.isfile(fp) else '')
            if p == '/api/bg':
                b = bg_layer(q.get('sid'))
                if not b or not os.path.isfile(b['file']):
                    return self.send(404, 'no background file', 'text/plain')
                jpg = bg_frame(b['file'], b.get('kind'), float(q.get('st', '0')), int(q.get('w', '960')))
                return self.send(200, jpg, 'image/jpeg', {'Cache-Control': 'max-age=600'})
            if p == '/api/bgprep':
                return self.js(G.prep)
            if p == '/api/ai':
                return self.js(ai_public())
            if p == '/api/aeframe':
                return self.api_aeframe(q)
            if p == '/api/script':
                return self.api_script_get()
            if p == '/api/scene/mask':
                k = re.sub(r'[^0-9a-f]', '', q.get('k', ''))[:16]
                fp = os.path.join(scene_dir(), k + '_mask.png')
                if not k or not os.path.isfile(fp):
                    return self.send(404, 'no mask', 'text/plain')
                return self.file(fp, 'image/png')
            if p == '/api/file':
                fp = q.get('p', '')
                if not allowed_file(fp):
                    return self.send(403, 'not allowed', 'text/plain')
                return self.file(fp)
            return self.send(404, 'not found', 'text/plain')
        except Exception as e:
            log('GET', p, 'failed:', repr(e))
            return self.js({'ok': False, 'err': 'server', 'msg': str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        try:
            b = self.body()
            if p == '/api/cmd':
                if not b.get('op'):
                    return self.js({'ok': False, 'err': 'noop'})
                if ae_status() == 'off':
                    return self.js({'ok': False, 'err': 'noae', 'msg': 'After Effects panel is not connected'})
                return self.js(send_cmd(b))
            if p == '/api/bgprep':
                if not G.prep['run']:
                    threading.Thread(target=bg_prepare, args=(int(b.get('w', 960)),), daemon=True).start()
                    G.prep['run'] = True
                return self.js(G.prep)
            if p == '/api/script':
                return self.api_script_post(b)
            if p == '/api/diag':
                zp = make_diag()
                if WIN and b.get('open', True):
                    try:
                        subprocess.Popen(['explorer', '/select,', zp])
                    except Exception:
                        pass
                return self.js({'ok': True, 'path': zp, 'size': os.path.getsize(zp)})
            if p.startswith('/api/scene/'):
                return self.api_scene(p[11:], b)
            if p == '/api/ai/command':
                return self.api_ai('command', b)
            if p.startswith('/api/ai/'):
                return self.api_ai(p[8:], b)
            if p == '/api/bye':
                G.last_client = time.time() - 80          # window closed: stop soon (unless it comes back)
                return self.js({'ok': True})
            return self.send(404, 'not found', 'text/plain')
        except Exception as e:
            log('POST', p, 'failed:', repr(e))
            return self.js({'ok': False, 'err': 'server', 'msg': str(e)}, 500)

    # -- api
    def api_scene(self, what, b):
        """1.10: analyze (local + Gemini) / cut (GrabCut in boxes) / mask (save the edited mask for After Effects)"""
        import scene as SC
        import director as DR
        try:
            bl, jpg, k, stq = scene_frame(b.get('sid'), b.get('st', 0))
        except IOError as e:
            return self.js({'ok': False, 'err': 'nobg', 'msg': str(e)})
        if what == 'analyze':
            mode = 'gemini' if b.get('mode') == 'gemini' else 'local'
            cp = os.path.join(scene_dir(), '%s_%s.json' % (k, mode))
            if os.path.exists(cp) and not b.get('force'):
                r = json.load(open(cp, encoding='utf-8')); r['cached'] = True
                return self.js(r)
            im = SC.decode(jpg)
            loc = SC.analyze_local(im)
            r = {'ok': True, 'k': k, 'sid': bl.get('sid'), 'st': stq, 'mode': 'local', 'light': loc['light'], 'grain': loc['grain'],
                 'spots': [], 'nocover': [], 'front': [], 'say': '', 'name': bl.get('name')}
            if mode == 'gemini':
                c = ai_cfg()
                if not ai_key(c):
                    return self.js({'ok': False, 'err': 'nokey'})
                try:
                    g = ai_try(lambda md: DR.scene(ai_key(c), jpg, md), ai_model(c, 'fast')); ai_count()
                    r.update(mode='gemini', spots=g['spots'], nocover=g['nocover'], front=g['front'], say=g.get('say', ''))
                    if g.get('light'):
                        lg = dict(g['light']); lg['color'] = lg.get('color') or loc['light']['color']
                        if lg.get('hard') is None:
                            lg['hard'] = loc['light']['hard']
                        lg['local_angle'] = loc['light']['angle']
                        r['light'] = lg
                    if g.get('grain') is not None:
                        r['grain']['gemini'] = g['grain']
                except DR.AIError as e:
                    log('scene ai:', e.code, e.msg[:200])
                    r['aiErr'] = e.code; r['aiMsg'] = e.msg[:300]
            if not r['spots']:            # a first guess: the middle of the lower part (you can click anywhere instead)
                r['spots'] = [{'x': 0.5, 'y': 0.86, 'h': 0.34, 'why': 'guess', 'guess': True}]
            for sp in r['spots']:
                sp['blur'] = SC.blur_at(im, sp['x'], sp['y'])
            json.dump(r, open(cp, 'w', encoding='utf-8'), ensure_ascii=False)
            return self.js(r)
        if what == 'blur':                # focus at a point you clicked
            im = SC.decode(jpg)
            return self.js({'ok': True, 'blur': SC.blur_at(im, float(b.get('x', 0.5)), float(b.get('y', 0.8)))})
        if what == 'cut':
            import cv2
            im = SC.decode(jpg)
            m = SC.cut(im, b.get('boxes') or [])
            cv2.imwrite(os.path.join(scene_dir(), k + '_mask.png'), m)
            return self.js({'ok': True, 'k': k, 'url': '/api/scene/mask?k=%s&v=%d' % (k, int(time.time() * 1000)),
                            'w': int(im.shape[1]), 'h': int(im.shape[0]), 'area': round(float((m > 127).mean()), 4)})
        if what == 'mask':
            import cv2, base64 as B64
            import numpy as np
            mm = re.match(r'data:image/png;base64,(.*)', str(b.get('png') or ''), re.S)
            if not mm:
                return self.js({'ok': False, 'err': 'badvalue', 'msg': 'no png'})
            im = cv2.imdecode(np.frombuffer(B64.b64decode(mm.group(1)), np.uint8), cv2.IMREAD_UNCHANGED)
            if im is None:
                return self.js({'ok': False, 'err': 'badvalue', 'msg': 'bad png'})
            if im.ndim == 3:
                im = im[..., 3] if im.shape[2] == 4 and im[..., 3].min() < 255 else cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2GRAY)
            cv2.imwrite(os.path.join(scene_dir(), k + '_mask.png'), im)
            sw, sh = int(bl.get('w') or im.shape[1]), int(bl.get('h') or im.shape[0])
            full = SC.full_size_mask(im, sw, sh)
            # a new file name per save: After Effects re-reads it for sure (old ones of this picture are removed)
            stamp = int(time.time() * 1000)
            for f in os.listdir(occ_dir()):
                if f.startswith(k + '_'):
                    try:
                        os.remove(os.path.join(occ_dir(), f))
                    except OSError:
                        pass
            out = os.path.join(occ_dir(), '%s_%d.png' % (k, stamp))
            cv2.imwrite(out, full)
            return self.js({'ok': True, 'path': out, 'w': sw, 'h': sh, 'area': round(float((full > 127).mean()), 4)})
        return self.js({'ok': False, 'err': 'unknown', 'msg': what})

    def api_ai(self, what, b):
        import director as DR
        c = ai_cfg()
        if what == 'key':
            k = DR.clean_key(b.get('key'))
            if k and not DR.KEY_RE.match(k):
                return self.js({'ok': False, 'err': 'keyfmt', 'msg': 'got %d characters, starts with %r' % (len(k), k[:4])})
            c['key'] = k
            if b.get('send') is not None:
                c['send'] = b['send']
            ai_save(c); return self.js(ai_public())
        if what == 'send':
            c['send'] = b.get('send') or {}; ai_save(c); return self.js(ai_public())
        if what == 'model':                              # 1.10.3: {model: director model, fast: palette + scene model}
            for k in ('model', 'fast'):
                v = str(b.get(k) or '').strip()
                if v and re.match(r'^[a-z0-9][a-z0-9.\-]{2,60}$', v):
                    c[k] = v
            ai_save(c); return self.js(ai_public())
        if what == 'models':                             # 1.10.3: the models this key can use (asks Google once)
            if not ai_key(c):
                return self.js({'ok': False, 'err': 'nokey'})
            try:
                ms = DR.list_models(ai_key(c))
            except DR.AIError as e:
                return self.js({'ok': False, 'err': e.code, 'msg': e.msg[:300], 'ai': ai_public()})
            if ms:
                c['models'] = [list(x) for x in ms]; ai_save(c)
            return self.js({'ok': True, 'n': len(ms), 'ai': ai_public()})
        if what == 'test':
            if not ai_key(c):
                return self.js({'ok': False, 'err': 'nokey'})
            try:
                info = {}
                txt = ai_try(lambda md: DR.test_key(ai_key(c), md), ai_model(c, 'model'), info); ai_count()
                return self.js({'ok': True, 'reply': txt[:40], 'info': info})
            except DR.AIError as e:
                log('ai test:', e.code, e.msg[:200]); return self.js({'ok': False, 'err': e.code, 'msg': e.msg[:300]})
        if what == 'direct':
            try:
                ui, keep, frame_fn, audio_fn = director_inputs()
            except Exception as e:
                return self.js({'ok': False, 'err': 'nodata', 'msg': str(e)})
            for k, t in b.get('ignore') or []:          # the previous automatic run (being replaced) is not "the user's pick"
                k = 'pose' if k == 'pose' else k
                if k in keep:
                    keep[k] = [u for u in keep[k] if abs(u - float(t)) > 0.02]
            info = {}
            mode = b.get('mode') or 'offline'
            scope = b.get('scope') if isinstance(b.get('scope'), dict) else None       # 1.10.3: whole clip / a range (+ appearances)
            try:
                R = DR.scope_of(ui, scope)[0]
            except Exception:
                return self.js({'ok': False, 'err': 'range', 'msg': 'range'})
            if mode == 'gemini':
                if not ai_key(c):
                    return self.js({'ok': False, 'err': 'nokey'})
                snd = c.get('send') or {'audio': True, 'frames': True}
                fb = {}
                try:
                    items, info = ai_try(lambda md: DR.plan_gemini(ui, ai_key(c), frame_fn, audio_fn, keep, md, send_audio=snd.get('audio', True),
                                                                   send_frames=snd.get('frames', True), log=log, scope=scope),
                                         ai_model(c, 'model'), fb)
                    info.update(fb)
                    ai_count()
                except DR.AIError as e:
                    log('ai direct:', e.code, e.msg[:300])
                    items = DR.plan_offline(ui, keep, scope)
                    return self.js({'ok': True, 'items': items, 'mode': 'offline', 'fallback': e.code, 'msg': e.msg[:300], 'ai': ai_public(),
                                    'range': list(R)})
            else:
                items = DR.plan_offline(ui, keep, scope)
            return self.js({'ok': True, 'items': items, 'mode': mode, 'info': info, 'ai': ai_public(),
                            'windows': DR.windows_of(ui), 'range': list(R)})
        if what == 'command':
            if not ai_key(c):
                return self.js({'ok': False, 'err': 'nokey'})
            try:
                ui = director_inputs()[0]
            except Exception:
                ui = {'duration': 0}
            try:
                items = ai_try(lambda md: DR.command(ai_key(c), str(b.get('text') or ''), float(b.get('t') or 0), ui, md), ai_model(c, 'fast'))
                ai_count()
                return self.js({'ok': True, 'items': items, 'ai': ai_public()})
            except DR.AIError as e:
                return self.js({'ok': False, 'err': e.code, 'msg': e.msg[:300]})
        return self.send(404, 'not found', 'text/plain')

    def api_state(self, q):
        G.last_client = time.time()
        G.had_client = True
        v = int(q.get('v', '-1'))
        with G.cond:
            if v == G.sv:
                G.cond.wait(timeout=float(q.get('wait', '1.0')))
            st, sv = G.state, G.sv
        G.last_client = time.time()
        ae = ae_status()
        out = {'sv': sv, 'alive': ae in ('ok', 'busy'), 'ae': ae, 'age': round(min(ae_age(), 9999), 1), 'op': ae_busy_op() if ae != 'ok' else '',
               'waiting': G.waiting, 'server': {'v': VERSION, 'tool': TOOL, 'bridge': G.bridge}, 'prep': G.prep}
        out['st'] = st if v != sv else None
        return self.js(out)

    def api_data(self):
        d = data_dir()
        if not d:
            return self.js({'ok': False})
        mp = os.path.join(d, 'mascot_map.json')
        us = os.path.join(d, 'ui_state.json')
        stamp = '%s|%s' % (os.path.getmtime(mp) if os.path.exists(mp) else 0, os.path.getmtime(us) if os.path.exists(us) else 0)
        c = G.data_cache.get(d)
        if not c or c[0] != stamp:
            out = {'ok': True, 'stamp': stamp, 'dir': d}
            for k, fp in (('map', mp), ('ui', us)):
                try:
                    out[k] = json.load(open(fp, encoding='utf-8'))
                except Exception:
                    out[k] = None
            hd = os.path.join(d, 'heard.txt')
            out['heard'] = read_text(hd) if os.path.exists(hd) else ''
            c = (stamp, json.dumps(out, separators=(',', ':')).encode('utf-8'))
            G.data_cache[d] = c
        return self.send(200, c[1])

    def api_aeframe(self, q):
        if ae_status() == 'off':
            return self.send(503, 'After Effects is not connected', 'text/plain')
        fd = os.path.join(G.bridge, 'frames')
        os.makedirs(fd, exist_ok=True)
        with G.seq_lock:
            G.seq += 1
            n = G.seq
        fp = os.path.join(fd, 'f_%d.png' % n)
        r = send_cmd({'op': 'frame', 'ct': float(q.get('ct', '0')), 'path': fp})
        if not r.get('ok'):
            return self.js(r, 409)
        # saveFrameToPng returns before the file is written: wait until it exists and stops growing
        t_end, last = time.time() + 15, -1
        while time.time() < t_end:
            if os.path.exists(fp):
                sz = os.path.getsize(fp)
                if sz > 0 and sz == last:
                    break
                last = sz
            time.sleep(0.12)
        else:
            return self.send(504, 'After Effects did not render the frame', 'text/plain')
        import cv2
        im = cv2.imread(fp, cv2.IMREAD_COLOR)
        try:
            os.remove(fp)
        except OSError:
            pass
        if im is None:
            return self.send(500, 'bad frame', 'text/plain')
        w = int(q.get('w', '1280'))
        if im.shape[1] > w:
            im = cv2.resize(im, (w, int(im.shape[0] * w / im.shape[1])), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 90])
        return self.send(200, buf.tobytes(), 'image/jpeg')

    def api_script_get(self):
        m = (G.state or {}).get('m') or {}
        sp = m.get('script') or ''
        if sp and os.path.isfile(sp):
            return self.js({'ok': True, 'path': sp, 'text': read_text(sp), 'heard': False})
        d = data_dir()
        hd = os.path.join(d, 'heard.txt') if d else ''
        if hd and os.path.isfile(hd):
            return self.js({'ok': True, 'path': '', 'text': read_text(hd), 'heard': True, 'missing': sp})
        return self.js({'ok': True, 'path': '', 'text': '', 'heard': False, 'missing': sp})

    def api_script_post(self, b):
        m = (G.state or {}).get('m') or {}
        text = str(b.get('text', '')).replace('\r\n', '\n')
        path = b.get('path') or m.get('script') or ''
        if b.get('as_new') or not path:
            d = data_dir()
            if not d:
                return self.js({'ok': False, 'err': 'nodata'})
            path = os.path.join(d, 'script_studio.txt')
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\r\n' if WIN else '\n') as f:
            f.write(text)
        r = {'ok': True, 'path': path}
        if os.path.normcase(path) != os.path.normcase(m.get('script') or '') and ae_alive():
            r['ae'] = send_cmd({'op': 'script', 'path': path})
        return self.js(r)


# ---------------------------------------------------------------- window
def find_browser():
    if not WIN:
        for n in ('microsoft-edge', 'google-chrome', 'chromium', 'chromium-browser'):
            p = shutil.which(n)
            if p:
                return p
        return None
    env = os.environ
    cands = []
    for base in (env.get('ProgramFiles(x86)'), env.get('ProgramFiles'), env.get('LOCALAPPDATA')):
        if base:
            cands += [os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
                      os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe')]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def open_window(url):
    br = find_browser()
    if br:
        prof = os.path.join(localdata(), 'Trilomo', 'lumo', 'app_window')
        os.makedirs(prof, exist_ok=True)
        args = [br, '--app=' + url, '--user-data-dir=' + prof, '--window-size=1600,980', '--no-first-run',
                '--no-default-browser-check', '--disable-features=Translate', '--autoplay-policy=no-user-gesture-required']
        try:
            kw = {'creationflags': 0x00000008} if WIN else {}       # DETACHED_PROCESS
            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            log('window:', br)
            return True
        except Exception as e:
            log('browser start failed', e)
    webbrowser.open(url)
    return False


def already_running(port):
    try:
        import urllib.request
        r = urllib.request.urlopen('http://127.0.0.1:%d/api/ping' % port, timeout=1.5)
        return json.loads(r.read().decode('utf-8')).get('app') == 'TrilomoLumo'
    except Exception:
        return False


EMB = {'srv': None}


def start_embedded(port=8704, bridge='', cache='', data='', hook=None):
    """1.11: run the studio inside Trilomo (a thread). Returns the port. Never exits the process."""
    if EMB['srv'] is not None:
        return G.port
    G.embedded = True
    G.stop = False
    if hook:
        HOOK.update(hook)
    G.bridge = bridge or PATHS.get('bridge') or lumo_dir('bridge')
    G.cache = cache or PATHS.get('studio_cache') or os.path.join(localdata(), 'Trilomo', 'lumo', 'studio_cache')
    G.data = data or PATHS.get('data') or ''
    G.occ = lumo_dir('occ')
    for d in (G.bridge, G.cache, G.data):
        if d:
            os.makedirs(d, exist_ok=True)
    G.log_path = os.path.join(os.path.dirname(G.bridge), 'studio_log.txt')
    try:
        if os.path.getsize(G.log_path) > 300000:
            os.remove(G.log_path)
    except OSError:
        pass
    G.stay = True
    G.t0 = time.time()
    srv = None
    for k in range(12):
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', port + k), H)
            port = port + k
            break
        except OSError:
            continue
    if not srv:
        raise RuntimeError('LUMO_NO_PORT')
    srv.daemon_threads = True
    G.port = port
    for n in os.listdir(G.bridge):
        if n.startswith(('cmd_', 'ack_', 'tmp_')) or n.endswith('.tmp'):
            try:
                os.remove(os.path.join(G.bridge, n))
            except OSError:
                pass
    EMB['srv'] = srv
    threading.Thread(target=read_state_loop, name='lumo-state', daemon=True).start()
    threading.Thread(target=heartbeat, name='lumo-beat', daemon=True).start()
    threading.Thread(target=lambda: srv.serve_forever(poll_interval=0.3), name='lumo-http', daemon=True).start()
    log('Trilomo Lumo studio %s inside Trilomo on 127.0.0.1:%d  (bridge %s)' % (VERSION, port, G.bridge))
    return port


def stop_embedded():
    srv = EMB.get('srv')
    if srv is None:
        return
    G.stop = True
    try:
        srv.shutdown(); srv.server_close()
    except Exception:
        pass
    EMB['srv'] = None


def main():
    if sys.stdout is None or sys.stderr is None:          # pythonw (no console): tracebacks must not crash the threads
        sys.stdout = sys.stderr = open(os.devnull, 'w')
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8704)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--open', action='store_true', help='open the app window')
    ap.add_argument('--bridge', default='')
    ap.add_argument('--cache', default='')
    ap.add_argument('--stay', action='store_true', help='keep running without a window')
    a = ap.parse_args()
    G.bridge = a.bridge or PATHS.get('bridge') or lumo_dir('bridge')
    G.cache = a.cache or PATHS.get('studio_cache') or os.path.join(localdata(), 'Trilomo', 'lumo', 'studio_cache')
    G.data = PATHS.get('data') or ''
    os.makedirs(G.bridge, exist_ok=True)
    os.makedirs(G.cache, exist_ok=True)
    G.log_path = os.path.join(os.path.dirname(G.bridge), 'studio_log.txt')
    try:
        if os.path.getsize(G.log_path) > 300000:
            os.remove(G.log_path)
    except OSError:
        pass
    G.stay = a.stay
    G.t0 = time.time()
    url = 'http://127.0.0.1:%d/' % a.port
    for k in range(6):
        if already_running(a.port + k):
            log('already running - opening the window')
            if a.open:
                open_window('http://127.0.0.1:%d/' % (a.port + k))
            return
    port = a.port
    srv = None
    for k in range(6):
        try:
            srv = ThreadingHTTPServer((a.host, port + k), H)
            port = port + k
            break
        except OSError:
            continue
    if not srv:
        log('no free port')
        sys.exit(1)
    srv.daemon_threads = True
    G.port = port
    url = 'http://127.0.0.1:%d/' % port
    # commands of an earlier session must never run now
    for n in os.listdir(G.bridge):
        if n.startswith(('cmd_', 'ack_', 'tmp_')) or n.endswith('.tmp'):
            try:
                os.remove(os.path.join(G.bridge, n))
            except OSError:
                pass
    threading.Thread(target=read_state_loop, daemon=True).start()
    threading.Thread(target=heartbeat, daemon=True).start()
    log('Trilomo Lumo studio %s on %s  (bridge %s)' % (VERSION, url, G.bridge))
    if a.open:
        threading.Timer(0.4, open_window, args=(url,)).start()
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        G.stop = True
        try:
            os.remove(os.path.join(G.bridge, 'server.json'))
        except OSError:
            pass


if __name__ == '__main__':
    main()
