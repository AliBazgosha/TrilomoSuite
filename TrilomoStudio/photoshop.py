"""Trilomo Studio - phase 3: live Photoshop.

How it talks to Photoshop: no plugin.  Windows lets other programs drive Photoshop through COM; Trilomo writes a tiny .jsx
call (`var ARGS = {...}; $.evalFile(trilomo_ps.jsx); TRILOMO.call("fn", ARGS)`) and runs it with the built-in Windows
Script Host (`cscript run.js file.jsx`).  The jsx writes its JSON answer to a temp file.  Jobs run one by one in a queue
(Photoshop is single-threaded), every job has a Persian status line, and a timeout never freezes Trilomo.

Per shot (key = shot_01 ...):
    source   04_storyboard/shots/*  >  MemeVault episodes/<id>/images/*  >  Flow images of the linked episode
    05_photoshop/<key>.psd      the working file (made from the source the first time; the source is never changed)
    05_photoshop/<key>.png      flattened copy - re-exported automatically on every Save in Photoshop ("live")
    05_photoshop/cutouts/<key>_subject.png / _plate.png   Select Subject layer / content-aware clean background (parallax)
    -> "send to storyboard" copies <key>.png to MemeVault episodes/<id>/images/<key>.png (MemeVault's rough cut uses it);
       an older own image there is moved to images/_before_ps/ first (MemeVault skips "_" names) - reversible.
Thumbnail: 10_export/thumbnail.psd + thumbnail.jpg (1280x720) or thumbnail_9x16.* - from your template PSD (text layer +
smart object) or built from scratch (cover image + bold caption with stroke).

TRILOMO_PS_MOCK=1 = a Pillow simulator of Photoshop (only for tests; never on by default).
"""
import glob
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

X = {}
IMG = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff')
NOWIN = 0x08000000
JOBS = []
_q = queue.Queue()
_lock = threading.Lock()
_st = {'version': None, 'ping_t': 0, 'actions': None, 'actions_t': 0, 'docs': None, 'active': None}
_seen = {}
ERR_FA = {
    'busy': 'فتوشاپ مشغول است؛ اگر پنجره یا دیالوگی در فتوشاپ باز است ببندش و دوباره بزن.',
    'com': 'اتصال به فتوشاپ نشد.',
    'nocom': 'ویندوز فتوشاپ را برای کنترل از بیرون (COM) نمی‌شناسد؛ یک بار فتوشاپ را باز کن و دوباره امتحان کن.',
    'timeout': 'فتوشاپ ۵ دقیقه جواب نداد (شاید منتظر تو است). کار در فتوشاپ ادامه پیدا می‌کند.',
    'nosubject': 'فتوشاپ در این تصویر سوژه‌ای پیدا نکرد.',
    'nodoc': 'هیچ سندی در فتوشاپ باز نیست.',
    'notwin': 'اتصال فتوشاپ فقط روی ویندوز کار می‌کند.',
    'closed': 'فتوشاپ باز نیست.',
    'nosrc': 'برای این شات فایلی پیدا نشد.',
    'nomv': 'این پروژه به اپیزودی وصل نیست (یا پوشه‌ی اپیزود هنوز ساخته نشده).',
    'nopng': 'هنوز نسخه‌ی فتوشاپ این شات ساخته نشده.',
    'jsx': 'خطا داخل فتوشاپ: ',
    'py': 'خطا: ',
}
KIND_FA = {'ping': 'اتصال', 'open': 'باز کردن', 'cutout': 'جدا کردن سوژه', 'action': 'اکشن', 'actions': 'خواندن اکشن‌ها',
           'export': 'خروجی PNG', 'thumb': 'تامبنیل', 'send': 'فرستادن به استوری‌بورد'}


def init(here, cfg, save_cfg, log, win, pj, adobe_status, active_project, invalidate):
    X.update(here=here, cfg=cfg, save_cfg=save_cfg, log=log, win=win, PJ=pj, adobe=adobe_status, active=active_project,
             inval=invalidate)
    threading.Thread(target=_worker, daemon=True, name='ps-worker').start()
    threading.Thread(target=_watch, daemon=True, name='ps-watch').start()


def mock():
    return os.environ.get('TRILOMO_PS_MOCK') == '1'


def C(k, d=None):
    v = X['cfg']().get(k)
    return d if v in (None, '') else v


