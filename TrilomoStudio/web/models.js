/* Trilomo Studio 0.10 – settings › models: one row per AI task (model chain, daily cap, NVIDIA backup, today's usage)
   + the existing model settings (default Gemini chain, NVIDIA models, image engine, Whisper, ...). Free models only by default. */
'use strict';
const MD = { st: null, dirty: false };
// 1.2.2 one-click «three tiers»: important work on Hydrogen, medium on 3.8, light & fast on Flash-Lite.
// Each chain falls to the next model when the free daily quota of the first is used up.
const MD_TIERS = {
  hy: ['gemini-4-hydrogen', 'gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite'],
  q: ['gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite'],
  f: ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite'],
};
const MD_PRESET = {
  script: 'hy', storyboard: 'hy', pack: 'hy',
  ideas: 'q', factcheck: 'q', jokes: 'q', director: 'q', predict: 'q',
  search: 'f', tagging: 'f', match: 'f', voice_prep: 'f', image_qc: 'f', qa: 'f', other: 'f',
};

/* 1.3.7 GapGPT: your Pro chat quota first for the heavy text tasks, then Gemini. Max 3 chats at once, never Fable,
   every chat the app makes is deleted, no images. */
const GAP_TASK_FA = { script: 'اسکریپت', storyboard: 'استوری‌بورد', director: 'کارگردان', factcheck: 'بازبینی و راستی‌آزمایی', ideas: 'ایده', jokes: 'شوخی', pack: 'عنوان و توضیح', voice_prep: 'آماده‌سازی صدا', match: 'میم برای هر خط', search: 'جست‌وجو و پژوهش', predict: 'پیش‌بینی', other: 'سایر کارهای متنی', image_qc: 'داوری کیفیت تصویر (نیازمند فایل)', tagging: 'برچسب‌زنی تصویر (نیازمند فایل)', qa: 'داوری QA چندرسانه‌ای (نیازمند فایل)' };
const gapTime = t => t ? new Date(t * 1000).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' }) : '';
let GAP_POLL = null;
/* 1.3.11 reasoning effort: per task (next to its model) + which levels each model takes + saved setups («پیش‌تنظیم») */
const GAP_EFF_ALL = ['minimal', 'low', 'medium', 'high', 'xhigh'];
const effFa = (e, g) => ((g && g.effort_fa) || {})[e] || e;
const gapModel = (g, id) => ((g && g.models) || []).find(m => m.id === id);
function mdEffOpts(g, mid, sel) {
  const m = gapModel(g, mid), lv = (m && m.efforts) || [];
  if (!mid) return '<option value="">— (Gemini) —</option>';
  if (!lv.length) return '<option value="">— این مدل انتخاب تلاش ندارد —</option>';
  return `<option value="" ${!sel ? 'selected' : ''}>تلاش: پیش‌فرض سایت</option>` +
    lv.map(e => `<option value="${esc(e)}" ${e === sel ? 'selected' : ''}>تلاش: ${esc(effFa(e, g))}</option>`).join('');
}
function mdGapEff(sel) {               // the model of a task changed -> rebuild its effort menu (keep the level if the new model takes it)
  const box = sel.closest('#mdGap'); const g = MD.st && MD.st.gap; if (!box || !g) return;
  const es = $(`[data-ge="${sel.dataset.gt}"]`, box); if (!es) return;
  const keep = es.value; es.innerHTML = mdEffOpts(g, sel.value, keep);
  if (![...es.options].some(o => o.value === keep)) es.value = '';
  es.disabled = es.options.length < 2;
}
function mdEffRows(g) {
  const src = { custom: '<span class="pill">دستی</span>', site: '<span class="pill ok">✓ دیده‌شده در سایت</span>', guess: '<span class="pill">حدس</span>', '': '<span class="pill">ندارد</span>' };
  return (g.models || []).map(m => {
    const extra = (m.efforts_site || []).filter(e => !GAP_EFF_ALL.includes(e));
    return `<div class="row" data-me="${esc(m.id)}" style="gap:6px;flex-wrap:wrap;align-items:center;padding:5px 0;border-bottom:1px solid var(--line)">
      <b class="ltr" style="min-width:150px;font-size:12.5px">${esc(m.name)}</b>
      ${[...GAP_EFF_ALL, ...extra].map(e => `<button type="button" class="chip ${(m.efforts || []).includes(e) ? 'on' : ''}" data-mel="${esc(e)}" title="${(m.efforts_site || []).includes(e) ? 'سایت این سطح را با این مدل فرستاده ✓' : ''}">${esc(effFa(e, g))}${(m.efforts_site || []).includes(e) ? ' ✓' : ''}</button>`).join('')}
      ${src[m.eff_src || '']}${m.eff_src === 'custom' ? '<button type="button" class="btn ghost" data-mreset style="padding:2px 8px;font-size:11.5px" title="برگشت به حدس برنامه + آنچه از سایت دیده شده">↺</button>' : ''}</div>`;
  }).join('');
}

