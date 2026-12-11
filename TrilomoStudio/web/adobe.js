/* Trilomo Studio – phase 4 (Premiere, live through the Trilomo Bridge panel) + phase 5 (After Effects comp, camera moves, captions, background render) */
'use strict';
const AU = {
  pr: { st: null, sub: 'seq', seen: {}, timer: 0, report: null },
  ae: { st: null, sub: 'comp', seen: {}, timer: 0, report: null },
};
const AE_COLORS = ['#FFFFFF', '#F2A33A', '#FF3B30', '#9B6BFF', '#1F7A8C', '#111111'];
const AE_FONTS = ['Impact', 'Arial-BoldMT', 'Montserrat-Black', 'BebasNeue-Regular', 'Anton-Regular', 'Estedad-Black'];
const MOVE_FA = { '': 'خودکار', in: 'زوم‌این', out: 'زوم‌اوت', left: '⟵ پن', right: 'پن ⟶', none: 'ثابت' };
const aPid = k => (AU[k].st && AU[k].st.pid) || '';
const aOn = k => { const pg = $('#pg-' + k); return pg && pg.classList.contains('on'); };
const aFile = (k, ref, t) => ref ? `/api/project/file?id=${encodeURIComponent(aPid(k))}&p=${encodeURIComponent(ref.rel)}&src=${ref.src || ''}&t=${Math.round((t || 0) * 1000)}` : '';
const secs = v => { v = Math.max(0, +v || 0); const m = Math.floor(v / 60), s = Math.round(v % 60); return fa(m) + ':' + fa(String(s).padStart(2, '0')); };
const size = b => b > 1048576 ? fa((b / 1048576).toFixed(1)) + ' MB' : fa(Math.round(b / 1024)) + ' KB';

async function aLoad(k) {
  const a = act();
  const r = await api(`/api/${k}/state` + (a ? '?id=' + encodeURIComponent(a.id) : ''));
  if (!r || !r.ok) return;
  for (const j of [...(r.jobs || []), ...(r.renders_q || [])]) {
    const was = AU[k].seen[j.id];
    if (was && was !== j.state && (j.state === 'ok' || j.state === 'err')) toast((j.state === 'ok' ? '✓ ' : '⚠️ ') + (j.msg || j.kind_fa), j.state === 'err' ? 7000 : 3000);
    AU[k].seen[j.id] = j.state;
  }
  AU[k].st = r;
  if (aOn(k)) aDraw(k);
}

async function aDo(k, body, say) {
  const r = await api(`/api/${k}/do`, Object.assign({ id: aPid(k) }, body));
  if (!r || !r.ok) { toast('⚠️ ' + ((r && r.msg) || 'نشد'), 6000); return r; }
  if (say) toast(say, 2600);
  if (r.job) AU[k].seen[r.job.id] = r.job.state;
  setTimeout(() => aLoad(k), 350);
  return r;
}

function aPage(k) {
  return (pg, t) => {
    AU[k].sub = (t && t.sub) || (k === 'pr' ? 'seq' : 'comp');
    pg.dataset.sub = '';
    pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
    aLoad(k);
    clearInterval(AU[k].timer);
    AU[k].timer = setInterval(() => { if (aOn(k) || (AU[k].st && AU[k].st.busy)) aLoad(k); }, 2000);
  };
}
PAGES.pr = aPage('pr');
PAGES.ae = aPage('ae');

function aDraw(k) {
  const pg = $('#pg-' + k), s = AU[k].st;
  if (!pg || !s) return;
  // keep typing / sliders alive: forms are only redrawn when the sub page changes
  const formSel = k === 'ae' && AU.ae.sub === 'comp' ? '#aeStyle' : k === 'pr' && AU.pr.sub === 'export' ? '#prExpForm' : '';
  if (formSel && $(formSel, pg) && pg.dataset.sub === AU[k].sub) {
    $('.ad-bar', pg).outerHTML = k === 'pr' ? prBar() : aeBar();
    const live = $('[data-live]', pg);
    if (live) live.innerHTML = k === 'pr' ? prExports() : aeShotsLive();
    return;
  }
  const keep = pg.scrollTop;
  let body;
  if (!s.pid && AU[k].sub !== 'conn') {
    body = `<div class="card proj-cta" style="margin-top:14px"><div class="pc-ic">${ic('folder')}</div><div class="grow"><h3>اول یک پروژه را فعال کن</h3>
      <p class="sub" style="margin:0">خط زمانی از راف‌کات اپیزود وصل‌شده (یا صدا + شات‌های همان پروژه) ساخته می‌شود.</p></div>
      <button class="btn pri" data-go="projects">${ic('arrow')} پروژه‌ها</button></div>`;
  } else if (k === 'pr') body = AU.pr.sub === 'export' ? prExport() : AU.pr.sub === 'conn' ? prConn() : prSeq();
  else body = AU.ae.sub === 'render' ? aeRender() : AU.ae.sub === 'conn' ? aeConn() : aeComp();
  pg.dataset.sub = AU[k].sub;
  pg.innerHTML = (k === 'pr' ? prBar() : aeBar()) + body;
  pg.scrollTop = keep;
}

/* ------------------------------------------------------------------ shared bits */
function jobsLine(k, list) {
  const busy = list.filter(j => j.state === 'run' || j.state === 'queued');
  const last = list[0];
  if (busy.length) {
    const r = busy.find(j => j.state === 'run') || busy[0];
    return `<span class="pill warn"><span class="spinner sm"></span> ${esc(r.kind_fa)}${r.pct != null ? ' ' + fa(r.pct) + '٪' : ''}${busy.length > 1 ? ' · ' + fa(busy.length - 1) + ' در صف' : ''}</span>
      <button class="btn sm ghost" data-${k}="cancel">لغو</button>`;
  }
  return last ? `<span class="faint psl-last" title="${esc(last.msg)}">${last.state === 'err' ? '⚠️' : last.state === 'cancel' ? '⏹' : '✓'} ${esc(last.msg || last.kind_fa)} · ${ago(last.t1 || last.t)}</span>` : '';
}

