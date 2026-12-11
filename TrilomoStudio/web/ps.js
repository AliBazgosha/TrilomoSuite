/* Trilomo Studio – phase 3: live Photoshop (shots ⇄ Photoshop, Select Subject, your actions, thumbnail, live re-export) */
'use strict';
const PSU = { st: null, sel: new Set(), sub: 'shots', flip: new Set(), seen: {}, thumbKey: '', t: 0, timer: 0, size: '16x9' };
const PS_COLORS = ['#FFFFFF', '#F2A33A', '#FF3B30', '#9B6BFF', '#1F7A8C', '#111111'];
const PS_FONTS = ['Impact', 'Arial-BoldMT', 'Montserrat-Black', 'BebasNeue-Regular', 'Anton-Regular'];
const psId = () => (PSU.st && PSU.st.pid) || '';
const pfile = (rel, src, t) => `/api/project/file?id=${encodeURIComponent(psId())}&p=${encodeURIComponent(rel)}&src=${src || ''}&t=${Math.round((t || 0) * 1000)}`;
const psOn = () => { const pg = $('#pg-ps'); return pg && pg.classList.contains('on'); };

async function psLoad(force) {
  const a = act();
  const r = await api('/api/ps/state' + (a ? '?id=' + encodeURIComponent(a.id) : ''));
  if (!r || !r.ok) return;
  // toast finished jobs once (also when the page is not open)
  for (const j of r.jobs || []) {
    const was = PSU.seen[j.id];
    if (was && was !== j.state && (j.state === 'ok' || j.state === 'err')) toast((j.state === 'ok' ? '✓ ' : '⚠️ ') + (j.msg || j.kind_fa), j.state === 'err' ? 6000 : 2600);
    PSU.seen[j.id] = j.state;
  }
  PSU.st = r;
  if (psOn()) psDraw();
}

async function psDo(body, say) {
  const r = await api('/api/ps/do', Object.assign({ id: psId() }, body));
  if (!r || !r.ok) { toast('⚠️ ' + ((r && r.msg) || 'نشد'), 5000); return r; }
  if (say) toast(say);
  for (const j of (r.jobs || (r.job ? [r.job] : []))) PSU.seen[j.id] = j.state;
  setTimeout(psLoad, 350);
  return r;
}

/* ------------------------------------------------------------------ page */
PAGES.ps = (pg, t) => {
  PSU.sub = (t && t.sub) || 'shots';
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  psLoad();
  clearInterval(PSU.timer);
  PSU.timer = setInterval(() => { if (psOn()) psLoad(); else if (PSU.st && PSU.st.busy) psLoad(); }, 2000);
};

function psStatus() {
  const s = PSU.st, a = S.st && S.st.adobe;
  let state, cls, btn = '';
  if (!s.avail) { state = 'اتصال فتوشاپ فقط روی ویندوز کار می‌کند'; cls = ''; }
  else if (s.running) { state = s.version ? `وصل است · نسخه‌ی ${esc(s.version)}` : 'باز است · در حال وصل شدن…'; cls = 'ok'; }
  else if ((s.installed || []).length) { state = 'بسته است — با اولین دستور خودش باز می‌شود'; cls = ''; btn = `<button class="btn sm" data-ps="launch">${ic('play')} باز کردن فتوشاپ</button>`; }
  else { state = 'فتوشاپ پیدا نشد'; cls = 'bad'; }
  const last = (s.jobs || [])[0];
  const busy = s.busy ? `<span class="pill warn"><span class="spinner sm"></span> ${fa(s.busy)} کار در صف</span><button class="btn sm ghost" data-ps="cancel">لغو صف</button>` :
    last ? `<span class="faint psl-last" title="${esc(last.msg)}">${last.state === 'err' ? '⚠️' : '✓'} ${esc(last.msg || last.kind_fa)} · ${ago(last.t1 || last.t)}</span>` : '';
  return `<div class="ps-bar card">
    <div class="ps-logo">Ps</div>
    <div class="ps-bt"><b>Photoshop ${esc((s.installed || []).slice(-1)[0] || '')}${s.mock ? ' <span class="pill warn">شبیه‌ساز</span>' : ''}</b>
      <span class="row" style="gap:6px"><i class="dot ${cls === 'ok' ? 'on' : cls === 'bad' ? 'bad' : ''}"></i><small>${state}</small></span></div>
    ${btn}<span class="grow"></span>${busy}
    <label class="ps-auto" title="هر بار در فتوشاپ Ctrl+S بزنی، PNG شات (و JPG تامبنیل) خودش دوباره ساخته می‌شود"><div class="switch ${s.cfg.auto_export ? 'on' : ''}" data-ps="auto"></div><span>به‌روزرسانی زنده بعد از هر Save</span></label>
  </div>`;
}