function mdGapHtml(g) {
  if (!g || g.error) return `<h3>GapGPT</h3><p class="sub">${esc((g && g.error) || 'در دسترس نیست')}</p>`;
  const tk = g.token || {}, br = g.browser || {};
  const tkPill = { ok: '<span class="pill ok">✓ وارد شده</span>', renew: '<span class="pill ok">✓ وارد شده (تمدید خودکار)</span>', expired: '<span class="pill bad">ورود منقضی شده</span>', none: '<span class="pill warn">وارد نشده</span>' }[tk.state] || '';
  const opts = (sel, task) => `<option value="" ${!sel ? 'selected' : ''}>— فقط Gemini —</option>` + (g.models || []).map(m =>
    `<option value="${esc(m.id)}" ${m.id === sel ? 'selected' : ''}>${esc(m.name)}${m.ok ? ' ✓' : ''}${(g.suggest || {})[task] === m.id ? ' *' : ''}</option>`).join('');
  const gapTasks = g.gap_tasks || [...(g.heavy || []), ...(g.optional || [])];
  const rows = gapTasks.map(t => { const mid = (g.routes || {})[t] || '', eo = mdEffOpts(g, mid, (g.efforts || {})[t] || '');
    return `<div class="field md-set"><label>${GAP_TASK_FA[t] || t}${(g.heavy || []).includes(t) ? '' : ' <span class="faint">(انتخابی)</span>'}</label>
    <div class="row" style="gap:6px"><select class="inp ltr grow" data-gt="${t}" onchange="mdGapEff(this)">${opts(mid, t)}</select>
    <select class="inp" data-ge="${t}" style="max-width:170px" ${(eo.match(/<option/g) || []).length < 2 ? 'disabled' : ''}>${eo}</select></div></div>`; }).join('');
  const pre = g.presets || [];
  const today = Object.entries(g.today || {}).map(([m, n]) => `<span class="pill ltr">${esc(m)} · ${fa(n)}</span>`).join('');
  const learning = br.status === 'need_login' || br.status === 'learning';
  return `<div class="row" style="gap:10px;align-items:center;flex-wrap:wrap">
      <div class="switch ${g.on ? 'on' : ''}" data-gap="on"></div>
      <div class="grow"><h3 style="margin:0">انتخاب مدل برای هر کار <span class="faint" style="font-size:12px;font-weight:400">— وظایف متنی: Gemini یا GapGPT</span></h3>
        <div class="faint" style="font-size:11.5px">${br.real_chrome ? 'درخواست و پیوست در حساب GapGPT همین Chrome فرستاده می‌شود و گفت‌وگو در تاریخچه می‌ماند.' : 'مدل پیش‌فرض هر کار را از فهرست زیر انتخاب کن.'}</div></div>
    </div>
    <div class="md-chips" style="margin:10px 0">${br.real_chrome ? '' : tkPill}
      ${g.blocked ? `<span class="pill warn">⏸ سقف پر — تا ${gapTime(g.blocked_until)}</span>` : ''}
      ${g.cool ? `<span class="pill warn" title="${esc(g.cool_cause || '')}">توقف موقت تا ${gapTime(g.cool_until)}</span>` : ''}
      ${g.remaining != null ? `<span class="pill">پیام باقی‌مانده: ${fa(g.remaining)}</span>` : ''}
      ${g.profile && g.profile.plan ? `<span class="pill">پلن: ${esc(g.profile.plan)}${g.profile.valid_until ? ' · تا ' + esc(g.profile.valid_until) : ''}</span>` : ''}
      ${g.pending_delete ? `<span class="pill warn">${fa(g.pending_delete)} چت در صف پاک شدن</span>` : ''}
      <span class="pill ${br.logged ? 'ok' : ''}">Chrome: ${br.logged ? 'متصل' : 'متصل نیست'}</span>
      ${g.lib ? '' : '<span class="pill warn">websocket-client بار اول خودکار نصب می‌شود</span>'}
      ${g.last_ok ? `<span class="pill">آخرین: ${esc(g.last_model)} · ${gapTime(g.last_ok)}${g.last_via && g.last_via !== 'ws' ? ' · از Chrome' : ''}</span>` : ''}
      ${today}</div>
    ${br.msg_fa ? `<p class="sub" style="margin:4px 0 10px">${esc(br.msg_fa)}</p>` : ''}
    ${g.last_err && !g.last_ok ? `<p class="faint ltr" style="font-size:11px;margin:0 0 8px">${esc(g.last_err)}</p>` : ''}
    <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px">
      <b style="font-size:12.5px">پیش‌تنظیم:</b>
      <select class="inp" data-gp="preset" style="min-width:160px">${pre.length ? pre.map(n => `<option value="${esc(n)}" ${n === g.preset ? 'selected' : ''}>${esc(n)}</option>`).join('') : '<option value="">— هنوز چیزی ذخیره نشده —</option>'}</select>
      <button class="btn" data-ga="pload" ${pre.length ? '' : 'disabled'}>بارگذاری</button>
      <button class="btn" data-ga="psave" title="مدل و مقدار تلاش همه‌ی کارها، همین‌طور که الان روی صفحه است، با یک اسم ذخیره می‌شود">💾 ذخیره‌ی همین تنظیم…</button>
      <button class="btn ghost" data-ga="pdel" ${pre.length ? '' : 'disabled'}>حذف</button>
      ${g.preset ? `<span class="pill ok">فعال: ${esc(g.preset)}</span>` : ''}
    </div>
    <div class="grid g2">${rows}</div>
    <details style="margin-top:10px" ${MD.effOpen ? 'open' : ''} ontoggle="MD.effOpen=this.open"><summary style="cursor:pointer;font-size:12.5px"><b>⚙️ مقدار تلاش هر مدل</b> <span class="faint">— کدام مدل در GapGPT انتخاب تلاش دارد و چه سطح‌هایی</span></summary>
      <p class="faint" style="font-size:11.5px;margin:6px 0">روی هر سطح بزن تا روشن/خاموش شود (همه خاموش = این مدل انتخاب تلاش ندارد). «حدس» = پیش‌فرض برنامه؛ «✓» = Chrome ربات دیده که خود سایت این سطح را با این مدل فرستاده. برای یاد دادن: «ورود به GapGPT»، در پنجره مدل و مقدار تلاش را انتخاب کن و «سلام» بفرست. بعد «ذخیره».</p>
      <div data-meff>${mdEffRows(g)}</div></details>
    <div class="row" style="gap:14px;margin-top:8px;flex-wrap:wrap;align-items:center">
      <div class="field md-set" style="margin:0"><label>چت هم‌زمان</label><select class="inp" data-gap="parallel">${[1, 2, 3].map(n => `<option value="${n}" ${n === (g.parallel || 3) ? 'selected' : ''}>${fa(n)}</option>`).join('')}</select></div>
      <div class="field md-set" style="margin:0"><label>ذخیره‌ی پیام برای خودت</label><input class="inp tnum" type="number" min="0" max="300" data-gap="reserve" value="${g.reserve ?? 20}" style="width:90px"></div>
      <div class="row" style="gap:8px"><div class="switch ${g.browser_on !== false ? 'on' : ''}" data-gap="browser"></div><span style="font-size:12.5px">اتصال از طریق Chrome</span></div>
    </div>
    <div class="row" style="margin-top:12px;gap:8px;flex-wrap:wrap">
      ${learning ? `<button class="btn pri" data-ga="learn_done">${ic('ok')} تمام</button>` : `<button class="btn" data-ga="login">${br.real_chrome ? 'اتصال به Chrome' : 'ورود به GapGPT'}</button>`}
      <button class="btn" data-ga="test" ${br.real_chrome ? (br.logged && g.on ? '' : 'disabled') : (tk.state === 'none' ? 'disabled' : '')}>تست ارسال و دریافت</button>
      ${br.real_chrome ? (br.logged ? '<button class="btn ghost" data-ga="disconnect">قطع اتصال Chrome</button>' : '') : '<button class="btn" data-ga="diag">عیب‌یابی</button><button class="btn ghost" data-ga="token">توکن دستی</button>'}
      <span class="faint" style="font-size:11.5px">✓ = شناسه‌ی مدل از خود سایت یاد گرفته شده · * = پیشنهاد</span>
    </div>
    <div id="gapRep" style="margin-top:10px"></div>`;
}

