/* Trilomo Studio 0.10 – QA of every station (script, images, voice, edit, output) + the face-style kit + QA options.
   Every gate repairs what it can itself; the rest is listed here with the reason and the fix. */
'use strict';
const QAP = { pid: '', timer: 0, st: null };
const QA_ST = [
  ['script', 'اسکریپت', 'pen', 'script', 'ادعاها، هوک، طول، لحن، قانون‌های لومو'],
  ['images', 'تصویرها', 'image', 'board', 'برگه‌ها، هر شات، یکدستی مجموعه'],
  ['voice', 'صدا', 'mic', 'analyze', 'بلندی، کلیپ، سکوت، کلمه‌ها با متن (Whisper)'],
  ['edit', 'تدوین', 'cut', 'lumo', 'ریتم، کپشن، لومو ۲ تا ۳ بار، محدوده‌ی امن'],
  ['output', 'خروجی', 'film', 'qc', 'کنترل کیفیت نهایی + داوری فریم‌های کلیدی'],
];
const QA_L = { ok: ['ok', '✔', 'قبول'], warn: ['warn', '⚠', 'هشدار'], bad: ['bad', '✖', 'رد'], pending: ['', '…', 'منتظر'] };
const QA_ERR = { noboard: 'این پروژه هنوز استوری‌بورد ندارد', noimages: 'هنوز تصویری از روبات نیامده', core_off: 'هسته‌ی محتوا روشن نیست', robot_timeout: 'روبات تصویر جواب نداد', robot_busy: 'روبات تصویر مشغول بود' };
const qaOn = () => { const p = $('#pg-qa'); return p && p.classList.contains('on'); };

PAGES.qa = async pg => {
  const a = act();
  if (!a) { pg.innerHTML = aqNoProj('گزارش QA مال یک پروژه است. یک پروژه را فعال کن.'); return; }
  QAP.pid = a.id;
  pg.innerHTML = '<div class="dempty"><div class="spinner"></div></div>';
  await qaLoad(pg, true);
  clearTimeout(QAP.timer);
  const tick = async () => { if (qaOn()) await qaLoad(pg); QAP.timer = setTimeout(tick, ((QAP.st || {}).images || {}).run && QAP.st.images.run.running ? 2500 : 8000); };
  QAP.timer = setTimeout(tick, 3000);
};

async function qaLoad(pg, force) {
  const r = await api('/api/qa?id=' + encodeURIComponent(QAP.pid)).catch(() => null);
  if (!r || !r.ok) { if (force) pg.innerHTML = `<div class="card"><p class="sub">${esc((r && r.err) || 'گزارش در دسترس نیست')}</p></div>`; return; }
  const sig = JSON.stringify([r.report, r.images.run, r.images.report && r.images.report.at]);
  if (!force && sig === QAP.sig) return;
  QAP.sig = sig; QAP.st = r;
  qaDraw(pg);
}

