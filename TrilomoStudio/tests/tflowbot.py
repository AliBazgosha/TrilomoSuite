"""1.4.2 Flow robot against a FAKE Flow site in real Chromium (over CDP, exactly like the user's robot Chrome).

Checks the user's five complaints:
  1. one project per job (2 tabs -> 1 project), remembered: a retry goes back into the same project (no new one)
  2. a generation that runs longer than flow_timeout but shows "NN%" is waited for: no refresh, no second send
  3. an image that Flow reports as failed but makes anyway is found (second look / before a re-send): sent only once
  4. a reference upload that hangs never holds the robot: skipped after flow_ref_timeout, the shot is still made
  5. 📥 manual drop, and 📦 export: green images (+ free 2K through the tile menu, never when it costs credits),
     transparent PNGs with the screen fully removed, loops, into <root>/<video folder>
Run: python3 tests/tflowbot.py      (needs playwright + its chromium)
"""
import asyncio
import os, sys, io, re, json, time, shutil, socket, tempfile, threading, subprocess, glob
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'core'), ROOT]
import numpy as np
from PIL import Image, ImageDraw
import flowbot as FB

fails = []


def ok(c, m):
    print(('PASS ' if c else 'FAIL ') + m, flush=True)
    if not c:
        fails.append(m)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


