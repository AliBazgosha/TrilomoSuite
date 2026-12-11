"""1.3.14: VoxCPM2 chunks that never come back empty.
The AI chunker (WEB.vox_chunks) is tried first; its answer is normalised (list / {"vox"} / {"chunks"} ...) and checked for
coverage. If the model failed, answered nothing, or dropped part of the script, these rule-based chunks are used instead.
They follow references/06_voxcpm2.md: one speaker per chunk, max ~180 chars, base instruction per character, numbers written as
words, takes / cfg / pause by the table, cut-off insults end on a hard cut, HAND: lines are silent."""
import re

NARR = 'calm conversational documentary narrator, natural pace, warm and understated'   # 1.4.8: no more "low energy, measured pace" (slow)
LUMO = 'small bright creature voice, curious and gentle, natural pace'                    # 1.4.8: no "breathless" / exaggeration
MAX = 180

_ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
_TENS = ' ten twenty thirty forty fifty sixty seventy eighty ninety'.split(' ')
_ORD = {'one': 'first', 'two': 'second', 'three': 'third', 'five': 'fifth', 'eight': 'eighth', 'nine': 'ninth', 'twelve': 'twelfth'}
_YEAR_BEFORE = re.compile(r'(?:\b(?:in|year|of|since|by|from|until|till|to|around|circa|c\.|about|before|after)\s+)$', re.I)


