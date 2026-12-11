(function () {
/* Trilomo Studio 0.10.6 - native content pages: library (memes / sounds / my creations), finding on the internet, saved,
   prompt studio + image robot, script lab (writer, fact check, jury, storyboard, voice + episode, overnight batch, Lumo story, skill),
   credits + copyright check, the Pinicore dossier, keys + library settings.
   They run inside the Trilomo window itself (no frames); data comes from the built-in content core through /cx/ (same origin). */
const CX = { view: 'library', booted: false };
const CX_HTML = "\n<div id=\"cx_app\">\n <aside id=\"cx_side\">\n  \n  <nav id=\"cx_nav\">\n   <div class=\"sec\">کتابخانه</div>\n   <div id=\"navShelves\"></div>\n   <div class=\"sec\">کالکشن‌ها</div>\n   <div id=\"navPacks\"></div>\n   <div id=\"navKinds\"></div>\n   <div class=\"sec\">مجوز / ریسک</div>\n   <div id=\"navLics\"></div>\n   <div class=\"sec\">ابزارها</div>\n   <a onclick=\"guideOpen()\">🧭 ساخت ویدیو قدم‌به‌قدم</a>\n   <a data-route=\"dash\" href=\"#/dash\">📚 داشبورد پرونده (Pinicore)</a>\n   <a data-route=\"finder\" href=\"#/finder\">🌐 یافتن از اینترنت <span class=\"k\">F</span></a>\n   <a onclick=\"openDl()\">⬇️ افزودن از لینک</a>\n   <a data-route=\"saved\" href=\"#/saved\">⭐ نشان‌شده‌ها <span class=\"n\" id=\"savedN\"></span></a>\n   <a data-route=\"studio\" href=\"#/studio\">🎨 استودیو پرامپت <span class=\"k\">P</span></a>\n   <a data-route=\"script\" href=\"#/script\">🧪 آزمایشگاه اسکریپت <span class=\"k\">L</span></a>\n   <a onclick=\"openAiTag()\">🏷️ تگ هوشمند <span class=\"n\" id=\"aiN\"></span></a>\n   <a href=\"https://labs.google/fx/tools/flow\" target=\"_blank\" rel=\"noreferrer\">🎬 Google Flow ↗</a>\n   <a data-route=\"credits\" href=\"#/credits\">📜 Credits برای یوتیوب</a>\n   <a data-route=\"settings\" href=\"#/settings\">⚙️ تنظیمات و کلیدها</a>\n   <a onclick=\"rescan()\">🔄 اسکن دوباره‌ی پوشه‌ها</a>\n   \n  </nav>\n  </aside>\n\n <div id=\"cx_mainwrap\">\n  <div id=\"cx_top\">\n   <button class=\"iconbtn\" onclick=\"ctoggleSide()\" title=\"منو\" aria-label=\"منو\">☰</button>\n   <div id=\"cx_crumb\"><small>کتابخانه</small><span id=\"crumbt\">کتابخانه</span></div>\n   <div class=\"search\"><input id=\"cx_q\" placeholder=\"🔎 جست‌وجو: اسم، تگ، یا جمله‌ای که داخل کلیپ گفته می‌شود…\" autocomplete=\"off\" autofocus><span class=\"kbd\">/</span></div>\n   <select id=\"cx_mode\" title=\"نوع جست‌وجو\">\n    <option value=\"text\">🔤 متن و گفتار</option>\n    <option value=\"visual\">👁 توصیف تصویر (CLIP)</option>\n   </select>\n   <select id=\"cx_sort\" title=\"مرتب‌سازی\">\n    <option value=\"rel\">مرتبط‌ترین</option><option value=\"new\">تازه‌ترین</option><option value=\"used\">پراستفاده‌ترین</option><option value=\"short\">کوتاه‌ترین</option><option value=\"name\">اسم</option>\n   </select>\n   <button class=\"btn sec\" id=\"themebtn\" onclick=\"toggleTheme()\" title=\"حالت روشن / تاریک\"></button>\n  </div>\n\n  <main id=\"cx_main\">\n   <!-- ============ LIBRARY ============ -->\n   <section class=\"view on\" id=\"v-library\">\n    <h1>🗃️ <span id=\"libtitle\">کتابخانه</span> <span class=\"sub\" id=\"libsub\"></span></h1>\n    <div class=\"shelfbar\" id=\"shelfbar\"></div>\n    <div id=\"mineinfo\" class=\"card\" style=\"display:none;margin-bottom:14px\"></div>\n    <div id=\"packcard\" class=\"card\" style=\"display:none;margin-bottom:14px\"></div>\n    <div class=\"grid g4\" id=\"cx_kpis\" style=\"margin-bottom:16px\"></div>\n    <div class=\"filters\">\n     <span class=\"lbl\">نوع</span><span id=\"kinds\"></span>\n     <span class=\"lbl memeonly\">مجوز</span><span id=\"lics\" class=\"memeonly\"></span>\n     <span style=\"flex:1\"></span>\n     <button class=\"btn hot memeonly\" onclick=\"cgo('finder')\">🌐 یافتن از اینترنت</button>\n     <button class=\"btn sec memeonly\" onclick=\"openDl()\">⬇️ افزودن از لینک</button>\n     <button class=\"btn hot mineonly\" onclick=\"mineAdd()\">➕ افزودن عکس‌های خودم</button><input type=\"file\" id=\"minefile\" accept=\"image/*,video/*,audio/*\" multiple style=\"display:none\" onchange=\"mineUpload(this.files)\">\n    </div>\n    <details class=\"cx-tags\"><summary>تگ‌ها</summary><div id=\"cx_tags\"></div></details>\n    <div id=\"bulk\"></div>\n    <div id=\"cx_grid\"></div>\n   </section>\n\n   <!-- ============ FINDER ============ -->\n   <section class=\"view\" id=\"v-finder\">\n    <h1>🌐 یافتن از اینترنت <span class=\"sub\">فارسی بگو چی می‌خوای — خودش پیدا می‌کنه، تو تأیید می‌کنی</span></h1>\n    <div class=\"card idcard\">\n     <textarea id=\"fq\" rows=\"2\" placeholder=\"چی لازم داری؟ مثلاً: «یه آدم که یهو شوکه میشه و دهنش باز می‌مونه» · «صدای بوم وقتی جوک تموم میشه» · «سربازهای قدیمی جنگ جهانی اول»\"></textarea>\n     <div class=\"fbar\">\n      <span id=\"fkinds\"><button class=\"chip on\" data-k=\"video\">🎬 ویدیو</button><button class=\"chip on\" data-k=\"image\">🖼 عکس</button><button class=\"chip on\" data-k=\"audio\">🔊 صدا</button><button class=\"chip on\" data-k=\"meme\" title=\"YouTube · Imgflip · MyInstants — کپی‌رایت دارند\">🎭 میم واقعی</button></span>\n      <span style=\"flex:1\"></span>\n      <span class=\"muted small\">Enter = جست‌وجو · Shift+Enter = خط جدید</span>\n      <button class=\"btn hot\" id=\"fgo\" onclick=\"fsearch()\">🔎 بگرد</button>\n     </div>\n    </div>\n    <div id=\"fres\" style=\"margin-top:18px\">\n     <div class=\"empty\">هر چیزی که برای ادیت لازم داری را <b>به فارسی</b> توصیف کن. هوش مصنوعی (Gemini) منظورت را می‌فهمد، در منابع <b>بدون کپی‌رایت</b> می‌گردد<br>\n     <span class=\"ltr\" style=\"display:inline-block\">Pexels · Pixabay · Freesound · Openverse · Wikimedia Commons · NASA</span><br>\n     <b>🎭 میم واقعی</b> هم می‌گردد: کلیپ‌های کوتاه و گرین‌اسکرین <b>YouTube</b>، تمپلیت‌های <b>Imgflip</b> و صداهای میم <b>MyInstants</b> — این‌ها کپی‌رایت دارند و 🔴 «مرجع» علامت می‌خورند.<br>\n     نتایج را با نگاه‌کردن به تصویرها رتبه‌بندی می‌کند و نشانت می‌دهد. فقط چیزی دانلود می‌شود که <b>خودت تأیید کنی</b>؛ مجوز و سازنده و لینک منبع کنار فایل ذخیره می‌شود.<br>\n     برای میم‌های خیلی معروف یک پرامپت «ساخت نسخه‌ی خودم» هم می‌گیری تا نسخه‌ی بی‌دردسر خودت را بسازی.</div>\n    </div>\n   </section>\n\n   <!-- ============ STUDIO ============ -->\n   <section class=\"view\" id=\"v-studio\">\n    <h1>🎨 استودیو پرامپت <span class=\"sub\">JSON خیلی دقیق برای Google Flow — به سبک کانال خودمان، اورجینال و بی‌دردسر</span></h1>\n    <div class=\"g2s\">\n     <div class=\"card idcard\">\n      <label class=\"f\" style=\"margin-top:0\">منبع الهام</label>\n      <div class=\"srcbox\" id=\"ssrc\"></div>\n      <label class=\"f\">ایده / توضیح (فارسی هم بنویسی اوکی است)</label>\n      <textarea id=\"s_notes\" rows=\"4\" placeholder=\"مثلاً: لحظه‌ای که امپراتور می‌فهمد نقشه‌اش جواب داده و لبخند شیطانی می‌زند · یا: همین حس میم ولی با یک شترمرغ در صحرای استرالیا\"></textarea>\n      <div class=\"frow\"><div><label class=\"f\">قهرمان (اختیاری)</label><input type=\"text\" id=\"s_prot\" placeholder=\"emu, Roman legionary, manatee…\" style=\"direction:ltr\"></div>\n       <div><label class=\"f\">مکان / دوره (اختیاری)</label><input type=\"text\" id=\"s_set\" placeholder=\"1932 Australian outback…\" style=\"direction:ltr\"></div></div>\n      <div class=\"frow\" style=\"grid-template-columns:1fr 1fr 1fr\"><div><label class=\"f\">خروجی</label><select id=\"s_target\"><option value=\"both\">عکس + ویدیو</option><option value=\"image\">فقط عکس</option><option value=\"video\">فقط ویدیو</option></select></div>\n       <div><label class=\"f\">مدت ویدیو</label><select id=\"s_dur\"><option>8</option><option>6</option><option>4</option><option>10</option><option>15</option></select></div>\n       <div><label class=\"f\">چند ایده؟</label><select id=\"s_var\"><option value=\"1\">۱</option><option value=\"2\">۲</option><option value=\"3\">۳</option></select></div></div>\n      <div class=\"row\" style=\"margin:8px 0\"><span class=\"muted small\">مدل:</span><select id=\"s_tier\" class=\"tier\" onchange=\"tierPick(this)\" title=\"مدل هوش مصنوعی\"><option value=\"fast\">⚡ سریع</option><option value=\"quality\">✨ کیفیت بالاتر · 3.8</option><option value=\"hydrogen\">💎 Hydrogen · فقط کار خیلی مهم</option></select></div>\n      <div class=\"row\"><button class=\"btn hot\" id=\"s_go\" onclick=\"studioGo()\">✨ بساز</button><a class=\"btn sec\" href=\"https://labs.google/fx/tools/flow\" target=\"_blank\" rel=\"noreferrer\">🎬 Google Flow ↗</a><span class=\"muted small\" id=\"s_meter\"></span></div>\n     </div>\n     <div id=\"sres\"><div class=\"empty\">از <b>🌐 یافتن</b>، <b>کتابخانه</b> یا <b>نشان‌شده‌ها</b> روی دکمه‌ی 🎨 بزن تا آن میم منبع الهام شود — یا فقط ایده‌ات را بنویس.<br>خروجی: <b>JSON کامل</b> (صحنه، قهرمان، صورت کارتونی، دوربین، نور، تایم‌لاین ثانیه‌به‌ثانیه، صدا، negative) + پرامپت عکس Nano Banana + پرامپت ویدیو Veo + پرامپت قطعات صورت + کپشن + مراحل Flow.</div></div>\n    </div>\n    <h2>📚 تاریخچه‌ی پرامپت‌ها <span class=\"sub\">همه ذخیره می‌شوند · ⭐ = نگه‌داشتنی</span></h2>\n    <div class=\"phist\" id=\"shist\"></div>\n   </section>\n\n   <!-- ============ SCRIPT LAB ============ -->\n   <section class=\"view\" id=\"v-script\">\n    <h1>🧪 آزمایشگاه اسکریپت <span class=\"sub\">اسکریپت بنویس با فکت‌چک — یا اسکریپت خودت را بده: میمِ هر خط، استوری‌بورد Flow، نمره با ۷ قانون، ایده‌ی شوخی</span></h1>\n    <div class=\"tabs\" id=\"sc_mode\"><button class=\"chip on\" data-m=\"write\" onclick=\"scMode('write')\">✍️ نوشتن اسکریپت</button><button class=\"chip\" data-m=\"lab\" onclick=\"scMode('lab')\">🧪 اسکریپت دارم</button><button class=\"chip\" data-m=\"story\" onclick=\"scMode('story')\">📖 داستان لومو و اسکیل</button></div>\n    <div class=\"card idcard\" id=\"wr_card\">\n     <div class=\"frow\" style=\"grid-template-columns:1.6fr 1fr\">\n      <div><label class=\"f\">دسته‌بندی <span class=\"muted small\">— از داده‌ی واقعی: موفق حتی در کانال‌های نوپا</span></label><select id=\"wr_cat\" onchange=\"wrCat()\"><option value=\"\">🎲 خودت بهترین را انتخاب کن</option></select></div>\n      <div><label class=\"f\">قالب</label><div id=\"wr_fmt\"><button class=\"chip on\" data-f=\"short\" onclick=\"wrFmt('short')\">📱 شورت ۴۵–۶۰ ث</button><button class=\"chip\" data-f=\"long\" onclick=\"wrFmt('long')\">🎬 بلند ۸–۱۲ دقیقه</button></div></div>\n     </div>\n     <div id=\"wr_catinfo\" class=\"muted small\" style=\"margin:2px 0 8px\"></div>\n     <div class=\"row\" style=\"gap:12px;margin-bottom:8px;flex-wrap:wrap\"><div id=\"wr_fmtsel\"><label class=\"f\" style=\"display:inline\">قالب شورت:</label> <select id=\"wr_format\" class=\"tier\" style=\"min-width:250px\"><option value=\"\">🎲 خودکار (کم‌استفاده‌ترین در ۶ قسمت اخیر)</option></select></div>\n      <label class=\"chk\" style=\"margin:0\" title=\"عادی: فقط طنز خشک خود متن + لومو. با این تیک: شوخی بیشتر (از تکنیک‌های اسکریپت‌های واقعی)\"><input type=\"checkbox\" id=\"wr_jokes\"> <span>😂 شوخی اضافه</span></label></div>\n     <label class=\"f\">موضوع <span class=\"muted small\">(اختیاری — فارسی یا انگلیسی · خالی بماند = خودش بهترین ایده را انتخاب می‌کند)</span></label>\n     <input type=\"text\" id=\"wr_topic\" style=\"width:100%;box-sizing:border-box\" placeholder=\"مثلاً: یک شب زمستانی برای سرباز رومی در دیوار هادریان\">\n     <details style=\"margin-top:6px\"><summary class=\"muted small\" style=\"cursor:pointer\">یادداشت برای نویسنده (اختیاری)</summary><textarea id=\"wr_notes\" rows=\"2\" style=\"width:100%;box-sizing:border-box\" placeholder=\"مثلاً: قهرمان یک گربه باشد · پایانش تلخ باشد · اسم Pliny نیاید\"></textarea></details>\n     <div class=\"row\" style=\"margin-top:8px;justify-content:space-between\"><span class=\"muted small\">🧾 هر ادعا با منبع ویکی‌پدیا چک و در صورت نیاز خودکار اصلاح می‌شود</span><select id=\"wr_tier\" class=\"tier\" onchange=\"tierPick(this)\" title=\"مدل هوش مصنوعی\"><option value=\"fast\">⚡ سریع</option><option value=\"quality\">✨ کیفیت بالاتر · 3.8</option><option value=\"hydrogen\">💎 Hydrogen · فقط کار خیلی مهم</option></select></div>\n     <div class=\"sact\" id=\"wr_act\"><button class=\"btn hot\" onclick=\"wrGo('script',this)\">✍️ بنویس</button><button class=\"btn\" onclick=\"wrGo('ideas',this)\">💡 اول ۶ ایده بده</button></div>\n     <details id=\"bt_det\" style=\"margin-top:10px\" ontoggle=\"if(this.open)btPoll()\"><summary style=\"cursor:pointer\"><b>🌙 ساخت شبانه</b> <span class=\"muted small\">۱ تا ۵ ویدیو پشت هم، وقتی خوابی: اسکریپت → استوری‌بورد → عکس Flow → صدا → تدوین اولیه → بسته‌ی آپلود</span> <span id=\"bt_badge\"></span></summary><div id=\"bt_box\" style=\"margin-top:8px\"></div></details>\n    </div>\n    <div class=\"card idcard\" id=\"sc_card\" style=\"display:none\">\n     <textarea id=\"sc_txt\" rows=\"9\" style=\"direction:ltr;text-align:left;font-size:14px;line-height:1.7\" placeholder=\"Paste your English voice-over script here…&#10;&#10;(برای «😂 ایده‌ی شوخی» فقط موضوع یا یک واقعیت بنویس — فارسی هم اوکی است)\" oninput=\"scWC()\"></textarea>\n     <div class=\"row\" style=\"margin-top:6px;justify-content:space-between\"><span class=\"muted small\" id=\"sc_wc\">۰ کلمه</span>\n      <select id=\"sc_tier\" class=\"tier\" onchange=\"tierPick(this)\" title=\"مدل هوش مصنوعی\"><option value=\"fast\">⚡ سریع</option><option value=\"quality\">✨ کیفیت بالاتر · 3.8</option><option value=\"hydrogen\">💎 Hydrogen · فقط کار خیلی مهم</option></select></div>\n     <details style=\"margin-top:6px\"><summary class=\"muted small\" style=\"cursor:pointer\">تنظیمات استوری‌بورد (اختیاری)</summary>\n      <div class=\"frow\"><div><label class=\"f\">قهرمان</label><input type=\"text\" id=\"sc_prot\" placeholder=\"a grumpy emu…\" style=\"direction:ltr\"></div><div><label class=\"f\">مکان / دوره</label><input type=\"text\" id=\"sc_set\" placeholder=\"1932 Australian outback…\" style=\"direction:ltr\"></div></div></details>\n     <div class=\"sact\">\n      <button class=\"btn hot\" onclick=\"scGo('match',this)\">🎭 میم برای هر خط</button>\n      <button class=\"btn\" onclick=\"scGo('storyboard',this)\">🎬 استوری‌بورد Flow</button>\n      <button class=\"btn\" onclick=\"scGo('review',this)\">✍️ بررسی با ۷ قانون</button>\n      <button class=\"btn\" onclick=\"scGo('jokes',this)\">😂 ایده‌ی شوخی و کپشن</button>\n     </div>\n    </div>\n    <div id=\"st_card\" style=\"display:none\">\n     <div class=\"grid g2\">\n      <div class=\"card idcard\"><h2 style=\"margin-top:0\">🦐 وضعیت داستان</h2><div id=\"st_snap\"></div>\n       <div class=\"row\" style=\"margin-top:12px;gap:8px\"><label class=\"f\" style=\"display:inline\">ساب فعلی:</label><input type=\"number\" id=\"st_subs\" style=\"width:120px\" min=\"0\"><button class=\"btn sec\" onclick=\"stSet()\">💾</button>\n        <button class=\"btn\" onclick=\"stPropose(this)\">💡 پیشنهاد اتفاق بعدی</button></div>\n       <details style=\"margin-top:8px\"><summary class=\"muted small\" style=\"cursor:pointer\">تغییر دستی فاز</summary><select id=\"st_phase\" onchange=\"stPhase()\"></select></details>\n       <div id=\"st_prop\"></div></div>\n      <div class=\"card idcard\"><h2 style=\"margin-top:0\">✍️ بگو چه اتفاقی افتاد <span class=\"sub\">یا بلوک STATE UPDATE را بچسبان</span></h2>\n       <textarea id=\"st_txt\" rows=\"4\" placeholder=\"مثلاً: تا قسمت ۱۲ لومو هر بار با تابلو اومد، کامنت‌ها خیلی طرفدارش بودن. قسمت ۱۰ راوی یه بار ناخواسته ازش تعریف کرد. شورت‌های F1 بهتر از بقیه گرفتن. ساب الان ۲۳۰۰ است.\"></textarea>\n       <div class=\"row\" style=\"margin-top:6px;gap:8px\"><select id=\"st_kind\" class=\"tier\"><option value=\"auto\">🤖 خودکار تشخیص بده</option><option value=\"canon\">📜 واقعیت داستان</option><option value=\"lesson\">🎓 درس (چه جواب داد)</option><option value=\"planned\">🗓 برنامه برای آینده</option></select><input type=\"number\" id=\"st_ep\" placeholder=\"قسمت\" style=\"width:80px\"><button class=\"btn hot\" onclick=\"stLore(this)\">ثبت</button></div>\n       <div id=\"st_lore\" style=\"margin-top:10px;max-height:280px;overflow:auto\"></div></div>\n     </div>\n     <div class=\"card idcard\" style=\"margin-top:14px\"><h2 style=\"margin-top:0\">🎬 قسمت‌ها <span class=\"sub\">تیک = ساختم/منتشر شد → شماره‌ی قسمت، کنن لومو و STATE به‌روز می‌شوند</span></h2><div id=\"st_eps\"></div></div>\n     <details class=\"card idcard\" style=\"margin-top:14px\" id=\"sx_det\" ontoggle=\"if(this.open)sxLoad()\"><summary style=\"cursor:pointer\"><b style=\"font-size:17px\">📈 آمار کانال و یادگیری</b> <span class=\"muted small\">بدون کلید: روزی یک بار از صفحه‌ی عمومی کانال · ساب خودکار → مرحله‌های داستان · بعد از ۱۵ ویدیو: چه چیزی در کانال خودت جواب می‌دهد</span> <span id=\"sx_badge\"></span></summary><div id=\"sx_box\" style=\"margin-top:10px\"></div></details>\n     <details class=\"card idcard\" style=\"margin-top:14px\" ontoggle=\"if(this.open)mdLoad()\"><summary style=\"cursor:pointer\"><b style=\"font-size:17px\">🎯 کانال‌های الگو</b> <span class=\"muted small\">لینک کانال و بهترین ویدیوی هر کدام، و این‌که از هر کدام چه یاد بگیری</span></summary><div id=\"st_models\"><div class=\"muted small\">…</div></div></details>\n     <div class=\"card idcard\" style=\"margin-top:14px\"><h2 style=\"margin-top:0\">🧠 اسکیل برای هر هوش مصنوعی <span class=\"sub\">پایه ثابت + STATE زنده از همین صفحه</span></h2>\n      <div class=\"row\"><a class=\"btn hot\" href=\"/cx/api/skill/zip\" download>⬇️ پوشه‌ی اسکیل (.zip)</a><a class=\"btn\" href=\"/cx/api/skill/md\" download>⬇️ تک‌فایل (.md)</a><button class=\"btn sec\" onclick=\"stState()\">👁 STATE فعلی</button></div>\n      <pre id=\"st_state\" class=\"wr-script\" style=\"display:none;font-size:12px;max-height:420px;overflow:auto\"></pre></div>\n    </div>\n    <div id=\"scres\" style=\"margin-top:16px\"></div>\n    <h2>📚 تاریخچه <span class=\"sub\">همه‌ی نتیجه‌ها ذخیره می‌شوند</span></h2>\n    <div class=\"phist\" id=\"schist\"></div>\n   </section>\n\n   <!-- ============ SAVED ============ -->\n   <section class=\"view\" id=\"v-saved\">\n    <h1>⭐ نشان‌شده‌ها <span class=\"sub\">میم‌هایی که برای بعد نگه داشتی</span></h1>\n    <h2>🗃️ از کتابخانه <span class=\"sub\" id=\"svLibN\"></span></h2>\n    <div id=\"svLib\" class=\"fgrid\"></div>\n    <h2>🔖 از اینترنت <span class=\"sub\">هنوز لازم نیست دانلودشان کنی — هر وقت خواستی ✅</span></h2>\n    <div id=\"svWeb\" class=\"fgrid\"></div>\n    <h2>🎨 پرامپت‌های ستاره‌دار</h2>\n    <div id=\"svPr\" class=\"phist\"></div>\n   </section>\n\n   <!-- ============ CREDITS ============ -->\n   <section class=\"view\" id=\"v-credits\">\n    <h1>📜 Credits برای توضیحات یوتیوب</h1>\n    <div class=\"card\">\n     <div class=\"note info\">فایل‌هایی که در این ویدیو استفاده کردی را در <a onclick=\"cgo('library')\">کتابخانه</a> با <span class=\"kbd\">Ctrl</span>+کلیک انتخاب کن تا فقط اعتبار همان‌ها ساخته شود؛ وگرنه همه‌ی فایل‌های CC BY کتابخانه می‌آیند. CC0 / Pexels / Pixabay / NASA اعتبار اجباری ندارند.</div>\n     <div class=\"row\" style=\"margin-bottom:10px\"><button class=\"btn\" onclick=\"loadCredits(true)\" id=\"credsel\">از انتخاب‌شده‌ها</button><button class=\"btn sec\" onclick=\"loadCredits(false)\">همه‌ی فایل‌های CC BY</button><span style=\"flex:1\"></span><button class=\"btn hot\" onclick=\"copyTxt($('#credtxt').value)\">📋 کپی</button></div>\n     <textarea id=\"credtxt\" style=\"min-height:260px;direction:ltr;text-align:left;font-size:12.6px;font-family:var(--ff-mono)\"></textarea>\n    </div>\n    <div class=\"card\" style=\"margin-top:16px\">\n     <h2 style=\"margin-top:0\">⚖️ بررسی ریسک کپی‌رایت <span class=\"sub\">قبل از انتشار — روی فایل‌های انتخاب‌شده</span></h2>\n     <div class=\"note info\">فایل‌هایی که در این ویدیو استفاده کردی را در <a onclick=\"cgo('library')\">کتابخانه</a> با <span class=\"kbd\">Ctrl</span>+کلیک انتخاب کن. Gemini برای هر کدام ریسک، دلیل و کار لازم (نگه دار / کوتاه کن / عوض کن / در Flow بازسازی کن) را می‌گوید + تیک «محتوای مصنوعی» یوتیوب.</div>\n     <label class=\"f\">چطور استفاده‌شان کردی؟ (اختیاری ولی دقیق‌ترش می‌کند)</label>\n     <textarea id=\"cr_note\" rows=\"2\" placeholder=\"مثلاً: Evil Kermit حدود ۲ ثانیه تمام‌صفحه، صدای خنده ۱ ثانیه، بقیه‌ی صحنه‌ها با Flow ساخته شده\"></textarea>\n     <div class=\"row\"><button class=\"btn hot\" onclick=\"crCheck(this)\">⚖️ بررسی کن</button><span class=\"muted small\" id=\"cr_n\"></span></div>\n     <div id=\"crres\"></div>\n    </div>\n   </section>\n\n   <!-- ============ DASHBOARD (v7) ============ -->\n   <section class=\"view\" id=\"v-dash\">\n    <div class=\"row\" style=\"justify-content:space-between;margin-bottom:8px\"><span class=\"muted small\">پرونده‌ی کامل Pinicore، همان فایل دست‌نخورده (Pinicore_Dossier.html). همه‌ی بخش‌ها، داده‌ها و حالت روشن/تاریک.</span><span class=\"row\" style=\"gap:6px\"><button class=\"btn sec\" onclick=\"$('#dashfile').click()\" title=\"اگر سرور فایل را پیدا نکرد، خود فایل Pinicore_Dossier.html را از روی دیسک انتخاب کن\">📂 باز کردن از فایل</button><a class=\"btn sec\" id=\"dashnew\" href=\"/cx/dashboard/\" target=\"_blank\">↗ باز کردن در تب جدا</a></span></div>\n    <input type=\"file\" id=\"dashfile\" accept=\".html,text/html\" style=\"display:none\" onchange=\"dashPick(this)\">\n    <div id=\"dashmsg\" class=\"card\" style=\"display:none;margin-bottom:10px;border-color:var(--orange,#f2a33a)\"></div>\n    <iframe id=\"dashf\" src=\"about:blank\" title=\"Pinicore Dossier\" style=\"width:100%;height:calc(100vh - 150px);border:1px solid var(--line);border-radius:18px;background:var(--panel)\"></iframe>\n   </section>\n   <section class=\"view\" id=\"v-settings\">\n    <h1>⚙️ تنظیمات و کلیدها</h1>\n    <div class=\"grid g2\">\n     <div class=\"card\">\n      <h2 style=\"margin-top:0\">🔑 کلیدهای API <span class=\"sub\">رایگان</span></h2>\n      <p class=\"muted small\" style=\"margin-top:0\">فقط در <span class=\"ltr\" style=\"display:inline-block\">config.json</span> روی همین کامپیوتر ذخیره می‌شوند. بدون کلید هم Openverse و Wikimedia و NASA کار می‌کنند. راهنمای قدم‌به‌قدم: <b class=\"ltr\" style=\"display:inline-block\">API_KEYS_GUIDE_fa.md</b></p>\n      <div class=\"kv\">\n       <b>Gemini</b><input type=\"text\" id=\"k_gemini\" placeholder=\"AIza…\"><a href=\"https://aistudio.google.com/apikey\" target=\"_blank\">گرفتن کلید ↗</a>\n       <b>Gemini پشتیبان</b><textarea id=\"k_gemini_x\" rows=\"2\" style=\"direction:ltr;font-size:12.5px\" placeholder=\"AIza… (one key per line, from other Google accounts)\"></textarea><span class=\"muted small\" title=\"هر خط یک کلید از یک اکانت گوگل دیگر. به ترتیب استفاده می‌شوند: وقتی سهمیه‌ی اولی تمام شد، بعدی.\" style=\"cursor:help\">هر خط یک کلید ⓘ</span>\n       <b>Pexels</b><input type=\"text\" id=\"k_pexels\"><a href=\"https://www.pexels.com/api/new/\" target=\"_blank\">گرفتن کلید ↗</a>\n       <b>Pixabay</b><input type=\"text\" id=\"k_pixabay\"><a href=\"https://pixabay.com/api/docs/\" target=\"_blank\">گرفتن کلید ↗</a>\n       <b>Freesound</b><input type=\"text\" id=\"k_freesound\"><a href=\"https://freesound.org/apiv2/apply/\" target=\"_blank\">گرفتن کلید ↗</a>\n       <b>NVIDIA (NIM)</b><input type=\"text\" id=\"k_nvidia\" placeholder=\"nvapi-… (اختیاری)\"><a href=\"https://build.nvidia.com/models\" target=\"_blank\" title=\"رایگان، حدود ۴۰ درخواست در دقیقه. Kimi K3.1 Pro، DeepSeek V4.1 Flash، GLM 5.3 Flash. برای گرفتن کلید، تأیید شماره‌ی موبایل لازم است.\">گرفتن کلید ↗</a>\n       <b>Proxy</b><input type=\"text\" id=\"s_px\" placeholder=\"خالی = پراکسی سیستم · مثلاً http://127.0.0.1:10809\"><span class=\"muted small\">برای Gemini از ایران</span>\n      </div>\n      <div class=\"row\" style=\"margin-top:16px\"><button class=\"btn\" onclick=\"saveSettings()\">💾 ذخیره</button><button class=\"btn sec\" onclick=\"testKeys()\">🧪 آزمایش کلیدها</button></div>\n      <div id=\"ktest\" style=\"margin-top:10px\"></div>\n      <div id=\"kstat\" style=\"margin-top:8px\"></div>\n     </div>\n     <div class=\"card\">\n      <h2 style=\"margin-top:0\">🎛️ گزینه‌ها</h2>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_by\" onchange=\"saveSettings()\"> <span>مجوز <b>CC BY</b> هم نشان داده شود <span class=\"muted small\">(با متن اعتبار خودکار برای توضیحات یوتیوب)</span></span></label>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_rr\" onchange=\"saveSettings()\"> <span><b>رتبه‌بندی هوشمند</b> با نگاه‌کردن Gemini به تصویرها <span class=\"muted small\">(دقیق‌تر؛ هر جست‌وجو ۲ درخواست از سهمیه‌ی روزانه به‌جای ۱)</span></span></label>\n      <label class=\"chk\" style=\"align-items:center\"><span>حداکثر طول کلیپ‌های YouTube در 🎭 میم واقعی</span><input type=\"text\" id=\"s_max\" style=\"width:70px;direction:ltr\" onchange=\"saveSettings()\"> <span class=\"muted small\">ثانیه</span></label>\n      <div class=\"note\" style=\"margin-top:14px\">⚠️ گوگل و YouTube آی‌پی ایران را قبول نمی‌کنند: VPN را <b>سراسری (TUN)</b> روشن کن یا آدرس پراکسی را در خانه‌ی Proxy بنویس (برای yt-dlp هم استفاده می‌شود).</div>\n      <h2>🎨 راهنمای سبک کانال <span class=\"sub\">استودیو پرامپت همیشه از این پیروی می‌کند</span></h2>\n      <textarea id=\"s_style\" rows=\"8\" style=\"direction:ltr;text-align:left;font-size:12.3px\"></textarea>\n      <div class=\"row\"><button class=\"btn\" onclick=\"saveSettings()\">💾 ذخیره‌ی سبک</button><button class=\"btn sec\" onclick=\"$('#s_style').value=window._styleDef||'';saveSettings()\">↺ پیش‌فرض</button></div>\n      <h2>🏷️ تگ هوشمند</h2>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_nimfb\" onchange=\"saveSettings()\"> <span>⚡ اگر Gemini جواب نداد، با مدل‌های رایگان NVIDIA ادامه بده <span class=\"muted small\">(پشتیبان، فقط وقتی کلید NVIDIA داری)</span></span></label>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_evh\" onchange=\"saveSettings()\"> <span>📈 امتیاز عنوان و جعبه‌ی پیشنهاد مبتنی بر داده (v7) <span class=\"muted small\">(خاموش = دقیقاً مثل v6)</span></span></label>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_noc\" onchange=\"saveSettings()\"> <span>\u0631\u0627\u0648\u06cc \u062e\u0648\u062f\u0634 \u062f\u0631 \u062a\u0635\u0648\u06cc\u0631 \u0627\u0633\u062a (Lumo) <span class=\"muted small\">(\u062e\u0627\u0645\u0648\u0634 = \u0644\u0648\u0645\u0648\u06cc \u062c\u062f\u0627\u06cc \u0642\u062f\u06cc\u0645\u06cc \u0631\u0648\u06cc \u062a\u0635\u0648\u06cc\u0631)</span></span></label>\n      <label class=\"f\">ظاهر لومو روی دوربین <span class=\"muted small\">(یک‌بار بنویس؛ همه‌ی قسمت‌ها همین طراحی را می‌گیرند)</span></label>\n      <textarea id=\"s_lumo\" rows=\"3\" style=\"direction:ltr;text-align:left;font-size:12.3px\" onchange=\"saveSettings()\"></textarea>\n      <label class=\"f\">مدت حضور فیزیکی راوی <span class=\"muted small\">(درصد شات‌هایی که لومو در تصویر دیده می‌شود)</span></label>\n      <div class=\"row\"><input type=\"number\" id=\"s_npres\" min=\"0\" max=\"100\" step=\"5\" style=\"width:80px;direction:ltr\" onchange=\"saveSettings()\"><span class=\"muted small\">٪</span><span style=\"flex:1\"></span><label class=\"f\" style=\"display:inline\">ریتم تدوین</label><select id=\"s_cprof\" onchange=\"saveSettings()\"><option value=\"pinicore\">پینیکور — کات تند</option><option value=\"mack\">مک‌اسپیس — تیکه‌های بلند</option></select></div>\n      <label class=\"chk\"><input type=\"checkbox\" id=\"s_aiauto\" onchange=\"saveSettings()\"> <span>بعد از هر اسکن، فایل‌های جدید را خودکار تگ بزن <span class=\"muted small\">(از سهمیه‌ی رایگان Gemini کم می‌کند)</span></span></label>\n      <label class=\"chk\" style=\"align-items:center\"><span>حداکثر درخواست در دقیقه</span><input type=\"text\" id=\"s_airpm\" style=\"width:60px;direction:ltr\" onchange=\"saveSettings()\"> <span class=\"muted small\">(رایگان flash-lite ≈ ۱۰–۱۵)</span></label>\n      <h2>🗃️ کتابخانه <span class=\"sub\">پوشه‌ی منبع داده‌ها</span></h2>\n      <label class=\"f\">آدرس پوشه‌ی کتابخانه <span class=\"muted small\">(هر خط یک پوشه)</span></label>\n      <textarea id=\"s_libfolders\" rows=\"3\" style=\"direction:ltr;font-size:12.5px\" onchange=\"saveSettings()\" placeholder=\"F:\\Projects\\Youtube\\MemeVault\\library\"></textarea>\n      <div class=\"note\" style=\"margin-top:6px\">⚠️ تغییر این آدرس فقط مسیر اسکن را تغییر می‌دهد؛ فایل‌های قدیمی در پوشه‌ی جدیدی که بنویسی پیدا نمی‌شوند. آدرس درست خودت را بنویس تا کتابخانه‌ی قدیمی برگردد.</div>\n      <h2>🖥️ وضعیت سیستم</h2>\n      <div id=\"sysinfo\" class=\"small\"></div>\n     </div>\n    </div>\n   </section>\n  </main>\n </div>\n</div>\n<div id=\"cx_scrim\" onclick=\"ctoggleSide(false)\"></div>\n\n<div id=\"cx_drawer\"></div>\n\n<div class=\"modal\" id=\"simdlg\" onclick=\"if(event.target===this)this.classList.remove('open')\"><div class=\"box\">\n <div class=\"row\" style=\"margin-top:0;justify-content:space-between\"><h3 style=\"margin:0\">🔍 شبیه این</h3><button class=\"btn sec\" onclick=\"$('#simdlg').classList.remove('open')\">✕</button></div>\n <div id=\"simbody\"></div>\n</div></div>\n<div class=\"modal\" id=\"aitag\" onclick=\"if(event.target===this)this.classList.remove('open')\"><div class=\"box\">\n <div class=\"row\" style=\"margin-top:0;justify-content:space-between\"><h3 style=\"margin:0\">🏷️ تگ هوشمند با Gemini</h3><button class=\"btn sec\" onclick=\"$('#aitag').classList.remove('open')\">✕</button></div>\n <div class=\"muted small\" style=\"line-height:1.9\">Gemini فریم هر فایل + اسم + متن گفتار را نگاه می‌کند و <b>تگ حس، حرکت، سوژه، اسم میم</b> و یک <b>توضیح انگلیسی + فارسی</b> اضافه می‌کند — حتی کلیپ‌های بی‌صدا هم با «پوزخند» یا «awkward» پیدا می‌شوند. تگ‌های خودت پاک نمی‌شوند. هر درخواست ۶ فایل را با هم می‌فرستد (۱۰۰ فایل ≈ ۱۷ درخواست از ۵۰۰ رایگان روزانه).</div>\n <div id=\"aibody\"></div>\n</div></div>\n<div class=\"modal\" id=\"cx_dl\"><div class=\"box\">\n <h3>⬇️ افزودن از لینک</h3><div class=\"muted small\">YouTube / TikTok / X / …</div>\n <label class=\"f\">لینک</label><input type=\"text\" id=\"dlurl\" placeholder=\"https://…\">\n <div class=\"row\" style=\"margin-top:0\"><div style=\"flex:1\"><label class=\"f\">شروع (ثانیه یا 1:23)</label><input type=\"text\" id=\"dls\"></div><div style=\"flex:1\"><label class=\"f\">پایان</label><input type=\"text\" id=\"dle\"></div></div>\n <label class=\"f\">تگ‌ها (با کاما)</label><input type=\"text\" id=\"dltags\" placeholder=\"shocked, reaction\">\n <label class=\"f\">پوشه داخل کتابخانه</label><input type=\"text\" id=\"dlfolder\" value=\"_inbox\">\n <div class=\"note bad\">فایل‌های دانلودی از لینک خودکار 🔴 «فقط مرجع» علامت می‌خورند و لینک منبع ذخیره می‌شود.</div>\n <div class=\"row\"><button class=\"btn\" onclick=\"doDl()\">دانلود</button><button class=\"btn sec\" onclick=\"$('#cx_dl').classList.remove('open')\">بستن</button></div>\n <div id=\"dllog\" class=\"small muted ltr\" style=\"margin-top:8px\"></div>\n</div></div>\n\n<div id=\"cx_status\"></div><div class=\"toast\" id=\"cx_toast\"></div>\n\n";
(function () { const pg = document.getElementById('pg-cx'); if (pg) pg.innerHTML = '<div id="cx">' + CX_HTML + '</div>'; })();
function cxOn() { const p = document.getElementById('pg-cx'); return !!(p && p.classList.contains('on')); }
function cxTabOf(v) {
  const all = [byId(S.view)].concat(STAGES, TOOLS, Object.values(SYS));
  for (const x of all) { const i = (x && x.tabs || []).findIndex(t => t.page === 'cx' && (t.sub || 'library') === v && !t.call); if (i >= 0) return [x.id, i]; }
  return null;
}
function cxGo(v) {
  const t = cxTabOf(v);
  if (!t) { CX.view = v; route(); return; }
  if (S.view === t[0] && S.tab === t[1]) { CX.view = v; route(); } else go(t[0], t[1]);
}
PAGES.cx = (pg, t) => {
  CX.view = (t && t.sub) || 'library';
  /* a dialog opened from one tab (e.g. «افزودن از لینک») must not follow the user to another view */
  document.querySelectorAll('#cx .modal.open').forEach(m => m.classList.remove('open'));
  const top = document.getElementById('cx_top'); if (top) top.style.display = CX.view === 'library' ? '' : 'none';
  if (!CX.booted) { CX.booted = true; try { CX.boot(); } catch (e) { console.error(e); } }
  route();
  if (typeof gapMenus === 'function') gapMenus();   /* 1.3.8: GapGPT may have been switched on / logged in meanwhile */
  if (t && t.call && typeof window[t.call] === 'function') setTimeout(() => window[t.call](), 80);
};
/* the episode card (voice, render, rough cut, upload check) of the active project's storyboard - or the newest storyboard */
async function cxEpisode() {
  try {
    if (!SC.hist || !SC.hist.length) await scHist();
    const a = typeof act === 'function' ? act() : null, sid = a && a.links ? a.links.mv_sid : null;
    let i = SC.hist.findIndex(p => p.kind === 'storyboard' && sid != null && (p.id === sid || (p.result && p.result.source_id === sid)));
    if (i < 0) i = SC.hist.findIndex(p => p.kind === 'storyboard');
    if (i >= 0) await scOpen(i); else ctoast('هنوز استوری‌بوردی ساخته نشده');
  } catch (e) { console.error(e); }
}

const $=s=>document.querySelector(s);
const cesc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtD=d=>{d=+d||0;const m=Math.floor(d/60),s=Math.floor(d%60);return m+':'+String(s).padStart(2,'0')};
const fmtN=n=>Number(n||0).toLocaleString('en-US');
const ST={kind:'',lic:'',tag:'',sel:new Set(),items:[],view:'library',facets:null,shelf:(()=>{try{return localStorage.getItem('mv-shelf')||'memes'}catch(e){return 'memes'}})()};
const KINDS=[['','🗂️','همه‌ی فایل‌ها'],['video','🎬','ویدیو'],['gif','🌀','GIF'],['image','🖼','عکس / تمپلیت'],['audio','🔊','صدا'],['green','🟩','گرین‌اسکرین']];
const LICS=[['','','همه‌ی مجوزها'],['green','green','امن'],['yellow','yellow','کم‌ریسک'],['red','red','فقط مرجع']];
const VIEWT={library:'کتابخانه',finder:'یافتن از اینترنت',credits:'Credits',settings:'تنظیمات',studio:'استودیو پرامپت',saved:'نشان‌شده‌ها',script:'آزمایشگاه اسکریپت',dash:'داشبورد پرونده'};
async function capi(u,body,afterRender=false){const r=await fetch(u,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});return appJson(r,afterRender)}
function ctoast(t){const e=$('#cx_toast');e.textContent=t;e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',1800)}
function copyTxt(t){try{navigator.clipboard.writeText(t);ctoast('کپی شد')}catch(e){ctoast('کپی نشد')}}

/* ---------- theme (same as dashboard) ---------- */
function setThemeBtn(){const l=document.documentElement.getAttribute('data-theme')==='light';$('#themebtn').textContent=l?'🌙 تاریک':'☀️ روشن';const m=document.querySelector('meta[name=theme-color]');if(m)m.content=l?'#fbf6ee':'#0b1513'}
function toggleTheme(){const n=document.documentElement.getAttribute('data-theme')==='light'?'dark':'light';document.documentElement.setAttribute('data-theme',n);try{localStorage.setItem('trilomo-theme',n)}catch(e){}setThemeBtn();dashTheme()}
function ctoggleSide(on){const s=$('#cx_side'),o=on??!s.classList.contains('open');s.classList.toggle('open',o);$('#cx_scrim').classList.toggle('on',o)}

/* ---------- routing ---------- */
function cgo(v){cxGo(v)}
function route(){
  const v=(CX.view||'library');ST.view=VIEWT[v]?v:'library';
  document.querySelectorAll('.view').forEach(e=>e.classList.toggle('on',e.id==='v-'+ST.view));
  $('#crumbt').textContent=ST.view==='library'?libTitle():VIEWT[ST.view];
  $('#cx_mode').style.visibility=$('#cx_sort').style.visibility=ST.view==='library'?'visible':'hidden';
  drawNav();ctoggleSide(false);$('#cx_mainwrap').scrollTop=0;
  if(ST.view==='finder')setTimeout(()=>$('#fq').focus(),30);
  if(ST.view==='settings')openSettings();
  if(ST.view==='credits')loadCredits(ST.sel.size>0);
  if(ST.view==='studio'){drawSrc();loadHist();setTimeout(()=>$('#s_notes').focus(),30)}
  if(ST.view==='saved')loadSaved();
  if(ST.view==='script'){scHist();scWC();wrInit()}
  if(ST.view==='dash')dashOpen();
  if(ST.view==='credits')crCount();
}

function libTitle(){const k=KINDS.find(x=>x[0]===ST.kind),l=LICS.find(x=>x[0]===ST.lic);return (ST.shelf==='mine'?'🎨 ساخته‌های من':'🎭 میم‌ها')+(ST.kind?' · '+k[2]:'')+(ST.lic?' · '+l[2]:'')+(ST.tag?' · #'+ST.tag:'')}

/* ---------- sidebar + facets ---------- */
function setF(k,v){ST[k]=v;if(ST.view!=='library')cgo('library');drawNav();search()}
function drawNav(){
  const f=ST.facets;if(!f)return;const lib=ST.view==='library';drawShelves();
  $('#navKinds').innerHTML=KINDS.map(([k,e,l])=>`<a class="${lib&&ST.kind===k?'active':''}" onclick="setF('kind','${k}')">${e} ${l}<span class="n">${fmtN(k?(f.kinds[k]||0):f.total)}</span></a>`).join('');
  $('#navLics').innerHTML=LICS.map(([k,c,l])=>`<a class="${lib&&ST.lic===k?'active':''}" onclick="setF('lic','${k}')">${c?`<span class="dot ${c}"></span>`:'🛡️'} ${l}<span class="n">${k?fmtN(f.license[k]||0):''}</span></a>`).join('');
  $('#cx_tags').innerHTML=(ST.tag?`<a class="tg active" onclick="setF('tag','')">✕ ${cesc(ST.tag)}</a>`:'')+(f.tags.slice(0,150).map(([t,n])=>`<a class="tg ${ST.tag===t?'active':''}" onclick='setF("tag",${cesc(JSON.stringify(t))})'>#${cesc(t)}<span class="n">${n}</span></a>`).join('')||'<div class="muted small" style="padding:4px 12px">هنوز تگی نیست</div>');
  document.querySelectorAll('#cx_nav a[data-route]').forEach(a=>a.classList.toggle('active',a.dataset.route===ST.view));
  $('#kinds').innerHTML=KINDS.map(([k,e,l])=>`<button class="chip ${ST.kind===k?'on':''}" onclick="setF('kind','${k}')">${e} ${k?l:'همه'}<span class="n">${fmtN(k?(f.kinds[k]||0):f.total)}</span></button>`).join('');
  $('#lics').innerHTML=LICS.map(([k,c,l])=>`<button class="chip ${ST.lic===k?'on':''}" onclick="setF('lic','${k}')">${c?`<span class="dot ${c}"></span>`:''}${k?l:'همه'}<span class="n">${k?fmtN(f.license[k]||0):''}</span></button>`).join('');
  if(f.saved){$('#aiN').textContent=f.saved.ai_todo?fmtN(f.saved.ai_todo):'';window._aiS=f.saved}
  if(f.saved)$('#savedN').textContent=fmtN(f.saved.fav+f.saved.web+f.saved.starred_prompts)||'';
  $('#cx_kpis').innerHTML=[['کل فایل‌ها',f.total],['ویدیو و GIF',(f.kinds.video||0)+(f.kinds.gif||0)],['صدا',f.kinds.audio||0],['🟢 امن برای انتشار',f.license.green||0]].map(([l,v])=>`<div class="card kpi"><div class="v">${fmtN(v)}</div><div class="l">${l}</div></div>`).join('');
  $('#libtitle').textContent=libTitle();if(ST.view==='library')$('#crumbt').textContent=libTitle();
  if(PK.list.length)drawPacks();
}
async function loadFacets(){ST.facets=await capi('/cx/api/tags?shelf='+ST.shelf);drawNav();if(!PK._boot){PK._boot=1;packPoll()}}
/* ---------- two shelves — 🎭 memes (images + sounds) · 🎨 my creations ---------- */
try{document.body.classList.toggle('shelf-mine',ST.shelf==='mine')}catch(e){}
const SHELVES=[['memes','🎭','کتابخانه‌ی میم‌ها','عکس، گیف، ویدیو و صدای میم'],['mine','🎨','ساخته‌های من','عکس‌های ربات Flow و عکس‌های خودت']];
function setShelf(sh){if(ST.shelf===sh&&ST.view==='library')return;ST.shelf=sh;try{localStorage.setItem('mv-shelf',sh)}catch(e){}ST.kind='';ST.lic='';ST.tag='';ST.sel.clear&&ST.sel.clear();
  document.body.classList.toggle('shelf-mine',sh==='mine');if(ST.view!=='library')cgo('library');loadFacets().then(search)}
function drawShelves(){const f=ST.facets||{},n=f.shelves||{};
  const b=SHELVES.map(([k,e,t,d])=>`<button class="${ST.shelf===k?'on':''}" onclick="setShelf('${k}')"><span class="e">${e}</span><span><b>${t}</b><small>${d}</small></span><span class="n">${fmtN(n[k]||0)}</span></button>`).join('');
  if($('#shelfbar'))$('#shelfbar').innerHTML=b;
  if($('#navShelves'))$('#navShelves').innerHTML=SHELVES.map(([k,e,t])=>`<a class="sh ${ST.view==='library'&&ST.shelf===k?'active':''}" onclick="setShelf('${k}')">${e} ${t}<span class="n">${fmtN(n[k]||0)}</span></a>`).join('');
  const mi=$('#mineinfo');if(mi){mi.style.display=ST.shelf==='mine'?'':'none';
    if(ST.shelf==='mine')mi.innerHTML=`<div class="small" style="line-height:2">🎨 اینجا فقط تصاویر ساخته‌ی خودت است و با میم‌ها قاطی نمی‌شود. عکس‌های <b>ربات Flow</b> خودکار اینجا می‌آیند. عکس‌های خودت را هم با «➕ افزودن عکس‌های خودم» اضافه کن، یا مستقیم داخل این پوشه بریز:<br><span class="ltr path" style="display:inline-block">${cesc(f.mine_dir||'library/in_house')}</span><br><span class="muted">پیشنهادهای میم در استوری‌بورد و اسکریپت فقط از «🎭 کتابخانه‌ی میم‌ها» می‌آیند.</span></div>`}}
/* ---------- 1.3.2: ready-made collections — «کالکشن معروف 1» = folder library/کالکشن معروف 1 (folder name = tag) ---------- */
const PK={list:[],job:null,open:'',t:0};
async function loadPacks(){try{const r=await capi('/cx/api/packs');PK.list=r.packs||[];PK.job=r.job||null}catch(e){PK.list=[]}drawPacks()}
function packOf(tag){return PK.list.find(p=>p.folder===tag)}
function drawPacks(){const nav=$('#navPacks');if(!nav)return;
  nav.innerHTML=PK.list.map(p=>{const have=p.have_videos+p.have_images+(p.have_sounds||0),tot=p.videos+p.images+(p.sounds||0),run=p.job&&p.job.running;
    return `<a class="sh ${ST.view==='library'&&ST.tag===p.folder?'active':''}" onclick='openPack(${cesc(JSON.stringify(p.id))})'>${p.kind==='sfx'?'🔊':'📦'} ${cesc(p.name)}<span class="n">${run?'⏳ ':''}${fmtN(have)}/${fmtN(tot)}</span></a>`}).join('')||'<div class="muted small" style="padding:4px 12px">کالکشنی نیست</div>';
  drawPackCard()}
function openPack(id){const p=PK.list.find(x=>x.id===id);if(!p)return;ST.shelf='memes';try{localStorage.setItem('mv-shelf','memes')}catch(e){}
  document.body.classList.remove('shelf-mine');ST.kind='';ST.lic='';ST.tag=p.folder;if(ST.view!=='library')cgo('library');loadFacets().then(search);drawPacks()}
function drawPackCard(){const c=$('#packcard');if(!c)return;const p=packOf(ST.tag);
  if(!p||ST.view!=='library'||ST.shelf==='mine'){c.style.display='none';return}
  c.style.display='';const j=p.job,run=j&&j.running,pct=j&&j.total?Math.round(100*j.done/j.total):0,full=p.have_videos>=p.videos&&p.have_images>=p.images&&(p.have_sounds||0)>=(p.sounds||0),tot=p.videos+p.images+(p.sounds||0),sfx=p.kind==='sfx';
  c.innerHTML=`<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center"><b style="font-size:17px">${sfx?'🔊':'📦'} ${cesc(p.name)}</b>
    <span class="muted small">${full?'✅ کامل نصب شده':run?'⏳ در حال دانلود روی همین کامپیوتر…':'هنوز کامل نصب نشده'}</span></div>
   ${PK.list.length>1?`<div class="packrow" style="margin:8px 0 2px">${PK.list.map(x=>`<button class="btn ${x.id===p.id?'':'sec'}" style="padding:4px 10px;font-size:12.5px" onclick='openPack(${cesc(JSON.stringify(x.id))})'>${x.kind==='sfx'?'🔊':'📦'} ${cesc(x.name)}</button>`).join('')}</div>`:''}
   <div class="packnums">${p.videos?`<span>🎬 ویدیوی میم <b>${fmtN(p.have_videos)}</b>/${fmtN(p.videos)}</span>`:''}${p.images?`<span>🖼️ عکس میم <b>${fmtN(p.have_images)}</b>/${fmtN(p.images)}</span>`:''}${p.sounds?`<span>🔊 افکت صوتی <b>${fmtN(p.have_sounds||0)}</b>/${fmtN(p.sounds)}</span>`:''}</div>
   ${run?`<div class="pbar"><i style="width:${pct}%"></i></div><div class="small">${fmtN(j.done)}/${fmtN(j.total)} · ✓ ${fmtN(j.ok)} · ⤼ ${fmtN(j.skip)} قبلاً بود · ✗ ${fmtN(j.fail)}${j.current?' · '+cesc(j.current):''}</div>`:''}
   ${j&&!run&&j.finished?`<div class="small" style="margin-top:6px">آخرین نصب: ✓ ${fmtN(j.ok)} تازه · ⤼ ${fmtN(j.skip)} قبلاً بود · ✗ ${fmtN(j.fail)} نشد${j.fail?' — دوباره «نصب» بزن تا فقط همان‌ها دوباره امتحان شوند':''}</div>`:''}
   ${j&&j.errors&&j.errors.length?`<details><summary class="small">جزئیات خطاها (${j.errors.length})</summary><div class="packerr">${j.errors.map(cesc).join('<br>')}</div></details>`:''}
   <div class="packrow">${run?`<button class="btn sec" onclick="packStop()">⏹ توقف</button>`:`<button class="btn hot" onclick="packInstall('${p.id}','all')">⬇️ ${full?'بررسی دوباره':'نصب همه'} (${fmtN(tot)})</button>
     ${p.images&&(p.videos||p.sounds)?`<button class="btn sec" onclick="packInstall('${p.id}','images')">🖼️ فقط عکس‌ها</button>`:''}${p.videos&&(p.images||p.sounds)?`<button class="btn sec" onclick="packInstall('${p.id}','videos')">🎬 فقط ویدیوها</button>`:''}${p.sounds&&(p.images||p.videos)?`<button class="btn sec" onclick="packInstall('${p.id}','sounds')">🔊 فقط صداها</button>`:''}`}</div>
   <div class="small muted" style="margin-top:10px;line-height:1.9">فایل‌ها روی کامپیوتر خودت دانلود می‌شوند (ویدیوها با yt-dlp؛ اگر فیلترشکن لازم است در تنظیمات، پراکسی را بگذار). ${sfx?'صداها فقط به‌صورت mp3 کوتاه در پوشه‌های دسته‌بندی (sounds/…) ذخیره می‌شوند (حدود ۱۵ تا ۳۰ دقیقه). هر صدا برچسب انگلیسی و جمله‌ی «Use:» دارد تا «تطبیق متن با میم» خودش افکت مناسب هر جمله را پیدا کند.':'اول عکس‌ها (چند ثانیه)، بعد ویدیوها (حدود ۲۰ تا ۴۰ دقیقه). هر مورد برچسب احساس/موقعیت و جمله‌ی «Use:» دارد تا «تطبیق متن با میم» خودش پیدا کند.'} نیمه‌کاره ماند؟ دوباره نصب بزن؛ فقط باقی‌مانده‌ها دانلود می‌شوند.<br>${cesc(p.note_fa||'')}<br><span class="ltr path" style="display:inline-block">${cesc(p.path)}</span></div>`}
function openFamous1(){openPackId('famous_1')}
function openPackId(id){(PK.list.length?Promise.resolve():loadPacks()).then(()=>openPack(id))}
async function packInstall(id,what){const r=await capi('/cx/api/packs/install',{id,what});ctoast(r.busy?'یک نصب دیگر در جریان است':r.ok?'⬇️ نصب کالکشن شروع شد':'نشد: '+(r.error||''));packPoll()}
async function packStop(){await capi('/cx/api/packs/stop',{});ctoast('⏹ بعد از فایل‌های در حال دانلود متوقف می‌شود');packPoll()}
async function packPoll(){clearTimeout(PK.t);await loadPacks();const run=PK.job&&PK.job.running;
  if(run||PK._was){const d=PK.job?PK.job.ok:0;if(!run||d-(PK._d||0)>=10){PK._d=d;loadFacets();search()}}
  PK._was=run;if(run)PK.t=setTimeout(packPoll,2500)}
function mineAdd(){$('#minefile').click()}
async function mineUpload(files){files=[...(files||[])];if(!files.length)return;let ok=0,bad=0;
  for(let k=0;k<files.length;k++){const f=files[k];ctoast(`⬆️ ${k+1}/${files.length}: ${f.name}`);
    try{const r=await fetch(`/cx/api/mine/upload?name=${encodeURIComponent(f.name)}&last=${k===files.length-1?1:0}`,{method:'POST',body:f});const j=await r.json();j.ok?ok++:bad++}catch(e){bad++}}
  $('#minefile').value='';ctoast(`🎨 ${ok} فایل به «ساخته‌های من» اضافه شد${bad?` · ${bad} مورد نشد`:''} — چند ثانیه‌ی دیگر در لیست می‌آیند`);setTimeout(()=>{loadFacets();search()},2500);setTimeout(()=>{loadFacets();search()},7000)}

/* ---------- library ---------- */
let _deb;function goSearch(){clearTimeout(_deb);_deb=setTimeout(search,120)}
async function search(){
  const p=new URLSearchParams({q:$('#cx_q').value,kind:ST.kind,lic:ST.lic,tag:ST.tag,sort:$('#cx_sort').value,mode:$('#cx_mode').value,shelf:ST.shelf});
  const t0=performance.now();const r=await capi('/cx/api/search?'+p);ST.items=r.items;
  const ms=Math.round(performance.now()-t0);
  $('#libsub').textContent=`${fmtN(r.items.length)} نتیجه · ${ms} ms`;
  $('#cx_grid').innerHTML=r.items.length?r.items.map(card).join(''):`<div class="empty">چیزی پیدا نشد.<br>فایل‌ها را داخل پوشه‌ی کتابخانه بریز؛ خودکار ایندکس می‌شوند — یا از <a onclick="cgo('finder')">🌐 یافتن از اینترنت</a> پیدا کن.<br><span class="ltr path" style="display:inline-block">${cesc((window._folders||[]).join(' · '))}</span></div>`;
  $('#cx_grid').dataset.ms=ms;
  bindLib('#cx_grid');
}
function bindLib(sel){
  document.querySelectorAll(sel+' .mcard').forEach(el=>{
    el.onmouseenter=()=>hoverPlay(el,true);el.onmouseleave=()=>hoverPlay(el,false);
    el.onclick=e=>{const id=+el.dataset.id;if(e.ctrlKey||e.metaKey){ST.sel.has(id)?ST.sel.delete(id):ST.sel.add(id);el.classList.toggle('sel');drawBulk();return}openItem(id,+el.dataset.t||0)}
  });
}
function card(it){
  const snip=it.snip?cesc(it.snip).replace(/\x02/g,'<mark>').replace(/\x03/g,'</mark>'):cesc(it.transcript||'');
  const thumb=it.kind==='audio'?'<div class="aud">🔊</div>':it.thumb?`<img loading="lazy" src="/cx/thumb?id=${it.id}">`:'<div class="aud">⏳</div>';
  return `<div class="mcard ${ST.sel.has(it.id)?'sel':''}" data-id="${it.id}" data-kind="${it.kind}" data-t="${it.hit_t||0}">
   <div class="media">${thumb}<span class="ov lic ${it.license}"></span><button class="ov star ${it.fav?'on':''}" title="نشان کردن" onclick="event.stopPropagation();favItem(${it.id},this)">${it.fav?'★':'☆'}</button><span class="ov kind">${it.kind}${it.green?' · GS':''}${it.status==='new'?' · ⏳':''}${it.status==='error'?' · ⚠':''}</span>${it.duration?`<span class="ov dur">${fmtD(it.duration)}</span>`:''}</div>
   <div class="meta"><div class="nm" title="${cesc(it.name)}">${cesc(it.name)}</div><div class="snip">${snip||'<span style="opacity:.5">—</span>'}</div><div class="tgs">${cesc((it.tags||'').split(',').filter(Boolean).map(t=>'#'+t).join(' '))}</div></div></div>`;
}
function hoverPlay(el,on){
  const k=el.dataset.kind;if(k!=='video'&&k!=='gif')return;const m=el.querySelector('.media');
  if(on){el._tm=setTimeout(()=>{if(k==='gif'){const i=m.querySelector('img');if(i){i.dataset.s=i.src;i.src='/cx/media?id='+el.dataset.id}return}
    const v=document.createElement('video');v.src='/cx/media?id='+el.dataset.id+'#t='+(+el.dataset.t||0);v.muted=true;v.autoplay=true;v.loop=true;v.playsInline=true;v.className='hv';v.style.cssText='position:absolute;inset:0';m.appendChild(v)},250)}
  else{clearTimeout(el._tm);const v=m.querySelector('video.hv');if(v){v.pause();v.remove()}const i=m.querySelector('img');if(i&&i.dataset.s){i.src=i.dataset.s;delete i.dataset.s}}
}
async function openItem(id,t){
  $('#simdlg').classList.remove('open');
  const it=await capi('/cx/api/item?id='+id);const D=$('#cx_drawer');
  const src='/cx/media?id='+id;
  const player=it.kind==='video'?`<video src="${src}#t=${t}" controls autoplay></video>`:it.kind==='audio'?`<audio src="${src}" controls autoplay></audio>`:`<img src="${src}">`;
  D.innerHTML=`<div class="dhead"><span><span class="badge b-info">${cesc(it.kind)}</span>${it.width?`<span class="badge">${it.width}×${it.height}</span>`:''}<span class="badge">${fmtD(it.duration)}</span><span class="badge">${(it.size/1048576).toFixed(1)} MB</span><span class="badge">استفاده: ${it.uses}</span></span><button class="btn sec" onclick="closeD()">✕</button></div>
  <div class="player">${player}</div><h2>${cesc(it.name)}</h2><div class="path">${cesc(it.path)}</div>
  ${it.ai_desc?`<div class="note info aidesc">🤖 ${cesc(it.ai_desc)}</div>`:''}
  <div class="row"><button class="btn" onclick="cact('reveal',${id})">📂 نمایش در Explorer</button><button class="btn sec" onclick="cact('copyfile',${id})">📋 کپی خود فایل</button><button class="btn sec" onclick="cact('copy',${id})">🔗 کپی مسیر</button><button class="btn sec star ${it.fav?'on':''}" onclick="favItem(${id},this)">${it.fav?'★ نشان‌شده':'☆ نشان کن'}</button><button class="btn hot" onclick='toStudio({type:"library item",item_id:${id},name:${cesc(JSON.stringify(it.name))},tags:${cesc(JSON.stringify(it.tags||""))},transcript:${cesc(JSON.stringify((it.transcript||"").slice(0,300)))},thumb_local:"/cx/thumb?id=${id}"})'>🎨 نسخه‌ی خودم</button><button class="btn sec" onclick="simOpen({item_id:${id}})">🔍 شبیه این</button><button class="btn sec" onclick="aiOne(${id})">🏷️ ${it.ai_done?'تگ هوشمند دوباره':'تگ هوشمند'}</button></div>
  <label class="f">مجوز / ریسک</label><div class="licsel">${[['green','امن'],['yellow','کم‌ریسک'],['red','فقط مرجع']].map(([k,l])=>`<button class="btn sec ${k} ${it.license===k?'on':''}" onclick="setLic(${id},'${k}',this)"><span class="dot ${k}"></span> ${l}</button>`).join('')}</div>
  ${it.attribution?`<label class="f">متن اعتبار (CC BY) — باید در توضیحات ویدیو بیاید</label><div class="attr"><span style="flex:1">${cesc(it.attribution)}</span><button class="btn sec" style="padding:2px 9px" onclick='copyTxt(${cesc(JSON.stringify(it.attribution))})'>📋</button></div>`:''}
  <label class="f">تگ‌ها (با کاما) — حس، کاراکتر، منبع، کاربرد</label><input type="text" id="e_tags" value="${cesc(it.tags)}">
  <label class="f">لینک منبع</label><input type="text" id="e_src" value="${cesc(it.source)}" placeholder="https://knowyourmeme.com/…">
  <label class="f">یادداشت (کجا بدرد می‌خورد؟ منشأ؟)</label><textarea id="e_notes">${cesc(it.notes)}</textarea>
  <div class="row"><button class="btn hot" onclick="save(${id})">💾 ذخیره <span class="kbd" style="background:transparent;border-color:rgba(0,0,0,.25);color:inherit">Ctrl Enter</span></button></div>
  ${it.error==="NO_WHISPER"?`<div class="note">🎙 متن گفتار این فایل هنوز ساخته نشده، چون مدل Whisper دانلود نشده است. وقتی مدل آماده شود خودکار ساخته می‌شود (README: بخش Whisper).</div>`:it.error?`<div class="note bad ltr">⚠ ${cesc(it.error)}</div>`:''}
  <h3 style="margin-top:22px">متن گفتار ${it.lang?'<span class="badge">'+cesc(it.lang)+'</span>':''} <span class="muted small" style="font-weight:500">— کلیک = پرش به همان لحظه</span></h3>
  <div>${(it.segments||[]).map(s=>`<div class="tr-seg" onclick="seek(${s.t})"><span class="t">${fmtD(s.t)}</span><span>${cesc(s.x)}</span></div>`).join('')||'<div class="muted small">'+(it.status==='new'?'در صف پردازش…':'گفتاری تشخیص داده نشد')+'</div>'}</div>`;
  D.classList.add('open');D._id=id;
}
function seek(t){const v=$('#cx_drawer video,#cx_drawer audio');if(v){v.currentTime=t;v.play()}}
function closeD(){const D=$('#cx_drawer');D.classList.remove('open');const v=D.querySelector('video,audio');if(v)v.pause()}
async function save(id){await capi('/cx/api/item',{id,tags:$('#e_tags').value,source:$('#e_src').value,notes:$('#e_notes').value});ctoast('ذخیره شد');loadFacets();search()}
async function setLic(id,k,b){await capi('/cx/api/item',{id,license:k});b.parentNode.querySelectorAll('button').forEach(x=>x.classList.remove('on'));b.classList.add('on');loadFacets();search()}
async function cact(a,id){const r=await capi('/cx/api/'+a,{id});ctoast(a==='reveal'?'باز شد':a==='copyfile'?'فایل کپی شد — در Premiere/Explorer Ctrl+V':'مسیر کپی شد');if(a==='copy'&&navigator.clipboard)try{navigator.clipboard.writeText(r.path)}catch(e){}}
function drawBulk(){const b=$('#bulk');$('#credsel').textContent=`از انتخاب‌شده‌ها (${ST.sel.size})`;if(!ST.sel.size){b.style.display='none';return}b.style.display='flex';
  b.innerHTML=`<b>${ST.sel.size} انتخاب‌شده</b><input type="text" id="btag" placeholder="افزودن تگ" style="width:180px;direction:ltr"><button class="btn" onclick="bulk({add_tag:$('#btag').value})">+ تگ</button><button class="btn sec" onclick="bulk({license:'green'})"><span class="dot green"></span> امن</button><button class="btn sec" onclick="bulk({license:'yellow'})"><span class="dot yellow"></span> کم‌ریسک</button><button class="btn sec" onclick="bulk({license:'red'})"><span class="dot red"></span> فقط مرجع</button><button class="btn sec" onclick="cgo('credits')">📜 Credits این‌ها</button><span style="flex:1"></span><button class="btn sec" onclick="ST.sel.clear();drawBulk();search()">لغو انتخاب</button>`}
async function bulk(o){await capi('/cx/api/bulk',{ids:[...ST.sel],...o});ctoast('انجام شد');loadFacets();search()}
async function rescan(){await capi('/cx/api/rescan',{});ctoast('اسکن شروع شد')}
function openDl(){$('#cx_dl').classList.add('open');$('#dlurl').focus()}
async function doDl(){const u=$('#dlurl').value.trim();if(!u)return;await capi('/cx/api/download',{url:u,start:$('#dls').value,end:$('#dle').value,tags:$('#dltags').value,folder:$('#dlfolder').value});ctoast('دانلود شروع شد');$('#dlurl').value=''}
async function cpoll(){
  try{const s=await capi('/cx/api/status');window._folders=s.folders;window._sys=s;
    const busy=s.phase!=='idle';
    $('#cx_status').innerHTML=`<span>${busy?'<span class="spin"></span> <b>'+cesc(s.phase)+'</b> '+s.done+'/'+s.total+' '+cesc(s.current):'✅ آماده'}</span><span>Whisper: <b dir="ltr">${cesc(s.whisper)}</b></span><span>CLIP: <b>${cesc(s.clip)}</b></span><span>جست‌وجو: <b>${$('#cx_grid').dataset.ms||'-'} ms</b></span>${s.ai&&s.ai.running?`<span style="cursor:pointer" onclick="openAiTag()"><span class="spin"></span> 🏷️ تگ هوشمند <b>${s.ai.done}/${s.ai.total}</b></span>`:''}<span class="gemini-meter" title="درخواست‌های Gemini امروز (سهمیه‌ی رایگان flash-lite ≈ ۵۰۰)">Gemini امروز: <b>${s.gemini_today||0}</b>/500 <i><b style="width:${Math.min(100,(s.gemini_today||0)/5)}%"></b></i></span>${s.last_error?`<span style="color:var(--red)" title="${cesc(s.last_error)}">⚠ خطا</span>`:''}`;
    $('#dllog').innerHTML=(s.downloads||[]).map(d=>`${d.status==='done'?'✅':d.status==='error'?'❌':'⏳'} ${cesc(d.url)} ${cesc(d.msg)}`).join('<br>');
    if(ST.view==='settings')drawSys();
    aiPoll(s.ai||{});
    if(busy||poll._busy){if(!busy){loadFacets();search()}else if(s.done!==poll._d){poll._d=s.done;if(s.done%5===0){loadFacets();search()}}}
    poll._busy=busy;
  }catch(e){$('#cx_status').innerHTML='<span style="color:var(--red)">اتصال به سرور قطع است — run.bat را اجرا کنید</span>'}
  setTimeout(cpoll,1500)}

/* ================= web finder ================= */
const F={res:[],have:{},sel:new Set(),kind:'',plan:null,busy:false};
const SRCN={pexels:'Pexels',pixabay:'Pixabay',freesound:'Freesound',openverse:'Openverse',wikimedia:'Wikimedia',nasa:'NASA',youtube:'YouTube',imgflip:'Imgflip',myinstants:'MyInstants'};
const fmtV=n=>n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e3?Math.round(n/1e3)+'K':n||'';
function openFinder(){cgo('finder')}
function closeFinder(){cgo('library');document.querySelectorAll('#v-finder audio,#v-finder video').forEach(m=>m.pause())}
document.querySelectorAll('#fkinds .chip').forEach(b=>b.onclick=()=>b.classList.toggle('on'));
$('#fq').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();fsearch()}});
async function fsearch(q){
  q=(q??$('#fq').value).trim();if(!q||F.busy)return;$('#fq').value=q;
  const kinds=[...document.querySelectorAll('#fkinds .chip.on')].map(b=>b.dataset.k);if(!kinds.length)return ctoast('حداقل یک نوع را انتخاب کن');
  F.busy=true;$('#fgo').disabled=true;$('#fgo').innerHTML='<span class="spin"></span> در حال گشتن…';
  $('#fres').innerHTML='<div class="empty"><span class="spin"></span> هوش مصنوعی دارد درخواستت را می‌فهمد، ۶ منبع را هم‌زمان می‌گردد و نتایج را نگاه می‌کند…<br><span class="small">معمولاً ۵ تا ۲۰ ثانیه</span></div>';
  try{const [r,h]=await Promise.all([capi('/cx/api/web/search',{q,kinds}),capi('/cx/api/web/have')]);if(r.error)throw r.error;F.res=r.results||[];F.have=h;F.plan=r;F.sel.clear();F.kind='';drawFinder()}
  catch(e){$('#fres').innerHTML='<div class="note bad ltr">'+cesc(e)+'</div>'}
  F.busy=false;$('#fgo').disabled=false;$('#fgo').innerHTML='🔎 بگرد';
}
function licBadge(r){const c=r.license_code;
  if(c==='meme')return `<span class="badge b-bad" title="${cesc(r.license)}">© میم · مرجع</span>`;
  if(c==='by')return `<span class="badge b-warn" title="${cesc(r.license)}">CC BY · credit</span>`;
  const t={cc0:'CC0',pdm:'Public Domain',pexels:'Pexels License',pixabay:'Pixabay License',nasa:'NASA · PD','nasa?':'NASA · verify'}[c]||c;
  return `<span class="badge ${c==='nasa?'?'b-warn':'b-ok'}">${cesc(t)}</span>`}
function fmtB(b){return b?(b>1073741824?(b/1073741824).toFixed(1)+' GB':(b/1048576).toFixed(0)+' MB'):''}
function wcard(r,i){
  const have=F.have[r.rid];const sc=r.score==null?'':`<span class="score ${r.score>=7?'hi':r.score>=4?'mid':'lo'}" title="امتیاز تناسب از نگاه هوش مصنوعی">${r.score}/10</span>`;
  const media=r.kind==='audio'?`<div class="aud">🔊</div><button class="play" onclick="event.stopPropagation();fplay(${i},this)">▶</button>`:`<img loading="lazy" src="${cesc(r.thumb)}" referrerpolicy="no-referrer" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'aud',textContent:'🖼'}))">`;
  const src=r.source.split(':');
  return `<div class="mcard wcard ${F.sel.has(i)?'sel':''} ${have?'have':''}" data-i="${i}">
   <div class="media" onclick="fselect(${i},this)">${media}${sc}<span class="ov kind">${r.kind}${r.width?' · '+r.width+'×'+r.height:''}</span>${r.duration?`<span class="ov dur">${fmtD(r.duration)}</span>`:''}</div>
   <div class="meta"><div class="nm" title="${cesc(r.title)}">${cesc(r.title)}</div>
    <div class="by">by ${cesc(r.author||'unknown')} ${r.bytes?'· '+fmtB(r.bytes):''}${r.views?' · '+fmtV(r.views)+' views':''}</div>
    <div>${licBadge(r)}${r.gs?'<span class="badge b-ok">🟩 green screen</span>':''}<span class="badge b-info">${cesc(SRCN[src[0]]||src[0])}${src[1]?' / '+cesc(src[1]):''}</span>${have?'<span class="badge b-ok">✓ در کتابخانه</span>':''}</div>
    <div class="why">${cesc(r.why||'')}</div></div>
   <div class="acts">${have?`<button class="btn sec" onclick="cgo('library');openItem(${have},0)">📂 باز کن</button>`:`<button class="btn" onclick="fdl(${i},this)">✅ دانلود</button>`}<button class="btn sec star ${BM.has(r.rid)?'on':''}" title="نشان کردن برای بعد" onclick="bmToggle(F.res[${i}],this)">${BM.has(r.rid)?'★':'☆'}</button><button class="btn sec" title="ساخت نسخه‌ی خودم در استودیو" onclick="toStudio(srcFromR(F.res[${i}]))">🎨</button><button class="btn sec" title="شبیه این را پیدا کن" onclick="simOpen({r:F.res[${i}]})">🔍</button><a class="btn sec" href="${cesc(r.page||r.download)}" target="_blank" rel="noreferrer" title="صفحه‌ی منبع و مجوز">↗</a></div></div>`}
function drawFinder(){
  const r=F.plan,p=r.plan||{};let h='';
  if(!p._ai){h+=`<div class="note">🤖 هوش مصنوعی فعال نیست (${cesc(p._error==='NO_GEMINI_KEY'?'کلید Gemini وارد نشده':p._error==='GEMINI_QUOTA'?'سهمیه‌ی رایگان امروز تمام شده — فردا دوباره':p._error==='GEMINI_BAD_KEY'?'کلید Gemini نامعتبر است':p._error==='GEMINI_LOCATION'?'گوگل آی‌پی ایران را قبول نمی‌کند — VPN را روشن کن یا در ⚙️ Proxy را وارد کن':p._error==='GEMINI_NET'?'اتصال به گوگل وسط راه قطع شد (فیلترینگ یا VPN خاموش) — Trilomo راه‌های رایج را امتحان کرد و نرسید. VPN را روشن کن (پراکسی سیستم یا TUN) یا در ⚙️ Proxy را بنویس، مثلاً http://127.0.0.1:10809':p._error||'')}). ${/[\u0600-\u06FF]/.test($('#fq').value)?'بدون هوش مصنوعی، درخواست فارسی قابل جست‌وجو نیست — <b>به انگلیسی</b> بنویس یا کلید را در <a onclick="cgo(\'settings\')">⚙️ تنظیمات</a> وارد کن.':'جست‌وجو با همان کلمات انگلیسی انجام شد.'}</div>`}
  const mk=(r.missing_keys||[]).filter(k=>k!=='Gemini');
  if(mk.length)h+=`<div class="note">🔑 بدون کلید: <b class="ltr" style="display:inline-block">${mk.join(' · ')}</b> — نتایج کمتر است (مخصوصاً ویدیوهای استوک). <a onclick="cgo('settings')">وارد کردن کلید ←</a></div>`;
  const errs=Object.entries(r.errors||{});if(errs.length)h+=`<div class="note bad ltr">${errs.map(([k,v])=>cesc(k)+': '+cesc(v)).join('<br>')}</div>`;
  const qs=[...(p.video_queries||[]).map(q=>['🎬',q]),...(p.image_queries||[]).map(q=>['🖼',q]),...(p.audio_queries||[]).map(q=>['🔊',q]),...(p.archival_queries||[]).map(q=>['📜',q])];
  if(p.understood_fa||qs.length)h+=`<div class="card plan" style="padding:14px 18px">${p.understood_fa?'<div style="font-size:15px">🧠 <b>فهمیدم:</b> '+cesc(p.understood_fa)+'</div>':''}<div style="margin-top:6px"><span class="muted small">جست‌وجوها (کلیک = جست‌وجوی دوباره فقط با همین):</span> ${qs.map(([e,q])=>`<span class="q" onclick='fsearch(${cesc(JSON.stringify(q))})'>${e} ${cesc(q)}</span>`).join('')}</div>
    <div style="margin-top:6px">${Object.entries(r.counts||{}).map(([k,v])=>`<span class="badge ${v?'b-ok':''}">${cesc(k)} ${v}</span>`).join('')}${Object.keys(r.errors||{}).map(k=>`<span class="badge b-bad" title="${cesc(r.errors[k])}">${cesc(k)} ✕</span>`).join('')}</div>
    <div style="margin-top:6px"><span class="badge">${F.res.length} نتیجه</span><span class="badge">${(r.ms/1000).toFixed(1)}s</span>${r.reranked?'<span class="badge b-ok">رتبه‌بندی با AI ✓</span>':''}</div></div>`;
  const fm=p.famous_memes||[];
  if(fm.length)h+=`<h2>💡 میم‌های معروف مرتبط <span class="sub">پیشنهاد هوش مصنوعی — مرجع، پیدا کردن کلیپ، یا ساخت نسخه‌ی بی‌دردسر خودت</span></h2><div class="memes">${fm.map(m=>`<div class="card idcard meme"><h3>${cesc(m.name)}</h3><div style="font-size:13px">${cesc(m.why_fa||'')}</div>
    <div class="row"><a class="btn sec" target="_blank" rel="noreferrer" href="https://knowyourmeme.com/search?q=${encodeURIComponent(m.kym||m.name)}">↗ Know Your Meme</a><button class="btn hot" onclick='toStudio({type:"famous meme",name:${cesc(JSON.stringify(m.name))},why:${cesc(JSON.stringify(m.why_fa||""))}})'>🎨 ساخت نسخه‌ی خودم (JSON دقیق)</button><button class="btn sec" onclick="const e=this.closest('.meme').querySelector('.prompt');e.style.display=e.style.display==='block'?'none':'block'">⚡ پرامپت سریع</button></div>
    <div class="row" style="margin-top:6px"><button class="btn sec" onclick='fsearch(${cesc(JSON.stringify(m.name+" meme"))})'>🎭 پیدا کردن کلیپش</button></div>
    <div class="prompt">${cesc(m.recreate_prompt||'')}<div class="row"><button class="btn sec" onclick='copyTxt(${cesc(JSON.stringify(m.recreate_prompt||''))})'>📋 کپی پرامپت</button></div><div class="muted small" style="margin-top:6px;direction:rtl;text-align:right;font-family:var(--ff)">این پرامپت یک صحنه‌ی <b>اورجینال</b> با همان «حس» می‌سازد، بدون شخصیت/بازیگر/فریم اصلی → مال خودت است. اسم میم را در کپشن یا عنوان نیاور. در Flow / Gemini بچسبان.</div></div></div>`).join('')}</div>`;
  const cnt=k=>F.res.filter(x=>!k||x.kind===k).length;
  h+=`<div class="filters" style="margin-top:22px;position:sticky;top:70px;z-index:5;box-shadow:var(--shadow)"><span class="lbl">نوع</span>${[['','همه'],['video','🎬 ویدیو'],['image','🖼 عکس'],['audio','🔊 صدا']].map(([k,l])=>`<button class="chip ${F.kind===k?'on':''}" onclick="F.kind='${k}';drawFinder()">${l}<span class="n">${cnt(k)}</span></button>`).join('')}
    <span style="flex:1"></span><span id="fselbar" style="font-size:13px;font-weight:600"></span></div>`;
  const all=F.res.map((x,i)=>[x,i]).filter(([x])=>!F.kind||x.kind===F.kind);
  const memesL=all.filter(([x])=>x.license_code==='meme'),safeL=all.filter(([x])=>x.license_code!=='meme');
  if(memesL.length||(r.counts&&('YouTube' in r.counts||'Imgflip' in r.counts)))h+=`<h2>🎭 میم‌های واقعی <span class="sub">YouTube · Imgflip · MyInstants — کپی‌رایت دارند؛ دانلود با برچسب 🔴 «مرجع» در <span class="ltr" style="display:inline-block">library\\memes</span></span> <button class="btn sm sec" id="ytlbtn" style="vertical-align:middle" onclick="ytLogin()" title="اگر یوتیوب گفت ربات نیستی، یک بار با حساب گوگلت وارد شو">🔑 ورود یوتیوب</button></h2>
    <div class="note bad" style="margin-top:0">این‌ها مال سازنده‌ی اصلی‌اند. استفاده‌ی کوتاه در ویدیوی درآمدزا ممکن است claim یا محدودیت درآمد بیاورد — ریسکش با خودت است. امن‌ترین راه: «🎨 ساخت نسخه‌ی خودم» یا بخش 🟢 پایین.</div>
    ${memesL.length?`<div class="fgrid" id="fgrid">${memesL.map(([x,i])=>wcard(x,i)).join('')}</div>`:'<div class="empty">میمی با این نوع پیدا نشد.</div>'}`;
  h+=`<h2>🟢 قابل دانلود و استفاده‌ی تجاری <span class="sub">بدون کپی‌رایت</span></h2>`;
  h+=safeL.length?`<div class="fgrid">${safeL.map(([x,i])=>wcard(x,i)).join('')}</div>`:'<div class="empty">نتیجه‌ی آزادی نیامد. ساده‌تر/انگلیسی بنویس، یا روی یکی از جست‌وجوهای بالا کلیک کن.</div>';
  const used=new Set(F.res.map(x=>x.source.split(':')[0]));
  h+=`<div class="provided">${used.has('pexels')?'Photos and videos provided by <a href="https://www.pexels.com" target="_blank">Pexels</a> · ':''}${used.has('pixabay')?'Images and videos from <a href="https://pixabay.com" target="_blank">Pixabay</a> · ':''}${used.has('freesound')?'Sounds from <a href="https://freesound.org" target="_blank">Freesound</a> · ':''}${used.has('openverse')?'Search via <a href="https://openverse.org" target="_blank">Openverse</a> · ':''}${used.has('wikimedia')?'<a href="https://commons.wikimedia.org" target="_blank">Wikimedia Commons</a> · ':''}${used.has('nasa')?'<a href="https://images.nasa.gov" target="_blank">NASA Image and Video Library</a>':''}</div>
   <div class="note" style="margin-top:10px">⚠️ قبل از انتشار: آدم‌های قابل‌شناسایی را در موقعیت تحقیرآمیز/توهین‌آمیز نشان نده (شرط مجوز Pexels/Pixabay) و لوگو/برند داخل تصویر را نگه ندار. لوگوی NASA را هم استفاده نکن.</div>`;
  $('#fres').innerHTML=h;drawSelBar();if($('#ytlbtn'))ytMark();
  bindHover('#fres',i=>F.res[i]);
}
function bindHover(root,get){
  document.querySelectorAll(root+' .wcard').forEach(el=>{const r=get(+el.dataset.i);if(!r||r.kind!=='video')return;const m=el.querySelector('.media');
    if(r.source==='youtube'||r.embed){const vid=(String(r.page||'').match(/[?&]v=([\w-]{11})/)||[])[1];if(!vid&&!r.embed)return;   /* 1.5.5: YouTube's own player again (as before 1.5.3), on youtube.com so your sign-in counts */
      const src=String(r.embed||`https://www.youtube.com/embed/${vid}?autoplay=1&mute=1&controls=0&loop=1&playlist=${vid}&playsinline=1`).replace('youtube-nocookie.com','youtube.com');
      m.onmouseenter=()=>{m._t=setTimeout(()=>{if(m.querySelector('.hv'))return;const f=document.createElement('iframe');f.className='hv';f.src=src;f.allow='autoplay; encrypted-media; picture-in-picture';f.referrerPolicy='strict-origin-when-cross-origin';f.style.cssText='position:absolute;inset:0;width:100%;height:100%;border:0;pointer-events:none';m.appendChild(f)},450)};
      m.onmouseleave=()=>{clearTimeout(m._t);const f=m.querySelector('.hv');if(f)f.remove()};return}
    m.onmouseenter=()=>{m._t=setTimeout(()=>{const v=document.createElement('video');v.src=r.preview;v.muted=true;v.autoplay=true;v.loop=true;v.playsInline=true;v.className='hv';v.style.cssText='position:absolute;inset:0;object-fit:cover;width:100%;height:100%';m.appendChild(v)},300)};
    m.onmouseleave=()=>{clearTimeout(m._t);const v=m.querySelector('video.hv');if(v){v.pause();v.removeAttribute('src');v.load();v.remove()}}});
}
/* 1.5.2: YouTube «Sign in to confirm you're not a bot» -> one-time sign-in in the music robot's Chrome; its cookies go to yt-dlp */
let _ytl=null;function ytBar(t,kind){let e=$('#ytlbar');if(!e){e=document.createElement('div');e.id='ytlbar';e.style.cssText='position:fixed;bottom:18px;left:50%;transform:translateX(-50%);z-index:999;max-width:640px;padding:12px 18px;border-radius:14px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:14px;direction:rtl;text-align:right';document.body.appendChild(e)}
  e.style.background=kind==='bad'?'#5c1f1f':kind==='ok'?'#1f5c3d':'#2a2f3a';e.style.color='#fff';e.style.display=t?'block':'none';e.innerHTML=t;if(kind==='ok')setTimeout(()=>{e.style.display='none'},4000)}
function ytLogin(){if(_ytl)return _ytl;   /* 1.5.10: ONE sign-in for memes AND music, from the button at the top of the app.
   1) the robot Chrome (a real Chrome: Google accepts it; signed in to YouTube Studio there = done at once)  2) the app's own window
   (only when the robot Chrome can't run)  3) a cookies.txt file from your own browser (button in the message) */
  const fileBtn=' <button class="btn sm sec" style="margin-inline-start:6px" onclick="ytCookieFile()">📄 فایل cookies.txt</button>',x=' <button class="btn sm sec" style="margin-inline-start:6px" onclick="ytBar(\'\')">✕</button>';
  _ytl=(async()=>{ytHead('wait');let url='/cx/api/yt/login',o=await capi(url,{start:1}).catch(()=>({state:'error',msg:'هسته جواب نداد'}));
    const poll=()=>url==='/api/ytwin'?api(url,{start:0}):capi(url,{start:0});
    const run=async()=>{for(let k=0;k<400&&!['done','error'].includes(o.state);k++){ytBar('🔑 '+cesc(o.msg||'…')+fileBtn+x);await new Promise(r=>setTimeout(r,2500));o=await poll().catch(()=>o)}};
    await run();
    if(o.state==='error'&&/پیدا نشد|جواب نداد|هسته/.test(o.msg||'')){const w=await api('/api/ytwin',{start:1}).catch(()=>({state:'nowin'}));   /* no robot Chrome -> the app window */
      if(w.state!=='nowin'){url='/api/ytwin';o=w;await run()}}
    ytBar((o.state==='done'?'✅ ':'⚠️ ')+cesc(o.msg||'')+(o.state==='done'?'':fileBtn+x),o.state==='done'?'ok':'bad');
    if(o.state==='done')document.querySelectorAll('.wcard iframe.hv').forEach(f=>{f.src=f.src});ytMark();return o.state==='done'})().finally(()=>{_ytl=null;ytMark()});return _ytl}
function ytCookieFile(){let f=document.getElementById('ytckfile');if(!f){f=document.createElement('input');f.type='file';f.id='ytckfile';f.accept='.txt,text/plain';f.style.display='none';document.body.appendChild(f);
    f.onchange=async()=>{const fl=f.files&&f.files[0];f.value='';if(!fl)return;const txt=await fl.text();const o=await capi('/cx/api/yt/import',{txt}).catch(()=>({ok:false,msg:'هسته جواب نداد'}));
      ytBar((o.ok?'✅ ':'⚠️ ')+cesc(o.msg||''),o.ok?'ok':'bad');ytMark()}}
  ytBar('📄 در مرورگر خودت (Chrome / Edge / Firefox) وارد youtube.com شو، با افزونه‌ی «Get cookies.txt LOCALLY» از همان صفحه خروجی بگیر و فایلش را اینجا انتخاب کن.');f.click()}
function ytHead(st){const b=document.getElementById('ytBtn');if(!b)return;b.classList.toggle('on',st==='on');b.classList.toggle('wait',st==='wait');
  b.innerHTML=st==='on'?'✅ یوتیوب وصل است':st==='wait'?'⏳ ورود یوتیوب…':'🔑 ورود یوتیوب';
  b.title=st==='on'?'دانلود میم و آهنگ از یوتیوب با حساب تو انجام می‌شود. برای ورود دوباره کلیک کن.':'یوتیوب می‌گوید «ربات نیستی؟»: یک بار وارد شو (برای دانلود میم‌ها و آهنگ‌ها)'}
function ytMark(){capi('/cx/api/yt/login',{start:0}).then(o=>{const on=!!(o&&o.have);const b=$('#ytlbtn');if(b)b.innerHTML=on?'🔑 یوتیوب ✓':'🔑 ورود یوتیوب';if(!_ytl)ytHead(on?'on':'')}).catch(()=>{})}
(function(){const h=document.querySelector('#title .tbtns');if(h&&!document.getElementById('ytBtn')){const b=document.createElement('button');b.id='ytBtn';b.className='ytbtn';b.onclick=()=>ytLogin();h.parentNode.insertBefore(b,h);ytHead('');setTimeout(ytMark,1500)}})();
let _aud;function fplay(i,b){const r=F.res[i];if(_aud&&_aud._i===i&&!_aud.paused){_aud.pause();b.textContent='▶';return}if(_aud)_aud.pause();document.querySelectorAll('.wcard .play').forEach(x=>x.textContent='▶');_aud=new Audio(r.preview);_aud._i=i;_aud.play();b.textContent='⏸';_aud.onended=()=>b.textContent='▶'}
function fselect(i,el){const r=F.res[i];if(F.have[r.rid])return;F.sel.has(i)?F.sel.delete(i):F.sel.add(i);el.closest('.wcard').classList.toggle('sel');drawSelBar()}
function drawSelBar(){const b=$('#fselbar');if(!b)return;b.innerHTML=F.sel.size?`${F.sel.size} انتخاب‌شده <button class="btn hot" onclick="fdlSel()">✅ دانلود همه</button> <button class="btn sec" onclick="F.sel.clear();drawFinder()">لغو</button>`:'<span class="muted small" style="font-weight:500">کلیک روی تصویر = انتخاب چندتایی</span>'}
async function fdl(i,b,quiet){
  const r=F.res[i];const ok=await dlR(r,b,quiet);
  if(ok){const el=document.querySelector(`#fres .wcard[data-i="${i}"]`);if(el)el.outerHTML=wcard(r,i);F.sel.delete(i)}
  return ok}
async function dlR(r,b,quiet){
  if(F.have[r.rid])return true;
  if(r.bytes>400*1048576&&!quiet&&!confirm(`این فایل ${fmtB(r.bytes)} است (احتمالاً فیلم کامل آرشیوی). دانلود شود؟`))return false;
  let start='',end='';
  if(r.source==='youtube'&&r.duration>30&&!quiet){const a=prompt(`این کلیپ ${fmtD(r.duration)} است. فقط یک تکه؟ مثلاً 0:03-0:09 — خالی = کل کلیپ`,'');if(a===null)return false;const m=a.trim().match(/^([\d:.]+)\s*-\s*([\d:.]+)$/);if(m){start=m[1];end=m[2]}}
  if(b){b.disabled=true;b.innerHTML='<span class="spin"></span>'}
  try{let o=await capi('/cx/api/web/download',{r,start,end});
    if(o.error&&String(o.error).includes('YT_LOGIN')){ytBar('🔑 یوتیوب می‌خواهد مطمئن شود ربات نیستی. یک بار وارد شو، بعد دوباره «دانلود» را بزن. <button class="btn sm" style="margin-inline-start:8px" onclick="ytLogin()">🔑 ورود یوتیوب</button> <button class="btn sm sec" onclick="ytBar(\'\')">✕</button>');throw 'یوتیوب ورود می‌خواهد'}
    if(o.error)throw o.error;F.have[r.rid]=o.id;
    if(!quiet)ctoast(r.license_code==='by'?'دانلود شد ✓ — متن اعتبار ذخیره شد (📜 Credits)':r.license_code==='meme'?'دانلود شد ✓ — با برچسب 🔴 مرجع':'دانلود شد ✓');loadFacets();search();return true}
  catch(e){if(b){b.disabled=false;b.textContent='✅ دانلود'}ctoast('خطا: '+String(e).slice(0,80));return false}}
async function fdlSel(){const ids=[...F.sel];let ok=0;for(const i of ids){const b=document.querySelector(`.wcard[data-i="${i}"] .acts .btn`);if(await fdl(i,b,true))ok++}ctoast(`${ok} فایل دانلود شد ✓`);drawFinder()}

/* ---------- settings / credits ---------- */
async function openSettings(){const s=await capi('/cx/api/settings');for(const k of ['gemini','pexels','pixabay','freesound','nvidia'])$('#k_'+k).value=s.keys[k]||'';$('#s_nimfb').checked=s.nim_fallback!==false;$('#s_by').checked=s.allow_cc_by;$('#s_rr').checked=s.ai_rerank;$('#s_px').value=s.proxy||'';$('#s_max').value=s.meme_max_seconds||90;$('#s_style').value=s.style_guide||'';$('#s_aiauto').checked=!!s.ai_autotag;$('#s_evh').checked=s.evidence_hints!==false;$('#s_noc').checked=s.narrator_on_camera!==false;$('#s_lumo').value=s.lumo_look||'';$('#s_npres').value=s.narrator_presence??80;$('#s_cprof').value=s.cut_profile||'pinicore';$('#s_airpm').value=s.ai_rpm||10;$('#k_gemini_x').value=(s.gemini_extra||[]).join('\n');$('#s_libfolders').value=(s.library_folders||[]).join('\n');kStat();window._styleDef=s.style_default;$('#ktest').innerHTML='';drawSys()}
function openCredits(){cgo('credits')}
async function saveSettings(){const keys={};for(const k of ['gemini','pexels','pixabay','freesound','nvidia'])keys[k]=$('#k_'+k).value;await capi('/cx/api/settings',{keys,allow_cc_by:$('#s_by').checked,ai_rerank:$('#s_rr').checked,proxy:$('#s_px').value,meme_max_seconds:+$('#s_max').value||90,style_guide:$('#s_style').value,ai_autotag:$('#s_aiauto').checked,evidence_hints:$('#s_evh').checked,narrator_on_camera:$('#s_noc').checked,lumo_look:$('#s_lumo').value,narrator_presence:+$('#s_npres').value,cut_profile:$('#s_cprof').value,nim_fallback:$('#s_nimfb').checked,ai_rpm:+$('#s_airpm').value||10,gemini_extra:$('#k_gemini_x').value,library_folders:$('#s_libfolders').value.split('\n').map(x=>x.trim()).filter(Boolean)});ctoast('ذخیره شد');kStat()}
async function testKeys(){await saveSettings();$('#ktest').innerHTML='<span class="spin"></span> در حال آزمایش…';const r=await capi('/cx/api/settings/test',{});kStat();$('#ktest').innerHTML=Object.entries(r).map(([k,v])=>`<div class="trow"><span class="badge ${v==='ok'?'b-ok':v==='no key'?'':'b-bad'}">${v==='ok'?'✓ ok':cesc(v)}</span><b>${k}</b></div>`).join('')}
function drawSys(){const s=window._sys;if(!s)return;$('#sysinfo').innerHTML=`<div class="trow"><span class="ltr">${cesc(s.whisper)}</span><b>Whisper</b></div><div class="trow"><span>${cesc(s.clip)}</span><b>CLIP</b></div><div class="trow"><span class="path">${cesc((s.folders||[]).join(' · '))}</span><b>Folders</b></div><div class="trow"><span>${cesc(s.phase)} ${s.done}/${s.total}</span><b>Indexer</b></div>`}
async function loadCredits(sel){const r=await capi('/cx/api/credits',{ids:sel?[...ST.sel]:[]});$('#credtxt').value=r.text||'(هیچ فایل CC BY در انتخاب/کتابخانه نیست — اعتبار لازم نیست.)'}

/* ================= bookmarks ================= */
const BM=new Set();let BML=[];
async function loadBM(){BML=await capi('/cx/api/bookmarks');BM.clear();BML.forEach(r=>BM.add(r.rid))}
async function bmToggle(r,b){const on=!BM.has(r.rid);await capi('/cx/api/bookmark',{r,on});on?BM.add(r.rid):BM.delete(r.rid);
  if(b){b.classList.toggle('on',on);b.textContent=on?'★':'☆'}ctoast(on?'⭐ نشان شد — در «نشان‌شده‌ها»':'از نشان‌شده‌ها برداشته شد');loadFacets();if(ST.view==='saved')loadSaved()}
async function favItem(id,b){const on=!(b&&b.classList.contains('on'));await capi('/cx/api/item',{id,fav:on?1:0});
  if(b){b.classList.toggle('on',on);b.textContent=b.classList.contains('ov')?(on?'★':'☆'):(on?'★ نشان‌شده':'☆ نشان کن')}
  ctoast(on?'⭐ نشان شد':'نشان برداشته شد');loadFacets();if(ST.view==='saved')loadSaved()}
function bcard(r,i){const have=F.have[r.rid];const src=r.source.split(':');
  const media=r.kind==='audio'?`<div class="aud">🔊</div><button class="play" onclick="event.stopPropagation();bplay(${i},this)">▶</button>`:`<img loading="lazy" src="${cesc(r.thumb)}" referrerpolicy="no-referrer">`;
  return `<div class="mcard wcard ${have?'have':''}" data-i="${i}"><div class="media">${media}<span class="ov kind">${r.kind}</span>${r.duration?`<span class="ov dur">${fmtD(r.duration)}</span>`:''}</div>
   <div class="meta"><div class="nm" title="${cesc(r.title)}">${cesc(r.title)}</div><div class="by">by ${cesc(r.author||'unknown')}</div>
   <div>${licBadge(r)}<span class="badge b-info">${cesc(SRCN[src[0]]||src[0])}</span>${r.gs?'<span class="badge b-ok">🟩 green screen</span>':''}${have?'<span class="badge b-ok">✓ در کتابخانه</span>':''}</div>
   <div class="why">${r.query?'🔎 '+cesc(r.query):''}</div></div>
   <div class="acts">${have?`<button class="btn sec" onclick="cgo('library');openItem(${have},0)">📂 باز کن</button>`:`<button class="btn" onclick="bdl(${i},this)">✅ دانلود</button>`}<button class="btn sec star on" title="برداشتن نشان" onclick="bmToggle(BML[${i}],null)">★</button><button class="btn sec" onclick="toStudio(srcFromR(BML[${i}]))">🎨</button><button class="btn sec" title="شبیه این" onclick="simOpen({r:BML[${i}]})">🔍</button><a class="btn sec" href="${cesc(r.page||r.download)}" target="_blank" rel="noreferrer">↗</a></div></div>`}
function bplay(i,b){const r=BML[i];if(_aud&&_aud._b===b&&!_aud.paused){_aud.pause();b.textContent='▶';return}if(_aud)_aud.pause();_aud=new Audio(r.preview);_aud._b=b;_aud.play();b.textContent='⏸';_aud.onended=()=>b.textContent='▶'}
async function bdl(i,b){if(await dlR(BML[i],b,false))loadSaved()}
async function loadSaved(){
  const [lib,h]=await Promise.all([capi('/cx/api/search?'+new URLSearchParams({fav:1,sort:'new',limit:300})),capi('/cx/api/web/have')]);F.have=h;await loadBM();
  $('#svLibN').textContent=lib.items.length?lib.items.length+' فایل':'';
  $('#svLib').innerHTML=lib.items.length?lib.items.map(card).join(''):'<div class="empty">هنوز چیزی نشان نکرده‌ای. در کتابخانه روی ☆ گوشه‌ی کارت (یا در پنل جزئیات) بزن.</div>';bindLib('#svLib');
  $('#svWeb').innerHTML=BML.length?BML.map(bcard).join(''):'<div class="empty">در «🌐 یافتن از اینترنت» روی ☆ هر نتیجه بزن تا بدون دانلود اینجا بماند.</div>';bindHover('#svWeb',i=>BML[i]);
  const pr=(await capi('/cx/api/prompts')).filter(x=>x.starred);$('#svPr').innerHTML=pr.length?pr.map(pcard).join(''):'<div class="empty">در استودیو روی ⭐ پرامپت بزن.</div>';
}

/* ================= prompt studio ================= */
const CS={src:null,cur:null,tab:'json',hist:[]};
function srcFromR(r){return {type:r.license_code==='meme'?'meme ('+r.source+')':'stock '+r.kind+' ('+r.source+')',name:r.title,thumb:r.kind==='audio'?'':r.thumb,source:r.page,tags:r.tags||'',rid:r.rid}}
function toStudio(src){CS.src=src;closeD();cgo('studio');drawSrc();if(src&&src.why)$('#s_notes').value='';ctoast('🎨 منبع الهام در استودیو قرار گرفت')}
function drawSrc(){const s=CS.src,b=$('#ssrc');if(!b)return;
  b.innerHTML=s?`${(s.thumb||s.thumb_local)?`<img src="${cesc(s.thumb_local||s.thumb)}" referrerpolicy="no-referrer">`:'<div class="aud" style="font-size:28px">💡</div>'}<div style="flex:1;min-width:0"><b class="ltr" style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${cesc(s.name||s.title||'')}</b><span class="muted small">${cesc(s.type||'')}${s.why?' · '+cesc(s.why):''}${(s.thumb||s.item_id)?' · 👁 تصویر برای Gemini فرستاده می‌شود':''}</span></div><button class="btn sec" onclick="CS.src=null;drawSrc()">✕</button>`
   :'<span class="muted small">بدون منبع — فقط از روی توضیح تو. (از یافتن/کتابخانه/نشان‌شده‌ها روی 🎨 بزن)</span>'}
async function studioGo(){
  const notes=$('#s_notes').value.trim();if(!CS.src&&!notes)return ctoast('یک ایده بنویس یا از نتایج روی 🎨 بزن');
  const b=$('#s_go');b.disabled=true;b.innerHTML='<span class="spin"></span> Gemini دارد می‌نویسد…';
  $('#sres').innerHTML='<div class="empty"><span class="spin"></span> در حال نوشتن JSON دقیق… (۵ تا ۲۰ ثانیه)</div>';
  try{const o=await capi('/cx/api/prompt',{source:CS.src||{},opts:{notes,protagonist:$('#s_prot').value,setting:$('#s_set').value,target:$('#s_target').value,duration:$('#s_dur').value,variants:$('#s_var').value,...tierOpts('#s_tier')}});
    if(o.error)throw o.error;CS.cur={id:o.id,result:o.result,starred:0};CS.tab='json';drawRes();loadHist();loadFacets();usedShow('#s_tier',o.used);tierAfter('#s_tier')}
  catch(e){const m=String(e);$('#sres').innerHTML=`<div class="note bad">${m==='NO_GEMINI_KEY'?'کلید Gemini وارد نشده — <a onclick="cgo(\'settings\')">⚙️ تنظیمات</a>':m==='GEMINI_QUOTA'?'سهمیه‌ی رایگان امروزِ همه‌ی کلیدها تمام شده — فردا دوباره، یا یک کلید پشتیبان در ⚙️ اضافه کن، یا مدل را روی ⚡ بگذار':m==='GEMINI_LOCATION'?'گوگل آی‌پی ایران را قبول نمی‌کند — VPN یا Proxy':cesc(m)}</div>`}
  b.disabled=false;b.innerHTML='✨ بساز'}
function tabText(r,t){return t==='json'?JSON.stringify(r.prompt_json||{},null,2):t==='image'?(r.image_prompt||''):t==='video'?(r.video_prompt||''):t==='face'?(r.face_kit_prompt||''):t==='full'?JSON.stringify(r,null,2):''}
function drawRes(){const c=CS.cur;if(!c)return;const r=c.result||{},f=r.flow||{};
  const tabs=[['json','🧩 JSON'],['image','🖼 عکس · Nano Banana'],['video','🎬 ویدیو · Veo'],['face','😐 قطعات صورت'],['full','📦 همه']];
  $('#sres').innerHTML=`<div class="card idcard"><h2 style="margin-top:0">${cesc(r.title_fa||'پرامپت')} <button class="btn sec star ${c.starred?'on':''}" style="margin-inline-start:auto" onclick="starPrompt(${c.id},this)">${c.starred?'★':'☆'}</button></h2>
   <p>${cesc(r.idea_fa||'')}</p>${r.legal_fa?`<div class="note info">⚖️ ${cesc(r.legal_fa)}</div>`:''}
   <div>${f.image_model?`<span class="badge b-info">🖼 ${cesc(f.image_model)}</span>`:''}${f.video_model?`<span class="badge b-info">🎬 ${cesc(f.video_model)}</span>`:''}<span class="badge">${cesc(f.aspect_ratio||'9:16')}</span>${f.duration_s?`<span class="badge">${f.duration_s}s</span>`:''}</div>
   <div class="tabs">${tabs.map(([k,l])=>`<button class="chip ${CS.tab===k?'on':''}" onclick="CS.tab='${k}';drawRes()">${l}</button>`).join('')}</div>
   <div class="row"><button class="btn" onclick="copyTxt($('#ptext').textContent)">📋 کپی</button><button class="btn hot" onclick="copyTxt($('#ptext').textContent);setTimeout(()=>window.open('https://labs.google/fx/tools/flow','_blank'),150)">🎬 کپی و باز کردن Google Flow</button></div>
   <pre class="code" id="ptext">${cesc(tabText(r,CS.tab))}</pre>
   ${(r.caption_options||[]).length?`<label class="f">کپشن تک‌کلمه‌ای (کلیک = کپی)</label><div>${r.caption_options.map(w=>`<button class="chip capw" onclick="copyTxt(${cesc(JSON.stringify(w))})">${cesc(w)}</button>`).join('')}</div>`:''}
   ${(r.sfx_search||[]).length?`<label class="f">افکت صوتی مناسب (کلیک = پیدا کردن)</label><div>${r.sfx_search.map(q=>`<button class="chip" onclick="sfxFind(${cesc(JSON.stringify(q))})">🔊 ${cesc(q)}</button>`).join('')}</div>`:''}
   ${(f.steps_fa||[]).length?`<label class="f">مراحل در Flow و ادیت</label><ol style="margin:4px 0;padding-right:20px">${f.steps_fa.map(x=>`<li>${cesc(x)}</li>`).join('')}</ol>`:''}
   ${(r.variants||[]).length?`<label class="f">ایده‌های جایگزین</label>${r.variants.map(v=>`<div class="note info" style="margin:6px 0"><b>${cesc(v.label_fa||'')}</b><div class="ltr small">${cesc(v.change||'')}</div></div>`).join('')}`:''}
   </div>`}
function sfxFind(q){$('#fq').value=q;document.querySelectorAll('#fkinds .chip').forEach(b=>b.classList.toggle('on',b.dataset.k==='audio'||b.dataset.k==='meme'));cgo('finder');setTimeout(()=>fsearch(q),60)}
async function starPrompt(id,b){const on=!b.classList.contains('on');await capi('/cx/api/prompts/star',{id,on});b.classList.toggle('on',on);b.textContent=on?'★':'☆';if(CS.cur&&CS.cur.id===id)CS.cur.starred=on?1:0;loadHist();loadFacets()}
function pcard(p){const d=new Date(p.created*1000);return `<div class="pcard" onclick="openPrompt(${p.id})">${p.starred?'<span class="pst">★</span>':''}<b>${cesc(p.title)}</b><div class="muted">${cesc(p.source.name||p.source.title||'ایده‌ی آزاد')} · ${d.toLocaleDateString('fa-IR')} ${d.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'})}</div>
  <div class="row" style="margin-top:6px"><button class="btn sec" onclick="event.stopPropagation();copyTxt(JSON.stringify(PH[${p.id}].result.prompt_json||{},null,2))">📋 JSON</button><button class="btn sec" onclick="event.stopPropagation();delPrompt(${p.id})">🗑</button></div></div>`}
const PH={};
async function loadHist(){const l=await capi('/cx/api/prompts');CS.hist=l;l.forEach(p=>PH[p.id]=p);$('#shist').innerHTML=l.length?l.map(pcard).join(''):'<div class="empty">هنوز پرامپتی نساخته‌ای.</div>'}
async function openPrompt(id){if(!PH[id])await loadHist();const p=PH[id];if(!p)return;CS.cur={id,result:p.result,starred:p.starred};CS.src=p.source&&Object.keys(p.source).length?p.source:null;
  const o=p.opts||{};$('#s_notes').value=o.notes||'';$('#s_prot').value=o.protagonist||'';$('#s_set').value=o.setting||'';
  if(ST.view!=='studio')cgo('studio');CS.tab='json';drawSrc();drawRes();$('#cx_mainwrap').scrollTop=0}
async function delPrompt(id){if(!confirm('این پرامپت پاک شود؟'))return;await capi('/cx/api/prompts/delete',{id});if(CS.cur&&CS.cur.id===id){CS.cur=null;$('#sres').innerHTML=''}loadHist();loadFacets();if(ST.view==='saved')loadSaved()}

/* ================= shared AI helpers ================= */
function gapShowDiag(err){window._gapDiagErr=String(err||'');let b=document.getElementById('gapdiagcopy');if(!b){b=document.createElement('button');b.id='gapdiagcopy';b.type='button';b.className='btn hot';b.style.cssText='position:fixed;left:16px;bottom:16px;z-index:2147483000;box-shadow:0 5px 24px #0008';b.textContent='📋 کپی گزارش خطا';b.onclick=async()=>{let e=String(window._gapDiagErr||'').replace(/Bearer\s+\S+/gi,'Bearer [redacted]').replace(/eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}/g,'[JWT redacted]').replace(/AIza[0-9A-Za-z_-]{20,}/g,'[API key redacted]').replace(/nvapi-[0-9A-Za-z_-]{16,}/gi,'[API key redacted]').replace(/trilomo_gap_context_[^\s]+\.md/g,'[temporary Markdown attachment]');let r=['Trilomo GapGPT diagnostic report','Time: '+new Date().toISOString(),'Page: '+location.pathname,'Platform: '+(navigator.platform||'unknown'),'Browser: '+(navigator.userAgent||'unknown'),'Error: '+e,'Note: prompt text, files, cookies, and account credentials are not included.'].join('\n');try{await navigator.clipboard.writeText(r)}catch(_){let t=document.createElement('textarea');t.value=r;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}b.textContent='✅ گزارش کپی شد';setTimeout(()=>{b.textContent='📋 کپی گزارش خطا'},1800)};document.body.appendChild(b)}b.style.display='';}
function aiErr(m){m=String(m);if(/GAPGPT_ONLY_FAILED|GAPGPT_MEDIA_UNSUPPORTED|GAPGPT_ONLY_MODEL/i.test(m)){gapShowDiag(m);if(/GAP_UI_REQUIRED/i.test(m))return 'برای اجرای خودکار از رابط سایت، Chrome اصلی باید اول وارد GapGPT باشد. در تنظیمات › مدل‌ها «ورود به GapGPT» را بزن و همین Chrome را وارد کن. گزارش خطا را با دکمهٔ 📋 کپی کن.';if(/CHROME_NO_DEBUG_PORT|MAIN_CHROME_RESTART_FAILED|MAIN_CHROME_PROFILE_NOT_FOUND/i.test(m))return 'Chrome با پروفایل اصلی و پنجرهٔ قابل‌دسترسی بالا نیامد؛ کار ارسال نشد. Chrome ربات را از تنظیمات دوباره باز کن. گزارش خطا را با دکمهٔ 📋 کپی کن.';if(/GAP_TOO_LONG|too long|too large|token[_ ]?limit|context/i.test(m))return 'این درخواست از سقف طول/متن مدل GapGPT انتخاب‌شده بیشتر است؛ متن ورودی را کوتاه کن یا مدل با پنجره‌ی متن بلندتر انتخاب کن. برای جلوگیری از جایگزینی پنهان، به Gemini نفرستادم.';if(/GAPGPT_MEDIA_UNSUPPORTED/i.test(m))return 'این کار به فایل یا تصویر نیاز دارد، اما ارسال پیوست به GapGPT هنوز در این نسخه پشتیبانی/تأیید نشده؛ به Gemini هم نفرستادم.';if(/GAP_UPLOAD_(FAILED|BROWSER)/i.test(m))return 'فایل Markdown به GapGPT پیوست نشد یا Chrome ربات وارد حساب نیست؛ پیام ارسال نشد و Gemini هم جایگزین نشد. جزئیات را در تنظیمات GapGPT بررسی کن.';if(/GAPGPT_ONLY_MODEL/i.test(m))return 'مدل انتخاب‌شده در GapGPT در دسترس/شناخته‌شده نیست؛ از فهرست مدل‌های به‌روز انتخاب کن. به Gemini نفرستادم.';return 'GapGPT نتوانست پاسخ دهد؛ برای جلوگیری از جایگزینی پنهان، به Gemini نفرستادم. جزئیات: '+cesc(m)}if(/GEMINI_NET|UNEXPECTED_EOF|EOF occurred|urlopen error|timed out|Connection reset/i.test(m))return 'اتصال به گوگل وسط راه قطع شد (فیلترینگ یا VPN خاموش) — Trilomo راه‌های رایج را امتحان کرد و نرسید. VPN را روشن کن (پراکسی سیستم یا TUN) یا در ⚙️ Proxy را بنویس، مثلاً http://127.0.0.1:10809';return m==='NO_GEMINI_KEY'?'کلید Gemini وارد نشده — <a onclick="cgo(\'settings\')">⚙️ تنظیمات</a>':m==='GEMINI_QUOTA'?'سهمیه‌ی رایگان امروزِ همه‌ی کلیدها تمام شده — فردا دوباره، یا یک کلید پشتیبان در ⚙️ اضافه کن، یا مدل را روی ⚡ بگذار':m==='GEMINI_LOCATION'?'گوگل آی‌پی ایران را قبول نمی‌کند — VPN یا Proxy':m==='GEMINI_BAD_KEY'?'کلید Gemini اشتباه است':m==='BUSY'?'یک کار تگ‌زنی در حال اجراست':cesc(m)}
function finderGo(q){$('#fq').value=q;cgo('finder');setTimeout(()=>fsearch(q),60)}
function dlFile(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+text],{type:type||'text/plain;charset=utf-8'}));a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},500)}
const csvC=v=>'"'+String(v??'').replace(/"/g,'""')+'"';
const one=v=>String(v||'').replace(/\s*\n+\s*/g,' ').trim();
function cl(items){return `<div class="clist">${items.map(x=>{const t=typeof x==='string'?x:x.t;return `<div onclick='copyTxt(${cesc(JSON.stringify(t))})' title="کلیک = کپی">${cesc(t)}${x.s?`<small>${cesc(x.s)}</small>`:''}</div>`}).join('')}</div>`}
function flowBtn(txt){return `<button class="btn sec" onclick='copyTxt(${cesc(JSON.stringify(txt))})'>📋</button><button class="btn sec" title="کپی و باز کردن Flow" onclick='copyTxt(${cesc(JSON.stringify(txt))});setTimeout(()=>window.open("https://labs.google/fx/tools/flow","_blank"),150)'>🎬 Flow</button>`}
function mini(x){const th=x.thumb?`<img loading="lazy" src="/cx/thumb?id=${x.id}">`:`<span>${x.kind==='audio'?'🔊':'🎞'}</span>`;
  return `<div class="mini${x.pick?' picked':''}" onclick="openItem(${x.id},0)" title="${cesc(x.name)}"><div class="im">${th}<span class="dot ${x.license}"></span>${x.pick?'<span class="pickb">🤖 انتخاب</span>':''}</div><div class="nm">${cesc(x.name)}</div><button class="cp" onclick='event.stopPropagation();copyTxt(${cesc(JSON.stringify(x.path||""))})'>📋 کپی مسیر</button></div>`}

/* ================= script lab ================= */
/* ---------- ✍️ script writer (facts from Wikipedia, checked & auto-fixed) ---------- */
const WR={fmt:'short',cats:null};
/* 1.3.8: model menus = GapGPT models (when it is on and logged in) + «فقط Gemini»; under each result «انجام شد با: …» */
const GAPM={info:null,task:{'#s_tier':'director','#wr_tier':'script','#sc_tier':'storyboard'},
  fa:{script:'اسکریپت',ideas:'ایده',factcheck:'راستی‌آزمایی',storyboard:'استوری‌بورد',director:'کارگردان',jokes:'شوخی',pack:'بسته‌ی آپلود',voice_prep:'آماده‌سازی صدا',match:'میم برای هر خط',qa:'داور',predict:'پیش‌بینی',search:'جست‌وجو',tagging:'برچسب',image_qc:'داور تصویر',other:'سایر'}};
const GEM_OPTS='<option value="fast">⚡ Gemini سریع</option><option value="quality">✨ Gemini 3.8 · کیفیت بالاتر</option><option value="hydrogen">💎 Gemini 4 Hydrogen · فقط کار خیلی مهم</option>';
const gapKey=id=>'trilomo-model'+id+':g';
async function gapMenus(){let g=null;try{g=await capi('/cx/api/gap/pick')}catch(e){}GAPM.info=g&&Array.isArray(g.models)?g:null;const G=GAPM.info;
  for(const id in GAPM.task){const el=$(id);if(!el)continue;const route=G&&G.on&&(G.routes||{})[GAPM.task[id]],fallback=route?'gap:':'fast';
    let keep=localStorage.getItem(gapKey(id))||fallback;if(keep==='gap:'&&!route)keep='fast';let h;
    if(G){const r=G.routes[GAPM.task[id]]||'',nm=m=>(G.models.find(x=>x.id===m)||{}).name||m;
      const lim=G.blocked?' · سقف پر است':'';
      h=`<optgroup label="GapGPT · اشتراک Pro${lim}">${r?`<option value="gap:">🟢 پیش‌فرض: GapGPT · ${cesc(nm(r))}</option>`:''}${G.models.map(m=>`<option value="gap:${cesc(m.id)}">GapGPT · ${cesc(m.name)}</option>`).join('')}</optgroup><optgroup label="فقط Gemini (بدون GapGPT)">${GEM_OPTS}</optgroup>`}
    else h=GEM_OPTS+(G?`<option value="" disabled>— GapGPT: ${!G.on?'خاموش است':G.token==='expired'?'ورودت منقضی شده':'وارد نشده‌ای'} (تنظیمات › مدل‌ها)</option>`:'');
    el.innerHTML=h;el.value=[...el.options].some(o=>o.value===keep&&!o.disabled)?keep:fallback;
    el.classList.toggle('hy',el.value==='hydrogen');el.title='مدل این کار';gapProviderSync(id);gapEffSync(id)}}
function gapProviderSync(id){const el=$(id);if(!el)return;let sw=document.getElementById(el.id+'_provider');
  if(!sw){sw=document.createElement('select');sw.id=el.id+'_provider';sw.className='tier';sw.setAttribute('aria-label','انتخاب سرویس هوش مصنوعی');sw.title='سرویس هوش مصنوعی این درخواست';sw.innerHTML='<option value="gemini">🔵 Gemini API</option><option value="gap">🟣 GapGPT</option>';
    sw.onchange=()=>{const G=GAPM.info;if(sw.value==='gap'){const mid=G&&((G.routes||{})[GAPM.task[id]]||((G.models||[])[0]||{}).id);if(!mid){sw.value='gemini';ctoast('⚠️ تنظیمات GapGPT در دسترس نیست');return}el.value='gap:'+mid}else el.value='fast';tierPick(el)};el.insertAdjacentElement('beforebegin',sw)}
  sw.value=el.value.startsWith('gap:')?'gap':'gemini'}
/* 1.3.11 reasoning effort next to the model menu (only for a GapGPT model that takes it) + «💾» = save model + effort as this task's default */
const EFF_FA={minimal:'خیلی کم',low:'کم',medium:'متوسط',high:'زیاد',xhigh:'خیلی زیاد'};
const effName=e=>((GAPM.info||{}).effort_fa||EFF_FA)[e]||e;
function gapModelOf(id){const el=$(id),G=GAPM.info;if(!el||!G||!el.value.startsWith('gap:'))return '';const v=el.value.slice(4);return v||G.routes[GAPM.task[id]]||''}
function gapEffSync(id){const el=$(id);if(!el)return;let es=document.getElementById(el.id+'_eff'),sv=document.getElementById(el.id+'_sv');
  if(!es){es=document.createElement('select');es.id=el.id+'_eff';es.className='tier';es.title='مقدار تلاش (فکر کردن) مدل GapGPT برای همین کار';
    es.onchange=()=>{try{localStorage.setItem(gapKey(id)+':eff',es.value)}catch(e){}};el.insertAdjacentElement('afterend',es);
    sv=document.createElement('button');sv.id=el.id+'_sv';sv.type='button';sv.className='btn sec';sv.style.cssText='padding:2px 9px';sv.textContent='💾';
    sv.title='همین مدل و مقدار تلاش، پیش‌فرض این کار شود (تنظیمات › مدل‌ها)';sv.onclick=()=>gapTaskSave(id,sv);es.insertAdjacentElement('afterend',sv)}
  const G=GAPM.info,mid=gapModelOf(id),m=mid&&G?G.models.find(x=>x.id===mid):null,lv=(m&&m.efforts)||[];
  sv.style.display=mid?'':'none';
  if(!lv.length){es.style.display='none';es.innerHTML='<option value=""></option>';return}
  const t=GAPM.task[id],saved=((G.efforts||{})[t]||''),keep=es.value||localStorage.getItem(gapKey(id)+':eff')||'';
  es.innerHTML=`<option value="">🧠 تلاش: پیش‌فرض این کار (${saved&&lv.includes(saved)?cesc(effName(saved)):'سایت'})</option>`+lv.map(e=>`<option value="${cesc(e)}">🧠 تلاش: ${cesc(effName(e))}</option>`).join('');
  es.value=lv.includes(keep)?keep:'';es.style.display=''}
async function gapTaskSave(id,btn){const t=GAPM.task[id],mid=gapModelOf(id);if(!t||!mid)return;const es=document.getElementById($(id).id+'_eff');
  const eff=es&&es.style.display!=='none'?es.value:'',G=GAPM.info,nm=(G.models.find(x=>x.id===mid)||{}).name||mid;
  const keepEff=eff||((G.efforts||{})[t]||'');
  if(!confirm('برای کار «'+(GAPM.fa[t]||t)+'» از این به بعد پیش‌فرض شود؟\n\nمدل: GapGPT · '+nm+'\nمقدار تلاش: '+(keepEff?effName(keepEff):'پیش‌فرض سایت')+'\n\n(همین در تنظیمات › مدل‌ها هم دیده می‌شود)'))return;
  btn.disabled=true;try{const r=await capi('/cx/api/gap/save',{routes:{[t]:mid},efforts:{[t]:keepEff}});if(!r||r.ok===false)throw (r&&(r.msg_fa||r.err))||'';
    try{localStorage.setItem(gapKey(id),'gap:');localStorage.setItem(gapKey(id)+':eff','')}catch(e){}await gapMenus();ctoast('💾 پیش‌فرض «'+(GAPM.fa[t]||t)+'» ذخیره شد')}
  catch(e){ctoast('⚠️ ذخیره نشد '+(e||''))}finally{btn.disabled=false}}
function tierOpts(id,night){const el=$(id),v=el&&el.value?el.value:'fast';
  if(v.startsWith('gap:')){const es=document.getElementById(el.id+'_eff'),e=es&&es.style.display!=='none'?es.value:'',mid=v.slice(4)||gapModelOf(id)||'__gap_unavailable__';return{tier:'quality',gap:mid+(e?'@'+e:'')}}
  const t=night&&v==='hydrogen'?'quality':v;return {tier:t,gap:'off'}}
function tierLabel(id){const el=$(id),o=el&&el.options[el.selectedIndex];if(!o)return 'هوش مصنوعی';const v=o.value;
  if(v==='gap:'){const r=((GAPM.info||{}).routes||{})[GAPM.task[id]];return r?'GapGPT':'Gemini'}
  return v.startsWith('gap:')?o.text:'Gemini'}
function usedShow(id,used){const el=$(id);if(!el)return;let d=document.getElementById(el.id+'_used');
  if(!d){d=document.createElement('div');d.id=el.id+'_used';d.className='muted small';d.style.cssText='margin-top:6px;line-height:1.9';(el.closest('.row')||el.parentNode).insertAdjacentElement('afterend',d)}
  const u=Array.isArray(used)?used:[];if(!u.length){d.innerHTML='';return}
  const ok=u.filter(x=>!x.fail),bad=u.filter(x=>x.fail);
  d.innerHTML=(ok.length?'✅ انجام شد با: '+ok.map(x=>`<b>${cesc(x.model||'?')}</b> (${cesc(GAPM.fa[x.task]||x.task||'')}${x.secs?' · '+x.secs+' ث':''}${x.thought?' · 🧠 فکر کرد':''}${x.served?' · سرور: '+cesc(x.served):''}${x.route_unverified?' · زیرمدل در GapGPT تأیید نشد':''}${x.effort_unavailable?' · سطح تفکر پیش‌فرض سایت':''})`).join(' · '):'')+
    bad.map(x=>`<div style="color:var(--warn,#c80)">⚠️ ${cesc(x.model)} برای ${cesc(GAPM.fa[x.task]||x.task||'')} جواب نداد: ${cesc(x.fail||'')} · <b>تنظیمات › مدل‌ها › 🩺 عیب‌یابی</b></div>`).join('');
  if(bad.length)ctoast('⚠️ یکی از درخواست‌های GapGPT ناموفق بود؛ جزئیات زیر منوی مدل است')}
function tierPick(el){setTimeout(()=>{gapProviderSync('#'+el.id);gapEffSync('#'+el.id)},0);if(el.value==='hydrogen'&&!confirm('💎 Gemini 4 Hydrogen قوی‌ترین مدل است ولی رایگان فقط حدود ۲۰ بار در روز (برای هر کلید).\nفقط برای کارهای خیلی مهم. انتخاب شود؟'))el.value='fast';el.classList.toggle('hy',el.value==='hydrogen');try{localStorage.setItem(gapKey('#'+el.id),el.value)}catch(e){}}
function tierAfter(id){const el=$(id);if(el&&el.value==='hydrogen'){el.value='fast';el.classList.remove('hy');gapProviderSync(id);gapEffSync(id);try{localStorage.setItem(gapKey(id),el.value)}catch(e){}ctoast('💎 انجام شد — مدل Gemini به حالت سریع برگشت')}}
function scMode(m){localStorage.setItem('mv-scmode',m);document.querySelectorAll('#sc_mode .chip').forEach(c=>c.classList.toggle('on',c.dataset.m===m));$('#wr_card').style.display=m==='write'?'':'none';$('#sc_card').style.display=m==='lab'?'':'none';$('#st_card').style.display=m==='story'?'':'none';$('#scres').style.display=m==='story'?'none':'';scImportInstall();if(m==='story')stLoad()}
function wrFmt(f){WR.fmt=f;document.querySelectorAll('#wr_fmt .chip').forEach(c=>c.classList.toggle('on',c.dataset.f===f));const fs=$('#wr_fmtsel');if(fs)fs.style.display=f==='short'?'':'none'}
async function wrInit(){if(!WR.fmts){try{WR.fmts=await capi('/cx/api/write/formats');$('#wr_format').innerHTML='<option value="">🎲 خودکار (کم‌استفاده‌ترین در ۶ قسمت اخیر)</option><option value="auto4">🎲 خودکار + F4 (فهرست ۳تایی، پیشنهاد داده)</option>'+Object.entries(WR.fmts).map(([k,v])=>`<option value="${k}">${k} · ${cesc(v.fa)}</option>`).join('')}catch(e){}}
  if(!WR.cats){try{WR.cats=await capi('/cx/api/write/cats')}catch(e){WR.cats=[]}
  $('#wr_cat').innerHTML='<option value="">🎲 خودت بهترین را انتخاب کن</option>'+WR.cats.map((c,i)=>`<option value="${c.id}">${i+1}. ${c.emoji} ${cesc(c.fa)} · RPM ${cesc(c.rpm)}</option>`).join('');wrCat()}
  if(!WR.moded){WR.moded=1;scMode(localStorage.getItem('mv-scmode')||'write')}}
function wrCat(){const c=(WR.cats||[]).find(x=>x.id===$('#wr_cat').value);const B={both:'شورت و بلند',shorts:'شورت',long:'بلند'};
  $('#wr_catinfo').innerHTML=c?`<span class="badge b-ok">امتیاز ${c.score}</span><span class="badge b-info">${c.small_channels} کانال کوچکِ موفق امسال</span><span class="badge">RPM ${cesc(c.rpm)}</span><span class="badge">بهترین قالب: ${B[c.best]||''}</span> ${cesc(c.why)} <span title="${cesc(c.examples.join('\n'))}" style="cursor:help;border-bottom:1px dotted">· نمونه‌های موفق</span>`:'از ۱۲ دسته‌ی برتر تحقیق داده، خودش مناسب‌ترین را برمی‌دارد.'}
async function wrGo(step,b,idea){const fmt=WR.fmt,tier=$('#wr_tier').value;
  const btns=[...document.querySelectorAll('#wr_act .btn, .wr-ib')];btns.forEach(x=>x.disabled=true);const old=b?b.innerHTML:'';if(b)b.innerHTML='<span class="spin"></span> '+cesc(tierLabel('#wr_tier'))+'…';
  const msgs=step==='ideas'?['💡 فکر کردن به ایده‌ها با الگوهای موفق…']:step==='shorts'?['✂️ بریدن ۳ شورت مستقل…','🧾 چک کردن ادعاها…']:['🔎 پیدا کردن منابع ویکی‌پدیا…','✍️ نوشتن اسکریپت با ۷ قانون…','🧾 چک کردن تک‌تک ادعاها با منابع…','🔧 اصلاح ادعاهای مشکوک و عبارت‌های «بوی AI»…','🎙 چانک‌بندی برای VoxCPM2…','⏳ تقریباً تمام…'];let mi=0;
  const eta=step==='ideas'?'۵ تا ۲۰ ثانیه':(fmt==='long'||step==='shorts')?'۱ تا ۴ دقیقه':'۴۰ ثانیه تا ۲ دقیقه';
  const gapWaiting=tierOpts('#wr_tier').gap;
  const show=()=>$('#scres').innerHTML=`<div class="empty"><span class="spin"></span> ${msgs[Math.min(mi,msgs.length-1)]}<div class="muted small" style="margin-top:6px">${gapWaiting&&gapWaiting!=='off'?'در انتظار پاسخ کامل GapGPT؛ ممکن است چند دقیقه طول بکشد.':eta+(tier==='hydrogen'?' · 💎 Hydrogen کمی کندتر است':'')}</div></div>`;show();
  const tm=setInterval(()=>{mi++;show()},fmt==='long'?22000:12000);
  try{const body={step,cat:$('#wr_cat').value,topic:$('#wr_topic').value.trim(),fmt,format:$('#wr_format').value,extra_jokes:$('#wr_jokes').checked,notes:$('#wr_notes').value.trim(),opts:tierOpts('#wr_tier')};if(idea){body.idea=idea;body.fmt=idea._fmt||fmt}if(step==='shorts')body.id=SC.cur.id;
    const o=await capi('/cx/api/write',body,true);if(o.error)throw o.error;SC.cur={id:o.id,kind:o.kind,result:o.result,input:o.result.script||''};scDraw();gapResultReceived(o);scHist();usedShow('#wr_tier',o.used);tierAfter('#wr_tier')}
  catch(e){$('#scres').innerHTML=`<div class="note bad">${e==='NO_IDEA'?'ایده‌ای ساخته نشد — دوباره امتحان کن':aiErr(e)}</div>${scImportButton(step==='script'?'write':step)}`}
  clearInterval(tm);btns.forEach(x=>x.disabled=false);if(b)b.innerHTML=old}
const FST={verified:['✅','b-ok','تأیید با نقل‌قول دقیق'],supported:['🟢','b-ok','منبع تأیید می‌کند'],partial:['🟡','b-warn','نیمه‌درست'],unchecked:['⚪','','چک نشد'],unsupported:['🔴','b-bad','در منابع نیست'],contradicted:['⛔','b-bad','خلاف منبع']};
function factBar(cl){const n={};(cl||[]).forEach(c=>n[c.status]=(n[c.status]||0)+1);return `<div class="wr-facts">${Object.keys(FST).filter(k=>n[k]).map(k=>`<span class="badge ${FST[k][1]}">${FST[k][0]} ${n[k]} ${FST[k][2]}</span>`).join('')||'<span class="badge">ادعایی ثبت نشد</span>'}</div>`}
function claimsHtml(cl,src){const CS={};(src||[]).forEach(x=>S[x.id]=x);return (cl||[]).map(c=>{const f=FST[c.status]||FST.unchecked,s=S[String(c.source||'').replace(/[\[\]\s]/g,'')];
  return `<div class="wr-claim"><div title="${f[2]}" style="font-size:18px">${f[0]}</div><div><div class="c">${cesc(c.claim||'')}</div>${c.quote||c.evidence?`<div class="q">“${cesc(c.evidence||c.quote)}”${s?` — <a href="${cesc(s.url)}" target="_blank">${cesc(s.title)} ↗</a>`:''}</div>`:''}${c.fix?`<div class="small ltr" style="color:var(--teal);margin-top:3px;cursor:pointer" onclick='copyTxt(${cesc(JSON.stringify(c.fix))})'>→ ${cesc(c.fix)}</div>`:''}</div></div>`}).join('')}
function beatsHtml(B){return B&&B.length?`<details><summary class="muted" style="cursor:pointer;margin:8px 0">🎞 ${B.length} بیت با کپشن و تصویر <span class="small">(برای تدوین)</span></summary><table class="wr-beats">${B.map(b=>`<tr><td class="tm">${fmtD(b.t0||0)}</td><td>${cesc(b.line||'')}</td><td><span class="chip capw" onclick='copyTxt(${cesc(JSON.stringify(b.caption||''))})'>${cesc(b.caption||'')}</span></td><td class="muted">${cesc(b.visual||'')}</td></tr>`).join('')}</table></details>`:''}
function drawWrite(r){const red=(r.claims||[]).filter(c=>['unsupported','contradicted'].includes(c.status)).length,warn=(r.claims||[]).filter(c=>['partial','unchecked'].includes(c.status)).length,m=r.model||{};
  const chips=(a)=>(a||[]).map(t=>`<button class="chip" onclick='copyTxt(${cesc(JSON.stringify(t))})'>${cesc(t)}</button>`).join('');
  return `<div class="card idcard"><h2 style="margin-top:0">✍️ ${cesc((r.title_options||[r.work_title||''])[0])} <span class="sub">${r.fmt==='long'?'🎬 بلند':'📱 شورت '+cesc(r.format_id||'')} · ${fmtN(r.word_count||0)} کلمه · حدود ${fmtD(r.est_seconds||0)}${r.cat_fa?' · '+cesc(r.cat_fa):''}${m.model?` · <span class="ltr" style="display:inline-block">${cesc(m.model)}${m.key>1?' · key #'+m.key:''}</span>`:''}</span></h2>
  ${(r.log||[]).includes('auto_idea')&&r.idea?`<div class="note info">🎲 موضوع خالی بود — بهترین ایده را خودش انتخاب کرد: <b class="ltr" style="display:inline-block">${cesc(r.idea.title||'')}</b> ${cesc(r.idea.why_fa||'')}</div>`:''}
  ${factBar(r.claims)}${lintHtml(r.ai_lint)}
  ${red?`<div class="note bad">🔴 ${red} ادعا هنوز با منابع تأیید نشد — قبل از ضبط حذفش کن یا با پیشنهاد آبی جایگزین کن (پایین، بخش فکت‌ها).</div>`:warn?`<div class="note">🟡 ${warn} ادعا نیمه‌تأیید است — یک نگاه بینداز.</div>`:`<div class="note info">✅ همه‌ی ادعاها با منابع جور است.</div>`}
  ${r.fixed?`<div class="note info">🔧 ${r.fixed} مورد خودکار اصلاح شد${(r.changes_fa||[]).length?':<ul style="margin:4px 0;padding-right:20px">'+r.changes_fa.map(x=>`<li>${cesc(x)}</li>`).join('')+'</ul>':''}</div>`:''}${r.fix_error?`<div class="note">اصلاح خودکار انجام نشد (${cesc(r.fix_error)})</div>`:''}
  <div class="row"><button class="btn hot" onclick="copyTxt(SC.cur.result.script||'')">📋 کپی متن</button><button class="btn" onclick="wrToLab()">⬆️ ببر به «اسکریپت دارم» (میم/استوری‌بورد/نمره)</button><button class="btn sec" onclick="expWrite()">⬇️ Markdown کامل</button><button class="btn ${SC.cur.made?'':'sec'}" onclick="wrMade(SC.cur.id,${!SC.cur.made},this)">${SC.cur.made?'✅ ساخته شد'+(SC.cur.n?' · قسمت '+SC.cur.n:''):'☐ این را ساختم'}</button>${r.fmt==='long'?`<button class="btn sec wr-ib" onclick="wrGo('shorts',this)">✂️ ۳ شورت از همین</button>`:''}</div>
  ${suggHtml(r)}
  <h3>🎙 متن ویس‌اور <span class="sub">${cesc(r.hook?'قلاب: '+r.hook:'')}</span></h3><div class="wr-script">${cesc(r.script||'')}</div>
  ${(r.title_options||[]).length?`<h3>🏷 عنوان‌ها <span class="sub">کلیک = کپی${_arr(r.title_scores).length?' · 📈 = امتیاز داده‌ای عنوان (نسبت به میانه‌ی کانال، از ۴٬۱۹۵ شورت هم‌نیش)':''}</span></h3><div>${titleChips(r)}</div>`:''}
  ${(r.chapters||[]).length?`<h3>📑 فصل‌ها</h3>${r.chapters.map(c=>`<div class="trow"><b class="ltr" style="font-family:var(--ff-mono)">${cesc(c.start||'')}</b> <b class="ltr" style="display:inline-block">${cesc(c.title||'')}</b> <span class="muted small">${cesc(c.summary_fa||'')}</span></div>`).join('')}`:''}
  ${beatsHtml(r.beats)}${voxHtml(r.vox,'SC.cur.result.vox')}<div class="row" style="margin:6px 0"><button class="btn sec" onclick="voxRedo(this)" title="چانک‌های VoxCPM2 را از نو بساز (با مدلی که بالا انتخاب شده؛ اگر جواب ندهد، با قانون‌های اسکیل)">🎙 ${(r.vox||[]).length?'چانک‌بندی دوباره':'ساخت چانک‌های صدا'}</button></div>${r.voice_tips_fa?`<div class="muted small">🎙 ${cesc(r.voice_tips_fa)}</div>`:''}${r.vox_auto?`<div class="note">🎙 چانک‌ها با قانون‌های اسکیل (فایل ۰۶) خودکار ساخته شد، چون مدل چانک‌بندی درست جواب نداد${r.vox_error?' ('+cesc(r.vox_error)+')':''}. قابل استفاده است؛ اگر لحن دقیق‌تر خواستی «🔁» را بزن.</div>`:r.vox_error?`<div class="note">چانک‌بندی VoxCPM انجام نشد (${cesc(r.vox_error)})</div>`:''}
  ${cameoHtml(r.lumo_cameos)}
  <h3>🧾 فکت‌چک <span class="sub">هر ادعا + جمله‌ی دقیق منبع</span></h3>${claimsHtml(r.claims,r.sources)}
  ${(r.unverified||[]).length?`<div class="note" style="margin-top:8px">⚠️ این‌ها در منابع نبود و در متن «احتمالاً/دانشمندان فکر می‌کنند» شده یا حذف شده:<ul style="margin:4px 0;padding-right:20px" class="ltr">${r.unverified.map(x=>`<li>${cesc(x)}</li>`).join('')}</ul></div>`:''}
  <h3>📚 منابع</h3>${(r.sources||[]).map(x=>`<div class="small"><b>${x.id}</b> <a href="${cesc(x.url)}" target="_blank">${cesc(x.title)} ↗</a></div>`).join('')||'<div class="muted small">منبعی پیدا نشد — همه‌ی ادعاها را خودت چک کن.</div>'}
  ${r.description?`<h3>📝 توضیحات یوتیوب <span class="sub">کلیک = کپی</span></h3><div class="wr-script" style="font-size:13px;cursor:pointer" onclick="copyTxt(SC.cur.result.description)">${cesc(r.description)}</div>`:''}
  ${(r.tags||[]).length?`<h3>#️⃣ تگ‌ها</h3><div>${chips(r.tags)}</div>`:''}
  ${r.pinned_comment?`<h3>📌 کامنت پین‌شده <span class="sub">با صدای راوی · کلیک = کپی</span></h3><div class="wr-script" style="font-size:13px;cursor:pointer" onclick="copyTxt(SC.cur.result.pinned_comment)">${cesc(r.pinned_comment)}</div>`:''}
  ${(r.pronunciations||[]).length?`<h3>🗣 تلفظ برای ضبط</h3>${r.pronunciations.map(x=>`<span class="badge ltr">${cesc(x.word)} → ${cesc(x.say)}</span>`).join(' ')}`:''}
  ${r.thumbnail_prompt?`<h3>🖼 تامنیل <span class="sub">${cesc(r.thumb_text||'')}</span></h3><div class="wr-script" style="font-size:13px;cursor:pointer" onclick="copyTxt(SC.cur.result.thumbnail_prompt)">${cesc(r.thumbnail_prompt)}</div>`:''}
  ${r.notes_fa?`<div class="note info" style="margin-top:10px">🎞 ${cesc(r.notes_fa)}</div>`:''}
  ${(r.self_check||[]).length?`<details style="margin-top:10px"><summary class="small">✅ خودبررسی نویسنده: ${r.self_check.filter(x=>x&&x.ok===true).length}/${r.self_check.length} مورد درست</summary><div class="small" style="line-height:2">${r.self_check.map(x=>`<div>${x.ok===true?'✅':'❌'} <b>${cesc(x.item_fa||'')}</b>${x.note_fa?' — '+cesc(x.note_fa):''}</div>`).join('')}</div></details>`:''}</div>`}
function drawIdeas(r){const R={low:['b-ok','ریسک فکت کم'],medium:['b-warn','ریسک فکت متوسط'],high:['b-bad','ریسک فکت زیاد']};
  return `<div class="card idcard"><h2 style="margin-top:0">💡 ${(r.ideas||[]).length} ایده <span class="sub">${r.fmt==='long'?'🎬 بلند':'📱 شورت'}${r.cat_fa?' · '+cesc(r.cat_fa):''}</span></h2><div class="grid g2">${(r.ideas||[]).map((x,i)=>{const k=R[x.fact_risk]||R.medium;return `<div class="wr-idea"><div class="t">${cesc(x.title||'')}</div><div class="ltr small" style="margin:4px 0;color:var(--teal)">🪝 ${cesc(x.hook||'')}</div><div>${cesc(x.angle_fa||'')}</div><div class="muted small" style="margin-top:4px">${cesc(x.why_fa||'')}</div>${x.ladder?`<div class="ltr small muted" style="margin-top:4px">🪜 ${cesc(x.ladder)}</div>`:''}<div style="margin-top:6px"><span class="badge b-info">${cesc(x.pattern||'')}</span><span class="badge ${k[0]}">${k[1]}</span>${x.score?`<span class="badge" title="${cesc((x.score.why||[]).map(w=>w[0]+' ×'+w[1]).join(' · '))}">📈×${x.score.x}</span>`:''}${x.sat&&x.sat.verdict==='saturated'?`<span class="badge b-bad" title="${cesc((x.sat.best||[]).map(b=>b[0]+' '+fmtN(b[1])).join(' | '))}">⚠️ اشباع: ${x.sat.n} مشابه، میانه ${fmtN(x.sat.median)}</span>`:x.sat&&x.sat.verdict==='proven'?`<span class="badge b-ok">✅ مشابهش جواب داده</span>`:''}</div><button class="btn hot wr-ib" style="margin-top:8px" onclick="wrIdea(${i},this)">✍️ همین را بنویس</button></div>`}).join('')}</div></div>`}
function wrIdea(i,b){const r=SC.cur.result;const x={...r.ideas[i],_fmt:r.fmt};if(r.cat)$('#wr_cat').value=r.cat;wrFmt(r.fmt||WR.fmt);wrGo('script',b,x)}
function drawShorts(r){return `<div class="card idcard"><h2 style="margin-top:0">✂️ ${(r.shorts||[]).length} شورت از ویدیوی بلند <span class="sub">${cesc(r.cat_fa||'')}</span></h2>${(r.shorts||[]).map((x,i)=>`<div class="wr-idea" style="margin-bottom:12px"><div class="t">${i+1}. ${cesc(x.title||'')}</div><div class="muted small">${cesc(x.why_fa||'')} · ${fmtN(x.word_count||0)} کلمه · ${fmtD(x.est_seconds||0)}</div>${factBar(x.claims)}${lintHtml(x.ai_lint)}<div class="wr-script">${cesc(x.script||'')}</div>${beatsHtml(x.beats)}${voxHtml(x.vox,'SC.cur.result.shorts['+i+'].vox')}${cameoHtml(x.lumo_cameos)}<details><summary class="muted small" style="cursor:pointer">🧾 فکت‌ها</summary>${claimsHtml(x.claims,r.sources)}</details><div class="row" style="margin-top:6px"><button class="btn" onclick="copyTxt(SC.cur.result.shorts[${i}].script)">📋 کپی</button><button class="btn sec" onclick="wrToLab(SC.cur.result.shorts[${i}].script)">⬆️ ببر به «اسکریپت دارم»</button></div></div>`).join('')}</div>`}
function wrToLab(t){SC.srcWrite=SC.cur&&SC.cur.kind==='write'?SC.cur.id:null;$('#sc_txt').value=t||SC.cur.result.script||'';scWC();scMode('lab');$('#sc_txt').focus();ctoast('حالا میم/استوری‌بورد/نمره را بزن')}
function expWrite(){const r=SC.cur.result,L=[`# ${(r.title_options||[r.work_title])[0]}`,'',`- Format: ${r.fmt} · ${r.word_count} words · ~${fmtD(r.est_seconds||0)}`,`- Category: ${r.cat_fa||'-'}`,'','## Script','',r.script||'',''];
  if((r.chapters||[]).length)L.push('## Chapters','',...r.chapters.map(c=>`- ${c.start} ${c.title}`),'');
  if((r.beats||[]).length)L.push('## Beats','','| time | line | caption | visual |','|---|---|---|---|',...r.beats.map(b=>`| ${fmtD(b.t0||0)} | ${(b.line||'').replace(/\|/g,'/')} | **${b.caption||''}** | ${(b.visual||'').replace(/\|/g,'/')} |`),'');
  L.push('## Fact check','',...(r.claims||[]).map(c=>`- ${(FST[c.status]||FST.unchecked)[0]} ${c.claim} — "${c.evidence||c.quote||''}" [${c.source||''}]`),'');
  if((r.unverified||[]).length)L.push('### Not in sources','',...r.unverified.map(x=>'- '+x),'');
  L.push('## Sources','',...(r.sources||[]).map(x=>`- [${x.id}] ${x.title} — ${x.url}`),'','## Titles','',...(r.title_options||[]).map(x=>'- '+x),'','## Description','',r.description||'','','## Tags','',(r.tags||[]).join(', '),'');
  if((r.pronunciations||[]).length)L.push('## Pronunciation','',...r.pronunciations.map(x=>`- ${x.word} → ${x.say}`),'');
  if(r.thumbnail_prompt)L.push('## Thumbnail','',r.thumb_text||'','',r.thumbnail_prompt,'');
  if(r.pinned_comment)L.push('## Pinned comment','',r.pinned_comment,'');
  if((r.lumo_cameos||[]).length)L.push('## Lumo cameos','',...r.lumo_cameos.map(c=>`- beat ${c.beat} · ${c.excuse} · narrator ${c.narrator_tone} · ${c.what_fa||''}`),'');
  if((r.vox||[]).length)L.push('## VoxCPM2 chunks','','| # | speaker | instruction + text | takes | cfg | pause |','|---|---|---|---|---|---|',...r.vox.map(c=>`| ${c.i} | ${c.speaker} | ${(c.instruction||'')+(c.text||'').replace(/\|/g,'/')}${c.note?' ✂️ '+c.note:''} | ${c.takes||1} | ${c.cfg||2} | ${c.pause_after_ms??200} |`),'');
  if(_arr(r.title_scores).length)L.push('## Title data scores','',..._arr(r.title_scores).map(s=>`- ${s.t} — x${s.x}${s.sat&&s.sat.verdict==='saturated'?' ⚠️ saturated ('+s.sat.n+' near-clones, median '+s.sat.median+')':''}`),'');
  if(_arr(r.versions).length>1)L.push(`> Version: ${(r.versions[r.active??0]||{}).label||''} (of ${r.versions.length})`,'');
  L.push('## STATE UPDATE','','```',`episode: ${r.ep_planned||''}`,`format: ${r.format_id||r.fmt} · category: ${r.cat||'-'} · topic: ${r.work_title||''}`,`lumo_excuses: ${(r.lumo_cameos||[]).map(c=>c.excuse).join(', ')||'none'}`,`lumo_canon: ${(r.lumo_canon||[]).join(' | ')||'none'}`,`planned_done: ${(r.planned_done||[]).join(', ')||'none'}`,'```','');
  dlFile('script_'+(r.work_title||'video').replace(/[^\w]+/g,'_').slice(0,40)+'.md',L.join('\n'))}
async function kStat(){try{const o=await capi('/cx/api/keys');const k=o.keys||[];$('#kstat').innerHTML=k.length?`<div class="muted small" style="margin-bottom:4px">مصرف امروز هر کلید (روز گوگل):</div><div class="kst">${k.map(x=>`<span class="badge ${x.bad?'b-bad':x.exhausted.length?'b-warn':'b-ok'}" title="${cesc(Object.entries(x.used).map(([m,n])=>m+': '+n).join('\n')+(x.exhausted.length?'\nسهمیه پر: '+x.exhausted.join(', '):'')+(x.bad?'\n'+x.bad:''))}">#${x.n} ${cesc(x.masked.slice(-6))} · ${x.total} درخواست${x.exhausted.length?' · '+x.exhausted.length+' مدل پر':''}${x.bad?' · نامعتبر':''}</span>`).join('')}</div>`:''}catch(e){}}

/* ---------- 🎙 VoxCPM2 + 📖 story & skill ---------- */
const SPK={narrator:['🎙','راوی','b-info'],lumo:['🦐','لومو','b-ok']};
const TONE={harsh:['🔥','تند','b-bad'],cold:['🧊','سرد',''],ignore:['🙄','بی‌اعتنا',''],soft:['🫶','نرم','b-ok']};
async function voxRedo(b){if(!SC.cur||!SC.cur.id)return;const old=b.innerHTML;b.disabled=true;b.innerHTML='⏳ چانک‌بندی…';
  try{const o=await capi('/cx/api/write/vox',{id:SC.cur.id,opts:tierOpts('#wr_tier')});if(o.error)throw o.error;SC.cur.result=o.result;scDraw();usedShow('#wr_tier',o.used);
    ctoast('🎙 '+((o.result.vox||[]).length)+' چانک'+(o.result.vox_auto?' (با قانون‌های اسکیل)':''))}
  catch(e){ctoast(aiErr(e));b.disabled=false;b.innerHTML=old}}
function voxHtml(V,path){if(!V||!V.length)return '';return `<details><summary class="muted" style="cursor:pointer;margin:8px 0">🎙 ${V.length} چانک VoxCPM2 <span class="small">(هر چانک = یک گوینده + یک حس)</span></summary>
  <div class="row" style="margin:6px 0"><button class="btn sec" onclick="expVox(${path},'py')">⬇️ اسکریپت رندر پایتون</button><button class="btn sec" onclick="expVox(${path},'json')">⬇️ JSON</button><button class="btn sec" onclick="expVox(${path},'txt')">⬇️ متن چانک‌ها</button><button class="btn sec" onclick="vsExport(0,${path},(SC.cur.result.title_options||[SC.cur.result.work_title||''])[0])">⬇️ متن برای VoiceStudio</button></div>
  <div class="muted small" style="margin:2px 0 6px">🎙 ساخت خودکار صدا با VoiceStudio: «🧪 اسکریپت دارم» › «🎬 استوری‌بورد» › کارت «🎞 تدوین اولیه».</div>
  <table class="wr-beats">${V.map(c=>{const s=SPK[c.speaker]||SPK.narrator;return `<tr><td class="tm">${c.i}</td><td><span class="badge ${s[2]}">${s[0]} ${s[1]}</span></td><td><div style="color:var(--teal);font-size:12px">${cesc(c.instruction||'')}</div><div style="cursor:pointer" onclick='copyTxt(${cesc(JSON.stringify((c.instruction||'')+(c.text||'')))})'>${cesc(c.text||'')}</div>${c.note?`<div class="muted small">✂️ ${cesc(c.note)}</div>`:''}</td><td class="tm">×${c.takes||1}<br>cfg ${c.cfg||2}<br>${c.pause_after_ms??200}ms</td></tr>`}).join('')}</table></details>`}
function cameoHtml(C){return C&&C.length?`<h3>🦐 حضور لومو <span class="sub">${C.length} بار</span></h3>${C.map(c=>{const t=TONE[c.narrator_tone]||TONE.cold;return `<div class="trow"><span class="badge b-info">${cesc(c.excuse||'')}</span><span class="badge ${t[2]}">${t[0]} راوی ${t[1]}</span> ${cesc(c.what_fa||'')}</div>`}).join('')}`:''}
function lintHtml(L){return L&&L.length?`<div class="note bad">🤖 ${L.length} عبارت «بوی هوش مصنوعی» هنوز مانده: ${L.map(h=>`<b class="ltr" style="display:inline-block">${cesc(h.phrase)}</b>`).join('، ')} — قبل از ضبط عوضش کن.</div>`:''}
function expVox(V,kind){const name=(SC.cur.result.work_title||'episode').replace(/[^\w]+/g,'_').slice(0,40);
  if(kind==='json')return dlFile('vox_'+name+'.json',JSON.stringify(V,null,1),'application/json');
  if(kind==='txt')return dlFile('vox_'+name+'.txt',V.map(c=>`#${c.i} [${c.speaker}] x${c.takes||1} cfg ${c.cfg||2} pause ${c.pause_after_ms??200}ms${c.note?' · '+c.note:''}\n${c.instruction||''}${c.text||''}\n`).join('\n'));
  if(!expVox._old){fetch('/cx/api/vox/tpl',{cache:'no-store'}).then(r=>{if(!r.ok)throw 0;return r.text()}).then(t=>{
      const title=(SC.cur.result.title_options||[name])[0].replace(/\n/g,' ');
      dlFile('vox_'+name+'.py',t.split('__CHUNKS__').join(JSON.stringify(JSON.stringify(V))).split('__NAME__').join(name).split('__TITLE__').join(title),'text/x-python');
      ctoast('⬇️ اسکریپت رندر با «گوش دادن خودکار» (v9). خروجی: _ASSEMBLED_best.wav')}).catch(()=>{expVox._old=1;expVox(V,kind);expVox._old=0});return}
  const py=`# VoxCPM2 batch render — generated by Trilomo for: ${(SC.cur.result.title_options||[name])[0].replace(/\n/g,' ')}
# usage:  python vox_${name}.py --narrator narrator_ref.wav --lumo lumo_ref.wav [--lumo-pitch 3] [--draft]
# mode: controllable cloning (reference_wav_path) so the (instruction) controls style. Hi-Fi mode would ignore it.
import json, os, argparse
import numpy as np, soundfile as sf
CHUNKS = json.loads(${JSON.stringify(JSON.stringify(V))})
ap = argparse.ArgumentParser()
ap.add_argument('--narrator', required=True); ap.add_argument('--lumo')
ap.add_argument('--out', default='vox_${name}'); ap.add_argument('--draft', action='store_true', help='10 steps, 1 take each (fast preview)')
ap.add_argument('--lumo-pitch', type=float, default=0, help='semitones up for Lumo if he uses your own voice (needs librosa)')
a = ap.parse_args()
from voxcpm import VoxCPM
m = VoxCPM.from_pretrained('openbmb/VoxCPM2', load_denoiser=False)
sr = m.tts_model.sample_rate
refs = {'narrator': a.narrator, 'lumo': a.lumo or a.narrator}
os.makedirs(a.out, exist_ok=True); mix = []
for c in CHUNKS:
    spk = c.get('speaker', 'narrator'); takes = 1 if a.draft else int(c.get('takes') or 1)
    for t in range(takes):
        wav = m.generate(text=(c.get('instruction') or '') + c['text'], reference_wav_path=refs.get(spk, a.narrator),
                         cfg_value=float(c.get('cfg') or 2.0), inference_timesteps=10 if a.draft else 16)
        if spk == 'lumo' and a.lumo_pitch:
            import librosa; wav = librosa.effects.pitch_shift(np.asarray(wav, dtype=np.float32), sr=sr, n_steps=a.lumo_pitch)
        sf.write(os.path.join(a.out, f"{int(c['i']):03d}_{spk}_take{t + 1}.wav"), wav, sr)
        if t == 0:
            mix += [np.asarray(wav, dtype=np.float32), np.zeros(int(sr * (c.get('pause_after_ms', 200) or 0) / 1000), dtype=np.float32)]
    print(f"{c['i']}/{len(CHUNKS)} {spk}: {c['text'][:60]}")
sf.write(os.path.join(a.out, '_ASSEMBLED_take1.wav'), np.concatenate(mix), sr)
print('done ->', a.out, '(pick better takes for lines marked x2/x3, hard-cut clips with a note)')
`;dlFile('vox_'+name+'.py',py,'text/x-python')}
async function wrMade(sid,on,b){const o=await capi('/cx/api/story/made',{script_id:sid,made:on});ctoast(on?`✅ قسمت ${o.n||''} ثبت شد — لومو و STATE به‌روز شد`:'برداشته شد');if(b&&SC.cur&&SC.cur.id===sid){SC.cur.made=on;SC.cur.n=o.n;scDraw()}if(ST_.loaded)stLoad();scHist()}
/* --- story tab --- */
const ST_={loaded:false,d:null};
async function stLoad(){const d=await capi('/cx/api/story');ST_.d=d;ST_.loaded=true;const made=d.episodes.filter(e=>e.made),cur=d.current,nx=d.next;
  $('#st_snap').innerHTML=`<div class="row" style="gap:8px;flex-wrap:wrap"><span class="badge b-ok">فاز ${cur.id} · ${cesc(cur.fa)}</span><span class="badge">${made.length} قسمت ساخته‌شده</span><span class="badge b-info">قالب پیشنهادی بعدی: ${d.next_format}</span>${(d.recent_beats||d.recent_excuses).length?`<span class="badge">ضرب‌های اخیر لومو: ${(d.recent_beats||d.recent_excuses).join('، ')}</span>`:''}</div>
   <div class="small ltr" style="margin-top:8px;color:var(--muted)">${cesc(cur.do)}</div>
   ${nx?`<div class="note ${d.due?'info':''}" style="margin-top:10px">${d.due?'🔔 <b>وقتش رسیده:</b>':'⏭ مرحله‌ی بعد:'} ${nx.id} · ${cesc(nx.fa)} <span class="muted small">(${cesc(d.why)})</span></div>`:''}`;
  $('#st_subs').value=d.subs||0;$('#st_phase').innerHTML=d.arc.map(a=>`<option value="${a.id}" ${a.id===cur.id?'selected':''}>${a.id} · ${cesc(a.fa)}</option>`).join('');
  const E=d.episodes;$('#st_eps').innerHTML=E.length?`<table class="wr-beats" style="direction:rtl">${E.slice().reverse().map(e=>`<tr><td style="width:34px"><input type="checkbox" ${e.made?'checked':''} onchange="wrMade(${e.script_id},this.checked)" title="ساختم"></td><td class="tm">${e.made?'#'+e.n:'—'}</td><td><span class="badge b-info">${cesc(e.format||e.fmt)}</span></td><td class="ltr" style="cursor:pointer;text-align:left" onclick="stOpen(${e.script_id})"><b>${cesc(e.title)}</b></td><td class="muted small">${cesc(e.cat||'')}</td><td class="muted small ltr">${cesc((e.excuses||[]).join(', '))}</td></tr>`).join('')}</table>`:'<div class="empty">هنوز اسکریپتی ننوشته‌ای — از «✍️ نوشتن اسکریپت» شروع کن.</div>';
  const K={planned:['🗓','برنامه‌ریزی‌شده'],event:['⭐','اتفاق انجام‌شده'],canon:['📜','واقعیت داستان'],lesson:['🎓','درس']};
  $('#st_lore').innerHTML=d.lore.length?d.lore.map(x=>{const k=K[x.kind]||['•',x.kind];return `<div class="trow"><span class="badge">${k[0]} ${k[1]}</span>${x.ep_from?`<span class="badge b-info">ep ${x.ep_from}${x.ep_to&&x.ep_to!==x.ep_from?'–'+x.ep_to:''}</span>`:''} <span>${cesc(x.text)}</span> <button class="btn sec" style="padding:2px 8px" onclick="stDelLore(${x.id})">🗑</button></div>`}).join(''):'<div class="muted small">هنوز چیزی ثبت نشده (فاز آغاز).</div>'}
const SX={t:null};
function sxSpark(sp){const v=sp.map(x=>x[2]||0);if(v.length<2)return '';const mx=Math.max(...v),mn=Math.min(...v),W=260,H=46;const pts=v.map((y,i)=>`${(i/(v.length-1)*W).toFixed(1)},${(H-4-(mx>mn?(y-mn)/(mx-mn):0.5)*(H-8)).toFixed(1)}`).join(' ');
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="display:block"><polyline points="${pts}" fill="none" stroke="#ff8a4c" stroke-width="2.5" stroke-linejoin="round"/></svg>`}
function sxDraw(d){const b=$('#sx_box');if(!b)return;const J=d.job||{},L=d.learn||{},f=n=>n==null?'—':fmtN(n),sg=n=>n==null?'':(n>=0?'+':'')+fmtN(n);
  const set=`<div class="row" style="gap:8px;flex-wrap:wrap"><input type="text" id="sx_ch" value="${cesc(d.channel||'')}" placeholder="@YourChannel یا لینک کانال" style="direction:ltr;min-width:260px"><button class="btn hot" onclick="sxRefresh(this)" ${J.running?'disabled':''}>${J.running?'<span class="spin"></span> '+cesc(J.msg||''):'🔄 به‌روزرسانی'}</button>
    <label class="chk" style="margin:0"><input type="checkbox" id="sx_daily" ${d.daily?'checked':''} onchange="sxOpt()"> <span>روزی یک بار خودکار</span></label><label class="chk" style="margin:0"><input type="checkbox" id="sx_auto" ${d.auto_subs?'checked':''} onchange="sxOpt()"> <span>ساب را خودکار در «وضعیت داستان» بگذار</span></label></div>
    ${J.error?`<div class="note bad small" style="margin-top:6px">${J.error==='NO_CHANNEL'?'اول آدرس کانال را بنویس':cesc(J.error)}</div>`:''}`;
  if(!d.have){b.innerHTML=set+`<div class="muted small" style="margin-top:8px">هنوز آماری نیست. آدرس کانال (مثلاً <span class="ltr">@trilomo</span>) را بنویس و «🔄» را بزن. اطلاعات از صفحه‌ی عمومی کانال با yt-dlp خوانده می‌شود؛ کلید یا ورود لازم نیست.</div>`;return}
  const ev=(d.events||[]).filter(e=>!e.seen);
  const head=`${ev.length?`<div class="note info" style="margin-top:8px">🎉 <b>رسیدی به ${ev.map(e=>fmtN(e.m)).join('، ')} ساب!</b> وقت یک اتفاق داستانی؟ <button class="btn hot" style="margin:0 6px" onclick="sxSeen();stPropose(this)">💡 پیشنهاد اتفاق بعدی</button><a style="cursor:pointer" onclick="sxSeen()">بعداً</a></div>`:''}
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-top:10px">
     <div class="card" style="margin:0;padding:10px"><div class="muted small">ساب</div><b style="font-size:22px">${f(d.last.subs)}</b><div class="small" style="color:var(--teal)">${sg(d.d_subs7)} در ۷ روز</div></div>
     <div class="card" style="margin:0;padding:10px"><div class="muted small">بازدید کل ویدیوها</div><b style="font-size:22px">${f(d.last.views)}</b><div class="small" style="color:var(--teal)">${sg(d.d_views7)} در ۷ روز</div></div>
     <div class="card" style="margin:0;padding:10px"><div class="muted small">۲۸ روز</div><b style="font-size:18px">${sg(d.d_views28)}</b> <span class="muted small">بازدید</span><div class="small">${sg(d.d_subs28)} ساب</div></div>
     <div class="card" style="margin:0;padding:10px"><div class="muted small">${d.days} روز ثبت · ${d.n_videos} ویدیو</div>${sxSpark(d.spark||[])}</div></div>
    ${(d.top||[]).length?`<h4 style="margin:12px 0 4px">🔥 بیشترین رشد این هفته</h4><table class="wr-beats">${d.top.map(v=>`<tr><td class="ltr"><a href="https://youtu.be/${cesc(v.id)}" target="_blank">${cesc(v.title)}</a></td><td class="tm">${v.kind==='short'?'شورت':'بلند'}</td><td class="tm">${fmtN(v.views)}</td><td class="tm" style="color:var(--teal)">${v.d7!=null?'+'+fmtN(v.d7):''}</td></tr>`).join('')}</table>`:''}`;
  const le=L.ready?`<h4 style="margin:14px 0 4px">🎓 چه چیزی در کانال خودت جواب می‌دهد <span class="muted small">(${L.n} شورت · میانه ${fmtN(Math.round(L.median||0))} بازدید در ۷ روز اول · ${L.matched} تا به اسکریپت‌های برنامه وصل شد)</span></h4>
     ${(L.insights||[]).length?L.insights.map(i=>`<div class="trow"><span class="badge ${i.x>=1?'b-ok':'b-bad'}">${i.x>=1?'▲':'▼'} ×${i.x}</span><span class="small" style="flex:1;margin:0 6px">${cesc(i.fa)}</span><button class="btn sec" style="padding:2px 10px" onclick='sxLesson(${cesc(JSON.stringify(i.lesson))})' title="به «درس‌ها» در داستان لومو و اسکیل اضافه شود">➕ درس</button></div>`).join(''):'<div class="muted small">هنوز الگوی قوی‌ای (بالای ۱٫۳× یا زیر ۰٫۷۵×) دیده نمی‌شود — خوب است، یعنی کانال یکدست است.</div>'}
     <div class="muted small" style="margin-top:4px">قاعده: فقط گروه‌هایی با حداقل ۳ ویدیو. درس فقط با تأیید تو به اسکیل اضافه می‌شود.</div>`
   :`<div class="muted small" style="margin-top:10px">🎓 یادگیری از کانال خودت بعد از ${L.need||15} شورت (حداقل ۳ روزه) فعال می‌شود: الان ${L.n||0} از ${L.need||15}.</div>`;
  b.innerHTML=set+head+le;const bd=$('#sx_badge');if(bd)bd.innerHTML=ev.length?'<span class="badge b-info">🎉</span>':d.last?`<span class="badge">${f(d.last.subs)} ساب</span>`:''}
async function sxLoad(){try{const d=await capi('/cx/api/stats');sxDraw(d);clearTimeout(SX.t);if((d.job||{}).running)SX.t=setTimeout(sxLoad,2500)}catch(e){}}
async function sxRefresh(b){const ch=$('#sx_ch').value.trim();if(!ch)return ctoast('آدرس کانال را بنویس');b.disabled=true;const d=await capi('/cx/api/stats/refresh',{channel:ch});sxDraw(d);SX.t=setTimeout(async()=>{await sxLoad();stLoad()},2500)}
async function sxOpt(){await capi('/cx/api/stats/refresh',{save_only:1,stats_daily:$('#sx_daily').checked,stats_auto_subs:$('#sx_auto').checked});ctoast('💾 ذخیره شد')}
async function sxSeen(){await capi('/cx/api/stats/seen',{});sxLoad()}
async function sxLesson(t){const x=prompt('این درس به اسکیل اضافه شود؟ (می‌توانی ویرایش کنی)',t);if(x===null)return;await capi('/cx/api/story/lore',{text:x.trim()||t,kind:'lesson'});ctoast('🎓 به درس‌ها اضافه شد');stLoad()}
function stOpen(sid){const i=(SC.hist||[]).findIndex(p=>p.id===sid);if(i>=0)scOpen(i)}
async function stSet(){await capi('/cx/api/story/set',{subs:+$('#st_subs').value||0});ctoast('ذخیره شد');stLoad()}
async function stPhase(){if(!confirm('فاز داستان دستی عوض شود؟'))return stLoad();await capi('/cx/api/story/set',{phase:$('#st_phase').value});stLoad()}
async function stLore(b){const t=$('#st_txt').value.trim();if(!t)return ctoast('اول بنویس چه اتفاقی افتاد');const k=$('#st_kind').value;const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span>';
  try{const o=await capi('/cx/api/story/lore',k==='auto'?{text:t,ai:true}:{text:t,kind:k,ep_from:+$('#st_ep').value||null});if(o.error)throw o.error;$('#st_txt').value='';ctoast(o.summary_fa||'ثبت شد');
    if((o.made_titles||[]).length)ctoast('عنوان‌های ساخته‌شده را در جدول قسمت‌ها تیک بزن: '+o.made_titles.join('، '));stLoad()}catch(e){$('#st_prop').innerHTML=`<div class="note bad">${aiErr(e)}</div>`}b.disabled=false;b.innerHTML=old}
async function stDelLore(id){if(!confirm('پاک شود؟'))return;await capi('/cx/api/story/lore/delete',{id});stLoad()}
async function stPropose(b){const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span> '+cesc(tierLabel('#wr_tier'))+'…';
  try{const o=await capi('/cx/api/story/propose',{opts:tierOpts('#wr_tier')});if(o.error)throw o.error;usedShow('#wr_tier',o.used);ST_.prop=o.proposals;
    $('#st_prop').innerHTML=`<div class="grid g2" style="margin-top:10px">${o.proposals.map((p,i)=>`<div class="wr-idea"><b>${cesc(p.title_fa||'')}</b> ${p.best_format?`<span class="badge b-info">${cesc(p.best_format)}</span>`:''}<div class="small" style="margin:4px 0">${cesc(p.text_fa||'')}</div><div class="small ltr muted">${cesc(p.text||'')}</div><button class="btn hot" style="margin-top:8px" onclick="stApprove(${i})">✅ تأیید — در قسمت بعدی بیاید</button></div>`).join('')}</div>`;tierAfter('#wr_tier')}
  catch(e){$('#st_prop').innerHTML=`<div class="note bad">${aiErr(e)}</div>`}b.disabled=false;b.innerHTML=old}
async function stApprove(i){const p=ST_.prop[i];const t=prompt('می‌توانی ویرایش کنی:',p.text);if(t===null)return;await capi('/cx/api/story/lore',{text:(t.trim()||p.text),kind:'planned',phase:p.phase||''});$('#st_prop').innerHTML='';ctoast('🗓 برنامه‌ریزی شد — نویسنده در قسمت بعدی اجرایش می‌کند');stLoad()}
async function stState(){const b=$('#st_state');if(b.style.display!=='none'){b.style.display='none';return}const r=await fetch('/cx/api/skill/state');b.textContent=await r.text();b.style.display=''}

/* ---------- v7: evidence-based suggestions, versions, title scores, models, dashboard ---------- */
function tsBadge(s){if(!s)return '';const sat=s.sat||{};const tip=(s.why||[]).map(w=>w[0]+' ×'+w[1]).join(' · ')+(sat.verdict==='saturated'?` · ⚠️ اشباع: ${sat.n} عنوان مشابه، میانه ${fmtN(sat.median||0)}`:sat.verdict==='proven'?` · ✅ مشابهش جواب داده: ${fmtN((sat.best||[[0,0]])[0][1])}`:'');
  return ` <span class="n" title="${cesc(tip||'بدون نشانه‌ی خاص')}" style="${s.x>=1.3?'color:var(--teal);font-weight:800':''}">📈×${s.x}</span>${sat.verdict==='saturated'?' <span title="'+cesc(tip)+'">⚠️</span>':''}`}
const _arr=x=>Array.isArray(x)?x:[];   // 1.3.0: a bad result field never crashes the page
function titleChips(r){const CS=_arr(r.title_scores);const best=CS.length?Math.max(...CS.map(s=>s.x)):0;
  return (r.title_options||[]).map((t,i)=>{const s=CS.find(x=>x.t===t);return `<button class="chip ${s&&s.x===best&&CS.length>1?'on':''}" onclick='copyTxt(${cesc(JSON.stringify(t))})'>${cesc(t)}${tsBadge(s)}</button>`}).join('')}
function suggHtml(r){const CS=_arr(r.suggestions),V=_arr(r.versions);let h='';
  if(V.length>1)h+=`<div class="row" style="gap:6px;margin:6px 0"><span class="muted small">نسخه‌ها:</span>${V.map((v,i)=>`<button class="chip ${(r.active??0)===i?'on':''}" onclick="wrVer(${i},this)" title="${cesc((v.applied||[]).join(', '))}">${cesc(v.label||('v'+i))}</button>`).join('')}<span class="muted small">هر وقت خواستی به «اصلی» برگرد. هیچ نسخه‌ای پاک نمی‌شود.</span></div>`;
  if(!CS.length)return h+juryHtml(r);
  return h+`<details class="wr-sugg" style="margin:8px 0"><summary style="cursor:pointer"><b>💡 ${CS.length} پیشنهاد برای بهتر شدن</b> <span class="muted small">بر اساس داده‌ی کانال‌های هم‌نیش و هم‌سبک · اختیاری · نسخه‌ی فعلی دست نمی‌خورد</span></summary>
   <div style="margin-top:8px">${CS.map(s=>`<label class="chk" style="display:flex;gap:8px;align-items:flex-start;margin:6px 0"><input type="checkbox" class="sg" value="${s.id}"><span><b>${cesc(s.fa)}</b> <span class="badge ${s.strength==='قوی'?'b-ok':''}">${cesc(s.strength)}</span><br><span class="muted small">${cesc(s.why_fa)}</span></span></label>`).join('')}
   <div class="row" style="margin-top:8px"><button class="btn hot wr-ib" onclick="wrImprove(this)">✨ ساخت نسخه‌ی بهتر با موارد انتخاب‌شده</button><span class="muted small">یک تماس با مدل انتخاب‌شده در منوی مدل (GapGPT یا Gemini)، به‌علاوه‌ی فکت‌چک و چانک صدای تازه</span></div></div></details>`+juryHtml(r)}
async function wrImprove(b){const ids=[...document.querySelectorAll('#scres .sg:checked')].map(x=>x.value);if(!ids.length)return ctoast('اول یکی دو مورد را تیک بزن');
  const old=b.innerHTML;document.querySelectorAll('.wr-ib').forEach(x=>x.disabled=true);b.innerHTML='<span class="spin"></span> در حال ساخت نسخه‌ی بهتر…';
  try{const o=await capi('/cx/api/write/improve',{id:SC.cur.id,ids,opts:tierOpts('#wr_tier')},true);if(o.error)throw o.error;usedShow('#wr_tier',o.used);SC.cur.result=o.result;scDraw();gapResultReceived(o);scHist();ctoast('✨ نسخه‌ی جدید ساخته شد — «اصلی» هم سر جایش است');tierAfter('#wr_tier')}
  catch(e){ctoast('نشد: '+aiErr(e))}document.querySelectorAll('.wr-ib').forEach(x=>x.disabled=false);b.innerHTML=old}
async function wrVer(v,b){const o=await capi('/cx/api/write/version',{id:SC.cur.id,v});if(o.error)return ctoast(o.error);SC.cur.result=o.result;scDraw();scHist()}
async function mdLoad(){const box=$('#st_models');if(box.dataset.ok)return;const o=await capi('/cx/api/models');box.dataset.ok=1;
  box.innerHTML=o.models.map(g=>`<h3 style="margin:14px 0 6px">${cesc(g.fa)}</h3>${g.items.map(m=>`<div class="trow" style="align-items:flex-start"><div style="min-width:180px"><a href="${m.url}" target="_blank" rel="noreferrer"><b>${cesc(m.name)}</b> ↗</a>${m.subs?`<div class="muted small">${fmtN(m.subs)} ساب</div>`:''}</div><div style="flex:1"><a class="ltr" style="display:inline-block" href="${m.video}" target="_blank" rel="noreferrer">▶ ${cesc(m.video_title)}</a> <span class="badge">${fmtN(m.views)} بازدید</span><div class="muted small">${cesc(m.learn_fa)}</div></div></div>`).join('')}`).join('')+`<div class="muted small" style="margin-top:10px">لینک‌ها در تاریخ ۲۰۲۶-۱۱-۲۹ با oEmbed یوتیوب بررسی شدند. عددها مربوط به همان تاریخ‌اند.</div>`}
async function dashVer(){try{const r=await fetch('/cx/api/version',{cache:'no-store'});if(!r.ok)return null;return await r.json()}catch(e){return null}}
function dashMsg(h){const m=$('#dashmsg');m.innerHTML=h||'';m.style.display=h?'block':'none'}
async function dashOpen(){const f=$('#dashf');if(f.src&&f.src!=='about:blank'&&!f._bad)return;
  const v=await dashVer();
  if(!v||(v.v||0)<7){f._bad=1;f.style.display='none';f.src='about:blank';return dashMsg(`<b>⚠️ سرور هنوز نسخه‌ی قدیمی هسته است.</b><div class="small" style="margin-top:6px;line-height:2">ظاهر برنامه تازه شده، ولی پنجره‌ی سیاه قبلی (نسخه‌ی قبل) هنوز باز است و جواب می‌دهد. <b>همه‌ی پنجره‌های سیاه قدیمی را ببند</b> (اگر پیدا نکردی، در Task Manager برنامه‌ی python.exe را ببند)، بعد دوباره <b>run.bat</b> را بزن. از v7 به بعد این کار خودکار انجام می‌شود.<br>تا آن موقع: با دکمه‌ی <b>📂 باز کردن از فایل</b> فایل <span class="ltr">dashboard\\Pinicore_Dossier.html</span> را انتخاب کن.</div>`)}
  if(!v.dashboard){f._bad=1;f.style.display='none';f.src='about:blank';return dashMsg(`<b>📂 فایل داشبورد پیدا نشد.</b><div class="small" style="margin-top:6px;line-height:2">فایل <span class="ltr">Pinicore_Dossier.html</span> را در پوشه‌ی <span class="ltr">TrilomoData\\core\\dashboard\\</span> بگذار، یا همین حالا با دکمه‌ی <b>📂 باز کردن از فایل</b> انتخابش کن.</div>`)}
  f._bad=0;f.style.display='';dashMsg('');f.onload=dashTheme;f.src='/cx/dashboard/'}
function dashPick(inp){const fl=inp.files&&inp.files[0];if(!fl)return;const f=$('#dashf');if(f._blob)URL.revokeObjectURL(f._blob);
  f._blob=URL.createObjectURL(new Blob([fl],{type:'text/html'}));f._bad=0;f.style.display='';dashMsg('');f.onload=dashTheme;f.src=f._blob;$('#dashnew').href=f._blob;inp.value='';ctoast('داشبورد از فایل باز شد')}
setTimeout(async()=>{const v=await dashVer();if(!v||(v.v||0)<11){const e=$('#cx_toast');ctoast('⚠️ سرور قدیمی Trilomo هنوز باز است. پنجره‌ی سیاه قبلی را ببند و run.bat را دوباره بزن.');clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',9000)}},1500);
function dashTheme(){try{const t=document.documentElement.getAttribute('data-theme');localStorage.setItem('dossier-theme',t);const d=$('#dashf').contentDocument;if(d&&d.documentElement){d.documentElement.setAttribute('data-theme',t);const w=$('#dashf').contentWindow;if(w.setThemeBtn)w.setThemeBtn()}}catch(e){}}


/* ---------- v8: 🗳 jury (several models, independent) ---------- */
function juryHtml(r){const J=r.jury;let b='';
  if(J){const okN=J.n_ok||0,mx=Math.max(1,...(J.titles||[]).map(t=>t.points));
    b=`<div class="row" style="gap:6px;margin:6px 0">${(J.judges||[]).map(j=>`<span class="badge ${j.ok?'b-ok':'b-bad'}" title="${cesc(j.err||(j.s?j.s+' s':''))}">${j.ok?'✅':'❌'} ${cesc(j.model)}</span>`).join('')}</div>
    ${(J.version??0)!==(r.active??0)?`<div class="note warn small">این داوری برای نسخه‌ی ${(J.version??0)===0?'«اصلی»':'v'+J.version} است. برای نسخه‌ی فعلی دوباره داوری کن.</div>`:''}
    ${okN?`<h4 style="margin:10px 0 4px">🏷 عنوان‌ها (رأی ${okN} داور)</h4>${(J.titles||[]).map((t,i)=>`<div class="trow" style="align-items:center"><span class="ltr chip" style="cursor:pointer" onclick='copyTxt(${cesc(JSON.stringify(t.t))})'>${i===0?'🥇 ':''}${cesc(t.t)}</span><div style="flex:1;margin:0 8px"><div style="height:8px;border-radius:8px;background:var(--panel3);overflow:hidden"><i style="display:block;height:100%;border-radius:8px;width:${Math.round(100*t.points/mx)}%;background:var(--grad)"></i></div></div><span class="muted small">${t.points} امتیاز${t.first?` · ${t.first}× نفر اول`:''}</span></div>`).join('')}
    ${(J.best||[]).length?`<h4 style="margin:12px 0 4px">💪 قوی‌ترین خط‌ها</h4>${J.best.map(x=>`<div class="small" style="margin:4px 0"><span class="badge b-ok">${x.votes} رأی</span> <span class="ltr" style="display:inline-block">${cesc(x.line)}</span><div class="muted small ltr" title="${cesc(x.why.join(' | '))}">${cesc((x.why[0]||'').slice(0,140))}</div></div>`).join('')}`:''}
    ${(J.weak||[]).length?`<h4 style="margin:12px 0 4px">⚠️ ضعیف یا «بوی AI»</h4>${J.weak.map(x=>`<div class="small" style="margin:6px 0;padding:6px 8px;border:1px solid var(--line);border-radius:10px"><span class="badge ${x.votes>1?'b-bad':''}" title="${x.votes} داور از ${okN}">${x.votes}/${okN} داور</span> <span class="ltr" style="display:inline-block">${cesc(x.line)}</span><div class="muted small ltr">${cesc(x.why.map(w=>w.slice(0,110)).join(' · '))}</div>${(x.fixes||[]).slice(0,2).map(f=>`<div class="ltr" style="color:var(--teal);cursor:pointer;margin-top:3px" title="کلیک = کپی" onclick='copyTxt(${cesc(JSON.stringify(f))})'>→ ${cesc(f)}</div>`).join('')}</div>`).join('')}<div class="muted small">«۲ از ۳» یعنی دو مدل جدا، بدون خبر از هم، همان خط را ضعیف دانستند. پیشنهادها را با کلیک کپی کن؛ متن خودکار عوض نمی‌شود.</div>`:''}`:'<div class="muted small">هیچ داوری جواب نداد.</div>'}`}
  return `<details class="wr-jury" style="margin:8px 0" ${SC._juryOpen?'open':''}><summary style="cursor:pointer"><b>🗳 هیئت داوران</b> <span class="muted small">چند مدل جدا و مستقل: کدام عنوان؟ کدام خط قوی، ضعیف یا «بوی AI» دارد؟ · فقط نظر می‌دهند، متن عوض نمی‌شود</span></summary>
   <div style="margin-top:8px">${b}<div class="row" style="margin-top:8px"><button class="btn sec wr-jb" onclick="wrJury(this)">🗳 ${J?'دوباره داوری کن':'داوری کن'}</button><span class="muted small">با کلید NVIDIA: Kimi + DeepSeek + GLM + یک Gemini · بدون آن: سه مدل مختلف Gemini</span></div></div></details>`}
function factJuryHtml(r){const F=r.factjury;let b='';
  if(F){const bad=F.flags.filter(f=>f.level==='bad'),may=F.flags.filter(f=>f.level!=='bad'),ST2={partial:'نیمه‌درست',unsupported:'در منبع نیست',contradicted:'خلاف منبع'};
    b=`<div class="row" style="gap:6px;margin:6px 0">${(F.judges||[]).map(j=>`<span class="badge ${j.ok?'b-ok':'b-bad'}" title="${cesc(j.err||'')}">${j.ok?'✅':'❌'} ${cesc(j.model)}</span>`).join('')}</div>
    ${(F.version??0)!==(r.active??0)?`<div class="note warn small">این داوری برای نسخه‌ی ${(F.version??0)===0?'«اصلی»':'v'+F.version} است؛ برای نسخه‌ی فعلی دوباره بزن.</div>`:''}
    ${F.flags.length?'':`<div class="note info small">✅ هیچ داوری مشکلی پیدا نکرد (${F.n_ok} مدل · ${F.sources.length} مقاله‌ی ویکی‌پدیا).</div>`}
    ${F.flags.map(x=>`<div class="small" style="margin:6px 0;padding:6px 8px;border:1px solid ${x.level==='bad'?'var(--red)':'var(--line)'};border-radius:10px"><span class="badge ${x.level==='bad'?'b-bad':''}">${x.level==='bad'?'❌ قطعی':'⚠️ مشکوک'} · ${x.votes}/${F.n_ok} داور · ${ST2[x.status]||x.status}</span> <span class="muted small">خط ${x.i}</span>
      <div class="ltr" style="margin-top:3px">${cesc(x.line)}</div><div class="muted small ltr">${cesc(x.why.join(' · '))}</div>
      ${x.fix.map(f=>`<div class="ltr" style="color:var(--teal);cursor:pointer;margin-top:3px" title="کلیک = کپی" onclick='copyTxt(${cesc(JSON.stringify(f))})'>✏️ ${cesc(f)}</div>`).join('')}</div>`).join('')}
    <div class="muted small" style="margin-top:4px">منابع: ${F.sources.map(s=>`<a href="${cesc(s.url)}" target="_blank">${cesc(s.title)}</a>`).join(' · ')}</div>
    ${bad.length?`<div class="muted small">پیشنهاد: خط‌های قطعی را با ✏️ عوض کن، یا در «💡 پیشنهاد بهتر» بنویس «fix the flagged facts» و نسخه‌ی تازه بساز.</div>`:''}`}
  return `<details class="wr-jury" style="margin:8px 0" ${SC._fjOpen?'open':''}><summary style="cursor:pointer"><b>🔎 داوری فکت</b> ${F?(F.flags.some(f=>f.level==='bad')?'<span class="badge b-bad">مشکل دارد</span>':F.flags.length?'<span class="badge">مشکوک</span>':'<span class="badge b-ok">تمیز</span>'):''} <span class="muted small">چند مدل جدا، هر خط را فقط با متن ویکی‌پدیا می‌سنجند · متن عوض نمی‌شود</span></summary>
   <div style="margin-top:8px">${b}<div class="row" style="margin-top:8px"><button class="btn sec wr-fj" onclick="wrFactJury(this)">🔎 ${F?'دوباره داوری فکت':'داوری فکت'}</button><span class="muted small">جدا از فکت‌چک خود نویسنده؛ برای اطمینان قبل از ساخت</span></div></div></details>`}
async function wrFactJury(b){const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span> داورها ویکی‌پدیا را می‌خوانند… (تا ۲ دقیقه)';
  try{const o=await capi('/cx/api/write/factjury',{id:SC.cur.id});if(o.error)throw o.error;SC.cur.result=o.result;SC._fjOpen=1;scDraw();const n=(o.result.factjury.flags||[]).filter(f=>f.level==='bad').length;ctoast(n?`🔎 ${n} خط مشکل قطعی دارد`:'🔎 داوری فکت تمام شد')}
  catch(e){ctoast('نشد: '+(e==='NO_JUDGES'?'هیچ کلیدی نیست (Gemini یا NVIDIA)':e==='NO_SOURCES'?'مقاله‌ی ویکی‌پدیا پیدا نشد':aiErr(e)))}b.disabled=false;b.innerHTML=old}
{const _jh=juryHtml;juryHtml=function(r){return _jh(r)+factJuryHtml(r)}}
const BT={t:null,last:null};
function btDraw(o){const b=$('#bt_box');if(!b)return;BT.last=o;const I=o.items||[],run=o.running,SS={write:'✍️ نوشتن',jury:'🔎 داوری فکت',sb:'🎬 استوری‌بورد',flow:'🤖 Flow',flow_wait:'🤖 منتظر توست',qc:'🧐 چک عکس',voice:'🎙 صدا + تدوین',upload:'🚀 بسته‌ی آپلود',done:'✅ آماده'};
  const ck=(id,t,sub,on)=>`<label class="chk"><input type="checkbox" id="${id}" ${on?'checked':''}> <span>${t}${sub?` <span class="muted small">${sub}</span>`:''}</span></label>`;
  const setup=run?'':`<div class="row" style="gap:10px;flex-wrap:wrap"><label class="f" style="display:inline">تعداد:</label><select id="bt_n" class="tier">${[1,2,3,4,5].map(n=>`<option ${n===3?'selected':''}>${n}</option>`).join('')}</select><span class="muted small">دسته، قالب و مدل همان انتخاب‌های بالاست · موضوع خالی = خودش ایده انتخاب می‌کند · 💎 Hydrogen شب‌ها استفاده نمی‌شود</span></div>
    <div class="grid g2" style="gap:4px;margin-top:6px">${ck('bt_flow','🤖 عکس‌ها با ربات Flow','Chrome ربات باید باز و وارد حساب باشد',1)}${ck('bt_per2','۲ عکس برای هر شات','Gemini بهترین را انتخاب می‌کند',0)}${ck('bt_voice','🎙 صدا با VoiceStudio + تدوین اولیه','VoiceStudio باید باز باشد',1)}${ck('bt_jury','🔎 داوری فکت چندمدلی','سهمیه‌ی بیشتری مصرف می‌کند',0)}${ck('bt_up','🚀 بسته‌ی آپلود','عنوان، توضیحات، کامنت',1)}</div>
    <div class="row" style="margin-top:8px"><button class="btn hot" onclick="btStart(this)">🌙 شروع ساخت شبانه</button><span class="muted small">کامپیوتر تا آخر کار به خواب نمی‌رود. هر چیزی باز نباشد، همان مرحله رد می‌شود و صبح می‌گوید چه مانده.</span></div>`;
  const list=I.length?`<div style="margin-top:10px">${o.msg?`<div class="note ${run?'info':''} small"><b>${run?'<span class="spin"></span> ':''}${cesc(o.msg)}</b></div>`:''}${I.map(x=>`<div class="card" style="padding:8px 10px;margin:6px 0"><div class="row" style="gap:6px;justify-content:space-between"><span><b>ویدیو ${x.k}</b> ${x.title?`<span class="ltr">${cesc(x.title)}</span>`:''}</span><span class="badge ${x.status==='done'?'b-ok':x.status==='error'?'b-bad':''}">${x.status==='queued'?'⏳ در صف':x.status==='error'?'❌ خطا':x.status==='paused'?'⏸ نیمه‌کاره'+(SS[x.step]?' · '+SS[x.step]:''):SS[x.step]||x.step}</span></div>
     ${(x.log||[]).length?`<div class="muted small" style="margin-top:4px;line-height:1.9">${x.log.slice(-6).map(cesc).join('<br>')}</div>`:''}${x.err?`<div class="small" style="color:var(--red)">${aiErr(x.err)}</div>`:''}
     <div class="row" style="margin-top:4px;gap:6px">${x.write_id?`<button class="btn sec" style="padding:2px 10px" onclick="btOpen(${x.write_id})">✍️ اسکریپت</button>`:''}${x.sb_id?`<button class="btn sec" style="padding:2px 10px" onclick="btOpen(${x.sb_id})">🎬 استوری‌بورد و تدوین</button>`:''}</div></div>`).join('')}
    ${run?`<button class="btn sec" onclick="btStop(this)">⏹ توقف بعد از همین مرحله</button>`:I.some(x=>x.status!=='done')?`<div class="row" style="gap:8px"><button class="btn hot" onclick="btResume(this)">▶️ ادامه‌ی همین ${I.length} ویدیو</button><span class="muted small">♻️ اسکریپت، استوری‌بورد، عکس‌ها و چانک‌های صدایی که آماده‌اند دوباره ساخته نمی‌شوند؛ فقط کارهای مانده انجام می‌شود.</span></div>`:''}</div>`:'';
  b.innerHTML=setup+list;const bd=$('#bt_badge');if(bd)bd.innerHTML=run?'<span class="badge b-info"><span class="spin"></span> در حال کار</span>':I.length?`<span class="badge">${I.filter(x=>x.status==='done').length}/${I.length} آماده</span>`:''}
async function btPoll(){try{const o=await capi('/cx/api/batch');btDraw(o);clearTimeout(BT.t);if(o.running)BT.t=setTimeout(btPoll,4000)}catch(e){}}
async function btStart(b){const v=id=>!!($('#'+id)&&$('#'+id).checked);const n=+$('#bt_n').value;
  if(!confirm(`${n} ویدیو پشت هم ساخته شود؟ (هر ویدیو حدود ${v('bt_flow')?'۳۰':'۵'} تا ${v('bt_flow')?'۶۰':'۱۵'} دقیقه)`))return;b.disabled=true;
  const o=await capi('/cx/api/batch/start',{n,cat:$('#wr_cat').value,format:($('#wr_format')||{}).value||'',...tierOpts('#wr_tier',1),flow:v('bt_flow'),per2:v('bt_per2'),voice:v('bt_voice'),factjury:v('bt_jury'),upload:v('bt_up'),qc:true});
  b.disabled=false;if(o.error)return ctoast(o.error==='BUSY'?'یک ساخت شبانه در حال اجراست':aiErr(o.error));btDraw(o);btPoll();ctoast('🌙 شروع شد — می‌توانی برنامه را باز بگذاری و بروی')}
async function btResume(b){b.disabled=true;const o=await capi('/cx/api/batch/start',{resume:true});b.disabled=false;if(o.error)return ctoast(o.error==='BUSY'?'یک ساخت شبانه در حال اجراست':aiErr(o.error));btDraw(o);btPoll();ctoast('▶️ ادامه از جایی که مانده بود')}
async function btStop(b){b.disabled=true;await capi('/cx/api/batch/stop',{});ctoast('بعد از همین مرحله می‌ایستد');btPoll()}
async function btOpen(id){cgo('script');if($('#scres').style.display==='none')scMode('lab');const l=await capi('/cx/api/scripts');SC.hist=l;const i=l.findIndex(p=>p.id===id);if(i<0)return ctoast('پیدا نشد');scOpen(i);setTimeout(()=>{const d=$('#ed_det');if(d)d.scrollIntoView({behavior:'smooth',block:'start'})},900)}
async function wrJury(b){const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span> داورها در حال بررسی… (تا ۲ دقیقه)';
  try{const o=await capi('/cx/api/write/jury',{id:SC.cur.id});if(o.error)throw o.error;SC.cur.result=o.result;SC._juryOpen=1;scDraw();ctoast('🗳 داوری تمام شد')}
  catch(e){ctoast('نشد: '+(e==='NO_JUDGES'?'هیچ کلیدی نیست (Gemini یا NVIDIA)':aiErr(e)))}b.disabled=false;b.innerHTML=old}

/* ---------- v8: 🤖 Flow robot (storyboard images) ---------- */
const FB={t:null,last:null};
const FBS={queued:['⏳','صف'],typing:['⌨️','در حال نوشتن'],waiting:['🎨','در حال ساخت'],review:['🔎','در حال بررسی'],done:['✅','ساخته شد'],error:['⚠️','خطا'],manual:['🎬','دستی در Flow'],failed:['🔁','دوباره']};
const FBST={idle:'آماده',starting:'در حال آماده‌سازی',need_login:'منتظر ورود تو',teach:'منتظر یک کلیک تو',running:'در حال ساخت',paused:'متوقف موقت',done:'تمام شد',stopped:'متوقف شد',error:'خطا'};
async function fbOpen(){await fbPoll(true);$('#fbbox').scrollIntoView({behavior:'smooth',block:'center'})}
function fbShareN(r){return (r.shots||[]).filter(x=>x&&x.separate&&x.bg_from&&x.bg_crop).length}
function fbEnvs(r){return (r.environments||[]).filter(e=>e&&e.sheet_prompt).map((e,k)=>({...e,label:/^E\d{1,2}$/.test(String(e.id||''))?String(e.id):'E'+(k+1),raw:String(e.id||'')}))}
function fbPrompts(){const r=SC.cur.result,S2=r.shots||[],out=[],ck=(id,d)=>{const e=$('#'+id);return e?e.checked:d};
  const cs=ck('fb_cs',true)&&!!r.character_sheet_prompt,E=ck('fb_env',true)?fbEnvs(r):[],useRef=ck('fb_ref',true);
  if(cs)out.push({n:0,label:'00',kind:'ref',name:'character',prompt:r.character_sheet_prompt});
  E.forEach(e=>out.push({n:0,label:e.label,kind:'ref',name:e.name||e.label,prompt:e.sheet_prompt}));
  S2.forEach(x=>{if(!x.image_prompt||x.speaker==='lumo'||x.lumo_slot||/^[\s*_>#\-"']*\(?\s*lumo\b\s*(\([^)\n]{0,30}\)|,\s*[a-z ]{0,20})?\s*\)?\s*[*_]*\s*:/i.test(x.line||''))return;/* 1.0.3: Lumo is an overlay, never an image */const refs=[];if(useRef){if(cs&&x.uses_character!==false)refs.push('00');const ev=String(x.env||'').trim().split(/[\s(]/)[0],m=E.find(e=>e.raw===ev||e.label===ev);if(m)refs.push(m.label)}
    const it={n:x.n,label:String(x.n).padStart(2,'0'),prompt:x.image_prompt,refs,video:x.video_prompt||'',key:fbKeyShot(x,S2)};
    /* 1.5: the place alone + the character alone on a chroma screen (python twin: engine.sb_prompts) */
    if(x.uses_character===false&&x.bg_image_prompt){it.prompt=x.bg_image_prompt;it.role='plate'}
    if(x.separate&&x.bg_image_prompt&&x.char_image_prompt){it.prompt=x.bg_image_prompt;it.refs=refs.filter(r=>r!=='00');it.char=x.char_image_prompt;it.sep=1;if(x.dir){const d={...x.dir};delete d.why;it.dir=d}if(x.bg_from&&x.bg_crop&&ck('fb_share',true)){it.bg_from=String(x.bg_from);it.crop=x.bg_crop}/* 1.5.10: cut from the place's master plate */}
    out.push(it)});return out}
/* 1.4.5: a KEY shot (its place gets a background loop): marked by the storyboard, or the hook / the last shot / a payoff beat */
function fbKeyShot(x,S2){if(x.key_shot===true)return true;if(x.key_shot===false)return false;const ok=S2.filter(z=>z.image_prompt);if(ok.length&&(x===ok[0]||x===ok[ok.length-1]))return true;
  return /قلاب|هوک|اوج|پانچ|کلیدی|غافلگیر|افشا|نتیجه|hook|climax|punch|payoff|reveal|twist/i.test(String(x.purpose_fa||'')+' '+String(x.shot_type||''))}
async function fbPick(jid,label,f){const o=await capi('/cx/api/flow/pick',{job:jid,label,f});if(o.error)return ctoast('نشد');fbDraw(o,true);ctoast('⭐ انتخاب شد — همین عکس مرجع شات‌ها و عکس تدوین اولیه می‌شود')}
/* 🍌 Gemini app engine (inside the existing robot box) */
function fbEngSel(e){return `<label class="f">🖼 موتور ساخت عکس<select id="fb_eng" onchange="fbGemSet({img_engine:this.value})"><option value="gapgpt" ${e==='gapgpt'?'selected':''}>🟣 GapGPT (بدون VPN، با حساب خودت)</option><option value="auto" ${e==='auto'?'selected':''}>خودکار: اول Flow، شات‌های ناموفق با 🍌 اپ Gemini</option><option value="flow" ${e==='flow'?'selected':''}>فقط Google Flow</option><option value="gemini" ${e==='gemini'?'selected':''}>فقط 🍌 اپ Gemini</option></select></label>`}
/* 1.4.5: 🟣 GapGPT image engine settings */
function fbGapSetup(o){const g=o.gapimg||{},rv=g.review!==false,ms=g.models||[],rms=g.review_models||[];
  return `<div class="card" style="margin:10px 0 0;padding:12px;border-color:#a77bd6"><div class="grid g2" style="gap:10px">${fbEngSel('gapgpt')}
   <label class="f">🟣 مدل تصویر GapGPT<select id="fb_gimodel" onchange="if(this.value==='__x'){const n=prompt('نام دقیق مدل، همان‌طور که روی کارت «لیست مدل‌ها › تولید تصویر» نوشته شده:',g_model0());if(n&&n.trim())fbGemSet({gapimg_model:n.trim()});else fbPoll(true)}else fbGemSet({gapimg_model:this.value})">${(ms.includes(g.model)?ms:[g.model,...ms]).map(m=>`<option ${m===g.model?'selected':''}>${cesc(m)}</option>`).join('')}<option value="__x">✏️ مدل دیگر…</option></select></label>
   <label class="chk"><input type="checkbox" id="fb_girev" ${rv?'checked':''} onchange="fbGemSet({gapimg_review:this.checked})"> <span>🔎 بررسی هر عکس و ساخت دوباره‌ی عکس بد <span class="muted small">(حداکثر ${g.redo_max==null?1:g.redo_max} بار؛ بهترین نسخه انتخاب می‌شود)</span></span></label>
   ${rv?`<label class="f">مدل بررسی‌کننده<select id="fb_girm" onchange="fbGemSet({gapimg_review_model:this.value})">${rms.map(m=>`<option ${m===g.review_model?'selected':''}>${cesc(m)}</option>`).join('')}</select></label>`:''}</div>
   <div class="muted small" style="line-height:1.9;margin-top:6px">ربات در همان Chrome ربات GapGPT (که برای نوشتن هم استفاده می‌شود) <b>یکی‌یکی</b> پرامپت می‌فرستد. برداشت خود GapGPT از پرامپت را پاک می‌کند و <b>پرامپت اصلی</b> را دوباره می‌گذارد (با <span class="ltr">--ar</span> درست)، برگه‌های مرجع را در «تصاویر مرجع» می‌گذارد، «تولید تصویر» را می‌زند و عکس را با <b>بیشترین کیفیت</b> (از دکمه‌ی دانلود خود سایت) برمی‌دارد. ویدیوها را خودت در Flow می‌سازی (فهرست 🎬 پایین).
   ${g.logged?'<span class="badge b-ok">ورود GapGPT انجام شده ✅</span>':`<br><b style="color:var(--orange,#f2a33a)">⚠️ هنوز وارد GapGPT نشده‌ای.</b> <button class="btn sec" onclick="fbGapLogin(this)">🔑 ورود به GapGPT در Chrome ربات</button>`}
   <details style="margin-top:4px"><summary style="cursor:pointer">بیشتر</summary><label class="chk"><input type="checkbox" ${g.keep_chats?'checked':''} onchange="fbGemSet({gapimg_keep_chats:this.checked})"> <span>گفت‌وگوهای ساخت عکس در تاریخچه‌ی GapGPT بمانند <span class="muted small">(بدون تیک: ربات بعد از هر عکس پاکشان می‌کند)</span></span></label></details></div></div>`}
function g_model0(){return ((FB.last||{}).gapimg||{}).model||''}
async function fbGapLogin(b){b.disabled=true;const o=await capi('/cx/api/gap/login',{});b.disabled=false;ctoast(o&&o.ok===false?'نشد: '+(o.msg_fa||o.err||''):'پنجره‌ی Chrome ربات باز شد؛ با شماره و کد پیامکی وارد GapGPT شو')}
function fbGemSetup(o){const g=o.gem||{},e=g.engine||'auto',noUrl=!g.url;if(e==='gapgpt')return fbGapSetup(o);
  return `<div class="card" style="margin:10px 0 0;padding:12px;border-color:${e!=='flow'?'#ffc35c':'var(--line)'}"><div class="grid g2" style="gap:10px">
   ${fbEngSel(e)}
   <label class="f">🍌 تب‌های هم‌زمان اپ Gemini<select id="fb_gtabs" onchange="fbGemSet({gem_tabs:+this.value})">${Array.from({length:20},(_,i)=>i+1).map(n=>`<option ${n===(g.tabs||3)?'selected':''}>${n}</option>`).join('')}</select></label>
   <label class="chk" style="align-self:end"><input type="checkbox" ${g.consist!==false?'checked':''} onchange="fbGemSet({gem_consist:this.checked})"> <span>🧬 هر شات با برگه‌ی شخصیت مقایسه شود <span class="muted small">(اگر شبیه نبود یک بار دوباره ساخته می‌شود)</span></span></label>
   <label class="chk" style="align-self:end"><input type="checkbox" ${g.auto_cont!==false?'checked':''} onchange="fbGemSet({gem_auto_continue:this.checked})"> <span>⏩ «ادامه» خودکار <span class="muted small">(هر ${Math.round((g.auto_cont_s||90)/6)/10} دقیقه، حداکثر ${g.auto_cont_max||20} بار پشت سر هم${g.auto_cont_n?` · تا الان ${g.auto_cont_n} بار`:''})</span></span></label>
   <label class="f">📧 حساب گوگل برای اپ <span class="muted small">(فقط اگر در Chrome ربات چند حساب داری؛ خالی = اولین حساب)</span><input class="ltr" placeholder="you@gmail.com" value="${cesc(g.account||'')}" onchange="fbGemSet({gem_account:this.value.trim()})"></label>
   <label class="f" style="grid-column:1/-1">🍌 لینک اپ Gemini خودت <span class="muted small">(لینک share اپی که در Gemini ساختی)</span><input id="fb_gurl" class="ltr" style="width:100%;box-sizing:border-box;margin-top:4px" placeholder="https://gemini.google.com/share/…" value="${cesc(g.url||'')}" onchange="fbGemSet({gem_url:this.value.trim()})"></label></div>
   <div class="muted small" style="line-height:1.9;margin-top:6px">${noUrl&&e!=='flow'?'<b style="color:var(--orange,#f2a33a)">⚠️ اول لینک اپ را بگذار؛ بدون لینک فقط Flow کار می‌کند.</b><br>':''}ربات اپ را در همان Chrome ربات باز می‌کند و <b>پرامپت دقیق استوری‌بورد + همه‌ی برگه‌های مرجع</b> را مستقیم با نسبت ${'<span class="ltr">9:16</span>'} می‌فرستد (بدون بازنویسی «کارگردان هنری» اپ). اگر نشد، مثل خودت دکمه‌های اپ را می‌زند: نسبت در «استودیو»، عکس مرجع، پرامپت و «آغاز رندرینگ». هر درخواست عکس خودش را برمی‌گرداند، پس گم شدن عکس در گالری پیش نمی‌آید.${g.model?` <span class="badge b-ok ltr">آخرین مدل موفق: ${cesc(g.model)}</span>`:''}
   <details style="margin-top:4px"><summary style="cursor:pointer">روش کار با اپ</summary><select id="fb_gmode" onchange="fbGemSet({gem_mode:this.value})" style="margin-top:6px"><option value="both" ${(g.mode||'both')==='both'?'selected':''}>اول ارسال مستقیم، اگر نشد دکمه‌های اپ (پیشنهادی)</option><option value="direct" ${g.mode==='direct'?'selected':''}>فقط ارسال مستقیم</option><option value="ui" ${g.mode==='ui'?'selected':''}>فقط دکمه‌های اپ</option></select></details></div></div>`}
function fbUpRow(o){const u=o.up||{};
  return `<label class="chk"><input type="checkbox" ${u.on!==false?'checked':''} onchange="fbGemSet({up_on:this.checked})"> <span>⬆️ هر عکس (پس‌زمینه و شخصیت) خودکار روی همین سیستم ${(u.long||3840)>=3840?'4K':'۲K'} شود <span class="muted small">(Real-ESRGAN روی کارت گرافیک؛ بار اول خودش نصب می‌شود؛ اصل عکس در پوشه‌ی _orig می‌ماند)${u.left?` · ${u.left} عکس در صف`:''}${u.err?` · ⚠️ ${u.err==='NO_UPSCALER'?'بزرگ‌نما هنوز نصب نشده (اینترنت؟)؛ دفعه‌ی بعد خودش دوباره امتحان می‌کند':cesc(u.err)}`:''}</span></span></label>
   <label class="f">⬆️ مدل و اندازه<span class="row" style="gap:6px"><select onchange="fbGemSet({up_model:this.value})"><option value="high-fidelity-4x" ${(u.model||'high-fidelity-4x')==='high-fidelity-4x'?'selected':''}>High Fidelity (برای عکس‌های هوش مصنوعی)</option><option value="realesrgan-x4plus" ${u.model==='realesrgan-x4plus'?'selected':''}>Real-ESRGAN x4plus (عکس واقعی)</option></select>
   <select onchange="fbGemSet({up_long:+this.value})"><option value="3840" ${(u.long||3840)===3840?'selected':''}>4K · ۲۱۶۰×۳۸۴۰</option><option value="2560" ${u.long===2560?'selected':''}>2K · ۱۴۴۰×۲۵۶۰</option><option value="2048" ${u.long===2048?'selected':''}>۱۱۵۲×۲۰۴۸</option></select></span></label>`}
async function fbGemSet(o){const r=await capi('/cx/api/flow/gem',o);if(r.error)return ctoast(r.error==='BAD_URL'?'لینک باید لینک گوگل/Gemini باشد (https://gemini.google.com/…)':r.error);ctoast('💾 ذخیره شد');FB.last=r;fbDraw(r,true)}
async function fbStart(b){const pr=fbPrompts();if(!pr.length)return ctoast('پرامپتی نیست');b.disabled=true;
  const o=await capi('/cx/api/flow/start',{bg_share:!($('#fb_share')&&!$('#fb_share').checked),title:SC.cur.result.title_fa||'storyboard',source_id:SC.cur.id,prompts:pr,tabs:+$('#fb_tabs').value,per:+$('#fb_per').value,aspect:$('#fb_asp').value,pick_pause:!!($('#fb_pick')&&$('#fb_pick').value==='manual'),pick_auto:!!($('#fb_pick')&&$('#fb_pick').value==='auto'),reuse:!($('#fb_reuse')&&!$('#fb_reuse').checked),engine:$('#fb_eng')?$('#fb_eng').value:undefined});
  b.disabled=false;if(o.error)return ctoast(o.error==='BUSY'?'ربات مشغول کار قبلی است':'نشد: '+o.error);fbDraw(o);fbLoop()}
async function fbChrome(b){b.disabled=true;const o=await capi('/cx/api/flow/chrome',{});b.disabled=false;
  ctoast(o.ok?(o.already?'Chrome ربات از قبل باز است':'Chrome ربات باز شد. وارد حساب گوگل شو.'):(o.error==='CHROME_NOT_FOUND'?'Chrome پیدا نشد':'نشد: '+o.error));fbPoll()}
async function fbAct(a,eng){const o=await capi('/cx/api/flow/'+a,a==='retry'?{job:(FB.last&&FB.last.job||{}).id,engine:eng}:{});if(o.error)return ctoast(o.error);fbDraw(o);fbLoop()}
function fbLoop(){clearTimeout(FB.t);FB.t=setTimeout(async()=>{if(!$('#fbbox'))return;await fbPoll();if(FB.last&&FB.last.running)fbLoop()},2000)}
async function fbPoll(force){try{const o=await capi('/cx/api/flow/state');fbDraw(o,force);if(o.running)fbLoop()}catch(e){}}
function fbDraw(o,force){const box=$('#fbbox');if(!box)return;FB.last=o;const j=o.job,run=o.running,st=o.status||'idle';
  if(!run&&!force&&!box.innerHTML)return;
  const setup=`<div class="grid g2" style="gap:10px;margin-top:6px">
     <label class="f">تعداد تب هم‌زمان<select id="fb_tabs"><option>1</option><option selected>2</option><option>3</option><option>4</option></select></label>
     <label class="f">عکس برای هر شات<select id="fb_per"><option value="1" selected>۱</option><option value="2">۲ (اولی پیش‌فرض است؛ هر وقت خواستی عوضش کن)</option></select></label>
     <label class="f">نسبت<select id="fb_asp"><option selected>9:16</option><option>16:9</option></select></label>
     <label class="chk" style="align-self:end"><input type="checkbox" id="fb_cs" checked onchange="fbCount()"> <span>برگه‌ی شخصیت هم ساخته شود (شات ۰۰)</span></label>
     ${fbEnvs(SC.cur.result).length?`<label class="chk"><input type="checkbox" id="fb_env" checked onchange="fbCount()"> <span>🌄 برگه‌ی محیط‌ها هم ساخته شود (${fbEnvs(SC.cur.result).length} مکان)</span></label>`:''}${fbShareN(SC.cur.result)?`<label class="chk" title="هر محیط یک پس‌زمینه‌ی اصلی می‌گیرد؛ شات‌های نزدیک‌ترِ همان محیط از روی آن بریده و زوم می‌شوند (نزدیک‌ها کمی محو، مثل لنز واقعی). فقط زاویه‌ی خیلی متفاوت (از بالا / از پایین / از بالای سر / از کف) پس‌زمینه‌ی تازه می‌گیرد."><input type="checkbox" id="fb_share" checked onchange="fbCount()"> <span>🖼️ یک پس‌زمینه برای هر محیط (${fbShareN(SC.cur.result)} پس‌زمینه ساخته نمی‌شود، از اصلی بریده می‌شود)</span></label>`:''}
     <label class="chk"><input type="checkbox" id="fb_ref" checked onchange="fbCount()"> <span>🔗 برگه‌ها به‌عنوان «عکس مرجع» به هر شات وصل شوند <span class="muted small">(شخصیت و مکان در همه‌ی شات‌ها یکی می‌ماند)</span></span></label>
     <label class="f">⭐ انتخاب برگه‌ی مرجع<select id="fb_pick"><option value="auto" selected>خودکار: ۲ برگه، هوش مصنوعی بهترین را برمی‌دارد (فقط 🍌 Gemini)</option><option value="off">بدون انتخاب: ۱ برگه</option><option value="manual">دستی: ۲ برگه، صبر کن تا خودم انتخاب کنم</option></select></label>
     ${fbUpRow(o)}
     <label class="chk"><input type="checkbox" id="fb_reuse" checked> <span>♻️ عکس‌های آماده‌ی قبلی دوباره ساخته نشوند <span class="muted small">(شاتی که با همین پرامپت و همین برگه‌ها قبلاً ساخته شده، کپی می‌شود؛ فقط شات‌های تازه یا عوض‌شده ساخته می‌شوند)</span></span></label></div>
    ${fbGemSetup(o)}
    <div class="row" style="margin-top:10px">${(o.gem||{}).engine==='gapgpt'?'':`<button class="btn sec" onclick="fbChrome(this)">🌐 باز کردن Chrome ربات ${o.chrome&&o.chrome.alive?'(باز است ✅)':''}</button>`}<button class="btn hot" id="fb_go" onclick="fbStart(this)">▶️ شروع ساخت ${fbPrompts().length} عکس</button></div><div class="muted small" id="fb_cnt" style="margin-top:4px">${fbCountTxt()}</div>`;
  const info=`<div class="muted small" style="line-height:2;margin-top:6px">۱) بار اول «🌐 باز کردن Chrome ربات» را بزن و در آن پنجره وارد حساب گوگل شو. ترجیحاً یک حساب جدا، چون خودکار کردن Flow ممکن است با قوانین گوگل جور نباشد. ورود در همان پروفایل جدا می‌ماند و رمزت را ربات نمی‌بیند.<br>۲) ربات پروژه می‌سازد، روی حالت <b>Image</b> می‌گذارد، پرامپت‌ها را تایپ می‌کند و عکس‌ها را در <span class="ltr">library/in_house/flow</span> ذخیره می‌کند. همه‌چیز را در Chrome می‌بینی.<br>۳) اول برگه‌ی شخصیت و برگه‌ی هر مکان ساخته می‌شود؛ بعد ربات برای هر شات با دکمه‌ی «+» همان برگه‌ها را به‌عنوان عکس مرجع (Ingredient) آپلود می‌کند تا شخصیت و مکان یکی بماند. تأیید «حق استفاده»ی آپلود را هم ربات خودش می‌زند. در پنجره‌ی جدید انتخاب عکس، ربات عکس مرجع را با اسمش پیدا و انتخاب می‌کند، بعد «Add to prompt» را می‌زند. اگر Flow شلوغ باشد یا خطا بدهد، ربات صبر می‌کند، صفحه را تازه می‌کند و خودش دوباره امتحان می‌کند. اگر Flow گفت «Try again» ولی عکس را بعداً ساخت، ربات از روی متن پرامپت می‌فهمد مال کدام شات است و همان را برمی‌دارد.<br>۴) فقط عکس: درخواست‌های ساخت ویدیو در تب‌های ربات مسدود می‌شوند. اگر Flow ظاهرش را عوض کرده باشد، ربات اول خودش دکمه را از روی چیدمان صفحه پیدا می‌کند؛ فقط اگر واقعاً نتوانست، یک نوار نارنجی نشان می‌دهد تا یک بار خودت کلیک کنی، بعد یادش می‌ماند.</div>`;
  let live='';
  if(j){const it=(j.items||[]).filter(x=>x.status!=='manual'),dn=it.filter(x=>x.status==='done').length,er=it.filter(x=>x.status==='error'||x.status==='failed').length;
    const shots=it.filter(item=>!item.kind||item.kind==='shot').length,refs=it.filter(item=>item.kind==='ref').length;
    const extra=it.length-shots-refs;
    const col={error:'var(--red)',need_login:'var(--orange,#f2a33a)',teach:'var(--orange,#f2a33a)',paused:'var(--orange,#f2a33a)',done:'var(--green)'}[st]||'var(--teal)';
    live=`<div class="note" style="border-color:${col};margin-top:10px"><b style="color:${col}">${run?'<span class="spin"></span> ':''}${FBST[st]||st}</b> · ${cesc(j.title)} · ${fmtN(dn)} از ${fmtN(it.length)} کار · ${fmtN(shots)} شات${refs?` + ${fmtN(refs)} مرجع`:''}${extra?` + ${fmtN(extra)} کار تکمیلی`:''}${er?` · ${er} خطا`:''}<div class="small" style="margin-top:4px">${cesc(o.msg_fa||'')}</div>
      <div class="row" style="margin-top:8px">${['need_login','paused','teach'].includes(st)?`<button class="btn hot" onclick="fbAct('continue')">▶️ ادامه</button>`:''}${run?`<button class="btn sec" onclick="fbAct('stop')">⏹ توقف</button>`:''}${!run&&er?`<button class="btn sec" onclick="fbAct('retry')">🔁 دوباره برای خطاها</button>${(o.gem||{}).url?`<button class="btn hot" onclick="fbAct('retry','gemini')">🍌 ساخت خطاها با اپ Gemini</button>`:''}${(o.gem||{}).engine!=='gapgpt'?`<button class="btn hot" onclick="fbAct('retry','gapgpt')">🟣 ساخت خطاها با GapGPT</button>`:''}${(o.gem||{}).engine==='gapgpt'?`<button class="btn sec" onclick="fbAct('retry','flow')" title="وقتی VPN برگشت">🌐 ساخت خطاها با Flow</button>`:''}`:''}${fbQcBar(o,j,run,dn)}</div></div>${fbXCard(o,j)}${fbVidCard(o,j)}
     <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-top:10px">${it.map(x=>{const s=FBS[x.status]||['•',x.status],ttl=x.kind==='ref'?(x.label==='00'?'🧍 برگه‌ی شخصیت':'🌄 محیط '+cesc(x.label)+(x.name?' · '+cesc(x.name):'')):x.kind==='green'?'🟩 پرده‌ی '+cesc(x.screen||'green')+' '+cesc(x.label):x.kind==='loop'?'🌊 لوپ '+cesc(x.label):'شات '+cesc(x.label),JL=cesc(JSON.stringify(j.id))+','+cesc(JSON.stringify(x.label));return `<div class="card" style="padding:8px;margin:0${x.kind==='ref'?';border-color:var(--teal)':''}" ondragover="fbDOv(event,this)" ondragleave="this.classList.remove('fbdrop')" ondrop='fbDrop(event,${JL})'><div class="small"><b>${ttl}</b> <span class="badge ${x.status==='done'?'b-ok':x.status==='error'?'b-bad':''}">${s[0]} ${s[1]}</span>${x.tab?` <span class="muted small">تب ${x.tab}</span>`:''}${x.status==='waiting'&&x.progress!=null?` <span class="badge" title="Flow هنوز در حال ساخت است؛ ربات صبر می‌کند و صفحه را تازه نمی‌کند">⏳ ${x.progress>=0?x.progress+'٪':'در حال ساخت'}</span>`:''}${x.found_again?` <span class="badge b-ok" title="عکس تلاش قبلی در پروژه پیدا شد؛ دوباره ارسال نشد">🔎 پیدا شد</span>`:''}${x.manual?` <span class="badge" title="با کشیدن و رها کردن اضافه شد">📥 دستی</span>`:''}${x.engine==='gapgpt'&&x.status==='done'?` <span class="badge" title="${cesc(x.gap_model||'GapGPT')}">🟣</span>`:''}${x.engine==='gemini'?` <span class="badge" title="${cesc(x.gem_model||'')}${x.flow_err?' · Flow: '+cesc(x.flow_err):''}" style="background:#ffc35c33">🍌 Gemini</span>`:''}${x.shared_from?` <span class="badge" title="پس‌زمینه‌ی مشترک: از پس‌زمینه‌ی شات ${cesc(x.shared_from)} بریده و زوم شد (دوباره ساخته نشد)" style="background:#2b8a6222">🖼️ از شات ${cesc(x.shared_from)}</span>`:x.bg_from&&x.status!=='done'?` <span class="badge" title="وقتی پس‌زمینه‌ی شات ${cesc(x.bg_from)} ساخته شد، از روی آن بریده می‌شود">🖼️ منتظر شات ${cesc(x.bg_from)}</span>`:''}${x.reused_from?` <span class="badge" title="از دفعه‌ی قبل (${cesc(x.reused_from)}) کپی شد؛ دوباره ساخته نشد">♻️ از قبل</span>`:x.recovered?` <span class="badge" title="قبل از بسته شدن برنامه ذخیره شده بود">♻️ نجات</span>`:''}</div>
       ${(x.refs||[]).length?`<div class="small" style="margin-top:3px">🔗 مرجع: ${x.refs.map(r=>`<span class="badge ${(x.ref_used||[]).includes(r)?'b-ok':''}">${r==='00'?'🧍':'🌄'} ${cesc(r)}</span>`).join(' ')}</div>`:''}${x.ref_err?`<div class="small" style="color:var(--orange,#f2a33a)">⚠️ ${cesc(x.ref_err)}</div>`:''}
       ${(x.files||[]).map((f,k)=>{const u=`/cx/api/flow/file?job=${j.id}&f=${encodeURIComponent(f)}`,on=x.files.length>1&&(x.pick===f||(!x.pick&&k===0));if(/\.(mp4|webm)$/i.test(f))return `<div style="position:relative"><video src="${u}" muted loop autoplay playsinline style="width:100%;border-radius:10px;margin-top:6px;aspect-ratio:${j.aspect==='16:9'?'16/9':'9/16'};object-fit:cover"></video></div>`;return `<div style="position:relative"><img src="${u}" title="کلیک = ⭐ انتخاب همین عکس" onclick='fbPick(${cesc(JSON.stringify(j.id))},${cesc(JSON.stringify(x.label))},${cesc(JSON.stringify(f))})' style="cursor:pointer;width:100%;border-radius:10px;margin-top:6px;aspect-ratio:${j.aspect==='16:9'?'16/9':'9/16'};object-fit:cover;${on?'outline:3px solid #ffc35c;outline-offset:-3px':''}">${on?'<span style="position:absolute;top:10px;right:6px">⭐</span>':''}${fbQcScore(x,f)}<a href="${u}" target="_blank" style="position:absolute;bottom:6px;left:6px;font-size:12px;background:rgba(0,0,0,.55);color:#fff;border-radius:8px;padding:0 6px;text-decoration:none">↗</a></div>`}).join('')}
       ${fbQcItem(x)}${x.rescued?`<div class="muted small" style="margin-top:4px" title="Flow اول گفت «Try again» ولی عکس را بعداً ساخت؛ ربات از روی متن پرامپت پیدایش کرد">🛟 دیر رسید؛ ربات خودش پیدایش کرد</div>`:''}${x.err?`<div class="small" style="color:var(--red);margin-top:4px">${cesc(x.err)}</div>`:''}${x.status!=='done'&&!(run&&x.status==='queued')?`<div class="fbdz" onclick='fbManPick(${JL})' title="اگر Flow این را ساخته ولی ربات نفهمیده: عکس را از Chrome ربات (یا فایل دانلودشده) بکش و همین‌جا رها کن">📥 ربات ندید؟ ${x.kind==='loop'?'ویدیو':'عکس'} را از Flow بکش و اینجا رها کن <span class="muted">(یا کلیک)</span></div>`:x.status==='done'?`<div class="fbdz mini" onclick='fbManPick(${JL})' title="یک عکس دیگر برای همین مورد اضافه کن (کشیدن و رها کردن هم کار می‌کند)">📥 افزودن دستی</div>`:''}<div class="muted small ltr" style="margin-top:4px;max-height:3.2em;overflow:hidden" title="${cesc(x.prompt)}">${cesc(x.prompt.slice(0,90))}</div></div>`}).join('')}</div>
     <details style="margin-top:8px"><summary class="muted small" style="cursor:pointer">گزارش ربات</summary><pre class="code" style="max-height:200px">${cesc((o.log||[]).join('\n'))}</pre><button class="btn sec" onclick="capi('/cx/api/flow/reset_selectors',{}).then(()=>ctoast('یادگرفته‌ها پاک شد'))">↺ پاک کردن چیزهایی که ربات یاد گرفته</button></details>
     <div class="row" style="gap:6px;margin-top:8px;flex-wrap:wrap"><button class="btn sec" id="fbXray" onclick="fbXray(false)" title="ربات صفحه‌ی Flow را در Chrome خودش نگاه می‌کند (فقط باز و بسته می‌کند، چیزی نمی‌فرستد و پاک نمی‌کند) و ساختار واقعی آن را ذخیره می‌کند">🩻 ضبط ساختار Flow</button>
     <button class="btn sec" onclick="fbXray(true)" title="هر جا ربات گیر کرده، خودکار عکس و ساختار صفحه را نگه داشته؛ این دکمه همه را در یک فایل zip می‌گذارد">📦 بسته‌ی عیب‌یابی Flow</button></div>`}
  const keep={};['fb_tabs','fb_per','fb_asp','fb_cs','fb_env','fb_share','fb_ref','fb_pick','fb_reuse','fb_gurl','fb_xroot','fb_xdir','fb_xnew','fb_xup'].forEach(id=>{const e=$('#'+id);if(e)keep[id]=e.type==='checkbox'?e.checked:e.value});
  box.innerHTML=`<div class="card" style="margin-top:10px"><h3 style="margin-top:0">🤖 ربات Flow <span class="sub">+ 🟣 GapGPT + 🍌 اپ Gemini · عکس‌های استوری‌بورد، خودکار</span></h3>${run?'':setup}${run||(o.gem||{}).engine==='gapgpt'?'':info}${live}</div>`;
  Object.entries(keep).forEach(([id,v])=>{const e=$('#'+id);if(e){if(e.type==='checkbox')e.checked=v;else e.value=v}});fbCount();
  if(j&&FB.wasRun&&!run&&$('#fb_xcard')&&!j.export){ctoast('📦 ساخت تمام شد. پوشه‌ی این ویدیو را انتخاب کن تا عکس‌های سبز، PNGهای بدون پس‌زمینه و لوپ‌ها آنجا بروند');setTimeout(()=>{const c=$('#fb_xcard');if(c)c.scrollIntoView({behavior:'smooth',block:'center'})},300)}
  FB.wasRun=!!run}
/* 1.4.2: 📥 drop the picture the robot missed (a file, or an image dragged straight out of the robot's Chrome) */
function fbDOv(e,el){e.preventDefault();try{e.dataTransfer.dropEffect='copy'}catch(_){}el.classList.add('fbdrop')}
async function fbDrop(e,jid,label){e.preventDefault();if(e.currentTarget)e.currentTarget.classList.remove('fbdrop');const dt=e.dataTransfer,f=dt.files&&dt.files[0];
  if(f)return fbManSend(jid,label,f);
  let u=(dt.getData('text/uri-list')||'').split(/\r?\n/).find(x=>x&&!x.startsWith('#'))||'';
  if(!u){const m=(dt.getData('text/html')||'').match(/<img[^>]+src="([^"]+)"/i);if(m)u=m[1].replace(/&amp;/g,'&')}
  if(!u)u=(dt.getData('text/plain')||'').trim();
  if(!u)return ctoast('فایلی نرسید');
  if(!/^https:/.test(u))return ctoast('این عکس لینک مستقیم ندارد؛ اول در Flow دانلودش کن، بعد فایل را اینجا بکش');
  ctoast('📥 گرفتن عکس از لینک…');fbManDone(await capi('/cx/api/flow/manual',{job:jid,label,url:u}))}
function fbManPick(jid,label){let i=$('#fb_man_in');if(!i){i=document.createElement('input');i.type='file';i.id='fb_man_in';i.accept='image/png,image/jpeg,image/webp,video/mp4,video/webm';i.style.display='none';document.body.appendChild(i);
  i.onchange=()=>{const f=i.files[0];if(f&&i._t)fbManSend(i._t[0],i._t[1],f);i.value=''}}i._t=[jid,label];i.click()}
function fbManSend(jid,label,f){if(f.size>60*1024*1024)return ctoast('فایل خیلی بزرگ است');const r=new FileReader();r.onload=async()=>fbManDone(await capi('/cx/api/flow/manual',{job:jid,label,name:f.name,data:r.result}));r.readAsDataURL(f)}
function fbManDone(o){if(o.error)return ctoast({BAD_FILE:'فقط عکس (PNG / JPG / WEBP)؛ برای لوپ، ویدیو MP4',WRONG_TYPE:'برای لوپ ویدیو بده، برای بقیه عکس',BAD_URL:'این لینک از Flow / گوگل نیست؛ فایل را دانلود کن و بکش',URL_FAIL:'لینک باز نشد؛ عکس را در Flow دانلود کن و فایل را بکش',NO_ITEM:'این مورد پیدا نشد',FULL:'جای عکس دیگری نیست',TOO_BIG:'فایل خیلی بزرگ است'}[o.error]||('نشد: '+o.error));
  ctoast('📥 اضافه شد: '+(o.added||''));fbDraw(o,true)}
/* 1.4.2: 📦 export for the video's folder: green images (2K when free), transparent PNGs, loops */
async function fbXray(zipOnly){
  const b=document.getElementById('fbXray'); if(b&&!zipOnly){b.disabled=true;b.textContent='🩻 در حال نگاه کردن به Flow…'}
  try{const r=await capi('/cx/api/flow/xray',zipOnly?{zip_only:true}:{});
    if(r.error){ctoast({BUSY:'ربات الان کار می‌کند؛ بعد از تمام شدن دوباره بزن',NO_CHROME:'اول Chrome ربات را باز کن و پروژه‌ی Flow را در آن باز کن'}[r.error]||('نشد: '+(r.detail||r.error)));return}
    const a=document.createElement('a');a.href='/cx/api/flow/xray_file?f='+encodeURIComponent(r.name);a.download=r.name;document.body.appendChild(a);a.click();a.remove();
    ctoast('📦 '+r.name+' ('+r.files+' فایل) دانلود شد؛ همین فایل را برای سازنده بفرست')}
  finally{if(b&&!zipOnly){b.disabled=false;b.textContent='🩻 ضبط ساختار Flow'}}}
/* 1.4.5: 🎬 videos are made by hand in Flow: one card per shot with the video prompt (copy) and its first / last frame (drag, copy, download) */
function fbVidPick(x){if(!x||!(x.files||[]).length)return '';const im=x.files.filter(f=>!/\.(mp4|webm)$/i.test(f));return x.pick&&im.includes(x.pick)?x.pick:(im[0]||'')}
function fbVidList(j){const it=j.items||[];
  return it.filter(x=>x.kind==='loop').map(x=>{const r=it.find(y=>y.label===(x.refs||[])[0])||{};return {label:x.label,title:'🌊 لوپ پس‌زمینه · '+(r.name||(x.refs||[])[0]||x.label),
    why:(x.key?'در شات کلیدی':'')+(x.uses?((x.key?' · ':'')+'در '+x.uses+' شات'):''),prompt:x.video||x.prompt||'',first:fbVidPick(r),done:x.status==='done'&&(x.files||[]).some(f=>/\.(mp4|webm)$/i.test(f))}})}
function fbVidImg(j,f,cap){if(!f)return `<div class="muted small" style="flex:1;max-width:60%;text-align:center;padding:30px 4px;border:1px dashed var(--line);border-radius:10px">${cap}<br>هنوز عکسی نیست</div>`;
  const u=`/cx/api/flow/file?job=${j.id}&f=${encodeURIComponent(f)}`,J=cesc(JSON.stringify(j.id)),F=cesc(JSON.stringify(f));
  return `<div style="flex:1;min-width:0;max-width:60%"><div class="muted small">${cap}</div><img src="${u}" draggable="true" ondragstart='fbVidDrag(event,${F},${J})' title="بکش و در Flow رها کن" style="width:100%;border-radius:10px;aspect-ratio:${j.aspect==='16:9'?'16/9':'9/16'};object-fit:cover;cursor:grab">
   <div class="row" style="gap:4px;margin-top:4px;flex-wrap:wrap"><button class="btn sec mini" onclick='fbVidCopyImg(${J},${F},this)' title="بعد در Flow کلیک کن و Ctrl+V بزن">📋 کپی عکس</button><a class="btn sec mini" href="${u}" download="${cesc(f)}">📥 دانلود</a><button class="btn sec mini" onclick='capi("/cx/api/flow/reveal",{job:${J},f:${F}})' title="نشان دادن فایل در پوشه">📂</button></div></div>`}
function fbVidCard(o,j){const L=fbVidList(j);if(!L.length)return '';FB.vids=L;const open=FB.vidOpen!=null?FB.vidOpen:(j.items||[]).some(x=>x.status==='manual');
  return `<details class="card" id="fb_vids" style="margin-top:10px;padding:12px;border-color:#a77bd6" ${open?'open':''} ontoggle="FB.vidOpen=this.open"><summary style="cursor:pointer"><b>🎬 لوپ‌های پس‌زمینه برای Flow (دستی)</b> <span class="muted small">· ${L.length} لوپ کوتاه ۵ تا ۸ ثانیه، فقط برای مکان‌هایی که در بیش از ۳ شات یا در یک شات کلیدی هستند · پرامپت را کپی کن و عکس مکان را به‌عنوان فریم اول و آخر در Flow بگذار</span></summary>
   <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;margin-top:10px">${L.map((v,k)=>`<div class="card" style="padding:10px;margin:0"><div class="small"><b>${cesc(v.title)}</b>${v.why?` <span class="muted">· ${cesc(v.why)}</span>`:''}${v.done?' <span class="badge b-ok">✅ ساخته شد</span>':''}</div>
    <div class="row" style="gap:8px;margin-top:6px;align-items:flex-start">${fbVidImg(j,v.first,'فریم اول و آخر (عکس مکان)')}</div>
    <textarea readonly class="ltr small" style="width:100%;box-sizing:border-box;margin-top:6px;height:5.5em">${cesc(v.prompt)}</textarea>
    <button class="btn hot mini" style="margin-top:4px" onclick="fbVidCopy(${k},this)">📋 کپی پرامپت لوپ</button></div>`).join('')}</div></details>`}
async function fbCopyTxt(t){try{await navigator.clipboard.writeText(t);return true}catch(e){const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();let ok=false;try{ok=document.execCommand('copy')}catch(_){}a.remove();return ok}}
async function fbVidCopy(k,b){const v=(FB.vids||[])[k];if(!v)return;const ok=await fbCopyTxt(v.prompt);ctoast(ok?'📋 پرامپت لوپ کپی شد؛ در Flow جای پرامپت Ctrl+V بزن':'کپی نشد؛ متن را خودت انتخاب کن');if(ok&&b){const o=b.innerHTML;b.innerHTML='✅ کپی شد';setTimeout(()=>b.innerHTML=o,1500)}}
async function fbVidCopyImg(jid,f,b){try{const r=await fetch(`/cx/api/flow/file?job=${jid}&f=${encodeURIComponent(f)}`);let bl=await r.blob();
    if(bl.type!=='image/png'){const im=await createImageBitmap(bl),c=document.createElement('canvas');c.width=im.width;c.height=im.height;c.getContext('2d').drawImage(im,0,0);bl=await new Promise(ok=>c.toBlob(ok,'image/png'))}
    await navigator.clipboard.write([new ClipboardItem({'image/png':bl})]);ctoast('📋 عکس کپی شد؛ در Flow کلیک کن و Ctrl+V بزن');if(b){const o=b.innerHTML;b.innerHTML='✅';setTimeout(()=>b.innerHTML=o,1500)}}
  catch(e){ctoast('کپی عکس نشد؛ با «📂» فایل را نشان می‌دهم تا بکشی');capi('/cx/api/flow/reveal',{job:jid,f})}}
function fbVidDrag(e,f,jid){try{const u=location.origin+`/cx/api/flow/file?job=${jid}&f=${encodeURIComponent(f)}`;e.dataTransfer.setData('DownloadURL','image/png:'+f+':'+u);e.dataTransfer.setData('text/uri-list',u);e.dataTransfer.effectAllowed='copy'}catch(_){}}
function fbXCard(o,j){if(o.running)return '';const it=j.items||[],G=it.filter(x=>x.kind==='green'&&x.status==='done').length,Lp=it.filter(x=>x.kind==='loop'&&x.status==='done').length;if(!G&&!Lp)return '';
  const ex=(o.export||{})[j.id]||{},done=j.export,root=o.export_root||'F:\\Projects\\Youtube\\Vids';if(FB.xroot===undefined&&!FB.xload)fbXDirs(root);
  const opts=(FB.xdirs||[]).map(d=>`<option value="${cesc(d)}">${cesc(d)}</option>`).join('');
  return `<div class="note" id="fb_xcard" style="margin-top:10px;border-color:${done?'var(--green)':'var(--orange,#f2a33a)'}"><b>📦 خروجی برای پوشه‌ی ویدیو</b> <span class="muted small">${G} عکس پرده‌سبز${Lp?` · ${Lp} لوپ ویدیو`:''}</span>
   ${done?`<div class="small" style="margin-top:4px">✅ خروجی گرفته شد: <span class="ltr">${cesc(done.dest)}</span> <span class="muted">(دوباره هم می‌شود)</span></div>`:`<div class="small" style="margin-top:4px">👈 این ویدیو در کدام پوشه است؟ یک پوشه‌ی موجود را انتخاب کن یا اسم پوشه‌ی تازه را بنویس.</div>`}
   <div class="grid g2" style="gap:8px;margin-top:8px">
    <label class="f">ریشه‌ی ویدیوها<input id="fb_xroot" class="ltr" value="${cesc(root)}" onchange="fbXDirs(this.value)"></label>
    <label class="f">پوشه‌ی موجود<select id="fb_xdir" onchange="if(this.value)$('#fb_xnew').value=''"><option value="">— انتخاب کن —</option>${opts}</select></label>
    <label class="f">یا اسم پوشه‌ی تازه<input id="fb_xnew" placeholder="${cesc(j.title||'')}" oninput="if(this.value)$('#fb_xdir').value=''"></label>
    <label class="chk" style="align-self:end"><input type="checkbox" id="fb_xup" ${o.export_upscale!==false?'checked':''}> <span>⬆️ نسخه‌ی 2K از Flow <span class="muted small">(برای عکس رایگان است؛ اگر روزی کردیت بخواهد، ربات چیزی خرج نمی‌کند و نسخه‌ی اصلی را برمی‌دارد)</span></span></label></div>
   <div class="row" style="margin-top:8px"><button class="btn hot" ${ex.running?'disabled':''} onclick='fbExport(${cesc(JSON.stringify(j.id))},this)'>${ex.running?'<span class="spin"></span> در حال خروجی…':'📦 خروجی بگیر'}</button></div>
   <div class="muted small" style="margin-top:4px">سبزها در <span class="ltr">green/</span>، بدون پس‌زمینه (PNG شفاف، پرده کامل حذف می‌شود) در <span class="ltr">transparent/</span>، لوپ‌ها در <span class="ltr">loops/</span>.</div>
   ${ex.msg||ex.error?`<div class="small" style="margin-top:4px;${ex.error?'color:var(--red)':''}">${cesc(ex.error||ex.msg)}${ex.running&&ex.n?` (${ex.done}/${ex.n})`:''}</div>`:''}${ex.up_err?`<div class="small" style="color:var(--orange,#f2a33a)">⚠️ ${cesc(ex.up_err)}</div>`:''}</div>`}
async function fbXDirs(root){FB.xload=true;try{const o=await capi('/cx/api/flow/export_dirs?root='+encodeURIComponent(root||''));FB.xroot=root;FB.xdirs=o.dirs||[];const s=$('#fb_xdir');
  if(s){const v=s.value;s.innerHTML='<option value="">— انتخاب کن —</option>'+FB.xdirs.map(d=>`<option value="${cesc(d)}">${cesc(d)}</option>`).join('');s.value=v}
  if(!o.exists)ctoast('⚠️ این مسیر پیدا نشد: '+root+' — اگر اسم پوشه‌ی تازه بنویسی، ساخته می‌شود')}catch(e){}FB.xload=false}
async function fbExport(jid,b){const folder=(($('#fb_xnew')||{}).value||'').trim()||($('#fb_xdir')||{}).value;if(!folder)return ctoast('اسم پوشه‌ی ویدیو را بنویس یا یکی را انتخاب کن');b.disabled=true;
  const o=await capi('/cx/api/flow/export',{job:jid,folder,root:$('#fb_xroot').value.trim(),upscale:$('#fb_xup').checked});
  if(o.error){b.disabled=false;return ctoast({BAD_NAME:'اسم پوشه درست نیست',NOTHING:'چیزی برای خروجی نیست',BUSY:'ربات یا خروجی قبلی هنوز کار می‌کند',NO_JOB:'کار پیدا نشد'}[o.error]||o.error)}
  fbDraw(o,true);fbXLoop(jid)}
function fbXLoop(jid){clearTimeout(FB.xt);FB.xt=setTimeout(async()=>{if(!$('#fbbox'))return;const o=await capi('/cx/api/flow/state');fbDraw(o,true);const x=(o.export||{})[jid]||{};if(x.running)fbXLoop(jid);else ctoast(x.error?'📦 '+x.error:(x.msg||'📦 تمام شد'))},2000)}
function fbQcScore(x,f){const c=((x.qc||{}).cands||[]).find(c=>c.f===f);if(!c)return '';return `<span title="شباهت به برگه‌ها ${c.match}/10 · پرامپت ${c.prompt}/10 · تمیزی ${c.clean}/10" style="position:absolute;top:10px;left:6px;font-size:12px;font-weight:800;border-radius:8px;padding:0 6px;color:#fff;background:${c.score>=7?'#0d8b7a':c.score>=5?'#c98a1b':'#d23c3c'}">${c.score}</span>`}
function fbQcItem(x){const q=x.qc;if(!q)return '';if(q.error)return `<div class="muted small">🧐 ${cesc(q.error)}</div>`;const b=(q.cands||[]).find(c=>c.f===(x.pick||q.best))||(q.cands||[])[0];
  return `<div class="small" style="margin-top:4px">${q.redo?'<span class="badge b-bad">🔁 بهتر است دوباره ساخته شود</span>':'<span class="badge b-ok">🧐 قابل استفاده</span>'}${b&&b.issue_fa?`<div class="muted small">${cesc(b.issue_fa)}</div>`:''}</div>`}
function fbQcBar(o,j,run,dn){if(run||!dn)return '';const q=(o.qc||{})[j.id]||{},redo=(j.items||[]).filter(x=>(x.qc||{}).redo).map(x=>x.label);
  if(q.running)return `<span class="small"><span class="spin"></span> ${cesc(q.msg||'')}</span>`;
  return `<button class="btn sec" onclick="fbQC(${cesc(JSON.stringify(j.id))},this)" title="Gemini هر شات را با برگه‌ی شخصیت و مکان مقایسه می‌کند؛ اگر ۲ عکس داری بهترین را ⭐ می‌زند">🧐 ${(j.items||[]).some(x=>x.qc)?'دوباره چک کیفیت':'چک کیفیت عکس‌ها'}</button>${redo.length?`<button class="btn sec" onclick='fbRedo(${cesc(JSON.stringify(j.id))},${cesc(JSON.stringify(redo))})'>🔁 ساخت دوباره‌ی ${redo.length} شات ضعیف</button>`:''}${q.error?`<span class="small" style="color:var(--red)">${aiErr(q.error)}</span>`:q.msg?`<span class="muted small">${cesc(q.msg)}</span>`:''}`}
async function fbQC(jid,b){b.disabled=true;const o=await capi('/cx/api/flow/qc',{job:jid});if(o.error){b.disabled=false;return ctoast(o.error==='BUSY'?'در حال بررسی است':'نشد: '+o.error)}fbDraw(o,true);fbQcLoop(jid)}
function fbQcLoop(jid){clearTimeout(FB.qt);FB.qt=setTimeout(async()=>{if(!$('#fbbox'))return;const o=await capi('/cx/api/flow/state');fbDraw(o,true);if(((o.qc||{})[jid]||{}).running)fbQcLoop(jid);else{const q=(o.qc||{})[jid]||{};ctoast(q.error?'🧐 نشد: '+q.error:(q.msg||'🧐 تمام شد'));if(SC.cur&&typeof edPoll==='function')edPoll()}},2500)}
async function fbRedo(jid,labels){if(!confirm(`${labels.length} شات (${labels.join('، ')}) دوباره ساخته شود؟ عکس‌های قبلی می‌مانند.`))return;const o=await capi('/cx/api/flow/redo',{job:jid,labels});if(o.error)return ctoast(o.error==='BUSY'?'ربات مشغول است':'نشد: '+o.error);fbDraw(o,true);fbLoop()}
function fbCountTxt(){const P=fbPrompts(),R=P.filter(p=>p.kind==='ref').length,L=P.filter(p=>(p.refs||[]).length).length;const SH=P.filter(p=>p.bg_from).length;const CH=P.filter(p=>p.kind==='shot'&&p.char).length;return (R?`${R} برگه‌ی مرجع اول ساخته می‌شود، بعد ${P.length-R} شات${L?` (${L} شات با عکس مرجع)`:''}.`:'')+(SH?` 🖼️ ${SH} پس‌زمینه از پس‌زمینه‌ی اصلی همان محیط بریده می‌شود (ساخته نمی‌شود).`:'')+(CH?` 🟩 ${CH} شات با کاراکتر یک پرده‌ی تک‌رنگ هم می‌گیرد (برای جدا کردن کاراکتر)؛ اگر از سقف تصویر رد شود، پرده‌ی شات‌های آخر حذف می‌شود و کاراکتر با مدل جداکننده بریده می‌شود.`:'')}
function fbCount(){if($('#fb_go'))$('#fb_go').textContent='▶️ شروع ساخت '+fbPrompts().filter(p=>!p.bg_from).length+' عکس';if($('#fb_cnt'))$('#fb_cnt').textContent=fbCountTxt()+' · 🖼️ سقف کل تصاویر هر استوری‌بورد: ۲۰ (تنظیم در «لایه‌ها» › تنظیمات)'}


/* ---------- v9: 🎞 rough cut for Premiere (storyboard + voice) ---------- */
const ED={t:null,o:{tighten:1,loud:1,preview:1,sfx:1,cutout:0}};
async function edPoll(){const box=$('#edbox');if(!box||!SC.cur||SC.cur.kind!=='storyboard')return;try{if(!ED.vs||Date.now()-ED.vsAt>20000)await vsStat();const o=await capi('/cx/api/ep/state?id='+SC.cur.id);edDraw(o);clearTimeout(ED.t);if(o.running||(o.vs&&o.vs.running))ED.t=setTimeout(edPoll,1500)}catch(e){}}
/* v10: 🎙 VoiceStudio (VoxCPM2 inside VoiceStudio, local API on port 3900) */
async function vsStat(){try{ED.vs=await capi('/cx/api/vs/status');ED.vsAt=Date.now()}catch(e){ED.vs={online:false,voices:[]}}return ED.vs}
async function vsSet(k,v){ED.vs=await capi('/cx/api/vs/settings',{[k]:v});ED.vs=await vsStat();ctoast('💾 ذخیره شد');edPoll()}
async function vsGo(b,only,force){const X=(ED.vs||{}).vox||{};if(!X.engine){if(!ED.vs||!ED.vs.online)return ctoast(VSERR[X.why]||'موتور صدا آماده نیست؛ تنظیمات › صدای من');if(!ED.vs.narrator)return ctoast('اول پروفایل صدای راوی را انتخاب کن')}
  const bo={};for(const k in ED.o){const e=$('#ed_'+k);bo[k]=e?(e.checked?1:0):ED.o[k]}
  b.disabled=true;const r=await capi('/cx/api/vs/render',{id:SC.cur.id,opts:{then_build:!!($('#vs_then')?$('#vs_then').checked:1),build_opts:bo,only:only||[],force:!!force}});b.disabled=false;
  if(r.error)return ctoast(r.error==='BUSY'?'در حال ساخت است…':r.error);edDraw(r);clearTimeout(ED.t);ED.t=setTimeout(edPoll,1200)}
async function vsExport(id,chunks,title){const o=await capi('/cx/api/vs/export',id?{id,title}:{chunks,title});if(o.error)return ctoast(o.error);dlFile('voicestudio_'+(title||'episode').replace(/[^\w]+/g,'_').slice(0,40)+'.txt',o.text);ctoast('⬇️ متن آماده برای VoiceStudio')}
const VSERR={VS_OFFLINE:'VoiceStudio باز نیست',NO_VOICE_PROFILE:'پروفایل صدای راوی انتخاب نشده',STOPPED:'متوقف شد',NO_AUDIO:'صدایی ساخته نشد',NO_MY_VOICE:'صدای خودت هنوز ضبط نشده (تنظیمات › صدای من)',VOX_NOT_INSTALLED:'VoxCPM2 نصب نیست (تنظیمات › صدای من › نصب)',NO_TTS:'نه VoxCPM2 آماده است نه VoiceStudio باز (تنظیمات › صدای من)',VOX_TIMEOUT:'VoxCPM2 خیلی طول کشید (کارت گرافیک مشغول یا حافظه کم). چانک‌های تمام‌شده ذخیره شده‌اند؛ دوباره «ساخت صدا» را بزن تا از همان‌جا ادامه دهد',VOX_STUCK:'VoxCPM2 چند دقیقه هیچ علامتی نداد و دوباره راه‌اندازی شد. چانک‌های تمام‌شده ذخیره شده‌اند؛ دوباره بزن تا ادامه دهد',VOX_TAKE_FAILED:'VoxCPM2 برای یک چانک هیچ برداشت سالمی نساخت. چانک‌های قبلی ذخیره شده‌اند؛ لاگ را از تنظیمات › کپی لاگ بفرست',VOX_LOAD:'مدل VoxCPM2 بارگذاری نشد (دانلود ناقص یا کارت گرافیک). لاگ را از تنظیمات › کپی لاگ بفرست',VOX_WORKER_START:'پردازش VoxCPM2 راه نیفتاد؛ لاگ را از تنظیمات › کپی لاگ بفرست',VOX_WORKER_DIED:'پردازش VoxCPM2 بسته شد؛ لاگ را از تنظیمات › کپی لاگ بفرست'};
const vsErr=e=>{e=String(e||'');const k=(e.match(/^[A-Z_]+/)||[''])[0];return VSERR[e]||(VSERR[k]?VSERR[k]+(e.length>k.length?' — '+e.slice(k.length).replace(/^[:\s]+/,'').slice(0,140):''):e)};
/* 1.4.8: review + A/B of the voice (takes per chunk, raw vs mastered, Gemini's note) */
const VXF=(f)=>'/cx/api/vox/file?id='+SC.cur.id+'&f='+encodeURIComponent(f);
async function vxPick(i,f,b){if(b)b.disabled=true;const o=await capi('/cx/api/vox/choose',{id:SC.cur.id,i,file:f});if(b)b.disabled=false;if(o.error)return ctoast(o.error);ctoast('✅ برداشت عوض شد؛ صدا دوباره چسبانده و مستر شد');edDraw(o)}
/* 1.5.6: 🎚 takes desk — every take of every line side by side; tick = your choice (applied together), a note per line */
const VXD={pend:{},t:null,busy:false,dry:{},dt:{}};
const VXNV={breath:'😮‍💨 نفس',sigh:'😔 آه',puff:'💨 پوف'};
function vxTick(i,f,el){const box=el.closest('.vxrow');box.querySelectorAll('input.vxck').forEach(x=>{if(x!==el)x.checked=false});
  if(!el.checked){el.checked=true}VXD.pend[i]=f;box.querySelectorAll('.vxtake').forEach(x=>x.classList.toggle('vxsel',x.dataset.f===f));
  const n=Object.keys(VXD.pend).length;const st=$('#vx_pend');if(st)st.innerHTML=`<span class="spin"></span> ${n} انتخاب تازه؛ چند لحظه بعد صدا دوباره چسبانده می‌شود…`;
  clearTimeout(VXD.t);VXD.t=setTimeout(vxApply,1400)}
async function vxApply(){clearTimeout(VXD.t);const picks=Object.entries(VXD.pend).map(([i,file])=>({i:+i,file}));if(!picks.length||!SC.cur)return;
  if(VXD.busy){VXD.t=setTimeout(vxApply,800);return}VXD.busy=true;VXD.pend={};
  try{const o=await capi('/cx/api/vox/choose_many',{id:SC.cur.id,picks});if(o.error){ctoast('نشد: '+o.error);return}ctoast(`✅ ${picks.length} برداشت انتخاب شد؛ صدا دوباره چسبانده و مستر شد`);edDraw(o)}
  catch(e){ctoast('نشد: '+e)}finally{VXD.busy=false}}
function vxDryShow(i,p,err){const e=$('#vxdry_'+i);if(!e)return;e.innerHTML=err?`<span style="color:var(--red)">${cesc(err)}</span>`:p&&p.say_fa&&p.say_fa.length?'→ '+p.say_fa.map(cesc).join(' · '):''}
function vxDry(i,el){clearTimeout(VXD.dt[i]);const v=el.value.trim();if(!v)return vxDryShow(i,null);VXD.dt[i]=setTimeout(async()=>{try{const o=await capi('/cx/api/vox/direct',{id:SC.cur.id,i,note:v,dry:1});
  vxDryShow(i,o.plan,o.ok?'':'متوجه نشدم؛ مثلاً: «آخرش نفس بکش»، «پوف از خستگی»، «آه»، «مکث ۱ ثانیه»، «آهسته‌تر و مرموز»، «دوباره بساز»')}catch(e){}},450)}
async function vxDirect(i,b,note){const inp=$('#vxn_'+i);const v=(note||(inp?inp.value:'')).trim();if(!v)return ctoast('دستور را بنویس، مثلاً «آخرش یه نفس بکش»');
  if(b)b.disabled=true;try{const o=await capi('/cx/api/vox/direct',{id:SC.cur.id,i,note:v});
    if(o.error==='NOT_UNDERSTOOD'){vxDryShow(i,null,'متوجه نشدم؛ مثلاً: «آخرش نفس بکش»، «پوف از خستگی»، «آه»، «مکث ۱ ثانیه»، «آهسته‌تر»، «دوباره بساز»');return}
    if(o.error)return ctoast(o.error==='BUSY'?'صدا در حال ساخت است؛ کمی بعد':'نشد: '+o.error);
    const p=o.plan||{};ctoast((p.regen?'🎙 برداشت‌های تازه برای #'+i+' در راه است — ':'✅ ')+(p.say_fa||[]).join(' · '));edDraw(o);if(p.regen){clearTimeout(ED.t);ED.t=setTimeout(edPoll,1200)}}
  catch(e){ctoast('نشد: '+e)}finally{if(b)b.disabled=false}}
async function vxClearDir(i,b){if(b)b.disabled=true;const o=await capi('/cx/api/vox/direct',{id:SC.cur.id,i,clear:1});if(b)b.disabled=false;if(o.error)return ctoast('نشد: '+o.error);ctoast('🧹 دستور این دیالوگ پاک شد');edDraw(o)}
function vxRow(c,ck,busy){const fx=c.fx||{},chips=[fx.pre?'قبل: '+VXNV[fx.pre]:'',fx.post?'بعد: '+VXNV[fx.post]:'',fx.pause_add?`مکث ${fx.pause_add>0?'+':''}${fx.pause_add}ms`:'',c.instruction&&!/irritated, quick/.test(c.instruction)?'🎭 '+c.instruction.replace(/[()]/g,''):''].filter(Boolean);
  const take=(t,k)=>{const sel=t.file===c.best;return `<label class="vxtake${sel?' vxsel':''}" data-f="${cesc(t.file)}" title="${cesc((t.issues||[]).join(' · ')||'بدون ایراد خودکار')}"><input type="checkbox" class="vxck" ${sel?'checked':''} ${busy?'disabled':''} onchange="vxTick(${c.i},'${cesc(t.file)}',this)"><b class="small">${t.old?'قبلی ':''}${k+1}</b><audio controls preload="none" src="${VXF(t.file)}"></audio><span class="muted small">${(t.score||0).toFixed(2)}${t.judge?' · 👂'+t.judge:''}${(t.issues||[]).length?' ⚠️':''}</span></label>`};
  return `<div class="vxrow" id="vxrow_${c.i}"><div class="vxhead"><b>#${c.i}</b> ${c.speaker==='lumo'?'🦐':'🎙'} ${ck.has(c.i)?'⚠️':'✓'} <span class="ltr" style="display:inline">${cesc(c.text)}</span>${c.picked?' <span class="badge">انتخاب خودت</span>':''}${(c.issues||[]).length?` <span class="small" style="color:var(--red)">${cesc(c.issues.join(' · '))}</span>`:''}</div>
    <div class="vxtakes">${c.takes.map(take).join('')}</div>
    <div class="vxdir"><input id="vxn_${c.i}" placeholder="دستور برای همین دیالوگ: «آخرش یه نفس بکش»، «پوف از خستگی»، «آهسته‌تر»…" value="${cesc(c.direction||'')}" oninput="vxDry(${c.i},this)" onkeydown="if(event.key==='Enter')vxDirect(${c.i},this.nextElementSibling)" ${busy?'disabled':''}><button class="btn sec" onclick="vxDirect(${c.i},this)" ${busy?'disabled':''}>▶️ اعمال</button>
      ${[['نفس آخر','آخرش یه نفس بکش'],['پوف','پوف از خستگی'],['آه','آه بکش'],['مکث','مکث ۱ ثانیه بعدش'],['🔁 دوباره','دوباره بساز']].map(([l,n])=>`<button class="btn sec vxchip" onclick="vxDirect(${c.i},this,'${n}')" ${busy?'disabled':''}>${l}</button>`).join('')}
      ${chips.length?`<span class="badge">${chips.map(cesc).join(' · ')}</span><button class="btn sec vxchip" title="پاک کردن دستور" onclick="vxClearDir(${c.i},this)" ${busy?'disabled':''}>✕</button>`:''}
      <div class="muted small" id="vxdry_${c.i}"></div></div></div>`}
function vxHtml(o){const X=o.vox;if(!X||!(X.chunks||[]).length)return'';const ck=new Set(X.check||[]),fj=X.final_judge||{},lo=X.loud||{},busy=!!(o.vs&&o.vs.running);
  const css=`<style>.vxrow{border-top:1px dashed var(--line);padding:8px 0}.vxtakes{display:flex;gap:6px;flex-wrap:wrap;margin-top:5px}.vxtake{display:flex;align-items:center;gap:5px;padding:4px 7px;border-radius:9px;border:1px solid var(--line);cursor:pointer;background:#fff}.vxtake audio{height:28px;width:165px}.vxtake.vxsel{background:rgba(43,138,98,.14);border-color:#2b8a62;box-shadow:0 0 0 1px #2b8a62 inset}.vxtake input{width:17px;height:17px;accent-color:#2b8a62;margin:0}.vxdir{display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-top:6px}.vxdir input{flex:1;min-width:220px;padding:5px 8px;border-radius:8px;border:1px solid var(--line)}.vxchip{padding:2px 8px!important;font-size:12px}.vxdir .muted{flex-basis:100%}</style>`;
  return css+`<div style="margin-top:8px;padding:8px;border-radius:10px;background:rgba(43,138,98,.06)"><div class="row" style="gap:10px;align-items:center;flex-wrap:wrap"><b class="small">🎧 مقایسه (A/B)</b>
    <span class="small">A · خام</span><audio controls preload="none" src="${VXF('_ASSEMBLED_raw.wav')}" style="height:30px;width:200px"></audio>
    ${X.master?`<span class="small">B · مستر</span><audio controls preload="none" src="${VXF('voice_master.wav')}" style="height:30px;width:200px"></audio>`:''}
    <span class="muted small">${lo.lufs!=null?lo.lufs.toFixed(1)+' LUFS · پیک '+(lo.tp||0).toFixed(1)+' dB':''}${X.secs?' · '+Math.round(X.secs/60)+' دقیقه':''}${X.engine?' · '+(X.engine==='local'?'VoxCPM2':'VoiceStudio'):''}${X.mos&&X.mos.how==='dnsmos'?' · 👂 DNSMOS '+X.mos.ovr.toFixed(2)+'/5':''}${(X.clean||[]).length?' · 🧽 پاک‌سازی نهایی':''}</span></div>
    ${fj.score?`<div class="small" style="margin-top:6px">👂 Gemini: <b>${fj.score}/10</b> · ${cesc(fj.summary_fa||'')}${(fj.issues||[]).length?'<br>'+fj.issues.map(x=>`⏱ ${x.t.toFixed(1)}s${x.chunk?' (#'+x.chunk+')':''}: <span class="ltr" style="display:inline">${cesc(x.what)}</span>`).join(' · '):''}</div>`:''}
    <details style="margin-top:6px" open><summary class="small" style="cursor:pointer">🎚 میز برداشت‌ها: ${X.chunks.length} دیالوگ، ${X.chunks.reduce((a,c)=>a+c.takes.length,0)} برداشت${ck.size?` · <b style="color:var(--red)">${ck.size} دیالوگ را خودت گوش کن</b>`:''} — تیک = انتخاب تو (چند تا را با هم تیک بزن؛ خودش اعمال می‌شود). زیر هر دیالوگ دستور بنویس: نفس، آه، پوف، مکث، حالت خواندن.</summary>
    <div class="small" id="vx_pend" style="margin:4px 0">${busy?'<span class="spin"></span> '+cesc((o.vs||{}).msg||'در حال ساخت…'):''}</div>${X.chunks.map(c=>vxRow(c,ck,busy)).join('')}</details></div>`}
function vsHtml(o){const V=ED.vs||{},X=V.vox||{},J=o.vs||{},loc=X.engine==='local',useVS=!loc&&V.online,sel=(k,lab)=>`<label class="f" style="margin:0">${lab}<select onchange="vsSet('${k}',this.value)"><option value="">${k==='vs_voice_narrator'?'— انتخاب کن —':'مثل راوی'}</option>${(V.voices||[]).map(x=>`<option value="${cesc(x.id)}" ${(V[k.replace('vs_voice_','')]===x.id)?'selected':''}>${cesc(x.name)}</option>`).join('')}</select></label>`;
  const head=loc?`<span class="badge b-ok">🟢 VoxCPM2 داخل Trilomo${X.local&&X.local.gpu?' · '+cesc(X.local.gpu):''}</span> <span class="muted small">با صدای ضبط‌شده‌ی خودت</span>`
    :V.online?`<span class="badge b-ok">🟢 VoiceStudio وصل است${V.device?' · '+cesc(V.device):''}</span>${(V.engines||[]).length&&!(V.engines||[]).some(e=>/voxcpm/i.test(e))?' <span class="badge b-warn">VoxCPM2 در VoiceStudio نصب نیست (Model Catalogue › Install)</span>':''}${X.why==='NO_MY_VOICE'?' <span class="muted small">برای کیفیت بهتر: تنظیمات › صدای من › ضبط</span>':''}`
    :`<span class="badge">⚪ ${cesc(VSERR[X.why]||'موتور صدا آماده نیست')}</span> <span class="muted small">تنظیمات › صدای من · یا VoiceStudio را باز کن · <a onclick="vsStat().then(edPoll)" style="cursor:pointer">🔄 دوباره چک کن</a></span>`;
  const rep=(J.report||[]).length?`<details style="margin-top:6px"><summary class="small" style="cursor:pointer">📄 گزارش متنی (${J.n||J.report.length} تکه${(J.check||[]).length?` · ${J.check.length} مشکوک`:''})</summary><pre class="code" style="max-height:180px;font-size:12px">${cesc(J.report.join('\n'))}</pre></details>${(J.check||[]).length?`<button class="btn sec" style="margin-top:6px" onclick="vsGo(this,[${J.check.join(',')}])">🔁 فقط تکه‌های مشکوک دوباره</button>`:''}${J.reused?` <button class="btn sec" style="margin-top:6px" title="همه‌ی تکه‌ها از نو" onclick="vsGo(this,[],true)">♻️ همه از نو</button>`:''}`:'';
  return `<div class="card" style="margin:10px 0 0;padding:10px;border-style:dashed"><div class="row" style="gap:6px;align-items:center"><b>🎙 صدا</b> ${head}</div>
   ${useVS?`<div class="grid g2" style="gap:8px;margin-top:8px">${sel('vs_voice_narrator','🎙 پروفایل راوی (کلون صدای خودت)')}${sel('vs_voice_lumo','🦐 پروفایل لومو')}</div>`:''}
   ${loc||V.online?`<div class="row" style="margin-top:8px;gap:8px"><button class="btn hot" onclick="vsGo(this)" ${J.running||o.running?'disabled':''}>🎙 ساخت صدا</button><label class="chk" style="margin:0"><input type="checkbox" id="vs_then" checked> <span>بعدش تدوین اولیه هم خودکار ساخته شود</span></label>${J.running?`<button class="btn sec" onclick="capi('/cx/api/vs/stop',{id:SC.cur.id})">⏹</button>`:''}</div>
   <div class="muted small" style="margin-top:4px">راوی آرام و گفتگویی با سرعت طبیعی (۱۶۰–۱۷۰ کلمه در دقیقه)، بدون اغراق. هر تکه‌ی ۸–۱۵ ثانیه‌ای ${X.takes||3} بار ساخته می‌شود؛ Whisper کلمه‌ها را چک می‌کند، سرعت، یکنواختی/اغراق لحن و شباهت صدا اندازه گرفته می‌شود${X.judge?' و Gemini هم گوش می‌دهد':''}؛ بهترین می‌ماند. مکث‌ها با صدای اتاق خودت پر می‌شوند (نه سکوت دیجیتال)، نفس‌های خیلی آرام اضافه می‌شود و آخر سر مستر −۱۶ LUFS. ♻️ اگر وسط کار بسته شد، دوباره همین دکمه: تکه‌های آماده دوباره ساخته نمی‌شوند.</div>`:''}
   ${J.running?`<div class="small" style="margin-top:6px"><span class="spin"></span> ${cesc(J.msg||'')}</div>`:J.error?`<div class="small" style="color:var(--red);margin-top:6px">${cesc(vsErr(J.error))}</div>`:J.msg?`<div class="small" style="margin-top:6px">${cesc(J.msg)}</div>`:''}${J.warn?`<div class="small" style="margin-top:4px;color:var(--accent,#e8952e)">⚠️ ${cesc(J.warn)}</div>`:''}${J.running?'':vxHtml(o)}${rep}
   <div class="row" style="margin-top:8px;gap:6px"><button class="btn sec" onclick="vsExport(${SC.cur.id},null,${cesc(JSON.stringify(SC.cur.result.title_fa||''))})">⬇️ متن برای VoiceStudio (دستی)</button><span class="muted small">اگر خواستی خودت جای دیگری بسازی؛ خروجی را با «🎙 انتخاب فایل صدا» پایین بده.</span></div></div>`}
async function edVoice(inp){const f=inp.files[0];if(!f)return;const lab=$('#ed_vl');lab.innerHTML='<span class="spin"></span> در حال فرستادن '+cesc(f.name)+'…';
  try{const r=await fetch('/cx/api/ep/voice?id='+SC.cur.id+'&name='+encodeURIComponent(f.name),{method:'POST',body:f});const o=await r.json();if(o.error)throw o.error;edDraw(o);ctoast('🎙 صدا آماده است')}
  catch(e){ctoast('نشد: '+(e==='BAD_TYPE'?'فرمت صدا پشتیبانی نمی‌شود':e==='TOO_BIG'?'فایل خیلی بزرگ است':e));edPoll()}}
async function edBuild(b){const o={};for(const k in ED.o){const e=$('#ed_'+k);o[k]=e?e.checked:!!ED.o[k];ED.o[k]=o[k]?1:0}
  b.disabled=true;const r=await capi('/cx/api/ep/build',{id:SC.cur.id,opts:o});b.disabled=false;if(r.error)return ctoast(r.error==='BUSY'?'در حال ساخت است…':r.error);edDraw(r);clearTimeout(ED.t);ED.t=setTimeout(edPoll,1200)}
const EDERR={NO_VOICE:'اول فایل صدا را بده',NO_WHISPER:'Whisper بالا نیامد (پنجره‌ی سیاه را ببین)',NO_SHOTS:'این استوری‌بورد شات ندارد',VOICE_TOO_SHORT:'فایل صدا خیلی کوتاه است'};
function edDraw(o){const box=$('#edbox');if(!box)return;const R=o.result,id=SC.cur.id,fu=f=>`/cx/api/ep/file?id=${id}&f=${encodeURIComponent(f)}`;
  const opt=(k,t,sub)=>`<label class="chk"><input type="checkbox" id="ed_${k}" ${ED.o[k]?'checked':''}> <span>${t}${sub?` <span class="muted small">${sub}</span>`:''}</span></label>`;
  const img=`<span class="badge ${o.have_img+o.own_img>=o.shots?'b-ok':''}">🖼 ${o.have_img}/${o.shots} عکس از ربات${o.own_img?` + ${o.own_img} عکس خودت`:''}</span>`;
  const voice=o.voice?`<span class="badge b-ok">🎙 ${cesc(o.voice.name)}${o.voice.dur?' · '+o.voice.dur+' ث':''}</span>`:'<span class="badge">🎙 هنوز صدایی نداده‌ای</span>';
  let res='';
  if(R){const I=R.info||{},bad=(R.shots||[]).filter(s=>s.score<0.8).length;
    res=`<div class="note ${bad?'':'info'}" style="margin-top:10px"><b>✅ تدوین اولیه آماده است</b> · ${I.dur} ثانیه · ${(R.shots||[]).length} شات · ${R.cues} زیرنویس · ${R.sfx} افکت${R.cut?` · ${R.cut} لایه‌ی کات‌اوت`:''}${(R.reused||[]).length?` <span class="badge" title="این‌ها از دفعه‌ی قبل آماده بودند و چون چیزی عوض نشده بود، دوباره ساخته نشدند">♻️ از قبل: ${R.reused.map(k=>({voice:'صدای تمیزشده',whisper:'زمان کلمه‌ها',preview:'پیش‌نمایش'})[k]||k).join('، ')}</span>`:''}
      <div class="small" style="margin-top:4px">صدا: ${I.pauses_tightened?`${I.pauses_tightened} مکث طولانی کوتاه شد (${I.seconds_saved} ث کمتر) · `:''}بلندی ${I.lufs_out??'?'} LUFS (هدف −14) · سرعت ${I.wpm} کلمه در دقیقه (برترها ~۲۲۰) · ${I.cuts_per_min} کات در دقیقه (برترها ~۲۰)</div>
      ${(R.warn||[]).map(w=>`<div class="small" style="margin-top:3px">⚠️ ${cesc(w)}</div>`).join('')}</div>
     ${R.files.includes('preview.mp4')?`<video src="${fu('preview.mp4')}&t=${R.at}" controls style="width:220px;border-radius:12px;margin-top:10px;float:left;margin-right:12px"></video>`:''}
     <div class="row" style="margin-top:10px;gap:6px">${R.files.map(f=>`<a class="btn sec" href="${fu(f)}" download>⬇️ ${f}</a>`).join('')}<button class="btn sec" onclick="capi('/cx/api/ep/open',{id:${id}})">📂 باز کردن پوشه</button></div>
     <div class="muted small" style="margin-top:8px;line-height:2"><b>در Premiere:</b> File › Import › <span class="ltr">roughcut.xml</span>، از <b>همان پوشه</b> (پوشه را جابه‌جا نکن، مسیر فایل‌ها داخلش ثبت شده). عکس‌ها سر کلمه‌ها بریده شده‌اند و زوم آهسته دارند. صدا روی A1 است، افکت‌ها روی A2 با −12dB، و زیرنویس‌ها به‌شکل Marker. زیرنویس واقعی: <span class="ltr">captions.srt</span> را Import کن و روی تایم‌لاین بکش. <span class="ltr">words.srt</span> برای زیرنویس کلمه‌به‌کلمه است.</div>
     <details style="clear:both;margin-top:8px" ${bad?'open':''}><summary style="cursor:pointer"><b>🔎 بررسی صدا، شات به شات</b> <span class="muted small">آیا متن هر شات واقعاً گفته شده؟</span></summary>
      <table class="wr-beats" style="margin-top:6px">${(R.shots||[]).map(s=>`<tr><td class="tm">${s.n}</td><td class="tm">${s.start.toFixed(1)}–${s.end.toFixed(1)}</td><td><span class="badge ${s.score>=0.9?'b-ok':s.score>=0.8?'':'b-bad'}">${Math.round(s.score*100)}٪</span></td><td class="ltr small">${cesc(s.line)}${s.missing.length?`<div style="color:var(--red)">missing: ${cesc(s.missing.join(' '))}</div>`:''}${s.instead.length?`<div class="muted">heard: ${cesc(s.instead.join(' '))}</div>`:''}</td><td class="muted small ltr">${cesc(s.img)}</td></tr>`).join('')}</table>
      <div class="muted small">زیر ۸۰٪ یعنی بخشی از متن شنیده نشد یا فرق داشت: جاافتادگی، تلفظ، یا اینکه اسکریپت را عوض کرده‌ای. روی تایم‌لاین Premiere هم یک Marker «⚠» همان‌جا هست.</div></details>`}
  box.innerHTML=`<details class="card" id="ed_det" style="margin-top:10px" ${R||o.voice||o.running||o.have_img||(o.vs&&o.vs.running)||ED.open?'open':''} ontoggle="ED.open=this.open"><summary style="cursor:pointer"><h3 style="display:inline;margin:0">🎙 آماده‌سازی صدا و زمان شات‌ها</h3> <span class="sub">تدوین اولیه بعد از رندر انیمیشن در بخش پریمیر ساخته می‌شود.</span></summary>
   <div class="row" style="margin-top:10px;gap:6px">${img}${voice}</div>
   ${vsHtml(o)}
   <div class="row" style="margin-top:8px"><label class="btn sec" style="cursor:pointer">🎙 انتخاب فایل صدا<input type="file" accept="audio/*,video/*,.wav,.mp3,.m4a,.flac" style="display:none" onchange="edVoice(this)"></label><span id="ed_vl" class="muted small">یا: خروجی دستی VoiceStudio / VoxCPM2 (<span class="ltr">_ASSEMBLED_best.wav</span>) یا دوبله‌ی خودت با موبایل</span></div>
   <div class="grid g2" style="gap:4px;margin-top:8px">${opt('tighten','مکث‌های طولانی کوتاه شود','بیشتر از ۰٫۵۵ ث → ۰٫۳ ث')}${opt('loud','بلندی استاندارد یوتیوب','−14 LUFS')}</div>
   <div class="muted small" style="margin-top:4px">عکس خودت را بگذاری؟ با اسم <span class="ltr">shot_03.png</span> در پوشه‌ی <span class="ltr">images</span> همین قسمت بگذار؛ به عکس ربات اولویت دارد.</div>
   <div class="row" style="margin-top:10px"><button class="btn hot" onclick="edBuild(this)" ${o.running||!o.voice?'disabled':''}>🎙 زمان‌بندی و زیرنویس</button>${o.running?`<span class="small"><span class="spin"></span> ${cesc(o.msg||'')}</span>`:''}${o.error?`<span class="small" style="color:var(--red)">${cesc(EDERR[o.error]||o.error)}</span>`:''}</div>
   ${res}${R?upHtml(o):''}</details>`}
/* ✅ pre-upload check + 🚀 upload pack (inside the 🎞 card) */
function upHtml(o){const C=o.check,U=o.upload,id=SC.cur.id,fu=f=>`/cx/api/ep/file?id=${id}&f=${encodeURIComponent(f)}`,IC={ok:'✅',warn:'⚠️',bad:'❌',info:'ℹ️'};
  const ck=C?`<details style="margin-top:10px" ${ED.ckOpen??(C.bad>0)?'open':''} ontoggle="ED.ckOpen=this.open"><summary style="cursor:pointer"><b>✅ چک قبل از آپلود</b> <span class="badge ${C.bad?'b-bad':C.warn?'':'b-ok'}">${C.score}/100</span> <span class="muted small">${C.bad?C.bad+' مشکل جدی · ':''}${C.warn?C.warn+' هشدار · ':''}مقایسه با میانه‌ی ۱۲ کانال برتر، منطقه‌ی امن Shorts و فکت‌ها</span></summary>
    <table class="wr-beats" style="margin-top:6px">${C.checks.map(c=>`<tr><td style="width:26px">${IC[c.ok]||'•'}</td><td style="white-space:nowrap"><b>${cesc(c.t)}</b></td><td class="small">${cesc(c.v)}${c.tip&&c.ok!=='ok'?`<div class="muted small">${cesc(c.tip)}</div>`:''}</td></tr>`).join('')}</table>
    <div class="row" style="margin-top:6px"><button class="btn sec" onclick="upCheck(this)">🔄 دوباره چک کن</button><span class="muted small">بعد از ادیت در Premiere، اگر خروجی MP4 را با «🎙 انتخاب فایل صدا» نمی‌دهی، این چک روی تدوین اولیه است.</span></div></details>`:'';
  let up='';
  if(U&&U.titles){const CS=U.scores||[],sx=t=>{const x=CS.find(s=>s.t===t);return x?` <span class="n" style="${x.x>=1.3?'color:var(--teal);font-weight:800':''}">📈×${x.x}</span>`:''};
    up=`<div class="small" style="margin-top:6px"><b>🏷 عنوان</b> <span class="muted">(مرتب با امتیاز داده‌ای · کلیک = کپی)</span></div>${U.titles.slice(0,6).map((t,i)=>`<div class="trow"><span class="ltr chip" style="cursor:pointer" onclick='copyTxt(${cesc(JSON.stringify(t))})'>${i===0?'🥇 ':''}${cesc(t)}</span><span class="muted small">${t.length} حرف${sx(t)}</span></div>`).join('')}
     <div class="small" style="margin-top:8px"><b>📝 توضیحات</b> <span class="muted">(با منابع، Credits و جمله‌ی افشای AI)</span> <button class="btn sec" style="padding:2px 10px" onclick='copyTxt(${cesc(JSON.stringify(U.description_full||""))})'>📋 کپی</button></div>
     <pre class="code ltr" style="max-height:180px;white-space:pre-wrap">${cesc(U.description_full||'')}</pre>
     <div class="small"><b>🔖 تگ‌ها</b> <button class="btn sec" style="padding:2px 10px" onclick='copyTxt(${cesc(JSON.stringify((U.tags||[]).join(", ")))})'>📋 کپی</button> <span class="ltr muted">${cesc((U.tags||[]).join(', '))}</span></div>
     <div class="small" style="margin-top:8px"><b>📌 کامنت سنجاق‌شده</b> <span class="muted">(کلیک = کپی)</span></div>${[U.pinned_comment,...(U.pinned_alt||[])].filter(Boolean).map((c,i)=>`<div class="ltr chip" style="cursor:pointer;display:block;margin:3px 0;white-space:normal" onclick='copyTxt(${cesc(JSON.stringify(c))})'>${i===0?'⭐ ':''}${cesc(c)}</div>`).join('')}
     ${U.thumb_text?`<div class="small"><b>🖼 متن تامبنیل:</b> <span class="ltr">${cesc(U.thumb_text)}</span></div>`:''}
     ${(U.lint||[]).length?`<div class="note warn small">🤖 «بوی AI» در متن: ${U.lint.map(h=>cesc(h.phrase)).join('، ')} — قبل از کپی عوضش کن.</div>`:''}
     <div class="note info small" style="margin-top:8px">در YouTube Studio: <b>Altered or synthetic content → Yes</b> · Made for kids → No · کامنت را بلافاصله بعد از انتشار سنجاق کن.</div>
     <div class="row" style="margin-top:6px"><a class="btn sec" href="${fu('upload.txt')}" download>⬇️ upload.txt</a><button class="btn sec" onclick="upMake(this)">🔄 بسته‌ی تازه</button></div>`}
  else up=`<div class="row" style="margin-top:6px"><button class="btn hot" onclick="upMake(this)">🚀 ساخت بسته‌ی آپلود</button><span class="muted small">عنوان (با امتیاز داده‌ای) · توضیحات + منابع ویکی‌پدیا + Credits افکت‌ها · ۳ هشتگ · تگ‌ها · کامنت سنجاق‌شده از زبان لومو · یادآوری افشای AI</span></div>`;
  return `<div id="up_box" style="clear:both">${ck}<details style="margin-top:10px" ${ED.upOpen??true?'open':''} ontoggle="ED.upOpen=this.open"><summary style="cursor:pointer"><b>🚀 بسته‌ی آپلود</b> <span class="muted small">همه‌چیز برای YouTube Studio، آماده‌ی کپی · آپلود را خودت انجام می‌دهی</span></summary>${up}</details></div>`}
async function upCheck(b){b.disabled=true;const o=await capi('/cx/api/ep/check?id='+SC.cur.id);b.disabled=false;if(o.error)return ctoast('نشد: '+o.error);ED.ckOpen=true;edPoll();ctoast(`✅ ${o.score}/100`)}
async function upMake(b){const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span> '+cesc(tierLabel('#sc_tier'))+'…';
  try{const o=await capi('/cx/api/ep/upload',{id:SC.cur.id,opts:$('#sc_tier')?tierOpts('#sc_tier'):{tier:'fast'}});if(o.error)throw o.error;ED.upOpen=true;await edPoll();ctoast('🚀 بسته‌ی آپلود آماده شد (upload.txt هم ذخیره شد)')}
  catch(e){ctoast('نشد: '+aiErr(e))}b.disabled=false;b.innerHTML=old}

const SC={cur:null,hist:[]};
const SCK={write:['✍️','اسکریپت نوشته‌شده'],ideas:['💡','ایده‌ها'],shorts:['✂️','شورت از ویدیوی بلند'],match:['🎭','میم برای هر خط'],storyboard:['🎬','استوری‌بورد'],review:['✍️','بررسی ۷ قانون'],jokes:['😂','ایده‌ی شوخی']};
const SCM={revision:['✍️','نسخهٔ اصلاح‌شده'],...SCK,story:['📖','پیشنهاد داستان لومو']};
function scImportButton(kind,label='📥 ورود دستی نتیجه'){return `<button class="btn sec" type="button" data-sc-import="${kind}">${label}</button>`}
function scImportInstall(){
  const root=$('#v-script');if(!root||root.dataset.manualImport)return;
  root.dataset.manualImport='1';
  for(const [card,kind] of [['#wr_card','write'],['#sc_card','write'],['#st_card','story']]){
    $(card).insertAdjacentHTML('afterbegin',`<div class="row" style="margin-bottom:8px">${scImportButton(kind,card==='#sc_card'?'📥 ورود اسکریپت یا نتیجه':'📥 ورود دستی نتیجه')}</div>`);
  }
  root.insertAdjacentHTML('beforeend',`<dialog id="sc_import" class="card" dir="rtl" style="width:min(640px,92vw);color:var(--text);border:1px solid var(--line)"><h2>📥 ورود دستی نتیجه</h2><p class="muted small">پاسخ هر مدل را بچسبان یا فایل JSON، Markdown یا متن انتخاب کن. JSON در نمای همان بخش باز می‌شود؛ متن آزاد هم کامل قابل خواندن است.</p><label class="f" for="sc_import_kind">نوع نتیجه</label><select id="sc_import_kind">${Object.entries(SCM).map(([kind,label])=>`<option value="${kind}">${cesc(label.join(' '))}</option>`).join('')}</select><label class="f" for="sc_import_text">متن یا JSON پاسخ</label><textarea id="sc_import_text" dir="auto" rows="10" maxlength="300000" style="width:100%"></textarea><input id="sc_import_file" aria-label="انتخاب فایل پاسخ" type="file" accept=".json,.md,.txt,.markdown"><p id="sc_import_error" role="status" class="small"></p><div class="row"><button id="sc_import_save" class="btn hot">ثبت و نمایش</button><button id="sc_import_close" class="btn sec">بستن</button></div></dialog>`);
  root.addEventListener('click',event=>{const trigger=event.target.closest('[data-sc-import]');if(trigger)scImportOpen(trigger.dataset.scImport)});
  $('#sc_import_close').onclick=()=>$('#sc_import').close();
  $('#sc_import_file').onchange=async event=>{const file=event.target.files[0];if(!file)return;if(file.size>1200000){$('#sc_import_error').textContent='فایل بیش از حد بزرگ است.';return}try{$('#sc_import_text').value=await file.text();$('#sc_import_error').textContent=''}catch{$('#sc_import_error').textContent='فایل خوانده نشد.'}finally{event.target.value=''}};
  $('#sc_import_save').onclick=scImportSave;
}
function scImportOpen(kind){
  const dialog=$('#sc_import');const select=$('#sc_import_kind');
  dialog.source=$('#sc_txt').value.trim();dialog.baseId=SC.cur?.kind==='write'?SC.cur.id:null;
  select.querySelector('[value=revision]').disabled=!dialog.baseId;
  select.value=kind==='revision'&&!dialog.baseId?'write':kind;
  $('#sc_import_error').textContent='';dialog.showModal();$('#sc_import_text').focus();
}
function scStoryReply(result){
  const proposals=_arr(result.proposals).filter(item=>item.text||item.text_fa).map(item=>({...item,text:String(item.text||item.text_fa)}));
  ST_.prop=proposals;
  $('#st_prop').innerHTML=result.raw_reply?`<pre class="code" dir="auto" style="white-space:pre-wrap">${cesc(result.raw_reply)}</pre>`:
    proposals.map((item,index)=>`<div class="wr-idea"><b>${cesc(item.title_fa||'')}</b><p>${cesc(item.text_fa||item.text)}</p><button class="btn hot" onclick="stApprove(${index})">تأیید برای قسمت بعد</button></div>`).join('');
}
async function scImportSave(){
  const dialog=$('#sc_import'),kind=$('#sc_import_kind').value,field=$('#sc_import_text'),status=$('#sc_import_error'),save=$('#sc_import_save');
  const reply=field.value.trim();if(!reply){status.textContent='پاسخ را وارد کن.';return}
  save.disabled=true;status.textContent='در حال ثبت…';
  try{
    const result=await capi('/cx/api/scripts/import',{kind,id:dialog.baseId,reply,script:dialog.source,fmt:WR.fmt,topic:$('#wr_topic').value.trim()});
    if(result.error||!result.id)throw new Error(result.error||'IMPORT_FAILED');
    SC.cur={id:result.id,kind:result.kind,result:result.result,input:result.input};
    const lab=localStorage.getItem('mv-scmode')==='lab'&&kind==='write';
    scMode(kind==='story'?'story':lab||!['write','ideas','shorts'].includes(result.kind)?'lab':'write');
    if(lab){$('#sc_txt').value=result.result.script||result.input||'';scWC()}
    if(kind==='story')scStoryReply(result.result);else scDraw();
    field.value='';dialog.close();scHist();$(kind==='story'?'#st_prop':'#scres').scrollIntoView({block:'start'});ctoast('نتیجه ذخیره شد');
  }catch(error){status.textContent='ثبت نشد؛ متن برای تلاش دوباره اینجا می‌ماند. '+error.message}
  finally{save.disabled=false}
}
function scWC(){const t=$('#sc_txt').value.trim();const n=t?t.split(/\s+/).length:0;$('#sc_wc').innerHTML=`${fmtN(n)} کلمه · حدود <b>${Math.round(n/2.6)}</b> ثانیه <span class="muted">(هدف: ۱۸۰–۲۴۰ کلمه · ۴۵–۶۰ ث)</span>`}
async function scGo(kind,b){const txt=$('#sc_txt').value.trim();if(!txt)return ctoast('اول اسکریپت (یا موضوع) را بنویس');
  const old=b.innerHTML;document.querySelectorAll('.sact .btn').forEach(x=>x.disabled=true);b.innerHTML='<span class="spin"></span> '+cesc(tierLabel('#sc_tier'))+'…';
  $('#scres').innerHTML='<div class="empty"><span class="spin"></span> در انتظار پاسخ کامل…</div>';
  try{const o=await capi('/cx/api/script/'+kind,{script:txt,opts:{...tierOpts('#sc_tier'),protagonist:$('#sc_prot').value,setting:$('#sc_set').value,src_id:SC.srcWrite||null}},true);
    if(o.error)throw o.error;SC.cur={id:o.id,kind,result:o.result,input:txt};scDraw();gapResultReceived(o);scHist();loadFacets();usedShow('#sc_tier',o.used);tierAfter('#sc_tier')}
  catch(e){$('#scres').innerHTML=`<div class="note bad">${aiErr(e)}</div>${scImportButton(kind)}`}
  document.querySelectorAll('.sact .btn').forEach(x=>x.disabled=false);b.innerHTML=old}
function scDraw(){const c=SC.cur;if(!c)return;const f={write:drawWrite,ideas:drawIdeas,shorts:drawShorts,match:drawMatch,storyboard:drawSB,review:drawReview,jokes:drawJokes}[c.kind],r=c.result||{};
  const tools=`<div class="row" style="margin:8px 0">${scImportButton(c.kind==='write'?'revision':c.kind,c.kind==='write'?'📥 ورود نسخهٔ اصلاح‌شده':'📥 ورود نتیجهٔ دیگر')}${r.manual?'<span class="muted small">ورود دستی</span>':''}</div>`;
  const ready=c.kind==='write'?Boolean(r.script?.trim()):c.kind==='review'?Boolean(r.rules?.length||r.score!=null||r.verdict_fa||r.rewritten):
    c.kind==='jokes'?['jokes','hooks','two_worlds','ladder','captions','titles','loop_endings'].some(key=>r[key]?.length):
    Boolean(r[{ideas:'ideas',shorts:'shorts',match:'beats',storyboard:'shots'}[c.kind]]?.length);
  const original=r.raw_reply||r.original_reply;
  const raw=original?`<details class="card idcard"${ready?'':' open'}><summary>${ready?'متن اصلی پاسخ':'پاسخ آزاد · ساختار این بخش پیدا نشد'}</summary><pre class="code" dir="auto" style="white-space:pre-wrap;overflow-wrap:anywhere">${cesc(original)}</pre></details>`:'';
  const structured=f&&(ready||!r.raw_reply)?f(r):'';$('#scres').innerHTML=tools+structured+raw;}
function drawMatch(r){const B=r.beats||[];
  return `<div class="card idcard"><h2 style="margin-top:0">🎭 میم برای هر خط <span class="sub">${B.length} بیت · ${fmtD(r.total_s||0)} · ${r.lib_hits||0} فایل از کتابخانه${r.ai_pick?' · 🤖 انتخاب با درک معنی':''}</span></h2>
  ${r.ai_pick_error?`<div class="note warn small">انتخاب هوشمند انجام نشد (${cesc(r.ai_pick_error)}) — ترتیب از جست‌وجوی برچسب‌هاست.</div>`:''}
  ${r.notes_fa?`<div class="note info">🎞 ${cesc(r.notes_fa)}</div>`:''}
  <div class="row"><button class="btn" onclick="expMatch('csv')">⬇️ تایم‌لاین CSV</button><button class="btn sec" onclick="expMatch('md')">⬇️ چک‌لیست Markdown</button></div>
  ${B.map((b,i)=>`<div class="beat"><div class="tc"><b>${fmtD(b.t0||0)}</b>${fmtD(b.t1||0)}<div style="margin-top:6px"><span class="badge b-info">${cesc(b.beat_type||'')}</span></div></div>
   <div><div class="ln">${cesc(b.line)}</div>
    <div style="margin-top:5px">${b.emotion?`<span class="badge">😶 ${cesc(b.emotion)}</span>`:''}${b.needs&&b.needs!=='none'?`<span class="badge b-info">${cesc(b.needs)}</span>`:''}${b.caption?`<span class="chip capw" onclick='copyTxt(${cesc(JSON.stringify(b.caption))})'>${cesc(b.caption)}</span>`:''}</div>
    ${b.intent?`<div class="muted small" style="margin-top:4px">🎯 حس: ${cesc(b.intent)}</div>`:''}
    ${b.visual_fa?`<div class="muted small" style="margin-top:4px">🎬 ${cesc(b.visual_fa)}</div>`:''}
    ${b.pick_why_fa?`<div class="small" style="margin-top:5px;color:var(--teal)">🤖 ${b.pick_none?'<b>بدون میم بهتر است:</b> ':''}${cesc(b.pick_why_fa)}${b.pick_fit&&!b.pick_none?` <span class="badge">تناسب ${cesc(String(b.pick_fit))}/10</span>`:''}</div>`:''}
    ${(b.lib||[]).length?`<div class="minis">${b.lib.map(mini).join('')}</div>`:`<div class="muted small" style="margin:6px 0">در کتابخانه چیز مناسبی نبود — از اینترنت پیدا کن یا با Flow بساز 👇</div>`}
    ${(b.lib_sfx||[]).length?`<div class="small muted" style="margin:4px 0 2px">🔊 افکت پیشنهادی از کتابخانه</div><div class="minis">${b.lib_sfx.map(mini).join('')}</div>`:''}
    <div class="row" style="margin-top:4px">${(b.sfx||[]).map(q=>`<button class="chip" onclick='sfxFind(${cesc(JSON.stringify(q))})'>🔊 ${cesc(q)}</button>`).join('')}
     <button class="btn sec" onclick='finderGo(${cesc(JSON.stringify(b.web_query_fa||(b.lib_queries||[])[0]||b.line))})'>🌐 در اینترنت</button>
     <button class="btn sec" onclick='CS.src={type:"script beat",name:${cesc(JSON.stringify(b.line))},why:${cesc(JSON.stringify(b.visual_fa||""))}};cgo("studio");drawSrc()'>🎨 بساز در استودیو</button></div>
   </div></div>`).join('')}</div>`}
function expMatch(fmt){const r=SC.cur.result,B=r.beats||[];
  if(fmt==='csv'){const rows=[['start','end','line','beat','emotion','caption','file_1','path_1','file_2','path_2','sfx','web_search']];
    B.forEach(b=>{const l=b.lib||[];rows.push([fmtD(b.t0),fmtD(b.t1),b.line,b.beat_type,b.emotion,b.caption,l[0]?.name,l[0]?.path,l[1]?.name,l[1]?.path,(b.sfx||[]).join(' | ')+((b.lib_sfx||[])[0]?' → '+b.lib_sfx[0].path:''),b.web_query_fa])});
    dlFile('meme_timeline.csv',rows.map(r=>r.map(csvC).join(',')).join('\r\n'),'text/csv;charset=utf-8')}
  else dlFile('meme_timeline.md','# Meme timeline\n\n'+B.map(b=>`- [ ] **${fmtD(b.t0)}–${fmtD(b.t1)}** ${b.line}\n  - ${b.emotion||''} · caption: **${b.caption||'-'}**\n`+(b.lib||[]).slice(0,3).map(x=>`  - 📁 ${x.name} — \`${x.path}\``).join('\n')+((b.sfx||[]).length?`\n  - 🔊 ${(b.sfx||[]).join(', ')}`:'')).join('\n'))}
function drawSB(r){const S2=r.shots||[];const tot=S2.reduce((a,x)=>a+(+x.seconds||0),0);
  return `<div class="card idcard"><h2 style="margin-top:0">🎬 ${cesc(r.title_fa||'استوری‌بورد')} <span class="sub">${S2.length} شات · حدود ${tot} ثانیه</span></h2>
  <div class="row"><button class="btn" onclick="expSB('csv')">⬇️ CSV کامل</button><button class="btn sec" onclick="expSB('img')">⬇️ TXT پرامپت‌های عکس</button><button class="btn sec" onclick="expSB('vid')">⬇️ TXT پرامپت‌های ویدیو</button><button class="btn sec" onclick="copyTxt((SC.cur.result.shots||[]).map(x=>one(x.video_prompt)).join('\n'))">📋 همه‌ی ویدیوها</button></div>
  <div class="muted small" style="margin-top:6px">فایل‌های TXT «یک پرامپت در هر خط» هستند — همان چیزی که افزونه‌های صف‌بندی (batch) کروم برای Google Flow می‌خوانند.</div>
  <div class="row" style="margin-top:10px"><button class="btn hot" onclick="fbOpen()">🤖 ساخت خودکار عکس‌ها در Flow / 🍌 Gemini</button><span class="muted small">ربات در Chrome خودت، با چند تب · فقط عکس (کردیت ویدیو خرج نمی‌شود)</span></div>
  <div id="fbbox"></div>${(setTimeout(()=>fbPoll(),60),'')}
  <div id="edbox"></div>${(setTimeout(()=>edPoll(),80),'')}
  ${r.character_sheet_prompt?`<label class="f">🧍 برگه‌ی شخصیت (اول این را در Flow بساز و به‌عنوان Ingredient/مرجع در همه‌ی شات‌ها بده)</label><pre class="code" style="max-height:140px">${cesc(r.character_sheet_prompt)}</pre><div class="row">${flowBtn(r.character_sheet_prompt)}</div>`:''}
  ${fbEnvs(r).map(e=>`<label class="f">🌄 برگه‌ی محیط ${cesc(e.label)} · ${cesc(e.name||'')} <span class="muted small">(مرجع شات‌های ${(r.shots||[]).filter(x=>String(x.env||'').trim().split(/[\s(]/)[0]===e.raw||String(x.env||'').trim().split(/[\s(]/)[0]===e.label).map(x=>x.n).join('، ')||'—'})</span></label><pre class="code" style="max-height:110px">${cesc(e.sheet_prompt)}</pre>`).join('')}
  ${r.consistency_fa?`<div class="note info">🔁 ${cesc(r.consistency_fa)}</div>`:''}</div>
  <div style="margin-top:14px">${S2.map(x=>`<div class="shot"><h3><span class="num">${x.n}</span><span class="badge">${x.seconds||'?'}s</span>${x.env?`<span class="badge" title="مکان (برگه‌ی محیط)">🌄 ${cesc(String(x.env).split(/[\s(]/)[0])}</span>`:''}<span class="badge b-info">${cesc(x.shot_type||'')}</span>${x.caption?`<span class="chip capw" onclick='copyTxt(${cesc(JSON.stringify(x.caption))})'>${cesc(x.caption)}</span>`:''}</h3>
   <div class="ln" style="direction:ltr;text-align:left;font-weight:700">${cesc(x.line||'')}</div>
   <div class="muted small" style="margin:4px 0">${cesc(x.purpose_fa||'')} ${x.camera?'· 🎥 <span class="ltr" style="display:inline-block">'+cesc(x.camera)+'</span>':''}</div>
   ${Array.isArray(x.actors) ? (x.actors.length ? `<details><summary>کارگردانی شخصیت‌ها · ${x.actors.length}</summary>${x.actors.map(actor => `<p class="small"><b>${cesc((r.characters || []).find(item => item.id === actor.id)?.name || actor.id)}</b> · <span dir="auto">${[actor.view, actor.dist, actor.pos, actor.emotion, actor.gaze, actor.event].filter(Boolean).map(cesc).join(' · ')}</span>${actor.dialogue ? `<br>دیالوگ: <span dir="auto">${cesc(actor.dialogue)}</span>` : ''}</p>`).join('')}</details>` : '<span class="badge">بدون شخصیت متحرک</span>') : ''}
   ${x.face_expression?`<div class="small">😐 <span class="ltr" style="display:inline-block">${cesc(x.face_expression)}</span></div>`:''}
   <label class="f">🖼 عکس شروع · Nano Banana</label><pre class="code">${cesc(x.image_prompt||'')}</pre><div class="row">${flowBtn(x.image_prompt||'')}</div>
   <label class="f">🎬 ویدیو · Veo</label><pre class="code">${cesc(x.video_prompt||'')}</pre><div class="row">${flowBtn(x.video_prompt||'')}${(x.sfx||[]).map(q=>`<button class="chip" onclick='sfxFind(${cesc(JSON.stringify(q))})'>🔊 ${cesc(q)}</button>`).join('')}</div></div>`).join('')}</div>
  ${(r.edit_notes_fa||[]).length?`<div class="card"><h3 style="margin-top:0">✂️ نکته‌های مونتاژ</h3><ul>${r.edit_notes_fa.map(x=>`<li>${cesc(x)}</li>`).join('')}</ul></div>`:''}`}
function expSB(k){const r=SC.cur.result,S2=r.shots||[];
  if(k==='img')return dlFile('flow_image_prompts.txt',[r.character_sheet_prompt,...S2.map(x=>x.image_prompt)].filter(Boolean).map(one).join('\n'));
  if(k==='vid')return dlFile('flow_video_prompts.txt',S2.map(x=>one(x.video_prompt)).join('\n'));
  const rows=[['shot','seconds','line','caption','shot_type','camera','face_expression','image_prompt','video_prompt','sfx']];
  S2.forEach(x=>rows.push([x.n,x.seconds,x.line,x.caption,x.shot_type,x.camera,x.face_expression,one(x.image_prompt),one(x.video_prompt),(x.sfx||[]).join(' | ')]));
  dlFile('storyboard.csv',rows.map(r=>r.map(csvC).join(',')).join('\r\n'),'text/csv;charset=utf-8')}
function drawReview(r){const sc=r.score==null?'—':+r.score,col=sc==='—'?'var(--muted)':sc>=80?'var(--green)':sc>=60?'var(--yellow)':'var(--red)';
  return `<div class="card idcard"><div class="scorebox"><div class="ring" style="border:7px solid ${col};color:${col}">${sc}</div><div><h2 style="margin:0">✍️ نمره‌ی اسکریپت</h2><div class="muted small">${fmtN(r.word_count)} کلمه · حدود ${r.est_seconds} ثانیه</div><p style="margin:6px 0 0">${cesc(r.verdict_fa||'')}</p></div></div>
  ${lintHtml(r.ai_lint)}${(r.top_fixes_fa||[]).length?`<div class="note info" style="margin-top:12px"><b>🔧 مهم‌ترین اصلاح‌ها:</b><ol style="margin:4px 0;padding-right:20px">${r.top_fixes_fa.map(x=>`<li>${cesc(x)}</li>`).join('')}</ol></div>`:''}
  <h3>۷ قانون <span class="sub">${(r.rules||[]).filter(x=>x.status!=='unchecked').length}/7 بررسی شد${r.review_retry?' · بخشی دوباره پرسیده شد':''}</span></h3>${(r.rules_missing||[]).length?`<div class="note warn small">⚠️ مدل قانون ${(r.rules_missing||[]).join('، ')} را حتی بعد از دوباره پرسیدن بررسی نکرد.</div>`:''}${(r.rules||[]).map(x=>{const un=x.status==='unchecked'||x.score==null,v=+x.score||0,c=un?'var(--muted)':v>=8?'var(--green)':v>=5?'var(--yellow)':'var(--red)';return `<div class="rrow"><b style="font-family:var(--ff-mono)">${x.n}</b><div><b>${cesc(x.name_fa||'')}</b>${x.evidence&&!un?`<div class="small ltr muted">«${cesc(x.evidence)}»</div>`:''}<div class="small">${cesc(x.issue_fa||'')}</div>${x.fix?`<div class="small ltr" style="color:var(--teal);margin-top:3px;cursor:pointer" onclick='copyTxt(${cesc(JSON.stringify(x.fix))})'>→ ${cesc(x.fix)}</div>`:''}</div><div><b style="color:${c}">${un?'—':v+'/10'}</b><div class="bar"><i style="width:${un?0:v*10}%;background:${c}"></i></div></div></div>`}).join('')}
  ${(r.checklist||[]).length?`<h3>✅ چک‌لیست اسکیل <span class="sub">${r.checklist.filter(x=>x.ok===true).length}/${r.checklist.length} درست</span></h3><div class="small" style="line-height:2">${r.checklist.map(x=>`<div>${x.ok===true?'✅':x.ok===false?'❌':'⚪'} <b>${cesc(x.item_fa||'')}</b>${x.note_fa?' — '+cesc(x.note_fa):''}</div>`).join('')}</div>`:''}
  ${(r.banned_hits||[]).length?`<div class="note warn" style="margin-top:10px"><b>🚫 عبارت ممنوعه پیدا شد:</b> <span class="ltr">${r.banned_hits.map(x=>cesc(x)).join(' · ')}</span></div>`:''}
  ${r.lumo_fa?`<div class="note info" style="margin-top:12px"><b>🦐 حضور لومو:</b> ${cesc(r.lumo_fa)}</div>`:''}
  ${(r.retention_risks_fa||[]).length?`<h3>📉 جاهایی که بیننده رد می‌کند</h3><ul>${r.retention_risks_fa.map(x=>`<li>${cesc(x)}</li>`).join('')}</ul>`:''}
  ${(r.fact_checks||[]).length?`<h3>🔎 ادعاهایی که باید منبع داشته باشند</h3>${cl(r.fact_checks.map(x=>({t:x.claim,s:x.risk_fa})))}`:''}
  ${(r.hook_options||[]).length?`<h3>🪝 قلاب‌های بهتر <span class="sub">کلیک = کپی</span></h3>${cl(r.hook_options)}`:''}
  ${(r.loop_options||[]).length?`<h3>🔁 پایان چرخشی</h3>${cl(r.loop_options)}`:''}
  ${r.rewritten?`<h3>📝 نسخه‌ی بازنویسی‌شده</h3><pre class="code">${cesc(r.rewritten)}</pre><div class="row"><button class="btn" onclick="copyTxt(SC.cur.result.rewritten)">📋 کپی</button><button class="btn hot" onclick="$('#sc_txt').value=SC.cur.result.rewritten;scWC();$('#cx_mainwrap').scrollTop=0;ctoast('در متن گذاشته شد — حالا «🎭 میم برای هر خط» یا «🎬 استوری‌بورد»')">⬆️ بگذار جای متن</button></div>`:''}</div>`}
function drawJokes(r){const sec=(t,a)=>a&&a.length?`<h3>${t} <span class="sub">کلیک = کپی</span></h3>${cl(a)}`:'';
  return `<div class="card idcard"><h2 style="margin-top:0">😂 ایده‌ی شوخی و کپشن</h2>${lintHtml(r.ai_lint)}${r.fact_fa?`<div class="note info">📌 ${cesc(r.fact_fa)}</div>`:''}
  ${sec('🪝 قلاب‌ها',r.hooks)}${sec('😐 شوخی‌ها',(r.jokes||[]).map(j=>({t:j.setup+' — '+j.punchline,s:j.type})))}${sec('🌗 دو دنیا',r.two_worlds)}${sec('🪜 پله‌ی عددی',r.ladder)}
  ${(r.captions||[]).length?`<h3>🔤 کپشن تک‌کلمه‌ای</h3><div>${r.captions.map(w=>`<button class="chip capw" onclick='copyTxt(${cesc(JSON.stringify(w))})'>${cesc(w)}</button>`).join('')}</div>`:''}
  ${sec('🏷 عنوان',r.titles)}${sec('🔁 پایان چرخشی',r.loop_endings)}</div>`}
async function scHist(){const l=await capi('/cx/api/scripts');SC.hist=l;$('#schist').innerHTML=l.length?l.map((p,i)=>{const d=new Date(p.created*1000),k=SCM[p.kind]||['📄',p.kind];
  return `<div class="pcard" onclick="scOpen(${i})"><b>${k[0]} ${cesc(p.title)}</b><div class="muted">${k[1]} · ${d.toLocaleDateString('fa-IR')} ${d.toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'})}</div><div class="row" style="margin-top:6px"><button class="btn sec" onclick="event.stopPropagation();scDel(${p.id})">🗑</button></div></div>`}).join(''):'<div class="empty">هنوز چیزی نساخته‌ای.</div>'}
async function scOpen(i){const p=SC.hist[i];SC.cur={id:p.id,kind:p.kind,result:p.result,input:p.input};if(p.kind==='story'){scMode('story');scStoryReply(p.result);return}if(p.kind==='write'){try{const d=ST_.d||await capi('/cx/api/story');const e=d.episodes.find(x=>x.script_id===p.id);if(e){SC.cur.made=e.made;SC.cur.n=e.n}}catch(e){}}const w=['write','ideas','shorts'].includes(p.kind);scMode(w?'write':'lab');if(!w){$('#sc_txt').value=p.input;scWC()}scDraw();$('#cx_mainwrap').scrollTop=0}
async function scDel(id){if(!confirm('پاک شود؟'))return;await capi('/cx/api/scripts/delete',{id});if(SC.cur&&SC.cur.id===id){SC.cur=null;$('#scres').innerHTML=''}scHist()}

/* ================= similar ================= */
async function simOpen(a){$('#simbody').innerHTML='<div class="empty"><span class="spin"></span> Gemini دارد نگاه می‌کند و شبیه‌ها را می‌گردد…</div>';$('#simdlg').classList.add('open');
  try{const g=await capi('/cx/api/similar',a);if(g.error)throw g.error;
    $('#simbody').innerHTML=`${g.what_fa?`<div class="note info">🤖 ${cesc(g.what_fa)}</div>`:''}
     <label class="f">جست‌وجو در کتابخانه (کلیک)</label><div>${(g.queries||[]).map(q=>`<button class="chip" onclick='$("#simdlg").classList.remove("open");cgo("library");$("#cx_q").value=${cesc(JSON.stringify(q))};search()'>${cesc(q)}</button>`).join('')}</div>
     <label class="f">در اینترنت</label><div class="row" style="margin-top:0"><button class="btn" onclick='$("#simdlg").classList.remove("open");finderGo(${cesc(JSON.stringify(g.web_fa||""))})'>🌐 ${cesc(g.web_fa||'جست‌وجو')}</button>${(g.alt_memes||[]).map(m=>`<button class="chip" onclick='$("#simdlg").classList.remove("open");finderGo(${cesc(JSON.stringify(m))})'>🎭 ${cesc(m)}</button>`).join('')}</div>
     <h3>🗃️ از کتابخانه‌ی خودت <span class="sub">${(g.lib||[]).length} مورد</span></h3>
     <div class="fgrid" id="simgrid">${(g.lib||[]).length?g.lib.map(card).join(''):'<div class="empty">در کتابخانه چیز شبیهی نبود — دکمه‌های اینترنت را بزن.</div>'}</div>`;
    bindLib('#simgrid');loadFacets()}
  catch(e){$('#simbody').innerHTML=`<div class="note bad">${aiErr(e)}</div>`}}

/* ================= smart tagging ================= */
function openAiTag(){$('#aitag').classList.add('open');drawAi(window._sys&&window._sys.ai||{})}
function drawAi(a){const s=window._aiS||{};const todo=s.ai_todo||0;
  $('#aibody').innerHTML=`<div class="row"><span class="badge b-ok">✅ تگ‌خورده: ${fmtN(s.ai_done||0)}</span><span class="badge">⏳ مانده: ${fmtN(todo)}</span><span class="badge">≈ ${Math.ceil(todo/6)} درخواست</span></div>
   ${a.running?`<div class="pbar"><i style="width:${a.total?Math.round(a.done/a.total*100):0}%"></i></div><div class="small"><span class="spin"></span> ${a.done}/${a.total} — <span class="ltr" style="display:inline-block">${cesc(a.current||'')}</span></div><div class="row"><button class="btn sec" onclick="capi('/cx/api/ai/stop',{});ctoast('بعد از دسته‌ی فعلی متوقف می‌شود')">⏹ توقف</button></div>`
   :`<div class="row"><button class="btn hot" onclick="aiStart({})" ${todo?'':'disabled'}>🏷️ تگ زدن همه‌ی تگ‌نخورده‌ها (${fmtN(todo)})</button><button class="btn sec" onclick="aiStart({ids:[...ST.sel],redo:true})" ${ST.sel.size?'':'disabled'}>فقط انتخاب‌شده‌ها (${ST.sel.size})</button><button class="btn sec" onclick="confirm('همه دوباره تگ بخورند؟')&&aiStart({redo:true})">↺ همه از نو</button></div>`}
   ${a.error?`<div class="note bad">${aiErr(a.error)}</div>`:''}`}
async function aiStart(o){const r=await capi('/cx/api/ai/tag',o);if(r.error)return ctoast(r.error==='NO_GEMINI_KEY'?'کلید Gemini وارد نشده':r.error);ctoast('🏷️ شروع شد — پیشرفت در نوار پایین');setTimeout(cpoll,700)}
async function aiOne(id){window._aiReopen=id;await aiStart({ids:[id],redo:true})}
function aiPoll(a){if(a.running)aiPoll._was=true;
  else if(aiPoll._was){aiPoll._was=false;loadFacets();search();ctoast(a.error?'🏷️ تگ هوشمند متوقف شد':'🏷️ تگ هوشمند تمام شد ✅');
    if(window._aiReopen&&$('#cx_drawer').classList.contains('open')&&$('#cx_drawer')._id===window._aiReopen)openItem(window._aiReopen,0);window._aiReopen=null}
  if($('#aitag').classList.contains('open'))drawAi(a)}

/* ================= copyright check ================= */
function crCount(){$('#cr_n').textContent=ST.sel.size?`${ST.sel.size} فایل انتخاب شده`:'⚠ هنوز فایلی انتخاب نکرده‌ای'}
async function crCheck(b){if(!ST.sel.size){crCount();return ctoast('اول در کتابخانه فایل‌های این ویدیو را انتخاب کن (Ctrl+کلیک)')}
  const old=b.innerHTML;b.disabled=true;b.innerHTML='<span class="spin"></span> در حال بررسی…';
  try{const g=await capi('/cx/api/copyright',{ids:[...ST.sel],note:$('#cr_note').value});if(g.error==='NO_SELECTION')throw g.error;
    const ov=g.overall||g.baseline,RF={low:'کم',medium:'متوسط',high:'زیاد'};
    const its=g.items&&g.items.length?g.items:Object.keys(g.names||{}).map(id=>({id:+id,risk:g.labels[id]==='green'?'low':g.labels[id]==='yellow'?'medium':'high'}));
    $('#crres').innerHTML=`<div class="row" style="margin-top:14px"><b>ریسک کلی:</b> <span class="risk ${ov}">${RF[ov]||ov}</span>${g.error?`<span class="muted small">(فقط بر اساس برچسب مجوزها — ${aiErr(g.error)})</span>`:''}</div>
     ${g.verdict_fa?`<p>${cesc(g.verdict_fa)}</p>`:''}
     ${its.map(x=>`<div class="crrow"><span class="ltr" style="text-align:left"><span class="dot ${g.labels[x.id]||''}"></span> ${cesc(g.names[x.id]||x.id)}</span><span class="risk ${x.risk}">${RF[x.risk]||x.risk}</span><span>${cesc(x.reason_fa||'')}${x.action_fa?`<div style="color:var(--teal)">→ ${cesc(x.action_fa)}</div>`:''}</span></div>`).join('')}
     ${g.disclosure_fa?`<div class="note info" style="margin-top:12px">🤖 ${cesc(g.disclosure_fa)}</div>`:''}
     ${(g.tips_fa||[]).length?`<ul>${g.tips_fa.map(x=>`<li>${cesc(x)}</li>`).join('')}</ul>`:''}
     ${g.credits_needed?`<div class="row"><button class="btn sec" onclick="loadCredits(true);$('#cx_mainwrap').scrollTop=0">📜 ساخت Credits همین‌ها</button></div>`:''}`}
  catch(e){$('#crres').innerHTML=`<div class="note bad">${aiErr(e)}</div>`}
  b.disabled=false;b.innerHTML=old}

/* ---------- keyboard ---------- */
$('#cx_q').oninput=()=>{if(ST.view!=='library')cgo('library');goSearch()};$('#cx_sort').onchange=goSearch;$('#cx_mode').onchange=goSearch;
document.addEventListener('keydown',e=>{if(!cxOn())return;const a=document.activeElement.tagName,typing=a==='INPUT'||a==='TEXTAREA'||a==='SELECT';
  if(e.key==='/'&&!typing){e.preventDefault();$('#cx_q').focus();$('#cx_q').select()}
  if((e.key==='f'||e.key==='F'||e.key==='ب')&&!typing&&!e.ctrlKey&&!e.metaKey){e.preventDefault();cgo('finder')}
  if((e.key==='p'||e.key==='P'||e.key==='ح')&&!typing&&!e.ctrlKey&&!e.metaKey){e.preventDefault();cgo('studio')}
  if((e.key==='s'||e.key==='S'||e.key==='س')&&!typing&&!e.ctrlKey&&!e.metaKey){e.preventDefault();cgo('saved')}
  if((e.key==='l'||e.key==='L'||e.key==='م')&&!typing&&!e.ctrlKey&&!e.metaKey){e.preventDefault();cgo('script')}
  if(e.key==='Escape'&&($('#simdlg').classList.contains('open')||$('#aitag').classList.contains('open'))){$('#simdlg').classList.remove('open');$('#aitag').classList.remove('open');return}
  if(e.key==='Escape'){if($('#cx_dl').classList.contains('open'))$('#cx_dl').classList.remove('open');else if($('#cx_drawer').classList.contains('open'))closeD();else if($('#cx_side').classList.contains('open'))ctoggleSide(false)}
  if(e.key==='Enter'&&e.ctrlKey&&$('#cx_drawer').classList.contains('open'))save($('#cx_drawer')._id)});

/* ---------- v10: 🧭 ساخت ویدیو قدم‌به‌قدم (interactive guide over the real app) ---------- */
const G={s:JSON.parse(localStorage.getItem('mv-guide')||'{}')};
if(!G.s.done)G.s.done={};if(!G.s.chk)G.s.chk={};if(G.s.step==null)G.s.step=0;
const GSTEPS=[
 {k:'prep',t:'آماده‌سازی',ic:'🧰',time:'۵ دقیقه (فقط بار اول)',why:'سه چیز لازم است: کلید Gemini برای نوشتن، VoiceStudio برای صدا، و Chrome ربات برای عکس‌های Flow. این‌جا خودکار چک می‌شوند.',
  go:()=>{},auto:'prep',tips:['کلید Gemini را در «⚙️ تنظیمات و کلیدها» بگذار. چند کلید = سهمیه‌ی بیشتر.','VoiceStudio را باز کن، از Model Catalogue موتور VoxCPM2 را نصب کن و دو پروفایل بساز: «راوی» (کلون صدای خودت) و «لومو» (کلون دوم یا صدای خودت با لحن دیگر).','صدای مرجع را با موبایل در اتاق ساکت و ۱۵ تا ۳۰ ثانیه ضبط کن. همان را برای کلون بده.']},
 {k:'idea',t:'ایده و دسته',ic:'💡',time:'۵ دقیقه',why:'دسته‌ها از داده‌ی واقعی چیده شده‌اند: «بقا» ۸۷، «حیوانات» ۸۵، «اقیانوس ماقبل تاریخ» ۸۲. موضوع را خالی بگذاری، بهترین ایده را خودش انتخاب می‌کند.',
  go:()=>{cgo('script');scMode('write');gHi('#wr_cat')},tips:['اگر مطمئن نیستی، «💡 اول ۶ ایده بده» را بزن و یکی را انتخاب کن.','عنوان‌هایی که با «Animals that…» یا یک عدد شروع می‌شوند، در داده‌ها بهتر گرفته‌اند (۱٫۵۵× و ۱٫۲۶×).']},
 {k:'write',t:'نوشتن اسکریپت',ic:'✍️',time:'۳ دقیقه + ۱۰ دقیقه خواندن',why:'نویسنده هر ادعا را با ویکی‌پدیا چک می‌کند. ادعای قرمز (رد شده) نباید در ویدیو بماند.',
  go:()=>{cgo('script');scMode('write');gHi('#wr_act .btn.hot')},auto:'write',tips:['زیر نتیجه، 📈 کنار هر عنوان یعنی امتیاز داده‌ای عنوان. بهترین طول ۳۰ تا ۴۵ حرف است.','اگر «✨ نسخه‌ی بهتر» پیشنهاد شد، مقایسه کن. تصمیم با توست.','متن را یک بار بلند بخوان. هر جا گیر کردی، همان‌جا را ساده کن.']},
 {k:'review',t:'بازبینی',ic:'🔍',time:'۱۰ دقیقه',why:'یک بار نمره با ۷ قانون کانال، و اگر خواستی داوری چندمدلی (🗳). بعد متن نهایی را به «اسکریپت دارم» ببر.',
  go:()=>{cgo('script');if(SC.cur&&SC.cur.kind==='write')gHi('[onclick="wrToLab()"]');else{scMode('lab');gHi('[onclick="scGo(\'review\',this)"]')}},auto:'review',tips:['قلاب باید زیر ۲ ثانیه باشد و جمله‌ی آخر به جمله‌ی اول برگردد (لوپ).','لومو ۲ تا ۳ بار در قاب بیاید، نه بیشتر.','برای مطمئن شدن از فکت‌ها: «🔎 داوری فکت» زیر نتیجه. چند مدل جدا هر خط را با ویکی‌پدیا می‌سنجند؛ قرمزها را با پیشنهادشان عوض کن.']},
 {k:'sb',t:'استوری‌بورد',ic:'🎬',time:'۲ دقیقه',why:'برای هر جمله یک شات می‌سازد، به‌اضافه‌ی برگه‌ی شخصیت و برگه‌ی هر مکان. ربات Flow همین برگه‌ها را مرجع همه‌ی شات‌ها می‌کند تا قهرمان و مکان عوض نشود.',
  go:()=>{cgo('script');scMode('lab');gHi('[onclick="scGo(\'storyboard\',this)"]')},auto:'sb',tips:['در «تنظیمات استوری‌بورد» می‌توانی قهرمان و مکان را خودت تعیین کنی.']},
 {k:'flow',t:'عکس‌ها با ربات Flow',ic:'🤖',time:'۱۵ تا ۲۵ دقیقه (ربات کار می‌کند)',why:'ربات در Chrome خودت اول برگه‌ها را می‌سازد و بعد شات‌ها را با برگه‌ها به‌عنوان عکس مرجع. فقط عکس است و کردیت ویدیو خرج نمی‌شود.',
  go:()=>{gNeedSB()&&(fbOpen(),setTimeout(()=>gHi('#fbbox'),400))},auto:'flow',tips:['«عکس برای هر شات: ۲» و تیک «⭐ صبر کن تا بهترین را انتخاب کنم» کیفیت را خیلی بالا می‌برد.','روی بهترین عکس هر شات کلیک کن تا ⭐ بگیرد. همان در تدوین اولیه استفاده می‌شود.','بعد از ساخت «🧐 چک کیفیت عکس‌ها» را بزن: Gemini هر شات را با برگه‌ی شخصیت و مکان مقایسه می‌کند، بهترین را ⭐ می‌زند و ضعیف‌ها را برای ساخت دوباره نشان می‌دهد.']},
 {k:'voice',t:'صدا',ic:'🎙',time:'۱۰ تا ۲۰ دقیقه',why:'VoiceStudio باز باشد کافی است: «🎙 ساخت صدا با VoiceStudio» هر جمله را با پروفایل و لحن خودش می‌سازد، با Whisper گوش می‌دهد و صدای کامل را تحویل می‌دهد.',
  go:()=>{gNeedSB()&&gOpenEd()},auto:'voice',tips:['اگر خودت دوبله می‌کنی: با موبایل ضبط کن و با «🎙 انتخاب فایل صدا» بده.','چانک‌های «مشکوک» را با «🔁 فقط چانک‌های مشکوک دوباره» درست کن.']},
 {k:'cut',t:'تدوین اولیه',ic:'🎞',time:'۳ دقیقه',why:'عکس‌ها سر کلمه‌ها بریده می‌شوند، زوم آهسته، زیرنویس SRT، افکت‌ها، بلندی −14 LUFS و یک پیش‌نمایش MP4.',
  go:()=>{gNeedSB()&&gOpenEd('[onclick="edBuild(this)"]')},auto:'cut',tips:['هدف‌ها از ۱۲ ویدیوی برتر: حدود ۴۸ ثانیه، حدود ۲۲۰ کلمه در دقیقه، حدود ۲۰ کات در دقیقه.','شاتِ زیر ۸۰٪ در جدول «بررسی صدا» یعنی جمله کامل گفته نشده.']},
 {k:'edit',t:'ادیت نهایی (Premiere + After Effects)',ic:'🎨',time:'۴۵ تا ۹۰ دقیقه',why:'تدوین اولیه اسکلت کار است؛ این‌جا جان می‌گیرد. موارد را تیک بزن:',
  go:()=>{gNeedSB()&&gOpenEd()},chk:['roughcut.xml را از همان پوشه در Premiere ایمپورت کردم (File › Import)','captions.srt را گذاشتم: یک کلمه‌ی درشت، وسط کادر، نه پایین (منطقه‌ی امن)','۲ تا ۳ حضور لومو را با After Effects ساختم','میم‌ها از «🎭 میم برای هر خط»، هر کدام چند ثانیه','۲ ثانیه‌ی اول یک تصویر غیرمنتظره دارد (قلاب)','پایان به شروع برمی‌گردد (لوپ)','خروجی 1080×1920، H.264، بلندی −14 LUFS'],tips:['در Premiere: Sequence › Auto Reframe لازم نیست، کادر از قبل 9:16 است.']},
 {k:'up',t:'آپلود',ic:'🚀',time:'۱۰ دقیقه',why:'آخرین قدم‌ها برای این‌که ویدیو هم دیده شود و هم مشکل قانونی نداشته باشد:',
  go:()=>{gNeedSB()&&gOpenEd('#up_box')},auto:'up',chk:['«✅ چک قبل از آپلود» را دیدم و قرمزها را درست کردم','«🚀 بسته‌ی آپلود» را ساختم: عنوان (📈 بالاترین)، توضیحات با منابع و Credits، تگ‌ها','در YouTube Studio تیک «Altered or synthetic content» را زدم','کامنت سنجاق‌شده از زبان لومو گذاشتم','در «📖 داستان لومو» تیک «ساختم/منتشر شد» را زدم (لومو و STATE به‌روز می‌شوند)'],tips:['آپلود خودکار عمداً نداریم (ریسک حساب و قانون افشای هوش مصنوعی).','همه‌چیز در فایل upload.txt کنار تدوین اولیه هم ذخیره می‌شود.','بعد از چند ویدیو، «📈 آمار کانال» در تب «📖 داستان لومو» را ببین؛ بعد از ۱۵ ویدیو می‌گوید چه چیزی در کانال خودت جواب می‌دهد.']},
];
function cgSave(){localStorage.setItem('mv-guide',JSON.stringify(G.s))}
function gHi(sel){const e=typeof sel==='string'?document.querySelector(sel):sel;if(!e){ctoast('این بخش هنوز روی صفحه نیست؛ قدم قبلی را تمام کن');return false}
  e.scrollIntoView({behavior:'smooth',block:'center'});e.classList.remove('g-hi');void e.offsetWidth;e.classList.add('g-hi');setTimeout(()=>e.classList.remove('g-hi'),6500);
  setTimeout(()=>{const g=$('#cx_guide');if(!g||G.s.min)return;const a=e.getBoundingClientRect(),b=g.getBoundingClientRect();if(a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top){G.s.min=1;cgSave();gDraw()}},700);return true}
function gNeedSB(){if(SC.cur&&SC.cur.kind==='storyboard'&&$('#fbbox')){if($('#scres').style.display==='none')scMode('lab');if(ST.view!=='script'){cgo('script');setTimeout(()=>GSTEPS[G.s.step].go(),600);return false}return true}
  if(G.s.sb){cgo('script');capi('/cx/api/scripts').then(l=>{SC.hist=l;const i=l.findIndex(p=>p.id===G.s.sb);if(i<0)return ctoast('استوری‌بورد این قسمت را از «📚 تاریخچه» باز کن');scOpen(i);setTimeout(()=>GSTEPS[G.s.step].go(),700)}).catch(()=>{});return false}
  ctoast('اول قدم «🎬 استوری‌بورد» را انجام بده');return false}
function gOpenEd(sel){const d=$('#ed_det');if(d){d.open=true;ED.open=true}setTimeout(()=>gHi(sel||'#ed_det'),300)}
async function gPrep(){const out=[];try{const k=await capi('/cx/api/keys');out.push([(k.keys||[]).length>0,'کلید Gemini',(k.keys||[]).length?(k.keys.length+' کلید'):'در تنظیمات بگذار'])}catch(e){}
  try{const v=await capi('/cx/api/vs/status');out.push([v.online,'VoiceStudio',v.online?'وصل است':'باز نیست (پورت 3900)']);out.push([!!v.narrator,'پروفایل صدای راوی',v.narrator?'انتخاب شده':'در کارت 🎞 انتخاب می‌شود'])}catch(e){}
  try{const f=await capi('/cx/api/flow/state');out.push([!!(f.chrome&&f.chrome.path),'Chrome برای ربات Flow',f.chrome&&f.chrome.path?'پیدا شد':'Chrome را نصب کن'])}catch(e){}
  G.prep=out;if(out.length&&out.every(x=>x[0]))gDone('prep');gDraw()}
function gDone(k,id){const i=GSTEPS.findIndex(s=>s.k===k);let ch=false;if(id){if(k==='write')G.s.write=id;if(k==='sb'){ch=G.s.sb!==id;G.s.sb=id}}
  /* reaching a later stage also completes the earlier automatic ones (checklist steps and the set-up check stay manual) */
  GSTEPS.forEach((s,j)=>{if((j===i||(j<i&&!s.chk&&s.k!=='prep'))&&!G.s.done[s.k]){G.s.done[s.k]=Date.now();ch=true}});
  if(!ch)return;const cur=G.s.step;
  if(G.s.done[GSTEPS[cur].k]){const nx=GSTEPS.findIndex((s,j)=>j>=1&&!G.s.done[s.k]);if(nx>=0&&nx!==cur){G.s.step=nx;if(G.s.open)ctoast('✅ '+GSTEPS[cur].t+' — قدم بعد: '+GSTEPS[nx].t)}}
  cgSave();gDraw()}
function gGo(i,silent){G.s.step=i;cgSave();gDraw();if(!silent)GSTEPS[i].go()}
function gChk(i,j,on){G.s.chk[i+'_'+j]=on;const s=GSTEPS[i];if(s.chk.every((_,q)=>G.s.chk[i+'_'+q]))gDone(s.k);cgSave();gDraw()}
function guideOpen(){G.s.open=1;cgSave();gDraw();if(G.s.step===0)gPrep()}
function guideClose(){G.s.open=0;cgSave();gDraw()}
function guideNew(){if(!confirm('قسمت تازه شروع شود؟ (تیک‌های این قسمت پاک می‌شود)'))return;const keep=!!G.s.done.prep;G.s={done:keep?{prep:1}:{},chk:{},step:keep?1:0,open:1};cgSave();gDraw()}
function gDraw(){let el=$('#cx_guide');if(!el){el=document.createElement('div');el.id='cx_guide';(document.getElementById('cx')||document.body).appendChild(el)}
  if(!G.s.open){el.style.display='none';return}el.style.display='';const i=G.s.step,s=GSTEPS[i],n=GSTEPS.filter(x=>G.s.done[x.k]).length,pct=Math.round(n*100/GSTEPS.length);
  el.innerHTML=`<div class="g-h"><b>🧭 ساخت ویدیو قدم‌به‌قدم</b><span class="muted small">${n}/${GSTEPS.length}</span><span style="flex:1"></span><button class="g-x" title="کوچک کن" onclick="G.s.min=!G.s.min;cgSave();gDraw()">${G.s.min?'▴':'▾'}</button><button class="g-x" onclick="guideClose()">✕</button></div>
   <div class="g-bar"><i style="width:${pct}%"></i></div>
   ${G.s.min?`<div class="small" style="padding:8px 12px">${s.ic} ${cesc(s.t)} <a style="cursor:pointer" onclick="G.s.min=0;cgSave();gDraw()">باز کن</a></div>`:`
   <div class="g-b"><div class="g-step"><span class="g-n">${i+1}</span><b>${s.ic} ${cesc(s.t)}</b> ${G.s.done[s.k]?'<span class="badge b-ok" style="justify-self:start;width:auto">✅ انجام شد</span>':''}<div class="muted small">⏱ ${cesc(s.time)}</div></div>
    <div class="small" style="line-height:1.9;margin:6px 0">${cesc(s.why)}</div>
    ${s.k==='prep'?`<div>${(G.prep||[]).map(x=>`<div class="small">${x[0]?'✅':'⚠️'} ${cesc(x[1])} <span class="muted">— ${cesc(x[2])}</span></div>`).join('')||'<span class="small"><span class="spin"></span> چک…</span>'}<button class="btn sec" style="margin-top:6px" onclick="gPrep()">🔄 دوباره چک کن</button></div>`:''}
    ${s.chk?s.chk.map((c,j)=>`<label class="chk small" style="margin:3px 0"><input type="checkbox" ${G.s.chk[i+'_'+j]?'checked':''} onchange="gChk(${i},${j},this.checked)"> <span>${cesc(c)}</span></label>`).join(''):''}
    <div class="row" style="gap:6px;margin-top:8px">${s.k!=='prep'?`<button class="btn hot" onclick="GSTEPS[${i}].go()">👉 نشانم بده</button>`:''}${!G.s.done[s.k]?`<button class="btn sec" onclick="gDone('${s.k}')">✓ انجام دادم</button>`:''}${i<GSTEPS.length-1?`<button class="btn sec" onclick="gGo(${i+1},1)">بعدی ›</button>`:''}</div>
    ${(s.tips||[]).length?`<details style="margin-top:8px" open><summary class="small" style="cursor:pointer">💡 نکته‌ها</summary>${s.tips.map(t=>`<div class="small muted" style="margin:4px 0;line-height:1.8">• ${cesc(t)}</div>`).join('')}</details>`:''}
    ${n===GSTEPS.length?`<div class="note info" style="margin-top:8px">🎉 این قسمت کامل شد! <button class="btn sec" onclick="guideNew()">🔁 قسمت بعدی</button></div>`:''}</div>
   <div class="g-list">${GSTEPS.map((x,j)=>`<a class="${j===i?'on':''}" onclick="gGo(${j},1)" title="${cesc(x.time)}">${G.s.done[x.k]?'✅':x.ic}<span>${cesc(x.t)}</span></a>`).join('')}</div>
   <div class="g-f"><a onclick="guideNew()">قسمت تازه</a></div>`}`}
/* auto-detection: hooks on the existing drawers (they keep working exactly as before) */
(function(){const _sc=scDraw;scDraw=function(){_sc.apply(this,arguments);try{const c=SC.cur;if(!c)return;
   if(c.kind==='write'){gDone('idea');gDone('write',c.id)}
   if(c.kind==='review'){gDone('review')}
   if(c.kind==='storyboard'){gDone('review');gDone('sb',c.id)}}catch(e){}};
 const _fb=fbDraw;fbDraw=function(o){_fb.apply(this,arguments);try{const j=o&&o.job;if(j&&!o.running&&SC.cur&&String(j.source_id)===String(SC.cur.id)&&(j.items||[]).some(x=>x.status==='done')&&o.status==='done')gDone('flow')}catch(e){}};
 const _ed=edDraw;edDraw=function(o){_ed.apply(this,arguments);try{if(o.have_img&&o.have_img>=Math.max(1,o.shots-1))gDone('flow');if(o.voice)gDone('voice');if(o.result)gDone('cut')}catch(e){}};})();
setTimeout(()=>{gDraw();if(G.s.open&&G.s.step===0)gPrep();},300);

CX.boot=()=>{setThemeBtn();loadBM().then(()=>{if(ST.view==='finder'&&F.plan)drawFinder()});loadFacets();search();cpoll()};

/* ---- exports */
  Object.defineProperty(window, 'BM', { get: () => BM, set: v => { BM = v; }, configurable: true });
  Object.defineProperty(window, 'BT', { get: () => BT, set: v => { BT = v; }, configurable: true });
  Object.defineProperty(window, 'CS', { get: () => CS, set: v => { CS = v; }, configurable: true });
  Object.defineProperty(window, 'CX', { get: () => CX, set: v => { CX = v; }, configurable: true });
  Object.defineProperty(window, 'CX_HTML', { get: () => CX_HTML, set: v => { CX_HTML = v; }, configurable: true });
  Object.defineProperty(window, 'ED', { get: () => ED, set: v => { ED = v; }, configurable: true });
  Object.defineProperty(window, 'EDERR', { get: () => EDERR, set: v => { EDERR = v; }, configurable: true });
  Object.defineProperty(window, 'F', { get: () => F, set: v => { F = v; }, configurable: true });
  Object.defineProperty(window, 'FB', { get: () => FB, set: v => { FB = v; }, configurable: true });
  Object.defineProperty(window, 'FBS', { get: () => FBS, set: v => { FBS = v; }, configurable: true });
  Object.defineProperty(window, 'FBST', { get: () => FBST, set: v => { FBST = v; }, configurable: true });
  Object.defineProperty(window, 'FST', { get: () => FST, set: v => { FST = v; }, configurable: true });
  Object.defineProperty(window, 'G', { get: () => G, set: v => { G = v; }, configurable: true });
  Object.defineProperty(window, 'GSTEPS', { get: () => GSTEPS, set: v => { GSTEPS = v; }, configurable: true });
  Object.defineProperty(window, 'KINDS', { get: () => KINDS, set: v => { KINDS = v; }, configurable: true });
  Object.defineProperty(window, 'LICS', { get: () => LICS, set: v => { LICS = v; }, configurable: true });
  Object.defineProperty(window, 'PH', { get: () => PH, set: v => { PH = v; }, configurable: true });
  Object.defineProperty(window, 'PK', { get: () => PK, set: v => { PK = v; }, configurable: true });
  Object.defineProperty(window, 'SC', { get: () => SC, set: v => { SC = v; }, configurable: true });
  Object.defineProperty(window, 'SCK', { get: () => SCK, set: v => { SCK = v; }, configurable: true });
  Object.defineProperty(window, 'SHELVES', { get: () => SHELVES, set: v => { SHELVES = v; }, configurable: true });
  Object.defineProperty(window, 'SPK', { get: () => SPK, set: v => { SPK = v; }, configurable: true });
  Object.defineProperty(window, 'SRCN', { get: () => SRCN, set: v => { SRCN = v; }, configurable: true });
  Object.defineProperty(window, 'ST', { get: () => ST, set: v => { ST = v; }, configurable: true });
  Object.defineProperty(window, 'ST_', { get: () => ST_, set: v => { ST_ = v; }, configurable: true });
  Object.defineProperty(window, 'SX', { get: () => SX, set: v => { SX = v; }, configurable: true });
  Object.defineProperty(window, 'TONE', { get: () => TONE, set: v => { TONE = v; }, configurable: true });
  Object.defineProperty(window, 'VIEWT', { get: () => VIEWT, set: v => { VIEWT = v; }, configurable: true });
  Object.defineProperty(window, 'VSERR', { get: () => VSERR, set: v => { VSERR = v; }, configurable: true });
  Object.defineProperty(window, 'WR', { get: () => WR, set: v => { WR = v; }, configurable: true });
  Object.defineProperty(window, '_arr', { get: () => _arr, set: v => { _arr = v; }, configurable: true });
  Object.defineProperty(window, '_aud', { get: () => _aud, set: v => { _aud = v; }, configurable: true });
  Object.defineProperty(window, '_deb', { get: () => _deb, set: v => { _deb = v; }, configurable: true });
  Object.defineProperty(window, 'aiErr', { get: () => aiErr, set: v => { aiErr = v; }, configurable: true });
  Object.defineProperty(window, 'aiOne', { get: () => aiOne, set: v => { aiOne = v; }, configurable: true });
  Object.defineProperty(window, 'aiPoll', { get: () => aiPoll, set: v => { aiPoll = v; }, configurable: true });
  Object.defineProperty(window, 'aiStart', { get: () => aiStart, set: v => { aiStart = v; }, configurable: true });
  Object.defineProperty(window, 'bcard', { get: () => bcard, set: v => { bcard = v; }, configurable: true });
  Object.defineProperty(window, 'bdl', { get: () => bdl, set: v => { bdl = v; }, configurable: true });
  Object.defineProperty(window, 'beatsHtml', { get: () => beatsHtml, set: v => { beatsHtml = v; }, configurable: true });
  Object.defineProperty(window, 'bindHover', { get: () => bindHover, set: v => { bindHover = v; }, configurable: true });
  Object.defineProperty(window, 'bindLib', { get: () => bindLib, set: v => { bindLib = v; }, configurable: true });
  Object.defineProperty(window, 'bmToggle', { get: () => bmToggle, set: v => { bmToggle = v; }, configurable: true });
  Object.defineProperty(window, 'bplay', { get: () => bplay, set: v => { bplay = v; }, configurable: true });
  Object.defineProperty(window, 'btDraw', { get: () => btDraw, set: v => { btDraw = v; }, configurable: true });
  Object.defineProperty(window, 'btOpen', { get: () => btOpen, set: v => { btOpen = v; }, configurable: true });
  Object.defineProperty(window, 'btPoll', { get: () => btPoll, set: v => { btPoll = v; }, configurable: true });
  Object.defineProperty(window, 'btResume', { get: () => btResume, set: v => { btResume = v; }, configurable: true });
  Object.defineProperty(window, 'btStart', { get: () => btStart, set: v => { btStart = v; }, configurable: true });
  Object.defineProperty(window, 'btStop', { get: () => btStop, set: v => { btStop = v; }, configurable: true });
  Object.defineProperty(window, 'bulk', { get: () => bulk, set: v => { bulk = v; }, configurable: true });
  Object.defineProperty(window, 'cact', { get: () => cact, set: v => { cact = v; }, configurable: true });
  Object.defineProperty(window, 'cameoHtml', { get: () => cameoHtml, set: v => { cameoHtml = v; }, configurable: true });
  Object.defineProperty(window, 'capi', { get: () => capi, set: v => { capi = v; }, configurable: true });
  Object.defineProperty(window, 'card', { get: () => card, set: v => { card = v; }, configurable: true });
  Object.defineProperty(window, 'cesc', { get: () => cesc, set: v => { cesc = v; }, configurable: true });
  Object.defineProperty(window, 'cgSave', { get: () => cgSave, set: v => { cgSave = v; }, configurable: true });
  Object.defineProperty(window, 'cgo', { get: () => cgo, set: v => { cgo = v; }, configurable: true });
  Object.defineProperty(window, 'cl', { get: () => cl, set: v => { cl = v; }, configurable: true });
  Object.defineProperty(window, 'claimsHtml', { get: () => claimsHtml, set: v => { claimsHtml = v; }, configurable: true });
  Object.defineProperty(window, 'closeD', { get: () => closeD, set: v => { closeD = v; }, configurable: true });
  Object.defineProperty(window, 'closeFinder', { get: () => closeFinder, set: v => { closeFinder = v; }, configurable: true });
  Object.defineProperty(window, 'copyTxt', { get: () => copyTxt, set: v => { copyTxt = v; }, configurable: true });
  Object.defineProperty(window, 'cpoll', { get: () => cpoll, set: v => { cpoll = v; }, configurable: true });
  Object.defineProperty(window, 'crCheck', { get: () => crCheck, set: v => { crCheck = v; }, configurable: true });
  Object.defineProperty(window, 'crCount', { get: () => crCount, set: v => { crCount = v; }, configurable: true });
  Object.defineProperty(window, 'csvC', { get: () => csvC, set: v => { csvC = v; }, configurable: true });
  Object.defineProperty(window, 'ctoast', { get: () => ctoast, set: v => { ctoast = v; }, configurable: true });
  Object.defineProperty(window, 'ctoggleSide', { get: () => ctoggleSide, set: v => { ctoggleSide = v; }, configurable: true });
  Object.defineProperty(window, 'cxEpisode', { get: () => cxEpisode, set: v => { cxEpisode = v; }, configurable: true });
  Object.defineProperty(window, 'cxGo', { get: () => cxGo, set: v => { cxGo = v; }, configurable: true });
  Object.defineProperty(window, 'cxOn', { get: () => cxOn, set: v => { cxOn = v; }, configurable: true });
  Object.defineProperty(window, 'cxTabOf', { get: () => cxTabOf, set: v => { cxTabOf = v; }, configurable: true });
  Object.defineProperty(window, 'dashMsg', { get: () => dashMsg, set: v => { dashMsg = v; }, configurable: true });
  Object.defineProperty(window, 'dashOpen', { get: () => dashOpen, set: v => { dashOpen = v; }, configurable: true });
  Object.defineProperty(window, 'dashPick', { get: () => dashPick, set: v => { dashPick = v; }, configurable: true });
  Object.defineProperty(window, 'dashTheme', { get: () => dashTheme, set: v => { dashTheme = v; }, configurable: true });
  Object.defineProperty(window, 'dashVer', { get: () => dashVer, set: v => { dashVer = v; }, configurable: true });
  Object.defineProperty(window, 'delPrompt', { get: () => delPrompt, set: v => { delPrompt = v; }, configurable: true });
  Object.defineProperty(window, 'dlFile', { get: () => dlFile, set: v => { dlFile = v; }, configurable: true });
  Object.defineProperty(window, 'dlR', { get: () => dlR, set: v => { dlR = v; }, configurable: true });
  Object.defineProperty(window, 'doDl', { get: () => doDl, set: v => { doDl = v; }, configurable: true });
  Object.defineProperty(window, 'drawAi', { get: () => drawAi, set: v => { drawAi = v; }, configurable: true });
  Object.defineProperty(window, 'drawBulk', { get: () => drawBulk, set: v => { drawBulk = v; }, configurable: true });
  Object.defineProperty(window, 'drawFinder', { get: () => drawFinder, set: v => { drawFinder = v; }, configurable: true });
  Object.defineProperty(window, 'drawIdeas', { get: () => drawIdeas, set: v => { drawIdeas = v; }, configurable: true });
  Object.defineProperty(window, 'drawJokes', { get: () => drawJokes, set: v => { drawJokes = v; }, configurable: true });
  Object.defineProperty(window, 'drawMatch', { get: () => drawMatch, set: v => { drawMatch = v; }, configurable: true });
  Object.defineProperty(window, 'drawNav', { get: () => drawNav, set: v => { drawNav = v; }, configurable: true });
  Object.defineProperty(window, 'drawPackCard', { get: () => drawPackCard, set: v => { drawPackCard = v; }, configurable: true });
  Object.defineProperty(window, 'drawPacks', { get: () => drawPacks, set: v => { drawPacks = v; }, configurable: true });
  Object.defineProperty(window, 'drawRes', { get: () => drawRes, set: v => { drawRes = v; }, configurable: true });
  Object.defineProperty(window, 'drawReview', { get: () => drawReview, set: v => { drawReview = v; }, configurable: true });
  Object.defineProperty(window, 'drawSB', { get: () => drawSB, set: v => { drawSB = v; }, configurable: true });
  Object.defineProperty(window, 'drawSelBar', { get: () => drawSelBar, set: v => { drawSelBar = v; }, configurable: true });
  Object.defineProperty(window, 'drawShelves', { get: () => drawShelves, set: v => { drawShelves = v; }, configurable: true });
  Object.defineProperty(window, 'drawShorts', { get: () => drawShorts, set: v => { drawShorts = v; }, configurable: true });
  Object.defineProperty(window, 'drawSrc', { get: () => drawSrc, set: v => { drawSrc = v; }, configurable: true });
  Object.defineProperty(window, 'drawSys', { get: () => drawSys, set: v => { drawSys = v; }, configurable: true });
  Object.defineProperty(window, 'drawWrite', { get: () => drawWrite, set: v => { drawWrite = v; }, configurable: true });
  Object.defineProperty(window, 'edBuild', { get: () => edBuild, set: v => { edBuild = v; }, configurable: true });
  Object.defineProperty(window, 'edDraw', { get: () => edDraw, set: v => { edDraw = v; }, configurable: true });
  Object.defineProperty(window, 'edPoll', { get: () => edPoll, set: v => { edPoll = v; }, configurable: true });
  Object.defineProperty(window, 'edVoice', { get: () => edVoice, set: v => { edVoice = v; }, configurable: true });
  Object.defineProperty(window, 'expMatch', { get: () => expMatch, set: v => { expMatch = v; }, configurable: true });
  Object.defineProperty(window, 'expSB', { get: () => expSB, set: v => { expSB = v; }, configurable: true });
  Object.defineProperty(window, 'expVox', { get: () => expVox, set: v => { expVox = v; }, configurable: true });
  Object.defineProperty(window, 'expWrite', { get: () => expWrite, set: v => { expWrite = v; }, configurable: true });
  Object.defineProperty(window, 'factBar', { get: () => factBar, set: v => { factBar = v; }, configurable: true });
  Object.defineProperty(window, 'factJuryHtml', { get: () => factJuryHtml, set: v => { factJuryHtml = v; }, configurable: true });
  Object.defineProperty(window, 'favItem', { get: () => favItem, set: v => { favItem = v; }, configurable: true });
  Object.defineProperty(window, 'fbAct', { get: () => fbAct, set: v => { fbAct = v; }, configurable: true });
  Object.defineProperty(window, 'fbChrome', { get: () => fbChrome, set: v => { fbChrome = v; }, configurable: true });
  Object.defineProperty(window, 'fbCount', { get: () => fbCount, set: v => { fbCount = v; }, configurable: true });
  Object.defineProperty(window, 'fbCountTxt', { get: () => fbCountTxt, set: v => { fbCountTxt = v; }, configurable: true });
  Object.defineProperty(window, 'fbDraw', { get: () => fbDraw, set: v => { fbDraw = v; }, configurable: true });
  Object.defineProperty(window, 'fbEnvs', { get: () => fbEnvs, set: v => { fbEnvs = v; }, configurable: true });
  Object.defineProperty(window, 'fbGemSet', { get: () => fbGemSet, set: v => { fbGemSet = v; }, configurable: true });
  Object.defineProperty(window, 'fbGemSetup', { get: () => fbGemSetup, set: v => { fbGemSetup = v; }, configurable: true });
  Object.defineProperty(window, 'fbLoop', { get: () => fbLoop, set: v => { fbLoop = v; }, configurable: true });
  Object.defineProperty(window, 'fbOpen', { get: () => fbOpen, set: v => { fbOpen = v; }, configurable: true });
  Object.defineProperty(window, 'fbPick', { get: () => fbPick, set: v => { fbPick = v; }, configurable: true });
  Object.defineProperty(window, 'fbPoll', { get: () => fbPoll, set: v => { fbPoll = v; }, configurable: true });
  Object.defineProperty(window, 'fbPrompts', { get: () => fbPrompts, set: v => { fbPrompts = v; }, configurable: true });
  Object.defineProperty(window, 'fbQC', { get: () => fbQC, set: v => { fbQC = v; }, configurable: true });
  Object.defineProperty(window, 'fbDOv', { get: () => fbDOv, set: v => { fbDOv = v; }, configurable: true });
  Object.defineProperty(window, 'fbDrop', { get: () => fbDrop, set: v => { fbDrop = v; }, configurable: true });
  Object.defineProperty(window, 'fbManPick', { get: () => fbManPick, set: v => { fbManPick = v; }, configurable: true });
  Object.defineProperty(window, 'fbManSend', { get: () => fbManSend, set: v => { fbManSend = v; }, configurable: true });
  Object.defineProperty(window, 'fbManDone', { get: () => fbManDone, set: v => { fbManDone = v; }, configurable: true });
  Object.defineProperty(window, 'fbXCard', { get: () => fbXCard, set: v => { fbXCard = v; }, configurable: true });
  Object.defineProperty(window, 'fbXray', { get: () => fbXray, set: v => { fbXray = v; }, configurable: true });
  Object.defineProperty(window, 'fbXDirs', { get: () => fbXDirs, set: v => { fbXDirs = v; }, configurable: true });
  Object.defineProperty(window, 'fbExport', { get: () => fbExport, set: v => { fbExport = v; }, configurable: true });
  Object.defineProperty(window, 'fbXLoop', { get: () => fbXLoop, set: v => { fbXLoop = v; }, configurable: true });
  Object.defineProperty(window, 'fbQcBar', { get: () => fbQcBar, set: v => { fbQcBar = v; }, configurable: true });
  Object.defineProperty(window, 'fbQcItem', { get: () => fbQcItem, set: v => { fbQcItem = v; }, configurable: true });
  Object.defineProperty(window, 'fbQcLoop', { get: () => fbQcLoop, set: v => { fbQcLoop = v; }, configurable: true });
  Object.defineProperty(window, 'fbQcScore', { get: () => fbQcScore, set: v => { fbQcScore = v; }, configurable: true });
  Object.defineProperty(window, 'fbRedo', { get: () => fbRedo, set: v => { fbRedo = v; }, configurable: true });
  Object.defineProperty(window, 'fbStart', { get: () => fbStart, set: v => { fbStart = v; }, configurable: true });
  Object.defineProperty(window, 'fdl', { get: () => fdl, set: v => { fdl = v; }, configurable: true });
  Object.defineProperty(window, 'fdlSel', { get: () => fdlSel, set: v => { fdlSel = v; }, configurable: true });
  Object.defineProperty(window, 'finderGo', { get: () => finderGo, set: v => { finderGo = v; }, configurable: true });
  Object.defineProperty(window, 'flowBtn', { get: () => flowBtn, set: v => { flowBtn = v; }, configurable: true });
  Object.defineProperty(window, 'fmtB', { get: () => fmtB, set: v => { fmtB = v; }, configurable: true });
  Object.defineProperty(window, 'fmtD', { get: () => fmtD, set: v => { fmtD = v; }, configurable: true });
  Object.defineProperty(window, 'fmtN', { get: () => fmtN, set: v => { fmtN = v; }, configurable: true });
  Object.defineProperty(window, 'fmtV', { get: () => fmtV, set: v => { fmtV = v; }, configurable: true });
  Object.defineProperty(window, 'fsearch', { get: () => fsearch, set: v => { fsearch = v; }, configurable: true });
  Object.defineProperty(window, 'fselect', { get: () => fselect, set: v => { fselect = v; }, configurable: true });
  Object.defineProperty(window, 'gChk', { get: () => gChk, set: v => { gChk = v; }, configurable: true });
  Object.defineProperty(window, 'gDone', { get: () => gDone, set: v => { gDone = v; }, configurable: true });
  Object.defineProperty(window, 'gDraw', { get: () => gDraw, set: v => { gDraw = v; }, configurable: true });
  Object.defineProperty(window, 'gGo', { get: () => gGo, set: v => { gGo = v; }, configurable: true });
  Object.defineProperty(window, 'gHi', { get: () => gHi, set: v => { gHi = v; }, configurable: true });
  Object.defineProperty(window, 'gNeedSB', { get: () => gNeedSB, set: v => { gNeedSB = v; }, configurable: true });
  Object.defineProperty(window, 'gOpenEd', { get: () => gOpenEd, set: v => { gOpenEd = v; }, configurable: true });
  Object.defineProperty(window, 'gPrep', { get: () => gPrep, set: v => { gPrep = v; }, configurable: true });
  Object.defineProperty(window, 'guideClose', { get: () => guideClose, set: v => { guideClose = v; }, configurable: true });
  Object.defineProperty(window, 'guideNew', { get: () => guideNew, set: v => { guideNew = v; }, configurable: true });
  Object.defineProperty(window, 'guideOpen', { get: () => guideOpen, set: v => { guideOpen = v; }, configurable: true });
  Object.defineProperty(window, 'hoverPlay', { get: () => hoverPlay, set: v => { hoverPlay = v; }, configurable: true });
  Object.defineProperty(window, 'juryHtml', { get: () => juryHtml, set: v => { juryHtml = v; }, configurable: true });
  Object.defineProperty(window, 'kStat', { get: () => kStat, set: v => { kStat = v; }, configurable: true });
  Object.defineProperty(window, 'libTitle', { get: () => libTitle, set: v => { libTitle = v; }, configurable: true });
  Object.defineProperty(window, 'licBadge', { get: () => licBadge, set: v => { licBadge = v; }, configurable: true });
  Object.defineProperty(window, 'lintHtml', { get: () => lintHtml, set: v => { lintHtml = v; }, configurable: true });
  Object.defineProperty(window, 'loadBM', { get: () => loadBM, set: v => { loadBM = v; }, configurable: true });
  Object.defineProperty(window, 'loadCredits', { get: () => loadCredits, set: v => { loadCredits = v; }, configurable: true });
  Object.defineProperty(window, 'loadFacets', { get: () => loadFacets, set: v => { loadFacets = v; }, configurable: true });
  Object.defineProperty(window, 'loadHist', { get: () => loadHist, set: v => { loadHist = v; }, configurable: true });
  Object.defineProperty(window, 'loadPacks', { get: () => loadPacks, set: v => { loadPacks = v; }, configurable: true });
  Object.defineProperty(window, 'loadSaved', { get: () => loadSaved, set: v => { loadSaved = v; }, configurable: true });
  Object.defineProperty(window, 'mdLoad', { get: () => mdLoad, set: v => { mdLoad = v; }, configurable: true });
  Object.defineProperty(window, 'mineAdd', { get: () => mineAdd, set: v => { mineAdd = v; }, configurable: true });
  Object.defineProperty(window, 'mineUpload', { get: () => mineUpload, set: v => { mineUpload = v; }, configurable: true });
  Object.defineProperty(window, 'mini', { get: () => mini, set: v => { mini = v; }, configurable: true });
  Object.defineProperty(window, 'one', { get: () => one, set: v => { one = v; }, configurable: true });
  Object.defineProperty(window, 'openAiTag', { get: () => openAiTag, set: v => { openAiTag = v; }, configurable: true });
  Object.defineProperty(window, 'openCredits', { get: () => openCredits, set: v => { openCredits = v; }, configurable: true });
  Object.defineProperty(window, 'openDl', { get: () => openDl, set: v => { openDl = v; }, configurable: true });
  Object.defineProperty(window, 'openFamous1', { get: () => openFamous1, set: v => { openFamous1 = v; }, configurable: true });
  Object.defineProperty(window, 'openFinder', { get: () => openFinder, set: v => { openFinder = v; }, configurable: true });
  Object.defineProperty(window, 'openItem', { get: () => openItem, set: v => { openItem = v; }, configurable: true });
  Object.defineProperty(window, 'openPack', { get: () => openPack, set: v => { openPack = v; }, configurable: true });
  Object.defineProperty(window, 'openPackId', { get: () => openPackId, set: v => { openPackId = v; }, configurable: true });
  Object.defineProperty(window, 'openPrompt', { get: () => openPrompt, set: v => { openPrompt = v; }, configurable: true });
  Object.defineProperty(window, 'openSettings', { get: () => openSettings, set: v => { openSettings = v; }, configurable: true });
  Object.defineProperty(window, 'packInstall', { get: () => packInstall, set: v => { packInstall = v; }, configurable: true });
  Object.defineProperty(window, 'packOf', { get: () => packOf, set: v => { packOf = v; }, configurable: true });
  Object.defineProperty(window, 'packPoll', { get: () => packPoll, set: v => { packPoll = v; }, configurable: true });
  Object.defineProperty(window, 'packStop', { get: () => packStop, set: v => { packStop = v; }, configurable: true });
  Object.defineProperty(window, 'pcard', { get: () => pcard, set: v => { pcard = v; }, configurable: true });
  Object.defineProperty(window, 'rescan', { get: () => rescan, set: v => { rescan = v; }, configurable: true });
  Object.defineProperty(window, 'route', { get: () => route, set: v => { route = v; }, configurable: true });
  Object.defineProperty(window, 'save', { get: () => save, set: v => { save = v; }, configurable: true });
  Object.defineProperty(window, 'saveSettings', { get: () => saveSettings, set: v => { saveSettings = v; }, configurable: true });
  Object.defineProperty(window, 'scDel', { get: () => scDel, set: v => { scDel = v; }, configurable: true });
  Object.defineProperty(window, 'scDraw', { get: () => scDraw, set: v => { scDraw = v; }, configurable: true });
  Object.defineProperty(window, 'scGo', { get: () => scGo, set: v => { scGo = v; }, configurable: true });
  Object.defineProperty(window, 'scHist', { get: () => scHist, set: v => { scHist = v; }, configurable: true });
  Object.defineProperty(window, 'scMode', { get: () => scMode, set: v => { scMode = v; }, configurable: true });
  Object.defineProperty(window, 'scOpen', { get: () => scOpen, set: v => { scOpen = v; }, configurable: true });
  Object.defineProperty(window, 'scWC', { get: () => scWC, set: v => { scWC = v; }, configurable: true });
  Object.defineProperty(window, 'search', { get: () => search, set: v => { search = v; }, configurable: true });
  Object.defineProperty(window, 'seek', { get: () => seek, set: v => { seek = v; }, configurable: true });
  Object.defineProperty(window, 'setF', { get: () => setF, set: v => { setF = v; }, configurable: true });
  Object.defineProperty(window, 'setLic', { get: () => setLic, set: v => { setLic = v; }, configurable: true });
  Object.defineProperty(window, 'setShelf', { get: () => setShelf, set: v => { setShelf = v; }, configurable: true });
  Object.defineProperty(window, 'setThemeBtn', { get: () => setThemeBtn, set: v => { setThemeBtn = v; }, configurable: true });
  Object.defineProperty(window, 'sfxFind', { get: () => sfxFind, set: v => { sfxFind = v; }, configurable: true });
  Object.defineProperty(window, 'simOpen', { get: () => simOpen, set: v => { simOpen = v; }, configurable: true });
  Object.defineProperty(window, 'srcFromR', { get: () => srcFromR, set: v => { srcFromR = v; }, configurable: true });
  Object.defineProperty(window, 'stApprove', { get: () => stApprove, set: v => { stApprove = v; }, configurable: true });
  Object.defineProperty(window, 'stDelLore', { get: () => stDelLore, set: v => { stDelLore = v; }, configurable: true });
  Object.defineProperty(window, 'stLoad', { get: () => stLoad, set: v => { stLoad = v; }, configurable: true });
  Object.defineProperty(window, 'stLore', { get: () => stLore, set: v => { stLore = v; }, configurable: true });
  Object.defineProperty(window, 'stOpen', { get: () => stOpen, set: v => { stOpen = v; }, configurable: true });
  Object.defineProperty(window, 'stPhase', { get: () => stPhase, set: v => { stPhase = v; }, configurable: true });
  Object.defineProperty(window, 'stPropose', { get: () => stPropose, set: v => { stPropose = v; }, configurable: true });
  Object.defineProperty(window, 'stSet', { get: () => stSet, set: v => { stSet = v; }, configurable: true });
  Object.defineProperty(window, 'stState', { get: () => stState, set: v => { stState = v; }, configurable: true });
  Object.defineProperty(window, 'starPrompt', { get: () => starPrompt, set: v => { starPrompt = v; }, configurable: true });
  Object.defineProperty(window, 'studioGo', { get: () => studioGo, set: v => { studioGo = v; }, configurable: true });
  Object.defineProperty(window, 'suggHtml', { get: () => suggHtml, set: v => { suggHtml = v; }, configurable: true });
  Object.defineProperty(window, 'sxDraw', { get: () => sxDraw, set: v => { sxDraw = v; }, configurable: true });
  Object.defineProperty(window, 'sxLesson', { get: () => sxLesson, set: v => { sxLesson = v; }, configurable: true });
  Object.defineProperty(window, 'sxLoad', { get: () => sxLoad, set: v => { sxLoad = v; }, configurable: true });
  Object.defineProperty(window, 'sxOpt', { get: () => sxOpt, set: v => { sxOpt = v; }, configurable: true });
  Object.defineProperty(window, 'sxRefresh', { get: () => sxRefresh, set: v => { sxRefresh = v; }, configurable: true });
  Object.defineProperty(window, 'sxSeen', { get: () => sxSeen, set: v => { sxSeen = v; }, configurable: true });
  Object.defineProperty(window, 'sxSpark', { get: () => sxSpark, set: v => { sxSpark = v; }, configurable: true });
  Object.defineProperty(window, 'tabText', { get: () => tabText, set: v => { tabText = v; }, configurable: true });
  Object.defineProperty(window, 'testKeys', { get: () => testKeys, set: v => { testKeys = v; }, configurable: true });
  Object.defineProperty(window, 'tierAfter', { get: () => tierAfter, set: v => { tierAfter = v; }, configurable: true });
  Object.defineProperty(window, 'tierPick', { get: () => tierPick, set: v => { tierPick = v; }, configurable: true });
  Object.defineProperty(window, 'titleChips', { get: () => titleChips, set: v => { titleChips = v; }, configurable: true });
  Object.defineProperty(window, 'toStudio', { get: () => toStudio, set: v => { toStudio = v; }, configurable: true });
  Object.defineProperty(window, 'toggleTheme', { get: () => toggleTheme, set: v => { toggleTheme = v; }, configurable: true });
  Object.defineProperty(window, 'tsBadge', { get: () => tsBadge, set: v => { tsBadge = v; }, configurable: true });
  Object.defineProperty(window, 'upCheck', { get: () => upCheck, set: v => { upCheck = v; }, configurable: true });
  Object.defineProperty(window, 'upHtml', { get: () => upHtml, set: v => { upHtml = v; }, configurable: true });
  Object.defineProperty(window, 'upMake', { get: () => upMake, set: v => { upMake = v; }, configurable: true });
  Object.defineProperty(window, 'voxHtml', { get: () => voxHtml, set: v => { voxHtml = v; }, configurable: true });
  Object.defineProperty(window, 'vsExport', { get: () => vsExport, set: v => { vsExport = v; }, configurable: true });
  Object.defineProperty(window, 'vsGo', { get: () => vsGo, set: v => { vsGo = v; }, configurable: true });
  Object.defineProperty(window, 'vsHtml', { get: () => vsHtml, set: v => { vsHtml = v; }, configurable: true });
  Object.defineProperty(window, 'vsSet', { get: () => vsSet, set: v => { vsSet = v; }, configurable: true });
  Object.defineProperty(window, 'vsStat', { get: () => vsStat, set: v => { vsStat = v; }, configurable: true });
  Object.defineProperty(window, 'wcard', { get: () => wcard, set: v => { wcard = v; }, configurable: true });
  Object.defineProperty(window, 'wrCat', { get: () => wrCat, set: v => { wrCat = v; }, configurable: true });
  Object.defineProperty(window, 'wrFactJury', { get: () => wrFactJury, set: v => { wrFactJury = v; }, configurable: true });
  Object.defineProperty(window, 'wrFmt', { get: () => wrFmt, set: v => { wrFmt = v; }, configurable: true });
  Object.defineProperty(window, 'wrGo', { get: () => wrGo, set: v => { wrGo = v; }, configurable: true });
  Object.defineProperty(window, 'wrIdea', { get: () => wrIdea, set: v => { wrIdea = v; }, configurable: true });
  Object.defineProperty(window, 'wrImprove', { get: () => wrImprove, set: v => { wrImprove = v; }, configurable: true });
  Object.defineProperty(window, 'wrInit', { get: () => wrInit, set: v => { wrInit = v; }, configurable: true });
  Object.defineProperty(window, 'wrJury', { get: () => wrJury, set: v => { wrJury = v; }, configurable: true });
  Object.defineProperty(window, 'wrMade', { get: () => wrMade, set: v => { wrMade = v; }, configurable: true });
  Object.defineProperty(window, 'wrToLab', { get: () => wrToLab, set: v => { wrToLab = v; }, configurable: true });
  Object.defineProperty(window, 'wrVer', { get: () => wrVer, set: v => { wrVer = v; }, configurable: true });
  Object.defineProperty(window, 'ytLogin', { get: () => ytLogin, set: v => { ytLogin = v; }, configurable: true });
  Object.defineProperty(window, 'ytCookieFile', { get: () => ytCookieFile, set: v => { ytCookieFile = v; }, configurable: true });
  Object.defineProperty(window, 'ytHead', { get: () => ytHead, set: v => { ytHead = v; }, configurable: true });
  Object.defineProperty(window, 'ytBig', { get: () => ytBig, set: v => { ytBig = v; }, configurable: true });
  Object.defineProperty(window, 'ytBigClose', { get: () => ytBigClose, set: v => { ytBigClose = v; }, configurable: true });
  Object.defineProperty(window, 'ytBigLogin', { get: () => ytBigLogin, set: v => { ytBigLogin = v; }, configurable: true });
  Object.defineProperty(window, 'ytBigReload', { get: () => ytBigReload, set: v => { ytBigReload = v; }, configurable: true });
  Object.defineProperty(window, 'ytOpenExt', { get: () => ytOpenExt, set: v => { ytOpenExt = v; }, configurable: true });
  Object.defineProperty(window, 'ytBar', { get: () => ytBar, set: v => { ytBar = v; }, configurable: true });
  Object.defineProperty(window, 'ytMark', { get: () => ytMark, set: v => { ytMark = v; }, configurable: true });
  Object.defineProperty(window, 'fplay', { get: () => fplay, set: v => { fplay = v; }, configurable: true });
  Object.defineProperty(window, 'fbGapLogin', { get: () => fbGapLogin, set: v => { fbGapLogin = v; }, configurable: true });
  Object.defineProperty(window, 'fbVidCopy', { get: () => fbVidCopy, set: v => { fbVidCopy = v; }, configurable: true });
  Object.defineProperty(window, 'g_model0', { get: () => g_model0, set: v => { g_model0 = v; }, configurable: true });
  Object.defineProperty(window, 'voxRedo', { get: () => voxRedo, set: v => { voxRedo = v; }, configurable: true });
  Object.defineProperty(window, 'vxPick', { get: () => vxPick, set: v => { vxPick = v; }, configurable: true });
  Object.defineProperty(window, 'vxTick', { get: () => vxTick, set: v => { vxTick = v; }, configurable: true });
  Object.defineProperty(window, 'vxApply', { get: () => vxApply, set: v => { vxApply = v; }, configurable: true });
  Object.defineProperty(window, 'vxDry', { get: () => vxDry, set: v => { vxDry = v; }, configurable: true });
  Object.defineProperty(window, 'vxDirect', { get: () => vxDirect, set: v => { vxDirect = v; }, configurable: true });
  Object.defineProperty(window, 'vxClearDir', { get: () => vxClearDir, set: v => { vxClearDir = v; }, configurable: true });
})();
