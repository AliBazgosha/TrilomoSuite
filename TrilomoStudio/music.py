"""Trilomo 1.2 - background music that fits each video (YouTube Audio Library only).

Source rule (your choice): ONLY tracks from YouTube Studio's Audio Library - the one source YouTube itself calls copyright-safe
(no Content ID claims, monetizable). Tracks come in two ways:
  1. the Audio Library robot (musicbot.py) clicks «Download» in Studio in its own Chrome window and records title, artist,
     genre, mood, licence type and the attribution text (Creative Commons tracks)
  2. files you download yourself and drop in the inbox folder (music/inbox) - the folder means "these are Audio Library files"

Every track is analysed locally (numpy, no internet): tempo + beat grid, key (Camelot), loudness, energy curve, sections, brightness
-> an estimated mood when Studio's tag is missing.

The planner (per video):
  mood map of the story   storyboard purpose / face / beat emotion / the words (Persian + English) - or Gemini when it is on
  segments                Shorts 1-3 tracks (>= 8 s each), long-form one change every ~45-120 s; borders snapped to a pause in
                          the narration or a cut
  track choice            mood + energy + genre of channels like yours (benchmark) + duration, never the tracks of your last
                          videos (YouTube's "template content" rule), then a chain search so neighbours don't clash:
                          Camelot key distance + tempo ratio (x1 / x2 / x0.5) + energy jump
  transitions             crossfade on compatible keys (whole beats), dip (out - breath - in) on a clash, hard hit on a cut
                          with a big mood change; the last track is back-timed so its real ending lands on the video's end
  out                     edl['music']['segs'] (native render, ducked under the voice), Premiere music tracks A3/A4 with level
                          keyframes + a marker per track ("from 0:03 to 0:21"), cue sheet + credits + a licence-proof folder
"""
import os, re, json, time, glob, math, shutil, hashlib, subprocess, threading
import numpy as np

X = {}
LOCK = threading.Lock()
AUD = ('.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac', '.opus', '.wma', '.aif', '.aiff', '.m4b', '.mp2')
MEDIA_SKIP = {'chrome_profile', 'yt_tmp', 'cache', 'node_modules', '__pycache__', '_debug', '_proof', '_orig'}
MOODS = ['dark', 'dramatic', 'calm', 'sad', 'inspirational', 'bright', 'happy', 'funky', 'romantic', 'angry']
MOOD_FA = {'dark': 'تاریک و مرموز', 'dramatic': 'دراماتیک', 'calm': 'آرام', 'sad': 'غمگین', 'inspirational': 'الهام‌بخش',
           'bright': 'روشن', 'happy': 'شاد', 'funky': 'بامزه و ریتمیک', 'romantic': 'عاشقانه', 'angry': 'خشن و پرتنش'}
GENRES = ['cinematic', 'ambient', 'classical', 'dance & electronic', 'hip hop & rap', 'jazz & blues', 'pop', 'rock',
          'country & folk', 'r&b & soul', 'reggae', "children's", 'alternative & punk', 'holiday']
# what storytelling / documentary / entertainment channels use (benchmark 2026-11: 156 videos, mostly cinematic + ambient)
STYLE_GENRES = {'story': {'cinematic': 1.0, 'ambient': 0.8, 'classical': 0.5, 'dance & electronic': 0.35, 'jazz & blues': 0.3, 'pop': 0.2,
                          "children's": 0.25, 'hip hop & rap': 0.15},
                'fun': {"children's": 0.8, 'jazz & blues': 0.7, 'pop': 0.7, 'dance & electronic': 0.6, 'hip hop & rap': 0.5,
                        'cinematic': 0.5, 'country & folk': 0.4, 'reggae': 0.3, 'ambient': 0.3}}
DEF = {'music_on': True, 'music_gain': -20.0, 'music_duck': True, 'music_ai': True, 'music_dirs': [], 'music_avoid_last': 8,
       'music_credit_all': False, 'music_bot_max': 10, 'music_style': 'story'}
# artists known to publish in the YouTube Audio Library (benchmark + well-known catalogue names). Only a hint for files you
# drop yourself; the folder is what says "Audio Library". CC = their tracks usually need the attribution line.
YAL_ARTISTS = {
    'density & time', 'the grey room', 'the grey room / density & time', 'the grey room / golden palms', 'the grey room / clark sims',
    'jimena contreras', 'aaron kenny', 'patrick patrikios', 'jeremy blake', 'bad snacks', 'the soundlings', 'aakash gandhi', 'godmode',
    'elphnt', 'dan bodan', 'brian bolger', 'huma-huma', 'underbelly & ty mayer', 'divkid', 'rod kim', 'kevin macleod', 'chris haugen',
    'nat keefe', 'quincas moreira', 'silent partner', 'audionautix', 'asher fulero', "e's jammy jams", 'dyalla', 'cooper cannell',
    'mini vandals', 'the mini vandals', 'squadda b', 'telecasted', 'wayne jones', 'jesse gallagher', 'joel cummins', 'twin musicom',
    'vans in japan', 'unicorn heads', 'reed mathis', 'biz baz studio', 'sir cubworth', 'craig macarthur', 'cast of characters',
    'bird creek', 'emmit fenn', 'hanu dixit', 'everet almond', 'yung logos', 'tracktribe', 'nico staf', 'rkvc', 'causmic',
    'anno domini beats', 'sarah, the illstrumentalist', 'freedom trail studio', 'topher mohr and alex elena', 'doug maxwell',
    'media right productions', 'text me records / jason farnham', 'jason farnham', 'ryan stasik', 'josh lippi & the overtimers',
    'the soundings', 'aaron lieberman', 'josh kirsch', 'nathan moore', 'kwon', 'futuremono', 'letter box', 'ezra lipp'}
CC_ARTISTS = {'kevin macleod', 'audionautix', 'twin musicom'}


def init(**kw):
    X.update(kw)


def log(*a):
    try:
        X['log']('music', *a)
    except Exception:
        pass


def C(k):
    try:
        v = (X['cfg']() or {}).get(k)
    except Exception:
        v = None
    return DEF.get(k) if v is None else v


def opts():
    return {k: C(k) for k in DEF}


def save_opts(o):
    up = {}
    for k, v in (o or {}).items():
        if k not in DEF:
            continue
        d = DEF[k]
        if isinstance(d, bool):
            up[k] = bool(v)
        elif isinstance(d, float):
            up[k] = max(-40.0, min(-6.0, float(v)))
        elif isinstance(d, int):
            up[k] = max(0, min(50, int(v)))
        elif isinstance(d, list):
            up[k] = list(dict.fromkeys(str(path).strip() for path in v if str(path).strip())) if isinstance(v, list) else d
        else:
            up[k] = str(v)[:40]
    X['save_cfg'](up)
    return {'ok': True, 'opts': opts()}


# ================================================================ library
def lib_dir():
    try:
        base = X['data_home']() or ''
    except Exception:
        base = ''
    if not base:
        base = os.path.join(os.path.expanduser('~'), 'TrilomoData')
    d = os.path.join(base, 'music')
    for s in ('audiolibrary', 'inbox', '_proof', 'collections'):
        os.makedirs(os.path.join(d, s), exist_ok=True)
    return d


def _idx_path():
    return os.path.join(lib_dir(), 'index.json')


def load_index():
    try:
        j = json.load(open(_idx_path(), encoding='utf-8'))
        if isinstance(j, dict) and isinstance(j.get('tracks'), dict):
            return j
    except Exception:
        pass
    return {'v': 1, 'tracks': {}, 'used': []}


def save_index(ix):
    fp = _idx_path()
    tmp = fp + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(ix, f, ensure_ascii=False)
    os.replace(tmp, fp)


def _tid(path):
    try:
        st = os.stat(path)
        k = '%s|%d' % (os.path.basename(path).lower(), st.st_size)
    except OSError:
        k = os.path.basename(path).lower()
    return hashlib.sha1(k.encode('utf-8')).hexdigest()[:12]


def _norm(s):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w&/\' ]+', ' ', str(s or '').lower())).strip()


def parse_name(fn):
    """'Twin Lynches - Density & Time.mp3' -> ('Twin Lynches', 'Density & Time')"""
    b = os.path.splitext(os.path.basename(fn))[0]
    b = re.sub(r'\s*\(\d+\)$', '', b).replace('_', ' ').strip()
    if ' - ' in b:
        t, a = b.rsplit(' - ', 1)
        return t.strip(), a.strip()
    return b, ''


def folders():
    d = lib_dir()
    out = [('robot', os.path.join(d, 'audiolibrary')), ('inbox', os.path.join(d, 'inbox')), ('collection', os.path.join(d, 'collections'))]
    for f in C('music_dirs') or []:
        if f and os.path.isdir(f):
            out.append(('folder', f))
    out.append(('folder', d))
    return out


def music_files():
    known = set()
    managed = os.path.normcase(lib_dir())
    for source, root in folders():
        root = os.path.abspath(root)
        for directory, dirs, files in os.walk(root):
            skip = MEDIA_SKIP
            if os.path.normcase(directory) == managed:
                skip = skip | {'audiolibrary', 'inbox', 'collections'}
            dirs[:] = sorted(name for name in dirs if not name.startswith('.') and name.casefold() not in skip)
            for name in sorted(files):
                if name.startswith('.') or not name.lower().endswith(AUD):
                    continue
                path = os.path.join(directory, name)
                key = os.path.normcase(os.path.realpath(path))
                if key not in known and os.path.isfile(path):
                    known.add(key)
                    yield source, path


def ffmpeg():
    N = X.get('NATIVE')
    if N:
        try:
            f = N.ffmpeg()
            if f:
                return f
        except Exception:
            pass
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which('ffmpeg') or ''


def _cf():
    return 0x08000000 if os.name == 'nt' else 0


