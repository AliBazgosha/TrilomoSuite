/* Trilomo 1.2 – «موسیقی زمینه» (YouTube Audio Library only) + «سیاست یوتیوب».
   plan: mood map -> timed tracks that don't clash (timeline + cue cards, swap / lock / listen) · library · Audio Library robot · benchmark */
'use strict';
const MU = { st: null, pid: '', timer: 0, sig: '', sub: 'plan', audio: null, playing: '' };
const MU_COL = { dark: '#5b5f97', dramatic: '#b4543a', calm: '#3fa58f', sad: '#5f7fa8', inspirational: '#e0a43a', bright: '#e7c94a',
  happy: '#8fc24a', funky: '#c46bc4', romantic: '#d77a9a', angry: '#c23b3b' };
const MU_TR = { start: 'شروع', crossfade: 'میکس نرم', dip: 'محو و ورود', hit: 'قطع روی کات', cut: 'قطع' };
const MU_TRD = { crossfade: 'کلید و تمپو جورند؛ دو آهنگ روی هم محو می‌شوند (روی ضرب‌ها)', dip: 'کلیدها جور نیستند؛ اولی محو می‌شود، یک نفس سکوت، بعد دومی',
  hit: 'تغییر حال‌وهوای بزرگ روی یک کات؛ قطع تمیز و ورود روی ضرب', cut: 'قطع' };
const MU_HOW = { robot: 'ربات', inbox: 'inbox', folder: 'پوشه‌ی خودت', collection: 'مجموعه' };
const MU_LIC = { 'cc-by': ['warn', 'CC BY · Credit'], credit: ['warn', 'رایگان · Credit'], free: ['ok', 'بدون Credit'], yal: ['ok', 'Audio Library'] };
const muOn = () => { const p = $('#pg-music'); return p && p.classList.contains('on'); };
const tc = t => { t = Math.max(0, +t || 0); const m = Math.floor(t / 60), s = (t % 60).toFixed(1).padStart(4, '0'); return fa(m + ':' + s); };

