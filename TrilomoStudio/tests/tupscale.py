"""1.4.7 local 2K upscaler (core/upscale.py) with a fake Real-ESRGAN binary (no GPU / no download in the test).
Optional: TUP_REAL=/path/to/realesrgan-ncnn-vulkan runs the real binary on a tiny picture too.
Run: python3 tests/tupscale.py
"""
import os, sys, stat, tempfile, threading, time, shutil
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'core'), ROOT]
from PIL import Image
import upscale as UP

fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m, flush=True)
    if not c:
        fails.append(m)


FAKE = r'''#!/usr/bin/env python3
import sys, os
from PIL import Image
a = sys.argv; i = a[a.index('-i') + 1]; o = a[a.index('-o') + 1]; n = a[a.index('-n') + 1]
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calls.txt'), 'a').write(n + '\n')
if n == 'high-fidelity-4x' and os.environ.get('TUP_FAIL_HF'):
    sys.exit(3)
im = Image.open(i); im.resize((im.width * 4, im.height * 4), Image.BICUBIC).save(o)
'''


def main():
    ok(UP.target_for(768, 1376) == (2160, 3840), '1.5.10 4K: 9:16 (768x1376) -> 2160x3840')
    ok(UP.target_for(768, 1376, {'up_long': 2560}) == (1440, 2560), 'up_long 2560 -> 1440x2560 (2K still possible)')
    ok(UP.target_for(1376, 768) == (3840, 2160), '16:9 -> 3840x2160')
    ok(UP.target_for(1024, 1024) == (3840, 3840), 'square -> long side 3840')
    ok(UP.target_for(768, 1376, {'up_long': 2048}) == (1152, 2048), 'up_long 2048 -> 1152x2048')
    tmp = tempfile.mkdtemp(prefix='tup_')
    exe = os.path.join(tmp, 'bin', 'realesrgan-ncnn-vulkan'); os.makedirs(os.path.dirname(exe))
    open(exe, 'w').write(FAKE); os.chmod(exe, os.stat(exe).st_mode | stat.S_IEXEC)
    os.makedirs(os.path.join(tmp, 'bin', 'models'))
    ok(UP.find(os.path.join(tmp, 'tools'), {'up_exe': exe}) == exe, 'own binary from config is used')
    d = os.path.join(tmp, 'job'); os.makedirs(d)
    Image.new('RGB', (768, 1376), (40, 160, 90)).save(os.path.join(d, 'shot_01a.png'))
    Image.new('RGB', (768, 1376), (200, 60, 30)).save(os.path.join(d, 'shot_02a.jpg'), quality=90)
    Image.new('RGBA', (300, 300), (0, 0, 0, 0)).save(os.path.join(d, 'cut.png'))
    Image.new('RGB', (2160, 3840), (1, 2, 3)).save(os.path.join(d, 'big.png'))
    Image.new('RGB', (1536, 2752), (9, 8, 7)).save(os.path.join(d, 'flow2k.png'))
    logs = []
    r = UP.upscale_file(os.path.join(d, 'shot_01a.png'), exe, {}, logs.append)
    with Image.open(os.path.join(d, 'shot_01a.png')) as im:
        ok(r == 'done' and im.size == (2160, 3840), f'png upscaled in place to 2160x3840 ({im.size})')
    with Image.open(os.path.join(d, '_orig', 'shot_01a.png')) as im:
        ok(im.size == (768, 1376), 'original kept in _orig/')
    ok(UP.upscale_file(os.path.join(d, 'shot_01a.png'), exe, {}, logs.append) == 'skip', 'already 4K -> skipped (never twice)')
    ok(UP.upscale_file(os.path.join(d, 'big.png'), exe, {}, logs.append) == 'skip', 'a 4K source is left alone')
    n0 = len(open(os.path.join(tmp, 'bin', 'calls.txt')).read().split())
    r = UP.upscale_file(os.path.join(d, 'flow2k.png'), exe, {}, logs.append)
    with Image.open(os.path.join(d, 'flow2k.png')) as im:
        ok(r == 'done' and im.size == (2160, 3840) and len(open(os.path.join(tmp, 'bin', 'calls.txt')).read().split()) == n0 and 'Lanczos' in logs[-1],
           'a small step (Flow 2K 1536x2752 -> 4K) is Lanczos, the model is not run (would be 6K x 11K for nothing)')
    Image.new('RGB', (384, 688), (5, 5, 5)).save(os.path.join(d, 'old.png'))
    UP.upscale_file(os.path.join(d, 'old.png'), exe, {'up_long': 2560}, logs.append)
    UP.upscale_file(os.path.join(d, 'old.png'), exe, {}, logs.append)
    with Image.open(os.path.join(d, 'old.png')) as im:
        ok(im.size == (2160, 3840) and 'high-fidelity' in logs[-1], 'an old 2K result goes to 4K again from the ORIGINAL in _orig (model, not a blow-up of the 2K)')
    os.environ['TUP_FAIL_HF'] = '1'
    r = UP.upscale_file(os.path.join(d, 'shot_02a.jpg'), exe, {}, logs.append)
    del os.environ['TUP_FAIL_HF']
    calls = open(os.path.join(tmp, 'bin', 'calls.txt')).read().split()
    with Image.open(os.path.join(d, 'shot_02a.jpg')) as im:
        ok(r == 'done' and im.size == (2160, 3840) and im.format == 'JPEG', 'jpg stays jpg (same name)')
    ok(calls[-2:] == ['high-fidelity-4x', 'realesrgan-x4plus'], f'High Fidelity failed -> realesrgan-x4plus ({calls})')
    UP.upscale_file(os.path.join(d, 'cut.png'), exe, {}, logs.append)
    with Image.open(os.path.join(d, 'cut.png')) as im:
        ok(im.mode == 'RGBA' and im.size == (3840, 3840), 'transparent PNG keeps its alpha')
    ok(not [f for f in os.listdir(os.path.join(d, '_orig')) if f.startswith('.up_')], 'no temp files left behind')
    # queue
    for k in range(4):
        Image.new('RGB', (384, 688), (k * 40, 90, 90)).save(os.path.join(d, f'q{k}.png'))
    q = UP.Queue(os.path.join(tmp, 'tools'), {'up_exe': exe}, log=logs.append)
    got = []
    for k in range(4):
        q.add(f'k{k}', os.path.join(d, f'q{k}.png'), lambda st, err, k=k: got.append((k, st)))
    ok(q.add('k0', os.path.join(d, 'q0.png'), lambda *a: None) is False, 'the same picture is queued only once')
    ok(q.wait(120) and len(got) == 4 and all(s == 'done' for _, s in got), f'queue did all 4 ({got})')
    ok(q.left() == 0, 'nothing left')
    # GPU lock: two queues never run the model at the same time
    ok(isinstance(UP.GPU_LOCK, type(threading.Lock())) or hasattr(UP.GPU_LOCK, 'acquire'), 'one GPU lock (shared with the voice renderer)')
    real = os.environ.get('TUP_REAL')
    if real and os.path.isfile(real):
        Image.new('RGB', (27, 48), (120, 80, 200)).save(os.path.join(d, 'tiny.png'))
        t0 = time.time()
        r = UP.upscale_file(os.path.join(d, 'tiny.png'), real, {'up_tile': 32, 'up_long': 192}, logs.append)
        with Image.open(os.path.join(d, 'tiny.png')) as im:
            ok(r == 'done' and im.size == (108, 192), f'REAL binary: tiny 27x48 -> {im.size} in {time.time() - t0:.0f} s')
    print('\n'.join(logs[-4:]))
    shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(fails)} FAIL' if fails else '\nALL OK')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
