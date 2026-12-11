"""MemeVault · Flow robot (v8) — storyboard IMAGES in Google Flow, in YOUR OWN Chrome.

How it works
- MemeVault opens Chrome with a SEPARATE profile (data/flow_chrome) and a local debugging port. You log in to Google
  yourself, once, in that window. The robot never sees or types a password; the login stays in that profile.
- The robot connects to that Chrome, opens several tabs (default 2), creates a Flow project in each, switches to IMAGE
  mode and sends the storyboard prompts one by one, like a person: it clicks, types, waits for the images and saves them
  into library/in_house/flow/<job>/ (so they appear in the MemeVault library automatically).

Safety (images only, nothing paid)
1) Before each prompt it confirms image mode (and refuses when the composer shows a video model such as Veo / Omni).
2) In the robot's tabs every video-generation request is BLOCKED at the network level, so even a wrong mode can never
   spend video credits. A block pauses the job and tells you.

When Flow changes its layout
- Every element has several selectors. If none matches, the robot shows an orange banner inside the Flow tab
  ("click the New project button" …), records what you clicked, and remembers it in data/flow_selectors.json.

Account note: automating a Google product may be against its terms. Use a separate Google account for the robot.
"""
import asyncio, json, os, random, re, shutil, subprocess, sys, threading, time, urllib.request

from gemapp import GemMixin  # v11.5: 🍌 Gemini app engine

FLOW_URL = 'https://labs.google/fx/tools/flow?hl=en'

# Several candidates per element, most stable first (icon ligatures and ARIA wiring are locale-independent).
DEFAULT_SEL = {
    'new_project': ["button:has(.google-symbols:text-is('add_2'))", "button:has(.google-symbols:text-is('add'))",
                    "[role='button']:has(.google-symbols:text-is('add_2'))", "[role='button']:has(.google-symbols:text-is('add'))",
                    "button:has-text('New project')"],
    'prompt': ['div[role="textbox"][data-slate-editor="true"]', 'div.ProseMirror[contenteditable="true"]',
               'div[contenteditable="true"][role="textbox"]', 'div[contenteditable="true"]', 'textarea', '[aria-label*="prompt" i]'],
    'submit': ["button:has(.google-symbols:text-is('arrow_forward'))", "button:has-text('arrow_forward')", "button[aria-label*='Send' i]", "button[aria-label*='Create' i]",
               "button:has(mat-icon:text-is('arrow_forward'))", "button:has(i:text-is('arrow_forward'))"],
    'mode_menu': ["button[aria-haspopup='menu']:has(.google-symbols:text-is('crop_9_16'))",
                  "button[aria-haspopup='menu']:has(.google-symbols:text-is('crop_16_9'))",
                  "button[aria-haspopup='menu']:has(.google-symbols:text-is('crop_square'))",
                  "button[aria-haspopup='menu']:has(.google-symbols:text-is('crop_portrait'))",
                  "button[aria-haspopup='menu']:has(.google-symbols:text-is('crop_landscape'))"],
    'image_tab': ["[role='menu'] [role='tab'][aria-controls*='IMAGE']", "[role='tab'][aria-controls*='IMAGE']",
                  "[role='menu'] [role='tab']:has-text('Image')"],
    'aspect_9:16': ["[role='tab']:text-is('9:16')"],
    'aspect_16:9': ["[role='tab']:text-is('16:9')"],
    'count_1': ["[role='tab']:text-is('x1')", "[role='tab']:text-is('1x')", "[role='menuitemradio']:text-is('1')", "[role='tab']:text-is('1')", "[role='option']:text-is('1')"],
    'count_2': ["[role='tab']:text-is('x2')", "[role='tab']:text-is('2x')", "[role='menuitemradio']:text-is('2')", "[role='tab']:text-is('2')", "[role='option']:text-is('2')"],
    # v10: reference images (Flow 'ingredients'). Same anchors gflow-cli uses (locale-independent icon ligatures).
    'ref_add': ["button[aria-haspopup='dialog']:has(.google-symbols:text-is('add_2'))", "button[aria-haspopup='dialog']:has(i:text-is('add_2'))",
                "button[aria-haspopup='dialog']:has(.google-symbols:text-is('add'))"],
    'ref_upload': ["[role='dialog'][data-state='open'] button:has(.google-symbols:text-is('upload'))", "[role='dialog'] button:has(.google-symbols:text-is('upload'))",
                   "[role='dialog'] button:has(i:text-is('upload'))", "[data-mv-picker] button:has(.google-symbols:text-is('upload'))",
                   "button:has-text('Upload media')", "button:has(.google-symbols:text-is('upload'))"],
}
TEACH_FA = {
    'new_project': 'روی دکمه‌ی «پروژه‌ی جدید / New project» کلیک کن.',
    'prompt': 'روی جعبه‌ی نوشتن پرامپت (پایین صفحه) کلیک کن.',
    'submit': 'روی دکمه‌ی ارسال (فلش →) کلیک کن. پرامپت آماده است و حالت عکس تأیید شده.',
    'mode_menu': 'روی دکمه‌ی تنظیمات کنار جعبه‌ی پرامپت کلیک کن (همان که نسبت تصویر یا حالت را نشان می‌دهد).',
    'image_tab': 'در منوی باز شده روی «Image / تصویر» کلیک کن.',
    'ref_add': 'روی دکمه‌ی «+» کنار جعبه‌ی پرامپت کلیک کن (همان که عکس مرجع / Ingredient اضافه می‌کند).',
    'ref_upload': 'در پنجره‌ی باز شده روی دکمه‌ی «Upload / آپلود» کلیک کن تا ربات عکس مرجع را بدهد.',
}
UPLOAD_ROUTE_RX = re.compile(r'upload(User)?Image|:upload', re.I)
CONSENT_SEL = 'flow-upload-consent-dialog'
PICKER_SEARCH = '#add-menu-input'
# reference thumbnails already sitting in the composer (prompt box container)
CHIPS_JS = r"""(sels) => {
  let box = null; for (const s of sels) { try { box = document.querySelector(s); } catch (e) {} if (box) break; }
  if (!box) return -1;
  let el = box; for (let i = 0; i < 7 && el.parentElement; i++) { el = el.parentElement; if (el.querySelectorAll('button').length >= 3) break; }
  return [...el.querySelectorAll('img')].filter(i => i.offsetParent !== null).length;
}"""
CLEAR_CHIPS_JS = r"""(sels) => {
  let box = null; for (const s of sels) { try { box = document.querySelector(s); } catch (e) {} if (box) break; }
  if (!box) return 0;
  let el = box; for (let i = 0; i < 7 && el.parentElement; i++) { el = el.parentElement; if (el.querySelectorAll('button').length >= 3) break; }
  let n = 0;
  for (const b of [...el.querySelectorAll('button')]) {
    const ic = (b.querySelector('.google-symbols, i, mat-icon') || {}).textContent || '';
    if (/^(close|cancel|clear)$/.test(ic.trim()) && b.closest('div') && b.closest('div').querySelector('img')) { b.click(); n++; }
  }
  return n;
}"""
CLOSE_SEL = ["[role='dialog']:has(a[href*='changelog']) button", "[role='dialog'] button:has(.google-symbols:text-is('close'))",
             "button[aria-label='Accept all']", "button[aria-label='I agree']"]

VIDEO_URL_RX = re.compile(r'GenerateVideo|/video:|videoGenerat|generate_?video', re.I)
VIDEO_BODY_RX = re.compile(r'veo[_\-\s]?\d|omni[_\-\s]?(flash|\d)|VIDEO_GENERATION', re.I)
ROUTE_RX = re.compile(r'(aisandbox|batchexecute|/trpc/|[Vv]ideo)')
FIFE_RX = re.compile(r'"fifeUrl"\s*:\s*"([^"]+)"|(https:(?:\\?/){2}lh\d\.googleusercontent\.com/[^"\\\s,\]\)]+)')
ERR_RX = re.compile(r"fail|error|policy|unable|couldn.?t|can.?t generate|try again|limit|quota|blocked", re.I)

GUARD_JS = r"""(sels) => {
  let box = null; for (const s of sels) { try { box = document.querySelector(s); } catch (e) {} if (box) break; }
  if (!box) return 'unknown';
  let el = box; for (let i = 0; i < 6 && el.parentElement; i++) el = el.parentElement;
  const t = el.innerText || '';
  if (/Nano Banana|Imagen/i.test(t)) return 'image';
  if (/\bVeo\b|Omni\s*Flash|\bOmni\b/i.test(t)) return 'video';
  return 'unknown';
}"""

TEACH_JS = r"""(msg) => new Promise(res => {
  const old = document.getElementById('__mv_teach'); if (old) old.remove();
  const bar = document.createElement('div'); bar.id = '__mv_teach';
  bar.setAttribute('style', 'position:fixed;z-index:2147483647;top:14px;left:50%;transform:translateX(-50%);background:linear-gradient(90deg,#ffc35c,#ff8a4c,#ff5f8f);color:#1b1b1b;font:700 16px Tahoma,Segoe UI,sans-serif;padding:12px 20px;border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.35);direction:rtl;max-width:82vw;pointer-events:none;line-height:1.8');
  bar.textContent = '🤖 ربات MemeVault: ' + msg; document.documentElement.appendChild(bar);
  const q = s => s.replace(/(["\\])/g, '\\$1');
  function cands(el) {
    const out = [], tag = el.tagName.toLowerCase();
    const al = el.getAttribute('aria-label'); if (al) out.push(`${tag}[aria-label="${q(al)}"]`);
    const ic = el.querySelector('.google-symbols, .material-symbols-outlined, .material-icons, mat-icon');
    const it = ic ? ic.textContent.trim() : '';
    if (it && /^[a-z0-9_]{2,40}$/.test(it)) out.push(`${tag}:has(${ic.classList.contains('google-symbols') ? '.google-symbols' : ic.tagName.toLowerCase()}:text-is('${it}'))`);
    const ac = el.getAttribute('aria-controls'); if (ac) { const m = ac.match(/[A-Z_]{3,}$/); if (m) out.push(`[role="${el.getAttribute('role') || 'tab'}"][aria-controls$="${m[0]}"]`); }
    if (el.isContentEditable || el.getAttribute('role') === 'textbox') { if (el.dataset && el.dataset.slateEditor) out.push('div[role="textbox"][data-slate-editor="true"]'); out.push(`${tag}[contenteditable="true"]`); }
    if (el.id && !/[0-9:]/.test(el.id)) out.push('#' + CSS.escape(el.id));
    const tx = (el.innerText || '').trim(); if (tx && tx.length < 30 && tx.indexOf('\n') < 0) out.push(`${tag}:has-text("${q(tx)}")`);
    const p = []; let e = el;
    for (let k = 0; e && k < 7 && e !== document.body; k++) { let s = e.tagName.toLowerCase(); const par = e.parentElement;
      if (par) { const same = [...par.children].filter(c => c.tagName === e.tagName); if (same.length > 1) s += `:nth-of-type(${same.indexOf(e) + 1})`; }
      p.unshift(s); e = par; }
    out.push(p.join(' > '));
    return out;
  }
  const grab = ev => {
    const el = ev.target.closest('button,[role=button],[role=tab],[role=menuitem],[role=textbox],[contenteditable=true],textarea,a') || ev.target;
    // hold the click: the robot learns this element first, then clicks it itself (a click may navigate away)
    ev.preventDefault(); ev.stopImmediatePropagation();
    ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'].forEach(t => document.removeEventListener(t, t === 'click' ? grab : stop, true));
    document.querySelectorAll('[data-mv-teach]').forEach(x => x.removeAttribute('data-mv-teach'));
    el.setAttribute('data-mv-teach', '1'); bar.remove(); res(cands(el));
  };
  const stop = ev => { if (!ev.target.closest('#__mv_teach')) { ev.preventDefault(); ev.stopImmediatePropagation(); } };
  ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(t => document.addEventListener(t, stop, true));
  document.addEventListener('click', grab, true);
})"""

