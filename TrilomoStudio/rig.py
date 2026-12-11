"""Trilomo 1.1 (phase 11.3 / 11.4) - living plates + character rig, rendered locally (no Adobe, no AI, free).

  living_plate(img, out)      an environment plate -> a seamless "alive" loop (camera breath, light flicker, floating dust)
  seamless(video, out)        a Flow loop (first frame = last frame) -> cross-faded so the seam can never show
  build(...)                  shot layers (plate loop, subject, face stickers from layers.face_layers) -> rig.json
  render(rig, ...)            one shot clip: plate loop + breathing / head sway (smooth deformation, no cut edges) +
                              blinks, pupils, brows on emphasis, mouth (lip-flap from the voice when the character speaks)
  limbs (experimental, off)   a small arm swing for people, from the subject outline (no pose model needed)

Frames are composed with numpy (OpenCV remap when present) and piped into ffmpeg.
"""
import os, json, math, random, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import cv2
except Exception:                               # pragma: no cover
    cv2 = None

FPS = 30
NOWIN = 0x08000000 if os.name == 'nt' else 0


FF = {'exe': None}                  # the app's ffmpeg (settings) when set by the native renderer


def ffmpeg():
    if FF['exe']:
        return FF['exe']
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def _enc(out, W, H, fps, q='final'):
    return [ffmpeg(), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H), '-r', str(fps), '-i', '-',
            '-an', '-c:v', 'libx264', '-preset', 'veryfast' if q == 'final' else 'ultrafast', '-crf', '17' if q == 'final' else '26',
            '-pix_fmt', 'yuv420p', '-g', str(fps), '-movflags', '+faststart', out]


class Writer:
    def __init__(self, out, W, H, fps, q='final'):
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        self.tmp = out + '.part.mp4'; self.out = out
        self.p = subprocess.Popen(_enc(self.tmp, W, H, fps, q), stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)

    def put(self, rgb):
        self.p.stdin.write(np.ascontiguousarray(rgb[..., :3], dtype=np.uint8).tobytes())

    def close(self):
        self.p.stdin.close()
        err = self.p.stderr.read().decode('utf-8', 'replace')
        if self.p.wait() != 0:
            raise RuntimeError('ffmpeg: ' + err[-400:])
        os.replace(self.tmp, self.out)
        return self.out


