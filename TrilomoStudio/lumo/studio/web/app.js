/* Trilomo Lumo studio (1.11.0) - the window. Talks to the Python server (/api/...), which talks to the After Effects panel. */
(function () {
  'use strict';
  const C = window.MSC, RL = window.MSRelight;
  const $ = s => document.querySelector(s);
  function h(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    if (attrs) for (const k in attrs) {
      const v = attrs[k]; if (v === null || v === undefined || v === false) continue;
      if (k === 'class') e.className = v; else if (k === 'style') e.style.cssText = v;
      else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'html') e.innerHTML = v;
      else if (k === 'value') e.value = v; else if (k === 'checked') e.checked = !!v; else e.setAttribute(k, v === true ? '' : v);
    }
    for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
    return e;
  }
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const now = () => performance.now();
  const fa = s => String(s).replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]);
  function tc(t) { t = Math.max(0, t || 0); const m = Math.floor(t / 60), s = t - m * 60; return String(m).padStart(2, '0') + ':' + s.toFixed(2).padStart(5, '0'); }
  function parseTime(str) {
    const s = String(str).replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[,٫]/g, '.').replace(/[^0-9:.]/g, '');
    const parts = s.split(':'); if (!s || parts[parts.length - 1] === '') return null;
    let t = 0; for (const p of parts) { const v = parseFloat(p || '0'); if (isNaN(v)) return null; t = t * 60 + v; }
    return Math.round(t * 100) / 100;
  }
  const PREF = (() => { try { return JSON.parse(localStorage.getItem('ms_prefs') || '{}'); } catch (e) { return {}; } })();
  const pref = (k, d) => (PREF[k] === undefined ? d : PREF[k]);
  const setPref = (k, v) => { PREF[k] = v; try { localStorage.setItem('ms_prefs', JSON.stringify(PREF)); } catch (e) {} };

  // ------------------------------------------------------------------ Persian texts (names / codes stay English)
  const FA_ERR = {
    noae: 'افترافکت وصل نیست — پنل Trilomo Lumo را در افتر باز نگه دارید (داک‌شده هم کافی است).',
    nomascot: 'در کامپ فعال افتر هنوز لومو نیست (یا کامپ دیگری باز است).',
    nobg: 'زیر لومو در این لحظه لایه‌ی پس‌زمینه‌ای (تصویر / ویدیو) نیست.',
    nocomp: 'در افترافکت یک کامپ را باز کنید.', novoice: 'لایه‌ی صدای گوینده پیدا نشد.',
    notool: 'پوشه‌ی لومو در پنل افتر انتخاب نشده (Trilomo › تنظیمات › لومو › نصب پنل افتر).', busy: 'افتر هنوز مشغول ساخت قبلی است.',
    timeout: 'افتر هنوز مشغول است… (کار انجام می‌شود)', nocontrol: 'این کنترل روی لایه MASCOT نیست — یک بار «به‌روزرسانی» بزنید.',
    nomarker: 'آن مارکر پیدا نشد (شاید در افتر جابه‌جا شده).', badvalue: 'مقدار نامعتبر.', noframe: 'این نسخه‌ی افتر فریم نمی‌دهد.',
    nodata: 'هنوز داده‌ای ساخته نشده — اول «ساخت لومو».', nosolver: 'ریگ نور پیدا نشد — یک بار به‌روزرسانی کنید.',
    net: 'ارتباط با برنامه قطع شد.', aebusy: 'افتر مدتی مشغول بود و دستور را برنداشت — دوباره امتحان کنید.', nofile: 'فایل ماسک پیدا نشد.', nopanel: 'پنل Trilomo Lumo در افتر بسته شده — از منوی Window ← Trilomo Lumo.jsx دوباره بازش کنید (داک‌شده کافی است).', unknown: 'پنل افتر این دستور را نمی‌شناسد — Trilomo › تنظیمات › لومو › «نصب پنل افتر» را بزنید و افتر را دوباره باز کنید.'
  };
  const errMsg = r => (FA_ERR[r.err] || 'خطا') + (r.err && !FA_ERR[r.err] || r.err === 'error' ? ' — ' + (r.msg || r.err) : '');
  const FA_MOOD = { 'Happy explaining': 'توضیح شاد', 'Friendly hello': 'سلام دوستانه', 'Look at this!': 'اینو ببین!', 'You! (to camera)': 'تو! (به دوربین)',
    'Thinking...': 'در فکر…', 'Proud / smug': 'مغرور', 'Shocked': 'شوکه', 'Scared': 'ترسیده', 'Angry': 'عصبانی', 'Sad / crying': 'غمگین / گریه',
    'Facepalm': 'دست به پیشانی', 'Awkward': 'معذب', 'No idea': 'نمی‌دونم!', 'Thumbs up': 'لایک', 'Sleepy': 'خواب‌آلود', 'Gigachad': 'گیگاچد',
    'Back to automatic': 'برگشت به خودکار' };
  const FA_SPEC = { grossup: 'نمای نزدیک چندش', eyepop: 'چشم‌های بیرون‌زده + فک افتاده', rage: 'خشم (قرمز + بخار)', melt: 'ذوب شدن',
    squash: 'له شدن زیر سندان', hearts: 'چشم‌های قلبی', crack: 'ترک خوردن مثل چینی', soul: 'خروج روح از بدن' };
  const FA_LIGHT = { 'Relight Amount %': 'میزان نورپردازی', 'Light Intensity %': 'شدت نور', 'Skin Shine %': 'براقی پوسته', 'Roughness %': 'زبری',
    'Wet Gloss %': 'براقی خیس', 'Rim Light %': 'نور لبه', 'Shadow Depth %': 'عمق سایه', 'Light Color Strength %': 'رنگ نور ویدیو',
    'Light Height %': 'ارتفاع نور', 'Light Smoothing (frames)': 'نرم‌کردن (فریم)', 'Scene Match %': 'هماهنگی با صحنه',
    'Manual Intensity %': 'شدت نور من', 'Auto <-> Manual %': 'ترکیب نور من', 'Breathing %': 'نفس کشیدن', 'Photo Grain %': 'دانه‌ی عکس', 'Depth Blur': 'تاری عمق', 'Head Tilt': 'کج کردن سر', 'Tremble': 'لرزش',
    'ADV Cel Threshold %': 'آستانه‌ی سایه', 'ADV Cel Softness %': 'نرمی مرز سایه', 'ADV AO Strength %': 'سایه‌ی تماسی', 'ADV Highlight Size Min %': 'هایلایت حداقل',
    'ADV Highlight Size Max %': 'هایلایت حداکثر', 'ADV Highlight Softness %': 'نرمی هایلایت', 'ADV Highlight White %': 'سفیدی هایلایت',
    'ADV Shadow Tint %': 'رنگ سایه', 'ADV Shadow Floor %': 'کف سایه', 'ADV Rim Width %': 'پهنای لبه' };
  const FA_PRESET = { Natural: 'طبیعی', Dramatic: 'دراماتیک', Soft: 'نرم', Flat: 'تخت (بدون نور)' };
  const FA_SPEED = ['عادی', 'فوری (پرش)', 'سریع (۰٫۱۲ ث)', 'آرام (۰٫۵ ث)', 'خیلی آرام (۰٫۹ ث)'];
  const FA_VIEW = ['خودکار', '۳/۴ (معمولی)', 'سمت دیگر (آینه)', 'روبه‌رو', 'پشت'];
  const FAV = ['excited', 'proud', 'beaming', 'curious', 'confused', 'nervous', 'shocked', 'thinking', 'normal', 'kawaii', 'adoring'];   // Trilomo 1.3.5: his character first
  const LANE_OF = { face: 'face', eyes: 'face', str: 'face', trans: 'face', look: 'face', pose: 'hand', handL: 'hand', handR: 'hand', gloveL: 'hand',
    gloveR: 'hand', rigL: 'hand', rigR: 'hand', elbowL: 'hand', wristL: 'hand', elbowR: 'hand', wristR: 'hand', mset: 'mouth', mouth: 'mouth', emph: 'mouth', view: 'mom' };
  const LCOL = { face: '#ff74b4', hand: '#59bfff', mouth: '#74e07a', mom: '#b98cff', light: '#ffd84a', rig: '#ff9a26', pres: '#ffa64d' };
  // 1.9: presence (when Lumo is on screen) + speakers
  const PRES_KINDS = [['slide', 'لغزیدن از کنار'], ['peek', 'سرک کشیدن'], ['jump', 'پریدن به داخل'], ['depth', 'از عمق'], ['rise', 'بالا آمدن'], ['pop', 'پاپ'], ['fade', 'محو'], ['cut', 'قطع'], ['roll', 'غلت (توپ)'], ['drop', 'افتادن از بالا'], ['poof', 'پوف (دود)']];
  const PRES_DU = k => k === 'peek' ? 0.9 : k === 'roll' ? 1.1 : k === 'drop' ? 0.7 : k === 'poof' ? 0.6 : (k === 'jump' || k === 'depth' ? 0.5 : 0.3);
  const SPK_COL = s => /lumo/i.test(s) ? '#ff8a3d' : 'hsl(' + ((String(s).split('').reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 7) + 180) % 360) + ',35%,55%)';
  const IS_SHOW = c => /^\s*show\b/.test(c), IS_PIN = c => /^\s*pin=/.test(c);
  const THUMB = {
    face: n => '/ui/face_' + n + '.png', eyes: n => '/ui/eyes_' + n + '.png', pose: n => '/ui/pose_' + n + '.png', handL: n => '/ui/sideL_' + n + '.png',
    handR: n => '/ui/sideR_' + n + '.png', gloveL: n => '/ui/gloveL_' + n + '.png', gloveR: n => '/ui/gloveR_' + n + '.png', mset: n => '/ui/mset_' + n + '.png',
    mouth: n => '/ui/mouth_' + String(n).replace(':', '_') + '.png'
  };
  const AUTO_IMG = { eyes: '/ui/auto_e.png', gloveL: '/ui/auto_g.png', gloveR: '/ui/auto_g.png', mset: '/ui/auto_m.png', mouth: '/ui/auto_m.png' };
  const LIGHT_EFFS = ['Light Direction Offset', 'Manual Light Position', 'Manual Light Color', 'Manual Ambient Color', 'Light Mode']
    .concat(C.LIGHT_MAIN.map(x => x[0]), C.LIGHT_MAN.map(x => x[0]), C.CHAR_SL.map(x => x[0]), C.LIGHT_ADV.map(x => x[0]));

  // ------------------------------------------------------------------ state
  const S = {
    sv: -1, st: null, alive: false, server: true, comp: null, m: null, t: 0, playing: false, loop: false, dirty: true,
    dataStamp: null, dataDir: '', map: null, ui: null, heard: '', dur: 10, gen: 0, style: '',
    keysBy: {}, groups: {}, segs: { face: [], hand: [], mouth: [] }, loc: {}, locAt: {}, sel: null, clip: null,
    lastCompT: null, localAt: 0, voff: 0, jobWas: false, prep: null, aeFrames: new Map(), zoom: false, bgLast: {},
    passSize: pref('passSize', 512), bgW: pref('bgW', 960)
  };

  // ------------------------------------------------------------------ toasts / net
  function toast(msg, kind) {
    const t = h('div', { class: 'toast ' + (kind || '') }, msg); $('#toasts').append(t);
    setTimeout(() => t.remove(), kind === 'err' ? 6500 : 2600);
    while ($('#toasts').children.length > 4) $('#toasts').firstChild.remove();
  }
  async function api(path, opt) {
    const r = await fetch(path, opt);
    const ct = r.headers.get('Content-Type') || '';
    if (ct.indexOf('json') >= 0) return r.json();
    if (!r.ok) throw new Error(r.status + ' ' + (await r.text()).slice(0, 200));
    return r;
  }
  const Q = []; let qBusy = false;
  function cmd(op, args, opt) {
    opt = opt || {};
    return new Promise(res => {
      const c = Object.assign({ op }, args || {});
      if (opt.coalesce) { const i = Q.findIndex(x => x.coalesce === opt.coalesce); if (i >= 0) { Q[i].res({ ok: true, coalesced: true }); Q.splice(i, 1); } }
      Q.push({ c, res, quiet: opt.quiet, coalesce: opt.coalesce }); pump();
    });
  }
  async function pump() {
    if (qBusy) return; qBusy = true;
    while (Q.length) {
      const it = Q.shift(); let r;
      S.cmdNow = it.c.op; S.cmdAt = now(); S.qn = Q.length + 1; updateQ();
      try { r = await api('/api/cmd', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(it.c) }); }
      catch (e) { r = { ok: false, err: 'net', msg: e.message }; }
      if (!r.ok && !it.quiet) toast(errMsg(r), 'err');
      if (r.ok && !r.coalesced) histAdd(it.c);
      it.res(r);
    }
    qBusy = false; S.cmdNow = null; S.qn = 0; updateQ();
  }
  function updateQ() {           // "waiting for After Effects" chip (only when a command takes longer than a moment)
    const el = $('#qChip'); if (!el) return;
    const waitLong = S.cmdNow && now() - S.cmdAt > 700;
    el.classList.toggle('hide', !waitLong);
    if (waitLong) el.textContent = '⏳ منتظر افتر' + (S.qn > 1 ? ' (' + fa(S.qn) + ' دستور)' : '') + (S.ae === 'busy' ? ' — افتر در حال محاسبه است' : '');
  }
  setInterval(updateQ, 400);
  function needM() {
    if (S.ae === 'closed') { toast(FA_ERR.nopanel, 'err'); return false; }
    if (S.ae === 'off' || !S.st) { toast(FA_ERR.noae, 'err'); return false; }
    if (!S.m) { toast(FA_ERR.nomascot, 'err'); return false; }
    return true;
  }

  // ------------------------------------------------------------------ helpers on the state
  const fps = () => (S.comp && S.comp.fps) || 30;
  function snapFrame(t) { if (!S.m) return Math.round(t * 100) / 100; const f = fps(), st = S.m.start; return Math.max(0, Math.round((st + t) * f) / f - st); }
  function snapT(t, ev) {
    const mode = ev && ev.altKey ? 'off' : (ev && ev.shiftKey ? 'word' : $('#snap').value);
    if (mode === 'off') return Math.max(0, Math.round(t * 100) / 100);
    if (mode === 'word' && S.ui && S.ui.words) {
      let best = null, bd = 0.3;
      for (const w of S.ui.words) for (const x of [w[0], w[1]]) { const d = Math.abs(x - t); if (d < bd) { bd = d; best = x; } }
      if (best !== null) return Math.max(0, Math.round(best * 100) / 100);
    }
    return snapFrame(t);
  }
  function interpKeys(K, t) {
    if (!K || !K.length) return undefined;
    if (t <= K[0][0]) return K[0][1];
    for (let i = 0; i < K.length - 1; i++) if (t < K[i + 1][0]) {
      if (K[i][2]) return K[i][1];
      const u = (t - K[i][0]) / ((K[i + 1][0] - K[i][0]) || 1), a = K[i][1], b = K[i + 1][1];
      return Array.isArray(a) ? a.map((x, j) => x + (b[j] - x) * u) : (typeof a === 'number' ? a + (b - a) * u : a);
    }
    return K[K.length - 1][1];
  }
  function holdAt(list, t) { if (!list || !list.length) return undefined; let v = list[0][1]; for (const k of list) { if (k[0] <= t + 0.0005) v = k[1]; else break; } return v; }
  function ctlAt(t) {
    const m = S.m; if (!m) return {};
    const out = Object.assign({}, m.ctl || {});
    for (const n in (m.ck || {})) { const v = interpKeys(m.ck[n], t); if (v !== undefined) out[n] = v; }
    const tn = now();
    for (const n in S.loc) { if (tn - (S.locAt[n] || 0) < 2500) out[n] = S.loc[n]; else delete S.loc[n]; }
    return out;
  }
  function curVal(n, t) {         // pick control n at voice time t (dropdown index / number / point)
    const k = S.keysBy[n]; const v = holdAt(k, t === undefined ? S.t : t);
    if (v !== undefined) return v;
    return S.m && S.m.cur ? S.m.cur[n] : undefined;
  }
  function itemName(n, v) { const L = C.ITEMS[n]; if (!L || v === undefined || v === null) return null; const i = Math.round(v); return i <= 1 ? 'auto' : (L[i - 2] || '?'); }
  function frameOf(t) { const mp = S.map; if (!mp || !mp.n) return 0; return clamp(Math.floor(t * mp.fps + 0.001), 0, mp.n - 1); }
  function uiKeyAt(t) { const ks = S.ui && S.ui.keys; if (!ks || !ks.length) return null; let lo = 0, hi = ks.length - 1; if (t < ks[0][0]) return ks[0]; while (lo < hi) { const md = (lo + hi + 1) >> 1; if (ks[md][0] <= t) lo = md; else hi = md - 1; } return ks[lo]; }
  const cleanHand = v => String(v || '').replace(/^mix\|/, '').split('|').map(x => x.split('@')[0]).filter((x, i, a) => x && a.indexOf(x) === i).join(' + ');

  // ------------------------------------------------------------------ state polling
  async function poll() {
    for (;;) {
      try {
        const r = await api('/api/state?v=' + S.sv + '&wait=1');
        S.netFail = 0;
        if (!S.server) { S.server = true; toast('دوباره به برنامه وصل شد.', 'ok'); }
        S.alive = r.alive; S.prep = r.prep; S.srv = r.server;
        S.ae = r.ae || (r.alive ? 'ok' : 'off'); S.aeAge = r.age || 0; S.aeOp = r.op || '';
        if (S.ae === 'off') { if (!S.offSince) S.offSince = now(); } else S.offSince = 0;
        if (r.st) { S.sv = r.sv; onState(r.st); } else S.sv = r.sv;
        updateTop();
      } catch (e) {
        S.netFail = (S.netFail || 0) + 1;
        if (S.server && S.netFail >= 3) { S.server = false; updateTop(); }
        await sleep(S.netFail < 3 ? 300 : 1200);
      }
    }
  }
  function onState(st) {
    S.st = st; S.comp = st.comp || null;
    const m = st.m || null; S.m = m;
    if (m) {
      S.voff = ((m.voice && m.voice.start) || m.start) - m.start;
      // picks by control and grouped per lane (diamonds of the timeline)
      const by = {}; for (const k of m.keys || []) (by[k[1]] = by[k[1]] || []).push([k[0], k[2]]);
      for (const n in by) by[n].sort((a, b) => a[0] - b[0]);
      S.keysBy = by;
      const pend = new Set((m.pendL || []).map(p => (LANE_OF[p.n] || 'x') + '|' + Math.round(p.t * 100)));
      const G = { face: [], hand: [], mouth: [], mom: [], light: [] }, idx = {};
      const add = (lane, t, it) => { const key = lane + '|' + Math.round(t * 1000); let g = idx[key]; if (!g) { g = idx[key] = { lane, t, items: [], pending: pend.has(lane + '|' + Math.round(t * 100)) }; G[lane].push(g); } g.items.push(it); };
      for (const k of m.keys || []) { const lane = LANE_OF[k[1]]; if (lane) add(lane, k[0], { n: k[1], v: k[2] }); }
      for (const n in (m.ck || {})) if (LIGHT_EFFS.indexOf(n) >= 0) for (const k of m.ck[n]) add('light', k[0], { eff: n, v: k[1] });
      for (const l in G) G[l].sort((a, b) => a.t - b.t);
      S.groups = G;
      if (S.sel && S.sel.kind === 'key') { const gg = (G[S.sel.lane] || []).find(g => Math.abs(g.t - S.sel.t) < 0.0005); if (!gg) S.sel = null; else S.sel.g = gg; }
      if (m.stamp !== S.dataStamp || m.data !== S.dataDir) loadData();
      const audioF = (m.voice && m.voice.file) || '';
      if (audioF !== S.audioF) { S.audioF = audioF; audio.src = audioF ? '/api/audio?f=' + encodeURIComponent(audioF) : ''; }
      for (const n in S.loc) { const v = (m.ctl || {})[n]; if (v !== undefined && JSON.stringify(v) === JSON.stringify(S.loc[n])) delete S.loc[n]; }
    } else { S.keysBy = {}; S.groups = {}; }
    // follow the time cursor of After Effects (when this window is not driving it)
    if (S.comp && m) {
      const ct = S.comp.time;
      if (ct !== S.lastCompT) {
        S.lastCompT = ct;
        if (!S.playing && now() - S.localAt > 900 && pref('followAE', true)) setTimeLocal(ct - m.start, true);
      }
    }
    verBanner(st.v && st.v !== C.VERSION ? st.v : '', !!st.loader);      // 1.10.3: stays on screen (a toast was easy to miss)
    panelMsgs(st.msgs);
    if (st.job) S.jobWas = true; else if (S.jobWas) { S.jobWas = false; toast('ساخت / به‌روزرسانی تمام شد.', 'ok'); }
    $('#stMsg').textContent = st.say || '';
    $('#stAE').textContent = 'After Effects ' + (st.ae || '') + ' · پنل ' + (st.v || '?') + (st.proj ? ' · ' + st.proj.replace(/^.*[\\/]/, '') : '');
    refreshPanes(); TL.dirty = true; S.dirty = true;
  }
  async function loadData() {
    const m = S.m; if (!m) return;
    S.dataStamp = m.stamp; S.dataDir = m.data;
    try {
      const d = await api('/api/data');
      if (!d.ok) { S.map = null; S.ui = null; S.dirty = true; return; }
      const old = S.map;
      S.map = d.map; S.ui = d.ui; S.heard = d.heard || '';
      if (!old || !S.map || old.style !== S.map.style || (S.map.nc || 0) < (old.nc || 0)) { S.gen++; IMG.clear(); if (R) R.flush(); S.lastPasses = null; }
      S.dur = (S.ui && S.ui.duration) || (S.map && S.map.n / S.map.fps) || (m.voice && m.voice.dur) || 10;
      buildSegs(); if (!TL.fitted) { tlFit(); TL.fitted = true; }
      $('#tDur').textContent = '/ ' + tc(S.dur);
      if (S.comp && !S.playing) setTimeLocal(S.comp.time - m.start, true);
      if (pref('autoPrep', true) && (m.bg || []).some(b => b.kind === 'video')) startPrep(true);
      if (SCR.loadedFor !== m.data) loadScript();
    } catch (e) { console.warn(e); }
    TL.dirty = true; S.dirty = true;
  }
  function buildSegs() {
    const ks = (S.ui && S.ui.keys) || [], dur = S.dur, idx = { face: 5, hand: 8, mouth: 7 }, out = { face: [], hand: [], mouth: [] };
    for (const lane in idx) {
      let cur = null;
      for (const k of ks) {
        const v = lane === 'hand' ? cleanHand(k[idx[lane]]) : String(k[idx[lane]] || '');
        if (!cur || cur[2] !== v) { if (cur) cur[1] = k[0]; cur = [k[0], dur, v]; out[lane].push(cur); }
      }
    }
    S.segs = out;
  }

  // ------------------------------------------------------------------ header
  function updateTop() {
    const pA = $('#pAE'), pM = $('#pM');
    if (!S.server) { pA.className = 'pill bad'; pA.textContent = 'برنامه قطع است'; pM.textContent = '—'; pM.className = 'pill'; showMsg('<b>ارتباط با سرور برنامه قطع شد.</b><br>Trilomo را ببندید و دوباره باز کنید (یا دکمه Studio در پنل افتر).'); return; }
    const OPFA = { bake: 'پختن نور', build: 'شروع ساخت', frame: 'گرفتن فریم', style: 'تغییر سبک', preset: 'نور', set: 'اسلایدر', pick: 'انتخاب', look: 'حالت' };
    if (S.ae === 'busy' && S.st) {
      pA.className = 'pill warn'; pA.textContent = 'افتر مشغول است' + (S.aeOp ? ' (' + (OPFA[S.aeOp] || S.aeOp) + ')' : ' (در حال محاسبه)') + '…';
      pA.title = 'افتر چند ثانیه است جواب نداده چون مشغول محاسبه است (معمولاً نور زنده). دستورها منتظر می‌مانند و انجام می‌شوند.';
    } else if (S.ae === 'closed') {
      pA.className = 'pill bad'; pA.textContent = 'پنل افتر بسته است';
      showMsg('<b>پنل Trilomo Lumo در افتر بسته شده.</b><br>برنامه فقط از راه همین پنل با افتر حرف می‌زند. در افتر از منوی <code>Window › Trilomo Lumo.jsx</code> دوباره بازش کنید — داک‌شده یا پشت تب دیگر هم کافی است، فقط بسته (✕) نباشد.');
      return finishTop();
    } else if (S.ae === 'stuck') {
      pA.className = 'pill bad'; pA.textContent = 'پنل افتر جواب نمی‌دهد';
      showMsg('<b>پنل افتر ' + fa(Math.round(S.aeAge)) + ' ثانیه است جواب نداده.</b><br>• در افتر یک پنجره‌ی پیام باز نیست؟ (تا بسته نشود هیچ اسکریپتی اجرا نمی‌شود)<br>• پنل <code>Trilomo Lumo</code> باز است؟ ماوس را یک بار روی آن ببرید.<br>• اگر افتر در حال رندر یا پیش‌نمایش است، صبر کنید.');
      return finishTop();
    } else if (S.ae === 'off' && (!S.st || now() - S.offSince > 6000)) {
      pA.className = 'pill bad'; pA.textContent = 'افتر: وصل نیست';
      showMsg('<b>منتظر افترافکت…</b><br>افترافکت را باز کنید و پنل <code>Window › Trilomo Lumo.jsx</code> را باز نگه دارید (داک‌شده کافی است).<br><span class="dim">اگر پنل در منوی Window نیست: Trilomo › تنظیمات › لومو › «نصب پنل افتر».</span>');
      return finishTop();
    } else if (S.ae === 'off') {
      pA.className = 'pill warn'; pA.textContent = 'افتر: در حال اتصال دوباره…';
    } else if (!S.comp) {
      pA.className = 'pill warn'; pA.textContent = 'افتر وصل — کامپی باز نیست';
      showMsg('در افترافکت کامپی را که لومو در آن است باز کنید (روی آن دابل‌کلیک).');
    } else {
      pA.className = 'pill ok'; pA.textContent = 'افتر ✓  ' + S.comp.name;
      if (!S.m) showMsg('<b>در این کامپ هنوز لومو نیست.</b><br>صدای گوینده را در کامپ بگذارید و «ساخت لومو» را بزنید.<br><button id="ovBuild" class="primary">ساخت لومو</button>');
      else if (!S.map) showMsg(S.st && S.st.job ? 'در حال ساخت نقاشی‌ها… (نوار بالا)' : 'نقاشی‌های این لومو هنوز ساخته نشده‌اند — «به‌روزرسانی».');
      else showMsg('');
    }
    if (S.ae === 'ok') pA.title = 'وصل به پنل Trilomo Lumo در افترافکت';
    if (S.ae !== 'ok' && S.comp && S.m && S.map) showMsg('');
    finishTop();
  }
  function finishTop() {
    const pM = $('#pM');
    const m = S.m;
    pM.className = 'pill ' + (m ? 'ok' : (S.comp ? 'warn' : ''));
    pM.textContent = m ? 'لومو ✓  ' + (m.style === 'classic' ? 'Classic' : 'Photo') + (m.voice ? ' · ' + m.voice.name : '') : 'لومو: —';
    const pn = m ? (m.pend || 0) : 0, pb = $('#pendN');
    pb.textContent = fa(pn); pb.classList.toggle('hide', !pn);
    $('#cAuto').checked = !!(m && m.auto);
    $('#bBuild').classList.toggle('hide', !!m);
    const job = S.st && S.st.job;
    $('#job').classList.toggle('hide', !job);
    if (job) { $('#job .bar i').style.width = Math.round(job.p * 100) + '%'; $('#job .jl').textContent = (job.stopping ? 'stopping… ' : Math.round(job.p * 100) + '%  ') + job.sec + 's  ' + job.msg; }
    $('#ver').textContent = 'v' + C.VERSION;
  }
  // ---- 1.10.3: the panel in After Effects is another version than the tool folder = the update did not reach After Effects
  function verBanner(v, loader) {
    let b = $('#verBar');
    if (!v) { if (b) b.remove(); return; }
    if (b && b.dataset.v === v + loader) return;
    if (b) b.remove();
    b = h('div', { id: 'verBar' }, h('b', null, '⚠ پنل داخل افتر نسخه‌ی ' + v + ' است، ولی لومو در Trilomo ' + C.VERSION + ' — یعنی آپدیت به افتر نرسیده.'),
      h('span', null, loader ? ' افترافکت را کامل ببندید و دوباره باز کنید (پنل نسخه‌ی تازه را خودش از پوشه‌ی ابزار می‌خواند).'
        : ' Trilomo › تنظیمات › لومو › «نصب پنل افتر» را یک بار بزنید ← افترافکت را کامل ببندید و دوباره باز کنید. از آن به بعد هر آپدیت Trilomo پنل را هم به‌روز می‌کند.'));
    b.dataset.v = v + loader; document.body.prepend(b);
  }
  // ---- 1.10.3: what used to be a message box in After Effects (you had to switch to AE and press OK) is shown here
  S.appT0 = Date.now();
  function panelMsgs(list) {
    if (!list || !list.length) return;
    for (const m of list) {
      if (!m || !(m.id > (S.msgSeen || 0))) continue;
      S.msgSeen = m.id;
      if (m.id / 100 < S.appT0 - 120000) continue;             // old news from before this window was opened
      panelDialog(m);
    }
  }
  function panelDialog(m) {
    const old = $('#pMsg'); if (old) old.remove();
    const txt = String(m.text || '');
    const hint = /bringing them into After Effects failed/.test(txt) ? 'نقاشی‌ها ساخته شده‌اند ولی وارد کردنشان به افتر خطا داد. اگر بالای پنل افتر نسخه‌ای غیر از ' + C.VERSION + ' نوشته، آپدیت هنوز به افتر نرسیده (نوار زرد بالا).'
      : /Python failed/.test(txt) ? 'ساخت نقاشی‌ها (پایتون) خطا داد. متن خطا را برای پشتیبانی بفرستید.' : '';
    const box = h('div', { class: 'box' }, h('h2', null, m.k === 'err' ? 'پیام پنل افتر' : 'پنل افتر'),
      hint ? h('p', null, hint) : null,
      h('pre', { style: 'direction:ltr;text-align:left;white-space:pre-wrap;background:#0006;padding:10px;border-radius:8px;max-height:40vh;overflow:auto' }, txt),
      h('div', { class: 'btnrow', style: 'justify-content:flex-end' },
        h('button', { onclick: () => { try { navigator.clipboard.writeText(txt); toast('کپی شد', 'ok'); } catch (e) {} } }, 'کپی متن'),
        h('button', { class: 'primary', onclick: () => md.remove() }, 'باشه')));
    const md = h('div', { class: 'modal', id: 'pMsg' }, box); document.body.append(md);
  }
  function showMsg(html) {
    const o = $('#ovMsg');
    if (!html) { o.classList.add('hide'); o.dataset.h = ''; return; }
    if (o.dataset.h === html) { o.classList.remove('hide'); return; }
    o.dataset.h = html; o.innerHTML = '<div>' + html + '</div>'; o.classList.remove('hide');
    o.style.pointerEvents = 'auto';
    const b = o.querySelector('#ovBuild'); if (b) b.onclick = () => doBuild(false);
  }
  async function doBuild(update, extra) {
    if (!S.alive) return toast(FA_ERR.noae, 'err');
    const r = await cmd('build', Object.assign({ update: !!update }, extra || {}), { quiet: true });
    if (!r.ok && r.err === 'voiceswitch') {                 // 1.10.3: asked here, not with a box in After Effects
      const nm = String(r.msg || '').split('|');
      if (confirm('لومو الان با صدای «' + (nm[0] || '?') + '» حرف می‌زند.\n\nبه «' + (nm[1] || '?') + '» عوضش کنم؟\n(انتخاب‌های شما می‌مانند؛ لب‌خوانی از این صدا تازه ساخته می‌شود.)')) return doBuild(update, { switchVoice: true });
      return;
    }
    if (!r.ok && r.err === 'nostart') { if (r.msg) panelDialog({ k: 'err', text: r.msg }); else toast('ساخت شروع نشد — پیام بالای پنل افتر را ببینید.', 'err'); return; }
    if (!r.ok) { toast(errMsg(r), 'err'); return; }
    if (r.ok) toast(r.data === 'queued' ? 'بعد از کار فعلی، انتخاب‌های تازه هم کشیده می‌شوند.' : (update ? 'به‌روزرسانی شروع شد — می‌توانید ادامه دهید.' : 'ساخت شروع شد — می‌توانید ادامه دهید.'), 'ok');
  }
  $('#bUpdate').onclick = () => doBuild(true);
  $('#bBuild').onclick = () => doBuild(false);
  $('#bStop').onclick = () => cmd('stop');
  // 1.9: history of what THIS app changed (each = one Undo step in After Effects)
  const HIST = { done: [], undone: [] };
  const HIST_OPS = { pick: 1, num: 1, look: 1, move: 1, del: 1, mkAdd: 1, mkEdit: 1, mkDel: 1, pin: 1, flip: 1, size: 1, place: 1, bake: 1, preset: 1, def: 1, scene: 1, occ: 1, batch: 1 };
  function histLabel(c) {
    const T = c.t !== undefined ? ' · ' + tc(c.t) : (c.t0 !== undefined ? ' · ' + tc(c.t0) : '');
    if (c.op === 'pick') return (C.NICE[c.k] || c.k) + ' = ' + c.v + T;
    if (c.op === 'num') return (C.NICE[c.k] || c.k) + ' = ' + (Array.isArray(c.v) ? c.v.join(',') : c.v) + T;
    if (c.op === 'set') return (FA_LIGHT[c.eff] || c.eff) + ' = ' + (Array.isArray(c.v) ? c.v.map(x => Math.round(x * 100) / 100).join(',') : Math.round(c.v * 100) / 100);
    if (c.op === 'mkAdd') return 'مارکر ' + c.comment + T;
    if (c.op === 'mkEdit') return 'تغییر مارکر' + T;
    if (c.op === 'mkDel') return 'حذف مارکر' + T;
    if (c.op === 'del') return 'حذف ' + (c.names || []).join(',') + T;
    if (c.op === 'move') return 'جابه‌جایی ' + tc(c.t0) + ' ← ' + tc(c.t1);
    if (c.op === 'pin') return (c.off ? 'برداشتن پین' : 'پین به پس‌زمینه') + T;
    if (c.op === 'scene') return 'صحنه: ' + [c.foot ? 'جا' : '', c.light ? 'نور' : '', c.grain !== undefined ? 'دانه' : '', c.blur !== undefined ? 'تاری' : ''].filter(Boolean).join('، ');
    if (c.op === 'occ') return c.off ? 'حذف اشیای جلو' : 'اشیای جلو';
    if (c.op === 'batch') return (/back|replace/.test(c.label || '') ? 'برگرداندن کارگردان' : /suggest/.test(c.label || '') ? 'پیشنهادهای کارگردان' : 'کارگردان') + ' · ' + fa((c.ops || []).length) + ' مورد';
    return c.op + T;
  }
  function histAdd(c) {
    if (c.op === 'undo' || c.op === 'redo') return;
    if (!(HIST_OPS[c.op] || (c.op === 'set' && c.fin))) return;
    HIST.done.push({ label: histLabel(c), at: Date.now() }); if (HIST.done.length > 60) HIST.done.shift(); HIST.undone = [];
  }
  async function undoN(n) {
    let k = 0;
    for (let i = 0; i < n; i++) { const r = await cmd('undo', {}, { quiet: true }); if (!r.ok) break; k++; const x = HIST.done.pop(); if (x) HIST.undone.push(x); }
    toast(fa(k) + ' قدم برگشت', 'ok');
  }
  $('#bUndo').onclick = () => { cmd('undo').then(r => { if (r.ok) { const x = HIST.done.pop(); if (x) HIST.undone.push(x); toast('واگرد' + (x ? ': ' + x.label : ''), 'ok'); } }); };
  $('#bRedo').onclick = () => { cmd('redo').then(r => { if (r.ok) { const x = HIST.undone.pop(); if (x) HIST.done.push(x); toast('ازنو' + (x ? ': ' + x.label : ''), 'ok'); } }); };
  $('#bHist').onclick = e => {
    const items = HIST.done.slice().reverse().slice(0, 25).map((x, i) => ['↶ ' + x.label + '  (' + new Date(x.at).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' }) + ')', () => undoN(i + 1)]);
    if (!items.length) items.push(['هنوز کاری از این برنامه ثبت نشده', () => {}, true]);
    else items.push(['(کلیک = برگشتن تا قبل از آن کار — کارهای خود افتر هم در همین صف‌اند)', () => {}, true]);
    const r = e.target.getBoundingClientRect(); openMenu(items, r.left, r.bottom + 4);
  };
  $('#cAuto').onchange = e => cmd('auto', { on: e.target.checked });
  $('#bHelp').onclick = () => $('#help').classList.remove('hide');
  $('#helpClose').onclick = () => $('#help').classList.add('hide');
  $('#help').onclick = e => { if (e.target.id === 'help') $('#help').classList.add('hide'); };

  // ------------------------------------------------------------------ picks (the same as the panel's catalogues)
  async function doPick(k, v, t) {
    if (!needM()) return;
    t = t === undefined ? snapFrame(S.t) : t;
    const r = await cmd('pick', { k, v, t });
    if (r.ok) toast((C.NICE[k] || k) + ' = ' + v + ' از ' + tc(t) + (S.m && S.m.auto ? '' : ' — «به‌روزرسانی» (U)'), 'ok');
  }
  async function doNum(k, v, label) {
    if (!needM()) return;
    const r = await cmd('num', { k, v, t: snapFrame(S.t) });
    if (r.ok && label) toast(label + ' از ' + tc(snapFrame(S.t)), 'ok');
  }
  async function doMarker(comment, dur, t) {
    if (!needM()) return;
    t = t === undefined ? snapFrame(S.t) : t;
    const r = await cmd('mkAdd', { t, comment, dur });
    if (r.ok) toast('مارکر ' + comment + ' در ' + tc(t) + (/^fx=/.test(comment) ? ' (زنده در افتر)' : ' — «به‌روزرسانی»'), 'ok');
  }
  async function copyLook() { if (!needM()) return; const r = await cmd('lookAt', { t: snapFrame(S.t) }); if (r.ok) { S.clip = r.data; toast('ظاهر ' + tc(S.t) + ' کپی شد — جای دیگر Ctrl+V', 'ok'); } }
  async function pasteLook() { if (!S.clip) return toast('اول با Ctrl+C ظاهر یک لحظه را کپی کنید.', 'err'); if (!needM()) return; const r = await cmd('look', { lk: S.clip, t: snapFrame(S.t), label: 'Pasted look' }); if (r.ok) toast('ظاهر چسبانده شد در ' + tc(S.t), 'ok'); }

  // ------------------------------------------------------------------ side panes
  const PANES = {};
  function card(src, label, onclick, opt) {
    opt = opt || {};
    const c = h('div', { class: 'card', title: opt.title || label, onclick }, h('img', { src, loading: 'lazy', alt: '' }), h('span', null, label));
    if (opt.num) c.append(h('i', { class: 'num' }, opt.num));
    c.dataset.v = opt.v === undefined ? label : opt.v;
    return c;
  }
  function gallery(kind, items, opt) {
    opt = opt || {};
    const g = h('div', { class: 'grid' + (opt.small ? ' small' : '') });
    if (opt.auto !== false) g.append(card(AUTO_IMG[kind] || '/ui/auto.png', 'auto', () => doPick(kind, 'auto'), { v: 'auto', title: 'برگشت به خودکار از این لحظه' }));
    items.forEach(n => {
      const fav = kind === 'face' ? FAV.indexOf(n) : -1;
      g.append(card(THUMB[kind](n), n, () => doPick(kind, n), { v: n, num: fav >= 0 ? fa(fav + 1) : null }));
    });
    g.dataset.kind = kind;
    return g;
  }
  function markCur(grid) {
    const kind = grid.dataset.kind; if (!kind || !S.m) return;
    const name = itemName(kind, curVal(kind));
    for (const c of grid.children) c.classList.toggle('cur', c.dataset.v === name);
  }
  function buildFace() {
    const p = $('#pane-face'); p.innerHTML = '';
    p.append(h('h4', null, 'چهره از این لحظه به بعد', h('span', { class: 'dim' }, 'کلیک = انتخاب · ۱ تا ۹ روی کیبورد')));
    p.append(PANES.faceG = gallery('face', C.DEF_FACES));
    const str = h('input', { type: 'range', min: 60, max: 100, step: 1, value: 100 }), strV = h('span', { class: 'dim' }, '100%');
    str.oninput = () => { strV.textContent = str.value + '%'; };
    str.onchange = () => doNum('str', +str.value, 'قدرت حالت ' + str.value + '%');
    PANES.str = str; PANES.strV = strV;
    p.append(h('div', { class: 'row' }, h('label', null, 'قدرت حالت'), str, strV));
    const spd = h('select', null, C.SPEEDS.map((s, i) => h('option', { value: i }, FA_SPEED[i] || s[0])));
    spd.onchange = () => { doNum('trans', C.SPEEDS[+spd.value][1], 'سرعت تغییر چهره: ' + FA_SPEED[+spd.value]); };
    p.append(h('div', { class: 'row', title: 'سرعت عوض‌شدن چهره در انتخابِ همین لحظه' }, h('label', null, 'سرعت تغییر چهره'), spd));
    PANES.spd = spd;
    p.append(h('h4', null, 'قفل چشم', h('span', { class: 'dim' }, 'چشم‌ها ثابت بمانند (پلک نزنند / عوض نشوند)')));
    p.append(PANES.eyesG = gallery('eyes', C.EYELOCK, { small: true }));
    p.append(h('h4', null, 'جهت نگاه'));
    const lp = h('canvas', { id: 'lookPad', width: 220, height: 90 });
    const lpLab = h('span', { class: 'dim' }, '');
    const lpC = h('button', { class: 'small', onclick: () => doNum('look', [0, 0], 'نگاه به مرکز') }, 'وسط');
    p.append(h('div', { class: 'row' }, lp, h('div', null, lpLab, h('br'), lpC)));
    PANES.lp = lp; PANES.lpLab = lpLab;
    let drag = null;
    const val = e => { const r = lp.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, Wp = r.width, Hp = r.height, rr = Math.min(Wp * 0.17, Hp * 0.42) * 0.55, cx = x < Wp / 2 ? Wp * 0.3 : Wp * 0.7; return [clamp(Math.round((x - cx) / rr * 100), -100, 100), clamp(Math.round((y - Hp / 2) / rr * 100), -100, 100)]; };
    lp.onpointerdown = e => { drag = val(e); lp.setPointerCapture(e.pointerId); drawLook(drag); };
    lp.onpointermove = e => { if (drag) { drag = val(e); drawLook(drag); } };
    lp.onpointerup = () => { if (drag) { doNum('look', drag, 'جهت نگاه'); drag = null; } };
    const df = h('select', { style: 'direction:ltr' }, C.DEF_FACES.map(n => h('option', { value: n }, n)));
    df.onchange = () => { if (needM()) cmd('def', { kind: 'face', v: df.value }).then(r => r.ok && toast('چهره‌ی پیش‌فرض: ' + df.value + ' — «به‌روزرسانی»', 'ok')); };
    PANES.df = df;
    p.append(h('h4', null, 'چهره‌ی پیش‌فرض', h('span', { class: 'dim' }, 'وقتی چیزی انتخاب نشده')), df);
  }
  function drawLook(v) {
    const lp = PANES.lp; if (!lp) return; const g = lp.getContext('2d'), W = lp.width, H = lp.height;
    v = v || curVal('look') || [0, 0];
    g.fillStyle = '#15161a'; g.fillRect(0, 0, W, H);
    const r = Math.min(W * 0.17, H * 0.42);
    for (const ex of [W * 0.3, W * 0.7]) {
      g.beginPath(); g.arc(ex, H / 2, r, 0, 7); g.fillStyle = '#f2f2ec'; g.fill(); g.lineWidth = 2; g.strokeStyle = '#333'; g.stroke();
      g.beginPath(); g.arc(ex + v[0] / 100 * r * 0.55, H / 2 + v[1] / 100 * r * 0.55, r * 0.42, 0, 7); g.fillStyle = '#141414'; g.fill();
    }
    PANES.lpLab.textContent = 'x ' + Math.round(v[0]) + ' , y ' + Math.round(v[1]);
  }
  function buildHand() {
    const p = $('#pane-hand'); p.innerHTML = '';
    p.append(h('h4', null, 'ژست کامل (هر دو دست)', h('span', { class: 'dim' }, 'کلیک = از این لحظه')));
    p.append(PANES.poseG = gallery('pose', C.HANDS));
    const det = (title, kind, items, small) => { const d = h('details', null, h('summary', null, title)); const g = gallery(kind, items, { small }); d.append(g); p.append(d); return g; };
    PANES.hLG = det('فقط دست چپ (روی تصویر)', 'handL', C.HANDS, true);
    PANES.hRG = det('فقط دست راست (روی تصویر)', 'handR', C.HANDS, true);
    PANES.gLG = det('دستکش چپ', 'gloveL', C.GLOVES, true);
    PANES.gRG = det('دستکش راست', 'gloveR', C.GLOVES, true);
    const dh = h('select', { style: 'direction:ltr' }, C.HANDS.map(n => h('option', { value: n }, n)));
    dh.onchange = () => { if (needM()) cmd('def', { kind: 'hand', v: dh.value }).then(r => r.ok && toast('ژست پیش‌فرض: ' + dh.value + ' — «به‌روزرسانی»', 'ok')); };
    PANES.dh = dh;
    p.append(h('h4', null, 'ژست پیش‌فرض'), dh);
    p.append(h('p', { class: 'hint' }, 'کشیدن دستی آرنج و مچ (Rig) در پنل افتر، تب Animate انجام می‌شود؛ نتیجه‌اش اینجا روی تایم‌لاین دیده می‌شود.'));
  }
  function buildMouth() {
    const p = $('#pane-mouth'); p.innerHTML = '';
    p.append(h('h4', null, 'سری دهان', h('span', { class: 'dim' }, 'شاد / معمولی / ناراحت')));
    p.append(PANES.msetG = gallery('mset', C.MSETS));
    p.append(h('h4', null, 'نگه‌داشتن یک دهان', h('span', { class: 'dim' }, 'لب‌خوانی متوقف و این دهان ثابت می‌ماند')));
    p.append(PANES.mouthG = gallery('mouth', C.MHOLD, { small: true }));
    p.append(h('h4', null, 'تأکید دهان'));
    const row = h('div', { class: 'btnrow' });
    ['بدون تأکید', 'کشیدن واکه (خودکار)', 'OO', 'EE'].forEach((lb, i) => row.append(h('button', { onclick: () => doNum('emph', i + 1, 'تأکید دهان: ' + lb) }, lb)));
    p.append(row);
  }
  function buildMoods() {
    const p = $('#pane-moods'); p.innerHTML = '';
    p.append(h('h4', null, 'حالت‌های آماده', h('span', { class: 'dim' }, 'یک کلیک = چهره + دست + دهان')));
    const row = h('div', { class: 'btnrow' });
    C.MOODS.forEach(m => {
      const tip = m[1] === 'auto' && m[2] === 'auto' ? 'همه چیز از این لحظه خودکار' : 'face: ' + m[1] + '  hand: ' + m[2] + '  mouth: ' + m[3];
      row.append(h('button', { class: 'mood', title: tip, onclick: () => { if (needM()) cmd('look', { lk: { face: m[1], pose: m[2], mset: m[3] }, label: m[0], t: snapFrame(S.t) }).then(r => r.ok && toast(FA_MOOD[m[0]] + ' از ' + tc(S.t), 'ok')); } }, FA_MOOD[m[0]] || m[0]));
    });
    p.append(row);
    p.append(h('h4', null, 'کپی و چسباندن ظاهر'));
    p.append(h('div', { class: 'btnrow' }, h('button', { onclick: copyLook, title: 'Ctrl+C' }, 'کپی ظاهر این لحظه'), h('button', { onclick: pasteLook, title: 'Ctrl+V' }, 'چسباندن اینجا')));
    p.append(h('h4', null, 'حالت‌های من'));
    PANES.myList = h('div', { class: 'list' }); p.append(PANES.myList);
    p.append(h('div', { class: 'btnrow' }, h('button', { onclick: saveMood }, '+ ذخیره‌ی ظاهر این لحظه به‌عنوان حالت')));
  }
  function myMoods() { try { const m = JSON.parse((S.st && S.st.moods) || '[]'); return Array.isArray(m) ? m : []; } catch (e) { return []; } }
  async function saveMood() {
    if (!needM()) return;
    const nm = prompt('نام این حالت:', 'حالت من ' + (myMoods().length + 1)); if (!nm) return;
    const r = await cmd('lookAt', { t: snapFrame(S.t) }); if (!r.ok) return;
    const keep = {}; ['pose', 'handL', 'handR', 'gloveL', 'gloveR', 'face', 'eyes', 'mset', 'str', 'look', 'rigL', 'rigR', 'elbowL', 'wristL', 'elbowR', 'wristR'].forEach(n => { if (r.data && r.data[n] !== undefined) keep[n] = r.data[n]; });
    const list = myMoods().filter(x => x[0] !== nm); list.push([nm, keep]);
    const r2 = await cmd('moods', { list }); if (r2.ok) toast('حالت «' + nm + '» ذخیره شد.', 'ok');
  }
  function fillMyMoods() {
    const L = PANES.myList; if (!L) return; const list = myMoods(), sig = JSON.stringify(list);
    if (L.dataset.sig === sig) return; L.dataset.sig = sig; L.innerHTML = '';
    if (!list.length) L.append(h('div', { class: 'it dim' }, 'هنوز حالتی ذخیره نشده.'));
    list.forEach((m, i) => L.append(h('div', { class: 'it', onclick: () => { if (needM()) cmd('look', { lk: m[1], label: m[0], t: snapFrame(S.t) }).then(r => r.ok && toast('«' + m[0] + '» از ' + tc(S.t), 'ok')); } },
      h('span', null, m[0]), h('span', { class: 'dim', style: 'direction:ltr' }, [['face', m[1].face], ['pose', m[1].pose]].filter(x => x[1] !== undefined).map(x => typeof x[1] === 'number' ? itemName(x[0], x[1]) : x[1]).join(' · ')),
      h('button', { class: 'small x', title: 'حذف', onclick: e => { e.stopPropagation(); if (confirm('حذف «' + m[0] + '»؟')) { const l2 = myMoods(); l2.splice(i, 1); cmd('moods', { list: l2 }); } } }, '✕'))));
  }
  function buildMoments() {
    const p = $('#pane-moments'); p.innerHTML = '';
    p.append(h('h4', null, 'لحظه‌های کارتونی', h('span', { class: 'dim' }, 'نادر استفاده کنید · فقط Photo · نیاز به به‌روزرسانی')));
    const len = h('input', { type: 'number', min: 0.6, max: 6, step: 0.05, value: pref('spLen', C.SPECIAL_LEN), style: 'width:70px;direction:ltr' });
    len.onchange = () => setPref('spLen', +len.value);
    const g = h('div', { class: 'grid' });
    C.SPECIALS.forEach(s => g.append(card(THUMB.face(s[0]), s[0], () => { S.selSpecial = s[0]; doMarker('face=' + s[0], +len.value || C.SPECIAL_LEN); }, { title: FA_SPEC[s[0]] + ' — کلیک = افزودن در مکان‌نما (کلید M)' })));
    p.append(g, h('div', { class: 'row' }, h('label', null, 'طول (ثانیه)'), len, h('span', { class: 'dim' }, 'ورود ۰٫۱۲ + نگه‌داشتن + خروج — مارکر بلندتر = بیشتر می‌ماند')));
    p.append(h('h4', null, 'جلوه‌های زنده', h('span', { class: 'dim' }, 'بدون به‌روزرسانی')));
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => doMarker('fx=camfix', 1.5), title: 'به دوربین نزدیک می‌شود با نگاه معذب' }, 'نزدیک شدن به دوربین (camfix)'),
      h('button', { onclick: () => doMarker('fx=wipe', 0.8), title: 'دستکش لنز را پاک می‌کند = گذار صحنه' }, 'پاک کردن لنز → راست'),
      h('button', { onclick: () => doMarker('fx=wipe dir=left', 0.8) }, 'پاک کردن لنز ← چپ')));
    p.append(h('h4', null, 'نمای لومو (۴ طرف)', h('span', { class: 'dim' }, 'چرخش ۰٫۳۵ ثانیه‌ای')));
    const vr = h('div', { class: 'btnrow' });
    FA_VIEW.forEach((lb, i) => vr.append(h('button', { onclick: () => doNum('view', i + 1, 'نما: ' + lb) }, lb)));
    p.append(vr);
    p.append(h('h4', null, 'حضور لومو در صحنه', h('span', { class: 'dim' }, 'کی می‌آید و کی می‌رود')));
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => addShow(S.t), title: 'از مکان‌نما ۳ ثانیه — روی تایم‌لاین «حضور لومو» لبه را بکشید' }, '＋ لومو اینجا بیاید'),
      h('button', { onclick: () => pinAt(snapFrame(S.t), false), title: 'لومو همراه حرکت دوربینِ تصویر پس‌زمینه می‌رود (جای فعلی‌اش روی تصویر ثابت می‌ماند)' }, '📌 پین به پس‌زمینه'),
      h('button', { onclick: () => pinAt(snapFrame(S.t), true) }, 'برداشتن پین')));
    PANES.presList = h('div', { class: 'list' }); p.append(PANES.presList);
    p.append(h('h4', null, 'مارکرهای روی صدا', h('span', { class: 'dim' }, 'کلیک = پرش')));
    PANES.mkList = h('div', { class: 'list' }); p.append(PANES.mkList);
  }
  function fillPres() {
    const L = PANES.presList; if (!L || !S.m) return;
    const W = presWindows(), sig = JSON.stringify(W.map(w => [w.t, w.dur, w.din, w.dout, w.pin, w.wave, !!w.auto])) + (S.m.presence || '');
    if (L.dataset.sig === sig) return; L.dataset.sig = sig; L.innerHTML = '';
    if (!W.length) { L.append(h('div', { class: 'it dim' }, S.m.presence === 'auto' ? 'حالت خودکار: بعد از «به‌روزرسانی» حضورها این‌جا می‌آیند.' : 'لومو همیشه در صحنه است (تنظیمات ← صدا و حضور).')); return; }
    W.forEach(w => L.append(h('div', { class: 'it', onclick: () => jumpTo(w.t + 0.35) },
      h('span', { class: 't' }, tc(w.t)), h('span', { style: 'direction:ltr' }, (w.pin ? '📌 ' : '') + w.din + ' → ' + w.dout + (w.wave ? ' 👋' : '')),
      h('span', { class: 'dim' }, w.dur.toFixed(2) + 's' + (w.auto ? ' · خودکار' : '')),
      h('button', { class: 'small', onclick: e => { e.stopPropagation(); const r = e.target.getBoundingClientRect(); presPop(w, r.left, r.top); } }, '⚙'),
      w.mk ? h('button', { class: 'small x', onclick: e => { e.stopPropagation(); cmd('mkDel', { t0: w.t }).then(r => r.ok && toast('حضور حذف شد', 'ok')); } }, '✕') : null)));
  }
  function fillMarkers() {
    const L = PANES.mkList; if (!L || !S.m) return; const mk = S.m.mk || [], sig = JSON.stringify(mk);
    if (L.dataset.sig === sig) return; L.dataset.sig = sig; L.innerHTML = '';
    if (!mk.length) L.append(h('div', { class: 'it dim' }, 'هیچ مارکری نیست.'));
    mk.forEach(x => L.append(h('div', { class: 'it', onclick: () => jumpTo(x[0]) }, h('span', { class: 't' }, tc(x[0])), h('span', { style: 'direction:ltr' }, x[2]), h('span', { class: 'dim' }, x[1] ? x[1].toFixed(2) + 's' : ''),
      h('button', { class: 'small x', onclick: e => { e.stopPropagation(); cmd('mkDel', { t0: x[0] }).then(r => r.ok && toast('مارکر حذف شد', 'ok')); } }, '✕'))));
  }

  // ---- light
  const SL = [];
  let setTimer = {};
  function sendSet(eff, v, fin) {
    S.loc[eff] = v; S.locAt[eff] = now(); S.dirty = true;
    if (S.ae === 'off' || S.ae === 'closed' || !S.m) return;
    if (!fin) return;              // while dragging only this preview changes (After Effects would be busy re-calculating every step)
    const key = $('#kfL') && $('#kfL').checked;
    cmd('set', { eff, v, fin: true, key, t: snapFrame(S.t) }, { coalesce: 'set:' + eff });
  }
  function slider(def) {
    const [eff, , mn, mx] = def;
    const r = h('input', { type: 'range', min: mn, max: mx, step: (mx - mn) <= 12 ? 0.05 : 1 });
    const n = h('input', { type: 'number', min: mn, max: mx, step: (mx - mn) <= 12 ? 0.05 : 1 });
    const kf = h('i', { class: 'kf', title: 'این اسلایدر کی‌فریم دارد (کلیک = رفتن به کی‌فریم بعدی)' });
    r.oninput = () => { n.value = r.value; sendSet(eff, +r.value, false); };
    r.onchange = () => sendSet(eff, +r.value, true);
    n.onchange = () => { const v = clamp(+n.value, mn - 1e9, mx + 1e9); r.value = v; sendSet(eff, v, true); };
    kf.onclick = () => { const K = (S.m && S.m.ck && S.m.ck[eff]) || []; const nx = K.find(k => k[0] > S.t + 0.01) || K[0]; if (nx) jumpTo(nx[0]); };
    const row = h('div', { class: 'sl', title: def[4] || eff }, h('label', null, FA_LIGHT[eff] || def[1]), r, n, kf);
    SL.push({ eff, r, n, kf });
    return row;
  }
  function buildLight() {
    const p = $('#pane-light'); p.innerHTML = ''; SL.length = 0;
    p.append(h('h4', null, 'نور از کجا می‌آید؟'));
    const mA = h('button', { class: 'tog', onclick: () => sendSet('Light Mode', 1, true) }, 'خودکار — از ویدیوی پشت');
    const mM = h('button', { class: 'tog', onclick: () => sendSet('Light Mode', 2, true) }, 'دستی — خورشید را بکشید');
    PANES.mA = mA; PANES.mM = mM;
    p.append(h('div', { class: 'btnrow' }, mA, mM));
    const pad = h('canvas', { id: 'pad', width: 190, height: 190 });
    PANES.pad = pad;
    const info = h('div', { class: 'hint', style: 'min-width:180px' }); PANES.lInfo = info;
    p.append(h('div', { class: 'row', style: 'align-items:flex-start' }, pad, h('div', null, info,
      h('label', { class: 'chk', title: 'روشن: هر تغییر یک کی‌فریم در زمان فعلی (نور متحرک). خاموش: یک مقدار برای کل ویدیو' }, h('input', { type: 'checkbox', id: 'kfL' }), 'کی‌فریم در زمان فعلی'),
      h('div', { class: 'btnrow' }, C.PRESETS.map((pr, i) => h('button', { class: 'small', onclick: () => { if (needM()) cmd('preset', { i }).then(r => r.ok && toast('نور: ' + (FA_PRESET[pr[0]] || pr[0]), 'ok')); } }, FA_PRESET[pr[0]] || pr[0]))),
      h('button', { class: 'small', onclick: async () => { if (!needM()) return; const r = await cmd('readLight', { t: snapFrame(S.t) }); if (r.ok && r.data) { S.aeLight = r.data; toast('نور واقعی افتر در ' + tc(r.data.t) + ': جهت ' + (r.data.probe || []).slice(0, 2).map(x => x.toFixed(2)).join(', ') + ' · شدت ' + Math.round((r.data.it || 0) * 100) + '%', 'ok'); } } }, 'خواندن نور واقعی از افتر'))));
    padEvents(pad);
    p.append(h('h4', null, 'نور'));
    C.LIGHT_MAIN.forEach(d => p.append(slider(d)));
    p.append(h('h4', null, 'نور من', h('span', { class: 'dim' }, 'حالت دستی، یا ترکیب با خودکار')));
    C.LIGHT_MAN.forEach(d => p.append(slider(d)));
    const col = (eff, lb) => { const i = h('input', { type: 'color', class: 'swatch' }); i.oninput = () => sendSet(eff, hex2c(i.value), false); i.onchange = () => sendSet(eff, hex2c(i.value), true); PANES['col_' + eff] = i; return h('label', { class: 'chk' }, lb, i); };
    p.append(h('div', { class: 'row' }, col('Manual Light Color', 'رنگ نور من'), col('Manual Ambient Color', 'رنگ سایه')));
    p.append(h('h4', null, 'حرکت بدن'));
    C.CHAR_SL.forEach(d => p.append(slider(d)));
    const adv = h('details', null, h('summary', null, 'پیشرفته (تنظیم دقیق)'));
    C.LIGHT_ADV.forEach(d => adv.append(slider(d)));
    p.append(adv);
    PANES.bake = h('div', { class: 'hint' });
    p.append(h('h4', null, 'سرعت پخش در افتر'), PANES.bake, h('div', { class: 'btnrow' },
      h('button', { onclick: () => { if (needM()) { toast('در حال پختن نور… (افتر چند لحظه مشغول است)'); cmd('bake', { on: true }).then(r => r.ok && toast('نور پخته شد: پخش در افتر سریع شد.', 'ok')); } } }, 'پختن نور (سریع)'),
      h('button', { onclick: () => { if (needM()) cmd('bake', { on: false }).then(r => r.ok && toast('نور دوباره زنده شد.', 'ok')); } }, 'نور زنده'),
      h('button', { onclick: () => { if (needM() && confirm('همه‌ی اسلایدرهای نور به پیش‌فرض برگردند (کی‌فریم‌های نور حذف می‌شوند)؟')) cmd('resetLight').then(r => r.ok && toast('نور به پیش‌فرض برگشت.', 'ok')); } }, 'بازنشانی نور')));
  }
  const hex2c = x => [parseInt(x.slice(1, 3), 16) / 255, parseInt(x.slice(3, 5), 16) / 255, parseInt(x.slice(5, 7), 16) / 255, 1];
  const c2hex = c => '#' + [0, 1, 2].map(i => Math.round(clamp(c[i], 0, 1) * 255).toString(16).padStart(2, '0')).join('');
  const PADR = 1600;
  let avatarImg = new Image(); avatarImg.src = '/ui/avatar_photo.png';
  function drawPad() {
    const pad = PANES.pad; if (!pad || !pad.offsetParent) return;
    const g = pad.getContext('2d'), P = pad.width, c = P / 2, ctl = ctlAt(S.t), k = P / PADR;
    g.fillStyle = '#15161a'; g.fillRect(0, 0, P, P);
    if (avatarImg.complete) g.drawImage(avatarImg, c - 512 * k, c - 520 * k, 1024 * k, 1024 * k);
    const manual = Math.round(ctl['Light Mode'] || 1) === 2;
    let sun;
    if (manual) { const mp = ctl['Manual Light Position'] || [150, 0]; sun = [c + (mp[0] - 512) * k, c + (mp[1] - 520) * k]; }
    else {
      const ring = P / 2 - 12, a = (ctl['Light Direction Offset'] || 0) * Math.PI / 180;
      g.beginPath(); g.arc(c, c, ring, 0, 7); g.strokeStyle = '#555a66'; g.setLineDash([4, 4]); g.stroke(); g.setLineDash([]);
      sun = [c + Math.sin(a) * ring, c - Math.cos(a) * ring];
    }
    g.beginPath(); g.arc(sun[0], sun[1], 9, 0, 7); g.fillStyle = '#ffd84a'; g.fill(); g.strokeStyle = '#fff6'; g.stroke();
    const U = S.lastU;
    if (U && U.info) {        // the light the mascot gets now (coloured dot)
      const pr = U.info.probe, d = [c + pr[0] * (P / 2 - 26), c - pr[1] * (P / 2 - 26)];
      g.beginPath(); g.arc(d[0], d[1], 6, 0, 7); g.fillStyle = c2hex(U.info.key); g.fill(); g.strokeStyle = '#000'; g.stroke();
      PANES.lInfo.innerHTML = (manual ? 'نور دستی — خورشید را بکشید.' : 'خودکار: خوانده‌شده از ویدیو' + (Math.abs(ctl['Light Direction Offset'] || 0) > 0.5 ? '، چرخانده ' + Math.round(ctl['Light Direction Offset']) + '°' : '')) +
        '<br>نور روی لومو: شدت ' + fa(Math.round(U.info.intensity * 100)) + '٪ <span style="display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:middle;background:' + c2hex(U.info.key) + '"></span>' +
        (S.noBgLight ? '<br><span style="color:var(--warn)">ویدیویی زیر لومو دیده نشد — نور پیش‌فرض.</span>' : '');
    }
  }
  function padEvents(pad) {
    let drag = false;
    const val = e => {
      const r = pad.getBoundingClientRect(), x = (e.clientX - r.left) * pad.width / r.width, y = (e.clientY - r.top) * pad.height / r.height, P = pad.width, c = P / 2;
      const manual = Math.round(ctlAt(S.t)['Light Mode'] || 1) === 2;
      if (manual) return ['Manual Light Position', [Math.round(512 + (x - c) * PADR / P), Math.round(520 + (y - c) * PADR / P)]];
      let a = Math.round(Math.atan2(x - c, -(y - c)) * 180 / Math.PI); if (a > 180) a -= 360;
      return ['Light Direction Offset', a];
    };
    pad.onpointerdown = e => { drag = true; pad.setPointerCapture(e.pointerId); const v = val(e); sendSet(v[0], v[1], false); };
    pad.onpointermove = e => { if (drag) { const v = val(e); sendSet(v[0], v[1], false); } };
    pad.onpointerup = e => { if (drag) { drag = false; const v = val(e); sendSet(v[0], v[1], true); } };
  }
  function syncLight() {
    if (!S.m) return;
    const ctl = ctlAt(S.t), ck = S.m.ck || {};
    for (const s of SL) {
      if (document.activeElement === s.r || document.activeElement === s.n || S.loc[s.eff] !== undefined) { s.kf.classList.toggle('on', !!ck[s.eff]); continue; }
      const v = ctl[s.eff]; if (typeof v !== 'number') continue;
      s.r.value = v; s.n.value = Math.round(v * 100) / 100; s.kf.classList.toggle('on', !!ck[s.eff]);
    }
    for (const eff of ['Manual Light Color', 'Manual Ambient Color']) { const i = PANES['col_' + eff]; if (i && document.activeElement !== i && ctl[eff]) i.value = c2hex(ctl[eff]); }
    const manual = Math.round(ctl['Light Mode'] || 1) === 2;
    PANES.mA.classList.toggle('on', !manual); PANES.mM.classList.toggle('on', manual);
    if ($('#kfL') && document.activeElement !== $('#kfL')) $('#kfL').checked = !!S.m.keyL;
    PANES.bake.textContent = S.m.baked ? 'نور پخته شده است: پخش در افتر سریع است (اسلایدرها زنده می‌مانند). اگر ویدیوی زیر لومو را عوض کردید «نور زنده».' : 'نور زنده است: هر فریم از ویدیو خوانده می‌شود. برای پخش روان‌تر در افتر «پختن نور».';
  }

  // ---- script
  const SCR = { path: '', heard: false, dirty: false, rows: [], loadedFor: null };
  function buildScript() {
    const p = $('#pane-script'); p.innerHTML = '';
    p.append(h('h4', null, 'متن صدا (اسکریپت)', PANES.scPath = h('span', { class: 'dim', style: 'direction:ltr' }, '')));
    p.append(h('p', { class: 'hint' }, 'کدها داخل متن: ', h('code', null, '[face=excited hand=wave]'), ' — از همان جمله به بعد. نام‌ها انگلیسی‌اند؛ نام اشتباه قرمز می‌شود.'));
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => saveScript(false), title: 'Ctrl+S' }, 'ذخیره'),
      h('button', { class: 'primary', onclick: () => saveScript(true) }, 'ذخیره + به‌روزرسانی'),
      h('button', { onclick: autoTag, title: 'چهره و دست هر جمله از روی کلمات (آفلاین، سرعت متوسط)' }, 'کدگذاری خودکار'),
      h('button', { onclick: clearTags }, 'پاک کردن کدها'),
      h('button', { onclick: loadScript }, 'بارگذاری دوباره'),
      h('button', { onclick: () => { if (!S.heard) return toast('هنوز متنی شنیده نشده (اول یک بار بسازید).', 'err'); if (SCR.dirty && !confirm('تغییرات ذخیره‌نشده از بین برود؟')) return; setEd(S.heard); SCR.heard = true; SCR.dirty = true; toast('کلمه‌هایی که ابزار در صدا شنیده بارگذاری شد — بعد از ذخیره، متن این صدا می‌شود.'); } }, 'متن شنیده‌شده')));
    const fs = h('select', { style: 'direction:ltr;width:130px' }, h('option', { value: '' }, 'face…'), C.FACES.map(n => h('option', { value: n }, n)));
    const hs = h('select', { style: 'direction:ltr;width:130px' }, h('option', { value: '' }, 'hand…'), C.HANDS.map(n => h('option', { value: n }, n)));
    p.append(h('div', { class: 'row' }, fs, hs, h('button', { onclick: () => { const t = [fs.value && 'face=' + fs.value, hs.value && 'hand=' + hs.value].filter(Boolean).join(' '); if (t) insertAtCaret('[' + t + '] '); } }, 'درج کد در جای نشانگر')));
    const ed = h('div', { class: 'ed' }), pre = h('pre'), ta = h('textarea', { spellcheck: 'false' });
    ed.append(pre, ta); p.append(ed);
    SCR.ta = ta; SCR.pre = pre;
    ta.addEventListener('input', () => { SCR.dirty = true; hilite(); clearTimeout(SCR.tm); SCR.tm = setTimeout(fillRev, 350); });
    ta.addEventListener('scroll', () => { pre.scrollTop = ta.scrollTop; });
    ta.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveScript(false); } });
    p.append(h('h4', null, 'مرور جمله‌ها', h('span', { class: 'dim' }, 'کلیک روی جمله = پرش به زمانش · تغییر = کد در متن')));
    PANES.rev = h('table', { class: 'rev' }); p.append(PANES.rev);
  }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function hilite() {
    const s = SCR.ta.value;
    let out = '', pos = 0; const re = /\[([^\[\]]*)\]/g; let m;
    while ((m = re.exec(s)) !== null) {
      out += esc(s.slice(pos, m.index)); pos = m.index + m[0].length;
      if (m[1].indexOf('=') < 0) { out += '<span class="nt">' + esc(m[0]) + '</span>'; continue; }
      let bad = false; const r2 = /([A-Za-z]+)\s*=\s*([^\s\]]+)/g; let k;
      while ((k = r2.exec(m[1])) !== null) { const key = k[1].toLowerCase(), v = k[2].toLowerCase(); if ((key === 'face' && C.FACES.indexOf(v) < 0) || (key === 'hand' && C.HANDS.indexOf(v) < 0)) bad = true; }
      out += '<span class="tg' + (bad ? ' bad' : '') + '">' + esc(m[0]) + '</span>';
    }
    out += esc(s.slice(pos)) + '\n ';
    SCR.pre.innerHTML = out; SCR.pre.scrollTop = SCR.ta.scrollTop;
  }
  function setEd(text) { SCR.ta.value = text; hilite(); fillRev(); }
  function insertAtCaret(t) { const ta = SCR.ta, a = ta.selectionStart, b = ta.selectionEnd; ta.value = ta.value.slice(0, a) + t + ta.value.slice(b); ta.selectionStart = ta.selectionEnd = a + t.length; ta.focus(); SCR.dirty = true; hilite(); fillRev(); }
  async function loadScript() {
    if (SCR.dirty && SCR.loadedFor && !confirm('تغییرات ذخیره‌نشده‌ی متن از بین برود؟')) return;
    try {
      const r = await api('/api/script');
      SCR.path = r.path || ''; SCR.heard = !!r.heard; SCR.loadedFor = S.m && S.m.data; SCR.dirty = false;
      setEd(r.text || '');
      PANES.scPath.textContent = SCR.path ? SCR.path.replace(/^.*[\\/]/, '') : (r.heard ? '(بدون اسکریپت — کلمات شنیده‌شده)' : '(بدون اسکریپت)');
      if (r.missing && !SCR.path) toast('فایل اسکریپت این صدا پیدا نشد: ' + r.missing, 'err');
    } catch (e) { toast('خواندن متن نشد: ' + e.message, 'err'); }
  }
  async function saveScript(andUpdate) {
    if (!S.m) return toast(FA_ERR.nomascot, 'err');
    const r = await api('/api/script', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: SCR.ta.value, path: SCR.heard ? '' : SCR.path, as_new: SCR.heard }) });
    if (!r.ok) return toast(errMsg(r), 'err');
    SCR.path = r.path; SCR.heard = false; SCR.dirty = false;
    PANES.scPath.textContent = SCR.path.replace(/^.*[\\/]/, '');
    toast('متن ذخیره شد' + (r.ae && r.ae.ok ? ' و متن این صدا شد.' : '.'), 'ok');
    if (andUpdate) doBuild(true);
  }
  function autoTag() {
    const rows = C.ST_parse(SCR.ta.value);
    if (!rows.length || !C.ST_words(SCR.ta.value)) return toast('متن خالی است (کلمه‌ی انگلیسی پیدا نشد).', 'err');
    if (C.ST_hasCodes(rows) && !confirm('این متن کد دارد. با انتخاب‌های خودکار جایگزین شوند؟')) return;
    C.ST_auto(rows); setEd(C.ST_compose(rows)); SCR.dirty = true;
    toast('کدگذاری خودکار انجام شد — جدول پایین را مرور کنید، بعد «ذخیره + به‌روزرسانی».', 'ok');
  }
  function clearTags() { const rows = C.ST_parse(SCR.ta.value); rows.forEach(r => { r.tag = { face: '', hand: '', extra: '' }; }); setEd(C.ST_compose(rows)); SCR.dirty = true; }
  function rowTimes(rows) {
    const W = (S.ui && S.ui.words) || []; let wi = 0; const out = [];
    for (const r of rows) { const n = C.ST_words(r.text); out.push(n && wi < W.length ? W[wi][0] : null); wi += n; }
    return out;
  }
  function fillRev() {
    const T = PANES.rev; if (!T || !SCR.ta) return;
    const rows = C.ST_parse(SCR.ta.value); SCR.rows = rows; SCR.times = rowTimes(rows);
    T.innerHTML = '';
    rows.forEach((r, i) => {
      const txt = String(r.text).replace(/\s+/g, ' ').trim(); if (!txt && !C.ST_tagText(r.tag)) return;
      const fsel = h('select', null, h('option', { value: '' }, '—'), C.FACES.map(n => h('option', { value: n, selected: r.tag.face === n }, n)));
      const hsel = h('select', null, h('option', { value: '' }, '—'), C.HANDS.map(n => h('option', { value: n, selected: r.tag.hand === n }, n)));
      const upd = () => { r.tag.face = fsel.value; r.tag.hand = hsel.value; SCR.ta.value = C.ST_compose(rows); SCR.dirty = true; hilite(); };
      fsel.onchange = upd; hsel.onchange = upd;
      const t = SCR.times[i];
      T.append(h('tr', { 'data-i': i }, h('td', { class: 's', title: t !== null ? tc(t) : '', onclick: () => { if (t !== null) jumpTo(t); else toast('زمان این جمله معلوم نیست (متن با صدا جور نیست؟)'); } }, (t !== null ? '⏱ ' : '') + (txt.length > 64 ? txt.slice(0, 62) + '…' : txt)), h('td', null, fsel), h('td', null, hsel)));
    });
  }
  function markRev() {
    const T = PANES.rev; if (!T || !SCR.times || !$('#pane-script').classList.contains('on')) return;
    let cur = -1; SCR.times.forEach((t, i) => { if (t !== null && t <= S.t + 0.01) cur = i; });
    if (cur === SCR.curRow) return; SCR.curRow = cur;
    for (const tr of T.children) tr.classList.toggle('cur', +tr.dataset.i === cur);
  }

  // ---- 1.9 director: hands + intensity applied at once (one button takes them back), faces + moments = suggestions
  const AI = { applied: [], sugg: [], cfg: null, busy: false };
  const FA_AI = { quota: 'سهمیه‌ی رایگان Gemini پر شده (حدود ۱۵ بار در دقیقه / ۵۰۰ در روز) — کمی بعد یا فردا دوباره.', badkey: 'گوگل این کلید را قبول نکرد. کلیدهای قدیمی AIza (به‌خصوص «Unrestricted») از ۲۰۲۶ رد می‌شوند — در aistudio.google.com ← API keys یک کلید تازه بسازید (با AQ. شروع می‌شود).',
    net: 'اتصال به گوگل وسط راه قطع شد. Trilomo پراکسی تنظیمات، پراکسی سیستم، اتصال مستقیم و پورت‌های رایج VPN را امتحان کرد و به گوگل نرسید — VPN را روشن کنید (پراکسی سیستم یا TUN) یا آدرس پراکسی را در Trilomo › کلیدها و کتابخانه › Proxy بنویسید.', region: 'Gemini از این منطقه در دسترس نیست — VPN سیستم را روشن کنید.', http: 'Gemini خطا داد.', badjson: 'جواب Gemini قابل خواندن نبود.',
    nokey: 'اول کلید Gemini را وارد کنید (یا «پیشنهاد آفلاین»).', keyfmt: 'این شکل کلید Gemini نیست — کلید کامل را از aistudio.google.com ← API keys کپی کنید (با AQ. یا AIza شروع می‌شود).',
    model: 'این مدل Gemini برای این کلید در دسترس نیست — مدل دیگری انتخاب کنید.', busy: 'این مدل Gemini الان شلوغ است (خطای ۵۰۳) — کمی بعد، یا Flash-Lite.', range: 'بازه‌ی زمانی درست نیست (شروع باید قبل از پایان باشد).', perm: 'گوگل اجازه نداد (کلید محدود شده یا Gemini API در این پروژه فعال نیست) — یک کلید تازه در AI Studio بسازید.', nodata: 'اول لومو را بسازید (داده‌ای نیست).' };
  const aiErr = r => (FA_AI[r.err] || r.err || 'خطا') + (r.msg && !/^(nokey|nodata)$/.test(r.err) ? ' — گوگل: ' + String(r.msg).slice(0, 180) : '');
  const KIND_FA = { hand: 'دست', str: 'شدت', face: 'چهره', moment: 'لحظه', show: 'حضور' };
  const tParse = v => { const s0 = faNum(String(v || '').trim()); const m = /^(\d+):(\d+(?:\.\d+)?)$/.exec(s0); if (m) return +m[1] * 60 + +m[2]; const x = parseFloat(s0); return isNaN(x) ? null : x; };
  const tFmt = t => { t = Math.max(0, t || 0); const m = Math.floor(t / 60), x = t - m * 60; return m + ':' + (x < 10 ? '0' : '') + x.toFixed(1); };
  function buildAI() {
    const p = $('#pane-ai'); p.innerHTML = '';
    p.append(h('h4', null, 'کارگردان لومو'));
    p.append(h('p', { class: 'hint' }, 'دست‌ها و شدت حالت (و حضورهای تازه) خودکار اعمال می‌شوند — یک دکمه همه را برمی‌گرداند. چهره‌ها و لحظه‌های کارتونی فقط پیشنهادند — شما تأیید می‌کنید. انتخاب‌های خودتان دست نمی‌خورند.'));
    // 1.10.3: what to direct - the whole clip, a range, or only where Lumo is on screen now
    const scSel = h('select', null, h('option', { value: 'all' }, 'کل کلیپ'), h('option', { value: 'range' }, 'یک بازه‌ی زمانی'), h('option', { value: 'pres' }, 'فقط جاهایی که لومو الان هست'));
    const ta = h('input', { type: 'text', placeholder: '0:00', title: 'شروع (ثانیه یا دقیقه:ثانیه)' }), tb = h('input', { type: 'text', placeholder: '1:30', title: 'پایان' });
    const shw = h('input', { type: 'checkbox' });
    const rngRow = h('span', { class: 'dscope' }, 'از', ta, 'تا', tb,
      h('button', { class: 'small', title: 'ناحیه‌ی کار (work area) کامپ در افتر', onclick: () => { const c = S.comp, m = S.m; if (!c || !m || !c.wa) return; ta.value = tFmt(c.wa[0] - m.start); tb.value = tFmt(c.wa[0] + c.wa[1] - m.start); scSave(); } }, 'ناحیه‌ی کار افتر'),
      h('button', { class: 'small', title: 'از مکان فعلی تا ۳۰ ثانیه بعد', onclick: () => { ta.value = tFmt(S.t); tb.value = tFmt(Math.min(S.dur, S.t + 30)); scSave(); } }, 'از اینجا ۳۰ ثانیه'));
    const shwLab = h('label', { class: 'chk', title: 'Gemini تصمیم می‌گیرد لومو کِی و با چه ورود و خروجی بیاید (غلت، افتادن، دود…). جمله‌های خود لومو همیشه داخل حضورند.' }, shw, 'زمان آمدن و رفتن لومو را هم Gemini تعیین کند');
    const scSave = () => { const o = { m: scSel.value, a: ta.value, b: tb.value, s: shw.checked }; try { localStorage.setItem('ms_dscope', JSON.stringify(o)); } catch (e) {} rngRow.style.display = scSel.value === 'range' ? '' : 'none'; shwLab.style.display = scSel.value === 'pres' ? 'none' : ''; };
    try { const o = JSON.parse(localStorage.getItem('ms_dscope') || 'null'); if (o) { scSel.value = o.m || 'all'; ta.value = o.a || ''; tb.value = o.b || ''; shw.checked = !!o.s; } } catch (e) {}
    scSel.onchange = scSave; ta.onchange = scSave; tb.onchange = scSave; shw.onchange = scSave;
    p.append(h('div', { class: 'dscope' }, h('label', null, 'کارگردانی'), scSel, rngRow), h('div', { class: 'dscope' }, shwLab));
    PANES.dsc = { scSel, ta, tb, shw }; scSave();
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => runDirector('offline'), title: 'از روی کلمه‌ها، بدون اینترنت، فوری' }, 'پیشنهاد آفلاین'),
      PANES.aiGo = h('button', { class: 'primary', onclick: () => runDirector('gemini'), title: 'متن + صدا + فریم‌های پس‌زمینه‌ی کل بازه (تکه‌های ۳۰ ثانیه‌ای) به Gemini فرستاده می‌شود' }, '✨ کارگردان Gemini')));
    PANES.aiRes = h('div'); p.append(PANES.aiRes);
    p.append(h('h4', null, 'Gemini', PANES.aiHd = h('span', { class: 'dim' }, '')));
    // 1.10.3: the user picks the models
    const mSel = h('select', { style: 'direction:ltr' }), fSel = h('select', { style: 'direction:ltr' });
    const setM = () => api('/api/ai/model', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: mSel.value, fast: fSel.value }) }).then(r => { AI.cfg = r; syncAI(); toast('مدل‌ها: کارگردان ' + r.model + ' · دستورها و صحنه ' + r.fast, 'ok'); });
    mSel.onchange = setM; fSel.onchange = setM; PANES.aiM = mSel; PANES.aiFm = fSel;
    p.append(h('div', { class: 'row' }, h('label', null, 'مدل کارگردان'), mSel,
      h('button', { class: 'small', title: 'فهرست مدل‌هایی که این کلید اجازه دارد را از گوگل بگیر', onclick: async () => { toast('گرفتن فهرست مدل‌ها از گوگل…'); const r = await api('/api/ai/models', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); if (r.ai) AI.cfg = r.ai; syncAI(); if (r.ok) toast(fa(r.n) + ' مدل پیدا شد', 'ok'); else toast(aiErr(r), 'err'); } }, '🔄 فهرست مدل‌ها')));
    p.append(h('div', { class: 'row' }, h('label', null, 'مدل دستورها و صحنه'), fSel));
    p.append(h('p', { class: 'hint dim' }, 'Flash-Lite: سریع و سهمیه‌ی رایگان زیاد. Flash / Hydrogen: فکر بیشتر و کارگردانی دقیق‌تر، ولی سهمیه‌ی رایگانِ خیلی کمتر و کندتر. اگر مدل انتخابی شلوغ باشد، خودکار با Flash-Lite انجام می‌شود.'));
    let testBtn = null;
    const key = h('input', { type: 'password', placeholder: 'AQ.Ab…  یا  AIza…', style: 'flex:1;direction:ltr', autocomplete: 'off' });
    PANES.aiKey = key;
    p.append(h('div', { class: 'row' }, h('label', null, 'کلید API'), key,
      h('button', { class: 'small', onclick: async () => { const r = await api('/api/ai/key', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: key.value.trim() }) }); if (r.ok) { key.value = ''; AI.cfg = r; syncAI(); toast(r.hasKey ? 'کلید ذخیره شد (فقط روی همین کامپیوتر) — آزمایش اتصال…' : 'کلید پاک شد.', 'ok'); if (r.hasKey) testBtn.click(); } else toast(aiErr(r), 'err'); } }, 'ذخیره'),
      testBtn = h('button', { class: 'small', onclick: async () => { toast('آزمایش اتصال به Gemini…'); const r = await api('/api/ai/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); if (r.ok) toast('Gemini وصل است ✓', 'ok'); else toast(aiErr(r), 'err'); loadAI(); } }, 'آزمایش')));
    const ca = h('input', { type: 'checkbox' }), cf = h('input', { type: 'checkbox' });
    const sendSet = () => api('/api/ai/send', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ send: { audio: ca.checked, frames: cf.checked } }) }).then(r => { AI.cfg = r; syncAI(); });
    ca.onchange = sendSet; cf.onchange = sendSet; PANES.aiA = ca; PANES.aiF = cf;
    p.append(h('div', { class: 'row' }, h('label', { class: 'chk' }, ca, 'فرستادن صدا'), h('label', { class: 'chk' }, cf, 'فرستادن فریم‌های پس‌زمینه')));
    PANES.aiSt = h('p', { class: 'hint' }); p.append(PANES.aiSt);
    p.append(h('p', { class: 'hint dim' }, 'نسخه‌ی رایگان: گوگل از داده‌های فرستاده‌شده برای بهبود محصولاتش استفاده می‌کند. اتصال از VPN سیستم می‌گذرد. خالی بگذارید تا کلید Gemini خود Trilomo (تنظیمات › کلیدها) و مدل کار «دستیار کارگردان» (تنظیمات › مدل‌ها) به کار برود؛ کلیدی که این‌جا بدهید فقط برای لومو و فقط روی همین کامپیوتر (TrilomoData\\lumo\\ai.json) ذخیره می‌شود.'));
    loadAI();
    try { const o = JSON.parse(sessionStorage.getItem('ms_ai') || 'null'); if (o && (o.applied.length || o.sugg.length)) { AI.applied = o.applied; AI.sugg = o.sugg; AI.src = o.src; AI.info = o.info; fillAI(); } } catch (e) {}
  }
  async function loadAI() { try { AI.cfg = await api('/api/ai'); syncAI(); } catch (e) {} }
  function syncAI() {
    const c = AI.cfg; if (!c || !PANES.aiSt) return;
    PANES.aiSt.textContent = (c.hasKey ? (c.keyFrom === 'trilomo' ? 'کلید Trilomo (…' + c.tail + ')' : 'کلید ثبت شده (…' + c.tail + ')') : 'کلیدی ثبت نشده — فقط پیشنهاد آفلاین') + ' · امروز ' + fa(c.used) + ' از ' + fa(c.limit) + ' درخواست';
    PANES.aiA.checked = c.send.audio !== false; PANES.aiF.checked = c.send.frames !== false;
    PANES.aiGo.disabled = !c.hasKey || AI.busy;
    if (PANES.aiM) {
      const list = (c.models && c.models.length ? c.models : [[c.model, c.model]]).slice();
      for (const id of [c.model, c.fast]) if (id && !list.some(x => x[0] === id)) list.unshift([id, id]);
      const fill = (sel, cur) => { if (document.activeElement === sel) return; sel.innerHTML = ''; list.forEach(x => sel.append(h('option', { value: x[0] }, x[0] + (x[1] && x[1] !== x[0] ? '  (' + x[1] + ')' : '')))); sel.value = cur; };
      fill(PANES.aiM, c.model); fill(PANES.aiFm, c.fast);
      PANES.aiHd.textContent = c.model + (/flash-lite/.test(c.model) ? ' · رایگان' : '');
    }
  }
  function dirScope() {                        // 1.10.3: {mode, a, b, shows, existing} for the server
    const d = PANES.dsc; if (!d) return { mode: 'pres' };
    const mode = d.scSel.value, sc = { mode, shows: mode !== 'pres' && d.shw.checked };
    if (mode === 'range') {
      const a = tParse(d.ta.value), b = tParse(d.tb.value);
      if (a === null || b === null || b - a < 0.5) { toast(FA_AI.range + ' مثال: 0:20 تا 1:10', 'err'); return null; }
      sc.a = Math.max(0, a); sc.b = Math.min(S.dur || b, b);
    }
    const W = presWindows();
    sc.existing = W.map(w => [w.t, w.t + w.dur]);
    sc.always = !W.length;                        // Lumo is on screen all the time (no appearances yet)
    if (!sc.existing.length && !sc.shows) delete sc.existing;
    return sc;
  }
  const undoOp = a => a.k === 'show' ? { op: 'mkDel', t0: a.t } : { op: 'del', names: [a.k], t0: a.t };
  async function runDirector(mode) {
    if (!needM() || AI.busy) return;
    const sc = dirScope(); if (!sc) return;
    AI.busy = true; syncAI(); PANES.aiRes.innerHTML = '';
    const span = sc.mode === 'all' ? 'کل کلیپ' : sc.mode === 'range' ? tFmt(sc.a) + ' تا ' + tFmt(sc.b) : 'حضورهای فعلی لومو';
    PANES.aiRes.append(h('p', { class: 'hint' }, mode === 'gemini' ? 'Gemini (' + (AI.cfg && AI.cfg.model || '') + ') دارد ' + span + ' را می‌بیند و می‌شنود… (کلیپ بلند: تا یکی دو دقیقه)' : 'در حال پیشنهاد…'));
    const ignore = AI.applied.map(a => [a.k, a.t]);           // a new run replaces the previous automatic picks (not yours)
    if (AI.applied.length) { await cmd('batch', { label: 'Lumo: director (replace)', ops: AI.applied.slice().reverse().map(undoOp) }); AI.applied = []; sc.existing = presWindows().map(w => [w.t, w.t + w.dur]); sc.always = !sc.existing.length; }
    let r;
    try { r = await api('/api/ai/direct', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode, ignore, scope: sc }) }); }
    catch (e) { r = { ok: false, err: 'net', msg: String(e) }; }
    AI.busy = false; if (r.ai) AI.cfg = r.ai; syncAI();
    if (!r.ok) { PANES.aiRes.innerHTML = ''; toast(aiErr(r), 'err'); return; }
    if (r.fallback) toast((FA_AI[r.fallback] || r.fallback) + ' ← به‌جایش پیشنهاد آفلاین آمد.', 'err');
    const inf = r.info || {};
    if (inf.fellback) toast('مدل ' + inf.fellback + (inf.why === 'busy' ? ' شلوغ بود' : ' در دسترس نبود') + ' ← با ' + (inf.model || 'Flash-Lite') + ' انجام شد.', 'err');
    const items = r.items || [], auto = items.filter(x => x.auto), shows = auto.filter(x => x.kind === 'show');
    AI.sugg = items.filter(x => !x.auto).map(x => Object.assign({ st: '' }, x));
    AI.applied = []; AI.src = r.mode; AI.info = Object.assign({ span }, inf);
    const ops = [], meta = [];
    if (shows.length) {
      if (!(await materializeAuto())) { toast('حضورهای خودکار به مارکر تبدیل نشدند.', 'err'); return; }
      // "always on screen" + a range: outside the range Lumo stays as before (show markers replace "always")
      if (sc.always && sc.mode === 'range') {
        for (const g of [[0, sc.a], [sc.b, S.dur]]) if (g[1] - g[0] > 0.3) { ops.push({ op: 'mkAdd', t: snapFrame(g[0]), dur: Math.round((g[1] - g[0]) * 100) / 100, comment: 'show in=cut out=cut wave=0' }); meta.push({ k: 'show', t: snapFrame(g[0]), it: { kind: 'show', v: 'cut', out: 'cut', dur: g[1] - g[0], why: 'بیرون بازه: مثل قبل همیشه در صحنه' } }); }
      }
      for (const x of shows) { const t = snapFrame(x.t); ops.push({ op: 'mkAdd', t, dur: x.dur, comment: 'show in=' + x.v + ' out=' + x.out }); meta.push({ k: 'show', t, it: x }); }
    }
    for (const it of auto) {
      if (it.kind === 'show') continue;
      const t = snapFrame(it.t);
      ops.push(it.kind === 'hand' ? { op: 'pick', k: 'pose', v: it.v, t } : { op: 'num', k: 'str', v: it.v, t });
      meta.push({ k: it.kind === 'hand' ? 'pose' : 'str', t, it });
    }
    let n = 0;
    if (ops.length) {                              // 1.10.3: ONE trip to After Effects for all of them
      const rb = await cmd('batch', { label: 'Lumo: director', ops }, { quiet: true });
      const res = (rb.ok && rb.data && rb.data.res) || [];
      if (!rb.ok) toast(errMsg(rb), 'err');
      meta.forEach((m, i) => { if (res[i] && res[i].ok) { AI.applied.push(m); n++; } });
    }
    fillAI();
    const ns = AI.applied.filter(a => a.k === 'show').length;
    toast((ns ? fa(ns) + ' حضور · ' : '') + fa(n - ns) + ' دست / شدت اعمال شد' + (AI.sugg.length ? ' · ' + fa(AI.sugg.length) + ' پیشنهاد چهره / لحظه منتظر تأیید شماست' : '') + (S.m && S.m.auto ? '' : ' — «به‌روزرسانی»'), 'ok');
  }
  async function undoAI() {
    const r = AI.applied.length ? await cmd('batch', { label: 'Lumo: director (back)', ops: AI.applied.slice().reverse().map(undoOp) }) : { ok: true, data: { n: 0 } };
    const n = r.ok && r.data ? r.data.n : 0;
    AI.applied = []; fillAI(); toast(fa(n) + ' انتخاب خودکار برگشت.', 'ok');
  }
  async function takeAll(list) {               // 1.10.3: all approved suggestions in one trip
    const len = pref('spLen', C.SPECIAL_LEN);
    const ops = list.map(sg => sg.kind === 'face' ? { op: 'pick', k: 'face', v: sg.v, t: snapFrame(sg.t) } : { op: 'mkAdd', t: snapFrame(sg.t), dur: len, comment: 'face=' + sg.v });
    const r = await cmd('batch', { label: 'Lumo: director suggestions', ops });
    const res = (r.ok && r.data && r.data.res) || [];
    list.forEach((sg, i) => { if (res[i] && res[i].ok) sg.st = 'ok'; });
    fillAI();
  }
  async function takeSugg(sg) {
    const t = snapFrame(sg.t);
    if (sg.kind === 'face') await doPick('face', sg.v, t); else await doMarker('face=' + sg.v, pref('spLen', C.SPECIAL_LEN), t);
    sg.st = 'ok'; fillAI();
  }
  function fillAI() {
    const L = PANES.aiRes; if (!L) return; L.innerHTML = '';
    if (AI.applied.length) {
      const I = AI.info || {};
      L.append(h('h5', null, 'اعمال شد (' + (AI.src === 'gemini' ? 'Gemini' + (I.model ? ' · ' + I.model : '') : 'آفلاین') + (I.span ? ' · ' + I.span : '') + '): ' + fa(AI.applied.length)),
        I.pieces ? h('p', { class: 'hint dim' }, fa(I.pieces) + ' تکه دیده و شنیده شد · ' + fa(I.sec || 0) + ' ثانیه') : null,
        h('div', { class: 'btnrow' }, h('button', { class: 'small x', onclick: undoAI }, '↶ برگرداندن همه‌ی این‌ها')));
      const lst = h('div', { class: 'list' });
      AI.applied.forEach(a => lst.append(h('div', { class: 'it', onclick: () => jumpTo(a.t) }, h('span', { class: 't' }, tc(a.t)),
        h('span', { style: 'direction:ltr' }, a.it.kind === 'show' ? '▶ ' + a.it.v + ' → ' + a.it.out + ' (' + (Math.round(a.it.dur * 10) / 10) + 's)' : KIND_FA[a.it.kind] + ' ' + a.it.v), h('span', { class: 'dim' }, a.it.why || ''))));
      L.append(lst);
    }
    const open = AI.sugg.filter(x => !x.st);
    if (AI.sugg.length) {
      L.append(h('h5', null, 'پیشنهادها: ' + fa(open.length) + ' مانده'), open.length ? h('div', { class: 'btnrow' }, h('button', { class: 'small', onclick: () => takeAll(open) }, '✓ پذیرفتن همه'), h('button', { class: 'small', onclick: () => { open.forEach(sg => { sg.st = 'no'; }); fillAI(); } }, '✕ رد همه')) : null);
      const g = h('div', { class: 'list' });
      for (const sg of AI.sugg) {
        g.append(h('div', { class: 'it' + (sg.st ? ' dim' : ''), onclick: () => jumpTo(sg.t) },
          h('img', { src: THUMB.face(sg.v), style: 'width:34px;height:34px;border-radius:6px;background:#2a2b31' }),
          h('span', { class: 't' }, tc(sg.t)), h('span', { style: 'direction:ltr' }, (sg.kind === 'moment' ? '★ ' : '') + sg.v), h('span', { class: 'dim' }, sg.why || ''),
          sg.st ? h('span', { class: 'dim' }, sg.st === 'ok' ? '✓' : '✕') : [h('button', { class: 'small', title: 'بپذیر', onclick: e => { e.stopPropagation(); takeSugg(sg); } }, '✓'), h('button', { class: 'small x', title: 'رد', onclick: e => { e.stopPropagation(); sg.st = 'no'; fillAI(); } }, '✕')]));
      }
      L.append(g);
    }
    try { sessionStorage.setItem('ms_ai', JSON.stringify({ applied: AI.applied, sugg: AI.sugg, src: AI.src, info: AI.info, data: S.m && S.m.data })); } catch (e) {}
    if (!AI.applied.length && !AI.sugg.length) L.append(h('p', { class: 'hint' }, 'پیشنهادی نبود (شاید لومو در صحنه نیست یا همه‌جا انتخاب‌های خودتان است).'));
  }

  // ---- 1.9 command palette (Ctrl+K): Persian or English words, an optional time ("12", "1:05", "۱۲ ثانیه")
  const FA_SYN = {
    face: { normal: 'عادی معمولی', grumpy: 'بداخلاق اخمو', awkward: 'خجالت معذب', disappointed: 'ناامید غمگین دلخور', flattered: 'ذوق تعریف خوشش اومد سرخ',
      kawaii: 'کیوت بامزه ناز', scared: 'ترس ترسیده', creepy: 'چندش ترسناک مرموز', sleepy: 'خواب خواب‌آلود', gigachad: 'گیگاچد قوی', awkward_stare: 'زل خیره',
      shocked: 'تعجب شوکه شوک', excited: 'خوشحال هیجان شاد', smug: 'مغرور از خودراضی', angry: 'عصبانی خشم', crying: 'گریه', thinking: 'فکر متفکر', eyeroll: 'چشم‌چرخاندن بیخیال', gigachad_meme: 'گیگاچد میم',
      proud: 'مغرور افتخار فکت غلط به خودش می‌بالد', adoring: 'عاشق شیفته دلداده', beaming: 'نیش باز کیفور بی‌خبر توهین تعریف', curious: 'کنجکاو سرک',
      caught: 'لو رفت گیر افتاد خجالت', scheming: 'نقشه نقشه‌کش', ecstatic: 'ذوق مرگ سرمست', confused: 'گیج سردرگم تحت‌اللفظی', nervous: 'نگران ترسیده از موضوع',
      cozy: 'خواب‌آلود خونه آرام' },
    pose: { crossed: 'ضربدری دست به سینه', relaxed: 'آزاد راحت', wave: 'دست تکان بای سلام', point_cam: 'اشاره به بیننده تو', point_side: 'اشاره کنار', chin: 'چانه', shrug: 'شانه بالا نمیدونم',
      thumbs_up: 'لایک عالی', facepalm: 'کف دست به صورت', head_scratch: 'خاراندن سر', both_up: 'هر دو بالا هورا', explain: 'توضیح', point_left: 'اشاره چپ', point_up: 'اشاره بالا',
      point_down: 'اشاره پایین', think: 'فکر', count: 'شمردن', stop: 'ایست صبر کن', fist_pump: 'مشت هورا', hips: 'دست به کمر', come_here: 'بیا اینجا', present_both: 'معرفی',
      shh: 'ساکت هیس', point_self: 'خودم اشاره به خود' },
    moment: { grossup: 'نزدیک بزرگ', eyepop: 'چشم بیرون', rage: 'خشم انفجار', melt: 'آب شدن', squash: 'له شدن', hearts: 'قلب عاشق', crack: 'ترک', soul: 'روح' } };
  const faNum = x => String(x).replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/٫/g, '.');
  function palTime(q) {
    const s = faNum(q); let m = /(\d+):(\d+(?:\.\d+)?)/.exec(s); if (m) return { t: +m[1] * 60 + +m[2], rest: s.replace(m[0], ' ') };
    m = /(\d+(?:\.\d+)?)\s*(ثانیه|s\b|sec)?/.exec(s); if (m) return { t: +m[1], rest: s.replace(m[0], ' ') };
    return { t: null, rest: s };
  }
  function palCommands() {
    const L = [];
    const add = (label, words, run, img) => L.push({ label, words: (label + ' ' + (words || '')).toLowerCase(), run, img });
    C.DEF_FACES.forEach(n => add('چهره: ' + n, FA_SYN.face[n] || '', t => doPick('face', n, t), THUMB.face(n)));
    C.HANDS.forEach(n => add('دست: ' + n, FA_SYN.pose[n] || '', t => doPick('pose', n, t), THUMB.pose(n)));
    C.SPECIALS.forEach(s0 => add('لحظه‌ی کارتونی: ' + s0[0], (FA_SYN.moment[s0[0]] || '') + ' ' + (FA_SPEC[s0[0]] || ''), t => doMarker('face=' + s0[0], pref('spLen', C.SPECIAL_LEN), t), THUMB.face(s0[0])));
    PRES_KINDS.forEach(k => add('لومو بیاید (ورود: ' + k[1] + ')', 'حضور بیاد بیا ظاهر show ' + k[0], async t => { if (!needM() || !(await materializeAuto())) return; cmd('mkAdd', { t: snapFrame(t), dur: 3, comment: 'show in=' + k[0] + ' out=slide' }); }));
    add('پین به پس‌زمینه', 'پین بچسب دوربین pin', t => pinAt(t, false)); add('برداشتن پین', 'آنپین unpin', t => pinAt(t, true));
    add('به‌روزرسانی', 'update آپدیت رندر', () => doBuild(true)); add('ساخت لومو', 'build بساز', () => $('#bBuild').click());
    add('کارگردان آفلاین', 'پیشنهاد director', () => { tabTo('ai'); runDirector('offline'); }); add('کارگردان Gemini', 'هوش جمنای ai', () => { tabTo('ai'); runDirector('gemini'); });
    add('برو به زمان', 'پرش go', t => jumpTo(t)); add('پخش / توقف', 'play pause', () => S.playing ? pause() : play());
    add('واگرد', 'undo برگرد', () => $('#bUndo').click()); add('ازنو', 'redo', () => $('#bRedo').click());
    add('فریم دقیق افتر', 'عکس aeframe', () => $('#tAE').click()); add('بسته‌ی عیب‌یابی', 'diag مشکل لاگ گزارش', () => makeDiag());
    ['face:چهره', 'hand:دست', 'mouth:دهان', 'moods:حالت‌ها', 'moments:لحظه‌ها', 'light:نور', 'ai:کارگردان', 'script:متن', 'set:تنظیمات'].forEach(x => { const [id, fa0] = x.split(':'); add('تب ' + fa0, id, () => tabTo(id)); });
    add('راهنما', 'help کمک', () => $('#help').classList.remove('hide'));
    return L;
  }
  // ------------------------------------------------------------------ 1.10 «محیط هوشمند»: the picture behind Lumo
  // analysis (local / Gemini) -> stand spots, scene light, grain + depth blur, objects in front (cut + brush) -> After Effects
  const SCN = { res: null, busy: false, boxes: [], sel: new Set(), mode: '', drag: null, k: '' };
  function sceneBg() {
    if (!S.m) return null;
    const L = activeBg(S.m.start + S.t).filter(b => (b.kind === 'still' || b.kind === 'video') && b.file);
    return L[0] || null;
  }
  const sceneSt = b => b.kind === 'still' ? 0 : Math.round(Math.max(0, srcTime(b, S.m.start + S.t)) * 12) / 12;   // the 12 fps frames of /api/bg
  const bgM = b => RL.layerMatrix(b.a, b.p, b.s, b.r);
  function pic2comp(b, x, y) { return RL.apply(bgM(b), x * b.w, y * b.h); }
  function comp2pic(b, X, Y) {
    const M = bgM(b), det = M[0] * M[4] - M[1] * M[3] || 1e-9, dx = X - M[2], dy = Y - M[5];
    return [(M[4] * dx - M[1] * dy) / det / b.w, (-M[3] * dx + M[0] * dy) / det / b.h];
  }
  const picToCompH = (b, f) => { const M = bgM(b); return f * b.h * Math.hypot(M[1], M[4]); };   // part of the picture height -> comp px
  const LDIR = ['از راست', 'از بالا-راست', 'از بالا', 'از بالا-چپ', 'از چپ', 'از پایین-چپ', 'از پایین', 'از پایین-راست'];
  const lightName = a => LDIR[Math.round(((a % 360) + 360) % 360 / 45) % 8];
  const rgbHex = c => '#' + (c || [1, 1, 1]).map(v => Math.round(clamp(v, 0, 1) * 255).toString(16).padStart(2, '0')).join('');
  function buildScene() {
    const p = $('#pane-scene'); p.innerHTML = '';
    p.append(h('h4', null, 'محیط هوشمند', h('span', { class: 'dim' }, 'تصویر پشت لومو در همین لحظه')));
    PANES.scBg = h('p', { class: 'hint' }); p.append(PANES.scBg);
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => sceneAnalyze('local'), title: 'نور، دانه و تاری از روی خود تصویر — بدون اینترنت' }, 'تحلیل آفلاین'),
      PANES.scGo = h('button', { class: 'primary', onclick: () => sceneAnalyze('gemini'), title: 'یک فریم پس‌زمینه به Gemini فرستاده می‌شود: جای ایستادن، اندازه، نور، جاهای ممنوع و اشیای جلو' }, '✨ تحلیل با Gemini'),
      h('label', { class: 'chk', title: 'جاها، کادرها و جهت نور روی پیش‌نمایش' }, PANES.scShow = h('input', { type: 'checkbox', checked: true, onchange: () => { S.dirty = true; } }), 'نمایش روی تصویر')));
    PANES.scRes = h('div'); p.append(PANES.scRes);
    p.append(h('h4', null, 'هماهنگی با عکس', h('span', { class: 'dim' }, 'دانه و تاری روی لومو (و توپ و دود)')));
    C.CHAR_SL.filter(d => d[0] === 'Photo Grain %' || d[0] === 'Depth Blur').forEach(d => p.append(slider(d)));
    p.append(h('h4', null, 'رد شدن از پشت اشیا', h('span', { class: 'dim' }, 'گلدان، لبه‌ی میز… جلوی لومو')));
    p.append(h('p', { class: 'hint' }, 'اشیای جلو را تیک بزنید (یا با «کادر دستی» دورشان کادر بکشید) ← «برش» خودکار جدا می‌کند ← با قلم اصلاح و تأیید کنید. در افتر یک لایه‌ی «MASCOT front» روی لومو می‌نشیند (Ctrl+Z برمی‌گرداند).'));
    PANES.scFront = h('div', { class: 'scfront' }); p.append(PANES.scFront);
    p.append(h('div', { class: 'btnrow' },
      PANES.scBox = h('button', { class: 'tog small', onclick: () => sceneMode(SCN.mode === 'box' ? '' : 'box') }, '＋ کادر دستی'),
      h('button', { class: 'primary', onclick: sceneCut }, '✂ برش و ویرایش ماسک'),
      h('button', { class: 'small', onclick: () => maskEditor(SCN.k ? '/api/scene/mask?k=' + SCN.k + '&v=' + Date.now() : null), title: 'ماسک قبلی (یا خالی) فقط با قلم' }, '🖌 فقط قلم'),
      h('button', { class: 'small', onclick: async () => { if (!needM()) return; const r = await cmd('occ', { off: true }); if (r.ok) toast('اشیای جلو از افتر برداشته شد.', 'ok'); } }, 'حذف از افتر')));
    p.append(h('p', { class: 'hint dim' }, 'ماسک با حرکت دوربینِ لایه‌ی پس‌زمینه (پن، زوم، پین) همراه است. تکان دوربینِ داخل خود ویدیو (فیلم دستی) دنبال نمی‌شود — برای آن تصویر ثابت یا شات بی‌حرکت مناسب است.'));
    fillScene();
  }
  function sceneMode(m) {
    SCN.mode = m; const ov = $('#ovScene');
    if (ov) ov.style.pointerEvents = m ? 'auto' : 'none';
    if (PANES.scBox) PANES.scBox.classList.toggle('on', m === 'box');
    if (PANES.scPick) PANES.scPick.classList.toggle('on', m === 'pick');
    if (m === 'box') toast('روی پیش‌نمایش دور شیء کادر بکشید.');
    if (m === 'pick') toast('روی پیش‌نمایش جایی که پای لومو باید باشد کلیک کنید.');
    S.dirty = true;
  }
  async function sceneAnalyze(mode, force) {
    const b = sceneBg();
    if (!b) return toast(S.m ? FA_ERR.nobg : FA_ERR.nomascot, 'err');
    if (SCN.busy) return;
    SCN.busy = true; PANES.scRes.innerHTML = ''; PANES.scRes.append(h('p', { class: 'hint' }, mode === 'gemini' ? 'Gemini دارد تصویر را نگاه می‌کند… (۵ تا ۲۰ ثانیه)' : 'در حال تحلیل…'));
    let r; try { r = await api('/api/scene/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sid: b.sid, st: sceneSt(b), mode, force: !!force }) }); }
    catch (e) { r = { ok: false, err: 'net', msg: e.message }; }
    SCN.busy = false;
    if (!r.ok) { PANES.scRes.innerHTML = ''; toast(r.err === 'nokey' ? FA_AI.nokey : (FA_AI[r.err] ? aiErr(r) : errMsg(r)), 'err'); return; }
    if (r.aiErr) toast('Gemini: ' + aiErr({ err: r.aiErr, msg: r.aiMsg }) + ' — نتیجه‌ی آفلاین نشان داده شد.', 'err');
    r.bsid = b.sid; SCN.res = r; SCN.k = r.k; SCN.sel = new Set(); SCN.boxes = []; fillScene(); S.dirty = true;
    if (mode === 'gemini' && !r.aiErr) loadAI();
  }
  function fillScene() {
    const p = PANES.scRes; if (!p) return;
    const b = sceneBg();
    PANES.scBg.textContent = b ? 'پس‌زمینه: ' + b.name + (b.kind === 'still' ? ' (تصویر ثابت)' : ' (ویدیو — فریم ' + tc(sceneSt(b)) + ')') : (S.m ? 'زیر لومو در این لحظه تصویر یا ویدیویی نیست.' : 'لومو نیست.');
    if (PANES.scGo) PANES.scGo.disabled = !(AI.cfg && AI.cfg.hasKey);
    p.innerHTML = '';
    const r = SCN.res;
    fillFront();
    if (!r) return;
    if (b && r.bsid !== b.sid) p.append(h('p', { class: 'hint warn' }, 'این نتیجه برای پس‌زمینه‌ی دیگری است — دوباره تحلیل کنید.'));
    if (r.say) p.append(h('p', { class: 'hint' }, '«' + r.say + '»'));
    p.append(h('p', { class: 'hint dim' }, (r.mode === 'gemini' ? 'تحلیل Gemini' : 'تحلیل آفلاین') + (r.cached ? ' (ذخیره‌شده)' : '') + ' · ',
      h('a', { href: '#', onclick: e => { e.preventDefault(); sceneAnalyze(r.mode, true); } }, 'از نو')));
    // spots
    const sz = h('input', { type: 'checkbox', checked: pref('scSize', true), onchange: e => setPref('scSize', e.target.checked) });
    const pin = h('input', { type: 'checkbox', checked: pref('scPin', false), onchange: e => setPref('scPin', e.target.checked) });
    const bl = h('input', { type: 'checkbox', checked: pref('scBlur', true), onchange: e => setPref('scBlur', e.target.checked) });
    p.append(h('div', { class: 'scspots' }, r.spots.map((sp, i) => h('div', { class: 'row' },
      h('span', { class: 'spotn' }, fa(i + 1)),
      h('span', { class: 'grow hint' }, sp.guess ? 'حدس (تحلیل آفلاین جا پیشنهاد نمی‌دهد)' : (sp.why || 'جای مناسب'), sp.blur > 0 ? h('span', { class: 'dim' }, ' · کمی تار') : ''),
      h('button', { class: 'small', onclick: () => scenePlace(sp) }, 'اینجا بایستد')))));
    p.append(h('div', { class: 'btnrow' }, PANES.scPick = h('button', { class: 'tog small', onclick: () => sceneMode(SCN.mode === 'pick' ? '' : 'pick') }, '📍 جای دلخواه با کلیک'),
      h('label', { class: 'chk', title: 'قد لومو هم مثل پیشنهاد (پرسپکتیو)' }, sz, 'اندازه هم'),
      h('label', { class: 'chk', title: 'تاری عمق همان نقطه هم تنظیم شود' }, bl, 'تاری همان‌جا'),
      h('label', { class: 'chk', title: 'بعد از گذاشتن، به پس‌زمینه پین شود (حرکت دوربین)' }, pin, 'پین')));
    PANES.scOpt = { sz, pin, bl };
    // light
    const L = r.light || {};
    const arrow = h('canvas', { width: 44, height: 44, class: 'larrow' }); drawArrow(arrow, L.angle || 0, rgbHex(L.color));
    const mix = h('input', { type: 'range', min: 0, max: 100, step: 5, value: pref('scMix', 40), style: 'width:90px', title: 'چقدر از این نور با نور خودکار ترکیب شود' });
    const mixV = h('span', { class: 'dim' }, fa(mix.value) + '٪'); mix.oninput = () => { mixV.textContent = fa(mix.value) + '٪'; setPref('scMix', +mix.value); };
    p.append(h('h4', null, 'نور صحنه'), h('div', { class: 'row', style: 'align-items:center' }, arrow,
      h('div', { class: 'grow hint' }, 'نور ' + lightName(L.angle || 0) + ' (' + fa(Math.round(L.angle || 0)) + '°)' + (L.hard !== null && L.hard !== undefined ? (L.hard > 0.6 ? ' · سخت' : L.hard < 0.3 ? ' · نرم' : '') : ''),
        h('span', { class: 'swatchv', style: 'background:' + rgbHex(L.color) }), h('br'), 'ترکیب ', mix, ' ', mixV),
      h('button', { class: 'small', onclick: async () => { if (!needM()) return; const b2 = sceneBg(); const ang = (L.angle || 0) - (b2 ? b2.r || 0 : 0);
        const q = await cmd('scene', { light: { angle: ang, color: L.color, mix: +mix.value } }); if (q.ok) toast('نور صحنه روی لومو (ترکیب ' + fa(mix.value) + '٪) — در تب «نور» قابل تنظیم است.', 'ok'); } }, 'اعمال نور')));
    // grain + blur
    const g = r.grain || {}; const gp = Math.max(g.pct || 0, g.gemini ? Math.round(g.gemini * 40) : 0);
    SCN.grainPct = gp;
    p.append(h('div', { class: 'row', style: 'align-items:center' }, h('span', { class: 'grow hint' }, 'دانه‌ی تصویر: ' + fa(gp) + '٪'),
      h('button', { class: 'small', onclick: async () => { if (!needM()) return; const q = await cmd('scene', { grain: gp }); if (q.ok) toast('دانه‌ی عکس روی لومو: ' + fa(gp) + '٪', 'ok'); } }, 'اعمال دانه')));
    if (r.nocover && r.nocover.length) p.append(h('p', { class: 'hint' }, '⛔ نپوشاند: ' + r.nocover.map(o => o.what || '؟').join('، ')));
  }
  function fillFront() {
    const p = PANES.scFront; if (!p) return; p.innerHTML = '';
    const items = sceneBoxes();
    if (!items.length) { p.append(h('p', { class: 'hint dim' }, SCN.res && SCN.res.mode === 'gemini' ? 'Gemini شیء جلویی پیدا نکرد — کادر دستی بکشید.' : 'تحلیل Gemini اشیای جلو را پیدا می‌کند؛ یا کادر دستی بکشید.')); return; }
    for (const it of items) {
      const c = h('input', { type: 'checkbox', checked: SCN.sel.has(it.id), onchange: e => { if (e.target.checked) SCN.sel.add(it.id); else SCN.sel.delete(it.id); S.dirty = true; } });
      p.append(h('label', { class: 'chk' }, c, it.what, it.id[0] === 'm' ? h('a', { href: '#', class: 'dim', onclick: e => { e.preventDefault(); SCN.boxes = SCN.boxes.filter(x => x.id !== it.id); SCN.sel.delete(it.id); fillFront(); S.dirty = true; } }, ' ✕') : ''));
    }
  }
  function sceneBoxes() {
    const g = (SCN.res && SCN.res.front || []).map((o, i) => ({ id: 'g' + i, box: o.box, what: o.what || ('شیء ' + fa(i + 1)) }));
    return g.concat(SCN.boxes);
  }
  function drawArrow(cv, ang, col) {
    const x = cv.getContext('2d'), W = cv.width, c = W / 2, a = ang * Math.PI / 180;
    x.clearRect(0, 0, W, W); x.fillStyle = '#2a2b30'; x.beginPath(); x.arc(c, c, c - 1, 0, 7); x.fill();
    const sx = c + Math.cos(a) * (c - 5), sy = c - Math.sin(a) * (c - 5);         // the light source on the rim, rays to the middle
    x.strokeStyle = col; x.lineWidth = 3; x.beginPath(); x.moveTo(sx, sy); x.lineTo(c, c); x.stroke();
    x.fillStyle = col; x.beginPath(); x.arc(sx, sy, 5, 0, 7); x.fill();
  }
  async function scenePlace(sp) {
    if (!needM()) return;
    const b = sceneBg(); if (!b) return toast(FA_ERR.nobg, 'err');
    const foot = pic2comp(b, sp.x, sp.y), o = PANES.scOpt || {};
    const args = { foot: foot.map(v => Math.round(v * 100) / 100) };
    if ((!o.sz || o.sz.checked) && sp.h) args.h = Math.round(picToCompH(b, sp.h) * 10) / 10;
    if ((!o.bl || o.bl.checked) && sp.blur !== undefined) args.blur = Math.round(picToCompH(b, sp.blur) * 10) / 10;
    const r = await cmd('scene', args);
    if (!r.ok) return;
    if (o.pin && o.pin.checked) await cmd('pin', { t: snapFrame(S.t), layer: b.name });
    toast('لومو اینجا ایستاد' + (args.h ? ' (قد ' + fa(Math.round(args.h)) + ' پیکسل)' : '') + (args.blur ? ' · تاری ' + fa(args.blur) : '') + ' — Ctrl+Z برمی‌گرداند', 'ok');
  }
  async function sceneCut() {
    const b = sceneBg(); if (!b) return toast(S.m ? FA_ERR.nobg : FA_ERR.nomascot, 'err');
    const boxes = sceneBoxes().filter(it => SCN.sel.has(it.id)).map(it => it.box);
    if (!boxes.length) return toast('اول یک شیء را تیک بزنید یا کادر دستی بکشید.', 'err');
    toast('برش خودکار… (چند ثانیه)');
    const r = await api('/api/scene/cut', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sid: b.sid, st: sceneSt(b), boxes }) });
    if (!r.ok) return toast(errMsg(r), 'err');
    SCN.k = r.k; maskEditor(r.url);
  }
  // overlay on the preview: spots (feet + height), no-cover zones, objects in front, the box being drawn
  function drawSceneOv() {
    const ov = $('#ovScene'); if (!ov) return;
    const on = $('#pane-scene').classList.contains('on') && PANES.scShow && PANES.scShow.checked && S.comp;
    ov.classList.toggle('hide', !on); if (!on) return;
    const vr = view.getBoundingClientRect(), sr = $('#stage').getBoundingClientRect();
    ov.style.left = (vr.left - sr.left) + 'px'; ov.style.top = (vr.top - sr.top) + 'px'; ov.style.width = vr.width + 'px'; ov.style.height = vr.height + 'px';
    if (ov.width !== view.width || ov.height !== view.height) { ov.width = view.width; ov.height = view.height; }
    const x = ov.getContext('2d'), V = viewXf(), b = sceneBg(), r = SCN.res;
    x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, ov.width, ov.height);
    if (!b) return;
    const P = (px, py) => { const c = pic2comp(b, px, py); return [(c[0] - V.ox) * V.k, (c[1] - V.oy) * V.k]; };
    const rect = (bx, col, fill, dash) => { const a = P(bx[0], bx[1]), c = P(bx[2], bx[3]); x.setLineDash(dash || []); x.strokeStyle = col; x.lineWidth = 2;
      if (fill) { x.fillStyle = fill; x.fillRect(a[0], a[1], c[0] - a[0], c[1] - a[1]); } x.strokeRect(a[0], a[1], c[0] - a[0], c[1] - a[1]); x.setLineDash([]); };
    x.font = '600 ' + Math.max(11, Math.round(ov.width / 90)) + 'px Vazirmatn, Tahoma, sans-serif'; x.textBaseline = 'bottom';
    if (r && r.bsid === b.sid) {
      for (const o of r.nocover || []) { rect(o.box, '#ff5050', 'rgba(255,60,60,0.10)', [6, 4]); const a = P(o.box[0], o.box[1]); x.fillStyle = '#ff7070'; x.fillText('⛔ ' + (o.what || ''), a[0] + 4, a[1] + 18); }
      r.spots.forEach((sp, i) => {
        const f = P(sp.x, sp.y), top = P(sp.x, sp.y - (sp.h || 0.3));
        x.strokeStyle = 'rgba(80,255,140,0.9)'; x.lineWidth = 2; x.setLineDash([4, 4]); x.beginPath(); x.moveTo(f[0], f[1]); x.lineTo(top[0], top[1]); x.stroke(); x.setLineDash([]);
        x.beginPath(); x.ellipse(f[0], f[1], 18, 6, 0, 0, 7); x.stroke();
        x.fillStyle = '#50ff8c'; x.fillText(fa(i + 1), top[0] + 6, top[1] + 16);
      });
      if (r.light) {          // the light: an arrow from the side it comes from
        const a = r.light.angle * Math.PI / 180, cx = ov.width - 46, cy = 46, R = 30;
        x.fillStyle = 'rgba(0,0,0,0.45)'; x.beginPath(); x.arc(cx, cy, R + 8, 0, 7); x.fill();
        x.strokeStyle = rgbHex(r.light.color); x.lineWidth = 3; x.beginPath(); x.moveTo(cx + Math.cos(a) * R, cy - Math.sin(a) * R); x.lineTo(cx, cy); x.stroke();
        x.fillStyle = rgbHex(r.light.color); x.beginPath(); x.arc(cx + Math.cos(a) * R, cy - Math.sin(a) * R, 6, 0, 7); x.fill();
      }
    }
    for (const it of sceneBoxes()) { const s = SCN.sel.has(it.id); rect(it.box, s ? '#4db8ff' : 'rgba(77,184,255,0.6)', s ? 'rgba(77,184,255,0.18)' : null); const a = P(it.box[0], it.box[3]); x.fillStyle = '#7cc9ff'; x.fillText((s ? '☑ ' : '☐ ') + it.what, a[0] + 4, a[1] - 4); }
    if (SCN.drag) rect(SCN.drag, '#ffd84a', 'rgba(255,216,74,0.12)', [5, 3]);
  }
  function ovPic(e) {
    const ov = $('#ovScene'), rr = ov.getBoundingClientRect(), V = viewXf(), b = sceneBg();
    const cx = (e.clientX - rr.left) * ov.width / rr.width / V.k + V.ox, cy = (e.clientY - rr.top) * ov.height / rr.height / V.k + V.oy;
    return b ? comp2pic(b, cx, cy) : null;
  }
  {
    const ov = $('#ovScene');
    ov.addEventListener('pointerdown', e => {
      const p = ovPic(e); if (!p) return;
      if (SCN.mode === 'box') { SCN.drag = [p[0], p[1], p[0], p[1]]; SCN.drag0 = p; ov.setPointerCapture(e.pointerId); }
      else if (SCN.mode === 'pick') {
        sceneMode('');
        const b = sceneBg(), near = SCN.res && SCN.res.spots && SCN.res.spots.length ? SCN.res.spots.slice().sort((a, c) => Math.abs(a.y - p[1]) - Math.abs(c.y - p[1]))[0] : null;
        // the size follows the perspective of the nearest suggested spot (lower in the picture = closer = bigger)
        const hh = near && near.h ? near.h * clamp((p[1] - 0.35) / Math.max(0.05, near.y - 0.35), 0.3, 2.5) : 0;
        api('/api/scene/blur', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sid: b.sid, st: sceneSt(b), x: p[0], y: p[1] }) })
          .then(q => scenePlace({ x: p[0], y: p[1], h: hh, blur: q.ok ? q.blur : undefined }));
      }
      S.dirty = true; e.preventDefault();
    });
    ov.addEventListener('pointermove', e => { if (!SCN.drag) return; const p = ovPic(e); if (!p) return; SCN.drag = [Math.min(SCN.drag0[0], p[0]), Math.min(SCN.drag0[1], p[1]), Math.max(SCN.drag0[0], p[0]), Math.max(SCN.drag0[1], p[1])]; S.dirty = true; });
    ov.addEventListener('pointerup', () => {
      if (!SCN.drag) return; const d = SCN.drag.map(v => clamp(v, 0, 1)); SCN.drag = null;
      if (d[2] - d[0] > 0.01 && d[3] - d[1] > 0.01) { const id = 'm' + Date.now(); SCN.boxes.push({ id, box: d, what: 'کادر ' + fa(SCN.boxes.length + 1) }); SCN.sel.add(id); fillFront(); }
      sceneMode(''); S.dirty = true;
    });
  }
  // the mask editor: the frame with the mask in red; brush (+) / eraser, size, undo, clear -> saved for After Effects
  function maskEditor(maskUrl) {
    const b = sceneBg(); if (!b) return toast(S.m ? FA_ERR.nobg : FA_ERR.nomascot, 'err');
    const st = sceneSt(b), old = $('#maskEd'); if (old) old.remove();
    const disp = h('canvas', { class: 'mcv' }), mk = document.createElement('canvas'), mx = mk.getContext('2d');
    const E = { add: true, size: pref('mkSize', 28), show: true, undo: [], down: false, last: null };
    const size = h('input', { type: 'range', min: 3, max: 140, value: E.size, oninput: e => { E.size = +e.target.value; setPref('mkSize', E.size); sizeV.textContent = fa(E.size); } });
    const sizeV = h('span', { class: 'dim' }, fa(E.size));
    const bAdd = h('button', { class: 'tog on', onclick: () => tool(true), title: 'B' }, '🖌 قلم (اضافه)'), bEr = h('button', { class: 'tog', onclick: () => tool(false), title: 'E' }, '◻ پاک‌کن');
    const info = h('span', { class: 'dim' });
    const box = h('div', { class: 'box maskbox' },
      h('h3', null, 'ماسک اشیای جلو', h('span', { class: 'dim' }, ' — قرمز = جلوی لومو')),
      h('div', { class: 'btnrow' }, bAdd, bEr, h('label', null, 'اندازه ', size, ' ', sizeV),
        h('button', { class: 'small', onclick: () => undo(), title: 'Ctrl+Z' }, '↶ واگرد'),
        h('button', { class: 'small', onclick: () => { push(); mx.clearRect(0, 0, mk.width, mk.height); paint(); } }, 'پاک کردن همه'),
        h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: true, onchange: e => { E.show = e.target.checked; paint(); } }), 'نمایش ماسک'), info),
      h('div', { class: 'mwrap' }, disp),
      h('div', { class: 'btnrow', style: 'justify-content:flex-end' },
        h('button', { onclick: close }, 'انصراف'),
        h('button', { class: 'primary', onclick: save }, '✓ تأیید و اعمال در افتر')));
    const modal = h('div', { class: 'modal', id: 'maskEd' }, box);
    document.body.append(modal);
    const bgI = new Image(); let ready = false;
    bgI.onload = () => {
      mk.width = disp.width = bgI.naturalWidth; mk.height = disp.height = bgI.naturalHeight; ready = true;
      if (maskUrl) { const mi = new Image(); mi.onload = () => { fromLum(mi); paint(); }; mi.onerror = () => paint(); mi.src = maskUrl; } else paint();
    };
    bgI.onerror = () => toast('فریم پس‌زمینه بارگذاری نشد.', 'err');
    bgI.src = '/api/bg?sid=' + b.sid + '&st=' + st.toFixed(4) + '&w=960';
    function fromLum(mi) {          // white = object -> opaque white in the mask canvas (alpha carries the mask)
      const t = document.createElement('canvas'); t.width = mk.width; t.height = mk.height; const tx = t.getContext('2d'); tx.drawImage(mi, 0, 0, mk.width, mk.height);
      const d = tx.getImageData(0, 0, mk.width, mk.height); for (let i = 0; i < d.data.length; i += 4) { const v = d.data[i]; d.data[i] = d.data[i + 1] = d.data[i + 2] = 255; d.data[i + 3] = v; }
      mx.putImageData(d, 0, 0);
    }
    function paint() {
      if (!ready) return; const x = disp.getContext('2d'); x.globalAlpha = 1; x.globalCompositeOperation = 'source-over'; x.drawImage(bgI, 0, 0);
      if (E.show) { const t = document.createElement('canvas'); t.width = mk.width; t.height = mk.height; const tx = t.getContext('2d'); tx.drawImage(mk, 0, 0); tx.globalCompositeOperation = 'source-in'; tx.fillStyle = '#ff2a2a'; tx.fillRect(0, 0, t.width, t.height); x.globalAlpha = 0.55; x.drawImage(t, 0, 0); x.globalAlpha = 1; }
      const d = mx.getImageData(0, 0, mk.width, mk.height).data; let n = 0; for (let i = 3; i < d.length; i += 16) if (d[i] > 127) n++;
      info.textContent = 'پوشش: ' + fa(Math.round(n / (d.length / 16) * 100)) + '٪';
    }
    function tool(a) { E.add = a; bAdd.classList.toggle('on', a); bEr.classList.toggle('on', !a); }
    function push() { E.undo.push(mx.getImageData(0, 0, mk.width, mk.height)); if (E.undo.length > 30) E.undo.shift(); }
    function undo() { const d = E.undo.pop(); if (d) { mx.putImageData(d, 0, 0); paint(); } }
    const pos = e => { const rr = disp.getBoundingClientRect(); return [(e.clientX - rr.left) * disp.width / rr.width, (e.clientY - rr.top) * disp.height / rr.height]; };
    function stroke(a, c) {
      const rr = disp.getBoundingClientRect(), k = disp.width / rr.width;
      mx.globalCompositeOperation = E.add ? 'source-over' : 'destination-out'; mx.strokeStyle = '#fff'; mx.fillStyle = '#fff'; mx.lineCap = 'round'; mx.lineJoin = 'round'; mx.lineWidth = E.size * k;
      mx.beginPath(); mx.moveTo(a[0], a[1]); mx.lineTo(c[0], c[1]); mx.stroke(); mx.beginPath(); mx.arc(c[0], c[1], E.size * k / 2, 0, 7); mx.fill(); mx.globalCompositeOperation = 'source-over';
    }
    disp.addEventListener('pointerdown', e => { if (!ready) return; push(); E.down = true; E.last = pos(e); stroke(E.last, E.last); paint(); disp.setPointerCapture(e.pointerId); e.preventDefault(); });
    disp.addEventListener('pointermove', e => { if (!E.down) return; const p = pos(e); stroke(E.last, p); E.last = p; paint(); });
    disp.addEventListener('pointerup', () => { E.down = false; });
    function key(e) {
      if (!$('#maskEd')) return document.removeEventListener('keydown', key, true);
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.stopPropagation(); undo(); }
      else if (k === 'escape') { e.stopPropagation(); close(); }
      else if (k === 'b') { tool(true); e.stopPropagation(); } else if (k === 'e') { tool(false); e.stopPropagation(); }
      else if (k === '[' || k === ']') { E.size = clamp(E.size + (k === ']' ? 6 : -6), 3, 140); size.value = E.size; sizeV.textContent = fa(E.size); e.stopPropagation(); }
      else if (k === ' ') { e.preventDefault(); e.stopPropagation(); }
    }
    document.addEventListener('keydown', key, true);
    function close() { modal.remove(); document.removeEventListener('keydown', key, true); }
    async function save() {
      if (!ready) return; if (!needM()) return;
      const out = document.createElement('canvas'); out.width = mk.width; out.height = mk.height; const ox = out.getContext('2d');
      ox.fillStyle = '#000'; ox.fillRect(0, 0, out.width, out.height); ox.drawImage(mk, 0, 0);
      const r = await api('/api/scene/mask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sid: b.sid, st, png: out.toDataURL('image/png') }) });
      if (!r.ok) return toast(errMsg(r), 'err');
      if (r.area < 0.0005) { const q = await cmd('occ', { off: true }); if (q.ok) toast('ماسک خالی بود — لایه‌ی جلو برداشته شد.', 'ok'); close(); return; }
      const q = await cmd('occ', { layer: b.name, file: r.path });
      if (q.ok) { toast('اشیای جلو در افتر روی لومو نشستند (لایه‌ی «MASCOT front») — Ctrl+Z برمی‌گرداند.', 'ok'); close(); }
    }
    E.api = { undo, close, save, tool, paint, mk, disp, E };
    window.__maskEd = E.api;          // tests
  }
  function tabTo(id) { const b = document.querySelector('#tabs button[data-t="' + id + '"]'); if (b) b.click(); }
  const PAL = { list: [], sel: 0, all: null };
  function palOpen() { PAL.all = palCommands(); $('#pal').classList.remove('hide'); const i = $('#palIn'); i.value = ''; palFilter(); setTimeout(() => i.focus(), 10); }
  function palClose() { $('#pal').classList.add('hide'); }
  function palFilter() {
    const q0 = $('#palIn').value.trim(), { t, rest } = palTime(q0), toks = rest.toLowerCase().replace(/[،,]/g, ' ').split(/\s+/).filter(x => x && !/^(در|از|به|را|رو|ثانیه|بزن|کن|بکن|بذار|بگذار|the|at)$/.test(x));
    const sc = c => { let s0 = 0; for (const w of toks) { if (c.words.indexOf(w) >= 0) s0 += 2 + (c.words.indexOf(w) < 12 ? 1 : 0); else return -1; } return s0; };
    let L = PAL.all.map(c => [sc(c), c]).filter(x => x[0] >= 0).sort((a, b) => b[0] - a[0]).map(x => x[1]);
    if (!toks.length && t === null) L = PAL.all.filter(c => /^(به‌روزرسانی|لومو بیاید \(ورود: لغزیدن|پین به|کارگردان|برو به|بسته|تب کارگردان)/.test(c.label)).concat(PAL.all.filter(c => /^چهره/.test(c.label)).slice(0, 6));
    if (toks.length && t !== null && !L.length) L = [];
    PAL.t = t; PAL.list = L.slice(0, 40); PAL.sel = 0; PAL.q = q0;
    const box = $('#palList'); box.innerHTML = '';
    PAL.list.forEach((c, i) => box.append(h('div', { class: 'pi' + (i === 0 ? ' on' : ''), onclick: () => palRun(i) }, c.img ? h('img', { src: c.img }) : null, h('span', null, c.label), h('span', { class: 'k' }, t !== null ? '@ ' + tc(t) : ''))));
    if (q0 && AI.cfg && AI.cfg.hasKey) box.append(h('div', { class: 'pi' + (PAL.list.length ? '' : ' on'), onclick: () => palAsk() }, h('span', null, '✨ از Gemini بپرس: «' + q0 + '»'), h('span', { class: 'k' }, 'Gemini')));
    else if (q0 && !PAL.list.length) box.append(h('div', { class: 'pi dim' }, 'دستوری پیدا نشد (با کلید Gemini، جمله‌ی آزاد فارسی هم فهمیده می‌شود).'));
  }
  function palRun(i) { const c = PAL.list[i]; if (!c) return palAsk(); palClose(); const t = PAL.t !== null ? clamp(PAL.t, 0, S.dur || 1e9) : snapFrame(S.t); if (PAL.t !== null) jumpTo(t); c.run(t); }
  async function palAsk() {
    const q = PAL.q; if (!q || !AI.cfg || !AI.cfg.hasKey) return; palClose(); toast('Gemini: «' + q + '» …');
    const r = await api('/api/ai/command', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: q, t: snapFrame(S.t) }) });
    if (!r.ok) return toast(aiErr(r), 'err');
    const its = (r.items && r.items.items) || []; if (!its.length) return toast('Gemini کاری پیدا نکرد' + (r.items && r.items.say ? ': ' + r.items.say : ''), 'err');
    const desc = its.map(x => tc(x.t) + ' ' + (KIND_FA[x.kind] || (x.kind === 'show' ? 'حضور' : x.kind)) + ' ' + x.v + (x.dur ? ' (' + x.dur + 's)' : '')).join('\n');
    if (!confirm((r.items.say || 'این کارها انجام شود؟') + '\n\n' + desc)) return;
    for (const x of its) {
      const t = snapFrame(x.t);
      if (x.kind === 'face') await cmd('pick', { k: 'face', v: x.v, t }); else if (x.kind === 'hand') await cmd('pick', { k: 'pose', v: x.v, t });
      else if (x.kind === 'str') await cmd('num', { k: 'str', v: x.v, t }); else if (x.kind === 'moment') await cmd('mkAdd', { t, dur: x.dur || C.SPECIAL_LEN, comment: 'face=' + x.v });
      else if (x.kind === 'show') { if (await materializeAuto()) await cmd('mkAdd', { t, dur: x.dur || 3, comment: 'show in=' + x.v + ' out=slide' }); }
    }
    toast(fa(its.length) + ' کار انجام شد (واگرد = Ctrl+Z)', 'ok');
  }
  $('#bPal').onclick = palOpen;
  $('#palIn').addEventListener('input', palFilter);
  $('#palIn').addEventListener('keydown', e => {
    const n = $('#palList').children.length;
    if (e.key === 'Escape') { palClose(); e.stopPropagation(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); PAL.sel = clamp(PAL.sel + (e.key === 'ArrowDown' ? 1 : -1), 0, Math.max(0, n - 1)); [...$('#palList').children].forEach((x, i) => x.classList.toggle('on', i === PAL.sel)); const el = $('#palList').children[PAL.sel]; if (el) el.scrollIntoView({ block: 'nearest' }); }
    else if (e.key === 'Enter') { e.preventDefault(); if (PAL.sel < PAL.list.length) palRun(PAL.sel); else palAsk(); }
  });
  $('#pal').addEventListener('pointerdown', e => { if (e.target.id === 'pal') palClose(); });
  async function makeDiag() {
    toast('در حال ساخت بسته‌ی عیب‌یابی…');
    try { const r = await api('/api/diag', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); if (r.ok) toast('بسته ساخته شد: ' + r.path + ' — همین فایل را برای من بفرستید (کلید Gemini داخلش نیست).', 'ok'); else toast(r.msg || 'خطا', 'err'); }
    catch (e) { toast(String(e), 'err'); }
  }

  // ---- settings
  function buildSet() {
    const p = $('#pane-set'); p.innerHTML = '';
    p.append(h('h4', null, 'سبک لومو'));
    const stP = h('button', { class: 'tog', onclick: () => setStyle('photo') }, 'Photo (بافت واقعی)'), stC = h('button', { class: 'tog', onclick: () => setStyle('classic') }, 'Classic (کارتونی)');
    PANES.stP = stP; PANES.stC = stC; p.append(h('div', { class: 'btnrow' }, stP, stC));
    p.append(h('h4', null, 'جای لومو روی تصویر'));
    p.append(h('div', { class: 'btnrow' }, [['bl', 'پایین چپ'], ['bc', 'پایین وسط'], ['br', 'پایین راست'], ['c', 'وسط']].map(x => h('button', { onclick: () => { if (needM()) cmd('place', { where: x[0] }); } }, x[1]))));
    const size = h('input', { type: 'number', min: 5, max: 400, step: 1, style: 'width:70px;direction:ltr' });
    size.onchange = () => { if (needM()) cmd('size', { v: +size.value }); };
    const flip = h('input', { type: 'checkbox' }); flip.onchange = () => { if (needM()) cmd('flip', { on: flip.checked }); };
    PANES.size = size; PANES.flip = flip;
    p.append(h('div', { class: 'row' }, h('label', null, 'اندازه (٪)'), size, h('label', { class: 'chk' }, flip, 'آینه (رو به طرف دیگر)')));
    p.append(h('h4', null, 'صدا و حضور', h('span', { class: 'dim' }, 'برای همین صدا · بعد «به‌روزرسانی»')));
    const vIn = h('input', { type: 'text', placeholder: 'F:\\...\\voices', style: 'flex:1;direction:ltr', title: 'پوشه‌ای با یک زیرپوشه برای هر گوینده (lumo ، narrator …) که فایل‌های تکه‌ای VoxCPM داخلش است' });
    vIn.onchange = () => { if (needM()) cmd('voices', { path: vIn.value.trim() }).then(r => r.ok && toast('پوشه‌ی صداها ذخیره شد — «به‌روزرسانی».', 'ok')); };
    const pSel = h('select', null, h('option', { value: 'always' }, 'لومو همیشه در صحنه'), h('option', { value: 'auto' }, 'خودکار: فقط دور جمله‌های خودش'));
    pSel.onchange = () => { if (needM()) cmd('voices', { presence: pSel.value }).then(r => r.ok && toast(pSel.value === 'auto' ? 'خودکار: کمی قبل از جمله‌اش می‌آید و بعد با دست تکان دادن می‌رود — «به‌روزرسانی».' : 'لومو همیشه در صحنه — «به‌روزرسانی».', 'ok')); };
    const lIn = h('input', { type: 'text', placeholder: 'lumo', style: 'width:90px;direction:ltr', title: 'اسم زیرپوشه / برچسب متن لومو (خالی = هر اسمی که lumo دارد)' });
    lIn.onchange = () => { if (needM()) cmd('voices', { lumo: lIn.value.trim() }); };
    PANES.vIn = vIn; PANES.pSel = pSel; PANES.lIn = lIn;
    p.append(h('div', { class: 'row' }, h('label', null, 'پوشه‌ی صداها'), vIn));
    p.append(h('div', { class: 'row' }, h('label', null, 'حضور لومو'), pSel, h('label', null, 'اسم لومو'), lIn));
    p.append(h('p', { class: 'hint' }, 'بدون پوشه‌ی صداها: اگر متن برچسب «LUMO:» / «NARRATOR:» داشته باشد از همان استفاده می‌شود. مارکرهای show روی صدا (لاین «حضور لومو») همیشه مقدم‌اند.'));
    p.append(h('h4', null, 'لب‌خوانی', h('span', { class: 'dim' }, 'برای ساخت / به‌روزرسانی')));
    const num = (k, lb, tip) => { const i = h('input', { type: 'number', step: 0.05, style: 'width:70px;direction:ltr', title: tip }); i.onchange = () => cmd('opts', { [k]: i.value }); PANES['o_' + k] = i; return h('div', { class: 'row' }, h('label', null, lb), i, h('span', { class: 'dim' }, tip)); };
    p.append(num('lip', 'جابه‌جایی لب (ثانیه)', 'منفی = دهان زودتر'), num('blink', 'پلک زدن', '۱ = عادی، ۰ = هرگز'), num('trans', 'گذار چهره (ثانیه)', 'مدت عوض شدن چهره'), num('exg', 'اغراق دهان', '۰٫۵ آرام … ۱٫۵ کارتونی'));
    p.append(h('h4', null, 'پیش‌نمایش'));
    const sel = (k, opts, d, onch) => { const s = h('select', null, opts.map(o => h('option', { value: o[0], selected: String(pref(k, d)) === String(o[0]) }, o[1]))); s.onchange = () => { setPref(k, isNaN(+s.value) ? s.value : +s.value); onch && onch(); }; return s; };
    p.append(h('div', { class: 'row' }, h('label', null, 'کیفیت نقاشی'), sel('passSize', [[512, 'معمولی (512 — سریع)'], [1024, 'کامل (1024)']], 512, () => { S.passSize = pref('passSize', 512); IMG.clear(); S.lastPasses = null; S.dirty = true; })));
    p.append(h('div', { class: 'row' }, h('label', null, 'کیفیت پس‌زمینه'), sel('bgW', [[640, '640'], [960, '960'], [1280, '1280'], [1920, '1920']], 960, () => { S.bgW = pref('bgW', 960); S.dirty = true; })));
    const chk = (k, d, lb, tip, onch) => { const c = h('input', { type: 'checkbox', checked: pref(k, d) }); c.onchange = () => { setPref(k, c.checked); onch && onch(); S.dirty = true; }; return h('div', { class: 'row', title: tip || '' }, h('label', { class: 'chk' }, c, lb)); };
    p.append(chk('autoPrep', true, 'آماده‌سازی خودکار پس‌زمینه', 'فریم‌های ویدیوی زیر لومو یک بار کوچک و ذخیره می‌شوند = پخش و جابه‌جایی روان'));
    PANES.prep = h('span', { class: 'dim' });
    p.append(h('div', { class: 'row' }, h('button', { onclick: () => startPrep(false) }, 'آماده‌سازی پس‌زمینه الان'), PANES.prep));
    p.append(chk('syncAE', true, 'زمان افتر را همراه کن', 'جابه‌جایی مکان‌نما اینجا، مکان‌نمای افتر را هم جابه‌جا می‌کند'));
    p.append(chk('followAE', true, 'دنبال کردن زمان افتر', 'اگر در افتر مکان‌نما را جابه‌جا کنید، اینجا هم می‌آید'));
    p.append(chk('lightInfo', false, 'نمایش اعداد نور روی پیش‌نمایش'));
    p.append(chk('relight', true, 'نورپردازی زنده در پیش‌نمایش', 'خاموش = نقاشی اصلی بدون نور (سریع‌تر روی سیستم ضعیف)'));
    p.append(h('h4', null, 'نگه‌داری'));
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => cmd('open', { what: 'data' }) }, 'باز کردن پوشه‌ی داده'),
      h('button', { onclick: () => { if (confirm('همه‌ی نقاشی‌های این لومو پاک و در به‌روزرسانی بعدی دوباره کشیده شوند (چند دقیقه)؟')) cmd('rerender').then(r => r.ok && toast('پاک شد — «به‌روزرسانی» بزنید.', 'ok')); } }, 'کشیدن دوباره‌ی همه'),
      h('button', { onclick: () => cmd('open', { what: 'guide' }) }, 'راهنما (README_FA)'),
      h('button', { onclick: () => makeDiag(), title: 'لاگ‌ها + وضعیت + فایل‌های داده‌ی این صدا در یک zip روی دسکتاپ (بدون کلید Gemini)' }, 'بسته‌ی عیب‌یابی')));
    PANES.about = h('p', { class: 'hint', style: 'direction:ltr;text-align:left' }); p.append(PANES.about);
  }
  async function setStyle(s) {
    if (!needM()) return; if (S.m.style === s) return;
    const rb = confirm('لومو الان به ' + (s === 'photo' ? 'Photo' : 'Classic') + ' عوض شود؟ (انتخاب‌ها می‌مانند، در پس‌زمینه انجام می‌شود)');
    const r = await cmd('style', { s, rebuild: rb }); if (r.ok) toast(rb ? 'تغییر سبک شروع شد.' : 'سبک ذخیره شد: در ساخت بعدی.', 'ok');
  }
  async function startPrep(auto) {
    if (!S.m) return;
    if (S.prep && S.prep.run) return;
    const key = S.m.data + '|' + S.bgW;
    if (auto && S.prepFor === key) return; S.prepFor = key;
    try { await api('/api/bgprep', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ w: S.bgW }) }); } catch (e) {}
  }
  function syncSet() {
    if (!S.st) return;
    const m = S.m;
    if (m && PANES.stP) { PANES.stP.classList.toggle('on', m.style !== 'classic'); PANES.stC.classList.toggle('on', m.style === 'classic'); }
    if (m && m.tf && PANES.size && document.activeElement !== PANES.size) { PANES.size.value = Math.round(Math.abs(m.tf.s[1])); PANES.flip.checked = m.tf.s[0] < 0; }
    if (m && PANES.vIn) { if (document.activeElement !== PANES.vIn) PANES.vIn.value = m.voices || ''; if (document.activeElement !== PANES.lIn) PANES.lIn.value = m.lumoSpk || ''; PANES.pSel.value = m.presence === 'auto' ? 'auto' : 'always'; }
    const o = S.st.opts || {}; for (const k of ['lip', 'blink', 'trans', 'exg']) { const i = PANES['o_' + k]; if (i && document.activeElement !== i && o[k] !== undefined) i.value = o[k]; }
    const pr = S.prep; if (PANES.prep && pr) PANES.prep.textContent = pr.run ? 'در حال آماده‌سازی… ' + fa(Math.min(99, Math.round(pr.done / Math.max(1, pr.total) * 100))) + '٪' : (pr.msg === 'ok' ? 'آماده ✓' : (pr.msg || ''));
    if (PANES.about) PANES.about.textContent = 'Studio ' + C.VERSION + ' · panel ' + (S.st.v || '?') + ' · After Effects ' + (S.st.ae || '?') + '\nbridge: ' + ((S.srv && S.srv.bridge) || '') + '\ntool: ' + (S.st.tool || '');
  }
  function refreshPanes() {
    if (!S.m) return;
    for (const g of [PANES.faceG, PANES.eyesG, PANES.poseG, PANES.hLG, PANES.hRG, PANES.gLG, PANES.gRG, PANES.msetG, PANES.mouthG]) if (g) markCur(g);
    const ctl = S.m.ctl || {};
    if (PANES.df && document.activeElement !== PANES.df) PANES.df.value = C.DEF_FACES[Math.max(0, Math.round(ctl['Default Face'] || 1) - 1)] || 'normal';
    if (PANES.dh && document.activeElement !== PANES.dh) PANES.dh.value = C.HANDS[Math.max(0, Math.round(ctl['Default Hand'] || 1) - 1)] || 'crossed';
    for (const [g, n] of [[PANES.faceG, 'Default Face'], [PANES.poseG, 'Default Hand']]) if (g) { const list = n === 'Default Face' ? C.DEF_FACES : C.HANDS, dv = list[Math.max(0, Math.round(ctl[n] || 1) - 1)]; for (const c of g.children) c.classList.toggle('def', c.dataset.v === dv); }
    const sv = curVal('str'); if (PANES.str && typeof sv === 'number' && document.activeElement !== PANES.str) { PANES.str.value = sv; PANES.strV.textContent = Math.round(sv) + '%'; }
    drawLook(); fillMyMoods(); fillMarkers(); fillPres(); syncLight(); syncSet();
  }
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
    document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.pane').forEach(x => x.classList.toggle('on', x.id === 'pane-' + b.dataset.t));
    setPref('tab', b.dataset.t); refreshPanes(); SCR.curRow = null;
    if (b.dataset.t === 'scene') fillScene(); else if (SCN.mode) sceneMode(''); S.dirty = true;
  });

  // ------------------------------------------------------------------ images (passes, background frames)
  const IMG = new Map(), IQ = []; let iActive = 0; const IMAX = 4;
  function img(url, low) {        // pictures are loaded 4 at a time, the newest wanted first
    let e = IMG.get(url);
    if (e) { IMG.delete(url); IMG.set(url, e); if (!low && e.q) { const i = IQ.indexOf(e); if (i >= 0) { IQ.splice(i, 1); IQ.push(e); } } return e; }
    e = { im: new Image(), ok: false, err: false, url, q: true };
    e.p = new Promise(res => { e.res = res; });
    e.im.onload = () => { e.ok = true; S.dirty = true; iDone(e); };
    e.im.onerror = () => { e.err = true; iDone(e); };
    IMG.set(url, e);
    if (low) IQ.unshift(e); else IQ.push(e);       // the newest wanted picture first
    while (IQ.length > 160) { const d = IQ.shift(); IMG.delete(d.url); }
    iPump();
    while (IMG.size > 700) { const k = IMG.keys().next().value, d = IMG.get(k); if (d.q) { const i = IQ.indexOf(d); if (i >= 0) IQ.splice(i, 1); } IMG.delete(k); }
    return e;
  }
  function iDone(e) { iActive = Math.max(0, iActive - 1); e.res(e); iPump(); }
  function iPump() { while (iActive < IMAX && IQ.length) { const e = IQ.pop(); e.q = false; iActive++; e.im.src = e.url; } }
  const passUrl = (n, i) => '/api/pass?n=' + n + '&i=' + i + '&s=' + S.passSize + '&g=' + S.gen;
  function passesAt(fr, flat, low) {
    const mp = S.map; if (!mp || !mp.c) return null;
    const ci = mp.c[fr], gi = mp.g ? mp.g[fr] : ci, out = {}; let ok = true;
    for (const n of RL.PASSES_C) { if (flat && n !== 'C_original') continue; const u = passUrl(n, ci), e = img(u, low); if (e.ok) out[n] = [u, e.im]; else ok = false; }
    if (!flat) for (const n of RL.PASSES_G) { const u = passUrl(n, gi), e = img(u, low); if (e.ok) out[n] = [u, e.im]; else ok = false; }
    return ok ? out : null;
  }
  function prefetch(t0) {
    const mp = S.map; if (!mp) return;
    const f0 = frameOf(t0), n = Math.min(mp.n - 1, f0 + Math.round(mp.fps * 1.2)), flat = !pref('relight', true);
    let seenC = new Set(), k = 0;
    for (let f = n; f >= f0 && k < 40; f--) { const c = mp.c[f]; if (seenC.has(c)) continue; seenC.add(c); passesAt(f, flat, true); k++; }
    if (S.m) for (const b of activeBg(S.m.start + t0)) if (b.kind === 'video') for (let i = 12; i >= 1; i--) bgImg(b, S.m.start + t0 + i / 12, true);
  }

  // ------------------------------------------------------------------ preview
  const view = $('#view'); let R = null;
  try { R = new RL.Relight(view); } catch (e) { console.warn(e); toast('WebGL در این مرورگر کار نمی‌کند — پیش‌نمایش بدون نور.', 'err'); }
  const bgC = document.createElement('canvas'), bgX = bgC.getContext('2d');
  const audio = new Audio(); audio.preload = 'auto';
  audio.onerror = () => { if (S.audioF) { S.audioBad = true; } };
  audio.oncanplay = () => { S.audioBad = false; };
  $('#tVol').oninput = e => { audio.volume = +e.target.value; setPref('vol', audio.volume); };
  audio.volume = pref('vol', 1); $('#tVol').value = audio.volume;
  $('#tRate').onchange = e => { audio.playbackRate = +e.target.value; S.rate = +e.target.value; if (S.playing) { S.playV0 = S.t; S.playT0 = now(); } };
  S.rate = 1;

  function activeBg(ct) { return ((S.m && S.m.bg) || []).filter(b => ct >= b.inp - 1e-6 && ct < b.outp); }
  function srcTime(b, ct) {
    if (b.remap && b.rmk && b.rmk.length) { const v = interpKeys(b.rmk, ct); return typeof v === 'number' ? v : 0; }
    return (ct - b.start) * 100 / (b.stretch || 100);
  }
  function bgImg(b, ct, low) {
    if (b.kind === 'still') return img('/api/bg?sid=' + b.sid + '&st=0&w=' + S.bgW, low);
    const st = Math.max(0, srcTime(b, ct)), idx = Math.round(st * 12);
    return img('/api/bg?sid=' + b.sid + '&st=' + (idx / 12).toFixed(4) + '&w=' + S.bgW, low);
  }
  function viewXf() {                // comp px -> canvas px (zoom on the mascot with Z)
    const W = view.width, k0 = W / S.comp.w;
    if (!S.zoom || !S.m || !S.m.tf) return { k: k0, ox: 0, oy: 0 };
    const tf = S.m.tf, M = RL.layerMatrix(tf.a, tf.p, tf.s, tf.r), B = C.BODY;
    const pts = [[B.x0, B.y0], [B.x1, B.y0], [B.x0, B.y1], [B.x1, B.y1]].map(p => RL.apply(M, p[0], p[1]));
    let x0 = Math.min(...pts.map(p => p[0])), x1 = Math.max(...pts.map(p => p[0])), y0 = Math.min(...pts.map(p => p[1])), y1 = Math.max(...pts.map(p => p[1]));
    const pad = 0.12 * (y1 - y0); x0 -= pad; x1 += pad; y0 -= pad; y1 += pad;
    const k = Math.min(W / (x1 - x0), view.height / (y1 - y0));
    return { k, ox: (x0 + x1) / 2 - W / k / 2, oy: (y0 + y1) / 2 - view.height / k / 2 };
  }
  function sizeView() {
    const st = $('#stage'), cw = st.clientWidth - 8, ch = st.clientHeight - 8;
    if (!S.comp || cw < 50 || ch < 50) return;
    const ar = S.comp.w / S.comp.h; let w = cw, hh = cw / ar; if (hh > ch) { hh = ch; w = ch * ar; }
    view.style.width = Math.floor(w) + 'px'; view.style.height = Math.floor(hh) + 'px';
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.round(Math.min(S.comp.w, w * dpr)), H = Math.round(W / ar);
    if (view.width !== W || view.height !== H) { if (R) R.resize(W, H); else { view.width = W; view.height = H; } bgC.width = W; bgC.height = H; S.bgKey = ''; S.dirty = true; }
  }
  function drawChecker(x, W, H) { const s = 24; for (let y = 0; y < H; y += s) for (let xx = 0; xx < W; xx += s) { x.fillStyle = ((xx / s + y / s) & 1) ? '#5a5a5a' : '#7a7a7a'; x.fillRect(xx, y, s, s); } }
  function drawBg(t, V) {
    const W = bgC.width, H = bgC.height, ct = S.m ? S.m.start + t : (S.comp ? S.comp.time : 0), mode = $('#bgMode').value;
    const parts = [mode, W, H, V.k.toFixed(4), V.ox.toFixed(1), V.oy.toFixed(1)];
    let needAE = false; const draw = [];
    if ((mode === 'auto' || mode === 'ae') && S.m) {
      const L = activeBg(ct).slice().reverse();
      for (const b of L) {
        if (b.kind === 'video' || b.kind === 'still') {
          const e = b.file ? bgImg(b, ct) : null;
          let im = e && e.ok ? e.im : S.bgLast[b.sid];
          if (e && e.ok) S.bgLast[b.sid] = e.im;
          if (e && e.err) { needAE = true; continue; }
          parts.push(b.sid + ':' + (e ? e.im.src : '') + ':' + (e && e.ok ? 1 : 0) + ':' + b.p + b.s + b.r + b.o);
          if (im) draw.push([b, im]);
        } else if (b.kind === 'solid') { parts.push('s' + b.color + b.p + b.s); draw.push([b, null]); }
        else needAE = true;
      }
    }
    S.needAE = needAE || mode === 'ae';
    const ae = S.needAE && !S.playing ? aeFrameFor(ct) : null;
    if (ae) parts.push('ae:' + ae.src);
    const key = parts.join('|');
    if (key === S.bgKey) return false;
    S.bgKey = key;
    const x = bgX; x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1;
    x.fillStyle = mode === 'grey' ? '#6b6c70' : '#1d1e22'; x.fillRect(0, 0, W, H);
    if (mode === 'check') drawChecker(x, W, H);
    if (ae) { x.setTransform(V.k, 0, 0, V.k, -V.ox * V.k, -V.oy * V.k); x.drawImage(ae, 0, 0, S.comp.w, S.comp.h); S.aeShown = true; }
    else {
      S.aeShown = false;
      for (const [b, im] of draw) {
        const M = RL.layerMatrix(b.a, b.p, b.s, b.r);
        x.setTransform(V.k * M[0], V.k * M[3], V.k * M[1], V.k * M[4], V.k * (M[2] - V.ox), V.k * (M[5] - V.oy));
        x.globalAlpha = clamp((b.o === undefined ? 100 : b.o) / 100, 0, 1);
        if (im) x.drawImage(im, 0, 0, b.w, b.h); else { const c = b.color || [0, 0, 0]; x.fillStyle = 'rgb(' + c.map(v => Math.round(v * 255)).join(',') + ')'; x.fillRect(0, 0, b.w, b.h); }
      }
    }
    x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1;
    // the automatic light reads the video under the mascot (not our grey / checker)
    if ((mode === 'auto' || mode === 'ae') && draw.length) {
      const tmp = document.createElement('canvas'); tmp.width = 64; tmp.height = 40; const tx = tmp.getContext('2d');
      tx.fillStyle = 'rgba(0,0,0,0)'; tx.clearRect(0, 0, 64, 40);
      for (const [b, im] of draw) {
        const M = RL.layerMatrix(b.a, b.p, b.s, b.r), k = 64 / S.comp.w;
        tx.setTransform(k * M[0], k * M[3], k * M[1], k * M[4], k * M[2], k * M[5]);
        if (im) tx.drawImage(im, 0, 0, b.w, b.h); else { const c = b.color || [0, 0, 0]; tx.fillStyle = 'rgb(' + c.map(v => Math.round(v * 255)).join(',') + ')'; tx.fillRect(0, 0, b.w, b.h); }
      }
      S.probe = RL.probeLight(tx.getImageData(0, 0, 64, 40), S.comp.w, S.comp.h); S.noBgLight = !S.probe;
    } else if (mode !== 'auto') { /* keep the last probe (grey / checker / AE frame) */ }
    else { S.probe = null; S.noBgLight = true; }
    if (R) R.setBackground(bgC);
    return true;
  }
  function aeFrameFor(ct) {
    const f = Math.round(ct * fps()), key = f;
    const e = S.aeFrames.get(key);
    if (e && e.ok) return e.im;
    if (!e && S.ae === 'ok' && !S.playing && now() - S.localAt > 400 && !S.aeBusy) {
      S.aeBusy = true;
      const ent = { im: new Image(), ok: false }; S.aeFrames.set(key, ent);
      ent.im.onload = () => {
        ent.ok = true; S.aeBusy = false; S.dirty = true; S.bgKey = '';
        if (!S.darkChecked) {          // colour-managed projects: After Effects saves a very dark (linear) frame
          S.darkChecked = true;
          try { const c = document.createElement('canvas'); c.width = 32; c.height = 18; const x = c.getContext('2d'); x.drawImage(ent.im, 0, 0, 32, 18);
            const d = x.getImageData(0, 0, 32, 18).data; let mx = 0, sum = 0; for (let i = 0; i < d.length; i += 4) { const l = (d[i] + d[i + 1] + d[i + 2]) / 3; sum += l; mx = Math.max(mx, l); }
            if (mx < 40 && sum / (d.length / 4) < 12) toast('فریم افتر خیلی تیره است: پروژه «Color Management» دارد و افتر فریم را خطی ذخیره می‌کند. برای پیش‌نمایش «پس‌زمینه: ویدیوی شما (زنده)» را انتخاب کنید (دقیق است).', 'err');
          } catch (e) {}
        }
      };
      ent.im.onerror = () => { S.aeBusy = false; S.aeFrames.delete(key); };
      ent.im.src = '/api/aeframe?ct=' + (f / fps()).toFixed(4) + '&w=' + Math.min(1920, S.comp.w) + '&k=' + S.aeGen;
      while (S.aeFrames.size > 60) S.aeFrames.delete(S.aeFrames.keys().next().value);
    }
    let best = null; for (const [k2, v] of S.aeFrames) if (v.ok && (best === null || Math.abs(k2 - f) < Math.abs(best[0] - f))) best = [k2, v];
    return best && Math.abs(best[0] - f) <= 0 ? best[1].im : null;
  }
  S.aeGen = 0;
  $('#tAE').onclick = () => { if (!S.alive) return toast(FA_ERR.noae, 'err'); S.aeGen++; S.aeFrames.clear(); $('#bgMode').value = 'ae'; S.bgKey = ''; S.dirty = true; toast('فریم دقیق از افتر… (پس‌زمینه: فریم افتر — برای زنده، «ویدیوی شما» را انتخاب کنید)'); };
  $('#bgMode').onchange = e => { setPref('bgMode', e.target.value); S.bgKey = ''; S.dirty = true; if (e.target.value === 'ae') { S.aeGen++; S.aeFrames.clear(); } };
  $('#bgMode').value = pref('bgMode', 'auto') === 'ae' ? 'auto' : pref('bgMode', 'auto');
  function seeded(n) { let s = (n * 2654435761) >>> 0; return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0; return (s % 100000) / 100000; }; }
  function mascotAt(t, ctl) {
    const m = S.m, tf = m.tf, mp = S.map, fr = frameOf(t), ct = m.start + t;
    const g = k => (tf[k + 'k'] ? interpKeys(tf[k + 'k'], t) : tf[k]);
    const A = g('a'), P = g('p').slice(0, 2), Sc = g('s'), r0 = g('r'), o = g('o');
    const af = Math.max(1, ctl['Anim fps'] || 12), ts = Math.floor(ct * af) / af;
    const rot = r0 + (ctl['Head Tilt'] || 0) + (mp && mp.tilt ? (mp.tilt[fr] || 0) : 0);
    const b = (ctl['Breathing %'] === undefined ? 100 : ctl['Breathing %']) / 100;
    const sc = [Sc[0], Sc[1] * (1 + 0.006 * b * Math.sin(2 * Math.PI * ts / 3.6))];
    if (mp && mp.jit && mp.jit[fr]) { P[0] += mp.jit[fr][0]; P[1] += mp.jit[fr][1]; }
    let po = 1; const pz = presAt(t);                // 1.9: presence (same rules as in After Effects; pin = only in the AE frame)
    if (pz) {
      if (pz.pk <= 0) po = 0;
      else if (pz.pk < 1) {
        const lw = m.w || 1024, lh = m.h || 1024, cw = (S.comp && S.comp.w) || 1920, chh = (S.comp && S.comp.h) || 1080;
        const e = pz.e, pk = pz.pk, EO = v => 1 - Math.pow(1 - clamp(v, 0, 1), 3), ox = P[0] < cw / 2 ? -(P[0] + Math.abs(sc[0]) / 100 * lw) : (cw - P[0] + Math.abs(sc[0]) / 100 * lw);
        if (pz.pty === 'fade') po = e;
        else if (pz.pty === 'pop') { const q = e - 1, f = Math.max(0, 1 + 2.70158 * q * q * q + 1.70158 * q * q); sc[0] *= f; sc[1] *= f; }
        else if (pz.pty === 'depth') { po = e; const f = 0.3 + 0.7 * e; sc[0] *= f; sc[1] *= f; P[1] -= (1 - e) * chh * 0.08; }
        else if (pz.pty === 'rise') P[1] += (chh - P[1] + Math.abs(sc[1]) / 100 * lh) * (1 - e);
        else if (pz.pty === 'peek') { const u = pk < 0.45 ? 0.35 * EO(pk / 0.45) : (pk < 0.7 ? 0.35 : 0.35 + 0.65 * EO((pk - 0.7) / 0.3)); P[0] += ox * (1 - u); }
        else if (pz.pty === 'jump') { P[0] += ox * (1 - pk); P[1] -= Math.sin(Math.PI * clamp(pk, 0, 1)) * chh * 0.28; }
        else if (pz.pty === 'slide') P[0] += ox * (1 - e);
        else if (pz.pty === 'drop') {          // 1.10: falls stretched, lands with a squash (same numbers as After Effects)
          let qx = 1, qy = 1;
          if (pk < 0.5) { const u = pk / 0.5; P[1] -= (P[1] + 20) * (1 - u * u); qx = 0.9; qy = 1.12; }
          else { const v = (pk - 0.5) / 0.5, q = Math.exp(-4 * v) * Math.cos(3 * Math.PI * v); qx = 1 + 0.28 * q; qy = 1 - 0.28 * q; }
          sc[0] *= qx; sc[1] *= qy;
        }
        else if (pz.pty === 'roll') { const u = EO(pk / 0.72); P[0] += ox * (1 - u); po = 0.45; }    // preview only: the ball + uncurl are layers in After Effects
        else if (pz.pty === 'poof') { if (pk <= (pz.pio === 1 ? 0.3 : 0.7)) po = 0; }
      }
    }
    const tr = ctl['Tremble'] || 0; if (tr) { const rnd = seeded(Math.floor(ct * af)); P[0] += (rnd() * 2 - 1) * tr * 2.5; P[1] += (rnd() * 2 - 1) * tr * 2.5; }
    return { M: RL.layerMatrix(A, P, sc, rot), rot, sc, o: po * (o === undefined ? 100 : o) / 100, w: m.w || 1024, h: m.h || 1024 };
  }
  function render() {
    S.dirty = false;
    if (!S.comp) return;
    sizeView();
    const V = viewXf(), t = S.t;
    drawBg(t, V);
    if (!R) return;
    let ms = null, imgs = null, U = null;
    if (S.m && S.map && S.m.tf && !S.aeShown) {
      const ctl = ctlAt(t), flat = !pref('relight', true);
      ms = mascotAt(t, ctl);
      imgs = passesAt(frameOf(t), flat);
      if (imgs) S.lastPasses = imgs; else imgs = S.lastPasses;
      U = RL.rigUniforms(ctl, S.probe, ms.M, S.comp, ms.w, ms.h, ms.rot, ms.sc);
      S.lastU = U;
      if (imgs && flat && !imgs.C_albedo) imgs = Object.assign({}, imgs);
      R.draw(V, ms, imgs, U, ms.o, flat);
    } else R.draw(V, null, null, null, 1, false);
    // overlays
    const k = uiKeyAt(t);
    drawSceneOv();
    $('#ovTL').textContent = tc(t) + (k ? '\nface  ' + k[5] + (k[6] ? '  (eyes ' + k[6] + ')' : '') + '\nhands ' + cleanHand(k[8]) + '\nmouth ' + k[7] : '');
    const li = $('#ovLight');
    if (pref('lightInfo', false) && U) { li.classList.remove('hide'); const I = U.info; li.textContent = 'light dir ' + I.probe[0].toFixed(2) + ', ' + I.probe[1].toFixed(2) + '  int ' + I.intensity.toFixed(2) + '  expo ' + I.expo.toFixed(2) + (S.probe ? '' : '  (no video: manual/default)'); }
    else li.classList.add('hide');
    drawPend();
  }
  function drawPend() {
    const ov = $('#ovPend'), m = S.m;
    if (!m || !(m.pend > 0)) { ov.classList.add('hide'); return; }
    // the newest waiting pick before the cursor: its picture (what it will look like after Update)
    let best = null;
    for (const p of m.pendL || []) if (p.t <= S.t + 0.01 && THUMB[p.n] && (!best || p.t >= best.t)) best = p;
    let src = '/ui/auto.png', txt = '';
    if (best) { const v = itemName(best.n, holdAt(S.keysBy[best.n], best.t)); if (v && v !== 'auto' && v !== '?') { src = THUMB[best.n](v); txt = (C.NICE[best.n] || best.n) + ': ' + v; } }
    const sig = src + txt + m.pend;
    if (ov.dataset.sig !== sig) {
      ov.dataset.sig = sig; ov.innerHTML = '';
      ov.append(h('img', { src }), h('div', null, h('div', null, fa(m.pend) + ' تغییر در انتظار به‌روزرسانی'), h('div', { class: 'dim', style: 'direction:ltr;font-size:11px' }, txt)), h('button', { class: 'small primary', onclick: () => doBuild(true) }, 'به‌روزرسانی'));
    }
    ov.classList.toggle('hide', !!(S.st && S.st.job));
  }

  // ------------------------------------------------------------------ time + transport
  function setTimeLocal(t, fromAE) {
    t = clamp(t, 0, Math.max(S.dur, 0.01));
    if (Math.abs(t - S.t) < 1e-6 && fromAE) return;
    S.t = t; S.dirty = true; TL.dirty = true;
    if (!fromAE) S.localAt = now();
    if (document.activeElement !== $('#tTime')) $('#tTime').value = tc(t);
    if (!S.playing) { refreshPanesLite(); }
  }
  let liteT = 0;
  function refreshPanesLite() { if (now() - liteT < 120) return; liteT = now(); for (const g of [PANES.faceG, PANES.eyesG, PANES.poseG, PANES.msetG, PANES.mouthG]) if (g) markCur(g); syncLight(); drawLook(); markRev(); updateNow(); }
  let syncTm = null, syncLast = 0;
  function syncAE(final) {        // move After Effects' time cursor too (each move = a frame for After Effects to calculate)
    if (!pref('syncAE', true) || S.ae === 'off' || S.ae === 'closed' || !S.m || S.playing) return;
    const go = () => { syncLast = now(); if (Math.abs((S.lastSentT ?? -1) - S.t) < 1e-4) return; S.lastSentT = S.t; cmd('time', { t: snapFrame(S.t) }, { coalesce: 'time', quiet: true }); };
    clearTimeout(syncTm);
    syncTm = setTimeout(go, final ? 250 : 450);
  }
  function jumpTo(t) { if (S.playing) pause(); setTimeLocal(t); syncAE(true); tlShow(t); }
  function play() {
    if (!S.m || !S.map) return toast('هنوز چیزی برای پخش نیست.', 'err');
    if (S.t >= S.dur - 0.05) setTimeLocal(0);
    if (S.loop) { S.loopA = Math.max(0, S.t - 2); S.loopB = Math.min(S.dur, S.loopA + 6); if (S.t < S.loopA || S.t > S.loopB) setTimeLocal(S.loopA); }
    S.playing = true; S.playV0 = S.t; S.playT0 = now();
    if (S.audioF && !S.audioBad) { try { audio.currentTime = Math.max(0, S.t - S.voff); audio.playbackRate = S.rate; audio.play().catch(() => { S.audioBad = true; }); } catch (e) {} }
    $('#tPlay').textContent = '⏸';
  }
  function pause() { if (!S.playing) return; S.playing = false; audio.pause(); $('#tPlay').textContent = '▶'; S.bgKey = ''; S.dirty = true; syncAE(true); refreshPanes(); }
  $('#tPlay').onclick = () => (S.playing ? pause() : play());
  $('#tHome').onclick = () => jumpTo(0);
  $('#tEnd').onclick = () => jumpTo(S.dur);
  $('#tPf').onclick = () => jumpTo(snapFrame(S.t - 1 / fps()));
  $('#tNf').onclick = () => jumpTo(snapFrame(S.t + 1 / fps()));
  $('#tPk').onclick = () => jumpKey(-1);
  $('#tNk').onclick = () => jumpKey(1);
  $('#tLoop').onclick = () => { S.loop = !S.loop; $('#tLoop').classList.toggle('on', S.loop); S.loopA = Math.max(0, S.t - 2); S.loopB = Math.min(S.dur, S.loopA + 6); TL.dirty = true; };
  $('#tZoom').onclick = () => { S.zoom = !S.zoom; $('#tZoom').classList.toggle('on', S.zoom); S.bgKey = ''; S.dirty = true; };
  $('#tTime').onchange = e => { const t = parseTime(e.target.value); if (t === null) { toast('زمان را مثل 12.35 یا 0:12.35 بنویسید.', 'err'); e.target.value = tc(S.t); return; } jumpTo(t); e.target.blur(); };
  function jumpKey(dir) {
    const ts = []; for (const l in S.groups) for (const g of S.groups[l]) ts.push(g.t);
    for (const x of (S.m && S.m.mk) || []) ts.push(x[0]);
    let best = null; for (const t of ts) { if (dir > 0 && t > S.t + 0.0005 && (best === null || t < best)) best = t; if (dir < 0 && t < S.t - 0.0005 && (best === null || t > best)) best = t; }
    if (best !== null) jumpTo(best); else toast(dir > 0 ? 'انتخابی بعد از اینجا نیست.' : 'انتخابی قبل از اینجا نیست.');
  }
  function updateNow() {
    const nb = $('#nowBar'); if (!S.m) { nb.textContent = ''; return; }
    const k = uiKeyAt(S.t), parts = [];
    if (k) parts.push(['چهره', k[5], 'face'], ['دست', cleanHand(k[8]), 'hand'], ['دهان', k[7], 'mouth']);
    const here = []; for (const l in S.groups) for (const g of S.groups[l]) if (Math.abs(g.t - S.t) < 0.5 / fps()) here.push(g);
    const sig = JSON.stringify(parts) + here.length + tc(S.t);
    if (nb.dataset.sig === sig) return; nb.dataset.sig = sig; nb.innerHTML = '';
    for (const p of parts) nb.append(h('span', { class: 'k' }, h('i', { style: 'background:' + LCOL[p[2]] }), p[0] + ': ', h('b', { style: 'direction:ltr' }, p[1] || '—')));
    if (here.length) nb.append(h('span', { class: 'dim' }, '· در این فریم: ' + here.map(g => g.items.map(it => it.eff ? (FA_LIGHT[it.eff] || it.eff) : (C.NICE[it.n] + ' ' + (itemName(it.n, it.v) || ''))).join('، ')).join(' | ')));
  }

  function loop() {
    requestAnimationFrame(loop);
    if (S.playing) {
      let t;
      if (S.audioF && !S.audioBad && !audio.paused) t = audio.currentTime + S.voff; else t = S.playV0 + (now() - S.playT0) / 1000 * S.rate;
      if (S.loop && t >= S.loopB) { t = S.loopA; S.playV0 = t; S.playT0 = now(); if (!audio.paused) audio.currentTime = Math.max(0, t - S.voff); }
      if (t >= S.dur) { t = S.dur; pause(); }
      S.t = t; S.dirty = true; TL.dirty = true;
      $('#tTime').value = tc(t);
      if (now() - (S.pfAt || 0) > 250) { S.pfAt = now(); prefetch(t); markRev(); updateNow(); }
      if ($('#tlFollow').checked) tlFollow();
    }
    if (S.dirty) render();
    if (TL.dirty) tlDraw();
    if (S.dirty === false && $('#pane-light').classList.contains('on') && now() - (S.padAt || 0) > 100) { S.padAt = now(); drawPad(); }
  }

  // ------------------------------------------------------------------ timeline
  const TL = { cv: $('#tl'), labW: 100, pps: 40, v0: 0, dirty: true, drag: null, fitted: false };
  const LANES = [{ id: 'ruler', h: 22 }, { id: 'voice', h: 50, label: 'صدا / کلمات' }, { id: 'pres', h: 30, label: 'حضور لومو' }, { id: 'face', h: 40, label: 'چهره' }, { id: 'hand', h: 40, label: 'دست‌ها' },
    { id: 'mouth', h: 38, label: 'دهان' }, { id: 'mom', h: 34, label: 'لحظه‌ها / نما' }, { id: 'light', h: 24, label: 'نور' }];
  function tlLayout() {
    const cv = TL.cv, box = cv.parentElement, dpr = window.devicePixelRatio || 1, W = box.clientWidth, H = box.clientHeight;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    TL.W = W; TL.H = H; TL.dpr = dpr; TL.TW = W - TL.labW;
    const base = LANES.reduce((a, l) => a + l.h, 0), extra = Math.max(0, H - base - 4);
    const grow = { voice: 0.3, face: 0.25, hand: 0.25, mouth: 0.1, mom: 0.1 };
    let y = 0; for (const l of LANES) { l.y = y; l.hh = l.h + Math.floor(extra * (grow[l.id] || 0)); y += l.hh; }
  }
  const X = t => (t - TL.v0) * TL.pps, Tx = x => TL.v0 + x / TL.pps;
  function tlFit() { tlLayout(); TL.pps = Math.max(2, (TL.TW - 20) / Math.max(1, S.dur)); TL.v0 = 0; TL.dirty = true; }
  function tlShow(t) { if (X(t) < 30 || X(t) > TL.TW - 30) { TL.v0 = Math.max(0, t - TL.TW / TL.pps * 0.3); TL.dirty = true; } }
  function tlFollow() { const x = X(S.t); if (x > TL.TW * 0.85 || x < 0) { TL.v0 = Math.max(0, S.t - TL.TW / TL.pps * 0.15); } }
  function tlZoom(f, atX) { const t = Tx(atX === undefined ? X(S.t) : atX); TL.pps = clamp(TL.pps * f, 1, 2000); TL.v0 = Math.max(0, t - (atX === undefined ? X(S.t) : atX) / TL.pps); TL.dirty = true; }
  $('#tlFit').onclick = tlFit; $('#tlZin').onclick = () => tlZoom(1.5); $('#tlZout').onclick = () => tlZoom(1 / 1.5);
  $('#snap').value = pref('snap', 'frame'); $('#snap').onchange = e => setPref('snap', e.target.value);
  const hueOf = s => { let hh = 0; for (const c of String(s)) hh = (hh * 31 + c.charCodeAt(0)) % 360; return hh; };
  function rr(x, a, b, w, hh, r) { x.beginPath(); x.moveTo(a + r, b); x.arcTo(a + w, b, a + w, b + hh, r); x.arcTo(a + w, b + hh, a, b + hh, r); x.arcTo(a, b + hh, a, b, r); x.arcTo(a, b, a + w, b, r); x.closePath(); }
  function diamond(x, cx, cy, s, fill, stroke, ring) {
    x.beginPath(); x.moveTo(cx, cy - s); x.lineTo(cx + s, cy); x.lineTo(cx, cy + s); x.lineTo(cx - s, cy); x.closePath();
    x.fillStyle = fill; x.fill(); x.lineWidth = stroke ? 2 : 1; x.strokeStyle = stroke || '#0008'; x.stroke();
    if (ring) { x.beginPath(); x.arc(cx, cy, s + 4, 0, 7); x.strokeStyle = '#ff8a3d'; x.lineWidth = 1.5; x.setLineDash([2, 2]); x.stroke(); x.setLineDash([]); }
  }
  function presWindows() {
    const out = [];
    for (const mk of markers()) if (IS_SHOW(mk.c)) {
      const g = re => (re.exec(mk.c) || [])[1];
      out.push({ t: mk.t, dur: mk.dur > 0 ? mk.dur : 3, din: g(/\bin=(\w+)/) || 'slide', dout: g(/\bout=(\w+)/) || 'slide', pin: g(/\bpin=(\S+)/) || '', wave: !/\bwave=0\b/.test(mk.c), mk });
    }
    if (out.length) return out;
    const pr = (S.map && S.map.pres) || (S.ui && S.ui.pres) || [];
    for (const w of pr) out.push({ t: w[0], dur: w[1], din: w[2] || 'slide', dout: w[3] || 'slide', pin: '', wave: true, auto: true });
    return out;
  }
  const EO = x => 1 - Math.pow(1 - clamp(x, 0, 1), 3);     // ease-out (same curve as the AE expression)
  function presAt(t, W) {
    W = W || presWindows(); if (!W.length) return null;
    let pk = 0, pty = 'cut', win = null, pio = 0;
    for (const w of W) { const a = t - w.t, b = w.t + w.dur - t; if (a < 0 || b <= 0) continue; win = w; const di = PRES_DU(w.din), dq = PRES_DU(w.dout); if (a < di && a / di <= b / dq) { pk = a / di; pty = w.din; pio = 1; } else if (b < dq) { pk = b / dq; pty = w.dout; pio = 2; } else pk = 1; }
    if (pty === 'cut') pk = pk > 0 ? 1 : 0;
    return { pk, pty, pio, e: 1 - Math.pow(1 - clamp(pk, 0, 1), 3), win };
  }
  function showComment(w, o) {
    o = Object.assign({ din: w.din, dout: w.dout, wave: w.wave, pin: w.pin }, o || {});
    return 'show in=' + o.din + ' out=' + o.dout + (o.wave ? '' : ' wave=0') + (o.pin ? ' pin=' + o.pin : '');
  }
  async function materializeAuto() {          // the automatic windows become real 'show' markers (editable, Ctrl+Z works)
    const W = presWindows(); if (!W.length || !W[0].auto) return true;
    for (const w of W) { const r = await cmd('mkAdd', { t: Math.round(w.t * 100) / 100, dur: Math.round(w.dur * 100) / 100, comment: showComment(w) }); if (!r.ok) return false; }
    toast('حضورهای خودکار به مارکر تبدیل شدند — حالا قابل ویرایش‌اند.', 'ok'); return true;
  }
  async function addShow(t, dur) {
    if (!needM()) return;
    if (!(await materializeAuto())) return;
    const r = await cmd('mkAdd', { t: snapFrame(t), dur: dur || 3, comment: 'show in=slide out=slide' });
    if (r.ok) toast('لومو در ' + tc(t) + ' می‌آید (' + fa(dur || 3) + ' ثانیه) — لبه را بکشید = طول. «به‌روزرسانی» برای دست تکان دادن.', 'ok');
  }
  async function pinAt(t, off) {
    if (!needM()) return;
    const r = await cmd('pin', { t, off: !!off });
    if (r.ok) toast(off ? 'پین برداشته شد.' : 'لومو به پس‌زمینه پین شد: با حرکت دوربین همراه می‌رود (پیش‌نمایش دقیق: 📷 فریم افتر).', 'ok');
  }
  function presPop(w, x, y) {
    const p = $('#pop'); p.innerHTML = '';
    const set = async o => { closeMenus(); if (w.auto && !(await materializeAuto())) return; const t0 = w.t; await cmd('mkEdit', { t0, comment: showComment(w, o) }); };
    const row = (lab, key) => h('div', { class: 'btnrow' }, h('label', { style: 'min-width:46px' }, lab), PRES_KINDS.map(k => h('button', { class: 'tog small' + (w[key] === k[0] ? ' on' : ''), onclick: () => set({ [key]: k[0] }) }, k[1])));
    p.append(h('h5', null, 'حضور لومو ' + tc(w.t) + ' … ' + tc(w.t + w.dur) + (w.auto ? ' (خودکار)' : '')), row('ورود', 'din'), row('خروج', 'dout'));
    const wv = h('input', { type: 'checkbox', checked: w.wave }); wv.onchange = () => set({ wave: wv.checked });
    p.append(h('div', { class: 'row' }, h('label', { class: 'chk', title: 'امضای لومو: موقع رفتن دست تکان می‌دهد (نیاز به به‌روزرسانی)' }, wv, 'موقع رفتن دست تکان بدهد')));
    p.append(h('div', { class: 'btnrow' },
      h('button', { onclick: () => { closeMenus(); const tt = S.t >= w.t && S.t < w.t + w.dur ? S.t : w.t + Math.min(0.4, w.dur / 2); pinAt(tt, false); } }, '📌 پین به پس‌زمینه'),
      w.pin ? h('button', { onclick: () => { closeMenus(); pinAt(w.t + w.dur / 2, true); } }, 'برداشتن پین') : null,
      w.mk ? h('button', { class: 'x', onclick: () => { closeMenus(); cmd('mkDel', { t0: w.t }).then(r => r.ok && toast('حضور حذف شد', 'ok')); } }, 'حذف') : null));
    place(p, x, y);
  }
  function markers() { return ((S.m && S.m.mk) || []).map(x => ({ t: x[0], dur: x[1], c: x[2] })); }
  function mkLabel(c) { const m = /face=([a-z_]+)/.exec(c); if (m && C.SPECIALS.some(s => s[0] === m[1])) return '★ ' + m[1]; return c.replace(/^fx=/, '⚡ '); }
  function tlDraw() {
    TL.dirty = false; tlLayout();
    const x = TL.cv.getContext('2d'), W = TL.W, H = TL.H, TW = TL.TW;
    x.setTransform(TL.dpr, 0, 0, TL.dpr, 0, 0);
    x.fillStyle = '#1d1e22'; x.fillRect(0, 0, W, H);
    x.font = '11px Segoe UI, Tahoma, sans-serif'; x.textBaseline = 'middle';
    const t0 = TL.v0, t1 = Tx(TW), dur = S.dur;
    // lanes
    for (const l of LANES) {
      x.fillStyle = l.id === 'ruler' ? '#25262b' : (LANES.indexOf(l) % 2 ? '#202126' : '#1c1d21'); x.fillRect(0, l.y, W, l.hh);
      x.strokeStyle = '#2f3138'; x.beginPath(); x.moveTo(0, l.y + l.hh + 0.5); x.lineTo(W, l.y + l.hh + 0.5); x.stroke();
      if (l.label) { x.fillStyle = '#26272c'; x.fillRect(TW, l.y, TL.labW, l.hh); x.fillStyle = LCOL[l.id] || '#aaa'; x.textAlign = 'right'; x.fillText(l.label, W - 8, l.y + l.hh / 2); }
    }
    x.save(); x.beginPath(); x.rect(0, 0, TW, H); x.clip();
    // out of range
    if (X(dur) < TW) { x.fillStyle = '#0006'; x.fillRect(Math.max(0, X(dur)), 0, TW, H); }
    // loop
    if (S.loop) { x.fillStyle = '#ff8a3d18'; x.fillRect(X(S.loopA), 0, X(S.loopB) - X(S.loopA), H); }
    // ruler
    const R0 = LANES[0], steps = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120];
    const minor = steps.find(s => s * TL.pps >= 7) || 120, major = steps.find(s => s * TL.pps >= 75) || 120;
    x.strokeStyle = '#4a4c55'; x.fillStyle = '#9a9ca6'; x.textAlign = 'left';
    for (let t = Math.floor(t0 / minor) * minor; t <= t1; t += minor) {
      const xx = Math.round(X(t)) + 0.5, isM = Math.abs(t / major - Math.round(t / major)) < 1e-6;
      x.beginPath(); x.moveTo(xx, R0.y + (isM ? 6 : 14)); x.lineTo(xx, R0.y + R0.hh); x.stroke();
      if (isM) x.fillText(major < 1 ? tc(t).slice(1) : tc(t).replace(/\.00$/, ''), xx + 3, R0.y + 8);
    }
    // voice: waveform + words
    const LV = LANES[1], wave = S.ui && S.ui.wave;
    if (wave && wave.length) {
      x.fillStyle = '#4b6d8a'; const mid = LV.y + LV.hh / 2, amp = LV.hh / 2 - 3;
      for (let px = 0; px < TW; px++) { const ta = Tx(px), tb = Tx(px + 1); let mx = 0; for (let i = Math.floor(ta * 50); i <= Math.floor(tb * 50); i++) if (i >= 0 && i < wave.length) mx = Math.max(mx, wave[i]); if (mx) { const hh = mx / 99 * amp; x.fillRect(px, mid - hh, 1, hh * 2); } }
    }
    const words = (S.ui && S.ui.words) || [];
    x.textAlign = 'center';
    for (const w of words) {
      if (w[1] < t0 || w[0] > t1) continue;
      const a = X(w[0]), b = X(w[1]); if (b - a < 2) continue;
      x.fillStyle = '#ffffff10'; x.fillRect(a, LV.y + LV.hh - 15, b - a - 1, 13);
      if (x.measureText(w[2]).width < b - a - 2) { x.fillStyle = '#d9dbe3'; x.fillText(w[2], (a + b) / 2, LV.y + LV.hh - 8); }
    }
    // 1.9: who speaks (top band of the voice lane) + presence lane
    for (const sp of (S.ui && S.ui.spk) || []) {
      if (sp[1] < t0 || sp[0] > t1) continue;
      const a = X(sp[0]), b = X(sp[1]); x.fillStyle = SPK_COL(sp[2]); x.fillRect(a, LV.y + 2, Math.max(2, b - a - 1), 5);
      if (b - a > 60) { x.fillStyle = '#c9cbd3'; x.textAlign = 'left'; x.fillText(sp[2], a + 3, LV.y + 14); }
    }
    {
      const LP = LANES.find(l => l.id === 'pres'), y = LP.y + 5, hh = LP.hh - 10, W = presWindows();
      if (!W.length) { x.fillStyle = '#ffa64d22'; x.fillRect(X(0), y, X(dur) - X(0), hh); x.fillStyle = '#c9a27a'; x.textAlign = 'left'; x.fillText('همیشه در صحنه — دابل‌کلیک = فقط این‌جا بیاید', Math.max(4, X(0) + 4), y + hh / 2); }
      for (const w of W) {
        let a = X(w.t), b = X(w.t + w.dur);
        const isD = TL.drag && TL.drag.mk && w.mk && Math.abs(TL.drag.mk.t - w.t) < 0.0005 && TL.drag.moved;
        if (isD) { if (TL.drag.kind === 'mk') { const d0 = b - a; a = X(TL.drag.tn); b = a + d0; } else b = X(w.t + TL.drag.dn); }
        if (b < 0 || a > TW) continue;
        const sel = w.mk && S.sel && S.sel.kind === 'mk' && Math.abs(S.sel.t - w.t) < 0.0005, r = Math.min(PRES_DU(w.din) * TL.pps, (b - a) / 2);
        x.fillStyle = w.auto ? '#ffa64d40' : '#c8661e'; rr(x, a, y, Math.max(3, b - a), hh, 4); x.fill();
        if (w.auto) { x.setLineDash([3, 3]); x.strokeStyle = '#ffa64d'; x.lineWidth = 1; x.stroke(); x.setLineDash([]); }
        if (sel) { x.strokeStyle = '#fff'; x.lineWidth = 1.5; x.stroke(); }
        x.fillStyle = '#0005'; x.beginPath(); x.moveTo(a, y + hh); x.lineTo(a + r, y); x.lineTo(a, y); x.fill(); x.beginPath(); x.moveTo(b, y + hh); x.lineTo(b - r, y); x.lineTo(b, y); x.fill();
        if (b - a > 50) { x.fillStyle = '#fff2e6'; x.textAlign = 'left'; x.save(); x.beginPath(); x.rect(a, y, b - a, hh); x.clip(); x.fillText((w.pin ? '📌 ' : '') + w.din + ' → ' + w.dout + (w.wave ? ' 👋' : '') + (w.auto ? '  (خودکار)' : ''), a + r + 3, y + hh / 2); x.restore(); }
      }
      for (const mk of markers()) if (IS_PIN(mk.c)) { const a = X(mk.t), b = X(mk.t + (mk.dur || dur)); x.fillStyle = '#7fd1ff'; x.fillRect(a, LP.y + LP.hh - 4, Math.max(2, b - a), 2); if (b - a > 20) { x.textAlign = 'left'; x.fillText('📌', a + 2, LP.y + LP.hh - 9); } }
      for (const lr of (S.ui && S.ui.lumo) || []) { x.fillStyle = '#ff8a3d'; x.fillRect(X(lr[0]), LP.y + 1, Math.max(2, X(lr[1]) - X(lr[0])), 3); }
    }
    // auto result bars (what Python made)
    for (const id of ['face', 'hand', 'mouth']) {
      const L = LANES.find(l => l.id === id), y = L.y + 20, hh = L.hh - 23;
      for (const s of S.segs[id] || []) {
        if (s[1] < t0 || s[0] > t1) continue;
        const a = X(s[0]), b = X(s[1]), spec = id === 'face' && C.SPECIALS.some(z => z[0] === s[2]);
        x.fillStyle = spec ? '#6a4aa8' : 'hsl(' + hueOf(s[2]) + ',32%,' + (id === 'face' ? 30 : 26) + '%)';
        rr(x, a + 0.5, y, Math.max(1, b - a - 1), hh, 3); x.fill();
        if (b - a > 30) { x.fillStyle = '#e8e8ee'; x.textAlign = 'left'; x.save(); x.beginPath(); x.rect(a, y, b - a - 2, hh); x.clip(); x.fillText(s[2], a + 4, y + hh / 2); x.restore(); }
      }
    }
    // 1.9: where Lumo is off screen, the face / hand / mouth lanes are shaded (those frames just hold the last drawing)
    { const W = presWindows(); if (W.length) {
      const LF = LANES.find(l => l.id === 'face'), LMo = LANES.find(l => l.id === 'mouth'), y0 = LF.y, y1 = LMo.y + LMo.hh;
      const iv = W.map(w => [w.t, w.t + w.dur]).sort((p, q) => p[0] - q[0]); let c = 0;
      x.fillStyle = '#121316d0';
      for (const v of iv.concat([[dur, dur]])) { if (v[0] > c) { const a = X(c), b = X(v[0]); x.fillRect(a, y0, b - a, y1 - y0); if (b - a > 140) { x.fillStyle = '#6b6e78'; x.textAlign = 'center'; x.fillText('لومو در صحنه نیست', (a + b) / 2, LANES.find(l => l.id === 'hand').y + 10); x.fillStyle = '#121316d0'; } } c = Math.max(c, v[1]); }
    } }
    // markers (moments)
    const LM = LANES.find(l => l.id === 'mom');
    for (const mk of markers()) {
      if (IS_SHOW(mk.c) || IS_PIN(mk.c)) continue;
      const a = X(mk.t), b = X(mk.t + Math.max(mk.dur, 0.12)), y = LM.y + 18, hh = LM.hh - 21;
      const sel = S.sel && S.sel.kind === 'mk' && Math.abs(S.sel.t - mk.t) < 0.0005;
      const isD = TL.drag && TL.drag.mk && Math.abs(TL.drag.mk.t - mk.t) < 0.0005;
      let aa = a, bb = b;
      if (isD && TL.drag.moved) { if (TL.drag.kind === 'mk') { aa = X(TL.drag.tn); bb = aa + (b - a); } else bb = X(mk.t + TL.drag.dn); }
      x.fillStyle = /^fx=/.test(mk.c) ? '#7a5a1d' : (/face=/.test(mk.c) ? '#5b3f96' : '#3d5a73'); rr(x, aa, y, Math.max(3, bb - aa), hh, 4); x.fill();
      if (sel) { x.strokeStyle = '#fff'; x.lineWidth = 1.5; x.stroke(); }
      x.fillStyle = '#f0e8ff'; x.textAlign = 'left'; x.save(); x.beginPath(); x.rect(aa, y, Math.max(40, bb - aa), hh); x.clip(); x.fillText(mkLabel(mk.c), aa + 4, y + hh / 2); x.restore();
    }
    // pick diamonds
    for (const L of LANES) {
      const G = S.groups[L.id]; if (!G) continue;
      for (const g of G) {
        let t = g.t; const drag = TL.drag && TL.drag.g === g && TL.drag.moved;
        if (drag) t = TL.drag.tn;
        if (t < t0 - 1 || t > t1 + 1) continue;
        const sel = S.sel && S.sel.kind === 'key' && S.sel.lane === L.id && Math.abs(S.sel.t - g.t) < 0.0005;
        const rig = g.items.some(it => /^(rig|elbow|wrist)/.test(it.n || ''));
        diamond(x, X(t), L.y + 10, 6, rig ? LCOL.rig : LCOL[L.id], sel ? '#fff' : null, g.pending);
        if (drag) { x.fillStyle = '#fff'; x.textAlign = 'left'; x.fillText(tc(t), X(t) + 9, L.y + 10); }
      }
    }
    // play head
    const px = Math.round(X(S.t)) + 0.5;
    x.strokeStyle = '#ff8a3d'; x.lineWidth = 1.5; x.beginPath(); x.moveTo(px, 0); x.lineTo(px, H); x.stroke(); x.lineWidth = 1;
    x.fillStyle = '#ff8a3d'; x.beginPath(); x.moveTo(px - 6, 0); x.lineTo(px + 6, 0); x.lineTo(px, 9); x.closePath(); x.fill();
    x.restore();
  }
  function laneAt(y) { return LANES.find(l => y >= l.y && y < l.y + l.hh); }
  function hitTL(px, py) {
    const L = laneAt(py); if (!L) return { kind: 'none' };
    if (S.groups[L.id] && py < L.y + 20) {
      let best = null, bd = 8;
      for (const g of S.groups[L.id]) { const d = Math.abs(X(g.t) - px); if (d < bd) { bd = d; best = g; } }
      if (best) return { kind: 'key', g: best, lane: L };
    }
    if (L.id === 'pres') {
      for (const w of presWindows().reverse()) {
        const a = X(w.t), b = X(w.t + w.dur);
        if (px >= a - 2 && px <= b + 3) return w.mk ? { kind: 'mk', mk: w.mk, w, edge: Math.abs(px - b) < 6, lane: L } : { kind: 'auto', w, lane: L };
      }
    }
    if (L.id === 'mom') for (const mk of markers().reverse()) {
      if (IS_SHOW(mk.c) || IS_PIN(mk.c)) continue;
      const a = X(mk.t), b = X(mk.t + Math.max(mk.dur, 0.12));
      if (px >= a - 2 && px <= b + 3 && py >= L.y + 16) return { kind: 'mk', mk, edge: Math.abs(px - b) < 6 && mk.dur > 0, lane: L };
    }
    return { kind: 'lane', lane: L };
  }
  function tlPos(e) { const r = TL.cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  TL.cv.addEventListener('pointerdown', e => {
    closeMenus();
    const p = tlPos(e); if (p.x > TL.TW || e.button === 2) return;
    const hh = hitTL(p.x, p.y);
    if (hh.kind === 'key') { TL.drag = { kind: 'key', g: hh.g, x0: p.x, tn: hh.g.t, moved: false }; S.sel = { kind: 'key', lane: hh.lane.id, t: hh.g.t, g: hh.g }; }
    else if (hh.kind === 'mk') { TL.drag = { kind: hh.edge ? 'mkEdge' : 'mk', mk: hh.mk, x0: p.x, tn: hh.mk.t, dn: hh.mk.dur, moved: false }; S.sel = { kind: 'mk', t: hh.mk.t, mk: hh.mk }; }
    else { TL.drag = { kind: 'scrub' }; S.sel = null; if (S.playing) pause(); setTimeLocal(snapT(Tx(p.x), e)); syncAE(); }
    TL.cv.setPointerCapture(e.pointerId); TL.dirty = true;
  });
  TL.cv.addEventListener('pointermove', e => {
    const p = tlPos(e), d = TL.drag;
    if (d) {
      if (d.kind === 'scrub') { setTimeLocal(snapT(Tx(clamp(p.x, 0, TL.TW)), e)); syncAE(); return; }
      if (!d.moved && Math.abs(p.x - d.x0) < 4) return;
      d.moved = true;
      const dt = (p.x - d.x0) / TL.pps;
      if (d.kind === 'key') d.tn = snapT(d.g.t + dt, e);
      else if (d.kind === 'mk') d.tn = snapT(d.mk.t + dt, e);
      else d.dn = Math.max(0.1, snapT(d.mk.t + d.mk.dur + dt, e) - d.mk.t);
      TL.dirty = true; return;
    }
    tlHover(p, e);
  });
  TL.cv.addEventListener('pointerup', e => {
    const d = TL.drag; TL.drag = null; if (!d) return;
    if (d.kind === 'scrub') { syncAE(true); return; }
    if (d.kind === 'key') {
      if (d.moved && Math.abs(d.tn - d.g.t) > 0.0005) moveGroup(d.g, d.tn);
      else jumpTo(d.g.t);
    } else if (d.kind === 'mk' && d.moved) { const t0 = d.mk.t; cmd('mkEdit', { t0, t1: d.tn }).then(r => r.ok && toast('مارکر به ' + tc(d.tn) + ' رفت', 'ok')); S.sel = { kind: 'mk', t: d.tn }; }
    else if (d.kind === 'mkEdge' && d.moved) { cmd('mkEdit', { t0: d.mk.t, dur: Math.round(d.dn * 100) / 100 }).then(r => r.ok && toast('طول مارکر: ' + d.dn.toFixed(2) + ' ثانیه', 'ok')); }
    else if (!d.moved && d.mk) jumpTo(d.mk.t);
    TL.dirty = true;
  });
  function moveGroup(g, t1) {
    const names = g.items.filter(it => it.n).map(it => it.n), effs = g.items.filter(it => it.eff).map(it => it.eff);
    const t0 = g.t; g.t = t1; S.sel = { kind: 'key', lane: g.lane, t: t1, g };
    TL.dirty = true;
    cmd('move', { names, effs, t0, t1 }).then(r => { if (r.ok) toast('جابه‌جا شد: ' + tc(t0) + ' ← ' + tc(t1) + (names.length && !(S.m && S.m.auto) ? ' — «به‌روزرسانی»' : ''), 'ok'); else g.t = t0; TL.dirty = true; });
  }
  function deleteSel() {
    const s = S.sel; if (!s) return;
    if (s.kind === 'key' && s.g) {
      const names = s.g.items.filter(it => it.n).map(it => it.n), effs = s.g.items.filter(it => it.eff).map(it => it.eff);
      cmd('del', { names, effs, t0: s.g.t }).then(r => r.ok && toast('حذف شد (Ctrl+Z = برگشت)', 'ok'));
    } else if (s.kind === 'mk') cmd('mkDel', { t0: s.t }).then(r => r.ok && toast('مارکر حذف شد', 'ok'));
    S.sel = null; TL.dirty = true;
  }
  TL.cv.addEventListener('pointerleave', () => $('#tlTip').classList.add('hide'));
  function tlHover(p, e) {
    const tip = $('#tlTip'); if (p.x > TL.TW) { tip.classList.add('hide'); TL.cv.style.cursor = ''; return; }
    const hh = hitTL(p.x, p.y), t = Tx(p.x);
    TL.cv.style.cursor = hh.kind === 'auto' ? 'pointer' : hh.kind === 'key' || (hh.kind === 'mk' && !hh.edge) ? 'grab' : (hh.kind === 'mk' ? 'ew-resize' : (hh.lane && hh.lane.id === 'ruler' ? 'col-resize' : 'default'));
    let html = '<b>' + tc(hh.kind === 'key' ? hh.g.t : t) + '</b>';
    if (hh.kind === 'key') html += '<br>' + hh.g.items.map(it => it.eff ? esc(FA_LIGHT[it.eff] || it.eff) + ' = ' + esc(JSON.stringify(it.v)) : esc(C.NICE[it.n] || it.n) + ' = ' + esc(String(itemName(it.n, it.v) || (Array.isArray(it.v) ? it.v.map(Math.round).join(', ') : Math.round(it.v * 100) / 100)))).join('<br>') + (hh.g.pending ? '<br><span style="color:#ff8a3d">در انتظار به‌روزرسانی</span>' : '');
    else if (hh.kind === 'auto') html += '<br>حضور خودکار · ' + hh.w.dur.toFixed(2) + 's<br><span class="dim">دابل‌کلیک = تنظیم · کلیک راست = گزینه‌ها</span>';
    else if (hh.kind === 'mk') html += '<br>' + esc(hh.mk.c) + ' · ' + hh.mk.dur.toFixed(2) + 's' + (hh.mk.c.indexOf('face=') >= 0 && FA_SPEC[(/face=([a-z_]+)/.exec(hh.mk.c) || [])[1]] ? '<br>' + FA_SPEC[/face=([a-z_]+)/.exec(hh.mk.c)[1]] : '');
    else {
      const w = ((S.ui && S.ui.words) || []).find(w0 => t >= w0[0] && t <= w0[1]); if (w) html += ' · “' + esc(w[2]) + '”';
      const sp = ((S.ui && S.ui.spk) || []).find(z => t >= z[0] && t <= z[1]); if (sp) html += '<br>گوینده: <b style="color:' + SPK_COL(sp[2]) + '">' + esc(sp[2]) + '</b> <span class="dim">' + esc(sp[3] || '') + '</span>';
      const k = uiKeyAt(t); if (k && hh.lane && hh.lane.id !== 'ruler') html += '<br>face ' + esc(k[5]) + ' · ' + esc(cleanHand(k[8])) + ' · ' + esc(k[7]);
    }
    if (S.map && S.map.c && hh.kind !== 'mk') { const fr = frameOf(t); html = '<img src="/api/thumb?i=' + S.map.c[fr] + '&g=' + S.gen + '" onerror="this.remove()">' + html; }
    if (tip.dataset.h !== html) { tip.innerHTML = html; tip.dataset.h = html; }
    tip.classList.remove('hide');
    const bw = TL.cv.clientWidth; tip.style.left = Math.min(bw - 330, p.x + 14) + 'px'; tip.style.top = Math.max(0, p.y - 150) + 'px';
  }
  TL.cv.addEventListener('wheel', e => {
    e.preventDefault();
    const p = tlPos(e);
    if (e.ctrlKey || e.metaKey) tlZoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, p.x);
    else { TL.v0 = Math.max(0, TL.v0 + (e.deltaY + e.deltaX) / TL.pps * 0.8); TL.dirty = true; }
  }, { passive: false });
  TL.cv.addEventListener('dblclick', e => {
    const p = tlPos(e); if (p.x > TL.TW) return;
    const hh = hitTL(p.x, p.y); if (!hh.lane) return;
    const t = snapT(Tx(p.x), e);
    if (['face', 'hand', 'mouth', 'mom'].indexOf(hh.lane.id) >= 0 && hh.kind === 'lane') openPop(hh.lane.id, t, e.clientX, e.clientY);
    else if (hh.lane.id === 'pres') { if (hh.kind === 'lane') addShow(t); else if (hh.w) presPop(hh.w, e.clientX, e.clientY); }
  });
  TL.cv.addEventListener('contextmenu', e => {
    e.preventDefault(); const p = tlPos(e); if (p.x > TL.TW) return;
    const hh = hitTL(p.x, p.y), t = snapT(Tx(p.x), e), items = [];
    if (hh.lane && hh.lane.id === 'pres') {
      if (hh.w) {
        if (hh.mk) S.sel = { kind: 'mk', t: hh.mk.t, mk: hh.mk };
        items.push(['ورود / خروج / دست تکان دادن…', () => presPop(hh.w, e.clientX, e.clientY)], ['📌 پین به پس‌زمینه در ' + tc(t), () => pinAt(t, false)]);
        if (hh.w.pin) items.push(['برداشتن پین', () => pinAt(t, true)]);
        if (hh.w.auto) items.push(['تبدیل حضورهای خودکار به مارکر (قابل کشیدن)', () => materializeAuto()]);
        else items.push(['حذف این حضور', deleteSel]);
      } else {
        items.push(['لومو اینجا بیاید (۳ ثانیه)', () => addShow(t)], ['📌 پین به پس‌زمینه از اینجا', () => pinAt(t, false)]);
        if (markers().some(mk => IS_PIN(mk.c) && t >= mk.t && t < mk.t + (mk.dur || 1e9))) items.push(['برداشتن پین', () => pinAt(t, true)]);
      }
      items.push(['پرش به اینجا', () => jumpTo(t)]);
      TL.dirty = true; openMenu(items, e.clientX, e.clientY); return;
    }
    if (hh.kind === 'key') { S.sel = { kind: 'key', lane: hh.lane.id, t: hh.g.t, g: hh.g }; items.push(['پرش به اینجا', () => jumpTo(hh.g.t)], ['حذف این انتخاب', deleteSel], ['کپی ظاهر این لحظه', () => { jumpTo(hh.g.t); copyLook(); }]); }
    else if (hh.kind === 'mk') { S.sel = { kind: 'mk', t: hh.mk.t, mk: hh.mk }; items.push(['پرش به اینجا', () => jumpTo(hh.mk.t)], ['تغییر متن مارکر…', () => { const c = prompt('متن مارکر (کدها انگلیسی):', hh.mk.c); if (c !== null) cmd('mkEdit', { t0: hh.mk.t, comment: c }); }], ['تغییر طول…', () => { const d = parseFloat(prompt('طول (ثانیه):', hh.mk.dur)); if (!isNaN(d)) cmd('mkEdit', { t0: hh.mk.t, dur: d }); }], ['حذف مارکر', deleteSel]); }
    else if (hh.lane && hh.lane.id !== 'ruler') {
      if (['face', 'hand', 'mouth', 'mom'].indexOf(hh.lane.id) >= 0) items.push(['انتخاب در ' + tc(t) + '…', () => openPop(hh.lane.id, t, e.clientX, e.clientY)]);
      items.push(['چسباندن ظاهر اینجا', () => { jumpTo(t); pasteLook(); }, !S.clip], ['پرش به اینجا', () => jumpTo(t)]);
    }
    TL.dirty = true; openMenu(items, e.clientX, e.clientY);
  });
  // drag the top edge of the timeline = taller / shorter
  (function () {
    const wrap = $('#tlWrap'); let d = null;
    wrap.addEventListener('pointerdown', e => { const r = wrap.getBoundingClientRect(); if (e.clientY - r.top > 5) return; d = { y: e.clientY, h: r.height }; wrap.setPointerCapture(e.pointerId); e.preventDefault(); });
    wrap.addEventListener('pointermove', e => { if (!d) return; const nh = clamp(d.h - (e.clientY - d.y), 150, window.innerHeight * 0.6); document.body.style.setProperty('--tlh', nh + 'px'); TL.dirty = true; S.dirty = true; });
    wrap.addEventListener('pointerup', () => { if (d) { d = null; setPref('tlh', document.body.style.getPropertyValue('--tlh')); } });
    if (pref('tlh', '')) document.body.style.setProperty('--tlh', pref('tlh', ''));
  })();

  // ------------------------------------------------------------------ popups / menus
  function closeMenus() { $('#pop').classList.add('hide'); $('#menu').classList.add('hide'); }
  function place(elx, x, y) { elx.classList.remove('hide'); const r = elx.getBoundingClientRect(); elx.style.left = clamp(x - r.width / 2, 6, window.innerWidth - r.width - 6) + 'px'; elx.style.top = clamp(y - r.height - 10, 6, window.innerHeight - r.height - 6) + 'px'; }
  function openMenu(items, x, y) {
    const m = $('#menu'); m.innerHTML = ''; if (!items.length) return;
    for (const it of items) m.append(h('div', { class: it[2] ? 'dis' : '', onclick: () => { closeMenus(); it[1](); } }, it[0]));
    m.classList.remove('hide'); m.style.left = Math.min(x, window.innerWidth - 200) + 'px'; m.style.top = Math.min(y, window.innerHeight - m.offsetHeight - 8) + 'px';
  }
  function openPop(lane, t, x, y) {
    if (!needM()) return;
    const p = $('#pop'); p.innerHTML = '';
    const pick = (k, v) => { closeMenus(); setTimeLocal(t); doPick(k, v, t); };
    p.append(h('h5', null, 'انتخاب در ' + tc(t)));
    const grid = (kind, items) => { const g = h('div', { class: 'grid small' }); g.append(card(AUTO_IMG[kind] || '/ui/auto.png', 'auto', () => pick(kind, 'auto'), { v: 'auto' })); items.forEach(n => g.append(card(THUMB[kind](n), n, () => pick(kind, n), { v: n }))); return g; };
    if (lane === 'face') p.append(grid('face', C.DEF_FACES));
    else if (lane === 'hand') p.append(grid('pose', C.HANDS));
    else if (lane === 'mouth') p.append(grid('mset', C.MSETS), h('h5', null, 'نگه‌داشتن دهان'), grid('mouth', C.MHOLD));
    else if (lane === 'mom') {
      const g = h('div', { class: 'grid small' });
      C.SPECIALS.forEach(s => g.append(card(THUMB.face(s[0]), s[0], () => { closeMenus(); doMarker('face=' + s[0], pref('spLen', C.SPECIAL_LEN), t); }, { title: FA_SPEC[s[0]] })));
      p.append(g, h('div', { class: 'btnrow' }, h('button', { class: 'small', onclick: () => { closeMenus(); doMarker('fx=camfix', 1.5, t); } }, 'camfix'), h('button', { class: 'small', onclick: () => { closeMenus(); doMarker('fx=wipe', 0.8, t); } }, 'wipe →'), h('button', { class: 'small', onclick: () => { closeMenus(); doMarker('fx=wipe dir=left', 0.8, t); } }, '← wipe')));
    }
    place(p, x, y);
  }
  document.addEventListener('pointerdown', e => { if (!e.target.closest('#pop, #menu')) closeMenus(); });

  // ------------------------------------------------------------------ keyboard
  document.addEventListener('keydown', e => {
    if ($('#maskEd')) return;          // 1.10: the mask editor has its own keys
    const tg = e.target, typing = tg && (tg.tagName === 'INPUT' && !/range|checkbox|color/.test(tg.type) || tg.tagName === 'TEXTAREA' || tg.tagName === 'SELECT');
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palOpen(); return; }
    if (e.key === 'Escape') { closeMenus(); $('#help').classList.add('hide'); palClose(); if (typing) tg.blur(); return; }
    if (typing) return;
    const k = e.key, ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && k.toLowerCase() === 'z') { e.preventDefault(); (e.shiftKey ? $('#bRedo') : $('#bUndo')).click(); return; }
    if (ctrl && k.toLowerCase() === 'y') { e.preventDefault(); $('#bRedo').click(); return; }
    if (ctrl && k.toLowerCase() === 'c') { e.preventDefault(); copyLook(); return; }
    if (ctrl && k.toLowerCase() === 'v') { e.preventDefault(); pasteLook(); return; }
    if (ctrl) return;
    if (k === ' ') { e.preventDefault(); S.playing ? pause() : play(); }
    else if (k === 'ArrowLeft' || k === 'ArrowRight') { e.preventDefault(); const d = (k === 'ArrowRight' ? 1 : -1) * (e.shiftKey ? 1 : 1 / fps()); jumpTo(snapFrame(S.t + d)); }
    else if (k === 'Home') jumpTo(0);
    else if (k === 'End') jumpTo(S.dur);
    else if (k === '[') jumpKey(-1);
    else if (k === ']') jumpKey(1);
    else if (k === 'Delete' || k === 'Backspace') deleteSel();
    else if (k === 'u' || k === 'U') doBuild(true);
    else if (k === 'l' || k === 'L') $('#tLoop').click();
    else if (k === 'f' || k === 'F') tlFit();
    else if (k === 'z' || k === 'Z') $('#tZoom').click();
    else if (k === 'm' || k === 'M') doMarker('face=' + (S.selSpecial || 'eyepop'), pref('spLen', C.SPECIAL_LEN));
    else if (k === '?') $('#help').classList.remove('hide');
    else if (k === '/') { e.preventDefault(); palOpen(); }
    else if (/^[1-9]$/.test(k)) doPick('face', FAV[+k - 1]);
    else if (k === '+' || k === '=') tlZoom(1.5);
    else if (k === '-') tlZoom(1 / 1.5);
  });

  // ------------------------------------------------------------------ go
  buildFace(); buildHand(); buildMouth(); buildMoods(); buildMoments(); buildLight(); buildAI(); buildScene(); buildScript(); buildSet();
  const tab0 = document.querySelector('#tabs button[data-t="' + pref('tab', 'face') + '"]'); if (tab0) tab0.click();
  window.addEventListener('resize', () => { S.dirty = true; TL.dirty = true; S.bgKey = ''; });
  window.addEventListener('pagehide', () => { try { navigator.sendBeacon('/api/bye', '{}'); } catch (e) {} });
  setInterval(() => { if (S.m && !S.playing) { const o = $('#ovPend'); if (o) drawPend(); } }, 1000);
  updateTop(); poll(); requestAnimationFrame(loop);
  window.__MS = S;
  window.__MSdev = { presWindows, presAt, mascotAt, ctlAt, setTimeLocal, LANES, TL, X, PANES, closeMenus };   // tests / diagnostics
})();
