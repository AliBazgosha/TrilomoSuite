"""Dev / QC: the two special states exactly as the MascotStudio expressions move them
(camfix = leans into the lens, wipe = glove wipes the lens + reveals the next clip).
python dev_specials_preview.py <bgA.png> <bgB.png> <out.mp4> [--fps 30]"""
import os, sys, argparse, shutil, subprocess
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))


def rgba(p):
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED).astype(np.float32) / 255
    return im


def place(canvas, im, anchor, pos, scale, rot_deg, flipx=False):
    h, w = im.shape[:2]
    sx = -scale if flipx else scale
    th = np.deg2rad(rot_deg)
    R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]) @ np.diag([sx, scale])
    t = np.array(pos) - R @ np.array(anchor)
    M = np.hstack([R, t[:, None]]).astype(np.float32)
    H, W = canvas.shape[:2]
    pre = np.dstack([im[..., :3] * im[..., 3:], im[..., 3:]])
    wa = cv2.warpAffine(pre, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
    return canvas * (1 - wa[..., 3:]) + wa[..., :3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bgA'); ap.add_argument('bgB'); ap.add_argument('out'); ap.add_argument('--fps', type=float, default=30)
    ap.add_argument('--frames_dir')
    a = ap.parse_args()
    W, H = 1280, 720
    A = cv2.resize(cv2.imread(a.bgA), (W, H)).astype(np.float32) / 255
    B = cv2.resize(cv2.imread(a.bgB), (W, H)).astype(np.float32) / 255
    cam = rgba(os.path.join(HERE, 'assets/specials/X_camfix.png'))
    wipe = rgba(os.path.join(HERE, 'assets/specials/X_wipe.png'))
    fd = a.frames_dir or os.path.join(os.path.dirname(os.path.abspath(a.out)), '_spec')
    shutil.rmtree(fd, ignore_errors=True); os.makedirs(fd)
    k = 0
    # --- camfix: 1.5 s window, then 0.3 s gap, then a wipe right, then a wipe left
    plan = [('pad', 0.4), ('camfix', 1.5), ('pad', 0.4), ('wipe', 0.8), ('pad', 0.4), ('wipe_left', 0.8), ('pad', 0.3)]
    cur_bg = A
    for kind, D in plan:
        n = int(round(D * a.fps))
        for i in range(n):
            u = i / a.fps; p = min(1, max(0, u / D)); tt = (k / a.fps)
            f12 = int(np.floor(tt * 12))
            img = cur_bg.copy()
            if kind == 'camfix':
                h, w = cam.shape[:2]
                rng = np.random.RandomState(f12)
                j = rng.uniform([-5, -3], [5, 3]) if 0.15 < p < 0.85 else np.zeros(2)
                inn = min(1, u / 0.25); out = min(1, max(0, (u - (D - 0.25)) / 0.25))
                pos = np.array([W / 2, H * 1.33 + (1 - inn) * H * 0.8 + out * H * 1.0]) + j
                s = H * 1.7 / h * (1 + np.sin(inn * np.pi) * 0.06)
                rot = -4 + 6 * np.floor(p * 6) / 6
                img = place(img, cam, (w / 2, h), pos, s, rot)
            elif kind.startswith('wipe'):
                left = kind == 'wipe_left'
                h, w = wipe.shape[:2]
                e = p * p * (3 - 2 * p)
                x0, x1 = (1.3, -0.3) if left else (-0.3, 1.3)
                gx = W * (x0 + (x1 - x0) * e)
                # matte: next clip revealed behind the glove (60 px feather like the AE mask)
                xs = np.arange(W, dtype=np.float32)
                edge = gx + W * 0.04 if left else gx - W * 0.04
                m = np.clip(((xs - edge) if left else (edge - xs)) / 60 + 0.5, 0, 1)[None, :, None]
                nxt = B if cur_bg is A else A
                img = cur_bg * (1 - m) + nxt * m
                pos = (gx, H * (0.74 - 0.12 * np.sin(np.pi * e)))
                s = H * 1.15 / h
                rot = (1 if left else -1) * (-25 + 50 * p)
                img = place(img, wipe, (w / 2, h * 0.55), pos, s, rot, flipx=left)
                if i == n - 1:
                    cur_bg = nxt
            k += 1
            o8 = (np.clip(img, 0, 1) * 255).astype(np.uint8)
            cv2.putText(o8, f'{kind} {u:4.2f}s', (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.imwrite(os.path.join(fd, f'{k:05d}.png'), o8)
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-framerate', str(a.fps), '-i',
                    os.path.join(fd, '%05d.png'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', a.out], check=True)
    if not a.frames_dir:
        shutil.rmtree(fd, ignore_errors=True)
    print('wrote', a.out, k)


if __name__ == '__main__':
    main()
