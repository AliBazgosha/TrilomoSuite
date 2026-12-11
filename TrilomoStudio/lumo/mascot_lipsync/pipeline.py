"""End-to-end: audio + script + timeline -> lip-sync JSON (for the AE panel),
PNG sequence with alpha, and a preview MP4 with sound."""
import os, json, subprocess, time, math
import numpy as np, cv2
from . import align as AL, visemes as V, timeline as TL, render as R, scripttags as ST
from .png_io import write_png

DEFAULT_OPT = dict(
    fps=30, anim_fps=12, lip_fps=18, hand_fps=18, size=1024, hand_speed=560.0,
    transition=0.25, blink_rate=1.0, exaggeration=1.0, lip_offset=0.0,
    emph_auto=True, emph_min=0.28, intensity=1.0, tremble=1.0, breath=1.0,
    blush=1.0, hand_transition=0.33, png=True, preview=True, preview_bg='green', seed=7)


def _align_isolated(audio, script, log):
    """Run the acoustic model in a child process: PyTorch never gives its RAM back,
    and rendering needs it. Falls back to in-process alignment if the child fails."""
    import sys, tempfile
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp = tempfile.mkdtemp(prefix='mascot_al_')
    sp, op = os.path.join(tmp, 'script.txt'), os.path.join(tmp, 'align.json')
    with open(sp, 'w', encoding='utf-8') as f:
        f.write(script or '')
    code = ('import sys,json;sys.path.insert(0,sys.argv[1]);from mascot_lipsync import align as A;'
            'r=A.align(sys.argv[2],open(sys.argv[3],encoding="utf-8").read(),log=lambda s:print(s,flush=True));'
            'json.dump(r,open(sys.argv[4],"w",encoding="utf-8"))')
    try:
        pr = subprocess.Popen([sys.executable, '-c', code, pkg_root, os.path.abspath(audio), sp, op],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                              errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        tail = []
        for line in pr.stdout:
            line = line.rstrip()
            tail = (tail + [line])[-30:]
            if line and not line.startswith(('Warning', '  warnings')):
                log(line)
        pr.wait()
        if pr.returncode == 0 and os.path.exists(op):
            return json.load(open(op, encoding='utf-8'))
        log('alignment child failed, retrying in-process:\n' + '\n'.join(tail[-8:]))
    except Exception as e:
        log(f'alignment child could not start ({e}), retrying in-process')
    return AL.align(audio, script, log=log)


def _check_opt(k, v, t, assets):
    from . import puppet as P
    if v in (None, '', 'auto', 'off'):
        return
    where = f'{k}={v} at {t:.2f}s'
    if k in ('handl', 'handr') and v not in assets.m['hands']:
        raise ValueError(f'{where}: unknown hand pose. Available: {", ".join(assets.m["hands"])}')
    if k in ('glovel', 'glover') and v not in P.GLOVES:
        raise ValueError(f'{where}: unknown glove. Available: {", ".join(P.GLOVES)}')
    if k in ('rigl', 'rigr'):
        try:
            ok = len([float(x) for x in str(v).split(',')]) == 4
        except ValueError:
            ok = False
        if not ok:
            raise ValueError(f'{where}: rig needs elbow x,y and wrist x,y, e.g. rigL=300,520,230,360 (or rigL=off)')
    if k == 'mouthset' and v not in assets.m['mouths']:
        raise ValueError(f'{where}: mouth set must be one of {", ".join(assets.m["mouths"])}')
    if k == 'mouth' and v != 'closed':
        ms, _, sh = str(v).partition(':')
        if ms not in assets.m['mouths'] or sh not in assets.m['mouths'][ms]:
            raise ValueError(f'{where}: use mouth=closed or set:shape, e.g. mouth=neutral:OO / mouth=happy:C')


def _words_wave(al, audio, dur):
    """spoken words [[t0, t1, text]] + waveform peaks (50 per second, 0..99) for the panel's timeline strip"""
    words, cur = [], None
    for p in (al or {}).get('phonemes', []):
        k = (p.get('wi'), p['word']) if 'wi' in p else p['word']
        if cur is None or k != cur[0] or ('wi' not in p and p['t0'] - words[-1][1] > 0.15):
            words.append([round(p['t0'], 3), round(p['t1'], 3), str(p['word'])]); cur = (k,)
        else:
            words[-1][1] = round(p['t1'], 3)
    wave = []
    try:
        from .align import load_audio, SR
        x = np.abs(load_audio(audio)) if audio else None
        if x is not None and len(x):
            hop = SR // 50; n = int(np.ceil(len(x) / hop))
            x = np.pad(x, (0, n * hop - len(x)))
            pk = x.reshape(n, hop).max(1)
            ref = float(np.percentile(pk, 99)) or 1.0
            wave = [int(v) for v in np.clip(np.round(pk / ref * 99), 0, 99)]
    except Exception:
        wave = []
    return words, wave


def write_ui_state(frames, out_dir, o, assets, al=None, audio=None, extra=None):
    """what the visual panel needs per drawing step: arm geometry (hot spots + rig handles, 1024 px),
    the face / eyes / mouth set / hand on screen.  keys: [t, Le, Lw, Re, Rw, face, eyes, mset, hand]"""
    from . import puppet as P
    keys, last, cache = [], None, {}
    for st in frames:
        h = tuple(st['hand'])
        if h not in cache:
            p = R.pose_of(st) if R.body_kind(st) != 'base' else P.pose('crossed')
            g = []
            for s in ('L', 'R'):
                e, w = P.elbow_wrist(p, s)
                g += [[int(round(e[0])), int(round(e[1]))], [int(round(w[0])), int(round(w[1]))]]
            cache[h] = g
        f0, f1, wf = st['face']
        rec = cache[h] + [f1 if wf >= 0.5 else f0, st.get('eyes') or '', st['mset'], (h[1] if h[2] >= 0.5 else h[0]).split('@')[0]]
        if rec != last:
            keys.append([round(st['t'], 4)] + rec); last = rec
    words, wave = _words_wave(al, audio, frames[-1]['t'] if frames else 0)
    json.dump(dict({'version': 2, 'fps': o['fps'], 'keys': keys, 'words': words, 'wave': wave,
                    'duration': (al or {}).get('duration', 0)}, **(extra or {})),
              open(os.path.join(out_dir, 'ui_state.json'), 'w'), separators=(',', ':'))


def heard_text(al):
    """what the speech model heard, as sentences (a pause > 0.35 s ends a sentence) - the panel's auto
    expressions use it when there is no script"""
    words = {}
    for p in (al or {}).get('phonemes', []):
        wi = p.get('wi')
        if wi is None:
            continue
        w = words.setdefault(wi, [p['t0'], p['t1'], str(p['word'])])
        w[0] = min(w[0], p['t0']); w[1] = max(w[1], p['t1'])
    out, sent, prev = [], [], None
    for wi in sorted(words):
        t0, t1, w = words[wi]
        if sent and prev is not None and t0 - prev > 0.35:
            out.append(sent); sent = []
        sent.append(w.lower()); prev = t1
    if sent:
        out.append(sent)
    lines = []
    for s in out:
        import re
        s = re.sub(r"\bi\b", "I", ' '.join(s))
        lines.append(s[:1].upper() + s[1:] + '.')
    return '\n'.join(lines) + '\n'


def combine_hands(tracks):
    """whole pose + single-hand picks + gloves + rig -> one hand track of (composed) pose names.
    Rig steps while the rig stays on are 'snap' cues (After Effects already interpolated them)."""
    from . import puppet as P
    keys = ('hand',) + TL.SIDE_KEYS
    times = sorted(set(round(t, 4) for k in keys for t, _ in tracks.get(k, [])))
    rig = lambda v: [float(x) for x in str(v).split(',')] if v else None
    out, snap, prev = [], set(), None
    for t in times:
        full = TL.value_at(tracks['hand'], t, 'crossed')
        d = dict(L=TL.value_at(tracks['handl'], t) or full, R=TL.value_at(tracks['handr'], t) or full,
                 gL=TL.value_at(tracks['glovel'], t), gR=TL.value_at(tracks['glover'], t),
                 rL=rig(TL.value_at(tracks['rigl'], t)), rR=rig(TL.value_at(tracks['rigr'], t)))
        name = P.compose_name(**d)
        if out and out[-1][1] == name:
            continue
        if prev and (d['rL'] or d['rR']) and all(d[k] == prev[k] for k in ('L', 'R', 'gL', 'gR')) \
                and bool(d['rL']) == bool(prev['rL']) and bool(d['rR']) == bool(prev['rR']):
            snap.add(t)
        out.append((t, name)); prev = d
    return out, snap


def run(audio, out_dir, script=None, timeline_text=None, markers=None, assets_dir=None,
        opt=None, log=print, progress=None, overrides=None):
    o = dict(DEFAULT_OPT, **(opt or {}))
    t_start = time.time()
    from . import RES as _RES
    assets = R.Assets(assets_dir or os.path.join(_RES, 'assets'))
    os.makedirs(out_dir, exist_ok=True)

    # 0a. 1.9: speaker labels (LUMO: / NARRATOR:) -> removed before the speech model, kept per word
    from . import speakers as SP
    script, spk_words = SP.split_labels(script)
    # 0. expression codes inside the script ([face=x hand=y]) -> removed before the speech model
    script_tags = []
    if script and ST.has_tags(script):
        script, script_tags, tag_warn = ST.split(script)
        for w in tag_warn:
            log(w)
    # 1. alignment (cached in the data folder: Update after a panel pick skips the speech model) --
    import hashlib
    h = hashlib.md5()
    with open(audio, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    h.update(' '.join((script or '').split()).encode('utf-8'))    # spacing ignored: editing codes keeps the cache
    akey, acp = h.hexdigest(), os.path.join(out_dir, 'align_cache.json')
    al = None
    if os.path.exists(acp):
        try:
            c = json.load(open(acp, encoding='utf-8'))
            if c.get('key') == akey:
                al = c['al']; log('speech alignment: unchanged audio + script -> cached result')
        except Exception:
            al = None
    if al is None:
        al = _align_isolated(audio, script, log)
        json.dump({'key': akey, 'al': al}, open(acp, 'w', encoding='utf-8'))
    dur = al['duration']
    log(f'{len(al["phonemes"])} phonemes aligned')
    log('heard: "' + ' '.join(str(al.get('transcript') or '').split())[:160] + '"')
    try:
        open(os.path.join(out_dir, 'heard.txt'), 'w', encoding='utf-8').write(heard_text(al))
    except Exception:
        pass

    # 1b. 1.9: who speaks when -> Lumo's mouth moves only on his own lines -----------------
    chunks, lumo, lumo_name = [], None, None
    if o.get('voices'):
        chunks = SP.locate(audio, o['voices'], log=log, cache_path=os.path.join(out_dir, 'speakers.json'))
        lumo_name = SP.lumo_speaker([c['spk'] for c in chunks] + [n for n, _ in SP.list_chunks(o['voices'])], o.get('lumo_spk'))
        if chunks and lumo_name:
            lumo = SP.ranges_from_chunks(chunks, lumo_name)
        elif chunks:
            log('speakers: no Lumo folder found (a sub-folder named like "lumo") - his mouth follows the whole voice-over')
    if lumo is None and spk_words:
        lumo_name = (o.get('lumo_spk') or 'lumo').lower()
        lumo = SP.ranges_from_words(al['phonemes'], spk_words, lumo_name)
        log(f'speakers: script labels -> Lumo speaks in {len(lumo)} parts')
    if lumo is not None:
        log(f'Lumo speaks {sum(b - a for a, b in lumo):.1f}s of {dur:.1f}s; the rest he listens (mouth closed)')

    # 2. timeline -------------------------------------------------------
    cues = ST.to_cues(script_tags, al, assets, log=log) if script_tags else []
    if timeline_text:
        cues += TL.parse_text(timeline_text)
    if markers:
        cues += TL.parse_markers(markers)
    PRES_KINDS = ('slide', 'rise', 'pop', 'fade', 'cut', 'peek', 'jump', 'depth', 'roll', 'drop', 'poof')
    # 1.9: presence = when Lumo is on screen (show markers / timeline lines, else around his lines when presence=auto)
    pres = []
    for c in cues:
        if c.get('show'):
            d = (c['end'] - c['t']) if c.get('end') else 3.0
            kin = lambda k: k if k in PRES_KINDS else 'slide'
            pres.append([round(c['t'], 3), round(max(0.3, d), 3), kin(c.get('in') or 'slide'), kin(c.get('out') or 'slide'),
                         str(c.get('wave', '1')) != '0'])
    cues = [c for c in cues if not c.get('show')]
    if not pres and (o.get('presence') or 'always') == 'auto' and lumo:
        pres = [p + [True] for p in SP.auto_presence(lumo, dur)]
    pres.sort()
    if pres:
        log(f'Lumo appears {len(pres)} times ({sum(p[1] for p in pres):.1f}s on screen)')
    for c in cues:                       # validate names early with a clear message
        if 'face' in c and c['face'] not in assets.m['faces'] and c['face'] not in assets.m.get('specials', {}):
            raise ValueError(f'line {c.get("line","?")}: unknown face "{c["face"]}". Available: {", ".join(list(assets.m["faces"]) + list(assets.m.get("specials", {})))}')
        if 'hand' in c and c['hand'] not in assets.m['hands']:
            raise ValueError(f'line {c.get("line","?")}: unknown hand "{c["hand"]}". Available: {", ".join(assets.m["hands"])}')
    for c in cues:
        if c.get('eyes') and c['eyes'] != 'off' and c['eyes'] not in assets.m['faces']:
            raise ValueError(f'line {c.get("line","?")}: unknown eyes "{c["eyes"]}" (a face name, or eyes=off)')
    # default mood: "Default Face" / "Default Hand" dropdowns on the MASCOT layer
    dfl = (overrides or {}).get('defaults') or {}
    d_face = dfl.get('face') if dfl.get('face') in assets.m['faces'] else 'normal'
    d_hand = dfl.get('hand') if dfl.get('hand') in assets.m['hands'] else 'crossed'
    if d_face != 'normal' or d_hand != 'crossed':
        log(f'default face={d_face} hand={d_hand}')
    for c in cues:                       # 1.5: view=34 | view=mirror
        if 'view' in c:
            vn = TL.view_name(c['view'])
            if vn is None:
                raise ValueError(f'line {c.get("line","?")}: unknown view "{c["view"]}" (use view=34, view=mirror, view=front or view=back)')
            c['view'] = vn
    # 1.7: an animated special without an end plays IN + 1.2 s HOLD + OUT, then the face before it comes back
    _sps = {k for k, v in assets.m.get('specials', {}).items() if v.get('animated')}
    _fc = sorted([c for c in cues if 'face' in c], key=lambda c: c['t'])
    for i, c in enumerate(_fc):
        _af = float(o.get('anim_fps', 12) or 12)
        if c['face'] in _sps and c.get('end') is not None:     # a stretched marker: end on a drawing too (no 1-frame flash)
            c['end'] = round(math.ceil(max(c['end'], c['t'] + 2 * R.SPECIAL_IN + 1 / _af) * _af - 1e-6) / _af, 3)
        if c['face'] in _sps and c.get('end') is None:
            e = round(math.ceil((c['t'] + 2 * R.SPECIAL_IN + R.SPECIAL_HOLD) * _af - 1e-6) / _af, 3)   # on a drawing
            nxt = next((d['t'] for d in _fc[i + 1:] if d['t'] > c['t'] + 1e-6), None)
            if (nxt is None or nxt > e + 1e-6) and e < dur:
                cues.append({'t': e, 'face': '__prev__', 'line': c.get('line')})      # only the face goes back
    # 1.9: his signature - a little wave before every exit (unless a hand is already picked there, or wave=0)
    _hc = sorted([c for c in cues if 'hand' in c], key=lambda c: c['t'])
    for p0, pd, _pi, _po, pw in pres:
        e = p0 + pd
        if not pw or not o.get('auto_wave', True) or pd < 1.0:
            continue
        if any(e - 1.3 <= c['t'] <= e for c in _hc):
            continue
        tw = round(max(p0 + 0.3, e - 1.05), 3)
        before = [c['hand'] for c in _hc if c['t'] <= tw]
        cues.append({'t': tw, 'hand': 'wave', 'auto': 'wave'})
        cues.append({'t': round(e + 0.02, 3), 'hand': before[-1] if before else d_hand, 'auto': 'wave'})
    tracks, forced = TL.build_tracks(cues, dur, {'face': d_face, 'hand': d_hand, 'eyes': 'off', 'view': '34'})
    vov = [(round(float(t), 3), TL.view_name(v)) for t, v in (overrides or {}).get('view', []) or []]
    if vov:
        tracks['view'] = TL.apply_overrides(tracks['view'], vov)
    # After Effects dropdown keyframes (Face / Hand override, Eyes lock on the mascot layer) win over the timeline
    for k in ('face', 'hand', 'eyes'):
        ov = [(round(float(t), 3), v) for t, v in (overrides or {}).get(k, [])]
        known = assets.m['hands'] if k == 'hand' else assets.m['faces']
        for t, v in ov:
            if v and v not in ('auto', 'off') and v not in known \
                    and not (k == 'face' and v in assets.m.get('specials', {})):
                raise ValueError(f'override {k}="{v}" at {t:.2f}s is not a known {k}')
        tracks[k] = TL.apply_overrides(tracks[k], ov)
    # single hands / gloves / manual rig / mouth set / held mouth (visual panel)
    for k in TL.SIDE_KEYS + ('mouth', 'mouthset'):
        ov = []
        for t, v in (overrides or {}).get(k, []):
            if isinstance(v, (list, tuple)):
                v = ','.join(str(int(round(float(x)))) for x in v)
            ov.append((round(float(t), 4), v))
        for t, v in tracks[k] + ov:
            _check_opt(k, v, t, assets)
        tracks[k] = TL.merge_optional(tracks[k], ov) if k != 'mouthset' else TL.apply_overrides(tracks[k], ov)
    # expression extras from the panel: strength, gaze, per-change transition speed, vowel stretch
    _ov = overrides or {}
    def _num(v, lo, hi):
        try:
            return min(hi, max(lo, float(v)))
        except (TypeError, ValueError):
            return None
    if _ov.get('intensity'):
        ov = []
        for t, v in _ov['intensity']:
            x = _num(v, 0.6, 1.0)
            ov.append((round(float(t), 3), None if x is None else str(round(x, 3))))
        tracks['intensity'] = TL.apply_overrides(tracks['intensity'], ov)
    if _ov.get('look'):
        ov = []
        for t, v in _ov['look']:
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                lx, ly = _num(v[0], -1, 1), _num(v[1], -1, 1)
                ov.append((round(float(t), 3), '%.3f,%.3f' % (lx or 0.0, ly or 0.0)))
            else:
                ov.append((round(float(t), 3), None))
        tracks['look'] = TL.apply_overrides(tracks['look'], ov)
    if _ov.get('trans'):
        # one value per face pick; None = the normal transition (it must not inherit the previous pick's speed)
        ov = []
        for t, v in _ov['trans']:
            x = _num(v, 0.0, 3.0)
            ov.append((round(float(t), 3), str(round(x if x else o['transition'], 3))))
        tracks['trans'] = TL.apply_overrides(tracks['trans'], ov)
    for t, v in _ov.get('emph', []) or []:
        if str(v).lower() in ('oo', 'ee', 'big'):
            forced.append((round(float(t), 3), str(v).lower()))
    tracks['hand_pose'] = tracks['hand']
    tracks['hand'], tracks['_hsnap'] = combine_hands(tracks)
    nh = len(set(v for _, v in tracks['hand']))
    if any(tracks[k] for k in TL.SIDE_KEYS):
        log(f'hands: {len(tracks["hand"])} changes, {nh} hand states ({len(tracks["_hsnap"])} rig steps)')

    # 3. visemes --------------------------------------------------------
    _ph = al['phonemes']
    if lumo is not None:            # narrator lines: no mouth movement
        _ph = [p for p in _ph if SP.inside((p['t0'] + p['t1']) / 2, lumo, 0.04)]
    vk = V.to_visemes(_ph, dict(o, forced=forced))
    mouth = V.quantize(vk, o['lip_fps'], offset=o['lip_offset'])
    # special full drawings have no mouth
    log(f'{len(mouth)} mouth keys, {len(cues)} timeline cues')

    # 4. states ---------------------------------------------------------
    frames = R.solve(tracks, mouth, dur, o, assets)
    if pres:                        # hidden frames repeat the nearest visible state: no drawings for them (fast)
        vis = [i for i, st in enumerate(frames) if any(p[0] - 0.15 <= st['t'] <= p[0] + p[1] + 0.15 for p in pres)]
        if vis:
            import bisect
            hidden = 0
            for i, st in enumerate(frames):
                k = bisect.bisect_left(vis, i)
                if k < len(vis) and vis[k] == i:
                    continue
                near = ([vis[k]] if k < len(vis) else []) + ([vis[k - 1]] if k > 0 else [])
                j = min(near, key=lambda v: abs(v - i))
                frames[i] = dict(frames[j], t=st['t'])
                hidden += 1
            log(f'{hidden} hidden frames reuse visible drawings')
    o['pres_list'] = [p[:4] for p in pres]

    data = {
        'version': 1, 'audio': os.path.abspath(audio), 'duration': round(dur, 3),
        'fps': o['fps'], 'anim_fps': o['anim_fps'], 'lip_fps': o['lip_fps'], 'options': o,
        'transcript': al['transcript'],
        'phonemes': al['phonemes'],
        'mouth_keys': [{'t': round(t, 3), 'shape': s} for t, s in mouth],
        'tracks': {k: [{'t': t, 'v': v} for t, v in tr] for k, tr in tracks.items() if not k.startswith('_')},
        'emphasis_forced': forced,
        'speakers': chunks, 'lumo_speaker': lumo_name, 'lumo': lumo, 'presence': pres,
        'assets': {'faces': list(assets.m['faces']), 'hands': list(assets.m['hands'])},
    }

    # 4b. After Effects passes (unique drawings + frame map) ---------------
    if o.get('ae2'):
        from . import ae_pack as AP2
        # specials written in the timeline .txt (markers are read live by After Effects)
        fxl = []
        for c in (TL.parse_text(timeline_text) if timeline_text else []):
            if c.get('fx') in ('camfix', 'wipe'):
                d = (c['end'] - c['t']) if c.get('end') else (1.5 if c['fx'] == 'camfix' else 0.8)
                fxl.append([round(c['t'], 3), round(d, 3), c['fx'], c.get('dir', 'right')])
            elif c.get('fx'):
                raise ValueError(f'fx="{c["fx"]}" (line {c.get("line")}): use fx=camfix or fx=wipe')
        o['fx_list'] = fxl
        m, qcr = AP2.export(frames, out_dir, assets.dir, o, log=log, progress=progress)
        data['qc'] = {'checked': qcr['checked'], 'failed': qcr['failed']}
        json.dump(qcr, open(os.path.join(out_dir, 'qc_report.json'), 'w'), indent=1, default=str)
        data['ae2'] = {'map': 'mascot_map.json', 'nc': m['nc'], 'ng': m['ng']}
        write_ui_state(frames, out_dir, o, assets, al=al, audio=audio,
                       extra={'spk': [[c['s0'], c['s1'], c['spk'], c['file']] for c in chunks], 'lumoSpk': lumo_name,
                              'lumo': lumo, 'pres': [p[:4] for p in pres], 'presMode': o.get('presence') or 'always'})

    # 5. pixels ---------------------------------------------------------
    seq_dir = os.path.join(out_dir, 'png')
    if o['png']:
        os.makedirs(seq_dir, exist_ok=True)
    vw = None
    if o['preview']:
        prev_path = os.path.join(out_dir, '_preview_noaudio.mp4')
        import imageio_ffmpeg
        S = min(o['size'], 720)
        vw = imageio_ffmpeg.write_frames(prev_path, (S, S), fps=o['fps'], quality=7, macro_block_size=8)
        vw.send(None)
        bgc = {'green': (0.2, 0.75, 0.3), 'grey': (0.5, 0.5, 0.5), 'white': (1, 1, 1)}.get(o['preview_bg'], (0.2, 0.75, 0.3))
    last_key, last = None, None
    uniq = 0
    qc_reps = []
    for i, st in enumerate(frames):
        if not o['png'] and vw is None:
            break
        k = R.state_key(st)
        if k != last_key:
            img, a = R.render_state(assets, st, o)
            if o.get('qc', True) and R.body_kind(st) != 'base' and not assets.m.get('specials', {}).get(st['face'][1]):
                from . import qc as Q
                back, front = R.arm_layers(st)
                rep = Q.check_frame(R._last_under[0], img, back, front, under_a=R._last_under[1], out_a=a,
                                    info=R.LAST_ARM_INFO)
                rep['i'] = i; rep['t'] = round(st['t'], 3); rep['hand'] = st['hand']; qc_reps.append(rep)
                if not rep['ok']:
                    log(f'QC WARNING frame {i} ({st["t"]:.2f}s): {rep["fail"]}')
            last = R.transform(img, a, st, o, o['size'])
            last_key = k; uniq += 1
        if o['png']:
            p = os.path.join(seq_dir, f'mascot_{i:05d}.png')
            bgra = np.dstack([last[..., :3], last[..., 3:]])
            write_png(p, (np.clip(bgra, 0, 1) * 255 + 0.5).astype(np.uint8))
        if vw is not None:
            fr = last if o['size'] == S else cv2.resize(last, (S, S), interpolation=cv2.INTER_AREA)
            al_ = fr[..., 3:]
            rgb = fr[..., :3] * al_ + np.array(bgc[::-1], np.float32) * (1 - al_)
            vw.send(np.ascontiguousarray((np.clip(rgb[..., ::-1], 0, 1) * 255).astype(np.uint8)))
        if progress and i % 10 == 0:
            progress(i / len(frames))
    if vw is not None:
        vw.close()
        final = os.path.join(out_dir, 'preview.mp4')
        subprocess.run([AL.ffmpeg_exe(), '-v', 'error', '-y', '-i', prev_path, '-i', audio, '-map', '0:v', '-map', '1:a',
                        '-c:v', 'copy', '-c:a', 'aac', '-shortest', final], check=True)
        os.remove(prev_path)
    if qc_reps:
        from . import qc as Q
        seqf = Q.check_sequence(qc_reps)
        bad = [r for r in qc_reps if not r['ok']]
        json.dump({'checked': len(qc_reps), 'failed': len(bad), 'seq_fail': seqf,
                   'fails': [{'i': r['i'], 't': r['t'], 'why': r['fail']} for r in bad]},
                  open(os.path.join(out_dir, 'qc_report.json'), 'w'), indent=1, default=str)
        log(f'QC: {len(qc_reps)} unique frames checked, {len(bad)} failed, sequence issues: {len(seqf)}')
        data['qc'] = {'checked': len(qc_reps), 'failed': len(bad), 'seq_fail': len(seqf)}
    if o.get('ae'):
        from . import ae_parts as AP
        from . import CACHE as _CACHE
        pdir = os.path.join(_CACHE, 'ae_parts')
        man = os.path.join(assets.dir, 'manifest.json')
        pj = os.path.join(pdir, 'parts.json')
        if not os.path.exists(pj) or os.path.getmtime(pj) < max(os.path.getmtime(man), os.path.getmtime(os.path.join(assets.dir, 'puppet', 'poses.json'))) or 'bodies' not in json.load(open(pj)):
            log('exporting AE parts (first run only)...')
            AP.export(assets.dir, pdir, log=log)
        parts = json.load(open(pj))
        log('rendering puppet arms for AE...')
        arms_meta, arms_idx = AP.export_arms(frames, os.path.join(out_dir, 'ae_arms'), log=log)
        data['ae'] = dict(AP.ae_keys({'frames': frames}, parts, arms_idx), parts_dir=os.path.abspath(pdir), parts=parts,
                          arms=arms_meta)
    data['frames'] = [{'t': s['t'], 'hand': s['hand'], 'face': s['face'], 'mouth': s['mouth'],
                       'mset': s['mset'], 'blink': s['blink'], 'look': s['look']} for s in frames]
    with open(os.path.join(out_dir, 'mascot_lipsync.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    log(f'done: {len(frames)} frames ({uniq} unique) in {time.time() - t_start:.1f}s -> {out_dir}')
    if progress:
        progress(1.0)
    return data
