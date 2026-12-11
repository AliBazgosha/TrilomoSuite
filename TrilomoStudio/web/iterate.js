/* Trilomo Studio 0.10.5 – trial and error: hooks → scripts → titles / thumbnail text → edit variants, each scored by the
   prediction. Stops after 3 rounds without improvement, at the time cap, or when today's free quota ends (then it continues
   by itself the next day). Every variant is kept here and can be picked. */
'use strict';
const IT = { r: null, timer: 0, open: {} };
const itOn = () => { const p = $('#pg-iterate'); return p && p.classList.contains('on'); };
const IT_ST = [['hooks', 'هوک‌ها', 'bolt', 'چند جمله‌ی اول؛ نمره‌ی محلی (شکاف کنجکاوی، عدد، خطاب، تکرار عنوان) + یک داوری برای همه'],
  ['scripts', 'اسکریپت‌ها', 'pen', 'یک اسکریپت دور هر هوک برتر، بعد نقد ← بازنویسی ← پیش‌بینی روی بهترین'],
  ['titles', 'عنوان و متن تامبنیل', 'image', 'جفت عنوان + متن تامبنیل، هر دور با شکست دادن بهترین قبلی'],
  ['edit', 'تدوین', 'cut', 'شات اول هوک، کلمه‌ی کپشن ۲ ثانیه، ریتم؛ محلی و بدون سهمیه (بعد از کارگردانی)']];
const IT_STATUS = { idle: ['', 'شروع نشده'], running: ['run', 'در حال اجرا'], done: ['ok', 'تمام شد'], paused: ['warn', 'مکث تا فردا'], stopped: ['', 'متوقف شد'], error: ['bad', 'خطا'] };
const IT_WHY = { plateau: '۳ دور بدون بهتر شدن', time: 'سقف زمان', quota: 'سهمیه‌ی رایگان امروز', stopped: 'خودت متوقف کردی' };
const itPct = v => v == null ? '—' : (v >= 0 ? '+' : '') + fa(Math.round((Math.exp(v) - 1) * 100)) + '٪';

PAGES.iterate = async pg => {
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  await itLoad(pg, true);
  clearTimeout(IT.timer);
  const tick = async () => { if (itOn()) await itLoad(pg); IT.timer = setTimeout(tick, IT.r && (IT.r.busy || IT.r.status === 'running') ? 2000 : 12000); };
  IT.timer = setTimeout(tick, 2000);
};

async function itLoad(pg, force) {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('آزمون و خطا روی یک پروژه اجرا می‌شود. یک پروژه را فعال کن.'); return; }
  const r = await api('/api/iterate?id=' + encodeURIComponent(a.id)).catch(() => null);
  if (!r || !r.ok) { if (force) pg.innerHTML = `<div class="card"><p class="sub">${esc((r && r.err) || 'در دسترس نیست')}</p></div>`; return; }
  const sig = JSON.stringify([r.updated, r.busy, r.status, r.chosen, a.id]);
  if (!force && sig === IT.sig) return;
  IT.sig = sig; IT.r = r;
  itDraw(pg);
}

