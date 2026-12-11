"""v11.5 — 🍌 Gemini app engine for the storyboard robot (used next to / instead of Google Flow).

The user's own Gemini Canvas app (shared link, e.g. "Nano Banana Atelier") runs inside gemini.google.com and calls the
Gemini image models through Gemini's own connection (apiKey = ""). The robot opens that link in its Chrome (same profile
and debugging port as the Flow robot) and works in two ways:

  1) direct  - inside the app's frame it sends OUR exact prompt + all reference sheets to the image model, with the
               aspect ratio set (imageConfig). No art-director rewrite, no '8K masterpiece', works without a reference.
               Every request returns its own image -> no gallery guessing.
  2) ui      - like a person: aspect ratio in the Studio select, reference (or a blank 9:16 canvas, because the app's
               no-reference path uses the retired Imagen model), prompt, 'Start rendering', then reads the canvas.

Config (all optional): gem_url, gem_tabs (1-10, default 3), gem_mode (both|direct|ui), gem_models, gem_timeout (s),
gem_sel (selectors of the app for ui mode), img_engine (auto|flow|gemini).
"""
import asyncio, base64, json, os, re, struct, subprocess, time, zlib

GEM_MODELS = ['gemini-3-pro-image', 'gemini-nano-banana-2.1', 'gemini-3.1-flash-image',
              'gemini-2.5-flash-image', 'gemini-2.5-flash-image-preview']
GEM_SEL = {'prompt': '#prompt-input', 'ratio': '#ratio-input', 'file': '#file-upload', 'go': '#btn-generate',
           'overlay': '#loading-overlay', 'canvas': '#main-canvas', 'clear_upload': '#btn-clear-upload'}
GEM_HOST_RX = re.compile(r'usercontent\.goog|googleusercontent\.com|scf\.|/app/?$', re.I)

APP_PROBE_JS = r"""(s) => ({app: !!(document.querySelector(s.go) && document.querySelector(s.prompt)),
  body: (document.body && document.body.innerText || '').length, host: location.host})"""

DIRECT_JS = r"""async (a) => {
  const parts = [];
  for (const r of (a.refs || [])) parts.push({inlineData: {mimeType: r.mime, data: r.b64}});
  parts.push({text: a.prompt});
  const gc = {responseModalities: a.modal || ['IMAGE']};
  if (a.aspect) gc.imageConfig = {aspectRatio: a.aspect};
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${a.model}:generateContent?key=`;
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), (a.timeout || 240) * 1000);
  try {
    const r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({contents: [{role: 'user', parts}], generationConfig: gc}), signal: ctl.signal});
    const txt = await r.text(); let j = null; try { j = JSON.parse(txt) } catch (e) {}
    if (!r.ok) return {ok: false, status: r.status, msg: ((j && j.error && j.error.message) || txt || '').slice(0, 300)};
    const c = ((j && j.candidates) || [])[0] || {}; const ps = (c.content && c.content.parts) || [];
    const imgs = ps.filter(p => (p.inlineData || p.inline_data) && !p.thought).map(p => { const d = p.inlineData || p.inline_data;
      return {b64: d.data, mime: d.mimeType || d.mime_type || 'image/png'} });
    return {ok: imgs.length > 0, status: r.status, images: imgs.slice(-1), finish: c.finishReason || '',
      block: (j && j.promptFeedback && j.promptFeedback.blockReason) || '',
      text: ps.filter(p => p.text && !p.thought).map(p => p.text).join(' ').slice(0, 300)};
  } catch (e) { return {ok: false, status: 0, msg: String(e).slice(0, 300)} } finally { clearTimeout(t) }
}"""

UI_STATE_JS = r"""(s) => { let h = null, cur = null;
  try { h = (typeof imageHistory !== 'undefined' && imageHistory.length) ? imageHistory.length + ':' + imageHistory[0].slice(-48) : '0' } catch (e) {}
  try { cur = (typeof currentBase64Image !== 'undefined' && currentBase64Image) ? currentBase64Image.slice(-48) : '' } catch (e) {}
  const ov = document.querySelector(s.overlay); const busy = !!(ov && !ov.classList.contains('hidden'));
  const toasts = [...document.querySelectorAll('#toast-container > *')].map(x => x.innerText.trim()).filter(Boolean).slice(-3);
  return {h, cur, busy, toasts} }"""

