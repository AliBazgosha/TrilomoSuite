"""Trilomo 1.4.5 - 🟣 GapGPT image engine for the storyboard robot (when Google Flow is out of reach, e.g. no VPN).

It works in the SAME hidden robot Chrome that is already logged in to gapgpt.ir for the writing tasks (gapweb.py,
data/gap_chrome, port 9334) and clicks the site like a person, ONE prompt at a time:

  1. «لیست مدل‌ها» -> tab «تولید تصویر» -> the card of the chosen model (default Nano Banana 2.1) -> «انتخاب»
  2. the storyboard prompt goes into «سوال خود را بپرسید...» and is sent
  3. GapGPT first answers with its own READING of the prompt (an editable box + «تصاویر مرجع» + «تولید تصویر»).
     That reading is thrown away and the ORIGINAL prompt is put back (highest accuracy); only the site's own switches
     such as «--ar 9:16» are kept. The character / environment sheets are attached under «تصاویر مرجع».
  4. «تولید تصویر» -> wait (patiently) for the picture -> download the ORIGINAL file (the viewer's download button and
     the image address; the bigger one is kept) -> library/in_house/flow/<job>/ like every other robot image.
  5. optional (on by default, 1 retry): review. Free local checks (blank, wrong shape, chroma screen not flat) and an AI
     check of the picture against its prompt + reference sheets (a GapGPT chat model in the same Chrome, else Gemini).
     A bad picture is made once more; the better of the two becomes the ⭐ pick.
  The chats this robot creates are deleted afterwards (the app's GapGPT rule), unless gapimg_keep_chats is on.

Videos (loops) stay manual in Flow: they get the status 'manual' and the 🎬 list in the robot box shows their prompt
and reference frame.

Config (all optional): gapimg_model, gapimg_review (True), gapimg_redo_max (1), gapimg_review_model ('Gemini 4 Neon', '' = no
GapGPT review), gapimg_min_score (5), gapimg_timeout (s, 900), gapimg_read_timeout (s, 300), gapimg_keep_chats, gapimg_visible, gapimg_flags (extra
'--x y' switches), gapimg_raw (send the bare storyboard prompt), gapimg_base (test only), gapimg_pause (s).
"""
import asyncio, base64, json, os, re, shutil, tempfile, time, urllib.parse, urllib.request
import lumoguard as LG

GI_MODELS = ['Nano Banana 2.1', 'Nano Banana Pro', 'GPT Image 2.6', 'GPT Image 2.5', 'GPT Image 2', 'Qwen Image 2.1']
GI_REVIEW_MODELS = ['Gemini 4 Neon', 'Gemini 4 Carbon', 'GPT-6.2 Astra', 'Claude Opus 5.5', 'GapGPT 6.2']
MODELS_LINK = 'لیست مدل‌ها'
IMG_TAB = 'تولید تصویر'
CHAT_TAB = 'گفت‌وگو'
SCREEN_RGB = {'green': (0, 177, 64), 'blue': (0, 71, 187), 'magenta': (255, 0, 255)}
FLAG_RX = re.compile(r'(?<!\S)--([a-zA-Z][\w-]*)(?:[ \t]+(?!--)([^\s]+))?')
IMG_URL_RX = re.compile(r'^(https?:)?//[^\s"\'<>]+?\.(png|jpe?g|webp)(\?[^\s"\'<>]*)?$', re.I)
ERR_RX = re.compile(r'خطا در (تولید|ساخت|ایجاد)|(تولید|ساخت) (تصویر|عکس) (ناموفق|انجام نشد|با خطا)|ناموفق بود|مشکلی (پیش آمد|رخ داد)|'
                    r'failed to generate|generation failed|something went wrong', re.I)
LIMIT_RX = re.compile(r'(به|از) (سقف|حد) .{0,25}(رسید|عبور)|محدودیت .{0,25}(رسیده|تمام شده|پر شده)|اعتبار .{0,15}(کافی نیست|تمام شده|ندارید)|'
                      r'سهمیه .{0,20}(تمام|پر)|quota exceeded|limit reached|insufficient (credit|balance)', re.I)
BUSY_RX = re.compile(r'در حال (تولید|ساخت|پردازش|ایجاد)|لطفا(ً)? (صبر|منتظر)|چند لحظه|(?<![\w.])\d{1,3}\s?[%٪]|generating|processing|in progress|queued', re.I)

