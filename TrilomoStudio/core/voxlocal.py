"""1.4.8: VoxCPM2 inside Trilomo (no VoiceStudio needed).

python   : the one in config (vox_python), else its own environment <data>/tools/voxcpm/venv (so torch / voxcpm can never break
           Trilomo's packages)
install  : python -m venv + pip install torch (CUDA 12.4) + voxcpm in the background, with progress; the model (openbmb/VoxCPM2,
           a few GB) is downloaded by the first render into <data>/tools/voxcpm/hf
worker   : vox_worker.py, one process, model stays loaded while chunks come, exits when idle; every generation holds
           upscale.GPU_LOCK, so the 2K upscaler and the voice never use the card at the same time
"""
import os, sys, json, time, queue, threading, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
NOWIN = 0x08000000 if os.name == 'nt' else 0
TORCH_IDX = 'https://download.pytorch.org/whl/cu124'
ST = {'install': {'running': False, 'msg': '', 'err': '', 'log': []}, 'check': {}, 'check_t': 0}


def venv_python(venv):
    return os.path.join(venv, 'Scripts', 'python.exe') if os.name == 'nt' else os.path.join(venv, 'bin', 'python')


def python_for(cfg, venv):
    """config vox_python, else Trilomo's own VoxCPM2 environment (<data>/tools/voxcpm/venv: torch + voxcpm never touch Trilomo's packages)"""
    p = (cfg.get('vox_python') or '').strip()
    if p and os.path.isfile(p):
        return p
    return venv_python(venv)


