"""Phonemes -> mouth shapes (visemes), emphasis (long OO / long EE), smoothing.

Mouth shapes (Preston-Blair / Rhubarb style + 2 emphasis shapes):
  X rest (expression's own mouth)   A  M B P (lips pressed)
  B  teeth, small (S T K N D Z ...)  C  EH AE (medium open)
  D  AA (wide open)                  E  AO OW ER (round open)
  F  UW W (pucker)                   G  F V (teeth on lip)
  H  L (tongue up)                   OO long "oooo"    EE long "eeee"
"""

CONS = {'P': 'A', 'B': 'A', 'M': 'A', 'F': 'G', 'V': 'G', 'L': 'H', 'TH': 'H', 'DH': 'H',
        'W': 'F', 'R': 'B', 'Y': 'B', 'CH': 'B', 'JH': 'B', 'SH': 'B', 'ZH': 'B',
        'S': 'B', 'Z': 'B', 'T': 'B', 'D': 'B', 'N': 'B', 'K': 'B', 'G': 'B', 'NG': 'B', 'HH': None}
# vowel -> (first half, second half)   (diphthongs move between two shapes)
VOW = {'AA': ('D', 'D'), 'AE': ('C', 'C'), 'AH': ('C', 'C'), 'AO': ('E', 'E'), 'AW': ('D', 'F'),
       'AY': ('D', 'B'), 'EH': ('C', 'C'), 'ER': ('E', 'E'), 'EY': ('C', 'B'), 'IH': ('B', 'B'),
       'IY': ('B', 'B'), 'OW': ('E', 'F'), 'OY': ('E', 'B'), 'UH': ('F', 'F'), 'UW': ('F', 'F')}
LONG_O = {'OW', 'UW', 'AO', 'UH'}      # -> OO emphasis
LONG_I = {'IY', 'AY', 'IH', 'EY'}      # -> EE emphasis
VOWELS = set(VOW)


def redistribute(ph, cons_max=0.08):
    """CTC spikes give consonants the silence that belongs to the next vowel:
    cap consonants before a vowel and let the vowel start earlier."""
    for i in range(len(ph) - 1):
        a, b = ph[i], ph[i + 1]
        if a['ph'] not in VOWELS and b['ph'] in VOWELS and b['word'] == a['word'] or \
           (a['ph'] not in VOWELS and b['ph'] in VOWELS and abs(b['t0'] - a['t1']) < 1e-6):
            if a['t1'] - a['t0'] > cons_max:
                a['t1'] = round(a['t0'] + cons_max, 3); b['t0'] = a['t1']
    return ph


def to_visemes(ph, opts):
    """opts: emph_auto (bool), emph_min (s), exaggeration (0..2), forced [(t, 'oo'|'ee')]"""
    ex = opts.get('exaggeration', 1.0)
    ph = redistribute([dict(p) for p in ph])
    forced = list(opts.get('forced', []))
    out = []
    for i, p in enumerate(ph):
        P, t0, t1 = p['ph'], p['t0'], p['t1']
        if P in VOWELS:
            a, b = VOW[P]
            # unstressed vowels -> smaller mouth; stressed open vowels -> big D when exaggerated
            if p['stress'] == 0 and a in 'CD':
                a = b = 'B' if ex < 0.8 else 'C'
            if a == 'D' and (p['stress'] != 1 or ex < 1.2):
                a = 'Dm'
            if b == 'D':
                b = a
            emph = None
            dur = t1 - t0
            for k, (ft, kind) in enumerate(forced):
                if t0 - 0.3 <= ft <= t1 + 0.3 and ((kind == 'oo' and P in LONG_O) or (kind == 'ee' and P in LONG_I)):
                    emph = kind.upper(); forced.pop(k); break
                if kind == 'big' and t0 - 0.25 <= ft <= t1 + 0.1:     # panel 'stretch this vowel': its own big shape
                    emph = 'OO' if P in LONG_O else 'EE' if P in LONG_I else 'D'; forced.pop(k); break
            if emph is None and opts.get('emph_auto', True) and dur >= opts.get('emph_min', 0.28) and p['stress'] == 1:
                emph = 'OO' if P in LONG_O else 'EE' if P in LONG_I else None
            if emph:
                # attack with the normal shape, hold the emphasis shape, release
                att = min(0.06, dur * 0.2)
                out.append((t0, a)); out.append((t0 + att, emph)); out.append((t1, None))
            elif a != b and dur > 0.12:
                out.append((t0, a)); out.append((t0 + dur * 0.55, b)); out.append((t1, None))
            else:
                out.append((t0, a)); out.append((t1, None))
        else:
            v = CONS.get(P, 'B')
            if v is None:   # HH: shape of following vowel
                nxt = ph[i + 1]['ph'] if i + 1 < len(ph) else 'AH'
                v = VOW.get(nxt, ('C',))[0]
            out.append((t0, v)); out.append((t1, None))
    # flatten: (t, shape) list, gaps become X
    keys, last_end = [], 0.0
    for t, v in out:
        if v is None:
            last_end = t
            continue
        if keys and t - last_end > 0.09 and keys[-1][1] != 'X':
            keys.append((last_end, 'X'))
        keys.append((t, v))
    keys.append((last_end, 'X'))
    keys.sort(key=lambda k: k[0])
    return keys


def quantize(keys, fps, offset=0.0, min_frames=1):
    """Snap to a frame grid, keep M/B/P closures, drop flickers shorter than min_frames."""
    fr = {}
    for t, v in keys:
        f = int(round((t + offset) * fps))
        if f in fr and fr[f] == 'A' and v != 'A':
            # closure collides with next shape: move the next shape 1 frame later
            f += 1
        fr[f] = v
    fl = sorted(fr.items())
    res = []
    for k, (f, v) in enumerate(fl):
        nxt = fl[k + 1][0] if k + 1 < len(fl) else f + 99
        if nxt - f < min_frames and v not in ('A',):
            continue
        if res and res[-1][1] == v:
            continue
        res.append((f, v))
    # avoid single-frame wide-open pops between rest frames
    clean = []
    for k, (f, v) in enumerate(res):
        clean.append((f, v))
    return [(f / fps, v) for f, v in clean]