function psDraw() {
  const pg = $('#pg-ps'), s = PSU.st;
  if (!pg || !s) return;
  const keepScroll = pg.scrollTop;
  if (!s.pid && PSU.sub !== 'conn') {
    pg.innerHTML = psStatus() + `<div class="card proj-cta" style="margin-top:14px"><div class="pc-ic">${ic('folder')}</div><div class="grow"><h3>اول یک پروژه را فعال کن</h3>
      <p class="sub" style="margin:0">شات‌ها از استوری‌بورد همان پروژه (و اپیزود وصل‌شده‌ی هسته‌ی محتوا) خوانده می‌شوند و PSDها در پوشه‌ی <code class="ltr">05_photoshop</code> همان پروژه ذخیره می‌شوند.</p></div>
      <button class="btn pri" data-go="projects">${ic('arrow')} پروژه‌ها</button></div>`;
    return;
  }
  const body = PSU.sub === 'thumb' ? psThumb() : PSU.sub === 'conn' ? psConn() : psShots();
  // keep focus/typing in the thumbnail form: only redraw the parts that change
  if (PSU.sub === 'thumb' && $('#psThumbForm') && pg.dataset.sub === 'thumb') {
    const bar = $('.ps-bar', pg); bar.outerHTML = psStatus();
    $('#psThumbPrev').innerHTML = psThumbPrev();
    return;
  }
  pg.dataset.sub = PSU.sub;
  pg.innerHTML = psStatus() + body;
  pg.scrollTop = keepScroll;
}

/* ---- shots */
function psShots() {
  const s = PSU.st, items = s.shots || [];
  for (const k of [...PSU.sel]) if (!items.some(x => x.key === k)) PSU.sel.delete(k);
  if (!items.length) return `<div class="card dempty" style="margin-top:14px">${ic('image')}<p><b>هنوز شاتی برای این پروژه نیست.</b><br>
    تصویرها را در «استوری‌بورد و تصویر» بساز (روبات Flow یا Atelier)، یا فایل‌ها را روی پنجره بکش تا در <code class="ltr">04_storyboard/shots</code> بنشینند.</p>
    <button class="btn" data-go="board">${ic('arrow')} استوری‌بورد</button></div>`;
  const n = PSU.sel.size, sets = s.actions || [];
  const actOpts = sets.map(g => `<optgroup label="${esc(g.set)}">${g.actions.map(x => `<option value="${esc(g.set)}|${esc(x)}">${esc(x)}</option>`).join('')}</optgroup>`).join('');
  const done = items.filter(x => x.psd).length;
  return `<div class="ps-tools card">
      <button class="btn sm ghost" data-ps="selall">${n === items.length ? 'هیچ‌کدام' : 'انتخاب همه'}</button>
      <span class="faint" style="font-size:12px">${n ? fa(n) + ' شات انتخاب شده' : fa(items.length) + ' شات · ' + fa(done) + ' در فتوشاپ'}</span>
      <span class="grow"></span>
      <label class="ps-ck"><input type="checkbox" id="psPlate" ${localStorage.getItem('trilomo-ps-plate') === '1' ? 'checked' : ''}> پس‌زمینه‌ی تمیز (برای پارالاکس)</label>
      <label class="ps-ck"><input type="checkbox" id="psRemove" ${localStorage.getItem('trilomo-ps-remove') === '1' ? 'checked' : ''}> پس‌زمینه را پنهان کن</label>
      <button class="btn sm" data-ps="cutout" ${n ? '' : 'disabled'} title="Select Subject روی هر شات انتخاب‌شده؛ لایه‌ی Subject با ماسک، بدون خراب کردن اصل">✂️ جدا کردن سوژه</button>
      <span class="ps-actpick"><select class="inp sm" id="psAct" ${sets.length ? '' : 'disabled'}>${sets.length ? actOpts : '<option>— اکشن‌ها خوانده نشده —</option>'}</select>
        <button class="tb" data-ps="actions" title="خواندن اکشن‌های فتوشاپ">${ic('refresh')}</button>
        <button class="btn sm" data-ps="action" ${n && sets.length ? '' : 'disabled'}>🎬 اجرا</button></span>
      ${s.mv ? `<button class="btn sm teal" data-ps="send" ${n ? '' : 'disabled'} title="PNG فتوشاپ به استوری‌بورد هسته‌ی محتوا می‌رود؛ راف‌کات همان را برمی‌دارد">📤 به استوری‌بورد</button>` : ''}
      <button class="tb" data-ps="folder" title="باز کردن پوشه‌ی 05_photoshop">${ic('folder')}</button>
    </div>
    <div class="ps-grid">${items.map(psCard).join('')}</div>`;
}

