/* Trilomo Studio – phase 2: projects (one video = one folder), stage tracker, file drawer, inbox */
'use strict';
const P = { detail: null, detT: 0, list: null, dtab: 'stage', dl: null, sel: new Set(), form: false, busy: false };
const ST_FA = { todo: 'شروع نشده', wip: 'در حال کار', done: 'تمام', review: 'نیاز به بازبینی', skip: 'لازم نیست' };
const ST_IC = { todo: '⚪', wip: '🟡', done: '✅', review: '⚠️', skip: '⏭' };
const STAGE_IDS = STAGES.map(s => s.id);
const act = () => (S.st && S.st.project && S.st.project.active) || null;
const fmtSize = b => b > 1 << 30 ? (b / (1 << 30)).toFixed(1) + ' GB' : b > 1 << 20 ? (b / (1 << 20)).toFixed(1) + ' MB' : b > 1024 ? Math.round(b / 1024) + ' KB' : b + ' B';
const AUD = /\.(wav|mp3|m4a|aac|flac|ogg|opus)$/i, IMG = /\.(png|jpe?g|webp|gif|bmp)$/i, VID = /\.(mp4|mov|webm|mkv)$/i;
const fileIc = n => AUD.test(n) ? '🎵' : IMG.test(n) ? '🖼️' : VID.test(n) ? '🎬' : /\.psd$/i.test(n) ? '🎨' : /\.aepx?$/i.test(n) ? '✨' : /\.prproj$/i.test(n) ? '🎞️' : /\.(srt|vtt|xml)$/i.test(n) ? '📝' : /\.(txt|md|docx?|pdf)$/i.test(n) ? '📄' : '📦';
const furl = (id, f) => `/api/project/file?id=${encodeURIComponent(id)}&p=${encodeURIComponent(f.rel)}&src=${f.src || ''}`;

/* ------------------------------------------------------------------ sidebar: stage state on the numbers */
HOOK.navState = x => {
  const a = act();
  if (!a || !x.n) return '';
  const s = a.stages[x.id];
  return s && s !== 'todo' ? s : '';
};

/* ------------------------------------------------------------------ title bar chip + banner */
function drawChip() {
  const a = act(), c = $('#projChip');
  if (!S.st || !c) return;
  c.innerHTML = a ? `<span class="pid">${esc(a.id.split('_')[0])}</span><b>${esc(a.title)}</b><span class="ring" style="--p:${a.pct}"><i>${fa(a.pct)}</i></span>${a.review.length ? '<span class="rv" title="نیاز به بازبینی">⚠️</span>' : ''}`
    : `${ic('folder')}<b>${S.st.project.count ? 'یک پروژه انتخاب کن' : 'پروژه‌ی تازه'}</b>`;
}
function drawBanner() {
  const b = $('#banner'), a = act(), sg = S.st && S.st.project && S.st.project.suggest;
  if (!b) return;
  if (!a || !sg) { b.classList.add('hide'); b.innerHTML = ''; return; }
  const sig = a.id + sg.sid;
  if (b.dataset.sig === sig) return;
  b.dataset.sig = sig;
  b.innerHTML = `<span class="bi">✨</span><span>اسکریپت تازه‌ی <b>«${esc(sg.title)}»</b> در هسته‌ی محتوا ساخته شد. به پروژه‌ی <b>${esc(a.id.split('_')[0])} · ${esc(a.title)}</b> وصل شود؟ (صدا، تصویرها، راف‌کات و چک آن خودکار در مرحله‌ها دیده می‌شوند)</span>
    <span class="grow"></span><button class="btn sm teal" data-pact="link" data-sid="${sg.sid}">وصل کن</button><button class="btn sm ghost" data-pact="dismiss" data-sid="${sg.sid}">نه</button>`;
  b.classList.remove('hide');
}

/* ------------------------------------------------------------------ stage head: state of this stage in the active project */
HOOK.head = () => {
  const box = $('#shState'), a = act(), x = byId(S.view);
  if (!a || !x.n) { box.innerHTML = ''; return; }
  const st = a.stages[x.id];
  const d = P.detail && P.detail.id === a.id ? P.detail.stages_d[x.id] : null;
  const why = d ? d.why : '';
  const nx = STAGES[STAGE_IDS.indexOf(x.id) + 1];
  const html = `<div class="pst st-${st}" title="${esc(why || '')}"><span class="pico">${ST_IC[st]}</span><span class="pt"><b>${ST_FA[st]}</b>${why ? `<small>${esc(why)}</small>` : ''}</span></div>
    ${st === 'review' ? `<button class="btn sm teal" data-pact="stage" data-k="${x.id}" data-m="ack" title="بررسی کردم، مشکلی نیست">👌 بررسی شد</button>` : ''}
    ${st !== 'done' && st !== 'skip' ? `<button class="btn sm" data-pact="stage" data-k="${x.id}" data-m="done" title="این مرحله را دستی تمام‌شده بزن">${ic('ok')} تمام شد</button>` : ''}
    ${st === 'todo' || st === 'wip' ? `<button class="btn sm ghost" data-pact="stage" data-k="${x.id}" data-m="skip" title="برای این ویدیو لازم نیست">⏭</button>` : ''}
    ${d && d.manual ? `<button class="btn sm ghost" data-pact="stage" data-k="${x.id}" data-m="auto" title="برگشت به تشخیص خودکار">↺</button>` : ''}
    <button class="btn sm ghost" data-pact="openStage" data-k="${x.id}" title="پوشه‌ی این مرحله">${ic('folder')}</button>
    ${nx ? `<button class="btn sm ghost" data-go="${nx.id}" title="مرحله‌ی بعد: ${esc(nx.t)}">${esc(nx.t)} ←</button>` : ''}`;
  if (box.dataset.h !== html) { box.innerHTML = html; box.dataset.h = html; }
};

