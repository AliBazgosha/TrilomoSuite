"""1.4.7: local 2K upscaler (Real-ESRGAN ncnn-vulkan, portable: no Python / CUDA, runs on any NVIDIA / AMD / Intel GPU).

  ensure(tools_dir)        installs the portable binary + the models once (GitHub; ~45 MB + 34 MB) -> exe path or None
  target_for(w, h, cfg)    the 2K size for this shape: 9:16 -> 1440x2560, 16:9 -> 2560x1440, other -> long side 2560
  upscale_file(path, cfg)  in place: 4x with the model, then Lanczos to exactly the 2K size; the original is kept in _orig/
  Queue                    one background worker (the GPU does one image at a time; never at the same time as the voice)

Models (licences allow a monetised channel):
  high-fidelity-4x   HFA2k (CC BY 4.0, bundled by Upscayl as "High Fidelity") - default, best on AI images
  realesrgan-x4plus  Real-ESRGAN (BSD-3) - photos; comes with the binary
UltraSharp / Remacri are NOT used: CC BY-NC-SA (non-commercial).

1.5.10: 4K by default (9:16 -> 2160x3840; up_long 3840). A small step (<= 1.5x, e.g. Flow's own 2K) is Lanczos + a light sharpen
(the model's 4x of an already big picture would be ~10K px for nothing).
Config: up_on (True), up_model ('high-fidelity-4x'), up_long (3840), up_tile (0 = auto), up_gpu ('auto'), up_exe (own binary).
"""
import os, sys, shutil, subprocess, threading, time, zipfile, urllib.request, queue as _q

GPU_LOCK = threading.Lock()          # shared with the voice renderer: one heavy GPU job at a time
NOWIN = 0x08000000 if os.name == 'nt' else 0
REL = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/'
ZIPS = {'nt': 'realesrgan-ncnn-vulkan-20220424-windows.zip', 'darwin': 'realesrgan-ncnn-vulkan-20220424-macos.zip',
        'linux': 'realesrgan-ncnn-vulkan-20220424-ubuntu.zip'}
EXTRA = {'high-fidelity-4x': 'https://raw.githubusercontent.com/upscayl/upscayl/main/resources/models/high-fidelity-4x'}
MODELS = ('high-fidelity-4x', 'realesrgan-x4plus')
IMG_EXT = ('.png', '.jpg', '.jpeg', '.webp')


def _plat():
    return 'nt' if os.name == 'nt' else 'darwin' if sys.platform == 'darwin' else 'linux'


def exe_name():
    return 'realesrgan-ncnn-vulkan' + ('.exe' if os.name == 'nt' else '')


def find(tools_dir, cfg=None):
    own = ((cfg or {}).get('up_exe') or '').strip()
    if own and os.path.isfile(own):
        return own
    root = os.path.join(tools_dir, 'realesrgan')
    for dp, _, fs in os.walk(root) if os.path.isdir(root) else []:
        if exe_name() in fs:
            return os.path.join(dp, exe_name())
    w = shutil.which(exe_name())
    return w


def models_dir(exe):
    return os.path.join(os.path.dirname(exe), 'models')


def _get(url, dst, log, timeout=180):
    tmp = dst + '.part'
    req = urllib.request.Request(url, headers={'User-Agent': 'Trilomo/1.4.7'})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, 'wb') as f:
        n = 0; t0 = time.time()
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b); n += len(b)
            if time.time() - t0 > 5:
                log(f'⬇️ {os.path.basename(dst)}: {n >> 20} MB'); t0 = time.time()
    if os.path.getsize(tmp) < 1000:
        raise RuntimeError('download too small: ' + url)
    os.replace(tmp, dst)


