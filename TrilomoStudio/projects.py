"""Trilomo Studio - phase 2: "one video = one project folder".

    <projects_dir>/E012_<title>/
        project.json   state of every stage, settings, link to the MemeVault episode, history
        01_idea  02_script  03_voice/{narrator,lumo}  04_storyboard/{shots,refs}  05_photoshop/cutouts
        06_mascot  07_ae/renders  08_premiere/{xml,srt}  09_audio  10_export  _inbox

The state of each stage is read from real evidence (files in its folder + the linked MemeVault episode), never guessed:
    todo (not started) / wip (in progress) / done / review (something it depends on changed after it was finished)
You can override any stage by hand (done / review / skip / wip) and go back to automatic at any time.
Nothing of MemeVault is moved or changed: an existing episode is only *linked* (read through MemeVault's own API).
"""
import os, re, json, time, shutil, hashlib, threading

STAGES = ['idea', 'script', 'voice', 'board', 'ps', 'mascot', 'motion', 'edit', 'qc', 'export']
DIRS = {'idea': '01_idea', 'script': '02_script', 'voice': '03_voice', 'board': '04_storyboard', 'ps': '05_photoshop',
        'mascot': '06_mascot', 'motion': '07_ae', 'edit': '08_premiere', 'audio': '09_audio', 'export': '10_export'}
SUBDIRS = ['03_voice/narrator', '03_voice/lumo', '04_storyboard/shots', '04_storyboard/refs', '05_photoshop/cutouts',
           '07_ae/renders', '08_premiere/xml', '08_premiere/srt', '_inbox']
# a stage is flagged "review" when one of these changed after it was finished
DEPS = {'voice': ['script'], 'board': ['script'], 'ps': ['board'], 'mascot': ['voice'], 'motion': ['board', 'voice'],
        'edit': ['voice', 'board', 'ps', 'motion', 'mascot'], 'qc': ['edit'], 'export': ['edit', 'qc']}
DEST_LABEL = {'01_idea': 'ایده', '02_script': 'اسکریپت', '03_voice': 'صدا', '03_voice/narrator': 'صدا › راوی', '03_voice/lumo': 'صدا › لومو',
              '04_storyboard/shots': 'استوری‌بورد › شات‌ها', '04_storyboard/refs': 'استوری‌بورد › مرجع‌ها', '05_photoshop': 'فتوشاپ',
              '05_photoshop/cutouts': 'فتوشاپ › کات‌اوت', '06_mascot': 'لومو', '07_ae': 'افتر', '07_ae/renders': 'افتر › رندرها',
              '08_premiere': 'پریمیر', '08_premiere/xml': 'پریمیر › XML', '08_premiere/srt': 'پریمیر › زیرنویس', '09_audio': 'صدا و میم (موسیقی، SFX)',
              '10_export': 'خروجی'}
AUDIO = ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus')
IMAGE = ('.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp', '.heic')
VIDEO = ('.mp4', '.mov', '.webm', '.mkv', '.avi', '.gif')
TEXT = ('.txt', '.md', '.docx', '.doc', '.rtf', '.pdf', '.json')

X = {}            # helpers handed over by trilomo.py: cfg, memevault_dir, mv_port, http_json, write_atomic, log, win
LOCK = threading.RLock()
_mv = {'t': 0, 'scripts': None, 'flow': None, 'ok': False}


def init(**kw):
    X.update(kw)


def log(*a):
    try:
        X['log'](*a)
    except Exception:
        pass


# ---------------------------------------------------------------- where the projects live
def root(create=False):
    d = (X['cfg']().get('projects_dir') or '').strip()
    if not d:
        if X.get('win') and os.path.isdir('D:\\'):
            d = 'D:\\Trilomo\\Projects'
        else:
            d = os.path.join(X['here'], 'Projects')
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def _pdir(pid):
    if not re.match(r'^E\d{3,}_[^/\\]*$', pid or ''):
        raise ValueError('bad project id')
    p = os.path.join(root(), pid)
    if not os.path.isfile(os.path.join(p, 'project.json')):
        raise FileNotFoundError(pid)
    return p


def _load(pid):
    p = _pdir(pid)
    with open(os.path.join(p, 'project.json'), encoding='utf-8') as f:
        return json.load(f), p


def _save(pj, p):
    X['write_atomic'](os.path.join(p, 'project.json'), json.dumps(pj, ensure_ascii=False, indent=1))


