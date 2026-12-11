"""v7 — evidence-based suggestions (no AI cost to compute). Data: research/*.json built by niche_research/v7/build_evidence.py
Every suggestion is OPTIONAL: the app shows it under the result; applying it creates a NEW version, the original is kept."""
import os, re, json, math, statistics as S

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, 'research')
_load = lambda n, d: json.load(open(os.path.join(RES, n), encoding='utf-8')) if os.path.exists(os.path.join(RES, n)) else d
EV = _load('evidence.json', {})
MODELS = _load('models.json', [])
_REF = None

STOP = set('the a an of in on to and or is are was were be your you yours my for with at by from that this these those it its their them his her as vs into than then so if what why how who which when'.split())
NUMW = {'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5', 'seven': '7', 'ten': '10'}
EMO = re.compile(r'[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]')


def toks(t):
    t = EMO.sub(' ', re.sub(r'#\S+', ' ', (t or '').lower())).replace('’', "'")
    w = [NUMW.get(x, x) for x in re.findall(r"[a-z0-9']+", t)]
    return {x.strip("'") for x in w if x not in STOP and len(x) > 1 or x.isdigit()}


def _ref():
    global _REF
    if _REF is None:
        _REF = [(r, toks(r['t'])) for r in _load('titles_ref.json', [])]
    return _REF


# ------------------------------------------------------------------ title score (within-channel lifts, 4,195 Shorts / 27 channels)
TF = [  # (regex, lift, Persian label) — only features whose 90% CI excludes 1.0
    (r'hurt themselves|parasite|zombie|eats? (it|them)selves|inside out|brains?\b|blood|tongue|explod', 1.75, 'بدن‌وحشت/زیست عجیب'),
    (r'^\s*(\d+|three|five)?\s*animals? (that|who|with|you)', 1.55, '«Animals That…»'),
    (r"\bnever\b|don'?t|\bstop\b", 1.36, 'Never/Don\'t'),
    (r'^\s*how\b(?! long)', 1.35, '«How …»'),
    (r'^\s*\d+\s', 1.26, 'عدد اول عنوان'),
    (r'\b(most|deadliest|worst|scariest|biggest|largest|strongest|fastest|craziest|weirdest|smartest)\b', 1.26, 'صفت عالی'),
    (r"\byou(r|'d|'re)?\b", 1.16, '«you»'),
    (r'#', 0.90, 'هشتگ در عنوان'),
    (r'ancient|medieval|roman|egypt|greece|viking|stone age|prehistoric|jurassic|ice age|history|century|\bera\b', 0.88, 'واژه‌ی دوره‌ی تاریخی'),
]
TF_LONG = [(r"\byou(r|'d|'re)?\b", 1.61, '«you»'), (r'\bevery\b|\beach\b', 1.47, '«every»'), (r'\?', 1.29, 'علامت سؤال'),
           (r'dino|t-?rex|prehistoric|jurassic|extinct', 1.27, 'ماقبل تاریخ'), (r'how long|surviv|last in', 1.16, 'survive')]


def title_score(t, fmt='short'):
    t = (t or '').strip(); why = []; lg = 0.0
    for rx, lift, lab in (TF if fmt != 'long' else TF_LONG):
        if re.search(rx, t, re.I):
            why.append([lab, lift]); lg += math.log(lift)
    clean = re.sub(r'#\S+', '', t).strip(); n = len(clean)
    if fmt != 'long':
        if 30 <= n <= 45:
            lg += math.log(1.18); why.append(['طول ۳۰ تا ۴۵ حرف', 1.18])
    x = round(min(2.5, max(0.5, math.exp(0.7 * lg))), 2)  # damped: features overlap
    return {'x': x, 'why': why, 'len': n}


def saturation(t, kind='s'):
    q = toks(t)
    if len(q) < 3:
        return {'n': 0, 'verdict': 'fresh'}
    hits = []
    for r, tk in _ref():
        if not tk: continue
        j = len(q & tk) / len(q | tk)
        if j >= 0.7:
            hits.append(r)
    if not hits:
        return {'n': 0, 'verdict': 'fresh'}
    v = [h['v'] for h in hits]; m = S.median(v); low = sum(1 for x in v if x < 5000)
    best = sorted(hits, key=lambda h: -h['v'])[:3]
    verdict = 'saturated' if len(hits) >= 4 and m < 20000 else ('proven' if max(v) >= 500000 and len(hits) < 4 else 'mixed')
    return {'n': len(hits), 'median': int(m), 'low': low, 'verdict': verdict,
            'best': [[h['t'], h['v'], h.get('c', '')] for h in best]}