GI_JS = r"""(a) => {
  const W = innerWidth, H = innerHeight;
  const vis = e => { if (!e || !e.getBoundingClientRect) return false; const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity || '1') > 0.05; };
  const modal = e => { for (let p = e; p && p !== document.body && p.nodeType === 1; p = p.parentElement) { const s = getComputedStyle(p);
      if (s.position === 'fixed' || p.getAttribute('role') === 'dialog' || p.getAttribute('aria-modal') === 'true') { const r = p.getBoundingClientRect(); if (r.width > W * 0.5 && r.height > H * 0.5) return p; } } return null; };
  const side = e => !modal(e) && (!!(e.closest && e.closest('nav,aside,[class*="sidebar" i],[class*="side-bar" i]')) || (W > 900 && e.getBoundingClientRect().left > W * 0.8));
  const T = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  const norm = s => String(s || '').replace(/[\u200c\u200e\u200f\u00a0]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
  const clean = s => String(s || '').split(/\s+/).filter(w => !/^[a-z][a-z0-9_]*$/.test(w)).join(' ');   // icon-font names (expand_more, apps…) are not text
  const N = s => norm(clean(s));
  const near = (t, w) => { const x = N(t); return x === w || (x.length >= 3 && (x.startsWith(w + ' ') || w.startsWith(x + ' '))); };   // «Gemini» card for «Gemini 4 Neon»
  const btn = e => (e.closest && e.closest('button,a,[role=button],[role=tab],[role=menuitem],[role=option],label')) || e;
  const mark = (e, v) => { e.setAttribute('data-tgi', v); return true; };
  const leafs = (pred, maxLen) => [...document.querySelectorAll('body *')].filter(e => { const tc = e.textContent || ''; if (!tc.trim() || tc.length > (maxLen || 200)) return false;
    return pred(T(e), e) && vis(e) && ![...e.children].some(c => pred(T(c), c) && vis(c)); });
  const lab = b => (b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('title') || '') + ' ' + T(b);
  const composer = () => {
    const tas = [...document.querySelectorAll('textarea,[contenteditable="true"],[role=textbox]')].filter(e => vis(e) && !side(e));
    let c = tas.filter(e => /بپرسید|پیام|ask|message/i.test((e.getAttribute('placeholder') || '') + (e.getAttribute('aria-label') || '') + (e.getAttribute('data-placeholder') || '')));
    if (!c.length) c = tas;
    c.sort((x, y) => y.getBoundingClientRect().bottom - x.getBoundingClientRect().bottom);
    return c[0] || null;
  };
  const holder = e => { let p = e; for (let i = 0; i < 6 && p.parentElement; i++) { p = p.parentElement; if ([...p.querySelectorAll('button,[role=button]')].filter(vis).length >= 2) return p } return p; };
  const k = a.kind;
  document.querySelectorAll('[data-tgi]').forEach(e => e.removeAttribute('data-tgi'));
  if (k === 'state') {
    const t = document.body ? document.body.innerText : '';
    const m = norm(t).includes(N(a.txt || 'لیست مدل‌ها')) || !!document.querySelector('[aria-label="' + (a.txt || 'لیست مدل‌ها') + '"],[title="' + (a.txt || 'لیست مدل‌ها') + '"]');
    const c = !!composer();
    return {models: m, comp: c, login: !m && !c && /ورود|ثبت ?نام|شماره (موبایل|تلفن|همراه)|کد (تایید|تأیید)/.test(t), len: t.length, url: location.href};
  }
  if (k === 'text') {
    const want = N(a.txt);
    let c = leafs(t => N(t) === want);
    if (!c.length) c = [...document.querySelectorAll('[aria-label],[title],[data-tooltip]')].filter(e => vis(e) && [e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('data-tooltip')].some(v => v && N(v) === want));
    if (a.noside) c = c.filter(e => !side(e));
    if (!c.length) return {ok: false};
    c.sort((x, y) => x.getBoundingClientRect().top - y.getBoundingClientRect().top);
    mark(btn(a.last ? c[c.length - 1] : c[0]), 'hit'); return {ok: true, n: c.length};
  }
  if (k === 'card') {
    const want = N(a.txt), pick = t => /^(انتخاب|select|choose)$/i.test(N(t));
    let ts = leafs(t => N(t) === want).filter(e => !side(e));
    if (!ts.length) ts = leafs(t => near(t, want) && N(t).length <= 40).filter(e => !side(e));
    for (const t of ts) {
      let p = t;
      for (let i = 0; i < 7 && p.parentElement; i++) {
        p = p.parentElement;
        const bs = leafs(pick).filter(b => p.contains(b));
        if (bs.length === 1) { mark(btn(bs[0]), 'hit'); return {ok: true}; }
        if (bs.length > 1) break;
      }
    }
    return {ok: false, titles: ts.length};
  }
  if (k === 'header') {   // the model name shown at the top of a chat ("expand_more Nano Banana 2.1")
    const want = N(a.txt);
    const hit = leafs(t => near(t, want) && N(t).length <= 40).filter(e => !side(e) && e.getBoundingClientRect().top < H * 0.45);
    return {ok: hit.length > 0, comp: !!composer()};
  }
  if (k === 'composer' || k === 'send' || k === 'plus') {
    const c = composer();
    if (!c) return {ok: false};
    const box = holder(c);
    const bs = [...box.querySelectorAll('button,[role=button]')].filter(b => vis(b) && !b.contains(c));
    const att = [...box.querySelectorAll('img')].filter(vis).length;
    if (k === 'composer') { mark(c, 'composer'); return {ok: true, val: (c.value !== undefined ? c.value : c.innerText) || '', att}; }
    if (k === 'send') {
      let s = bs.filter(b => /arrow_upward|arrow_forward|send|ارسال|forward|ward$/i.test(lab(b)) && !/mic|میکروفون|voice|صدا/i.test(lab(b)));
      if (!s.length) s = bs.filter(b => !/mic|میکروفون|voice|صدا|add|attach|\+|پیوست|افزودن/i.test(lab(b)));
      s.sort((x, y) => x.getBoundingClientRect().left - y.getBoundingClientRect().left);
      if (!s.length) return {ok: false};
      mark(s[0], 'hit'); return {ok: true};
    }
    let p = bs.filter(b => /^(\+|add|attach_file|add_circle|attachment)$/i.test(T(b)) || /attach|پیوست|upload|بارگذاری|افزودن|فایل/i.test((b.getAttribute('aria-label') || '') + (b.getAttribute('title') || '')));
    if (!p.length) { p = bs.slice(); p.sort((x, y) => y.getBoundingClientRect().right - x.getBoundingClientRect().right); }
    if (p[0]) mark(p[0], 'up');
    const fi = box.querySelector('input[type=file]') || document.querySelector('input[type=file]');
    if (fi) mark(fi, 'file');
    return {ok: !!(p[0] || fi), up: !!p[0], file: !!fi, att};
  }
  if (k === 'card_ui') {
    const comp = composer();
    const gos = leafs(t => N(t) === N('تولید تصویر')).map(btn).filter(e => vis(e) && !side(e) && e !== comp);
    if (!gos.length) return {ok: false};
    gos.sort((x, y) => y.getBoundingClientRect().top - x.getBoundingClientRect().top);
    const go = gos[0], gr = go.getBoundingClientRect(); mark(go, 'go');
    const tas = [...document.querySelectorAll('textarea,[contenteditable="true"]')].filter(e => vis(e) && e !== comp && !side(e) && e.getBoundingClientRect().bottom <= gr.top + 12);
    tas.sort((x, y) => y.getBoundingClientRect().bottom - x.getBoundingClientRect().bottom);
    const ta = tas[0];
    const out = {ok: true, ta: !!ta, dis: !!go.disabled || go.getAttribute('aria-disabled') === 'true', refadd: false, file: false, refimgs: 0};
    if (ta) { mark(ta, 'ta'); out.val = (ta.value !== undefined ? ta.value : ta.innerText) || ''; }
    const tr = ta ? ta.getBoundingClientRect() : gr;
    const labs = leafs(t => /^تصاویر ?مرجع/.test(N(t)) || /^reference images?/i.test(t)).filter(e => !side(e) && e.getBoundingClientRect().top <= tr.top + 5);
    labs.sort((x, y) => y.getBoundingClientRect().bottom - x.getBoundingClientRect().bottom);
    if (labs[0]) {
      const L = labs[0]; let p = L, add = null, fi = null;
      for (let i = 0; i < 4 && p.parentElement && !add; i++) {
        p = p.parentElement;
        fi = fi || p.querySelector('input[type=file]');
        const bs = [...p.querySelectorAll('button,[role=button],label,span,div,i')].filter(b => vis(b) && b !== L && !b.contains(L) && !L.contains(b) &&
          (/^(add|\+|add_circle|add_photo_alternate|افزودن|upload)$/i.test(T(b)) || /add|افزودن|upload|آپلود|بارگذاری/i.test((b.getAttribute('aria-label') || '') + (b.getAttribute('title') || '')) || (b.tagName === 'BUTTON' && !T(b))));
        if (bs.length) add = btn(bs[0]);
      }
      if (add) mark(add, 'up');
      if (fi) mark(fi, 'file');
      out.refadd = !!add; out.file = !!fi;
      out.refimgs = [...p.querySelectorAll('img')].filter(vis).length;
    }
    return out;
  }
  if (k === 'imgs') {
    document.querySelectorAll('[data-tgi-i]').forEach(e => e.removeAttribute('data-tgi-i'));
    const out = [];
    [...document.querySelectorAll('img')].forEach((im, i) => {
      if (!vis(im) || side(im)) return;
      const r = im.getBoundingClientRect();
      im.setAttribute('data-tgi-i', String(i));
      let big = '';
      if (im.srcset) { const c = im.srcset.split(',').map(s => s.trim().split(/\s+/)); c.sort((x, y) => parseFloat(y[1] || 0) - parseFloat(x[1] || 0)); big = (c[0] || [])[0] || ''; }
      out.push({i, src: im.currentSrc || im.src || '', big, nw: im.naturalWidth, nh: im.naturalHeight, w: Math.round(r.width), h: Math.round(r.height), done: !!im.complete});
    });
    return out;
  }
  if (k === 'viewer') {
    let sh = leafs(t => /^(اشتراک|share)/i.test(norm(t)) && norm(t).length <= 30).map(btn).filter(vis);
    const mods = [...new Set(sh.map(modal).filter(Boolean))];
    let cont = null;
    if (mods.length) { sh = sh.filter(x => modal(x) === mods[mods.length - 1]); cont = mods[mods.length - 1]; }
    for (const s of (cont ? [] : sh)) { let p = s; for (let i = 0; i < 4 && p.parentElement; i++) { p = p.parentElement; if ([...p.querySelectorAll('button,[role=button]')].filter(vis).length >= 3) { cont = p; break; } } if (cont) break; }
    const all = [...document.querySelectorAll('button,[role=button],a')].filter(vis);
    const pool = cont ? [...cont.querySelectorAll('button,[role=button],a')].filter(vis) : [];
    const direct = all.filter(b => /download|دانلود|file_download|save_alt/i.test(lab(b)) && !side(b) && (!mods.length || cont.contains(b)));
    const icon = pool.filter(b => !sh.includes(b) && !/[\u0600-\u06FF]/.test(T(b)) && !/%|close|×|✕|zoom/i.test(lab(b)));
    const c = [...new Set([...direct, ...icon])];
    c.forEach((b, i) => mark(b, 'dl' + i));
    const cl = all.find(b => /^(close|×|✕|x)$/i.test(T(b)) || /close|بستن/i.test(b.getAttribute('aria-label') || ''));
    if (cl && !cl.getAttribute('data-tgi')) mark(cl, 'close');
    return {ok: !!(cont || direct.length), n: c.length};
  }
  if (k === 'menu_best') {
    const items = [...document.querySelectorAll('[role=menuitem],[role=option],li,button,a')].filter(e => vis(e) && !side(e));
    const score = e => { const t = T(e); if (t.length > 40 || /ارتقا|upgrade/i.test(t) || e.disabled || e.getAttribute('aria-disabled') === 'true') return -1;
      return /\b4k\b/i.test(t) ? 4 : /\b2k\b/i.test(t) ? 3 : /اصلی|original|png|کیفیت کامل|full/i.test(t) ? 2 : /\b1k\b/i.test(t) ? 1 : -1; };
    const c = items.map(e => [score(e), e]).filter(x => x[0] > 0).sort((x, y) => y[0] - x[0]);
    if (!c.length) return {ok: false};
    mark(c[0][1], 'hit'); return {ok: true, t: T(c[0][1]).slice(0, 40)};
  }
  if (k === 'menu_upload') {
    const c = leafs(t => /^(آپلود|بارگذاری|افزودن (عکس|تصویر|فایل)|از دستگاه|upload|from (your )?(computer|device)|photos? (and|&) files?)/i.test(N(t) || norm(t))).filter(e => !side(e));
    if (!c.length) return {ok: false};
    mark(btn(c[0]), 'hit'); return {ok: true};
  }
  if (k === 'sidetog') {   // the folded side menu: the panel icon near a top corner (GapGPT shows only this icon when it is closed)
    const bad = /search|جستجو|share|اشتراک|account|expand_more|close|بستن|mic|send|arrow_upward|add|attach|edit_square|گفت.?وگو جدید|new chat/i;
    const good = /menu|sidebar|side_navigation|dock_to|left_panel|right_panel|view_sidebar|panel|منو|نوار کناری|باز کردن|نمایش (منو|نوار)/i;
    const cs = [...document.querySelectorAll('button,[role=button],a,svg,span,i,div')].filter(e => { if (!vis(e)) return false; const r = e.getBoundingClientRect();
      return r.top < 90 && r.width < 70 && r.height < 70 && (r.left < 120 || r.right > W - 120); }).map(btn).filter((e, i, A) => A.indexOf(e) === i && vis(e));
    const sc = e => { const l = lab(e) + ' ' + (e.getAttribute('aria-expanded') === 'false' ? 'panel' : '') + ' ' + (e.getAttribute('class') || '');
      if (bad.test(lab(e))) return -1; return (good.test(l) ? 5 : 0) + (e.tagName === 'BUTTON' || e.getAttribute('role') === 'button' ? 2 : 0) + (!T(e) || /^[a-z_]+$/.test(T(e)) ? 1 : 0); };
    const L = cs.map(e => [sc(e), e]).filter(x => x[0] >= 2).sort((x, y) => y[0] - x[0]).slice(0, 6);
    L.forEach((x, i) => mark(x[1], 'tg' + i));
    return {ok: L.length > 0, n: L.length, labs: L.map(x => lab(x[1]).trim().slice(0, 30))};
  }
  if (k === 'busy') { return {bar: [...document.querySelectorAll('[role=progressbar],[aria-busy="true"],progress')].some(vis)}; }
  if (k === 'body') { const m = document.querySelector('main'); return ((m && m.innerText) || (document.body && document.body.innerText) || '').slice(-40000); }
  return {ok: false};
}"""

