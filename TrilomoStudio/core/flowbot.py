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
from gapimg import GapImgMixin, GI_MODELS, GI_REVIEW_MODELS  # 1.4.5: 🟣 GapGPT image engine (no VPN needed)
import lumoguard as LG  # 1.0.3: Lumo is never drawn here (he is an overlay added in the edit)


async def chrome_downloads_normal(browser):
    """1.3.16: Playwright's connect_over_cdp turns Chrome's own downloads into GUID-named files without an extension in a
    temp folder (Browser.setDownloadBehavior allowAndName) - files the user downloads by hand in the robot's Chrome then
    cannot be opened by double-click and «Show in folder» does nothing. The robot never uses Chrome downloads (it fetches
    the images itself), so give Chrome its normal download handling back right after connecting."""
    try:
        s = await browser.new_browser_cdp_session()
        await s.send('Browser.setDownloadBehavior', {'behavior': 'default'})
        await s.detach()
        return True
    except Exception:
        return False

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
    # 1.1: background loops (the ONLY video Trilomo ever makes: Veo 3.1 Lite, Frames to Video, first = last frame)
    'video_tab': ["[role='menu'] [role='tab'][aria-controls*='VIDEO']", "[role='tab'][aria-controls*='VIDEO']", "[role='menu'] [role='tab']:has-text('Video')"],
    'frames_tab': ["[role='tab'][aria-controls*='FRAME']", "[role='tab']:has-text('Frames')", "[role='radio']:has-text('Frames')", "button:has-text('Frames to Video')"],
    'model_menu': ["[role='menu'] button[aria-haspopup='listbox']:has-text('Veo')", "[role='menu'] button:has-text('Veo')", "button[aria-haspopup='listbox']:has-text('Veo')",
                   "[role='menu'] [role='combobox']", "button[aria-haspopup='menu']:has-text('Veo')"],
    'model_lite': ["[role='option']:has-text('Lite')", "[role='menuitem']:has-text('Lite')", "[role='menuitemradio']:has-text('Lite')", "li:has-text('Veo 3.1 - Lite')"],
    'dur_8': ["[role='tab']:text-is('8s')", "[role='tab']:text-is('8 s')", "[role='radio']:text-is('8s')", "[role='option']:text-is('8s')"],
    'frame_start': ["button[aria-label*='first frame' i]", "button[aria-label*='start frame' i]", "button:has-text('Start frame')", "button:has-text('First frame')",
                    "[role='button']:has-text('Start')"],
    'frame_end': ["button[aria-label*='last frame' i]", "button[aria-label*='end frame' i]", "button:has-text('End frame')", "button:has-text('Last frame')",
                  "[role='button']:has-text('End')"],
}
TEACH_FA = {
    'new_project': 'روی دکمه‌ی «پروژه‌ی جدید / New project» کلیک کن.',
    'prompt': 'روی جعبه‌ی نوشتن پرامپت (پایین صفحه) کلیک کن.',
    'submit': 'روی دکمه‌ی ارسال (فلش →) کلیک کن. پرامپت آماده است و حالت عکس تأیید شده.',
    'mode_menu': 'روی دکمه‌ی تنظیمات کنار جعبه‌ی پرامپت کلیک کن (همان که نسبت تصویر یا حالت را نشان می‌دهد).',
    'image_tab': 'در منوی باز شده روی «Image / تصویر» کلیک کن.',
    'ref_add': 'روی دکمه‌ی «+» کنار جعبه‌ی پرامپت کلیک کن (همان که عکس مرجع / Ingredient اضافه می‌کند).',
    'ref_upload': 'در پنجره‌ی باز شده روی دکمه‌ی «Upload / آپلود» کلیک کن تا ربات عکس مرجع را بدهد.',
    'video_tab': 'فقط برای پس‌زمینه‌ی زنده: در منوی باز شده روی «Video / ویدیو» کلیک کن.',
    'frames_tab': 'روی «Frames / Frames to Video» کلیک کن (ساخت ویدیو از فریم اول و آخر).',
    'model_menu': 'روی انتخاب مدل ویدیو (جایی که Veo نوشته) کلیک کن.',
    'model_lite': 'روی مدل «Veo 3.1 - Lite» کلیک کن (ارزان‌ترین: ۱۰ کردیت).',
    'frame_start': 'روی خانه‌ی «فریم اول / Start frame» کلیک کن.',
    'frame_end': 'روی خانه‌ی «فریم آخر / End frame» کلیک کن.',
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
  bar.textContent = '🤖 ربات Trilomo: ' + msg; document.documentElement.appendChild(bar);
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
  // 1.4.4: Flow also has a page-wide search box at the top: take the SMALLEST box around a search field that holds «Add to prompt» / «Upload»
  let best = null, ba = 1e12;
  for (const i of inp) { let el = i; const pref = /search assets/i.test(i.placeholder || '') || i.id === 'add-menu-input';
    for (let k = 0; k < 9 && el.parentElement && el.parentElement !== document.body; k++) { el = el.parentElement;
      const t = [...el.querySelectorAll('button,[role=button]')].map(b => (b.innerText || '').toLowerCase()).join('|');
      if (/add to prompt|upload/.test(t)) { const r = el.getBoundingClientRect(), a = r.width * r.height * (pref ? 0.5 : 1);
        if (a > 0 && a < ba) { ba = a; best = el } break } } }
  if (best) { best.setAttribute('data-mv-picker', '1'); return true }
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
VIDS_JS = r"""() => [...document.querySelectorAll('video, video source')].map(v => v.currentSrc || v.src || '').filter(u => /^(https?:|blob:)/.test(u))"""
# what the composer says about the model (a loop is sent only when Veo ... Lite is confirmed: never a costly model by mistake)
COMPOSER_JS = r"""(sels) => { let box = null; for (const s of sels) { try { box = document.querySelector(s); } catch (e) {} if (box) break; }
  if (!box) return ''; let el = box; for (let i = 0; i < 6 && el.parentElement; i++) el = el.parentElement; return (el.innerText || '').slice(0, 2000); }"""
LITE_RX = re.compile(r'\bLite\b', re.I)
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
# 1.4.4: the 2026 Flow has an AI chat on the right: your prompt bubble, then the pictures it made. Every picture in that
# column gets the text written since the picture before it (= our prompt + the assistant's sentence) -> _match finds its shot.
CHAT_TILES_JS = r"""() => { const W = innerWidth, H = innerHeight, norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const col = e => { let r = e, top = null; while (r && r !== document.body) { const b = r.getBoundingClientRect();
      if (b.width > 0 && b.width < W * 0.45 && b.height > H * 0.45) top = r; r = r.parentElement } return top };
  const out = []; let buf = '', cur = '', root = null, n;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  while ((n = w.nextNode())) {
    const el = n.nodeType === 3 ? n.parentElement : n;
    if (!el || el.closest('textarea,[contenteditable=true],[data-mv-picker],[role=dialog],[role=menu],script,style')) continue;
    if (n.nodeType === 3) { const t = norm(n.textContent); if (t.length < 25) continue; const c = col(el); if (!c) continue;
      if (root && c !== root) continue; root = c; buf += ' ' + t; continue }
    if (n.tagName !== 'IMG') continue;
    const r = n.getBoundingClientRect(), src = n.currentSrc || n.src || '';
    if (!root || !root.contains(n) || r.width < 90 || r.height < 90 || !/^(https?:|blob:|data:image)/.test(src)) continue;
    if (n.naturalWidth && n.naturalWidth < 200) continue;
    if (buf.trim()) { cur = buf.trim(); buf = '' }
    if (cur) out.push([src, cur.slice(-1600)]) }
  return out }"""
GRID_TILES_JS = TILES_JS
TILES_JS = '() => { let a = [], b = []; try { a = (' + CHAT_TILES_JS + ')() } catch (e) {} try { b = (' + GRID_TILES_JS + ')() } catch (e) {} return a.concat(b) }'
# 1.4.4: rows of the asset picker (thumbnail + AI title). Flow names assets itself ("Tourist character reference…"),
# so a reference is found again by its PICTURE, not by a file name.
PICK_ROWS_JS = r"""() => { const root = document.querySelector('[data-mv-picker]'); if (!root) return [];
  document.querySelectorAll('[data-mv-prow]').forEach(x => x.removeAttribute('data-mv-prow'));
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 };
  const imgs = [...root.querySelectorAll('img')].filter(i => vis(i) && i.getBoundingClientRect().width <= 140 && (i.currentSrc || i.src));
  return imgs.map((i, k) => { let e = i;
    for (let d = 0; d < 6 && e.parentElement && e.parentElement !== root; d++) { const p = e.parentElement; if (p.querySelectorAll('img').length > 1) break; e = p;
      if (e.matches('button,[role=option],[role=row],[role=listitem],[role=gridcell],li,[tabindex]')) break }
    e.setAttribute('data-mv-prow', String(k));
    return {k, src: i.currentSrc || i.src, nw: i.naturalWidth, nh: i.naturalHeight, text: (e.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 120)} }) }"""
PICK_SCROLL_JS = r"""() => { const r = document.querySelector('[data-mv-prow]'); if (!r) return false; let e = r.parentElement;
  while (e && e !== document.body) { const st = getComputedStyle(e); if (/(auto|scroll)/.test(st.overflowY) && e.scrollHeight > e.clientHeight + 5) {
      const t0 = e.scrollTop; e.scrollTop += Math.max(200, e.clientHeight * 0.8); return e.scrollTop > t0 } e = e.parentElement }
  return false }"""
# 1.4.4: 🩻 what Flow REALLY looks like right now (buttons, icons, labels, menus, pictures) -> exact fixes instead of guesses
XRAY_JS = r"""() => { const vis = e => { const r = e.getBoundingClientRect(); const st = getComputedStyle(e); return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none' };
  const rc = e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)] };
  const ic = e => [...e.querySelectorAll('.google-symbols,.material-symbols-outlined,.material-icons,mat-icon,i')].map(x => (x.textContent || '').trim()).filter(Boolean).join(' ').slice(0, 60);
  const path = e => { const p = []; let x = e; for (let k = 0; k < 4 && x && x !== document.body; k++) { p.unshift(x.tagName.toLowerCase() + (x.getAttribute('role') ? '[' + x.getAttribute('role') + ']' : '')); x = x.parentElement } return p.join('>') };
  const els = [...document.querySelectorAll('button,a,input,textarea,select,[role],[contenteditable=true],[aria-label],[aria-haspopup],[tabindex],[draggable=true]')].filter(vis).slice(0, 900).map(e => ({
    tag: e.tagName.toLowerCase(), role: e.getAttribute('role') || '', aria: (e.getAttribute('aria-label') || '').slice(0, 100), title: (e.title || '').slice(0, 80),
    text: (e.innerText || e.value || '').replace(/\s+/g, ' ').trim().slice(0, 90), icon: ic(e), ph: (e.getAttribute('placeholder') || '').slice(0, 60),
    pop: e.getAttribute('aria-haspopup') || '', exp: e.getAttribute('aria-expanded') || '', sel: e.getAttribute('aria-selected') || e.getAttribute('aria-checked') || '',
    dis: !!(e.disabled || e.getAttribute('aria-disabled') === 'true'), id: (e.id || '').slice(0, 40), cls: (typeof e.className === 'string' ? e.className : '').split(/\s+/).slice(0, 3).join(' ').slice(0, 60),
    data: [...e.attributes].map(a => a.name).filter(n => n.startsWith('data-') && !n.startsWith('data-mv')).slice(0, 6).join(','), at: rc(e), path: path(e) }));
  const imgs = [...document.images].filter(vis).slice(0, 160).map(i => ({src: (i.currentSrc || i.src || '').split('?')[0].slice(0, 110), alt: (i.alt || '').slice(0, 160),
    nw: i.naturalWidth, nh: i.naturalHeight, at: rc(i), path: path(i)}));
  const texts = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode()) && texts.length < 600) { const t = (n.textContent || '').replace(/\s+/g, ' ').trim(); if (t.length >= 1 && n.parentElement && vis(n.parentElement)) texts.push([t.slice(0, 160), rc(n.parentElement)]) }
  return {url: location.href.split('?')[0], title: document.title, vw: innerWidth, vh: innerHeight, els, imgs, texts, progressbars: document.querySelectorAll('[role=progressbar]').length,
    videos: document.querySelectorAll('video').length, dialogs: [...document.querySelectorAll('[role=dialog],[role=menu],[role=listbox],[role=alertdialog]')].filter(vis).map(d => (d.getAttribute('role') + ': ' + (d.innerText || '').replace(/\s+/g, ' ').slice(0, 200)))} }"""


def _dhash_im(im):
    from PIL import Image
    g = im.convert('L').resize((9, 8), Image.BILINEAR)
    px = list(g.getdata())
    v = 0
    for r in range(8):
        for c in range(8):
            v = (v << 1) | (1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0)
    return v


def _dhashes(im):
    """the whole picture and its centre square (Flow's thumbnails are often cropped squares)"""
    w, h = im.size
    m = min(w, h)
    sq = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m))
    return [_dhash_im(im), _dhash_im(sq)]


def _ham(a, b):
    return bin(a ^ b).count('1')


# v11.5: Flow's own 'Try again' / 'Retry' on a failed tile (new ones only, the ones present at submit are marked)
TRY_MARK_JS = r"""() => { document.querySelectorAll('button,[role=button]').forEach(b => { if (/^\s*(try again|retry|regenerate|تلاش دوباره)\s*$/i.test(b.innerText || b.getAttribute('aria-label') || '')) b.setAttribute('data-mv-oldtry', '1') }) }"""
TRY_FIND_JS = r"""() => { document.querySelectorAll('[data-mv-try]').forEach(x => x.removeAttribute('data-mv-try'));
  const bs = [...document.querySelectorAll('button,[role=button]')].filter(b => !b.hasAttribute('data-mv-oldtry') && !b.disabled
    && /^\s*(try again|retry|regenerate|تلاش دوباره)\s*$/i.test(b.innerText || b.getAttribute('aria-label') || '')
    && (() => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 })());
  if (!bs.length) return false; bs[bs.length - 1].setAttribute('data-mv-try', '1'); return true }"""

# 1.4.2: Flow's own progress on a tile ("60%", a progress bar, "Generating…") -> the robot keeps waiting, never reloads / re-sends
PROGRESS_JS = r"""() => { const out = [], skip = e => !!e.closest('[role=dialog],[role=menu],[role=listbox],[data-mv-picker],flow-upload-consent-dialog');
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 };
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n, k = 0;
  while ((n = tw.nextNode()) && k < 30000) { k++; const t = (n.nodeValue || '').trim(); if (!t || t.length > 24) continue;
    const e = n.parentElement; if (!e || !vis(e) || skip(e)) continue;
    if (/^\d{1,3}\s*%$/.test(t)) out.push(parseInt(t));
    else if (/^(generating|creating|rendering|upscaling|در حال ساخت)\b[.…\s]*$/i.test(t)) out.push(-1) }
  document.querySelectorAll('[role=progressbar]').forEach(e => { if (vis(e) && !skip(e)) out.push(-1) });
  return out.filter(v => v < 100).slice(0, 12) }"""