# ---------------------------------------------------------------- the fake Flow
S = {'projects': {}, 'newproj': 0, 'gens': {}, 'cost': False, 'eid': 0, 'deleted': 0, 'vopen': 0, 'vclose': 0, 'added': [], 'uploads': 0, 'refs': {}}
LOCK = threading.Lock()
HOME = '''<!doctype html><meta charset=utf-8><title>Flow</title><body>
<button id=np><span class="google-symbols">add_2</span> New project</button>
<script>np.onclick=async()=>{const r=await fetch('/api/newproj',{method:'POST'});const j=await r.json();location.href='/fx/tools/flow/project/'+j.id}</script>'''
PROJ = r'''<!doctype html><meta charset=utf-8><title>Flow project</title>
<style>body{margin:0;background:#000;color:#ddd;font:13px sans-serif}#side{position:fixed;left:0;top:0;width:150px;height:100vh}#main{margin:0 330px 0 160px}
.tile{display:inline-block;width:150px;height:266px;margin:4px;position:relative;vertical-align:top;background:#222}.tile img{width:150px;height:266px;object-fit:cover}
.pct{color:#fff;font:20px sans-serif;padding:20px}[role=menu]{position:fixed;top:40px;left:300px;background:#fff;border:1px solid #888;padding:6px;z-index:9}
[role=menuitem]{padding:6px 10px;cursor:pointer;color:#000}
#chat{position:fixed;right:0;top:0;width:320px;height:100vh;display:flex;flex-direction:column;background:#111}#msgs{flex:1;overflow:auto;padding:8px}
.ub{background:#333;margin:6px 0 6px 30px;padding:6px;border-radius:8px}.ub img{width:36px;height:36px;object-fit:cover}.ab{margin:6px 0}.ab img.res{width:118px;height:210px;object-fit:cover;margin:2px}
#composer{padding:6px;border-top:1px solid #333}.chip{display:inline-block;position:relative}.chip img{width:40px;height:40px;object-fit:cover}
#pick{position:fixed;top:100px;right:340px;width:620px;height:420px;background:#1b1b1b;z-index:8;display:flex}#pick .list{width:330px;overflow:auto;height:340px}
#pick .row{display:flex;gap:6px;align-items:center;padding:4px;cursor:pointer}#pick .row.on{background:#444}#pick .row img{width:40px;height:40px;object-fit:cover}
#pick .pv img{width:200px;height:356px;object-fit:cover}
#view{position:fixed;inset:0;background:#000;z-index:20;color:#fff}#view .bar{display:flex;gap:8px;padding:10px}#view img.big{height:420px;display:block;margin:0 auto}
.pop{position:fixed;top:60px;right:60px;background:#222;color:#fff;padding:8px;z-index:30;width:150px}.pop .row{padding:6px;cursor:pointer}.pop .off{opacity:.35}</style>
<body><div id=side><div>All media</div><div>Images</div><div>Characters</div><div>Scenes</div><div>Uploads</div><div>Trash</div></div>
<div id=main><input placeholder="" aria-label="search media"><div id=grid></div></div>
<div id=chat><div><span class="google-symbols">auto_awesome</span> Fox conversation</div><div id=msgs></div>
<div id=composer><div class=chips></div><textarea id=pr aria-label="prompt" placeholder="What do you want to create?" rows=3 cols=34></textarea>
<button aria-haspopup="dialog" id=add><span class="google-symbols">add_2</span></button><button id=go><span class="google-symbols">arrow_forward</span></button><button id=cfg><span class="google-symbols">settings</span></button></div></div>
<div id=alert role=alert></div>
<div id=pick style="display:none"><div><button>All</button><button>Images</button><button id=up><span class="google-symbols">upload</span> Upload media</button></div>
<div><input placeholder="Search assets" id=sq><div class=list></div></div><div class=pv><div class=pvi></div><button id=addp disabled>Add to prompt</button></div><input type=file id=fi style="display:none"></div>
<script>
const P=location.pathname.split('/').pop();let last='',L=[],sel=null;const esc=t=>t.replace(/[<>&"]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]));
const title=e=>'Fox scene asset '+e.id;  // Flow names every picture itself (never the prompt, never the file name)
function rows(){const q=sq.value.trim().toLowerCase();const A=L.filter(e=>e.src&&(!q||title(e).toLowerCase().includes(q))).slice().reverse();
  if(window.HIDE_ASSETS){pick.querySelector('.list').innerHTML='';return}
  pick.querySelector('.list').innerHTML=A.map(e=>`<div class="row${sel==e.id?' on':''}" data-e="${e.id}"><img src="${e.src}"><div><div>${title(e)}</div><small>Image</small></div></div>`).join('')}
async function poll(){try{const r=await fetch('/api/list?p='+P);L=await r.json();const k=JSON.stringify(L);if(k!==last){last=k;
 grid.innerHTML=L.filter(e=>e.src||e.pct!=null).slice().reverse().map(e=>e.src?`<div class=tile data-e="${e.id}"><img src="${e.src}" alt="${title(e)}"><button aria-label="More options" class=mo data-e="${e.id}"><span class="google-symbols">more_vert</span></button></div>`
  :`<div class=tile><div class=pct>${e.pct}%</div></div>`).join('');
 msgs.innerHTML=L.map(e=>`<div class=ub>${(e.refs||[]).map(x=>`<img src="/img/${x}.png">`).join('')}<div>${esc(e.prompt)}</div></div>`+(e.src?`<div class=ab><div>Using your default model Nano Banana 2.1, I will make a vertical 9:16 image of the scene you described.</div><img class=res data-e="${e.id}" src="${e.src}"><div>Generated it. Let me know if you would like any adjustments.</div></div>`:'')).join('');
 if(pick.style.display!=='none')rows()}}catch(e){}}
setInterval(poll,1000);poll();
go.onclick=async()=>{const t=pr.value.trim();if(!t)return;pr.value='';const refs=[...document.querySelectorAll('#composer .chip img')].map(i=>+i.dataset.e);
 const r=await fetch('/v1/flowMedia:batchGenerateImages',{method:'POST',body:JSON.stringify({p:P,prompt:t,refs})});
 const j=await r.json();if(j.error){alert_.textContent=j.error;setTimeout(()=>alert_.textContent='',6000)}poll()};
const alert_=document.getElementById('alert');
add.onclick=()=>{pick.style.display=pick.style.display==='none'?'flex':'none';sel=null;addp.disabled=true;rows()};sq.oninput=rows;
pick.addEventListener('click',e=>{const r=e.target.closest('.row');if(!r)return;sel=+r.dataset.e;addp.disabled=false;pick.querySelector('.pvi').innerHTML=`<img src="/img/${sel}.png">`;rows()});
addp.onclick=()=>{if(sel==null)return;const c=document.createElement('div');c.className='chip';c.innerHTML=`<img data-e="${sel}" src="/img/${sel}.png"><button><span class="google-symbols">close</span></button>`;
 c.querySelector('button').onclick=()=>c.remove();document.querySelector('#composer .chips').appendChild(c);pick.style.display='none';fetch('/api/added?e='+sel,{method:'POST'})};
up.onclick=()=>{fi.click();fetch('/api/uploadclick',{method:'POST'})};fi.onchange=()=>{/* the upload hangs forever, like the user's Flow */};
document.addEventListener('keydown',e=>{if(e.key==='Escape'){pick.style.display='none';document.querySelectorAll('[role=menu]').forEach(m=>m.remove())}});
const post=u=>fetch(u,{method:'POST'});
// the tile's ⋮ menu (like Flow: no download there, but a Delete that must never be clicked)
document.addEventListener('click',e=>{const b=e.target.closest('.mo');if(!b)return;const m=document.createElement('div');m.setAttribute('role','menu');
  m.innerHTML='<div role=menuitem>Add to prompt</div><div role=menuitem>Favorite</div><div role=menuitem class=del>Delete</div>';document.body.appendChild(m);
  m.querySelector('.del').onclick=()=>{post('/api/delete');m.remove()}});
// clicking a picture (grid or chat) opens Flow's image view: ← title ⓘ | ♡ share 🗑 ⬇ Hide history Done
document.addEventListener('click',e=>{const im=e.target.closest('.tile img, img.res');if(!im)return;const id=im.dataset.e||im.parentElement.dataset.e;post('/api/vopen');
  const v=document.createElement('div');v.id='view';v.setAttribute('role','dialog');
  v.innerHTML=`<div class=bar><button class=back><span class="google-symbols">arrow_back</span></button><span>Fox scene asset ${id}</span><span class="google-symbols">info</span>
   <span style="flex:1"></span><button><span class="google-symbols">favorite</span></button><button><span class="google-symbols">share</span></button>
   <button class=trash><span class="google-symbols">delete</span></button><button class=dlb><span class="google-symbols">download</span></button>
   <button><span class="google-symbols">history</span> Hide history</button><button class=done>Done</button></div><img class=big src="${im.src}">
   <div><textarea placeholder="What do you want to change?"></textarea></div>`;document.body.appendChild(v);
  const close=()=>{v.remove();document.querySelectorAll('.pop').forEach(p=>p.remove());post('/api/vclose')};
  v.querySelector('.done').onclick=close;v.querySelector('.back').onclick=close;v.querySelector('.trash').onclick=()=>post('/api/delete');
  v.querySelector('.dlb').onclick=async()=>{document.querySelectorAll('.pop').forEach(p=>p.remove());const c=(await (await fetch('/api/cost')).json()).cost;
   const p=document.createElement('div');p.className='pop';
   p.innerHTML='<div class=row><div><b>1K</b></div><div><small>Original size</small></div></div><div class="row k2"><div><b>2K</b></div><div><small>Upscaled'+(c?' · 5 credits':'')+'</small></div></div>'
    +'<div style="display:flex"><div class="row off"><div><b>4K</b></div><div><small>Upscaled</small></div></div><button class=upg>Upgrade</button></div>';
   document.body.appendChild(p);
   p.querySelector('.upg').onclick=()=>{const d=document.createElement('div');d.setAttribute('role','dialog');d.textContent='Upgrade to Ultra';document.body.appendChild(d)};
   p.querySelector('.k2').onclick=()=>{p.remove();setTimeout(()=>{const a=document.createElement('a');a.href='/img2k/'+id+'.png';a.download='flow_2k.png';document.body.appendChild(a);a.click();a.remove()},1500)}}});
</script>'''


