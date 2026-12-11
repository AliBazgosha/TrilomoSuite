"""1.5.0: cleaning a voice with numpy only (no extra packages).

- analyze(x, sr)   -> what the recording needs: noise floor / SNR, reverb time, real bandwidth, clipping
- denoise(x, sr)   -> spectral noise reduction with a gentle floor (no "underwater" musical noise)
- dereverb(x, sr)  -> late-reverb suppression (a room's tail is predicted from the past and removed)
- hf_fill(x, sr)   -> the missing top octave of a phone / codec recording rebuilt from the octave below
- deess(x, sr)     -> sharp s / sh tamed only where they stick out
- clean_ref(...)   -> the reference clip for voice cloning: only the steps it needs, never more
- final_clean(...) -> the finished narration: hum / rumble out, de-ess, missing highs filled

Cloning copies everything in the reference (noise, room, a dull phone sound), so a cleaner reference = a cleaner voice.
Every step is measured first and skipped when it is not needed: over-cleaning damages a voice more than a little noise does.
"""
import math

import numpy as np

N_FFT = 2048
HOP = 512


# ---------------------------------------------------------------- STFT
def _win(n):
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)).astype(np.float32)


def stft(x, n_fft=N_FFT, hop=HOP):
    x = np.asarray(x, np.float32)
    pad = n_fft // 2
    xp = np.pad(x, (pad, pad + n_fft), mode='reflect' if len(x) > pad + 1 else 'constant')
    n = 1 + (len(xp) - n_fft) // hop
    w = _win(n_fft)
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    return np.fft.rfft(xp[idx] * w, axis=1).astype(np.complex64)


def istft(S, length, n_fft=N_FFT, hop=HOP):
    w = _win(n_fft)
    fr = np.fft.irfft(S, n=n_fft, axis=1).astype(np.float32) * w
    n = S.shape[0]
    out = np.zeros(hop * (n - 1) + n_fft, np.float32)
    norm = np.zeros_like(out)
    for i in range(n):                                  # overlap-add (frames are few: ~94 per second at 48 kHz)
        out[i * hop:i * hop + n_fft] += fr[i]
        norm[i * hop:i * hop + n_fft] += w * w
    out /= np.maximum(norm, 1e-6)
    pad = n_fft // 2
    return out[pad:pad + length]


def _smooth(a, k, axis):
    if k <= 1:
        return a
    ker = np.ones(k, np.float32) / k
    return np.apply_along_axis(lambda v: np.convolve(v, ker, mode='same'), axis, a)


# ---------------------------------------------------------------- measuring
def frame_db(x, sr, ms=20):
    n = max(1, int(sr * ms / 1000))
    m = len(x) // n
    if m < 1:
        return np.array([-100.0])
    f = np.asarray(x[:m * n], np.float32).reshape(m, n)
    return 10 * np.log10((f * f).mean(1) + 1e-10)


def analyze(x, sr):
    """-> {'snr_db', 'noise_db', 'speech_db', 't60', 'bw_hz', 'clip', 'dur'}"""
    x = np.asarray(x, np.float32)
    out = {'dur': round(len(x) / float(sr), 2)}
    fd = frame_db(x, sr)
    noise = float(np.percentile(fd, 8)); speech = float(np.percentile(fd, 90))
    out.update(noise_db=round(noise, 1), speech_db=round(speech, 1), snr_db=round(speech - noise, 1))
    out['clip'] = round(float((np.abs(x) > 0.985).mean()), 5)
    out['bw_hz'] = bandwidth(_excerpt(x, sr, 30), sr)       # 30 s of speech tell the bandwidth (and keep memory small)
    out['t60'] = round(_t60(fd, ms=20), 2)
    return out


def bandwidth(x, sr):
    """the real top of the voice. A phone / codec / low-rate recording has a STEEP wall (20+ dB within ~1 kHz)
    in the spectrum of its loud frames; a natural voice (even in a reverberant room) only rolls off slowly.
    -> the wall's frequency, or the highest frequency still within 70 dB of the speech band when there is none."""
    S = np.abs(stft(x)) ** 2
    e = S.sum(1)
    f = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    if len(e) < 4:
        return int(sr / 2)
    loud = S[e >= np.percentile(e, 70)].mean(0)       # a codec cut removes the hiss above it too: the raw spectrum shows the wall
    ld = 10 * np.log10(_smooth(loud[None, :], 5, 1)[0] + 1e-14)
    ref = ld[(f > 300) & (f < 3000)].mean()
    df = sr / float(N_FFT)
    nb, na = int(500 / df), int(1200 / df)
    best, at = 0.0, None
    for i in range(int(2500 / df), len(f) - na - 2):
        below = ld[i - nb:i - int(80 / df)].mean()
        above = ld[i + int(80 / df):i + na].mean()
        rest = np.percentile(ld[i + int(80 / df):], 90)
        d = below - above
        if d > best and rest < below - 10:             # a wall, and nothing comes back above it
            best, at = d, i
    if at is not None and best >= 20:
        return int(f[at])
    idx = np.nonzero(ld > ref - 70)[0]
    return int(f[idx.max()]) if len(idx) else int(sr / 2)


