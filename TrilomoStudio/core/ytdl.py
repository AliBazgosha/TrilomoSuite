"""MemeVault v10: robust yt-dlp runner.

Why: newer yt-dlp prints "Deprecated Feature: Support for Python version 3.10 ..." on stderr (and later releases refuse to
start on Python < 3.11 at all). MemeVault used to show any stderr text as the error. Now:
  * warnings / deprecation lines are ignored; success = return code 0 + the file really exists;
  * the official STANDALONE binary (yt-dlp.exe - bundles its own Python 3.13 + the YouTube EJS solver) is preferred.
    It is downloaded once into  bin/  next to this file when the venv Python is older than 3.11 or the pip copy fails;
  * if YouTube needs a JavaScript runtime, Deno is fetched into the same bin/ folder (yt-dlp.exe finds it there).
Settings (config.json, all optional):  "ytdlp_mode": "auto" | "bin" | "pip"
"""
import os, re, sys, json, time, shutil, zipfile, threading, subprocess, urllib.request
import ytcookies as YC

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(os.environ.get('TRILOMO_CORE_HOME') or HERE, 'bin')
WIN = sys.platform.startswith('win')
MAC = sys.platform == 'darwin'
EXE = 'yt-dlp.exe' if WIN else ('yt-dlp_macos' if MAC else 'yt-dlp_linux')
EXE_URL = 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/' + EXE
DENO = 'deno.exe' if WIN else 'deno'
DENO_URL = 'https://github.com/denoland/deno/releases/latest/download/deno-' + (
    'x86_64-pc-windows-msvc' if WIN else ('aarch64-apple-darwin' if MAC else 'x86_64-unknown-linux-gnu')) + '.zip'
NOISE = re.compile(r'^\s*$|^WARNING:|Deprecated Feature|deprecat|Support for Python version|python\.org|^\s*\^|^\s*(Please|See)\s', re.I)
PY_TOO_OLD = re.compile(r'ImportError|Python version .* (is )?not supported|requires Python|unsupported Python|SyntaxError', re.I)
JS_NEED = re.compile(r'JavaScript runtime|n challenge|signature solving|Requested format is not available|Only images are available', re.I)
_lock = threading.Lock()
STATUS = {'msg': ''}


def py_ok():
    return sys.version_info >= (3, 11)


def local_bin():
    p = os.path.join(BIN, EXE)
    return p if os.path.isfile(p) and os.path.getsize(p) > 1_000_000 else None


def local_deno():
    p = os.path.join(BIN, DENO)
    return p if os.path.isfile(p) and os.path.getsize(p) > 1_000_000 else None


def clean_err(text):
    """The real reason, without warnings/deprecation noise. '' when nothing but noise."""
    lines = [l.strip() for l in (text or '').splitlines()]
    errs = [l for l in lines if l.startswith('ERROR:')]
    if errs:
        return ' | '.join(errs[-2:])[-300:]
    rest = [l for l in lines if not NOISE.search(l)]
    return ' | '.join(rest[-2:])[-300:]


def _fetch(url, dst, proxy='', timeout=180):
    handlers = [urllib.request.ProxyHandler({'http': proxy, 'https': proxy})] if proxy else []
    op = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={'User-Agent': 'Trilomo/0.10'})
    tmp = dst + '.part'
    with op.open(req, timeout=timeout) as r, open(tmp, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dst)


def ensure_bin(proxy='', force=False):
    """Download the official standalone yt-dlp once. Returns its path or None."""
    with _lock:
        p = local_bin()
        if p and not force:
            return p
        os.makedirs(BIN, exist_ok=True)
        dst = os.path.join(BIN, EXE)
        try:
            STATUS['msg'] = 'downloading ' + EXE
            _fetch(EXE_URL, dst, proxy)
            if not WIN:
                os.chmod(dst, 0o755)
            STATUS['msg'] = ''
            _mark('bin_checked')
            return local_bin()
        except Exception as e:
            STATUS['msg'] = f'{EXE} download failed: {e}'
            try:
                os.remove(dst + '.part')
            except OSError:
                pass
            return local_bin()


def ensure_deno(proxy=''):
    with _lock:
        if local_deno():
            return local_deno()
        os.makedirs(BIN, exist_ok=True)
        z = os.path.join(BIN, 'deno.zip')
        try:
            STATUS['msg'] = 'downloading deno (JavaScript runtime for YouTube)'
            _fetch(DENO_URL, z, proxy, timeout=300)
            with zipfile.ZipFile(z) as zf:
                zf.extract(DENO, BIN)
            if not WIN:
                os.chmod(os.path.join(BIN, DENO), 0o755)
            STATUS['msg'] = ''
        except Exception as e:
            STATUS['msg'] = f'deno download failed: {e}'
        finally:
            try:
                os.remove(z)
            except OSError:
                pass
        return local_deno()


