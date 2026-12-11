"""1.0 release gate: every standalone test + the name gate. Exit code 1 blocks the release (zip / Setup).
    python3 tools/release_check.py            (add --rendered to also run the browser name scan; needs a hub on 8700)"""
import os, sys, subprocess
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = ['tlumo', 'tqa', 'trouter', 'timg', 'tauto', 'tpredict', 'titerate', 'tnet', 'tlumoimg', 'tlayers', 'tmusic', 'tport', 'tv3', 'tretention', 'tpolicy2', 'tlumorule', 'tpacks', 'tpacks2', 'tmatch', 'thand', 'tgap', 'tgapweb', 'tgapnet', 'tfullskill', 'tvox', 'tgapmatch', 'tdownloads', 'tui4', 'tflowbot', 'tgapimg', 'tgemapp', 'tupscale', 'tvox2', 'tpuppet', 'tmusiclogin', 'tjaw', 'tmusiclib', 'tytcookies', 'tplainface', 'tautocont', 'tgapmain']
bad = []
for t in TESTS:
    r = subprocess.run([sys.executable, os.path.join(HERE, 'tests', t + '.py')], cwd=HERE, capture_output=True, text=True, timeout=900)
    last = (r.stdout.strip().splitlines() or ['?'])[-1]
    print('%-9s %s  %s' % (t, 'ok  ' if r.returncode == 0 else 'FAIL', last))
    if r.returncode:
        bad.append(t)
for args in (['--static'],) + ((['http://127.0.0.1:8700/'],) if '--rendered' in sys.argv else ()):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'tests', 'tnames.py')] + args, cwd=HERE, capture_output=True, text=True, timeout=900)
    print('tnames    %s  %s' % ('ok  ' if r.returncode == 0 else 'FAIL', (r.stdout.strip().splitlines() or ['?'])[-1]))
    if r.returncode:
        bad.append('tnames ' + ' '.join(args)); print(r.stdout[-2000:])
print('RELEASE %s' % ('BLOCKED: ' + ', '.join(bad) if bad else 'OK'))
sys.exit(1 if bad else 0)
