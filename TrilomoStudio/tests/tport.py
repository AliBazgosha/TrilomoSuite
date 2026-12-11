"""1.2.3: the content core page (tools/core_ui_source.html) is ported into Trilomo by tools/port_ui.py, which renames names that
collide with the Trilomo shell (S -> CS, api -> capi, ...). A name after a spread ('...S.map') was missed, so the script result
crashed with «TypeError: S.map is not a function» whenever a script had title scores. Checks the generated web/content.js."""
import os, re, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(R, 'tools', 'core_ui_source.html'), encoding='utf-8').read()
out = open(os.path.join(R, 'web', 'content.js'), encoding='utf-8').read()
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


NAMES = {'S': 'CS', 'api': 'capi', 'toast': 'ctoast', 'esc': 'cesc'}
for a, b in NAMES.items():
    spread = re.findall(r'\.\.\.%s\b(?=\s*[.(])' % a, out)
    ok(not spread, '%s after a spread is renamed to %s (left: %d)' % (a, b, len(spread)))
ok('Math.max(...CS.map(s=>s.x))' in out, 'titleChips uses its own title scores (CS), not the Trilomo state (S)')
# every local "const S=" of the core page must have become CS and no bare S.map / S.find / S.length is left inside those functions
for fn in ('titleChips', 'suggHtml'):
    m = re.search(r'function %s\(r\)\{(.*?)\n(?:function|async function)' % fn, out, re.S)
    body = m.group(1) if m else ''
    ok(m and not re.search(r'(?<![\w$.])S\.(map|find|length)|\.\.\.S\.', body), '%s has no leftover S.' % fn)
# the generated file is up to date with the source (same number of these functions)
ok(src.count('function titleChips') == out.count('function titleChips') == 1, 'content.js generated from the current source')
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
