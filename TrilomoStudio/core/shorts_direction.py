import math
try:
    from . import cast_direction
except ImportError:
    import cast_direction

BODY_SHEET = ('Full-body identity turnaround, head to toe in every view, all four figures at the same scale: front, three-quarter, '
              'profile and back. Keep the complete silhouette, both hands or paws, legs, feet, tail if present, clothing and props in frame. '
              'Consistent anatomy and proportions, separate panels with generous margins, no close-ups, no cut-off limbs.')
MAPS = {'height': 'approximate', 'normal': 'approximate', 'roughness': 'material-based', 'ao': 'approximate',
        'displacement': 'optional supplied geometry'}


def duration(script, opts):
    try:
        declared = float(opts.get('duration') or opts.get('seconds') or 0)
    except (TypeError, ValueError):
        declared = 0
    if math.isfinite(declared) and 8 <= declared <= 3600:
        return declared
    try:
        from .lumoguard import script_lines
    except ImportError:
        from lumoguard import script_lines
    return max(8, 60 * sum(len(line.split()) for _, line in script_lines(str(script))) / 165)


# 1.6: one Short is edited from a handful of strong shots, not a shot every two seconds.
# A 45-60s Short lands on 8-10 cuts (one cut every ~5-6s); a shorter piece scales down.
SHOT_TARGET = 10
SHOT_SECONDS = 6.0


def bounds(seconds):
    """(minimum, target, maximum) cuts for a piece of this length. Shorts: 8-10 (max 12), never a wall of cuts."""
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        seconds = 0
    if not math.isfinite(seconds) or seconds <= 0:
        seconds = 8.0
    seconds = max(1.0, seconds)
    target = min(SHOT_TARGET, 2 + max(0, math.ceil((seconds - SHOT_SECONDS) / SHOT_SECONDS)))
    minimum = max(1, min(target, round(target * 0.8)))
    maximum = max(minimum, min(12, target + 2))
    return minimum, target, maximum


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value > 0 else 0
    except (TypeError, ValueError):
        return 0


def poses(shot):
    result = []
    candidates = shot.get('pose_variants')
    if not isinstance(candidates, list):
        return result
    for candidate in candidates[:8]:
        if not isinstance(candidate, dict):
            continue
        at = _number(candidate.get('at'))
        pose = str(candidate.get('pose') or '').strip()[:400]
        if .15 <= at <= .9 and pose and not any(abs(at - item['at']) < .15 or pose == item['pose'] for item in result):
            result.append({'at': at, 'pose': pose})
        if len(result) == 2:
            break
    return sorted(result, key=lambda item: item['at'])


def bind_assets(item, shot):
    if not shot.get('look_prompt') and 'map_plan' not in shot:
        return item
    if shot.get('uses_character') is False:
        return {**item, 'no_cast': True}
    if not shot.get('look_prompt'):
        return item
    return {**item, 'prompt': shot['bg_image_prompt'], 'role': 'plate', 'refs': [ref for ref in item.get('refs', []) if ref != '00'],
            'char': shot['char_image_prompt'], 'sep': 1, 'look': shot['look_prompt'], 'poses': poses(shot),
            'dir': {key: value for key, value in (shot.get('dir') or {}).items() if key != 'why'},
            **({'bg_from': str(shot['bg_from']), 'crop': dict(shot['bg_crop'])}
               if shot.get('bg_from') and isinstance(shot.get('bg_crop'), dict) else {})}


def uses_sheet_rig(has_character, actors, puppet_enabled):
    return bool(has_character and (actors or puppet_enabled))


def _staged_motion(shot):
    blocking = str(shot.get('actor_blocking') or '').strip().lower().rstrip('.')
    return bool(blocking not in ('', 'none', 'no movement', 'static', 'n/a') or poses(shot) or any(
        isinstance(actor, dict) and isinstance(actor.get('blocking'), list) and len(actor['blocking']) > 1
        for actor in (shot.get('actors') or [])))


def _beat(shot):
    beat = str(shot.get('beat') or '').strip().lower()
    return beat if beat in ('hook', 'setup', 'escalation', 'action', 'reaction', 'reveal', 'payoff', 'detail') else ''


def _reframe(shot, previous):
    current = previous.get('distance') or shot.get('distance') or 'MS'
    if _beat(previous) in ('reaction', 'reveal', 'payoff'):
        frames = ('MCU', 'CU', 'MS')
    elif shot.get('uses_character') is False:
        frames = ('WS', 'MS')
    else:
        frames = {'ECU': ('MCU', 'MS'), 'CU': ('MS', 'MCU'), 'MCU': ('MS', 'MLS'), 'MS': ('MCU', 'MLS'),
                  'MLS': ('MS', 'FS'), 'FS': ('MLS', 'MS'), 'WS': ('FS', 'MS'), 'EWS': ('WS', 'FS')}.get(current, ('MS', 'MCU'))
    shot['distance'] = next(frame for frame in frames if frame != current)
    shot['camera'] = f"{shot['distance']} framing; keep the same camera side and screen direction"
    shot.pop('dir', None)
    if isinstance(shot.get('actors'), list):
        shot['actors'] = [{**actor, 'dist': shot['distance']} if isinstance(actor, dict) else actor for actor in shot['actors']]