def decode(path, sr=22050, limit=None):
    ff = ffmpeg()
    if not ff:
        raise RuntimeError('ffmpeg پیدا نشد')
    cmd = [ff, '-hide_banner', '-nostdin', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr)]
    if limit:
        cmd += ['-t', '%.1f' % limit]
    cmd += ['-f', 'f32le', '-']
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, creationflags=_cf())
    a = np.frombuffer(r.stdout, dtype=np.float32)
    if not a.size:
        raise RuntimeError('فایل صوتی خوانده نشد: ' + (r.stderr.decode('utf-8', 'replace')[-200:] or os.path.basename(path)))
    return a


# ---------------------------------------------------------------- analysis (numpy only)
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
PC = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def camelot(pc, mode):
    """C major = 8B, A minor = 8A"""
    base = pc if mode == 'major' else (pc + 3) % 12
    n = (base * 7 + 8) % 12
    return '%d%s' % (n or 12, 'B' if mode == 'major' else 'A')


def cam_dist(a, b):
    """0 same, 1 neighbour / relative, 2+ clash"""
    if not a or not b:
        return 1
    try:
        na, la, nb, lb = int(a[:-1]), a[-1], int(b[:-1]), b[-1]
    except ValueError:
        return 1
    d = min((na - nb) % 12, (nb - na) % 12)
    if la == lb:
        return d
    return 1 if d == 0 else d + 1


def tempo_clash(b1, b2):
    """0 = same feel; ratio closest to 1 among x1, x2, x0.5 -> |log2|"""
    if not b1 or not b2:
        return 0.15
    r = min((abs(math.log2(b1 * m / b2)) for m in (1, 2, 0.5)))
    return min(1.0, r / 0.25)


