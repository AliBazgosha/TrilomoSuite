"""Trilomo 1.5.2 - YouTube «Sign in to confirm you're not a bot».

YouTube now often refuses anonymous downloads (memes, previews, search) with that message - mostly for VPN / shared IPs.
The cure is the cookies of a signed-in YouTube account. Trilomo does NOT ask for a password and does not read your everyday
Chrome: it uses the robot Chrome of the music bot (TrilomoData/music/chrome_profile, debug port 9334), where you already
signed in to YouTube Studio. Its youtube.com / google.com cookies are copied (through Chrome's own DevTools port) to
TrilomoData/core/yt_cookies.txt and handed to yt-dlp with --cookies. Not signed in yet -> the robot Chrome opens the Google
sign-in page once and Trilomo waits until you are in.

The file is refreshed from the robot Chrome whenever that Chrome is open (YouTube rotates the cookies of an open browser).
"""
import os, re, sys, time, shutil, threading, subprocess, urllib.request

BOT_RX = re.compile(r"not a bot|Sign in to confirm|LOGIN_REQUIRED|use --cookies|cookies-from-browser|age[- ]restricted|"
                    r"inappropriate for some users|Private video\. Sign in|members-only", re.I)
LOGIN_NAMES = ('SAPISID', '__Secure-3PAPISID', '__Secure-1PAPISID', 'LOGIN_INFO')
DOMAINS = ('youtube.com', 'google.com', 'youtu.be', 'googlevideo.com')
SIGNIN = 'https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F'
ST = {'state': 'idle', 'msg': '', 'at': 0, 'n': 0}
_lock = threading.Lock()
_job = {'t': None}


def home():
    return os.environ.get('TRILOMO_CORE_HOME') or os.path.dirname(os.path.abspath(__file__))


def path():
    return os.path.join(home(), 'yt_cookies.txt')


def port():
    try:
        return int(os.environ.get('TRILOMO_YT_CDP') or 9334)
    except ValueError:
        return 9334


def profile():
    """the music robot's Chrome profile (data_home/music/chrome_profile; core home = data_home/core)"""
    return os.environ.get('TRILOMO_YT_PROFILE') or os.path.join(os.path.dirname(home()), 'music', 'chrome_profile')


def have():
    """a cookies file with a signed-in YouTube session"""
    try:
        txt = open(path(), encoding='utf-8', errors='ignore').read()
    except OSError:
        return False
    return any(re.search(r'youtube\.com\t[^\n]*\t%s\t' % re.escape(n), txt) for n in LOGIN_NAMES)


def is_yt(args):
    return any(re.search(r'youtube\.com|youtu\.be|^ytsearch', str(a)) for a in args)


def logged_in(cookies):
    return any(c.get('name') in LOGIN_NAMES and 'youtube.com' in (c.get('domain') or '') for c in cookies)


def write(cookies, fp=None):
    """Netscape cookies.txt (the format yt-dlp reads) - only YouTube / Google cookies, written atomically"""
    fp = fp or path()
    lines = ['# Netscape HTTP Cookie File', '# Trilomo: from the music robot Chrome (YouTube / Google only)', '']
    n = 0
    for c in cookies:
        d = c.get('domain') or ''
        if not any(d.lstrip('.').endswith(x) for x in DOMAINS):
            continue
        exp = c.get('expires')
        exp = int(exp) if isinstance(exp, (int, float)) and exp > 0 else 0
        v = str(c.get('value', '')).replace('\n', '').replace('\t', '')
        lines.append('\t'.join((d, 'TRUE' if d.startswith('.') else 'FALSE', c.get('path') or '/', 'TRUE' if c.get('secure') else 'FALSE',
                                str(exp), str(c.get('name', '')), v)))
        n += 1
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    tmp = fp + '.part'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(tmp, fp)
    return n


def import_txt(txt):
    """1.5.10: a cookies.txt exported from your own browser (e.g. the «Get cookies.txt LOCALLY» extension) -> yt-dlp's file.
    Only YouTube / Google lines are kept; it must hold a signed-in YouTube session."""
    cks = []
    for ln in str(txt or '').replace('\r', '').split('\n'):
        if ln.startswith('#HttpOnly_'):
            ln = ln[len('#HttpOnly_'):]
        if not ln.strip() or ln.startswith('#'):
            continue
        f = ln.split('\t')
        if len(f) < 7:
            continue
        try:
            exp = int(float(f[4] or 0))
        except ValueError:
            exp = 0
        cks.append({'domain': f[0], 'path': f[2] or '/', 'secure': f[3].upper() == 'TRUE', 'expires': exp, 'name': f[5], 'value': f[6]})
    if not cks:
        return {'ok': False, 'msg': 'این فایل cookies.txt نیست (فرمت Netscape لازم است).'}
    if not logged_in(cks):
        return {'ok': False, 'msg': 'در این فایل ورود یوتیوب نیست: اول در مرورگرت وارد youtube.com شو، بعد روی همان صفحه خروجی بگیر.'}
    with _lock:
        ST['n'] = write(cks)
        ST['at'] = time.time()
        ST.update(state='done', msg='کوکی‌های یوتیوب از فایل خودت وارد شد ✓ (%d کوکی)' % ST['n'])
    return {'ok': True, 'n': ST['n'], 'msg': ST['msg'], 'have': have()}


