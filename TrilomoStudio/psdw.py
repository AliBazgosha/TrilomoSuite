"""Trilomo 1.5 - a tiny layered PSD writer (RGBA layers, raw channels). Opens in Photoshop / Photopea / GIMP / Krita."""
import struct
import numpy as np


def _pascal(name):
    b = name.encode('latin-1', 'replace')[:255]
    s = bytes([len(b)]) + b
    return s + b'\x00' * ((4 - len(s) % 4) % 4)


def write(path, W, H, layers):
    """layers: [(name, PIL RGBA image of W x H or None)] bottom -> top. Empty layers are skipped."""
    recs, chans = [], []
    for name, im in layers:
        if im is None:
            continue
        a = np.asarray(im.convert('RGBA').resize((W, H)))
        ys, xs = np.nonzero(a[..., 3] > 0)
        if not len(xs):
            continue
        t, l, b, r = int(ys.min()), int(xs.min()), int(ys.max()) + 1, int(xs.max()) + 1
        c = a[t:b, l:r]
        data = []
        for cid, k in ((-1, 3), (0, 0), (1, 1), (2, 2)):
            data.append((cid, b'\x00\x00' + np.ascontiguousarray(c[..., k]).tobytes()))
        rec = struct.pack('>iiiiH', t, l, b, r, 4)
        for cid, d in data:
            rec += struct.pack('>hI', cid, len(d))
        extra = struct.pack('>I', 0) + struct.pack('>I', 0) + _pascal(name)
        rec += b'8BIMnorm' + bytes([255, 0, 8, 0]) + struct.pack('>I', len(extra)) + extra
        recs.append(rec); chans.append(b''.join(d for _, d in data))
    info = struct.pack('>h', len(recs)) + b''.join(recs) + b''.join(chans)
    if len(info) % 2:
        info += b'\x00'
    lmi = struct.pack('>I', len(info)) + info + struct.pack('>I', 0)
    # merged image (flattened over white)
    comp = np.full((H, W, 3), 255.0)
    for name, im in layers:
        if im is None:
            continue
        a = np.asarray(im.convert('RGBA').resize((W, H)), np.float32)
        al = a[..., 3:4] / 255
        comp = comp * (1 - al) + a[..., :3] * al
    comp = comp.clip(0, 255).astype(np.uint8)
    with open(path, 'wb') as fh:
        fh.write(b'8BPS' + struct.pack('>H6xHIIHH', 1, 3, H, W, 8, 3))
        fh.write(struct.pack('>I', 0))                  # colour mode data
        fh.write(struct.pack('>I', 0))                  # image resources
        fh.write(struct.pack('>I', len(lmi)) + lmi)
        fh.write(struct.pack('>H', 0))
        for k in range(3):
            fh.write(np.ascontiguousarray(comp[..., k]).tobytes())
    return path
