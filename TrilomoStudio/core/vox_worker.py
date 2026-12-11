"""1.4.8: VoxCPM2 worker process. Trilomo starts it with the Python that has torch + voxcpm, talks JSON lines on stdin/stdout.
The model is loaded once and stays in VRAM while chunks keep coming; after `idle` seconds without work the process exits so the
2K upscaler (and other GPU work) gets the card back.

request : {"id": 1, "cmd": "gen", "text": "...", "prompt_wav": "", "prompt_text": "", "ref_wav": "", "cfg": 2.0, "steps": 22,
           "seed": 7, "out": "C:/.../take.wav"}
          {"id": 2, "cmd": "ping"}   {"cmd": "quit"}
answer  : {"id": 1, "ok": true, "sr": 48000, "dur": 8.4}  or  {"id": 1, "ok": false, "err": "..."}
          {"id": 3, "cmd": "load"}   {"id": 4, "cmd": "idle", "secs": 1800}
While a load / gen runs, a heartbeat {"hb": id, "t": seconds} is written every TRILOMO_VOX_HB seconds (1.5.2): Trilomo then knows
the model is working (slow card, first load) and not stuck, so a long take is never cut off as a time-out.
TRILOMO_VOX_FAKE=1 -> no model, a quiet tone per word (protocol tests); TRILOMO_VOX_FAKE_SLOW=<s> sleeps that long per take."""
import sys, os, json, time, threading, inspect

FAKE = os.environ.get('TRILOMO_VOX_FAKE') == '1'
SLOW = float(os.environ.get('TRILOMO_VOX_FAKE_SLOW') or 0)
HB = float(os.environ.get('TRILOMO_VOX_HB') or 10)
MODEL = os.environ.get('TRILOMO_VOX_MODEL') or 'openbmb/VoxCPM2'
_m = {'m': None, 'sr': 48000, 'last': time.time(), 'idle': float(os.environ.get('TRILOMO_VOX_IDLE') or 180), 'device': ''}
_olock = threading.Lock()


def out(o):
    with _olock:
        sys.stdout.write(json.dumps(o) + '\n'); sys.stdout.flush()


def _device():
    if FAKE:
        return 'fake'
    try:
        import torch
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            return 'cuda %s · %.1f/%.1f GB free' % (torch.cuda.get_device_name(0), free / 2 ** 30, total / 2 ** 30)
        return 'cpu'
    except Exception as e:
        return 'unknown (%s)' % type(e).__name__


def load():
    if _m['m'] is not None or FAKE:
        return
    from voxcpm import VoxCPM
    try:                                               # 1.5.2: already downloaded -> straight from disk, no call to huggingface.co
        m = VoxCPM.from_pretrained(MODEL, load_denoiser=False, local_files_only=True)
    except Exception:
        m = VoxCPM.from_pretrained(MODEL, load_denoiser=False)
    _m['m'] = m
    try:
        _m['sr'] = int(m.tts_model.sample_rate)
    except Exception:
        _m['sr'] = 48000
    _m['device'] = _device()


class _Beat:
    """heartbeat while a long job runs (load / gen)"""
    def __init__(self, rid):
        self.rid, self.t0, self.ev = rid, time.time(), threading.Event()

    def __enter__(self):
        def run():
            while not self.ev.wait(HB):
                out({'hb': self.rid, 't': round(time.time() - self.t0, 1)})
        threading.Thread(target=run, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.ev.set()


def gen(r):
    import numpy as np
    if FAKE:
        sr = 48000; n = max(1, len((r.get('text') or '').split()))
        t = np.arange(int(sr * 0.32)) / sr
        word = (0.2 * np.sin(2 * np.pi * 180 * t) * np.hanning(t.size)).astype(np.float32)
        x = np.concatenate([np.concatenate([word, np.zeros(int(sr * 0.05), np.float32)]) for _ in range(n)])
        if SLOW:
            time.sleep(SLOW)
        return x, sr
    load()
    m = _m['m']
    try:
        import torch, random
        s = int(r.get('seed') or 0)
        if s:
            torch.manual_seed(s); random.seed(s); np.random.seed(s % (2 ** 32))
    except Exception:
        pass
    text = r.get('text') or ''
    kw = {'text': text, 'cfg_value': float(r.get('cfg') or 2.0), 'inference_timesteps': int(r.get('steps') or 22),
          'normalize': False, 'denoise': False, 'retry_badcase': True}
    if r.get('prompt_wav') and r.get('prompt_text'):
        kw['prompt_wav_path'] = r['prompt_wav']; kw['prompt_text'] = r['prompt_text']
    if r.get('ref_wav'):
        kw['reference_wav_path'] = r['ref_wav']
    try:
        ok = set(inspect.signature(m.generate).parameters)
        if not any(p.kind == p.VAR_KEYWORD for p in inspect.signature(m.generate).parameters.values()):
            kw = {k: v for k, v in kw.items() if k in ok}
    except Exception:
        pass
    wav = m.generate(**kw)
    return np.asarray(wav, dtype=np.float32).reshape(-1), _m['sr']


def main():
    import numpy as np  # noqa: F401  (fail early when numpy is missing)
    out({'ready': True, 'fake': FAKE, 'pid': os.getpid()})
    q = []
    lock = threading.Lock()

    def reader():
        for line in sys.stdin:
            line = line.strip()
            if line:
                with lock:
                    q.append(line)
        with lock:
            q.append('{"cmd": "quit"}')
    threading.Thread(target=reader, daemon=True).start()
    while True:
        with lock:
            line = q.pop(0) if q else None
        if line is None:
            if time.time() - _m['last'] > _m['idle']:
                out({'bye': 'idle'}); return
            time.sleep(0.05); continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        cmd = r.get('cmd')
        if cmd == 'quit':
            out({'bye': 'quit'}); return
        if cmd == 'ping':
            out({'id': r.get('id'), 'ok': True, 'loaded': _m['m'] is not None or FAKE}); continue
        if cmd == 'idle':                              # 1.5.2: stay loaded for a whole voice job, back to short idle after it
            try:
                _m['idle'] = max(5.0, min(4 * 3600.0, float(r.get('secs') or 180)))
            except (TypeError, ValueError):
                pass
            _m['last'] = time.time()
            out({'id': r.get('id'), 'ok': True, 'idle': _m['idle']}); continue
        if cmd == 'load':
            t0 = time.time()
            try:
                with _Beat(r.get('id')):
                    load()
                out({'id': r.get('id'), 'ok': True, 'device': _m['device'] or _device(), 'secs': round(time.time() - t0, 1)})
            except Exception as e:
                out({'id': r.get('id'), 'ok': False, 'err': f'{type(e).__name__}: {e}'[:400]})
            _m['last'] = time.time()
            continue
        if cmd == 'gen':
            t0 = time.time()
            try:
                with _Beat(r.get('id')):
                    x, sr = gen(r)
                import soundfile as sf
                sf.write(r['out'], x, sr, subtype='PCM_16')
                out({'id': r.get('id'), 'ok': True, 'sr': sr, 'dur': round(len(x) / sr, 2), 'secs': round(time.time() - t0, 2),
                     'device': _m['device']})
            except Exception as e:
                out({'id': r.get('id'), 'ok': False, 'err': f'{type(e).__name__}: {e}'[:400]})
            _m['last'] = time.time()


if __name__ == '__main__':
    main()
