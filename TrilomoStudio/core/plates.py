"""Trilomo 1.5.10 - shared background plates.

One master background per place (and camera height) is generated; the closer shots of that place are CUT from it:
zoom (the closer lens), a new centre (same place, new view), a soft blur for close-ups (depth of field), a small tilt for dutch.
The plan comes from direction.share_plan(); this module only does the pixels (Pillow).
"""
import os

try:
    from PIL import Image, ImageFilter
except Exception:                                          # pragma: no cover
    Image = ImageFilter = None


def cut(src, dst, crop, size=None):
    """src = the master plate, dst = the shot's background, crop = {'z','cx','cy','blur','rot'} (direction.crop_spec).
    size = (W, H) of the output (default: the master's own size, so a 4K master gives 4K shots). -> dst"""
    if Image is None:
        raise RuntimeError('Pillow is missing')
    c = crop or {}
    z = max(1.0, float(c.get('z') or 1.0))
    im = Image.open(src)
    im.load()
    im = im.convert('RGB')
    W0, H0 = im.size
    W, H = size or (W0, H0)
    rot = float(c.get('rot') or 0.0)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=False)
    cw, ch = W0 / z, H0 / z
    tw, th = (cw, cw * H / W) if cw * H / W <= ch else (ch * W / H, ch)    # keep the output's aspect inside the window
    cx, cy = float(c.get('cx', 0.5)) * W0, float(c.get('cy', 0.5)) * H0
    x0 = min(max(0.0, cx - tw / 2), W0 - tw)
    y0 = min(max(0.0, cy - th / 2), H0 - th)
    out = im.resize((int(W), int(H)), Image.LANCZOS, box=(x0, y0, x0 + tw, y0 + th))
    b = float(c.get('blur') or 0.0)
    if b > 0:
        out = out.filter(ImageFilter.GaussianBlur(radius=max(0.5, b * 0.011 * H)))
    os.makedirs(os.path.dirname(os.path.abspath(dst)) or '.', exist_ok=True)
    ext = os.path.splitext(dst)[1].lower()
    if ext in ('.jpg', '.jpeg'):
        out.save(dst, quality=95)
    elif ext == '.webp':
        out.save(dst, quality=95)
    else:
        out.save(dst)
    return dst
