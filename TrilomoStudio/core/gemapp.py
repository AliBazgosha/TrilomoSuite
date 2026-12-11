"""v11.5 — 🍌 Gemini app engine for the storyboard robot (used next to / instead of Google Flow).

The user's own Gemini Canvas app (shared link, e.g. "Nano Banana Atelier") runs inside gemini.google.com and calls the
Gemini image models through Gemini's own connection (apiKey = ""). The robot opens that link in its Chrome (same profile
and debugging port as the Flow robot) and works in two ways:

  1) direct  - inside the app's frame it sends OUR exact prompt + all reference sheets to the image model, with the
               aspect ratio set (imageConfig). No art-director rewrite, no '8K masterpiece', works without a reference.
               Every request returns its own image -> no gallery guessing.
  2) ui      - like a person: aspect ratio in the Studio select, reference (or a blank 9:16 canvas, because the app's
               no-reference path uses the retired Imagen model), prompt, 'Start rendering', then reads the canvas.

Config (all optional): gem_url, gem_tabs (1-20, default 3), gem_mode (both|direct|ui), gem_models, gem_timeout (s),
gem_sel (selectors of the app for ui mode), img_engine (auto|flow|gemini).
1.4.7: gem_image_size ('2K' native size where the model allows it, '' = off), gem_consist (True: every shot is compared with the
character sheet by a Gemini text model, gem_min_consist 6, gem_consist_redo 1), gem_judge_models, gem_account (e-mail for the
Google account chooser). One «▶️ ادامه» releases every tab (shared wait), tab 1 logs in first and the others follow, quota
errors halve the number of working tabs for a while instead of failing shots.
"""
import asyncio, base64, json, os, re, struct, subprocess, time, zlib
import lumoguard as LG  # 1.0.3: Lumo is never drawn by the Gemini app either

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
  if (a.aspect || a.size) { gc.imageConfig = {}; if (a.aspect) gc.imageConfig.aspectRatio = a.aspect; if (a.size) gc.imageConfig.imageSize = a.size; }
  const url = `${a.api || 'https://generativelanguage.googleapis.com'}/v1beta/models/${a.model}:generateContent?key=`;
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

JUDGE_JS = r"""async (a) => {
  const parts = [];
  for (const r of (a.imgs || [])) parts.push({inlineData: {mimeType: r.mime, data: r.b64}});
  parts.push({text: a.prompt});
  const url = `${a.api || 'https://generativelanguage.googleapis.com'}/v1beta/models/${a.model}:generateContent?key=`;
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), (a.timeout || 90) * 1000);
  try {
    const r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, signal: ctl.signal,
      body: JSON.stringify({contents: [{role: 'user', parts}], generationConfig: {temperature: 0.2, responseMimeType: 'application/json'}})});
    const txt = await r.text(); let j = null; try { j = JSON.parse(txt) } catch (e) {}
    if (!r.ok) return {ok: false, status: r.status, msg: ((j && j.error && j.error.message) || txt || '').slice(0, 300)};
    const c = ((j && j.candidates) || [])[0] || {}; const ps = (c.content && c.content.parts) || [];
    return {ok: true, status: r.status, text: ps.filter(p => p.text && !p.thought).map(p => p.text).join(' ').slice(0, 4000)};
  } catch (e) { return {ok: false, status: 0, msg: String(e).slice(0, 300)} } finally { clearTimeout(t) }
}"""
GEM_JUDGE_MODELS = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-3-flash', 'gemini-2.5-flash', 'gemini-flash-latest']
CONSIST_PROMPT = ("Image 1 is the CHARACTER SHEET (the truth). Image 2 is a new storyboard frame. Rate 0-10 how exactly the main character in image 2 "
                  "matches the sheet: face and head shape (a PLAIN face without eyes / brows / mouth is correct on purpose), body shape and proportions, colours, clothing, "
                  "markings. 10 = clearly the same character; 5 = similar but noticeably different; 0 = another character or missing. "
                  "Also note visible text, watermark, grid or sheet layout copied into image 2. "
                  'Return ONLY JSON: {"score": number, "issues": "short English"}')