def pace(board, lines, seconds, make_maps=False):
    if not isinstance(board, dict) or not board.get('shots'):
        return board
    shots = [dict(shot) for shot in board['shots'] if isinstance(shot, dict) and str(shot.get('line') or '').strip()]
    if not shots:
        return board
    transcript = ' '.join(text for _, text in lines if text.strip())
    words = transcript.split()
    if words and ' '.join(' '.join(shot['line'].split()) for shot in shots) != transcript:
        weights = [len(shot['line'].split()) for shot in shots]
        total, accumulated, start = sum(weights), 0, 0
        for shot, weight in zip(shots, weights):
            accumulated += weight
            stop = round(len(words) * accumulated / total)
            shot['line'] = ' '.join(words[start:stop])
            start = stop
        shots = [shot for shot in shots if shot['line']]
    minimum, target, maximum = bounds(seconds)
    word_count = sum(len(shot['line'].split()) for shot in shots)
    target = min(word_count, target)
    while len(shots) > target:
        index = min(range(len(shots) - 1), key=lambda idx: (
            shots[idx].get('env') != shots[idx + 1].get('env'),
            bool(shots[idx + 1].get('key_shot') or _staged_motion(shots[idx + 1]) or _beat(shots[idx + 1]) in ('reveal', 'payoff')),
            len(shots[idx]['line'].split()) + len(shots[idx + 1]['line'].split())))
        first, second = shots[index:index + 2]
        first['line'] += ' ' + second['line']
        first['lumo_over'] = bool(first.get('lumo_over') or second.get('lumo_over'))
        first['seconds'] = _number(first.get('seconds')) + _number(second.get('seconds'))
        shots.pop(index + 1)
    while len(shots) < target:
        candidates = [index for index, shot in enumerate(shots) if not _staged_motion(shot) and len(shot['line'].split()) >= 2]
        if not candidates:
            break
        index = max(candidates, key=lambda idx: (len(shots[idx]['line'].split()),
                                                  not (shots[idx].get('key_shot') or _beat(shots[idx]) in ('reveal', 'payoff'))))
        first = shots[index]
        tokens = first['line'].split()
        if len(tokens) < 2:
            break
        midpoint = len(tokens) / 2
        split = min(range(1, len(tokens)), key=lambda idx: (abs(idx - midpoint) -
                    (1.25 if tokens[idx - 1].endswith((',', ';', ':', '،', '.', '?', '؟', '!')) else 0)))
        spoken = _number(first.get('seconds'))
        original = {**first}
        first.update(line=' '.join(tokens[:split]), seconds=spoken * split / len(tokens))
        second = {**original, 'line': ' '.join(tokens[split:]), 'seconds': spoken * (len(tokens) - split) / len(tokens),
                  'key_shot': False, 'beat': '', 'sfx': [], 'caption': '', 'cut_reason': 'reframe'}
        _reframe(second, first)
        shots.insert(index + 1, second)
    weights = [len(shot['line'].split()) for shot in shots]
    uniform = seconds / len(shots)
    beat_scale = {'hook': .90, 'setup': .96, 'escalation': .96, 'action': .98, 'reaction': 1.11,
                  'reveal': 1.16, 'payoff': 1.17, 'detail': .96}
    raw = [max(.76 * uniform, min(1.29 * uniform, (.55 * seconds * weight / sum(weights) + .45 * uniform) *
                                    beat_scale.get(_beat(shot), 1.0))) for shot, weight in zip(shots, weights)]
    factor = seconds / sum(raw)
    elapsed = 0
    for index, (shot, planned) in enumerate(zip(shots, raw), 1):
        shot['n'] = index
        start = round(elapsed, 2)
        elapsed += planned * factor
        shot['start'] = start
        shot['end'] = round(elapsed if index < len(shots) else seconds, 2)
        shot['seconds'] = round(shot['end'] - start, 2)
        shot['map_plan'] = dict(MAPS) if make_maps and shot.get('uses_character') is not False else {}
        shot['depth_planes'] = True
        shot['cut_reason'] = shot.get('cut_reason') or 'story beat'
    board['shots'] = shots
    cast_direction.bind(board)
    for shot in shots:
        if shot.get('uses_character') is False:
            shot['map_plan'] = {}
    board['production'] = {'version': 1, 'duration': round(seconds, 2), 'shots': len(shots), 'target': target,
                           'min': minimum, 'max': maximum}
    if not board.get('character_sheet_prompt'):
        lead = next((shot for shot in shots if shot.get('uses_character') is not False), None)
        if lead:
            board['character_sheet_prompt'] = str(lead.get('char_prompt') or 'Draw the main character as designed in this story: ' +
                                                  str(lead.get('image_prompt') or lead['line']))[:900]
    if board.get('character_sheet_prompt') and BODY_SHEET not in board['character_sheet_prompt']:
        board['character_sheet_prompt'] = str(board['character_sheet_prompt']) + ' ' + BODY_SHEET
    cast = cast_direction.roster(board)
    if board.get('character_sheet_prompt') and cast_direction.ATLAS not in board['character_sheet_prompt']:
        identity = ' | '.join(f"{actor['id']}: {actor['name']}, {actor['species']}. {actor['sheet_prompt']}" for actor in cast)
        board['character_sheet_prompt'] += (' Include front, left and right three-quarter, left and right profile, and back. ' +
                                            ('Each identity needs clearly separated rows. Cast: ' + identity + '. ' if identity else '') +
                                            cast_direction.ATLAS)
    return board
