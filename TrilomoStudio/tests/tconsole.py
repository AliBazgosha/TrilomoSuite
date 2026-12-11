"""1.5.9: a Windows console (cp1252) can't print emoji -> the takes desk «اعمال» failed with
"'charmap' codec can't encode character '\\U0001f39a'". Run: python3 tests/tconsole.py"""
import os, sys, subprocess
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


env = dict(os.environ, PYTHONIOENCODING='cp1252'); env.pop('PYTHONUTF8', None)
r = subprocess.run([sys.executable, '-c', "print('\\U0001f39a')"], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
ok(r.returncode != 0 and 'charmap' in r.stderr, 'the bug is reproduced on a cp1252 console (plain print raises)')
r = subprocess.run([sys.executable, '-c', "import sys; sys.path.insert(0,'core'); import voxpipe as VP; VP._say('\\U0001f39a چسباندن'); print('after')"],
                   cwd=HERE, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
ok(r.returncode == 0 and 'after' in r.stdout, 'voxpipe default progress never raises (%s)' % r.stderr[-120:])
V = open(os.path.join(HERE, 'core', 'voxpipe.py'), encoding='utf-8').read()
ok('progress=print' not in V and V.count('progress=_say') >= 5, 'every voxpipe step uses the safe progress (choose_many, finish, render, …)')
for f in ('trilomo.py', os.path.join('core', 'engine.py')):
    src = open(os.path.join(HERE, f), encoding='utf-8').read()
    code = src[:src.index('_utf8_console()\n', src.index('def _utf8_console')) + len('_utf8_console()\n')]
    code = code[code.index('def _utf8_console'):]
    r = subprocess.run([sys.executable, '-c', 'import sys\n' + code + "print('\\U0001f39a سلام')"], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok(r.returncode == 0 and '\U0001f39a' in r.stdout, '%s: the console is switched to UTF-8 at start (emoji / Persian print fine)' % f)
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