FETCH_JS = r"""async (u) => {
  try {
    const r = await fetch(u, {credentials: 'include'});
    if (!r.ok) return {st: r.status};
    const b = await r.blob();
    if (b.size > 60 * 1024 * 1024) return {st: 413};
    const d = await new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(b); });
    return {st: 200, b64: String(d).split(',')[1] || '', type: b.type};
  } catch (e) { return {st: 0, err: String(e).slice(0, 120)}; }
}"""

REVIEW_PROMPT = """You are a strict art director checking ONE AI-generated image for a YouTube Shorts storyboard.
The FIRST attached image is the CANDIDATE.{refs_note}
The prompt it was made from:
<<<{prompt}>>>
Score 0-10 (10 = perfect):
- match: same character (face, hair, hat, clothes, colours) and same place as the reference images (no references: give the same as prompt)
- prompt: follows the prompt (subject, action, framing, camera, objects, light)
- clean: no text, letters, watermark or logo; no extra or missing fingers or limbs; no melted or doubled faces; no artefacts{face}
- screen: {screen}
Set redo to true when the image is not usable in the video.
Answer with ONLY one line of JSON and nothing else, with exactly these keys:
{{"match": M, "prompt": P, "clean": C, "screen": S, "redo": R, "issue_fa": "short Persian reason, empty when fine"}}
M, P, C and S are whole numbers from 0 to 10 and R is true or false."""


class GapLimit(RuntimeError):
    pass


def parse_flags(t):
    return {m.group(1).lower(): (m.group(2) or '') for m in FLAG_RX.finditer(t or '')}


def strip_flags(t):
    return re.sub(r'\s{2,}', ' ', FLAG_RX.sub(' ', t or '')).strip()


def compose(text, site_flags, aspect, extra=''):
    """the ORIGINAL prompt + the site's own switches (its reading may add '--ar 9:16'), the aspect of the job always wins"""
    flags = {k: v for k, v in (site_flags or {}).items() if k != 'ar'}
    flags.update(parse_flags(extra))
    flags['ar'] = aspect
    return strip_flags(text) + ' ' + ' '.join(('--%s %s' % (k, v)).strip() for k, v in flags.items())


def frame_chat(j):
    """the chat token a chat-channel frame belongs to (several shapes are used by the site)"""
    d = j.get('data') if isinstance(j, dict) else None
    if not isinstance(d, dict):
        return ''
    for v in (d.get('chat_token'), (d.get('chat') or {}).get('token') if isinstance(d.get('chat'), dict) else None,
              (d.get('message') or {}).get('chat_token') if isinstance(d.get('message'), dict) else None):
        if isinstance(v, str) and v:
            return v
    return ''


def _walk_urls(o, out, d=0):
    if d > 8 or len(out) > 40:
        return
    if isinstance(o, str):
        if IMG_URL_RX.match(o.strip()):
            out.append(o.strip())
    elif isinstance(o, dict):
        for v in o.values():
            _walk_urls(v, out, d + 1)
    elif isinstance(o, list):
        for v in o[:60]:
            _walk_urls(v, out, d + 1)


def _shape(o, d=0):
    """keys and types of a frame, no values (for the 🩻 report)"""
    if d > 5:
        return '…'
    if isinstance(o, dict):
        return {k: _shape(v, d + 1) for k, v in list(o.items())[:40]}
    if isinstance(o, list):
        return [_shape(o[0], d + 1), len(o)] if o else []
    if isinstance(o, str):
        return 'url' if o.startswith('http') else ('str%d' % len(o)) if len(o) > 24 else o
    return type(o).__name__


def img_dims(data):
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        return None


