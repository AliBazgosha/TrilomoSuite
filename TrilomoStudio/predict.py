"""Trilomo Studio 0.10.4 - result prediction

Data
  own channel   public numbers from the core (views at 7 days, length, publish time; yt-dlp, no login) + optional read-only
                YouTube Analytics (OAuth: average % viewed, view duration, subscribers gained, impressions, CTR, retention curve)
                or a YouTube Studio CSV export when you do not want to connect
  references    the built-in research set (13.7k Shorts / videos with channel size) + reference channels you add (core, yt-dlp)
Features        category / format, the first ~2 seconds (curiosity gap, number, direct 'you', echo of the title, length), structure
                (beats, loop, Lumo cameos), length, cuts per minute, title (evidence lifts, saturation), publish hour, channel size,
                image QA score
Model           likely views = base views x multiplier
                  base        own median of 7-day views (after >= 5 Shorts) blended with a prior from channel size + references
                  multiplier  calibrated rubric judge (one free AI call, cached) + similarity to reference outliers (views / subs)
                              + evidence lifts + local checks; from 20 own videos a small ridge model on our own residuals joins in
                              and is retrained after every new published video
                range       pessimistic / likely / optimistic = 20th / 50th / 80th percentile; the width comes from our own past
                            errors (honest: wide when we know little)
Accuracy        every prediction is logged; once the video is 7 days old it is compared with the real views (always visible)
"""
import os, re, json, math, time, glob, hashlib, threading, statistics, urllib.parse, urllib.request, urllib.error, base64, csv, io, zipfile, sys
import hand as HANDS

X = {}


def _gopen(req, timeout=30):
    """Google (OAuth, YouTube Data API) through the shared road finder (core/netroute.py)"""
    if X.get('opener'):
        return X['opener'](req, timeout=timeout)
    try:
        import netroute
        return netroute.open(req, timeout=timeout)
    except ImportError:
        return urllib.request.urlopen(req, timeout=timeout)
LOCK = threading.Lock()
DEFAULTS = {
    'ai_rubric': True,          # one free AI call per prediction (cached per script); off = local features only
    'oauth_client_id': '', 'oauth_client_secret': '',
    'learn_min': 20,            # own videos before the learned model joins
    'v_days': 7,                # the horizon we predict: views after 7 days
}
SCOPES = 'https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/youtube.readonly'
STOP = set('a an the of to in on for and or but is are was were be been it its this that these those with as at by from into than then so '
           'if you your i we our my me he she they them his her their what which who whom how why when where do does did not no yes can '
           'will just about over more most very really'.split())
NUMW = r'\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|fifty|hundred|thousand|million|billion|first|second|third|half)\b'
GAP = (r"\b(why|how|nobody|no one|secret|actually|wrong|myth|truth|real reason|turns out|until|weird|strange|never|hidden|didn'?t|isn'?t|won'?t|"
       r"can'?t|instead|except|only|the reason|what happens|the problem|mistake|lie|lied|fake|banned|illegal|dangerous)\b")
YOU = r"\b(you|your|you're|you've|you'll|yourself)\b"


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('predict', *a)


def opts():
    o = dict(DEFAULTS)
    o.update({k: v for k, v in ((X['cfg']() or {}).get('predict') or {}).items() if k in DEFAULTS})
    return o


def home():
    d = os.path.join(X['data_home'](), 'predict')
    os.makedirs(d, exist_ok=True)
    return d


def _wj(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.%d.tmp' % threading.get_ident()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _rj(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return {} if default is None else default


def core(path, data=None, timeout=15):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout, data)


def _core_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core')


# ================================================================ text helpers
def toks(t):
    return [w for w in re.findall(r"[a-z0-9']+", (t or '').lower()) if w not in STOP and len(w) > 1]


