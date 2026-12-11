"""Trilomo 1.2 - YouTube policy check (station «سیاست یوتیوب», before the publish pack).

What it checks against YouTube's rules as of Nov 2026 (channel monetization policies, 16 Jul 2026 update; GenAI disclosure;
YPP changes from 1 Feb 2027; Shorts + music claims). Each item: ok / warn / bad + why + how to fix. Nothing is uploaded.

  template      inauthentic content type 1 "generic / repetitive / template": the hook, the title pattern, the story shape and the
                music are compared with your last videos; same character + same situation + same outcome = risk
  narrative     a real story arc (not a slideshow / scrolling text): beats, different shots, movement on still pictures
  persona       type 3 "AI persona on sensitive topics": health, money, law, politics - Lumo (or the narrator) must not give advice
  shock         type 2 "unsatisfying / off-putting": shock or disgust bait without a story
  reused        reading / translating other people's material (Reddit, Wikipedia, other creators) needs your own commentary
  disclosure    «Altered or synthetic content»: YES for realistic AI scenes of real people / places / events; NO for cartoon style
  music         every track from the YouTube Audio Library, Creative Commons credits present, not the same tracks every video,
                Shorts > 1 min with any claim are blocked
  metadata      the title promises only what the video shows (misleading metadata)
  channel       the channel as a whole (YouTube reviews it channel-wide) + YPP entry rules (stricter from 1 Feb 2027)
"""
import os, re, json, time, difflib

X = {}

SENS = {
    'health': r'سلامت|بیماری|درمان|دارو|سرطان|رژیم|کاهش وزن|پزشک|ویتامین|مکمل|دیابت|فشار خون|افسردگی|health|disease|cure|treatment|medicine|drug|cancer|diet|weight loss|doctor|vitamin|supplement|diabet|depress',
    'finance': r'سرمایه‌گذاری|بورس|سهام|ارز دیجیتال|بیت‌کوین|کریپتو|پول درآوردن|درآمد|وام|بیمه|قیمت دلار|طلا بخر|invest|stock|crypto|bitcoin|trading|make money|income|loan|insurance|forex|buy gold',
    'legal': r'قانون|حقوقی|دادگاه|وکیل|شکایت|مهاجرت|ویزا|مالیات|legal|lawyer|court|sue|lawsuit|immigration|visa|tax',
    'politics': r'انتخابات|رأی|سیاست|دولت|حزب|رئیس‌جمهور|تحریم|اعتراض|election|vote|politic|government|political party|president|sanction|protest'}
ADVICE = r'باید|بخور|بخرید|بخر|بفروش|توصیه می‌کنم|پیشنهاد می‌کنم|حتماً|نکنید|بکنید|مصرف کن|you should|you must|buy|sell|take this|i recommend|do this|never do|always do'


def _wb(rx):
    """English words get word boundaries ('party' in a story is not politics, 'tax' is not 'taxi'); Persian stays as is"""
    out = []
    for w in rx.split('|'):
        if re.fullmatch(r'[A-Za-z][A-Za-z ]*', w):
            w = r'\b' + w + (r'\b' if len(w) <= 6 else '')
        out.append(w)
    return '|'.join(out)


SENS = {k: _wb(v) for k, v in SENS.items()}
ADVICE = _wb(ADVICE)
SHOCK = r'خون|جسد|تکه‌تکه|شکنجه|حال‌به‌هم‌زن|چندش|اعدام|gore|blood|corpse|dismember|tortur|disgusting|gross|execution|graphic'
REUSED = r'reddit|ردیت|r/\w+|ویکی‌پدیا|wikipedia|ترجمه‌ی|ترجمه از|به نقل از|tiktok|تیک‌تاک|from the video|کلیپ\s+\S+\s+را|ویدیوی\s+\S+\s+را'
REAL = r'photoreal|photo-real|realistic|hyperreal|real photo|documentary photo|news footage|cctv|dslr|35mm|film still|cinematic photo|عکس واقعی|واقع‌گرا'
CARTOON = r'cartoon|2d|anime|flat|illustration|pixar|3d animated|clay|storybook|vector|chibi|کارتون|انیمیشن'
REAL_EVENTS = r'\b(1[0-9]{3}|20[0-2][0-9])\b|جنگ جهانی|world war|president|king|queen|شاه|ملکه|رئیس‌جمهور'
LUMO_LINE = re.compile(r'(?m)^\s*(LUMO|لومو)\s*[:：]\s*(.+)$')


