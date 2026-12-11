"""Trilomo Studio - phase 6 glue: routes of the Director (native edit), autopilot, QC, publish pack

GET  /api/cut?id=                 the edit (seeded from the project the first time) + everything the page needs
GET  /api/cut/file?id=&f=         a media file used by the edit (whitelisted: project, MemeVault, Mascot render, files in the edit)
GET  /api/cut/item?item=          a MemeVault library file (meme / sound) for the viewer
GET  /api/cut/thumb?item=         its thumbnail
GET  /api/cut/lib?q=&kind=        MemeVault library search
GET  /api/cut/wave?id=            voice waveform peaks
GET  /api/cut/lumo?id=&n=         one frame of the Lumo render
GET  /api/cut/job?id=             running job (direct / render / lumo / qc / pack)
GET  /api/auto?id=                autopilot state      GET /api/qc?id=   last QC
POST /api/cut/do  {id, act, ...}  save | seed | direct | command | add | src | render | lumo | cancel | restore | qc | pack
POST /api/auto/do {id, act, ...}  start | stop | approve | skip | opts
"""
import os, json, time, threading, subprocess, struct, glob

import ai as AI
import cut as CUT
import native as N
import qc as QC
import auto as AUTO
import board as BOARD
import qa as QA
import predict as PRED
import iterate as ITER
import live as LIVE
import music as MUSIC
import musicbot as MBOT
import musiccol as MCOL
import policy as POLICY
import hand as HAND

X = {}


def init(**kw):
    X.update(kw)
    common = dict(log=kw['log'], win=kw['win'], PJ=kw['PJ'], AD=kw['AD'], http_json=kw['http_json'], mv_port=kw['mv_port'],
                  inval=kw['inval'])
    AI.init(kw['memevault_dir'], kw['mv_cfg'], kw['log'])
    CUT.init(**common, cfg=kw['cfg'], AI=AI, lumo_dir=kw['lumo_dir'], lumo_python=kw['lumo_python'], lumo_res=kw['lumo_res'], lumo_ready=kw['lumo_ready'])
    LIVE.init(**common, cfg=kw['cfg'], save_cfg=kw['save_cfg'], CUT=CUT, PS=kw['PS'], AI=AI, data_home=kw['data_home'])
    HAND.CACHE = os.path.join(kw['data_home'](), 'cache', 'hand')         # 1.3.5: turned / flipped narrator-hand pictures
    N.init(**common, cfg=kw['cfg'], memevault_dir=kw['memevault_dir'], CUT=CUT, LIVE=LIVE, HAND=HAND)
    QC.init(**common, CUT=CUT, NATIVE=N, AI=AI)
    BOARD.init(**common, CUT=CUT, PS=kw['PS'], mv_on=kw['mv_on'], active=kw['active'], LIVE=LIVE)
    QA.init(**common, CUT=CUT, NATIVE=N, QC=QC, AI=AI, mv_on=kw['mv_on'], active=kw['active'], cfg=kw['cfg'], save_cfg=kw['save_cfg'],
            data_home=kw['data_home'], mv_cfg=kw['mv_cfg'], auto_run=lambda pid: AUTO.RUN.get(pid))
    AUTO.init(**common, cfg=kw['cfg'], CUT=CUT, NATIVE=N, QC=QC, AI=AI, mv_on=kw['mv_on'], eng_start=kw.get('eng_start') or (lambda k: {'ok': False}), BOARD=BOARD, QA=QA, LIVE=LIVE)
    BOARD.X['QA'] = QA
    MUSIC.init(**common, cfg=kw['cfg'], save_cfg=kw['save_cfg'], data_home=kw['data_home'], CUT=CUT, AI=AI, NATIVE=N)     # 1.2
    MUSIC.X['proxy'] = lambda: str(((kw['mv_cfg']() or {}) if callable(kw.get('mv_cfg')) else {}).get('proxy') or '').strip()
    MBOT.init(log=kw['log'], cfg=kw['cfg'], M=MUSIC)
    MCOL.init(log=kw['log'], cfg=kw['cfg'], M=MUSIC, MB=MBOT)                  # 1.5.6: ready-made collections
    POLICY.init(**common, CUT=CUT, AI=AI, MUSIC=MUSIC)
    for mod in (CUT, N, QC, AUTO):
        mod.X['MUSIC'] = MUSIC
    QC.X['POLICY'] = AUTO.X['POLICY'] = POLICY
    AUTO.X['MBOT'] = MBOT
    PRED.init(log=kw['log'], PJ=kw['PJ'], http_json=kw['http_json'], mv_port=kw['mv_port'], cfg=kw['cfg'], save_cfg=kw['save_cfg'],
              data_home=kw['data_home'], active=kw['active'], AI=AI, CUT=CUT, QA=QA)
    ITER.init(log=kw['log'], PJ=kw['PJ'], http_json=kw['http_json'], mv_port=kw['mv_port'], cfg=kw['cfg'], save_cfg=kw['save_cfg'],
              data_home=kw['data_home'], active=kw['active'], AI=AI, CUT=CUT, QA=QA, PRED=PRED, mv_on=kw['mv_on'])
    AUTO.X['PRED'], AUTO.X['ITER'] = PRED, ITER
    ITER.start_ticker()