class Reader:
    """frames of a (looped) video, scaled to cover W x H"""
    def __init__(self, path, W, H, fps, start=0.0, zoom=1.0, fx=0.5, fy=0.5):
        zoom = max(1.0, float(zoom or 1)); W2, H2 = int(W * zoom) // 2 * 2, int(H * zoom) // 2 * 2
        vf = 'fps=%s,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d:(iw-%d)*%.3f:(ih-%d)*%.3f' % (fps, W2, H2, W, H, W, fx, H, fy)
        self.W, self.H = W, H
        self.p = subprocess.Popen([ffmpeg(), '-loglevel', 'error', '-stream_loop', '-1', '-ss', '%.3f' % max(0, start), '-i', path,
                                   '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
        self.n = W * H * 3

    def get(self):
        b = self.p.stdout.read(self.n)
        if len(b) < self.n:
            raise RuntimeError('PLATE_READ')
        return np.frombuffer(b, np.uint8).reshape(self.H, self.W, 3)

    def close(self):
        try:
            self.p.kill()
        except Exception:
            pass


def probe_dur(path):
    try:
        r = subprocess.run([ffmpeg(), '-i', path], capture_output=True, text=True, creationflags=NOWIN)
        import re
        m = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r.stderr)
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    except Exception:
        return 0.0


# ---------------------------------------------------------------- geometry helpers
def cover(img, W, H, zoom=1.0, fx=0.5, fy=0.5):
    """PIL image -> cover W x H (with zoom around fx, fy); returns (image, k, ox, oy) mapping src px -> dst px"""
    iw, ih = img.size
    k = max(W / float(iw), H / float(ih)) * zoom
    nw, nh = max(1, int(round(iw * k))), max(1, int(round(ih * k)))
    ox = int(round((W - nw) * fx)); oy = int(round((H - nh) * fy))
    return img.resize((nw, nh), Image.LANCZOS), k, ox, oy


def paste(dst, src, x, y):
    """alpha-over an RGBA numpy image onto an RGB(float) canvas at integer x, y"""
    H, W = dst.shape[:2]
    h, w = src.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    a = s[..., 3:4] / 255.0
    dst[y0:y1, x0:x1] = dst[y0:y1, x0:x1] * (1 - a) + s[..., :3] * a


def remap(img, mx, my):
    """bilinear sample img (H,W,C) at float maps"""
    if cv2 is not None:
        return cv2.remap(img, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    H, W = img.shape[:2]
    x0 = np.floor(mx).astype(np.int32); y0 = np.floor(my).astype(np.int32)
    fx = (mx - x0)[..., None]; fy = (my - y0)[..., None]
    out = np.zeros(mx.shape + (img.shape[2],), np.float32)
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            xx, yy = x0 + dx, y0 + dy
            ok = ((xx >= 0) & (xx < W) & (yy >= 0) & (yy < H))[..., None]
            out += np.where(ok, img[np.clip(yy, 0, H - 1), np.clip(xx, 0, W - 1)], 0) * wx * wy
    return out.clip(0, 255).astype(np.uint8)


def _ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- 11.3 living plates
def living_plate(img_path, out, W=1080, H=1920, fps=FPS, secs=8.0, seed=1, strength=1.0, q='final'):
    """procedural, seamless loop: every motion is periodic in `secs` (frame N == frame 0)"""
    rnd = random.Random(seed)
    src = Image.open(img_path).convert('RGB')
    base, k, ox, oy = cover(src, int(W * 1.1), int(H * 1.1))
    base = np.asarray(base.crop((0 - ox if ox < 0 else 0, 0 - oy if oy < 0 else 0, (0 - ox if ox < 0 else 0) + int(W * 1.1), (0 - oy if oy < 0 else 0) + int(H * 1.1))), np.uint8)
    BH, BW = base.shape[:2]
    N = int(round(secs * fps))
    T = float(N)
    parts = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1.0, 3.2) * W / 1080.0, rnd.uniform(0.10, 0.32),
              rnd.uniform(8, 40) * W / 1080.0, rnd.uniform(10, 60) * W / 1080.0, rnd.choice((1, 1, 2)), rnd.choice((1, 2)),
              rnd.uniform(0, 6.283), rnd.uniform(0, 6.283)) for _ in range(int(46 * strength))]
    sprite = {}
    wr = Writer(out, W, H, fps, q)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for i in range(N):
        ph = 2 * math.pi * i / T
        z = 1.0 + 0.018 * strength * (0.5 + 0.5 * math.sin(ph))
        cx = BW / 2 + 0.006 * W * strength * math.sin(ph + 1.1)
        cy = BH / 2 + 0.004 * H * strength * math.sin(2 * ph + 0.4)
        mx = cx + (xx - W / 2) / z
        my = cy + (yy - H / 2) / z
        fr = remap(base, mx, my).astype(np.float32)
        b = 1 + strength * (0.016 * math.sin(3 * ph) + 0.008 * math.sin(7 * ph + 0.7))
        fr *= b
        for (x0, y0, r, a, ax, ay, kx, ky, p1, p2) in parts:
            x = (x0 + ax * math.sin(kx * ph + p1)) % W
            y = (y0 + ay * math.sin(ky * ph + p2)) % H
            rr = max(1, int(round(r)))
            if rr not in sprite:
                g = np.mgrid[-2 * rr:2 * rr + 1, -2 * rr:2 * rr + 1]
                sprite[rr] = np.exp(-(g[0] ** 2 + g[1] ** 2) / (2.0 * rr * rr)).astype(np.float32)
            s = sprite[rr]
            xi, yi = int(x) - 2 * rr, int(y) - 2 * rr
            y0_, y1_, x0_, x1_ = max(0, yi), min(H, yi + s.shape[0]), max(0, xi), min(W, xi + s.shape[1])
            if y0_ < y1_ and x0_ < x1_:
                aa = (s[y0_ - yi:y1_ - yi, x0_ - xi:x1_ - xi] * a)[..., None]
                fr[y0_:y1_, x0_:x1_] = fr[y0_:y1_, x0_:x1_] * (1 - aa) + 255 * aa
        wr.put(fr.clip(0, 255).astype(np.uint8))
    return wr.close()


