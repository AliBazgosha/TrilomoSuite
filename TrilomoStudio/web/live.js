/* Trilomo 1.1 – «لایه‌ها، ریگ و زنده»: every shot as moving layers.
   Environment cards (live loop from Flow or local), shot cards (green · transparent · rig · live), redo, settings. */
'use strict';
const LV = { st: null, pid: '', timer: 0, sig: '', busy: false };
const lvOn = () => { const p = $('#pg-live'); return p && p.classList.contains('on'); };

PAGES.live = async pg => {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('لایه‌ها مال یک پروژه است. یک پروژه بساز یا فعالش کن.'); return; }
  if (LV.pid !== a.id) { LV.sig = ''; pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>'; }
  LV.pid = a.id;
  await lvLoad();
  lvTick();
};
function lvTick() {
  clearTimeout(LV.timer);
  const fast = LV.st && LV.st.job && LV.st.job.running && LV.st.job.kind === 'live';
  LV.timer = setTimeout(async () => { if (lvOn()) await lvLoad(); lvTick(); }, fast ? 1500 : 7000);
}
async function lvLoad() {
  const r = await api('/api/live?id=' + encodeURIComponent(LV.pid)).catch(() => null);
  if (!r || !r.ok) { if (r && r.err === 'noproject') $('#pg-live').innerHTML = aqNoProj('پروژه پیدا نشد.'); return; }
  const was = LV.st;
  LV.st = r;
  const wj = was && was.job, j = r.job;
  if (wj && wj.running && wj.kind === 'live' && j && !j.running) toast(j.err ? '⚠️ لایه‌ها: ' + j.err : (j.msg || '✓ لایه‌ها آماده شد'), 6000);
  if (wj && wj.running && wj.kind === 'sheet_rig' && j && !j.running) {
    toast(j.err ? '⚠️ ' + j.err : 'ریگ پوزهای شیت آماده شد؛ حالا ساخت لایه‌ها را بزن.', 6000);
  }
  const sig = JSON.stringify([r.shots, r.envs, r.opts, r.flow, r.sheet_poses, r.character_sheet_url, j && [j.running, j.msg, j.pct, j.kind, j.err, j.shot_failures]]);
  if (sig !== LV.sig && lvOn()) { LV.sig = sig; lvDraw(); }
}
const LV_HOW = { sheet: 'از پوز تأییدشدهٔ شیت', green: 'از نسخه‌ی سبز', 'green+ml': 'سبز + مدل جداکننده', ml: 'مدل جداکننده', photoshop: 'از فتوشاپ' };
const LV_VIEWS = { front: 'روبه‌رو', '3q_left': 'سه‌رخ چپ', '3q_right': 'سه‌رخ راست', profile_left: 'نیم‌رخ چپ', profile_right: 'نیم‌رخ راست', back: 'پشت' };
const LV_PLATE = { loop: 'پس‌زمینه‌ی زنده (Flow)', zones: 'پس‌زمینه‌ی زنده‌ی آرام: فقط درخت، آب، ابر و غبار تکان می‌خورند', env: 'برگه‌ی محیط', repair: 'ترمیم همان عکس', background: 'پس‌زمینه‌ی ثابت' };
function lvSw(k, on, label, hint) {
  return `<label class="lv-opt" title="${esc(hint || '')}"><span class="switch${on ? ' on' : ''}" data-lvo="${k}"></span><span><b>${esc(label)}</b>${hint ? `<small>${esc(hint)}</small>` : ''}</span></label>`;
}
function lvDraw() {
  const pg = $('#pg-live'), r = LV.st; if (!pg || !r) return;
  const keep = pg.scrollTop, o = r.opts || {}, fl = r.flow || {}, j = r.job && r.job.kind === 'live' ? r.job : null;
  const total = r.shots.length, nReady = r.shots.filter(s => s.ready).length, nFace = r.shots.filter(s => s.face).length;
  const nLoop = r.envs.filter(e => e.loop).length;
  const sheetBusy = r.job && r.job.kind === 'sheet_rig' && r.job.running;
  const sheetCard = `<div class="card lv-set"><div class="row"><h3>ریگ مشترک کاراکترشیت</h3><span class="grow"></span>
    <span class="pill">${fa((r.sheet_poses || []).length)} پوز تأییدشده</span>
    <button class="btn sm" data-lv="sheet" ${!r.character_sheet_url || sheetBusy ? 'disabled' : ''}>${sheetBusy ? 'در حال ساخت ریگ…' : 'انتخاب پوزهای شیت'}</button></div>
    <p class="faint">${r.character_sheet_url ? 'دور هر پوزِ تمام‌قد کادر بکش و جهتش را ثبت کن. ریگ بدن و کیت چهرهٔ هر پوز در شات‌های هم‌زاویه استفاده می‌شود.' : 'ابتدا تصویر مرجع شخصیت (۰۰) را در استوری‌بورد بساز.'}</p></div>`;
  const head = `<div class="sb-top"><h2>لایه‌ها، ریگ و پس‌زمینه‌ی زنده</h2>
    <span class="pill ${total && nReady === total ? 'ok' : total ? 'warn' : ''}">${fa(nReady)} از ${fa(total)} شات آماده‌اند</span>
    <span class="pill">${fa(nFace)} چهره‌ی ریگ‌شده</span><span class="pill">${fa(nLoop)} پس‌زمینه‌ی زنده</span>
    <span class="grow"></span>
    <button class="btn sm" data-lv="facepass" ${nFace ? '' : 'disabled'} title="همه‌ی شات‌ها یکی‌یکی: چشم، ابرو و دهان با کیبورد">🎭 پاس چهره</button>
    ${j && j.running ? `<button class="btn sm" disabled><span class="spinner sm"></span> در حال ساخت…</button>` :
      `<button class="btn sm pri" data-lv="build">${ic('spark')} ساخت لایه‌ها</button><button class="btn sm ghost" data-lv="force" title="همه از نو (فایل‌های قبلی بازنویسی می‌شوند)">${ic('refresh')} همه از نو</button>`}
  </div>`;
  const live = j && j.running ? `<div class="fa-live"><div class="fa-anim"><i class="r1"></i><i class="r2"></i><div class="core">${ic('image')}</div></div>
    <div class="grow"><h3>ساخت لایه‌ها</h3><p class="fa-msg">${esc(j.msg || '')}<span class="dots"></span></p><div class="abar"><i style="width:${Math.max(3, j.pct || 0)}%"></i></div></div></div>` : '';
  const why = [];
  if (r.shots.some(s => s.puppet && s.puppet.face && s.puppet.face_by === 'head')) why.push('در چند شات کیت چهره فقط از روی جعبه‌ی سر چیده شده (چشم/ابرو/دهان روی صورت اندازه‌گیری نشد)؛ با «چهره» جایش را درست کن.');
  if (j && !j.running && (j.err || j.build_ok === false)) why.push(j.err || j.msg);
  if (!r.ml && r.shots.some(s => s.char && !s.sheet_rig)) why.push('برای شات‌های بدون ریگ شیت، از کروما، فتوشاپ یا مدل جداکنندهٔ محلی استفاده کن.');
  if (fl.loop_why) why.push('Flow: ' + fl.loop_why);
  const envs = r.envs.length ? `<h3 class="lv-h">${ic('film')} محیط‌ها</h3><div class="lv-envs">${r.envs.map(e => `<div class="lv-env">
      <div class="im">${e.loop_url ? `<video src="${e.loop_url}" muted loop autoplay playsinline></video>` : e.sheet_url ? `<img src="${e.sheet_url}" alt="">` : ic('image')}</div>
      <div class="t"><b>${esc(e.name)}</b><span class="faint ltr">${esc(e.label)}</span><span class="grow"></span>
        <span class="pill ${e.loop ? 'ok' : ''}">${e.loop ? (e.loop_by === 'flow' ? 'زنده · Flow' : 'زنده · محلی') : e.uses >= 2 ? 'هنوز ثابت' : 'ثابت (یک شات)'}</span></div>
      <small class="faint">${fa(e.uses)} شات از این محیط استفاده می‌کنند${e.amb ? ' · صدای محیط هم دارد' : ''}</small></div>`).join('')}</div>` : '';
  const card = s => {
    const st = [];
    const actors = s.actors?.length ? s.actors : [{id: '', view: s.dir?.view || 'front', pose: s.sheet_pose}];
    const castName = actor => r.characters?.find(item => item.id === actor)?.name || actor || 'شخصیت';
    const pick = s.char && (o.live_puppet || s.actors?.length) ? actors.map(actor => {
      const eligible = (r.sheet_poses || []).filter(pose => pose.view === actor.view && (pose.actor || 'lead') === (actor.id || 'lead'));
      return eligible.length ? `<label>${esc(castName(actor.id))} <select data-lv-pose="${esc(s.key)}" data-actor="${esc(actor.id)}">${eligible.map((pose, index) => `<option value="${esc(pose.id)}" ${pose.id === actor.pose ? 'selected' : ''}>${esc((pose.name || `${LV_VIEWS[pose.view]} ${fa(index + 1)}`) + (pose.derived_from ? ' · مفصل اصلاح‌شده' : ''))}</option>`).join('')}</select></label>` : `<p class="faint">${esc(castName(actor.id))}: پوز ${esc(LV_VIEWS[actor.view] || '')} را تأیید کن.</p>`;
    }).join(' ') + (s.face_editors || []).map(editor => `<button class="btn sm ghost" data-lv-face="${esc(s.key)}" data-actor="${esc(editor.actor)}">چهره · ${esc(castName(editor.actor))}</button>`).join(' ') : '';
    st.push(`<span class="lv-st ${s.green_edit || s.green_gen ? 'ok' : ''}" title="نسخه‌ی پس‌زمینه‌سبز برای فتوشاپ">${ic('brush')} سبز</span>`);
    st.push(`<span class="lv-st ${s.subject ? 'ok' : ''}" title="${esc(LV_HOW[s.how] || '')}">${ic('cut')} شفاف</span>`);
    st.push(`<span class="lv-st ${s.face ? 'ok' : s.char ? '' : 'na'}" title="${s.face ? esc((s.parts || []).join(' · ')) : s.char ? 'چهره‌ی کارتونی پیدا نشد' : 'این شات کاراکتر ندارد'}">${ic('eye')} ریگ</span>`);
    st.push(`<span class="lv-st ${s.plate_from === 'loop' || s.plate_from === 'zones' ? 'ok' : s.plate ? 'half' : ''}" title="${esc(LV_PLATE[s.plate_from] || '')}">${ic('pulse')} زنده</span>`);
    if (typeof s.scene_ready === 'boolean') st.push(`<span class="lv-st ${s.scene_ready ? 'ok' : 'half'}">${s.scene_ready ? (s.depth_planes ? 'سه عمق آماده است' : 'صحنه آماده است') : 'صحنه نیاز به ساخت دارد'}${s.maps_planned && s.scene_ready ? ' · مپ‌های دوبعدی' : ''}</span>`);
    const planeNames = {foreground: 'پیش‌زمینه', midground: 'میان‌زمینه', background: 'پس‌زمینه'};
    const planeLinks = Object.entries(s.plane_urls || {}).map(([role, url]) => `<a class="lv-st ok" href="${esc(url)}" target="_blank" rel="noopener">${planeNames[role]}</a>`).join(' ');
    if (planeLinks) st.push(planeLinks);
    if (s.pose_count) st.push(`<span class="lv-st ${s.pose_count === s.pose_ready ? 'ok' : 'half'}">پوز تکمیلی ${fa(s.pose_ready)} از ${fa(s.pose_count)}</span>`);
    if (s.puppet) st.push(`<span class="lv-st ok" title="${esc(s.puppet.plan_fa + ' · ' + fa(s.puppet.parts.length) + ' قطعه' + (s.puppet.face ? ' · کیت چهره' : ''))}">🦴 عروسک</span>`);
    if (s.puppet && s.puppet.face && s.puppet.face_by === 'head') st.push(`<span class="lv-st half" title="روی صورت نشانه‌ای برای چشم/ابرو/دهان پیدا نشد؛ کیت از روی جعبه‌ی سر چیده شد. با «چهره» جابه‌جایش کن.">🎯 جای چشم را بررسی کن</span>`);
    const thumbs = [['full_prev', 'پیش‌نمایش کامل'], ['face_prev', 'چهره'], ['src', 'شات'], ['green_edit', 'سبز (ویرایش)'], ['green_gen', 'سبز (جدا)'], ['subject', 'شخصیت جدا'], ['plate', 'پس‌زمینه‌ی خالی']]
      .filter(([k]) => s[k + '_url']).map(([k, t]) => `<a class="lv-th${k === 'subject' ? ' chk' : ''}" href="${s[k + '_url']}" target="_blank" title="${t}"><img src="${s[k + '_url']}" alt=""><i>${t}</i></a>`).join('')
      + (s.living_url ? `<a class="lv-th" href="${s.living_url}" target="_blank" title="پس‌زمینه‌ی زنده‌ی آرام"><video src="${s.living_url}" muted loop autoplay playsinline></video><i>زنده</i></a>` : '');
    return `<div class="lv-card"><div class="lv-ths">${thumbs || `<div class="lv-th none">${ic('image')}<i>تصویر ندارد</i></div>`}</div>
      <div class="t"><b>${/^shot_\d+$/.test(s.key) ? 'شات ' + fa(+s.key.slice(5)) : esc(s.key)}</b>${s.env ? `<span class="faint ltr">${esc(s.env)}</span>` : ''}<span class="grow"></span>
        ${s.src && !(j && j.running) ? (s.ready ? `<button class="tb" data-lv="redo" data-k="${esc(s.key)}" title="لایه‌های همین شات از نو">${ic('refresh')}</button>` :
          `<button class="btn sm ghost" data-lv="one" data-k="${esc(s.key)}" ${s.build_issue ? 'disabled' : ''}>ساخت همین شات</button>`) : ''}</div>
      <div class="lv-sts">${st.join('')}</div>
      ${s.build_issue || (j && j.shot_failures && j.shot_failures[s.key]) ? `<p class="sb-err">${esc(s.build_issue || j.shot_failures[s.key])}</p>` : ''}
      ${s.dir_fa ? `<small class="faint lv-dir">🎥 ${esc(s.dir_fa)}</small>` : ''}
      ${pick}
      ${s.depth_planes && s.src ? `<details class="sb-direction"><summary>اصلاح ماسک‌های عمق</summary><p class="faint">فایل JSON با کلید layers: برای هر ناحیه role برابر foreground یا midground و polygon شامل مختصات نرمال‌شدهٔ [x,y].</p><input type="file" accept=".json,application/json" data-lv-plane="${esc(s.key)}"></details>` : ''}
      ${s.puppet ? `<button class="btn sm" data-lv="pup" data-k="${esc(s.key)}">🦴 مفصل‌ها و حرکت (ویرایش با نوشتن)</button>` : ''}
      ${s.zones && s.zones.src_url ? `<button class="btn sm ghost lv-zbtn" data-lv="zones" data-k="${esc(s.key)}" title="جاهایی از پس‌زمینه که آرام تکان می‌خورند؛ با قلم‌مو درستش کن${s.zones.shared_from ? ' · مشترک با شات‌های دیگرِ همین محیط' : ''}">🌿 ناحیه‌های متحرک ${zeSum(s.zones)}</button>` : ''}</div>`;
  };
  const opts = `<div class="card lv-set"><h3>${ic('sliders')} تنظیمات</h3><div class="lv-opts">
      ${lvSw('live_on', o.live_on, 'شات‌های زنده در رندر', 'پلک، مردمک، ابرو، دهان، نفس، تکان سر و پس‌زمینه‌ی متحرک')}
      ${lvSw('live_rig', o.live_rig, 'ریگ چهره', 'چشم، مردمک، ابرو و دهان کارتونی لایه‌ی جدا می‌شوند')}
      ${lvSw('live_talk', o.live_talk, 'لب‌خوانی', 'دهان با بلندی صدای راوی باز و بسته می‌شود')}
      ${lvSw('live_depth_planes', o.live_depth_planes, 'سه عمق محیط', 'پیش‌زمینه و میان‌زمینهٔ شفاف روی پس‌زمینهٔ کامل')}
      ${lvSw('live_surface_maps', o.live_surface_maps, 'مپ‌های تکمیلی متریال', 'اختیاری؛ نور و سایه بدون مپ هم در خروجی نهایی اعمال می‌شود')}
      ${lvSw('live_pose_variants', o.live_pose_variants, 'تصاویر پوز تکمیلی', 'اختیاری؛ برای مسیر قدیمی بدون ریگ کاراکترشیت')}
      ${lvSw('live_flow_loops', o.live_flow_loops, 'ویدئوی پس‌زمینه از Flow', 'اختیاری؛ از سهمیهٔ Flow استفاده می‌کند')}
      ${lvSw('live_zones', o.live_zones, 'پس‌زمینه‌ی زنده‌ی آرام (۱.۵.۱۰)', 'فقط درخت و گیاه کمی تکان می‌خورند، آب بین ۴ حالت خیلی شبیه آرام عوض می‌شود، ابر کمی جابه‌جا می‌شود، چند ذره‌ی غبار؛ بقیه ثابت. همین فایل به افتر هم می‌رود.')}
      ${lvSw('live_zones_ai', o.live_zones_ai, 'پیدا کردن ناحیه‌ها با Gemini', 'یک بار برای هر محیط؛ بعد با قلم‌مو درستش کن. خاموش = حدس از روی رنگ')}
      ${lvSw('live_scene_masks', o.live_scene_masks, 'آماده‌سازی صحنه با Gemini هنگام ساخت لایه‌ها', 'برای شات‌های جداشده، عکس مرجع به Gemini می‌رود تا مرز پوشاننده و متریال‌ها را پیشنهاد کند. یک صحنهٔ موجود جایگزین نمی‌شود.')}
      <label class="lv-opt"><span><b>شدت حرکت پس‌زمینه</b><small>کم = تقریباً نامحسوس</small></span>
        <select data-lvf="live_zone_strength">${[[0.5, 'خیلی کم'], [1, 'کم (پیشنهادی)'], [1.5, 'متوسط']].map(([v, t]) => `<option value="${v}"${+(o.live_zone_strength || 1) === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
      ${lvSw('live_local_loops', o.live_local_loops, 'پس‌زمینه‌ی زنده‌ی محلی (روش قدیمی)', 'فقط وقتی «پس‌زمینه‌ی زنده‌ی آرام» خاموش است: تنفس دوربین، نور و ذرات روی برگه‌ی محیط')}
      ${lvSw('live_ml', o.live_ml, 'مدل جداکننده‌ی محلی', r.ml ? 'BiRefNet نصب است' : 'نصب نیست')}
      ${lvSw('live_puppet', o.live_puppet, 'عروسک مفصل‌دار (۱.۵)', 'سر، گردن، شانه، آرنج، مچ، کمر، زانو و مچ پا جدا می‌شوند + کیت چهره‌ی کامل؛ با نوشتن هم ویرایش می‌شود')}
      ${lvSw('live_ai_joints', o.live_ai_joints, 'تشخیص مفصل با هوش مصنوعی', 'Gemini نوع بدن و جای مفصل‌ها را از روی عکس پیدا می‌کند؛ بعد خودت می‌توانی جابه‌جا کنی')}
      ${lvSw('live_auto_poses', o.live_auto_poses, 'پیدا کردن خودکار پوزهای شیت', 'وقتی کادر پوزها را دستی نکشیده‌ای، ربات خودش پوزهای تمام‌قد شیت را پیدا و تأیید می‌کند تا حالت خودکار هم ریگ بسازد. هر پوز بعداً قابل اصلاح است.')}
      ${lvSw('live_limbs', o.live_limbs, 'حرکت دست‌ها (روش قدیمی)', 'فقط وقتی عروسک خاموش است')}
    </div><div class="lv-opts">
      <label class="lv-opt"><span><b>نسخه‌ی سبز در Flow</b><small>هر تصویر یک نسخه‌ی پس‌زمینه‌سبز هم می‌گیرد (کردیت تصویر بیشتر)</small></span>
        <select data-lvf="flow_green">${[['both', 'هر دو روش'], ['edit', 'فقط ویرایش همان عکس'], ['gen', 'فقط ساخت جدا'], ['off', 'خاموش']].map(([v, t]) => `<option value="${v}"${fl.flow_green === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
      <label class="lv-opt"><span><b>لوپ Flow در هر ویدیو</b><small>Veo 3.1 Lite · ۸ ثانیه · ۷۲۰p · هر لوپ ۱۰ کردیت</small></span>
        <select data-lvf="loop_cap">${[0, 1, 2, 3, 4, 5].map(v => `<option value="${v}"${+fl.loop_cap === v ? ' selected' : ''}>${v ? fa(v) + ' لوپ' : 'خاموش'}</option>`).join('')}</select></label>
      <label class="lv-opt"><span><b>سقف تصویر هر استوری‌بورد</b><small>شیت شخصیت + شیت محیط‌ها + شات‌ها + کارهای تکمیلی. پیش‌فرض ۲۰. کارهای تزئینی اول حذف می‌شوند؛ عکس و مرجع هیچ‌وقت.</small></span>
        <select data-lvf="img_budget">${[8, 10, 12, 15, 20, 25, 30, 40].map(v => `<option value="${v}"${+(fl.img_budget || 20) === v ? ' selected' : ''}>${fa(v)} عکس</option>`).join('')}</select></label>
      <label class="lv-opt"><span><b>بودجه‌ی روزانه‌ی لوپ</b><small>${fl.day != null ? `امروز ${fa(fl.day)} از ${fa(fl.budget)} کردیت` : 'از ۵۰ کردیت رایگان روزانه'}</small></span>
        <select data-lvf="flow_loop_daily">${[10, 20, 30, 40, 50].map(v => `<option value="${v}"${+fl.flow_loop_daily === v ? ' selected' : ''}>${fa(v)} کردیت</option>`).join('')}</select></label>
      ${lvSw('flow_loop_peak_skip', fl.flow_loop_peak_skip !== false, 'ساعت شلوغ Flow رد شود', '۱۷:۳۰ تا ۲۰:۳۰ تهران ویدیو برای حساب رایگان معمولاً بسته است')}
    </div></div>`;
  pg.innerHTML = head + live + sheetCard + (why.length ? `<div class="lv-why">${why.map(w => `<p>${ic('info')} ${esc(w)}</p>`).join('')}</div>` : '') + envs +
    `<h3 class="lv-h">${ic('image')} شات‌ها</h3>` +
    (r.shots.length ? `<div class="lv-grid">${r.shots.map(card).join('')}</div>` : `<p class="faint">هنوز شاتی نیست. اول استوری‌بورد و تصویرها.</p>`) +
    (r.kit_sheet_url ? `<h3 class="lv-h">🎭 کیت چهره (همه‌ی حالت‌های چشم، ابرو و دهان)</h3><div class="card lv-kit"><img src="${r.kit_sheet_url}" alt=""><small class="faint">برداری، با رنگ و ضخامت خط همین شخصیت · نماهای روبه‌رو، سه‌رخ و نیم‌رخ (چپ و راست) · هر حالت یک PNG جدا + <span class="ltr">kit.svg</span> در <span class="ltr">05_photoshop/facekit</span>. حالت هر شات از احساس و اتفاقِ همان شات انتخاب می‌شود؛ لب‌خوانی با ۹ شکل دهان.</small></div>` : '') + opts +
    `<p class="faint lv-note">${ic('folder')} فایل‌ها در پوشه‌ی پروژه: <span class="ltr">05_photoshop/green</span> نسخه‌های سبز و شفاف برای فتوشاپ · <span class="ltr">05_photoshop/cutouts</span> سوژه و پس‌زمینه · <span class="ltr">05_photoshop/rig/shot_XX</span> لایه‌های چهره و <span class="ltr">rig.json</span> (بعد از رندر نهایی <span class="ltr">clip.mp4</span> هم) · <span class="ltr">05_photoshop/live</span> لوپ‌ها. «ساخت کامپ» در افتر همین لایه‌ها را جدا با کی‌فریم پلک، ابرو و دهان می‌سازد تا دستی تنظیمشان کنی.</p>`;
  pg.scrollTop = keep;
}
document.addEventListener('click', async ev => {
  if (!lvOn()) return;
  const b = ev.target.closest('[data-lv]');
  const sw = ev.target.closest('[data-lvo]');
  if (sw) {
    const k = sw.dataset.lvo, on = !sw.classList.contains('on');
    sw.classList.toggle('on', on);
    await api('/api/live/do', { act: 'opts', opts: { [k]: on } });
    LV.sig = ''; await lvLoad(); return;
  }
  if (!b) return;
  const a = b.dataset.lv;
  if (a === 'sheet') return lvSheetOpen();
  if (a === 'pup') return pupOpen(b.dataset.k);
  if (a === 'zones') return zeOpen(b.dataset.k);
  if (a === 'facepass') return lvFacePass(b.dataset.k || '');
  if (['build', 'force', 'redo', 'one'].includes(a)) {
    const r = await api('/api/live/do', { act: 'build', id: LV.pid, force: a === 'force' || a === 'redo', keys: b.dataset.k ? [b.dataset.k] : [] });
    if (!r.ok) toast(r.err === 'busy' ? 'یک کار دیگر روی این پروژه در حال اجراست' : '⚠️ ' + (r.err || 'خطا'), 4000);
    LV.sig = ''; await lvLoad(); lvTick();
  }
});
document.addEventListener('change', async ev => {
  if (!lvOn()) return;
  const plane = ev.target.closest('[data-lv-plane]');
  if (plane && plane.files.length) {
    try {
      if (plane.files[0].size > 75000) throw new Error('فایل ماسک بزرگ‌تر از حد مجاز است.');
      const masks = JSON.parse(await plane.files[0].text());
      const result = await api('/api/live/do', {act: 'scene_planes', id: LV.pid, key: plane.dataset.lvPlane, layers: masks});
      if (!result.ok) throw new Error(result.err === 'busy' ? 'کار دیگری در حال اجراست.' : (result.msg || 'ماسک‌ها وارد نشدند.'));
      LV.sig = ''; await lvLoad(); lvTick();
    } catch (error) { toast(error.message, 5000); }
    plane.value = '';
    return;
  }
  const pose = ev.target.closest('[data-lv-pose]');
  if (pose) {
    const result = await api('/api/live/do', {act: 'sheet_pick', id: LV.pid, key: pose.dataset.lvPose, pose: pose.value, actor: pose.dataset.actor});
    toast(result.ok ? 'پوز انتخاب شد؛ ساخت لایه‌ها را بزن.' : (result.msg || 'پوز ذخیره نشد'));
    LV.sig = ''; await lvLoad(); return;
  }
  const s = ev.target.closest('[data-lvf]');
  if (!s) return;
  const v = s.dataset.lvf === 'flow_green' ? s.value : +s.value;
  const r = await api('/api/live/do', { act: 'opts', opts: { [s.dataset.lvf]: v } });
  if (s.dataset.lvf === 'live_zone_strength') { if (r.ok) toast('✓ شدت حرکت پس‌زمینه ذخیره شد؛ «ساخت لایه‌ها» را بزن', 4000); LV.sig = ''; await lvLoad(); return; }
  if (!r.ok) toast('⚠️ تنظیم Flow ذخیره نشد (هسته‌ی محتوا روشن است؟)', 4000);
  LV.sig = ''; await lvLoad();
});

document.addEventListener('click', event => {
  const button = event.target.closest('[data-lv-face]');
  if (!button) return;
  const shot = LV.st?.shots?.find(item => item.key === button.dataset.lvFace);
  const editor = shot?.face_editors?.find(item => item.actor === button.dataset.actor);
  if (!editor) return;
  const dialog = document.createElement('dialog');
  dialog.className = 'card';
  dialog.style.cssText = 'width:min(94vw,740px);max-height:90vh;overflow:auto';
  const names = {eye_L: 'چشم چپ تصویر', eye_R: 'چشم راست تصویر', brow_L: 'ابروی چپ تصویر', brow_R: 'ابروی راست تصویر', mouth: 'دهان'};
  const rows = Object.entries(editor.slots).map(([name, value]) => {
    const states = name.startsWith('eye_') ? editor.eyes : name.startsWith('brow_') ? editor.brows : [];
    return `<fieldset data-slot="${name}"><legend>${esc(names[name])}</legend><div class="row">
      ${states.length ? `<label>حالت <select data-part-state><option value="">طبق کارگردانی</option>${states.map(state => `<option value="${esc(state)}" ${state === value.state ? 'selected' : ''}>${esc(state)}</option>`).join('')}</select></label>` : ''}
      <label>افقی <input dir="ltr" style="width:60px" type="number" min="-3" max="3" step=".05" data-dx value="${value.dx ?? 0}"></label>
      <label>عمودی <input dir="ltr" style="width:60px" type="number" min="-3" max="3" step=".05" data-dy value="${value.dy ?? 0}"></label>
      <label>اندازه <input dir="ltr" style="width:60px" type="number" min=".25" max="3" step=".05" data-scale value="${value.scale ?? 1}"></label>
      <label><input type="checkbox" data-hide ${value.hidden ? 'checked' : ''}> پنهان</label></div></fieldset>`;
  }).join('');
  dialog.innerHTML = `<h3>چشم، ابرو و دهان · ${esc(LV_VIEWS[editor.view] || editor.view)}</h3><p class="faint">تغییرها فقط برای این شخصیت و پوز در همین شات ذخیره می‌شوند. جابه‌جایی بر حسب ارتفاع هر قطعه است؛ دهان با لب‌خوانی و احساس همان شات حرکت می‌کند و اینجا فقط جایش را درست می‌کنی.</p>
    <div class="row" style="align-items:start"><img data-face-preview alt="پیش‌نمایش شات" style="max-height:45vh;max-width:35%"><div>${rows}</div></div>
    <div class="row"><button class="btn sm pri" data-face-save>ذخیره و نمایش</button><button class="btn sm" data-face-close>بستن</button></div>`;
  const preview = () => { dialog.querySelector('[data-face-preview]').src = `/api/live/frame?id=${encodeURIComponent(LV.pid)}&key=${encodeURIComponent(shot.key)}&w=420&_=${Date.now()}`; };
  dialog.querySelector('[data-face-save]').onclick = async event => {
    const button = event.currentTarget;
    button.disabled = true;
    const slots = Object.fromEntries([...dialog.querySelectorAll('[data-slot]')].map(row => [row.dataset.slot, {
      state: row.querySelector('select')?.value || '', dx: +row.querySelector('[data-dx]').value, dy: +row.querySelector('[data-dy]').value,
      scale: +row.querySelector('[data-scale]').value, hidden: row.querySelector('[data-hide]').checked
    }]));
    const result = await api('/api/live/do', {act: 'sheet_face', id: LV.pid, key: shot.key, actor: editor.actor, pose: editor.pose, slots}).catch(() => null);
    button.disabled = false;
    if (!result?.ok) return toast(result?.msg || 'تغییر چهره ذخیره نشد');
    toast('تغییر چهره ذخیره شد'); preview();
  };
  dialog.querySelector('[data-face-close]').onclick = () => dialog.close();
  dialog.onclose = () => { dialog.remove(); LV.sig = ''; lvLoad(); };
  document.body.append(dialog); dialog.showModal(); preview();
});

/* 1.7: «پاس چهره» - one pass over EVERY rigged face of the episode, keyboard first.
   The AI draws a plain face; the eyes, brows and mouth are stickers we place by hand. This walks shot by shot so the
   whole episode is done in a couple of minutes: arrows nudge, [ ] resize, 1..9 pick a state, C copies the previous
   shot's placement, H hides a part, Space saves and jumps to the next face. */
const FPK = { names: { eye_L: 'چشم چپ تصویر', eye_R: 'چشم راست تصویر', brow_L: 'ابروی چپ تصویر', brow_R: 'ابروی راست تصویر', mouth: 'دهان' } };
function lvFaceItems() {
  const out = [];
  for (const shot of LV.st?.shots || [])
    for (const editor of shot.face_editors || []) out.push({ key: shot.key, actor: editor.actor, view: editor.view, pose: editor.pose, eyes: editor.eyes, brows: editor.brows, slots: editor.slots });
  return out;
}
function lvFacePass(startKey) {
  const items = lvFaceItems();
  if (!items.length) return toast('هنوز چهره‌ی ریگ‌شده‌ای نیست؛ اول «ساخت لایه‌ها» را بزن.');
  const cache = new Map();
  const castName = id => LV.st?.characters?.find(c => c.id === id)?.name || id || 'شخصیت';
  let i = Math.max(0, items.findIndex(it => it.key === startKey));
  const copy = slots => Object.fromEntries(Object.entries(slots || {}).map(([k, v]) => [k, { state: v.state || '', dx: +v.dx || 0, dy: +v.dy || 0, scale: v.scale ?? 1, hidden: !!v.hidden }]));
  let slots = copy(items[i].slots), active = Object.keys(slots)[0] || '';
  const dialog = document.createElement('dialog');
  dialog.className = 'card';
  dialog.style.cssText = 'width:min(96vw,940px);max-height:94vh;overflow:auto';
  dialog.innerHTML = `<h3 data-fp-title></h3>
    <p class="faint">چشم‌ها، ابروها و دهان قطعه‌های دستی‌اند. با <b>کلیک روی هر قطعه</b> انتخابش کن، بعد با <b>← →</b> افقی، <b>↑ ↓</b> عمودی (Shift = گام بزرگ)، <b>[ ]</b> اندازه، <b>1..9</b> حالت، <b>H</b> پنهان، <b>C</b> کپی از شات قبل، <b>Space</b> ذخیره و قطعه‌ی بعد.</p>
    <div class="row" style="align-items:start;gap:16px">
      <div style="flex:0 0 42%"><img data-fp-img alt="پیش‌نمایش شات" style="width:100%;border-radius:10px"><div class="row" style="margin-top:8px">
        <button class="btn sm ghost" data-fp-prev>◀ قبلی</button><button class="btn sm ghost" data-fp-next>بعدی ▶</button>
        <button class="btn sm ghost" data-fp-copy title="جای قطعه‌های شات قبلی را روی این شات بگذار">کپی از قبلی</button></div>
        <p class="faint" data-fp-help style="margin-top:8px"></p></div>
      <div style="flex:1 1 auto" data-fp-slots></div>
    </div>
    <div class="row" style="margin-top:10px"><button class="btn sm pri" data-fp-save>💾 ذخیره</button><button class="btn sm" data-fp-close>بستن</button><span class="grow"></span><span class="faint" data-fp-pos></span></div>`;
  const q = sel => dialog.querySelector(sel);
  const preview = () => { q('[data-fp-img]').src = `/api/live/frame?id=${encodeURIComponent(LV.pid)}&key=${encodeURIComponent(items[i].key)}&w=520&_=${Date.now()}`; };
  const draw = () => {
    const it = items[i];
    q('[data-fp-title]').textContent = `پاس چهره · ${/^shot_\d+$/.test(it.key) ? 'شات ' + fa(+it.key.slice(5)) : it.key} · ${castName(it.actor)}`;
    q('[data-fp-pos]').textContent = `${fa(i + 1)} از ${fa(items.length)}`;
    q('[data-fp-help]').textContent = `${LV_VIEWS[it.view] || it.view} · قطعه‌ی فعال: ${FPK.names[active] || '—'}`;
    q('[data-fp-slots]').innerHTML = Object.entries(slots).map(([name, v]) => {
      const states = name.startsWith('eye_') ? it.eyes : name.startsWith('brow_') ? it.brows : [];
      return `<fieldset data-fp-slot="${name}" class="${name === active ? 'fp-on' : ''}" style="cursor:pointer;margin:0 0 8px">
        <legend>${esc(FPK.names[name] || name)}</legend><div class="row">
        ${states.length ? `<label>حالت <select data-fp-state>${states.map(s => `<option value="${esc(s)}" ${s === v.state ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></label>` : '<span class="faint">دهان با لب‌خوانی همان شات حرکت می‌کند</span>'}
        <span class="faint ltr">${(+v.dx).toFixed(2)} / ${(+v.dy).toFixed(2)} · ${(+v.scale).toFixed(2)}${v.hidden ? ' · پنهان' : ''}</span></div></fieldset>`;
    }).join('');
  };
  const go = delta => {
    cache.set(i, copy(slots));
    i = (i + delta + items.length) % items.length;
    slots = cache.get(i) || copy(items[i].slots);
    active = Object.keys(slots)[0] || '';
    draw(); preview();
  };
  const save = async () => {
    const it = items[i];
    const r = await api('/api/live/do', { act: 'sheet_face', id: LV.pid, key: it.key, actor: it.actor, pose: it.pose, slots }).catch(() => null);
    if (!r?.ok) { toast(r?.msg || 'ذخیره نشد'); return false; }
    cache.delete(i); toast('ذخیره شد'); preview(); return true;
  };
  const nudge = (dx, dy) => { const v = slots[active]; if (!v) return; v.dx = Math.max(-3, Math.min(3, +(v.dx + dx).toFixed(2))); v.dy = Math.max(-3, Math.min(3, +(v.dy + dy).toFixed(2))); draw(); };
  dialog.addEventListener('click', e => {
    const box = e.target.closest('[data-fp-slot]');
    if (!box) return;
    active = box.dataset.fpSlot;
    if (!e.target.closest('select')) draw();
  });
  dialog.addEventListener('change', e => {
    const box = e.target.closest('[data-fp-slot]');
    if (box && e.target.matches('[data-fp-state]')) { slots[box.dataset.fpSlot].state = e.target.value; }
  });
  dialog.addEventListener('keydown', async e => {
    if (e.target.matches('select,input')) return;
    const big = e.shiftKey ? 0.1 : 0.02, k = e.key;
    if (k === 'ArrowLeft') { nudge(-big, 0); e.preventDefault(); }
    else if (k === 'ArrowRight') { nudge(big, 0); e.preventDefault(); }
    else if (k === 'ArrowUp') { nudge(0, -big); e.preventDefault(); }
    else if (k === 'ArrowDown') { nudge(0, big); e.preventDefault(); }
    else if (k === '[') { const v = slots[active]; if (v) { v.scale = Math.max(.25, +(v.scale - .05).toFixed(2)); draw(); } e.preventDefault(); }
    else if (k === ']') { const v = slots[active]; if (v) { v.scale = Math.min(3, +(v.scale + .05).toFixed(2)); draw(); } e.preventDefault(); }
    else if (k === 'h' || k === 'H') { const v = slots[active]; if (v) { v.hidden = !v.hidden; draw(); } e.preventDefault(); }
    else if (k === 'c' || k === 'C') { q('[data-fp-copy]').click(); e.preventDefault(); }
    else if (/^[1-9]$/.test(k)) {
      const it = items[i], v = slots[active];
      const list = active.startsWith('eye_') ? it.eyes : active.startsWith('brow_') ? it.brows : [];
      if (v && list[+k - 1]) { v.state = list[+k - 1]; draw(); }
      e.preventDefault();
    }
    else if (k === ' ') { e.preventDefault(); if (await save()) go(1); }
  });
  q('[data-fp-prev]').onclick = () => go(-1);
  q('[data-fp-next]').onclick = () => go(1);
  q('[data-fp-copy]').onclick = () => {
    const prev = cache.get((i - 1 + items.length) % items.length) || copy(items[(i - 1 + items.length) % items.length].slots);
    for (const name of Object.keys(slots)) if (prev[name]) slots[name] = { ...prev[name] };
    draw(); toast('جای قطعه‌های شات قبلی آمد؛ ذخیره را بزن');
  };
  q('[data-fp-save]').onclick = save;
  q('[data-fp-close]').onclick = () => dialog.close();
  dialog.onclose = () => { dialog.remove(); LV.sig = ''; lvLoad(); };
  document.body.append(dialog); dialog.showModal(); draw(); preview(); dialog.focus();
}

function lvSheetOpen() {
  const cast = LV.st.characters?.length ? LV.st.characters : [{id: 'lead', name: 'شخصیت اصلی'}];
  const poses = (LV.st.sheet_poses || []).filter(pose => !pose.derived_from).map(({view, box, name, actor, atlas_url}) => ({view, box, name, actor, atlas_url}));
  const dialog = document.createElement('dialog');
  dialog.className = 'card';
  dialog.style.cssText = 'width:min(92vw,760px);max-height:90vh;overflow:auto;border:1px solid var(--line,#38453e)';
  dialog.innerHTML = `<h3>پوزهای کاراکترشیت</h3><p class="faint">روی شیت دور یک پوز کامل با کمی حاشیه بکش، بعد زاویه‌اش را انتخاب کن.</p>
    <div data-sheet-stage style="position:relative;width:fit-content;margin:auto;touch-action:none"><img src="${esc(LV.st.character_sheet_url)}" draggable="false" alt="کاراکترشیت" style="display:block;max-width:100%;max-height:55vh"><i hidden style="position:absolute;pointer-events:none;border:2px solid #80e1ae;background:#80e1ae33"></i></div>
    <div class="row"><select data-sheet-actor aria-label="شخصیت">${cast.map(actor => `<option value="${esc(actor.id)}">${esc(actor.name)}</option>`).join('')}</select><select data-sheet-view aria-label="زاویهٔ پوز">${Object.entries(LV_VIEWS).map(([key, label]) => `<option value="${key}">${label}</option>`).join('')}</select>
    <input maxlength="48" placeholder="نام پوز، اختیاری"><button class="btn sm" data-sheet-add disabled>افزودن کادر</button></div>
    <div data-sheet-list></div><img data-sheet-atlas hidden alt="قطعه‌های هم‌ترازِ پوز" style="max-width:100%;margin:12px auto"><div class="row"><button class="btn sm pri" data-sheet-save>تأیید و ساخت ریگ</button><button class="btn sm" data-sheet-close>بستن</button></div>`;
  const stage = dialog.querySelector('[data-sheet-stage]'), mark = stage.querySelector('i'), image = stage.querySelector('img');
  const add = dialog.querySelector('[data-sheet-add]'), save = dialog.querySelector('[data-sheet-save]');
  const list = dialog.querySelector('[data-sheet-list]');
  let start = null, box = null, pointer = null;
  const point = event => {
    const rect = image.getBoundingClientRect();
    const cap = value => Math.max(0, Math.min(1, value));
    return [cap((event.clientX - rect.left) / rect.width), cap((event.clientY - rect.top) / rect.height)];
  };
  const draw = selected => {
    mark.hidden = !selected;
    if (!selected) return;
    const [left, top, right, bottom] = selected;
    Object.assign(mark.style, {left: `${left * 100}%`, top: `${top * 100}%`, width: `${(right - left) * 100}%`, height: `${(bottom - top) * 100}%`});
  };
  const render = () => {
    list.innerHTML = poses.map((pose, index) => `<span class="pill"><button type="button" data-sheet-show="${index}">${esc((cast.find(actor => actor.id === pose.actor)?.name || cast[0].name) + ' · ' + (pose.name || LV_VIEWS[pose.view]))}</button><button type="button" aria-label="برداشتن پوز از فهرست" data-sheet-remove="${index}">×</button></span>`).join('');
    save.disabled = !poses.length;
  };
  stage.onpointerdown = event => { if (!image.naturalWidth) return; pointer = event.pointerId; stage.setPointerCapture(pointer); start = point(event); box = null; draw(null); add.disabled = true; };
  stage.onpointermove = event => {
    if (!start || event.pointerId !== pointer) return;
    const [xx, yy] = point(event);
    box = [Math.min(xx, start[0]), Math.min(yy, start[1]), Math.max(xx, start[0]), Math.max(yy, start[1])];
    draw(box);
  };
  stage.onpointerup = () => { start = null; add.disabled = !box || box[2] - box[0] < .025 || box[3] - box[1] < .05 || poses.length >= 24; };
  stage.onpointercancel = () => { start = null; box = null; draw(null); add.disabled = true; };
  list.onclick = event => {
    const show = event.target.closest('[data-sheet-show]'), remove = event.target.closest('[data-sheet-remove]');
    const atlas = dialog.querySelector('[data-sheet-atlas]');
    if (show) {
      const pose = poses[+show.dataset.sheetShow];
      draw(pose.box);
      atlas.hidden = !pose.atlas_url;
      if (pose.atlas_url) atlas.src = pose.atlas_url;
    }
    if (remove) { poses.splice(+remove.dataset.sheetRemove, 1); render(); draw(null); }
  };
  add.onclick = () => {
    if (add.disabled) return;
    poses.push({actor: dialog.querySelector('[data-sheet-actor]').value, view: dialog.querySelector('[data-sheet-view]').value, box, name: dialog.querySelector('input').value.trim()});
    box = null; draw(null); add.disabled = true; dialog.querySelector('input').value = ''; render();
  };
  save.onclick = async () => {
    save.disabled = true;
    const result = await api('/api/live/do', {act: 'sheet_approve', id: LV.pid, poses}).catch(() => null);
    if (!result || !result.ok) { save.disabled = false; toast('ساخت ریگ شروع نشد؛ وضعیت پروژه را بررسی کن.'); return; }
    dialog.close(); LV.sig = ''; await lvLoad(); lvTick();
  };
  dialog.querySelector('[data-sheet-close]').onclick = () => dialog.close();
  dialog.onclose = () => dialog.remove();
  document.body.append(dialog); render(); dialog.showModal();
}

/* ---------- 1.5: 🦴 the puppet editor (drag the joints · write what should happen · preview · undo · After Effects) ---------- */
const PUP = { key: '', actor: '', st: null, drag: null, t: 0, busy: false, mode: 'joints', mtool: 'pts', mr: 14, mu: null, mprev: '', bone0: null, paint: null };
const PUP_CHIPS = [['👋 دست تکان بده', 'دست راستش را تکان بده'], ['🙌 هورا', 'دو دست هورا'], ['🤷 شانه', 'شانه بالا بینداز'], ['👍 سر تکان (بله)', 'سرش را به نشانه‌ی بله تکان بده'],
  ['🙅 نه', 'سرش را به نشانه‌ی نه تکان بده'], ['😮 تعجب و عقب', 'متعجب بشه و عقب بپره'], ['🦘 بپر', 'بپر'], ['😂 خنده', 'بخند'], ['🤔 فکر', 'دست زیر چانه و فکر کن'],
  ['👀 نگاه به چپ', 'به چپ نگاه کن'], ['😠 عصبانی', 'عصبانی بشه'], ['😢 غمگین', 'غمگین بشه و سرش پایین'], ['😉 چشمک', 'چشمک بزن'], ['💃 برقص', 'برقص']];
function pupShot() { return ((LV.st || {}).shots || []).find(s => s.key === PUP.key); }
async function pupOpen(key) {
  PUP.key = key; PUP.t = 0; PUP.mode = 'joints'; PUP.mu = null; PUP.mprev = ''; PUP.bone0 = null;
  const s = pupShot(); if (!s || !s.puppet) return toast('این شات هنوز عروسک ندارد؛ اول «ساخت لایه‌ها»');
  PUP.actor = s.actors?.[0]?.id || '';
  PUP.st = s.puppets?.[PUP.actor] || s.puppet;
  let el = $('#lv-pup'); if (!el) { el = document.createElement('div'); el.id = 'lv-pup'; document.body.appendChild(el); }
  el.className = 'on'; pupDraw();
}
function pupClose() { const el = $('#lv-pup'); if (el) el.className = ''; LV.sig = ''; lvLoad(); }
function pupFrameUrl() { return `/api/live/frame?id=${encodeURIComponent(LV.pid)}&key=${encodeURIComponent(PUP.key)}&t=${PUP.t.toFixed(2)}&w=360&light=${localStorage.getItem('trilomo-scene-preview-light') === 'off' ? 0 : 1}${PUP.mprev ? '&mouth=' + PUP.mprev : ''}&_=${Date.now()}`; }
/* ---- 1.5.1: the manual mouth rig (points, jaw brush, extra bones) ---- */
const MPT_FA = { corner_L: 'گوشه‌ی چپ دهان', corner_R: 'گوشه‌ی راست دهان', lip: 'وسط لب', chin: 'چانه / پایین فک', hinge: 'لولای فک (پشت گوشه)', o: 'مرکز دهان', o_r: 'اندازه‌ی دهان', tip: 'نوک لب' };
const MMODE_FA = { soft: 'پوزه از جلو (نرم)', rigid: 'منقار از جلو', rotate: 'فک چرخان (نیم‌رخ)', o: 'دهان گرد ماهی', off: 'خاموش' };
function pupMuInit() {
  const M = PUP.st.mouth || {}, u = JSON.parse(JSON.stringify(M.user || {})); delete u.space;
  u.lm = u.lm || {}; u.strokes = u.strokes || []; u.bones = u.bones || [];
  PUP.mu = u; PUP.muDirty = false;
}
function pupMKeys() {
  const M = PUP.st.mouth || {}, t = (PUP.mu && PUP.mu.type) || M.type;
  if (M.vk === 'front') return t === 'fish' ? ['o', 'o_r'] : ['corner_L', 'corner_R', 'lip', 'chin'];
  return ['lip', 'corner', 'hinge', 'chin'];
}
function pupMPts() {
  /* the points shown: yours, else what was found / suggested, else a first guess round the head joint (subject picture space) */
  const P = PUP.st, M = P.mouth || {}, base = M.pts || {}, mine = (PUP.mu && PUP.mu.lm) || {}, J = P.joints || {}, out = {};
  const get = k => mine[k] || base[k];
  const h = J.head || [P.size[0] / 2 + (P.offset || [0, 0])[0], P.size[1] * 0.3 + (P.offset || [0, 0])[1]], top = J.head_top || [h[0], h[1] - 100];
  const L = Math.max(30, Math.hypot(h[0] - top[0], h[1] - top[1])), dir = /_right$/.test(P.view || '') ? 1 : /_left$/.test(P.view || '') ? -1 : 0;
  for (const k of pupMKeys()) {
    let v = null;
    if (k === 'corner') v = mine.corner_L || mine.corner_R || base.corner_L || base.corner_R;
    else if (k === 'o_r') { const o = get('o'), r = mine.o_lips || base.o_lips; v = o && r ? [o[0] + r[0], o[1] + r[1]] : null; }
    else v = get(k);
    if (!v) {
      const g = { corner_L: [-0.3, 0.25], corner_R: [0.3, 0.25], lip: dir ? [0.6 * dir, 0.2] : [0, 0.3], chin: dir ? [0.4 * dir, 0.45] : [0, 0.5],
        corner: [0.1 * dir, 0.2], hinge: [-0.05 * dir, 0.18], o: [0, 0.3], o_r: [0.15, 0.42] }[k] || [0, 0];
      v = [h[0] + g[0] * L, h[1] + g[1] * L];
    }
    out[k] = v;
  }
  return out;
}
function pupMSet(k, v) {
  const lm = PUP.mu.lm; PUP.muDirty = true;
  if (!Object.keys(lm).length) { const P0 = pupMPts(); for (const q of pupMKeys()) if (q !== k && P0[q]) pupMSet1(q, P0[q]); }   // moving one point keeps the others where you see them
  pupMSet1(k, v);
}
function pupMSet1(k, v) {
  const lm = PUP.mu.lm;
  if (k === 'corner') { const side = /_right$/.test(PUP.st.view || '') ? 'corner_L' : 'corner_R'; delete lm.corner_L; delete lm.corner_R; lm[side] = v; }
  else if (k === 'o_r') { const o = lm.o || pupMPts().o; lm.o = o; lm.o_lips = [Math.abs(v[0] - o[0]), Math.abs(v[1] - o[1])]; }
  else lm[k] = v;
}
function pupMouthSvg(off, sc) {
  const pts = pupMPts(), c = k => [pts[k][0] - off[0], pts[k][1] - off[1]], u = PUP.mu || {};
  const keys = pupMKeys(), ord = PUP.st.mouth.vk === 'front' ? ['corner_L', 'lip', 'corner_R'] : ['lip', 'corner', 'hinge'];
  const pl = ord.filter(k => pts[k]).map(k => c(k).join(',')).join(' ');
  let s = keys[0] === 'o' ? (() => { const [x, y] = c('o'), [rx, ry] = [Math.abs(pts.o_r[0] - pts.o[0]), Math.abs(pts.o_r[1] - pts.o[1])]; return `<ellipse class="pm-o" cx="${x}" cy="${y}" rx="${rx}" ry="${ry}"/>`; })()
    : `<polyline class="pm-line" points="${pl}"/>`;
  s += (u.strokes || []).map(t => `<circle class="pm-st ${t[3] > 0 ? 'add' : 'del'}" cx="${t[0] - off[0]}" cy="${t[1] - off[1]}" r="${t[2]}"/>`).join('');
  s += (u.bones || []).map((b, i) => `<line class="pm-bone" x1="${b.base[0] - off[0]}" y1="${b.base[1] - off[1]}" x2="${b.tip[0] - off[0]}" y2="${b.tip[1] - off[1]}"><title>${esc(b.name || 'استخوان ' + fa(i + 1))}</title></line>`).join('');
  if (PUP.bone0) s += `<circle class="pm-b0" cx="${PUP.bone0[0] - off[0]}" cy="${PUP.bone0[1] - off[1]}" r="${Math.max(4, 7 / sc)}"/>`;
  s += keys.map(k => { const [x, y] = c(k); return `<circle class="pm-pt" data-m="${k}" cx="${x}" cy="${y}" r="${Math.max(5, 9 / sc)}"><title>${esc(MPT_FA[k] || k)}</title></circle>`; }).join('');
  return s;
}
function pupMouthPanel() {
  const M = PUP.st.mouth || {}, u = PUP.mu || {}, sel = (v, cur) => v === (cur || '') ? ' selected' : '';
  const why = (M.why_fa || []).length ? `<ul class="pm-why">${M.why_fa.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
  const tool = (t, lab, tip) => `<button class="btn sm ${PUP.mtool === t ? 'pri' : 'ghost'}" data-pp="mtool" data-t="${t}" title="${esc(tip)}">${lab}</button>`;
  return `<div class="pm-stat"><span class="pill">${esc((M.types.find(x => x[0] === M.type) || [0, M.type || '—'])[1])}</span>
      <span class="pill ${M.ok ? 'ok' : ''}">${M.ok ? '✓ ' + esc(MMODE_FA[M.mode] || M.mode) : '✕ دهان متحرک خاموش'}</span>${(u.lm && Object.keys(u.lm).length) || (u.strokes || []).length || (u.bones || []).length ? '<span class="pill">تنظیم خودت</span>' : ''}</div>
    ${why}${M.suggest ? '<p class="faint small">نقطه‌های پیشنهادی نشان داده شده‌اند؛ جابه‌جایشان کن و «ذخیره و ساخت دهان» را بزن.</p>' : ''}
    ${M.judge && M.judge.length ? `<p class="faint small">داور تصویری: ${esc(M.judge.join('، '))}</p>` : ''}
    <div class="pup-row"><label class="faint">نوع دهان <select data-ppf="mtype"><option value="">خودکار</option>${M.types.map(([v, t]) => `<option value="${v}"${sel(v, u.type)}>${esc(t)}</option>`).join('')}</select></label>
     <label class="faint">دندان <select data-ppf="mteeth"><option value="">خودکار</option>${M.teeth_list.map(([v, t]) => `<option value="${v}"${sel(v, u.teeth)}>${esc(t)}</option>`).join('')}</select></label></div>
    <div class="pup-row"><label class="faint">داخل دهان <select data-ppf="minside"><option value="drawn"${sel('drawn', u.inside || 'drawn')}>کشیده‌شده (خودکار)</option><option value="ai"${sel('ai', u.inside)}>عکس خودم${M.has_inside_pic ? ' ✓' : ''}</option></select></label>
     <label class="btn sm ghost" title="عکس داخل یک دهان باز (مثلاً ساخته‌شده با ربات عکس)؛ روی جای خالی دهان کشیده می‌شود">🖼️ عکس داخل دهان<input type="file" accept="image/*" data-ppf="mpic" hidden></label>
     <label class="faint"><input type="checkbox" data-ppf="mnoears"${u.no_ears ? ' checked' : ''}> گوش‌ها تکان نخورند</label></div>
    <div class="pup-row">${tool('pts', '📍 نقطه‌ها', 'نقطه‌های دهان را بکش')}${tool('add', '🖌️ قلم فک', 'جایی را که باید با فک پایین برود رنگ کن')}${tool('del', '🧽 پاک‌کن', 'جایی را که نباید با فک برود پاک کن')}${tool('bone', '🦴 استخوان تازه', 'دو کلیک: ریشه، بعد نوک (گوش، شاخ، کاکل…)')}
     ${PUP.mtool === 'add' || PUP.mtool === 'del' ? `<label class="faint">اندازه <input type="range" min="3" max="60" value="${PUP.mr}" data-ppf="mr" style="width:90px"></label>` : ''}</div>
    ${(u.strokes || []).length ? `<div class="pup-row faint small">${fa(u.strokes.length)} ضربه‌ی قلم <button class="btn sm ghost" data-pp="mclear">پاک کردن قلم‌ها</button></div>` : ''}
    ${(u.bones || []).length ? `<div class="pup-row">${u.bones.map((b, i) => `<span class="chip">🦴 ${esc(b.name || 'استخوان ' + fa(i + 1))} <a href="#" data-pp="mbdel" data-i="${i}">✕</a></span>`).join('')}</div>` : ''}
    ${PUP.mtool === 'bone' ? `<p class="faint small">${PUP.bone0 ? 'حالا روی نوک استخوان کلیک کن' : 'روی ریشه‌ی استخوان (جای اتصال به سر/بدن) کلیک کن'}</p>` : ''}
    <div class="pup-row"><button class="btn sm pri ${PUP.muDirty ? 'glow' : ''}" data-pp="msave">💾 ذخیره و ساخت دهان</button>
     ${M.user && Object.keys(M.user).length ? '<button class="btn sm ghost" data-pp="mreset">↺ دهان خودکار</button>' : ''}</div>`;
}
function pupDraw() {
  const el = $('#lv-pup'), P = PUP.st; if (!el || !P) return;
  const off = P.offset || [0, 0], [w, h] = P.size, sc = Math.min(1, 520 / h, 380 / w);
  const J = P.joints || {}, jc = k => [J[k][0] - off[0], J[k][1] - off[1]];
  const lines = (P.bones || []).filter(b => J[b[1]] && J[b[2]]).map(b => { const [x1, y1] = jc(b[1]), [x2, y2] = jc(b[2]); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"><title>${esc(b[0])}</title></line>`; }).join('');
  const dots = Object.keys(J).map(k => { const [x, y] = jc(k); return `<circle data-j="${esc(k)}" cx="${x}" cy="${y}" r="${Math.max(5, 9 / sc)}"><title>${esc((P.joint_fa || {})[k] || k)} · ${esc(k)}</title></circle>`; }).join('');
  const plans = [['biped', 'دوپا'], ['quadruped', 'چهارپا'], ['bird', 'پرنده'], ['fish', 'ماهی / آبزی'], ['arthropod', 'حشره / بندپا'], ['serpent', 'مار / کرم']];
  const HOW = { fit: 'از روی شکل بدن', ai: 'هوش مصنوعی', user: 'تنظیم خودت', given: 'تنظیم خودت' };
  const dur = P.dur || 3;
  el.innerHTML = `<div class="pup-box"><div class="pup-head"><b>🦴 ${/^shot_\d+$/.test(PUP.key) ? 'شات ' + fa(+PUP.key.slice(5)) : esc(PUP.key)}</b>
    ${pupShot()?.actors?.length ? `<label>شخصیت <select data-ppf="actor">${pupShot().actors.map(actor => `<option value="${esc(actor.id)}" ${actor.id === PUP.actor ? 'selected' : ''}>${esc(LV.st.characters?.find(item => item.id === actor.id)?.name || actor.id)}</option>`).join('')}</select></label>` : ''}
    <span class="pill">${esc(P.plan_fa)}</span><span class="pill">${esc(HOW[P.how] || P.how)}</span>${P.face ? '<span class="pill ok">کیت چهره</span>' : '<span class="pill">بدون کیت چهره</span>'}
    <span class="grow"></span><button class="btn sm ghost" data-pp="export" title="فایل‌های افتر افکت (DUIK) و فتوشاپ (PSD لایه‌لایه) همین شات">📦 خروجی افتر / فتوشاپ</button><button class="tb" data-pp="close">✕</button></div>
   <div class="pup-body"><div class="pup-col"><div class="pup-tabs"><button class="btn sm ${PUP.mode === 'joints' ? 'pri' : 'ghost'}" data-pp="mode" data-m="joints">🦴 مفصل‌ها</button><button class="btn sm ${PUP.mode === 'mouth' ? 'pri' : 'ghost'}" data-pp="mode" data-m="mouth">👄 دهان${P.mouth && P.mouth.ok ? ' ✓' : ''}</button></div>
     <h4>${PUP.mode === 'mouth' ? 'دهان <small class="faint">— پوزه، منقار و دهان ماهی واقعاً باز می‌شود؛ اگر خودکار درست نشد اینجا درستش کن</small>' : 'مفصل‌ها <small class="faint">— نقطه‌ها را بکش؛ ذخیره که بزنی دیگر هیچ‌وقت خودکار عوض نمی‌شوند</small>'}</h4>
     <div class="pup-ed ${PUP.mode === 'mouth' ? 'pm-on pm-' + PUP.mtool : ''}" style="width:${w * sc}px;height:${h * sc}px"><img src="${P.img_url}" style="width:${w * sc}px;height:${h * sc}px" alt="">
      <svg viewBox="0 0 ${w} ${h}" style="width:${w * sc}px;height:${h * sc}px" data-sc="${sc}">${PUP.mode === 'mouth' ? pupMouthSvg(off, sc) : lines + dots}</svg></div>
     ${PUP.mode === 'mouth' ? pupMouthPanel() : `<div class="pup-row"><button class="btn sm pri" data-pp="jsave">${P.sheet_pose ? 'ذخیرهٔ مفصل‌ها برای این شات' : '💾 ذخیره‌ی مفصل‌ها'}</button>${P.sheet_pose ? '' : '<button class="btn sm" data-pp="jai">🤖 تشخیص دوباره (هوش مصنوعی)</button>'}
      ${P.user_joints ? '<button class="btn sm ghost" data-pp="jreset">↺ برگشت به خودکار</button>' : ''}</div>
     <div class="pup-row"><label class="faint">نوع بدن <select data-ppf="plan">${plans.map(([v, t]) => `<option value="${v}"${P.plan === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
      <label class="faint">کیت چهره <select data-ppf="face">${[['auto', 'خودکار (اگر چهره‌ی کارتونی پیدا شد)'], ['on', 'همیشه'], ['off', 'خاموش']].map(([v, t]) => `<option value="${v}"${(P.face_mode || 'auto') === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label></div>
     <small class="faint">${esc(Object.entries(P.dir || {}).filter(([k, v]) => ['view', 'dist', 'angle', 'emotion', 'gaze'].includes(k) && v).map(([k, v]) => k + ': ' + v).join(' · '))}</small>`}</div>
    <div class="pup-col"><h4>پیش‌نمایش</h4><img class="pup-fr" src="${pupFrameUrl()}" alt="">
     <div class="pup-row"><button class="btn sm" data-pp="scene_light">نور و سایه: ${localStorage.getItem('trilomo-scene-preview-light') === 'off' ? 'خاموش' : 'روشن'}</button><button class="btn sm" data-pp="scene_prepare">آماده‌سازی صحنه با Gemini</button></div>
     <input type="range" min="0" max="${dur}" step="0.05" value="${PUP.t}" data-ppf="t" style="width:100%"><small class="faint">ثانیه‌ی <b data-pp-t>${fa(PUP.t.toFixed(1))}</b> از ${fa(dur.toFixed(1))}</small>
     <div class="pup-row"><button class="btn sm" data-pp="clip">▶️ کلیپ پیش‌نمایش</button></div>
     ${P.mouth && P.mouth.ok ? `<div class="pup-row"><span class="faint">آزمایش دهان:</span>${[['', '⏹ مثل کلیپ'], ['open', '👄 باز'], ['smile', '😊 لبخند'], ['snarl', '😬 دندان'], ['shut', '🤐 بسته']].map(([v, t]) => `<button class="btn sm ${PUP.mprev === v ? 'pri' : 'ghost'}" data-pp="mprev" data-v="${v}">${t}</button>`).join('')}</div>` : ''}
     ${P.clip_url ? `<video class="pup-fr" src="${P.clip_url}" controls loop autoplay muted playsinline></video>` : ''}</div>
    <div class="pup-col"><h4>بگو چه کار کند <small class="faint">— فارسی یا انگلیسی</small></h4>
     ${P.dir?.event ? `<p class="faint">${esc(P.dir.event)}</p>` : ''}
     <textarea data-ppf="text" rows="4" placeholder="مثلاً: از ثانیه‌ی ۱ تا ۲ دست راستش را تکان بده، بعد متعجب بشه و بپره"></textarea>
     <div class="pup-row"><button class="btn sm pri" data-pp="edit">✨ اعمال</button><button class="btn sm ghost" data-pp="undo" ${P.undo ? '' : 'disabled'}>↶ برگرد (${fa(P.undo || 0)})</button>
      <button class="btn sm ghost" data-pp="redo" ${P.redo ? '' : 'disabled'}>↷ دوباره</button><button class="btn sm ghost" data-pp="areset" title="حرکت‌های خودت پاک و حرکت خودکار گذاشته می‌شود">⟲ حرکت خودکار</button></div>
     <div class="pup-chips">${PUP_CHIPS.map(([t, v]) => `<button class="chip" data-ppc="${esc(v)}">${esc(t)}</button>`).join('')}</div>
     <div class="pm-mine"><b class="small">⭐ حرکت‌های من</b> <small class="faint">— بنویس «این حرکت را به اسم … ذخیره کن»؛ بعد روی هر شخصیتی در هر ویدیو کار می‌کند</small>
      ${(P.motions || []).length ? `<div class="pup-chips">${P.motions.map(m => `<span class="chip"><a href="#" data-ppc="${esc(m.name)}">${esc(m.name)}</a> <small class="faint">${fa((+m.len || 0).toFixed(1))}ث</small> <a href="#" data-pp="mdel" data-n="${esc(m.name)}" title="حذف">✕</a></span>`).join('')}</div>` : '<p class="faint small">هنوز حرکتی ذخیره نکرده‌ای.</p>'}</div>
     ${P.anim_user && (P.log || []).length ? `<div class="faint small"><b>تغییرهای این شات:</b><ol>${P.log.map(x => `<li>${esc(x)}</li>`).join('')}</ol></div>` : '<p class="faint small">الان حرکت خودکار است: نفس، تکان آرام، پلک و نگاه + حالت احساسِ همین شات. هر چه بنویسی روی همین اضافه می‌شود و همان کی‌فریم‌ها به افتر هم می‌رود.</p>'}
    </div></div></div>`;
}
async function pupDo(body, msg) {
  if (PUP.busy) return null; PUP.busy = true;
  const el = $('#lv-pup'); el && el.classList.add('busy');
  const r = await api('/api/live/do', { id: LV.pid, key: PUP.key, actor: PUP.actor, ...body }).catch(() => null);
  PUP.busy = false; el && el.classList.remove('busy');
  if (!r || !r.ok) {
    const E = { noai: 'هوش مصنوعی (Gemini) تنظیم نشده', nochange: 'چیزی تغییر نکرد', nohistory: 'تاریخچه‌ای نیست', notext: 'چیزی ننوشتی', nosubject: 'سوژه‌ی شفاف این شات نیست' };
    toast('⚠️ ' + ((r && (r.msg || E[r.err])) || (r && r.err) || 'خطا'), 5000); return null;
  }
  if (r.puppet) PUP.st = { ...PUP.st, ...r.puppet };
  if (msg) toast(typeof msg === 'function' ? msg(r) : msg, 5000);
  pupDraw(); return r;
}
document.addEventListener('click', async ev => {
  const box = ev.target.closest('#lv-pup'); if (!box) return;
  if (ev.target.id === 'lv-pup') return pupClose();
  const c = ev.target.closest('[data-ppc]');
  if (c) { if (c.tagName === 'A') ev.preventDefault(); const ta = box.querySelector('[data-ppf="text"]'); ta.value = (ta.value.trim() ? ta.value.trim() + '، بعد ' : '') + c.dataset.ppc; ta.focus(); return; }
  const b = ev.target.closest('[data-pp]'); if (!b) return;
  const a = b.dataset.pp;
  if (b.tagName === 'A') ev.preventDefault();
  if (a === 'close') return pupClose();
  if (a === 'scene_light') {
    localStorage.setItem('trilomo-scene-preview-light', localStorage.getItem('trilomo-scene-preview-light') === 'off' ? 'on' : 'off');
    return pupDraw();
  }
  if (a === 'scene_prepare') {
    const result = await api('/api/live/do', { id: LV.pid, key: PUP.key, act: 'scene_prepare', gemini: true }).catch(() => null);
    toast(result && result.ok ? 'در حال آماده‌سازی؛ وضعیت در صفحهٔ لایه‌هاست.' : 'شروع ساخت صحنه ناموفق بود.');
    if (result && result.ok) pupClose();
    return;
  }
  if (a === 'mode') { PUP.mode = b.dataset.m; if (PUP.mode === 'mouth' && !PUP.mu) pupMuInit(); PUP.bone0 = null; return pupDraw(); }
  if (a === 'mtool') { PUP.mtool = b.dataset.t; PUP.bone0 = null; return pupDraw(); }
  if (a === 'mclear') { PUP.mu.strokes = []; PUP.muDirty = true; return pupDraw(); }
  if (a === 'mbdel') { PUP.mu.bones.splice(+b.dataset.i, 1); PUP.muDirty = true; return pupDraw(); }
  if (a === 'mprev') { PUP.mprev = b.dataset.v; return pupDraw(); }
  if (a === 'msave') { const r = await pupDo({ act: 'mouth', mouth: PUP.mu }, r => (r.puppet && r.puppet.mouth && r.puppet.mouth.ok) ? '👄 دهان ساخته شد' : '⚠️ دهان هنوز درست نشد؛ دلیلش زیر وضعیت نوشته شده'); if (r) pupMuInit(); return; }
  if (a === 'mreset') { const r = await pupDo({ act: 'mouth_reset' }, '↺ دهان خودکار شد'); if (r) pupMuInit(); return; }
  if (a === 'mdel') { if (!confirm('حرکت «' + b.dataset.n + '» حذف شود؟')) return; const r = await api('/api/live/do', { id: LV.pid, key: PUP.key, act: 'motion_del', name: b.dataset.n }).catch(() => null);
    if (r && r.ok) { PUP.st.motions = r.motions; pupDraw(); toast('حذف شد'); } return; }
  if (a === 'jsave') {
    if (PUP.st.sheet_pose) {
      const result = await pupDo({act: 'sheet_joints', pose: PUP.st.sheet_pose, joints: PUP.st.joints}, 'برش دوباره و بررسی پوز شروع شد.');
      if (result) { pupClose(); lvTick(); }
      return;
    }
    return pupDo({ act: 'joints', joints: PUP.st.joints, plan: PUP.st.plan }, '💾 مفصل‌ها ذخیره شد؛ قطعه‌ها از نو بریده شدند');
  }
  if (a === 'jai') return pupDo({ act: 'joints_ai' }, '🤖 مفصل‌ها دوباره پیدا شد');
  if (a === 'jreset') return pupDo({ act: 'joints_reset' }, '↺ مفصل‌ها خودکار شد');
  if (a === 'edit') { const ta = box.querySelector('[data-ppf="text"]'); const t = ta.value.trim(); if (!t) return toast('بنویس چه کار کند');
    const r = await pupDo({ act: 'edit', text: t }, r => '✨ ' + (r.msg || 'اعمال شد') + (r.how === 'ai' ? ' (هوش مصنوعی)' : '')); if (r) { const t2 = box.querySelector('[data-ppf="text"]'); if (t2) t2.value = ''; } return; }
  if (a === 'undo' || a === 'redo') return pupDo({ act: a });
  if (a === 'areset') return pupDo({ act: 'anim_reset' }, '⟲ حرکت خودکار برگشت');
  if (a === 'clip') return pupDo({ act: 'clip' }, '▶️ کلیپ آماده شد');
  if (a === 'export') return pupDo({ act: 'export' }, r => '📦 در پوشه‌ی پروژه: ' + r.dir + ' — در افتر: File › Scripts › Run Script File › build_in_ae.jsx');
});
document.addEventListener('input', ev => {
  const t = ev.target.closest('#lv-pup [data-ppf="t"]'); if (!t) return;
  PUP.t = +t.value; const lab = $('#lv-pup [data-pp-t]'); if (lab) lab.textContent = fa(PUP.t.toFixed(1));
  clearTimeout(PUP._ft); PUP._ft = setTimeout(() => { const im = $('#lv-pup .pup-fr'); if (im && im.tagName === 'IMG') im.src = pupFrameUrl(); }, 120);
});
document.addEventListener('change', async ev => {
  const s = ev.target.closest('#lv-pup [data-ppf]'); if (!s) return;
  if (s.dataset.ppf === 'actor') {
    if (PUP.busy || !pupShot()?.puppets?.[s.value]) return;
    PUP.actor = s.value; PUP.st = pupShot().puppets[s.value]; PUP.mu = null; PUP.mprev = ''; pupDraw(); return;
  }
  if (s.dataset.ppf === 'plan') return pupDo({ act: 'rebuild', plan: s.value }, 'نوع بدن عوض شد؛ مفصل‌ها از نو');
  if (s.dataset.ppf === 'face') return pupDo({ act: 'face_mode', mode: s.value }, 'کیت چهره: ' + s.options[s.selectedIndex].text);
  if (['mtype', 'mteeth', 'minside', 'mnoears'].includes(s.dataset.ppf)) {
    const k = { mtype: 'type', mteeth: 'teeth', minside: 'inside', mnoears: 'no_ears' }[s.dataset.ppf], v = s.type === 'checkbox' ? s.checked : s.value;
    if (v) PUP.mu[k] = v; else delete PUP.mu[k];
    if (k === 'type') PUP.mu.lm = {};                   // another kind of mouth has other points
    PUP.muDirty = true; return pupDraw();
  }
  if (s.dataset.ppf === 'mr') { PUP.mr = +s.value; return; }
  if (s.dataset.ppf === 'mpic' && s.files && s.files[0]) {
    const fr = new FileReader(); fr.onload = () => pupDo({ act: 'mouth_inside', png: fr.result }, '🖼️ عکس داخل دهان گذاشته شد').then(r => r && pupMuInit()); fr.readAsDataURL(s.files[0]);
  }
});
function pupSvgPt(svg, ev) { const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY; return pt.matrixTransform(svg.getScreenCTM().inverse()); }
document.addEventListener('pointerdown', ev => {
  if (PUP.mode === 'mouth') {
    const svg = ev.target.closest('#lv-pup .pup-ed svg'); if (!svg) return;
    const off = PUP.st.offset || [0, 0], q = pupSvgPt(svg, ev), f = [Math.round((q.x + off[0]) * 10) / 10, Math.round((q.y + off[1]) * 10) / 10];
    const m = ev.target.closest('circle[data-m]');
    if (m && PUP.mtool === 'pts') { PUP.drag = { c: m, svg, m: m.dataset.m }; m.setPointerCapture(ev.pointerId); ev.preventDefault(); return; }
    if (PUP.mtool === 'add' || PUP.mtool === 'del') { PUP.paint = { svg, last: f }; PUP.mu.strokes.push([f[0], f[1], PUP.mr, PUP.mtool === 'add' ? 1 : -1]); PUP.muDirty = true;
      svg.setPointerCapture(ev.pointerId); ev.preventDefault(); svg.innerHTML = pupMouthSvg(off, +svg.dataset.sc || 1); return; }
    if (PUP.mtool === 'bone') { if (!PUP.bone0) PUP.bone0 = f; else { PUP.mu.bones.push({ name: '', base: PUP.bone0, tip: f }); PUP.bone0 = null; PUP.muDirty = true; } pupDraw(); return; }
    return;
  }
  const c = ev.target.closest('#lv-pup circle[data-j]'); if (!c) return;
  const svg = c.ownerSVGElement; PUP.drag = { c, svg, k: c.dataset.j }; c.setPointerCapture(ev.pointerId); ev.preventDefault();
});
document.addEventListener('pointermove', ev => {
  if (PUP.paint) {
    const p = PUP.paint, off = PUP.st.offset || [0, 0], q = pupSvgPt(p.svg, ev), f = [Math.round((q.x + off[0]) * 10) / 10, Math.round((q.y + off[1]) * 10) / 10];
    if (Math.hypot(f[0] - p.last[0], f[1] - p.last[1]) < PUP.mr * 0.5 || PUP.mu.strokes.length >= 400) return;
    p.last = f; PUP.mu.strokes.push([f[0], f[1], PUP.mr, PUP.mtool === 'add' ? 1 : -1]); p.svg.innerHTML = pupMouthSvg(off, +p.svg.dataset.sc || 1); return;
  }
  const d = PUP.drag; if (!d) return;
  if (d.m) { const off = PUP.st.offset || [0, 0], q = pupSvgPt(d.svg, ev); pupMSet(d.m, [Math.round((q.x + off[0]) * 10) / 10, Math.round((q.y + off[1]) * 10) / 10]);
    d.svg.innerHTML = pupMouthSvg(off, +d.svg.dataset.sc || 1); d.c = d.svg.querySelector(`circle[data-m="${d.m}"]`); return; }
  const pt = d.svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
  const q = pt.matrixTransform(d.svg.getScreenCTM().inverse());
  d.c.setAttribute('cx', q.x); d.c.setAttribute('cy', q.y);
  const off = PUP.st.offset || [0, 0]; PUP.st.joints[d.k] = [Math.round((q.x + off[0]) * 10) / 10, Math.round((q.y + off[1]) * 10) / 10];
  const J = PUP.st.joints, jc = k => [J[k][0] - off[0], J[k][1] - off[1]];
  d.svg.querySelectorAll('line').forEach((ln, i) => { const b = (PUP.st.bones || []).filter(b => J[b[1]] && J[b[2]])[i]; if (!b) return;
    const [x1, y1] = jc(b[1]), [x2, y2] = jc(b[2]); ln.setAttribute('x1', x1); ln.setAttribute('y1', y1); ln.setAttribute('x2', x2); ln.setAttribute('y2', y2); });
});
document.addEventListener('pointerup', () => {
  if (PUP.paint) { PUP.paint = null; return pupDraw(); }
  if (PUP.drag) { const wasM = !!PUP.drag.m; PUP.drag = null; if (wasM) return pupDraw(); const b = $('#lv-pup [data-pp="jsave"]'); if (b) b.classList.add('glow'); }
});

/* ---------- 1.5.10: 🌿 the moving zones of a place (Gemini finds them once per place · you fix them with a brush) ---------- */
const ZE = { key: '', kind: 1, r: 34, down: false, last: null, busy: false, w: 0, h: 0 };
const ZE_K = [[1, '🌿 درخت و گیاه', [60, 200, 80]], [2, '💧 آب', [40, 140, 255]], [3, '☁️ آسمان و ابر', [180, 120, 255]], [4, '✨ گرد و غبار', [255, 210, 90]], [5, '🔥 آتش', [255, 90, 40]], [0, '🧽 پاک‌کن', null]];
const ZE_N = { foliage: '🌿', water: '💧', sky: '☁️', dust: '✨', fire: '🔥' };
function zeSum(z) { const k = Object.keys((z && z.sum) || {}); return k.length ? k.map(x => ZE_N[x] || '').join('') : (z && z.file ? '· هیچ' : ''); }
function zeShot() { return ((LV.st || {}).shots || []).find(s => s.key === ZE.key); }
function zeEl() { let el = $('#lv-ze'); if (!el) { el = document.createElement('div'); el.id = 'lv-ze'; document.body.appendChild(el); } return el; }
async function zeOpen(key) {
  ZE.key = key; const s = zeShot(); if (!s || !s.zones) return;
  const z = s.zones, el = zeEl(), users = ((LV.st || {}).shots || []).filter(x => x.zones && x.zones.key === z.key).map(x => fa(+x.key.slice(5)));
  el.className = 'on';
  el.innerHTML = `<div class="ze-box"><div class="ze-head"><b>🌿 ناحیه‌های متحرک · ${/^shot_\d+$/.test(z.key) ? 'پس‌زمینه‌ی شات ' + fa(+z.key.slice(5)) : esc(z.key)}</b>
      <span class="faint">${users.length > 1 ? 'مشترک بین شات‌های ' + users.join('، ') + ' (یک بار برای همه)' : 'فقط همین شات'} · ${z.by === 'brush' ? 'دست تو' : z.by === 'gemini' ? 'پیدا شده با Gemini' : z.by === 'auto' ? 'حدس از روی رنگ' : 'هنوز پیدا نشده (با «ساخت لایه‌ها» پیدا می‌شود)'}</span>
      <span class="grow"></span><button class="tb" onclick="zeClose()" title="بستن">✕</button></div>
    <div class="ze-tools">${ZE_K.map(([k, t, c]) => `<button class="btn sm ze-k${ZE.kind === k ? ' on' : ''}" data-zk="${k}" onclick="zeKind(${k})" style="${c ? `--zc:rgb(${c.join(',')})` : ''}">${t}</button>`).join('')}
      <label class="ze-r">قلم <input type="range" min="6" max="120" value="${ZE.r}" oninput="ZE.r=+this.value"></label></div>
    <div class="ze-stage"><img id="ze-img" alt=""><canvas id="ze-ov"></canvas></div>
    <p class="faint small">روی جاهایی که باید آرام تکان بخورند رنگ بزن (برگ‌ها، علف، آب، آسمان). تنه‌ی درخت، سنگ و زمین را رنگ نزن. حرکت عمداً کم است.</p>
    <div class="ze-foot"><button class="btn sm pri" onclick="zeSave()">💾 ذخیره و ساخت دوباره‌ی پس‌زمینه</button><button class="btn sm" onclick="zeAI()">🤖 دوباره با Gemini</button>
      <button class="btn sm ghost" onclick="zeClear()">🧽 پاک کردن همه</button><span class="grow"></span><button class="btn sm ghost" onclick="zeClose()">انصراف</button></div></div>`;
  const img = $('#ze-img'), cv = $('#ze-ov');
  await new Promise(res => { img.onload = res; img.onerror = res; img.src = z.src_url; });
  const k = Math.min(1, 900 / Math.max(img.naturalWidth || 1, img.naturalHeight || 1));
  ZE.w = cv.width = Math.max(1, Math.round((img.naturalWidth || 540) * k)); ZE.h = cv.height = Math.max(1, Math.round((img.naturalHeight || 960) * k));
  await zeLoadMask(z.file_url);
  cv.onpointerdown = e => { ZE.down = true; ZE.last = null; cv.setPointerCapture(e.pointerId); zePaint(e); };
  cv.onpointermove = e => { if (ZE.down) zePaint(e); };
  cv.onpointerup = cv.onpointercancel = () => { ZE.down = false; ZE.last = null; };
}
async function zeLoadMask(url) {
  const cv = $('#ze-ov'); if (!cv) return; const g = cv.getContext('2d'); g.clearRect(0, 0, cv.width, cv.height);
  if (!url) return;
  const m = new Image(); await new Promise(res => { m.onload = res; m.onerror = res; m.src = url; });
  if (!m.naturalWidth) return;
  const t = document.createElement('canvas'); t.width = cv.width; t.height = cv.height; const tg = t.getContext('2d'); tg.imageSmoothingEnabled = false;
  tg.drawImage(m, 0, 0, t.width, t.height);
  const d = tg.getImageData(0, 0, t.width, t.height), o = g.createImageData(t.width, t.height);
  const C = {}; ZE_K.forEach(([k, , c]) => { if (c) C[k] = c; });
  for (let i = 0; i < d.data.length; i += 4) { const c = C[d.data[i]]; if (c) { o.data[i] = c[0]; o.data[i + 1] = c[1]; o.data[i + 2] = c[2]; o.data[i + 3] = 140; } }
  g.putImageData(o, 0, 0);
}
function zeKind(k) { ZE.kind = k; document.querySelectorAll('#lv-ze .ze-k').forEach(b => b.classList.toggle('on', +b.dataset.zk === k)); }
function zePaint(e) {
  const cv = $('#ze-ov'), r = cv.getBoundingClientRect(), x = (e.clientX - r.left) * cv.width / r.width, y = (e.clientY - r.top) * cv.height / r.height;
  const g = cv.getContext('2d'), rad = ZE.r * cv.width / Math.max(1, r.width) / 2, c = (ZE_K.find(q => q[0] === ZE.kind) || [])[2];
  const pts = []; const L = ZE.last || [x, y], n = Math.max(1, Math.ceil(Math.hypot(x - L[0], y - L[1]) / (rad / 3)));
  for (let i = 1; i <= n; i++) pts.push([L[0] + (x - L[0]) * i / n, L[1] + (y - L[1]) * i / n]);
  for (const [px, py] of pts) {
    g.globalCompositeOperation = 'destination-out'; g.beginPath(); g.arc(px, py, rad, 0, 7); g.fill();
    if (c) { g.globalCompositeOperation = 'source-over'; g.fillStyle = `rgba(${c[0]},${c[1]},${c[2]},${140 / 255})`; g.beginPath(); g.arc(px, py, rad, 0, 7); g.fill(); }
  }
  g.globalCompositeOperation = 'source-over'; ZE.last = [x, y];
}
async function zeDo(body, msg) {
  if (ZE.busy) return; ZE.busy = true; const el = zeEl(); el.classList.add('busy');
  try {
    const r = await api('/api/live/do', { id: LV.pid, key: ZE.key, ...body });
    if (!r || !r.ok) { toast(r && r.err === 'busy' ? 'لایه‌ها در حال ساخت است؛ کمی بعد' : '⚠️ ' + ((r && (r.msg || r.err)) || 'نشد'), 4000); return null; }
    toast(msg(r), 5000); return r;
  } finally { ZE.busy = false; el.classList.remove('busy'); }
}
async function zeRebuild(r) {
  const keys = (r && r.shots && r.shots.length) ? r.shots : [ZE.key];
  await api('/api/live/do', { act: 'build', id: LV.pid, force: false, keys }); LV.sig = ''; await lvLoad(); lvTick();
}
async function zeSave() {
  const cv = $('#ze-ov'); if (!cv) return;
  const r = await zeDo({ act: 'zones_save', png: cv.toDataURL('image/png') }, r => '✓ ناحیه‌ها ذخیره شد' + (r.shots && r.shots.length > 1 ? ` (برای ${fa(r.shots.length)} شات این محیط)` : '') + '؛ پس‌زمینه‌ی زنده دوباره ساخته می‌شود');
  if (r) { zeClose(); await zeRebuild(r); }
}
async function zeAI() {
  const r = await zeDo({ act: 'zones_ai' }, r => r.by === 'gemini' ? '🤖 Gemini ناحیه‌ها را دوباره پیدا کرد' : 'هوش مصنوعی در دسترس نبود؛ از روی رنگ حدس زده شد');
  if (r) { LV.sig = ''; await lvLoad(); const s = zeShot(); await zeLoadMask(s && s.zones && s.zones.file_url); }
}
function zeClear() { const cv = $('#ze-ov'); if (cv) cv.getContext('2d').clearRect(0, 0, cv.width, cv.height); }
function zeClose() { const el = $('#lv-ze'); if (el) { el.className = ''; el.innerHTML = ''; } }
