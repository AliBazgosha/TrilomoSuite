/* Trilomo Studio – phase 6: the Director (native edit inside Trilomo).
   Everything this video style needs, without opening Premiere / After Effects:
   live 9:16 preview (Ken Burns, transitions, colour, memes, green screen, Lumo, word captions, voice + SFX),
   a real timeline (shots, memes, SFX, Lumo, captions, waveform) with drag / trim / split, an inspector for every item,
   the هسته‌ی محتوا library inside, Persian commands, Gemini directing, versions, and the ffmpeg render (preview / final). */
'use strict';
const DR = {
  pid: '', info: null, edl: null, sel: null, t: 0, playing: false, pps: 46, hist: [], fut: [], saveT: 0, saving: 0, dirty: false,
  imgs: {}, vids: {}, lumo: {}, wave: null, side: 'insp', lib: { q: '', kind: '', items: [], busy: false }, projImgs: null,
  view: 'live', jobT: 0, lastJob: null, drag: null, said: null, raf: 0, sfxFired: {}, help: [],
};
const D_POS = { center: 'وسط', top: 'بالا', bottom: 'پایین', tl: 'بالا چپ', tr: 'بالا راست', bl: 'پایین چپ', br: 'پایین راست', full: 'تمام‌صفحه' };
const D_MOVE = { in: 'زوم‌این', out: 'زوم‌اوت', left: '⟵ پن', right: 'پن ⟶', up: 'تیلت ↑', down: 'تیلت ↓', still: 'ثابت', punch: 'پانچ', shake: 'لرزش', parallax: 'پارالاکس' };
const D_TRANS = { cut: 'کات', flash: 'فلش', fade: 'محو', zoom: 'زوم', whip: 'شلاقی', glitch: 'گلیچ' };
const D_GRADE = { none: 'بدون', trilomo: 'پالت تریلومو', warm: 'گرم', teal: 'تیل', punchy: 'پررنگ', vintage: 'قدیمی', bw: 'سیاه‌سفید', dark: 'تاریک' };

const dGradeTargets = [[176.53846, .48148148, 33], [121.76471, .14285714, 34], [20.98522, .80237154, 23]];
let dGradeCache;
function dGradePreview(image, amount) {
  if (!amount) return null;
  if (dGradeCache?.image === image && dGradeCache.amount === amount) return dGradeCache.canvas;
  const canvas = document.createElement('canvas');
  const size = Math.min(1, 900 / Math.max(image.naturalWidth, image.naturalHeight));
  canvas.width = Math.max(1, Math.round(image.naturalWidth * size));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * size));
  const context = canvas.getContext('2d', { willReadFrequently: true });
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const smooth = value => { const clamped = dClamp(value, 0, 1); return clamped * clamped * (3 - 2 * clamped); };
  try {
    const frame = context.getImageData(0, 0, canvas.width, canvas.height), pixels = frame.data;
    for (let index = 0; index < pixels.length; index += 4) {
      const red = pixels[index] / 255, green = pixels[index + 1] / 255, blue = pixels[index + 2] / 255;
      const high = Math.max(red, green, blue), low = Math.min(red, green, blue), chroma = high - low, light = (high + low) / 2;
      if (chroma < .085) continue;
      const saturation = chroma / (1 - Math.abs(2 * light - 1));
      if (saturation < .1) continue;
      const hue = ((high === red ? (green - blue) / chroma + 6 : high === green ? (blue - red) / chroma + 2 : (red - green) / chroma + 4) * 60) % 360;
      let best = 0, shift = 0, satShift = 0;
      for (const [target, targetSaturation, width] of dGradeTargets) {
        const delta = (target - hue + 540) % 360 - 180, score = smooth(1 - Math.abs(delta) / width);
        if (score > best) { best = score; shift = delta; satShift = targetSaturation - saturation; }
      }
      if (!best) continue;
      const power = amount / 100 * best * smooth((saturation - .1) / .2) * smooth((chroma - .085) / .11);
      const phase = ((hue + power * shift + 360) % 360) / 30;
      const amplitude = (saturation + power * satShift * .45) * Math.min(light, 1 - light);
      for (let channel = 0; channel < 3; channel++) {
        const value = (phase + (channel === 0 ? 0 : channel === 1 ? 8 : 4)) % 12;
        pixels[index + channel] = 255 * (light - amplitude * Math.max(-1, Math.min(value - 3, 9 - value, 1)));
      }
    }
    context.putImageData(frame, 0, 0);
  } catch { return null; }
  dGradeCache = {image, amount, canvas};
  return canvas;
}
const D_ANIM = { pop: 'پاپ', slide: 'سُر', fade: 'محو', shake: 'لرزش', none: 'بدون' };
const D_LPOS = { br: 'پایین راست', bl: 'پایین چپ', tr: 'بالا راست', tl: 'بالا چپ', bottom: 'پایین وسط', center: 'وسط' };
const D_CSS_GRADE = { none: 'none', warm: 'sepia(.16) saturate(1.12) contrast(1.04)', teal: 'hue-rotate(-10deg) saturate(1.06) contrast(1.06)',
  punchy: 'contrast(1.12) saturate(1.28) brightness(1.01)', vintage: 'sepia(.38) saturate(.85) contrast(.96)', bw: 'grayscale(1) contrast(1.12)', dark: 'brightness(.9) contrast(1.1) saturate(.95)' };
const dOn = () => { const p = $('#pg-director'); return p && p.classList.contains('on'); };
const dUrl = f => f ? `/api/cut/file?id=${encodeURIComponent(DR.pid)}&f=${encodeURIComponent(f)}` : '';
const dT = v => { v = Math.max(0, +v || 0); const m = Math.floor(v / 60), s = v % 60; return fa(m) + ':' + fa(s.toFixed(1).padStart(4, '0')); };
const dClamp = (v, a, b) => Math.max(a, Math.min(b, v));
const dDo = (act, b) => api('/api/cut/do', Object.assign({ id: DR.pid, act }, b || {}));
const dErr = e => ({ busy: 'یک کار دیگر در حال اجراست', nomascot: 'موتور لومو پیدا نشد؛ Trilomo را دوباره به‌روز کن', nolumores: 'طرح‌های لومو پیدا نشد (تنظیمات › لومو › پوشه‌ی طرح‌ها)', noaudio: 'صدای راوی هنوز نیست', notunderstood: 'متوجه نشدم',
  conflict: 'این تدوین جای دیگری عوض شده بود؛ نسخه‌ی تازه آمد', noproject: 'پروژه‌ای فعال نیست', noitem: 'آیتم پیدا نشد', nofile: 'فایل پیدا نشد', noshot: 'شات پیدا نشد' })[e] || e || 'نشد';

/* ================================================================ load / save / history */
PAGES.director = async (pg, t) => {
  const a = act();
  if (t && t.sub) DR.side = t.sub;
  if (!a) {
    pg.innerHTML = `<div class="card proj-cta" style="margin-top:14px"><div class="pc-ic">${ic('folder')}</div><div class="grow"><h3>اول یک پروژه را فعال کن</h3>
      <p class="sub" style="margin:0">کارگردان داخلی از صدای راوی، استوری‌بورد، بیت‌های اسکریپت و کتابخانه یک تدوین کامل می‌سازد.</p></div>
      <button class="btn pri" data-go="projects">${ic('arrow')} پروژه‌ها</button></div>`;
    return;
  }
  if (DR.pid !== a.id || !DR.edl) {
    dStop(); DR.pid = a.id; DR.edl = null; DR.sel = null; DR.hist = []; DR.fut = []; DR.wave = null; DR.projImgs = null; DR.t = 0; DR.lumo = {};
    pg.innerHTML = '<div class="dempty"><div class="spinner"></div><p class="muted">تدوین را می‌چینم…</p></div>';
  }
  await dLoad();
};
async function dLoad(keepSel) {
  const r = await api('/api/cut?id=' + encodeURIComponent(DR.pid)).catch(() => null);
  if (!r || !r.ok) { $('#pg-director').innerHTML = `<div class="dempty"><p class="muted">${esc(dErr(r && r.err))}</p></div>`; return; }
  DR.info = r; DR.edl = r.edl;
  if (!keepSel) DR.sel = DR.sel && dFind(DR.sel.k, DR.sel.id) ? DR.sel : null;
  if (!DR.wave) api('/api/cut/wave?id=' + encodeURIComponent(DR.pid)).then(w => { DR.wave = w; dDrawWave(); }).catch(() => { });
  dRender();
  if (r.job && r.job.running) dWatchJob();
}
function dSnap() { return JSON.stringify(DR.edl); }
function dEdit(fn, quiet) {
  const before = dSnap();
  fn(DR.edl);
  if (dSnap() === before) return;
  DR.hist.push(before); if (DR.hist.length > 80) DR.hist.shift(); DR.fut = [];
  dSaveSoon(); dRefresh();
}
function dSaveSoon(ms = 700) { DR.dirty = true; dSaveState(); clearTimeout(DR.saveT); DR.saveT = setTimeout(dSave, ms); }
async function dSave() {
  if (!DR.dirty || !DR.edl) return;
  if (DR.drag) { dSaveSoon(400); return; }
  DR.dirty = false; DR.saving++; dSaveState();
  const r = await dDo('save', { edl: DR.edl, rev: DR.edl.rev, quiet: 1, back: 1 }).catch(() => null);
  DR.saving--;
  if (r && r.ok) { DR.edl.rev = r.rev; if (!DR.drag && r.edl && !DR.dirty) { DR.edl = r.edl; dRefresh(); } }
  else if (r && r.err === 'conflict') { toast(dErr('conflict'), 4000); DR.edl = r.edl; dRefresh(); }
  else { DR.dirty = true; toast('ذخیره نشد؛ دوباره تلاش می‌کنم', 2500); dSaveSoon(3000); }
  dSaveState();
}
function dSaveState() {
  const e = $('#drSave'); if (!e) return;
  e.innerHTML = DR.saving || DR.dirty ? `<span class="spinner" style="width:12px;height:12px;border-width:2px"></span> ذخیره…` : `${ic('ok')} ذخیره شد · نسخه‌ی ${fa(DR.edl.rev || 0)}`;
}
function dUndo() { if (!DR.hist.length) return toast('چیزی برای برگشت نیست'); const rev = DR.edl.rev; DR.fut.push(dSnap()); DR.edl = JSON.parse(DR.hist.pop()); DR.edl.rev = rev; dSaveSoon(200); dRefresh(); toast('↶ برگشت'); }
function dRedo() { if (!DR.fut.length) return; const rev = DR.edl.rev; DR.hist.push(dSnap()); DR.edl = JSON.parse(DR.fut.pop()); DR.edl.rev = rev; dSaveSoon(200); dRefresh(); toast('↷ دوباره'); }
function dAdopt(r, say) {                // a server action returned the whole page (seed / direct / command / add …)
  if (!r || !r.ok) { toast('⚠️ ' + dErr(r && r.err), 5000); return false; }
  if (r.edl) { DR.hist.push(dSnap()); DR.fut = []; DR.info = Object.assign(DR.info || {}, r); DR.edl = r.edl; }
  if (say) toast(say, 2600);
  dRender(); return true;
}

/* ================================================================ find / select */
function dFind(k, id) {
  const E = DR.edl; if (!E) return null;
  if (k === 'lumo') return E.lumo.cues.find(x => x.id === id);
  if (k === 'hand') return ((E.hand || {}).cues || []).find(x => x.id === id);
  if (k === 'word') return E.cap.words[id];
  return (E[k] || []).find(x => x.id === id);
}
function dSelect(k, id) { DR.sel = k ? { k, id } : null; DR.side = 'insp'; dDrawSide(); dDrawTL(); }
const dShotAt = t => { const sh = DR.edl.shots; return sh.find(s => s.start <= t && t < s.end) || sh[sh.length - 1]; };

