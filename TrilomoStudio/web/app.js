/* Trilomo Studio – shell (phase 1) */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fa = n => String(n).replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]);
const ic = (n, cls = 'ic') => `<svg class="${cls}"><use href="#i-${n}"/></svg>`;
function gapResultReceived(result) {
  if (result?._gap_cleanup_unsaved) {
    toast('نسخهٔ محلی ثبت نشد؛ چت در GapGPT باقی ماند.');
    return;
  }
  if (!Array.isArray(result?._gap_receipts) || !result._gap_receipts.length) return;
  fetch('/cx/api/gap/received', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ receipts: result._gap_receipts }), keepalive: true })
    .then(response => response.json()).then(status => {
      if (!status.ok || status.kept) toast('نتیجه ذخیره شد؛ حذف چت از GapGPT تأیید نشد.');
    }).catch(() => toast('نتیجه ذخیره شد؛ حذف چت از GapGPT تأیید نشد.'));
}
async function appJson(response, afterRender = false) {
  const result = await response.json();
  if (response.ok && !afterRender) gapResultReceived(result);
  return result;
}
async function api(u, body) {
  const r = await fetch(u, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  return appJson(r, u === '/api/gap/test');
}
/* ---- one icon language: emoji coming from any source (this UI, engines' messages, the backend) become line icons ---- */
const EMO = {
  '⚠': 'warn y', '✓': 'ok g', '✔': 'ok g', '✅': 'ok g', '👌': 'ok g', '✕': 'x', '✗': 'x r', '❌': 'x r', '⚡': 'bolt', '🦐': 'lumo', '🎬': 'film', '🎞': 'film',
  '✨': 'spark', '✦': 'spark', '⏭': 'skipf', '⏮': 'skipb', '⏸': 'pause', '⏹': 'stop', '▶': 'play', '📤': 'upload', '📥': 'download', '👣': 'route',
  '🎙': 'mic', '🎤': 'mic', '✂': 'cut', '♪': 'music', '🎵': 'music', '🎶': 'music', '✋': 'hand', '💬': 'chat', '🖼': 'image', '🍌': 'image', '🎨': 'brush',
  '🔗': 'link', '⏳': 'clock', '⌛': 'clock', '🕓': 'clock', '🕘': 'clock', '⏱': 'clock', '📄': 'doc', '📝': 'doc', '📋': 'copy', '📦': 'box', '🎉': 'flag', '🏁': 'flag',
  '📱': 'phone', '⇄': 'swap', '⭐': 'star', '📚': 'lib', '🎛': 'sliders', '🌙': 'moon', '☀': 'sun', '📁': 'folder', '📂': 'folder', '🗑': 'trash', '🧪': 'flask',
  '🔄': 'refresh', '↻': 'refresh', '↺': 'undo', '↶': 'undo', '↷': 'redo', '👇': 'down', '🚀': 'rocket', '💡': 'bulb', '🔍': 'search', '🔎': 'search', '⚙': 'gear',
  '🏠': 'home', '👁': 'eye', 'ℹ': 'info', '🎯': 'flag', '🧠': 'spark', '🤖': 'spark', '🎧': 'music', '📷': 'image', '🖌': 'brush', '✍': 'pen', '✏': 'pen',
  '🟡': '.y', '🟢': '.g', '🔴': '.r', '🟠': '.y', '⚪': '.', '⚫': '.'
};
const EMO_RE = new RegExp('(' + Object.keys(EMO).map(k => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + '|\\p{Extended_Pictographic})\\uFE0F?(\\u200D\\p{Extended_Pictographic}\\uFE0F?)*', 'gu');
const EMO_TEST = new RegExp(EMO_RE.source, 'u');
function emoHtml(ch) {
  const k = EMO[ch] !== undefined ? ch : EMO[ch.replace(/\uFE0F/g, '')] !== undefined ? ch.replace(/\uFE0F/g, '') : null;
  if (k === null) return null;
  const v = EMO[k];
  if (v[0] === '.') return `<i class="sdot${v.length > 1 ? ' ' + v.slice(1) : ''}"></i>`;
  const [n, tone] = v.split(' ');
  return `<svg class="ic ie${tone ? ' t-' + tone : ''}"><use href="#i-${n}"/></svg>`;
}
function iconizeText(node) {
  const t = node.nodeValue;
  if (!t || !EMO_TEST.test(t)) return;
  const p = node.parentNode;
  if (!p || p.closest && p.closest('script,style,textarea,svg,canvas,[data-raw]')) return;
  if (p.tagName === 'OPTION' || p.tagName === 'TITLE') { node.nodeValue = t.replace(EMO_RE, '').replace(/^\s+/, ''); return; }
  const frag = document.createElement('span');
  frag.innerHTML = esc(t).replace(EMO_RE, m => {
    const base = m.replace(/\uFE0F|\u200D.*$/gu, '');
    return emoHtml(base) || '';
  }).replace(/(<\/svg>|<\/i>)\s+/g, '$1&nbsp;').replace(/^(\s*&nbsp;)+/, '');
  const f = document.createDocumentFragment();
  while (frag.firstChild) f.appendChild(frag.firstChild);
  p.replaceChild(f, node);
}
function iconize(root) {
  if (!root) return;
  if (root.nodeType === 3) return iconizeText(root);
  if (root.nodeType !== 1 || root.closest && root.closest('script,style,svg,canvas,[data-raw]')) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), list = [];
  while (w.nextNode()) list.push(w.currentNode);
  list.forEach(iconizeText);
  const els = root.querySelectorAll ? [root, ...root.querySelectorAll('[title],[placeholder],[aria-label],input[type=button],input[type=submit]')] : [];
  els.forEach(el => ['title', 'placeholder', 'aria-label', 'value'].forEach(a => {
    if (a === 'value' && !(el.tagName === 'INPUT' && /button|submit/.test(el.type))) return;
    const v = el.getAttribute && el.getAttribute(a);
    if (v && EMO_TEST.test(v)) el.setAttribute(a, v.replace(EMO_RE, '').replace(/\s{2,}/g, ' ').trim());
  }));
}
const emoObs = new MutationObserver(ms => {
  for (const m of ms) {
    if (m.type === 'characterData') iconizeText(m.target);
    else if (m.type === 'attributes') { const v = m.target.getAttribute(m.attributeName); if (v && EMO_TEST.test(v)) m.target.setAttribute(m.attributeName, v.replace(EMO_RE, '').replace(/\s{2,}/g, ' ').trim()); }
    else m.addedNodes.forEach(iconize);
  }
});
document.addEventListener('DOMContentLoaded', () => {
  iconize(document.body);
  emoObs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['title', 'placeholder'] });
});
function toast(t, ms = 2200) { const e = $('#toast'); e.textContent = t; e.classList.add('on'); clearTimeout(e._t); e._t = setTimeout(() => e.classList.remove('on'), ms); }

/* ------------------------------------------------------------------ the 10 steps of a video + tools
   tab: {t, eng:'ms'|'vs', hash, call, click} = a page of an engine (Lumo studio until 10.7, VoiceStudio)  |  {t, page, sub, call} = a native Trilomo page */
const STAGES = [
  { id: 'idea', n: 1, ic: 'bulb', t: 'ایده و موضوع', sub: 'پرونده‌ی Pinicore · نیچ‌ها', d: 'موضوع همیشه‌سبز با RPM بالا، در قالب Pinicore؛ پرونده، نیچ‌ها و راهنمای قدم‌به‌قدم.',
    tabs: [{ t: 'پرونده‌ی Pinicore و نیچ‌ها', page: 'cx', sub: 'dash' }, { t: 'ساخت ویدیو قدم‌به‌قدم', page: 'cx', sub: 'dash', call: 'guideOpen' }] },
  { id: 'script', n: 2, ic: 'pen', t: 'اسکریپت', sub: 'Script Lab · Lumo · داوران', d: 'نویسنده‌ی Shorts و بلند، بررسی درستی ادعاها، جوک‌های لومو و راوی، هیئت داوران و اسکیل.',
    tabs: [{ t: 'آزمایشگاه اسکریپت', page: 'cx', sub: 'script' }, { t: 'آزمون و خطا', page: 'iterate' }, { t: 'پیش‌بینی نتیجه', page: 'predict', sub: 'project' }] },
  { id: 'voice', n: 3, ic: 'mic', t: 'صدا', sub: 'VoiceStudio · VoxCPM2', d: 'صدای راوی (کلون صدای خودت) و لومو؛ تیک سریع، VoiceStudio کامل و رندر کل اپیزود با کنترل Whisper.',
    tabs: [{ t: 'صدای سریع', page: 'voice' }, { t: 'VoiceStudio کامل', eng: 'vs' }, { t: 'رندر اپیزود', page: 'cx', sub: 'script', call: 'cxEpisode' }] },
  { id: 'board', n: 4, ic: 'image', t: 'استوری‌بورد و تصویر', sub: 'شات‌ها · روبات تصویر · 🍌 Nano Banana', d: 'شات‌های استوری‌بورد پروژه با تصویرشان، ساخت و ساخت دوباره با روبات، ⭐ انتخاب بهترین، تصویر خودت و فتوشاپ؛ همه همین‌جا.',
    tabs: [{ t: 'استوری‌بورد پروژه', page: 'board' }, { t: 'استودیو پرامپت و روبات', page: 'cx', sub: 'studio' }, { t: 'کتابخانه و ساخته‌های من', page: 'cx', sub: 'library' }, { t: 'لایه‌ها، ریگ و زنده', page: 'live' }] },
  { id: 'ps', n: 5, ic: 'brush', t: 'فتوشاپ', sub: 'اتصال زنده · سوژه · تامبنیل', d: 'هر شات با یک کلیک در فتوشاپ؛ Select Subject، اکشن‌های خودت روی چند شات، تامبنیل و به‌روزرسانی زنده بعد از هر Save.',
    tabs: [{ t: 'شات‌ها', page: 'ps', sub: 'shots' }, { t: 'تامبنیل', page: 'ps', sub: 'thumb' }, { t: 'اکشن‌ها و اتصال', page: 'ps', sub: 'conn' }] },
  { id: 'mascot', n: 6, ic: 'lumo', t: 'لومو', sub: 'استودیو لومو · افتر', d: 'لیپ‌سینک، چهره‌ها، دست‌ها، نور، لحظه‌ها، صحنه‌ی هوشمند و کارگردان Gemini؛ زنده با پنل افتر.',
    tabs: [{ t: 'استودیو لومو', eng: 'ms' }, { t: 'کارگردان', eng: 'ms', click: '#tabs [data-t=ai],[data-t=ai]' }, { t: 'صحنه', eng: 'ms', click: '[data-t=scene]' }, { t: 'متن', eng: 'ms', click: '[data-t=script]' }, { t: 'لومو در تدوین داخلی', page: 'director', sub: 'lumo' }] },
  { id: 'motion', n: 7, ic: 'spark', t: 'موشن و افتر', sub: 'کامپ، حرکت دوربین، کپشن، رندر', d: 'کامپ خودکار از خط زمانی پروژه در افتر باز: Ken Burns و پارالاکس با کات‌اوت‌های فتوشاپ، کپشن تک‌کلمه‌ای و رندر پس‌زمینه.',
    tabs: [{ t: 'کامپ و حرکت', page: 'ae', sub: 'comp' }, { t: 'رندر', page: 'ae', sub: 'render' }, { t: 'پنل و اتصال', page: 'ae', sub: 'conn' }] },
  { id: 'edit', n: 8, ic: 'film', t: 'تدوین', sub: 'کارگردان داخلی · پریمیر (اختیاری)', d: 'تدوین کامل همین‌جا: پیش‌نمایش زنده، تایم‌لاین، میم و افکت، لومو، کپشن، کارگردانی Gemini، فرمان فارسی و رندر نهایی. پریمیر و راف‌کات هسته هم سر جایشان هستند.',
    tabs: [{ t: '🎬 کارگردان و تدوین داخلی', page: 'director' }, { t: 'سکانس در پریمیر', page: 'pr', sub: 'seq' }, { t: 'پنل و اتصال', page: 'pr', sub: 'conn' }, { t: 'راف‌کات و اپیزود', page: 'cx', sub: 'script', call: 'cxEpisode' }, { t: 'موسیقی زمینه', page: 'music', sub: 'plan' }] },
  { id: 'qc', n: 9, ic: 'check', t: 'کنترل کیفیت', sub: 'QC · YPP · مجوزها', d: 'روی خود فایل نهایی: طول، کات در دقیقه، هوک، بلندی صدا و پیک، فریم سیاه و سکوت، مجوز میم‌ها، اسکریپت تکراری و چک‌لیست درآمدزایی.',
    tabs: [{ t: 'کنترل کیفیت', page: 'qc', sub: 'qc' }, { t: 'متن انتشار', page: 'qc', sub: 'pack' }, { t: 'QA همه‌ی ایستگاه‌ها', page: 'qa' }, { t: 'سیاست یوتیوب', page: 'policy' }] },
  { id: 'export', n: 10, ic: 'rocket', t: 'خروجی و انتشار', sub: 'خروجی داخلی · متن یوتیوب · تامبنیل', d: 'خروجی نهایی داخلی (۱۰۸۰×۱۹۲۰، ‎-14 LUFS) یا از پریمیر، متن انتشار و Credits برای یوتیوب، و تامبنیل در فتوشاپ. آپلود را خودت انجام می‌دهی.',
    tabs: [{ t: 'خروجی داخلی', page: 'director' }, { t: 'متن انتشار', page: 'qc', sub: 'pack' }, { t: 'Credits برای یوتیوب', page: 'cx', sub: 'credits' }, { t: 'تامبنیل (فتوشاپ)', page: 'ps', sub: 'thumb' }, { t: 'خروجی نهایی (پریمیر)', page: 'pr', sub: 'export' }] },
];
const TOOLS = [
  { id: 'music', ic: 'music', t: 'موسیقی زمینه', sub: 'YouTube Audio Library', d: 'آهنگ‌های Audio Library (بدون ادعای کپی‌رایت) هم‌خوان با داستان هر ویدیو، با زمان‌بندی و بدون برخورد آهنگ‌های کنار هم؛ ربات دانلود از Studio و الگوی کانال‌های مشابه.',
    tabs: [{ t: 'برنامه‌ی موسیقی ویدیو', page: 'music', sub: 'plan' }, { t: 'کتابخانه', page: 'music', sub: 'lib' }, { t: '📦 مجموعه‌های آماده', page: 'music', sub: 'cols' }, { t: 'ربات Audio Library', page: 'music', sub: 'bot' }, { t: 'کانال‌های مشابه', page: 'music', sub: 'bench' }] },
  { id: 'library', ic: 'lib', t: 'کتابخانه', sub: 'میم، صدا، ساخته‌ها', d: 'همه‌ی میم‌ها و صداها و تصویرهای خودت، با جستجوی سریع، مجوز و ریسک.',
    tabs: [{ t: 'کتابخانه', page: 'cx', sub: 'library' }, { t: 'یافتن از اینترنت', page: 'cx', sub: 'finder' }, { t: 'نشان‌شده‌ها', page: 'cx', sub: 'saved' }, { t: '📦 کالکشن‌ها', page: 'cx', sub: 'library', call: 'openFamous1' }, { t: 'افزودن از لینک', page: 'cx', sub: 'library', call: 'openDl' }, { t: 'تگ هوشمند', page: 'cx', sub: 'library', call: 'openAiTag' }] },
  { id: 'predict', ic: 'pulse', t: 'پیش‌بینی و دقت', sub: 'بازه‌ی بازدید · دقت در برابر واقعی', d: 'پیش‌بینی بازدید ۷ روزه از اسکریپت، هوک، عنوان، طول، ریتم، کیفیت تصویر و داده‌ی کانال خودت و کانال‌های مرجع؛ و دقت پیش‌بینی‌های قبلی در برابر نتیجه‌ی واقعی.',
    tabs: [{ t: 'پیش‌بینی پروژه', page: 'predict', sub: 'project' }, { t: 'دقت پیش‌بینی‌ها', page: 'predict', sub: 'acc' }, { t: 'دکتر نگه‌داشت', page: 'predict', sub: 'ret' }, { t: 'منبع داده', page: 'predict', sub: 'src' }] },
];
const SYS = {
  home: { id: 'home', ic: 'home', t: 'خانه', d: 'همه‌ی کار یک ویدیو در یک پنجره.', tabs: [{ t: 'خانه', page: 'home' }] },
  settings: { id: 'settings', ic: 'gear', t: 'تنظیمات', d: 'پوشه‌ها، VoiceStudio، مدل هر کار و سهمیه‌ی روزانه، کلیدها و کتابخانه.',
    tabs: [{ t: 'Trilomo', page: 'settings' }, { t: 'مدل‌ها و سهمیه', page: 'models' }, { t: 'کلیدها و کتابخانه', page: 'cx', sub: 'settings' }, { t: 'استودیو لومو', eng: 'ms', click: '[data-t=set]' }] },
  health: { id: 'health', ic: 'pulse', t: 'سلامت سیستم', d: 'موتورها، ادوبی، گزارش‌ها و چک‌لیست «هیچ چیز کم نشود».', tabs: [{ t: 'وضعیت', page: 'health' }] },
};
SYS.projects = { id: 'projects', ic: 'folder', t: 'پروژه‌ها', sub: 'هر ویدیو یک پوشه', d: 'هر ویدیو یک پوشه با وضعیت همه‌ی مرحله‌ها؛ اپیزودهای ساخته‌شده فقط وصل می‌شوند، جابه‌جا نمی‌شوند.',
  tabs: [{ t: 'پروژه‌ی فعال', page: 'projects', sub: 'active' }, { t: 'همه‌ی پروژه‌ها', page: 'projects', sub: 'all' }] };