function jobsCard(list, title, sub) {
  return `<div class="card" style="grid-column:1/-1"><h3>${title}</h3><p class="sub">${sub}</p>
    ${!list.length ? '<div class="dempty sm">هنوز کاری انجام نشده.</div>' : `<div class="hist">${list.map(j => `<div class="row" style="gap:8px"><span>${{ ok: '✅', err: '⚠️', run: '⏳', queued: '🕓', cancel: '⏹' }[j.state] || ''}</span>
      <b style="font-size:12.3px">${esc(j.kind_fa)}${j.label ? ' · ' + esc(j.label) : ''}</b><span class="muted grow" style="font-size:12px">${esc(j.msg || '')}</span>
      ${j.state === 'run' && j.pct != null ? `<span class="ad-prog sm"><i style="width:${j.pct}%"></i></span>` : ''}<span class="faint">${ago(j.t1 || j.t)}</span></div>`).join('')}</div>`}</div>`;
}

function tlStrip(k, tl, opt = {}) {
  const D = Math.max(tl.dur || 0, 0.1), P = v => (100 * v / D).toFixed(3) + '%';
  const shots = tl.shots.map(s => `<div class="tl-shot${s.missing ? ' miss' : ''}" style="left:${P(s.start)};width:${P(s.end - s.start)}" title="${esc(s.key)} · ${secs(s.start)}–${secs(s.end)}${s.ps ? ' · نسخه‌ی فتوشاپ' : ''}">
      ${s.ref ? `<img src="${aFile(k, s.ref)}" loading="lazy" alt="">` : ''}<i>${fa(s.n)}</i>${s.ps ? '<b class="tl-ps">Ps</b>' : ''}${opt.moves && s.mv ? `<b class="tl-mv">${esc(s.mv)}</b>` : ''}</div>`).join('');
  const sfx = tl.sfx.map(x => `<div class="tl-sfx" style="left:${P(x.start)};width:${P(Math.max(x.end - x.start, D / 300))}" title="${esc(x.name)}"></div>`).join('');
  const words = (tl.word_t || []).map(t => `<i style="left:${P(t)}"></i>`).join('');
  const marks = (tl.markers || []).map(m => `<div class="tl-mk" style="left:${P(m.t)}" title="${esc(m.name)}${m.comment ? ' · ' + esc(m.comment) : ''}"></div>`).join('');
  const step = D > 300 ? 60 : D > 90 ? 15 : 5, ticks = [];
  for (let t = 0; t <= D; t += step) ticks.push(`<span style="left:${P(t)}">${secs(t)}</span>`);
  const vis = opt.ae && tl.ae_render ? `<div class="tl-shot ae" style="left:0;width:100%"><i>✨ ${esc(tl.ae_render)}</i></div>` : shots;
  return `<div class="tl">
    <div class="tl-lab">V1</div><div class="tl-row v">${vis}${marks}</div>
    <div class="tl-lab">A1</div><div class="tl-row a">${tl.voice ? `<div class="tl-voice">🎙️ ${esc(tl.voice)}</div>` : '<span class="faint" style="font-size:11px;padding:0 8px">بدون صدا</span>'}</div>
    <div class="tl-lab">A2</div><div class="tl-row s">${sfx}</div>
    <div class="tl-lab">CC</div><div class="tl-row w">${words}</div>
    <div></div><div class="tl-ruler">${ticks.join('')}</div></div>`;
}

function tlCard(k, extra = {}) {
  const tl = AU[k].st.tl;
  if (!tl) return '';
  const src = { mv: ['راف‌کات هسته', 'ok'], even: ['شات‌ها یکنواخت روی صدا', 'warn'] }[tl.source] || ['—', ''];
  const ps = tl.shots.filter(s => s.ps).length, miss = tl.shots.filter(s => s.missing).length;
  if (!tl.ok) return `<div class="card dempty" style="margin-top:14px">${ic('film')}<p><b>برای این پروژه هنوز خط زمانی نیست.</b><br>
      راه سریع: در هسته‌ی محتوا «رندر اپیزود» را بزن تا راف‌کات (زمان دقیق شات‌ها روی صدا) ساخته شود.<br>یا صدا را در <code class="ltr">03_voice</code> و تصویرها را در <code class="ltr">04_storyboard/shots</code> بگذار؛ شات‌ها یکنواخت روی صدا پخش می‌شوند.</p>
      <div class="row" style="gap:8px"><button class="btn" data-go="voice">${ic('mic')} صدا</button><button class="btn" data-go="board">${ic('image')} استوری‌بورد</button></div></div>`;
  return `<div class="card" style="margin-top:14px"><div class="row" style="gap:8px;flex-wrap:wrap"><h3 class="grow" style="margin:0">خط زمانی «${esc(tl.title)}»</h3>
      <span class="pill ${src[1]}">${src[0]}</span><span class="pill">${secs(tl.dur)}</span><span class="pill">${fa(tl.w)}×${fa(tl.h)} · ${fa(tl.fps)}fps</span>
      <span class="pill">${fa(tl.shots.length)} شات${ps ? ' · ' + fa(ps) + ' از فتوشاپ' : ''}</span>${miss ? `<span class="pill bad">${fa(miss)} شات بدون تصویر</span>` : ''}
      <span class="pill ${tl.words ? 'ok' : ''}">${tl.words ? fa(tl.words) + ' کلمه‌ی زیرنویس' : 'بدون زیرنویس'}</span></div>
    ${tlStrip(k, tl, extra)}</div>`;
}