def available():
    return bool(X['win'] or mock())


def running():
    if mock():
        return True
    if not X['win']:
        return False
    return bool((X['adobe']().get('ps') or {}).get('running'))


def installed():
    if mock():
        return ['2025']
    return (X['adobe']().get('ps') or {}).get('installed') or []


def exe_path():
    roots = [os.environ.get(e) for e in ('ProgramFiles', 'ProgramW6432') if os.environ.get(e)]
    best = ''
    for r in dict.fromkeys(roots):
        for p in sorted(glob.glob(os.path.join(r, 'Adobe', 'Adobe Photoshop 20*', 'Photoshop.exe'))):
            if '(Beta)' not in p:
                best = p
    return best


def _fs(p):
    return p.replace('\\', '/') if isinstance(p, str) else p


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return None


# ---------------------------------------------------------------- one call into Photoshop
def call(fn, args, timeout=300):
    tmp = os.path.join(tempfile.gettempdir(), 'trilomo_ps')
    os.makedirs(tmp, exist_ok=True)
    tag = uuid.uuid4().hex[:10]
    out = os.path.join(tmp, tag + '.json')
    a = {k: _fs(v) for k, v in args.items()}
    a['__out'] = _fs(out)
    if mock():
        return SIM.call(fn, a)
    if not X['win']:
        return {'ok': False, 'err': 'notwin'}
    jsx = os.path.join(tmp, tag + '.jsx')
    lib = os.path.join(X['here'], 'adobe', 'ps', 'trilomo_ps.jsx')
    code = 'var ARGS = %s;\n$.evalFile(new File(%s));\nTRILOMO.call(%s, ARGS);\n' % (
        json.dumps(a, ensure_ascii=True), json.dumps(_fs(lib)), json.dumps(fn))
    with open(jsx, 'w', encoding='ascii') as f:
        f.write(code)
    runjs = os.path.join(X['here'], 'adobe', 'ps', 'run.js')
    try:
        r = subprocess.run(['cscript', '//nologo', '//E:jscript', runjs, jsx], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, creationflags=NOWIN)
        txt = (r.stdout or b'').decode('mbcs' if X['win'] else 'utf-8', 'replace').strip()
    except subprocess.TimeoutExpired:
        return {'ok': False, 'err': 'timeout'}
    except OSError as e:
        return {'ok': False, 'err': 'com', 'msg': str(e)}
    finally:
        _rm(jsx)
    if not txt.startswith('OK'):
        m = re.match(r'ERR (\d+) ?(.*)', txt)
        code = int(m.group(1)) if m else 0
        err = 'busy' if code in (266, 0x0001, 10) or 'busy' in txt.lower() else 'nocom' if code == 429 else 'com'
        X['log']('photoshop', fn, 'COM failed:', txt[:300])
        return {'ok': False, 'err': err, 'msg': (m.group(2) if m else txt)[:300]}
    try:
        with open(out, encoding='utf-8-sig') as f:
            res = json.load(f)
    except (OSError, ValueError) as e:
        return {'ok': False, 'err': 'com', 'msg': 'no answer from Photoshop (%s)' % e}
    finally:
        _rm(out)
    return res


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------------- job queue
def _pub(j):
    return {k: v for k, v in j.items() if not k.startswith('_')}


def submit(kind, fn, pid='', key='', label='', quiet=False):
    j = {'id': uuid.uuid4().hex[:8], 'kind': kind, 'kind_fa': KIND_FA.get(kind, kind), 'pid': pid, 'key': key,
         'label': label, 'state': 'queued', 'msg': '', 't': time.time(), 't1': 0, 'quiet': quiet, '_fn': fn}
    with _lock:
        JOBS.append(j)
        del JOBS[:-60]
    _q.put(j)
    return _pub(j)


def busy_keys():
    with _lock:
        return {(j['key'], j['kind']) for j in JOBS if j['state'] in ('queued', 'run')}


def cancel():
    n = 0
    with _lock:
        for j in JOBS:
            if j['state'] == 'queued':
                j['state'], j['msg'], n = 'cancel', 'لغو شد', n + 1
    return n


