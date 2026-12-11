"""Selective hue grade based on the approved Trilomo palette."""
import colorsys
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import numpy as np

PRESET = 'trilomo'
DEFAULT = 55
TARGETS = [(colorsys.rgb_to_hls(*(channel / 255 for channel in rgb)), width)
           for rgb, width in (((28, 80, 77), 33), ((102, 136, 103), 34), ((230, 98, 27), 23))]


def strength(value):
    try:
        return min(100, max(0, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT


def _smooth(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


@lru_cache(maxsize=1)
def _transform():
    grid = np.linspace(0, 1, 65, dtype=np.float32)
    blue, green, red = np.meshgrid(grid, grid, grid, indexing='ij')
    maximum, minimum = np.maximum.reduce([red, green, blue]), np.minimum.reduce([red, green, blue])
    chroma = maximum - minimum
    light = (maximum + minimum) / 2
    saturation = chroma / np.maximum(1e-7, 1 - abs(2 * light - 1))
    denom = np.maximum(chroma, 1e-7)
    hue = np.where(maximum == red, (green - blue) / denom,
                   np.where(maximum == green, (blue - red) / denom + 2, (red - green) / denom + 4)) * 60 % 360
    best, hue_delta, sat_delta = np.zeros_like(hue), np.zeros_like(hue), np.zeros_like(hue)
    for (target_hue, _, target_sat), width in TARGETS:
        delta = (target_hue * 360 - hue + 540) % 360 - 180
        score = _smooth(1 - abs(delta) / width)
        chosen = score > best
        hue_delta = np.where(chosen, delta, hue_delta)
        sat_delta = np.where(chosen, target_sat - saturation, sat_delta)
        best = np.maximum(best, score)
    weight = best * _smooth((saturation - .1) / .2) * _smooth((chroma - .085) / .11)
    return hue, saturation, light, hue_delta * weight, sat_delta * weight * .45


def table(amount):
    hue, saturation, light, hue_delta, sat_delta = _transform()
    factor = strength(amount) / 100
    phase = ((hue + hue_delta * factor) % 360) / 30
    amplitude = (saturation + sat_delta * factor) * np.minimum(light, 1 - light)
    channels = []
    for offset in (0, 8, 4):
        value = (phase + offset) % 12
        channels.append(light - amplitude * np.maximum(-1, np.minimum(np.minimum(value - 3, 9 - value), 1)))
    return np.clip(np.stack(channels, axis=-1), 0, 1)


def ff_filter(cache, amount):
    amount = strength(amount)
    if not amount:
        return ''
    folder = Path(cache) / 'luts'
    folder.mkdir(parents=True, exist_ok=True)
    path = (folder / f'trilomo-v1-{amount:03d}.cube').resolve()
    if not path.is_file():
        temporary = path.with_suffix('.' + uuid4().hex + '.tmp')
        try:
            with temporary.open('w', encoding='ascii', newline='\n') as output:
                output.write('LUT_3D_SIZE 65\n')
                np.savetxt(output, table(amount).reshape(-1, 3), fmt='%.6f')
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    escaped = path.as_posix().replace(':', r'\:').replace("'", r"'\''")
    return f"lut3d=file='{escaped}':interp=tetrahedral"
