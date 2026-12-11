/* Trilomo Studio – v0.9: activity indicator. On every page, the title bar shows what is running right now
   (full-auto / autopilot station, renders, Lumo, storyboard writing, the image robot): which step, a live message and the time.
   Click = details + a button to go there. When a run finishes you get a message wherever you are. */
'use strict';
const ACT = { items: [], timer: 0, open: false, done: null, doneT: 0 };
const mmss = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return fa((h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(x).padStart(2, '0')); };
const nowS = () => Date.now() / 1000;

async function actPoll() {
  const r = await api('/api/activity').catch(() => null);
  if (!r || !r.ok) return;
  const prev = ACT.items;
  ACT.items = r.items || [];
  ACT.queue = r.queue || [];
  for (const p of prev) {                       // a run that disappeared = finished / stopped / waits for you
    if (p.kind !== 'auto' || ACT.items.some(x => x.kind === 'auto' && x.pid === p.pid)) continue;
    const s = await api('/api/auto?id=' + encodeURIComponent(p.pid)).catch(() => null);
    if (!s || !s.ok) continue;
    const need = s.stations.map(t => [t, s.st[t.k]]).find(([, x]) => ['need', 'err', 'wait'].includes(x.s));
    if (need) { ACT.done = { pid: p.pid, title: s.title, bad: true, msg: need[0].t + ': ' + (need[1].msg || '') }; toast('✋ ' + (s.title || '') + ' · ' + need[0].t + ': ' + (need[1].msg || '').slice(0, 120), 8000); }
    else if (s.done_at) { ACT.done = { pid: p.pid, title: s.title, msg: s.warn ? '⚠ ' + s.warn : 'فایل نهایی و متن انتشار آماده است' }; toast('🏁 «' + (s.title || p.pid) + '» تمام شد' + (s.warn ? ' (با هشدار کنترل کیفیت)' : ''), 8000); }
    else continue;
    ACT.doneT = nowS();
  }
  actDraw();
}
function actTick() {
  clearTimeout(ACT.timer);
  ACT.timer = setTimeout(async () => { await actPoll(); actTick(); }, ACT.items.length ? 1500 : 4000);
}
function actLabel(x) {
  if (x.kind === 'auto') return `<b>${esc(x.t)}</b><span class="tnum faint">${fa(x.i)}/${fa(x.n)}</span>`;
  if (x.kind === 'robot') return `<b>${esc(x.t)}</b><span class="tnum faint">${fa(x.done)}/${fa(x.n)}</span>`;
  return `<b>${esc(x.t)}</b>${x.pct ? `<span class="tnum faint">${fa(x.pct)}٪</span>` : ''}`;
}
function actDraw() {
  const b = $('#actv'); if (!b) return;
  const L = ACT.items;
  const showDone = !L.length && ACT.done && nowS() - ACT.doneT < 25;
  if (!L.length && !showDone) { b.classList.add('hide'); actPop(false); return; }
  b.classList.remove('hide');
  b.classList.toggle('hold', !!(L[0] && (L[0].hold || L[0].wait)));
  b.classList.toggle('done', !!showDone);
  if (showDone) {
    b.innerHTML = `<span class="orb"></span><b>${ACT.done.bad ? 'منتظر توست' : 'تمام شد'}</b><span class="am">${esc(ACT.done.title || '')}</span>`;
    b.classList.toggle('hold', !!ACT.done.bad); b.classList.toggle('done', !ACT.done.bad);
  } else {
    const x = L[0];
    b.innerHTML = `<span class="orb"></span>${actLabel(x)}<span class="am">${esc(x.wait || x.msg || '')}</span>${L.length > 1 ? `<span class="pill">+${fa(L.length - 1)}</span>` : ''}<span class="tnum faint" data-since="${x.since || 0}">${x.since ? mmss(nowS() - x.since) : ''}</span>`;
  }
  if (ACT.open) actPop(true);
}
function actPop(on) {
  let p = $('#actPop');
  if (!on) { if (p) p.remove(); ACT.open = false; return; }
  ACT.open = true;
  if (!p) { p = document.createElement('div'); p.id = 'actPop'; p.className = 'actpop'; document.body.appendChild(p); }
  const r = $('#actv').getBoundingClientRect();
  p.style.left = Math.max(8, Math.min(window.innerWidth - 428, r.left + r.width / 2 - 210)) + 'px';
  const L = ACT.items;
  p.innerHTML = (L.length ? `<h4>همین حالا</h4>` + L.map(x => {
    const pct = x.kind === 'auto' ? Math.round(100 * (x.i - 1) / x.n) : x.kind === 'robot' ? (x.n ? Math.round(100 * x.done / x.n) : 0) : (x.pct || 0);
    const where = x.kind === 'auto' ? ['auto', 0] : x.kind === 'robot' || x.t === 'ساخت استوری‌بورد' ? ['board', 0] : ['edit', 0];
    return `<div class="acti"><div class="row"><span class="orb"${x.hold ? ' style="filter:hue-rotate(-20deg)"' : ''}></span><b>${esc(x.title || '')}</b><span class="grow"></span><span class="tnum faint" data-since="${x.since || 0}">${x.since ? mmss(nowS() - x.since) : ''}</span></div>
      <p>${x.kind === 'auto' ? `مرحله‌ی ${fa(x.i)} از ${fa(x.n)}: <b>${esc(x.t)}</b>${x.mode === 'full' ? ' · تمام‌خودکار' : ''}<br>` : `<b>${esc(x.t)}</b><br>`}${esc(x.wait || x.msg || '…')}</p>
      <div class="abar${!pct && x.kind !== 'auto' ? ' flow' : ''}"><i style="width:${Math.max(3, pct)}%"></i></div>
      <div class="row" style="margin-top:8px">${x.hold ? '<span class="pill warn">منتظر یک برنامه‌ی بیرونی؛ خودش دوباره امتحان می‌کند</span>' : ''}<span class="grow"></span>
        ${x.queue ? `<span class="faint" style="font-size:12px">${fa(x.queue)} ویدیوی دیگر در صف</span>` : ''}
        <button class="btn sm" data-actgo="${where[0]}" data-tab="${where[1]}" data-pid="${esc(x.pid || '')}">${ic('arrow')} نمایش</button></div></div>`;
  }).join('') : '') + (ACT.done && !L.length ? `<h4>آخرین کار</h4><div class="acti"><b>${esc(ACT.done.title || '')}</b><p>${esc(ACT.done.msg || '')}</p>
      <div class="row"><span class="grow"></span><button class="btn sm" data-actgo="auto" data-tab="0" data-pid="${esc(ACT.done.pid)}">${ic('arrow')} نمایش</button></div></div>` : '');
}
$('#actv').addEventListener('click', e => { e.stopPropagation(); actPop(!ACT.open); });
document.addEventListener('mousedown', e => { if (ACT.open && !e.target.closest('#actPop,#actv')) actPop(false); });
document.addEventListener('click', async e => {
  const g = e.target.closest('[data-actgo]'); if (!g) return;
  const pid = g.dataset.pid;
  if (pid && (!act() || act().id !== pid)) {
    await api('/api/project/activate', { id: pid }).catch(() => { });
    if (typeof poll === 'function') await poll();
    if (typeof P !== 'undefined') P.detail = null;
  }
  actPop(false);
  go(g.dataset.actgo, +(g.dataset.tab || 0));
});
setInterval(() => $$('[data-since]').forEach(el => { const s = +el.dataset.since; if (s) el.textContent = mmss(nowS() - s); }), 1000);
document.addEventListener('DOMContentLoaded', () => { actPoll(); actTick(); });
