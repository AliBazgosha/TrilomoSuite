"""1.4.8 voice quality pipeline (VoxCPM2 in Trilomo, VoiceStudio as fallback).

The old way asked VoxCPM2 for "low energy, measured pace" and gave every chunk an emotion delta -> slow, theatrical reads;
every chunk was made alone and glued with digital silence -> robotic joins. Now:

  text      prep_text: numbers as words, parentheses -> em dashes, no markup / shouting caps; optional AI pass that may only
            change punctuation (punct_guard rejects anything else)
  plan      8-15 s chunks of one speaker (more context = more natural rhythm), the harsh line alone with a MILD instruction,
            pauses by place (sentence / paragraph / punchline beat / hard cut), at most one quiet breath per 2-3 sentences
  render    "ultimate clone": prompt_wav + its exact text (+ the same clip as reference) - VoxCPM2 copies the rhythm, micro pauses
            and breathing of YOUR recording. Inside a paragraph the tail of the previous chunk is the prompt (continuity).
            3 takes, 22 steps, cfg 1.8-2.0
  score     Whisper words (wrong / missing words), speaking rate (target = your natural rate, 160-170 wpm), pitch movement
            (flat = robotic, too much = exaggerated), voice similarity to your clip, dead pauses, clipping; + Gemini listens
            to the takes (optional) -> best take; up to 2 extra renders for a chunk that still fails
  assemble  your room tone under every pause (never digital zero), crossfades, very quiet breaths from your own recording
  master    HPF 80 Hz, de-ess, gentle EQ, compressor, two-pass loudness -16 LUFS / -1.5 dBTP, 48 kHz 24-bit

Everything here is plain numpy + ffmpeg (no GPU). The TTS itself is a function gen(req) -> float32 array at SR, so the same
pipeline runs with the local VoxCPM2 worker (voxlocal.py), with VoiceStudio, or with a fake in the tests.
"""
import os, re, json, math, time, wave, base64, difflib, hashlib, subprocess

SR = 48000
STYLE = {'narrator': 'calm conversational documentary narrator, natural pace, warm and understated',
         'lumo': 'small, dry, low-energy, slightly nasal voice, unimpressed, deadpan pace, a tired has-been who refuses to give up'}
HARSH = 'a little irritated, quick, not shouting'
WPM = {'narrator': 165, 'lumo': 170}
HARSH_RX = re.compile(r'snapp|irritat|gritted|angry|annoyed|harsh|cut short', re.I)


# ---------------------------------------------------------------- text

def _say(*a, **k):
    """default progress: print that never raises (a cp1252 Windows console cannot print '🎚' and co.)"""
    try:
        print(*a, **k)
    except Exception:
        try:
            print(*(str(x).encode('ascii', 'replace').decode() for x in a))
        except Exception:
            pass

def words_only(t):
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", (t or '').lower().replace('\u2019', "'"))


def prep_text(t, cut=False):
    """what VoxCPM2 reads best: plain words, punctuation as the only prosody cue (cut=True: a hard cut, no final stop)"""
    import voxchunk as VC
    t = (t or '').replace('\u201c', '"').replace('\u201d', '"').replace('\u2018', "'").replace('\u2019', "'")
    t = re.sub(r'^\s*\([^)]*\)\s*', '', t)                       # an old "(style)" prefix never reaches the text
    t = re.sub(r'\s*\(([^)]*)\)\s*', lambda m: ' \u2014 ' + m.group(1).strip() + ' \u2014 ' if m.group(1).strip() else ' ', t)
    t = t.replace('(', ' ').replace(')', ' ').replace('[', ' ').replace(']', ' ')
    t = re.sub(r'[*_#`~|<>]+', '', t)
    t = re.sub(r'\b[A-Z]{5,}\b', lambda m: m.group().capitalize(), t)   # long CAPS = shouting; short ones stay (NASA, DNA)
    t = VC.numbers_to_words(t)
    t = re.sub(r'\.{3,}', '\u2026', t)
    t = re.sub(r'!{2,}', '!', t); t = re.sub(r'\?{2,}', '?', t); t = re.sub(r'([!?])[!?]+', r'\1', t)
    t = re.sub(r'\s*(\u2014|--)\s*', ' \u2014 ', t)
    t = re.sub(r'\s+([,.;:!?\u2026])', r'\1', t)
    t = re.sub(r'(\u2014\s*){2,}', '\u2014 ', t)
    t = re.sub(r'\s*\u2014\s*([,.;:!?\u2026])', r'\1', t)        # "— calcite, like chalk —." -> "— calcite, like chalk."
    t = re.sub(r'\s+', ' ', t).strip()
    if cut:
        return re.sub(r'[\s.,;:\u2014-]+$', '', t)
    t = t.strip('\u2014').strip()
    if t and not re.search(r'[.!?\u2026"\'\u2014-]$', t):
        t += '.'
    return t


def punct_guard(orig, edited):
    """the AI may only move punctuation: same words in the same order, else the original stays"""
    e = (edited or '').strip()
    return e if e and words_only(orig) == words_only(e) else orig


def sentences(t):
    return [s.strip() for s in re.split(r'(?<=[.!?\u2026])\s+', (t or '').strip()) if s.strip()]


def est_secs(text, spk='narrator', wpm=None):
    n = len(words_only(text))
    return n / ((wpm or WPM.get(spk, 165)) / 60.0) + 0.3 * max(0, len(sentences(text)) - 1)


def is_harsh(c):
    return bool(HARSH_RX.search(c.get('instruction') or '') or 'cut' in (c.get('note') or '').lower()
                or re.search(r'(\u2014|-)\s*$', (c.get('text') or '').rstrip()))


def hard_cut(c):
    return bool(c.get('hard_cut')) or 'cut' in (c.get('note') or '').lower() or bool(re.search(r'(\u2014|-)\s*$', (c.get('text') or '').rstrip()))


# ---------------------------------------------------------------- plan
def plan(chunks, cfg=None, prof_wpm=None):
    """old / AI chunks -> render plan. Merges small chunks of one speaker inside a paragraph up to vox_chunk_max seconds."""
    cfg = cfg or {}
    hi = float(cfg.get('vox_chunk_max') or 15); lo = float(cfg.get('vox_chunk_min') or 8)
    takes = max(1, min(4, int(cfg.get('vox_takes') or 3)))
    smart = cfg.get('vox_smart', True) is not False
    takes_key = max(takes, min(8, int(cfg.get('vox_takes_key') or 6))) if smart else takes
    steps = int(cfg.get('vox_steps') or 22)
    every = max(2, min(4, int(cfg.get('vox_breath_every') or 3)))
    src = []
    for c in chunks or []:
        t = prep_text(c.get('text'), hard_cut(c))
        if not t:
            continue
        spk = 'lumo' if 'lumo' in str(c.get('speaker') or '').lower() else 'narrator'
        src.append({'speaker': spk, 'text': t, 'harsh': is_harsh(c), 'cut': hard_cut(c), 'i0': int(c.get('i') or len(src) + 1),
                    'punch': bool(c.get('punch') or c.get('key') or re.search(r'punch', str(c.get('note') or c.get('role') or ''), re.I)),
                    'pause': int(c.get('pause_after_ms', 200) if c.get('pause_after_ms') is not None else 200)})
    groups = []
    for c in src:
        g = groups[-1] if groups else None
        if (g and not g['harsh'] and not c['harsh'] and g['speaker'] == c['speaker'] and g['pause'] <= 220 and not g['cut']
                and est_secs(g['text'] + ' ' + c['text'], c['speaker'], prof_wpm) <= hi):
            g['text'] += ' ' + c['text']; g['src'].append(c['i0']); g['pause'] = c['pause']; g['cut'] = c['cut']
            g['punch'] = g.get('punch') or c['punch']
        else:
            groups.append({**c, 'src': [c['i0']]})
    out = []
    since = 0
    for k, g in enumerate(groups):
        nxt = groups[k + 1] if k + 1 < len(groups) else None
        if g['cut']:
            pause = 0
        elif not nxt:
            pause = 0
        elif nxt['speaker'] != g['speaker']:
            pause = 300
        elif g['pause'] >= 450:
            pause = 600                                   # the deadpan beat before a punchline
        elif g['pause'] >= 250:
            pause = 650                                   # new paragraph
        else:
            pause = 380
        if k == 0 and pause:
            pause = min(pause, 350)
        est = est_secs(g['text'], g['speaker'], prof_wpm)
        prev = out[-1] if out else None
        breath = bool(prev and g['speaker'] == 'narrator' and prev['pause_after_ms'] >= 300 and since >= every - 1 and not prev['hard_cut'])
        if breath:
            since = 0
        since += len(sentences(g['text']))
        # 1.5.0 the lines people remember get more takes: the hook, a punchline (after the deadpan beat), the last line
        role = ('hook' if k == 0 else 'last' if not nxt else
                'punch' if (g.get('punch') or (k > 0 and groups[k - 1]['pause'] >= 450)) else '')
        out.append({'i': k + 1, 'speaker': g['speaker'], 'text': g['text'], 'src': g['src'],
                    'mode': 'control' if g['harsh'] else 'clone',
                    'instruction': '(' + HARSH + ')' if g['harsh'] else '',
                    'takes': takes_key if role else takes, 'role': role, 'steps': steps,
                    'cfg': 2.2 if g['harsh'] else (1.8 if est > 12 else 2.0),
                    'pause_after_ms': pause, 'hard_cut': g['cut'], 'breath_before': breath, 'est_s': round(est, 1),
                    'short': est < lo})
    return out