function psCard(x) {
  const on = PSU.sel.has(x.key), flip = PSU.flip.has(x.key);
  const hasPs = !!x.png, showSrc = !hasPs || flip;
  const img = showSrc ? (x.src ? pfile(x.src.rel, x.src.src, x.src.mtime) : '') : pfile('05_photoshop/' + x.key + '.png', '', x.png);
  const srcFa = !x.src ? 'فقط PSD' : x.src.kind === 'flow' ? 'روبات Flow' : x.src.kind === 'mv' ? 'هسته‌ی محتوا' : 'استوری‌بورد';
  const busy = (x.busy || []).length;
  const st = busy ? `<span class="pill warn"><span class="spinner sm"></span> ${esc(x.busy.map(k => ({ open: 'باز کردن', cutout: 'سوژه', action: 'اکشن', export: 'خروجی', send: 'ارسال' }[k] || k)).join('، '))}</span>` :
    x.stale ? '<span class="pill warn" title="PSD بعد از آخرین PNG ذخیره شده">⚠️ PNG قدیمی</span>' :
    x.psd ? '<span class="pill ok">🎨 PSD</span>' : '<span class="pill">فقط منبع</span>';
  const cuts = [x.subject && ['_subject', 'سوژه'], x.plate && ['_plate', 'پس‌زمینه‌ی تمیز']].filter(Boolean);
  return `<div class="ps-card${on ? ' on' : ''}${busy ? ' busy' : ''}" data-key="${esc(x.key)}">
    <div class="ps-img" data-ps="toggle" data-key="${esc(x.key)}">
      ${img ? `<img src="${img}" loading="lazy" alt="">` : `<div class="ps-noimg">🎨</div>`}
      <span class="ps-lab">${esc(fa(x.label))}</span>
      <span class="ps-sel">${on ? '✓' : ''}</span>
      ${hasPs && x.src ? `<button class="ps-flip" data-ps="flip" data-key="${esc(x.key)}" title="مقایسه با تصویر اصلی">${flip ? 'اصلی' : 'فتوشاپ'} ⇄</button>` : ''}
    </div>
    <div class="ps-meta"><div class="row" style="gap:6px">${st}<span class="faint" style="font-size:11px">${srcFa}</span><span class="grow"></span>
      ${x.mv_sent ? '<span class="pill ok" title="همین نسخه در استوری‌بورد هسته‌ی محتوا است">📤 ✓</span>' : ''}</div>
      ${cuts.length ? `<div class="ps-cuts">${cuts.map(([sfx, t]) => `<img class="chk" title="${t}" src="${pfile('05_photoshop/cutouts/' + x.key + sfx + '.png', '', sfx === '_subject' ? x.subject : x.plate)}" alt="">`).join('')}<span class="faint" style="font-size:10.5px">کات‌اوت‌ها آماده‌ی افتر</span></div>` : ''}
      <div class="row ps-acts">
        <button class="btn sm grow" data-ps="open" data-key="${esc(x.key)}">${ic('brush')} ${x.psd ? 'ادامه در فتوشاپ' : 'باز کن در فتوشاپ'}</button>
        <button class="tb" data-ps="cut1" data-key="${esc(x.key)}" title="جدا کردن سوژه">✂️</button>
        ${PSU.st.mv ? `<button class="tb" data-ps="send1" data-key="${esc(x.key)}" title="به استوری‌بورد هسته‌ی محتوا" ${x.png ? '' : 'disabled'}>📤</button>` : ''}
        ${x.psd ? `<button class="tb" data-ps="export1" data-key="${esc(x.key)}" title="PNG را همین حالا دوباره بساز">${ic('refresh')}</button>` : ''}
      </div></div></div>`;
}