PAGES.music = async (pg, t) => {
  if (t && t.sub) MU.sub = t.sub;
  const a = act();
  MU.pid = a ? a.id : '';
  if (!MU.st) pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  MU.sig = '';
  await muLoad();
  muTick();
};
function muTick() {
  clearTimeout(MU.timer);
  const s = MU.st, busy = s && ((s.job && s.job.running) || (s.ljob && s.ljob.running) || (s.col && s.col.running) || (s.bot && ['running', 'need_login'].includes(s.bot.status)));
  MU.timer = setTimeout(async () => { if (muOn()) await muLoad(); muTick(); }, busy ? 1500 : 8000);
}
async function muLoad() {
  const r = await api('/api/music' + (MU.pid ? '?id=' + encodeURIComponent(MU.pid) : '')).catch(() => null);
  if (!r || !r.ok) return;
  const was = MU.st; MU.st = r;
  for (const k of ['job', 'ljob', 'col']) {
    const wj = was && was[k], j = r[k];
    if (wj && wj.running && j && !j.running) { toast(j.err ? '⚠️ ' + j.err : (j.msg || '✓'), 6000); if (k === 'col') { MU.cols = null; MU.st.lib = null; } }
  }
  if (r.unindexed > 0 && !MU._autoscan && !(r.ljob && r.ljob.running) && !(r.col && r.col.running) && !(r.bot && ['running', 'need_login'].includes(r.bot.status))) {
    MU._autoscan = 1; api('/api/music/do', { act: 'scan' }).catch(() => null);   // 1.5.6: files on disk the index doesn't know yet
    toast('🎵 ' + fa(r.unindexed) + ' فایل تازه در پوشه‌ی موسیقی بود؛ اضافه کردن به کتابخانه…', 4000);
  }
  const sig = JSON.stringify([MU.sub, r.plan && r.plan.at, r.plan && r.plan.segs, r.applied, r.stale, r.library, r.analysed, r.audition, r.opts,
    r.job && [r.job.running, r.job.msg, r.job.kind], r.ljob && [r.ljob.running, r.ljob.msg], r.col && [r.col.running, r.col.msg], r.broken, r.bot && [r.bot.status, r.bot.msg, r.bot.done.length, r.bot.catalog], r.bench && r.bench.videos]);
  if (sig !== MU.sig && muOn()) { MU.sig = sig; muDraw(); }
}
function muDraw() {
  const pg = $('#pg-music'), r = MU.st; if (!pg || !r) return;
  const keep = pg.scrollTop;
  const tabs = [['plan', 'برنامه‌ی موسیقی ویدیو'], ['lib', 'کتابخانه (' + fa(r.library) + ')'], ['cols', '📦 مجموعه‌های آماده'], ['bot', 'ربات Audio Library'], ['bench', 'الگوی کانال‌های مشابه']];
  const head = `<div class="sb-top"><h2>${ic('music')} موسیقی زمینه</h2><span class="pill">${ic('folder')} Audio Library و فایل‌های محلی</span>
    <span class="grow"></span>${muOuterTabs() ? '' : `<div class="seg mu-tabs">${tabs.map(([k, t]) => `<button class="${MU.sub === k ? 'on' : ''}" data-mut="${k}">${esc(t)}</button>`).join('')}</div>`}</div>`;
  const body = MU.sub === 'lib' ? muLib() : MU.sub === 'cols' ? muCols() : MU.sub === 'bot' ? muBot() : MU.sub === 'bench' ? muBench() : muPlan();
  pg.innerHTML = head + body;
  pg.scrollTop = keep;
}
// the «موسیقی زمینه» tool already shows these four as app tabs: no second row there
// counts in Persian digits; names like C2PA / 8A stay Latin
const poNum = t => String(t).replace(/(?<![A-Za-z\d])\d+(?:\.\d+)?%?(?![A-Za-z\d])/g, fa);
function muOuterTabs() { try { return byId(S.view).tabs.filter(t => t.page === 'music').length > 1; } catch (e) { return false; } }
function muJob(j, title) {
  return j && j.running ? `<div class="fa-live"><div class="fa-anim"><i class="r1"></i><i class="r2"></i><div class="core">${ic('music')}</div></div>
    <div class="grow"><h3>${esc(title)}</h3><p class="fa-msg">${esc(j.msg || '')}<span class="dots"></span></p><div class="abar"><i style="width:${Math.max(3, j.pct || 0)}%"></i></div></div></div>` : '';
}
/* ---------------- plan */
function muPlan() {
  const r = MU.st;
  if (!r.pid) return aqNoProj('برنامه‌ی موسیقی مال یک پروژه است. یک پروژه بساز یا فعالش کن.');
  const pl = r.plan, j = r.job && ['music', 'audition'].includes(r.job.kind) ? r.job : null, busy = j && j.running;
  const btns = busy ? `<button class="btn sm" disabled><span class="spinner sm"></span> در حال کار…</button>` :
    `<button class="btn sm pri" data-mu="plan">${ic('spark')} پیشنهاد موسیقی</button>
     ${pl ? `<button class="btn sm ${r.applied ? 'ghost' : 'pri'}" data-mu="apply">${ic('ok')} ${r.applied ? 'روی تدوین است' : 'اعمال روی تدوین'}</button>
     <button class="btn sm ghost" data-mu="audition" title="فقط صدا + موسیقی (داک‌شده) را می‌سازد تا قبل از رندر گوش کنی">${ic('play')} پیش‌شنود با صدا</button>` : ''}
     <button class="btn sm ghost" data-mu="remove" title="این ویدیو بدون موسیقی زمینه">${ic('x')} بدون موسیقی</button>`;
  let h = `<div class="row mu-bar">${btns}<span class="grow"></span>
    <label class="mu-chk"><input type="checkbox" data-muo="music_ai" ${r.opts.music_ai ? 'checked' : ''}> تقسیم داستان با Gemini</label>
    <label class="mu-chk" title="کانال داستانی/مستند یا سرگرمی (روی ژانرهای ترجیحی اثر دارد)">سبک <select data-muo="music_style">
      <option value="story" ${r.opts.music_style === 'story' ? 'selected' : ''}>داستانی / مستند</option><option value="fun" ${r.opts.music_style === 'fun' ? 'selected' : ''}>سرگرمی / طنز</option></select></label>
    <label class="mu-chk" title="بلندی موسیقی زیر صدای راوی (قبل از داکینگ)">بلندی <input type="number" step="1" min="-40" max="-6" value="${r.opts.music_gain}" data-muo="music_gain" style="width:58px"> dB</label></div>`;
  h += muJob(j, j && j.kind === 'audition' ? 'ساخت پیش‌شنود' : 'پیشنهاد موسیقی');
  if (!r.library) h += `<div class="mu-note warn">${ic('warn')} کتابخانه‌ی موسیقی خالی است. از تب «ربات Audio Library» بگذار ربات آهنگ‌ها را از YouTube Studio بگیرد، یا خودت از Studio › Audio Library دانلود کن و در این پوشه بگذار:
    <code class="ltr" data-raw>${esc(r.inbox)}</code> <button class="btn sm ghost" data-mu="copy" data-v="${esc(r.inbox)}">${ic('copy')} کپی مسیر</button></div>`;
  if (!pl) return h + `<div class="dempty sm">${ic('music')}<p>هنوز پیشنهادی نیست. «پیشنهاد موسیقی» را بزن: Trilomo حال‌وهوای هر بخش داستان را از متن، استوری‌بورد و کلمه‌ها درمی‌آورد،<br>برای هر بخش از کتابخانه‌ی Audio Library آهنگ می‌گذارد و مرزها را روی مکث راوی یا کات می‌گذارد تا آهنگ‌های کنار هم با هم نجنگند.</p></div>`;
  if (r.stale) h += `<div class="mu-note warn">${ic('warn')} زمان‌بندی تدوین بعد از این پیشنهاد عوض شده؛ «پیشنهاد موسیقی» را دوباره بزن (آهنگ‌های قفل‌شده می‌مانند).</div>`;
  if (r.audition && !busy) h += `<div class="mu-aud">${ic('music')} پیش‌شنود (صدای راوی + موسیقی داک‌شده): <audio controls preload="none" src="/api/music/audition?id=${encodeURIComponent(r.pid)}&t=${Date.now() / 60000 | 0}"></audio></div>`;
  h += muTimeline(pl, r);
  h += `<div class="mu-cues">${pl.segs.map((s, k) => muCue(s, k, pl)).join('')}</div>`;
  if (pl.missing && pl.missing.length) h += `<h3 class="lv-h">${ic('download')} آهنگ‌هایی که باید گرفت</h3><div class="mu-miss">${pl.missing.map(m => `<div class="mu-mi">
      <span class="mu-dot" style="background:${MU_COL[m.mood] || '#888'}"></span><b>${esc(m.mood_fa)}</b><span class="faint">حداقل ${fa(Math.round(m.min_dur))} ثانیه</span>
      <code class="ltr" data-raw>${esc(m.studio)}</code></div>`).join('')}
      <div class="row" style="gap:8px;margin-top:8px"><button class="btn sm pri" data-mu="botmiss">${ic('spark')} ربات همین‌ها را بگیرد</button>
      <span class="faint">یا خودت در Studio با همین فیلترها دانلود کن و در پوشه‌ی inbox بگذار، بعد «پیشنهاد موسیقی».</span></div></div>`;
  if (pl.notes_fa && pl.notes_fa.length) h += `<ul class="mu-notes">${pl.notes_fa.map(n => `<li>${esc(n)}</li>`).join('')}</ul>`;
  h += `<p class="faint mu-foot">${ic('info')} خروجی‌ها: موسیقی در رندر داخلی (زیر صدا داک می‌شود)، در «سکانس پریمیر» روی ترک‌های A3/A4 با محو صدا + یک مارکر برای هر آهنگ،
    فهرست زمان‌بندی و Credit در <span class="ltr">10_export/*_music.txt</span> و مدرک مجوز هر آهنگ در <span class="ltr">10_export/music_proof</span>. ${pl.by === 'ai' ? 'تقسیم داستان: Gemini.' : 'تقسیم داستان: آفلاین.'}</p>`;
  return h;
}
function muTimeline(pl, r) {
  const D = pl.dur || 1, pc = t => (100 * Math.max(0, Math.min(D, t)) / D).toFixed(3);
  const words = (r.words || []).map(w => `<i class="w" style="right:${pc(w[0])}%;width:${Math.max(0.15, 100 * (w[1] - w[0]) / D).toFixed(3)}%"></i>`).join('');
  const cuts = (r.shots || []).slice(1).map(s => `<i class="c" style="right:${pc(s[0])}%"></i>`).join('');
  const segs = pl.segs.map((s, k) => {
    const a = s.a ?? s.t, b = s.b ?? s.end, col = MU_COL[s.mood] || '#777';
    const fi = s.fi ? 100 * s.fi / (b - a || 1) : 0, fo = s.fo ? 100 * s.fo / (b - a || 1) : 0;
    return `<div class="mu-sg${s.item ? '' : ' empty'} r${k % 2}" style="right:${pc(a)}%;width:${(pc(b) - pc(a)).toFixed(3)}%;--c:${col};--fi:${fi.toFixed(1)}%;--fo:${fo.toFixed(1)}%"
      title="${esc((s.title || 'بدون آهنگ') + ' · ' + tc(s.t) + ' → ' + tc(s.end))}"><b>M${fa(k + 1)}</b> ${esc(s.title || '—')}</div>`;
  }).join('');
  const ticks = []; const step = D > 240 ? 60 : D > 90 ? 15 : 5;
  for (let t = 0; t <= D; t += step) ticks.push(`<span style="right:${pc(t)}%">${tc(t).replace(/\.\S+$/, '')}</span>`);
  return `<div class="mu-tl"><div class="mu-lane">${segs}</div><div class="mu-voice" title="کلمه‌های راوی و کات‌ها">${words}${cuts}</div><div class="mu-ticks">${ticks.join('')}</div></div>`;
}
function muCue(s, k, pl) {
  const col = MU_COL[s.mood] || '#777', st = MU.st, nxt = pl.segs[k + 1];
  if (!s.item) return `<div class="mu-cue empty" style="--c:${col}"><div class="mu-n">M${fa(k + 1)}</div><div class="grow"><div class="row"><b>${tc(s.t)} → ${tc(s.end)}</b>
    <span class="pill" style="color:${col}">${esc(st.mood_fa[s.mood] || s.mood)}</span></div><p class="faint">آهنگ مناسبی در کتابخانه نبود؛ پایین «آهنگ‌هایی که باید گرفت» را ببین.</p></div></div>`;
  const entry = s.entry === 'backtime' ? 'آهنگ طوری گذاشته شده که پایان واقعی‌اش روی پایان ویدیو بیفتد' : s.entry === 'skip_intro' ? `از ${tc(s.src_in)} آهنگ (مقدمه‌ی آرامش زیر هوک نمی‌رود)` :
    s.entry === 'section' ? `از ${tc(s.src_in)} آهنگ (شروع یک بخش، روی میزان)` : 'از ابتدای آهنگ';
  const alts = (s.alts || []).map(a => `<option value="${esc(a.item)}">${esc(a.title)} — ${esc(a.artist || '')}</option>`).join('');
  return `<div class="mu-cue" style="--c:${col}"><div class="mu-n">M${fa(k + 1)}</div><div class="grow">
    <div class="row" style="gap:8px;flex-wrap:wrap"><b class="mu-time">${tc(s.t)} → ${tc(s.end)}</b><span class="pill" style="color:${col};border-color:${col}55">${esc(st.mood_fa[s.mood] || s.mood)}</span>
      <span class="mu-title"><bdi>«${esc(s.title)}»</bdi> <span class="faint">— <bdi>${esc(s.artist || '')}</bdi></span></span><span class="grow"></span>
      ${s.credit ? `<span class="pill warn" title="Creative Commons: متن Credit در توضیحات لازم است (خودکار در بسته‌ی انتشار)">CC · Credit</span>` : `<span class="pill ok" title="مجوز Audio Library: Credit لازم نیست">بدون Credit</span>`}
      ${s.weak ? `<span class="pill warn" title="بهترین گزینه‌ی کتابخانه، ولی کاملاً جور نیست">تطابق ضعیف</span>` : ''}</div>
    <div class="mu-meta">${s.bpm ? fa(Math.round(s.bpm)) + ' BPM' : ''} ${s.key ? '· کلید ' + esc(s.key) + ' <span class="ltr">(' + esc(s.camelot || '') + ')</span>' : ''} · ${esc(entry)}${s.loop ? ' · تکرار می‌شود' : ''} · ${fa(s.gain)} dB</div>
    <p class="mu-why">${esc(s.why_fa || '')}</p>
    ${nxt ? `<div class="mu-tr"><span class="mu-arrow">${ic('arrow')}</span> به M${fa(k + 2)}: <b>${MU_TR[nxt.trans] || nxt.trans}</b>${nxt.fi ? ' ' + fa(nxt.fi.toFixed(1)) + ' ث' : ''} <span class="faint">— ${MU_TRD[nxt.trans] || ''}</span></div>` : ''}
    <div class="row mu-act"><button class="btn sm ghost" data-mu="play" data-item="${esc(s.item)}" data-at="${s.src_in || 0}">${ic(MU.playing === s.item ? 'pause' : 'play')} گوش کن</button>
      ${alts ? `<select data-mu-rep="${k}"><option value="">عوض کن با…</option>${alts}</select>` : ''}
      <label class="mu-chk"><input type="checkbox" data-mu-lock="${k}" ${s.lock ? 'checked' : ''}> قفل (در پیشنهاد بعدی بماند)</label></div></div></div>`;
}
/* ---------------- library */
function muLib() {
  const r = MU.st, j = r.ljob && r.ljob.kind === 'mscan' ? r.ljob : null;
  let h = `<div class="mu-note">${ic('folder')} دانلودهای <b>YouTube Studio › Audio Library</b> را در این پوشه بگذار:
    <code class="ltr" data-raw>${esc(r.inbox)}</code> <button class="btn sm ghost" data-mu="copy" data-v="${esc(r.inbox)}">${ic('copy')} کپی مسیر</button>
    <span class="grow"></span>${j && j.running ? `<button class="btn sm" disabled><span class="spinner sm"></span></button>` : `<button class="btn sm pri" data-mu="scan">${ic('refresh')} خواندن و تحلیل پوشه‌ها</button>`}</div>`;
  h += `<div class="mu-note"><label for="mu-local-dirs">مسیر پوشه‌های موسیقی قبلی (هر خط یک مسیر؛ زیرپوشه‌ها هم خوانده می‌شوند)</label>
    <textarea id="mu-local-dirs" class="ltr" dir="ltr" rows="3" style="width:100%">${esc((r.opts.music_dirs || []).join('\n'))}</textarea>
    <button class="btn sm" data-mu="save-folders" ${j && j.running ? 'disabled' : ''}>ذخیره و اسکن پوشه‌ها</button></div>`;
  h += muJob(j, 'تحلیل آهنگ‌ها');
  const L = r.lib || null;
  if (!L) { muLibLoad(); return h + '<div class="dempty"><div class="spinner"></div></div>'; }
  if (!L.length) return h + `<div class="dempty sm">${ic('music')}<p>کتابخانه خالی است.</p></div>`;
  const moodSel = (t) => `<select data-mu-mood="${esc(t.id)}"><option value="">${t.moods.length ? '' : 'حدس: ' + esc((t.mood_guess || []).map(m => r.mood_fa[m]).join('، '))}</option>${r.moods.map(m => `<option value="${m}" ${t.moods[0] === m ? 'selected' : ''}>${esc(r.mood_fa[m])}</option>`).join('')}</select>`;
  h += `<div class="mu-lib"><div class="mu-lr hd"><span></span><span>آهنگ</span><span>حال‌وهوا</span><span>ژانر</span><span>BPM · کلید</span><span>طول</span><span>مجوز</span><span>استفاده</span><span></span></div>
    ${L.map(t => `<div class="mu-lr${t.err ? ' err' : ''}"><button class="btn sm ghost icon" data-mu="play" data-item="${esc(t.id)}" data-at="0">${ic(MU.playing === t.id ? 'pause' : 'play')}</button>
      <span><b>${esc(t.title)}</b><br><span class="faint">${esc(t.artist || '—')} · ${esc(MU_HOW[t.how] || t.how || '')}${t.known ? '' : ' · <span title="این هنرمند در فهرست شناخته‌شده‌ی Audio Library نیست؛ مطمئن شو از Studio دانلود شده">؟</span>'}</span></span>
      <span>${moodSel(t)}</span><span class="faint">${esc(t.genre || '—')}</span>
      <span class="ltr">${t.bpm ? Math.round(t.bpm) : '—'} · ${esc(t.key || '')} ${esc(t.camelot || '')}</span><span>${t.dur ? tc(t.dur).replace(/\.\d$/, '') : '—'}</span>
      <span><select data-mu-lic="${esc(t.id)}"><option value="unknown" ${t.license === 'unknown' ? 'selected' : ''}>نامشخص</option><option value="yal" ${!t.credit && !['free', 'unknown'].includes(t.license) ? 'selected' : ''}>Audio Library</option><option value="free" ${!t.credit && t.license === 'free' ? 'selected' : ''}>بدون Credit</option><option value="cc" ${t.credit ? 'selected' : ''}>CC (Credit)</option></select></span>
      <span>${fa(t.used)}</span><button class="btn sm ghost icon" data-mu="forget" data-tid="${esc(t.id)}" title="از فهرست بردار">${ic('trash')}</button></div>`).join('')}</div>`;
  return h;
}
async function muLibLoad() {
  if (MU._libBusy) return; MU._libBusy = true;
  const r = await api('/api/music/do', { act: 'lib' }).catch(() => null);
  MU._libBusy = false;
  if (r && r.ok) { MU.st.lib = r.lib; MU.sig = ''; muDraw(); }
}
/* ---------------- 1.5.6: ready-made collections (200 famous YouTube background tracks · 200 no-copyright tracks) */
async function muColsLoad() {
  if (MU._colBusy) return; MU._colBusy = true;
  const r = await api('/api/music/do', { act: 'cols' }).catch(() => null);
  MU._colBusy = false;
  if (r && r.ok) { MU.cols = r; if (!MU.colSel) MU.colSel = {}; if (!MU.colId) MU.colId = r.collections[0] && r.collections[0].id; MU.sig = ''; muDraw(); }
}
function muCols() {
  const R = MU.cols;
  if (!R) { muColsLoad(); return '<div class="dempty sm"><div class="spinner"></div></div>'; }
  const J = (MU.st.col && MU.st.col.running) ? MU.st.col : R.job, run = !!(J && J.running);
  if (MU._colRun && !run) { MU._colRun = 0; setTimeout(muColsLoad, 300); }
  if (run) MU._colRun = 1;
  const c = R.collections.find(x => x.id === MU.colId) || R.collections[0]; if (!c) return '<p class="faint">—</p>';
  const sel = MU.colSel[c.id] || (MU.colSel[c.id] = {}), q = (MU.colQ || '').toLowerCase(), mf = MU.colMood || '';
  const rows = c.items.filter(i => (!q || (i.title + ' ' + i.artist).toLowerCase().includes(q)) && (!mf || i.mood === mf));
  const nSel = Object.keys(sel).filter(k => sel[k]).length, left = c.items.filter(i => !i.have).length;
  const moods = [...new Set(c.items.map(i => i.mood))];
  return `<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">${R.collections.map(x => `<button class="btn sm ${x.id === c.id ? 'pri' : 'ghost'}" data-mu="col_tab" data-col="${esc(x.id)}">${esc(x.name_fa)} <span class="faint">(${fa(x.have)}/${fa(x.n)})</span></button>`).join('')}</div>
    <p class="sub" style="margin-top:8px">${esc(c.desc_fa)}</p>
    ${run ? `<div class="fa-live"><div class="grow"><p class="fa-msg">${esc(J.msg || '')}<span class="dots"></span></p><div class="abar"><i style="width:${Math.max(3, J.pct || 0)}%"></i></div></div><button class="btn sm" data-mu="col_stop">${ic('stop')} توقف</button></div>` :
      (J && J.msg && J.col === c.id ? `<p class="fa-msg">${esc(J.msg)}</p>` : '')}
    ${!run && J && J.fail && J.fail.length && J.col === c.id ? `<details><summary class="faint">${fa(J.fail.length)} آهنگ نشد</summary><ul class="mu-notes">${J.fail.map(f => `<li><bdi>«${esc(f.title)}»</bdi> — ${esc(f.why)}</li>`).join('')}</ul></details>` : ''}
    <div class="row" style="gap:8px;margin:10px 0;flex-wrap:wrap">
      <button class="btn sm pri" data-mu="col_get" data-n="20" ${run || !left ? 'disabled' : ''}>${ic('download')} ۲۰ آهنگ بعدی</button>
      <button class="btn sm" data-mu="col_get" data-sel="1" ${run || !nSel ? 'disabled' : ''}>${ic('download')} دانلود ${fa(nSel)} انتخاب‌شده</button>
      <button class="btn sm ghost" data-mu="col_get" data-all="1" ${run || !left ? 'disabled' : ''}>همه‌ی ${fa(left)} آهنگ باقی‌مانده</button>
      <span class="grow"></span>
      <input id="mu-colq" placeholder="جستجو…" value="${esc(MU.colQ || '')}" style="width:150px">
      <select data-mu-colmood><option value="">همه‌ی حال‌وهواها</option>${moods.map(m => `<option value="${m}" ${m === mf ? 'selected' : ''}>${esc(MU.st.mood_fa[m] || m)}</option>`).join('')}</select></div>
    <div class="mu-colt"><div class="mu-lr hd"><span><input type="checkbox" data-mu-colall ${rows.length && rows.every(i => i.have || sel[i.id]) ? 'checked' : ''}></span><span>آهنگ</span><span>حال‌وهوا</span><span>مجوز</span><span>منبع</span><span></span></div>
    ${rows.map(i => `<div class="mu-lr${i.have ? ' have' : ''}"><span>${i.have ? '✅' : `<input type="checkbox" data-mu-colsel="${esc(i.id)}" ${sel[i.id] ? 'checked' : ''}>`}</span>
      <span><bdi>«${esc(i.title)}»</bdi> <span class="faint">— <bdi>${esc(i.artist)}</bdi></span></span>
      <span><span class="pill" style="color:${MU_COL[i.mood] || '#777'}">${esc(MU.st.mood_fa[i.mood] || i.mood)}</span></span>
      <span><span class="pill ${(MU_LIC[i.lic] || ['', ''])[0]}">${esc((MU_LIC[i.lic] || ['', i.lic])[1])}</span></span>
      <span class="faint">${i.src === 'yal' ? 'ربات Studio' : 'یوتیوب'}</span><span class="faint">${i.have ? 'در کتابخانه' : ''}</span></div>`).join('')}</div>
    <p class="faint" style="margin-top:10px">${ic('info')} آهنگ‌ها در پوشه‌ی <span class="ltr">music/collections</span> ذخیره و مثل بقیه‌ی کتابخانه تحلیل می‌شوند (تمپو، کلید، حال‌وهوا) تا «پیشنهاد موسیقی» از آن‌ها انتخاب کند. اگر یوتیوب «ربات نیستی؟» گفت، یک بار دکمه‌ی «🔑 ورود یوتیوب» بالای برنامه را بزن. <button class="btn sm" onclick="typeof ytLogin==='function'&&ytLogin()">🔑 ورود یوتیوب</button></p></div>`;
}
/* ---------------- robot */
function muBot() {
  const r = MU.st, b = r.bot || {};
  const ST = { idle: ['', 'آماده'], running: ['warn', 'در حال کار'], need_login: ['warn', 'منتظر ورود تو'], done: ['ok', 'تمام شد'], error: ['bad', 'خطا'] };
  const s = ST[b.status] || ST.idle, run = ['running', 'need_login'].includes(b.status);
  return `<div class="card mu-botc"><div class="row" style="gap:10px"><h3>${ic('spark')} ربات YouTube Audio Library</h3><span class="pill ${s[0]}">${s[1]}</span><span class="grow"></span>
      <span class="faint">فهرست خوانده‌شده: ${fa(b.catalog || 0)} آهنگ</span></div>
    <p class="sub">در یک پنجره‌ی جدای Chrome (پروفایل خودش) صفحه‌ی Audio Library در YouTube Studio را باز می‌کند، فهرست آهنگ‌ها را با ژانر، حال‌وهوا، طول و نوع مجوز می‌خواند،
      برای حال‌وهواهای لازم آهنگ انتخاب می‌کند (اول هنرمندانی که کانال‌های مشابه استفاده می‌کنند) و با همان دکمه‌ی «Download» خود Studio دانلود می‌کند؛
      برای آهنگ‌های Creative Commons متن Credit را برمی‌دارد و از هر ردیف عکس مدرک می‌گیرد. چیزی در Studio تغییر نمی‌کند. بار اول باید با حساب کانالت وارد شوی.</p>
    ${b.status === 'need_login' ? `<div class="mu-note warn">${ic('warn')} ${esc(b.msg)} <button class="btn sm pri" data-mu="bot_cont">${ic('ok')} ادامه</button></div>` : b.msg ? `<p class="fa-msg">${esc(b.msg)}</p>` : ''}
    ${run ? `<div class="abar"><i style="width:${Math.max(3, b.pct || 0)}%"></i></div>` : ''}
    <div class="row" style="gap:8px;margin-top:10px">${run ? `<button class="btn sm" data-mu="bot_stop">${ic('stop')} توقف</button>` :
      `<button class="btn sm pri" data-mu="bot_fill">${ic('download')} پر کردن کتابخانه (حال‌وهواهای داستانی)</button>
       <button class="btn sm ghost" data-mu="bot_cat">${ic('lib')} فقط خواندن فهرست</button>`}
      <span class="grow"></span><label class="mu-chk">حداکثر دانلود در هر بار <input type="number" min="1" max="30" value="${r.opts.music_bot_max}" data-muo="music_bot_max" style="width:52px"></label></div>
    ${b.done && b.done.length ? `<h4>دانلود شده</h4><ul class="mu-notes">${b.done.map(d => `<li><bdi>«${esc(d.title)}»</bdi> — <bdi>${esc(d.artist)}</bdi></li>`).join('')}</ul>` : ''}
    ${b.log && b.log.length ? `<details><summary class="faint">گزارش ربات</summary><pre class="mu-log ltr" data-raw>${esc(b.log.join('\n'))}</pre></details>` : ''}
    <p class="faint" style="margin-top:10px">${ic('info')} اگر یوتیوب ظاهر صفحه را عوض کرده باشد، ربات به‌جای حدس زدن متوقف می‌شود و یک عکس در <span class="ltr">music/_debug</span> می‌گذارد. در آن حالت دانلود دستی + پوشه‌ی inbox همیشه کار می‌کند.</p></div>`;
}
/* ---------------- benchmark */
function muBench() {
  const r = MU.st, b = r.bench || {}, j = r.ljob && r.ljob.kind === 'bench' ? r.ljob : null;
  const max = Math.max(1, ...(b.top || []).map(t => t.n));
  return `<div class="card"><h3>${ic('pulse')} کانال‌های مشابه چه موسیقی‌ای می‌گذارند؟</h3>
    <p class="sub">از کارت «Music in this video» ویدیوهای داستانی/مستند/سرگرمی (بدون ورود، عمومی). ${fa(b.videos || 0)} ویدیو بررسی شده، ${fa(b.with_music || 0)} تا کارت موسیقی داشتند.
      انتخاب‌گر به هنرمندان این فهرست امتیاز می‌دهد، ولی پرتکرارترین آهنگ‌ها را کمی کنار می‌گذارد تا ویدیوی تو شبیه همه نشود.</p>
    <div class="mu-bench"><div><h4>آهنگ‌های پرتکرار</h4>${(b.top || []).map(t => `<div class="mu-br"><span class="mu-bb" style="width:${(100 * t.n / max).toFixed(0)}%"></span>
      <span><bdi>«${esc(t.song)}»</bdi> <span class="faint">— <bdi>${esc(t.artist)}</bdi></span></span><span class="faint">${fa(t.n)}</span></div>`).join('') || '<p class="faint">—</p>'}</div>
      <div><h4>هنرمندان</h4>${(b.artists || []).map(a => `<div class="mu-br"><span>${esc(a[0])}</span><span class="faint">${fa(a[1])}</span></div>`).join('')}</div></div>
    ${muJob(j, 'بررسی کانال‌های مشابه')}
    <h4>بررسی تازه</h4><textarea id="mu-bq" rows="3" class="ltr" placeholder="one search per line">${esc(['animated true story', 'dark history explained', 'mystery documentary narrated', 'داستان واقعی انیمیشن'].join('\n'))}</textarea>
    <div class="row" style="gap:8px;margin-top:6px">${j && j.running ? `<button class="btn sm" disabled><span class="spinner sm"></span></button>` : `<button class="btn sm pri" data-mu="bench">${ic('search')} بررسی</button>`}
      <span class="faint">هر جستجو ۲۰ ویدیو؛ فقط صفحه‌ی عمومی ویدیو خوانده می‌شود.</span></div></div>`;
}
/* ---------------- events */
document.addEventListener('click', async ev => {
  const t = ev.target.closest('[data-mut]');
  if (t && t.closest('#pg-music')) { MU.sub = t.dataset.mut; MU.sig = ''; muDraw(); return; }
  const b = ev.target.closest('[data-mu]'); if (!b || !b.closest('#pg-music')) return;
  const a = b.dataset.mu, id = MU.pid;
  const post = async (body, okMsg) => { const r = await api('/api/music/do', { id, ...body }).catch(() => null);
    if (!r || r.ok === false) toast('⚠️ ' + ((r && (r.err || r.msg)) || 'خطا'), 4000); else if (okMsg) toast(okMsg); await muLoad(); muTick(); return r; };
  if (a === 'plan') await post({ act: 'plan', ai: MU.st.opts.music_ai });
  else if (a === 'apply') await post({ act: 'apply' }, '✓ موسیقی روی تدوین گذاشته شد (رندر بعدی + سکانس پریمیر)');
  else if (a === 'audition') await post({ act: 'audition' });
  else if (a === 'remove') { if (confirm('این ویدیو بدون موسیقی زمینه باشد؟')) await post({ act: 'remove' }, 'موسیقی برداشته شد'); }
  else if (a === 'scan') { MU.st.lib = null; await post({ act: 'scan' }); }
  else if (a === 'save-folders') {
    const folders = ($('#mu-local-dirs').value || '').split(/\r?\n/).map(path => path.trim()).filter(Boolean);
    const saved = await post({ act: 'opts', opts: { music_dirs: folders } });
    if (saved && saved.ok) { MU.st.lib = null; MU._autoscan = true; await post({ act: 'scan' }); }
  }
  else if (a === 'forget') { if (confirm('این آهنگ از فهرست برداشته شود؟ (فایل می‌ماند)')) { await post({ act: 'forget', tid: b.dataset.tid }); MU.st.lib = null; muDraw(); } }
  else if (a === 'copy') { navigator.clipboard && navigator.clipboard.writeText(b.dataset.v); toast('مسیر کپی شد'); }
  else if (a === 'bot_fill') await post({ act: 'bot', kind: 'shop', wants: [] }, 'ربات شروع کرد');
  else if (a === 'bot_cat') await post({ act: 'bot', kind: 'catalog' }, 'ربات شروع کرد');
  else if (a === 'botmiss') { await post({ act: 'bot', kind: 'shop', wants: (MU.st.plan || {}).missing || [] }, 'ربات شروع کرد'); MU.sub = 'bot'; MU.sig = ''; muDraw(); }
  else if (a === 'col_tab') { MU.colId = b.dataset.col; MU.sig = ''; muDraw(); }
  else if (a === 'col_stop') await post({ act: 'col_stop' });
  else if (a === 'col_get') {
    const c = MU.colId || (MU.cols && MU.cols.collections[0].id), sel = (MU.colSel || {})[c] || {};
    const body = { act: 'col_get', col: c };
    if (b.dataset.sel) body.ids = Object.keys(sel).filter(k => sel[k]); else if (b.dataset.n) body.n = +b.dataset.n;
    if (b.dataset.all && !confirm('همه‌ی آهنگ‌های باقی‌مانده دانلود شوند؟ (چند ده دقیقه طول می‌کشد؛ در پس‌زمینه)')) return;
    const r = await post(body); if (r && r.ok) { toast('⬇️ ' + fa(r.n) + ' آهنگ در صف دانلود'); MU.colSel[c] = {}; MU._colRun = 1; MU.sig = ''; muDraw(); }
  }
  else if (a === 'bot_cont') await post({ act: 'bot_cont' });
  else if (a === 'bot_stop') await post({ act: 'bot_stop' });
  else if (a === 'bench') { const qs = ($('#mu-bq').value || '').split('\n').map(s => s.trim()).filter(Boolean); await post({ act: 'bench', queries: qs }); }
  else if (a === 'play') muPlay(b.dataset.item, +b.dataset.at || 0);
});
document.addEventListener('change', async ev => {
  const el = ev.target; if (!el.closest || !el.closest('#pg-music')) return;
  const id = MU.pid;
  if (el.dataset.muo) {
    const k = el.dataset.muo, v = el.type === 'checkbox' ? el.checked : el.type === 'number' ? +el.value : el.value;
    await api('/api/music/do', { act: 'opts', opts: { [k]: v } }); await muLoad(); return;
  }
  if (el.dataset.muRep !== undefined && el.value) { const r = await api('/api/music/do', { id, act: 'replace', k: +el.dataset.muRep, item: el.value });
    toast(r.ok ? '✓ آهنگ عوض شد؛ «اعمال روی تدوین» را بزن' : '⚠️ ' + (r.err || '')); await muLoad(); return; }
  if (el.dataset.muLock !== undefined) { await api('/api/music/do', { id, act: 'lock', k: +el.dataset.muLock, on: el.checked }); await muLoad(); return; }
  if (el.dataset.muColsel !== undefined) { const c = MU.colId; (MU.colSel[c] = MU.colSel[c] || {})[el.dataset.muColsel] = el.checked; MU.sig = ''; muDraw(); return; }
  if (el.dataset.muColall !== undefined) { const c = MU.cols.collections.find(x => x.id === MU.colId) || MU.cols.collections[0], s = (MU.colSel[c.id] = MU.colSel[c.id] || {});
    const q = (MU.colQ || '').toLowerCase(), mf = MU.colMood || '';
    c.items.filter(i => !i.have && (!q || (i.title + ' ' + i.artist).toLowerCase().includes(q)) && (!mf || i.mood === mf)).forEach(i => { s[i.id] = el.checked; }); MU.sig = ''; muDraw(); return; }
  if (el.dataset.muColmood !== undefined) { MU.colMood = el.value; MU.sig = ''; muDraw(); return; }
  if (el.id === 'mu-colq') { MU.colQ = el.value; MU.sig = ''; muDraw(); return; }
  if (el.dataset.muMood) { await api('/api/music/do', { act: 'meta', tid: el.dataset.muMood, upd: { moods: el.value ? [el.value] : [] } }); toast('✓'); return; }
  if (el.dataset.muLic) { await api('/api/music/do', { act: 'meta', tid: el.dataset.muLic, upd: { license: el.value } }); toast('✓'); return; }
});
function muPlay(item, at) {
  if (!MU.audio) { MU.audio = new Audio(); MU.audio.addEventListener('ended', () => { MU.playing = ''; MU.sig = ''; muDraw(); }); }
  const A = MU.audio;
  if (MU.playing === item) { A.pause(); MU.playing = ''; MU.sig = ''; muDraw(); return; }
  A.src = '/api/music/file?item=' + encodeURIComponent(item);
  A.addEventListener('loadedmetadata', () => { try { A.currentTime = at; } catch (e) { } }, { once: true });
  A.play().catch(() => { });
  MU.playing = item; MU.sig = ''; muDraw();
}