def _hist(pj, msg):
    pj.setdefault('history', []).insert(0, {'t': int(time.time()), 'msg': msg})
    del pj['history'][200:]


def note(pid, msg):
    """append one line to the project history (used by the Photoshop / Adobe bridges)"""
    with LOCK:
        pj, p = _load(pid)
        _hist(pj, msg)
        _save(pj, p)


def _safe(name):
    s = re.sub(r'[^\w\u0600-\u06FF\- ]+', '', name or '').strip().replace(' ', '-')
    return re.sub(r'-{2,}', '-', s)[:48] or 'video'


def list_ids():
    r = root()
    try:
        return sorted([d for d in os.listdir(r) if re.match(r'^E\d{3,}_', d) and os.path.isfile(os.path.join(r, d, 'project.json'))])
    except OSError:
        return []


# ---------------------------------------------------------------- MemeVault (read-only, through its own API)
def mv_data(force=False):
    if not force and time.time() - _mv['t'] < 4 and _mv['scripts'] is not None:
        return _mv
    base = 'http://127.0.0.1:%d' % X['mv_port']()
    try:
        sc = X['http_json'](base + '/api/scripts', 3)
        # v0.9: storyboards too - MemeVault keys an episode (voice, images, rough cut) on the storyboard's id
        _mv['scripts'] = [s for s in sc if isinstance(s, dict) and s.get('kind') in ('write', 'shorts', 'storyboard')] if isinstance(sc, list) else []
        _mv['ok'] = True
        try:
            _mv['flow'] = X['http_json'](base + '/api/flow/state', 3)
        except Exception:
            _mv['flow'] = None
    except Exception:
        _mv['ok'] = False
        if _mv['scripts'] is None:
            _mv['scripts'] = []
    _mv['t'] = time.time()
    return _mv


def mv_script(sid):
    for s in mv_data()['scripts'] or []:
        if s.get('id') == sid:
            return s
    return None


def mv_ep_dir(sid):
    """MemeVault/episodes/<sid>_<title> if it already exists (never created from here)"""
    d = X['memevault_dir']()
    if not d or sid is None:
        return ''
    ep = os.path.join(d, 'episodes')
    try:
        for n in os.listdir(ep):
            if n.split('_', 1)[0] == str(sid) and os.path.isdir(os.path.join(ep, n)):
                return os.path.join(ep, n)
    except OSError:
        pass
    return ''


def mv_ep_state(sid):
    """MemeVault's own view of the episode (voice, images, rough cut, pre-upload check). Only for a linked episode that exists."""
    if not mv_ep_dir(sid):
        return None
    try:
        return X['http_json']('http://127.0.0.1:%d/api/ep/state?id=%d' % (X['mv_port'](), int(sid)), 4)
    except Exception:
        return None


def _script_sig(s):
    r = (s or {}).get('result') or {}
    txt = (r.get('script') or '') + '\n'.join((x.get('line') or '') for x in (r.get('shots') or []) if isinstance(x, dict))
    return hashlib.sha1(txt.encode('utf-8')).hexdigest()[:16] if txt.strip() else ''


def _title_of(s):
    r = (s or {}).get('result') or {}
    return (r.get('title_fa') or (r.get('title_options') or [None])[0] or (s or {}).get('title') or '').strip()


