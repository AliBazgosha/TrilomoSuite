/* ================================================================
   Trilomo motion system v3 (1.3.0) — loaded last; wraps go / renderNav / renderHead / toast without touching the pages.
   Frequency rule: keyboard / 100+ a day = instant; hover = subtle; navigation, drawers, toasts = standard;
   rare moments (finished render, autopilot done, first project) = celebration.
   Settings > Appearance and motion: level full | calm | off, aurora, glass, celebrations (localStorage 'trilomo-motion').
   ================================================================ */
(function () {
  'use strict';
  const H = document.documentElement;
  const MO_KEY = 'trilomo-motion';
  const MO_DEF = { level: 'full', amb: true, glass: true, cel: true };
  const MO = Object.assign({}, MO_DEF);
  try { Object.assign(MO, JSON.parse(localStorage.getItem(MO_KEY) || '{}')); } catch (e) { }
  const reduced = () => window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  function applyMo() {
    let lv = MO.level;
    if (!MO.set && reduced() && lv === 'full') lv = 'calm';
    H.dataset.motion = lv;
    if (MO.set) H.dataset.motionSet = '1'; else delete H.dataset.motionSet;
    H.classList.toggle('no-amb', !MO.amb);
    H.classList.toggle('no-glass', !MO.glass);
  }
  function saveMo() { try { localStorage.setItem(MO_KEY, JSON.stringify(MO)); } catch (e) { } applyMo(); }
  applyMo();
  const lvl = () => H.dataset.motion || 'full';
  const full = () => lvl() === 'full';
  const off = () => lvl() === 'off';

  /* ---------------------------------------------------------------- ambient aurora */
  if (!document.getElementById('v3amb')) {
    const a = document.createElement('div'); a.id = 'v3amb'; a.setAttribute('aria-hidden', 'true'); a.innerHTML = '<i></i><i></i><i></i>';
    document.body.insertBefore(a, document.body.firstChild);
  }
  document.addEventListener('visibilitychange', () => H.classList.toggle('v3-hidden', document.hidden));

  /* ---------------------------------------------------------------- number count-up (Persian digits kept) */
  const FA = '۰۱۲۳۴۵۶۷۸۹';
  const toLat = s => String(s).replace(/[۰-۹]/g, d => FA.indexOf(d));
  const toFa = s => String(s).replace(/\d/g, d => FA[d]);
  function countUp(el, ms = 700) {
    if (!el || el.dataset.v3c === '1') return;
    const node = [...el.childNodes].find(n => n.nodeType === 3 && /[0-9۰-۹]/.test(n.nodeValue));
    if (!node) return;
    const raw = node.nodeValue, m = toLat(raw).match(/^(\D*)(\d+)(\D*)$/);
    if (!m) return;
    const end = +m[2], fa = /[۰-۹]/.test(raw);
    if (!end || off()) return;
    el.dataset.v3c = '1';
    const t0 = performance.now(), d = lvl() === 'calm' ? 250 : ms;
    const step = t => {
      if (!node.isConnected) return;
      const k = Math.min(1, (t - t0) / d), e = 1 - Math.pow(1 - k, 3), v = Math.round(end * e);
      node.nodeValue = m[1] + (fa ? toFa(v) : v) + m[3];
      if (k < 1) requestAnimationFrame(step);
    };
    node.nodeValue = m[1] + (fa ? toFa(0) : 0) + m[3];
    requestAnimationFrame(step);
  }
  window.countUp = countUp;

  /* ---------------------------------------------------------------- entrance stagger (window after navigation only) */
  const ENTER = '.card,.stagecard,.pcard,.prow,.recent,.ps-card,.feat,.gd-step,.aq-st,.aq-hero,.hero,.sb-card,.mu-card,.qc-row,.qrow,.md-card,.rt-card,.up-card,.sect-t';
  const SPOT = '.stagecard,.pcard,.recent,.ps-card,.mu-card';
  const COUNT = '.hero-stats dd,.aq-ring b,.sbox b,.rt-big,[data-count]';
  const seen = new WeakSet();
  let navAt = 0, idx = 0, idxT = 0;
  function enter(root) {
    if (off() || performance.now() - navAt > 1100) return;
    const els = [];
    if (root.matches && root.matches(ENTER)) els.push(root);
    root.querySelectorAll && els.push(...root.querySelectorAll(ENTER));
    for (const el of els) {
      if (seen.has(el) || el.closest('.v3-in') && el.closest('.v3-in') !== el) { seen.add(el); continue; }
      seen.add(el);
      if (performance.now() - idxT > 400) idx = 0;
      idxT = performance.now();
      el.style.setProperty('--i', Math.min(idx++, 18));
      el.classList.add('v3-in');
      el.addEventListener('animationend', function f(ev) { if (ev.target === el) { el.classList.remove('v3-in'); el.style.removeProperty('--i'); el.removeEventListener('animationend', f); } });
    }
    root.querySelectorAll && root.querySelectorAll(COUNT).forEach(c => countUp(c));
  }
  function decorate(root) {
    if (!root.querySelectorAll) return;
    if (root.matches && root.matches(SPOT)) root.classList.add('v3s');
    root.querySelectorAll(SPOT).forEach(e => e.classList.add('v3s'));
  }
  const stage = document.getElementById('stage');
  if (stage) new MutationObserver(ms => {
    for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) { decorate(n); enter(n); }
  }).observe(stage, { childList: true, subtree: true });
  function freshPage() {
    const pg = document.querySelector('.page.on');
    if (!pg) return;
    pg.classList.add('v3-fresh'); clearTimeout(pg._v3f); pg._v3f = setTimeout(() => pg.classList.remove('v3-fresh'), 1300);
    decorate(pg); enter(pg);
  }

  /* ---------------------------------------------------------------- sidebar ink + tabs ink */
  let inkY = null, inkH = 40;
  function placeInk() {
    const nav = document.getElementById('nav'); if (!nav) return;
    let ink = document.getElementById('v3ink');
    if (!ink || ink.parentNode !== nav) { ink = document.createElement('div'); ink.id = 'v3ink'; nav.insertBefore(ink, nav.firstChild); if (inkY !== null) { ink.style.transition = 'none'; ink.style.transform = `translateY(${inkY}px)`; ink.style.height = inkH + 'px'; ink.classList.add('on'); } }
    nav.classList.add('v3i');
    const on = nav.querySelector('.navi.on');
    if (!on) { ink.classList.remove('on'); nav.classList.remove('v3i'); return; }
    const y = on.offsetTop, h = on.offsetHeight;
    requestAnimationFrame(() => { ink.style.transition = ''; ink.style.transform = `translateY(${y}px)`; ink.style.height = h + 'px'; ink.classList.add('on'); });
    inkY = y; inkH = h;
  }
  const tinkPos = {};
  function placeTabInk() {
    const tabs = document.getElementById('tabs'); if (!tabs) return;
    const on = tabs.querySelector('.tab.on');
    let ink = document.getElementById('v3tink');
    if (!on) { if (ink) ink.remove(); tabs.classList.remove('v3i'); return; }
    if (!ink || ink.parentNode !== tabs) { ink = document.createElement('i'); ink.id = 'v3tink'; tabs.insertBefore(ink, tabs.firstChild); }
    tabs.classList.add('v3i');
    const view = (typeof S !== 'undefined' && S.view) || '';
    const r = { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight };
    const prev = tinkPos[view];
    const set = p => { ink.style.transform = `translate(${p.x}px,${p.y}px)`; ink.style.width = p.w + 'px'; ink.style.height = p.h + 'px'; };
    if (prev && prev.n === tabs.children.length) { ink.style.transition = 'none'; set(prev); ink.getBoundingClientRect(); ink.style.transition = ''; requestAnimationFrame(() => set(r)); }
    else { ink.style.transition = 'none'; set(r); requestAnimationFrame(() => ink.style.transition = ''); }
    tinkPos[view] = Object.assign(r, { n: tabs.children.length });
  }

  /* ---------------------------------------------------------------- wrap the shell functions */
  const order = id => { try { return ALL().findIndex(x => x.id === id); } catch (e) { return 0; } };
  const hasEng = (id, tab) => { try { const x = byId(id); const t = x.tabs[Math.min(tab || 0, x.tabs.length - 1)]; return !!(t && t.eng); } catch (e) { return false; } };
  let vt = null;
  if (typeof window.go === 'function') {
    const _go = window.go;
    window.go = function (id, tab = 0, push = true) {
      const fromV = (typeof S !== 'undefined' && S.view) || 'home', fromT = (typeof S !== 'undefined' && S.tab) || 0;
      const same = fromV === byId(id).id;
      const kind = same ? 'vt-tab' : (order(id) > order(fromV) ? 'vt-fwd' : 'vt-back');
      navAt = performance.now();
      const run = () => { _go(id, tab, push); placeInk(); placeTabInk(); freshPage(); };
      const canVT = document.startViewTransition && !off() && !document.hidden && !(same && tab === fromT) && !hasEng(id, tab) && !hasEng(fromV, fromT);
      if (!canVT) {
        run();
        if (!off() && !hasEng(id, tab)) { const pg = document.querySelector('.page.on'); if (pg) { pg.classList.remove('v3-enter'); void pg.offsetWidth; pg.classList.add('v3-enter'); } }
        return;
      }
      if (vt) { try { vt.skipTransition(); } catch (e) { } }
      H.classList.remove('vt-fwd', 'vt-back', 'vt-tab'); H.classList.add(kind);
      try {
        const t = vt = document.startViewTransition(run);
        const noop = () => { };                          // a skipped transition rejects these: never an uncaught error
        t.ready.catch(noop); t.updateCallbackDone.catch(noop);
        t.finished.catch(noop).then(() => { H.classList.remove(kind); if (vt === t) vt = null; });
      } catch (e) { H.classList.remove(kind); run(); }
    };
  }
  if (typeof window.renderNav === 'function') { const _rn = window.renderNav; window.renderNav = function () { _rn.apply(this, arguments); placeInk(); }; }
  if (typeof window.renderHead === 'function') { const _rh = window.renderHead; window.renderHead = function () { _rh.apply(this, arguments); placeTabInk(); }; }
  if (typeof window.showTab === 'function') { const _st = window.showTab; window.showTab = function () { navAt = performance.now(); const r = _st.apply(this, arguments); freshPage(); return r; }; }
  window.addEventListener('resize', () => { placeInk(); placeTabInk(); });

  /* ---------------------------------------------------------------- toast v3: kinds, progress bar, pause on hover, important ones are not overwritten */
  const TK = { ok: '✓', warn: '!', ask: '✋', info: 'i' };
  const kindOf = t => /^\s*(✓|✅|🏁|🚀|👌|✨)/.test(t) ? 'ok' : /^\s*(⚠️|⚠|❌|✕)/.test(t) ? 'warn' : /^\s*(✋|⏸)/.test(t) ? 'ask' : 'info';
  let tq = null, tImp = 0;
  function toastV3(t, ms = 2200) {
    const e = document.getElementById('toast'); if (!e) return;
    t = String(t == null ? '' : t);
    const k = kindOf(t), now = Date.now();
    if (tImp > now && k !== 'warn' && k !== 'ask') { tq = [t, ms]; clearTimeout(e._q); e._q = setTimeout(() => { const q = tq; tq = null; if (q) toastV3(q[0], q[1]); }, tImp - now + 60); return; }
    tImp = (k === 'warn' || k === 'ask') ? now + Math.min(ms, 6000) : 0;
    const body = t.replace(/^\s*(✓|✅|⚠️|⚠|✋|⏸)\s*/, '');
    e.className = ''; e.innerHTML = '';
    const tk = document.createElement('span'); tk.className = 'tk'; tk.textContent = TK[k];
    const tt = document.createElement('span'); tt.className = 'tt'; tt.textContent = body || t;
    const bar = document.createElement('i'); bar.className = 'tbar';
    e.append(tk, tt, bar);
    e.style.setProperty('--tms', ms + 'ms');
    void e.offsetWidth;
    e.classList.add('on', k);
    if (k === 'ok' && body.length > 1) { e.classList.add('joy'); if (MO.cel && full()) spark(e); }
    clearTimeout(e._t);
    let left = ms, t0 = Date.now();
    const arm = () => { t0 = Date.now(); e._t = setTimeout(() => { e.classList.remove('on'); tImp = 0; }, left); };
    e.onmouseenter = () => { clearTimeout(e._t); left -= Date.now() - t0; };
    e.onmouseleave = () => { if (e.classList.contains('on')) arm(); };
    arm();
  }
  window.toast = toastV3;

  /* ---------------------------------------------------------------- pointer: ripple, spotlight, primary glow, hero parallax */
  document.addEventListener('pointerdown', ev => {
    const b = ev.target.closest && ev.target.closest('.btn');
    if (!b || off() || b.disabled) return;
    const r = b.getBoundingClientRect(), s = Math.max(r.width, r.height) * 2.2;
    const i = document.createElement('i'); i.className = 'v3rip';
    i.style.cssText = `width:${s}px;height:${s}px;left:${ev.clientX - r.left - s / 2}px;top:${ev.clientY - r.top - s / 2}px`;
    b.appendChild(i); setTimeout(() => i.remove(), 650);
  }, { passive: true });
  let mvQ = null;
  document.addEventListener('pointermove', ev => {
    if (mvQ) return;
    mvQ = requestAnimationFrame(() => {
      mvQ = null;
      const el = ev.target.closest && ev.target.closest('.v3s,.btn.pri');
      if (el) { const r = el.getBoundingClientRect(); el.style.setProperty('--mx', (ev.clientX - r.left) + 'px'); el.style.setProperty('--my', (ev.clientY - r.top) + 'px'); }
      const hero = full() && ev.target.closest && ev.target.closest('.hero');
      if (hero) { const r = hero.getBoundingClientRect(), sc = hero.querySelector('.hero-scene'); if (sc) { sc.style.setProperty('--px', ((ev.clientX - r.left) / r.width - .5) * -14 + 'px'); sc.style.setProperty('--py', ((ev.clientY - r.top) / r.height - .5) * -10 + 'px'); } }
    });
  }, { passive: true });

  /* hero headline: word-by-word reveal, once per session */
  let heroDone = false;
  function heroWords() {
    if (heroDone || off()) return;
    const h = document.querySelector('#pg-home.on .hero h2'); if (!h || h.dataset.v3w) return;
    heroDone = true; h.dataset.v3w = 1;
    const words = h.textContent.split(/(\s+)/);
    h.innerHTML = '';
    let i = 0;
    words.forEach(w => { if (/^\s+$/.test(w)) { h.appendChild(document.createTextNode(w)); return; } const s = document.createElement('span'); s.className = 'w v3-word'; s.style.setProperty('--i', i++); s.textContent = w; h.appendChild(s); });
  }

  /* ---------------------------------------------------------------- celebration */
  const COLORS = ['#f2a33a', '#ffc56f', '#3fc9b4', '#7beadb', '#ff8a5c', '#f5ecdb'];
  let lastBig = 0, conf = null;
  function confetti(n, ox, oy, spread) {
    if (off() || !MO.cel) return;
    let c = document.getElementById('v3conf');
    if (!c) { c = document.createElement('canvas'); c.id = 'v3conf'; document.body.appendChild(c); }
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = innerWidth * dpr; c.height = innerHeight * dpr;
    const g = c.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const P = conf && conf.P || [];
    const sources = ox == null ? [[innerWidth * .08, innerHeight + 10, -1], [innerWidth * .92, innerHeight + 10, 1]] : [[ox, oy, 0]];
    for (let i = 0; i < n; i++) {
      const [sx, sy, side] = sources[i % sources.length];
      const ang = ox == null ? (-Math.PI / 2 + side * -(.25 + Math.random() * .45)) : (Math.random() * Math.PI * 2);
      const sp = ox == null ? 11 + Math.random() * 9 : (2 + Math.random() * (spread || 5));
      P.push({ x: sx, y: sy, vx: Math.cos(ang) * sp, vy: Math.sin(ang) * sp, w: 5 + Math.random() * 6, h: 8 + Math.random() * 8, r: Math.random() * 6.28, vr: (Math.random() - .5) * .3,
        c: COLORS[(Math.random() * COLORS.length) | 0], life: 0, max: ox == null ? 210 + Math.random() * 60 : 50 + Math.random() * 25, round: Math.random() < .3 });
    }
    if (conf) { conf.P = P; return; }
    conf = { P };
    let last = performance.now();
    const tick = now => {                              // time-based: same speed and length on 60, 144 or 240 Hz screens
      const dt = Math.min(4, Math.max(0.25, ((now || performance.now()) - last) / 16.667)); last = now || performance.now();
      const damp = Math.pow(.985, dt);
      g.clearRect(0, 0, innerWidth, innerHeight);
      const L = conf.P;
      for (let i = L.length - 1; i >= 0; i--) {
        const p = L[i];
        p.life += dt; p.vy += .32 * dt; p.vx *= damp; p.vy *= damp; p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.vr * dt;
        const a = Math.max(0, 1 - p.life / p.max);
        if (a <= 0 || p.y > innerHeight + 40) { L.splice(i, 1); continue; }
        g.save(); g.globalAlpha = Math.min(1, a * 1.6); g.translate(p.x, p.y); g.rotate(p.r); g.fillStyle = p.c;
        if (p.round) { g.beginPath(); g.arc(0, 0, p.w / 2, 0, 6.28); g.fill(); } else { g.scale(1, Math.cos(p.life * .12)); g.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); }
        g.restore();
      }
      if (L.length) requestAnimationFrame(tick); else { c.remove(); conf = null; }
    };
    requestAnimationFrame(tick);
  }
  function spark(el) { const r = el.getBoundingClientRect(); confetti(22, r.left + 24, r.top + r.height / 2, 5); }
  function celebrate(kind, title, sub, action) {
    if (kind !== 'big') { if (MO.cel && full()) confetti(26, innerWidth / 2, innerHeight - 80, 6); return; }
    const now = Date.now();
    if (now - lastBig < 8000) { toastV3('✓ ' + (title || 'انجام شد'), 4000); return; }
    lastBig = now;
    if (!MO.cel || off()) { toastV3('✓ ' + (title || 'انجام شد'), 5000); return; }
    if (full()) { confetti(170); setTimeout(() => confetti(60), 380); }
    const old = document.getElementById('v3cel'); if (old) old.remove();
    const w = document.createElement('div'); w.id = 'v3cel';
    const esc2 = s => String(s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    w.innerHTML = `<div class="cb" role="status"><div class="ck"><svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></div>
      <h3>${esc2(title || 'انجام شد')}</h3>${sub ? `<p>${esc2(sub)}</p>` : '<p></p>'}
      <div class="row">${action ? `<button class="btn pri" data-cel="go">${esc2(action.t)}</button>` : ''}<button class="btn ghost" data-cel="x">بستن</button></div></div>`;
    document.body.appendChild(w);
    const close = () => { if (!w.isConnected) return; w.classList.add('out'); setTimeout(() => w.remove(), 300); document.removeEventListener('keydown', onKey, true); };
    const onKey = e => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey, true);
    w.addEventListener('click', e => { const b = e.target.closest('[data-cel]'); if (!b) return; if (b.dataset.cel === 'go' && action) { try { action.fn ? action.fn() : go(action.go, action.tab || 0); } catch (er) { } } close(); });
    setTimeout(close, action ? 6500 : 4200);
  }
  window.celebrate = celebrate;

  /* project-level moments seen through the 3 s poll: all stages done = big */
  let lastPct = null, lastPid = null;
  if (typeof window.poll === 'function') {
    const _poll = window.poll;
    window.poll = async function () {
      const r = await _poll.apply(this, arguments);
      try {
        const a = typeof act === 'function' ? act() : null;
        if (a) {
          if (a.id === lastPid && lastPct !== null && lastPct < 100 && a.pct >= 100) celebrate('big', 'همه‌ی مرحله‌های ' + a.id.split('_')[0] + ' تمام شد', a.title, { t: 'برو به خروجی و انتشار', go: 'export' });
          lastPid = a.id; lastPct = a.pct;
        }
      } catch (e) { }
      return r;
    };
  }

  /* ---------------------------------------------------------------- Settings > Appearance and motion */
  function moCard() {
    const sw = (k, label, hint) => `<div class="row" style="padding:8px 0;border-bottom:1px dashed var(--line);flex-wrap:nowrap"><div class="switch ${MO[k] ? 'on' : ''}" data-mo-sw="${k}"></div><div><b style="font-size:13px">${label}</b><div class="faint" style="font-size:12px">${hint}</div></div></div>`;
    const L = [['full', 'کامل'], ['calm', 'آرام'], ['off', 'خاموش']];
    const cur = MO.set ? MO.level : (reduced() ? 'calm' : MO.level);
    return `<div class="card" id="moCard"><h3>ظاهر و حرکت</h3><p class="sub">طراحی v4 «منشور لاگون»: شبِ لاگون با جزئیات نورانی، روزِ مریمی و سبز لاگونی. کار تکراری فوری است، لحظه‌های مهم جشن دارند. روی همین کامپیوتر ذخیره می‌شود و فوری اعمال می‌شود.</p>
      <div class="field"><label>سطح حرکت</label><div class="mo-seg" id="moSeg">${L.map(([k, t]) => `<button data-mo-lv="${k}" class="${cur === k ? 'on' : ''}">${t}</button>`).join('')}</div>
      <span class="hint">کامل: کج شدن سه‌بعدی کارت‌ها، دکمه‌های مغناطیسی، کرم‌شب‌تاب‌ها، ظاهر شدن هنگام اسکرول، جابه‌جایی صفحه و جشن · آرام: فقط محو کوتاه · خاموش: بدون حرکت${reduced() && !MO.set ? ' · ویندوز «کاهش حرکت» دارد، پس پیش‌فرض «آرام» است' : ''}</span></div>
      ${sw('amb', 'شفق، ذره‌ها و دانه‌ی فیلم', 'نور آرام پشت برنامه، کرم‌شب‌تاب‌های صفحه‌ی خانه و دانه‌ی ریز فیلم؛ وقتی پنجره پنهان است می‌ایستد')}
      ${sw('glass', 'شیشه و blur', 'نوار عنوان، کناری، پالت و toast شیشه‌ای؛ برای کامپیوتر ضعیف خاموش کن')}
      ${sw('cel', 'جشن پایان کار', 'وقتی رندر یا مسیر خودکار تمام شد')}
      <div class="row" style="margin-top:12px"><button class="btn" data-mo-act="demo">🎉 یک جشن نشانم بده</button><button class="btn ghost" data-mo-act="reset">پیش‌فرض</button></div></div>`;
  }
  if (typeof PAGES !== 'undefined' && PAGES.settings) {
    const _set = PAGES.settings;
    PAGES.settings = async function (pg) {
      const r = await _set.apply(this, arguments);
      try {
        if (!pg.querySelector('#moCard')) { const g = pg.querySelector('.grid'); if (g) g.insertAdjacentHTML('afterbegin', moCard()); }
        if (!pg._moBound) {
          pg._moBound = true;
          pg.addEventListener('click', ev => {
            const lv = ev.target.closest('[data-mo-lv]');
            if (lv) { MO.level = lv.dataset.moLv; MO.set = true; saveMo(); pg.querySelectorAll('[data-mo-lv]').forEach(b => b.classList.toggle('on', b === lv)); toastV3('حرکت: ' + lv.textContent); return; }
            const s = ev.target.closest('[data-mo-sw]');
            if (s) { s.classList.toggle('on'); MO[s.dataset.moSw] = s.classList.contains('on'); saveMo(); return; }
            const a = ev.target.closest('[data-mo-act]');
            if (a && a.dataset.moAct === 'demo') celebrate('big', 'این یک جشن آزمایشی است', 'وقتی رندر نهایی یا مسیر خودکار تمام شود همین را می‌بینی', { t: 'برو به مسیر خودکار', go: 'auto' });
            if (a && a.dataset.moAct === 'reset') { Object.keys(MO).forEach(k => delete MO[k]); Object.assign(MO, MO_DEF); saveMo(); const c = pg.querySelector('#moCard'); if (c) c.outerHTML = moCard(); }
          });
        }
      } catch (e) { }
      return r;
    };
  }
  window.V3 = { MO, applyMo, saveMo, confetti, placeInk, placeTabInk };

  /* first paint */
  const boot = () => { placeInk(); placeTabInk(); navAt = performance.now(); freshPage(); heroWords(); };
  if (document.readyState === 'complete') setTimeout(boot, 50); else window.addEventListener('load', () => setTimeout(boot, 50));
  const _h = typeof PAGES !== 'undefined' && PAGES.home;
  if (_h) PAGES.home = function () { const r = _h.apply(this, arguments); setTimeout(heroWords, 0); return r; };
})();

/* 1.3.0 B8: a missing picture never shows the broken-image icon (capture: img error events do not bubble) */
document.addEventListener('error', e => {
  const t = e.target;
  if (t && t.tagName === 'IMG' && !t.dataset.v3err) { t.dataset.v3err = '1'; t.classList.add('v3-broken'); }
}, true);
