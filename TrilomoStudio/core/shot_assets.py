def asset_role(item):
    if item.get('role') in ('plate', 'cutout', 'layer', 'composite', 'reference'):
        return item['role']
    if item.get('kind') == 'ref':
        return 'reference'
    if item.get('kind') == 'green':
        return 'cutout'
    if item.get('sep') or item.get('separate'):
        return 'plate'
    return 'composite'


def judge_rules(role):
    return {
        'plate': 'Environment plate BEFORE animation: all leads and independently animated actors MUST be absent. Judge framing, place, lighting and space for the animation, not lead identity, action or missing anatomy. Explicitly requested stationary supporting actors may stay. A visible lead makes the plate unusable.',
        'cutout': 'Isolated actor BEFORE compositing: match identity, materials, pose, camera and reference light direction. No environment, floor or baked cast shadow. Where specified, the plain face is deliberate.',
        'layer': 'Registered environment layer: judge silhouette, placement relative to its input plate and absence of unrelated objects or leads.',
        'reference': 'Judge the requested reference rather than expecting a finished shot.',
        'composite': 'Judge only the actors requested, the camera, depth, lighting and scene continuity.',
    }.get(role, '')