class GapImgMixin:
    """mixed into FlowBot: shares its job list, naming, state, _set/_wait_continue/_ref_files/_gem_text"""

    # ---------------------------------------------------------------- settings / state
    def gi_model(self):
        return str(self.cfg.get('gapimg_model') or GI_MODELS[0]).strip()

    def gi_state(self):
        gw = getattr(self, 'gapweb', None)
        return {'model': self.gi_model(), 'models': GI_MODELS, 'review': self.cfg.get('gapimg_review', True) is not False,
                'redo_max': int(self.cfg.get('gapimg_redo_max', 1) or 0), 'review_model': self.cfg.get('gapimg_review_model', GI_REVIEW_MODELS[0]),
                'review_models': GI_REVIEW_MODELS, 'logged': bool(gw and gw.has_profile()), 'ready': bool(gw and gw.playwright_ok() and gw.chrome_path()),
                'keep_chats': bool(self.cfg.get('gapimg_keep_chats'))}

    def _gi_base(self):
        b = str(self.cfg.get('gapimg_base') or '').rstrip('/')
        if b:
            return b
        import gapgpt as GM
        return GM.BASE

    def _gi_note(self, kind, **kv):
        """small 🩻 notes (what the site showed / sent), packed by the existing 📦 button"""
        try:
            p = os.path.join(self.xray_dir(), 'gapimg_notes.json')
            notes = self._load(p, [])
            notes.append({'t': time.strftime('%H:%M:%S'), 'kind': kind, **kv})
            json.dump(notes[-80:], open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        except Exception:
            pass

    def _gi_learn(self, **kv):
        p = os.path.join(self.data_dir, 'gapimg_learned.json'); d = self._load(p, {}); d.update(kv)
        try:
            json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _gi_touch(self):
        gw = getattr(self, 'gapweb', None)
        if gw is not None:
            try:
                gw._touch()        # the hidden window must not close itself in the middle of a job
            except Exception:
                pass

    # ---------------------------------------------------------------- the page
    async def _gi_mark(self, page, kind, **kw):
        try:
            return await page.evaluate(GI_JS, {'kind': kind, **kw})
        except Exception as e:
            return {'ok': False, 'err': str(e)[:120]}

    async def _gi_click(self, page, sel='[data-tgi=hit]'):
        loc = page.locator(sel).first
        try:
            await loc.scroll_into_view_if_needed(timeout=3000)
        except Exception:
            pass
        try:
            await loc.click(timeout=6000)
            return True
        except Exception:
            try:
                await loc.evaluate('e => e.click()')
                return True
            except Exception:
                return False

    async def _gi_click_text(self, page, txt, **kw):
        r = await self._gi_mark(page, 'text', txt=txt, **kw)
        return bool(r.get('ok')) and await self._gi_click(page)

    async def _gi_wait(self, fn, max_s, step=1.0):
        t0 = time.time()
        while time.time() - t0 < max_s and not self._stop:
            try:
                r = await fn()
                if r:
                    return r
            except Exception:
                pass
            await asyncio.sleep(step)
        return None

    async def _gi_open_model(self, page, model, tab):
        """a NEW chat with this model, through «لیست مدل‌ها» -> tab -> card -> «انتخاب»"""
        base = self._gi_base(); why = 'models list not found'
        for attempt in range(3):
            if self._stop:
                raise asyncio.CancelledError()
            try:
                await page.goto(base + '/', wait_until='domcontentloaded', timeout=60000)
            except Exception as e:
                why = 'site did not open: %s' % str(e)[:80]; await asyncio.sleep(4); continue
            st = await self._gi_wait(lambda: self._gi_state_ok(page), 25)
            if st == 'login':
                raise RuntimeError('LOGIN')
            if not st:
                why = 'the GapGPT page did not finish loading'; continue
            home = page.url
            if not await self._gi_click_text(page, MODELS_LINK):
                if not await self._gi_open_side(page) or not await self._gi_click_text(page, MODELS_LINK):
                    why = 'no «%s» link (the side menu did not open)' % MODELS_LINK; continue
            await asyncio.sleep(1.5)
            if page.url != home:
                self._gi_learn(models_url=page.url)
            if tab:
                await self._gi_wait(lambda: self._gi_click_text(page, tab, noside=True), 8)
                await asyncio.sleep(1.2)
            ok = False
            for _ in range(5):
                r = await self._gi_mark(page, 'card', txt=model)
                if r.get('ok'):
                    ok = await self._gi_click(page); break
                if not await self._gi_click_text(page, 'نمایش بیشتر', noside=True):
                    break
                await asyncio.sleep(1.2)
            if not ok:
                why = 'no card «%s» with «انتخاب» in «%s»' % (model, tab); continue
            hdr = await self._gi_wait(lambda: self._gi_header(page, model), 20)
            if hdr:
                self._gi_learn(**{'chat_url_' + re.sub(r'\W+', '_', model.lower()): page.url})
                return True
            why = 'the chat with «%s» did not open' % model
        raise RuntimeError('MODEL: ' + why)

    async def _gi_open_side(self, page):
        """GapGPT can fold its side menu to a single panel icon: find that icon and open the menu"""
        r = await self._gi_mark(page, 'sidetog')
        n = int(r.get('n') or 0)
        self._gi_note('side_menu', candidates=r.get('labs'))
        for i in range(n):
            await self._gi_mark(page, 'sidetog')
            if not await self._gi_click(page, '[data-tgi=tg%d]' % i):
                continue
            await asyncio.sleep(1.3)
            t = await self._gi_mark(page, 'text', txt=MODELS_LINK)
            if t.get('ok'):
                self.log('gapgpt: the folded side menu was opened')
                self._gi_learn(side_icon=(r.get('labs') or [''] * n)[i] if i < len(r.get('labs') or []) else '')
                return True
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass
            await asyncio.sleep(0.5)
        self.log('gapgpt: the side menu could not be opened (%d icons tried)' % n)
        return False

    async def _gi_lines(self, page):
        body = await self._gi_mark(page, 'body')
        return {ln.strip() for ln in (body if isinstance(body, str) else '').splitlines() if ln.strip()}

    async def _gi_fresh(self, page, base, skip=()):
        """only the text that appeared AFTER we sent (the page always shows fixed hints like «استفاده ۵ واحد از محدودیت پیام»)"""
        sk = [re.sub(r'\s+', ' ', x or '').strip() for x in skip if x]
        out = []
        for ln in await self._gi_lines(page):
            if ln in base or len(ln) < 3:
                continue
            l2 = re.sub(r'\s+', ' ', ln)
            if any(l2 in x or (len(l2) > 40 and l2[:40] in x) for x in sk):
                continue
            out.append(ln)
        return '\n'.join(out)[-1500:]

    async def _gi_busy(self, page, fresh):
        b = await self._gi_mark(page, 'busy')
        return bool(b.get('bar')) or bool(BUSY_RX.search(fresh or ''))

    async def _gi_state_ok(self, page):
        r = await self._gi_mark(page, 'state', txt=MODELS_LINK)
        if r.get('models') or r.get('comp'):           # the chat page is there (the side menu may be folded)
            return 'ok'
        if r.get('login') and r.get('len', 0) > 40:
            return 'login'
        return None

    async def _gi_header(self, page, model):
        r = await self._gi_mark(page, 'header', txt=model)
        return bool(r.get('ok') and r.get('comp'))

    async def _gi_upload(self, page, kind, files, **kw):
        """click the marked button (data-tgi=up) and hand the file chooser our files; else a menu item «upload»; else the input"""
        files = [f for f in files if f and os.path.isfile(f)]
        if not files:
            return True
        r = await self._gi_mark(page, kind, **kw)
        left = list(files)
        for _round in range(len(files)):
            if not left:
                break
            got = False
            if r.get('up') or r.get('refadd'):
                try:
                    async with page.expect_file_chooser(timeout=6000) as fc:
                        await self._gi_click(page, '[data-tgi=up]')
                    ch = await fc.value
                    take = left if ch.is_multiple() else left[:1]
                    await ch.set_files(take); left = left[len(take):]; got = True
                except Exception:
                    m = await self._gi_mark(page, 'menu_upload')
                    if m.get('ok'):
                        try:
                            async with page.expect_file_chooser(timeout=6000) as fc:
                                await self._gi_click(page)
                            ch = await fc.value
                            take = left if ch.is_multiple() else left[:1]
                            await ch.set_files(take); left = left[len(take):]; got = True
                        except Exception:
                            pass
            if not got:
                r = await self._gi_mark(page, kind, **kw)
                if not r.get('file'):
                    return False
                try:
                    loc = page.locator('[data-tgi=file]').first
                    multi = await loc.evaluate('e => !!e.multiple')
                    take = left if multi else left[:1]
                    await loc.set_input_files(take); left = left[len(take):]
                except Exception as e:
                    self.log('gapgpt: upload failed: %s' % str(e)[:100]); return False
            await asyncio.sleep(1.5)
            if left:
                r = await self._gi_mark(page, kind, **kw)
        return not left

    async def _gi_type(self, loc, text):
        from gapweb import COMPOSER_TEXT_JS, _same_draft

        for fill in (True, False):
            try:
                if fill:
                    await loc.fill(text, timeout=3000)
                else:
                    await loc.click(timeout=2500)
                    await loc.press('ControlOrMeta+a', timeout=2000)
                    await loc.press('Backspace', timeout=2000)
                    await loc.page.keyboard.insert_text(text)
                for _check in range(2):
                    await asyncio.sleep(.2)
                    draft = await loc.evaluate(COMPOSER_TEXT_JS, timeout=1000)
                    if not _same_draft(draft.get('text'), text):
                        break
                else:
                    return True
            except Exception:
                continue
        return False

    async def _gi_send(self, page, text):
        r = await self._gi_mark(page, 'composer')
        if not r.get('ok'):
            raise RuntimeError('UI: no message box')
        loc = page.locator('[data-tgi=composer]').first
        if not await self._gi_type(loc, text):
            raise RuntimeError('GAP_INPUT_MISMATCH: the image composer did not retain the complete request; message was not sent')
        await asyncio.sleep(0.6)
        await page.keyboard.press('Enter')
        for _ in range(6):
            await asyncio.sleep(1)
            r = await self._gi_mark(page, 'composer')
            if r.get('ok') and not r.get('val', '').strip():
                return True
        s = await self._gi_mark(page, 'send')
        if s.get('ok') and await self._gi_click(page):
            await asyncio.sleep(2)
            r = await self._gi_mark(page, 'composer')
            if r.get('ok') and not r.get('val', '').strip():
                return True
        raise RuntimeError('UI: the message was not sent')

    async def _gi_imgs(self, page):
        r = await self._gi_mark(page, 'imgs')
        return r if isinstance(r, list) else []

    # ---------------------------------------------------------------- chat channel frames of the robot tab
    def _gi_hook(self, page):
        host = urllib.parse.urlparse(self._gi_base()).netloc

        def on_ws(ws):
            if host not in (ws.url or '') and 'gapgpt' not in (ws.url or ''):
                return
            ws.on('framereceived', self._gi_frame)
        page.on('websocket', on_ws)

    def _gi_frame(self, payload):
        try:
            j = json.loads(payload if isinstance(payload, str) else payload.decode('utf-8', 'ignore'))
        except Exception:
            return
        if not isinstance(j, dict):
            return
        tok = frame_chat(j)
        if tok and tok not in self._gi_chats:
            self._gi_chats.append(tok)
            gw = getattr(self, 'gapweb', None)
            if gw is not None:
                try:
                    gw._img_chats.add(tok)      # the writing tasks never read these frames
                except Exception:
                    pass
        urls = []
        _walk_urls(j, urls)
        for u in urls:
            if u not in self._gi_urls:
                self._gi_urls.append(u)
        if len(self._gi_shapes) < 40:
            sh = json.dumps(_shape(j), ensure_ascii=False)[:1500]
            if sh not in self._gi_shapes:
                self._gi_shapes.append(sh)
        c = self._gi_coll
        if c is not None:
            try:
                c.feed(j)
            except Exception:
                pass

    def _gi_new_coll(self):
        try:
            import gapgpt as GM
            self._gi_coll = GM.Collector()
        except Exception:
            self._gi_coll = None
        return self._gi_coll

    def _gi_coll_err(self):
        c = self._gi_coll
        if c is None:
            return ''
        if c.limit:
            raise GapLimit('LIMIT: %s' % str(c.limit)[:160])
        if c.error:
            return str(c.error)[:200]
        return ''

    async def _gi_delete_chats(self):
        toks, self._gi_chats = list(self._gi_chats), []
        if self.cfg.get('gapimg_keep_chats') or not toks:
            return
        gw = getattr(self, 'gapweb', None)
        gap = getattr(gw, 'gap', None)
        if gap is None:
            return
        loop = asyncio.get_running_loop()
        for t in toks:
            try:
                await loop.run_in_executor(None, gap.delete_chat, t)
            except Exception:
                pass

    # ---------------------------------------------------------------- making one picture
    def _gi_text(self, job, it, refs):
        if self.cfg.get('gapimg_raw'):
            return re.sub(r'\s+', ' ', LG.scrub(it['prompt'])).strip()
        return self._gem_text(job, it, [(lab, fp, None) for lab, fp in refs])

    async def _gi_make(self, page, job, it, refs, text):
        """one picture with the image model -> (bytes, info) or RuntimeError / GapLimit"""
        model = self.gi_model()
        await self._gi_open_model(page, model, IMG_TAB)
        self._gi_urls = []; self._gi_new_coll()
        before = {x['src'] for x in await self._gi_imgs(page)}
        base = await self._gi_lines(page)
        await self._gi_send(page, text)
        it['status'] = 'waiting'; info = {'model': model}
        # GapGPT first shows its own reading of the prompt (or, sometimes, the picture straight away). Patient: it can take minutes.
        t0 = time.time(); card = None; direct = None; limit = float(self.cfg.get('gapimg_read_timeout') or 300)
        while time.time() - t0 < limit and not self._stop:
            await asyncio.sleep(2.5); self._gi_touch()
            c = await self._gi_mark(page, 'card_ui')
            if c.get('ok') and c.get('ta'):
                await asyncio.sleep(2)
                card = await self._gi_mark(page, 'card_ui'); break
            new = [x for x in await self._gi_imgs(page) if x['src'] and x['src'] not in before and max(x['nw'], x['nh']) >= 400 and x['w'] >= 150 and x['done']]
            if new and time.time() - t0 > 10 and not await self._gi_busy(page, ''):
                direct = max(new, key=lambda x: x['w'] * x['h']); break
            fresh = await self._gi_fresh(page, base, [text])
            if LIMIT_RX.search(fresh):
                raise GapLimit('LIMIT: ' + fresh[-160:])
            if ERR_RX.search(fresh) and not await self._gi_busy(page, fresh):
                raise RuntimeError('GAPERR: ' + fresh[-160:].strip())
        if self._stop:
            raise asyncio.CancelledError()
        if card is None and direct is None:
            self._gi_last_url = page.url
            raise RuntimeError('NO_ANSWER: GapGPT did not show the «تولید تصویر» box in %d s' % limit)
        if card is not None:
            interp = card.get('val', '')
            flags = parse_flags(interp)
            final = compose(text, flags, job['aspect'], str(self.cfg.get('gapimg_flags') or ''))
            info.update(flags=flags, interp_len=len(interp))
            self._gi_note('reading', label=it['label'], flags=flags, interp=interp[:300], refadd=card.get('refadd'), file=card.get('file'))
            if refs:
                n0 = int(card.get('refimgs') or 0)
                if n0 < len(refs):
                    ok = await self._gi_upload(page, 'card_ui', [fp for _, fp in refs])
                    if ok:
                        await self._gi_wait(lambda: self._gi_refs_in(page, n0 + len(refs)), 40, 1.5)
                        await asyncio.sleep(2)
                    else:
                        it['ref_err'] = 'GapGPT جای «تصاویر مرجع» را نشان نداد؛ بدون مرجع ساخته شد'
                        self.log('gapgpt: shot %s: the reference box did not take the sheets' % it['label'])
            c = await self._gi_mark(page, 'card_ui')
            if not c.get('ta'):
                raise RuntimeError('UI: the reading box disappeared')
            if not await self._gi_type(page.locator('[data-tgi=ta]').first, final):
                raise RuntimeError('GAP_INPUT_MISMATCH: the image editor did not retain the complete prompt; image was not submitted')
            await asyncio.sleep(0.8)
            before = {x['src'] for x in await self._gi_imgs(page)}
            base = await self._gi_lines(page)
            c = await self._gi_mark(page, 'card_ui')
            if not c.get('ok') or not await self._gi_click(page, '[data-tgi=go]'):
                raise RuntimeError('UI: «تولید تصویر» could not be pressed')
            it['sent_txt'] = final[:200]
            self.log('gapgpt: shot %s: «تولید تصویر» with the original prompt (%d chars, %s)' % (it['label'], len(final), ' '.join('--%s %s' % kv for kv in parse_flags(final).items())))
            direct = await self._gi_wait_result(page, before, [text, final, interp], base)
        data, how = await self._gi_download(page, direct)
        info.update(how=how)
        return data, info

    async def _gi_refs_in(self, page, n):
        c = await self._gi_mark(page, 'card_ui')
        return int(c.get('refimgs') or 0) >= n

    async def _gi_wait_result(self, page, before, skip, base=None, idle_giveup=None):
        """patient: GapGPT's image models often need several minutes. Waits while anything still says it is working,
        takes a picture only when it is fully loaded and unchanged for a while, and never gives up early on old page text."""
        limit = float(self.cfg.get('gapimg_timeout') or 900)
        base = base if base is not None else await self._gi_lines(page)
        t0 = time.time(); cand = None; since = 0.0; last_busy = time.time(); said = 0
        while time.time() - t0 < limit and not self._stop:
            await asyncio.sleep(3); self._gi_touch()
            fresh = await self._gi_fresh(page, base, skip)
            busy = await self._gi_busy(page, fresh)
            if busy:
                last_busy = time.time()
            new = [x for x in await self._gi_imgs(page) if x['src'] and x['src'] not in before and max(x['nw'], x['nh']) >= 400 and x['w'] >= 150 and x['done']]
            if new:
                best = max(new, key=lambda x: x['w'] * x['h'])
                if cand and best['src'] == cand['src'] and best['nw'] == cand['nw']:
                    if time.time() - since >= 6 and not busy:
                        return best
                else:
                    cand, since = best, time.time()
                continue
            if LIMIT_RX.search(fresh):
                raise GapLimit('LIMIT: ' + fresh[-160:])
            if ERR_RX.search(fresh) and not busy:
                raise RuntimeError('GAPERR: ' + fresh[-160:].strip())
            if idle_giveup and time.time() - last_busy > idle_giveup:
                raise RuntimeError('NO_IMAGE')
            if time.time() - t0 > 60 * (said + 1):
                said += 1
                self.log('gapgpt: still waiting for the picture (%d min)%s' % (said, ' - the site says it is working' if busy else ''))
        if self._stop:
            raise asyncio.CancelledError()
        self._gi_last_url = page.url
        raise RuntimeError('TIMEOUT')

    async def _gi_rescue(self, page, it):
        """a chat that was still working when we stopped waiting: look again, the picture is often there by now"""
        url = it.pop('gi_chat', '')
        if not url:
            return None
        try:
            await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            await self._gi_wait(lambda: self._gi_state_ok(page), 25)
            await asyncio.sleep(5)
            img = await self._gi_wait_result(page, set(), [it.get('prompt', '')], set(), idle_giveup=45)
            data, how = await self._gi_download(page, img)
            self.log('gapgpt: shot %s: the picture of the earlier chat was there - taken, nothing sent again' % it['label'])
            return data, {'model': self.gi_model(), 'how': how, 'rescued': True}
        except (GapLimit, asyncio.CancelledError):
            raise
        except Exception as e:
            self.log('gapgpt: shot %s: earlier chat had no picture (%s)' % (it['label'], str(e)[:80]))
            return None

    async def _gi_fetch(self, page, url):
        if not url:
            return None
        try:
            r = await page.evaluate(FETCH_JS, url)
            if r.get('st') == 200 and r.get('b64'):
                return base64.b64decode(r['b64'])
        except Exception:
            pass
        if url.startswith(('blob:', 'data:')):
            return None
        try:                                   # a CDN without CORS: the browser context's own request (same cookies)
            resp = await page.context.request.get(url, timeout=60000)
            if resp.ok:
                return await resp.body()
        except Exception:
            pass
        try:
            def get():
                ph = {} if self.cfg.get('gap_route', 'direct') != 'system' else None
                op = urllib.request.build_opener(urllib.request.ProxyHandler(ph)) if ph is not None else urllib.request.build_opener()
                with op.open(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as f:
                    return f.read()
            return await asyncio.get_running_loop().run_in_executor(None, get)
        except Exception:
            return None

    async def _gi_download(self, page, img):
        """the ORIGINAL file: the viewer's download button and every address of the picture; the biggest one wins"""
        got = []
        for u in dict.fromkeys([img.get('big') or '', img.get('src') or ''] + list(self._gi_urls)[-6:]):
            if not u:
                continue
            b = await self._gi_fetch(page, u)
            sz = img_dims(b) if b and len(b) > 3000 else None
            if sz:
                got.append((sz[0] * sz[1], 0, b, 'address'))
        if self.cfg.get('gapimg_viewer_dl', True) is not False:
            try:
                b = await self._gi_viewer_dl(page, img)
            except Exception as e:
                b = None; self.log('gapgpt: viewer download: %s' % str(e)[:100])
            sz = img_dims(b) if b and len(b) > 3000 else None
            if sz:
                got.append((sz[0] * sz[1], 1, b, 'download'))
        if not got:
            raise RuntimeError('DOWNLOAD: the picture could not be downloaded')
        got.sort(key=lambda x: (x[0], x[1], len(x[2])), reverse=True)
        self._gi_note('download', ways=[(g[3], g[0], len(g[2])) for g in got])
        self._gi_learn(download=got[0][3])
        return got[0][2], got[0][3]

    async def _gi_viewer_dl(self, page, img):
        try:
            await page.locator('[data-tgi-i="%s"]' % img['i']).first.click(timeout=5000)
        except Exception:
            return None
        await asyncio.sleep(1.5)
        v = await self._gi_wait(lambda: self._gi_viewer_ready(page), 8, 1)
        if not v:
            await page.keyboard.press('Escape'); return None
        tmp = tempfile.mkdtemp(prefix='tgi_')
        s = None; data = None
        try:
            try:
                s = await page.context.browser.new_browser_cdp_session()
                await s.send('Browser.setDownloadBehavior', {'behavior': 'allow', 'downloadPath': tmp, 'eventsEnabled': True})
            except Exception:
                s = None
            for k in range(min(4, int(v.get('n') or 0))):
                await self._gi_mark(page, 'viewer')
                if not await self._gi_click(page, '[data-tgi=dl%d]' % k):
                    continue
                await asyncio.sleep(1.2)
                m = await self._gi_mark(page, 'menu_best')           # a quality menu: the best size that is not paid extra
                if m.get('ok'):
                    self.log('gapgpt: download menu -> %s' % m.get('t'))
                    await self._gi_click(page)
                t1 = time.time()
                while time.time() - t1 < 40 and not self._stop:
                    data = await self._gi_dl_file(tmp)
                    if data or (not os.listdir(tmp) and time.time() - t1 > 7):   # nothing started: not the download button
                        break
                    await asyncio.sleep(1)
                if data:
                    break
        finally:
            if s is not None:
                try:
                    await s.send('Browser.setDownloadBehavior', {'behavior': 'default'})
                    await s.detach()
                except Exception:
                    pass
            shutil.rmtree(tmp, ignore_errors=True)
            await self._gi_close_viewer(page)
        return data

    async def _gi_viewer_ready(self, page):
        v = await self._gi_mark(page, 'viewer')
        return v if v.get('ok') and v.get('n') else None

    async def _gi_dl_file(self, tmp):
        fs = [f for f in os.listdir(tmp) if not f.endswith(('.crdownload', '.tmp'))]
        for f in fs:
            p = os.path.join(tmp, f)
            n1 = os.path.getsize(p); await asyncio.sleep(0.6)
            if n1 > 3000 and os.path.getsize(p) == n1:
                return open(p, 'rb').read()
        return None

    async def _gi_close_viewer(self, page):
        try:
            v = await self._gi_mark(page, 'viewer')
            if v.get('ok'):
                if not await self._gi_click(page, '[data-tgi=close]'):
                    await page.keyboard.press('Escape')
        except Exception:
            pass

    # ---------------------------------------------------------------- saving + review
    def _gi_save(self, job, it, data, have):
        ext = 'png' if data[:8] == b'\x89PNG\r\n\x1a\n' else 'webp' if data[:4] == b'RIFF' else 'jpg'
        used = {f.rsplit('.', 1)[0][-1] for f in list(have) + list(it.get('late_files') or [])}
        letter = next(c for c in 'abcdefghijklmnopqrstuvwxyz' if c not in used)
        lab = str(it['label'])
        name = f"{it['name']}_{lab[1:].zfill(2)}{letter}.{ext}" if it.get('kind') == 'green' else f"shot_{lab.zfill(2)}{letter}.{ext}"
        os.makedirs(job['out'], exist_ok=True)
        with open(os.path.join(job['out'], name), 'wb') as f:
            f.write(data)
        return name

    def _gi_local(self, job, it, path):
        """free checks -> (hard_fail, issues_fa, info). A small aspect drift is cropped, a wrong shape is a redo."""
        issues = []; hard = False; info = {}
        try:
            from PIL import Image, ImageStat
            im = Image.open(path); im.load()
            w, h = im.size; info['size'] = [w, h]
            a, b = (9, 16) if job['aspect'] == '9:16' else (16, 9)
            off = abs((w / h) / (a / b) - 1)
            if off > 0.15:
                hard = True; issues.append('شکل عکس %dx%d است، نه %s' % (w, h, job['aspect']))
            elif off > 0.03:
                self._gi_crop(path, a / b)
            g = im.convert('L').resize((64, 64))
            if ImageStat.Stat(g).stddev[0] < 4:
                hard = True; issues.append('عکس تقریباً خالی است')
            if min(w, h) < 500:
                issues.append('اندازه‌ی عکس کوچک است (%dx%d)' % (w, h))
            if it.get('kind') == 'green':
                rgb = SCREEN_RGB.get(it.get('screen') or 'green', SCREEN_RGB['green'])
                sm = im.convert('RGB').resize((120, int(120 * h / w) or 1))
                W2, H2 = sm.size; px = sm.load(); n = ok = 0
                for x in range(W2):
                    for y in list(range(0, 4)) + list(range(H2 - 4, H2)):
                        n += 1; ok += sum(abs(px[x, y][i] - rgb[i]) for i in range(3)) < 150
                for y in range(H2):
                    for x in list(range(0, 4)) + list(range(W2 - 4, W2)):
                        n += 1; ok += sum(abs(px[x, y][i] - rgb[i]) for i in range(3)) < 150
                info['screen_edge'] = round(ok / max(1, n), 2)
                if ok / max(1, n) < 0.55:
                    hard = True; issues.append('پرده‌ی %s دور عکس یکدست نیست' % (it.get('screen') or 'green'))
        except Exception as e:
            issues.append('عکس خوانده نشد: %s' % str(e)[:60]); hard = True
        return hard, issues, info

    def _gi_crop(self, path, ratio):
        try:
            from PIL import Image
            im = Image.open(path); im.load(); w, h = im.size
            if w / h > ratio:
                cw, ch = int(h * ratio), h
            else:
                cw, ch = w, int(w / ratio)
            x, y = (w - cw) // 2, (h - ch) // 2
            out = im.crop((x, y, x + cw, y + ch))
            if path.lower().endswith('.png'):
                out.save(path)
            else:
                out.convert('RGB').save(path, quality=95)
            self.log('gapgpt: %dx%d cropped to %dx%d' % (w, h, cw, ch))
        except Exception as e:
            self.log('gapgpt crop: %s' % str(e)[:80])

    def _gi_small(self, path, w=1024):
        """a light JPEG copy for the review upload"""
        try:
            from PIL import Image
            im = Image.open(path).convert('RGB')
            if im.size[0] > w:
                im = im.resize((w, int(im.size[1] * w / im.size[0])))
            fd, p = tempfile.mkstemp(prefix='tgi_rv_', suffix='.jpg'); os.close(fd)
            im.save(p, quality=88)
            return p
        except Exception:
            return path

    def _gi_score(self, v, green):
        def n(k):
            try:
                return max(0.0, min(10.0, float(v.get(k))))
            except Exception:
                return None
        m, p, c, s = n('match'), n('prompt'), n('clean'), n('screen')
        if p is None and m is None:
            return None
        p = p if p is not None else m; m = m if m is not None else p; c = c if c is not None else p
        tot = round(m * 0.45 + p * 0.3 + c * 0.25, 1)
        if green and s is not None:
            tot = min(tot, s)
        return {'score': tot, 'match': m, 'prompt': p, 'clean': c, 'screen': s}

    async def _gi_ask_review(self, page, job, it, path, refs):
        """the AI look, in a GapGPT chat of the same Chrome (works without a VPN)"""
        model = str(self.cfg.get('gapimg_review_model', GI_REVIEW_MODELS[0]) or '').strip()
        if not model:
            return None
        await self._gi_open_model(page, model, CHAT_TAB)
        files = [self._gi_small(path)] + [self._gi_small(fp, 768) for _, fp in refs[:3]]
        try:
            n0 = int((await self._gi_mark(page, 'plus')).get('att') or 0)
            if not await self._gi_upload(page, 'plus', files):
                raise RuntimeError('REVIEW: the picture could not be attached')
            await self._gi_wait(lambda: self._gi_att(page, n0 + len(files)), 30, 1.5)
            await asyncio.sleep(2.5)
        finally:
            for f in files:
                if f != path and os.path.basename(f).startswith('tgi_rv_'):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
        try:
            from .shot_assets import asset_role, judge_rules
        except ImportError:
            from shot_assets import asset_role, judge_rules
        role = asset_role(it)
        names = ['the character sheet' if lab == '00' else 'the environment sheet %s' % lab for lab, _ in refs[:3]]
        green = it.get('kind') == 'green'
        q = REVIEW_PROMPT.format(
            refs_note=(' Then come %d REFERENCE image(s): %s.' % (len(names), ', '.join(names))) if names else ' There are no reference images.',
            prompt=re.sub(r'\s+', ' ', it.get('prompt', ''))[:1600],
            face=('; where specified, the lead has a plain photorealistic face for later animation' if role == 'cutout' or it['label'] == '00' else ''),
            screen=('the whole background is ONE flat uniform %s chroma screen, no floor, no shadow, no scenery' % (it.get('screen') or 'green')) if green else 'give 10 (no chroma screen needed)')
        self._gi_new_coll()
        await self._gi_send(page, q + '\nRole rules override generic scoring: ' + judge_rules(role))
        t0 = time.time(); last = None; since = 0.0
        while time.time() - t0 < float(self.cfg.get('gapimg_review_timeout') or 300) and not self._stop:
            await asyncio.sleep(2); self._gi_touch()
            err = self._gi_coll_err()
            body = await self._gi_mark(page, 'body')
            ms = re.findall(r'\{[^{}]*"match"\s*:\s*\d+[^{}]*\}', body if isinstance(body, str) else '')
            if ms:
                if ms[-1] == last and time.time() - since >= 3:
                    try:
                        return json.loads(ms[-1])
                    except ValueError:
                        v = {k: x for k, x in re.findall(r'"(match|prompt|clean|screen)"\s*:\s*(\d+)', ms[-1])}
                        v['redo'] = bool(re.search(r'"redo"\s*:\s*true', ms[-1]))
                        return v
                if ms[-1] != last:
                    last, since = ms[-1], time.time()
            elif err:
                raise RuntimeError('REVIEW: ' + err)
        raise RuntimeError('REVIEW: no answer')

    async def _gi_att(self, page, n):
        r = await self._gi_mark(page, 'plus')
        return int(r.get('att') or 0) >= n

    async def _gi_review(self, page, job, it, path, refs):
        """-> {'score', 'redo', 'issue_fa', 'by', ...}"""
        hard, issues, info = self._gi_local(job, it, path)
        if hard:
            return {'score': 0, 'redo': True, 'issue_fa': '؛ '.join(issues), 'by': 'local', **info}
        green = it.get('kind') == 'green'
        v = None; by = ''
        if getattr(self, '_gi_rv_dead', 0) < time.time():
            try:
                v = await self._gi_ask_review(page, job, it, path, refs); by = 'gapgpt'
            except GapLimit:
                raise
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.log('gapgpt review: %s' % str(e)[:140])
                if 'upload' in str(e).lower() or 'attached' in str(e):
                    self._gi_rv_dead = time.time() + 1800     # this model takes no pictures: don't try every shot
            finally:
                await self._gi_delete_chats()
        if v is None and callable(getattr(self, 'img_review', None)):
            try:
                v = await asyncio.get_running_loop().run_in_executor(None, self.img_review, it.get('prompt', ''), [fp for _, fp in refs[:3]], path, it.get('screen') if green else '')
                by = 'gemini'
            except Exception as e:
                self.log('gemini review: %s' % str(e)[:120])
        sc = self._gi_score(v, green) if isinstance(v, dict) else None
        if not sc:
            return {'score': None, 'redo': False, 'issue_fa': '؛ '.join(issues) or 'بررسی هوش مصنوعی در دسترس نبود (فقط بررسی ساده انجام شد)', 'by': 'local', **info}
        min_s = float(self.cfg.get('gapimg_min_score') or 5)
        redo = bool(v.get('redo') is True or str(v.get('redo')).lower() == 'true') or sc['score'] < min_s
        return {**sc, 'redo': redo, 'issue_fa': str(v.get('issue_fa') or '')[:160] or '؛ '.join(issues), 'by': by, **info}

    # ---------------------------------------------------------------- one item
    async def _gi_one(self, page, job, it):
        it.update(status='typing', tab='G', err='', engine='gapgpt')
        it['gtries'] = it.get('gtries', 0) + 1
        refs = self._ref_files(job, it)
        it['ref_used'] = [r[0] for r in refs]
        missing = set(it.get('required_refs') or []) - set(it['ref_used'])
        if missing:
            it.update(status='error', err='SHOT_REFERENCE_MISSING: ' + ', '.join(sorted(missing)))
            return
        it['ref_err'] = '' if refs or not it.get('refs') else 'برگه‌ی مرجع ساخته نشد؛ بدون مرجع ساخته شد'
        files = list(it.get('files') or []); base = len(files)
        review = self.cfg.get('gapimg_review', True) is not False
        tries = 1 + (max(0, min(3, int(self.cfg.get('gapimg_redo_max', 1) or 0))) if review else 0)
        text = self._gi_text(job, it, refs)
        qc = dict(it.get('qc') or {}) if it.get('redo_keep') else {}
        cands = list(qc.get('cands') or []); why = ''; last_bad = False
        for n in range(self._want(job, it)):
            for attempt in range(tries):
                if self._stop:
                    raise asyncio.CancelledError()
                got = await self._gi_rescue(page, it) if it.get('gi_chat') else None
                try:
                    data, info = got or await self._gi_make(page, job, it, refs, text)
                except (GapLimit, asyncio.CancelledError):
                    raise
                except RuntimeError as e:
                    why = str(e)
                    self.log('gapgpt: shot %s: %s' % (it['label'], why[:160]))
                    if why == 'LOGIN':
                        raise
                    if why.startswith(('TIMEOUT', 'NO_ANSWER')) and getattr(self, '_gi_last_url', ''):
                        it['gi_chat'] = self._gi_last_url       # still working there: keep the chat, look into it before sending again
                        self._gi_chats = []
                    else:
                        await self._gi_delete_chats()
                    if attempt + 1 < tries:
                        await asyncio.sleep(5); continue
                    break
                name = self._gi_save(job, it, data, files)
                files.append(name); it['files'] = list(files); it['gap_model'] = info.get('model')
                p = os.path.join(job['out'], name)
                self.log('gapgpt: shot %s -> %s (%s, %s)' % (it['label'], name, 'x'.join(map(str, img_dims(open(p, 'rb').read()) or (0, 0))), info.get('how')))
                await self._gi_delete_chats()
                if not review:
                    self._gi_local(job, it, p)        # only the free crop of a slightly wrong shape
                    break
                it['status'] = 'review'; self._save_jobs()
                v = await self._gi_review(page, job, it, p, refs)
                cands.append({'f': name, 'score': v.get('score') if v.get('score') is not None else '–', 'match': v.get('match'), 'prompt': v.get('prompt'),
                              'clean': v.get('clean'), 'issue_fa': v.get('issue_fa', ''), 'by': v.get('by')})
                last_bad = bool(v.get('redo'))
                self.log('gapgpt: review %s: %s %s%s' % (name, v.get('by'), v.get('score'), (' -> again: ' + v.get('issue_fa', '')[:80]) if last_bad and attempt + 1 < tries else ''))
                if not last_bad:
                    break
                it['status'] = 'typing'
        if it.get('late_files'):
            files += [f for f in it.pop('late_files') if f not in files]
        if review and cands:
            num = [c for c in cands if isinstance(c.get('score'), (int, float))]
            best = max(num, key=lambda c: c['score']) if num else None
            it['qc'] = {'cands': num, 'best': best['f'] if best else None, 'redo': bool(last_bad and (not best or best['score'] < float(self.cfg.get('gapimg_min_score') or 5))),
                        'refs': [r[0] for r in refs], 'at': time.time(), 'by': 'gapgpt', 'notes': [c for c in cands if c not in num]}
            if best and len(files) > 1 and not it.get('pick_manual') and best['f'] in files:
                it['pick'] = best['f']
        if len(files) > base:
            it.pop('redo_keep', None)
            it.update(status='done', files=files, err='')
        else:
            fa = {'TIMEOUT': 'GapGPT هنوز در حال ساخت بود (گفت‌وگو نگه داشته شد؛ «🔁 دوباره برای خطاها» اول همان را نگاه می‌کند)', 'NO_ANSWER': 'GapGPT به پرامپت جواب نداد',
                  'DOWNLOAD': 'عکس ساخته شد ولی دانلود نشد', 'MODEL': 'مدل تصویر در فهرست مدل‌های GapGPT پیدا نشد', 'GAPERR': 'GapGPT خطا داد'}
            key = next((x for x in fa if why.startswith(x)), None)
            it.update(status='error', err='🟣 ' + (fa[key] + ((': ' + why.split(':', 1)[1].strip()[:120]) if ':' in why else '') if key else 'GapGPT عکس نساخت: ' + why[:180]))
        self._save_jobs()

    # ---------------------------------------------------------------- phase
    def _gi_launch(self):
        gw = self.gapweb
        want = bool(self.cfg.get('gapimg_visible')) or (gw.st.get('visible', False) and gw.alive())
        gw._launch(want)

    async def _gi_phase(self, job, only=None):
        """make the given items (default: every image item that is not done) with GapGPT, one after another"""
        from playwright.async_api import async_playwright
        gw = getattr(self, 'gapweb', None)
        for it in job['items']:
            if it.get('kind') == 'loop' and it['status'] != 'done':
                it.update(status='manual', err='', engine='manual')     # videos are made by hand in Flow (🎬 list)
        todo = [it for it in job['items'] if it['status'] != 'done' and it.get('kind') != 'loop' and (only is None or it in only)]
        if not todo:
            return
        if gw is None or not gw.playwright_ok():
            for it in todo:
                it.update(status='error', err='🟣 Chrome ربات GapGPT آماده نیست (Playwright)')
            return
        for it in todo:
            it.update(status='queued', err='', tab=None, engine='gapgpt')
        self._gi_chats, self._gi_urls, self._gi_shapes, self._gi_coll = [], [], [], None
        self._set('running', '🟣 باز کردن Chrome ربات GapGPT…')
        try:
            await asyncio.get_running_loop().run_in_executor(None, self._gi_launch)
        except Exception as e:
            for it in todo:
                it.update(status='error', err='🟣 Chrome ربات GapGPT باز نشد: %s' % str(e)[:80])
            self._set('error', 'Chrome پیدا نشد / باز نشد.'); return
        if not gw.has_profile():
            try:
                gw.login()
            except Exception:
                pass

            async def logged():
                return gw.has_profile()
            await self._wait_continue('need_login', '🟣 در پنجره‌ی Chrome ربات با شماره‌ات و کد پیامکی وارد GapGPT شو؛ بعد از ورود ربات خودش ادامه می‌دهد (یا «▶️ ادامه» را بزن).', poll=logged)
        self._gi_touch()
        n_all = len(todo); k = 0
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp('http://127.0.0.1:%d' % gw.port)
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = await ctx.new_page()
            self._gi_hook(page)
            try:
                s = await ctx.new_cdp_session(page)
                await s.send('Emulation.setFocusEmulationEnabled', {'enabled': True})   # a hidden window still renders the chat
                await s.send('Page.setWebLifecycleState', {'state': 'active'})
            except Exception:
                pass
            try:
                order = sorted(todo, key=lambda x: (
                               {'shot_look': 2, 'green_pose': 4}.get(x.get('name'), {'ref': 0, 'shot': 1, 'green': 3}.get(x.get('kind'), 5)),
                               bool(x.get('bg_from'))))
                for it in order:
                    if self._stop:
                        break
                    if it.get('bg_from') or it['status'] == 'done':    # 1.5.10: cut from its place's master plate, not sent
                        self._derive_shared(job)
                        if it['status'] == 'done':
                            continue
                    if it.get('kind') != 'ref' and job.get('pick_pause') and not job.get('picked') and any(x.get('kind') == 'ref' and x.get('files') for x in job['items']):
                        job['picking'] = True
                        await self._wait_continue('paused', '⭐ برگه‌های مرجع ساخته شدند. در Trilomo روی بهترین عکس هر برگه کلیک کن، بعد «▶️ ادامه» را بزن.', join=True)
                        job['picked'] = True; job['picking'] = False
                    if it.get('name') == 'green_edit' and not any((next((x for x in job['items'] if x['label'] == r), {}) or {}).get('files') for r in it.get('refs') or []):
                        it.update(status='error', err='خود شات تصویر ندارد؛ نسخه‌ی سبزِ ویرایشی ساخته نشد'); continue
                    k += 1
                    self._set('running', '🟣 GapGPT · %s · عکس %d از %d (%s)…' % (self.gi_model(), k, n_all, it['label']))
                    try:
                        await self._gi_one(page, job, it)
                    except RuntimeError as e:
                        if str(e) != 'LOGIN':
                            raise
                        try:
                            gw.login()
                        except Exception:
                            pass

                        async def logged2():
                            return gw.has_profile() and await self._gi_state_ok(page) == 'ok'
                        await self._wait_continue('need_login', '🟣 ورود GapGPT در Chrome ربات تمام شده؛ دوباره وارد شو، بعد «▶️ ادامه».', poll=logged2)
                        await self._gi_one(page, job, it)
                    await asyncio.sleep(float(self.cfg.get('gapimg_pause') or 3))
            except GapLimit as e:
                self.log('gapgpt: %s' % str(e)[:200])
                for it in todo:
                    if it['status'] not in ('done',):
                        it.update(status='error', err='🟣 سهمیه‌ی پیام GapGPT فعلاً تمام شده؛ بعداً «🔁 دوباره برای خطاها» را بزن')
            finally:
                for it in todo:
                    if it['status'] in ('queued', 'typing', 'waiting', 'review'):
                        it.update(status='error', err='🟣 ' + ('متوقف شد' if self._stop else 'ساخته نشد'))
                try:
                    await self._gi_delete_chats()
                except Exception:
                    pass
                try:
                    with open(os.path.join(self.xray_dir(), 'gapimg_frames.json'), 'w', encoding='utf-8') as f:
                        json.dump(self._gi_shapes, f, ensure_ascii=False, indent=0)
                except Exception:
                    pass
                if not self.cfg.get('flow_keep_tabs'):
                    try:
                        await page.close()
                    except Exception:
                        pass
                try:
                    await browser.close()          # over CDP this only disconnects; the robot Chrome stays for the writing tasks
                except Exception:
                    pass
                self._save_jobs()
