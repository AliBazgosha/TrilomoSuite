"""Audio loading + English forced alignment (wav2vec2 CTC, character level),
then letter->phoneme mapping so every phoneme gets a start/end time.

Works with or without a transcript: without one, the same model transcribes
the audio first (greedy CTC), then aligns.
"""
import os, re, subprocess, json
import numpy as np

SR = 16000
FRAME = 320 / SR          # wav2vec2 frame = 20 ms

# ----------------------------------------------------------------- audio
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def load_audio(path):
    """Any format ffmpeg reads -> mono float32 @16 kHz."""
    cmd = [ffmpeg_exe(), '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-']
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


# ----------------------------------------------------------------- model
_bundle = None
MODEL_FILE = 'wav2vec2_fairseq_base_ls960_asr_ls960.pth'


def _model():
    global _bundle
    if _bundle is None:
        import torch, torchaudio
        torch.set_num_threads(max(1, os.cpu_count() or 1))
        b = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        f = os.path.join(torch.hub.get_dir(), 'checkpoints', MODEL_FILE)
        if not os.path.exists(f):
            raise RuntimeError('Speech model is missing (' + f + ').\nTrilomo > Settings > Lumo > install the Lumo engine '
                               '(or put the 4 speech-model files *_model.part1..4 in the "models" folder first).')
        _bundle = (b.get_model().eval(), b.get_labels())
    return _bundle


def emissions(wav, chunk_s=20.0, ctx_s=1.0):
    """log-probs [T, C] computed in overlapping chunks (low RAM)."""
    import torch
    model, labels = _model()
    n, cs, cx = len(wav), int(chunk_s * SR), int(ctx_s * SR)
    outs = []
    with torch.inference_mode():
        for s in range(0, n, cs):
            a, b = max(0, s - cx), min(n, s + cs + cx)
            x = torch.from_numpy(wav[a:b])[None]
            e, _ = model(x)
            e = torch.log_softmax(e[0], -1).numpy()
            f0 = int(round((s - a) / 320))
            f1 = f0 + int(round((min(n, s + cs) - s) / 320))
            outs.append(e[f0:f1])
    return np.concatenate(outs), labels


# ----------------------------------------------------------------- text
def normalize(text):
    try:
        from num2words import num2words
        text = re.sub(r'\d+(\.\d+)?', lambda m: ' ' + num2words(float(m.group()) if '.' in m.group() else int(m.group())) + ' ', text)
    except Exception:
        pass
    text = text.upper().replace('’', "'").replace('-', ' ')
    text = re.sub(r"[^A-Z' ]+", ' ', text)
    return [w for w in text.split() if re.search('[A-Z]', w)]


def greedy_transcript(em, labels):
    ids = em.argmax(1)
    out, prev = [], -1
    for i in ids:
        if i != prev and i != 0:
            out.append(labels[i])
        prev = i
    return ''.join(out).replace('|', ' ')


# ----------------------------------------------------------------- alignment
def ctc_align(em, labels, words):
    """Viterbi CTC alignment. Returns per word: (word, [(char, frame_start, frame_end)])."""
    import torch, torchaudio.functional as F
    d = {c: i for i, c in enumerate(labels)}
    toks, owner = [], []
    for wi, w in enumerate(words):
        if wi:
            toks.append(d['|']); owner.append(-1)
        for c in w:
            if c in d:
                toks.append(d[c]); owner.append(wi)
    ali, scores = F.forced_align(torch.from_numpy(em)[None], torch.tensor([toks], dtype=torch.int32), blank=0)
    ali = ali[0].numpy()
    spans = F.merge_tokens(torch.from_numpy(ali), torch.from_numpy(scores[0].numpy()).exp())
    res = [(w, []) for w in words]
    for k, sp in enumerate(spans):
        wi = owner[k]
        if wi >= 0:
            res[wi][1].append((labels[toks[k]], sp.start, sp.end))
    return res