def init(**kw):
    X.update(kw)


def log(*a):
    try:
        X['log']('policy', *a)
    except Exception:
        pass


def _toks(s):
    return [w for w in re.findall(r'[\w\u0600-\u06FF]+', (s or '').lower()) if len(w) > 2]


def _jacc(a, b):
    A, B = set(_toks(a)), set(_toks(b))
    return len(A & B) / float(len(A | B)) if A and B else 0.0


def _shape(t):
    """title pattern: numbers -> N, words -> w (\"5 things you didn't know about X\" -> \"N w w w ...\")"""
    t = re.sub(r'\d+', 'N', (t or '').lower())
    return ' '.join(('N' if w == 'N' else w if w in ('why', 'how', 'what', 'chera', 'چرا', 'چطور', 'چگونه', 'راز', 'secret', 'never', 'هرگز') else 'w')
                    for w in re.findall(r'[\w\u0600-\u06FF]+', t))[:60]


def _hook(script):
    return ' '.join(_toks(re.sub(r'(?m)^\s*\w+\s*:', '', script or ''))[:28])


# ---------------------------------------------------------------- 1.3.0 swap test (inauthentic content, 2026 wording)
# "Replace the topic of one script with the next: if it still works with only the nouns changed (same hook, same beats,
# same closing line) you are publishing a template." Words the two scripts do not share are masked; what is left is
# the frame. Long runs of the same frame words in the same order = the same template.
def _wtoks(s):
    return re.findall(r"[a-z0-9']+|[\u0600-\u06FF\u200c]+", (s or '').lower())


def _sents(s):
    s = re.sub(r'(?m)^\s*\w+\s*:', '', s or '')
    return [x.strip() for x in re.split(r'(?<=[.!?\u061f])\s+|\n+', s) if len(x.strip()) > 3]


def frame_score(a, b, mn=8, blk=4, real_min=3):
    """0..1: how much of a's text is the same frame as b once the topic words are masked"""
    A, B = _wtoks(a), _wtoks(b)
    if len(A) < mn or len(B) < mn:
        return 0.0
    sa, sb = set(A), set(B)

    def col(m):
        return [w for i, w in enumerate(m) if not (w == '_' and i and m[i - 1] == '_')]
    ma, mb = col([w if w in sb else '_' for w in A]), col([w if w in sa else '_' for w in B])
    sm = difflib.SequenceMatcher(None, ma, mb, autojunk=False)
    got = 0
    for bl in sm.get_matching_blocks():
        real = [w for w in ma[bl.a:bl.a + bl.size] if w != '_']
        if bl.size >= blk and len(real) >= real_min:
            got += len(real)
    tot = len([w for w in ma if w != '_']) or 1
    return min(1.0, got / float(max(tot, len(A) * 0.6)))


def swap_test(script, others):
    """-> {'score','first','last','whole','title'} against the most similar earlier script, or None"""
    S = _sents(script)
    if not S:
        return None
    best = None
    for o in others or []:
        O = _sents(o.get('script') or '')
        if not O:
            continue
        f = frame_score(S[0], O[0], 3, 2, 2)
        l = frame_score(S[-1], O[-1], 3, 2, 2)
        w = frame_score(script, o.get('script') or '')
        sc = max(w, (f + l + w) / 3.0)
        if best is None or sc > best['score']:
            best = {'score': round(sc, 3), 'first': round(f, 3), 'last': round(l, 3), 'whole': round(w, 3), 'title': o.get('title') or o.get('pid') or ''}
    return best


def swap_verdict(r):
    if not r:
        return 'ok'
    return 'bad' if r['score'] >= 0.6 else 'warn' if r['score'] >= 0.3 else 'ok'


