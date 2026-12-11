"""1.4.5 🟣 GapGPT image robot against a FAKE gapgpt.ir (built from the user's screenshots) in real Chromium over CDP.

Checks:
  1. the model is opened through «لیست مدل‌ها» -> «تولید تصویر» -> card «انتخاب» (also behind «نمایش بیشتر»)
  2. one prompt at a time; GapGPT's own reading in the box is replaced by the ORIGINAL prompt (+ the site's --flags, --ar forced)
  3. the reference sheet goes into «تصاویر مرجع» for the shots that use it
  4. the picture is taken at the highest quality (the viewer's ⬇ file beats the small thumbnail)
  5. review in a GapGPT chat: a bad score -> exactly one more picture, the better one is picked; review OFF -> no chat
  6. green plate saved with the Flow naming, loops become 🎬 manual (no picture made)
Run: python3 tests/tgapimg.py
"""
import os, sys, io, re, json, time, shutil, socket, tempfile, threading, subprocess, glob, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'core'), ROOT]
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import flowbot as FB
import gapimg as GI

fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m, flush=True)
    if not c:
        fails.append(m)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


S = {'gens': [], 'sends': [], 'reviews': [], 'refs': [], 'imgs': {}, 'n': 0, 'downloads': 0, 'review_bad': set()}
LK = threading.Lock()


