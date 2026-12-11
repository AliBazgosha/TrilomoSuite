"""Trilomo 1.5.6 - ready-made music collections (music_collections.json, shipped with the app).

Two lists of 200 real tracks each, so you don't have to search every time:
  yt_famous      the background tracks heard all over YouTube (Kevin MacLeod, Bensound, NCS, vlog / cinematic favourites);
                 free for YouTube with a credit line (kept per track -> the release pack writes it into the description)
  no_copyright   no claim, no credit: StreamBeats by Harris Heller + YouTube Audio Library «attribution not required» tracks

Download: tick tracks (or «the next 20») -> a background job. Normal tracks: yt-dlp searches YouTube for «artist - title», picks
the right video (title / artist / official channel / a normal song length; no «1 hour», remix, slowed, nightcore…), saves an MP3
in music/collections/<collection>/ with <file>.json (licence, credit, source video). Audio Library tracks go to the Audio Library
robot (Studio's own Download button - the only way its licence allows). Then the library scan analyses them like any other track.
"""
import os, re, sys, json, time, glob, threading

X = {}
HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}
JOB = {'running': False, 'msg': '', 'pct': 0, 'done': [], 'fail': [], 'col': '', 'at': 0, 'stop': False}
LOCK = threading.Lock()
GOOD_CH = ('nocopyrightsounds', 'kevin macleod', 'kevinmacleod', 'incompetech', 'bensound', 'streambeats', 'harris heller',
           'audio library', 'vlog no copyright music', 'no copyright music', 'free music', 'youtube audio library', 'royalty free',
           'chillhop', 'lakey inspired', 'joakim karud', 'ikson', 'lukrembo', 'scott buckley', 'alex-productions', 'vexento',
           'broke for free', 'chris zabriskie', 'artlist')
BAD_RX = re.compile(r'\b(\d+\s*(hour|hr|hours)|slowed|sped\s*up|nightcore|8d|reverb|remix|cover|live|karaoke|lyrics? video|tutorial|'
                    r'piano version|loop(ed)?|extended|mashup|reaction|1h|10h|compilation|playlist|mix\b)', re.I)


def init(**kw):
    X.update(kw)


def C(k, d=None):
    try:
        v = (X['cfg']() or {}).get(k)
    except Exception:
        v = None
    return d if v is None else v


def log(*a):
    try:
        X['log']('musiccol', ' '.join(str(x) for x in a))
    except Exception:
        pass


def data():
    fp = os.path.join(HERE, 'music_collections.json')
    try:
        mt = os.path.getmtime(fp)
    except OSError:
        return {'v': 0, 'collections': []}
    if _CACHE.get('mt') != mt:
        _CACHE['d'] = json.load(open(fp, encoding='utf-8'))
        _CACHE['mt'] = mt
    return _CACHE['d']


def col(cid):
    return next((c for c in data().get('collections') or [] if c['id'] == cid), None)


def _nm(s):
    s = re.sub(r'\((feat|ft|with)[^)]*\)|\[[^\]]*\]', ' ', str(s or '').lower().replace('&', ' and '))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w]+', ' ', s)).strip()


def have_keys():
    """(title, artist) of every track already in the library (normalised) + the collection ids already fetched"""
    M = X['M']
    ts, _ = M.tracks(False)
    keys, ids = set(), set()
    for t in ts:
        keys.add((_nm(t.get('title')), _nm(t.get('artist'))))
        keys.add((_nm(t.get('title')), ''))
        if t.get('col_id'):
            ids.add(t['col_id'])
    for f in glob.glob(os.path.join(M.lib_dir(), 'collections', '*', '*.json')):
        try:
            j = json.load(open(f, encoding='utf-8'))
            if j.get('col_id'):
                ids.add(j['col_id'])
        except Exception:
            pass
    return keys, ids


def in_library(it, keys, ids):
    if it['id'] in ids:
        return True
    t, a = _nm(it['title']), _nm(it['artist'])
    return (t, a) in keys or (it.get('src') == 'yal' and (t, '') in keys)


def status():
    keys, ids = have_keys()
    out = []
    for c in data().get('collections') or []:
        items = []
        for it in c['items']:
            items.append({**{k: it.get(k) for k in ('id', 'title', 'artist', 'mood', 'genre', 'lic', 'src')}, 'have': in_library(it, keys, ids),
                          'credit': bool(it.get('credit'))})
        out.append({'id': c['id'], 'name_fa': c['name_fa'], 'desc_fa': c['desc_fa'], 'items': items,
                    'have': sum(1 for i in items if i['have']), 'n': len(items)})
    with LOCK:
        j = dict(JOB, done=list(JOB['done'])[-40:], fail=list(JOB['fail'])[-40:])
    return {'ok': True, 'collections': out, 'job': j}