def _worker():
    while True:
        j = _q.get()
        if j['state'] != 'queued':
            continue
        j['state'] = 'run'
        try:
            res = j['_fn']() or {'ok': True}
        except Exception as e:                          # never kill the worker
            X['log']('photoshop job failed', j['kind'], repr(e))
            res = {'ok': False, 'err': 'py', 'msg': repr(e)[:300]}
        j['t1'] = time.time()
        j['state'] = 'ok' if res.get('ok') else 'err'
        if res.get('ok'):
            j['msg'] = res.get('say') or ''
        else:
            j['msg'] = ERR_FA.get(res.get('err'), ERR_FA['com']) + (
                (res.get('msg') or '') if res.get('err') in ('jsx', 'py', 'com') else '')
        j['_fn'] = None
        if j['pid']:
            try:
                X['inval'](j['pid'])
                if res.get('ok') and res.get('hist'):
                    X['PJ'].note(j['pid'], res['hist'])
            except Exception:
                pass


# ---------------------------------------------------------------- shots of a project
def _key(stem):
    m = re.match(r'^(?:shot[_\- ]?)?0*(\d{1,3})(?:[_\- ].*)?$', stem, re.I)
    return 'shot_%02d' % int(m.group(1)) if m else (re.sub(r'[^\w\-]+', '_', stem).strip('_')[:40] or 'image')


def _label(key):
    m = re.match(r'^shot_(\d+)$', key)
    return ('شات ' + m.group(1)) if m else key


def paths(p, key):
    d = os.path.join(p, '05_photoshop')
    return {'psd': os.path.join(d, key + '.psd'), 'png': os.path.join(d, key + '.png'),
            'subject': os.path.join(d, 'cutouts', key + '_subject.png'), 'plate': os.path.join(d, 'cutouts', key + '_plate.png')}


def _sources(pid):
    PJ = X['PJ']
    pj, p = PJ._load(pid)
    out = {}

    def add(key, path, kind, rel, src):
        if key not in out and os.path.isfile(path):
            out[key] = {'path': path, 'kind': kind, 'rel': rel, 'src': src, 'name': os.path.basename(path), 'mtime': _mt(path)}

    sd = os.path.join(p, '04_storyboard', 'shots')
    for f in sorted(glob.glob(os.path.join(sd, '*'))):
        if os.path.splitext(f)[1].lower() in IMG:
            add(_key(os.path.splitext(os.path.basename(f))[0]), f, 'project', '04_storyboard/shots/' + os.path.basename(f), '')
    sid = (pj.get('links') or {}).get('mv_sid')
    epd = PJ.mv_ep_dir(sid) if sid is not None else ''
    if epd:
        for f in sorted(glob.glob(os.path.join(epd, 'images', '*'))):
            n = os.path.basename(f)
            if not n.startswith('_') and os.path.splitext(n)[1].lower() in IMG:
                add(_key(os.path.splitext(n)[0]), f, 'mv', 'images/' + n, 'mv')
        try:
            PJ.mv_data()
            for f in PJ._flow_files(sid):
                if f['ext'] in IMG:
                    lab = f.get('label')
                    add(_key(str(lab)) if lab else _key(os.path.splitext(f['name'])[0]), f['rel'], 'flow', f['rel'], 'flow')
        except Exception:
            pass
    return pj, p, epd, out


def shots(pid):
    pj, p, epd, src = _sources(pid)
    keys = set(src)
    for f in glob.glob(os.path.join(p, '05_photoshop', '*.psd')):
        keys.add(os.path.splitext(os.path.basename(f))[0])
    bk = busy_keys()
    items = []
    for key in sorted(keys, key=lambda k: (0, int(k[5:])) if re.match(r'^shot_\d+$', k) else (1, k)):
        P = paths(p, key)
        it = {'key': key, 'label': _label(key), 'src': src.get(key), 'psd': _mt(P['psd']), 'png': _mt(P['png']),
              'subject': _mt(P['subject']), 'plate': _mt(P['plate']), 'busy': sorted(k for kk, k in bk if kk == key)}
        if it['src']:
            it['src'] = {k: v for k, v in it['src'].items() if k != 'path'}
        it['stale'] = bool(it['psd'] and (not it['png'] or it['psd'] > it['png'] + 1))
        mvp = os.path.join(epd, 'images', key + '.png') if epd else ''
        it['mv_sent'] = bool(mvp and it['png'] and os.path.isfile(mvp) and os.path.getsize(mvp) == os.path.getsize(P['png'])
                             and _mt(mvp) >= it['png'] - 1)
        items.append(it)
    return items, bool(epd)