/* ================================================================== PREMIERE */
function prBar() {
  const s = AU.pr.st, p = s.panels || {}, a = s.app;
  const one = (n, lab) => `<span class="ad-pan ${p[n] ? 'on' : ''}" title="${p[n] ? esc((p[n].project || 'بدون پروژه') + (p[n].seq ? ' › ' + p[n].seq : '')) : 'باز نیست'}"><i class="dot ${p[n] ? 'on' : ''}"></i>${lab}</span>`;
  const live = p.uxp || p.cep;
  const state = live ? `وصل است${live.project ? ' · ' + esc(live.project) : ''}${live.seq ? ' › ' + esc(live.seq) : ''}` :
    !s.win ? 'اتصال زنده فقط روی ویندوز' : a.running ? 'پریمیر باز است ولی پنل Trilomo Bridge باز نیست' : (a.installed || []).length ? 'پریمیر بسته است' : 'پریمیر پیدا نشد';
  return `<div class="ad-bar card">
    <div class="ad-logo pr">Pr</div>
    <div class="ps-bt"><b>Premiere Pro ${esc((a.installed || []).slice(-1)[0] || '')}</b>
      <span class="row" style="gap:6px"><i class="dot ${live ? 'on' : a.running ? 'warn' : ''}"></i><small>${state}</small></span></div>
    <span class="ad-pans">${one('uxp', 'UXP')}${one('cep', 'CEP')}</span>
    ${!live && s.win ? `<button class="btn sm" data-pr="goconn">${ic('gear')} نصب و باز کردن پنل</button>` : ''}
    <span class="grow"></span>${jobsLine('pr', s.jobs || [])}</div>`;
}

function prSeq() {
  const s = AU.pr.st, c = s.cfg, tl = s.tl, v = s.versions || [];
  if (!tl || !tl.ok) return tlCard('pr');
  const live = (s.panels || {}).uxp || (s.panels || {}).cep;
  const chip = (key, val, t, dis) => `<button class="chip${c[key] === val ? ' on' : ''}" data-pr="opt" data-k="${key}" data-v="${val}" ${dis ? 'disabled title="' + esc(dis) + '"' : ''}>${t}</button>`;
  return tlCard('pr', { ae: c.visuals === 'ae' }) + `<div class="grid pgrid" style="margin-top:14px">
    <div class="card"><h3>🎬 ساخت سکانس داخل پریمیر باز</h3>
      <p class="sub">یک سکانس تازه (${fa(tl.w)}×${fa(tl.h)}) با شات‌ها روی صدا، SFX و مارکرها در Bin «Trilomo · ${esc(s.pid.split('_')[0])}» ساخته و باز می‌شود. هر بار یک نسخه‌ی جدید؛ تدوین قبلی‌ات دست نمی‌خورد.</p>
      <div class="field"><label>تصویر</label><div class="chips">${chip('visuals', 'animated', '🎬 شات‌های انیمیت‌شدهٔ تریلومو')}${chip('visuals', 'ae', '✨ رندر افتر', tl.ae_render ? '' : 'هنوز رندری از افتر نیست')}</div>
        ${(c.visuals === 'ae' && tl.ae_render) || !tl.shots.some(shot => !shot.animated) ? '' : `<p class="hint">شات‌های آماده‌نشده: ${tl.shots.filter(shot => !shot.animated).map(shot => esc(shot.key)).join('، ')}. خروجی تا آماده شدن آن‌ها متوقف است.</p>`}
        <span class="hint">${tl.ae_render ? 'رندر آماده: ' + esc(tl.ae_render) : 'رندر افتر بعد از «موشن و افتر › رندر» این‌جا قابل انتخاب می‌شود.'}</span></div>
      <div class="field"><label>زیرنویس</label><div class="chips">${chip('captions', 'words', 'تک‌کلمه‌ای', tl.words_srt || tl.captions ? '' : 'SRT نیست')}${chip('captions', 'lines', 'جمله‌ای', tl.captions ? '' : 'captions.srt نیست')}${chip('captions', 'none', 'بدون')}</div>
        <span class="hint">SRT به‌صورت Caption track اضافه می‌شود (کپشن‌های استایل‌دار افتر جداست).</span></div>
      <label class="ps-ck" style="margin-bottom:12px"><div class="switch ${c.sfx ? 'on' : ''}" data-pr="sfx"></div> افکت‌های صوتی کتابخانه روی A2 (‎−12dB)</label>
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <button class="btn pri grow" data-pr="build" style="height:42px" ${s.busy ? 'disabled' : ''}>${ic('film')} بساز در پریمیر</button>
        <button class="btn" data-pr="xml" title="فقط فایل XML را بساز (برای Import دستی)">📄 فقط XML</button></div>
      ${!live ? `<p class="hint" style="margin-top:8px;color:var(--yellow)">پنل Trilomo Bridge در پریمیر باز نیست؛ «بساز» تا ۱۲ ثانیه منتظر پنل می‌ماند. ${s.win ? '<a href="#" data-pr="goconn">راهنمای نصب</a>' : ''}</p>` : ''}
    </div>
    <div class="card"><h3>پروژه‌ی پریمیر</h3><p class="sub">یک فایل <code class="ltr">.prproj</code> برای هر ویدیو، داخل پوشه‌ی پروژه.</p>
      <code class="path" title="${esc(s.prproj.path)}">${esc(s.prproj.path)}</code>
      <div class="row" style="gap:8px;margin:10px 0 14px"><button class="btn sm" data-pr="project">${ic('play')} ${s.prproj.exists ? 'باز کن در پریمیر' : 'بساز و باز کن'}</button>
        <button class="btn sm ghost" data-pr="save">ذخیره</button><button class="tb" data-pr="folder" title="پوشه‌ی 08_premiere">${ic('folder')}</button></div>
      <h3 style="font-size:13.5px">نسخه‌های سکانس</h3>
      ${!v.length ? '<div class="dempty sm">هنوز سکانسی ساخته نشده.</div>' : `<div class="ad-vers">${v.slice(0, 8).map(x => `<div class="row ad-ver"><b>v${fa(x.n)}</b><span class="faint grow">${ago(x.mtime)}</span>
        <button class="btn sm ghost" data-pr="reimport" data-rel="${esc(x.rel)}" title="همین نسخه را دوباره در پریمیر وارد کن">↻ دوباره</button>
        <button class="tb" data-pr="reveal" data-rel="${esc(x.rel)}" title="نشان بده">${ic('folder')}</button></div>`).join('')}</div>`}
    </div></div>`;
}

