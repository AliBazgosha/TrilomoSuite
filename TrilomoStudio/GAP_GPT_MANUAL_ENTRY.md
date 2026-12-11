# دستورالعمل دستی وارد کردن GapGPT (1.5.12)

این فایل برای موقعی است که اتصال خودکار GapGPT کار نکرد. هر کاری که برنامه به‌صورت خودکار می‌کند، در اینجا به‌صورت دستی هم قابل انجام است. همه مسیرها از دایرکتوری اصلی TrilomoStudio محسوب می‌شوند.

---

## ۱. مسیرهای فایل‌های GapGPT

همه داده‌های GapGPT در یک دایرکتوری هستند. در بين‌المللی (default) این مسیر است:

```
TrilomoStudio/TrilomoData/core/data/
```

فایل‌های مهم:

| فایل | کار |
|------|-----|
| `gapgpt_auth.json` | توکن دسترسی و تمدید GapGPT (access + refresh) |
| `gapgpt_state.json` | وضعیت، پلن، محدودیت‌ها، آخرين خطایsocket |
| `gapgpt_device.json` | مشخصات دستگاه (User-Agent، کوکی، هدرها) |
| `gap_chrome/` | پروفایل Chrome ربات (کوکی و داده‌ی GapGPT) |
| `gap_chrome_ok.json` | علامت «ربات Chrome وارد شده است» |
| `gap_main_chrome.json` | تاريخ کپی از Chrome اصلی |

**اگه دایرکتوری `TrilomoData` رو تغییر دادی** (در `trilomo.py` یا config)، مسیر بالا عوض می‌شود. همیشه اول `data_dir` رو پيدا کن.

---

## ۲. سه راه برای وارد کردن دستی

### راه الف — توکن دستی (سریع‌ترین)

۱. در GapGPT، روی دکمه‌ی **«توکن دستی»** بزن.
۲. پنل دو سؤال می‌پرسد:
   - **توکن دسترسی (access)**: required
   - **توکن تمدید (refresh)**: اختیاری
۳. توکن‌ها رو از مرورگر کپی کن و بچسبان.

**کپی توکن از مرورگر:**
- در Chrome، وارد `gapgpt.ir` شو.
- روی **F12** بزن → تب **Application** → **Local Storage** یا **Cookies**.
- دنبال JWT بگرد (مسیر通常是 `token` یا `access_token` در localStorage، یا کوکی با نام `token`).
- کپی کن و در پنل بچسبان.

**يا از کد پي نوشت:**

```bash
# فرض بنۊ که data_dir = TrilomoStudio/TrilomoData/core/data
python3 -c "
import json
acc = 'PASTE_ACCESS_TOKEN_HERE'
ref = 'PASTE_REFRESH_TOKEN_HERE_OR_EMPTY'
p = 'TrilomoData/core/data/gapgpt_auth.json'
d = json.load(open(p, encoding='utf-8')) if __import__('os').path.exists(p) else {}
d['access'] = acc
if ref: d['refresh'] = ref
d['source'] = 'manual'
import os; os.chmod(p, 0o600) if os.path.exists(p) else None
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
print('saved')
"
```

بعد از ذخیره، در پنل GapGPT **«تست اتصال»** رو بزن.

### راه ب — ورود با Chrome ربات (مشاهده‌ی مستقیم)

۱. دکمه‌ی **«ورود به GapGPT»** رو بزن.
۲. پنجره‌ی Chrome ربات باز می‌شود.
۳. با حساب خودت وارد `gapgpt.ir` شو (شماره‌ی موبایل + کد پیامکی).
۴. بعد از ورود، دکمه‌ی **«تمام»** رو بزن تا چت‌های تست پاک شوند.

این راه روان‌تر است چون توکن به‌صورت خودکار از مرورگر استخراج می‌شود.

### راه پ — کپی از Chrome اصلی

۱. در Chrome اصلی خودت وارد `gapgpt.ir` شو و لاگین کن.
۲. در پنل GapGPT، دکمه‌ی **«🖥 از Chrome اصلی خودم»** رو بزن.
۳. برنامه‌ی ربات، کوکی و داده‌های GapGPT از Chrome اصلی کپی می‌کند.

**نکته‌ی ١.٥.١٢:** حالا این دکمه **تست می‌کند** که توکن‌های کپی‌شده واقعاً کار می‌کنند (called profile API). اگر Chrome اصلی لاگین نکرده باشد، گزارش «وصلل» **دروغ** است و برنامه به‌صورت واضح خطا می‌دهد.

---

## ۳. عیب‌یابی (بدون ارسال پیام)

