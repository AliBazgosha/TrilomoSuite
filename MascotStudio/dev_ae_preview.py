"""Dev / QC: composite the After Effects export exactly like the MascotStudio rig does
(same pass files, same maths as the AE expressions), with a light circling the mascot.

python dev_ae_preview.py <data_dir> <out.mp4> [--size 640] [--audio voice.mp3] [--start 0] [--end 999]
"""
import os, sys, json, argparse, subprocess, shutil
import numpy as np, cv2


def load(p, cache):
    if p not in cache:
        im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        if im is None:
            raise FileNotFoundError(p)
        im = im.astype(np.float32) / (65535.0 if im.dtype == np.uint16 else 255.0)
        im = np.dstack([im[..., 2], im[..., 1], im[..., 0], im[..., 3]])
        cache[p] = cv2.resize(im, (SZ, SZ), interpolation=cv2.INTER_AREA)
        if len(cache) > 40:
            cache.pop(next(iter(cache)))
    return cache[p]


def levels(x, b, w):
    return np.clip((x - b) / max(w - b, 1e-4), 0, 1)


def nat(c, a):
    m = max(c.max(), 1e-6)
    return 1 - a + a * c / m


def norm(v):
    v = np.asarray(v, np.float32); return v / np.linalg.norm(v)


def shade(P, light, ui):
    """P: dict pass -> RGBA float.  Mirrors buildRig() in MascotStudio.jsx."""
    x, y, it = light['probe']
    it = float(np.clip(it * ui['intensity'], 0.02, 1.6))
    L = norm([x, y, ui['height']]); H = norm([L[0], L[1], L[2] + 1]); Lr = norm([L[0], L[1], -0.35])
    amb = light['amb']; key = light['key']
    s = 0.299 * amb[0] + 0.587 * amb[1] + 0.114 * amb[2]
    expo = min(1.08, max(0.6, 0.62 + s * 0.55 + min(it, 1) * 0.25))
    lit = nat(key, ui['color_strength']) * expo
    f = ui['shadow_floor'] + (1 - min(1, it)) * 0.3
    f = 1 - (1 - f) * ui['shadow_depth']; f = np.clip(f, 0, 1.2) * expo
    shd = nat(amb, ui['shadow_tint']) * f
    hl = np.minimum(1, nat(key, 1 - ui['hl_white']) * 0.7 * ui['shine'])
    rimc = np.minimum(1, nat(key, 0.9) * expo)
    linec = nat(amb, 0.35) * np.array([0.085, 0.055, 0.045])

    alb, a = P['C_albedo'][..., :3], P['C_albedo'][..., 3:]
    N = P['G_normal'][..., :3] * 2 - 1
    Ns = P['G_normal_smooth'][..., :3] * 2 - 1
    ndl = np.clip(N @ L, 0, 1); ndh = np.clip(N @ H, 0, 1); ndr = np.clip(Ns @ Lr, 0, 1)
    # cel
    cel = levels(ndl, (ui['cel_t'] - ui['cel_s']), (ui['cel_t'] + max(0.05, ui['cel_s'])))[..., None]
    col = alb * lit * cel + alb * shd * (1 - cel)
    # AO multiply
    ao = P['G_ao'][..., :1]; aoo = ui['ao']
    col = col * (1 - aoo + aoo * ao)
    # highlights (screen)
    r = ui['rough']
    t = 1 - (ui['hl_min'] + (ui['hl_max'] - ui['hl_min']) * min(1.3, it) ** 1.5) * (0.4 + 1.7 * r)
    sft = max(0.0005, ui['hl_soft'] * (0.3 + 2 * r))
    sm = levels(ndh, t - sft, t + sft)[..., None] * P['G_gloss'][..., 3:]
    op = 0.95 * min(1, it * 1.6) * min(1, ui['shine']) * (1.25 - 0.7 * r)
    sp = hl * sm * op
    col = 1 - (1 - col) * (1 - sp)
    # 1.5.1 wet gloss: broad sheen (same as the "wet gloss" layer of the rig)
    if ui.get('wet', 0) > 0:
        wb = 1 - 0.16 * (0.35 + r)
        wm = levels(ndh, wb, 1.0)[..., None] * P['G_gloss'][..., 3:]
        wo = min(1.0, 0.6 * min(2.0, ui['wet']) * min(1, it * 1.4))
        col = 1 - (1 - col) * (1 - hl * wm * wo)
    # rim
    rm = levels(ndr, ui['rim_w'], ui['rim_w'] + 0.05)[..., None] * min(1, 0.8 * min(1, it) * 0.85 * ui['rim'])
    col = col * (1 - rm) + rimc * rm
    # line art
    la = P['C_line'][..., 3:]
    col = col * (1 - la) + linec * la
    # relight amount
    ra = ui['amount']
    col = P['C_original'][..., :3] * (1 - ra) + col * ra
    return np.clip(col, 0, 1), a