function itDraw(pg) {
  const r = IT.r, o = r.opts || {}, run = r.busy || r.status === 'running', st = IT_STATUS[r.status] || IT_STATUS.idle, pl = r.plan || r.plan_now || {};
  const hist = (r.history || []).filter(h => h.stage === 'scripts' || h.stage === 'titles');
  pg.innerHTML = `
  <div class="card it-hero">
    <div class="grow"><h3>${ic('flask')} آزمون و خطا تا بهترین نتیجه</h3>
      <p class="sub" style="margin:0">هر نسخه با پیش‌بینی نمره می‌گیرد؛ بهترین خودش انتخاب می‌شود و تو هر وقت خواستی نسخه‌ی دیگری را برمی‌داری. فقط مدل‌های رایگان.</p>
      <div class="row" style="margin-top:8px;gap:8px">
        <span class="pill ${st[0]}">${run ? '<span class="spinner" style="width:10px;height:10px"></span> ' : ''}${st[1]}</span>
        ${r.stop_reason && !run ? `<span class="pill">توقف: ${esc(IT_WHY[r.stop_reason] || r.stop_reason)}</span>` : ''}
        ${r.resume_day && r.status === 'paused' ? `<span class="pill">ادامه: ${esc(r.resume_day)} (به وقت آمریکا)</span>` : ''}
        <span class="faint" style="font-size:12px">${r.budget == null ? 'سهمیه: نامعلوم' : 'سهمیه‌ی رایگان مانده‌ی امروز ≈ ' + fa(r.budget) + ' درخواست'} · برنامه: ${fa(pl.hooks || 0)} هوک، ${fa(pl.top || 0)} اسکریپت، تا ${fa(pl.script_rounds || 0)} دور بازنویسی، ${fa(pl.title_rounds || 0)} دور عنوان</span>
      </div>
      ${r.msg ? `<div class="it-msg">${esc(r.msg)}</div>` : ''}
    </div>
    <div style="display:flex;flex-direction:column;gap:6px;align-items:stretch">
      ${run ? `<button class="btn" data-it="stop">${ic('stop')} توقف (بهترین تا الان می‌ماند)</button>` :
      `<button class="btn pri" data-it="start">${ic('play')} ${r.status === 'idle' ? 'شروع' : 'ادامه'}</button>
       ${r.status !== 'idle' ? `<button class="btn sm ghost" data-it="restart">${ic('refresh')} از اول (نسخه‌های قبلی می‌مانند)</button>` : ''}`}
    </div>
  </div>
  ${hist.length > 1 ? itChart(hist) : ''}
  ${IT_ST.map(([k, t, icn, d]) => itStage(r, k, t, icn, d, run)).join('')}
  <details class="card" style="margin-top:14px"><summary style="cursor:pointer"><b>${ic('sliders')} تنظیمات آزمون و خطا</b></summary>
    <div class="grid g2" style="margin-top:10px">
      <div>${[['on', 'در مسیر خودکار، ایستگاه اسکریپت و تدوین با آزمون و خطا'], ['auto_resume', 'وقتی سهمیه تمام شد، فردا خودش ادامه بدهد']].map(([f, l]) =>
        `<div class="row" style="padding:5px 0;flex-wrap:nowrap;gap:10px"><div class="switch ${o[f] ? 'on' : ''}" data-ib="${f}"></div><span style="font-size:13px">${l}</span></div>`).join('')}</div>
      <div>${[['minutes', 'سقف زمان هر اجرا (دقیقه)'], ['plateau', 'توقف بعد از چند دور بدون بهتر شدن'], ['max_hooks', 'حداکثر هوک'], ['top_hooks', 'هوک‌های برتر برای اسکریپت'], ['script_rounds', 'حداکثر دور بازنویسی'], ['title_rounds', 'حداکثر دور عنوان']].map(([f, l]) =>
        `<div class="field" style="display:flex;align-items:center;gap:10px;margin:5px 0"><label style="flex:1;margin:0">${l}</label><input class="inp ltr tnum" style="width:80px" data-in="${f}" value="${o[f]}"></div>`).join('')}</div>
    </div>
    <div class="row"><span class="grow"></span><button class="btn sm pri" data-it="opts">${ic('ok')} ذخیره</button></div>
  </details>`;
  pg.onclick = itClick;
}

