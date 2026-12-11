"""Trilomo Studio - phase 6: ⚡ autopilot with stations (checkpoints)

idea/script -> voice -> pictures -> timing (Whisper) -> directing -> Lumo -> preview -> final -> QC -> publish pack
Every station: is it already done? (then it is skipped) -> otherwise do it with the existing engine
(content core: VoiceStudio render / Flow robot / rough-cut analysis; Lumo engine: Lumo; Trilomo: Director + native render + QC).
Stations that need you (writing the script, logging in to Flow, recording your voice) wait with a clear message.
The project's checkpoints ("⏸ ایستگاه‌ها") pause the run after that station until you press «ادامه»; in step mode it pauses after every one.

v0.9 - mode 'full' (تمام‌خودکار): no checkpoints; MemeVault writes the script (topic optional, fact-checked) and the storyboard;
engines are switched on by themselves; a station that waits for an outside program (VoiceStudio closed, Flow login, robot busy)
waits and retries instead of stopping; a red QC gets one automatic repair (direct again + render) and then the run finishes with
a clear warning instead of stopping. Nothing is uploaded. A queue makes several videos one after the other.
"""
import os, sys
import shutil, re, json, time, threading, glob
import updater as UP

X = {}
ST = [  # key, title, project stage used for its checkpoint
    ('script', 'اسکریپت', 'script'), ('voice', 'صدا', 'voice'), ('board', 'تصویرهای استوری‌بورد', 'board'),
    ('live', 'لایه‌ها، ریگ و پس‌زمینه‌ی زنده', ''),
    ('analyze', 'زمان‌بندی کلمه‌ها (Whisper)', ''), ('direct', 'طرح زمان و حرکت شات‌ها', ''), ('music', 'موسیقی زمینه (Audio Library)', ''),
    ('lumo', 'رندر لومو', 'mascot'), ('animation', 'رندر شات‌های انیمیشن برای تدوین', 'motion'),
    ('edit', 'تدوین: تحویل شات‌های آماده', 'edit'), ('preview', 'پیش‌نمایش تدوین', ''),
    ('final', 'رندر نهایی', 'export'), ('qc', 'کنترل کیفیت', 'qc'), ('policy', 'بررسی سیاست یوتیوب', ''),
    ('pack', 'بسته‌ی انتشار', ''),
]
KEYS = [k for k, _, _ in ST]
RUN = {}            # pid -> {'stop': bool, 'thread'}
LOCK = threading.Lock()


def init(**kw):
    X.update(kw)


def log(*a):
    X['log']('auto', *a)


def _p(pid):
    pj, p = X['PJ']._load(pid)
    return pj, p, os.path.join(p, '08_premiere', 'native', 'auto.json')


def state(pid):
    pj, p, fp = _p(pid)
    try:
        s = json.load(open(fp, encoding='utf-8'))
    except Exception:
        s = {}
    s.setdefault('st', {})
    for k in KEYS:
        s['st'].setdefault(k, {'s': 'todo', 'msg': '', 't': 0})
    s['running'] = bool(RUN.get(pid, {}).get('thread') and RUN[pid]['thread'].is_alive())
    s['stations'] = [{'k': k, 't': t, 'cp': cp} for k, t, cp in ST]
    s['checkpoints'] = pj.get('checkpoints') or []
    s['mode'] = pj.get('mode') or 'auto'
    s['opts'] = {'live': True, 'music': True, **(pj.get('auto_opts') or {'ai': True, 'lumo': True, 'cutout': False, 'jury': False, 'images': True, 'voice': True, 'iterate': True})}
    s['title'] = pj.get('title') or pid
    s['topic'] = pj.get('topic') or ''
    s['queue'] = [q for q in QUEUE['items'] if q != pid]
    return s


def _save(pid, s):
    pj, p, fp = _p(pid)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    keep = {k: v for k, v in s.items() if k in ('st', 'cur', 'at', 'log', 'wait', 'done_at', 'warn', 'started', 'qa_warn')}
    tmp = fp + '.tmp'
    json.dump(keep, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)


def set_opts(pid, o):
    PJ = X['PJ']
    with PJ.LOCK:
        pj, p = PJ._load(pid)
        cur = pj.get('auto_opts') or {}
        cur.update({k: bool(v) for k, v in (o or {}).items() if k in ('ai', 'lumo', 'cutout', 'jury', 'images', 'voice', 'iterate', 'live')})
        pj['auto_opts'] = cur
        PJ._save(pj, p)
    return True


# ---------------------------------------------------------------- MemeVault helpers
def mv(path, data=None, timeout=8):
    return X['http_json']('http://127.0.0.1:%d%s' % (X['mv_port'](), path), timeout, data)


def _on_camera():
    """1.7: Lumo is the narrator who stands in front of the camera. When this is on there is no separate overlay
    render, no mascot station and no shot that gets skipped because Lumo speaks it."""
    try:
        cfg = X.get('cfg')
        cfg = cfg() if callable(cfg) else (cfg or {})
        return bool((cfg or {}).get('narrator_on_camera', True))
    except Exception:
        return True


def _lumo_shot(x):
    """1.0.3: a shot that only carries Lumo's line never goes to an image engine (he is an overlay added in the edit;
    the storyboard merges such lines into the narrator shot - this is the defensive twin of core/lumoguard.skip_shot)"""
    if _on_camera():        # 1.7: Lumo IS the narrator now - his shots are ordinary shots and must be drawn
        return False
    return (str(x.get('speaker') or '').lower() == 'lumo' or bool(x.get('lumo_slot'))
            or bool(re.match(r"^[\s*_>#\-\"']*\(?\s*lumo\b\s*(?:\([^)\n]{0,30}\)|\[[^\]\n]{0,30}\]|,\s*[a-z ]{0,20})?\s*\)?\s*[*_]*\s*:", str(x.get('line') or ''), re.I)))