def plan_sig(c, prof_id=''):
    parts = [c['speaker'], c['text'], c['mode'], c['instruction'], c['steps'], c['cfg'], prof_id]
    if c.get('seed_salt'):
        parts.append('salt%d' % int(c['seed_salt']))       # 1.5.6: «دوباره بساز» from the takes desk = fresh seeds
    key = json.dumps(parts, ensure_ascii=False)
    return hashlib.sha1(key.encode('utf-8')).hexdigest()[:16]


# ---------------------------------------------------------------- audio io
def decode(ffmpeg, path, sr=SR, nowin=0):
    import numpy as np
    r = subprocess.run([ffmpeg, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                       capture_output=True, timeout=600, creationflags=nowin)
    if r.returncode != 0:
        raise RuntimeError('FFMPEG_DECODE: ' + r.stderr.decode('utf-8', 'ignore')[-200:])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def write_wav(path, x, sr=SR):
    import numpy as np
    pcm = (np.clip(np.asarray(x, dtype=np.float32), -1, 1) * 32767).astype('<i2').tobytes()
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)


def read_wav(path):
    import numpy as np
    with wave.open(path, 'rb') as w:
        n, sw, sr, ch = w.getnframes(), w.getsampwidth(), w.getframerate(), w.getnchannels()
        b = w.readframes(n)
    if sw == 2:
        x = np.frombuffer(b, '<i2').astype(np.float32) / 32768
    elif sw == 4:
        x = np.frombuffer(b, '<i4').astype(np.float32) / 2147483648
    else:
        raise RuntimeError('wav width %d' % sw)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def resample(x, sr, to):
    import numpy as np
    if sr == to:
        return np.asarray(x, dtype=np.float32)
    n = int(round(len(x) * to / sr))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), np.asarray(x, dtype=np.float32)).astype(np.float32)


def pitch_shift(ffmpeg, x, semis, nowin=0, tmp_dir=None):
    """Lumo on the narrator's own voice: +3.5 semitones without changing the length"""
    import numpy as np, tempfile
    if not semis:
        return x
    d = tmp_dir or tempfile.gettempdir()
    a, b = os.path.join(d, '_ps_in.wav'), os.path.join(d, '_ps_out.wav')
    write_wav(a, x)
    f = 2 ** (semis / 12.0)
    tempo = 1 / f; chain = []
    while tempo < 0.5:
        chain.append('atempo=0.5'); tempo /= 0.5
    chain.append('atempo=%.5f' % tempo)
    r = subprocess.run([ffmpeg, '-v', 'error', '-y', '-i', a, '-af', f'asetrate={int(SR * f)},aresample={SR},' + ','.join(chain), b],
                       capture_output=True, timeout=120, creationflags=nowin)
    if r.returncode != 0:
        return x
    y, _ = read_wav(b)
    return np.asarray(y, dtype=np.float32)


# ---------------------------------------------------------------- analysis
def frame_db(x, sr, ms=10):
    import numpy as np
    hop = max(1, int(sr * ms / 1000)); n = len(x) // hop
    if n < 1:
        return np.array([-120.0])
    return 20 * np.log10(np.sqrt(np.mean(np.asarray(x[:n * hop]).reshape(n, hop) ** 2, axis=1)) + 1e-9)


def trim(x, sr, hard=False):
    import numpy as np
    x = np.asarray(x, dtype=np.float32)
    if x.size < sr // 4:
        return x
    hop = int(sr * 0.01); db = frame_db(x, sr)
    loud = db > max(min(np.percentile(db, 90) - 32, -38), -60)
    if not loud.any():
        return x
    s = max(0, int(np.argmax(loud)) - 4) * hop
    e = min(x.size, (len(db) - int(np.argmax(loud[::-1]))) * hop + (int(sr * 0.01) if hard else int(sr * 0.08)))
    return x[s:e]


def f0_track(x16, sr=16000):
    """small autocorrelation pitch tracker (40 ms frames, 10 ms hop, 60-400 Hz) -> array of f0 (0 = unvoiced)"""
    import numpy as np
    x = np.asarray(x16, dtype=np.float32)
    n, hop = int(sr * 0.04), int(sr * 0.01)
    if x.size < n * 2:
        return np.zeros(0)
    idx = np.arange(0, x.size - n, hop)
    fr = np.stack([x[i:i + n] for i in idx]) * np.hanning(n)
    en = np.sqrt((fr ** 2).mean(axis=1))
    thr = max(np.percentile(en, 60) * 0.35, 1e-4)
    spec = np.fft.rfft(fr, 2 * n, axis=1)
    ac = np.fft.irfft(np.abs(spec) ** 2, axis=1)[:, :n]
    ac = ac / (ac[:, :1] + 1e-9)
    lo, hi = int(sr / 400), int(sr / 60)
    seg = ac[:, lo:hi]
    lag = seg.argmax(axis=1) + lo
    peak = seg.max(axis=1)
    f0 = np.where((peak > 0.5) & (en > thr), sr / lag, 0.0)
    return f0


def prosody(x16, sr=16000):
    import numpy as np
    f0 = f0_track(x16, sr)
    v = f0[f0 > 0]
    if v.size < 10:
        return {'f0': 0.0, 'st_std': 0.0, 'voiced': float(v.size) / max(1, f0.size)}
    med = float(np.median(v))
    st = 12 * np.log2(v / med)
    st = st[np.abs(st) < 12]                                         # octave errors out
    return {'f0': round(med, 1), 'st_std': round(float(st.std()), 2), 'voiced': round(float(v.size) / f0.size, 2)}


_MEL = {}


