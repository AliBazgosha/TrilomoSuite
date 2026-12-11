"""MemeVault v11 — packages 2-4 helpers (no UI, no network of their own).

preflight(...)        ✅ pre-upload check of a rough cut against the top-12 medians + Shorts safe zone + facts
upload_text(...)      🚀 the final upload.txt (titles, description, sources, credits, hashtags, pinned comment, AI disclosure)
stats_*               📈 channel stats from yt-dlp (keyless), daily snapshots, milestones
learn(...)            🎓 what works on YOUR channel, after ~15 videos
"""
import json, os, re, time, statistics as S

TOP = {'words': 175, 'secs': 48, 'wpm': 220, 'cuts': 20.6}  # medians of the top-12 model channels (research/evidence.json)
SAFE = {'cap_y': 0.62, 'cap_chars': 14}  # caption centre at 62 % height; > ~14 chars at 64 px runs into the right-hand buttons
MILESTONES = [100, 500, 1000, 5000, 10000, 25000, 50000, 100000, 250000, 500000, 1000000]


def _srt_first(path):
    try:
        t = open(path, encoding='utf-8').read()
    except Exception:
        return None, []
    cues = re.findall(r'(\d\d):(\d\d):(\d\d)[,.](\d{3}) -->[^\n]*\n(.+?)(?:\n\n|\Z)', t, re.S)
    if not cues:
        return None, []
    h, m, s, ms, _ = cues[0]
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000, [c[4].strip() for c in cues]


def _c(cid, ok, t, v='', tip=''):
    return {'id': cid, 'ok': ok, 't': t, 'v': v, 'tip': tip}