دکمه‌ی **«🩺 عیب‌یابی»** رو بزن. برنامه هر لایه را جدا جدا بررسی می‌کند:

- DNS و TCP و SSL (تصل به سرور)
- توکن (واضح است یا منقضی)
- مشخصات دستگاه (از Chrome)
- پلن و سقف سهمیه
- کانال گفت‌وگو (WebSocket)

نتیجه را کپی کن و در خبررسانی بفرست اگر هنوز مشکل است.

---

## ۴. دستورات دستی (Command Line)

اگر می‌خواهی از ترمینال دستی کار کن:

```bash
cd TrilomoStudio

# ۱) مشاهده‌ی وضعیت فعلی
python3 -c "
import json, time
p = 'TrilomoData/core/data/gapgpt_auth.json'
s = json.load(open(p, encoding='utf-8'))
print('access:', (s.get('access','')[:20]+'...') if s.get('access') else 'none')
print('refresh:', bool(s.get('refresh')))
print('source:', s.get('source','?'))
"

# ۲) ذخیره‌ی توکن دستی (مستقیم در فایل)
python3 -c "
import json, os
p = 'TrilomoData/core/data/gapgpt_auth.json'
d = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
d['access'] = input('access token: ').strip()
d['refresh'] = input('refresh token (optional): ').strip() or d.get('refresh','')
d['source'] = 'manual'
os.makedirs(os.path.dirname(p), exist_ok=True)
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
os.chmod(p, 0o600)
print('saved ->', p)
"

# ۳) پاک کردن توکن (خروج)
python3 -c "
import json, os
p = 'TrilomoData/core/data/gapgpt_auth.json'
json.dump({}, open(p, 'w', encoding='utf-8'))
print('cleared')
"

# ۴) حذف پروفایل Chrome ربات (برای ورود مجدد)
rm -rf TrilomoStudio/TrilomoData/core/data/gap_chrome
rm -f  TrilomoStudio/TrilomoData/core/data/gap_chrome_ok.json
```

---

## ۵. چک‌لیست مشکل‌گشایی

- [ ] **Playwright نصب است؟** — ربات Chrome و Flow هر دو نیاز به Playwright دارند. اگر `gapgpt_state.json` در `last_err` خطای `NO_PLAYWRIGHT` نشان می‌دهد، Playwright را نصب کن: `pip install playwright` و `playwright install chromium`.
- [ ] **Chrome ربات پیدا شد؟** — در `gapgpt_state.json`، `browser.available` باید `true` باشد. اگر `false`، Chrome نصب نیست یا مسیرش اشتباه است.
- [ ] **توکن منقضی شده؟** — در `gapgpt_auth.json`، `access` باید JWT باشد. اگر `exp` از `iat` کوچک‌تر است، منقضی است و باید تمدید شود یا دوباره وارد شو.
- [ ] **vpn/پراکسی؟** — GapGPT سرور در خارج از کشور است. اگر DNS یا TCP در عیب‌یابی شکست خورد، VPN یا پراکسی سیستم را روشن کن.
- [ ] **device_mismatch؟** — اگر همیشه «این دستگاه به حساب دیگری تعلق دارد» می‌گوید، راه «کپی از Chrome اصلی» را امتحان کن (راه پ).

---

## ۶. API دستی (اگه می‌خواهی مستقیم بفرستی)

نقطۀ‌EndPoint برنامه در `http://127.0.0.1:<port>/` است (پورتی که Trilomo در آن روشن است). دستورات API GapGPT:

```bash
# تست اتصال
curl -s -X POST http://127.0.0.1:PORT/api/gap/test \
  -H 'Content-Type: application/json' \
  -d '{"model":""}'

# عیب‌یابی
curl -s -X POST http://127.0.0.1:PORT/api/gap/diag \
  -H 'Content-Type: application/json' \
  -d '{}'

# ذخیره‌ی توکن دستی
curl -s -X POST http://127.0.0.1:PORT/api/gap/token \
  -H 'Content-Type: application/json' \
  -d '{"access":"PASTE_ACCESS","refresh":"PASTE_REFRESH_OR_EMPTY"}'

# ورود با Chrome ربات
curl -s -X POST http://127.0.0.1:PORT/api/gap/login \
  -H 'Content-Type: application/json' \
  -d '{}'

# کپی از Chrome اصلی
curl -s -X POST http://127.0.0.1:PORT/api/gap/main_chrome \
  -H 'Content-Type: application/json' \
  -d '{}'

# خروج
curl -s -X POST http://127.0.0.1:PORT/api/gap/logout \
  -H 'Content-Type: application/json' \
  -d '{}'
```

جایگزين `PORT` با پورتی که Trilomo در آن کار می‌کند.