function prExports() {
  const ex = AU.pr.st.exports || [];
  if (!ex.length) return '<div class="dempty sm">هنوز خروجی نهایی ساخته نشده.</div>';
  return ex.slice(0, 6).map((x, i) => `<div class="ad-out">${i === 0 ? `<video controls preload="metadata" src="${aFile('pr', { rel: x.rel }, x.mtime)}"></video>` : ''}
    <div class="row" style="gap:8px"><b class="grow ltr" style="font-size:12.5px">${esc(x.name)}</b><span class="faint">${size(x.size)} · ${ago(x.mtime)}</span>
    <button class="tb" data-pr="reveal" data-rel="${esc(x.rel)}">${ic('folder')}</button></div></div>`).join('');
}

function prExport() {
  const s = AU.pr.st, c = s.cfg, pre = s.presets || [];
  const opts = pre.map(p => `<option value="${esc(p.path)}" ${p.path === c.preset ? 'selected' : ''}>${esc(p.name)}${p.user ? ' (من)' : ''}</option>`).join('');
  return `<div class="grid pgrid" style="margin-top:14px">
    <div class="card" id="prExpForm"><h3>📦 خروجی نهایی از پریمیر</h3>
      <p class="sub">سکانس باز (یا سکانسی که نام می‌بری) با پریست انتخابی؛ فایل در <code class="ltr">10_export</code> پروژه. هر خروجی نام تازه می‌گیرد؛ چیزی پاک نمی‌شود.</p>
      <div class="field"><label>پریست (EPR)</label><div class="row" style="gap:6px">
        <select class="inp" id="prPreset">${pre.length ? (c.preset ? '' : '<option value="">— انتخاب کن —</option>') + opts : '<option value="">— پریستی پیدا نشد —</option>'}</select>
        <button class="btn sm" data-pr="pickepr">انتخاب فایل…</button></div>
        <span class="hint">پیشنهاد: «Match Source - Adaptive High Bitrate» یا پریست YouTube. پریست‌های Media Encoder خودت هم پیدا می‌شوند.</span></div>
      <div class="field"><label>روش</label><div class="chips">
        <button class="chip${c.mode !== 'direct' ? ' on' : ''}" data-pr="mode" data-v="ame">Media Encoder (پریمیر آزاد می‌ماند)</button>
        <button class="chip${c.mode === 'direct' ? ' on' : ''}" data-pr="mode" data-v="direct">مستقیم در پریمیر</button></div></div>
      <div class="field"><label>سکانس ساخته‌شده در تریلومو</label><input class="inp ltr-in" id="prSeqName" placeholder="خالی = آخرین سکانس تأییدشده" value="${esc(AU.pr.seqName || '')}"></div>
      <button class="btn pri" data-pr="export" style="width:100%;height:42px" ${s.busy ? 'disabled' : ''}>${ic('rocket')} خروجی بگیر</button>
    </div>
    <div class="card"><h3>خروجی‌ها</h3><p class="sub">آخرین خروجی همین‌جا پخش می‌شود. آپلود را خودت انجام می‌دهی.</p><div data-live>${prExports()}</div></div></div>`;
}

function prConn() {
  const s = AU.pr.st, I = s.install || {}, p = s.panels || {};
  const row = (ok, t, d) => `<div class="feat"><span class="ad-ok ${ok ? 'on' : ''}">${ok ? '✓' : '•'}</span><div><b>${t}</b><p>${d}</p></div></div>`;
  const rep = AU.pr.report;
  return `<div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>نصب پنل «Trilomo Bridge» در پریمیر</h3>
      <p class="sub">دو پنل کوچک که فرمان‌ها را از Trilomo می‌گیرند: UXP (روش جدید ادوبی) و CEP (پشتیبان، برای کارهایی که UXP هنوز ندارد). یک بار نصب؛ به‌روزرسانی Trilomo نصب دوباره نمی‌خواهد.</p>
      ${!s.win ? '<div class="dempty sm">نصب فقط روی ویندوز.</div>' : `<div class="row" style="gap:8px;flex-wrap:wrap;margin-bottom:10px">
        <button class="btn pri" data-pr="install" data-v="all">${ic('ok')} نصب هر دو</button><button class="btn sm" data-pr="install" data-v="uxp">فقط UXP</button><button class="btn sm" data-pr="install" data-v="cep">فقط CEP</button></div>`}
      ${rep ? `<div class="ad-rep">${rep.map(x => `<div>${esc(x)}</div>`).join('')}</div>` : ''}
      ${row(I.uxp_done, 'پلاگین UXP', I.uxp_done ? 'با Creative Cloud نصب شد.' : I.upia ? 'نصب با نصب‌کننده‌ی Creative Cloud.' : `اگر نصب خودکار نشد: UXP Developer Tool › Add Plugin › <code>${esc((I.uxp_dir || '') + '\\manifest.json')}</code> › Load.`)}
      ${row(I.cep, 'پنل CEP', I.cep ? 'کپی شد در <code>' + esc(I.cep_dir || '') + '</code>' + (I.debug && I.debug.length ? ' · اجازه‌ی پنل امضانشده ✓' : '') : 'هنوز نصب نشده.')}
      ${row(p.uxp || p.cep, 'باز کردن در پریمیر', 'پریمیر را یک بار ببند و باز کن، بعد: <b>Window › UXP Plugins › Trilomo Bridge</b> و <b>Window › Extensions (Legacy) › Trilomo Bridge (CEP)</b>. پنل‌ها می‌توانند کوچک و داک‌شده بمانند.')}
    </div>
    <div class="card"><h3>اتصال زنده</h3><p class="sub">هر پنل هر ثانیه از Trilomo می‌پرسد «کاری هست؟»؛ بدون هیچ پورت یا تنظیم اضافه.</p>
      ${['uxp', 'cep'].map(n => `<div class="row ad-ver"><i class="dot ${p[n] ? 'on' : ''}"></i><b>${n.toUpperCase()}</b><span class="faint grow">${p[n] ? esc((p[n].app ? 'Premiere ' + p[n].app + ' · ' : '') + (p[n].project || 'بدون پروژه') + (p[n].seq ? ' › ' + p[n].seq : '')) : 'باز نیست'}${p[n] && p[n].note ? ' · ' + esc(p[n].note) : ''}</span></div>`).join('')}
      <div class="row" style="gap:8px;margin-top:12px"><button class="btn" data-pr="ping">${ic('pulse')} آزمایش اتصال</button></div>
      <div class="feat" style="margin-top:8px">${ic('spark')}<div><b>اگر کاری نشد</b><p>اگر دیالوگی در پریمیر باز است ببندش. اگر UXP بگوید «این کار ممکن نیست»، همان کار خودکار به پنل CEP داده می‌شود؛ پس بهتر است هر دو باز باشند.</p></div></div>
    </div>
    ${jobsCard(s.jobs || [], 'کارهای اخیر پریمیر', 'کارها یکی‌یکی انجام می‌شوند.')}</div>`;
}