UI_GRAB_JS = r"""(s) => { try { if (typeof currentBase64Image !== 'undefined' && currentBase64Image) return currentBase64Image } catch (e) {}
  const c = document.querySelector(s.canvas); return c ? c.toDataURL('image/jpeg', 0.95).split(',')[1] : '' }"""

UI_FILL_JS = r"""(a) => { const [s, txt, ratio] = a; const p = document.querySelector(s.prompt); const r = document.querySelector(s.ratio);
  if (r && ratio) { const o = [...r.options].find(o => o.value === ratio); if (o) { r.value = ratio; r.dispatchEvent(new Event('change', {bubbles: true})) } }
  if (p) { p.value = txt; p.dispatchEvent(new Event('input', {bubbles: true})); p.dispatchEvent(new Event('change', {bubbles: true})) }
  return {prompt: !!p && p.value === txt, ratio: r ? r.value : null} }"""


def blank_png(w, h, rgb=(128, 128, 128)):
    """a plain grey PNG (no Pillow needed): the canvas that gives the model the right aspect ratio"""
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')


def img_size(data):
    """(w, h) of a PNG / JPEG / WEBP from its bytes, or None"""
    try:
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return struct.unpack('>II', data[16:24])
        if data[:2] == b'\xff\xd8':
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1; continue
                m = data[i + 1]
                if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack('>HH', data[i + 5:i + 9]); return w, h
                if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                    i += 2; continue
                i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            if data[12:16] == b'VP8X':
                return 1 + int.from_bytes(data[24:27], 'little'), 1 + int.from_bytes(data[27:30], 'little')
            if data[12:16] == b'VP8 ':
                w, h = struct.unpack('<HH', data[26:30]); return w & 0x3FFF, h & 0x3FFF
    except Exception:
        pass
    return None


