"""Trilomo Studio - phase 6: final quality control + publish pack

Measured on the real file (native render, else the newest video in 10_export):
  duration (Shorts 42-62 s | long 8-12 min), resolution / fps, loudness -15.2..-12.8 LUFS + true peak, black frames, silent gaps
From the edit (cut.json): cuts per minute (>= 15), hook in the first 1.5 s, caption coverage, Lumo appearances (2-3),
memes licence (MemeVault red / unknown), missing pictures.
YPP (16 Jul 2026 rule): template / mass-produced content without an arc is not monetisable -> originality checks
(script vs. your past scripts, own narration, story element, repeated pictures) + optional Gemini jury; synthetic-content disclosure.
Result: <project>/10_export/<code>_qc.json  (the "qc" stage reads it)
"""
import os, re, json, time, glob, subprocess

X = {}


def init(**kw):
    X.update(kw)


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return 0


def target_video(pid, p, edl):
    code = pid.split('_', 1)[0]
    nat = os.path.join(p, '10_export', '%s_native.mp4' % code)
    if os.path.isfile(nat):
        return nat
    vids = sorted([f for f in glob.glob(os.path.join(p, '10_export', '*')) if f.lower().endswith(('.mp4', '.mov'))], key=_mt)
    if vids:
        return vids[-1]
    pv = os.path.join(p, '08_premiere', 'native', 'preview.mp4')
    return pv if os.path.isfile(pv) else ''


def _ffscan(path):
    """one pass: ebur128 (integrated + true peak), blackdetect, silencedetect"""
    N = X['NATIVE']
    try:
        r = subprocess.run([N.ffmpeg(), '-hide_banner', '-nostdin', '-i', path, '-filter_complex',
                            '[0:a]ebur128=peak=true,silencedetect=n=-45dB:d=0.7[a];[0:v]blackdetect=d=0.25:pix_th=0.06[v]',
                            '-map', '[a]', '-map', '[v]', '-f', 'null', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900, creationflags=0x08000000 if X['win'] else 0)
        t = r.stderr.decode('utf-8', 'replace')
    except Exception as e:
        return {'err': repr(e)}
    out = {}
    summ = t[t.rfind('Summary:'):] if 'Summary:' in t else t
    m = re.search(r'I:\s*(-?[\d.]+|-inf)\s*LUFS', summ)
    out['lufs'] = float(m.group(1)) if m and m.group(1) != '-inf' else None
    m = re.search(r'Peak:\s*(-?[\d.]+|-inf)\s*dBFS', summ)
    out['tp'] = float(m.group(1)) if m and m.group(1) != '-inf' else None
    m = re.search(r'LRA:\s*([\d.]+)\s*LU', summ)
    out['lra'] = float(m.group(1)) if m else None
    out['black'] = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+)\s+black_end:([\d.]+)', t)]
    sil, st = [], None
    for k, v in re.findall(r'silence_(start|end):\s*([\d.]+)', t):
        if k == 'start':
            st = float(v)
        elif st is not None:
            sil.append((st, float(v))); st = None
    out['silence'] = sil
    return out


def _jacc(a, b):
    def g(s):
        w = re.findall(r"[a-z']+", (s or '').lower())
        return {' '.join(w[i:i + 3]) for i in range(max(0, len(w) - 2))}
    A, B = g(a), g(b)
    return len(A & B) / max(1, len(A | B))


# ---------------------------------------------------------------- 1.3.0: loop + first frame (Shorts retention research)
def _img_sig(path, n=32):
    """small RGB thumbnail -> (pixels, mean luminance, std) or None"""
    try:
        from PIL import Image
        im = Image.open(path).convert('RGB').resize((n, n))
        px = list(im.getdata())
        lum = [0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px]
        m = sum(lum) / len(lum)
        sd = (sum((x - m) ** 2 for x in lum) / len(lum)) ** 0.5
        return px, m, sd
    except Exception:
        return None


def img_similarity(a, b):
    """0..1 (1 = same picture) from two image paths; None when one cannot be read"""
    A, B = _img_sig(a), _img_sig(b)
    if not A or not B:
        return None
    d = sum(abs(x[i] - y[i]) for x, y in zip(A[0], B[0]) for i in range(3)) / (len(A[0]) * 3 * 255.0)
    return round(1 - d, 3)