def ensure(tools_dir, cfg=None, log=print):
    """the binary and both models; downloads what is missing. -> exe or None (error in log)"""
    exe = find(tools_dir, cfg)
    try:
        if not exe:
            root = os.path.join(tools_dir, 'realesrgan'); os.makedirs(root, exist_ok=True)
            z = os.path.join(root, ZIPS[_plat()])
            log('⬆️ نصب بزرگ‌نمای Real-ESRGAN (یک بار، حدود ۴۵ مگابایت)…')
            _get(REL + ZIPS[_plat()], z, log)
            with zipfile.ZipFile(z) as zf:
                zf.extractall(root)
            os.remove(z)
            exe = find(tools_dir, cfg)
            if not exe:
                raise RuntimeError('binary not found in the zip')
            if os.name != 'nt':
                os.chmod(exe, 0o755)
        md = models_dir(exe); os.makedirs(md, exist_ok=True)
        for name, base in EXTRA.items():
            for ext in ('.param', '.bin'):
                p = os.path.join(md, name + ext)
                if not os.path.isfile(p) or os.path.getsize(p) < 1000:
                    log(f'⬇️ مدل {name}{ext}…')
                    _get(base + ext, p, log)
        return exe
    except Exception as e:
        log(f'⚠️ بزرگ‌نما نصب نشد: {str(e)[:160]} (فایل‌ها را می‌توانی دستی در {os.path.join(tools_dir, "realesrgan")} بگذاری)')
        return exe if exe and os.path.isfile(exe) else None


def target_for(w, h, cfg=None):
    L = int((cfg or {}).get('up_long') or 3840)
    S = round(L * 9 / 16)
    r = w / max(h, 1)
    if abs(r - 9 / 16) < 0.04:
        return S, L
    if abs(r - 16 / 9) < 0.07:
        return L, S
    if w >= h:
        return L, max(2, round(L * h / w))
    return max(2, round(L * w / h)), L


def needs(path, cfg=None):
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    tw, th = target_for(w, h, cfg)
    return max(tw / w, th / h) > 1.02, (w, h), (tw, th)


def run_model(exe, src, dst, model, cfg=None, timeout=900):
    cmd = [exe, '-i', src, '-o', dst, '-n', model, '-s', '4', '-m', models_dir(exe), '-f', 'png']
    t = int((cfg or {}).get('up_tile') or 0)
    if t:
        cmd += ['-t', str(t)]
    g = str((cfg or {}).get('up_gpu') or 'auto')
    if g != 'auto':
        cmd += ['-g', g]
    with GPU_LOCK:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NOWIN)
    if r.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 1000:
        raise RuntimeError(('rc %d ' % r.returncode) + (r.stderr or b'').decode('utf-8', 'replace')[-200:])


def upscale_file(path, exe, cfg=None, log=print):
    """in place, same name and format; the original goes to <dir>/_orig/. -> 'done' | 'skip' | raises"""
    from PIL import Image
    need, (w, h), (tw, th) = needs(path, cfg)
    if not need:
        return 'skip'
    d = os.path.dirname(path); base = os.path.basename(path)
    od = os.path.join(d, '_orig'); os.makedirs(od, exist_ok=True)
    orig = os.path.join(od, base)
    if not os.path.isfile(orig):
        shutil.copy2(path, orig)
    model = (cfg or {}).get('up_model') or 'high-fidelity-4x'
    with Image.open(orig) as im0:
        ow, oh = im0.size
    if max(tw / ow, th / oh) <= SMALL_STEP:              # 1.5.10: already big (Flow 2K / an older 2K pass) -> Lanczos to the box
        with Image.open(orig) as im:
            im = im.convert('RGBA') if (im.mode in ('RGBA', 'LA') or 'transparency' in im.info) else im.convert('RGB')
            out = _fit(im, tw, th)
            from PIL import ImageFilter
            out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
            _save_as(out, path)
        log(f'⬆️ {base}: {ow}x{oh} -> {tw}x{th} (Lanczos)')
        return 'done'
    tmp_in = os.path.join(od, '.up_in_' + os.path.splitext(base)[0] + '.png')
    tmp_out = os.path.join(od, '.up_out_' + os.path.splitext(base)[0] + '.png')
    with Image.open(orig) as im:
        im = im.convert('RGBA') if (im.mode in ('RGBA', 'LA') or 'transparency' in im.info) else im.convert('RGB')
        im.save(tmp_in)
    try:
        try:
            run_model(exe, tmp_in, tmp_out, model, cfg)
        except Exception as e:
            if model == 'realesrgan-x4plus':
                raise
            log(f'⬆️ {model}: {str(e)[:100]} -> realesrgan-x4plus')
            run_model(exe, tmp_in, tmp_out, 'realesrgan-x4plus', cfg)
        with Image.open(tmp_out) as big:
            big.load()
            # the model's 4x is cut to the exact 2K box (cover + centre crop keeps the shape; the drift is a few px)
            _save_as(_fit(big, tw, th), path)
    finally:
        for p in (tmp_in, tmp_out):
            try:
                os.remove(p)
            except OSError:
                pass
    log(f'⬆️ {base}: {w}x{h} -> {tw}x{th} ({model})')
    return 'done'


