/* Trilomo Studio – Phase 7: in-app guide.
   - "راهنما" at the bottom of the sidebar (always visible, next to Health and Settings): step-by-step path with time per step and saved checkmarks,
     shortcuts, and what's new.
   - every stage head gets a small "راهنمای این مرحله" link that opens its card in the guide.
   - first run: one quiet strip on Home (dismissible) points to the guide.
   Checkmarks are saved in config.json (guide.done) so they survive restarts of the window. */

const GUIDE = [
  { id: 'full', min: 0, opt: false, title: 'کوتاه‌ترین راه: تمام‌خودکار 🚀',
    what: 'از موضوع (یا حتی بدون موضوع) تا فایل نهایی و متن انتشار، بدون توقف: اسکریپت با فکت‌چک، استوری‌بورد، صدا، تصویرها، Whisper، کارگردانی، لومو، رندر، کنترل کیفیت. موتورها خودشان روشن می‌شوند.',
    steps: ['در «مسیر خودکار» پایین صفحه، کارت «ویدیوی تازه، تمام‌خودکار» را باز کن (یا Ctrl+K و «تمام‌خودکار»)', 'موضوع را بنویس یا خالی بگذار؛ هر خط یک ویدیو (تا ۵ تا پشت سر هم)', '«شروع تمام‌خودکار» را بزن؛ بالای پنجره، کنار جست‌وجو، همیشه می‌بینی در چه مرحله‌ای است و چقدر گذشته', 'اگر برنامه‌ای (VoiceStudio، Chrome روبات) آماده نباشد، صبر می‌کند و خودش دوباره امتحان می‌کند؛ فقط چیزهایی مثل کلید Gemini را باید خودت درست کنی'],
    done: 'فایل نهایی، تامبنیل‌ها و متن انتشار در 10_export است؛ آپلود با خودت',
    tip: 'برای یک پروژه‌ی موجود هم می‌شود در «مسیر خودکار» حالت را روی «تمام‌خودکار» گذاشت.' },
  { id: 'auto', min: 0, opt: false, title: 'راه کوتاه: مسیر خودکار',
    what: 'اگر اسکریپت آماده است، همه‌ی ایستگاه‌ها پشت سر هم اجرا می‌شوند: صدا، تصویر، Whisper، کارگردانی، لومو، رندر، کنترل کیفیت و متن انتشار.',
    steps: ['یک پروژه بساز یا فعالش کن', 'در «مسیر خودکار» گزینه‌ها و ایستگاه‌های توقف را انتخاب کن', '«شروع مسیر خودکار» را بزن و هر جا ایستاد، نگاه کن و تأیید کن'],
    done: 'فایل نهایی و متن انتشار در پوشه‌ی 10_export پروژه است',
    tip: 'هر ایستگاه را می‌شود رد کرد یا از همان‌جا دوباره شروع کرد. برای یاد گرفتن، اول یک بار مسیر دستی زیر را برو.' },
  { id: 'idea', min: 10, title: 'ایده و موضوع',
    what: 'یک موضوع همیشه‌سبز با RPM بالا در قالب Pinicore.',
    steps: ['پرونده‌ی Pinicore را باز کن و نیچ‌ها را ببین', 'یک موضوع انتخاب کن، یا بگذار آزمایشگاه اسکریپت از دسته‌ها پیشنهاد بدهد', 'یک پروژه‌ی تازه با همین موضوع بساز'],
    done: 'پروژه ساخته شده و فعال است',
    tip: 'موضوع اختیاری است؛ اسکریپت‌نویس بهترین ایده‌ی دسته را خودش پیدا می‌کند.' },
  { id: 'script', min: 15, title: 'اسکریپت',
    what: 'نوشتن متن Shorts (۴۵ تا ۶۰ ثانیه) یا ویدیوی بلند (۸ تا ۱۲ دقیقه) با جوک‌های لومو و راوی.',
    steps: ['قالب را انتخاب کن: شورت یا بلند', 'دسته را بگذار روی «خودت بهترین را انتخاب کن» یا یکی را بردار', '«بنویس» را بزن و نتیجه‌ی داوری و چک ادعاها را بخوان', 'اگر لازم شد خط‌ها را دستی درست کن و ذخیره کن'],
    done: 'فایل script در پوشه‌ی 02_script پروژه است',
    tip: 'ادعاها باید درست باشند؛ اگر داور چیزی را علامت زد، همان‌جا اصلاحش کن.' },
  { id: 'voice', min: 10, title: 'صدا',
    what: 'صدای راوی با کلون صدای خودت و صدای لومو با کلون دوم یا لحن دیگر.',
    steps: ['VoiceStudio را باز کن (یا از تنظیمات بگذار خودکار باز شود)', 'برای یک تیک کوتاه از «صدای سریع» استفاده کن', 'برای کل اپیزود «رندر اپیزود» را بزن؛ Whisper زمان‌بندی کلمه‌ها را می‌سازد'],
    done: 'voice_final.wav در پوشه‌ی 03_voice پروژه است',
    tip: 'اگر VoiceStudio باز نیست، متن صادر می‌شود تا دستی بسازی و بعد فایل را به پروژه بدهی.' },
  { id: 'board', min: 20, title: 'استوری‌بورد و تصویر',
    what: 'برای هر شات یک تصویر واقعی‌نما با چهره‌ی کارتونی (فقط چشم، ابرو و دهان)؛ همه در صفحه‌ی «استوری‌بورد پروژه».',
    steps: ['در «استوری‌بورد و تصویر»، تب اول «استوری‌بورد پروژه» را باز کن', 'اگر هنوز استوری‌بورد ندارد «استوری‌بورد + تصویرها» را بزن؛ شات‌ها، برگه‌ی کاراکتر و محیط ساخته می‌شوند و روبات شروع می‌کند', 'هر شات: ساخت دوباره، ⭐ انتخاب بین نسخه‌ها، تصویر خودت (بکش و رها کن)، باز کردن در فتوشاپ', 'چند شات را تیک بزن و «دوباره برای انتخاب‌شده‌ها» را بزن؛ تب‌های «استودیو پرامپت» و «کتابخانه» هم هنوز هستند'],
    done: 'هر شات یک تصویر در 04_board دارد',
    tip: 'تصویرهای ساخته‌شده‌ی قبلی بعد از بستن برنامه دوباره استفاده می‌شوند؛ لازم نیست از اول بسازی.' },
  { id: 'ps', min: 15, opt: true, title: 'فتوشاپ',
    what: 'تمیزکاری شات‌ها و ساخت تامبنیل، بدون Import و Export دستی.',
    steps: ['فتوشاپ را باز کن؛ Trilomo خودش وصل می‌شود', 'روی شات «باز کن در فتوشاپ» را بزن', 'کارت را بکن و Save بزن؛ تصویر در استوری‌بورد و تایم‌لاین به‌روز می‌شود'],
    done: 'شات‌های لازم اصلاح شده‌اند و تامبنیل 1280×720 ساخته شده',
    tip: 'اکشن‌های خودت را می‌شود روی چند شات با هم اجرا کرد.' },
  { id: 'mascot', min: 10, title: 'لومو',
    what: 'لومو با لیپ‌سینک، چهره، دست و لحظه‌ها؛ ۲ تا ۳ بار در هر شورت.',
    steps: ['ساده‌ترین راه: در تدوین داخلی «رندر لومو» را بزن', 'برای کنترل کامل، استودیو لومو را باز کن و چهره‌ها و لحظه‌ها را تنظیم کن', 'برای کار در افتر: یک بار تنظیمات › لومو › «نصب پنل افتر»، بعد در افتر Window › Trilomo Lumo.jsx (دکمه‌ی Studio پنل همین صفحه را باز می‌کند)'],
    done: 'لومو در تایم‌لاین تدوین دیده می‌شود',
    tip: 'لومو داستان را پیش نمی‌برد؛ فقط چند لحظه‌ی کوتاه و بامزه.' },
  { id: 'motion', min: 15, opt: true, title: 'موشن و افتر',
    what: 'کامپ خودکار در افتر با Ken Burns، پارالاکس و کپشن تک‌کلمه‌ای.',
    steps: ['افتر را باز کن و پنل Trilomo Bridge را نصب کن', '«بساز در افتر» را بزن', 'رندر را از همین‌جا با aerender بگیر'],
    done: 'رندر افتر در پوشه‌ی پروژه است',
    tip: 'اگر تدوین داخلی کافی است، این مرحله را رد کن.' },
  { id: 'edit', min: 20, title: 'تدوین',
    what: 'تدوین کامل داخل Trilomo: پیش‌نمایش زنده، تایم‌لاین، میم و افکت، لومو و کپشن.',
    steps: ['«کارگردانی AI» را بزن تا حرکت دوربین و ترنزیشن‌ها چیده شوند', '«ریتم» را بزن تا کات‌ها روی صدا بنشینند', 'تغییرها را به فارسی بنویس، مثلاً «شات ۳ زوم اوت با فلش»', '«رندر پیش‌نمایش» را بزن و نگاه کن'],
    done: 'پیش‌نمایش بدون مشکل پخش می‌شود',
    tip: 'Space پخش، S برش، Ctrl+Z برگشت. اگر پریمیر را ترجیح می‌دهی، از تب «سکانس در پریمیر» بساز.' },
  { id: 'qc', min: 5, title: 'کنترل کیفیت',
    what: 'چک خود فایل نهایی: طول، کات در دقیقه، هوک، بلندی صدا، فریم سیاه، سکوت و مجوزها.',
    steps: ['«اجرای کنترل کیفیت» را بزن', 'هر مورد قرمز یک دکمه‌ی «برو درستش کن» دارد', 'دوباره اجرا کن تا همه سبز یا زرد شوند'],
    done: 'کنترل کیفیت آماده‌ی انتشار را نشان می‌دهد',
    tip: 'داوری Gemini اختیاری است و یک نگاه دوم به چند فریم می‌اندازد.' },
  { id: 'export', min: 5, title: 'خروجی و انتشار',
    what: 'فایل نهایی 1080×1920 با بلندی −14 LUFS، متن انتشار، Credits و تامبنیل.',
    steps: ['در تدوین «خروجی نهایی» را بزن', 'متن انتشار و Credits را کپی کن', 'آپلود در یوتیوب را خودت انجام بده و محتوای مصنوعی را اعلام کن'],
    done: 'ویدیو در یوتیوب است',
    tip: 'Trilomo هیچ‌وقت خودکار آپلود نمی‌کند.' },
];
const GUIDE_KEYS = [
  ['همه‌جا', [['Ctrl K', 'پالت فرمان: هر صفحه یا کاری را بنویس'], ['F1', 'پالت فرمان'], ['Ctrl B', 'جمع کردن نوار کناری'], ['Alt 1 … Alt 0', 'رفتن به مرحله‌ی ۱ تا ۱۰'], ['Ctrl Shift K', 'پالت فرمان از داخل هسته‌ی محتوا یا استودیو لومو']]],
  ['تدوین داخلی', [['Space', 'پخش و توقف'], ['← →', 'یک فریم جلو یا عقب (با Shift یک ثانیه)'], ['S', 'برش شات زیر پلی‌هد'], ['Delete', 'حذف انتخاب'], ['Ctrl Z / Ctrl Y', 'برگشت و دوباره'], ['+ / −', 'بزرگ و کوچک کردن تایم‌لاین'], ['Home / End', 'اول و آخر ویدیو'], ['Esc', 'برداشتن انتخاب']]],
  ['صدای سریع', [['Ctrl Enter', 'ساختن تیک']]],
];
const GUIDE_NEW = [
  ['lumo', 'نسخه‌ی ۱.۰: لومو داخل Trilomo', 'استودیو لومو، لیپ‌سینک، کارگردان و رندر جزئی از خود برنامه‌اند. پنل افتر اسمش «Trilomo Lumo» است و از تنظیمات › لومو نصب می‌شود. داده‌های قبلی یک بار کپی شدند و پوشه‌ی قبلی دست نخورده است.'],
  ['upload', 'یک نصب، یک آپدیت', 'یک Setup و یک زیپ همه‌چیز را دارد: هسته‌ی محتوا، لومو و پنل‌های ادوبی. پنل افتر لومو هم با آپدیت Trilomo به‌روز می‌شود.'],
  ['pulse', 'جدول «هیچ چیز کم نشود» کامل', 'همه‌ی صفحه‌ها، دکمه‌ها، تنظیمات و امکانات هر دو برنامه‌ی قبلی، خودکار با نسخه‌ی قبلی مقایسه می‌شوند (سلامت سیستم).'],
  ['rocket', 'تمام‌خودکار', 'از موضوع (یا بدون موضوع) تا فایل نهایی و متن انتشار بدون توقف؛ تا ۵ ویدیو پشت سر هم. موتورها خودشان روشن می‌شوند و اگر برنامه‌ای آماده نباشد صبر می‌کند و دوباره امتحان می‌کند.'],
  ['pulse', 'همیشه می‌دانی چه خبر است', 'بالای پنجره، در هر صفحه: کاری که الان انجام می‌شود، مرحله‌اش، پیام زنده و زمان. با کلیک، جزئیات و دکمه‌ی «نمایش».'],
  ['image', 'استوری‌بورد داخل خود Trilomo', 'شات‌ها و تصویرهایشان، روبات زنده، ⭐ انتخاب، ساخت دوباره، تصویر خودت و فتوشاپ در یک صفحه. هیچ دکمه‌ای دیگر به داشبورد پرونده نمی‌برد.'],
  ['sliders', 'دکمه‌های پنجره بالا سمت راست', 'پنهان کردن، تمام‌صفحه (F11)، بزرگ کردن و بستن، به ترتیب ویندوز.'],
  ['brush', 'تم روشن تازه', 'خنثی و تمیز به جای کرمی؛ همان رنگ انبه‌ای و فیروزه‌ای برای تأکید. هسته‌ی محتوا و استودیو لومو داخل Trilomo هم همین را می‌گیرند.'],
  ['download', 'نصب با Setup', 'TrilomoSetup.exe همه‌چیز را خودش آماده می‌کند: پایتون (اگر نداشته باشی)، پنجره‌ی برنامه، ffmpeg و WebView2. منوی استارت، آیکون دسکتاپ و حذف از «برنامه‌ها» هم دارد. نصب از زیپ (INSTALL_TRILOMO.bat) هم همین کارها را می‌کند.'],
  ['upload', 'آپدیت از فایل', 'زیپ آپدیت Trilomo را هر جای پنجره رها کن. قبل از نصب می‌بینی چه چیزی عوض می‌شود. تنظیمات، کلیدها، کتابخانه، پروژه‌ها و لومو‌ها دست نمی‌خورند. تنظیمات › نسخه و آپدیت.'],
  ['undo', 'پشتیبان و برگرداندن', 'قبل از هر آپدیت از فایل‌هایی که عوض می‌شوند پشتیبان گرفته می‌شود. اگر وسط کار خطا بدهد، خودش همه را برمی‌گرداند؛ بعداً هم با یک کلیک برمی‌گردد (۶ پشتیبان آخر هر برنامه).'],
  ['pulse', 'سلامت نصب', 'پایتون، پنجره، WebView2، ffmpeg، فضای دیسک، و طرح‌ها، پایتون رندر و پنل افتر لومو در یک فهرست. هر مشکلی کنارش دکمه‌ی درست کردن دارد.'],
  ['logo', 'آیکون تازه', 'لومو با همان چشم‌های نیمه‌باز، تخت و هم‌رنگ پالت کانال؛ روی دسکتاپ روشن و تیره خوانا است.'],
  ['brush', 'ظاهر تازه', 'رنگ‌های گرم‌تر و استوایی‌تر، یک رنگ اصلی (انبه‌ای)، بدون گرادیان و درخشش. خط انبه‌ای نشان می‌دهد کجا هستی: مرحله، تب و پلی‌هد.'],
  ['image', 'خانه‌ی تازه', 'صحنه‌ی کلبه‌ی تدوین کنار لاگون، با همه‌ی دکمه‌ها و آمارهای قبلی.'],
  ['spark', 'یک خانواده آیکون', 'همه‌ی ایموجی‌های رابط به آیکون‌های خطی یکدست تبدیل شدند. لومو نشان رنگی خودش را دارد.'],
  ['sliders', 'ظاهر یکدست برای هسته‌ی محتوا و استودیو لومو', 'داخل Trilomo همان رنگ و فونت را می‌گیرند؛ فایل‌های خودشان دست نخورده. خاموش کردن: تنظیمات، روشن شدن خودکار.'],
  ['info', 'این راهنما', 'مسیر قدم‌به‌قدم با زمان هر قدم و تیک‌های ذخیره‌شده، میان‌برها و لینک «راهنمای این مرحله» بالای هر مرحله.'],
];

