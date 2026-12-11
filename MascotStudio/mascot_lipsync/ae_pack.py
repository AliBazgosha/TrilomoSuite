"""After Effects export: relight passes for every UNIQUE drawing + a frame map.

out_dir/
  passes/C_original|C_albedo|C_line/      one file per unique drawing (mouth, face, eyes, arms)
  passes/G_ao|G_normal|G_normal_smooth|G_gloss/   one file per unique geometry (arms + face, no mouth)
  mascot_map.json   per comp frame: c[] / g[] = drawing index, tilt / jitter, fx windows
  states.json       registry key -> index (makes "Update" render only what changed)
"""
import os, json, time, multiprocessing as mp
import numpy as np
from . import render as R
from . import passes as PS

_W = {}


def _init(assets_dir):
    _W['assets'] = R.Assets(assets_dir)
    _W['dir'] = assets_dir


def _job(job):
    kind, idx, st, out_dir = job
    A = _W['assets']
    st = dict(st, hand=tuple(st['hand']), face=tuple(st['face']), look=tuple(st['look']))
    special = bool(A.m.get('specials', {}).get(st['face'][1]))
    # photo geometry needs the photo frame too (its maps come from the photo texture)
    img, a = R.render_state(A, st, {'geom': True} if (kind == 'g' and R.STYLE != 'photo') else {})
    cls = R.LAST_CLASSIC          # photo style: the same frame drawn Classic (shapes for the geometry / lines)
    rep = None
    plain = R.view_key(st) == ('34', 1.0)          # QC of the arms works in the 3/4 drawing space
    if kind == 'c' and not special and R.body_kind(st) != 'base' and plain:
        from . import qc as Q
        back, front = R.arm_layers(st, 'classic' if cls else None)
        r = Q.check_frame(R._last_under[0], cls[0] if cls else img, back, front, under_a=R._last_under[1], out_a=a,
                          info=R.LAST_ARM_INFO)
        rep = {'ok': bool(r['ok']), 'fail': r.get('fail'), 'wrists': r.get('wrists', []), 'idx': idx}
    if cls:
        P = PS.build(cls[0], cls[1], st, _W['dir'], special=special, color_only=(kind == 'c'))
        if kind == 'c':
            P = PS.photo_swap(P, img, cls[0], a)
        else:          # 1.5: depth / displacement / roughness / AO built from the photo texture
            P = PS.photo_geom(P, img, cls[0], a, st, _W['dir'])
    else:
        sp = 'photo' if (special and R.STYLE == 'photo' and kind == 'g') else special
        P = PS.build(img, a, st, _W['dir'], special=sp, color_only=(kind == 'c'))
        if kind == 'g' and sp == 'photo':
            P['ao'] = 1 - (1 - P['ao']) * 0.35
            # 1.5.1: glossy photo specials too - the shell only; the vest / sleeves stay matte fabric
            import cv2
            hsv = cv2.cvtColor((np.clip(img, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
            hh = hsv[..., 0].astype(np.float32) * 2
            fab = ((hh > 50) & (hh < 150) & (hsv[..., 1] > 35)).astype(np.uint8)
            fab = cv2.GaussianBlur(cv2.morphologyEx(fab, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(np.float32), (0, 0), 1.5)
            sh = (hh <= 50) | (hh >= 330)
            # the meme's dark areas are a dramatic SHADOW: no highlight there; a mild sheen on the lit shell only
            lm = img[..., 0] * 0.114 + img[..., 1] * 0.587 + img[..., 2] * 0.299
            lit_ = np.clip((cv2.GaussianBlur(lm.astype(np.float32), (0, 0), 3) - 0.25) / 0.25, 0, 1)
            g0 = np.minimum(P['gloss'], 0.25) * lit_
            g2 = np.where(sh, np.maximum(g0, 0.3 * lit_), g0)
            P['gloss'] = (g2 * (1 - fab) + np.minimum(P['gloss'], 0.05) * fab).astype(np.float32)
            P = PS.rim_edge_only(P, a)
        if kind == 'c' and special and R.STYLE == 'photo':
            P = PS.photo_swap(P, img, img, a)        # photo special: its own photo colours, no separate line layer
            P['line'] = P['line'] * 0
    (PS.save_color if kind == 'c' else PS.save_geom)(P, out_dir, idx)
    if kind == 'c':
        save_thumb(img, a, os.path.join(os.path.dirname(out_dir), 'thumbs'), idx)
    return kind, idx, rep


THUMB = 240
THUMB_BG = np.array([0.16, 0.16, 0.16], np.float32)     # After Effects panel grey


def save_thumb(img, a, tdir, idx):
    """small picture of a drawing for the visual panel (img BGR 0..1, a 0..1)"""
    import cv2
    os.makedirs(tdir, exist_ok=True)
    o = img * a[..., None] + THUMB_BG * (1 - a[..., None])
    o = cv2.resize(o, (THUMB, THUMB), interpolation=cv2.INTER_AREA)
    PS._imwrite(os.path.join(tdir, f'c_{idx + 1:05d}.png'), (np.clip(o, 0, 1) * 255 + 0.5).astype(np.uint8))


def _thumbs_from_passes(out_dir, nc):
    """older data folders: make the missing thumbnails from the C_original pass"""
    import cv2
    tdir = os.path.join(out_dir, 'thumbs')
    for idx in range(nc):
        if os.path.exists(os.path.join(tdir, f'c_{idx + 1:05d}.png')):
            continue
        src = os.path.join(out_dir, 'passes', 'C_original', f'C_original_{idx + 1:05d}.png')
        im = cv2.imread(src, cv2.IMREAD_UNCHANGED)
        if im is None or im.ndim != 3 or im.shape[2] != 4:
            continue
        im = im.astype(np.float32) / (65535.0 if im.dtype == np.uint16 else 255.0)
        save_thumb(im[..., :3], im[..., 3], tdir, idx)


STYLE_ITEMS = ['passes', 'states.json', 'thumbs']


def _switch_style(out_dir, style, log=print):
    """each art style keeps its own finished drawings: switching parks the current set in _style_<old>/ and
    brings back _style_<new>/ (if it was rendered before) -> switching back costs nothing."""
    import shutil
    reg_p = os.path.join(out_dir, 'states.json')
    if not os.path.exists(reg_p):
        cur = None
    else:
        try:
            cur = json.load(open(reg_p)).get('style', 'classic')
        except Exception:
            cur = 'classic'
    if cur == style:
        return
    if cur:
        park = os.path.join(out_dir, '_style_' + cur)
        shutil.rmtree(park, ignore_errors=True)
        os.makedirs(park, exist_ok=True)
        for it in STYLE_ITEMS:
            if os.path.exists(os.path.join(out_dir, it)):
                shutil.move(os.path.join(out_dir, it), os.path.join(park, it))
    back = os.path.join(out_dir, '_style_' + style)
    if os.path.isdir(back):
        for it in STYLE_ITEMS:
            src = os.path.join(back, it)
            if os.path.exists(src):
                if os.path.exists(os.path.join(out_dir, it)):
                    shutil.rmtree(os.path.join(out_dir, it), ignore_errors=True)
                shutil.move(src, os.path.join(out_dir, it))
        shutil.rmtree(back, ignore_errors=True)
    log(f'art style: {cur or "-"} -> {style}')


def export(frames, out_dir, assets_dir, opt, log=print, progress=None):
    t0 = time.time()
    pdir = os.path.join(out_dir, 'passes')
    for n in PS.COLOR_PASSES + PS.GEOM_PASSES:
        os.makedirs(os.path.join(pdir, n), exist_ok=True)
    reg_p = os.path.join(out_dir, 'states.json')
    style = (opt.get('style') or 'photo').lower()
    os.environ['MASCOT_STYLE'] = style            # helper processes inherit it (render.Assets reads it)
    _switch_style(out_dir, style, log)
    if not os.path.exists(reg_p):                 # fresh start / "Re-render all": never reuse old files
        import shutil
        shutil.rmtree(pdir, ignore_errors=True)
        for n in PS.COLOR_PASSES + PS.GEOM_PASSES:
            os.makedirs(os.path.join(pdir, n), exist_ok=True)
    reg = json.load(open(reg_p)) if os.path.exists(reg_p) else {'c': {}, 'g': {}, 'version': 2}
    reg['style'] = style

    def have(kind, idx):
        names = PS.COLOR_PASSES if kind == 'c' else PS.GEOM_PASSES
        return all(os.path.exists(os.path.join(pdir, n, f'{n}_{idx + 1:05d}.png')) for n in names)

    A = R.Assets(assets_dir)
    cmap, gmap, jobs, seen = [], [], [], set()
    for st in frames:
        ns = R.norm_state(st, A)
        gs = R.geom_state(ns)
        for kind, s, out in (('c', ns, cmap), ('g', gs, gmap)):
            k = R.key_of(s)
            if k not in reg[kind]:
                reg[kind][k] = len(reg[kind])
            idx = reg[kind][k]
            out.append(idx)
            if (kind, idx) not in seen:
                seen.add((kind, idx))
                if not have(kind, idx):
                    jobs.append((kind, idx, s, pdir))
    # an index must exist for every number below it (AE sequences have no gaps): fill holes
    for kind in ('c', 'g'):
        for idx in range(len(reg[kind])):
            if (kind, idx) not in seen and not have(kind, idx):
                jobs.append((kind, idx, None, pdir))
    jobs = [j for j in jobs if j[2] is not None] + _placeholders([j for j in jobs if j[2] is None], pdir)
    # same face / hands one after another: the drawing caches of each worker hit far more often
    jobs.sort(key=lambda j: (str((j[2] or {}).get('face')), str((j[2] or {}).get('hand')), j[0], j[1]))
    nc, ng = len(reg['c']), len(reg['g'])
    log(f'{len(frames)} frames -> {nc} drawings, {ng} geometries; to render now: {len(jobs)}')

    # the registry first: if the run is stopped, the next Update keeps every finished drawing
    _write_json(reg_p, reg)
    reps = []
    workers = int(opt.get('workers') or 0) or max(1, min(6, (os.cpu_count() or 2) // 2))
    if jobs:
        state = {'done': 0}
        finished = set()

        def took(res):
            kind, idx, rep = res
            finished.add((kind, idx))
            state['done'] += 1
            if rep:
                reps.append(rep)
            if progress:
                progress(state['done'] / len(jobs))
            if state['done'] % 25 == 0:
                log(f'  {state["done"]}/{len(jobs)} drawings ({time.time() - t0:.0f}s)')
        cancel_p = opt.get('cancel_file')

        def stop_asked():
            return bool(cancel_p) and os.path.exists(cancel_p)
        if workers > 1 and len(jobs) > 8:
            from concurrent.futures import ProcessPoolExecutor, as_completed
            from concurrent.futures.process import BrokenProcessPool
            ex = ProcessPoolExecutor(min(workers, len(jobs)), mp_context=mp.get_context('spawn'),
                                     initializer=_init, initargs=(assets_dir,))
            try:
                for f in as_completed([ex.submit(_job, j) for j in jobs]):
                    took(f.result())
                    if stop_asked():
                        raise RuntimeError('Stopped (you pressed Stop).')
                ex.shutdown(wait=True)
            except BrokenProcessPool:
                ex.shutdown(wait=False, cancel_futures=True)
                # a helper process died (usually: not enough free memory) -> finish the rest here, one by one
                log('  a helper process stopped (low memory?) - finishing the remaining drawings one by one')
            except BaseException:
                ex.shutdown(wait=False, cancel_futures=True)     # Stop / error: do not render the queued drawings
                raise
        rest = [j for j in jobs if (j[0], j[1]) not in finished]
        if rest:
            _init(assets_dir)
            for j in rest:
                if stop_asked():
                    raise RuntimeError('Stopped (you pressed Stop).')
                took(_job(j))
    _thumbs_from_passes(out_dir, len(reg['c']))

    fps = float(opt['fps'])
    m = {'version': 2, 'fps': fps, 'n': len(frames), 'nc': nc, 'ng': ng, 'c': cmap, 'g': gmap,
         'duration': round(len(frames) / fps, 4), 'style': style}
    tilt = [round(float(s.get('tilt', 0) or 0), 2) for s in frames]
    if any(tilt):
        m['tilt'] = tilt
    if opt.get('fx_list'):
        m['fx'] = opt['fx_list']
    if opt.get('pres_list'):                      # 1.9: when Lumo is on screen (used when the voice layer has no show markers)
        m['pres'] = opt['pres_list']
    jit = [[float(s['jitter'][0]), float(s['jitter'][1])] for s in frames]
    if any(j[0] or j[1] for j in jit):
        m['jit'] = jit
    json.dump(m, open(os.path.join(out_dir, 'mascot_map.json'), 'w'), separators=(',', ':'))
    bad = [r for r in reps if not r['ok']]
    log(f'passes ready: {len(jobs)} rendered in {time.time() - t0:.0f}s, QC {len(reps)} checked, {len(bad)} failed')
    for r in bad[:10]:
        log(f'  QC WARNING drawing {r["idx"]}: {r["fail"]}')
    return m, {'checked': len(reps), 'failed': len(bad), 'fails': bad[:50]}


def _write_json(path, obj):
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _placeholders(holes, pdir):
    """unused registry slots (from earlier runs whose files were deleted): write empty frames"""
    import cv2
    for kind, idx, _, _ in holes:
        names = PS.COLOR_PASSES if kind == 'c' else PS.GEOM_PASSES
        for n in names:
            p = os.path.join(pdir, n, f'{n}_{idx + 1:05d}.png')
            if not os.path.exists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                tmp = p[:-4] + f'.tmp{os.getpid()}.png'       # atomic: After Effects never sees half a file
                cv2.imwrite(tmp, np.zeros((1024, 1024, 4), np.uint16 if n == 'G_normal' else np.uint8))
                os.replace(tmp, p)
    return []