SMALL_STEP = 1.5


def _fit(big, tw, th):
    """cover the exact target box (centre crop keeps the shape; the drift is a few px)"""
    from PIL import Image
    sc = max(tw / big.width, th / big.height)
    nw, nh = max(tw, round(big.width * sc)), max(th, round(big.height * sc))
    out = big.resize((nw, nh), Image.LANCZOS)
    if (nw, nh) != (tw, th):
        x, y = (nw - tw) // 2, (nh - th) // 2
        out = out.crop((x, y, x + tw, y + th))
    return out


def _save_as(out, path):
    ext = os.path.splitext(path)[1].lower()
    tmp_fin = path + '.up' + ext
    if ext in ('.jpg', '.jpeg'):
        out.convert('RGB').save(tmp_fin, quality=95, subsampling=0)
    elif ext == '.webp':
        out.save(tmp_fin, quality=95)
    else:
        out.save(tmp_fin)
    os.replace(tmp_fin, path)


class Queue:
    """one worker thread; items are (key, path, on_done(status, err)). Duplicates are ignored."""

    def __init__(self, tools_dir, cfg, log=print):
        self.tools_dir, self.cfg, self.log = tools_dir, cfg, log
        self.q = _q.Queue(); self.seen = set(); self.busy = 0; self.pending = 0; self.exe = None; self.err = ''
        self.lock = threading.Lock(); self.t = None

    def left(self):
        return self.pending

    def add(self, key, path, on_done):
        with self.lock:
            if key in self.seen:
                return False
            self.seen.add(key); self.pending += 1
        self.q.put((key, path, on_done))
        with self.lock:
            if not self.t or not self.t.is_alive():
                self.t = threading.Thread(target=self._main, daemon=True); self.t.start()
        return True

    def _main(self):
        while True:
            try:
                key, path, cb = self.q.get(timeout=30)
            except _q.Empty:
                with self.lock:
                    if self.q.empty():
                        self.t = None
                        return
                continue
            self.busy = 1
            st, err = 'error', ''
            try:
                if not self.exe:
                    self.exe = ensure(self.tools_dir, self.cfg, self.log)
                if not self.exe:
                    raise RuntimeError('NO_UPSCALER')
                st = upscale_file(path, self.exe, self.cfg, self.log)
            except Exception as e:
                err = str(e)[:200]; self.err = err
                self.log(f'⚠️ ۲K: {os.path.basename(path)}: {err}')
                if err == 'NO_UPSCALER':
                    with self.lock:
                        self.seen.discard(key)        # try again next run (maybe the internet is back)
            finally:
                self.busy = 0
            try:
                cb(st, err)
            except Exception:
                pass
            with self.lock:
                self.pending -= 1

    def wait(self, timeout=1800, tick=None):
        t0 = time.time()
        while self.left() and time.time() - t0 < timeout:
            if tick:
                tick(self.left())
            time.sleep(1)
        return not self.left()