def _under_1000(n):
    w = []
    if n >= 100:
        w.append(_ONES[n // 100] + ' hundred'); n %= 100
        if n:
            w.append('and')
    if n >= 20:
        w.append(_TENS[n // 10] + ('-' + _ONES[n % 10] if n % 10 else ''))
    elif n or not w:
        w.append(_ONES[n])
    return ' '.join(w)


def int_words(n):
    if n < 0:
        return 'minus ' + int_words(-n)
    if n < 1000:
        return _under_1000(n)
    parts = []
    for val, name in ((10 ** 12, 'trillion'), (10 ** 9, 'billion'), (10 ** 6, 'million'), (1000, 'thousand')):
        if n >= val:
            parts.append(int_words(n // val) + ' ' + name); n %= val
    if n:
        parts.append(('and ' if n < 100 else '') + _under_1000(n))
    return ' '.join(parts)


def year_words(n):
    """1347 -> thirteen forty-seven, 1900 -> nineteen hundred, 2008 -> two thousand and eight"""
    if 2000 <= n <= 2009 or n % 1000 == 0:
        return int_words(n)
    if n % 100 == 0:
        return int_words(n // 100) + ' hundred'
    hi, lo = divmod(n, 100)
    return int_words(hi) + (' hundred' if lo == 0 else ' oh ' + _ONES[lo] if lo < 10 else ' ' + int_words(lo))


def ord_words(n):
    w = int_words(n)
    head, sep, last = w.rpartition(' ') if ' ' in w else ('', '', w)
    pre, dash, tail = last.rpartition('-')
    t = tail
    if t in _ORD:
        t = _ORD[t]
    elif t.endswith('y'):
        t = t[:-1] + 'ieth'
    else:
        t = t + 'th'
    return (head + sep if head else '') + (pre + dash if dash else '') + t


def numbers_to_words(text):
    def money(m):
        v = m.group(1).replace(',', '')
        unit = (m.group(2) or '').lower()
        big = {'k': ' thousand', 'm': ' million', 'b': ' billion', 'million': ' million', 'billion': ' billion', 'thousand': ' thousand'}.get(unit, '')
        return num(v) + big + ' dollars'

    def num(v):
        if '.' in v:
            a, b = v.split('.', 1)
            return int_words(int(a or 0)) + ' point ' + ' '.join(_ONES[int(d)] for d in b)
        return int_words(int(v))

    text = re.sub(r'\$\s?(\d[\d,]*(?:\.\d+)?)\s?(k|m|b|million|billion|thousand)?\b', money, text, flags=re.I)
    text = re.sub(r'\b(\d+)(st|nd|rd|th)\b', lambda m: ord_words(int(m.group(1))), text)
    text = re.sub(r'(\d[\d,]*(?:\.\d+)?)\s?%', lambda m: num(m.group(1).replace(',', '')) + ' percent', text)

    def plain(m):
        raw = m.group(0); v = raw.replace(',', '')
        if '.' not in v and ',' not in raw and len(v) == 4 and 1000 <= int(v) <= 2099:
            before = text_ref[0][max(0, m.start() - 12):m.start()]
            after = text_ref[0][m.end():m.end() + 5]
            if _YEAR_BEFORE.search(before) or re.match(r'\s?(BC|BCE|AD|CE)\b', after) or re.match(r"s\b|'s\b", after):
                return year_words(int(v))
        return num(v)
    text = re.sub(r"\b(1\d|20)(\d0)'?s\b", lambda m: re.sub(r'y$', 'ie', year_words(int(m.group(1) + m.group(2)))) + 's', text)      # 1900s -> nineteen hundreds
    text_ref = [text]
    text = re.sub(r'(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w])', plain, text)
    return text


def _split_long(s):
    """keep every chunk <= MAX chars: split at commas / semicolons / dashes, then at spaces"""
    if len(s) <= MAX:
        return [s]
    out, cur = [], ''
    for piece in re.split(r'(?<=[,;:\u2014])\s+|\s+-\s+', s):
        if cur and len(cur) + 1 + len(piece) > MAX:
            out.append(cur); cur = piece
        else:
            cur = (cur + ' ' + piece).strip()
    if cur:
        out.append(cur)
    res = []
    for c in out:
        while len(c) > MAX:
            cut = c.rfind(' ', 0, MAX)
            cut = cut if cut > 40 else MAX
            res.append(c[:cut].strip()); c = c[cut:].strip()
        if c:
            res.append(c)
    return res


def _is_stage(line):
    return bool(re.match(r'^\s*HAND\s*:', line, re.I))


def rule_chunks(txt):
    """script text -> VoxCPM2 chunks by the rules of 06_voxcpm2.md (no AI)"""
    out = []
    paras = re.split(r'\n\s*\n', (txt or '').strip())
    for pi, para in enumerate(paras):
        for line in para.splitlines():
            line = line.strip()
            if not line or _is_stage(line):
                continue
            m = re.match(r'^(LUMO|NARRATOR)\s*:\s*(.*)$', line, re.I)
            spk, body = (m.group(1).lower(), m.group(2).strip()) if m else ('narrator', line)
            if not body:
                continue
            sents = [s.strip() for s in re.split(r'(?<=[.!?\u2026])\s+', body) if s.strip()]
            # 1-2 sentences per chunk while it fits (one emotion each: questions / short punchlines stand alone)
            groups, cur = [], ''
            for s in sents:
                alone = s.endswith('?') or len(s.split()) <= 5
                if cur and (alone or len(cur) + 1 + len(s) > MAX or cur.endswith('?') or cur.count('. ') >= 1):
                    groups.append(cur); cur = s
                else:
                    cur = (cur + ' ' + s).strip()
            if cur:
                groups.append(cur)
            for g in groups:
                for piece in _split_long(g):
                    out.append({'speaker': spk, 'text': piece, 'para': pi})
    # instructions, takes, cfg, pauses
    for i, c in enumerate(out):
        t = c['text']; nxt = out[i + 1] if i + 1 < len(out) else None
        cut = (bool(re.search(r"(?:\byou|\byour|\bthe|\ba)\s*(?:\u2014|-|\.\.\.|\u2026)?\s*$", t, re.I)) or bool(re.search(r'\w\s*(?:\u2014|--)\s*$', t))) and not re.search(r'[.!?]["\']?$', t)
        delta = []
        if c['speaker'] == 'narrator':
            if cut:
                delta = ['a little irritated, quick, not shouting']      # 1.4.8: the harsh line is played very mildly
            base = NARR
        else:
            delta = []                                                   # 1.4.8: humour comes from the words, not from acting
            base = LUMO
        c['instruction'] = '(' + base + (', ' + ', '.join(delta) if delta else '') + ')'
        c['text'] = numbers_to_words(t)
        c['takes'] = 3 if cut else 2 if (c['speaker'] == 'lumo' or 'flat' in c['instruction']) else 1
        c['cfg'] = 2.2 if cut else 1.8 if len(c['text']) > 150 else 2.0      # 1.4.8: milder (was 2.4 / 1.6)
        if cut or (nxt and nxt['speaker'] != c['speaker'] and nxt['para'] == c['para'] and c['speaker'] == 'lumo'):
            c['pause_after_ms'] = 0 if cut else 150
        elif i == 0:
            c['pause_after_ms'] = 200
        elif nxt and len(nxt['text'].split()) <= 5 and nxt['speaker'] == 'narrator':
            c['pause_after_ms'] = 550                                   # the deadpan beat before a punchline
        else:
            c['pause_after_ms'] = 250 if nxt and nxt['para'] != c['para'] else 200
        if cut:
            c['note'] = 'hard cut at clip end'
    return [{'i': i + 1, **{k: v for k, v in c.items() if k != 'para'}} for i, c in enumerate(out)]


def normalise(ans):
    """whatever the model answered -> (list of chunk dicts, tips)"""
    tips = ''
    items = ans
    if isinstance(ans, dict):
        tips = str(ans.get('voice_tips_fa') or ans.get('tips_fa') or '')
        items = next((ans[k] for k in ('vox', 'chunks', 'items', 'voxcpm2', 'vox_chunks', 'result') if isinstance(ans.get(k), list)), None)
        if items is None:
            items = next((v for v in ans.values() if isinstance(v, list) and v and isinstance(v[0], dict)), [])
    out = []
    for x in items or []:
        if not isinstance(x, dict):
            continue
        t = str(x.get('text') or x.get('line') or '').strip()
        if not t or _is_stage(t):
            continue
        spk = str(x.get('speaker') or 'narrator').lower()
        out.append({**x, 'i': len(out) + 1, 'speaker': 'lumo' if 'lumo' in spk else 'narrator', 'text': t,
                    'instruction': str(x.get('instruction') or ''), 'takes': x.get('takes') or 1,
                    'pause_after_ms': x.get('pause_after_ms', 200)})
    return out, tips


def _words(s):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", (s or '').lower())


def coverage(script, chunks):
    """share of the script's words (numbers excluded) that appear in the chunks, in order-insensitive form"""
    have = set(_words(' '.join(c.get('text', '') for c in chunks)))
    want = [w for w in _words(re.sub(r'(?im)^\s*(LUMO|NARRATOR)\s*:', ' ', '\n'.join(l for l in (script or '').splitlines() if not _is_stage(l))))]
    if not want:
        return 1.0
    return sum(1 for w in want if w in have) / len(want)