def flow_prompts(res, puppet_enabled=None, extra_poses=None):
    """the same prompts MemeVault's robot box sends (character sheet + environment sheets as refs, then the shots)"""
    from core import cast_direction
    from core.shorts_direction import bind_assets, uses_sheet_rig
    if puppet_enabled:
        puppet_enabled = bool(str(res.get('character_sheet_prompt') or '').strip())   # no sheet -> the shot keeps its own green variant
    out = []
    cast = cast_direction.roster(res)
    cs = bool(res.get('character_sheet_prompt'))
    envs = []
    for k, e in enumerate([e for e in res.get('environments') or [] if isinstance(e, dict) and e.get('sheet_prompt')]):
        raw = str(e.get('id') or '')
        envs.append({**e, 'label': raw if re.match(r'^E\d{1,2}$', raw) else 'E%d' % (k + 1), 'raw': raw})
    if cs:
        out.append({'n': 0, 'label': '00', 'kind': 'ref', 'name': 'character', 'prompt': res['character_sheet_prompt']})
    for e in envs:
        out.append({'n': 0, 'label': e['label'], 'kind': 'ref', 'name': e.get('name') or e['label'], 'prompt': e['sheet_prompt']})
    for x in res.get('shots') or []:
        if not isinstance(x, dict) or not x.get('image_prompt') or _lumo_shot(x):
            continue
        refs = []
        if cs and x.get('uses_character') is not False:
            refs.append('00')
        ev = re.split(r'[\s(]', str(x.get('env') or '').strip())[0]
        m = next((e for e in envs if e['raw'] == ev or e['label'] == ev), None)
        if m:
            refs.append(m['label'])
        item = {'n': x.get('n'), 'label': str(x.get('n')).zfill(2), 'prompt': x['image_prompt'], 'refs': refs}
        if x.get('uses_character') is False and x.get('bg_image_prompt'):
            item.update(prompt=x['bg_image_prompt'], role='plate')
        item = bind_assets(item, x)
        if extra_poses is False:
            item['poses'] = []
            item['skip_poses'] = True
        if puppet_enabled is not None and uses_sheet_rig(x.get('uses_character') is not False,
                                                       cast_direction.actors(x, cast) if cast else [], puppet_enabled):
            item['sheet_rig'] = True
        out.append(item)
    return out


# ---------------------------------------------------------------- station checks + actions
def _emsg(e):
    """a station error for people: a broken road to Google says what to do (VPN / Proxy) instead of an SSL text"""
    a = sys.modules.get('ai')
    try:
        if a is not None and a.NET_RX.search(str(e)):
            return a.err_fa(e)
    except Exception:
        pass
    return str(e)


class Need(Exception):
    """station waits for the user (message, page to open). retry=True: in full-auto mode it is waited for (an outside program).
    long=True: may take until tomorrow (Flow credits / judge quota of the QA pipeline) -> waited for up to 30 h, checked every 5 min"""
    def __init__(self, msg, go='', retry=False, long=False):
        Exception.__init__(self, msg); self.msg = msg; self.go = go; self.retry = retry; self.long = long


GATED = {'script': 'script', 'board': 'board', 'analyze': 'analyze', 'lumo': 'lumo', 'qc': 'qc'}


def run_gate(pid, k, s, say, note):
    """0.10 QA gate after a station: it repairs what it can itself; what is left is a visible warning (full-auto) or a stop
    with the reason (other modes). Never silent."""
    QA = X.get('QA')
    if not QA or k not in GATED:
        return
    try:
        g = QA.gate(pid, GATED[k], s, say) or {}
    except InterruptedError:
        raise
    except Exception as e:
        log('qa gate failed', k, repr(e))
        g = {'s': 'warn', 'msg': 'QA %s اجرا نشد: %s' % (k, str(e)[:160])}
    if g.get('msg'):
        note('🔎 ' + g['msg'])
    if g.get('s') == 'pending' and g.get('retry'):
        raise Need(g.get('msg') or 'QA منتظر است', 'board', retry=True, long=True)
    if g.get('rerender') and k == 'qc' and not s.get('qa_rerender'):
        s['qa_rerender'] = True
        say('QA خروجی کپشن را درست کرد؛ رندر نهایی دوباره…')
        do(pid, 'final', s, say)
        X['QC'].run(pid, False)
        g = QA.gate(pid, 'qc', s, say) or g
    if g.get('s') in ('warn', 'bad'):
        ws = s.setdefault('qa_warn', [])
        ws.append(g.get('msg') or k)
        del ws[:-8]
        if g.get('s') == 'bad' and not full(pid):
            raise Need((g.get('msg') or 'QA') + ' · گزارش کامل در «کنترل کیفیت › QA». درستش کن و «ادامه»، یا «رد کن».', 'qc')


def full(pid):
    try:
        return (X['PJ']._load(pid)[0].get('mode') or 'auto') == 'full'
    except Exception:
        return False


def ensure(key, say=None, limit=120):
    """switch an engine on (MemeVault / VoiceStudio) and wait for it; False when it cannot be started"""
    on = {'memevault': X['mv_on'], 'voicestudio': lambda: _vs_on()}.get(key)
    if on and on():
        return True
    try:
        r = X['eng_start'](key)
    except Exception as e:
        r = {'ok': False, 'err': str(e)}
    if not r.get('ok'):
        return False
    t0 = time.time()
    while time.time() - t0 < limit:
        if on and on():
            return True
        if say:
            say('روشن کردن %s… (%d ثانیه)' % ({'memevault': 'هسته‌ی محتوا', 'voicestudio': 'VoiceStudio'}.get(key, key), time.time() - t0))
        time.sleep(3)
    return bool(on and on())


def _vs_on():
    try:
        v = mv('/api/vs/status', None, 5) or {}
        return bool(v.get('ok') or v.get('online') or v.get('up'))
    except Exception:
        return False


class Skip(Exception):
    pass


def _wait(pid, cond, every=2.0, limit=4 * 3600, on=None):
    t0 = time.time()
    while not RUN[pid]['stop']:
        r = cond()
        if r:
            return r
        if on:
            on()
        if time.time() - t0 > limit:
            raise RuntimeError('زمان انتظار تمام شد')
        time.sleep(every)
    raise InterruptedError()