def _frames(a, n=2048, hop=512):
    if a.size < n:
        a = np.pad(a, (0, n - a.size))
    k = 1 + (a.size - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(k)[:, None]
    return a[idx] * np.hanning(n)[None, :].astype(np.float32)


def analyse(path, sr=22050):
    """-> dict: dur, bpm, beat0, key, mode, camelot, key_conf, rms_db, energy (0..1), curve (per 0.5 s), sections, intro, bright, perc, mood scores"""
    full = decode(path, sr)
    dur = full.size / float(sr)
    hop_e = sr // 2
    nseg = max(1, full.size // hop_e)
    rms = np.sqrt(np.mean(full[:nseg * hop_e].reshape(nseg, hop_e) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    gate = db > (db.max() - 30)
    rms_db = float(np.mean(db[gate])) if gate.any() else float(db.mean())
    curve = np.clip((db + 50) / 44.0, 0, 1)                    # -50 dB -> 0, -6 dB -> 1 (absolute, comparable between tracks)
    # spectral part on (at most) 150 s from the loud middle
    seg = full
    if dur > 160:
        s0 = int(min(dur * 0.15, dur - 150) * sr)
        seg = full[s0:s0 + 150 * sr]
    else:
        s0 = 0
    fr = _frames(seg)
    S = np.abs(np.fft.rfft(fr, axis=1)).astype(np.float32)
    freqs = np.fft.rfftfreq(2048, 1.0 / sr)
    fps = sr / 512.0
    L = np.log1p(S * 10)
    flux = np.maximum(0, np.diff(L, axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    flux = flux - np.convolve(flux, np.ones(16) / 16, mode='same')
    flux = np.maximum(flux, 0)
    bpm, beat0, conf_t = 0.0, 0.0, 0.0
    if flux.size > fps * 6 and flux.std() > 0:
        f0 = (flux - flux.mean()) / (flux.std() + 1e-9)
        ac = np.correlate(f0, f0, mode='full')[f0.size - 1:]
        lags = np.arange(ac.size)
        lo, hi = int(fps * 60 / 200), int(fps * 60 / 55)
        hi = min(hi, ac.size - 1)
        if hi > lo + 2:
            cand = lags[lo:hi]
            bp = 60 * fps / cand
            prior = np.exp(-0.5 * (np.log2(bp / 110.0) / 0.9) ** 2)
            sc = ac[lo:hi] / (ac[0] + 1e-9) * prior
            j = int(np.argmax(sc))
            lag = cand[j]
            # sub-frame refinement (parabola)
            if 0 < j < sc.size - 1:
                y0, y1, y2 = sc[j - 1], sc[j], sc[j + 1]
                den = (y0 - 2 * y1 + y2)
                lag = lag + (0.5 * (y0 - y2) / den if den else 0)
            bpm = 60 * fps / lag
            conf_t = float(max(0, sc[j]))
            P = lag
            best, b0 = -1, 0
            for ph in np.linspace(0, P, int(max(4, P)), endpoint=False):
                pos = (ph + P * np.arange(int((flux.size - ph) / P))).astype(int)
                v = flux[pos].sum() if pos.size else 0
                if v > best:
                    best, b0 = v, ph
            beat0 = (b0 / fps + s0 / float(sr)) % (60.0 / bpm) if bpm else 0
    # chroma -> key
    fk = _frames(seg[:sr * 90], 4096, 2048)               # 5.4 Hz bins: semitones resolved from ~90 Hz up
    Sk = np.abs(np.fft.rfft(fk, axis=1)) ** 2
    fqk = np.fft.rfftfreq(4096, 1.0 / sr)
    m = (fqk > 90) & (fqk < 2500)
    pcs = (np.round(12 * np.log2(fqk[m] / 440.0)) + 9) % 12
    chroma = np.zeros(12)
    E = Sk[:, m].mean(axis=0)
    for i in range(12):
        chroma[i] = E[pcs == i].sum()
    chroma = chroma / (chroma.sum() + 1e-12)
    fb_ = _frames(seg[:sr * 90], 8192, 4096)              # the bass (long window) says which of two relative keys is home
    Sb = np.abs(np.fft.rfft(fb_, axis=1)) ** 2
    fqb = np.fft.rfftfreq(8192, 1.0 / sr)
    mb = (fqb > 70) & (fqb < 250)                         # above the kick drum
    pcb = (np.round(12 * np.log2(fqb[mb] / 440.0)) + 9) % 12
    Eb = Sb[:, mb].mean(axis=0)
    bass = np.array([Eb[pcb == i].sum() for i in range(12)])
    bass = bass / (bass.max() + 1e-12)
    best = (-2, 0, 'major')
    scores = []
    for pc in range(12):
        for prof, mode in ((MAJ, 'major'), (MIN, 'minor')):
            r = float(np.corrcoef(np.roll(prof, pc), chroma)[0, 1]) + 0.08 * float(bass[pc])
            scores.append(r)
            if r > best[0]:
                best = (r, pc, mode)
    ss = sorted(scores, reverse=True)
    key_conf = float(max(0.0, min(1.0, (ss[0] - ss[1]) * 8 + max(0, ss[0]) * 0.5)))
    _, pc, mode = best
    cent = float((S.mean(axis=0) * freqs).sum() / (S.mean(axis=0).sum() + 1e-9))
    bright = float(np.clip((cent - 900) / 2600.0, 0, 1))
    onsets = flux > (flux.mean() + 1.5 * flux.std())
    perc = float(np.clip(onsets.mean() * 9, 0, 1))
    # sections: changes of the smoothed energy (4 s), snapped to bars when the beat grid is known
    sm = np.convolve(curve, np.ones(8) / 8, mode='same')
    d = np.abs(np.diff(sm))
    cand = [i for i in range(4, d.size - 4) if d[i] == d[max(0, i - 6):i + 7].max() and d[i] > 0.05]
    bar = 4 * 60.0 / bpm if bpm else 0
    secs = [0.0]
    for i in cand:
        t = i * 0.5
        if bar:
            t = beat0 + round((t - beat0) / bar) * bar
        if t - secs[-1] >= 6 and t < dur - 4:
            secs.append(round(float(t), 2))
    loud = np.median(curve[curve > np.percentile(curve, 40)]) if curve.size > 4 else curve.mean()
    intro = 0.0
    for i, v in enumerate(sm):
        if v >= loud * 0.8:
            intro = i * 0.5
            break
    energy = float(np.clip(np.mean(curve[gate]) if gate.any() else curve.mean(), 0, 1))
    dyn = float(np.percentile(curve, 90) - np.percentile(curve, 20)) if curve.size > 4 else 0.0
    a = {'dur': round(dur, 2), 'bpm': round(bpm, 1) if bpm else 0, 'beat0': round(beat0, 3), 'tempo_conf': round(conf_t, 2),
         'key': PC[pc] + ('m' if mode == 'minor' else ''), 'mode': mode, 'camelot': camelot(pc, mode), 'key_conf': round(key_conf, 2),
         'rms_db': round(rms_db, 1), 'energy': round(energy, 3), 'dyn': round(dyn, 3), 'bright': round(bright, 3), 'perc': round(perc, 3),
         'curve': [round(float(x), 2) for x in curve[:2400]], 'sections': secs[:40], 'intro': round(intro, 1), 'v': 2}
    a['mood_est'] = mood_from_audio(a)
    return a


def mood_from_audio(a):
    """rough mood scores from the sound alone (Studio's own mood tag wins when present)"""
    minor = 1.0 if a.get('mode') == 'minor' else 0.0
    e, b, p, dyn = a.get('energy', 0.5), a.get('bright', 0.5), a.get('perc', 0.3), a.get('dyn', 0.2)
    t = a.get('bpm') or 100
    fast = float(np.clip((t - 90) / 50.0, 0, 1))
    slow = 1 - fast
    s = {'dark': 0.55 * minor + 0.35 * (1 - b) + 0.15 * (1 - abs(e - 0.5) * 2),
         'dramatic': 0.4 * minor + 0.45 * min(1, dyn * 2.5) + 0.25 * e,
         'calm': 0.5 * (1 - e) + 0.3 * (1 - p) + 0.2 * slow,
         'sad': 0.55 * minor + 0.3 * slow + 0.25 * (1 - e),
         'inspirational': 0.45 * (1 - minor) + 0.35 * min(1, dyn * 2) + 0.2 * e,
         'bright': 0.5 * (1 - minor) + 0.4 * b + 0.15 * fast,
         'happy': 0.5 * (1 - minor) + 0.3 * fast + 0.25 * p,
         'funky': 0.55 * p + 0.25 * (1 - abs(t - 105) / 40.0) + 0.2 * (1 - minor),
         'romantic': 0.4 * (1 - p) + 0.3 * slow + 0.2 * (1 - minor) + 0.1 * (1 - e),
         'angry': 0.45 * e + 0.35 * minor + 0.3 * fast}
    mx = max(s.values()) or 1
    return {k: round(max(0.0, v) / mx, 3) for k, v in s.items()}


def mood_vec(tr):
    """track -> mood scores: Studio tags (strong) + the audio estimate (weak)"""
    est = tr.get('mood_est') or (tr.get('a') or {}).get('mood_est') or {}
    tagged = bool(tr.get('moods'))
    v = {m: (0.35 if tagged else 0.7) * float(est.get(m, 0)) for m in MOODS}   # untagged files (inbox) lean on the sound
    for m in tr.get('moods') or []:
        m = str(m).lower()
        if m in v:
            v[m] += 1.0
    return v


def scan(job=None, force=False):
    """index every audio file in the music folders (new / changed ones get analysed)"""
    with LOCK:
        ix = load_index()
        seen = set()
        for kind, d in folders():
            if kind in ('robot', 'collection'):
                _fix_names(d)                      # 1.5.6: a download without .mp3 (GUID / .crdownload name) was never indexed
        found = list(music_files())
        n_new = 0
        for i, (kind, f) in enumerate(found):
            tid = _tid(f)
            seen.add(tid)
            tr = ix['tracks'].get(tid) or {}
            fresh = not tr or tr.get('path') != f
            if fresh:
                t, a = parse_name(f)
                meta = _robot_meta(f)
                if not meta.get('title') and re.fullmatch(r'[0-9a-f\-]{16,}( \(\d+\))?', t.lower()):
                    meta = {**_tags(f), **meta}          # 1.5.6: a GUID-named download: the MP3's own title / artist tags
                tr.update({'id': tid, 'path': f, 'file': os.path.basename(f), 'title': meta.get('title') or tr.get('title') or t,
                           'artist': meta.get('artist') or tr.get('artist') or a, 'added': tr.get('added') or time.time()})
                for k in ('genre', 'moods', 'license', 'attribution', 'studio_dur', 'downloaded', 'proof', 'bpm_tag', 'vocals', 'collection',
                          'source', 'url', 'col_id'):
                    if meta.get(k):
                        tr[k] = meta[k]
            tr['src'] = 'local' if kind == 'folder' else 'yal'
            tr['how'] = kind if kind in ('robot', 'collection') else tr.get('how') or kind
            art = _norm(tr.get('artist'))
            tr['known_artist'] = bool(art and (art in YAL_ARTISTS or any(art.startswith(x) for x in YAL_ARTISTS if len(x) > 6)))
            if not tr.get('license'):
                tr['license'] = 'unknown' if kind == 'folder' else ('cc-by?' if art in CC_ARTISTS else '')
            if force or fresh or (tr.get('a') or {}).get('v') != 2:
                if job is not None:
                    job['msg'] = 'تحلیل «%s» (%d از %d)' % (tr['title'], i + 1, len(found))
                    job['pct'] = int(100 * i / max(1, len(found)))
                try:
                    tr['a'] = analyse(f)
                    n_new += 1
                except Exception as e:
                    tr['err'] = str(e)[:200]
                    log('analyse failed', f, repr(e))
            ix['tracks'][tid] = tr
        for tid in list(ix['tracks']):
            if tid not in seen:
                ix['tracks'].pop(tid)
        save_index(ix)
    if job is not None:
        job['pct'] = 100
        job['msg'] = '✓ %d آهنگ در کتابخانه (%d تازه تحلیل شد)' % (len(ix['tracks']), n_new)
    return {'ok': True, 'tracks': len(ix['tracks']), 'new': n_new}


def _tags(f):
    try:
        r = subprocess.run([ffmpeg(), '-hide_banner', '-nostdin', '-v', 'error', '-i', f, '-f', 'ffmetadata', '-'], capture_output=True, timeout=30,
                           creationflags=_cf())
        kv = dict(ln.split('=', 1) for ln in r.stdout.decode('utf-8', 'replace').splitlines() if '=' in ln and not ln.startswith(';'))
        return {k: v.strip() for k, v in (('title', kv.get('title') or ''), ('artist', kv.get('artist') or '')) if v.strip()}
    except Exception:
        return {}


def _fix_names(d):
    try:
        import musicbot as MB
    except Exception:
        return
    for f in glob.glob(os.path.join(d, '**', '*'), recursive=True):
        if (os.path.isfile(f) and not f.lower().endswith(AUD + ('.json', '.png', '.txt', '.part', '.ytdl', '.webm'))
                and os.sep + '_proof' + os.sep not in f and os.sep + 'yt_tmp' + os.sep not in f):
            try:
                MB.fix_audio_name(f)
            except Exception as e:
                log('fix name', f, repr(e))


def disk_audio():
    """audio files in the music folders right now (to see whether the index is behind)"""
    return sum(1 for _source, _path in music_files())


def _robot_meta(f):
    """the robot writes <file>.json next to each download (title, artist, genre, moods, licence, attribution, date, proof png)"""
    j = f + '.json'
    try:
        return json.load(open(j, encoding='utf-8')) if os.path.isfile(j) else {}
    except Exception:
        return {}


def tracks(ok_only=True):
    ix = load_index()
    out = [t for t in ix['tracks'].values() if not ok_only or (t.get('a') and os.path.isfile(t.get('path') or ''))]
    return out, ix


def needs_credit(tr):
    lic = str(tr.get('license') or '').lower()
    return lic.startswith('cc') or lic == 'credit' or bool(tr.get('attribution'))


def credit_line(tr, edited=True):
    if tr.get('attribution'):
        line = str(tr['attribution']).strip()
    else:
        source = 'Local file' if tr.get('src') == 'local' else 'YouTube Audio Library'
        line = '"%s" by %s - %s%s' % (tr.get('title') or '?', tr.get('artist') or '?', source,
                                       ' (Creative Commons Attribution 4.0)' if needs_credit(tr) else '')
    if edited and needs_credit(tr):
        line += ' - edited for length'
    return line


def lib_public():
    ts, ix = tracks(False)
    used = ix.get('used') or []
    cnt = {}
    for u in used:
        cnt[u.get('item')] = cnt.get(u.get('item'), 0) + 1
    out = []
    for t in sorted(ts, key=lambda t: -(t.get('added') or 0)):
        a = t.get('a') or {}
        mv = mood_vec(t)
        top = sorted(mv, key=lambda m: -mv[m])[:2] if a else []
        out.append({'id': t['id'], 'title': t.get('title'), 'artist': t.get('artist'), 'how': t.get('how'), 'genre': t.get('genre') or '',
                    'moods': t.get('moods') or [], 'mood_guess': top, 'dur': a.get('dur') or t.get('studio_dur'), 'bpm': a.get('bpm'),
                    'key': a.get('key'), 'camelot': a.get('camelot'), 'energy': a.get('energy'), 'license': t.get('license') or '',
                    'credit': needs_credit(t), 'known': t.get('known_artist'), 'used': cnt.get(t['id'], 0), 'err': t.get('err', ''),
                    'file': t.get('file'), 'analysed': bool(a)})
    return out


def set_meta(tid, upd):
    with LOCK:
        ix = load_index()
        tr = ix['tracks'].get(tid)
        if not tr:
            return {'ok': False, 'err': 'notrack'}
        if 'moods' in upd:
            tr['moods'] = [m for m in upd['moods'] if m in MOODS][:3]
        if 'genre' in upd:
            tr['genre'] = str(upd['genre'] or '').lower()[:40]
        if 'license' in upd:
            tr['license'] = {'yal': 'yal', 'cc': 'cc-by', 'free': 'free', 'credit': 'credit'}.get(upd['license'], '')
        if 'attribution' in upd:
            tr['attribution'] = str(upd['attribution'] or '')[:600]
        save_index(ix)
    return {'ok': True}


def forget(tid, delete_file=False):
    with LOCK:
        ix = load_index()
        tr = ix['tracks'].pop(tid, None)
        if tr and delete_file:
            try:
                d = lib_dir()
                if os.path.abspath(tr['path']).startswith(os.path.abspath(d)):
                    os.remove(tr['path'])
                    if os.path.isfile(tr['path'] + '.json'):
                        os.remove(tr['path'] + '.json')
            except OSError:
                pass
        save_index(ix)
    return {'ok': bool(tr)}


def track_path(tid):
    tr = load_index()['tracks'].get(str(tid))
    return tr['path'] if tr and os.path.isfile(tr.get('path') or '') else ''


# ================================================================ benchmark: what channels like yours play
def _seed_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools', 'music_seed.json')


def _bench_path():
    return os.path.join(lib_dir(), 'benchmark.json')


def benchmark():
    """{'tracks': [{song, artist, n}], 'artists': {artist: n}, 'videos', 'with_music', 'at', 'queries'}  (seed + your own scans)"""
    out = {'tracks': [], 'artists': {}, 'videos': 0, 'with_music': 0, 'at': 0, 'queries': []}
    for fp in (_seed_path(), _bench_path()):
        try:
            j = json.load(open(fp, encoding='utf-8'))
        except Exception:
            continue
        out['videos'] += j.get('videos', 0)
        out['with_music'] += j.get('with_music', 0)
        out['at'] = max(out['at'], j.get('at', 0))
        out['queries'] += j.get('queries') or []
        for t in j.get('tracks') or []:
            hit = next((x for x in out['tracks'] if _norm(x['song']) == _norm(t['song']) and _norm(x['artist']) == _norm(t['artist'])), None)
            if hit:
                hit['n'] += t.get('n', 1)
            else:
                out['tracks'].append({'song': t['song'], 'artist': t['artist'], 'n': t.get('n', 1)})
    for t in out['tracks']:
        for a in re.split(r'\s*[/|]\s*', t['artist']):
            k = _norm(a)
            if k:
                out['artists'][k] = out['artists'].get(k, 0) + t['n']
    out['tracks'].sort(key=lambda t: -t['n'])
    return out


def scan_music_cards(video_ids, workers=6):
    """the «Music in this video» cards of YouTube watch pages (public, no login) -> {vid: [{song, artist, album}]}"""
    import urllib.request as U
    import concurrent.futures as F
    H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36',
         'Accept-Language': 'en-US,en;q=0.9', 'Cookie': 'CONSENT=YES+1; SOCS=CAI'}
    op = U.build_opener(U.ProxyHandler({}))
    px = (X.get('proxy') or (lambda: None))()
    if px:
        op = U.build_opener(U.ProxyHandler({'http': px, 'https': px}))

    def one(vid):
        try:
            h = op.open(U.Request('https://www.youtube.com/watch?v=' + vid, headers=H), timeout=20).read().decode('utf-8', 'replace')
        except Exception:
            return vid, None
        m = re.search(r'var ytInitialData\s*=\s*(\{.*?\});</script>', h, re.S)
        if not m:
            return vid, None
        try:
            d = json.loads(m.group(1))
        except ValueError:
            return vid, None
        out = []

        def walk(o):
            if isinstance(o, dict):
                if 'horizontalCardListRenderer' in o:
                    for c in o['horizontalCardListRenderer'].get('cards') or []:
                        v = c.get('videoAttributeViewModel')
                        if v and v.get('title'):
                            out.append({'song': v.get('title'), 'artist': v.get('subtitle') or '', 'album': (v.get('secondarySubtitle') or {}).get('content') or ''})
                for x in o.values():
                    walk(x)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(d)
        return vid, out
    res = {}
    with F.ThreadPoolExecutor(workers) as ex:
        for vid, r in ex.map(one, video_ids):
            res[vid] = r
    return res


def run_benchmark(queries, per=20, job=None):
    """search YouTube for videos like yours (yt-dlp, no login) -> read their music cards -> benchmark.json"""
    try:
        import yt_dlp
    except ImportError:
        return {'ok': False, 'err': 'yt-dlp نصب نیست (سلامت سیستم › نصب پیش‌نیازها)'}
    ids = []
    for i, q in enumerate(queries[:8]):
        if job is not None:
            job['msg'] = 'جستجوی «%s»' % q
            job['pct'] = int(40 * i / max(1, len(queries)))
        try:
            yo = {'quiet': True, 'extract_flat': True, 'skip_download': True, 'noprogress': True}
            px = (X.get('proxy') or (lambda: ''))()
            if px:
                yo['proxy'] = px
            with yt_dlp.YoutubeDL(yo) as y:
                r = y.extract_info('ytsearch%d:%s' % (per, q), download=False) or {}
            ids += [e.get('id') for e in r.get('entries') or [] if e.get('id')]
        except Exception as e:
            log('bench search failed', q, repr(e))
    ids = list(dict.fromkeys(ids))
    if job is not None:
        job['msg'] = 'خواندن کارت موسیقی %d ویدیو…' % len(ids)
        job['pct'] = 50
    res = scan_music_cards(ids)
    cnt = {}
    n = 0
    for v, r in res.items():
        if r:
            n += 1
            for s in r:
                k = (s['song'], s['artist'])
                cnt[k] = cnt.get(k, 0) + 1
    j = {'v': 1, 'at': time.time(), 'queries': queries, 'videos': len(ids), 'with_music': n,
         'tracks': [{'song': k[0], 'artist': k[1], 'n': c} for k, c in sorted(cnt.items(), key=lambda x: -x[1])]}
    old = {}
    try:
        old = json.load(open(_bench_path(), encoding='utf-8'))
    except Exception:
        pass
    if old.get('tracks'):                                # keep the history: add counts
        for t in old['tracks']:
            hit = next((x for x in j['tracks'] if x['song'] == t['song'] and x['artist'] == t['artist']), None)
            if hit:
                hit['n'] += t['n']
            else:
                j['tracks'].append(t)
        j['videos'] += old.get('videos', 0)
        j['with_music'] += old.get('with_music', 0)
        j['queries'] = list(dict.fromkeys((old.get('queries') or []) + queries))[-30:]
    json.dump(j, open(_bench_path(), 'w', encoding='utf-8'), ensure_ascii=False)
    return {'ok': True, 'videos': len(ids), 'with_music': n, 'tracks': len(cnt)}


# ================================================================ the story's mood map
LEX = {   # Persian + English words -> mood
    'dark': r'راز|مرموز|تاریک|ترس|ترسناک|وحشت|جن|ارواح|قتل|جنایت|ناپدید|گمشده|مرگ|شب|سایه|نفرین|کابوس|عجیب|ممنوع|مخفی|'
            r'mystery|myster|dark|creepy|haunt|murder|crime|vanish|missing|death|dead|ghost|curse|secret|forbidden|shadow|nightmare|strange|eerie',
    'dramatic': r'جنگ|نبرد|انفجار|فاجعه|سقوط|ناگهان|اما|ولی|ناگهان|بحران|حمله|خطر|لحظه|تصمیم|شوک|غافلگیر|'
                r'war|battle|explo|disaster|collapse|sudden|crisis|attack|danger|decision|shock|twist|reveal|empire|fall',
    'calm': r'آرام|سکوت|طبیعت|دریا|آسمان|ستاره|خواب|صلح|ساده|آهسته|calm|peace|quiet|nature|ocean|sky|star|sleep|slow|gentle|simple',
    'sad': r'غم|غمگین|اشک|تنها|تنهایی|از دست|فقر|درد|جدایی|خداحافظ|افسوس|sad|tears|cry|alone|lonely|loss|lost|poor|pain|grief|goodbye|regret',
    'inspirational': r'پیروز|موفق|امید|رویا|تلاش|قهرمان|کشف|اختراع|نابغه|تغییر|ساخت|برد|اوج|الهام|'
                     r'victory|win|success|hope|dream|hero|discover|invent|genius|changed the world|built|rise|inspir|achiev|triumph',
    'bright': r'روشن|خورشید|صبح|بهار|زیبا|رنگ|شگفت|جالب|bright|sun|morning|spring|beautiful|colorful|amazing|wonder|interesting|fun fact',
    'happy': r'شاد|خوشحال|جشن|خنده|خندیدن|عروسی|happy|joy|celebrat|party|laugh|smile|wedding|cheer',
    'funky': r'شوخی|بامزه|خنده‌دار|مسخره|عجیب و غریب|دیوانه|کمدی|طنز|میم|لومو|funny|joke|silly|ridiculous|crazy|weird|comedy|meme|absurd|lol',
    'romantic': r'عشق|عاشق|قلب|دوست داشتن|ازدواج|love|romance|heart|kiss|marri|valentine',
    'angry': r'خشم|عصبانی|انتقام|خشونت|فریاد|نفرت|angry|rage|revenge|violence|scream|hate|fury|brutal'}
LEX_RX = {k: re.compile(v, re.I) for k, v in LEX.items()}
FACE_MOOD = {'scared': 'dark', 'afraid': 'dark', 'fear': 'dark', 'shock': 'dramatic', 'surprised': 'dramatic', 'angry': 'angry',
             'sad': 'sad', 'cry': 'sad', 'happy': 'happy', 'smile': 'happy', 'laugh': 'funky', 'smug': 'funky', 'confused': 'funky',
             'love': 'romantic', 'proud': 'inspirational', 'determined': 'inspirational', 'calm': 'calm', 'thinking': 'calm',
             'curious': 'dark', 'suspicious': 'dark', 'excited': 'bright'}
ENERGY = {'dark': 0.42, 'dramatic': 0.72, 'calm': 0.3, 'sad': 0.32, 'inspirational': 0.62, 'bright': 0.6, 'happy': 0.66,
          'funky': 0.62, 'romantic': 0.38, 'angry': 0.82}
MOOD_COMPAT = {   # moods that are fine for each other (planning a segment with a related mood)
    'dark': {'dramatic': 0.6, 'sad': 0.4, 'calm': 0.3, 'angry': 0.4}, 'dramatic': {'dark': 0.6, 'angry': 0.6, 'inspirational': 0.5},
    'calm': {'romantic': 0.5, 'sad': 0.4, 'bright': 0.3, 'dark': 0.25}, 'sad': {'calm': 0.5, 'romantic': 0.4, 'dark': 0.4, 'dramatic': 0.3},
    'inspirational': {'dramatic': 0.5, 'bright': 0.5, 'happy': 0.4}, 'bright': {'happy': 0.7, 'inspirational': 0.5, 'funky': 0.4, 'calm': 0.3},
    'happy': {'bright': 0.7, 'funky': 0.6, 'inspirational': 0.4}, 'funky': {'happy': 0.6, 'bright': 0.4},
    'romantic': {'calm': 0.5, 'sad': 0.4, 'bright': 0.3}, 'angry': {'dramatic': 0.6, 'dark': 0.5}}


def text_moods(txt):
    v = {m: 0.0 for m in MOODS}
    for m, rx in LEX_RX.items():
        v[m] += len(rx.findall(txt or ''))
    return v


def mood_map(edl, c):
    """per shot of the edit -> {t, end, v: mood scores, text}"""
    board = c.get('board') or []
    beats = c.get('beats') or []
    words = (edl.get('cap') or {}).get('words') or []
    base = text_moods((c.get('title') or '') + ' ' + (c.get('script') or '')[:3000])
    tot = sum(base.values()) or 1
    base = {m: 0.6 * v / tot for m, v in base.items()}
    if not any(base.values()):
        base['dark'] = 0.3
        base['calm'] = 0.2
    out = []
    shots = edl.get('shots') or []
    if not shots:
        shots = [{'start': 0, 'end': edl.get('dur') or 30, 'line': c.get('script') or ''}]
    for i, s in enumerate(shots):
        b = board[i] if i < len(board) else {}
        said = ' '.join(w['w'] for w in words if s['start'] <= w['t'] < s['end'])
        txt = ' '.join(str(x or '') for x in (s.get('line'), s.get('note'), said, b.get('purpose_fa'), b.get('caption')))
        v = text_moods(txt)
        face = str(b.get('face_expression') or '').lower()
        for k, m in FACE_MOOD.items():
            if k in face:
                v[m] += 1.0
        for bt in beats:
            ln = str(bt.get('line') or '')
            if ln and ln[:30] and ln[:30] in (s.get('line') or '') + ' ' + str(b.get('line') or ''):
                v = _add(v, text_moods(str(bt.get('emotion') or '') + ' ' + str(bt.get('beat_type') or '')), 1.5)
                em = str(bt.get('emotion') or '').lower()
                for k, m in FACE_MOOD.items():
                    if k in em:
                        v[m] += 1.0
        n = sum(v.values())
        v = {m: (v[m] / n if n else 0) + base[m] for m in MOODS}
        out.append({'t': float(s['start']), 'end': float(s['end']), 'v': v, 'text': txt[:200]})
    return out


def _add(a, b, w=1.0):
    return {m: a.get(m, 0) + w * b.get(m, 0) for m in MOODS}


def _top(v):
    return max(MOODS, key=lambda m: v.get(m, 0))


def segment(mm, dur, fmt):
    """merge shots into music segments: Shorts 1-3 (>= 8 s), long-form one per ~45-120 s"""
    short = fmt != 'long'
    min_len = 8.0 if short else 40.0
    max_n = 3 if short else max(2, int(dur / 75) + 1)
    segs = [{'t': x['t'], 'end': x['end'], 'v': dict(x['v'])} for x in mm if x['end'] > x['t']]
    if not segs:
        return [{'t': 0.0, 'end': dur, 'v': {m: 0 for m in MOODS} | {'dark': 1}}]
    segs[0]['t'] = 0.0
    segs[-1]['end'] = max(segs[-1]['end'], dur)

    def L(s):
        return s['end'] - s['t']

    def dist(a, b):
        ta, tb = _top(a['v']), _top(b['v'])
        if ta == tb:
            return 0.0
        return 1.0 - MOOD_COMPAT.get(ta, {}).get(tb, 0.0)

    while len(segs) > 1:
        short_ones = [i for i, s in enumerate(segs) if L(s) < min_len]
        if not short_ones and len(segs) <= max_n:
            break
        best, bi = 9e9, 0
        for i in range(len(segs) - 1):
            a, b = segs[i], segs[i + 1]
            need = (L(a) < min_len) or (L(b) < min_len)
            c = dist(a, b) * (0.3 if need else 1.0) + (min(L(a), L(b)) / (min_len * 4))
            if short_ones and not need:
                c += 5
            if c < best:
                best, bi = c, i
        a, b = segs[bi], segs[bi + 1]
        la, lb = L(a), L(b)
        a['v'] = {m: (a['v'][m] * la + b['v'][m] * lb) / (la + lb) for m in MOODS}
        a['end'] = b['end']
        segs.pop(bi + 1)
    for s in segs:
        s['mood'] = _top(s['v'])
        s['energy'] = ENERGY[s['mood']]
    # rising energy toward the end of a story (the reveal / punch), never below the start for Shorts
    if len(segs) > 1 and short:
        segs[-1]['energy'] = max(segs[-1]['energy'], segs[0]['energy'] + 0.05)
    return segs


def safe_points(edl):
    """times where a music change sounds natural: pauses in the narration (+ cuts)"""
    words = (edl.get('cap') or {}).get('words') or []
    pts = []
    for a, b in zip(words, words[1:]):
        g = b['t'] - a['e']
        if g >= 0.18:
            pts.append((round((a['e'] + b['t']) / 2, 3), min(1.0, g / 0.6) + (0.4 if re.search(r'[.!?؟…]$', a['w']) else 0)))
    for s in (edl.get('shots') or [])[1:]:
        pts.append((round(s['start'], 3), 0.35))
    return pts


def snap(t, pts, win=2.0):
    best, bt = -1, t
    for p, w in pts:
        if abs(p - t) <= win:
            sc = w - abs(p - t) / win * 0.5
            if sc > best:
                best, bt = sc, p
    return bt


# ================================================================ choose tracks
def _recent_used(pid, n):
    ix = load_index()
    out = []
    for u in reversed(ix.get('used') or []):
        if u.get('pid') == pid:
            continue
        if u.get('pid') not in [x[0] for x in out]:
            out.append((u.get('pid'), set()))
        for x in out:
            if x[0] == u.get('pid'):
                x[1].add(u.get('item'))
        if len(out) > n:
            break
    recent = set()
    for _, s in out[:n]:
        recent |= s
    return recent


def track_score(tr, seg, style, bench, recent, tops):
    a = tr.get('a') or {}
    mv = mood_vec(tr)
    m = seg['mood']
    mood = mv.get(m, 0) + sum(w * mv.get(o, 0) for o, w in MOOD_COMPAT.get(m, {}).items()) * 0.45
    mood = min(1.5, mood)
    en = 1 - min(1, abs((a.get('energy') or 0.5) - seg['energy']) * 1.8)
    g = str(tr.get('genre') or '').lower()
    gen = STYLE_GENRES.get(style, STYLE_GENRES['story']).get(g, 0.35 if not g else 0.1)
    need = seg['end'] - seg['t']
    d = a.get('dur') or 0
    durf = 1.0 if d >= need + 2 else (0.55 if d >= need * 0.6 else 0.25)
    art = _norm(tr.get('artist'))
    bn = 0.0
    if art and bench.get('artists'):
        bn = min(0.25, 0.06 * sum(n for k, n in bench['artists'].items() if k and (k == art or k in art)))
    over = 0.25 if (_norm(tr.get('title')), art) in tops else 0.0
    rec = 1.2 if tr['id'] in recent else 0.0
    voc = 0.4 if str(tr.get('vocals') or '').lower() in ('yes', 'true', 'vocals') else 0.0
    s = 1.6 * mood + 0.7 * en + 0.45 * gen + 0.5 * durf + bn - over - rec - voc
    return round(s, 3), {'mood': round(mood, 2), 'energy': round(en, 2), 'genre': round(gen, 2), 'dur': durf, 'bench': round(bn, 2),
                         'recent': bool(rec), 'overused': bool(over)}


def trans_cost(a, b):
    if not a or not b:
        return 0.0
    aa, bb = a.get('a') or {}, b.get('a') or {}
    kd = cam_dist(aa.get('camelot'), bb.get('camelot'))
    kc = {0: 0.0, 1: 0.05}.get(kd, 0.25 if kd == 2 else 0.6)
    kc *= 0.5 + 0.5 * min(aa.get('key_conf', 0.5), bb.get('key_conf', 0.5))
    tc = tempo_clash(aa.get('bpm'), bb.get('bpm')) * 0.35
    same = 0.5 if a['id'] == b['id'] else 0.0
    coh = -0.05 if _norm(a.get('artist')) and _norm(a.get('artist')) == _norm(b.get('artist')) else 0.0
    return kc + tc + same + coh


def choose(segs, ts, style, bench, recent, K=8):
    """chain search (Viterbi) over the top-K tracks of each segment: best fit + neighbours that don't clash"""
    tops = {(_norm(t['song']), _norm(t['artist'])) for t in (bench.get('tracks') or [])[:5] if t.get('n', 0) >= 3}
    cands = []
    for s in segs:
        sc = sorted(((track_score(t, s, style, bench, recent, tops), t) for t in ts), key=lambda x: -x[0][0])[:K]
        cands.append(sc)
    if not cands or not cands[0]:
        return [None] * len(segs), cands
    V = [{i: (c[0][0], [i]) for i, c in enumerate(cands[0])}]
    for k in range(1, len(segs)):
        row = {}
        for j, cj in enumerate(cands[k]):
            best = None
            for i, (v, path) in V[-1].items():
                prev = cands[k - 1][i][1]
                used = {cands[q][path[q]][1]['id'] for q in range(len(path))}
                rep = 1.5 if cj[1]['id'] in used else 0.0
                val = v + cj[0][0] - 1.2 * trans_cost(prev, cj[1]) - rep
                if best is None or val > best[0]:
                    best = (val, path + [j])
            row[j] = best
        V.append(row)
    end = max(V[-1].values(), key=lambda x: x[0])
    picks = [cands[k][end[1][k]] for k in range(len(segs))]
    return picks, cands


def _bar(a):
    b = a.get('bpm') or 0
    return 4 * 60.0 / b if b else 0


def _beats(a, sec):
    """seconds rounded to whole beats of this track"""
    b = a.get('bpm') or 0
    if not b:
        return sec
    bt = 60.0 / b
    return max(bt, round(sec / bt) * bt)


def entry_point(a, need, energy, first, last):
    """where in the track the segment starts: a section start (bar-aligned) whose energy fits, or back-timed for the last one"""
    d = a.get('dur') or 0
    curve = a.get('curve') or []
    if last and d >= need + 1 and d - need >= 0:
        return round(d - need, 2), 'backtime'
    if first:
        if a.get('intro', 0) > min(6.0, need * 0.25):     # a long quiet intro would sit under the hook: start nearer the music
            t = a['intro'] - 1.0
            bar = _bar(a)
            if bar:
                t = max(0.0, a.get('beat0', 0) + math.floor((t - a.get('beat0', 0)) / bar) * bar)
            if t + need <= d:
                return round(t, 2), 'skip_intro'
        return 0.0, 'start'
    best, bt = 9, 0.0
    for s in a.get('sections') or [0.0]:
        if s + need > d and s > 0:
            continue
        i0 = int(s * 2)
        win = curve[i0:i0 + 16] or [0.5]
        e = sum(win) / len(win)
        c = abs(e - energy)
        if c < best:
            best, bt = c, s
    return round(bt, 2), 'section'


def plan(pid, use_ai=None, job=None, keep_locked=True):
    """-> the music plan for this project (not applied yet)"""
    CUT = X['CUT']
    edl, p = CUT.load(pid)
    c = CUT.ctx_of(pid)
    dur = float(edl.get('dur') or 0) or sum(s['end'] - s['start'] for s in edl.get('shots') or []) or 30.0
    fmt = c.get('fmt') or 'short'
    short = fmt != 'long'
    style = C('music_style') or 'story'
    ts, ix = tracks()
    if not ts and (tracks(False)[0] or disk_audio()):      # 1.5.6: files there but not (yet) indexed / analysed -> do it now
        scan(job)
        ts, ix = tracks()
    bench = benchmark()
    recent = _recent_used(pid, int(C('music_avoid_last') or 8))
    use_ai = C('music_ai') if use_ai is None else use_ai
    if job is not None:
        job['msg'] = 'نقشه‌ی حال‌وهوای داستان…'
    mm = mood_map(edl, c)
    segs, by = None, 'offline'
    if use_ai and X.get('AI') and X['AI'].has_ai():
        try:
            segs = ai_segments(edl, c, mm, dur, fmt)
            by = 'ai'
        except Exception as e:
            log('ai segments failed', repr(e))
            segs = None
    if not segs:
        segs = segment(mm, dur, fmt)
    pts = safe_points(edl)
    for i in range(1, len(segs)):
        t = snap(segs[i]['t'], pts, 2.0 if short else 4.0)
        if segs[i - 1]['t'] + 4 < t < segs[i]['end'] - 4:
            segs[i - 1]['end'] = segs[i]['t'] = t
    old = list((edl.get('music') or {}).get('segs') or [])
    try:
        old += (load_plan(pid) or {}).get('segs') or []
    except Exception:
        pass
    locked = {}
    if keep_locked:
        for o in old:
            if o.get('lock') and o.get('item'):
                for k, s in enumerate(segs):
                    if abs(s['t'] - o['t']) < 1.5:
                        locked[k] = o['item']
    if job is not None:
        job['msg'] = 'انتخاب آهنگ‌ها از %d آهنگ کتابخانه…' % len(ts)
    picks, cands = choose(segs, ts, style, bench, recent) if ts else ([None] * len(segs), [[] for _ in segs])
    byid = {t['id']: t for t in ts}
    for k, tid in locked.items():
        if tid in byid:
            tops = set()
            picks[k] = (track_score(byid[tid], segs[k], style, bench, recent, tops), byid[tid])
    out, missing, notes = [], [], []
    gain0 = float(C('music_gain'))
    for k, s in enumerate(segs):
        pk = picks[k] if k < len(picks) else None
        need = s['end'] - s['t']
        entry = {'t': round(s['t'], 3), 'end': round(s['end'], 3), 'mood': s['mood'], 'energy': round(s['energy'], 2),
                 'why_fa': s.get('why_fa') or 'حال‌وهوای این بخش: %s' % MOOD_FA[s['mood']], 'lock': k in locked}
        weak = (not pk) or pk[0][0] < 0.9
        if weak:
            missing.append(want_query(s, style, need))
        if pk:
            (sc, det), tr = pk
            a = tr['a']
            src_in, how = entry_point(a, need, s['energy'], k == 0, k == len(segs) - 1)
            loop = src_in + need > (a.get('dur') or 0) + 0.05
            entry.update({'item': tr['id'], 'path': tr['path'], 'title': tr.get('title'), 'artist': tr.get('artist'),
                          'license': tr.get('license') or '', 'credit': needs_credit(tr), 'bpm': a.get('bpm'), 'key': a.get('key'),
                          'camelot': a.get('camelot'), 'src_in': src_in, 'entry': how, 'loop': loop, 'score': sc, 'fit': det,
                          'gain': round(max(-34, min(-10, gain0 + (-20.0 - (a.get('rms_db') or -20)) * 0.6)), 1), 'weak': weak,
                          'alts': [{'item': t2['id'], 'title': t2.get('title'), 'artist': t2.get('artist'), 'score': s2[0]}
                                   for s2, t2 in (cands[k] if k < len(cands) else []) if t2['id'] != tr['id']][:5]})
        out.append(entry)
    _transitions(out, dur, short)
    if not ts:
        bad = [t for t in tracks(False)[0] if t.get('err')]
        notes.append(('%d آهنگ در کتابخانه هست ولی هیچ‌کدام خوانده نشد (%s).' % (len(bad), bad[0]['err'][:90])) if bad else
                     'کتابخانه‌ی موسیقی خالی است: از «مجموعه‌های آماده» با یک کلیک آهنگ بگیر، یا ربات Audio Library، یا فایل‌ها را در پوشه‌ی inbox بگذار.')
    elif missing:
        notes.append('برای %d بخش آهنگ مناسبی در کتابخانه نبود؛ فهرست «آهنگ‌هایی که باید گرفت» را ببین.' % len(missing))
    if any(s.get('credit') for s in out):
        notes.append('آهنگ Creative Commons دارد؛ متن Credit خودکار در توضیحات بسته‌ی انتشار می‌آید.')
    pl = {'v': 1, 'pid': pid, 'dur': round(dur, 3), 'fmt': fmt, 'by': by, 'at': time.time(), 'segs': out, 'missing': missing,
          'notes_fa': notes, 'library': len(ts), 'rev': edl.get('rev'), 'shots_sig': _sig(edl)}
    fp = os.path.join(p, '09_audio', 'music', 'plan.json')
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    json.dump(pl, open(fp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return pl


def _sig(edl):
    return hashlib.sha1(json.dumps([round(edl.get('dur') or 0, 1), len(edl.get('shots') or [])]).encode()).hexdigest()[:10]


def _transitions(out, dur, short):
    """fill a (audible start), b (audible end), fi, fo and the kind of each change"""
    for k, s in enumerate(out):
        s.setdefault('trans', 'start' if k == 0 else 'crossfade')
    for k in range(1, len(out)):
        A, B = out[k - 1], out[k]
        if not A.get('item') or not B.get('item'):
            B['trans'] = 'cut'
            continue
        ta = {'id': A['item'], 'artist': A.get('artist'), 'a': {'camelot': A.get('camelot'), 'bpm': A.get('bpm'), 'key_conf': 0.7}}
        tb = {'id': B['item'], 'artist': B.get('artist'), 'a': {'camelot': B.get('camelot'), 'bpm': B.get('bpm'), 'key_conf': 0.7}}
        c = trans_cost(ta, tb)
        ma, mb = A.get('mood'), B.get('mood')
        big = abs(ENERGY.get(ma, .5) - ENERGY.get(mb, .5)) > 0.3 or (ma != mb and mb not in MOOD_COMPAT.get(ma, {}))
        B['clash'] = round(c, 2)
        if c <= 0.3:
            B['trans'] = 'crossfade'
        elif big:
            B['trans'] = 'hit'
        else:
            B['trans'] = 'dip'
    for k, s in enumerate(out):
        if not s.get('item'):
            continue
        a = {'bpm': s.get('bpm')}
        nxt = out[k + 1] if k + 1 < len(out) else None
        fi = 0.0 if k == 0 else {'crossfade': _beats(a, 1.2 if short else 2.5), 'dip': 0.35, 'hit': 0.06, 'cut': 0.06}[s['trans']]
        if nxt is None:
            fo = 1.2 if short else 2.5
            if s.get('entry') == 'backtime':
                fo = 0.4                                 # the track's own ending does the work
        else:
            fo = {'crossfade': _beats(a, 1.2 if short else 2.5), 'dip': 0.45 if short else 0.8, 'hit': 0.25, 'cut': 0.25}[nxt['trans']]
        if s['trans'] == 'crossfade':
            aa = s['t'] - fi / 2
        elif s['trans'] == 'dip':
            aa = s['t'] + 0.25
        else:
            aa = s['t']
        if nxt is None:
            bb = dur
        elif nxt['trans'] == 'crossfade':
            bb = s['end'] + fo / 2
        else:
            bb = s['end']
        aa = max(0.0, aa)
        s.update({'a': round(aa, 3), 'b': round(min(dur, bb), 3), 'fi': round(fi, 3), 'fo': round(fo, 3),
                  'src_at_a': round(max(0.0, s['src_in'] - (s['t'] - aa)), 3)})


def want_query(seg, style, need):
    """what to look for in Studio's Audio Library (also what the robot searches)"""
    m = seg['mood']
    g = 'Cinematic' if style == 'story' and m in ('dark', 'dramatic', 'sad', 'inspirational', 'calm') else \
        'Ambient' if m in ('calm', 'romantic') else "Children's" if (style == 'fun' and m in ('funky', 'happy')) else \
        'Jazz & Blues' if m == 'funky' else 'Pop' if m in ('happy', 'bright') else 'Cinematic'
    mins = max(1, int(math.ceil(need / 60.0)))
    return {'mood': m, 'mood_fa': MOOD_FA[m], 'genre': g, 'min_dur': need, 'energy': seg['energy'],
            'studio': 'Audio Library › Music › Mood: %s · Genre: %s · Duration > %d:00 · (Vocals: off)' % (m.capitalize(), g, mins - 1 if mins > 1 else 0),
            'search': '%s %s' % (m, g.lower())}


def ai_segments(edl, c, mm, dur, fmt):
    """Gemini reads the script + the shot times and returns the music segments (validated; offline map is the fallback)"""
    sh = [{'t': round(x['t'], 1), 'end': round(x['end'], 1), 'text': x['text'][:140]} for x in mm][:80]
    short = fmt != 'long'
    prompt = f"""You are the music supervisor of a narrated YouTube {'Short (9:16)' if short else 'long-form video'} (storytelling / documentary / entertainment).
Split the video into BACKGROUND MUSIC segments. Duration {dur:.1f} s. {'Use 1-3 segments, each >= 8 s.' if short else 'One change every 45-120 s.'}
Change music only where the story really turns (hook -> build-up -> reveal / punchline -> outro). Allowed moods (YouTube Audio Library): {MOODS}.
Energy 0..1 (0.3 = soft bed under narration, 0.8 = intense). Genre from: {GENRES}.
SHOTS (time + what is said / shown): {json.dumps(sh, ensure_ascii=False)[:7000]}
TITLE: {c.get('title')}
Return ONLY JSON: {{"segments":[{{"start":0,"end":12.4,"mood":"dark","energy":0.4,"genre":"cinematic","why_fa":"one short Persian sentence"}}]}}"""
    j = X['AI'].ask(prompt, True, 0.4, 'fast', task='other')  # 1.3.8: small job -> Gemini, never spends GapGPT messages
    raw = j.get('segments') if isinstance(j, dict) else None
    if not raw:
        raise RuntimeError('no segments')
    segs = []
    for s in raw:
        m = str(s.get('mood') or '').lower()
        if m not in MOODS:
            continue
        t, e = float(s.get('start') or 0), float(s.get('end') or 0)
        if e - t < 3:
            continue
        segs.append({'t': max(0.0, t), 'end': min(dur, e), 'mood': m, 'energy': max(0.15, min(0.95, float(s.get('energy') or ENERGY[m]))),
                     'genre': str(s.get('genre') or ''), 'why_fa': str(s.get('why_fa') or '')[:160], 'v': {x: 1.0 if x == m else 0 for x in MOODS}})
    if not segs:
        raise RuntimeError('bad segments')
    segs.sort(key=lambda s: s['t'])
    segs[0]['t'] = 0.0
    for a, b in zip(segs, segs[1:]):
        a['end'] = b['t'] = max(a['t'] + 3, b['t'])
    segs[-1]['end'] = dur
    if short and len(segs) > 3:
        segs = segment([{'t': s['t'], 'end': s['end'], 'v': s['v']} for s in segs], dur, fmt)
    return segs


# ================================================================ apply / replace / outputs
def apply(pid, pl=None, note='🎵 موسیقی زمینه'):
    CUT = X['CUT']
    edl, p = CUT.load(pid)
    if pl is None:
        pl = load_plan(pid) or plan(pid)
    segs = [s for s in pl['segs'] if s.get('item') and s.get('path')]
    mu = edl.setdefault('music', {})
    mu['segs'] = [{k: s.get(k) for k in ('t', 'end', 'a', 'b', 'fi', 'fo', 'src_in', 'src_at_a', 'item', 'path', 'title', 'artist', 'mood', 'energy',
                                          'trans', 'gain', 'loop', 'bpm', 'key', 'camelot', 'license', 'credit', 'lock', 'entry', 'why_fa')} for s in segs]
    mu['path'] = segs[0]['path'] if segs else ''
    mu['item'] = segs[0]['item'] if segs else None
    mu['name'] = ' → '.join(s.get('title') or '' for s in segs)[:120]
    mu['plan_at'] = pl.get('at')
    mu['duck'] = bool(C('music_duck'))
    CUT.save(pid, edl, note=note)
    _mark_used(pid, segs)
    try:
        write_outputs(pid, pl)
    except Exception as e:
        log('music outputs failed', repr(e))
    return {'ok': True, 'segs': len(segs)}


def _mark_used(pid, segs):
    with LOCK:
        ix = load_index()
        used = [u for u in ix.get('used') or [] if u.get('pid') != pid]
        for s in segs:
            used.append({'pid': pid, 'item': s['item'], 'at': time.time()})
        ix['used'] = used[-800:]
        save_index(ix)


def load_plan(pid):
    try:
        pj, p = X['PJ']._load(pid)
        return json.load(open(os.path.join(p, '09_audio', 'music', 'plan.json'), encoding='utf-8'))
    except Exception:
        return None


def replace(pid, k, item):
    """swap the track of segment k (keeps the timing; recomputes the entry point + transitions)"""
    pl = load_plan(pid)
    if not pl or not 0 <= k < len(pl['segs']):
        return {'ok': False, 'err': 'noplan'}
    tr = load_index()['tracks'].get(str(item))
    if not tr or not tr.get('a'):
        return {'ok': False, 'err': 'notrack'}
    s = pl['segs'][k]
    a = tr['a']
    need = s['end'] - s['t']
    src_in, how = entry_point(a, need, s['energy'], k == 0, k == len(pl['segs']) - 1)
    s.update({'item': tr['id'], 'path': tr['path'], 'title': tr.get('title'), 'artist': tr.get('artist'), 'license': tr.get('license') or '',
              'credit': needs_credit(tr), 'bpm': a.get('bpm'), 'key': a.get('key'), 'camelot': a.get('camelot'), 'src_in': src_in, 'entry': how,
              'loop': src_in + need > (a.get('dur') or 0) + 0.05, 'lock': True, 'weak': False,
              'gain': round(max(-34, min(-10, float(C('music_gain')) + (-20.0 - (a.get('rms_db') or -20)) * 0.6)), 1)})
    for x in pl['segs']:
        x.pop('trans', None)
    _transitions(pl['segs'], pl['dur'], pl['fmt'] != 'long')
    pj, p = X['PJ']._load(pid)
    json.dump(pl, open(os.path.join(p, '09_audio', 'music', 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return {'ok': True, 'plan': pl}


def _tc(t):
    t = max(0, t)
    return '%d:%04.1f' % (int(t // 60), t % 60)


def cue_sheet(pl):
    TR = {'start': 'شروع', 'crossfade': 'میکس نرم (crossfade)', 'dip': 'محو و ورود (dip)', 'hit': 'قطع روی کات (hit)', 'cut': 'قطع'}
    lines = ['🎵 Music cue sheet · %s · %s' % (pl.get('pid'), time.strftime('%Y-%m-%d %H:%M')), '']
    for k, s in enumerate(pl['segs']):
        if not s.get('item'):
            lines.append('%d) %s → %s   (no track: %s)' % (k + 1, _tc(s['t']), _tc(s['end']), MOOD_FA.get(s['mood'], s['mood'])))
            continue
        lines.append('%d) %s → %s   «%s» — %s' % (k + 1, _tc(s['t']), _tc(s['end']), s.get('title'), s.get('artist')))
        lines.append('    from the track at %s · %s · %s BPM · key %s (%s) · gain %s dB · in: %s %.2fs · out %.2fs%s' % (
            _tc(s.get('src_in', 0)), MOOD_FA.get(s['mood'], s['mood']), s.get('bpm') or '?', s.get('key') or '?', s.get('camelot') or '?',
            s.get('gain'), TR.get(s.get('trans'), s.get('trans')), s.get('fi', 0), s.get('fo', 0), ' · back-timed to end on the video' if s.get('entry') == 'backtime' else ''))
    return '\n'.join(lines)


def credits_text(segs, all_tracks=None):
    ix = load_index()['tracks']
    out = []
    seen = set()
    for s in segs:
        tr = ix.get(s.get('item')) or {'title': s.get('title'), 'artist': s.get('artist'), 'license': s.get('license')}
        if s.get('item') in seen:
            continue
        seen.add(s.get('item'))
        if needs_credit(tr) or (all_tracks if all_tracks is not None else C('music_credit_all')):
            out.append(credit_line(tr))
    return ('MUSIC:\n' + '\n'.join(out)) if out else ''


def write_outputs(pid, pl):
    """10_export: <code>_music.txt (cue sheet + credits) and music_proof/ (one licence record per track)"""
    pj, p = X['PJ']._load(pid)
    code = pid.split('_', 1)[0]
    ex = os.path.join(p, '10_export')
    os.makedirs(ex, exist_ok=True)
    segs = [s for s in pl['segs'] if s.get('item')]
    cr = credits_text(segs)
    txt = cue_sheet(pl) + '\n\n' + (cr or 'MUSIC: YouTube Audio Library licence - no credit required.') + '\n'
    open(os.path.join(ex, '%s_music.txt' % code), 'w', encoding='utf-8').write(txt)
    pd = os.path.join(ex, 'music_proof')
    os.makedirs(pd, exist_ok=True)
    ix = load_index()['tracks']
    for s in segs:
        tr = ix.get(s['item']) or {}
        rec = {'title': tr.get('title'), 'artist': tr.get('artist'), 'source': 'YouTube Studio Audio Library',
               'how': {'robot': 'downloaded by the Trilomo Audio Library robot (Studio «Download» button)', 'inbox': 'downloaded by you from Studio (inbox folder)',
                       'folder': 'your Audio Library folder'}.get(tr.get('how'), tr.get('how')),
               'license': tr.get('license') or 'YouTube Audio Library licence (check the License type column in Studio)',
               'attribution': tr.get('attribution') or '', 'downloaded': tr.get('downloaded') or time.strftime('%Y-%m-%d', time.localtime(tr.get('added') or time.time())),
               'file': tr.get('file'), 'sha1': _sha1(tr.get('path')), 'used_in': pid, 'from': _tc(s['t']), 'to': _tc(s['end'])}
        base = re.sub(r'[^\w\-]+', '_', '%s_%s' % (tr.get('title') or s['item'], tr.get('artist') or ''))[:80]
        json.dump(rec, open(os.path.join(pd, base + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        if tr.get('proof') and os.path.isfile(tr['proof']):
            try:
                shutil.copyfile(tr['proof'], os.path.join(pd, base + '.png'))
            except OSError:
                pass
    return os.path.join(ex, '%s_music.txt' % code)


def _sha1(path):
    try:
        h = hashlib.sha1()
        with open(path, 'rb') as f:
            for ch in iter(lambda: f.read(1 << 20), b''):
                h.update(ch)
        return h.hexdigest()
    except (OSError, TypeError):
        return ''


def segs_of(edl):
    """the music of an edit as segments (old edits: one bed track from 0 to the end)"""
    mu = edl.get('music') or {}
    segs = [s for s in mu.get('segs') or [] if s.get('path') and os.path.isfile(s['path'])]
    if segs:
        return segs
    if mu.get('path') and os.path.isfile(mu['path']):
        d = float(edl.get('dur') or 0)
        return [{'t': 0.0, 'end': d, 'a': 0.0, 'b': d, 'fi': 0.0, 'fo': 1.2, 'src_in': 0.0, 'src_at_a': 0.0, 'path': mu['path'], 'loop': True,
                 'gain': mu.get('gain', -20), 'title': mu.get('name') or os.path.basename(mu['path']), 'trans': 'start'}]
    return []


def ff_music(segs, k0, dur):
    """ffmpeg inputs + filter parts for the music segments -> (inputs, filters, label of the summed music)"""
    ins, fl, labs = [], [], []
    k = k0
    for i, s in enumerate(segs):
        a, b = float(s.get('a', s['t'])), float(s.get('b', s['end']))
        if b - a < 0.2 or a >= dur:
            continue
        b = min(b, dur)
        L = b - a
        if s.get('loop'):
            ins += ['-stream_loop', '-1']
        ins += ['-ss', '%.3f' % float(s.get('src_at_a', s.get('src_in', 0))), '-i', s['path']]
        fi, fo = max(0.0, float(s.get('fi') or 0)), max(0.05, float(s.get('fo') or 0.5))
        f = '[%d:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:%.3f,asetpts=PTS-STARTPTS' % (k, L)
        if fi > 0.02:
            f += ',afade=t=in:st=0:d=%.3f:curve=qsin' % min(fi, L / 2)
        f += ',afade=t=out:st=%.3f:d=%.3f:curve=qsin' % (max(0, L - fo), min(fo, L))
        ms = int(a * 1000)
        f += ',volume=%.1fdB,adelay=%d|%d[mz%d]' % (float(s.get('gain', -20)), ms, ms, i)
        fl.append(f)
        labs.append('[mz%d]' % i)
        k += 1
    if not labs:
        return [], [], None, k
    if len(labs) == 1:
        fl.append('%sanull[mus]' % labs[0])
    else:
        fl.append('%samix=inputs=%d:normalize=0:dropout_transition=0[mus]' % (''.join(labs), len(labs)))
    return ins, fl, '[mus]', k


def audition(pid, job=None):
    """render the music plan alone under the voice (ducked) -> 09_audio/music/audition.mp3 (to listen before applying)"""
    CUT = X['CUT']
    edl, p = CUT.load(pid)
    pl = load_plan(pid)
    if not pl:
        return {'ok': False, 'err': 'noplan'}
    segs = [s for s in pl['segs'] if s.get('path') and os.path.isfile(s['path'])]
    dur = float(pl['dur'])
    ins, fl = [], []
    v = (edl.get('voice') or {}).get('path')
    if v and os.path.isfile(v):
        ins += ['-i', v]
        fl.append('[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[va][vsc]')
    else:
        ins += ['-f', 'lavfi', '-t', '%.3f' % dur, '-i', 'anullsrc=r=48000:cl=stereo']
        fl.append('[0:a]asplit=2[va][vsc]')
    mi, mf, lab, _ = ff_music(segs, 1, dur)
    if not lab:
        return {'ok': False, 'err': 'nosegs'}
    ins += mi
    fl += mf
    fl.append('%s[vsc]sidechaincompress=threshold=0.04:ratio=8:attack=15:release=350[md]' % lab)
    fl.append('[va][md]amix=inputs=2:normalize=0:dropout_transition=0,atrim=0:%.3f,loudnorm=I=-14:TP=-1.5[out]' % dur)
    out = os.path.join(p, '09_audio', 'music', 'audition.mp3')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = [ffmpeg(), '-hide_banner', '-nostdin', '-y', '-v', 'error'] + ins + ['-filter_complex', ';'.join(fl), '-map', '[out]', '-c:a', 'libmp3lame', '-b:a', '160k', out]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600, creationflags=_cf())
    if r.returncode or not os.path.isfile(out):
        return {'ok': False, 'err': r.stderr.decode('utf-8', 'replace')[-300:]}
    return {'ok': True, 'out': out}


# ================================================================ Premiere: music tracks for the XML
def pr_tracks(segs, fps, rate, file_el, x):
    """-> (track A3 xml, track A4 xml, markers xml): alternating tracks so crossfades can overlap; level keyframes = the fades"""
    F = lambda s: int(round(s * fps))
    a3, a4, mk = '', '', ''
    for i, s in enumerate(segs):
        a, b = float(s.get('a', s['t'])), float(s.get('b', s['end']))
        fa, fb = F(a), F(b)
        if fb - fa < 2:
            continue
        sin = F(float(s.get('src_at_a', s.get('src_in', 0))))
        L = fb - fa
        g = 10 ** (float(s.get('gain', -20)) / 20.0)
        fi, fo = F(float(s.get('fi') or 0)), max(1, F(float(s.get('fo') or 0.5)))
        kf = ''
        if fi > 0:
            kf += '<keyframe><when>%d</when><value>0</value></keyframe><keyframe><when>%d</when><value>%.5f</value></keyframe>' % (sin, sin + min(fi, L // 2), g)
        else:
            kf += '<keyframe><when>%d</when><value>%.5f</value></keyframe>' % (sin, g)
        kf += '<keyframe><when>%d</when><value>%.5f</value></keyframe><keyframe><when>%d</when><value>0</value></keyframe>' % (
            sin + max(0, L - fo), g, sin + L)
        name = 'M%d · %s' % (i + 1, s.get('title') or os.path.basename(s['path']))
        df = sin + L + F(10)
        clip = ('<clipitem id="music-%d"><name>%s</name><enabled>TRUE</enabled><duration>%d</duration>%s<start>%d</start><end>%d</end><in>%d</in><out>%d</out>'
                % (i, x(name), df, rate, fa, fb, sin, sin + L) + file_el(s['path'], 'a', df, ch=2) +
                '<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>'
                '<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>'
                '<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level</name>'
                '<valuemin>0</valuemin><valuemax>3.98109</valuemax><value>%.5f</value>%s</parameter></effect></filter></clipitem>' % (g, kf))
        if i % 2 == 0:
            a3 += clip
        else:
            a4 += clip
        tr = {'start': 'start', 'crossfade': 'crossfade %.1fs' % float(s.get('fi') or 0), 'dip': 'dip', 'hit': 'hard hit', 'cut': 'cut'}.get(s.get('trans'), '')
        mk += '<marker><name>%s</name><comment>%s</comment><in>%d</in><out>%d</out></marker>' % (
            x('🎵 M%d %s → %s' % (i + 1, _tc(s['t']), _tc(s['end']))),
            x('%s — %s · %s · %s · from %s in the track' % (s.get('title'), s.get('artist') or '', MOOD_FA.get(s.get('mood'), s.get('mood') or ''), tr, _tc(float(s.get('src_in', 0))))),
            F(float(s['t'])), F(float(s['end'])))
    return a3, a4, mk


def edl_segs_for(p):
    """adobe.timeline() reads the music of the native edit from disk (no import cycle)"""
    try:
        edl = json.load(open(os.path.join(p, '08_premiere', 'native', 'cut.json'), encoding='utf-8'))
    except Exception:
        return []
    return segs_of(edl)


# ================================================================ state for the page
def is_current(pid):
    """the edit has a music plan that matches its timing"""
    CUT = X['CUT']
    edl, _ = CUT.load(pid, seed_if_missing=False)
    if not edl:
        return False
    mu = edl.get('music') or {}
    if not mu.get('segs'):
        return bool(mu.get('path')) and mu.get('by') == 'user'
    pl = load_plan(pid)
    return bool(pl and pl.get('shots_sig') == _sig(edl))


def state(pid):
    st = {'ok': True, 'opts': opts(), 'dir': lib_dir(), 'inbox': os.path.join(lib_dir(), 'inbox'), 'moods': MOODS, 'mood_fa': MOOD_FA, 'genres': GENRES}
    ts, ix = tracks(False)
    st['library'] = len(ts)
    st['analysed'] = sum(1 for t in ts if t.get('a'))
    st['broken'] = sum(1 for t in ts if t.get('err') and not t.get('a'))
    try:
        indexed = {os.path.normcase(os.path.realpath(track['path'])) for track in ts if track.get('path')}
        st['unindexed'] = sum(os.path.normcase(os.path.realpath(path)) not in indexed for _, path in music_files())
    except Exception:
        st['unindexed'] = 0
    b = benchmark()
    st['bench'] = {'videos': b['videos'], 'with_music': b['with_music'], 'top': b['tracks'][:25],
                   'artists': sorted(b['artists'].items(), key=lambda x: -x[1])[:15], 'at': b['at']}
    if pid:
        try:
            pl = load_plan(pid)
            CUT = X['CUT']
            edl, _ = CUT.load(pid, seed_if_missing=False)
            st['plan'] = pl
            st['applied'] = bool(edl and (edl.get('music') or {}).get('plan_at') and pl and edl['music']['plan_at'] == pl.get('at'))
            st['stale'] = bool(pl and edl and pl.get('shots_sig') != _sig(edl))
            st['dur'] = (edl or {}).get('dur')
            st['words'] = [[round(w['t'], 2), round(w['e'], 2)] for w in ((edl or {}).get('cap') or {}).get('words') or []][:1500]
            st['shots'] = [[round(s['start'], 2), round(s['end'], 2)] for s in (edl or {}).get('shots') or []]
            st['audition'] = os.path.isfile(os.path.join(X['PJ']._load(pid)[1], '09_audio', 'music', 'audition.mp3'))
        except FileNotFoundError:
            st['plan'] = None
    return st