# v11.1: focus the prompt editor WITHOUT a mouse click (reference thumbnails can sit on top of it) and put the caret at the end
FOCUS_JS = r"""(el) => {
  try { el.scrollIntoView({block: 'center'}); } catch (e) {}
  el.focus();
  if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') { const n = el.value.length; el.setSelectionRange(n, n); return document.activeElement === el; }
  const r = document.createRange(); r.selectNodeContents(el); r.collapse(false);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  return el === document.activeElement || el.contains(document.activeElement);
}"""
SELECT_ALL_JS = r"""(el) => { el.focus();
  if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') { el.select(); return true; }
  const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); return true; }"""
TEXT_JS = r"""(el) => (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') ? el.value : (el.innerText || '')"""
PASTE_JS = r"""(el, t) => { el.focus(); const dt = new DataTransfer(); dt.setData('text/plain', t);
  el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); return true; }"""
EXEC_JS = r"""(el, t) => { el.focus(); return document.execCommand('insertText', false, t); }"""
# heuristics used before ever asking the user to click (Flow changes its layout often)
FIND_JS = r"""(kind) => {
  const vis = e => { const r = e.getBoundingClientRect(); const st = getComputedStyle(e); return r.width > 4 && r.height > 4 && st.visibility !== 'hidden' && st.display !== 'none'; };
  const ic = e => [...e.querySelectorAll('.google-symbols, .material-symbols-outlined, .material-icons, mat-icon, i')].map(x => (x.textContent || '').trim()).join(' ');
  const mark = e => { document.querySelectorAll('[data-mv-find]').forEach(x => x.removeAttribute('data-mv-find')); if (!e) return false; e.setAttribute('data-mv-find', kind); return true; };
  const eds = [...document.querySelectorAll('[contenteditable="true"], textarea')].filter(vis).filter(e => !e.closest('[role=dialog]') && e.id !== 'add-menu-input');
  eds.sort((a, b) => { const A = a.getBoundingClientRect(), B = b.getBoundingClientRect(); return (B.width * B.height + B.top) - (A.width * A.height + A.top); });
  const ed = eds[0];
  if (kind === 'prompt') return mark(ed);
  const btns = [...document.querySelectorAll('button, [role=button]')].filter(vis).filter(b => !b.closest('[role=dialog]'));
  const near = b => { if (!ed) return 1e9; const a = ed.getBoundingClientRect(), r = b.getBoundingClientRect(); return Math.hypot((r.left + r.right) / 2 - (a.left + a.right) / 2, (r.top + r.bottom) / 2 - (a.top + a.bottom) / 2); };
  let c = [];
  if (kind === 'submit') c = btns.filter(b => /(^|\s)(arrow_forward|send|arrow_upward|north)(\s|$)/.test(ic(b)) || /^(send|create|generate|submit)/i.test(b.getAttribute('aria-label') || ''));
  if (kind === 'new_project') c = btns.filter(b => /new project/i.test(b.innerText || '') || /(^|\s)(add_2|add)(\s|$)/.test(ic(b)));
  if (kind === 'ref_add') c = btns.filter(b => b.getAttribute('aria-haspopup') === 'dialog' || /(^|\s)(add_2|add|add_photo_alternate|image|attach_file)(\s|$)/.test(ic(b))).filter(b => near(b) < 700);
  if (kind === 'mode_menu') c = btns.filter(b => b.getAttribute('aria-haspopup') === 'menu' && (/crop_|tune|settings/.test(ic(b)) || /Nano Banana|Imagen|Veo|Omni/i.test(b.innerText || ''))).filter(b => near(b) < 900);
  c.sort((a, b) => near(a) - near(b));
  return mark(c[0]);
}"""
CONSENT_BTN_JS = r"""(sel) => { const d = document.querySelector(sel); if (!d) return 'none';
  const bs = [...d.querySelectorAll('button, [role=button]')].filter(b => !b.disabled);
  const yes = bs.find(b => /agree|accept|continue|confirm|got it|allow|^ok$|understand|موافق|تأیید|قبول/i.test((b.innerText || b.getAttribute('aria-label') || '').trim()))
           || bs.filter(b => !/cancel|close|no thanks|decline|لغو|بستن/i.test(b.innerText || '')).pop();
  if (!yes) return 'nobutton'; yes.click(); return 'clicked'; }"""
# v11.2: the 2026 asset picker (left nav, 'Search assets', list rows, preview, 'Add to prompt'). A new upload is NOT auto-selected.
PICKER_JS = r"""() => { document.querySelectorAll('[data-mv-picker]').forEach(x => x.removeAttribute('data-mv-picker'));
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const inp = [...document.querySelectorAll('input')].filter(i => vis(i) && (i.id === 'add-menu-input' || /search/i.test((i.placeholder || '') + ' ' + (i.getAttribute('aria-label') || ''))));
  for (const i of inp) { let el = i;
    for (let k = 0; k < 9 && el.parentElement; k++) { el = el.parentElement;
      const t = [...el.querySelectorAll('button')].map(b => (b.innerText || '').toLowerCase()).join('|');
      if (/add to prompt|upload/.test(t)) { el.setAttribute('data-mv-picker', '1'); return true; } } }
  return false; }"""
ROW_JS = r"""(a) => { const [stem, prefix] = a; document.querySelectorAll('[data-mv-row]').forEach(x => x.removeAttribute('data-mv-row'));
  const root = document.querySelector('[data-mv-picker]') || document.body;
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const S = stem.toLowerCase(), P = prefix.toLowerCase(); let best = null, bs = 0;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
  const cand = [];
  while ((n = w.nextNode())) { const t = (n.textContent || '').trim().toLowerCase(); if (!t) continue;
    const sc = t.includes(S) ? 3 : t.startsWith(P) ? 2 : 0; if (sc) cand.push([n.parentElement, sc]); }
  root.querySelectorAll('[title],[aria-label],img[alt]').forEach(e => { const t = ((e.getAttribute('title') || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('alt') || '')).toLowerCase();
    if (t.includes(S)) cand.push([e, 3]); });
  for (const [e0, sc] of cand) { let e = e0;
    for (let k = 0; k < 6 && e && e !== root; k++) { if (e.matches('button,[role=option],[role=row],[role=gridcell],[role=listitem],li,[tabindex]')) break; e = e.parentElement; }
    if (!e || e === root || !vis(e)) continue;
    if (e.matches('input,textarea')) continue;
    if (sc > bs) { best = e; bs = sc; } }
  if (!best) return 'none';
  best.setAttribute('data-mv-row', '1'); best.scrollIntoView({block: 'center'});
  const im = best.querySelector('img'); return (im && im.naturalWidth > 0) ? 'ready' : 'loading'; }"""
ADDP_JS = r"""() => { document.querySelectorAll('[data-mv-addp]').forEach(x => x.removeAttribute('data-mv-addp'));
  const root = document.querySelector('[data-mv-picker]') || document;
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const bs = [...root.querySelectorAll('button,[role=button]')].filter(vis);
  const b = bs.find(b => /^\s*(add to prompt|add to|افزودن)/i.test(b.innerText || '')) || bs.find(b => /^\s*(add|insert|use|select|done)\s*$/i.test(b.innerText || ''));
  if (!b) return 'none'; b.setAttribute('data-mv-addp', '1');
  return (b.disabled || b.getAttribute('aria-disabled') === 'true') ? 'disabled' : 'ok'; }"""
PICKER_OPEN_JS = r"""() => !!document.querySelector('[data-mv-picker]') && (() => { const r = document.querySelector('[data-mv-picker]').getBoundingClientRect(); return r.width > 0 && r.height > 0; })()"""
GEN_STRICT_RX = re.compile(r'batchGenerateImages|generateImages?\b|GenerateImage|runImageFx', re.I)
GEN_URL_RX = re.compile(r'batchGenerateImages|generateImages?|GenerateImage|flowMedia:|runImageFx', re.I)

IMGS_JS = r"""() => [...document.images].filter(i => i.naturalWidth >= 256 && i.naturalHeight >= 256 && /^(https?:|blob:|data:image)/.test(i.currentSrc || i.src)
  && !i.closest('[role=dialog],[role=listbox],[role=menu],[data-mv-picker],flow-upload-consent-dialog')).map(i => i.currentSrc || i.src)"""
FETCH_JS = r"""async (u) => { const r = await fetch(u); const b = new Uint8Array(await r.arrayBuffer()); let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
  return [btoa(s), r.headers.get('content-type') || ''] }"""


# v11.5: gallery tiles with the text around them (alt / aria / caption) -> a late image finds its shot by its prompt
TILES_JS = r"""() => [...document.images].filter(i => i.naturalWidth >= 200 && i.naturalHeight >= 200 && /^(https?:|blob:|data:image)/.test(i.currentSrc || i.src)
  && !i.closest('[role=dialog],[role=listbox],[role=menu],[data-mv-picker],flow-upload-consent-dialog')).map(i => {
  let t = [i.alt, i.title, i.getAttribute('aria-label')].filter(Boolean).join(' | '), n = i;
  for (let k = 0; k < 5 && n && t.length < 80; k++) { n = n.parentElement; if (!n) break;
    t += ' | ' + [n.getAttribute('aria-label'), n.getAttribute('title'), n.getAttribute('data-prompt')].filter(Boolean).join(' | ');
    const it = (n.innerText || '').trim(); if (it.length > 30 && it.length < 1500) { t += ' | ' + it; break } }
  return [i.currentSrc || i.src, t.slice(0, 1600)] })"""