UI = dict(intensity=1.0, height=0.55, color_strength=0.5, shadow_floor=0.42, shadow_depth=1.0, shadow_tint=0.45,
          hl_white=0.35, shine=1.0, rough=0.35, wet=0.0, hl_min=0.006, hl_max=0.032, hl_soft=0.004, cel_t=0.18, cel_s=0.035,
          ao=1.0, rim_w=0.22, rim=1.0, amount=1.0)


def main():
    global SZ
    ap = argparse.ArgumentParser()
    ap.add_argument('data'); ap.add_argument('out'); ap.add_argument('--size', type=int, default=640)
    ap.add_argument('--audio'); ap.add_argument('--start', type=float, default=0); ap.add_argument('--end', type=float, default=1e9)
    ap.add_argument('--frames_dir'); ap.add_argument('--every', type=int, default=1)
    ap.add_argument('--ui', default='', help='override panel values, e.g. cel_s=0.18,shine=0.35')
    a = ap.parse_args()
    for kv in filter(None, a.ui.split(',')):
        k, v = kv.split('='); UI[k.strip()] = float(v)
    SZ = a.size
    m = json.load(open(os.path.join(a.data, 'mascot_map.json')))
    fps = m['fps']; pd = os.path.join(a.data, 'passes')
    fd = a.frames_dir or os.path.join(os.path.dirname(os.path.abspath(a.out)), '_aeprev')
    shutil.rmtree(fd, ignore_errors=True); os.makedirs(fd)
    cache = {}
    W, Hh = SZ * 16 // 9 // 2 * 2, SZ
    yy, xx = np.mgrid[0:Hh, 0:W].astype(np.float32)
    i0, i1 = int(a.start * fps), min(m['n'], int(a.end * fps))
    k = 0
    for fr in range(i0, i1, a.every):
        tt = fr / fps
        P = {}
        for n in ('C_original', 'C_albedo', 'C_line'):
            P[n] = load(os.path.join(pd, n, f"{n}_{m['c'][fr] + 1:05d}.png"), cache)
        for n in ('G_ao', 'G_normal', 'G_normal_smooth', 'G_gloss'):
            P[n] = load(os.path.join(pd, n, f"{n}_{m['g'][fr] + 1:05d}.png"), cache)
        th = tt * 2 * np.pi / 6.0
        lx, ly = np.cos(th), np.sin(th) * 0.85
        key = np.array([1.0, 0.86, 0.68], np.float32); amb = np.array([0.42, 0.5, 0.66], np.float32)
        col, al = shade(P, dict(probe=(lx, ly, 0.9), key=key, amb=amb), UI)
        # background with the light source drawn
        cx, cy = W / 2 + lx * W * 0.42, Hh / 2 - ly / 0.85 * Hh * 0.42
        glow = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (W * 0.16) ** 2))[..., None]
        bg = np.array([0.16, 0.18, 0.24], np.float32) * (1 - glow) + key * glow * 0.9
        bg = np.ascontiguousarray(bg.astype(np.float32)); cv2.circle(bg, (int(cx), int(cy)), 8, (1.0, 0.95, 0.85), -1)
        # breathing / tilt / tremble as the AE layer transform does it (anim fps steps)
        ts = np.floor(tt * 12) / 12
        sy = 1 + 0.006 * np.sin(2 * np.pi * ts / 3.6)
        tl = m['tilt'][fr] if 'tilt' in m else 0.0
        j = m['jit'][fr] if 'jit' in m else (0, 0)
        ax, ay = SZ / 2, SZ * 950 / 1024                       # layer anchor (feet) like the AE layer
        th_r = np.deg2rad(tl)                                   # AE: positive = clockwise
        R2 = np.array([[np.cos(th_r), -np.sin(th_r)], [np.sin(th_r), np.cos(th_r)]]) @ np.diag([1, sy])
        off = np.array([W / 2 + j[0] * SZ / 1024, ay + j[1] * SZ / 1024])
        M = np.hstack([R2, (off - R2 @ np.array([ax, ay]))[:, None]]).astype(np.float32)
        rgba = np.dstack([col * al, al])
        wa = cv2.warpAffine(rgba, M, (W, Hh), flags=cv2.INTER_LINEAR, borderValue=0)
        out = bg * (1 - wa[..., 3:]) + wa[..., :3]
        o8 = np.ascontiguousarray((np.clip(out, 0, 1)[..., ::-1] * 255).astype(np.uint8))
        cv2.putText(o8, f'{tt:6.2f}s', (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        k += 1
        cv2.imwrite(os.path.join(fd, f'{k:05d}.png'), o8)
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, '-y', '-loglevel', 'error', '-framerate', str(fps / a.every), '-i', os.path.join(fd, '%05d.png')]
    if a.audio:
        cmd += ['-ss', str(a.start), '-i', a.audio, '-shortest', '-c:a', 'aac', '-b:a', '128k']
    cmd += ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', a.out]
    subprocess.run(cmd, check=True)
    if not a.frames_dir:
        shutil.rmtree(fd, ignore_errors=True)
    print('wrote', a.out, k, 'frames')


if __name__ == '__main__':
    main()
