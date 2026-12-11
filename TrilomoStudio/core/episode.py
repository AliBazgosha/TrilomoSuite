"""MemeVault · Episode builder (v9, package 1) — storyboard + voice  ->  Premiere rough cut.

Input : a storyboard (shots with the exact script line, caption word, sfx searches), the images the Flow robot made
        (or your own images in episodes/<id>/images/shot_01.png …) and ONE voice file (VoxCPM2 output or your own dub).
Output (episodes/<id>_<name>/):
  voice_final.wav      pauses tightened, loudness -14 LUFS (YouTube), true peak -1.5 dB
  roughcut.xml         Final Cut 7 XML  -> Premiere: File > Import. Images cut on the spoken words + slow zoom,
                       voice on A1, library SFX on A2 (-12 dB), caption markers
  captions.srt         the ONE bold word per shot, timed to the moment it is spoken
  words.srt            every word (for word-by-word animated captions)
  preview.mp4          quick 540x960 draft with captions burned in (to check timing before opening Premiere)
  cut/shot_XX.png      optional transparent character layers (local background removal)
  qa.json              per shot: how much of the line was actually heard, missing / different words
  _build_cache.json    v11.6: what was already done (cleaned voice, Whisper words, preview) so a second build skips it
Nothing here touches the library or the storyboard text.
"""
import difflib, hashlib, json, os, re, shutil, struct, subprocess, sys, time, urllib.parse, wave

FPS = 30
W, H = 1080, 1920
SR = 48000

# ---------------------------------------------------------------- text normalisation (script vs what Whisper heard)
_ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
_TENS = '_ _ twenty thirty forty fifty sixty seventy eighty ninety'.split()


