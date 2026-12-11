"""Trilomo 1.3.2/1.3.3 — ready-made collections («کالکشن معروف 1/2/3» + «کالکشن افکت‌های صوتی معروف»).

A collection is a small JSON manifest in core/packs/ (names + YouTube ids + image URLs, no media inside the
release zip). "Install" downloads everything on the user's own PC into  library/<collection folder>/videos  and
/images, so the normal scanner indexes it and the folder name becomes a tag (= the library section).
Resumable: files already on disk are skipped, so pressing install again only fetches what is missing.
1.3.3: packs may also carry "sounds" (audio-only, saved as mp3 in  sounds/<sub>/ ) and every item a "use" note
that goes into the library notes, so the script matcher (lib_match full-text search) can find it.
"""
import json, os, re, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PACK_DIR = os.path.join(HERE, 'packs')
VID_EXT = ('.mp4', '.webm', '.mkv', '.mov', '.m4a', '.mp3')
IMG_EXT = ('.jpg', '.jpeg', '.png', '.gif', '.webp')
AUD_EXT = ('.mp3', '.m4a', '.opus', '.ogg', '.wav', '.webm')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'}


def safe_name(s, n=70):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(s or '')).strip(' .')
    return re.sub(r'\s+', ' ', s)[:n].strip(' .') or 'item'


def list_packs():
    out = []
    if os.path.isdir(PACK_DIR):
        for f in sorted(os.listdir(PACK_DIR)):
            if f.endswith('.json'):
                try:
                    p = json.load(open(os.path.join(PACK_DIR, f), encoding='utf-8'))
                    p['_file'] = f; out.append(p)
                except Exception as e:
                    print('pack load failed', f, e)
    return out


def get_pack(pid):
    return next((p for p in list_packs() if p.get('id') == pid), None)


def file_stem(i, item):
    return f'{i + 1:03d} {safe_name(item["name"])}'


def existing(folder, stem, exts):
    """a finished file for this entry already on disk? (yt-dlp names it '<stem> [id].mp4')"""
    if not os.path.isdir(folder):
        return ''
    for f in os.listdir(folder):
        if f.startswith(stem) and f.lower().endswith(exts) and not f.endswith(('.part', '.ytdl', '.tmp')):
            return os.path.join(folder, f)
    return ''


def sound_dir(root, it):
    return os.path.join(root, 'sounds', safe_name(it.get('sub') or 'misc', 30))


def pack_kind(pack):
    return 'sfx' if pack.get('sounds') and not pack.get('videos') and not pack.get('images') else 'meme'


def item_tags(base_tags, kind, it):
    return list(dict.fromkeys([t for t in list(base_tags) + [kind] + list(it.get('tags', [])) if t]))