def _ctx(pid):
    return X['CUT'].ctx_of(pid)


def is_done(pid, k, s=None):
    PJ, CUT, AD = X['PJ'], X['CUT'], X['AD']
    pj, p = PJ._load(pid)
    c = _ctx(pid)
    sid = c['sid']
    if k == 'script':
        return bool((c['script'] or '').strip())
    if k == 'voice':
        tl, _ = AD.timeline(pid)
        return bool(tl.get('voice'))
    if k == 'board':
        if (c['res'] or {}).get('production') and X.get('BOARD'):
            story = X['BOARD'].state(pid)
            return X['BOARD'].images_ready(story)
        st = PJ.mv_ep_state(sid) if sid is not None else None
        if st and st.get('shots') and max(st.get('have_img') or 0, st.get('own_img') or 0) >= st['shots']:
            return True                                   # Flow images or own images (Photoshop / Atelier / dropped files)
        tl, _ = AD.timeline(pid)
        return bool(tl['shots']) and not any(x.get('missing') for x in tl['shots'])
    if k == 'live':                                     # 1.1: layers / rig / live backgrounds
        if not (s or state(pid))['opts'].get('live', True) or not X.get('LIVE'):
            return True
        return X['LIVE'].done(pid)
    if k == 'analyze':
        epd = c['epd']
        if not epd:
            return False
        rc = os.path.join(epd, 'shot_timing.json')
        v = [os.path.join(epd, f) for f in os.listdir(epd) if f.startswith('voice_src.')]
        if not v and os.path.isfile(rc) and os.path.isfile(os.path.join(epd, 'words.srt')) and os.path.isfile(os.path.join(epd, 'voice_final.wav')):
            return True                                   # analysed already (voice + word timing), nothing newer to analyse
        return os.path.isfile(rc) and os.path.isfile(os.path.join(epd, 'words.srt')) and all(os.path.getmtime(rc) >= os.path.getmtime(x) for x in v)
    if k == 'direct':
        edl, _ = CUT.load(pid, seed_if_missing=False)
        return bool(edl and (edl.get('dir') or {}).get('by') in ('ai', 'offline', 'user') and edl.get('cap', {}).get('words'))
    if k == 'music':                                    # 1.2: Audio Library tracks timed to the story
        MU = X.get('MUSIC')
        if not MU or not (s or state(pid))['opts'].get('music', True) or not MU.C('music_on'):
            return True
        return MU.is_current(pid)
    if k == 'policy':
        PO = X.get('POLICY')
        if not PO:
            return True
        r = PO.last(pid)
        edl, _ = CUT.load(pid, seed_if_missing=False)
        return bool(r and edl and r.get('rev') == edl.get('rev'))
    if k == 'lumo':
        if _on_camera():          # 1.7: nothing to composite - Lumo is drawn inside the shots
            return True
        edl, _ = CUT.load(pid, seed_if_missing=False)
        if edl and not edl['lumo'].get('on', True):
            return True
        li = CUT.lumo_info(p, edl) if edl else {}
        return bool(li.get('done') and not li.get('stale'))
    if k == 'preview':
        edl, _ = CUT.load(pid, seed_if_missing=False)
        try:
            info = json.load(open(os.path.join(p, '08_premiere', 'native', 'last_preview.json'), encoding='utf-8'))
        except Exception:
            return False
        return bool(edl and info.get('rev') == edl.get('rev') and os.path.isfile(info.get('out', '')))
    if k == 'animation':
        import native
        edl, _ = CUT.load(pid, seed_if_missing=False)
        return bool(edl and edl['shots']) and all(shot.get('live_clip') for shot in native.animation_clips(pid, p, edl))
    if k == 'final':
        edl, _ = CUT.load(pid, seed_if_missing=False)
        try:
            info = json.load(open(os.path.join(p, '08_premiere', 'native', 'last_final.json'), encoding='utf-8'))
        except Exception:
            return False
        return bool(edl and info.get('rev') == edl.get('rev') and os.path.isfile(info.get('out', '')))
    if k == 'qc':
        q = X['QC'].last(pid)
        edl, _ = CUT.load(pid, seed_if_missing=False)
        return bool(q and q.get('ready') and edl and q.get('rev') == edl.get('rev'))
    if k == 'pack':
        return os.path.isfile(os.path.join(p, '10_export', '%s_upload.txt' % pid.split('_', 1)[0]))
    return False