# v11.5: Flow's own 'Try again' / 'Retry' on a failed tile (new ones only, the ones present at submit are marked)
TRY_MARK_JS = r"""() => { document.querySelectorAll('button,[role=button]').forEach(b => { if (/^\s*(try again|retry|regenerate|تلاش دوباره)\s*$/i.test(b.innerText || b.getAttribute('aria-label') || '')) b.setAttribute('data-mv-oldtry', '1') }) }"""
TRY_FIND_JS = r"""() => { document.querySelectorAll('[data-mv-try]').forEach(x => x.removeAttribute('data-mv-try'));
  const bs = [...document.querySelectorAll('button,[role=button]')].filter(b => !b.hasAttribute('data-mv-oldtry') && !b.disabled
    && /^\s*(try again|retry|regenerate|تلاش دوباره)\s*$/i.test(b.innerText || b.getAttribute('aria-label') || '')
    && (() => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 })());
  if (!bs.length) return false; bs[bs.length - 1].setAttribute('data-mv-try', '1'); return true }"""


def _unesc(u):
    u = u.replace('\\/', '/')
    return re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), u)


def _norm(s):
    s = _unesc(s or '').replace('\\n', ' ').replace('\\"', '"')
    return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()


def _shingles(txt):
    w = _norm(txt).split()
    if len(w) < 5:
        return {' '.join(w)} if w else set()
    return {' '.join(w[k:k + 5]) for k in range(0, len(w) - 4, 2)}


def _safe(s, n=40):
    s = re.sub(r'[^\w\- ]+', '', s or '', flags=re.U).strip().replace(' ', '_')
    return (s or 'job')[:n]


