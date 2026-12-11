"""Trilomo Studio 0.10.5 - trial and error until the best predicted result

Rounds (every variant is saved with its score; you can pick any of them later)
  1 hooks     several first lines (the channel's own writer) -> local hook features + one judge call for all -> the best K stay
  2 scripts   a script around each top hook -> predict -> critic (the judge's fixes) -> rewrite -> predict ... on the best one
  3 titles    title + thumbnail text variants -> scored (evidence, reference outliers, one judge call per round) -> again,
              seeded with the best so far
  4 edit      hook shot order, the 2-second caption word, rhythm (max shot length) -> scored locally (no quota) -> best applied
Stop        3 rounds without improvement (plateau), the time cap, or the free quota is used up -> 'paused' and it continues
            by itself the next (Pacific) day. The number of variants adapts to what is left of today's free quota.
Safety      once the voice of a project exists the script is never swapped automatically (new script variants are only offered);
            titles and the edit stay automatic until you pick something yourself.
"""
import sys
import os, re, json, math, time, copy, threading

X = {}
LOCK = threading.Lock()
RUNS = {}            # pid -> {'stop': bool, 'thread'}
DEFAULTS = {'on': True, 'minutes': 25, 'plateau': 3, 'max_hooks': 10, 'top_hooks': 3, 'script_rounds': 6, 'title_rounds': 3,
            'auto_resume': True, 'eps': 0.02}
STAGES = ['hooks', 'scripts', 'titles', 'edit']
FA = {'hooks': 'هوک', 'scripts': 'اسکریپت', 'titles': 'عنوان و متن تامبنیل', 'edit': 'تدوین'}
QUOTA_ERR = ('QUOTA', '429', 'CapReached', 'RESOURCE_EXHAUSTED')
ERR_FA = {'NO_GEMINI_KEY': 'کلید Gemini گذاشته نشده؛ «تنظیمات › کلیدها و کتابخانه».', 'NO_KEY': 'کلید Gemini گذاشته نشده؛ «تنظیمات › کلیدها و کتابخانه».',
          'NO_IDEA': 'نویسنده ایده‌ای پیشنهاد نداد.', 'NO_HOOKS': 'هیچ هوکی ساخته نشد.', 'NO_SCRIPT': 'هیچ اسکریپتی ساخته نشد.', 'no answer': 'هسته‌ی محتوا جواب نداد.'}


class Quota(RuntimeError):
    pass


class Stop(RuntimeError):
    pass


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('iterate', *a)


def opts():
    o = dict(DEFAULTS)
    o.update({k: v for k, v in ((X['cfg']() or {}).get('iterate') or {}).items() if k in DEFAULTS})
    return o


def core(path, data=None, timeout=15):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout, data)


def _pday(t=None):
    return time.strftime('%Y-%m-%d', time.gmtime((t or time.time()) - 8 * 3600))


def _quota_err(e):
    s = '%s %s' % (type(e).__name__, e)
    return any(q in s for q in QUOTA_ERR)


# ================================================================ run file
def _dir(pid):
    pj, p = X['PJ']._load(pid)
    d = os.path.join(p, '02_script', 'iterate')
    os.makedirs(d, exist_ok=True)
    return d


def _rp(pid):
    return os.path.join(_dir(pid), 'run.json')


def load(pid):
    try:
        r = json.load(open(_rp(pid), encoding='utf-8'))
    except Exception:
        r = {}
    r.setdefault('v', 1)
    r.setdefault('pid', pid)
    r.setdefault('status', 'idle')
    r.setdefault('stages', {})
    r.setdefault('history', [])
    r.setdefault('chosen', {})
    for k in STAGES:
        r['stages'].setdefault(k, {'variants': [], 'best': None, 'done': False, 'rounds': 0, 'plateau': 0})
    return r


def save(pid, r):
    r['updated'] = time.time()
    p = _rp(pid)
    tmp = p + '.%d.tmp' % threading.get_ident()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


# ================================================================ quota -> how many variants
def budget():
    """free AI requests we can still spend today on writing + judging (estimate; None = unknown)"""
    try:
        ri = core('/api/route/info', None, 8) or {}
    except Exception:
        return None
    cat = ri.get('catalog') or {}
    nk = max(1, int(ri.get('n_keys') or 0))
    if not ri.get('n_keys'):
        return 0
    by = (ri.get('usage') or {}).get('by_model') or {}
    left = None
    for t in ri.get('tasks') or []:
        if t.get('id') not in ('script', 'predict'):
            continue
        chain = t.get('chain') or t.get('default') or []
        free = sum(max(0, int((cat.get(m) or {}).get('rpd') or 0) * nk - int(by.get(m) or 0)) for m in chain if (cat.get(m) or {}).get('free', True))
        if t.get('cap'):
            free = min(free, max(0, int(t['cap']) - int(t.get('used_n') or 0)))
        left = free if left is None else min(left, free)
    return left


