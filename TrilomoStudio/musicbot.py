"""Trilomo 1.2 - the YouTube Audio Library robot.

It works only through YouTube Studio's own Audio Library page and its own «Download» button (the licence allows only that way),
in a SEPARATE Chrome window with its own profile (log in once with the account of your channel):
  catalogue   reads the track list (title, genre, mood, artist, duration, licence type) page by page -> music/catalog.json
  shopping    for each wanted part of a video (mood, genre, minimum length) it picks catalogue tracks (benchmark artists first,
              never one you already have), searches its exact title, hovers the row, clicks «Download», accepts the licence prompt,
              saves the MP3 to music/audiolibrary/ with <file>.json (all the row data + the date) and a screenshot of the row as proof;
              Creative Commons tracks: it opens the licence pop-up and keeps the attribution text
Polite: one browser tab, pauses between clicks, at most music_bot_max downloads per run. Nothing is uploaded or changed in Studio.
When Studio's page changes, the robot saves a snapshot (music/_debug) and says so instead of guessing.
"""
import os, re, json, time, random, threading, subprocess, urllib.request

X = {}
ST = {'status': 'idle', 'msg': '', 'log': [], 'done': [], 'pct': 0, 'need': '', 'at': 0}
LOCK = threading.Lock()
STUDIO = 'https://studio.youtube.com/'
CONT = threading.Event()
STOP = threading.Event()


def init(**kw):
    X.update(kw)


def _say(m, status=None, pct=None):
    with LOCK:
        if status:
            ST['status'] = status
        ST['msg'] = m
        if pct is not None:
            ST['pct'] = pct
        ST['log'] = (ST['log'] + [time.strftime('%H:%M:%S ') + m])[-60:]
        ST['at'] = time.time()
    try:
        X['log']('musicbot', m)
    except Exception:
        pass


def state():
    with LOCK:
        s = dict(ST)
    s['chrome'] = cdp_alive()
    s['catalog'] = len(load_catalog().get('tracks') or [])
    return s


def C(k, d=None):
    try:
        v = (X['cfg']() or {}).get(k)
    except Exception:
        v = None
    return d if v is None else v


def port():
    return int(C('music_cdp_port') or 9334)


def profile():
    return os.path.join(X['M'].lib_dir(), 'chrome_profile')


def cdp_alive():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:%d/json/version' % port(), timeout=1.2) as r:
            return 'webSocketDebuggerUrl' in r.read().decode('utf-8', 'ignore')
    except Exception:
        return False


def chrome_path():
    p = C('flow_chrome') or ''
    if p and os.path.exists(p):
        return p
    try:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
        from flowbot import chrome_candidates
        for c in chrome_candidates():
            if os.path.exists(c):
                return c
    except Exception:
        pass
    return ''


def open_chrome():
    if cdp_alive():
        return {'ok': True, 'already': True}
    exe = chrome_path()
    if not exe:
        return {'ok': False, 'err': 'CHROME_NOT_FOUND'}
    os.makedirs(profile(), exist_ok=True)
    dl = os.path.join(X['M'].lib_dir(), 'audiolibrary')
    args = [exe, '--remote-debugging-port=%d' % port(), '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + profile(),
            '--no-first-run', '--no-default-browser-check', '--disable-features=Translate', STUDIO]
    kw = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = 0x00000008 | 0x00000200
    subprocess.Popen(args, **kw)
    for _ in range(40):
        if cdp_alive():
            return {'ok': True, 'dl': dl}
        time.sleep(0.5)
    return {'ok': False, 'err': 'CHROME_NO_DEBUG_PORT'}


def _cat_path():
    return os.path.join(X['M'].lib_dir(), 'catalog.json')


CAT_V = 2                                               # 1.5.2: the 2026 Audio Library reader


def load_catalog():
    try:
        return json.load(open(_cat_path(), encoding='utf-8'))
    except Exception:
        return {'v': 1, 'tracks': [], 'at': 0}


def save_catalog(cat):
    json.dump(cat, open(_cat_path(), 'w', encoding='utf-8'), ensure_ascii=False)


# ---------------------------------------------------------------- page helpers (Studio's markup is not public: text + roles, not class names)
ROWS_JS = r"""() => {
  const dur = /^\d{1,2}:\d{2}$/;
  let rows = [...document.querySelectorAll('ytmus-library-row, ytcp-music-library-row, [role="row"]')]
      .filter(r => /\b\d{1,2}:\d{2}\b/.test(r.innerText || '') && (r.innerText || '').length < 700);
  if (!rows.length) {
    const leaves = [...document.querySelectorAll('div,span,td')].filter(e => !e.children.length && dur.test((e.textContent || '').trim()));
    rows = leaves.map(e => { let r = e;
      for (let i = 0; i < 7 && r.parentElement; i++) { r = r.parentElement;
        const p = r.parentElement; if (p && [...p.children].filter(x => x.tagName === r.tagName).length >= 3 && (r.innerText || '').split('\n').length >= 3) break; }
      return r; });
  }
  rows = [...new Set(rows)];
  return rows.map((r, i) => { r.setAttribute('data-tri-row', String(i));
    const cells = (r.innerText || '').split('\n').map(s => s.trim()).filter(Boolean);
    const labels = [...r.querySelectorAll('[aria-label],[title],[icon]')].map(e => (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || '') + ' ' + (e.getAttribute('icon') || '')).join(' | ');
    const cc = !!r.querySelector('a[href*="creativecommons"]') || /creative commons|attribution required|cc[ -]by/i.test(labels);
    return {i, cells, cc, labels: labels.slice(0, 400)}; });
}"""
GEN = ['alternative & punk', 'ambient', "children's", 'cinematic', 'classical', 'country & folk', 'dance & electronic', 'hip hop & rap',
       'holiday', 'jazz & blues', 'pop', 'r&b & soul', 'reggae', 'rock']