def _melbank(sr=16000, n_fft=512, n=40):
    import numpy as np
    k = (sr, n_fft, n)
    if k in _MEL:
        return _MEL[k]
    mel = lambda f: 2595 * np.log10(1 + f / 700.0)
    inv = lambda m: 700 * (10 ** (m / 2595.0) - 1)
    pts = inv(np.linspace(mel(60), mel(7600), n + 2))
    bins = np.floor((n_fft + 1) * pts / sr).astype(int)
    fb = np.zeros((n, n_fft // 2 + 1))
    for i in range(n):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        if b > a:
            fb[i, a:b] = (np.arange(a, b) - a) / (b - a)
        if c > b:
            fb[i, b:c] = (c - np.arange(b, c)) / (c - b)
    _MEL[k] = fb
    return fb


def embed(x16, sr=16000):
    """voice fingerprint: mean + spread of the log-mel envelope on voiced frames (cheap; good enough to catch a voice that drifted)"""
    import numpy as np
    x = np.asarray(x16, dtype=np.float32)
    n, hop = 512, 160
    if x.size < n * 4:
        return None
    idx = np.arange(0, x.size - n, hop)
    fr = np.stack([x[i:i + n] for i in idx]) * np.hanning(n)
    p = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    m = np.log(p @ _melbank(sr, n).T + 1e-9)
    e = m.mean(axis=1)
    m = m[e > np.percentile(e, 40)]
    if len(m) < 5:
        return None
    m = m - m.mean(axis=1, keepdims=True)                           # level independent
    v = np.concatenate([m.mean(axis=0), m.std(axis=0) * 0.5])
    return (v / (np.linalg.norm(v) + 1e-9)).tolist()


def cosine(a, b):
    import numpy as np
    if a is None or b is None:
        return None
    a, b = np.asarray(a), np.asarray(b)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def quality(x):
    import numpy as np
    x = np.asarray(x, dtype=np.float32)
    return {'clip': round(float((np.abs(x) > 0.985).mean()), 5), 'peak_db': round(20 * math.log10(float(np.abs(x).max()) + 1e-9), 1)}


def listen(model, x16, text, hard=False):
    """Whisper -> (accuracy 0..1, heard text, issue, words[(w, start, end)])"""
    segs, _ = model.transcribe(x16, language='en', word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    words = []
    import voxchunk as VC
    raw = []
    for s in segs:
        for w in (s.words or []):
            raw.append(w.word)
            for t in words_only(VC.numbers_to_words(w.word.replace(',', ''))):
                words.append((t, float(w.start), float(w.end)))
    exp = words_only(text)
    if hard and len(exp) > 1:
        exp = exp[:-1]
    got = words_only(VC.numbers_to_words(re.sub(r'(?<=\d),(?=\d{3})', '', ''.join(raw))))   # Whisper writes "1347": same converter, same context
    sm = difflib.SequenceMatcher(None, exp, got, autojunk=False)
    acc = sum(b.size for b in sm.get_matching_blocks()) / max(1, len(exp))
    issue = ''
    if acc < 0.9:
        miss = [exp[i] for tag, i0, i1, j0, j1 in sm.get_opcodes() if tag in ('replace', 'delete') for i in range(i0, i1)]
        issue = 'wrong/missing words: ' + ' '.join(miss[:8])
    extra = len(got) - len(exp)
    if extra > max(3, len(exp) * 0.3) and not issue:
        issue = f'{extra} extra words (babble)'
    return round(acc, 3), ' '.join(got), issue, words


def measure(x, c, prof, model=None):
    """all the numbers for one take"""
    x16 = resample(x, SR, 16000)
    m = {'dur': round(len(x) / SR, 2)}
    m.update(prosody(x16)); m.update(quality(x))
    m['sim'] = cosine(embed(x16), (prof or {}).get('embed'))
    try:
        import voxmos
        mo = voxmos.score(x, SR)
        if mo:
            m['mos'] = mo
    except Exception:
        pass
    if model is not None:
        acc, heard, issue, words = listen(model, x16, c['text'], c.get('hard_cut'))
        m.update(acc=acc, heard=heard, issue=issue)
        m['words'] = [[w, round(s, 2), round(e, 2)] for w, s, e in words]
        if len(words) >= 3 and words[-1][2] > words[0][1]:
            m['wpm'] = round(len(words) / ((words[-1][2] - words[0][1]) / 60.0), 1)
            m['gap'] = round(max([q[1] - p[2] for p, q in zip(words, words[1:])] or [0]), 2)
    else:
        m.update(acc=1.0, heard='', issue='')
        n = len(words_only(c['text']))
        speech = (frame_db(x, SR) > -40).mean() * m['dur']
        m['wpm'] = round(n / max(0.5, speech) * 60, 1) if n >= 3 else None
    return m


def score(m, c, prof=None):
    """-> (total, [issues]). 1.0 = perfect"""
    prof = prof or {}
    s = float(m.get('acc', 1.0)); iss = [m['issue']] if m.get('issue') else []
    tgt = float(prof.get('wpm') or WPM.get(c['speaker'], 165))
    w = m.get('wpm')
    if w and not c.get('short'):
        dev = abs(w - tgt) / tgt
        s -= max(0.0, dev - 0.08) * 1.5
        if w < tgt * 0.86:
            iss.append(f'too slow ({w:.0f} wpm, aim {tgt:.0f})')
        elif w > tgt * 1.18:
            iss.append(f'rushed ({w:.0f} wpm, aim {tgt:.0f})')
    st = m.get('st_std') or 0
    if m.get('voiced', 0) > 0.15 and st:
        base = float(prof.get('st_std') or 2.6)
        if st < max(0.9, base * 0.45):
            s -= 0.08; iss.append(f'flat / robotic pitch ({st:.1f} st)')
        elif st > max(4.8, base * 1.9):
            s -= 0.1; iss.append(f'exaggerated pitch ({st:.1f} st)')
    sim = m.get('sim'); ref = prof.get('self_sim')
    if sim is not None and ref:
        lim = ref - 0.06
        if sim < lim:
            s -= (lim - sim) * 2.5; iss.append(f'voice drifted (similarity {sim:.2f})')
    if (m.get('gap') or 0) > 1.0:
        s -= 0.06; iss.append(f"dead pause {m['gap']:.1f}s")
    if (m.get('clip') or 0) > 0.0008:
        s -= 0.05; iss.append('clipping')
    mo = m.get('mos') or {}
    if mo.get('how') == 'dnsmos':
        # a listening panel's view (DNSMOS): artefacts, buzz, metallic ringing, noise. Measured against the reference's own
        # score (a clone cannot sound cleaner than its prompt), never stricter than 2.9
        base = (prof.get('mos') or {}).get('ovr') if (prof.get('mos') or {}).get('how') == 'dnsmos' else None
        lim = min(2.9, base - 0.3) if base else 2.75
        o = float(mo.get('ovr') or 0)
        if o < lim:
            s -= min(0.25, (lim - o) * 0.3); iss.append(f'artefacts / noise (MOS {o:.2f})')
        s += max(-0.02, min(0.03, (o - lim) * 0.04))    # tie-break between clean takes: the better-sounding one
    return round(s, 3), iss


# ---------------------------------------------------------------- room tone, breaths
def room_from(x, sr=SR, words=None):
    """quietest 10 ms frames of a recording (or the part before the first word) -> >= 1.5 s of room tone"""
    import numpy as np
    x = np.asarray(x, dtype=np.float32)
    if words and words[0][1] > 2.0:
        seg = x[int(0.2 * sr):int((words[0][1] - 0.25) * sr)]
        if seg.size > sr:
            return seg
    hop = int(sr * 0.05); db = frame_db(x, sr, 50)
    order = np.argsort(db)[:max(30, len(db) // 6)]
    order.sort()
    parts = [x[i * hop:(i + 1) * hop] for i in order]
    y = np.concatenate(parts) if parts else np.zeros(sr, np.float32)
    # smooth the joins (5 ms fades)
    f = int(sr * 0.005)
    for k in range(1, len(parts)):
        a = k * hop
        if a + f < y.size:
            y[a - f:a + f] *= np.concatenate([np.linspace(1, 0.6, f), np.linspace(0.6, 1, f)])
    return y


def soft_noise(n, seed=3):
    """a gentle pink-ish noise floor (used only when there is no room tone recording)"""
    import numpy as np
    w = np.random.default_rng(seed).standard_normal(n + 64).astype(np.float32)
    k = np.exp(-np.arange(64) / 9.0).astype(np.float32); k /= k.sum()
    y = np.convolve(w, k, mode='same')[:n] * 0.6 + w[:n] * 0.08
    return (y / (np.sqrt((y ** 2).mean()) + 1e-9) * 10 ** (-60 / 20)).astype(np.float32)


def room_fill(room, n, rng=None):
    """n samples of room tone from random places of the loop, crossfaded (no audible repeat)"""
    import numpy as np
    if n <= 0:
        return np.zeros(0, np.float32)
    if room is None or len(room) < 2000:
        return np.zeros(n, np.float32)
    rng = rng or np.random.default_rng(7)
    out = np.zeros(n, np.float32); pos = 0; f = 480
    while pos < n:
        L = min(len(room) - 1, max(4800, n - pos + f))
        st = int(rng.integers(0, max(1, len(room) - L)))
        piece = np.array(room[st:st + L], dtype=np.float32)
        if pos > 0 and piece.size > f:
            piece[:f] *= np.linspace(0, 1, f)
            out[pos - f:pos] *= np.linspace(1, 0, f)
            pos -= f
        take = min(piece.size, n - pos)
        out[pos:pos + take] += piece[:take]
        pos += take
    return out


def find_breaths(x, sr, words, room_db):
    """breaths in your recording: gaps of 0.25-0.9 s between words that are clearly above the room but far below the voice"""
    import numpy as np
    out = []
    if not words:
        return out
    vdb = float(np.percentile(frame_db(x, sr), 90))
    for p, q in zip(words, words[1:]):
        g = q[1] - p[2]
        if 0.25 <= g <= 0.9:
            a, b = int((p[2] + 0.04) * sr), int((q[1] - 0.03) * sr)
            seg = x[a:b]
            if seg.size < sr * 0.15:
                continue
            db = frame_db(seg, sr)
            pk = float(np.percentile(db, 85))
            if room_db + 7 < pk < vdb - 14:
                out.append(seg.astype(np.float32))
    out.sort(key=lambda s: -len(s))
    return out[:8]


# ---------------------------------------------------------------- your voice profile
RECORD_SCRIPT = """Read this out loud the way you would explain something to a friend across the table: relaxed, clear, not like an announcer. Normal speed. Leave ten seconds of silence at the very start (the room tone).

Most people think the ocean is mostly empty. It isn't. Every drop of seawater holds thousands of tiny living things, and most of them have never been given a name.

Take the mantis shrimp. It is about the size of your thumb. It punches so fast that the water around its claw boils for a split second. Scientists measured it: the strike is quicker than a rifle bullet leaving the barrel. So, if you were wondering, no, you should not pick one up.

Now, here's the strange part. For three hundred million years, almost nothing about it has changed. While dinosaurs came and went, while the continents drifted apart, this little animal just kept punching things.

Why does that matter? Because it tells us something simple. Sometimes the best design is the one that already works.

Let's go further back. Five hundred million years ago, the first animals with eyes appeared. Before that, nothing on Earth could see. Imagine that. No colors, no shapes, no faces. Just chemicals and touch.

Then, in a few million years, which is fast for evolution, eyes were everywhere. Hunters could find prey. Prey could see hunters coming. And the race that started that day has never really stopped.

Some of those early eyes were made of rock. Actual rock. Tiny crystals of calcite, the same stuff you find in chalk. They worked surprisingly well.

So the next time you look at the sea, remember: it is not empty, it is not quiet, and it has been watching for a very long time.

Thanks for listening. That's all for today."""


def _mos_judge():
    """DNSMOS (x, sr) -> overall score, or None when the model is not there yet"""
    try:
        import voxmos
        if not voxmos.ready():
            return None
        return lambda y, sr: (voxmos.score(y, sr) or {}).get('ovr')
    except Exception:
        return None


def build_profile(ffmpeg, src, out_dir, model, script_text='', room_src=None, nowin=0, progress=_say, name='narrator',
                  clean=True, min_s=20, min_words=30, kind='recording'):
    """your recording -> the best 7-14 s clip (+ its exact text), room tone, your breaths, your natural pace.
    1.5.0: the recording is cleaned first (noise / room / dull highs, only what it needs, checked by DNSMOS) and the clip
    is chosen by how it sounds too. min_s / min_words are lower for found sources (a VoiceStudio reference is ~10-30 s).
    -> profile dict (also saved as <out_dir>/profile.json)"""
    import numpy as np
    os.makedirs(out_dir, exist_ok=True)
    progress('🎧 خواندن ضبط…')
    x = decode(ffmpeg, src, SR, nowin)
    if x.size < SR * min_s:
        raise RuntimeError('RECORDING_TOO_SHORT')
    x = x[:SR * 300]                                  # 5 minutes is plenty (a long found file would only cost memory)
    room0 = None
    if room_src:
        try:
            room0 = decode(ffmpeg, room_src, SR, nowin)
        except Exception:
            room0 = None
    crep = None
    if clean:
        import voxclean
        progress('🧽 تمیز کردن صدا (نویز، اتاق، زیرهای گم‌شده)…')
        try:
            x, crep = voxclean.clean_ref(x, SR, room0 if room0 is not None and room0.size > SR else None, judge=_mos_judge())
        except Exception as e:
            crep = {'steps': [], 'err': str(e)[:120]}
    x16 = resample(x, SR, 16000)
    progress('📝 Whisper متن ضبط را می‌نویسد…')
    segs, _ = model.transcribe(x16, language='en', word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    W = []
    for s in segs:
        for w in (s.words or []):
            W.append((w.word.strip(), float(w.start), float(w.end)))
    if len(W) < min_words:
        raise RuntimeError('NO_SPEECH')
    # sentence spans from Whisper's punctuation
    sents, cur = [], []
    for w in W:
        cur.append(w)
        if re.search(r'[.!?]$', w[0]):
            sents.append(cur); cur = []
    if cur:
        sents.append(cur)
    room = None if clean else room0                  # a cleaned recording needs its own (cleaned) room tone
    if room is None or room.size < SR:
        room = room_from(x, SR, [(w[0], w[1], w[2]) for w in W])
    room_db = float(np.median(frame_db(room, SR))) if room is not None and room.size else -70.0
    tot_words = sum(len(words_only(w[0])) for w in W)
    speech_s = sum(s[-1][2] - s[0][1] for s in sents)
    nat_wpm = tot_words / max(1.0, speech_s) * 60
    lo_s = 7 if speech_s >= 14 else 4.5
    cands = []
    for a in range(len(sents)):
        for b in range(a, min(len(sents), a + 6)):
            ws = [w for s in sents[a:b + 1] for w in s]
            t0, t1 = ws[0][1], ws[-1][2]
            d = t1 - t0
            if d < lo_s or d > 14:
                continue
            gaps = [q[1] - p[2] for p, q in zip(ws, ws[1:])]
            if max(gaps or [0]) > 0.9:
                continue
            seg = x[int(t0 * SR):int(t1 * SR)]
            if (np.abs(seg) > 0.985).mean() > 0.0005:
                continue
            nw = sum(len(words_only(w[0])) for w in ws)
            wpm = nw / d * 60
            pr = prosody(resample(seg, SR, 16000))
            fd = frame_db(seg, SR); v = fd[fd > np.percentile(fd, 50)]
            steady = float(v.std()) if v.size else 9
            # aim: your own conversational pace (160-170), lively but not theatrical pitch, steady level, ~10 s
            sc = (-abs(wpm - min(175, max(155, nat_wpm))) / 40 - abs(pr['st_std'] - 2.6) / 3 - steady / 12 - abs(d - 10.5) / 12)
            cands.append((sc, a, b, t0, t1, wpm, pr))
    if not cands:
        raise RuntimeError('NO_CLEAN_CLIP')
    cands.sort(key=lambda c: -c[0])
    judge = _mos_judge()
    if judge and len(cands) > 1:                      # the best few by pace / pitch / steadiness, then by how they sound
        progress('👂 انتخاب تمیزترین تکه با گوش خودکار (DNSMOS)…')
        top = []
        for c in cands[:6]:
            try:
                o = judge(x[int(c[3] * SR):int(c[4] * SR)], SR)
            except Exception:
                o = None
            top.append((c[0] + (0.6 * (o - 3.0) if o is not None else -0.5), c))
        best = max(top, key=lambda t: t[0])[1]
    else:
        best = cands[0]
    _, a, b, t0, t1, wpm, pr = best
    s0 = max(0, int((t0 - 0.08) * SR)); s1 = min(x.size, int((t1 + 0.12) * SR))
    clip = x[s0:s1]
    heard = ' '.join(w[0] for s in sents[a:b + 1] for w in s)
    text = _script_text(heard, script_text) or heard
    text = prep_text(text)
    write_wav(os.path.join(out_dir, 'ref.wav'), clip)
    write_wav(os.path.join(out_dir, 'room.wav'), room[:SR * 12])
    br = find_breaths(x, SR, [(w[0], w[1], w[2]) for w in W], room_db)
    for k, seg in enumerate(br):
        write_wav(os.path.join(out_dir, f'breath_{k + 1:02d}.wav'), seg)
    h = len(clip) // 2
    self_sim = cosine(embed(resample(clip[:h], SR, 16000)), embed(resample(clip[h:], SR, 16000)))
    # a second opinion on "the same voice": two other parts of the recording against the clip
    other = [cosine(embed(resample(x[int(s[0][1] * SR):int(s[-1][2] * SR)], SR, 16000)), embed(resample(clip, SR, 16000)))
             for s in sents if s[-1][2] - s[0][1] > 4][:6]
    other = [o for o in other if o is not None]
    if other:
        self_sim = min(self_sim or 1, float(np.median(other)))
    prof = {'name': name, 'ref_wav': 'ref.wav', 'ref_text': text, 'clip_s': round((s1 - s0) / SR, 2), 'wpm': round(min(175, max(155, nat_wpm)), 1),
            'wpm_natural': round(nat_wpm, 1), 'clip_wpm': round(wpm, 1), 'f0': pr['f0'], 'st_std': pr['st_std'] or 2.6,
            'embed': embed(resample(clip, SR, 16000)), 'self_sim': round(self_sim, 3) if self_sim else None,
            'room_db': round(room_db, 1), 'breaths': len(br), 'made': time.time(), 'src': os.path.basename(src),
            'ver': 2, 'kind': kind, 'clean': (crep or {}).get('steps') or [], 'mos': _clip_mos(clip),
            'id': hashlib.sha1(clip.tobytes()[:400000]).hexdigest()[:10]}
    json.dump(prof, open(os.path.join(out_dir, 'profile.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    progress(f'✅ کلیپ مرجع {prof["clip_s"]:.1f} ثانیه، سرعت طبیعی تو {prof["wpm_natural"]:.0f} کلمه در دقیقه، {len(br)} نفس')
    return prof


def _clip_mos(x):
    try:
        import voxmos
        return voxmos.score(x, SR)
    except Exception:
        return None


def _script_text(heard, script):
    """the exact sentences of the script that the clip covers (VoxCPM2 wants the exact words of the prompt audio)"""
    if not script:
        return ''
    hs = words_only(heard)
    ss = sentences(re.sub(r'\s+', ' ', script))
    best = (0, '')
    for a in range(len(ss)):
        for b in range(a, min(len(ss), a + 7)):
            t = ' '.join(ss[a:b + 1])
            r = difflib.SequenceMatcher(None, hs, words_only(t), autojunk=False).ratio()
            if r > best[0]:
                best = (r, t)
    return best[1] if best[0] >= 0.9 else ''


def load_profile(d):
    try:
        p = json.load(open(os.path.join(d, 'profile.json'), encoding='utf-8'))
        p['dir'] = d
        return p
    except Exception:
        return None


# ---------------------------------------------------------------- Gemini listens
JUDGE_PROMPT = """You are the voice director of a YouTube Shorts channel. The narrator must sound like a calm, conversational
documentary narrator talking to one friend: natural human rhythm, about 160-170 words per minute, NOT slow or dragged,
NOT theatrical or exaggerated, NOT robotic or flat. Natural micro pauses are good. Small breaths are fine.
You get {n} takes of the same line. The line is: "{text}"
Score every take 1-10 for overall quality (naturalness, pacing, clarity, no artifacts like buzz, metallic ringing, glitches,
slurred or wrong words). Return ONLY JSON: {{"scores": [n1, n2, ...], "best": <1-based index>, "notes": "one short English note on the best take"}}"""

def _checkpoint(rp, rep, old):
    """1.5.2: the finished chunks are saved after each one, so if the job stops (time-out, crash, closed window) the next run
    goes on from there instead of making every take again"""
    try:
        done = {str(c['i']) for c in rep['chunks']}
        ch = [{k: v for k, v in c.items() if k != 'x'} for c in rep['chunks']] + [v for k, v in old.items() if k not in done]
        tmp = rp + '.part'
        json.dump({'chunks': sorted(ch, key=lambda c: int(c['i'])), 'partial': True, 'started': rep.get('started')},
                  open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, default=float)
        os.replace(tmp, rp)
    except Exception as e:
        print('.. vox checkpoint:', e)


FINAL_PROMPT = """You are the voice director of a YouTube Shorts channel. Listen to the full narration. It should sound like a calm,
conversational documentary narrator (natural rhythm, ~165 wpm, not slow, not theatrical, not robotic), consistent voice from start
to end, natural pauses, no glitches. Return ONLY JSON: {{"score": 1-10, "summary_fa": "Persian, 1-2 sentences",
"issues": [{{"t": <second>, "what": "short English note"}}]}} (issues: at most 6, only real problems)."""


def judge_takes(web, c, xs, models=None):
    """Gemini hears 2-4 takes -> {'scores': [...], 'best': k (0-based), 'notes'} or None"""
    if not web or len(xs) < 2:
        return None
    parts = [{'text': JUDGE_PROMPT.format(n=len(xs), text=c['text'])}]
    for k, x in enumerate(xs):
        parts += [{'text': f'Take {k + 1}:'}, {'inline_data': {'mime_type': 'audio/wav', 'data': base64.b64encode(wav_bytes(resample(x, SR, 16000), 16000)).decode()}}]
    r = web._gemini_only(parts, json_mode=True, temperature=0.2, models=models)
    sc = [float(v) for v in (r or {}).get('scores') or []][:len(xs)]
    if len(sc) != len(xs):
        return None
    b = int((r or {}).get('best') or (sc.index(max(sc)) + 1)) - 1
    return {'scores': sc, 'best': b if 0 <= b < len(xs) else sc.index(max(sc)), 'notes': str((r or {}).get('notes') or '')[:200]}


def judge_final(web, x, models=None):
    parts = [{'text': FINAL_PROMPT}, {'inline_data': {'mime_type': 'audio/wav', 'data': base64.b64encode(wav_bytes(resample(x, SR, 16000), 16000)).decode()}}]
    r = web._gemini_only(parts, json_mode=True, temperature=0.2, models=models)
    return r if isinstance(r, dict) else None


def wav_bytes(x, sr):
    import io
    import numpy as np
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return b.getvalue()


# ---------------------------------------------------------------- assemble + master
def _fade(x, a, b):
    import numpy as np
    x = np.array(x, dtype=np.float32)
    a, b = min(a, x.size // 2), min(b, x.size // 2)
    if a:
        x[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if b:
        x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return x


# ---------------------------------------------------------------- 1.5.6 takes desk: your direction per line
NV_FA = {'breath': 'نفس', 'sigh': 'آه', 'puff': 'پوف'}


def _shape_noise(n, lo, hi, seed=0, tilt=0.0):
    """band-limited noise (FFT mask, numpy only); tilt < 0 = darker"""
    import numpy as np
    rng = np.random.default_rng(seed)
    w = rng.standard_normal(n).astype(np.float32)
    F = np.fft.rfft(w)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    m = ((f >= lo) & (f <= hi)).astype(np.float32)
    k = max(1, int(len(f) * 60 / (SR / 2)))
    m = np.convolve(m, np.ones(k, np.float32) / k, mode='same')        # soft band edges
    if tilt:
        m *= (np.maximum(f, 50) / 1000.0) ** tilt
    y = np.fft.irfft(F * m, n).astype(np.float32)
    return y / (np.max(np.abs(y)) + 1e-9)


def nonverbal(kind, vdb=-20.0, breaths=None, seed=0):
    """a breath / sigh («آه») / puff («پوف») that sits naturally next to your voice: your own recorded breath when there is one,
    else shaped noise. Level is relative to the voice (vdb = the voice's 90th percentile frame dB)."""
    import numpy as np
    br = [b for b in (breaths or []) if b is not None and len(b) > SR * 0.15]
    if kind == 'breath':
        if br:
            x = np.asarray(br[seed % len(br)], dtype=np.float32)
        else:
            n = int(SR * 0.42)
            x = _shape_noise(n, 300, 3800, seed, -0.6)
            env = np.concatenate([np.linspace(0, 1, int(n * 0.45)) ** 1.5, np.linspace(1, 0, n - int(n * 0.45)) ** 2])
            x = x * env
        below = 17.0
    elif kind == 'sigh':
        n = int(SR * 1.05)
        x = _shape_noise(n, 180, 2600, seed + 7, -0.9)
        t = np.arange(n) / SR
        f0 = 165 - 45 * (t / t[-1])                                    # a little voice at the start, falling
        ph = 2 * np.pi * np.cumsum(f0) / SR
        voice = sum(np.sin(ph * h) / h for h in (1, 2, 3, 4)) * np.exp(-t / 0.28) * 0.22
        x = x + voice.astype(np.float32)
        a = int(SR * 0.10)
        env = np.concatenate([np.linspace(0, 1, a) ** 0.7, np.exp(-np.linspace(0, 3.2, n - a))])
        x = x * env
        if br:                                                         # your own breath texture underneath
            b = np.asarray(br[seed % len(br)], dtype=np.float32)
            b = np.interp(np.linspace(0, b.size - 1, n), np.arange(b.size), b).astype(np.float32)
            x = x + 0.6 * b / (np.max(np.abs(b)) + 1e-9) * env
        below = 11.0
    elif kind == 'puff':
        n = int(SR * 0.62)
        burst = _shape_noise(int(SR * 0.025), 1500, 9000, seed + 3) * np.hanning(int(SR * 0.025)) * 0.8
        x = _shape_noise(n, 600, 4500, seed + 5, -0.3)
        env = np.concatenate([np.linspace(0, 1, int(SR * 0.02)), np.exp(-np.linspace(0, 4.0, n - int(SR * 0.02)))])
        x = x * env
        x[:burst.size] += burst.astype(np.float32)
        below = 9.0
    else:
        return np.zeros(0, np.float32)
    x = np.asarray(x, dtype=np.float32)
    pk = float(np.percentile(frame_db(x, SR), 85)) if x.size > SR * 0.03 else -40.0
    x = x * (10 ** (((vdb - below) - pk) / 20))
    return _fade(x, int(SR * 0.01), int(SR * 0.04))


DIR_STYLE = [  # Persian / English words in your note -> a VoxCPM2 control instruction (new takes with the same voice)
    (r'خست(ه|گی)|بی.?حال|exhaust|tired|weary', 'tired, exhausted'),
    (r'زمزمه|نجوا|پچ.?پچ|whisper', 'soft, almost whispering'),
    (r'غمگین|ناراحت|غم|sad', 'sad, quiet'),
    (r'هیجان|ذوق|پرانرژی|excit|energetic', 'excited, energetic'),
    (r'عصبانی|عصبی|کلافه|irritat|angry|annoyed', 'a little irritated, not shouting'),
    (r'لبخند|خنده|شوخ|smil|amused|laugh', 'smiling, amused'),
    (r'مرموز|اسرارآمیز|ترسناک|mysterious|eerie', 'mysterious, low'),
    (r'تعجب|شگفت|surpris', 'surprised'),
    (r'جدی|قاطع|serious|firm', 'serious, firm'),
    (r'گرم|مهربان|warm|kind', 'warm, gentle'),
    (r'تندتر|سریع.?تر|سریع|faster|quicker', 'slightly faster'),
    (r'آهسته|کند.?تر|آرام.?تر|یواش|\bslow', 'slightly slower'),
    (r'بلندتر|محکم.?تر|louder', 'louder, projecting'),
]
_NUM_FA = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def parse_direction(note):
    """your note for one line -> {'fx': {pre, post, pause_add}, 'instruction': '', 'regen': bool, 'salt': bool, 'say_fa': [..]}
    breath / sigh / puff / pause are added around the take you chose (no GPU); a manner of speaking makes new takes."""
    t = re.sub('[\u200c\u200f\u200e]', ' ', str(note or '')).translate(_NUM_FA).strip()
    low = t.lower()
    fx, say, ins = {}, [], []
    before = re.search(r'(اول|ابتدا|شروع|قبل)\s*(از)?\s*(جمله|دیالوگ|خط|حرف|گفتن)?|\b(before|start|begin)', low)

    def where(kind):
        k = 'pre' if before else 'post'
        fx[k] = kind
        say.append('%s %s دیالوگ' % (NV_FA[kind], 'قبل از' if k == 'pre' else 'در پایان'))
    if re.search(r'پو+ف|\bp+f+\b|\bpuff|\bphew|\bpfft?', low):
        where('puff')
    elif re.search(r'(^|\s)آ+ه(ی)?(\s|$|[.!،,])|\bsigh|(^|\s)هو+ف|هعی', low):
        where('sigh')
    elif re.search(r'نفس|\bbreath|\binhale|\bexhale', low):
        where('breath')
    m = re.search(r'(مکث|سکوت|pause|silence|فاصله)', low)
    if m:
        num = re.search(r'(\d+(?:\.\d+)?)\s*(ms|میلی|ثانیه|s\b|sec)?', low)
        val = 600
        if num:
            v = float(num.group(1)); unit = num.group(2) or ''
            val = int(v if (unit.startswith('ms') or unit.startswith('میلی') or v > 20) else v * 1000)
        if re.search(r'کمتر|کوتاه|less|shorter|بدون', low):
            val = -min(abs(val), 400)
        fx['pause_add'] = max(-600, min(3000, val))
        say.append('مکث بعد از دیالوگ %s%d میلی‌ثانیه' % ('+' if val > 0 else '−', abs(val)))
    for rx, en in DIR_STYLE:
        if re.search(rx, low) and en not in ins:
            if en == 'tired, exhausted' and fx.get('post') in ('puff', 'sigh') and not re.search(r'بخوان|بگو|لحن|حالت|صدا|read|tone|voice', low):
                continue                                               # «پوف از خستگی» = the puff carries it; the words stay
            ins.append(en)
    latin = re.sub(r'[^a-z ,]', ' ', low).strip()
    if not ins and not fx and len(latin) >= 6 and re.fullmatch(r'[a-z ,.\'!?-]+', low.strip()):
        ins.append(re.sub(r'\s+', ' ', latin)[:80])                   # an English direction goes to VoxCPM2 as it is
    salt = bool(re.search(r'دوباره|از نو|یه بار دیگه|یک بار دیگر|redo|again|retake', low)) and not ins
    if ins:
        say.append('برداشت‌های تازه با حالت: ' + ', '.join(ins))
    if salt:
        say.append('برداشت‌های تازه (بذر تازه، همان حالت)')
    return {'fx': fx, 'instruction': ', '.join(ins)[:120], 'regen': bool(ins or salt), 'salt': salt, 'say_fa': say,
            'understood': bool(fx or ins or salt)}


def text_key(text):
    return hashlib.sha1(re.sub(r'\s+', ' ', str(text or '')).strip().encode('utf-8')).hexdigest()[:12]


def load_directions(vd):
    try:
        j = json.load(open(os.path.join(vd, 'directions.json'), encoding='utf-8'))
        return j if isinstance(j, dict) else {}
    except Exception:
        return {}


def save_directions(vd, d):
    os.makedirs(vd, exist_ok=True)
    json.dump(d, open(os.path.join(vd, 'directions.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def apply_directions(items, dirs):
    """plan items + saved directions (by line text) -> fx / instruction / fresh seeds on the right lines"""
    for c in items:
        d = (dirs or {}).get(text_key(c['text']))
        if not d:
            continue
        c['fx'] = d.get('fx') or {}
        c['direction'] = d.get('note') or ''
        if d.get('instruction'):
            c['mode'] = 'control'
            c['instruction'] = '(' + d['instruction'] + ')'
            c['cfg'] = max(c.get('cfg') or 2.0, 2.0)
        if d.get('salt'):
            c['seed_salt'] = int(d['salt'])
        if d.get('instruction') or d.get('salt'):
            c['dir_tag'] = 'd' + hashlib.sha1(('%s|%s' % (d.get('instruction'), d.get('salt'))).encode('utf-8')).hexdigest()[:4]
    return items


def assemble(items, room=None, breaths=None, cfg=None):
    """items: [{'x': float32 @SR, 'pause_after_ms', 'hard_cut', 'breath_before', 'i'}] -> (audio, timeline[(i, start_s, end_s)])"""
    import numpy as np
    cfg = cfg or {}
    breaths = [b for b in (breaths or []) if b is not None and len(b) > SR * 0.12]
    vox = [it['x'] for it in items if it.get('x') is not None and len(it['x'])]
    if not vox:
        raise RuntimeError('NO_AUDIO')
    vdb = float(np.median([np.percentile(frame_db(x, SR), 90) for x in vox]))
    rng = np.random.default_rng(11)
    room_g = None
    if room is None or len(room) <= 2000:
        room = soft_noise(SR * 3)                                   # never digital zero, even without your room tone
    if room is not None and len(room) > 2000:
        rdb = float(np.median(frame_db(room, SR)))
        room_g = np.asarray(room, dtype=np.float32) * (10 ** (((vdb - float(cfg.get('vox_room_below') or 52)) - rdb) / 20))
    bgain_db = float(cfg.get('vox_breath_db') or 24)                 # breaths this many dB under the voice: very quiet
    out = [room_fill(room_g, int(SR * 0.25), rng)]
    tl, t, bi = [], len(out[0]), 0
    for k, it in enumerate(items):
        x = it.get('x')
        if x is None or not len(x):
            continue
        x = _fade(x, int(SR * 0.006), int(SR * (0.004 if it.get('hard_cut') else 0.025)))
        fx = it.get('fx') or {}
        if fx.get('pre'):                                            # 1.5.6: your direction on the takes desk
            nv = nonverbal(fx['pre'], vdb, breaths, seed=int(it.get('i') or 0))
            out.append(nv); t += nv.size
            g = room_fill(room_g, int(SR * 0.12), rng); out.append(g); t += g.size
        tl.append((it.get('i'), round(t / SR, 3), round((t + len(x)) / SR, 3)))
        out.append(x); t += len(x)
        if fx.get('post'):
            g = room_fill(room_g, int(SR * 0.14), rng); out.append(g); t += g.size
            nv = nonverbal(fx['post'], vdb, breaths, seed=int(it.get('i') or 0) + 101)
            out.append(nv); t += nv.size
        p = int(SR * max(0, (it.get('pause_after_ms') or 0) + int(fx.get('pause_add') or 0)) / 1000)
        nxt = items[k + 1] if k + 1 < len(items) else None
        if p or (nxt and nxt.get('breath_before')):
            seg = room_fill(room_g, max(p, int(SR * 0.45)) if (nxt and nxt.get('breath_before') and breaths) else p, rng)
            if nxt and nxt.get('breath_before') and breaths:
                b = np.asarray(breaths[bi % len(breaths)], dtype=np.float32); bi += 1
                bdb = float(np.percentile(frame_db(b, SR), 85))
                b = _fade(b * (10 ** (((vdb - bgain_db) - bdb) / 20)), int(SR * 0.03), int(SR * 0.05))
                end = max(0, seg.size - int(SR * 0.07))
                st = max(0, end - b.size)
                seg[st:st + min(b.size, end - st)] += b[:end - st]
            if seg.size:
                xf = min(int(SR * 0.012), seg.size // 2, len(out[-1]) // 2)
                if xf > 8:
                    seg[:xf] *= np.linspace(0, 1, xf)
                out.append(seg); t += seg.size
    out.append(room_fill(room_g, int(SR * 0.35), rng))
    return np.concatenate(out).astype(np.float32), tl


MASTER_PRE = ('highpass=f=80,deesser=i=0.35:m=0.5:f=0.5:s=o,equalizer=f=250:t=q:w=1.0:g=-1.5,'
              'equalizer=f=3200:t=q:w=1.2:g=1.5,acompressor=threshold=0.1:ratio=2.5:attack=10:release=120:makeup=1.5')


def _loud_json(stderr):
    m = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', stderr or '', re.S)
    return json.loads(m[-1]) if m else None


def loudness(ffmpeg, path, nowin=0):
    r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', '-i', path, '-af', 'loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json', '-f', 'null', '-'],
                       capture_output=True, timeout=300, creationflags=nowin)
    j = _loud_json(r.stderr.decode('utf-8', 'ignore'))
    return {'lufs': float(j['input_i']), 'tp': float(j['input_tp']), 'lra': float(j['input_lra'])} if j else None


def master(ffmpeg, src, dst, cfg=None, nowin=0):
    """broadcast-style chain + two-pass loudness. -> {'lufs','tp','lra'} of the result (an old ffmpeg without a filter: simpler chain)"""
    try:
        return _master(ffmpeg, src, dst, cfg, nowin)
    except RuntimeError:
        return _master(ffmpeg, src, dst, {**(cfg or {}), 'vox_master_chain': 'highpass=f=80,acompressor=threshold=0.1:ratio=2.5:attack=10:release=120'}, nowin)


def _master(ffmpeg, src, dst, cfg=None, nowin=0):
    cfg = cfg or {}
    I = float(cfg.get('vox_lufs') or -16); TP = float(cfg.get('vox_tp') or -1.5)
    pre = cfg.get('vox_master_chain') or MASTER_PRE
    r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', '-i', src, '-af', f'{pre},loudnorm=I={I}:TP={TP}:LRA=9:print_format=json', '-f', 'null', '-'],
                       capture_output=True, timeout=600, creationflags=nowin)
    j = _loud_json(r.stderr.decode('utf-8', 'ignore'))
    if j:
        ln = (f"loudnorm=I={I}:TP={TP}:LRA=9:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
              f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    else:
        ln = f'loudnorm=I={I}:TP={TP}:LRA=9'
    r = subprocess.run([ffmpeg, '-v', 'error', '-y', '-i', src, '-af', f'{pre},{ln},aresample={SR}', '-ar', str(SR), '-ac', '1',
                        '-c:a', 'pcm_s24le', dst], capture_output=True, timeout=600, creationflags=nowin)
    if r.returncode != 0 or not os.path.isfile(dst):
        raise RuntimeError('MASTER: ' + r.stderr.decode('utf-8', 'ignore')[-200:])
    return loudness(ffmpeg, dst, nowin)


# ---------------------------------------------------------------- the whole job
def _tail(x, words, text, min_s=2.5):
    """the last sentence(s) of a finished take + their exact text -> (audio, text) for the next chunk's prompt"""
    ss = sentences(text)
    if not words or not ss:
        return None
    for k in range(1, min(3, len(ss)) + 1):
        tail_txt = ' '.join(ss[-k:]); n = len(words_only(tail_txt))
        if n >= len(words) or n < 3:
            return None
        st = words[-n][1]
        seg = x[max(0, int((st - 0.06) * SR)):]
        if len(seg) >= SR * min_s:
            return seg, tail_txt
    return None


def render(plan_items, gen, out_dir, profiles, cfg=None, model=None, web=None, ffmpeg=None, nowin=0,
           progress=_say, stop=lambda: False, only=None, force=False):
    """plan -> takes/, best takes, raw assembly, master. Returns a report dict (also saved as voice/report.json).
    gen(req) -> float32 @SR. req: {speaker, text, mode, instruction, prompt_wav, prompt_text, ref_wav, cfg, steps, seed}
    profiles: {'narrator': prof, 'lumo': prof|None}"""
    import numpy as np
    cfg = cfg or {}
    vd = os.path.join(out_dir, 'voice'); tk = os.path.join(vd, 'takes'); os.makedirs(tk, exist_ok=True)
    rp = os.path.join(vd, 'report.json')
    old = {}
    if not force:
        try:
            old = {str(c['i']): c for c in json.load(open(rp, encoding='utf-8')).get('chunks', [])}
        except Exception:
            old = {}
    max_regen = int(cfg.get('vox_regen', 2) if cfg.get('vox_regen') is not None else 2)
    chain = cfg.get('vox_chain', True) is not False
    judge_on = bool(web) and cfg.get('vox_judge', True) is not False
    lumo_semis = float(cfg.get('vox_lumo_semis') or 3.5)
    rep = {'chunks': [], 'made': 0, 'reused': 0, 'check': [], 'judge': judge_on, 'started': time.time()}
    prev = None
    jfail = 0
    total = len(plan_items)
    for k, c in enumerate(plan_items):
        if stop():
            raise RuntimeError('STOPPED')
        spk = c['speaker']
        prof = profiles.get(spk) or profiles.get('narrator') or {}
        shift = lumo_semis if (spk == 'lumo' and not profiles.get('lumo')) else 0
        sig = plan_sig(c, prof.get('id', '') + ('s%.1f' % shift if shift else ''))
        bestp = os.path.join(vd, f"{c['i']:03d}_{spk}_BEST.wav")
        o = old.get(str(c['i']))
        if o and o.get('sig') == sig and os.path.isfile(bestp) and (not only or c['i'] not in only):
            x, _ = read_wav(bestp)
            rec = dict(o); rec['x'] = x
            rec['fx'] = c.get('fx') or {}; rec['direction'] = c.get('direction') or ''
            rep['chunks'].append(rec); rep['reused'] += 1
            if rec.get('issues'):
                rep['check'].append(c['i'])
            prev = rec
            progress(f'♻️ چانک {k + 1}/{total} از دفعه‌ی قبل آماده است')
            continue
        ref = os.path.join(prof.get('dir', ''), prof.get('ref_wav') or 'ref.wav') if prof.get('dir') else ''
        takes, want, n, regen, fails = [], int(c.get('takes') or 3), 0, 0, 0
        while n < want:
            if stop():
                raise RuntimeError('STOPPED')
            n += 1
            req = {'speaker': spk, 'text': c['text'], 'mode': c['mode'], 'instruction': c.get('instruction') or '',
                   'style': STYLE[spk], 'cfg': c['cfg'], 'steps': c['steps'],
                   'seed': 1009 * c['i'] + 31 * n + 7919 * int(c.get('seed_salt') or 0),
                   'ref_wav': ref if os.path.isfile(ref) else '', 'prompt_wav': '', 'prompt_text': ''}
            if c['mode'] == 'clone' and req['ref_wav']:
                tail = None
                if chain and prev and prev.get('speaker') == spk and 0 < (prev.get('pause_after_ms') or 0) <= 400 and prev.get('acc', 0) >= 0.97 and not shift:
                    tail = _tail(prev['x'], prev.get('words_best') or [], prev['text'])
                if tail:
                    tp = os.path.join(tk, f"_prompt_{c['i']:03d}.wav"); write_wav(tp, tail[0])
                    req.update(prompt_wav=tp, prompt_text=tail[1], chained=True)
                else:
                    req.update(prompt_wav=req['ref_wav'], prompt_text=prof.get('ref_text') or '')
            progress(f"🎙 چانک {k + 1}/{total} ({'لومو' if spk == 'lumo' else 'راوی'}) · برداشت {n}" + (f' · ♻️ {rep["reused"]} از قبل' if rep['reused'] else ''))
            x, err = None, None
            for attempt in (1, 2):                       # 1.5.2: one slow / failed take never ends the whole job
                try:
                    x = gen(req)
                    break
                except Exception as e:
                    err = e
                    if stop() or 'STOPPED' in str(e):
                        raise
                    print('!! vox take %d/%d chunk %d failed (%s): %s' % (n, want, c['i'], attempt, str(e)[:200]))
                    rep.setdefault('take_errors', []).append({'i': c['i'], 'take': n, 'err': str(e)[:160]})
                    if attempt == 1:
                        progress(f'⚠️ چانک {k + 1}/{total} · برداشت {n} جواب نداد؛ یک بار دیگر…')
            if x is None:
                fails += 1
                if not takes and fails >= 2:             # twice in a row with nothing usable: the engine itself is broken
                    raise RuntimeError('VOX_TAKE_FAILED: ' + str(err)[:200])
                if n == want and not takes:
                    want += 1                            # no usable take yet for this chunk: a fresh seed
                continue
            x = np.asarray(x, dtype=np.float32)
            if shift:
                x = pitch_shift(ffmpeg, x, shift, nowin, tk) if ffmpeg else x
            x = trim(x, SR, c.get('hard_cut'))
            m = measure(x, c, prof if not shift else {}, model)
            s, iss = score(m, c, prof if not shift else {})
            name = f"{c['i']:03d}_{spk}_{c['dir_tag'] + '_' if c.get('dir_tag') else ''}t{n}.wav"
            write_wav(os.path.join(tk, name), x)
            takes.append({'file': name, 'score': s, 'issues': iss, 'm': {kk: v for kk, v in m.items() if kk != 'words'}, 'words': m.get('words'),
                          'x': x, 'chained': bool(req.get('chained'))})
            if n == want and regen < max_regen and not any(not t['issues'] for t in takes):
                regen += 1; want += 1                       # every take still has a problem: one more (at most vox_regen)
        jd = None
        if judge_on and len(takes) >= 2:
            top = sorted(takes, key=lambda t: -t['score'])[:3]
            try:
                jd = judge_takes(web, c, [t['x'] for t in top])
                jfail = 0
            except Exception as e:
                jd = None; rep['judge_err'] = str(e)[:160]; jfail += 1
                if jfail >= 2 or re.search(r'NO_GEMINI_KEY|GEMINI_NET|GEMINI_LOCATION', str(e)):
                    judge_on = False; rep['judge_off'] = True   # no key / no road / quota: stop asking for this job
                    progress('👂 داور Gemini در دسترس نیست؛ فقط داوری خودکار محلی')
            if jd:
                for t, sc in zip(top, jd['scores']):
                    t['judge'] = sc
                    t['final'] = round(t['score'] + 0.04 * (sc - 7), 3)
                top[jd['best']]['final'] = top[jd['best']].get('final', top[jd['best']]['score']) + 0.03
        for t in takes:
            t.setdefault('final', t['score'])
        best = max(takes, key=lambda t: t['final'])
        if o and o.get('text') == c['text']:                 # 1.5.6: the takes of before stay on the desk (you may like one more)
            new = {t['file'] for t in takes}
            keep = [dict(t, old=True) for t in o.get('takes') or [] if t.get('file') not in new and os.path.isfile(os.path.join(tk, t.get('file') or ''))]
            takes = takes + keep[:9]
        write_wav(bestp, best['x'])
        rec = {'i': c['i'], 'speaker': spk, 'text': c['text'], 'sig': sig, 'pause_after_ms': c['pause_after_ms'],
               'hard_cut': c.get('hard_cut'), 'breath_before': c.get('breath_before'), 'mode': c['mode'],
               'best': best['file'], 'score': best['final'], 'issues': best['issues'], 'acc': best['m'].get('acc', 1.0),
               'wpm': best['m'].get('wpm'), 'sim': best['m'].get('sim'), 'st_std': best['m'].get('st_std'),
               'judge_notes': (jd or {}).get('notes', ''), 'words_best': best.get('words') or [], 'x': best['x'],
               'fx': c.get('fx') or {}, 'direction': c.get('direction') or '', 'instruction': c.get('instruction') or '',
               'takes': [{kk: v for kk, v in t.items() if kk not in ('x', 'words')} for t in takes]}
        rep['chunks'].append(rec); rep['made'] += 1
        if best['issues']:
            rep['check'].append(c['i'])
        prev = rec
        _checkpoint(rp, rep, old)
    return finish(rep, vd, profiles, cfg, ffmpeg, nowin, web, progress)


def finish(rep, vd, profiles, cfg, ffmpeg, nowin=0, web=None, progress=_say):
    """assemble the chosen takes + master + report.json (also used after the user picks another take on the review page)"""
    import numpy as np
    prof = profiles.get('narrator') or {}
    room = br = None
    if prof.get('dir'):
        try:
            room, _ = read_wav(os.path.join(prof['dir'], 'room.wav'))
        except Exception:
            room = None
        br = []
        for k in range(1, 9):
            p = os.path.join(prof['dir'], f'breath_{k:02d}.wav')
            if os.path.isfile(p):
                br.append(read_wav(p)[0])
    if cfg.get('vox_breaths', True) is False:
        br = []
    for c in rep['chunks']:
        if c.get('x') is None:
            c['x'] = read_wav(os.path.join(vd, 'takes', c['best']))[0] if os.path.isfile(os.path.join(vd, 'takes', c['best'])) else None
    progress('🎚 چسباندن چانک‌ها با صدای اتاق و نفس…')
    audio, tl = assemble(rep['chunks'], room, br, cfg)
    raw = os.path.join(vd, '_ASSEMBLED_raw.wav'); write_wav(raw, audio)
    out = {'raw': raw, 'timeline': tl}
    msrc = raw; ac = audio
    if cfg.get('vox_clean', True) is not False:          # 1.5.0 final cleanup: rumble out, dull highs filled, sharp s tamed
        try:
            import voxclean
            progress('🧽 پاک‌سازی نهایی صدا…')
            ac, steps = voxclean.final_clean(audio, SR, cfg)
            if not steps:
                ac = audio
            else:
                msrc = os.path.join(vd, '_ASSEMBLED_clean.wav'); write_wav(msrc, np.asarray(ac, dtype=np.float32))
                out['clean'] = steps
        except Exception as e:
            out['clean_err'] = str(e)[:160]
    try:
        import voxmos
        mo = voxmos.score(ac, SR)
        if mo:
            out['mos'] = mo
    except Exception:
        pass
    if ffmpeg:
        progress('🎛 مستر صدا (−۱۶ LUFS)…')
        mp = os.path.join(vd, 'voice_master.wav')
        try:
            out['loud'] = master(ffmpeg, msrc, mp, cfg, nowin); out['master'] = mp
        except Exception as e:
            out['master_err'] = str(e)[:200]
    if web and not rep.get('judge_off') and cfg.get('vox_judge', True) is not False and cfg.get('vox_judge_final', True) is not False:
        try:
            progress('👂 Gemini کل صدا را گوش می‌دهد…')
            jf = judge_final(web, audio)
            if jf:
                out['final_judge'] = {'score': jf.get('score'), 'summary_fa': str(jf.get('summary_fa') or '')[:400], 'issues': []}
                for it in (jf.get('issues') or [])[:6]:
                    try:
                        t = float(it.get('t'))
                    except (TypeError, ValueError):
                        continue
                    ci = next((i for i, a, b in tl if a - 0.3 <= t <= b + 0.3), None)
                    out['final_judge']['issues'].append({'t': t, 'what': str(it.get('what') or '')[:120], 'chunk': ci})
        except Exception as e:
            out['judge_err'] = str(e)[:160]
    rep.update(out)
    rep['finished'] = time.time()
    save = {k: v for k, v in rep.items() if k != 'chunks'}
    save['chunks'] = [{k: v for k, v in c.items() if k != 'x'} for c in rep['chunks']]
    json.dump(save, open(os.path.join(vd, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    return save


def choose(vd, i, take_file, profiles, cfg, ffmpeg, nowin=0, progress=_say):
    """review page: use another take for chunk i, then assemble + master again (no GPU)"""
    return choose_many(vd, [(i, take_file)], profiles, cfg, ffmpeg, nowin, progress)


def choose_many(vd, picks, profiles, cfg, ffmpeg, nowin=0, progress=_say, fx=None):
    """1.5.6 takes desk: several ticks at once (one assemble + master for all of them); fx = {i: {pre, post, pause_add}}"""
    rep = json.load(open(os.path.join(vd, 'report.json'), encoding='utf-8'))
    byi = {int(c['i']): c for c in rep['chunks']}
    for i, take_file in picks or []:
        c = byi.get(int(i))
        if c is None:
            raise RuntimeError('NO_CHUNK')
        t = next((t for t in c.get('takes') or [] if t['file'] == take_file), None)
        src = os.path.join(vd, 'takes', str(take_file or ''))
        if not t or not os.path.isfile(src):
            raise RuntimeError('NO_TAKE')
        c['best'] = take_file; c['score'] = t.get('final', t['score']); c['issues'] = t['issues']; c['picked_by_user'] = True
        x, _ = read_wav(src)
        write_wav(os.path.join(vd, f"{int(c['i']):03d}_{c['speaker']}_BEST.wav"), x)
    for i, f in (fx or {}).items():
        if int(i) in byi:
            byi[int(i)]['fx'] = f or {}
    rep['check'] = [c['i'] for c in rep['chunks'] if c.get('issues') and not c.get('picked_by_user')]
    for c in rep['chunks']:
        c['x'] = None
    return finish(rep, vd, profiles, {**cfg, 'vox_judge_final': False}, ffmpeg, nowin, None, progress)