SYS.guide = ({ id: 'guide', ic: 'info', t: 'راهنما', sub: 'قدم‌به‌قدم · میان‌برها', d: 'مسیر ساخت یک ویدیو، قدم‌به‌قدم با زمان هر قدم؛ تیک‌ها ذخیره می‌شوند.',
  tabs: [{ t: 'قدم‌به‌قدم', page: 'guide', sub: 'steps' }, { t: 'میان‌برها', page: 'guide', sub: 'keys' }, { t: 'تازه‌های ۰.۹', page: 'guide', sub: 'new' }] });

const GD = { cfg: null, open: null };
async function gCfg(force) {
  if (!GD.cfg || force) { try { GD.cfg = await (await fetch('/api/config')).json(); } catch (e) { GD.cfg = {}; } }
  GD.cfg.guide = GD.cfg.guide || {}; GD.cfg.guide.done = GD.cfg.guide.done || {};
  return GD.cfg.guide;
}
function gSave(upd) { return api('/api/config', { guide: upd }); }
const gTime = m => m >= 60 ? `${fa(Math.floor(m / 60))} ساعت${m % 60 ? ' و ' + fa(m % 60) + ' دقیقه' : ''}` : `${fa(m)} دقیقه`;

PAGES.guide = async (pg, t) => {
  const g = await gCfg();
  if (!g.seen) { g.seen = true; gSave({ seen: true }); }
  if (t.sub === 'keys') {
    pg.innerHTML = `<div class="gd-wrap">${GUIDE_KEYS.map(([h, rows]) => `<section class="card gd-keys"><h3>${h}</h3>
      <dl>${rows.map(([k, v]) => `<div><dt>${k.split(' / ').map(x => x.split(' ').map(y => `<kbd>${esc(y)}</kbd>`).join(' ')).join(' <span class="faint">یا</span> ')}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl></section>`).join('')}</div>`;
    pg.onclick = null; return;
  }
  if (t.sub === 'new') {
    const li = arr => `<ul class="gd-new">${arr.map(([i, h, d]) => `<li>${ic(i)}<div><b>${esc(h)}</b><p>${esc(d)}</p></div></li>`).join('')}</ul>`;
    pg.innerHTML = `<div class="gd-wrap"><section class="card"><h3>تازه‌های نسخه‌ی ۰.۹</h3><p class="sub">یک سیستم یکپارچه و تمام‌خودکار. هیچ قابلیتی حذف نشده.</p>
      ${li(GUIDE_NEW.slice(0, 5))}</section><section class="card"><h3>تازه‌های نسخه‌ی ۰.۸</h3><p class="sub">نصب با یک Setup و آپدیت از فایل برای هر سه برنامه، با پشتیبان و برگرداندن. هیچ قابلیتی حذف نشده.</p>
      ${li(GUIDE_NEW.slice(5, 10))}</section><section class="card"><h3>تازه‌های نسخه‌ی ۰.۷</h3><p class="sub">هیچ قابلیتی حذف نشده؛ فقط ظاهر یکدست شده و راهنما اضافه شده.</p>
      ${li(GUIDE_NEW.slice(10))}</section></div>`;
    pg.onclick = null; return;
  }
  const man = GUIDE.filter(s => s.id !== 'auto' && s.id !== 'full');
  const total = man.filter(s => !s.opt).reduce((a, s) => a + s.min, 0), all = man.reduce((a, s) => a + s.min, 0);
  const nDone = man.filter(s => g.done[s.id]).length;
  const card = (s, i) => {
    const st = byId(s.id === 'full' ? 'auto' : s.id), on = !!g.done[s.id], open = GD.open === s.id;
    return `<article class="gd-step${on ? ' done' : ''}${open ? ' open' : ''}" id="gd-${s.id}">
      <header data-g="toggle" data-id="${s.id}">
        <button class="gd-check${on ? ' on' : ''}" data-g="done" data-id="${s.id}" title="${on ? 'برداشتن تیک' : 'یاد گرفتم'}" aria-pressed="${on}">${on ? ic('ok') : ''}</button>
        <span class="gd-n">${s.id === 'auto' ? ic('bolt') : s.id === 'full' ? ic('rocket') : fa(st.n)}</span>
        <div class="grow"><b>${esc(s.title)}</b>${s.opt ? '<span class="gd-opt">اختیاری</span>' : ''}<p>${esc(s.what)}</p></div>
        ${s.min ? `<span class="gd-min">${ic('clock')} ${gTime(s.min)}</span>` : ''}
        <span class="gd-car">${ic('down')}</span>
      </header>
      <div class="gd-body">
        <ol>${s.steps.map(x => `<li>${esc(x)}</li>`).join('')}</ol>
        <p class="gd-donewhen">${ic('flag')} <span>تمام است وقتی ${esc(s.done)}</span></p>
        <p class="gd-tip">${ic('bulb')} <span>${esc(s.tip)}</span></p>
        <div class="row"><button class="btn sm pri" data-g="go" data-id="${s.id}">برو به ${esc(st.t.replace(/\s*⚡/, ''))}</button>
          <button class="btn sm ghost" data-g="done" data-id="${s.id}">${on ? 'برداشتن تیک' : 'یاد گرفتم'}</button></div>
      </div></article>`;
  };
  pg.innerHTML = `<div class="gd-wrap">
    <section class="gd-top card">
      <div class="grow"><h3>ساخت یک ویدیو، قدم‌به‌قدم</h3>
        <p class="sub">هر قدم را باز کن، کار را در همان مرحله انجام بده و وقتی یاد گرفتی تیکش را بزن. تیک‌ها ذخیره می‌شوند.</p></div>
      <div class="gd-sum"><div><b>${fa(nDone)}<span>/${fa(man.length)}</span></b><small>قدم یاد گرفته</small></div>
        <div><b>${gTime(total)}</b><small>زمان مسیر اصلی</small></div><div><b>${gTime(all)}</b><small>با قدم‌های اختیاری</small></div></div>
      <div class="gd-bar"><i style="width:${Math.round(nDone / man.length * 100)}%"></i></div>
    </section>
    ${card(GUIDE[0])}${card(GUIDE[1])}
    <div class="sect-t"><h3>مسیر دستی</h3><span class="line"></span>${nDone ? '<button class="btn sm ghost" data-g="reset">پاک کردن همه‌ی تیک‌ها</button>' : ''}</div>
    <div class="gd-list">${man.map(card).join('')}</div></div>`;
  pg.onclick = async ev => {
    const b = ev.target.closest('[data-g]'); if (!b) return;
    const k = b.dataset.g, id = b.dataset.id;
    if (k === 'done') { ev.stopPropagation(); const v = !g.done[id]; g.done[id] = v; await gSave({ done: { [id]: v } }); PAGES.guide(pg, t); return; }
    if (k === 'toggle') { GD.open = GD.open === id ? null : id; $$('.gd-step', pg).forEach(a => a.classList.toggle('open', a.id === 'gd-' + GD.open)); return; }
    if (k === 'go') { go(id === 'full' ? 'auto' : id); return; }
    if (k === 'reset') { if (!confirm('همه‌ی تیک‌های راهنما پاک شوند؟')) return; const d = {}; Object.keys(g.done).forEach(x => d[x] = false); g.done = {}; await gSave({ done: d }); PAGES.guide(pg, t); }
  };
  if (GD.open) { const a = $('#gd-' + GD.open, pg); if (a) a.scrollIntoView({ block: 'center' }); }
};

/* "راهنمای این مرحله" under each stage title */
function guideOpenFor(id) { GD.open = id; go('guide', 0); }
const _renderHeadG = renderHead;
renderHead = function () {
  _renderHeadG();
  const d = $('#shDesc'); if (!d) return;
  const has = GUIDE.some(s => s.id === S.view);
  let a = $('#shHelp');
  if (!has) { if (a) a.remove(); return; }
  if (!a) { a = document.createElement('button'); a.id = 'shHelp'; a.className = 'sh-help'; a.onclick = () => guideOpenFor(S.view); d.after(a); }
  a.innerHTML = `${ic('info')} راهنمای این مرحله`;
};

/* first run: one quiet strip on Home */
const _homeG = PAGES.home;
PAGES.home = function (pg, t) {
  const r = _homeG.apply(this, arguments);
  gCfg().then(g => {
    if (g.seen || g.hide_strip || S.view !== 'home' || $('#gdStrip', pg)) return;
    const hero = $('.hero', pg); if (!hero) return;
    const el = document.createElement('div');
    el.id = 'gdStrip'; el.className = 'gd-strip';
    el.innerHTML = `${ic('info')}<span class="grow">اولین بار است؟ راهنمای قدم‌به‌قدم، کل مسیر یک ویدیو را با زمان هر قدم نشان می‌دهد.</span>
      <button class="btn sm" data-gs="open">باز کردن راهنما</button><button class="btn sm ghost" data-gs="hide" title="دیگر نشان نده">${ic('x')}</button>`;
    el.onclick = ev => { const b = ev.target.closest('[data-gs]'); if (!b) return;
      if (b.dataset.gs === 'open') go('guide', 0); else { g.hide_strip = true; gSave({ hide_strip: true }); el.remove(); } };
    hero.after(el);
  });
  return r;
};
