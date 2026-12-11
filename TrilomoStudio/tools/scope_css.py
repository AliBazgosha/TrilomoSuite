import re
def split_rules(t):
    """-> list of (prelude, body) at top level; body may contain nested rules"""
    out, i, n = [], 0, len(t)
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    n = len(t)
    while i < n:
        j = t.find('{', i)
        if j < 0:
            break
        pre = t[i:j].strip()
        d, k = 1, j + 1
        while k < n and d:
            if t[k] == '{': d += 1
            elif t[k] == '}': d -= 1
            k += 1
        out.append((pre, t[j + 1:k - 1]))
        i = k
    return out

SC = '#cx'
def scope_sel(sel):
    sel = sel.strip()
    m = re.match(r'^(html|:root)(\[data-theme=?"?light"?\]|\[data-theme=light\])?\s*(.*)$', sel)
    if m and (sel.startswith('html') or sel.startswith(':root')):
        th, rest = m.group(2) or '', m.group(3).strip()
        if rest.startswith(',') or rest == '':
            return ('[data-theme=light] ' if th else '') + SC
        if rest.startswith('body'):
            rest = rest[4:].strip()
        return ('[data-theme=light] ' if th else '') + SC + (' ' + rest if rest else '')
    m = re.match(r'^body((?:[.:][\w()-]+)*)\s*(.*)$', sel)
    if m and sel.startswith('body'):
        cls, rest = m.group(1), m.group(2)
        if cls.startswith(':not'):
            return 'body%s %s %s' % (cls, SC, rest)
        return ('body%s %s' % (cls, SC) if cls else SC) + (' ' + rest if rest else '')
    if sel == '*':
        return SC + ' *'
    if sel.startswith('::'):
        return SC + ' ' + sel
    return SC + ' ' + sel

def scope(t, skip_vars=set()):
    out = []
    for pre, body in split_rules(t):
        if pre.startswith('@font-face'):
            continue
        if pre.startswith('@keyframes'):
            out.append('%s{%s}' % (pre, body)); continue
        if pre.startswith('@media') or pre.startswith('@supports'):
            out.append('%s{%s}' % (pre, scope(body, skip_vars))); continue
        sels = [x for x in re.split(r',(?![^(]*\))', pre)]
        out.append('%s{%s}' % (','.join(scope_sel(x) for x in sels), body.strip()))
    return '\n'.join(out)
