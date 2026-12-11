"""Builds core/packs/famous_1.json for «کالکشن معروف 1».
Videos: each search query is resolved ONCE to a concrete YouTube id (short clip preferred); the app falls back to
the search query on the user's PC if that id ever disappears. Images: imgflip's all-time top meme templates.
Run:  python3 tools/build_pack_famous1.py   (needs yt-dlp + network)"""
import json, os, re, subprocess, sys, time, html, urllib.request
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pack_famous1_src import VIDEOS
OUT = os.path.join(HERE, '..', 'core', 'packs', 'famous_1.json')
N_VID, N_IMG = 200, 200
GENERIC = {'meme', 'green', 'screen', 'video', 'sound', 'effect', 'that', 'this', 'with', 'your', 'youre', 'dont', 'cant', 'walking', 'original'}
BAD_WORDS = ("making of", 'compilation', 'top 10', 'top 20', 'top 50', 'best of', 'hour', '1 hour', '10 hours', 'mix', 'reaction to', 'explained')
SKIP_IMG = {'Blank White Template', 'Black background', 'Blank Transparent Square', 'Kill Yourself Guy', 'elmo cocaine',
            '5 black guys and blonde', 'Megamind no bitches', 'George Bush 9/11', 'woman yelling at cat', 'drowning kid in the pool',
            'Bernie Sanders Once Again Asking', 'I am once again asking', 'Success Kid Original', 'Drake No/Yes', 'Drake Blank',
            'Oprah You Get A Car Everybody Gets A Car', 'Captain Phillips - I\'m The Captain Now', 'death knocking at the door',
            'Grim Reaper Knocking Door', 'Blank Starter Pack', 'For the better right blank', 'patrick to do list actually blank',
            'Black guy hiding behind tree', 'Homer Simpson\'s Back Fat', 'Hold fart', 'Kevin Hart', 'Donald Trump', 'Trump Bill Signing'}


def search(q, n=8):
    r = subprocess.run([sys.executable, '-m', 'yt_dlp', '--no-warnings', '--flat-playlist', '--print',
                        '%(id)s\t%(duration)s\t%(title)s', f'ytsearch{n}:{q}'], capture_output=True, text=True, timeout=90)
    out = []
    for l in r.stdout.splitlines():
        p = l.split('\t', 2)
        if len(p) == 3 and re.fullmatch(r'[\w-]{11}', p[0]):
            try:
                d = float(p[1])
            except ValueError:
                d = 0
            out.append((p[0], d, p[2]))
    return out


def pick(row):
    name, q, tags = row
    for attempt in range(2):
        try:
            res = search(q)
            break
        except Exception:
            res = []; time.sleep(2)
    keys = [w for w in re.findall(r'[a-z0-9]+', name.lower()) if len(w) >= 4 and w not in GENERIC]
    hit = lambda title: not keys or any(k in re.sub(r'[^a-z0-9]', '', title.lower()) for k in keys)
    good = [r for r in res if 1 <= r[1] <= 75 and not any(b in r[2].lower() for b in BAD_WORDS) and hit(r[2])]
    if not good:
        good = [r for r in res if 1 <= r[1] <= 75 and not any(b in r[2].lower() for b in BAD_WORDS)]
    if not good:
        good = [r for r in res if 1 <= r[1] <= 180 and not any(b in r[2].lower() for b in BAD_WORDS)]
    if not good:
        return None
    vid, dur, title = good[0]  # search order = relevance; first short one wins
    item = {'name': name, 'id': vid, 'url': f'https://www.youtube.com/watch?v={vid}', 'title': title, 'dur': round(dur),
            'query': q, 'tags': [t for t in tags.split(',') if t]}
    if dur > 75:
        item['end'] = 45  # long upload: keep the first 45 s only
    return item


def images():
    out, seen = [], set()
    for page in range(1, 9):
        req = urllib.request.Request(f'https://imgflip.com/memetemplates?sort=top-all-time&page={page}', headers={'User-Agent': 'Mozilla/5.0'})
        s = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace')
        for m in re.finditer(r'<img class="shadow"[^>]*alt="([^"]+?) Meme Template"[^>]*src="//i\.imgflip\.com/4/(\w+)\.(jpg|png|gif)"', s):
            name = html.unescape(m.group(1)).strip(); iid = m.group(2)
            if iid in seen or name in SKIP_IMG or name.lower() in {o['name'].lower() for o in out}:
                continue
            seen.add(iid); out.append({'name': name, 'url': f'https://i.imgflip.com/{iid}.{m.group(3)}', 'tags': ['template']})
        time.sleep(1)
    return [x for x in map(_fix_ext, out) if x][:N_IMG]


def _ok(url):
    try:
        urllib.request.urlopen(urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'Mozilla/5.0'}), timeout=20); return True
    except Exception:
        return False


def _fix_ext(x):
    """the template list shows a .jpg thumbnail; the full image may be .png/.gif"""
    base = x['url'].rsplit('.', 1)[0]
    for ext in (x['url'].rsplit('.', 1)[1], 'png', 'jpg', 'gif'):
        if _ok(f'{base}.{ext}'):
            return dict(x, url=f'{base}.{ext}')
    return None


if __name__ == '__main__':
    with ThreadPoolExecutor(8) as ex:
        vids = list(ex.map(pick, VIDEOS))
    miss = [VIDEOS[i][0] for i, v in enumerate(vids) if not v]
    vids = [v for v in vids if v]
    seen = set(); uniq = []
    for v in vids:
        if v['id'] not in seen:
            seen.add(v['id']); uniq.append(v)
    vids = uniq[:N_VID]
    imgs = images()
    pack = {'id': 'famous_1', 'name': 'کالکشن معروف 1', 'folder': 'کالکشن معروف 1', 'version': 1, 'built': time.strftime('%Y-%m-%d'),
            'tags': ['meme', 'famous1'], 'license': 'red',
            'note_fa': 'میم‌های معروف دارای کپی‌رایت‌اند (برچسب قرمز): فقط تکه‌ی کوتاه، با تغییر و تفسیر خودت استفاده کن.',
            'videos': vids, 'images': imgs}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(pack, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('videos', len(vids), 'images', len(imgs), 'missing', miss)