def preflight(sb, edit, src=None, ep_dir='', fmt='short', phase='P0', title=None, title_score=None, factjury=None):
    """-> {'checks':[{id,ok:'ok'|'warn'|'bad'|'info',t,v,tip}], 'score':0-100, 'bad':n, 'warn':n}"""
    C = []; I = (edit or {}).get('info') or {}; shots = (edit or {}).get('shots') or []
    long = fmt == 'long'
    if not edit:
        return {'checks': [_c('noedit', 'bad', 'هنوز تدوین اولیه ساخته نشده', '', 'اول «🎞 ساخت تدوین اولیه» را بزن')], 'score': 0, 'bad': 1, 'warn': 0}
    d = float(I.get('dur') or 0)
    if not long:
        ok = 'ok' if 42 <= d <= 62 else ('warn' if 30 <= d <= 90 else 'bad')
        C.append(_c('dur', ok, 'طول ویدیو', f'{d:.1f} ث', 'هدف ۴۵ تا ۶۰ ثانیه (میانه‌ی برترها ۴۸ ث). شورت تا ۳ دقیقه مجاز است ولی بالای ۶۰ ث نگه‌داشتن سخت‌تر است.'))
    else:
        ok = 'ok' if 7 * 60 <= d <= 13 * 60 else 'warn'
        C.append(_c('dur', ok, 'طول ویدیو', f'{d / 60:.1f} دقیقه', 'هدف ۸ تا ۱۲ دقیقه'))
    w = I.get('wpm') or 0
    lo, hi = (160, 245) if not long else (130, 185)
    C.append(_c('wpm', 'ok' if lo <= w <= hi else 'warn', 'سرعت گفتار', f'{w} کلمه/دقیقه', f'برترها حدود {TOP["wpm"] if not long else 155}. کندتر = ریزش؛ تندتر = نامفهوم.'))
    cpm = float(I.get('cuts_per_min') or 0)
    if not long:
        C.append(_c('cuts', 'ok' if cpm >= 15 else ('warn' if cpm >= 10 else 'bad'), 'ریتم کات', f'{cpm} کات/دقیقه',
                    f'برترها حدود {TOP["cuts"]}. اگر کم است در Premiere شات‌های بلند را با زوم/برش دوم بشکن.'))
    if shots:
        f1 = float(shots[0].get('end') or 0) - float(shots[0].get('start') or 0)
        C.append(_c('hook', 'ok' if f1 <= 3.2 else 'warn', 'قلاب: اولین کات', f'{f1:.1f} ث',
                    'اولین تصویر باید زیر ۳ ثانیه عوض شود؛ ۳ ثانیه‌ی اول تعیین می‌کند ویدیو رد شود یا نه.'))
    t0, caps = _srt_first(os.path.join(ep_dir, 'captions.srt')) if ep_dir else (None, [])
    if t0 is not None:
        C.append(_c('cap0', 'ok' if t0 <= 1.5 else 'warn', 'اولین زیرنویس', f'{t0:.1f} ث', 'اولین کلمه‌ی درشت در ۱٫۵ ثانیه‌ی اول بیاید.'))
    if caps:
        longc = [c for c in caps if len(c) > SAFE['cap_chars']]
        C.append(_c('safe', 'ok' if not longc else 'warn', 'زیرنویس در منطقه‌ی امن', f'{len(caps)} زیرنویس' + (f' · {len(longc)} بلند' if longc else ''),
                    'در Premiere زیرنویس را وسط و حدود ۶۰ تا ۶۵٪ ارتفاع بگذار (نه پایین: عنوان و نام کانال آنجاست؛ نه سمت راست: دکمه‌های لایک). '
                    + (('بلندها: ' + '، '.join(longc[:4])) if longc else '')))
    lufs = I.get('lufs_out')
    if lufs is not None:
        C.append(_c('loud', 'ok' if -15.2 <= float(lufs) <= -12.8 else 'warn', 'بلندی صدا', f'{lufs} LUFS · پیک {I.get("peak")} dB', 'هدف −14 LUFS و پیک زیر −1 dB'))
    miss = [s['n'] for s in shots if str(s.get('img', '')).startswith('_missing')]
    C.append(_c('img', 'ok' if not miss else 'bad', 'عکس همه‌ی شات‌ها', 'کامل' if not miss else 'جای‌خالی: ' + ', '.join(str(x) for x in miss),
                'کارت جای‌خالی نباید در خروجی بماند.'))
    low = [s['n'] for s in shots if float(s.get('score') or 0) < 0.8]
    C.append(_c('voice', 'ok' if not low else 'warn', 'صدا با متن یکی است', 'همه ≥۸۰٪' if not low else 'شات‌های ' + ', '.join(str(x) for x in low),
                'Whisper این شات‌ها را کامل نشنید؛ گوش کن.'))
    script = (src or {}).get('script') or ''
    if script and not long:
        n = len(re.findall(r'(?m)^\s*LUMO\s*:', script))
        if phase == 'P2b':
            C.append(_c('lumo', 'ok' if n == 0 else 'bad', 'لومو (فاز قاب خالی)', f'{n} حضور', 'در این فاز لومو نباید بیاید.'))
        else:
            C.append(_c('lumo', 'ok' if 1 <= n <= 3 else 'warn', 'حضور لومو', f'{n} بار', 'قانون: ۲ تا ۳ بار، نه در ۳ ثانیه‌ی اول.'))
    if title:
        x = (title_score or {}).get('x'); n = len(re.sub(r'#\S+', '', title).strip())
        ok = 'ok' if 28 <= n <= 50 and '#' not in title else 'warn'
        C.append(_c('title', ok, 'عنوان', f'«{title}» · {n} حرف' + (f' · 📈×{x}' if x else ''),
                    'بهترین طول ۳۰ تا ۴۵ حرف؛ هشتگ در عنوان بازدید را کم می‌کند (×۰٫۹۰).'))
    cl = (src or {}).get('claims') or []
    if src:
        badc = [c for c in cl if c.get('status') in ('unsupported', 'contradicted')]
        C.append(_c('facts', 'ok' if not badc else 'bad', 'فکت‌چک نویسنده', f'{len(cl) - len(badc)}/{len(cl)} تأیید' if cl else 'ادعایی ثبت نشده',
                    '; '.join(c.get('claim', '')[:80] for c in badc[:3])))
    if factjury:
        b = [f for f in factjury.get('flags') or [] if f.get('level') == 'bad']; m = [f for f in factjury.get('flags') or [] if f.get('level') != 'bad']
        C.append(_c('jury', 'bad' if b else ('warn' if m else 'ok'), 'داوری فکت چندمدلی', f'{len(b)} مشکل قطعی · {len(m)} مشکوک' if (b or m) else 'بدون مشکل',
                    'در نتیجه‌ی اسکریپت، کارت «🔎 داوری فکت» را ببین.'))
    elif src:
        C.append(_c('jury', 'info', 'داوری فکت چندمدلی', 'انجام نشده', 'اختیاری: در نتیجه‌ی اسکریپت «🔎 داوری فکت» را بزن.'))
    C.append(_c('ai', 'info', 'افشای محتوای مصنوعی', 'Altered or synthetic content → Yes',
                'صدای کلون + تصاویر واقع‌نما با هوش مصنوعی. از ۱۶ جولای ۲۰۲۶ اعلام نکردن ممکن است درآمد را قطع کند. در YouTube Studio › Details › Altered content بزن Yes.'))
    nb = sum(1 for c in C if c['ok'] == 'bad'); nw = sum(1 for c in C if c['ok'] == 'warn'); tot = sum(1 for c in C if c['ok'] != 'info')
    score = round(100 * (tot - nb - 0.5 * nw) / max(1, tot))
    return {'checks': C, 'score': max(0, score), 'bad': nb, 'warn': nw, 'at': time.time()}