/* ================================================================ layout */
function dRender() {
  const pg = $('#pg-director'); if (!pg || !DR.edl) return;
  const I = DR.info, E = DR.edl;
  const ver = E.w > E.h;
  pg.innerHTML = `
  <div class="dr ${ver ? 'wide' : ''}">
    <div class="dr-bar">
      <div class="dr-ttl"><span class="dr-logo">${ic('film')}</span><div><b>${esc(E.title || DR.pid)}</b><small>${fa(E.shots.length)} شات · ${dT(E.dur)} · ${E.w}×${E.h}</small></div></div>
      <div class="dr-tools">
        <button class="btn pri" data-d="direct" title="هوش مصنوعی (GapGPT اگر روشن است، وگرنه Gemini) کل ویدیو را کارگردانی می‌کند: حرکت دوربین، ترنزیشن، رنگ، میم، SFX، بازی لومو و کلمه‌های تأکیدی">${ic('spark')} کارگردانی AI</button>
        <button class="btn" data-d="offline" title="بدون اینترنت، با قانون‌های سبک کانال">${ic('bolt')} کارگردانی سریع</button>
        <button class="btn" data-d="rhythm" title="کات‌این روی شات‌های بلند (حداقل ۱۵ کات در دقیقه)">${ic('refresh')} ریتم</button>
        <span class="dr-sep"></span>
        <button class="btn ghost sm" data-d="undo" title="Ctrl+Z">↶</button><button class="btn ghost sm" data-d="redo" title="Ctrl+Y">↷</button>
        <span class="dr-sep"></span>
        <button class="btn teal" data-d="render" data-q="preview" title="رندر سریع ۵۴۰×۹۶۰ برای دیدن نتیجه‌ی واقعی">${ic('play')} رندر پیش‌نمایش</button>
        <label class="ps-ck"><input type="checkbox" id="sceneLightPreview" ${localStorage.getItem('trilomo-scene-preview-light') === 'off' ? '' : 'checked'} onchange="localStorage.setItem('trilomo-scene-preview-light', this.checked ? 'on' : 'off')"> نور و سایهٔ پیش‌نمایش</label>
        <button class="btn" data-d="render" data-q="animation" title="فقط کلیپ‌های انیمیت‌شده برای تدوین اولیه، بدون خروجی نهایی">${ic('film')} رندر شات‌ها برای تدوین</button>
        <button class="btn" data-d="render" data-q="final" title="خروجی نهایی ۱۰۸۰×۱۹۲۰، ‎-14 LUFS در 10_export">${ic('rocket')} خروجی نهایی</button>
      </div>
      <span class="grow"></span>
      <span class="dr-save" id="drSave"></span>
    </div>
    <div class="dr-job hide" id="drJob"></div>
    <div class="dr-main">
      <div class="dr-stage">
        <div class="dr-vtabs">
          <button class="chip ${DR.view === 'live' ? 'on' : ''}" data-d="view" data-v="live" title="پیش‌نمایش زنده‌ی تدوین (بدون رندر)">● زنده</button>
          <button class="chip ${DR.view === 'file' ? 'on' : ''}" data-d="view" data-v="file" title="آخرین فایل رندرشده">${ic('film', 'ic')} فایل رندرشده</button>
          <span class="grow"></span><span class="faint" id="drVinfo" style="font-size:11.5px"></span>
        </div>
        <div class="dr-screen" id="drScreen">
          <canvas id="drCv" width="${ver ? 960 : 540}" height="${ver ? 540 : 960}" class="${DR.view === 'live' ? '' : 'hide'}"></canvas>
          <video id="drVid" class="${DR.view === 'file' ? '' : 'hide'}" controls playsinline></video>
          <div class="dr-empty hide" id="drNoFile"></div>
        </div>
        <div class="dr-ctrl">
          <button class="btn ghost sm" data-d="home" title="Home">⏮</button>
          <button class="btn sm dr-play" data-d="play" id="drPlay" title="Space">${ic('play')}</button>
          <button class="btn ghost sm" data-d="end" title="End">⏭</button>
          <span class="dr-tc" id="drTc">۰:۰۰٫۰</span><span class="faint">/ ${dT(E.dur)}</span>
          <span class="grow"></span>
          <button class="btn ghost sm" data-d="split" title="برش شات زیر نشانگر (S)">✂</button>
          <button class="btn ghost sm" data-d="addtext" title="متن روی تصویر در این لحظه">T+</button>
          <button class="btn ghost sm" data-d="addlumo" title="لومو در این لحظه بیاید">🦐+</button>
        </div>
        <form class="dr-cmd" id="drCmd" autocomplete="off">
          <span class="dr-cmd-ic">${ic('pen')}</span>
          <input class="inp" id="drCmdIn" placeholder="به فارسی بگو چه تغییری بدهم… مثلاً «شات ۳ زوم اوت با فلش» یا «میم شوکه روی ۱۲»">
          <button class="btn sm" type="submit">انجام بده</button>
        </form>
        <div class="dr-said" id="drSaid"></div>
      </div>
      <div class="dr-side">
        <div class="dtabs dr-stabs">
          ${[['insp', 'ویژگی‌ها'], ['lib', 'کتابخانه'], ['lumo', 'لومو'], ['notes', 'کارگردان'], ['ver', 'نسخه‌ها']].map(([k, l]) => `<button class="tab ${DR.side === k ? 'on' : ''}" data-d="side" data-v="${k}">${l}</button>`).join('')}
        </div>
        <div class="dr-sbody" id="drSide"></div>
      </div>
    </div>
    <div class="dr-tlbar">
      <b style="font-size:12.5px">تایم‌لاین</b><span class="faint" style="font-size:11.5px">کشیدن = جابه‌جا · لبه = طول · دوبار کلیک روی شات = برش · Delete = حذف</span>
      <span class="grow"></span>
      <button class="btn ghost sm" data-d="zoom" data-v="-1" title="−">−</button><span class="faint" style="font-size:11px;min-width:42px;text-align:center" id="drZoom"></span><button class="btn ghost sm" data-d="zoom" data-v="1" title="+">+</button>
      <button class="btn ghost sm" data-d="fit">جا شدن</button>
    </div>
    <div class="dr-tl" id="drTL"></div>
  </div>`;
  dSaveState(); dDrawSide(); dDrawTL(); dDrawFile(); dDraw(); dSaid();
  $('#drCmd').onsubmit = ev => { ev.preventDefault(); dCommand($('#drCmdIn').value); };
  if (DR.info.job && DR.info.job.running) dWatchJob();
}
function dRefresh() { if (!dOn() || !$('#drTL')) return; dDrawTL(); dDrawSide(true); dDraw(); dSaveState(); }