function qaDraw(pg) {
  const r = QAP.st, rep = r.report || {}, S = rep.stations || {}, im = r.images || {}, run = im.run || {}, k = im.kit || {}, o = r.opts || {};
  const ov = QA_L[rep.overall] || QA_L.pending;
  pg.innerHTML = `
  <div class="qa-top card">
    <div class="qa-ring ${ov[0]}">${ov[1]}</div>
    <div class="grow"><h3>QA کل پروژه: ${ov[2]}</h3><p class="sub" style="margin:0">هر ایستگاه اول خودش درست می‌کند؛ هرچه ماند این‌جا با دلیل و راه‌حل می‌آید. گزارش در <span class="ltr">10_export</span> هم ذخیره می‌شود (json و txt).</p></div>
    ${run.running ? `<span class="spinner"></span><small style="max-width:260px">${esc(run.msg || '')}</small><button class="btn sm" data-qa="stop">${ic('stop')} توقف</button>` :
      `${run.err ? `<span class="pill warn" title="${esc(run.err)}">${esc(QA_ERR[run.err] || run.err)}</span>` : ''}<button class="btn pri" data-qa="unify">${ic('spark')} همه‌ی تصویرها را یکدست کن</button>`}
  </div>
  <div class="qa-grid">${QA_ST.map(([key, t, icon, gk, d]) => {
    const v = S[key], l = QA_L[(v || {}).s] || QA_L.pending;
    const items = ((v || {}).items || []).filter(i => i.s !== 'ok');
    return `<div class="card qa-st ${l[0]}">
      <div class="row" style="gap:8px;flex-wrap:nowrap"><span class="qa-dot ${l[0]}">${l[1]}</span><b>${ic(icon)} ${t}</b><span class="grow"></span>${v && v.score != null ? `<span class="pill tnum">${fa(v.score)}/۱۰</span>` : ''}
        <button class="tb" data-qa="gate" data-k="${gk}" title="همین حالا این دروازه را اجرا کن">${ic('refresh')}</button></div>
      <div class="faint" style="font-size:11.5px;margin:4px 0 8px">${d}</div>
      ${v ? `<div style="font-size:12.5px">${esc(v.summary || '')}</div>` : '<div class="faint" style="font-size:12.5px">هنوز اجرا نشده (مسیر خودکار بعد از این ایستگاه خودش اجرا می‌کند)</div>'}
      ${(v && v.fixed && v.fixed.length) ? `<div class="qa-fixed">${v.fixed.map(f => `<div>${ic('ok')} ${esc(f)}</div>`).join('')}</div>` : ''}
      ${items.length ? `<ul class="qa-items">${items.slice(0, 12).map(i => `<li class="${(QA_L[i.s] || QA_L.pending)[0]}"><b>${esc(i.t)}</b> <span>${esc(i.v || '')}</span>${i.fix ? `<div class="faint">← ${esc(i.fix)}</div>` : ''}</li>`).join('')}</ul>` : ''}
      ${v && v.at ? `<div class="faint" style="font-size:11px;margin-top:6px">${new Date(v.at * 1000).toLocaleString('fa-IR')}</div>` : ''}
    </div>`;
  }).join('')}</div>
  ${qaImages(im)}
  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>${ic('eye')} کیت چهره (برای همه‌ی ویدیوها)</h3>
      <p class="sub">چشم، ابرو و دهان کارتونی باید در همه‌ی تصویرها دقیقاً همین شکل باشد. داور با همین متن (و اگر گذاشتی، همین تصویر) نمره می‌دهد و در ساخت دوباره هم به پرامپت اضافه می‌شود.</p>
      ${[['eyes', 'چشم‌ها'], ['brows', 'ابروها'], ['mouth', 'دهان'], ['face', 'صورت'], ['notes', 'نکته‌ی اضافه']].map(([f, l]) => `<div class="field"><label>${l}</label><textarea class="inp ltr" rows="2" data-kit="${f}">${esc(k[f] || '')}</textarea></div>`).join('')}
      <div class="row" style="align-items:center">
        ${k.has_img ? `<img src="/api/qa/kit/img?t=${Date.now()}" alt="" style="height:84px;border-radius:8px;border:1px solid var(--line)">` : '<span class="faint" style="font-size:12px">تصویر نمونه ندارد</span>'}
        <button class="btn sm" data-qa="kit_up">${ic('upload')} تصویر نمونه</button>
        ${k.has_img ? `<button class="btn sm ghost" data-qa="kit_off">${ic('trash')} حذف تصویر</button>` : ''}
        <span class="grow"></span><button class="btn sm pri" data-qa="kit_save">${ic('ok')} ذخیره‌ی کیت</button>
      </div>
      <input type="file" id="qaKitFile" accept="image/png,image/jpeg,image/webp" class="hide"></div>
    <div class="card"><h3>${ic('sliders')} تنظیمات QA</h3>
      ${[['images', 'QA تصویر در مسیر خودکار', 'bool'], ['stations', 'دروازه‌های اسکریپت، صدا، تدوین، خروجی', 'bool'], ['gate2', 'دروازه‌ی ۲ (یکدستی کل مجموعه)', 'bool'], ['video_judge', 'داوری فریم‌های ویدیوی نهایی', 'bool'], ['clip', 'شباهت CLIP (اگر نصب است)', 'bool'],
         ['max_rounds', 'حداکثر دفعه‌های ساخت دوباره‌ی هر شات', 'num'], ['pass', 'نمره‌ی قبولی (از ۱۰)', 'num'], ['flow_daily', 'اعتبار روزانه‌ی Flow', 'num'], ['hook_shots', 'شات‌های هوک (اول ساخته می‌شوند)', 'num'],
         ['wer_max', 'حداکثر خطای کلمه‌ها (WER، مثلاً 0.18)', 'num'], ['cpm_min', 'حداقل کات در دقیقه (Shorts)', 'num']].map(([f, l, t]) => t === 'bool' ?
        `<div class="row" style="padding:6px 0;flex-wrap:nowrap;gap:10px"><div class="switch ${o[f] ? 'on' : ''}" data-qo="${f}"></div><span style="font-size:13px">${l}</span></div>` :
        `<div class="field" style="display:flex;align-items:center;gap:10px;margin:6px 0"><label style="flex:1;margin:0">${l}</label><input class="inp ltr tnum" style="width:90px" data-qo="${f}" value="${o[f]}"></div>`).join('')}
      <div class="row" style="margin-top:8px"><span class="faint" style="font-size:12px">اعتبار Flow مانده‌ی امروز: ${fa(im.credits_left == null ? '—' : im.credits_left)}</span><span class="grow"></span><button class="btn sm pri" data-qa="opts_save">${ic('ok')} ذخیره</button></div></div>
  </div>`;
  pg.onclick = qaClick;
}

