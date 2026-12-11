/* Trilomo Studio – runs inside an engine page (MemeVault / Mascot Studio / VoiceStudio) shown in the Trilomo window.
   Injected by Trilomo's proxy; the engine's own files are not changed. It only:
   - follows the Trilomo theme + font (Estedad) and palette,
   - lets the Trilomo sidebar open a page of the engine (route),
   - hides the engine's own sidebar when Trilomo's sidebar already shows the same links (never removes anything: one click shows it again),
   - forwards the Trilomo command palette key (Ctrl+Shift+K / F1),
   - phase 7: optional skin (Settings > engine_skin) so the engines match Trilomo's design system. */
(function () {
  var me = document.currentScript;
  var src = me && me.src || '';
  var E = (src.match(/[?&]e=(\w+)/) || [])[1] || '';
  var HUB = 'http://127.0.0.1:' + ((me && me.getAttribute('data-hub')) || '8700');
  var inFrame = window.parent && window.parent !== window;
  var root = document.documentElement;
  root.classList.add('tri-embed', 'tri-' + E);
  if (!inFrame) root.classList.remove('tri-embed');

  var css = '' +
    "@font-face{font-family:'Estedad';font-style:normal;font-weight:100 900;font-display:swap;src:url(/__trilomo/fonts/estedad-ar.woff2) format('woff2');unicode-range:U+0600-06FF,U+0750-077F,U+0870-088E,U+0890-0891,U+0897-08E1,U+08E3-08FF,U+200C-200F,U+2010-2011,U+204F,U+2E41,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC}" +
    "@font-face{font-family:'Plus Jakarta Sans';font-style:normal;font-weight:300 800;font-display:swap;src:url(/__trilomo/fonts/jak-latin.woff2) format('woff2');unicode-range:U+0000-00FF,U+2000-200B,U+2012-206F}" +
    /* MemeVault: Trilomo shows these links in its own sidebar; the library page keeps MemeVault's sidebar */
    "html.tri-embed.tri-mv.tri-noside #app{grid-template-columns:1fr!important}" +
    "html.tri-embed.tri-mv.tri-noside #side{display:none!important}" +
    "html.tri-embed ::-webkit-scrollbar{width:10px;height:10px}html.tri-embed ::-webkit-scrollbar-thumb{background:rgba(127,160,150,.28);border-radius:10px;border:2px solid transparent;background-clip:content-box}";
  /* Phase 7 skin: Trilomo design system v2 on top of the engine page. Only inside Trilomo, only when
     Settings > "ظاهر یکدست" is on (data-skin=1). The engine files are never changed; off = original look. */
  var SKIN = !me || me.getAttribute('data-skin') !== '0';
  if (SKIN && inFrame) root.classList.add('tri-skin');
  var D = 'html.tri-embed.tri-skin.tri-mv', L = D + '[data-theme=light]';
  var M = 'html.tri-embed.tri-skin.tri-ms', ML = M + '[data-tri-theme=light]';
  var skinCss = [
    /* MemeVault uses the same token names as Trilomo, so the palette is a token swap */
    D + "{--ff:'Estedad','Plus Jakarta Sans',Tahoma,sans-serif;--ff-display:'Estedad','Plus Jakarta Sans',sans-serif;" +
      "--bg:#0f1512;--bg2:#131a16;--panel:#172019;--panel2:#1d2720;--panel3:#253128;--line:rgba(240,226,196,.075);--line2:rgba(240,226,196,.13);" +
      "--text:#f5ecdb;--muted:#b4b19c;--faint:#878a76;--teal:#3fc9b4;--teal2:#2aa592;--red:#ff6c57;--yellow:#f6c14b;--blue:#62bfe9;--green:#86d38f;--pink:#ff7c9c;--orange:#f2a33a;" +
      "--on-accent:#1f1303;--on-teal:#05241f;--grad:linear-gradient(#f2a33a,#f2a33a);--grad-lagoon:linear-gradient(#3fc9b4,#3fc9b4);--grad-soft:linear-gradient(transparent,transparent);" +
      "--topbg:#131a16;--code:#0c110e;--dash:#1d2720;--hover:rgba(240,226,196,.05);--media:#0c110e;--shadow:none;--glow1:transparent;--glow2:transparent;--glow3:transparent;--r:14px;--r-sm:10px}",
    L + "{--bg:#f3f3f1;--bg2:#ebebe8;--panel:#ffffff;--panel2:#f7f7f5;--panel3:#ececea;--line:rgba(20,24,22,.085);--line2:rgba(20,24,22,.15);" +
      "--text:#181b19;--muted:#555b57;--faint:#878d89;--teal:#0c7a6c;--teal2:#09695d;--red:#c43c2a;--yellow:#946200;--blue:#1b6fa3;--green:#2a7a3e;--pink:#b33a64;--orange:#b86508;" +
      "--on-accent:#221301;--on-teal:#fff;--grad:linear-gradient(#ec9a2f,#ec9a2f);--grad-lagoon:linear-gradient(#0c7a6c,#0c7a6c);--topbg:#f7f7f5;--code:#f1f1ef;--dash:#ececea;--hover:rgba(20,24,22,.045);--media:#ececea;--shadow:0 1px 2px rgba(20,24,22,.05)}",
    D + " body{background:var(--bg)!important;background-image:none!important}",
    D + " h1," + D + " h2," + D + " h3," + D + " h4," + D + " b," + D + " strong{font-weight:600!important;letter-spacing:0!important}",
    D + " *{letter-spacing:0!important;text-transform:none!important}",
    /* gradient text -> plain text, coloured marks stay as small flat accents */
    D + " .kpi .v," + D + " .shelfbar button.on .n{background:none!important;-webkit-text-fill-color:currentColor!important;color:var(--text)!important}",
    D + " h1:after," + D + " h2:before," + D + " .kpi:before," + D + " .modal .box:before," + D + " #side .brand:after{background:var(--orange)!important;box-shadow:none!important}",
    /* buttons: primary = mango, default = lagoon, secondary = neutral (same hierarchy, flat) */
    D + " .btn{border-radius:10px!important;font-weight:500!important;box-shadow:none!important}",
    D + " .btn:hover{filter:none!important;transform:none!important;background:color-mix(in srgb,var(--teal) 86%,#fff)}",
    D + " .btn.sec:hover{background:var(--panel3)!important}",
    D + " .btn.hot{box-shadow:none!important}" + D + " .btn.hot:hover{background:color-mix(in srgb,var(--orange) 88%,#fff)!important}",
    D + " .chip.on," + D + " .shelfbar button.on{background:color-mix(in srgb,var(--orange) 14%,transparent)!important;color:var(--orange)!important;border-color:color-mix(in srgb,var(--orange) 42%,transparent)!important}",
    D + " #side nav a.active{background:var(--panel2)!important;box-shadow:none!important}",
    D + " #side nav a.active:before{background:var(--orange)!important;width:2px!important}",
    D + " #side .brand .mark{background:var(--orange)!important;box-shadow:none!important}",
    D + " .dot.green," + D + " .dot.yellow," + D + " .dot.red," + D + " .ov.lic," + D + " .tier.hy{box-shadow:none!important}",
    D + " #q:focus," + D + " input:focus," + D + " textarea:focus," + D + " select:focus{box-shadow:0 0 0 3px color-mix(in srgb,var(--orange) 16%,transparent)!important;border-color:color-mix(in srgb,var(--orange) 45%,transparent)!important}",
    D + " .card," + D + " .kpi," + D + " .idcard{box-shadow:none!important;backdrop-filter:none!important}",
    D + " .idcard{background:var(--panel)!important;border:1px solid var(--line)!important}",
    D + " #bulk," + D + " .toast{box-shadow:var(--shadow-lg,0 20px 50px -24px rgba(0,0,0,.6))!important}",
    D + " .g-hi{animation:none!important;outline:2px solid var(--orange)!important}",
    D + " #top," + D + " header{backdrop-filter:none!important}",
    /* Mascot Studio: its own token names */
    M + "{--bg:#0f1512;--bg2:#131a16;--bg3:#1d2720;--bg4:#253128;--line:rgba(240,226,196,.13);--tx:#f5ecdb;--dim:#b4b19c;--acc:#f2a33a;--acc2:#ffbd63}",
    ML + "{--bg:#f3f3f1;--bg2:#ffffff;--bg3:#ebebe8;--bg4:#dfdfdc;--line:rgba(20,24,22,.15);--tx:#181b19;--dim:#555b57;--acc:#ec9a2f;--acc2:#9a5300}",
    M + "," + M + " body{font-family:'Estedad','Plus Jakarta Sans',Tahoma,sans-serif!important}",
    M + " button.primary{background:var(--acc)!important;border-color:transparent!important;color:#1f1303!important;font-weight:500;box-shadow:none!important}",
    M + " button.tog.on{background:color-mix(in srgb,#3fc9b4 18%,transparent)!important;border-color:#3fc9b4!important}",
    M + " #top{background:var(--bg2)!important}",
    M + " *{letter-spacing:0!important}"
  ].join('');
  if (SKIN) css += skinCss;
  var st = document.createElement('style');
  st.id = 'trilomo-embed-css';
  st.textContent = css;
  (document.head || root).appendChild(st);

  function post(m) {
    if (!inFrame) return;
    m.e = E;
    if (window.parent === window || window.parent !== window.top) return;     // only the engine page itself, not its own inner frames
    try { window.parent.postMessage(m, HUB); } catch (e) { }
  }

  function setTheme(t) {
    root.setAttribute('data-tri-theme', t);
    if (E === 'mv') {
      try {
        root.setAttribute('data-theme', t);
        localStorage.setItem('memevault-theme', t);
        localStorage.setItem('dossier-theme', t);
        if (window.setThemeBtn) window.setThemeBtn();
        if (window.dashTheme) window.dashTheme();
      } catch (e) { }
    }
  }

  window.addEventListener('message', function (ev) {
    if (ev.origin !== HUB) return;
    var m = ev.data || {};
    if (m.t === 'theme') setTheme(m.v);
    if (m.t === 'side') root.classList.toggle('tri-noside', !m.show);
    if (m.t === 'nav' && typeof m.hash === 'string') { if (location.hash !== m.hash) location.hash = m.hash; }
    if (m.t === 'call' && E === 'mv' && /^(guideOpen|openDl|openAiTag|rescan)$/.test(m.fn || '') && typeof window[m.fn] === 'function') window[m.fn]();
    if (m.t === 'click' && typeof m.sel === 'string') { var b = document.querySelector(m.sel); if (b) b.click(); }
  });

  window.addEventListener('hashchange', function () { post({ t: 'route', hash: location.hash }); });
  window.addEventListener('keydown', function (e) {
    if ((e.ctrlKey && e.shiftKey && (e.key === 'K' || e.key === 'k')) || e.key === 'F1') {
      e.preventDefault(); post({ t: 'palette' });
    }
  }, true);
  function ready() { post({ t: 'ready', hash: location.hash, title: document.title }); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready); else ready();
})();
