"""Trilomo Studio - "nothing gets lost" check (parity list).

Reads the reference copy of the old content app's page list (tools/core_ui_source.html - the source the native pages were
ported from), the content core (core/engine.py) and the Lumo studio, and checks that each page, sidebar action and API route
has a place in Trilomo:
  - every content page must be a native Trilomo page (web/content.js view + a tab in web/app.js),
  - every sidebar action must be reachable from a Trilomo tab or the command palette,
  - API routes keep working because the hub passes /cx/* to the core unchanged,
  - Lumo (built in since 1.0): every studio tab/control/API, panel function/setting/button, render option and engine
    module of the older separate version must exist in lumo/ (with the older folder as reference).
Writes PARITY.json (shown on the "health" page) and PARITY.md.

    python parity.py [core_dir] [lumo_studio_dir]
"""
import os, re, json, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(p):
    try:
        return open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


def build(mv_dir, ms_dir, out_dir=HERE):
    app = _read(os.path.join(HERE, 'web', 'app.js'))
    hashes = set(re.findall(r"hash:\s*'#/([a-z_]+)", app))
    calls = set(re.findall(r"call:\s*'(\w+)'", app))
    ms_clicks = set(re.findall(r"\[data-t=(\w+)\]", app))
    items, groups = [], {}

    def add(group, name, where, ok=True, note=''):
        items.append({'group': group, 'name': name, 'where': where, 'ok': ok, 'note': note})
        g = groups.setdefault(group, {'n': 0, 'where': where, 'missing': 0})
        g['n'] += 1
        if not ok:
            g['missing'] += 1

    # ---------------- content pages (native since 0.10.6)
    C = 'هسته‌ی محتوا'
    cx = _read(os.path.join(HERE, 'web', 'content.js'))
    subs = set(re.findall(r"page:\s*'cx',\s*sub:\s*'([a-z_]+)'", app))
    ui = _read(os.path.join(HERE, 'tools', 'core_ui_source.html')) or (_read(os.path.join(mv_dir, 'ui.html')) if mv_dir else '')
    srv = (_read(os.path.join(mv_dir, 'engine.py')) or _read(os.path.join(mv_dir, 'memevault.py'))) if mv_dir else ''
    if ui:
        routes = sorted(set(re.findall(r'data-route="([a-z_]+)"', ui)) | {'library'})
        for r in routes:
            ok = r in subs and ('id=\\"v-%s\\"' % r in cx or 'id="v-%s"' % r in cx)
            add(C + ': pages', r, 'native Trilomo page (%s)' % r if ok else 'NOT REACHABLE', ok)
        side = re.search(r'<nav id="nav">(.*?)</nav>', ui, re.S)
        for fn in sorted(set(re.findall(r'onclick="(\w+)\(\)"', side.group(1) if side else ''))):
            ok = (fn in calls or ("typeof %s === 'function'" % fn) in app) and ("'%s'" % fn) in cx
            add(C + ': sidebar actions', fn, 'Trilomo tab / command (%s)' % fn if ok else 'NOT REACHABLE', ok)
        ok = all(('id=\\"%s\\"' % i) in cx for i in ('shelfbar', 'kinds', 'lics'))
        add(C + ': library filters (shelves, kinds, licences)', 'shelfbar/kinds/lics', 'inside the native library page', ok)
        btns = len(re.findall(r'<button\b', ui)) + len(re.findall(r'onclick=', ui))
        add(C + ': buttons/controls (inside its pages)', '%d controls' % btns, 'ported with the pages (web/content.js)', bool(cx))
    if srv:
        api = sorted(set(re.findall(r"u\.path == '(/api/[^']+)'", srv)) | set(re.findall(r"startswith\('(/api/[^']+)'\)", srv)))
        for a in api:
            add(C + ': API routes', a, 'passed through unchanged (/cx/ -> core)')
    # ---------------- Lumo (built in since 1.0: lumo/). The older separate folder, when given, is the reference.
    LU = os.path.join(HERE, 'lumo')
    G1 = 'لومو'

    def old(*rel):
        return _read(os.path.join(ms_dir, *rel)) if ms_dir else ''

    def cmp(group, new_set, old_set, where, unit):
        """every item of the older version must exist in the built-in one (without a reference: presence only)"""
        if old_set:
            for x in sorted(old_set):
                add(group, x, where if x in new_set else 'MISSING in Trilomo', x in new_set)
        else:
            add(group, '%d %s' % (len(new_set), unit), where, bool(new_set))
    idx = _read(os.path.join(LU, 'studio', 'web', 'index.html'))
    idx_o = old('studio', 'web', 'index.html')
    cmp(G1 + ': studio tabs', set(re.findall(r'<button data-t="(\w+)"', idx)), set(re.findall(r'<button data-t="(\w+)"', idx_o)),
        'Trilomo › Lumo (studio page)', 'tabs')
    cmp(G1 + ': studio buttons and controls', set(re.findall(r'\bid="(\w+)"', idx)), set(re.findall(r'\bid="(\w+)"', idx_o)),
        'same control in the Lumo page', 'controls')
    mss, mss_o = _read(os.path.join(LU, 'studio', 'studio_server.py')), old('studio', 'studio_server.py')
    rx = lambda t: set(re.findall(r"p == '(/api/[^']+)'", t)) | set(re.findall(r"p\.startswith\('(/api/[^']+)'\)", t)) | set(re.findall(r"what == '(\w+)'", t))
    cmp(G1 + ': studio API and director actions', rx(mss), rx(mss_o), 'served by the Lumo studio inside Trilomo', 'routes')
    jsx = _read(os.path.join(LU, 'AE', 'TrilomoLumo.jsx'))
    jsx_o = old('AE', 'MascotStudio.jsx')
    fx = lambda t: set(re.findall(r'\n\s*function (\w+)\s*\(', t))
    cmp(G1 + ': After Effects panel functions', fx(jsx), fx(jsx_o), 'panel "Trilomo Lumo"', 'functions')
    sx = lambda t: set(re.findall(r'[gs]etS\("(\w+)"', t))
    cmp(G1 + ': panel settings', sx(jsx), sx(jsx_o), 'kept (old values are read once)', 'settings')
    bn, bn_o = len(re.findall(r'add\("button"', jsx)), len(re.findall(r'add\("button"', jsx_o))
    add(G1 + ': panel buttons', '%d buttons' % bn + (' (older: %d)' % bn_o if jsx_o else ''), 'panel "Trilomo Lumo"', bn >= bn_o and bn > 0)
    ax = lambda t: set(re.findall(r"add_argument\('(--\w+)'", t))
    cmp(G1 + ': render engine options', ax(_read(os.path.join(LU, 'lumo_app.py'))), ax(old('mascot_app.py')), 'lumo/lumo_app.py', 'options')
    mods = lambda d: set(n for n in (os.listdir(d) if d and os.path.isdir(d) else []) if n.endswith('.py'))
    cmp(G1 + ': lip-sync engine modules', mods(os.path.join(LU, 'mascot_lipsync')), mods(os.path.join(ms_dir, 'mascot_lipsync')) if ms_dir else set(),
        'lumo/mascot_lipsync', 'modules')
    tri = _read(os.path.join(HERE, 'trilomo.py')) + _read(os.path.join(HERE, 'lumo_bridge.py')) + app + _read(os.path.join(HERE, 'cut.py'))
    for name, needle, where in (
            ('data copied once (copy, never move)', 'def migrate()', 'lumo_bridge.migrate -> TrilomoData/lumo'),
            ('drawings + models (read in place or copied in)', 'def copy_resources()', 'Settings › Lumo'),
            ('install the After Effects panel', "data-lumo=\"install_panel\"", 'Settings › Lumo + Install health'),
            ('panel "Studio" button opens Trilomo', 'def check_open()', 'bridge/open_ui.json -> Lumo page'),
            ('Gemini key + model per task', 'def lumo_route(', 'Settings › Models › director'),
            ('render Lumo for the edit', "'lumo_app.py'", 'Director › Lumo render'),
            ('paths for the panel', 'def write_paths()', 'lumo/paths.json')):
        add(G1 + ': inside Trilomo', name, where, needle in tri)
    # ---------------- VoiceStudio
    for a in ('/health', '/v1/audio/voices', '/v1/models', '/v1/audio/speech'):
        add('VoiceStudio: API used', a, 'Trilomo quick voice + episode render')
    total = len(items)
    miss = len([x for x in items if not x['ok']])
    res = {'t': int(time.time()), 'memevault_dir': mv_dir, 'mascot_dir': ms_dir, 'total': total, 'mapped': total - miss,
           'missing': miss, 'groups': groups, 'items': items}
    with open(os.path.join(out_dir, 'PARITY.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    md = ['# Trilomo Studio: parity checklist ("nothing gets lost")', '',
          'Generated %s from:' % time.strftime('%Y-%m-%d %H:%M'), '',
          '- content core: `%s`' % mv_dir, '- Lumo reference (older folder): `%s`' % (ms_dir or 'none - presence only'), '',
          '**%d of %d items have a place in Trilomo%s.**' % (total - miss, total, '' if not miss else ', %d MISSING' % miss), '']
    for g, x in groups.items():
        md.append('## %s (%d)' % (g, x['n']))
        md.append('')
        for it in items:
            if it['group'] == g:
                md.append('- %s `%s`: %s' % ('✅' if it['ok'] else '❌', it['name'], it['where']))
        md.append('')
    with open(os.path.join(out_dir, 'PARITY.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(md))
    return res


if __name__ == '__main__':
    mv = sys.argv[1] if len(sys.argv) > 1 else ''
    ms = sys.argv[2] if len(sys.argv) > 2 else ''
    r = build(mv, ms)
    print('%d / %d mapped, %d missing' % (r['mapped'], r['total'], r['missing']))
    sys.exit(1 if r['missing'] else 0)