# ---------------------------------------------------------------- picking the right YouTube video
def score_result(it, e):
    """one search result -> score (None = never this one). e: {'title', 'channel'/'uploader', 'duration'}"""
    title = str(e.get('title') or '')
    ch = _nm(e.get('channel') or e.get('uploader') or '')
    dur = e.get('duration') or 0
    nt, na, ntt = _nm(it['title']), _nm(it['artist']), _nm(title)
    if not nt or not ntt:
        return None
    if dur and (dur < 40 or dur > 900):
        return None                                        # a short / a 1-hour loop is never the track
    if BAD_RX.search(title) and not BAD_RX.search(it['title']):
        return None
    words = [w for w in nt.split() if len(w) > 1] or nt.split()
    hit = sum(1 for w in words if re.search(r'\b%s\b' % re.escape(w), ntt)) / max(1, len(words))
    if hit < 0.75:
        return None
    s = 3.0 * hit
    if nt in ntt:
        s += 1.5
    art = [w for w in na.replace(' by ', ' ').split() if len(w) > 2 and w not in ('the', 'and', 'feat')]
    if art and (any(re.search(r'\b%s\b' % re.escape(w), ntt) for w in art) or any(w in ch for w in art)):
        s += 2.0
    if any(g in ch for g in GOOD_CH):
        s += 1.5
    if 'official' in ntt or 'audio' in ntt or 'no copyright' in ntt or 'ncs' in ntt.split():
        s += 0.4
    if dur and 90 <= dur <= 330:
        s += 0.4
    return round(s, 2)


def pick_result(it, entries):
    best = None
    for e in entries or []:
        sc = score_result(it, e)
        if sc is not None and (best is None or sc > best[0]):
            best = (sc, e)
    return best[1] if best and best[0] >= 4.0 else None


def _yt():
    core = os.path.join(HERE, 'core')
    if core not in sys.path:
        sys.path.append(core)
    import ytdl
    return ytdl


def _ycfg():
    px = ''
    try:
        px = X['M'].X['proxy']() or ''
    except Exception:
        pass
    return {'proxy': px or C('proxy') or '', 'ytdlp_mode': C('ytdlp_mode') or 'auto'}


def search(it, n=8):
    YT = _yt()
    q = it.get('q') or '%s - %s' % (it['artist'], it['title'])
    code, out, err, _ = YT.run(_ycfg(), ['--flat-playlist', '-J', '--no-warnings', 'ytsearch%d:%s' % (n, q)], timeout=120,
                               nowin=0x08000000 if os.name == 'nt' else 0)
    if code != 0:
        raise RuntimeError(_why(err))
    try:
        return (json.loads(out) or {}).get('entries') or []
    except Exception:
        raise RuntimeError('SEARCH_BAD_JSON')


def _why(err):
    e = str(err or '')
    if 'YT_LOGIN' in e or re.search(r'not a bot|Sign in to confirm', e, re.I):
        return 'YT_LOGIN'
    if 'not installed' in e:
        return 'NO_YTDLP'
    if re.search(r'getaddrinfo|timed out|Unable to download webpage|Connection', e, re.I):
        return 'NET'
    m = [ln for ln in e.splitlines() if 'ERROR' in ln]
    return (m[-1] if m else e.strip()[-160:])[:200] or 'FAILED'


WHY_FA = {'YT_LOGIN': 'یوتیوب گفت «ربات نیستی؟» — یک بار دکمه‌ی «🔑 ورود یوتیوب» بالای برنامه را بزن، بعد دوباره',
          'NO_YTDLP': 'yt-dlp نصب نیست (سلامت سیستم › نصب پیش‌نیازها)', 'NET': 'اینترنت / یوتیوب در دسترس نیست (فیلترشکن؟)',
          'NOT_FOUND': 'ویدیوی درستی برایش پیدا نشد', 'NO_FILE': 'فایل صوتی ساخته نشد (ffmpeg؟)'}


def safe_name(s):
    return re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|]+', '_', s)).strip(' ._')[:120]