/* ================================================================ «سیاست یوتیوب» */
const PO = { st: null, pid: '', timer: 0 };
PAGES.policy = async pg => {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('بررسی سیاست مال یک پروژه است.'); return; }
  PO.pid = a.id;
  await poLoad();
};
async function poLoad() {
  const r = await api('/api/policy?id=' + encodeURIComponent(PO.pid)).catch(() => null);
  if (!r || !r.ok) return;
  const was = PO.st; PO.st = r;
  if (was && was.job && was.job.running && was.job.kind === 'policy' && r.job && !r.job.running) toast(r.job.err ? '⚠️ ' + r.job.err : '✓ بررسی شد', 4000);
  poDraw();
  clearTimeout(PO.timer);
  if (r.job && r.job.running) PO.timer = setTimeout(poLoad, 1500);
}
function poDraw() {
  const pg = $('#pg-policy'), r = PO.st; if (!pg || !r) return;
  const q = r.r, run = r.job && r.job.running && r.job.kind === 'policy';
  const head = `<div class="sb-top"><h2>${ic('shield')} سیاست یوتیوب و درآمدزایی</h2>
    ${q ? `<span class="pill ${q.bad ? 'bad' : q.warn ? 'warn' : 'ok'}">${q.bad ? fa(q.bad) + ' قرمز' : q.warn ? fa(q.warn) + ' زرد' : 'همه سبز'}</span><span class="faint">${ago(q.at)}</span>` : ''}
    <span class="grow"></span><label class="mu-chk"><input type="checkbox" id="po-ai" checked> داور Gemini هم بخواند</label>
    ${run ? `<button class="btn sm" disabled><span class="spinner sm"></span> در حال بررسی…</button>` : `<button class="btn sm pri" data-po="run">${ic('shield')} بررسی کن</button>`}</div>`;
  if (!q) { pg.innerHTML = head + `<div class="dempty sm">${ic('shield')}<p>این پروژه هنوز بررسی نشده. قوانین نوامبر ۲۰۲۶: محتوای قالبی/تکراری، محتوای آزارنده، پرسونای AI در موضوع حساس،
    محتوای بازاستفاده، افشای AI، موسیقی و ادعای کپی‌رایت در Shorts، متادیتای گمراه‌کننده، و قانون ورود YPP از ۱ فوریه ۲۰۲۷.</p></div>`; return; }
  const groups = {};
  q.items.forEach(i => (groups[i.g] = groups[i.g] || []).push(i));
  const disc = q.items.find(i => i.k === 'disclosure');
  const D = { yes: ['warn', 'هنگام آپلود: «Altered or synthetic content» = Yes'], no: ['ok', 'برچسب AI لازم نیست (سبک کارتونی)'], check: ['warn', 'برچسب AI: خودت بررسی کن'] }[q.disclosure] || ['', ''];
  pg.innerHTML = head + `<div class="mu-note ${D[0]}">${ic('info')} <b>${esc(D[1])}</b><span class="faint"> — ${esc(disc ? disc.fix : '')}</span></div>` +
    Object.entries(groups).map(([g, items]) => `<h3 class="lv-h">${esc(g)}</h3><div class="po-list">${items.map(i => `<div class="po-it ${i.s}"><i class="sdot ${i.s === 'ok' ? 'g' : i.s === 'bad' ? 'r' : i.s === 'warn' ? 'y' : ''}"></i>
      <div class="grow"><div class="row" style="gap:8px"><b>${esc(i.t)}</b><span class="faint">${poNum(esc(i.v))}</span></div>${i.fix && i.k !== 'disclosure' ? `<p>${poNum(esc(i.fix))}</p>` : ''}</div></div>`).join('')}</div>`).join('');
}
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-po]'); if (!b || !b.closest('#pg-policy')) return;
  const ai = $('#po-ai') ? $('#po-ai').checked : true;
  const r = await api('/api/policy/do', { id: PO.pid, act: 'run', ai }).catch(() => null);
  if (!r || r.ok === false) toast('⚠️ ' + ((r && r.err) || 'خطا'));
  await poLoad();
});