/* ------------------------------------------------------------------ poll */
let lastAct = '';
HOOK.poll = () => {
  drawChip(); drawBanner(); HOOK.head();
  const a = act();
  const key = a ? a.id + ':' + a.mtime + ':' + a.done + ':' + a.review.join() : '';
  const drawerOn = !$('#drawer').classList.contains('hide');
  const onProj = S.view === 'projects';
  if (a && (key !== lastAct || Date.now() - P.detT > 9000) && (drawerOn || onProj || byId(S.view).n)) loadDetail();
  if (!a && P.detail) { P.detail = null; drawDrawer(); }
  lastAct = key;
};
async function loadDetail() {
  const a = act(); if (!a) return;
  P.detT = Date.now();
  const r = await api('/api/project?id=' + encodeURIComponent(a.id));
  if (!r.ok) return;
  P.detail = r;
  HOOK.head(); drawDrawer();
  if (S.view === 'projects' && byId(S.view).tabs[S.tab].sub === 'active') drawActive($('#pg-projects'));
}
async function refreshAll() { await poll(); await loadDetail(); if (S.view === 'projects') PAGES.projects($('#pg-projects'), byId('projects').tabs[S.tab]); if (S.view === 'home') HOOK.home(); }

/* ------------------------------------------------------------------ actions (capture phase: buttons inside clickable cards) */
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-pact]');
  if (!b) return;
  ev.stopPropagation(); ev.preventDefault();
  const a = act(), pa = b.dataset.pact, id = b.dataset.id || (a && a.id);
  if (pa === 'link' || pa === 'dismiss') {
    const r = await api('/api/project/' + pa, { id, sid: b.dataset.sid === 'none' ? null : +b.dataset.sid });
    toast(r.ok ? (pa === 'link' ? 'وصل شد' : 'باشه، دیگر پیشنهاد نمی‌دهم') : 'نشد');
    if ($('#banner')) $('#banner').dataset.sig = ''; refreshAll();
  }
  if (pa === 'stage') {
    await api('/api/project/stage', { id, stage: b.dataset.k, manual: b.dataset.m === 'auto' ? null : b.dataset.m });
    if (b.dataset.m === 'done' && window.celebrate) celebrate('small');
    toast({ done: '✅ تمام شد', skip: '⏭ لازم نیست', ack: '👌 بازبینی شد', auto: '↺ خودکار', review: '⚠️ بازبینی', wip: '🟡' }[b.dataset.m] || '');
    refreshAll();
  }
  if (pa === 'openStage' || pa === 'openDir') {
    const sub = pa === 'openStage' ? ((P.detail && P.detail.stages_d[b.dataset.k] || {}).dir || '') : (b.dataset.sub || '.');
    const r = await api('/api/open', { what: 'project', id, sub: sub || '.' });
    if (!r.ok) toast('پوشه پیدا نشد'); else if (!S.st.win) toast(r.path);
  }
  if (pa === 'openFile' || pa === 'reveal') {
    const r = await api('/api/open', { what: pa === 'reveal' ? 'reveal' : 'file', id, p: b.dataset.p, src: b.dataset.src || '' });
    if (!r.ok) toast('فایل پیدا نشد'); else if (!S.st.win) toast(r.path);
  }
  if (pa === 'activate') {
    await api('/api/project/activate', { id: b.dataset.id }); toast('پروژه‌ی فعال: ' + b.dataset.id.split('_')[0]);
    P.detail = null; await refreshAll(); go('projects', 0);
  }
  if (pa === 'fromEp') {
    const r = await api('/api/project/new', { title: b.dataset.title || '', sid: +b.dataset.sid, format: 'short' });
    toast(r.ok ? (r.existed ? 'این اپیزود قبلاً پروژه بود؛ فعالش کردم' : 'پروژه ساخته و وصل شد') : 'نشد: ' + (r.msg || r.err));
    P.detail = null; await refreshAll(); go('projects', 0);
  }
  if (pa === 'migrate') {
    b.disabled = true;
    const r = await api('/api/project/migrate', {});
    toast(r.ok ? (r.made.length ? `${fa(r.made.length)} پروژه ساخته و وصل شد` : 'اپیزود تازه‌ای برای وصل کردن نبود') : 'نشد');
    refreshAll();
  }
  if (pa === 'move') {
    const row = b.closest('.frow'), dest = row.querySelector('select').value;
    if (!dest) { toast('مقصد را انتخاب کن'); return; }
    const r = await api('/api/project/move', { id, rel: b.dataset.p, dest });
    toast(r.ok ? 'رفت به ' + (P.detail.dests[dest] || dest) : 'نشد: ' + (r.msg || r.err)); loadDetail();
  }
  if (pa === 'moveAll') {
    const rows = $$('#drawer .frow[data-inbox]'); let n = 0;
    for (const row of rows) { const dest = row.querySelector('select').value; if (!dest) continue; const r = await api('/api/project/move', { id, rel: row.dataset.p, dest }); if (r.ok) n++; }
    toast(`${fa(n)} فایل سر جایش رفت`); loadDetail();
  }
  if (pa === 'dtab') { P.dtab = b.dataset.t; if (P.dtab === 'dl') loadDl(); drawDrawer(); }
  if (pa === 'pull') {
    const names = [...P.sel]; if (!names.length) { toast('اول فایل‌ها را تیک بزن'); return; }
    const r = await api('/api/project/pull', { id, names }); P.sel.clear();
    toast(r.ok ? `${fa(r.n)} فایل به صندوق ورودی کپی شد (اصل فایل‌ها در Downloads می‌مانند)` : 'نشد'); P.dtab = 'inbox'; loadDetail();
  }
  if (pa === 'newForm') { P.form = !P.form; if (S.view !== 'projects' || S.tab !== 1) go('projects', 1); else PAGES.projects($('#pg-projects'), byId('projects').tabs[1]); }
  if (pa === 'create') createFromForm();
  if (pa === 'pickRoot') {
    const r = await api('/api/pick_folder', {});
    if (!r.ok) { toast('مسیر را در تنظیمات بنویس'); go('settings'); return; }
    if (r.path) { await api('/api/config', { projects_dir: r.path }); toast('پوشه‌ی پروژه‌ها: ' + r.path); refreshAll(); }
  }
  if (pa === 'drawer') toggleDrawer(true);
}, true);

