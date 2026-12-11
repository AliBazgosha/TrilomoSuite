"""MemeVault v10: VoiceStudio bridge (github.com/debpalash/VoiceStudio).

VoiceStudio runs VoxCPM2 for you and exposes a local OpenAI-compatible API on http://127.0.0.1:3900 while the app is open.
MemeVault sends every VoxCPM2 chunk (speaker + style instruction + text) to it with YOUR voice profiles
(narrator = your clone, Lumo = your second profile), listens to each take with a small Whisper (CPU, so it never fights
VoiceStudio for the 8 GB of VRAM), re-renders a chunk that came out wrong, and assembles  voice_src.wav  for the rough cut.

Config keys (Settings, all optional): vs_url, vs_engine (voxcpm2), vs_voice_narrator, vs_voice_lumo,
vs_style ('field' = send the style as the 'instructions' field, 'inline' = put "(style)" in front of the text), vs_qa_model (base.en),
vs_retries (2), vs_min_score (0.86)
"""
import os, re, json, time, wave, difflib, subprocess, urllib.request, urllib.error

DEF_URL = 'http://127.0.0.1:3900'


def base(cfg):
    u = (cfg.get('vs_url') or DEF_URL).strip().rstrip('/')
    return u[:-3] if u.endswith('/v1') else u


def _req(cfg, path, data=None, timeout=10, raw=False):
    hdr = {'Authorization': 'Bearer ' + (cfg.get('vs_key') or 'local'), 'User-Agent': 'Trilomo/0.10'}
    body = None
    if data is not None:
        body = json.dumps(data).encode(); hdr['Content-Type'] = 'application/json'
    req = urllib.request.Request(base(cfg) + path, data=body, headers=hdr, method='POST' if data is not None else 'GET')
    # VoiceStudio is local: never send this through a proxy
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(req, timeout=timeout) as r:
        b = r.read()
        return b if raw else json.loads(b.decode('utf-8', 'replace') or 'null')


def status(cfg):
    out = {'url': base(cfg), 'online': False, 'voices': [], 'engines': [], 'device': '', 'version': '', 'error': ''}
    try:
        h = _req(cfg, '/health', timeout=2.5)
        out.update(online=True, device=(h or {}).get('device', ''), version=(h or {}).get('version', ''))
    except Exception as e:
        out['error'] = str(e)[:160]
        return out
    try:
        v = _req(cfg, '/v1/audio/voices', timeout=6)
        lst = v.get('voices') if isinstance(v, dict) else v
        if isinstance(v, dict) and lst is None:
            lst = v.get('data') or []
        out['voices'] = [{'id': x.get('voice_id') or x.get('id'), 'name': x.get('name') or x.get('voice_id') or x.get('id')}
                         for x in (lst or []) if isinstance(x, dict) and (x.get('voice_id') or x.get('id'))]
    except Exception as e:
        out['error'] = 'voices: ' + str(e)[:120]
    try:
        m = _req(cfg, '/v1/models', timeout=6)
        out['engines'] = [x.get('id') for x in (m.get('data') if isinstance(m, dict) else m or []) if isinstance(x, dict)]
    except Exception:
        pass
    return out


def voice_for(cfg, speaker):
    n = (cfg.get('vs_voice_narrator') or '').strip()
    if speaker == 'lumo':
        return (cfg.get('vs_voice_lumo') or '').strip() or n
    return n


def style_of(c):
    return re.sub(r'^\s*\(|\)\s*$', '', (c.get('instruction') or '').strip())