PICK_PROMPT = ("These {n} images are candidates for the same REFERENCE SHEET. Description: {desc}\n"
               "Pick the ONE best reference: follows the description, clean, consistent design, the whole subject clearly visible, no broken anatomy, "
               "no garbled text, no extra characters. Return ONLY JSON: {{\"best\": image number 1-{n}, \"why\": \"short English\"}}")
ACCOUNT_JS = r"""(want) => { const L = [...document.querySelectorAll('[data-identifier],[data-email]')].filter(e => e.offsetParent !== null);
  const ids = L.map(e => (e.getAttribute('data-identifier') || e.getAttribute('data-email') || '').toLowerCase());
  let i = want ? ids.indexOf(want.toLowerCase()) : -1; if (i < 0 && L.length === 1) i = 0;
  if (i >= 0) { L[i].click(); return {clicked: ids[i], n: L.length} } return {clicked: '', n: L.length} }"""

UI_STATE_JS = r"""(s) => { let h = null, cur = null;
  try { h = (typeof imageHistory !== 'undefined' && imageHistory.length) ? imageHistory.length + ':' + imageHistory[0].slice(-48) : '0' } catch (e) {}
  try { cur = (typeof currentBase64Image !== 'undefined' && currentBase64Image) ? currentBase64Image.slice(-48) : '' } catch (e) {}
  const ov = document.querySelector(s.overlay); const busy = !!(ov && !ov.classList.contains('hidden'));
  const toasts = [...document.querySelectorAll('#toast-container > *')].map(x => x.innerText.trim()).filter(Boolean).slice(-3);
  return {h, cur, busy, toasts} }"""

UI_GRAB_JS = r"""(s) => { try { if (window.ATELIER_CAPS && typeof tpCur !== 'undefined' && tpCur && tpCur.b64) return tpCur.b64 } catch (e) {}  // v2: the model's own file (PNG, not re-encoded)
  try { if (typeof currentBase64Image !== 'undefined' && currentBase64Image) return currentBase64Image } catch (e) {}
  const c = document.querySelector(s.canvas); return c ? c.toDataURL('image/jpeg', 0.95).split(',')[1] : '' }"""