def img_bytes(eid, prompt, scale=1):
    W, H = 512 * scale, 910 * scale
    if 'chroma' in prompt.lower():
        im = Image.new('RGB', (W, H), (0, 177, 64)); d = ImageDraw.Draw(im)
        d.ellipse([W * .25, H * .3, W * .75, H * .7], fill=(210, 40, 40))
    else:
        im = Image.new('RGB', (W, H), ((eid * 70) % 255, 90, 160)); d = ImageDraw.Draw(im)
        r = np.random.RandomState(1000 + eid)
        for _ in range(7):
            x, y = r.randint(0, W - 60), r.randint(0, H - 60)
            d.ellipse([x, y, x + r.randint(60, W // 2), y + r.randint(60, H // 3)], fill=tuple(int(v) for v in r.randint(0, 255, 3)))
    rs = np.random.RandomState(eid)  # a little sensor noise: real-sized files (the robot ignores files under 5 KB), and a realistic key
    a = np.asarray(im).astype(np.int16) + rs.randint(-3, 4, (H, W, 1))
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ct='application/json', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split('?')[0]
        q = dict(x.split('=', 1) for x in self.path.split('?', 1)[1].split('&')) if '?' in self.path else {}
        if p == '/fx/tools/flow':
            return self.send(200, HOME, 'text/html; charset=utf-8')
        if p.startswith('/fx/tools/flow/project/'):
            return self.send(200, PROJ, 'text/html; charset=utf-8')
        if p == '/api/list':
            now = time.time(); out = []
            for e in S['projects'].get(q.get('p'), []):
                if now >= e['ready']:
                    out.append({'id': e['id'], 'src': f"/img/{e['id']}.png", 'prompt': e['prompt'], 'refs': e.get('refs', [])})
                elif not e.get('hidden'):
                    out.append({'id': e['id'], 'pct': int(100 * (now - e['t']) / (e['ready'] - e['t'])), 'prompt': e['prompt'], 'refs': e.get('refs', [])})
                else:
                    out.append({'id': e['id'], 'prompt': e['prompt'], 'refs': e.get('refs', [])})
            return self.send(200, out)
        if p == '/api/cost':
            return self.send(200, {'cost': S['cost']})
        m = re.match(r'^/img(2k)?/(\d+)\.png$', p)
        if m:
            e = next((e for L in S['projects'].values() for e in L if e['id'] == int(m.group(2))), None)
            if not e:
                return self.send(404, 'no')
            ex = {'Content-Disposition': 'attachment; filename="flow_2k.png"'} if m.group(1) else None
            return self.send(200, img_bytes(e['id'], e['prompt'], 2 if m.group(1) else 1), 'image/png', ex)
        return self.send(404, 'no')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); body = self.rfile.read(n) if n else b''
        if self.path.startswith('/api/added'):
            S['added'].append(int(self.path.split('e=')[1])); return self.send(200, {'ok': True})
        if self.path == '/api/uploadclick':
            S['uploads'] += 1; return self.send(200, {'ok': True})
        if self.path in ('/api/delete', '/api/vopen', '/api/vclose'):
            with LOCK:
                S[{'/api/delete': 'deleted', '/api/vopen': 'vopen', '/api/vclose': 'vclose'}[self.path]] += 1
            return self.send(200, {'ok': True})
        if self.path == '/api/newproj':
            with LOCK:
                S['newproj'] += 1; pid = f'p{S["newproj"]}'; S['projects'][pid] = []
            return self.send(200, {'id': pid})
        if self.path.startswith('/v1/flowMedia:batchGenerateImages'):
            j = json.loads(body or b'{}'); pr = j.get('prompt', '')
            key = next((k for k in ('SLOWWW', 'LOSTNINE', 'LOSTTWENTY', 'REFSHOT', 'CHARSHEET', 'chroma', 'PLAINONE', 'PLAINTWO') if k in pr), pr[:20])
            with LOCK:
                S['gens'][key] = S['gens'].get(key, 0) + 1; S['eid'] += 1; eid = S['eid']
            dur = {'SLOWWW': 14, 'LOSTNINE': 9, 'LOSTTWENTY': 20}.get(key, 3)
            e = {'id': eid, 'prompt': pr, 't': time.time(), 'ready': time.time() + dur, 'hidden': key.startswith('LOST'), 'refs': j.get('refs') or []}
            S['refs'][key] = j.get('refs') or []
            S['projects'].setdefault(j.get('p'), []).append(e)
            if key.startswith('LOST'):
                return self.send(200, {'error': 'Generation failed. Please try again.'})
            return self.send(200, {'ok': True})
        return self.send(404, 'no')


def main():
    tmp = tempfile.mkdtemp(prefix='tflowbot_')
    web = free_port(); cdp = free_port()
    srv = ThreadingHTTPServer(('127.0.0.1', web), H); srv.handle_error = lambda *a: None; threading.Thread(target=srv.serve_forever, daemon=True).start()
    chrome = sorted(glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome')))
    if not chrome:
        print('SKIP: no playwright chromium'); return 0
    proc = subprocess.Popen([chrome[-1], '--headless=new', f'--remote-debugging-port={cdp}', f'--user-data-dir={tmp}/prof', '--no-sandbox',
                             '--no-first-run', '--disable-gpu', '--window-size=1500,900', '--disable-dev-shm-usage', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    logs = []
    cfg = {'flow_url': f'http://127.0.0.1:{web}/fx/tools/flow', 'flow_cdp_port': cdp, 'flow_timeout': 6, 'flow_timeout_max': 60, 'flow_hold': 5,
           'flow_ref_timeout': 10, 'flow_upload_wait': 40, 'flow_pause': [0.3, 0.6], 'flow_teach': False, 'img_engine': 'flow', 'flow_retries': 3,
           'flow_settle_max': 40, 'loop_cap': 0, 'flow_face_lock': False, 'flow_refresh_every': 100, 'flow_upscale_wait': 30, 'up_on': False}
    try:
        for _ in range(50):
            try:
                import urllib.request
                urllib.request.urlopen(f'http://127.0.0.1:{cdp}/json/version', timeout=1); break
            except Exception:
                time.sleep(0.2)
        bot = FB.FlowBot(cfg, os.path.join(tmp, 'data'), lambda: os.path.join(tmp, 'lib'), log=lambda m: logs.append(m))
        bot.ensure_playwright = lambda: None
        long = 'in a sunny kitchen with copper pans, wide shot, soft morning light, photoreal, detailed textures, cinematic framing'
        prompts = [
            {'label': '00', 'kind': 'ref', 'prompt': 'CHARSHEET character turnaround sheet of a small orange fox character, front side and back views, plain studio backdrop'},
            {'label': '1', 'prompt': 'SLOWWW a fox chef flips a giant pancake ' + long},
            {'label': '2', 'prompt': 'LOSTNINE a fox reads a newspaper on a park bench under falling autumn leaves, golden hour, shallow depth of field'},
            {'label': '3', 'prompt': 'LOSTTWENTY a fox paddles a red canoe across a misty mountain lake at dawn, reflections, volumetric fog'},
            {'label': '4', 'refs': ['00'], 'prompt': 'REFSHOT the orange fox waves from a hot air balloon basket high above patchwork farm fields'},
            {'label': 'G1', 'kind': 'green', 'name': 'green_gen', 'screen': 'green', 'prompt': 'chroma key plate of the orange fox standing alone, flat solid green screen fills the frame'},
        ]
        job = bot.start('Fox test', prompts, tabs=2, extras=False)
        t0 = time.time()
        while bot._thread.is_alive() and time.time() - t0 < 300:
            time.sleep(1)
        el = time.time() - t0
        st = {it['label']: it for it in job['items']}
        print(f'   run took {int(el)} s; statuses:', {k: (v['status'], v.get('err', '')[:60]) for k, v in st.items()}, flush=True)
        print('   gens:', S['gens'], 'projects:', S['newproj'], flush=True)
        ok(all(v['status'] == 'done' for v in st.values()), 'every item done (incl. the slow one, the two "failed" ones and the one whose reference hung)')
        ok(S['newproj'] == 1, f'2 tabs used ONE Flow project (created {S["newproj"]})')
        ok(job.get('proj') and '/project/' in job['proj'] and set((job.get('tab_proj') or {}).values()) == {job['proj']}, 'job remembers its project for every tab')
        ok(all(v.get('proj') == job['proj'] for v in st.values()), 'every item remembers where it was made')
        ok(S['gens'].get('SLOWWW') == 1, f'slow generation (14 s > timeout 6 s, shows %) sent only once (sent {S["gens"].get("SLOWWW")})')
        ok(any('still generating' in m for m in logs), 'robot logged that it keeps waiting while Flow shows progress')
        ok(S['gens'].get('LOSTNINE') == 1 and S['gens'].get('LOSTTWENTY') == 1,
           f'"failed but made anyway" images were never sent twice ({S["gens"].get("LOSTNINE")}, {S["gens"].get("LOSTTWENTY")})')
        ok(any(re.search(r'second look|NOT sent again|late image rescued', m) for m in logs), 'the late images were found (second look / before re-send / rescue)')
        f00 = (st['00'].get('files') or ['-'])[0]
        id00 = int(re.search(r'/img/(\d+)\.png', (st['00'].get('fbase') or {}).get(f00, '/img/0.png')).group(1))
        ok(S['gens'].get('REFSHOT') == 1 and st['4']['status'] == 'done', 'the shot with a reference was made once')
        ok(S['refs'].get('REFSHOT') == [id00], f"reference sheet found IN THE PROJECT by its picture (Flow's own title) and added: sent with {S['refs'].get('REFSHOT')}, sheet = {id00}")
        ok(S['uploads'] == 0 and not st['4'].get('ref_err'), f"no upload at all ({S['uploads']}), no reference error ({st['4'].get('ref_err')})")
        ok(any('found in the project by its picture' in m for m in logs), 'log says the reference was taken from the project')
        ok(not any(S['refs'].get(k) for k in ('SLOWWW', 'LOSTNINE', 'LOSTTWENTY', 'CHARSHEET')), f"shots without references were sent without chips {S['refs']}")
        ok(el < 200, f'nothing sat waiting for long ({int(el)} s)')
        ok((st['G1'].get('fbase') or {}).get((st['G1'].get('files') or ['-'])[0]), 'saved file remembers its Flow tile (for 2K)')

        # ---- come back later: the retry goes back into the SAME project and collects what is there (no new project, nothing re-sent)
        it3 = st['3']; it3.update(status='error', files=[], err='x'); it3.pop('bases', None); it3.pop('fbase', None); bot._resc = set()
        g0 = dict(S['gens'])
        bot.retry_failed(job['id'])
        t0 = time.time()
        while bot._thread.is_alive() and time.time() - t0 < 120:
            time.sleep(1)
        ok(it3['status'] == 'done' and S['gens'] == g0, f'retry: the image already in the project is collected, nothing sent again ({it3["status"]})')
        ok(S['newproj'] == 1, f'retry reopened the remembered project (projects created: {S["newproj"]})')

        # ---- a reference that is NOT in the project and whose upload hangs: hard time limit, the card explains it, 🩻 saved
        async def hang_check():
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                br = await pw.chromium.connect_over_cdp(f'http://127.0.0.1:{cdp}')
                page = await br.contexts[0].new_page()
                await page.goto(job['proj']); await asyncio.sleep(2.5)
                await page.evaluate('() => { window.HIDE_ASSETS = true }')
                it = json.loads(json.dumps(st['4'])); w = {}
                t = time.time(); got = await bot._attach_refs(page, 0, job, it, w)
                await page.evaluate('() => { window.HIDE_ASSETS = false }')
                return got, it.get('ref_err', ''), time.time() - t
        got, rerr, dt = asyncio.run(hang_check())
        ok(got == [] and dt < 40, f'hung upload stopped by the hard limit ({dt:.0f} s)')
        ok('گیر کرد' in rerr, f'card explains the missing reference: {rerr}')
        xd = bot.xray_dir(); xs = sorted(os.listdir(xd))
        ok(any('ref_fail_00' in x and x.endswith('.json') for x in xs), f'🩻 x-ray saved automatically when the reference failed ({len(xs)} files)')
        ok(any('picker' in x for x in xs) and any('after_submit' in x for x in xs), 'x-ray of the picker and of the page after sending (once each)')

        # ---- 📥 manual drop
        png = img_bytes(99, 'x')
        name = bot.manual(job['id'], '2', png, 'mine.png')
        ok(name == 'shot_02b.png' and 'shot_02b.png' in st['2']['files'] and os.path.isfile(os.path.join(job['out'], name)), f'manual drop saved as {name}')
        for bad, code in ((b'not an image' * 300, 'BAD_FILE'), (b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 3000, 'WRONG_TYPE')):
            try:
                bot.manual(job['id'], '2', bad); ok(False, 'manual should refuse ' + code)
            except RuntimeError as e:
                ok(str(e) == code, f'manual refuses with {code}')
        st['1'].update(status='error', files=[])
        bot.manual(job['id'], '1', png)
        ok(st['1']['status'] == 'done' and st['1'].get('manual'), 'manual drop on a failed item marks it done')

        # ---- 📦 export with free 2K
        root = os.path.join(tmp, 'Vids'); os.makedirs(os.path.join(root, 'Old video'))
        d = bot.export_dirs(root)
        ok(d['exists'] and d['dirs'] == ['Old video'], f'export_dirs lists the video folders {d}')
        ok(bot.safe_folder('  a<b>:c/d\\e?  ') == 'a b c d e' and bot.safe_folder('..') == '', 'folder names are cleaned for Windows')
        open(os.path.join(job['out'], 'loop_E1a.mp4'), 'wb').write(b'\x00\x00\x00\x18ftypmp42' + os.urandom(60000))
        job['items'].append({'label': 'LE1', 'kind': 'loop', 'status': 'done', 'files': ['loop_E1a.mp4'], 'prompt': 'loop', 'refs': []})
        ex = bot.export(job['id'], 'Fox Video 01', root=root, upscale=True, wait=True)
        dest = os.path.join(root, 'Fox Video 01')
        print('   export:', ex.get('msg'), '|', ex.get('up_err'), '|', ex.get('error'), flush=True)
        g = sorted(os.listdir(os.path.join(dest, 'green'))) if os.path.isdir(os.path.join(dest, 'green')) else []
        ok(g == ['green_gen_01a_2k.png'], f'green copied as the free 2K version {g}')
        if g:
            w = Image.open(os.path.join(dest, 'green', g[0])).size[0]
            ok(w == 1024, f'2K file is really bigger ({w}px)')
        tp = os.path.join(dest, 'transparent', 'green_gen_01a_2k.png')
        ok(os.path.isfile(tp), 'transparent PNG made')
        if os.path.isfile(tp):
            a = np.asarray(Image.open(tp).convert('RGBA'))
            H_, W_ = a.shape[:2]
            ok(a[5, 5, 3] == 0 and a[H_ - 5, W_ - 5, 3] == 0, 'green screen fully removed (corners transparent)')
            ok(a[H_ // 2, W_ // 2, 3] == 255, 'subject kept opaque')
            op = a[a[..., 3] > 200]
            ok(not np.any((op[:, 1].astype(int) > op[:, 0].astype(int) + 40) & (op[:, 1].astype(int) > op[:, 2].astype(int) + 40)), 'no green left on the subject')
        ok(os.listdir(os.path.join(dest, 'loops')) == ['loop_E1a.mp4'] if os.path.isdir(os.path.join(dest, 'loops')) else False, 'loop videos copied into loops/')
        ok(os.path.isfile(os.path.join(dest, '_trilomo_export.json')) and job.get('export', {}).get('dest') == dest, 'manifest + job remembers the export')
        ok(bot.cfg.get('flow_export_root') == root, 'chosen root is remembered')
        # downloads behave normally again afterwards
        ok(not os.listdir(os.path.join(job['out'], '_2k_dl')), 'no stray download left behind')
        ok(S['vopen'] >= 1 and S['vopen'] == S['vclose'], f"2K went through Flow's image view and closed it again ({S['vopen']} opened / {S['vclose']} closed)")
        ok(S['deleted'] == 0, 'never clicked Delete / 🗑')

        # ---- 2K that costs credits -> never used, the original is exported
        S['cost'] = True
        itg = st['G1']; [os.remove(os.path.join(job['out'], v)) for v in (itg.get('up2k') or {}).values()]; itg.pop('up2k', None)
        ex = bot.export(job['id'], 'Fox Video 02', root=root, upscale=True, wait=True)
        g2 = sorted(os.listdir(os.path.join(root, 'Fox Video 02', 'green')))
        ok(S['deleted'] == 0 and S['vopen'] == S['vclose'], 'credits case: nothing deleted, view closed')
        ok(g2 == ['green_gen_01a.png'] and 'کردیت' in (ex.get('up_err') or ''), f'2K with credits refused -> original exported {g2} | {ex.get("up_err")}')
        # ---- export with a missing root drive -> clear error, no crash
        try:
            ex = bot.export(job['id'], 'X', root='/proc/nope/Vids', upscale=False, wait=True)
            ok(bool(ex.get('error')), f'unwritable root -> error message ({ex.get("error", "")[:60]})')
        except RuntimeError as e:
            ok(False, f'unwritable root raised {e}')
        # ---- 🩻 the read-only tour of the open project page + the zip for the developer
        g0 = dict(S['gens']); d0 = S['deleted']
        r = bot.xray_now()
        ok({'tour_page', 'tour_picker', 'tour_view', 'tour_download_menu'} <= {x.split('_', 3)[-1] for x in r['shots']}, f"tour saved page, picker, picture view and download menu {r['shots']}")
        ok(S['gens'] == g0 and S['deleted'] == d0 and S['vopen'] == S['vclose'], 'tour sent nothing, deleted nothing, closed the picture again')
        import zipfile
        zn = zipfile.ZipFile(r['path']).namelist()
        ok(r['files'] >= 8 and 'net.json' in zn and 'robot_log.txt' in zn, f"zip for the developer: {r['files']} files incl. net.json")
        dm = json.load(open(os.path.join(xd, next(x for x in sorted(os.listdir(xd)) if x.endswith('tour_download_menu.json'))), encoding='utf-8'))
        ok(any('2K' in t for t, _ in dm['texts']) and any(e['icon'] == 'download' for e in dm['els']), 'x-ray really shows the menu texts and the button icons')
        net = json.load(open(os.path.join(xd, 'net.json'), encoding='utf-8'))
        ok(any('batchGenerateImages' in x['path'] and x.get('sent') for x in net), 'network shapes recorded (address + "carries our prompt"), no values')
        # ---- state carries the export info for the UI
        stt = bot.state()
        ok('export' in stt and stt['export_root'] == root, 'state() carries export info')
    finally:
        try:
            proc.terminate(); proc.wait(5)
        except Exception:
            pass
        srv.shutdown()
        if fails:
            print('\n'.join(logs[-80:]))
        if not os.environ.get('TFB_KEEP'):
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print('kept', tmp)
    print(f'\n{"ALL OK" if not fails else str(len(fails)) + " FAIL"}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