def do(pid, k, s, say):
    PJ, CUT, N, QC = X['PJ'], X['CUT'], X['NATIVE'], X['QC']
    c = _ctx(pid)
    sid = c['sid']
    o = state(pid)['opts']
    mv_on = X['mv_on']()
    if k == 'script':
        if not full(pid):
            raise Need('اسکریپت را در آزمایشگاه اسکریپت بنویس و این پروژه را به آن وصل کن (یا متن را در 02_script بگذار). در حالت «تمام‌خودکار» خود Trilomo می‌نویسد.', 'script')
        return write_script(pid, s, say, o)
    if k == 'voice':
        if full(pid) and o.get('voice', True) and not mv_on:
            mv_on = ensure('memevault', say)
        if full(pid) and o.get('voice', True) and mv_on and (c['script'] or '').strip() and not (c['res'] or {}).get('shots'):
            X['BOARD'].make_storyboard(pid, say)          # the episode (voice, images, timing) hangs on the storyboard: write it first
            c = _ctx(pid)
            sid = c['sid']
        if not o.get('voice', True) or sid is None or not mv_on:
            raise Need('صدای راوی و لومو را بساز یا آپلود کن (صدای سریع / VoiceStudio، یا فایل در 03_voice).', 'voice', retry=bool(o.get('voice', True) and sid is not None))
        if full(pid) and not _vs_on():
            ensure('voicestudio', say, 240)
        vs = {}
        try:
            vs = mv('/api/vs/status', None, 6) or {}
        except Exception:
            pass
        if not (vs.get('ok') or vs.get('online') or vs.get('up')):
            raise Need('VoiceStudio روشن نیست. روشنش کن تا رندر صدای اپیزود خودکار شود، یا صدای خودت را آپلود کن.', 'voice', retry=True)
        if not vs.get('narrator'):
            raise Need('در «رندر اپیزود» یک بار صدای راوی و لومو را انتخاب کن (کلون صدای خودت)، بعد «ادامه».', 'voice')
        r = mv('/api/vs/render', {'id': sid, 'opts': {}}, 15)
        if r.get('error') and r['error'] != 'BUSY':
            raise RuntimeError('VoiceStudio: %s' % r['error'])
        say('VoiceStudio در حال ساخت صدای اپیزود…')

        def cond():
            st = mv('/api/ep/state?id=%d' % sid, None, 6) or {}
            v = st.get('vs') or {}
            if v.get('msg'):
                say('VoiceStudio: ' + str(v['msg'])[:90])
            if v.get('error'):
                raise RuntimeError('VoiceStudio: ' + str(v['error'])[:200])
            return not v.get('running') and st.get('voice')
        _wait(pid, cond, 3)
        return
    if k == 'board':
        if o.get('images', True) and not mv_on and (full(pid) or (c['script'] or '').strip()):
            mv_on = ensure('memevault', say)
        if o.get('images', True) and mv_on and (c['script'] or '').strip() and not (c['res'] or {}).get('shots'):
            X['BOARD'].make_storyboard(pid, say)          # v0.9: no storyboard yet -> MemeVault writes it from the script (also outside full mode)
            c = _ctx(pid)
            sid = c['sid']
        if not o.get('images', True) or sid is None or not mv_on:
            raise Need('تصویر شات‌ها را بساز (صفحه‌ی استوری‌بورد، روبات تصویر) یا در 04_storyboard/shots بگذار.', 'board', retry=bool(o.get('images', True)))
        pr = flow_prompts(c['res'], X['LIVE'].C('live_puppet'), X['LIVE'].C('live_pose_variants'))
        if not pr:
            raise Need('استوری‌بورد این اسکریپت پرامپت تصویر ندارد؛ در صفحه‌ی استوری‌بورد «ساخت استوری‌بورد» را بزن.', 'board')
        fs = mv('/api/flow/state', None, 6) or {}
        if fs.get('running') and str((fs.get('job') or {}).get('source_id')) != str(sid):
            raise Need('روبات تصویر برای کار دیگری مشغول است؛ وقتی تمام شد ادامه می‌دهم.', 'board', retry=True)
        if not fs.get('running'):
            r = mv('/api/flow/start', {'title': c['res'].get('title_fa') or c['title'], 'source_id': sid, 'prompts': pr, 'tabs': 2, 'per': 1,
                                       'aspect': '9:16' if c['fmt'] != 'long' else '16:9', 'pick_pause': False, 'reuse': True,
                                       'generate_loops': X['LIVE'].C('live_flow_loops'), 'depth_planes': X['LIVE'].C('live_depth_planes')}, 20)
            if r.get('error'):
                raise RuntimeError('روبات تصویر: %s' % r['error'])
        say('روبات تصویر شروع کرد (همان Chrome جدا)…')

        def cond():
            f = mv('/api/flow/state', None, 6) or {}
            stt = f.get('status')
            j = f.get('job') or {}
            counts = X['BOARD'].flow_counts(j.get('items') or [])
            progress = ' · '.join('%d از %d %s' % (counts[kind]['done'], counts[kind]['total'], label)
                                  for kind, label in (('shot', 'شات'), ('ref', 'مرجع'), ('extra', 'کار تکمیلی')) if counts[kind]['total'])
            say('روبات تصویر: %s · %s' % (f.get('msg_fa') or stt or '', progress))
            if stt in ('need_login', 'teach'):
                s['wait'] = 'منتظر تو در Chrome روبات: ' + (f.get('msg_fa') or stt)
            if stt == 'error':
                raise RuntimeError('روبات تصویر: ' + (f.get('msg_fa') or 'خطا'))
            return not f.get('running') and stt in ('done', 'stopped', 'idle')
        _wait(pid, cond, 4)
        s.pop('wait', None)
        if not is_done(pid, 'board') and full(pid):
            j = (mv('/api/flow/state', None, 6) or {}).get('job') or {}
            if any(i.get('status') == 'error' for i in j.get('items') or []):
                say('دوباره برای شات‌هایی که خطا داشتند…')
                mv('/api/flow/retry', {'job': j.get('id', '')}, 15)
                time.sleep(3)
                _wait(pid, cond, 4)
        if not is_done(pid, 'board'):
            raise Need('بعضی شات‌ها هنوز تصویر ندارند؛ در صفحه‌ی استوری‌بورد دوباره بساز یا تصویر خودت را بگذار، بعد «ادامه».', 'board')
        return
    if k == 'live':
        if not o.get('live', True) or not X.get('LIVE'):
            raise Skip()
        X['LIVE'].wait_extras(pid, say, lambda: RUN.get(pid, {}).get('stop'))   # the robot's green variants / loops (late ones: next build)
        job = {}
        th = threading.Thread(target=lambda: job.update(res=X['LIVE'].build(pid, job=job)), daemon=True)
        th.start()
        while th.is_alive():
            if RUN.get(pid, {}).get('stop'):
                job['cancel'] = True
            if job.get('msg'):
                say(str(job['msg'])[:120])
            th.join(1.0)
        if not job.get('res'):
            raise RuntimeError('لایه‌ها: ' + str(job.get('msg') or 'ناموفق'))
        failed = [item['key'] + ': ' + str(item.get('why') or 'دارایی آماده نیست')
                  for item in job['res'].get('shots', []) if not item.get('ok')]
        if failed or not X['LIVE'].done(pid):
            details = '؛ '.join(failed[:5]) or 'وضعیت شات‌ها را در صفحهٔ لایه‌ها بررسی کن.'
            raise Need('لایه‌های شات‌ها کامل نیستند: ' + details, 'live')
        return
    if k == 'analyze':
        if sid is not None and not mv_on and full(pid):
            mv_on = ensure('memevault', say)
        if sid is None or not mv_on:
            raise Skip()
        left = UP.ensure_deps(('numpy', 'faster_whisper'), say)     # an old install may lack them (a pip that failed once): install, then go on
        if left:
            raise Need(UP.deps_msg(left) + ' در «سلامت سیستم» دکمه‌ی «نصب پیش‌نیازها» را بزن، بعد «ادامه». ' + UP.OFFLINE_HINT, 'health')
        epd = c['epd']
        if epd and not any(f.startswith('voice_src.') for f in os.listdir(epd)):
            tl, _ = X['AD'].timeline(pid)     # voice recorded / dropped in Trilomo (03_voice) -> MemeVault's episode folder (copy)
            vp = tl.get('voice') or ''
            if vp and os.path.isfile(vp) and os.path.dirname(os.path.abspath(vp)) != os.path.abspath(epd):
                shutil.copyfile(vp, os.path.join(epd, 'voice_src' + os.path.splitext(vp)[1].lower()))
                say('صدای پروژه برای تحلیل به هسته‌ی محتوا داده شد')
        r = mv('/api/ep/build', {'id': sid, 'opts': {'tighten': True, 'loud': True, 'timing_only': True}}, 20)
        if r.get('error') and r['error'] != 'BUSY':
            raise RuntimeError('MemeVault: %s' % r['error'])

        def cond():
            st = mv('/api/ep/state?id=%d' % sid, None, 6) or {}
            if st.get('msg'):
                say('هسته‌ی محتوا: ' + str(st['msg'])[:100])
            if st.get('error'):
                m = re.search(r"No module named '?([\w.]+)", str(st['error']))
                if m:                                       # a missing package is not a crash: say what to do
                    raise Need('بسته‌ی پایتون «%s» نصب نیست. در «سلامت سیستم» دکمه‌ی «نصب پیش‌نیازها» را بزن، بعد «ادامه». ' % m.group(1)
                               + UP.OFFLINE_HINT, 'health')
                raise RuntimeError('هسته‌ی محتوا: ' + str(st['error'])[:200])
            return not st.get('running')
        time.sleep(1.5)
        _wait(pid, cond, 2)
        return
    if k == 'direct':
        say('طرح زمان و حرکت از روی صدا، استوری‌بورد و بیت‌ها…')
        edl = CUT.reseed(pid)
        CUT.save(pid, edl, note='seed')
        if o.get('ai', True) and X['AI'].has_ai():
            say('کارگردان Gemini در حال کارگردانی…')
            e2, ok = CUT.ai_direct(pid)
            say('کارگردانی %s' % ('Gemini ✓' if ok else 'آفلاین (Gemini جواب نداد)'))
        else:
            e2 = CUT.offline_direct(edl, CUT.ctx_of(pid))
            CUT.save(pid, e2, note='direct')
        IT = X.get('ITER')
        if IT and IT.enabled() and o.get('iterate', True):        # 0.10.5: edit variants (local, no quota)
            try:
                IT.auto_edit(pid, say)
            except Exception as e:
                log('iterate edit failed', repr(e))
        return
    if k == 'music':
        return do_music(pid, s, say)
    if k == 'policy':
        say('بررسی با قوانین درآمدزایی یوتیوب (قالبی/تکراری، موضوع حساس، افشای AI، موسیقی، متادیتا)…')
        r = X['POLICY'].run(pid, bool(o.get('ai', True) and X['AI'].has_ai()))
        if r['bad']:
            bad = [i['t'] for i in r['items'] if i['s'] == 'bad']
            if full(pid):
                s['warn'] = (s.get('warn', '') + ' · ' if s.get('warn') else '') + 'سیاست یوتیوب: %d مورد قرمز (%s)' % (len(bad), '، '.join(bad[:3]))
                say('⚠ ' + s['warn'])
                return
            raise Need('بررسی سیاست یوتیوب %d مورد قرمز دارد: %s. درستشان کن و «ادامه»، یا اگر مطمئنی «رد کن».' % (len(bad), '، '.join(bad[:3])), 'policy')
        say('سیاست یوتیوب: قرمزی نیست · %d مورد زرد برای نگاه' % r['warn'])
        return
    if k == 'lumo':
        if _on_camera():          # 1.7: Lumo is animated inside the shots; there is no overlay render to wait for
            say('لومو خودش توی تصویر است؛ رندر جدا لازم نیست')
            return
        if not o.get('lumo', True):
            raise Skip()
        r = CUT.lumo_render(pid)
        if not r.get('ok'):
            if r.get('err') in ('nomascot', 'nolumores'):
                raise Need('طرح‌های لومو پیدا نشد (تنظیمات › لومو)، یا لومو را برای این ویدیو خاموش کن.', 'settings')
            if r.get('err') == 'busy':
                pass
            else:
                raise RuntimeError('لومو: %s' % r.get('err'))

        def cond():
            j = CUT.JOBS.get(pid) or {}
            say(j.get('msg') or 'لومو…')
            if not j.get('running'):
                if j.get('err'):
                    raise RuntimeError('لومو: ' + j['err'][:300])
                return True
        _wait(pid, cond, 2)
        return
    if k == 'edit':
        if not is_done(pid, 'animation', s):
            raise Need('تدوین منتظر کلیپ‌های کامل انیمیشن است.', 'motion')
        say('کلیپ‌های قطعه‌ها به‌ترتیب در تایم‌لاین تدوین آماده‌اند.')
        return
    if k in ('animation', 'preview', 'final'):
        job = {'msg': '', 'pct': 0}
        RUN[pid]['job'] = job

        def work():
            try:
                job['res'] = N.render(pid, k, job)
            except Exception as e:
                job['err'] = str(e)
        th = threading.Thread(target=work, daemon=True)
        th.start()
        while th.is_alive():
            if RUN[pid]['stop']:
                job['cancel'] = True
                pr = job.get('_p')
                if pr:
                    try:
                        pr.terminate()
                    except Exception:
                        pass
            say('%s · %d%%' % (job.get('msg') or '', job.get('pct') or 0))
            time.sleep(1)
        if RUN[pid]['stop']:
            raise InterruptedError()
        if job.get('err'):
            raise RuntimeError(job['err'])
        return
    if k == 'qc':
        say('اندازه‌گیری بلندی صدا، ریتم، YPP…')
        q = QC.run(pid, bool(o.get('jury')))
        if not q.get('ready') and full(pid) and not s.get('qc_fixed'):
            s['qc_fixed'] = True
            say('کنترل کیفیت ایراد داشت؛ یک بار خودکار درستش می‌کنم: کارگردانی دوباره و رندر…')
            try:
                if X['AI'].has_ai():
                    CUT.ai_direct(pid)
                else:
                    e2 = CUT.offline_direct(CUT.load(pid, seed_if_missing=False)[0], CUT.ctx_of(pid))
                    CUT.save(pid, e2, note='direct')
                do(pid, 'final', s, say)
                q = QC.run(pid, bool(o.get('jury')))
            except InterruptedError:
                raise
            except Exception as e:
                log('qc repair failed', repr(e))
        if not q.get('ready'):
            bad = [i['t'] for i in q['items'] if i['s'] == 'bad']
            if full(pid):
                s['warn'] = 'کنترل کیفیت هنوز %d مورد قرمز دارد: %s. قبل از آپلود نگاه کن.' % (len(bad), '، '.join(bad[:4]))
                say('⚠ ' + s['warn'])
                return
            raise Need('کنترل کیفیت %d مورد قرمز دارد: %s. درستشان کن و «ادامه»، یا اگر قبول داری «رد کن».' % (len(bad), '، '.join(bad[:4])), 'qc')
        return
    if k == 'pack':
        say('عنوان، توضیحات، تگ‌ها و Credits…')
        QC.pack(pid, bool(o.get('ai', True)))
        _predict(pid, 'final')
        return