class GemMixin:
    """mixed into FlowBot: shares its Chrome, job list, queue (_next), naming and state"""

    # ---------------------------------------------------------------- settings
    @property
    def gem_url(self):
        return (self.cfg.get('gem_url') or '').strip()

    def gem_models(self):
        ms = [m for m in (self.cfg.get('gem_models') or GEM_MODELS) if m]
        good = self._load(os.path.join(self.data_dir, 'gem_learned.json'), {}).get('model')
        dead = getattr(self, '_gem_dead', {})
        ms = ([good] if good in ms else []) + [m for m in ms if m != good]
        now = time.time()
        return [m for m in ms if dead.get(m, 0) < now]

    def _gem_learn(self, **kv):
        p = os.path.join(self.data_dir, 'gem_learned.json'); d = self._load(p, {}); d.update(kv)
        try:
            json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass

    def gem_state(self):
        d = self._load(os.path.join(self.data_dir, 'gem_learned.json'), {})
        return {'url': self.gem_url, 'tabs': int(self.cfg.get('gem_tabs') or 3), 'mode': self.cfg.get('gem_mode') or 'both',
                'engine': self.cfg.get('img_engine') or 'auto', 'model': d.get('model', ''), 'ui_ok': d.get('ui_ok', False)}

    def _sel(self):
        return {**GEM_SEL, **(self.cfg.get('gem_sel') or {})}

    # ---------------------------------------------------------------- page / frame
    async def _gem_frame(self, page, wait_s=45):
        """the frame that runs the app (gemini.google.com shows it inside an iframe). Clicks 'Continue' on the
        'this app was created by another person' notice. Returns (frame, has_my_app_ui)."""
        s = self._sel(); t0 = time.time(); clicked = 0
        while time.time() - t0 < wait_s and not self._stop:
            if 'accounts.google.' in page.url:
                return None, False
            best = None
            for fr in page.frames:
                try:
                    pr = await fr.evaluate(APP_PROBE_JS, s)
                except Exception:
                    continue
                if pr.get('app'):
                    return fr, True
                if fr is not page.main_frame and GEM_HOST_RX.search(fr.url or '') and pr.get('body', 0) > 20:
                    best = best or fr
            if clicked < 3:
                for rx in (r'^\s*(continue|ادامه|متابعة)\s*$', r'^\s*(try it|open app|run)\s*$'):
                    try:
                        b = page.get_by_role('button', name=re.compile(rx, re.I)).first
                        if await b.count() and await b.is_visible():
                            await b.click(timeout=3000); clicked += 1; self.log('gemini: clicked the app notice'); await asyncio.sleep(2); break
                    except Exception:
                        pass
            if best is not None and time.time() - t0 > 15:
                return best, False  # some other canvas app: direct mode still works
            await asyncio.sleep(1.5)
        return None, False

    async def _gem_open(self, page, k):
        for attempt in range(3):
            try:
                await page.goto(self.gem_url, wait_until='domcontentloaded', timeout=60000)
            except Exception as e:
                self.log(f'gemini tab {k + 1}: open: {str(e)[:90]}')
            fr, ui = await self._gem_frame(page, 45 + attempt * 20)
            if 'accounts.google.' in page.url:
                await self._wait_continue('need_login', '🍌 در پنجره‌ی Chrome ربات وارد حساب گوگلی شو که اپ Gemini مال آن است، بعد «▶️ ادامه» را بزن.',
                                          poll=lambda: asyncio.sleep(0, 'accounts.google.' not in page.url))
                continue
            if fr is not None:
                return fr, ui
            self.log(f'gemini tab {k + 1}: app did not load (try {attempt + 1}/3) -> reload')
        return None, False

    # ---------------------------------------------------------------- one item
    def _gem_refs(self, job, it, limit=6):
        out = []
        for lab, fp in self._ref_files(job, it)[:limit]:
            try:
                data = open(fp, 'rb').read()
            except OSError:
                continue
            ext = os.path.splitext(fp)[1].lower()
            mime = 'image/png' if ext == '.png' else 'image/webp' if ext == '.webp' else 'image/jpeg'
            out.append((lab, fp, {'mime': mime, 'b64': base64.b64encode(data).decode()}))
        return out

    def _gem_text(self, job, it, refs, canvas=False):
        txt = re.sub(r'\s+', ' ', it['prompt']).strip()
        if self.cfg.get('flow_face_lock', True) and (it['label'] == '00' or '00' in (it.get('refs') or [])) and 'only the eyes, eyebrows and mouth' not in txt.lower():
            txt += ' Face: photorealistic face/head (real skin, nose, ears); only the eyes, eyebrows and mouth are flat 2D cartoon stickers - do not cartoonize the face.'
        lead = []
        if refs:
            names = ['the character sheet' if lab == '00' else f'the environment sheet {lab}' for lab, _, _ in refs]
            lead.append(f"Reference images in order: {', '.join(names)}. Keep the character and places exactly consistent with them; do not copy their layout, labels or grid.")
        if canvas:
            lead.append(f"The last image is only a blank {job['aspect']} canvas: use its size and aspect ratio, ignore its grey colour.")
        aspect = 'vertical 9:16' if job['aspect'] == '9:16' else 'horizontal 16:9'
        return (' '.join(lead) + ' ' if lead else '') + txt + f' Single {aspect} frame, no text, no watermark, no borders.'

    async def _gem_direct(self, fr, job, it, refs, k):
        """returns (bytes, model) or raises RuntimeError(reason)"""
        if not hasattr(self, '_gem_dead'):
            self._gem_dead = {}
        timeout = float(self.cfg.get('gem_timeout') or 240)
        last = 'no model answered'; no_ratio = getattr(self, '_gem_no_ratio', set())
        for model in self.gem_models():
            if self._stop:
                break
            canvas = model in no_ratio
            rr = [r[2] for r in refs]
            if canvas:
                w, h = (576, 1024) if job['aspect'] == '9:16' else (1024, 576)
                rr = rr + [{'mime': 'image/png', 'b64': base64.b64encode(blank_png(w, h)).decode()}]
            args = {'model': model, 'prompt': self._gem_text(job, it, refs, canvas), 'refs': rr,
                    'aspect': None if canvas else job['aspect'], 'timeout': timeout}
            self.log(f"gemini tab {k + 1}: shot {it['label']} -> {model} ({len(refs)} ref)")
            try:
                r = await fr.evaluate(DIRECT_JS, args)
            except Exception as e:
                last = f'frame: {str(e)[:120]}'; raise RuntimeError(last)
            st, msg = r.get('status', 0), (r.get('msg') or '')
            if r.get('ok') and r.get('images'):
                data = base64.b64decode(r['images'][0]['b64'])
                self._gem_learn(model=model)
                return data, model
            if st in (404,) or re.search(r'not found|is not supported|unknown model|does not exist|deprecat|retired', msg, re.I):
                self._gem_dead[model] = time.time() + 6 * 3600; last = f'{model}: not available'; continue
            if st == 400 and re.search(r'imageConfig|aspect_?ratio|image_config|Invalid JSON payload', msg, re.I) and not canvas:
                no_ratio.add(model); self._gem_no_ratio = no_ratio
                self.log(f'gemini: {model} refuses imageConfig -> blank-canvas trick'); return await self._gem_direct(fr, job, it, refs, k)
            if st == 429 or re.search(r'quota|rate|exhausted|too many', msg, re.I):
                self._gem_dead[model] = time.time() + 90; last = f'{model}: quota / busy'; continue
            if st in (401, 403):
                raise RuntimeError('LOGIN: ' + (msg or str(st))[:120])
            if r.get('block') or r.get('finish') in ('SAFETY', 'PROHIBITED_CONTENT', 'IMAGE_SAFETY', 'BLOCKLIST', 'RECITATION'):
                raise RuntimeError(f"SAFETY: {r.get('block') or r.get('finish')} {r.get('text', '')[:100]}")
            last = f"{model}: {st} {(msg or r.get('text') or r.get('finish') or 'no image')[:140]}"
            if st == 0 and 'abort' in msg.lower():
                raise RuntimeError('TIMEOUT')
        raise RuntimeError(last)

    async def _gem_ui(self, page, fr, job, it, refs, k):
        """click the app like a person. Returns bytes or raises RuntimeError"""
        s = self._sel()
        if not (await fr.evaluate(APP_PROBE_JS, s)).get('app'):
            raise RuntimeError('UI: this app has no prompt / render button (only direct mode works with it)')
        if refs:
            fp = refs[0][1]
            files = {'name': os.path.basename(fp), 'mimeType': refs[0][2]['mime'], 'buffer': open(fp, 'rb').read()}
        else:  # the app's no-reference path uses the retired Imagen model: a blank canvas sends it down the working path
            w, h = (576, 1024) if job['aspect'] == '9:16' else (1024, 576)
            files = {'name': 'canvas.png', 'mimeType': 'image/png', 'buffer': blank_png(w, h)}
        await fr.set_input_files(s['file'], files)
        await asyncio.sleep(2.5)  # the app resizes the upload in a FileReader
        txt = self._gem_text(job, it, refs[:1], canvas=not refs)
        got = await fr.evaluate(UI_FILL_JS, [s, txt, job['aspect']])
        if not got.get('prompt'):
            raise RuntimeError('UI: prompt box not filled')
        if got.get('ratio') != job['aspect']:
            self.log(f"gemini ui: ratio select is {got.get('ratio')} (wanted {job['aspect']}) — the image is cropped afterwards")
        st0 = await fr.evaluate(UI_STATE_JS, s)
        await fr.locator(s['go']).first.click(timeout=8000)
        t0 = time.time(); limit = float(self.cfg.get('gem_timeout') or 240) + 60; seen_busy = False
        while time.time() - t0 < limit and not self._stop:
            await asyncio.sleep(2)
            try:
                st = await fr.evaluate(UI_STATE_JS, s)
            except Exception as e:  # the user reloaded the tab: start over on this item
                raise RuntimeError(f'UI: page changed ({str(e)[:60]})')
            seen_busy = seen_busy or st['busy']
            bad = [t for t in st['toasts'] if t not in st0['toasts'] and re.search(r'fail|error|خطا|ناموفق', t, re.I)]
            if bad and not st['busy']:
                raise RuntimeError('UI: ' + bad[-1][:120])
            if not st['busy'] and st['h'] != st0['h'] and (seen_busy or time.time() - t0 > 6):
                b64 = await fr.evaluate(UI_GRAB_JS, s)
                if b64:
                    self._gem_learn(ui_ok=True)
                    return base64.b64decode(b64)
        raise RuntimeError('UI: timeout')

    def _gem_fix_aspect(self, path, want):
        """center-crop to the storyboard ratio when the model ignored it (needs ffmpeg; else the file stays as it is)"""
        try:
            sz = img_size(open(path, 'rb').read())
            ff = getattr(self, 'ffmpeg', None) or 'ffmpeg'
            if not sz:
                return False
            w, h = sz; a, b = (9, 16) if want == '9:16' else (16, 9)
            if abs(w / h - a / b) < 0.03:
                return False
            if w / h > a / b:
                cw, ch = int(h * a / b) // 2 * 2, h // 2 * 2
            else:
                cw, ch = w // 2 * 2, int(w * b / a) // 2 * 2
            tmp = path + '.crop' + os.path.splitext(path)[1]
            kw = {'capture_output': True, 'timeout': 60}
            if os.name == 'nt':
                kw['creationflags'] = 0x08000000
            r = subprocess.run([ff, '-y', '-v', 'error', '-i', path, '-vf', f'crop={cw}:{ch}', '-q:v', '2', tmp], **kw)
            if r.returncode == 0 and os.path.isfile(tmp) and os.path.getsize(tmp) > 3000:
                os.replace(tmp, path); self.log(f'gemini: {w}x{h} cropped to {want}'); return True
        except Exception as e:
            self.log(f'gemini crop: {str(e)[:80]}')
        return False

    def _gem_save(self, job, it, data, have):
        sz = img_size(data) or (0, 0)
        ext = 'png' if data[:8] == b'\x89PNG\r\n\x1a\n' else 'webp' if data[:4] == b'RIFF' else 'jpg'
        used = {f.rsplit('.', 1)[0][-1] for f in have}
        letter = next(c for c in 'abcdefghijklmnopqrstuvwxyz' if c not in used)
        name = f"shot_{str(it['label']).zfill(2)}{letter}.{ext}"
        p = os.path.join(job['out'], name)
        with open(p, 'wb') as f:
            f.write(data)
        self._gem_fix_aspect(p, job['aspect'])
        return name, sz

    async def _gem_one(self, page, fr, ui, job, it, k):
        it['status'] = 'waiting'; it['tab'] = f'G{k + 1}'; it['err'] = ''; it['engine'] = 'gemini'
        it['gtries'] = it.get('gtries', 0) + 1
        want = self._want(job, it)
        files = list(it.get('files') or [])  # a QC redo keeps the old images; new ones get the next letter
        base = len(files)
        refs = self._gem_refs(job, it)
        it['ref_used'] = [r[0] for r in refs]; it['ref_err'] = '' if refs or not it.get('refs') else 'برگه‌ی مرجع ساخته نشد؛ بدون مرجع ساخته شد'
        mode = self.cfg.get('gem_mode') or 'both'
        why = ''
        for n in range(want):
            data = None
            if mode in ('both', 'direct'):
                try:
                    data, model = await self._gem_direct(fr, job, it, refs, k)
                    it['gem_model'] = model
                except RuntimeError as e:
                    why = str(e)
                    if why.startswith('LOGIN'):
                        await self._wait_continue('need_login', '🍌 اپ Gemini اجازه‌ی ساخت عکس نداد (ورود). در Chrome ربات وارد همان حساب گوگل شو و «▶️ ادامه» را بزن.')
                        fr, ui = await self._gem_open(page, k)
                        if fr is None:
                            break
                        try:
                            data, model = await self._gem_direct(fr, job, it, refs, k); it['gem_model'] = model
                        except RuntimeError as e2:
                            why = str(e2)
                    self.log(f"gemini tab {k + 1}: shot {it['label']}: direct failed: {why[:140]}")
            if data is None and mode in ('both', 'ui') and ui and not self._stop:
                try:
                    data = await self._gem_ui(page, fr, job, it, refs, k); it['gem_model'] = 'app UI'
                except Exception as e:
                    why = (why + ' · ' if why else '') + str(e)[:160]
                    self.log(f"gemini tab {k + 1}: shot {it['label']}: ui failed: {str(e)[:140]}")
                    try:  # leave the app clean for the next item
                        await page.reload(wait_until='domcontentloaded', timeout=60000); fr, ui = await self._gem_frame(page, 40)
                    except Exception:
                        pass
            if data is None or len(data) < 3000:
                break
            name, sz = self._gem_save(job, it, data, files)
            files.append(name)
            self.log(f"gemini tab {k + 1}: shot {it['label']} -> {name} ({sz[0]}x{sz[1]})")
        if it.get('late_files'):  # Flow's late image of this shot arrived meanwhile: keep it as an extra choice
            files += [f for f in it.pop('late_files') if f not in files]
        if len(files) > base:
            it.pop('redo_keep', None)
            it.update(status='done', files=files, err='')
        else:
            fa = {'SAFETY': 'Gemini این پرامپت را به خاطر قوانین ایمنی نساخت؛ پرامپت را کمی عوض کن',
                  'TIMEOUT': 'Gemini دیر جواب داد (زمان تمام شد)'}
            key = next((x for x in fa if why.startswith(x)), None)
            it.update(status='error', err='🍌 ' + (fa[key] if key else 'اپ Gemini عکس نساخت: ' + why[:180]))
        self._save_jobs()
        return fr, ui

    # ---------------------------------------------------------------- phase
    async def _gem_phase(self, ctx, job, only=None):
        """make the given items (default: every item that is not done) with the Gemini app, in gem_tabs tabs"""
        if not self.gem_url:
            for it in job['items']:
                if it['status'] != 'done' and (only is None or it in only):
                    it['err'] = (it.get('err') or '') + ' · 🍌 لینک اپ Gemini در تنظیمات ربات خالی است'
            return
        todo = [it for it in job['items'] if it['status'] != 'done' and (only is None or it in only)]
        if not todo:
            return
        for it in todo:
            it.update(status='queued', err='', tab=None, engine='gemini')
        n = max(1, min(10, int(self.cfg.get('gem_tabs') or 3), len(todo)))
        self._set('running', f'🍌 ساخت {len(todo)} عکس با اپ Gemini در {n} تب…')
        pages = []
        try:
            for _ in range(n):
                pages.append(await ctx.new_page())

            async def worker(k, page):
                await asyncio.sleep(k * 2.0)  # stagger
                fr, ui = await self._gem_open(page, k)
                if fr is None:
                    self.log(f'gemini tab {k + 1}: the app did not open'); return
                self.log(f"gemini tab {k + 1}: app ready ({'with its UI' if ui else 'direct only'})")
                while not self._stop:
                    it = self._next(job)
                    if it is None:
                        break
                    if it == 'wait':
                        await asyncio.sleep(2); continue
                    if it == 'pick':
                        await self._wait_continue('paused', '⭐ برگه‌های مرجع ساخته شدند. در MemeVault روی بهترین عکس هر برگه کلیک کن، بعد «▶️ ادامه» را بزن.')
                        job['picked'] = True; job['picking'] = False; self._set('running', '🍌 ساخت شات‌ها با مرجع…'); continue
                    if only is not None and it not in todo:
                        it['status'] = 'queued'; await asyncio.sleep(1); continue
                    try:
                        fr, ui = await self._gem_one(page, fr, ui, job, it, k)
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        it.update(status='error', err='🍌 ' + str(e)[:200])
                    if fr is None:
                        fr, ui = await self._gem_open(page, k)
                        if fr is None:
                            break
                    await asyncio.sleep(float(self.cfg.get('gem_pause') or 2))
            await asyncio.gather(*[worker(k, p) for k, p in enumerate(pages)], return_exceptions=True)
            for it in todo:
                if it['status'] in ('queued', 'typing', 'waiting'):
                    it.update(status='error', err='🍌 ' + ('متوقف شد' if self._stop else 'تب‌های اپ Gemini باز نشدند (گزارش را ببین)'))
        finally:
            if not self.cfg.get('flow_keep_tabs'):
                for p in pages:
                    try:
                        await p.close()
                    except Exception:
                        pass