def score_titles(titles, fmt='short'):
    return [{'t': t, **title_score(t, fmt), 'sat': saturation(t)} for t in titles or []]


# ------------------------------------------------------------------ suggestions
def _first_sentence(s):
    s = re.sub(r'(?m)^LUMO\s*:.*$', '', s or '').strip()
    return (re.split(r'(?<=[.?!])\s+', s) or [''])[0]


def total_words(s):
    return len(re.findall(r"[A-Za-z0-9']+", re.sub(r'(?m)^LUMO\s*:', '', s or '')))


ANIMALISH = {'animals', 'prehocean', 'deepsea', 'dinos', ''}


def suggestions(res):
    """deterministic checks against the evidence. Each: id, fa, why_fa, strength, apply"""
    out = []; fmt = res.get('fmt', 'short'); st = EV.get('style', {}); top = st.get('top12', {})
    titles = res.get('title_options') or []
    sc = res.get('title_scores') or score_titles(titles, fmt)
    best = max(sc, key=lambda x: x['x']) if sc else None
    sat = [x for x in sc if x.get('sat', {}).get('verdict') == 'saturated']
    if sc and (best['x'] < 1.25 or any('#' in x['t'] for x in sc) or not any(30 <= x['len'] <= 45 for x in sc) or sat):
        why = [f"بهترین عنوان فعلی ×{best['x']}."]
        if sat:
            s0 = sat[0]['sat']; why.append(f"⚠️ «{sat[0]['t']}» اشباع است: {s0['n']} عنوان تقریباً یکسان با میانه‌ی {s0['median']:,} بازدید ({s0['low']} تا زیر ۵ هزار).")
        if fmt != 'long':
            why.append('در ۴٬۱۹۵ شورت از ۲۷ کانال این نیش (نسبت به میانه‌ی خود همان کانال): عنوان ۳۰ تا ۴۵ حرفی ۱.۳۱× در برابر حدود ۱.۱×، «Animals That…» ۱.۵۵×، «How…» ۱.۳۵×، Never ۱.۳۶×، زیست‌وحشت ۱.۷۵×، هشتگ در عنوان ۰.۹۰×.')
        else:
            why.append('در ۴۴۷ ویدیوی بلند از ۸ کانال: «you» ۱.۶۱× و «every» ۱.۴۷×.')
        out.append({'id': 'titles', 'fa': '🏷 عنوان‌های قوی‌تر', 'why_fa': ' '.join(why), 'strength': 'قوی', 'apply': True})
    if fmt == 'short':
        h = _first_sentence(res.get('script', ''))
        tt = toks(titles[0]) if titles else set()
        if tt and len(tt & toks(h)) / len(tt) < 0.5:
            out.append({'id': 'hook_echo', 'fa': '🎣 جمله‌ی اول = قول عنوان', 'strength': 'قوی', 'apply': True,
                        'why_fa': f"در سبک بصری خودت (Pinicore + Gumm، {st.get('n', 39)} شورت): وقتی جمله‌ی اول همان عنوان است، میانه ۱.۳۵× است و وقتی نیست ۰.۷۷×. ۱۰ تا از ۱۲ ویدیوی برتر این کار را کرده‌اند. MR_DATA با ۱۶ میلیون و Bernard هم همین‌طورند. جمله‌ی اول فعلی: «{h[:90]}»"})
        w = total_words(res.get('script', ''))
        if w and not (160 <= w <= 195):
            out.append({'id': 'pace', 'fa': f'⏱ طول متن: {w} کلمه، هدف حدود ۱۷۵', 'strength': 'متوسط', 'apply': True,
                        'why_fa': f"۱۲ شورت برتر سبک خودت: میانه {int(top.get('words', 175))} کلمه در {int(top.get('seconds', 48))} ثانیه (حدود {int(top.get('wpm', 223))} کلمه در دقیقه). متن خیلی کوتاه یعنی ویدیو خالی، و خیلی بلند یعنی بیش از ۶۰ ثانیه یا گفتار شلوغ."})
        beats = res.get('beats') or []; secs = res.get('est_seconds') or 0
        if secs and len(beats) < secs / 3.4:
            out.append({'id': 'cuts', 'fa': f'✂️ تصویر بیشتر: {len(beats)} بیت برای حدود {secs} ثانیه', 'strength': 'متوسط', 'apply': True,
                        'why_fa': f"ویدیوهای برتر سبک خودت حدود {top.get('cuts_per_min', 20.6)} کات در دقیقه دارند (هر حدود ۲.۹ ثانیه یک تصویر تازه) و اولین کات در ۲ ثانیه‌ی اول است. متن عوض نمی‌شود، فقط جدول تصویرها ریزتر می‌شود."})
        if res.get('format_id') != 'F4' and (res.get('cat') or '') in ANIMALISH:
            out.append({'id': 'list_f4', 'fa': '📋 نسخه‌ی فهرست ۳تایی (F4، فرمول اصلی سبکت)', 'strength': 'قوی', 'apply': True,
                        'why_fa': 'هوک «Three animals that…» در سبک خودت میانه‌ی ۱.۵۲× دارد در برابر ۰.۴۸× برای بقیه، و ۹ تا از ۱۲ ویدیوی برتر این‌طوری‌اند. در عنوان‌ها هم «Animals That…» ۱.۵۵× است (۲۱۱ شورت، ۱۲ کانال). نسخه‌ی فعلی دست‌نخورده می‌ماند.'})
        tail = re.sub(r'(?m)^LUMO\s*:.*$', '', res.get('script', ''))
        tail = tail[int(len(tail) * 0.55):]
        if res.get('format_id') in ('F1', 'F4') and not re.search(r'\b(finally|worst|last one|the last)\b', tail, re.I):
            out.append({'id': 'worst_last', 'fa': '🔥 بدترین مورد آخر، با یک نشانه‌ی کوتاه', 'strength': 'متوسط', 'apply': True,
                        'why_fa': 'سه ویدیوی برتر Pinicore (۱۴، ۴.۷ و ۴.۷ میلیون) مورد آخر را شدیدتر می‌گذارند و قبلش علامت می‌دهند («And finally… which is pure horror»). این کار بیننده را تا ثانیه‌ی آخر نگه می‌دارد.'})
    return out