document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-pr]');
  if (!b || !b.closest('#pg-pr')) return;
  ev.preventDefault();
  const k = b.dataset.pr, s = AU.pr.st;
  switch (k) {
    case 'goconn': go('edit', 2); break;
    case 'opt': s.cfg[b.dataset.k] = b.dataset.v; await aDo('pr', { act: 'cfg', cfg: { [b.dataset.k]: b.dataset.v } }); aDraw('pr'); break;
    case 'sfx': s.cfg.sfx = !s.cfg.sfx; b.classList.toggle('on', s.cfg.sfx); aDo('pr', { act: 'cfg', cfg: { sfx: s.cfg.sfx } }); break;
    case 'build': aDo('pr', { act: 'build', visuals: s.cfg.visuals, captions: s.cfg.captions, sfx: s.cfg.sfx }, 'سکانس در پریمیر ساخته می‌شود…'); break;
    case 'xml': { const r = await aDo('pr', { act: 'xml', visuals: s.cfg.visuals, sfx: s.cfg.sfx }); if (r && r.ok) toast('✓ ' + r.rel, 3500); break; }
    case 'reimport': aDo('pr', { act: 'reimport', rel: b.dataset.rel }, 'دوباره در پریمیر…'); break;
    case 'project': aDo('pr', { act: 'project' }, 'پروژه‌ی پریمیر…'); break;
    case 'save': aDo('pr', { act: 'save' }); break;
    case 'ping': aDo('pr', { act: 'ping' }, 'آزمایش اتصال…'); break;
    case 'cancel': aDo('pr', { act: 'cancel' }, 'صف لغو شد'); break;
    case 'folder': api('/api/open', { what: 'project', id: aPid('pr'), sub: '08_premiere' }); break;
    case 'reveal': api('/api/open', { what: 'reveal', id: aPid('pr'), p: b.dataset.rel }); break;
    case 'mode': s.cfg.mode = b.dataset.v; $$('[data-pr=mode]').forEach(x => x.classList.toggle('on', x === b)); aDo('pr', { act: 'cfg', cfg: { mode: b.dataset.v } }); break;
    case 'pickepr': {
      const r = await api('/api/pick_file', { title: 'پریست خروجی (EPR)' });
      if (r && r.ok && r.path) { await aDo('pr', { act: 'cfg', cfg: { preset: r.path } }, 'پریست انتخاب شد'); s.cfg.preset = r.path; $('#pg-pr').dataset.sub = ''; setTimeout(() => aLoad('pr'), 400); }
      else if (r && r.err === 'nowindow') toast('انتخاب فایل فقط داخل پنجره‌ی Trilomo کار می‌کند', 4000);
      break;
    }
    case 'export': {
      const preset = $('#prPreset').value; AU.pr.seqName = $('#prSeqName').value.trim();
      if (!preset) { toast('⚠️ اول پریست را انتخاب کن', 4000); break; }
      aDo('pr', { act: 'export', preset, mode: s.cfg.mode, seq: AU.pr.seqName }, 'خروجی شروع شد…'); break;
    }
    case 'install': {
      b.disabled = true; toast('در حال نصب… (ممکن است چند ثانیه طول بکشد)', 4000);
      const r = await api('/api/pr/do', { act: 'install', what: b.dataset.v });
      b.disabled = false;
      AU.pr.report = (r && r.report) || [(r && r.msg) || 'نشد']; aLoad('pr'); break;
    }
  }
});
document.addEventListener('change', ev => {
  if (ev.target.id === 'prPreset' && ev.target.value) { AU.pr.st.cfg.preset = ev.target.value; aDo('pr', { act: 'cfg', cfg: { preset: ev.target.value } }); }
});

/* ================================================================== AFTER EFFECTS */
function aeBar() {
  const s = AU.ae.st, a = s.app, p = s.panel;
  const live = p && p.alive;
  const state = live ? `پنل Trilomo Bridge وصل است${p.busy ? ' · مشغول' : ''}` : !s.win ? 'اتصال زنده فقط روی ویندوز' :
    a.running ? 'افتر باز است ولی پنل Trilomo Bridge باز نیست' : (a.installed || []).length ? 'افتر بسته است' : 'افتر پیدا نشد';
  const mp = s.mascot_panel;
  return `<div class="ad-bar card">
    <div class="ad-logo ae">Ae</div>
    <div class="ps-bt"><b>After Effects ${esc((a.installed || []).slice(-1)[0] || '')}</b>
      <span class="row" style="gap:6px"><i class="dot ${live ? 'on' : a.running ? 'warn' : ''}"></i><small>${state}</small></span></div>
    <span class="ad-pans"><span class="ad-pan ${live ? 'on' : ''}"><i class="dot ${live ? 'on' : ''}"></i>Trilomo</span>
      <span class="ad-pan ${mp === 'ok' ? 'on' : ''}" title="پنل استودیو لومو جداست و دست نمی‌خورد"><i class="dot ${mp === 'ok' ? 'on' : ''}"></i>لومو</span>
      <span class="ad-pan ${s.aerender ? 'on' : ''}" title="رندر پس‌زمینه"><i class="dot ${s.aerender ? 'on' : ''}"></i>aerender</span></span>
    ${!live && s.win ? `<button class="btn sm" data-ae="goconn">${ic('gear')} نصب و باز کردن پنل</button>` : ''}
    <span class="grow"></span>${jobsLine('ae', [...(s.renders_q || []), ...(s.jobs || [])].sort((x, y) => (y.t1 || y.t) - (x.t1 || x.t)))}</div>`;
}