AI_DISCLOSURE = 'Narration uses an AI voice clone of the creator; images are AI-generated (Google Flow) and edited by hand.'


def upload_text(p, title_scores=None, sources=(), credits='', fmt='short', checks=None):
    """p = upload_pack JSON (+ 'title' chosen) -> (plain text for upload.txt, description string)"""
    hs = ' '.join(h if h.startswith('#') else '#' + h for h in (p.get('hashtags') or [])[:3])
    desc = [p.get('description', '').strip(), '']
    if sources:
        desc += ['Sources:'] + [f"- {s['title']}: {s['url']}" for s in sources] + ['']
    if credits:
        desc += [credits.strip(), '']
    desc += [AI_DISCLOSURE + (' Facts checked against the sources above.' if sources else '')]
    if hs:
        desc += ['', hs]
    D = '\n'.join(desc).strip()
    ts = {t['t']: t for t in (title_scores or [])}
    T = ['=== TITLE (pick one) ==='] + [f"{t}   [{len(t)} chars{(' · x' + str(ts[t]['x'])) if t in ts else ''}]" for t in p.get('titles') or []]
    T += ['', '=== DESCRIPTION ===', D, '', '=== TAGS ===', ', '.join(p.get('tags') or []), '',
          '=== PINNED COMMENT ===', p.get('pinned_comment', '')] + [f'(alt) {x}' for x in p.get('pinned_alt') or []]
    if fmt == 'long' and p.get('thumb_text'):
        T += ['', '=== THUMBNAIL TEXT ===', p['thumb_text']]
    T += ['', '=== YOUTUBE STUDIO CHECKLIST ===', '[ ] Altered or synthetic content: YES', '[ ] Made for kids: NO', '[ ] Pin the comment above right after publishing',
          '[ ] Shorts: no end screen / cards needed' if fmt != 'long' else '[ ] End screen + 1 card to a related video']
    if checks:
        bad = [c for c in checks.get('checks', []) if c['ok'] in ('bad', 'warn')]
        if bad:
            T += ['', '=== PRE-UPLOAD CHECK: still open ==='] + [f"[{'!!' if c['ok'] == 'bad' else ' !'}] {c['t']}: {c['v']}" for c in bad]
    return '\n'.join(T) + '\n', D


# ------------------------------------------------------------------ 📈 channel stats (keyless, via yt-dlp)
def norm_channel(url):
    u = (url or '').strip()
    if not u:
        return ''
    if u.startswith('@'):
        u = 'https://www.youtube.com/' + u
    if not u.startswith('http'):
        u = 'https://www.youtube.com/@' + u.lstrip('/')
    u = re.sub(r'/(shorts|videos|streams|featured|about)/?$', '', u.rstrip('/'))
    return u


def parse_tab(j, kind):
    vids = []
    for e in (j or {}).get('entries') or []:
        if not isinstance(e, dict) or not e.get('id'):
            continue
        vids.append({'id': e['id'], 'title': e.get('title') or '', 'views': int(e.get('view_count') or 0), 'dur': e.get('duration'),
                     'kind': kind, 'ts': e.get('timestamp') or None})
    subs = (j or {}).get('channel_follower_count')
    return (int(subs) if isinstance(subs, (int, float)) else None), vids, (j or {}).get('channel') or (j or {}).get('uploader') or ''