/* ---- thumbnail */
function psThumbPrev() {
  const th = (PSU.st.thumbs || []).slice().sort((a, b) => b.mtime - a.mtime);
  if (!th.length) return `<div class="ps-tframe empty"><div>${ic('image')}<p>هنوز تامبنیلی ساخته نشده.<br><span class="faint">بعد از ساختن، هر Save در فتوشاپ این‌جا را به‌روز می‌کند.</span></p></div></div>`;
  return th.map(t => `<div class="ps-tframe${/9x16/.test(t.name) ? ' v' : ''}"><img src="${pfile(t.rel, '', t.mtime)}" alt=""><div class="ps-tcap"><b>${esc(t.name)}</b><span class="faint">${ago(t.mtime)}</span>
    <span class="grow"></span><button class="btn sm ghost" data-ps="reveal" data-rel="${esc(t.rel)}">${ic('folder')} نشان بده</button></div></div>`).join('');
}

function psThumb() {
  const s = PSU.st, c = s.cfg, items = (s.shots || []).filter(x => x.src || x.png);
  const a = act();
  if (!PSU.thumbKey && items.length) PSU.thumbKey = (items.find(x => x.png) || items[0]).key;
  const words = ((a && a.title) || '').split(/\s+/).filter(w => w.length > 2).slice(0, 6);
  const colorRow = (k, val) => `<div class="ps-sw">${PS_COLORS.map(h => `<button class="ps-c${val.toUpperCase() === h ? ' on' : ''}" style="background:${h}" data-ps="color" data-k="${k}" data-v="${h}" title="${h}"></button>`).join('')}
    <input type="color" value="${esc(val)}" data-ps-color="${k}" title="رنگ دلخواه"></div>`;
  return `<div class="pgrid grid" style="margin-top:14px">
    <div class="card"><h3>پیش‌نمایش</h3><p class="sub">PSD و JPG در <code class="ltr">10_export</code> پروژه ذخیره می‌شود. بعد از ساختن، در فتوشاپ هر چیزی را تغییر بده و Save کن؛ JPG خودش به‌روز می‌شود.</p>
      <div id="psThumbPrev">${psThumbPrev()}</div></div>
    <div class="card" id="psThumbForm"><h3>🖼️ ساخت تامبنیل در فتوشاپ</h3><p class="sub">یک کلمه‌ی بولد و درشت (سبک Pinicore) روی بهترین شات.</p>
      <div class="field"><label>متن</label><input class="inp" id="psTText" maxlength="40" placeholder="مثلاً: WHY?" value="${esc(PSU.ttext || '')}">
        ${words.length ? `<div class="chips" style="margin-top:6px">${words.map(w => `<button class="chip" data-ps="word" data-v="${esc(w)}">${esc(w)}</button>`).join('')}</div>` : ''}</div>
      <div class="field"><label>اندازه</label><div class="chips"><button class="chip${PSU.size === '16x9' ? ' on' : ''}" data-ps="size" data-v="16x9">۱۶:۹ · ۱۲۸۰×۷۲۰ (ویدیو بلند)</button>
        <button class="chip${PSU.size === '9x16' ? ' on' : ''}" data-ps="size" data-v="9x16">۹:۱۶ · ۱۰۸۰×۱۹۲۰ (Shorts)</button></div></div>
      <div class="field"><label>تصویر</label>${items.length ? `<div class="ps-strip">${items.map(x => `<button class="ps-sh${PSU.thumbKey === x.key ? ' on' : ''}" data-ps="tkey" data-key="${esc(x.key)}" title="${esc(x.label)}">
        <img src="${x.png ? pfile('05_photoshop/' + x.key + '.png', '', x.png) : pfile(x.src.rel, x.src.src, x.src.mtime)}" alt=""><i>${esc(fa(x.label.replace('شات ', '')))}</i></button>`).join('')}</div>` : '<span class="faint">بدون تصویر (پس‌زمینه‌ی مشکی)</span>'}
        <span class="hint">اگر شات نسخه‌ی فتوشاپ داشته باشد، همان استفاده می‌شود.</span></div>
      <div class="g2 grid" style="gap:10px">
        <div class="field"><label>رنگ متن</label>${colorRow('color', c.color)}</div>
        <div class="field"><label>دور خط (Stroke)</label>${colorRow('stroke', c.stroke)}
          <div class="row" style="gap:8px"><input type="range" min="0" max="30" value="${c.stroke_px}" id="psTStroke" style="flex:1"><span class="faint" id="psTStrokeV" style="font-size:11.5px;width:38px">${fa(c.stroke_px)}px</span></div></div></div>
      <div class="field"><label>فونت (نام PostScript)</label><input class="inp ltr-in" id="psTFont" value="${esc(c.font)}" list="psFonts">
        <datalist id="psFonts">${PS_FONTS.map(f => `<option value="${f}">`).join('')}</datalist><span class="hint">اگر فونت روی سیستمت نباشد، فتوشاپ Arial می‌گذارد.</span></div>
      <div class="field"><label>قالب PSD (اختیاری)</label>
        <div class="row" style="gap:6px">${c.template ? `<code class="path grow" title="${esc(c.template)}">${esc(c.template)}</code>` : '<span class="faint grow" style="font-size:12px">بدون قالب: از صفر ساخته می‌شود</span>'}
        <button class="btn sm" data-ps="tpl">انتخاب…</button>${c.template ? '<button class="btn sm ghost" data-ps="notpl">حذف</button>' : ''}</div>
        ${c.template && !c.template_ok ? '<span class="hint" style="color:var(--red)">فایل قالب پیدا نشد</span>' : ''}
        <span class="hint">در قالب، لایه‌ی متن به نام <b>TITLE</b> و اسمارت‌آبجکت به نام <b>IMAGE</b> عوض می‌شوند؛ خود فایل قالب دست نمی‌خورد.</span></div>
      <button class="btn pri" data-ps="thumb" style="width:100%;height:42px">${ic('brush')} بساز در فتوشاپ</button>
    </div></div>`;
}