function aeMoves() {
  const s = AU.ae.st, mm = s.moves_map || {}, mode = s.cfg.moves;
  const auto = ['in', 'out', 'left', 'in', 'right', 'out'];
  return (s.tl.shots || []).map((x, i) => {
    const own = mm[x.key] || '';
    const eff = own || (mode === 'auto' ? auto[i % 6] : mode === 'zoom' ? (i % 2 ? 'out' : 'in') : 'none');
    return Object.assign({}, x, { own, eff });
  });
}

function aeShotsLive() {
  const s = AU.ae.st;
  if (!s.tl || !s.tl.ok) return '';
  const items = aeMoves(), par = s.cfg.parallax;
  return `<div class="ae-grid">${items.map(x => `<div class="ae-shot">
      <div class="ae-img">${x.ref ? `<img src="${aFile('ae', x.ref)}" loading="lazy" alt="">` : '<div class="ps-noimg">🎞️</div>'}
        <span class="ps-lab">${fa(x.n)} · ${secs(x.end - x.start)}</span>${x.ps ? '<b class="tl-ps">Ps</b>' : ''}
        ${par && x.cut ? '<span class="ae-par" title="سوژه و پس‌زمینه‌ی تمیز از فتوشاپ: پارالاکس دو لایه">⧉ پارالاکس</span>' : ''}
        <span class="ae-mvbadge mv-${x.eff}">${MOVE_FA[x.eff]}</span></div>
      <div class="ae-mvs">${['', 'in', 'out', 'left', 'right', 'none'].map(m => `<button class="${x.own === m ? 'on' : ''}" data-ae="move" data-key="${esc(x.key)}" data-v="${m}" title="${MOVE_FA[m]}">${{ '': 'A', in: '＋', out: '－', left: '⟵', right: '⟶', none: '■' }[m]}</button>`).join('')}</div></div>`).join('')}</div>`;
}

function aeCapPrev() {
  const c = AU.ae.st.cfg, tl = AU.ae.st.tl || { w: 1080, h: 1920 }, v = tl.h > tl.w;
  const pos = c.pos || (v ? 0.64 : 0.84), sz = (c.size || (v ? 118 : 104)) / (v ? 1920 : 1080) * (v ? 260 : 160);
  return `<div class="ae-prev ${v ? 'v' : ''}"><span style="top:${(pos * 100).toFixed(1)}%;font-family:'${esc(c.font)}',Impact,sans-serif;font-size:${sz.toFixed(1)}px;color:${esc(c.color)};
    -webkit-text-stroke:${c.stroke_px ? Math.max(1, c.stroke_px / 8).toFixed(1) : 0}px ${esc(c.stroke)}">WHY?</span></div>`;
}

function aeComp() {
  const s = AU.ae.st, c = s.cfg, tl = s.tl;
  if (!tl || !tl.ok) return tlCard('ae');
  const sw = (k, t, d) => `<label class="ps-ck" title="${esc(d || '')}"><div class="switch ${c[k] ? 'on' : ''}" data-ae="sw" data-k="${k}"></div> ${t}</label>`;
  const colorRow = k => `<div class="ps-sw">${AE_COLORS.map(h => `<button class="ps-c${String(c[k]).toUpperCase() === h ? ' on' : ''}" style="background:${h}" data-ae="color" data-k="${k}" data-v="${h}"></button>`).join('')}
    <input type="color" value="${esc(c[k])}" data-ae-color="${k}"></div>`;
  const cut = tl.shots.filter(x => x.cut).length;
  return `<div class="grid pgrid" style="margin-top:14px">
    <div class="card"><div class="row" style="gap:8px;flex-wrap:wrap"><h3 class="grow" style="margin:0">حرکت دوربین هر شات</h3>
        <div class="chips">${['auto', 'zoom', 'none'].map(m => `<button class="chip${c.moves === m ? ' on' : ''}" data-ae="moves" data-v="${m}">${{ auto: 'خودکار متنوع', zoom: 'فقط زوم', none: 'ثابت' }[m]}</button>`).join('')}</div></div>
      <p class="sub" style="margin-top:6px">A = طبق حالت کلی. برای هر شات می‌توانی جدا انتخاب کنی (ذخیره می‌شود). ${cut ? fa(cut) + ' شات کات‌اوت فتوشاپ دارند و پارالاکس دو لایه می‌گیرند.' : 'برای پارالاکس، در «فتوشاپ › شات‌ها» «جدا کردن سوژه» را با «پس‌زمینه‌ی تمیز» بزن.'}</p>
      <div data-live>${aeShotsLive()}</div>
      ${tlStrip('ae', tl)}
    </div>
    <div class="card" id="aeStyle"><h3>✨ ساخت کامپ در افتر</h3>
      <p class="sub">کامپ «${esc(s.pid.split('_')[0])} motion» در فولدر Trilomo، ذخیره در <code class="ltr">07_ae</code>. هر بار نسخه‌ی تازه؛ کامپ‌های قبلی و پنل لومو دست نمی‌خورند.</p>
      <div class="row" style="gap:12px;flex-wrap:wrap;margin-bottom:12px">${sw('parallax', 'پارالاکس', 'سوژه و پس‌زمینه با سرعت متفاوت')}${sw('captions', 'کپشن تک‌کلمه‌ای')}${sw('voice', 'صدا داخل کامپ')}</div>
      <div class="ae-capbox"><div>${aeCapPrev()}</div><div class="grow">
        <div class="field"><label>فونت کپشن (نام PostScript)</label><input class="inp ltr-in" id="aeFont" value="${esc(c.font)}" list="aeFonts"><datalist id="aeFonts">${AE_FONTS.map(f => `<option value="${f}">`).join('')}</datalist></div>
        <div class="field"><label>رنگ</label>${colorRow('color')}</div>
        <div class="field"><label>دور خط</label>${colorRow('stroke')}<div class="row" style="gap:8px"><input type="range" min="0" max="30" value="${c.stroke_px}" id="aeStroke" style="flex:1"><span class="faint" id="aeStrokeV" style="font-size:11.5px;width:38px">${fa(c.stroke_px)}px</span></div></div>
      </div></div>
      <div class="g2 grid" style="gap:10px">
        <div class="field"><label>اندازه <span class="faint" id="aeSizeV">${c.size ? fa(c.size) : 'خودکار'}</span></label><input type="range" min="0" max="220" step="2" value="${c.size}" id="aeSize"></div>
        <div class="field"><label>ارتفاع <span class="faint" id="aePosV">${c.pos ? fa(Math.round(c.pos * 100)) + '٪' : 'خودکار'}</span></label><input type="range" min="0" max="0.95" step="0.01" value="${c.pos}" id="aePos"></div></div>
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <button class="btn pri grow" data-ae="build" style="height:42px" ${s.busy ? 'disabled' : ''}>${ic('spark')} بساز در افتر</button>
        ${s.aep && s.aep.exists ? `<button class="btn" data-ae="open">${ic('play')} باز کن</button>` : ''}</div>
      ${s.last_comp ? `<p class="hint" style="margin-top:8px">آخرین کامپ: <b class="ltr">${esc(s.last_comp)}</b> · <a href="#" data-ae="gorender">رندر پس‌زمینه ←</a></p>` : ''}
    </div></div>`;
}