def _recent(pid, n=12):
    """the last projects of this Trilomo (newest first): title, script, hook, music items, board prompts"""
    PJ, CUT = X['PJ'], X['CUT']
    out = []
    try:
        ids = [i for i in PJ.list_ids() if i != pid]
    except Exception:
        ids = []
    rows = []
    for i in ids:
        try:
            pj, p = PJ._load(i)
            rows.append((pj.get('created') or os.path.getmtime(p), i))
        except Exception:
            continue
    for _, i in sorted(rows, reverse=True)[:n]:
        try:
            c = CUT.ctx_of(i)
            edl, _ = CUT.load(i, seed_if_missing=False)
            mus = [s.get('item') for s in ((edl or {}).get('music') or {}).get('segs') or [] if s.get('item')]
            out.append({'pid': i, 'title': c.get('title') or '', 'script': c.get('script') or '', 'hook': _hook(c.get('script')),
                        'music': mus, 'dur': (edl or {}).get('dur') or 0, 'fmt': c.get('fmt')})
        except Exception:
            continue
    return out


def disclosure(c):
    """-> ('yes'|'no'|'check', why_fa)"""
    res = c.get('res') or {}
    prompts = ' '.join(str(x.get('image_prompt') or '') + ' ' + str(x.get('video_prompt') or '') for x in res.get('shots') or [] if isinstance(x, dict))
    prompts += ' ' + str(res.get('character_sheet_prompt') or '') + ' ' + ' '.join(str(e.get('sheet_prompt') or '') for e in res.get('environments') or [] if isinstance(e, dict))
    real = len(re.findall(REAL, prompts, re.I))
    toon = len(re.findall(CARTOON, prompts, re.I))
    events = bool(re.search(REAL_EVENTS, (c.get('script') or '') + ' ' + (c.get('title') or ''), re.I))
    # one realistic shot is enough: YouTube asks per video, not per majority
    real_shots = 0
    for x in res.get('shots') or []:
        if isinstance(x, dict):
            sp = str(x.get('image_prompt') or '') + ' ' + str(x.get('video_prompt') or '')
            if len(re.findall(REAL, sp, re.I)) > len(re.findall(CARTOON, sp, re.I)):
                real_shots += 1
    if real_shots or (real and real >= toon):
        return 'yes', 'پرامپت %sتصویرها واقع‌گرا هستند%s → «Altered or synthetic content = Yes». این برچسب بازدید و درآمد را کم نمی‌کند؛ نزدنش اگر تکرار شود خطر تعلیق YPP دارد.' % (
            ('%d تا از ' % real_shots) if real_shots else '', ' و داستان به آدم‌ها/رویدادهای واقعی اشاره دارد' if events else '')
    if toon and not real:
        return 'no', 'سبک کارتونی/انیمیشنی است؛ طبق راهنمای یوتیوب برای محتوای آشکارا غیرواقعی برچسب لازم نیست. کلون صدای خودت هم برچسب نمی‌خواهد. ولی اگر موسیقی را با AI ساخته‌ای، یا صحنه‌ای واقع‌گرا از آدم یا رویداد واقعی اضافه شد، Yes بزن.'
    return 'check', 'سبک تصویرها از پرامپت‌ها معلوم نیست؛ اگر صحنه‌ی واقع‌گرایی دارد که اتفاق نیفتاده یا آدم واقعی را نشان می‌دهد، Yes بزن.'