def thumbs(p):
    out = []
    for f in sorted(glob.glob(os.path.join(p, '10_export', 'thumbnail*.jpg'))):
        out.append({'rel': '10_export/' + os.path.basename(f), 'name': os.path.basename(f), 'mtime': _mt(f),
                    'psd': os.path.isfile(f[:-4] + '.psd')})
    return out


# ---------------------------------------------------------------- state for the page
def state(pid):
    if running() and (not _st['version'] or time.time() - _st['ping_t'] > 90) and not busy_keys():
        _st['ping_t'] = time.time()
        submit('ping', _ping, quiet=True)
    if not running():
        _st['version'] = None
    out = {'ok': True, 'avail': available(), 'mock': mock(), 'win': X['win'], 'running': running(), 'installed': installed(),
           'exe': bool(exe_path()) or mock(), 'version': _st['version'], 'docs': _st['docs'], 'active_doc': _st['active'],
           'actions': _st['actions'], 'pid': pid or '',
           'cfg': {'auto_export': bool(C('ps_auto_export', True)), 'font': C('ps_thumb_font', 'Impact'),
                   'color': C('ps_thumb_color', '#FFFFFF'), 'stroke': C('ps_thumb_stroke', '#000000'),
                   'stroke_px': int(C('ps_thumb_stroke_px', 10)), 'template': C('ps_thumb_template', ''),
                   'template_ok': bool(C('ps_thumb_template', '')) and os.path.isfile(C('ps_thumb_template', ''))}}
    with _lock:
        out['jobs'] = [_pub(j) for j in JOBS if not j['quiet']][-20:][::-1]
        out['busy'] = sum(1 for j in JOBS if j['state'] in ('queued', 'run') and not j['quiet'])
    out['shots'], out['mv'], out['thumbs'] = [], False, []
    if pid:
        try:
            out['shots'], out['mv'] = shots(pid)
            out['thumbs'] = thumbs(X['PJ']._pdir(pid))
        except (FileNotFoundError, ValueError):
            out['pid'] = ''
    return out


def _ping():
    r = call('ping', {}, 60)
    if r.get('ok'):
        _st.update(version=r.get('version'), docs=r.get('docs'), active=r.get('active'), ping_t=time.time())
        r['say'] = 'فتوشاپ %s وصل است' % (r.get('version') or '')
    return r