/* ---- connection & actions */
function psConn() {
  const s = PSU.st, sets = s.actions || [], jobs = s.jobs || [];
  return `<div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>اتصال</h3><p class="sub">بدون پلاگین: Trilomo از راه COM ویندوز یک اسکریپت کوچک را داخل همان فتوشاپ باز اجرا می‌کند. هیچ تنظیمی از فتوشاپ دائمی عوض نمی‌شود.</p>
      <div class="row" style="gap:8px;margin-bottom:12px"><button class="btn" data-ps="ping">${ic('pulse')} آزمایش اتصال</button>${s.version ? `<span class="pill ok">نسخه ${esc(s.version)}</span>` : ''}
        ${s.docs != null ? `<span class="pill">${fa(s.docs)} سند باز</span>` : ''}${s.active_doc ? `<span class="pill" title="سند فعال">${esc(s.active_doc)}</span>` : ''}</div>
      <div class="feat">${ic('spark')}<div><b>اگر وصل نشد</b><p>یک بار فتوشاپ را دستی باز کن و صبر کن کامل بالا بیاید. اگر پنجره‌ای (مثلاً «ذخیره کنم؟») در فتوشاپ باز است، اول آن را ببند؛ فتوشاپ تا وقتی دیالوگ باز است به هیچ برنامه‌ای جواب نمی‌دهد.</p></div></div>
      <div class="feat">${ic('folder')}<div><b>کجا ذخیره می‌شود</b><p>هر شات: <code>05_photoshop/shot_XX.psd</code> و PNG کنارش. سوژه و پس‌زمینه‌ی تمیز: <code>05_photoshop/cutouts</code>. تامبنیل: <code>10_export</code>. فایل اصلی (Flow، هسته‌ی محتوا) هرگز تغییر نمی‌کند.</p></div></div>
      <div class="feat">${ic('refresh')}<div><b>دیدن زنده</b><p>با روشن بودن «به‌روزرسانی زنده»، هر Save در فتوشاپ PNG را دوباره می‌سازد. اگر فتوشاپ بسته باشد، تصویر از داخل خود PSD خوانده می‌شود.</p></div></div>
    </div>
    <div class="card"><div class="row"><h3 class="grow">اکشن‌های فتوشاپ</h3><button class="btn sm" data-ps="actions">${ic('refresh')} خواندن</button></div>
      <p class="sub">همه‌ی اکشن‌های پنل Actions. روی سند فعال فتوشاپ، یا از صفحه‌ی «شات‌ها» روی چند شات با هم.</p>
      ${!sets.length ? `<div class="dempty sm">${s.running ? 'روی «خواندن» بزن.' : 'فتوشاپ باز نیست.'}</div>` :
        `<div class="ps-acts-list">${sets.map(g => `<div class="ps-aset"><b>📁 ${esc(g.set)}</b>${g.actions.map(x => `<div class="ps-arow"><span class="grow">${esc(x)}</span>
          <button class="btn sm ghost" data-ps="runact" data-set="${esc(g.set)}" data-act="${esc(x)}">${ic('play')} روی سند فعال</button></div>`).join('')}</div>`).join('')}</div>`}
    </div>
    <div class="card" style="grid-column:1/-1"><h3>کارهای اخیر</h3><p class="sub">صف کارهای فتوشاپ؛ کارها یکی‌یکی انجام می‌شوند.</p>
      ${!jobs.length ? '<div class="dempty sm">هنوز کاری انجام نشده.</div>' : `<div class="hist">${jobs.map(j => `<div class="row" style="gap:8px"><span>${{ ok: '✅', err: '⚠️', run: '⏳', queued: '🕓', cancel: '⏹' }[j.state] || ''}</span>
        <b style="font-size:12.3px">${esc(j.kind_fa)}${j.label ? ' · ' + esc(fa(j.label)) : ''}</b><span class="muted grow" style="font-size:12px">${esc(j.msg || '')}</span><span class="faint">${ago(j.t1 || j.t)}</span></div>`).join('')}</div>`}
    </div></div>`;
}