def run(pid, use_ai=False):
    PJ, CUT = X['PJ'], X['CUT']
    edl, p = CUT.load(pid)
    c = CUT.ctx_of(pid)
    short = c['fmt'] != 'long'
    script = c.get('script') or ''
    res = c.get('res') or {}
    board = c.get('board') or []
    items = []

    def add(k, t, s, v, fix='', g='سیاست'):
        items.append({'k': k, 't': t, 's': s, 'v': v, 'fix': fix, 'g': g})

    recent = _recent(pid)
    # ---------------- 1. template / repetition (inauthentic type 1)
    hk = _hook(script)
    sims = sorted(((_jacc(hk, r['hook']), r['title']) for r in recent if r['hook']), reverse=True)
    hs = sims[0] if sims else (0, '')
    add('hook_rep', 'هوک تکراری نیست', 'bad' if hs[0] >= 0.6 else 'warn' if hs[0] >= 0.4 else 'ok',
        ('بیشترین شباهت شروع با «%s»: %.0f%%' % (hs[1][:40], hs[0] * 100)) if sims else 'ویدیوی قبلی برای مقایسه نیست',
        'جمله‌ی اول را از نو بنویس؛ هر ویدیو باید شروع خودش را داشته باشد (قالب ثابتِ «می‌دانستی…؟» برای همه = قالبی)' if hs[0] >= 0.4 else '', 'قالبی/تکراری')
    shp = _shape(c.get('title'))
    same = [r['title'] for r in recent[:8] if r['title'] and _shape(r['title']) == shp and len(shp) > 4]
    add('title_rep', 'الگوی عنوان متنوع است', 'warn' if len(same) >= 3 else 'ok',
        ('%d ویدیوی اخیر همین الگوی عنوان را دارند' % len(same)) if same else 'الگوی عنوان تکراری نیست',
        'ساختار عنوان را عوض کن (سؤال / عدد / ادعا / اسم خاص)' if len(same) >= 3 else '', 'قالبی/تکراری')
    durs = [r['dur'] for r in recent[:8] if r['dur']]
    if len(durs) >= 5 and edl.get('dur') and max(durs + [edl['dur']]) - min(durs + [edl['dur']]) < 4:
        add('len_rep', 'طول ویدیوها یکسان نیست', 'warn', 'طول ۶ ویدیوی اخیر تقریباً یکی است (%.0f ثانیه)' % edl['dur'],
            'طول را با داستان تنظیم کن، نه با قالب', 'قالبی/تکراری')
    # same character, same situation, same outcome
    ends = [r['script'].strip().split('\n')[-1] for r in recent[:6] if r['script'].strip()]
    me_end = script.strip().split('\n')[-1] if script.strip() else ''
    rep_end = sum(1 for e in ends if _jacc(e, me_end) >= 0.5)
    add('outcome_rep', 'پایان داستان تکراری نیست', 'warn' if rep_end >= 2 else 'ok',
        ('پایان شبیه %d ویدیوی اخیر' % rep_end) if rep_end else 'پایان متفاوت',
        'یوتیوب مثال می‌زند: «شخصیت‌ها در همان موقعیت با همان نتیجه» = قالبی. پایان/گره را عوض کن.' if rep_end >= 2 else '', 'قالبی/تکراری')
    sw = swap_test(script, recent)
    swv = swap_verdict(sw)
    add('swap', 'آزمون جای‌گذاری (قالب یا سری؟)', swv,
        ('اسکلت متن %.0f%% شبیه «%s» است (شروع %.0f%% · پایان %.0f%% · کل %.0f%%)' % (sw['score'] * 100, sw['title'][:40], sw['first'] * 100, sw['last'] * 100, sw['whole'] * 100)) if sw else 'ویدیوی قبلی برای مقایسه نیست',
        'اگر با عوض کردن اسم حیوان، همین متن برای ویدیوی قبلی هم کار می‌کند، یعنی قالب است، نه سری. جمله‌ی اول را با یک سؤال مخصوص همین موضوع عوض کن و پایان را به کشفی ببند که فقط مال همین موضوع است.' if swv != 'ok' else '', 'قالبی/تکراری')
    # ---------------- 2. narrative (not a slideshow)
    beats = c.get('beats') or []
    lines = [b.get('line') for b in board]
    dup_lines = len(lines) - len(set(lines))
    n_beats = len(beats) or len(board) or len([s for s in edl.get('shots') or [] if (s.get('line') or '').strip()]) \
        or len([x for x in re.split(r'[.!?؟\n]+', script) if len(x.strip()) > 8])
    add('arc', 'قوس داستانی دارد', 'ok' if n_beats >= (4 if short else 10) else 'warn',
        '%d بیت/شات داستانی' % n_beats, 'هوک → گره → اوج/افشا → پایان؛ بدون قوس = «اسلایدشو با روایت»' if n_beats < (4 if short else 10) else '', 'روایت')
    shots = edl.get('shots') or []
    static = [s for s in shots if (s.get('move') in (None, '', 'none', 'static')) and not s.get('live') and (s['end'] - s['start']) > 4.5]
    add('slideshow', 'تصویر ثابتِ طولانی ندارد', 'warn' if len(static) >= max(2, len(shots) // 4) else 'ok',
        ('%d شات ثابت بالای ۴٫۵ ثانیه' % len(static)) if static else 'همه‌ی شات‌ها حرکت دارند یا کوتاه‌اند',
        'یوتیوب «اسلایدشوی تصویر با روایت کم» را صریحاً نام برده؛ حرکت دوربین / ریگ زنده / کات بیشتر' if static else '', 'روایت')
    if dup_lines >= 2:
        add('dup_lines', 'خط تکراری در استوری‌بورد', 'warn', '%d خط تکراری' % dup_lines, 'هر شات باید چیز تازه‌ای بگوید یا نشان دهد', 'روایت')
    words = len(_toks(script))
    add('substance', 'روایت کافی', 'ok' if words >= (60 if short else 600) else 'warn', '%d کلمه' % words,
        'متن کم + تصویر زیاد = «حداقل روایت»' if words < (60 if short else 600) else '', 'روایت')
    # ---------------- 3. AI persona on sensitive topics
    lumo_lines = ' '.join(m.group(2) for m in LUMO_LINE.finditer(script))
    hits = {k: len(re.findall(rx, script, re.I)) for k, rx in SENS.items()}
    topics = [k for k, n in hits.items() if n >= 2]
    FA = {'health': 'سلامت', 'finance': 'مالی', 'legal': 'حقوقی', 'politics': 'سیاسی'}
    if topics:
        lumo_adv = bool(lumo_lines and re.search(ADVICE, lumo_lines, re.I) and any(re.search(SENS[k], lumo_lines, re.I) for k in topics))
        nar_adv = bool(re.search(ADVICE, script, re.I))
        add('persona', 'شخصیت AI در موضوع حساس توصیه نمی‌کند', 'bad' if lumo_adv else 'warn',
            'موضوع %s%s' % ('، '.join(FA[k] for k in topics), ' · لومو توصیه می‌کند' if lumo_adv else ' · لحن توصیه‌ای دارد' if nar_adv else ''),
            'از ۱۶ جولای ۲۰۲۶ «پرسونای AI که در سلامت/مالی/حقوق/سیاست مشاوره می‌دهد» درآمد ندارد. لومو فقط شوخی/واکنش؛ راوی روایت کند، توصیه نکند؛ منبع بگو.', 'موضوع حساس')
    else:
        add('persona', 'موضوع حساس (سلامت/مالی/حقوق/سیاست)', 'ok', 'ندارد', '', 'موضوع حساس')
    # ---------------- 4. shock / off-putting
    sh = len(re.findall(SHOCK, script + ' ' + (c.get('title') or '') + ' ' + ' '.join(str(b.get('image_prompt') or '') for b in board), re.I))
    add('shock', 'بدون شوک و صحنه‌ی آزارنده', 'warn' if sh >= 3 else 'ok', ('%d واژه‌ی آزارنده' % sh) if sh else 'ندارد',
        'یوتیوب «صحنه‌ی آزارنده‌ی تکراری بدون روایت» و «کلیپ‌های AI برای شوک» را بی‌درآمد می‌داند؛ نشان نده، روایت کن' if sh >= 3 else '', 'آزارنده')
    # ---------------- 5. reused content
    ru = re.findall(REUSED, script + ' ' + json.dumps(res.get('sources') or '', ensure_ascii=False), re.I)
    add('reused', 'محتوای دیگران بدون تفسیر نیست', 'warn' if ru else 'ok', ('اشاره به: ' + '، '.join(sorted(set(x.lower() for x in ru))[:4])) if ru else 'منبع بازخوانی‌شده‌ای دیده نشد',
        'خواندن یا ترجمه‌ی ردیت/ویکی‌پدیا/ویدیوی دیگران = «Reused content» حتی با اجازه. تحلیل، شوخی، پژوهش و زاویه‌ی خودت را اضافه کن.' if ru else '', 'محتوای بازاستفاده')
    # ---------------- 6. AI disclosure
    d, why = disclosure(c)
    add('disclosure', 'برچسب «Altered or synthetic content»', 'warn' if d == 'yes' else 'ok' if d == 'no' else 'warn',
        {'yes': 'هنگام آپلود: Yes', 'no': 'لازم نیست (No)', 'check': 'خودت بررسی کن'}[d], why, 'افشای AI')
    # ---------------- 7. music
    M = X.get('MUSIC')
    segs = []
    mu = edl.get('music') or {}
    if M:
        segs = M.segs_of(edl)
    lib = {}
    if M:
        try:
            lib = M.load_index()['tracks']
        except Exception:
            lib = {}
    if segs:
        outside = [s for s in segs if not s.get('item') or s.get('item') not in lib]
        if mu.get('path') and not mu.get('segs') and mu.get('item') and str(mu.get('item')) not in lib:
            outside = segs
        add('music_src', 'همه‌ی موسیقی از YouTube Audio Library', 'bad' if outside else 'ok',
            ('بیرون از کتابخانه‌ی Audio Library: ' + '، '.join(str(s.get('title') or os.path.basename(s['path']))[:30] for s in outside[:3])) if outside else '%d آهنگ، همه از Audio Library' % len(segs),
            'فقط موسیقی Audio Library از نظر خود یوتیوب امن است؛ این آهنگ را در «موسیقی زمینه» با آهنگ Audio Library عوض کن' if outside else '', 'موسیقی')
        need = [s for s in segs if s.get('credit')]
        if need:
            add('music_credit', 'Credit آهنگ‌های Creative Commons', 'ok', '%d آهنگ نیاز به Credit دارد؛ در بسته‌ی انتشار گذاشته می‌شود' % len(need),
                'متن را کامل و بدون تغییر در توضیحات بگذار (+ «edited for length»)', 'موسیقی')
        rep = [r['title'] for r in recent[:6] if set(r['music']) & {s.get('item') for s in segs}]
        add('music_rep', 'موسیقی تکراری نیست', 'warn' if len(rep) >= 2 else 'ok', ('همین آهنگ در %d ویدیوی اخیر' % len(rep)) if rep else 'آهنگ‌ها تازه‌اند',
            'یک آهنگ ثابت برای همه‌ی ویدیوها نشانه‌ی قالب است (به‌جز اینترو/اوترو)' if len(rep) >= 2 else '', 'موسیقی')
        if short and (edl.get('dur') or 0) > 60:
            add('short_claim', 'Short بالای ۱ دقیقه + موسیقی', 'warn', 'Short %d ثانیه' % edl['dur'],
                'Short بین ۱ تا ۳ دقیقه با هر ادعای Content ID در همه‌جا مسدود می‌شود؛ فقط Audio Library بگذار یا زیر ۶۰ ثانیه نگه دار', 'موسیقی')
    else:
        add('music_src', 'موسیقی زمینه', 'ok', 'موسیقی ندارد', 'ایستگاه «موسیقی زمینه» آهنگ مناسب از Audio Library پیشنهاد می‌دهد', 'موسیقی')
    # memes / sounds licence (MemeVault)
    ids = sorted({x.get('item') for x in (edl.get('ov') or []) + (edl.get('sfx') or []) if x.get('item')})
    red = []
    for i in ids:
        try:
            it = CUT.lib_item(i)
            if it and it.get('license') == 'red':
                red.append(it.get('name'))
        except Exception:
            pass
    if red:
        add('meme_lic', 'میم/صدای با مجوز قرمز', 'bad', '، '.join(red[:4]), 'جایگزین سبز بگذار؛ میم قرمز ادعای کپی‌رایت می‌آورد', 'موسیقی')
    # ---------------- 8. metadata
    title = c.get('title') or ''
    tw = set(_toks(title))
    sw = set(_toks(script))
    miss = [w for w in tw if w not in sw and len(w) > 3]
    add('meta', 'عنوان با محتوا جور است', 'warn' if tw and len(miss) > max(2, len(tw) // 2) else 'ok',
        ('واژه‌های عنوان که در ویدیو نیستند: ' + '، '.join(miss[:5])) if miss else 'جور است',
        'عنوان/تامبنیل گمراه‌کننده خلاف «Spam, deceptive practices» است؛ فقط چیزی را وعده بده که نشان می‌دهی' if tw and len(miss) > max(2, len(tw) // 2) else '', 'متادیتا')
    caps = len(re.findall(r'\b[A-Z]{4,}\b', title))
    if caps >= 3:
        add('meta_caps', 'عنوان پر از حروف بزرگ', 'warn', title[:60], 'کلیک‌بیت ظاهری؛ یکی دو کلمه کافی است', 'متادیتا')
    # ---------------- 9. channel-wide
    topics_recent = [r['title'] for r in recent[:10]]
    if len(recent) >= 6:
        avg = sum(_jacc(a['script'], b['script']) for a in recent[:6] for b in recent[:6] if a is not b) / 30.0
        add('channel_var', 'تنوع کانال (بررسی کل کانال)', 'warn' if avg >= 0.3 else 'ok', 'شباهت میانگین ۶ ویدیوی اخیر %.0f%%' % (avg * 100),
            'یوتیوب کل کانال را می‌سنجد (پربازدیدترین‌ها، تازه‌ترین‌ها، About)؛ داستان‌ها را متنوع‌تر کن' if avg >= 0.3 else '', 'کانال')
    add('ypp', 'قانون ورود به YPP', 'info',
        'تا ۳۱ ژانویه ۲۰۲۷: ۱۰۰۰ مشترک + ۴۰۰۰ ساعت (۱۲ ماه) یا ۱۰ میلیون بازدید Shorts (۹۰ روز) · از ۱ فوریه ۲۰۲۷: ۱۰۰۰ مشترک + ۸۰۰۰ ساعت یا ۲۰ میلیون بازدید Shorts',
        'کانال تازه: برای درآمد آگهی هدف ۸۰۰۰ ساعت ویدیوی بلند معقول‌تر از ۲۰ میلیون Shorts است؛ ردیف ۵۰۰ مشترک + ۳۰۰۰ ساعت یا ۳ میلیون Shorts (ابزارهای حمایت مالی) عوض نمی‌شود', 'کانال')
    # ---------------- optional Gemini reviewer
    if use_ai and X.get('AI') and X['AI'].has_ai():
        try:
            j = X['AI'].ask(f"""You are a strict YouTube monetization policy reviewer (Nov 2026 rules: inauthentic content = generic/repetitive/template,
unsatisfying/off-putting, AI personas on sensitive topics; reused content; misleading metadata; GenAI disclosure).
Video format: {'Short' if short else 'long-form'}. Title: {title}
Script: <<<{script[:4500]}>>>
Recent titles of the channel: {topics_recent[:10]}
Return ONLY JSON {{"risk":"low|medium|high","issues":[{{"k":"template|narrative|persona|shock|reused|metadata|disclosure","fa":"short Persian problem","fix_fa":"short Persian fix"}}]}}""",
                            True, 0.2, 'fast', task='qa')
            for it in (j.get('issues') or [])[:5]:
                add('ai_' + str(it.get('k') or 'x'), 'داور سیاست (Gemini): ' + str(it.get('k') or ''), 'warn', str(it.get('fa') or '')[:200], str(it.get('fix_fa') or '')[:240], 'داور AI')
            add('ai_risk', 'ریسک کلی از نگاه داور AI', {'low': 'ok', 'medium': 'warn', 'high': 'bad'}.get(j.get('risk'), 'warn'), str(j.get('risk') or '?'), '', 'داور AI')
        except Exception as e:
            log('ai policy failed', repr(e))
    bad = [i for i in items if i['s'] == 'bad']
    warn = [i for i in items if i['s'] == 'warn']
    out = {'at': time.time(), 'rev': edl.get('rev'), 'items': items, 'ok': not bad, 'bad': len(bad), 'warn': len(warn), 'disclosure': d}
    code = pid.split('_', 1)[0]
    os.makedirs(os.path.join(p, '10_export'), exist_ok=True)
    json.dump(out, open(os.path.join(p, '10_export', '%s_policy.json' % code), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:
        PJ.note(pid, '🛡️ بررسی سیاست یوتیوب: %d قرمز، %d زرد' % (len(bad), len(warn)))
    except Exception:
        pass
    return out


def last(pid):
    try:
        pj, p = X['PJ']._load(pid)
        return json.load(open(os.path.join(p, '10_export', '%s_policy.json' % pid.split('_', 1)[0]), encoding='utf-8'))
    except Exception:
        return None