function mdGapCollect(pg) {
  const box = $('#mdGap', pg); if (!box) return null;
  const routes = {};
  $$('[data-gt]', box).forEach(e => routes[e.dataset.gt] = e.value);
  const efforts = {}, model_efforts = {};
  $$('[data-ge]', box).forEach(e => efforts[e.dataset.ge] = e.disabled ? '' : e.value);
  $$('[data-me]', box).forEach(r => { if (r.dataset.reset) model_efforts[r.dataset.me] = null;
    else if (r.dataset.dirty) model_efforts[r.dataset.me] = $$('[data-mel]', r).filter(c => c.classList.contains('on')).map(c => c.dataset.mel); });
  return { on: $('[data-gap=on]', box).classList.contains('on'), browser: $('[data-gap=browser]', box).classList.contains('on'),
    parallel: +$('[data-gap=parallel]', box).value, reserve: +($('[data-gap=reserve]', box).value || 0), routes, efforts, model_efforts };
}

/* 1.3.9 «🩺 عیب‌یابی»: one row per layer + a copyable report (the login token is never in it) */
function mdGapDiag(d) {
  const name = { app: 'برنامه', dns: 'پیدا کردن آدرس (DNS)', tcp: 'اتصال مستقیم', tls: 'گواهی امنیتی (SSL)', https_direct: 'باز شدن سایت · مستقیم',
    https_proxy: 'باز شدن سایت · از پراکسی برنامه', token: 'ورود', device: 'مشخصات دستگاه (از Chrome)', profile: 'حساب و پلن', ws: 'کانال گفت‌وگو', chrome: 'Chrome پشتیبان' };
  return `<div class="card" style="padding:10px 12px;font-size:12.5px">${(d.steps || []).map(s => `<div class="row" style="gap:8px;align-items:flex-start">
    <span>${s.ok ? '✓' : s.k === 'chrome' ? '–' : '✗'}</span><b style="white-space:nowrap">${name[s.k] || esc(s.k)}</b>
    <span class="faint ltr" style="font-size:11.5px;word-break:break-all">${esc(s.info || '')}</span>${s.fa ? `<span>${esc(s.fa)}</span>` : ''}</div>`).join('')}
    <div style="margin-top:8px"><b>${esc(d.verdict || '')}</b></div>
    <textarea class="inp ltr" id="gapDiagTxt" readonly rows="7" style="width:100%;margin-top:8px;font-size:11px;font-family:monospace">${esc(d.text || '')}</textarea>
    <div class="row" style="gap:8px;margin-top:6px"><button class="btn" data-ga="diagcopy">📋 کپی گزارش</button>
    <span class="faint" style="font-size:11.5px">توکن ورود داخل گزارش نیست؛ می‌شود آن را برای عیب‌یابی فرستاد. (همین متن در data/gapgpt_diag.txt هم ذخیره شد)</span></div></div>`;
}