# ---------------------------------------------------------------- commands from the page
def do(b):
    act = b.get('act')
    pid = b.get('id') or ''
    if act == 'cancel':
        return {'ok': True, 'n': cancel()}
    if act == 'cfg':
        allow = {'auto_export': 'ps_auto_export', 'font': 'ps_thumb_font', 'color': 'ps_thumb_color', 'stroke': 'ps_thumb_stroke',
                 'stroke_px': 'ps_thumb_stroke_px', 'template': 'ps_thumb_template'}
        X['save_cfg']({allow[k]: v for k, v in (b.get('cfg') or {}).items() if k in allow})
        return {'ok': True}
    if not available():
        return {'ok': False, 'err': 'notwin', 'msg': ERR_FA['notwin']}
    if act == 'launch':
        if running():
            return {'ok': True, 'already': True}
        exe = exe_path()
        if not exe:
            return {'ok': False, 'err': 'noexe', 'msg': 'فایل Photoshop.exe در Program Files\\Adobe پیدا نشد.'}
        os.startfile(exe)                               # noqa - Windows only
        return {'ok': True}
    if act == 'ping':
        _st['ping_t'] = time.time()
        return {'ok': True, 'job': submit('ping', _ping)}
    if act == 'actions':
        if not running():
            return {'ok': False, 'err': 'closed', 'msg': ERR_FA['closed']}

        def fn():
            r = call('actions', {}, 60)
            if r.get('ok'):
                _st.update(actions=r.get('sets') or [], actions_t=time.time())
                r['say'] = '%d مجموعه اکشن' % len(r.get('sets') or [])
            return r
        return {'ok': True, 'job': submit('actions', fn)}
    if act == 'thumb':
        return _thumb(pid, b)
    # ---- per shot
    keys = b.get('keys') or ([b['key']] if b.get('key') else [])
    if act == 'action' and not keys:                    # the active Photoshop document
        st, an = b.get('set'), b.get('action')
        return {'ok': True, 'job': submit('action', lambda: _say(call('action', {'set': st, 'action': an, 'front': True}),
                                                                       'اکشن «%s» روی سند فعال' % an), label=an)}
    try:
        pj, p, epd, src = _sources(pid)
    except (FileNotFoundError, ValueError):
        return {'ok': False, 'err': 'notfound', 'msg': 'پروژه پیدا نشد'}
    jobs, bad = [], []
    for key in keys:
        P = paths(p, key)
        s = src.get(key)
        if act != 'send' and not s and not os.path.isfile(P['psd']):
            bad.append(key)
            continue
        base = {'src': s['path'] if s else '', 'psd': P['psd'], 'png': P['png']}
        lab = _label(key)
        if act == 'open':
            fn = (lambda base=base, lab=lab: _say(call('open', dict(base, front=True)), '%s در فتوشاپ باز شد' % lab))
        elif act == 'cutout':
            a = dict(base, subject=P['subject'], plate=bool(b.get('plate')), plate_png=P['plate'] if b.get('plate') else '',
                     remove=bool(b.get('remove')), front=len(keys) == 1)
            fn = (lambda a=a, lab=lab: _say(call('cutout', a), 'سوژه‌ی %s جدا شد' % lab, '✂️ سوژه‌ی %s جدا شد (فتوشاپ)' % lab))
        elif act == 'action':
            a = dict(base, set=b.get('set'), action=b.get('action'), front=len(keys) == 1)
            fn = (lambda a=a, lab=lab: _say(call('action', a), 'اکشن «%s» روی %s' % (a['action'], lab),
                                            '🎬 اکشن «%s» روی %s' % (a['action'], lab)))
        elif act == 'export':
            fn = (lambda P=P: _export(P['psd'], P['png'], False))
        elif act == 'send':
            fn = (lambda key=key, P=P, epd=epd: _send(key, P, epd))
        else:
            return {'ok': False, 'err': 'badact'}
        jobs.append(submit(act, fn, pid, key, lab))
    if bad and not jobs:
        return {'ok': False, 'err': 'nosrc', 'msg': ERR_FA['nosrc']}
    return {'ok': True, 'jobs': jobs, 'skipped': bad}


def _say(r, say, hist=None):
    if r.get('ok'):
        r['say'] = say
        if hist:
            r['hist'] = hist
    return r


def _export(psd, out, only_open=True):
    """re-export the flattened PNG/JPG of a PSD: through Photoshop when the document is open there, else from the
    composite image stored inside the PSD (Pillow) - so closing Photoshop never leaves a stale picture behind"""
    key = 'jpg' if out.lower().endswith('.jpg') else 'png'
    if running():
        r = call('export', {'psd': psd, key: out, 'only_open': only_open}, 120)
        if r.get('ok') or r.get('err') != 'not_open':
            return _say(r, 'خروجی تازه‌ی %s' % os.path.basename(out))
    try:
        from PIL import Image
        im = Image.open(psd)
        im.load()
        if key == 'jpg':
            im = im.convert('RGB')
            im.save(out, quality=92)
        else:
            im.save(out)
        return {'ok': True, 'say': 'خروجی تازه‌ی %s (از داخل PSD)' % os.path.basename(out)}
    except ImportError:
        return {'ok': False, 'err': 'py', 'msg': 'Pillow نصب نیست'}
    except Exception as e:
        return {'ok': False, 'err': 'py', 'msg': 'PSD composite: %s' % e}


def _send(key, P, epd):
    if not epd:
        return {'ok': False, 'err': 'nomv'}
    if not os.path.isfile(P['png']):
        return {'ok': False, 'err': 'nopng'}
    imd = os.path.join(epd, 'images')
    os.makedirs(imd, exist_ok=True)
    dst = os.path.join(imd, key + '.png')
    moved = []
    for f in os.listdir(imd):                           # an older own image of this shot -> images/_before_ps/
        stem, ext = os.path.splitext(f)
        fp = os.path.join(imd, f)
        if f.startswith('_') or not os.path.isfile(fp) or ext.lower() not in IMG or _key(stem) != key:
            continue
        if fp == dst and os.path.getsize(fp) == os.path.getsize(P['png']) and _same(fp, P['png']):
            continue
        bk = os.path.join(imd, '_before_ps')
        os.makedirs(bk, exist_ok=True)
        shutil.move(fp, os.path.join(bk, '%s.%s%s' % (stem, time.strftime('%Y%m%d-%H%M%S'), ext)))
        moved.append(f)
    shutil.copy2(P['png'], dst)
    lab = _label(key)
    return {'ok': True, 'say': '%s به استوری‌بورد رفت' % lab + (' (قبلی در _before_ps)' if moved else ''),
            'hist': '📤 %s از فتوشاپ به استوری‌بورد' % lab}


