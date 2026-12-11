# -*- coding: utf-8 -*-
"""Trilomo Studio – phase 8: updates from a file + install health.

1.0: one program, one update. A Trilomo package (TrilomoStudio.zip / Setup) carries everything: the content core
(core/), Lumo (lumo/: studio, lip-sync engine, the After Effects panel "Trilomo Lumo") and the Adobe panels.
Packages of the two older separate tools are still recognised (memevault.py / studio/studio_server.py) and go to their
old folders - only useful while you keep using those folders as a read-only source.

Safety rules (the same for every program):
- nothing is ever deleted; files are only added or replaced (a partial update zip is fine);
- every replaced file is copied to backups/<program>/<time>__<from>_to_<to>/ first; one click puts it back;
- if anything fails half-way, the files written so far are restored automatically;
- user data is never written: settings (config.json), .venv, logs, keys, libraries, episodes, models,
  mascots, renders ... ("protected"); inside protected folders only files that do not exist yet are added;
- a package can only go to the folder of its own program (no "..", no absolute paths).
"""
import os
import re
import sys
import json
import time
import shutil
import zipfile
import hashlib
import threading
import subprocess

KINDS = {
    'trilomo': {'title': 'Trilomo Studio', 'marker': 'trilomo.py', 'ver_file': 'trilomo.py',
                'ver_re': r"^VERSION\s*=\s*'([^']+)'", 'alt': ()},
    'memevault': {'title': 'هسته‌ی محتوا (نسخه‌ی جدای قدیمی)', 'marker': 'memevault.py', 'ver_file': 'memevault.py',
                  'ver_re': r"^APP_VERSION\s*=\s*'([^']+)'", 'alt': ()},
    'mascot': {'title': 'لومو (پوشه‌ی جدای قدیمی)', 'marker': 'studio/studio_server.py', 'ver_file': 'studio/studio_server.py',
               'ver_re': r"^VERSION\s*=\s*'([^']+)'", 'alt': ('mascot_app.py', 'mascot_lipsync/__init__.py')},
}
ENGINE_KEY = {'memevault': 'memevault', 'mascot': 'mascot'}         # Trilomo engine manager keys

# never written (files) / only new files added (folders); paths are relative to the program folder, '/' separators
PROTECT_FILES = {
    '*': ('config.json', 'config.json.before_trilomo', '.env', 'keys.json', 'secrets.json'),
    'trilomo': ('PARITY.json', 'installer/installed.json', 'lumo/paths.json'),
    'memevault': (),
    'mascot': ('settings.json', 'user_settings.json'),
}
PROTECT_DIRS = {
    '*': ('.venv/', 'venv/', '__pycache__/', '.git/', 'logs/', 'backups/'),
    'trilomo': ('voices/', 'installer/wheels/', 'TrilomoData/', 'core/__pycache__/'),
    'memevault': ('data/', 'episodes/', 'bin/', 'library/', 'models/', 'meme_library/', 'cache/', 'skill/export/'),
    'mascot': ('mascots/', 'projects/', 'output/', 'outputs/', 'renders/', 'cache/', 'user/', 'jobs/', 'bridge/'),
}
SKIP_SUFFIX = ('.pyc', '.pyo')
KEEP_BACKUPS = 6

G = {'init': False}
JOB = {'running': False, 'kind': '', 'act': '', 'step': '', 'log': [], 'ok': None, 'err': '', 'msg': '',
       'restart_trilomo': False, 'res': None, 't0': 0, 't1': 0}
_lock = threading.Lock()
_pkgs = {}            # token -> inspected package (path + plan)


def init(**kw):
    """here, log, version, dirs{kind: fn}, engines{key: Engine}, venv_python(dir), relaunch(), adobe_status()"""
    G.update(kw)
    G['init'] = True


def _log(*a):
    try:
        G['log']('[update]', *a)
    except Exception:
        pass


def _jlog(msg):
    JOB['log'].append(time.strftime('%H:%M:%S ') + msg)
    JOB['log'] = JOB['log'][-300:]
    _log(msg)


def here():
    return G['here']


def backups_root():
    return os.path.join(here(), 'backups')


def incoming_dir():
    d = os.path.join(backups_root(), '_incoming')
    os.makedirs(d, exist_ok=True)
    return d


def prog_dir(kind):
    if kind == 'trilomo':
        return here()
    try:
        return G['dirs'][kind]() or ''
    except Exception:
        return ''


