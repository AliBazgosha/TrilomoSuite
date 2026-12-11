import json

from gapgpt import GapError, parse_json, strip_fence


LIST_FIELDS = {
    'write': ('title_options', 'beats', 'claims', 'lumo_cameos', 'chapters', 'changes_fa', 'unverified',
              'tags', 'pronunciations', 'lumo_canon', 'planned_done', 'self_check'),
    'ideas': ('ideas',), 'shorts': ('shorts',), 'match': ('beats',),
    'storyboard': ('shots', 'characters', 'environments', 'edit_notes_fa'),
    'review': ('rules', 'checklist', 'banned_hits', 'retention_risks_fa', 'fact_checks', 'hook_options', 'loop_options', 'top_fixes_fa'),
    'jokes': ('jokes', 'hooks', 'two_worlds', 'ladder', 'captions', 'titles', 'loop_endings'), 'story': ('proposals',),
}
PRIMARY_LIST = {'ideas': 'ideas', 'shorts': 'shorts', 'match': 'beats', 'storyboard': 'shots', 'review': 'rules', 'jokes': 'jokes', 'story': 'proposals'}
OBJECT_LIST = {'beats', 'claims', 'lumo_cameos', 'chapters', 'ideas', 'shorts', 'shots', 'characters', 'environments', 'rules', 'checklist', 'fact_checks', 'jokes', 'proposals', 'pronunciations', 'self_check'}
TEXT_FIELDS = {'title', 'title_fa', 'work_title', 'why_fa', 'script', 'rewritten', 'format_id', 'notes_fa', 'verdict_fa', 'lumo_fa', 'fact_fa',
               'character_sheet_prompt', 'consistency_fa', 'hook', 'description', 'pinned_comment', 'thumbnail_prompt', 'thumb_text'}


def read_reply(kind, raw, *, plain_script=False):
    if kind not in LIST_FIELDS:
        raise ValueError('IMPORT_KIND')
    if isinstance(raw, str):
        raw = raw.lstrip('\ufeff').strip()
        if not raw or len(raw) > 300_000:
            raise ValueError('IMPORT_SIZE')
        try:
            decoded = parse_json(raw, allow_control=True)
        except GapError:
            decoded = None
    elif isinstance(raw, (dict, list)):
        decoded = raw
        raw = json.dumps(raw, ensure_ascii=False, indent=2)
    else:
        raise ValueError('IMPORT_SIZE')
    for _ in range(3):
        if not isinstance(decoded, dict) or not isinstance(decoded.get('result'), (dict, list, str)):
            break
        decoded = decoded['result']
        if isinstance(decoded, str):
            try:
                parsed = parse_json(decoded, allow_control=True)
                decoded = parsed
            except GapError:
                break
    if isinstance(decoded, list) and kind in PRIMARY_LIST:
        decoded = {PRIMARY_LIST[kind]: decoded}
    if isinstance(decoded, str) and kind == 'write' and (plain_script or not decoded.lstrip().startswith(('{', '['))):
        return {'script': decoded.strip()} if decoded.strip() else {'raw_reply': raw}
    if not isinstance(decoded, dict):
        content = strip_fence(raw)
        if kind == 'write' and plain_script and decoded is None and not content.startswith(('{', '[')):
            return {'script': content}
        return {'raw_reply': raw}
    result = {key: val for key, val in decoded.items() if key in TEXT_FIELDS and isinstance(val, str)}
    if kind == 'review' and isinstance(decoded.get('score'), (int, float)) and 0 <= decoded['score'] <= 100:
        result['score'] = decoded['score']
    for key in LIST_FIELDS[kind]:
        values = decoded.get(key)
        if isinstance(values, list):
            if key == 'shorts':
                result[key] = [entry for value in values if isinstance(value, dict)
                               if (entry := read_reply('write', value)).get('script')]
            elif key in OBJECT_LIST:
                result[key] = [clean_row(key, value, index) for index, value in enumerate(values, 1) if isinstance(value, dict)]
            elif key == 'planned_done':
                result[key] = [value for value in values if type(value) in (str, int)]
            else:
                result[key] = [value for value in values if isinstance(value, str)]
    if kind == 'write' and not result.get('script') and result.get('rewritten'):
        result['script'] = result['rewritten']
    if not (result.get('script') if kind == 'write' else result.get(PRIMARY_LIST[kind]) or
            (kind == 'review' and any(key in result for key in ('verdict_fa', 'rewritten', 'score'))) or
            (kind == 'jokes' and any(result.get(key) for key in LIST_FIELDS[kind]))):
        result['raw_reply'] = raw
    return result


def structured_reply(kind, data, text):
    if isinstance(data, dict) and data.get('raw_reply'):
        return read_reply(kind, text) or {'raw_reply': text}
    payload = data
    for _ in range(3):
        if not isinstance(payload, dict) or not isinstance(payload.get('result'), (dict, list, str)):
            break
        payload = payload['result']
    normalized = read_reply(kind, payload) if isinstance(payload, (dict, list, str)) else {}
    if not normalized or normalized.get('raw_reply'):
        return {'raw_reply': text}
    return {**payload, **normalized} if isinstance(payload, dict) else normalized


def clean_row(key, value, index):
    row = {name: item for name, item in value.items() if item is None or isinstance(item, (str, int, float, bool))
           or (isinstance(item, list) and all(isinstance(part, str) for part in item))}
    if key == 'shots':
        row['n'] = index
        row['seconds'] = row.get('seconds') if isinstance(row.get('seconds'), (int, float)) and 0 < row['seconds'] <= 600 else 0
        for field in ('actors', 'environment_layers', 'pose_variants'):
            if isinstance(value.get(field), list):
                row[field] = [item for item in value[field][:24] if isinstance(item, dict)]
    for field in ('tags', 'sfx', 'wiki_queries', 'thumb_words'):
        if field in row and not isinstance(row[field], list):
            row.pop(field)
    if key == 'jokes':
        for field in ('setup', 'punchline', 'type'):
            row[field] = str(row.get(field) or '')
    return row
