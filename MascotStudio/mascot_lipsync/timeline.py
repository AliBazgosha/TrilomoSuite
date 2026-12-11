"""Timeline parser: plain text file and/or AE marker list -> event lists.

Text format (one cue per line, hundredth-of-a-second precision):
    # comment
    00:00.00  face=normal hand=crossed
    00:12.35  face=gigachad hand=point_cam
    00:14.00-00:16.50  hand=wave          (range: returns to the previous pose after)
    00:15.20  emph=oo                     (force a long-O mouth on the nearest O vowel)
    00:18.00  face=kawaii intensity=0.8 look=0.4,-0.2 trans=0.3
    00:20.00-00:26.00  eyes=sleepy        (eye lock: these eyes/brows stay while the face changes; eyes=off ends it)
    00:30.00  handL=wave gloveR=fist      (one hand only; a later hand= resets the single-hand picks)
    00:31.00-00:33.00  mouth=happy:C      (hold one drawn mouth, lip-sync paused)
Times may be  ss.cc | mm:ss.cc | hh:mm:ss.cc
AE markers use the same "key=value" text in the marker comment.
"""
import re

VIEWS = ('34', 'mirror', 'front', 'back')


def view_name(v):
    """'34' / '3/4' / '34 (normal)' / 'mirror' / 'other side' ... -> '34' | 'mirror' (None = unknown)"""
    v = str(v or '').strip().lower()
    if not v or v.startswith('auto'):
        return None
    if v.startswith('mirror') or v.startswith('other') or v in ('m', 'flip', 'left', 'otherside'):
        return 'mirror'
    if v.startswith('front') or v in ('f', 'face', 'camera', 'cam'):
        return 'front'
    if v.startswith('back') or v in ('b', 'behind', 'butt', 'rear'):
        return 'back'
    if v.replace('/', '').startswith('34') or v in ('normal', 'right', 'default'):
        return '34'
    return None

KEYS = {'face', 'hand', 'eyes', 'emph', 'look', 'intensity', 'trans', 'blush', 'tremble', 'tilt', 'mouthset', 'blink',
        'fx', 'dir',   # fx / dir: After Effects specials (camfix, wipe) - handled by the AE panel
        'handl', 'handr', 'glovel', 'glover', 'rigl', 'rigr', 'mouth',
        'view',
        'show', 'in', 'out', 'wave', 'pin'}   # 1.9: show in=slide out=slide = when Lumo is on screen (marker length = how long)   # view=34 (normal 3/4) | mirror (true other side) | front | back - a quick drawn turn between them
# single hands (screen left / right):  handL=wave  gloveR=fist  rigL=300,520,230,360 (elbow x,y wrist x,y) | rigL=off
# held mouth (lip-sync paused):        mouth=happy:C | mouth=closed | mouth=auto
SIDE_KEYS = ('handl', 'handr', 'glovel', 'glover', 'rigl', 'rigr')


def parse_time(s):
    s = s.strip().replace(',', '.')
    parts = s.split(':')
    t = 0.0
    for p in parts:
        t = t * 60 + float(p)
    return round(t, 2)


def parse_cmd(text):
    d = {}
    if re.match(r'^\s*show\b(?!\s*=)', text or '', re.I):      # 1.9: "show in=slide out=pop"
        d['show'] = '1'
    for m in re.finditer(r'(\w+)\s*=\s*([^\s]+)', text):
        k, v = m.group(1).lower(), m.group(2)
        if k not in KEYS:
            raise ValueError(f'unknown key "{k}" (known: {", ".join(sorted(KEYS))})')
        d[k] = v
    return d


def parse_text(src):
    cues = []
    for n, line in enumerate(src.splitlines(), 1):
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        m = re.match(r'^([\d:.,]+)(?:\s*-\s*([\d:.,]+))?\s+(.*)$', line)
        if not m:
            raise ValueError(f'line {n}: cannot read "{line}"')
        t0 = parse_time(m.group(1))
        t1 = parse_time(m.group(2)) if m.group(2) else None
        cues.append({'t': t0, 'end': t1, **parse_cmd(m.group(3)), 'line': n})
    return cues


def parse_markers(markers):
    """markers: [{'time': seconds, 'comment': 'face=x hand=y', 'duration': s}] (exported by the AE panel)."""
    cues = []
    for mk in markers:
        d = parse_cmd(mk.get('comment', ''))
        if not d:
            continue
        dur = mk.get('duration', 0) or 0
        cues.append({'t': round(mk['time'], 2), 'end': round(mk['time'] + dur, 2) if dur > 0 else None, **d})
    return cues


def build_tracks(cues, duration, defaults):
    """-> dict of tracks: key -> [(t, value)] sorted, ranges expanded."""
    tracks = {k: [] for k in ('face', 'hand', 'eyes', 'look', 'intensity', 'trans', 'blush', 'tremble', 'tilt', 'mouthset', 'blink',
                              'mouth', 'view') + SIDE_KEYS}
    forced = []
    for k in tracks:
        if k in defaults:
            tracks[k].append((0.0, defaults[k]))
    for c in sorted(cues, key=lambda c: c['t']):
        if 'hand' in c:                     # a whole pose resets the single-hand picks of the timeline
            for k in SIDE_KEYS:
                if k not in c:
                    tracks[k].append((c['t'], 'auto'))
        for k, v in c.items():
            if k == 'emph':
                forced.append((c['t'], v.lower()))
            elif k in tracks:
                tracks[k].append((c['t'], v))
                if c.get('end') is not None:
                    tracks[k].append((c['end'], '__prev__'))
    for k, tr in tracks.items():
        tr.sort(key=lambda x: x[0])
        res = []
        for t, v in tr:
            if v == '__prev__':
                prev = [vv for tt, vv in res[:-1]] or [defaults.get(k)]
                v = prev[-1]
            if res and abs(res[-1][0] - t) < 1e-6:
                res[-1] = (t, v)
            else:
                res.append((t, v))
        tracks[k] = res
    return tracks, forced


def value_at(track, t, default=None):
    v = default
    for tt, vv in track:
        if tt <= t + 1e-9:
            v = vv
        else:
            break
    return v


def apply_overrides(track, ov):
    """ov: [(t, value or None)] from After Effects dropdown keyframes (None = 'auto' = use the timeline).
    Returns the merged track."""
    if not ov:
        return track
    ov = sorted(ov, key=lambda x: x[0])
    times = sorted(set([t for t, _ in track] + [t for t, _ in ov]))
    out = []
    for t in times:
        o = value_at(ov, t, None)
        v = o if o not in (None, '', 'auto') else value_at(track, t, None)
        if v is None:
            continue
        if not out or out[-1][1] != v:
            out.append((t, v))
    return out


def merge_optional(track, ov):
    """Like apply_overrides, for tracks where 'nothing' is a real value (single hands, gloves, rig,
    mouth): None / 'auto' / 'off' = follow the timeline (which itself may be 'auto')."""
    norm = lambda v: None if v in (None, '', 'auto', 'off') else v
    track = [(t, norm(v)) for t, v in track]
    if not ov:
        return track
    ov = sorted(ov, key=lambda x: x[0])
    times = sorted(set([t for t, _ in track] + [t for t, _ in ov]))
    out = []
    for t in times:
        o = norm(value_at(ov, t, None))
        v = o if o is not None else value_at(track, t, None)
        if not out or out[-1][1] != v:
            out.append((t, v))
    return out