def do_music(pid, s, say):
    """1.2: index the Audio Library folders, plan the music of this edit (mood map -> segments -> tracks that don't clash), apply it"""
    MU = X['MUSIC']
    say('کتابخانه‌ی موسیقی (Audio Library)…')
    MU.scan()
    ts, _ = MU.tracks()
    if not ts:
        msg = ('کتابخانه‌ی موسیقی خالی است. در «تدوین › موسیقی زمینه» ربات Audio Library را بزن (یک بار ورود به YouTube Studio)، '
               'یا آهنگ‌هایی را که خودت از Studio › Audio Library دانلود کرده‌ای در پوشه‌ی inbox بگذار.')
        if full(pid):
            s['warn'] = (s.get('warn', '') + ' · ' if s.get('warn') else '') + 'بدون موسیقی زمینه (کتابخانه خالی)'
            say('⚠ ' + msg)
            return
        raise Need(msg, 'music')
    say('انتخاب موسیقی هم‌خوان با داستان از %d آهنگ…' % len(ts))
    pl = MU.plan(pid, use_ai=bool(state(pid)['opts'].get('ai', True)))
    if not any(x.get('item') for x in pl['segs']):
        raise Skip()
    MU.apply(pid, pl)
    got = [x for x in pl['segs'] if x.get('item')]
    say('🎵 ' + ' → '.join('«%s» %s–%s' % (x.get('title'), MU._tc(x['t']), MU._tc(x['end'])) for x in got)[:220])
    MB = X.get('MBOT')
    if pl.get('missing') and MB and MB.load_catalog().get('tracks'):
        try:                                            # the robot fetches better ones for next time (no waiting)
            MB.start('shop', pl['missing'], mx=4)
        except Exception as e:
            log('music robot start failed', repr(e))