def _marks():
    try:
        return json.load(open(os.path.join(BIN, 'state.json'), encoding='utf-8'))
    except Exception:
        return {}


def _mark(k):
    try:
        m = _marks(); m[k] = time.time()
        os.makedirs(BIN, exist_ok=True)
        json.dump(m, open(os.path.join(BIN, 'state.json'), 'w', encoding='utf-8'))
    except Exception:
        pass


def pip_exe():
    for c in (shutil.which('yt-dlp'), os.path.join(os.path.dirname(sys.executable), 'yt-dlp' + ('.exe' if WIN else '')),
              os.path.join(os.path.dirname(sys.executable), 'Scripts', 'yt-dlp.exe')):
        if c and os.path.isfile(c):
            return c
    return None


def resolve(cfg, allow_download=True):
    """[program] to run, most reliable first."""
    mode = (cfg.get('ytdlp_mode') or 'auto').lower()
    b = local_bin()
    if mode != 'pip':
        if b:
            return [b]
        if (mode == 'bin' or not py_ok()) and allow_download:
            b = ensure_bin((cfg.get('proxy') or '').strip())
            if b:
                return [b]
    p = pip_exe()
    if p:
        return [p]
    if allow_download:
        b = ensure_bin((cfg.get('proxy') or '').strip())
        if b:
            return [b]
    return None


def run(cfg, args, timeout=900, nowin=0):
    """Run yt-dlp with args. Returns (returncode, stdout, stderr_raw, used_program). Never raises for warnings."""
    proxy = (cfg.get('proxy') or '').strip()
    prog = resolve(cfg)
    if not prog:
        return 127, '', 'ERROR: yt-dlp is not installed and the standalone download failed', None

    yt = YC.is_yt(args)
    # 1.5.5: exactly as before 1.5.3 - no cookies, no robot Chrome. Only when YouTube answers «not a bot» and you have signed in
    # once (the «ورود یوتیوب» window) the same command runs once more with that sign-in.
    use_ck = {'on': False}

    def once(p):
        extra = []
        if proxy:
            extra += ['--proxy', proxy]
        if use_ck['on']:
            extra += ['--cookies', YC.path()]
        if local_deno() and p[0] != local_bin():  # the standalone binary finds deno in its own folder by itself
            extra += ['--js-runtimes', 'deno:' + local_deno()]
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1', PYTHONWARNINGS='ignore')
        r = subprocess.run(p + ['--encoding', 'utf-8'] + extra + args, capture_output=True, timeout=timeout, creationflags=nowin, env=env)
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    code, out, err = once(prog)
    if code != 0 and prog[0] != local_bin() and (PY_TOO_OLD.search(err) or not clean_err(err) or JS_NEED.search(err)):
        b = ensure_bin(proxy)  # pip copy too old / refuses this Python -> standalone binary
        if b:
            prog = [b]; code, out, err = once(prog)
    if code != 0 and JS_NEED.search(err) and not local_deno():
        if ensure_deno(proxy):
            code, out, err = once(prog)
    if code != 0 and yt and YC.BOT_RX.search(err or '') and YC.have():
        use_ck['on'] = True
        code, out, err = once(prog)    # 1.5.5: once with your YouTube sign-in
    if code != 0 and yt and YC.BOT_RX.search(err or ''):
        err = (err or '') + '\nERROR: YT_LOGIN'
    return code, out, err, prog[0]


def background_upkeep(cfg, nowin=0, log=print):
    """At start-up: fetch the standalone binary when this Python is too old, and self-update it every 3 days."""
    def job():
        try:
            if (cfg.get('ytdlp_mode') or 'auto') == 'pip':
                return
            b = local_bin()
            if not b and not py_ok():
                b = ensure_bin((cfg.get('proxy') or '').strip())
                if b:
                    log(f'[yt-dlp] Python {sys.version_info.major}.{sys.version_info.minor} -> using standalone {EXE} in bin/')
                return
            if b and time.time() - _marks().get('bin_checked', 0) > 3 * 86400:
                args = [b, '-U'] + (['--proxy', cfg['proxy'].strip()] if (cfg.get('proxy') or '').strip() else [])
                subprocess.run(args, capture_output=True, timeout=300, creationflags=nowin)
                _mark('bin_checked')
        except Exception as e:
            log(f'[yt-dlp] upkeep: {e}')
    threading.Thread(target=job, daemon=True).start()


def version_info(cfg):
    prog = resolve(cfg, allow_download=False)
    v = ''
    if prog:
        try:
            v = subprocess.run(prog + ['--version'], capture_output=True, timeout=30).stdout.decode('utf-8', 'replace').strip()
        except Exception:
            pass
    return {'program': prog[0] if prog else None, 'standalone': bool(prog and prog[0] == local_bin()), 'version': v,
            'python': '.'.join(map(str, sys.version_info[:3])), 'python_ok': py_ok(), 'deno': bool(local_deno()), 'status': STATUS['msg']}