function mdGapReport(rep) {
  const name = { token: 'ورود', profile: 'پلن و سقف', message: 'یک پیام کوتاه', cleanup: 'پاک کردن چت', attachment: 'ارسال پیوست و دریافت پاسخ' };
  return `<div class="card" style="padding:10px 12px;font-size:12.5px">${(rep.steps || []).map(s => `<div class="row" style="gap:8px">${s.ok ? '✓' : '✗'} <b>${name[s.step] || s.step}</b>
    <span class="faint ltr">${s.ok ? esc(typeof s.info === 'object' ? JSON.stringify(s.info) : String(s.info ?? '')).slice(0, 160) : esc(s.err || '')}</span>
    ${s.fa ? `<span>${esc(s.fa)}</span>` : ''}${s.ms != null ? `<span class="faint tnum">${fa((s.ms / 1000).toFixed(1))} ث</span>` : ''}</div>`).join('')}
    <div style="margin-top:6px"><b>${rep.ok ? 'GapGPT آماده است ✓' : 'تست GapGPT کامل نشد؛ جزئیات مرحلهٔ ناموفق را بالا ببین.'}</b></div></div>`;
}

async function mdGapAct(pg, act) {
  const box = $('#mdGap', pg);
  let r;
  if (act === 'token') {
    const a = prompt('توکن دسترسی (access) GapGPT را بچسبان (فقط اگر ورود با Chrome ربات کار نکرد):'); if (!a) return;
    const f = prompt('توکن تمدید (refresh) — اختیاری:') || '';
    r = await api('/api/gap/token', { access: a.trim(), refresh: f.trim() }).catch(() => null);
  } else if (act === 'logout') {
    if (!confirm('ورود GapGPT از این برنامه پاک شود؟ (حساب و چت‌های خودت دست نمی‌خورند)')) return;
    r = await api('/api/gap/logout', {}).catch(() => null);
  } else if (act === 'diag') {
    $('#gapRep', box).innerHTML = '<div class="faint" style="font-size:12px"><span class="spinner" style="width:14px;height:14px;display:inline-block;vertical-align:middle"></span> در حال عیب‌یابی… (هیچ پیامی فرستاده نمی‌شود؛ حداکثر حدود یک دقیقه)</div>';
    r = await api('/api/gap/diag', {}).catch(() => null);
    if (r && r.steps) { $('#gapRep', box).innerHTML = mdGapDiag(r); return; }
  } else if (act === 'diagcopy') {
    const t = $('#gapDiagTxt', box); if (!t) return;
    try { await navigator.clipboard.writeText(t.value); } catch (e) { t.focus(); t.select(); try { document.execCommand('copy'); } catch (e2) { /* selected: Ctrl+C */ } }
    toast('📋 گزارش کپی شد'); return;
  } else if (act === 'psave' || act === 'pload' || act === 'pdel') {
    const cur = ($('[data-gp=preset]', box) || {}).value || '';
    let name = cur;
    if (act === 'psave') {
      name = prompt('اسم این پیش‌تنظیم (مثلاً «کیفیت بالا» یا «صرفه‌جویی»). اگر همین اسم باشد، رویش ذخیره می‌شود:', (MD.st.gap || {}).preset || ''); if (!name || !name.trim()) return;
      const g = mdGapCollect(pg);                       // first keep what is on the screen, then save it under the name
      await api('/api/gap/save', { ...g, keep_preset: true }).catch(() => null);
    } else if (!name) return;
    if (act === 'pdel' && !confirm('پیش‌تنظیم «' + name + '» حذف شود؟')) return;
    r = await api('/api/gap/preset', { op: { psave: 'save', pload: 'load', pdel: 'delete' }[act], name: name.trim() }).catch(() => null);
    if (r && r.ok) toast({ psave: '💾 ذخیره شد: ', pload: '✓ بارگذاری شد: ', pdel: 'حذف شد: ' }[act] + name.trim());
  } else if (act === 'test') {
    if ((MD.st.gap.browser || {}).real_chrome && !confirm('یک پیام آزمایشی کوتاه به حساب GapGPT فرستاده می‌شود و چت در تاریخچه می‌ماند. تست انجام شود؟')) return;
    $('#gapRep', box).innerHTML = '<div class="faint" style="font-size:12px"><span class="spinner" style="width:14px;height:14px;display:inline-block;vertical-align:middle"></span> در حال تست ارسال و دریافت…</div>';
    const sel = $('[data-gt=script]', box);
    r = await api('/api/gap/test', { model: sel ? sel.value : '' }).catch(() => null);
    if (r && r.steps) { if (r.status) MD.st.gap = r.status; box.innerHTML = mdGapHtml(MD.st.gap); $('#gapRep', box).innerHTML = mdGapReport(r); if (r.ok) gapResultReceived(r); return; }
  } else {
    if (act === 'main_chrome') $('#gapRep', box).innerHTML = '<div class="faint" style="font-size:12px"><span class="spinner" style="width:14px;height:14px;display:inline-block;vertical-align:middle"></span> در حال برداشتن ورود GapGPT از Chrome اصلی… (حداکثر حدود یک دقیقه)</div>';
    r = await api('/api/gap/' + act, {}).catch(() => null);
    if (act === 'main_chrome' && r) toast((r.ok ? '' : '⚠️ ') + (r.msg_fa || ''), 6000);
  }
  if (!r || r.ok === false) toast('⚠️ ' + ((r && (r.msg_fa || r.err)) || 'انجام نشد'), 4000);
  const st = await api('/api/models').catch(() => null);
  if (st && st.gap) { MD.st.gap = st.gap; box.innerHTML = mdGapHtml(st.gap); }
  mdGapPoll(pg);
}