function qaImages(im) {
  const rep = im.report || {}, shots = rep.shots || {}, sheets = rep.sheets || {};
  const labs = Object.keys(shots).sort();
  if (!labs.length && !Object.keys(sheets).length) return '';
  const b = (rec) => { const c = (rec.cands || {})[rec.best || ''] || {}; return c; };
  const row = (lab, rec, name) => {
    const c = b(rec), l = { ok: 'ok', flag: 'bad', bad: 'bad' }[rec.s] || '';
    const j = c.j || {};
    return `<tr><td><b>${esc(name || lab)}</b></td><td><span class="pill ${l}">${rec.s === 'flag' ? '⚑ ' : ''}${c.score != null ? fa(Number(c.score).toFixed(1)) : '—'}</span></td>
      <td class="tnum ltr" style="font-size:11.5px">${['identity', 'eyes', 'brows', 'mouth', 'style', 'prompt', 'artifacts'].map(k => j[k] != null ? `<span title="${k}">${k[0].toUpperCase()}${j[k]}</span>` : '').join(' ')}</td>
      <td>${fa(rec.rounds || 0)}</td><td style="font-size:12px">${esc([c.issue_fa, ...(c.hard || []), ...((c.local || []).map(x => x[1])), rec.set_issue, rec.dupe_of ? 'شبیه شات ' + rec.dupe_of : ''].filter(Boolean).join(' · ') || '—')}</td></tr>`;
  };
  return `<div class="card" style="margin-top:14px;padding:0;overflow:auto"><div style="padding:14px 16px 0"><h3>${ic('image')} جزئیات QA تصویر</h3>
    <p class="sub">${esc(rep.summary || '')}${rep.set_consistency != null ? ' · یکدستی مجموعه ' + fa(rep.set_consistency) + '/۱۰' : ''}${(im.bible || {}).char ? ' · شخصیت قفل‌شده: <span class="ltr">' + esc(((im.bible.char.locked_en) || '').slice(0, 160)) + '…</span>' : ''}</p></div>
    <table class="md-tbl"><thead><tr><th>شات</th><th>نمره</th><th>جزئیات (هویت، چشم، ابرو، دهان، سبک، پرامپت، تمیزی)</th><th>دفعه‌ی ساخت</th><th>ایراد</th></tr></thead><tbody>
    ${Object.entries(sheets).map(([l, rec]) => row(l, rec, l === '00' ? 'برگه‌ی شخصیت' : 'محیط ' + l)).join('')}
    ${labs.map(l => row(l, shots[l], 'شات ' + fa(+l || l))).join('')}
    </tbody></table></div>`;
}

async function qaClick(ev) {
  const pg = $('#pg-qa');
  const sw = ev.target.closest('.switch[data-qo]'); if (sw) sw.classList.toggle('on');
  const b = ev.target.closest('[data-qa]'); if (!b) return;
  const id = QAP.pid;
  switch (b.dataset.qa) {
    case 'unify': { const r = await api('/api/qa/do', { id, act: 'unify' }); toast(r && r.ok ? 'QA تصویر شروع شد' : '⚠️ ' + ((r && r.err) || 'نشد'), 4000); break; }
    case 'stop': await api('/api/qa/do', { id, act: 'stop' }); toast('QA بعد از کار فعلی می‌ایستد'); break;
    case 'gate': {
      if (b.dataset.k === 'board') { const r = await api('/api/qa/do', { id, act: 'check' }); toast(r && r.ok ? 'بررسی تصویرها…' : '⚠️ ' + ((r && r.err) || 'نشد')); break; }
      const r = await api('/api/qa/do', { id, act: 'gate', k: b.dataset.k }); toast(r && r.ok ? 'دروازه اجرا شد؛ نتیجه چند ثانیه بعد این‌جا می‌آید' : '⚠️ ' + ((r && r.err) || 'نشد'), 4000);
      setTimeout(() => qaLoad(pg, true), 4000); break;
    }
    case 'kit_save': {
      const body = {}; $$('[data-kit]', pg).forEach(t => body[t.dataset.kit] = t.value);
      const r = await api('/api/qa/kit', body); toast(r && r.ok ? '✓ کیت چهره ذخیره شد' : 'نشد'); qaLoad(pg, true); break;
    }
    case 'kit_off': await api('/api/qa/kit', { img_off: true }); qaLoad(pg, true); break;
    case 'kit_up': {
      const f = $('#qaKitFile');
      f.onchange = async () => {
        const file = f.files[0]; f.value = ''; if (!file) return;
        const r = await fetch('/api/qa/kit/upload', { method: 'POST', body: file }).then(x => x.json()).catch(() => null);
        toast(r && r.ok ? '✓ تصویر نمونه‌ی کیت گذاشته شد' : 'نشد'); qaLoad(pg, true);
      };
      f.click(); break;
    }
    case 'opts_save': {
      const o = {}; $$('[data-qo]', pg).forEach(e => o[e.dataset.qo] = e.classList.contains('switch') ? e.classList.contains('on') : e.value);
      const r = await api('/api/qa/opts', { opts: o }); toast(r && r.ok ? '✓ ذخیره شد' : 'نشد'); qaLoad(pg, true); break;
    }
  }
}