IMPROVE_EN = {
    'titles': "TITLES: write 3 new title options, 30-45 characters, no hashtags. Prefer patterns that over-perform in this niche: 'Animals That…' / 'N Animals That…', 'How …', 'Never …', a superlative, 'you'; strange-biology words help. If the topic matches a saturated title ({sat}), add a fresh specific subject twist (a particular animal/person instead of 'you'). Never copy an existing title.",
    'hook_echo': "HOOK: the first spoken line must state the promise of title_options[0] almost verbatim, under 10 words (e.g. title 'Animals That Punish Rule-Breakers' -> 'Three animals that punish rule breakers in their own group.').",
    'pace': "PACE: make the total spoken words (all speakers) 165-190. Tighten or expand without losing any fact; chaining events with 'and then' / 'and as soon as' is fine.",
    'cuts': "BEATS ONLY: rewrite the beats table so there is a new visual every ~3 seconds (one beat per 7-9 spoken words), first visual change within 2 seconds. Do NOT change the script text.",
    'list_f4': "FORMAT F4: restructure as a list of three. Line 1: 'Three [subjects] that [promise].' Then 'The first…', 'Next…', 'And finally… [short dry marker that this one is the worst]'. Most extreme item last. Keep 2 Lumo cameos and every sourced fact; you may swap in other subjects ONLY if they are in the SOURCES.",
    'worst_last': "ESCALATION: make the final rung/item the most extreme one and flag it with a short dry marker before it (e.g. 'And finally, the worst one.').",
    # Trilomo 0.10 - QA auto-repair passes (asked by the script gate; never run unless the gate found the problem)
    'facts': "FACTS: every claim must be supported by the SOURCES. Rewrite or remove each claim that the previous fact-check marked false or only partly true (see 'claims' in the current version); never invent a replacement fact. Keep length, format and the Lumo cameos.",
    'tone': "TONE: remove every phrase that sounds AI-written (delve, tapestry, testament, in a world where, it's worth noting, fascinating, journey, unveil, buckle up, let's dive in...). Dry, short, deadpan sentences like a real narrator YouTuber. Do not change facts or structure.",
    'lumo_rules': "LUMO RULES: Lumo (naive, cheerful) speaks in exactly 2-3 short cameos in a Short; the grumpy narrator reacts. Any curse is cut off mid-word with a dash (e.g. 'ba-'). Keep every fact and the length; touch only the Lumo lines and the narrator's reactions to them.",
}


