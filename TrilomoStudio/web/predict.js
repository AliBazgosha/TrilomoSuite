/* Trilomo Studio 0.10.4 – result prediction: the range for the active project (why, critique, nearest reference videos),
   accuracy of every past prediction against the real 7-day views (always visible), and the data sources
   (own channel: public numbers, YouTube Analytics read-only or a Studio CSV; reference channels). */
'use strict';
const PR = { st: null, sub: 'project', busy: false, timer: 0 };
const prOn = () => { const p = $('#pg-predict'); return p && p.classList.contains('on'); };
const prN = n => n == null ? '—' : fa(Number(n).toLocaleString('en-US'));
const PR_SRC_FA = { own: 'میانه‌ی بازدید ۷ روزه‌ی Shorts خودت', prior: 'تخمین اولیه از اندازه‌ی کانال و داده‌ی مرجع' };

PAGES.predict = async (pg, t) => {
  PR.sub = (t && t.sub) || 'project';
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  await prLoad(pg, true);
  clearTimeout(PR.timer);
  const tick = async () => { if (prOn()) await prLoad(pg); PR.timer = setTimeout(tick, PR.st && PR.st.src && ((PR.st.src.oauth.sync || {}).running || ((PR.st.src.refs || {}).job || {}).running) ? 2500 : 15000); };
  PR.timer = setTimeout(tick, 4000);
};

async function prLoad(pg, force) {
  const a = act();
  const r = await api('/api/predict' + (a ? '?id=' + encodeURIComponent(a.id) : '')).catch(() => null);
  if (!r || !r.ok) { if (force) pg.innerHTML = `<div class="card"><p class="sub">${esc((r && r.err) || 'پیش‌بینی در دسترس نیست')}</p></div>`; return; }
  const sig = JSON.stringify([r.pred && r.pred.at, r.acc && r.acc.total, r.acc && r.acc.n, r.src, r.link, PR.sub, PR.busy]);
  if (!force && sig === PR.sig) return;
  PR.sig = sig; PR.st = r;
  prDraw(pg);
}

function prDraw(pg) {
  const r = PR.st;
  if (PR.sub === 'ret') { pg.onclick = prClick; pg.onchange = prChange; return prRet(pg); }
  pg.innerHTML = PR.sub === 'acc' ? prAcc(r) : PR.sub === 'src' ? prSrc(r) : prProject(r);
  pg.onclick = prClick;
  pg.onchange = prChange;
}

/* ---------------------------------------------------------------- the range bar */
function prdBar(p, actual) {
  const lo = Math.max(1, p.lo), hi = Math.max(lo + 1, p.hi), top = Math.max(hi, actual || 0) * 1.25, L = Math.log, w = v => Math.max(0, Math.min(100, L(Math.max(1, v)) / L(top) * 100));
  return `<div class="pr-bar"><div class="pr-rng" style="right:${w(lo)}%;width:${w(hi) - w(lo)}%"></div><i class="pr-mid" style="right:${w(p.mid)}%"></i>
    ${actual != null ? `<i class="pr-act" style="right:${w(actual)}%" title="واقعی"></i>` : ''}</div>
    <div class="pr-lbl"><span>بدبینانه <b class="tnum">${prN(p.lo)}</b></span><span>محتمل <b class="tnum">${prN(p.mid)}</b></span><span>خوش‌بینانه <b class="tnum">${prN(p.hi)}</b></span></div>`;
}