function aeRender() {
  const s = AU.ae.st, rq = s.renders_q || [], run = rq.find(j => j.state === 'run'), rs = s.renders || [];
  return `<div class="grid pgrid" style="margin-top:14px">
    <div class="card"><h3>🎞️ رندر پس‌زمینه (aerender)</h3>
      <p class="sub">افتر آزاد می‌ماند؛ رندر در پس‌زمینه انجام می‌شود و MP4 در <code class="ltr">07_ae/renders</code> می‌نشیند. بعد در پریمیر «✨ رندر افتر» را انتخاب کن.</p>
      ${!s.aerender ? `<div class="dempty sm">aerender.exe پیدا نشد (کنار AfterFX.exe در Support Files).</div>` : ''}
      <div class="row" style="gap:8px;margin-bottom:10px;flex-wrap:wrap"><span class="faint">کامپ:</span><b class="ltr">${esc(s.last_comp || '—')}</b>
        ${s.aep && s.aep.exists ? `<span class="pill">AEP ${ago(s.aep.mtime)}</span>` : '<span class="pill warn">اول کامپ را بساز</span>'}</div>
      ${run ? `<div class="ad-prog"><i style="width:${run.pct || 2}%"></i></div><p class="hint">${esc(run.msg || 'شروع رندر…')}</p>` : ''}
      <div class="field"><label>قالب خروجی (Output Module)</label><input class="inp ltr-in" id="aeOm" value="${esc(s.cfg.template)}">
        <span class="hint">اگر این قالب در افتر نباشد، خودکار با Lossless (AVI) رندر می‌شود.</span></div>
      <div class="row" style="gap:8px"><button class="btn pri grow" data-ae="render" style="height:42px" ${!s.aerender || !(s.aep && s.aep.exists) || run ? 'disabled' : ''}>${ic('play')} رندر کن</button>
        ${run ? '<button class="btn" data-ae="cancel">لغو</button>' : ''}</div>
    </div>
    <div class="card"><h3>رندرها</h3>
      ${!rs.length ? '<div class="dempty sm">هنوز رندری نیست.</div>' : rs.slice(0, 6).map((x, i) => `<div class="ad-out">${i === 0 && /\.(mp4|webm|mov|m4v)$/i.test(x.name) ? `<video controls preload="metadata" src="${aFile('ae', { rel: x.rel }, x.mtime)}"></video>` : ''}
        <div class="row" style="gap:8px"><b class="grow ltr" style="font-size:12.5px">${esc(x.name)}</b><span class="faint">${size(x.size)} · ${ago(x.mtime)}</span>
        <button class="tb" data-ae="reveal" data-rel="${esc(x.rel)}">${ic('folder')}</button></div></div>`).join('')}
      ${rs.length ? `<button class="btn teal" data-ae="topr" style="width:100%;margin-top:10px">${ic('film')} در پریمیر با رندر افتر بساز</button>` : ''}
    </div>
    ${jobsCard(rq, 'صف رندر', 'رندرها یکی‌یکی؛ لغو، پروسه‌ی aerender را می‌بندد.')}</div>`;
}

function aeConn() {
  const s = AU.ae.st, I = s.install || {}, p = s.panel, rep = AU.ae.report;
  return `<div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>نصب پنل «Trilomo Bridge» در افتر</h3>
      <p class="sub">یک پنل ScriptUI کوچک، با همان روش امن پنل استودیو لومو (فایل‌های فرمان در پوشه‌ی AppData). پنل لومو جداست و دست نمی‌خورد.</p>
      ${!s.win ? '<div class="dempty sm">نصب فقط روی ویندوز.</div>' : `<button class="btn pri" data-ae="install">${ic('ok')} نصب پنل افتر</button>`}
      ${rep ? `<div class="ad-rep">${rep.map(x => `<div>${esc(x)}</div>`).join('')}</div>` : ''}
      ${(I.ae || []).map(x => `<div class="feat"><span class="ad-ok ${x.ok ? 'on' : ''}">${x.ok ? '✓' : '•'}</span><div><b>After Effects ${esc(x.ver)}</b><p><code>${esc(x.dir)}</code></p></div></div>`).join('')}
      <div class="feat">${ic('gear')}<div><b>پس از نصب، پنل را در افترافکت باز کن</b><p>از <b>Window › TrilomoBridge.jsx</b> بازش کن. اگر در منو نیست، افترافکت را پس از ذخیرهٔ پروژه دوباره باز کن. در صورت خطای دسترسی به فایل، مجوز اسکریپت را از <b>Edit › Preferences › Scripting &amp; Expressions</b> بررسی کن.</p></div></div>
    </div>
    <div class="card"><h3>اتصال زنده</h3><p class="sub">پنل هر ۴۰۰ میلی‌ثانیه پوشه‌ی فرمان‌ها را نگاه می‌کند و ضربان می‌نویسد.</p>
      <div class="row ad-ver"><i class="dot ${p && p.alive ? 'on' : ''}"></i><b>Trilomo Bridge</b><span class="faint grow">${p ? (p.alive ? 'وصل' : 'آخرین ضربان ' + fa(Math.round(p.age)) + ' ثانیه پیش') + (p.project ? ' · ' + esc(p.project) : '') : 'هرگز وصل نشده'}</span></div>
      <div class="row ad-ver"><i class="dot ${s.mascot_panel === 'ok' ? 'on' : ''}"></i><b>استودیو لومو</b><span class="faint grow">${esc(panelTxt(s.mascot_panel) || '—')}</span></div>
      <div class="row ad-ver"><i class="dot ${s.aerender ? 'on' : ''}"></i><b>aerender</b><span class="faint grow">${s.aerender ? 'پیدا شد' : 'پیدا نشد'}</span></div>
      <div class="row" style="gap:8px;margin-top:12px"><button class="btn" data-ae="ping">${ic('pulse')} آزمایش اتصال</button></div>
    </div>
    ${jobsCard([...(s.jobs || []), ...(s.renders_q || [])].sort((x, y) => (y.t1 || y.t) - (x.t1 || x.t)), 'کارهای اخیر افتر', 'ساخت کامپ و رندرها.')}</div>`;
}