/* ================================================================ live preview (canvas) */
function dImg(f) {
  if (!f) return null;
  let im = DR.imgs[f];
  if (!im) { im = DR.imgs[f] = new Image(); im.onload = () => { if (!DR.playing) dDraw(); }; im.src = dUrl(f); }
  return im.complete && im.naturalWidth ? im : null;
}
function dVid(o) {
  let v = DR.vids[o.id];
  if (!v || v._src !== o.path) {
    v = DR.vids[o.id] = document.createElement('video'); v._src = o.path; v.src = dUrl(o.path); v.muted = true; v.playsInline = true; v.preload = 'auto';
    v.addEventListener('seeked', () => { if (!DR.playing) dDraw(); });
  }
  return v;
}
function dLumoFrame(n) {
  const L = DR.info && DR.info.lumo; if (!L || !L.frames) return null;
  n = dClamp(n, 0, L.frames - 1);
  let im = DR.lumo[n];
  if (!im) {
    im = DR.lumo[n] = new Image(); im.onload = () => { if (!DR.playing) dDraw(); };
    im.src = `/api/cut/lumo?id=${encodeURIComponent(DR.pid)}&n=${n}&a=${Math.round(L.at || 0)}`;
    const ks = Object.keys(DR.lumo); if (ks.length > 400) ks.slice(0, 120).forEach(k => delete DR.lumo[k]);
  }
  return im.complete && im.naturalWidth ? im : null;
}
const dEase = p => p * p * (3 - 2 * p);
function dPosXY(pos, W, H) {
  return ({ center: [W / 2, H * .42], top: [W / 2, H * .16], bottom: [W / 2, H * .82], tl: [W / 4, H * .16], tr: [W * 3 / 4, H * .16], bl: [W / 4, H * .82], br: [W * 3 / 4, H * .82], full: [W / 2, H / 2] })[pos] || [W / 2, H / 2];
}
const _key = document.createElement('canvas');
function dKeyed(src, w, h) {                       // green screen out (preview quality)
  _key.width = Math.max(2, w | 0); _key.height = Math.max(2, h | 0);
  const c = _key.getContext('2d', { willReadFrequently: true });
  c.clearRect(0, 0, w, h); c.drawImage(src, 0, 0, w, h);
  try {
    const d = c.getImageData(0, 0, w, h), p = d.data;
    for (let i = 0; i < p.length; i += 4) { const r = p[i], g = p[i + 1], b = p[i + 2]; if (g > 90 && g > r * 1.35 && g > b * 1.35) p[i + 3] = 0; }
    c.putImageData(d, 0, 0);
  } catch (e) { }
  return _key;
}
function dDraw() {
  const cv = $('#drCv'); if (!cv || !DR.edl || DR.view !== 'live') return;
  const E = DR.edl, W = cv.width, H = cv.height, t = DR.t, g = cv.getContext('2d'), fps = E.fps || 30;
  g.save(); g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
  // ---- picture track
  const s = dShotAt(t);
  if (s) {
    const D = Math.max(0.05, s.end - s.start), lt = t - s.start, on = lt * fps, P = dClamp(lt / D, 0, 1);
    const Ez = s.ease === 'linear' ? P : s.ease === 'fast' ? 1 - Math.pow(1 - P, 3) : dEase(P);
    let Z = Math.max(1, s.zoom || 1.15); const mv = s.move || 'in';
    if (['left', 'right', 'up', 'down', 'shake'].includes(mv)) Z = Math.max(Z, 1.12);
    let z = ({ in: 1 + (Z - 1) * Ez, out: Z - (Z - 1) * Ez, still: 1.03 + .02 * Ez, punch: 1 + (Z - 1) * Math.min(1, on / 5) + .02 * Ez })[mv] ?? Z;
    if (s.trans === 'zoom') z *= 1 + .28 * Math.pow(Math.max(0, 1 - on / 8), 2);
    const im = dImg(s.src);
    if (im) {
      const k = Math.max(W / im.naturalWidth, H / im.naturalHeight), cw0 = W / k, ch0 = H / k;
      const ox = (im.naturalWidth - cw0) / 2, oy = (im.naturalHeight - ch0) / 2;
      const cw = cw0 / z, ch = ch0 / z, xm = cw0 - cw, ym = ch0 - ch;
      let x = ({ left: xm * (1 - Ez), right: xm * Ez })[mv] ?? ((s.fx ?? .5) * cw0 - cw / 2);
      let y = ({ up: ym * (1 - Ez), down: ym * Ez })[mv] ?? ((s.fy ?? .45) * ch0 - ch / 2);
      if (mv === 'shake' || (s.shake || 0) > 0) { const A = (6 + 26 * (s.shake || .5)) / k / 1.5; x += A * Math.sin(on * 1.7) + A / 2 * Math.sin(on * 3.3); y += A * .7 * Math.cos(on * 2.1); }
      if (s.trans === 'whip') x += cw * .55 * Math.pow(Math.max(0, 1 - on / 6), 2);
      x = dClamp(x, 0, xm); y = dClamp(y, 0, ym);
      const graded = s.grade === 'trilomo' ? dGradePreview(im, s.grade_strength ?? 55) : null;
      const sourceX = graded ? graded.width / im.naturalWidth : 1, sourceY = graded ? graded.height / im.naturalHeight : 1;
      const filter = s.grade === 'none' ? '' : D_CSS_GRADE[s.grade] || '';
      g.filter = (filter + (s.trans === 'whip' && on < 5 ? ' blur(6px)' : '')).trim() || 'none';
      g.drawImage(graded || im, (ox + x) * sourceX, (oy + y) * sourceY, cw * sourceX, ch * sourceY, 0, 0, W, H);
      g.filter = 'none';
      if (s.trans === 'glitch' && on < 6) { g.globalCompositeOperation = 'screen'; g.globalAlpha = .5; g.drawImage(graded || im, (ox + x + 12 / k) * sourceX, (oy + y) * sourceY, cw * sourceX, ch * sourceY, 0, 0, W, H); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; }
    } else {
      g.fillStyle = '#16211e'; g.fillRect(0, 0, W, H); g.fillStyle = '#6a8079'; g.font = `700 ${W * .045}px Estedad, sans-serif`; g.textAlign = 'center';
      g.fillText(s.src ? 'در حال بارگذاری…' : 'شات ' + fa(s.n) + ' تصویر ندارد', W / 2, H / 2);
    }
    if (s.grade !== 'trilomo' && (s.vig || 0) > 0) { const gr = g.createRadialGradient(W / 2, H / 2, Math.min(W, H) * .3, W / 2, H / 2, Math.max(W, H) * .75); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, `rgba(0,0,0,${.35 + .5 * s.vig})`); g.fillStyle = gr; g.fillRect(0, 0, W, H); }
    if (s.trans === 'flash' && lt < .18) { g.fillStyle = `rgba(255,255,255,${1 - lt / .18})`; g.fillRect(0, 0, W, H); }
    if (s.trans === 'fade' && lt < .3) { g.fillStyle = `rgba(0,0,0,${1 - lt / .3})`; g.fillRect(0, 0, W, H); }
  }
  // ---- memes / images / text over the picture
  for (const o of E.ov) {
    if (t < o.t || t >= o.t + o.d) continue;
    const lt = t - o.t, a = o.anim || 'pop';
    let el = null, iw = 1, ih = 1;
    if (o.kind === 'video') {
      el = dVid(o); const want = (o.vin || 0) + lt;
      if (!DR.playing && Math.abs(el.currentTime - want) > .04 && el.readyState >= 1) { try { el.currentTime = want; } catch (e) { } }
      if (el.readyState < 2) continue; iw = el.videoWidth; ih = el.videoHeight;
    } else if (o.kind !== 'text') { el = dImg(o.path); if (!el) continue; iw = el.naturalWidth; ih = el.naturalHeight; }
    let [cx, cy] = dPosXY(o.pos, W, H);
    let alpha = 1, sc = 1;
    if (a === 'pop') sc = Math.min(1, .55 + .45 * Math.min(1, lt / .16) + .06 * Math.sin(Math.min(1, lt / .3) * Math.PI));
    if (a === 'fade' || o.kind === 'text') alpha = Math.min(1, lt / .12, (o.d - lt) / .12);
    if (a === 'slide') cx += W * Math.pow(Math.max(0, 1 - lt / .25), 2);
    if (a === 'shake') { cx += 8 * Math.sin(lt * 50); cy += 5 * Math.cos(lt * 43); }
    g.globalAlpha = dClamp(alpha, 0, 1);
    if (o.kind === 'text') {
      const fs = (E.cap.size * H) * .8; g.font = `900 ${fs}px ${dFont()}`; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.lineJoin = 'round'; g.lineWidth = Math.max(2, E.cap.stroke * H / 1920 * 2); g.strokeStyle = '#000'; g.strokeText(o.text || '', cx, cy); g.fillStyle = '#fff'; g.fillText(o.text || '', cx, cy);
    } else if (o.pos === 'full') {
      const k = Math.max(W / iw, H / ih); const dw = iw * k, dh = ih * k;
      g.drawImage(o.green ? dKeyed(el, Math.min(iw, 540), Math.min(iw, 540) * ih / iw) : el, (W - dw) / 2, (H - dh) / 2, dw, dh);
    } else {
      const tw = W * o.scale * sc, th = tw * ih / iw;
      g.drawImage(o.green ? dKeyed(el, Math.min(tw, 480), Math.min(tw, 480) * ih / iw) : el, cx - tw / 2, cy - th / 2, tw, th);
    }
    g.globalAlpha = 1;
  }
  // ---- Lumo (rendered PNG frames, else a placeholder where he will be)
  if (E.lumo.on !== false) {
    const shows = E.lumo.cues.filter(q => q.kind === 'show' && t >= q.t && t < q.t + q.d);
    const L = DR.info.lumo || {};
    const im = L.frames ? dLumoFrame(Math.round(t * fps)) : null;
    const lw = W * E.lumo.scale;
    const lh = im ? lw * im.naturalHeight / im.naturalWidth : lw;
    const P = { br: [W - lw * .95, H - lh * .98], bl: [-lw * .05, H - lh * .98], tr: [W - lw * .95, H * .06], tl: [-lw * .05, H * .06], bottom: [(W - lw) / 2, H - lh * .98], center: [(W - lw) / 2, (H - lh) / 2] }[E.lumo.pos] || [W - lw, H - lh];
    if (im) g.drawImage(im, P[0], P[1], lw, lh);
    else if (shows.length) {
      g.globalAlpha = .85; g.fillStyle = '#F2A33A'; g.beginPath(); g.ellipse(P[0] + lw / 2, P[1] + lh * .55, lw * .36, lh * .42, 0, 0, Math.PI * 2); g.fill();
      g.fillStyle = '#1d0f05'; g.beginPath(); g.arc(P[0] + lw * .4, P[1] + lh * .45, lw * .04, 0, 7); g.arc(P[0] + lw * .6, P[1] + lh * .45, lw * .04, 0, 7); g.fill();
      g.globalAlpha = 1; g.font = `700 ${W * .028}px Estedad, sans-serif`; g.textAlign = 'center'; g.fillStyle = '#fff';
      const face = E.lumo.cues.filter(q => q.kind === 'face' && q.t <= t).pop();
      g.fillText('لومو' + (face ? ' · ' + face.v : '') + ' (رندر نشده)', P[0] + lw / 2, P[1] + lh * .06);
    }
  }
  // ---- 1.3.5: the Narrator's hand (same motion as the render)
  dDrawHand(g, W, H, t);
  // ---- word captions (same rules as the render)
  dDrawCaption(g, W, H, t);
  g.restore();
  const tc = $('#drTc'); if (tc) tc.textContent = dT(t);
  dPlayhead();
}
/* ---- the Narrator's hand: twin of hand.py pos_at (layouts come from the server for the edit's size) */
const H_IN = .32, dEin = (t, a) => { const u = dClamp((t - a) / H_IN, 0, 1); return 1 - Math.pow(1 - u, 3); };
const dEout = (t, b, to) => { const u = dClamp((t - (b - to)) / to, 0, 1); return u * u * u; };
function dHandAct(L, t, a, b) {
  const s = a + H_IN, e = b - L.tout; if (e <= s) return 0;
  const u = dClamp((t - s) / (e - s), 0, 1), on = t >= s && t <= e ? 1 : 0, m = L.motion;
  if (m === 'pat' || m === 'tap') return on * Math.abs(Math.sin(u * (m === 'pat' ? 2 : 4) * Math.PI));
  if (m === 'push') return (t >= s ? 1 : 0) * Math.min(1, u / .6);
  if (m === 'shoo') return on * Math.abs(Math.sin(u * 3 * Math.PI));
  if (m === 'jab' || m === 'sip' || m === 'offer') return on * Math.sin(u * Math.PI);
  return 0;
}
function dHandPos(L, t, a, d) {
  const b = a + d, k = L.din * (1 - dEin(t, a)) + L.dout * dEout(t, b, L.tout), ac = dHandAct(L, t, a, b);
  return [L.x1 + L.ox * k + L.act[0] * ac, L.y1 + L.oy * k + L.act[1] * ac];
}
const DR_HIMG = {}, DR_HLQ = {};
/* 1.3.6: a cue's own mirrors -> layout key ('pat', 'pat|h', 'pat|v', 'pat|hv'), twin of hand.py lay_key */
const dHKey = q => q.v + ((q.fh || q.fv) ? '|' + (q.fh ? 'h' : '') + (q.fv ? 'v' : '') : '');
function dHandLay(q, pos) {               // the layout of a cue; mirrored ones the page does not have yet are fetched once
  const all = DR.info.hand_lay = DR.info.hand_lay || {}, lay = all[pos] = all[pos] || {}, key = dHKey(q);
  if (lay[key]) return lay[key];
  const rk = pos + '/' + key;
  if (!DR_HLQ[rk]) {
    DR_HLQ[rk] = 1;
    api(`/api/cut/handlay?id=${encodeURIComponent(DR.pid)}&pos=${pos}&key=${encodeURIComponent(key)}`).then(r => {
      if (r && r.ok && r.lay) { lay[key] = r.lay; if (!DR.playing) dDraw(); if (DR.sel && DR.sel.k === 'hand') dDrawSide(); }
      else delete DR_HLQ[rk];
    }).catch(() => { delete DR_HLQ[rk]; });
  }
  return null;
}
function dDrawHand(g, W, H, t) {
  const E = DR.edl, hd = E.hand || {}; if (hd.on === false) return;
  const sc = W / (DR.info.hand_w || E.w || W);
  for (const q of hd.cues || []) {
    if (t < q.t || t > q.t + q.d) continue;
    const L = dHandLay(q, E.lumo.pos); if (!L) continue;
    let im = DR_HIMG[L.url]; if (!im) { im = DR_HIMG[L.url] = new Image(); im.onload = () => { if (!DR.playing) dDraw(); }; im.src = L.url; }
    if (!im.complete || !im.naturalWidth) continue;
    const [x, y] = dHandPos(L, t, q.t, q.d);
    g.drawImage(im, x * sc, y * sc, L.w * sc, L.h * sc);
  }
}
function dFont() { const f = (DR.edl.cap.font || DR.info.font_default || 'Arial Black'); return `"${f}", "Arial Black", Impact, sans-serif`; }
function dDrawCaption(g, W, H, t) {
  const C = DR.edl.cap; if (C.mode === 'off') return;
  const ws = C.words, up = s => C.upper ? s.toUpperCase() : s, clean = s => String(s).replace(/^[\s,.;:"]+|[\s,.;:"]+$/g, '');
  const fs = C.size * H, Y = C.y * H;
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';
  const ol = Math.max(0, C.stroke * (H / 1920)) * 2;
  const draw = (txt, x, y, col, sc) => {
    g.save(); g.translate(x, y); g.scale(sc, sc); g.font = `900 ${fs}px ${dFont()}`;
    g.shadowColor = 'rgba(0,0,0,.5)'; g.shadowOffsetY = 2.5 * H / 1920;
    if (ol) { g.lineWidth = ol; g.strokeStyle = '#000'; g.strokeText(txt, 0, 0); }
    g.shadowColor = 'transparent'; g.fillStyle = col; g.fillText(txt, 0, 0); g.restore();
  };
  if (C.mode === 'word') {
    for (let i = 0; i < ws.length; i++) {
      const w = ws[i], nxt = i + 1 < ws.length ? ws[i + 1].t : w.e + .4;
      const e = nxt > w.t + .05 ? Math.min(nxt, w.e + .35) : w.t + .08;
      if (t < w.t || t >= e) continue;
      const lt = (t - w.t) * 1000, big = w.em ? 1.18 : 1.06;
      const sc = !C.pop ? 1 : lt < 70 ? .78 + (big - .78) * lt / 70 : lt < 150 ? big - (big - 1) * (lt - 70) / 80 : 1;
      draw(up(clean(w.w)), W / 2, Y, w.em ? C.hl : C.color, sc);
    }
  } else if (C.mode === 'phrase') {
    const groups = []; let cur = [];
    for (const w of ws) { if (cur.length && (cur.length >= 3 || w.t - cur[cur.length - 1].e > .35)) { groups.push(cur); cur = []; } cur.push(w); }
    if (cur.length) groups.push(cur);
    groups.forEach((gp, gi) => {
      const gend = gi + 1 < groups.length ? Math.min(gp[gp.length - 1].e + .3, groups[gi + 1][0].t) : gp[gp.length - 1].e + .4;
      if (t < gp[0].t || t >= gend) return;
      const ai = gp.findIndex((w, i) => t >= w.t && t < (i + 1 < gp.length ? gp[i + 1].t : gend));
      g.font = `900 ${fs}px ${dFont()}`;
      const parts = gp.map(w => up(clean(w.w))), sp = g.measureText(' ').width, widths = parts.map(p => g.measureText(p).width);
      let x = W / 2 - (widths.reduce((a, b) => a + b, 0) + sp * (parts.length - 1)) / 2;
      parts.forEach((p, i) => { draw(p, x + widths[i] / 2, Y, i === ai ? C.hl : C.color, i === ai ? 1.12 : 1); x += widths[i] + sp; });
    });
  }
}

/* ================================================================ playback (voice = master clock) */
function dAudio() {
  const v = DR.edl.voice.path; if (!v) return null;
  if (!DR.au || DR.au._src !== v) { DR.au = new Audio(dUrl(v)); DR.au._src = v; DR.au.preload = 'auto'; }
  DR.au.volume = dClamp(Math.pow(10, (DR.edl.voice.gain || 0) / 20), 0, 1);
  return DR.au;
}
function dMusic() {
  const m = DR.edl.music || {}; if (!m.path) return null;
  if (!DR.mu || DR.mu._src !== m.path) { DR.mu = new Audio(dUrl(m.path)); DR.mu._src = m.path; DR.mu.loop = true; }
  DR.mu.volume = dClamp(Math.pow(10, (m.gain || -20) / 20), 0, 1);
  return DR.mu;
}
function dPlay() {
  if (DR.view !== 'live') { const v = $('#drVid'); if (v) v.paused ? v.play() : v.pause(); return; }
  if (DR.playing) return dStop();
  if (DR.t >= DR.edl.dur - .05) DR.t = 0;
  DR.playing = true; DR.sfxFired = {};
  const a = dAudio(), m = dMusic();
  const t0 = performance.now(), base = DR.t;
  if (a) { a.currentTime = DR.t; a.play().catch(() => { }); }
  if (m) { m.currentTime = DR.t % (m.duration || 1e9); m.play().catch(() => { }); }
  DR.edl.ov.forEach(o => { if (o.kind === 'video') { const v = dVid(o); v.muted = !o.audio; v.volume = dClamp(Math.pow(10, (o.gain || -6) / 20), 0, 1); } });
  const pb = $('#drPlay'); if (pb) pb.innerHTML = ic('stop');
  const tick = () => {
    if (!DR.playing) return;
    DR.t = a && !a.paused ? a.currentTime : base + (performance.now() - t0) / 1000;
    if (DR.t >= DR.edl.dur) { DR.t = DR.edl.dur; dStop(); dDraw(); return; }
    for (const x of DR.edl.sfx) {                       // sound effects fire as the playhead crosses them
      if (!DR.sfxFired[x.id] && DR.t >= x.t && DR.t < x.t + .25) {
        DR.sfxFired[x.id] = 1; const s = new Audio(dUrl(x.path)); s.volume = dClamp(Math.pow(10, (x.gain || -6) / 20) * 1.4, 0, 1); s.play().catch(() => { });
      }
    }
    for (const o of DR.edl.ov) {                        // meme videos run with the clock
      if (o.kind !== 'video') continue;
      const v = dVid(o), inside = DR.t >= o.t && DR.t < o.t + o.d;
      if (inside) { const want = (o.vin || 0) + DR.t - o.t; if (v.paused) { try { v.currentTime = want; } catch (e) { } v.play().catch(() => { }); } else if (Math.abs(v.currentTime - want) > .3) v.currentTime = want; }
      else if (!v.paused) v.pause();
    }
    if (DR.info.lumo && DR.info.lumo.frames) for (let i = 1; i <= 8; i++) dLumoFrame(Math.round((DR.t + i / 30) * (DR.edl.fps || 30)));
    dDraw(); dFollow();
    DR.raf = requestAnimationFrame(tick);
  };
  DR.raf = requestAnimationFrame(tick);
}
function dStop() {
  DR.playing = false; cancelAnimationFrame(DR.raf);
  if (DR.au) DR.au.pause(); if (DR.mu) DR.mu.pause();
  Object.values(DR.vids).forEach(v => { try { v.pause(); } catch (e) { } });
  const pb = $('#drPlay'); if (pb) pb.innerHTML = ic('play');
}
function dSeek(t) {
  DR.t = dClamp(t, 0, DR.edl.dur);
  if (DR.playing) { if (DR.au) DR.au.currentTime = DR.t; DR.sfxFired = {}; DR.edl.sfx.forEach(x => { if (x.t < DR.t) DR.sfxFired[x.id] = 1; }); }
  dDraw();
}
function dFollow() { const tl = $('#drTL'); if (!tl) return; const x = 120 + DR.t * DR.pps; if (x > tl.scrollLeft + tl.clientWidth - 60 || x < tl.scrollLeft + 120) tl.scrollLeft = x - 200; }