# 1.4.2: 2K upscale download (free for images on every plan): find our tile, open its menu, Download -> 2K
FIND_TILE_JS = r"""(a) => { const [base, key, src] = a; document.querySelectorAll('[data-mv-tile],[data-mv-timg]').forEach(x => { x.removeAttribute('data-mv-tile'); x.removeAttribute('data-mv-timg') });
  const imgs = [...document.images].filter(i => { const s = i.currentSrc || i.src || ''; return (base && s.split('=')[0] === base) || (src && s === src) || (key && key.length > 15 && s.includes(key)) });
  const i = imgs[0]; if (!i) return false; i.scrollIntoView({block: 'center'}); i.setAttribute('data-mv-timg', '1');
  const r0 = i.getBoundingClientRect(), a0 = Math.max(1, r0.width * r0.height); let t = i;
  for (let k = 0; k < 6 && t.parentElement; k++) { const p = t.parentElement, r = p.getBoundingClientRect(); if (r.width * r.height > a0 * 2.6) break; t = p }
  t.setAttribute('data-mv-tile', '1'); return true }"""
TILE_MENU_JS = r"""() => { const t = document.querySelector('[data-mv-tile]'); if (!t) return '';
  document.querySelectorAll('[data-mv-dl]').forEach(x => x.removeAttribute('data-mv-dl'));
  let root = t; for (let k = 0; k < 2 && root.parentElement && !root.querySelectorAll('button,[role=button]').length; k++) root = root.parentElement;
  const bs = [...root.querySelectorAll('button,[role=button]')].filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 });
  const lab = b => ((b.getAttribute('aria-label') || '') + ' ' + (b.title || '') + ' ' + (b.innerText || '')).trim();
  let b = bs.find(b => /download|دانلود/i.test(lab(b))); if (b) { b.setAttribute('data-mv-dl', 'dl'); return 'dl' }
  b = bs.find(b => /more_vert|more_horiz|\bmore\b|options|menu|بیشتر/i.test(lab(b))); if (b) { b.setAttribute('data-mv-dl', 'menu'); return 'menu' }
  return '' }"""
MENU_PICK_JS = r"""(want) => { document.querySelectorAll('[data-mv-mi]').forEach(x => x.removeAttribute('data-mv-mi'));
  const els = [...document.querySelectorAll('[role=menuitem],[role=menuitemradio],[role=option],[role=menu] button,[role=menu] li,[role=dialog] button')]
    .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 });
  const txt = e => ((e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).replace(/\s+/g, ' ').trim();
  let hits;
  if (want === 'download') hits = els.filter(e => /download|دانلود/i.test(txt(e)));
  else { hits = els.filter(e => /\b2\s?k\b/i.test(txt(e)) && !/\b4\s?k\b/i.test(txt(e)));
         if (!hits.length) hits = els.filter(e => /upscal/i.test(txt(e)) && !/\b4\s?k\b/i.test(txt(e))) }
  if (!hits.length && want !== 'download') {  // Flow's own popover has plain rows without menu roles
    const rows = [...document.querySelectorAll('body *')].filter(e => { if (e.closest('textarea,[contenteditable],[data-mv-tile]')) return false;
      const r = e.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0 && r.height < 120)) return false;
      const t = (e.innerText || '').replace(/\s+/g, ' ').trim(); return t.length < 60 && /^2\s?K\b/i.test(t) && !/\b[14]\s?K\b/i.test(t) });
    rows.sort((a, b) => { const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect(); return rb.width * rb.height - ra.width * ra.height });
    if (rows.length) hits = [rows[0]] }
  if (!hits.length) { const pop = [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); const t = (e.innerText || '').trim();
      return r.width > 0 && r.height > 0 && t && t.length < 30 && !e.children.length && !e.closest('textarea,[contenteditable]') }).map(e => e.innerText.trim());
    return {found: false, items: (els.length ? els.map(txt) : pop.filter(t => /\d\s?K\b|size|upscal|download/i.test(t))).filter(Boolean).slice(0, 14)} }
  const e = hits[0]; e.setAttribute('data-mv-mi', '1');
  const dis = !!e.closest('[aria-disabled=true],[disabled],[data-disabled]') || parseFloat(getComputedStyle(e).opacity) < 0.5;
  return {found: true, text: txt(e), disabled: dis} }"""
# the opened image view (Flow: back arrow, title, ♡ share 🗑 ⬇ "Hide history" "Done"): its download button, and how to close it
VIEW_DL_JS = r"""() => { document.querySelectorAll('[data-mv-dl]').forEach(x => x.removeAttribute('data-mv-dl'));
  const lab = b => ((b.getAttribute('aria-label') || '') + ' ' + (b.title || '') + ' ' + (b.innerText || '')).replace(/\s+/g, ' ').trim();
  const bs = [...document.querySelectorAll('button,[role=button]')].filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !/delete|trash|remove|حذف/i.test(lab(b)) });
  const d = bs.filter(b => /^(download|file_download|دانلود)\b|\bdownload\b/i.test(lab(b))).sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0];
  if (!d) return false; d.setAttribute('data-mv-dl', 'dl'); return true }"""
VIEW_CLOSE_JS = r"""() => { const lab = b => ((b.getAttribute('aria-label') || '') + ' ' + (b.title || '') + ' ' + (b.innerText || '')).replace(/\s+/g, ' ').trim();
  const bs = [...document.querySelectorAll('button,[role=button]')].filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 });
  const b = bs.find(b => /^done$|^close$|^بستن$|^تمام$/i.test(lab(b))) || bs.find(b => /^(arrow_back|close)\b|^back$/i.test(lab(b)));
  if (!b) return false; b.click(); return true }"""
COST_RX = re.compile(r'credit|اعتبار|\b\d+\s*cr\b|upgrade|ultra|subscribe', re.I)
EXPORT_ROOT = r'F:\Projects\Youtube\Vids'
SPEND_RX = re.compile(r'credit|اعتبار|\b\d+\s*cr\b', re.I)  # a confirmation that would spend credits
DLG_JS = "() => [...document.querySelectorAll('[role=dialog],[role=alertdialog]')].filter(d => d.offsetParent !== null).map(d => (d.innerText || '').slice(0, 400))"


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


def _layers():
    """layers.py (chroma key) lives next to trilomo.py, one folder above core/"""
    try:
        import layers
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import layers
    return layers


def key_png(src, dst, screen=None):
    """1.4.2: green / blue / magenta screen -> a transparent PNG (despilled edges, no faint veil). True = a clean, trustworthy key"""
    import numpy as np
    from PIL import Image
    L = _layers()
    rgb = np.asarray(Image.open(src).convert('RGB'))
    out, a, info = L.chroma_key(rgb, key=screen if screen in L.KEYS else None)
    a = a.astype(np.float32)
    a[a < 14] = 0; a[a > 242] = 255
    out[..., 3] = a.astype(np.uint8)
    out[a == 0, :3] = 0
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    Image.fromarray(out, 'RGBA').save(dst, optimize=True)
    return L.key_ok(info)


def compose_preview(bg_path, char_png, out, d=None):
    """1.5: the transparent character placed on its empty background by the shot's direction (distance, side) -> out (PNG)"""
    from PIL import Image
    try:
        import direction as D
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import direction as D
    bg = Image.open(bg_path).convert('RGBA')
    ch = Image.open(char_png).convert('RGBA')
    bb = ch.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()
    if not bb:
        bg.convert('RGB').save(out)
        return out
    d = d or {}
    if not d.get('dist'):                               # unknown: how much of the body the picture shows decides
        x0, y0, x1, y1 = bb
        d = {**d, 'dist': 'FS' if (y1 - y0) > ch.height * 0.7 and y1 < ch.height - 4 else 'MS'}
    sc, x, y = D.place(d, bb, bg.size)
    c2 = ch.resize((max(1, int(ch.width * sc)), max(1, int(ch.height * sc))), Image.LANCZOS)
    # a soft contact shadow under a standing figure
    if d['dist'] in ('FS', 'WS', 'EWS', 'MLS'):
        from PIL import ImageDraw, ImageFilter
        sh = Image.new('L', bg.size, 0)
        fx = x + (bb[0] + bb[2]) / 2.0 * sc; fy = y + bb[3] * sc
        w = (bb[2] - bb[0]) * sc * 0.55
        ImageDraw.Draw(sh).ellipse([fx - w, fy - w * 0.12, fx + w, fy + w * 0.1], fill=90)
        sh = sh.filter(ImageFilter.GaussianBlur(max(2, w * 0.15)))
        bg.paste(Image.new('RGBA', bg.size, (0, 0, 0, 255)), (0, 0), sh)
    bg.alpha_composite(c2, (int(round(x)), int(round(y)))) if x >= 0 and y >= 0 else bg.paste(c2, (int(round(x)), int(round(y))), c2)
    bg.convert('RGB').save(out)
    return out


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


# ---------------------------------------------------------------- 1.1: green-screen variants + background loops (added to every storyboard job)
GREEN_HEX = {'green': '#00B140', 'blue': '#0047BB', 'magenta': '#FF00FF'}
GREENISH_RX = re.compile(r'\b(green|frog|toad|lizard|gecko|iguana|turtle|tortoise|snake|leaf|leaves|plant|grass|cactus|alien|hulk|grinch|shrek|lime|emerald|jade|mint|olive|pickle|broccoli|lettuce|cucumber|parrot|mantis|caterpillar)\b', re.I)
BLUISH_RX = re.compile(r'\b(blue|navy|cobalt|azure|denim|jeans|smurf|sapphire|teal|cyan|police uniform)\b', re.I)
EXTRA_KINDS = ('green', 'loop')
ENGINES = ('auto', 'flow', 'gemini', 'gapgpt')   # 1.4.5: + 🟣 GapGPT
GAPIMG_CHOICES = {'model': GI_MODELS, 'review_model': GI_REVIEW_MODELS}   # 1.4.5: what the settings may store


def screen_for(prompt):
    """the chroma colour the subject does not contain: green, else blue, else magenta"""
    t = prompt or ''
    if not GREENISH_RX.search(t):
        return 'green'
    return 'magenta' if BLUISH_RX.search(t) else 'blue'


def loop_hint(t):
    t = (t or '').lower()
    hs = []
    for rx, h in ((r'sea|ocean|lake|river|pool|water|beach|wave', 'gentle water ripples'), (r'tree|forest|garden|park|plant|grass|field|jungle', 'leaves and grass sway softly in a light breeze'),
                  (r'sky|cloud|rooftop|mountain|outdoor|desert', 'clouds drift very slowly'), (r'city|street|road|traffic|neon|night', 'distant lights flicker softly, faint far-away movement blur'),
                  (r'fire|candle|fireplace|campfire', 'flames flicker gently'), (r'kitchen|room|office|lab|house|apartment|indoor|studio|classroom|shop|store|bar|cafe|restaurant', 'faint dust motes float in the light, light flickers very slightly'),
                  (r'rain|storm', 'light rain falls steadily'), (r'snow|winter', 'light snow falls slowly'), (r'space|planet|star|galaxy', 'stars twinkle, slow nebula drift')):
        if re.search(rx, t):
            hs.append(h)
    return ', '.join(hs[:2]) or 'very subtle ambient light shimmer and floating dust'


MAX_IMAGES = 20          # 1.6: one Short is a handful of pictures, never forty


def asset_order(item):
    if item.get('name') == 'shot_look':
        return 2
    if item.get('name') == 'green_pose':
        return 4
    return {'ref': 0, 'shot': 1, 'green': 3, 'loop': 5}.get(item.get('kind'), 1)


def direction_assets(items):
    labels = {str(item.get('label')) for item in items}
    out = []
    for item in items:
        if not item.get('look') or not item.get('char'):
            continue
        label = str(item['label'])
        look, green = 'R' + label, 'G' + label
        identity = ['00'] if '00' in labels else []
        refs = [label] + identity
        out.append({'n': item.get('n'), 'label': look, 'kind': 'ref', 'name': 'shot_look', 'role': 'composite',
                    'refs': refs, 'required_refs': refs, 'prompt': item['look']})
        if item.get('sheet_rig') or item.get('skip_poses'):
            continue
        for index, variant in enumerate(item.get('poses') or [], 1):
            color = screen_for(item['char'].replace('{SCREEN}', '') + ' ' + next(
                (str(ref.get('prompt') or '') for ref in items if str(ref.get('label')) == '00'), ''))
            refs = [look, green] + identity
            out.append({'n': item.get('n'), 'label': f'P{index}_{label}', 'kind': 'green', 'name': 'green_pose',
                        'role': 'cutout', 'sep': 1, 'screen': color, 'refs': refs, 'required_refs': refs,
                        'prompt': item['char'].replace('{SCREEN}', color).replace('{HEX}', GREEN_HEX[color]) +
                        '\nAlternate action pose (takes priority over the base pose): ' + LG.scrub(variant['pose']) +
                        '. Match the approved shot camera, identity and viewing angle. Keep the complete moving limbs visible, '
                        'and the same floor/contact anchor. Preserve the flat chroma screen.'})
    return out


def green_items(items, mode='both'):
    """for every shot: G<label> = a separate generation on a flat chroma screen, K<label> = the shot itself with its background replaced"""
    off = mode in (None, '', 'off', False)
    out = []
    sheet = next((str(i.get('prompt') or '') for i in items if str(i.get('label')) == '00'), '')
    for it in items:
        if it.get('sheet_rig'):
            continue
        if it.get('kind', 'shot') != 'shot' or it.get('no_cast') or (off and not it.get('char')):
            continue                                     # 1.5: a separate character is never optional (the place has none)
        lab, pr = str(it.get('label')), str(it.get('prompt') or '')
        if it.get('char'):                               # 1.5: the place has no character -> the character is made alone, on a screen
            cp = str(it['char'])
            col = screen_for(cp.replace('{SCREEN}', '') + ' ' + sheet); hexv = GREEN_HEX[col]
            refs = ['00'] if not it.get('look') or sheet else []
            required = ['R' + lab] + refs if it.get('look') else []
            out.append({'n': it.get('n'), 'label': 'G' + lab, 'kind': 'green', 'name': 'green_gen', 'screen': col,
                        'refs': required or refs, 'required_refs': required, 'sep': 1,
                        'prompt': cp.replace('{SCREEN}', col).replace('{HEX}', hexv)})
            continue
        col = screen_for(pr); hexv = GREEN_HEX[col]
        chars = [r for r in (it.get('refs') or []) if r == '00']
        if mode in ('both', 'gen'):
            out.append({'n': it.get('n'), 'label': 'G' + lab, 'kind': 'green', 'name': 'green_gen', 'screen': col, 'refs': chars,
                        'prompt': ('Chroma-key cut-out plate for compositing. Show ONLY the main subject(s) and the important props of this shot, same pose and expression, '
                                   'full figure with nothing cropped, centered with margin, on a perfectly flat uniform solid %s chroma screen (%s) that fills the whole frame. '
                                   'No floor, no scenery, no cast shadow, no reflections, no %s anywhere on the subject, crisp clean edges, soft even studio light. Shot: %s') % (col, hexv, col, pr)})
        if mode in ('both', 'edit'):
            out.append({'n': it.get('n'), 'label': 'K' + lab, 'kind': 'green', 'name': 'green_edit', 'screen': col, 'refs': [lab],
                        'prompt': ('Edit the attached image: keep the subject(s) and their props exactly as they are - same pose, expression, framing, size and position, nothing redrawn - '
                                   'and replace everything else (background, floor, scenery, sky) with a perfectly flat uniform solid %s chroma screen (%s). '
                                   'No shadow on the screen, no %s spill on the subject, crisp edges.') % (col, hexv, col)})
    return out