def seamless(src, out, fade=0.5):
    """[fade .. L] then its last `fade` s cross-fades into [0 .. fade]: the clip ends on the frame it starts with"""
    L = probe_dur(src)
    if L <= 3 * fade:
        raise RuntimeError('LOOP_TOO_SHORT')
    f = ("[0:v]split[a][b];[a]trim=start=%.3f,setpts=PTS-STARTPTS[A];[b]trim=0:%.3f,setpts=PTS-STARTPTS[B];"
         "[A][B]xfade=transition=fade:duration=%.3f:offset=%.3f,format=yuv420p[v]") % (fade, fade, fade, L - 2 * fade)
    tmp = out + '.part.mp4'
    r = subprocess.run([ffmpeg(), '-y', '-loglevel', 'error', '-i', src, '-filter_complex', f, '-map', '[v]', '-an', '-c:v', 'libx264',
                        '-preset', 'veryfast', '-crf', '17', '-movflags', '+faststart', tmp], capture_output=True, text=True, creationflags=NOWIN)
    if r.returncode:
        raise RuntimeError('ffmpeg: ' + r.stderr[-400:])
    os.replace(tmp, out)
    return out


def ambience(src, out):
    """the Flow loop's own sound (wind, room tone) as an ambience track - Veo makes it for free"""
    r = subprocess.run([ffmpeg(), '-y', '-loglevel', 'error', '-i', src, '-vn', '-ac', '2', '-ar', '48000', out], capture_output=True, creationflags=NOWIN)
    return out if r.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 2000 else None


# ---------------------------------------------------------------- 11.4 rig
def voice_env(path, fps=FPS):
    """RMS envelope of the voice per frame, 0..1 (needs a wav or anything ffmpeg reads)"""
    if not path or not os.path.isfile(path):
        return None
    try:
        r = subprocess.run([ffmpeg(), '-loglevel', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True, creationflags=NOWIN)
        x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    except Exception:
        return None
    hop = 16000 // fps
    n = len(x) // hop
    if n < 2:
        return None
    e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1))
    ref = np.percentile(e, 95) or 1
    return np.clip(e / ref, 0, 1)


def emphasis_times(words):
    """word start times that deserve a brow raise: questions, exclamations, ALL CAPS, numbers"""
    out = []
    for w in words or []:
        t = str(w.get('text') or '')
        core = t.strip('.,!?;:"\'')
        if t.endswith(('?', '!')) or (len(core) > 2 and core.isupper()) or any(ch.isdigit() for ch in core):
            out.append(float(w.get('t', 0)))
    return out