def make_png(prompt, w, h):
    rng = np.random.default_rng(abs(hash(prompt)) % (2 ** 32))
    if 'chroma' in prompt.lower() or 'green screen' in prompt.lower():
        a = np.zeros((h, w, 3), np.uint8); a[:] = (0, 177, 64)
        im = Image.fromarray(a); d = ImageDraw.Draw(im)
        d.ellipse((w * 0.3, h * 0.3, w * 0.7, h * 0.7), fill=(230, 120, 40))
    else:
        a = (rng.random((h // 8, w // 8, 3)) * 255).astype(np.uint8)
        im = Image.fromarray(a).resize((w, h), Image.NEAREST)
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()


SIDE = '''<button id=sidetg aria-label="" style="position:fixed;right:8px;top:8px;width:32px;height:32px"><span class=ic>dock_to_left</span></button>
<button style="position:fixed;right:48px;top:8px;width:32px;height:32px"><span class=ic>search</span></button>
<aside id=side style="position:fixed;right:0;top:48px;width:230px;height:100vh;background:#f4f4f4;display:none">
<div>گفت‌وگو جدید</div><a href="/models"><span class=ic>apps</span> لیست مدل‌ها</a><div>دستیار</div><div>تولید تصویر</div><div>تولید ویدئو</div>
<div>Photorealistic Touris…</div><div>ارتقای اشتراک</div></aside>
<script>(()=>{const sd=document.getElementById('side');if(localStorage.side==='1')sd.style.display='';
document.getElementById('sidetg').onclick=()=>{const o=sd.style.display==='none';sd.style.display=o?'':'none';localStorage.side=o?'1':'0'}})()</script>'''
CSS = '''<style>body{margin:0;font:14px sans-serif;direction:rtl;background:#fff}main{margin-right:240px;padding:10px}
.card{display:inline-block;width:200px;height:120px;border:1px solid #ccc;margin:6px;vertical-align:top}
.msg{margin:8px;padding:6px;background:#eee}.res img{width:240px}#viewer{position:fixed;inset:0;background:#000c;z-index:9}
#viewer img{height:500px}.ic{font-family:monospace}</style>'''
HOME = '<!doctype html><meta charset=utf-8><title>GapGPT</title>' + CSS + '<body>' + SIDE + '''<main><div>سلام! چطور می‌تونم کمکت کنم؟</div>
<textarea placeholder="سوال خود را بپرسید..."></textarea></main>'''
IMGM = ['GPT Image 2.6', 'GPT Image 2.5', 'Nano Banana Pro', 'Qwen Image 2.1']
MORE = ['GPT Image 2', 'Nano Banana 2.1']
CHATM = ['GapGPT 6.2', 'Gemini', 'Claude']
MODELS = '<!doctype html><meta charset=utf-8><title>models</title>' + CSS + '<body>' + SIDE + '''<main>
<div><button id=t1>گفت‌وگو</button><button id=t2>تولید تصویر</button><button>تولید ویدیو</button></div><div id=cards></div>
<button id=more style="display:none">نمایش بیشتر</button></main>
<script>
const IMG=%s, MORE=%s, CHAT=%s; let tab='chat', more=false;
function draw(){const L=tab=='img'?(more?IMG.concat(MORE):IMG):CHAT;
 cards.innerHTML=L.map(m=>`<div class=card><div><b>${m}</b></div><div>توضیح مدل</div><span>پلاس</span><button class=sel data-m="${m}">انتخاب</button></div>`).join('');
 more_.style.display=(tab=='img'&&!more)?'':'none';
 document.querySelectorAll('.sel').forEach(b=>b.onclick=()=>location.href='/chat?m='+encodeURIComponent(b.dataset.m)+'&kind='+tab);}
const more_=document.getElementById('more'); more_.onclick=()=>{more=true;draw()};
t1.onclick=()=>{tab='chat';draw()}; t2.onclick=()=>{tab='img';draw()}; draw();
</script>''' % (json.dumps(IMGM), json.dumps(MORE), json.dumps(CHATM))
CHAT = '<!doctype html><meta charset=utf-8><title>chat</title>' + CSS + '<body>' + SIDE + r'''<main>
<div id=hdr><span class=ic>expand_more</span> <span id=mn></span></div><div id=empty>این مدل مخصوص تولید تصاویر است</div><div>استفاده ۵ واحد از محدودیت پیام</div>
<div id=msgs></div>
<div id=comp><div id=atts></div><button id=plus><span class=ic>add</span></button><input type=file id=fi multiple style="display:none">
<textarea id=ta placeholder="سوال خود را بپرسید..."></textarea><button id=mic><span class=ic>mic</span></button><button id=snd><span class=ic>arrow_upward</span></button></div>
</main>
<script>
const q=new URLSearchParams(location.search), M=q.get('m'), KIND=q.get('kind'); let CID=q.get('cid')||''; mn.textContent=M;
let atts=[];
plus.onclick=()=>fi.click();
fi.onchange=async()=>{for(const f of fi.files){atts.push(f.name);const im=document.createElement('img');im.src=URL.createObjectURL(f);im.style.width='30px';atts_.appendChild(im)}fi.value=''};
const atts_=document.getElementById('atts');
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
async function send(){const t=ta.value.trim(); if(!t) return; ta.value=''; empty.style.display='none';
  const u=document.createElement('div'); u.className='msg'; u.textContent=t; msgs.appendChild(u);
  const r=await fetch('/api/send',{method:'POST',body:JSON.stringify({m:M,kind:KIND,text:t,atts})}); const j=await r.json(); atts=[]; atts_.innerHTML='';
  CID=j.cid; history.replaceState(null,'',location.pathname+'?m='+encodeURIComponent(M)+'&kind='+KIND+'&cid='+CID);
  setTimeout(()=>answer(t,j),1200)}
function answer(t,j){const a=document.createElement('div'); a.className='msg';
  if(KIND!='img'){a.textContent=j.reply; msgs.appendChild(a); return}
  a.innerHTML=`<div>${M}</div><div class=rd><div><span>تصاویر مرجع</span> <button class=radd><span class=ic>add</span></button><input type=file class=rfi multiple style="display:none"><span class=rims></span></div>
   <textarea class=rta rows=6 cols=60></textarea><div><a href="#">How to use advanced prompt?</a></div><button class=go>تولید تصویر</button>
   <span class=ic>thumb_up</span><span class=ic>thumb_down</span></div>`;
  msgs.appendChild(a);
  const rta=a.querySelector('.rta'); rta.value=j.interp; const rfi=a.querySelector('.rfi'), rims=a.querySelector('.rims'); let refs=[];
  a.querySelector('.radd').onclick=()=>rfi.click();
  rfi.onchange=()=>{for(const f of rfi.files){refs.push(f.name);const im=document.createElement('img');im.src=URL.createObjectURL(f);im.style.width='30px';rims.appendChild(im)}rfi.value=''};
  a.querySelector('.go').onclick=async()=>{const r=await fetch('/api/gen',{method:'POST',body:JSON.stringify({m:M,text:rta.value,refs,cid:CID})});const g=await r.json();
    showGen(g.id,g.left*1000,rta.value)}}
function showGen(id,left,cap){const d=document.createElement('div');d.className='msg res';msgs.appendChild(d);const t1=Date.now()+left;
  const tick=()=>{const rest=t1-Date.now();if(rest>0){const pc=Math.min(99,Math.round(100-rest/Math.max(left,1)*100));
      d.innerHTML=`<div>در حال تولید تصویر… ${pc}%</div><img src="/img/${id}_p.png?k=${Math.floor(rest/3000)}" style="filter:blur(8px)">`;setTimeout(tick,1000);return}
    d.innerHTML=`<img src="/img/${id}_s.png"><div><button>ویرایش</button><span class=ic>share</span></div><div>${esc((cap||'').slice(0,60))}</div>`;
    d.querySelector('img').onclick=()=>view(id)};tick()}
if(CID){fetch('/api/chat?cid='+CID).then(r=>r.json()).then(c=>{empty.style.display='none';(c.gens||[]).forEach(g=>showGen(g.id,g.left*1000,g.text))})}
function view(id){const v=document.createElement('div'); v.id='viewer';
  v.innerHTML=`<div><button class=x><span class=ic>close</span></button><button>اشتراک</button><button class=dl><span class=ic>download</span></button><span>52%</span><span>تصویر</span></div>
  <img src="/img/${id}_s.png"><div><button>نشانه‌گذاری</button><button>نظر</button><button>حذف پس‌زمینه</button><button>پاک کردن</button><button>تغییر اندازه</button></div>`;
  document.body.appendChild(v); v.querySelector('.x').onclick=()=>v.remove();
  v.querySelector('.dl').onclick=()=>{fetch('/api/dl',{method:'POST'});const a=document.createElement('a');a.href='/img/'+id+'.png?dl=1';a.download='gapgpt_'+id+'.png';document.body.appendChild(a);a.click();a.remove()}}
ta.addEventListener('keydown',e=>{if(e.key=='Enter'&&!e.shiftKey){e.preventDefault();send()}});
snd.onclick=send;
</script>'''


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _out(self, code, body, ct='text/html; charset=utf-8', extra=None):
        b = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/':
            return self._out(200, HOME)
        if u.path == '/models':
            return self._out(200, MODELS)
        if u.path == '/chat':
            return self._out(200, CHAT)
        if u.path == '/api/chat':
            cid = urllib.parse.parse_qs(u.query).get('cid', [''])[0]
            gs = [{'id': g['id'], 'left': max(0, g['ready'] - time.time()), 'text': g['text']} for g in S['gens'] if g.get('cid') == cid]
            return self._out(200, json.dumps({'gens': gs}), 'application/json')
        m = re.match(r'^/img/(\d+)(_s|_p)?\.png$', u.path)
        if m:
            big = S['imgs'].get(m.group(1))
            if not big:
                return self._out(404, 'no')
            if m.group(2) == '_p':
                im = Image.open(io.BytesIO(big)).resize((512, 918)).filter(ImageFilter.GaussianBlur(12)); b = io.BytesIO(); im.save(b, 'PNG')
                return self._out(200, b.getvalue(), 'image/png')
            if m.group(2):
                im = Image.open(io.BytesIO(big)); im = im.resize((im.size[0] // 2, im.size[1] // 2)); b = io.BytesIO(); im.save(b, 'PNG')
                return self._out(200, b.getvalue(), 'image/png')
            return self._out(200, big, 'image/png', {'Content-Disposition': 'attachment; filename="gapgpt_%s.png"' % m.group(1)} if 'dl=1' in (u.query or '') else None)
        return self._out(404, 'no')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); j = json.loads(self.rfile.read(n) or b'{}')
        if self.path == '/api/send':
            with LK:
                S['sends'].append(j); S['cid'] = S.get('cid', 0) + 1; cid = str(S['cid'])
            if j['kind'] == 'img':
                t = j['text'].replace('9:16', '').strip()
                interp = 'An imaginative rendering: ' + t[:80] + '... cinematic --ar 9:16 --q 2'
                return self._out(200, json.dumps({'interp': interp, 'cid': cid}), 'application/json')
            # review chat
            with LK:
                S['reviews'].append(j)
                k = len(S['reviews'])
            bad = any(x in j['text'] for x in S['review_bad'])
            if bad:
                S['review_bad'] = {x for x in S['review_bad'] if x not in j['text']}   # only the first look is bad
                rep = 'Here is my check: {"match": 2, "prompt": 3, "clean": 6, "screen": 10, "redo": true, "issue_fa": "شخصیت فرق دارد"}'
            else:
                rep = 'Here is my check: {"match": 8, "prompt": 9, "clean": 8, "screen": 9, "redo": false, "issue_fa": ""} (#%d)' % k
            return self._out(200, json.dumps({'reply': rep, 'cid': cid}), 'application/json')
        if self.path == '/api/gen':
            with LK:
                S['n'] += 1; gid = str(S['n'])
                wait = 40 if 'VERYSLOW' in j['text'] else 15 if 'SLOWGEN' in j['text'] else 2.5
                S['gens'].append({**j, 'id': gid, 'ready': time.time() + wait})
                S['imgs'][gid] = make_png(j['text'] + gid, 768, 1376)
            return self._out(200, json.dumps({'id': gid, 'left': wait}), 'application/json')
        if self.path == '/api/dl':
            S['downloads'] += 1
            return self._out(200, '{}', 'application/json')
        return self._out(404, 'no')


class FakeGW:
    def __init__(self, port):
        self.port = port; self.st = {'visible': False}; self._img_chats = set(); self.gap = None; self.touched = 0

    def playwright_ok(self):
        return True

    def has_profile(self):
        return True

    def alive(self):
        return True

    def chrome_path(self):
        return '/x/chrome'

    def _launch(self, v):
        return True

    def _touch(self):
        self.touched += 1

    def login(self):
        pass


def run_job(bot, prompts, title):
    job = bot.start(title, prompts, tabs=1, extras=False, engine='gapgpt')
    t0 = time.time()
    while bot._thread.is_alive() and time.time() - t0 < 400:
        time.sleep(0.5)
    return job, time.time() - t0


def main():
    tmp = tempfile.mkdtemp(prefix='tgapimg_')
    web = free_port(); cdp = free_port()
    srv = ThreadingHTTPServer(('127.0.0.1', web), H); srv.handle_error = lambda *a: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    chrome = sorted(glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome')))
    if not chrome:
        print('SKIP: no playwright chromium'); return 0
    proc = subprocess.Popen([chrome[-1], '--headless=new', f'--remote-debugging-port={cdp}', f'--user-data-dir={tmp}/prof', '--no-sandbox',
                             '--no-first-run', '--disable-gpu', '--window-size=1400,900', '--disable-dev-shm-usage', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    logs = []
    cfg = {'img_engine': 'gapgpt', 'up_on': False, 'gapimg_base': f'http://127.0.0.1:{web}', 'gapimg_model': 'Nano Banana 2.1', 'gapimg_review': True,
           'gapimg_redo_max': 1, 'gapimg_review_model': 'Gemini 4 Neon', 'gapimg_pause': 0.2, 'gapimg_timeout': 25, 'flow_face_lock': False, 'loop_cap': 0}
    try:
        for _ in range(50):
            try:
                import urllib.request
                urllib.request.urlopen(f'http://127.0.0.1:{cdp}/json/version', timeout=1); break
            except Exception:
                time.sleep(0.2)
        bot = FB.FlowBot(cfg, os.path.join(tmp, 'data'), lambda: os.path.join(tmp, 'lib'), log=lambda m: (logs.append(time.strftime('%M:%S ') + m), os.environ.get('TGI_V') and print(time.strftime('%M:%S ') + m, flush=True)))
        bot.gapweb = FakeGW(cdp)
        bot.img_review = None
        S['review_bad'] = {'REDOME'}
        prompts = [
            {'label': '00', 'kind': 'ref', 'prompt': 'CHARSHEET character turnaround sheet of a small orange fox character, front side and back views, plain studio backdrop, 9:16'},
            {'label': '1', 'refs': ['00'], 'prompt': 'REFSHOT SLOWGEN the orange fox waves from a hot air balloon basket high above patchwork farm fields --ar 9:16'},
            {'label': '2', 'prompt': 'REDOME a fox reads a newspaper on a park bench under falling autumn leaves, golden hour, shallow depth of field'},
            {'label': '3', 'prompt': 'VERYSLOW a fox paddles a red canoe across a misty mountain lake at dawn, reflections, volumetric fog'},
            {'label': 'G1', 'kind': 'green', 'name': 'green_gen', 'screen': 'green', 'prompt': 'chroma key plate of the orange fox standing alone, flat solid green screen fills the frame'},
            {'label': 'L1', 'kind': 'loop', 'prompt': 'slow loop of leaves', 'video': 'camera slowly pushes in'},
        ]
        job, el = run_job(bot, prompts, 'Fox gap')
        st = {i['label']: i for i in job['items']}
        print('   took %.0fs | %s' % (el, bot.st.get('msg_fa')), flush=True)
        for i in job['items']:
            print('   ', i['label'], i['status'], i.get('files'), i.get('err', '')[:80], (i.get('qc') or {}).get('best'), flush=True)
        ok(all(st[x]['status'] == 'done' for x in ('00', '1', '2', '3', 'G1')), 'all five pictures made with GapGPT')
        ok(any('folded side menu was opened' in l for l in logs), 'the folded side menu was opened by the robot (panel icon)')
        ok(not any('LIMIT' in l or 'GAPERR' in l for l in logs), 'the fixed hint «استفاده ۵ واحد از محدودیت پیام» / «ارتقای اشتراک» is not taken as an error')
        g1s = [g for g in S['gens'] if 'SLOWGEN' in g['text']]
        ok(len(g1s) == 1 and len(st['1']['files']) == 1, 'slow picture (15 s with % and a blurry preview) waited for: sent once, the blurry preview not taken')
        p1 = os.path.join(job['out'], st['1']['files'][0]); a1 = np.asarray(Image.open(p1).convert('L'), float)
        ok(Image.open(p1).size == (768, 1376) and a1.std() > 30, f'the finished picture was saved, not the preview ({Image.open(p1).size}, contrast {a1.std():.0f})')
        g3s = [g for g in S['gens'] if 'VERYSLOW' in g['text']]
        ok(len(g3s) == 1 and len(st['3']['files']) == 1 and any('earlier chat was there' in l for l in logs),
           f'longer than the wait: the chat was kept and looked into again - taken, not sent again ({len(g3s)} sent)')
        ok(st.get('L1', {}).get('status') == 'manual' and not st['L1'].get('files'), 'loop became 🎬 manual (no picture)')
        imgsends = [s for s in S['sends'] if s['kind'] == 'img']
        ok(len(S['gens']) == 6 and len(imgsends) == 6, f"one prompt per picture: {len(imgsends)} sent, {len(S['gens'])} made (5 + 1 redo)")
        ok(all(s['m'] == 'Nano Banana 2.1' for s in imgsends), 'the chosen model was found behind «نمایش بیشتر» and used')
        g1 = next(g for g in S['gens'] if 'REFSHOT' in g['text'])
        ok(not g1['text'].startswith('An imaginative') and 'hot air balloon basket' in g1['text'], 'GapGPT\'s reading was replaced by the original prompt')
        ok(g1['text'].count('--ar') == 1 and '--ar 9:16' in g1['text'] and '--q 2' in g1['text'], f"site flags kept, --ar once: …{g1['text'][-60:]}")
        ok(len(g1['refs']) == 1, f"the character sheet went into «تصاویر مرجع» ({g1['refs']})")
        ok(all(not g['refs'] for g in S['gens'] if 'REFSHOT' not in g['text']), 'no reference for shots without one')
        p0 = os.path.join(job['out'], st['00']['files'][0])
        w = Image.open(p0).size[0]
        ok(w == 768, f'the full-size file was kept, not the half-size thumbnail ({w}px)')
        ok(S['downloads'] >= 5, f"the viewer ⬇ was used ({S['downloads']})")
        ok(len(st['2']['files']) == 2 and st['2'].get('pick') == st['2']['files'][1], f"bad review -> exactly one more picture, the better one picked {st['2'].get('files')} {st['2'].get('pick')}")
        ok(len(st['1']['files']) == 1 and (st['1'].get('qc') or {}).get('best') == st['1']['files'][0], 'good review -> no extra picture')
        ok(st['G1']['files'][0].startswith('green_gen_01a.') and st['00']['files'][0].startswith('shot_00a.'), f"Flow naming {st['G1']['files']} {st['00']['files']}")
        ok(len(S['reviews']) == 6 and all(r['m'] == 'Gemini' for r in S['reviews']), f"review in the «Gemini» card (asked for «Gemini 4 Neon») for each picture ({len(S['reviews'])})")
        ok(all(len(r['atts']) >= 1 for r in S['reviews']), 'the picture was attached to the review')
        gs = bot.state().get('gapimg') or {}
        ok(gs.get('model') == 'Nano Banana 2.1' and gs.get('review') is True, 'state() carries the 🟣 settings')
        ok('GapGPT' in (bot.st.get('msg_fa') or '') and '🎬' in (bot.st.get('msg_fa') or ''), 'finish message counts GapGPT + the manual videos')
        ok(bot.gapweb.touched > 0, 'the robot Chrome is kept awake during the job')
        # ---- review OFF
        bot.cfg['gapimg_review'] = False
        nr, ng = len(S['reviews']), len(S['gens'])
        S['review_bad'] = {'REDOME'}
        job2, _ = run_job(bot, [{'label': '1', 'prompt': 'REDOME a fox reads a map on a mountain top at sunrise, wide shot'}], 'Fox off')
        ok(job2['items'][0]['status'] == 'done' and len(S['gens']) == ng + 1 and len(S['reviews']) == nr, 'review OFF: one picture, no review chat')
        # ---- retry with GapGPT after errors
        it = job2['items'][0]; it['status'] = 'error'
        bot.retry_failed(job2['id'], 'gapgpt')
        t0 = time.time()
        while bot._thread.is_alive() and time.time() - t0 < 200:
            time.sleep(0.5)
        ok(job2['items'][0]['status'] == 'done' and len(job2['items'][0]['files']) == 2, f"🔁 with GapGPT keeps the old picture and adds one {job2['items'][0]['files']}")
        envs = [{'label': 'E%d' % k, 'kind': 'ref', 'prompt': 'place %d' % k, 'name': 'P%d' % k} for k in range(1, 6)]
        shots = [{'label': str(k), 'refs': ['00', r], 'key': k == 10, 'prompt': 'x'} for k, r in enumerate(['E1'] * 4 + ['E3'] * 2 + ['E4'] + ['E5'] * 2 + ['E2'], 1)]
        L = FB.loop_items(envs + shots, 5)
        ok([x['label'] for x in L] == ['LE2', 'LE1', 'LE3'], f"loops only for places in 4+ shots or in a key shot, filled to 3 by use: {[x['label'] for x in L]}")
        ok('5-8 second' in L[0]['prompt'] and L[0]['key'] is True, 'loop prompt asks for a 5-8 s seamless loop')
        many = [{'label': str(k), 'refs': ['E%d' % (k % 5 + 1)], 'prompt': 'x'} for k in range(1, 31)]
        ok(len(FB.loop_items(envs + many, 5)) == 5 and len(FB.loop_items(envs + many, 3)) == 3, 'never more than the cap (default 5)')
        c1 = GI.compose('a cat --ar 1:1', {'ar': '1:1', 'q': '2'}, '9:16')
        ok(c1.startswith('a cat --') and c1.count('--ar') == 1 and '--ar 9:16' in c1 and '--q 2' in c1 and GI.compose('x', {}, '16:9').endswith('--ar 16:9'), 'compose: flags kept, aspect forced')
    finally:
        try:
            proc.terminate(); proc.wait(5)
        except Exception:
            pass
        srv.shutdown()
        if fails:
            print('\n'.join(logs[-80:]))
        if not os.environ.get('TGI_KEEP'):
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print('kept', tmp)
    print(f'\n{"ALL OK" if not fails else str(len(fails)) + " FAIL"}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
