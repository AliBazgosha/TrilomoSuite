"""Approved character-sheet poses and their reusable cut-out assets."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from core import direction
from core.cast_direction import LEAD

def root(project):
    return Path(project) / '05_photoshop' / 'character_rig'


def _write(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def source_stamp(sheet):
    if not sheet:
        return None
    try:
        file = Path(sheet)
        stat = file.stat()
        return [str(file.resolve()), stat.st_mtime_ns, stat.st_size]
    except OSError:
        return None


def approved(project, sheet):
    manifest = _read(root(project) / 'approved.json')
    stamp = source_stamp(sheet)
    if stamp is None or manifest.get('source') != stamp:
        return []
    return [pose for pose in manifest.get('poses', []) if (root(project) / pose['id'] / 'puppet.json').is_file()]


def _rectangle(raw):
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        raise ValueError('کادر پوز معتبر نیست.')
    coordinates = tuple(round(float(value), 6) for value in raw)
    if not all(math.isfinite(value) and 0 <= value <= 1 for value in coordinates):
        raise ValueError('کادر پوز باید داخل شیت باشد.')
    left, top, right, bottom = coordinates
    if right - left < .025 or bottom - top < .05:
        raise ValueError('کادر را دور یک پوز کامل بکش.')
    return coordinates


def _cutout(image):
    import layers

    rgba = np.array(image.convert('RGBA'))
    if np.all(rgba[..., 3] == 255):
        rgb = rgba[..., :3].copy()
        keyed, alpha, info = layers.chroma_key(rgb)
        if layers.key_ok(info) and layers.alpha_ok(alpha):
            rgba = keyed
        else:
            border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
            background = np.median(border, axis=0)
            distance = np.linalg.norm(rgb - background, axis=2)
            if np.quantile(np.linalg.norm(border - background, axis=1), .90) < 28:
                mask = Image.fromarray(np.where(distance < 30, 0, 255).astype(np.uint8)).copy()
                for point in [(xx, yy) for xx in range(0, mask.width, 4) for yy in (0, mask.height - 1)] + [
                        (xx, yy) for yy in range(0, mask.height, 4) for xx in (0, mask.width - 1)]:
                    if mask.getpixel(point) == 0:
                        ImageDraw.floodfill(mask, point, 127)
                rgba[..., 3] = np.where(np.asarray(mask) == 127, 0, 255)
            if not layers.alpha_ok(rgba[..., 3]) and layers.ml_ready():
                alpha = layers.ml_alpha(rgb)
                if alpha is not None:
                    rgba[..., 3] = alpha
    alpha = rgba[..., 3]
    if not layers.alpha_ok(alpha) or np.mean(alpha > 64) > .88:
        raise ValueError('پوز از زمینهٔ شیت جدا نشد؛ دور همان پوز کامل کمی حاشیه بگذار.')
    rim = np.concatenate((alpha[0], alpha[-1], alpha[:, 0], alpha[:, -1]))
    if np.mean(rim > 64) > .05:
        raise ValueError('سوژه به لبهٔ کادر رسیده؛ کادر پوز را بزرگ‌تر بگیر.')
    return Image.fromarray(rgba)


def registration(folder, manifest):
    from PIL import ImageChops

    folder = Path(folder)
    size = tuple(manifest['size'])
    parts = manifest['parts']
    composed = Image.new('RGBA', size)
    pieces, names = [], set()
    for piece in sorted(parts, key=lambda entry: entry['z']):
        with Image.open(folder / piece['file']) as source:
            image = source.convert('RGBA')
        left, top = piece['x'], piece['y']
        width, height = image.size
        if (not image.getchannel('A').getbbox() or image.size != (piece['w'], piece['h'])
                or not (0 <= left < left + width <= size[0] and 0 <= top < top + height <= size[1])):
            raise ValueError('قطعهٔ ریگ خارج از مختصات پوز است: ' + piece['name'])
        if piece['name'] in names or not all(math.isfinite(point) for point in (*piece['pivot'], *piece['tip'])):
            raise ValueError('نقطهٔ اتصال قطعه معتبر نیست: ' + piece['name'])
        names.add(piece['name'])
        composed.alpha_composite(image, (left, top))
        pieces.append((piece['name'], image))
    if any(piece['parent'] and piece['parent'] not in names for piece in parts):
        raise ValueError('یکی از قطعه‌های متصل به بدن در ریگ موجود نیست.')
    with Image.open(folder / 'base.png') as source:
        silhouette = source.getchannel('A').point(lambda alpha: 255 if alpha > 96 else 0)
        fitted = composed.getchannel('A').point(lambda alpha: 255 if alpha > 64 else 0)
        missing = ImageChops.subtract(silhouette, fitted).histogram()[255]
        total = silhouette.histogram()[255]
        if not total or missing / total > .02:
            raise ValueError('قطعه‌ها بیش از ۲٪ از سطح پوز را بازسازی نکردند؛ کادر و پوز را بازبینی کن.')
        assembled = source.convert('RGBA')
    scale = min(1, 320 / max(size))
    pieces.insert(0, ('Assembled', assembled))
    tiles = [(name, image.resize(tuple(max(1, round(value * scale)) for value in image.size), Image.Resampling.LANCZOS))
             for name, image in pieces]
    cell_width = max(image.width for _, image in tiles) + 18
    cell_height = max(image.height for _, image in tiles) + 30
    columns = min(5, len(tiles))
    atlas = Image.new('RGBA', (columns * cell_width, math.ceil(len(tiles) / columns) * cell_height), '#172420')
    draw = ImageDraw.Draw(atlas)
    for index, (name, image) in enumerate(tiles):
        left = index % columns * cell_width
        top = index // columns * cell_height
        atlas.alpha_composite(image, (left + (cell_width - image.width) // 2, top))
        draw.text((left + 8, top + cell_height - 23), name, fill='white')
    atlas.save(folder / 'parts-atlas.png')
    manifest['registration'] = {'missing_alpha_fraction': missing / total, 'parts': len(parts)}


def approve(project, sheet, specifications, build, characters=()):
    stamp = source_stamp(sheet)
    if stamp is None:
        raise ValueError('اول تصویر کاراکترشیت را آماده کن.')
    if not isinstance(specifications, list) or not 1 <= len(specifications) <= 24:
        raise ValueError('بین یک تا ۲۴ پوز از شیت انتخاب کن.')
    directory = root(project)
    directory.mkdir(parents=True, exist_ok=True)
    previous = _read(directory / 'approved.json')
    cast = {row['id']: row for row in characters} or {LEAD: {}}
    with Image.open(sheet) as original:
        image = ImageOps.exif_transpose(original)
        poses = []
        for spec in specifications:
            view = spec.get('view')
            if view not in direction.VIEWS:
                raise ValueError('زاویهٔ یکی از پوزها معتبر نیست.')
            box = _rectangle(spec.get('box'))
            actor = spec.get('actor') or next(iter(cast))
            if actor not in cast:
                raise ValueError('شخصیت این پوز در فهرست استوری‌بورد نیست.')
            parts = [stamp, view, box, actor, cast[actor].get('plan')] if characters else [stamp, view, box]
            token = hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:24]
            if any(pose['id'] == token for pose in poses):
                raise ValueError('این کادر و زاویه قبلاً در فهرست پوزهاست.')
            target = directory / token
            if not (target / 'puppet.json').is_file():
                width, height = image.size
                crop = image.crop((round(box[0] * width), round(box[1] * height), round(box[2] * width), round(box[3] * height)))
                crop.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                with tempfile.TemporaryDirectory(dir=directory) as temporary:
                    staging = Path(temporary) / 'pose'
                    staging.mkdir()
                    _cutout(crop).save(staging / 'source.png')
                    inputs = (str(staging / 'source.png'), str(staging), view)
                    build(*inputs, cast[actor]) if characters else build(*inputs)
                    staging.replace(target)
            poses.append({'id': token, 'actor': actor, 'view': view, 'box': box, 'name': str(spec.get('name') or '')[:48]})
        if source_stamp(sheet) != stamp:
            raise ValueError('شیت در حین ساخت تغییر کرد؛ دوباره پوزها را تأیید کن.')
        originals = {pose['id'] for pose in poses}
        revisions = [pose for pose in previous.get('poses', []) if pose.get('derived_from') in originals]
        _write(directory / 'approved.json', {'source': stamp, 'poses': poses + revisions})
    return poses


def selection(project, key, view, poses, actor=LEAD):
    choices = _read(root(project) / 'shots.json')
    choice = choices.get(f'{key}:{actor}') or (choices.get(key) if actor == LEAD else None)
    eligible = [pose for pose in poses if pose['view'] == view and pose.get('actor', LEAD) == actor]
    return next((pose for pose in eligible if pose['id'] == choice), eligible[0] if eligible else None)


def set_selection(project, key, token, actor=LEAD):
    directory = root(project)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'shots.json'
    selections = _read(path)
    selections[f'{key}:{actor}'] = token
    _write(path, selections)


def revise(project, sheet, pose, joints, build):
    directory = root(project)
    stamp = source_stamp(sheet)
    registry = directory / 'approved.json'
    manifest = _read(registry)
    canonical = pose.get('derived_from') or pose['id']
    if manifest.get('source') != stamp or not stamp:
        raise ValueError('تصویر مرجع تغییر کرده؛ دوباره پوز را تأیید کن.')
    original = directory / canonical / 'source.png'
    if not original.is_file():
        raise ValueError('تصویر پوز اصلی پیدا نشد.')
    token = hashlib.sha256(json.dumps([canonical, joints], sort_keys=True).encode()).hexdigest()[:24]
    target = directory / token
    if not (target / 'puppet.json').is_file():
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            staging = Path(temporary) / 'pose'
            staging.mkdir()
            shutil.copy2(original, staging / 'source.png')
            build(str(staging / 'source.png'), str(staging), pose['view'])
            staging.replace(target)
    if source_stamp(sheet) != stamp:
        raise ValueError('شیت حین ساخت تغییر کرد؛ تنظیم مفصل ذخیره نشد.')
    variant = {**pose, 'id': token, 'derived_from': canonical}
    if not any(item['id'] == token for item in manifest.get('poses', [])):
        manifest['poses'].append(variant)
        _write(registry, manifest)
    return variant


def place(project, pose, shot_dir, framing, frame, key):
    import puppet

    source = root(project) / pose['id']
    destination = Path(shot_dir)
    destination.mkdir(parents=True, exist_ok=True)
    previous = _read(destination / 'puppet.json')
    if previous.get('sheet_pose') != pose['id']:
        for asset in source.iterdir():
            if asset.name in ('source.png', 'puppet.json'):
                continue
            if asset.is_dir():
                shutil.copytree(asset, destination / asset.name, dirs_exist_ok=True)
            elif asset.is_file():
                shutil.copy2(asset, destination / asset.name)
    manifest = _read(source / 'puppet.json')
    if manifest['face'].get('on'):
        manifest['face']['kit'] = str(destination / 'facekit')
    manifest.update(sheet_pose=pose['id'], sheet_origin=pose.get('derived_from') or pose['id'],
                    sheet_shot=key, place='direct', src_size=list(frame), how='sheet',
                    dir={**framing, 'view': pose['view']})
    _write(destination / 'puppet.json', manifest)
    return puppet.load(str(destination))