def _stationary(x, sr):
    """0..1: how steady the quiet parts are. Hiss / hum / fan = steady (1); reverb tails / breaths = they come and go (0)"""
    S = np.abs(stft(x[:int(sr * 60)])) ** 2
    e = S.sum(1)
    q = S[e <= np.percentile(e, 20)]
    if len(q) < 6:
        return 1.0
    ed = 10 * np.log10(q.sum(1) + 1e-14)
    spread = float(np.percentile(ed, 90) - np.percentile(ed, 10))   # steady noise: ~1-3 dB, decaying tails: 10+ dB
    return float(np.clip((10.0 - spread) / 7.0, 0, 1))


def _t60(fd, ms=20):
    """reverb time from how fast the level falls right after speech stops (median of the clean offsets)"""
    hi = np.percentile(fd, 85); lo = np.percentile(fd, 10)
    if hi - lo < 8:
        return 0.0
    slopes = []
    i = 1
    n = len(fd)
    while i < n - 8:
        if fd[i - 1] > hi - 6 and fd[i] < fd[i - 1] - 1:            # the level starts falling from a loud frame
            j = i
            while j < n - 1 and fd[j + 1] < fd[j] + 0.5 and fd[j] > lo + 3:
                j += 1
            k = j - i
            if k >= 3:
                drop = fd[i - 1] - fd[j]
                if drop > 6:
                    slopes.append(drop / (k * ms / 1000.0))          # dB per second
            i = j + 1
        else:
            i += 1
    if len(slopes) < 3:
        return 0.0
    s = float(np.median(slopes))
    return min(2.0, 60.0 / s) if s > 0 else 0.0


# ---------------------------------------------------------------- cleaning steps
def denoise(x, sr, noise=None, strength=1.0, floor_db=-16, minstat=False, noise_psd=None):
    """spectral subtraction (Wiener gain) from the noise of the quietest frames or of a given room tone;
    gains smoothed over time and frequency and never below floor_db -> no warbling, no swallowed word ends"""
    x = np.asarray(x, np.float32)
    S = stft(x); P = np.abs(S) ** 2
    if noise_psd is not None:
        Np = np.asarray(noise_psd, np.float32)
    elif noise is not None and len(noise) > N_FFT * 2:
        Np = (np.abs(stft(noise)) ** 2).mean(0)
    elif minstat:                                        # minimum statistics: per band, the level it never goes below
        Np = np.percentile(P, 6, axis=0) * 1.8           # (reverb tails and breaths come and go; steady noise stays)
    else:
        e = P.sum(1)
        q = P[e <= np.percentile(e, 12)]
        Np = q.mean(0) if len(q) else P.min(0)
    Np = _smooth(Np[None, :], 5, 1)[0] * strength + 1e-12
    # decision-directed Wiener (Ephraim-Malah): the a-priori SNR follows the speech smoothly -> no musical noise
    gam = P / Np[None, :]
    G = np.empty_like(P, dtype=np.float32)
    g_prev = np.ones(P.shape[1], np.float32); gam_prev = np.ones(P.shape[1], np.float32)
    for i in range(P.shape[0]):
        xi = 0.98 * (g_prev ** 2) * gam_prev + 0.02 * np.maximum(gam[i] - 1.0, 0.0)
        xi = np.maximum(xi, 10 ** (-25 / 10.0))
        g = xi / (1.0 + xi)
        G[i] = g; g_prev = g; gam_prev = gam[i]
    G = _smooth(G, 3, 1)
    fl = 10 ** (floor_db / 20.0)
    G = np.maximum(G, fl)
    return istft(S * G, len(x))


def noise_psd(x, sr, block_s=20):
    """the hiss spectrum of a long recording, block by block (memory stays small): mean of each block's quietest frames"""
    acc, cnt = None, 0
    n = int(block_s * sr)
    for i in range(0, max(1, len(x)), n):
        seg = x[i:i + n]
        if len(seg) < N_FFT * 4:
            continue
        P = np.abs(stft(seg)) ** 2
        e = P.sum(1)
        q = P[e <= np.percentile(e, 12)]
        if len(q):
            acc = q.sum(0) if acc is None else acc + q.sum(0); cnt += len(q)
    return (acc / cnt).astype(np.float32) if cnt else None


