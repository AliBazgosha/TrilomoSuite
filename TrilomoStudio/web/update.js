/* Trilomo Studio – Phase 8: Settings › «نسخه و آپدیت»
   - versions of Trilomo, هسته‌ی محتوا and استودیو لومو (+ how Trilomo was installed)
   - one drop zone for all three: drop / pick a zip -> preview (what changes, what stays) -> install -> history with rollback
   - install health: Python, window (pywebview + WebView2), ffmpeg, the engines and their Python environments, Adobe
   A zip can also be dropped anywhere on the window. */

SYS.settings.tabs.push({ t: 'نسخه و آپدیت', page: 'update' });
const UPD = { plan: null, st: null, chk: null, busy: false, timer: 0, showList: false };
const UP_TAB = () => SYS.settings.tabs.findIndex(t => t.page === 'update');
const upIc = { trilomo: 'logo', memevault: 'lib', mascot: 'lumo' };
const upSt = s => s === 'ok' ? 'g' : s === 'warn' ? 'y' : s === 'bad' ? 'r' : '';

async function upLoad(pg, withCheck) {
  const [st, chk] = await Promise.all([fetch('/api/update/state').then(r => r.json()).catch(() => null),
    withCheck || !UPD.chk ? fetch('/api/setup/check').then(r => r.json()).catch(() => null) : Promise.resolve(UPD.chk)]);
  UPD.st = st; if (chk) UPD.chk = chk;
  if (pg && pg.classList.contains('on')) upRender(pg);
  const run = (st && st.job && st.job.running) || (UPD.chk && UPD.chk.env && UPD.chk.env.running);
  clearTimeout(UPD.timer);
  if (run) UPD.timer = setTimeout(() => upLoad(pg, !!(UPD.chk && UPD.chk.env && UPD.chk.env.running)), 1200);
}

PAGES.update = pg => {
  pg.innerHTML = '<div class="up-wrap"><div class="dempty"><span class="spinner"></span></div></div>';
  pg.onclick = ev => upClick(ev, pg);
  upLoad(pg, true);
};