/* ================================================================ rendered file view */
function dDrawFile() {
  const L = (DR.info && DR.info.last) || {}, v = $('#drVid'), info = $('#drVinfo'), nf = $('#drNoFile');
  if (!v) return;
  const f = L.final && (!L.preview || L.final.at >= L.preview.at) ? L.final : L.preview || L.final;
  if (info) info.innerHTML = f ? `${esc(f.name)} · ${fa(f.w)}×${fa(f.h)} · ${f.stale ? '<span style="color:var(--yellow)">قدیمی‌تر از تدوین فعلی</span>' : 'هم‌نسخه‌ی تدوین'}` : '';
  if (DR.view !== 'file') { nf.classList.add('hide'); return; }
  if (!f) { v.classList.add('hide'); nf.classList.remove('hide'); nf.innerHTML = `<div>${ic('film')}<p>هنوز رندری گرفته نشده.</p><button class="btn teal sm" data-d="render" data-q="preview">${ic('play')} رندر پیش‌نمایش</button></div>`; return; }
  nf.classList.add('hide'); v.classList.remove('hide');
  const u = f.url + '&t=' + Math.round(f.at || 0);
  if (v.dataset.u !== u) { v.dataset.u = u; v.src = u; }
}

/* ================================================================ timeline */
const LANES = [['shots', 'شات‌ها', 64], ['ov', 'میم و تصویر', 38], ['sfx', 'افکت صدا', 30], ['lumo', 'لومو', 38], ['hand', 'دست راوی', 30], ['cap', 'کپشن', 30], ['wave', 'صدای راوی', 46]];
function dDrawTL() {
  const box = $('#drTL'); if (!box || !DR.edl) return;
  const E = DR.edl, pps = DR.pps, W = Math.max(box.clientWidth - 130, E.dur * pps + 60);
  const sel = DR.sel || {}, S_ = (k, id) => sel.k === k && sel.id === id ? ' sel' : '';
  const X = t => (t * pps).toFixed(1);
  let ticks = '';
  const step = pps > 90 ? .5 : pps > 30 ? 1 : pps > 12 ? 2 : 5;
  for (let t = 0; t <= E.dur + .001; t += step) { const big = Math.abs(t % (step * 5)) < .001 || step >= 5; ticks += `<i class="tk${big ? ' b' : ''}" style="left:${X(t)}px">${big ? `<em>${fa(Math.round(t))}</em>` : ''}</i>`; }
  const shots = E.shots.map((s, si) => `<div class="dl-it shot${S_('shots', s.id)}${s.lock ? ' lock' : ''}" data-k="shots" data-id="${s.id}" style="left:${X(s.start)}px;width:${Math.max(4, (s.end - s.start) * pps - 2).toFixed(1)}px${s.src ? `;background-image:url('${dUrl(s.src)}')` : ''}">
      <span class="sn">${fa(s.n || si + 1)}</span><span class="sm">${esc(D_MOVE[s.move] || '')}${s.trans !== 'cut' ? ' · ' + esc(D_TRANS[s.trans]) : ''}</span><i class="hdl" data-h="end"></i></div>`).join('');
  const ov = E.ov.map(o => `<div class="dl-it ov ${o.kind}${S_('ov', o.id)}" data-k="ov" data-id="${o.id}" style="left:${X(o.t)}px;width:${Math.max(6, o.d * pps).toFixed(1)}px" title="${esc(o.why || o.name || o.text || '')}">
      ${o.kind === 'text' ? 'T ' + esc(o.text || '') : esc(o.name || '')}<i class="hdl" data-h="d"></i></div>`).join('');
  const sfx = E.sfx.map(x => `<div class="dl-it sfx${S_('sfx', x.id)}" data-k="sfx" data-id="${x.id}" style="left:${X(x.t)}px" title="${esc(x.name || '')}">♪ ${esc((x.name || '').slice(0, 18))}</div>`).join('');
  const lumo = E.lumo.cues.map(q => q.kind === 'show'
    ? `<div class="dl-it lshow${S_('lumo', q.id)}" data-k="lumo" data-id="${q.id}" style="left:${X(q.t)}px;width:${Math.max(6, q.d * pps).toFixed(1)}px">🦐 ${esc(q.inn || '')} → ${esc(q.out || '')}<i class="hdl" data-h="d"></i></div>`
    : `<div class="dl-it lmark ${q.kind}${S_('lumo', q.id)}" data-k="lumo" data-id="${q.id}" style="left:${X(q.t)}px" title="${esc(q.kind + ': ' + (q.v || ''))}">${q.kind === 'face' ? '◉' : q.kind === 'hand' ? '✋' : '✦'}<em>${esc(q.v || '')}</em></div>`).join('');
  const HC = DR.info.hands || {};
  const hand = ((E.hand || {}).cues || []).map(q => `<div class="dl-it lshow hand${S_('hand', q.id)}" data-k="hand" data-id="${q.id}" style="left:${X(q.t)}px;width:${Math.max(6, q.d * pps).toFixed(1)}px" title="${esc((HC[q.v] || {}).fa || q.v)}${q.note ? ' · ' + esc(q.note) : ''}">✋ ${esc(q.v)}<i class="hdl" data-h="d"></i></div>`).join('');
  const cap = E.cap.words.map((w, i) => `<div class="dl-it word${w.em ? ' em' : ''}${S_('word', i)}" data-k="word" data-id="${i}" style="left:${X(w.t)}px;width:${Math.max(3, (w.e - w.t) * pps - 1).toFixed(1)}px" title="${esc(w.w)}">${pps > 40 ? esc(w.w) : ''}</div>`).join('');
  const L = DR.info.lumo || {};
  box.innerHTML = `<div class="dl-heads">${['', ...LANES.map(l => l[1])].map((l, i) => `<div style="height:${i ? LANES[i - 1][2] : 24}px">${i ? esc(l) : ''}${i === 4 && L.stale ? ' <span title="لومو با این تدوین هم‌خوان نیست؛ دوباره رندر کن" style="color:var(--yellow)">●</span>' : ''}</div>`).join('')}</div>
    <div class="dl-body" style="width:${W}px">
      <div class="dl-ruler" data-k="ruler">${ticks}</div>
      <div class="dl-lane" data-lane="shots" style="height:64px">${shots}</div>
      <div class="dl-lane" data-lane="ov" style="height:38px">${ov}</div>
      <div class="dl-lane" data-lane="sfx" style="height:30px">${sfx}</div>
      <div class="dl-lane" data-lane="lumo" style="height:38px">${(L.pres || []).map(p => `<i class="lpres" style="left:${X(p[0])}px;width:${(p[1] * pps).toFixed(1)}px"></i>`).join('')}${lumo}</div>
      <div class="dl-lane" data-lane="hand" style="height:30px${(E.hand || {}).on === false ? ';opacity:.4' : ''}">${hand}</div>
      <div class="dl-lane" data-lane="cap" style="height:30px">${cap}</div>
      <div class="dl-lane" data-lane="wave" style="height:46px"><canvas id="drWave" height="46"></canvas></div>
      <div class="dl-ph" id="drPh"><i></i></div>
    </div>`;
  const z = $('#drZoom'); if (z) z.textContent = fa(Math.round(pps)) + ' px/s';
  dDrawWave(); dPlayhead();
}
function dDrawWave() {
  const c = $('#drWave'); if (!c || !DR.edl) return;
  const W = Math.ceil(DR.edl.dur * DR.pps); c.width = W; c.style.width = W + 'px';
  const g = c.getContext('2d'); g.clearRect(0, 0, W, 46);
  const pk = DR.wave && DR.wave.peaks; if (!pk || !pk.length) { g.fillStyle = 'rgba(127,160,150,.25)'; g.fillRect(0, 22, W, 2); return; }
  const cs = getComputedStyle(document.documentElement); g.fillStyle = cs.getPropertyValue('--teal').trim() || '#3ad7be'; g.globalAlpha = .75;
  const dur = DR.wave.dur || DR.edl.dur;
  for (let x = 0; x < W; x++) { const i = Math.floor(x / DR.pps / dur * pk.length); const v = pk[Math.min(pk.length - 1, i)] || 0; const h = Math.max(1, v * 42); g.fillRect(x, 23 - h / 2, 1, h); }
}
function dPlayhead() { const p = $('#drPh'); if (p) p.style.left = (DR.t * DR.pps) + 'px'; }

/* ---- timeline mouse: select, drag, trim, scrub */
document.addEventListener('mousedown', ev => {
  if (!dOn()) return;
  const body = ev.target.closest('#drTL .dl-body'); if (!body || ev.button !== 0) return;
  const rect = body.getBoundingClientRect(), tAt = cx => (cx - rect.left) / DR.pps;
  const it = ev.target.closest('.dl-it');
  if (!it) { dSeek(tAt(ev.clientX)); DR.drag = { scrub: true }; ev.preventDefault(); return; }
  const k = it.dataset.k, id = k === 'word' ? +it.dataset.id : it.dataset.id, x = dFind(k, id);
  if (!x) return;
  if (!(DR.sel && DR.sel.k === k && DR.sel.id === id)) { DR.sel = { k, id }; DR.side = 'insp'; dDrawSide(); $$('#drTL .dl-it.sel').forEach(e => e.classList.remove('sel')); it.classList.add('sel'); }
  if (k === 'word') { dSeek(x.t); return; }
  const h = ev.target.dataset.h, before = dSnap();
  DR.drag = { k, id, h, x0: ev.clientX, before, moved: false, orig: JSON.parse(JSON.stringify(x)),
    next: k === 'shots' ? DR.edl.shots[DR.edl.shots.indexOf(x) + 1] : null };
  if (DR.drag.next) DR.drag.nextOrig = JSON.parse(JSON.stringify(DR.drag.next));
  ev.preventDefault();
});
document.addEventListener('mousemove', ev => {
  const d = DR.drag; if (!d || !DR.edl) return;
  const body = $('#drTL .dl-body'); if (!body) return;
  if (d.scrub) { dSeek((ev.clientX - body.getBoundingClientRect().left) / DR.pps); return; }
  const dt = (ev.clientX - d.x0) / DR.pps; if (Math.abs(ev.clientX - d.x0) > 3) d.moved = true; if (!d.moved) return;
  const x = dFind(d.k, d.id); if (!x) return;
  const E = DR.edl, snap = v => { if (ev.shiftKey) return v; const w = E.cap.words.find(w => Math.abs(w.t - v) < 6 / DR.pps); return w ? w.t : v; };
  if (d.k === 'shots') {
    if (x.lock) return;
    if (d.h === 'end' && d.next) {
      const lo = x.start + .2, hi = d.next.end - .2, e = dClamp(snap(d.orig.end + dt), lo, hi);
      x.end = +e.toFixed(3); d.next.start = x.end;
    } else return;
  } else if (d.h === 'd') {
    x.d = +Math.max(.2, d.orig.d + dt).toFixed(3);
  } else {
    x.t = +dClamp(snap(d.orig.t + dt), 0, E.dur - .1).toFixed(3);
  }
  dDrawTL(); dDraw();
});
document.addEventListener('mouseup', () => {
  const d = DR.drag; DR.drag = null; if (!d || d.scrub) return;
  if (d.moved) { DR.hist.push(d.before); DR.fut = []; dSaveSoon(250); dDrawSide(true); }
});
document.addEventListener('dblclick', ev => {
  if (!dOn()) return;
  const it = ev.target.closest('#drTL .dl-it.shot'); if (!it) return;
  const body = $('#drTL .dl-body'), t = (ev.clientX - body.getBoundingClientRect().left) / DR.pps;
  dSplitAt(it.dataset.id, t);
});
function dSplitAt(id, t) {
  const s = dFind('shots', id); if (!s) return;
  if (t < s.start + .25 || t > s.end - .25) return toast('برای برش، نشانگر را وسط شات ببر');
  dEdit(E => { const i = E.shots.indexOf(s), n = JSON.parse(JSON.stringify(s)); n.id = 's' + (++E._n); n.start = +t.toFixed(3); s.end = n.start; n.trans = 'cut'; n.zoom = Math.min(1.6, (s.zoom || 1.15) + .15); n.move = s.move === 'in' ? 'punch' : 'in'; n.note = 'برش دستی'; E.shots.splice(i + 1, 0, n); });
  toast('✂ شات دو تکه شد');
}
document.addEventListener('wheel', ev => {
  if (!dOn() || !ev.target.closest('#drTL') || !ev.ctrlKey) return;
  ev.preventDefault(); dZoom(ev.deltaY < 0 ? 1 : -1);
}, { passive: false });
function dZoom(dir) { DR.pps = dClamp(DR.pps * (dir > 0 ? 1.25 : .8), 6, 260); dDrawTL(); dFollow(); }