def fetch_yt(it, dest):
    """search + download one track as MP3 -> path (raises RuntimeError(code))"""
    ents = search(it)
    e = pick_result(it, ents)
    if not e:
        q2 = dict(it, q='%s %s audio' % (it['title'], it['artist']))
        e = pick_result(it, search(q2))
    if not e:
        raise RuntimeError('NOT_FOUND')
    url = e.get('url') or e.get('webpage_url') or ('https://www.youtube.com/watch?v=' + str(e.get('id')))
    if not url.startswith('http'):
        url = 'https://www.youtube.com/watch?v=' + str(e.get('id'))
    tmp = os.path.join(dest, 'yt_tmp')
    os.makedirs(tmp, exist_ok=True)
    base = safe_name('%s - %s' % (it['title'], it['artist']))
    for f in glob.glob(os.path.join(tmp, base + '.*')):
        try:
            os.remove(f)
        except OSError:
            pass
    args = ['-f', 'bestaudio/best', '-x', '--audio-format', 'mp3', '--audio-quality', '0', '--no-playlist', '--no-warnings',
            '-o', os.path.join(tmp, base + '.%(ext)s'), url]
    try:
        ff = X['M'].ffmpeg()
        if ff:
            args = ['--ffmpeg-location', ff] + args
    except Exception:
        pass
    code, out, err, _ = _yt().run(_ycfg(), args, timeout=600, nowin=0x08000000 if os.name == 'nt' else 0)
    got = [f for f in glob.glob(os.path.join(tmp, base + '.*')) if f.lower().endswith(('.mp3', '.m4a', '.opus', '.ogg', '.wav'))]
    if code != 0 and not got:
        raise RuntimeError(_why(err))
    if not got:
        raise RuntimeError('NO_FILE')
    src = sorted(got, key=lambda f: not f.lower().endswith('.mp3'))[0]
    fp = os.path.join(dest, os.path.basename(src))
    os.replace(src, fp)
    meta = {'title': it['title'], 'artist': it['artist'], 'genre': it.get('genre') or '', 'moods': [it['mood']] if it.get('mood') else [],
            'license': {'cc-by': 'cc-by', 'credit': 'credit', 'free': 'free'}.get(it.get('lic'), it.get('lic') or ''),
            'attribution': it.get('credit') or '', 'source': 'YouTube · %s' % (e.get('channel') or e.get('uploader') or ''),
            'url': url, 'video_title': e.get('title'), 'collection': it.get('col'), 'col_id': it['id'],
            'downloaded': time.strftime('%Y-%m-%d %H:%M')}
    if not meta['attribution']:
        meta.pop('attribution')
    json.dump(meta, open(fp + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return fp


# ---------------------------------------------------------------- the job
def start(cid, ids=None, n=None):
    c = col(cid)
    if not c:
        return {'ok': False, 'err': 'NO_COLLECTION'}
    with LOCK:
        if JOB['running']:
            return {'ok': False, 'err': 'BUSY'}
        JOB.update({'running': True, 'msg': 'شروع…', 'pct': 0, 'done': [], 'fail': [], 'col': cid, 'at': time.time(), 'stop': False})
    keys, have = have_keys()
    want = [it for it in c['items'] if (not ids or it['id'] in set(ids)) and not in_library(it, keys, have)]
    if n:
        want = want[:max(1, min(200, int(n)))]
    threading.Thread(target=_run, args=(cid, want), daemon=True).start()
    return {'ok': True, 'n': len(want)}


def stop():
    JOB['stop'] = True
    return {'ok': True}


def _say(msg, pct=None):
    with LOCK:
        JOB['msg'] = msg
        if pct is not None:
            JOB['pct'] = pct
    log(msg)


def _run(cid, want):
    M = X['M']
    try:
        yt = [it for it in want if it.get('src') != 'yal']
        yal = [it for it in want if it.get('src') == 'yal']
        if not want:
            _say('همه‌ی آهنگ‌های انتخاب‌شده از قبل در کتابخانه هستند.', 100)
            return
        dest = os.path.join(M.lib_dir(), 'collections', cid)
        os.makedirs(dest, exist_ok=True)
        fails, why_stop = 0, ''
        for k, it in enumerate(yt):
            if JOB['stop']:
                _say('متوقف شد.')
                break
            _say('دانلود «%s» — %s (%d از %d)' % (it['title'], it['artist'], k + 1, len(yt)), int(90 * k / max(1, len(yt))))
            try:
                fp = fetch_yt(it, dest)
                with LOCK:
                    JOB['done'].append({'id': it['id'], 'title': it['title'], 'artist': it['artist'], 'file': os.path.basename(fp)})
                fails = 0
            except Exception as e:
                code = str(e)
                with LOCK:
                    JOB['fail'].append({'id': it['id'], 'title': it['title'], 'artist': it['artist'], 'why': WHY_FA.get(code, code)[:200]})
                fails += 1
                if code in ('YT_LOGIN', 'NO_YTDLP', 'NET') and fails >= 2:
                    why_stop = ' · دانلود متوقف شد: ' + WHY_FA[code]
                    break
        if JOB['done']:
            _say('افزودن %d آهنگ تازه به کتابخانه و تحلیلشان…' % len(JOB['done']), 92)
            M.scan(None)
        if yal and not JOB['stop']:
            try:
                MB = X['MB']
                r = MB.start('list', [{'title': it['title'], 'artist': it['artist'], 'genre': it.get('genre'), 'moods': [it['mood']],
                                       'col': cid} for it in yal])
                tail = (' · %d آهنگ Audio Library به ربات Audio Library سپرده شد (برگه‌ی ربات)' % len(yal)) if r.get('ok') else \
                       ' · ربات Audio Library مشغول است؛ آهنگ‌های Audio Library بعداً'
            except Exception as e:
                tail = ' · ربات Audio Library: %s' % str(e)[:80]
        else:
            tail = ''
        f = JOB['fail']
        _say('%s %d آهنگ دانلود شد و به کتابخانه رفت%s%s%s' % ('⚠️' if why_stop else '✓', len(JOB['done']), (' · %d نشد' % len(f)) if f else '',
                                                             why_stop, tail), 100)
    except Exception as e:
        _say('خطا: %s' % str(e)[:200])
    finally:
        with LOCK:
            JOB['running'] = False
