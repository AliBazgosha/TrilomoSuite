"""Trilomo Studio 1.3.0 – retention doctor.

Reads what YouTube already measured for your published videos (Analytics sync or Studio CSV, through predict.own())
and turns it into ONE verdict and ONE next experiment per video:

* average view percentage (APV) against the band for its length (Shorts research 2025-26):
      under 15 s: aim 60 %, strong 75 %   ·   15-30 s: 50 / 65   ·   30-60 s: 40 / 55   ·   60-180 s: 35 / 50   ·   long-form: 30 / 45
* the same number against the median of your own last 10 videos of that kind (your channel is the real yardstick)
* "stayed to watch" (Viewed vs Swiped away): under 60 % rarely gets pushed, 60-70 is fine, over 70 is strong
* the retention curve: drop in the first 10 %, the biggest drop after that (mapped to the shot and the line of the
  linked Trilomo project when we have the edit), and the loop / rewatch signal (curve above 100 %)

Diagnosis order (what to fix first):
  low stayed            -> first frame + first line (people decide in under 2 s)
  big first-10 % drop   -> the hook promises something the next seconds do not deliver
  good start, low APV   -> the setup is too long: cut to the turn; the biggest mid drop says where
  strong APV, no loop   -> make the last line / frame hand back to the first one
  all strong            -> keep the pattern, change only the topic (and pass the swap test)
Pure functions + one loader; nothing here writes files or calls the network.
"""
import time

BANDS = ((15, 60, 75), (30, 50, 65), (60, 40, 55), (180, 35, 50))
LONG_BAND = (30, 45)


def band_for(dur, kind='short'):
    """-> (target, strong) APV percent for a video of `dur` seconds"""
    if kind == 'long' or (dur or 0) > 180:
        return LONG_BAND
    for lim, t, s in BANDS:
        if (dur or 0) <= lim:
            return t, s
    return BANDS[-1][1:]


def grade(val, lo, hi):
    if val is None:
        return None
    return 'strong' if val >= hi else 'ok' if val >= lo else 'weak'


def _num(v):
    try:
        if v is None or v == '':
            return None
        return float(str(v).replace('%', '').replace(',', ''))
    except (TypeError, ValueError):
        return None


def _median(a):
    a = sorted(x for x in a if x is not None)
    if not a:
        return None
    m = len(a) // 2
    return a[m] if len(a) % 2 else (a[m - 1] + a[m]) / 2.0


def curve_points(ret):
    """YouTube's ~100 elapsedVideoTimeRatio points sampled every 5th -> [(x 0..1, ratio)]"""
    r = [_num(x) for x in (ret or [])]
    r = [x for x in r if x is not None]
    n = len(r)
    if n < 4:
        return []
    return [(round((i + 0.2) / n, 3), round(v, 3)) for i, v in enumerate(r)]