ATELIER_V2_JS = r"""() => { try { const c = window.ATELIER_CAPS; if (!c || !c.multiref) return 0;
  if (window.atelierClearRefs) window.atelierClearRefs();
  try { tpCur = null } catch (e) {}                       // so the grab never returns the previous shot
  if (window.atelierSetMode) window.atelierSetMode({kind: 'free', raw: true, translate: false, rewrite: false});
  return c.maxRefs || 10 } catch (e) { return 0 } }"""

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
                'engine': self.cfg.get('img_engine') or 'auto', 'model': d.get('model', ''), 'ui_ok': d.get('ui_ok', False),
                'consist': self.cfg.get('gem_consist', True) is not False, 'size': self.cfg.get('gem_image_size', '2K'), 'account': self.cfg.get('gem_account') or '',
                'auto_cont': self.cfg.get('gem_auto_continue', True) is not False, 'auto_cont_s': int(float(self.cfg.get('gem_auto_continue_s') or 90)),
                'auto_cont_max': int(self.cfg.get('gem_auto_continue_max') if self.cfg.get('gem_auto_continue_max') is not None else 20),
                'auto_cont_n': int((getattr(self, '_autocont', None) or {}).get('n', 0))}

    def _sel(self):
        return {**GEM_SEL, **(self.cfg.get('gem_sel') or {})}

    # ---------------------------------------------------------------- page / frame
    async def _gem_frame(self, page, wait_s=45):
        """the frame that runs the app (gemini.google.com shows it inside an iframe). Clicks 'Continue' on the
        'this app was created by another person' notice. Returns (frame, has_my_app_ui)."""
        s = self._sel(); t0 = time.time(); clicked = 0; acc = 0
        while time.time() - t0 < wait_s and not self._stop:
            if 'accounts.google.' in page.url:
                if acc < 2:                       # 1.4.7: the account chooser: the remembered / the only account is clicked
                    try:
                        r = await page.evaluate(ACCOUNT_JS, self.cfg.get('gem_account') or '')
                        if r.get('clicked'):
                            acc += 1; self.log(f"gemini: account chooser -> {r['clicked']}")
                            await asyncio.sleep(4); continue
                    except Exception:
                        pass
                    acc += 1; await asyncio.sleep(3); continue    # a passing redirect through accounts.google: give it a moment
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
                await self._wait_continue('need_login', '🍌 در پنجره‌ی Chrome ربات وارد حساب گوگلی شو که اپ Gemini مال آن است، بعد «▶️ ادامه» را بزن (یک بار کافی است؛ همه‌ی تب‌ها با هم ادامه می‌دهند).',
                                          poll=lambda: asyncio.sleep(0, 'accounts.google.' not in page.url), join=True)
                continue
            if fr is not None:
                return fr, ui
            self.log(f'gemini tab {k + 1}: app did not load (try {attempt + 1}/3) -> reload')
        return None, False

    # ---------------------------------------------------------------- one item
    def _gem_refs(self, job, it, limit=6):
        out = []
        for lab, fp in self._ref_files(job, it)[:limit]:
            enc = self._gem_b64(fp)
            if enc:
                out.append((lab, fp, enc))
        return out

    @staticmethod
    def _gem_b64(fp, long=1536):
        """an image for a request: as it is when small, else a 1536 px JPEG (2K files from the upscaler would make the request too big)"""
        try:
            data = open(fp, 'rb').read()
        except OSError:
            return None
        sz = img_size(data) or (0, 0)
        if len(data) > 1_500_000 or max(sz) > long:
            try:
                import io
                from PIL import Image
                im = Image.open(io.BytesIO(data)).convert('RGB'); im.thumbnail((long, long), Image.LANCZOS)
                b = io.BytesIO(); im.save(b, 'JPEG', quality=92); return {'mime': 'image/jpeg', 'b64': base64.b64encode(b.getvalue()).decode()}
            except Exception:
                pass
        ext = os.path.splitext(fp)[1].lower()
        mime = 'image/png' if ext == '.png' else 'image/webp' if ext == '.webp' else 'image/jpeg'
        return {'mime': mime, 'b64': base64.b64encode(data).decode()}

    async def _gem_judge(self, fr, imgs, prompt):
        """a Gemini text model looks at the images (same free connection as the image model) -> dict or None"""
        if fr is None:
            return None
        dead = getattr(self, '_gem_jdead', None)
        if dead is None:
            dead = self._gem_jdead = {}
        now = time.time()
        for model in [m for m in (self.cfg.get('gem_judge_models') or GEM_JUDGE_MODELS) if dead.get(m, 0) < now]:
            try:
                r = await fr.evaluate(JUDGE_JS, {'model': model, 'imgs': imgs, 'prompt': prompt, 'timeout': 90, 'api': self.cfg.get('gem_api_base') or None})
            except Exception as e:
                self.log(f'gemini judge: {str(e)[:80]}'); return None
            if r.get('ok'):
                t = r.get('text') or ''
                m = re.search(r'\{.*\}', t, re.S)
                try:
                    return json.loads(m.group(0)) if m else None
                except Exception:
                    return None
            st, msg = r.get('status', 0), r.get('msg') or ''
            dead[model] = now + (90 if st == 429 or re.search(r'quota|rate|exhausted', msg, re.I) else 6 * 3600)
        return None

    def _gem_text(self, job, it, refs, canvas=False):
        txt = re.sub(r'\s+', ' ', LG.scrub(it['prompt'])).strip()
        if self.cfg.get('flow_face_lock', True) and (it['label'] == '00' or '00' in (it.get('refs') or []) or (it.get('sep') and it.get('kind') == 'green')) and it.get('name') != 'green_edit':
            txt = LG.plain_face(txt, add=True)          # 1.5.4: a plain face - the eyes / brows / mouth are animated layers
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
            no_size = getattr(self, '_gem_no_size', set())
            size = (self.cfg.get('gem_image_size', '2K') or '') if model not in no_size else ''
            args = {'model': model, 'prompt': self._gem_text(job, it, refs, canvas), 'refs': rr,
                    'aspect': None if canvas else job['aspect'], 'timeout': timeout, 'size': size or None, 'api': self.cfg.get('gem_api_base') or None}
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
            if st == 400 and size and re.search(r'image_?size|imageSize', msg, re.I):
                no_size.add(model); self._gem_no_size = no_size
                self.log(f'gemini: {model} has no 2K size -> its own size (the upscaler makes 2K)'); return await self._gem_direct(fr, job, it, refs, k)
            if st in (404,) or re.search(r'not found|is not supported|unknown model|does not exist|deprecat|retired', msg, re.I):
                self._gem_dead[model] = time.time() + 6 * 3600; last = f'{model}: not available'; continue
            if st == 400 and re.search(r'imageConfig|aspect_?ratio|image_config|Invalid JSON payload', msg, re.I) and not canvas:
                no_ratio.add(model); self._gem_no_ratio = no_ratio
                self.log(f'gemini: {model} refuses imageConfig -> blank-canvas trick'); return await self._gem_direct(fr, job, it, refs, k)
            if st == 429 or re.search(r'quota|rate|exhausted|too many', msg, re.I):
                self._gem_dead[model] = time.time() + float(self.cfg.get('gem_quota_cool') or 90); last = f'{model}: quota / busy'; self._gem_quota_t = time.time(); continue
            if st in (401, 403):
                raise RuntimeError('LOGIN: ' + (msg or str(st))[:120])
            if r.get('block') or r.get('finish') in ('SAFETY', 'PROHIBITED_CONTENT', 'IMAGE_SAFETY', 'BLOCKLIST', 'RECITATION'):
                raise RuntimeError(f"SAFETY: {r.get('block') or r.get('finish')} {r.get('text', '')[:100]}")
            last = f"{model}: {st} {(msg or r.get('text') or r.get('finish') or 'no image')[:140]}"
            if st == 0 and 'abort' in msg.lower():
                raise RuntimeError('TIMEOUT')
        now = time.time()
        if 'quota' not in last and any(now < v < now + 3600 for v in self._gem_dead.values()):
            last = 'quota (another model is resting after Google\'s limit) · ' + last   # 1.4.7: try again later, not an error
        raise RuntimeError(last)

    async def _gem_ui(self, page, fr, job, it, refs, k):
        """click the app like a person. Returns bytes or raises RuntimeError"""
        s = self._sel()
        if not (await fr.evaluate(APP_PROBE_JS, s)).get('app'):
            raise RuntimeError('UI: this app has no prompt / render button (only direct mode works with it)')
        # 1.5.7: Atelier v2 (multi-reference): empty its reference list first (it ADDS uploads), our exact prompt untouched,
        # every sheet uploaded, and no blank-canvas trick (its no-reference path works). Old apps: one reference as before.
        v2 = await fr.evaluate(ATELIER_V2_JS)
        if v2:
            files = [{'name': os.path.basename(fp), 'mimeType': meta['mime'], 'buffer': open(fp, 'rb').read()} for _, fp, meta in refs[:int(v2)]]
            use = refs[:int(v2)]
        elif refs:
            fp = refs[0][1]
            files = {'name': os.path.basename(fp), 'mimeType': refs[0][2]['mime'], 'buffer': open(fp, 'rb').read()}
            use = refs[:1]
        else:  # the old app's no-reference path uses the retired Imagen model: a blank canvas sends it down the working path
            w, h = (576, 1024) if job['aspect'] == '9:16' else (1024, 576)
            files = {'name': 'canvas.png', 'mimeType': 'image/png', 'buffer': blank_png(w, h)}
            use = []
        if files:
            await fr.set_input_files(s['file'], files)
            await asyncio.sleep(2.5 + (0.6 * (len(files) - 1) if isinstance(files, list) else 0))  # the app resizes uploads in a FileReader
        txt = self._gem_text(job, it, use, canvas=not use and not v2)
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
            bad = [t for t in st['toasts'] if t not in st0['toasts'] and re.search(r'fail|error|خطا|ناموفق|نشد', t, re.I)]
            if bad and not st['busy']:
                raise RuntimeError('UI: ' + bad[-1][:120])
            if not st['busy'] and st['h'] != st0['h'] and (seen_busy or time.time() - t0 > 6):
                b64 = await fr.evaluate(UI_GRAB_JS, s)
                if b64:
                    try:
                        m = await fr.evaluate("() => { try { return (window.ATELIER_CAPS && tpCur && tpCur.model) || '' } catch (e) { return '' } }")
                        if m:
                            self.log(f"gemini ui {it.get('label', '')}: {m}")
                    except Exception:
                        pass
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
        missing = set(it.get('required_refs') or []) - set(it['ref_used'])
        if missing:
            it.update(status='error', err='SHOT_REFERENCE_MISSING: ' + ', '.join(sorted(missing)))
            return fr, ui
        mode = self.cfg.get('gem_mode') or 'both'
        why = ''
        sheet = next((r[2] for r in refs if r[0] == '00'), None)
        check = (sheet is not None and not (it.get('kind') == 'ref' or (it.get('sep') and it.get('kind') != 'green'))
                 and it.get('name') != 'green_edit' and self.cfg.get('gem_consist', True))
        scores = it.setdefault('gscore', {}); redo = 0; n = 0
        gredo = it.pop('gredo', 0); redo_failed = False
        if gredo and files:          # 1.4.7: the "same character" redo waited for Google's limit: only that one image now
            want, redo = 1, 99
        while n < want:
            n += 1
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
                redo_failed = bool(redo) and n > want - redo
                break
            name, sz = self._gem_save(job, it, data, files)
            files.append(name)
            self.log(f"gemini tab {k + 1}: shot {it['label']} -> {name} ({sz[0]}x{sz[1]})")
            if check and not self._stop:          # 1.4.7: same character as the sheet? one more try when it is not
                img = self._gem_b64(os.path.join(job['out'], name))
                v = await self._gem_judge(fr, [sheet, img], CONSIST_PROMPT) if img else None
                if isinstance(v, dict) and isinstance(v.get('score'), (int, float)):
                    sc = float(v['score']); scores[name] = sc
                    self.log(f"gemini tab {k + 1}: shot {it['label']}: same character {sc:.0f}/10" + (f" ({str(v.get('issues'))[:80]})" if v.get('issues') else ''))
                    if sc < float(self.cfg.get('gem_min_consist') or 6) and redo < int(self.cfg.get('gem_consist_redo', 1) or 0):
                        redo += 1; want += 1
                        it['gcheck'] = f"شخصیت با برگه فرق داشت ({sc:.0f}/10)؛ یک بار دوباره ساخته شد"
        if scores and not it.get('pick_manual'):
            best = max((f for f in files if f in scores), key=lambda f: scores[f], default=None)
            if best:
                it['pick'] = best
        if it.get('kind') == 'ref' and job.get('pick_auto') and len(files) - base >= 2 and not it.get('pick_manual') and not self._stop:
            cand = files[base:][:4]
            imgs = [self._gem_b64(os.path.join(job['out'], f)) for f in cand]
            v = await self._gem_judge(fr, [x for x in imgs if x], PICK_PROMPT.format(n=len(cand), desc=str(it.get('prompt') or '')[:900])) if all(imgs) else None
            try:
                b = int((v or {}).get('best') or 0)
            except (TypeError, ValueError):
                b = 0
            if 1 <= b <= len(cand):
                it['pick'] = cand[b - 1]; it['pick_auto'] = True
                self.log(f"gemini: sheet {it['label']}: AI picked {cand[b - 1]} ({str((v or {}).get('why'))[:80]})")
            else:
                self.log(f"gemini: sheet {it['label']}: AI pick not available -> first image")
        if it.get('late_files'):  # Flow's late image of this shot arrived meanwhile: keep it as an extra choice
            files += [f for f in it.pop('late_files') if f not in files]
        quota_now = ('quota' in why or 'no model answered' in why) and time.time() - getattr(self, '_gem_quota_t', 0) < 180 and it.get('gq', 0) < 6 and not self._stop
        if redo_failed and redo < 99 and quota_now and len(files) > base:
            # the consistency redo hit Google's limit: keep the image, come back later for the second try
            it['gq'] = it.get('gq', 0) + 1
            it.update(status='queued', files=files, gredo=1, hold_until=time.time() + float(self.cfg.get('gem_quota_hold') or 60),
                      err='⏳ دومین تلاش برای شخصیت شبیه‌تر بعد از سقف موقت گوگل')
            self._save_jobs()
            return fr, ui
        if len(files) > base or (gredo and files):
            it.pop('redo_keep', None)
            it.update(status='done', files=files, err='')
        elif ('quota' in why or 'no model answered' in why) and time.time() - getattr(self, '_gem_quota_t', 0) < 180 and it.get('gq', 0) < 6 and not self._stop:
            # 1.4.7: Google's limit, not this shot: back in the queue for a minute, fewer tabs work at the same time
            it['gq'] = it.get('gq', 0) + 1
            it.update(status='queued', hold_until=time.time() + float(self.cfg.get('gem_quota_hold') or 60), err='⏳ سقف موقت گوگل؛ کمی بعد دوباره')
            par = getattr(self, '_gem_par', 0) or 1
            if par > 1:
                self._gem_par = max(1, par // 2); self._gem_par_t = time.time()
                self.log(f'gemini: Google limit -> {self._gem_par} tabs work at the same time for a while')
        else:
            fa = {'SAFETY': 'Gemini این پرامپت را به خاطر قوانین ایمنی نساخت؛ پرامپت را کمی عوض کن',
                  'TIMEOUT': 'Gemini دیر جواب داد (زمان تمام شد)'}
            key = next((x for x in fa if why.startswith(x)), None)
            it.update(status='error', err='🍌 ' + (fa[key] if key else 'اپ Gemini عکس نساخت: ' + why[:180]))
        self._save_jobs()
        return fr, ui

    # ---------------------------------------------------------------- phase
    # ---------------------------------------------------------------- 1.5.4: «▶️ ادامه» pressed by itself
    CONT_RX = r'^\s*(continue|ادامه|ادامه بده|متابعة|keep going|resume)\s*$'

    async def _gem_autocont(self, pages, job):
        """1.5.4 (your rule): while the Gemini app makes the pictures, «ادامه» is pressed by itself every gem_auto_continue_s
        (default 90 s), at most gem_auto_continue_max (default 20) times in a row. Both kinds: the robot's own «▶️ ادامه» when it
        waits for you, and a Continue / ادامه button the Gemini page shows. A new picture starts the count again."""
        every = max(1.0, float(self.cfg.get('gem_auto_continue_s') or 90))
        cap = int(self.cfg.get('gem_auto_continue_max') if self.cfg.get('gem_auto_continue_max') is not None else 20)
        self._autocont = {'n': 0, 'cap': cap, 'every': every, 'last': 0.0}
        done0 = sum(len(x.get('files') or []) for x in job['items'])
        while not self._stop:
            await asyncio.sleep(every)
            done = sum(len(x.get('files') or []) for x in job['items'])
            if done != done0:
                done0 = done; self._autocont['n'] = 0          # progress: the count starts again
            if self._autocont['n'] >= cap:
                if self._autocont['n'] == cap:
                    self._autocont['n'] += 1
                    self.log(f'gemini: «ادامه» was pressed {cap} times in a row without a new picture - now it waits for you')
                continue
            pressed = False
            ev = getattr(self, '_ev', None)
            if ev is not None and not ev.is_set() and self.st.get('status') in ('need_login', 'paused', 'teach'):
                ev.set(); pressed = True                         # = you pressing «▶️ ادامه» in Trilomo
                self.log(f"gemini: «▶️ ادامه» pressed by itself ({self._autocont['n'] + 1}/{cap})")
            for page in list(pages):
                try:
                    b = page.get_by_role('button', name=re.compile(self.CONT_RX, re.I)).first
                    if await b.count() and await b.is_visible():
                        await b.click(timeout=3000); pressed = True
                        self.log(f"gemini: the page's «ادامه» clicked ({self._autocont['n'] + 1}/{cap})")
                except Exception:
                    pass
            if pressed:
                self._autocont['n'] += 1; self._autocont['last'] = time.time()

    async def _gem_phase(self, ctx, job, only=None):
        """make the given items (default: every item that is not done) with the Gemini app, in gem_tabs tabs"""
        if not self.gem_url:
            for it in job['items']:
                if it['status'] != 'done' and (only is None or it in only):
                    it['err'] = (it.get('err') or '') + ' · 🍌 لینک اپ Gemini در تنظیمات ربات خالی است'
            return
        todo = [it for it in job['items'] if it['status'] != 'done' and (only is None or it in only) and it.get('kind') != 'loop']   # 1.1: loops are Flow-only
        by = {x['label']: x for x in job['items']}
        for it in list(todo):
            if it.get('name') == 'green_edit' and not any((by.get(r) or {}).get('files') for r in it.get('refs') or []):
                todo.remove(it)                               # nothing to edit: the shot itself has no image
        if not todo:
            return
        for it in todo:
            it.update(status='queued', err='', tab=None, engine='gemini')
        n = max(1, min(20, int(self.cfg.get('gem_tabs') or 3), len(todo)))
        self._gem_par = n; self._gem_par_t = time.time()
        self._set('running', f'🍌 ساخت {len(todo)} عکس با اپ Gemini در {n} تب…')
        pages = []; first_ok = asyncio.Event()
        live = ('queued', 'typing', 'waiting')
        try:
            pages.append(await ctx.new_page())

            async def worker(k, page):
                if k:                                  # 1.4.7: tab 1 logs in / opens the app first; the others follow with its cookies
                    await first_ok.wait()
                    await asyncio.sleep(0.8 * k)
                fr, ui = await self._gem_open(page, k)
                if k == 0:
                    first_ok.set()
                if fr is None:
                    self.log(f'gemini tab {k + 1}: the app did not open'); return
                self.log(f"gemini tab {k + 1}: app ready ({'with its UI' if ui else 'direct only'})")
                while not self._stop:
                    if not any(x['status'] in live for x in todo):
                        break                          # 1.4.7: this phase is finished (never wait for items of another phase)
                    if k >= getattr(self, '_gem_par', n):
                        if time.time() - getattr(self, '_gem_par_t', 0) > 240 and time.time() - getattr(self, '_gem_quota_t', 0) > 240:
                            self._gem_par = min(n, self._gem_par + max(1, n // 4)); self._gem_par_t = time.time()
                            self.log(f'gemini: back to {self._gem_par} tabs')
                        await asyncio.sleep(3); continue
                    it = self._next(job)
                    if it is None:
                        break
                    if it == 'wait':
                        await asyncio.sleep(2); continue
                    if it == 'pick':
                        await self._wait_continue('paused', '⭐ برگه‌های مرجع ساخته شدند. در Trilomo روی بهترین عکس هر برگه کلیک کن، بعد «▶️ ادامه» را بزن (یک بار کافی است).', join=True)
                        job['picked'] = True; job['picking'] = False; self._set('running', '🍌 ساخت شات‌ها با مرجع…'); continue
                    if it.get('kind') == 'loop' or it not in todo:
                        it['status'] = 'queued' if it.get('kind') != 'loop' else it['status'].replace('typing', 'queued')
                        await asyncio.sleep(1); continue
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

            async def opener():
                await first_ok.wait()
                for _ in range(n - 1):
                    pages.append(await ctx.new_page())
                await asyncio.gather(*[worker(k, p) for k, p in enumerate(pages) if k], return_exceptions=True)
            ac = asyncio.ensure_future(self._gem_autocont(pages, job)) if self.cfg.get('gem_auto_continue', True) is not False else None
            try:
                await asyncio.gather(worker(0, pages[0]), opener(), return_exceptions=True)
            finally:
                if ac is not None:
                    ac.cancel()
            for it in todo:
                if it['status'] in live:
                    it.update(status='error', err='🍌 ' + ('متوقف شد' if self._stop else 'تب‌های اپ Gemini باز نشدند (گزارش را ببین)'))
        finally:
            if not self.cfg.get('flow_keep_tabs'):
                for p in pages:
                    try:
                        await p.close()
                    except Exception:
                        pass
