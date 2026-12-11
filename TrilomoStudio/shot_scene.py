import json
import os
import base64
import io
import shutil
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


MATERIALS = {
    'skin': (.55, .17), 'cloth': (.85, .04), 'wool': (.92, .03),
    'fur': (.81, .07), 'hair': (.42, .24), 'leather': (.46, .21),
    'metal': (.25, .56), 'default': (.7, .08),
}


def location(project, key):
    return os.path.join(project, '04_storyboard', 'layers', key, 'scene.json')


def reference(image):
    copy = image.convert('RGBA')
    copy.thumbnail((730, 730))
    flat = Image.new('RGBA', copy.size, (128, 128, 128, 255))
    flat.alpha_composite(copy)
    stream = io.BytesIO()
    flat.convert('RGB').save(stream, 'PNG', optimize=True)
    return base64.b64encode(stream.getvalue()).decode('ascii')


def polygon_mask(size, points):
    if not isinstance(points, list) or not 3 <= len(points) <= 150:
        raise ValueError('SCENE_INVALID_MASK')
    if any(not isinstance(point, list) or len(point) != 2 or
           any(not isinstance(value, (int, float)) or not 0 <= value <= 1 for value in point) for point in points):
        raise ValueError('SCENE_INVALID_MASK')
    mask = Image.new('L', size)
    ImageDraw.Draw(mask).polygon([(round(x * (size[0] - 1)), round(y * (size[1] - 1))) for x, y in points], fill=255)
    area = mask.histogram()[-1] / (size[0] * size[1])
    if not .0005 < area < .95:
        raise ValueError('SCENE_INVALID_MASK_AREA')
    return mask


def checked_keys(raw, limits):
    if not isinstance(raw, list):
        return []
    points = []
    for item in raw[:30]:
        if not isinstance(item, dict) or not isinstance(item.get('t'), (int, float)) or not 0 <= item['t'] <= 120:
            continue
        point = {'t': item['t']}
        for name, (lo, hi) in limits.items():
            value = item.get(name)
            if isinstance(value, (int, float)) and lo <= value <= hi:
                point[name] = value
        points.append(point)
    return points