MOO = ['angry', 'bright', 'calm', 'dark', 'dramatic', 'funky', 'happy', 'inspirational', 'romantic', 'sad']


# 1.5.2: the 2026 Audio Library shows genre + moods in ONE cell ("Bright, Happy, Pop") and its own genre / mood words
GEN_ALIAS = {'hip-hop': 'hip hop & rap', 'hip hop': 'hip hop & rap', 'rap': 'hip hop & rap', 'jazz': 'jazz & blues', 'blues': 'jazz & blues',
             'electronic': 'dance & electronic', 'dance': 'dance & electronic', 'edm': 'dance & electronic', 'r&b': 'r&b & soul',
             'soul': 'r&b & soul', 'country': 'country & folk', 'folk': 'country & folk', 'alternative': 'alternative & punk',
             'punk': 'alternative & punk', 'indie': 'alternative & punk', 'children': "children's", 'kids': "children's", 'metal': 'rock',
             'orchestral': 'cinematic', 'soundtrack': 'cinematic', 'lo-fi': 'ambient', 'lofi': 'ambient', 'chillout': 'ambient',
             'world': 'world', 'latin': 'latin'}
MOOD_ALIAS = {'chill': 'calm', 'relaxed': 'calm', 'relaxing': 'calm', 'peaceful': 'calm', 'epic': 'dramatic', 'suspenseful': 'dark',
              'suspense': 'dark', 'mysterious': 'dark', 'tense': 'dark', 'scary': 'dark', 'eerie': 'dark', 'groovy': 'funky',
              'uplifting': 'inspirational', 'hopeful': 'inspirational', 'motivational': 'inspirational', 'melancholic': 'sad',
              'melancholy': 'sad', 'playful': 'happy', 'upbeat': 'happy', 'cheerful': 'happy', 'energetic': 'bright', 'love': 'romantic',
              'sentimental': 'romantic', 'aggressive': 'angry'}


def _genre(t):
    t = t.strip().lower()
    return t if t in GEN else GEN_ALIAS.get(t, '')


def _mood(t):
    t = t.strip().lower()
    return t if t in MOO else MOOD_ALIAS.get(t, '')


def _tag_cell(c):
    """'Bright, Happy, Pop' / 'Dramatic' -> its tokens when (almost) every token is a genre or mood word, else None
    (an artist list like 'NEFFEX, Bryce Savage' is not a tag cell)"""
    toks = [t.strip() for t in c.split(',') if t.strip()]
    if not toks or len(c) > 80:
        return None
    known = sum(1 for t in toks if _genre(t) or _mood(t))
    return toks if known and known >= max(1, len(toks) - (1 if len(toks) >= 3 else 0)) else None


def parse_row(r):
    cells = [c for c in r['cells'] if c.lower() not in ('download', 'play', 'pause', 'add to library', 'star', 'more', 'more actions')]
    out = {'title': '', 'artist': '', 'genre': '', 'moods': [], 'dur': 0, 'license': 'cc-by' if r.get('cc') else 'yal', 'raw': cells[:10]}
    di = None
    tagc = set()
    for k, c in enumerate(cells):
        m = re.match(r'^(\d{1,2}):(\d{2})$', c)
        if m and di is None:
            out['dur'] = int(m.group(1)) * 60 + int(m.group(2))
            di = k
            continue
        if 'creative commons' in c.lower():
            out['license'] = 'cc-by'
            continue
        m = re.match(r'^(\d{2,3})\s*BPM$', c, re.I)
        if m:
            out['bpm'] = int(m.group(1))
            continue
        toks = _tag_cell(c) if k else None           # the first cell is always the title (a track may be called «Happy»)
        if toks is None:
            continue
        tagc.add(k)
        for t in toks:
            g, mo = _genre(t), _mood(t)
            if mo and mo not in out['moods']:
                out['moods'].append(mo)
            elif g and not out['genre']:
                out['genre'] = g
        out.setdefault('tags', []).extend(t.lower() for t in toks)
    rest = [c for k, c in enumerate(cells) if k not in tagc and not re.match(r'^\d{1,2}:\d{2}$', c) and not re.match(r'^\d{2,3}\s*BPM$', c, re.I)
            and not re.search(r'licen[sc]e|creative commons|^\d{1,2} \w{3} \d{4}$|^\w{3} \d{1,2}, \d{4}$|^\d+ (days?|weeks?|months?) ago$', c, re.I)]
    if rest:
        out['title'] = rest[0]
    if len(rest) > 1:
        out['artist'] = rest[1]
    return out