function upRender(pg) {
  const st = UPD.st || {}, j = st.job || {}, inst = st.install || {}, p = UPD.plan;
  const vers = (st.versions || []).map(v => `<div class="up-ver">
      <span class="up-vic">${ic(upIc[v.kind] || 'box')}</span>
      <div class="grow"><b>${esc(v.title)}</b><small class="ltr" title="${esc(v.dir || '')}">${v.found ? esc(v.dir) : 'پیدا نشد'}</small></div>
      <span class="up-vn ltr">${v.ver ? esc(v.ver) : '—'}</span></div>`).join('');
  const drop = `<section class="card up-drop" id="upDrop">
      <div class="up-dz">${ic('upload')}<div><b>زیپ آپدیت را این‌جا رها کن</b>
        <p>فایل zip به‌روزرسانی Trilomo (یا به‌روزرسانی استودیو لومو). قبل از نصب می‌بینی چه چیزی عوض می‌شود. تنظیمات، کلیدها، کتابخانه و پروژه‌ها دست نمی‌خورند.</p></div>
        <label class="btn">${ic('folder')} انتخاب فایل<input type="file" accept=".zip" id="upFile" hidden></label></div>
    </section>`;
  let prev = '';
  if (UPD.busy) prev = `<section class="card up-plan"><div class="row"><span class="spinner"></span><span>در حال خواندن زیپ…</span></div></section>`;
  else if (p && !p.ok) prev = `<section class="card up-plan bad"><div class="row">${ic('warn')}<span class="grow">${esc(p.msg || 'این فایل خوانده نشد')}</span><button class="btn sm ghost" data-u="clear">بستن</button></div></section>`;
  else if (p && p.ok && !j.running) {
    const eng = p.engine && p.engine.on ? (p.engine.ours ? `${p.title} باز است؛ Trilomo موقع آپدیت می‌بندد و بعد دوباره بازش می‌کند.` : `${p.title} باز است ولی Trilomo بازش نکرده؛ بعد از آپدیت خودت ببند و باز کن.`) : '';
    prev = `<section class="card up-plan">
      <div class="up-ph"><span class="up-vic">${ic(upIc[p.kind] || 'box')}</span>
        <div class="grow"><h3>${esc(p.title)} <span class="ltr up-arrow">${esc(p.cur || '؟')} → <b>${esc(p.new)}</b></span></h3>
        <small class="ltr">${esc(p.file)} → ${esc(p.dest || '?')}</small></div></div>
      <div class="up-nums"><div><b>${fa(p.n_new)}</b><small>فایل تازه</small></div><div><b>${fa(p.n_chg)}</b><small>تغییرکرده</small></div>
        <div><b>${fa(p.n_same)}</b><small>بدون تغییر</small></div><div><b>${fa(p.n_prot)}</b><small>محافظت‌شده، دست نمی‌خورد</small></div></div>
      ${[...(p.notes || []), ...(p.req_changed ? ['پیش‌نیازهای پایتون عوض شده‌اند؛ بعد از نوشتن فایل‌ها خودکار با pip نصب می‌شوند (اینترنت لازم است).'] : []), ...(eng ? [eng] : [])]
        .map(n => `<p class="up-note">${ic('info')}<span>${esc(n)}</span></p>`).join('')}
      ${p.same_all ? `<p class="up-note">${ic('ok')}<span>همه‌ی فایل‌ها با نسخه‌ی نصب‌شده یکی است؛ کاری لازم نیست.</span></p>` : ''}
      ${p.list && p.list.length ? `<button class="up-more" data-u="list">${ic(UPD.showList ? 'up' : 'down')} ${UPD.showList ? 'بستن فهرست' : 'دیدن فهرست فایل‌ها'}</button>
        ${UPD.showList ? `<ul class="up-list ltr">${p.list.map(f => `<li><i class="sdot ${f.st === 'new' ? 'g' : 'y'}"></i>${esc(f.rel)}</li>`).join('')}</ul>` : ''}` : ''}
      <div class="row" style="margin-top:16px;gap:8px">
        <button class="btn pri" data-u="apply" ${p.same_all || !p.dest ? 'disabled' : ''}>${ic('download')} ${p.downgrade ? 'نصب نسخه‌ی قدیمی‌تر' : 'نصب آپدیت'}</button>
        <button class="btn ghost" data-u="clear">انصراف</button>
        <span class="faint up-safe">${ic('undo')} قبل از نوشتن، پشتیبان گرفته می‌شود و با یک کلیک برمی‌گردد</span></div>
    </section>`;
  }
  let job = '';
  if (j.act && (j.running || j.t1)) {
    const done = !j.running;
    job = `<section class="card up-job ${done ? (j.ok ? 'ok' : 'bad') : ''}">
      <div class="row">${j.running ? '<span class="spinner"></span>' : ic(j.ok ? 'ok' : 'warn')}
        <b class="grow">${j.running ? (j.act === 'rollback' ? 'در حال برگرداندن…' : 'در حال آپدیت…') : esc(j.msg || '')}</b>
        ${done && j.restart_trilomo ? `<button class="btn pri" data-u="restart">${ic('refresh')} بستن و باز کردن Trilomo</button>` : ''}
        ${done ? '<button class="btn sm ghost" data-u="hidejob">بستن</button>' : ''}</div>
      <pre class="up-log">${esc((j.log || []).join('\n'))}</pre></section>`;
  }
  const chk = UPD.chk || {}, env = chk.env || {};
  const groups = [['trilomo', 'Trilomo'], ['memevault', 'هسته‌ی محتوا'], ['lumo', 'لومو'], ['mascot', 'لومو (پوشه‌ی قدیمی)'], ['adobe', 'ادوبی (اختیاری)']];
  const health = `<section class="card up-health"><div class="row"><h3 class="grow">سلامت نصب</h3>
      ${chk.bad ? `<span class="pill bad">${fa(chk.bad)} مشکل</span>` : (chk.items ? '<span class="pill ok">همه آماده</span>' : '')}
      <button class="btn sm ghost" data-u="recheck">${ic('refresh')} بررسی دوباره</button></div>
      ${env.running ? `<p class="up-note"><span class="spinner"></span><span>در حال نصب پیش‌نیازهای ${esc(env.kind)}… (چند دقیقه)</span></p>` : env.msg ? `<p class="up-note">${ic(env.ok ? 'ok' : 'warn')}<span>${esc(env.msg)}</span></p>` : ''}
      ${groups.map(([g, gt]) => { const it = (chk.items || []).filter(i => i.g === g); return it.length ? `<div class="up-hg"><small>${gt}</small>${it.map(i => `<div class="up-hi">
        <i class="sdot ${upSt(i.s)}"></i><span class="up-ht">${esc(i.t)}</span><span class="up-hv" dir="auto" title="${esc(i.v)}">${esc(i.v)}</span>
        ${i.fix ? `<button class="btn sm" data-u="fix" data-k="${esc(i.fix)}" ${env.running ? 'disabled' : ''}>${esc(i.fix_t)}</button>` : ''}</div>`).join('')}</div>` : ''; }).join('')}
      <p class="up-inst">${ic('info')}<span>نصب: ${inst.mode === 'setup' ? 'با Setup' : 'از زیپ'} · پایتون ${esc(inst.python || '?')} · <bdi class="ltr">${esc(inst.dir || '')}</bdi></span></p></section>`;
  const hist = (st.history || []);
  const hlist = `<section class="card up-hist"><h3>تاریخچه و برگرداندن</h3>
      ${hist.length ? `<div class="up-hrows">${hist.map(h => `<div class="up-hr">
        <span class="up-vic sm">${ic(upIc[h.kind] || 'box')}</span>
        <div class="grow"><b>${esc(h.title)}</b> <span class="ltr up-arrow">${esc(h.from || '؟')} → ${esc(h.to || '؟')}</span>
          <small>${esc(h.time || '')} · ${fa(h.n)} فایل${h.file ? ' · ' + esc(h.file) : ''}</small></div>
        ${h.rolled_back ? `<span class="pill">${h.ok ? 'برگردانده شد' : 'انجام نشد'}</span>` : h.ok ? '<span class="pill ok">نصب شد</span>' : '<span class="pill warn">نیمه‌کاره</span>'}
        ${h.can_rollback ? `<button class="btn sm" data-u="rollback" data-id="${esc(h.id)}" ${j.running ? 'disabled' : ''}>${ic('undo')} برگرداندن</button>` : ''}</div>`).join('')}</div>`
      : '<p class="sub">هنوز آپدیتی از این‌جا نصب نشده. پشتیبان‌ها در پوشه‌ی <bdi class="ltr">backups</bdi> نگه داشته می‌شوند (۶ تای آخر هر برنامه).</p>'}</section>`;
  pg.innerHTML = `<div class="up-wrap">
    <section class="card up-vers"><h3>نسخه‌ها</h3><div class="up-vgrid">${vers}</div></section>
    ${drop}${prev}${job}
    <div class="up-cols">${health}${hlist}</div></div>`;
  const inp = $('#upFile', pg); if (inp) inp.onchange = () => inp.files[0] && upUpload(inp.files[0]);
  const dz = $('#upDrop', pg);
  if (dz) {
    dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('over'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('over'));
    dz.addEventListener('drop', e => { e.preventDefault(); dz.classList.remove('over'); const f = [...(e.dataTransfer.files || [])].find(x => /\.zip$/i.test(x.name)); if (f) upUpload(f); else toast('فقط فایل زیپ آپدیت'); });
  }
}