def loop_items(items, cap=5):
    """1.4.5: background loops = the places that carry the video: an environment seen in MORE than 3 shots, or in a KEY shot
    (hook / payoff / last shot, marked 'key' by the storyboard page). 3 to `cap` (default 5) per Short, most important first;
    when fewer qualify, the most used places (2+ shots) fill up to 3. One 5-8 s seamless loop each (first = last frame = the plate)."""
    cap = int(cap or 0)
    if cap <= 0:
        return []
    use, key = {}, set()
    for it in items:
        if it.get('kind', 'shot') == 'shot':
            for r in it.get('refs') or []:
                if r != '00':
                    use[r] = use.get(r, 0) + 1
                    if it.get('key'):
                        key.add(r)
    envs = {str(it['label']): it for it in items if it.get('kind') == 'ref' and str(it.get('label')) != '00'}
    rank = lambda r: (-(r in key), -use.get(r, 0))
    best = sorted([r for r in envs if use.get(r, 0) > 3 or r in key], key=rank)[:cap]
    if len(best) < min(3, cap):
        best += sorted([r for r in envs if r not in best and use.get(r, 0) >= 2], key=rank)[:min(3, cap) - len(best)]
    return [{'n': 0, 'label': 'L' + r, 'kind': 'loop', 'name': 'loop_' + r, 'refs': [r], 'uses': use.get(r, 0), 'key': r in key,
             'prompt': ('Seamless 5-8 second looping ambient background of exactly this place. The attached image is both the first and the last frame. Locked-off static camera, '
                        'nothing happens, no people, no animals, no characters, no text. Only subtle natural ambient motion: %s. Keep composition, lighting and colours identical to the frame. %s')
                       % (loop_hint(envs[r].get('prompt', '') + ' ' + envs[r].get('name', '')), str(envs[r].get('prompt') or '')[:400])} for r in best]