def cdp_alive(p=None):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/json/version' % (p or port()), timeout=1.2) as r:
            return 'webSocketDebuggerUrl' in r.read().decode('utf-8', 'ignore')
    except Exception:
        return False


def _in_thread(fn, timeout=60):
    """Playwright's sync API in a fresh thread (the server threads may own an asyncio loop)"""
    box = {}

    def run():
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                br = pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % port(), timeout=20000)
                box['v'] = fn(br)
        except Exception as e:
            box['e'] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout)
    if 'e' in box:
        raise box['e']
    return box.get('v')


def _all_cookies(br):
    out = []
    for ctx in br.contexts:
        try:
            out += ctx.cookies()
        except Exception:
            pass
    return out


def refresh():
    """robot Chrome open and signed in -> fresh cookies file. True / False (never raises)"""
    if not cdp_alive():
        return False
    try:
        cks = _in_thread(_all_cookies, 40) or []
    except Exception:
        return False
    if not logged_in(cks):
        return False
    with _lock:
        ST['n'] = write(cks)
        ST['at'] = time.time()
    return True


def chrome_exe():
    env = os.environ.get
    c = []
    if os.name == 'nt':
        for base in (env('PROGRAMFILES'), env('PROGRAMFILES(X86)'), env('LOCALAPPDATA')):
            if base:
                c.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
        for base in (env('PROGRAMFILES(X86)'), env('PROGRAMFILES')):
            if base:
                c.append(os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'))
    elif sys.platform == 'darwin':
        c.append('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge'):
        p = shutil.which(n)
        if p:
            c.append(p)
    return next((x for x in c if os.path.exists(x)), '')


def launch(url='https://www.youtube.com/'):
    if cdp_alive():
        return True
    exe = chrome_exe()
    if not exe:
        raise RuntimeError('CHROME_NOT_FOUND')
    os.makedirs(profile(), exist_ok=True)
    kw = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL, 'stdin': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = 0x00000008 | 0x00000200
    subprocess.Popen([exe, '--remote-debugging-port=%d' % port(), '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + profile(),
                      '--no-first-run', '--no-default-browser-check', '--disable-features=Translate', url], **kw)
    for _ in range(40):
        if cdp_alive():
            return True
        time.sleep(0.5)
    raise RuntimeError('CHROME_NO_DEBUG_PORT')


def _say(state, msg):
    with _lock:
        ST.update(state=state, msg=msg)


def _open_signin(br):
    ctx = br.contexts[0] if br.contexts else br.new_context()
    for pg in ctx.pages:
        if 'accounts.google' in (pg.url or ''):
            pg.bring_to_front()
            return True
    pg = ctx.new_page()
    pg.goto(SIGNIN, wait_until='domcontentloaded', timeout=60000)
    pg.bring_to_front()
    return True


def _login_job(wait):
    try:
        _say('working', 'باز کردن Chrome ربات (همان پنجره‌ای که در Studio وارد شدی)…')
        launch()
        time.sleep(2.5)
        if refresh():
            _say('done', 'ورود یوتیوب آماده است ✓ (از Chrome ربات)')
            return
        try:
            _in_thread(_open_signin, 80)
        except Exception:
            pass
        _say('need_login', 'در پنجره‌ی Chrome ربات که باز شد با حساب گوگلت وارد یوتیوب شو؛ Trilomo خودش منتظر می‌ماند و بعد ادامه می‌دهد.')
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(3)
            if not cdp_alive():
                _say('error', 'پنجره‌ی Chrome ربات بسته شد؛ دوباره «ورود یوتیوب» را بزن.')
                return
            if refresh():
                _say('done', 'ورود یوتیوب انجام شد ✓')
                return
        _say('error', 'ورود تا ۱۵ دقیقه انجام نشد؛ هر وقت آماده بودی دوباره بزن.')
    except Exception as e:
        _say('error', {'CHROME_NOT_FOUND': 'Google Chrome پیدا نشد؛ آن را نصب کن.',
                       'CHROME_NO_DEBUG_PORT': 'Chrome ربات باز شد ولی جواب نداد؛ پنجره‌اش را ببند و دوباره بزن.'}.get(str(e), 'خطا: %s' % str(e)[:160]))


def login(wait=900):
    """start (or join) the one-time sign-in; poll status()"""
    with _lock:
        t = _job['t']
        if t and t.is_alive():
            return dict(ST)
        ST.update(state='working', msg='شروع…')
        _job['t'] = threading.Thread(target=_login_job, args=(wait,), daemon=True)
        _job['t'].start()
        return dict(ST)


def status():
    with _lock:
        return dict(ST, have=have(), robot=cdp_alive())
