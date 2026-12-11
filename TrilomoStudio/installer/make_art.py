# -*- coding: utf-8 -*-
"""Builds the Setup wizard pictures from Trilomo's own icon (run by build_setup.bat; needs Pillow).
_cache/wizard.bmp (+ _2x) = the tall picture on the first/last page, _cache/wizard_small.bmp (+ _2x) = top-right badge."""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '_cache')
os.makedirs(OUT, exist_ok=True)
ico = Image.open(os.path.join(HERE, '..', 'web', 'trilomo.ico'))
ico.size = max(ico.ico.sizes())
icon = ico.convert('RGBA')

BG = (15, 21, 18)
PANEL = (23, 32, 25)
ACC = (242, 163, 58)
TEAL = (63, 201, 180)


def tall(scale):
    w, h = 164 * scale, 314 * scale
    im = Image.new('RGB', (w, h), BG)
    d = ImageDraw.Draw(im)
    # quiet lagoon bands (flat, no gradients)
    for i, c in enumerate([(20, 29, 24), (24, 35, 29), (28, 41, 34)]):
        y = int(h * (0.62 + i * 0.1))
        d.rectangle([0, y, w, h], fill=c)
    d.rectangle([0, int(h * 0.62) - 2 * scale, w, int(h * 0.62)], fill=TEAL)
    s = int(w * 0.62)
    ic = icon.resize((s, s), Image.LANCZOS)
    im.paste(ic, ((w - s) // 2, int(h * 0.2)), ic)
    d.rectangle([int(w * 0.18), int(h * 0.9), int(w * 0.82), int(h * 0.9) + 3 * scale], fill=ACC)
    return im


def small(px):
    im = Image.new('RGB', (px, px), (255, 255, 255))
    ic = icon.resize((px, px), Image.LANCZOS)
    im.paste(ic, (0, 0), ic)
    return im


tall(1).save(os.path.join(OUT, 'wizard.bmp'))
tall(2).save(os.path.join(OUT, 'wizard_2x.bmp'))
small(55).save(os.path.join(OUT, 'wizard_small.bmp'))
small(110).save(os.path.join(OUT, 'wizard_small_2x.bmp'))
print('art ok')