def check(py, force=False, timeout=60):
    """-> {'ok', 'voxcpm', 'torch', 'cuda', 'gpu', 'err'} (cached 5 min)"""
    k = ST['check']
    if not force and k.get('py') == py and time.time() - ST['check_t'] < 300:
        return k
    code = ("import json,importlib.util as u;r={'voxcpm':bool(u.find_spec('voxcpm')),'torch':False,'cuda':False,'gpu':'','sf':bool(u.find_spec('soundfile'))}\n"
            "try:\n import torch;r['torch']=torch.__version__;r['cuda']=bool(torch.cuda.is_available());r['gpu']=torch.cuda.get_device_name(0) if r['cuda'] else ''\n"
            "except Exception as e: r['terr']=str(e)[:120]\nprint(json.dumps(r))")
    out = {'py': py, 'ok': False, 'voxcpm': False, 'torch': False, 'cuda': False, 'gpu': '', 'err': ''}
    if not os.path.isfile(py):
        out['err'] = 'NO_ENV'
        ST['check'] = out; ST['check_t'] = time.time()
        return out
    try:
        r = subprocess.run([py, '-c', code], capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
        j = json.loads((r.stdout or '').strip().splitlines()[-1])
        out.update(j)
        out['ok'] = bool(j.get('voxcpm') and j.get('torch') and j.get('sf'))
    except Exception as e:
        out['err'] = str(e)[:200]
    ST['check'] = out; ST['check_t'] = time.time()
    return out


def install(py, log=print, venv=None, base_py=None):
    """background: (venv +) pip install voxcpm (+ CUDA torch if missing). Progress in ST['install']"""
    s = ST['install']
    if s['running']:
        return False
    s.update(running=True, msg='شروع نصب…', err='', log=[])

    def say(m):
        s['msg'] = m; s['log'] = (s['log'] + [m])[-40:]; log('[vox] ' + m)

    def pip(args, what):
        say('⬇️ ' + what)
        p = subprocess.Popen([py, '-m', 'pip', 'install', '--upgrade', '--disable-pip-version-check'] + args, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, creationflags=NOWIN)
        for line in p.stdout:
            line = line.strip()
            if line and ('Downloading' in line or 'Installing' in line or 'Successfully' in line or 'ERROR' in line):
                say(line[:160])
        if p.wait() != 0:
            raise RuntimeError('pip ' + what + ' failed')

    def run():
        try:
            if venv and not os.path.isfile(py):
                say('📁 ساخت محیط جدا برای VoxCPM2…')
                os.makedirs(os.path.dirname(venv), exist_ok=True)
                r = subprocess.run([base_py or sys.executable, '-m', 'venv', venv], capture_output=True, text=True, timeout=600, creationflags=NOWIN)
                if r.returncode != 0 or not os.path.isfile(py):
                    raise RuntimeError('venv failed: ' + (r.stderr or r.stdout or '')[-300:])
                subprocess.run([py, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'], capture_output=True, timeout=600, creationflags=NOWIN)
            c = check(py, force=True)
            if not c.get('torch'):
                pip(['torch', 'torchaudio', '--index-url', TORCH_IDX], 'PyTorch با CUDA (حدود ۲.۵ گیگابایت)')
            pip(['voxcpm', 'soundfile'], 'VoxCPM2')
            c = check(py, force=True)
            if not c['ok']:
                raise RuntimeError('voxcpm still missing: ' + (c.get('err') or c.get('terr') or ''))
            say('✅ VoxCPM2 نصب شد' + (f" · {c['gpu']}" if c.get('gpu') else ' · ⚠️ کارت گرافیک دیده نشد (CPU خیلی کند است)')
                + ' · مدل (چند گیگابایت) بار اول ساخت صدا خودش دانلود می‌شود')
        except Exception as e:
            s['err'] = str(e)[:300]; say('⚠️ ' + s['err'])
        finally:
            s['running'] = False
    threading.Thread(target=run, daemon=True).start()
    return True


class Worker:
    def __init__(self, py, log=print, env=None, idle=180):
        self.py, self.log, self.env, self.idle = py, log, env or {}, idle
        self.p = None; self.q = queue.Queue(); self.n = 0; self.lock = threading.Lock(); self.stats = {}

    def _start(self):
        if self.p and self.p.poll() is None:
            return
        env = dict(os.environ); env.update(self.env); env['TRILOMO_VOX_IDLE'] = str(self.idle); env['PYTHONIOENCODING'] = 'utf-8'
        self.p = subprocess.Popen([self.py, '-u', os.path.join(HERE, 'vox_worker.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, encoding='utf-8', env=env, creationflags=NOWIN)
        self.q = queue.Queue()
        p = self.p

        def rd():
            for line in p.stdout:
                try:
                    self.q.put(json.loads(line))
                except Exception:
                    pass
            self.q.put({'dead': True})

        def er():
            for line in p.stderr:
                line = line.rstrip()
                if line and not line.startswith(('  0%', '\r')):
                    self.log('[vox] ' + line[:200])
        threading.Thread(target=rd, daemon=True).start(); threading.Thread(target=er, daemon=True).start()
        r = self.q.get(timeout=120)
        if not r.get('ready'):
            raise RuntimeError('VOX_WORKER_START')

    QUIET = 300                                          # 1.5.2: no heartbeat / answer this long = really stuck

    def call(self, req, timeout=900, quiet=None):
        """one request. timeout = hard cap for the whole request; quiet = longest silence allowed. The worker sends a heartbeat
        every few seconds while it works, so a slow card or a first load is waited for, and only a really stuck process is cut"""
        import upscale as UP
        quiet = float(quiet or self.QUIET)
        with self.lock:
            for attempt in (1, 2):
                self._start()
                self.n += 1; req = dict(req, id=self.n)
                with UP.GPU_LOCK:
                    self.p.stdin.write(json.dumps(req) + '\n'); self.p.stdin.flush()
                    t0 = last = time.time()
                    while True:
                        now = time.time()
                        left = min(timeout - (now - t0), quiet - (now - last))
                        if left <= 0:
                            self.stop()
                            raise RuntimeError('VOX_TIMEOUT' if now - t0 >= timeout else 'VOX_STUCK')
                        try:
                            r = self.q.get(timeout=max(0.5, left))
                        except queue.Empty:
                            continue
                        if r.get('dead') or r.get('bye'):
                            break
                        if r.get('hb') is not None:
                            if r['hb'] == req['id']:
                                last = time.time()
                            continue
                        if r.get('id') == req['id']:
                            if not r.get('ok'):
                                raise RuntimeError('VOX: ' + str(r.get('err'))[:300])
                            r['wait'] = round(time.time() - t0, 2)
                            self.stats = r
                            return r
                if attempt == 2:
                    raise RuntimeError('VOX_WORKER_DIED')
                self.p = None                                    # it exited (idle) between two calls: start again

    def gen(self, req, out_path, timeout=900):
        r = self.call(dict(req, cmd='gen', out=out_path), timeout=timeout)
        return r

    def load(self, timeout=3 * 3600):
        """the model into memory before the first take (the first time it may still be downloading: a long cap, heartbeats)"""
        return self.call({'cmd': 'load'}, timeout=timeout)

    def keep(self, secs):
        """1.5.2: stay loaded for the whole voice job (no reload between chunks), short idle again after it"""
        self.idle = secs                                 # a restart (crash) keeps the same idle
        try:
            if self.p and self.p.poll() is None:
                return self.call({'cmd': 'idle', 'secs': secs}, timeout=30)
        except Exception:
            pass
        return None

    def stop(self):
        p = self.p; self.p = None
        if p and p.poll() is None:
            try:
                p.stdin.write('{"cmd": "quit"}\n'); p.stdin.flush(); p.wait(5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
