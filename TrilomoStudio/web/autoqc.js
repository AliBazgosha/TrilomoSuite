/* Trilomo Studio – phase 6: ⚡ autopilot with stations + quality control + publish pack */
'use strict';
const AQ = { st: null, timer: 0, qc: null, qcTimer: 0, pid: '' };
const AQ_GO = { script: ['script', 0], voice: ['voice', 0], board: ['board', 0], analyze: ['edit', 0], direct: ['edit', 0], edit: ['edit', 0], lumo: ['edit', 0],
  mascot: ['mascot', 0], preview: ['edit', 0], final: ['edit', 0], export: ['export', 0], qc: ['qc', 0], pack: ['qc', 1], music: ['edit', 4], policy: ['qc', 3], settings: ['settings', 0], health: ['health', 0] };
const AQ_IC = { script: 'pen', voice: 'mic', board: 'image', analyze: 'pulse', direct: 'spark', lumo: 'lumo', preview: 'play', final: 'rocket', qc: 'check', pack: 'copy', music: 'music', policy: 'shield' };
const AQ_D = {
  script: 'اسکریپت وصل‌شده از Script Lab. در حالت تمام‌خودکار نویسنده‌ی داخلی خودش می‌نویسد (با فکت‌چک).',
  voice: 'رندر کل اپیزود با VoiceStudio / VoxCPM2، راوی و لومو با صدای خودت.',
  board: 'اگر استوری‌بورد نیست خودش ساخته می‌شود؛ بعد تصویر هر شات با روبات (Flow / Gemini) یا تصویرهای خودت.',
  analyze: 'Whisper زمان هر کلمه را درمی‌آورد و راف‌کات هسته ساخته می‌شود.',
  direct: 'کارگردان: کات روی جمله‌ها، حرکت دوربین، ترنزیشن، رنگ، میم، افکت، لومو، کپشن.',
  music: 'آهنگ‌های YouTube Audio Library هم‌خوان با حال‌وهوای هر بخش داستان، با مرز روی مکث راوی و انتقال بدون برخورد (کلید و تمپو).',
  policy: 'بررسی با قوانین درآمدزایی یوتیوب: قالبی/تکراری، موضوع حساس، محتوای آزارنده یا بازاستفاده، برچسب AI، موسیقی و متادیتا.',
  lumo: 'لیپ‌سینک و بازی لومو با استودیو لومو، بدون باز کردن افتر.',
  preview: 'رندر سریع برای دیدن نتیجه.',
  final: 'خروجی ۱۰۸۰×۱۹۲۰ با ‎-14 LUFS دقیق در 10_export.',
  qc: 'طول، ریتم، بلندی صدا، فریم سیاه، مجوزها، YPP.',
  pack: 'عنوان، توضیحات، تگ، کامنت پین‌شده و Credits. (آپلود را خودت انجام می‌دهی)',
};
const aqOn = id => { const p = $('#pg-' + id); return p && p.classList.contains('on'); };