def build(out_dir, subject_png, plate, face_dir=None, shot=None):
    """write rig.json describing the layers of one shot; returns the dict"""
    os.makedirs(out_dir, exist_ok=True)
    rig = {'v': 1, 'subject': subject_png, 'plate': plate, 'face': None, 'shot': shot or {}}
    if face_dir and os.path.isfile(os.path.join(face_dir, 'face.json')):
        meta = json.load(open(os.path.join(face_dir, 'face.json')))
        rig['face'] = {'dir': face_dir, 'base': os.path.join(face_dir, 'base.png'), 'parts': meta['parts'], 'info': meta['face']}
    json.dump(rig, open(os.path.join(out_dir, 'rig.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return rig


def _schedule(rnd, dur, lo, hi):
    t, out = rnd.uniform(0.3, lo), []
    while t < dur:
        out.append(t); t += rnd.uniform(lo, hi)
    return out


def render(rig, out, t0=0.0, dur=3.0, W=1080, H=1920, fps=FPS, words=None, voice=None, speaks=False, limbs=False,
           seed=1, strength=1.0, q='final', progress=None):
    """one shot clip. words = [{'t','e','text'}] absolute times; t0 = the shot's start on the timeline"""
    rnd = random.Random(seed)
    N = max(1, int(round(dur * fps)))
    face = rig.get('face')
    if not (rig.get('shot') or {}).get('breathe', True):
        strength = strength * 0.35                                    # objects / animals without a face: barely moves
    sub_src = Image.open(face['base'] if face and os.path.isfile(face['base']) else rig['subject']).convert('RGBA')
    sim, k, ox, oy = cover(sub_src, W, H)
    sub = np.zeros((H, W, 4), np.uint8)                        # the subject on a frame-sized canvas (cover crop)
    sarr = np.asarray(sim, np.uint8)
    x0, y0 = max(0, ox), max(0, oy)
    sub[y0:y0 + min(H - y0, sarr.shape[0] - (y0 - oy)), x0:x0 + min(W - x0, sarr.shape[1] - (x0 - ox))] = \
        sarr[y0 - oy:y0 - oy + min(H - y0, sarr.shape[0] - (y0 - oy)), x0 - ox:x0 - ox + min(W - x0, sarr.shape[1] - (x0 - ox))]
    SH, SW = H, W
    al = sub[..., 3]
    ys_, xs_ = np.nonzero(al > 40)
    if not len(ys_):
        raise RuntimeError('EMPTY_SUBJECT')
    by0, by1, bx0, bx1 = ys_.min(), ys_.max(), xs_.min(), xs_.max()
    bottom = float(by1)
    # neck pivot + head size from the eyes (or the top of the outline)
    if face and face['info'].get('eyes'):
        E = face['info']['eyes']
        ecx = np.mean([e['cx'] for e in E]) * k + ox; ecy = np.mean([e['cy'] for e in E]) * k + oy
        fh = max(np.mean([e['h'] for e in E]) * k * 3.2, (by1 - by0) * 0.12)
        nx, ny = ecx, ecy + fh * 0.95
    else:
        fh = (by1 - by0) * 0.28
        nx, ny = (bx0 + bx1) / 2.0, by0 + fh * 1.1
    # shadow under the subject (a soft contact shadow so the layer sits on the plate)
    sh_a = np.asarray(Image.fromarray(al).filter(ImageFilter.GaussianBlur(max(4, W // 90))), np.float32) / 255 * 0.28 * strength
    # plate
    plate = rig.get('plate') or ''
    crop = (rig.get('shot') or {}).get('crop') or {}
    cz, cfx, cfy = float(crop.get('zoom', 1.0)), float(crop.get('fx', 0.5)), float(crop.get('fy', 0.5))
    rd = Reader(plate, W, H, fps, start=t0 % max(0.1, probe_dur(plate) or 8), zoom=cz, fx=cfx, fy=cfy) \
        if plate and plate.lower().endswith(('.mp4', '.mov', '.webm', '.m4v')) and os.path.isfile(plate) else None
    still = None
    if rd is None:
        if plate and os.path.isfile(plate):
            im, _, px, py = cover(Image.open(plate).convert('RGB'), W, H, cz, cfx, cfy)
            still = np.asarray(im.crop((-px, -py, -px + W, -py + H)), np.uint8)
        else:
            still = np.full((H, W, 3), 40, np.uint8)
    # parts (scaled to the canvas)
    parts = {}
    if face:
        for name, m in face['parts'].items():
            p = os.path.join(face['dir'], name + '.png')
            if not os.path.isfile(p):
                continue
            im = Image.open(p).convert('RGBA')
            im = im.resize((max(1, int(round(im.width * k))), max(1, int(round(im.height * k)))), Image.LANCZOS)
            parts[name] = {'img': im, 'x': m['x'] * k + ox, 'y': m['y'] * k + oy, 'cx': m['cx'] * k + ox, 'cy': m['cy'] * k + oy}
    eyes = {s: parts.get('eye_' + s) for s in 'lr' if parts.get('eye_' + s)}
    blinks = _schedule(rnd, dur, 2.2, 5.0)
    looks = [(t, rnd.uniform(-1, 1), rnd.uniform(-0.6, 0.6)) for t in _schedule(rnd, dur, 1.2, 3.2)]
    emph = [t - t0 for t in emphasis_times(words) if t0 - 0.2 <= t <= t0 + dur]
    env = voice_env(voice, fps) if speaks else None
    ph0 = rnd.uniform(0, 6.283)
    yy, xx = np.mgrid[0:SH, 0:SW].astype(np.float32)
    w_head = _ss(ny + fh * 0.45 - yy, 0, fh * 0.75)            # 1 above the neck, 0 at the shoulders
    # limbs (experimental): the outer columns of the lower body swing a little around the shoulder line
    w_arm = None
    if limbs:
        cxm = (bx0 + bx1) / 2.0; half = max(1.0, (bx1 - bx0) / 2.0)
        side = np.clip((np.abs(xx - cxm) - half * 0.45) / (half * 0.4), 0, 1)
        w_arm = side * _ss(yy - ny, fh * 0.25, fh * 1.1) * (1 - _ss(yy - ny, fh * 3.2, fh * 4.2))
    wr = Writer(out, W, H, fps, q)
    try:
        for i in range(N):
            t = i / float(fps)
            T = t0 + t
            br = 0.011 * strength * math.sin(2 * math.pi * T / 3.7 + ph0)              # breathing
            th = math.radians(1.6 * strength) * (math.sin(2 * math.pi * T / 4.9 + ph0) * 0.7 + math.sin(2 * math.pi * T / 2.3) * 0.3)
            bob = fh * 0.012 * strength * math.sin(2 * math.pi * T / 2.9 + 1.3)
            # inverse warp: dst (xx, yy) <- src
            sy = 1 + br
            srcy = bottom + (yy - bottom) / sy
            srcx = xx.copy()
            c, s_ = math.cos(-th), math.sin(-th)
            dx, dy = srcx - nx, srcy - ny - bob * w_head
            rx = nx + c * dx - s_ * dy
            ry = ny + s_ * dx + c * dy
            mx = srcx + (rx - srcx) * w_head
            my = srcy + (ry - srcy) * w_head
            if w_arm is not None:
                sw = math.radians(5.0) * math.sin(2 * math.pi * T / 2.6 + ph0)
                cc, ss2 = math.cos(-sw), math.sin(-sw)
                ax_ = np.where(xx < (bx0 + bx1) / 2.0, bx0 + (bx1 - bx0) * 0.25, bx0 + (bx1 - bx0) * 0.75)
                ddx, ddy = mx - ax_, my - (ny + fh * 0.3)
                mx = mx + ((ax_ + cc * ddx - ss2 * ddy) - mx) * w_arm * np.where(xx < (bx0 + bx1) / 2.0, 1, -1).clip(0, 1)
                my = my + (((ny + fh * 0.3) + ss2 * ddx + cc * ddy) - my) * w_arm * np.where(xx < (bx0 + bx1) / 2.0, 1, -1).clip(0, 1)
            S = remap(sub, mx, my)
            bg = (rd.get() if rd is not None else still).astype(np.float32)
            sa = remap(np.repeat((sh_a * 255).astype(np.uint8)[..., None], 3, 2), mx, my - H * 0.006)
            sa = sa[..., :1].astype(np.float32) / 255
            fr = bg * (1 - sa)
            a = S[..., 3:4].astype(np.float32) / 255
            fr = fr * (1 - a) + S[..., :3].astype(np.float32) * a

            def head_pt(px, py):                                   # where a point of the head is in this frame
                wy = float(_ss(ny + fh * 0.45 - py, 0, fh * 0.75))
                py2 = bottom + (py - bottom) * sy
                ddx, ddy = px - nx, py2 - ny
                qx = nx + math.cos(th) * ddx - math.sin(th) * ddy
                qy = ny + math.sin(th) * ddx + math.cos(th) * ddy + bob
                return px + (qx - px) * wy, py2 + (qy - py2) * wy
            # blink 0..1 (1 = open)
            bl = 1.0
            for tb in blinks:
                d = (t - tb) / 0.16
                if 0 <= d <= 1:
                    bl = min(bl, 0.08 + 0.92 * abs(1 - 2 * d))
            lx = ly = 0.0
            for (tl, gx, gy) in looks:
                if t >= tl:
                    e = float(_ss(t - tl, 0, 0.12))
                    lx, ly = lx + (gx - lx) * e, ly + (gy - ly) * e
            raise_ = 0.0
            for te in emph:
                d = t - te
                if -0.15 <= d <= 0.9:
                    raise_ = max(raise_, float(_ss(d, -0.15, 0.05) * (1 - _ss(d, 0.45, 0.9))))
            deg = -math.degrees(th)
            for name, pdat in parts.items():
                im = pdat['img']
                kind, side = name.split('_')[0], name[-1]
                cx, cy = pdat['cx'], pdat['cy']
                img2 = im
                if kind in ('eye', 'pupil') and side in eyes:
                    e = eyes[side]
                    ecx, ecy = e['cx'], e['cy']
                    if kind == 'pupil':
                        cx += lx * e['img'].width * 0.16; cy += ly * e['img'].height * 0.12
                    if bl < 0.999:
                        nh = max(1, int(im.height * bl))
                        img2 = im.resize((im.width, nh), Image.BILINEAR)
                        top = (pdat['y'] - ecy) * bl + ecy
                        cy = top + nh / 2.0 + (cy - pdat['cy']) * bl if kind == 'pupil' else top + nh / 2.0
                elif kind == 'brow':
                    cy -= raise_ * (eyes[side]['img'].height * 0.22 if side in eyes else im.height)
                elif name == 'mouth':
                    amp = float(env[min(len(env) - 1, int(T * fps))]) if env is not None else 0.0
                    if amp > 0.18:
                        mw = im.width
                        oh = max(2, int(mw * 0.42 * min(1, amp)))
                        mo = Image.new('RGBA', (mw, im.height + oh), (0, 0, 0, 0))
                        dd = ImageDraw.Draw(mo)
                        dd.ellipse([mw * 0.14, im.height * 0.5 - oh * 0.15, mw * 0.86, im.height * 0.5 + oh], fill=(14, 12, 12, 255))
                        dd.ellipse([mw * 0.34, im.height * 0.5 + oh * 0.45, mw * 0.66, im.height * 0.5 + oh * 0.92], fill=(150, 52, 58, 255))
                        img2 = mo
                        cy += oh * 0.42
                    elif not speaks:
                        sx = 1 + 0.03 * math.sin(2 * math.pi * T / 3.1 + ph0)
                        img2 = im.resize((max(1, int(im.width * sx)), im.height), Image.BILINEAR)
                hx, hy = head_pt(cx, cy)
                if abs(deg) > 0.05:
                    img2 = img2.rotate(deg, resample=Image.BICUBIC, expand=True)
                arr = np.asarray(img2, np.uint8)
                paste(fr, arr, int(round(hx - arr.shape[1] / 2.0)), int(round(hy - arr.shape[0] / 2.0)))
            wr.put(fr.clip(0, 255).astype(np.uint8))
            if progress and i % 15 == 0:
                progress(i, N)
    finally:
        if rd is not None:
            rd.close()
    return wr.close()