def write_script(pid, s, say, o):
    """full-auto: MemeVault's writer (topic optional, categories from the channel data, fact-checked, Lumo rules) -> storyboard"""
    PJ = X['PJ']
    if not ensure('memevault', say):
        raise Need('هسته‌ی محتوا روشن نشد؛ «تنظیمات › وضعیت» را ببین.', 'settings', retry=True)
    pj, p = PJ._load(pid)
    IT = X.get('ITER')
    if IT and IT.enabled() and o.get('iterate', True):            # 0.10.5: hooks -> scripts -> titles, best predicted version wins
        try:
            if IT.auto_script(pid, say) and (_ctx(pid)['script'] or '').strip():
                if o.get('jury') and _ctx(pid).get('sid') is not None:      # the multi-model fact jury still runs on the winner
                    say('داوری فکت چندمدلی…')
                    try:
                        mv('/api/write/factjury', {'id': _ctx(pid)['sid']}, 600)
                        PJ.mv_data(force=True)
                    except Exception as e:
                        log('factjury failed', repr(e))
                _predict(pid, 'script')
                say('اسکریپت با آزمون و خطا آماده شد')
                return
        except Exception as e:
            log('iterate failed, normal writer', repr(e))
        say('آزمون و خطا نتیجه نداد؛ نویسنده‌ی معمولی…')
    fmt = 'long' if pj.get('format') == 'long' else 'short'
    topic = (pj.get('topic') or '').strip()
    say('نوشتن اسکریپت با فکت‌چک%s… (یکی دو دقیقه)' % ((' درباره‌ی «%s»' % topic[:40]) if topic else '، موضوع را خود نویسنده انتخاب می‌کند'))
    r = mv('/api/write', {'fmt': fmt, 'cat': pj.get('cat') or '', 'format': pj.get('sformat') or '', 'topic': topic, 'opts': {'tier': 'fast'}}, 900)
    if not isinstance(r, dict) or r.get('error') or not r.get('id'):
        e = (r or {}).get('error') if isinstance(r, dict) else 'no answer'
        if 'QUOTA' in str(e) or '429' in str(e):
            raise Need('سهمیه‌ی امروز Gemini تمام شد؛ فردا (یا با کلید دیگر) «دوباره» را بزن.', 'settings')
        if 'NO_GEMINI_KEY' in str(e) or 'NO_KEY' in str(e):
            raise Need('برای نوشتن خودکار اسکریپت، کلید Gemini لازم است: در «تنظیمات › کلیدها» کلید را بگذار و «دوباره» را بزن.', 'settings')
        raise RuntimeError('نویسنده‌ی داخلی: %s' % e)
    wid, res = r['id'], r.get('result') or {}
    if o.get('jury'):
        say('داوری فکت چندمدلی…')
        try:
            j = mv('/api/write/factjury', {'id': wid}, 600)
            if isinstance(j, dict) and j.get('result'):
                res = j['result']
        except Exception as e:
            log('factjury failed', repr(e))
    title = (res.get('title_options') or [res.get('work_title') or ''])[0]
    txt = res.get('script') or ''
    if txt:
        try:
            with open(os.path.join(p, '02_script', 'script.txt'), 'w', encoding='utf-8') as f:
                f.write(txt)
        except OSError:
            pass
    PJ.mv_data(force=True)
    PJ.link(pid, wid)
    if title and (pj.get('title') in ('', None, 'ویدیوی تازه', 'ویدیوی خودکار') or pj.get('auto_title')):
        PJ.update(pid, {'title': title[:90]})
    PJ.note(pid, '✍ اسکریپت خودکار نوشته شد: «%s»' % (title or wid))
    say('اسکریپت آماده شد: «%s»' % (title or wid)[:70])
    _predict(pid, 'script')