function mdGapPoll(pg) {
  clearInterval(GAP_POLL);
  const b = (MD.st.gap || {}).browser || {};
  if (b.status !== 'need_login' && b.status !== 'learning') return;
  GAP_POLL = setInterval(async () => {
    const box = $('#mdGap', pg);
    if (!box || !document.body.contains(box)) return clearInterval(GAP_POLL);
    const st = await api('/api/models').catch(() => null);
    if (!st || !st.gap) return;
    const keep = mdGapCollect(pg);
    MD.st.gap = st.gap; box.innerHTML = mdGapHtml(st.gap);
    if (keep) Object.entries(keep.routes).forEach(([t, v]) => { const e = $(`[data-gt="${t}"]`, box); if (e) { e.value = v; mdGapEff(e); } });
    if (keep) Object.entries(keep.efforts || {}).forEach(([t, v]) => { const e = $(`[data-ge="${t}"]`, box); if (e && [...e.options].some(o => o.value === v)) e.value = v; });
    const s2 = (st.gap.browser || {}).status;
    if (s2 !== 'need_login' && s2 !== 'learning') clearInterval(GAP_POLL);
  }, 4000);
}

PAGES.models = async pg => {
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  const r = await api('/api/models').catch(() => null);
  if (!r || r.ok === false || !r.tasks) {
    pg.innerHTML = `<div class="card proj-cta"><div class="pc-ic">${ic('cpu')}</div><div class="grow"><h3>هسته‌ی محتوا هنوز روشن نشده</h3><p class="sub" style="margin:0">${esc((r && r.msg) || 'چند ثانیه بعد دوباره باز کن.')}</p></div><button class="btn" data-go="settings" data-tab="1">${ic('refresh')} دوباره</button></div>`;
    return;
  }
  MD.st = r; MD.dirty = false;
  mdDraw(pg);
  mdGapPoll(pg);
};

