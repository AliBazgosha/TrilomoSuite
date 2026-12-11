"""Expression codes written inside the script (by the panel's auto mode, by hand, or by an LLM with
MASCOT_SKILL.md):

    Hey guys! [face=excited hand=wave] Welcome back. [face=thinking hand=chin] So, what happened?

A code applies from the first word after it (its time comes from the speech alignment) until the next
code changes the same thing.  Brackets without "=" ( [laughs], [music] ) are not spoken and are removed.
The clean text (no codes) is what the speech model aligns - editing codes never re-runs the alignment.
"""
import re
from . import timeline as TL

TAG_RE = re.compile(r'\[([^\[\]]*)\]')
# keys allowed inside the script (specials fx=camfix / fx=wipe stay manual: markers or the timeline file)
SCRIPT_KEYS = ('face', 'hand', 'eyes', 'look', 'intensity', 'trans', 'emph', 'handl', 'handr',
               'glovel', 'glover', 'mouthset', 'tremble', 'tilt', 'blush', 'view')
# smallest time between two changes of the same thing (seconds) - keeps it calm, no flicker
MIN_HOLD = {'face': 0.6, 'hand': 1.5, 'handl': 1.2, 'handr': 1.2, 'view': 1.0}


def has_tags(script):
    return bool(script) and any('=' in m.group(1) for m in TAG_RE.finditer(script))


def split(script):
    """-> (clean_text, [(word_index, {key: value}, line_no)], [warnings])
    word_index counts words exactly like align.normalize() does on the clean text."""
    from .align import normalize
    if not script:
        return script, [], []
    clean, tags, warn = [], [], []
    pos = 0
    for m in TAG_RE.finditer(script):
        clean.append(script[pos:m.start()])
        pos = m.end()
        body = m.group(1).strip()
        line = script.count('\n', 0, m.start()) + 1
        if '=' not in body:
            clean.append(' ')               # [laughs] etc.: not spoken
            continue
        d = {}
        for km in re.finditer(r'([A-Za-z]+)\s*=\s*([^\s,\]]+(?:,[^\s,\]]+)*)', body):
            k, v = km.group(1).lower(), km.group(2)
            if k not in SCRIPT_KEYS:
                warn.append(f'line {line}: [{body}] - "{k}" cannot be used in the script, ignored')
                continue
            d[k] = v
        clean.append(' ')
        if d:
            wi = len(normalize(''.join(clean)))
            tags.append((wi, d, line))
    clean.append(script[pos:])
    return ''.join(clean), tags, warn


def word_starts(al):
    """word index -> start time (s), from the aligned phonemes"""
    st = {}
    for p in (al or {}).get('phonemes', []):
        wi = p.get('wi')
        if wi is not None and (wi not in st or p['t0'] < st[wi]):
            st[wi] = p['t0']
    return st


def to_cues(tags, al, assets, log=print):
    """script codes -> timeline cues (same dicts as timeline.parse_text), with names checked and
    too-fast changes dropped (MIN_HOLD)."""
    if not tags:
        return []
    st = word_starts(al)
    words = sorted(st)
    dur = float((al or {}).get('duration') or 0)

    def t_of(wi):
        for w in words:                     # the tagged word, or the next word that was heard
            if w >= wi:
                return st[w]
        return max(0.0, dur - 0.5) if words else 0.0

    faces = set(assets.m['faces']) | set(assets.m.get('specials', {}))
    hands = set(assets.m['hands'])
    cues, last, dropped, bad = [], {}, 0, []
    for wi, d, line in tags:
        t = round(max(0.0, t_of(wi) - 0.04), 2)     # the change lands a hair before the word
        c = {'t': t, 'end': None, 'line': f'script line {line}'}
        for k, v in d.items():
            vl = v.lower()
            if k == 'face' and vl not in faces:
                bad.append(f'face={v}'); continue
            if k == 'hand' and vl not in hands:
                bad.append(f'hand={v}'); continue
            if k in ('handl', 'handr') and vl not in hands and vl != 'auto':
                bad.append(f'{k}={v}'); continue
            if k == 'eyes' and vl != 'off' and vl not in faces:
                bad.append(f'eyes={v}'); continue
            if k == 'view':
                from .timeline import view_name
                if view_name(vl) is None:
                    bad.append(f'view={v}'); continue
                v = vl = view_name(vl)
            if k in MIN_HOLD and k in last and t - last[k] < MIN_HOLD[k]:
                dropped += 1; continue
            if k in MIN_HOLD:
                last[k] = t
            c[k] = vl if k in ('face', 'hand', 'handl', 'handr', 'eyes', 'emph', 'mouthset') else v
        if len(c) > 3:
            cues.append(c)
    if bad:
        log('script codes ignored (unknown names): ' + ', '.join(sorted(set(bad))))
    if dropped:
        log(f'script codes: {dropped} change(s) skipped (too close to the previous one)')
    log(f'script codes: {len(cues)} expression changes from the script')
    return cues
