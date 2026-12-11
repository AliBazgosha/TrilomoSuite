"""1.5.0: "how good does this voice sound" as a number, like a listening panel would rate it (MOS 1..5).

DNSMOS P.835 (Microsoft, DNS Challenge; model CC BY 4.0): a small ONNX net (1.1 MB) trained on human ratings, three numbers:
  sig = the voice itself (no buzz / metallic ringing / warble), bak = the background (no hiss / room), ovr = overall.
It needs only onnxruntime, which faster-whisper already brings. The model file is fetched once into <DATA>/tools/dnsmos.
Without it (offline, first run) a numpy estimate from noise / reverb / bandwidth stands in (marked how='proxy').
"""
import hashlib
import os
import threading
import urllib.request

import numpy as np

URL = 'https://github.com/microsoft/DNS-Challenge/raw/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx'
MD5 = 'f79cd6a01fe88edc124df774008a926e'
SR = 16000
LEN = int(9.01 * SR)
ST = {'path': '', 'sess': None, 'err': '', 'busy': False}
# the official polynomial mapping of the raw outputs (non-personalised)
P_SIG = np.poly1d([-0.08397278, 1.22083953, 0.0052439])
P_BAK = np.poly1d([-0.13166888, 1.60915514, -0.39604546])
P_OVR = np.poly1d([-0.06766283, 1.11546468, 0.04602535])


def setup(data_dir, fetch=True):
    """where the model lives; starts a background download when it is missing"""
    ST['path'] = os.path.join(data_dir, 'tools', 'dnsmos', 'sig_bak_ovr.onnx')
    if fetch and not ready():
        threading.Thread(target=ensure, daemon=True).start()
    return ST['path']


def _md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ensure(timeout=60):
    p = ST['path']
    if not p or ST['busy']:
        return ready()
    if os.path.isfile(p):
        return True
    ST['busy'] = True
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + '.part'
        rq = urllib.request.Request(URL, headers={'User-Agent': 'Trilomo'})
        with urllib.request.urlopen(rq, timeout=timeout) as r, open(tmp, 'wb') as f:
            f.write(r.read())
        if _md5(tmp) != MD5:
            os.remove(tmp)
            raise RuntimeError('DNSMOS_BAD_FILE')
        os.replace(tmp, p)
        ST['err'] = ''
        return True
    except Exception as e:
        ST['err'] = str(e)[:160]
        return False
    finally:
        ST['busy'] = False


def ready():
    return bool(ST['path']) and os.path.isfile(ST['path'])


def _sess():
    if ST['sess'] is None and ready():
        try:
            import onnxruntime as ort
            o = ort.SessionOptions(); o.intra_op_num_threads = 2; o.log_severity_level = 3
            ST['sess'] = ort.InferenceSession(ST['path'], o, providers=['CPUExecutionProvider'])
        except Exception as e:
            ST['err'] = 'onnx: ' + str(e)[:140]; ST['sess'] = False
    return ST['sess'] or None


def _to16(x, sr):
    x = np.asarray(x, np.float32)
    if sr == SR:
        return x
    n = int(round(len(x) * SR / float(sr)))
    if n < 2:
        return np.zeros(0, np.float32)
    # band-limited resample (FFT): fine for scoring
    X = np.fft.rfft(x)
    k = n // 2 + 1
    Y = np.zeros(k, np.complex64)
    m = min(k, len(X))
    Y[:m] = X[:m]
    return (np.fft.irfft(Y, n) * (n / float(len(x)))).astype(np.float32)


def score(x, sr, max_s=27):
    """-> {'sig','bak','ovr','how'} (1..5) or None for < 1 s. Long audio: the mean of up to 3 windows of 9 s"""
    x = np.asarray(x, np.float32)
    if x.size < sr:
        return None
    s = _sess()
    if s is None:
        return proxy(x, sr)
    a = _to16(x[:int(max_s * sr) + sr], sr)
    pk = float(np.abs(a).max()) or 1.0
    if pk > 1.0:
        a = a / pk
    while a.size < LEN:                                       # short clips are looped, as in the reference code
        a = np.concatenate([a, a])
    hops = max(1, int((a.size - LEN) // SR) + 1)
    starts = sorted({int(round(i)) for i in np.linspace(0, hops - 1, min(3, hops))})
    r = []
    try:
        for st in starts:
            seg = a[st * SR:st * SR + LEN]
            if seg.size < LEN:
                continue
            r.append(s.run(None, {'input_1': seg[None, :].astype(np.float32)})[0][0])
    except Exception as e:
        ST['err'] = 'run: ' + str(e)[:140]
        return proxy(x, sr)
    if not r:
        return proxy(x, sr)
    m = np.mean(np.array(r, np.float64), 0)
    cl = lambda v: round(float(min(5.0, max(1.0, v))), 3)
    return {'sig': cl(P_SIG(m[0])), 'bak': cl(P_BAK(m[1])), 'ovr': cl(P_OVR(m[2])), 'how': 'dnsmos'}


def proxy(x, sr):
    """rough stand-in from measurements (good for 'noisy / reverberant / dull' - it cannot hear synthesis artefacts)"""
    import voxclean as C
    a = C.analyze(x, sr)
    bak = 1 + 4 * np.clip((a['snr_db'] - 12) / 33.0, 0, 1)
    rv = np.clip((a['t60'] - 0.25) / 0.6, 0, 1)
    bw = np.clip((a['bw_hz'] - 3500) / 8500.0, 0, 1)
    sig = 1.6 + 2.0 * bw - 1.2 * rv + 0.4 * np.clip((a['snr_db'] - 15) / 25.0, 0, 1)
    ovr = 0.55 * sig + 0.45 * bak - 0.25 * rv
    cl = lambda v: round(float(min(5.0, max(1.0, v))), 3)
    return {'sig': cl(sig), 'bak': cl(bak), 'ovr': cl(min(ovr, 4.2)), 'how': 'proxy'}