def n2w(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ('' if n % 10 == 0 else ' ' + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + ' hundred' + ('' if n % 100 == 0 else ' ' + n2w(n % 100))
    for v, w in ((10 ** 9, 'billion'), (10 ** 6, 'million'), (1000, 'thousand')):
        if n >= v:
            return n2w(n // v) + ' ' + w + ('' if n % v == 0 else ' ' + n2w(n % v))
    return str(n)


_STAGE = re.compile(r"^\s*[\*_\[\(>#\-\u2022]*\s*(?:narrator'?s?\s*)?hand\s*[\*_\]\)]*\s*(?::|\s[-\u2014]\s)", re.I)


def toks(text):
    t = '\n'.join(ln for ln in (text or '').split('\n') if not _STAGE.match(ln)).lower()   # 1.3.5: HAND: lines are silent
    t = re.sub(r'\([^)]*\)', ' ', t)                      # VoxCPM style instructions
    t = re.sub(r'(^|\n)\s*[a-z]{2,10}\s*:', ' ', t)        # "LUMO:" speaker labels
    t = re.sub(r'(?<=\d),(?=\d{3})', '', t)
    t = t.replace('%', ' percent ').replace('&', ' and ')
    t = re.sub(r'(\d+)\.(\d+)', lambda m: m.group(1) + ' point ' + ' '.join(m.group(2)), t)
    t = re.sub(r'\d+', lambda m: ' ' + (n2w(int(m.group())) if len(m.group()) < 10 else m.group()) + ' ', t)
    t = re.sub(r"[‘’']", '', t)
    return [_us(w) for w in re.split(r'[^a-z0-9]+', t) if w]


def _us(w):  # British / American spelling are the same word (litre = liter, colour = color, realise = realize)
    if len(w) > 4:
        if w.endswith('tre'): return w[:-3] + 'ter'
        if w.endswith('tres'): return w[:-4] + 'ters'
        if w.endswith('our'): return w[:-3] + 'or'
        if w.endswith(('ise', 'ised', 'ising')): return w.replace('is', 'iz', 1) if w.count('is') == 1 else w
    return w


def _clean_and(seq):
    return [w for w in seq if w != 'and']


# ---------------------------------------------------------------- audio helpers (numpy only, decode with ffmpeg)
def load_pcm(ffmpeg, path, sr=SR, nowin=0):
    import numpy as np
    r = subprocess.run([ffmpeg, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                       capture_output=True, timeout=900, creationflags=nowin)
    if r.returncode != 0:
        raise RuntimeError('FFMPEG_DECODE: ' + r.stderr.decode('utf-8', 'ignore')[-300:])
    return np.frombuffer(r.stdout, dtype='float32').copy()


def write_wav(path, x, sr=SR):
    import numpy as np
    y = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes())


def tighten(x, sr=SR, max_gap=0.55, keep_gap=0.32, head=0.12, tail=0.45):
    """Shrink silences longer than max_gap to keep_gap (Shorts pace); trim head/tail. Returns (audio, n_shrunk, seconds_saved)."""
    import numpy as np
    if x.size < sr // 2:
        return x, 0, 0.0
    hop = int(sr * 0.01)
    n = x.size // hop
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    speech_db = np.percentile(db, 90)
    thr = max(min(speech_db - 32, -38), -60)
    loud = db > thr
    if not loud.any():
        return x, 0, 0.0
    first, last = int(np.argmax(loud)), int(n - 1 - np.argmax(loud[::-1]))
    keep = []  # (start_sample, end_sample)
    s = max(0, first - int(head * 100)) * hop
    i, shrunk = first, 0
    while i <= last:
        if not loud[i]:
            j = i
            while j <= last and not loud[j]:
                j += 1
            gap = (j - i) / 100
            if gap > max_gap:
                cut_a = i * hop + int(keep_gap / 2 * sr)
                cut_b = j * hop - int(keep_gap / 2 * sr)
                keep.append((s, cut_a)); s = cut_b; shrunk += 1
            i = j
        else:
            i += 1
    keep.append((s, min(x.size, (last + 1) * hop + int(tail * sr))))
    fade = int(sr * 0.006)
    parts = []
    for a, b in keep:
        seg = x[a:b].copy()
        if seg.size > 2 * fade:
            seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
        parts.append(seg)
    y = np.concatenate(parts) if parts else x
    return y, shrunk, round((x.size - y.size) / sr, 2)


def loudnorm(ffmpeg, src, dst, target=-14.0, tp=-1.5, nowin=0):
    """Two-pass EBU R128 loudness normalisation with ffmpeg. Returns measured input LUFS."""
    r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', '-i', src, '-af', f'loudnorm=I={target}:TP={tp}:LRA=11:print_format=json',
                        '-f', 'null', '-'], capture_output=True, timeout=600, creationflags=nowin)
    txt = r.stderr.decode('utf-8', 'ignore')
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', txt, re.S)
    if not m:
        shutil.copyfile(src, dst); return None
    j = json.loads(m.group())
    af = (f"loudnorm=I={target}:TP={tp}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
          f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    r = subprocess.run([ffmpeg, '-hide_banner', '-y', '-i', src, '-af', af, '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', dst],
                       capture_output=True, timeout=600, creationflags=nowin)
    if r.returncode != 0:
        shutil.copyfile(src, dst)
    out_i, _ = measure_lufs(ffmpeg, dst, nowin)
    for _ in range(2):  # peaky voice: linear gain hit the peak ceiling -> gain + brick-wall limiter (standard voice-over chain)
        if out_i is None or abs(out_i - target) <= 0.7:
            break
        tmp = dst + '.lim.wav'
        lim = 10 ** ((tp - 0.6) / 20)
        r = subprocess.run([ffmpeg, '-hide_banner', '-y', '-i', dst, '-af', f'volume={target - out_i + 0.3:.2f}dB,alimiter=limit={lim:.4f}:attack=3:release=60:level=0',
                            '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', tmp], capture_output=True, timeout=600, creationflags=nowin)
        if r.returncode != 0:
            break
        os.replace(tmp, dst); out_i, _ = measure_lufs(ffmpeg, dst, nowin)
    try:
        return float(j['input_i'])
    except Exception:
        return None


def measure_lufs(ffmpeg, path, nowin=0):
    r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, timeout=600, creationflags=nowin)
    t = r.stderr.decode('utf-8', 'ignore')
    i = re.findall(r'I:\s+(-?[\d.]+) LUFS', t); p = re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)
    return (float(i[-1]) if i else None), (float(p[-1]) if p else None)


# ---------------------------------------------------------------- image size without Pillow
def img_size(path):
    try:
        with open(path, 'rb') as f:
            head = f.read(32)
            if head[:8] == b'\x89PNG\r\n\x1a\n':
                return struct.unpack('>II', head[16:24])
            if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
                f.seek(12); chunk = f.read(4); f.seek(20); d = f.read(10)
                if chunk == b'VP8X':
                    return 1 + int.from_bytes(d[4:7], 'little'), 1 + int.from_bytes(d[7:10], 'little')
                if chunk == b'VP8 ':
                    f.seek(26); w, h = struct.unpack('<HH', f.read(4)); return w & 0x3fff, h & 0x3fff
                if chunk == b'VP8L':
                    f.seek(21); b = f.read(4); v = int.from_bytes(b, 'little')
                    return (v & 0x3fff) + 1, ((v >> 14) & 0x3fff) + 1
            if head[:2] == b'\xff\xd8':
                f.seek(2)
                while True:
                    m = f.read(2)
                    if len(m) < 2 or m[0] != 0xFF:
                        break
                    if m[1] in (0xC0, 0xC1, 0xC2):
                        f.read(3); h, w = struct.unpack('>HH', f.read(4)); return w, h
                    ln = struct.unpack('>H', f.read(2))[0]; f.seek(ln - 2, 1)
    except Exception:
        pass
    return 768, 1376