_END_LINK = re.compile(r'(\.\.\.|\u2026|\?|\u061f|\b(and|but|because|so|which|until|that)\W*$)', re.I)


def loop_check(edl, script=''):
    """-> (has_loop, why_fa, detail). A Short whose last frame/line hands back to the first is rewatched more."""
    shots = [s for s in (edl or {}).get('shots') or [] if s.get('src')]
    sim = img_similarity(shots[0]['src'], shots[-1]['src']) if len(shots) >= 2 and shots[0]['src'] != shots[-1]['src'] else (1.0 if len(shots) >= 2 else None)
    lines = [x.strip() for x in re.split(r'(?<=[.!?\u061f])\s+|\n+', re.sub(r'(?m)^\s*\w+\s*:', '', script or '')) if len(x.strip()) > 3]
    text = False
    if len(lines) >= 2:
        first = set(w for w in re.findall(r'[a-z\u0600-\u06FF]{5,}', lines[0].lower()))
        lastw = set(w for w in re.findall(r'[a-z\u0600-\u06FF]{5,}', lines[-1].lower()))
        text = bool(_END_LINK.search(lines[-1])) or len(first & lastw) >= 2
    pic = sim is not None and sim >= 0.85
    why = []
    if pic:
        why.append('فریم آخر شبیه فریم اول است (%.0f%%)' % (sim * 100))
    if text:
        why.append('جمله‌ی آخر به جمله‌ی اول برمی‌گردد')
    return (pic or text), ' · '.join(why), {'img': sim, 'text': text}


def first_frame(edl):
    """-> (ok, why_fa): frame 0 must be worth looking at: a real picture (not dark / flat) and words on screen within 0.3 s"""
    sh = ((edl or {}).get('shots') or [None])[0]
    if not sh or not sh.get('src') or not os.path.isfile(sh['src']):
        return False, 'شات اول تصویر ندارد'
    sig = _img_sig(sh['src'])
    flat = bool(sig and (sig[1] < 18 or sig[2] < 6))
    words = ((edl.get('cap') or {}).get('words') or [])
    txt = (bool(words) and words[0].get('t', 99) <= 0.3 and (edl.get('cap') or {}).get('mode') != 'off') or \
        any(o.get('kind') == 'text' and (o.get('t') or 0) <= 0.3 for o in edl.get('ov') or [])
    why = []
    if flat:
        why.append('تصویر شات اول تاریک یا یکدست است')
    if not txt:
        why.append('در ۰٫۳ ثانیه‌ی اول متنی روی صفحه نیست')
    return (not flat and txt), (' · '.join(why) or 'تصویر روشن و متن از همان فریم اول')


