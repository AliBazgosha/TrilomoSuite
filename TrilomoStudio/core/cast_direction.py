"""Storyboard cast and independently directed cutout actors."""
import math
import re

try:
    from . import direction
except ImportError:
    import direction

LEAD = 'lead'
PLANS = ('biped', 'quadruped', 'bird', 'fish', 'arthropod', 'serpent')
EYES = ('open', 'wide', 'half', 'squint', 'closed', 'happy', 'squeeze', 'sad', 'angry')
BROWS = ('neutral', 'raised', 'angry', 'sad', 'skeptical', 'low')
ATLAS = ('For each approved full-body view, provide matching cutout parts in a separate strip beside the assembled figure: '
         'torso/hips, neck and head separately, and each visible arm as upper arm, forearm, hand; each visible leg as thigh, '
         'shin and foot. For nonhuman animals use their real anatomy: fore/hind paws, wings, fins, tail, antennae or body '
         'segments as appropriate. Same scale, camera and shape as the assembly, with overlap past every joint. Keep the '
         'assembled figures visually separate from the parts; no outlines, labels or body parts touching another panel.')


def number(value, default, low, high):
    try:
        value = float(value)
        return min(high, max(low, value)) if math.isfinite(value) else default
    except (TypeError, ValueError):
        return default


def roster(board):
    result = []
    raw = board.get('characters')
    for item in (raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        token = str(item.get('id') or '').strip().lower()
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,23}', token) or token in ('lumo', 'trilomo') or any(row['id'] == token for row in result):
            continue
        result.append({'id': token, 'name': str(item.get('name') or token)[:80],
                       'species': str(item.get('species') or '')[:100],
                       'plan': item.get('plan') if item.get('plan') in PLANS else '',
                       'sheet_prompt': str(item.get('sheet_prompt') or '')[:1200]})
        if len(result) == 3:
            break
    return result


def actors(shot, cast=None):
    if shot.get('uses_character') is False:
        return []
    raw = shot.get('actors')
    allowed = {row['id'] for row in cast} if cast else None
    if not isinstance(raw, list):
        raw = [{'id': cast[0]['id'] if cast else LEAD}]
    result = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        token = str(item.get('id') or '').strip().lower()
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,23}', token) or token in ('lumo', 'trilomo') or (allowed and token not in allowed) or any(row['id'] == token for row in result):
            continue
        directory = shot.get('dir') or {}
        detail = {}
        for key, values, fallback in (('view', direction.VIEWS, 'front'), ('dist', direction.DISTS, 'FS'),
                                      ('angle', direction.ANGLES, 'eye'), ('emotion', direction.EMOTIONS, 'neutral'),
                                      ('gaze', direction.GAZES, 'camera'), ('pos', ('left', 'center', 'right'), 'center')):
            value = item.get(key)
            if value in values:
                detail[key] = value
            elif directory.get(key) in values:
                detail[key] = directory[key]
            elif shot.get('distance' if key == 'dist' else key) in values:
                detail[key] = shot['distance' if key == 'dist' else key]
            else:
                detail[key] = fallback
        detail['intensity'] = number(item.get('intensity', directory.get('intensity')), .6, 0, 1)
        detail['event'] = str(item.get('action') or item.get('event') or shot.get('event') or '')[:400]
        motion = {}
        for point in item.get('blocking') if isinstance(item.get('blocking'), list) else []:
            if not isinstance(point, dict):
                continue
            at = number(point.get('at'), -1, 0, 1)
            if at < 0:
                continue
            clean = {'at': at}
            for field, low, high in (('x', -1, 2), ('y', -1, 2), ('scale', .01, 2), ('depth', 0, 1), ('angle', -180, 180)):
                candidate = number(point.get(field), None, low, high)
                if candidate is not None:
                    clean[field] = candidate
            motion[at] = clean
            if len(motion) >= 12:
                break
        result.append({'id': token, **detail, 'blocking': [motion[at] for at in sorted(motion)],
                       'dialogue': str(item.get('dialogue') or '')[:400], 'speaks': item.get('speaks') is True,
                       'eye': item.get('eye') if item.get('eye') in EYES else '',
                       'brow': item.get('brow') if isinstance(item.get('brow'), str) else ''})
        if len(result) == 3:
            break
    if len(result) > 1:
        for index, actor in enumerate(result):
            source = next(item for item in raw if isinstance(item, dict) and str(item.get('id') or '').lower().strip() == actor['id'])
            if source.get('pos') not in ('left', 'center', 'right'):
                actor['pos'] = ('left', 'right', 'center')[index]
    return result


def describe(shot):
    return '; '.join(f"{actor['id']}: {actor['view']}, {actor['dist']}, {actor['pos']}, gaze {actor['gaze']}, "
                     f"{actor['emotion']}, {actor['event']}, blocking {actor['blocking']}" for actor in shot.get('actors') or [])


def bind(board):
    cast = roster(board)
    if not cast:
        return board
    board['characters'] = cast
    for shot in board.get('shots') or []:
        if isinstance(shot, dict):
            shot['actors'] = actors(shot, cast)
            shot['uses_character'] = bool(shot['actors'])
    return board