JOB_FA = {'render': 'رندر', 'preview': 'رندر پیش‌نمایش', 'final': 'خروجی نهایی', 'lumo': 'رندر لومو', 'direct': 'کارگردانی', 'qc': 'کنترل کیفیت',
          'pack': 'متن انتشار', 'images': 'تصویرها', 'rhythm': 'ریتم', 'command': 'فرمان', 'live': 'لایه‌ها و پس‌زمینه‌ی زنده',
          'music': 'موسیقی زمینه', 'mscan': 'تحلیل کتابخانه‌ی موسیقی', 'bench': 'الگوی کانال‌های مشابه', 'audition': 'پیش‌شنود موسیقی', 'policy': 'بررسی سیاست'}


def activity():
    """v0.9: everything running now (autopilot runs, renders / Lumo / directing started by hand, storyboard writing, the image robot)"""
    out = AUTO.activity()
    busy = {a['pid'] for a in out}
    for pid, j in list(CUT.JOBS.items()):
        if j.get('running') and pid not in busy:
            out.append({'kind': 'job', 'pid': pid, 'title': pid.split('_', 1)[-1].replace('_', ' '), 't': JOB_FA.get(j.get('kind')) or JOB_FA.get(str(j.get('kind') or '').split('_')[-1]) or (j.get('kind') or ''),
                        'msg': j.get('msg') or '', 'pct': j.get('pct') or 0, 'since': j.get('at') or 0})
    for pid, j in list(BOARD.MAKING.items()):
        if j.get('running') and pid not in busy:
            out.append({'kind': 'job', 'pid': pid, 'title': pid.split('_', 1)[-1].replace('_', ' '), 't': 'ساخت استوری‌بورد', 'msg': j.get('msg') or '', 'since': j.get('at') or 0})
    try:
        fl = X['PJ']._mv.get('flow') or {}
        if fl.get('running') and not any(a.get('k') == 'board' for a in out):
            jb = fl.get('job') or {}
            it = jb.get('items') or []
            out.append({'kind': 'robot', 'pid': '', 'title': jb.get('title') or '', 't': 'روبات تصویر', 'msg': fl.get('msg_fa') or fl.get('status') or '',
                        'done': sum(1 for i in it if i.get('status') == 'done'), 'n': len(it), 'since': jb.get('created') or 0})
    except Exception:
        pass
    return out


def _job(pid, kind, fn):
    j = CUT.JOBS.get(pid)
    if j and j.get('running'):
        return {'ok': False, 'err': 'busy', 'job': pub_job(pid)}
    j = CUT.JOBS[pid] = {'kind': kind, 'running': True, 'msg': '…', 'pct': 0, 'err': '', 'at': time.time()}

    def run():
        try:
            j['res'] = fn(j)
            if not j.get('msg') or j['msg'] == '…':
                j['msg'] = '✓'
        except Exception as e:
            s = str(e)
            j['err'] = {'CANCEL': 'لغو شد', 'NOFFMPEG': 'ffmpeg پیدا نشد (تنظیمات › مسیر ffmpeg)', 'NOSHOTS': 'تدوین شات ندارد'}.get(s, s[:600])
            X['log']('phase6 job failed', kind, s[:300])
        finally:
            j['running'] = False
            j.pop('_p', None)
            try:
                X['inval'](pid)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True, name='job-%s-%s' % (kind, pid)).start()
    return {'ok': True, 'job': pub_job(pid)}


def pub_job(pid):
    j = CUT.JOBS.get(pid)
    if not j:
        return None
    if j.get('kind') == 'live' and isinstance(j.get('res'), dict) and 'shots' in j['res'] and 'loops' in j['res']:
        result = j['res']
        failures = {shot['key']: shot.get('why') or 'لایه‌های شات آماده نشد.'
                    for shot in result.get('shots', []) if not shot.get('ok')}
        return {key: value for key, value in j.items() if not key.startswith('_') and key != 'res'} | {
            'build_ok': result['ok'], 'shot_failures': failures}
    return {k: v for k, v in j.items() if not k.startswith('_') and k != 'res'} | ({'res': j['res']} if isinstance(j.get('res'), dict) and len(json.dumps(j['res'], default=str)) < 4000 else {})


def _ref(pid, path):
    from urllib.parse import quote
    return '/api/cut/file?id=%s&f=%s' % (quote(pid), quote(path)) if path else ''


def page(pid):
    edl, p = CUT.load(pid)
    lu = CUT.lumo_info(p, edl)
    nd = CUT.ndir(p)
    last = {}
    for q in ('preview', 'final'):
        try:
            li = json.load(open(os.path.join(nd, 'last_%s.json' % q), encoding='utf-8'))
            if os.path.isfile(li.get('out', '')):
                li['url'] = _ref(pid, li['out'])
                li['stale'] = li.get('rev') != edl.get('rev')
                li['name'] = os.path.basename(li['out'])
                last[q] = li
        except Exception:
            pass
    c = CUT.ctx_of(pid)
    return {'ok': True, 'edl': edl, 'lumo': {k: lu[k] for k in ('frames', 'done', 'pres', 'stale', 'at') if k in lu},
            'cat': CUT.catalog(), 'job': pub_job(pid), 'versions': CUT.versions(pid)[:12], 'ffmpeg': bool(N.ffmpeg()),
            'ai': AI.has_ai(), 'ai_last': AI.LAST, 'last': last, 'mv_on': X['mv_on'](), 'ms': bool(X['lumo_ready']()),
            'beats': len(c['beats']), 'board': len(c['board']), 'script': bool(c['script']), 'fmt': c['fmt'],
            'hands': hand_cat(), 'hand_lay': hand_lay(edl), 'hand_w': int(edl['w']),
            'fonts': ['Arial Black', 'Impact', 'Montserrat', 'Bebas Neue', 'Anton', 'Segoe UI Black', 'DejaVu Sans'], 'font_default': N.default_font()}