def run(pid, use_ai=False):
    CUT, N, PJ = X['CUT'], X['NATIVE'], X['PJ']
    edl, p = CUT.load(pid)
    c = CUT.ctx_of(pid)
    short = c['fmt'] != 'long'
    items = []

    def add(k, title, ok, val='', fix='', grp='فنی', level=None):
        items.append({'k': k, 't': title, 's': level or ('ok' if ok is True else 'bad' if ok is False else 'warn'), 'v': val, 'fix': fix, 'g': grp})

    vid = target_video(pid, p, edl)
    info = N.probe(vid) if vid else {}
    scan = _ffscan(vid) if vid and N.ffmpeg() else {}
    # ---------------- technical (file)
    if not vid:
        add('file', 'فایل ویدیو', False, 'هنوز ساخته نشده', 'در «تدوین داخلی» رندر نهایی بگیر')
    else:
        d = info.get('dur') or 0
        lo, hi = (42, 62) if short else (480, 720)
        add('dur', 'طول ویدیو', lo <= d <= hi, '%.1f ثانیه (هدف %d تا %d)' % (d, lo, hi),
            'اسکریپت را کوتاه/بلند کن یا مکث‌ها را تنگ‌تر کن' if not lo <= d <= hi else '')
        want = (1080, 1920) if short else (1920, 1080)
        add('res', 'ابعاد و فریم', (info.get('w'), info.get('h')) == want and abs((info.get('fps') or 0) - 30) < 0.6,
            '%sx%s · %s fps' % (info.get('w'), info.get('h'), info.get('fps')), 'رندر «نهایی» بگیر، نه پیش‌نمایش' if (info.get('w'), info.get('h')) != want else '')
        L = scan.get('lufs')
        add('lufs', 'بلندی صدا (LUFS)', L is not None and -15.2 <= L <= -12.8, ('%.1f LUFS (هدف ۱۴−؛ بازه‌ی ۱۵٫۲− تا ۱۲٫۸−)' % L) if L is not None else 'اندازه‌گیری نشد',
            'رندر داخلی خودش دو مرحله‌ای روی ۱۴− نرمال می‌کند؛ دوباره رندر بگیر' if L is None or not -15.2 <= L <= -12.8 else '')
        tp = scan.get('tp')
        add('tp', 'پیک واقعی', tp is not None and tp <= -1.0, ('%.1f dBTP (حداکثر ۱−)' % tp) if tp is not None else '—', 'صدای افکت‌ها را کم کن' if tp is not None and tp > -1 else '')
        bl = [b for b in scan.get('black') or [] if b[0] > 0.2]
        add('black', 'فریم سیاه', not bl, ('%d جا: ' % len(bl) + '، '.join('%.1f' % b[0] for b in bl[:5])) if bl else 'ندارد', 'شات‌های بدون تصویر را پر کن' if bl else '')
        sil = [s for s in scan.get('silence') or [] if s[0] > 0.3 and s[1] < (d - 0.5)]
        add('sil', 'سکوت وسط ویدیو', not sil, ('%d جا: ' % len(sil) + '، '.join('%.1f' % s[0] for s in sil[:5])) if sil else 'ندارد', 'مکث را کوتاه کن یا افکت بگذار' if sil else '', level=None if not sil else 'warn')
    # ---------------- rhythm / edit
    dur = edl['dur'] or 1
    cuts = len(edl['shots']) - 1 + sum(1 for o in edl['ov'] if o['kind'] != 'text') * 2
    cpm = cuts / dur * 60
    add('cpm', 'ریتم (کات در دقیقه)', cpm >= 15 if short else cpm >= 6, '%.1f کات در دقیقه (حداقل %d)' % (cpm, 15 if short else 6),
        'در کارگردان «ریتم» را بزن (کات‌این روی شات‌های بلند)' if (cpm < 15 and short) else '', 'تدوین')
    first = edl['shots'][0] if edl['shots'] else None
    hook_ok = bool(first and (first['end'] <= 1.8 or first['move'] in ('punch', 'shake') or first['trans'] != 'cut' or len(edl['shots']) > 1 and edl['shots'][1]['start'] <= 1.6))
    w0 = edl['cap']['words'][0]['t'] if edl['cap']['words'] else 99
    add('hook', 'هوک ۱٫۵ ثانیه‌ی اول', hook_ok and w0 < 0.8, 'اولین کلمه %.2f ثانیه · اولین تغییر تصویر %.1f ثانیه' % (w0, first['end'] if first else 0),
        'شات اول را کوتاه یا «پانچ» کن؛ صدا بدون مکث شروع شود' if not (hook_ok and w0 < 0.8) else '', 'تدوین')
    ff_ok, ff_why = first_frame(edl)
    add('first_frame', 'فریم اول ارزش دیدن دارد', ff_ok, ff_why,
        'تصویر پرکنتراست سوژه + اولین کلمه‌ی کپشن از ثانیه‌ی صفر؛ بیشترِ ردشدن‌ها در ۲ ثانیه‌ی اول است' if not ff_ok else '', 'تدوین', level=None if ff_ok else 'warn')
    lp, lp_why, _ = loop_check(edl, c.get('script') or '')
    add('loop', 'Loop (پایان به شروع وصل است)', lp, lp_why or 'پایان به شروع وصل نیست',
        'فریم آخر را شبیه فریم اول کن یا جمله‌ی آخر را طوری بنویس که به جمله‌ی اول برگردد؛ دوباره‌دیدن از قوی‌ترین سیگنال‌های پخش Shorts است' if not lp else '',
        'تدوین', level='ok' if lp else 'warn')
    miss = [s['n'] for s in edl['shots'] if not s.get('src') or not os.path.isfile(s['src'])]
    add('img', 'تصویر همه‌ی شات‌ها', not miss, ('شات‌های بدون تصویر: ' + '، '.join(map(str, miss[:12]))) if miss else 'کامل', 'از استوری‌بورد / Flow یا کتابخانه پر کن' if miss else '', 'تدوین')
    if edl['cap']['mode'] != 'off':
        cov = sum(w['e'] - w['t'] for w in edl['cap']['words']) / dur
        add('cap', 'کپشن کلمه‌به‌کلمه', bool(edl['cap']['words']), '%d کلمه' % len(edl['cap']['words']) if edl['cap']['words'] else 'زمان کلمه‌ها نیست',
            'در «ساخت تدوین اولیه» را بزن (Whisper)' if not edl['cap']['words'] else '', 'تدوین')
    else:
        add('cap', 'کپشن', None, 'خاموش است', 'سبک کانال: یک کلمه‌ی بولد', 'تدوین')
    lu = CUT.lumo_info(p, edl)
    shows = [q for q in edl['lumo']['cues'] if q['kind'] == 'show'] or [{'t': a, 'd': b} for a, b in lu.get('pres') or []]
    n_show = len(shows)
    if edl['lumo'].get('on', True):
        add('lumo', 'حضور لومو', (2 <= n_show <= 3) if short else n_show >= 1, '%d بار' % n_show + (' · رندر شده' if lu['done'] else ' · هنوز رندر نشده'),
            'لومو در هر Short ۲ تا ۳ بار بیاید' if short and not 2 <= n_show <= 3 else ('در کارگردان «رندر لومو» را بزن' if not lu['done'] else ''), 'لومو',
            level='warn' if short and not 2 <= n_show <= 3 else None)
        if lu.get('stale'):
            add('lumo_stale', 'رندر لومو به‌روز است', False, 'بعد از رندر، حرکت‌های لومو عوض شده‌اند', 'دوباره «رندر لومو»', 'لومو', level='warn')
    # ---------------- rights (MemeVault licence of what is used)
    ids = sorted({x.get('item') for x in edl['ov'] + edl['sfx'] if x.get('item')})
    red, unk, yel, credits = [], [], [], ''
    if ids:
        for i in ids:
            it = CUT.lib_item(i)
            if not it:
                continue
            if it.get('license') == 'red':
                red.append(it.get('name'))
            elif not it.get('license') or it.get('license') in ('unknown', '?'):
                unk.append(it.get('name'))
            elif it.get('license') == 'yellow':
                yel.append(it.get('name'))
        try:
            r = X['http_json']('http://127.0.0.1:%d/api/credits' % X['mv_port'](), 8, {'ids': ids})
            credits = (r or {}).get('text') or ''
        except Exception:
            pass
    add('lic', 'مجوز میم‌ها و صداها', not red, ('قرمز: ' + '، '.join(red[:5])) if red else ('%d مورد، هیچ قرمزی نیست' % len(ids) if ids else 'موردی استفاده نشده'),
        'موارد قرمز را با جایگزین عوض کن' if red else '', 'حق نشر')
    if yel:
        add('lic_yel', 'مجوز زرد (استفاده‌ی منصفانه)', None, '، '.join(yel[:5]),
            'کوتاه (زیر ۳ ثانیه)، تغییریافته و با کامنت/تفسیر استفاده کن؛ اگر شک داری جایگزین سبز بگذار', 'حق نشر')
    if unk:
        add('lic_unk', 'مجوز نامشخص', None, '، '.join(unk[:5]), 'در کتابخانه مجوزشان را مشخص کن', 'حق نشر')
    # ---------------- YPP / originality
    script = c['script'] or ''
    past = []
    try:
        for s in (PJ.mv_data().get('scripts') or []):
            if s.get('id') != c['sid']:
                past.append((s.get('title'), ((s.get('result') or {}).get('script') or '')))
    except Exception:
        pass
    sim = max([(_jacc(script, t), n) for n, t in past if t], default=(0, ''))
    add('orig', 'اسکریپت تکراری نیست', sim[0] < 0.35 if script else None, ('بیشترین شباهت %.0f%% با «%s»' % (sim[0] * 100, (sim[1] or '')[:40])) if script else 'اسکریپت پیدا نشد',
        'بخش‌های تکراری را بازنویسی کن' if sim[0] >= 0.35 else '', 'YPP')
    add('voice', 'روایت با صدای خودت', bool(edl['voice'].get('path')), 'صدای راوی روی تدوین است' if edl['voice'].get('path') else 'صدا ندارد', '', 'YPP')
    story = bool(re.search(r'(?m)^\s*LUMO\s*:', script)) or n_show > 0
    add('arc', 'عنصر داستانی (لومو / قوس)', story, 'لومو در اپیزود حضور دارد' if story else 'بدون شخصیت و قوس', 'قانون ۱۶ جولای ۲۰۲۶: محتوای قالبی بدون قوس درآمد ندارد', 'YPP')
    srcs = [s.get('src') for s in edl['shots'] if s.get('src')]
    rep = max([srcs.count(x) for x in set(srcs)], default=0)
    add('rep', 'تنوع تصویر', rep <= 3, 'بیشترین تکرار یک تصویر: %d شات' % rep, 'شات‌های تکراری را با تصویر تازه عوض کن' if rep > 3 else '', 'YPP')
    PO = X.get('POLICY')
    if PO:                                                # 1.2: from the picture style (cartoon = not needed)
        dsc, why = PO.disclosure(c)
        add('ai_disc', 'افشای محتوای مصنوعی', None, {'yes': 'هنگام آپلود «Altered or synthetic content = Yes»', 'no': 'سبک کارتونی: لازم نیست (No)',
                                                     'check': 'خودت بررسی کن'}[dsc], why, 'YPP', level='ok' if dsc == 'no' else 'warn')
    else:
        add('ai_disc', 'افشای محتوای مصنوعی', None, 'تصویرهای واقع‌گرای AI دارد → هنگام آپلود «Altered or synthetic content = Yes»', 'یادت نرود', 'YPP', level='warn')
    MU = X.get('MUSIC')
    if MU:
        ms = MU.segs_of(edl)
        lib = MU.load_index()['tracks'] if ms else {}
        outside = [x for x in ms if str(x.get('item')) not in lib]
        add('music_lic', 'موسیقی فقط از YouTube Audio Library', not outside if ms else None,
            ('%d آهنگ از Audio Library' % len(ms)) if ms and not outside else ('بیرون از Audio Library: %d' % len(outside)) if outside else 'موسیقی زمینه ندارد',
            'در «موسیقی زمینه» با آهنگ Audio Library عوض کن' if outside else '', 'حق نشر', level=None if ms else 'ok')
    jury = None
    if use_ai and X['AI'].has_ai():
        try:
            jury = X['AI'].ask(f"""You are a YouTube Partner Program reviewer (inauthentic / mass-produced content policy, 16 Jul 2026 update).
Judge this Short for originality and added value. Script: <<<{script[:4000]}>>>
Edit: {len(edl['shots'])} shots, {len(edl['ov'])} memes, Lumo on screen {n_show}x, own narration: {bool(edl['voice'].get('path'))}.
Return ONLY JSON {{"score":1-10,"risk":"low|medium|high","why_fa":["2-3 Persian bullets"],"fix_fa":["1-3 Persian fixes"]}}""", True, 0.2, 'fast', task='qa')
            sc = int(jury.get('score') or 0)
            add('jury', 'داور YPP (Gemini)', sc >= 7 if sc else None, '%s/10 · ریسک %s' % (sc, jury.get('risk')), ' · '.join(jury.get('fix_fa') or [])[:300], 'YPP',
                level=None if sc else 'warn')
        except RuntimeError as e:
            add('jury', 'داور YPP (Gemini)', None, X['AI'].err_fa(e), '', 'YPP')
    bad = [i for i in items if i['s'] == 'bad']
    res = {'at': time.time(), 'video': os.path.basename(vid) if vid else '', 'ready': bool(vid) and not bad, 'items': items, 'scan': {k: v for k, v in scan.items() if k != 'silence'},
           'info': info, 'cpm': round(cpm, 1), 'credits': credits, 'jury': jury, 'rev': edl.get('rev')}
    code = pid.split('_', 1)[0]
    json.dump(res, open(os.path.join(p, '10_export', '%s_qc.json' % code), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:
        PJ.note(pid, '🧪 کنترل کیفیت: ' + ('آماده‌ی آپلود' if res['ready'] else '%d مورد قرمز' % len(bad)))
        X['inval'](pid)
    except Exception:
        pass
    return res


def last(pid):
    pj, p = X['PJ']._load(pid)
    fp = os.path.join(p, '10_export', '%s_qc.json' % pid.split('_', 1)[0])
    try:
        return json.load(open(fp, encoding='utf-8'))
    except Exception:
        return None


# ================================================================ publish pack (no auto-upload, ever)
def pack(pid, use_ai=True):
    CUT = X['CUT']
    edl, p = CUT.load(pid)
    c = CUT.ctx_of(pid)
    res = c['res']
    titles = [t for t in (res.get('title_options') or []) if isinstance(t, str)] or [c['title']]
    q = last(pid) or {}
    credits = q.get('credits') or ''
    MU, PO = X.get('MUSIC'), X.get('POLICY')
    if MU:                                                # 1.2: Creative Commons music credits (full text + "edited for length")
        mc = MU.credits_text(MU.segs_of(edl))
        if mc:
            credits = (credits + '\n\n' + mc).strip() if credits else mc
    out = {'titles': titles[:5], 'description': '', 'tags': [], 'hashtags': [], 'pinned': '', 'credits': credits, 'by': 'template'}
    if use_ai and X['AI'].has_ai():
        try:
            j = X['AI'].ask(f"""Write the YouTube upload text for this Short (English, US/UK audience, deadpan channel "trilomo" with mascot Lumo, a dry washed-up last trilobite; the narrator's weapon is the edit).
Script: <<<{(c['script'] or '')[:4000]}>>>  Title ideas: {titles[:5]}
Rules: no clickbait lies; claims must be true to the script; 1-2 line description + 1 question to drive comments; 3 hashtags incl. #shorts;
12-18 tags. Return ONLY JSON {{"titles":["3 options, <= 60 chars"],"description":"...","pinned":"pinned comment","tags":["..."],"hashtags":["#shorts","..",".."]}}""",
                               True, 0.7, 'fast', task='pack')
            for k in ('titles', 'description', 'pinned', 'tags', 'hashtags'):
                if j.get(k):
                    out[k] = j[k]
            out['by'] = 'ai'
        except RuntimeError as e:
            out['err'] = X['AI'].err_fa(e)
    if not out['description']:
        first = re.sub(r'(?m)^\s*\w+\s*:\s*', '', c['script'] or '').strip().split('\n')[0][:180]
        out['description'] = first + '\n\nWould you survive this? 👇'
        # offline tags: words of the title (no AI) + the channel's fixed ones
        stop = set('the a an of to in on and or is are its it this that you your why how what with for from does do can'.split())
        tw = [w for w in re.findall(r'[A-Za-z]{3,}', ' '.join(titles[:2])) if w.lower() not in stop]
        topic = list(dict.fromkeys(w.lower() for w in tw))[:6]
        out['hashtags'] = ['#shorts'] + ['#' + w for w in topic[:2]] if c['fmt'] != 'long' else ['#' + w for w in topic[:3]]
        out['tags'] = topic + ['facts', 'funny facts', 'did you know', 'lumo', 'trilomo'] + (['shorts'] if c['fmt'] != 'long' else [])
    if not out.get('pinned'):
        out['pinned'] = 'Which part got you? Lumo is reading the comments. Unfortunately.'
    txt = ['TITLE OPTIONS:'] + ['  ' + t for t in out['titles']] + ['', 'DESCRIPTION:', out['description'], '', ' '.join(out['hashtags']), '',
           'PINNED COMMENT:', out.get('pinned') or '', '', 'TAGS:', ', '.join(out['tags']), '']
    if credits:
        txt += [credits, '']
    dsc = PO.disclosure(c)[0] if PO else 'yes'
    txt += ['UPLOAD CHECKLIST:', '  [ ] Altered or synthetic content: %s' % {'yes': 'YES (realistic AI scenes)', 'no': 'NO (cartoon / clearly unrealistic style)',
                                                                             'check': 'CHECK - YES if any realistic scene of a real person / place / event'}[dsc],
            '  [ ] Made for kids: NO', '  [ ] Upload manually (Trilomo never uploads)']
    if MU and MU.segs_of(edl):
        txt += ['  [ ] Music: YouTube Audio Library only (proof in 10_export/music_proof)']
    code = pid.split('_', 1)[0]
    fp = os.path.join(p, '10_export', '%s_upload.txt' % code)
    open(fp, 'w', encoding='utf-8').write('\n'.join(txt))
    out['file'] = os.path.basename(fp)
    try:
        X['PJ'].note(pid, '📦 بسته‌ی انتشار ساخته شد')
        X['inval'](pid)
    except Exception:
        pass
    return out