# ---------------------------------------------------------------- whisper words + alignment
def heard_words(model, pcm16k, language='en'):
    segs, _ = model.transcribe(pcm16k, language=language or 'en', word_timestamps=True, beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    out = []
    for s in segs:
        for w in (s.words or []):
            raw = w.word.strip()
            for k, t in enumerate(toks(raw) or []):
                out.append({'w': t, 'raw': raw, 's': round(w.start, 3), 'e': round(w.end, 3)})
    return out


def align(shots, words, dur):
    """Map every shot line onto the heard word stream. Returns per-shot {start,end,score,missing,heard_instead,words}."""
    E, owner = [], []
    for k, sh in enumerate(shots):
        tt = _clean_and(toks(sh.get('line') or ''))
        E += tt; owner += [k] * len(tt)
    Ht = [w['w'] for w in words if w['w'] != 'and']
    Hi = [i for i, w in enumerate(words) if w['w'] != 'and']
    sm = difflib.SequenceMatcher(None, E, Ht, autojunk=False)
    e2h = {}
    res = [{'n': sh.get('n', k + 1), 'line': sh.get('line') or '', 'exp': 0, 'hit': 0, 'missing': [], 'instead': [], 'first_h': None} for k, sh in enumerate(shots)]
    for k in owner:
        res[k]['exp'] += 1
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == 'equal':
            for d in range(a1 - a0):
                e2h[a0 + d] = Hi[b0 + d]; res[owner[a0 + d]]['hit'] += 1
        elif tag in ('replace', 'delete'):
            for d in range(a0, a1):
                res[owner[d]]['missing'].append(E[d])
            if tag == 'replace' and a0 < len(owner):
                res[owner[a0]]['instead'] += [words[Hi[b]]['raw'] for b in range(b0, b1)]
        elif tag == 'insert':
            k = owner[a0] if a0 < len(owner) else (owner[-1] if owner else 0)
            if res:
                res[k]['instead'] += [words[Hi[b]]['raw'] for b in range(b0, b1)]
    # shot start = first matched word of that shot
    for ei, k in enumerate(owner):
        if ei in e2h and res[k]['first_h'] is None:
            res[k]['first_h'] = e2h[ei]
    starts = [words[r['first_h']]['s'] if r['first_h'] is not None else None for r in res]
    if starts:
        starts[0] = 0.0
    # interpolate shots that were not heard at all (by expected word counts)
    known = [i for i, s in enumerate(starts) if s is not None] + [len(starts)]
    bound = starts + [dur]
    for a, b in zip(known, known[1:]):
        if b - a > 1:
            t0, t1 = bound[a], bound[b] if b < len(starts) else dur
            wts = [max(1, res[i]['exp']) for i in range(a, b)]; tot = sum(wts); acc = 0
            for i in range(a + 1, b):
                acc += wts[i - a - 1]; starts[i] = t0 + (t1 - t0) * acc / tot
    # cut slightly before the word, keep order and a 0.4 s minimum
    for i in range(1, len(starts)):
        starts[i] = max(starts[i] - 0.06, starts[i - 1] + 0.4)
    for i, r in enumerate(res):
        r['start'] = round(starts[i], 3)
        r['end'] = round(starts[i + 1] if i + 1 < len(starts) else dur, 3)
        r['score'] = round(r['hit'] / r['exp'], 2) if r['exp'] else 1.0
        r['instead'] = r['instead'][:8]; r['missing'] = r['missing'][:8]
        r.pop('first_h', None)
    return res


def caption_cues(shots, al, words):
    cues = []
    for sh, a in zip(shots, al):
        cw = (sh.get('caption') or '').strip()
        if not cw:
            continue
        ct = toks(cw)
        t = a['start'] + 0.12
        for w in words:
            if a['start'] - 0.1 <= w['s'] < a['end'] and ct and (w['w'] == ct[0] or (len(ct[0]) > 3 and w['w'].startswith(ct[0][:4]))):
                t = w['s']; break
        cues.append({'t': round(t, 3), 'text': cw.upper()})
    cues.sort(key=lambda c: c['t'])
    for i, c in enumerate(cues):
        nxt = cues[i + 1]['t'] if i + 1 < len(cues) else c['t'] + 1.2
        c['e'] = round(max(c['t'] + 0.5, min(c['t'] + 1.1, nxt - 0.02)), 3)
    return cues


def _ts(t):
    t = max(0.0, t); ms = int(round(t * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def srt(cues):
    return '\n'.join(f"{i + 1}\n{_ts(c['t'])} --> {_ts(c['e'])}\n{c['text']}\n" for i, c in enumerate(cues))


# ---------------------------------------------------------------- Premiere (Final Cut Pro 7 XML / xmeml v4)
def _x(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def pathurl(p):
    p = os.path.abspath(p).replace('\\', '/')
    if re.match(r'^[A-Za-z]:/', p):
        return 'file://localhost/' + urllib.parse.quote(p, safe='/:')
    return 'file://localhost' + urllib.parse.quote(p, safe='/')


def _rate():
    return f'<rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate>'


def premiere_xml(name, clips, voice, sfx, markers, total_f, cut_clips=()):
    """clips: [{path,start_f,end_f,w,h,zoom_in}], voice: {path,frames}, sfx: [{path,start_f,end_f,dur_f,name}]"""
    fid = [0]

    def file_el(path, kind, dur_f=None, w=None, h=None, ch=1):
        fid[0] += 1
        med = (f'<video><samplecharacteristics><width>{w}</width><height>{h}</height></samplecharacteristics></video>' if kind == 'v' else
               f'<audio><samplecharacteristics><depth>16</depth><samplerate>{SR}</samplerate></samplecharacteristics><channelcount>{ch}</channelcount></audio>')
        return (f'<file id="file-{fid[0]}"><name>{_x(os.path.basename(path))}</name><pathurl>{_x(pathurl(path))}</pathurl>{_rate()}'
                + (f'<duration>{dur_f}</duration>' if dur_f else '') + f'<media>{med}</media></file>')

    def vclip(i, c, tag):
        fill = max(W / c['w'], H / c['h']) * 100 * 1.02
        s0, s1 = (fill, fill * 1.08) if c['zoom_in'] else (fill * 1.08, fill)
        d = c['end_f'] - c['start_f']
        return (f'<clipitem id="{tag}-{i}"><name>{_x(os.path.basename(c["path"]))}</name><enabled>TRUE</enabled><duration>{d}</duration>{_rate()}'
                f'<start>{c["start_f"]}</start><end>{c["end_f"]}</end><in>0</in><out>{d}</out>'
                + file_el(c['path'], 'v', d, c['w'], c['h']) +
                '<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory>'
                '<effecttype>motion</effecttype><mediatype>video</mediatype>'
                f'<parameter authoringApp="PremierePro"><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax>'
                f'<value>{s0:.2f}</value><keyframe><when>0</when><value>{s0:.2f}</value></keyframe><keyframe><when>{max(1, d - 1)}</when><value>{s1:.2f}</value></keyframe></parameter>'
                '</effect></filter></clipitem>')

    v1 = ''.join(vclip(i, c, 'img') for i, c in enumerate(clips))
    v2 = ''.join(vclip(i, c, 'cut') for i, c in enumerate(cut_clips))
    a1 = (f'<clipitem id="voice-0"><name>{_x(os.path.basename(voice["path"]))}</name><enabled>TRUE</enabled><duration>{voice["frames"]}</duration>{_rate()}'
          f'<start>0</start><end>{voice["frames"]}</end><in>0</in><out>{voice["frames"]}</out>'
          + file_el(voice['path'], 'a', voice['frames']) +
          '<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack></clipitem>')
    a2 = ''
    for i, s in enumerate(sfx):
        d = s['end_f'] - s['start_f']
        a2 += (f'<clipitem id="sfx-{i}"><name>{_x(s["name"])}</name><enabled>TRUE</enabled><duration>{s["dur_f"]}</duration>{_rate()}'
               f'<start>{s["start_f"]}</start><end>{s["end_f"]}</end><in>0</in><out>{d}</out>'
               + file_el(s['path'], 'a', s['dur_f'], ch=2) +
               '<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>'
               '<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>'
               '<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter><parameterid>level</parameterid><name>Level</name>'
               '<valuemin>0</valuemin><valuemax>3.98109</valuemax><value>0.251189</value></parameter></effect></filter></clipitem>')
    mk = ''.join(f'<marker><name>{_x(m["name"])}</name><comment>{_x(m.get("comment", ""))}</comment><in>{m["f"]}</in><out>-1</out></marker>' for m in markers)
    fmt = (f'<format><samplecharacteristics>{_rate()}<width>{W}</width><height>{H}</height><anamorphic>FALSE</anamorphic>'
           '<pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></format>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">'
            f'<sequence id="sequence-1"><name>{_x(name)}</name><duration>{total_f}</duration>{_rate()}'
            '<timecode><rate><timebase>30</timebase><ntsc>FALSE</ntsc></rate><string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>'
            f'<media><video>{fmt}<track>{v1}</track>' + (f'<track>{v2}</track>' if v2 else '') + '</video>'
            f'<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>{SR}</samplerate></samplecharacteristics></format>'
            f'<track>{a1}</track><track>{a2}</track></audio></media>{mk}</sequence></xmeml>\n')


# ---------------------------------------------------------------- preview mp4 (ffmpeg only)
def _font():
    for f in (r'C:\Windows\Fonts\impact.ttf', r'C:\Windows\Fonts\arialbd.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
              '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'):
        if os.path.exists(f):
            return f
    return None


def preview(ffmpeg, folder, clips, voice_path, cues, nowin=0):
    pw, ph = 540, 960
    font = _font()
    fl = os.path.join(folder, '_prev_font.ttf')
    if font:
        shutil.copyfile(font, fl)
    args = [ffmpeg, '-hide_banner', '-y']
    parts = []
    for i, c in enumerate(clips):
        d = (c['end_f'] - c['start_f']) / FPS
        args += ['-loop', '1', '-framerate', str(FPS), '-t', f'{d:.3f}', '-i', c['path']]
        z = f'(1+0.08*t/{d:.3f})' if c['zoom_in'] else f'(1.08-0.08*t/{d:.3f})'
        parts.append(f"[{i}:v]scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},"
                     f"scale=w='trunc({pw}*{z}/2)*2':h='trunc({ph}*{z}/2)*2':eval=frame,crop={pw}:{ph},setsar=1,fps={FPS},format=yuv420p[v{i}]")
    args += ['-i', voice_path]
    g = ';'.join(parts) + ';' + ''.join(f'[v{i}]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=0[vc]'
    last = 'vc'
    if font and cues:
        dt = []
        for c in cues:
            t = c['text'].replace('\\', '').replace("'", '').replace(':', '').replace('%', '')[:24]
            dt.append(f"drawtext=fontfile=_prev_font.ttf:text='{t}':fontsize=64:fontcolor=white:borderw=6:bordercolor=black"
                      f":x=(w-text_w)/2:y=h*0.62:enable='between(t,{c['t']:.2f},{c['e']:.2f})'")
        g += f';[vc]{",".join(dt)}[vt]'; last = 'vt'
    gp = os.path.join(folder, '_prev_graph.txt')
    open(gp, 'w', encoding='utf-8').write(g)
    args += ['-filter_complex_script', '_prev_graph.txt', '-map', f'[{last}]', '-map', f'{len(clips)}:a', '-c:v', 'libx264', '-preset', 'veryfast',
             '-crf', '26', '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', 'preview.mp4']
    r = subprocess.run(args, cwd=folder, capture_output=True, timeout=1800, creationflags=nowin)
    for f in (gp, fl):
        try:
            os.remove(f)
        except OSError:
            pass
    if r.returncode != 0:
        raise RuntimeError('PREVIEW: ' + r.stderr.decode('utf-8', 'ignore')[-400:])
    return os.path.join(folder, 'preview.mp4')


# ---------------------------------------------------------------- cutouts (rembg, installed on first use)
def ensure_rembg(gpu=True, log=print):
    try:
        import rembg  # noqa
        return True
    except ImportError:
        pass
    for spec in (['rembg[gpu]'] if gpu else []) + ['rembg[cpu]']:
        log(f'installing {spec} (one time)…')
        r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', spec], capture_output=True, timeout=1800)
        if r.returncode == 0:
            import importlib
            importlib.invalidate_caches()
            try:
                import rembg  # noqa
                return True
            except ImportError:
                continue
    raise RuntimeError('REMBG_INSTALL_FAILED')


def cutouts(paths, out_dir, model='birefnet-general-lite', log=print):
    from rembg import new_session, remove
    os.makedirs(out_dir, exist_ok=True)
    try:
        sess = new_session(model)
    except Exception as e:
        log(f'cutout model {model} failed ({e}); using isnet-general-use'); sess = new_session('isnet-general-use')
    out = {}
    for label, p in paths.items():
        dst = os.path.join(out_dir, f'shot_{label}.png')
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(p):
            with open(p, 'rb') as f:
                data = remove(f.read(), session=sess)
            with open(dst, 'wb') as f:
                f.write(data)
        out[label] = dst
    return out


# ---------------------------------------------------------------- v11.6: ♻️ resume (nothing done twice)
def fkey(p):
    """fingerprint of a file's CONTENT (a re-copied but identical file keeps its fingerprint)"""
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:16]


def _cache_load(ep_dir):
    try:
        c = json.load(open(os.path.join(ep_dir, '_build_cache.json'), encoding='utf-8'))
        return c if isinstance(c, dict) else {}
    except Exception:
        return {}


def _cache_save(ep_dir, c):
    try:
        p = os.path.join(ep_dir, '_build_cache.json')
        json.dump(c, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(p + '.tmp', p)
    except Exception:
        pass


# ---------------------------------------------------------------- the whole build
def build(ep_dir, sb, voice_src, images, opts, deps, progress=lambda m: None):
    """deps: ffmpeg, nowin, whisper (callable -> model or None), lib_match (callable), gpu(bool)"""
    import numpy as np
    ff, nowin = deps['ffmpeg'], deps.get('nowin', 0)
    shots = [s for s in (sb.get('shots') or []) if (s.get('line') or '').strip()]
    if not shots:
        raise RuntimeError('NO_SHOTS')
    warn = []
    cache = {} if opts.get('fresh') else _cache_load(ep_dir); reused = []
    vf = os.path.join(ep_dir, 'voice_final.wav')
    vkey = fkey(voice_src) + f"|t{int(bool(opts.get('tighten', True)))}l{int(bool(opts.get('loud', True)))}"
    cv = cache.get('voice') or {}
    if cv.get('key') == vkey and os.path.exists(vf) and cv.get('out') == fkey(vf) and cv.get('info'):
        info = dict(cv['info']); reused.append('voice')
        progress('♻️ صدای تمیزشده از دفعه‌ی قبل آماده است')
    else:
        progress('صدا: خواندن و مرتب کردن مکث‌ها…')
        x = load_pcm(ff, voice_src, SR, nowin)
        if x.size < SR:
            raise RuntimeError('VOICE_TOO_SHORT')
        info = {'src_s': round(x.size / SR, 2)}
        if opts.get('tighten', True):
            x, n_sh, saved = tighten(x)
            info.update(pauses_tightened=n_sh, seconds_saved=saved)
        tmp = os.path.join(ep_dir, '_voice_tmp.wav'); write_wav(tmp, x)
        if opts.get('loud', True):
            progress('صدا: بلندی استاندارد یوتیوب (−14 LUFS)…')
            info['lufs_in'] = loudnorm(ff, tmp, vf, nowin=nowin)
        else:
            shutil.copyfile(tmp, vf)
        os.remove(tmp)
        info['lufs_out'], info['peak'] = measure_lufs(ff, vf, nowin)
        cache['voice'] = {'key': vkey, 'out': fkey(vf), 'info': info}; _cache_save(ep_dir, cache)
    with wave.open(vf, 'rb') as w:
        dur = w.getnframes() / w.getframerate()
    info['dur'] = round(dur, 2)

    wkey = fkey(vf) + '|' + str(deps.get('whisper_id') or '')
    cw = cache.get('words') or {}
    if cw.get('key') == wkey and isinstance(cw.get('list'), list) and cw['list']:
        words = cw['list']; reused.append('whisper')
        progress('♻️ زمان کلمه‌ها (Whisper) از دفعه‌ی قبل آماده است')
    else:
        progress('گوش دادن به صدا با Whisper (زمان هر کلمه)…')
        model = deps['whisper']()
        if model is None:
            raise RuntimeError('NO_WHISPER')
        words = heard_words(model, load_pcm(ff, vf, 16000, nowin))
        cache['words'] = {'key': wkey, 'list': words}; _cache_save(ep_dir, cache)
    al = align(shots, words, dur)
    cues = caption_cues(shots, al, words)
    open(os.path.join(ep_dir, 'captions.srt'), 'w', encoding='utf-8').write(srt(cues))
    open(os.path.join(ep_dir, 'words.srt'), 'w', encoding='utf-8').write(
        srt([{'t': w['s'], 'e': max(w['e'], w['s'] + 0.12), 'text': w['raw'].strip(' ,.!?;:').upper()} for w in words]))

    markers = [{'name': c['text'], 'comment': 'caption', 'f': int(round(c['t'] * FPS))} for c in cues]
    for a in al:
        if a['score'] < 0.8:
            markers.append({'name': f"⚠ shot {a['n']}: {int(a['score'] * 100)}%", 'comment': 'missing: ' + ' '.join(a['missing']), 'f': int(round(a['start'] * FPS))})
    timing = {'fps': FPS, 'duration': dur, 'shots': al, 'markers': markers}
    timing_path = os.path.join(ep_dir, 'shot_timing.json')
    if opts.get('timing_only', True):
        timed_sfx = []
        if opts.get('sfx', True) and deps.get('lib_match'):
            end_frame = round(dur * FPS)
            for shot, aligned in zip(shots, al):
                queries = [q for q in (shot.get('sfx') or []) if q][:2]
                if not queries:
                    continue
                start_frame = round(aligned['start'] * FPS)
                hit = next((item for item in deps['lib_match'](queries, (), 4)
                            if item.get('kind') == 'audio' and item.get('license') != 'red' and os.path.isfile(item.get('path') or '')), None)
                if not hit:
                    continue
                length = max(3, int((hit.get('duration') or 2) * FPS))
                stop_frame = min(end_frame, start_frame + length, start_frame + 4 * FPS)
                if stop_frame - start_frame >= 3:
                    timed_sfx.append({'path': hit['path'], 'name': hit.get('name') or os.path.basename(hit['path']),
                                      'start': start_frame / FPS, 'end': stop_frame / FPS, 'dur': length / FPS})
        timing['sfx'] = timed_sfx
        with open(timing_path + '.tmp', 'w', encoding='utf-8') as stream:
            json.dump(timing, stream, ensure_ascii=False)
        os.replace(timing_path + '.tmp', timing_path)
        info['wpm'] = round(len(words) / max(dur, 1) * 60)
        return {'at': time.time(), 'dir': ep_dir, 'files': ['shot_timing.json', 'captions.srt', 'words.srt', 'voice_final.wav'],
                'timing_only': True, 'info': info, 'warn': warn, 'reused': reused, 'cues': len(cues), 'sfx': len(timed_sfx), 'cut': 0,
                'shots': [{**entry, 'img': ''} for entry in al]}
    with open(timing_path + '.tmp', 'w', encoding='utf-8') as stream:
        json.dump(timing, stream, ensure_ascii=False)
    os.replace(timing_path + '.tmp', timing_path)

    # images per shot (own images in images/ win over robot images); placeholders keep the timeline complete
    progress('چیدن عکس‌ها روی خط زمان…')
    own = os.path.join(ep_dir, 'images'); os.makedirs(own, exist_ok=True)
    clips, missing_img, used = [], [], {}
    for k, (sh, a) in enumerate(zip(shots, al)):
        lab = str(sh.get('n', k + 1)).zfill(2)
        names = {f'shot_{lab}', f'shot{lab}', lab, f'shot_{int(lab)}' if lab.isdigit() else lab}
        p = next((os.path.join(own, f) for f in sorted(os.listdir(own)) if not f.startswith('_') and os.path.splitext(f)[0].lower() in names
                  and os.path.splitext(f)[1].lower() in ('.png', '.jpg', '.jpeg', '.webp')), None)
        p = p or images.get(lab)
        if not p or not os.path.exists(p):
            p = _placeholder(ff, ep_dir, lab, sh, nowin); missing_img.append(lab)
        w_, h_ = img_size(p)
        used[lab] = p
        clips.append({'path': p, 'label': lab, 'start_f': int(round(a['start'] * FPS)), 'end_f': int(round(a['end'] * FPS)), 'w': w_, 'h': h_, 'zoom_in': k % 2 == 0})
    for i in range(1, len(clips)):
        clips[i]['start_f'] = clips[i - 1]['end_f'] = max(clips[i]['start_f'], clips[i - 1]['start_f'] + 3)
    total_f = int(round(dur * FPS)); clips[-1]['end_f'] = max(total_f, clips[-1]['start_f'] + 3)
    if missing_img:
        warn.append(f"برای شات‌های {', '.join(missing_img)} عکسی نبود؛ یک کارت جای‌خالی گذاشتم.")

    sfx = []
    if opts.get('sfx', True) and deps.get('lib_match'):
        for sh, c in zip(shots, clips):
            q = [s for s in (sh.get('sfx') or []) if s][:2]
            if not q:
                continue
            for it in deps['lib_match'](q, (), 4):
                if it.get('kind') == 'audio' and it.get('license') != 'red' and it.get('path') and os.path.exists(it['path']):
                    d = max(3, int((it.get('duration') or 2) * FPS))
                    end = min(c['start_f'] + d, c['start_f'] + 4 * FPS, total_f)
                    if end - c['start_f'] >= 3:
                        sfx.append({'id': it.get('id'), 'path': it['path'], 'name': it.get('name') or os.path.basename(it['path']), 'start_f': c['start_f'], 'end_f': end, 'dur_f': d})
                    break

    # 1.5.11: the narrator's sigh SFX over every Lumo 'sigh' beat (an in-house, green-licensed sound)
    sigh_src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'sfx', 'narrator_sigh.wav')
    if opts.get('sfx', True) and os.path.isfile(sigh_src):
        beats = sb.get('beats') or []
        for cam in (sb.get('lumo_cameos') or []):
            if (cam.get('excuse') or '') != 'sigh':
                continue
            bi = cam.get('beat')
            if not isinstance(bi, int) or not (0 <= bi < len(beats)):
                continue
            t0 = float(beats[bi].get('t0') or 0.0)
            st = int(round(t0 * FPS))
            if st < 0 or st >= total_f:
                continue
            sfx.append({'id': 'narrator_sigh', 'path': sigh_src, 'name': 'narrator sigh', 'start_f': st,
                        'end_f': min(st + int(0.9 * FPS), total_f), 'dur_f': int(0.9 * FPS)})

    cut_clips = []
    if opts.get('cutout'):
        progress('✂️ جدا کردن شخصیت از پس‌زمینه (بار اول مدل دانلود می‌شود)…')
        try:
            ensure_rembg(deps.get('gpu', True), progress)
            cuts = cutouts({c['label']: c['path'] for c in clips if c['label'] not in missing_img}, os.path.join(ep_dir, 'cut'),
                           deps.get('cutout_model') or 'birefnet-general-lite', progress)
            cut_clips = [{**c, 'path': cuts[c['label']]} for c in clips if c['label'] in cuts]
        except Exception as e:
            warn.append(f'کات‌اوت نشد: {str(e)[:160]}')

    xml = premiere_xml(sb.get('title_fa') and ('Trilomo ' + time.strftime('%m-%d %H%M')) or 'Trilomo rough cut', clips,
                       {'path': vf, 'frames': total_f}, sfx, sorted(markers, key=lambda m: m['f']), total_f, cut_clips)
    open(os.path.join(ep_dir, 'roughcut.xml'), 'w', encoding='utf-8').write(xml)

    files = ['roughcut.xml', 'captions.srt', 'words.srt', 'voice_final.wav']
    if opts.get('preview', True):
        pv = os.path.join(ep_dir, 'preview.mp4')
        pkey = hashlib.sha1(json.dumps([[fkey(c['path']), c['start_f'], c['end_f'], bool(c.get('zoom_in'))] for c in clips],
                                       ensure_ascii=False).encode() + fkey(vf).encode() + json.dumps(cues, ensure_ascii=False).encode()).hexdigest()[:16]
        if (cache.get('preview') or {}).get('key') == pkey and os.path.exists(pv) and os.path.getsize(pv) > 10000:
            files.append('preview.mp4'); reused.append('preview')
            progress('♻️ پیش‌نمایش MP4 از دفعه‌ی قبل (چیزی عوض نشده)')
        else:
            progress('ساخت پیش‌نمایش MP4…')
            try:
                preview(ff, ep_dir, clips, vf, cues, nowin); files.append('preview.mp4')
                cache['preview'] = {'key': pkey}; _cache_save(ep_dir, cache)
            except Exception as e:
                warn.append('پیش‌نمایش ساخته نشد: ' + str(e)[-200:])
    words_n = len(words)
    info['wpm'] = round(words_n / max(dur, 1) * 60)
    info['cuts_per_min'] = round(len(clips) / max(dur, 1) * 60, 1)
    bad = [a for a in al if a['score'] < 0.8]
    if bad:
        warn.append(f"در {len(bad)} شات، بخشی از متن شنیده نشد یا فرق داشت (جدول پایین). شاید تلفظ یا جاافتادگی باشد.")
    res = {'at': time.time(), 'dir': ep_dir, 'files': files, 'info': info, 'warn': warn, 'reused': reused, 'cues': len(cues), 'sfx': len(sfx), 'sfx_ids': [x['id'] for x in sfx if x.get('id') is not None], 'cut': len(cut_clips),
           'shots': [{'n': a['n'], 'start': a['start'], 'end': a['end'], 'score': a['score'], 'missing': a['missing'], 'instead': a['instead'],
                      'img': os.path.basename(used.get(str(a['n']).zfill(2), '')), 'line': a['line'][:140]} for a in al]}
    json.dump(res, open(os.path.join(ep_dir, 'qa.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return res


def _placeholder(ff, ep_dir, lab, sh, nowin=0):
    p = os.path.join(ep_dir, 'images', f'_missing_{lab}.png')
    if not os.path.exists(p):
        subprocess.run([ff, '-hide_banner', '-y', '-f', 'lavfi', '-i', f'color=c=0x1F7A8C:s={W // 2}x{H // 2}', '-frames:v', '1', p],
                       capture_output=True, timeout=60, creationflags=nowin)
    return p
