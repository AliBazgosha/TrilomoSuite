"""1.0 Lumo merge - standalone test (no hub, no After Effects, no torch): python3 tests/tlumo.py
Checks: paths.json, one-time copy (never move / never overwrite), resource copy, the Studio server inside Trilomo
(key + model of Trilomo, free-only, never exits), the panel's open request, the After Effects files (names, wiring),
the updater's Lumo health + protected paths.json, the render command of cut.py."""
import os, sys, json, time, tempfile, shutil, re, subprocess, urllib.request
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp()
os.environ['HOME'] = os.path.join(TMP, 'home')                 # appdata() of non-Windows = ~/.trilomo_appdata
os.makedirs(os.environ['HOME'])
RES = []


def ok(name, cond, extra=''):
    RES.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + (('  ' + str(extra)) if extra and not cond else ''))


import lumo_bridge as L
OLD = os.path.join(TMP, 'OldLumoTool')
for d in ('studio', 'assets/faces', 'assets_photo', 'ui', 'nltk_data', 'models/torch', 'projects/ep1', '.venv/bin'):
    os.makedirs(os.path.join(OLD, d), exist_ok=True)
open(os.path.join(OLD, 'studio', 'studio_server.py'), 'w').write("VERSION = '1.10.3'\n")
open(os.path.join(OLD, 'ui', 'catalog.json'), 'w').write(json.dumps({'poses': ['idle', 'wave'], 'faces': ['happy', 'sad', 'grossup']}))
open(os.path.join(OLD, 'assets', 'faces', 'happy.png'), 'wb').write(b'png')
open(os.path.join(OLD, 'projects', 'ep1', 'map.json'), 'w').write('{"old": 1}')
open(os.path.join(OLD, '.venv', 'bin', 'python'), 'w').write('')
OA = os.path.join(os.environ['HOME'], '.mascotstudio_appdata', 'MascotStudio')
os.makedirs(os.path.join(OA, 'occ'))
open(os.path.join(OA, 'occ', 'mask.png'), 'wb').write(b'm')
open(os.path.join(OA, 'ai.json'), 'w').write(json.dumps({'key': '', 'model': 'gemini-3.8-flash', 'used': 2}))
DATA = os.path.join(TMP, 'TrilomoData')
CFG = {}
LOGS = []
OPENED = []
L.init(log=lambda *a: LOGS.append(a), cfg=lambda: CFG, data_home=lambda: DATA, old_dir=lambda: OLD,
       venv_python=lambda d: sys.executable, key=lambda: 'AQ.trilomo-key-1234', route=lambda kind: 'gemini-3.1-flash-lite',
       count=lambda: LOGS.append(('count',)), on_open=lambda pg: OPENED.append(pg))
pj = os.path.join(L.LUMO, 'paths.json')
had = open(pj, encoding='utf-8').read() if os.path.isfile(pj) else None