/* ------------------------------------------------------------------ events */
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-ps]');
  if (!b || !b.closest('#pg-ps')) return;
  const k = b.dataset.ps, key = b.dataset.key;
  const sel = () => [...PSU.sel];
  const cutOpts = () => ({ plate: $('#psPlate') && $('#psPlate').checked, remove: $('#psRemove') && $('#psRemove').checked });
  switch (k) {
    case 'toggle': PSU.sel.has(key) ? PSU.sel.delete(key) : PSU.sel.add(key); psDraw(); break;
    case 'flip': ev.stopPropagation(); PSU.flip.has(key) ? PSU.flip.delete(key) : PSU.flip.add(key); psDraw(); break;
    case 'selall': { const all = (PSU.st.shots || []).map(x => x.key); if (PSU.sel.size === all.length) PSU.sel.clear(); else all.forEach(x => PSU.sel.add(x)); psDraw(); break; }
    case 'launch': psDo({ act: 'launch' }, 'فتوشاپ در حال باز شدن…'); break;
    case 'cancel': psDo({ act: 'cancel' }, 'صف لغو شد'); break;
    case 'auto': { const on = !b.classList.contains('on'); b.classList.toggle('on', on); await psDo({ act: 'cfg', cfg: { auto_export: on } }, on ? 'به‌روزرسانی زنده روشن شد' : 'به‌روزرسانی زنده خاموش شد'); break; }
    case 'open': psDo({ act: 'open', key }, 'در فتوشاپ باز می‌شود…'); break;
    case 'cut1': psDo(Object.assign({ act: 'cutout', keys: [key] }, cutOpts()), 'Select Subject…'); break;
    case 'cutout': psDo(Object.assign({ act: 'cutout', keys: sel() }, cutOpts()), `جدا کردن سوژه‌ی ${fa(PSU.sel.size)} شات…`); break;
    case 'export1': psDo({ act: 'export', keys: [key] }, 'PNG تازه…'); break;
    case 'send1': psDo({ act: 'send', keys: [key] }); break;
    case 'send': psDo({ act: 'send', keys: sel() }, `${fa(PSU.sel.size)} شات به استوری‌بورد هسته‌ی محتوا…`); break;
    case 'actions': psDo({ act: 'actions' }, 'خواندن اکشن‌ها…'); break;
    case 'action': { const v = ($('#psAct') || {}).value || ''; const [set, a] = v.split('|'); if (a) psDo({ act: 'action', keys: sel(), set, action: a }, `اکشن «${a}» روی ${fa(PSU.sel.size)} شات…`); break; }
    case 'runact': psDo({ act: 'action', set: b.dataset.set, action: b.dataset.act }, `اکشن «${b.dataset.act}»…`); break;
    case 'ping': psDo({ act: 'ping' }, 'آزمایش اتصال…'); break;
    case 'folder': api('/api/open', { what: 'project', id: psId(), sub: '05_photoshop' }); break;
    case 'reveal': api('/api/open', { what: 'reveal', id: psId(), p: b.dataset.rel }); break;
    case 'word': $('#psTText').value = b.dataset.v.toUpperCase(); PSU.ttext = $('#psTText').value; break;
    case 'size': PSU.size = b.dataset.v; $$('[data-ps=size]').forEach(x => x.classList.toggle('on', x === b)); break;
    case 'tkey': PSU.thumbKey = key; $$('[data-ps=tkey]').forEach(x => x.classList.toggle('on', x === b)); break;
    case 'color': {
      PSU.st.cfg[b.dataset.k] = b.dataset.v;
      $$(`[data-ps=color][data-k=${b.dataset.k}]`).forEach(x => x.classList.toggle('on', x === b));
      const inp = $(`[data-ps-color=${b.dataset.k}]`); if (inp) inp.value = b.dataset.v.length === 7 ? b.dataset.v : inp.value; break;
    }
    case 'tpl': {
      const r = await api('/api/pick_file', { title: 'قالب تامبنیل (PSD)' });
      if (r && r.ok && r.path) { await psDo({ act: 'cfg', cfg: { template: r.path } }, 'قالب انتخاب شد'); PSU.st.cfg.template = r.path; PSU.st.cfg.template_ok = true; $('#pg-ps').dataset.sub = ''; psDraw(); }
      else if (r && r.err === 'nowindow') toast('انتخاب فایل فقط داخل پنجره‌ی Trilomo کار می‌کند', 4000);
      break;
    }
    case 'notpl': await psDo({ act: 'cfg', cfg: { template: '' } }); PSU.st.cfg.template = ''; $('#pg-ps').dataset.sub = ''; psDraw(); break;
    case 'thumb': {
      const text = $('#psTText').value.trim(); PSU.ttext = text;
      const c = PSU.st.cfg;
      psDo({ act: 'thumb', key: PSU.thumbKey, text, size: PSU.size, font: $('#psTFont').value.trim(), color: c.color, stroke: c.stroke,
        stroke_px: +$('#psTStroke').value }, 'تامبنیل در فتوشاپ ساخته می‌شود…');
      break;
    }
  }
});
document.addEventListener('input', ev => {
  if (ev.target.id === 'psTStroke') $('#psTStrokeV').textContent = fa(ev.target.value) + 'px';
  if (ev.target.id === 'psTText') PSU.ttext = ev.target.value;
  const ck = ev.target.dataset && ev.target.dataset.psColor;
  if (ck) { PSU.st.cfg[ck] = ev.target.value.toUpperCase(); $$(`[data-ps=color][data-k=${ck}]`).forEach(x => x.classList.toggle('on', x.dataset.v === PSU.st.cfg[ck])); }
});
document.addEventListener('change', ev => {
  if (ev.target.id === 'psPlate' || ev.target.id === 'psRemove') localStorage.setItem(ev.target.id === 'psPlate' ? 'trilomo-ps-plate' : 'trilomo-ps-remove', ev.target.checked ? '1' : '0');
});
