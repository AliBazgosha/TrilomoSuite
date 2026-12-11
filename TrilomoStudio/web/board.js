/* Trilomo Studio – v0.9: the project's storyboard as a Trilomo page.
   Shots + their images, the image robot live, ⭐ pick, make again, 0.10: QA badges + «همه را یکدست کن»,
   your own image per shot (drop or choose), Photoshop. No jump to another program. */
'use strict';
const BD = { st: null, pid: '', timer: 0, sel: new Set(), busy: false, sig: '' };
const BD_S = { queued: 'در صف', typing: 'در حال ساخت', waiting: 'در حال ساخت', running: 'در حال ساخت', error: 'خطا', done: '' };
const bfile = (rel, src, t) => `/api/project/file?id=${encodeURIComponent(BD.pid)}&p=${encodeURIComponent(rel)}&src=${src || ''}&t=${Math.round((t || 0) * 1000)}`;
const bdOn = () => { const p = $('#pg-board'); return p && p.classList.contains('on'); };

PAGES.board = async pg => {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('استوری‌بورد مال یک پروژه است. یک پروژه بساز یا فعالش کن؛ یا از «مسیر خودکار» یک ویدیوی تمام‌خودکار شروع کن.'); return; }
  if (BD.pid !== a.id) { BD.sel.clear(); BD.sig = ''; pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>'; }
  BD.pid = a.id;
  await bdLoad();
  clearTimeout(BD.timer);
  bdTick();
};
function bdTick() {
  clearTimeout(BD.timer);
  const fast = BD.st && (BD.st.robot.running || (BD.st.making || {}).running || ((BD.st.qa || {}).run || {}).running);
  BD.timer = setTimeout(async () => { if (bdOn()) await bdLoad(); bdTick(); }, fast ? 2000 : 6000);
}
async function bdLoad() {
  const r = await api('/api/board?id=' + encodeURIComponent(BD.pid)).catch(() => null);
  if (!r || !r.ok) return;
  const was = BD.st;
  BD.st = r;
  if (was && (was.making || {}).running && !(r.making || {}).running) toast(r.making.err ? '⚠️ استوری‌بورد: ' + bdErr(r.making.err) : '✓ استوری‌بورد آماده شد', 5000);
  const qr = (r.qa || {}).run || {}, wq = ((was || {}).qa || {}).run || {};
  if (wq.running && !qr.running) toast(qr.err ? '⚠️ QA تصویر: ' + qr.err : '✓ QA تصویر: ' + ((r.qa || {}).summary || 'تمام شد'), 6000);
  if (was && was.robot.running && !r.robot.running) { toast(`✓ روبات تصویر تمام کرد · ${fa(r.n_img)} از ${fa(r.shots.length)} شات تصویر دارند`, 5000); window.celebrate && celebrate('small'); }
  const sig = JSON.stringify([r.shots.map(x => [x.img && x.img.rel, x.img && x.img.mtime, x.s, x.cands.length, x.cands.map(c => c.pick).join(), x.assets, x.depth_planes, x.map_plan]), r.refs.map(x => [x.img && x.img.rel, x.s, x.loop]), r.shots.map(x => (x.green || []).join()), r.robot, r.making, r.mv_on, [...BD.sel], r.qa, r.production]);
  if (sig !== BD.sig && bdOn()) { BD.sig = sig; bdDraw(); }
}
const bdErr = e => ({ NO_SCRIPT: 'این پروژه هنوز اسکریپت ندارد', MV_OFF: 'هسته‌ی محتوا هنوز روشن نشده', mv_off: 'هسته‌ی محتوا هنوز روشن نشده', core_off: 'هسته‌ی محتوا هنوز روشن نشده', noimages: 'هنوز تصویری ساخته نشده', busy_qa: 'QA در حال اجراست', busy: 'روبات برای کار دیگری مشغول است', noboard: 'استوری‌بورد ندارد', noprompts: 'پرامپت تصویر ندارد', BUSY: 'روبات مشغول است', NO_PROMPTS: 'پرامپت تصویر ندارد' })[e] || e;