function itChart(h) {
  const W = 560, H = 90, vals = h.map(x => x.best), lo = Math.min(...vals, ...h.map(x => x.value ?? x.best)) - 0.02, hi = Math.max(...vals) + 0.02;
  const X = i => 10 + i * (W - 20) / Math.max(1, h.length - 1), Y = v => H - 10 - (v - lo) / Math.max(0.001, hi - lo) * (H - 20);
  return `<div class="card" style="margin-top:14px"><div class="row" style="justify-content:space-between"><h3 style="margin:0">مسیر بهتر شدن</h3><span class="faint" style="font-size:12px">خط = بهترین تا آن دور · نقطه = نسخه‌ی همان دور (توپر = بهتر شد)</span></div>
    <svg viewBox="0 0 ${W} ${H}" class="it-chart" preserveAspectRatio="none"><polyline fill="none" stroke="var(--teal)" stroke-width="2" points="${h.map((x, i) => X(i) + ',' + Y(x.best)).join(' ')}"/>
    ${h.map((x, i) => `<circle cx="${X(i)}" cy="${Y(x.value ?? x.best)}" r="4" fill="${x.improved ? 'var(--acc)' : 'none'}" stroke="var(--acc)" stroke-width="1.5"><title>${x.stage === 'titles' ? 'عنوان' : 'اسکریپت'} دور ${x.round}: ${itPct(x.value ?? x.best)}</title></circle>`).join('')}</svg></div>`;
}

function itStage(r, k, t, icn, d, run) {
  const s = r.stages[k] || { variants: [] }, ch = r.chosen[k] || {}, vs = [...(s.variants || [])].sort((a, b) => (b.value ?? -9) - (a.value ?? -9));
  const showAll = IT.open[k], list = showAll ? vs : vs.slice(0, k === 'edit' ? 6 : 8);
  return `<div class="card it-st" style="margin-top:14px">
    <div class="row" style="gap:10px;flex-wrap:nowrap"><b>${ic(icn)} ${t}</b><span class="faint" style="font-size:12px">${d}</span><span class="grow"></span>
      ${s.variants.length ? `<span class="pill tnum">${fa(s.variants.length)} نسخه</span>` : ''}${s.rounds ? `<span class="pill tnum">${fa(s.rounds)} دور</span>` : ''}${s.plateau ? `<span class="pill tnum">${fa(s.plateau)}/${fa(r.opts.plateau)} بدون بهبود</span>` : ''}
      ${!run && k !== 'hooks' ? `<button class="tb" data-it="again" data-k="${k}" title="یک سری دور دیگر">${ic('refresh')}</button>` : ''}</div>
    ${!vs.length ? `<p class="faint" style="font-size:12.5px;margin:8px 0 0">${k === 'edit' ? 'بعد از کارگردانی (تدوین اولیه) اجرا می‌شود.' : 'هنوز نسخه‌ای ساخته نشده.'}</p>` :
    `<div class="it-list">${list.map(v => itRow(k, v, ch, s.best)).join('')}</div>
     ${vs.length > list.length || showAll ? `<button class="btn sm ghost" data-it="more" data-k="${k}">${showAll ? 'کمتر' : 'همه‌ی ' + fa(vs.length) + ' نسخه'}</button>` : ''}`}
  </div>`;
}

