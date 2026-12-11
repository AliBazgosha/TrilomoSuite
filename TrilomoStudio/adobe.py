"""Trilomo Studio - phase 4 (Premiere Pro, live) + phase 5 (After Effects, non-mascot).

Premiere: two small panels, both PULL commands from Trilomo over HTTP (http://127.0.0.1:8700/api/bridge/pr/...):
    adobe/pr/uxp   UXP plugin (the new, lasting Adobe way - Premiere 25.6+)       panel = "uxp"
    adobe/pr/cep   CEP panel + ExtendScript (backup; still works in Premiere 2027) panel = "cep"
  A command the UXP API cannot do (answer err "uxp_api") is handed to the CEP panel automatically when it is open.
  The sequence is made by Premiere's own Final Cut XML importer (most reliable route): Trilomo writes
  08_premiere/xml/<id>_vN.xml from the timeline (MemeVault rough cut timing + Photoshop versions of the shots, or the
  After Effects render), Premiere imports it into the bin "Trilomo", opens it; captions = SRT -> caption track; export =
  Media Encoder queue (or direct).  Every build is a NEW sequence version - nothing in your edit is overwritten.

After Effects: "Trilomo Bridge" ScriptUI panel (second panel; the "Trilomo Lumo" panel is separate) with the same safe
  method as the Lumo panel: command files in %APPDATA%/Trilomo/bridge/ae (cmd_<n>.json -> res_<n>.json, beat.json =
  heartbeat) and a tiny loader that runs adobe/ae/trilomo_ae.jsx from the Trilomo folder (update = new zip, no reinstall).
  build = comp from the storyboard (Ken Burns / parallax with the Photoshop cutouts, single-word captions, voice),
  saved as 07_ae/<id>.aep;  render = aerender in the background -> 07_ae/renders/<id>_motion.mp4 (After Effects stays free).
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
import shot_scene

X = {}
NOWIN = 0x08000000
FPS = 30
IMG = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff')
VID = ('.mp4', '.mov', '.m4v', '.avi', '.mkv', '.webm')
AUD = ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg')
MOVES = ['in', 'out', 'left', 'in', 'right', 'out']


def init(here, cfg, save_cfg, log, win, pj, ps, adobe_status, active_project, invalidate, port):
    X.update(here=here, cfg=cfg, save_cfg=save_cfg, log=log, win=win, PJ=pj, PS=ps, adobe=adobe_status, active=active_project,
             inval=invalidate, port=port)
    for q in (PRQ, AEQ, RQ):
        q.start()


def C(k, d=None):
    v = X['cfg']().get(k)
    return d if v in (None, '') else v


def _mt(p):
    try:
        return os.path.getmtime(p)
    except (OSError, TypeError):
        return None


_VIDEO_PROBE = {}


def _ready_video(path, duration, revision, fps):
    stamp = _mt(path)
    if not stamp or stamp < revision or duration <= 0:
        return False
    try:
        cache_key = (path, stamp, os.path.getsize(path))
    except OSError:
        return False
    if cache_key not in _VIDEO_PROBE:
        from native import probe
        if len(_VIDEO_PROBE) > 256:
            _VIDEO_PROBE.clear()
        info = probe(path)
        if not info:
            from native import ffmpeg
            executable = ffmpeg()
            if executable:
                try:
                    result = subprocess.run([executable, '-hide_banner', '-i', path], capture_output=True, timeout=8,
                                            creationflags=NOWIN if X.get('win') else 0)
                    details = result.stderr.decode('utf-8', 'replace')
                    match = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', details)
                    if match and re.search(r'Stream .*Video:', details):
                        hours, minutes, seconds = map(float, match.groups())
                        info = {'vcodec': 'video', 'dur': hours * 3600 + minutes * 60 + seconds}
                except (OSError, subprocess.TimeoutExpired):
                    pass
        if info:
            _VIDEO_PROBE[cache_key] = info
    info = _VIDEO_PROBE.get(cache_key, {})
    return bool(info.get('vcodec') and info.get('dur', 0) + 1.1 / fps >= duration)


def appdata():
    return os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.config')


# ================================================================ job queues (one per app, jobs run one by one)
class JobQ:
    def __init__(self, name):
        self.name, self.jobs, self.lock, self.cv = name, [], threading.Lock(), threading.Condition()

    def start(self):
        threading.Thread(target=self._run, daemon=True, name='q-' + self.name).start()

    def submit(self, kind, kind_fa, fn, pid='', label=''):
        j = {'id': uuid.uuid4().hex[:8], 'kind': kind, 'kind_fa': kind_fa, 'pid': pid, 'label': label, 'state': 'queued',
             'msg': '', 't': time.time(), 't1': 0, 'pct': None, '_fn': fn}
        with self.lock:
            self.jobs.append(j)
            del self.jobs[:-40]
        with self.cv:
            self.cv.notify()
        return self.pub(j)

    @staticmethod
    def pub(j):
        return {k: v for k, v in j.items() if not k.startswith('_')}

    def list(self):
        with self.lock:
            return [self.pub(j) for j in self.jobs][::-1][:15]

    def busy(self):
        with self.lock:
            return [self.pub(j) for j in self.jobs if j['state'] in ('queued', 'run')]

    def cancel(self):
        n = 0
        with self.lock:
            for j in self.jobs:
                if j['state'] == 'queued':
                    j['state'], j['msg'], n = 'cancel', 'لغو شد', n + 1
                elif j['state'] == 'run' and j.get('_cancel'):
                    j['_cancel'](); n += 1
        return n

    def _run(self):
        while True:
            with self.cv:
                j = None
                while j is None:
                    with self.lock:
                        j = next((x for x in self.jobs if x['state'] == 'queued'), None)
                    if j is None:
                        self.cv.wait(1)
            j['state'] = 'run'
            try:
                res = j['_fn'](j) or {'ok': True}
            except Exception as e:
                X['log'](self.name, 'job failed', j['kind'], repr(e))
                res = {'ok': False, 'msg': 'خطا: %r' % e}
            j['t1'], j['_fn'], j['_cancel'] = time.time(), None, None
            if j['state'] == 'cancel':
                j['msg'], j['pct'] = ERR['cancel'], None
                continue
            j['state'] = 'ok' if res.get('ok') else 'err'
            j['msg'] = res.get('say') if res.get('ok') else (res.get('msg') or ERR.get(res.get('err'), res.get('err') or 'نشد'))
            j['res'] = {k: v for k, v in res.items() if k in ('seq', 'comp', 'out', 'xml', 'aep', 'captions')}
            if j['pid']:
                try:
                    X['inval'](j['pid'])
                    if res.get('ok') and res.get('hist'):
                        X['PJ'].note(j['pid'], res['hist'])
                except Exception:
                    pass


PRQ, AEQ, RQ = JobQ('premiere'), JobQ('aftereffects'), JobQ('render')
ERR = {
    'nopanel': 'پنل Trilomo Bridge در برنامه باز نیست (یا جواب نمی‌دهد).',
    'timeout': 'برنامه در زمان مقرر جواب نداد. اگر دیالوگی باز است، ببندش.',
    'uxp_api': 'این کار با UXP پریمیر هنوز ممکن نیست؛ پنل CEP را هم باز کن (Window › Extensions (Legacy) › Trilomo Bridge).',
    'notimeline': 'برای این پروژه هنوز خط زمانی نیست: اول در «رندر اپیزود» را بزن (راف‌کات) یا صدا و شات‌ها را بگذار.',
    'novoice': 'فایل صدای این پروژه پیدا نشد.',
    'noaep': 'اول کامپ را در افتر بساز (فایل AEP ذخیره نشده).',
    'noaerender': 'aerender.exe پیدا نشد (کنار AfterFX.exe در Support Files).',
    'nopreset': 'پریست خروجی (EPR) انتخاب نشده.',
    'cancel': 'لغو شد',
}


# ================================================================ Premiere bridge (panels pull over HTTP)
PRB = {'cmds': [], 'beat': {}, 'lock': threading.Lock()}


def pr_alive():
    now = time.time()
    return {k: v for k, v in PRB['beat'].items() if now - v.get('t', 0) < 6}


def pr_hello(b):
    p = b.get('panel') if b.get('panel') in ('uxp', 'cep') else 'cep'
    old = PRB['beat'].get(p) or {}
    PRB['beat'][p] = dict(old, **{k: b.get(k) for k in ('ver', 'app', 'project', 'path', 'seq', 'note') if k in b}, t=time.time())
    return {'ok': True}


def pr_next(panel):
    panel = panel if panel in ('uxp', 'cep') else 'cep'
    PRB['beat'].setdefault(panel, {})['t'] = time.time()
    uxp_up = 'uxp' in pr_alive()
    with PRB['lock']:
        for c in PRB['cmds']:
            if c['state'] == 'queued' and panel not in c['exclude']:
                # UXP is the main panel: while it is open, CEP only takes what UXP handed over (or what waited > 3 s)
                if panel == 'cep' and uxp_up and 'uxp' not in c['exclude'] and time.time() - c['t'] < 3:
                    continue
                c['state'], c['panel'], c['sent'] = 'sent', panel, time.time()
                return {'cmd': {'id': c['id'], 'op': c['op'], 'args': c['args']}}
    return {}


def pr_done(b):
    with PRB['lock']:
        c = next((x for x in PRB['cmds'] if x['id'] == b.get('id')), None)
    if not c:
        return {'ok': False}
    res = b.get('res') if isinstance(b.get('res'), dict) else {'ok': False, 'msg': str(b.get('res'))[:300]}
    if not res.get('ok') and res.get('err') == 'uxp_api' and c['panel'] == 'uxp':
        c['exclude'].append('uxp')                      # hand it to the CEP panel
        if 'cep' in pr_alive():
            c['state'] = 'queued'
            return {'ok': True, 'requeued': True}
    c['res'] = res
    c['state'] = 'done'
    c['ev'].set()
    return {'ok': True}


def pr_send(op, args, timeout=600, prefer=None):
    c = {'id': uuid.uuid4().hex[:10], 'op': op, 'args': args, 'state': 'queued', 'exclude': [], 'panel': None,
         'ev': threading.Event(), 'res': None, 't': time.time()}
    if prefer == 'cep':
        c['exclude'].append('uxp')
    with PRB['lock']:
        PRB['cmds'].append(c)
        del PRB['cmds'][:-30]
    t0, lone = time.time(), None
    while not c['ev'].wait(1):
        if c['state'] == 'queued':
            usable = [p for p in pr_alive() if p not in c['exclude']]
            lone = lone or time.time() if not usable else None
            if lone and time.time() - lone > 12:
                c['state'] = 'done'
                return {'ok': False, 'err': 'uxp_api' if c['exclude'] and pr_alive() else 'nopanel'}
        if time.time() - t0 > timeout:
            c['state'] = 'done'
            return {'ok': False, 'err': 'timeout'}
    return c['res'] or {'ok': False, 'err': 'nopanel'}


def bridge_info():
    """what the panels need to find their own scripts (no reinstall after a Trilomo update)"""
    h = X['here']
    return {'ok': True, 'ver': '0.5', 'pr_lib': os.path.join(h, 'adobe', 'pr', 'trilomo_pr.jsx').replace('\\', '/'),
            'ae_lib': os.path.join(h, 'adobe', 'ae', 'trilomo_ae.jsx').replace('\\', '/'), 'ae_bridge': ae_dir().replace('\\', '/')}


# ================================================================ After Effects bridge (files, like the Lumo panel)
def ae_dir():
    d = os.path.join(appdata(), 'Trilomo', 'bridge', 'ae')
    os.makedirs(d, exist_ok=True)
    return d


def ae_beat():
    p = os.path.join(ae_dir(), 'beat.json')
    m = _mt(p)
    if not m:
        return None
    try:
        with open(p, encoding='utf-8-sig') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    d['age'] = round(time.time() - m, 1)
    d['alive'] = d['age'] < 6
    return d


def ae_send(op, args, timeout=900):
    d = ae_dir()
    seq = '%d%03d' % (int(time.time() * 1000), uuid.uuid4().int % 1000)
    cmd, res = os.path.join(d, 'cmd_%s.json' % seq), os.path.join(d, 'res_%s.json' % seq)
    tmp = cmd + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'seq': seq, 'op': op, 'args': args}, f, ensure_ascii=True)
    os.replace(tmp, cmd)
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.4)
        if os.path.isfile(res):
            time.sleep(0.15)
            try:
                with open(res, encoding='utf-8-sig') as f:
                    r = json.load(f)
            except (OSError, ValueError):
                continue
            for p in (res, cmd):
                try:
                    os.remove(p)
                except OSError:
                    pass
            return r
        b = ae_beat()
        picked = not os.path.isfile(cmd)
        if not picked and (not b or not b['alive']) and time.time() - t0 > 10:
            try:
                os.remove(cmd)
            except OSError:
                pass
            return {'ok': False, 'err': 'nopanel'}
    return {'ok': False, 'err': 'timeout'}


# ================================================================ timeline of a project (shared by Premiere + AE)
def _path_of(url):
    p = urllib.parse.unquote(re.sub(r'^file://(localhost)?', '', url or ''))
    if re.match(r'^/[A-Za-z]:/', p):
        p = p[1:]
    return p.replace('/', os.sep) if X['win'] else p


def _wav_dur(p):
    try:
        import wave
        with wave.open(p) as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        pass
    ff = shutil.which('ffprobe')
    if ff:
        try:
            r = subprocess.run([ff, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=20, creationflags=NOWIN if X['win'] else 0)
            return float(r.stdout.decode().strip())
        except Exception:
            pass
    return 0


def _img_size(p):
    try:
        from PIL import Image
        with Image.open(p) as im:
            return im.size
    except Exception:
        return None


def _srt(p):
    out = []
    try:
        txt = open(p, encoding='utf-8-sig').read()
    except OSError:
        return out
    for blk in re.split(r'\n\s*\n', txt.replace('\r', '')):
        m = re.search(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.*)', blk, re.S)
        if m:
            g = [int(x) for x in m.groups()[:8]]
            out.append({'t': g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0, 'e': g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0,
                        'text': ' '.join(m.group(9).split())})
    return out


def _ref(p, pdir, epd):
    """how the browser can show a file: project-relative, MemeVault-episode-relative, or a Flow image"""
    ap = os.path.abspath(p)
    for base, src in ((pdir, ''), (epd, 'mv')):
        if base and ap.startswith(os.path.abspath(base) + os.sep):
            return {'rel': os.path.relpath(ap, base).replace(os.sep, '/'), 'src': src}
    return {'rel': ap, 'src': 'flow'}


def timeline(pid):
    PJ, PS = X['PJ'], X['PS']
    pj, p = PJ._load(pid)
    sid = (pj.get('links') or {}).get('mv_sid')
    epd = PJ.mv_ep_dir(sid) if sid is not None else ''
    short = (pj.get('format') or 'short') != 'long'
    W, H = (1080, 1920) if short else (1920, 1080)
    tl = {'pid': pid, 'title': pj.get('title') or pid, 'w': W, 'h': H, 'fps': FPS, 'dur': 0, 'source': '', 'shots': [],
          'voice': None, 'sfx': [], 'markers': [], 'captions': '', 'words_srt': '', 'words': [], 'ae_render': None, 'ok': False}
    rc = os.path.join(epd, 'roughcut.xml') if epd else ''
    _, _, _, srcs = PS._sources(pid)
    timing_path = os.path.join(epd, 'shot_timing.json') if epd else ''
    if timing_path and os.path.isfile(timing_path):
        try:
            with open(timing_path, encoding='utf-8') as stream:
                timing = json.load(stream)
            timed_shots = [{'start': float(shot['start']), 'end': float(shot['end']), 'orig': None,
                            'key': 'shot_%02d' % int(shot['n'])} for shot in timing['shots']]
            tl.update(shots=timed_shots, fps=int(timing['fps']), dur=float(timing['duration']), source='timing')
            tl['sfx'] = timing.get('sfx') or []
            tl['markers'] = [{'name': marker['name'], 'comment': marker['comment'], 't': marker['f'] / tl['fps']}
                             for marker in timing.get('markers') or []]
            timed_voice = os.path.join(epd, 'voice_final.wav')
            if os.path.isfile(timed_voice):
                tl['voice'] = timed_voice
        except (ValueError, OSError, TypeError, KeyError) as error:
            X['log']('timeline: shot timing unreadable', repr(error))
    if not tl['shots'] and rc and os.path.isfile(rc):
        try:
            root = ET.parse(rc).getroot()
            seq = root.find('sequence')
            fps = int(seq.findtext('rate/timebase') or FPS)
            tl['fps'] = fps
            tl['dur'] = int(seq.findtext('duration') or 0) / float(fps)
            fmt = seq.find('media/video/format/samplecharacteristics')
            if fmt is not None and fmt.findtext('width'):
                tl['w'], tl['h'] = int(fmt.findtext('width')), int(fmt.findtext('height'))
            files = {}
            for fe in root.iter('file'):
                if fe.findtext('pathurl'):
                    files[fe.get('id')] = _path_of(fe.findtext('pathurl'))
            vt = seq.findall('media/video/track')
            at = seq.findall('media/audio/track')

            def clips(track):
                out = []
                for ci in track.findall('clipitem'):
                    fe = ci.find('file')
                    path = files.get(fe.get('id')) if fe is not None else None
                    out.append({'start': int(ci.findtext('start') or 0) / float(fps), 'end': int(ci.findtext('end') or 0) / float(fps),
                                'path': path, 'name': ci.findtext('name') or '',
                                'dur': int(ci.findtext('duration') or 0) / float(fps)})
                return out
            for c in clips(vt[0]) if vt else []:
                tl['shots'].append({'start': c['start'], 'end': c['end'], 'orig': c['path']})
            if at:
                v = clips(at[0])
                if v and v[0]['path']:
                    tl['voice'] = v[0]['path']
            if len(at) > 1:
                tl['sfx'] = [c for c in clips(at[1]) if c['path']]
            for mk in seq.findall('marker'):
                tl['markers'].append({'name': mk.findtext('name') or '', 'comment': mk.findtext('comment') or '',
                                      't': int(mk.findtext('in') or 0) / float(fps)})
            tl['source'] = 'mv'
        except (ET.ParseError, ValueError, OSError) as e:
            X['log']('timeline: roughcut.xml unreadable', repr(e))
            tl['shots'] = []
    # voice fallback: the project's voice folder, then MemeVault's
    if not tl['voice'] or not os.path.isfile(tl['voice']):
        cands = sorted([f for f in glob.glob(os.path.join(p, '03_voice', '**', '*'), recursive=True) if f.lower().endswith(AUD)], key=_mt)
        if epd:
            cands += [os.path.join(epd, n) for n in ('voice_final.wav',) if os.path.isfile(os.path.join(epd, n))]
            cands += sorted(glob.glob(os.path.join(epd, 'voice_src.*')))
        cands = [c for c in cands if c.lower().endswith(AUD)]
        tl['voice'] = cands[-1] if cands else None
    if not tl['shots']:                                  # no rough cut: the shots evenly over the voice
        keys = [k for k in sorted(srcs, key=lambda k: (0, int(k[5:])) if re.match(r'^shot_\d+$', k) else (1, k))]
        dur = _wav_dur(tl['voice']) if tl['voice'] else 0
        if keys and dur:
            step = dur / len(keys)
            tl['shots'] = [{'start': i * step, 'end': (i + 1) * step, 'orig': srcs[k]['path'], 'key': k} for i, k in enumerate(keys)]
            tl['dur'], tl['source'] = dur, 'even'
    for i, s in enumerate(tl['shots']):
        key = s.get('key') or (PS._key(os.path.splitext(os.path.basename(s['orig'] or ''))[0]) if s.get('orig') else 'shot_%02d' % (i + 1))
        if key.startswith('_missing_'):
            key = 'shot_' + key.split('_')[-1]
        P = PS.paths(p, key)
        best = P['png'] if os.path.isfile(P['png']) else (s.get('orig') if s.get('orig') and os.path.isfile(s['orig']) else
                                                         (srcs.get(key) or {}).get('path'))
        s.update(key=key, n=i + 1, path=best, ps=os.path.isfile(P['png']), missing=not best,
                 subject=P['subject'] if os.path.isfile(P['subject']) else '', plate=P['plate'] if os.path.isfile(P['plate']) else '')
        rig_folder = os.path.join(p, '05_photoshop', 'rig', key)
        scene_path = shot_scene.location(p, key)
        s['scene'] = scene_path if os.path.isfile(scene_path) else ''
        scene_mtime = max((_mt(f) or 0 for f in glob.glob(os.path.join(os.path.dirname(scene_path), '**', '*'), recursive=True)),
                          default=0) if s['scene'] else 0
        s['revision'] = max(scene_mtime, _mt(best) or 0, _mt(s['subject']) or 0, _mt(s['plate']) or 0,
                            _mt(os.path.join(rig_folder, 'rig.json')) or 0,
                            _mt(os.path.join(rig_folder, 'puppet', 'anim.json')) or 0)
        if best:
            s['ref'] = _ref(best, p, epd)
    if epd:
        for n, k in (('captions.srt', 'captions'), ('words.srt', 'words_srt')):
            if os.path.isfile(os.path.join(epd, n)):
                tl[k] = os.path.join(epd, n)
    for n, k in (('captions.srt', 'captions'), ('words.srt', 'words_srt')):     # own SRT in the project wins
        own = sorted(glob.glob(os.path.join(p, '08_premiere', 'srt', '*' + n)), key=_mt)
        if own:
            tl[k] = own[-1]
    if tl['words_srt']:
        tl['words'] = _srt(tl['words_srt'])
    elif tl['captions']:
        tl['words'] = _srt(tl['captions'])
    rend = sorted([f for f in glob.glob(os.path.join(p, '07_ae', 'renders', '*')) if f.lower().endswith(VID)], key=_mt)
    ae_revision = max([_mt(timing_path) or 0, _mt(os.path.join(p, '07_ae', pid.split('_')[0] + '.aep')) or 0]
                      + [shot['revision'] for shot in tl['shots']])
    tl['ae_render'] = next((clip for clip in reversed(rend) if _ready_video(clip, tl['dur'], ae_revision, tl['fps'])), None)
    if not tl['dur'] and tl['shots']:
        tl['dur'] = tl['shots'][-1]['end']
    tl['ok'] = bool(tl['shots'] and tl['voice'])
    try:                                                  # 1.2: the timed Audio Library music of the native edit
        import music as MU
        tl['music'] = MU.edl_segs_for(p)
    except Exception as e:
        X['log']('timeline: music', repr(e))
        tl['music'] = []
    tl['hands'], tl['lumo_pos'], tl['lumo_scale'] = [], 'br', 0.5     # 1.3.5: the Narrator's hand of the native edit
    try:
        e = json.load(open(os.path.join(p, '08_premiere', 'native', 'cut.json'), encoding='utf-8'))
        if (e.get('hand') or {}).get('on', True):
            tl['hands'] = [q for q in (e.get('hand') or {}).get('cues') or [] if isinstance(q, dict) and q.get('v')]
        tl['lumo_pos'] = (e.get('lumo') or {}).get('pos') or 'br'
        tl['lumo_scale'] = float((e.get('lumo') or {}).get('scale') or 0.5)
    except (OSError, ValueError):
        pass
    return tl, p


def hand_clips_for(tl, p):
    """1.3.5: one ready alpha clip per hand cue (made when missing) -> [{'path','start','end','pose'}]"""
    if not tl.get('hands'):
        return []
    try:
        import hand as HAND, native as NV
        ff = NV.ffmpeg() if NV.X else HAND.ffmpeg_bin()
        if not ff:
            return []
        return HAND.project_clips(tl['hands'], os.path.join(p, '08_premiere', 'hand'), tl['w'], tl['h'], tl['fps'], ff,
                                  tl.get('lumo_pos') or 'br', tl.get('lumo_scale') or 0.5)
    except Exception as e:
        X['log']('hand clips', repr(e))
        return []


def tl_public(tl):
    pub = {k: tl[k] for k in ('w', 'h', 'fps', 'dur', 'source', 'ok', 'title')}
    pub['shots'] = [{k: s.get(k) for k in ('n', 'key', 'start', 'end', 'ps', 'missing', 'ref')} | {'cut': bool(s.get('subject') and s.get('plate')), 'animated': bool(s.get('live_clip'))}
                    for s in tl['shots']]
    pub['voice'] = os.path.basename(tl['voice']) if tl['voice'] else ''
    pub['sfx'] = [{'start': s['start'], 'end': s['end'], 'name': s['name']} for s in tl['sfx']]
    pub['words'] = len(tl['words'])
    pub['word_t'] = [round(w['t'], 2) for w in tl['words']][:600]
    pub['captions'] = bool(tl['captions'])
    pub['words_srt'] = bool(tl['words_srt'])
    pub['ae_render'] = os.path.basename(tl['ae_render']) if tl['ae_render'] else ''
    pub['markers'] = [m for m in tl['markers'] if m['comment'] != 'caption'][:30]
    pub['music'] = [{'t': s.get('t'), 'end': s.get('end'), 'title': s.get('title'), 'artist': s.get('artist')} for s in tl.get('music') or []]
    return pub


# ================================================================ Premiere: XML from the timeline
def _x(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def pathurl(p):
    p = os.path.abspath(p).replace('\\', '/')
    if re.match(r'^[A-Za-z]:/', p):
        return 'file://localhost/' + urllib.parse.quote(p, safe='/:')
    return 'file://localhost' + urllib.parse.quote(p, safe='/')


def pr_xml(tl, name, visuals='animated', sfx=True):
    if visuals == 'ae' and not tl.get('ae_render'):
        raise ValueError('AE_RENDER_NOT_READY')
    fps, W, H = tl['fps'], tl['w'], tl['h']
    rate = '<rate><timebase>%d</timebase><ntsc>FALSE</ntsc></rate>' % fps
    F = lambda s: int(round(s * fps))
    total = F(tl['dur'])
    fid = [0]

    def file_el(path, kind, dur_f=None, w=None, h=None, ch=1):
        fid[0] += 1
        med = ('<video><samplecharacteristics><width>%s</width><height>%s</height></samplecharacteristics></video>' % (w, h) if kind == 'v' else
               '<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>%d</channelcount></audio>' % ch)
        return ('<file id="tfile-%d"><name>%s</name><pathurl>%s</pathurl>%s' % (fid[0], _x(os.path.basename(path)), _x(pathurl(path)), rate)
                + ('<duration>%d</duration>' % dur_f if dur_f else '') + '<media>%s</media></file>' % med)

    v1 = ''
    if visuals == 'ae' and tl['ae_render']:
        v1 = ('<clipitem id="ae-0"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>0</start><end>%d</end><in>0</in><out>%d</out>'
              % (_x(os.path.basename(tl['ae_render'])), total, rate, total, total) + file_el(tl['ae_render'], 'v', total, W, H) + '</clipitem>')
    else:
        for i, s in enumerate(tl['shots']):
            if not s.get('live_clip'):
                continue
            start, end = F(s['start']), F(s['end'])
            duration = end - start
            if duration > 0:
                v1 += ('<clipitem id="img-%d"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>%d</start><end>%d</end><in>0</in><out>%d</out>'
                       % (i, _x(os.path.basename(s['live_clip'])), duration, rate, start, end, duration) + file_el(s['live_clip'], 'v', duration, W, H) + '</clipitem>')
    vf = F(_wav_dur(tl['voice']) or tl['dur'])
    a1 = ('<clipitem id="voice-0"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>0</start><end>%d</end><in>0</in><out>%d</out>'
          % (_x(os.path.basename(tl['voice'])), vf, rate, min(vf, total) or vf, min(vf, total) or vf) + file_el(tl['voice'], 'a', vf) +
          '<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>')
    a2 = ''
    if sfx:
        for i, s in enumerate(tl['sfx']):
            a, b = F(s['start']), F(s['end'])
            if b - a < 2 or not os.path.isfile(s['path']):
                continue
            df = max(F(s.get('dur') or 0), b - a)
            a2 += ('<clipitem id="sfx-%d"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>%d</start><end>%d</end><in>0</in><out>%d</out>'
                   % (i, _x(s['name']), df, rate, a, b, b - a) + file_el(s['path'], 'a', df, ch=2) +
                   '<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>'
                   '<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>'
                   '<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level</name>'
                   '<valuemin>0</valuemin><valuemax>3.98109</valuemax><value>0.251189</value></parameter></effect></filter></clipitem>')
    mk = ''.join('<marker><name>%s</name><comment>%s</comment><in>%d</in><out>-1</out></marker>' % (_x(m['name']), _x(m['comment']), F(m['t']))
                 for m in tl['markers'] if m['comment'] != 'caption')
    a3 = a4 = ''
    if tl.get('music'):                                   # 1.2: music on A3/A4 (alternating, so crossfades overlap) + a marker per track
        import music as MU
        a3, a4, mmk = MU.pr_tracks(tl['music'], fps, rate, file_el, _x)
        mk += mmk
    mtr = ('<track>%s</track>' % a3 if a3 else '') + ('<track>%s</track>' % a4 if a4 else '')
    v2 = ''                                              # 1.3.5: V2 = the Narrator's hand (full-frame clips with alpha)
    for i, hc in enumerate(tl.get('hand_clips') or []):
        if not os.path.isfile(hc['path']):
            continue
        a, b = F(hc['start']), F(hc['end'])
        if b - a < 2:
            continue
        v2 += ('<clipitem id="hand-%d"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>%d</start><end>%d</end><in>0</in><out>%d</out>'
               % (i, _x(os.path.basename(hc['path'])), b - a, rate, a, b, b - a) + file_el(hc['path'], 'v', b - a, W, H) +
               '<compositemode>normal</compositemode></clipitem>')
    fmt = ('<format><samplecharacteristics>%s<width>%d</width><height>%d</height><anamorphic>FALSE</anamorphic>'
           '<pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>' % (rate, W, H))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">'
            '<sequence id="trilomo-seq"><name>%s</name><duration>%d</duration>%s' % (_x(name), total, rate) +
            '<timecode>%s<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>' % rate +
            '<media><video>%s<track>%s</track>%s</video>' % (fmt, v1, '<track>%s</track>' % v2 if v2 else '') +
            '<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics></format>'
            '<track>%s</track><track>%s</track>%s</audio></media>%s</sequence></xmeml>\n' % (a1, a2, mtr, mk))


def _versions(p, pid):
    out = []
    for f in glob.glob(os.path.join(p, '08_premiere', 'xml', pid.split('_')[0] + '_v*.xml')):
        m = re.search(r'_v(\d+)\.xml$', f)
        if m:
            out.append({'n': int(m.group(1)), 'name': os.path.basename(f), 'rel': '08_premiere/xml/' + os.path.basename(f), 'mtime': _mt(f)})
    return sorted(out, key=lambda x: -x['n'])


def prproj_path(p, pid):
    return os.path.join(p, '08_premiere', pid.split('_')[0] + '.prproj')


# ================================================================ export presets (EPR) - looked up once
_epr = {'t': 0, 'v': []}


def eprs():
    if time.time() - _epr['t'] < 600:
        return _epr['v']
    found = []
    roots = []
    if X['win']:
        for env in ('ProgramFiles', 'ProgramW6432'):
            if os.environ.get(env):
                roots += glob.glob(os.path.join(os.environ[env], 'Adobe', 'Adobe Media Encoder 20*'))
                roots += glob.glob(os.path.join(os.environ[env], 'Adobe', 'Adobe Premiere Pro 20*'))
        docs = os.path.join(os.path.expanduser('~'), 'Documents', 'Adobe')
        roots += glob.glob(os.path.join(docs, 'Adobe Media Encoder', '*', 'Presets'))
    want = re.compile(r'(match source|youtube|h\.?264|high bitrate)', re.I)
    for r in dict.fromkeys(roots):
        n = 0
        for dp, dn, fn in os.walk(r):
            n += 1
            if n > 4000:
                break
            for f in fn:
                if f.lower().endswith('.epr') and want.search(f):
                    found.append({'name': f[:-4], 'path': os.path.join(dp, f), 'user': 'Presets' in dp})
    seen, out = set(), []
    for x in sorted(found, key=lambda x: (not x['user'], 'match source' not in x['name'].lower(), x['name'])):
        if x['name'] not in seen:
            seen.add(x['name']); out.append(x)
    extra = C('pr_preset', '')
    if extra and os.path.isfile(extra) and extra not in [x['path'] for x in out]:
        out.insert(0, {'name': os.path.basename(extra)[:-4], 'path': extra, 'user': True})
    _epr.update(t=time.time(), v=out[:40])
    return _epr['v']


# ================================================================ After Effects: aerender (background render)
def aerender_exe():
    c = C('aerender_exe', '')
    if c and os.path.isfile(c):
        return c
    return next((path for path in (os.path.join(folder, 'aerender.exe') for folder in ae_support_dirs(
        bool((X['adobe']().get('ae') or {}).get('running')))) if os.path.isfile(path)), '')


def _render(j, aep, comp, out, frames, pid):
    exe = aerender_exe()
    if not exe:
        return {'ok': False, 'err': 'noaerender'}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmpl = C('ae_om_template', 'H.264 - Match Render Settings - 15 Mbps')
    tries = [(tmpl, out), ('Lossless', os.path.splitext(out)[0] + '.avi')]
    last = ''
    for tm, o in tries:
        cmd = [exe, '-project', aep, '-comp', comp, '-output', o, '-OMtemplate', tm, '-sound', 'ON']
        if exe.endswith('.py'):
            cmd = ['python3'] + cmd
        X['log']('aerender:', ' '.join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NOWIN if X['win'] else 0)
        j['_cancel'] = lambda: (proc.kill(), j.__setitem__('state', 'cancel'))
        tail = []
        for raw in iter(proc.stdout.readline, b''):
            line = raw.decode('utf-8', 'replace').strip()
            tail = (tail + [line])[-12:]
            m = re.search(r'PROGRESS:\s+[\d:;]+\s+\((\d+)\)', line)
            if m and frames:
                j['pct'] = min(99, int(int(m.group(1)) * 100 / frames))
                j['msg'] = 'رندر… %d٪' % j['pct']
        proc.wait()
        if j['state'] == 'cancel':
            return {'ok': False, 'err': 'cancel'}
        if proc.returncode == 0 and os.path.isfile(o) and os.path.getsize(o) > 0:
            j['pct'] = 100
            return {'ok': True, 'out': o, 'say': 'رندر تمام شد: %s' % os.path.basename(o), 'hist': '🎞️ رندر افتر: %s' % os.path.basename(o)}
        last = ' | '.join(tail[-4:])
        if not re.search(r'template|output module|unable to find', last, re.I):
            break
    return {'ok': False, 'msg': 'aerender نشد: ' + last[-400:]}


# ================================================================ installer for the panels
_AE_PROCESS = {'until': 0, 'dirs': []}
_AE_PROCESS_LOCK = threading.Lock()


def ae_version(folder):
    match = re.search(r'20\d\d', os.path.basename(os.path.dirname(folder)))
    return match.group() if match else ''


def _running_ae_dirs():
    with _AE_PROCESS_LOCK:
        if time.monotonic() < _AE_PROCESS['until']:
            return _AE_PROCESS['dirs']
        try:
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                 "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Process AfterFX -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3, creationflags=NOWIN)
            folders = [os.path.dirname(path.strip()) for path in result.stdout.decode('utf-8', 'replace').splitlines() if path.strip()]
        except (OSError, subprocess.TimeoutExpired):
            folders = []
        _AE_PROCESS.update(until=time.monotonic() + 15, dirs=folders)
        return folders


def ae_support_dirs(running=False):
    if os.name != 'nt':
        return []
    roots = []
    for env in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432'):
        root = os.environ.get(env)
        if root:
            roots.extend((root, os.path.join(root, 'Adobe')))
    for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        drive = letter + ':\\'
        if os.path.isdir(drive):
            roots.append(os.path.join(drive, 'Adobe'))
            for name in ('Program Files', 'Program Files (x86)'):
                root = os.path.join(drive, name)
                roots.extend((root, os.path.join(root, 'Adobe')))
    found = []
    for root in dict.fromkeys(map(os.path.normcase, roots)):
        found.extend(glob.glob(os.path.join(root, 'Adobe After Effects 20*', 'Support Files')))
    found.sort(key=lambda folder: (ae_version(folder), folder), reverse=True)
    result = {}
    for folder in (_running_ae_dirs() if running else []) + found:
        if '(beta)' not in folder.lower() and os.path.isfile(os.path.join(folder, 'AfterFX.exe')):
            result.setdefault(os.path.normcase(os.path.realpath(folder)), folder)
    return list(result.values())


def _ae_support_dirs():
    return ae_support_dirs(bool((X['adobe']().get('ae') or {}).get('running')))


def _upia():
    base = os.environ.get('CommonProgramFiles') or r'C:\Program Files\Common Files'
    p = os.path.join(base, 'Adobe', 'Adobe Desktop Common', 'RemoteComponents', 'UPI', 'UnifiedPluginInstallerAgent', 'UnifiedPluginInstallerAgent.exe')
    return p if os.path.isfile(p) else ''


def install_state():
    st = {'win': X['win']}
    ext = os.path.join(appdata(), 'Adobe', 'CEP', 'extensions', 'com.trilomo.bridge')
    st['cep'] = os.path.isfile(os.path.join(ext, 'CSXS', 'manifest.xml'))
    st['cep_dir'] = ext
    dbg = []
    if X['win']:
        try:
            import winreg
            for v in range(9, 16):
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Adobe\CSXS.%d' % v) as k:
                        if str(winreg.QueryValueEx(k, 'PlayerDebugMode')[0]) == '1':
                            dbg.append(v)
                except OSError:
                    pass
        except ImportError:
            pass
    st['debug'] = dbg
    st['ccx'] = os.path.isfile(os.path.join(X['here'], 'adobe', 'pr', 'trilomo_bridge.ccx'))
    st['upia'] = bool(_upia())
    st['uxp_dir'] = os.path.join(X['here'], 'adobe', 'pr', 'uxp')
    st['uxp_done'] = bool(C('uxp_installed', False))
    ae = []
    for d in _ae_support_dirs():
        panel_dir = os.path.join(d, 'Scripts', 'ScriptUI Panels')
        loader = os.path.join(panel_dir, 'TrilomoBridge.jsx')
        try:
            with open(os.path.join(panel_dir, 'TrilomoBridge_path.txt'), encoding='utf-8-sig') as stream:
                target = stream.read().strip()
            correct = os.path.isfile(loader) and os.path.samefile(target, X['here'])
        except OSError:
            correct = False
        ae.append({'dir': d, 'ver': ae_version(d), 'ok': correct,
                   'renderer': os.path.isfile(os.path.join(d, 'aerender.exe'))})
    st['ae'] = ae
    return st


def install(what):
    if not X['win']:
        return {'ok': False, 'msg': 'نصب پنل‌ها فقط روی ویندوز'}
    here = X['here']
    rep = []
    if what in ('all', 'cep'):
        dst = os.path.join(appdata(), 'Adobe', 'CEP', 'extensions', 'com.trilomo.bridge')
        try:
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(here, 'adobe', 'pr', 'cep'), dst)
            import winreg
            for v in range(9, 16):
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Adobe\CSXS.%d' % v) as k:
                    winreg.SetValueEx(k, 'PlayerDebugMode', 0, winreg.REG_SZ, '1')
            rep.append('✅ پنل CEP پریمیر نصب شد')
        except Exception as e:
            rep.append('⚠️ پنل CEP: %s' % e)
    if what in ('all', 'uxp'):
        try:
            ccx = os.path.join(here, 'adobe', 'pr', 'trilomo_bridge.ccx')
            src = os.path.join(here, 'adobe', 'pr', 'uxp')
            import zipfile
            with zipfile.ZipFile(ccx, 'w', zipfile.ZIP_DEFLATED) as z:
                for dp, dn, fn in os.walk(src):
                    for f in fn:
                        fp = os.path.join(dp, f)
                        z.write(fp, os.path.relpath(fp, src))
            up = _upia()
            if up:
                r = subprocess.run([up, '/install', ccx], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, creationflags=NOWIN)
                txt = r.stdout.decode('utf-8', 'replace')[-300:]
                if r.returncode == 0:
                    X['save_cfg']({'uxp_installed': True})
                    rep.append('✅ پلاگین UXP پریمیر نصب شد')
                else:
                    rep.append('⚠️ پلاگین UXP با Creative Cloud نصب نشد (%s). از UXP Developer Tool › Add Plugin › %s استفاده کن.' % (txt.strip()[:120], os.path.join(src, 'manifest.json')))
            else:
                rep.append('ℹ️ نصب‌کننده‌ی پلاگین Creative Cloud پیدا نشد؛ UXP Developer Tool › Add Plugin › %s' % os.path.join(src, 'manifest.json'))
        except Exception as e:
            rep.append('⚠️ UXP: %s' % e)
    if what in ('all', 'ae'):
        loader = os.path.join(here, 'adobe', 'ae', 'TrilomoBridge_loader.jsx')
        dirs = _ae_support_dirs()
        if not dirs:
            rep.append('⚠️ افتر افکت پیدا نشد')
        need = []
        for d in dirs:
            pd = os.path.join(d, 'Scripts', 'ScriptUI Panels')
            try:
                os.makedirs(pd, exist_ok=True)
                shutil.copy2(loader, os.path.join(pd, 'TrilomoBridge.jsx'))
                with open(os.path.join(pd, 'TrilomoBridge_path.txt'), 'w', encoding='utf-8') as f:
                    f.write(here)
                rep.append('✅ پنل افتر (%s)' % os.path.basename(os.path.dirname(d)))
            except PermissionError:
                need.append(pd)
            except OSError as e:
                rep.append('⚠️ پنل افتر: %s' % e)
        if need:                                         # Program Files needs admin: one UAC prompt copies everything
            ps1 = os.path.join(X['here'], 'logs', 'install_ae_panel.ps1')
            os.makedirs(os.path.dirname(ps1), exist_ok=True)
            lines = []
            for pd in need:
                lines.append("New-Item -ItemType Directory -Force -Path '%s' | Out-Null" % pd.replace("'", "''"))
                lines.append("Copy-Item -LiteralPath '%s' -Destination '%s' -Force" % (loader.replace("'", "''"), os.path.join(pd, 'TrilomoBridge.jsx').replace("'", "''")))
                lines.append("Set-Content -LiteralPath '%s' -Value '%s' -Encoding UTF8 -NoNewline" % (os.path.join(pd, 'TrilomoBridge_path.txt').replace("'", "''"), here.replace("'", "''")))
            open(ps1, 'w', encoding='utf-8-sig').write('\r\n'.join(lines) + '\r\n')
            try:
                subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command',
                                "Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','\"%s\"'" % ps1],
                               timeout=180, creationflags=NOWIN)
            except Exception as e:
                rep.append('⚠️ اجازه‌ی مدیر (UAC): %s' % e)
            for pd in need:
                ok = os.path.isfile(os.path.join(pd, 'TrilomoBridge.jsx'))
                rep.append(('✅' if ok else '⚠️') + ' پنل افتر در %s%s' % (pd, '' if ok else ' (اجازه‌ی مدیر داده نشد)'))
    state = install_state()
    return {'ok': what != 'ae' or any(item['ok'] for item in state['ae']), 'report': rep, 'state': state}


# ================================================================ page states
def _app(k):
    a = X['adobe']() or {}
    v = a.get(k) or {}
    return {'installed': v.get('installed') or [], 'running': v.get('running'), 'title': v.get('title', '')}


def pr_state(pid):
    out = {'ok': True, 'win': X['win'], 'app': _app('pr'), 'panels': pr_alive(), 'jobs': PRQ.list(), 'busy': len(PRQ.busy()),
           'install': install_state(), 'presets': eprs(), 'pid': pid or '',
           'cfg': {'preset': C('pr_preset', ''), 'mode': C('pr_mode', 'ame'), 'visuals': 'ae' if C('pr_visuals', '') == 'ae' else 'animated',
                   'captions': C('pr_captions', 'words'), 'sfx': bool(C('pr_sfx', True))}}
    if pid:
        try:
            tl, p = timeline(pid)
            out['tl'] = tl_public(premiere_timeline(pid, tl, p))
            out['versions'] = _versions(p, pid)
            pp = prproj_path(p, pid)
            out['prproj'] = {'path': pp, 'exists': os.path.isfile(pp)}
            out['exports'] = [{'name': os.path.basename(f), 'rel': '10_export/' + os.path.basename(f), 'mtime': _mt(f), 'size': os.path.getsize(f)}
                              for f in sorted(glob.glob(os.path.join(p, '10_export', '*')), key=lambda f: -(_mt(f) or 0)) if f.lower().endswith(VID)]
        except (FileNotFoundError, ValueError):
            out['pid'] = ''
    return out


def ae_state(pid):
    b = ae_beat()
    a = X['adobe']() or {}
    out = {'ok': True, 'win': X['win'], 'app': _app('ae'), 'panel': b, 'mascot_panel': (a.get('ae') or {}).get('mascot_panel'),
           'jobs': AEQ.list(), 'renders_q': RQ.list(), 'busy': len(AEQ.busy()) + len(RQ.busy()), 'install': install_state(),
           'aerender': bool(aerender_exe()), 'pid': pid or '',
           'cfg': {'moves': C('ae_moves', 'auto'), 'parallax': bool(C('ae_parallax', True)), 'captions': bool(C('ae_captions', True)),
                   'voice': bool(C('ae_voice', True)), 'font': C('ae_font', 'Impact'), 'size': int(C('ae_size', 0) or 0),
                   'color': C('ae_color', '#FFFFFF'), 'stroke': C('ae_stroke', '#000000'), 'stroke_px': int(C('ae_stroke_px', 12)),
                   'pos': float(C('ae_pos', 0)), 'template': C('ae_om_template', 'H.264 - Match Render Settings - 15 Mbps')},
           'moves_map': {}}
    if pid:
        try:
            tl, p = timeline(pid)
            out['tl'] = tl_public(tl)
            aep = os.path.join(p, '07_ae', pid.split('_')[0] + '.aep')
            out['aep'] = {'path': aep, 'exists': os.path.isfile(aep), 'mtime': _mt(aep)}
            out['last_comp'] = (X['PJ']._load(pid)[0].get('ae') or {}).get('comp', '')
            out['moves_map'] = (X['PJ']._load(pid)[0].get('ae') or {}).get('moves', {})
            out['renders'] = [{'name': os.path.basename(f), 'rel': '07_ae/renders/' + os.path.basename(f), 'mtime': _mt(f), 'size': os.path.getsize(f)}
                              for f in sorted(glob.glob(os.path.join(p, '07_ae', 'renders', '*')), key=lambda f: -(_mt(f) or 0)) if f.lower().endswith(VID)]
        except (FileNotFoundError, ValueError):
            out['pid'] = ''
    return out


def _proj_set(pid, key, val):
    PJ = X['PJ']
    with PJ.LOCK:
        pj, p = PJ._load(pid)
        pj.setdefault(key, {}).update(val)
        PJ._save(pj, p)


# ================================================================ commands
def do(app, b):
    act, pid = b.get('act'), b.get('id') or ''
    if act == 'install':
        return install(b.get('what') or 'all')
    if act == 'cancel':
        return {'ok': True, 'n': (PRQ if app == 'pr' else AEQ).cancel() + (RQ.cancel() if app == 'ae' else 0)}
    if act == 'cfg':
        pre = 'pr_' if app == 'pr' else 'ae_'
        allow = {'pr': ('preset', 'mode', 'visuals', 'captions', 'sfx'),
                 'ae': ('moves', 'parallax', 'captions', 'voice', 'font', 'size', 'color', 'stroke', 'stroke_px', 'pos', 'om_template')}[app]
        X['save_cfg']({pre + k: v for k, v in (b.get('cfg') or {}).items() if k in allow})
        if app == 'pr' and 'preset' in (b.get('cfg') or {}):
            _epr['t'] = 0
        return {'ok': True}
    if app == 'pr':
        return _pr_do(act, pid, b)
    return _ae_do(act, pid, b)


def premiere_timeline(pid, timeline_data, project, visuals='animated'):
    import cut
    import native
    edl, _ = cut.load(pid, seed_if_missing=False)
    if not edl:
        return {**timeline_data, 'shots': [{**shot, 'live_clip': ''} for shot in timeline_data['shots']]}
    fps = int(edl.get('fps') or 30)
    sources = {shot['key']: shot for shot in timeline_data['shots']}
    shots = [dict(sources.get(shot['key'], {}), **shot) for shot in native.animation_clips(pid, project, edl)]
    shots = [dict(shot, n=index + 1, missing=not shot['live_clip'],
                  start=shot['frame_start'] / fps, end=shot['frame_end'] / fps)
             for index, shot in enumerate(shots)]
    if not shots:
        shots = [{**shot, 'live_clip': ''} for shot in timeline_data['shots']]
    if visuals == 'ae':
        return {**timeline_data, 'shots': shots}
    return {**timeline_data, 'shots': shots, 'dur': edl['dur'], 'fps': fps, 'w': edl['w'], 'h': edl['h']}


def premiere_problem(tl, visuals):
    if visuals == 'ae':
        if not tl.get('ae_render'):
            return 'رندر افترافکت هنوز آماده نیست؛ منبع سکانس تغییر نکرد.'
    else:
        missing = [str(shot.get('segment') or shot['key']) for shot in tl['shots'] if not shot.get('live_clip')]
        if missing or not tl['shots']:
            return 'رندر انیمیشن آماده نیست: ' + ('، '.join(missing) or 'شاتی برای تدوین وجود ندارد.')
    return ''


def premiere_revision(tl, visuals):
    def asset(path):
        return [path, _mt(path)] if path else None
    media = (asset(tl.get('ae_render')) if visuals == 'ae' else
             [[shot.get('token'), asset(shot.get('live_clip'))] for shot in tl['shots']])
    data = [visuals, tl['fps'], tl['w'], tl['h'], tl['dur'], media, asset(tl.get('voice')),
            asset(tl.get('captions')), asset(tl.get('words_srt'))]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _pr_do(act, pid, b):
    if act == 'ping':
        return {'ok': True, 'job': PRQ.submit('ping', 'اتصال', lambda j: _say(pr_send('ping', {}, 30), 'پریمیر وصل است'))}
    try:
        tl, p = timeline(pid)
    except (FileNotFoundError, ValueError):
        return {'ok': False, 'msg': 'پروژه پیدا نشد'}
    code = pid.split('_')[0]
    if act in ('build', 'xml', 'export'):
        if act == 'export':
            project, _ = X['PJ']._load(pid)
            pr = project.get('pr') or {}
            requested = (pr.get('verified') or {}).get(b.get('seq') or pr.get('latest')) or {}
            visuals = requested.get('visuals', 'animated')
        else:
            visuals = b.get('visuals') or C('pr_visuals', 'animated')
        tl = premiere_timeline(pid, tl, p, visuals)
    if act == 'project':
        pp = prproj_path(p, pid)
        os.makedirs(os.path.dirname(pp), exist_ok=True)
        ex = os.path.isfile(pp)
        return {'ok': True, 'job': PRQ.submit('project', 'پروژه‌ی پریمیر', lambda j: _say(pr_send('project', {'path': pp}, 120, prefer=None),
                                                                                          'پروژه‌ی پریمیر %s' % ('باز شد' if ex else 'ساخته شد'),
                                                                                          None if ex else '🎞️ پروژه‌ی پریمیر ساخته شد'), pid)}
    if act in ('build', 'xml', 'reimport'):
        if act == 'reimport':
            try:
                xmlp = X['PJ']._inside(p, b.get('rel') or '')
            except (ValueError, FileNotFoundError, OSError):
                xmlp = ''
            if not xmlp or not xmlp.lower().endswith('.xml') or not os.path.isfile(xmlp):
                return {'ok': False, 'msg': 'فایل XML پیدا نشد'}
            name = os.path.splitext(os.path.basename(xmlp))[0].replace('_', ' · ', 1)
        else:
            if not tl['ok']:
                return {'ok': False, 'msg': ERR['notimeline']}
            vis = 'ae' if (b.get('visuals') or C('pr_visuals', 'animated')) == 'ae' else 'animated'
            problem = premiere_problem(tl, vis)
            if problem:
                return {'ok': False, 'msg': problem}
            media_revision = premiere_revision(tl, vis)
            capk = b.get('captions') or C('pr_captions', 'words')
            sfx = bool(b.get('sfx', C('pr_sfx', True)))
            X['save_cfg']({'pr_visuals': vis, 'pr_captions': capk, 'pr_sfx': sfx})
            vers = _versions(p, pid)
            n = (vers[0]['n'] + 1) if vers else 1
            name = '%s · v%d' % (code, n)
            xmlp = os.path.join(p, '08_premiere', 'xml', '%s_v%d.xml' % (code, n))
            os.makedirs(os.path.dirname(xmlp), exist_ok=True)
            tl['hand_clips'] = hand_clips_for(tl, p)
            with open(xmlp, 'w', encoding='utf-8') as f:
                f.write(pr_xml(tl, name, vis, sfx))
            X['inval'](pid)
            if act == 'xml':
                return {'ok': True, 'xml': xmlp, 'rel': '08_premiere/xml/' + os.path.basename(xmlp)}
        srt = ''
        if act != 'reimport':
            srt = tl['words_srt'] if capk == 'words' else tl['captions'] if capk == 'lines' else ''
            if capk == 'words' and not srt:
                srt = tl['captions']

        def fn(j, xmlp=xmlp, name=name, srt=srt):
            r = pr_send('build', {'xml': xmlp, 'name': name, 'bin': 'Trilomo · ' + code}, 300)
            if not r.get('ok'):
                return r
            if act != 'reimport' and r.get('sequence_id') and r.get('project_path') and r.get('seq'):
                project, _ = X['PJ']._load(pid)
                sequences = dict((project.get('pr') or {}).get('verified') or {})
                sequences[r['seq']] = {'id': r['sequence_id'], 'path': r['project_path'],
                                       'visuals': vis, 'revision': media_revision}
                _proj_set(pid, 'pr', {'verified': sequences, 'latest': r['seq']})
            msg = 'سکانس «%s» در پریمیر ساخته و باز شد' % (r.get('seq') or name)
            cap = None
            if srt and os.path.isfile(srt):
                j['msg'] = 'زیرنویس…'
                c = pr_send('captions', {'srt': srt, 'seq': r.get('seq') or name, 'bin': 'Trilomo · ' + code}, 120)
                cap = bool(c.get('ok'))
                msg += '؛ زیرنویس ' + ('اضافه شد' if cap else 'اضافه نشد (%s)' % (c.get('msg') or ERR.get(c.get('err'), '')))
            return {'ok': True, 'seq': r.get('seq') or name, 'captions': cap, 'say': msg, 'hist': '🎬 سکانس %s در پریمیر' % name}
        return {'ok': True, 'job': PRQ.submit('build', 'ساخت سکانس', fn, pid, name)}
    if act == 'export':
        project, _ = X['PJ']._load(pid)
        pr = project.get('pr') or {}
        seq = b.get('seq') or pr.get('latest')
        binding = (pr.get('verified') or {}).get(seq)
        if not binding:
            return {'ok': False, 'msg': 'برای این پروژه ابتدا «ساخت سکانس» را بزن؛ سکانس باز به تنهایی قابل تأیید نیست.'}
        selected = binding['visuals']
        problem = premiere_problem(tl, selected)
        if problem:
            return {'ok': False, 'msg': problem}
        if binding['revision'] != premiere_revision(tl, selected):
            return {'ok': False, 'msg': 'رندر یا زمان‌بندی تغییر کرده است؛ سکانس جدید بساز.'}
        preset = b.get('preset') or C('pr_preset', '')
        if not preset or not os.path.isfile(preset):
            return {'ok': False, 'msg': ERR['nopreset']}
        mode = b.get('mode') or C('pr_mode', 'ame')
        X['save_cfg']({'pr_preset': preset, 'pr_mode': mode})
        out = os.path.join(p, '10_export', '%s_final.mp4' % code)
        if os.path.isfile(out):
            out = os.path.join(p, '10_export', '%s_final_%s.mp4' % (code, time.strftime('%m%d-%H%M')))
        return {'ok': True, 'job': PRQ.submit('export', 'خروجی', lambda j: _say(pr_send('export', {'seq': seq, 'sequence_id': binding['id'], 'project_path': binding['path'], 'out': out, 'preset': preset, 'mode': mode}, 3600),
                                                                               ('در صف Media Encoder: ' if mode == 'ame' else 'خروجی ساخته شد: ') + os.path.basename(out),
                                                                               '📦 خروجی پریمیر: %s' % os.path.basename(out)), pid, os.path.basename(out))}
    if act == 'save':
        return {'ok': True, 'job': PRQ.submit('save', 'ذخیره', lambda j: _say(pr_send('save', {}, 60), 'پروژه‌ی پریمیر ذخیره شد'), pid)}
    return {'ok': False, 'msg': 'badact'}


def _say(r, say, hist=None):
    if r.get('ok'):
        r['say'] = say
        if hist:
            r['hist'] = hist
    return r


def _ae_do(act, pid, b):
    if act == 'ping':
        return {'ok': True, 'job': AEQ.submit('ping', 'اتصال', lambda j: _say(ae_send('ping', {}, 30), 'افتر وصل است'))}
    try:
        tl, p = timeline(pid)
    except (FileNotFoundError, ValueError):
        return {'ok': False, 'msg': 'پروژه پیدا نشد'}
    code = pid.split('_')[0]
    aep = os.path.join(p, '07_ae', code + '.aep')
    if act == 'move':                                    # camera move of one shot (saved in project.json)
        _proj_set(pid, 'ae', {'moves': dict((X['PJ']._load(pid)[0].get('ae') or {}).get('moves', {}), **{b['key']: b['move']})})
        return {'ok': True}
    if act == 'build':
        if not tl['ok']:
            return {'ok': False, 'msg': ERR['notimeline']}
        if any(not s.get('path') and not s.get('scene') for s in tl['shots']):
            return {'ok': False, 'msg': 'دارایی تصویری بعضی شات‌ها هنوز آماده نیست.'}
        cfgk = ('moves', 'parallax', 'captions', 'voice', 'font', 'size', 'color', 'stroke', 'stroke_px', 'pos')
        o = {k: b[k] for k in cfgk if k in b}
        X['save_cfg']({'ae_' + k: v for k, v in o.items()})
        st = ae_state('')['cfg']
        st.update(o)
        short = tl['h'] > tl['w']
        mm = (X['PJ']._load(pid)[0].get('ae') or {}).get('moves', {})
        from cut import ctx_of, load as load_edit
        from native import animation_problem, shot_requirements
        storyboard = ctx_of(pid)['board']
        edit, _ = load_edit(pid, seed_if_missing=False)
        edited = {shot['key']: shot for shot in (edit or {}).get('shots', []) if shot.get('key')}
        import live as LIVE
        prepared_plan = LIVE.plan(pid) if LIVE.X and storyboard else {}
        prepared = {shot['key']: shot for shot in prepared_plan.get('shots', [])}
        requirements = shot_requirements(storyboard, prepared)
        shots = []
        for i, s in enumerate(tl['shots']):
            if not s.get('path') and not s.get('scene'):
                return {'ok': False, 'msg': f"{s['key']}: تصویر یا صحنهٔ شات پیدا نشد."}
            required = requirements.get(s['key'], {})
            mv = mm.get(s['key']) or ({'auto': MOVES[i % len(MOVES)], 'zoom': 'in' if i % 2 == 0 else 'out', 'none': 'none'}.get(st['moves'], 'in'))
            shots.append({'key': s['key'], 'path': s['path'], 'start': round(s['start'], 3), 'end': round(s['end'], 3), 'move': mv,
                          'subject': s.get('subject') if st['parallax'] else '', 'plate': s.get('plate') if st['parallax'] else ''})
            if s.get('scene'):
                shots[-1].update(scene=s['scene'], scene_project=p, rig_mt=s['revision'], rig_voice=tl['voice'],
                                 rig_words=tl['words'], rig_talk=True, scene_timing=required.get('duration'))
                grade = edited.get(s['key'], {})
                if grade.get('grade') == 'trilomo':
                    shots[-1].update(grade='trilomo', grade_strength=grade.get('grade_strength'))
                problem = animation_problem(shots[-1], required)
                if not problem and required.get('scene') and LIVE.X:
                    planned = prepared.get(s['key'])
                    if (not planned or (planned.get('sheet_rig') and not LIVE.sheet_current(prepared_plan, planned))
                            or not LIVE.scene_ready(p, planned)):
                        problem = 'رفرنس، پوزها یا لایه‌های صحنه تغییر کرده‌اند؛ لایه‌ها را دوباره بساز'
                if problem:
                    return {'ok': False, 'msg': f"{s['key']}: {problem}"}
                continue
            try:                                         # 1.1: live layers -> a rig precomp with keyframed blinks / brows / mouth
                if LIVE.X and LIVE.C('live_on') and st.get('rig', True):
                    rg = LIVE.ae_rig(p, {'key': s['key'], 'n': i + 1}, tl['w'], tl['h'], tl['words'], tl['voice'], bool(LIVE.C('live_talk')),
                                     s['start'], s['end'], tl['fps'])
                    if rg:
                        shots[-1]['rig'] = rg
            except Exception as e:
                X['log']('ae rig', s.get('key'), repr(e))
            if required.get('scene') or required.get('layers') or (required.get('actor') and not shots[-1].get('rig')):
                return {'ok': False, 'msg': f"{s['key']}: ریگ یا صحنهٔ لایه‌دار هنوز آماده نیست."}
            shots[-1]['requires_actor'] = bool(required.get('actor'))
        words = [{'t': round(w['t'], 3), 'e': round(w['e'], 3), 'text': w['text']} for w in tl['words']] if st['captions'] else []
        args = {'name': '%s motion' % code, 'folder': 'Trilomo · %s' % code, 'w': tl['w'], 'h': tl['h'], 'fps': tl['fps'],
                'dur': round(tl['dur'], 3), 'aep': aep, 'voice': tl['voice'] if st['voice'] else '', 'shots': shots, 'words': words,
                'cap': {'font': st['font'], 'size': st['size'] or (118 if short else 104), 'color': st['color'], 'stroke': st['stroke'],
                        'stroke_px': int(st['stroke_px']), 'pos': st['pos'] or (0.64 if short else 0.84)}}
        try:                                             # 1.3.5: the Narrator's hand as keyframed layers (no animation work)
            import hand as HAND
            old, HAND.CACHE = HAND.CACHE, os.path.join(p, '07_ae', 'hand')       # the turned pictures live with the AE project
            try:
                args['hands'] = HAND.ae_layers(tl.get('hands') or [], tl['w'], tl['h'], tl.get('lumo_pos') or 'br', tl.get('lumo_scale') or 0.5, tl['fps'])
            finally:
                HAND.CACHE = old
        except Exception as e:
            X['log']('ae hands', repr(e))
            args['hands'] = []
        os.makedirs(os.path.dirname(aep), exist_ok=True)

        def fn(j):
            from native import render_shot
            cache = os.path.join(p, '07_ae', 'scene_cache')
            for shot in shots:
                if shot.get('scene'):
                    os.makedirs(cache, exist_ok=True)
                    frames = max(2, round(shot['end'] * tl['fps']) - round(shot['start'] * tl['fps']))
                    scene = shot_scene.Scene(shot['scene'], 32, 32)
                    if scene.data.get('multiplane'):
                        shot['scene_planes'] = [{'role': role, 'path': str(scene.root / name)}
                                                for role, name in [('background', scene.data['plate']),
                                                    *((layer['role'], layer['image']) for layer in scene.data['layers'])]]
                    shot['path'], _ = render_shot(shot, tl['w'], tl['h'], tl['fps'], frames, 'final', cache, j)
                    shot.update(move='none', subject='', plate='', rendered_scene=True)
            r = ae_send('build', args, 900)
            if r.get('ok'):
                _proj_set(pid, 'ae', {'comp': r.get('comp'), 'built': time.time()})
                r['say'] = 'کامپ «%s» در افتر ساخته شد (%d لایه)' % (r.get('comp'), r.get('layers') or 0)
                r['hist'] = '✨ کامپ افتر %s' % r.get('comp')
            return r
        return {'ok': True, 'job': AEQ.submit('build', 'ساخت کامپ', fn, pid, args['name'])}
    if act == 'render':
        aep_revision = _mt(aep) or 0
        comp = b.get('comp') or (X['PJ']._load(pid)[0].get('ae') or {}).get('comp')
        if not os.path.isfile(aep) or not comp:
            return {'ok': False, 'msg': ERR['noaep']}
        if any(s['revision'] > aep_revision for s in tl['shots']):
            return {'ok': False, 'msg': 'دارایی شات‌ها تغییر کرده است؛ کامپ افتر را دوباره بساز.'}
        if not aerender_exe():
            return {'ok': False, 'msg': ERR['noaerender']}
        out = os.path.join(p, '07_ae', 'renders', '%s_motion.mp4' % code)
        if os.path.isfile(out):
            out = os.path.join(p, '07_ae', 'renders', '%s_motion_%s.mp4' % (code, time.strftime('%m%d-%H%M')))
        frames = int(tl['dur'] * tl['fps']) or 1
        return {'ok': True, 'job': RQ.submit('render', 'رندر پس‌زمینه', lambda j: _render(j, aep, comp, out, frames, pid), pid, comp)}
    if act == 'open':
        comp = b.get('comp') or (X['PJ']._load(pid)[0].get('ae') or {}).get('comp')
        return {'ok': True, 'job': AEQ.submit('open', 'باز کردن کامپ', lambda j: _say(ae_send('open', {'aep': aep, 'comp': comp}, 120), 'کامپ باز شد'), pid)}
    return {'ok': False, 'msg': 'badact'}
