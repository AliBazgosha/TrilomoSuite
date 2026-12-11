"""1.9: who speaks when.

Voice chunks (VoxCPM2 etc.) live in one sub-folder per speaker:   <voices>/<speaker>/*.wav
They are found inside the final mixed voice-over by cross-correlation:
  1. coarse: loudness envelopes (100 per second) -> a few candidate places
  2. fine:   the real waveform (16 kHz) around each candidate -> exact place + similarity score
Takes that are not used in the mix are simply not found (low score).
Without a voices folder, speaker labels in the script ("LUMO: ...") give the Lumo parts from the word timing.
"""
import os, re, json
import numpy as np

SR = 16000
HOP = 160                       # envelope: 100 per second
AUDIO_EXT = ('.wav', '.flac', '.mp3', '.ogg', '.m4a', '.aiff', '.aif')
LABEL_RE = re.compile(r'^\s*([A-Za-z][A-Za-z ._-]{0,20}?)\s*:\s*(.*)$')
MIN_SCORE = 0.35


def _nat(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def list_chunks(root):
    """-> [(speaker, path)] (speaker = sub-folder name), natural order inside each folder"""
    out = []
    if not root or not os.path.isdir(root):
        return out
    for d in sorted(os.listdir(root), key=_nat):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            continue
        for f in sorted(os.listdir(p), key=_nat):
            if f.lower().endswith(AUDIO_EXT) and not f.startswith('.'):
                out.append((d, os.path.join(p, f)))
    return out


def lumo_speaker(names, wanted=None):
    """which speaker folder is Lumo: the name given in the panel, else a folder called *lumo*"""
    names = list(dict.fromkeys(names))
    if wanted:
        for n in names:
            if n.lower() == str(wanted).lower():
                return n
    for n in names:
        if 'lumo' in n.lower():
            return n
    return None


def _env(x):
    n = len(x) // HOP
    if n <= 0:
        return np.zeros(1, np.float32)
    e = np.sqrt(np.mean(x[:n * HOP].reshape(n, HOP) ** 2, axis=1) + 1e-10)
    return np.sqrt(e).astype(np.float64)          # compressed: quiet syllables count too


def _ncc(x, c):
    """normalised cross-correlation of template c along x (valid positions only)"""
    n, m = len(x), len(c)
    if m < 4 or n < m:
        return np.zeros(max(1, n - m + 1))
    c = c - c.mean()
    cn = np.sqrt((c * c).sum()) + 1e-12
    L = 1 << int(np.ceil(np.log2(n + m)))
    num = np.fft.irfft(np.fft.rfft(x, L) * np.conj(np.fft.rfft(c, L)), L)[:n - m + 1]
    cs = np.concatenate([[0.0], np.cumsum(x)])
    cs2 = np.concatenate([[0.0], np.cumsum(x * x)])
    s1 = cs[m:] - cs[:-m]
    s2 = cs2[m:] - cs2[:-m]
    var = np.maximum(s2 - s1 * s1 / m, 1e-12)
    return num / (cn * np.sqrt(var))


def _fine(mix, ch, t_guess, win=0.06):
    """exact sample offset near t_guess (seconds) + cosine similarity there"""
    m = len(ch)
    a = max(0, int((t_guess - win) * SR))
    b = min(len(mix), int((t_guess + win) * SR) + m)
    seg = mix[a:b]
    if len(seg) < m:
        return None, 0.0
    r = _ncc(seg.astype(np.float64), ch.astype(np.float64))
    k = int(np.argmax(r))
    return (a + k) / SR, float(r[k])


def _speech_span(ch):
    """where the speech is inside a chunk (chunks often have silence at the ends)"""
    e = _env(ch)
    if not len(e) or e.max() <= 0:
        return 0.0, len(ch) / SR
    thr = e.max() * 0.18                          # ~ -30 dB on the compressed envelope
    on = np.where(e > thr)[0]
    if not len(on):
        return 0.0, len(ch) / SR
    return float(max(0, on[0] - 2) * HOP / SR), float(min(len(e), on[-1] + 3) * HOP / SR)


def locate(mix_path, root, load=None, log=print, cache_path=None):
    """-> list of {spk, file, t0, t1, s0, s1, score} sorted by time (t = chunk, s = speech inside it)"""
    chunks = list_chunks(root)
    if not chunks:
        return []
    sig = [os.path.getsize(mix_path), int(os.path.getmtime(mix_path))] + \
          [[os.path.relpath(p, root), os.path.getsize(p), int(os.path.getmtime(p))] for _, p in chunks]
    if cache_path and os.path.exists(cache_path):
        try:
            c = json.load(open(cache_path, encoding='utf-8'))
            if c.get('sig') == sig and c.get('root') == os.path.abspath(root):
                log('speakers: unchanged voice chunks -> cached result')
                return c['chunks']
        except Exception:
            pass
    if load is None:
        from .align import load_audio as load
    mix = load(mix_path).astype(np.float32)
    menv = _env(mix)
    found = []
    for spk, p in chunks:
        try:
            ch = load(p).astype(np.float32)
        except Exception as e:
            log(f'speakers: cannot read {os.path.basename(p)}: {e}')
            continue
        if len(ch) < SR * 0.15 or len(ch) > len(mix):
            continue
        cenv = _env(ch)
        r = _ncc(menv, cenv)
        cand = []
        rr = r.copy()
        for _ in range(4):                        # best few envelope matches, at least 0.3 s apart
            k = int(np.argmax(rr))
            if rr[k] < 0.25:
                break
            cand.append(k)
            rr[max(0, k - 30):k + 30] = -1
        best = (None, 0.0)
        for k in cand:
            t, s = _fine(mix, ch, k * HOP / SR)
            if t is not None and s > best[1]:
                best = (t, s)
        if best[0] is None or best[1] < MIN_SCORE:
            continue
        a, b = _speech_span(ch)
        t0 = best[0]
        found.append({'spk': spk, 'file': os.path.relpath(p, root), 't0': round(t0, 3), 't1': round(t0 + len(ch) / SR, 3),
                      's0': round(t0 + a, 3), 's1': round(t0 + b, 3), 'score': round(best[1], 3)})
    # two takes of the same line found at the same place: keep the better one
    found.sort(key=lambda d: -d['score'])
    keep = []
    for d in found:
        if any(min(d['s1'], k['s1']) - max(d['s0'], k['s0']) > 0.5 * (d['s1'] - d['s0']) for k in keep):
            continue
        keep.append(d)
    keep.sort(key=lambda d: d['t0'])
    log(f'speakers: {len(keep)} of {len(chunks)} voice chunks found in the voice-over'
        + (' (' + ', '.join(f'{n}: {sum(1 for d in keep if d["spk"] == n)}' for n in dict.fromkeys(s for s, _ in chunks)) + ')'))
    if cache_path:
        try:
            json.dump({'sig': sig, 'root': os.path.abspath(root), 'chunks': keep}, open(cache_path, 'w', encoding='utf-8'))
        except OSError:
            pass
    return keep


# ------------------------------------------------------------------ script speaker labels
STAGE_RE = re.compile(r"^\s*[\*_\[\(>#\-\u2022]*\s*(?:narrator'?s?\s*)?hand\s*[\*_\]\)]*\s*(?::|\s[-\u2014]\s)", re.I)


def split_labels(script):
    """'LUMO: hi' lines -> (clean script, [speaker per normalised word] or None when the script has no labels)"""
    from .align import normalize
    if not script:
        return script, None
    lines, spk_words, cur, any_label = [], [], 'narrator', False
    for line in script.splitlines():
        if STAGE_RE.match(line):                  # 1.3.5: "HAND: pat" = the Narrator's hand, a silent stage direction (not a speaker)
            continue
        m = LABEL_RE.match(line)
        if m and len(m.group(1).split()) <= 2 and m.group(1).strip().upper() == m.group(1).strip():
            cur = m.group(1).strip().lower()      # labels are written in capitals: LUMO:, NARRATOR:
            line = m.group(2)
            any_label = True
        elif line.strip() == '':
            cur = 'narrator' if any_label else cur
        lines.append(line)
        from .scripttags import TAG_RE
        spk_words += [cur] * len(normalize(TAG_RE.sub(' ', line)))     # [face=..] codes are not words
    return '\n'.join(lines), (spk_words if any_label else None)


def ranges_from_words(phonemes, spk_words, who):
    """time ranges where speaker `who` talks (from aligned phonemes: each has the word index wi)"""
    if not spk_words:
        return []
    rs = []
    for p in phonemes:
        wi = p.get('wi', -1)
        if 0 <= wi < len(spk_words) and who in spk_words[wi]:
            rs.append([p['t0'], p['t1']])
    return merge(rs, gap=0.35)


def ranges_from_chunks(chunks, who):
    return merge([[c['s0'], c['s1']] for c in chunks if c['spk'] == who], gap=0.05)


def merge(rs, gap=0.0):
    out = []
    for a, b in sorted(rs):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [[round(float(a), 3), round(float(b), 3)] for a, b in out]


def inside(t, rs, pad=0.0):
    for a, b in rs:
        if a - pad <= t <= b + pad:
            return True
    return False


# ------------------------------------------------------------------ presence (when Lumo is on screen)
PRE, POST, JOIN = 0.45, 1.3, 1.0


def auto_presence(lumo, dur):
    """Lumo appears a moment before his line and leaves (with a wave) a moment after it"""
    rs = merge([[max(0.0, a - PRE), min(dur, b + POST)] for a, b in lumo], gap=JOIN)
    return [[round(float(a), 3), round(float(b - a), 3), 'slide', 'slide'] for a, b in rs]