def chrome_candidates():
    env = os.environ.get
    c = []
    if os.name == 'nt':
        for base in (env('PROGRAMFILES'), env('PROGRAMFILES(X86)'), env('LOCALAPPDATA')):
            if base:
                c += [os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe')]
        for base in (env('PROGRAMFILES(X86)'), env('PROGRAMFILES')):
            if base:
                c += [os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe')]
    elif sys.platform == 'darwin':
        c += ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']
    for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge'):
        p = shutil.which(n)
        if p:
            c.append(p)
    return c


class FlowBot(GemMixin):
    def __init__(self, cfg, data_dir, out_root_fn, log=print):
        self.cfg, self.data_dir, self.out_root_fn, self.logp = cfg, data_dir, out_root_fn, log
        self.profile = os.path.join(data_dir, 'flow_chrome')
        self.sel_p = os.path.join(data_dir, 'flow_selectors.json')
        self.jobs_p = os.path.join(data_dir, 'flow_jobs.json')
        self.st = {'status': 'idle', 'msg_fa': '', 'job': None, 'log': []}
        self.jobs = self._load(self.jobs_p, [])
        self._thread = self._loop = self._ev = None
        self._stop = False
        self._teach_lock = None
        self._chrome_proc = None

    # ------------------------------------------------------------------ small helpers
    @staticmethod
    def _load(p, d):
        try:
            return json.load(open(p, encoding='utf-8'))
        except Exception:
            return d

    def _save_jobs(self):
        try:
            json.dump(self.jobs[-20:], open(self.jobs_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass

    def log(self, m):
        line = time.strftime('%H:%M:%S ') + m
        self.st['log'] = (self.st['log'] + [line])[-60:]
        try:
            self.logp('[flow] ' + m)
        except Exception:
            pass

    def _set(self, status, msg=''):
        self.st['status'] = status; self.st['msg_fa'] = msg
        if msg:
            self.log(f'{status}: {msg}')

    @property
    def port(self):
        return int(self.cfg.get('flow_cdp_port') or 9333)

    @property
    def url(self):
        return self.cfg.get('flow_url') or FLOW_URL

    def selectors(self, key):
        learned = self._load(self.sel_p, {}).get(key) or []
        return list(dict.fromkeys(learned + DEFAULT_SEL.get(key, [])))

    def learn(self, key, sel):
        d = self._load(self.sel_p, {})
        d[key] = list(dict.fromkeys([sel] + (d.get(key) or [])))[:5]
        json.dump(d, open(self.sel_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        self.log(f'learned {key}: {sel}')

    def reset_selectors(self):
        try:
            os.remove(self.sel_p)
        except OSError:
            pass

    # ------------------------------------------------------------------ Chrome
    def cdp_alive(self):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{self.port}/json/version', timeout=1.2) as r:
                return 'webSocketDebuggerUrl' in r.read().decode('utf-8', 'ignore')
        except Exception:
            return False

    def chrome_path(self):
        p = self.cfg.get('flow_chrome') or ''
        if p and os.path.exists(p):
            return p
        for c in chrome_candidates():
            if os.path.exists(c):
                return c
        return ''

    def open_chrome(self):
        """Start (or reuse) the robot's own Chrome window with a separate profile and a local debugging port."""
        if self.cdp_alive():
            return {'ok': True, 'already': True}
        exe = self.chrome_path()
        if not exe:
            return {'ok': False, 'error': 'CHROME_NOT_FOUND'}
        os.makedirs(self.profile, exist_ok=True)
        args = [exe, f'--remote-debugging-port={self.port}', '--remote-debugging-address=127.0.0.1', f'--user-data-dir={self.profile}',
                '--no-first-run', '--no-default-browser-check', '--disable-features=Translate', self.url]
        args[1:1] = list(self.cfg.get('flow_chrome_args') or [])
        kw = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
        if os.name == 'nt':
            kw['creationflags'] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP: survives MemeVault restarts
        self._chrome_proc = subprocess.Popen(args, **kw)
        for _ in range(40):
            if self.cdp_alive():
                return {'ok': True}
            time.sleep(0.5)
        return {'ok': False, 'error': 'CHROME_NO_DEBUG_PORT'}

    @staticmethod
    def ensure_playwright():
        try:
            import playwright.async_api  # noqa
            return True
        except ImportError:
            pass
        r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', 'playwright'], capture_output=True, timeout=600)
        import importlib
        importlib.invalidate_caches()
        try:
            import playwright.async_api  # noqa
            return True
        except ImportError:
            raise RuntimeError('PLAYWRIGHT_INSTALL_FAILED: ' + (r.stderr or b'').decode('utf-8', 'ignore')[-300:])

    # ------------------------------------------------------------------ public control (called from HTTP threads)
    def state(self):
        j = self.st.get('job')
        return {**self.st, 'chrome': {'alive': self.cdp_alive(), 'path': self.chrome_path()},
                'running': bool(self._thread and self._thread.is_alive()), 'job': j, 'gem': self.gem_state(),
                'history': [{'id': x['id'], 'title': x['title'], 'done': sum(1 for i in x['items'] if i['status'] == 'done'), 'n': len(x['items'])} for x in self.jobs[-8:]][::-1]}

    def start(self, title, prompts, tabs=2, aspect='9:16', per=1, pick_pause=False, engine=None):
        if self._thread and self._thread.is_alive():
            raise RuntimeError('BUSY')
        prompts = [p for p in prompts if (p.get('prompt') or '').strip()][:60]
        if not prompts:
            raise RuntimeError('NO_PROMPTS')
        jid = time.strftime('%Y%m%d_%H%M%S')
        while any(x['id'] == jid for x in self.jobs):
            jid = jid[:15] + '_' + str(int(jid[16:] or 1) + 1)
        out = os.path.join(self.out_root_fn(), 'in_house', 'flow', f'{jid}_{_safe(title)}')
        os.makedirs(out, exist_ok=True)
        job = {'id': jid, 'title': title or 'storyboard', 'out': out, 'tabs': max(1, min(4, int(tabs or 2))), 'aspect': aspect if aspect in ('9:16', '16:9') else '9:16',
               'per': 2 if int(per or 1) == 2 else 1, 'created': time.time(), 'source_id': None, 'pick_pause': bool(pick_pause),
               'engine': engine if engine in ('auto', 'flow', 'gemini') else (self.cfg.get('img_engine') or 'auto'),
               'items': [{'n': p.get('n', i + 1), 'label': str(p.get('label') or p.get('n', i + 1)), 'prompt': p['prompt'].strip(), 'status': 'queued', 'files': [], 'err': '', 'tab': None,
                          'kind': 'ref' if p.get('kind') == 'ref' else 'shot', 'name': str(p.get('name') or '')[:60],
                          'refs': [str(r) for r in (p.get('refs') or [])][:6], 'ref_used': [], 'ref_err': ''} for i, p in enumerate(prompts)]}
        labels = {it['label'] for it in job['items']}
        for it in job['items']:
            it['refs'] = [r for r in it['refs'] if r in labels and r != it['label']]
        # reference sheets first, so the shots can use them
        job['items'].sort(key=lambda it: 0 if it['kind'] == 'ref' else 1)
        self.jobs.append(job); self._save_jobs()
        self.st['job'] = job; self._stop = False
        self._set('starting', 'در حال آماده‌سازی…')
        self._thread = threading.Thread(target=self._thread_main, args=(job,), daemon=True)
        self._thread.start()
        return job

    def retry_failed(self, jid, engine=None):
        job = next((x for x in self.jobs if x['id'] == jid), None)
        if not job:
            raise RuntimeError('NO_JOB')
        if self._thread and self._thread.is_alive():
            raise RuntimeError('BUSY')
        if engine in ('auto', 'flow', 'gemini'):
            job['engine'] = engine  # v11.5: '🍌 make the failed ones with the Gemini app'
        for it in job['items']:
            if it['status'] != 'done':
                it.update(status='queued', err='', ref_err='', tries=0)
        job['picking'] = False
        self.st['job'] = job; self._stop = False
        self._set('starting', 'دوباره…')
        self._thread = threading.Thread(target=self._thread_main, args=(job,), daemon=True); self._thread.start()
        return job

    def pick(self, jid, label, name):
        """⭐ choose which image of an item is used (as reference for later shots and in the rough cut)."""
        job = next((x for x in self.jobs if x['id'] == jid), None)
        it = next((i for i in (job or {}).get('items', []) if i['label'] == str(label)), None)
        if not it or name not in (it.get('files') or []):
            raise RuntimeError('NO_ITEM')
        it['pick'] = name; it['pick_manual'] = True; self._save_jobs()
        return True

    def cont(self):
        if self._loop and self._ev:
            self._loop.call_soon_threadsafe(self._ev.set)
        return True

    def stop(self):
        self._stop = True
        self.cont()
        return True

    def file_path(self, jid, name):
        job = next((x for x in self.jobs if x['id'] == jid), None)
        if not job or os.path.basename(name) != name:
            return None
        p = os.path.join(job['out'], name)
        return p if os.path.isfile(p) else None

    # ------------------------------------------------------------------ worker thread
    def _thread_main(self, job):
        try:
            self.ensure_playwright()
            loop = asyncio.new_event_loop(); self._loop = loop
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._run(job))
        except Exception as e:
            self._set('error', f'خطا: {e}')
        finally:
            self._save_jobs()
            try:
                self._loop.close()
            except Exception:
                pass
            self._loop = None

    async def _wait_continue(self, status, msg, poll=None, max_s=1800):
        """Pause until the user presses Continue in MemeVault (or poll() becomes true).
        Several tabs may need the user at once: they queue up and are shown one after another."""
        if getattr(self, '_wait_lock', None) is None:
            self._wait_lock = asyncio.Lock()
        async with self._wait_lock:
            if poll:
                try:
                    if await poll():
                        return
                except Exception:
                    pass
            await self._wait_inner(status, msg, poll, max_s)

    async def _wait_inner(self, status, msg, poll, max_s):
        self._ev = asyncio.Event(); self._set(status, msg)
        t0 = time.time()
        while not self._ev.is_set() and not self._stop and time.time() - t0 < max_s:
            if poll:
                try:
                    if await poll():
                        break
                except Exception:
                    pass
            try:
                await asyncio.wait_for(self._ev.wait(), 3)
            except asyncio.TimeoutError:
                pass
        if self._stop:
            raise asyncio.CancelledError()

    async def _run(self, job):
        from playwright.async_api import async_playwright
        if not self.cdp_alive():
            r = await asyncio.get_running_loop().run_in_executor(None, self.open_chrome)
            if not r.get('ok'):
                self._set('error', {'CHROME_NOT_FOUND': 'Chrome پیدا نشد. Google Chrome را نصب کن یا مسیرش را در config.json در flow_chrome بنویس.',
                                    'CHROME_NO_DEBUG_PORT': 'Chrome باز شد ولی پورت ربات جواب نداد. همه‌ی پنجره‌های Chrome ربات را ببند و دوباره امتحان کن.'}.get(r.get('error'), str(r)))
                return
        self._teach_lock = asyncio.Lock(); self._wait_lock = asyncio.Lock()
        engine = job.get('engine') or self.cfg.get('img_engine') or 'auto'
        if engine == 'auto' and not self.gem_url:
            engine = 'flow'
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(f'http://127.0.0.1:{self.port}')
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            pages = []
            try:
                if engine == 'gemini':  # v11.5: Gemini app only - Flow is not opened at all
                    await self._gem_phase(ctx, job)
                    self._finish_msg(job); return
                first = await ctx.new_page(); pages.append(first)
                await self._goto(first)
                if not await self._logged_in(first, 15):
                    auto_wait = float(self.cfg.get('flow_login_wait_auto') or 300) if engine == 'auto' else 1800
                    await self._wait_continue('need_login', 'در پنجره‌ی Chrome ربات وارد حساب گوگل شو (ترجیحاً یک حساب جدا) و صفحه‌ی Google Flow را باز کن. وقتی صفحه‌ی پروژه‌ها را دیدی «▶️ ادامه» را بزن.'
                                              + (f' (اگر تا {int(auto_wait // 60)} دقیقه وارد نشوی، همه با 🍌 اپ Gemini ساخته می‌شوند.)' if engine == 'auto' else ''),
                                              poll=lambda: self._logged_in(first, 1), max_s=auto_wait)
                    if engine == 'auto' and not await self._logged_in(first, 2) and not self._stop:
                        self.log('auto: Flow is not logged in -> everything goes to the Gemini app')
                        await self._gem_phase(ctx, job); self._finish_msg(job); return
                    await self._goto(first)
                if job.get('projects') and self._missing(job) and self.cfg.get('flow_final_sync', True):  # 🔁 retry: first collect what Flow already made
                    self._set('running', 'اول عکس‌هایی که Flow قبلاً ساخته جمع می‌شوند…')
                    await self._sync(first, job, job['projects'])
                self._set('running', f"در حال ساخت با {job['tabs']} تب…")
                for it in job['items']:
                    if it['status'] != 'done':
                        it['status'] = 'queued'
                queue = job
                for _ in range(job['tabs'] - 1):
                    pages.append(await ctx.new_page())
                workers = [asyncio.create_task(self._worker(i, p, job, queue)) for i, p in enumerate(pages)]
                await asyncio.gather(*workers, return_exceptions=True)
                for it in job['items']:
                    if it['status'] in ('queued', 'typing', 'waiting'):
                        it.update(status='error', err=it.get('err') or ('متوقف شد' if self._stop else 'تب‌ها آماده نشدند (گزارش پایین را ببین)'))
                if not self._stop and self._missing(job) and self.cfg.get('flow_final_sync', True):
                    self._set('running', 'بررسی آخر: عکس‌هایی که Flow دیرتر ساخته جمع می‌شوند…')
                    await self._sync(first, job, [p.url for p in pages if '/project/' in p.url] or job.get('projects') or [])
                if engine == 'auto' and not self._stop and any(x['status'] != 'done' for x in job['items']):
                    left = [x for x in job['items'] if x['status'] != 'done']
                    self.log(f'auto: {len(left)} item(s) Flow could not make -> Gemini app')
                    for x in left:
                        x['flow_err'] = x.get('err', '')
                    await self._gem_phase(ctx, job, only=left)
                self._finish_msg(job)
            except asyncio.CancelledError:
                self._set('stopped', 'متوقف شد.')
            finally:
                self._save_jobs()
                if not self.cfg.get('flow_keep_tabs'):
                    for p in pages:
                        try:
                            await p.close()
                        except Exception:
                            pass
                try:
                    await browser.close()  # over CDP this only disconnects; the user's Chrome stays open
                except Exception:
                    pass

    def _finish_msg(self, job):
        done = sum(1 for i in job['items'] if i['status'] == 'done')
        g = sum(1 for i in job['items'] if i['status'] == 'done' and i.get('engine') == 'gemini')
        if self._stop:
            self._set('stopped', f'متوقف شد. {done} از {len(job["items"])} ساخته شد.')
        else:
            bad = len(job['items']) - done
            self._set('done', f'تمام شد: {done} از {len(job["items"])} شات ساخته شد' + (f' ({g} تا با 🍌 اپ Gemini)' if g else '') + (f'، {bad} مورد خطا دارد («🔁 دوباره برای خطاها»).' if bad else '.') + ' عکس‌ها در کتابخانه‌ی «🎨 ساخته‌های من» (in_house/flow) هم هستند.')

    @staticmethod
    def _missing(job):
        return [x for x in job['items'] if x['status'] != 'done' and x.get('sent_txt') and not x.get('redo_keep')]

    async def _sync(self, page, job, urls):
        """open the project page(s) again: Flow's media list carries every image with its prompt -> late images find their shot"""
        async def on(resp):
            try:
                ct = (resp.headers or {}).get('content-type', '')
                if not re.search(r'json|text|javascript|protobuf', ct) or resp.request.resource_type in ('stylesheet', 'script'):
                    return
                body = await resp.text()
            except Exception:
                return
            found = [(m.start(), _unesc(m.group(1) or m.group(2))) for m in FIFE_RX.finditer(body)]
            found = [(p_, u) for p_, u in found if not ('/a/' in u or '/a-/' in u or os.path.basename(u.split('?')[0]).startswith('mv'))]
            for p_, it in self._owners(job, body, found).items():
                if it['status'] != 'done':
                    tasks.append(asyncio.ensure_future(self._rescue(page, 0, job, it, [u for q, u in found if q == p_])))
        tasks = []
        page.on('response', on)
        try:
            for u in list(dict.fromkeys(urls))[:4]:
                if self._stop or not self._missing(job):
                    break
                try:
                    await page.goto(u, wait_until='domcontentloaded', timeout=60000)
                except Exception as e:
                    self.log(f'sync: {str(e)[:80]}'); continue
                await asyncio.sleep(8)
                try:  # v11.5: tiles that show their prompt in the page
                    for src, txt in await page.evaluate(TILES_JS):
                        it = self._match(job, txt, strict=True) if txt else None
                        if it is not None and it['status'] != 'done' and src.split('=')[0] not in (it.get('bases') or []):
                            tasks.append(asyncio.ensure_future(self._rescue(page, 0, job, it, [src])))
                except Exception:
                    pass
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            page.remove_listener('response', on)
        n = sum(1 for x in job['items'] if x.get('rescued'))
        if n:
            self.log(f'sync: {n} shot(s) got their late image')

    async def _goto(self, page):
        try:
            await page.goto(self.url, wait_until='domcontentloaded', timeout=60000)
        except Exception as e:
            self.log(f'goto: {e}')
        await self._sleep(1.5, 3)
        await self._dismiss(page)

    async def _logged_in(self, page, wait_s):
        if 'accounts.google.' in page.url:
            return False
        t0 = time.time()
        while True:
            for key in ('new_project', 'prompt'):
                if await self._find(page, key, 0):
                    return True
            if time.time() - t0 >= wait_s:
                return False
            await asyncio.sleep(1)

    @staticmethod
    async def _sleep(a, b):
        await asyncio.sleep(random.uniform(a, b))

    async def _dismiss(self, page):
        try:
            probe = await page.evaluate("() => getComputedStyle(document.body).pointerEvents")
        except Exception:
            probe = ''
        for s in CLOSE_SEL:
            try:
                loc = page.locator(s).first
                if await loc.is_visible(timeout=300):
                    await loc.click(timeout=2000); await asyncio.sleep(0.6)
            except Exception:
                pass
        if probe == 'none':
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass

    async def _find(self, page, key, timeout_s=8):
        t0 = time.time()
        while True:
            for s in self.selectors(key):
                try:
                    loc = page.locator(s)
                    if await loc.count() and await loc.first.is_visible():
                        return loc.first
                except Exception:
                    continue
            if time.time() - t0 >= timeout_s:
                return None
            await asyncio.sleep(0.5)

    async def _heur(self, page, key):
        """v11.1: layout-independent guess (biggest editor, send-arrow next to it, …) before bothering the user"""
        if key not in ('prompt', 'submit', 'new_project', 'ref_add', 'mode_menu'):
            return None
        try:
            if await page.evaluate(FIND_JS, key):
                return page.locator(f"[data-mv-find='{key}']").first
        except Exception:
            pass
        return None

    async def _ensure(self, page, key, timeout_s=10):
        """Find an element; else a heuristic guess; only as the very last resort ask the user to click it once (teach mode).
        Returns (locator, clicked_by_user)."""
        loc = await self._find(page, key, timeout_s)
        if loc:
            return loc, False
        loc = await self._heur(page, key)
        if loc:
            self.log(f'{key}: found by heuristic')
            return loc, False
        if not self.cfg.get('flow_teach', True):
            return None, False
        async with self._teach_lock:
            loc = await self._find(page, key, 0.5)  # another tab may have just learned it
            if loc:
                return loc, False
            await page.bring_to_front()
            self._set('teach', '🖱 در پنجره‌ی Chrome ربات (نوار نارنجی بالای صفحه): ' + TEACH_FA.get(key, key) + ' · فقط یک بار لازم است و ربات یاد می‌گیرد.')
            cands = await page.evaluate(TEACH_JS, TEACH_FA.get(key, key))
            chosen = None
            for s in cands or []:
                try:
                    if await page.locator(s).count() == 1:
                        chosen = s; break
                except Exception:
                    continue
            if chosen:
                self.learn(key, chosen)
            else:
                self.log(f'teach {key}: no unique selector — clicked once, will ask again next time')
            loc = page.locator(chosen).first if chosen else page.locator('[data-mv-teach]').first
            try:
                await loc.click(timeout=5000)
            except Exception as e:
                self.log(f'teach click: {e}')
            try:
                await page.evaluate("() => document.querySelectorAll('[data-mv-teach]').forEach(x => x.removeAttribute('data-mv-teach'))")
            except Exception:
                pass
            self._set('running', 'ادامه…')
            return (page.locator(chosen).first if chosen else None), True

    async def _open_project(self, page, job, tab_no):
        await self._goto(page)
        if '/project/' not in page.url:
            loc, clicked = await self._ensure(page, 'new_project', 12)
            if not clicked and loc:
                await loc.click()
            try:
                await page.wait_for_url(re.compile(r'/project/'), timeout=30000)
            except Exception:
                pass
            await self._sleep(1.5, 3)
        await self._dismiss(page)
        await self._wait_ready(page)
        await self._ensure(page, 'prompt', 10)
        return await self._image_mode(page, job)

    async def _wait_ready(self, page, tries=None):
        """v11.5: Flow sometimes loads very slowly: wait for the prompt box, reload by itself (no need to refresh by hand)"""
        tries = int(tries or self.cfg.get('flow_reload_tries') or 3)
        for k in range(tries):
            if await self._find(page, 'prompt', 30 if k == 0 else 45):
                return True
            if self._stop:
                return False
            self.log(f'page is slow (no prompt box) -> reload {k + 1}/{tries}')
            try:
                await page.reload(wait_until='domcontentloaded', timeout=90000)
            except Exception as e:
                self.log(f'reload: {str(e)[:80]}')
            await self._sleep(2, 4); await self._dismiss(page)
        return False

    async def _image_mode(self, page, job, teach=False):
        """switch the composer to IMAGE. Without teach=True it never asks the user: the guard + the network video block keep it safe."""
        if teach:
            loc, clicked = await self._ensure(page, 'mode_menu', 6)
        else:
            loc, clicked = (await self._find(page, 'mode_menu', 6) or await self._heur(page, 'mode_menu')), False
        if not clicked and loc:
            try:
                await loc.click()
            except Exception as e:
                self.log(f'mode menu: {str(e)[:80]}')
        await self._sleep(0.5, 0.9)
        if teach:
            tab, clicked = await self._ensure(page, 'image_tab', 5)
        else:
            tab, clicked = await self._find(page, 'image_tab', 4), False
            if not tab:
                try:
                    t2 = page.get_by_role('tab', name=re.compile(r'^\s*(image|images|تصویر)\b', re.I)).first
                    if await t2.count():
                        tab = t2
                except Exception:
                    pass
        if not clicked and tab:
            try:
                await tab.click()
            except Exception as e:
                self.log(f'image tab: {str(e)[:80]}')
        await self._sleep(0.4, 0.8)
        confirmed = False
        try:
            confirmed = await page.locator("[role='tab'][aria-controls*='IMAGE'][aria-selected='true']").count() > 0
            if not confirmed and tab:
                confirmed = (await tab.get_attribute('aria-selected')) == 'true'
        except Exception:
            pass
        for key in (f"aspect_{job['aspect']}", f"count_{min(2, job['per'])}"):
            l2 = await self._find(page, key, 1.2)
            if l2:
                try:
                    await l2.click(); await self._sleep(0.3, 0.6)
                except Exception:
                    pass
        try:
            await page.keyboard.press('Escape')
        except Exception:
            pass
        await self._sleep(0.3, 0.6)
        return confirmed

    async def _worker(self, i, page, job, queue):
        w = {'armed': False, 'urls': [], 'blocked': 0, 'i': i}

        async def guard(route, request):
            try:
                url = request.url
                body = ''
                if request.method == 'POST' and 'batchexecute' in url and self.cfg.get('flow_body_guard', True):
                    body = request.post_data or ''
                if request.method == 'POST' and (VIDEO_URL_RX.search(url) or (body and VIDEO_BODY_RX.search(body))):
                    w['blocked'] += 1; self.log(f'tab {i + 1}: BLOCKED a video request ({url[:90]})')
                    await route.abort(); return
            except Exception:
                pass
            await route.continue_()

        async def on_resp(resp):
            try:
                req = resp.request
                ct = (resp.headers or {}).get('content-type', '')
                if not re.search(r'json|text|javascript|protobuf', ct) or req.resource_type in ('document', 'stylesheet', 'script'):
                    return
                body = await resp.text()
            except Exception:
                return
            if 'fifeUrl' not in body and 'googleusercontent' not in body:
                return
            found = []
            for m in FIFE_RX.finditer(body):
                u = _unesc(m.group(1) or m.group(2))
                if '/a/' in u or '/a-/' in u:  # account avatars
                    continue
                found.append((m.start(), u))
            if not found:
                return
            if w.get('attaching') and not w['armed']:
                for _, u in found:
                    w.setdefault('ref_urls', set()).add(u.split('=')[0])
                return
            post = ''
            try:
                post = req.post_data or ''
            except Exception:
                pass
            cur = w.get('cur') if w['armed'] else None
            owner_req = self._match(job, post) if (post and req.method == 'POST') else None
            is_gen = req.method == 'POST' and not UPLOAD_ROUTE_RX.search(req.url) and bool(GEN_STRICT_RX.search(req.url) or owner_req is not None)
            owners = {} if is_gen else self._owners(job, body, found)
            for pos, u in found:
                base = u.split('=')[0]
                if base in w.get('ref_urls', ()):  # our own reference image echoed back
                    continue
                if is_gen:
                    owner = owner_req or cur
                else:  # a list / poll response (e.g. the project's media): who is this image for? the prompt written next to it decides
                    owner = owners.get(pos)
                    if owner is None and cur is not None and base not in w.setdefault('known', set()) and w['armed'] and self.cfg.get('flow_loose_urls', True) and not w.get('known_list'):
                        owner = cur  # unknown shape but brand-new during the wait: the old behaviour
                if owner is not None and base in (owner.get('bases') or []):
                    pass  # an image this shot already has (QC redo / list refresh)
                elif owner is not None and owner is cur:
                    if base not in w.setdefault('known', set()) and u not in w['urls']:
                        w['urls'].append(u)
                elif owner is not None:
                    w.setdefault('late_bases', set()).add(base)
                    asyncio.ensure_future(self._rescue(page, i, job, owner, [u]))
                if not w['armed']:
                    w.setdefault('known', set()).add(base)
            if not is_gen and len(found) > 2:
                w['known_list'] = True  # this Flow sends media lists: never take an unmatched url from them

        def on_req(req):
            try:
                if w['armed'] and req.method == 'POST' and GEN_URL_RX.search(req.url) and not UPLOAD_ROUTE_RX.search(req.url):
                    w['sent'] = True
            except Exception:
                pass
        def on_nav(fr):
            try:
                if fr == page.main_frame:
                    w['nav'] = time.time()
            except Exception:
                pass
        await page.route(ROUTE_RX, guard)
        page.on('response', on_resp)
        page.on('request', on_req)
        page.on('framenavigated', on_nav)
        try:
            await self._sleep(0.3 + i * 2.5, 1 + i * 3)  # stagger tabs
            mode_ok = await self._open_project(page, job, i)
            if '/project/' in page.url and page.url not in job.setdefault('projects', []):
                job['projects'].append(page.url)
            self.log(f'tab {i + 1}: project ready, image mode {"confirmed" if mode_ok else "not confirmed (guard will check)"}')
            while not self._stop:
                it = self._next(job)
                if it is None:
                    break
                if it == 'wait':  # a shot needs a reference sheet another tab is still making
                    await asyncio.sleep(2); continue
                if it == 'pick':
                    await self._wait_continue('paused', '⭐ برگه‌های مرجع ساخته شدند. در MemeVault روی بهترین عکس هر برگه کلیک کن (ستاره می‌گیرد)، بعد «▶️ ادامه» را بزن تا شات‌ها با همان مرجع‌ها ساخته شوند.')
                    job['picked'] = True; job['picking'] = False; self._set('running', 'ساخت شات‌ها با مرجع…'); continue
                await self._one(page, i, job, it, w)
                self._save_jobs()
                w['gens'] = w.get('gens', 0) + 1
                if w.pop('recover', None) and not self._stop:  # something went wrong: breathe, reload the project, try again later
                    wait = w.pop('backoff', 20)
                    self._set('running', f'تب {i + 1}: Flow خطا داد؛ {wait} ثانیه صبر و تلاش دوباره (خودکار)…')
                    await asyncio.sleep(wait)
                    await self._recover(page, job, i, w)
                    self._set('running', 'ادامه…')
                elif w['gens'] % int(self.cfg.get('flow_refresh_every') or 8) == 0 and not self._stop:
                    await self._recover(page, job, i, w)  # a fresh page every few images keeps Flow fast and the composer clean
                if w['blocked']:
                    await self._wait_continue('paused', f'⛔ تب {i + 1}: Flow در حالت ویدیو بود. درخواست ویدیو مسدود شد و هیچ کردیتی خرج نشد. در همان تب حالت را روی «Image» بگذار و «▶️ ادامه» را بزن.')
                    w['blocked'] = 0; self._set('running', 'ادامه…')
                    await self._image_mode(page, job)
                await self._sleep(*(self.cfg.get('flow_pause') or (4, 9)))
        except asyncio.CancelledError:
            job['picking'] = False
        except Exception as e:  # items this tab never took stay in the queue for the other tabs
            self.log(f'tab {i + 1}: {e}')

    async def _recover(self, page, job, i, w):
        try:
            await page.reload(wait_until='domcontentloaded', timeout=60000)
        except Exception as e:
            self.log(f'tab {i + 1}: reload: {e}')
        await self._sleep(2, 3.5); await self._dismiss(page)
        w['attached'] = None; w['count'] = None
        if '/project/' not in page.url:
            await self._open_project(page, job, i)
        else:
            await self._wait_ready(page)
            await self._ensure(page, 'prompt', 10)
            await self._image_mode(page, job)

    def _next(self, job):
        """Next item for a tab: reference sheets first; a shot waits until the sheets it uses are finished."""
        items = job['items']; by = {x['label']: x for x in items}
        busy = ('queued', 'typing', 'waiting')
        queued = [x for x in items if x['status'] == 'queued']
        if not queued:
            return None
        if job.get('picking'):
            return 'wait'
        for it in queued:
            if it['kind'] == 'ref':
                it['status'] = 'typing'; return it
        refs_left = any(x['kind'] == 'ref' and x['status'] in busy for x in items)
        if job.get('pick_pause') and not job.get('picked') and any(x['kind'] == 'ref' for x in items):
            if refs_left:
                return 'wait'  # no shot starts before the user has picked the best sheets
            if any(x['kind'] == 'ref' and x.get('files') for x in items):
                job['picking'] = True
                return 'pick'
        for it in queued:
            if any(by.get(r, {}).get('status') in busy for r in it.get('refs') or []):
                continue
            it['status'] = 'typing'; return it
        return 'wait'

    def _ref_files(self, job, it):
        out = []
        by = {x['label']: x for x in job['items']}
        for r in it.get('refs') or []:
            ref = by.get(r)
            fs = (ref or {}).get('files') or []
            if not fs:
                continue
            name = ref.get('pick') if ref.get('pick') in fs else fs[0]
            src = os.path.join(job['out'], name)
            if not os.path.isfile(src):
                continue
            # Flow lists an upload under its file name: a stable, unique name lets the picker find it again (no duplicate uploads)
            ext = os.path.splitext(name)[1] or '.png'
            dst = os.path.join(job['out'], f"mv{r}{os.path.splitext(name)[0][-1:]}_{job['id']}{ext}")
            if not os.path.isfile(dst):
                shutil.copyfile(src, dst)
            out.append((r, dst))
        return out

    async def _attach_refs(self, page, i, job, it, w):
        """Attach the character / environment sheets of this shot as reference images. Returns the labels attached."""
        want = self._ref_files(job, it)
        if not want:
            if it.get('refs'):
                it['ref_err'] = 'برگه‌ی مرجع ساخته نشد؛ بدون مرجع ساخته شد'
            await self._clear_refs(page, w)
            return []
        names = [os.path.basename(p) for _, p in want]
        chips = await page.evaluate(CHIPS_JS, self.selectors('prompt'))
        if chips > 0 and w.get('attached') == names:
            return [r for r, _ in want]  # Flow kept the same references from the previous shot in this tab
        if chips > 0:
            await self._clear_refs(page, w)
        got = []
        w['attaching'] = True
        try:
            for r, path in want:
                try:
                    await self._attach_one(page, i, path)
                    got.append(r)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.log(f'tab {i + 1}: reference {r} not attached: {e}')
                    await self._close_picker(page)
        finally:
            w['attaching'] = False
        w['attached'] = names if len(got) == len(want) else None
        if len(got) < len(want):
            it['ref_err'] = f'فقط {len(got)} از {len(want)} مرجع وصل شد'
        return got

    async def _clear_refs(self, page, w):
        try:
            n = await page.evaluate(CLEAR_CHIPS_JS, self.selectors('prompt'))
            if n:
                await self._sleep(0.4, 0.8)
        except Exception:
            pass
        w['attached'] = None

    async def _attach_one(self, page, i, path):
        """v11.2: works with the old dialog and the 2026 asset picker. Never waits forever: every step has a timeout,
        and the reference counts only if a new chip really appears next to the prompt box."""
        name = os.path.basename(path); stem = os.path.splitext(name)[0]; prefix = stem.split('_')[0] + '_'
        await self._close_picker(page)
        chips0 = await page.evaluate(CHIPS_JS, self.selectors('prompt'))
        add, clicked = (await self._find(page, 'ref_add', 6) or await self._heur(page, 'ref_add')), False
        if not add:
            add, clicked = await self._ensure(page, 'ref_add', 6)
        if not clicked:
            if not add:
                raise RuntimeError('ADD_BUTTON')
            await add.click(timeout=8000)
        await self._sleep(0.8, 1.4)
        for _ in range(10):
            if await page.evaluate(PICKER_JS):
                break
            await asyncio.sleep(0.5)
        sbox = await self._picker_search(page)
        # 1) already uploaded in this project? search for it and re-use it (no duplicate upload)
        if sbox:
            try:
                await sbox.fill(''); await sbox.press_sequentially(stem, delay=random.randint(8, 25)); await asyncio.sleep(1.2)
            except Exception:
                pass
        if await page.evaluate(ROW_JS, [stem, prefix]) == 'ready':
            await self._select_and_add_retry(page, i, stem, prefix, chips0)
            self.log(f'tab {i + 1}: reference {stem} re-used from the project library')
            return
        # 2) upload
        ups = []
        on = (lambda r: ups.append(r.status) if UPLOAD_ROUTE_RX.search(r.url) and r.request.method == 'POST' else None)
        page.on('response', on)
        try:
            up = await self._find(page, 'ref_upload', 5)
            if up:
                async with page.expect_file_chooser(timeout=10000) as fc:
                    await up.click(timeout=8000)
            else:  # teach mode: the user's click opens the chooser
                async with page.expect_file_chooser(timeout=1800 * 1000) as fc:
                    await self._ensure(page, 'ref_upload', 1)
            chooser = await fc.value
            await chooser.set_files(path)
            t0 = time.time(); tries = 0
            while time.time() - t0 < 120 and not self._stop:
                seen = await page.locator(CONSENT_SEL).count()
                if seen and self.cfg.get('flow_auto_consent', True) and tries < 4:
                    tries += 1
                    r = await page.evaluate(CONSENT_BTN_JS, CONSENT_SEL)
                    if r != 'clicked':  # fallback: a real mouse click on the last button of the dialog
                        try:
                            await page.locator(CONSENT_SEL).locator('button').last.click(timeout=4000); r = 'clicked(mouse)'
                        except Exception as e:
                            r = f'{r}/{str(e)[:60]}'
                    self.log(f'tab {i + 1}: upload consent dialog → {r} (auto)'); await asyncio.sleep(2.0)
                    continue
                if seen:
                    await self._wait_continue('paused', f'📤 تب {i + 1}: گوگل Flow بار اول برای آپلود عکس مرجع یک پنجره‌ی «حق استفاده» نشان می‌دهد. ربات نتوانست خودش تأیید کند؛ در Chrome ربات تأیید کن و «▶️ ادامه» را بزن.',
                                              poll=lambda: self._no_consent(page))
                    self._set('running', 'ادامه…')
                if ups and ups[-1] >= 400:
                    raise RuntimeError(f'upload rejected (HTTP {ups[-1]})')
                # done when the new upload shows up (with its thumbnail) in the picker list, or the old dialog closed by itself
                if await page.evaluate(ROW_JS, [stem, prefix]) == 'ready':
                    break
                if ups and not await page.evaluate(PICKER_JS) and await page.evaluate(CHIPS_JS, self.selectors('prompt')) > chips0:
                    self.log(f'tab {i + 1}: reference {stem} uploaded'); return
                await asyncio.sleep(0.7)
        finally:
            page.remove_listener('response', on)
        await self._select_and_add_retry(page, i, stem, prefix, chips0)
        self.log(f'tab {i + 1}: reference {stem} uploaded')

    async def _select_and_add_retry(self, page, i, stem, prefix, chips0):
        try:
            return await self._select_and_add(page, i, stem, prefix, chips0)
        except RuntimeError as e:
            self.log(f'tab {i + 1}: {e} → trying once more')
        await self._close_picker(page)
        add = await self._find(page, 'ref_add', 4) or await self._heur(page, 'ref_add')
        if not add:
            raise RuntimeError('ADD_BUTTON')
        await add.click(timeout=8000); await self._sleep(0.8, 1.2)
        for _ in range(10):
            if await page.evaluate(PICKER_JS):
                break
            await asyncio.sleep(0.5)
        sbox = await self._picker_search(page)
        if sbox:
            try:
                await sbox.fill(''); await sbox.press_sequentially(stem, delay=random.randint(8, 25)); await asyncio.sleep(1.2)
            except Exception:
                pass
        await self._select_and_add(page, i, stem, prefix, chips0)

    async def _picker_search(self, page):
        for sel in ('[data-mv-picker] input', PICKER_SEARCH, "input[placeholder*='Search' i]"):
            try:
                loc = page.locator(sel).first
                if await loc.count() and await loc.is_visible():
                    return loc
            except Exception:
                pass
        return None

    async def _select_and_add(self, page, i, stem, prefix, chips0):
        """click OUR row (a fresh upload is not selected by Flow), wait until 'Add to prompt' is enabled, click it, verify a chip appeared"""
        st = 'none'
        for _ in range(60):  # up to ~45 s while Flow processes the upload
            await page.evaluate(PICKER_JS)
            st = await page.evaluate(ROW_JS, [stem, prefix])
            if st == 'ready':
                break
            await asyncio.sleep(0.75)
        if st == 'none':
            await self._close_picker(page)
            raise RuntimeError(f'{stem} not found in the picker')
        clicked = False
        for _ in range(3):  # Flow re-renders the list: mark the row again right before each click
            try:
                if await page.evaluate(ROW_JS, [stem, prefix]) == 'none':
                    break
                await page.locator('[data-mv-row]').first.click(timeout=2000); clicked = True; break
            except Exception:
                await asyncio.sleep(0.3)
        if not clicked:
            await page.evaluate("(a) => { const e = document.querySelector('[data-mv-row]'); if (e) e.click(); }", [stem])
        await self._sleep(0.9, 1.3)
        ok = 'none'
        for _ in range(40):
            ok = await page.evaluate(ADDP_JS)
            if ok == 'ok':
                break
            await asyncio.sleep(0.5)
        if ok == 'ok':
            await page.locator('[data-mv-addp]').first.click(timeout=6000)
        else:  # old dialog: the iconless commit button
            await self._commit_dialog(page)
        for _ in range(16):
            await asyncio.sleep(0.5)
            if await page.evaluate(CHIPS_JS, self.selectors('prompt')) > chips0 and not await page.evaluate(PICKER_OPEN_JS):
                break
        await self._close_picker(page)
        if await page.evaluate(CHIPS_JS, self.selectors('prompt')) <= chips0:
            raise RuntimeError(f'{stem}: no reference chip appeared after «Add to prompt»')

    async def _close_picker(self, page):
        """the picker must never stay open over the composer (it blocks typing and sending)"""
        for _ in range(3):
            try:
                if not await page.evaluate(PICKER_JS):
                    return
                await page.keyboard.press('Escape'); await asyncio.sleep(0.6)
            except Exception:
                return
        try:  # Escape did not close it: click the + toggle again
            add = await self._find(page, 'ref_add', 2) or await self._heur(page, 'ref_add')
            if add and await page.evaluate(PICKER_JS):
                await add.click(timeout=4000); await asyncio.sleep(0.6)
        except Exception:
            pass

    async def _no_consent(self, page):
        return not await page.locator(CONSENT_SEL).count()

    async def _commit_dialog(self, page):
        """'Add to prompt' = the iconless button of the open media dialog; then wait for the dialog to close."""
        dlg = page.locator("[role='dialog'][data-state='open']")
        try:
            if await dlg.count():
                btn = dlg.last.locator('button').filter(has_not=page.locator('.google-symbols, i, mat-icon')).last
                if await btn.count() and await btn.is_visible():
                    await btn.click()
        except Exception:
            pass
        try:
            await page.locator("[role='dialog']").last.wait_for(state='hidden', timeout=15000)
        except Exception:
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass
        await asyncio.sleep(1.2)

    def _want(self, job, it):
        """images wanted for this item: reference sheets get 2 when the user wants to pick the best"""
        if it.get('kind') == 'ref' and job.get('pick_pause'):
            return 2
        return max(1, int(job.get('per') or 1))

    async def _set_count(self, page, n, w):
        if w.get('count') == n:
            return
        try:
            loc = await self._find(page, 'mode_menu', 3) or await self._heur(page, 'mode_menu')
            if loc:
                await loc.click(); await self._sleep(0.4, 0.8)
                c = await self._find(page, f'count_{n}', 1.5)
                if c:
                    await c.click(); w['count'] = n; await self._sleep(0.3, 0.6)
            await page.keyboard.press('Escape'); await self._sleep(0.3, 0.5)
        except Exception as e:
            self.log(f'count: {e}')

    async def _close_dialogs(self, page):
        for _ in range(3):
            try:
                if not await page.locator("[role='dialog'][data-state='open'], [role='menu']").count():
                    return
                await page.keyboard.press('Escape'); await asyncio.sleep(0.4)
            except Exception:
                return

    async def _editor(self, page, wait_s=10):
        loc = await self._find(page, 'prompt', wait_s)
        return loc or await self._heur(page, 'prompt')

    async def _type_prompt(self, page, txt):
        """v11.1: never click the box (reference thumbnails may cover it). Focus by script, clear only inside the editor,
        type, read back; fall back to insertText / paste / execCommand. Returns True when the editor really holds the prompt."""
        key = re.sub(r'\W+', '', txt[:40]).lower()
        for attempt in range(4):
            await self._close_dialogs(page)
            ed = await self._editor(page, 8)
            if not ed:
                return False
            try:
                old = await ed.evaluate(TEXT_JS)
                if old.strip():
                    await ed.evaluate(SELECT_ALL_JS); await page.keyboard.press('Delete'); await asyncio.sleep(0.2)
                    ed = await self._editor(page, 3)
                if not await ed.evaluate(FOCUS_JS):
                    try:
                        await ed.click(position={'x': 8, 'y': 8}, timeout=3000, force=True)
                    except Exception:
                        pass
                if attempt == 0:
                    await page.keyboard.type(txt, delay=random.randint(3, 8))
                elif attempt == 1:
                    await page.keyboard.insert_text(txt)
                elif attempt == 2:
                    await ed.evaluate(PASTE_JS, txt)
                else:
                    await ed.evaluate(EXEC_JS, txt)
                await asyncio.sleep(0.5)
                ed = await self._editor(page, 2)
                got = re.sub(r'\W+', '', (await ed.evaluate(TEXT_JS))).lower()
                if key and key in got:
                    return True
                self.log(f'prompt check failed (method {attempt + 1}), trying another way')
            except Exception as e:
                self.log(f'type: {str(e)[:120]}')
        return False

    async def _submit(self, page, w):
        """click send (waits until it is enabled); verify a generation request left; else try Enter once"""
        w['sent'] = False
        sub = await self._find(page, 'submit', 4) or await self._heur(page, 'submit')
        t0 = time.time()
        while sub and time.time() - t0 < 90 and not self._stop:  # Flow disables send while a previous image is generating
            try:
                if await sub.is_enabled():
                    break
            except Exception:
                break
            await asyncio.sleep(1)
        for how in ('click', 'enter'):
            try:
                if how == 'click' and sub:
                    await sub.click(timeout=5000)
                else:
                    ed = await self._editor(page, 2)
                    if ed:
                        await ed.evaluate(FOCUS_JS)
                    await page.keyboard.press('Enter')
            except Exception as e:
                self.log(f'submit {how}: {str(e)[:100]}')
            t1 = time.time()
            while time.time() - t1 < 6:
                if w['sent'] or w['urls']:
                    return True
                ed = await self._editor(page, 0)
                try:
                    if ed and not (await ed.evaluate(TEXT_JS)).strip():
                        return True  # Flow cleared the box = accepted
                except Exception:
                    pass
                await asyncio.sleep(0.5)
        return False

    async def _one(self, page, i, job, it, w):
        it['status'] = 'typing'; it['tab'] = i + 1; it['err'] = ''; it['tries'] = it.get('tries', 0) + 1; it['engine'] = 'flow'
        maxtry = int(self.cfg.get('flow_retries') or 3)
        if (job.get('engine') or self.cfg.get('img_engine') or 'auto') == 'auto' and self.gem_url:
            maxtry = int(self.cfg.get('flow_retries_auto') or 1)  # v11.5: don't burn Flow generations - the Gemini app takes over

        def fail(msg, backoff=20):
            if it.get('late_files'):  # Flow said 'try again' but the picture came anyway
                it.update(status='done', files=list(dict.fromkeys((it.get('files') or []) + it.pop('late_files'))), err='')
                self.log(f"tab {i + 1}: shot {it['label']}: {msg} — but a late image arrived, kept it"); return
            if it['tries'] < maxtry and not self._stop:
                it.update(status='queued', err=f'{msg} · تلاش دوباره ({it["tries"]}/{maxtry})')
                w['recover'] = True; w['backoff'] = backoff
                self.log(f"tab {i + 1}: shot {it['label']}: {msg} → retry later")
            else:
                it.update(status='error', err=msg)
        try:
            verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
            if verdict == 'video':
                await self._image_mode(page, job)
                verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
                if verdict == 'video' and self.cfg.get('flow_teach', True):  # last resort: ask once, the robot learns it
                    await self._image_mode(page, job, teach=True)
                    verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
                if verdict == 'video':
                    return fail('حالت عکس تأیید نشد (کنار جعبه Veo/Omni دیده می‌شود). چیزی ارسال نشد.')
            want = self._want(job, it)
            await self._set_count(page, min(2, want), w)
            it['ref_used'] = []; it['ref_err'] = ''
            if self.cfg.get('flow_refs', True):
                it['ref_used'] = await self._attach_refs(page, i, job, it, w)
            txt = re.sub(r'\s+', ' ', it['prompt']).strip()
            if self.cfg.get('flow_face_lock', True) and (it['label'] == '00' or '00' in (it.get('refs') or [])) and 'only the eyes, eyebrows and mouth' not in txt.lower():
                txt += ' Face: photorealistic face/head (real skin, nose, ears); only the eyes, eyebrows and mouth are flat 2D cartoon stickers - do not cartoonize the face.'
            files = list(it.get('files') or []) if it.get('redo_keep') else []
            base = len(files)
            it['sent_txt'] = txt; w['cur'] = it
            await self._close_picker(page)
            for rnd in range(3):  # Flow sometimes returns fewer images than asked: ask again for the rest
                if not await self._type_prompt(page, txt):
                    return fail('پرامپت در جعبه‌ی Flow نوشته نشد')
                await self._sleep(0.5, 1.1)
                before = set(await page.evaluate(IMGS_JS))
                w['urls'] = []; w['armed'] = True
                if not await self._submit(page, w):
                    w['armed'] = False
                    return fail('Flow دکمه‌ی ارسال را قبول نکرد')
                it['status'] = 'waiting'
                new = await self._collect(page, job, it, w, before, want - (len(files) - base))
                w['armed'] = False
                if w['blocked']:
                    it.update(status='error', err='درخواست ویدیو مسدود شد (هیچ کردیتی خرج نشد)'); return
                if it.get('late_files'):  # an earlier try of THIS shot arrived late while we waited: that counts
                    files += [f for f in it.pop('late_files') if f not in files]
                if not new:
                    if files[base:]:
                        break
                    e = it.get('err') or 'عکسی برنگشت (زمان تمام شد)'
                    return fail(e, 45 if re.search(r'too many|limit|quota|wait|moment|busy', e, re.I) else 20)
                files += await self._save_imgs(page, job, it, new, files)
                if len(files) - base >= want:
                    break
                self.log(f"tab {i + 1}: shot {it['label']}: got {len(files) - base}/{want}, asking again")
                await self._sleep(2, 4)
            it.pop('redo_keep', None)
            it.update(status='done', files=files, err='')
            self.log(f"tab {i + 1}: shot {it['label']} → {len(files) - base} image(s)")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            w['armed'] = False
            fail(str(e)[:200])

    def _score(self, it, text, job=None):
        txt = it.get('sent_txt')
        if not txt or not text:
            return 0.0
        if not hasattr(self, '_sig'):
            self._sig = {}
        key = (it.get('label'), txt)
        sh = self._sig.get(key)
        if sh is None:
            sh = self._sig[key] = _shingles(txt)
        if job is not None:  # only what makes THIS prompt different from the others counts
            dk = ('distinct', id(job), it.get('label'), txt, sum(1 for x in job['items'] if x.get('sent_txt')))
            d = self._sig.get(dk)
            if d is None:
                others = set()
                for x in job['items']:
                    if x is not it and x.get('sent_txt'):
                        others |= self._sig.setdefault((x.get('label'), x['sent_txt']), _shingles(x['sent_txt']))
                d = self._sig[dk] = (sh - others) or sh
            sh = d
        if not sh:
            return 0.0
        T = ' ' + _norm(text) + ' '
        return sum(1 for x in sh if ' ' + x + ' ' in T) / len(sh)

    def _match(self, job, text, strict=False):
        """which item of this job was this text (a request body or the JSON around an image) written for? None if unsure"""
        sc = sorted(((self._score(x, text, job), k) for k, x in enumerate(job['items']) if x.get('sent_txt')), reverse=True)
        if not sc or sc[0][0] < (0.6 if strict else 0.45) or (len(sc) > 1 and sc[1][0] > sc[0][0] - (0.3 if strict else 0.2)):
            return None
        return job['items'][sc[0][1]]

    def _owners(self, job, body, found):
        """pos -> item for images inside a list response. 1) JSON: the smallest object holding the image AND a matching prompt wins;
        2) text: growing windows around the image, the text before it first."""
        out = {}
        if not any(x.get('sent_txt') for x in job['items']):
            return out
        by_url = {}
        try:
            data = json.loads(re.sub(r"^\)\]\}'\s*", '', body.strip()))
        except Exception:
            data = None
        if data is not None:
            def walk(n, depth=0):
                strs, urls = [], []
                kids = n.values() if isinstance(n, dict) else n if isinstance(n, list) else None
                if kids is None:
                    if isinstance(n, str):
                        if depth < 6 and len(n) > 40 and n[:1] in '[{':
                            try:
                                return walk(json.loads(n), depth + 1)
                            except Exception:
                                pass
                        if FIFE_RX.search('"fifeUrl":"' + n + '"') and ('googleusercontent' in n or n.startswith('http')) and re.search(r'\.(png|jpe?g|webp)|googleusercontent|/img/', n):
                            urls.append(n)
                        else:
                            strs.append(n)
                    return strs, urls
                for k in kids:
                    a, b = walk(k, depth)
                    strs += a; urls += b
                if urls:
                    pend = [u for u in urls if u not in by_url]
                    if pend:
                        it = self._match(job, ' | '.join(x for x in strs if len(x) > 12))
                        if it is not None:
                            for u in pend:
                                by_url[u] = it
                return strs, urls
            try:
                walk(data)
            except RecursionError:
                pass
        for pos, u in found:
            it = by_url.get(u) or by_url.get(u.replace('\\/', '/'))
            if it is None:
                if len({u2.split('=')[0] for _, u2 in found}) == 1:  # plain text is only trusted when the response holds a single image
                    it = self._match(job, body, strict=True)
            if it is not None:
                out[pos] = it
        return out

    async def _rescue(self, page, i, job, it, urls):
        """an image arrived for a shot that is not the one being waited for (Flow said 'try again', then made it anyway)"""
        if not hasattr(self, '_resc'):
            self._resc = set()
        urls = [u for u in urls if u.split('=')[0] not in self._resc and u.split('=')[0] not in (it.get('bases') or [])]
        if it.get('redo_keep') and it['status'] not in ('typing', 'waiting'):
            return  # a QC redo must make a NEW image: only a late answer to the redo attempt itself counts
        if not urls:
            return
        self._resc.update(u.split('=')[0] for u in urls)
        try:
            want = self._want(job, it); have = list(it.get('files') or []) + list(it.get('late_files') or [])
            if it['status'] == 'done' and len(it.get('files') or []) >= want:
                return
            new = await self._save_imgs(page, job, it, urls, have)
            if not new:
                return
            if it['status'] in ('typing', 'waiting'):  # being made again right now (maybe in another tab): merge when that try ends
                it.setdefault('late_files', []).extend(new)
            else:
                it.update(files=list(dict.fromkeys((it.get('files') or []) + new)), status='done', err='')
            it['rescued'] = it.get('rescued', 0) + len(new)
            self.log(f"tab {i + 1}: shot {it['label']}: late image rescued → {', '.join(new)}")
            self._save_jobs()
        except Exception as e:
            self.log(f'rescue: {e}')

    async def _collect(self, page, job, it, w, before, want=1):
        """wait for this shot's image(s). v11.5: survives a manual refresh / slow reload, clicks Flow's own 'Try again',
        and reads the text next to every gallery tile so an image is only taken for the shot whose prompt it carries."""
        t0 = time.time(); limit = float(self.cfg.get('flow_timeout') or 240)
        last_n = -1; stable_t = time.time(); nav0 = w.get('nav', 0); tries_clicked = 0; last_tiles = 0
        before = set(before)
        alert0 = await self._alert_text(page)
        try:
            await page.evaluate(TRY_MARK_JS)
        except Exception:
            pass
        mine = []  # gallery tiles whose text matches THIS prompt

        async def safe(js, default):
            try:
                return await page.evaluate(js)
            except Exception:
                return default
        while time.time() - t0 < limit and not self._stop:
            await asyncio.sleep(1.5)
            if w['blocked']:
                return []
            if w.get('nav', 0) > nav0:  # the page reloaded (by hand or by Flow): wait for it, never re-send this shot
                nav0 = w['nav']; self.log(f"shot {it['label']}: page reloaded while waiting -> keep waiting (no new generation)")
                await self._wait_ready(page, 2)
                await self._dismiss(page)
                before |= set(await safe(IMGS_JS, []))  # old gallery images are not new; the project list response names ours
                limit += 60; alert0 = await self._alert_text(page)
                try:
                    await page.evaluate(TRY_MARK_JS)
                except Exception:
                    pass
            urls = list(w['urls'])
            if time.time() - last_tiles > 5:  # tiles carrying a prompt: assign them to the right shot
                last_tiles = time.time()
                for src, txt in await safe(TILES_JS, []):
                    b = src.split('=')[0]
                    if not txt or b in w.get('tile_seen', set()):
                        continue
                    owner = self._match(job, txt, strict=True)
                    if owner is None:
                        continue
                    w.setdefault('tile_seen', set()).add(b)
                    if owner is it:
                        if src not in before and src not in mine and b not in (it.get('bases') or []):
                            mine.append(src)
                    elif b not in (owner.get('bases') or []) and src not in before:
                        w.setdefault('late_bases', set()).add(b)
                        asyncio.ensure_future(self._rescue(page, w.get('i', 0), job, owner, [src]))
            dom_new = [u for u in await safe(IMGS_JS, []) if u not in before and u.split('=')[0] not in w.get('late_bases', ())
                       and u.split('=')[0] not in w.get('tile_seen', set())]
            got = urls or mine or dom_new
            if len(got) != last_n:
                last_n = len(got); stable_t = time.time()
            if it.get('late_files') and not got and time.time() - t0 > 8:
                return []  # nothing new, but a late image of this very shot is already saved
            if got and (len(got) >= want or time.time() - stable_t > 5):
                await asyncio.sleep(1.0)
                return (list(w['urls']) or mine or dom_new)[:max(want, 1) * 2]
            if self.cfg.get('flow_click_retry', True) and tries_clicked < 2 and await safe(TRY_FIND_JS, False):
                try:  # Flow's own retry keeps the prompt with the tile -> the new image is matched to this shot
                    await page.locator('[data-mv-try]').first.click(timeout=4000); tries_clicked += 1; limit += 60
                    self.log(f"shot {it['label']}: clicked Flow's 'Try again' ({tries_clicked}/2)")
                    await asyncio.sleep(1.5); alert0 = await self._alert_text(page)  # the old error text may stay on screen
                    await page.evaluate(TRY_MARK_JS); continue
                except Exception as e:
                    self.log(f'try again click: {str(e)[:80]}')
            al = await self._alert_text(page)
            if al and al != alert0 and ERR_RX.search(al) and not (self.cfg.get('flow_click_retry', True) and tries_clicked < 2 and await safe(TRY_FIND_JS, False)):
                it['err'] = 'Flow: ' + al[:160]
                await asyncio.sleep(6)  # a last look: Flow often shows the error and the image anyway
                if w['urls'] or mine:
                    return (list(w['urls']) or mine)[:max(want, 1) * 2]
                return []
        return []

    def _ok_host(self, u):
        import urllib.parse as up
        h = (up.urlparse(u).hostname or '').lower()
        own = (up.urlparse(self.url).hostname or '').lower()
        return h == own or any(h == d or h.endswith('.' + d) for d in ('googleusercontent.com', 'googleapis.com', 'google.com', 'labs.google', 'gstatic.com', 'ggpht.com'))

    @staticmethod
    async def _alert_text(page):
        try:
            return (await page.evaluate("() => [...document.querySelectorAll('[role=alert],[role=status],[aria-live]')].map(e => e.innerText).join(' | ').trim()"))[:300]
        except Exception:
            return ''

    async def _save_imgs(self, page, job, it, urls, have=()):
        files = []; want = self._want(job, it)
        used = {f.rsplit('.', 1)[0][-1] for f in have}  # v11: earlier images of this item (QC redo / second round) are kept
        letters = [c for c in 'abcdefghijklmnop' if c not in used]
        for k, u in enumerate(dict.fromkeys(urls)):
            try:
                if u.startswith(('blob:', 'data:')):
                    import base64
                    b64, ct = await page.evaluate(FETCH_JS, u); data = base64.b64decode(b64)
                else:
                    if not self._ok_host(u):
                        self.log(f'skip non-Google url: {u[:80]}'); continue
                    r = await page.request.get(u, timeout=60000)
                    if not r.ok:
                        continue
                    data = await r.body(); ct = r.headers.get('content-type', '')
                if len(data) < 5000:
                    continue
                ext = 'png' if 'png' in ct else 'webp' if 'webp' in ct else 'jpg'
                name = f"shot_{str(it['label']).zfill(2)}{letters[len(files)]}.{ext}"
                with open(os.path.join(job['out'], name), 'wb') as f:
                    f.write(data)
                files.append(name)
                if not u.startswith(('blob:', 'data:')):
                    it.setdefault('bases', []).append(u.split('=')[0])  # v11.2: this Flow image is already ours (a QC redo never 'rescues' it back)
                if len(files) >= want:
                    break
            except Exception as e:
                self.log(f'download: {e}')
        return files