# ----------------------------------------------------------------- letters -> phonemes
VOWELS = {'AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'EH', 'ER', 'EY', 'IH', 'IY', 'OW', 'OY', 'UH', 'UW'}
LET = {
    'A': 'AE EY AA AH AO AW AY EH ER IH', 'E': 'EH IY AH ER IH EY', 'I': 'IH AY IY AH ER',
    'O': 'AA OW AO AH UW UH AW OY ER', 'U': 'AH UW UH ER W Y IH', 'Y': 'Y IY IH AY',
    'B': 'B', 'C': 'K S CH SH', 'D': 'D JH T', 'F': 'F', 'G': 'G JH ZH NG', 'H': 'HH',
    'J': 'JH', 'K': 'K', 'L': 'L', 'M': 'M', 'N': 'N NG', 'P': 'P F', 'Q': 'K',
    'R': 'R ER', 'S': 'S Z SH ZH', 'T': 'T TH DH CH SH', 'V': 'V', 'W': 'W UW',
    'X': 'K S Z', 'Z': 'Z S ZH', "'": ''}
LET = {k: set(v.split()) for k, v in LET.items()}

_g2p = None


def g2p(word):
    global _g2p
    if _g2p is None:
        import nltk
        from . import NLTK_DIR
        if NLTK_DIR not in nltk.data.path:
            nltk.data.path.insert(0, NLTK_DIR)          # bundled data: never download at run time
        from g2p_en import G2p
        _g2p = G2p()
    return [p for p in _g2p(word.lower()) if p.strip() and p[0].isalpha()]


def _match(l, p):
    base = p.rstrip('012')
    if base in LET.get(l, ()):
        return 2.0
    lv, pv = l in 'AEIOUY', base in VOWELS
    return 0.3 if lv == pv else -1.5


def letters_to_phonemes(chars, phons):
    """Needleman-Wunsch letters<->phonemes; returns onset frame per phoneme."""
    n, m = len(chars), len(phons)
    G = -0.5
    S = np.zeros((n + 1, m + 1)); B = np.zeros((n + 1, m + 1), np.int8)
    S[1:, 0] = G * np.arange(1, n + 1); S[0, 1:] = G * np.arange(1, m + 1); B[1:, 0] = 1; B[0, 1:] = 2
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = [S[i - 1, j - 1] + _match(chars[i - 1][0], phons[j - 1]), S[i - 1, j] + G, S[i, j - 1] + G]
            B[i, j] = int(np.argmax(c)); S[i, j] = max(c)
    on = [None] * m
    i, j = n, m
    while i > 0 or j > 0:
        b = B[i, j]
        if b == 0:
            on[j - 1] = chars[i - 1][1] if on[j - 1] is None else min(on[j - 1], chars[i - 1][1]); i -= 1; j -= 1
        elif b == 1:
            i -= 1
        else:
            j -= 1
    # interpolate phonemes without a letter
    w0, w1 = chars[0][1], chars[-1][2]
    known = [(k, t) for k, t in enumerate(on) if t is not None]
    if not known:
        return list(np.linspace(w0, w1, m, endpoint=False))
    for k in range(m):
        if on[k] is None:
            prev = [(a, t) for a, t in known if a < k]; nxt = [(a, t) for a, t in known if a > k]
            pa, pt = prev[-1] if prev else (-1, w0)
            na, nt = nxt[0] if nxt else (m, w1)
            on[k] = pt + (nt - pt) * (k - pa) / (na - pa)
    for k in range(1, m):           # monotonic
        on[k] = max(on[k], on[k - 1] + 0.5)
    return on


def align(audio_path, transcript=None, log=print):
    wav = load_audio(audio_path)
    dur = len(wav) / SR
    log(f'audio {dur:.2f}s, computing acoustic model...')
    em, labels = emissions(wav)
    if not transcript or not transcript.strip():
        transcript = greedy_transcript(em, labels)
        log('no script given, recognised: ' + transcript[:200])
    words = normalize(transcript)
    wal = ctc_align(em, labels, words)
    out = []
    for wi, (w, chars) in enumerate(wal):
        if not chars:
            continue
        ph = g2p(w) or ['AH0']
        on = letters_to_phonemes(chars, ph)
        w_end = chars[-1][2]
        for k, p in enumerate(ph):
            t0 = on[k] * FRAME
            t1 = (on[k + 1] if k + 1 < len(ph) else w_end + 1) * FRAME
            out.append({'ph': p.rstrip('012'), 'stress': int(p[-1]) if p[-1].isdigit() else -1,
                        'word': w, 'wi': wi, 't0': round(t0, 3), 't1': round(max(t1, t0 + FRAME), 3)})
    # vowels at word end / before pause keep sounding until energy drops
    rms = _rms(wav)
    for i, p in enumerate(out):
        nxt = out[i + 1]['t0'] if i + 1 < len(out) else dur
        if nxt - p['t1'] > 0.04:
            p['t1'] = round(_extend(rms, p['t1'], nxt), 3)
    release()
    return {'duration': dur, 'transcript': transcript, 'phonemes': out}


def release():
    """free the acoustic model (RAM) before rendering"""
    global _bundle
    _bundle = None
    import gc; gc.collect()


def _rms(wav, hop=160):
    n = len(wav) // hop
    x = wav[:n * hop].reshape(n, hop)
    r = np.sqrt((x ** 2).mean(1) + 1e-9)
    return r / (np.percentile(r, 95) + 1e-9)


def _extend(rms, t, limit, thr=0.12):
    i, j = int(t * 100), int(limit * 100)
    while i < j and i < len(rms) and rms[i] > thr:
        i += 1
    return max(t, min(limit, i / 100))
