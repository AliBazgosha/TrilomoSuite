"""1.5.0: find a real recording of your voice by itself, so nobody has to record a new clone.

Where it looks (best first):
  1. VoiceStudio's clone profile (the app is open): GET /profiles -> the reference audio + its exact text.
  2. VoiceStudio's data folders on disk (profiles / voices / references), when the app is closed.
  3. Trilomo's own earlier recordings: <DATA>/voice/*/recording.*, and episode voices you uploaded yourself
     (episodes/*/voice_src.* that were NOT made by TTS).
Never used: anything a TTS made (VoxCPM / VoiceStudio / ElevenLabs output, masters, takes): cloning a clone loses the voice.
"""
import json
import os
import re
import time
import urllib.request

AUDIO = ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.webm', '.aiff', '.mp4', '.mov')
TTS_HINT = re.compile(r'(_ASSEMBLED|voice_master|_BEST|takes?[\\/]|_t\d+\.wav|eleven|voxcpm|tts|generat|output|history|preview|'
                      r'cache|temp|tmp|render|synth)', re.I)
DIR_HINT = re.compile(r'(profile|voice|speaker|clone|reference|refs?\b|samples?)', re.I)
_CACHE = {'t': 0, 'key': '', 'out': []}


def vs_dirs(env=None):
    """where VoiceStudio may keep its data (Windows / macOS / Linux)"""
    env = env if env is not None else os.environ
    home = env.get('USERPROFILE') or env.get('HOME') or os.path.expanduser('~')
    roots = []
    for base in (env.get('APPDATA'), env.get('LOCALAPPDATA'), os.path.join(home, 'AppData', 'Roaming'),
                 os.path.join(home, 'AppData', 'Local'), os.path.join(home, 'Library', 'Application Support'),
                 os.path.join(home, '.config'), os.path.join(home, '.local', 'share'), home, os.path.join(home, 'Documents')):
        if not base:
            continue
        for n in ('VoiceStudio', 'voicestudio', 'voice-studio', 'Voice Studio', '.voicestudio', 'com.voicestudio.app'):
            roots.append(os.path.join(base, n))
    seen, out = set(), []
    for r in roots:
        k = os.path.normcase(os.path.abspath(r))
        if k not in seen and os.path.isdir(r):
            seen.add(k); out.append(r)
    return out


def _walk_audio(root, depth=5, limit=400):
    out = []
    root = os.path.abspath(root)
    base_depth = root.rstrip(os.sep).count(os.sep)
    for d, dirs, files in os.walk(root):
        if d.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        dirs[:] = [x for x in dirs if not x.startswith('.') and x.lower() not in ('node_modules', 'models', 'venv', '.venv',
                                                                                  'site-packages', 'weights', 'checkpoints')]
        for f in files:
            if f.lower().endswith(AUDIO):
                out.append(os.path.join(d, f))
                if len(out) >= limit:
                    return out
    return out


def _req(cfg, path, timeout=6, raw=False):
    import vstudio as VS
    hdr = {'Authorization': 'Bearer ' + (cfg.get('vs_key') or 'local'), 'User-Agent': 'Trilomo'}
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(urllib.request.Request(VS.base(cfg) + path, headers=hdr), timeout=timeout) as r:
        b = r.read()
        ct = r.headers.get('Content-Type', '')
    return (b, ct) if raw else json.loads(b.decode('utf-8', 'replace') or 'null')


def _is_audio(b, ct=''):
    return bool(b) and len(b) > 4000 and (ct.startswith('audio/') or b[:4] in (b'RIFF', b'OggS', b'fLaC', b'FORM')
                                          or b[:3] == b'ID3' or b[4:8] == b'ftyp' or b[:2] == b'\xff\xfb')