def _debug(page, why):
    d = os.path.join(X['M'].lib_dir(), '_debug')
    os.makedirs(d, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    try:
        page.screenshot(path=os.path.join(d, stamp + '.png'), full_page=True)
        open(os.path.join(d, stamp + '.html'), 'w', encoding='utf-8').write(page.content()[:3_000_000])
    except Exception:
        pass
    _say('صفحه‌ی Studio با انتظار ربات جور نبود (%s). یک عکس در music/_debug ذخیره شد؛ همان را برای اصلاح بفرست.' % why)


def _pause(a=1.2, b=2.6):
    time.sleep(random.uniform(a, b))


CHAN_RX = re.compile(r'studio\.youtube\.com/channel/(UC[\w-]{10,})')
# 1.5.1: the channel is read from the page too (Studio does not always show /channel/UC… in the address bar)
CHAN_JS = r"""() => {
  try { const g = window.ytcfg; const c = g && (g.get ? g.get('CHANNEL_ID') : (g.data_ || {}).CHANNEL_ID); if (c && /^UC/.test(c)) return c; } catch (e) {}
  const a = document.querySelector('a[href*="/channel/UC"]');
  if (a) { const m = a.href.match(/\/channel\/(UC[\w-]+)/); if (m) return m[1]; }
  return '';
}"""


def _channel_of(pg, dom=False):
    """the Studio channel id this tab is signed in to ('' = not signed in / not Studio)"""
    u = pg.url or ''
    if 'accounts.google' in u:
        return ''
    m = CHAN_RX.search(u)
    if m:
        return m.group(1)
    if dom and 'studio.youtube.com' in u:
        try:
            c = pg.evaluate(CHAN_JS) or ''
        except Exception:
            c = ''
        return c if re.match(r'UC[\w-]{10,}$', c) else ''
    return ''


def _tabs(page):
    pages = []
    try:
        for ctx in page.context.browser.contexts:
            pages += list(ctx.pages)
    except Exception:
        pass
    if page in pages:
        pages.remove(page)
    return [page] + pages


def _find_studio(page, dom=False):
    """1.5.1: every tab of the robot's Chrome (you may sign in / open the dashboard in another tab) -> (tab, channel id)"""
    for pg in _tabs(page):
        try:
            c = _channel_of(pg, dom)
        except Exception:
            c = ''
        if c:
            return pg, c
    return None, ''


def _logged_in(page):
    return bool(_find_studio(page)[1])


def _why_not(page):
    """what the robot sees when it still cannot find the dashboard (told to you instead of doing nothing)"""
    urls = []
    for pg in _tabs(page):
        try:
            urls.append(pg.url or '')
        except Exception:
            pass
    if any('accounts.google' in u for u in urls):
        return 'ربات هنوز صفحه‌ی ورود گوگل را می‌بیند؛ ورود را در پنجره‌ی Chrome ربات تمام کن و بعد «ادامه» را بزن.'
    st = [u for u in urls if 'studio.youtube.com' in u]
    if st:
        try:
            txt = page.inner_text('body', timeout=3000)[:4000]
        except Exception:
            txt = ''
        if re.search(r'choose a channel|select a channel|switch account|انتخاب کانال|create (a )?channel|ساخت کانال', txt, re.I):
            return 'Studio از تو می‌خواهد کانال را انتخاب (یا بسازی)؛ کانالت را انتخاب کن تا داشبورد بیاید، بعد «ادامه» را بزن.'
        return 'ربات Studio را باز دید ولی شناسه‌ی کانال را پیدا نکرد (%s). یک عکس در music/_debug گذاشتم؛ اگر داشبورد را می‌بینی همان عکس را بفرست.' % st[0][:80]
    return ('ربات در پنجره‌ی Chrome خودش Studio را نمی‌بیند (تب‌ها: %s). ورود باید در همان پنجره‌ای باشد که ربات باز کرده (پروفایل جدا)، '
            'نه Chrome همیشگی‌ات.' % ('، '.join(u[:50] for u in urls[:4]) or 'هیچ'))


def _snap(page, tag):
    d = os.path.join(X['M'].lib_dir(), '_debug')
    try:
        os.makedirs(d, exist_ok=True)
        page.screenshot(path=os.path.join(d, time.strftime('%Y%m%d-%H%M%S_') + tag + '.png'))
    except Exception:
        pass


LIB_PATHS = ('creator_music', 'music')          # 1.5.2: the Audio Library moved to /creator_music (2026); /music shows the dashboard


def _on_library(page):
    """the Audio Library page itself (not the dashboard): its tabs or its track rows are there"""
    try:
        if page.get_by_text(re.compile(r'^\s*Sound effects\s*$', re.I)).count() and page.get_by_text(re.compile(r'^\s*Your library\s*$', re.I)).count():
            return True
    except Exception:
        pass
    return bool(_rows(page))


def _wait_rows(page, secs=15):
    t0 = time.time()
    while time.time() - t0 < secs:
        if _rows(page):
            return True
        time.sleep(0.8)
    return False


def _click_text(page, rx, roles=('tab', 'link', 'button')):
    for role in roles:
        try:
            b = page.get_by_role(role, name=rx)
            if b.count():
                b.first.click()
                return True
        except Exception:
            pass
    try:
        b = page.get_by_text(rx)
        if b.count():
            b.first.click()
            return True
    except Exception:
        pass
    return False


def _open_music_tab(page):
    """«Discover» shows only 5 tracks: the «Music» tab (or Explore › «View all») has the whole list"""
    _click_text(page, re.compile(r'^\s*Got it\s*$', re.I), ('button',))
    before = [(r['title'], r['artist']) for r in _rows(page)]
    if _click_text(page, re.compile(r'^\s*Music\s*$', re.I)):
        _pause(2, 3)
        t0 = time.time()                                # the Discover rows stay until the list arrives: wait for a DIFFERENT list
        while time.time() - t0 < 12:
            now = [(r['title'], r['artist']) for r in _rows(page)]
            if now and (now != before or not before):
                return True
            time.sleep(0.8)
        if before:
            return True
    if _click_text(page, re.compile(r'^\s*Discover\s*$', re.I)):
        _pause(1.5, 2.5)
    if _click_text(page, re.compile(r'^\s*View all\s*$', re.I), ('button', 'link')):
        _pause(2, 3)
    return _wait_rows(page, 10)


def _goto_library(page, chan=''):
    m = re.search(r'(studio\.youtube\.com/channel/UC[\w-]+)', page.url or '')
    if chan:
        target = 'studio.youtube.com/channel/' + chan
    elif m:
        target = m.group(1)
    else:
        return False
    for sub in LIB_PATHS:
        try:
            page.goto('https://%s/%s' % (target, sub), wait_until='domcontentloaded', timeout=60000)
        except Exception:
            continue
        _pause(2.5, 4)
        if ('/' + sub) in (page.url or '') and _on_library(page):
            break
    if not _on_library(page):                       # still the dashboard: click «Audio library» in the left menu, like a person
        try:
            if page.locator('a[href*="creator_music"]').count():
                page.locator('a[href*="creator_music"]').first.click()
            else:
                _click_text(page, re.compile(r'^\s*Audio library\s*$', re.I), ('link', 'button', 'tab'))
        except Exception:
            pass
        _pause(2.5, 4)
    try:                                                # some channels land on «Creator Music» first
        b = page.get_by_text(re.compile(r'(Go back to|Back to) Audio Library', re.I))
        if b.count():
            b.first.click()
            _pause(2, 3)
    except Exception:
        pass
    if not _on_library(page):
        return False
    _open_music_tab(page)
    return True


def _rows(page):
    try:
        return [parse_row(r) | {'i': r['i']} for r in page.evaluate(ROWS_JS)]
    except Exception:
        return []


LIBBOX_JS = r"""() => { const ok = e => !e.closest('ytcp-header, header, #masthead, ytcp-omnisearch') && e.offsetParent !== null;
  const b = [...document.querySelectorAll('input')].find(e => ok(e) && /search|filter/i.test((e.placeholder || '') + ' ' + (e.getAttribute('aria-label') || '')));
  document.querySelectorAll('[data-tri-box]').forEach(x => x.removeAttribute('data-tri-box'));
  if (b) { b.setAttribute('data-tri-box', '1'); return true; }
  return false; }"""


def _search(page, text):
    try:
        found = page.evaluate(LIBBOX_JS)
    except Exception:
        found = False
    if not found:
        return False
    box = page.locator('[data-tri-box="1"]').first
    if not box.count():
        return False
    box.click()
    box.fill('')
    box.type(text, delay=35)
    box.press('Enter')
    _pause(2, 3.2)
    return True


def _next_page(page):
    for sel in ('[aria-label*="Next page" i]', '#navigate-after', 'button[aria-label*="next" i]'):
        b = page.locator(sel).first
        try:
            if b.count() and b.is_enabled() and b.is_visible():
                b.click()
                _pause(1.8, 3)
                return True
        except Exception:
            continue
    return _scroll_more(page)


SCROLL_JS = r"""() => { const r = [...document.querySelectorAll('[data-tri-row]')].pop();
  if (r) r.scrollIntoView({block: 'end'});
  for (const e of document.querySelectorAll('div,main,section,ytcp-app,ytmus-app')) {
    if (e.scrollHeight > e.clientHeight + 40 && /(auto|scroll)/.test(getComputedStyle(e).overflowY)) e.scrollTop = e.scrollHeight; }
  window.scrollTo(0, document.body.scrollHeight); return true; }"""


def _scroll_more(page):
    """1.5.2: the 2026 list has no pages - it grows when you scroll to its end"""
    before = [(r['title'], r['artist']) for r in _rows(page)]
    if not before:
        return False
    for _ in range(3):
        try:
            page.evaluate(SCROLL_JS)
            page.mouse.wheel(0, 2400)
        except Exception:
            return False
        _pause(0.8, 1.6)
        t0 = time.time()
        while time.time() - t0 < 4:                     # the next rows arrive from the network: watch for them
            now = [(r['title'], r['artist']) for r in _rows(page)]
            if len(now) > len(before) or (now and now[-1] != before[-1]):
                return True
            time.sleep(0.4)
    return False


def _wait_login(page, say_need):
    """-> the channel id once signed in ('' = not). Looks at every tab; «ادامه» reloads Studio and says what it sees"""
    _, c = _find_studio(page, dom=True)
    if c:
        return c
    _say(say_need, 'need_login')
    CONT.clear()
    t0 = time.time()
    while time.time() - t0 < 1800 and not STOP.is_set():
        pressed = CONT.wait(2)
        _, c = _find_studio(page, dom=pressed)
        if c:
            return c
        if not pressed:
            continue
        CONT.clear()
        _say('دارم Studio را دوباره نگاه می‌کنم…', 'need_login')
        try:
            page.bring_to_front()
            page.goto(STUDIO, wait_until='domcontentloaded', timeout=60000)
        except Exception:
            pass
        for _ in range(10):                              # Studio redirects to /channel/UC… after a moment
            time.sleep(1.2)
            _, c = _find_studio(page, dom=True)
            if c:
                return c
        _snap(page, 'login')
        _say(_why_not(page), 'need_login')
    return _find_studio(page, dom=True)[1]


def _download_row(page, row, dest_dir):
    """hover the row, click its «Download», accept the licence prompt -> saved file path (+ proof png)"""
    el = page.locator('[data-tri-row="%d"]' % row['i']).first
    el.scroll_into_view_if_needed()
    el.hover()
    _pause(0.6, 1.2)
    btn = el.locator('[aria-label*="Download" i], a[download], button:has-text("Download")').first
    if not btn.count():
        btn = el.get_by_text(re.compile(r'^\s*Download\s*$', re.I)).first
    if not btn.count():
        return None, 'nobutton'
    os.makedirs(dest_dir, exist_ok=True)
    proof = os.path.join(os.path.dirname(dest_dir), '_proof', re.sub(r'[^\w\-]+', '_', '%s_%s' % (row['title'], row['artist']))[:80] + '.png')
    try:
        el.screenshot(path=proof)
    except Exception:
        proof = ''
    t0 = time.time()
    try:
        with page.expect_download(timeout=90000) as di:
            btn.click()
            _pause(0.8, 1.5)
            for txt in (r'^\s*Download\s*$', r'^\s*(I agree|Agree|Got it|OK|Continue)\s*$'):
                d = page.locator('tp-yt-paper-dialog, [role="dialog"]').get_by_role('button', name=re.compile(txt, re.I))
                if d.count():
                    d.first.click()
                    break
        dl = di.value
    except Exception as e:
        got = _from_downloads_folder(row, t0, dest_dir)  # 1.5.6: Chrome saved it itself (Downloads) instead of handing it over
        return (got, proof) if got else (None, 'download: %s' % str(e)[:120])
    name = dl.suggested_filename or '%s - %s.mp3' % (row['title'], row['artist'])
    name = re.sub(r'[\\/:*?"<>|]+', '_', name)
    fp = os.path.join(dest_dir, name)
    try:
        dl.save_as(fp)
    except Exception as e:
        got = _from_downloads_folder(row, t0, dest_dir)
        return (got, proof) if got else (None, 'save: %s' % str(e)[:120])
    fp = fix_audio_name(fp, row)
    if not fp:
        return None, 'empty file'
    return fp, proof


AUDIO_MAGIC = ((b'ID3', '.mp3'), (b'\xff\xfb', '.mp3'), (b'\xff\xf3', '.mp3'), (b'\xff\xf2', '.mp3'), (b'RIFF', '.wav'), (b'fLaC', '.flac'),
               (b'OggS', '.ogg'))


def sniff_ext(fp):
    try:
        with open(fp, 'rb') as f:
            h = f.read(12)
    except OSError:
        return ''
    for m, e in AUDIO_MAGIC:
        if h.startswith(m):
            return e
    if h[4:8] == b'ftyp':
        return '.m4a'
    if h.startswith(b'PK'):
        return '.zip'
    return ''


def fix_audio_name(fp, row=None):
    """1.5.6: a download saved without an audio extension (GUID name, «.crdownload», a zip) never reached the library: the scan only
    looks for .mp3/.wav/... -> give it the right extension (or unpack the zip). None = empty / not audio."""
    import zipfile
    try:
        with open(fp, 'rb') as f:
            head = f.read(256).lstrip().lower()
        if os.path.getsize(fp) < 1000 or head.startswith((b'<!doctype', b'<html', b'{"error')):   # empty / an error page saved as a file
            os.remove(fp)
            return None
    except OSError:
        return None
    ext = os.path.splitext(fp)[1].lower()
    real = sniff_ext(fp)
    if real == '.zip':
        out = None
        try:
            with zipfile.ZipFile(fp) as z:
                for n in z.namelist():
                    if os.path.splitext(n)[1].lower() in ('.mp3', '.wav', '.m4a', '.flac', '.ogg'):
                        dst = os.path.join(os.path.dirname(fp), re.sub(r'[\\/:*?"<>|]+', '_', os.path.basename(n)))
                        with z.open(n) as a, open(dst, 'wb') as b:
                            b.write(a.read())
                        out = out or dst
            os.remove(fp)
        except Exception:
            return None
        return out
    if ext in ('.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.opus') and (not real or real == ext):
        return fp
    if not real:
        real = '.mp3'                                      # Studio only gives MP3s
    base = os.path.splitext(fp)[0] if ext in ('', '.crdownload', '.tmp', '.part', '.download', '.bin') or len(ext) > 6 else fp
    if os.path.splitext(base)[1].lower() in ('.mp3', '.wav', '.m4a', '.flac', '.ogg'):
        base = os.path.splitext(base)[0]                    # «x.mp3.crdownload» -> «x»
    if row and (row.get('title') or '').strip():
        base = os.path.join(os.path.dirname(fp), re.sub(r'[\\/:*?"<>|]+', '_', '%s - %s' % (row['title'], row.get('artist') or '')).strip(' -_'))
    dst = base + real
    k = 1
    while os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(fp):
        k += 1
        dst = '%s (%d)%s' % (base, k, real)
    try:
        os.replace(fp, dst)
    except OSError:
        import shutil
        shutil.copyfile(fp, dst); os.remove(fp)
    return dst


def downloads_dir():
    return os.environ.get('TRILOMO_DOWNLOADS') or os.path.join(os.path.expanduser('~'), 'Downloads')


def _from_downloads_folder(row, since, dest_dir, wait=20):
    """the newest audio file Chrome put in your Downloads folder after the click (name like the track) -> moved into the library"""
    import shutil
    d = downloads_dir()
    want = _nm(row.get('title'))[:12]
    t_end = time.time() + wait
    while time.time() < t_end:
        try:
            fs = [os.path.join(d, f) for f in os.listdir(d)]
        except OSError:
            return None
        fs = [f for f in fs if os.path.isfile(f) and os.path.getmtime(f) >= since - 2 and not f.endswith(('.crdownload', '.tmp', '.part'))
              and (sniff_ext(f) in ('.mp3', '.wav', '.m4a', '.zip'))]
        fs.sort(key=lambda f: (want not in _nm(os.path.basename(f)), -os.path.getmtime(f)))
        if fs:
            os.makedirs(dest_dir, exist_ok=True)
            dst = os.path.join(dest_dir, os.path.basename(fs[0]))
            try:
                shutil.move(fs[0], dst)
            except OSError:
                return None
            return fix_audio_name(dst, row)
        time.sleep(1)
    return None


def _attribution(page, row):
    """Creative Commons row: open its licence pop-up and copy the text"""
    el = page.locator('[data-tri-row="%d"]' % row['i']).first
    ic = el.locator('[aria-label*="Creative" i],[title*="Creative" i],a[href*="creativecommons"]').first
    if not ic.count():
        return ''
    try:
        ic.click()
        _pause(0.8, 1.4)
        dlg = page.locator('tp-yt-paper-dialog, [role="dialog"]').last
        txt = dlg.inner_text(timeout=5000) if dlg.count() else ''
        page.keyboard.press('Escape')
        lines = [l.strip() for l in txt.split('\n') if l.strip() and not re.match(r'^(copy|close|ok)$', l.strip(), re.I)]
        keep = [l for l in lines if re.search(r'by |creativecommons|licen[sc]e|artist|music', l, re.I)]
        return '\n'.join(keep or lines)[:600]
    except Exception:
        return ''


# ---------------------------------------------------------------- jobs
def start(kind='shop', wants=None, pages=12, mx=None):
    with LOCK:
        if ST['status'] in ('running', 'need_login'):
            return {'ok': False, 'err': 'BUSY'}
        ST.update({'status': 'running', 'msg': 'شروع…', 'done': [], 'pct': 0, 'log': []})
    STOP.clear()
    th = threading.Thread(target=_main, args=(kind, wants or [], pages, int(mx or C('music_bot_max', 10))), daemon=True)
    th.start()
    return {'ok': True}


def cont():
    CONT.set()
    return {'ok': True}


def stop():
    STOP.set()
    CONT.set()
    return {'ok': True}


def _main(kind, wants, pages, mx):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _say('Playwright نصب نیست (سلامت سیستم › نصب پیش‌نیازها).', 'error')
        return
    r = open_chrome()
    if not r.get('ok'):
        _say({'CHROME_NOT_FOUND': 'Chrome پیدا نشد. Google Chrome را نصب کن.', 'CHROME_NO_DEBUG_PORT': 'Chrome ربات موسیقی باز شد ولی جواب نداد؛ پنجره‌اش را ببند و دوباره بزن.'}
             .get(r.get('err'), str(r)), 'error')
        return
    try:
        with sync_playwright() as pw:
            br = pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % port())
            try:
                _run_studio(br, kind, wants, mx, pages)
            finally:
                chrome_downloads_normal(br)                             # 1.3.16: Chrome's own downloads keep their names again
        if ST['status'] == 'running':
            _say(ST['msg'] if ST['done'] else 'تمام شد.', 'done', 100)
    except Exception as e:
        _say('خطای ربات موسیقی: %s' % str(e)[:200], 'error')
    finally:
        _index_new()