def jacc(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def _narr_lines(res, script):
    """spoken lines in order (beats first, else the script text without speaker tags / stage directions)"""
    out = [str(b.get('line') or '').strip() for b in (res.get('beats') or []) if isinstance(b, dict) and str(b.get('line') or '').strip()]
    if out:
        return out
    for ln in (script or '').splitlines():
        if HANDS.is_stage(ln):                                # 1.3.5: HAND: stage directions are silent
            continue
        ln = re.sub(r'^\s*(NARRATOR|LUMO|N|L)\s*:\s*', '', ln.strip(), flags=re.I)
        ln = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', ln).strip()
        if ln:
            out.append(ln)
    return out


def hook_of(res, script=''):
    lines = _narr_lines(res or {}, script)
    first = lines[0] if lines else ''
    w = first.split()
    return {'line': first, 'two_sec': ' '.join(w[:7]), 'words': len(w)}


def hook_feats(hook, title=''):
    h = hook or ''
    th, tt = toks(h), toks(title)
    return {'gap': 1 if (re.search(GAP, h, re.I) or '?' in h) else 0,
            'num': 1 if (re.search(r'\d', h) or re.search(NUMW, h, re.I)) else 0,
            'you': 1 if re.search(YOU, h, re.I) else 0,
            'echo': 1 if (len(set(th) & set(tt)) >= 2 or jacc(th, tt) >= 0.2) else 0,
            'list3': 1 if re.search(r'\b(3|three)\b', h + ' ' + title, re.I) else 0,
            'hook_words': len(h.split())}


# ================================================================ reference data
_REF = {'at': 0, 'rows': None, 'idx': None}


def refs():
    """built-in research rows + user reference channels: {t, v, s, k, c, hook?} with a token set"""
    if _REF['rows'] is not None and time.time() - _REF['at'] < 600:
        return _REF['rows']
    rows = []
    try:
        for r in json.load(open(os.path.join(_core_dir(), 'research', 'titles_ref.json'), encoding='utf-8')):
            if r.get('v') and r.get('s'):
                rows.append({'t': r.get('t') or '', 'v': int(r['v']), 's': int(r['s']), 'k': r.get('k') or 's', 'c': r.get('c') or ''})
    except Exception as e:
        log('titles_ref', repr(e))
    try:
        for r in (core('/api/predict/feed', None, 20) or {}).get('refs') or []:
            if r.get('v') and r.get('s'):
                rows.append({'t': r.get('t') or '', 'v': int(r['v']), 's': int(r['s']), 'k': r.get('k') or 's', 'c': r.get('c') or '', 'hook': r.get('hook') or '', 'user': 1})
    except Exception:
        pass
    for r in rows:
        r['tk'] = set(toks(r['t'] + ' ' + r.get('hook', '')))
        r['lr'] = math.log(max(1, r['v']) / max(1, r['s']))
    _REF.update(rows=rows, at=time.time(), med={k: (statistics.median([r['lr'] for r in rows if r['k'] == k]) if any(r['k'] == k for r in rows) else 0)
                                                   for k in ('s', 'l')})
    return rows


def ref_ratio(kind, q=0.5):
    rs = sorted(r['v'] / r['s'] for r in refs() if r['k'] == kind)
    return rs[int(q * (len(rs) - 1))] if rs else 0.05


def similar(title, hook, kind, k=15):
    """nearest reference videos by words of title + hook -> contribution in log space (outliers near us = good sign)"""
    q = set(toks(title + ' ' + hook))
    if not q:
        return {'x': 0.0, 'n': 0, 'top': []}
    cand = []
    for r in refs():
        if r['k'] != kind or not r['tk']:
            continue
        j = len(q & r['tk']) / len(q | r['tk'])
        if j > 0.08:
            cand.append((j, r))
    cand.sort(key=lambda x: -x[0])
    cand = cand[:k]
    if len(cand) < 3:
        return {'x': 0.0, 'n': len(cand), 'top': []}
    med = _REF['med'].get(kind, 0)
    W = sum(j for j, _ in cand)
    d = sum(j * (r['lr'] - med) for j, r in cand) / W
    conf = min(1.0, W / 2.5)
    x = max(-0.6, min(0.6, 0.35 * d * conf))
    return {'x': round(x, 3), 'n': len(cand), 'sim': round(cand[0][0], 2),
            'top': [{'t': r['t'][:90], 'c': r['c'], 'x': round(math.exp(r['lr'] - med), 2), 'j': round(j, 2)} for j, r in cand[:5]]}


# ================================================================ evidence (core research) + title score
_IMP = {}


def improve_mod():
    if 'm' not in _IMP:
        try:
            import importlib.util
            sp = importlib.util.spec_from_file_location('trilomo_improve', os.path.join(_core_dir(), 'improve.py'))
            m = importlib.util.module_from_spec(sp)
            sp.loader.exec_module(m)
            _IMP['m'] = m
        except Exception as e:
            log('improve import', repr(e))
            _IMP['m'] = None
    return _IMP['m']


def evidence():
    if 'ev' not in _IMP:
        _IMP['ev'] = _rj(os.path.join(_core_dir(), 'research', 'evidence.json'))
    return _IMP['ev']


def _lift(name, default_with, default_without):
    f = ((evidence().get('title_short') or {}).get('features') or {}).get(name) or {}
    w, wo = f.get('hit3x_with'), f.get('hit3x_without')
    try:
        return float(w or default_with), float(wo or default_without)
    except (TypeError, ValueError):
        return default_with, default_without


# ================================================================ own channel data
def own():
    """own videos with 7-day views (core feed) merged with Analytics / CSV fields when we have them"""
    try:
        feed = core('/api/predict/feed', None, 20) or {}
    except Exception:
        feed = {}
    an = _rj(os.path.join(home(), 'analytics.json')).get('videos') or {}
    vids = []
    for v in feed.get('videos') or []:
        a = an.get(v['id']) or {}
        vids.append({**v, **{k: a[k] for k in ('avp', 'avd', 'subs_gained', 'ctr', 'impr', 'stayed', 'retention') if k in a}})
    have = {v['id'] for v in vids}
    for vid, a in an.items():                 # CSV-only rows (channel not set in the core)
        if vid not in have and a.get('views'):
            vids.append({'id': vid, 'title': a.get('title') or '', 'kind': a.get('kind') or 'short', 'v7': a.get('views'), 'age': a.get('age', 30),
                         'dur': a.get('dur'), 'ts': a.get('ts'), **{k: a[k] for k in ('avp', 'avd', 'subs_gained', 'ctr', 'impr', 'stayed', 'retention') if k in a}})
    return {'subs': int(feed.get('subs') or 0), 'channel': feed.get('channel') or '', 'videos': vids, 'scripts': feed.get('scripts') or []}


def base_views(fmt, data=None):
    """-> (base, how, n_own)"""
    data = data or own()
    kind = 'long' if fmt == 'long' else 'short'
    mine = [v for v in data['videos'] if v.get('kind') == kind and (v.get('age') or 0) >= 3 and v.get('v7')]
    mine.sort(key=lambda v: -(v.get('ts') or 0))
    mine = mine[:25]
    subs = max(0, data['subs'])
    prior = max(300 if kind == 'short' else 60, subs * ref_ratio('s' if kind == 'short' else 'l', 0.5))
    if len(mine) >= 3:
        m = statistics.median([v['v7'] for v in mine])
        w = len(mine) / (len(mine) + 5.0)
        b = math.exp(w * math.log(max(1, m)) + (1 - w) * math.log(prior))
        return b, 'own', len(mine)
    return prior, 'prior', len(mine)


# ================================================================ features
def features(res, ctx=None):
    """res = script result (title_options, script, beats, lumo_cameos, fmt, cat, format_id) | ctx = project extras"""
    ctx = ctx or {}
    res = res or {}
    fmt = 'long' if (ctx.get('fmt') or res.get('fmt')) == 'long' else 'short'
    script = res.get('script') or ctx.get('script') or ''
    title = ctx.get('title') or (res.get('title_options') or [res.get('work_title') or ''])[0] or ''
    hk = hook_of(res, script)
    if ctx.get('hook'):
        hk = {'line': ctx['hook'], 'two_sec': ' '.join(ctx['hook'].split()[:7]), 'words': len(ctx['hook'].split())}
    lines = _narr_lines(res, script)
    words = sum(len(x.split()) for x in lines) or len(script.split())
    wpm = 223.0 if fmt == 'short' else 155.0
    secs = float(ctx.get('secs') or res.get('est_seconds') or (words / wpm * 60.0))
    beats = len([b for b in res.get('beats') or [] if isinstance(b, dict)])
    lumo = len(res.get('lumo_cameos') or []) or len(re.findall(r'(?m)^\s*LUMO\s*:', script))
    cpm = ctx.get('cpm')
    if cpm is None and beats and secs:
        cpm = beats / (secs / 60.0)
    last = lines[-1] if lines else ''
    f = {'fmt': fmt, 'cat': res.get('cat') or ctx.get('cat') or '', 'format_id': res.get('format_id') or '', 'title': title, 'hook': hk['line'],
         'two_sec': hk['two_sec'], 'words': words, 'secs': round(secs, 1), 'beats': beats, 'lumo': lumo,
         'cpm': round(cpm, 1) if cpm else None, 'loop': 1 if (lines and len(lines) > 2 and jacc(toks(last), toks(lines[0])) >= 0.25) else 0,
         'hour': ctx.get('hour'), 'img_qa': ctx.get('img_qa'), 'img_flags': ctx.get('img_flags') or 0, 'thumb': ctx.get('thumb') or res.get('thumb_text') or ''}
    f.update(hook_feats(hk['line'], title))
    im = improve_mod()
    if im and title:
        try:
            ts = im.title_score(title, fmt)
            f['title_x'] = float(ts.get('x') or 1.0)
            f['title_why'] = ts.get('why') or []
            f['sat'] = (im.saturation(title) or {}).get('verdict') or ''
        except Exception as e:
            log('title_score', repr(e))
    return f


VEC = ['gap', 'num', 'you', 'echo', 'list3', 'hook_long', 'len_dev', 'cpm_low', 'lumo_ok', 'loop', 'title_lx', 'img_low', 'sim', 'rubric']


def vec(f, parts=None):
    """numeric vector for the learned model (same order as VEC)"""
    p = parts or {}
    short = f.get('fmt') != 'long'
    tgt = 52.0 if short else 600.0
    return [f.get('gap', 0), f.get('num', 0), f.get('you', 0), f.get('echo', 0), f.get('list3', 0), 1 if f.get('hook_words', 0) > 14 else 0,
            min(2.0, abs((f.get('secs') or tgt) - tgt) / tgt), 1 if (f.get('cpm') is not None and f['cpm'] < 15) else 0,
            1 if 2 <= (f.get('lumo') or 0) <= 3 else 0, f.get('loop', 0), math.log(max(0.3, f.get('title_x') or 1.0)),
            1 if (f.get('img_qa') is not None and f['img_qa'] < 6.5) else 0, (p.get('sim') or {}).get('x', 0.0),
            ((p.get('rubric') or {}).get('overall', 6.0) - 6.0) / 4.0]


# ================================================================ the rubric judge (free AI, cached)
RUBRIC = """You are a strict YouTube {kind} performance analyst. Score this {kind} BEFORE it is published, for a faceless explainer channel
(realistic AI scenes, deadpan harsh narrator whose weapon is the edit, a dry washed-up mascot called Lumo appears 2-3 times). Evidence from our niche: top Shorts are ~48 s,
~223 words/min, ~20 cuts/min; titles echoed by the first spoken line do 1.35x vs 0.77x; list-of-3 hooks 1.52x.
Judge only what is on the page. 0-10 each, be calibrated: 5 = an average upload in this niche, 8 = clearly top 10 %, 10 = exceptional.
TITLE: {title}
THUMBNAIL TEXT: {thumb}
FIRST ~2 SECONDS: {two_sec}
SCRIPT:
{script}
Return ONLY JSON: {{"hook":0,"gap":0,"clarity":0,"payoff":0,"pace":0,"humor":0,"title_match":0,"loop":0,"overall":0,
"critique_fa":["Persian, short: the 3 biggest weaknesses"],"fixes_en":["specific rewrite instructions in English, max 5, each one actionable"],
"hook_fix_en":"one better first line, or empty if the hook is already strong"}}"""


def rubric(f, script, cache=True):
    key = hashlib.sha1(('%s|%s|%s' % (f.get('title'), f.get('thumb'), script)).encode('utf-8')).hexdigest()[:20]
    cp = os.path.join(home(), 'rubric_cache.json')
    C = _rj(cp)
    if cache and key in C:
        return C[key]
    j = X['AI'].ask(RUBRIC.format(kind='Short' if f.get('fmt') != 'long' else 'video', title=f.get('title') or '', thumb=f.get('thumb') or '-',
                                  two_sec=f.get('two_sec') or '', script=(script or '')[:9000]), True, 0.2, 'fast', task='predict')
    if not isinstance(j, dict):
        raise RuntimeError('BAD_JUDGE')
    out = {k: _num(j.get(k)) for k in ('hook', 'gap', 'clarity', 'payoff', 'pace', 'humor', 'title_match', 'loop', 'overall')}
    if not out['overall']:
        vals = [v for k, v in out.items() if k != 'overall' and v]
        out['overall'] = round(sum(vals) / len(vals), 2) if vals else 5.0
    out.update(critique_fa=[str(x)[:240] for x in j.get('critique_fa') or []][:4], fixes_en=[str(x)[:400] for x in j.get('fixes_en') or []][:5],
               hook_fix_en=str(j.get('hook_fix_en') or '')[:200], model=(X['AI'].LAST or {}).get('model', ''), at=time.time())
    with LOCK:
        C = _rj(cp)
        C[key] = out
        if len(C) > 800:
            for k in sorted(C, key=lambda k: C[k].get('at', 0))[:200]:
                C.pop(k, None)
        _wj(cp, C)
    return out


def _num(v, d=0.0):
    try:
        return max(0.0, min(10.0, float(v)))
    except (TypeError, ValueError):
        return d


RANK = """You are a strict YouTube Shorts analyst. Score each {what} 0-10 for how strongly it makes a viewer keep watching / click
(5 = average in this niche, 8 = top 10 %). Context: {ctx}
ITEMS:
{items}
Return ONLY JSON: {{"scores":[{{"i":0,"s":0,"why_fa":"Persian, one short line"}}]}}"""


def rank_texts(what, items, ctx=''):
    """one AI call scores many hooks / titles at once -> [score or None]"""
    if not items:
        return []
    j = X['AI'].ask(RANK.format(what=what, ctx=str(ctx)[:1500], items='\n'.join('%d. %s' % (i, t) for i, t in enumerate(items))), True, 0.2, 'fast', task='predict')
    out = [None] * len(items)
    why = [''] * len(items)
    for s in (j or {}).get('scores') or []:
        try:
            i = int(s.get('i'))
            if 0 <= i < len(items):
                out[i] = _num(s.get('s'), 5.0)
                why[i] = str(s.get('why_fa') or '')[:160]
        except (TypeError, ValueError):
            pass
    return list(zip(out, why))


# ================================================================ the model
def calib():
    """slope of the rubric (log-views per rubric point) - starts at 0.18, then fitted on our own resolved predictions"""
    m = _rj(os.path.join(home(), 'model.json'))
    return float(m.get('rubric_a') or 0.18), m


def parts_of(f, rub=None):
    """-> {name: {x: log contribution, fa: why}} (heuristic multiplier, every part explained)"""
    P = {}
    short = f.get('fmt') != 'long'
    if f.get('title_x'):
        P['title'] = {'x': 0.6 * math.log(max(0.4, min(2.5, f['title_x']))), 'fa': 'عنوان (اثر ویژگی‌ها در داده‌ی مرجع): %.2f×' % f['title_x']}
        if f.get('sat') == 'saturated':
            P['sat'] = {'x': -0.15, 'fa': 'این عنوان در مرجع تکراری و اشباع است'}
    ew, ewo = _lift('title_echo_hook', 1.35, 0.77)
    P['echo'] = {'x': 0.5 * math.log(ew if f.get('echo') else ewo), 'fa': 'خط اول عنوان را تکرار %s' % ('می‌کند' if f.get('echo') else 'نمی‌کند')}
    P['gap'] = {'x': 0.18 if f.get('gap') else -0.12, 'fa': 'شکاف کنجکاوی در ۲ ثانیه‌ی اول: %s' % ('دارد' if f.get('gap') else 'ندارد')}
    if f.get('num'):
        P['num'] = {'x': 0.08, 'fa': 'عدد در هوک'}
    if f.get('you'):
        P['you'] = {'x': 0.06, 'fa': 'خطاب مستقیم (you)'}
    if f.get('list3') and f.get('format_id') in ('F4', '') and short:
        lw, lwo = _lift('list3_hook', 1.52, 0.48)
        P['list3'] = {'x': 0.25 * math.log(lw), 'fa': 'قالب فهرست ۳تایی'}
    if f.get('hook_words', 0) > 14:
        P['hook_long'] = {'x': -0.12, 'fa': 'جمله‌ی اول طولانی است (%d کلمه)' % f['hook_words']}
    secs = f.get('secs') or 0
    if short:
        if secs and not 42 <= secs <= 62:
            P['len'] = {'x': -0.25 * min(1.0, abs(secs - 52) / 30.0), 'fa': 'طول %d ثانیه (هدف ۴۲ تا ۶۲)' % secs}
    elif secs and not 480 <= secs <= 720:
        P['len'] = {'x': -0.15, 'fa': 'طول %d دقیقه (هدف ۸ تا ۱۲)' % (secs // 60)}
    if f.get('cpm') is not None:
        if f['cpm'] < 15:
            P['cpm'] = {'x': -0.15, 'fa': 'کات در دقیقه %.0f (کمتر از ۱۵)' % f['cpm']}
        elif f['cpm'] >= 19:
            P['cpm'] = {'x': 0.05, 'fa': 'ریتم تند (%.0f کات در دقیقه)' % f['cpm']}
    if short:
        P['lumo'] = {'x': 0.05 if 2 <= (f.get('lumo') or 0) <= 3 else -0.06, 'fa': 'لومو %d بار' % (f.get('lumo') or 0)}
    if f.get('loop'):
        P['loop'] = {'x': 0.06, 'fa': 'پایان به شروع برمی‌گردد (لوپ)'}
    if f.get('img_qa') is not None:
        q = f['img_qa']
        P['img'] = {'x': -0.15 if q < 6.5 else (0.05 if q >= 8 else 0.0), 'fa': 'کیفیت تصویرها %.1f از ۱۰' % q}
        if f.get('img_flags'):
            P['img_flags'] = {'x': -min(0.15, 0.03 * f['img_flags']), 'fa': '%d شات پرچم‌دار' % f['img_flags']}
    sim = similar(f.get('title') or '', f.get('hook') or '', 's' if short else 'l')
    if sim['n'] >= 3:
        P['sim'] = {'x': sim['x'], 'fa': 'شباهت به ویدیوهای مرجع (%d نزدیک، %s)' % (sim['n'], 'بیرون‌زده‌ها' if sim['x'] > 0 else 'زیر میانه'), 'top': sim['top']}
    if rub:
        a, _ = calib()
        P['rubric'] = {'x': max(-0.8, min(0.8, a * (rub['overall'] - 6.0))), 'fa': 'داور معیاری: %.1f از ۱۰' % rub['overall'], 'overall': rub['overall']}
    return P


def learned(v):
    m = _rj(os.path.join(home(), 'model.json'))
    w = m.get('w')
    if not w or len(w) != len(VEC) + 1:
        return None, 0
    return w[0] + sum(a * b for a, b in zip(w[1:], v)), int(m.get('n') or 0)


def sigma(n_own):
    m = _rj(os.path.join(home(), 'model.json'))
    if m.get('resid_sd') and m.get('resid_n', 0) >= 5:
        return max(0.4, min(1.4, float(m['resid_sd'])))
    return 1.1 if n_own < 3 else (0.85 if n_own < 10 else 0.7)


def score(f, rub=None, data=None):
    data = data or own()
    base, how, n_own = base_views(f['fmt'], data)
    P = parts_of(f, rub)
    lx = sum(p['x'] for p in P.values())
    lm, ln = learned(vec(f, {'sim': P.get('sim'), 'rubric': P.get('rubric')}))
    used_learned = False
    if lm is not None:
        wl = min(0.7, ln / (ln + 20.0))
        lx = (1 - wl) * lx + wl * lm
        used_learned = True
    lx = max(-1.6, min(1.6, lx))
    mid = base * math.exp(lx)
    s = sigma(n_own)
    lo, hi = mid * math.exp(-0.84 * s), mid * math.exp(0.84 * s)
    conf = 'کم' if s >= 1.0 else ('متوسط' if s >= 0.65 else 'خوب')
    return {'lo': int(round(lo, -1 if lo > 100 else 0)), 'mid': int(round(mid, -1 if mid > 100 else 0)), 'hi': int(round(hi, -1 if hi > 100 else 0)),
            'base': int(base), 'base_how': how, 'n_own': n_own, 'mult': round(math.exp(lx), 2), 'sigma': round(s, 2), 'conf': conf,
            'learned': used_learned, 'parts': {k: {**v, 'x': round(v['x'], 3)} for k, v in P.items()}, 'value': round(lx, 4)}


# ================================================================ project prediction + log
def _proj_ctx(pid):
    CUT = X['CUT']
    c = CUT.ctx_of(pid)
    ctx = {'fmt': c['fmt'], 'title': c['pj'].get('title') if c['pj'].get('title') not in ('', None, 'ویدیوی تازه', 'ویدیوی خودکار') else '',
           'script': c['script'], 'thumb': c['pj'].get('thumb_text') or ''}
    try:
        edl, _ = CUT.load(pid, seed_if_missing=False)
        if edl and edl.get('shots'):
            dur = max(s['end'] for s in edl['shots']) or 0
            if dur > 5:
                ctx['cpm'] = len(edl['shots']) / (dur / 60.0)
                ctx['secs'] = dur
    except Exception:
        pass
    try:
        b = X['QA'].board_badges(pid)
        sc = [v['score'] for k, v in b.items() if k.isdigit() and v.get('score') is not None]
        if sc:
            ctx['img_qa'] = round(sum(sc) / len(sc), 2)
            ctx['img_flags'] = sum(1 for k, v in b.items() if k.isdigit() and v.get('s') in ('flag', 'bad'))
    except Exception:
        pass
    if c['pj'].get('publish_at'):
        try:
            ctx['hour'] = int(str(c['pj']['publish_at'])[11:13])
        except ValueError:
            pass
    return c, ctx


def predict_text(res, ctx=None, use_ai=None, data=None):
    """prediction of a script that is not (yet) a project - used by the trial-and-error loop"""
    f = features(res, ctx)
    rub, err = None, ''
    if (opts()['ai_rubric'] if use_ai is None else use_ai) and (res.get('script') or (ctx or {}).get('script')):
        try:
            rub = rubric(f, res.get('script') or (ctx or {}).get('script') or '')
        except RuntimeError as e:
            err = str(e)
    r = score(f, rub, data)
    r.update(feats={k: v for k, v in f.items() if k not in ('title_why',)}, rubric=rub, ai_err=err)
    return r


def predict_project(pid, use_ai=None, stage=''):
    c, ctx = _proj_ctx(pid)
    if not (c['script'] or '').strip():
        return {'ok': False, 'err': 'noscript'}
    r = predict_text(c['res'], ctx, use_ai)
    r.update(pid=pid, at=time.time(), stage=stage or ('final' if ctx.get('cpm') else 'script'), sid=c['sid'])
    try:
        fp = os.path.join(c['p'], '10_export', '%s_predict.json' % pid.split('_', 1)[0])
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        _wj(fp, r)
    except OSError:
        pass
    _log_add(r)
    return {'ok': True, **r}


def _log_p():
    return os.path.join(home(), 'log.json')


def _log_add(r):
    with LOCK:
        L = _rj(_log_p(), {'items': []})
        it = next((x for x in L['items'] if x.get('pid') == r['pid']), None)
        rec = {'lo': r['lo'], 'mid': r['mid'], 'hi': r['hi'], 'at': r['at'], 'stage': r['stage'], 'sigma': r['sigma'], 'base': r['base'],
               'value': r['value'], 'vec': vec(r['feats'], r['parts']), 'rubric': (r.get('rubric') or {}).get('overall'), 'title': r['feats'].get('title'),
               'fmt': r['feats'].get('fmt')}
        if it is None:
            it = {'pid': r['pid'], 'hist': []}
            L['items'].append(it)
        if it.get('actual') is None:                      # a published + measured prediction is frozen
            it.update(rec)
            it['hist'] = (it.get('hist') or [])[-9:] + [{k: rec[k] for k in ('lo', 'mid', 'hi', 'at', 'stage')}]
        _wj(_log_p(), L)


def link(pid, video):
    m = re.search(r'(?:v=|shorts/|youtu\.be/)([\w-]{11})', video or '') or re.match(r'^([\w-]{11})$', (video or '').strip())
    with LOCK:
        L = _rj(_log_p(), {'items': []})
        it = next((x for x in L['items'] if x.get('pid') == pid), None)
        if not it:
            return {'ok': False, 'err': 'noprediction'}
        it['video'] = m.group(1) if m else ''
        it['linked'] = 'user' if m else ''
        it.pop('actual', None)
        _wj(_log_p(), L)
    resolve()
    return {'ok': True}


def resolve(data=None):
    """match predictions with published videos (link or title) and fill in the 7-day views; then retrain"""
    data = data or own()
    vids = {v['id']: v for v in data['videos']}
    changed = False
    with LOCK:
        L = _rj(_log_p(), {'items': []})
        for it in L['items']:
            if it.get('actual') is not None:
                continue
            v = vids.get(it.get('video') or '')
            if not v and not it.get('linked'):
                best, bj = None, 0.0
                for x in data['videos']:
                    if (x.get('ts') or 0) and (x['ts'] < (it.get('at') or 0) - 86400):
                        continue
                    j = jacc(toks(x.get('title')), toks(it.get('title')))
                    if j > bj:
                        best, bj = x, j
                if best and bj >= 0.55:
                    v = best
                    it['video'], it['linked'] = best['id'], 'title'
                    changed = True
            if v and (v.get('age') or 0) >= 7 and v.get('v7'):
                it['actual'] = int(v['v7'])
                it['resolved_at'] = time.time()
                changed = True
        if changed:
            _wj(_log_p(), L)
    if changed:
        retrain(data)
    return changed


def accuracy():
    L = _rj(_log_p(), {'items': []})
    done = [x for x in L['items'] if x.get('actual') is not None]
    rows = []
    for x in sorted(L['items'], key=lambda x: -(x.get('at') or 0))[:120]:
        rows.append({k: x.get(k) for k in ('pid', 'title', 'lo', 'mid', 'hi', 'actual', 'video', 'linked', 'stage', 'at', 'rubric', 'fmt')})
    out = {'n': len(done), 'total': len(L['items']), 'rows': rows}
    if done:
        errs = [math.log(max(1, x['actual']) / max(1, x['mid'])) for x in done]
        out['hit'] = round(sum(1 for x in done if x['lo'] <= x['actual'] <= x['hi']) / len(done), 2)
        out['err_x'] = round(math.exp(statistics.median([abs(e) for e in errs])), 2)
        out['bias'] = round(math.exp(statistics.mean(errs)), 2)
    m = _rj(os.path.join(home(), 'model.json'))
    out['model'] = {k: m.get(k) for k in ('n', 'at', 'rubric_a', 'resid_sd', 'resid_n', 'kind')}
    out['need'] = opts()['learn_min']
    return out


# ================================================================ learning (small ridge on our own data)
def _solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                k = M[r][c] / M[c][c]
                for j in range(c, n + 1):
                    M[r][j] -= k * M[c][j]
    return [M[i][n] / M[i][i] for i in range(n)]


def ridge(Xs, ys, lam=2.0):
    d = len(Xs[0]) + 1
    A = [[0.0] * d for _ in range(d)]
    b = [0.0] * d
    for x, y in zip(Xs, ys):
        z = [1.0] + list(x)
        for i in range(d):
            b[i] += z[i] * y
            for j in range(d):
                A[i][j] += z[i] * z[j]
    for i in range(1, d):
        A[i][i] += lam
    return _solve(A, b)


def _title_only_row(v, base):
    f = {'fmt': 'long' if v.get('kind') == 'long' else 'short', 'title': v.get('title') or '', 'secs': v.get('dur'), 'hook': ''}
    f.update(hook_feats('', f['title']))
    im = improve_mod()
    if im:
        try:
            f['title_x'] = float(im.title_score(f['title'], f['fmt']).get('x') or 1.0)
        except Exception:
            pass
    return vec(f), math.log(max(1, v['v7']) / max(1, base))


def retrain(data=None):
    """after every newly measured video: residuals of our predictions -> rubric slope + spread; >= learn_min rows -> ridge"""
    data = data or own()
    L = _rj(_log_p(), {'items': []})
    done = [x for x in L['items'] if x.get('actual') is not None and x.get('vec')]
    m = _rj(os.path.join(home(), 'model.json'))
    m['at'] = time.time()
    if done:
        res = [math.log(max(1, x['actual']) / max(1, x['mid'])) for x in done]
        if len(res) >= 5:
            mu = statistics.mean(res)
            m['resid_sd'] = round(math.sqrt(sum((r - mu) ** 2 for r in res) / (len(res) - 1)), 3)
        m['resid_n'] = len(res)
        rr = [(x['rubric'] - 6.0, math.log(max(1, x['actual']) / max(1, x['base']))) for x in done if x.get('rubric') is not None]
        if len(rr) >= 8:
            sxx = sum(a * a for a, _ in rr)
            sxy = sum(a * y for a, y in rr)
            if sxx > 0:
                fit = sxy / sxx
                m['rubric_a'] = round(max(0.02, min(0.35, (len(rr) * fit + 8 * 0.18) / (len(rr) + 8))), 4)   # shrunk to the prior
    Xs, ys = [], []
    for x in done:
        Xs.append(x['vec'])
        ys.append(math.log(max(1, x['actual']) / max(1, x['base'])))
    seen = {x.get('video') for x in done}
    for v in data['videos']:                                # our other measured videos: title-only rows
        if v['id'] in seen or (v.get('age') or 0) < 7 or not v.get('v7'):
            continue
        b, _, _ = base_views('long' if v.get('kind') == 'long' else 'short', data)
        a, y = _title_only_row(v, b)
        Xs.append(a)
        ys.append(y)
    m['n'] = len(Xs)
    if len(Xs) >= opts()['learn_min']:
        w = ridge(Xs, ys)
        if w:
            m['w'] = [round(z, 5) for z in w]
            m['kind'] = 'ridge'
    else:
        m.pop('w', None)
        m['kind'] = 'rubric+refs'
    _wj(os.path.join(home(), 'model.json'), m)
    return m


# ================================================================ YouTube Analytics (OAuth, read only)
def _tok_p():
    return os.path.join(home(), 'yt_token.json')


def redirect_uri():
    return 'http://127.0.0.1:%d/api/predict/oauth/cb' % int(((X['cfg']() or {}).get('ports') or {}).get('hub') or 8700)


def oauth_url():
    o = opts()
    if not o['oauth_client_id']:
        return {'ok': False, 'err': 'noclient'}
    st = hashlib.sha1(os.urandom(16)).hexdigest()[:16]
    _wj(os.path.join(home(), 'oauth_state.json'), {'state': st, 'at': time.time()})
    q = {'client_id': o['oauth_client_id'], 'redirect_uri': redirect_uri(), 'response_type': 'code', 'scope': SCOPES, 'access_type': 'offline',
         'prompt': 'consent', 'state': st}
    return {'ok': True, 'url': 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode(q)}


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method='POST', headers={'Content-Type': 'application/x-www-form-urlencoded'})
    with _gopen(req, timeout=30) as r:
        return json.loads(r.read())


def oauth_cb(q):
    st = _rj(os.path.join(home(), 'oauth_state.json'))
    if not q.get('code') or q.get('state') != st.get('state'):
        return False, q.get('error') or 'bad state'
    o = opts()
    try:
        t = _post_form('https://oauth2.googleapis.com/token', {'code': q['code'], 'client_id': o['oauth_client_id'], 'client_secret': o['oauth_client_secret'],
                                                               'redirect_uri': redirect_uri(), 'grant_type': 'authorization_code'})
    except Exception as e:
        return False, str(e)[:200]
    t['exp'] = time.time() + int(t.get('expires_in') or 3500) - 60
    _wj(_tok_p(), t)
    threading.Thread(target=yt_sync, daemon=True).start()
    return True, ''


def _access():
    t = _rj(_tok_p())
    if not t.get('access_token'):
        raise RuntimeError('NOT_CONNECTED')
    if time.time() > t.get('exp', 0):
        if not t.get('refresh_token'):
            raise RuntimeError('RECONNECT')
        o = opts()
        n = _post_form('https://oauth2.googleapis.com/token', {'refresh_token': t['refresh_token'], 'client_id': o['oauth_client_id'],
                                                               'client_secret': o['oauth_client_secret'], 'grant_type': 'refresh_token'})
        t.update(access_token=n['access_token'], exp=time.time() + int(n.get('expires_in') or 3500) - 60)
        _wj(_tok_p(), t)
    return t['access_token']


def _gget(url, q):
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(q), headers={'Authorization': 'Bearer ' + _access()})
    with _gopen(req, timeout=40) as r:
        return json.loads(r.read())


SYNC = {'running': False, 'msg': '', 'error': '', 'at': 0}
AN_URL = 'https://youtubeanalytics.googleapis.com/v2/reports'


def parse_report(rep):
    """YouTube Analytics report -> [dict per row] with the column names"""
    cols = [h.get('name') for h in rep.get('columnHeaders') or []]
    return [dict(zip(cols, r)) for r in rep.get('rows') or []]


def yt_sync():
    if SYNC['running']:
        return
    SYNC.update(running=True, msg='YouTube Analytics…', error='')
    try:
        end = time.strftime('%Y-%m-%d')
        q = {'ids': 'channel==MINE', 'startDate': '2020-01-01', 'endDate': end, 'dimensions': 'video', 'sort': '-views', 'maxResults': 200}
        rows = None
        for metrics in ('views,averageViewPercentage,averageViewDuration,subscribersGained,videoThumbnailImpressions,videoThumbnailImpressionsClickRate',
                        'views,averageViewPercentage,averageViewDuration,subscribersGained'):
            try:
                rows = parse_report(_gget(AN_URL, {**q, 'metrics': metrics}))
                break
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise
                continue
        if rows is None:
            raise RuntimeError('ANALYTICS_FAILED')
        V = {}
        for r in rows:
            V[r['video']] = {'views': int(r.get('views') or 0), 'avp': r.get('averageViewPercentage'), 'avd': r.get('averageViewDuration'),
                             'subs_gained': r.get('subscribersGained'), 'impr': r.get('videoThumbnailImpressions'), 'ctr': r.get('videoThumbnailImpressionsClickRate'),
                             'src': 'oauth'}
        ids = list(V)[:50]
        if ids:
            try:
                meta = _gget('https://www.googleapis.com/youtube/v3/videos', {'part': 'snippet,contentDetails', 'id': ','.join(ids), 'maxResults': 50})
                for it in meta.get('items') or []:
                    d = V.get(it['id'])
                    if d is not None:
                        d['title'] = (it.get('snippet') or {}).get('title') or ''
                        d['dur'] = _iso_dur((it.get('contentDetails') or {}).get('duration') or '')
                        d['kind'] = 'short' if d['dur'] and d['dur'] <= 180 else 'long'
                        try:
                            d['ts'] = time.mktime(time.strptime((it.get('snippet') or {}).get('publishedAt', '')[:19], '%Y-%m-%dT%H:%M:%S'))
                        except ValueError:
                            pass
            except Exception as e:
                log('videos meta', repr(e))
        for vid in ids[:25]:                                  # retention curve of the newest-ranked 25
            SYNC['msg'] = 'منحنی نگه‌داشت…'
            try:
                rr = parse_report(_gget(AN_URL, {'ids': 'channel==MINE', 'startDate': '2020-01-01', 'endDate': end, 'dimensions': 'elapsedVideoTimeRatio',
                                                 'metrics': 'audienceWatchRatio', 'filters': 'video==' + vid}))
                V[vid]['retention'] = [round(float(x.get('audienceWatchRatio') or 0), 3) for x in rr][::5]
            except Exception:
                pass
        _wj(os.path.join(home(), 'analytics.json'), {'src': 'oauth', 'at': time.time(), 'videos': V})
        SYNC['msg'] = '✅ %d ویدیو از YouTube Analytics' % len(V)
        SYNC['at'] = time.time()
        resolve()
    except Exception as e:
        SYNC['error'] = str(e)[:300]
        log('yt_sync', repr(e))
    finally:
        SYNC['running'] = False


def _iso_dur(s):
    m = re.match(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', s or '')
    if not m:
        return None
    d, h, mi, se = [int(x or 0) for x in m.groups()]
    return d * 86400 + h * 3600 + mi * 60 + se


# ================================================================ YouTube Studio CSV (no connection)
CSV_COLS = {
    'id': ('content', 'video id', 'محتوا', 'شناسه'), 'title': ('video title', 'title', 'عنوان'), 'pub': ('video publish time', 'publish', 'انتشار'),
    'dur': ('duration', 'مدت'), 'views': ('views', 'بازدید'), 'avp': ('average percentage viewed', 'درصد میانگین'),
    'avd': ('average view duration', 'مدت میانگین'), 'subs_gained': ('subscribers', 'مشترک'), 'impr': ('impressions', 'نمایش'),
    'ctr': ('click-through rate', 'نرخ کلیک'), 'stayed': ('stayed to watch', 'ماندند', 'viewed vs. swiped'),
}


def _hms(v):
    v = str(v or '').strip()
    if re.match(r'^\d+(:\d\d){1,2}$', v):
        s = 0
        for p in v.split(':'):
            s = s * 60 + int(p)
        return s
    try:
        return float(v.replace(',', ''))
    except ValueError:
        return None


def import_csv(raw, name=''):
    """YouTube Studio > Analytics > Advanced mode > export (zip or 'Table data.csv') -> analytics.json"""
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(raw))
        nm = next((n for n in z.namelist() if 'table' in n.lower() and n.lower().endswith('.csv')), None) or \
            next((n for n in z.namelist() if n.lower().endswith('.csv')), None)
        if not nm:
            return {'ok': False, 'err': 'nocsv'}
        raw = z.read(nm)
    txt = raw.decode('utf-8-sig', errors='replace')
    rd = list(csv.reader(io.StringIO(txt)))
    if len(rd) < 2:
        return {'ok': False, 'err': 'empty'}
    head = [h.strip().lower() for h in rd[0]]
    col = {}
    for k, keys in CSV_COLS.items():
        for i, h in enumerate(head):
            if any(x in h for x in keys) and i not in col.values():
                if k == 'subs_gained' and 'lost' in h:
                    continue
                if k == 'impr' and 'click' in h:
                    continue
                col[k] = i
                break
    if 'views' not in col or ('id' not in col and 'title' not in col):
        return {'ok': False, 'err': 'columns', 'head': rd[0][:12]}
    cur = _rj(os.path.join(home(), 'analytics.json'))
    V = cur.get('videos') or {}
    n = 0
    for r in rd[1:]:
        g = lambda k: r[col[k]].strip() if k in col and col[k] < len(r) else ''
        vid = g('id')
        if not vid or vid.lower() in ('total', 'جمع', 'مجموع'):
            continue
        if not re.match(r'^[\w-]{11}$', vid):
            vid = 'csv_' + hashlib.sha1(vid.encode()).hexdigest()[:10]
        d = V.get(vid) or {}
        d.update({'title': g('title') or d.get('title', ''), 'views': int(_hms(g('views')) or 0), 'src': 'csv'})
        for k in ('avp', 'avd', 'subs_gained', 'impr', 'ctr', 'stayed', 'dur'):
            if k in col and g(k):
                d[k] = _hms(g(k))
        if d.get('dur'):
            d['kind'] = 'short' if d['dur'] <= 180 else 'long'
        if g('pub'):
            for fm in ('%b %d, %Y', '%Y-%m-%d', '%d %b %Y', '%m/%d/%Y'):
                try:
                    d['ts'] = time.mktime(time.strptime(g('pub')[:12].strip(), fm))
                    d['age'] = int((time.time() - d['ts']) / 86400)
                    break
                except ValueError:
                    continue
        V[vid] = d
        n += 1
    _wj(os.path.join(home(), 'analytics.json'), {'src': 'csv', 'at': time.time(), 'name': name, 'videos': V})
    resolve()
    return {'ok': True, 'n': n}


# ================================================================ page data + HTTP
def sources():
    t = _rj(_tok_p())
    an = _rj(os.path.join(home(), 'analytics.json'))
    o = opts()
    try:
        rv = core('/api/refs', None, 6) or {}
    except Exception:
        rv = {}
    return {'oauth': {'client': bool(o['oauth_client_id']), 'connected': bool(t.get('access_token')), 'redirect': redirect_uri(), 'sync': SYNC},
            'analytics': {'src': an.get('src'), 'n': len(an.get('videos') or {}), 'at': an.get('at')}, 'refs': rv}


def page(pid=None):
    out = {'ok': True, 'opts': {k: (v if 'secret' not in k else bool(v)) for k, v in opts().items()}, 'src': sources(), 'acc': accuracy()}
    try:
        d = own()
        out['own'] = {'n': len(d['videos']), 'subs': d['subs'], 'channel': d['channel'],
                      'short_n': sum(1 for v in d['videos'] if v.get('kind') == 'short' and (v.get('age') or 0) >= 3)}
    except Exception:
        out['own'] = {'n': 0}
    if pid:
        try:
            pj, p = X['PJ']._load(pid)
            out['pid'] = pid
            out['pred'] = _rj(os.path.join(p, '10_export', '%s_predict.json' % pid.split('_', 1)[0])) or None
            L = _rj(_log_p(), {'items': []})
            it = next((x for x in L['items'] if x.get('pid') == pid), None)
            if it:
                out['link'] = {k: it.get(k) for k in ('video', 'linked', 'actual', 'hist')}
        except FileNotFoundError:
            pass
    return out


def get(p, q):
    if p == '/api/predict':
        return page(q.get('id') or X['active']())
    if p == '/api/predict/acc':
        return {'ok': True, **accuracy()}
    if p == '/api/predict/retention':                 # 1.3.0: retention doctor
        import retention as RET
        return RET.report(sys.modules[__name__])
    return None


def post(p, b):
    a = b.get('act')
    pid = b.get('id') or X['active']()
    try:
        if a == 'run':
            if not pid:
                return {'ok': False, 'err': 'noproject'}
            return predict_project(pid, b.get('ai'), b.get('stage') or '')
        if a == 'link':
            return link(pid, b.get('video') or '')
        if a == 'refresh':
            ch = resolve()
            m = retrain()
            return {'ok': True, 'changed': ch, 'model': m.get('kind')}
        if a == 'opts':
            cur = dict((X['cfg']() or {}).get('predict') or {})
            for k, v in (b.get('opts') or {}).items():
                if k in DEFAULTS and not (k == 'oauth_client_secret' and v is True):
                    cur[k] = type(DEFAULTS[k])(v) if not isinstance(DEFAULTS[k], str) else str(v).strip()
            X['save_cfg']({'predict': cur})
            return {'ok': True, **page(pid)}
        if a == 'oauth':
            return oauth_url()
        if a == 'disconnect':
            try:
                os.remove(_tok_p())
            except OSError:
                pass
            return {'ok': True}
        if a == 'sync':
            threading.Thread(target=yt_sync, daemon=True).start()
            return {'ok': True}
        if a == 'csv':
            raw = base64.b64decode(b.get('b64') or '')
            return import_csv(raw, b.get('name') or '')
        if a in ('ref_add', 'ref_del', 'ref_refresh'):
            path = {'ref_add': '/api/refs/add', 'ref_del': '/api/refs/del', 'ref_refresh': '/api/refs/refresh'}[a]
            r = core(path, {'url': b.get('url') or '', 'ch': b.get('ch') or '', 'hooks': b.get('hooks', 8)}, 20)
            _REF['rows'] = None
            return {'ok': not (r or {}).get('error'), 'refs': r, 'err': (r or {}).get('error')}
    except RuntimeError as e:
        return {'ok': False, 'err': str(e)}
    return {'ok': False, 'err': 'unknown'}