/* ================================================================ ⚡ autopilot */
PAGES.auto = async pg => {
  const a = act();
  if (!a) {
    pg.innerHTML = `<div id="aqMain">${aqNoProj('مسیر خودکار با ایستگاه برای یک پروژه اجرا می‌شود. برای یک ویدیوی تازه از صفر، کارت «ویدیوی تمام‌خودکار» پایین را پر کن؛ پروژه خودش ساخته می‌شود.')}</div><div id="aqNew"></div>`;
    faNewDraw(); return;
  }
  if (!$('#aqMain', pg) || AQ.pid !== a.id) { pg.innerHTML = '<div id="aqMain"><div class="dempty"><div class="spinner"></div></div></div><div id="aqNew"></div>'; faNewDraw(); }
  AQ.pid = a.id;
  await aqLoad();
  clearInterval(AQ.timer);
  AQ.timer = setInterval(() => { if (aqOn('auto') || (AQ.st && AQ.st.running)) aqLoad(); }, 1500);
};
function aqNoProj(t) {
  return `<div class="card proj-cta" style="margin-top:14px"><div class="pc-ic">${ic('folder')}</div><div class="grow"><h3>اول یک پروژه را فعال کن</h3><p class="sub" style="margin:0">${t}</p></div>
    <button class="btn pri" data-go="projects">${ic('arrow')} پروژه‌ها</button></div>`;
}
async function aqLoad() {
  const r = await api('/api/auto?id=' + encodeURIComponent(AQ.pid)).catch(() => null);
  if (!r || !r.ok) return;
  const was = AQ.st;
  AQ.st = r;
  if (was) r.stations.forEach(s => {
    const a = was.st[s.k], b = r.st[s.k];
    if (a && b && a.s !== b.s) {
      if (b.s === 'wait') toast('⏸ ایستگاه «' + s.t + '»: نگاه کن و «ادامه» را بزن', 5000);
      if (b.s === 'need') toast('✋ ' + s.t + ': ' + b.msg, 7000);
      if (b.s === 'err') toast('⚠️ ' + s.t + ': ' + b.msg, 7000);
    }
  });
  if (was && was.running && !r.running && r.done_at && (!was.done_at || was.done_at !== r.done_at)) { toast('🏁 مسیر خودکار تا آخر رفت', 5000); window.celebrate && celebrate('big', 'مسیر خودکار تا آخر رفت', 'فایل نهایی و متن انتشار آماده‌اند', { t: 'برو به خروجی', go: 'export' }); }
  if (aqOn('auto')) aqDraw();
}
const AQ_MODES = [['auto', 'bolt', 'با ایستگاه'], ['step', 'route', 'قدم‌به‌قدم'], ['full', 'rocket', 'تمام‌خودکار']];
function faLive(r) {
  const cur = r.stations.find(s => ['run', 'hold'].includes(r.st[s.k].s));
  const n = r.stations.length;
  const steps = `<div class="fa-steps">${r.stations.map(s => { const x = r.st[s.k].s; return `<i class="${['done', 'skip'].includes(x) ? 'd' : x === 'run' ? 'c' : x === 'hold' ? 'h' : ''}" title="${esc(s.t)}"></i>`; }).join('')}</div>`;
  if (r.running && cur) {
    const x = r.st[cur.k], i = r.stations.indexOf(cur) + 1, hold = x.s === 'hold';
    return `<div class="fa-live${hold ? ' hold' : ''}"><div class="fa-anim"><i class="r1"></i><i class="r2"></i><div class="core">${ic(AQ_IC[cur.k] || 'bolt')}</div></div>
      <div><div class="row" style="gap:10px"><h3>مرحله‌ی ${fa(i)} از ${fa(n)}: ${esc(cur.t)}</h3>${hold ? '<span class="pill warn">منتظر؛ خودش دوباره امتحان می‌کند</span>' : '<span class="pill ok">در حال انجام</span>'}${r.mode === 'full' ? '<span class="pill">تمام‌خودکار</span>' : ''}</div>
      <p class="fa-msg">${esc(r.wait || x.msg || 'شروع')}${hold ? '' : '<span class="dots"></span>'}</p>
      <div class="fa-meta"><span>این مرحله: <b class="tnum" data-since="${x.t0 || x.t || 0}">${mmss(Date.now() / 1000 - (x.t0 || x.t || Date.now() / 1000))}</b></span><span>کل: <b class="tnum" data-since="${r.started || r.at || 0}">${mmss(Date.now() / 1000 - (r.started || r.at || Date.now() / 1000))}</b></span>${(r.queue || []).length ? `<span>${fa(r.queue.length)} ویدیوی دیگر در صف</span>` : ''}</div>${steps}</div></div>`;
  }
  const done = r.stations.every(s => ['done', 'skip'].includes(r.st[s.k].s));
  if (done && r.done_at) return `<div class="fa-live ok"><div class="fa-anim"><i class="r1"></i><i class="r2"></i><div class="core">${ic('flag')}</div></div>
      <div><h3>تمام شد: «${esc(r.title || '')}»</h3><p class="fa-msg">${r.warn ? '⚠ ' + esc(r.warn) : 'فایل نهایی، تامبنیل‌ها و متن انتشار در پوشه‌ی 10_export پروژه است. آپلود را خودت انجام بده.'}</p>
      <div class="row"><button class="btn sm pri" data-go="export">${ic('rocket')} خروجی</button><button class="btn sm" data-go="qc" data-tab="0">${ic('check')} کنترل کیفیت</button><button class="btn sm" data-go="qc" data-tab="1">${ic('copy')} متن انتشار</button><button class="btn sm ghost" data-go="edit">${ic('film')} تدوین</button></div>${steps}</div></div>`;
  return '';
}
function aqDraw() {
  const pg = $('#pg-auto'), r = AQ.st; if (!pg || !r) return;
  const main = $('#aqMain', pg); if (!main) return;
  const o = Object.assign({ ai: true, lumo: true, images: true, voice: true, cutout: false, jury: false, live: true }, r.opts || {});
  const n = r.stations.length, done = r.stations.filter(s => ['done', 'skip'].includes(r.st[s.k].s)).length;
  const cur = r.stations.find(s => ['run', 'wait', 'need', 'err'].includes(r.st[s.k].s));
  const stIc = s => ({ done: ic('ok'), skip: '⤼', run: '<span class="spinner" style="width:16px;height:16px"></span>', hold: ic('clock'), wait: '⏸', need: '✋', err: '!', todo: '' })[s] || '';
  const keepScroll = pg.scrollTop;
  main.innerHTML = faLive(r) + `
  <div class="aq-hero">
    <div class="aq-ring" style="--p:${Math.round(100 * done / n)}"><b>${fa(done)}/${fa(n)}</b><small>ایستگاه</small></div>
    <div class="grow">
      <h2>${r.mode === 'full' ? '🚀 تمام‌خودکار' : '⚡ مسیر خودکار'} ${r.running ? '<span class="pill ok">در حال اجرا</span>' : cur && r.st[cur.k].s === 'wait' ? '<span class="pill warn">منتظر تأیید تو</span>' : cur && r.st[cur.k].s === 'need' ? '<span class="pill warn">کار تو لازم است</span>' : done === n ? '<span class="pill ok">تمام شد</span>' : ''}</h2>
      <p class="muted" style="margin:2px 0 12px">${r.mode === 'full' ? 'از موضوع تا فایل نهایی و متن انتشار، بدون توقف: اسکریپت و استوری‌بورد را نویسنده‌ی داخلی می‌نویسد، موتورها خودشان روشن می‌شوند، اگر برنامه‌ای آماده نباشد صبر می‌کند و دوباره امتحان می‌کند، و ایراد کنترل کیفیت یک بار خودکار درست می‌شود. آپلود با خودت.' : 'از اسکریپت تا فایل نهایی و متن انتشار، همه داخل Trilomo. هر جا ایستگاه گذاشته باشی (یا حالت قدم‌به‌قدم باشد) می‌ایستد تا نگاه کنی. هر کاری از قبل انجام شده باشد دوباره انجام نمی‌شود.'}</p>
      <div class="row">
        ${r.running ? `<button class="btn" data-aq="stop">${ic('stop')} توقف</button>`
          : cur && r.st[cur.k].s === 'wait' ? `<button class="btn pri" data-aq="approve">${ic('ok')} تأیید و ادامه</button>`
          : `<button class="btn pri" data-aq="start">${ic(r.mode === 'full' ? 'rocket' : 'bolt')} ${done ? 'ادامه‌ی مسیر' : r.mode === 'full' ? 'شروع تمام‌خودکار' : 'شروع مسیر خودکار'}</button>`}
        <button class="btn ghost" data-aq="restart" ${r.running ? 'disabled' : ''} title="همه‌ی ایستگاه‌ها دوباره بررسی می‌شوند">${ic('refresh')} از اول</button>
        <span class="grow"></span>
        <button class="btn sm ghost" data-fanew="1" title="یک ویدیوی تازه از صفر، تمام‌خودکار">${ic('rocket')} ویدیوی تازه</button>
        <div class="seg" title="حالت این پروژه">${AQ_MODES.map(([m, i, l]) => `<button class="${(r.mode || 'auto') === m ? 'on' : ''}${m === 'full' ? ' full' : ''}" data-aqmode="${m}" ${r.running ? 'disabled' : ''}>${ic(i)} ${l}</button>`).join('')}</div>
        ${r.mode === 'auto' || !r.mode ? `<span class="faint" style="font-size:12px">ایستگاه‌ها: ${(r.checkpoints || []).map(c => ({ script: 'اسکریپت', voice: 'صدا', board: 'تصویر', edit: 'تدوین', export: 'خروجی' })[c] || c).join('، ') || 'هیچ'}</span><button class="btn sm ghost" data-go="projects">${ic('gear')}</button>` : ''}
      </div>
    </div>
  </div>
  <div class="aq-grid">
    <div class="aq-line">${r.stations.map((s, i) => {
      const x = r.st[s.k] || { s: 'todo', msg: '' };
      const go = AQ_GO[x.go || s.k];
      return `<div class="aq-st ${x.s}">
        <div class="aq-dot">${stIc(x.s) || fa(i + 1)}</div>
        <div class="aq-body">
          <div class="row" style="gap:8px"><span class="aq-ic">${ic(AQ_IC[s.k] || 'bolt')}</span><b>${esc(s.t)}</b>${s.cp && (r.mode || 'auto') === 'auto' && (r.checkpoints || []).includes(s.cp) ? '<span class="pill" title="این‌جا می‌ایستد">⏸ ایستگاه</span>' : ''}
            <span class="grow"></span>${x.t ? `<span class="faint" style="font-size:11px">${ago(x.t)}</span>` : ''}</div>
          <p class="aq-msg">${esc(x.msg || AQ_D[s.k] || '')}</p>
          ${['need', 'err', 'wait'].includes(x.s) || (!r.running && !['run', 'hold'].includes(x.s)) ? `<div class="row" style="gap:6px">
            ${x.s === 'wait' ? `<button class="btn sm pri" data-aq="approve">${ic('ok')} تأیید و ادامه</button>` : ''}
            ${x.s === 'need' || x.s === 'err' ? `<button class="btn sm teal" data-aq="start">${ic('refresh')} دوباره</button><button class="btn sm ghost" data-aq="skip" data-k="${s.k}">رد کن</button>` : ''}
            ${go ? `<button class="btn sm ghost" data-go="${go[0]}" data-tab="${go[1]}">${ic('arrow')} برو به ${esc(byId(go[0]).t)}</button>` : ''}
            ${!r.running && ['done', 'skip'].includes(x.s) ? `<button class="btn sm ghost" data-aq="from" data-k="${s.k}" title="این ایستگاه و بعدی‌ها دوباره">↻ از این‌جا دوباره</button>` : ''}
          </div>` : ''}
        </div></div>`;
    }).join('')}</div>
    <div class="aq-side">
      <div class="card"><h3>گزینه‌ها</h3><p class="sub">برای همین پروژه ذخیره می‌شود</p>
        ${[['ai', 'کارگردانی و متن با Gemini', 'بدون کلید، نسخه‌ی آفلاین با قانون‌های کانال'], ['voice', 'رندر خودکار صدا', 'وقتی VoiceStudio روشن است'], ['images', 'ساخت خودکار تصویرها', 'روبات Flow'],
          ['lumo', 'لومو در ویدیو', 'رندر با استودیو لومو'], ['cutout', 'کات‌اوت سوژه برای پارالاکس', 'کندتر'], ['live', 'لایه‌ها، ریگ و پس‌زمینه‌ی زنده', 'پلک، دهان، نفس و پس‌زمینه‌ی متحرک'], ['jury', 'داوری Gemini در QC', 'یک نگاه دوم به فریم‌ها'], ['iterate', 'آزمون و خطا تا بهترین نسخه', 'هوک، اسکریپت، عنوان و تدوین با پیش‌بینی؛ با سهمیه‌ی رایگان']].map(([k, l, h]) =>
          `<label class="aq-opt"><span class="switch ${(o[k] ?? (k === 'iterate')) ? 'on' : ''}" data-aqopt="${k}"></span><span><b>${l}</b><small>${h}</small></span></label>`).join('')}
      </div>
      <div class="card" style="margin-top:12px"><h3>گزارش</h3>
        <div class="aq-log">${(r.log || []).slice().reverse().slice(0, 30).map(([t, m]) => `<div><span class="faint">${new Date(t * 1000).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' })}</span> ${esc(m)}</div>`).join('') || '<span class="faint">هنوز اجرا نشده</span>'}</div>
      </div>
    </div>
  </div>`;
  pg.scrollTop = keepScroll;
}
document.addEventListener('click', async ev => {
  if (ev.target.closest('[data-fanew]')) { const n = $('#aqNew'); if (n) { n.scrollIntoView({ behavior: 'smooth', block: 'center' }); setTimeout(() => $('#faTopics') && $('#faTopics').focus(), 400); } return; }
  const md = ev.target.closest('[data-aqmode]');
  if (md && aqOn('auto')) {
    const r = await api('/api/auto/do', { id: AQ.pid, act: 'mode', mode: md.dataset.aqmode });
    toast(r && r.ok ? ({ auto: '⚡ با ایستگاه', step: '👣 قدم‌به‌قدم', full: '🚀 تمام‌خودکار: از موضوع تا فایل نهایی بدون توقف' })[md.dataset.aqmode] : '⚠️ ' + ((r && r.err) || 'نشد'), 4000);
    aqLoad(); poll(); return;
  }
  const b = ev.target.closest('[data-aq],[data-aqopt]'); if (!b || !aqOn('auto')) return;
  if (b.dataset.aqopt) {
    const k = b.dataset.aqopt, on = !b.classList.contains('on'); b.classList.toggle('on', on);
    await api('/api/auto/do', { id: AQ.pid, act: 'opts', opts: { [k]: on } }); poll(); return;
  }
  const a = b.dataset.aq; b.disabled = true;
  if (['start', 'restart', 'from', 'approve'].includes(a)) { b.innerHTML = '<span class="spinner" style="width:14px;height:14px"></span> در حال شروع…'; }
  let r;
  if (a === 'start') r = await api('/api/auto/do', { id: AQ.pid, act: 'start' });
  if (a === 'restart') r = await api('/api/auto/do', { id: AQ.pid, act: 'start', from: 'script' });
  if (a === 'from') r = await api('/api/auto/do', { id: AQ.pid, act: 'start', from: b.dataset.k });
  if (a === 'stop') r = await api('/api/auto/do', { id: AQ.pid, act: 'stop' });
  if (a === 'approve') r = await api('/api/auto/do', { id: AQ.pid, act: 'approve' });
  if (a === 'skip') r = await api('/api/auto/do', { id: AQ.pid, act: 'skip', k: b.dataset.k, go: !AQ.st.running });
  if (r && !r.ok) toast('⚠️ ' + ({ running: 'در حال اجراست', noproject: 'پروژه‌ای فعال نیست' }[r.err] || r.err || 'نشد'), 4000);
  if (r && r.ok && a !== 'stop' && a !== 'skip') toast('شروع شد؛ بالای پنجره همیشه می‌بینی در چه مرحله‌ای است', 3500);
  setTimeout(aqLoad, 300); setTimeout(actPoll, 400);
});

/* ---- 🚀 a new video, fully automatic (topic optional; one line = one video; up to 5 in a queue) */
const FA = { cats: null, fmt: 'short', jury: false };
async function faNewDraw() {
  const box = $('#aqNew'); if (!box) return;
  box.innerHTML = `<div class="card" style="margin-top:14px"><div class="row" style="margin-bottom:6px"><span class="aq-ic">${ic('rocket')}</span><h3 style="margin:0">ویدیوی تازه، تمام‌خودکار</h3><span class="grow"></span><span class="faint" style="font-size:12px">آپلود با خودت؛ چیزی خودکار منتشر نمی‌شود</span></div>
    <p class="sub">از موضوع تا فایل نهایی: اسکریپت با فکت‌چک ← استوری‌بورد ← صدا (VoiceStudio) ← تصویرها (روبات) ← Whisper ← کارگردانی ← لومو ← رندر ← کنترل کیفیت ← متن انتشار. برای هر ویدیو یک پروژه ساخته می‌شود و بالای پنجره می‌بینی در چه مرحله‌ای است.</p>
    <div class="fa-new">
      <div class="field" style="margin:0"><label>موضوع (اختیاری؛ هر خط یک ویدیو، حداکثر ۵)</label><textarea class="inp" id="faTopics" dir="auto" placeholder="خالی بگذاری، نویسنده بهترین موضوع همیشه‌سبز دسته را خودش انتخاب می‌کند.&#10;مثلاً: why octopuses have three hearts"></textarea></div>
      <div>
        <div class="field"><label>قالب</label><div class="seg" id="faFmt"><button class="on" data-v="short">Shorts ۴۵ تا ۶۰ ثانیه</button><button data-v="long">بلند ۸ تا ۱۲ دقیقه</button></div></div>
        <div class="row" style="gap:10px;align-items:flex-end">
          <div class="field grow" style="margin:0"><label>دسته</label><select class="inp" id="faCat"><option value="">خودت بهترین را انتخاب کن</option></select></div>
          <div class="field" style="margin:0;width:110px"><label>تعداد</label><select class="inp" id="faN">${[1, 2, 3, 4, 5].map(n => `<option value="${n}">${fa(n)} ویدیو</option>`).join('')}</select></div>
        </div>
        <label class="aq-opt" style="margin-top:10px"><span class="switch" id="faJury"></span><span><b>داوری چندمدلی</b><small>فکت‌چک اسکریپت و نگاه Gemini به فایل نهایی؛ کندتر و سهمیه‌ی بیشتری می‌خورد</small></span></label>
      </div>
    </div>
    <div class="row" style="margin-top:12px"><span class="faint" style="font-size:12px" id="faHint"></span><span class="grow"></span><button class="btn pri" id="faGo" style="height:40px">${ic('rocket')} شروع تمام‌خودکار</button></div></div>`;
  $('#faFmt').onclick = e => { const b = e.target.closest('[data-v]'); if (!b) return; FA.fmt = b.dataset.v; $$('#faFmt button').forEach(x => x.classList.toggle('on', x === b)); };
  $('#faJury').onclick = e => { FA.jury = !FA.jury; e.currentTarget.classList.toggle('on', FA.jury); };
  const upd = () => { const n = $('#faTopics').value.split('\n').filter(x => x.trim()).length; $('#faN').disabled = n > 0; $('#faHint').textContent = n ? `${fa(Math.min(5, n))} ویدیو، هر خط یکی` : ''; };
  $('#faTopics').oninput = upd;
  $('#faGo').onclick = faStart;
  if (!FA.cats) { const r = await api('/api/auto/cats').catch(() => null); FA.cats = (r && r.cats) || []; }
  const sel = $('#faCat');
  if (sel) FA.cats.forEach(c => { if (c && c.id) { const o = document.createElement('option'); o.value = c.id; o.textContent = (c.emoji ? c.emoji + ' ' : '') + (c.fa || c.en || c.id); sel.appendChild(o); } });
}
async function faStart() {
  const b = $('#faGo'); if (!b || b.disabled) return;
  const topics = $('#faTopics').value.split('\n').map(x => x.trim()).filter(Boolean).slice(0, 5);
  b.disabled = true; b.innerHTML = '<span class="spinner" style="width:14px;height:14px"></span> ساخت پروژه و شروع…';
  const r = await api('/api/auto/do', { act: 'new', topics, n: +$('#faN').value || 1, fmt: FA.fmt, cat: $('#faCat').value, jury: FA.jury }).catch(() => null);
  if (!r || !r.ok) { toast('⚠️ نشد: ' + ((r && r.err) || '')); b.disabled = false; b.innerHTML = `${ic('rocket')} شروع تمام‌خودکار`; return; }
  toast(`🚀 ${fa(r.ids.length)} ویدیو در راه است؛ بالای پنجره مرحله‌ی هر کدام را می‌بینی`, 6000);
  await api('/api/project/activate', { id: r.ids[0] }).catch(() => { });
  if (typeof P !== 'undefined') P.detail = null;
  await poll();
  $('#faTopics').value = '';
  setTimeout(actPoll, 600);
  PAGES.auto($('#pg-auto'));
}

/* ================================================================ quality control + publish pack */
PAGES.qc = async (pg, t) => {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('کنترل کیفیت روی فایل نهایی همین پروژه انجام می‌شود.'); return; }
  AQ.qcSub = (t && t.sub) || 'qc';
  if (!pg.firstElementChild || AQ.qcPid !== a.id) pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  AQ.qcPid = a.id;
  await qcLoad();
};
async function qcLoad() {
  const r = await api('/api/qc?id=' + encodeURIComponent(AQ.qcPid)).catch(() => null);
  if (!r || !r.ok) return;
  AQ.qc = r;
  if (aqOn('qc')) qcDraw();
  if (r.job && r.job.running && ['qc', 'pack'].includes(r.job.kind)) { clearTimeout(AQ.qcTimer); AQ.qcTimer = setTimeout(qcLoad, 900); }
  else if (AQ.qcWas && r.job && !r.job.running && AQ.qcWas === r.job.at) { AQ.qcWas = null; if (r.job.err) toast('⚠️ ' + r.job.err, 6000); else { toast('✓ ' + (r.job.kind === 'pack' ? 'متن انتشار آماده شد' : 'کنترل کیفیت انجام شد')); window.celebrate && celebrate('small'); } }
}
const QC_FIX_GO = { dur: ['script', 0], cpm: ['edit', 0], hook: ['edit', 0], img: ['board', 0], cap: ['edit', 0], lumo: ['edit', 0], lic: ['edit', 0], lic_yel: ['edit', 0], lic_unk: ['library', 0],
  lufs: ['edit', 0], tp: ['edit', 0], file: ['edit', 0], voice: ['voice', 0], orig: ['script', 0], black: ['edit', 0], sil: ['edit', 0] };
function qcDraw() {
  const pg = $('#pg-qc'), r = AQ.qc; if (!pg || !r) return;
  const q = r.qc, busy = r.job && r.job.running && ['qc', 'pack'].includes(r.job.kind);
  const items = (q && q.items) || [];
  const bad = items.filter(i => i.s === 'bad'), warn = items.filter(i => i.s === 'warn');
  const groups = [...new Set(items.map(i => i.g))];
  const sIc = s => s === 'ok' ? `<span class="qc-s ok">${ic('ok')}</span>` : s === 'bad' ? '<span class="qc-s bad">✕</span>' : '<span class="qc-s warn">!</span>';
  const tabs = '';                    // the stage tabs above switch between QC and the publish pack
  if (AQ.qcSub === 'pack') {
    pg.innerHTML = tabs + `<div class="card"><div class="row"><div class="grow"><h3>بسته‌ی انتشار یوتیوب</h3><p class="sub" style="margin:0">عنوان‌ها، توضیحات، تگ‌ها، هشتگ، کامنت پین‌شده، Credits میم‌ها و چک‌لیست آپلود. Trilomo هیچ‌وقت خودش آپلود نمی‌کند.</p></div>
      <button class="btn pri" data-qc="pack" ${busy ? 'disabled' : ''}>${busy && r.job.kind === 'pack' ? '<span class="spinner"></span>' : ic('spark')} ${r.pack ? 'نوشتن دوباره' : 'بنویس'}</button></div>
      ${r.pack ? `<textarea class="inp qc-pack" id="qcPack" spellcheck="false">${esc(r.pack)}</textarea>
        <div class="row" style="margin-top:8px"><button class="btn" data-qc="copy">${ic('copy')} کپی همه</button><button class="btn ghost" data-qc="openexp">${ic('folder')} پوشه‌ی خروجی</button><span class="faint" style="font-size:12px">در 10_export/…_upload.txt هم ذخیره شده</span></div>`
        : '<div class="dempty" style="padding:30px"><p class="muted">هنوز نوشته نشده.</p></div>'}</div>`;
    return;
  }
  const verdict = !q ? `<div class="qc-hero none"><div class="qc-big">?</div><div class="grow"><h2>هنوز بررسی نشده</h2><p class="muted">اول یک خروجی نهایی بگیر (در «تدوین › کارگردان»)، بعد کنترل کیفیت را اجرا کن.</p></div></div>`
    : `<div class="qc-hero ${q.ready ? 'ok' : 'bad'}"><div class="qc-big">${q.ready ? ic('ok') : fa(bad.length)}</div><div class="grow">
        <h2>${q.ready ? 'آماده‌ی انتشار ✓' : `${fa(bad.length)} مورد باید درست شود`}${warn.length ? ` <span class="pill warn">${fa(warn.length)} هشدار</span>` : ''}</h2>
        <p class="muted" style="margin:0">${esc(q.video || '')} · ${q.info ? fa((+q.info.dur).toFixed(1)) + ' ثانیه · ' + q.info.w + '×' + q.info.h : ''}${q.scan && q.scan.lufs != null ? ' · ' + fa(q.scan.lufs) + ' LUFS' : ''}${q.cpm ? ' · ' + fa(q.cpm) + ' کات/دقیقه' : ''} · ${ago(q.at)}</p></div></div>`;
  pg.innerHTML = tabs + `
    <div class="row" style="margin-bottom:12px"><button class="btn pri" data-qc="run" ${busy ? 'disabled' : ''}>${busy && r.job.kind === 'qc' ? '<span class="spinner"></span> ' + esc(r.job.msg || '') : ic('check') + ' اجرای کنترل کیفیت'}</button>
      <label class="aq-opt" style="margin:0"><span class="switch ${AQ.jury ? 'on' : ''}" data-qc="jury"></span><span><b>داوری Gemini</b><small>نگاه دوم به چند فریم</small></span></label>
      <span class="grow"></span><button class="btn ghost" data-go="edit" data-tab="0">${ic('film')} کارگردان</button></div>
    ${verdict}
    ${groups.map(g => `<div class="sect-t"><h3>${esc(g)}</h3><span class="line"></span></div>
      <div class="qc-list">${items.filter(i => i.g === g).map(i => {
        const go = QC_FIX_GO[i.k];
        return `<div class="qc-it ${i.s}">${sIc(i.s)}<div class="grow"><b>${esc(i.t)}</b><small>${esc(i.v || '')}</small>${i.fix && i.s !== 'ok' ? `<em>${esc(i.fix)}</em>` : ''}</div>
          ${go && i.s !== 'ok' ? `<button class="btn sm ghost" data-go="${go[0]}" data-tab="${go[1]}">${ic('arrow')} درست کن</button>` : ''}</div>`;
      }).join('')}</div>`).join('')}
    ${q && q.jury ? `<div class="card" style="margin-top:14px"><h3>داوری Gemini</h3><p style="margin:0;white-space:pre-wrap">${esc(typeof q.jury === 'string' ? q.jury : JSON.stringify(q.jury, null, 1))}</p></div>` : ''}`;
}
document.addEventListener('click', async ev => {
  const s = ev.target.closest('[data-qcsub]'); if (s && aqOn('qc')) { AQ.qcSub = s.dataset.qcsub; qcDraw(); return; }
  const b = ev.target.closest('[data-qc]'); if (!b || !aqOn('qc')) return;
  const a = b.dataset.qc;
  if (a === 'jury') { AQ.jury = !AQ.jury; b.classList.toggle('on', AQ.jury); return; }
  if (a === 'copy') { const t = $('#qcPack'); t.select(); (navigator.clipboard ? navigator.clipboard.writeText(t.value) : Promise.reject()).then(() => toast('کپی شد')).catch(() => { document.execCommand('copy'); toast('کپی شد'); }); return; }
  if (a === 'openexp') { api('/api/open', { what: 'project', id: AQ.qcPid, sub: '10_export' }); return; }
  if (a === 'run' || a === 'pack') {
    const r = await api('/api/cut/do', { id: AQ.qcPid, act: a === 'run' ? 'qc' : 'pack', ai: a === 'run' ? !!AQ.jury : true });
    if (!r || !r.ok) { toast('⚠️ ' + ((r && r.err) === 'busy' ? 'یک کار دیگر در حال اجراست' : (r && r.err) || 'نشد')); return; }
    AQ.qcWas = r.job && r.job.at; qcLoad();
  }
});