function mdChip(m, n) {
  const c = (MD.st.catalog || {})[m] || {};
  const paid = c.free === false;
  return `<span class="pill ltr ${paid ? 'bad' : ''}" title="${paid ? 'پولی' : c.rpd ? 'سهمیه‌ی رایگان حدود ' + c.rpd + ' درخواست در روز برای هر کلید' : 'مدل ناشناخته (ممکن است پولی باشد)'}">${esc(m.replace(/^nvidia\//, '⚡ '))}${n != null ? ' · ' + fa(n) : ''}</span>`;
}

function mdDraw(pg) {
  const r = MD.st, st = r.settings || {};
  const free = st.free_only ? st.free_only.v !== false : true;
  const u = r.usage || {};
  const field = (k) => {
    const s = st[k]; if (!s) return '';
    let inp;
    if (s.type === 'bool') inp = `<div class="switch ${s.v ? 'on' : ''}" data-ms="${k}"></div>`;
    else if (s.type === 'choice') inp = `<select class="inp" data-ms="${k}">${s.choices.map(c => `<option value="${c}" ${c === s.v ? 'selected' : ''}>${({ auto: 'خودکار (Flow، بعد اپ Gemini)', flow: 'فقط Flow', gemini: 'فقط اپ Gemini' })[c] || c}</option>`).join('')}</select>`;
    else inp = `<input class="inp ltr" data-ms="${k}" value="${esc(Array.isArray(s.v) ? s.v.join(', ') : (s.v || ''))}">`;
    return `<div class="field md-set"><label>${esc(s.fa)}</label>${inp}</div>`;
  };
  clearInterval(GAP_POLL);
  pg.innerHTML = `
  <div class="md-head card">
    <div class="grow"><h3>${ic('cpu')} مدل هر کار</h3>
      <p class="sub" style="margin:0">برای هر کار یک زنجیره‌ی مدل (اولی اول، اگر سهمیه‌اش تمام شد بعدی)، سقف روزانه و پشتیبان NVIDIA. خالی = همان پیش‌فرض قبلی. شمارش با روز گوگل (به وقت آمریکا) صفر می‌شود.</p></div>
    <div class="md-kpis">
      <div><b class="tnum">${fa(u.n || 0)}</b><small>درخواست Gemini امروز</small></div>
      <div><b class="tnum">${fa(r.n_keys || 0)}</b><small>کلید Gemini</small></div>
      <div><b>${r.nvidia ? '✓' : '—'}</b><small>کلید NVIDIA</small></div>
    </div>
  </div>
  <div class="card" id="mdGap" style="margin-top:12px">${mdGapHtml(r.gap)}</div>
  <div class="row" style="margin:10px 0 14px;gap:10px"><div class="switch ${free ? 'on' : ''}" data-ms="free_only"></div><div><b style="font-size:13px">فقط مدل‌های رایگان</b><div class="faint" style="font-size:11.5px">مدل‌های پولی (قرمز) هرگز صدا زده نمی‌شوند، حتی اگر در زنجیره باشند.</div></div></div>
  <div class="card" style="padding:0;overflow:auto">
  <table class="md-tbl"><thead><tr><th>کار</th><th>زنجیره‌ی مدل</th><th>سقف روزانه</th><th>NVIDIA</th><th>امروز</th></tr></thead><tbody>
  ${r.tasks.map(t => `<tr data-task="${t.id}">
    <td><b>${esc(t.fa)}</b><div class="faint ltr" style="font-size:11px">${t.id}${t.kind === 'vision' ? ' · تصویر' : ''}</div>${t.gap && r.gap && r.gap.on ? `<div class="md-chips"><span class="pill ok ltr" title="اول GapGPT، اگر نشد این زنجیره">GapGPT · ${esc(((r.gap.models || []).find(m => m.id === t.gap) || {}).name || t.gap)}</span></div>` : ''}</td>
    <td><input class="inp ltr" data-f="chain" value="${esc((t.chain || []).join(', '))}" placeholder="${esc((t.default || []).join(', '))}"><div class="md-chips">${(t.chain && t.chain.length ? t.chain : t.default || []).map(m => mdChip(m)).join('')}</div></td>
    <td><input class="inp ltr tnum" data-f="cap" type="number" min="0" value="${t.cap || ''}" placeholder="بی‌سقف" style="width:96px"></td>
    <td><div class="switch ${t.nim !== false ? 'on' : ''}" data-f="nim" title="${t.kind === 'vision' ? 'NVIDIA فقط متن می‌فهمد؛ برای کارهای تصویری استفاده نمی‌شود' : 'اگر Gemini جواب نداد'}"></div></td>
    <td>${t.used_n ? `<div class="md-chips">${Object.entries(t.used || {}).map(([m, n]) => mdChip(m, n)).join('')}</div>${t.cap ? `<div class="abar" style="margin-top:4px"><i style="width:${Math.min(100, Math.round(100 * t.used_n / t.cap))}%"></i></div>` : ''}` : '<span class="faint">—</span>'}</td>
  </tr>`).join('')}
  </tbody></table></div>
  <div class="card" style="margin-top:14px"><h3>تنظیمات دیگر مدل‌ها</h3><p class="sub">همان مقدارهای قبلی، بدون تغییر منتقل شده‌اند.</p>
    <div class="grid g2">${['gemini_models', 'nim_models', 'nim_fallback', 'img_engine', 'gem_models', 'whisper_model', 'whisper_model_cpu', 'vs_qa_model', 'cutout_model'].map(field).join('')}</div></div>
  ${r.last && r.last.model ? `<p class="faint" style="font-size:12px;margin-top:10px">آخرین درخواست: <span class="ltr">${esc(r.last.model)}</span>${r.last.task ? ' · کار: ' + esc(r.last.task) : ''}</p>` : ''}
  <div class="row" style="margin-top:16px"><button class="btn pri" id="mdSave">${ic('ok')} ذخیره</button><button class="btn" id="mdTiers" title="مهم: Hydrogen · متوسط: 3.8 · سبک و سریع: 3.5 Flash-Lite">💎✨⚡ تقسیم سه‌سطحی</button><button class="btn ghost" id="mdReset">همه به پیش‌فرض</button><span class="faint" style="font-size:12px">ذخیره روی کار بعدی اثر می‌کند؛ لازم نیست برنامه را ببندی.</span></div>`;
  pg.onclick = async ev => {
    const sw = ev.target.closest('.switch'); if (sw) sw.classList.toggle('on');
    const mel = ev.target.closest('[data-mel]');
    if (mel) {                                        // 1.3.11 effort levels of one model
      const row = mel.closest('[data-me]'); mel.classList.toggle('on'); row.dataset.dirty = '1'; delete row.dataset.reset;
      const m = gapModel(MD.st.gap, row.dataset.me);
      if (m) { m.efforts = $$('[data-mel]', row).filter(c => c.classList.contains('on')).map(c => c.dataset.mel); m.eff_src = 'custom'; }
      $$('#mdGap [data-gt]', pg).forEach(s2 => { if (s2.value === row.dataset.me) mdGapEff(s2); });
      return;
    }
    const mr = ev.target.closest('[data-mreset]');
    if (mr) { const row = mr.closest('[data-me]'); row.dataset.reset = '1'; delete row.dataset.dirty; row.style.opacity = '.55'; mr.textContent = '↺ بعد از ذخیره'; return; }
    const ga = ev.target.closest('[data-ga]'); if (ga) { ga.disabled = true; try { await mdGapAct(pg, ga.dataset.ga); } finally { ga.disabled = false; } return; }
    if (ev.target.closest('#mdReset')) { if (!confirm('زنجیره و سقف همه‌ی کارها پاک شود (برگشت به پیش‌فرض)؟')) return; $$('.md-tbl input', pg).forEach(i => i.value = ''); $$('.md-tbl .switch', pg).forEach(s => s.classList.add('on')); }
    if (ev.target.closest('#mdTiers')) {
      if (!confirm('💎 کارهای مهم (اسکریپت، استوری‌بورد، عنوان و توضیح) → Hydrogen\n✨ کارهای متوسط (ایده، راستی‌آزمایی، شوخی، کارگردان، پیش‌بینی) → 3.8 Flash\n⚡ کارهای سبک (جست‌وجو، برچسب، متن صدا، داورها) → 3.5 Flash-Lite\n\nاگر سهمیه‌ی روزانه‌ی مدل اول تمام شود، خودکار مدل بعدی زنجیره استفاده می‌شود. سقف‌ها و NVIDIA دست نمی‌خورند. اعمال و ذخیره شود؟')) return;
      $$('tr[data-task]', pg).forEach(tr => { const t = MD_PRESET[tr.dataset.task]; if (t) $('[data-f=chain]', tr).value = MD_TIERS[t].join(', '); });
      $('#mdSave', pg).click();
      return;
    }
    if (ev.target.closest('#mdSave')) {
      const routes = {};
      $$('tr[data-task]', pg).forEach(tr => {
        routes[tr.dataset.task] = { chain: $('[data-f=chain]', tr).value, cap: +($('[data-f=cap]', tr).value || 0), nim: $('[data-f=nim]', tr).classList.contains('on') };
      });
      const settings = {};
      $$('[data-ms]', pg).forEach(e => { const k = e.dataset.ms; settings[k] = e.classList.contains('switch') ? e.classList.contains('on') : e.value; });
      const gap = mdGapCollect(pg);
      const r2 = await api('/api/models/save', { routes, settings, ...(gap ? { gap } : {}) }).catch(() => null);
      if (r2 && r2.ok) { MD.st = r2; mdDraw(pg); toast('✓ مدل‌ها ذخیره شد'); } else toast('⚠️ ذخیره نشد: ' + ((r2 && (r2.msg || r2.err)) || ''));
    }
  };
}