def _index_new():
    """1.5.6: whatever was downloaded goes into the library, even when the run stopped half-way (before: an error = no scan)"""
    try:
        dest = os.path.join(X['M'].lib_dir(), 'audiolibrary')
        for f in os.listdir(dest):
            p = os.path.join(dest, f)
            if os.path.isfile(p) and not f.endswith('.json') and os.path.splitext(f)[1].lower() not in ('.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.opus'):
                fix_audio_name(p)
        n0 = ST.get('done') and len(ST['done'])
        r = X['M'].scan()
        if n0:
            _say('%s · %d آهنگ در کتابخانه (پوشه‌ی %s)' % (ST['msg'], r.get('tracks', 0), dest), ST['status'] if ST['status'] != 'running' else 'done')
    except Exception as e:
        _say('اضافه کردن به کتابخانه: %s' % str(e)[:160])


def _run_studio(br, kind, wants, mx, pages):
    """the robot's work in YouTube Studio (1.3.16: split out so Chrome's download handling is always given back)"""
    ctx = br.contexts[0] if br.contexts else br.new_context()
    page = ctx.new_page()
    page.goto(STUDIO, wait_until='domcontentloaded', timeout=60000)
    _pause(2, 3)
    chan = _wait_login(page, 'در پنجره‌ی Chrome ربات موسیقی با حساب گوگلِ کانالت وارد YouTube Studio شو؛ وقتی داشبورد Studio را دیدی «ادامه» را بزن.')
    if not chan:
        _say('ورود انجام نشد؛ ربات متوقف شد.', 'idle')
        return
    _say('ورود دیده شد (کانال %s…)؛ رفتن به Audio Library.' % chan[:8], 'running')
    if not _goto_library(page, chan):
        _debug(page, 'audio library not found')
        _say('ربات صفحه‌ی Audio Library را باز نتوانست (آدرس %s). یک عکس در music/_debug گذاشتم؛ همان را بفرست.' % (page.url or '')[:90], 'error')
        return
    if kind == 'list':                                  # 1.5.6: tracks of a ready-made collection, by name
        _say('Audio Library باز شد؛ جستجوی %d آهنگ مجموعه…' % len(wants), 'running')
        _get_tracks(page, wants)
        try:
            page.close()
        except Exception:
            pass
        return
    _say('Audio Library باز شد؛ خواندن فهرست آهنگ‌ها…', 'running')
    if kind in ('catalog', 'shop'):
        cat = load_catalog()
        if kind == 'catalog' or cat.get('v', 1) < CAT_V or len(cat.get('tracks') or []) < 60 or time.time() - cat.get('at', 0) > 14 * 86400:
            cat = _catalog(page, pages)
        if not cat.get('tracks'):
            _debug(page, 'no rows')
            _say('Audio Library باز شد ولی ربات ردیف آهنگ‌ها را نخواند. یک عکس در music/_debug گذاشتم؛ همان را بفرست تا درستش کنم.', 'error')
            return
        if kind == 'shop' and not STOP.is_set():
            _shop(page, cat, wants, mx)
    try:
        page.close()
    except Exception:
        pass