def hand_cat():
    """1.3.5: the narrator-hand poses for the UI (with a picture URL)"""
    from urllib.parse import quote
    return {k: {'fa': v.get('fa', ''), 'en': v.get('en', ''), 'tone': v.get('tone', ''), 'kind': v.get('kind', ''), 'dur': v.get('dur', 1.8), 'edge': v.get('edge', 'right'),
                'url': '/api/cut/handimg?f=' + quote(v.get('file') or k + '.png')} for k, v in HAND.catalog().items()}


def hand_lay1(edl, pose, pos, fh=False, fv=False):
    """one layout for the preview (None when the pose is unknown)"""
    from urllib.parse import quote
    if pose not in HAND.catalog():
        return None
    L = HAND.layout(pose, int(edl['w']), int(edl['h']), pos, edl['lumo']['scale'], fh, fv)
    d = {a: L[a] for a in ('x1', 'y1', 'w', 'h', 'ox', 'oy', 'din', 'dout', 'act', 'motion', 'tout', 'short')}
    d['url'] = '/api/cut/handimg?f=' + quote(os.path.basename(L['file']))
    return d


def hand_lay(edl):
    """layouts of every pose for every Lumo position, at the edit's size (the preview scales them).
    1.3.6: keys are HAND.lay_key(pose, fh, fv); the mirrored ones the edit uses come too, others are fetched on demand
    (/api/cut/handlay)"""
    out = {}
    used = {HAND.lay_key(q.get('v'), *HAND.flags(q)): (q.get('v'),) + HAND.flags(q)
            for q in (edl.get('hand') or {}).get('cues') or [] if HAND.flags(q) != (False, False)}
    for pos in ('br', 'bl', 'tr', 'tl', 'bottom', 'center'):
        d = {}
        todo = [(k, k, False, False) for k in HAND.catalog()] + [(key,) + v for key, v in used.items()]
        for key, k, fh, fv in todo:
            try:
                L = hand_lay1(edl, k, pos, fh, fv)
            except Exception:
                continue
            if L:
                d[key] = L
        out[pos] = d
    return out


def allowed(pid, f):
    """only files that belong to this edit / project / its engines"""
    if not f or not os.path.isfile(f):
        return False
    af = os.path.abspath(f)
    try:
        pj, p = X['PJ']._load(pid)
    except Exception:
        return False
    roots = [p, X['memevault_dir']() or '', os.path.join(X['lumo_res']() or '', '__none__')]
    for r in roots:
        if r and af.startswith(os.path.abspath(r) + os.sep):
            return True
    try:
        edl, _ = CUT.load(pid, seed_if_missing=False)
    except Exception:
        edl = None
    if edl:
        used = {edl['voice'].get('path'), (edl.get('music') or {}).get('path')}
        for s in edl['shots']:
            used |= {s.get('src'), s.get('subject'), s.get('plate')}
        used |= {o.get('path') for o in edl['ov']} | {x.get('path') for x in edl['sfx']}
        if af in {os.path.abspath(u) for u in used if u}:
            return True
    # Flow images of the linked episode
    try:
        sid = (pj.get('links') or {}).get('mv_sid')
        X['PJ'].mv_data()
        return any(os.path.abspath(x['rel']) == af for x in X['PJ']._flow_files(sid, refs=True, extra=True))
    except Exception:
        return False


_wave = {}