def stats_load(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return {'channel': '', 'name': '', 'snaps': [], 'videos': {}, 'events': []}


def stats_add(st, subs, vids, name='', today=None):
    """merge one fetch into the history; returns new milestone events"""
    today = today or time.strftime('%Y-%m-%d')
    if name:
        st['name'] = name
    prev = st['snaps'][-1]['subs'] if st['snaps'] and st['snaps'][-1].get('subs') is not None else None
    tot = sum(v['views'] for v in vids)
    snap = {'d': today, 't': time.time(), 'subs': subs, 'views': tot, 'n': len(vids)}
    if st['snaps'] and st['snaps'][-1]['d'] == today:
        st['snaps'][-1] = snap
    else:
        st['snaps'].append(snap)
    st['snaps'] = st['snaps'][-400:]
    for v in vids:
        r = st['videos'].setdefault(v['id'], {'title': v['title'], 'kind': v['kind'], 'first': today, 'views': {}, 'dur': v.get('dur'), 'ts': v.get('ts')})
        r['title'] = v['title'] or r['title']; r['views'][today] = v['views']
        if v.get('dur'): r['dur'] = v['dur']
        if v.get('ts'): r['ts'] = v['ts']
        if len(r['views']) > 120:
            for k in sorted(r['views'])[:-120]:
                r['views'].pop(k)
    new = []
    if subs is not None and prev is not None:
        for m in MILESTONES:
            if prev < m <= subs and not any(e.get('m') == m for e in st['events']):
                e = {'m': m, 'd': today, 'seen': False}; st['events'].append(e); new.append(e)
    elif subs is not None and prev is None:
        for m in MILESTONES:  # first fetch: remember what is already reached, without celebrating it
            if subs >= m and not any(e.get('m') == m for e in st['events']):
                st['events'].append({'m': m, 'd': today, 'seen': True, 'initial': True})
    return new


def _age_days(r, today):
    try:
        if r.get('ts'):
            return (time.time() - float(r['ts'])) / 86400
        return (time.mktime(time.strptime(today, '%Y-%m-%d')) - time.mktime(time.strptime(r['first'], '%Y-%m-%d'))) / 86400
    except Exception:
        return 0


def views_at(r, day=7):
    """views about `day` days after we first saw it (or the latest number if younger)"""
    V = r.get('views') or {}
    if not V:
        return 0
    ks = sorted(V)
    try:
        f = time.mktime(time.strptime(r['first'], '%Y-%m-%d'))
        for k in ks:
            if (time.mktime(time.strptime(k, '%Y-%m-%d')) - f) / 86400 >= day:
                return V[k]
    except Exception:
        pass
    return V[ks[-1]]


def stats_summary(st):
    today = time.strftime('%Y-%m-%d'); sn = st.get('snaps') or []
    if not sn:
        return {'have': False}
    last = sn[-1]

    def back(days):
        cut = last['t'] - days * 86400  # relative to the newest snapshot (works even if the app was closed for a while)
        old = [s for s in sn if s['t'] <= cut + 3600]
        return old[-1] if old else sn[0]
    w = back(7); m = back(28)
    vids = []
    for vid, r in (st.get('videos') or {}).items():
        V = r.get('views') or {}
        if not V:
            continue
        ks = sorted(V); cur = V[ks[-1]]
        wk = [k for k in ks if k <= time.strftime('%Y-%m-%d', time.localtime(last['t'] - 7 * 86400))]
        vids.append({'id': vid, 'title': r['title'], 'kind': r['kind'], 'views': cur, 'd7': cur - (V[wk[-1]] if wk else 0) if len(ks) > 1 else None,
                     'age': round(_age_days(r, today), 1), 'first': r['first']})
    vids.sort(key=lambda v: -(v['d7'] if v['d7'] is not None else v['views']))
    ev = [e for e in st.get('events') or [] if not e.get('initial')]
    return {'have': True, 'name': st.get('name', ''), 'channel': st.get('channel', ''), 'last': last, 'd_subs7': (last.get('subs') or 0) - (w.get('subs') or 0) if last.get('subs') is not None and w.get('subs') is not None else None,
            'd_views7': last['views'] - w['views'], 'd_subs28': (last.get('subs') or 0) - (m.get('subs') or 0) if last.get('subs') is not None and m.get('subs') is not None else None,
            'd_views28': last['views'] - m['views'], 'days': len(sn), 'top': vids[:8], 'n_videos': len(vids), 'events': ev[-6:],
            'spark': [[s['d'], s.get('subs'), s['views']] for s in sn[-30:]]}


# ------------------------------------------------------------------ 🎓 learning from your own channel (after ~15 videos)
def _tok(t):
    return set(w for w in re.findall(r'[a-z0-9]+', (t or '').lower()) if len(w) > 2)


def match_scripts(st, scripts):
    """video id -> script meta, by title similarity (any title option of any version)"""
    out = {}
    for vid, r in (st.get('videos') or {}).items():
        tv = _tok(r['title']); best, bs = None, 0
        if not tv:
            continue
        for s in scripts:
            for t in s['titles']:
                tt = _tok(t)
                if not tt:
                    continue
                j = len(tv & tt) / len(tv | tt)
                if j > bs:
                    best, bs = s, j
        if best and bs >= 0.5:
            out[vid] = best
    return out


def learn(st, scripts, tf, min_n=15, min_age=3):
    today = time.strftime('%Y-%m-%d')
    rows = []
    M = match_scripts(st, scripts)
    for vid, r in (st.get('videos') or {}).items():
        if r.get('kind') != 'short' or _age_days(r, today) < min_age:
            continue
        v = views_at(r, 7); s = M.get(vid) or {}
        feats = {'format': s.get('format_id') or '?', 'cat': s.get('cat_fa') or s.get('cat') or '?'}
        en = {'format': feats['format'], 'cat': s.get('cat') or feats['cat']}
        t = r['title']; n = len(t)
        feats['len'] = '۳۰–۴۵ حرف' if 30 <= n <= 45 else ('کوتاه‌تر از ۳۰' if n < 30 else 'بلندتر از ۴۵')
        en['len'] = '30-45 characters' if 30 <= n <= 45 else ('under 30 characters' if n < 30 else 'over 45 characters')
        feats['lumo'] = (f"{s.get('lumo')} بار" if s.get('lumo') is not None else '?'); en['lumo'] = f"{s.get('lumo')} cameos"
        feats['_en'] = en
        flags = [lab for rx, lift, lab in tf if re.search(rx, t, re.I)]
        rows.append({'id': vid, 'title': t, 'views': v, 'feats': feats, 'flags': flags, 'matched': bool(s)})
    res = {'n': len(rows), 'need': min_n, 'ready': len(rows) >= min_n, 'insights': [], 'matched': sum(1 for r in rows if r['matched'])}
    if not res['ready']:
        return res
    med = S.median([r['views'] for r in rows]) or 1
    res['median'] = med
    names = {'format': 'قالب', 'cat': 'دسته', 'len': 'طول عنوان', 'lumo': 'تعداد حضور لومو'}
    ins = []
    for key in ('format', 'cat', 'len', 'lumo'):
        groups = {}
        for r in rows:
            if r['feats'][key] != '?':
                groups.setdefault(r['feats'][key], []).append(r)
        for g, rs in groups.items():
            vs = [r['views'] for r in rs]
            if len(vs) >= 3 and len(vs) <= len(rows) - 3:
                x = S.median(vs) / med
                if x >= 1.3 or x <= 0.75:
                    ins.append({'k': key, 'g': g, 'en': rs[0]['feats']['_en'][key], 'n': len(vs), 'x': round(x, 2), 'fa': f"{names[key]} «{g}»: میانه‌ی بازدید {x:.2f}× بقیه ({len(vs)} ویدیو)"})
    allflags = {f for r in rows for f in r['flags']}
    for f in allflags:
        a = [r['views'] for r in rows if f in r['flags']]; b = [r['views'] for r in rows if f not in r['flags']]
        if len(a) >= 3 and len(b) >= 3:
            x = S.median(a) / max(1, S.median(b))
            if x >= 1.3 or x <= 0.75:
                ins.append({'k': 'title', 'g': f, 'en': f'title feature «{f}»', 'n': len(a), 'x': round(x, 2), 'fa': f"عنوان با {f}: {x:.2f}× عنوان‌های بدون آن ({len(a)} ویدیو)"})
    ins.sort(key=lambda i: -abs(__import__('math').log(i['x'])))
    for i in ins:
        kk = {'format': 'Shorts format', 'cat': 'category', 'len': 'title length', 'lumo': 'Lumo', 'title': ''}[i['k']]
        i['lesson'] = (f"On OUR channel, {(kk + ' ') if kk else ''}{i['en']} gets {i['x']}x the median views ({i['n']} Shorts) - " +
                       ('use it more often.' if i['x'] > 1 else 'use it less, or change how we do it.'))
    res['insights'] = ins[:6]
    for r in rows:
        r['feats'].pop('_en', None)
    res['best'] = sorted(rows, key=lambda r: -r['views'])[:3]; res['worst'] = sorted(rows, key=lambda r: r['views'])[:3]
    return res