def chrome_downloads_normal(br):
    """1.3.16: Playwright's connect_over_cdp makes Chrome save every download as a GUID file without extension in a temp
    folder. The music robot needs that while it runs (expect_download); afterwards Chrome gets its normal handling back so
    files the user downloads by hand keep their names and «Show in folder» works."""
    try:
        s = br.new_browser_cdp_session()
        s.send('Browser.setDownloadBehavior', {'behavior': 'default'})
        s.detach()
        return True
    except Exception:
        return False


def _catalog(page, pages):
    _say('خواندن فهرست Audio Library…', pct=5)
    seen, out = set(), []
    still = 0
    for pg in range(max(1, pages) * 5):                 # 1.5.2: a «page» is one scroll of the growing list now
        if STOP.is_set() or still >= 3:
            break
        rows = _rows(page)
        if not rows and pg == 0:
            break
        n0 = len(out)
        for r in rows:
            if not r['title'] or not r['dur']:
                continue
            k = (r['title'].lower(), r['artist'].lower())
            if k in seen:
                continue
            seen.add(k)
            out.append({k2: r.get(k2) for k2 in ('title', 'artist', 'genre', 'moods', 'dur', 'license', 'bpm', 'tags') if r.get(k2) is not None})
        still = still + 1 if len(out) == n0 else 0
        _say('فهرست: %d آهنگ' % len(out), pct=5 + min(40, int(40 * (pg + 1) / max(1, pages * 5))))
        if not _next_page(page):
            break
    cat = load_catalog()
    old = {(t['title'].lower(), t['artist'].lower()): t for t in cat.get('tracks') or []}
    if out:                                             # 1.5.2: tracks of the old reader (no moods) are dropped once
        old = {k: t for k, t in old.items() if cat.get('v', 1) >= CAT_V or t.get('moods') or t.get('genre')}
        for t in out:
            old[(t['title'].lower(), t['artist'].lower())] = t
    cat = {'v': CAT_V if out else cat.get('v', 1), 'tracks': list(old.values()), 'at': time.time() if out else cat.get('at', 0)}
    save_catalog(cat)
    return cat