function itRow(k, v, ch, best) {
  const picked = ch.id === v.id, tag = picked ? `<span class="pill ${ch.by === 'user' ? 'ok' : ''}">${ch.by === 'user' ? 'انتخاب تو' : 'انتخاب خودکار'}</span>` : v.id === best ? '<span class="pill">بهترین نمره</span>' : '';
  let body = '';
  if (k === 'hooks') body = `<div class="ltr it-txt">${esc(v.text)}</div><div class="faint">${v.current ? 'هوک فعلی · ' : ''}${v.judge != null ? 'داور ' + fa(v.judge) + '/۱۰ · ' : ''}${esc(v.why || '')}</div>`;
  if (k === 'scripts') body = `<div class="ltr it-txt">${esc(v.hook || '')}</div><div class="faint">${v.parent ? 'بازنویسی دور ' + fa(v.round) + ' از ' + esc(v.parent) : 'اسکریپت تازه دور این هوک'}${v.pred ? ' · بازه ' + fa((v.pred.lo || 0).toLocaleString('en-US')) + ' تا ' + fa((v.pred.hi || 0).toLocaleString('en-US')) + (v.pred.rubric ? ' · داور ' + fa(v.pred.rubric) + '/۱۰' : '') : ''}</div>
    ${(v.applied || []).length ? `<details><summary class="faint" style="cursor:pointer;font-size:11.5px">چه چیزی عوض شد</summary><ul class="ltr" style="font-size:12px;margin:4px 0">${v.applied.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}
    ${(v.critique || []).length ? `<details><summary class="faint" style="cursor:pointer;font-size:11.5px">نقد داور</summary><ul style="font-size:12px;margin:4px 0">${v.critique.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}`;
  if (k === 'titles') body = `<div class="ltr it-txt">${esc(v.title)}</div><div class="faint">${v.thumb ? 'متن تامبنیل: <b class="ltr">' + esc(v.thumb) + '</b> · ' : ''}${v.judge != null ? 'داور ' + fa(v.judge) + '/۱۰ · ' : ''}${esc(v.why || v.angle || '')}</div>`;
  if (k === 'edit') body = `<div class="it-txt">${esc(v.why || '')}</div><div class="faint">${v.img_q != null ? 'کیفیت تصویر شات اول ' + fa(v.img_q) + '/۱۰' : ''}</div>`;
  return `<div class="it-row ${picked ? 'on' : ''}"><span class="it-id ltr">${esc(v.id)}</span><span class="it-val tnum ${(v.value || 0) >= 0 ? 'up' : 'down'}">${itPct(v.value)}</span>
    <div class="grow" style="min-width:0">${body}</div>${tag}
    ${k !== 'hooks' && !picked ? `<button class="btn sm" data-it="pick" data-k="${k}" data-v="${esc(v.id)}">انتخاب</button>` : ''}</div>`;
}

async function itDo(body) { return api('/api/iterate/do', Object.assign({ id: (act() || {}).id }, body)).catch(e => ({ ok: false, err: String(e) })); }

async function itClick(ev) {
  const b = ev.target.closest('[data-it],[data-ib]'); if (!b) return;
  const pg = $('#pg-iterate');
  if (b.dataset.ib) { b.classList.toggle('on'); return; }
  const a = b.dataset.it;
  if (a === 'more') { IT.open[b.dataset.k] = !IT.open[b.dataset.k]; return itDraw(pg); }
  if (a === 'start' || a === 'restart' || a === 'again') {
    const r = await itDo({ act: 'start', stages: a === 'restart' ? ['restart'] : a === 'again' ? [b.dataset.k] : null });
    if (!r.ok) toast('⚠️ ' + (r.err === 'busy' ? 'در حال اجراست' : r.err));
    return itLoad(pg, true);
  }
  if (a === 'stop') { await itDo({ act: 'stop' }); toast('بعد از قدم فعلی متوقف می‌شود'); return itLoad(pg, true); }
  if (a === 'pick') {
    if (b.dataset.k === 'scripts' && !confirm('اسکریپت پروژه با این نسخه عوض شود؟ اگر صدا قبلاً ساخته شده، باید دوباره ساخته شود.')) return;
    const r = await itDo({ act: 'pick', kind: b.dataset.k, vid: b.dataset.v });
    toast(r.ok ? 'انتخاب شد' : '⚠️ ' + (r.err || 'نشد'));
    return itLoad(pg, true);
  }
  if (a === 'opts') {
    const o = {};
    $$('[data-ib]', pg).forEach(i => { o[i.dataset.ib] = i.classList.contains('on'); });
    $$('[data-in]', pg).forEach(i => { const n = parseInt(i.value, 10); if (!isNaN(n)) o[i.dataset.in] = n; });
    const r = await itDo({ act: 'opts', opts: o }); toast(r.ok ? 'ذخیره شد' : '⚠️ ' + r.err); return itLoad(pg, true);
  }
}