def plan(left, o=None):
    """variants per stage from the quota that is left"""
    o = o or opts()
    if left is None:
        left = 40
    return {'hooks': max(4, min(o['max_hooks'], left // 8 or 4)), 'top': 3 if left >= 60 else (2 if left >= 25 else 1),
            'script_rounds': max(1, min(o['script_rounds'], (left - 20) // 5 if left > 25 else 1)),
            'titles': 8 if left >= 20 else 5, 'title_rounds': max(1, min(o['title_rounds'], left // 15 or 1)), 'left': left}


# ================================================================ helpers
def _vid(st, kind):
    return '%s%d' % (kind[0], len(st['variants']) + 1)


def _add(r, kind, v):
    st = r['stages'][kind]
    v['id'] = _vid(st, kind)
    v['at'] = time.time()
    st['variants'].append(v)
    return v


def _best(st):
    vs = [v for v in st['variants'] if v.get('value') is not None]
    return max(vs, key=lambda v: v['value']) if vs else None


def _check(pid, r, t0, o):
    if RUNS.get(pid, {}).get('stop'):
        raise Stop('stopped')
    if time.time() - t0 > o['minutes'] * 60:
        raise Stop('time')


def _say(r, pid, say, msg):
    r['msg'] = msg
    save(pid, r)
    if say:
        try:
            say(msg)
        except Exception:
            pass


def _voice_done(pid):
    try:
        tl, _ = X['CUT'].X['AD'].timeline(pid)
        return bool(tl.get('voice'))
    except Exception:
        return False


def _short_pred(p):
    return {k: p.get(k) for k in ('lo', 'mid', 'hi', 'value', 'mult', 'conf')} | {'rubric': (p.get('rubric') or {}).get('overall'),
                                                                              'top': sorted(((k, v['x'], v['fa']) for k, v in (p.get('parts') or {}).items()), key=lambda x: -abs(x[1]))[:5]}


def _core_or_raise(path, body, timeout=900):
    r = core(path, body, timeout)
    if not isinstance(r, dict):
        raise RuntimeError('no answer')
    if r.get('error'):
        if _quota_err(RuntimeError(r['error'])):
            raise Quota(r['error'])
        raise RuntimeError(r['error'])
    return r


def _ai(fn, *a, **k):
    try:
        return fn(*a, **k)
    except RuntimeError as e:
        if _quota_err(e):
            raise Quota(str(e))
        raise


# ================================================================ stage 1: hooks
def st_hooks(pid, r, pl, say, o, t0):
    PRED = X['PRED']
    st = r['stages']['hooks']
    c = X['CUT'].ctx_of(pid)
    pj = c['pj']
    ctx = r.setdefault('ctx', {})
    if not ctx.get('topic'):
        if (c['script'] or '').strip():
            ctx.update(topic=c['title'], title=(c['res'].get('title_options') or [c['title']])[0], cat=c['res'].get('cat') or pj.get('cat') or '',
                       base_sid=c['sid'], base_ver=c['res'].get('active'), first=PRED.hook_of(c['res'], c['script'])['line'])
        elif (pj.get('topic') or '').strip():
            ctx.update(topic=pj['topic'].strip(), cat=pj.get('cat') or '')
        else:
            _say(r, pid, say, 'آزمون و خطا: انتخاب ایده…')
            ir = _core_or_raise('/api/write', {'step': 'ideas', 'fmt': c['fmt'], 'cat': pj.get('cat') or '', 'topic': '', 'opts': {'tier': 'fast'}}, 600)
            ideas = (ir.get('result') or {}).get('ideas') or []
            ideas.sort(key=lambda x: (-(x.get('score') or {}).get('x', 1.0), {'low': 0, 'medium': 1}.get(x.get('fact_risk'), 2)))
            if not ideas:
                raise RuntimeError('NO_IDEA')
            ctx.update(topic=ideas[0].get('title') or '', idea=ideas[0], cat=pj.get('cat') or '')
        ctx['fmt'] = c['fmt']
        save(pid, r)
    _check(pid, r, t0, o)
    _say(r, pid, say, 'آزمون و خطا: %d هوک…' % pl['hooks'])
    vr = _core_or_raise('/api/write/variants', {'kind': 'hooks', 'fmt': ctx['fmt'], 'n': pl['hooks'],
                                                'ctx': {'topic': ctx.get('topic'), 'idea': ctx.get('idea'), 'current_first_line': ctx.get('first') or ''}}, 300)
    hooks = [str(x.get('hook') or '').strip() for x in vr.get('items') or [] if str(x.get('hook') or '').strip()]
    if ctx.get('first'):
        hooks = [ctx['first']] + [h for h in hooks if h != ctx['first']]
    if not hooks:
        raise RuntimeError('NO_HOOKS')
    try:
        ranks = _ai(PRED.rank_texts, 'opening hook (first 1-2 seconds of a Short)', hooks, 'topic: %s' % ctx.get('topic'))
    except Quota:
        raise
    except RuntimeError as e:
        log('rank hooks', e)
        ranks = [(None, '')] * len(hooks)
    title = ctx.get('title') or ctx.get('topic') or ''
    for h, (s, why) in zip(hooks, ranks):
        f = PRED.hook_feats(h, title)
        local = (0.18 if f['gap'] else -0.12) + (0.08 if f['num'] else 0) + (0.06 if f['you'] else 0) + (0.1 if f['echo'] else 0) - (0.12 if f['hook_words'] > 14 else 0)
        val = local + (0.18 * (s - 6.0) if s is not None else 0)
        _add(r, 'hooks', {'text': h, 'value': round(val, 4), 'judge': s, 'why': why, 'feats': f, 'current': h == ctx.get('first')})
    st['rounds'] += 1
    st['best'] = _best(st)['id']
    st['done'] = True
    r['history'].append({'stage': 'hooks', 'round': st['rounds'], 'best': _best(st)['value'], 'n': len(hooks), 'at': time.time()})
    save(pid, r)


# ================================================================ stage 2: scripts
def _res_of_version(res, v):
    vs = res.get('versions') or []
    if v is None or not vs or v >= len(vs):
        return res
    return {**res, **vs[v]}


def _predict_res(res, r):
    p = X['PRED'].predict_text(res, {'fmt': r['ctx'].get('fmt')}, None)
    if p.get('ai_err') and _quota_err(RuntimeError(p['ai_err'])):
        raise Quota(p['ai_err'])
    return p


def st_scripts(pid, r, pl, say, o, t0):
    st = r['stages']['scripts']
    hs = sorted([v for v in r['stages']['hooks']['variants'] if v.get('value') is not None], key=lambda v: -v['value'])[:pl['top']]
    ctx = r['ctx']
    base_sid = ctx.get('base_sid')
    pj, _ = X['PJ']._load(pid)
    # (a) one script per top hook (only the hooks we have not written yet)
    done_hooks = {v.get('hook') for v in st['variants']}
    for h in hs:
        if h['text'] in done_hooks:
            continue
        _check(pid, r, t0, o)
        if base_sid is not None:
            if h.get('current'):
                s = X['PJ'].mv_script(base_sid) or {}
                res, sid, ver = (s.get('result') or {}), base_sid, (s.get('result') or {}).get('active')
            else:
                _say(r, pid, say, 'آزمون و خطا: بازنویسی با هوک «%s»…' % h['text'][:40])
                rr = _core_or_raise('/api/write/rewrite', {'id': base_sid, 'label': 'هوک ' + h['id'], 'opts': {'tier': 'fast'}, 'instructions': [
                    'Replace the opening line with exactly this line (narrator): "%s". Adjust only the next one or two lines so it flows; keep every fact, '
                    'the Lumo cameos, the tone and the ending.' % h['text']]})
                res, sid = rr['result'], base_sid
                ver = res.get('active')
        else:
            _say(r, pid, say, 'آزمون و خطا: اسکریپت دور هوک «%s»… (یکی دو دقیقه)' % h['text'][:40])
            body = {'fmt': ctx.get('fmt'), 'cat': ctx.get('cat') or '', 'format': pj.get('sformat') or '', 'topic': ctx.get('topic') if not ctx.get('idea') else '',
                    'notes': 'OPEN THE SCRIPT WITH THIS EXACT FIRST LINE (narrator): "%s"' % h['text'], 'opts': {'tier': 'fast'}}
            if ctx.get('idea'):
                body['idea'] = ctx['idea']
            rr = _core_or_raise('/api/write', body)
            res, sid, ver = rr.get('result') or {}, rr['id'], None
        _check(pid, r, t0, o)
        p = _predict_res(_res_of_version(res, ver), r)
        _add(r, 'scripts', {'hook': h['text'], 'hook_id': h['id'], 'sid': sid, 'ver': ver, 'title': (res.get('title_options') or [''])[0],
                            'value': p['value'], 'pred': _short_pred(p), 'fixes': (p.get('rubric') or {}).get('fixes_en') or [],
                            'hook_fix': (p.get('rubric') or {}).get('hook_fix_en') or '', 'critique': (p.get('rubric') or {}).get('critique_fa') or [], 'round': 0})
        save(pid, r)
    if not st['variants']:
        raise RuntimeError('NO_SCRIPT')
    # (b) predict -> critic -> rewrite on the best one, until it stops improving
    best = _best(st)
    while st['plateau'] < o['plateau'] and st['rounds'] < pl['script_rounds']:
        _check(pid, r, t0, o)
        ins = list(best.get('fixes') or [])[:4]
        if best.get('hook_fix') and st['plateau'] == 0:
            ins.append('Consider this stronger first line if it stays true: "%s"' % best['hook_fix'])
        if not ins:
            break
        st['rounds'] += 1
        _say(r, pid, say, 'آزمون و خطا: دور %d بازنویسی (نقد ← بازنویسی ← پیش‌بینی)…' % st['rounds'])
        rr = _core_or_raise('/api/write/rewrite', {'id': best['sid'], 'instructions': ins, 'label': 'نقد %d' % st['rounds'], 'opts': {'tier': 'fast'}})
        res = rr['result']
        p = _predict_res(res, r)
        v = _add(r, 'scripts', {'hook': best['hook'], 'hook_id': best.get('hook_id'), 'sid': best['sid'], 'ver': res.get('active'),
                                'title': (res.get('title_options') or [''])[0], 'value': p['value'], 'pred': _short_pred(p), 'parent': best['id'],
                                'applied': ins, 'fixes': (p.get('rubric') or {}).get('fixes_en') or [], 'hook_fix': (p.get('rubric') or {}).get('hook_fix_en') or '',
                                'critique': (p.get('rubric') or {}).get('critique_fa') or [], 'round': st['rounds']})
        improved = v['value'] > best['value'] + o['eps']
        r['history'].append({'stage': 'scripts', 'round': st['rounds'], 'best': max(v['value'], best['value']), 'value': v['value'], 'improved': improved, 'at': time.time()})
        if improved:
            best = v
            st['plateau'] = 0
        else:
            st['plateau'] += 1
        save(pid, r)
    st['best'] = _best(st)['id']
    st['done'] = True
    r['stop_reason'] = 'plateau' if st['plateau'] >= o['plateau'] else r.get('stop_reason')
    save(pid, r)
    _restore_base(pid, r)


def _restore_base(pid, r):
    """rewrites of an existing script add versions to it (and make the newest active): when the voice already exists the
    project must keep the version it was voiced with"""
    ctx = r.get('ctx') or {}
    if ctx.get('base_sid') is not None and ctx.get('base_ver') is not None and _voice_done(pid) and (r['chosen'].get('scripts') or {}).get('by') != 'user':
        try:
            core('/api/write/version', {'id': ctx['base_sid'], 'v': ctx['base_ver']}, 30)
        except Exception as e:
            log('restore', e)


def apply_script(pid, v, force=False):
    """link the project to this script version (never after the voice exists unless you pick it yourself)"""
    if _voice_done(pid) and not force:
        return False
    if v.get('ver') is not None:
        try:
            core('/api/write/version', {'id': v['sid'], 'v': v['ver']}, 30)
        except Exception as e:
            log('version', e)
    s = X['PJ'].mv_script(v['sid']) or {}
    txt = (s.get('result') or {}).get('script') or ''
    pj, p = X['PJ']._load(pid)
    if txt:
        try:
            with open(os.path.join(p, '02_script', 'script.txt'), 'w', encoding='utf-8') as f:
                f.write(txt)
        except OSError:
            pass
    X['PJ'].mv_data(force=True)
    X['PJ'].link(pid, v['sid'])
    if v.get('title') and (pj.get('title') in ('', None, 'ویدیوی تازه', 'ویدیوی خودکار') or pj.get('auto_title')):
        X['PJ'].update(pid, {'title': v['title'][:90]})
    return True


# ================================================================ stage 3: titles + thumbnail text
def st_titles(pid, r, pl, say, o, t0):
    PRED = X['PRED']
    st = r['stages']['titles']
    c = X['CUT'].ctx_of(pid)
    res = c['res']
    if not (c['script'] or '').strip():
        st['done'] = True
        return
    hook = PRED.hook_of(res, c['script'])['line']
    cur_title = c['pj'].get('title') or (res.get('title_options') or [''])[0]
    if not st['variants']:
        for t in list(dict.fromkeys([cur_title] + list(res.get('title_options') or [])))[:4]:
            if t:
                f = PRED.features(res, {'title': t, 'fmt': c['fmt'], 'thumb': c['pj'].get('thumb_text') or ''})
                pt = PRED.parts_of(f)
                val = sum(pt[k]['x'] for k in ('title', 'sat', 'echo', 'sim') if k in pt)
                _add(r, 'titles', {'title': t, 'thumb': c['pj'].get('thumb_text') or '', 'value': round(val, 4), 'judge': None, 'round': 0,
                                   'why': 'عنوان فعلی' if t == cur_title else 'گزینه‌ی نویسنده', 'current': t == cur_title})
    best = _best(st)
    while st['plateau'] < o['plateau'] and st['rounds'] < pl['title_rounds']:
        _check(pid, r, t0, o)
        st['rounds'] += 1
        _say(r, pid, say, 'آزمون و خطا: عنوان و متن تامبنیل، دور %d…' % st['rounds'])
        vr = _core_or_raise('/api/write/variants', {'kind': 'titles', 'fmt': c['fmt'], 'n': pl['titles'], 'ctx': {
            'fmt': c['fmt'], 'hook': hook, 'script': (c['script'] or '')[:3500], 'beat_this': best and {'title': best['title'], 'thumb': best.get('thumb')},
            'tried': [v['title'] for v in st['variants']][-20:]}}, 300)
        items = [x for x in vr.get('items') or [] if str(x.get('title') or '').strip()]
        if not items:
            break
        pairs = ['%s  ||  thumbnail: %s' % (x['title'], x.get('thumb') or '') for x in items]
        try:
            ranks = _ai(PRED.rank_texts, 'YouTube Short title + thumbnail text pair', pairs, 'first line of the video: %s' % hook)
        except Quota:
            raise
        except RuntimeError as e:
            log('rank titles', e)
            ranks = [(None, '')] * len(items)
        rbest = None
        for x, (s, why) in zip(items, ranks):
            f = PRED.features(res, {'title': x['title'], 'fmt': c['fmt'], 'thumb': x.get('thumb') or ''})
            pt = PRED.parts_of(f)
            val = sum(pt[k]['x'] for k in ('title', 'sat', 'echo', 'sim') if k in pt) + (0.15 * (s - 6.0) if s is not None else 0)
            v = _add(r, 'titles', {'title': x['title'].strip()[:100], 'thumb': str(x.get('thumb') or '').strip()[:40], 'angle': x.get('angle') or '',
                                   'value': round(val, 4), 'judge': s, 'why': why, 'round': st['rounds']})
            rbest = v if (rbest is None or v['value'] > rbest['value']) else rbest
        improved = best is None or rbest['value'] > best['value'] + o['eps']
        r['history'].append({'stage': 'titles', 'round': st['rounds'], 'best': max(rbest['value'], best['value'] if best else -9), 'value': rbest['value'],
                             'improved': improved, 'at': time.time()})
        if improved:
            best, st['plateau'] = rbest, 0
        else:
            st['plateau'] += 1
        save(pid, r)
    if _best(st):
        st['best'] = _best(st)['id']
    st['done'] = True
    save(pid, r)


def apply_title(pid, v):
    X['PJ'].update(pid, {'title': v['title'][:90], 'thumb_text': v.get('thumb') or ''})
    try:
        X['PJ'].note(pid, '🧪 عنوان انتخاب‌شده در آزمون و خطا: «%s»' % v['title'][:80])
    except Exception:
        pass
    return True


# ================================================================ stage 4: edit variants (local, no quota)
PUNCH_STOP = set('the a an of to in on and or is are was it this that for with as at by be you i we they he she my your our'.split())


def _punch(w, title):
    wl = re.sub(r'[^a-z0-9]', '', (w or '').lower())
    if not wl or wl in PUNCH_STOP:
        return -0.05
    s = 0.0
    if re.match(r'^\d', wl) or re.match(X['PRED'].NUMW, wl):
        s += 0.08
    if re.match(X['PRED'].GAP, wl):
        s += 0.06
    if wl in set(X['PRED'].toks(title)):
        s += 0.05
    s += min(0.04, 0.006 * len(wl))
    return s


def edit_variants(pid, edl):
    """-> [spec] with a local value; spec = {'hook': j, 'cap': word index, 'max': seconds}"""
    QA, PRED = X['QA'], X['PRED']
    try:
        badges = QA.board_badges(pid)
    except Exception:
        badges = {}
    shots = edl.get('shots') or []
    if not shots:
        return []
    hook_n = min(len(shots), int((QA.opts() or {}).get('hook_shots', 3)))
    hook_win = [i for i in range(hook_n) if not shots[i].get('lock') and shots[i].get('src')]

    def qa_of(s):
        k = re.sub(r'\D', '', str(s.get('key') or ''))
        b = badges.get(k.zfill(2)) if k else None
        return (b or {}).get('score')
    words = [(i, w) for i, w in enumerate((edl.get('cap') or {}).get('words') or []) if w.get('t', 9) < 2.0]
    title = edl.get('title') or ''
    cands_hook = [0] + [j for j in hook_win if j != 0] if 0 in hook_win or not hook_win else [0]
    cands_cap = sorted(words, key=lambda iw: -_punch(iw[1]['w'], title))[:3] or [(None, None)]
    dur = max((s['end'] for s in shots), default=0) or 1
    out = []
    for j in cands_hook:
        q = qa_of(shots[j]) if j < len(shots) else None
        for ci, w in cands_cap:
            for mx in (3.5, 2.8, 2.2):
                n = sum(int((s['end'] - s['start']) // mx) + 1 if (s['end'] - s['start']) > mx and not s.get('lock') else 1 for s in shots)
                cpm = n / (dur / 60.0)
                same = (n - len(shots)) / max(1, n)
                val = (0.04 * ((q or 7.0) - 7.0)) + (_punch(w['w'], title) if w else 0) - 0.01 * abs(cpm - 20.6) - (0.05 if same > 0.5 else 0) - (0.15 if cpm < 15 else 0)
                out.append({'hook': j, 'cap': ci, 'word': w['w'] if w else '', 'max': mx, 'cpm': round(cpm, 1), 'img_q': q, 'value': round(val, 4),
                            'why': 'شات اول: %s · کپشن ۲ ثانیه: %s · ریتم %.0f کات در دقیقه' % (str(j + 1), (w or {}).get('w') or '-', cpm)})
    return out


def apply_edit(pid, spec):
    CUT = X['CUT']
    base_p = os.path.join(_dir(pid), 'edl_base.json')
    cur, _ = CUT.load(pid, seed_if_missing=False)
    if not cur:
        return False
    try:
        base = json.load(open(base_p, encoding='utf-8'))
    except Exception:
        base = copy.deepcopy(cur)
    e = copy.deepcopy(base)
    j = int(spec.get('hook') or 0)
    if j and j < len(e['shots']):
        a, b = e['shots'][0], e['shots'][j]
        for k in ('src', 'key', 'subject', 'plate', 'line', 'caption'):
            a[k], b[k] = b.get(k), a.get(k)
        a['note'] = 'آزمون و خطا: بهترین تصویر هوک اول آمد'
    if spec.get('cap') is not None:
        ws = (e.get('cap') or {}).get('words') or []
        for i, w in enumerate(ws):
            if w.get('t', 9) < 2.0:
                w['em'] = (i == spec['cap'])
        e['cap']['hook_word'] = spec.get('word') or ''
    CUT._split_long(e, float(spec.get('max') or 3.5))
    e['rev'] = cur.get('rev')
    e['iter'] = {k: spec.get(k) for k in ('hook', 'cap', 'word', 'max')}
    CUT.save(pid, e, note='iterate')
    return True


def st_edit(pid, r, pl, say, o, t0):
    CUT = X['CUT']
    st = r['stages']['edit']
    edl, _ = CUT.load(pid, seed_if_missing=False)
    if not edl or not edl.get('shots'):
        return                                      # not edited yet: this stage runs after directing
    base_p = os.path.join(_dir(pid), 'edl_base.json')
    if not os.path.isfile(base_p) or (edl.get('dir') or {}).get('at', 0) > (json.load(open(base_p, encoding='utf-8')).get('dir') or {}).get('at', 0):
        with open(base_p, 'w', encoding='utf-8') as f:
            json.dump(edl, f, ensure_ascii=False)
        st['variants'] = []
    _say(r, pid, say, 'آزمون و خطا: گزینه‌های تدوین (ترتیب شات هوک، کپشن ۲ ثانیه، ریتم)…')
    vs = edit_variants(pid, edl)
    st['variants'] = []
    for v in sorted(vs, key=lambda v: -v['value'])[:24]:
        _add(r, 'edit', v)
    st['rounds'] += 1
    st['done'] = True
    if _best(st):
        st['best'] = _best(st)['id']
        r['history'].append({'stage': 'edit', 'round': st['rounds'], 'best': _best(st)['value'], 'n': len(vs), 'at': time.time()})
    save(pid, r)


# ================================================================ the run
def run(pid, stages=None, say=None, auto_apply=True):
    """synchronous; returns the run record. stages default: all that are not done."""
    o = opts()
    t0 = time.time()
    with LOCK:
        if RUNS.get(pid, {}).get('busy'):
            return load(pid)
        RUNS[pid] = {'stop': False, 'busy': True}
    r = load(pid)
    try:
        want = [s for s in (stages or STAGES) if s in STAGES]
        r.update(status='running', started=r.get('started') or t0, stop_reason='', resume_day='', stages_wanted=want)
        save(pid, r)
        left = budget()
        pl = plan(left, o)
        r['plan'] = pl
        for k in want:
            st = r['stages'][k]
            if st['done'] and k != 'edit':
                continue
            if k == 'scripts' and _voice_done(pid) and r['chosen'].get('scripts') is None and not r.get('ctx', {}).get('base_sid'):
                st['done'] = True
                continue
            {'hooks': st_hooks, 'scripts': st_scripts, 'titles': st_titles, 'edit': st_edit}[k](pid, r, pl, say, o, t0)
            if auto_apply and st.get('best'):
                v = next((x for x in st['variants'] if x['id'] == st['best']), None)
                if v and r['chosen'].get(k) is None or (v and r['chosen'].get(k, {}).get('by') == 'auto'):
                    ok = {'scripts': lambda: apply_script(pid, v), 'titles': lambda: apply_title(pid, v),
                          'edit': lambda: apply_edit(pid, v), 'hooks': lambda: True}[k]()
                    if ok:
                        r['chosen'][k] = {'id': v['id'], 'by': 'auto', 'at': time.time()}
                        save(pid, r)
        r['status'] = 'done'
        r['stop_reason'] = r.get('stop_reason') or 'plateau'
        r['msg'] = 'آزمون و خطا تمام شد'
    except Quota as e:
        r['status'] = 'paused'
        r['stop_reason'] = 'quota'
        r['resume_day'] = _pday(time.time() + 86400)
        r['msg'] = 'سهمیه‌ی رایگان امروز تمام شد؛ فردا خودش ادامه می‌دهد (بهترین نسخه تا الان انتخاب شد).'
        log('quota', e)
        _apply_best_so_far(pid, r, auto_apply)
    except Stop as e:
        r['status'] = 'done' if str(e) == 'time' else 'stopped'
        r['stop_reason'] = str(e)
        r['msg'] = 'سقف زمان رسید؛ بهترین نسخه تا الان انتخاب شد.' if str(e) == 'time' else 'متوقف شد.'
        _apply_best_so_far(pid, r, auto_apply)
    except Exception as e:
        r['status'] = 'error'
        r['msg'] = 'خطا: %s' % (ERR_FA.get(str(e)) or (sys.modules['ai'].err_fa(e) if 'ai' in sys.modules and sys.modules['ai'].NET_RX.search(str(e)) else str(e)[:200]))
        log('run failed', repr(e))
        _apply_best_so_far(pid, r, auto_apply)
    finally:
        try:
            _restore_base(pid, r)
        except Exception:
            pass
        r['elapsed'] = round(time.time() - t0, 1)
        save(pid, r)
        RUNS.get(pid, {}).update(busy=False)
    return r


def _apply_best_so_far(pid, r, auto_apply):
    if not auto_apply:
        return
    for k in ('scripts', 'titles'):
        st = r['stages'][k]
        b = _best(st)
        if b and (r['chosen'].get(k) is None or r['chosen'][k].get('by') == 'auto') and (r['chosen'].get(k) or {}).get('id') != b['id']:
            try:
                ok = apply_script(pid, b) if k == 'scripts' else apply_title(pid, b)
                if ok:
                    st['best'] = b['id']
                    r['chosen'][k] = {'id': b['id'], 'by': 'auto', 'at': time.time()}
            except Exception as e:
                log('apply best', k, e)


def start(pid, stages=None):
    r = load(pid)
    if RUNS.get(pid, {}).get('busy'):
        return {'ok': False, 'err': 'busy'}
    if stages and 'restart' in stages:
        for k in STAGES:
            r['stages'][k].update(done=False, rounds=0, plateau=0)
        save(pid, r)
        stages = [s for s in stages if s != 'restart'] or None
    else:
        for k in (stages or []):                      # asked again: one more series of rounds
            if k in r['stages']:
                r['stages'][k].update(done=False, plateau=0, rounds=0 if k != 'hooks' else r['stages'][k]['rounds'])
        save(pid, r)
    threading.Thread(target=run, args=(pid, stages, None, True), daemon=True).start()
    time.sleep(0.2)
    return {'ok': True}


def stop(pid):
    RUNS.setdefault(pid, {})['stop'] = True
    return {'ok': True}


def pick(pid, kind, vid):
    r = load(pid)
    st = r['stages'].get(kind)
    v = next((x for x in (st or {}).get('variants') or [] if x['id'] == vid), None)
    if not v:
        return {'ok': False, 'err': 'novariant'}
    if kind == 'hooks':
        ok = True
    elif kind == 'scripts':
        ok = apply_script(pid, v, force=True)
    elif kind == 'titles':
        ok = apply_title(pid, v)
    else:
        ok = apply_edit(pid, v)
    if ok:
        r['chosen'][kind] = {'id': vid, 'by': 'user', 'at': time.time()}
        save(pid, r)
    return {'ok': bool(ok)}


# ================================================================ autopilot hooks + next-day resume
def enabled():
    return bool(opts()['on'])


def auto_script(pid, say):
    """full-auto script station: hooks -> scripts (-> titles). Returns True when a script was produced and linked."""
    r = run(pid, ['hooks', 'scripts', 'titles'], say, True)
    return r['chosen'].get('scripts') is not None or bool(_best(r['stages']['scripts']))


def auto_edit(pid, say):
    return run(pid, ['edit'], say, True)


def start_ticker():
    if X.get('ticker'):
        return
    X['ticker'] = True

    def loop():
        while True:
            time.sleep(1800)
            try:
                if not opts()['auto_resume']:
                    continue
                for pid in X['PJ'].list_ids():
                    try:
                        r = load(pid)
                    except Exception:
                        continue
                    if r.get('status') == 'paused' and r.get('resume_day') and _pday() >= r['resume_day'] and not RUNS.get(pid, {}).get('busy'):
                        log('resume', pid)
                        run(pid, r.get('stages_wanted') or None, None, True)
            except Exception as e:
                log('ticker', repr(e))
    threading.Thread(target=loop, daemon=True).start()


# ================================================================ HTTP
def page(pid):
    if not pid:
        return {'ok': False, 'err': 'noproject'}
    r = load(pid)
    r['busy'] = bool(RUNS.get(pid, {}).get('busy'))
    r['opts'] = opts()
    try:
        r['budget'] = budget()
    except Exception:
        r['budget'] = None
    r['plan_now'] = plan(r['budget'])
    return {'ok': True, **r}


def get(p, q):
    if p == '/api/iterate':
        try:
            return page(q.get('id') or X['active']())
        except FileNotFoundError:
            return {'ok': False, 'err': 'noproject'}
    return None


def post(p, b):
    pid = b.get('id') or X['active']()
    a = b.get('act')
    if a == 'opts':
        cur = dict((X['cfg']() or {}).get('iterate') or {})
        for k, v in (b.get('opts') or {}).items():
            if k in DEFAULTS:
                cur[k] = type(DEFAULTS[k])(v)
        X['save_cfg']({'iterate': cur})
        return {'ok': True, 'opts': opts()}
    if not pid:
        return {'ok': False, 'err': 'noproject'}
    try:
        if a == 'start':
            return start(pid, b.get('stages'))
        if a == 'stop':
            return stop(pid)
        if a == 'pick':
            return pick(pid, b.get('kind') or '', b.get('vid') or '')
    except FileNotFoundError:
        return {'ok': False, 'err': 'noproject'}
    return {'ok': False, 'err': 'unknown'}