def curve_facts(pts):
    if not pts:
        return {}
    ys = [y for _, y in pts]
    start = ys[0] or 1.0
    i10 = min(range(len(pts)), key=lambda i: abs(pts[i][0] - 0.10))
    first = max(0.0, (start - ys[i10]) / start) if start > 0 else 0.0
    mid, at = 0.0, None
    for i in range(max(i10, 1), len(ys) - 1):
        d = ys[i] - ys[i + 1]
        if d > mid and pts[i][0] < 0.95:
            mid, at = d, (pts[i][0] + pts[i + 1][0]) / 2.0
    end = ys[-1]
    half = ys[len(ys) // 2]
    loop = max(ys) > 1.0 or (half > 0 and end >= 0.97 * half)
    return {'start': round(start, 3), 'first_drop': round(first, 3), 'mid_drop': round(mid / start if start else mid, 3),
            'mid_at': round(at, 3) if at is not None else None, 'end': round(end, 3), 'loop': bool(loop), 'peak': round(max(ys), 3)}


def shot_at(edl, t):
    """-> {'n','line','start','end'} of the shot playing at second t (None without an edit)"""
    for s in (edl or {}).get('shots') or []:
        if (s.get('start') or 0) <= t < (s.get('end') or 0):
            return {'n': s.get('n'), 'line': (s.get('line') or s.get('caption') or '')[:140], 'start': s.get('start'), 'end': s.get('end')}
    return None


def analyze(v, peers=(), edl=None):
    """one video dict (predict.own() shape) -> verdict"""
    kind = v.get('kind') or 'short'
    dur = _num(v.get('dur'))
    avp = _num(v.get('avp'))
    stayed = _num(v.get('stayed'))
    if stayed is not None and stayed <= 1.0:
        stayed *= 100
    if avp is not None and avp <= 1.5 and _num(v.get('avd')) and dur and _num(v.get('avd')) / dur > 0.05:
        avp *= 100                                   # a ratio slipped in instead of a percent
    tgt, strong = band_for(dur, kind)
    pts = curve_points(v.get('retention'))
    cf = curve_facts(pts)
    pv = [_num(p.get('avp')) for p in peers if p is not v and (p.get('kind') or 'short') == kind]
    med = _median(pv[:10])
    out = {'id': v.get('id'), 'title': v.get('title') or v.get('id') or '', 'kind': kind, 'dur': dur, 'views': v.get('v7') or v.get('views'),
           'ts': v.get('ts'), 'avp': avp, 'band': [tgt, strong], 'avp_grade': grade(avp, tgt, strong), 'stayed': stayed,
           'stayed_grade': grade(stayed, 60, 70), 'median': round(med, 1) if med is not None else None,
           'delta': round(avp - med, 1) if (avp is not None and med is not None) else None, 'curve': pts, 'facts': cf, 'shot': None}
    if cf.get('mid_at') is not None and dur:
        out['shot'] = shot_at(edl, cf['mid_at'] * dur)
        out['mid_sec'] = round(cf['mid_at'] * dur, 1)
    out['verdict'], out['fix'], out['level'] = diagnose(out)
    return out


def diagnose(a):
    """-> (verdict_fa, first_experiment_fa, level ok|warn|bad)"""
    cf = a.get('facts') or {}
    if a['avp'] is None and a['stayed'] is None and not cf:
        return 'داده‌ی نگه‌داشت ندارد', 'در «منبع داده» به YouTube Analytics وصل شو یا CSV استودیو را بده', 'warn'
    if a['stayed_grade'] == 'weak':
        return ('فقط %.0f%% ماندند و بقیه رد کردند' % a['stayed']), \
            'فریم اول و جمله‌ی اول را عوض کن: سوژه‌ی بزرگ و پرکنتراست + اولین کلمه از ثانیه‌ی صفر. بقیه را دست نزن تا اثرش معلوم شود.', 'bad'
    if cf.get('first_drop', 0) >= 0.35:
        return ('%.0f%% بیننده‌ها در ۱۰٪ اول رفتند' % (cf['first_drop'] * 100)), \
            'هوک چیزی وعده داده که ثانیه‌های بعد نمی‌دهند. جمله‌ی دوم باید همان وعده را جلو ببرد، نه مقدمه بچیند.', 'bad'
    if a['avp_grade'] == 'weak':
        where = ''
        if a.get('shot'):
            where = ' بزرگ‌ترین ریزش در ثانیه‌ی %s است (شات %s: «%s»).' % (a.get('mid_sec'), a['shot']['n'], a['shot']['line'][:60])
        elif a.get('mid_sec') is not None:
            where = ' بزرگ‌ترین ریزش حدود ثانیه‌ی %s است.' % a['mid_sec']
        return ('درصد تماشا %.0f%% است؛ زیر هدف %d%% برای این طول' % (a['avp'], a['band'][0])), \
            'شروع خوب است ولی مقدمه طولانی است. از جمله‌ی اول مستقیم برو سر گره.' + where, 'warn'
    if not cf.get('loop') and a['avp_grade'] in ('ok', 'strong') and a['kind'] == 'short':
        return ('درصد تماشا خوب است (%.0f%%) ولی دوباره‌دیدن ندارد' % a['avp']), \
            'جمله‌ی آخر را طوری بنویس که به جمله‌ی اول برگردد، یا فریم آخر را شبیه فریم اول کن تا ویدیو Loop شود.', 'ok'
    if a['avp_grade'] == 'strong' or (a['delta'] or 0) >= 8:
        return 'قوی: همین الگو را نگه دار', 'فقط موضوع را عوض کن و ساختار را نگه دار (آزمون جای‌گذاری در «سیاست» را پاس کند).', 'ok'
    return 'در حد معمول کانال خودت', 'یک متغیر را عوض کن: یا هوک کوتاه‌تر، یا ۱۰٪ کوتاه‌تر کردن کل ویدیو. هر بار فقط یکی.', 'ok'


def summary(items):
    got = [i for i in items if i.get('avp') is not None or i.get('stayed') is not None]
    if not got:
        return {'n': 0}
    lv = [i['level'] for i in got]
    newest = got[0]
    common = {}
    for i in got[:10]:
        if i['level'] != 'ok':
            common[i['fix'][:60]] = common.get(i['fix'][:60], 0) + 1
    top = max(common.items(), key=lambda kv: kv[1])[0] if common else ''
    return {'n': len(got), 'bad': lv.count('bad'), 'warn': lv.count('warn'), 'ok': lv.count('ok'),
            'avp_med': _median([i['avp'] for i in got[:10]]), 'stayed_med': _median([i['stayed'] for i in got[:10]]),
            'newest': newest['id'], 'pattern': top}


def report(PRED, limit=30):
    """load own videos + the project links of the prediction log -> {'ok', 'items', 'summary'}"""
    try:
        data = PRED.own()
    except Exception as e:
        return {'ok': False, 'err': str(e)}
    vids = sorted(data.get('videos') or [], key=lambda v: -(v.get('ts') or 0))
    links = {}
    try:
        L = PRED._rj(PRED._log_p(), {'items': []})
        links = {it['video']: it['pid'] for it in L.get('items') or [] if it.get('video') and it.get('pid')}
    except Exception:
        pass
    CUT = (getattr(PRED, 'X', {}) or {}).get('CUT')
    items = []
    for i, v in enumerate(vids[:limit]):
        edl = None
        pid = links.get(v.get('id'))
        if pid and CUT and v.get('retention'):
            try:
                edl, _ = CUT.load(pid, seed_if_missing=False)
            except Exception:
                edl = None
        a = analyze(v, vids[i + 1:i + 11], edl)
        a['pid'] = pid
        items.append(a)
    return {'ok': True, 'at': time.time(), 'items': items, 'summary': summary(items), 'channel': data.get('channel') or ''}
