/* ================================================================
   Trilomo motion v4 — "Prism Lagoon" (1.4.0). Loaded after motion.js; only adds, never replaces page logic.
   - theme switch: circular reveal from the button (View Transitions)
   - cards: 3D tilt + glare + animated prism edge; stage cards get a big outlined number
   - primary buttons: magnetic pull; hero: fireflies (night) / sparkles (day) that shy away from the cursor
   - scroll reveal for everything below the fold, scroll progress line, cursor light, stage-head pop
   - a 1-second intro once per session (click / any key skips)
   Respects html[data-motion=full|calm|off] (Settings › Appearance and motion) and the "aurora" switch.
   ================================================================ */
(function () {
  'use strict';
  const H = document.documentElement;
  const lvl = () => H.dataset.motion || 'full';
  const full = () => lvl() === 'full';
  const off = () => lvl() === 'off';
  const fine = window.matchMedia ? matchMedia('(hover:hover) and (pointer:fine)').matches : true;
  const $q = (s, r = document) => r.querySelector(s);

  /* ---------------------------------------------------------------- layers */
  function layer(id, parent = document.body, first = true) {
    let e = document.getElementById(id);
    if (!e) { e = document.createElement('div'); e.id = id; e.setAttribute('aria-hidden', 'true'); first ? parent.insertBefore(e, parent.firstChild) : parent.appendChild(e); }
    return e;
  }
  layer('v4grain');
  const cur = layer('v4cursor');
  const stage = document.getElementById('stage');
  const prog = stage ? layer('v4prog', stage, false) : null;

  /* ---------------------------------------------------------------- intro (once per session) */
  (function intro() {
    let seen = false;
    try { seen = sessionStorage.getItem('trilomo-v4-intro') === '1'; sessionStorage.setItem('trilomo-v4-intro', '1'); } catch (e) { }
    if (seen || !full()) return;
    const w = document.createElement('div');
    w.id = 'v4intro';
    w.innerHTML = '<div class="in-c"><svg viewBox="0 0 64 64"><use href="#i-logo"/></svg><b>Trilomo</b><span>Studio</span><i></i></div>';
    const css = document.createElement('style');
    css.textContent = `#v4intro{position:fixed;inset:0;z-index:999;display:grid;place-items:center;background:var(--bg);transition:opacity .45s var(--e-out),filter .45s var(--e-out)}
#v4intro::before{content:'';position:absolute;inset:0;background:radial-gradient(40% 50% at 50% 50%,var(--glow1),transparent 70%);opacity:.55;animation:v4inGlow 1.2s var(--e-out) both}
#v4intro .in-c{position:relative;display:flex;align-items:center;gap:12px;direction:ltr}
#v4intro svg{width:58px;height:58px;filter:drop-shadow(0 8px 24px var(--glow1));animation:v4inLogo .8s var(--spring-pop) both}
#v4intro b{font:800 34px var(--ff-lat);letter-spacing:-.02em;background:var(--grad-ink);-webkit-background-clip:text;background-clip:text;color:transparent;animation:v4inTxt .7s .15s var(--e-out) both}
#v4intro span{font:600 13px var(--ff-lat);letter-spacing:.3em;text-transform:uppercase;background:var(--grad-prism);background-size:300% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:v4inTxt .7s .28s var(--e-out) both,v4prism 6s linear infinite;align-self:flex-end;margin-bottom:8px}
#v4intro i{position:absolute;left:0;right:0;bottom:-14px;height:2px;border-radius:2px;background:var(--grad);transform-origin:left;animation:v4inBar .9s .2s var(--e-io) both;box-shadow:0 0 14px var(--glow1)}
#v4intro.out{opacity:0;filter:blur(10px);pointer-events:none}
@keyframes v4inLogo{from{transform:scale(.3) rotate(-40deg);opacity:0}}
@keyframes v4inTxt{from{opacity:0;transform:translateX(-14px);filter:blur(8px)}}
@keyframes v4inBar{from{transform:scaleX(0)}}
@keyframes v4inGlow{from{opacity:0;transform:scale(.6)}}`;
    document.head.appendChild(css);
    document.body.appendChild(w);
    const done = () => { if (w.classList.contains('out')) return; w.classList.add('out'); setTimeout(() => { w.remove(); css.remove(); }, 500); bootNav(); };
    w.addEventListener('pointerdown', done);
    window.addEventListener('keydown', done, { once: true });
    setTimeout(done, 1250);
  })();

  /* sidebar items fly in once at boot */
  let navBooted = false;
  function bootNav() {
    if (navBooted || off()) return; navBooted = true;
    document.querySelectorAll('#nav .navi, .sidefoot .navi').forEach((n, i) => {
      n.animate([{ opacity: 0, transform: 'translateX(18px)', filter: 'blur(4px)' }, { opacity: 1, transform: 'none', filter: 'blur(0)' }],
        { duration: full() ? 520 : 200, delay: full() ? i * 28 : 0, easing: 'cubic-bezier(.23,1,.32,1)', fill: 'backwards' });
    });
  }

  /* ---------------------------------------------------------------- decorate cards and buttons */
  const TILT = '.stagecard,.pcard,.ps-card,.mu-card,.feat';
  const EDGE = '.stagecard,.pcard,.ps-card,.mu-card,.feat,.recent';
  const MAG = '.btn.pri,.hero-act .btn';
  function decorate(root) {
    if (!root || !root.querySelectorAll) return;
    const each = (sel, fn) => { if (root.matches && root.matches(sel)) fn(root); root.querySelectorAll(sel).forEach(fn); };
    each(EDGE, el => {
      if (el._v4e) return; el._v4e = 1;
      el.classList.add('v4b');
      const e = document.createElement('span'); e.className = 'v4edge'; el.appendChild(e);
    });
    each(TILT, el => {
      if (el._v4t) return; el._v4t = 1;
      el.classList.add('v4t');
      const g = document.createElement('span'); g.className = 'v4glare'; el.appendChild(g);
    });
    each('.stagecard', el => {
      if (el._v4w) return; el._v4w = 1;
      const n = el.querySelector('.n'); if (!n) return;
      const w = document.createElement('span'); w.className = 'v4wm'; w.textContent = n.textContent.trim(); el.insertBefore(w, el.firstChild);
    });
    each(MAG, el => el.classList.add('v4m'));
    each('.hero', heroFx);
  }

  /* ---------------------------------------------------------------- scroll reveal */
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(ents => {
    let k = 0;
    for (const en of ents) {
      if (!en.isIntersecting) continue;
      const el = en.target; io.unobserve(el);
      el.style.setProperty('--ri', Math.min(k++, 8));
      el.classList.add('v4-in');
      const clean = () => { el.classList.remove('v4-rv', 'v4-in'); el.style.removeProperty('--ri'); };
      setTimeout(clean, 1300);
    }
  }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' }) : null;
  const REVEAL = '.card,.stagecard,.pcard,.prow,.recent,.ps-card,.feat,.gd-step,.aq-st,.sb-card,.mu-card,.qc-row,.md-card,.rt-card,.up-card,.sect-t,.grid>div';
  function reveal(root) {
    if (!io || off() || !root || !root.querySelectorAll) return;
    const vh = window.innerHeight;
    const els = [];
    if (root.matches && root.matches(REVEAL)) els.push(root);
    els.push(...root.querySelectorAll(REVEAL));
    for (const el of els) {
      if (el._v4r) continue; el._v4r = 1;
      if (!el.closest('.page') || el.parentElement.closest('.v4-rv')) continue;
      const r = el.getBoundingClientRect();
      if (r.top < vh - 20 || r.height === 0) continue;          // already visible (or hidden): v3 entrance handles it
      el.classList.remove('v3-in');
      el.classList.add('v4-rv');
      io.observe(el);
    }
  }

  if (stage) {
    new MutationObserver(ms => {
      for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) { decorate(n); }
      requestAnimationFrame(() => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) reveal(n); });
    }).observe(stage, { childList: true, subtree: true });
  }

  /* ---------------------------------------------------------------- pointer: tilt, magnetic, cursor light */
  let pv = null, pq = 0, tiltEl = null, magEl = null, lastX = innerWidth - 60, lastY = 22;
  function resetTilt(el) { if (!el) return; el.classList.remove('v4-on'); el.style.removeProperty('--rx'); el.style.removeProperty('--ry'); }
  function resetMag(el) { if (!el) return; el.style.removeProperty('--tx'); el.style.removeProperty('--ty'); }
  document.addEventListener('pointermove', ev => {
    pv = ev; lastX = ev.clientX; lastY = ev.clientY;
    if (pq) return;
    pq = requestAnimationFrame(() => {
      pq = 0; const e = pv; if (!e) return;
      if (!fine || !full()) { if (tiltEl) { resetTilt(tiltEl); tiltEl = null; } cur.classList.remove('on'); return; }
      cur.style.setProperty('--cx', e.clientX + 'px'); cur.style.setProperty('--cy', e.clientY + 'px');
      const inMain = e.target.closest && e.target.closest('#main');
      cur.classList.toggle('on', !!inMain && !e.target.closest('#frames iframe'));
      const t = e.target.closest ? e.target.closest('.v4t') : null;
      if (t !== tiltEl) { resetTilt(tiltEl); tiltEl = t; }
      if (t) {
        const r = t.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
        t.style.setProperty('--rx', ((0.5 - y) * 5).toFixed(2) + 'deg');
        t.style.setProperty('--ry', ((x - 0.5) * 6).toFixed(2) + 'deg');
        t.style.setProperty('--ga', (Math.atan2(y - 0.5, x - 0.5) * 180 / Math.PI + 90).toFixed(0) + 'deg');
        t.classList.add('v4-on');
      }
      const m = e.target.closest ? e.target.closest('.v4m') : null;
      if (m !== magEl) { resetMag(magEl); magEl = m; }
      if (m) {
        const r = m.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        m.style.setProperty('--tx', Math.max(-7, Math.min(7, dx * 0.22)).toFixed(1) + 'px');
        m.style.setProperty('--ty', Math.max(-5, Math.min(5, dy * 0.3)).toFixed(1) + 'px');
      }
    });
  }, { passive: true });
  document.addEventListener('pointerleave', () => { cur.classList.remove('on'); resetTilt(tiltEl); tiltEl = null; resetMag(magEl); magEl = null; });
  document.addEventListener('pointerdown', ev => { lastX = ev.clientX; lastY = ev.clientY; }, { capture: true, passive: true });

  /* ---------------------------------------------------------------- scroll progress */
  document.addEventListener('scroll', ev => {
    const p = ev.target; if (!prog || !p.classList || !p.classList.contains('page')) return;
    const max = p.scrollHeight - p.clientHeight;
    prog.style.setProperty('--sp', max > 40 ? (p.scrollTop / max).toFixed(3) : 0);
  }, { capture: true, passive: true });
  const resetProg = () => prog && prog.style.setProperty('--sp', 0);

  /* ---------------------------------------------------------------- theme switch: circular reveal from the button */
  if (typeof window.setTheme === 'function') {
    const _set = window.setTheme;
    window.setTheme = function (t) {
      const now = H.getAttribute('data-theme');
      if (t === now || off() || !document.startViewTransition) return _set.apply(this, arguments);
      const args = arguments, self = this;
      const x = lastX, y = lastY, r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      H.classList.add('vt-theme');
      let vt;
      try { vt = document.startViewTransition(() => _set.apply(self, args)); } catch (e) { H.classList.remove('vt-theme'); return _set.apply(self, args); }
      vt.ready.then(() => {
        H.animate({ clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
          { duration: full() ? 760 : 320, easing: 'cubic-bezier(.65,0,.35,1)', pseudoElement: '::view-transition-new(root)' });
      }).catch(() => { });
      const done = () => H.classList.remove('vt-theme');
      vt.finished.catch(() => { }).then(done);
      setTimeout(done, 1500);                          // never leave the class behind (a skipped / slow transition)
    };
  }

  /* ---------------------------------------------------------------- stage head: number pop + title */
  function headFx() {
    if (off()) return;
    const n = $q('#shNum'), t = $q('#shTitle'), d = $q('#shDesc');
    const key = t ? t.textContent : '';
    if (key === headFx.k) return; headFx.k = key;
    [[n, 'v4-pop'], [t, 'v4-type'], [d, 'v4-type']].forEach(([el, c]) => { if (!el) return; el.classList.remove(c); void el.offsetWidth; el.classList.add(c); });
  }
  if (typeof window.renderHead === 'function') {
    const _rh = window.renderHead;
    window.renderHead = function () { const r = _rh.apply(this, arguments); headFx(); return r; };
  }
  if (typeof window.go === 'function') {
    const _go = window.go;
    window.go = function () { resetProg(); return _go.apply(this, arguments); };
  }

  /* ---------------------------------------------------------------- hero: prism edge, highlighted word, particles */
  function markWord() {
    const h = $q('.hero h2'); if (!h) return;
    h.querySelectorAll('.w').forEach(s => { if (/Trilomo/.test(s.textContent)) s.classList.add('v4hl'); });
    if (!h.querySelector('.v4hl') && !h.querySelector('.w')) h.innerHTML = h.innerHTML.replace(/Trilomo/, '<span class="w v4hl">Trilomo</span>');
  }
  function heroFx(hero) {
    if (hero._v4h) return; hero._v4h = 1;
    const e = document.createElement('span'); e.className = 'v4edge'; hero.appendChild(e);
    const c = document.createElement('canvas'); c.id = 'v4fx'; hero.insertBefore(c, hero.firstChild.nextSibling);
    setTimeout(markWord, 60); setTimeout(markWord, 400);
    particles(hero, c);
  }
  function particles(hero, c) {
    const ctx = c.getContext('2d'); if (!ctx) return;
    let W = 0, Hh = 0, dpr = 1, P = [], raf = 0, last = 0, mx = -999, my = -999, vis = true;
    const N = () => Math.round(Math.min(70, W * Hh / 9000));
    function size() {
      const r = hero.getBoundingClientRect(); dpr = Math.min(2, window.devicePixelRatio || 1);
      W = r.width; Hh = r.height; c.width = W * dpr; c.height = Hh * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      while (P.length < N()) P.push(mk(true)); P.length = N();
    }
    function mk(any) {
      const day = H.dataset.theme === 'light';
      return { x: Math.random() * W, y: any ? Math.random() * Hh : Hh + 10, r: day ? 0.8 + Math.random() * 2.2 : 0.8 + Math.random() * 1.9,
        vx: (Math.random() - 0.5) * 0.12, vy: -(0.08 + Math.random() * 0.28), ph: Math.random() * 6.28, sp: 0.6 + Math.random() * 1.6,
        hue: Math.random() < (day ? 0.55 : 0.7) ? 0 : 1 };
    }
    function draw(t) {
      raf = 0;
      if (!hero.isConnected) return;
      if (!vis || !full() || H.classList.contains('v3-hidden') || H.classList.contains('no-amb')) { ctx.clearRect(0, 0, W, Hh); return; }
      const dt = Math.min(48, t - (last || t)); last = t;
      const k = dt / 16.7, day = H.dataset.theme === 'light';
      ctx.clearRect(0, 0, W, Hh);
      ctx.globalCompositeOperation = day ? 'source-over' : 'lighter';
      for (const p of P) {
        const dx = p.x - mx, dy = p.y - my, d2 = dx * dx + dy * dy;
        if (d2 < 12000) { const f = (1 - d2 / 12000) * 0.9; p.vx += dx / Math.sqrt(d2 + 1) * f * 0.12; p.vy += dy / Math.sqrt(d2 + 1) * f * 0.12; }
        p.vx *= 0.985; p.vy = p.vy * 0.985 - 0.004;
        p.x += (p.vx + Math.sin(t / 1400 + p.ph) * 0.08) * k; p.y += p.vy * k;
        if (p.y < -10 || p.x < -20 || p.x > W + 20) Object.assign(p, mk(false));
        const tw = 0.45 + 0.55 * Math.abs(Math.sin(t / 1000 * p.sp + p.ph));
        const col = day ? (p.hue ? '232,160,60' : '63,150,100') : (p.hue ? '90,230,210' : '255,180,80');
        const a = day ? 0.28 * tw + 0.1 : 0.8 * tw;
        const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * (day ? 3 : 5));
        g.addColorStop(0, `rgba(${col},${a})`); g.addColorStop(1, `rgba(${col},0)`);
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, p.r * (day ? 3 : 5), 0, 6.283); ctx.fill();
        if (!day) { ctx.fillStyle = `rgba(255,245,220,${0.9 * tw})`; ctx.beginPath(); ctx.arc(p.x, p.y, p.r * 0.55, 0, 6.283); ctx.fill(); }
        else { ctx.strokeStyle = `rgba(255,252,240,${0.6 * tw})`; ctx.lineWidth = 0.8; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.stroke(); }
      }
      raf = requestAnimationFrame(draw);
    }
    const kick = () => { if (!raf) { last = 0; raf = requestAnimationFrame(draw); } };
    hero.addEventListener('pointermove', ev => { const r = hero.getBoundingClientRect(); mx = ev.clientX - r.left; my = ev.clientY - r.top; }, { passive: true });
    hero.addEventListener('pointerleave', () => { mx = my = -999; });
    if ('ResizeObserver' in window) new ResizeObserver(() => { size(); kick(); }).observe(hero);
    if ('IntersectionObserver' in window) new IntersectionObserver(es => { vis = es[0].isIntersecting; if (vis) kick(); }).observe(hero);
    new MutationObserver(() => { P = P.map(() => mk(true)); kick(); }).observe(H, { attributes: true, attributeFilter: ['data-theme', 'data-motion', 'class'] });
    size(); kick();
  }

  /* ---------------------------------------------------------------- boot */
  const boot = () => {
    if (stage) { decorate(stage); }
    if (!document.getElementById('v4intro')) bootNav();
    headFx();
  };
  if (document.readyState === 'complete') setTimeout(boot, 80); else window.addEventListener('load', () => setTimeout(boot, 80));
  window.V4 = { decorate, reveal, particles };
})();