def _same(a, b):
    with open(a, 'rb') as f1, open(b, 'rb') as f2:
        return f1.read() == f2.read()


def _thumb(pid, b):
    try:
        p = X['PJ']._pdir(pid)
        pj, _ = X['PJ']._load(pid)
    except (FileNotFoundError, ValueError):
        return {'ok': False, 'err': 'notfound', 'msg': 'پروژه پیدا نشد'}
    img = ''
    if b.get('key'):
        _, p2, _, src = _sources(pid)
        P = paths(p, b['key'])
        img = P['png'] if os.path.isfile(P['png']) else (src.get(b['key']) or {}).get('path', '')
    vert = b.get('size') == '9x16'
    w, h = (1080, 1920) if vert else (1280, 720)
    base = os.path.join(p, '10_export', 'thumbnail_9x16' if vert else 'thumbnail')
    cfgv = {'font': b.get('font') or C('ps_thumb_font', 'Impact'), 'color': b.get('color') or C('ps_thumb_color', '#FFFFFF'),
            'stroke': b.get('stroke') or C('ps_thumb_stroke', '#000000'), 'stroke_px': int(b.get('stroke_px') or C('ps_thumb_stroke_px', 10))}
    X['save_cfg']({'ps_thumb_font': cfgv['font'], 'ps_thumb_color': cfgv['color'], 'ps_thumb_stroke': cfgv['stroke'],
                   'ps_thumb_stroke_px': cfgv['stroke_px']})
    tpl = C('ps_thumb_template', '') if b.get('template', True) else ''
    a = dict(cfgv, w=w, h=h, img=img, text=(b.get('text') or '').strip(), template=tpl if tpl and os.path.isfile(tpl) else '',
             psd=base + '.psd', jpg=base + '.jpg', front=True)
    return {'ok': True, 'job': submit('thumb', lambda: _say(call('thumb', a, 300), 'تامبنیل %d×%d ساخته شد' % (w, h),
                                                            '🖼️ تامبنیل %s ساخته شد' % ('۹:۱۶' if vert else '۱۶:۹')),
                                      pid, 'thumb', 'تامبنیل')}


# ---------------------------------------------------------------- live: every Save in Photoshop re-exports the PNG/JPG
def _watch():
    while True:
        time.sleep(2)
        try:
            if not C('ps_auto_export', True) or not available():
                continue
            pid = X['active']()
            if not pid:
                continue
            p = X['PJ']._pdir(pid)
            now = time.time()
            bk = busy_keys()
            for psd in glob.glob(os.path.join(p, '05_photoshop', '*.psd')) + glob.glob(os.path.join(p, '10_export', '*.psd')):
                m = _mt(psd)
                out = psd[:-4] + ('.jpg' if os.sep + '10_export' + os.sep in psd else '.png')
                tm = _mt(out) or 0
                if not m or m <= tm + 0.5 or now - m < 1.5 or _seen.get(psd) == m:
                    continue
                key = os.path.splitext(os.path.basename(psd))[0]
                if any(kk == key for kk, _ in bk):
                    continue
                _seen[psd] = m
                submit('export', (lambda psd=psd, out=out, key=key: _say(_export(psd, out, True), '🔄 %s بعد از Save به‌روز شد' % _label(key))),
                       pid, key, _label(key))
        except Exception as e:
            X['log']('ps watch', repr(e))
            time.sleep(5)