def _predict(pid, stage):
    """0.10.4: a prediction at the script and at the end (never blocks the autopilot)"""
    P = X.get('PRED')
    if not P:
        return
    try:
        r = P.predict_project(pid, None, stage)
        if r.get('ok'):
            X['PJ'].note(pid, '🔮 پیش‌بینی (%s): %s تا %s بازدید در ۷ روز، محتمل %s' % ('اسکریپت' if stage == 'script' else 'نهایی', r['lo'], r['hi'], r['mid']))
    except Exception as e:
        log('predict failed', repr(e))


# ---------------------------------------------------------------- full-auto queue (several videos one after the other)
QUEUE = {'items': [], 'thread': None}


def new_videos(n=1, topic='', fmt='short', cat='', sformat='', jury=False, topics=None):
    """create projects in full-auto mode and run them one after the other"""
    PJ = X['PJ']
    tl = [t.strip() for t in (topics or []) if str(t).strip()][:5]
    n = max(1, min(5, int(n or 1)))
    made = []
    for i in range(len(tl) or n):
        tp = tl[i] if tl else (topic or '').strip()
        pid = PJ.create(tp[:60] or 'ویدیوی خودکار', fmt, 'full', [], None, tp)
        PJ.update(pid, {'cat': cat or '', 'sformat': sformat or ''})
        with PJ.LOCK:
            pj, p = PJ._load(pid)
            pj['auto_title'] = True
            pj['auto_opts'] = {'ai': True, 'lumo': True, 'cutout': False, 'jury': bool(jury), 'images': True, 'voice': True, 'iterate': True}
            PJ._save(pj, p)
        made.append(pid)
    with LOCK:
        QUEUE['items'] += made
        if not (QUEUE['thread'] and QUEUE['thread'].is_alive()):
            QUEUE['thread'] = threading.Thread(target=_queue_main, daemon=True, name='auto-queue')
            QUEUE['thread'].start()
    return {'ok': True, 'ids': made}


def _queue_main():
    while QUEUE['items']:
        pid = QUEUE['items'][0]
        try:
            r = start(pid)
            th = RUN.get(pid, {}).get('thread')
            if r.get('ok') and th:
                th.join()
        except Exception as e:
            log('queue item failed', pid, repr(e))
        if QUEUE['items'] and QUEUE['items'][0] == pid:
            QUEUE['items'].pop(0)
        if RUN.get(pid, {}).get('stop'):
            QUEUE['items'].clear()         # «توقف» stops the queue too
        time.sleep(2)


def activity():
    """everything that is running right now, for the activity indicator on every page"""
    out = []
    for pid, r in list(RUN.items()):
        th = r.get('thread')
        if not (th and th.is_alive()):
            continue
        try:
            s = state(pid)
        except Exception:
            continue
        k = s.get('cur') or ''
        i = KEYS.index(k) if k in KEYS else 0
        x = s['st'].get(k) or {}
        out.append({'kind': 'auto', 'pid': pid, 'title': s.get('title') or pid, 'mode': s.get('mode'), 'k': k,
                    't': dict((a, b) for a, b, _ in ST).get(k, ''), 'i': i + 1, 'n': len(KEYS), 'msg': x.get('msg') or '',
                    'since': s.get('started') or s.get('at') or 0, 'st_since': x.get('t0') or x.get('t') or 0, 'wait': s.get('wait') or '',
                    'hold': x.get('s') == 'hold', 'queue': max(0, len(QUEUE['items']) - 1)})
    return out


# ---------------------------------------------------------------- runner
def start(pid, frm=None):
    with LOCK:
        if RUN.get(pid, {}).get('thread') and RUN[pid]['thread'].is_alive():
            return {'ok': False, 'err': 'running'}
        s = state(pid)
        if frm in KEYS:
            for k in KEYS[KEYS.index(frm):]:
                if s['st'][k]['s'] in ('done', 'skip', 'err', 'need', 'wait'):
                    s['st'][k] = {'s': 'todo', 'msg': '', 't': 0, 'force': k == frm}
        s.pop('wait', None)
        _save(pid, s)
        RUN[pid] = {'stop': False}
        th = threading.Thread(target=_main, args=(pid,), daemon=True, name='auto-' + pid)
        RUN[pid]['thread'] = th
        th.start()
    return {'ok': True}


def stop(pid):
    r = RUN.get(pid)
    if r:
        r['stop'] = True
        j = r.get('job') or {}
        j['cancel'] = True
        if j.get('_p'):
            try:
                j['_p'].terminate()
            except Exception:
                pass
    return {'ok': True}