SYS.auto = { id: 'auto', ic: 'bolt', t: 'مسیر خودکار ⚡', sub: 'با ایستگاه یا تمام‌خودکار', d: 'همه‌ی ایستگاه‌ها پشت سر هم: اسکریپت، صدا، تصویر، Whisper، کارگردانی، لومو، رندر، کنترل کیفیت و متن انتشار. با ایستگاه (هر جا بخواهی می‌ایستد) یا تمام‌خودکار (از موضوع تا فایل نهایی، بدون توقف).',
  tabs: [{ t: 'ایستگاه‌ها', page: 'auto' }] };
const ALL = () => [SYS.home, SYS.projects, SYS.auto, ...STAGES, ...TOOLS, SYS.settings, SYS.health, ...(SYS.guide ? [SYS.guide] : [])];
const HOOK = {};      // filled by projects.js (phase 2)
const byId = id => ALL().find(x => x.id === id) || SYS.home;

const PHASES = {
  ps: { ic: 'brush', title: 'فتوشاپ زنده', phase: 3, app: 'ps',
    feats: [
      ['بدون نصب پلاگین', 'Trilomo از راه COM ویندوز اسکریپت را داخل همان فتوشاپ باز اجرا می‌کند.'],
      ['📤 بفرست به فتوشاپ', 'هر شات استوری‌بورد با یک کلیک در فتوشاپ باز می‌شود؛ PSD در پوشه‌ی پروژه.'],
      ['جدا کردن سوژه و پاک‌سازی', 'Select Subject، حذف پس‌زمینه، اکشن‌های خودت روی چند شات با هم.'],
      ['یکدست کردن رنگ', 'هماهنگی رنگ شات‌ها با پالت Pinicore.'],
      ['دیدن زنده', 'هر بار Save کنی، تصویر در استوری‌بورد و تایم‌لاین به‌روز می‌شود.'],
      ['تامبنیل', 'قالب تامبنیل با جای متن بولد؛ خروجی 1280×720.']],
    now: [['استوری‌بورد و تصویرها', 'board', 0], ['کتابخانه‌ی ساخته‌های من', 'board', 2]] },
  ae: { ic: 'spark', title: 'افتر افکت (غیر از لومو)', phase: 5, app: 'ae',
    feats: [
      ['پنل «Trilomo Bridge»', 'پنل کوچک دوم با همان روش امن پنل لومو؛ پنل استودیو لومو دست نمی‌خورد.'],
      ['کامپ از استوری‌بورد', 'هر شات یک لایه با زمان درست روی صدا.'],
      ['حرکت دوربین', 'Ken Burns و پارالاکس دو لایه، خودکار.'],
      ['کپشن تک‌کلمه‌ای بولد', 'از زمان‌بندی Whisper، با فونت و رنگ قالب.'],
      ['رندر پس‌زمینه', 'با aerender، بدون قفل شدن افتر.']],
    now: [['لومو در افتر ', 'mascot', 0], ['کارگردان Gemini', 'mascot', 1]] },
  pr: { ic: 'film', title: 'پریمیر زنده', phase: 4, app: 'pr',
    feats: [
      ['پنل پریمیر', 'نصب خودکار با یک کلیک؛ روی پریمیر ۲۰۲۷ کار می‌کند.'],
      ['ساخت سکانس مستقیم', 'همان منطق راف‌کات هسته، ولی مستقیم داخل پروژه‌ی باز؛ دیگر Import دستی XML لازم نیست.'],
      ['Binهای مرتب', 'صدا، شات، میم، SFX، موسیقی و لومو هر کدام در Bin خودش.'],
      ['کپشن', 'SRT به‌صورت Caption track.'],
      ['خروجی', 'با Media Encoder، پریست Shorts و بلند.']],
    now: [['راف‌کات XML + SRT', 'edit', 3]] },
  qc: { ic: 'check', title: 'کنترل کیفیت', phase: 6, app: '',
    feats: [
      ['طول و ریتم', 'Shorts بین ۴۲ تا ۶۲ ثانیه؛ حداقل ۱۵ کات در دقیقه.'],
      ['بلندی صدا', 'بین ۱۵٫۲− و ۱۲٫۸− LUFS.'],
      ['امتیاز QC', 'match×0.45 + prompt×0.3 + clean×0.25؛ زیر ۵ دوباره ساخته می‌شود.'],
      ['چک‌لیست YPP', 'محتوای قالبی بدون قوس داستانی (قانون ۱۶ جولای ۲۰۲۶)، افشای محتوای مصنوعی.']],
    now: [['آزمایشگاه اسکریپت', 'script', 0]] },
  export: { ic: 'rocket', title: 'خروجی و انتشار', phase: 6, app: '',
    feats: [
      ['خروجی نهایی', 'از پریمیر یا افتر با پریست درست.'],
      ['تامبنیل در فتوشاپ', 'با متن بولد و چهره‌ی لومو.'],
      ['متن یوتیوب', 'عنوان، توضیحات، تگ‌ها و Credits کامل.'],
      ['بدون آپلود خودکار', 'طبق قانون قبلی، آپلود را خودت انجام می‌دهی.']],
    now: [['Credits برای یوتیوب', 'export', 2]] },
};

/* ------------------------------------------------------------------ state */
const S = { view: 'home', tab: 0, st: null, frames: {}, ready: {}, pend: {}, lastOn: {}, cfg: null };
try { const l = JSON.parse(localStorage.getItem('trilomo-last') || '{}'); if (l.view) { S.view = l.view; S.tab = l.tab || 0; } } catch (e) { }

const PORT = k => (S.st && S.st.cfg.ports[k]) || { mv: 8701, ms: 8702, vs: 8703 }[k];
const HUB_ORIGIN = location.origin;

/* ------------------------------------------------------------------ sidebar */
function navItem(x, isStage) {
  const st = stageDot(x);
  const ps = HOOK.navState ? HOOK.navState(x) : '';
  return `<button class="navi${S.view === x.id ? ' on' : ''}${ps ? ' ps-' + ps : ''}" data-go="${x.id}" title="${esc(x.t)}">
    ${isStage ? `<span class="num">${fa(x.n)}</span>` : ic(x.ic)}
    <span class="nt"><b>${esc(x.t)}</b><small>${esc(x.sub || '')}</small></span>
    <i class="dot ${st}"></i></button>`;
}
function renderNav() {
  $('#nav').innerHTML =
    navItem(SYS.home, false) + navItem(SYS.projects, false) + navItem(SYS.auto, false) +
    `<div class="nsec">مسیر ساخت ویدیو</div>` + STAGES.map(s => navItem(s, true)).join('') +
    `<div class="nsec">ابزارها</div>` + TOOLS.map(s => navItem(s, false)).join('');
  $$('.sidefoot .navi').forEach(b => b.classList.toggle('on', b.dataset.go === S.view));
}
function engOn(k) {
  const e = S.st && S.st.engines;
  if (!e) return false;
  if (k === 'mv') return e.memevault.state === 'on';
  if (k === 'ms') return e.mascot.state === 'on';
  if (k === 'vs') return e.voicestudio.state === 'on';
  return false;
}
function stageDot(x) {
  if (x.soon) return 'soon';
  const engs = [...new Set((x.tabs || []).map(t => t.eng || (t.page === 'voice' ? 'vs' : t.page === 'cx' ? 'mv' : '')).filter(Boolean))];
  if (!engs.length || !S.st) return '';
  const on = engs.filter(engOn).length;
  return on === engs.length ? 'on' : on ? 'warn' : 'bad';
}