class Installer:
    """one install job at a time; state is polled by the UI"""

    def __init__(self, lib_root, ytdl_run, ffmpeg='', nowin=0, on_file=None, on_done=None):
        self.lib_root = lib_root          # callable -> absolute library root
        self.ytdl_run = ytdl_run          # callable(args, timeout) -> (code, out, err, prog)
        self.ffmpeg = ffmpeg; self.nowin = nowin
        self.on_file = on_file            # callable(path, source_url, tags, note) after each new file
        self.on_done = on_done            # callable() once at the end (scan + index)
        self.lock = threading.Lock(); self.stop_flag = False
        self.state = {'running': False, 'pack': '', 'what': '', 'done': 0, 'total': 0, 'ok': 0, 'skip': 0, 'fail': 0,
                      'current': '', 'errors': [], 'started': 0, 'finished': 0}

    # ------------------------------------------------------------- status
    def status(self, pack):
        root = os.path.join(self.lib_root(), pack['folder'])
        vd, idir = os.path.join(root, 'videos'), os.path.join(root, 'images')
        have_v = sum(1 for i, it in enumerate(pack.get('videos', [])) if existing(vd, file_stem(i, it), VID_EXT))
        have_i = sum(1 for i, it in enumerate(pack.get('images', [])) if existing(idir, file_stem(i, it), IMG_EXT))
        have_s = sum(1 for i, it in enumerate(pack.get('sounds', [])) if existing(sound_dir(root, it), file_stem(i, it), AUD_EXT))
        return {'id': pack['id'], 'name': pack['name'], 'folder': pack['folder'], 'note_fa': pack.get('note_fa', ''),
                'videos': len(pack.get('videos', [])), 'images': len(pack.get('images', [])), 'sounds': len(pack.get('sounds', [])),
                'have_videos': have_v, 'have_images': have_i, 'have_sounds': have_s, 'path': root, 'kind': pack_kind(pack),
                'job': dict(self.state) if self.state.get('pack') == pack['id'] else None}

    # ------------------------------------------------------------- jobs
    def start(self, pack, what='all'):
        with self.lock:
            if self.state['running']:
                return False
            self.stop_flag = False
            self.state.update(running=True, pack=pack['id'], what=what, done=0, total=0, ok=0, skip=0, fail=0,
                              current='', errors=[], started=time.time(), finished=0)
        threading.Thread(target=self._run, args=(pack, what), daemon=True).start()
        return True

    def stop(self):
        self.stop_flag = True

    def _err(self, name, msg):
        self.state['fail'] += 1
        self.state['errors'] = (self.state['errors'] + [f'{name}: {str(msg)[:160]}'])[-30:]

    def _run(self, pack, what):
        root = os.path.join(self.lib_root(), pack['folder'])
        vids = list(enumerate(pack.get('videos', []))) if what in ('all', 'videos') else []
        imgs = list(enumerate(pack.get('images', []))) if what in ('all', 'images') else []
        snds = list(enumerate(pack.get('sounds', []))) if what in ('all', 'sounds') else []
        self.state['total'] = len(vids) + len(imgs) + len(snds)
        base_tags = list(pack.get('tags', []))
        try:
            if imgs:  # small + fast first, so the section fills up right away
                d = os.path.join(root, 'images'); os.makedirs(d, exist_ok=True)
                with ThreadPoolExecutor(6) as ex:
                    list(ex.map(lambda a: self._image(d, a[0], a[1], base_tags), imgs))
            if vids and not self.stop_flag:
                d = os.path.join(root, 'videos'); os.makedirs(d, exist_ok=True)
                self._video(d, vids[0][0], vids[0][1], base_tags)  # alone first: yt-dlp may fetch its own updater/Deno once
                with ThreadPoolExecutor(3) as ex:
                    list(ex.map(lambda a: self._video(d, a[0], a[1], base_tags), vids[1:]))
            if snds and not self.stop_flag:
                self._sound(root, snds[0][0], snds[0][1], base_tags)
                with ThreadPoolExecutor(3) as ex:
                    list(ex.map(lambda a: self._sound(root, a[0], a[1], base_tags), snds[1:]))
        except Exception as e:
            self._err('install', e)
        finally:
            self.state.update(running=False, current='', finished=time.time(), stopped=self.stop_flag)
            if self.on_done:
                try:
                    self.on_done()
                except Exception as e:
                    print('pack on_done', e)

    def _notify(self, fp, url, tags, it):
        if not self.on_file:
            return
        try:
            self.on_file(fp, url, tags, it.get('use', ''))
        except TypeError:  # older callback without the note argument
            self.on_file(fp, url, tags)

    def _tick(self, kind):
        self.state[kind] += 1; self.state['done'] += 1

    def _image(self, d, i, it, base_tags):
        if self.stop_flag:
            return
        stem = file_stem(i, it)
        if existing(d, stem, IMG_EXT):
            return self._tick('skip')
        self.state['current'] = it['name']
        ext = os.path.splitext(it['url'].split('?')[0])[1].lower()
        ext = ext if ext in IMG_EXT else '.jpg'
        fp = os.path.join(d, stem + ext); tmp = fp + '.tmp'
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(it['url'], headers=UA), timeout=40) as r, open(tmp, 'wb') as f:
                    f.write(r.read())
                if os.path.getsize(tmp) < 800:
                    raise RuntimeError('file too small')
                os.replace(tmp, fp)
                self._notify(fp, it['url'], item_tags(base_tags, 'image', it), it)
                return self._tick('ok')
            except Exception as e:
                last = e; time.sleep(1.5 * (attempt + 1))
        try:
            os.path.exists(tmp) and os.remove(tmp)
        except OSError:
            pass
        self._err(it['name'], last); self.state['done'] += 1

    def _video(self, d, i, it, base_tags):
        if self.stop_flag:
            return
        stem = file_stem(i, it)
        if existing(d, stem, VID_EXT):
            return self._tick('skip')
        self.state['current'] = it['name']
        out_tpl = os.path.join(d, stem.replace('%', '%%') + ' [%(id)s].%(ext)s')
        base = ['--no-playlist', '-f', 'bv*[height<=1080]+ba/b[height<=1080]/b', '--merge-output-format', 'mp4',
                '-o', out_tpl, '--print', 'after_move:filepath', '--no-warnings', '--no-progress']
        if self.ffmpeg and os.path.isabs(str(self.ffmpeg)):
            base += ['--ffmpeg-location', os.path.dirname(self.ffmpeg)]
        if it.get('start') or it.get('end'):
            base += ['--download-sections', f'*{it.get("start") or 0}-{it.get("end") or "inf"}', '--force-keyframes-at-cuts']
        # 1) the exact video picked when the collection was built  2) if it is gone: a fresh search for a short clip
        tries = [it['url']]
        if it.get('query'):
            tries.append(f'ytsearch1:{it["query"]}')
        why = ''
        for n, url in enumerate(tries):
            if self.stop_flag:
                return
            args = list(base)
            if url.startswith('ytsearch'):
                args += ['--match-filter', 'duration<=120']
            try:
                code, out, err, _ = self.ytdl_run(args + [url], 600)
            except Exception as e:
                code, out, err = 1, '', str(e)
            fp = next((l.strip() for l in reversed((out or '').splitlines()) if l.strip() and os.path.exists(l.strip())), '') \
                or existing(d, stem, VID_EXT)
            if fp:
                self._notify(fp, it['url'] if n == 0 else url, item_tags(base_tags, 'video', it), it)
                return self._tick('ok')
            why = (err or out or f'exit {code}').strip().splitlines()[-1:] or ['failed']
            why = why[0]
        self._err(it['name'], why); self.state['done'] += 1

    def _sound(self, root, i, it, base_tags):
        """audio only (mp3), cut to the short useful part; if the picked video is gone: a fresh short search"""
        if self.stop_flag:
            return
        d = sound_dir(root, it); os.makedirs(d, exist_ok=True)
        stem = file_stem(i, it)
        if existing(d, stem, AUD_EXT):
            return self._tick('skip')
        self.state['current'] = it['name']
        out_tpl = os.path.join(d, stem.replace('%', '%%') + ' [%(id)s].%(ext)s')
        base = ['--no-playlist', '-f', 'ba/b', '-x', '--audio-format', 'mp3', '--audio-quality', '4',
                '-o', out_tpl, '--print', 'after_move:filepath', '--no-warnings', '--no-progress']
        if self.ffmpeg and os.path.isabs(str(self.ffmpeg)):
            base += ['--ffmpeg-location', os.path.dirname(self.ffmpeg)]
        if it.get('start') or it.get('end'):
            base += ['--download-sections', f'*{it.get("start") or 0}-{it.get("end") or "inf"}']
        tries = [it['url']] + ([f'ytsearch1:{it["query"]}'] if it.get('query') else [])
        why = ''
        for n, url in enumerate(tries):
            if self.stop_flag:
                return
            args = list(base) + (['--match-filter', 'duration<=60'] if url.startswith('ytsearch') else [])
            try:
                code, out, err, _ = self.ytdl_run(args + [url], 300)
            except Exception as e:
                code, out, err = 1, '', str(e)
            fp = next((l.strip() for l in reversed((out or '').splitlines()) if l.strip() and os.path.exists(l.strip())), '') \
                or existing(d, stem, AUD_EXT)
            if fp:
                self._notify(fp, it['url'] if n == 0 else url, item_tags(base_tags, 'audio', it), it)
                return self._tick('ok')
            why = ((err or out or f'exit {code}').strip().splitlines()[-1:] or ['failed'])[0]
        self._err(it['name'], why); self.state['done'] += 1