def blockwise(fn, x, sr, block_s=20.0, ov_s=0.5):
    """run a step on a long recording in overlapping blocks with crossfades (a 3-minute file no longer needs a gigabyte)"""
    x = np.asarray(x, np.float32)
    n, ov = int(block_s * sr), int(ov_s * sr)
    if len(x) <= n + 2 * ov:
        return fn(x)
    out = np.zeros_like(x)
    wsum = np.zeros_like(x)
    for s0 in range(0, len(x), n):
        a, b = max(0, s0 - ov), min(len(x), s0 + n + ov)
        y = fn(x[a:b])
        w = np.ones(b - a, np.float32)
        if a > 0:
            w[:2 * ov] = np.linspace(0, 1, 2 * ov)
        if b < len(x):
            w[-2 * ov:] = np.minimum(w[-2 * ov:], np.linspace(1, 0, 2 * ov))
        out[a:b] += y[:b - a] * w; wsum[a:b] += w
    return out / np.maximum(wsum, 1e-6)


def dereverb(x, sr, t60=None, delay_ms=50, floor_db=-12):
    """late reverberation: the energy that should still ring from delay_ms ago (decaying at the room's rate) is removed"""
    x = np.asarray(x, np.float32)
    if t60 is None:
        t60 = _t60(frame_db(x, sr))
    if not t60 or t60 < 0.25:
        return x
    S = stft(x); P = np.abs(S) ** 2
    d = max(1, int(round(delay_ms / 1000.0 * sr / HOP)))
    decay = math.exp(-2 * 6.9078 * (d * HOP / float(sr)) / t60)
    late = np.zeros_like(P)
    late[d:] = decay * _smooth(P, 3, 0)[:-d]
    G = np.maximum(1.0 - late / (P + 1e-12), 0.0)
    G = _smooth(G, 3, 1)
    fl = 10 ** (floor_db / 20.0)
    G = fl + (1 - fl) * G
    return istft(S * G, len(x))


def hf_fill(x, sr, bw_hz=None, top_hz=None, level=0.45):
    """bandwidth extension: a dull recording (cut at 4 / 5.5 / 8 / 11 kHz) gets its next octave back.
    Harmonics made from the octave below the cut (full-wave rectified = even harmonics, like air and sibilance),
    shaped to continue the voice's own spectral slope, only where the voice is."""
    x = np.asarray(x, np.float32)
    if bw_hz is None:
        bw_hz = analyze(x, sr)['bw_hz']
    nyq = sr / 2.0
    if bw_hz >= min(nyq * 0.9, 14000) or bw_hz < 2500:
        return x
    top = min(nyq * 0.95, top_hz or 2 * bw_hz, 18000)
    f = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    S = stft(x)
    band = (f >= bw_hz * 0.5) & (f < bw_hz * 0.98)
    src = istft(np.where(band[None, :], S, 0), len(x))
    exc = np.abs(src) - np.abs(src).mean()               # rectified: energy moved one octave up
    E = stft(exc)
    new = (f >= bw_hz) & (f <= top)
    if not new.any():
        return x
    # per frame: the level at the cut edge, continued with a gentle fall (-9 dB per octave above the cut)
    edge = (f >= bw_hz * 0.8) & (f < bw_hz * 0.98)
    ref = np.abs(S[:, edge]).mean(1, keepdims=True)
    el = np.abs(E[:, new]).mean(1, keepdims=True) + 1e-9
    slope = (f[new] / bw_hz) ** (-1.5)
    gain = (level * ref / el) * slope[None, :]
    add = np.zeros_like(S)
    add[:, new] = E[:, new] * gain
    # fade in over the first 300 Hz above the cut (no step in the spectrum)
    ramp = np.clip((f[new] - bw_hz) / 300.0, 0, 1)
    add[:, new] *= ramp[None, :]
    return istft(S + add, len(x))


def deess(x, sr, lo=5000, hi=10000, thresh_db=6.0, max_cut_db=8.0):
    """the s / sh band is turned down only in frames where it stands far above the rest of the voice"""
    x = np.asarray(x, np.float32)
    if sr / 2.0 < lo + 500:
        return x
    S = stft(x); P = np.abs(S) ** 2
    f = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    sb = (f >= lo) & (f < min(hi, sr / 2.0)); body = (f >= 200) & (f < 4000)
    es = 10 * np.log10(P[:, sb].mean(1) + 1e-12); eb = 10 * np.log10(P[:, body].mean(1) + 1e-12)
    over = es - eb
    base = float(np.median(over))
    cut = np.clip(over - base - thresh_db, 0, max_cut_db)
    cut = _smooth(cut[:, None], 3, 0)[:, 0]
    g = 10 ** (-cut / 20.0)
    G = np.ones_like(P, dtype=np.float32)
    G[:, sb] = g[:, None]
    return istft(S * G, len(x))