/* ------------------------------------------------------------------ navigation */
function go(id, tab = 0, push = true) {
  const x = byId(id);
  S.view = x.id; S.tab = Math.min(tab, x.tabs.length - 1);
  try { localStorage.setItem('trilomo-last', JSON.stringify({ view: S.view, tab: S.tab })); } catch (e) { }
  renderNav(); renderHead(); showTab();
}
function renderHead() {
  const x = byId(S.view);
  $('#shNum').innerHTML = x.n ? fa(x.n) : ic(x.ic);
  $('#shTitle').textContent = x.t;
  $('#shDesc').textContent = x.d || '';
  $('#tabs').innerHTML = x.tabs.length > 1 ? x.tabs.map((t, i) => `<button class="tab${i === S.tab ? ' on' : ''}" data-tab="${i}">${esc(t.t)}${t.eng ? `<i class="dot ${engOn(t.eng) ? 'on' : 'bad'}" style="width:6px;height:6px"></i>` : ''}</button>`).join('') : '';
  const tab = x.tabs[S.tab];
  $('#crumb').innerHTML = x.id === 'home' ? '' : `<span class="sep">/</span>${x.n ? `<span>مرحله‌ی ${fa(x.n)}</span><span class="sep">›</span>` : ''}<b>${esc(x.t)}</b>${x.tabs.length > 1 ? `<span class="sep">›</span><span>${esc(tab.t)}</span>` : ''}`;
  $('#stagehead').classList.toggle('compact', !!tab.eng || tab.page === 'director');
  $('#stagehead').classList.toggle('dirmode', tab.page === 'director');
  HOOK.head && HOOK.head();
}
function showTab() {
  const x = byId(S.view), t = x.tabs[S.tab];
  $$('.page').forEach(p => p.classList.remove('on'));
  $$('#frames iframe').forEach(f => f.classList.remove('on'));
  $('#frames').classList.toggle('hide', !t.eng);
  $('#offline').classList.add('hide');
  if (t.page) {
    const pg = $('#pg-' + t.page);
    pg.classList.add('on');
    PAGES[t.page] && PAGES[t.page](pg, t);
    return;
  }
  const f = ensureFrame(t.eng, t.hash);
  f.classList.add('on');
  const msg = { side: !!t.side, hash: t.hash, call: t.call, click: t.click };
  if (S.ready[t.eng]) sendNav(t.eng, msg); else S.pend[t.eng] = msg;
  checkOffline();
}
function ensureFrame(eng, hash) {
  if (S.frames[eng]) return S.frames[eng];
  const f = document.createElement('iframe');
  f.dataset.eng = eng;
  f.allow = 'autoplay; clipboard-read; clipboard-write; microphone; fullscreen';
  // v0.9: open straight on the page you asked for (never via the dossier dashboard)
  f.src = `http://127.0.0.1:${PORT(eng)}/` + (hash || '');
  $('#frames').appendChild(f);
  S.frames[eng] = f;
  return f;
}
function post(eng, m) {
  const f = S.frames[eng];
  if (f && f.contentWindow) f.contentWindow.postMessage(m, `http://127.0.0.1:${PORT(eng)}`);
}
function sendNav(eng, m) {
  post(eng, { t: 'theme', v: document.documentElement.getAttribute('data-theme') });
  if (m.hash) post(eng, { t: 'nav', hash: m.hash });
  if (m.call) setTimeout(() => post(eng, { t: 'call', fn: m.call }), 120);
  if (m.click) setTimeout(() => post(eng, { t: 'click', sel: m.click.split(',').pop() }), 150);
}
window.addEventListener('message', ev => {
  const m = ev.data || {};
  if (!m.e || !/^http:\/\/127\.0\.0\.1:\d+$/.test(ev.origin)) return;
  if (m.t === 'ready') {
    S.ready[m.e] = true;
    const x = byId(S.view), t = x.tabs[S.tab];
    const p = S.pend[m.e] || (t.eng === m.e ? { side: !!t.side, hash: t.hash } : { hash: '' });
    delete S.pend[m.e];
    sendNav(m.e, p);
  }
  if (m.t === 'palette') openPal();
  if (m.t === 'route') followRoute(m.e, m.hash || '');
});
/* v0.9: a link inside an engine page moved it to another page -> Trilomo's sidebar / header follow (one system, no "where am I?") */
function followRoute(eng, hash) {
  const h = (hash.split('?')[0] || '').replace(/^#\/?/, '#/');
  const x = byId(S.view), t = x.tabs[S.tab];
  if (!t || t.eng !== eng || !h || h === '#/') return;          // the frame is not the one you are looking at
  if ((t.hash || '') === h) return;
  for (const y of ALL()) {
    const i = y.tabs.findIndex(tt => tt.eng === eng && tt.hash === h && !tt.call && !tt.click);
    if (i >= 0) {
      S.view = y.id; S.tab = i;
      try { localStorage.setItem('trilomo-last', JSON.stringify({ view: S.view, tab: S.tab })); } catch (e) { }
      renderNav(); renderHead();
      return;
    }
  }
}

/* old logs (written before the merge) still carry the old product names: show them with today's names */
const oldNames = t => String(t || '').replace(/MemeVault/gi, 'هسته‌ی محتوا').replace(/Mascot ?Studio/gi, 'استودیو لومو');

/* ------------------------------------------------------------------ engine offline cover */
const ENGINFO = {
  mv: { key: 'memevault', name: 'هسته‌ی محتوا', big: '📚', what: 'اسکریپت، استوری‌بورد، روبات Flow، کتابخانه و راف‌کات' },
  ms: { key: 'mascot', name: 'استودیو لومو', big: '🦐', what: 'لومو، لیپ‌سینک، کارگردان و اتصال زنده به افتر' },
  vs: { key: 'voicestudio', name: 'VoiceStudio', big: '🎙️', what: 'صدای راوی و لومو با VoxCPM2' },
};
function checkOffline() {
  const x = byId(S.view), t = x.tabs[S.tab];
  const box = $('#offline');
  if (!t.eng || !S.st) { box.classList.add('hide'); return; }
  const I = ENGINFO[t.eng], e = S.st.engines[I.key];
  let show = e.state !== 'on', html = '';
  if (t.eng === 'vs' && e.state === 'on' && !e.has_ui) {
    show = true;
    html = `<div class="offcard"><div class="big">🎛️</div><h2>VoiceStudio روشن است، ولی صفحه‌ی وب ندارد</h2>
      <p>نسخه‌ی دسکتاپ VoiceStudio رابطش را فقط در پنجره‌ی خودش نشان می‌دهد. همه‌ی کارهای صدا از تب «صدای سریع» و «رندر اپیزود» انجام می‌شود. اگر نسخه‌ی وب (Docker) را اجرا کنی، رابط کاملش همین‌جا می‌آید.</p>
      <div class="row"><button class="btn pri" data-act="goVoice">${ic('mic')} صدای سریع</button></div></div>`;
  } else if (show) {
    const nf = e.found === false;
    const st = { off: 'خاموش است', starting: 'در حال روشن شدن…', crashed: 'متوقف شد' }[e.state] || 'در دسترس نیست';
    const busy = e.busy_by === 'mascot' ? `<p class="muted">پورت ${fa(e.port)} را استودیو لومو گرفته است. Trilomo می‌تواند هسته‌ی محتوا را به یک پورت آزاد ببرد (پشتیبان تنظیمات قبلی نگه داشته می‌شود).</p><div class="row" style="margin-bottom:10px"><button class="btn teal" data-act="fixport">جابه‌جایی پورت هسته‌ی محتوا</button></div>` : '';
    html = `<div class="offcard"><div class="big">${e.state === 'starting' ? '<div class="spinner" style="width:44px;height:44px;margin:auto;border-width:4px"></div>' : I.big}</div>
      <h2>${I.name} ${nf ? 'پیدا نشد' : st}</h2>
      <p>${nf ? `پوشه‌ی ${I.name} را نشان بده تا Trilomo خودش روشنش کند.` : `این بخش (${I.what}) با ${I.name} کار می‌کند.`}</p>${busy}
      <div class="row">
        ${nf ? `<button class="btn pri" data-act="pick" data-k="${I.key}">${ic('folder')} انتخاب پوشه</button>` :
          t.eng === 'vs' && !e.exe ? `<button class="btn pri" data-go2="settings">${ic('gear')} تنظیم VoiceStudio</button>` :
          `<button class="btn pri" data-act="start" data-k="${I.key}" ${e.state === 'starting' ? 'disabled' : ''}>${ic('play')} روشن کن</button>`}
        <button class="btn" data-go2="health">${ic('pulse')} گزارش</button>
      </div>
      ${t.eng === 'vs' ? '<p class="faint" style="margin-top:14px;font-size:12px">VoiceStudio را باز کن (یا مسیر برنامه‌اش را در تنظیمات بده تا Trilomo خودش بازش کند).</p>' : ''}
      ${e.state === 'crashed' ? `<pre class="log" id="offLog">…</pre>` : ''}</div>`;
    if (e.state === 'crashed') api('/api/log?e=' + I.key).then(r => { const l = $('#offLog'); if (l) l.textContent = r.text.split('\n').slice(-18).join('\n'); });
  }
  if (show) { if (box.dataset.sig !== html.length + t.eng) { box.innerHTML = html; box.dataset.sig = html.length + t.eng; } box.classList.remove('hide'); }
  else box.classList.add('hide');
  // came back on: reload the frame once so it shows the real page
  const was = S.lastOn[t.eng];
  S.lastOn[t.eng] = !show;
  if (!show && was === false && S.frames[t.eng]) { S.ready[t.eng] = false; S.pend[t.eng] = { side: !!t.side, hash: t.hash }; S.frames[t.eng].src = S.frames[t.eng].src; }
}
document.addEventListener('click', async ev => {
  const g = ev.target.closest('[data-go]');
  if (g) { go(g.dataset.go, +(g.dataset.tab || 0)); return; }
  const g2 = ev.target.closest('[data-go2]');
  if (g2) { go(g2.dataset.go2, +(g2.dataset.tab || 0)); return; }
  const tb = ev.target.closest('.tab[data-tab]');
  if (tb) { go(S.view, +tb.dataset.tab); return; }
  const a = ev.target.closest('[data-act]');
  if (!a) return;
  const act = a.dataset.act, k = a.dataset.k;
  if (act === 'start' || act === 'stop' || act === 'restart') {
    a.disabled = true;
    const r = await api('/api/engine', { e: k, do: act });
    if (!r.ok) toast(({ notfound: 'پوشه پیدا نشد؛ از تنظیمات انتخابش کن', portbusy: 'پورت اشغال است', noexe: 'مسیر VoiceStudio را در تنظیمات بده' })[r.err] || ('خطا: ' + (r.err || '')));
    else toast(act === 'stop' ? 'خاموش شد' : 'در حال روشن شدن…');
    setTimeout(poll, 600); setTimeout(poll, 2500);
  }
  if (act === 'fixport') { const r = await api('/api/mv/fixport', {}); toast(r.ok ? 'هسته‌ی محتوا دوباره روشن می‌شود' : 'نشد: ' + r.err); setTimeout(poll, 1500); }
  if (act === 'pick') pickInto(k === 'memevault' ? 'memevault_dir' : 'mascot_dir', true);
  if (act === 'goVoice') go('voice', 0);
  if (act === 'open') api('/api/open', { what: k }).then(r => { if (!r.ok) toast('پوشه پیدا نشد'); else if (!S.st.win) toast(r.path); });
});

/* ------------------------------------------------------------------ pages */
const PAGES = {};

PAGES.home = pg => {
  const st = S.st;
  const e = st ? st.engines : null;
  const on = e ? ['memevault', 'mascot', 'voicestudio'].filter(k => e[k].state === 'on').length : 0;
  pg.innerHTML = `
  <section class="hero">
    <div class="hero-scene" aria-hidden="true"></div>
    <div class="hero-copy">
      <h2>از ایده تا آپلود، همه‌ی کار ویدیوهای Trilomo در یک پنجره</h2>
      <p>اسکریپت، صدا، تصویر، لومو و تدوین، با کمک هوش مصنوعی و وصل به فتوشاپ، افتر و پریمیر. موتورها همان برنامه‌های امتحان‌پس‌داده‌ی خودت هستند و چیزی از آن‌ها کم نشده</p>
      <div class="row hero-act">
        <button class="btn pri" data-go="script">${ic('pen')} شروع اسکریپت تازه</button>
        <button class="btn" data-go="auto">${ic('bolt')} ویدیوی تمام‌خودکار</button>
      </div>
      <div class="hero-links">
        <button data-go="board">${ic('image')} استوری‌بورد</button>
        <button data-go="voice">${ic('mic')} صدای سریع</button>
        <button data-go="mascot">${ic('lumo')} استودیو لومو</button>
        <button data-go="edit">${ic('film')} کارگردان و تدوین</button>
      </div>
    </div>
    <dl class="hero-stats">
      <div><dt>موتور روشن</dt><dd>${fa(on)}<span>/${fa(3)}</span></dd></div>
      <div><dt>کلید Gemini</dt><dd>${st ? fa(st.gemini_keys) : '–'}</dd></div>
      <div><dt>مشترک · ${esc(st && st.mv_phase || 'P0')}</dt><dd>${st ? fa(st.mv_subs || 0) : '–'}</dd></div>
      <div><dt>برنامه‌ی ادوبی باز</dt><dd>${adobeCount()}</dd></div>
    </dl>
  </section>

  <div class="sect-t"><h3>مسیر ساخت ویدیو</h3><span class="line"></span><span class="faint" style="font-size:12px">روی هر مرحله بزن</span></div>
  <div class="grid g5">${STAGES.map(s => {
    const d = stageDot(s);
    const pill = s.soon ? `<span class="pill soon">فاز ${fa(s.soon)}</span>${s.tabs.some(t => t.eng) ? '<span class="pill ok">بخشی آماده</span>' : ''}` :
      d === 'on' ? '<span class="pill ok">آماده</span>' : d === 'warn' ? '<span class="pill warn">بخشی روشن</span>' : '<span class="pill bad">موتور خاموش</span>';
    return `<button class="stagecard${s.soon ? ' soon' : ''}" data-go="${s.id}">
      <div class="top"><span class="n">${fa(s.n)}</span>${ic(s.ic)}<b>${esc(s.t)}</b></div>
      <p>${esc(s.d)}</p><div class="foot">${pill}</div></button>`;
  }).join('')}</div>

  <div id="homeProj"></div>
  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>اپیزودهای ساخته‌شده</h3><p class="sub">آخرین اپیزودهای ساخته‌شده؛ هر کدام را می‌توانی با یک کلیک پروژه کنی (فقط وصل می‌شود، چیزی جابه‌جا نمی‌شود)</p><div id="recentList" class="grid" style="gap:8px"><div class="gen-wait"><span class="spinner"></span>…</div></div></div>
    <div class="card"><h3>موتورها و ادوبی</h3><p class="sub">برای جزئیات و گزارش‌ها روی «سلامت سیستم» بزن</p><div id="homeEng"></div></div>
  </div>`;
  drawHomeEng();
  HOOK.home && HOOK.home();
  api('/api/recent').then(r => {
    const l = $('#recentList'); if (!l) return;
    l.innerHTML = r.items.length ? r.items.slice(0, 6).map(x => `<div class="recent" data-go="script"><span class="rid">${esc(x.id)}</span><b>${esc(x.title)}</b>
      ${x.has.wav ? '<span class="pill ok">صدا</span>' : ''}${x.has.xml ? '<span class="pill ok">راف‌کات</span>' : ''}<span class="faint" style="font-size:11px">${ago(x.mtime)}</span>${HOOK.recentBtn ? HOOK.recentBtn(x) : ''}</div>`).join('')
      : '<p class="muted" style="margin:0">هنوز اپیزودی نیست. از «اسکریپت» شروع کن.</p>';
  }).catch(() => { });
};
function ago(t) {
  const s = Date.now() / 1000 - t;
  if (s < 3600) return fa(Math.max(1, Math.round(s / 60))) + ' دقیقه پیش';
  if (s < 86400) return fa(Math.round(s / 3600)) + ' ساعت پیش';
  return fa(Math.round(s / 86400)) + ' روز پیش';
}
function adobeCount() { const a = S.st && S.st.adobe; if (!a || !a.win) return '–'; return fa(['ps', 'ae', 'pr'].filter(k => a[k].running).length); }
function drawHomeEng() {
  const b = $('#homeEng'); if (!b || !S.st) return;
  const e = S.st.engines, a = S.st.adobe;
  const row = (dot, name, meta) => `<div class="row" style="padding:6px 0;border-bottom:1px dashed var(--line)"><i class="dot ${dot}"></i><b style="font-size:13px">${name}</b><span class="grow"></span><span class="faint" style="font-size:12px">${meta}</span></div>`;
  b.innerHTML =
    row(dotOf(e.memevault.state), 'هسته‌ی محتوا', e.memevault.version ? 'v' + e.memevault.version : stTxt(e.memevault.state)) +
    row(dotOf(e.mascot.state), 'استودیو لومو', (e.mascot.version ? 'v' + e.mascot.version + ' · ' : '') + panelTxt(e.mascot.panel)) +
    row(dotOf(e.voicestudio.state), 'VoiceStudio', stTxt(e.voicestudio.state) + (e.voicestudio.device ? ' · ' + e.voicestudio.device : '')) +
    ['ps', 'ae', 'pr'].map(k => row(a.win ? (a[k].running ? 'on' : a[k].installed.length ? '' : 'bad') : '', a[k].title + ' ' + (a[k].installed.slice(-1)[0] || ''), !a.win ? 'فقط ویندوز' : a[k].running ? 'باز است' : a[k].installed.length ? 'بسته' : 'نصب نیست')).join('');
}
const dotOf = s => s === 'on' ? 'on' : s === 'starting' ? 'busy' : s === 'crashed' ? 'bad' : '';
const stTxt = s => ({ on: 'روشن', off: 'خاموش', starting: 'در حال روشن شدن', crashed: 'متوقف شد' })[s] || s;
const panelTxt = p => ({ ok: 'پنل افتر وصل', busy: 'افتر مشغول', closed: 'پنل افتر بسته', off: 'افتر وصل نیست', never: 'افتر وصل نشده' })[p] || '';

/* ---- quick voice */
const STYLE_PRESETS = {
  narrator: [['خشک و بی‌حوصله', 'dry, unimpressed, deadpan'], ['تند و بُرنده', 'sharp, impatient, sarcastic'], ['مهربان (گاهی)', 'warm, gentle, a little reluctant'], ['مستندی', 'calm documentary narrator']],
  lumo: [['ساده و ذوق‌زده', 'naive, excited, high energy'], ['کنجکاو', 'curious, wide-eyed'], ['ناراحت', 'sad, small voice'], ['خجالتی', 'shy, giggly']],
  custom: [['آرام', 'calm, soft'], ['هیجانی', 'energetic, upbeat'], ['جدی', 'serious, low']],
};
const VS = { spk: 'narrator', busy: false, data: null };
PAGES.voice = async pg => {
  if (!pg.dataset.built) {
    pg.dataset.built = 1;
    pg.innerHTML = `<div class="vwrap">
      <div class="card" id="vForm"><div class="gen-wait"><span class="spinner"></span>اتصال به VoiceStudio…</div></div>
      <div class="card"><div class="row" style="margin-bottom:10px"><h3 style="margin:0">تیک‌ها</h3><span class="grow"></span>
        <button class="btn sm ghost" data-act="open" data-k="voices">${ic('folder')} پوشه</button></div><div id="vHist"></div></div></div>`;
  }
  let r;
  try { r = await api('/api/vs/voices'); } catch (e) { r = { ok: false }; }
  VS.data = r;
  drawVoiceForm();
  drawHist();
};
function drawVoiceForm() {
  const f = $('#vForm'); if (!f) return;
  const r = VS.data;
  if (!r || !r.ok) {
    const e = S.st && S.st.engines.voicestudio;
    f.innerHTML = `<div style="text-align:center;padding:18px 6px"><div style="font-size:40px">🎙️</div><h3>VoiceStudio باز نیست</h3>
      <p class="sub">برنامه‌ی VoiceStudio را باز کن؛ Trilomo خودش وصل می‌شود (${esc(e ? e.url : 'http://127.0.0.1:3900')}).</p>
      <div class="row" style="justify-content:center">${e && e.exe ? `<button class="btn pri" data-act="start" data-k="voicestudio">${ic('play')} باز کردن VoiceStudio</button>` : `<button class="btn pri" data-go2="settings">${ic('gear')} مسیر VoiceStudio</button>`}
      <button class="btn" onclick="PAGES.voice($('#pg-voice'))">${ic('refresh')} دوباره</button></div></div>`;
    return;
  }
  const vid = VS.spk === 'narrator' ? r.narrator : VS.spk === 'lumo' ? (r.lumo || r.narrator) : (VS.custom || (r.voices[0] || {}).id || '');
  const vname = id => (r.voices.find(v => v.id === id) || {}).name || id || '— انتخاب نشده —';
  f.innerHTML = `
    <h3>صدای سریع</h3><p class="sub">یک جمله یا یک پاراگراف؛ با پروفایل‌های صدای خودت در VoiceStudio. برای کل اپیزود از «رندر اپیزود» استفاده کن (با کنترل Whisper).</p>
    <div class="spk">
      <button data-spk="narrator" class="${VS.spk === 'narrator' ? 'on' : ''}"><b>راوی</b><small>${esc(vname(r.narrator))}</small></button>
      <button data-spk="lumo" class="${VS.spk === 'lumo' ? 'on' : ''}"><b>لومو</b><small>${esc(vname(r.lumo || r.narrator))}</small></button>
      <button data-spk="custom" class="${VS.spk === 'custom' ? 'on' : ''}"><b>دلخواه</b><small>هر صدایی</small></button>
    </div>
    ${VS.spk === 'custom' || !vid ? `<div class="field"><label>صدا</label><select class="inp" id="vVoice">${r.voices.map(v => `<option value="${esc(v.id)}" ${v.id === vid ? 'selected' : ''}>${esc(v.name)}${v.lang ? ' · ' + esc(v.lang) : ''}</option>`).join('')}</select>
      ${!r.voices.length ? '<span class="hint">هیچ پروفایل صدایی در VoiceStudio نیست؛ اول در VoiceStudio صدایت را کلون کن.</span>' : ''}${VS.spk !== 'custom' && !vid ? '<span class="hint">پروفایل این گوینده در تنظیمات › کلیدها (VoiceStudio) مشخص نشده؛ فعلاً از این فهرست انتخاب کن.</span>' : ''}</div>` : ''}
    <div class="field"><label>حالت گفتن (دستور سبک)</label>
      <div class="chips" style="margin-bottom:6px">${STYLE_PRESETS[VS.spk].map(([l, v]) => `<button class="chip" data-style="${esc(v)}">${esc(l)}</button>`).join('')}</div>
      <input class="inp ltr" id="vStyle" placeholder="e.g. dry, unimpressed, deadpan" value="${esc(VS.style || '')}"></div>
    <div class="field"><label>متن</label><textarea class="inp" id="vText" dir="auto" placeholder="Okay. So octopuses have three hearts. Two of them stop when it swims. Relatable.">${esc(VS.text || '')}</textarea></div>
    <div class="row">
      <div class="field" style="margin:0;width:120px"><label>Seed</label><input class="inp ltr" id="vSeed" placeholder="تصادفی" value="${esc(VS.seed || '')}"></div>
      ${r.models && r.models.length > 1 ? `<div class="field" style="margin:0;width:170px"><label>موتور</label><select class="inp" id="vModel">${r.models.map(m => `<option ${m === r.engine ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>` : ''}
      <span class="grow"></span>
      <button class="btn pri" id="vGo" style="height:40px;margin-top:22px">${ic('mic')} بساز <kbd style="background:transparent;border-color:rgba(0,0,0,.2);color:inherit">Ctrl ↵</kbd></button>
    </div>
    <div id="vWait" class="gen-wait hide" style="margin-top:12px"><span class="spinner"></span><span>در حال ساخت… (VoxCPM2 روی کارت گرافیک)</span></div>`;
  f.onclick = ev => {
    const s = ev.target.closest('[data-spk]');
    if (s) { saveVoiceInputs(); VS.spk = s.dataset.spk; drawVoiceForm(); return; }
    const c = ev.target.closest('[data-style]');
    if (c) { $('#vStyle').value = c.dataset.style; return; }
    if (ev.target.closest('#vGo')) speak();
  };
  $('#vText').onkeydown = e => { if (e.key === 'Enter' && e.ctrlKey) speak(); };
  const vv = $('#vVoice'); if (vv) vv.onchange = () => { VS.custom = vv.value; };
}
function saveVoiceInputs() {
  VS.text = ($('#vText') || {}).value || VS.text; VS.style = ($('#vStyle') || {}).value ?? VS.style; VS.seed = ($('#vSeed') || {}).value ?? VS.seed;
}
async function speak(again) {
  if (VS.busy) return;
  const r = VS.data;
  saveVoiceInputs();
  const vv = $('#vVoice');
  const voice = again ? again.voice : (vv ? vv.value : VS.spk === 'narrator' ? r.narrator : (r.lumo || r.narrator));
  const text = again ? again.text : VS.text;
  if (!text || !text.trim()) { toast('متن را بنویس'); return; }
  VS.busy = true; $('#vWait') && $('#vWait').classList.remove('hide'); $('#vGo') && ($('#vGo').disabled = true);
  try {
    const res = await api('/api/vs/speak', { text, voice, style: again ? again.style : VS.style, seed: again ? '' : VS.seed, model: ($('#vModel') || {}).value, label: again ? again.voice : VS.spk });
    if (!res.ok) toast({ notext: 'متن خالی است', novoice: 'صدا انتخاب نشده', offline: 'VoiceStudio جواب نداد', badaudio: 'VoiceStudio صدای درستی برنگرداند' }[res.err] || ('خطا: ' + res.err + ' ' + (res.msg || '')), 4000);
    else toast(`ساخته شد · ${fa(res.sec || 0)} ثانیه`);
  } catch (e) { toast('خطای اتصال'); }
  VS.busy = false; $('#vWait') && $('#vWait').classList.add('hide'); $('#vGo') && ($('#vGo').disabled = false);
  drawHist();
}
async function drawHist() {
  const h = $('#vHist'); if (!h) return;
  const r = await api('/api/vs/history');
  h.innerHTML = r.items.length ? r.items.slice(0, 40).map(x => `<div class="take">
    <div class="tt" dir="auto">${esc(x.text)}</div>
    <audio controls preload="none" src="/api/vs/audio?f=${encodeURIComponent(x.file)}"></audio>
    <div class="tm"><span class="pill">${esc(x.voice)}</span>${x.style ? `<span class="pill" dir="ltr">${esc(x.style)}</span>` : ''}<span>${fa(x.sec || 0)} ثانیه</span><span>seed ${esc(x.seed ?? '—')}</span><span class="grow"></span>
      <button class="btn sm ghost" data-again='${esc(JSON.stringify({ text: x.text, voice: x.voice, style: x.style }))}' title="یک تیک دیگر">${ic('refresh')}</button>
      <button class="btn sm ghost" data-copy="${esc(x.file)}" title="کپی نام فایل">${ic('copy')}</button>
      <button class="btn sm ghost" data-del="${esc(x.file)}" title="حذف">${ic('trash')}</button></div></div>`).join('')
    : '<p class="muted" style="margin:0">هنوز تیکی نساخته‌ای.</p>';
  h.onclick = async ev => {
    const a = ev.target.closest('[data-again]'); if (a) return speak(JSON.parse(a.dataset.again));
    const c = ev.target.closest('[data-copy]'); if (c) { try { await navigator.clipboard.writeText(c.dataset.copy); toast('کپی شد'); } catch (e) { toast(c.dataset.copy); } return; }
    const d = ev.target.closest('[data-del]'); if (d) { await api('/api/vs/delete', { f: d.dataset.del }); drawHist(); }
  };
}

/* ---- phase pages */
PAGES.phase = (pg, t) => {
  const P = PHASES[t.phase];
  const a = S.st && S.st.adobe, app = P.app && a ? a[P.app] : null;
  const appLine = !app ? '' : !a.win ? '<span class="pill">وضعیت ادوبی فقط روی ویندوز دیده می‌شود</span>' :
    `<span class="pill ${app.running ? 'ok' : app.installed.length ? '' : 'bad'}">${esc(app.title)} ${esc(app.installed.join('، ') || '')} · ${app.running ? 'باز است' : app.installed.length ? 'بسته است' : 'نصب نیست'}</span>`;
  pg.innerHTML = `<div class="phase-hero"><div class="bigic">${ic(P.ic)}</div><div><h2 style="margin:0;font-size:21px">${esc(P.title)}</h2>
    <div class="row" style="margin-top:6px"><span class="pill soon">فاز ${fa(P.phase)} از نقشه</span>${appLine}</div></div></div>
    <div class="grid g2"><div class="card"><h3>چه چیزی می‌آید</h3><p class="sub">طبق نقشه‌ی Trilomo؛ هر فاز یک بسته‌ی جدا و قابل‌استفاده است.</p>
      ${P.feats.map(([b, d]) => `<div class="feat">${ic('spark')}<div><b>${esc(b)}</b><p>${esc(d)}</p></div></div>`).join('')}</div>
    <div class="card"><h3>همین حالا</h3><p class="sub">این کارها از امروز داخل Trilomo انجام می‌شوند:</p>
      ${P.now.map(([b, s, i]) => `<button class="recent" style="width:100%;margin-bottom:8px" data-go="${s}" data-tab="${i}">${ic('arrow')}<b>${esc(b)}</b><span class="faint" style="font-size:11px">${esc(byId(s).t)}</span></button>`).join('')}</div></div>`;
};

/* ---- settings */
PAGES.settings = async pg => {
  const c = await api('/api/config');
  S.cfg = c;
  S.core = await api('/api/core/info').catch(() => null);
  const e = S.st ? S.st.engines : {};
  const native = S.st && S.st.native;
  const pathField = (k, label, hint, found) => `<div class="field"><label>${label}</label><div class="row" style="flex-wrap:nowrap">
    <input class="inp ltr" data-k="${k}" value="${esc(c[k] || '')}" placeholder="${esc(found || 'خودکار پیدا می‌شود')}">
    ${native ? `<button class="btn" data-pick="${k}">${ic('folder')}</button>` : ''}</div><span class="hint">${hint}</span></div>`;
  const sw = (k, on, label, hint) => `<div class="row" style="padding:8px 0;border-bottom:1px dashed var(--line);flex-wrap:nowrap"><div class="switch ${on ? 'on' : ''}" data-sw="${k}"></div><div><b style="font-size:13px">${label}</b><div class="faint" style="font-size:11.5px">${hint}</div></div></div>`;
  pg.innerHTML = `<div class="grid g2">
    <div class="card"><h3>مسیر برنامه‌ها</h3><p class="sub">خالی = Trilomo خودش پیدا می‌کند. فایل‌های داخل این پوشه‌ها فقط خوانده می‌شوند.</p>
      <div class="field"><label>پوشه‌ی داده‌های Trilomo</label><div class="row" style="flex-wrap:nowrap"><input class="inp ltr" readonly value="${esc((S.core && S.core.data_home) || '')}"><button class="btn" data-act="open" data-k="data">${ic('folder')}</button></div>
        <span class="hint">کتابخانه، کلیدها، اسکریپت‌ها، استوری‌بوردها، کارهای روبات تصویر و اپیزودها همه این‌جا هستند (یک پوشه).${S.core && S.core.migration && S.core.migration.from ? ' اطلاعات قبلی (' + esc(S.core.migration.at || '') + ') یک بار به این پوشه کپی شد؛ پوشه‌ی قبلی دست‌نخورده به‌عنوان پشتیبان مانده.' : ''}</span></div>
      ${pathField('projects_dir', 'پوشه‌ی پروژه‌ها (هر ویدیو یک پوشه)', 'الان: ' + ((S.st && S.st.project && S.st.project.root) || '—') + ' · خالی = D:\\Trilomo\\Projects (اگر درایو D باشد)', '')}
      <div class="row"><button class="btn sm" id="redetect">${ic('refresh')} جستجوی دوباره</button></div></div>
    ${lumoCard(c, e.mascot || {}, pathField)}
    <div class="card"><h3>VoiceStudio</h3><p class="sub">برنامه‌ی دسکتاپ VoiceStudio (github.com/debpalash/VoiceStudio). وقتی باز است، روی این آدرس جواب می‌دهد.</p>
      <div class="field"><label>آدرس</label><input class="inp ltr" data-k="voicestudio_url" value="${esc(c.voicestudio_url || '')}"></div>
      <div class="field"><label>VoiceStudio.exe یا پوشه‌ی نصبش (اختیاری)</label><div class="row" style="flex-wrap:nowrap"><input class="inp ltr" data-k="voicestudio_exe" value="${esc(c.voicestudio_exe || '')}" placeholder="${esc((e.voicestudio && e.voicestudio.exe) || 'G:\\Program Files\\VoiceStudio')}">${native ? `<button class="btn" data-pickf="voicestudio_exe">${ic('folder')}</button>` : ''}</div><span class="hint">${e.voicestudio && e.voicestudio.exe ? '✅ پیدا شد: ' + esc(e.voicestudio.exe) + ' · Trilomo می‌تواند خودش بازش کند.' : 'خالی = خودکار در Program Files همه‌ی درایوها (مثل G:\\Program Files\\VoiceStudio) جستجو می‌شود.'}</span></div>
      <div class="field"><label>کلید API (فقط اگر OMNIVOICE_API_KEY گذاشته‌ای)</label><input class="inp ltr" type="password" data-k="voicestudio_key" value="${esc(c.voicestudio_key || '')}"></div>
      ${pathField('voices_out', 'پوشه‌ی تیک‌های صدای سریع', 'خالی = TrilomoStudio\\voices', '')}</div>
    <div class="card" id="voxCard"><h3>${ic('mic')} صدای من (VoxCPM2)</h3><div id="voxBox"><span class="faint">در حال بررسی…</span></div></div>
    <div class="card" id="logCard"><h3>${ic('copy')} کپی لاگ</h3><p class="sub">وقتی چیزی درست کار نکرد، این دکمه همه‌ی گزارش‌های لازم را یک‌جا کپی می‌کند تا در گفتگو بچسبانی. کلیدها، توکن‌ها، کوکی‌ها و ایمیل‌ها خودکار پنهان می‌شوند.</p>
      <div class="row"><button class="btn pri" id="logCopy">${ic('copy')} کپی لاگ</button><button class="btn" id="logSave">${ic('download')} ذخیره به‌صورت فایل</button>
        <select class="inp" id="logN" style="width:auto"><option value="400">۴۰۰ خط آخر</option><option value="1500">۱۵۰۰ خط آخر</option><option value="3000">۳۰۰۰ خط آخر</option></select></div>
      <div class="faint" id="logInfo" style="font-size:11.5px;margin-top:6px">شامل: نسخه، سیستم‌عامل، وضعیت موتورها، تنظیمات (بدون رمزها)، گزارش Trilomo و هسته، و خطاهای نصب.</div>
      <textarea id="logTa" class="inp ltr" style="display:none;width:100%;height:160px;margin-top:8px;font:11px monospace" readonly></textarea></div>
    <div class="card"><h3>روشن شدن خودکار</h3><p class="sub">وقتی Trilomo باز می‌شود:</p>
      ${sw('autostart.mascot', c.autostart.mascot !== false, 'استودیو لومو', 'داخل خود Trilomo روشن می‌شود تا دکمه‌ی Studio پنل افتر همیشه جواب بدهد')}
      ${sw('autostart.voicestudio', c.autostart.voicestudio, 'VoiceStudio', 'فقط اگر فایل اجرایش را داده باشی')}
      ${sw('keep_engines', c.keep_engines, 'بعد از بستن Trilomo روشن بمانند', 'خاموش = موتورهایی که Trilomo روشن کرده با آن بسته می‌شوند')}
      ${sw('engine_skin', c.engine_skin !== false, 'ظاهر یکدست همه‌ی صفحه‌ها', 'صفحه‌های کتابخانه و استودیو لومو همان رنگ‌ها و فونت Trilomo را می‌گیرند. بعد از ذخیره، صفحه را دوباره باز کن')}</div>
    <div class="card"><h3>ظاهر و پورت‌ها</h3><p class="sub">پورت‌ها فقط روی همین کامپیوتر (127.0.0.1) هستند.</p>
      <div class="row" style="margin-bottom:12px"><span class="chip ${document.documentElement.dataset.theme === 'dark' ? 'on' : ''}" data-theme-set="dark">🌙 تاریک</span><span class="chip ${document.documentElement.dataset.theme === 'light' ? 'on' : ''}" data-theme-set="light">☀️ روشن</span></div>
      <div class="grid g3">${[['hub', 'پنجره'], ['mv', 'هسته‌ی محتوا'], ['ms', 'لومو'], ['vs', 'VoiceStudio'], ['lumo', 'استودیو لومو (داخلی)']].map(([k, l]) => `<div class="field"><label>${l}</label><input class="inp ltr" data-port="${k}" value="${esc(c.ports[k] || (k === 'lumo' ? 8704 : ''))}"></div>`).join('')}</div>
      <span class="hint">تغییر پورت بعد از بستن و باز کردن Trilomo اعمال می‌شود.</span></div>
  </div>
  <div class="row" style="margin-top:16px"><button class="btn pri" id="saveCfg">ذخیره‌ی تنظیمات</button><span class="faint" style="font-size:12px">فایل: TrilomoStudio\\config.json</span></div>`;
  voxDraw();
  pg.onclick = async ev => {
    if (ev.target.closest('#logCopy') || ev.target.closest('#logSave')) return logBundle(!!ev.target.closest('#logSave'));
    if (ev.target.closest('#voxBox')) return;
    const s = ev.target.closest('[data-sw]'); if (s) s.classList.toggle('on');
    const th = ev.target.closest('[data-theme-set]'); if (th) { setTheme(th.dataset.themeSet); PAGES.settings(pg); }
    const p = ev.target.closest('[data-pick]'); if (p) pickInto(p.dataset.pick);
    const pf = ev.target.closest('[data-pickf]'); if (pf) { const r = await api('/api/pick_file', {}); if (r.ok && r.path) $(`[data-k="${pf.dataset.pickf}"]`).value = r.path; }
    if (ev.target.closest('#redetect')) { const r = await api('/api/redetect', {}); toast('منابع لومو: ' + (r.ms || 'پیدا نشد'), 4000); poll(); }
    const la = ev.target.closest('[data-lumo]');
    if (la) {
      const r = await api('/api/lumo/' + la.dataset.lumo, {});
      const M = { install_panel: 'پنجره‌ی نصب پنل افتر باز شد. بعدش افتر را ببند و باز کن: Window › Trilomo Lumo.jsx', copy_res: 'کپی طرح‌ها و مدل‌های لومو شروع شد (پوشه‌ی قبلی دست نمی‌خورد)…', paths: 'مسیرها دوباره نوشته شد' };
      const E = { windows_only: 'نصب پنل فقط روی ویندوز', missing: 'فایل نصب پنل پیدا نشد؛ Trilomo را دوباره به‌روز کن', nores: 'طرح‌های لومو هنوز پیدا نشده‌اند', already: 'طرح‌ها از قبل داخل Trilomo هستند' };
      toast(r.ok ? (M[la.dataset.lumo] || 'انجام شد') : (E[r.err] || r.msg || 'انجام نشد'), 5000); poll();
    }
    if (ev.target.closest('#saveCfg')) {
      const upd = { autostart: {}, ports: {} };
      $$('[data-k]', pg).forEach(i => upd[i.dataset.k] = i.value.trim());
      $$('[data-sw]', pg).forEach(s => { const [a, b] = s.dataset.sw.split('.'); if (b) upd[a][b] = s.classList.contains('on'); else upd[a] = s.classList.contains('on'); });
      $$('[data-port]', pg).forEach(i => { const v = parseInt(i.value, 10); if (v > 1024 && v < 65535) upd.ports[i.dataset.port] = v; });
      const r = await api('/api/config', upd);
      toast(r.ok ? 'ذخیره شد' : 'ذخیره نشد'); poll();
    }
  };
};
/* ---- 1.4.8: 📋 copy log */
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch (e) { }
  const ta = document.createElement('textarea'); ta.value = t; ta.style.cssText = 'position:fixed;left:-9999px;top:0'; document.body.appendChild(ta); ta.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch (e) { } ta.remove(); return ok;
}
function saveText(name, t) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([t], { type: 'text/plain;charset=utf-8' })); a.download = name;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}
async function logBundle(save) {
  const info = $('#logInfo'), n = ($('#logN') || {}).value || 400;
  if (info) info.innerHTML = '<span class="spin"></span> جمع کردن گزارش‌ها…';
  let r; try { r = await api('/api/log/bundle?n=' + n); } catch (e) { if (info) info.textContent = 'گزارش گرفته نشد: ' + e; return; }
  const kb = Math.round(r.text.length / 1024);
  if (save) { saveText(r.name, r.text); if (info) info.textContent = `ذخیره شد: ${r.name} (${fa(kb)} کیلوبایت)`; return; }
  const ok = await copyText(r.text);
  if (ok) { toast('📋 لاگ کپی شد؛ در گفتگو بچسبان (Ctrl+V)', 4000); if (info) info.textContent = `کپی شد · ${fa(r.lines)} خط · ${fa(kb)} کیلوبایت`; }
  else { const ta = $('#logTa'); ta.style.display = 'block'; ta.value = r.text; ta.focus(); ta.select(); if (info) info.textContent = 'کپی خودکار اجازه نداشت؛ متن انتخاب شده است، Ctrl+C بزن.'; }
}
/* ---- 1.4.8: 🎙 my voice for VoxCPM2 (recording -> reference clip, room tone, breaths, natural pace) */
const VOX = { t: null, rec: null, chunks: [], st: null };
const VOXWHY = { NO_MY_VOICE: 'صدای خودت هنوز ضبط نشده', VOX_NOT_INSTALLED: 'VoxCPM2 نصب نیست', VS_OFFLINE: 'VoiceStudio باز نیست', NO_VOICE_PROFILE: 'در VoiceStudio پروفایل راوی انتخاب نشده', NO_TTS: 'نه VoxCPM2 نصب است نه VoiceStudio باز', NO_ENV: 'پایتون VoxCPM2 پیدا نشد؛ «نصب VoxCPM2» را بزن' };
const VOXERR = { RECORDING_TOO_SHORT: 'ضبط کوتاه است؛ حداقل ۲ دقیقه بخوان', NO_SPEECH: 'در ضبط حرفی شنیده نشد', NO_CLEAN_CLIP: 'تکه‌ی تمیز ۷ تا ۱۴ ثانیه‌ای پیدا نشد (صدا خیلی بلند/قطع‌شده یا مکث‌های طولانی). دوباره آرام‌تر و پیوسته بخوان', NO_WHISPER: 'گوش‌دهنده‌ی Whisper آماده نیست (بسته‌ی faster-whisper)', NO_VOICE_SOURCE: 'هیچ ضبط واقعی از صدای تو پیدا نشد (نه در VoiceStudio، نه ضبط‌های قبلی). فقط یک فایل از صدای خودت بده؛ حتی یک ویس یا فیلم قدیمی کافی است', NO_MY_VOICE: 'صدای تو پیدا نشد؛ «پیدا کردن خودکار» یا یک فایل از صدای خودت', BUSY: 'یک کار صدا در حال انجام است' };
async function voxDraw() {
  const box = $('#voxBox'); if (!box) return;
  let v; try { v = await api('/cx/api/vox/status'); } catch (e) { v = null; }
  if (!v || v.ok === false) { box.innerHTML = `<span class="faint">هسته‌ی محتوا هنوز روشن نشده؛ چند ثانیه بعد دوباره باز کن.</span>`; return; }
  VOX.st = v;
  const L = v.local || {}, I = v.install || {}, P = v.profile, J = v.job || {};
  const pill = (ok, y, n) => `<span class="pill ${ok ? 'ok' : 'warn'}">${ok ? y : n}</span>`;
  const eng = v.engine === 'local' ? pill(1, 'می‌سازد با: VoxCPM2 داخل Trilomo') : v.engine === 'voicestudio' ? pill(1, 'می‌سازد با: VoiceStudio') : pill(0, '', VOXWHY[v.why] || 'موتور صدا آماده نیست');
  const inst = L.checking && !('ok' in L) ? '<span class="pill">بررسی پایتون…</span>' : L.ok ? pill(1, 'VoxCPM2 نصب است' + (L.gpu ? ' · ' + esc(L.gpu) : L.cuda === false ? ' · ⚠️ بدون کارت گرافیک' : '')) : pill(0, '', 'VoxCPM2 نصب نیست');
  const prof = P ? `<div class="row" style="margin:8px 0;gap:8px;align-items:center"><audio controls preload="none" src="/cx/api/vox/ref?who=narrator&t=${P.made || 0}" style="height:32px;max-width:260px"></audio>
      <span class="faint" style="font-size:11.5px">کلیپ مرجع ${fa((P.clip_s || 0).toFixed(1))} ثانیه · سرعت طبیعی ${fa(Math.round(P.wpm_natural || 0))} کلمه در دقیقه (هدف ${fa(Math.round(P.wpm || 165))}) · ${fa(P.breaths || 0)} نفس${P.found ? ' · منبع: ' + esc(P.found) : ''}${P.clean && P.clean.length ? ' · تمیزکاری: ' + esc(P.clean.map(x => x.replace('denoise floor', 'کف نویز').replace('denoise', 'نویز').replace('dereverb', 'انعکاس اتاق').replace('hf fill above', 'بازسازی زیرها بالای')).join('، ')) : P.ver >= 2 ? ' · منبع تمیز بود' : ''}${P.mos && P.mos.how === 'dnsmos' ? ' · کیفیت شنیداری ' + fa(P.mos.ovr.toFixed(2)) + ' از ۵' : ''}</span></div>
      <details><summary class="faint" style="font-size:11.5px;cursor:pointer">متن دقیق کلیپ مرجع</summary><div class="ltr faint" style="font-size:11.5px">${esc(P.ref_text || '')}</div></details>` : '';
  box.innerHTML = `<p class="sub">صدای Shortها از روی <b>ضبط خود تو</b> ساخته می‌شود: VoxCPM2 ریتم، مکث‌ها و نفس‌های همان ضبط را تقلید می‌کند (نه لحن اغراق‌شده و کند). هر جمله ۳ بار (جمله‌های کلیدی ۶ بار) ساخته می‌شود، با Whisper و گوش خودکار DNSMOS سنجیده می‌شود و بهترین می‌ماند؛ بعد با صدای اتاق خودت چسبانده و مستر می‌شود.</p>
    <div class="row" style="margin-bottom:8px">${eng}${inst}${pill(!!P, 'صدای من آماده', 'صدای من ضبط نشده')}</div>
    ${!L.ok && !L.checking ? `<div class="row" style="margin-bottom:8px"><button class="btn ${P ? 'pri' : ''}" id="voxInst" ${I.running ? 'disabled' : ''}>${ic('download')} نصب VoxCPM2 (یک بار، چند گیگابایت)</button><span class="faint" style="font-size:11.5px">پایتون: <span class="ltr">${esc(v.py || '')}</span></span></div>` : ''}
    ${I.running || I.msg ? `<div class="faint" style="font-size:11.5px;margin-bottom:8px">${I.running ? '<span class="spin"></span> ' : ''}${esc(I.msg || '')}${I.err ? ' · <span style="color:var(--red)">' + esc(I.err) + '</span>' : ''}</div>` : ''}
    <div style="border:1px solid var(--line);border-radius:10px;padding:10px;margin-bottom:8px">
      <b style="font-size:13px">🔎 بدون ضبط جدید: صدای واقعی تو خودکار پیدا می‌شود</b>
      <div class="faint" style="font-size:11.5px;margin:4px 0 8px">Trilomo فایل مرجع کلون تو در VoiceStudio و ضبط‌های واقعی قبلی‌ات را پیدا می‌کند، نویز و انعکاس اتاق و زیرهای گم‌شده را درست می‌کند (فقط هر جا لازم باشد و با گوش خودکار DNSMOS چک می‌شود که بدتر نشود) و بهترین تکه‌ی ۷ تا ۱۴ ثانیه‌ای را برمی‌دارد. هنگام ساخت صدای قسمت هم خودش این کار را می‌کند.</div>
      <div class="row" style="gap:8px;align-items:center"><button class="btn ${P && P.ver >= 2 ? '' : 'pri'}" id="voxAuto" ${J.running ? 'disabled' : ''}>${ic('search')} پیدا کردن خودکار صدای من</button>
        <span class="faint" style="font-size:11.5px">${(v.sources || []).length ? 'پیدا شد: ' + v.sources.map(s => esc(s.name)).join(' · ') : 'فعلاً منبعی دیده نشده (VoiceStudio را باز کن یا یک فایل بده)'}</span>
        ${v.mos_ready ? '<span class="pill ok">گوش خودکار DNSMOS آماده</span>' : '<span class="pill">DNSMOS بعداً دانلود می‌شود (۱ مگ)</span>'}</div></div>
    <div style="border:1px dashed var(--line);border-radius:10px;padding:10px;margin-bottom:8px">
      <b style="font-size:13px">${P ? 'ضبط دوباره (اختیاری)' : 'اگر چیزی پیدا نشد: یک فایل از صدای خودت یا ۲ تا ۳ دقیقه بخوان'}</b>
      <div class="faint" style="font-size:11.5px;margin:4px 0 8px">اتاق ساکت و نرم (کمد لباس عالی است)، بدون موسیقی و پنکه. <b>اول ۱۰ ثانیه ساکت بمان</b> (صدای اتاق)، بعد متن زیر را راحت و گفتگویی بخوان، مثل توضیح دادن برای یک دوست؛ نه گوینده‌ی رادیو. همان‌طور که این‌جا می‌خوانی، Shortها همان‌طور شنیده می‌شوند.</div>
      <details style="margin-bottom:8px"><summary style="cursor:pointer;font-size:12.5px">${ic('doc')} متن خواندن (انگلیسی)</summary><div id="voxScript" class="ltr" style="white-space:pre-wrap;font-size:12.5px;line-height:1.7;max-height:260px;overflow:auto;margin-top:6px"></div></details>
      <div class="row">${VOX.rec ? `<button class="btn pri" id="voxStop">${ic('stop')} پایان ضبط <span id="voxClock"></span></button>` : `<button class="btn pri" id="voxRec" ${J.running ? 'disabled' : ''}>${ic('mic')} ضبط همین‌جا</button>`}
        <label class="btn" style="cursor:pointer">${ic('upload')} انتخاب فایل ضبط‌شده<input type="file" id="voxFile" accept="audio/*,video/*" style="display:none"></label>
        <label class="btn sm" style="cursor:pointer" title="اختیاری: اگر ۱۰ ثانیه سکوت را جدا ضبط کرده‌ای">صدای اتاق جدا (اختیاری)<input type="file" id="voxRoom" accept="audio/*" style="display:none"></label></div>
      ${J.running ? `<div style="margin-top:8px;font-size:12.5px"><span class="spin"></span> ${esc(J.msg || '')}</div>` : J.err ? `<div style="margin-top:8px;font-size:12.5px;color:var(--red)">${esc(VOXERR[J.err] || J.err)}</div>` : J.msg ? `<div style="margin-top:8px;font-size:12.5px">${esc(J.msg)}</div>` : ''}
      ${prof}</div>
    <div class="grid g2" style="gap:8px">
      <div class="field"><label>موتور ساخت صدا</label><select class="inp" id="voxEng"><option value="auto">خودکار</option><option value="local">فقط VoxCPM2 داخل Trilomo</option><option value="voicestudio">فقط VoiceStudio</option></select></div>
      <div class="field"><label>تعداد برداشت برای هر تکه</label><select class="inp" id="voxTakes">${[2, 3, 4].map(n => `<option value="${n}" ${v.takes === n ? 'selected' : ''}>${fa(n)}${n === 3 ? ' (پیشنهادی)' : ''}</option>`).join('')}</select></div></div>
    <div class="row" style="gap:14px"><label class="chk" style="margin:0"><input type="checkbox" id="voxSmart" ${v.smart ? 'checked' : ''}> <span>برداشت هوشمند: ${fa(v.takes_key || 6)} برداشت برای قلاب، پانچ‌لاین و جمله‌ی آخر</span></label>
      <label class="chk" style="margin:0"><input type="checkbox" id="voxClean" ${v.clean ? 'checked' : ''}> <span>پاک‌سازی نهایی (لرزش بم، زیرهای کند، «س»های تیز)</span></label></div>
    <div class="row" style="gap:14px"><label class="chk" style="margin:0"><input type="checkbox" id="voxJudge" ${v.judge ? 'checked' : ''}> <span>Gemini هم برداشت‌ها را گوش دهد</span></label>
      <label class="chk" style="margin:0"><input type="checkbox" id="voxBr" ${v.breaths ? 'checked' : ''}> <span>نفس‌های خیلی آرام (حداکثر هر ۲–۳ جمله یکی)</span></label>
      ${P ? `<button class="btn sm" id="voxDel">${ic('trash')} پاک کردن صدای من</button>` : ''}</div>`;
  const se = $('#voxEng'); se.value = v.engine_pref || 'auto';
  api('/cx/api/vox/script').then(r => { const e = $('#voxScript'); if (e) e.textContent = r.text || ''; }).catch(() => { });
  const set = async (k, val) => { await api('/cx/api/vox/settings', { [k]: val }); toast('ذخیره شد'); voxDraw(); };
  se.onchange = () => set('vox_engine', se.value);
  $('#voxTakes').onchange = e => set('vox_takes', +e.target.value);
  $('#voxJudge').onchange = e => set('vox_judge', e.target.checked);
  $('#voxBr').onchange = e => set('vox_breaths', e.target.checked);
  $('#voxSmart').onchange = e => set('vox_smart', e.target.checked);
  $('#voxClean').onchange = e => set('vox_clean', e.target.checked);
  $('#voxAuto').onclick = async () => { const o = await api('/cx/api/vox/auto', { force: true }).catch(() => ({ error: 'NET' })); if (o.error) toast(VOXERR[o.error] || o.error, 4000); voxDraw(); };
  const b = $('#voxInst'); if (b) b.onclick = async () => { await api('/cx/api/vox/install', {}); toast('نصب شروع شد؛ می‌توانی کار دیگری بکنی', 4000); voxDraw(); };
  const d = $('#voxDel'); if (d) d.onclick = async () => { if (confirm('صدای ضبط‌شده و کلیپ مرجع پاک شود؟')) { await api('/cx/api/vox/delete', { who: 'narrator' }); voxDraw(); } };
  $('#voxFile').onchange = e => voxUpload(e.target.files[0], 'rec');
  $('#voxRoom').onchange = e => voxUpload(e.target.files[0], 'room');
  const r = $('#voxRec'); if (r) r.onclick = voxRecord;
  const st = $('#voxStop'); if (st) st.onclick = () => VOX.rec && VOX.rec.stop();
  clearTimeout(VOX.t);
  if ((J.running || I.running || L.checking) && $('#voxBox')) VOX.t = setTimeout(voxDraw, 2000);
}
async function voxUpload(f, kind, name) {
  if (!f) return;
  const nm = name || f.name || 'recording.webm';
  toast(kind === 'room' ? 'فرستادن صدای اتاق…' : 'فرستادن ضبط… (بعدش Whisper آن را تکه‌تکه می‌کند)', 3000);
  try {
    const r = await fetch('/cx/api/vox/upload?kind=' + kind + '&who=narrator&name=' + encodeURIComponent(nm), { method: 'POST', body: f });
    const o = await r.json();
    if (o.error) throw o.error;
  } catch (e) { toast('نشد: ' + (e === 'BAD_TYPE' ? 'فرمت پشتیبانی نمی‌شود' : e === 'BUSY' ? 'یک ضبط دیگر در حال پردازش است' : e === 'TOO_BIG' ? 'فایل خیلی بزرگ است' : e), 5000); }
  voxDraw();
}
async function voxRecord() {
  let s; try { s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } }); }
  catch (e) { return toast('میکروفون در دسترس نیست؛ با برنامه‌ی ضبط گوشی/ویندوز ضبط کن و «انتخاب فایل» را بزن', 6000); }
  const mt = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg'].find(t => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || '';
  const rec = new MediaRecorder(s, mt ? { mimeType: mt, audioBitsPerSecond: 192000 } : {}); VOX.chunks = []; VOX.rec = rec; const t0 = Date.now();
  rec.ondataavailable = e => e.data.size && VOX.chunks.push(e.data);
  rec.onstop = () => { s.getTracks().forEach(t => t.stop()); clearInterval(VOX.clock); VOX.rec = null; const secs = (Date.now() - t0) / 1000;
    if (secs < 60) { toast('ضبط کوتاه بود (' + fa(Math.round(secs)) + ' ثانیه). حداقل ۲ دقیقه لازم است', 5000); return voxDraw(); }
    voxUpload(new Blob(VOX.chunks, { type: mt || 'audio/webm' }), 'rec', 'recording.' + (/ogg/.test(mt) ? 'ogg' : 'webm')); };
  rec.start(1000); voxDraw().then(() => { VOX.clock = setInterval(() => { const c = $('#voxClock'); if (c) { const q = Math.round((Date.now() - t0) / 1000); c.textContent = fa(Math.floor(q / 60)) + ':' + fa(String(q % 60).padStart(2, '0')); } }, 500); });
  toast('ضبط شروع شد: اول ۱۰ ثانیه ساکت بمان، بعد متن را بخوان', 5000);
}
function lumoCard(c, m, pathField) {
  const ok = (b, y, n) => `<span class="pill ${b ? 'ok' : 'warn'}">${b ? y : n}</span>`;
  const cp = m.copy && m.copy.state === 'running' ? `<span class="pill">در حال کپی… ${fa(m.copy.done || 0)} فایل</span>` : m.copy && m.copy.state === 'done' ? '<span class="pill ok">کپی شد</span>' : '';
  return `<div class="card"><h3>${ic('lumo')} لومو</h3><p class="sub">استودیو لومو (ریگ، چهره‌ها، لیپ‌سینک، کارگردان، لحظه‌ها، رندر) جزئی از Trilomo است. پنل افتر: «Trilomo Lumo».</p>
    <div class="row" style="margin-bottom:10px">${ok(m.state === 'on', 'استودیو روشن' + (m.version ? ' · v' + fa(m.version) : ''), stTxt(m.state || 'off'))}${ok(m.res_ok, 'طرح‌ها پیدا شد', 'طرح‌ها پیدا نشد')}${ok(m.models_ok, 'مدل گفتار آماده', 'مدل گفتار نیست')}<span class="pill">${panelTxt(m.panel)}</span>${cp}</div>
    ${pathField('mascot_dir', 'پوشه‌ی طرح‌ها و مدل‌های لومو (نسخه‌ی قبلی)', m.res ? 'الان: ' + esc(m.res) + (m.res_own ? ' (داخل Trilomo)' : ' · فقط خوانده می‌شود') : 'پوشه‌ای که assets و models دارد. یک بار «کپی به Trilomo» بزنی دیگر لازم نیست.', m.res)}
    <div class="field"><label>پایتون رندر لومو (اختیاری)</label><input class="inp ltr" data-k="lumo_python" value="${esc(c.lumo_python || '')}" placeholder="${esc(m.python || '')}"><span class="hint">خالی = خودکار (پایتونی که torch و g2p_en دارد).</span></div>
    <div class="row"><button class="btn sm pri" data-lumo="install_panel">${ic('motion')} نصب پنل افتر</button>
      <button class="btn sm" data-lumo="copy_res" ${m.res_own ? 'disabled' : ''}>${ic('folder')} کپی طرح‌ها و مدل‌ها به Trilomo</button>
      <button class="btn sm" data-go="mascot">${ic('lumo')} باز کردن استودیو</button></div></div>`;
}
async function pickInto(key, saveNow) {
  const r = await api('/api/pick_folder', {});
  if (!r.ok) { toast('در این حالت انتخاب پوشه ممکن نیست؛ مسیر را در تنظیمات بنویس'); go('settings'); return; }
  if (!r.path) return;
  const i = $(`[data-k="${key}"]`); if (i) i.value = r.path;
  if (saveNow || !i) { await api('/api/config', { [key]: r.path }); toast('ذخیره شد'); poll(); }
}

/* ---- health */
PAGES.health = async pg => {
  const st = S.st; if (!st) return;
  const e = st.engines, a = st.adobe;
  const card = (k, I, extra) => {
    const x = e[k];
    return `<div class="card eng"><div class="eh"><i class="dot ${dotOf(x.state)}"></i><b>${I}</b><span class="pill ${x.state === 'on' ? 'ok' : x.state === 'crashed' ? 'bad' : ''}">${stTxt(x.state)}</span>${x.version ? `<span class="pill">v${esc(x.version)}</span>` : ''}<span class="grow"></span>
      ${k !== 'voicestudio' || x.exe ? `<button class="btn sm" data-act="${x.state === 'on' ? 'restart' : 'start'}" data-k="${k}">${ic(x.state === 'on' ? 'refresh' : 'play')} ${x.state === 'on' ? 'ری‌استارت' : 'روشن'}</button>` : ''}
      ${x.state === 'on' && (x.ours || k === 'voicestudio') ? `<button class="btn sm ghost" data-act="stop" data-k="${k}" title="خاموش کردن">${ic('stop')} خاموش</button>` : ''}
      ${k !== 'voicestudio' ? `<button class="btn sm ghost" data-act="open" data-k="${k}" title="باز کردن پوشه">${ic('folder')} پوشه</button>` : ''}</div>
      <div class="meta">${esc(x.dir || x.url || '')}${x.port ? ' · :' + x.port : ''}</div>${extra || ''}
      <details><summary class="faint" style="cursor:pointer;font-size:12px">گزارش</summary><pre class="log" data-log="${k}">…</pre></details></div>`;
  };
  pg.innerHTML = `<div class="grid g3">
    ${card('memevault', 'هسته‌ی محتوا', e.memevault.busy_by ? `<div class="pill warn">پورت ${fa(e.memevault.port)} اشغال است (${e.memevault.busy_by === 'mascot' ? 'استودیو لومو' : 'برنامه‌ی دیگر'}) <button class="btn sm teal" data-act="fixport">جابه‌جایی</button></div>` : '')}
    ${card('mascot', 'استودیو لومو', `<div class="row"><span class="pill ${e.mascot.panel === 'ok' ? 'ok' : e.mascot.panel === 'closed' ? 'warn' : ''}">${panelTxt(e.mascot.panel)}</span>${e.mascot.panel === 'closed' ? '<span class="faint" style="font-size:12px">در افتر: Window ← Trilomo Lumo.jsx</span>' : ''}</div>`)}
    ${card('voicestudio', 'VoiceStudio', `<div class="row">${e.voicestudio.device ? `<span class="pill">${esc(e.voicestudio.device)}</span>` : ''}<span class="pill">${e.voicestudio.has_ui ? 'رابط وب دارد' : 'رابط وب ندارد (دسکتاپ)'}</span></div>`)}
  </div>
  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>ادوبی</h3><p class="sub">${a.win ? 'نسخه‌های نصب‌شده و برنامه‌های باز' : 'این بخش فقط روی ویندوز کار می‌کند'}</p>
      ${['ps', 'ae', 'pr'].map(k => `<div class="row" style="padding:7px 0;border-bottom:1px dashed var(--line)"><i class="dot ${a.win ? (a[k].running ? 'on' : a[k].installed.length ? '' : 'bad') : ''}"></i><b style="font-size:13px">${a[k].title}</b>
        <span class="faint" style="font-size:12px">${esc(a[k].installed.join('، ') || (a.win ? 'نصب نیست' : '—'))}</span><span class="grow"></span>
        <span class="pill ${a[k].running ? 'ok' : ''}">${a[k].running ? 'باز' : 'بسته'}</span>${k === 'ae' ? `<span class="pill">${panelTxt(a.ae.mascot_panel)}</span>` : ''}${k === 'pr' ? `<span class="pill ${(st.bridges || {}).pr && st.bridges.pr.length ? 'ok' : ''}">پنل Trilomo: ${(st.bridges || {}).pr && st.bridges.pr.length ? st.bridges.pr.join(' + ').toUpperCase() : 'باز نیست'}</span>` : ''}${k === 'ae' ? `<span class="pill ${(st.bridges || {}).ae ? 'ok' : ''}">پنل Trilomo: ${(st.bridges || {}).ae ? 'وصل' : 'باز نیست'}</span>` : ''}${k === 'ps' ? '<span class="pill ok">اتصال COM (بدون پلاگین)</span>' : ''}</div>`).join('')}</div>
    <div class="card"><h3>هیچ چیز کم نشود</h3><p class="sub">چک‌لیست تطابق: هر صفحه، تب و مسیر API برنامه‌های فعلی کجای Trilomo است.</p><div id="parity"><div class="gen-wait"><span class="spinner"></span>…</div></div></div>
  </div>
  <div class="card" style="margin-top:14px"><div class="row"><h3 style="margin:0">گزارش Trilomo</h3><span class="grow"></span><button class="btn sm ghost" data-act="open" data-k="logs">${ic('folder')} پوشه‌ی گزارش‌ها</button></div><pre class="log" data-log="trilomo" style="margin-top:10px">…</pre></div>`;
  $$('[data-log]', pg).forEach(p => api('/api/log?e=' + p.dataset.log).then(r => { p.textContent = oldNames(r.text) || '(خالی)'; p.scrollTop = 1e9; }));
  api('/api/parity').then(r => {
    const b = $('#parity'); if (!b) return;
    if (!r || !r.total) { b.innerHTML = '<p class="muted" style="margin:0">PARITY.json ساخته نشده (python parity.py).</p>'; return; }
    b.innerHTML = `<div class="row" style="margin-bottom:8px"><span class="pill ${r.missing ? 'bad' : 'ok'}">${fa(r.mapped)} از ${fa(r.total)} مورد جا دارد</span>${r.missing ? `<span class="pill bad">${fa(r.missing)} بی‌جا</span>` : '<span class="pill ok">کامل</span>'}</div>` +
      Object.entries(r.groups).map(([g, x]) => `<div class="row" style="padding:5px 0;border-bottom:1px dashed var(--line)"><b style="font-size:12.5px">${esc(g)}</b><span class="grow"></span><span class="faint" style="font-size:12px">${fa(x.n)} مورد → ${esc(x.where)}</span></div>`).join('');
  }).catch(() => { });
};

/* ------------------------------------------------------------------ status bar */
function renderStatus() {
  const st = S.st; if (!st) return;
  const e = st.engines, a = st.adobe;
  const sb = (dot, txt, go, title) => `<button class="sb" ${go ? `data-go="${go}"` : ''} title="${esc(title || '')}"><i class="dot ${dot}"></i>${txt}</button>`;
  const ad = k => a.win ? (a[k].running ? 'on' : '') : '';
  $('#status').innerHTML =
    sb(dotOf(e.memevault.state), 'هسته‌ی محتوا', 'health', stTxt(e.memevault.state)) +
    sb(dotOf(e.mascot.state), 'لومو', 'health', stTxt(e.mascot.state) + ' · ' + panelTxt(e.mascot.panel)) +
    sb(dotOf(e.voicestudio.state), 'VoiceStudio', 'health', stTxt(e.voicestudio.state)) +
    '<span class="sb-sep"></span>' +
    sb(ad('ps'), 'Ps', 'health', a.ps.title + ' ' + a.ps.installed.join(',')) +
    sb(ad('ae') && (e.mascot.panel === 'ok' || (st.bridges || {}).ae) ? 'on' : ad('ae') ? 'warn' : '', 'Ae', 'motion', a.ae.title + ' · ' + panelTxt(a.ae.mascot_panel) + ' · Trilomo: ' + ((st.bridges || {}).ae ? 'وصل' : 'بسته')) +
    sb(ad('pr') && ((st.bridges || {}).pr || []).length ? 'on' : ad('pr') ? 'warn' : '', 'Pr', 'edit', a.pr.title + ' ' + a.pr.installed.join(',') + ' · پنل: ' + (((st.bridges || {}).pr || []).join('+') || 'بسته')) +
    '<span class="sb-sep"></span>' +
    sb(st.gemini_keys ? 'on' : 'warn', 'Gemini ×' + fa(st.gemini_keys), 'settings', 'کلیدهای Gemini (تنظیمات › کلیدها)') +
    '<span class="grow"></span>' +
    `<span class="faint">Trilomo Studio ${esc(st.v)}</span>`;
  const bad = ['memevault', 'mascot'].some(k => ['off', 'crashed'].includes(e[k].state));
  $('#healthDot').className = 'dot ' + (bad ? 'warn' : 'on');
}

/* ------------------------------------------------------------------ polling */
async function poll() {
  try {
    S.st = await api('/api/state');
  } catch (e) { return; }
  renderNav(); renderStatus();
  const ot = (S.st.engines.mascot || {}).open_t || 0;          // the "Studio" button of the After Effects panel
  if (S.lumoOpen === undefined) S.lumoOpen = ot && Date.now() - ot < 60000 ? 0 : ot;   // Trilomo was started by that button
  if (ot > S.lumoOpen) { S.lumoOpen = ot; if (S.view !== 'mascot') go('mascot', 0); toast('پنل افتر استودیو لومو را خواست'); }
  const x = byId(S.view), t = x.tabs[S.tab];
  if (t.eng) checkOffline();
  if (S.view === 'home') { drawHomeEng(); }
  $$('#tabs .tab').forEach((b, i) => { const d = b.querySelector('.dot'); if (d && x.tabs[i].eng) d.className = 'dot ' + (engOn(x.tabs[i].eng) ? 'on' : 'bad'); });
  if (!$('#winc').dataset.done) $('#winc').classList.toggle('hide', !S.st.native && !window.pywebview);
  HOOK.poll && HOOK.poll();
}

/* ------------------------------------------------------------------ theme + sidebar */
function setTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  try { localStorage.setItem('trilomo-theme', t); } catch (e) { }
  $('#themeBtn').innerHTML = ic(t === 'light' ? 'moon' : 'sun');
  Object.keys(S.frames).forEach(k => post(k, { t: 'theme', v: t }));
  api('/api/config', { theme: t }).catch(() => { });
}
$('#themeBtn').onclick = () => setTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
function toggleSide() {
  const m = document.documentElement.classList.toggle('mini');
  try { localStorage.setItem('trilomo-side', m ? 'mini' : 'full'); } catch (e) { }
}
$('#focusBtn').onclick = toggleSide;

/* ------------------------------------------------------------------ window buttons (native window) */
function wapi(fn) { try { return window.pywebview && window.pywebview.api[fn](); } catch (e) { } }
$('#wMin').onclick = () => wapi('minimize');
$('#wMax').onclick = () => wapi('toggle_max');
$('#wClose').onclick = () => wapi('close');
function toggleFull() {
  if (window.pywebview) { wapi('fullscreen'); $('#wFull').classList.toggle('on'); return; }
  if (document.fullscreenElement) document.exitFullscreen().catch(() => { }); else document.documentElement.requestFullscreen().catch(() => { });
}
$('#wFull').onclick = toggleFull;
document.addEventListener('fullscreenchange', () => $('#wFull').classList.toggle('on', !!document.fullscreenElement));
window.addEventListener('keydown', e => { if (e.key === 'F11') { e.preventDefault(); toggleFull(); } });
$('#title').addEventListener('dblclick', e => { if (!e.target.closest('button')) wapi('toggle_max'); });
window.addEventListener('pywebviewready', () => { $('#winc').classList.remove('hide'); $('#winc').dataset.done = 1; });

/* ------------------------------------------------------------------ command palette */
function palItems() {
  const items = [];
  ALL().forEach(x => x.tabs.forEach((t, i) => items.push({ g: x.n ? 'مرحله‌ها' : 'صفحه‌ها', ic: x.ic, t: x.tabs.length > 1 ? `${x.t} › ${t.t}` : x.t, k: (x.t + ' ' + t.t + ' ' + (x.sub || '') + ' ' + (x.d || '') + ' ' + x.id).toLowerCase(), run: () => go(x.id, i), hint: x.n ? 'مرحله‌ی ' + fa(x.n) : '' })));
  const eng = [['memevault', 'هسته‌ی محتوا'], ['mascot', 'استودیو لومو'], ['voicestudio', 'VoiceStudio']];
  eng.forEach(([k, n]) => {
    items.push({ g: 'موتورها', ic: 'play', t: `روشن کردن ${n}`, k: ('روشن start ' + n).toLowerCase(), run: () => api('/api/engine', { e: k, do: 'start' }).then(r => { toast(r.ok ? n + ' روشن می‌شود' : 'نشد: ' + r.err); setTimeout(poll, 800); }) });
    items.push({ g: 'موتورها', ic: 'refresh', t: `ری‌استارت ${n}`, k: ('ری استارت restart ' + n).toLowerCase(), run: () => api('/api/engine', { e: k, do: 'restart' }).then(() => { toast(n + ' ری‌استارت شد'); setTimeout(poll, 800); }) });
  });
  items.push({ g: 'فرمان‌ها', ic: 'moon', t: 'عوض کردن تم (روشن / تاریک)', k: 'تم theme dark light روشن تاریک شب روز', run: () => $('#themeBtn').click() });
  items.push({ g: 'فرمان‌ها', ic: 'side', t: 'حالت تمرکز (جمع کردن نوار کناری)', k: 'تمرکز focus sidebar نوار کناری جمع', run: toggleSide });
  items.push({ g: 'فرمان‌ها', ic: 'folder', t: 'باز کردن پوشه‌ی داده‌ها', k: 'پوشه folder memevault', run: () => api('/api/open', { what: 'memevault' }) });
  items.push({ g: 'فرمان‌ها', ic: 'folder', t: 'باز کردن پوشه‌ی استودیو لومو', k: 'پوشه folder mascot لومو', run: () => api('/api/open', { what: 'mascot' }) });
  items.push({ g: 'فرمان‌ها', ic: 'folder', t: 'باز کردن پوشه‌ی تیک‌های صدا', k: 'پوشه folder voices صدا', run: () => api('/api/open', { what: 'voices' }) });
  items.push({ g: 'فرمان‌ها', ic: 'refresh', t: 'اسکن دوباره‌ی پوشه‌های کتابخانه', k: 'اسکن rescan کتابخانه library', run: () => { go('library', 0); setTimeout(() => typeof rescan === 'function' && rescan(), 400); } });
  items.push({ g: 'فرمان‌ها', ic: 'mic', t: 'راهنمای قدم‌به‌قدم ساخت ویدیو', k: 'راهنما guide قدم', run: () => go('idea', 1) });
  const P6 = (t, k, fn, icn) => items.push({ g: 'تدوین و خودکار', ic: icn || 'film', t, k, run: fn });
  const pid = () => (typeof act === 'function' && act()) ? act().id : '';
  const need = fn => () => pid() ? fn() : (toast('اول یک پروژه را فعال کن'), go('projects'));
  const cutDo = (a, b, say) => need(async () => { const r = await api('/api/cut/do', Object.assign({ id: pid(), act: a }, b || {})); toast(r && r.ok ? say : '⚠️ ' + ((r && r.err) || 'نشد'), 3500); if (r && r.ok && typeof DR !== 'undefined') { DR.edl = null; if (S.view === 'edit' && S.tab === 0) go('edit', 0); } });
  P6('ویدیوی تمام‌خودکار (از موضوع تا فایل نهایی)', 'تمام خودکار full auto ویدیو تازه جدید کامل موضوع', () => { go('auto'); setTimeout(() => { const t = $('#faTopics'); if (t) { t.scrollIntoView({ block: 'center' }); t.focus(); } }, 700); }, 'rocket');
  P6('استوری‌بورد پروژه', 'استوری بورد storyboard شات تصویر عکس flow روبات', () => go('board', 0), 'image');
  P6('شروع مسیر خودکار ⚡', 'خودکار auto autopilot شروع مسیر ایستگاه', need(async () => { go('auto'); const r = await api('/api/auto/do', { id: pid(), act: 'start' }); toast(r.ok ? '⚡ شروع شد' : '⚠️ ' + r.err); }), 'bolt');
  P6('تأیید ایستگاه و ادامه', 'تأیید ادامه approve ایستگاه', need(async () => { const r = await api('/api/auto/do', { id: pid(), act: 'approve' }); toast(r.ok ? 'ادامه…' : '⚠️ ' + r.err); go('auto'); }), 'ok');
  P6('توقف مسیر خودکار', 'توقف stop خودکار', need(() => api('/api/auto/do', { id: pid(), act: 'stop' }).then(() => toast('متوقف شد'))), 'stop');
  P6('کارگردان و تدوین داخلی', 'کارگردان تدوین director edit timeline تایم لاین', () => go('edit', 0));
  P6('کارگردانی AI کل ویدیو', 'کارگردانی ai gemini direct', cutDo('direct', { ai: true }, 'کارگردان AI شروع کرد (GapGPT یا Gemini)…'), 'spark');
  P6('کارگردانی سریع (آفلاین)', 'کارگردانی سریع آفلاین offline', cutDo('direct', { ai: false }, '✓ کارگردانی سریع'), 'bolt');
  P6('رندر پیش‌نمایش', 'رندر پیش نمایش preview render', cutDo('render', { q: 'preview' }, 'رندر پیش‌نمایش شروع شد…'), 'play');
  P6('خروجی نهایی (داخلی)', 'خروجی نهایی final export render', cutDo('render', { q: 'final' }, 'خروجی نهایی شروع شد…'), 'rocket');
  P6('رندر لومو برای تدوین', 'لومو رندر lumo mascot', cutDo('lumo', {}, 'رندر لومو شروع شد…'), 'mascot');
  P6('کنترل کیفیت', 'کنترل کیفیت qc ypp', () => go('qc', 0), 'check');
  P6('متن انتشار یوتیوب', 'متن انتشار عنوان توضیحات تگ pack upload', () => go('qc', 1), 'copy');
  return items;
}
const PAL = { list: [], i: 0 };
function openPal() { $('#pal').classList.remove('hide'); $('#palQ').value = ''; renderPal(); $('#palQ').focus(); setTimeout(() => $('#palQ').focus(), 30); }
function closePal() { $('#pal').classList.add('hide'); }
function norm(s) { return s.toLowerCase().replace(/[يى]/g, 'ی').replace(/ك/g, 'ک').replace(/\u200c/g, ' '); }
function renderPal() {
  const q = norm($('#palQ').value.trim());
  const words = q.split(/\s+/).filter(Boolean);
  let list = palItems().filter(x => words.every(w => norm(x.k + ' ' + x.t).includes(w)));
  if (words.length) {                                  // title hits first, then the rest (stable)
    const sc = x => { const t = norm(x.t); return (words.every(w => t.includes(w)) ? 0 : 2) + (t.startsWith(words[0]) ? 0 : 1); };
    list = list.map((x, i) => [sc(x), i, x]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(r => r[2]);
  }
  PAL.list = list.slice(0, 40); PAL.i = Math.min(PAL.i, Math.max(0, PAL.list.length - 1));
  if (!q) PAL.i = 0;
  let g = '';
  $('#palList').innerHTML = PAL.list.map((x, i) => { const h = x.g !== g ? `<div class="pal-g">${esc(x.g)}</div>` : ''; g = x.g; return h + `<div class="pi${i === PAL.i ? ' on' : ''}" data-i="${i}">${ic(x.ic)}<b>${esc(x.t)}</b><small>${esc(x.hint || '')}</small></div>`; }).join('') || '<div class="pi"><b class="muted">چیزی پیدا نشد</b></div>';
  const on = $('.pi.on'); if (on) on.scrollIntoView({ block: 'nearest' });
}
$('#palQ').addEventListener('input', () => { PAL.i = 0; renderPal(); });
$('#palQ').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { PAL.i = Math.min(PAL.list.length - 1, PAL.i + 1); renderPal(); e.preventDefault(); }
  if (e.key === 'ArrowUp') { PAL.i = Math.max(0, PAL.i - 1); renderPal(); e.preventDefault(); }
  if (e.key === 'Enter') { const x = PAL.list[PAL.i]; if (x) { closePal(); x.run(); } }
  if (e.key === 'Escape') closePal();
});
$('#palList').addEventListener('click', e => { const p = e.target.closest('[data-i]'); if (p) { const x = PAL.list[+p.dataset.i]; closePal(); x && x.run(); } });
$('#pal').addEventListener('mousedown', e => { if (e.target.id === 'pal') closePal(); });
$('#openPal').onclick = openPal;
window.addEventListener('keydown', e => {
  if ((e.ctrlKey && (e.key === 'k' || e.key === 'K' || e.key === 'ن')) || e.key === 'F1') { e.preventDefault(); openPal(); }
  if (e.ctrlKey && (e.key === 'b' || e.key === 'B' || e.key === 'ذ')) { e.preventDefault(); toggleSide(); }
  if (e.altKey && /^[0-9]$/.test(e.key)) { const n = +e.key || 10; const s = STAGES.find(x => x.n === n); if (s) { e.preventDefault(); go(s.id); } }
});

/* ------------------------------------------------------------------ start */
$('#themeBtn').innerHTML = ic(document.documentElement.getAttribute('data-theme') === 'light' ? 'moon' : 'sun');
function boot() { renderNav(); renderHead(); poll().then(() => showTab()); setInterval(poll, 3000); }
document.addEventListener('DOMContentLoaded', boot);
