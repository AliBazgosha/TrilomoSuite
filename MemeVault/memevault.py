#!/usr/bin/env python3
"""
MemeVault — local, offline meme / reaction-clip library with fast search.
Search by file name, tags, folder, notes and *what is said inside the clip* (Whisper),
optionally by what is *shown* (CLIP). Windows-first, works on macOS/Linux too.

  python memevault.py serve          # start the app  (http://127.0.0.1:8765)
  python memevault.py index          # scan + process once, then exit
  python memevault.py enable-clip    # turn on visual search (after install_clip.bat)
  python memevault.py stats

Data lives next to this file:  config.json, data/memevault.db, data/thumbs/
Your media files are never modified or moved (only read).
"""
import os, sys, json, sqlite3, subprocess, threading, time, re, shutil, mimetypes, urllib.parse, urllib.error, webbrowser, glob, traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
CFG_P = os.path.join(HERE, 'config.json')
DB_P = os.path.join(DATA, 'memevault.db')
THUMBS = os.path.join(DATA, 'thumbs')
WIN = sys.platform.startswith('win')
NOWIN = 0x08000000 if WIN else 0  # CREATE_NO_WINDOW

RULES_7 = """1. Hook in under 2 seconds with an impossible 'you' situation (You are a...).
2. Two-worlds contrast (ancient vs modern, tiny vs huge, animal vs human).
3. Numeric ladder: escalating numbers that keep the viewer counting.
4. Situation -> it gets worse -> deadpan joke (understatement).
5. Escalating stakes every few seconds.
6. One real, verifiable fact on every rung of the ladder.
7. Looping end: the last line flows back into the first line.
Format: 45-60 s, 180-240 words, one bold single-word caption per beat."""

STYLE_DEFAULT = 'Channel: Pinicore-style faceless English YouTube Shorts (history & nature facts, deadpan humour; audience US/UK/CA/AU). VISUAL FORMULA: a photorealistic, cinematic AI-generated scene (real lighting, real textures, shallow depth of field, film grain) where the protagonist\'s head and face stay PHOTOREALISTIC (real skin/fur, real nose/snout/beak, real ears, real head shape - never cartoonized) and ONLY the EYES, EYEBROWS and MOUTH are flat 2D cartoon stickers: large white oval eyes with thick black outlines, small solid black pupils, simple thick black brows, a minimal single-line mouth; no shading or 3D on those three parts, as if pasted on the real face. Each video has its own protagonist (an animal or a historical person type) - NEVER a channel mascot. Deadpan, unimpressed, grumpy or smug expressions are on-brand; avoid fake cheerfulness. Palette leaning warm-tropical: mango #F2A33A, lagoon teal #1F7A8C, coral red #FF3B30, deep black #111111. Vertical 9:16. On-screen text: ONE bold single-word caption in Anton (white, thick black stroke) added later in After Effects - never render text in the image/video.'
STYLE_V11 = STYLE_DEFAULT.replace("where the protagonist's head and face stay PHOTOREALISTIC (real skin/fur, real nose/snout/beak, real ears, real head shape - never cartoonized) and ONLY the EYES, EYEBROWS and MOUTH are flat 2D cartoon stickers: large white oval eyes with thick black outlines, small solid black pupils, simple thick black brows, a minimal single-line mouth; no shading or 3D on those three parts, as if pasted on the real face.", 'where the protagonist has a FLAT 2D CARTOON FACE: large white oval eyes with thick black outlines, small solid black pupils, simple thick black brows, a minimal single-line mouth; no shading or 3D on the face parts, sticker-like, as if pasted on the realistic head.')  # v11.1: old default, migrated automatically

DEFAULT_CFG = {
    "library_folders": [os.path.join(HERE, "library")],
    "mine_folders": ["in_house"],            # v11.3: these sub-folders = 🎨 my creations (Flow robot images go to in_house/flow); everything else = 🎭 memes
    "whisper_model": "large-v3-turbo",      # GPU default. CPU fallback uses whisper_model_cpu
    "whisper_model_cpu": "small",
    "hf_mirrors": ["https://hf-mirror.com"],
    "img_engine": "auto",                   # v11.5: storyboard images: auto (Flow, then 🍌 Gemini app for the failed ones) | flow | gemini
    "gem_url": "",                          # share link of your own Gemini Canvas app (e.g. Nano Banana Atelier)
    "gem_tabs": 3,                          # 1-10 tabs of the Gemini app at the same time
    "gem_mode": "both",                     # both = direct send first, then click the app's own buttons | direct | ui  # v11.4: tried after huggingface.co fails (models are plain weights; set [] to disable)
    "language": "en",                       # null = auto-detect (slower, worse on 2-second clips)
    "device": "auto",                       # auto | cuda | cpu
    "max_transcribe_seconds": 900,
    "clip": False,                          # visual search (needs install_clip.bat)
    "host": "127.0.0.1",
    "port": 8765,
    "license_rules": {"in_house": "green", "sfx_cc0": "green", "templates": "yellow"},
    "default_license": "red",
    "keys": {"gemini": "", "pexels": "", "pixabay": "", "freesound": "", "nvidia": ""},
    "nim_fallback": True,                  # v8: when Gemini cannot answer, the same prompt goes to NVIDIA free models
    "nim_models": ["moonshotai/kimi-k3.1-pro", "deepseek-ai/deepseek-v4.1-flash", "z-ai/glm-5.3-flash"],
    "allow_cc_by": True,
    "ai_rerank": True,
    "proxy": "",
    "meme_max_seconds": 90,
    "style_guide": STYLE_DEFAULT,
    "ai_autotag": False,
    "evidence_hints": True,               # v7: title scores + saturation + suggestion box (off = exactly v6)
    "ai_rpm": 10,
    "gemini_extra": [],
    "subs": 0,                               # current subscribers (drives Lumo story milestones)
    "story_phase": "P0",
    "phase_since": 0,                      # backup Gemini keys from other Google accounts, used in order
    "gemini_models": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
}
VIDEO = {'.mp4', '.mov', '.webm', '.mkv', '.avi', '.m4v', '.wmv', '.flv'}
GIF = {'.gif'}
AUDIO = {'.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac', '.opus', '.wma'}
IMAGE = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
ALL_EXT = VIDEO | GIF | AUDIO | IMAGE