/* ------------------------------------------------------------------ home */
HOOK.home = async () => {
  const box = $('#homeProj'); if (!box) return;
  const r = await api('/api/projects'); P.list = r.items;
  const a = act();
  if (!r.items.length) {
    box.innerHTML = `<div class="card proj-cta" style="margin-top:14px"><div class="pc-ic">${ic('folder')}</div><div style="flex:1"><h3 style="margin:0 0 4px">هر ویدیو یک پوشه</h3>
      <p class="sub" style="margin:0">یک پروژه بساز تا همه‌ی فایل‌های یک ویدیو (اسکریپت، صدا، تصویر، PSD، پروژه‌ی افتر و پریمیر، خروجی) یک‌جا باشند و وضعیت هر مرحله خودکار دیده شود. پوشه: <span class="ltr-in">${esc(r.root)}</span></p></div>
      <button class="btn pri" data-pact="newForm">+ پروژه‌ی تازه</button><button class="btn" data-pact="migrate" title="اپیزودهایی که در هسته‌ی محتوا شروع کرده‌ای، هر کدام یک پروژه می‌شوند (فقط وصل، بدون جابه‌جایی)">${ic('refresh')} وصل کردن اپیزودهای ساخته‌شده</button></div>`;
    return;
  }
  const others = r.items.filter(x => !a || x.id !== a.id).slice(0, 4);
  box.innerHTML = `<div class="sect-t" style="margin-top:22px"><h3>پروژه‌ها</h3><span class="line"></span><button class="btn sm ghost" data-pact="newForm">+ پروژه‌ی تازه</button><button class="btn sm ghost" data-go="projects" data-tab="1">همه (${fa(r.items.length)})</button></div>
  <div class="grid ${others.length ? 'g2' : ''}">
    ${a ? `<div class="card proj-hero">
      <div class="row" style="flex-wrap:nowrap"><span class="pid big">${esc(a.id.split('_')[0])}</span><div style="flex:1;min-width:0"><h3 style="margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(a.title)}</h3>
      <div class="faint" style="font-size:12px">${a.format === 'long' ? 'ویدیو بلند' : 'Shorts'} · ${a.mode === 'step' ? 'قدم‌به‌قدم' : a.mode === 'full' ? '🚀 تمام‌خودکار' : '⚡ خودکار با ایستگاه'}${a.mv_sid != null ? ' · 🔗 هسته‌ی محتوا #' + a.mv_sid : ''}</div></div>
      <span class="ring lg" style="--p:${a.pct}"><i>${fa(a.pct)}٪</i></span></div>
      ${segs(a)}
      ${a.review.length ? `<div class="pill warn" style="margin-top:10px">⚠️ نیاز به بازبینی: ${a.review.map(k => esc(byId(k).t)).join('، ')}</div>` : ''}
      <div class="row" style="margin-top:14px">${a.next ? `<button class="btn pri" data-go="${a.next}">ادامه: ${esc(byId(a.next).t)} ←</button>` : '<span class="pill ok">🎉 همه‌ی مرحله‌ها تمام شده</span>'}
        <button class="btn" data-go="projects">${ic('check')} وضعیت مرحله‌ها</button><button class="btn ghost" data-pact="drawer">${ic('folder')} فایل‌ها</button></div></div>` :
      `<div class="card"><h3>پروژه‌ای فعال نیست</h3><p class="sub">یکی را انتخاب کن تا وضعیت مرحله‌ها و فایل‌هایش همه‌جا دیده شود.</p></div>`}
    ${others.length ? `<div class="card"><h3>بقیه‌ی پروژه‌ها</h3><div class="grid" style="gap:8px">${others.map(x => miniRow(x)).join('')}</div></div>` : ''}
  </div>`;
};
function segs(a, small) {
  return `<div class="segs${small ? ' sm' : ''}">${STAGES.map(s => `<i class="sg st-${a.stages[s.id]}" title="${fa(s.n)}. ${esc(s.t)}: ${ST_FA[a.stages[s.id]]}"></i>`).join('')}</div>`;
}
function miniRow(x) {
  return `<div class="recent" data-pact="activate" data-id="${esc(x.id)}" title="فعال کن"><span class="rid">${esc(x.id.split('_')[0])}</span><b>${esc(x.title)}</b>${segs(x, true)}<span class="faint" style="font-size:11px">${fa(x.pct)}٪</span></div>`;
}
HOOK.recentBtn = x => `<button class="btn sm ghost" data-pact="fromEp" data-sid="${esc(x.id)}" data-title="${esc(x.title)}" title="از این اپیزود یک پروژه بساز (فقط وصل می‌شود)">+ پروژه</button>`;