def pick_from_catalog(cat, wants, have, bench_artists, mx):
    """catalogue tracks for each wanted part: mood + genre + length, benchmark artists first, no duplicates, no vocals-looking titles"""
    picks = []
    for w in wants:
        cand = []
        for t in cat.get('tracks') or []:
            k = (t['title'].lower(), t['artist'].lower())
            if k in have or any(k == (p['title'].lower(), p['artist'].lower()) for p in picks):
                continue
            sc = 0.0
            if w.get('mood') in (t.get('moods') or []):
                sc += 2
            if w.get('genre', '').lower() == (t.get('genre') or ''):
                sc += 1
            if (t.get('dur') or 0) >= (w.get('min_dur') or 0) + 2:
                sc += 0.8
            a = t['artist'].lower()
            sc += min(0.6, 0.15 * sum(n for b, n in bench_artists.items() if b and (b == a or b in a)))
            if t.get('license') == 'yal':
                sc += 0.3                                   # no credit line needed
            if sc >= 2:
                cand.append((sc + random.random() * 0.3, t))
        if not cand:                                    # 1.5.2: nothing with that mood -> same genre / a related mood, long enough
            rel = {'dark': ('dramatic', 'sad'), 'dramatic': ('dark', 'inspirational'), 'calm': ('romantic', 'sad', 'inspirational'),
                   'inspirational': ('bright', 'happy', 'dramatic'), 'funky': ('happy', 'bright'), 'sad': ('calm', 'dark', 'romantic'),
                   'happy': ('bright', 'funky'), 'bright': ('happy', 'inspirational'), 'romantic': ('calm', 'sad'), 'angry': ('dark', 'dramatic')}
            for t in cat.get('tracks') or []:
                k = (t['title'].lower(), t['artist'].lower())
                if k in have or any(k == (p['title'].lower(), p['artist'].lower()) for p in picks):
                    continue
                mo = t.get('moods') or []
                sc = (1.2 if set(mo) & set(rel.get(w.get('mood'), ())) else 0) + (1 if w.get('genre', '').lower() == (t.get('genre') or '') else 0)
                if sc >= 1 and (t.get('dur') or 0) >= (w.get('min_dur') or 0):
                    cand.append((sc + random.random() * 0.3, t))
        if not cand:                                    # 1.5.6: the 2026 page sometimes gives no mood / genre at all -> any long track
            for t in cat.get('tracks') or []:
                k = (t['title'].lower(), t['artist'].lower())
                if k in have or any(k == (p['title'].lower(), p['artist'].lower()) for p in picks):
                    continue
                if (t.get('dur') or 0) >= max(30, (w.get('min_dur') or 0)):
                    a = t['artist'].lower()
                    sc = 0.5 * min(3, sum(n for b, n in bench_artists.items() if b and (b == a or b in a))) + (0.4 if t.get('license') == 'yal' else 0)
                    cand.append((sc + random.random(), t))
        cand.sort(key=lambda x: -x[0])
        picks += [t for _, t in cand[:max(1, w.get('n', 2))]]
        if len(picks) >= mx:
            break
    return picks[:mx]