# ---------------------------------------------------------------- evidence
def _files(base, rel, limit=400):
    out = []
    top = os.path.join(base, rel)
    for r, ds, fs in os.walk(top):
        ds[:] = [d for d in ds if not d.startswith(('.', '_'))]
        for f in fs:
            if f.startswith(('.', '~$')) or f in ('Thumbs.db', 'desktop.ini'):
                continue
            p = os.path.join(r, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append({'rel': os.path.relpath(p, base).replace('\\', '/'), 'name': f, 'size': st.st_size, 'mtime': st.st_mtime,
                        'ext': os.path.splitext(f)[1].lower()})
            if len(out) >= limit:
                return out
    return out


def _newest(fs):
    return max([f['mtime'] for f in fs] or [0])


def _ep_files(epd):
    if not epd:
        return []
    out = []
    for f in _files(epd, '.', 600):
        f['rel'] = f['rel'][2:] if f['rel'].startswith('./') else f['rel']
        f['src'] = 'mv'
        out.append(f)
    return out


def evaluate(pj, p, deep=True):
    """-> per stage {auto, state, t, why, files}  (state = manual override if any, then review rule)"""
    sid = (pj.get('links') or {}).get('mv_sid')
    s = mv_script(sid) if sid is not None else None
    st = mv_ep_state(sid) if (deep and sid is not None) else None
    epd = mv_ep_dir(sid) if sid is not None else ''
    epf = _ep_files(epd) if deep else []
    own = {k: _files(p, DIRS[k]) for k in DIRS}
    ep = lambda pat: [f for f in epf if re.search(pat, f['rel'], re.I)]
    S = {}

    def put(k, auto, t, why, files):
        S[k] = {'auto': auto, 't': t, 'why': why, 'files': files}

    # 2 script (MemeVault script, or your own text in 02_script)
    sig = _script_sig(s)
    if sig and pj.get('script_sig') != sig:            # the script was written or changed in MemeVault
        pj['script_sig'], pj['script_t'] = sig, time.time()
        pj['_dirty'] = True
    tf = [f for f in own['script'] if f['ext'] in TEXT]
    if sig:
        put('script', 'done', pj.get('script_t') or 0, 'اسکریپت: «%s»' % (_title_of(s) or sid), tf)
    elif tf:
        put('script', 'done', _newest(tf), '%d فایل متن در 02_script' % len(tf), tf)
    elif sid is not None and not _mv['ok']:
        put('script', 'wip', 0, 'هسته‌ی محتوا خاموش است؛ وضعیت اسکریپت خوانده نشد', [])
    else:
        put('script', 'todo', 0, '', [])
    # 1 idea
    idf = own['idea']
    if S['script']['auto'] == 'done':
        put('idea', 'done', min([x for x in (pj.get('created'), S['script']['t']) if x] or [0]), 'موضوع انتخاب شد', idf)
    else:
        put('idea', 'wip', _newest(idf), 'در حال انتخاب موضوع', idf)
    # 3 voice
    vf = [f for f in own['voice'] if f['ext'] in AUDIO]
    ev = [f for f in ep(r'^voice_(src|final)\.') if f['ext'] in AUDIO]
    takes = ep(r'^voicestudio/')
    if ev or vf:
        put('voice', 'done', _newest(ev + vf), 'صدای کامل: ' + ', '.join(f['name'] for f in (ev + vf)[:3]), vf + ev)
    elif takes:
        put('voice', 'wip', _newest(takes), '%d تیک VoiceStudio، هنوز صدای نهایی چسبانده نشده' % len(takes), takes[:40])
    else:
        put('voice', 'todo', 0, '', [])
    # 4 storyboard
    bf = [f for f in own['board'] if f['ext'] in IMAGE]
    shots, have = (st or {}).get('shots') or 0, ((st or {}).get('have_img') or 0)
    flow = _flow_files(sid)
    oi = ep(r'^images/(?!_missing)')
    if shots and have >= shots:
        put('board', 'done', _newest(flow + oi + bf), 'همه‌ی %d شات تصویر دارند' % shots, bf + oi + flow)
    elif have or bf or oi or flow:
        put('board', 'wip', _newest(flow + oi + bf), ('%d از %d شات تصویر دارند' % (have, shots)) if shots else '%d تصویر' % len(bf + oi + flow), bf + oi + flow)
    else:
        put('board', 'todo', 0, '', [])
    # 5 photoshop
    pf = own['ps']
    npsd = sum(1 for f in pf if f['ext'] == '.psd' and '/' not in f['rel'].split('05_photoshop/', 1)[-1])
    ncut = sum(1 for f in pf if '/cutouts/' in f['rel'])
    put('ps', 'wip' if pf else 'todo', _newest(pf), ('%d شات در فتوشاپ' % npsd + ('، %d کات‌اوت' % ncut if ncut else '')) if pf else '', pf)
    # 6 mascot
    mf = own['mascot']
    nat = os.path.isfile(os.path.join(p, '06_mascot', 'render', 'done.txt'))       # phase 6: rendered inside Trilomo
    mdone = nat or any(f['ext'] in VIDEO for f in mf)
    mfs = [f for f in mf if '/render/png/' not in f['rel']][:60]
    put('mascot', 'done' if mdone else 'wip' if mf else 'todo', _newest(mf),
        ('رندر لومو آماده است' + (' (داخل Trilomo)' if nat else '') if mdone else '%d فایل' % len(mf)) if mf else '', mfs)
    # 7 after effects
    af = own['motion']
    ar = [f for f in af if f['rel'].startswith('07_ae/renders') and f['ext'] in VIDEO]
    put('motion', 'done' if ar else 'wip' if af else 'todo', _newest(af), ('رندر: ' + ar[0]['name']) if ar else ('%d فایل' % len(af)) if af else '', af)
    # 8 edit
    xf = own['edit']
    rc = ep(r'^(roughcut\.xml|captions\.srt|words\.srt|preview\.mp4)$')
    xp = own['export']
    final = [f for f in xp if f['ext'] in VIDEO]
    if (xf or rc) and final:
        put('edit', 'done', _newest(xf + rc), 'خروجی نهایی ساخته شده', xf + rc)
    elif xf or rc:
        put('edit', 'wip', _newest(xf + rc), 'راف‌کات / پروژه‌ی پریمیر: ' + ', '.join(f['name'] for f in (rc + xf)[:3]), xf + rc)
    else:
        put('edit', 'todo', 0, '', [])
    # 9 qc  (MemeVault's pre-upload check)
    ck = (st or {}).get('check') or {}
    qa = ep(r'^qa\.json$')
    nq = [f for f in own['export'] if f['name'].endswith('_qc.json')]          # phase 6: Trilomo's own QC
    nqj = None
    if nq:
        try:
            nqj = json.load(open(os.path.join(p, nq[0]['rel']), encoding='utf-8'))
        except Exception:
            nqj = None
    if nqj and nqj.get('ready'):
        put('qc', 'done', nqj.get('at') or _newest(nq), 'کنترل کیفیت Trilomo: آماده‌ی آپلود', nq + qa)
    elif nqj:
        bad = [i.get('t') for i in nqj.get('items') or [] if i.get('s') == 'bad']
        put('qc', 'wip', nqj.get('at') or _newest(nq), 'کنترل کیفیت: ' + ('، '.join(bad[:3]) if bad else 'در حال بررسی'), nq + qa)
    elif ck.get('ready'):
        put('qc', 'done', ck.get('at') or _newest(qa), 'چک قبل از آپلود: آماده', qa)
    elif ck or qa:
        bad = [c.get('t') or c.get('k') for c in (ck.get('items') or ck.get('checks') or []) if isinstance(c, dict) and c.get('s') in ('bad', 'fail')]
        put('qc', 'wip', ck.get('at') or _newest(qa), 'چک انجام شد، هنوز آماده نیست' + ((': ' + '، '.join(map(str, bad[:3]))) if bad else ''), qa)
    else:
        put('qc', 'todo', 0, '', [])
    # 10 export
    up = ep(r'^upload\.txt$')
    if final:
        put('export', 'done', _newest(final), 'ویدیو نهایی: ' + final[0]['name'], xp + up)
    elif xp or up:
        put('export', 'wip', _newest(xp + up), 'بسته‌ی آپلود / فایل‌های خروجی', xp + up)
    else:
        put('export', 'todo', 0, '', [])

    # manual overrides + review rule
    man = pj.get('stages') or {}
    for k in STAGES:
        x = S[k]
        m = (man.get(k) or {})
        state, t = x['auto'], x['t']
        if m.get('manual') in ('done', 'skip', 'wip', 'review'):
            state = m['manual']
            if m['manual'] == 'done':
                t = max(t, m.get('at') or 0)
        x['manual'] = m.get('manual')
        if state == 'done':
            newer = [d for d in DEPS.get(k, []) if S.get(d, {}).get('t', 0) > (t or 0) + 30 and S[d]['state'] in ('done', 'wip', 'review')]
            if newer and not m.get('ack', 0) >= max(S[d]['t'] for d in newer):
                state = 'review'
                x['why'] = 'بعد از تمام شدن این مرحله، این‌ها عوض شدند: ' + '، '.join(STAGE_FA[d] for d in newer)
                x['newer'] = newer
        x['state'] = state
        x['t'] = t
    return S


STAGE_FA = {'idea': 'ایده', 'script': 'اسکریپت', 'voice': 'صدا', 'board': 'استوری‌بورد', 'ps': 'فتوشاپ', 'mascot': 'لومو',
            'motion': 'افتر', 'edit': 'تدوین', 'qc': 'کنترل کیفیت', 'export': 'خروجی'}


def flow_jobs(sid=None):
    """MemeVault's robot jobs, newest first: data/flow_jobs.json (read only, the last 20) + the live job of /api/flow/state"""
    jobs = {}
    d = X['memevault_dir']()
    if d:
        try:
            for j in json.load(open(os.path.join(d, 'data', 'flow_jobs.json'), encoding='utf-8')) or []:
                if isinstance(j, dict) and j.get('id'):
                    jobs[j['id']] = j
        except Exception:
            pass
    fl = _mv.get('flow') or {}
    for j in [fl.get('job')] + list(fl.get('jobs') or []):
        if isinstance(j, dict) and j.get('id'):
            jobs[j['id']] = j
    out = sorted(jobs.values(), key=lambda j: j.get('created') or 0, reverse=True)
    if sid is not None:
        out = [j for j in out if str(j.get('source_id')) == str(sid)]
    return out


def _fabs(job, f):
    if not f:
        return ''
    return f if os.path.isabs(f) else os.path.join(job.get('out') or '', f)


def _flow_files(sid, refs=False, extra=False):
    """images the robot made for this storyboard: per label the newest job first and its pick (star) first.
    1.1: extra=True also lists the green-screen variants and background loops (layers, never shots); extra='only' lists just them"""
    out, seen = [], set()
    if sid is None:
        return out
    for job in flow_jobs(sid):
        for it in job.get('items') or []:
            if it.get('kind') == 'ref' and (not refs or extra == 'only'):
                continue
            if it.get('kind') in ('green', 'loop'):
                if not extra:
                    continue
            elif extra == 'only':
                continue
            fs = [_fabs(job, f) for f in it.get('files') or []]
            pk = _fabs(job, it.get('pick')) if it.get('pick') else ''
            if pk in fs:
                fs.remove(pk); fs.insert(0, pk)
            for fp in fs:
                if fp in seen:
                    continue
                try:
                    stt = os.stat(fp)
                except (OSError, TypeError):
                    continue
                seen.add(fp)
                out.append({'rel': fp, 'name': os.path.basename(fp), 'size': stt.st_size, 'mtime': stt.st_mtime,
                            'ext': os.path.splitext(fp)[1].lower(), 'src': 'flow', 'label': it.get('label'), 'job': job.get('id'),
                            'f': os.path.basename(fp), 'pick': bool(pk) and fp == pk, 'kind': it.get('kind') or 'shot',
                            **({'shared_from': str(it['shared_from']), 'crop': it.get('crop')} if it.get('shared_from') else {})})
    return out


def summary(pid, deep=True):
    pj, p = _load(pid)
    S = evaluate(pj, p, deep=deep)
    if pj.pop('_dirty', False):
        with LOCK:
            _save(pj, p)
    return _sum(pid, pj, S)


def _sum(pid, pj, S):
    done = sum(1 for k in STAGES if S[k]['state'] in ('done', 'skip'))
    nxt = next((k for k in STAGES if S[k]['state'] not in ('done', 'skip')), None)
    rev = [k for k in STAGES if S[k]['state'] == 'review']
    return {'id': pid, 'n': pj.get('n'), 'title': pj.get('title'), 'format': pj.get('format'), 'mode': pj.get('mode'),
            'created': pj.get('created'), 'mtime': max([pj.get('created') or 0] + [S[k]['t'] or 0 for k in STAGES]),
            'stages': {k: S[k]['state'] for k in STAGES}, 'done': done, 'pct': int(round(done * 100 / len(STAGES))),
            'next': nxt, 'review': rev, 'mv_sid': (pj.get('links') or {}).get('mv_sid'), 'archived': bool(pj.get('archived'))}


def detail(pid):
    pj, p = _load(pid)
    S = evaluate(pj, p, deep=True)
    if pj.pop('_dirty', False):
        with LOCK:
            _save(pj, p)
    sid = (pj.get('links') or {}).get('mv_sid')
    s = mv_script(sid) if sid is not None else None
    stages = {}
    for k in STAGES:
        x = dict(S[k])
        x['files'] = [{kk: f.get(kk) for kk in ('rel', 'name', 'size', 'mtime', 'ext', 'src', 'label')} for f in sorted(x['files'], key=lambda f: -f['mtime'])[:60]]
        x['dir'] = DIRS.get(k, '')
        stages[k] = x
    inbox = []
    for f in _files(p, '_inbox', 300):
        if f['name'] == 'README.txt' and f['size'] < 600:
            continue
        f['suggest'] = suggest(f['name'])
        inbox.append(f)
    inbox.sort(key=lambda f: -f['mtime'])
    audio = _files(p, DIRS['audio'], 200)
    sm = _sum(pid, pj, S)
    return {**sm, 'dir': p, 'topic': pj.get('topic', ''), 'notes': pj.get('notes', ''), 'checkpoints': pj.get('checkpoints') or [],
            'stages_d': stages, 'inbox': inbox, 'audio': sorted(audio, key=lambda f: -f['mtime'])[:80], 'history': (pj.get('history') or [])[:30],
            'link': {'mv_sid': sid, 'mv_title': _title_of(s) if s else '', 'mv_kind': (s or {}).get('kind'), 'mv_dir': mv_ep_dir(sid) if sid is not None else '',
                     'mv_ok': _mv['ok'], 'mv_found': bool(s)}, 'dests': DEST_LABEL}


# ---------------------------------------------------------------- inbox: where should a file go?
def suggest(name):
    n, e = name.lower(), os.path.splitext(name.lower())[1]
    if e in AUDIO:
        if re.search(r'sfx|whoosh|boom|swoosh|ding|music|song|beat|bgm|meme|laugh|myinstants|freesound', n):
            return '09_audio'
        if re.search(r'lumo|لومو', n):
            return '03_voice/lumo'
        return '03_voice/narrator'
    if e in IMAGE:
        if re.search(r'thumb|تامبنیل', n):
            return '10_export'
        if re.search(r'ref|sheet|character|env', n):
            return '04_storyboard/refs'
        if re.search(r'cutout|_cut|nobg|no-bg|photoroom', n):
            return '05_photoshop/cutouts'
        return '04_storyboard/shots'
    if e == '.psd':
        return '05_photoshop'
    if e in ('.aep', '.aepx', '.jsx'):
        return '07_ae'
    if e == '.prproj':
        return '08_premiere'
    if e == '.xml':
        return '08_premiere/xml'
    if e in ('.srt', '.vtt'):
        return '08_premiere/srt'
    if e in VIDEO:
        if re.search(r'final|export|render|نهایی', n):
            return '10_export'
        if re.search(r'lumo|mascot|لومو', n):
            return '06_mascot'
        return '09_audio'
    if e in TEXT:
        return '02_script'
    return ''


def _inside(base, rel):
    fp = os.path.normpath(os.path.join(base, rel))
    if not (fp == base or fp.startswith(base + os.sep)):
        raise ValueError('outside')
    return fp


def _unique(dst):
    if not os.path.exists(dst):
        return dst
    b, e = os.path.splitext(dst)
    i = 2
    while os.path.exists('%s (%d)%s' % (b, i, e)):
        i += 1
    return '%s (%d)%s' % (b, i, e)


def inbox_move(pid, rel, dest):
    pj, p = _load(pid)
    if dest not in DEST_LABEL:
        raise ValueError('bad dest')
    src = _inside(p, rel)
    if not os.path.isfile(src):
        raise FileNotFoundError(rel)
    d = os.path.join(p, dest)
    os.makedirs(d, exist_ok=True)
    dst = _unique(os.path.join(d, os.path.basename(src)))
    shutil.move(src, dst)
    with LOCK:
        pj, p = _load(pid)
        _hist(pj, '📥 %s → %s' % (os.path.basename(src), DEST_LABEL[dest]))
        _save(pj, p)
    return os.path.relpath(dst, p).replace('\\', '/')


def save_upload(pid, name, dest, rfile, length):
    """drag & drop into the drawer: the file goes into _inbox (or straight into a stage folder)"""
    pj, p = _load(pid)
    name = os.path.basename(name or 'file').strip() or 'file'
    d = os.path.join(p, dest if dest in DEST_LABEL else '_inbox')
    os.makedirs(d, exist_ok=True)
    dst = _unique(os.path.join(d, name))
    left = length
    with open(dst + '.part', 'wb') as f:
        while left > 0:
            b = rfile.read(min(1 << 20, left))
            if not b:
                break
            f.write(b)
            left -= len(b)
    if left > 0:
        os.remove(dst + '.part')
        raise IOError('upload cut')
    os.replace(dst + '.part', dst)
    return os.path.relpath(dst, p).replace('\\', '/')


def downloads_recent(hours=72):
    d = os.path.join(os.path.expanduser('~'), 'Downloads')
    out = []
    try:
        for n in os.listdir(d):
            fp = os.path.join(d, n)
            if not os.path.isfile(fp) or n.lower().endswith(('.crdownload', '.part', '.tmp', '.ini', '.download')):
                continue
            stt = os.stat(fp)
            if time.time() - stt.st_mtime > hours * 3600:
                continue
            out.append({'name': n, 'size': stt.st_size, 'mtime': stt.st_mtime, 'suggest': suggest(n)})
    except OSError:
        pass
    out.sort(key=lambda f: -f['mtime'])
    return {'dir': d, 'items': out[:40]}


def pull_downloads(pid, names):
    """copy (never move) chosen files from Downloads into the project's _inbox"""
    pj, p = _load(pid)
    d = os.path.join(os.path.expanduser('~'), 'Downloads')
    ib = os.path.join(p, '_inbox')
    os.makedirs(ib, exist_ok=True)
    n = 0
    for name in names or []:
        src = os.path.join(d, os.path.basename(name))
        if os.path.isfile(src):
            shutil.copy2(src, _unique(os.path.join(ib, os.path.basename(name))))
            n += 1
    if n:
        with LOCK:
            pj, p = _load(pid)
            _hist(pj, '⬇️ %d فایل از Downloads به صندوق ورودی' % n)
            _save(pj, p)
    return n


# ---------------------------------------------------------------- create / change
def create(title, fmt='short', mode='auto', checkpoints=None, sid=None, topic=''):
    with LOCK:
        r = root(create=True)
        ns = [int(re.match(r'^E(\d+)_', d).group(1)) for d in list_ids()]
        n = max(ns + [0]) + 1
        pid = 'E%03d_%s' % (n, _safe(title))
        p = os.path.join(r, pid)
        os.makedirs(p)
        for d in list(DIRS.values()) + SUBDIRS:
            os.makedirs(os.path.join(p, d), exist_ok=True)
        pj = {'v': 1, 'id': pid, 'n': n, 'title': (title or '').strip() or 'ویدیوی تازه', 'topic': topic or '',
              'format': fmt if fmt in ('short', 'long') else 'short', 'mode': mode if mode in ('auto', 'step', 'full') else 'auto',
              'checkpoints': checkpoints if isinstance(checkpoints, list) else ['script', 'board', 'export'],
              'created': time.time(), 'links': {'mv_sid': sid}, 'stages': {}, 'notes': '', 'history': []}
        _hist(pj, '✨ پروژه ساخته شد')
        if sid is not None:
            _hist(pj, '🔗 وصل به اپیزود #%s' % sid)
        _save(pj, p)
        log('project created', pid)
        return pid


def update(pid, ch):
    with LOCK:
        pj, p = _load(pid)
        for k in ('title', 'topic', 'notes', 'format', 'mode', 'checkpoints', 'archived', 'cat', 'sformat', 'thumb_text', 'publish_at'):
            if k in ch:
                if k == 'mode' and ch[k] not in ('auto', 'step', 'full'):
                    continue
                pj[k] = ch[k]
        _save(pj, p)
    return True


def set_stage(pid, stage, manual):
    if stage not in STAGES:
        raise ValueError('bad stage')
    with LOCK:
        pj, p = _load(pid)
        st = pj.setdefault('stages', {}).setdefault(stage, {})
        if manual == 'ack':                    # "I checked it, it's fine": clear the review flag until something changes again
            st['ack'] = time.time()
            _hist(pj, '👌 %s بازبینی شد' % STAGE_FA[stage])
        elif manual in ('done', 'skip', 'wip', 'review'):
            st.update(manual=manual, at=time.time())
            _hist(pj, {'done': '✅', 'skip': '⏭', 'wip': '🟡', 'review': '⚠️'}[manual] + ' ' + STAGE_FA[stage])
        else:
            st.pop('manual', None); st.pop('at', None)
            _hist(pj, '↺ %s خودکار' % STAGE_FA[stage])
        _save(pj, p)
    return True


def link(pid, sid):
    with LOCK:
        pj, p = _load(pid)
        sid = None if sid in (None, '', 'none') else int(sid)
        sb = storyboard_for(sid)
        if sb is not None and sb != sid:               # a written script that already has a storyboard: the episode lives on the storyboard
            pj.setdefault('links', {})['mv_wid'] = sid
            sid = sb
        pj.setdefault('links', {})['mv_sid'] = sid
        pj.pop('script_sig', None); pj.pop('script_t', None)
        s = mv_script(sid) if sid is not None else None
        if s and (not pj.get('title') or pj.get('title') == 'ویدیوی تازه'):
            pj['title'] = _title_of(s) or pj.get('title')
        _hist(pj, ('🔗 وصل به اپیزود #%s' % sid) if sid is not None else '✂️ اتصال اپیزود برداشته شد')
        _save(pj, p)
    return True


def storyboard_for(sid):
    """the newest MemeVault storyboard made from this script (or the storyboard itself)"""
    if sid is None:
        return None
    sc = mv_data()['scripts'] or []
    s = next((x for x in sc if x.get('id') == sid), None)
    if not s or s.get('kind') == 'storyboard':
        return sid
    txt = ((s.get('result') or {}).get('script') or '').strip()
    c = [x for x in sc if x.get('kind') == 'storyboard' and (str((x.get('opts') or {}).get('src_id')) == str(sid)
                                                             or (txt and (x.get('input') or '').strip() == txt))]
    return max(c, key=lambda x: x.get('created') or 0)['id'] if c else sid


def linked_sids():
    out = {}
    for pid in list_ids():
        try:
            pj, _ = _load(pid)
            sid = (pj.get('links') or {}).get('mv_sid')
            if sid is not None:
                out[sid] = pid
        except Exception:
            pass
    return out


def mv_choices():
    """MemeVault scripts for the "link" dropdown + whether each already has an episode folder / a project"""
    d = mv_data()
    lk = linked_sids()
    out = []
    for s in d['scripts'] or []:
        out.append({'id': s['id'], 'kind': s.get('kind'), 'title': _title_of(s) or s.get('title') or '#%s' % s['id'],
                    'created': s.get('created'), 'episode': bool(mv_ep_dir(s['id'])), 'project': lk.get(s['id'], '')})
    return {'ok': d['ok'], 'items': out}


def migrate():
    """every MemeVault script that already has an episode folder (= you started making it) gets its own project, linked, nothing moved"""
    ch = mv_choices()
    made = []
    for s in sorted(ch['items'], key=lambda x: x.get('created') or 0):
        if s['episode'] and not s['project']:
            made.append(create(s['title'], 'short' if s['kind'] == 'shorts' else 'short', 'auto', None, s['id']))
    return made


def suggest_link(active):
    """the active project has no MemeVault script yet and a new one was written after it was created -> offer to link it"""
    if not active:
        return None
    try:
        pj, _ = _load(active)
    except Exception:
        return None
    if (pj.get('links') or {}).get('mv_sid') is not None or pj.get('no_suggest'):
        return None
    lk = linked_sids()
    cands = [s for s in (mv_data()['scripts'] or []) if (s.get('created') or 0) > (pj.get('created') or 0) - 120 and s['id'] not in lk
             and s['id'] not in (pj.get('dismissed') or [])]
    if not cands:
        return None
    s = max(cands, key=lambda x: x.get('created') or 0)
    return {'sid': s['id'], 'title': _title_of(s) or s.get('title'), 'kind': s.get('kind')}


def dismiss(pid, sid):
    with LOCK:
        pj, p = _load(pid)
        pj.setdefault('dismissed', []).append(int(sid))
        _save(pj, p)


def file_path(pid, rel, src=''):
    """absolute path of a project file (or of a file of the linked MemeVault episode / a Flow image of it) - for preview / open"""
    pj, p = _load(pid)
    if src == 'mv':
        sid = (pj.get('links') or {}).get('mv_sid')
        epd = mv_ep_dir(sid)
        if not epd:
            raise FileNotFoundError(rel)
        return _inside(epd, rel)
    if src == 'flow':
        sid = (pj.get('links') or {}).get('mv_sid')
        mv_data()
        if any(f['rel'] == rel for f in _flow_files(sid, refs=True)):
            return rel
        raise FileNotFoundError(rel)
    return _inside(p, rel)