/* ------------------------------------------------------------------ projects page */
PAGES.projects = async (pg, t) => {
  if (t.sub === 'active') {
    if (!act()) { pg.innerHTML = noActive(); return; }
    if (!P.detail || P.detail.id !== act().id) { pg.innerHTML = '<div class="gen-wait"><span class="spinner"></span>…</div>'; await loadDetail(); return; }
    return drawActive(pg);
  }
  const r = await api('/api/projects'); P.list = r.items;
  let ch = { ok: false, items: [] };
  try { ch = await api('/api/mv/choices'); } catch (e) { }
  const unlinkedEp = ch.items.filter(x => x.episode && !x.project).length;
  pg.innerHTML = `
  <div class="row" style="margin-bottom:14px"><span class="muted" style="font-size:12.5px">پوشه‌ی پروژه‌ها:</span><code class="path">${esc(r.root)}</code>
    <button class="btn sm ghost" data-pact="pickRoot">${ic('folder')} تغییر</button><button class="btn sm ghost" onclick="api('/api/open',{what:'projects'})">باز کردن</button><span class="grow"></span>
    <button class="btn pri" data-pact="newForm">+ پروژه‌ی تازه</button></div>
  ${P.form ? newForm(ch) : ''}
  ${r.items.length ? `<div class="grid g3">${r.items.map(x => projCard(x, r.active)).join('')}</div>` : `<div class="card proj-cta"><div class="pc-ic">${ic('folder')}</div><div style="flex:1"><h3 style="margin:0 0 4px">هنوز پروژه‌ای نیست</h3><p class="sub" style="margin:0">با «+ پروژه‌ی تازه» شروع کن، یا اپیزودهای ساخته‌شده را وصل کن.</p></div></div>`}
  <div class="card" style="margin-top:14px"><div class="row"><div style="flex:1"><h3 style="margin:0 0 4px">اپیزودهای ساخته‌شده</h3>
    <p class="sub" style="margin:0">${ch.ok ? `${fa(ch.items.length)} اسکریپت در هسته‌ی محتوا · ${fa(unlinkedEp)} اپیزود شروع‌شده هنوز پروژه ندارد. با وصل کردن، صدا، تصویرهای Flow، راف‌کات و چک قبل از آپلود هر اپیزود خودکار در مرحله‌ها دیده می‌شود. <b>هیچ فایلی جابه‌جا یا پاک نمی‌شود.</b>` : 'هسته‌ی محتوا روشن نیست؛ برای دیدن اسکریپت‌ها روشنش کن.'}</p></div>
    <button class="btn teal" data-pact="migrate" ${!ch.ok || !unlinkedEp ? 'disabled' : ''}>${ic('refresh')} ${fa(unlinkedEp)} اپیزود را پروژه کن</button></div>
    ${ch.items.length ? `<div class="grid" style="gap:6px;margin-top:12px;max-height:300px;overflow:auto">${ch.items.slice(0, 60).map(x => `<div class="recent"><span class="rid">#${x.id}</span><b>${esc(x.title)}</b>
      ${x.episode ? '<span class="pill">اپیزود شروع شده</span>' : ''}${x.project ? `<span class="pill ok" data-pact="activate" data-id="${esc(x.project)}" style="cursor:pointer">${esc(x.project.split('_')[0])}</span>` : `<button class="btn sm ghost" data-pact="fromEp" data-sid="${x.id}" data-title="${esc(x.title)}">+ پروژه</button>`}</div>`).join('')}</div>` : ''}
  </div>`;
};
function noActive() {
  return `<div class="card proj-cta"><div class="pc-ic">${ic('folder')}</div><div style="flex:1"><h3 style="margin:0 0 4px">پروژه‌ای فعال نیست</h3><p class="sub" style="margin:0">یک پروژه‌ی تازه بساز یا از «همه‌ی پروژه‌ها» یکی را فعال کن.</p></div>
    <button class="btn pri" data-pact="newForm">+ پروژه‌ی تازه</button><button class="btn" data-go="projects" data-tab="1">همه‌ی پروژه‌ها</button></div>`;
}
function projCard(x, activeId) {
  const on = x.id === activeId;
  return `<div class="card pcard${on ? ' on' : ''}">
    <div class="row" style="flex-wrap:nowrap"><span class="pid">${esc(x.id.split('_')[0])}</span><b class="pct-t">${esc(x.title)}</b><span class="grow"></span><span class="ring" style="--p:${x.pct}"><i>${fa(x.pct)}</i></span></div>
    ${segs(x)}
    <div class="faint" style="font-size:11.5px;margin:8px 0 10px">${x.format === 'long' ? 'بلند' : 'Shorts'} · ${x.mv_sid != null ? '🔗 هسته‌ی محتوا #' + x.mv_sid : 'بدون اتصال'} · ${ago(x.mtime)}${x.review.length ? ' · <span style="color:var(--yellow)">⚠️ ' + fa(x.review.length) + '</span>' : ''}</div>
    <div class="row">${on ? '<span class="pill ok">فعال</span><button class="btn sm" data-go="projects">جزئیات</button>' : `<button class="btn sm pri" data-pact="activate" data-id="${esc(x.id)}">فعال کن</button>`}
      ${x.next ? `<span class="faint" style="font-size:11.5px">بعدی: ${esc(byId(x.next).t)}</span>` : ''}<span class="grow"></span>
      <button class="btn sm ghost" data-pact="openDir" data-id="${esc(x.id)}" title="باز کردن پوشه">${ic('folder')}</button></div></div>`;
}
const CPS = [['script', 'بعد از اسکریپت'], ['voice', 'بعد از صدا'], ['board', 'بعد از تصویرها'], ['edit', 'بعد از تدوین'], ['export', 'قبل از خروجی']];
function newForm(ch) {
  return `<div class="card nform" style="margin-bottom:14px"><h3>پروژه‌ی تازه</h3><p class="sub">یک پوشه با ۱۰ زیرپوشه‌ی مرحله‌ها و صندوق ورودی ساخته می‌شود و پروژه فعال می‌شود.</p>
    <div class="grid g2"><div class="field"><label>اسم ویدیو</label><input class="inp" id="nfTitle" dir="auto" placeholder="مثلاً: چرا هشت‌پا سه قلب دارد"></div>
      <div class="field"><label>موضوع / یادداشت (اختیاری)</label><input class="inp" id="nfTopic" dir="auto" placeholder="ایده، منبع، حس کلی…"></div></div>
    <div class="grid g3">
      <div class="field"><label>قالب</label><div class="chips" data-grp="fmt"><button class="chip on" data-v="short">📱 Shorts ۴۵–۶۰ ث</button><button class="chip" data-v="long">🎬 بلند ۸–۱۲ دقیقه</button></div></div>
      <div class="field"><label>حالت کار</label><div class="chips" data-grp="mode"><button class="chip on" data-v="auto">⚡ خودکار با ایستگاه</button><button class="chip" data-v="step">👣 قدم‌به‌قدم</button><button class="chip" data-v="full">🚀 تمام‌خودکار</button></div><span class="hint">⚡ خودکار: همه‌ی ایستگاه‌ها پشت سر هم و فقط سر ایستگاه‌هایی که انتخاب کنی می‌ایستد. 👣 قدم‌به‌قدم: بعد از هر مرحله می‌ایستد. 🚀 تمام‌خودکار: از موضوع تا فایل نهایی بدون توقف (اسکریپت را هم خودش می‌نویسد).</span></div>
      <div class="field"><label>ایستگاه‌های تأیید (در حالت ⚡)</label><div class="chips multi" data-grp="cp">${CPS.map(([k, l]) => `<button class="chip${['script', 'board', 'export'].includes(k) ? ' on' : ''}" data-v="${k}">${l}</button>`).join('')}</div></div>
    </div>
    <div class="field"><label>وصل به اسکریپت هسته‌ی محتوا (اختیاری)</label><select class="inp" id="nfSid"><option value="">— بعداً (وقتی در هسته‌ی محتوا نوشتی، خودش پیشنهاد می‌دهد) —</option>
      ${(ch.items || []).filter(x => !x.project).map(x => `<option value="${x.id}">#${x.id} · ${esc(x.title)}${x.episode ? ' · اپیزود شروع شده' : ''}</option>`).join('')}</select></div>
    <div class="row"><button class="btn pri" data-pact="create">${ic('ok')} بساز</button><button class="btn ghost" data-pact="newForm">انصراف</button></div></div>`;
}
document.addEventListener('click', ev => {          // chip groups inside the new-project form / project settings
  const c = ev.target.closest('.chips[data-grp] .chip'); if (!c) return;
  const g = c.parentElement;
  if (g.classList.contains('multi')) c.classList.toggle('on'); else { $$('.chip', g).forEach(x => x.classList.remove('on')); c.classList.add('on'); }
  if (g.dataset.save) saveProjField(g.dataset.save, g.classList.contains('multi') ? $$('.chip.on', g).map(x => x.dataset.v) : c.dataset.v);
});
async function createFromForm() {
  const v = g => { const e = $(`.nform .chips[data-grp=${g}]`); return e.classList.contains('multi') ? $$('.chip.on', e).map(x => x.dataset.v) : ($('.chip.on', e) || {}).dataset.v; };
  const sid = $('#nfSid').value;
  const r = await api('/api/project/new', { title: $('#nfTitle').value.trim(), topic: $('#nfTopic').value.trim(), format: v('fmt'), mode: v('mode'), checkpoints: v('cp'), sid: sid ? +sid : null });
  if (!r.ok) { toast('ساخته نشد: ' + (r.msg || r.err), 4000); return; }
  const first = !(S.st && S.st.project && S.st.project.count); P.form = false; P.detail = null; toast('✓ پروژه ساخته شد: ' + r.id.split('_')[0]);
  if (first && window.celebrate) celebrate('big', 'اولین پروژه‌ات ساخته شد', r.id.split('_')[0] + ' · از «ایده و موضوع» شروع کن', { t: 'برو به اسکریپت', go: 'script' });
  await refreshAll(); go('projects', 0);
}
async function saveProjField(k, v) {
  const a = act(); if (!a) return;
  await api('/api/project/update', { id: a.id, [k]: v }); toast('ذخیره شد', 1200); poll();
}

function drawActive(pg) {
  const d = P.detail; if (!d) return;
  const focus = document.activeElement && pg.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
  if (focus) return;                                   // never redraw under the cursor while typing
  const rows = STAGES.map(s => {
    const x = d.stages_d[s.id];
    return `<div class="prow st-${x.state}">
      <span class="pn">${fa(s.n)}</span><span class="pico">${ST_IC[x.state]}</span>
      <div class="pmain" data-go="${s.id}"><b>${esc(s.t)}</b><small>${esc(x.why || (x.state === 'todo' ? 'هنوز چیزی نیست' : ''))}${x.manual ? ' · <i>دستی</i>' : ''}</small></div>
      <span class="pfiles" data-pact="openStage" data-k="${s.id}" title="پوشه‌ی ${esc(x.dir || '')}">${x.files.length ? fa(x.files.length) + ' فایل' : '—'}</span>
      <span class="pacts">
        ${x.state === 'review' ? `<button class="btn sm teal" data-pact="stage" data-k="${s.id}" data-m="ack">👌</button>` : ''}
        ${x.state !== 'done' && x.state !== 'skip' ? `<button class="btn sm ghost" data-pact="stage" data-k="${s.id}" data-m="done" title="تمام شد">${ic('ok')}</button>` : ''}
        ${x.state === 'todo' || x.state === 'wip' ? `<button class="btn sm ghost" data-pact="stage" data-k="${s.id}" data-m="skip" title="لازم نیست">⏭</button>` : ''}
        ${x.manual ? `<button class="btn sm ghost" data-pact="stage" data-k="${s.id}" data-m="auto" title="خودکار">↺</button>` : ''}
        <button class="btn sm ghost" data-go="${s.id}" title="برو به این مرحله">←</button></span></div>`;
  }).join('');
  const L = d.link;
  pg.innerHTML = `
  <div class="card proj-head"><div class="row" style="flex-wrap:nowrap;align-items:flex-start">
    <span class="pid big">${esc(d.id.split('_')[0])}</span>
    <div style="flex:1;min-width:0"><input class="inp ttl" id="pTitle" dir="auto" value="${esc(d.title)}" title="اسم ویدیو (کلیک کن تا عوضش کنی)">
      <div class="row" style="margin-top:8px;gap:14px">
        <div class="chips" data-grp="f" data-save="format"><button class="chip${d.format !== 'long' ? ' on' : ''}" data-v="short">📱 Shorts</button><button class="chip${d.format === 'long' ? ' on' : ''}" data-v="long">🎬 بلند</button></div>
        <div class="chips" data-grp="m" data-save="mode"><button class="chip${!['step', 'full'].includes(d.mode) ? ' on' : ''}" data-v="auto">⚡ خودکار با ایستگاه</button><button class="chip${d.mode === 'step' ? ' on' : ''}" data-v="step">👣 قدم‌به‌قدم</button><button class="chip${d.mode === 'full' ? ' on' : ''}" data-v="full">🚀 تمام‌خودکار</button></div>
        ${!['step', 'full'].includes(d.mode) ? `<div class="chips multi" data-grp="c" data-save="checkpoints" title="ایستگاه‌های تأیید">${CPS.map(([k, l]) => `<button class="chip${d.checkpoints.includes(k) ? ' on' : ''}" data-v="${k}">⏸ ${l}</button>`).join('')}</div>` : ''}
      </div></div>
    <span class="ring xl" style="--p:${d.pct}"><i>${fa(d.pct)}٪</i></span></div>
    <div class="row" style="margin-top:12px"><code class="path">${esc(d.dir)}</code><button class="btn sm ghost" data-pact="openDir">${ic('folder')} باز کردن پوشه</button><button class="btn sm ghost" data-pact="drawer">کشوی فایل‌ها</button>
      <span class="grow"></span>${d.next ? `<button class="btn pri" data-go="${d.next}">ادامه: ${esc(byId(d.next).t)} ←</button>` : '<span class="pill ok">🎉 تمام</span>'}</div></div>
  <div class="grid pgrid" style="margin-top:14px">
    <div class="card"><h3>مرحله‌سنج</h3><p class="sub">وضعیت از روی فایل‌های واقعی خوانده می‌شود. اگر چیزی بعد از تمام شدن مرحله‌ای عوض شود، مرحله‌های وابسته ⚠️ می‌شوند.</p><div class="ptrack">${rows}</div></div>
    <div class="grid" style="gap:14px;align-content:start">
      <div class="card"><h3>🔗 اتصال به هسته‌ی محتوا</h3>
        ${L.mv_sid != null ? `<p class="sub">اسکریپت <b>#${L.mv_sid}</b> ${L.mv_found ? '«' + esc(L.mv_title) + '»' : (L.mv_ok ? '<span style="color:var(--red)">در هسته‌ی محتوا پیدا نشد</span>' : '(هسته‌ی محتوا خاموش است)')}${L.mv_dir ? '<br><span class="faint ltr-in" style="font-size:11px">' + esc(L.mv_dir) + '</span>' : '<br><span class="faint" style="font-size:11.5px">هنوز پوشه‌ی اپیزود ندارد (با «🎙 صدا» یا «🎞 تدوین» در هسته‌ی محتوا ساخته می‌شود)</span>'}</p>
          <div class="row"><button class="btn sm" data-go="script">باز کردن در آزمایشگاه اسکریپت</button><button class="btn sm ghost" data-pact="link" data-sid="none">برداشتن اتصال</button></div>`
        : `<p class="sub">هنوز به اسکریپتی وصل نیست. وقتی در هسته‌ی محتوا اسکریپت بنویسی، Trilomo خودش پیشنهاد اتصال می‌دهد. یا از این فهرست انتخاب کن:</p>
          <div class="row" style="flex-wrap:nowrap"><select class="inp" id="pLink"><option value="">…</option></select><button class="btn sm teal" id="pLinkGo">وصل کن</button></div>`}
      </div>
      <div class="card"><h3>📝 یادداشت</h3><textarea class="inp" id="pNotes" dir="auto" placeholder="ایده‌ها، منبع‌ها، کارهای مانده…" style="min-height:90px">${esc(d.notes || '')}</textarea>
        ${d.topic ? `<p class="faint" style="font-size:12px;margin:8px 0 0">موضوع: ${esc(d.topic)}</p>` : ''}</div>
      <div class="card"><h3>🕘 تاریخچه</h3><div class="hist">${d.history.map(h => `<div><span class="faint">${ago(h.t)}</span> ${esc(h.msg)}</div>`).join('') || '<span class="faint">—</span>'}</div></div>
    </div></div>`;
  const t = $('#pTitle'); t.onchange = () => saveProjField('title', t.value.trim());
  const n = $('#pNotes'); n.onchange = () => saveProjField('notes', n.value);
  const sel = $('#pLink');
  if (sel) {
    api('/api/mv/choices').then(ch => { sel.innerHTML = ch.ok ? '<option value="">— انتخاب اسکریپت —</option>' + ch.items.filter(x => !x.project).map(x => `<option value="${x.id}">#${x.id} · ${esc(x.title)}</option>`).join('') : '<option value="">هسته‌ی محتوا روشن نیست</option>'; });
    $('#pLinkGo').onclick = async () => { if (!sel.value) return; await api('/api/project/link', { id: d.id, sid: +sel.value }); toast('وصل شد'); refreshAll(); };
  }
}