def highpass(x, sr, hz=70):
    """rumble / hum / DC below the voice out (bins below hz, soft edge)"""
    x = np.asarray(x, np.float32)
    S = stft(x)
    f = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    g = np.clip((f - hz * 0.6) / (hz * 0.4), 0, 1)
    return istft(S * g[None, :], len(x))


# ---------------------------------------------------------------- recipes
def _excerpt(x, sr, secs=12.0):
    """the most speech-dense stretch (for trying the steps quickly)"""
    n = int(secs * sr)
    if len(x) <= n:
        return x
    fd = frame_db(x, sr, 100)
    th = np.percentile(fd, 60)
    k = int(secs * 10)
    act = np.convolve((fd > th).astype(np.float32), np.ones(k), mode='valid')
    i = int(np.argmax(act)) * int(sr * 0.1)
    return x[i:i + n]


def clean_ref(x, sr, room=None, log=None, judge=None):
    """the reference recording for cloning. -> (cleaned, report).
    Each step only when the measurement says the recording needs it; with a judge (x, sr -> MOS ovr, e.g. DNSMOS) each
    step must also not make the voice sound worse to it - otherwise it is dropped. Steps are decided on a 12 s excerpt,
    then applied to the whole recording."""
    x = np.asarray(x, np.float32)
    a = analyze(x, sr)
    rep = {'before': a, 'steps': [], 'tried': []}
    ex = _excerpt(x, sr)
    plan = []
    if a['t60'] >= (0.35 if judge else 0.5):
        plan.append(('dereverb', lambda y: dereverb(y, sr, a['t60'], delay_ms=80, floor_db=-8), 0.02, 'dereverb %.2fs' % a['t60']))
    if a['snr_db'] < 40:
        st = _stationary(x, sr) >= 0.5
        if st:
            npsd = (np.abs(stft(room)) ** 2).mean(0) if room is not None and len(room) > N_FFT * 2 else noise_psd(x, sr)
            plan.append(('denoise', lambda y: denoise(y, sr, None, strength=1.0, floor_db=-18 if a['snr_db'] < 25 else -15, noise_psd=npsd),
                         -0.005, 'denoise (snr %.0f dB)' % a['snr_db']))
        elif judge:                                      # gaps hold room tails / breaths: only with a judge to check it
            plan.append(('denoise', lambda y: denoise(y, sr, None, strength=0.7, floor_db=-14, minstat=True),
                         0.0, 'denoise floor (snr %.0f dB)' % a['snr_db']))
    if a['bw_hz'] < min(sr / 2.0 * 0.9, 14000):
        bw = a['bw_hz']
        plan.append(('hf', lambda y: hf_fill(y, sr, bw, level=0.3), -0.03, 'hf fill above %d Hz' % bw))
    cur = judge(ex, sr) if judge else None
    rep['mos_before'] = cur
    keep = []
    for name, fn, need, label in plan:
        if judge and cur is not None:
            try:
                ey = fn(ex); m = judge(ey, sr)
            except Exception:
                m = None
            rep['tried'].append([name, cur, m])
            if m is None or m < cur + need:
                continue
            ex, cur = ey, m
        keep.append((fn, label))
    y = x
    for fn, label in keep:
        y = blockwise(fn, y, sr); rep['steps'].append(label)
    y = blockwise(lambda z: highpass(z, sr, 65), y, sr)
    pk = float(np.abs(y).max()) or 1.0
    if pk > 0.97:
        y = y * (0.95 / pk)
    rep['after'] = analyze(y, sr)
    rep['mos_after'] = cur
    if log:
        log(rep)
    return y.astype(np.float32), rep


def final_clean(x, sr, cfg=None):
    """the assembled narration before mastering: rumble out, highs filled if the engine is dull, gentle de-ess"""
    cfg = cfg or {}
    x = np.asarray(x, np.float32)
    if cfg.get('vox_clean', True) is False or x.size < sr // 2:
        return x, []
    steps = []
    y = blockwise(lambda z: highpass(z, sr, 70), x, sr); steps.append('highpass 70 Hz')
    bw = bandwidth(_excerpt(y, sr, 30), sr)
    if bw < min(sr / 2.0 * 0.9, 13000):
        y = blockwise(lambda z: hf_fill(z, sr, bw), y, sr); steps.append('hf fill above %d Hz' % bw)
    y = blockwise(lambda z: deess(z, sr), y, sr); steps.append('de-ess')
    return y.astype(np.float32), steps