def _surface_maps(cutout, materials):
    alpha = cutout.getchannel('A')
    coverage = np.asarray(alpha, dtype=np.float32) / 255
    radius = max(1, min(cutout.size) * .025)
    bevel = np.asarray(alpha.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255
    luminance = np.asarray(cutout.convert('L').filter(ImageFilter.GaussianBlur(radius * .6)), dtype=np.float32) / 255
    height = coverage * (.25 + .60 * bevel + .10 * luminance)
    dy, dx = np.gradient(height)
    normal = np.stack((-dx * radius * 2, -dy * radius * 2, np.ones_like(height)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    roughness = np.full(height.shape, MATERIALS['default'][0], dtype=np.float32)
    for material, mask in materials.items():
        cover = np.asarray(mask, dtype=np.float32) / 255
        roughness += cover * (MATERIALS[material][0] - roughness)
    ao = .90 + .10 * bevel - .06 * (1 - luminance) * coverage
    return {name: Image.fromarray((np.clip(values, 0, 1) * 255 + .5).astype(np.uint8))
            for name, values in {'normal': normal * .5 + .5, 'height': height, 'roughness': roughness, 'ao': ao}.items()}


def _prepare_pose(root, folder, subject, regions, label, make_maps):
    subject = subject.convert('RGBA')
    alpha = subject.getchannel('A')
    if alpha.getextrema()[0] == 255:
        raise ValueError('SCENE_ALPHA_REQUIRED')
    tight = alpha.getbbox()
    if not tight:
        raise ValueError('SCENE_EMPTY_CUTOUT')
    bounds = (tight[0] - 1, tight[1] - 1, tight[2] + 1, tight[3] + 1)
    cropped = subject.crop(bounds)
    filename = f'{label}.png'
    cropped.save(folder / filename)
    pose = {'image': str((folder / filename).relative_to(root).as_posix()), 'materials': {},
            'size_ratio': cropped.height / subject.height}
    material_masks = {}
    for region in regions[:24]:
        if not isinstance(region, dict) or region.get('name') not in MATERIALS:
            continue
        material = region['name']
        mask = np.asarray(polygon_mask(subject.size, region.get('polygon')).crop(bounds))
        mask = np.minimum(mask, np.asarray(cropped.getchannel('A')))
        if material in material_masks:
            mask = np.maximum(mask, material_masks[material])
        material_masks[material] = mask
    for material, mask in material_masks.items():
        output = folder / f'{label}-material-{material}.png'
        Image.fromarray(mask).save(output)
        pose['materials'][material] = output.relative_to(root).as_posix()
    if make_maps:
        maps = _surface_maps(cropped, material_masks)
        for name, image in maps.items():
            supplied = root / 'maps' / f'{label}-{name}.png'
            if supplied.is_file():
                with Image.open(supplied) as aligned:
                    if aligned.size != cropped.size:
                        raise ValueError('SCENE_MAP_ALIGNMENT: ' + supplied.name)
                    image = aligned.convert(image.mode)
            output = folder / f'{label}-{name}.png'
            image.save(output)
            pose[name] = output.relative_to(root).as_posix()
    return pose, bounds


PLANE_DEPTH = {'midground': .38, 'foreground': .79}


def multiplane(plate, layers):
    from layers import cv2, inpaint

    masks = {role: np.zeros((plate.height, plate.width), dtype=bool) for role in PLANE_DEPTH}
    for layer in layers[:12]:
        role = layer.get('role') if isinstance(layer, dict) else None
        if role in masks:
            masks[role] |= np.asarray(polygon_mask(plate.size, layer.get('polygon'))) > 0
    foreground = masks['foreground']
    middle = masks['midground'] & ~foreground
    if not foreground.any() or not middle.any() or not (~(foreground | middle)).any():
        raise ValueError('برای عمق صحنه دو مرز قابل‌تشخیص لازم است: پیش‌زمینه و میان‌زمینه.')
    original = np.asarray(plate)
    radius = max(2, min(32, round(min(plate.size) * .035)))
    reach = np.asarray(Image.fromarray(middle.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(radius * 2 + 1))) > 0
    overlap = foreground & (reach | masks['midground'])
    middle_pixels = original.copy()
    if overlap.any():
        if cv2 is not None:
            _, labels = cv2.distanceTransformWithLabels((~middle).astype(np.uint8), cv2.DIST_L2, 5,
                                                        labelType=cv2.DIST_LABEL_PIXEL)
            colors = np.zeros((int(labels.max()) + 1, 3), dtype=np.uint8)
            colors[labels[middle]] = original[middle]
            middle_pixels[overlap] = colors[labels[overlap]]
        else:
            middle_pixels[overlap] = np.median(original[middle], axis=0).astype(np.uint8)
    hidden = (foreground | middle).astype(np.uint8) * 255
    if np.count_nonzero(hidden) >= .95 * hidden.size:
        raise ValueError('برای بازسازی پس‌زمینه به بخش قابل مشاهدهٔ بیشتری از تصویر نیاز است.')
    reconstruction = plate.copy()
    reconstruction.thumbnail((640, 640), Image.Resampling.LANCZOS)
    reduced = Image.fromarray(hidden).resize(reconstruction.size, Image.Resampling.BOX)
    reduced = reduced.filter(ImageFilter.MaxFilter(5))
    repaired = inpaint(np.asarray(reconstruction), np.asarray(reduced) > 0, 5)
    background = np.asarray(Image.fromarray(repaired).resize(plate.size, Image.Resampling.BICUBIC))
    background = Image.fromarray(np.where(hidden[..., None] > 0, background, original))
    result = {'background': background}
    for role, rgb, coverage in (('midground', middle_pixels, middle | overlap), ('foreground', original, foreground)):
        rgba = Image.fromarray(rgb).convert('RGBA')
        rgba.putalpha(Image.fromarray(coverage.astype(np.uint8) * 255))
        result[role] = rgba
    return result


def prepare(path, plate, subject=None, masks=None, keys=None, rig_actor=False, brief=None,
            variants=(), make_maps=False, cast=(), depth_planes=False):
    from layers import clean_plate

    masks = masks or {}
    root = Path(path).parent
    build = 'assets-' + str(time.time_ns())
    folder = root / build
    folder.mkdir(parents=True)
    background = plate.convert('RGB')
    base = background
    manifest = {'version': 1, 'plate': build + '/plate.png', 'layers': [], 'actors': []}
    layers = masks.get('layers') or []
    if depth_planes:
        planes = multiplane(background, layers)
        manifest.update(plate=build + '/background.png', multiplane=True)
        planes['background'].save(folder / 'background.png')
        for role, depth in PLANE_DEPTH.items():
            planes[role].save(folder / (role + '.png'))
            manifest['layers'].append({'role': role, 'image': f'{build}/{role}.png', 'depth': depth})
        layers = []
    if brief is not None:
        manifest['brief'] = brief
    light = checked_keys(masks.get('light'), {'x': (-1, 2), 'y': (-1, 2), 'z': (.05, 2), 'r': (0, 1), 'g': (0, 1),
                                           'b': (0, 1), 'power': (0, 3), 'ambient': (0, 1)})
    if light:
        manifest['light'] = light
    camera = checked_keys(masks.get('camera'), {'x': (0, 1), 'y': (0, 1), 'zoom': (1, 2.5)})
    if camera:
        manifest['camera'] = camera
    shade = []
    for zone in (masks.get('shade') or [])[:12]:
        rect = zone.get('rect') if isinstance(zone, dict) else None
        if isinstance(rect, list) and len(rect) == 4 and all(isinstance(v, (float, int)) and 0 <= v <= 1 for v in rect):
            if rect[0] < rect[2] and rect[1] < rect[3]:
                shade.append({'rect': rect, **next(iter(checked_keys([{**zone, 't': 0}], {
                    'strength': (0, 1), 'feather': (.001, .5), 'behind': (0, 1)})), {})})
    if shade:
        manifest['shade'] = shade
    union = np.zeros((base.height, base.width), dtype=np.uint8)
    for index, layer in enumerate(layers[:6]):
        mask = polygon_mask(base.size, layer.get('polygon'))
        union = np.maximum(union, np.asarray(mask, dtype=np.uint8))
        rgba = base.convert('RGBA')
        rgba.putalpha(mask)
        name = 'layer-%d.png' % index
        rgba.save(folder / name)
        manifest['layers'].append({'image': build + '/' + name, 'depth': max(0, min(1, float(layer.get('depth', .7))))})
    if layers:
        original = np.asarray(base)
        repaired = np.asarray(clean_plate(original, union, grow=0.005))
        base = Image.fromarray(np.where(union[..., None] > 0, repaired[..., :3], original))
    if not depth_planes:
        base.save(folder / 'plate.png')
    if subject is not None:
        primary, bounds = _prepare_pose(root, folder, subject, masks.get('materials') or [], 'cutout', make_maps)
        base_pose = {'t': 0, 'x': (bounds[0] + bounds[2]) / (subject.width * 2), 'y': bounds[3] / subject.height,
                     'scale': primary['size_ratio'], 'depth': .5}
        motion = checked_keys(masks.get('blocking'), {'x': (-1, 2), 'y': (-1, 2), 'scale': (.01, 2), 'depth': (0, 1), 'angle': (-180, 180)})
        actor = {**primary, 'keys': keys or [
            {**base_pose, **next((point for point in motion if point['t'] == 0), {})},
            *({**base_pose, **point} for point in motion if point['t'] > 0)], 'shadow': True,
                 'rig_actor': bool(rig_actor)}
        if variants:
            actor['poses'] = [{**primary, 't': 0}]
            for index, (time_at, image, regions) in enumerate(variants, 1):
                pose, _ = _prepare_pose(root, folder, image, regions, f'pose-{index}', make_maps)
                actor['poses'].append({**pose, 't': time_at})
        if make_maps:
            manifest['surface_maps'] = '2d_estimate_with_aligned_overrides'
        manifest['actors'].append(actor)
    for actor_id, image, blocking, regions in cast:
        primary, bounds = _prepare_pose(root, folder, image, regions, 'actor-' + actor_id, make_maps)
        base_pose = {'t': 0, 'x': (bounds[0] + bounds[2]) / (image.width * 2), 'y': bounds[3] / image.height,
                     'scale': primary['size_ratio'], 'depth': .5, 'angle': 0}
        motion = checked_keys(blocking, {'x': (-1, 2), 'y': (-1, 2), 'scale': (.01, 2), 'depth': (0, 1), 'angle': (-180, 180)})
        if not motion or motion[0]['t'] > 0:
            motion.insert(0, {'t': 0})
        for index, point in enumerate(motion):
            motion[index] = {**(motion[index - 1] if index else base_pose), **point}
        manifest['actors'].append({**primary, 'id': actor_id, 'keys': motion, 'shadow': True, 'rig_actor': True})
    if cast and make_maps:
        manifest['surface_maps'] = '2d_estimate_with_aligned_overrides'
    temporary = root / (build + '.json')
    temporary.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    Scene(temporary, 32, 32)
    if os.path.isfile(path):
        shutil.copyfile(path, root / (build + '-previous.json'))
    os.replace(temporary, path)
    return manifest


def sample(keys, t, defaults):
    points = sorted(((float(point['t']), {**defaults, **point}) for point in keys), key=lambda point: point[0])
    if not points:
        return defaults
    if t <= points[0][0]:
        return points[0][1]
    for (start, left), (end, right) in zip(points, points[1:]):
        if t <= end:
            ratio = (t - start) / (end - start) if end > start else 1
            return {key: left[key] + (right[key] - left[key]) * ratio for key in defaults}
    return points[-1][1]


class Scene:
    def __init__(self, path, width, height):
        self.width, self.height = width, height
        self.root = Path(path).resolve().parent
        self.sources = {}
        self.images = {}
        with open(path, encoding='utf-8') as stream:
            self.data = json.load(stream)
        if self.data.get('version') != 1 or not self.data.get('plate'):
            raise ValueError('SCENE_MANIFEST: version 1 and plate required')
        self.load(self.data['plate'], 'RGB')
        for layer in self.data.get('layers', []):
            self.alpha(layer['image'])
        if self.data.get('multiplane'):
            expected = list(PLANE_DEPTH.items())
            if [(layer.get('role'), layer.get('depth')) for layer in self.data.get('layers', [])] != expected:
                raise ValueError('SCENE_MULTIPLANE_REQUIRED')
            if any(self.load(layer['image'], 'RGBA').size != self.load(self.data['plate'], 'RGB').size
                   for layer in self.data['layers']):
                raise ValueError('SCENE_MULTIPLANE_ALIGNMENT')
        for actor in self.data.get('actors', []):
            poses = actor.get('poses') or [actor]
            for pose in poses:
                image = self.alpha(pose['image'])
                for name in ('normal', 'roughness', 'height', 'ao'):
                    if pose.get(name):
                        self.map(pose[name], 'RGB' if name == 'normal' else 'L', image.size)
                for mask in pose.get('materials', {}).values():
                    self.map(mask, 'L', image.size)

    def load(self, name, mode):
        key = (name, mode)
        if key not in self.images:
            path = (self.root / name).resolve()
            if not path.is_relative_to(self.root) or not path.is_file():
                raise ValueError('SCENE_ASSET_MISSING: ' + str(name))
            with Image.open(path) as image:
                self.images[key] = image.convert(mode)
            self.sources[name] = path.stat().st_mtime_ns
        return self.images[key]

    def alpha(self, name):
        image = self.load(name, 'RGBA')
        low, high = image.getchannel('A').getextrema()
        if low == 255 or not high:
            raise ValueError('SCENE_ALPHA_REQUIRED: ' + name)
        return image

    def map(self, name, mode, size):
        image = self.load(name, mode)
        if image.size != size:
            raise ValueError('SCENE_MAP_ALIGNMENT: ' + name)
        return np.asarray(image, dtype=np.float32) / 255

    def light(self, pose, image, light, x, y, depth=.5, resample=False):
        def map_pixels(name, mode):
            if not resample:
                return self.map(name, mode, image.size)
            return np.asarray(self.load(name, mode).resize(image.size, Image.BILINEAR), dtype=np.float32) / 255

        rgba = np.array(image)
        diffuse = np.asarray(rgba[..., :3], dtype=np.float32) / 255
        if pose.get('normal'):
            normal = map_pixels(pose['normal'], 'RGB') * 2 - 1
        elif pose.get('height'):
            height = map_pixels(pose['height'], 'L')
            dy, dx = np.gradient(height)
            normal = np.stack((-dx * 7, -dy * 7, np.ones_like(height)), axis=-1)
        else:
            normal = np.array([0, 0, 1], dtype=np.float32)
        normal = normal / np.maximum(.001, np.linalg.norm(normal, axis=-1, keepdims=True))
        direction = np.array([light['x'] - x, y - light['y'], light['z'] - (depth - .5) * .65], dtype=np.float32)
        distance = max(.001, np.linalg.norm(direction))
        direction /= distance
        facing = np.clip(normal @ direction, 0, 1)
        halfway = direction + np.array([0, 0, 1], dtype=np.float32)
        halfway /= max(.001, np.linalg.norm(halfway))
        rough, gloss = MATERIALS.get(pose.get('material'), MATERIALS['default'])
        for kind, mask in pose.get('materials', {}).items():
            cover = map_pixels(mask, 'L')
            r, g = MATERIALS.get(kind, MATERIALS['default'])
            rough, gloss = rough * (1 - cover) + r * cover, gloss * (1 - cover) + g * cover
        if pose.get('roughness'):
            rough = map_pixels(pose['roughness'], 'L')
        shine = np.clip(normal @ halfway, 0, 1) ** (3 + 48 * (1 - rough)) * gloss
        color = np.array([light['r'], light['g'], light['b']], dtype=np.float32)
        ambient = light['ambient']
        if pose.get('ao'):
            ambient = ambient * map_pixels(pose['ao'], 'L')
        shade = 1.0
        for zone in self.data.get('shade', []):
            if depth > zone.get('behind', 1):
                continue
            left, top, right, bottom = zone['rect']
            feather = max(.001, float(zone.get('feather', .05)))
            amount = min(1, max(0, min(x - left, right - x, y - top, bottom - y) / feather))
            shade *= 1 - amount * min(1, max(0, float(zone.get('strength', .7))))
        direct = light['power'] * shade * min(1.45, 1.25 / (.55 + distance * distance))
        rgb = diffuse ** 2.2 * (np.asarray(ambient)[..., None] + (facing * direct)[..., None] * color)
        rgb += (shine * direct)[..., None] * color
        rgba[..., :3] = (np.clip(rgb, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
        return Image.fromarray(rgba)

    def frame(self, t, enabled=True, actor_frame=None, actor_time=None):
        size = self.width, self.height
        canvas = Image.new('RGBA', size, (0, 0, 0, 255))
        camera = sample(self.data.get('camera', []), t, {'x': .5, 'y': .5, 'zoom': 1.0})
        light = sample(self.data.get('light', []), t, {'x': .25, 'y': .25, 'z': .65,
                       'r': 1.0, 'g': .94, 'b': .86, 'power': .8, 'ambient': .35})
        pan = max(abs(camera['x'] - .5), abs(camera['y'] - .5))
        zoom = max(1 + min(.5, 2 * pan), camera['zoom'])
        pan_limit = (1 - 1 / zoom) * .5
        camera = {**camera, **{axis: .5 + max(-pan_limit, min(pan_limit, camera[axis] - .5)) for axis in ('x', 'y')}}
        plate_size = (max(1, round(size[0] * zoom)), max(1, round(size[1] * zoom)))
        plate = self.load(self.data['plate'], 'RGB').resize(plate_size, Image.LANCZOS)
        offset = (round(size[0] * .5 - camera['x'] * plate_size[0]), round(size[1] * .5 - camera['y'] * plate_size[1]))
        canvas.paste(plate, offset)
        queue = []
        for layer in self.data.get('layers', []):
            queue.append((float(layer['depth']), False, layer, None))
        for actor in self.data.get('actors', []):
            move = sample(actor.get('keys', []), t, {'x': .5, 'y': .9, 'scale': .6, 'depth': .5, 'angle': 0})
            queue.append((move['depth'], True, actor, move))
        for depth, is_actor, item, move in sorted(queue, key=lambda entry: entry[:2]):
            parallax = (depth - .5) * .55
            local_zoom = zoom + (zoom - 1) * parallax
            shift_x, shift_y = (camera['x'] - .5) * (1 + parallax), (camera['y'] - .5) * (1 + parallax)
            if not is_actor:
                layer_size = tuple(max(1, round(axis * local_zoom)) for axis in size)
                layer_offset = (round(size[0] * .5 - (.5 + shift_x) * layer_size[0]), round(size[1] * .5 - (.5 + shift_y) * layer_size[1]))
                canvas.alpha_composite(self.load(item['image'], 'RGBA').resize(layer_size, Image.LANCZOS), layer_offset)
                continue
            poses = item.get('poses') or [item]
            ordered = sorted(poses, key=lambda pose: pose.get('t', 0))
            pose = next((pose for pose in reversed(ordered) if pose.get('t', 0) <= t), ordered[0])
            image = self.load(pose['image'], 'RGBA')
            resample = False
            if actor_frame and item.get('rig_actor') and pose.get('t', 0) == 0:
                elapsed = t if actor_time is None else actor_time
                live_image = actor_frame(elapsed, item['id']) if item.get('id') else actor_frame(elapsed)
                bbox = live_image.getchannel('A').getbbox() if live_image is not None else None
                if bbox:
                    image = live_image.crop(bbox)
                    resample = True
            if enabled:
                image = self.light(pose, image, light, move['x'], move['y'], depth, resample)
            ratio = pose.get('size_ratio', 1) / item.get('size_ratio', 1)
            height = max(1, round(size[1] * local_zoom * move['scale'] * ratio))
            image = image.resize((max(1, round(height * image.width / image.height)), height), Image.LANCZOS)
            if move['angle']:
                image = image.rotate(move['angle'], Image.BICUBIC, expand=True)
            px = round((.5 + (move['x'] - .5 - shift_x) * local_zoom) * size[0])
            py = round((.5 + (move['y'] - .5 - shift_y) * local_zoom) * size[1])
            if enabled and item.get('shadow', True):
                shadow_w = max(1, round(image.width * .95))
                shadow_h = max(1, round(image.height * .14))
                shadow = image.getchannel('A').transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize((shadow_w, shadow_h), Image.BILINEAR)
                opacity = min(.52, .16 + light['power'] * .18) * (.72 + .28 * depth)
                shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, size[0] * (.011 - .004 * depth)))).point(lambda value: int(value * opacity))
                cast = Image.new('RGBA', shadow.size, (25, 23, 30, 0))
                cast.putalpha(shadow)
                dx = round((move['x'] - light['x']) * shadow_w * .65)
                canvas.alpha_composite(cast, (px - shadow_w // 2 + dx, py - shadow_h // 2))
            canvas.alpha_composite(image, (px - image.width // 2, py - image.height))
        return canvas


def render(path, out, width, height, fps, frames, quality, enabled=True, cancelled=None, actor_frame=None, offset=0, speed=1):
    from rig import Writer

    scene = Scene(path, width, height)
    temporary = out + '.scene.mp4'
    writer = Writer(temporary, width, height, fps, quality)
    try:
        for index in range(frames):
            if cancelled and cancelled():
                raise RuntimeError('CANCEL')
            elapsed = index / fps
            writer.put(np.asarray(scene.frame(offset + elapsed * speed, quality == 'final' or enabled, actor_frame, elapsed))[..., :3])
        writer.close()
        os.replace(temporary, out)
    except BaseException:
        try:
            writer.close()
        except Exception:
            pass
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return out