try:
    # ------------------------------------------------ paths
    ok('res = old folder (read in place)', L.res_dir() == os.path.abspath(OLD))
    ok('python = old .venv (already has torch)', L.python() == os.path.join(OLD, '.venv', 'bin', 'python'))
    CFG['lumo_python'] = sys.executable
    ok('python: settings override wins', L.python() == sys.executable)
    p = L.write_paths()
    j = json.load(open(pj, encoding='utf-8'))
    ok('paths.json keys python/res/data/bridge', all(k in j for k in ('python', 'res', 'data', 'bridge', 'nltk', 'models', 'cache')))
    ok('paths.json data = TrilomoData/lumo', j['data'] == os.path.join(DATA, 'lumo'))
    ok('paths.json bridge = appdata/Trilomo/lumo/bridge', j['bridge'].replace('\\', '/').endswith('Trilomo/lumo/bridge'))
    t0 = os.path.getmtime(pj); time.sleep(0.05); L.write_paths()
    ok('paths.json not rewritten when unchanged', os.path.getmtime(pj) == t0)
    jsx_re = re.compile('"res"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)"')                   # the regex of lumoPath() in the panel
    ok('panel regex reads res', jsx_re.search(open(pj, encoding='utf-8').read()).group(1).replace('\\\\', '\\') == j['res'])

    # ------------------------------------------------ migration (copy, never move, never overwrite)
    ok('needs migration at first', L.needs_migration())
    os.makedirs(L.data_dir(), exist_ok=True)
    r = L.migrate()
    ok('occ copied to appdata/Trilomo/lumo/occ', os.path.isfile(L.lumo_app_dir('occ', 'mask.png')))
    ok('projects copied to TrilomoData/lumo/projects', os.path.isfile(L.data_dir('projects', 'ep1', 'map.json')))
    ok('ai.json copied', json.load(open(L.data_dir('ai.json')))['model'] == 'gemini-3.8-flash')
    ok('old files still there (copy, not move)', os.path.isfile(os.path.join(OA, 'occ', 'mask.png')) and os.path.isfile(os.path.join(OLD, 'projects', 'ep1', 'map.json')))
    ok('MIGRATION.json written last, no errors', not L.needs_migration() and r['errors'] == [])
    open(L.data_dir('projects', 'ep1', 'map.json'), 'w').write('{"new": 1}')
    os.remove(L.mig_path()); L.migrate()
    ok('second copy never overwrites newer Trilomo data', json.load(open(L.data_dir('projects', 'ep1', 'map.json'))) == {'new': 1})

    # ------------------------------------------------ copy resources into Trilomo
    r = L.copy_resources()
    for _ in range(100):
        if (L.ST['copy'] or {}).get('state') != 'running':
            break
        time.sleep(0.05)
    ok('copy resources -> TrilomoData/lumo/res', L.ST['copy']['state'] == 'done' and os.path.isfile(L.data_dir('res', 'assets', 'faces', 'happy.png')))
    ok('res now = own copy', L.res_dir() == os.path.abspath(L.own_res()) and L.status()['res_own'])
    ok('copy again = already', L.copy_resources().get('err') == 'already')
    ok('old drawings untouched', os.path.isfile(os.path.join(OLD, 'assets', 'faces', 'happy.png')))

    # ------------------------------------------------ the Studio server inside Trilomo
    L.ST['state'] = 'off'
    L.start(18704)
    for _ in range(100):
        if L.ST['state'] in ('on', 'crashed'):
            break
        time.sleep(0.05)
    ok('studio on (thread)', L.ST['state'] == 'on', L.ST['err'])
    port = L.ST['port']

    def get(path, data=None):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), data=json.dumps(data).encode() if data is not None else None,
                                     headers={'Content-Type': 'application/json'}, method='POST' if data is not None else 'GET')
        with urllib.request.urlopen(req, timeout=5) as f:
            b = f.read()
        try:
            return json.loads(b)
        except Exception:
            return b.decode('utf-8', 'replace')
    ok('ping app = TrilomoLumo', get('/api/ping').get('app') == 'TrilomoLumo')
    a = get('/api/ai')
    ok('no own key -> uses Trilomo key', a.get('hasKey') and a.get('keyFrom') == 'trilomo' and a.get('tail') == '1234', a)
    ok('migrated own model choice kept', a.get('model') == 'gemini-3.8-flash')
    ok('fast model from Trilomo router (director task)', a.get('fast') == 'gemini-3.1-flash-lite', a.get('fast'))
    ok('consts.js built from TrilomoLumo.jsx', 'window.MSC' in get('/api/consts.js'))
    html = get('/')
    ok('studio page title Trilomo Lumo, no old name', '<title>Trilomo Lumo</title>' in html and 'Mascot' not in html)
    sv = sys.modules['studio_server']
    ok('ai.json lives in TrilomoData/lumo', sv.ai_cfg_path() == L.data_dir('ai.json'))
    bj = os.path.join(L.bridge(), 'server.json')
    time.sleep(1.2)
    ok('heartbeat server.json in the panel bridge', os.path.isfile(bj) and json.load(open(bj)).get('app') == 'TrilomoLumo')
    get('/api/bye', {})
    sv.G.last_client = time.time() - 9999; sv.G.had_client = True
    time.sleep(1.5)
    ok('embedded studio never stops itself', not sv.G.stop and get('/api/ping').get('app') == 'TrilomoLumo')

    # ------------------------------------------------ the panel's Studio button
    ob = os.path.join(L.bridge(), 'open_ui.json')
    json.dump({'t': int(time.time() * 1000), 'page': 'lumo'}, open(ob, 'w'))
    ok('open request seen once', L.check_open() == 'lumo' and L.check_open() is None)
    os.utime(ob, (time.time() - 600, time.time() - 600)); L.ST['open_seen'] = 0
    ok('old open request ignored', L.check_open() is None)
    L.watch(); json.dump({'t': 1, 'page': 'lumo'}, open(ob, 'w'))
    time.sleep(1.6)
    ok('watcher calls Trilomo (window + page)', OPENED == ['lumo'])

    # ------------------------------------------------ After Effects files
    ae = os.path.join(L.LUMO, 'AE')
    jsx = open(os.path.join(ae, 'TrilomoLumo.jsx'), encoding='utf-8').read()
    ldr = open(os.path.join(ae, 'TrilomoLumo_loader.jsx'), encoding='utf-8').read()
    ps1 = open(os.path.join(ae, 'install_panel.ps1'), encoding='utf-8').read()
    vis = re.compile(r'Mascot ?Studio|MemeVault')
    strings = re.findall(r'"((?:[^"\\\n]|\\.)*)"', jsx)
    bad = [s for s in strings if vis.search(s) and s not in ('MascotStudio', 'MascotData', 'MASCOT_STUDIO')]
    ok('panel: no old name in visible strings', not bad, bad[:3])
    ok('loader: no old name at all', not re.search(r'Mascot', ldr))
    ok('panel + loader parse', subprocess.run(['node', '-e', 'for (const f of process.argv.slice(1)) new Function(require("fs").readFileSync(f,"utf8"))',
                                               os.path.join(ae, 'TrilomoLumo.jsx'), os.path.join(ae, 'TrilomoLumo_loader.jsx')]).returncode == 0)
    ok('panel bridge = %APPDATA%\\Trilomo\\lumo\\bridge', 'Folder.userData.fsName + "\\\\Trilomo"' in jsx and '"\\\\lumo"' in jsx and 'trFolder("bridge")' in jsx)
    ok('install_panel: Trilomo Lumo.jsx + path file', '"Trilomo Lumo.jsx"' in ps1 and '"TrilomoLumo_path.txt"' in ps1 and 'lumo_app.py' in ps1)
    ok('install_panel removes older panels', 'MascotStudio*.jsx*' in ps1 and 'TrilomoLumo*.jsx*' in ps1)
    ok('install_panel: CRLF kept', '\r\n' in open(os.path.join(ae, 'install_panel.ps1'), 'rb').read().decode('utf-8'))
    ok('INSTALL_AE_PANEL.bat present', os.path.isfile(os.path.join(L.LUMO, 'INSTALL_AE_PANEL.bat')))
    ok('panel version = studio version', L.panel_version() == L.version() == '1.11.0', (L.panel_version(), L.version()))

    # ------------------------------------------------ updater
    import updater as UP
    UP.init(here=HERE, log=lambda *a: None, version='1.0.0', dirs={'memevault': lambda: '', 'mascot': lambda: OLD}, engines={},
            adobe_status=lambda: {}, lumo=L)
    items = []
    UP._lumo_health(lambda k, t, s, v='', fix='', fix_t='', group='': items.append((k, s, fix, group)))
    ks = {i[0]: i for i in items}
    ok('health: lumo / res / env rows (group lumo)', all(k in ks for k in ('lumo', 'lumo_res', 'lumo_env')) and all(i[3] == 'lumo' for i in items))
    ok('health: missing torch -> install button', ks['lumo_env'][2] in ('env_lumo', ''))
    ok('updater protects lumo/paths.json', 'lumo/paths.json' in UP.PROTECT_FILES['trilomo'])

    # ------------------------------------------------ cut.py render command
    import cut as CUT
    src = open(os.path.join(HERE, 'cut.py'), encoding='utf-8').read()
    ok('cut renders with lumo/lumo_app.py + Lumo python', "'lumo_app.py'" in src and "X['lumo_python']()" in src and 'mascot_app.py' not in src)
finally:
    try:
        L.stop()
    except Exception:
        pass
    if had is None:
        try:
            os.remove(pj)
        except OSError:
            pass
    else:
        open(pj, 'w', encoding='utf-8').write(had)
    shutil.rmtree(TMP, ignore_errors=True)

n = sum(1 for _, c in RES if c)
print('\n%d/%d passed' % (n, len(RES)))
sys.exit(0 if n == len(RES) else 1)