/* ------------------------------------------------------------------ drawer: files of the project */
function toggleDrawer(force) {
  const dr = $('#drawer');
  const on = force === undefined ? dr.classList.contains('hide') : force;
  dr.classList.toggle('hide', !on);
  $('#drawerBtn').classList.toggle('on', on);
  try { localStorage.setItem('trilomo-drawer', on ? '1' : ''); } catch (e) { }
  if (on) { drawDrawer(); loadDetail(); }
}
$('#drawerBtn').onclick = () => toggleDrawer();
$('#projChip').onclick = () => go('projects', act() ? 0 : 1);
try { if (localStorage.getItem('trilomo-drawer')) setTimeout(() => toggleDrawer(true), 50); } catch (e) { }
window.addEventListener('keydown', e => { if (e.ctrlKey && (e.key === 'e' || e.key === 'E' || e.key === 'ث')) { e.preventDefault(); toggleDrawer(); } });

async function loadDl() { P.dl = await api('/api/downloads'); drawDrawer(); }
function curStage() { const x = byId(S.view); return x.n ? x.id : null; }

function fileRow(d, f, opts = {}) {
  const img = IMG.test(f.name), aud = AUD.test(f.name);
  const src = furl(d.id, f);
  return `<div class="frow"${opts.inbox ? ` data-inbox="1" data-p="${esc(f.rel)}"` : ''} draggable="false">
    <div class="fthumb">${img ? `<img loading="lazy" src="${src}" alt="">` : `<span>${fileIc(f.name)}</span>`}</div>
    <div class="fmeta"><b title="${esc(f.rel)}">${esc(f.name)}</b><small>${fmtSize(f.size || 0)} · ${ago(f.mtime)}${f.src === 'mv' ? ' · <span class="tag">هسته‌ی محتوا</span>' : f.src === 'flow' ? ' · <span class="tag">Flow</span>' : ''}</small>
      ${aud ? `<audio controls preload="none" src="${src}"></audio>` : ''}
      ${opts.inbox ? `<div class="row" style="flex-wrap:nowrap;margin-top:5px"><select class="inp sm">${'<option value="">— کجا برود؟ —</option>' + Object.entries(d.dests).map(([k, l]) => `<option value="${k}" ${k === f.suggest ? 'selected' : ''}>${esc(l)}${k === f.suggest ? ' ✓' : ''}</option>`).join('')}</select>
        <button class="btn sm teal" data-pact="move" data-p="${esc(f.rel)}">بفرست</button></div>` : ''}</div>
    <div class="facts"><button class="tb" data-pact="openFile" data-p="${esc(f.rel)}" data-src="${f.src || ''}" title="باز کردن">${ic('play')}</button><button class="tb" data-pact="reveal" data-p="${esc(f.rel)}" data-src="${f.src || ''}" title="نشان دادن در پوشه">${ic('folder')}</button></div></div>`;
}
function drawDrawer() {
  const dr = $('#drawer');
  if (dr.classList.contains('hide')) return;
  const a = act(), d = P.detail;
  if (!a) {
    dr.innerHTML = `<div class="dhead"><b>فایل‌های پروژه</b><span class="grow"></span><button class="tb" onclick="toggleDrawer(false)" title="بستن">✕</button></div>
      <div class="dempty">${ic('folder')}<p>پروژه‌ای فعال نیست.</p><button class="btn pri sm" data-pact="newForm">+ پروژه‌ی تازه</button></div>`;
    return;
  }
  if (!d || d.id !== a.id) { dr.innerHTML = '<div class="dempty"><span class="spinner"></span></div>'; return; }
  const cs = curStage();
  if (P.dtab === 'stage' && !cs) P.dtab = 'inbox';
  const sd = cs ? d.stages_d[cs] : null;
  const tabs = [cs ? ['stage', 'این مرحله', sd.files.length] : null, ['inbox', 'صندوق ورودی', d.inbox.length], ['dl', 'Downloads', ''], ['audio', 'صدا و میم', d.audio.length]].filter(Boolean);
  let body = '';
  if (P.dtab === 'stage' && sd) {
    body = `<div class="dsub"><span>${ST_IC[sd.state]} ${esc(byId(cs).t)}</span><span class="grow"></span><button class="btn sm ghost" data-pact="openStage" data-k="${cs}">${ic('folder')} ${esc(sd.dir || '')}</button></div>
      ${sd.files.length ? sd.files.map(f => fileRow(d, f)).join('') : `<div class="dempty sm"><p>هنوز فایلی برای این مرحله نیست.<br>فایل را همین‌جا بکش و رها کن تا مستقیم در <b>${esc(sd.dir || 'صندوق ورودی')}</b> ذخیره شود.</p></div>`}`;
  } else if (P.dtab === 'inbox') {
    body = `<div class="dsub"><span class="faint">هر فایلی که می‌آید اول اینجاست؛ مقصد پیشنهادی ✓ دارد.</span><span class="grow"></span>${d.inbox.length ? '<button class="btn sm teal" data-pact="moveAll">همه را بفرست</button>' : ''}</div>
      ${d.inbox.length ? d.inbox.map(f => fileRow(d, f, { inbox: true })).join('') : `<div class="dempty sm"><p>صندوق ورودی خالی است.<br>فایل‌ها را از هر جا (دسکتاپ، Downloads، Explorer) <b>بکش و اینجا رها کن</b>.</p></div>`}`;
  } else if (P.dtab === 'dl') {
    const L = P.dl;
    body = !L ? '<div class="dempty"><span class="spinner"></span></div>' : `<div class="dsub"><span class="faint">فایل‌های ۳ روز اخیر Downloads (کپی می‌شوند؛ اصل‌شان می‌ماند)</span><span class="grow"></span><button class="btn sm teal" data-pact="pull">کپی به صندوق</button></div>
      ${L.items.length ? L.items.map(f => `<label class="frow dl"><input type="checkbox" data-dl="${esc(f.name)}" ${P.sel.has(f.name) ? 'checked' : ''}><div class="fthumb"><span>${fileIc(f.name)}</span></div>
        <div class="fmeta"><b>${esc(f.name)}</b><small>${fmtSize(f.size)} · ${ago(f.mtime)}${f.suggest ? ' · → ' + esc(d.dests[f.suggest] || f.suggest) : ''}</small></div></label>`).join('') : '<div class="dempty sm"><p>در ۳ روز اخیر چیزی دانلود نشده.</p></div>'}`;
  } else {
    body = `<div class="dsub"><span class="faint">موسیقی، SFX و میم‌های همین ویدیو (09_audio)</span><span class="grow"></span><button class="btn sm ghost" data-pact="openDir" data-sub="09_audio">${ic('folder')}</button></div>
      ${d.audio.length ? d.audio.map(f => fileRow(d, f)).join('') : '<div class="dempty sm"><p>خالی است. میم و صدا را از «کتابخانه» پیدا کن، دانلودش را اینجا بکش.</p></div>'}`;
  }
  const scroll = (dr.querySelector('.dbody') || {}).scrollTop || 0;
  dr.innerHTML = `<div class="dhead"><span class="pid">${esc(a.id.split('_')[0])}</span><b title="${esc(a.title)}">${esc(a.title)}</b><span class="grow"></span>
      <button class="tb" data-pact="openDir" title="پوشه‌ی پروژه">${ic('folder')}</button><button class="tb" onclick="toggleDrawer(false)" title="بستن (Ctrl+E)">✕</button></div>
    ${segs(a, true)}
    <div class="dtabs">${tabs.map(([k, l, n]) => `<button class="dt${P.dtab === k ? ' on' : ''}" data-pact="dtab" data-t="${k}">${l}${n !== '' ? ` <i>${fa(n)}</i>` : ''}</button>`).join('')}</div>
    <div class="dbody">${body}</div>
    <div class="dzhint">${ic('arrow')} فایل را رها کن…</div>`;
  dr.querySelector('.dbody').scrollTop = scroll;
  $$('[data-dl]', dr).forEach(c => c.onchange = () => { c.checked ? P.sel.add(c.dataset.dl) : P.sel.delete(c.dataset.dl); });
}