# ---------------------------------------------------------------- config / db
def save_cfg():
    json.dump(CFG, open(CFG_P, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    if os.path.exists(CFG_P):
        try:
            cfg.update(json.load(open(CFG_P, encoding='utf-8')))
        except Exception as e:
            print('!! config.json is invalid, using defaults:', e)
        if cfg.get('style_guide') == STYLE_V11:  # untouched old default -> new face rule (a custom style is never changed)
            cfg['style_guide'] = STYLE_DEFAULT
            try:
                json.dump(cfg, open(CFG_P, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
            except Exception:
                pass
    else:
        json.dump(cfg, open(CFG_P, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    return cfg


CFG = load_cfg()
os.makedirs(THUMBS, exist_ok=True)
for f in CFG['library_folders']:
    os.makedirs(f, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, name TEXT, folder TEXT, kind TEXT, ext TEXT,
  size INTEGER, mtime REAL, duration REAL DEFAULT 0, width INTEGER DEFAULT 0, height INTEGER DEFAULT 0,
  has_audio INTEGER DEFAULT 0, green INTEGER DEFAULT 0,
  tags TEXT DEFAULT '', notes TEXT DEFAULT '', source TEXT DEFAULT '', license TEXT DEFAULT 'red',
  transcript TEXT DEFAULT '', segments TEXT DEFAULT '[]', lang TEXT DEFAULT '',
  status TEXT DEFAULT 'new', error TEXT DEFAULT '', added REAL, rating INTEGER DEFAULT 0, uses INTEGER DEFAULT 0, last_used REAL DEFAULT 0);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(name, tags, transcript, notes, folder, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS clipvec(id INTEGER PRIMARY KEY, vec BLOB);
"""
_dblock = threading.RLock()


def db():
    c = sqlite3.connect(DB_P, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


with _dblock:
    _c = db(); _c.executescript(SCHEMA)
    _cols = {r[1] for r in _c.execute('PRAGMA table_info(items)')}
    for _col in ('attribution', 'web_rid', 'license_url'):
        if _col not in _cols:
            _c.execute(f"ALTER TABLE items ADD COLUMN {_col} TEXT DEFAULT ''")
    for _col, _def in (('ai_desc', "TEXT DEFAULT ''"), ('ai_done', 'INTEGER DEFAULT 0')):
        if _col not in _cols:
            _c.execute(f'ALTER TABLE items ADD COLUMN {_col} {_def}')
    _c.execute('CREATE TABLE IF NOT EXISTS scripts(id INTEGER PRIMARY KEY, created REAL, kind TEXT, title TEXT, input TEXT, opts TEXT, result TEXT)')
    if 'fav' not in _cols:
        _c.execute('ALTER TABLE items ADD COLUMN fav INTEGER DEFAULT 0')
    _c.execute('CREATE TABLE IF NOT EXISTS bookmarks(rid TEXT PRIMARY KEY, data TEXT, note TEXT DEFAULT \'\', created REAL)')
    _c.execute('CREATE TABLE IF NOT EXISTS episodes(script_id INTEGER PRIMARY KEY, n INTEGER, made_at REAL)')
    _c.execute('CREATE TABLE IF NOT EXISTS lore(id INTEGER PRIMARY KEY, created REAL, kind TEXT, ep_from INTEGER, ep_to INTEGER, text TEXT, phase TEXT DEFAULT \'\')')
    _c.execute('CREATE TABLE IF NOT EXISTS prompts(id INTEGER PRIMARY KEY, created REAL, title TEXT, source TEXT, opts TEXT, result TEXT, starred INTEGER DEFAULT 0)')
    _c.commit(); _c.close()


def fts_sync(c, iid):
    r = c.execute('SELECT id,name,tags,transcript,notes,folder,ai_desc FROM items WHERE id=?', (iid,)).fetchone()
    c.execute('DELETE FROM fts WHERE rowid=?', (iid,))
    if r:
        name = re.sub(r'[_\-.]+', ' ', r['name'])
        notes = ((r['notes'] or '') + ' ' + (r['ai_desc'] or '')).strip()  # AI description is searchable too
        c.execute('INSERT INTO fts(rowid,name,tags,transcript,notes,folder) VALUES(?,?,?,?,?,?)',
                  (iid, name, r['tags'].replace(',', ' ').replace('_', ' ') + ' ' + r['tags'].replace(',', ' '), r['transcript'], notes,
                   r['folder'].replace('/', ' ').replace('_', ' ')))


def kind_of(ext):
    return 'video' if ext in VIDEO else 'gif' if ext in GIF else 'audio' if ext in AUDIO else 'image'


# ---------------------------------------------------------------- media helpers
FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'
FFPROBE = shutil.which('ffprobe') or 'ffprobe'


from websearch import Web
import channel as CH
import skill as SK
import improve as IMP
CATS_BY = {c['id']: c for c in CH.CATS}
WEB = Web(CFG, DATA, FFMPEG, NOWIN)
import flowbot as FLOWB
import episode as EP
import ytdl as YTDL
import vstudio as VS
import pack as PK
FB = FLOWB.FlowBot(CFG, DATA, lambda: CFG['library_folders'][0])
FB.ffmpeg = FFMPEG  # v11.5: crop a Gemini image to 9:16 when the model ignored the ratio


def web_download(r, extra_tags='', start='', end=''):
    if r.get('source') == 'youtube':
        path = download(r['page'], start, end, '', os.path.join('memes', 'videos', 'youtube'), index=False)
        if not path:
            raise RuntimeError('yt-dlp: ' + (STATE['downloads'][0].get('msg') or 'failed')[-240:])
    else:
        path = WEB.download(r, os.path.abspath(CFG['library_folders'][0]))
    scan()
    plan = WEB.last_plan or {}
    with _dblock:
        c = db(); row = c.execute('SELECT id,tags FROM items WHERE path=?', (path,)).fetchone()
        if not row:
            c.close(); raise RuntimeError('downloaded but not indexed: ' + path)
        tags = [t for t in row['tags'].split(',') if t] + [t.strip().lower().replace(' ', '_') for t in (extra_tags or '').split(',') if t.strip()]
        tags += [t.lower().replace(' ', '_') for t in plan.get('tags', [])][:6]
        if r.get('gs'):
            tags.append('greenscreen')
        if r.get('license_code') == 'meme':
            tags.append('meme')
        notes = f"{r['license']} · {r['source']} · by {r['author'] or 'unknown'}\nquery: {r.get('query', '')}"
        c.execute('UPDATE items SET source=?, license=?, attribution=?, web_rid=?, license_url=?, tags=?, notes=? WHERE id=?',
                  (r['page'] or r['download'], r['color'], r.get('attribution', ''), r['rid'], r.get('license_url', ''),
                   ','.join(dict.fromkeys(tags)), notes, row['id']))
        fts_sync(c, row['id']); c.commit(); iid = row['id']; c.close()
    threading.Thread(target=full_index, daemon=True).start()
    return iid, path


def test_keys():
    res = {}
    for name, fn in (('pexels', lambda: WEB.pexels_image('cat', 3)), ('pixabay', lambda: WEB.pixabay_image('cat', 3)),
                     ('freesound', lambda: WEB.freesound('boom', 3)), ('openverse', lambda: WEB.openverse('boom', 'audio', 3)),
                     ):
        if name != 'openverse' and not WEB.key(name):
            res[name] = 'no key'; continue
        try:
            fn(); res[name] = 'ok'
        except urllib.error.HTTPError as e:
            res[name] = f'HTTP {e.code}'
        except Exception as e:
            res[name] = str(e)[:120]
    for i, k in enumerate(WEB.gemini_keys()):
        res[f'gemini #{i + 1}'] = WEB.test_key(k)
    if not WEB.gemini_keys():
        res['gemini'] = 'no key'
    res['nvidia (NIM)'] = WEB.test_nim()
    return res


def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NOWIN)


def probe(path):
    r = run([FFPROBE, '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path], 60)
    j = json.loads(r.stdout or b'{}')
    dur = float(j.get('format', {}).get('duration') or 0)
    w = h = 0; aud = 0
    for s in j.get('streams', []):
        if s.get('codec_type') == 'video' and not w:
            w, h = int(s.get('width') or 0), int(s.get('height') or 0)
        if s.get('codec_type') == 'audio':
            aud = 1
    return dur, w, h, aud


def make_thumb(iid, path, kind, dur):
    out = os.path.join(THUMBS, f'{iid}.jpg')
    if kind == 'audio':
        return None
    ss = ['-ss', f'{max(0.0, min(dur * 0.4, dur - 0.1)):.2f}'] if kind == 'video' and dur > 0.3 else []
    run([FFMPEG, '-y', '-v', 'error', *ss, '-i', path, '-frames:v', '1', '-vf', 'scale=360:-2', '-q:v', '4', out], 60)
    return out if os.path.exists(out) else None


def green_ratio(thumb):
    """share of strongly-green pixels in the thumbnail (green-screen detection)"""
    if not thumb:
        return 0.0
    r = run([FFMPEG, '-v', 'error', '-i', thumb, '-vf', 'scale=32:32', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], 30)
    b = r.stdout; n = len(b) // 3
    if not n:
        return 0.0
    g = sum(1 for i in range(0, n * 3, 3) if b[i + 1] > 90 and b[i + 1] > 1.35 * b[i] and b[i + 1] > 1.35 * b[i + 2])
    return g / n


# ---------------------------------------------------------------- whisper
_wh = {'model': None, 'device': None, 'err': None}


def _add_cuda_dlls():
    """pip-installed nvidia-cublas-cu12 / nvidia-cudnn-cu12 put DLLs in site-packages/nvidia/*/bin"""
    for sp in sys.path:
        for d in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')) + glob.glob(os.path.join(sp, 'nvidia', '*', 'lib')):
            if os.path.isdir(d):
                os.environ['PATH'] = d + os.pathsep + os.environ.get('PATH', '')
                if WIN and hasattr(os, 'add_dll_directory'):
                    try:
                        os.add_dll_directory(d)
                    except Exception:
                        pass


MODELS_DIR = os.path.join(HERE, 'models')
_WH_FILES = ['config.json', 'preprocessor_config.json', 'model.bin', 'tokenizer.json', 'vocabulary.*']


def _wh_repo(name):
    if '/' in name:
        return name
    try:
        from faster_whisper.utils import _MODELS
        return _MODELS.get(name) or name
    except Exception:
        return name


def _wh_local(name):
    """v11.4: a model folder you downloaded yourself wins: models/<name>/ (or models/faster-whisper-<name>/) with model.bin inside"""
    if os.path.isdir(name) and os.path.isfile(os.path.join(name, 'model.bin')):
        return name
    base = name.split('/')[-1]
    for d in (name, base, 'faster-whisper-' + base, base.replace('faster-whisper-', '')):
        fp = os.path.join(MODELS_DIR, d)
        if os.path.isfile(os.path.join(fp, 'model.bin')) and os.path.isfile(os.path.join(fp, 'config.json')) and glob.glob(os.path.join(fp, 'vocabulary.*')):
            return fp
    return None


def _wh_net_env():
    """v11.4: huggingface downloads use the MemeVault proxy, skip the extra Xet servers, and wait longer on slow links"""
    px = (CFG.get('proxy') or '').strip()
    if px:
        for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
            os.environ[k] = px
    os.environ.setdefault('HF_HUB_DISABLE_XET', '1')
    os.environ.setdefault('HF_HUB_DOWNLOAD_TIMEOUT', '60')
    os.environ.setdefault('HF_HUB_ETAG_TIMEOUT', '30')
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
    os.environ.setdefault('HF_HUB_DISABLE_PROGRESS_BARS', '1')


def _wh_fetch(name):
    """local folder -> HF cache -> download into models/<name> from huggingface.co, then mirrors (resumes partial files)"""
    loc = _wh_local(name)
    if loc:
        print(f'.. Whisper "{name}" found locally: {loc}'); return loc
    repo = _wh_repo(name)
    from huggingface_hub import snapshot_download
    try:
        return snapshot_download(repo, allow_patterns=_WH_FILES, local_files_only=True)  # downloaded by an older version
    except Exception:
        pass
    dest = os.path.join(MODELS_DIR, name.split('/')[-1]); os.makedirs(dest, exist_ok=True)
    eps = ['https://huggingface.co'] + [m.rstrip('/') for m in (CFG.get('hf_mirrors') or []) if str(m).startswith('http')]
    last = ''
    for ep in eps:
        for attempt in range(2):
            try:
                print(f'.. downloading Whisper "{name}" from {ep.split("//")[1]} (try {attempt + 1}/2; a broken download continues where it stopped)')
                snapshot_download(repo, allow_patterns=_WH_FILES, local_dir=dest, endpoint=ep)
                if _wh_local(name):
                    print('.. download complete:', dest); return dest
            except Exception as e:
                last = f'{type(e).__name__}: {(str(e).strip().splitlines() or [""])[0][:160]}'
                print(f'!! {ep.split("//")[1]}: {last}')
                time.sleep(2)
    raise RuntimeError(f'could not download "{name}" ({last}). Put the model files in {dest} by hand (see README)')


def whisper():
    if _wh['model'] or _wh['err']:
        return _wh['model']
    try:
        _add_cuda_dlls(); _wh_net_env()
        from faster_whisper import WhisperModel
    except Exception as e:
        _wh['err'] = f'faster-whisper not installed ({e})'; print('!!', _wh['err']); return None
    tries = []
    if CFG['device'] in ('auto', 'cuda'):
        tries.append(('cuda', 'float16', CFG['whisper_model']))
    if CFG['device'] in ('auto', 'cpu'):
        tries.append(('cpu', 'int8', CFG['whisper_model_cpu']))
    # v11.4: a model that is already on disk is tried first (no waiting on a download that keeps failing)
    tries.sort(key=lambda t: 0 if _wh_local(t[2]) else 1)
    failed_dl = set()
    for dev, ct, name in tries:
        if name in failed_dl:
            continue
        try:
            print(f'.. loading Whisper "{name}" on {dev}')
            try:
                path = _wh_fetch(name)
            except Exception as e:
                failed_dl.add(name); raise
            m = WhisperModel(path, device=dev, compute_type=ct)
            # tiny smoke test so missing CUDA DLLs fail here, not mid-index
            import numpy as np
            list(m.transcribe(np.zeros(16000, dtype='float32'), language='en')[0])
            _wh.update(model=m, device=f'{dev}:{name}'); print('.. Whisper ready on', dev); return m
        except Exception as e:
            print(f'!! Whisper on {dev} failed: {str(e)[:300]}')
    _wh['err'] = (f'Whisper model could not be downloaded - put it in {MODELS_DIR} (README: Whisper) or set a proxy, then 🔄 rescan'
                  if failed_dl else 'Whisper could not start (see console)')
    print('!!', _wh['err']); print('.. MemeVault keeps working: search by name/tags, finder, Studio, scripts. Only speech-to-text waits for Whisper.')
    return None


HALLU = {'thank you.', 'thanks for watching!', 'thank you for watching.', 'you', '.', 'bye.', 'thank you so much.'}


def load_audio(path, sr=16000):
    """decode with ffmpeg -> mono float32 (avoids PyAV version problems)"""
    import numpy as np
    r = run([FFMPEG, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'], 600)
    return np.frombuffer(r.stdout, dtype='float32').copy()


def transcribe(path):
    m = whisper()
    if not m:
        return '', [], ''
    audio = load_audio(path)
    if audio.size < 1600:
        return '', [], ''
    segs, info = m.transcribe(audio, language=CFG['language'] or None, vad_filter=True, beam_size=5,
                              condition_on_previous_text=False)
    out = []
    for s in segs:
        t = s.text.strip()
        if t:
            out.append({'t': round(s.start, 2), 'e': round(s.end, 2), 'x': t})
    text = ' '.join(s['x'] for s in out)
    if text.strip().lower() in HALLU:  # classic Whisper hallucination on music-only clips
        text, out = '', []
    return text, out, getattr(info, 'language', '') or ''


# ---------------------------------------------------------------- CLIP (optional)
_clip = {'m': None, 'err': None}


def clip_model():
    if _clip['m'] or _clip['err'] or not CFG.get('clip'):
        return _clip['m']
    try:
        import torch, open_clip
        dev = 'cuda' if torch.cuda.is_available() else 'cpu'
        m, _, pre = open_clip.create_model_and_transforms('ViT-B-32', pretrained='laion2b_s34b_b79k', device=dev)
        tok = open_clip.get_tokenizer('ViT-B-32'); m.eval()
        _clip['m'] = (m, pre, tok, dev, torch); print('.. CLIP ready on', dev)
    except Exception as e:
        _clip['err'] = str(e); print('!! CLIP unavailable:', e)
    return _clip['m']


def clip_embed_item(iid, path, kind, dur):
    cm = clip_model()
    if not cm or kind == 'audio':
        return
    m, pre, tok, dev, torch = cm
    from PIL import Image
    import io, numpy as np
    times = [dur * f for f in (0.15, 0.5, 0.85)] if kind == 'video' and dur > 1 else [None]
    ims = []
    for t in times:
        ss = ['-ss', f'{t:.2f}'] if t is not None else []
        r = run([FFMPEG, '-v', 'error', *ss, '-i', path, '-frames:v', '1', '-vf', 'scale=320:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'], 60)
        if r.stdout:
            ims.append(pre(Image.open(io.BytesIO(r.stdout)).convert('RGB')))
    if not ims:
        return
    with torch.no_grad():
        v = m.encode_image(torch.stack(ims).to(dev)).float()
        v = v / v.norm(dim=-1, keepdim=True)
        v = v.mean(0); v = (v / v.norm()).cpu().numpy().astype('float32')
    with _dblock:
        c = db(); c.execute('INSERT OR REPLACE INTO clipvec(id,vec) VALUES(?,?)', (iid, v.tobytes())); c.commit(); c.close()


def clip_search(q, limit=200):
    cm = clip_model()
    if not cm:
        return []
    m, pre, tok, dev, torch = cm
    import numpy as np
    with torch.no_grad():
        t = m.encode_text(tok([q]).to(dev)).float(); t = (t / t.norm(dim=-1, keepdim=True))[0].cpu().numpy()
    c = db(); rows = c.execute('SELECT id,vec FROM clipvec').fetchall(); c.close()
    if not rows:
        return []
    ids = [r[0] for r in rows]; M = np.stack([np.frombuffer(r[1], dtype='float32') for r in rows])
    s = M @ t; order = np.argsort(-s)[:limit]
    return [(ids[i], float(s[i])) for i in order if s[i] > 0.18]


# ---------------------------------------------------------------- scanning / worker
STATE = {'phase': 'idle', 'done': 0, 'total': 0, 'current': '', 'last_error': '', 'downloads': []}
_scan_lock = threading.Lock()


def auto_license(folder):
    parts = [p.lower() for p in folder.split('/') if p]
    for k, v in CFG.get('license_rules', {}).items():
        if k.lower() in parts:
            return v
    return CFG.get('default_license', 'red')


def scan():
    """find new / changed / removed files (fast; no heavy processing)"""
    seen = set(); now = time.time(); new = 0
    with _dblock:
        c = db()
        known = {r['path']: (r['id'], r['mtime']) for r in c.execute('SELECT id,path,mtime FROM items')}
        for root in CFG['library_folders']:
            root = os.path.abspath(root)
            for dp, dn, fn in os.walk(root):
                dn[:] = [d for d in dn if not d.startswith('.')]
                for f in fn:
                    ext = os.path.splitext(f)[1].lower()
                    if ext not in ALL_EXT or f.startswith('.') or f.endswith('.part'):
                        continue
                    p = os.path.join(dp, f); seen.add(p)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    folder = os.path.relpath(dp, root).replace('\\', '/')
                    folder = '' if folder == '.' else folder
                    if p in known:
                        iid, mt = known[p]
                        if abs(mt - st.st_mtime) > 1:
                            c.execute("UPDATE items SET size=?,mtime=?,status='new' WHERE id=?", (st.st_size, st.st_mtime, iid))
                        continue
                    name = os.path.splitext(f)[0]
                    auto_tags = ','.join(t for t in folder.replace('\\', '/').split('/') if t)
                    cur = c.execute('INSERT INTO items(path,name,folder,kind,ext,size,mtime,added,license,tags) VALUES(?,?,?,?,?,?,?,?,?,?)',
                                    (p, name, folder, kind_of(ext), ext, st.st_size, st.st_mtime, now, auto_license(folder), auto_tags))
                    fts_sync(c, cur.lastrowid); new += 1
        gone = [v[0] for k, v in known.items() if k not in seen]
        for iid in gone:
            c.execute('DELETE FROM items WHERE id=?', (iid,)); c.execute('DELETE FROM fts WHERE rowid=?', (iid,)); c.execute('DELETE FROM clipvec WHERE id=?', (iid,))
            t = os.path.join(THUMBS, f'{iid}.jpg')
            if os.path.exists(t):
                os.remove(t)
        c.commit(); c.close()
    return new, len(gone)


def process_pending():
    # v11.4: files indexed while Whisper was missing get their speech-to-text now that it works
    c = db(); waiting = c.execute("SELECT COUNT(*) FROM items WHERE error='NO_WHISPER'").fetchone()[0]; c.close()
    if waiting and whisper():
        with _dblock:
            c = db(); c.execute("UPDATE items SET status='new',error='' WHERE error='NO_WHISPER'"); c.commit(); c.close()
        print(f'.. Whisper ready -> transcribing {waiting} file(s) that were waiting for it')
    c = db(); todo = c.execute("SELECT * FROM items WHERE status='new' ORDER BY id").fetchall(); c.close()
    STATE.update(phase='processing', done=0, total=len(todo))
    for r in todo:
        iid, path, kind = r['id'], r['path'], r['kind']
        STATE['current'] = os.path.basename(path)
        try:
            dur, w, h, aud = probe(path) if kind != 'image' else (0, 0, 0, 0)
            if kind == 'image':
                try:
                    _, w, h, _ = probe(path)
                except Exception:
                    pass
            th = make_thumb(iid, path, kind, dur)
            green = 1 if green_ratio(th) > 0.33 else 0
            text, segs, lang = '', [], ''; werr = ''
            if aud and kind in ('video', 'audio') and dur <= CFG['max_transcribe_seconds']:
                STATE['current'] = '🎙 ' + os.path.basename(path)
                text, segs, lang = transcribe(path)
                if not _wh['model']:
                    werr = 'NO_WHISPER'  # retried automatically once Whisper works
            with _dblock:
                c = db()
                cur = c.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()  # fresh: tags may have changed while transcribing
                tags = cur['tags'] if cur else r['tags']
                if green and 'greenscreen' not in tags.split(','):
                    tags = ','.join([t for t in tags.split(',') if t] + ['greenscreen'])
                c.execute("UPDATE items SET duration=?,width=?,height=?,has_audio=?,green=?,transcript=?,segments=?,lang=?,tags=?,status='done',error=? WHERE id=?",
                          (dur, w, h, aud, green, text, json.dumps(segs, ensure_ascii=False), lang, tags, werr, iid))
                fts_sync(c, iid); c.commit(); c.close()
        except Exception as e:
            err = f'{type(e).__name__}: {e}'[:300]; STATE['last_error'] = f'{os.path.basename(path)} — {err}'
            with _dblock:
                c = db(); c.execute("UPDATE items SET status='error',error=? WHERE id=?", (err, iid)); c.commit(); c.close()
        STATE['done'] += 1
    STATE.update(phase='idle', current='')


def clip_pending():
    c = db(); todo = c.execute("SELECT id,path,kind,duration FROM items WHERE status='done' AND kind!='audio' AND id NOT IN (SELECT id FROM clipvec)").fetchall(); c.close()
    if not todo or not clip_model():
        return
    STATE.update(phase='visual index', done=0, total=len(todo))
    for r in todo:
        STATE['current'] = '👁 ' + os.path.basename(r['path'])
        try:
            clip_embed_item(r['id'], r['path'], r['kind'], r['duration'])
        except Exception as e:
            STATE['last_error'] = f"CLIP {os.path.basename(r['path'])}: {e}"[:300]
        STATE['done'] += 1


def full_index():
    if not _scan_lock.acquire(blocking=False):
        return False
    try:
        STATE.update(phase='scanning', current='')
        new, gone = scan()
        print(f'.. scan: {new} new, {gone} removed')
        process_pending()
        if CFG.get('clip'):
            clip_pending()
        if CFG.get('ai_autotag') and WEB.key('gemini') and not AI['running']:
            threading.Thread(target=ai_tag_job, args=(None, False), daemon=True).start()
    except Exception:
        STATE['last_error'] = traceback.format_exc()[-400:]; print(STATE['last_error'])
    finally:
        STATE['phase'] = 'idle'; _scan_lock.release()
    return True


def watcher(interval=20):
    """light polling watcher: picks up files you drop into the library folders"""
    while True:
        time.sleep(interval)
        try:
            if STATE['phase'] == 'idle':
                new, gone = scan()
                if new or gone:
                    full_index()
        except Exception as e:
            print('watcher:', e)


# ---------------------------------------------------------------- search
def fts_query(q):
    toks = re.findall(r'"[^"]+"|\S+', q)
    must, nots = [], []
    for t in toks:
        neg = t.startswith('-') and len(t) > 1
        t = t[1:] if neg else t
        if t.startswith('"'):
            term = '"' + t.strip('"').replace('"', '') + '"'
        else:
            w = re.sub(r'[^\w\u0600-\u06FF]+', ' ', t).strip()
            if not w:
                continue
            term = ' '.join(f'"{x}"*' for x in w.split())
        (nots if neg else must).append(term)
    if not must:
        return None
    s = ' AND '.join(must)
    for n in nots:
        s += f' NOT {n}'
    return s


def _mine_prefixes():
    return [p.strip('/\\ ').lower() for p in (CFG.get('mine_folders') or ['in_house']) if str(p).strip('/\\ ')]


def shelf_where(shelf, alias='i'):
    """v11.3: two shelves over ONE index (no file moves): 'mine' = my own images (in_house…), 'memes' = everything else"""
    pre = _mine_prefixes()
    if shelf not in ('mine', 'memes') or not pre:
        return None, []
    cond = ' OR '.join(f"lower({alias}.folder)=? OR lower({alias}.folder) LIKE ?" for _ in pre)
    args = [x for p in pre for x in (p, p + '/%')]
    return (f'({cond})' if shelf == 'mine' else f'NOT ({cond})'), args


def is_mine(folder):
    f = (folder or '').replace('\\', '/').strip('/').lower()
    return any(f == p or f.startswith(p + '/') for p in _mine_prefixes())


def search(params):
    q = (params.get('q') or '').strip()
    kind = params.get('kind') or ''
    lic = params.get('lic') or ''
    tag = params.get('tag') or ''
    sort = params.get('sort') or 'rel'
    mode = params.get('mode') or 'text'
    limit = min(int(params.get('limit') or 120), 500); offset = int(params.get('offset') or 0)
    where, args = [], []
    if kind == 'green':
        where.append('i.green=1')
    elif kind:
        where.append('i.kind=?'); args.append(kind)
    if lic:
        where.append('i.license=?'); args.append(lic)
    if tag:
        where.append("(','||i.tags||',') LIKE ?"); args.append(f'%,{tag},%')
    if params.get('fav'):
        where.append('i.fav=1')
    sw, sa = shelf_where(params.get('shelf') or '')
    if sw:
        where.append(sw); args += sa
    c = db()
    rows = []; scores = {}
    if q and mode == 'visual':
        hits = clip_search(q)
        scores = dict(hits)
        if hits:
            ids = ','.join(str(i) for i, _ in hits)
            w = (' AND ' + ' AND '.join(where)) if where else ''
            rows = c.execute(f'SELECT i.*, "" AS snip FROM items i WHERE i.id IN ({ids}){w}', args).fetchall()
            rows = sorted(rows, key=lambda r: -scores.get(r['id'], 0))
    elif q:
        fq = fts_query(q)
        if fq:
            w = (' AND ' + ' AND '.join(where)) if where else ''
            order = {'rel': 'bm25(fts, 8.0, 6.0, 1.5, 2.0, 3.0)', 'new': 'i.added DESC', 'short': 'i.duration ASC',
                     'used': 'i.uses DESC, i.last_used DESC', 'name': 'i.name COLLATE NOCASE'}.get(sort, 'bm25(fts, 8.0, 6.0, 1.5, 2.0, 3.0)')
            try:
                rows = c.execute(f"""SELECT i.*, snippet(fts, 2, char(2), char(3), '…', 14) AS snip FROM fts JOIN items i ON i.id=fts.rowid
                                     WHERE fts MATCH ?{w} ORDER BY {order} LIMIT ? OFFSET ?""", [fq, *args, limit, offset]).fetchall()
            except sqlite3.OperationalError as e:
                rows = []; print('fts error', e)
    else:
        w = (' WHERE ' + ' AND '.join(where)) if where else ''
        order = {'new': 'added DESC', 'short': 'duration ASC', 'used': 'uses DESC, last_used DESC', 'name': 'name COLLATE NOCASE'}.get(sort, 'added DESC')
        rows = c.execute(f'SELECT i.*, "" AS snip FROM items i{w} ORDER BY {order} LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
    words = [w.lower().strip('"-') for w in q.split() if len(w.strip('"-')) > 1]
    out = []
    for r in rows:
        d = item_dict(r, full=False); d['snip'] = r['snip'] if 'snip' in r.keys() else ''
        d['score'] = round(scores.get(r['id'], 0), 3) if scores else None
        d['hit_t'] = None
        if words:
            for s in json.loads(r['segments'] or '[]'):
                if any(w in s['x'].lower() for w in words):
                    d['hit_t'] = s['t']; break
        out.append(d)
    c.close()
    return {'items': out, 'q': q}


def item_dict(r, full=True):
    d = {k: r[k] for k in ('id', 'name', 'folder', 'kind', 'ext', 'size', 'duration', 'width', 'height', 'has_audio', 'green',
                           'tags', 'notes', 'source', 'license', 'status', 'rating', 'uses', 'lang', 'attribution', 'web_rid', 'license_url', 'fav', 'ai_desc', 'ai_done')}
    d['thumb'] = os.path.exists(os.path.join(THUMBS, f"{r['id']}.jpg"))
    d['transcript'] = r['transcript'] if full else (r['transcript'] or '')[:160]
    if full:
        d['segments'] = json.loads(r['segments'] or '[]'); d['path'] = r['path']; d['error'] = r['error']
    return d


# ============================================================ AI toolkit helpers
AI = {'running': False, 'stop': False, 'done': 0, 'total': 0, 'error': '', 'current': ''}


def ai_tag_job(ids=None, redo=False):
    """Gemini looks at each item's thumbnail (+ name/transcript) and adds tags + a searchable description."""
    if AI['running']:
        return
    AI.update(running=True, stop=False, done=0, total=0, error='', current='')
    try:
        c = db()
        if ids:
            rows = c.execute(f"SELECT id,name,folder,kind,tags,transcript FROM items WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
        else:
            rows = c.execute("SELECT id,name,folder,kind,tags,transcript FROM items WHERE status!='new'" + ('' if redo else ' AND ai_done=0') + ' ORDER BY added DESC').fetchall()
        c.close()
        AI['total'] = len(rows)
        gap = 60.0 / max(1, int(CFG.get('ai_rpm') or 10)) + 0.3
        B = 6
        for k in range(0, len(rows), B):
            if AI['stop']:
                break
            chunk = []
            for r in rows[k:k + B]:
                tp = os.path.join(THUMBS, f"{r['id']}.jpg")
                chunk.append({**dict(r), 'img': open(tp, 'rb').read() if os.path.exists(tp) else None})
            AI['current'] = ', '.join(x['name'] for x in chunk)[:120]
            t0 = time.time()
            try:
                res = WEB.ai_tag_batch(chunk)
            except RuntimeError as e:
                AI['error'] = str(e)
                if str(e) in ('GEMINI_QUOTA', 'NO_GEMINI_KEY', 'GEMINI_LOCATION', 'GEMINI_BAD_KEY'):
                    break
                res = {}
            with _dblock:
                c = db()
                for x in chunk:
                    g = res.get(x['id'])
                    if not g:
                        continue
                    old = [t for t in (x['tags'] or '').split(',') if t]
                    new = [re.sub(r'[^a-z0-9_]+', '', t.strip().lower().replace(' ', '_').replace('-', '_')) for t in (g.get('tags') or [])]
                    tags = ','.join(dict.fromkeys([*old, *[t for t in new if t]]))
                    desc = ' | '.join(z for z in [g.get('desc', ''), g.get('desc_fa', ''), ('use for: ' + '; '.join(g.get('use_for') or [])) if g.get('use_for') else ''] if z)
                    c.execute('UPDATE items SET tags=?, ai_desc=?, ai_done=1 WHERE id=?', (tags, desc[:1200], x['id']))
                    fts_sync(c, x['id'])
                c.commit(); c.close()
            AI['done'] = min(AI['total'], k + len(chunk))
            wait = gap - (time.time() - t0)
            if wait > 0 and k + B < len(rows):
                time.sleep(wait)
    except Exception as e:
        AI['error'] = str(e); traceback.print_exc()
    finally:
        AI.update(running=False, current='')


def lib_match(queries, tags=(), limit=6, exclude=(), shelf='memes'):
    """OR-search the library for several phrases; rank by how many phrases hit + bm25. v11.3: memes shelf only (own images are linked via the robot)"""
    score, rows = {}, {}
    c = db()
    for qi, q in enumerate([x for x in queries if x][:8]):
        toks = [t for t in re.findall(r'[\w\u0600-\u06FF]+', q.lower()) if len(t) > 1]
        if not toks:
            continue
        fq = ' OR '.join(f'"{t}"*' for t in toks)
        try:
            hits = c.execute("SELECT i.*, bm25(fts, 8.0, 6.0, 1.5, 2.0, 3.0) AS rk FROM fts JOIN items i ON i.id=fts.rowid WHERE fts MATCH ? ORDER BY rk LIMIT 25", (fq,)).fetchall()
        except sqlite3.OperationalError:
            hits = []
        for pos, r in enumerate(hits):
            if r['id'] in exclude:
                continue
            score[r['id']] = score.get(r['id'], 0) + (3.0 if qi == 0 else 2.0) / (1 + pos * 0.25)
            rows[r['id']] = r
    for t in [x for x in tags if x][:6]:
        t = re.sub(r'[^a-z0-9_]+', '', t.lower().replace(' ', '_'))
        if not t:
            continue
        for r in c.execute("SELECT *, 0 AS rk FROM items WHERE (','||tags||',') LIKE ? LIMIT 25", (f'%,{t},%',)).fetchall():
            if r['id'] in exclude:
                continue
            score[r['id']] = score.get(r['id'], 0) + 1.0; rows[r['id']] = r
    c.close()
    if shelf in ('memes', 'mine'):
        score = {k: v for k, v in score.items() if is_mine(rows[k]['folder']) == (shelf == 'mine')}
    out = []
    for iid in sorted(score, key=lambda i: -score[i])[:limit]:
        d = item_dict(rows[iid], full=False); d['path'] = rows[iid]['path']; d['match'] = round(score[iid], 2)
        out.append(d)
    return out


# ------------------------------------------------------------ AI script writer (facts must come from sources)
def _norm(t):
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9.]+', ' ', (t or '').lower().replace(',', ''))).strip()


def _nums(t):
    return {n.rstrip('.') for n in re.findall(r'\d+(?:\.\d+)?', (t or '').replace(',', '')) if len(n.rstrip('.')) > 1 or n in '23456789'}


def _quoted(q, txt):
    q = _norm(q)
    if len(q) < 12:
        return False
    if q in txt:
        return True
    w = q.split(); grams = [' '.join(w[i:i + 4]) for i in range(max(1, len(w) - 3))]
    return sum(g in txt for g in grams) / len(grams) >= 0.7


def check_claims(claims, sources):
    """1) local: the verbatim quote must be in the cited source and every number of the claim must be in the sources
       2) whatever is left is judged by Gemini strictly against the sources (cheap model)."""
    by = {x['id']: _norm(x['text']) for x in sources}; alltxt = ' '.join(by.values()); alln = _nums(' '.join(x['text'] for x in sources))
    todo = []
    for i, c in enumerate(claims):
        for k in ('status', 'evidence', 'fix'):
            c.pop(k, None)
        src = by.get(str(c.get('source', '')).strip('[] '), alltxt)
        if _quoted(c.get('quote', ''), src) and _nums(c.get('claim', '')) <= alln:
            c['status'] = 'verified'
        else:
            todo.append(i)
    if todo and sources:
        try:
            r = WEB.verify_claims([{'i': i, 'claim': claims[i].get('claim', ''), 'quote': claims[i].get('quote', '')} for i in todo], sources)
            for x in r.get('results') or []:
                try:
                    i = int(x.get('i', -1))
                except (TypeError, ValueError):
                    continue
                if i in todo:
                    claims[i]['status'] = x.get('status') if x.get('status') in ('supported', 'partial', 'unsupported', 'contradicted') else 'unchecked'
                    if x.get('evidence'): claims[i]['evidence'] = x['evidence']
                    if x.get('fix'): claims[i]['fix'] = x['fix']
        except RuntimeError:
            pass
    for i in todo:
        claims[i].setdefault('status', 'unchecked' if sources else 'unsupported')
    return claims


def _beat_times(res, fmt='short'):
    rate = 3.0 if fmt == 'short' else 2.6  # deadpan Shorts narration runs ~180 wpm, long-form ~155 wpm
    t = 0.0
    for b in res.get('beats') or []:
        n = max(1, len(re.findall(r"[A-Za-z0-9']+", b.get('line', ''))))
        b['t0'] = round(t, 1); t += n / rate; b['t1'] = round(t, 1)
    txt = re.sub(r'(?m)^LUMO\s*:', '', res.get('script', ''))
    w = len(re.findall(r"[A-Za-z0-9']+", txt))
    res['word_count'] = w; res['est_seconds'] = round(w / rate)


def past_titles(n=40):
    c = db(); rows = c.execute("SELECT title FROM scripts WHERE kind IN ('write','shorts') ORDER BY created DESC LIMIT ?", (n,)).fetchall(); c.close()
    return [r[0] for r in rows]


def write_run(j):
    fmt = 'long' if j.get('fmt') == 'long' else 'short'; opts = j.get('opts') or {}
    cat = CATS_BY.get(j.get('cat') or ''); topic = (j.get('topic') or '').strip()[:600]; notes = (j.get('notes') or '').strip()[:1500]
    idea = j.get('idea') if isinstance(j.get('idea'), dict) else None; log = []
    st = story_state(); pack = SK.prompt_pack(st, fmt == 'long'); ep_no = st['made_n'] + 1
    fmt_id = pick_format(st, (idea or {}).get('format_id') if idea and (idea or {}).get('format_id') in SK.FORMATS else j.get('format')) if fmt == 'short' else 'LONG'
    if idea:
        title, qs = idea.get('title') or topic, idea.get('wiki_queries') or [idea.get('title', '')]
    elif topic:
        tq = WEB.topic_queries(topic, cat); title, qs = tq.get('title') or topic, tq.get('wiki_queries') or [topic]
    else:
        io = {**opts, 'tier': 'quality'} if opts.get('tier') == 'hydrogen' else opts  # save Hydrogen's ~20/day for the writing itself
        ideas = (WEB.write_ideas(pack, cat, '', fmt, fmt_id, past_titles(), io).get('ideas') or [])
        ideas.sort(key=lambda x: {'low': 0, 'medium': 1}.get(x.get('fact_risk'), 2))
        if not ideas:
            raise RuntimeError('NO_IDEA')
        idea = ideas[0]; title, qs = idea.get('title', ''), idea.get('wiki_queries') or [idea.get('title', '')]
        log.append('auto_idea')
    sources = WEB.wiki(qs, max_articles=4 if fmt == 'short' else 6, chars=5000 if fmt == 'short' else 7000)
    style = CFG.get('style_guide') or STYLE_DEFAULT
    res = WEB.write_script(pack, cat, title, idea, fmt, fmt_id, sources, (topic + '\n' + notes).strip(), style, opts,
                           extra_jokes=bool(j.get('extra_jokes')), ep_no=ep_no)
    writer_model = dict(WEB.last_used)
    res['claims'] = check_claims(res.get('claims') or [], sources)
    bad = [c for c in res['claims'] if c['status'] in ('partial', 'unsupported', 'contradicted')]
    ai = SK.lint(res.get('script', ''))
    if bad or res.get('unverified') or ai:
        probs = [{'claim': c.get('claim'), 'status': c['status'], 'fix': c.get('fix', '')} for c in bad] + \
                [{'claim': u, 'status': 'not in sources - hedge clearly or remove'} for u in res.get('unverified') or []] + \
                [{'ai_phrase': h['phrase'], 'line': h['line'], 'status': 'sounds AI-written - rewrite this line in plain deadpan human style'} for h in ai]
        try:
            fx = WEB.fix_script(pack, res, probs, sources, fmt, opts)
            if fx.get('script'):
                for k in ('script', 'unverified', 'changes_fa'):
                    if fx.get(k) is not None: res[k] = fx[k]
                for k in ('beats', 'chapters', 'lumo_cameos'):  # never wipe structure if the fixer omitted it
                    if fx.get(k): res[k] = fx[k]
                res['claims'] = check_claims(fx.get('claims') or res['claims'], sources); res['fixed'] = len(probs)
        except RuntimeError as e:
            res['fix_error'] = str(e)
    res['ai_lint'] = SK.lint(res.get('script', ''))
    try:
        vx = WEB.vox_chunks(SK.ref('06_voxcpm2.md'), res, {'tier': 'fast'} if opts.get('tier') == 'hydrogen' else opts)
        res['vox'] = vx.get('vox') or []; res['voice_tips_fa'] = vx.get('voice_tips_fa', '')
    except RuntimeError as e:
        res['vox'] = []; res['vox_error'] = str(e)
    _beat_times(res, fmt)
    res.update({'fmt': fmt, 'format_id': fmt_id, 'cat': cat['id'] if cat else '', 'cat_fa': cat['fa'] if cat else '', 'work_title': title, 'idea': idea,
                'sources': [{k: x[k] for k in ('id', 'title', 'url')} for x in sources], 'queries': qs, 'model': writer_model, 'log': log,
                'ep_planned': ep_no, 'phase': st['phase'], 'extra_jokes': bool(j.get('extra_jokes'))})
    res['fact_summary'] = _fsum(res['claims'])
    _annotate(res)
    req = {k: j.get(k) for k in ('fmt', 'cat', 'topic', 'notes', 'format', 'extra_jokes')}
    sid = save_script('write', (res.get('title_options') or [title])[0], res.get('script', ''), {**opts, 'req': req}, res)
    return sid, res


# ------------------------------------------------------------ story: episodes made, Lumo canon, phase (feeds STATE.md of the skill)
def story_state():
    c = db()
    rows = c.execute("SELECT s.id,s.created,s.title,s.result,e.n,e.made_at FROM scripts s LEFT JOIN episodes e ON e.script_id=s.id "
                     "WHERE s.kind='write' ORDER BY COALESCE(e.n, 1e9), s.created").fetchall()
    lore = [dict(r) for r in c.execute('SELECT * FROM lore ORDER BY COALESCE(ep_from, 1e9), created').fetchall()]
    c.close()
    eps = []
    for r in rows:
        try:
            res = json.loads(r['result'] or '{}')
        except Exception:
            res = {}
        cam = res.get('lumo_cameos') or []
        eps.append({'script_id': r['id'], 'created': r['created'], 'title': r['title'], 'n': r['n'], 'made': r['n'] is not None,
                    'fmt': res.get('fmt', 'short'), 'format': res.get('format_id') or ('LONG' if res.get('fmt') == 'long' else ''),
                    'cat': res.get('cat', ''), 'excuses': [x.get('excuse') for x in cam if x.get('excuse')],
                    'tones': [x.get('narrator_tone') for x in cam if x.get('narrator_tone')]})
    made_n = max([e['n'] for e in eps if e['made']] or [0])
    return {'episodes': eps, 'lore': lore, 'subs': int(CFG.get('subs') or 0), 'phase': CFG.get('story_phase') or 'P0',
            'phase_since': CFG.get('phase_since'), 'made_n': made_n}


def lore_add(kind, text, ep_from=None, ep_to=None, phase=''):
    with _dblock:
        c = db(); dup = c.execute('SELECT id FROM lore WHERE kind=? AND lower(text)=lower(?)', (kind, text.strip()[:1200])).fetchone(); c.close()
        if dup and kind in ('canon', 'lesson'):
            return dup[0]
        c = db(); cur = c.execute('INSERT INTO lore(created,kind,ep_from,ep_to,text,phase) VALUES(?,?,?,?,?,?)',
                                  (time.time(), kind, ep_from, ep_to, text.strip()[:1200], phase or '')); lid = cur.lastrowid; c.commit(); c.close()
    return lid


def set_phase(pid, at_ep):
    if pid in SK.ARC_BY and pid != CFG.get('story_phase'):
        CFG['story_phase'] = pid; CFG['phase_since'] = at_ep; save_cfg()


def mark_made(sid, made):
    with _dblock:
        c = db()
        if made:
            if not c.execute('SELECT 1 FROM episodes WHERE script_id=?', (sid,)).fetchone():
                n = (c.execute('SELECT MAX(n) FROM episodes').fetchone()[0] or 0) + 1
                c.execute('INSERT INTO episodes(script_id,n,made_at) VALUES(?,?,?)', (sid, n, time.time()))
                res = json.loads(c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone()[0] or '{}')
                c.commit(); c.close()
                for t in res.get('lumo_canon') or []:
                    if str(t).strip():
                        lore_add('canon', str(t), n, n)
                for pid in res.get('planned_done') or []:
                    try:
                        pid = int(pid)
                    except (TypeError, ValueError):
                        continue
                    with _dblock:
                        c2 = db(); r = c2.execute("SELECT phase FROM lore WHERE id=? AND kind='planned'", (pid,)).fetchone()
                        if r:
                            c2.execute("UPDATE lore SET kind='event', ep_from=?, ep_to=? WHERE id=?", (n, n, pid)); c2.commit()
                        c2.close()
                    if r and r[0]:
                        set_phase(r[0], n)
                return n
        else:
            c.execute('DELETE FROM episodes WHERE script_id=?', (sid,))
            for i, (s,) in enumerate(c.execute('SELECT script_id FROM episodes ORDER BY n').fetchall(), 1):  # keep numbering gap-free
                c.execute('UPDATE episodes SET n=? WHERE script_id=?', (i, s))
        c.commit(); c.close()
    return None


def pick_format(st, want):
    return want if want in SK.FORMATS else SK.next_format(st, want == 'auto4')


VKEYS = ('title_options', 'format_id', 'hook', 'script', 'beats', 'chapters', 'lumo_cameos', 'claims', 'unverified', 'fact_summary', 'ai_lint',
         'vox', 'voice_tips_fa', 'word_count', 'est_seconds', 'changes_fa', 'title_scores', 'suggestions', 'fixed')


def _annotate(res):
    """v7: local, free: title scores + saturation + suggestions (only shown, never auto-applied)"""
    if not CFG.get('evidence_hints', True):
        res.pop('title_scores', None); res.pop('suggestions', None); return res
    try:
        res['title_scores'] = IMP.score_titles(res.get('title_options') or [], res.get('fmt', 'short'))
        res['suggestions'] = IMP.suggestions(res)
    except Exception as e:  # never break writing because of the advisor
        res['suggestions'] = []; res['advisor_error'] = str(e)
    return res


def _fsum(claims):
    st_ = [c['status'] for c in claims]
    return {k: st_.count(k) for k in ('verified', 'supported', 'partial', 'unsupported', 'contradicted', 'unchecked')}


def improve_run(sid, ids, opts):
    c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
    res = json.loads(r[0]); fmt = res.get('fmt', 'short')
    sugg = {s['id']: s for s in res.get('suggestions') or []}
    ids = [i for i in ids if i in IMP.IMPROVE_EN] or list(sugg)
    sat = '; '.join(f"'{x['t']}' ({x['sat']['n']} clones, median {x['sat'].get('median', 0)} views)" for x in res.get('title_scores') or [] if x.get('sat', {}).get('verdict') == 'saturated') or 'none detected'
    ins = [IMP.IMPROVE_EN[i].replace('{sat}', sat) for i in ids]
    sources = WEB.wiki(res.get('queries') or [], max_articles=4 if fmt == 'short' else 6, chars=5000 if fmt == 'short' else 7000)
    st = story_state()
    if not res.get('versions'):
        res['versions'] = [{'label': 'اصلی', **{k: res.get(k) for k in VKEYS}}]
    new = WEB.improve_script(SK.prompt_pack(st, fmt == 'long'), res, ins, sources, opts)
    if not new.get('script'):
        raise RuntimeError('EMPTY')
    cur = {k: res.get(k) for k in VKEYS}
    if 'cuts' in ids and len(ids) == 1:
        new['script'] = res.get('script')  # beats-only improvement: text must stay identical
    for k in ('title_options', 'format_id', 'script', 'unverified', 'changes_fa'):
        if new.get(k) is not None: cur[k] = new[k]
    for k in ('beats', 'lumo_cameos'):
        if new.get(k): cur[k] = new[k]
    cur['claims'] = check_claims(new.get('claims') or cur.get('claims') or [], sources)
    cur['ai_lint'] = SK.lint(cur.get('script', ''))
    tmp = {**res, **cur}
    if cur['script'] != res.get('script'):
        try:
            vx = WEB.vox_chunks(SK.ref('06_voxcpm2.md'), tmp, {'tier': 'fast'})
            cur['vox'] = vx.get('vox') or cur.get('vox'); cur['voice_tips_fa'] = vx.get('voice_tips_fa', '')
        except RuntimeError:
            pass
    _beat_times(tmp, fmt); cur['beats'] = tmp.get('beats'); cur['word_count'] = tmp['word_count']; cur['est_seconds'] = tmp['est_seconds']
    cur['fact_summary'] = _fsum(cur['claims'])
    tmp = _annotate({**res, **cur}); cur['title_scores'] = tmp['title_scores']; cur['suggestions'] = tmp['suggestions']
    SHORT = {'titles': 'عنوان', 'hook_echo': 'هوک', 'pace': 'طول', 'cuts': 'کات', 'list_f4': 'F4', 'worst_last': 'پایان'}
    label = f"✨ v{len(res['versions'])}: " + '+'.join(SHORT.get(i, i) for i in ids)
    res['versions'].append({'label': label[:80], 'applied': ids, **cur})
    res.update(cur); res['active'] = len(res['versions']) - 1
    with _dblock:
        c = db(); c.execute('UPDATE scripts SET result=?, title=? WHERE id=?', (json.dumps(res, ensure_ascii=False), (cur.get('title_options') or [res.get('work_title', '')])[0], sid)); c.commit(); c.close()
    return res


def _jury_lines(script):
    out = []
    for para in re.split(r'\n\s*\n', script or ''):
        for ln in para.split('\n'):
            ln = ln.strip()
            if not ln:
                continue
            out += [x.strip() for x in re.split(r'(?<=[.!?…])\s+(?=[A-Z"\'])', ln) if x.strip()]
    return out[:60]


def jury_run(sid):
    c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
    res = json.loads(r[0])
    titles = list(dict.fromkeys([t for v in (res.get('versions') or [res]) for t in (v.get('title_options') or [])] + list(res.get('title_options') or [])))[:8]
    lines = _jury_lines(res.get('script', ''))
    if not lines:
        raise RuntimeError('EMPTY')
    j = WEB.jury(titles, lines)
    j['version'] = res.get('active', 0)
    res['jury'] = j
    with _dblock:
        c = db(); c.execute('UPDATE scripts SET result=? WHERE id=?', (json.dumps(res, ensure_ascii=False), sid)); c.commit(); c.close()
    return res


def set_version(sid, v):
    c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
    res = json.loads(r[0]); V = res.get('versions') or []
    if not (0 <= v < len(V)):
        raise RuntimeError('NO_VERSION')
    res.update({k: V[v].get(k) for k in VKEYS}); res['active'] = v
    with _dblock:
        c = db(); c.execute('UPDATE scripts SET result=?, title=? WHERE id=?', (json.dumps(res, ensure_ascii=False), (res.get('title_options') or [res.get('work_title', '')])[0], sid)); c.commit(); c.close()
    return res


def find_dashboard():
    for p in (os.path.join(HERE, 'dashboard', 'Pinicore_Dossier.html'), os.path.join(HERE, '..', '..', 'dossier', 'Pinicore_Dossier.html')):
        if os.path.exists(p):
            return os.path.abspath(p)
    return None


# ---------------------------------------------------------------- 🎞 episode builder (v9): storyboard + voice -> Premiere rough cut
EPDIR = os.path.join(HERE, 'episodes')
EPS = {}  # sid -> {'running','msg','error'}


def ep_dir(sid, title=''):
    os.makedirs(EPDIR, exist_ok=True)
    for d in os.listdir(EPDIR):
        if d.split('_', 1)[0] == str(sid) and os.path.isdir(os.path.join(EPDIR, d)):
            return os.path.join(EPDIR, d)
    safe = re.sub(r'[^\w\u0600-\u06FF]+', '_', title or 'episode').strip('_')[:40] or 'episode'
    p = os.path.join(EPDIR, f'{sid}_{safe}'); os.makedirs(p, exist_ok=True)
    return p


def ep_images(sid):
    """label -> image path from the newest robot job(s) of this storyboard (a ⭐ pick wins over the first image)."""
    out = {}
    for job in sorted([x for x in FB.jobs if str(x.get('source_id')) == str(sid)], key=lambda x: x.get('created', 0), reverse=True):
        for it in job.get('items', []):
            lab = str(it.get('label', '')).zfill(2)
            fs = it.get('files') or []
            if lab in out or not fs:
                continue
            pick = it.get('pick') if it.get('pick') in fs else fs[0]
            fp = os.path.join(job['out'], pick)
            if os.path.exists(fp):
                out[lab] = fp
    return out


def ep_voice(d):
    v = [f for f in os.listdir(d) if f.startswith('voice_src.') and not f.endswith('.json')]
    return os.path.join(d, v[0]) if v else None


def ep_state(sid):
    c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
    if not r:
        return {'error': 'NOT_FOUND'}
    res = json.loads(r[0]); d = ep_dir(sid, res.get('title_fa'))
    shots = [s for s in res.get('shots') or [] if (s.get('line') or '').strip()]
    imgs = ep_images(sid); own = os.path.join(d, 'images')
    n_own = len([f for f in os.listdir(own) if not f.startswith('_')]) if os.path.isdir(own) else 0
    vp = ep_voice(d); vinfo = None
    if vp:
        meta = {}
        try:
            meta = json.load(open(os.path.join(d, 'voice_src.json'), encoding='utf-8'))
        except Exception:
            pass
        vinfo = {'name': meta.get('name') or os.path.basename(vp), 'dur': meta.get('dur'), 'size': os.path.getsize(vp)}
    labs = {str(s.get('n', i + 1)).zfill(2) for i, s in enumerate(shots)}
    return {**EPS.get(sid, {'running': False, 'msg': '', 'error': ''}), 'dir': d, 'voice': vinfo, 'shots': len(shots),
            'have_img': len(labs & set(imgs)), 'own_img': n_own, 'result': res.get('edit'), 'vs': VSJ.get(sid),
            'check': _fresh_check(sid, res), 'upload': res.get('upload')}


def _fresh_check(sid, res):
    """v11: the pre-upload check is recomputed (locally, no AI) whenever the rough cut is newer than the last check"""
    e, ck = res.get('edit'), res.get('check')
    if not e:
        return None
    if ck and ck.get('at', 0) >= e.get('at', 0) and not EPS.get(sid, {}).get('running'):
        return ck
    try:
        return ep_check(sid)
    except Exception as ex:
        print('!! check:', ex); return ck


def ep_build(sid, opts):
    st = EPS[sid] = {'running': True, 'msg': 'شروع…', 'error': ''}
    try:
        c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
        res = json.loads(r[0]); d = ep_dir(sid, res.get('title_fa')); vp = ep_voice(d)
        if not vp:
            raise RuntimeError('NO_VOICE')
        deps = {'ffmpeg': FFMPEG, 'nowin': NOWIN, 'whisper': whisper, 'lib_match': lib_match, 'gpu': CFG.get('device') != 'cpu',
                'cutout_model': CFG.get('cutout_model')}
        out = EP.build(d, res, vp, ep_images(sid), opts, deps, progress=lambda m: st.update(msg=m))
        out['opts'] = opts
        with _dblock:
            c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone()
            cur = json.loads(r[0]); cur['edit'] = out
            c.execute('UPDATE scripts SET result=? WHERE id=?', (json.dumps(cur, ensure_ascii=False), sid)); c.commit(); c.close()
        st.update(msg='✅ آماده شد')
    except Exception as e:
        st['error'] = str(e)[:400]; print('!! episode build:', traceback.format_exc()[-600:])
    finally:
        st['running'] = False


# ---------------------------------------------------------------- v10: 🎙 VoiceStudio (VoxCPM2 inside VoiceStudio)
VSJ = {}  # sid -> {'running','msg','error','report','check'}


def _ntxt(t):
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r'(^|\n)\s*[A-Za-z]{2,10}\s*:', ' ', t or '').lower()).strip()


def naive_chunks(txt):
    out = []
    for line in (txt or '').splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r'^(LUMO|NARRATOR)\s*:\s*(.*)$', line, re.I)
        spk, body = (m.group(1).lower(), m.group(2)) if m else ('narrator', line)
        for sent in re.split(r'(?<=[.!?])\s+', body):
            if sent.strip():
                out.append({'i': len(out) + 1, 'speaker': spk, 'instruction': '', 'text': sent.strip(), 'takes': 1, 'pause_after_ms': 200})
    return out


def vs_chunks(sid, progress=print):
    """VoxCPM2 chunks for a storyboard: from the script it came from, else made now (and remembered)."""
    c = db(); r = c.execute('SELECT kind,input,opts,result FROM scripts WHERE id=?', (sid,)).fetchone()
    if not r:
        c.close(); raise RuntimeError('NOT_FOUND')
    res = json.loads(r['result']); 
    if r['kind'] == 'write' and res.get('vox'):
        c.close(); return res['vox']
    if res.get('vox'):
        c.close(); return res['vox']
    opts = json.loads(r['opts'] or '{}'); want = _ntxt(r['input'])
    rows = []
    if opts.get('src_id'):
        rows = c.execute('SELECT result FROM scripts WHERE id=? AND kind=?', (int(opts['src_id']), 'write')).fetchall()
    rows += c.execute("SELECT result FROM scripts WHERE kind='write' ORDER BY id DESC LIMIT 60").fetchall()
    c.close()
    for row in rows:
        w = json.loads(row['result'])
        texts = [w.get('script')] + [v.get('script') for v in (w.get('versions') or []) if isinstance(v, dict)]
        if w.get('vox') and any(t and _ntxt(t)[:400] == want[:400] for t in texts):
            return w['vox']
    progress('🎙 ساخت چانک‌های صدا (VoxCPM2) از متن استوری‌بورد…')
    try:
        vox = WEB.vox_chunks(SK.ref('06_voxcpm2.md'), {'script': r['input']}, {'tier': 'fast'}).get('vox') or []
    except Exception as e:
        print('!! vox chunks:', e); vox = []
    vox = vox or naive_chunks(r['input'])
    with _dblock:
        c = db(); row = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone()
        cur = json.loads(row[0]); cur['vox'] = vox
        c.execute('UPDATE scripts SET result=? WHERE id=?', (json.dumps(cur, ensure_ascii=False), sid)); c.commit(); c.close()
    return vox


def vs_render(sid, opts):
    st = VSJ[sid] = {'running': True, 'msg': 'اتصال به VoiceStudio…', 'error': '', 'report': [], 'check': []}
    try:
        stt = VS.status(CFG)
        if not stt['online']:
            raise RuntimeError('VS_OFFLINE')
        if not VS.voice_for(CFG, 'narrator'):
            raise RuntimeError('NO_VOICE_PROFILE')
        chunks = vs_chunks(sid, progress=lambda m: st.update(msg=m))
        c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
        d = ep_dir(sid, json.loads(r[0]).get('title_fa'))
        only = {int(x) for x in (opts.get('only') or []) if str(x).isdigit()}
        out = VS.render(CFG, chunks, d, {'ffmpeg': FFMPEG, 'nowin': NOWIN, 'toks': EP.toks}, progress=lambda m: st.update(msg=m),
                        stop=lambda: st.get('stop'), only=only)
        for f in os.listdir(d):
            if f.startswith('voice_src.'):
                os.remove(os.path.join(d, f))
        dst = os.path.join(d, 'voice_src.wav'); shutil.copyfile(out['file'], dst)
        dur = None
        try:
            dur = round(float(probe(dst)[0] or 0), 2) or None
        except Exception:
            pass
        json.dump({'name': 'VoiceStudio · _ASSEMBLED_best.wav', 'dur': dur, 'source': 'voicestudio', 'check': out['check']},
                  open(os.path.join(d, 'voice_src.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        st.update(report=out['report'], check=out['check'], qa=out['qa'], n=len(chunks),
                  msg='✅ صدا آماده است' + (f' · {len(out["check"])} چانک را خودت گوش کن' if out['check'] else ''))
        if opts.get('then_build') and not EPS.get(sid, {}).get('running'):
            st['msg'] += ' · ساخت تدوین اولیه…'
            ep_build(sid, opts.get('build_opts') or {'tighten': 1, 'loud': 1, 'preview': 1, 'sfx': 1})
            e = EPS.get(sid, {}).get('error')
            st['msg'] = st['msg'].replace(' · ساخت تدوین اولیه…', ' · ' + ('⚠️ تدوین اولیه نشد: ' + e if e else '🎞 تدوین اولیه هم آماده شد'))
    except Exception as e:
        st['error'] = str(e)[:300]; print('!! voicestudio:', traceback.format_exc()[-500:])
    finally:
        st['running'] = False


# ---------------------------------------------------------------- v11: packages 2-4 (auto QC · upload pack · stats · overnight batch)
def _row(sid):
    c = db(); r = c.execute('SELECT id,kind,title,input,opts,result FROM scripts WHERE id=?', (int(sid),)).fetchone(); c.close()
    if not r:
        raise RuntimeError('NOT_FOUND')
    return r


def _save_res(sid, fn):
    """read-modify-write of a script result under the db lock (fn mutates the dict)"""
    with _dblock:
        c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (int(sid),)).fetchone()
        cur = json.loads(r[0]); fn(cur)
        c.execute('UPDATE scripts SET result=? WHERE id=?', (json.dumps(cur, ensure_ascii=False), int(sid))); c.commit(); c.close()
    return cur


def src_write(sid):
    """the ✍️ write result a storyboard came from (opts.src_id, else same text) -> (id, result) or (None, None)"""
    r = _row(sid)
    if r['kind'] == 'write':
        return r['id'], json.loads(r['result'])
    opts = json.loads(r['opts'] or '{}'); want = _ntxt(r['input'])[:400]
    c = db()
    rows = []
    if opts.get('src_id'):
        rows = c.execute("SELECT id,result FROM scripts WHERE id=? AND kind='write'", (int(opts['src_id']),)).fetchall()
    rows += c.execute("SELECT id,result FROM scripts WHERE kind='write' ORDER BY id DESC LIMIT 80").fetchall(); c.close()
    for i, row in enumerate(rows):
        w = json.loads(row['result'])
        if i == 0 and opts.get('src_id') and row['id'] == int(opts['src_id']):
            return row['id'], w
        texts = [w.get('script')] + [v.get('script') for v in (w.get('versions') or []) if isinstance(v, dict)]
        if any(t and _ntxt(t)[:400] == want for t in texts):
            return row['id'], w
    return None, None


def ep_check(sid):
    """✅ pre-upload check (package 2) — stored in result['check']"""
    r = _row(sid); res = json.loads(r['result']); wid, src = src_write(sid)
    title = ((res.get('upload') or {}).get('title')) or ((src or {}).get('title_options') or [None])[0]
    fmt = (src or {}).get('fmt') or 'short'
    ts = IMP.title_score(title, fmt) if title else None
    ck = PK.preflight(res, res.get('edit'), src, ep_dir(sid, res.get('title_fa')), fmt, (src or {}).get('phase') or CFG.get('story_phase') or 'P0',
                      title, ts, (src or {}).get('factjury'))
    ck['src_id'] = wid
    _save_res(sid, lambda cur: cur.__setitem__('check', ck))
    return ck


# ---- 🔎 multi-model fact review against Wikipedia (package 2)
def factjury_run(sid):
    r = _row(sid); res = json.loads(r['result'])
    if r['kind'] != 'write':
        wid, _ = src_write(sid)
        if not wid:
            raise RuntimeError('NO_SOURCE_SCRIPT')
        sid = wid; res = json.loads(_row(sid)['result'])
    lines = _jury_lines(res.get('script', ''))
    if not lines:
        raise RuntimeError('EMPTY')
    qs = res.get('queries') or [res.get('work_title', '')]
    sources = WEB.wiki(qs, max_articles=5, chars=9000)
    if not sources:
        raise RuntimeError('NO_SOURCES')
    fj = WEB.fact_jury(lines, sources)
    if not fj['n_ok']:
        raise RuntimeError('JURY_FAILED: ' + '; '.join(j['err'] for j in fj['judges'])[:300])
    fj['version'] = res.get('active', 0)
    return sid, _save_res(sid, lambda cur: cur.__setitem__('factjury', fj))


# ---- 🧐 Flow image QC: Gemini compares every shot with its character sheet + environment plate (package 2)
QC = {}  # job id -> {'running','msg','done','n','error'}


def _jpeg(path, w=512):
    r = subprocess.run([FFMPEG, '-v', 'error', '-i', path, '-vf', f'scale={w}:-2', '-frames:v', '1', '-q:v', '5', '-f', 'mjpeg', 'pipe:1'],
                       capture_output=True, timeout=60, creationflags=NOWIN)
    if r.returncode or not r.stdout:
        raise RuntimeError('IMG_READ')
    return r.stdout


def flow_qc(jid, auto_pick=True):
    st = QC[jid] = {'running': True, 'msg': 'شروع…', 'done': 0, 'n': 0, 'error': ''}
    try:
        job = next((x for x in FB.jobs if x['id'] == jid), None)
        if not job:
            raise RuntimeError('NO_JOB')
        by = {it['label']: it for it in job['items']}

        def pfile(it):
            fs = it.get('files') or []
            return os.path.join(job['out'], it['pick'] if it.get('pick') in fs else fs[0]) if fs else None
        todo = [it for it in job['items'] if it.get('kind') != 'ref' and it.get('files')]
        st['n'] = len(todo)
        for k, it in enumerate(todo):
            st['msg'] = f'🧐 شات {it["label"]} ({k + 1}/{len(todo)})'
            refs = []
            for lab in (it.get('refs') or []):
                ri = by.get(lab); fp = pfile(ri) if ri else None
                if fp and os.path.exists(fp):
                    refs.append((lab, _jpeg(fp, 448)))
            cands = [f for f in it['files'] if os.path.exists(os.path.join(job['out'], f))][:4]
            try:
                v = WEB.image_qc(it.get('prompt', ''), refs, [_jpeg(os.path.join(job['out'], f)) for f in cands])
            except RuntimeError as e:
                if 'QUOTA' in str(e) or 'KEY' in str(e):
                    raise
                it['qc'] = {'error': str(e)[:120]}; continue
            sc = []
            for x in (v.get('cands') or [])[:len(cands)]:
                try:
                    c = int(x.get('c', len(sc) + 1)) - 1
                except Exception:
                    c = len(sc)
                tot = round((float(x.get('match') or 0) * 0.45 + float(x.get('prompt') or 0) * 0.3 + float(x.get('clean') or 0) * 0.25), 1)
                if 0 <= c < len(cands):
                    sc.append({'f': cands[c], 'score': tot, 'match': x.get('match'), 'prompt': x.get('prompt'), 'clean': x.get('clean'), 'issue_fa': str(x.get('issue_fa') or '')[:160]})
            best = max(sc, key=lambda s: s['score']) if sc else None
            it['qc'] = {'cands': sc, 'best': best['f'] if best else None, 'redo': bool(v.get('redo')) or bool(best and best['score'] < 5), 'refs': [r[0] for r in refs], 'at': time.time()}
            if auto_pick and best and len(cands) > 1 and not it.get('pick_manual'):
                it['pick'] = best['f']
            st['done'] = k + 1
        FB._save_jobs()
        redo = [it['label'] for it in todo if (it.get('qc') or {}).get('redo')]
        st['msg'] = f'✅ {len(todo)} شات بررسی شد' + (f' · {len(redo)} شات بهتر است دوباره ساخته شود: {", ".join(redo)}' if redo else ' · همه قابل استفاده‌اند')
        st['redo'] = redo
    except Exception as e:
        st['error'] = str(e)[:300]; print('!! flow qc:', traceback.format_exc()[-500:])
    finally:
        st['running'] = False


def flow_redo(jid, labels):
    """mark chosen shots as queued again (keeps old images) and restart the robot on the same job"""
    job = next((x for x in FB.jobs if x['id'] == jid), None)
    if not job:
        raise RuntimeError('NO_JOB')
    for it in job['items']:
        if it['label'] in labels:
            it['status'] = 'failed'; it['err'] = 'QC: redo'; it['redo_keep'] = True; it.pop('pick_manual', None)
    FB.retry_failed(jid)


# ---- 🚀 upload pack (package 3)
def credits_for(ids):
    if not ids:
        return ''
    c = db(); rows = c.execute(f"SELECT attribution FROM items WHERE id IN ({','.join('?' * len(ids))})", [int(i) for i in ids]).fetchall(); c.close()
    lines = list(dict.fromkeys(r[0] for r in rows if r[0]))
    return ('Credits:\n' + '\n'.join('- ' + l for l in lines)) if lines else ''


def upload_run(sid, opts=None):
    r = _row(sid); res = json.loads(r['result']); wid, src = src_write(sid)
    src = src or {}; fmt = src.get('fmt') or 'short'
    script = src.get('script') or r['input'] or ''
    titles = list(dict.fromkeys([t for v in (src.get('versions') or []) for t in (v.get('title_options') or [])] + list(src.get('title_options') or [])))
    phase = src.get('phase') or CFG.get('story_phase') or 'P0'
    p = WEB.upload_pack(script, titles, fmt, phase != 'P2b', opts or {'tier': 'fast'})
    allt = [re.sub(r'\s*#\S+', '', str(t)).strip() for t in list(p.get('titles') or []) + titles]  # hashtags in a title cost views (x0.90)
    allt = list(dict.fromkeys(t for t in allt if t))[:10]
    sc = IMP.score_titles(allt, fmt)
    sc.sort(key=lambda s: -(s['x'] - (0.3 if s.get('sat', {}).get('verdict') == 'saturated' else 0)))
    p['titles'] = [s['t'] for s in sc]; p['title'] = p['titles'][0] if p['titles'] else ''
    lint = SK.lint('\n'.join([p.get('description', ''), p.get('pinned_comment', '')]))
    edit = res.get('edit') or {}
    cr = credits_for(edit.get('sfx_ids') or [])
    res['upload'] = {'title': p['title']}
    ck = None
    try:
        _save_res(sid, lambda cur: cur.__setitem__('upload', {'title': p['title']}))
        ck = ep_check(sid) if edit else None
    except Exception:
        pass
    txt, desc = PK.upload_text(p, sc, src.get('sources') or [], cr, fmt, ck)
    d = ep_dir(sid, res.get('title_fa'))
    open(os.path.join(d, 'upload.txt'), 'w', encoding='utf-8').write(txt)
    up = {**p, 'scores': sc, 'description_full': desc, 'credits': cr, 'lint': lint, 'file': 'upload.txt', 'at': time.time(), 'src_id': wid}
    return _save_res(sid, lambda cur: cur.__setitem__('upload', up))


# ---- 📈 channel stats + 🎓 learning (package 3)
STATS_P = os.path.join(DATA, 'stats.json')
STATS = {'running': False, 'msg': '', 'error': ''}


def stats_refresh(url=None):
    if STATS['running']:
        return
    STATS.update(running=True, msg='یوتیوب…', error='')
    try:
        st = PK.stats_load(STATS_P)
        ch = PK.norm_channel(url or st.get('channel') or CFG.get('channel_url', ''))
        if not ch:
            raise RuntimeError('NO_CHANNEL')
        subs, vids, name = None, [], ''
        for tab, kind in (('shorts', 'short'), ('videos', 'long')):
            STATS['msg'] = f'خواندن {tab}…'
            code, out, err, prog = YTDL.run(CFG, ['--flat-playlist', '-J', '--extractor-args', 'youtubetab:approximate_date', '--playlist-end', '300', f'{ch}/{tab}'], timeout=240)
            if code != 0 or not out.strip().startswith('{'):
                e = YTDL.clean_err(err)
                if 'does not have a' in e.lower() or 'not have' in e.lower():
                    continue  # channel has no Shorts / no long videos yet
                if tab == 'videos' and vids:
                    continue
                raise RuntimeError(e or 'YTDLP_FAILED')
            s, v, n = PK.parse_tab(json.loads(out), kind)
            subs = s if s is not None else subs; vids += v; name = name or n
        st['channel'] = ch; CFG['channel_url'] = ch
        new = PK.stats_add(st, subs, vids, name)
        json.dump(st, open(STATS_P, 'w', encoding='utf-8'), ensure_ascii=False)
        if subs is not None and CFG.get('stats_auto_subs', True):
            CFG['subs'] = int(subs)
        CFG['stats_last'] = time.strftime('%Y-%m-%d'); save_cfg()
        STATS['msg'] = f'✅ {len(vids)} ویدیو · {subs if subs is not None else "?"} ساب' + (f' · 🎉 {new[-1]["m"]:,}' if new else '')
    except Exception as e:
        STATS['error'] = str(e)[:300]; print('!! stats:', str(e)[:300])
    finally:
        STATS['running'] = False


def stats_daily():
    """background: once a day (after start-up, then every 6 h check) if a channel is set"""
    while True:
        try:
            if (CFG.get('channel_url') or PK.stats_load(STATS_P).get('channel')) and CFG.get('stats_last') != time.strftime('%Y-%m-%d') and CFG.get('stats_daily', True):
                stats_refresh()
        except Exception as e:
            print('!! stats daily:', e)
        time.sleep(6 * 3600)


def scripts_meta():
    c = db(); rows = c.execute("SELECT id,title,result FROM scripts WHERE kind='write' ORDER BY id DESC LIMIT 400").fetchall(); c.close()
    out = []
    for r in rows:
        try:
            w = json.loads(r['result'])
        except Exception:
            continue
        T = list(dict.fromkeys([r['title']] + list(w.get('title_options') or []) + [t for v in (w.get('versions') or []) for t in (v.get('title_options') or [])]))
        out.append({'id': r['id'], 'titles': [t for t in T if t], 'format_id': w.get('format_id'), 'cat': w.get('cat'), 'cat_fa': w.get('cat_fa'),
                    'lumo': len(re.findall(r'(?m)^\s*LUMO\s*:', w.get('script') or '')) if w.get('fmt') != 'long' else None})
    return out


def stats_view():
    st = PK.stats_load(STATS_P)
    return {**PK.stats_summary(st), 'learn': PK.learn(st, scripts_meta(), IMP.TF), 'job': STATS, 'channel': st.get('channel') or CFG.get('channel_url', ''),
            'auto_subs': CFG.get('stats_auto_subs', True), 'daily': CFG.get('stats_daily', True)}


# ---- 🌙 overnight batch (package 4)
BATCH = {'running': False, 'items': [], 'msg': '', 'opts': {}, 'stop': False}
BATCH_P = os.path.join(DATA, 'batch.json')


def _awake(on):
    """keep Windows from sleeping while the batch runs (no admin needed)"""
    if not WIN:
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))
    except Exception:
        pass


def sb_prompts(res, use_cs=True, use_env=True, use_ref=True):
    """python twin of fbPrompts() in ui.html"""
    out = []; cs = use_cs and bool(res.get('character_sheet_prompt'))
    E = []
    for k, e in enumerate([e for e in (res.get('environments') or []) if isinstance(e, dict) and e.get('sheet_prompt')] if use_env else []):
        rid = str(e.get('id') or ''); E.append({**e, 'label': rid if re.match(r'^E\d{1,2}$', rid) else f'E{k + 1}', 'raw': rid})
    if cs:
        out.append({'n': 0, 'label': '00', 'kind': 'ref', 'name': 'character', 'prompt': res['character_sheet_prompt']})
    for e in E:
        out.append({'n': 0, 'label': e['label'], 'kind': 'ref', 'name': e.get('name') or e['label'], 'prompt': e['sheet_prompt']})
    for x in res.get('shots') or []:
        if not x.get('image_prompt'):
            continue
        refs = []
        if use_ref:
            if cs and x.get('uses_character') is not False:
                refs.append('00')
            ev = re.split(r'[\s(]', str(x.get('env') or '').strip())[0]
            m = next((e for e in E if e['raw'] == ev or e['label'] == ev), None)
            if m:
                refs.append(m['label'])
        out.append({'n': x.get('n'), 'label': str(x.get('n')).zfill(2), 'prompt': x['image_prompt'], 'refs': refs})
    return out


def _bsave():
    try:
        json.dump({k: BATCH[k] for k in ('items', 'msg', 'opts')} | {'at': time.time()}, open(BATCH_P, 'w', encoding='utf-8'), ensure_ascii=False)
    except Exception:
        pass


def batch_run(opts):
    n = max(1, min(5, int(opts.get('n') or 1)))
    BATCH.update(running=True, stop=False, opts=opts, msg='شروع…',
                 items=[{'k': i + 1, 'status': 'queued', 'step': '', 'write_id': None, 'sb_id': None, 'title': '', 'job': None, 'log': [], 'err': ''} for i in range(n)])
    _awake(True); _bsave()
    tier = opts.get('tier') if opts.get('tier') in ('fast', 'quality') else 'fast'  # never burn Hydrogen overnight
    try:
        for it in BATCH['items']:
            if BATCH['stop']:
                break
            L = it['log']

            def step(s, m):
                it['step'] = s; it['status'] = 'running'; BATCH['msg'] = f'ویدیو {it["k"]}/{n}: {m}'; L.append(f'{time.strftime("%H:%M")} {m}'); _bsave()
            try:
                step('write', '✍️ نوشتن اسکریپت (با فکت‌چک)…')
                wid, w = write_run({'fmt': 'short', 'cat': opts.get('cat') or '', 'format': opts.get('format') or '', 'opts': {'tier': tier}})
                it['write_id'] = wid; it['title'] = (w.get('title_options') or [w.get('work_title', '')])[0]
                if opts.get('factjury'):
                    step('jury', '🔎 داوری فکت چندمدلی…')
                    try:
                        factjury_run(wid)
                    except Exception as e:
                        L.append('⚠️ داوری فکت: ' + str(e)[:120])
                if BATCH['stop']:
                    break
                step('sb', '🎬 استوری‌بورد…')
                txt = re.sub(r'(?m)^\s*LUMO\s*:\s*', 'LUMO: ', w.get('script', ''))
                sb = WEB.storyboard(txt, CFG.get('style_guide') or STYLE_DEFAULT, {'tier': 'fast'})
                sid = save_script('storyboard', sb.get('title_fa') or it['title'][:60], txt, {'tier': 'fast', 'src_id': wid, 'batch': True}, sb)
                it['sb_id'] = sid
                if opts.get('flow'):
                    if not FB.cdp_alive():
                        L.append('⚠️ Chrome ربات باز نبود؛ عکس‌ها ساخته نشد (صبح از کارت ربات Flow بزن)')
                    else:
                        step('flow', '🤖 ربات Flow: برگه‌ها و شات‌ها…')
                        t0 = time.time()
                        while FB._thread and FB._thread.is_alive() and time.time() - t0 < 600:
                            time.sleep(5)
                        job = FB.start(sb.get('title_fa') or 'storyboard', sb_prompts(sb), int(opts.get('tabs') or 2), '9:16', 2 if opts.get('per2') else 1, False)
                        job['source_id'] = sid; FB._save_jobs(); it['job'] = job['id']
                        t0 = time.time(); limit = 60 * int(opts.get('flow_min') or 45)
                        while FB._thread and FB._thread.is_alive():
                            if BATCH['stop'] or time.time() - t0 > limit:
                                FB.stop(); L.append('⚠️ ربات Flow متوقف شد (زمان تمام شد یا توقف)'); break
                            if FB.st.get('status') == 'teach':
                                it['step'] = 'flow_wait'; BATCH['msg'] = f'ویدیو {it["k"]}/{n}: 🤖 ربات منتظر توست (نوار نارنجی در Chrome)'
                            time.sleep(4)
                        done = sum(1 for x in job['items'] if x['status'] == 'done')
                        L.append(f'🤖 {done}/{len(job["items"])} عکس')
                        if done and opts.get('qc', True):
                            step('qc', '🧐 چک کیفیت عکس‌ها با Gemini…')
                            flow_qc(job['id'], auto_pick=True)
                            if QC.get(job['id'], {}).get('msg'):
                                L.append(QC[job['id']]['msg'])
                            redo = QC.get(job['id'], {}).get('redo') or []
                            if redo and opts.get('auto_redo', True) and not BATCH['stop']:  # one automatic second try for weak shots
                                step('flow', f'🔁 ساخت دوباره‌ی {len(redo)} شات ضعیف…')
                                flow_redo(job['id'], redo); t1 = time.time()
                                while FB._thread and FB._thread.is_alive():
                                    if BATCH['stop'] or time.time() - t1 > limit:
                                        FB.stop(); break
                                    time.sleep(4)
                                flow_qc(job['id'], auto_pick=True)
                                L.append('🔁 ' + (QC.get(job['id'], {}).get('msg') or ''))
                if BATCH['stop']:
                    break
                if opts.get('voice'):
                    stt = VS.status(CFG)
                    if not stt.get('online'):
                        L.append('⚠️ VoiceStudio باز نبود؛ صدا ساخته نشد (صبح «🎙 ساخت صدا با VoiceStudio» را بزن)')
                    elif not VS.voice_for(CFG, 'narrator'):
                        L.append('⚠️ پروفایل صدای راوی انتخاب نشده')
                    else:
                        step('voice', '🎙 صدا با VoiceStudio + تدوین اولیه…')
                        vs_render(sid, {'then_build': True})
                        v = VSJ.get(sid) or {}
                        L.append(v.get('msg') or ('⚠️ ' + str(v.get('error'))))
                if opts.get('upload', True):
                    step('upload', '🚀 بسته‌ی آپلود…')
                    try:
                        upload_run(sid)
                    except Exception as e:
                        L.append('⚠️ بسته‌ی آپلود: ' + str(e)[:120])
                try:
                    ck = ep_check(sid)
                    L.append(f'✅ چک قبل از آپلود: {ck["score"]}/100' if _row(sid) and json.loads(_row(sid)['result']).get('edit') else '')
                except Exception:
                    pass
                it['status'] = 'done'; it['step'] = 'done'
            except Exception as e:
                it['status'] = 'error'; it['err'] = str(e)[:300]; L.append('❌ ' + str(e)[:200]); print('!! batch:', traceback.format_exc()[-600:])
                if 'QUOTA' in str(e):
                    BATCH['msg'] = '⛔ سهمیه‌ی Gemini تمام شد'; break
            it['log'] = [x for x in L if x]
            _bsave()
            time.sleep(2 if os.environ.get('MV_FAST') else 20)  # breathe between videos (per-minute limits)
        okn = sum(1 for x in BATCH['items'] if x['status'] == 'done')
        if not BATCH['msg'].startswith('⛔'):
            BATCH['msg'] = ('⏹ متوقف شد · ' if BATCH['stop'] else '🌅 تمام شد · ') + f'{okn} از {n} ویدیو آماده'
    finally:
        BATCH['running'] = False; _awake(False); _bsave()


def batch_state():
    if not BATCH['items'] and os.path.exists(BATCH_P):
        try:
            BATCH.update({k: v for k, v in json.load(open(BATCH_P, encoding='utf-8')).items() if k in ('items', 'msg', 'opts')})
        except Exception:
            pass
    return {k: BATCH[k] for k in ('running', 'items', 'msg', 'opts')}


def save_script(kind, title, inp, opts, res):
    with _dblock:
        c = db()
        cur = c.execute('INSERT INTO scripts(created,kind,title,input,opts,result) VALUES(?,?,?,?,?,?)',
                        (time.time(), kind, title, inp, json.dumps(opts, ensure_ascii=False), json.dumps(res, ensure_ascii=False)))
        sid = cur.lastrowid; c.commit(); c.close()
    return sid


def tag_counts(shelf=''):
    sw, sa = shelf_where(shelf, 'items')
    W = f' WHERE {sw}' if sw else ''; A = ' AND ' + sw if sw else ''
    c = db(); cnt = {}
    for (t,) in c.execute('SELECT tags FROM items' + W, sa):
        for x in (t or '').split(','):
            x = x.strip()
            if x:
                cnt[x] = cnt.get(x, 0) + 1
    tot = {r[0]: r[1] for r in c.execute('SELECT license, COUNT(*) FROM items' + W + ' GROUP BY license', sa)}
    kinds = {r[0]: r[1] for r in c.execute('SELECT kind, COUNT(*) FROM items' + W + ' GROUP BY kind', sa)}
    kinds['green'] = c.execute('SELECT COUNT(*) FROM items WHERE green=1' + A, sa).fetchone()[0]
    n = c.execute('SELECT COUNT(*) FROM items' + W, sa).fetchone()[0]
    saved = {'fav': c.execute('SELECT COUNT(*) FROM items WHERE fav=1').fetchone()[0],
             'web': c.execute('SELECT COUNT(*) FROM bookmarks').fetchone()[0],
             'prompts': c.execute('SELECT COUNT(*) FROM prompts').fetchone()[0],
             'starred_prompts': c.execute('SELECT COUNT(*) FROM prompts WHERE starred=1').fetchone()[0],
             'ai_todo': c.execute("SELECT COUNT(*) FROM items WHERE ai_done=0 AND status!='new'").fetchone()[0],
             'ai_done': c.execute('SELECT COUNT(*) FROM items WHERE ai_done=1').fetchone()[0]}
    shelves = {}
    for sh in ('memes', 'mine'):
        w2, a2 = shelf_where(sh, 'items')
        shelves[sh] = c.execute('SELECT COUNT(*) FROM items WHERE ' + w2, a2).fetchone()[0] if w2 else n
    c.close()
    return {'tags': sorted(cnt.items(), key=lambda x: (-x[1], x[0])), 'license': tot, 'kinds': kinds, 'total': n, 'saved': saved,
            'shelves': shelves, 'shelf': shelf, 'mine_dir': os.path.join(os.path.abspath(CFG['library_folders'][0]), (_mine_prefixes() or ['in_house'])[0])}


# ---------------------------------------------------------------- downloads (yt-dlp, optional)
def download(url, start, end, tags, folder, index=True):
    rec = {'url': url, 'status': 'downloading', 'msg': ''}; STATE['downloads'].insert(0, rec); STATE['downloads'][:] = STATE['downloads'][:10]
    dest = os.path.join(os.path.abspath(CFG['library_folders'][0]), folder or '_inbox'); os.makedirs(dest, exist_ok=True)
    # v10: no proxy/--no-warnings here - ytdl.run adds the proxy, and warnings no longer count as errors
    args = ['--no-playlist', '-f', 'bv*[height<=1080]+ba/b[height<=1080]/b', '--merge-output-format', 'mp4',
            '-o', os.path.join(dest, '%(title).80B [%(id)s].%(ext)s'), '--print', 'after_move:filepath', '--no-warnings', '--no-progress']
    if FFMPEG and os.path.isabs(str(FFMPEG)):
        args += ['--ffmpeg-location', os.path.dirname(FFMPEG)]
    if start or end:
        args += ['--download-sections', f'*{start or 0}-{end or "inf"}', '--force-keyframes-at-cuts']
    args.append(url)
    try:
        t0 = time.time()
        code, out, err, prog = YTDL.run(CFG, args, timeout=900, nowin=NOWIN)
        fp = next((l.strip() for l in reversed(out.splitlines()) if l.strip() and os.path.exists(l.strip())), '')
        if not fp:  # fall back to the newest file carrying this video's id
            vid = re.search(r'(?:v=|youtu\.be/|shorts/)([\w-]{11})', url)
            cands = [os.path.join(dest, f) for f in os.listdir(dest) if (vid and f'[{vid.group(1)}]' in f) and not f.endswith(('.part', '.ytdl'))]
            cands = [c for c in cands if os.path.getmtime(c) >= t0 - 5]
            fp = max(cands, key=os.path.getmtime) if cands else ''
        if not fp:
            why = YTDL.clean_err(err) or YTDL.clean_err(out) or (f'exit code {code}' if code else 'no file was produced')
            if YTDL.JS_NEED.search(err):
                why += ' — YouTube needs a JavaScript runtime (Deno). Put deno.exe in the bin folder of MemeVault or set a proxy so it can be downloaded.'
            rec.update(status='error', msg=why[-300:]); return
        scan()
        with _dblock:
            c = db(); row = c.execute('SELECT id,tags FROM items WHERE path=?', (fp,)).fetchone()
            if row:
                t = ','.join([x for x in row['tags'].split(',') if x] + [x.strip() for x in tags.split(',') if x.strip()])
                c.execute('UPDATE items SET source=?, tags=?, license=? WHERE id=?', (url, t, 'red', row['id'])); fts_sync(c, row['id']); c.commit()
            c.close()
        rec.update(status='done', msg=os.path.basename(fp))
        if index:
            threading.Thread(target=full_index, daemon=True).start()
        return fp
    except Exception as e:
        rec.update(status='error', msg=str(e)[:300])


# ---------------------------------------------------------------- OS actions
def reveal(path):
    if WIN:
        subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', '-R', path])
    else:
        subprocess.Popen(['xdg-open', os.path.dirname(path)])


def copy_clip(text=None, filepath=None):
    if WIN:
        if filepath:  # real file on clipboard -> Ctrl+V in Explorer / Premiere project panel
            ps = f"Set-Clipboard -LiteralPath '{filepath.replace(chr(39), chr(39) * 2)}'"
            subprocess.run(['powershell', '-NoProfile', '-Command', ps], creationflags=NOWIN)
        else:
            subprocess.run(['clip'], input=text.encode('utf-16le'), creationflags=NOWIN)
        return True
    for tool in (['pbcopy'], ['xclip', '-selection', 'clipboard'], ['wl-copy']):
        if shutil.which(tool[0]):
            subprocess.run(tool, input=(text or filepath).encode()); return True
    return False


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def _json(self):
        n = int(self.headers.get('Content-Length') or 0)
        return json.loads(self.rfile.read(n) or b'{}')

    def _item(self, iid):
        c = db(); r = c.execute('SELECT * FROM items WHERE id=?', (int(iid),)).fetchone(); c.close(); return r

    def _file(self, path, ctype):
        size = os.path.getsize(path); rng = self.headers.get('Range')
        start, end = 0, size - 1; code = 200
        if rng:
            m = re.match(r'bytes=(\d*)-(\d*)', rng)
            if m:
                if m.group(1):
                    start = int(m.group(1)); end = int(m.group(2)) if m.group(2) else size - 1
                elif m.group(2):
                    start = max(0, size - int(m.group(2)))
                code = 206
        end = min(end, size - 1); length = end - start + 1
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(length))
        if code == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        with open(path, 'rb') as f:
            f.seek(start); left = length
            try:
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk); left -= len(chunk)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); p = dict(urllib.parse.parse_qsl(u.query))
        try:
            if u.path in ('/', '/index.html'):
                return self._send(200, open(os.path.join(HERE, 'ui.html'), 'rb').read(), 'text/html; charset=utf-8')
            if u.path.startswith('/fonts/'):
                fn = os.path.basename(u.path); fp = os.path.join(HERE, 'fonts', fn)
                if fn.endswith('.woff2') and os.path.exists(fp):
                    return self._send(200, open(fp, 'rb').read(), 'font/woff2', {'Cache-Control': 'max-age=31536000'})
                return self._send(404, {'error': 'no font'})
            if u.path == '/api/search':
                return self._send(200, search(p))
            if u.path == '/api/item':
                r = self._item(p['id']); return self._send(200, item_dict(r) if r else {'error': 'not found'})
            if u.path == '/api/tags':
                return self._send(200, tag_counts(p.get('shelf') or ''))
            if u.path == '/api/status':
                return self._send(200, {**STATE, 'whisper': _wh['device'] or _wh['err'] or 'not loaded yet',
                                        'clip': ('on' if _clip['m'] else (_clip['err'] or 'off')) if CFG.get('clip') else 'off',
                                        'folders': CFG['library_folders'], 'gemini_today': WEB.usage()[1].get('n', 0), 'ai': AI})
            if u.path == '/api/write/cats':
                return self._send(200, CH.CATS)
            if u.path == '/api/write/formats':
                return self._send(200, SK.FORMATS)
            if u.path == '/api/vox/tpl':
                return self._send(200, open(os.path.join(HERE, 'vox_render_tpl.py'), encoding='utf-8').read(), 'text/plain; charset=utf-8')
            if u.path == '/api/ep/state':
                return self._send(200, ep_state(int(p.get('id', 0))))
            if u.path == '/api/ep/file':
                st = ep_state(int(p.get('id', 0))); f = p.get('f', '')
                fp = os.path.join(st.get('dir', ''), f)
                if not st.get('dir') or os.path.basename(f) != f or not os.path.isfile(fp):
                    return self._send(404, {'error': 'not found'})
                return self._file(fp, mimetypes.guess_type(fp)[0] or 'application/octet-stream')
            if u.path == '/api/flow/state':
                return self._send(200, {**FB.state(), 'qc': QC})
            if u.path == '/api/ep/check':
                try:
                    return self._send(200, ep_check(int(p.get('id', 0))))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
            if u.path == '/api/stats':
                return self._send(200, stats_view())
            if u.path == '/api/batch':
                return self._send(200, batch_state())
            if u.path == '/api/flow/file':
                fp = FB.file_path(p.get('job', ''), p.get('f', ''))
                if not fp:
                    return self._send(404, {'error': 'not found'})
                return self._file(fp, mimetypes.guess_type(fp)[0] or 'image/png')
            if u.path == '/api/vs/status':
                o = VS.status(CFG)
                o.update(narrator=CFG.get('vs_voice_narrator', ''), lumo=CFG.get('vs_voice_lumo', ''),
                         engine=CFG.get('vs_engine') or 'voxcpm2')
                return self._send(200, o)
            if u.path == '/api/ytdl':
                return self._send(200, YTDL.version_info(CFG))
            if u.path == '/api/version':
                return self._send(200, {'v': APP_VERSION, 'dashboard': bool(find_dashboard())})
            if u.path == '/api/models':
                return self._send(200, {'models': IMP.MODELS, 'evidence': IMP.EV})
            if u.path in ('/dashboard', '/dashboard/'):
                p = find_dashboard()
                if not p:
                    return self._send(404, '<h3 style="font-family:sans-serif">Pinicore_Dossier.html پیدا نشد — آن را در پوشه‌ی dashboard/ کنار MemeVault بگذار.</h3>', 'text/html; charset=utf-8')
                return self._file(p, 'text/html; charset=utf-8')
            if u.path == '/api/story':
                st = story_state(); cur, nxt, due, why = SK.phase_status(st)
                return self._send(200, {**st, 'arc': SK.ARC, 'current': cur, 'next': nxt, 'due': due, 'why': why,
                                        'next_format': SK.next_format(st), 'recent_excuses': SK.recent_excuses(st)})
            if u.path == '/api/skill/state':
                return self._send(200, SK.render_state(story_state()), 'text/markdown; charset=utf-8')
            if u.path == '/api/skill/md':
                return self._send(200, SK.single_file(story_state()), 'text/markdown; charset=utf-8',
                                  {'Content-Disposition': 'attachment; filename="PINICORE_SKILL_full.md"'})
            if u.path == '/api/skill/zip':
                return self._send(200, SK.zip_bytes(story_state()), 'application/zip',
                                  {'Content-Disposition': 'attachment; filename="pinicore-shorts-skill.zip"'})
            if u.path == '/api/keys':
                return self._send(200, {'keys': WEB.key_status(), 'last': WEB.last_used})
            if u.path == '/api/settings':
                k = CFG.get('keys') or {}
                return self._send(200, {'keys': {n: (('•' * 8 + v[-4:]) if v else '') for n, v in k.items()},
                                        'allow_cc_by': CFG.get('allow_cc_by', True), 'ai_rerank': CFG.get('ai_rerank', True), 'proxy': CFG.get('proxy', ''),
                                        'meme_max_seconds': CFG.get('meme_max_seconds', 90),
                                        'style_guide': CFG.get('style_guide') or STYLE_DEFAULT, 'style_default': STYLE_DEFAULT,
                                        'ai_autotag': bool(CFG.get('ai_autotag')), 'evidence_hints': CFG.get('evidence_hints', True), 'nim_fallback': CFG.get('nim_fallback', True), 'ai_rpm': CFG.get('ai_rpm', 10),
                                        'gemini_extra': ['•' * 8 + x[-4:] for x in CFG.get('gemini_extra') or []]})
            if u.path == '/api/bookmarks':
                c = db(); rows = c.execute('SELECT rid,data,note,created FROM bookmarks ORDER BY created DESC').fetchall(); c.close()
                return self._send(200, [{**json.loads(r['data']), 'bm_note': r['note'], 'bm_created': r['created']} for r in rows])
            if u.path == '/api/prompts':
                c = db(); rows = c.execute('SELECT id,created,title,source,opts,result,starred FROM prompts ORDER BY starred DESC, created DESC LIMIT 300').fetchall(); c.close()
                return self._send(200, [{'id': r['id'], 'created': r['created'], 'title': r['title'], 'starred': r['starred'],
                                         'source': json.loads(r['source'] or '{}'), 'opts': json.loads(r['opts'] or '{}'),
                                         'result': json.loads(r['result'] or '{}')} for r in rows])
            if u.path == '/api/scripts':
                c = db(); rows = c.execute('SELECT id,created,kind,title,input,opts,result FROM scripts ORDER BY created DESC LIMIT 200').fetchall(); c.close()
                return self._send(200, [{'id': r['id'], 'created': r['created'], 'kind': r['kind'], 'title': r['title'], 'input': r['input'],
                                         'opts': json.loads(r['opts'] or '{}'), 'result': json.loads(r['result'] or '{}')} for r in rows])
            if u.path == '/api/web/have':
                c = db(); rows = c.execute("SELECT web_rid,id FROM items WHERE web_rid!=''").fetchall(); c.close()
                return self._send(200, {r[0]: r[1] for r in rows})
            if u.path == '/thumb':
                t = os.path.join(THUMBS, f"{int(p['id'])}.jpg")
                return self._file(t, 'image/jpeg') if os.path.exists(t) else self._send(404, {'error': 'no thumb'})
            if u.path == '/media':
                r = self._item(p['id'])
                if not r or not os.path.exists(r['path']):
                    return self._send(404, {'error': 'missing'})
                ct = mimetypes.guess_type(r['path'])[0] or 'application/octet-stream'
                if r['ext'] in ('.mov', '.m4v'):
                    ct = 'video/mp4'
                return self._file(r['path'], ct)
            return self._send(404, {'error': 'not found'})
        except Exception as e:
            traceback.print_exc(); return self._send(500, {'error': str(e)})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == '/api/mine/upload':  # v11.3: raw image body -> 🎨 my creations (library/in_house/my_images)
                q = dict(urllib.parse.parse_qsl(u.query)); n = int(self.headers.get('Content-Length') or 0)
                if n > 80 * 1024 * 1024:
                    return self._send(200, {'error': 'TOO_BIG'})
                base, ext = os.path.splitext(os.path.basename(q.get('name') or 'image.png')); ext = ext.lower()
                if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff', '.psd', '.mp4', '.mov', '.webm', '.wav', '.mp3') or ext not in ALL_EXT:
                    return self._send(200, {'error': 'BAD_TYPE'})
                dest = os.path.join(os.path.abspath(CFG['library_folders'][0]), (_mine_prefixes() or ['in_house'])[0], 'my_images'); os.makedirs(dest, exist_ok=True)
                safe = re.sub(r'[^\w\u0600-\u06FF\- ]+', '_', base).strip()[:80] or 'image'
                fp = os.path.join(dest, safe + ext); k = 2
                while os.path.exists(fp):
                    fp = os.path.join(dest, f'{safe}_{k}{ext}'); k += 1
                data = self.rfile.read(n)
                with open(fp, 'wb') as f:
                    f.write(data)
                if q.get('last') == '1':
                    threading.Thread(target=full_index, daemon=True).start()
                return self._send(200, {'ok': True, 'file': os.path.basename(fp)})
            if u.path == '/api/ep/voice':  # raw audio body (VoxCPM2 output or your own dub)
                q = dict(urllib.parse.parse_qsl(u.query)); sid = int(q['id'])
                n = int(self.headers.get('Content-Length') or 0)
                if n > 600 * 1024 * 1024:
                    return self._send(200, {'error': 'TOO_BIG'})
                c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (sid,)).fetchone(); c.close()
                d = ep_dir(sid, json.loads(r[0]).get('title_fa') if r else '')
                ext = (os.path.splitext(q.get('name', ''))[1].lower() or '.wav')[:6]
                if ext not in ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.mp4', '.mov', '.webm', '.aiff'):
                    return self._send(200, {'error': 'BAD_TYPE'})
                for f in os.listdir(d):
                    if f.startswith('voice_src.'):
                        os.remove(os.path.join(d, f))
                dst = os.path.join(d, 'voice_src' + ext); left = n
                with open(dst, 'wb') as f:
                    while left > 0:
                        b = self.rfile.read(min(left, 1 << 20))
                        if not b:
                            break
                        f.write(b); left -= len(b)
                dur = None
                try:
                    dur = round(float(probe(dst)[0] or 0), 2) or None
                except Exception:
                    pass
                json.dump({'name': q.get('name', ''), 'dur': dur}, open(os.path.join(d, 'voice_src.json'), 'w', encoding='utf-8'), ensure_ascii=False)
                return self._send(200, ep_state(sid))
            j = self._json()
            if u.path == '/api/vs/render':
                sid = int(j['id'])
                if VSJ.get(sid, {}).get('running'):
                    return self._send(200, {'error': 'BUSY'})
                VSJ[sid] = {'running': True, 'msg': 'شروع…', 'error': ''}
                threading.Thread(target=vs_render, args=(sid, j.get('opts') or {}), daemon=True).start()
                return self._send(200, ep_state(sid))
            if u.path == '/api/vs/stop':
                VSJ.get(int(j['id']), {})['stop'] = True; return self._send(200, {'ok': True})
            if u.path == '/api/vs/settings':
                for k in ('vs_url', 'vs_voice_narrator', 'vs_voice_lumo', 'vs_engine', 'vs_style'):
                    if k in j:
                        CFG[k] = str(j[k] or '').strip()[:200]
                save_cfg(); return self._send(200, VS.status(CFG))
            if u.path == '/api/vs/export':
                ch = j.get('chunks')
                if not ch and j.get('id'):
                    try:
                        ch = vs_chunks(int(j['id']))
                    except RuntimeError as e:
                        return self._send(200, {'error': str(e)})
                return self._send(200, {'text': VS.export_txt(ch or [], CFG, str(j.get('title') or ''))})
            if u.path == '/api/ep/build':
                sid = int(j['id'])
                if EPS.get(sid, {}).get('running'):
                    return self._send(200, {'error': 'BUSY'})
                o = j.get('opts') or {}
                opts = {k: bool(o.get(k, dflt)) for k, dflt in (('tighten', True), ('loud', True), ('cutout', False), ('preview', True), ('sfx', True))}
                EPS[sid] = {'running': True, 'msg': 'شروع…', 'error': ''}
                threading.Thread(target=ep_build, args=(sid, opts), daemon=True).start()
                return self._send(200, ep_state(sid))
            if u.path == '/api/ep/open':
                sid = int(j['id']); st = ep_state(sid)
                if self.client_address[0] not in ('127.0.0.1', '::1'):
                    return self._send(403, {'error': 'local only'})
                target = os.path.join(st['dir'], 'roughcut.xml')
                reveal(target if os.path.exists(target) else st['dir'])
                return self._send(200, {'ok': True})
            if u.path == '/api/item':
                iid = int(j['id']); fields = {k: j[k] for k in ('tags', 'notes', 'source', 'license', 'rating', 'fav') if k in j}
                if 'tags' in fields:
                    fields['tags'] = ','.join(dict.fromkeys(t.strip().lower().replace(' ', '_') for t in re.split(r'[,،]', fields['tags']) if t.strip()))
                if fields:
                    with _dblock:
                        c = db(); c.execute('UPDATE items SET ' + ','.join(f'{k}=?' for k in fields) + ' WHERE id=?', [*fields.values(), iid])
                        fts_sync(c, iid); c.commit(); c.close()
                return self._send(200, item_dict(self._item(iid)))
            if u.path == '/api/bulk':  # add a tag / set license on many items
                ids = [int(i) for i in j.get('ids', [])]
                with _dblock:
                    c = db()
                    for iid in ids:
                        r = c.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()
                        if not r:
                            continue
                        if j.get('add_tag'):
                            t = ','.join(dict.fromkeys([x for x in r['tags'].split(',') if x] + [j['add_tag'].strip().lower().replace(' ', '_')]))
                            c.execute('UPDATE items SET tags=? WHERE id=?', (t, iid))
                        if j.get('license'):
                            c.execute('UPDATE items SET license=? WHERE id=?', (j['license'], iid))
                        fts_sync(c, iid)
                    c.commit(); c.close()
                return self._send(200, {'ok': True, 'n': len(ids)})
            if u.path == '/api/rescan':
                if _wh['err'] and not _wh['model']:  # v11.4: a rescan retries Whisper (e.g. after adding the model folder / a proxy)
                    _wh['err'] = None
                if j.get('retranscribe'):
                    with _dblock:
                        c = db(); c.execute("UPDATE items SET status='new' WHERE status IN ('done','error')"); c.commit(); c.close()
                threading.Thread(target=full_index, daemon=True).start(); return self._send(200, {'ok': True})
            if u.path in ('/api/reveal', '/api/copy', '/api/copyfile'):
                r = self._item(j['id'])
                if not r:
                    return self._send(404, {'error': 'not found'})
                if u.path == '/api/reveal':
                    reveal(r['path'])
                elif u.path == '/api/copy':
                    copy_clip(text=r['path'])
                else:
                    copy_clip(filepath=r['path'])
                with _dblock:
                    c = db(); c.execute('UPDATE items SET uses=uses+1,last_used=? WHERE id=?', (time.time(), r['id'])); c.commit(); c.close()
                return self._send(200, {'ok': True, 'path': r['path']})
            if u.path == '/api/web/search':
                kinds = j.get('kinds') or ['video', 'image', 'audio']
                return self._send(200, WEB.search(j.get('q', '').strip(), kinds))
            if u.path == '/api/web/download':
                iid, path = web_download(j['r'], j.get('tags', ''), j.get('start', ''), j.get('end', ''))
                return self._send(200, {'ok': True, 'id': iid, 'path': path})
            if u.path == '/api/settings':
                for n, v in (j.get('keys') or {}).items():
                    if v is not None and not str(v).startswith('•'):
                        CFG.setdefault('keys', {})[n] = str(v).strip()
                for f in ('allow_cc_by', 'ai_rerank', 'evidence_hints', 'nim_fallback'):
                    if f in j:
                        CFG[f] = bool(j[f])
                if 'ai_autotag' in j:
                    CFG['ai_autotag'] = bool(j['ai_autotag'])
                if 'ai_rpm' in j:
                    CFG['ai_rpm'] = max(1, min(30, int(j['ai_rpm'] or 10)))
                if 'gemini_extra' in j:  # one key per line; masked lines (••••abcd) keep the stored key
                    old, new = CFG.get('gemini_extra') or [], []
                    for ln in re.split(r'[\r\n,;]+', str(j['gemini_extra'] or '')):
                        ln = ln.strip()
                        if not ln:
                            continue
                        if ln.startswith('•'):
                            new += [x for x in old if x.endswith(ln.lstrip('•')) and x not in new][:1]
                        elif ln not in new:
                            new.append(ln)
                    CFG['gemini_extra'] = new
                if 'style_guide' in j:
                    CFG['style_guide'] = (str(j['style_guide'] or '').strip() or STYLE_DEFAULT)[:6000]
                if 'meme_max_seconds' in j:
                    try:
                        CFG['meme_max_seconds'] = max(3, min(1800, float(j['meme_max_seconds'])))
                    except (TypeError, ValueError):
                        pass
                if 'proxy' in j:
                    CFG['proxy'] = str(j['proxy'] or '').strip(); WEB.apply_proxy()
                save_cfg(); return self._send(200, {'ok': True})
            if u.path == '/api/bookmark':  # toggle a web result bookmark
                r = j['r']; on = j.get('on', True)
                with _dblock:
                    c = db()
                    if on:
                        c.execute('INSERT OR REPLACE INTO bookmarks(rid,data,note,created) VALUES(?,?,?,?)',
                                  (r['rid'], json.dumps(r, ensure_ascii=False), j.get('note', ''), time.time()))
                    else:
                        c.execute('DELETE FROM bookmarks WHERE rid=?', (r['rid'],))
                    c.commit(); c.close()
                return self._send(200, {'ok': True})
            if u.path == '/api/prompt':  # prompt studio → Gemini → saved
                src = j.get('source') or {}; opts = j.get('opts') or {}
                img = None
                if src.get('item_id'):
                    tp = os.path.join(THUMBS, f"{int(src['item_id'])}.jpg")
                    if os.path.exists(tp):
                        img = open(tp, 'rb').read()
                elif src.get('thumb'):
                    img = WEB.ref_image(src['thumb'])
                try:
                    res = WEB.studio(src, opts, CFG.get('style_guide') or STYLE_DEFAULT, img)
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                with _dblock:
                    c = db()
                    cur = c.execute('INSERT INTO prompts(created,title,source,opts,result) VALUES(?,?,?,?,?)',
                                    (time.time(), res.get('title_fa') or src.get('name') or src.get('title') or 'prompt',
                                     json.dumps(src, ensure_ascii=False), json.dumps(opts, ensure_ascii=False), json.dumps(res, ensure_ascii=False)))
                    pid = cur.lastrowid; c.commit(); c.close()
                return self._send(200, {'id': pid, 'result': res, 'used_image': bool(img)})
            if u.path == '/api/ai/tag':
                if AI['running']:
                    return self._send(200, {'error': 'BUSY'})
                if not WEB.key('gemini'):
                    return self._send(200, {'error': 'NO_GEMINI_KEY'})
                ids = [int(i) for i in j.get('ids') or []]
                threading.Thread(target=ai_tag_job, args=(ids or None, bool(j.get('redo'))), daemon=True).start()
                return self._send(200, {'ok': True})
            if u.path == '/api/ai/stop':
                AI['stop'] = True
                return self._send(200, {'ok': True})
            if u.path == '/api/write':
                step = j.get('step', 'script'); opts = j.get('opts') or {}
                try:
                    if step == 'ideas':
                        cat = CATS_BY.get(j.get('cat') or ''); fmt = 'long' if j.get('fmt') == 'long' else 'short'
                        st = story_state(); fid = (j.get('format') if j.get('format') in SK.FORMATS else '') if fmt == 'short' else 'LONG'
                        res = WEB.write_ideas(SK.prompt_pack(st), cat, (j.get('topic') or '').strip()[:600], fmt, fid, past_titles(), opts)
                        res.update({'fmt': fmt, 'cat': cat['id'] if cat else '', 'cat_fa': cat['fa'] if cat else '', 'model': WEB.last_used})
                        for it in res.get('ideas') or []:  # v7: free local title score + saturation per idea
                            try:
                                if CFG.get('evidence_hints', True): it['score'] = IMP.title_score(it.get('title', ''), fmt); it['sat'] = IMP.saturation(it.get('title', ''))
                            except Exception:
                                pass
                        title = '💡 ' + ((j.get('topic') or '').strip()[:50] or (cat['fa'] if cat else 'ایده‌ها'))
                        sid = save_script('ideas', title, j.get('topic') or '', {**opts, 'req': {'cat': j.get('cat'), 'fmt': fmt, 'topic': j.get('topic')}}, res)
                        return self._send(200, {'id': sid, 'kind': 'ideas', 'result': res})
                    if step == 'shorts':
                        c = db(); r = c.execute('SELECT result FROM scripts WHERE id=?', (int(j['id']),)).fetchone(); c.close()
                        base = json.loads(r[0]); srcs = WEB.wiki(base.get('queries') or [], max_articles=6, chars=7000)
                        res = WEB.shorts_from_long(SK.prompt_pack(story_state()), base, srcs, opts)
                        vref = SK.ref('06_voxcpm2.md'); vo = {'tier': 'fast'}
                        for sh in res.get('shorts') or []:
                            sh['claims'] = check_claims(sh.get('claims') or [], srcs); sh['ai_lint'] = SK.lint(sh.get('script', '')); _beat_times(sh, 'short')
                            try:
                                sh['vox'] = WEB.vox_chunks(vref, sh, vo).get('vox') or []
                            except RuntimeError:
                                sh['vox'] = []
                        res.update({'parent': int(j['id']), 'sources': base.get('sources'), 'model': WEB.last_used, 'cat_fa': base.get('cat_fa', '')})
                        sid = save_script('shorts', '✂️ ' + (base.get('title_options') or [base.get('work_title', '')])[0], base.get('script', ''), opts, res)
                        return self._send(200, {'id': sid, 'kind': 'shorts', 'result': res})
                    sid, res = write_run(j)
                    return self._send(200, {'id': sid, 'kind': 'write', 'result': res})
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
            if u.path == '/api/write/improve':
                try:
                    res = improve_run(int(j['id']), j.get('ids') or [], j.get('opts') or {})
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'id': int(j['id']), 'kind': 'write', 'result': res})
            if u.path == '/api/flow/chrome':
                return self._send(200, FB.open_chrome())
            if u.path == '/api/flow/start':
                try:
                    job = FB.start(str(j.get('title') or 'storyboard')[:80], j.get('prompts') or [], j.get('tabs', 2), j.get('aspect', '9:16'), j.get('per', 1), bool(j.get('pick_pause')), j.get('engine'))
                    job['source_id'] = j.get('source_id')
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, FB.state())
            if u.path == '/api/flow/retry':
                try:
                    FB.retry_failed(str(j.get('job', '')), j.get('engine'))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, FB.state())
            if u.path == '/api/flow/pick':
                try:
                    FB.pick(str(j.get('job', '')), str(j.get('label', '')), str(j.get('f', '')))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, FB.state())
            if u.path == '/api/flow/continue':
                FB.cont(); return self._send(200, FB.state())
            if u.path == '/api/flow/stop':
                FB.stop(); return self._send(200, FB.state())
            if u.path == '/api/flow/gem':  # v11.5: 🍌 Gemini app settings (link, tabs, engine, mode)
                if 'gem_url' in j:
                    g = str(j['gem_url'] or '').strip()
                    host = (urllib.parse.urlparse(g).hostname or '').lower() if g else ''
                    if g and not (g.startswith('https://') and (host == 'g.co' or host.endswith('.google.com') or host == 'google.com' or host.endswith('.google'))):
                        return self._send(200, {'error': 'BAD_URL'})
                    CFG['gem_url'] = g[:500]
                if 'gem_tabs' in j:
                    CFG['gem_tabs'] = max(1, min(10, int(j['gem_tabs'] or 3)))
                if j.get('img_engine') in ('auto', 'flow', 'gemini'):
                    CFG['img_engine'] = j['img_engine']
                if j.get('gem_mode') in ('both', 'direct', 'ui'):
                    CFG['gem_mode'] = j['gem_mode']
                save_cfg(); return self._send(200, FB.state())
            if u.path == '/api/flow/reset_selectors':
                FB.reset_selectors(); return self._send(200, {'ok': True})
            if u.path == '/api/write/factjury':
                try:
                    wid, res = factjury_run(int(j['id']))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'id': wid, 'kind': 'write', 'result': res})
            if u.path == '/api/flow/qc':
                jid = str(j.get('job', ''))
                if QC.get(jid, {}).get('running'):
                    return self._send(200, {'error': 'BUSY'})
                QC[jid] = {'running': True, 'msg': 'شروع…', 'done': 0, 'n': 0, 'error': ''}
                threading.Thread(target=flow_qc, args=(jid, j.get('auto_pick', True)), daemon=True).start()
                return self._send(200, {**FB.state(), 'qc': QC})
            if u.path == '/api/flow/redo':
                try:
                    flow_redo(str(j.get('job', '')), [str(x) for x in j.get('labels') or []])
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {**FB.state(), 'qc': QC})
            if u.path == '/api/ep/upload':
                try:
                    res = upload_run(int(j['id']), j.get('opts'))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'upload': res.get('upload'), 'check': res.get('check')})
            if u.path == '/api/stats/refresh':
                if j.get('channel') is not None:
                    CFG['channel_url'] = PK.norm_channel(j.get('channel')); save_cfg()
                for k in ('stats_auto_subs', 'stats_daily'):
                    if k in j:
                        CFG[k] = bool(j[k]); save_cfg()
                if not j.get('save_only'):
                    threading.Thread(target=stats_refresh, daemon=True).start(); time.sleep(0.3)
                return self._send(200, stats_view())
            if u.path == '/api/stats/seen':
                st = PK.stats_load(STATS_P)
                for e in st.get('events') or []:
                    e['seen'] = True
                json.dump(st, open(STATS_P, 'w', encoding='utf-8'), ensure_ascii=False)
                return self._send(200, {'ok': True})
            if u.path == '/api/batch/start':
                if BATCH['running']:
                    return self._send(200, {'error': 'BUSY'})
                if not WEB.gemini_keys() and not WEB.key('nvidia'):
                    return self._send(200, {'error': 'NO_GEMINI_KEY'})
                BATCH['running'] = True
                threading.Thread(target=batch_run, args=(j,), daemon=True).start(); time.sleep(0.2)
                return self._send(200, batch_state())
            if u.path == '/api/batch/stop':
                BATCH['stop'] = True; VSJ_stop = [v.__setitem__('stop', True) for v in VSJ.values() if v.get('running')]
                return self._send(200, batch_state())
            if u.path == '/api/write/jury':
                try:
                    res = jury_run(int(j['id']))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'id': int(j['id']), 'kind': 'write', 'result': res})
            if u.path == '/api/write/version':
                try:
                    res = set_version(int(j['id']), int(j.get('v') or 0))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'id': int(j['id']), 'kind': 'write', 'result': res})
            if u.path == '/api/titles/score':
                return self._send(200, IMP.score_titles([str(t)[:150] for t in (j.get('titles') or [])][:10], j.get('fmt', 'short')))
            if u.path == '/api/story/made':
                n = mark_made(int(j['script_id']), bool(j.get('made')))
                return self._send(200, {'ok': True, 'n': n})
            if u.path == '/api/story/set':
                if 'subs' in j:
                    CFG['subs'] = max(0, int(j.get('subs') or 0))
                if j.get('phase') in SK.ARC_BY:
                    CFG['story_phase'] = j['phase']; CFG['phase_since'] = story_state()['made_n']
                save_cfg(); return self._send(200, {'ok': True})
            if u.path == '/api/story/lore':
                txt = (j.get('text') or '').strip()
                if not txt:
                    return self._send(200, {'error': 'EMPTY'})
                if not j.get('ai'):
                    lid = lore_add(j.get('kind') if j.get('kind') in ('canon', 'lesson', 'planned') else 'canon', txt,
                                   j.get('ep_from'), j.get('ep_to') or j.get('ep_from'), j.get('phase', ''))
                    return self._send(200, {'ok': True, 'ids': [lid]})
                st = story_state()
                try:
                    r = WEB.lore_parse(txt, SK.render_state(st))
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                ids = []
                for e in r.get('entries') or []:
                    if e.get('kind') in ('canon', 'lesson', 'planned') and (e.get('text') or '').strip():
                        t = e['text'].strip() + (f" ({e['text_fa'].strip()})" if (e.get('text_fa') or '').strip() else '')
                        ids.append(lore_add(e['kind'], t, e.get('ep_from'), e.get('ep_to') or e.get('ep_from')))
                if isinstance(r.get('subs'), int) and r['subs'] > 0:
                    CFG['subs'] = r['subs']
                if r.get('phase') in SK.ARC_BY:
                    CFG['story_phase'] = r['phase']; CFG['phase_since'] = st['made_n']
                save_cfg()
                return self._send(200, {'ok': True, 'ids': ids, 'summary_fa': r.get('summary_fa', ''), 'made_titles': r.get('made_titles') or []})
            if u.path == '/api/story/lore/delete':
                with _dblock:
                    c = db(); c.execute('DELETE FROM lore WHERE id=?', (int(j['id']),)); c.commit(); c.close()
                return self._send(200, {'ok': True})
            if u.path == '/api/story/propose':
                st = story_state(); cur, nxt, due, why = SK.phase_status(st)
                try:
                    r = WEB.story_propose(SK.prompt_pack(st), nxt if due else None, j.get('opts') or {})
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                return self._send(200, {'proposals': r.get('proposals') or [], 'due': due, 'next': nxt})
            if u.path.startswith('/api/script/'):
                kind = u.path.rsplit('/', 1)[1]
                txt = (j.get('script') or '').strip()[:8000]; opts = j.get('opts') or {}
                if not txt:
                    return self._send(200, {'error': 'EMPTY'})
                style = CFG.get('style_guide') or STYLE_DEFAULT
                words = re.findall(r"[A-Za-z0-9\u0600-\u06FF']+", txt)
                try:
                    if kind == 'match':
                        res = WEB.script_match(txt, style, opts)
                        t = 0.0; used = set()
                        for b in res.get('beats') or []:
                            n = max(1, len(re.findall(r"[A-Za-z0-9\u0600-\u06FF']+", b.get('line', ''))))
                            b['t0'] = round(t, 1); t += n / 2.6; b['t1'] = round(t, 1)
                            b['lib'] = lib_match((b.get('lib_queries') or []) + (b.get('sfx') or []), b.get('tags') or [], limit=6)
                            for x in b['lib']:
                                used.add(x['id'])
                        res['total_s'] = round(t, 1); res['lib_hits'] = len(used)
                    elif kind == 'storyboard':
                        res = WEB.storyboard(txt, style, opts)
                    elif kind == 'review':
                        res = WEB.script_review(txt, RULES_7, style, len(words), round(len(words) / 2.6), opts)
                        res['word_count'] = len(words); res['est_seconds'] = round(len(words) / 2.6)
                        res['ai_lint'] = SK.lint(txt)
                    elif kind == 'jokes':
                        WEB.humor_ref = SK.ref('04_humor.md')
                        res = WEB.jokes(txt, RULES_7, style, opts)
                        flat = '\n'.join([*(res.get('hooks') or []), *[(x.get('setup', '') + ' ' + x.get('punchline', '')) for x in res.get('jokes') or []],
                                          *(res.get('two_worlds') or []), *(res.get('loop_endings') or [])])
                        res['ai_lint'] = SK.lint(flat)
                    else:
                        return self._send(404, {'error': 'unknown'})
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                title = res.get('title_fa') or (txt[:60] + ('…' if len(txt) > 60 else ''))
                sid = save_script(kind, title, txt, opts, res)
                return self._send(200, {'id': sid, 'kind': kind, 'result': res})
            if u.path == '/api/scripts/delete':
                with _dblock:
                    c = db(); c.execute('DELETE FROM scripts WHERE id=?', (int(j['id']),)); c.commit(); c.close()
                return self._send(200, {'ok': True})
            if u.path == '/api/similar':
                img = None; ex = set()
                if j.get('item_id'):
                    it = self._item(int(j['item_id']))
                    src = {k: it[k] for k in ('name', 'kind', 'tags', 'notes', 'ai_desc')}; src['transcript'] = (it['transcript'] or '')[:300]
                    ex.add(int(j['item_id']))
                    tp = os.path.join(THUMBS, f"{int(j['item_id'])}.jpg")
                    img = open(tp, 'rb').read() if os.path.exists(tp) else None
                else:
                    r = j.get('r') or {}
                    src = {k: r.get(k) for k in ('title', 'kind', 'source', 'tags', 'query') if r.get(k)}
                    img = WEB.ref_image(r['thumb']) if r.get('thumb') and r.get('kind') != 'audio' else None
                try:
                    g = WEB.similar(src, img)
                except RuntimeError as e:
                    return self._send(200, {'error': str(e)})
                g['lib'] = lib_match(g.get('queries') or [], g.get('tags') or [], limit=24, exclude=ex)
                return self._send(200, g)
            if u.path == '/api/copyright':
                ids = [int(i) for i in j.get('ids') or []]
                if not ids:
                    return self._send(200, {'error': 'NO_SELECTION'})
                c = db(); rows = c.execute(f"SELECT id,name,kind,duration,license,source,attribution,tags,web_rid,license_url FROM items WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall(); c.close()
                items = [{'id': r['id'], 'name': r['name'], 'kind': r['kind'], 'duration_s': round(r['duration'] or 0, 1), 'risk_label': r['license'],
                          'source': r['source'] or r['web_rid'] or '', 'license_url': r['license_url'], 'has_attribution': bool(r['attribution']),
                          'tags': r['tags'][:160]} for r in rows]
                base = {'low' if x['risk_label'] == 'green' else 'medium' if x['risk_label'] == 'yellow' else 'high' for x in items}
                baseline = 'high' if 'high' in base else 'medium' if 'medium' in base else 'low'
                try:
                    g = WEB.copyright_check(items, j.get('note', ''))
                except RuntimeError as e:
                    g = {'error': str(e)}
                g['baseline'] = baseline; g['names'] = {x['id']: x['name'] for x in items}
                g['labels'] = {x['id']: x['risk_label'] for x in items}
                return self._send(200, g)
            if u.path == '/api/prompts/star':
                with _dblock:
                    c = db(); c.execute('UPDATE prompts SET starred=? WHERE id=?', (1 if j.get('on', True) else 0, int(j['id']))); c.commit(); c.close()
                return self._send(200, {'ok': True})
            if u.path == '/api/prompts/delete':
                with _dblock:
                    c = db(); c.execute('DELETE FROM prompts WHERE id=?', (int(j['id']),)); c.commit(); c.close()
                return self._send(200, {'ok': True})
            if u.path == '/api/settings/test':
                return self._send(200, test_keys())
            if u.path == '/api/credits':
                ids = [int(i) for i in j.get('ids', [])]
                c = db(); q = f"SELECT id,name,attribution,license,source FROM items WHERE id IN ({','.join('?' * len(ids))})" if ids else \
                    "SELECT id,name,attribution,license,source FROM items WHERE attribution!=''"
                rows = c.execute(q, ids).fetchall(); c.close()
                lines = [r['attribution'] for r in rows if r['attribution']]
                return self._send(200, {'text': ('Credits:\n' + '\n'.join('• ' + l for l in dict.fromkeys(lines))) if lines else '', 'n': len(lines)})
            if u.path == '/api/shutdown':  # used by a newer MemeVault starting up (local only)
                if self.client_address[0] not in ('127.0.0.1', '::1'):
                    return self._send(403, {'error': 'local only'})
                self._send(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start(); return
            if u.path == '/api/download':
                threading.Thread(target=download, args=(j['url'], j.get('start', ''), j.get('end', ''), j.get('tags', ''), j.get('folder', '')), daemon=True).start()
                return self._send(200, {'ok': True})
            return self._send(404, {'error': 'not found'})
        except Exception as e:
            traceback.print_exc(); return self._send(500, {'error': str(e)})


APP_VERSION = 11.5


class _Srv(ThreadingHTTPServer):
    # Windows: SO_REUSEADDR lets a 2nd process bind the same port silently -> an OLD MemeVault keeps answering.
    allow_reuse_address = os.name != 'nt'

    def server_bind(self):
        import socket
        if os.name == 'nt' and hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _old_instance(port):
    """If something already answers on the port: return its MemeVault version (0 = old/unknown MemeVault), or None if not MemeVault/free."""
    import urllib.request
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/version', timeout=1.5) as r:
            return float(json.loads(r.read()).get('v', 0))
    except urllib.error.HTTPError:
        pass
    except Exception:
        return None
    try:  # v6 and older have no /api/version but do have /api/status with 'folders'
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/status', timeout=1.5) as r:
            return 0 if 'folders' in json.loads(r.read()) else None
    except Exception:
        return None


def _stop_old(port):
    import urllib.request
    try:  # v7+: polite shutdown
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/api/shutdown', b'{}', {'Content-Type': 'application/json'}), timeout=2)
        time.sleep(1.0)
        if _old_instance(port) is None:
            return True
    except Exception:
        pass
    if os.name == 'nt':  # older MemeVault: find the PID listening on the port and end it
        try:
            out = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True, timeout=10).stdout
            pids = {l.split()[-1] for l in out.splitlines() if len(l.split()) >= 5 and l.split()[1].endswith(f':{port}') and l.split()[2] in ('0.0.0.0:0', '[::]:0')}  # language-independent (no 'LISTENING' word)
            for pid in pids:
                if pid.isdigit() and int(pid) != os.getpid():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True, timeout=10)
            time.sleep(1.0)
            return _old_instance(port) is None
        except Exception:
            return False
    return False


def _pause():
    try:
        input('Enter = exit')
    except Exception:
        pass


def serve(open_browser=True):
    if not shutil.which(FFMPEG):
        print('!! ffmpeg not found on PATH. Install:  winget install Gyan.FFmpeg   (then reopen the window)')
    host, port = CFG['host'], int(CFG['port'])
    old = _old_instance(port)
    if old is not None:
        print(f'.. another MemeVault (v{old or "6 or earlier"}) is still running on port {port} -> stopping it so the new version answers')
        if not _stop_old(port):
            print(f'!! Could not stop the old MemeVault. Close its black window (or end python.exe in Task Manager), then run run.bat again.')
            print(f'!! نسخه‌ی قدیمی MemeVault هنوز باز است. پنجره‌ی سیاه قبلی را ببند (یا python.exe را در Task Manager ببند) و دوباره run.bat را بزن.')
            _pause(); return
    try:
        srv = _Srv((host, port), H)
    except OSError as e:
        print(f'!! Port {port} is busy ({e}). Close the other program/window, or change "port" in config.json.')
        print(f'!! پورت {port} اشغال است. برنامه یا پنجره‌ی دیگر را ببند، یا "port" را در config.json عوض کن.')
        _pause(); return
    url = f'http://{"127.0.0.1" if host in ("0.0.0.0", "") else host}:{port}/'
    print(f'MemeVault running → {url}\nLibrary folders: {CFG["library_folders"]}\n(Ctrl+C to stop)')
    threading.Thread(target=full_index, daemon=True).start()
    threading.Thread(target=watcher, daemon=True).start()
    YTDL.background_upkeep(CFG, NOWIN)  # v10: standalone yt-dlp for Python < 3.11 + self-update
    threading.Thread(target=stats_daily, daemon=True).start()  # v11: daily channel stats (only if a channel is set)
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('bye')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'serve'
    if cmd == 'serve':
        serve(open_browser='--no-browser' not in sys.argv)
    elif cmd == 'index':
        full_index(); print(json.dumps(tag_counts()['kinds'])); print('errors:', STATE['last_error'] or 'none')
    elif cmd == 'enable-clip':
        CFG['clip'] = True; json.dump(CFG, open(CFG_P, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        print('CLIP enabled. Visual index is built on next start (transcripts are kept).')
    elif cmd == 'stats':
        print(json.dumps(tag_counts(), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