def _sha(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _sha_bytes(b):
    return hashlib.sha1(b).hexdigest()


def read_version(kind, folder):
    k = KINDS[kind]
    p = os.path.join(folder or '', *k['ver_file'].split('/'))
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = re.match(k['ver_re'], line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return ''


def vtuple(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:4]) or (0,)


# ---------------------------------------------------------------- package recognition
def _safe(rel):
    rel = rel.replace('\\', '/')
    if not rel or rel.startswith('/') or re.match(r'^[A-Za-z]:', rel):
        return False
    return '..' not in rel.split('/')


def detect(names):
    """-> (kind, root) from the list of names inside a zip; root ends with '/' or is ''"""
    names = [n.replace('\\', '/') for n in names]
    best = None
    for kind, k in KINDS.items():
        for marker in (k['marker'],) + k['alt']:
            for n in names:
                if n == marker or n.endswith('/' + marker):
                    root = n[:len(n) - len(marker)]
                    cand = (root.count('/'), 0 if marker == k['marker'] else 1, kind, root)
                    if best is None or cand < best:
                        best = cand
    if not best:
        return None, None
    # a Trilomo zip that also carries an engine file would be odd; the primary marker with the shortest root wins
    return best[2], best[3]


def is_protected(kind, rel):
    """-> 'file' (never written), 'dir' (user-data folder: only files that do not exist yet are added) or ''"""
    low = rel.lower()
    if low.endswith(SKIP_SUFFIX):
        return 'file'
    if low in {f.lower() for f in PROTECT_FILES['*'] + PROTECT_FILES.get(kind, ())}:
        return 'file'
    for d in PROTECT_DIRS['*']:                       # system folders, anywhere in the tree: never
        if low.startswith(d) or ('/' + d) in ('/' + low):
            return 'file'
    for d in PROTECT_DIRS.get(kind, ()):              # the program's own user-data folders (top level)
        if low.startswith(d):
            return 'dir'
    return ''


def inspect(path, dest_override=''):
    """Read a zip and plan the update without writing anything."""
    if not os.path.isfile(path):
        return {'ok': False, 'err': 'nofile', 'msg': 'فایل پیدا نشد'}
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return {'ok': False, 'err': 'badzip', 'msg': 'این فایل زیپ سالم نیست'}
    with z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        kind, root = detect([i.filename for i in infos])
        if not kind:
            return {'ok': False, 'err': 'unknown', 'msg': 'این زیپ مال Trilomo یا استودیو لومو نیست (فایل اصلی برنامه داخلش نیست)'}
        k = KINDS[kind]
        dest = dest_override or prog_dir(kind)
        new_ver = ''
        vf = root + k['ver_file']
        if vf in z.namelist():
            for line in z.read(vf).decode('utf-8', 'replace').splitlines():
                m = re.match(k['ver_re'], line)
                if m:
                    new_ver = m.group(1); break
        if not new_ver:
            m = re.search(r'v?(\d+(?:\.\d+)+)', os.path.basename(path))
            new_ver = m.group(1) if m else '?'
        cur_ver = read_version(kind, dest) if dest else ''
        files, n_new, n_chg, n_same, n_prot, bad = [], 0, 0, 0, 0, []
        req_changed = False
        for i in infos:
            n = i.filename.replace('\\', '/')
            if not n.startswith(root):
                continue
            rel = n[len(root):]
            if not rel:
                continue
            if not _safe(rel):
                bad.append(rel); continue
            prot = is_protected(kind, rel)
            target = os.path.join(dest, *rel.split('/')) if dest else ''
            exists = bool(target) and os.path.isfile(target)
            if prot == 'file' or (prot == 'dir' and exists):
                n_prot += 1
                continue
            if exists:
                data = z.read(i)
                if os.path.getsize(target) == len(data) and _sha(target) == _sha_bytes(data):
                    n_same += 1
                    continue
                st = 'chg'; n_chg += 1
            else:
                st = 'new'; n_new += 1
            if rel.lower() in ('requirements.txt',):
                req_changed = True
            files.append({'rel': rel, 'zn': i.filename, 'st': st, 'size': i.file_size})
    notes = []
    if not dest:
        notes.append('پوشه‌ی %s پیدا نشد. اول در تنظیمات مسیرش را بده.' % k['title'])
    if bad:
        notes.append('%d مسیر ناامن داخل زیپ نادیده گرفته شد.' % len(bad))
    down = bool(cur_ver and new_ver != '?' and vtuple(new_ver) < vtuple(cur_ver))
    if down:
        notes.append('این نسخه از نسخه‌ی نصب‌شده قدیمی‌تر است. نصبش ممکن است، ولی معمولاً «برگرداندن» راه بهتری است.')
    if kind == 'trilomo' and any(f['rel'].startswith('lumo/AE/') and f['st'] != 'same' for f in files):
        notes.append('پنل افتر لومو هم به‌روز می‌شود: بعد از نصب، افتر را ببند و باز کن.' +
                     (' فایل راه‌انداز پنل هم عوض شده؛ یک بار «تنظیمات › لومو › نصب پنل افتر» را بزن.'
                      if any(f['rel'] == 'lumo/AE/TrilomoLumo_loader.jsx' and f['st'] != 'same' for f in files) else ''))
    if kind == 'mascot' and any(f['rel'].startswith('AE/') for f in files):
        notes.append('Lumo از نسخه‌ی 1.0 داخل Trilomo است؛ این بسته فقط پوشه‌ی قدیمی را عوض می‌کند. ' + 'پنل افتر از نسخه‌ی 1.10.3 به بعد خودش از همین پوشه خوانده می‌شود. اگر بالای پنل «(old install)» دیدی، یک بار «نصب پنل افتر» را بزن.')
    eng = None
    if kind in ENGINE_KEY:
        e = (G.get('engines') or {}).get(ENGINE_KEY[kind])
        if e:
            try:
                st = e.status()
                eng = {'on': st.get('state') == 'on', 'ours': bool(e.started_by_us)}
            except Exception:
                eng = None
    tok = hashlib.sha1(('%s|%s|%s' % (path, os.path.getmtime(path), time.time())).encode()).hexdigest()[:12]
    plan = {'ok': True, 'pkg': tok, 'kind': kind, 'title': k['title'], 'file': os.path.basename(path), 'root': root,
            'dest': dest, 'cur': cur_ver, 'new': new_ver, 'n_new': n_new, 'n_chg': n_chg, 'n_same': n_same,
            'n_prot': n_prot, 'req_changed': req_changed, 'downgrade': down, 'notes': notes, 'engine': eng,
            'same_all': not files, 'list': [{'rel': f['rel'], 'st': f['st']} for f in files[:400]]}
    _pkgs[tok] = {'path': path, 'plan': plan, 'files': files}
    return plan


# ---------------------------------------------------------------- apply / rollback
def _engine_for(kind):
    return (G.get('engines') or {}).get(ENGINE_KEY.get(kind, ''))


def _stop_engine(kind):
    e = _engine_for(kind)
    if not e:
        return False
    try:
        on = e.status().get('state') == 'on'
    except Exception:
        on = False
    if on and e.started_by_us:
        _jlog('بستن %s تا فایل‌هایش عوض شود…' % KINDS[kind]['title'])
        e.stop(); time.sleep(1.0)
        return True
    if on:
        _jlog('%s باز است ولی Trilomo بازش نکرده؛ فایل‌ها عوض می‌شوند و بعد از بستن و باز کردنش اعمال می‌شوند.' % KINDS[kind]['title'])
    return False


def _start_engine(kind):
    e = _engine_for(kind)
    if e:
        _jlog('روشن کردن دوباره‌ی %s…' % KINDS[kind]['title'])
        try:
            e.start()
        except Exception as ex:
            _jlog('روشن نشد: %r' % ex)


def _write_atomic(target, data):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + '.trilomo-new'
    with open(tmp, 'wb') as f:
        f.write(data)
    for k in range(5):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            time.sleep(0.4 * (k + 1))
    os.replace(tmp, target)


def _pip(kind, folder):
    """requirements.txt changed: install it into the program's own .venv (Trilomo: its own runtime)."""
    req = os.path.join(folder, 'requirements.txt')
    if not os.path.isfile(req):
        return True
    if kind == 'trilomo':
        py = sys.executable
        if py.lower().endswith('pythonw.exe'):
            py = py[:-len('pythonw.exe')] + 'python.exe'
    else:
        py = os.path.join(folder, '.venv', 'Scripts', 'python.exe') if os.name == 'nt' else os.path.join(folder, '.venv', 'bin', 'python')
        if not os.path.isfile(py):
            _jlog('محیط پایتون %s (.venv) پیدا نشد؛ از «سلامت نصب» بسازش.' % KINDS[kind]['title'])
            return False
    args = [py, '-m', 'pip', 'install', '-r', req, '--disable-pip-version-check', '--timeout', '60', '--retries', '5']
    wh = os.path.join(here(), 'installer', 'wheels')
    _jlog('پیش‌نیازها عوض شده‌اند یا کم‌اند؛ نصب با pip…')
    ok = False
    if kind == 'trilomo' and os.path.isdir(wh):
        ok = _run_logged([py, '-m', 'pip', 'install', '--no-index', '--find-links', wh, '-r', req, '--disable-pip-version-check'], folder, 'pip_' + kind)
        args += ['--find-links', wh]
    if not ok:
        ok = _run_logged(args, folder, 'pip_' + kind)
    _jlog('pip تمام شد.' if ok else 'pip خطا داد (اینترنت یا VPN را چک کن). برنامه با پیش‌نیازهای قبلی کار می‌کند.')
    return ok


def _run_logged(args, cwd, name, timeout=1800):
    os.makedirs(os.path.join(here(), 'logs'), exist_ok=True)
    lp = os.path.join(here(), 'logs', name + '.log')
    kw = {'creationflags': 0x08000000} if os.name == 'nt' else {}
    try:
        with open(lp, 'ab') as lf:
            lf.write(('\n==== %s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), ' '.join(args))).encode('utf-8'))
            lf.flush()
            p = subprocess.Popen(args, cwd=cwd, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 env=dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1'), **kw)
            return p.wait(timeout) == 0
    except Exception as e:
        _jlog('اجرا نشد: %r' % e)
        return False


def _new_backup_dir(kind, cur, new):
    stamp = time.strftime('%Y%m%d-%H%M%S')
    d = os.path.join(backups_root(), kind, '%s__%s_to_%s' % (stamp, re.sub(r'[^\w.]', '', cur or 'x'), re.sub(r'[^\w.]', '', new or 'x')))
    os.makedirs(os.path.join(d, 'files'), exist_ok=True)
    return d


def _prune(kind):
    root = os.path.join(backups_root(), kind)
    try:
        ds = sorted(x for x in os.listdir(root) if os.path.isdir(os.path.join(root, x)))
    except OSError:
        return
    for x in ds[:-KEEP_BACKUPS]:
        shutil.rmtree(os.path.join(root, x), ignore_errors=True)


def _restore(bdir, man, dest):
    """put backed-up files back; remove files the update added (only if still exactly what it wrote)"""
    kept = []
    for rel in man.get('changed', []):
        src = os.path.join(bdir, 'files', *rel.split('/'))
        if os.path.isfile(src):
            with open(src, 'rb') as f:
                _write_atomic(os.path.join(dest, *rel.split('/')), f.read())
    for rel, h in (man.get('added') or {}).items():
        t = os.path.join(dest, *rel.split('/'))
        try:
            if os.path.isfile(t) and _sha(t) == h:
                os.remove(t)
            elif os.path.isfile(t):
                kept.append(rel)
        except OSError:
            kept.append(rel)
    return kept


def apply(tok):
    P = _pkgs.get(tok)
    if not P:
        return {'ok': False, 'err': 'expired', 'msg': 'دوباره فایل را انتخاب کن'}
    if JOB['running']:
        return {'ok': False, 'err': 'busy', 'msg': 'یک آپدیت در حال انجام است'}
    plan = P['plan']
    if not plan['dest']:
        return {'ok': False, 'err': 'nodest', 'msg': plan['notes'][0] if plan['notes'] else 'پوشه پیدا نشد'}
    JOB.update(running=True, kind=plan['kind'], act='apply', step='start', log=[], ok=None, err='', msg='',
               restart_trilomo=False, res=None, t0=time.time(), t1=0)
    threading.Thread(target=_apply_thread, args=(P,), daemon=True, name='update').start()
    return {'ok': True}


def _apply_thread(P):
    plan, files, kind, dest = P['plan'], P['files'], P['plan']['kind'], P['plan']['dest']
    title = plan['title']
    bdir = _new_backup_dir(kind, plan['cur'], plan['new'])
    man = {'kind': kind, 'title': title, 'dest': dest, 'from': plan['cur'], 'to': plan['new'], 'file': plan['file'],
           'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'changed': [], 'added': {}, 'rolled_back': False, 'ok': False}
    mpath = os.path.join(bdir, 'manifest.json')

    def save_man():
        with open(mpath, 'w', encoding='utf-8') as f:
            json.dump(man, f, ensure_ascii=False, indent=1)

    was_on = False
    try:
        _jlog('%s: %s ← %s (%d فایل تازه، %d تغییرکرده)' % (title, plan['new'], plan['cur'] or '?', plan['n_new'], plan['n_chg']))
        JOB['step'] = 'stop'
        was_on = _stop_engine(kind)
        JOB['step'] = 'write'
        save_man()
        with zipfile.ZipFile(P['path']) as z:
            for i, f in enumerate(files):
                rel = f['rel']
                target = os.path.join(dest, *rel.split('/'))
                data = z.read(f['zn'])
                if os.path.isfile(target):
                    b = os.path.join(bdir, 'files', *rel.split('/'))
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    shutil.copy2(target, b)
                    man['changed'].append(rel)
                else:
                    man['added'][rel] = _sha_bytes(data)
                _write_atomic(target, data)
                if i % 25 == 0:
                    save_man()
        man['ok'] = True
        save_man()
        _jlog('%d فایل نوشته شد؛ پشتیبان: %s' % (len(files), os.path.relpath(bdir, here())))
        if plan['req_changed'] or (kind == 'trilomo' and missing_mods()):
            JOB['step'] = 'pip'
            _pip(kind, dest)
        if kind == 'trilomo':
            JOB['restart_trilomo'] = True
            _jlog('برای اجرای نسخه‌ی تازه، Trilomo باید یک بار بسته و باز شود.')
        elif was_on:
            JOB['step'] = 'start'
            _start_engine(kind)
        JOB.update(ok=True, msg='%s به نسخه‌ی %s رسید' % (title, plan['new']))
        _prune(kind)
    except Exception as e:
        _jlog('خطا: %r؛ برگرداندن فایل‌های نوشته‌شده…' % e)
        try:
            _restore(bdir, man, dest)
            man['rolled_back'] = True
            man['error'] = repr(e)[:300]
            save_man()
            _jlog('همه چیز مثل قبل شد.')
        except Exception as e2:
            _jlog('برگرداندن کامل نشد: %r. پشتیبان در %s است.' % (e2, bdir))
        if was_on:
            _start_engine(kind)
        JOB.update(ok=False, err='apply', msg='آپدیت انجام نشد؛ چیزی تغییر نکرد')
    finally:
        JOB.update(running=False, step='done', t1=time.time())
        _pkgs.pop(P['plan']['pkg'], None)
        try:
            if os.path.dirname(P['path']) == incoming_dir():
                os.remove(P['path'])
        except OSError:
            pass


def history():
    out = []
    root = backups_root()
    for kind in KINDS:
        kd = os.path.join(root, kind)
        if not os.path.isdir(kd):
            continue
        for x in sorted(os.listdir(kd), reverse=True):
            mp = os.path.join(kd, x, 'manifest.json')
            try:
                m = json.load(open(mp, encoding='utf-8'))
            except Exception:
                continue
            out.append({'id': kind + '/' + x, 'kind': kind, 'title': m.get('title') or KINDS[kind]['title'], 'from': m.get('from'),
                        'to': m.get('to'), 'time': m.get('time'), 'file': m.get('file'), 'ok': m.get('ok'),
                        'rolled_back': m.get('rolled_back'), 'n': len(m.get('changed') or []) + len(m.get('added') or {}),
                        'error': m.get('error', '')})
    out.sort(key=lambda r: r['time'] or '', reverse=True)
    latest = {}
    for r in out:
        if r['ok'] and not r['rolled_back'] and r['kind'] not in latest:
            latest[r['kind']] = r['id']
    for r in out:
        r['can_rollback'] = latest.get(r['kind']) == r['id']
    return out


def rollback(hid):
    if JOB['running']:
        return {'ok': False, 'err': 'busy', 'msg': 'یک آپدیت در حال انجام است'}
    h = next((r for r in history() if r['id'] == hid), None)
    if not h or not h['can_rollback']:
        return {'ok': False, 'err': 'notlatest', 'msg': 'فقط آخرین آپدیت هر برنامه را می‌شود برگرداند (یکی‌یکی از آخر)'}
    JOB.update(running=True, kind=h['kind'], act='rollback', step='start', log=[], ok=None, err='', msg='',
               restart_trilomo=False, res=None, t0=time.time(), t1=0)
    threading.Thread(target=_rollback_thread, args=(hid,), daemon=True, name='rollback').start()
    return {'ok': True}


def _rollback_thread(hid):
    kind, name = hid.split('/', 1)
    bdir = os.path.join(backups_root(), kind, name)
    mp = os.path.join(bdir, 'manifest.json')
    was_on = False
    try:
        man = json.load(open(mp, encoding='utf-8'))
        dest = man['dest']
        _jlog('برگرداندن %s از %s به %s…' % (man.get('title'), man.get('to'), man.get('from') or 'قبلی'))
        was_on = _stop_engine(kind)
        kept = _restore(bdir, man, dest)
        if kept:
            _jlog('%d فایل تازه بعد از آپدیت دستی تغییر کرده بود و نگه داشته شد.' % len(kept))
        man['rolled_back'] = True
        man['rolled_back_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        with open(mp, 'w', encoding='utf-8') as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
        if kind == 'trilomo':
            JOB['restart_trilomo'] = True
        elif was_on:
            _start_engine(kind)
        JOB.update(ok=True, msg='%s به نسخه‌ی %s برگشت' % (man.get('title'), man.get('from') or 'قبلی'))
    except Exception as e:
        _jlog('خطا: %r' % e)
        JOB.update(ok=False, err='rollback', msg='برگرداندن کامل نشد؛ پشتیبان دست نخورده در پوشه‌ی backups است')
    finally:
        JOB.update(running=False, step='done', t1=time.time())


def state():
    vers = []
    for kind, k in KINDS.items():
        d = prog_dir(kind)
        vers.append({'kind': kind, 'title': k['title'], 'dir': d, 'found': bool(d),
                     'ver': (G.get('version') if kind == 'trilomo' else read_version(kind, d)) or ''})
    j = dict(JOB)
    j['log'] = JOB['log'][-80:]
    return {'ok': True, 'job': j, 'history': history()[:30], 'versions': vers, 'install': install_info()}


# ---------------------------------------------------------------- install info + health
def install_info():
    inst = os.path.join(here(), 'installer', 'installed.json')
    info = {'mode': 'zip', 'dir': here(), 'python': sys.version.split()[0], 'exe': sys.executable}
    try:
        info.update(json.load(open(inst, encoding='utf-8')))
        info['mode'] = 'zip' if info.get('by') == 'zip' else 'setup'
    except Exception:
        if any(n.startswith('unins') and n.endswith('.exe') for n in os.listdir(here())):
            info['mode'] = 'setup'
    return info


def _webview2():
    if os.name != 'nt':
        return None
    try:
        import winreg
    except ImportError:
        return None
    guid = r'{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\\' + guid),
                       (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\EdgeUpdate\Clients\\' + guid),
                       (winreg.HKEY_CURRENT_USER, r'Software\Microsoft\EdgeUpdate\Clients\\' + guid)):
        try:
            with winreg.OpenKey(hive, path.replace('\\\\', '\\')) as k:
                v = winreg.QueryValueEx(k, 'pv')[0]
                if v and v != '0.0.0.0':
                    return v
        except OSError:
            continue
    return ''


def _ffmpeg():
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    return shutil.which('ffmpeg') or ''


def _venv_py(folder):
    for c in (os.path.join(folder, '.venv', 'Scripts', 'python.exe'), os.path.join(folder, '.venv', 'bin', 'python')):
        if os.path.isfile(c):
            return c
    return ''


def base_python():
    """a full Python (not a venv) that can create the engines' .venv"""
    cands = []
    bp = getattr(sys, '_base_executable', '') or ''
    if bp:
        cands.append(bp)
    cands.append(os.path.join(sys.base_prefix, 'python.exe'))
    cands.append(os.path.join(sys.base_prefix, 'bin', 'python3'))
    for n in ('python', 'python3'):
        w = shutil.which(n)
        if w and 'WindowsApps' not in w:
            cands.append(w)
    for c in cands:
        if c and os.path.isfile(c) and os.path.normcase(os.path.dirname(c)) != os.path.normcase(os.path.join(here(), '.venv', 'Scripts')):
            if c.lower().endswith('pythonw.exe'):
                c = c[:-len('pythonw.exe')] + 'python.exe'
            return c
    return ''


# the Python packages Trilomo itself needs (import name, pip name, what breaks without it)
REQ_MODS = [('numpy', 'numpy', 'صدا، تصویر و زمان‌بندی'), ('faster_whisper', 'faster-whisper', 'زمان‌بندی کلمه‌ها (Whisper)'),
            ('PIL', 'pillow', 'تصویر'), ('imageio_ffmpeg', 'imageio-ffmpeg', 'ffmpeg و رندر'), ('yt_dlp', 'yt-dlp', 'دانلود میم و مرجع'),
            ('playwright', 'playwright', 'روبات تصویر Flow'), ('webview', 'pywebview', 'پنجره‌ی برنامه')]
DEPS = {'auto_t': 0, 'auto_ok': None}


def missing_mods(only=None):
    """[(import, pip, why)] of the packages that cannot be imported by the running Trilomo"""
    import importlib, importlib.util
    importlib.invalidate_caches()
    out = []
    for m, pipn, why in REQ_MODS:
        if only and m not in only:
            continue
        try:
            ok = importlib.util.find_spec(m) is not None
        except Exception:
            ok = False
        if not ok:
            out.append((m, pipn, why))
    return out


def deps_msg(miss):
    names = '، '.join(p for _, p, _ in miss)
    whys = '، '.join(sorted({w for _, _, w in miss}))
    return 'بسته‌های پایتون %s نصب نیستند (لازم برای: %s).' % (names, whys)


OFFLINE_HINT = ('اگر اینترنت یا VPN نداری: TrilomoSetup_1.0.x.exe را روی همین نصب اجرا کن؛ همه‌ی پیش‌نیازها را بدون اینترنت نصب می‌کند '
                'و کتابخانه، کلیدها و پروژه‌ها دست نمی‌خورند.')


def ensure_deps(only=None, say=None, wait=1800):
    """install what is missing into the running Trilomo (offline wheels first, then online) and wait; returns what is still missing"""
    miss = missing_mods(only)
    if not miss:
        return []
    if say:
        say(deps_msg(miss) + ' نصب خودکار…')
    t0 = time.time()
    while ENVJOB['running'] and time.time() - t0 < wait:      # an install is already running (e.g. the repair at start): wait for it
        time.sleep(2)
    if missing_mods(only):
        setup_env('trilomo', sync=True)
    left = missing_mods(only)
    if say:
        say('پیش‌نیازها نصب شد' if not left else 'نصب نشد: ' + deps_msg(left))
    return left


def auto_repair(log=None):
    """at start: if a package of requirements.txt is missing (an old pip that failed), install it in the background once"""
    miss = missing_mods()
    if not miss or ENVJOB['running']:
        return False
    DEPS['auto_t'] = time.time()
    if log:
        log('deps', 'missing: ' + ', '.join(p for _, p, _ in miss) + ' -> installing')
    setup_env('trilomo')
    return True


def _netroute():
    m = sys.modules.get('netroute')
    if m is None:
        code = os.path.join(here(), 'core')
        if code not in sys.path:
            sys.path.append(code)
        import netroute as m
    return m


def _core_proxy():
    e = sys.modules.get('engine')
    try:
        return str(((getattr(e, 'CFG', None) or {}).get('proxy')) or '').strip()
    except Exception:
        return ''


def net_test(sync=False):
    """health button: look for a working road to Google now (settings proxy -> system proxy -> direct -> local VPN ports)"""
    nr = _netroute()
    if nr.S['busy']:
        return {'ok': True, 'msg': 'در حال بررسی…'}

    def work():
        px = _core_proxy()
        if px:
            nr.S['cfg_px'] = px
        nr.discover(nr.S['cfg_px'], force=True)
    if sync:
        work()
        st = nr.state()
        return {'ok': st['ok'], 'msg': ('راه پیدا شد: ' + st['route']) if st['ok'] else nr.MSG_FA}
    threading.Thread(target=work, daemon=True, name='net-test').start()
    return {'ok': True, 'msg': 'دارم راه‌های رسیدن به گوگل را امتحان می‌کنم؛ چند ثانیه بعد همین ردیف به‌روز می‌شود'}


DIAG = {'running': False, 'res': None}


def _core_keys():
    e = sys.modules.get('engine')
    cfg = (getattr(e, 'CFG', None) or {}) if e is not None else {}
    if not cfg:
        try:
            cfg = json.load(open(os.path.join(here(), 'TrilomoData', 'core', 'config.json'), encoding='utf-8'))
        except Exception:
            cfg = {}
    ks = [(cfg.get('keys') or {}).get('gemini', '')] + list(cfg.get('gemini_extra') or [])
    return [k for k in dict.fromkeys(str(x).strip() for x in ks) if k]


def net_diag():
    """health button «بررسی کامل»: every road separately + each Gemini key + a big upload + one tiny generation.
    The report goes to logs/netcheck.txt (the same check as Trilomo_NetCheck.bat)"""
    if DIAG['running']:
        return {'ok': True, 'msg': 'در حال بررسی…'}
    nr = _netroute()

    def work():
        DIAG['running'] = True
        try:
            r = nr.diagnose(_core_keys(), _core_proxy())
            try:
                os.makedirs(os.path.join(here(), 'logs'), exist_ok=True)
                with open(os.path.join(here(), 'logs', 'netcheck.txt'), 'w', encoding='utf-8-sig') as f:
                    f.write(r['text'])
            except OSError:
                pass
            DIAG['res'] = r
        except Exception as e:
            DIAG['res'] = {'ok': False, 'verdict': ['بررسی کامل خطا داد: %r' % e], 'at': time.time()}
        finally:
            DIAG['running'] = False
    threading.Thread(target=work, daemon=True, name='net-diag').start()
    return {'ok': True, 'msg': 'بررسی کامل اتصال و کلیدها شروع شد (حدود ۳۰ ثانیه)؛ نتیجه در همین ردیف می‌آید و گزارش در logs/netcheck.txt'}


def check():
    items = []

    def add(k, t, s, v='', fix='', fix_t='', group='trilomo'):
        items.append({'k': k, 't': t, 's': s, 'v': v, 'fix': fix, 'fix_t': fix_t, 'g': group})

    pv = sys.version_info
    add('python', 'پایتون Trilomo', 'ok' if pv >= (3, 10) else 'warn', '%d.%d.%d' % pv[:3] + (' (محیط جدا)' if sys.prefix != sys.base_prefix else ''))
    miss = [x for x in missing_mods() if x[0] != 'webview']       # the window has its own row below
    if ENVJOB['running'] and ENVJOB.get('kind') == 'trilomo':
        add('pydeps', 'بسته‌های پایتون Trilomo', 'warn', 'در حال نصب… (گزارش: logs/env_trilomo.log)')
    elif miss:
        add('pydeps', 'بسته‌های پایتون Trilomo', 'bad', deps_msg(miss) + ' ' + OFFLINE_HINT, 'trilomo_env', 'نصب پیش‌نیازها')
    else:
        add('pydeps', 'بسته‌های پایتون Trilomo', 'ok', 'همه نصب است (numpy، Whisper، Pillow، ffmpeg، yt-dlp، Playwright)')
    try:
        import webview  # noqa
        add('pywebview', 'پنجره‌ی خود برنامه (pywebview)', 'ok', getattr(webview, '__version__', '') or 'نصب است')
    except Exception:
        add('pywebview', 'پنجره‌ی خود برنامه (pywebview)', 'warn', 'نصب نیست؛ Trilomo در پنجره‌ی Edge باز می‌شود', 'trilomo_env', 'نصب پیش‌نیازها')
    w2 = _webview2()
    if w2 is None:
        add('webview2', 'WebView2 مایکروسافت', 'na', 'فقط روی ویندوز')
    elif w2:
        add('webview2', 'WebView2 مایکروسافت', 'ok', w2)
    else:
        add('webview2', 'WebView2 مایکروسافت', 'bad', 'پیدا نشد؛ پنجره ممکن است سفید بماند', 'webview2', 'نصب WebView2')
    ff = _ffmpeg()
    add('ffmpeg', 'ffmpeg (رندر داخلی)', 'ok' if ff else 'bad', ff or 'پیدا نشد', '' if ff else 'trilomo_env', '' if ff else 'نصب پیش‌نیازها')
    try:
        tot, used, free = shutil.disk_usage(here())
        gb = free / 1e9
        add('disk', 'فضای خالی دیسک', 'ok' if gb > 10 else ('warn' if gb > 3 else 'bad'), '%.0f گیگابایت' % gb)
    except Exception:
        pass
    try:
        st = _netroute().state()
        if st['busy']:
            add('gnet', 'اتصال به گوگل (Gemini، YouTube)', 'warn', 'در حال بررسی راه‌ها…')
        elif st['ok']:
            add('gnet', 'اتصال به گوگل (Gemini، YouTube)', 'ok', 'از راه: ' + st['route'], 'net_test', 'آزمایش دوباره')
        elif st['last_try']:
            sm = _netroute().summary()
            add('gnet', 'اتصال به گوگل (Gemini، YouTube)', 'bad', ('دلیل هر راه — ' + sm + ' | ' if sm else '') + _netroute().MSG_FA, 'net_test', 'آزمایش دوباره')
        else:
            add('gnet', 'اتصال به گوگل (Gemini، YouTube)', 'na', 'هنوز امتحان نشده', 'net_test', 'آزمایش اتصال')
    except Exception as e:
        add('gnet', 'اتصال به گوگل (Gemini، YouTube)', 'na', str(e)[:80])
    dr = DIAG['res']
    if DIAG['running']:
        add('gdiag', 'بررسی کامل اتصال و کلید Gemini', 'warn', 'در حال بررسی همه‌ی راه‌ها، کلیدها و یک درخواست واقعی…')
    elif dr:
        bad = (not dr.get('ok')) or any(k.get('st') != 'ok' for k in dr.get('keys') or [])
        add('gdiag', 'بررسی کامل اتصال و کلید Gemini', 'bad' if bad else 'ok', ' '.join(dr.get('verdict') or [])[:900] + ' (گزارش کامل: logs/netcheck.txt)',
            'net_diag', 'بررسی دوباره')
    else:
        add('gdiag', 'بررسی کامل اتصال و کلید Gemini', 'na', 'هر راه را جدا امتحان می‌کند، کلیدها را جدا تست می‌کند و می‌گوید ایراد از VPN است، از Proxifier یا از کلید',
            'net_diag', 'بررسی کامل')
    bp = base_python()
    _lumo_health(add)
    for kind in ('memevault',):
        k = KINDS[kind]
        d = prog_dir(kind)
        if not d:
            add(kind, k['title'], 'bad', 'پوشه پیدا نشد', 'settings', 'تنظیم مسیر', kind)
            continue
        ver = read_version(kind, d)
        add(kind, k['title'], 'ok', (ver + ' · ' if ver else '') + d, '', '', kind)
        vp = _venv_py(d)
        if vp:
            add(kind + '_env', 'محیط پایتون %s' % k['title'], 'ok', '.venv آماده است', 'env_' + kind, 'نصب دوباره‌ی پیش‌نیازها', kind)
        else:
            add(kind + '_env', 'محیط پایتون %s' % k['title'], 'bad', '.venv ندارد؛ برنامه با پایتون Trilomo اجرا می‌شود و ممکن است کتابخانه کم داشته باشد',
                'env_' + kind if bp else '', 'ساختن .venv و نصب پیش‌نیازها' if bp else '', kind)
    try:
        a = G['adobe_status']() or {}
        for key, name in (('ps', 'فتوشاپ'), ('ae', 'افتر افکت'), ('pr', 'پریمیر')):
            x = a.get(key) or {}
            if isinstance(x, dict):
                found = x.get('installed') or x.get('found') or x.get('path')
                add('adobe_' + key, name, 'ok' if found else 'na', (x.get('version') or '') if found else 'نصب نیست (اختیاری)', '', '', 'adobe')
    except Exception:
        pass
    bad = sum(1 for i in items if i['s'] == 'bad')
    return {'ok': True, 'items': items, 'bad': bad, 'base_python': bp, 'install': install_info()}


LUMO_PKGS = ('torch', 'torchaudio', 'g2p_en', 'nltk', 'scipy', 'cv2', 'soundfile', 'skimage', 'num2words', 'imageio_ffmpeg')
_lumo_py = {}


def lumo_missing(py, fresh=False):
    """render packages the Lumo Python lacks (cached per Python file; importing torch takes a few seconds)"""
    if not py or not os.path.isfile(py):
        return list(LUMO_PKGS)
    try:
        key = (py, os.path.getmtime(py))
    except OSError:
        key = (py, 0)
    if not fresh and key in _lumo_py and time.time() - _lumo_py[key][0] < 600:
        return _lumo_py[key][1]
    code = ('import importlib.util as u;print(",".join(m for m in %r if u.find_spec(m) is None))' % (LUMO_PKGS,))
    try:
        kw = {'creationflags': 0x08000000} if os.name == 'nt' else {}
        r = subprocess.run([py, '-c', code], capture_output=True, text=True, timeout=60, **kw)
        miss = [m for m in (r.stdout.strip().split(',') if r.returncode == 0 else list(LUMO_PKGS)) if m]
    except Exception:
        miss = list(LUMO_PKGS)
    _lumo_py[key] = (time.time(), miss)
    return miss


def _lumo_health(add):
    L = G.get('lumo')
    if L is None:
        return
    try:
        st = L.status()
    except Exception as e:
        add('lumo', 'لومو', 'bad', repr(e)[:120], '', '', 'lumo')
        return
    add('lumo', 'استودیو لومو (داخلی)', 'ok' if st['state'] == 'on' else ('warn' if st['state'] in ('starting', 'off') else 'bad'),
        ('v' + st['version'] + ' · ' if st['version'] else '') + {'on': 'روشن', 'off': 'خاموش', 'starting': 'در حال روشن شدن'}.get(st['state'], st['err'] or st['state']),
        '', '', 'lumo')
    add('lumo_res', 'طرح‌ها و مدل‌های لومو', 'ok' if st['res_ok'] and st['models_ok'] else ('warn' if st['res_ok'] else 'bad'),
        (st['res'] + (' (داخل Trilomo)' if st['res_own'] else ' (پوشه‌ی قبلی، فقط خواندنی)')) if st['res'] else 'پیدا نشد',
        'settings', 'تنظیم مسیر', 'lumo')
    miss = lumo_missing(st['python'])
    add('lumo_env', 'پایتون رندر لومو', 'ok' if not miss else 'warn',
        st['python'] + (' · کم دارد: ' + ', '.join(miss) if miss else ''), 'env_lumo' if miss else '', 'نصب پیش‌نیازهای رندر لومو' if miss else '', 'lumo')
    if os.name == 'nt':
        add('ae_panel', 'پنل افتر Trilomo Lumo', 'ok' if st['panel'] in ('ok', 'busy') else 'na',
            ('v' + st['panel_version'] + ' · ' if st['panel_version'] else '') + {'ok': 'وصل', 'busy': 'افتر مشغول', 'closed': 'بسته', 'off': 'وصل نیست', 'never': 'هنوز وصل نشده'}.get(st['panel'], ''),
            'ae_panel', 'نصب پنل افتر', 'lumo')


def setup_lumo_env(sync=False):
    """the render packages of Lumo (torch CPU, g2p_en, OpenCV ...) into Trilomo's .venv (or the Python of settings › lumo)"""
    if ENVJOB['running']:
        return {'ok': False, 'err': 'busy', 'msg': 'یک نصب در حال انجام است'}
    L = G.get('lumo')
    d = here()

    def work():
        ENVJOB.update(running=True, kind='lumo', ok=None, msg='', t0=time.time())
        try:
            py = L.python() if L is not None else ''
            if not py or not os.path.isfile(py):
                py = _venv_py(d)
            if not py:
                ENVJOB.update(ok=False, msg='اول پیش‌نیازهای خود Trilomo را نصب کن (محیط پایتون)')
                return
            ok = _run_logged([py, '-m', 'pip', 'install', 'torch', 'torchaudio', '--index-url', 'https://download.pytorch.org/whl/cpu',
                              '--disable-pip-version-check', '--timeout', '90', '--retries', '8'], d, 'env_lumo', 5400)
            if ok:
                args = [py, '-m', 'pip', 'install', '-r', os.path.join('lumo', 'requirements_lumo.txt'), '--disable-pip-version-check', '--timeout', '60', '--retries', '8']
                wh = os.path.join(d, 'installer', 'wheels')
                if os.path.isdir(wh):
                    args += ['--find-links', wh]
                ok = _run_logged(args, d, 'env_lumo', 3600)
            if ok:
                lumo_missing(py, fresh=True)
                if L is not None:
                    L.write_paths()
            ENVJOB.update(ok=ok, msg='پیش‌نیازهای رندر لومو نصب شد' if ok else 'pip خطا داد؛ اینترنت یا VPN را چک کن (گزارش: logs/env_lumo.log)')
        finally:
            ENVJOB['running'] = False

    if sync:
        work()
        return {'ok': bool(ENVJOB['ok']), 'msg': ENVJOB['msg']}
    threading.Thread(target=work, daemon=True, name='env-lumo').start()
    return {'ok': True}


ENVJOB = {'running': False, 'kind': '', 'ok': None, 'msg': '', 't0': 0}


def _gpu_extras(py, d):
    """0.10: the CUDA parts of Whisper only when an NVIDIA GPU exists (big download, never inside the offline Setup)"""
    req = os.path.join(d, 'requirements_gpu.txt')
    if not os.path.isfile(req) or not shutil.which('nvidia-smi'):
        return
    _run_logged([py, '-m', 'pip', 'install', '-r', 'requirements_gpu.txt', '--disable-pip-version-check', '--timeout', '60', '--retries', '5'], d, 'env_gpu', 3600)


def setup_env(kind, base=None, sync=False):
    """create <program>/.venv (if missing) and pip install its requirements.txt; kind = trilomo | memevault | mascot"""
    if ENVJOB['running']:
        return {'ok': False, 'err': 'busy', 'msg': 'یک نصب در حال انجام است'}
    d = prog_dir(kind)
    if not d:
        return {'ok': False, 'err': 'nodir', 'msg': 'پوشه‌ی برنامه پیدا نشد'}

    def work():
        ENVJOB.update(running=True, kind=kind, ok=None, msg='', t0=time.time())
        try:
            bp = base or base_python()
            vp = _venv_py(d)
            if kind == 'trilomo' and sys.prefix != sys.base_prefix:
                vp = sys.executable[:-len('pythonw.exe')] + 'python.exe' if sys.executable.lower().endswith('pythonw.exe') else sys.executable
            if not vp:
                if not bp:
                    ENVJOB.update(ok=False, msg='پایتون کامل پیدا نشد؛ پایتون 3.12 را از python.org نصب کن (تیک Add to PATH)')
                    return
                ok = _run_logged([bp, '-m', 'venv', '.venv'], d, 'env_' + kind, 600)
                vp = _venv_py(d)
                if not ok or not vp:
                    ENVJOB.update(ok=False, msg='ساختن .venv نشد؛ گزارش در logs/env_%s.log' % kind)
                    return
            req = os.path.join(d, 'requirements.txt')
            if os.path.isfile(req):
                _run_logged([vp, '-m', 'pip', 'install', '--upgrade', 'pip', '--disable-pip-version-check', '-q'], d, 'env_' + kind, 600)
                args = [vp, '-m', 'pip', 'install', '-r', 'requirements.txt', '--disable-pip-version-check', '--timeout', '60', '--retries', '8']
                wh = os.path.join(here(), 'installer', 'wheels')
                ok = False
                if os.path.isdir(wh):                       # offline first (the wheels the installer brought), then the internet
                    ok = _run_logged([vp, '-m', 'pip', 'install', '--no-index', '--find-links', wh, '-r', 'requirements.txt',
                                      '--disable-pip-version-check'], d, 'env_' + kind)
                    args += ['--find-links', wh]
                if not ok:
                    ok = _run_logged(args, d, 'env_' + kind)
                if ok and kind == 'trilomo':
                    _gpu_extras(vp, d)
                if kind == 'trilomo':
                    import importlib
                    importlib.invalidate_caches()           # the running Trilomo sees the new packages without a restart
                ENVJOB.update(ok=ok, msg=('پیش‌نیازهای %s نصب شد' % KINDS[kind]['title']) if ok else
                              ('pip خطا داد؛ اینترنت یا VPN را چک کن (گزارش: logs/env_%s.log). ' % kind) + (OFFLINE_HINT if kind == 'trilomo' else ''))
            else:
                ENVJOB.update(ok=True, msg='.venv آماده است')
        finally:
            ENVJOB['running'] = False

    if sync:
        work()
        return {'ok': bool(ENVJOB['ok']), 'msg': ENVJOB['msg']}
    threading.Thread(target=work, daemon=True, name='env').start()
    return {'ok': True}


def fix(k):
    """small fixes behind the buttons of the health list"""
    if k == 'webview2':
        exe = os.path.join(here(), 'installer', 'MicrosoftEdgeWebview2Setup.exe')
        if os.name == 'nt' and os.path.isfile(exe):
            subprocess.Popen([exe, '/silent', '/install'])
            return {'ok': True, 'msg': 'نصب WebView2 شروع شد؛ بعد از چند دقیقه Trilomo را دوباره باز کن'}
        import webbrowser
        webbrowser.open('https://go.microsoft.com/fwlink/p/?LinkId=2124703')
        return {'ok': True, 'msg': 'صفحه‌ی دانلود WebView2 باز شد'}
    if k == 'ae_panel':
        L = G.get('lumo')
        r = L.install_panel() if L is not None else {'ok': False, 'err': 'missing'}
        if r.get('ok'):
            return {'ok': True, 'msg': 'نصب پنل افتر باز شد؛ بعدش افتر را کامل ببند و باز کن (Window › Trilomo Lumo.jsx)'}
        return {'ok': False, 'msg': {'windows_only': 'فقط روی ویندوز', 'missing': 'فایل نصب پنل پیدا نشد'}.get(r.get('err'), r.get('msg') or 'نشد')}
    if k == 'net_test':
        return net_test()
    if k == 'net_diag':
        return net_diag()
    if k == 'env_lumo':
        return setup_lumo_env()
    if k.startswith('env_') or k == 'trilomo_env':
        kind = 'trilomo' if k == 'trilomo_env' else k[4:]
        if kind not in KINDS:
            return {'ok': False, 'msg': '؟'}
        return setup_env(kind)
    return {'ok': False, 'msg': 'ناشناخته'}


# ---------------------------------------------------------------- command line (used by the installer)
def cli_setup_engines(base):
    """trilomo.py --setup-engines [--base-python X] [--lumo]: the heavy parts of the built-in core; with --lumo (Setup: the
    "Lumo render engine" component) also torch CPU + the Lumo render packages, unless a ready Python is found"""
    print('Trilomo Studio - checking the heavy parts and Lumo')
    try:
        import core_bridge
        miss = core_bridge.missing_packages()
    except Exception:
        miss = ['?']
    if miss:
        print('  - Trilomo: installing %s (internet needed) ...' % ', '.join(miss))
        r = setup_env('trilomo', base=base, sync=True)
        print('    ' + ('done' if r.get('ok') else 'FAILED - see logs/env_trilomo.log; Trilomo > Settings > Version & update can retry'))
    else:
        print('  - Trilomo: all parts ready')
    L = G.get('lumo')
    if L is not None:
        L.write_paths()
        st = L.status()
        print('  - Lumo %s: drawings %s' % (st['version'], st['res'] or 'not found yet (Trilomo > Settings > Lumo)'))
        if G.get('want_lumo'):
            miss = lumo_missing(st['python'], fresh=True)
            if miss:
                print('  - Lumo render engine: installing %s (internet needed, ~1 GB) ...' % ', '.join(miss))
                r = setup_lumo_env(sync=True)
                print('    ' + ('done' if r.get('ok') else 'FAILED - see logs/env_lumo.log; Trilomo > Settings > Version & update can retry'))
            else:
                print('  - Lumo render engine: ready (%s)' % st['python'])
    sys.stdout.flush()