function prProject(r) {
  const a = act();
  if (!a) return aqNoProj('پیش‌بینی مال یک پروژه است. یک پروژه را فعال کن (دقت پیش‌بینی‌های قبلی در زبانه‌ی «دقت پیش‌بینی‌ها» است).');
  const p = r.pred, ln = r.link || {};
  const head = `<div class="card pr-hero">
    <div class="grow"><h3>${ic('pulse')} بازدید ۷ روزه‌ی «${esc(a.title || a.id)}»</h3>
      <p class="sub" style="margin:0">تخمین است، نه قول. بازه از خطای پیش‌بینی‌های قبلی خودت می‌آید؛ هرچه داده بیشتر، بازه تنگ‌تر.</p></div>
    <button class="btn sm" data-pr="run" data-ai="0" ${PR.busy ? 'disabled' : ''}>${ic('refresh')} بدون داور (رایگان)</button>
    <button class="btn pri" data-pr="run" data-ai="1" ${PR.busy ? 'disabled' : ''}>${PR.busy ? '<span class="spinner"></span>' : ic('spark')} پیش‌بینی با داور</button></div>`;
  if (!p) return head + `<div class="card"><p class="sub">هنوز پیش‌بینی نشده. وقتی اسکریپت آماده باشد مسیر خودکار خودش پیش‌بینی می‌کند (یک بار بعد از اسکریپت، یک بار در پایان)؛ یا همین حالا دکمه را بزن.</p></div>`;
  const parts = Object.entries(p.parts || {}).sort((x, y) => Math.abs(y[1].x) - Math.abs(x[1].x));
  const sim = (p.parts || {}).sim, rub = p.rubric;
  return head + `
  <div class="grid g2" style="margin-top:14px;align-items:start">
    <div class="card"><div class="row" style="justify-content:space-between"><h3>بازه</h3><span class="pill">${esc(p.stage === 'final' ? 'نهایی (بعد از تدوین)' : 'از روی اسکریپت')}</span></div>
      ${prdBar(p, ln.actual)}
      <div class="pr-kv">
        <span>پایه</span><b class="tnum">${prN(p.base)}</b><small>${esc(PR_SRC_FA[p.base_how] || '')}${p.n_own ? ' · ' + fa(p.n_own) + ' ویدیو' : ''}</small>
        <span>ضریب</span><b class="tnum">×${fa(p.mult)}</b><small>${p.learned ? 'مدل یادگیری روی داده‌ی خودت هم در آن است' : 'داور + شباهت به مرجع + شواهد'}</small>
        <span>اطمینان</span><b>${esc(p.conf)}</b><small>پهنای بازه σ=${fa(p.sigma)}</small>
        ${ln.actual != null ? `<span>واقعی</span><b class="tnum">${prN(ln.actual)}</b><small>${ln.actual >= p.lo && ln.actual <= p.hi ? 'داخل بازه' : 'بیرون بازه'}</small>` : ''}
      </div>
      <div class="field" style="margin-top:12px"><label>لینک ویدیوی منتشرشده (برای مقایسه با نتیجه‌ی واقعی؛ خالی = خودش از روی عنوان پیدا می‌کند)</label>
        <div class="row" style="flex-wrap:nowrap"><input class="inp ltr" id="prLink" placeholder="https://youtube.com/shorts/…" value="${esc(ln.video ? 'https://youtube.com/shorts/' + ln.video : '')}"><button class="btn sm" data-pr="link">${ic('ok')} ثبت</button></div></div>
      ${(ln.hist || []).length > 1 ? `<div class="faint" style="font-size:11.5px;margin-top:8px">تاریخچه: ${ln.hist.slice(-5).map(h => `${prN(h.mid)} (${h.stage === 'final' ? 'نهایی' : 'اسکریپت'})`).join(' ← ')}</div>` : ''}
    </div>
    <div class="card"><h3>چرا این عدد</h3>
      <div class="pr-parts">${parts.map(([k, v]) => `<div class="pr-part ${v.x > 0.005 ? 'up' : v.x < -0.005 ? 'down' : ''}"><span class="tnum">${v.x > 0 ? '+' : ''}${fa(Math.round((Math.exp(v.x) - 1) * 100))}٪</span><span>${esc(v.fa)}</span></div>`).join('')}</div>
      ${p.ai_err ? `<div class="faint" style="font-size:12px;margin-top:8px">داور اجرا نشد: ${esc(p.ai_err)}</div>` : ''}
    </div>
  </div>
  ${rub ? `<div class="card" style="margin-top:14px"><div class="row" style="justify-content:space-between"><h3>${ic('eye')} داور معیاری</h3><span class="pill tnum">${fa(rub.overall)}/۱۰</span></div>
    <div class="pr-rub">${[['hook', 'هوک'], ['gap', 'شکاف کنجکاوی'], ['clarity', 'وضوح'], ['payoff', 'پرداخت'], ['pace', 'ریتم'], ['humor', 'طنز'], ['title_match', 'هماهنگی عنوان'], ['loop', 'لوپ']].map(([k, l]) => `<div><small>${l}</small><div class="pr-meter"><i style="width:${(rub[k] || 0) * 10}%"></i></div><b class="tnum">${fa(rub[k] || 0)}</b></div>`).join('')}</div>
    ${(rub.critique_fa || []).length ? `<ul class="qa-items">${rub.critique_fa.map(c => `<li class="warn"><span>${esc(c)}</span></li>`).join('')}</ul>` : ''}
    ${(rub.fixes_en || []).length ? `<details style="margin-top:8px"><summary class="faint" style="cursor:pointer;font-size:12.5px">پیشنهادهای بازنویسی (همین‌ها در «آزمون و خطا» اعمال می‌شوند)</summary><ul class="ltr" style="font-size:12.5px">${rub.fixes_en.map(f => `<li>${esc(f)}</li>`).join('')}</ul></details>` : ''}
    <div class="row" style="margin-top:8px"><span class="faint" style="font-size:11.5px">${esc(rub.model || '')}</span><span class="grow"></span><button class="btn sm" data-pr="iterate">${ic('spark')} آزمون و خطا تا نسخه‌ی بهتر</button></div></div>` : ''}
  ${sim && (sim.top || []).length ? `<div class="card" style="margin-top:14px"><h3>نزدیک‌ترین ویدیوهای مرجع</h3><p class="sub">بازدید نسبت به مشترک‌های همان کانال، در مقایسه با میانه‌ی مرجع</p>
    <table class="pr-tbl"><tbody>${sim.top.map(x => `<tr><td class="ltr">${esc(x.t)}</td><td>${esc(x.c)}</td><td class="tnum ${x.x >= 1 ? 'up' : 'down'}">×${fa(x.x)}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}

/* ---------------------------------------------------------------- accuracy */
function prAcc(r) {
  const A = r.acc || {}, m = A.model || {};
  const rows = (A.rows || []);
  return `<div class="grid g4 pr-kpis">
    <div class="card"><small>پیش‌بینی‌ها</small><b class="tnum">${fa(A.total || 0)}</b><span class="faint">${fa(A.n || 0)} با نتیجه‌ی واقعی</span></div>
    <div class="card"><small>داخل بازه</small><b class="tnum">${A.hit != null ? fa(Math.round(A.hit * 100)) + '٪' : '—'}</b><span class="faint">هدف حدود ۶۰٪ (بازه‌ی ۲۰ تا ۸۰ درصدی)</span></div>
    <div class="card"><small>خطای معمول</small><b class="tnum">${A.err_x != null ? '×' + fa(A.err_x) : '—'}</b><span class="faint">میانه‌ی فاصله‌ی محتمل تا واقعی</span></div>
    <div class="card"><small>سوگیری</small><b class="tnum">${A.bias != null ? '×' + fa(A.bias) : '—'}</b><span class="faint">${A.bias == null ? '' : A.bias > 1.15 ? 'کم‌تخمین می‌زند' : A.bias < 0.87 ? 'بیش‌تخمین می‌زند' : 'متعادل'}</span></div>
  </div>
  <div class="card" style="margin-top:14px"><div class="row" style="justify-content:space-between"><h3>${ic('pulse')} پیش‌بینی در برابر واقعی</h3>
    <span class="row"><span class="faint" style="font-size:12px">مدل: ${m.kind === 'ridge' ? 'یادگیری روی داده‌ی خودت' : 'داور + مرجع'} · ${fa(m.n || 0)}/${fa(A.need || 20)} ویدیو برای مدل یادگیری${m.rubric_a ? ' · شیب داور ' + fa(m.rubric_a) : ''}</span>
    <button class="btn sm" data-pr="refresh">${ic('refresh')} به‌روزرسانی و آموزش دوباره</button></span></div>
    ${rows.length ? `<table class="pr-tbl"><thead><tr><th>ویدیو</th><th>مرحله</th><th>بازه</th><th>واقعی (۷ روز)</th><th></th></tr></thead><tbody>${rows.map(x => {
      const ok = x.actual != null && x.actual >= x.lo && x.actual <= x.hi;
      return `<tr><td><b>${esc(x.title || x.pid)}</b><div class="faint" style="font-size:11px">${new Date((x.at || 0) * 1000).toLocaleDateString('fa-IR')}${x.video ? ' · <span class="ltr">' + esc(x.video) + '</span>' + (x.linked === 'title' ? ' (از روی عنوان)' : '') : ''}</div></td>
        <td>${x.stage === 'final' ? 'نهایی' : 'اسکریپت'}</td><td class="tnum">${prN(x.lo)} – ${prN(x.hi)}<div class="faint">محتمل ${prN(x.mid)}</div></td>
        <td class="tnum">${x.actual != null ? prN(x.actual) : '<span class="faint">منتظر انتشار / ۷ روز</span>'}</td>
        <td>${x.actual != null ? `<span class="pill ${ok ? 'ok' : 'warn'}">${ok ? 'داخل بازه' : 'بیرون'}</span>` : ''}</td></tr>`;
    }).join('')}</tbody></table>` : '<p class="sub">هنوز پیش‌بینی‌ای ثبت نشده. هر پروژه که اسکریپتش آماده شود، این‌جا می‌آید و بعد از ۷ روز از انتشار با بازدید واقعی مقایسه می‌شود.</p>'}
  </div>`;
}

/* ---------------------------------------------------------------- sources */
function prSrc(r) {
  const s = r.src || {}, o = s.oauth || {}, an = s.analytics || {}, rf = s.refs || {}, op = r.opts || {}, own = r.own || {};
  const job = rf.job || {};
  return `<div class="grid g2" style="align-items:start">
  <div class="card"><h3>${ic('folder')} کانال خودت</h3>
    <p class="sub">عددهای عمومی (بازدید ۷ روزه، طول، زمان انتشار) را هسته‌ی محتوا روزی یک بار بدون ورود می‌خواند (آزمایشگاه اسکریپت › آمار کانال). برای درصد تماشا، نگه‌داشت، CTR و مشترک جذب‌شده یکی از این دو:</p>
    <div class="pr-kv"><span>کانال</span><b class="ltr">${esc(own.channel || '—')}</b><small>${fa(own.n || 0)} ویدیو · ${fa(own.short_n || 0)} Short بالای ۳ روز</small>
      <span>Analytics</span><b>${an.n ? fa(an.n) + ' ویدیو' : '—'}</b><small>${an.src === 'oauth' ? 'از YouTube Analytics' : an.src === 'csv' ? 'از فایل CSV' : ''}${an.at ? ' · ' + new Date(an.at * 1000).toLocaleDateString('fa-IR') : ''}</small></div>
    <h4 style="margin:14px 0 6px">۱) اتصال فقط‌خواندنی YouTube Analytics</h4>
    ${o.connected ? `<div class="row"><span class="pill ok">وصل است</span><button class="btn sm" data-pr="sync">${ic('refresh')} خواندن دوباره</button><button class="btn sm ghost" data-pr="disconnect">قطع اتصال</button>
       ${o.sync && o.sync.running ? `<span class="spinner"></span><small>${esc(o.sync.msg || '')}</small>` : o.sync && o.sync.error ? `<small class="faint">${esc(o.sync.error)}</small>` : o.sync && o.sync.msg ? `<small>${esc(o.sync.msg)}</small>` : ''}</div>` : `
    <details ${o.client ? '' : 'open'}><summary style="cursor:pointer;font-size:13px">راهنمای ساخت کلید در Google Cloud (یک بار، حدود ۱۰ دقیقه)</summary>
      <ol class="pr-guide">
        <li><span class="ltr">console.cloud.google.com</span> را باز کن و یک پروژه‌ی تازه بساز (مثلاً Trilomo).</li>
        <li>APIs &amp; Services › Library: دو API را Enable کن: <b class="ltr">YouTube Analytics API</b> و <b class="ltr">YouTube Data API v3</b>.</li>
        <li>OAuth consent screen: نوع External، اسم برنامه و ایمیل خودت. در Test users ایمیل همان اکانت یوتیوب را اضافه کن.</li>
        <li>Credentials › Create credentials › OAuth client ID › نوع <b class="ltr">Web application</b>.</li>
        <li>در Authorized redirect URIs دقیقاً این را بگذار: <code class="ltr">${esc(o.redirect || '')}</code></li>
        <li>Client ID و Client secret را این‌جا بچسبان، ذخیره کن و «اتصال» را بزن. فقط اجازه‌ی خواندن گرفته می‌شود؛ Trilomo هرگز چیزی آپلود یا عوض نمی‌کند.</li>
      </ol></details>
    <div class="field"><label>Client ID</label><input class="inp ltr" data-po="oauth_client_id" value="${esc(op.oauth_client_id || '')}"></div>
    <div class="field"><label>Client secret</label><input class="inp ltr" type="password" data-po="oauth_client_secret" placeholder="${op.oauth_client_secret ? '•••••••• (ذخیره شده)' : ''}"></div>
    <div class="row"><button class="btn sm" data-pr="opts_save">${ic('ok')} ذخیره</button><button class="btn sm pri" data-pr="oauth" ${o.client ? '' : 'disabled'}>${ic('link')} اتصال</button></div>`}
    <h4 style="margin:16px 0 6px">۲) یا فایل خروجی YouTube Studio</h4>
    <p class="sub" style="margin:0 0 6px">Studio › Analytics › Advanced mode › Content (همه‌ی ویدیوها، بازه‌ی Lifetime) › Export › CSV. خود فایل zip یا «Table data.csv» را بده.</p>
    <div class="row"><button class="btn sm" data-pr="csv">${ic('upload')} انتخاب فایل</button><input type="file" id="prCsv" accept=".csv,.zip" class="hide"></div>
  </div>
  <div class="card"><h3>${ic('lib')} کانال‌های مرجع</h3>
    <p class="sub">مجموعه‌ی داخلی تحقیق (${fa(rf.builtin || 0)} ویدیو با اندازه‌ی کانال) همیشه هست. کانال‌هایی که الگوی تو هستند را اضافه کن: عنوان، بازدید، مشترک و متن ۳ ثانیه‌ی اول ویدیوهای بیرون‌زده‌شان خوانده می‌شود.</p>
    <div class="row" style="flex-wrap:nowrap"><input class="inp ltr" id="prRef" placeholder="https://youtube.com/@channel"><button class="btn sm pri" data-pr="ref_add">${ic('plus')} افزودن</button></div>
    ${job.running ? `<div class="row" style="margin-top:8px"><span class="spinner"></span><small>${esc(job.msg || '')}</small></div>` : job.error ? `<div class="faint" style="font-size:12px;margin-top:6px">${esc(job.error)}</div>` : job.msg ? `<div class="faint" style="font-size:12px;margin-top:6px">${esc(job.msg)}</div>` : ''}
    <table class="pr-tbl" style="margin-top:10px"><tbody>${(rf.channels || []).map(c => `<tr><td><b>${esc(c.name)}</b><div class="faint ltr" style="font-size:11px">${esc(c.ch)}</div></td><td class="tnum">${prN(c.subs)} مشترک</td><td class="tnum">${fa(c.n)} ویدیو · ${fa(c.hooks)} هوک</td><td class="faint">${esc(c.at || '')}</td><td><button class="tb" data-pr="ref_del" data-ch="${esc(c.ch)}" title="حذف">${ic('trash')}</button></td></tr>`).join('') || '<tr><td class="faint">هنوز کانال مرجعی اضافه نشده</td></tr>'}</tbody></table>
    ${(rf.channels || []).length ? `<div class="row" style="margin-top:8px"><span class="grow"></span><button class="btn sm" data-pr="ref_refresh">${ic('refresh')} خواندن دوباره‌ی همه</button></div>` : ''}
    <h4 style="margin:16px 0 6px">گزینه‌ها</h4>
    <div class="row" style="padding:4px 0;flex-wrap:nowrap;gap:10px"><div class="switch ${op.ai_rubric ? 'on' : ''}" data-pso="ai_rubric"></div><span style="font-size:13px">داور معیاری (یک درخواست رایگان برای هر اسکریپت؛ نتیجه کش می‌شود)</span></div>
    <div class="field" style="display:flex;align-items:center;gap:10px;margin:6px 0"><label style="flex:1;margin:0">ویدیوهای لازم برای مدل یادگیری</label><input class="inp ltr tnum" style="width:80px" data-po="learn_min" value="${op.learn_min}"></div>
    <div class="row"><span class="grow"></span><button class="btn sm" data-pr="opts_save">${ic('ok')} ذخیره</button></div>
  </div></div>`;
}

/* ---------------------------------------------------------------- actions */
/* ---------------------------------------------------------------- 1.3.0 retention doctor */
const RT_LV = { strong: 'قوی', ok: 'در هدف', weak: 'ضعیف' };
const rtPct = v => v == null ? '—' : fa(Math.round(v)) + '٪';
function rtCurve(c, midAt) {
  if (!c || c.length < 4) return '<p class="faint" style="font-size:12px;margin:0">منحنی نگه‌داشت ندارد (فقط با اتصال YouTube Analytics، برای ۲۵ ویدیوی اول)</p>';
  const top = Math.max(1.05, ...c.map(p => p[1])), X = x => (x * 220).toFixed(1), Y = y => (84 - (y / top) * 78).toFixed(1);
  const ln = c.map((p, i) => (i ? 'L' : 'M') + X(p[0]) + ' ' + Y(p[1])).join(' ');
  const ar = ln + ` L${X(c[c.length - 1][0])} 84 L${X(c[0][0])} 84 Z`;
  const ref = `<line x1="0" x2="220" y1="${Y(1)}" y2="${Y(1)}" stroke="var(--line2)" stroke-dasharray="3 3" stroke-width="1"/>`;
  const mk = midAt != null ? `<line x1="${X(midAt)}" x2="${X(midAt)}" y1="0" y2="84" stroke="var(--red)" stroke-width="1.2" stroke-dasharray="3 3" opacity=".8"/>` : '';
  return `<svg class="rt-curve" viewBox="0 0 220 84" preserveAspectRatio="none" aria-label="منحنی نگه‌داشت">${ref}<path class="ar" d="${ar}"/><path class="ln" pathLength="1" d="${ln}"/>${mk}</svg>`;
}
function rtItem(a) {
  const f = a.facts || {}, d = a.delta;
  return `<div class="card rt-card v3-in" style="margin-top:12px">
    <div><div class="row" style="justify-content:space-between;gap:8px"><b>${esc(a.title)}</b>
      <span class="row" style="gap:6px">${a.avp_grade ? `<span class="rt-band ${a.avp_grade}">${RT_LV[a.avp_grade]}</span>` : ''}${a.pid ? `<span class="faint" style="font-size:11px">پروژه‌ی ${esc(a.pid.split('_')[0])}</span>` : ''}</span></div>
      <div class="rt-k">
        <div><small>درصد تماشا</small><b>${rtPct(a.avp)}</b></div>
        <div><small>هدف این طول</small><b>${fa(a.band[0])}٪ <span class="faint" style="font-size:11px;font-weight:500">قوی ${fa(a.band[1])}٪</span></b></div>
        <div><small>نسبت به ۱۰ ویدیوی قبلی</small><b style="color:${d == null ? 'inherit' : d >= 0 ? 'var(--green)' : 'var(--red)'}">${d == null ? '—' : (d >= 0 ? '+' : '−') + fa(Math.abs(d)) }</b></div>
        <div><small>ماندند</small><b>${rtPct(a.stayed)}</b></div>
        <div><small>ریزش ۱۰٪ اول</small><b>${f.first_drop != null ? rtPct(f.first_drop * 100) : '—'}</b></div>
        <div><small>Loop</small><b>${f.loop == null ? '—' : f.loop ? 'دارد' : 'ندارد'}</b></div>
        <div><small>طول</small><b>${a.dur ? fa(Math.round(a.dur)) + ' ث' : '—'}</b></div>
      </div>
      <div style="font-weight:600">${a.level === 'bad' ? '🔴' : a.level === 'warn' ? '🟠' : '🟢'} ${fa(esc(a.verdict))}</div>
      <p class="rt-fix">🧪 آزمایش بعدی: ${fa(esc(a.fix))}</p></div>
    <div>${rtCurve(a.curve, (f.mid_drop || 0) >= 0.05 ? f.mid_at : null)}${a.shot && (f.mid_drop || 0) >= 0.05 ? `<p class="faint" style="font-size:11px;margin:4px 0 0">خط قرمز: ثانیه‌ی ${fa(a.mid_sec)} · شات ${fa(a.shot.n)}</p>` : ''}</div>
  </div>`;
}
async function prRet(pg) {
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  const r = await api('/api/predict/retention').catch(e => ({ ok: false, err: String(e) }));
  if (PR.sub !== 'ret' || !prOn()) return;
  const defs = '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><linearGradient id="rtg" x1="0" x2="1"><stop offset="0" stop-color="var(--acc)"/><stop offset="1" stop-color="var(--teal)"/></linearGradient><linearGradient id="rtf" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="var(--teal)" stop-opacity=".35"/><stop offset="1" stop-color="var(--teal)" stop-opacity="0"/></linearGradient></defs></svg>';
  if (!r || !r.ok) { pg.innerHTML = `<div class="card"><p class="sub">${esc((r && r.err) || 'در دسترس نیست')}</p></div>`; return; }
  const S = r.summary || {}, got = (r.items || []).filter(a => a.avp != null || a.stayed != null);
  const head = `<div class="card"><div class="row" style="justify-content:space-between"><h3>${ic('pulse')} دکتر نگه‌داشت</h3>
      <span class="row"><button class="btn sm" data-pr="ret_reload">${ic('refresh')} دوباره بخوان</button><button class="btn sm" data-pr="to_src">منبع داده</button></span></div>
    <p class="sub" style="margin:0">برای هر ویدیوی منتشرشده یک تشخیص و یک آزمایش بعدی. هدف درصد تماشا به طول ویدیو بستگی دارد (زیر ۱۵ ثانیه ۶۰٪، ۱۵ تا ۳۰ ثانیه ۵۰٪، ۳۰ تا ۶۰ ثانیه ۴۰٪). معیار اصلی خود کانال توست: ۱۰ ویدیوی قبلی.</p></div>`;
  if (!got.length) { pg.innerHTML = defs + head + `<div class="card" style="margin-top:12px"><p class="sub">هنوز عدد درصد تماشا یا «ماندند» نداریم. در «منبع داده» به YouTube Analytics وصل شو (فقط خواندنی)، یا خروجی CSV استودیو را بده؛ بعد این صفحه برای هر ویدیو تشخیص می‌دهد.</p></div>`; return; }
  const kpi = `<div class="grid g4 pr-kpis" style="margin-top:12px">
    <div class="card"><small>ویدیوهای بررسی‌شده</small><b class="tnum rt-big" data-count="${S.n || 0}">${fa(S.n || 0)}</b><span class="faint">${fa(S.bad || 0)} قرمز · ${fa(S.warn || 0)} نارنجی</span></div>
    <div class="card"><small>میانه‌ی درصد تماشا</small><b class="tnum rt-big">${rtPct(S.avp_med)}</b><span class="faint">۱۰ ویدیوی اخیر</span></div>
    <div class="card"><small>میانه‌ی «ماندند»</small><b class="tnum rt-big">${rtPct(S.stayed_med)}</b><span class="faint">زیر ۶۰٪ کم پخش می‌شود</span></div>
    <div class="card"><small>مشکل تکراری</small><b style="font-size:13px;line-height:1.6">${S.pattern ? esc(S.pattern) + '…' : 'الگوی مشکل تکراری نیست'}</b></div></div>`;
  pg.innerHTML = defs + head + kpi + got.map(rtItem).join('');
}

async function prDo(body) { return api('/api/predict/do', body).catch(e => ({ ok: false, err: String(e) })); }

async function prClick(ev) {
  const b = ev.target.closest('[data-pr],[data-pso]'); if (!b) return;
  const pg = $('#pg-predict');
  if (b.dataset.pso) { b.classList.toggle('on'); return; }
  const a = b.dataset.pr, id = (act() || {}).id;
  if (a === 'run') {
    PR.busy = true; prDraw(pg);
    const r = await prDo({ act: 'run', id, ai: b.dataset.ai === '1' });
    PR.busy = false;
    if (!r.ok) toast('⚠️ ' + (r.err === 'noscript' ? 'این پروژه هنوز اسکریپت ندارد' : r.err || 'نشد'), 3500);
    return prLoad(pg, true);
  }
  if (a === 'link') { const r = await prDo({ act: 'link', id, video: $('#prLink').value.trim() }); toast(r.ok ? 'ثبت شد' : '⚠️ ' + (r.err === 'noprediction' ? 'اول پیش‌بینی کن' : r.err)); return prLoad(pg, true); }
  if (a === 'iterate') return go('script', 1);
  if (a === 'ret_reload') return prRet(pg);
  if (a === 'to_src') { const t = ALL().find(x => x.id === 'predict'); const i = t ? t.tabs.findIndex(x => x.sub === 'src') : -1; return go('predict', i < 0 ? 0 : i); }
  if (a === 'refresh') { toast('به‌روزرسانی…'); const r = await prDo({ act: 'refresh' }); toast(r.ok ? (r.changed ? 'نتیجه‌های تازه ثبت شد' : 'نتیجه‌ی تازه‌ای نبود') : '⚠️ ' + r.err); return prLoad(pg, true); }
  if (a === 'opts_save') {
    const o = {};
    $$('[data-po]', pg).forEach(i => { if (i.dataset.po === 'oauth_client_secret' && !i.value) return; o[i.dataset.po] = i.value.trim(); });
    $$('[data-pso]', pg).forEach(i => { o[i.dataset.pso] = i.classList.contains('on'); });
    const r = await prDo({ act: 'opts', opts: o }); toast(r.ok ? 'ذخیره شد' : '⚠️ ' + r.err); return prLoad(pg, true);
  }
  if (a === 'oauth') {
    const r = await prDo({ act: 'oauth' });
    if (!r.ok) return toast('⚠️ ' + (r.err === 'noclient' ? 'اول Client ID را ذخیره کن' : r.err));
    api('/api/open', { what: 'url', url: r.url }).catch(() => window.open(r.url, '_blank'));
    toast('صفحه‌ی ورود گوگل در مرورگر باز شد؛ بعد از تأیید به این‌جا برگرد', 5000);
    return;
  }
  if (a === 'disconnect') { if (!confirm('اتصال YouTube Analytics قطع شود؟ (داده‌های خوانده‌شده می‌مانند)')) return; await prDo({ act: 'disconnect' }); return prLoad(pg, true); }
  if (a === 'sync') { await prDo({ act: 'sync' }); toast('در حال خواندن…'); setTimeout(() => prLoad(pg, true), 1200); return; }
  if (a === 'csv') { $('#prCsv').click(); return; }
  if (a === 'ref_add') { const u = $('#prRef').value.trim(); if (!u) return; const r = await prDo({ act: 'ref_add', url: u }); toast(r.ok ? 'در حال خواندن کانال…' : '⚠️ ' + r.err); return prLoad(pg, true); }
  if (a === 'ref_del') { if (!confirm('این کانال مرجع حذف شود؟')) return; await prDo({ act: 'ref_del', ch: b.dataset.ch }); return prLoad(pg, true); }
  if (a === 'ref_refresh') { await prDo({ act: 'ref_refresh' }); toast('در حال خواندن…'); return prLoad(pg, true); }
}

async function prChange(ev) {
  if (ev.target.id !== 'prCsv' || !ev.target.files[0]) return;
  const f = ev.target.files[0];
  toast('خواندن فایل…');
  const r = await fetch('/api/predict/csv?name=' + encodeURIComponent(f.name), { method: 'POST', body: f }).then(x => x.json()).catch(e => ({ ok: false, err: String(e) }));
  toast(r.ok ? `${fa(r.n)} ویدیو خوانده شد` : '⚠️ ' + (r.err === 'columns' ? 'ستون‌های بازدید / ویدیو پیدا نشد' : r.err === 'nocsv' ? 'داخل zip فایل CSV نبود' : r.err), 4000);
  ev.target.value = '';
  prLoad($('#pg-predict'), true);
}