/* ------------------------------------------------------------------ drag & drop files into the project */
let dragN = 0;
const hasFiles = e => e.dataTransfer && [...(e.dataTransfer.types || [])].includes('Files');
window.addEventListener('dragenter', e => { if (!hasFiles(e)) return; dragN++; document.body.classList.add('dragging'); if ($('#drawer').classList.contains('hide') && act() && !(typeof bdOn === 'function' && bdOn())) toggleDrawer(true); });
window.addEventListener('dragleave', e => { if (!hasFiles(e)) return; dragN = Math.max(0, dragN - 1); if (!dragN) document.body.classList.remove('dragging'); });
window.addEventListener('dragover', e => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; } });     // drawer = project files; elsewhere a zip = update (update.js)
window.addEventListener('drop', async e => {
  if (!hasFiles(e)) return;
  e.preventDefault(); dragN = 0; document.body.classList.remove('dragging');      // never let the window navigate to the file
  if (!e.target.closest('#drawer')) {
    if ([...e.dataTransfer.files].some(f => /\.zip$/i.test(f.name))) return;      // update package: handled by update.js
    toast('فایل را روی کشوی فایل‌ها (سمت چپ) رها کن؛ زیپ آپدیت را هر جای پنجره'); return;
  }
  const a = act(); if (!a) { toast('اول یک پروژه بساز یا فعال کن'); return; }
  const files = [...e.dataTransfer.files]; if (!files.length) return;
  const cs = curStage(), dest = P.dtab === 'stage' && cs && P.detail ? (P.detail.stages_d[cs].dir || '') : P.dtab === 'audio' ? '09_audio' : '';
  let ok = 0;
  for (const [i, f] of files.entries()) {
    toast(`در حال کپی ${fa(i + 1)}/${fa(files.length)}: ${f.name}`, 60000);
    try {
      const r = await fetch(`/api/project/upload?id=${encodeURIComponent(a.id)}&name=${encodeURIComponent(f.name)}&dest=${encodeURIComponent(dest)}`, { method: 'POST', body: f }).then(r => r.json());
      if (r.ok) ok++;
    } catch (err) { }
  }
  toast(`${fa(ok)} فایل ${dest ? 'در ' + (P.detail.dests[dest] || dest) : 'در صندوق ورودی'} ذخیره شد`);
  loadDetail();
});