def _nm(s):
    s = re.sub(r'\((feat|ft|with)[^)]*\)|\[[^\]]*\]', ' ', str(s or '').lower().replace('&', ' and '))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w]+', ' ', s)).strip()


def same_track(row, t):
    """1.5.6: «Is This Really Happening?» == «Is this really happening», «Alan Walker & X» ⊇ «Alan Walker»; artist optional"""
    a, b = _nm(row.get('title')), _nm(t.get('title'))
    if not a or not b:
        return False
    if a != b and not (min(len(a), len(b)) >= 6 and (a.startswith(b) or b.startswith(a)) and abs(len(a) - len(b)) <= 12):
        return False
    ta, ra = _nm(t.get('artist')), _nm(row.get('artist'))
    return not ta or not ra or ta in ra or ra in ta


def _match(page, t):
    return [r for r in _rows(page) if same_track(r, t)]


def _find_row(page, t, scrolls=40):
    """1.5.2: the track's row: already on screen -> the library's own search box -> scrolling the list (the 2026 page may
    have no search box)"""
    rows = _match(page, t)
    if rows:
        return rows
    if _search(page, t['title']):
        rows = _match(page, t)
        if rows:
            return rows
    for _ in range(scrolls):
        if STOP.is_set() or not _scroll_more(page):
            break
        rows = _match(page, t)
        if rows:
            return rows
    try:                                                # from the top once more
        page.reload(wait_until='domcontentloaded', timeout=60000)
        _pause(2, 3)
        _open_music_tab(page)
    except Exception:
        return []
    for _ in range(scrolls):
        rows = _match(page, t)
        if rows or STOP.is_set() or not _scroll_more(page):
            break
    return rows