# ---------------------------------------------------------------- simulator (tests only: TRILOMO_PS_MOCK=1)
class _Sim:
    def __init__(self):
        self.docs = []

    def call(self, fn, a):
        time.sleep(0.4)
        try:
            return getattr(self, 'f_' + fn)(a)
        except Exception as e:
            return {'ok': False, 'err': 'jsx', 'msg': repr(e)}

    @staticmethod
    def _img(p):
        from PIL import Image
        im = Image.open(p)
        im.load()
        return im.convert('RGBA')

    def _ensure(self, a):
        if not os.path.isfile(a['psd']):
            os.makedirs(os.path.dirname(a['psd']), exist_ok=True)
            self._img(a['src']).save(a['psd'], 'PNG')    # the simulator's "PSD" is a PNG inside
            made = True
        else:
            made = False
        if a['psd'] not in self.docs:
            self.docs.append(a['psd'])
        return made

    def f_ping(self, a):
        return {'ok': True, 'version': '26.0.0 (simulator)', 'docs': len(self.docs), 'active': os.path.basename(self.docs[-1]) if self.docs else None}

    def f_open(self, a):
        made = self._ensure(a)
        if made and a.get('png'):
            self._img(a['psd']).save(a['png'])
        return {'ok': True, 'made': made}

    def f_cutout(self, a):
        from PIL import Image, ImageDraw, ImageFilter
        self._ensure(a)
        im = self._img(a['psd'])
        m = Image.new('L', im.size, 0)
        w, h = im.size
        ImageDraw.Draw(m).ellipse([w * .28, h * .18, w * .72, h * .9], fill=255)
        if a.get('subject'):
            os.makedirs(os.path.dirname(a['subject']), exist_ok=True)
            s = im.copy(); s.putalpha(m); s.save(a['subject'])
        if a.get('plate_png'):
            im.filter(ImageFilter.GaussianBlur(18)).save(a['plate_png'])
        out = im.copy()
        if a.get('remove'):
            out.putalpha(m)
        out.save(a['psd'], 'PNG')
        out.save(a['png'])
        return {'ok': True, 'plate': bool(a.get('plate'))}

    def f_actions(self, a):
        return {'ok': True, 'sets': [{'set': 'Default Actions', 'actions': ['Vignette (selection)', 'Sepia Toning (layer)', 'Wood Frame - 50 pixel']},
                                     {'set': 'Trilomo', 'actions': ['Pinicore warm grade', 'Sharpen for Shorts']}]}

    def f_action(self, a):
        from PIL import ImageOps
        if not a.get('psd'):
            return {'ok': True} if self.docs else {'ok': False, 'err': 'nodoc'}
        self._ensure(a)
        im = self._img(a['psd'])
        rgb = ImageOps.autocontrast(im.convert('RGB'), cutoff=4)
        rgb.save(a['psd'], 'PNG')
        rgb.save(a['png'])
        return {'ok': True}

    def f_export(self, a):
        if a['psd'] not in self.docs:
            if a.get('only_open'):
                return {'ok': False, 'err': 'not_open'}
        im = self._img(a['psd'])
        if a.get('png'):
            im.save(a['png'])
        if a.get('jpg'):
            im.convert('RGB').save(a['jpg'], quality=90)
        return {'ok': True}

    def f_thumb(self, a):
        from PIL import Image, ImageDraw, ImageFont
        W, H = int(a['w']), int(a['h'])
        cv = Image.new('RGB', (W, H), '#111')
        if a.get('img'):
            im = self._img(a['img']).convert('RGB')
            s = max(W / im.width, H / im.height)
            im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1))
            cv.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
        t = (a.get('text') or '').upper()
        if t:
            size = int(H * (0.2 if W > H else 0.09))
            try:
                fnt = ImageFont.truetype('DejaVuSans-Bold.ttf', size)
            except OSError:
                fnt = ImageFont.load_default()
            d = ImageDraw.Draw(cv)
            bb = d.textbbox((0, 0), t, font=fnt, stroke_width=int(a.get('stroke_px') or 0))
            x, y = (W - (bb[2] - bb[0])) // 2, int(H * (0.86 if W > H else 0.72)) - (bb[3] - bb[1])
            d.text((x, y), t, font=fnt, fill=a.get('color') or '#fff', stroke_width=int(a.get('stroke_px') or 0), stroke_fill=a.get('stroke') or '#000')
        os.makedirs(os.path.dirname(a['jpg']), exist_ok=True)
        cv.save(a['jpg'], quality=90)
        cv.save(a['psd'], 'PNG')
        if a['psd'] not in self.docs:
            self.docs.append(a['psd'])
        return {'ok': True, 'text_layer': bool(t)}


SIM = _Sim()