/* ------------------------------------------------------------------ palette: project commands */
{
  const base = palItems;
  window.palItems = function () {
    const items = base();
    items.push({ g: 'پروژه', ic: 'folder', t: 'پروژه‌ی تازه', k: 'پروژه new project تازه ساختن', run: () => { P.form = true; go('projects', 1); } });
    items.push({ g: 'پروژه', ic: 'folder', t: 'کشوی فایل‌های پروژه', k: 'کشو فایل drawer inbox صندوق ورودی', run: () => toggleDrawer(), hint: 'Ctrl+E' });
    items.push({ g: 'پروژه', ic: 'folder', t: 'باز کردن پوشه‌ی پروژه‌ی فعال', k: 'پوشه پروژه folder project', run: () => act() && api('/api/open', { what: 'project', id: act().id, sub: '.' }) });
    items.push({ g: 'پروژه', ic: 'refresh', t: 'وصل کردن اپیزودهای ساخته‌شده', k: 'مهاجرت migrate memevault اپیزود وصل', run: () => go('projects', 1) });
    (P.list || []).forEach(x => items.push({ g: 'پروژه', ic: 'arrow', t: `${x.id.split('_')[0]} · ${x.title}`, k: ('پروژه ' + x.id + ' ' + x.title).toLowerCase(), hint: fa(x.pct) + '٪', run: () => api('/api/project/activate', { id: x.id }).then(() => { P.detail = null; refreshAll(); go('projects', 0); }) }));
    return items;
  };
}
api('/api/projects').then(r => { P.list = r.items; }).catch(() => { });