def _shop(page, cat, wants, mx):
    M = X['M']
    ts, _ = M.tracks(False)
    have = {((t.get('title') or '').lower(), (t.get('artist') or '').lower()) for t in ts}
    b = M.benchmark()
    if not wants:                                       # fill the library: the moods storytelling channels use most
        wants = [{'mood': m, 'genre': g, 'min_dur': 60, 'n': 2} for m, g in (('dark', 'cinematic'), ('dramatic', 'cinematic'), ('calm', 'ambient'),
                                                                               ('inspirational', 'cinematic'), ('funky', 'jazz & blues'), ('sad', 'cinematic'))]
    picks = pick_from_catalog(cat, wants, have, b['artists'], mx)
    if not picks:
        _say('در فهرست Audio Library (%d آهنگ) آهنگ تازه‌ای با این حال‌وهوا نبود؛ همه را قبلاً داری یا حال‌وهوای دیگری بخواه.' % len(cat.get('tracks') or []), 'done')
        return
    _get_tracks(page, picks)


def _get_tracks(page, picks):
    M = X['M']
    dest = os.path.join(M.lib_dir(), 'audiolibrary')
    got, miss = 0, []
    for i, t in enumerate(picks):
        if STOP.is_set():
            break
        _say('دانلود «%s» — %s (%d از %d)' % (t['title'], t['artist'], i + 1, len(picks)), pct=50 + int(45 * i / len(picks)))
        rows = _find_row(page, t)
        if not rows:
            _say('«%s» در نتیجه‌ی جستجو پیدا نشد؛ رد شد.' % t['title'])
            miss.append(t['title'])
            continue
        row = rows[0]
        fp, proof = _download_row(page, row, dest)
        if not fp:
            if proof == 'nobutton':
                _debug(page, 'no download button')
                break
            _say('دانلود نشد: %s' % proof)
            continue
        meta = {'title': row['title'], 'artist': row['artist'], 'genre': row['genre'] or t.get('genre'), 'moods': row['moods'] or t.get('moods'),
                'license': row['license'], 'studio_dur': row['dur'], 'downloaded': time.strftime('%Y-%m-%d %H:%M'), 'proof': proof,
                'source': 'YouTube Studio Audio Library', 'row': row['raw']}
        if t.get('col'):
            meta['collection'] = t['col']
        if row['license'] != 'yal':
            meta['attribution'] = _attribution(page, row)
        json.dump(meta, open(fp + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        with LOCK:
            ST['done'].append({'title': row['title'], 'artist': row['artist'], 'file': os.path.basename(fp)})
        got += 1
        _pause(2.5, 5)
    _say('%d آهنگ از Audio Library دانلود شد%s.' % (got, (' · پیدا نشد: ' + '، '.join(miss[:6])) if miss else ''), 'done', 100)