async function upUpload(file) {
  UPD.busy = true; UPD.plan = null; UPD.showList = false;
  const pg = $('#pg-update'); if (pg.classList.contains('on')) upRender(pg);
  try {
    const r = await fetch('/api/update/upload?name=' + encodeURIComponent(file.name), { method: 'POST', body: file });
    UPD.plan = await r.json();
  } catch (e) { UPD.plan = { ok: false, msg: 'فایل فرستاده نشد' }; }
  UPD.busy = false;
  if (pg.classList.contains('on')) upRender(pg);
}

async function upClick(ev, pg) {
  const b = ev.target.closest('[data-u]'); if (!b) return;
  const k = b.dataset.u;
  if (k === 'clear') { UPD.plan = null; upRender(pg); }
  else if (k === 'list') { UPD.showList = !UPD.showList; upRender(pg); }
  else if (k === 'apply') {
    const p = UPD.plan; if (!p) return;
    if (p.downgrade && !confirm('این نسخه قدیمی‌تر از نسخه‌ی نصب‌شده است. ادامه می‌دهی؟')) return;
    const r = await api('/api/update/apply', { pkg: p.pkg });
    if (!r.ok) { toast(r.msg || 'شروع نشد'); return; }
    UPD.plan = null; upLoad(pg);
  }
  else if (k === 'rollback') {
    if (!confirm('این آپدیت برگردانده شود؟ فایل‌های قبلی سر جایشان می‌روند.')) return;
    const r = await api('/api/update/rollback', { id: b.dataset.id });
    if (!r.ok) { toast(r.msg || 'نشد'); return; }
    upLoad(pg);
  }
  else if (k === 'restart') {
    toast('Trilomo بسته و دوباره باز می‌شود…');
    await api('/api/update/restart', {});
    setTimeout(() => location.reload(), 6000);
  }
  else if (k === 'hidejob') { if (UPD.st) UPD.st.job = {}; upRender(pg); }
  else if (k === 'recheck') { UPD.chk = null; upLoad(pg, true); }
  else if (k === 'fix') {
    const r = await api('/api/setup/fix', { k: b.dataset.k });
    if (r.go) { go(r.go, 0); return; }
    toast(r.msg || (r.ok ? 'شروع شد' : 'نشد'));
    setTimeout(() => upLoad(pg, true), 600);
  }
}

/* a zip dropped anywhere on the window (not on a zone that already handles drops) */
window.addEventListener('dragover', e => { if (e.dataTransfer && [...(e.dataTransfer.types || [])].includes('Files')) e.preventDefault(); });
window.addEventListener('drop', e => {
  if (!e.dataTransfer || (e.target.closest && e.target.closest('#drawer, #upDrop'))) return;   // drawer = project files; zone handles itself
  e.preventDefault();                                  // never let the window navigate to a dropped file
  const f = [...(e.dataTransfer.files || [])].find(x => /\.zip$/i.test(x.name));
  if (!f) return;
  go('settings', UP_TAB());
  upUpload(f);
});