/* ================================================================ side panel */
function dDrawSide(soft) {
  const box = $('#drSide'); if (!box || !DR.edl) return;
  $$('.dr-stabs .tab').forEach(b => b.classList.toggle('on', b.dataset.v === DR.side));
  if (soft && box.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;   // keep typing
  const keep = box.scrollTop;
  box.innerHTML = DR.side === 'lib' ? dSideLib() : DR.side === 'notes' ? dSideNotes() : DR.side === 'ver' ? dSideVer() : DR.side === 'lumo' ? dSideLumo() : dSideInsp();
  box.scrollTop = keep;
  if (DR.side === 'lib' && !DR.lib.items.length && !DR.lib.busy) dLibSearch();
}
const dChips = (field, map, cur, extra = '') => `<div class="chips">${Object.entries(map).map(([k, l]) => `<button class="chip ${cur === k ? 'on' : ''}" data-set="${field}" data-v="${k}" ${extra}>${esc(l)}</button>`).join('')}</div>`;
const dRange = (field, v, a, b, st, fmt) => `<div class="dr-rng"><input type="range" min="${a}" max="${b}" step="${st}" value="${v}" data-set="${field}" data-num="1"><span>${fmt ? fmt(v) : fa(v)}</span></div>`;
const dF = (l, html, hint) => `<div class="field"><label>${l}</label>${html}${hint ? `<span class="hint">${hint}</span>` : ''}</div>`;
const dDb = v => fa((+v).toFixed(0)) + ' dB';
function dSideInsp() {
  const E = DR.edl, sel = DR.sel, x = sel && dFind(sel.k, sel.id);
  if (!x) return dSideGlobal();
  const head = (t, sub) => `<div class="dr-ih"><div><b>${t}</b><small>${sub || ''}</small></div><button class="btn ghost sm" data-d="desel">✕</button></div>`;
  const lock = `<label class="dr-lock"><span class="switch ${x.lock ? 'on' : ''}" data-set="lock" data-toggle="1"></span> قفل (کارگردان AI عوضش نکند)</label>`;
  if (sel.k === 'shots') {
    return head('شات ' + fa(x.n), `${dT(x.start)} تا ${dT(x.end)} · ${fa((x.end - x.start).toFixed(1))} ثانیه`) + `
      <div class="dr-focus" data-focus="1" title="روی تصویر بزن تا نقطه‌ی تمرکز زوم همان‌جا شود">${x.src ? `<img src="${dUrl(x.src)}">` : '<div class="faint">تصویر ندارد</div>'}<i style="left:${(x.fx ?? .5) * 100}%;top:${(x.fy ?? .45) * 100}%"></i></div>
      <div class="row" style="margin:-4px 0 12px"><button class="btn sm" data-d="pickimg">${ic('image')} عوض کردن تصویر</button><button class="btn sm ghost" data-d="split">✂ برش در نشانگر</button><button class="btn sm ghost" data-d="del">${ic('trash')} حذف</button></div>
      ${x.line ? `<p class="dr-line">«${esc(x.line)}»</p>` : ''}
      ${dF('حرکت دوربین', dChips('move', D_MOVE, x.move))}
      ${dF('زوم', dRange('zoom', x.zoom, 1, 2, .01, v => fa((+v).toFixed(2)) + '×'))}
      ${dF('ورود (ترنزیشن)', dChips('trans', D_TRANS, x.trans))}
      ${dF('رنگ', dChips('grade', D_GRADE, x.grade))}
      ${x.grade === 'trilomo' ? dF('شدت پالت تریلومو (٪)', dRange('grade_strength', x.grade_strength ?? 55, 0, 100, 1) + '<button class="btn sm ghost" data-d="gradeall">همین شدت روی همهٔ شات‌ها</button>') : ''}
      ${dF('نرمی حرکت', dChips('ease', { smooth: 'نرم', linear: 'یکنواخت', fast: 'سریع' }, x.ease))}
      <div class="grid g2" style="gap:10px">${dF('لرزش', dRange('shake', x.shake || 0, 0, 1, .05, v => fa(Math.round(v * 100)) + '٪'))}${dF('وینیت', dRange('vig', x.vig || 0, 0, 1, .05, v => fa(Math.round(v * 100)) + '٪'))}</div>
      ${x.note ? `<p class="faint" style="font-size:12px">💬 ${esc(x.note)}</p>` : ''}${lock}`;
  }
  if (sel.k === 'ov') {
    const tx = x.kind === 'text';
    return head(tx ? 'متن روی تصویر' : esc(x.name || 'میم'), `${dT(x.t)} · ${fa((+x.d).toFixed(1))} ثانیه · ${x.kind === 'video' ? 'ویدیو' : tx ? 'متن' : 'تصویر'}`) + `
      ${tx ? dF('متن', `<input class="inp" data-set="text" value="${esc(x.text || '')}">`) : `<div class="dr-ovprev">${x.kind === 'video' ? `<video src="${dUrl(x.path)}" muted loop autoplay playsinline></video>` : `<img src="${dUrl(x.path)}">`}</div>`}
      <div class="grid g2" style="gap:10px">${dF('شروع (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="t" data-num="1" value="${x.t}">`)}${dF('طول (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="d" data-num="1" value="${x.d}">`)}</div>
      ${dF('جای روی تصویر', dChips('pos', D_POS, x.pos))}
      ${x.pos !== 'full' ? dF('اندازه', dRange('scale', x.scale, .15, 1.4, .01, v => fa(Math.round(v * 100)) + '٪')) : ''}
      ${dF('ورود', dChips('anim', D_ANIM, x.anim))}
      ${x.kind === 'video' ? `<label class="dr-lock"><span class="switch ${x.audio ? 'on' : ''}" data-set="audio" data-toggle="1"></span> صدای خود میم پخش شود</label>
        ${x.audio ? dF('بلندی صدای میم', dRange('gain', x.gain, -30, 6, 1, dDb)) : ''}
        ${dF('از ثانیه‌ی… خود میم', `<input class="inp ltr" type="number" step="0.1" min="0" data-set="vin" data-num="1" value="${x.vin || 0}">`)}` : ''}
      ${!tx ? `<label class="dr-lock"><span class="switch ${x.green ? 'on' : ''}" data-set="green" data-toggle="1"></span> پرده‌ی سبز را حذف کن (کروماکی)</label>` : ''}
      ${x.why ? `<p class="faint" style="font-size:12px">💬 ${esc(x.why)}</p>` : ''}
      <div class="row" style="margin:8px 0">${!tx ? `<button class="btn sm" data-d="swap" title="جایگزین از کتابخانه">${ic('refresh')} جایگزین</button>` : ''}<button class="btn sm ghost" data-d="del">${ic('trash')} حذف</button></div>${lock}`;
  }
  if (sel.k === 'sfx') {
    return head('♪ ' + esc(x.name || 'افکت'), dT(x.t)) + `
      <div class="row" style="margin-bottom:12px"><button class="btn sm" data-d="hear" data-f="${esc(x.path)}">${ic('play')} شنیدن</button><button class="btn sm ghost" data-d="swap">${ic('refresh')} جایگزین</button><button class="btn sm ghost" data-d="del">${ic('trash')} حذف</button></div>
      ${dF('زمان (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="t" data-num="1" value="${x.t}">`)}
      ${dF('بلندی', dRange('gain', x.gain, -30, 6, 1, dDb))}${lock}`;
  }
  if (sel.k === 'lumo') {
    const C = DR.info.cat || {};
    const arr = a => Object.fromEntries((a || []).map(v => [v, v]));
    const kindFa = { show: 'حضور لومو', face: 'چهره', hand: 'دست', moment: 'لحظه‌ی ویژه' }[x.kind];
    return head('🦐 ' + kindFa, dT(x.t)) + `
      <div class="grid g2" style="gap:10px">${dF('زمان (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="t" data-num="1" value="${x.t}">`)}${x.kind !== 'face' ? dF('طول (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="d" data-num="1" value="${x.d || 0}">`) : '<div></div>'}</div>
      ${x.kind === 'show' ? dF('ورود', dChips('inn', arr(C.pres), x.inn)) + dF('خروج', dChips('out', arr(C.pres), x.out)) : ''}
      ${x.kind === 'face' ? dF('چهره', dChips('v', arr([...(C.faces || []), ...(C.moments || [])]), x.v)) : ''}
      ${x.kind === 'hand' ? dF('حرکت دست', dChips('v', arr(C.hands), x.v)) : ''}
      ${x.kind === 'moment' ? dF('لحظه', dChips('v', arr(C.moments), x.v)) : ''}
      ${x.why ? `<p class="faint" style="font-size:12px">💬 ${esc(x.why)}</p>` : ''}
      <div class="row" style="margin:8px 0"><button class="btn sm ghost" data-d="del">${ic('trash')} حذف</button></div>${lock}
      <p class="faint" style="font-size:11.5px">بعد از عوض کردن بازی لومو، از تب «لومو» دوباره رندرش کن.</p>`;
  }
  if (sel.k === 'hand') {
    const HC = DR.info.hands || {}, p = HC[x.v] || {};
    return head('✋ دست راوی', dT(x.t)) + `
      <div class="grid g2" style="gap:10px">${dF('زمان (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="t" data-num="1" value="${x.t}">`)}${dF('طول (ثانیه)', `<input class="inp ltr" type="number" step="0.05" data-set="d" data-num="1" value="${x.d}">`)}</div>
      ${dF('حرکت', `<div class="chips">${Object.entries(HC).map(([k, h]) => `<button class="chip ${x.v === k ? 'on' : ''}" data-set="v" data-v="${k}" title="${esc(h.fa || '')}">${esc(k)}</button>`).join('')}</div>`, esc(p.fa || ''))}
      ${dF('آینه (جهت دست)', `<div class="chips"><button class="chip ${x.fh ? 'on' : ''}" data-set="fh" data-toggle="1" title="${esc(dHMirTip(p, 'h'))}">↔ آینه افقی</button><button class="chip ${x.fv ? 'on' : ''}" data-set="fv" data-toggle="1" title="${esc(dHMirTip(p, 'v'))}">↕ آینه عمودی</button>${x.fh || x.fv ? '<button class="chip" data-d="handmir0">↺ خودکار</button>' : ''}</div>`, esc(dHMirNow(p, x)))}
      ${((((DR.info.hand_lay || {})[DR.edl.lumo.pos] || {})[dHKey(x)] || {}).short) ? '<p class="pill warn" style="white-space:normal">⚠️ با این آینه دست از پایین به لومو نمی‌رسد (لومو بالای کادر است)؛ آینه‌ی عمودی را بردار یا جای لومو را پایین ببر.</p>' : ''}
      ${x.note ? `<p class="faint" style="font-size:12px">📝 ${esc(x.note)}</p>` : ''}${x.why ? `<p class="faint" style="font-size:12px">💬 ${esc(x.why)}</p>` : ''}
      <div class="row" style="margin:8px 0"><button class="btn sm ghost" data-d="del">${ic('trash')} حذف</button></div>${lock}
      <p class="faint" style="font-size:11.5px">دست خودش حرکت می‌کند (ورود از لبه، حرکت کوچک، خروج). در «برداشتن» و «هل دادن» لومو هم با دست بیرون می‌رود. فقط یک بار در هر Short.</p>`;
  }
  if (sel.k === 'word') {
    return head('کلمه‌ی کپشن', `${dT(x.t)} تا ${dT(x.e)}`) + `
      ${dF('متن', `<input class="inp" data-set="w" value="${esc(x.w)}">`, 'فقط متن کپشن عوض می‌شود، نه صدا')}
      <label class="dr-lock"><span class="switch ${x.em ? 'on' : ''}" data-set="em" data-toggle="1"></span> تأکید (رنگ هایلایت و بزرگ‌تر)</label>
      <div class="grid g2" style="gap:10px">${dF('شروع', `<input class="inp ltr" type="number" step="0.02" data-set="t" data-num="1" value="${x.t}">`)}${dF('پایان', `<input class="inp ltr" type="number" step="0.02" data-set="e" data-num="1" value="${x.e}">`)}</div>`;
  }
  return '';
}
/* 1.3.6: what the two mirrors do for this pose (side arms vs. top / bottom arms) */
function dHMirTip(p, ax) {
  const side = (p.edge || 'right') === 'right';
  if (ax === 'h') return side ? 'دست از طرف دیگر کادر بیاید (به‌جای طرف خودکارِ دور از لومو)' : 'دست چپ/راست برعکس شود' + (p.kind === 'lumo' ? '' : ' و به نیمه‌ی دیگر کادر برود');
  return side ? 'دست بالا/پایین برعکس شود (مثلاً کف دست رو به بالا)' : (p.edge === 'top' ? 'دست به‌جای بالا از پایین کادر بیاید' : 'دست به‌جای پایین از بالای کادر بیاید');
}
function dHMirNow(p, x) {
  const e = p.edge || 'right', side = e === 'right';
  let from = side ? (x.fh ? 'از طرف دیگر (دستی)' : 'از طرف دور از لومو (خودکار)') : ((e === 'top') !== !!x.fv ? 'از بالا' : 'از پایین');
  const extra = side ? (x.fv ? ' · وارونه' : '') : (x.fh ? ' · چپ‌وراست برعکس' : '');
  return 'الان: ' + from + extra;
}
function dSideGlobal() {
  const E = DR.edl, C = E.cap, I = DR.info, fonts = [...new Set([...(I.fonts || []), C.font].filter(Boolean))];
  const st = [['ffmpeg', I.ffmpeg, 'رندر داخلی'], ['ai', I.ai, 'Gemini'], ['mv_on', I.mv_on, 'کتابخانه'], ['ms', I.ms, 'استودیو لومو']];
  return `<div class="dr-ih"><div><b>کل ویدیو</b><small>روی هر چیزی در تایم‌لاین بزن تا ویژگی‌هایش این‌جا بیاید</small></div></div>
    <div class="chips" style="margin-bottom:14px">${st.map(([k, on, l]) => `<span class="pill ${on ? 'ok' : 'warn'}">${on ? '✓' : '⚠'} ${l}</span>`).join('')}</div>
    <h4 class="dr-h4">کپشن کلمه‌به‌کلمه</h4>
    ${dF('حالت', `<div class="chips">${[['word', 'تک‌کلمه'], ['phrase', 'عبارتی'], ['off', 'خاموش']].map(([k, l]) => `<button class="chip ${C.mode === k ? 'on' : ''}" data-cap="mode" data-v="${k}">${l}</button>`).join('')}</div>`)}
    ${dF('فونت', `<select class="inp" data-cap="font"><option value="">پیش‌فرض (${esc(I.font_default || '')})</option>${fonts.map(f => `<option ${C.font === f ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select>`)}
    <div class="grid g2" style="gap:10px">
      ${dF('اندازه', `<div class="dr-rng"><input type="range" min="0.04" max="0.14" step="0.002" value="${C.size}" data-cap="size" data-num="1"><span>${fa(Math.round(C.size * 1000) / 10)}٪</span></div>`)}
      ${dF('ارتفاع', `<div class="dr-rng"><input type="range" min="0.15" max="0.9" step="0.01" value="${C.y}" data-cap="y" data-num="1"><span>${fa(Math.round(C.y * 100))}٪</span></div>`)}
      ${dF('دورخط', `<div class="dr-rng"><input type="range" min="0" max="16" step="0.5" value="${C.stroke}" data-cap="stroke" data-num="1"><span>${fa(C.stroke)}</span></div>`)}
      ${dF('رنگ / هایلایت', `<div class="row" style="gap:6px"><input type="color" value="${C.color}" data-cap="color"><input type="color" value="${C.hl}" data-cap="hl">${['#F2A33A', '#FF3B30', '#9B6BFF', '#3AD7BE'].map(c => `<button class="dr-sw" style="background:${c}" data-cap="hl" data-v="${c}" title="${c}"></button>`).join('')}</div>`)}
    </div>
    <label class="dr-lock"><span class="switch ${C.upper ? 'on' : ''}" data-cap="upper" data-toggle="1"></span> حروف بزرگ</label>
    <label class="dr-lock"><span class="switch ${C.pop ? 'on' : ''}" data-cap="pop" data-toggle="1"></span> پاپ با هر کلمه</label>
    <h4 class="dr-h4">صدا</h4>
    ${dF('صدای راوی', `<div class="dr-rng"><input type="range" min="-12" max="12" step="0.5" value="${E.voice.gain}" data-mix="voice.gain" data-num="1"><span>${dDb(E.voice.gain)}</span></div>`, E.voice.path ? esc(E.voice.path.split(/[\\/]/).pop()) : '⚠️ صدای راوی پیدا نشد')}
    ${dF('موسیقی زمینه', E.music.path ? `<div class="row"><span class="pill">${esc((E.music.name || E.music.path.split(/[\\/]/).pop()).slice(0, 34))}</span><button class="btn sm ghost" data-d="music" data-v="">${ic('trash')}</button></div>
        <div class="dr-rng" style="margin-top:6px"><input type="range" min="-36" max="-6" step="1" value="${E.music.gain}" data-mix="music.gain" data-num="1"><span>${dDb(E.music.gain)}</span></div>
        <label class="dr-lock"><span class="switch ${E.music.duck ? 'on' : ''}" data-mix="music.duck" data-toggle="1"></span> زیر صدای راوی آرام شود (داکینگ)</label>`
      : `<button class="btn sm" data-d="side" data-v="lib" data-kind="audio">${ic('lib')} انتخاب از کتابخانه</button>`, 'خروجی همیشه دقیقاً ‎-14 LUFS نرمال می‌شود')}
    <p class="faint" style="font-size:11.5px;margin-top:14px">میان‌بر: Space پخش · S برش · Delete حذف · ←/→ فریم · Ctrl+Z برگشت · Ctrl+K فرمان‌ها</p>`;
}
function dSideLumo() {
  const E = DR.edl, L = DR.info.lumo || {}, C = DR.info.cat || {};
  const shows = E.lumo.cues.filter(q => q.kind === 'show');
  return `<div class="dr-ih"><div><b>🦐 لومو در این ویدیو</b><small>${fa(shows.length)} بار حضور · ${L.frames ? fa(L.frames) + ' فریم رندرشده' : 'هنوز رندر نشده'}</small></div></div>
    <label class="dr-lock"><span class="switch ${E.lumo.on !== false ? 'on' : ''}" data-lumo="on" data-toggle="1"></span> لومو در تدوین باشد</label>
    ${dF('جای لومو', `<div class="chips">${Object.entries(D_LPOS).map(([k, l]) => `<button class="chip ${E.lumo.pos === k ? 'on' : ''}" data-lumo="pos" data-v="${k}">${l}</button>`).join('')}</div>`)}
    ${dF('اندازه', `<div class="dr-rng"><input type="range" min="0.2" max="1" step="0.01" value="${E.lumo.scale}" data-lumo="scale" data-num="1"><span>${fa(Math.round(E.lumo.scale * 100))}٪</span></div>`)}
    <div class="card dr-lcard">
      <div class="row"><b style="font-size:13px">رندر لومو با استودیو لومو</b><span class="grow"></span>${L.frames ? (L.stale ? '<span class="pill warn">قدیمی</span>' : '<span class="pill ok">هم‌خوان</span>') : '<span class="pill">نشده</span>'}</div>
      <p class="faint" style="font-size:12px;margin:4px 0 10px">لیپ‌سینک روی جمله‌های لومو، چهره‌ها، دست‌ها و ورود/خروج‌ها از همین تایم‌لاین به استودیو لومو داده می‌شود (بدون باز کردن افتر).</p>
      <div class="row"><button class="btn teal sm" data-d="lumo" ${DR.info.ms ? '' : 'disabled'}>${ic('lumo')} رندر لومو</button><button class="btn sm ghost" data-d="lumotl">متن تایم‌لاین</button><button class="btn sm ghost" data-go="mascot">${ic('arrow')} استودیو کامل لومو</button></div>
    </div>
    <h4 class="dr-h4">افزودن در نشانگر (${dT(DR.t)})</h4>
    ${dF('چهره', `<div class="chips">${(C.faces || []).map(v => `<button class="chip" data-addcue="face" data-v="${v}">${esc(v)}</button>`).join('')}</div>`)}
    ${dF('دست', `<div class="chips">${(C.hands || []).map(v => `<button class="chip" data-addcue="hand" data-v="${v}">${esc(v)}</button>`).join('')}</div>`)}
    ${dF('لحظه‌ی ویژه', `<div class="chips">${(C.moments || []).map(v => `<button class="chip" data-addcue="moment" data-v="${v}">${esc(v)}</button>`).join('')}</div>`)}
    <button class="btn sm" data-addcue="show">🦐 لومو از این لحظه بیاید (۳ ثانیه)</button>
    <h4 class="dr-h4">✋ دست راوی</h4>
    <label class="dr-lock"><span class="switch ${(E.hand || {}).on !== false ? 'on' : ''}" data-hand="on" data-toggle="1"></span> دست راوی در تدوین باشد</label>
    <p class="faint" style="font-size:12px;margin:2px 0 8px">در متن یک خط <code>HAND: pat</code> بنویس تا خودکار بیاید؛ یا این‌جا در نشانگر (${dT(DR.t)}) اضافه کن. انیمیشن لازم نیست.</p>
    <div class="dr-hands">${Object.entries(DR.info.hands || {}).map(([k, h]) => `<button class="dr-hand t-${esc(h.tone || '')}" data-addhand="${k}" title="${esc(h.fa || '')}"><img src="${esc(h.url)}" alt=""><b>${esc(k)}</b><small>${esc((h.fa || '').split('؛')[0].slice(0, 38))}</small></button>`).join('')}</div>
    <div class="row" style="margin-top:8px"><button class="btn sm ghost" data-d="handclips" title="یک کلیپ شفاف (ProRes 4444) برای هر حرکت؛ در پریمیر روی ترک بالای تصویر بکش">${ic('download')} کلیپ‌های آماده (پریمیر)</button></div>`;
}
function dSideNotes() {
  const E = DR.edl, d = E.dir || {}, I = DR.info;
  const cuts = E.shots.length, cpm = 60 * cuts / Math.max(1, E.dur);
  return `<div class="dr-ih"><div><b>یادداشت کارگردان</b><small>${d.by === 'ai' ? (/^(GapGPT|⚡ NVIDIA)/.test(d.model || '') ? esc(d.model) : 'Gemini' + (d.model ? ' · ' + esc(d.model) : '')) : d.by === 'offline' ? 'قانون‌های سبک کانال (آفلاین)' : 'هنوز کارگردانی نشده'}${d.at ? ' · ' + ago(d.at) : ''}</small></div></div>
    ${(d.notes_fa || []).map(n => `<div class="dr-note">${esc(n)}</div>`).join('') || '<p class="muted">«کارگردانی AI» یا «کارگردانی سریع» را بزن.</p>'}
    ${d.ai_err ? `<p class="pill warn" style="white-space:normal">${esc(d.ai_err)}</p>` : ''}
    <div class="grid g2 dr-stats">
      <div class="sbox"><b>${fa(cuts)}</b><small>شات</small></div><div class="sbox"><b style="color:${cpm >= 15 ? 'var(--green)' : 'var(--yellow)'}">${fa(cpm.toFixed(1))}</b><small>کات در دقیقه</small></div>
      <div class="sbox"><b>${fa(E.ov.length)}</b><small>میم / تصویر</small></div><div class="sbox"><b>${fa(E.sfx.length)}</b><small>افکت صدا</small></div>
      <div class="sbox"><b>${fa(E.lumo.cues.filter(q => q.kind === 'show').length)}</b><small>حضور لومو</small></div><div class="sbox"><b>${fa(E.cap.words.filter(w => w.em).length)}</b><small>کلمه‌ی تأکیدی</small></div>
    </div>
    <h4 class="dr-h4">منبع تدوین</h4>
    <p class="faint" style="font-size:12px;margin:0 0 8px">${fa(I.board || 0)} شات استوری‌بورد · ${fa(I.beats || 0)} بیت اسکریپت · ${fa(E.cap.words.length)} کلمه‌ی Whisper</p>
    <div class="row"><button class="btn sm" data-d="seed" title="دوباره از راف‌کات / استوری‌بورد؛ چیزهای قفل‌شده و دستی‌ات می‌مانند">${ic('refresh')} چیدن دوباره از پروژه</button>
      <button class="btn sm ghost" data-go="qc">${ic('check')} کنترل کیفیت</button></div>`;
}
function dSideVer() {
  const vs = DR.info.versions || [];
  return `<div class="dr-ih"><div><b>نسخه‌ها</b><small>قبل از هر تغییر بزرگ (کارگردانی، فرمان، برش…) یک نسخه نگه داشته می‌شود</small></div></div>
    ${vs.length ? vs.map(v => `<div class="dr-ver"><span>${ic('copy')}</span><div class="grow"><b>${new Date(v.t * 1000).toLocaleTimeString('fa-IR')}</b><small>${new Date(v.t * 1000).toLocaleDateString('fa-IR')}</small></div><button class="btn sm ghost" data-d="restore" data-f="${esc(v.f)}">برگرداندن</button></div>`).join('') : '<p class="muted">هنوز نسخه‌ای نیست.</p>'}
    <p class="faint" style="font-size:11.5px">برگرداندن هم خودش یک نسخه‌ی تازه است؛ چیزی از دست نمی‌رود.</p>`;
}
function dSideLib() {
  const L = DR.lib, s = DR.sel && dFind(DR.sel.k, DR.sel.id);
  const forShot = DR.sel && DR.sel.k === 'shots';
  const kinds = [['', 'همه'], ['video', 'ویدیو'], ['image', 'تصویر'], ['audio', 'صدا']];
  let html = `<div class="dr-ih"><div><b>کتابخانه</b><small>${forShot ? 'برای شات ' + fa(s.n) + ': روی «تصویر شات» بزن' : 'افزودن در نشانگر (' + dT(DR.t) + ')'} · فقط مجوزهای مجاز</small></div></div>
    <form class="row" id="drLibF" style="gap:6px;margin-bottom:8px"><input class="inp" id="drLibQ" placeholder="جستجو (انگلیسی یا فارسی)… shocked, laugh, boom" value="${esc(L.q)}" style="flex:1"><button class="btn sm">${ic('search')}</button></form>
    <div class="chips" style="margin-bottom:10px">${kinds.map(([k, l]) => `<button class="chip ${L.kind === k ? 'on' : ''}" data-libk="${k}">${l}</button>`).join('')}${forShot ? `<button class="chip" data-d="projimgs">تصویرهای پروژه</button>` : ''}</div>`;
  if (DR.projImgs && forShot) {
    html += `<div class="dr-lib">${DR.projImgs.map(p => `<div class="dr-li"><div class="th" style="background-image:url('${p.url}')"></div><small>${esc(p.name)}</small><button class="btn sm teal" data-d="useimg" data-f="${esc(p.f)}">تصویر شات</button></div>`).join('') || '<p class="muted">تصویری در پروژه نیست.</p>'}</div>`;
    return html;
  }
  if (!DR.info.mv_on) return html + '<p class="muted">هسته‌ی محتوا خاموش است؛ کتابخانه از آن می‌آید.</p>';
  if (L.busy) return html + '<div class="gen-wait"><span class="spinner"></span> جستجو…</div>';
  html += `<div class="dr-lib">${L.items.map(i => {
    const lic = { green: 'ok', yellow: 'warn', red: 'bad' }[i.license] || '';
    return `<div class="dr-li" draggable="false"><div class="th" ${i.kind === 'audio' ? '' : `style="background-image:url('/api/cut/thumb?item=${i.id}')"`}>${i.kind === 'audio' ? '<span>♪</span>' : ''}${i.green ? '<em>GS</em>' : ''}</div>
      <small title="${esc(i.name)}">${esc(i.name)}</small><div class="row" style="gap:4px;justify-content:center">
      <span class="pill ${lic}" style="font-size:10px;padding:0 6px">${esc(i.license || '?')}</span>${i.duration ? `<span class="faint" style="font-size:10px">${fa((+i.duration).toFixed(1))}s</span>` : ''}</div>
      <div class="row" style="gap:4px;justify-content:center">
        ${i.kind === 'audio' ? `<button class="btn sm ghost" data-d="hearitem" data-item="${i.id}">${ic('play')}</button>` : ''}
        ${forShot && i.kind !== 'audio' ? `<button class="btn sm teal" data-d="useitem" data-item="${i.id}">تصویر شات</button>` : ''}
        ${DR.swap ? `<button class="btn sm pri" data-d="doswap" data-item="${i.id}">جایگزین</button>` : `<button class="btn sm" data-d="additem" data-item="${i.id}" data-kind="${i.kind === 'audio' ? 'sfx' : 'ov'}">+ ${i.kind === 'audio' ? 'افکت' : 'روی تصویر'}</button>`}
        ${i.kind === 'audio' && ((i.duration || 0) > 15 || DR.lib.kind === 'audio') ? `<button class="btn sm ghost" data-d="music" data-v="${i.id}" title="موسیقی زمینه">🎵</button>` : ''}
      </div></div>`;
  }).join('') || '<p class="muted">چیزی پیدا نشد. کلمه‌ی دیگری امتحان کن، یا از «یافتن از اینترنت» در هسته‌ی محتوا اضافه کن.</p>'}</div>`;
  return html;
}
async function dLibSearch() {
  const L = DR.lib; L.busy = true; if (DR.side === 'lib') dDrawSide();
  const r = await api(`/api/cut/lib?q=${encodeURIComponent(L.q)}&kind=${L.kind}&limit=48`).catch(() => null);
  L.busy = false; L.items = (r && r.items) || [];
  if (DR.side === 'lib') dDrawSide();
}

/* ---- inspector edits */
function dSetSel(field, v) {
  const sel = DR.sel; if (!sel) return;
  dEdit(E => {
    const x = dFind(sel.k, sel.id); if (!x) return;
    if (sel.k === 'shots' && (field === 'start' || field === 'end')) return;
    x[field] = v;
    if (sel.k === 'word' && (field === 't' || field === 'e')) { x.t = Math.min(x.t, x.e - .05); }
  });
}
document.addEventListener('input', ev => {
  if (!dOn()) return;
  const el = ev.target;
  if (el.matches('#drSide input[type=range]')) { const sp = el.nextElementSibling; if (sp) sp.textContent = fa(el.value); }
  if (el.matches('#drSide [data-set][type=range]')) { dLive(() => { const x = dFind(DR.sel.k, DR.sel.id); if (x) x[el.dataset.set] = +el.value; }); }
  if (el.matches('#drSide [data-cap][type=range], #drSide input[type=color][data-cap]')) dLive(() => { DR.edl.cap[el.dataset.cap] = el.type === 'range' ? +el.value : el.value; });
  if (el.matches('#drSide [data-lumo][type=range]')) dLive(() => { DR.edl.lumo[el.dataset.lumo] = +el.value; });
  if (el.matches('#drSide [data-mix][type=range]')) dLive(() => { const [a, b] = el.dataset.mix.split('.'); DR.edl[a][b] = +el.value; });
});
function dLive(fn) {                        // sliders: draw live, one history step per gesture
  if (!DR._liveSnap) DR._liveSnap = dSnap();
  fn(); dDraw();
  clearTimeout(DR._liveT); DR._liveT = setTimeout(() => { if (DR._liveSnap && DR._liveSnap !== dSnap()) { DR.hist.push(DR._liveSnap); DR.fut = []; dSaveSoon(200); dDrawTL(); } DR._liveSnap = null; }, 450);
}
document.addEventListener('change', ev => {
  if (!dOn()) return;
  const el = ev.target;
  if (el.matches('#drSide [data-set]:not([type=range])')) { const v = el.dataset.num ? +el.value : el.value; dSetSel(el.dataset.set, v); }
  if (el.matches('#drSide select[data-cap]')) dEdit(E => { E.cap[el.dataset.cap] = el.value; });
});

/* ---- clicks */
document.addEventListener('click', async ev => {
  if (!dOn()) return;
  const el = ev.target.closest('[data-d],[data-set],[data-cap],[data-lumo],[data-hand],[data-addhand],[data-mix],[data-addcue],[data-libk],[data-focus],[data-sug]');
  if (!el) return;
  const E = DR.edl;
  if (el.dataset.focus) {
    const r = el.getBoundingClientRect(), fx = dClamp((ev.clientX - r.left) / r.width, 0, 1), fy = dClamp((ev.clientY - r.top) / r.height, 0, 1);
    dEdit(() => { const x = dFind('shots', DR.sel.id); x.fx = +fx.toFixed(3); x.fy = +fy.toFixed(3); }); return;
  }
  if (el.dataset.sug !== undefined) { $('#drCmdIn').value = el.dataset.sug; $('#drCmdIn').focus(); return; }
  if (el.dataset.set && !el.matches('input,select')) {
    const f = el.dataset.set;
    if (el.dataset.toggle) { const x = dFind(DR.sel.k, DR.sel.id); dSetSel(f, !x[f]); } else dSetSel(f, el.dataset.v);
    return;
  }
  if (el.dataset.cap && !el.matches('input,select')) { const k = el.dataset.cap; dEdit(E => { E.cap[k] = el.dataset.toggle ? !E.cap[k] : el.dataset.v; }); dDrawSide(); return; }
  if (el.dataset.lumo && !el.matches('input')) { const k = el.dataset.lumo; dEdit(E => { E.lumo[k] = el.dataset.toggle ? E.lumo[k] === false : el.dataset.v; }); dDrawSide(); return; }
  if (el.dataset.mix && !el.matches('input')) { const [a, b] = el.dataset.mix.split('.'); dEdit(E => { E[a][b] = !E[a][b]; }); dDrawSide(); return; }
  if (el.dataset.hand && !el.matches('input')) { dEdit(E => { E.hand = E.hand || { on: true, cues: [] }; E.hand.on = E.hand.on === false; }); dDrawSide(); return; }
  if (el.dataset.addhand) {
    const v = el.dataset.addhand, p = (DR.info.hands || {})[v] || {}, id = 'h' + (++E._n), d = p.dur || 1.8, t0 = +DR.t.toFixed(2);
    dEdit(E => { E.hand = E.hand || { on: true, cues: [] }; E.hand.on = true; E.hand.cues = E.hand.cues.filter(q => !(q.t - .5 < t0 + d && t0 < q.t + q.d + .5)); E.hand.cues.push({ id, t: t0, d, v, by: 'user' }); });
    if (((E.hand || {}).cues || []).length > 1) toast('✋ اضافه شد · یادت باشد: دست راوی حداکثر یک بار در هر Short', 4000); else toast('✋ دست راوی: ' + (p.fa || v), 2600);
    dSelect('hand', id); return;
  }
  if (el.dataset.addcue) {
    const k = el.dataset.addcue, id = 'l' + (++E._n);
    dEdit(E => E.lumo.cues.push(k === 'show' ? { id, t: +DR.t.toFixed(2), d: 3, kind: 'show', inn: 'slide', out: 'slide', by: 'user' } : { id, t: +DR.t.toFixed(2), d: k === 'face' ? 0 : 1.4, kind: k, v: el.dataset.v, by: 'user' }));
    toast('🦐 اضافه شد · برای دیدن واقعی، لومو را دوباره رندر کن'); return;
  }
  if (el.dataset.libk !== undefined) { DR.lib.kind = el.dataset.libk; DR.projImgs = null; dLibSearch(); return; }
  const d = el.dataset.d;
  switch (d) {
    case 'gradeall': {
      const selected = dFind('shots', DR.sel?.id);
      if (!selected || selected.grade !== 'trilomo') break;
      dEdit(edl => { for (const shot of edl.shots) { shot.grade = 'trilomo'; shot.grade_strength = selected.grade_strength ?? 55; } });
      break;
    }
    case 'side': DR.side = el.dataset.v; if (el.dataset.kind) { DR.lib.kind = el.dataset.kind; DR.lib.items = []; } DR.swap = null; dDrawSide(); break;
    case 'desel': dSelect(null); break;
    case 'handmir0': dEdit(() => { const x = dFind('hand', DR.sel.id); if (x) { delete x.fh; delete x.fv; } }); dDrawSide(); break;
    case 'view': DR.view = el.dataset.v; dStop(); $$('.dr-vtabs .chip').forEach(c => c.classList.toggle('on', c.dataset.v === DR.view)); $('#drCv').classList.toggle('hide', DR.view !== 'live'); $('#drVid').classList.toggle('hide', DR.view !== 'file'); dDrawFile(); dDraw(); break;
    case 'play': dPlay(); break;
    case 'home': dSeek(0); break;
    case 'end': dSeek(E.dur); break;
    case 'zoom': dZoom(+el.dataset.v); break;
    case 'fit': { const tl = $('#drTL'); DR.pps = dClamp((tl.clientWidth - 160) / E.dur, 6, 260); dDrawTL(); break; }
    case 'undo': dUndo(); break;
    case 'redo': dRedo(); break;
    case 'split': { const s = DR.sel && DR.sel.k === 'shots' ? dFind('shots', DR.sel.id) : dShotAt(DR.t); if (s) dSplitAt(s.id, DR.t); break; }
    case 'del': dDelete(); break;
    case 'addtext': { const id = 'o' + (++E._n); dEdit(E => E.ov.push({ id, t: +DR.t.toFixed(2), d: 1.6, kind: 'text', text: 'TEXT', pos: 'top', anim: 'fade', scale: .7, by: 'user' })); dSelect('ov', id); break; }
    case 'addlumo': { const id = 'l' + (++E._n); dEdit(E => E.lumo.cues.push({ id, t: +DR.t.toFixed(2), d: 3, kind: 'show', inn: 'slide', out: 'slide', by: 'user' })); dSelect('lumo', id); break; }
    case 'pickimg': DR.side = 'lib'; DR.projImgs = null; dDrawSide(); break;
    case 'projimgs': { const r = await dDo('images'); DR.projImgs = (r && r.items) || []; dDrawSide(); break; }
    case 'useimg': case 'useitem': {
      const r = await dDo('src', d === 'useimg' ? { shot: DR.sel.id, f: el.dataset.f } : { shot: DR.sel.id, item: +el.dataset.item });
      if (dAdopt(r, '✓ تصویر شات عوض شد')) { DR.side = 'insp'; dDrawSide(); } break;
    }
    case 'additem': { const r = await dDo('add', { kind: el.dataset.kind, item: +el.dataset.item, t: +DR.t.toFixed(2) }); dAdopt(r, '✓ در ' + dT(DR.t) + ' اضافه شد'); break; }
    case 'swap': { DR.swap = DR.sel; DR.side = 'lib'; const x0 = dFind(DR.sel.k, DR.sel.id); DR.lib.kind = DR.sel.k === 'sfx' ? 'audio' : ''; DR.lib.q = (x0.name || '').split(' ').slice(0, 2).join(' '); dLibSearch(); break; }
    case 'doswap': {
      const old = dFind(DR.swap.k, DR.swap.id); if (!old) break;
      const r = await dDo('add', { kind: DR.swap.k, item: +el.dataset.item, t: old.t, d: old.d });
      if (r && r.ok) { const nw = r.edl[DR.swap.k].find(x => x.id === r.added); dAdopt(r); if (nw) { dEdit(E => { const n = E[DR.swap.k].find(x => x.id === nw.id); ['pos', 'scale', 'anim', 'gain', 'lock'].forEach(k => { if (old[k] !== undefined) n[k] = old[k]; }); E[DR.swap.k] = E[DR.swap.k].filter(x => x.id !== old.id); }); DR.sel = { k: DR.swap.k, id: nw.id }; } toast('✓ جایگزین شد'); }
      else toast('⚠️ ' + dErr(r && r.err)); DR.swap = null; DR.side = 'insp'; dDrawSide(); break;
    }
    case 'hear': new Audio(dUrl(el.dataset.f)).play().catch(() => { }); break;
    case 'hearitem': new Audio('/api/cut/item?item=' + el.dataset.item).play().catch(() => { }); break;
    case 'music': {
      if (!el.dataset.v) { dEdit(E => { E.music.path = ''; E.music.item = null; E.music.name = ''; }); dDrawSide(); break; }
      const li = DR.lib.items.find(i => i.id === +el.dataset.v);
      const r = await dDo('add', { kind: 'music', item: +el.dataset.v, t: 0 }); if (r && r.ok) dAdopt(r, '🎵 موسیقی زمینه: ' + (li ? li.name : '')); else toast('⚠️ ' + dErr(r && r.err)); break;
    }
    case 'restore': if (confirm('این نسخه برگردد؟ (نسخه‌ی فعلی هم نگه داشته می‌شود)')) { const r = await dDo('restore', { f: el.dataset.f }); dAdopt(r, '✓ نسخه برگشت'); } break;
    case 'seed': if (confirm('تدوین دوباره از پروژه چیده شود؟ قفل‌شده‌ها و افزوده‌های دستی می‌مانند و نسخه‌ی فعلی ذخیره می‌شود.')) { const r = await dDo('seed'); dAdopt(r, '✓ دوباره چیده شد'); } break;
    case 'direct': {
      if (!DR.info.ai) { toast('کلید Gemini تنظیم نشده؛ کارگردانی سریع (آفلاین) انجام می‌شود', 3500); const r = await dDo('direct', { ai: false }); dAdopt(r, '✓ کارگردانی سریع'); break; }
      const r = await dDo('direct', { ai: true }); if (r && r.ok) { DR.info.job = r.job; dWatchJob(); } else toast('⚠️ ' + dErr(r && r.err)); break;
    }
    case 'offline': { const r = await dDo('direct', { ai: false }); dAdopt(r, '✓ کارگردانی سریع: ریتم، فلش، میم، لومو'); break; }
    case 'rhythm': { const r = await dDo('rhythm', { max: E.w > E.h ? 6 : 3.5 }); dAdopt(r, '✓ ریتم'); break; }
    case 'render': {
      await dSave(); const q = el.dataset.q;
      const r = await dDo('render', { q, scene_light_preview: localStorage.getItem('trilomo-scene-preview-light') !== 'off' }); if (r && r.ok) { DR.info.job = r.job; DR.renderQ = q; dWatchJob(); } else toast('⚠️ ' + dErr(r && r.err)); break;
    }
    case 'lumo': { await dSave(); const r = await dDo('lumo'); if (r && r.ok) { DR.info.job = r.job; dWatchJob(); } else toast('⚠️ ' + dErr(r && r.err), 5000); break; }
    case 'handclips': {
      toast('ساخت کلیپ‌های دست راوی…', 2500);
      const r = await dDo('hand_clips'); if (r && r.ok) toast('✓ ' + fa(r.n) + ' کلیپ ساخته شد: ' + r.dir, 7000); else toast('⚠️ ' + dErr(r && r.err), 5000); break;
    }
    case 'lumotl': { const r = await dDo('lumo_tl'); if (r && r.ok) { await navigator.clipboard.writeText(r.text).catch(() => { }); alert(r.text); } break; }
    case 'cancel': await dDo('cancel'); toast('لغو شد'); break;
    case 'openfile': api('/api/open', { what: 'project', id: DR.pid, sub: /10_export/.test(el.dataset.f) ? '10_export' : '08_premiere/native' }).then(r => { if (!r.ok || !S.st.win) toast(el.dataset.f, 5000); }); break;
  }
});
function dDelete() {
  const sel = DR.sel; if (!sel) return;
  if (sel.k === 'word') return toast('کلمه‌ی کپشن حذف نمی‌شود؛ متنش را خالی نکن، تأکید را بردار');
  dEdit(E => {
    if (sel.k === 'shots') {
      if (E.shots.length < 2) return;
      const i = E.shots.findIndex(s => s.id === sel.id); const s = E.shots[i];
      if (i > 0) E.shots[i - 1].end = s.end; else E.shots[1].start = 0;
      E.shots.splice(i, 1);
    } else if (sel.k === 'lumo') E.lumo.cues = E.lumo.cues.filter(q => q.id !== sel.id);
    else if (sel.k === 'hand') E.hand.cues = E.hand.cues.filter(q => q.id !== sel.id);
    else E[sel.k] = E[sel.k].filter(x => x.id !== sel.id);
  });
  DR.sel = null; dDrawSide(); toast('حذف شد · Ctrl+Z برای برگشت');
}

/* ---- Persian command */
async function dCommand(text) {
  text = (text || '').trim(); if (!text) return;
  await dSave();
  DR.said = { busy: true, text }; dSaid();
  const r = await dDo('command', { text, now: +DR.t.toFixed(2) }).catch(() => null);
  if (r && r.ok) { dAdopt(r); DR.said = { text, ok: true, lines: r.said, ai: r.by_ai }; $('#drCmdIn').value = ''; }
  else { DR.said = { text, ok: false, err: r && r.err, ai_err: r && r.ai_err }; DR.help = (r && r.help) || DR.help; }
  dSaid();
}
function dSaid() {
  const b = $('#drSaid'); if (!b) return;
  const s = DR.said;
  const sug = (DR.help.length ? DR.help : ['شات ۳ زوم اوت با فلش', 'میم شوکه روی ۱۲', 'صدای بوم روی ۸', 'لومو بیاید ثانیه ۹', 'کپشن بالا', 'ریتم تندتر', 'همه شات‌ها رنگ گرم']).slice(0, 8);
  if (!s) { b.innerHTML = `<div class="chips">${sug.map(x => `<button class="chip" data-sug="${esc(x)}">${esc(x)}</button>`).join('')}</div>`; return; }
  if (s.busy) { b.innerHTML = `<div class="gen-wait"><span class="spinner"></span> «${esc(s.text)}» …</div>`; return; }
  b.innerHTML = s.ok ? `<div class="dr-ok">${ic('ok')} <span>${(s.lines || []).map(esc).join(' · ')}</span><span class="pill" style="margin-inline-start:auto">${s.ai ? 'Gemini' : 'آفلاین'}</span></div>`
    : `<div class="dr-bad">«${esc(s.text)}» را ${s.err === 'notunderstood' ? 'متوجه نشدم' : esc(dErr(s.err))}${s.ai_err ? ' · ' + esc(s.ai_err) : ''}. نمونه‌ها:</div><div class="chips">${sug.map(x => `<button class="chip" data-sug="${esc(x)}">${esc(x)}</button>`).join('')}</div>`;
}

/* ---- background jobs (AI direct, render, Lumo) */
function dWatchJob() {
  clearInterval(DR.jobT);
  const tick = async () => {
    const r = await api('/api/cut/job?id=' + encodeURIComponent(DR.pid)).catch(() => null);
    const j = r && r.job, b = $('#drJob');
    if (!j) { clearInterval(DR.jobT); if (b) b.classList.add('hide'); return; }
    if (b) {
      b.classList.remove('hide');
      const name = { direct: 'کارگردانی', render_animation: 'رندر شات‌ها برای تدوین', render_preview: 'رندر پیش‌نمایش', render_final: 'خروجی نهایی', lumo: 'رندر لومو', qc: 'کنترل کیفیت', pack: 'متن انتشار' }[j.kind] || j.kind;
      b.innerHTML = j.running ? `<span class="spinner"></span><b>${esc(name)}</b><span class="grow">${esc(j.msg || '')}</span><div class="dr-pbar"><i style="width:${dClamp(j.pct || 0, 2, 100)}%"></i></div><button class="btn sm ghost" data-d="cancel">لغو</button>`
        : j.err ? `<span style="color:var(--red)">⚠️</span><b>${esc(name)}</b><span class="grow">${esc(j.err)}</span><button class="btn sm ghost" onclick="this.parentNode.classList.add('hide')">✕</button>`
          : `<span style="color:var(--green)">${ic('ok')}</span><b>${esc(name)}</b><span class="grow">${esc(j.msg || 'انجام شد')}${j.res && j.res.secs ? ' · ' + fa(Math.round(j.res.secs)) + ' ثانیه' : ''}</span>
             ${j.res && j.res.out ? `<button class="btn sm teal" data-d="view" data-v="file">${ic('play')} ببین</button><button class="btn sm ghost" data-d="openfile" data-f="${esc(j.res.out)}">${ic('folder')}</button>` : ''}
             <button class="btn sm ghost" onclick="this.parentNode.classList.add('hide')">✕</button>`;
    }
    if (!j.running) {
      clearInterval(DR.jobT);
      if (DR.lastJob !== j.at) {
        DR.lastJob = j.at;
        if (!j.err) { toast('✓ ' + (j.msg || 'انجام شد'), 3000); DR.lumo = {}; await dLoad(true); if (j.kind && j.kind.startsWith('render') && j.kind !== 'render_animation') { DR.view = 'file'; dRender(); if (j.kind === 'render' || j.kind === 'render_final' || /final/.test(j.kind)) window.celebrate && celebrate('big', 'رندر نهایی تمام شد', (j.msg || '') , { t: 'برو به کنترل کیفیت', go: 'qc' }); } }
        else toast('⚠️ ' + j.err, 7000);
      }
    }
  };
  tick(); DR.jobT = setInterval(tick, 900);
}

/* ---- keyboard */
window.addEventListener('keydown', ev => {
  if (!dOn() || !DR.edl || $('#pal') && !$('#pal').classList.contains('hide')) return;
  if (/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || '')) { if (ev.key === 'Escape') document.activeElement.blur(); return; }
  const k = ev.key, fps = DR.edl.fps || 30;
  if (k === ' ') { ev.preventDefault(); dPlay(); }
  else if ((ev.ctrlKey || ev.metaKey) && (k === 'z' || k === 'Z' || k === 'ظ')) { ev.preventDefault(); ev.shiftKey ? dRedo() : dUndo(); }
  else if ((ev.ctrlKey || ev.metaKey) && (k === 'y' || k === 'Y' || k === 'غ')) { ev.preventDefault(); dRedo(); }
  else if (k === 'ArrowRight' || k === 'ArrowLeft') { ev.preventDefault(); dSeek(DR.t + (k === 'ArrowRight' ? 1 : -1) * (ev.shiftKey ? 1 : 1 / fps)); }
  else if (k === 'Home') dSeek(0);
  else if (k === 'End') dSeek(DR.edl.dur);
  else if (k === 's' || k === 'S' || k === 'س') { const s = DR.sel && DR.sel.k === 'shots' ? dFind('shots', DR.sel.id) : dShotAt(DR.t); if (s) dSplitAt(s.id, DR.t); }
  else if (k === 'Delete' || k === 'Backspace') { if (DR.sel) { ev.preventDefault(); dDelete(); } }
  else if (k === '+' || k === '=') dZoom(1);
  else if (k === '-') dZoom(-1);
  else if (k === 'Escape') dSelect(null);
});
document.addEventListener('submit', ev => {
  if (ev.target.id === 'drLibF') { ev.preventDefault(); DR.lib.q = $('#drLibQ').value.trim(); DR.projImgs = null; dLibSearch(); }
});
window.addEventListener('resize', () => { if (dOn() && DR.edl) dDrawTL(); });