def wave(pid, n=1600):
    edl, p = CUT.load(pid)
    v = edl['voice'].get('path')
    if not v or not os.path.isfile(v) or not N.ffmpeg():
        return {'peaks': [], 'dur': edl['dur']}
    key = (v, os.path.getmtime(v), n)
    if key in _wave:
        return _wave[key]
    r = subprocess.run([N.ffmpeg(), '-hide_banner', '-nostdin', '-i', v, '-ac', '1', '-ar', '4000', '-f', 's16le', '-'], stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, timeout=120, creationflags=0x08000000 if X['win'] else 0)
    raw = r.stdout
    cnt = len(raw) // 2
    if not cnt:
        return {'peaks': [], 'dur': edl['dur']}
    vals = struct.unpack('<%dh' % cnt, raw[:cnt * 2])
    step = max(1, cnt // n)
    peaks = [round(max(abs(x) for x in vals[i:i + step]) / 32768.0, 3) for i in range(0, cnt, step)]
    out = {'peaks': peaks, 'dur': cnt / 4000.0}
    _wave.clear()
    _wave[key] = out
    return out


# ================================================================ GET
def get(h, p, q):
    """-> True when handled"""
    pid = q.get('id') or X['active']()
    if p == '/api/cut':
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        try:
            return h.send(200, page(pid)) or True
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
    if p == '/api/cut/file':
        f = q.get('f', '')
        if not allowed(pid, f):
            return h.send(404, 'not found', 'text/plain') or True
        return h.file(f) or True
    if p == '/api/cut/handimg':                             # 1.3.5: narrator-hand pictures (catalogue + turned copies)
        f = os.path.basename(q.get('f', ''))
        for d in (HAND.DIR, HAND.CACHE):
            fp = os.path.join(d, f)
            if f.lower().endswith('.png') and os.path.isfile(fp):
                return h.file(fp, 'image/png') or True
        return h.send(404, 'not found', 'text/plain') or True
    if p == '/api/cut/handlay':                             # 1.3.6: one (mirrored) hand layout for the preview
        try:
            edl, _ = CUT.load(pid)
            pos = q.get('pos') if q.get('pos') in ('br', 'bl', 'tr', 'tl', 'bottom', 'center') else edl['lumo']['pos']
            key = q.get('key', '')
            pose, _, m = key.partition('|')
            L = hand_lay1(edl, pose, pos, 'h' in m, 'v' in m)
            return h.send(200, {'ok': bool(L), 'pos': pos, 'key': key, 'lay': L}) or True
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        except Exception as e:
            return h.send(200, {'ok': False, 'err': str(e)[:200]}) or True
    if p == '/api/cut/item':
        it = CUT.lib_item(q.get('item') or 0)
        if not it or not os.path.isfile(it.get('path') or ''):
            return h.send(404, 'not found', 'text/plain') or True
        return h.file(it['path']) or True
    if p == '/api/cut/thumb':
        try:
            raw = X['http_json']('http://127.0.0.1:%d/thumb?id=%d' % (X['mv_port'](), int(q.get('item') or 0)), 5)
            if isinstance(raw, bytes):
                return h.send(200, raw, 'image/jpeg', {'Cache-Control': 'max-age=3600'}) or True
        except Exception:
            pass
        return h.send(404, 'no thumb', 'text/plain') or True
    if p == '/api/cut/lib':
        items = CUT.lib_search(q.get('q', ''), q.get('kind', ''), int(q.get('limit') or 40)) if q.get('q') else []
        if not q.get('q'):
            try:
                import urllib.parse
                r = X['http_json']('http://127.0.0.1:%d/api/search?%s' % (X['mv_port'](), urllib.parse.urlencode({'kind': q.get('kind', ''), 'sort': 'used', 'limit': 40})), 6)
                items = [i for i in (r.get('items') or []) if i.get('license') != 'red']
            except Exception:
                items = []
        return h.send(200, {'ok': True, 'mv': X['mv_on'](), 'items': [CUT.lib_pub(i) for i in items]}) or True
    if p == '/api/cut/wave':
        return h.send(200, wave(pid)) or True
    if p == '/api/cut/lumo':
        pj, pp = X['PJ']._load(pid)
        f = os.path.join(CUT.lumo_dir(pp), 'png', 'mascot_%05d.png' % max(0, int(q.get('n') or 0)))
        return (h.file(f, 'image/png') if os.path.isfile(f) else h.send(404, 'no frame', 'text/plain')) or True
    if p == '/api/cut/job':
        return h.send(200, {'ok': True, 'job': pub_job(pid)}) or True
    if p == '/api/live/frame':                          # 1.5: one frame of a puppet shot (instant preview)
        try:
            b = LIVE.frame_png(pid, q.get('key', ''), float(q.get('t') or 0), int(q.get('w') or 360), q.get('mouth') or '', q.get('light') != '0')
        except Exception as e:
            X['log']('live frame', repr(e))
            b = None
        if not b:
            return h.send(404, 'no frame', 'text/plain') or True
        return h.send(200, b, 'image/jpeg') or True
    if p == '/api/live':                                # 1.1: layers / rig / live backgrounds
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        try:
            st = LIVE.state(pid)
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        for it in st['shots']:
            it['plane_urls'] = {role: _ref(pid, path) for role, path in it.pop('planes', {}).items() if os.path.isfile(path)}
            for k in ('src', 'green_edit', 'green_gen', 'subject', 'plate', 'full_prev', 'face_prev'):
                it[k + '_url'] = (_ref(pid, it[k]) + '&t=%d' % int(os.path.getmtime(it[k]))) if it.get(k) and os.path.isfile(it[k]) else ''
            z = it.get('zones')                         # 1.5.10: the zones editor + the living background
            if z:
                z['src_url'] = _ref(pid, z['src']) if z.get('src') and os.path.isfile(z['src']) else ''
                z['file_url'] = (_ref(pid, z['file']) + '&t=%d' % int(os.path.getmtime(z['file']))) if z.get('file') else ''
            it['living_url'] = (_ref(pid, it['living']) + '&t=%d' % int(os.path.getmtime(it['living']))) if it.get('living') else ''
            for pu in (it.get('puppets') or {'': it.get('puppet')}).values():
                if not pu:
                    continue
                pu['img_url'] = _ref(pid, pu['img']) if pu.get('img') else ''
                pu['clip_url'] = (_ref(pid, pu['clip']) + '&t=%d' % int(os.path.getmtime(pu['clip']))) if pu.get('clip') else ''
        st['kit_sheet_url'] = _ref(pid, st['kit_sheet']) if st.get('kit_sheet') else ''
        st['character_sheet_url'] = _ref(pid, st['character_sheet']) if st.get('character_sheet') else ''
        for pose in st.get('sheet_poses') or []:
            pose['atlas_url'] = _ref(pid, pose['atlas']) if os.path.isfile(pose.get('atlas', '')) else ''
        for e in st['envs']:
            e['loop_url'] = _ref(pid, e['loop']) if e.get('loop') else ''
            e['sheet_url'] = _ref(pid, e['sheet']) if e.get('sheet') else ''
        st['job'] = pub_job(pid)
        return h.send(200, st) or True
    if p == '/api/activity':
        return h.send(200, {'ok': True, 'items': activity(), 'queue': list(AUTO.QUEUE['items'])}) or True
    if p == '/api/predict/oauth/cb':
        ok, err = PRED.oauth_cb(q)
        html = ('<!doctype html><meta charset=utf-8><body dir=rtl style="font:16px sans-serif;background:#0f1512;color:#e9e2d4;display:grid;place-items:center;'
                'height:100vh;margin:0"><div style="text-align:center"><div style="font-size:40px">%s</div><p>%s</p><p style="opacity:.7">این پنجره را ببند و به Trilomo برگرد.</p></div>'
                % ('✅' if ok else '⚠️', 'اتصال به YouTube Analytics انجام شد.' if ok else 'اتصال انجام نشد: ' + str(err).replace('<', '')))
        return h.send(200, html, 'text/html; charset=utf-8') or True
    if p.startswith('/api/predict'):
        r = PRED.get(p, q)
        return (h.send(200, r) if r is not None else h.send(404, 'not found', 'text/plain')) or True
    if p.startswith('/api/iterate'):
        r = ITER.get(p, q)
        return (h.send(200, r) if r is not None else h.send(404, 'not found', 'text/plain')) or True
    if p.startswith('/api/qa'):
        try:
            r = QA.get(p, q)
        except FileNotFoundError:
            r = {'ok': False, 'err': 'noproject'}
        if isinstance(r, tuple) and r[0] == 'file':
            return h.file(r[1]) or True
        if r is None:
            return h.send(404, 'not found', 'text/plain') or True
        return h.send(200, r) or True
    if p == '/api/board':
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        try:
            return h.send(200, BOARD.state(pid)) or True
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
    if p == '/api/auto/cats':
        try:
            cats = X['http_json']('http://127.0.0.1:%d/api/write/cats' % X['mv_port'](), 4)
            fmts = X['http_json']('http://127.0.0.1:%d/api/write/formats' % X['mv_port'](), 4)
        except Exception:
            cats, fmts = [], {}
        return h.send(200, {'ok': True, 'cats': cats if isinstance(cats, list) else [], 'formats': fmts if isinstance(fmts, (dict, list)) else {}}) or True
    if p == '/api/auto':
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        try:
            return h.send(200, {'ok': True, 'id': pid, **AUTO.state(pid)}) or True
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
    if p == '/api/music':                               # 1.2: background music (Audio Library)
        try:
            st = MUSIC.state(pid)
        except FileNotFoundError:
            st = MUSIC.state('')
        st['job'] = pub_job(pid) if pid else None
        st['ljob'] = pub_job('_music')
        st['bot'] = MBOT.state()
        st['col'] = {k: MCOL.JOB[k] for k in ('running', 'msg', 'pct', 'col')}
        st['pid'] = pid or ''
        return h.send(200, st) or True
    if p == '/api/music/file':
        f = MUSIC.track_path(q.get('item') or '')
        return (h.file(f) if f else h.send(404, 'not found', 'text/plain')) or True
    if p == '/api/music/audition':
        try:
            f = os.path.join(X['PJ']._load(pid)[1], '09_audio', 'music', 'audition.mp3')
        except Exception:
            f = ''
        return (h.file(f, 'audio/mpeg') if f and os.path.isfile(f) else h.send(404, 'not found', 'text/plain')) or True
    if p == '/api/policy':
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        try:
            return h.send(200, {'ok': True, 'pid': pid, 'r': POLICY.last(pid), 'job': pub_job(pid)}) or True
        except FileNotFoundError:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
    if p == '/api/qc':
        if not pid:
            return h.send(200, {'ok': False, 'err': 'noproject'}) or True
        return h.send(200, {'ok': True, 'qc': QC.last(pid), 'job': pub_job(pid), 'pack': _pack_txt(pid)}) or True
    return False


def _pack_txt(pid):
    try:
        pj, p = X['PJ']._load(pid)
        fp = os.path.join(p, '10_export', '%s_upload.txt' % pid.split('_', 1)[0])
        return open(fp, encoding='utf-8').read() if os.path.isfile(fp) else ''
    except Exception:
        return ''


# ================================================================ POST
def post(p, b):
    """-> response dict, or None when not ours"""
    if p == '/api/cut/do':
        return cut_do(b)
    if p == '/api/board/do':
        return BOARD.do(b)
    if p == '/api/live/do':
        pid = b.get('id') or X['active']()
        a = b.get('act')
        if a == 'opts':
            return LIVE.save_opts(b.get('opts') or {})
        if not pid:
            return {'ok': False, 'err': 'noproject'}
        if a == 'build':
            keys = [str(k) for k in b.get('keys') or []] or None
            return _job(pid, 'live', lambda j: LIVE.build(pid, keys, bool(b.get('force')), j))
        if a == 'sheet_approve':
            return _job(pid, 'sheet_rig', lambda job: LIVE.approve_sheet(pid, b.get('poses')))
        if a == 'sheet_joints':
            return _job(pid, 'live', lambda job: LIVE.calibrate_sheet(pid, b, job))
        if a == 'sheet_pick':
            return LIVE.choose_sheet_pose(pid, str(b.get('key') or ''), str(b.get('pose') or ''), str(b.get('actor') or ''))
        if a == 'sheet_face':
            return LIVE.save_face(pid, b)
        if a == 'scene_prepare':
            return _job(pid, 'live', lambda job: LIVE.prepare_scene(pid, str(b.get('key') or ''), bool(b.get('gemini')), job))
        if a == 'scene_planes':
            return _job(pid, 'live', lambda job: LIVE.import_plane_masks(pid, str(b.get('key') or ''), b.get('layers'), job))
        if a in ('joints', 'joints_reset', 'joints_ai', 'face_mode', 'rebuild', 'edit', 'undo', 'redo', 'anim_reset', 'clip', 'export',
                 'zones_ai', 'zones_save', 'zones_clear'):
            try:
                r = LIVE.act(pid, b)                    # 1.5: joints editor / prompt edits / preview / AE + PSD
            except Exception as e:
                X['log']('live act', a, repr(e))
                return {'ok': False, 'err': 'fail', 'msg': str(e)[:200]}
            pu = r.get('puppet') if isinstance(r, dict) else None
            if pu:
                pu['img_url'] = _ref(pid, pu['img']) if pu.get('img') else ''
                pu['clip_url'] = (_ref(pid, pu['clip']) + '&t=%d' % int(os.path.getmtime(pu['clip']))) if pu.get('clip') else ''
            if isinstance(r, dict) and r.get('clip'):
                r['clip_url'] = _ref(pid, r['clip']) + '&t=%d' % int(time.time())
            return r
        if a == 'shot':                                 # live on/off + lip sync for one shot of the edit
            edl, _ = CUT.load(pid)
            for s in edl['shots']:
                if s.get('key') == b.get('key'):
                    for k in ('live', 'talk'):
                        if k in b:
                            s[k] = None if b[k] is None else bool(b[k])
            CUT.save(pid, edl, '🎭 زنده / لب‌خوانی شات')
            return {'ok': True}
        return {'ok': False, 'err': 'noaction'}
    if p == '/api/music/do':
        return music_do(b)
    if p == '/api/policy/do':
        pid = b.get('id') or X['active']()
        if not pid:
            return {'ok': False, 'err': 'noproject'}
        return _job(pid, 'policy', lambda j: POLICY.run(pid, bool(b.get('ai')) and AI.has_ai()))
    if p.startswith('/api/qa'):
        return QA.post(p, b)
    if p.startswith('/api/predict'):
        return PRED.post(p, b)
    if p.startswith('/api/iterate'):
        return ITER.post(p, b)
    if p == '/api/auto/do' and b.get('act') == 'new':
        return AUTO.new_videos(b.get('n') or 1, b.get('topic') or '', b.get('fmt') or 'short', b.get('cat') or '', b.get('sformat') or '',
                               bool(b.get('jury')), b.get('topics'))
    if p == '/api/auto/do':
        pid = b.get('id') or X['active']()
        if not pid:
            return {'ok': False, 'err': 'noproject'}
        a = b.get('act')
        if a == 'mode':
            m = b.get('mode')
            if m not in ('auto', 'step', 'full'):
                return {'ok': False, 'err': 'badmode'}
            X['PJ'].update(pid, {'mode': m})
            X['inval'](pid)
            return {'ok': True}
        if a == 'start':
            return AUTO.start(pid, b.get('from'))
        if a == 'stop':
            return AUTO.stop(pid)
        if a == 'approve':
            return AUTO.approve(pid)
        if a == 'skip':
            AUTO.skip(pid, b.get('k'))
            return AUTO.start(pid) if b.get('go') else {'ok': True}
        if a == 'opts':
            AUTO.set_opts(pid, b.get('opts') or {})
            return {'ok': True}
        return {'ok': False, 'err': 'noaction'}
    return None


def music_do(b):
    """1.2: scan | plan | apply | replace | lock | remove | audition | meta | forget | opts | bench | bot | bot_cont | bot_stop"""
    a = b.get('act')
    pid = b.get('id') or X['active']()
    if a == 'opts':
        return MUSIC.save_opts(b.get('opts') or {})
    if a == 'scan':
        return _job('_music', 'mscan', lambda j: MUSIC.scan(j, bool(b.get('force'))))
    if a == 'lib':
        return {'ok': True, 'lib': MUSIC.lib_public()}
    if a == 'meta':
        return MUSIC.set_meta(str(b.get('tid') or ''), b.get('upd') or {})
    if a == 'forget':
        return MUSIC.forget(str(b.get('tid') or ''), bool(b.get('del')))
    if a == 'bench':
        qs = [str(x).strip() for x in b.get('queries') or [] if str(x).strip()][:8]
        if not qs:
            return {'ok': False, 'err': 'noqueries'}
        return _job('_music', 'bench', lambda j: MUSIC.run_benchmark(qs, int(b.get('per') or 20), j))
    if a == 'bot':
        return MBOT.start(b.get('kind') or 'shop', b.get('wants') or [], int(b.get('pages') or 12), b.get('max'))
    if a == 'cols':                                     # 1.5.6: the two ready-made collections
        return MCOL.status()
    if a == 'col_get':
        return MCOL.start(str(b.get('col') or ''), [str(x) for x in b.get('ids') or []], b.get('n'))
    if a == 'col_stop':
        return MCOL.stop()
    if a == 'bot_cont':
        return MBOT.cont()
    if a == 'bot_stop':
        return MBOT.stop()
    if not pid:
        return {'ok': False, 'err': 'noproject'}
    if a == 'plan':
        def fn(j):
            MUSIC.scan(j)
            pl = MUSIC.plan(pid, b.get('ai'), j)
            if b.get('apply') and any(s.get('item') for s in pl['segs']):
                MUSIC.apply(pid, pl)
            j['msg'] = '✓ %d بخش موسیقی پیشنهاد شد' % len(pl['segs'])
            return {'segs': len(pl['segs'])}
        return _job(pid, 'music', fn)
    if a == 'apply':
        pl = MUSIC.load_plan(pid)
        if not pl:
            return {'ok': False, 'err': 'noplan'}
        return MUSIC.apply(pid, pl)
    if a == 'replace':
        return MUSIC.replace(pid, int(b.get('k') or 0), str(b.get('item') or ''))
    if a == 'lock':
        pl = MUSIC.load_plan(pid)
        k = int(b.get('k') or 0)
        if not pl or not 0 <= k < len(pl['segs']):
            return {'ok': False, 'err': 'noplan'}
        pl['segs'][k]['lock'] = bool(b.get('on'))
        json.dump(pl, open(os.path.join(X['PJ']._load(pid)[1], '09_audio', 'music', 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return {'ok': True}
    if a == 'remove':
        edl, _ = CUT.load(pid)
        edl['music'].update({'path': '', 'segs': [], 'item': None, 'name': '', 'plan_at': None, 'by': 'user'})
        CUT.save(pid, edl, note='🔇 بدون موسیقی')
        return {'ok': True}
    if a == 'audition':
        return _job(pid, 'audition', lambda j: MUSIC.audition(pid, j))
    return {'ok': False, 'err': 'noaction'}


def cut_do(b):
    pid = b.get('id') or X['active']()
    if not pid:
        return {'ok': False, 'err': 'noproject'}
    a = b.get('act')
    try:
        if a == 'save':
            edl = b.get('edl')
            if not isinstance(edl, dict) or not isinstance(edl.get('shots'), list):
                return {'ok': False, 'err': 'bad'}
            cur, _ = CUT.load(pid)
            rv = b.get('rev', edl.get('rev'))
            if rv is not None and cur.get('rev') != rv and not b.get('force'):
                return {'ok': False, 'err': 'conflict', 'edl': cur}
            edl['dir'] = edl.get('dir') or cur.get('dir')
            edl = CUT.save(pid, edl, note='auto' if b.get('quiet') else '')
            return {'ok': True, 'rev': edl['rev'], 'edl': edl if b.get('back') else None}
        if a == 'seed':
            CUT.save(pid, CUT.reseed(pid), note='seed')
            return page(pid)
        if a == 'direct':
            if b.get('ai', True) and AI.has_ai():
                return _job(pid, 'direct', lambda j: (j.update(msg='کارگردان Gemini دارد کل ویدیو را کارگردانی می‌کند…'),
                                                        _direct_ai(pid, j))[1])
            edl, _ = CUT.load(pid)
            CUT.save(pid, CUT.offline_direct(edl, CUT.ctx_of(pid), b.get('opts') or {}), note='direct')
            return page(pid)
        if a == 'rhythm':
            edl, _ = CUT.load(pid)
            CUT._split_long(edl, float(b.get('max') or 3.5))
            CUT.save(pid, edl, note='rhythm')
            return page(pid)
        if a == 'command':
            edl, _ = CUT.load(pid)
            e2, said, by_ai = CUT.ai_command(pid, edl, b.get('text') or '', float(b.get('now') or 0))
            if not said:
                ae = AI.LAST.get('err') if AI.has_ai() and time.time() - (AI.LAST.get('at') or 0) < 30 else ''
                return {'ok': False, 'err': 'notunderstood', 'ai_err': AI.err_fa(RuntimeError(ae)) if ae else '',
                        'help': ['شات ۳ زوم اوت', 'شات ۲ کوتاه‌تر', 'حذف شات ۴', 'میم شوکه روی ۱۲', 'صدای بوم روی ۸', 'لومو بیاید ثانیه ۹',
                                 'لومو شوکه', 'کپشن بالا', 'کپشن بزرگ‌تر', 'ریتم تندتر', 'همه شات‌ها رنگ گرم', 'موسیقی آرام‌تر']}
            CUT.save(pid, e2, note='command')
            r = page(pid)
            r['said'] = [s for s in said if s]
            r['by_ai'] = by_ai
            return r
        if a == 'add':                                   # library item at time t (meme / sound) or the music bed
            edl, _ = CUT.load(pid)
            if b.get('kind') == 'music':
                it = CUT.lib_item(b.get('item'))
                if not it or not os.path.isfile(it.get('path') or ''):
                    return {'ok': False, 'err': 'noitem'}
                edl['music'].update({'path': it['path'], 'item': it.get('id'), 'name': it.get('name') or ''})
                CUT.save(pid, edl, note='music')
                return page(pid)
            x = CUT.add_lib(edl, b.get('kind') or 'ov', b.get('item'), float(b.get('t') or 0), b.get('d'))
            if not x:
                return {'ok': False, 'err': 'noitem'}
            CUT.save(pid, edl)
            r = page(pid)
            r['added'] = x.get('id')
            return r
        if a == 'src':                                   # new picture for a shot: library item or a file of the project
            edl, _ = CUT.load(pid)
            k, s = CUT.find(edl, b.get('shot'))
            if k != 'shots':
                return {'ok': False, 'err': 'noshot'}
            path = ''
            if b.get('item'):
                it = CUT.lib_item(b['item'])
                path = (it or {}).get('path') or ''
            elif b.get('f') and allowed(pid, b['f']):
                path = b['f']
            if not path:
                return {'ok': False, 'err': 'nofile'}
            s['src'] = path
            s['subject'] = s['plate'] = ''
            if s['move'] == 'parallax':
                s['move'] = 'in'
            CUT.save(pid, edl)
            return page(pid)
        if a == 'images':                                # pictures the user can pick for a shot
            return {'ok': True, 'items': _project_images(pid)}
        if a == 'render':
            q = b['q'] if b.get('q') in ('final', 'animation') else 'preview'
            def render_with_options(job):
                job['scene_light_preview'] = bool(b.get('scene_light_preview', True))
                return N.render(pid, q, job)
            return _job(pid, 'render_' + q, render_with_options)
        if a == 'lumo':
            r = CUT.lumo_render(pid, b.get('opts') or {})
            if not r.get('ok'):
                return {'ok': False, 'err': r.get('err')}
            return {'ok': True, 'job': pub_job(pid)}
        if a == 'lumo_tl':
            edl, _ = CUT.load(pid)
            return {'ok': True, 'text': CUT.lumo_timeline(edl)}
        if a == 'hand_clips':                      # 1.3.5: ready narrator-hand clips (alpha) for Premiere / any editor
            edl, pp = CUT.load(pid)
            ff = N.ffmpeg()
            if not ff:
                return {'ok': False, 'err': 'NOFFMPEG'}
            out = os.path.join(pp, '08_premiere', 'hand')
            try:
                lib = HAND.library_clips(os.path.join(out, 'all_poses'), int(edl['w']), int(edl['h']), int(edl.get('fps') or 30), ff,
                                         edl['lumo']['pos'])
                cl = HAND.project_clips((edl.get('hand') or {}).get('cues') or [], out, int(edl['w']), int(edl['h']),
                                        int(edl.get('fps') or 30), ff, edl['lumo']['pos'], edl['lumo']['scale'])
            except Exception as e:
                return {'ok': False, 'err': str(e)[:200]}
            return {'ok': True, 'n': len(lib) + len(cl), 'dir': out, 'cues': cl}
        if a == 'cancel':
            j = CUT.JOBS.get(pid) or {}
            j['cancel'] = True
            CUT.cancel(pid)
            return {'ok': True}
        if a == 'restore':
            CUT.restore(pid, b.get('f') or '')
            return page(pid)
        if a == 'qc':
            return _job(pid, 'qc', lambda j: (j.update(msg='اندازه‌گیری فایل و چک‌لیست…'), QC.run(pid, bool(b.get('ai'))))[1])
        if a == 'pack':
            return _job(pid, 'pack', lambda j: (j.update(msg='نوشتن متن انتشار…'), QC.pack(pid, b.get('ai', True) is not False))[1])
        if a == 'frame':
            return {'ok': False, 'err': 'use GET'}
        return {'ok': False, 'err': 'noaction'}
    except FileNotFoundError:
        return {'ok': False, 'err': 'noproject'}
    except (ValueError, KeyError) as e:
        return {'ok': False, 'err': 'bad', 'msg': str(e)[:200]}


def _direct_ai(pid, j):
    edl, ok = CUT.ai_direct(pid)
    j['msg'] = 'کارگردانی Gemini انجام شد ✓' if ok else 'Gemini جواب نداد؛ کارگردانی آفلاین انجام شد'
    return {'ai': ok, 'notes': (edl.get('dir') or {}).get('notes_fa')}


def _project_images(pid):
    PS = X['PS']
    out = []
    try:
        pj, p, epd, srcs = PS._sources(pid)
        for k, v in sorted(srcs.items()):
            out.append({'key': k, 'name': v['name'], 'f': v['path'], 'url': _ref(pid, v['path'])})
        for f in sorted(glob.glob(os.path.join(p, '05_photoshop', '*.png')) + glob.glob(os.path.join(p, '_inbox', '*.*')))[:80]:
            if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.mp4', '.mov')):
                out.append({'key': os.path.basename(f), 'name': os.path.basename(f), 'f': f, 'url': _ref(pid, f)})
    except Exception as e:
        X['log']('images list failed', repr(e))
    return out[:200]