function aeCapRefresh() { const box = $('.ae-capbox > div:first-child'); if (box) box.innerHTML = aeCapPrev(); }
let aeSaveT = 0;
function aeSaveCfg(part) { Object.assign(AU.ae.st.cfg, part); aeCapRefresh(); clearTimeout(aeSaveT); const c = AU.ae.st.cfg; aeSaveT = setTimeout(() => api('/api/ae/do', { act: 'cfg', cfg: { font: c.font, size: c.size, color: c.color, stroke: c.stroke, stroke_px: c.stroke_px, pos: c.pos } }), 500); }

document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-ae]');
  if (!b || !b.closest('#pg-ae')) return;
  ev.preventDefault();
  const k = b.dataset.ae, s = AU.ae.st;
  switch (k) {
    case 'goconn': go('motion', 2); break;
    case 'gorender': go('motion', 1); break;
    case 'move': await aDo('ae', { act: 'move', key: b.dataset.key, move: b.dataset.v }); s.moves_map[b.dataset.key] = b.dataset.v; const l = $('#pg-ae [data-live]'); if (l) l.innerHTML = aeShotsLive(); break;
    case 'moves': s.cfg.moves = b.dataset.v; await aDo('ae', { act: 'cfg', cfg: { moves: b.dataset.v } }); $('#pg-ae').dataset.sub = ''; aDraw('ae'); break;
    case 'sw': { const key = b.dataset.k; s.cfg[key] = !s.cfg[key]; b.classList.toggle('on', s.cfg[key]); await aDo('ae', { act: 'cfg', cfg: { [key]: s.cfg[key] } }); if (key === 'parallax') { const l2 = $('#pg-ae [data-live]'); if (l2) l2.innerHTML = aeShotsLive(); } break; }
    case 'color': $$(`[data-ae=color][data-k=${b.dataset.k}]`).forEach(x => x.classList.toggle('on', x === b)); { const i = $(`[data-ae-color=${b.dataset.k}]`); if (i) i.value = b.dataset.v; } aeSaveCfg({ [b.dataset.k]: b.dataset.v }); break;
    case 'build': {
      const c = s.cfg;
      aDo('ae', { act: 'build', moves: c.moves, parallax: c.parallax, captions: c.captions, voice: c.voice, font: c.font, size: c.size, color: c.color, stroke: c.stroke, stroke_px: c.stroke_px, pos: c.pos }, 'کامپ در افتر ساخته می‌شود…');
      break;
    }
    case 'open': aDo('ae', { act: 'open' }, 'باز کردن در افتر…'); break;
    case 'render': { const om = $('#aeOm').value.trim(); if (om !== s.cfg.template) await api('/api/ae/do', { act: 'cfg', cfg: { om_template: om } }); aDo('ae', { act: 'render' }, 'رندر پس‌زمینه شروع شد…'); break; }
    case 'cancel': aDo('ae', { act: 'cancel' }, 'لغو شد'); break;
    case 'ping': aDo('ae', { act: 'ping' }, 'آزمایش اتصال…'); break;
    case 'reveal': api('/api/open', { what: 'reveal', id: aPid('ae'), p: b.dataset.rel }); break;
    case 'topr': await api('/api/pr/do', { act: 'cfg', cfg: { visuals: 'ae' } }); go('edit', 1); break;
    case 'install': {
      b.disabled = true; toast('در حال نصب… اگر ویندوز اجازه‌ی مدیر خواست، تأیید کن', 5000);
      const r = await api('/api/ae/do', { act: 'install', what: 'ae' });
      b.disabled = false; AU.ae.report = (r && r.report) || [(r && r.msg) || 'نشد']; aLoad('ae'); break;
    }
  }
});
document.addEventListener('input', ev => {
  const t = ev.target;
  if (!t.closest || !t.closest('#pg-ae')) return;
  if (t.id === 'aeStroke') { $('#aeStrokeV').textContent = fa(t.value) + 'px'; aeSaveCfg({ stroke_px: +t.value }); }
  if (t.id === 'aeSize') { $('#aeSizeV').textContent = +t.value ? fa(t.value) : 'خودکار'; aeSaveCfg({ size: +t.value }); }
  if (t.id === 'aePos') { $('#aePosV').textContent = +t.value ? fa(Math.round(t.value * 100)) + '٪' : 'خودکار'; aeSaveCfg({ pos: +t.value }); }
  if (t.id === 'aeFont') aeSaveCfg({ font: t.value.trim() || 'Impact' });
  const ck = t.dataset && t.dataset.aeColor;
  if (ck) { $$(`[data-ae=color][data-k=${ck}]`).forEach(x => x.classList.toggle('on', x.dataset.v === t.value.toUpperCase())); aeSaveCfg({ [ck]: t.value.toUpperCase() }); }
});