def speak(cfg, c, seed=None, timeout=600):
    """One take of one chunk -> wav bytes."""
    spk = c.get('speaker') or 'narrator'
    voice = voice_for(cfg, spk)
    if not voice:
        raise RuntimeError('NO_VOICE_PROFILE')
    st = style_of(c)
    text = (c.get('text') or '').strip()
    body = {'model': (cfg.get('vs_engine') or 'voxcpm2').strip(), 'voice': voice, 'response_format': 'wav', 'speed': 1.0}
    if (cfg.get('vs_style') or 'field') == 'inline' and st:
        body['input'] = f'({st}){text}'
    else:
        body['input'] = text
        if st:
            body['instructions'] = st
    if seed is not None:
        body['seed'] = int(seed)
    try:
        return _req(cfg, '/v1/audio/speech', body, timeout=timeout, raw=True)
    except urllib.error.HTTPError as e:
        msg = e.read().decode('utf-8', 'replace')[:300]
        if e.code == 409:
            raise RuntimeError(f'AMBIGUOUS_VOICE: {voice} ({msg})')
        if e.code in (400, 404) and 'voice' in msg.lower():
            raise RuntimeError(f'VOICE_NOT_FOUND: {voice}')
        raise RuntimeError(f'VoiceStudio HTTP {e.code}: {msg}')


# ---------------------------------------------------------------- QA helpers (same rules as the VoxCPM2 render script)
def hard_cut(c):
    tx = (c.get('text') or '').rstrip()
    return tx.endswith(('-', '\u2014', '\u2013')) or 'cut' in (c.get('note') or '').lower()


def trim(x, sr, hard):
    import numpy as np
    x = np.asarray(x, dtype=np.float32)
    if x.size < sr // 4:
        return x
    hop = int(sr * 0.01); n = x.size // hop
    db = 20 * np.log10(np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12))
    loud = db > max(min(np.percentile(db, 90) - 32, -38), -60)
    if not loud.any():
        return x
    s = max(0, int(np.argmax(loud)) - 4) * hop
    e = min(x.size, (n - int(np.argmax(loud[::-1]))) * hop + (int(sr * 0.01) if hard else int(sr * 0.08)))
    return x[s:e]


_QA = {'m': None, 'err': ''}


def qa_model(cfg):
    if _QA['m'] or _QA['err']:
        return _QA['m']
    try:
        from faster_whisper import WhisperModel
        _QA['m'] = WhisperModel(cfg.get('vs_qa_model') or 'base.en', device='cpu', compute_type='int8')
    except Exception as e:
        _QA['err'] = str(e)[:200]
    return _QA['m']