class FlowBot(GemMixin, GapImgMixin):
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
        self.ex = {}                  # 1.4.2: 📦 export state per job id
        self.gapweb = None            # 1.4.5: the GapGPT robot Chrome (gapweb.GapWeb), set by the engine
        self.img_review = None        # 1.4.5: fn(prompt, ref_paths, image_path, screen) -> scores (Gemini), set by the engine
        self._recover_interrupted()

    # ------------------------------------------------------------------ small helpers
    @staticmethod
    def _load(p, d):
        try:
            return json.load(open(p, encoding='utf-8'))
        except Exception:
            return d

    # ------------------------------------------------------------------ v11.6: ♻️ resume after MemeVault was closed
    def _disk_files(self, job, it):
        """images of this item that are on disk in the job folder but not yet in its list (saved just before a crash)"""
        out = job.get('out') or ''
        if not os.path.isdir(out):
            return []
        pre = f"shot_{str(it['label']).zfill(2)}"
        have = set(it.get('files') or [])
        return [n for n in sorted(os.listdir(out)) if n.startswith(pre) and len(n) > len(pre) + 1 and n[len(pre)] in 'abcdefghijklmnop'
                and n[len(pre) + 1] == '.' and n.rsplit('.', 1)[-1].lower() in ('png', 'jpg', 'jpeg', 'webp') and n not in have
                and os.path.getsize(os.path.join(out, n)) > 5000]

    def _recover_interrupted(self):
        """On start: a job whose items still say 'typing/waiting/…' was cut off when MemeVault closed. Images already saved
        on disk are taken in, the rest becomes 'error' so «🔁 دوباره برای خطاها» continues from exactly there (and first
        collects what Flow finished in its project while MemeVault was closed)."""
        last, changed = None, False
        for job in self.jobs:
            stale = 0
            for it in job.get('items', []):
                if it.get('status') == 'done':
                    continue
                if it.get('status') == 'manual':
                    continue                      # 1.4.5: a video made by hand in Flow
                inflight = it.get('status') not in ('error', 'failed')
                extra = self._disk_files(job, it)
                if extra:
                    it['files'] = (it.get('files') or []) + extra
                    it.update(status='done', err='', recovered=True); it.pop('redo_keep', None); changed = True
                elif inflight:
                    it.update(status='error', err='Trilomo وسط کار بسته شد؛ «🔁 دوباره برای خطاها» از همین‌جا ادامه می‌دهد', tab=None)
                    stale += 1; changed = True
                if inflight:
                    job['interrupted'] = True
            if job.get('interrupted') and stale:
                last = job
        if changed:
            self._save_jobs()
        if last is not None and self.jobs and last is self.jobs[-1]:
            dn = sum(1 for i in last['items'] if i['status'] == 'done')
            self.st['job'] = last
            self.st['status'] = 'stopped'
            self.st['msg_fa'] = (f'♻️ دفعه‌ی قبل Trilomo وسط کار بسته شد: {dn} از {len(last["items"])} عکس ساخته شده بود و نگه داشته شد. '
                                 '«🔁 دوباره برای خطاها» فقط بقیه را می‌سازد (اول عکس‌هایی را که Flow در این فاصله تمام کرده جمع می‌کند).')

    def _reuse_prev(self, job, source_id):
        """v11.6: images of the same storyboard made earlier (same prompt, same reference sheets, same ratio) are copied into
        the new job instead of being generated again. A shot whose reference sheet is new is made new too."""
        prev = sorted([x for x in self.jobs if x is not job and str(x.get('source_id')) == str(source_id) and x.get('aspect', '9:16') == job['aspect']],
                      key=lambda x: x.get('created', 0), reverse=True)
        pool = {}
        for pj in prev:
            for it in pj.get('items', []):
                if it.get('status') != 'done':
                    continue
                fs = [f for f in (it.get('files') or []) if os.path.isfile(os.path.join(pj['out'], f))]
                if fs:
                    pool.setdefault((it.get('kind'), str(it['label']), _norm(it['prompt'])), (pj, it, fs))
        n, ok_labels = 0, set()
        for it in job['items']:  # reference sheets come first in the list
            hit = pool.get((it['kind'], it['label'], _norm(it['prompt'])))
            if not hit:
                continue
            pj, old, fs = hit
            if len(fs) < job['per'] or sorted(old.get('refs') or []) != sorted(it.get('refs') or []) \
                    or any(r not in ok_labels for r in it.get('refs') or []):
                continue
            try:
                for f in fs:
                    dst = os.path.join(job['out'], f)
                    if not os.path.exists(dst):
                        try:
                            os.link(os.path.join(pj['out'], f), dst)  # no extra disk space
                        except Exception:
                            shutil.copy2(os.path.join(pj['out'], f), dst)
            except Exception as e:
                self.log(f'reuse {it["label"]}: {e}'); continue
            it.update(status='done', files=list(fs), err='', reused_from=pj['id'], engine=old.get('engine'), gem_model=old.get('gem_model'),
                      ref_used=list(old.get('ref_used') or []), bases=list(old.get('bases') or []))
            for k in ('qc', 'pick_manual', 'flow_err', 'shared_from'):
                if old.get(k):
                    it[k] = old[k]
            if old.get('pick') in fs:
                it['pick'] = old['pick']
            ok_labels.add(it['label']); n += 1
        return n

    def _save_jobs(self):
        try:
            json.dump(self.jobs[-20:], open(self.jobs_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass
        try:
            self._up_scan()
        except Exception as e:
            self.log(f'2K: {str(e)[:100]}')

    # ---------------------------------------------------------------- 1.4.7: local 2K upscale (Real-ESRGAN, background)
    def upq(self):
        if getattr(self, '_upq', None) is None:
            import upscale as UP
            self._upq = UP.Queue(os.path.join(self.data_dir, 'tools'), self.cfg, log=self.log)
        return self._upq

    def _up_scan(self, jobs=None):
        """every finished image (any engine) goes to the upscaler once; the file is replaced in place (original in _orig/)"""
        if not self.cfg.get('up_on', True):
            return 0
        n = 0
        for job in (jobs or self.jobs[-3:]):
            for it in job.get('items') or []:
                if it.get('status') != 'done' or it.get('kind') == 'loop' or it.get('shared_from'):
                    continue                             # 1.5.10: a shared background is cut from its (upscaled) master instead
                L = int(self.cfg.get('up_long') or 3840)
                if it.get('up_done') and int(it.get('up_L') or 2560) < L:
                    it['up_done'] = []                   # 1.5.10: made at 2K before -> made again (from _orig) at the new size
                for f in it.get('files') or []:
                    if not f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')) or f in (it.get('up_done') or []):
                        continue
                    path = os.path.join(job['out'], f)
                    if not os.path.isfile(path):
                        continue

                    def cb(st, err, it=it, f=f, L=L):
                        if st in ('done', 'skip'):
                            it['up_done'] = list(dict.fromkeys((it.get('up_done') or []) + [f])); it['up_L'] = L
                            if st == 'done':
                                it['up_n'] = it.get('up_n', 0) + 1
                        elif err and err != 'NO_UPSCALER':
                            it['up_err'] = err[:120]
                        try:
                            json.dump(self.jobs[-20:], open(self.jobs_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                        except Exception:
                            pass
                    n += bool(self.upq().add((job['id'], f, L), path, cb))
        return n

    def up_state(self):
        q = getattr(self, '_upq', None)
        return {'on': bool(self.cfg.get('up_on', True)), 'model': self.cfg.get('up_model') or 'high-fidelity-4x', 'long': int(self.cfg.get('up_long') or 3840),
                'left': q.left() if q else 0, 'err': (q.err if q else '') or '', 'ready': bool(q and q.exe)}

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
                'running': bool(self._thread and self._thread.is_alive()), 'job': j, 'gem': self.gem_state(), 'gapimg': self.gi_state(), 'live': self.live_state(), 'up': self.up_state(),
                'export': self.ex, 'export_root': self.export_root(), 'export_upscale': bool(self.cfg.get('flow_export_upscale', True)),
                'history': [{'id': x['id'], 'title': x['title'], 'done': sum(1 for i in x['items'] if i['status'] == 'done'), 'n': len(x['items'])} for x in self.jobs[-8:]][::-1]}

    def live_state(self, source_id=None):
        """1.1: settings + today's loop credits (for the Trilomo layers page)"""
        ok, why, info = self.loop_budget(source_id)
        return {'flow_green': self.cfg.get('flow_green', 'off'), 'loop_cap': int(self.cfg.get('loop_cap', 0) or 0),
                'img_budget': int(self.cfg.get('img_budget') or MAX_IMAGES),
                'flow_loop_daily': int(self.cfg.get('flow_loop_daily') or 30), 'flow_loop_peak_skip': bool(self.cfg.get('flow_loop_peak_skip', True)),
                'loop_ok': ok, 'loop_why': why, **info}

    def with_extras(self, prompts, extras=None):
        """1.1: + green-screen variants and background loops (settings: flow_green both|edit|gen|off, loop_cap 0..3). extras=False: none"""
        ex = extras if isinstance(extras, dict) else {}
        base = [p for p in prompts if p.get('kind') not in EXTRA_KINDS]
        have = {str(p.get('label')) for p in prompts}
        add = direction_assets(base)
        if extras is False:
            add += green_items([p for p in base if p.get('look')] + [p for p in base if str(p.get('label')) == '00'], 'off')
        else:
            add += green_items(base, ex.get('green', self.cfg.get('flow_green', 'off'))) + loop_items(base, ex.get('loops', self.cfg.get('loop_cap', 0)))
        return self._fit_budget(prompts + [a for a in add if a['label'] not in have])

    def _fit_budget(self, items, cap=None):
        """1.6: keep the sheets, the shots and the composites; drop the decorative extras first, never a picture
        another picture depends on. Guarantees the job stays inside the picture budget (default 20)."""
        cap = int(cap if cap is not None else (self.cfg.get('img_budget') or MAX_IMAGES) or 0)
        if cap <= 0 or len(items) <= cap:
            return items
        rank = lambda item: 0 if item.get('kind') == 'loop' else 1 if item.get('kind') == 'green' else 9
        # 1.6: when the budget is tight the LAST shots lose their extra first - the hook keeps its cut-out plate
        order = lambda item: (rank(item), int(item.get('n') or 0))
        work = list(items)
        while len(work) > cap:
            used = {str(ref) for item in work for ref in (item.get('required_refs') or [])}
            removable = [item for item in work if rank(item) < 9 and str(item.get('label')) not in used]
            if not removable:
                break
            victim = max(removable, key=order)
            work = [item for item in work if item is not victim]
        labels = {str(item.get('label')) for item in work}
        return [item for item in work
                if rank(item) >= 9 or all(str(ref) in labels for ref in (item.get('required_refs') or []))]

    def start(self, title, prompts, tabs=2, aspect='9:16', per=1, pick_pause=False, engine=None, source_id=None, reuse=True, extras=None, pick_auto=False):
        if self._thread and self._thread.is_alive():
            raise RuntimeError('BUSY')
        prompts = [p for p in LG.safe_prompts(prompts) if (p.get('prompt') or '').strip()][:60]
        if not prompts:
            raise RuntimeError('NO_PROMPTS')
        prompts = self.with_extras(prompts, extras)
        jid = time.strftime('%Y%m%d_%H%M%S')
        while any(x['id'] == jid for x in self.jobs):
            jid = jid[:15] + '_' + str(int(jid[16:] or 1) + 1)
        out = os.path.join(self.out_root_fn(), 'in_house', 'flow', f'{jid}_{_safe(title)}')
        os.makedirs(out, exist_ok=True)
        job = {'id': jid, 'title': title or 'storyboard', 'out': out, 'tabs': max(1, min(4, int(tabs or 2))), 'aspect': aspect if aspect in ('9:16', '16:9') else '9:16',
               'per': 2 if int(per or 1) == 2 else 1, 'created': time.time(), 'source_id': source_id, 'pick_pause': bool(pick_pause),
               'pick_auto': bool(pick_auto) and not pick_pause,
               'engine': engine if engine in ENGINES else (self.cfg.get('img_engine') or 'auto'),
               'items': [{'n': p.get('n', i + 1), 'label': str(p.get('label') or p.get('n', i + 1)), 'prompt': p['prompt'].strip(), 'status': 'queued', 'files': [], 'err': '', 'tab': None,
                          'kind': p.get('kind') if p.get('kind') in ('ref',) + EXTRA_KINDS else 'shot', 'name': str(p.get('name') or '')[:60], 'screen': p.get('screen') or '',
                          'refs': [str(r) for r in (p.get('refs') or [])][:6], 'ref_used': [], 'ref_err': '',
                          'required_refs': [str(r) for r in (p.get('required_refs') or [])][:6],
                          'video': str(p.get('video') or '')[:3000], 'key': bool(p.get('key')), 'uses': int(p.get('uses') or 0),
                          'sep': int(p.get('sep') or 0), 'role': p.get('role'), 'dir': p.get('dir') if isinstance(p.get('dir'), dict) else None,
                          **({'bg_from': str(p['bg_from']), 'crop': dict(p['crop'])} if p.get('bg_from') and isinstance(p.get('crop'), dict) else {})}
                         for i, p in enumerate(prompts)]}
        labels = {it['label'] for it in job['items']}
        for it in job['items']:
            it['refs'] = [r for r in it['refs'] if r in labels and r != it['label']]
        kinds = {it['label']: it['kind'] for it in job['items']}
        for it in job['items']:                          # 1.5.10: a shared background needs its master in this job (a shot, not a sharer itself)
            if it.get('bg_from') and (kinds.get(it['bg_from']) != 'shot' or it['bg_from'] == it['label']
                                      or any(x.get('bg_from') for x in job['items'] if x['label'] == it['bg_from'])):
                it.pop('bg_from', None); it.pop('crop', None)
        # reference sheets first, so the shots can use them
        job['items'].sort(key=asset_order)
        reused = self._reuse_prev(job, source_id) if (reuse and source_id is not None) else 0
        job['reused'] = reused
        self._derive_shared(job)
        if reused and job['pick_pause'] and all(x['status'] == 'done' for x in job['items'] if asset_order(x) == 0):
            job['picked'] = True  # the sheets were already chosen last time
        self.jobs.append(job); self._save_jobs()
        self.st['job'] = job; self._stop = False
        if reused:
            self.log(f'♻️ {reused} image(s) reused from earlier runs of this storyboard')
        if all(x['status'] == 'done' for x in job['items']):
            self._set('done', f'♻️ هر {len(job["items"])} عکس این استوری‌بورد از دفعه‌ی قبل آماده بود؛ چیزی دوباره ساخته نشد. '
                              'اگر عکس تازه می‌خواهی، تیک «♻️ عکس‌های آماده‌ی قبلی دوباره ساخته نشوند» را بردار.')
            return job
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
        if engine in ENGINES:
            job['engine'] = engine  # v11.5: '🍌 make the failed ones with the Gemini app' / 1.4.5 '🟣 with GapGPT'
        for it in job['items']:
            if it['status'] != 'done':
                it.update(status='queued', err='', ref_err='', tries=0)
                it.pop('hold_until', None)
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

    async def _wait_continue(self, status, msg, poll=None, max_s=1800, join=False):
        """Pause until the user presses Continue in MemeVault (or poll() becomes true).
        Several tabs may need the user at once: they queue up and are shown one after another.
        1.4.7 join=True: tabs that were already waiting for the SAME thing are released by that one press
        (each tab then checks its own page again) - one «▶️ ادامه» instead of one per tab."""
        if getattr(self, '_wait_lock', None) is None:
            self._wait_lock = asyncio.Lock()
        t_req = time.time()
        async with self._wait_lock:
            if join and (getattr(self, '_released', None) or {}).get(status, 0) > t_req:
                return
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
        if getattr(self, '_released', None) is None:
            self._released = {}
        self._released[status] = time.time()

    async def _run(self, job):
        from playwright.async_api import async_playwright
        if (job.get('engine') or self.cfg.get('img_engine')) == 'gapgpt':   # 1.4.5: GapGPT only - Flow and its Chrome are not touched
            self._wait_lock = asyncio.Lock()
            try:
                await self._gi_phase(job)
                self._finish_msg(job)
            except asyncio.CancelledError:
                self._set('stopped', 'متوقف شد.')
            return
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
            await chrome_downloads_normal(browser)                 # 1.3.16: your own downloads keep their names
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            pages = []; self._new_tabs = []
            self._net = getattr(self, '_net', []); self._net_job = job; self._xr = {'n': 0, 'once': set()}

            import urllib.parse as _up
            _host = _up.urlparse(self.url).netloc or 'labs.google'

            async def _net_on(resp):  # 1.4.4: shapes of Flow's answers for the 🩻 report (no values)
                try:
                    if not (_host in resp.url or re.search(r'labs\.google|googleapis|aisandbox', resp.url)) or resp.request.resource_type in ('stylesheet', 'script', 'image', 'font', 'media'):
                        return
                    ct = (resp.headers or {}).get('content-type', '')
                    body = await resp.text() if re.search(r'json|text|protobuf', ct) else ''
                    self._net_note(resp, body[:3_000_000])
                except Exception:
                    pass
            ctx.on('response', lambda r: asyncio.ensure_future(_net_on(r)))
            try:
                if engine == 'gemini':  # v11.5: Gemini app only - Flow is not opened at all
                    await self._gem_phase(ctx, job)
                    for it in job['items']:            # 1.4.7: background loops -> the 🎬 card (made by hand in Flow)
                        if it.get('kind') == 'loop' and it['status'] != 'done':
                            it.update(status='manual', err='', engine='manual')
                    self._finish_msg(job); return
                first = await ctx.new_page(); pages.append(first)
                await self._goto(first)
                if not await self._logged_in(first, 15):
                    auto_wait = float(self.cfg.get('flow_login_wait_auto') or 300) if engine == 'auto' else 1800
                    await self._wait_continue('need_login', 'در پنجره‌ی Chrome ربات وارد حساب گوگل شو (ترجیحاً یک حساب جدا) و صفحه‌ی Google Flow را باز کن. وقتی صفحه‌ی پروژه‌ها را دیدی «▶️ ادامه» را بزن.'
                                              + (f' (اگر تا {int(auto_wait // 60)} دقیقه وارد نشوی، همه با 🍌 اپ Gemini ساخته می‌شوند.)' if engine == 'auto' else ''),
                                              poll=lambda: self._logged_in(first, 1), max_s=auto_wait, join=True)
                    if engine == 'auto' and not await self._logged_in(first, 2) and not self._stop:
                        self.log('auto: Flow is not logged in -> everything goes to the Gemini app')
                        await self._gem_phase(ctx, job); self._finish_msg(job); return
                    await self._goto(first)
                if self._proj_urls(job) and self._missing(job) and self.cfg.get('flow_final_sync', True):  # 🔁 retry: first collect what Flow already made
                    self._set('running', 'اول عکس‌هایی که Flow قبلاً ساخته جمع می‌شوند (در همان پروژه‌ی قبلی)…')
                    await self._sync(first, job, self._proj_urls(job))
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
                    await self._sync(first, job, list(dict.fromkeys(self._proj_urls(job) + [p.url for p in pages if '/project/' in p.url])))
                if engine == 'auto' and not self._stop and any(x['status'] != 'done' and x.get('kind') != 'loop' for x in job['items']):
                    left = [x for x in job['items'] if x['status'] != 'done' and x.get('kind') != 'loop']
                    self.log(f'auto: {len(left)} item(s) Flow could not make -> Gemini app')
                    for x in left:
                        x['flow_err'] = x.get('err', '')
                    await self._gem_phase(ctx, job, only=left)
                self._finish_msg(job)
            except asyncio.CancelledError:
                self._set('stopped', 'متوقف شد.')
            finally:
                self._save_jobs()
                try:
                    with open(os.path.join(self.xray_dir(), 'net.json'), 'w', encoding='utf-8') as f:
                        json.dump(self._net, f, ensure_ascii=False, indent=0)
                except Exception:
                    pass
                if not self.cfg.get('flow_keep_tabs'):
                    for p in pages + getattr(self, '_new_tabs', []):
                        try:
                            await p.close()
                        except Exception:
                            pass
                try:
                    await browser.close()  # over CDP this only disconnects; the user's Chrome stays open
                except Exception:
                    pass

    def _finish_msg(self, job):
        self._derive_shared(job)
        items = [i for i in job['items'] if i['status'] != 'manual']          # 1.4.5: videos made by hand in Flow are not counted
        man = len(job['items']) - len(items)
        done = sum(1 for i in items if i['status'] == 'done')
        g = sum(1 for i in items if i['status'] == 'done' and i.get('engine') == 'gemini')
        gp = sum(1 for i in items if i['status'] == 'done' and i.get('engine') == 'gapgpt')
        if self._stop:
            self._set('stopped', f'متوقف شد. {done} از {len(items)} ساخته شد.')
        else:
            bad = len(items) - done
            self._set('done', f'تمام شد: {done} از {len(items)} عکس ساخته شد' + (f' ({g} تا با 🍌 اپ Gemini)' if g else '') + (f' ({gp} تا با 🟣 GapGPT)' if gp else '')
                      + (f'، {bad} مورد خطا دارد («🔁 دوباره برای خطاها»).' if bad else '.') + ' عکس‌ها در کتابخانه‌ی «🎨 ساخته‌های من» (in_house/flow) هم هستند.'
                      + (f' 🎬 {man} لوپ پس‌زمینه را خودت در Flow بساز (کارت «لوپ‌های پس‌زمینه برای Flow» پایین همین کادر).' if man else ''))

    @staticmethod
    def _missing(job):
        return [x for x in job['items'] if x['status'] != 'done' and x.get('sent_txt') and not x.get('redo_keep')]

    async def _sync(self, page, job, urls):
        """open the project page(s) again: Flow's media list carries every image with its prompt -> late images find their shot"""
        async def on(resp):  # noqa: the media list of the project names every image with its prompt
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
            for u in list(dict.fromkeys(urls))[:6]:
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

    # ------------------------------------------------------------------ 1.4.2: one project per job, remembered
    def _shared(self):
        return (self.cfg.get('flow_project_mode') or 'shared') != 'per_tab'

    def _project_url(self, job, i):
        tp = job.get('tab_proj') or {}
        if self._shared():
            return job.get('proj') or tp.get(str(i)) or next(iter(tp.values()), None) or (job.get('projects') or [None])[0]
        return tp.get(str(i)) or (job.get('proj') if i == 0 else None)

    def _remember_project(self, job, i, url):
        if '/project/' not in (url or ''):
            return
        url = url.split('#')[0]
        job.setdefault('tab_proj', {})[str(i)] = url
        if not job.get('proj'):
            job['proj'] = url
        if url not in job.setdefault('projects', []):
            job['projects'].append(url)
        self._save_jobs()

    def _proj_urls(self, job):
        """every project this job used: the ones of the missing items first (where their images must be)"""
        miss = [x.get('proj') for x in job['items'] if x['status'] != 'done' and x.get('proj')]
        return [u for u in dict.fromkeys(miss + [job.get('proj')] + list((job.get('tab_proj') or {}).values()) + list(job.get('projects') or [])) if u]

    def _crowded(self, job, it):
        """another tab is waiting for an image in the SAME project: an unlabelled new image could be theirs"""
        return self._shared() and int(job.get('tabs') or 1) > 1 and any(x is not it and x.get('status') == 'waiting' for x in job['items'])

    async def _open_project(self, page, job, tab_no):
        url = self._project_url(job, tab_no)
        if not url and self._shared() and tab_no > 0:  # tab 1 is creating the job's project: use the same one
            t0 = time.time()
            while not job.get('proj') and time.time() - t0 < float(self.cfg.get('flow_proj_wait') or 120) and not self._stop:
                await asyncio.sleep(1)
            url = job.get('proj')
        if url:
            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            except Exception as e:
                self.log(f'tab {tab_no + 1}: project: {str(e)[:80]}')
            await self._sleep(1.5, 3); await self._dismiss(page)
            if '/project/' in page.url and await self._wait_ready(page, 2):
                self.log(f'tab {tab_no + 1}: back in the job\'s project (no new project)')
                self._remember_project(job, tab_no, page.url)
                await self._ensure(page, 'prompt', 10)
                return await self._image_mode(page, job)
            self.log(f'tab {tab_no + 1}: the saved project did not open -> a new one')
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
        self._remember_project(job, tab_no, page.url)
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
                if 'crash' in str(e).lower() or page.is_closed():
                    return False  # 1.4.4: a crashed tab is replaced by the worker, not reloaded again and again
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
                    if w.get('video_ok') and (w.get('cur') or {}).get('kind') == 'loop':
                        w['vsent'] = True; self.log(f'tab {i + 1}: background loop request allowed (Veo Lite, one click)')
                        await route.continue_(); return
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
                    if owner is None and cur is not None and base not in w.setdefault('known', set()) and w['armed'] and self.cfg.get('flow_loose_urls', True) and not w.get('known_list') and not self._crowded(job, cur):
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
        async def attach(p):
            await p.route(ROUTE_RX, guard)
            p.on('response', on_resp)
            p.on('request', on_req)
            p.on('framenavigated', on_nav)
            p.on('crash', lambda *_: w.__setitem__('crashed', True))

        async def fresh_tab():  # 1.4.4: Chrome's "Aw, Snap!" (Flow ran out of memory): a crashed tab is never reloaded again, a new one takes over
            nonlocal page
            self.log(f'tab {i + 1}: the Chrome tab crashed -> a fresh tab in the same project')
            old = page
            page = await old.context.new_page()
            self._new_tabs = getattr(self, '_new_tabs', []) + [page]
            await attach(page)
            try:
                await old.close()
            except Exception:
                pass
            w['crashed'] = False
            return await self._open_project(page, job, i)
        await attach(page)
        try:
            await self._sleep(0.3 + i * 2.5, 1 + i * 3)  # stagger tabs
            mode_ok = await self._open_project(page, job, i)
            if w.get('crashed') or page.is_closed():
                mode_ok = await fresh_tab()
            self.log(f'tab {i + 1}: project ready, image mode {"confirmed" if mode_ok else "not confirmed (guard will check)"}')
            while not self._stop:
                if w.get('crashed') or page.is_closed():
                    await fresh_tab()
                it = self._next(job, i)
                if it is None:
                    break
                if it == 'wait':  # a shot needs a reference sheet another tab is still making
                    await asyncio.sleep(2); continue
                if it == 'pick':
                    await self._wait_continue('paused', '⭐ برگه‌های مرجع ساخته شدند. در Trilomo روی بهترین عکس هر برگه کلیک کن (ستاره می‌گیرد)، بعد «▶️ ادامه» را بزن تا شات‌ها با همان مرجع‌ها ساخته شوند.', join=True)
                    job['picked'] = True; job['picking'] = False; self._set('running', 'ساخت شات‌ها با مرجع…'); continue
                await self._one(page, i, job, it, w)
                self._save_jobs()
                w['gens'] = w.get('gens', 0) + 1
                if w.pop('recover', None) and not self._stop:  # something went wrong: breathe, reload the project, try again later
                    wait = w.pop('backoff', 20)
                    self._set('running', f'تب {i + 1}: Flow خطا داد؛ {wait} ثانیه صبر و تلاش دوباره (خودکار)…')
                    await asyncio.sleep(wait)
                    await self._settle(page, job, i)                 # 1.4.2: a tile still at 60 % is never reloaded away
                    await self._recover(page, job, i, w)
                    self._set('running', 'ادامه…')
                elif w['gens'] % int(self.cfg.get('flow_refresh_every') or 8) == 0 and not self._stop:
                    if await self._settle(page, job, i, float(self.cfg.get('flow_settle_refresh') or 90)):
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

    async def _progress(self, page):
        try:
            return await page.evaluate(PROGRESS_JS) or []
        except Exception:
            return []

    async def _settle(self, page, job, i, max_s=None):
        """1.4.2: wait while Flow still shows a generation in progress on this page. True = nothing in progress (safe to reload)."""
        max_s = float(max_s or self.cfg.get('flow_settle_max') or 300)
        t0, said = time.time(), False
        while not self._stop and time.time() - t0 < max_s:
            pr = await self._progress(page)
            if not pr:
                return True
            if not said:
                said = True; pc = max(pr)
                self.log(f'tab {i + 1}: Flow is still generating ({pc}%)' if pc >= 0 else f'tab {i + 1}: Flow is still generating')
                self._set('running', f'تب {i + 1}: Flow هنوز در حال ساخت است' + (f' ({pc}٪)' if pc >= 0 else '') + '؛ صبر می‌کنم، صفحه تازه نمی‌شود…')
            await asyncio.sleep(3)
        return not await self._progress(page)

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

    def _derive_shared(self, job):
        """1.5.10: shots that share a place's master background are CUT from it (zoom / new centre / blur / tilt) as soon as the master
        is finished - no generation, no credits. A master that failed -> the shot is generated on its own after all. -> number cut"""
        by = {x['label']: x for x in job['items']}; n = 0
        for it in job['items']:
            mf = it.get('bg_from')
            if not mf or it['status'] == 'done':
                continue
            m = by.get(mf)
            if not m or m['status'] in ('error', 'manual', 'failed'):
                it.pop('bg_from', None); it.pop('crop', None); it['shared_err'] = 'master failed'
                if it['status'] not in ('queued', 'typing', 'waiting'):
                    it['status'] = 'queued'
                continue
            if m['status'] != 'done' or not m.get('files'):
                continue
            try:
                import plates
                srcs = [f for f in ([m['pick']] if m.get('pick') in m['files'] else []) + list(m['files']) if os.path.isfile(os.path.join(job['out'], f))]
                srcs = list(dict.fromkeys(srcs))[:max(1, int(job.get('per') or 1))]
                files = []
                for k, f in enumerate(srcs):
                    name = 'shot_%s%s.png' % (str(it['label']).zfill(2), 'abcdefgh'[k])
                    plates.cut(os.path.join(job['out'], f), os.path.join(job['out'], name), it.get('crop'))
                    files.append(name)
                if not files:
                    continue
                it.update(status='done', files=files, err='', engine='shared', shared_from=mf, tab=None)
                n += 1
            except Exception as e:
                self.log(f'shared plate {it["label"]} <- {mf}: {e}')
                it.pop('bg_from', None); it.pop('crop', None); it['shared_err'] = str(e)[:120]
        if n:
            self.log(f'🖼️ {n} background(s) cut from a shared master plate (not generated)')
            self._save_jobs()
        return n

    def _next(self, job, tab=0):
        """Next item for a tab: reference sheets first; a shot waits until the sheets it uses are finished.
        1.1: background loops come last, only on tab 1, after every image is finished (the composer goes back to image mode afterwards).
        1.5.10: a shot that shares a master background is never sent; it is cut from the master when that is done."""
        self._derive_shared(job)
        items = job['items']; by = {x['label']: x for x in items}
        busy = ('queued', 'typing', 'waiting')
        now = time.time()
        if any(x.get('bg_from') and x['status'] == 'queued' for x in items) and not any(
                x['status'] == 'queued' and not x.get('bg_from') and x['kind'] != 'loop' for x in items) \
                and not any(x['status'] in ('typing', 'waiting') and not x.get('bg_from') for x in items):
            for x in items:                              # nothing left that could make their master -> make them on their own
                if x.get('bg_from') and x['status'] == 'queued':
                    x.pop('bg_from', None); x.pop('crop', None)
        queued = [x for x in items if x['status'] == 'queued' and x['kind'] != 'loop' and x.get('hold_until', 0) <= now and not x.get('bg_from')]
        if not queued and any(x.get('bg_from') and x['status'] == 'queued' for x in items):
            return 'wait'                                # their master is still being made
        if not queued and any(x['status'] == 'queued' and x.get('hold_until', 0) > now for x in items):
            return 'wait'  # 1.4.2: only items on hold (a failed try may still deliver its image) -> wait, don't re-send yet
        if not queued:
            loops = [x for x in items if x['kind'] == 'loop' and x['status'] == 'queued']
            if not loops or tab != 0:
                return None
            if any(x['kind'] != 'loop' and x['status'] in busy for x in items):
                return 'wait'
            loops[0]['status'] = 'typing'; return loops[0]
        if job.get('picking'):
            return 'wait'
        for it in queued:
            if asset_order(it) == 0:
                it['status'] = 'typing'; return it
        refs_left = any(asset_order(x) == 0 and x['status'] in busy for x in items)
        if job.get('pick_pause') and not job.get('picked') and any(asset_order(x) == 0 for x in items):
            if refs_left:
                return 'wait'  # no shot starts before the user has picked the best sheets
            if any(asset_order(x) == 0 and x.get('files') for x in items):
                job['picking'] = True
                return 'pick'
        for it in queued:
            if any(by.get(r, {}).get('status') in busy for r in it.get('refs') or []):
                continue
            missing = [label for label in it.get('required_refs', []) if not by.get(label, {}).get('files')]
            if missing:
                it.update(status='error', err='SHOT_REFERENCE_MISSING: ' + ', '.join(missing))
                continue
            if it.get('name') == 'green_edit' and not any((by.get(r) or {}).get('files') for r in it.get('refs') or []):
                it.update(status='error', err='خود شات تصویر ندارد؛ نسخه‌ی سبزِ ویرایشی ساخته نشد'); continue
            it['status'] = 'typing'; return it
        return 'wait'

    # ---------------------------------------------------------------- 1.1: background loops (Veo 3.1 Lite, Frames to Video)
    def _ledger_p(self):
        return os.path.join(self.out_root_fn(), 'in_house', 'flow', 'loop_ledger.json')

    def loop_budget(self, source_id):
        """-> (ok, reason_fa, info). 10 credits a loop; per Short loop_cap (3); a rolling 24 h budget; Flow's busy hours are skipped"""
        led = self._load(self._ledger_p(), {'runs': []})
        now = time.time()
        runs = [r for r in led.get('runs') or [] if now - r.get('t', 0) < 86400]
        cost = int(self.cfg.get('flow_loop_credits') or 10)
        day = sum(int(r.get('c', cost)) for r in runs)
        budget = int(self.cfg.get('flow_loop_daily') or 30)
        mine = sum(1 for r in led.get('runs') or [] if str(r.get('sid')) == str(source_id) and r.get('ok', True))
        cap = int(self.cfg.get('loop_cap', 0) or 0)
        info = {'day': day, 'budget': budget, 'mine': mine, 'cap': cap, 'cost': cost}
        if cap <= 0:
            return False, 'پس‌زمینه‌ی زنده با Flow خاموش است', info
        if mine >= cap:
            return False, f'سقف {cap} لوپ برای این ویدیو پر شده', info
        if day + cost > budget:
            return False, f'بودجه‌ی کردیت امروز لوپ‌ها پر شده ({day}/{budget})', info
        h = time.gmtime(now).tm_hour
        if self.cfg.get('flow_loop_peak_skip', True) and 14 <= h < 17:
            return False, 'ساعت شلوغ Flow (۱۷:۳۰ تا ۲۰:۳۰ تهران) - ویدیو برای حساب رایگان معمولاً در دسترس نیست', info
        return True, '', info

    def _ledger_add(self, source_id, label, ok=True):
        p = self._ledger_p()
        led = self._load(p, {'runs': []})
        led.setdefault('runs', []).append({'t': time.time(), 'sid': source_id, 'label': label, 'c': int(self.cfg.get('flow_loop_credits') or 10), 'ok': ok})
        led['runs'] = led['runs'][-300:]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(led, open(p, 'w', encoding='utf-8'), indent=1)

    async def _video_mode(self, page, job):
        """composer -> Video · Frames · Veo 3.1 Lite · 8 s · x1. True only when 'Lite' is confirmed next to the prompt box."""
        teach = bool(self.cfg.get('flow_teach', True))
        loc, clicked = (await self._find(page, 'mode_menu', 6) or await self._heur(page, 'mode_menu')), False
        if not loc and teach:
            loc, clicked = await self._ensure(page, 'mode_menu', 2)
        if loc and not clicked:
            await loc.click(timeout=6000)
        await self._sleep(0.5, 0.9)
        for key in ('video_tab', 'frames_tab'):
            el, clicked = (await self._ensure(page, key, 4)) if teach else (await self._find(page, key, 4), False)
            if el and not clicked:
                try:
                    await el.click(timeout=5000)
                except Exception as e:
                    self.log(f'{key}: {str(e)[:80]}')
            if not el and not clicked:
                return False
            await self._sleep(0.4, 0.8)
        for key in (f"aspect_{job['aspect']}", 'count_1', 'dur_8'):
            el = await self._find(page, key, 1.5)
            if el:
                try:
                    await el.click(); await self._sleep(0.3, 0.6)
                except Exception:
                    pass
        txt = await page.evaluate(COMPOSER_JS, self.selectors('prompt'))
        if not LITE_RX.search(txt or ''):
            mm = await self._find(page, 'model_menu', 3)
            if mm:
                try:
                    await mm.click(timeout=5000); await self._sleep(0.4, 0.8)
                except Exception:
                    pass
            el, clicked = (await self._ensure(page, 'model_lite', 4)) if teach else (await self._find(page, 'model_lite', 4), False)
            if el and not clicked:
                try:
                    await el.click(timeout=5000)
                except Exception:
                    pass
            await self._sleep(0.4, 0.8)
        try:
            await page.keyboard.press('Escape')
        except Exception:
            pass
        await self._sleep(0.3, 0.6)
        txt = await page.evaluate(COMPOSER_JS, self.selectors('prompt'))
        return bool(LITE_RX.search(txt or '')) and await page.evaluate(GUARD_JS, self.selectors('prompt')) == 'video'

    async def _loop_one(self, page, i, job, it, w):
        """one background loop. Every step is checked; anything uncertain = nothing is sent (Trilomo then makes a local loop for free)."""
        it.update(status='typing', tab=i + 1, err='', engine='flow', tries=it.get('tries', 0) + 1)
        ok, why, info = self.loop_budget(job.get('source_id'))
        if not ok:
            it.update(status='error', err='⏭ ' + why + ' · پس‌زمینه‌ی زنده‌ی محلی ساخته می‌شود'); self.log(f"loop {it['label']}: skipped ({why})"); return
        refs = self._ref_files(job, it)
        if not refs:
            it.update(status='error', err='برگه‌ی محیط ساخته نشده؛ لوپ محلی ساخته می‌شود'); return
        path = refs[0][1]
        b0 = w.get('blocked', 0)        # model lists etc. blocked while the menu is in video mode are expected, not a mistake
        try:
            await self._recover(page, job, i, w)               # a clean composer (no ingredients from the images)
            if not await self._video_mode(page, job):
                it.update(status='error', err='حالت Veo 3.1 Lite / Frames تأیید نشد؛ چیزی ارسال نشد (لوپ محلی ساخته می‌شود)')
                return
            await self._attach_one(page, i, path, 'frame_start')
            await self._sleep(0.8, 1.4)
            try:
                await self._attach_one(page, i, path, 'frame_end')   # first = last frame -> a seamless loop
            except Exception as e:
                self.log(f"loop {it['label']}: end frame not set ({str(e)[:60]}) - Trilomo cross-fades the seam")
            txt = re.sub(r'\s+', ' ', LG.scrub(it['prompt'])).strip()
            it['sent_txt'] = txt; w['cur'] = it
            if not await self._type_prompt(page, txt):
                it.update(status='error', err='پرامپت لوپ نوشته نشد'); return
            if not LITE_RX.search(await page.evaluate(COMPOSER_JS, self.selectors('prompt')) or ''):
                it.update(status='error', err='مدل Lite دیگر انتخاب نیست؛ چیزی ارسال نشد'); return
            before = set(await page.evaluate(VIDS_JS))
            al0 = await self._alert_text(page)
            w['video_ok'] = True; w['vsent'] = False; w['armed'] = False
            sub = await self._find(page, 'submit', 4) or await self._heur(page, 'submit')
            if not sub:
                it.update(status='error', err='دکمه‌ی ارسال پیدا نشد'); return
            await sub.click(timeout=6000)                      # one click only (no Enter retry: a video must never be sent twice)
            t0 = time.time()
            while time.time() - t0 < 12 and not w.get('vsent'):
                await asyncio.sleep(0.5)
            await asyncio.sleep(1.5)
            w['video_ok'] = False
            if not w.get('vsent'):
                it.update(status='error', err='Flow درخواست ویدیو را نفرستاد'); return
            self._ledger_add(job.get('source_id'), it['label'])
            if '/project/' in page.url:
                it['proj'] = page.url.split('#')[0]
            it['status'] = 'waiting'
            self._set('running', f"🌊 پس‌زمینه‌ی زنده {it['label'][1:]} در Flow (Veo Lite، حدود ۱ تا ۳ دقیقه)…")
            url, t0 = None, time.time()
            while time.time() - t0 < float(self.cfg.get('flow_loop_wait') or 480) and not self._stop:
                await asyncio.sleep(3)
                new = [u for u in await page.evaluate(VIDS_JS) if u not in before]
                if new:
                    url = new[-1]; break
                al = await self._alert_text(page)
                if al and al != al0 and ERR_RX.search(al):
                    it.update(status='error', err='Flow: ' + al[:140] + ' (کردیت ناموفق برگشت داده می‌شود)'); return
            if not url:
                it.update(status='error', err='ویدیو برنگشت (زمان تمام شد)'); return
            if url.startswith('blob:'):
                import base64
                b64, _ = await page.evaluate(FETCH_JS, url); data = base64.b64decode(b64)
            else:
                if not self._ok_host(url):
                    it.update(status='error', err='آدرس ویدیو از گوگل نبود'); return
                r = await page.request.get(url, timeout=120000); data = await r.body()
            if len(data) < 50000:
                it.update(status='error', err='فایل ویدیو ناقص بود'); return
            name = f"loop_{it['label'][1:]}a.mp4"
            with open(os.path.join(job['out'], name), 'wb') as f:
                f.write(data)
            it.update(status='done', files=list(dict.fromkeys((it.get('files') or []) + [name])), err='')
            self.log(f"tab {i + 1}: loop {it['label']} -> {name} ({len(data) // 1024} KB)")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            it.update(status='error', err=str(e)[:200])
        finally:
            w['video_ok'] = False
            try:
                await self._image_mode(page, job)              # always back to image mode
            except Exception:
                pass
            w['blocked'] = b0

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
            if os.path.isfile(os.path.join(job['out'], '_orig', name)):   # 1.4.7: the picture Flow knows (before the local 2K)
                src = os.path.join(job['out'], '_orig', name)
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
        got, why = [], ''
        w['attaching'] = True
        bad = w.setdefault('ref_fail', {})
        try:
            for r, path in want:
                if bad.get(r, 0) >= int(self.cfg.get('flow_ref_give_up') or 2):
                    why = f'مرجع {r} در این تب دو بار آپلود نشد؛ بدون آن ساخته شد'; continue
                try:
                    await self._attach_one(page, i, path)
                    got.append(r); bad.pop(r, None)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    bad[r] = bad.get(r, 0) + 1
                    self.log(f'tab {i + 1}: reference {r} not attached: {e}')
                    await self._xray(page, f'ref_fail_{r}', note=str(e))
                    why = why or ('آپلود مرجع در Flow گیر کرد؛ ربات منتظر نماند و ادامه داد' if 'REF_TIMEOUT' in str(e) else '')
                    await self._close_picker(page)
        finally:
            w['attaching'] = False
        w['attached'] = names if len(got) == len(want) else None
        if len(got) < len(want):
            it['ref_err'] = f'فقط {len(got)} از {len(want)} مرجع وصل شد' + (f' ({why})' if why else '')
        return got

    async def _clear_refs(self, page, w):
        try:
            n = await page.evaluate(CLEAR_CHIPS_JS, self.selectors('prompt'))
            if n:
                await self._sleep(0.4, 0.8)
        except Exception:
            pass
        w['attached'] = None

    async def _attach_one(self, page, i, path, trigger='ref_add'):
        """1.4.2: a hard time limit around the whole reference step: Flow's upload page can never hold the robot again.
        On a timeout: Escape, picker closed, RuntimeError('REF_TIMEOUT') -> the shot is made without this reference (noted on the card)."""
        lim = float(self.cfg.get('flow_ref_timeout') or 150)
        try:
            return await asyncio.wait_for(self._attach_one_inner(page, i, path, trigger), lim)
        except asyncio.TimeoutError:
            self.log(f'tab {i + 1}: reference {os.path.basename(path)}: no result in {int(lim)} s -> skipped (Escape, picker closed)')
            for _ in range(2):
                try:
                    await page.keyboard.press('Escape'); await asyncio.sleep(0.5)
                except Exception:
                    pass
            await self._close_picker(page); await self._close_dialogs(page)
            if self.st.get('status') in ('teach', 'paused'):
                self._set('running', 'ادامه بدون آن مرجع…')
            raise RuntimeError('REF_TIMEOUT')

    async def _set_file_input(self, page, path):
        """1.4.2: give the file straight to the page's file field (no system file dialog that could hang)"""
        try:
            inp = page.locator("[data-mv-picker] input[type=file], [role='dialog'] input[type=file], input[type=file][accept*='image']")
            if not await inp.count():
                inp = page.locator('input[type=file]')
            if await inp.count():
                await inp.last.set_input_files(path)
                return True
        except Exception as e:
            self.log(f'file input: {str(e)[:80]}')
        return False

    async def _attach_one_inner(self, page, i, path, trigger='ref_add'):
        """v11.2: works with the old dialog and the 2026 asset picker. Never waits forever: every step has a timeout,
        and the reference counts only if a new chip really appears next to the prompt box."""
        name = os.path.basename(path); stem = os.path.splitext(name)[0]; prefix = stem.split('_')[0] + '_'
        await self._close_picker(page)
        chips0 = await page.evaluate(CHIPS_JS, self.selectors('prompt'))
        add, clicked = (await self._find(page, trigger, 6) or await self._heur(page, trigger)), False
        if not add:
            add, clicked = await self._ensure(page, trigger, 6)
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
        if await page.evaluate(PICKER_JS):  # 🩻 once per run: how the picker really looks
            await self._xray(page, 'picker', once=True)
        # 1.4.4: 0) is this picture already in the project (made by Flow or uploaded before, under Flow's own title)? -> add it, no upload
        if sbox:
            try:
                await sbox.fill(''); await asyncio.sleep(0.8)
            except Exception:
                pass
        if await self._hash_pick(page, i, path, chips0):
            self.log(f'tab {i + 1}: reference {stem} found in the project by its picture -> added (no upload)')
            return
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
            chooser = None
            if up:
                try:
                    async with page.expect_file_chooser(timeout=10000) as fc:
                        await up.click(timeout=8000)
                    chooser = await fc.value
                except Exception as e:
                    self.log(f'tab {i + 1}: the upload button opened no file dialog ({str(e)[:60]}) -> file field')
            if chooser:
                await chooser.set_files(path)
            elif await self._set_file_input(page, path):
                self.log(f'tab {i + 1}: reference {stem} given to the file field')
            else:  # teach mode: the user's click opens the chooser (bounded by flow_ref_timeout around the whole step)
                async with page.expect_file_chooser(timeout=int(float(self.cfg.get('flow_ref_timeout') or 150) * 1000)) as fc:
                    await self._ensure(page, 'ref_upload', 1)
                await (await fc.value).set_files(path)
            t0 = time.time(); tries = 0
            while time.time() - t0 < float(self.cfg.get('flow_upload_wait') or 75) and not self._stop:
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
                                              poll=lambda: self._no_consent(page), max_s=120)
                    self._set('running', 'ادامه…')
                if ups and ups[-1] >= 400:
                    raise RuntimeError(f'upload rejected (HTTP {ups[-1]})')
                # done when the new upload shows up (with its thumbnail) in the picker list, or the old dialog closed by itself
                if await page.evaluate(ROW_JS, [stem, prefix]) == 'ready':
                    break
                if time.time() - t0 > 4 and int(time.time() - t0) % 3 == 0 and await self._hash_find(page, path, rounds=1):
                    if await self._hash_pick(page, i, path, chips0):  # 1.4.4: Flow renamed the upload: found by its picture
                        self.log(f'tab {i + 1}: reference {stem} uploaded (found by its picture)'); return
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

    def _local_hashes(self, path):
        if not hasattr(self, '_lh'):
            self._lh = {}
        k = (path, os.path.getmtime(path) if os.path.isfile(path) else 0)
        if k not in self._lh:
            from PIL import Image
            with Image.open(path) as im:
                self._lh[k] = _dhashes(im)
        return self._lh[k]

    async def _thumb_hashes(self, page, src):
        if not hasattr(self, '_th'):
            self._th = {}
        if src in self._th:
            return self._th[src]
        hs = None
        try:
            import base64, io
            from PIL import Image
            if src.startswith(('blob:', 'data:')) or not self._ok_host(src):
                if not src.startswith(('blob:', 'data:')):
                    return None
                b64, _ = await page.evaluate(FETCH_JS, src); data = base64.b64decode(b64)
            else:
                r = await page.request.get(src, timeout=20000)
                if not r.ok:
                    b64, _ = await page.evaluate(FETCH_JS, src); data = base64.b64decode(b64)
                else:
                    data = await r.body()
            with Image.open(io.BytesIO(data)) as im:
                hs = _dhashes(im)
        except Exception as e:
            self.log(f'thumb: {str(e)[:80]}')
        self._th[src] = hs
        return hs

    async def _hash_find(self, page, path, rounds=6):
        """1.4.4: the picker row whose thumbnail IS this picture (perceptual hash) -> its src, or None"""
        try:
            want = self._local_hashes(path)
        except Exception:
            return None
        lim = int(self.cfg.get('flow_ref_hash_max') or 11)
        scored, seen = [], set()
        for rnd in range(rounds):
            rows = await page.evaluate(PICK_ROWS_JS)
            for r in rows:
                if r['src'] in seen:
                    continue
                seen.add(r['src'])
                hs = await self._thumb_hashes(page, r['src'])
                if hs:
                    scored.append((min(_ham(a, b) for a in want for b in hs), r['src'], r.get('text', '')))
            scored.sort()
            if scored and scored[0][0] <= lim and (len(scored) == 1 or scored[1][0] - scored[0][0] >= 3 or scored[0][0] <= 5):
                return scored[0][1]
            if len(seen) > 80 or not await page.evaluate(PICK_SCROLL_JS):
                break
            await asyncio.sleep(0.9)
        if scored:
            self.log(f"picker: no row matches {os.path.basename(path)} by picture (best distance {scored[0][0]}: {scored[0][2][:40]}, {len(seen)} rows looked at)")
        return None

    async def _hash_pick(self, page, i, path, chips0):
        src = await self._hash_find(page, path)
        if not src:
            return False
        for _ in range(3):
            rows = await page.evaluate(PICK_ROWS_JS)
            hit = next((r for r in rows if r['src'] == src), None)
            if not hit:
                if not await page.evaluate(PICK_SCROLL_JS):
                    break
                await asyncio.sleep(0.8); continue
            try:
                await page.locator(f"[data-mv-prow='{hit['k']}']").first.click(timeout=4000)
            except Exception:
                await page.evaluate("(k) => { const e = document.querySelector(`[data-mv-prow='${k}']`); if (e) e.click() }", hit['k'])
            await self._sleep(0.9, 1.3)
            try:
                await self._add_marked(page, chips0, os.path.basename(path))
                return True
            except RuntimeError as e:
                self.log(f'tab {i + 1}: {e}')
                return False
        return False

    async def _add_marked(self, page, chips0, what):
        """the row is selected: wait for «Add to prompt», click it, check that a reference chip appeared next to the prompt"""
        ok = 'none'
        for _ in range(40):
            await page.evaluate(PICKER_JS)
            ok = await page.evaluate(ADDP_JS)
            if ok == 'ok':
                break
            await asyncio.sleep(0.5)
        if ok == 'ok':
            try:
                await page.locator('[data-mv-addp]').first.click(timeout=6000)
            except Exception:
                await page.evaluate("() => { const b = document.querySelector('[data-mv-addp]'); if (b) b.click() }")
        else:
            await self._commit_dialog(page)
        for _ in range(16):
            await asyncio.sleep(0.5)
            if await page.evaluate(CHIPS_JS, self.selectors('prompt')) > chips0 and not await page.evaluate(PICKER_OPEN_JS):
                break
        await self._close_picker(page)
        if await page.evaluate(CHIPS_JS, self.selectors('prompt')) <= chips0:
            raise RuntimeError(f'{what}: no reference chip appeared after «Add to prompt»')

    # ------------------------------------------------------------------ 1.4.4: 🩻 x-ray of the real Flow page
    def xray_dir(self):
        d = os.path.join(self.data_dir, 'flow_xray'); os.makedirs(d, exist_ok=True)
        return d

    async def _xray(self, page, tag, once=False, note='', wait_shot=False):
        """saves what the page really contains (+ a screenshot) when something did not work; small, no passwords, no cookies"""
        if not self.cfg.get('flow_xray', True):
            return None
        if not hasattr(self, '_xr'):
            self._xr = {'n': 0, 'once': set()}
        if (once and tag in self._xr['once']) or self._xr['n'] >= int(self.cfg.get('flow_xray_max') or 40):
            return None
        self._xr['once'].add(tag); self._xr['n'] += 1
        try:
            d = self.xray_dir(); stamp = time.strftime('%Y%m%d_%H%M%S') + f'_{self._xr["n"]:02d}_' + re.sub(r'[^\w-]+', '_', tag)[:40]
            data = await page.evaluate(XRAY_JS)
            data.update(tag=tag, note=note[:300], t=time.strftime('%Y-%m-%d %H:%M:%S'))
            with open(os.path.join(d, stamp + '.json'), 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            async def shot():  # a background tab may take seconds to paint: never on the robot's critical path
                try:
                    await page.screenshot(path=os.path.join(d, stamp + '.jpg'), type='jpeg', quality=60, timeout=6000)
                except Exception:
                    pass
            t = asyncio.ensure_future(shot())
            if wait_shot:
                await t
            files = sorted(os.listdir(d))
            for old in files[:-160]:  # keep the folder small
                try:
                    os.remove(os.path.join(d, old))
                except Exception:
                    pass
            return stamp
        except Exception as e:
            self.log(f'xray: {str(e)[:80]}')
            return None

    def _net_note(self, resp, body):
        """1.4.4: the SHAPE of Flow's answers (address, size, key names) - never values, never cookies"""
        import urllib.parse as up
        try:
            u = up.urlparse(resp.url)
            def keys(o, d=0):
                if d > 3:
                    return '…'
                if isinstance(o, dict):
                    return {k: keys(v, d + 1) for k, v in list(o.items())[:25]}
                if isinstance(o, list):
                    return [keys(o[0], d + 1), len(o)] if o else []
                return type(o).__name__
            try:
                sk = keys(json.loads(re.sub(r"^\)\]\}'\s*", '', body.strip())))
            except Exception:
                sk = None
            job = getattr(self, '_net_job', None) or {}
            heads = [re.sub(r'\s+', ' ', x.get('sent_txt', ''))[:40].lower() for x in job.get('items', []) if x.get('sent_txt')]
            low = body.lower()
            rec = {'t': time.strftime('%H:%M:%S'), 'm': resp.request.method, 'host': u.hostname, 'path': u.path[:140], 'st': resp.status,
                   'ct': (resp.headers or {}).get('content-type', '')[:40], 'len': len(body), 'fife': len(FIFE_RX.findall(body)),
                   'prompt': sum(1 for h in heads if h and h in low), 'keys': sk}
            try:
                post = (resp.request.post_data or '')[:200000].lower()
            except Exception:
                post = ''
            rec['sent'] = sum(1 for h in heads if h and h in re.sub(r'\s+', ' ', post))  # our prompt went out in this request
            self._net.append(rec); del self._net[:-500]
        except Exception:
            pass

    def xray_zip(self):
        """📦 everything the x-ray saved + the robot log + the network shapes, in one zip for the developer"""
        import zipfile
        d = self.xray_dir()
        try:
            with open(os.path.join(d, 'net.json'), 'w', encoding='utf-8') as f:
                json.dump(getattr(self, '_net', []), f, ensure_ascii=False, indent=0)
            with open(os.path.join(d, 'robot_log.txt'), 'w', encoding='utf-8') as f:
                f.write('\n'.join(self.st.get('log') or []))
        except Exception:
            pass
        out = os.path.join(self.data_dir, 'flow_xray_' + time.strftime('%Y%m%d_%H%M') + '.zip')
        n = 0
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            for fn in sorted(os.listdir(d)):
                z.write(os.path.join(d, fn), fn); n += 1
        return {'path': out, 'files': n, 'size': os.path.getsize(out)}

    def xray_now(self):
        """🩻 a quick tour of the open Flow project in the robot's Chrome: page, the + picker, one opened picture and its download menu.
        Read-only: it only opens and closes things (never sends, never deletes)."""
        if self.st.get('status') in ('running', 'teach', 'paused', 'need_login'):
            raise RuntimeError('BUSY')
        if not self.cdp_alive():
            raise RuntimeError('NO_CHROME')
        return asyncio.run(self._xray_tour())

    async def _xray_tour(self):
        from playwright.async_api import async_playwright
        shots = []
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(f'http://127.0.0.1:{self.port}')
            try:
                ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
                import urllib.parse as up
                host = up.urlparse(self.url).netloc or 'labs.google'
                pages = [p for p in ctx.pages if host in (p.url or '')]
                page = next((p for p in pages if '/project/' in p.url), None) or (pages[0] if pages else None)
                own = False
                if page is None:
                    page = await ctx.new_page(); own = True
                    await self._goto(page); await asyncio.sleep(4)
                await page.bring_to_front(); await asyncio.sleep(1)
                self._xr = {'n': 0, 'once': set()}
                shots.append(await self._xray(page, wait_shot=True, tag='tour_page'))
                try:  # the + picker
                    add = await self._find(page, 'ref_add', 4) or await self._heur(page, 'ref_add')
                    if add:
                        await add.click(timeout=5000); await asyncio.sleep(2)
                        await page.evaluate(PICKER_JS)
                        shots.append(await self._xray(page, wait_shot=True, tag='tour_picker'))
                        await self._close_picker(page); await asyncio.sleep(0.6)
                except Exception as e:
                    self.log(f'xray tour picker: {str(e)[:80]}')
                try:  # one picture: hover, open, its download menu
                    src = next(iter(await page.evaluate(IMGS_JS)), None)
                    if src and await page.evaluate(FIND_TILE_JS, ['', '', src]):
                        img = page.locator('[data-mv-timg]').first
                        await img.hover(timeout=4000); await asyncio.sleep(0.8)
                        shots.append(await self._xray(page, wait_shot=True, tag='tour_hover'))
                        await img.click(timeout=4000); await asyncio.sleep(2)
                        shots.append(await self._xray(page, wait_shot=True, tag='tour_view'))
                        if await page.evaluate(VIEW_DL_JS):
                            await page.locator('[data-mv-dl]').first.click(timeout=4000); await asyncio.sleep(1.2)
                            shots.append(await self._xray(page, wait_shot=True, tag='tour_download_menu'))
                            await page.keyboard.press('Escape'); await asyncio.sleep(0.5)
                        await self._close_view(page)
                except Exception as e:
                    self.log(f'xray tour picture: {str(e)[:80]}')
                for _ in range(2):
                    try:
                        await page.keyboard.press('Escape'); await asyncio.sleep(0.3)
                    except Exception:
                        pass
                if own:
                    await page.close()
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
        return {'shots': [x for x in shots if x], **self.xray_zip()}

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
        await self._add_marked(page, chips0, stem)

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
        if it.get('kind') == 'ref' and (job.get('pick_pause') or (job.get('pick_auto') and job.get('engine') == 'gemini')):
            return 2
        if it.get('kind') in EXTRA_KINDS:
            return 1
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
        if it.get('kind') == 'loop':
            return await self._loop_one(page, i, job, it, w)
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
                it['hold_until'] = time.time() + float(self.cfg.get('flow_hold') or 75)  # 1.4.2: give a late image time to show up before re-sending
                w['recover'] = True; w['backoff'] = backoff
                self.log(f"tab {i + 1}: shot {it['label']}: {msg} → retry later")
            else:
                it.update(status='error', err=msg)
        try:
            it.pop('hold_until', None)
            if it.get('sent_txt') and it['tries'] > 1 and not it.get('redo_keep'):  # 1.4.2: sent before -> is its image in the project after all?
                got = await self._already(page, job, it)
                have = list(it.get('files') or []) + [f for f in it.pop('late_files', []) or [] if f not in (it.get('files') or [])]
                if got:
                    have += await self._save_imgs(page, job, it, got, have)
                if have:
                    it.update(status='done', files=list(dict.fromkeys(have)), err='', found_again=True)
                    self.log(f"tab {i + 1}: shot {it['label']}: its image was already in the project -> taken, NOT sent again")
                    return
            verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
            if verdict == 'video':
                await self._image_mode(page, job)
                verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
                if verdict == 'video' and self.cfg.get('flow_teach', True):  # last resort: ask once, the robot learns it
                    await self._image_mode(page, job, teach=True)
                    verdict = await page.evaluate(GUARD_JS, self.selectors('prompt'))
                if verdict == 'video':
                    await self._xray(page, 'image_mode', once=True)
                    return fail('حالت عکس تأیید نشد (کنار جعبه Veo/Omni دیده می‌شود). چیزی ارسال نشد.')
            want = self._want(job, it)
            await self._set_count(page, min(2, want), w)
            it['ref_used'] = []; it['ref_err'] = ''
            if self.cfg.get('flow_refs', True) or it.get('required_refs'):
                it['ref_used'] = await self._attach_refs(page, i, job, it, w)
            missing = set(it.get('required_refs') or []) - set(it['ref_used'])
            if missing:
                return fail('SHOT_REFERENCE_UPLOAD_FAILED: ' + ', '.join(sorted(missing)))
            txt = re.sub(r'\s+', ' ', LG.scrub(it['prompt'])).strip()
            if self.cfg.get('flow_face_lock', True) and (it['label'] == '00' or '00' in (it.get('refs') or []) or (it.get('sep') and it.get('kind') == 'green')) and it.get('name') != 'green_edit':
                txt = LG.plain_face(txt, add=True)      # 1.5.4: a plain face - the eyes / brows / mouth are animated layers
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
                asyncio.ensure_future(self._xray_later(page, 'after_submit', 6))
                if '/project/' in page.url:
                    it['proj'] = page.url.split('#')[0]  # 1.4.2: where this shot was made (resume / retry / export go back there)
                new = await self._collect(page, job, it, w, before, want - (len(files) - base))
                w['armed'] = False
                if w['blocked']:
                    it.update(status='error', err='درخواست ویدیو مسدود شد (هیچ کردیتی خرج نشد)'); return
                if it.get('late_files'):  # an earlier try of THIS shot arrived late while we waited: that counts
                    files += [f for f in it.pop('late_files') if f not in files]
                if not new and not files[base:]:  # 1.4.2: before calling it failed: wait for Flow to finish, look at the project once more
                    new = await self._look_again(page, job, it, w)
                    if it.get('late_files'):
                        files += [f for f in it.pop('late_files') if f not in files]
                if not new:
                    if files[base:]:
                        break
                    e = it.get('err') or 'عکسی برنگشت (زمان تمام شد)'
                    await self._xray(page, f"no_image_{it['label']}", note=e)
                    return fail(e, 45 if re.search(r'too many|limit|quota|wait|moment|busy', e, re.I) else 20)
                saved = await self._save_imgs(page, job, it, new, files)
                if not saved and not files[base:]:
                    await self._xray(page, f"no_download_{it['label']}", note=' | '.join(new)[:300])  # 1.4.2: the picture is in Flow but did not download: never ask Flow for a NEW one because of that
                    return fail('عکس در Flow ساخته شد ولی دانلود نشد؛ تلاش بعدی اول همان را از پروژه برمی‌دارد')
                files += saved
                if not saved:
                    break
                if len(files) - base >= want:
                    break
                self.log(f"tab {i + 1}: shot {it['label']}: got {len(files) - base}/{want}, asking again")
                await self._sleep(2, 4)
            if not files[base:]:
                return fail('عکسی ذخیره نشد')
            it.pop('redo_keep', None)
            it.update(status='done', files=files, err='')
            self.log(f"tab {i + 1}: shot {it['label']} → {len(files) - base} image(s)")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            w['armed'] = False
            fail(str(e)[:200])

    async def _xray_later(self, page, tag, delay):
        await asyncio.sleep(delay)
        await self._xray(page, tag, once=True)

    async def _already(self, page, job, it):
        """1.4.2: tiles of this project that carry THIS shot's prompt and are not saved yet (an earlier try finished after all)"""
        out = []
        try:
            for src, txt in await page.evaluate(TILES_JS):
                b = src.split('=')[0]
                if txt and b not in (it.get('bases') or []) and b not in getattr(self, '_resc', set()) and self._match(job, txt, strict=True) is it:
                    out.append(src)
        except Exception:
            pass
        return list(dict.fromkeys(out))[:max(1, self._want(job, it)) * 2]

    async def _look_again(self, page, job, it, w):
        """1.4.2: wait until Flow shows no progress any more, then check the network answers and the project's tiles again"""
        await self._settle(page, job, w.get('i', 0), float(self.cfg.get('flow_settle_max') or 300))
        await asyncio.sleep(2.5)
        got = list(w.get('urls') or []) or await self._already(page, job, it)
        if got:
            self.log(f"shot {it['label']}: found its image on a second look (nothing re-sent)")
        return got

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
        hard = max(limit, float(self.cfg.get('flow_timeout_max') or 900)); last_prog = 0.0; prog_t = 0.0; said = False  # 1.4.2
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
        while not self._stop:
            el = time.time() - t0
            if el >= limit:  # 1.4.2: the normal limit is over, but a tile still shows "60 %" -> Flow is working: wait, never re-send
                if not (time.time() - last_prog < 25 and el < hard):
                    break
                if not said:
                    said = True; self.log(f"shot {it['label']}: still generating after {int(el)} s -> waiting longer (no refresh, no re-send)")
            await asyncio.sleep(1.5)
            if w['blocked']:
                return []
            if time.time() - prog_t > 3:
                prog_t = time.time(); pr = await self._progress(page)
                if pr:
                    last_prog = time.time(); it['progress'] = max(pr)
                else:
                    it.pop('progress', None)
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
            if self._crowded(job, it):  # 1.4.2: one project, several tabs: an unlabelled new image may belong to the other tab
                dom_new = []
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
            if al and al != alert0 and ERR_RX.search(al) and time.time() - last_prog < 4:
                alert0 = al  # 1.4.2: an error text while a tile is still in progress -> not ours / not final: keep waiting
            elif al and al != alert0 and ERR_RX.search(al) and not (self.cfg.get('flow_click_retry', True) and tries_clicked < 2 and await safe(TRY_FIND_JS, False)):
                it['err'] = 'Flow: ' + al[:160]
                await asyncio.sleep(6)  # a last look: Flow often shows the error and the image anyway
                if w['urls'] or mine:
                    it.pop('progress', None)
                    return (list(w['urls']) or mine)[:max(want, 1) * 2]
                it.pop('progress', None)
                return []
        it.pop('progress', None)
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
                name = (f"{it['name']}_{str(it['label'])[1:].zfill(2)}{letters[len(files)]}.{ext}" if it.get('kind') == 'green'
                        else f"shot_{str(it['label']).zfill(2)}{letters[len(files)]}.{ext}")
                with open(os.path.join(job['out'], name), 'wb') as f:
                    f.write(data)
                files.append(name)
                if not u.startswith(('blob:', 'data:')):
                    it.setdefault('bases', []).append(u.split('=')[0])
                    it.setdefault('fbase', {})[name] = u.split('=')[0]  # 1.4.2: which Flow tile this file is (the 2K export finds it again)  # v11.2: this Flow image is already ours (a QC redo never 'rescues' it back)
                if len(files) >= want:
                    break
            except Exception as e:
                self.log(f'download: {e}')
        return files

    # ------------------------------------------------------------------ 1.4.2: 📥 the user drops the image the robot missed
    def manual(self, jid, label, data, fname=''):
        """a picture (or a loop video) Flow made but the robot did not catch: saved under the item's normal name -> done"""
        job = next((x for x in self.jobs if x['id'] == jid), None)
        it = next((i for i in (job or {}).get('items', []) if str(i['label']) == str(label)), None)
        if not job or not it:
            raise RuntimeError('NO_ITEM')
        if not data or len(data) < 2000:
            raise RuntimeError('BAD_FILE')
        h = data[:16]
        ext = ('png' if h.startswith(b'\x89PNG') else 'jpg' if h[:3] == b'\xff\xd8\xff' else 'webp' if h[:4] == b'RIFF' and data[8:12] == b'WEBP'
               else 'mp4' if data[4:8] == b'ftyp' else 'webm' if h[:4] == b'\x1aE\xdf\xa3' else '')
        if not ext:
            raise RuntimeError('BAD_FILE')
        if (ext in ('mp4', 'webm')) != (it.get('kind') == 'loop'):
            raise RuntimeError('WRONG_TYPE')
        have = list(it.get('files') or []) + list(it.get('late_files') or [])
        used = {f.rsplit('.', 1)[0][-1] for f in have}
        free = [c for c in 'abcdefghijklmnop' if c not in used]
        if not free:
            raise RuntimeError('FULL')
        lab = str(it['label'])
        name = (f"{it['name']}_{lab[1:].zfill(2)}{free[0]}.{ext}" if it.get('kind') == 'green'
                else f"loop_{lab[1:]}{free[0]}.{ext}" if it.get('kind') == 'loop' else f"shot_{lab.zfill(2)}{free[0]}.{ext}")
        os.makedirs(job['out'], exist_ok=True)
        with open(os.path.join(job['out'], name), 'wb') as f:
            f.write(data)
        busy = bool(self._thread and self._thread.is_alive()) and st_busy(it)
        if busy and it.get('kind') != 'loop':
            it.setdefault('late_files', []).append(name)  # the waiting worker takes it as its result (no re-send)
        else:
            it.update(status='done', files=list(dict.fromkeys((it.get('files') or []) + [name])), err='')
            it.pop('redo_keep', None); it.pop('hold_until', None)
        it['manual'] = it.get('manual', 0) + 1
        self._save_jobs()
        self.log(f"📥 {lab}: added by hand -> {name}")
        return name

    # ------------------------------------------------------------------ 1.4.2: 📦 export: green images (2K when free) + transparent PNGs + loops
    def export_root(self, root=None):
        return str(root or self.cfg.get('flow_export_root') or EXPORT_ROOT).strip()

    def export_dirs(self, root=None):
        root = self.export_root(root)
        try:
            ds = [d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not d.startswith(('.', '$'))]
            ds.sort(key=lambda d: os.path.getmtime(os.path.join(root, d)), reverse=True)
            return {'root': root, 'exists': True, 'dirs': ds[:300]}
        except Exception as e:
            return {'root': root, 'exists': os.path.isdir(root), 'dirs': [], 'error': str(e)[:160]}

    @staticmethod
    def safe_folder(name):
        n = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', str(name or '')).strip().strip('.').strip()
        n = re.sub(r'\s+', ' ', n)[:90].strip()
        return '' if n in ('', '.', '..') else n

    def export_targets(self, job):
        g, lp = [], []
        for it in job['items']:
            if it['status'] != 'done':
                continue
            for f in it.get('files') or []:
                if not os.path.isfile(os.path.join(job['out'], f)):
                    continue
                if it.get('kind') == 'green':
                    g.append((it, f))
                elif it.get('kind') == 'loop':
                    lp.append((it, f))
        return g, lp

    def export(self, jid, folder, root=None, upscale=None, wait=False):
        job = next((x for x in self.jobs if x['id'] == jid), None)
        if not job:
            raise RuntimeError('NO_JOB')
        if (self._thread and self._thread.is_alive()) or (self.ex.get(jid) or {}).get('running'):
            raise RuntimeError('BUSY')
        name = self.safe_folder(folder)
        if not name:
            raise RuntimeError('BAD_NAME')
        root = self.export_root(root)
        g, lp = self.export_targets(job)
        if not g and not lp:
            raise RuntimeError('NOTHING')
        if os.path.isdir(root):
            self.cfg['flow_export_root'] = root  # a root that works is remembered (a typo / missing drive is not)
        up = bool(self.cfg.get('flow_export_upscale', True)) if upscale is None else bool(upscale)
        self.cfg['flow_export_upscale'] = up
        dest = os.path.join(root, name)
        self.ex[jid] = {'running': True, 'msg': 'شروع…', 'dest': dest, 'done': 0, 'n': len(g) + len(lp), 'error': '', 'up_err': ''}
        t = threading.Thread(target=self._export_main, args=(job, dest, up), daemon=True)
        t.start()
        if wait:
            t.join()
        return self.ex[jid]

    def _export_main(self, job, dest, up):
        ex = self.ex[job['id']]

        def say(m):
            ex['msg'] = m; self.log('export: ' + m)
        try:
            try:
                os.makedirs(dest, exist_ok=True)
            except Exception as e:
                ex.update(running=False, error=f'پوشه ساخته نشد: {dest} ({str(e)[:90]}). درایو / مسیر ریشه را در کارت خروجی درست کن.')
                return
            g, lp = self.export_targets(job)
            big = {}
            if up and g and self.cfg.get('up_on', True):            # 1.4.7: the local upscaler (already 2K in place)
                self._up_scan([job])
                ul = '4K' if int(self.cfg.get('up_long') or 3840) >= 3840 else '2K'
                say(f'⬆️ بزرگ‌نمایی {ul} روی همین سیستم…')
                self.upq().wait(3600, tick=lambda n: say(f'⬆️ بزرگ‌نمایی {ul} روی همین سیستم… ({n} مانده)'))
                big = {f: os.path.join(job['out'], f) for it, f in g if f in (it.get('up_done') or [])}
            rest = [(it, f) for it, f in g if f not in big and it.get('engine') not in ('gemini', 'gapgpt')]
            if up and rest:
                say('⬆️ گرفتن نسخه‌ی 2K رایگان از Flow (هر عکس جدا؛ کمی طول می‌کشد)…')
                try:
                    big.update(self._upscale_sync(job, rest, ex))
                except Exception as e:
                    ex['up_err'] = ex.get('up_err') or ('2K گرفته نشد؛ نسخه‌ی اصلی برداشته شد (' + str(e)[:100] + ')')
                    self.log(f'export: 2K skipped: {e}')
            made = {'green': 0, 'alpha': 0, 'loops': 0, 'up': 0, 'weak': []}
            gdir, adir, ldir = (os.path.join(dest, x) for x in ('green', 'transparent', 'loops'))
            for it, f in g:
                src = big.get(f) or os.path.join(job['out'], f)
                stem = os.path.splitext(f)[0] + ('_2k' if f in big else '')
                os.makedirs(gdir, exist_ok=True)
                shutil.copyfile(src, os.path.join(gdir, stem + os.path.splitext(src)[1].lower()))
                made['green'] += 1; made['up'] += int(f in big)
                say(f"✂️ حذف پرده‌ی {it.get('screen') or 'green'}: {stem}")
                try:
                    if not key_png(src, os.path.join(adir, stem + '.png'), it.get('screen')):
                        made['weak'].append(stem)
                    made['alpha'] += 1
                except Exception as e:
                    self.log(f'export: key {f}: {e}')
                ex['done'] += 1
            for it, f in lp:
                os.makedirs(ldir, exist_ok=True)
                shutil.copyfile(os.path.join(job['out'], f), os.path.join(ldir, f))
                made['loops'] += 1; ex['done'] += 1
            try:
                made.update(self._export_sep(job, dest, big, say))
            except Exception as e:
                self.log(f'export: separate layers: {e}')
            man = {'job': job['id'], 'title': job.get('title'), 't': time.strftime('%Y-%m-%d %H:%M'), 'made': made, 'up_err': ex.get('up_err', ''),
                   'files': {'green': sorted(os.listdir(gdir)) if os.path.isdir(gdir) else [], 'transparent': sorted(os.listdir(adir)) if os.path.isdir(adir) else [],
                             'loops': sorted(os.listdir(ldir)) if os.path.isdir(ldir) else []}}
            with open(os.path.join(dest, '_trilomo_export.json'), 'w', encoding='utf-8') as fh:
                json.dump(man, fh, ensure_ascii=False, indent=1)
            self.cfg['flow_export_root'] = os.path.dirname(dest)
            job['export'] = {'dest': dest, 't': time.time(), **{k: v for k, v in made.items() if k != 'weak'}}
            self._save_jobs()
            msg = (f"📦 تمام شد → {dest}: {made['green']} عکس سبز" + (f" ({made['up']} تا بزرگ‌نمایی‌شده)" if made['up'] else '') + f"، {made['alpha']} PNG بدون پس‌زمینه"
                   + (f"، {made['loops']} لوپ ویدیو" if made['loops'] else '') + '.'
                   + (f" ⚠️ پرده‌ی {len(made['weak'])} عکس یکدست نبود؛ لبه‌هایشان را یک نگاه بینداز." if made['weak'] else ''))
            ex.update(running=False, made=made, msg=msg)
            self.log('export: ' + msg)
        except Exception as e:
            ex.update(running=False, error=f'خطا در خروجی: {str(e)[:160]}')

    def _export_sep(self, job, dest, big, say):
        """1.5: shots made SEPARATELY -> backgrounds/<shot>.png (the empty place), characters/<shot>.png (transparent),
        preview/<shot>.png (the character placed on its background, as the edit will show it)"""
        sep = {str(it['label'])[1:]: it for it in job['items'] if it.get('kind') == 'green' and it.get('sep') and it['status'] == 'done' and it.get('files')}
        if not sep:
            return {}
        shots = {str(it['label']): it for it in job['items'] if it.get('kind', 'shot') == 'shot' and it['status'] == 'done' and it.get('files')}
        bdir, cdir, pdir = (os.path.join(dest, x) for x in ('backgrounds', 'characters', 'preview'))
        n = {'backgrounds': 0, 'characters': 0, 'preview': 0}
        for lab, git in sorted(sep.items()):
            f = (git.get('pick') if git.get('pick') in git['files'] else None) or git['files'][0]
            src = big.get(f) or os.path.join(job['out'], f)
            os.makedirs(cdir, exist_ok=True)
            cpath = os.path.join(cdir, f'shot_{lab}.png')
            say(f'🧍 شخصیت جدا: شات {lab}')
            key_png(src, cpath, git.get('screen'))
            n['characters'] += 1
            sit = shots.get(lab)
            if not sit:
                continue
            bf = (sit.get('pick') if sit.get('pick') in sit['files'] else None) or sit['files'][0]
            bsrc = big.get(bf) or os.path.join(job['out'], bf)
            os.makedirs(bdir, exist_ok=True)
            m = shots.get(str(sit.get('shared_from') or '')) if sit.get('shared_from') and isinstance(sit.get('crop'), dict) else None
            if m:                                        # 1.5.10: cut again from the BIG (upscaled) master the user picked -> full 4K detail
                mf = (m.get('pick') if m.get('pick') in m['files'] else None) or m['files'][0]
                try:
                    import plates
                    bsrc = os.path.join(bdir, f'shot_{lab}.png')
                    plates.cut(big.get(mf) or os.path.join(job['out'], mf), bsrc, sit['crop'])
                    say(f'🖼️ پس‌زمینه‌ی شات {lab} از پس‌زمینه‌ی مشترک شات {sit["shared_from"]} بریده شد')
                except Exception as e:
                    self.log(f'export: shared plate {lab}: {e}'); bsrc = big.get(bf) or os.path.join(job['out'], bf)
            bpath = os.path.join(bdir, f'shot_{lab}' + os.path.splitext(bsrc)[1].lower())
            if os.path.abspath(bsrc) != os.path.abspath(bpath):
                shutil.copyfile(bsrc, bpath)
            n['backgrounds'] += 1
            try:
                os.makedirs(pdir, exist_ok=True)
                compose_preview(bsrc, cpath, os.path.join(pdir, f'shot_{lab}.png'), sit.get('dir'))
                n['preview'] += 1
            except Exception as e:
                self.log(f'export: preview {lab}: {e}')
        return n

    def _upscale_sync(self, job, g, ex):
        out, todo = {}, []
        for it, f in g:  # already fetched earlier -> no Flow trip
            p = os.path.join(job['out'], (it.get('up2k') or {}).get(f, '') or '-')
            if os.path.isfile(p):
                out[f] = p
            else:
                todo.append((it, f))
        if not todo:
            return out
        if not self.cdp_alive():
            r = self.open_chrome()
            if not r.get('ok'):
                raise RuntimeError('Chrome ربات باز نشد')
        self.ensure_playwright()
        loop = asyncio.new_event_loop()
        try:
            out.update(loop.run_until_complete(self._upscale_all(job, todo, ex)))
        finally:
            loop.close()
        return out

    async def _upscale_all(self, job, g, ex):
        from playwright.async_api import async_playwright
        out, dl = {}, {}
        tmp = os.path.join(job['out'], '_2k_dl'); os.makedirs(tmp, exist_ok=True)
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(f'http://127.0.0.1:{self.port}')
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            cdp = await browser.new_browser_cdp_session()

            def will(e):
                dl[e.get('guid')] = {'name': e.get('suggestedFilename') or '', 'state': 'started'}

            def prog(e):
                d = dl.setdefault(e.get('guid'), {'name': ''}); d['state'] = e.get('state') or d.get('state')
            cdp.on('Browser.downloadWillBegin', will); cdp.on('Browser.downloadProgress', prog)
            await cdp.send('Browser.setDownloadBehavior', {'behavior': 'allowAndName', 'downloadPath': tmp, 'eventsEnabled': True})
            page = await ctx.new_page()
            try:
                groups = {}
                for it, f in g:
                    groups.setdefault(it.get('proj') or job.get('proj') or (job.get('projects') or [''])[0], []).append((it, f))
                for url, lst in groups.items():
                    if not url:
                        self.log('2K: no Flow project known for these images -> originals'); continue
                    try:
                        await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                    except Exception as e:
                        self.log(f'2K: project: {str(e)[:80]}'); continue
                    await self._sleep(2, 3); await self._dismiss(page); await self._wait_ready(page, 1); await asyncio.sleep(2)
                    for it, f in lst:
                        ex['msg'] = f'⬆️ 2K رایگان از Flow: {f} ({len(out) + 1}/{len(g)})'
                        try:
                            p = await self._upscale_one(page, job, it, f, tmp, dl)
                        except Exception as e:
                            p = None; self.log(f'2K {f}: {str(e)[:120]}')
                        for _ in range(2):
                            try:
                                await page.keyboard.press('Escape'); await asyncio.sleep(0.3)
                            except Exception:
                                pass
                        if p == 'COST':
                            ex['up_err'] = 'Flow برای 2K کردیت می‌خواست؛ هیچ کردیتی خرج نشد و نسخه‌ی اصلی برداشته شد'; return out
                        if p == 'LIMIT':
                            ex['up_err'] = 'سقف روزانه‌ی 2K در Flow پر شده؛ بقیه با کیفیت اصلی'; return out
                        if p:
                            out[f] = p
                        await self._sleep(1.5, 3)
            finally:
                try:
                    await cdp.send('Browser.setDownloadBehavior', {'behavior': 'default'})  # your own downloads behave normally again
                except Exception:
                    pass
                for x in (page, browser):
                    try:
                        await x.close()
                    except Exception:
                        pass
        if len(out) < len(g) and not ex.get('up_err'):
            ex['up_err'] = f'{len(g) - len(out)} عکس 2K نشد (منوی دانلود Flow پیدا نشد یا جواب نداد)؛ نسخه‌ی اصلی‌شان برداشته شد'
        return out

    async def _upscale_one(self, page, job, it, f, tmp, dl):
        """open our tile's menu -> Download -> 2K (never 4K, never anything that mentions credits). -> path | None | 'COST' | 'LIMIT'"""
        fb = (it.get('fbase') or {}).get(f)
        if not fb:
            fs, bs = it.get('files') or [], it.get('bases') or []
            k = fs.index(f) if f in fs else 0
            fb = bs[k] if (len(bs) == len(fs) and k < len(bs)) else (bs[0] if len(bs) == 1 else '')
        key = fb.rstrip('/').split('/')[-1] if fb else ''
        found = False
        try:
            vp = page.viewport_size or {'width': 1200, 'height': 800}
            await page.mouse.move(vp['width'] / 2, vp['height'] / 2)
        except Exception:
            pass
        for k in range(14):  # the grid may only render what is on screen: scroll until our tile appears
            if await page.evaluate(FIND_TILE_JS, [fb or '', key, '']):
                found = True; break
            src = None
            for s_, txt in await page.evaluate(TILES_JS):
                if txt and self._match(job, txt, strict=True) is it:
                    src = s_; break
            if src and await page.evaluate(FIND_TILE_JS, ['', '', src]):
                found = True; break
            await page.mouse.wheel(0, 900); await asyncio.sleep(1.1)
        if not found:
            self.log(f'2K {f}: tile not found in the project'); await self._xray(page, '2k_no_tile', once=True); return None
        img = page.locator('[data-mv-timg]').first
        await img.hover(timeout=5000); await asyncio.sleep(0.8)
        r, opened = {}, False
        try:
            kind = await page.evaluate(TILE_MENU_JS)
            if kind:
                r = await self._open_2k(page, page.locator('[data-mv-dl]').first)
            if not r.get('found'):  # real Flow: the 1K / 2K / 4K menu lives in the opened image view
                for _ in range(2):
                    await page.keyboard.press('Escape'); await asyncio.sleep(0.3)
                await page.locator('[data-mv-timg]').first.click(timeout=5000); opened = True
                for _ in range(10):
                    await asyncio.sleep(0.6)
                    if await page.evaluate(VIEW_DL_JS):
                        break
                else:
                    self.log(f'2K {f}: no download button in the image view'); return None
                r = await self._open_2k(page, page.locator('[data-mv-dl]').first)
            return await self._pick_2k(page, job, it, f, tmp, dl, r)
        finally:
            if opened:
                await self._close_view(page)

    async def _open_2k(self, page, btn):
        await btn.click(timeout=5000); await asyncio.sleep(0.9)
        r = await page.evaluate(MENU_PICK_JS, '2k')
        if not r.get('found'):
            d = await page.evaluate(MENU_PICK_JS, 'download')
            if d.get('found'):
                mi = page.locator('[data-mv-mi]').first
                try:
                    await mi.hover(timeout=3000); await asyncio.sleep(0.7)
                except Exception:
                    pass
                r = await page.evaluate(MENU_PICK_JS, '2k')
                if not r.get('found'):
                    if (await page.evaluate(MENU_PICK_JS, 'download')).get('found'):  # a submenu that opens on click
                        await page.locator('[data-mv-mi]').first.click(timeout=4000)
                    await asyncio.sleep(0.9)
                    r = await page.evaluate(MENU_PICK_JS, '2k')
        return r

    async def _close_view(self, page):
        """leave Flow's image view (Done / back) so the grid is there for the next picture"""
        for _ in range(3):
            try:
                if not await page.evaluate(VIEW_DL_JS):
                    return
                if not await page.evaluate(VIEW_CLOSE_JS):
                    await page.keyboard.press('Escape')
            except Exception:
                return
            await asyncio.sleep(1.2)

    async def _pick_2k(self, page, job, it, f, tmp, dl, r):
        if not r.get('found') or r.get('disabled'):
            await self._xray(page, '2k_menu', once=True)
            self.log(f"2K {f}: no free 2K option (menu: {', '.join((r.get('items') or [])[:8])})"); return None
        if COST_RX.search(r.get('text') or ''):
            self.log(f"2K {f}: the option mentions credits ({r.get('text')}) -> not used"); return 'COST'
        n0 = set(dl); al0 = await self._alert_text(page)
        try:  # what was already on screen (the image view, the 4K "Upgrade" button) is not a request for credits
            d0 = set((await page.evaluate(DLG_JS)) or [])
        except Exception:
            d0 = set()
        await page.locator('[data-mv-mi]').first.click(timeout=5000)
        t0 = time.time()
        while time.time() - t0 < float(self.cfg.get('flow_upscale_wait') or 120):
            await asyncio.sleep(1)
            try:
                dtxt = ' | '.join(t for t in ((await page.evaluate(DLG_JS)) or []) if t not in d0)
            except Exception:
                dtxt = ''
            if dtxt and SPEND_RX.search(dtxt):  # a confirmation that would spend credits: cancel, never pay
                self.log(f'2K {f}: Flow asked for credits -> cancelled'); return 'COST'
            new = [gd for gd in dl if gd not in n0]
            for gd in new:
                if dl[gd].get('state') == 'completed' and os.path.isfile(os.path.join(tmp, gd)):
                    return self._keep_2k(job, it, f, os.path.join(tmp, gd), dl[gd].get('name') or '')
            if new and all(dl[gd].get('state') == 'canceled' for gd in new):
                return None
            al = await self._alert_text(page)
            if al and al != al0 and re.search(r'limit|quota|سقف', al, re.I):
                return 'LIMIT'
            if al and al != al0 and re.search(r'fail|error|couldn|unable', al, re.I):
                self.log(f'2K {f}: Flow said: {al[:100]}'); return None
        self.log(f'2K {f}: no download within the time limit'); return None

    def _keep_2k(self, job, it, f, path, suggested):
        """only a really bigger picture counts as 2K; saved next to the original as <name>_2k.<ext>"""
        from PIL import Image
        try:
            with Image.open(path) as im2:
                w2, fmt = im2.size[0], (im2.format or 'PNG').lower()
            with Image.open(os.path.join(job['out'], f)) as im1:
                w1 = im1.size[0]
        except Exception as e:
            self.log(f'2K {f}: not a picture ({e})'); return None
        if w2 < w1 * 1.4:
            self.log(f'2K {f}: the download was not bigger ({w1} -> {w2}px) -> original kept'); return None
        ext = {'jpeg': 'jpg'}.get(fmt, fmt if fmt in ('png', 'webp', 'jpg') else (os.path.splitext(suggested)[1][1:].lower() or 'png'))
        name = os.path.splitext(f)[0] + '_2k.' + ext
        dst = os.path.join(job['out'], name)
        shutil.move(path, dst)
        it.setdefault('up2k', {})[f] = name
        self._save_jobs()
        self.log(f'2K {f}: {w1} -> {w2}px ✓ ({name})')
        return dst


def st_busy(it):
    return it.get('status') in ('typing', 'waiting')