function bdDraw() {
  const pg = $('#pg-board'), r = BD.st; if (!pg || !r) return;
  const keep = pg.scrollTop;
  const mk = r.making || {};
  if (!r.shots.length) {
    let body;
    if (mk.running) body = `<div class="fa-live"><div class="fa-anim"><i class="r1"></i><i class="r2"></i><div class="core">${ic('image')}</div></div>
      <div><h3>استوری‌بورد در حال ساخت</h3><p class="fa-msg">${esc(mk.msg || '')}<span class="dots"></span></p><div class="abar flow"><i></i></div></div></div>`;
    else if (!r.mv_on) body = `<div class="card proj-cta"><div class="pc-ic">${ic('lib')}</div><div class="grow"><h3>هسته‌ی محتوا هنوز روشن نشده</h3><p class="sub" style="margin:0">چند ثانیه صبر کن؛ اگر روشن نشد این دکمه را بزن. همین صفحه خودش به‌روز می‌شود.</p></div>
      <button class="btn pri" data-act="start" data-k="memevault">${ic('play')} روشن کن</button></div>`;
    else if (r.has_script) body = `<div class="card proj-cta"><div class="pc-ic">${ic('image')}</div><div class="grow"><h3>این پروژه هنوز استوری‌بورد ندارد</h3>
      <p class="sub" style="margin:0">از روی اسکریپت پروژه، شات‌به‌شات: متن هر شات، پرامپت تصویر، برگه‌ی کاراکتر و محیط‌ها. ${mk.err ? `<br><span style="color:var(--red)">آخرین بار: ${esc(bdErr(mk.err))}</span>` : ''}</p></div>
      <div class="row"><button class="btn pri" data-bd="make" data-img="1">${ic('spark')} استوری‌بورد + تصویرها</button><button class="btn" data-bd="make">فقط استوری‌بورد</button></div></div>`;
    else body = `<div class="card proj-cta"><div class="pc-ic">${ic('pen')}</div><div class="grow"><h3>اول اسکریپت</h3><p class="sub" style="margin:0">این پروژه هنوز اسکریپت ندارد. در «اسکریپت» بنویس و وصل کن، یا در «مسیر خودکار» حالت تمام‌خودکار را بزن تا از موضوع تا فایل نهایی خودش برود.</p></div>
      <div class="row"><button class="btn pri" data-go="script">${ic('pen')} اسکریپت</button><button class="btn" data-go="auto">${ic('bolt')} تمام‌خودکار</button></div></div>`;
    pg.innerHTML = `<div class="sb-top"><h2>${esc(r.title || '')}</h2></div>` + body;
    return;
  }
  const rb = r.robot, n = r.shots.length;
  const work = [['shot', 'شات'], ['ref', 'مرجع'], ['extra', 'کار تکمیلی']].filter(([kind]) => rb.counts?.[kind]?.total)
    .map(([kind, label]) => `${fa(rb.counts[kind].done)} از ${fa(rb.counts[kind].total)} ${label}`).join(' · ');
  const errs = r.shots.filter(x => x.s === 'error' || (x.assets || []).some(a => a.required !== false && a.error)).length;
  const missing = r.shots.filter(x => !x.img || (x.assets || []).some(a => a.required !== false && !a.rel)).length;
  const sel = [...BD.sel];
  pg.innerHTML = `${bdQaBar(r)}
  <div class="sb-top">
    <h2>${esc(r.title || '')}</h2>
    <span class="pill ${r.n_img === n ? 'ok' : r.n_img ? 'warn' : ''}">${fa(r.n_img)} از ${fa(n)} شات تصویر دارند</span>
    ${r.production ? `<span class="pill">ریتم شورت: ${fa(r.production.shots)} شات در ${fa(r.production.duration)} ثانیه · هدف ${fa(r.production.target)} شات</span>` : ''}
    ${r.sid != null ? `<span class="faint" style="font-size:12px">#${fa(r.sid)}</span>` : ''}
    <span class="grow"></span>
    ${!r.mv_on ? `<button class="btn sm pri" data-act="start" data-k="memevault">${ic('play')} روشن کردن هسته</button>` :
      rb.running ? `<button class="btn sm" data-bd="stop">${ic('stop')} توقف روبات</button>${rb.status === 'teach' || rb.status === 'need_login' ? `<button class="btn sm teal" data-bd="continue">${ic('play')} ادامه</button>` : ''}` :
      `${missing ? `<button class="btn sm pri" data-bd="images">${ic('spark')} تکمیل تصویر و رفرنس ${fa(missing)} شات</button>` : ''}
       ${sel.length ? `<button class="btn sm teal" data-bd="redo_sel">${ic('refresh')} دوباره برای ${fa(sel.length)} انتخاب‌شده</button><button class="btn sm ghost" data-bd="clear">لغو انتخاب</button>` : ''}
       ${errs ? `<button class="btn sm" data-bd="retry">${ic('refresh')} دوباره برای ${fa(errs)} خطا</button>` : ''}
       <button class="btn sm ghost" data-bd="all" title="همه‌ی شات‌ها از نو (تصویرهای قبلی نگه داشته می‌شوند و قابل انتخاب‌اند)">${ic('refresh')} همه از نو</button>`}
    <button class="tb" data-bd="remake" title="استوری‌بورد تازه از روی اسکریپت (قبلی می‌ماند)">${ic('doc')}</button>
  </div>
  ${rb.running ? `<div class="sb-robot"><span class="orb"></span><div class="grow"><b>روبات تصویر کار می‌کند${work ? ' · ' + work : ''}</b><small>${esc(rb.msg || rb.status || '')}</small></div>
    <div style="width:180px"><div class="abar"><i style="width:${rb.n ? Math.round(100 * rb.done / rb.n) : 3}%"></i></div></div></div>` :
    rb.busy_other ? `<div class="sb-robot"><span class="orb"></span><div class="grow"><b>روبات تصویر برای پروژه‌ی دیگری کار می‌کند</b><small>${esc(rb.msg || '')}</small></div></div>` : ''}
  ${mk.running ? `<div class="sb-robot"><span class="orb"></span><div class="grow"><b>استوری‌بورد تازه در حال ساخت</b><small>${esc(mk.msg || '')}</small></div></div>` : ''}
  ${r.refs.length ? `<div class="sb-refs">${r.refs.map(x => `<div class="sb-ref"><div class="im">${x.img ? `<img src="${bfile(x.img.rel, 'flow', x.img.mtime)}" alt="" data-zoom="${esc(x.img.rel)}" data-zsrc="flow" data-cap="${esc(x.prompt)}">` : (['typing', 'waiting', 'queued'].includes(x.s) ? '<span class="spinner"></span>' : ic('image'))}</div>
    ${bdBadge(x.label)}<div class="t"><b>${x.label === '00' ? ic('lumo') : ic('image')} ${esc(x.name)}</b><span class="grow"></span>${x.loop ? `<span class="pill ok" title="پس‌زمینه‌ی زنده (لوپ Flow) آماده است">زنده</span>` : ''}<span class="faint ltr">${esc(x.label)}</span></div></div>`).join('')}</div>` : ''}
  <div class="sb-grid${r.fmt === 'long' ? ' long' : ''}">${r.shots.map(bdCard).join('')}</div>
  <input type="file" id="bdFile" accept="image/png,image/jpeg,image/webp" class="hide">`;
  pg.scrollTop = keep;
}
function bdCard(x) {
  const gen = ['queued', 'typing', 'waiting', 'running'].includes(x.s);
  const img = x.img ? bfile(x.img.rel, x.img.src, x.img.mtime) : '';
  const from = x.img ? ({ project: 'تصویر خودت', mv: 'از فتوشاپ', flow: '' })[x.img.from] || '' : '';
  const dir = x.direction || {};
  const dirRows = [['دوربین', x.camera], ['نور مشترک', dir.scene_light], ['مسیر بازیگر', dir.actor_blocking],
    ['بازی هر شخصیت', (x.actors || []).map(actor => [actor.id, actor.view, actor.emotion, actor.event].filter(Boolean).join(' · ')).join(' / ')],
    ['لایه‌های محیط', Array.isArray(dir.environment_layers) ? dir.environment_layers.map(item => item?.description).filter(Boolean).join(' · ') : ''],
    ['بازیگران ثابت', Array.isArray(dir.static_support) ? dir.static_support.join(' · ') : '']].filter(([, value]) => value);
  return `<div class="sb-card${BD.sel.has(x.label) ? ' sel' : ''}" data-key="${esc(x.key)}" data-lab="${esc(x.label)}">
    <div class="im${gen ? ' gen' : ''}" ${img ? `data-zoom="${esc(x.img.rel)}" data-zsrc="${esc(x.img.src || '')}" data-cap="${esc(x.line)}"` : ''}>
      ${img ? `<img src="${img}" loading="lazy" alt="">` : `<div class="ph">${gen ? '<span class="spinner"></span>' : ic('image')}<span>${gen ? BD_S[x.s] : x.s === 'error' ? 'ساخته نشد' : 'هنوز تصویر ندارد'}</span><span class="faint" style="font-size:11px">تصویر خودت را این‌جا بکش</span></div>`}
      <span class="sb-n">${fa(x.n)}</span>${bdBadge(x.label)}${from ? `<span class="sb-src">${from}</span>` : gen && img ? `<span class="sb-src">${BD_S[x.s]}…</span>` : ''}
      <button class="sb-chk" data-bd="sel" title="انتخاب برای ساخت دوباره">${BD.sel.has(x.label) ? ic('ok') : ''}</button>
    </div>
    <div class="sb-body">
      <div class="sb-line" title="${esc(x.line)}">${esc(x.line)}</div>
      <div class="sb-meta">${x.purpose ? `<span class="sb-why">${esc(x.purpose)}</span>` : ''}<span class="grow"></span>${(x.green || []).length ? `<span class="pill ok" title="نسخه‌ی پس‌زمینه‌سبز برای جدا کردن در فتوشاپ: ${x.green.map(k => k === 'K' ? 'ویرایش همین عکس' : 'ساخت جدا').join(' + ')}">سبز</span>` : ''}${x.lumo ? `<span class="pill" title="لومو این‌جا حرف می‌زند؛ عکسش ساخته نمی‌شود — در مرحله‌ی لومو روی همین تصویر می‌نشیند">لومو روی تصویر</span>` : ''}${x.caption ? `<span class="pill ltr" title="کپشن تک‌کلمه‌ای">${esc(x.caption)}</span>` : ''}${x.sec ? `<span class="faint tnum" style="font-size:11px">${fa(x.sec)}s</span>` : ''}</div>
      ${bdQaLine(x.label)}
      ${dirRows.length ? `<details class="sb-direction"><summary>کارگردانی صحنه و لایه‌ها</summary>${dirRows.map(([label, value]) => `<p><b>${esc(label)}:</b> <bdi>${esc(value)}</bdi></p>`).join('')}</details>` : ''}
      ${(x.assets || []).length ? `<details class="sb-direction"><summary>تصاویر لازم · ${fa(x.assets.filter(a => a.required !== false && a.rel).length)} از ${fa(x.assets.filter(a => a.required !== false).length)}</summary>
        ${x.assets.map(a => {
          const name = a.label.startsWith('R') ? 'رفرنس با شخصیت' : a.label.startsWith('G') ? 'کروما · پوز اصلی' : 'کروما · پوز تکمیلی ' + fa(a.label[1]);
          if (a.required === false && !a.rel) return '';
          return a.rel ? `<p><a href="${bfile(a.rel, 'flow', a.mtime)}" target="_blank" rel="noopener">${name}</a></p>` : `<p>${name}: ${esc(a.error || 'در انتظار تصویر')}</p>`;
        }).join('')}
        ${x.depth_planes ? '<p>پیش‌زمینه، میان‌زمینه و پس‌زمینه در مرحلهٔ لایه‌ها آماده می‌شوند.</p>' : ''}
        ${x.map_plan ? '<p>مپ‌ها با ساخت لایه‌ها از کات‌اوت تولید می‌شوند.</p>' : ''}</details>` : ''}
      ${x.s === 'error' && x.err ? `<div class="sb-err">${esc(x.err).slice(0, 160)}</div>` : ''}
      ${x.cands.length > 1 ? `<div class="sb-cands" title="⭐ انتخاب بهترین (روبات همین را برمی‌دارد)">${x.cands.map(c => `<button class="${c.pick || (!x.cands.some(k => k.pick) && c === x.cands[0]) ? 'on' : ''}" data-bd="pick" data-job="${esc(c.job)}" data-f="${esc(c.f)}"><img src="${bfile(c.rel, 'flow', c.mtime)}" alt="" loading="lazy"></button>`).join('')}</div>` : ''}
      <div class="sb-acts">
        <button class="tb" data-bd="redo" ${x.job && BD.st.mv_on ? '' : 'disabled'} title="ساخت دوباره‌ی همین شات">${ic('refresh')}</button>
        <button class="tb" data-bd="own" title="تصویر خودم برای این شات">${ic('upload')}</button>
        ${x.img && x.img.from === 'project' ? `<button class="tb" data-bd="own_off" title="برگشت به تصویر روبات (تصویر خودت در _old می‌ماند)">${ic('undo')}</button>` : ''}
        <button class="tb" data-bd="ps" ${x.img ? '' : 'disabled'} title="${x.psd ? 'ادامه در فتوشاپ' : 'باز کن در فتوشاپ'}">${ic('brush')}</button>
        <button class="tb" data-bd="prompt" title="کپی پرامپت تصویر">${ic('copy')}</button>
      </div>
    </div></div>`;
}
/* ---- 0.10 image QA */
const QA_S = { ok: ['ok', 'قبول'], bad: ['bad', 'رد'], flag: ['flag', 'علامت‌دار'], none: ['', ''] };
function bdBadge(lab) {
  const b = ((BD.st.qa || {}).badges || {})[lab];
  if (!b || b.score == null) return '';
  const s = QA_S[b.s] || ['', ''];
  const tip = [s[1], b.issue, ...(b.hard || []), ...(b.local || []), b.rounds ? `${fa(b.rounds)} بار دوباره ساخته شد` : '', b.dupe ? 'شبیه شات ' + b.dupe : ''].filter(Boolean).join(' · ');
  return `<span class="qa-b ${s[0]}" title="${esc(tip)}">${b.s === 'flag' ? '⚑ ' : ''}${fa(Number(b.score).toFixed(1))}</span>`;
}
function bdQaLine(lab) {
  const b = ((BD.st.qa || {}).badges || {})[lab];
  if (!b || b.s === 'ok' || (!b.issue && !(b.hard || []).length)) return '';
  return `<div class="sb-qa-i ${b.s === 'flag' ? 'flag' : ''}">${ic('warn')} ${esc([b.issue, ...(b.hard || [])].filter(Boolean).join(' · ')).slice(0, 220)}</div>`;
}
function bdQaBar(r) {
  const q = r.qa || {}, run = q.run || {};
  if (q.err) return `<div class="sb-qabar"><b>QA تصویر</b><span class="faint">${esc(q.err)}</span></div>`;
  const st = q.status === 'ok' ? 'ok' : q.status === 'flag' ? 'warn' : q.status === 'deferred' ? 'warn' : '';
  return `<div class="sb-qabar">
    ${run.running ? `<span class="spinner"></span><div class="grow"><b>QA تصویر کار می‌کند</b><small>${esc(run.msg || '')}</small></div><button class="btn sm" data-bd="qa_stop">${ic('stop')} توقف</button>` :
      `<span class="pill ${st}">${ic('shield')} QA تصویر</span>
       <div class="grow"><b>${esc(q.summary || 'هنوز بررسی نشده')}</b><small>${q.deferred ? (q.deferred === 'credits' ? 'اعتبار امروز Flow تمام شد؛ فردا ادامه می‌دهد · ' : 'داور امروز در دسترس نبود؛ فردا ادامه می‌دهد · ') : ''}اعتبار Flow امروز: ${fa(q.credits_left == null ? '—' : q.credits_left)}${q.pil === false ? ' · ⚠ Pillow نصب نیست؛ سنجش محلی خاموش است' : ''}${run.err ? ' · ⚠ ' + esc(run.err) : ''}</small></div>
       <button class="btn sm pri" data-bd="qa_unify" ${r.mv_on && r.n_img ? '' : 'disabled'} title="برگه‌ها، هر شات، و کل مجموعه بررسی می‌شوند؛ هر شات ردی تا ۴ بار با اصلاح داور دوباره ساخته می‌شود">${ic('spark')} همه را یکدست کن</button>
       <button class="btn sm" data-bd="qa_check" ${r.mv_on && r.n_img ? '' : 'disabled'} title="فقط نمره بده؛ چیزی دوباره ساخته نمی‌شود">${ic('eye')} فقط بررسی</button>
       <button class="btn sm ghost" data-go="qc" data-tab="2" title="گزارش کامل QA و کیت چهره">${ic('doc')} گزارش و کیت چهره</button>`}
  </div>`;
}
async function bdDo(body, say) {
  const r = await api('/api/board/do', Object.assign({ id: BD.pid }, body)).catch(() => null);
  if (!r || !r.ok) { toast('⚠️ ' + bdErr((r && r.err) || 'نشد'), 5000); return r; }
  if (say) toast(say, 3500);
  setTimeout(() => { bdLoad(); if (typeof actPoll === 'function') actPoll(); }, 500);
  return r;
}
async function bdUpload(key, file) {
  if (!file || !/^image\//.test(file.type)) { toast('فقط تصویر (png / jpg / webp)'); return; }
  toast('در حال گذاشتن تصویر…');
  const r = await fetch(`/api/board/upload?id=${encodeURIComponent(BD.pid)}&key=${encodeURIComponent(key)}&name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file }).then(x => x.json()).catch(() => null);
  toast(r && r.ok ? '✓ تصویر خودت جای این شات نشست' : '⚠️ نشد: ' + ((r && (r.msg || r.err)) || ''), 3500);
  BD.sig = ''; bdLoad();
}
document.addEventListener('click', async ev => {
  if (!bdOn()) return;
  const z = ev.target.closest('[data-zoom]');
  const b = ev.target.closest('[data-bd]');
  if (z && !b) { bdZoom(z.dataset.zoom, z.dataset.zsrc, z.dataset.cap); return; }
  if (!b) return;
  const card = b.closest('.sb-card'), key = card && card.dataset.key, lab = card && card.dataset.lab;
  const x = BD.st && lab ? BD.st.shots.find(s => s.label === lab) : null;
  switch (b.dataset.bd) {
    case 'make': bdDo({ act: 'make', images: !!b.dataset.img }, 'استوری‌بورد در حال نوشتن…'); BD.st.making = { running: true, msg: 'شروع…' }; BD.sig = ''; bdDraw(); bdTick(); break;
    case 'remake': if (confirm('یک استوری‌بورد تازه از روی اسکریپت ساخته شود؟ قبلی می‌ماند و تصویرهایش پاک نمی‌شوند.')) bdDo({ act: 'make' }, 'استوری‌بورد تازه در راه است…'); break;
    case 'images': bdDo({ act: 'images' }, 'روبات تصویر شروع کرد (Chrome جدای روبات)…'); break;
    case 'all': if (confirm('همه‌ی شات‌ها از نو ساخته شوند؟ تصویرهای قبلی نگه داشته می‌شوند و می‌توانی بینشان انتخاب کنی.')) bdDo({ act: 'images', all: true }, 'روبات همه را از نو می‌سازد…'); break;
    case 'stop': bdDo({ act: 'stop' }, 'روبات متوقف می‌شود'); break;
    case 'continue': bdDo({ act: 'continue' }, 'ادامه…'); break;
    case 'retry': bdDo({ act: 'retry', job: BD.st.robot.job }, 'دوباره برای خطاها…'); break;
    case 'sel': BD.sel.has(lab) ? BD.sel.delete(lab) : BD.sel.add(lab); BD.sig = ''; bdDraw(); break;
    case 'clear': BD.sel.clear(); BD.sig = ''; bdDraw(); break;
    case 'redo_sel': {
      const by = {};
      BD.st.shots.filter(s => BD.sel.has(s.label) && s.job).forEach(s => (by[s.job] = by[s.job] || []).push(s.label));
      const jobs = Object.keys(by);
      if (!jobs.length) { toast('این شات‌ها هنوز با روبات ساخته نشده‌اند؛ «ساخت تصویرهای مانده» را بزن'); break; }
      for (const j of jobs) await bdDo({ act: 'redo', job: j, labels: by[j] });
      toast(`ساخت دوباره‌ی ${fa(BD.sel.size)} شات…`); BD.sel.clear(); break;
    }
    case 'redo': if (x && x.job) bdDo({ act: 'redo', job: x.job, labels: [x.label] }, `ساخت دوباره‌ی شات ${fa(x.n)}…`); break;
    case 'pick': if (x) bdDo({ act: 'pick', job: b.dataset.job, label: x.label, f: b.dataset.f }, '⭐ انتخاب شد'); break;
    case 'own': { const f = $('#bdFile'); f.onchange = () => { if (f.files[0]) bdUpload(key, f.files[0]); f.value = ''; }; f.click(); break; }
    case 'own_off': bdDo({ act: 'own_off', key }, 'برگشت به تصویر روبات'); break;
    case 'ps': { const r = await api('/api/ps/do', { id: BD.pid, act: 'open', key }); toast(r && r.ok ? 'در فتوشاپ باز می‌شود…' : '⚠️ ' + ((r && r.msg) || 'فتوشاپ در دسترس نیست'), 4000); break; }
    case 'qa_unify': { const r = await api('/api/qa/do', { id: BD.pid, act: 'unify' }); toast(r && r.ok ? 'QA تصویر شروع شد: برگه‌ها ← هر شات ← کل مجموعه' : '⚠️ ' + bdErr((r && r.err) || 'نشد'), 4500); BD.sig = ''; setTimeout(bdLoad, 600); break; }
    case 'qa_check': { const r = await api('/api/qa/do', { id: BD.pid, act: 'check' }); toast(r && r.ok ? 'بررسی بدون ساخت دوباره…' : '⚠️ ' + bdErr((r && r.err) || 'نشد'), 4000); BD.sig = ''; setTimeout(bdLoad, 600); break; }
    case 'qa_stop': await api('/api/qa/do', { id: BD.pid, act: 'stop' }); toast('QA بعد از کار فعلی می‌ایستد'); break;
    case 'prompt': if (x) { navigator.clipboard.writeText(x.prompt).then(() => toast('پرامپت کپی شد')).catch(() => toast('کپی نشد')); } break;
  }
});
function bdZoom(rel, src, cap) {
  const d = document.createElement('div');
  d.className = 'lbox';
  d.innerHTML = `<div><img src="${bfile(rel, src)}" alt=""><div class="cap">${esc(cap || '')}</div></div>`;
  d.onclick = () => d.remove();
  document.body.appendChild(d);
  const k = e => { if (e.key === 'Escape') { d.remove(); window.removeEventListener('keydown', k); } };
  window.addEventListener('keydown', k);
}
/* drop your own image on a shot */
document.addEventListener('dragover', ev => {
  if (!bdOn()) return;
  const c = ev.target.closest && ev.target.closest('.sb-card');
  $$('.sb-card.drop').forEach(x => x !== c && x.classList.remove('drop'));
  if (c && ev.dataTransfer && [...ev.dataTransfer.types].includes('Files')) { ev.preventDefault(); ev.stopPropagation(); c.classList.add('drop'); }
}, true);
document.addEventListener('drop', ev => {
  if (!bdOn()) return;
  const c = ev.target.closest && ev.target.closest('.sb-card');
  $$('.sb-card.drop').forEach(x => x.classList.remove('drop'));
  if (!c || !ev.dataTransfer || !ev.dataTransfer.files.length) return;
  ev.preventDefault(); ev.stopPropagation();
  try { dragN = 0; } catch (e) { }
  document.body.classList.remove('dragging');
  bdUpload(c.dataset.key, ev.dataTransfer.files[0]);
}, true);