def evidence_md():
    if not EV.get('style') or not EV.get('title_short'):
        return '# Evidence\n\n(research/ folder missing: evidence pack not loaded. Use references 03 and 05 as the base rules.)\n'
    e = EV; t = e.get('title_short', {}); f = t.get('features', {}); st = e.get('style', {})
    rows = ['| Title feature (Shorts) | n | channels | lift vs same channel median | 90% CI |', '|---|---|---|---|---|']
    for k, v in sorted(f.items(), key=lambda kv: -kv[1]['lift_x']):
        rows.append(f"| {k} | {v['n']} | {v['channels']} | ×{v['lift_x']} | {v['ci90'][0]}–{v['ci90'][1]} |")
    for k, v in (t.get('extra') or {}).items():
        rows.append(f"| {k} | {v['n']} | {v['channels']} | ×{v['lift_x']} | {v['ci90'][0]}–{v['ci90'][1]} |")
    L = ['# 08: Evidence and model channels', '',
         f"Built {e.get('built', '')} from local research data. These are correlations measured *within* each channel (views ÷ that channel's median), which controls for channel size. They are not guarantees.", '',
         f"## A. Titles: {t.get('n')} Shorts from {t.get('channels')} niche channels", *rows, '',
         'Title length: 30–45 characters averaged ×1.31 of the channel median; shorter than 30, 45–60, and over 60 characters all averaged about ×1.1.',
         f"Long-form ({e.get('title_long', {}).get('n')} videos, 8 channels): 'you' ×1.61, 'every/each' ×1.47, '?' ×1.29.", '',
         f"## B. Our exact visual style: Pinicore + Gumm Films, {st.get('n')} Shorts",
         f"- **Hook = title spoken as line 1:** median ×{st['title_echo_hook']['with_median_x']} with it vs ×{st['title_echo_hook']['without_median_x']} without; 10 of the top 12 do it.",
         f"- **'Three animals that…' list hook:** ×{st['list3_hook']['with_median_x']} vs ×{st['list3_hook']['without_median_x']}; 9 of the top 12.",
         f"- **Top 12 medians:** {int(st['top12']['words'])} words, {int(st['top12']['seconds'])} s, {int(st['top12']['wpm'])} wpm, {st['top12']['cuts_per_min']} cuts/min (a new shot about every 2.9 s).",
         f"- **Ending cut mid-sentence:** {st['cut_ending']['verdict']}.",
         '- **Flops in the same style:** "10 Weird Things You Didn\'t Know About …", celebrity topics, "Did you know…?" hooks, greetings ("What\'s good, guys").', '',
         '## C. Saturation is real',
         f"Exact clones of \"{e['saturation_example']['title']}\" on 8 new channels got {', '.join(map(str, e['saturation_example']['clones_views']))} views.",
         'Twists on the same idea worked: ' + '; '.join(f'"{a}" {b:,} ({c})' for a, b, c in e['saturation_example']['twists_that_worked']) + '.',
         '**Rule:** keep the proven *structure*, change the *subject*. Check every title against the titles you know.', '',
         '## D. Model channels: watch these (links verified)']
    for g in MODELS:
        L.append(f"\n### {g['group']}")
        for m in g['items']:
            L.append(f"- **{m['name']}** {m['url']}: best example \"{m['video_title']}\" ({m['views']:,} views) {m['video']}")
    return '\n'.join(L) + '\n'