def listen(model, x16, c, toks, min_score):
    segs, _ = model.transcribe(x16, language='en', word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in (s.words or []):
            for t in toks(w.word):
                words.append((t, w.start, w.end))
    exp = toks(c.get('text'))
    if hard_cut(c) and len(exp) > 1:
        exp = exp[:-1]
    got = [w[0] for w in words]
    sm = difflib.SequenceMatcher(None, exp, got, autojunk=False)
    score = sum(b.size for b in sm.get_matching_blocks()) / max(1, len(exp))
    issue = ''
    if score < min_score:
        miss = [exp[i] for tag, i0, i1, j0, j1 in sm.get_opcodes() if tag in ('replace', 'delete') for i in range(i0, i1)]
        issue = 'missing/wrong: ' + ' '.join(miss[:8])
    gap = max([q[1] - p[2] for p, q in zip(words, words[1:])] or [0])
    if gap > 1.2 and not issue:
        issue = f'dead pause {gap:.1f}s'; score -= 0.05
    extra = len(got) - len(exp)
    if extra > max(3, len(exp) * 0.3) and not issue:
        issue = f'{extra} extra words (babble)'; score -= 0.05
    return round(score, 3), ' '.join(got), issue


def decode(ffmpeg, data_path, sr, nowin=0):
    import numpy as np
    r = subprocess.run([ffmpeg, '-v', 'error', '-i', data_path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                       capture_output=True, timeout=300, creationflags=nowin)
    if r.returncode != 0:
        raise RuntimeError('FFMPEG_DECODE: ' + r.stderr.decode('utf-8', 'ignore')[-200:])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def write_wav(path, x, sr):
    import numpy as np
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)


def chunk_sig(cfg, c):
    """v11.6: what a finished chunk depends on (voice profile + style + text). Same sig = the old take is reused."""
    import hashlib
    spk = c.get('speaker') or 'narrator'
    key = json.dumps([spk, voice_for(cfg, spk), style_of(c), (c.get('text') or '').strip(), cfg.get('vs_style') or 'field',
                      cfg.get('vs_engine') or 'voxcpm2'], ensure_ascii=False)
    return hashlib.sha1(key.encode('utf-8')).hexdigest()[:16]


def _done_load(tk):
    try:
        return json.load(open(os.path.join(tk, '_done.json'), encoding='utf-8'))
    except Exception:
        return {}


def _done_save(tk, done):
    try:
        p = os.path.join(tk, '_done.json')
        json.dump(done, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        os.replace(p + '.tmp', p)  # atomic: a crash never leaves a half-written list
    except Exception:
        pass


def render(cfg, chunks, out_dir, deps, progress=print, stop=lambda: False, only=None, force=False):
    """All chunks -> takes/ + qa_report.txt + returns {'file','report','check','qa','reused','made'}.
    v11.6: a chunk that was already finished earlier (same voice profile, style and text — remembered in
    voicestudio/_done.json after EVERY chunk) is reused instead of being rendered again, so closing MemeVault in the middle
    and pressing the button again only renders what is missing. force=True renders everything again."""
    import numpy as np
    ff, nowin, toks = deps['ffmpeg'], deps.get('nowin', 0), deps['toks']
    SR = 48000
    tk = os.path.join(out_dir, 'voicestudio'); os.makedirs(tk, exist_ok=True)
    qa_on = cfg.get('vs_qa', True)
    _m = {'m': None, 'tried': False}

    def model_():  # Whisper is only loaded when something is actually rendered or checked
        if qa_on and not _m['tried']:
            _m['tried'] = True; _m['m'] = qa_model(cfg)
            if not _m['m']:
                progress('⚠️ Whisper برای کنترل کیفیت بالا نیامد؛ بدون کنترل ادامه می‌دهم')
        return _m['m']
    retries = int(cfg.get('vs_retries', 2) or 0); min_score = float(cfg.get('vs_min_score', 0.86) or 0.86)
    report, best_files, check = [], {}, []
    done = {} if force else _done_load(tk)
    reused = made = 0
    total = len(chunks)
    for k, c in enumerate(chunks):
        if stop():
            raise RuntimeError('STOPPED')
        i = int(c.get('i', k + 1)); spk = c.get('speaker') or 'narrator'
        bestp = os.path.join(tk, f'{i:03d}_{spk}_BEST.wav')
        sig = chunk_sig(cfg, c); rec = done.get(str(i)) or {}
        have = os.path.exists(bestp) and os.path.getsize(bestp) > 1000
        if only and i not in only and have:
            best_files[i] = bestp; continue
        if not only and not force and have:
            if rec.get('sig') == sig:  # ♻️ finished last time with exactly this text/voice/style
                best_files[i] = bestp; reused += 1
                if rec.get('issue'):
                    check.append(i)
                report.append(f'#{i:<3} {spk:<9} ♻️ reused (score {rec.get("score", 1.0):.2f})' + (f'  <-- CHECK: {rec["issue"]}' if rec.get('issue') else ''))
                progress(f'♻️ چانک {k + 1}/{total} از دفعه‌ی قبل آماده است')
                continue
            if not rec and model_() is not None:  # made by an older MemeVault (no list yet): Whisper checks it says this text
                progress(f'♻️ چانک {k + 1}/{total}: بررسی برداشت قبلی…')
                try:
                    score, heard, issue = listen(model_(), trim(decode(ff, bestp, 16000, nowin), 16000, False), c, toks, min_score)
                except Exception:
                    score, issue = 0, 'x'
                if not issue:
                    best_files[i] = bestp; reused += 1
                    done[str(i)] = {'sig': sig, 'score': score, 'issue': '', 'at': time.time()}; _done_save(tk, done)
                    report.append(f'#{i:<3} {spk:<9} ♻️ reused (old take, Whisper {score:.2f})')
                    continue
        takes = max(1, min(3, int(c.get('takes') or 1)))
        best = None
        for t in range(takes):
            tries = 0
            while True:
                progress(f'🎙 چانک {k + 1}/{total} ({spk}) · برداشت {t + 1}' + (f' · دوباره {tries}' if tries else '') + (f' · ♻️ {reused} از قبل' if reused else ''))
                data = speak(cfg, c, seed=(1000 * i + 37 * t + tries) if (t or tries) else None)
                raw = os.path.join(tk, f'{i:03d}_{spk}_take{t + 1}' + (f'_retry{tries}' if tries else '') + '.wav')
                open(raw, 'wb').write(data)
                x = trim(decode(ff, raw, SR, nowin), SR, hard_cut(c))
                model = model_()
                if model is not None:
                    score, heard, issue = listen(model, trim(decode(ff, raw, 16000, nowin), 16000, hard_cut(c)), c, toks, min_score)
                else:
                    score, heard, issue = 1.0, '', ''
                if best is None or score > best[0]:
                    best = (score, os.path.basename(raw), x, issue, heard)
                if not issue or tries >= retries:
                    break
                tries += 1
        write_wav(bestp, best[2], SR); best_files[i] = bestp; made += 1
        done[str(i)] = {'sig': sig, 'score': best[0], 'issue': best[3], 'at': time.time()}; _done_save(tk, done)
        if best[3]:
            check.append(i)
        report.append(f'#{i:<3} {spk:<9} score {best[0]:.2f}  best={best[1]}' + (f'  <-- CHECK: {best[3]}  heard: {best[4][:90]}' if best[3] else ''))
    mix = []
    for k, c in enumerate(chunks):
        i = int(c.get('i', k + 1))
        if i in best_files:
            x = decode(ff, best_files[i], SR, nowin)
            mix += [x, np.zeros(int(SR * (c.get('pause_after_ms', 200) or 0) / 1000), dtype=np.float32)]
    if not mix:
        raise RuntimeError('NO_AUDIO')
    final = os.path.join(tk, '_ASSEMBLED_best.wav')
    write_wav(final, np.concatenate(mix), SR)
    with open(os.path.join(tk, 'qa_report.txt'), 'a', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M') + ' · VoiceStudio · auto-QA ' + ('ON' if _m['m'] else 'OFF') + (f' · reused {reused}' if reused else '') + '\n' + '\n'.join(report) + '\n\n')
    return {'file': final, 'report': report, 'check': check, 'qa': bool(_m['m']) or (qa_on and not made), 'reused': reused, 'made': made}


def export_txt(chunks, cfg, title=''):
    """Plain text for doing it by hand in VoiceStudio: one block per chunk, grouped so each voice profile is rendered in one go."""
    names = {'narrator': 'NARRATOR', 'lumo': 'LUMO'}
    L = [f'# VoiceStudio script — {title}'.rstrip(' —'), '',
         '# How: open VoiceStudio > engine VoxCPM2 > pick the voice profile below > paste the STYLE into the style/instruct box',
         '# and the TEXT into the text box > Generate. Save each take as  NNN_speaker.wav  (e.g. 004_lumo.wav).',
         '# Easiest: keep VoiceStudio open and press "🎙 Render with VoiceStudio" in Trilomo instead - it does all of this for you.', '']
    for spk in ('narrator', 'lumo'):
        part = [c for c in chunks if (c.get('speaker') or 'narrator') == spk]
        if not part:
            continue
        L.append(f'======== {names[spk]}  (voice profile: {voice_for(cfg, spk) or "choose yours"}) ========')
        for c in part:
            L += [f"--- {int(c.get('i', 0)):03d}_{spk}.wav · pause after {c.get('pause_after_ms', 200)} ms" + (f" · {c.get('note')}" if c.get('note') else ''),
                  f'STYLE: {style_of(c)}', f"TEXT:  {c.get('text', '')}", '']
    L += ['======== FULL ORDER (for checking) ========']
    L += [f"{int(c.get('i', 0)):03d} [{names.get(c.get('speaker') or 'narrator', 'NARRATOR')}] ({style_of(c)}) {c.get('text', '')}" for c in chunks]
    return '\n'.join(L) + '\n'