def from_voicestudio(cfg, out_dir):
    """VoiceStudio is open: its clone profile's reference audio (+ exact text). -> [cand]"""
    try:
        lst = _req(cfg, '/profiles')
    except Exception:
        return []
    if isinstance(lst, dict):
        lst = lst.get('profiles') or lst.get('data') or []
    want = {(cfg.get('vs_voice_narrator') or '').strip().lower()}
    want.discard('')
    out = []
    for p in lst or []:
        if not isinstance(p, dict):
            continue
        pid = str(p.get('id') or p.get('voice_id') or '')
        nm = str(p.get('name') or pid)
        kind = str(p.get('kind') or p.get('type') or '').lower()
        if kind and 'clone' not in kind and not want & {nm.lower(), pid.lower()}:
            continue                                        # designed / preset voices are not your voice
        text = p.get('ref_text') or p.get('reference_text') or p.get('transcript') or p.get('text') or ''
        got = None
        for k in ('ref_audio', 'ref_audio_path', 'audio_path', 'reference_audio', 'reference_path', 'audio', 'sample', 'path', 'file'):
            v = p.get(k)
            if isinstance(v, str) and v.lower().endswith(AUDIO) and os.path.isfile(v):
                got = v; break
        if not got and pid:
            for path in (f'/profiles/{pid}/audio', f'/profiles/{pid}/ref_audio', f'/profiles/{pid}/reference', f'/profiles/{pid}/sample'):
                try:
                    b, ct = _req(cfg, path, timeout=15, raw=True)
                except Exception:
                    continue
                if _is_audio(b, ct):
                    os.makedirs(out_dir, exist_ok=True)
                    ext = '.wav' if b[:4] == b'RIFF' else '.ogg' if b[:4] == b'OggS' else '.flac' if b[:4] == b'fLaC' else '.mp3'
                    got = os.path.join(out_dir, 'vs_' + re.sub(r'\W+', '_', nm)[:30] + ext)
                    open(got, 'wb').write(b)
                    break
        if got:
            mine = bool(want & {nm.lower(), pid.lower()})
            out.append({'path': got, 'kind': 'voicestudio', 'name': 'VoiceStudio · ' + nm, 'text': str(text or ''),
                        'prio': 1 if mine else 2})
    return out


def from_disk_vs(env=None):
    out = []
    for r in vs_dirs(env):
        for f in _walk_audio(r):
            rel = os.path.relpath(f, r)
            if TTS_HINT.search(rel) or not DIR_HINT.search(rel):
                continue
            try:
                sz = os.path.getsize(f)
            except OSError:
                continue
            if sz < 60_000:
                continue
            txt = ''
            for side in (os.path.splitext(f)[0] + '.txt', os.path.join(os.path.dirname(f), 'ref_text.txt')):
                if os.path.isfile(side):
                    try:
                        txt = open(side, encoding='utf-8', errors='ignore').read().strip()[:2000]
                    except Exception:
                        pass
                    break
            out.append({'path': f, 'kind': 'voicestudio_dir', 'name': 'VoiceStudio · ' + os.path.basename(f), 'text': txt, 'prio': 3})
    return out


def from_trilomo(data_dir, ep_root):
    out = []
    vroot = os.path.join(data_dir, 'voice')
    if os.path.isdir(vroot):
        for who in sorted(os.listdir(vroot)):
            d = os.path.join(vroot, who)
            if not os.path.isdir(d) or who.endswith(('.new', '.old')) or who == 'lumo':
                continue
            for f in os.listdir(d):
                if f.startswith('recording.') and f.lower().endswith(AUDIO):
                    out.append({'path': os.path.join(d, f), 'kind': 'recording', 'name': 'ضبط قبلی تو · ' + who, 'text': '', 'prio': 0})
    if os.path.isdir(ep_root or ''):
        for e in sorted(os.listdir(ep_root)):
            d = os.path.join(ep_root, e)
            if not os.path.isdir(d):
                continue
            meta = {}
            try:
                meta = json.load(open(os.path.join(d, 'voice_src.json'), encoding='utf-8'))
            except Exception:
                pass
            if meta.get('source') or re.search(r'voicestudio|voxcpm|eleven|tts', str(meta.get('name') or ''), re.I):
                continue                                    # made by a TTS
            for f in os.listdir(d):
                if f.startswith('voice_src.') and f.lower().endswith(AUDIO):
                    out.append({'path': os.path.join(d, f), 'kind': 'episode', 'name': 'صدای قسمت · ' + e, 'text': '', 'prio': 4,
                                'dur': meta.get('dur')})
    return out


def find(cfg, data_dir, ep_root, out_dir, env=None, use_api=True, ttl=120):
    """all candidates, best first: [{'path','kind','name','text','prio'}]"""
    key = json.dumps([data_dir, ep_root, bool(use_api), cfg.get('vs_url'), cfg.get('vs_voice_narrator')])
    if _CACHE['key'] == key and time.time() - _CACHE['t'] < ttl and all(os.path.isfile(c['path']) for c in _CACHE['out']):
        return list(_CACHE['out'])
    out = []
    if use_api:
        out += from_voicestudio(cfg, out_dir)
    out += from_disk_vs(env) + from_trilomo(data_dir, ep_root)
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: c['prio']):
        k = os.path.normcase(os.path.abspath(c['path']))
        if k in seen:
            continue
        seen.add(k); uniq.append(c)
    _CACHE.update(t=time.time(), key=key, out=uniq)
    return list(uniq)


def build_best(cands, build, progress=print, max_try=5):
    """try the candidates in order with build(cand) -> profile; the first that works wins.
    -> (profile, cand, errors[])"""
    errs = []
    for c in cands[:max_try]:
        progress('🔎 امتحان منبع صدا: ' + c['name'])
        try:
            return build(c), c, errs
        except Exception as e:
            errs.append([c['name'], str(e)[:120]])
    return None, None, errs