def approve(pid, k=None):
    """continue after a checkpoint / a station that waited for you"""
    th = RUN.get(pid, {}).get('thread')
    if th and th.is_alive():
        th.join(8)                    # the run that stopped at the checkpoint is still writing its last state
    s = state(pid)
    for kk in KEYS:
        if s['st'][kk]['s'] == 'wait':
            s['st'][kk]['s'] = 'done'
            s['st'][kk]['msg'] = (s['st'][kk].get('msg') or '') + ' · ✔ تأیید شد'
        elif s['st'][kk]['s'] == 'need':
            s['st'][kk]['s'] = 'todo'
    _save(pid, s)
    return start(pid)


def skip(pid, k):
    s = state(pid)
    if k in KEYS:
        s['st'][k] = {'s': 'skip', 'msg': 'رد شد (به انتخاب تو)', 't': time.time()}
        _save(pid, s)
    return {'ok': True}


def _main(pid):
    s = state(pid)
    s['at'] = time.time()
    lg = s.setdefault('log', [])

    def note(m):
        lg.append([time.time(), m])
        del lg[:-60]
    pj, p = X['PJ']._load(pid)
    is_full = (pj.get('mode') or 'auto') == 'full'
    cps = set() if is_full else set(pj.get('checkpoints') or [])
    step = (pj.get('mode') or 'auto') == 'step'
    s['started'] = time.time()
    s.pop('warn', None)
    s.pop('qc_fixed', None)
    s.pop('qa_warn', None)
    s.pop('qa_rerender', None)
    try:
        for k, title, cp in ST:
            if RUN[pid]['stop']:
                raise InterruptedError()
            cur = s['st'][k]
            if cur['s'] in ('done', 'skip') and not cur.get('force'):
                if cur['s'] == 'skip' or k not in ('live', 'animation', 'edit', 'preview', 'final'):
                    continue
                if is_done(pid, 'animation' if k == 'edit' else k, s):
                    continue
                for later in ('edit', 'preview', 'final', 'qc', 'policy', 'pack'):
                    if KEYS.index(later) > KEYS.index(k) and s['st'][later]['s'] in ('done', 'skip'):
                        s['st'][later].update(s='todo', force=True)
            s['cur'] = k

            def say(m, _k=k):
                s['st'][_k]['msg'] = m
                s['st'][_k]['t'] = time.time()
                _save(pid, s)
            force = cur.pop('force', False)
            if not force and is_done(pid, k, s) and (k not in GATED or cur.get('qa_ok')):
                s['st'][k] = {'s': 'done', 'msg': 'از قبل آماده بود', 't': time.time(), 'qa_ok': cur.get('qa_ok')}
                _save(pid, s)
                continue
            pre_done = not force and is_done(pid, k, s)
            s['st'][k] = {'s': 'run', 'msg': 'شروع…', 't': time.time(), 't0': time.time()}
            _save(pid, s)
            note('▶ ' + title)
            t_hold = time.time()
            outcome = 'done'
            while True:
                try:
                    if not pre_done:
                        do(pid, k, s, say)
                    pre_done = False
                    run_gate(pid, k, s, say, note)
                    break
                except Skip:
                    outcome = 'skip'
                    break
                except Need as e:
                    if not (is_full and e.retry) or time.time() - t_hold > (30 if e.long else 6) * 3600:
                        outcome = e
                        break
                    # full-auto: an outside program is not ready -> wait and try again (visible, stoppable)
                    s['st'][k] = {'s': 'hold', 'msg': e.msg + ' · منتظرم و خودم دوباره امتحان می‌کنم', 'go': e.go, 't': time.time(),
                                  't0': s['st'][k].get('t0') or time.time()}
                    _save(pid, s)
                    for _ in range(200 if e.long else 20):
                        if RUN[pid]['stop']:
                            raise InterruptedError()
                        time.sleep(1.5)
                    pre_done = is_done(pid, k, s)
                    s['st'][k]['s'] = 'run'
            if outcome == 'skip':
                s['st'][k] = {'s': 'skip', 'msg': 'لازم نبود / خاموش است', 't': time.time()}
                _save(pid, s)
                continue
            if isinstance(outcome, Need):
                s['st'][k] = {'s': 'need', 'msg': outcome.msg, 'go': outcome.go, 't': time.time()}
                note('✋ ' + title + ': ' + outcome.msg)
                _save(pid, s)
                return
            s['st'][k] = {'s': 'done', 'msg': s['st'][k].get('msg') or 'انجام شد', 't': time.time(), 'qa_ok': True}
            note('✓ ' + title)
            try:
                X['inval'](pid)
            except Exception:
                pass
            if step or (cp and cp in cps):
                s['st'][k]['s'] = 'wait'
                s['st'][k]['msg'] = 'ایستگاه: نگاه کن و «ادامه» را بزن'
                _save(pid, s)
                note('⏸ ' + title)
                return
            _save(pid, s)
        s['cur'] = ''
        s['done_at'] = time.time()
        if s.get('qa_warn'):
            s['warn'] = ((s.get('warn') + ' · ') if s.get('warn') else '') + 'QA: ' + ' | '.join(s['qa_warn'][-4:])
        note('🏁 تمام شد' + (' · ⚠ ' + s['warn'] if s.get('warn') else ''))
        X['PJ'].note(pid, ('⚡ تمام‌خودکار' if is_full else '⚡ مسیر خودکار') + ' تا آخر رفت' + (' (با هشدار کنترل کیفیت)' if s.get('warn') else ''))
    except InterruptedError:
        k = s.get('cur')
        if k and s['st'][k]['s'] in ('run', 'hold'):
            s['st'][k] = {'s': 'todo', 'msg': 'متوقف شد', 't': time.time()}
        note('■ متوقف شد')
    except Exception as e:
        k = s.get('cur') or ''
        log('station failed', k, repr(e))
        if k:
            s['st'][k] = {'s': 'err', 'msg': _emsg(e)[:400], 't': time.time()}
        note('✗ ' + _emsg(e)[:200])
    finally:
        _save(pid, s)
        try:
            X['inval'](pid)
        except Exception:
            pass
