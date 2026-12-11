"""Trilomo 1.3.7 - GapGPT (gapgpt.ir) as the first stop for the heavy text tasks.

Chain for a heavy task (script, storyboard, director, factcheck):
    1. GapGPT over the same chat channel the site / desktop app uses (your own Pro chat quota, not the API)
    2. the hidden robot Chrome (gapweb.py): same channel from inside a real gapgpt.ir tab, then typing into the page
    3. the existing Gemini chain, then NVIDIA (websearch.Web.gemini, unchanged)

The user's rules (hard):
    * never more than 3 chats at the same time, with a small gap between sends
    * never Claude Fable 5.2 (any model with 'fable' in it is refused everywhere)
    * no chat history: every chat this app creates is deleted right after the job (failed deletes are retried later)
    * memory off (enable_user_memory = false), text only (no images through GapGPT)
    * the first message_limit / quota_exceeded stops GapGPT until GapGPT's own reset time -> Gemini meanwhile
      (limits are never worked around; a small reserve of your messages is left for your own use)

The login token lives in the data home (data/gapgpt_auth.json, DPAPI-encrypted on Windows) - never in the app folder or zip.
"""
import os, sys, json, time, re, threading, random, base64, uuid, datetime, urllib.request, urllib.error, urllib.parse, ssl, socket

BASE = 'https://gapgpt.ir'
WS_URL = 'wss://gapgpt.ir/ws/salam'
UA = 'GapGPT-Desktop'            # 1.3.9 and older sent this; a login made in Chrome is bound to that Chrome -> device_mismatch
CHROME_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36'
# request headers never copied from Chrome (urllib / the socket set their own, or they belong to one request only)
DROP_H = {'authorization', 'cookie', 'content-type', 'content-length', 'host', 'accept-encoding', 'connection', 'origin', 'referer',
          'priority', 'upgrade', 'accept', 'pragma', 'cache-control', 'te', 'sec-fetch-dest', 'sec-fetch-mode', 'sec-fetch-site',
          'sec-fetch-user', 'sec-websocket-key', 'sec-websocket-version', 'sec-websocket-extensions', 'sec-websocket-protocol',
          'if-none-match', 'if-modified-since', 'range', 'purpose', 'sec-purpose'}
KNOWN_DATA = {'action', 'chat_token', 'chat_model', 'custom_gpt_token', 'message_token', 'allow_downgrade', 'enable_user_memory'}
DEV_KEY = re.compile(r'device|client|platform|version|app|finger|^fp|source|^os', re.I)   # message fields worth copying from the site
ORIGIN = 'https://gapgpt.ir'
MAX_PARALLEL = 3                       # user rule: at most 3 chats at once (config can only lower it)

HEAVY = ('script', 'storyboard', 'director', 'factcheck')          # GapGPT on by default
OPTIONAL = ('ideas', 'jokes', 'pack')                               # can be switched on per task in settings
FOLLOW = {'voice_prep': 'script',                                   # 1.3.14: VoxCPM2 chunks go with the model that wrote the script
          'match': 'script'}                                         # 1.3.15: «میم برای هر خط» (beats + meme pick, text only) too
# Every text-only Gemini task can be opted into GapGPT from Settings > Models. Vision/file tasks
# are deliberately excluded until they use the site's real attachment UI (never silently pretend text is vision).
GAP_TEXT_TASKS = ('script', 'storyboard', 'director', 'factcheck', 'ideas', 'jokes', 'pack',
                  'voice_prep', 'match', 'search', 'predict', 'other')
# Vision tasks are surfaced too, so the provider choice is explicit; until a verified attachment
# transport exists, choosing GapGPT for them returns a clear unsupported-media error (never Gemini).
GAP_MEDIA_TASKS = ('image_qc', 'tagging', 'qa')
GAP_TASKS = GAP_TEXT_TASKS + GAP_MEDIA_TASKS

# bot_name / mode pairs of the chat channel. 'ok': False = best guess until the robot Chrome sees the site use it
# (settings > models > «یادگیری مدل‌ها»): learned pairs override these.
# 'efforts' (1.3.11) = reasoning-effort levels this model is believed to take on GapGPT. A best guess: levels the robot Chrome
# sees the real site send are added automatically, and settings › models › «مقدار تلاش هر مدل» overrides both.
MODELS = [
    {'id': 'gemini-4-carbon', 'name': 'Gemini 4 Carbon', 'bot': 'A-GEMINI', 'mode': 'carbon', 'efforts': ['low', 'medium', 'high']},
    {'id': 'gemini-4-neon', 'name': 'Gemini 4 Neon', 'bot': 'A-GEMINI', 'mode': 'neon', 'efforts': ['low', 'medium', 'high']},
    {'id': 'gemini-4-hydrogen', 'name': 'Gemini 4 Hydrogen', 'bot': 'A-GEMINI', 'mode': 'hydrogen', 'efforts': ['low', 'medium', 'high']},
    {'id': 'gemini-3.8-flash', 'name': 'Gemini 3.8 Flash', 'bot': 'A-GEMINI', 'mode': '3.8-flash'},
    {'id': 'claude-opus-5.5', 'name': 'Claude Opus 5.5', 'bot': 'A-CLAUDE', 'mode': 'opus', 'efforts': ['low', 'medium', 'high']},
    {'id': 'claude-sonnet-5.5', 'name': 'Claude Sonnet 5.5', 'bot': 'A-CLAUDE', 'mode': 'sonnet', 'efforts': ['low', 'medium', 'high']},
    {'id': 'gpt-6.2-astra', 'name': 'GPT-6.2 Astra', 'bot': 'A-GPT-6-ASTRA', 'mode': '', 'efforts': ['low', 'medium', 'high', 'xhigh']},
    {'id': 'gpt-6.2-sol', 'name': 'GPT-6.2 Sol', 'bot': 'A-GPT-6-ASTRA', 'mode': 'sol', 'efforts': ['low', 'medium', 'high', 'xhigh']},
    {'id': 'gpt-6.1-terra', 'name': 'GPT-6.1 Terra', 'bot': 'A-GPT-5.6-TERRA', 'mode': '', 'efforts': ['low', 'medium', 'high']},
    {'id': 'grok-4.7', 'name': 'Grok 4.7', 'bot': 'A-GROK', 'mode': '', 'efforts': ['low', 'high']},
    {'id': 'deepseek-v4', 'name': 'DeepSeek V4', 'bot': 'A-DEEPSEEK', 'mode': ''},
    {'id': 'qwen-3.8', 'name': 'Qwen 3.8', 'bot': 'A-QWEN-3', 'mode': ''},
]
EFFORTS = ['minimal', 'low', 'medium', 'high', 'xhigh']            # display order; unknown levels learned from the site go last
EFFORT_FA = {'minimal': 'خیلی کم', 'low': 'کم', 'medium': 'متوسط', 'high': 'زیاد', 'xhigh': 'خیلی زیاد'}
EFFORT_RE = re.compile(r'^[a-z][a-z0-9_\-]{0,19}$')


def effort_sort(levels):
    lv = [str(x).strip().lower() for x in (levels or []) if EFFORT_RE.match(str(x).strip().lower())]
    return sorted(dict.fromkeys(lv), key=lambda x: (EFFORTS.index(x) if x in EFFORTS else 99, x))


def effort_fa(e):
    return EFFORT_FA.get(e, e)


DEFAULT_ROUTES = {'script': 'gemini-4-carbon', 'storyboard': 'gemini-4-carbon',
                  'director': 'gpt-6.2-astra', 'factcheck': 'claude-opus-5.5',
                  'ideas': 'gpt-6.2-astra'}   # 1.5.12: ideation can use GapGPT too (user asked for the choice)
SUGGEST = {'script': 'gemini-4-carbon', 'storyboard': 'gemini-4-carbon', 'jokes': 'gemini-4-carbon',
           'director': 'gpt-6.2-astra', 'ideas': 'gpt-6.2-astra', 'factcheck': 'claude-opus-5.5', 'pack': 'gemini-3.8-flash'}

ERR_FA = {
    'GAP_OFF': 'GapGPT خاموش است.',
    'GAP_LOGIN': 'وارد GapGPT نشده‌ای (یا ورودت منقضی شده). در تنظیمات › مدل‌ها «ورود به GapGPT» را بزن.',
    'GAP_BLOCKED': 'سقف پیام‌های GapGPT پر شده؛ پس از باز شدن سهمیه دوباره تلاش کن.',
    'GAP_RESERVE': 'به ذخیره‌ی پیام‌های خودت رسیدیم؛ سهمیه یا تنظیم ذخیره را بررسی کن.',
    'GAP_FABLE': 'Claude Fable هرگز استفاده نمی‌شود.',
    'GAP_NET': 'به سرور GapGPT وصل نشد (هم مستقیم و هم از راه پراکسی برنامه امتحان شد). جزئیات فنی در کروشه است؛ در تنظیمات › مدل‌ها «🩺 عیب‌یابی» را بزن.',
    'GAP_TIMEOUT': 'GapGPT در زمان مجاز جواب کامل نداد.',
    'GAP_TOO_LONG': 'متن برای این مدل GapGPT بیش از حد طولانی است.',
    'GAP_BAD_JSON': 'جواب GapGPT JSON درست نبود.',
    'GAP_NO_LIB': 'کتابخانه‌ی websocket-client نصب نیست (نصب خودکار انجام نشد).',
    'GAP_COOL': 'GapGPT چند بار پشت سر هم وصل نشد؛ چند دقیقه استراحت.',
    'GAP_DNS': 'آدرس gapgpt.ir روی این کامپیوتر پیدا نشد (DNS). اگر VPN روی حالت TUN است، gapgpt.ir را «مستقیم» (bypass / Iran direct) کن یا یک بار بدون VPN امتحان کن.',
    'GAP_CERT': 'گواهی امنیتی (SSL) سایت GapGPT برای پایتون این کامپیوتر تأیید نشد (Chrome مشکلی ندارد). برنامه با گواهی‌های خود ویندوز و certifi هم امتحان کرد.',
    'GAP_WS_HTTP': 'سرور GapGPT کانال مستقیم گفت‌وگو را رد کرد (کد HTTP در جزئیات). احتمالاً روش اتصال سایت عوض شده؛ Chrome پشتیبان این را دور می‌زند.',
    'GAP_REJECT': 'GapGPT وصل شد ولی پیام را نپذیرفت و اتصال را بست (احتمالاً قالب پیام سایت عوض شده یا ورود باید تازه شود).',
    'GAP_HTTP': 'سرور GapGPT خطای HTTP داد (جزئیات در کروشه).',
    'GAP_429': 'GapGPT گفت درخواست‌ها زیاد است؛ کمی بعد دوباره.',
    'GAP_BUSY': 'گفت‌وگوهای هم‌زمان GapGPT مشغول‌اند؛ دوباره تلاش کن.',
    'GAP_MODEL': 'این مدل در فهرست GapGPT نیست.',
    'GAP_MODEL_SELECT': 'انتخاب مدل یا مقدار تلاش در سایت تأیید نشد؛ تنظیم مدل سایت را بررسی کن.',
    'GAP_INPUT_MISMATCH': 'متن کامل در کادر پیام GapGPT تأیید نشد؛ درخواست ارسال نشد.',
    'GAP_UPLOAD_FAILED': 'پایان آپلود همهٔ فایل‌ها در GapGPT تأیید نشد؛ درخواست ارسال نشد.',
    'GAP_SEND_NOT_READY': 'دکمهٔ ارسال GapGPT آماده نشد؛ درخواست ارسال نشد.',
    'GAP_SEND_UNCONFIRMED': 'GapGPT دریافت پیام را تأیید نکرد. قبل از تلاش دوباره، تب Chrome را بررسی کن.',
    'GAP_MODEL_MISMATCH': 'پاسخ در Chrome آماده است، اما مدل یا سطح استدلال در پیام ارسالی با تنظیم Trilomo مطابقت نداشت.',
    'GAP_ATTACHMENTS_UNCONFIRMED': 'تعداد پیوست‌های پیام ارسالی در GapGPT با درخواست یکسان نبود.',
    'GAP_REPLY_TIMEOUT': 'GapGPT پیام را پذیرفت، اما پاسخ کامل به Trilomo نرسید. تب Chrome را بررسی کن.',
    'GAP_CHROME_PERMISSION': 'در Chrome اصلی chrome://inspect/#remote-debugging را باز و اتصال را فعال کن. سپس در Trilomo «اتصال به Chrome» و در Chrome «Allow» را بزن.',
    'GAP_CHROME_BACKGROUND': 'تب پس‌زمینه در Chrome باز نشد؛ پیام ارسال نشده است.',
    'GAP_CHROME_MULTIPLE': 'چند Chrome برای اتصال آماده‌اند؛ فقط اتصال Chrome واردشده به GapGPT را فعال بگذار.',
    'GAP_UI_REQUIRED': 'برای ارسال درخواست با حساب GapGPT، از تنظیمات مدل‌ها به Chrome اصلی وصل شو.',
    'GAP_TEST_REPLY': 'پاسخ آزمایشی با متن پیام تست مطابقت ندارد.',
    'GAP_EMPTY': 'GapGPT جواب خالی داد.',
    'GAP_REPLY': 'GapGPT خطا داد.',
    'GAP_PRESET': 'پیش‌تنظیم پیدا نشد.',
    'GAP_DEVICE': 'GapGPT این ورود را «مال دستگاه دیگری» دانست (device_mismatch). برنامه اول مشخصات Chrome ربات را یاد می‌گیرد، بعد از راه خود Chrome می‌رود و اگر باز نشد ورود Chrome اصلی خودت را برمی‌دارد (دکمه‌ی «🖥 از Chrome اصلی خودم» در تنظیمات › مدل‌ها). اگر باز هم دیدی، یک بار Chrome اصلی را ببند و همان دکمه را بزن.',
}


TOO_LONG_RX = re.compile(r'GAP_TOO_LONG|too long|too large|token[_ ]?limit|context[_ ]?(length|window)|max(imum)?[_ ]?(input[_ ]?)?tokens?|'
                         r'prompt is too|exceeds? the (limit|maximum)|طولانی|بیش از حد مجاز|محدودیت طول', re.I)


def is_too_long(t):
    """1.5.4: GapGPT's own words for 'this message is too long' (English or Persian, from the server or from the page)"""
    return bool(TOO_LONG_RX.search(str(t or '')))


def is_device_err(t):
    return bool(re.search(r'device_mismatch|another device|belongs to another', str(t or ''), re.I))


def canon_h(k):
    return '-'.join(x[:1].upper() + x[1:] for x in str(k).split('-'))



class GapError(RuntimeError):
    """any GapGPT failure -> the caller falls back to Gemini"""
    def __init__(self, code, detail=''):
        super().__init__(code + (': ' + detail if detail else ''))
        self.code, self.detail = code, detail


class GapLimit(GapError):
    pass


class GapAuth(GapError):
    pass


class GapNet(GapError):
    pass


def is_banned(*names):
    return any('fable' in str(n or '').lower() for n in names)


TLS_MODES = ('default', 'truststore', 'certifi')     # 1.3.9: Python's own store, then Windows' own verifier, then certifi


def ssl_context(mode):
    if mode == 'truststore':
        import truststore                               # uses the OS verifier (fetches missing roots / intermediates like Chrome)
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if mode == 'certifi':
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


def net_kind(e):
    """1.3.9: what kind of network failure -> (kind, short technical text). kinds: http dns cert tls proxy timeout conn other"""
    r = getattr(e, 'reason', None)
    if isinstance(r, BaseException):
        e = r
    code = getattr(e, 'status_code', None)
    txt = ('%s: %s' % (type(e).__name__, e)).replace('\n', ' ')[:180]
    low = txt.lower()
    if code:
        body = getattr(e, 'resp_body', b'') or b''
        if isinstance(body, bytes):
            body = body.decode('utf-8', 'ignore')
        return 'http', ('HTTP %s %s' % (code, re.sub(r'\s+', ' ', str(body))[:80])).strip()
    if 'certificate_verify_failed' in low or 'certificate verify failed' in low:
        return 'cert', txt
    if isinstance(e, socket.gaierror) or re.search(r'getaddrinfo|name or service not known|nodename nor servname|no address associated|errno 11001|temporary failure in name', low):
        return 'dns', txt
    if re.search(r'proxy|tunnel connection failed|socks', low):
        return 'proxy', txt
    if isinstance(e, ssl.SSLError) or re.search(r'\bssl\b|tls|wrong version number|handshake', low):
        return 'tls', txt
    if isinstance(e, (TimeoutError, socket.timeout)) or 'timed out' in low or 'timeout' in low or 'winerror 10060' in low:
        return 'timeout', txt
    if re.search(r'refused|reset|aborted|unreachable|eof|remote end closed|connection closed|1005[34]|10061|10065|broken pipe', low):
        return 'conn', txt
    return 'other', txt


def close_info(data):
    """websocket close frame payload -> '4001 reason'"""
    try:
        if isinstance(data, (bytes, bytearray)) and len(data) >= 2:
            return '%d %s' % (int.from_bytes(data[:2], 'big'), bytes(data[2:]).decode('utf-8', 'ignore')[:80])
    except Exception:
        pass
    return 'no code'


def redact(t):
    t = JWT_RX.sub('<token>', str(t or '')) if 'JWT_RX' in globals() else str(t or '')
    return re.sub(r'(://)[^/@\s]+@', r'\1<auth>@', t)


def jwt_payload(tok):
    try:
        p = str(tok).split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)).decode('utf-8', 'ignore'))
    except Exception:
        return {}


def jwt_exp(tok):
    try:
        return float(jwt_payload(tok).get('exp') or 0)
    except (TypeError, ValueError):
        return 0.0


JWT_RX = re.compile(r'eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}')


def classify_jwts(values):
    """from any strings (localStorage / cookies / frames): the newest access and refresh JWTs"""
    acc, ref = '', ''
    for v in values:
        for t in JWT_RX.findall(str(v or '')):
            pl = jwt_payload(t)
            kind = str(pl.get('token_type') or pl.get('type') or '').lower()
            if kind == 'refresh':
                if jwt_exp(t) > jwt_exp(ref):
                    ref = t
            elif jwt_exp(t) > jwt_exp(acc):
                acc = t
    return acc, ref


def parse_when(v, now=None):
    """GapGPT's next_message_time -> epoch seconds (ISO text, epoch s / ms, or 'in N minutes'-ish numbers)"""
    now = now or time.time()
    if v in (None, '', 0):
        return 0.0
    if isinstance(v, (int, float)) or re.fullmatch(r'\d+(\.\d+)?', str(v).strip()):
        x = float(v)
        if x > 1e12:
            return x / 1000.0
        if x > 1e9:
            return x
        return now + x if x < 86400 * 2 else 0.0          # a small number = seconds from now
    s = str(v).strip().replace('Z', '+00:00')
    try:
        d = datetime.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=3, minutes=30)))   # Tehran
        return d.timestamp()
    except ValueError:
        return 0.0


def strip_fence(t):
    t = (t or '').strip()
    m = re.match(r'^```[\w-]*\s*\n?(.*?)\n?```\s*$', t, re.S)
    return m.group(1).strip() if m else t


def parse_json(txt, *, allow_control=False):
    t = strip_fence(txt)
    candidates = [t]
    for a, b in (('{', '}'), ('[', ']')):
        i, j = t.find(a), t.rfind(b)
        if i >= 0 and j > i:
            candidate = t[i:j + 1]
            if candidate not in candidates:
                candidates.append(candidate)
    for candidate in candidates:
        for strict in ((True, False) if allow_control else (True,)):
            try:
                return json.loads(candidate, strict=strict)
            except json.JSONDecodeError:
                pass
    raise GapError('GAP_BAD_JSON', t[:120])


def clean_text(t):
    """drop <thinking>/<think> blocks some models put in the visible text"""
    t = re.sub(r'<(thinking|think)>.*?</\1>', '', t or '', flags=re.S | re.I)
    return t.strip()


# ------------------------------------------------------------------ the reply parser (shared by every transport)
class Collector:
    """feeds the chat-channel events of ONE message and assembles the answer.
    feed() returns None or one of: 'ack', 'chunk', 'done', 'limit', 'auth', 'error'."""

    def __init__(self, require_final_text=False):
        self.close = ''                     # 1.3.9: server close code / socket error when the channel dropped
        self.thought = False                # 1.3.12: GapGPT streamed reasoning (= the model really thought)
        self.served = {}                    # 1.3.12: model fields of the answer (what the server says answered)
        self.t_ack = self.t_text = 0.0
        self.blocks, self.order = {}, []
        self.reasoning = ''
        self.reasoning_blocks = set()
        self.ui_receipt = None
        self.ui_validation = None
        self.ui_route = None
        self.ui_route_unverified = False
        self.ui_effort_unavailable = False
        self.require_final_text = require_final_text
        self.acked = False
        self.chat, self.mtoken = '', ''
        self.remaining = None
        self.limit = None
        self.error = ''
        self.done = False

    def _blk(self, i):
        if i not in self.blocks:
            self.blocks[i] = ''; self.order.append(i)

    def text(self):
        return clean_text('\n\n'.join(self.blocks[i] for i in self.order if self.blocks.get(i)))

    def snapshot(self, m):
        if not isinstance(m, dict) or not isinstance(m.get('response'), list):
            return None
        reas, idx = [], 0
        final = {}
        completed = m.get('completed_at') or m.get('status') in ('completed', 'done')
        for k in ('bot_name', 'model', 'model_name', 'chat_model', 'routed_chat_model', 'routed_model', 'selected_model', 'bot', 'mode', 'model_mode'):
            if isinstance(m.get(k), str) and m[k].strip():
                self.served[k] = m[k].strip()[:60]
        for r in m['response']:
            if not isinstance(r, dict):
                continue
            if r.get('type') == 'loading' and r.get('icon') == 'error':
                self.error = str(r.get('caption') or r.get('title') or 'GapGPT response error')
                return 'error'
            if r.get('type') == 'text':
                i = r.get('block_id') or '__text_%d' % idx
                self._blk(i)
                snap = str(r.get('content') or '')
                if clean_text(snap):
                    final[i] = snap
                if len(snap) >= len(self.blocks[i]):                # a snapshot can lag behind the chunks
                    self.blocks[i] = snap
                idx += 1
            elif r.get('type') in ('reasoning', 'thinking'):
                self.thought = True
                if r.get('block_id'):
                    block = r['block_id']
                    self.reasoning_blocks.add(block)
                    if block in self.blocks:
                        self.blocks.pop(block)
                        self.order.remove(block)
                if r.get('content'):
                    reas.append(str(r['content']))
        if reas:
            self.reasoning = '\n'.join(reas)
        if idx and '__stream' in self.blocks:              # chunks without a block id: the snapshot is the full text
            snap_len = sum(len(self.blocks[i]) for i in self.order if i != '__stream')
            if snap_len >= len(self.blocks['__stream']):
                self.blocks.pop('__stream'); self.order.remove('__stream')
        if completed and (final or not self.require_final_text):
            if final:
                self.blocks, self.order = final, list(final)
            self.done = True
            return 'done'
        return 'chunk'

    def feed(self, msg):
        if not isinstance(msg, dict):
            return None
        ev, d = msg.get('event'), msg.get('data') or {}
        if not isinstance(d, dict):
            d = {}
        if ev == 'ack_new_message':
            st = str(d.get('status') or '')
            if st in ('message_limit', 'quota_exceeded'):
                self.limit = {'status': st, 'message': str(d.get('message') or ''), 'next': d.get('next_message_time')}
                return 'limit'
            if st == 'token_limit':
                self.error = 'GAP_TOO_LONG'; return 'error'
            if st == 'invalid_request':
                self.error = 'invalid_request ' + str(d.get('message') or ''); return 'error'
            if re.search(r'auth|unauthori|login|token_(invalid|expired)|expired', st, re.I) or is_device_err(json.dumps(d, ensure_ascii=False)):
                self.error = st if not is_device_err(json.dumps(d, ensure_ascii=False)) else 'device_mismatch ' + str(d.get('message') or d.get('detail') or st); return 'auth'
            self.acked = True
            self.t_ack = self.t_ack or time.time()
            if isinstance(d.get('adv_messages_remaining'), (int, float)):
                self.remaining = int(d['adv_messages_remaining'])
            ch = d.get('chat') if isinstance(d.get('chat'), dict) else {}
            self.chat = str(ch.get('token') or d.get('chat_token') or self.chat or '')
            ms = d.get('message') if isinstance(d.get('message'), dict) else {}
            self.mtoken = str(ms.get('token') or self.mtoken or '')
            if not self.mtoken and isinstance(ch.get('messages'), list) and ch['messages']:
                self.mtoken = str((ch['messages'][-1] or {}).get('token') or '')
            return 'ack'
        if ev in ('error', 'auth_error', 'unauthorized'):
            txt = json.dumps(d, ensure_ascii=False)[:200]
            self.error = txt
            return 'auth' if (re.search(r'auth|token|login|expired', txt, re.I) or is_device_err(txt)) else 'error'
        if not self.acked:
            return None
        if ev and re.search(r'reason|think', str(ev), re.I):
            self.thought = True
        if ev == 'text_response_chunk':
            mt = d.get('mtoken')
            if self.mtoken and mt and mt != self.mtoken:
                return None
            if not self.mtoken and mt:
                self.mtoken = str(mt)
            if not isinstance(d.get('text'), str) or not d['text']:
                return None
            i = d.get('block_id') or '__stream'
            if i in self.reasoning_blocks or d.get('type') in ('reasoning', 'thinking'):
                self.thought = True
                return None
            self.t_text = self.t_text or time.time()
            self._blk(i)
            cur = self.blocks[i]
            st = d.get('start_ind') if isinstance(d.get('start_ind'), int) else len(cur)
            if st <= len(cur):
                merged = cur[:st] + d['text']
                if len(merged) >= len(cur):                        # chunks may be re-sent / overlap: never shrink
                    self.blocks[i] = merged
            return 'chunk'
        if ev == 'new_message':
            m = d.get('message')
            if not isinstance(m, dict):
                return None
            if self.mtoken and m.get('token') and m.get('token') != self.mtoken:
                return None
            if not self.mtoken:
                if self.chat and m.get('chat_token') and m.get('chat_token') != self.chat:
                    return None
                if m.get('token'):
                    self.mtoken = str(m['token'])
            if m.get('chat_token'):
                self.chat = str(m['chat_token'])
            return self.snapshot(m)
        return None


def build_payload(text, model, token, effort='', effort_key=''):
    """the exact message shape of the site / desktop app (memory off, no files, no downgrade)"""
    bot, mode = model['bot'], model.get('mode') or ''
    extra = {}
    if effort:
        extra[effort_key or model.get('effort_key') or 'reasoning_effort'] = effort
    if mode:
        extra.update(model_mode=mode, model_routing_preference=mode, selected_simplified_model=bot, routed_chat_model=bot)
    action = {'type': 'text_message', 'version': 4, 'text': text, 'bot_name': bot, 'file_tokens': [],
              'allow_downgrade': False, 'enable_user_memory': False, 'mode': mode, 'mode_extra': extra,
              'chat_token': '', 'health_card': True, 'video_card': True}
    return {'event': 'new_message', 'rid': str(uuid.uuid4()),
            'data': {'action': action, 'chat_token': '', 'chat_model': bot, 'custom_gpt_token': None,
                     'message_token': '', 'allow_downgrade': False, 'enable_user_memory': False},
            'version': 98, 'token': token}


# ------------------------------------------------------------------ token store (outside the app folder)
def _dpapi(data, encrypt):
    import ctypes
    import ctypes.wintypes as w

    class BLOB(ctypes.Structure):
        _fields_ = [('cbData', w.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    bi, bo = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(bi), None, None, None, None, 0, ctypes.byref(bo)):
        raise OSError('DPAPI failed')
    try:
        return ctypes.string_at(bo.pbData, bo.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(bo.pbData, ctypes.c_void_p))


class TokenStore:
    def __init__(self, path):
        self.p = path
        self._lock = threading.Lock()

    def load(self):
        try:
            j = json.load(open(self.p, encoding='utf-8'))
        except Exception:
            return {}
        if j.get('dpapi'):
            try:
                return json.loads(_dpapi(base64.b64decode(j['blob']), False).decode('utf-8'))
            except Exception:
                return {}
        return {k: j.get(k, '') for k in ('access', 'refresh', 'saved', 'source')}

    def save(self, access, refresh='', source=''):
        cur = self.load()
        d = {'access': access or cur.get('access', ''), 'refresh': refresh or cur.get('refresh', ''),
             'saved': time.time(), 'source': source or cur.get('source', '')}
        raw = json.dumps(d).encode('utf-8')
        out = dict(d)
        if os.name == 'nt':
            try:
                out = {'dpapi': True, 'blob': base64.b64encode(_dpapi(raw, True)).decode('ascii')}
            except Exception:
                pass
        with self._lock:
            os.makedirs(os.path.dirname(self.p) or '.', exist_ok=True)
            tmp = self.p + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(out, f)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.p)
        return d

    def clear(self):
        try:
            os.remove(self.p)
        except OSError:
            pass


# ------------------------------------------------------------------ the client
class GapGPT:
    def __init__(self, cfg, data_dir, save_cfg=None, log=print):
        self.cfg, self.data, self.save_cfg, self.logp = cfg, data_dir, save_cfg, log
        os.makedirs(data_dir, exist_ok=True)
        self.tokens = TokenStore(os.path.join(data_dir, 'gapgpt_auth.json'))
        self.state_p = os.path.join(data_dir, 'gapgpt_state.json')
        self.models_p = os.path.join(data_dir, 'gapgpt_models.json')
        self._cv = threading.Condition()
        self._space_lock = threading.Lock()
        self._st_lock = threading.Lock()
        self._tok_lock = threading.Lock()
        self._last_send = 0.0
        self.inflight = 0
        self.ws_factory = None          # tests: callable(url) -> object with send / recv / settimeout / close
        self.http = None                # tests: callable(method, path, body, token) -> dict
        self.web = None                 # gapweb.GapWeb (hidden robot Chrome), set by the engine
        self.sleep = time.sleep
        self.dev_p = os.path.join(data_dir, 'gapgpt_device.json')
        self._dev_lock = threading.Lock()
        self._dev_try = 0.0
        self._via = ''

    # ---------------------------------------------------------- small helpers
    def log(self, m):
        try:
            self.logp('[GapGPT] ' + m)
        except Exception:
            pass

    def _state(self):
        try:
            s = json.load(open(self.state_p, encoding='utf-8'))
        except Exception:
            s = {}
        s.setdefault('blocked_until', 0); s.setdefault('pending_delete', []); s.setdefault('today', {})
        s.setdefault('fails', 0); s.setdefault('cool_until', 0)
        return s

    def _put(self, **kw):
        with self._st_lock:
            s = self._state(); s.update(kw)
            day = time.strftime('%Y-%m-%d')
            if s['today'].get('day') != day:
                s['today'] = {'day': day, 'n': {}}
            tmp = self.state_p + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(s, f, ensure_ascii=False)
            os.replace(tmp, self.state_p)
            return s

    def _edit(self, fn):
        with self._st_lock:
            s = self._state()
            day = time.strftime('%Y-%m-%d')
            if s['today'].get('day') != day:
                s['today'] = {'day': day, 'n': {}}
            fn(s)
            tmp = self.state_p + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(s, f, ensure_ascii=False)
            os.replace(tmp, self.state_p)
            return s

    def enabled(self):
        return self.cfg.get('gap_on', True) is not False

    def parallel(self):
        try:
            return max(1, min(MAX_PARALLEL, int(self.cfg.get('gap_parallel') or MAX_PARALLEL)))
        except (TypeError, ValueError):
            return MAX_PARALLEL

    # ---------------------------------------------------------- models and per-task routes
    def learned(self):
        try:
            return json.load(open(self.models_p, encoding='utf-8'))
        except Exception:
            return {}

    def learn(self, bot, mode, name=''):
        """a bot/mode pair the robot Chrome saw the real site send -> confirmed model"""
        bot, mode = str(bot or '').strip(), str(mode or '').strip()
        if not bot or is_banned(bot, mode, name):
            return None
        d = self.learned()
        mid = next((m['id'] for m in MODELS if m['bot'] == bot and (m.get('mode') or '') == mode), None)
        mid = mid or re.sub(r'[^a-z0-9.\-]+', '-', (bot + ('-' + mode if mode else '')).lower()).strip('-')
        d[mid] = {**d.get(mid, {}), 'bot': bot, 'mode': mode, 'name': name or d.get(mid, {}).get('name') or '', 'seen': time.time()}
        tmp = self.models_p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.models_p)
        return mid

    # ---------------------------------------------------------- reasoning effort (1.3.11)
    def _eff_fill(self, x, seen=None):
        """x['efforts'] = what the menus offer; x['eff_src'] = 'custom' (settings) | 'site' (seen on gapgpt.ir) | 'guess' | ''"""
        guess = effort_sort(x.get('efforts') or [])
        site = effort_sort((seen or {}).get('efforts_seen') or [])
        if (seen or {}).get('effort_key'):
            x['effort_key'] = seen['effort_key']
        cust = (self.cfg.get('gap_model_efforts') or {}).get(x['id'])
        if isinstance(cust, list):
            x['efforts'], x['eff_src'] = effort_sort(cust), 'custom'
        elif site:
            x['efforts'], x['eff_src'] = effort_sort(guess + site), 'site'
        else:
            x['efforts'], x['eff_src'] = guess, ('guess' if guess else '')
        x['efforts_guess'], x['efforts_site'] = guess, site
        return x

    def learn_effort(self, bot, mode, level, key='reasoning_effort'):
        """the real site sent this effort level with this bot -> the model takes it (shown with ✓ in the effort list)"""
        level = str(level or '').strip().lower()
        if not EFFORT_RE.match(level):
            return None
        mid = self.learn(bot, mode)
        if not mid:
            return None
        d = self.learned()
        e = d.get(mid) or {}
        e['efforts_seen'] = effort_sort((e.get('efforts_seen') or []) + [level])
        if key and key != 'reasoning_effort':
            e['effort_key'] = key
        d[mid] = e
        tmp = self.models_p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.models_p)
        return mid

    @staticmethod
    def effort_label(e):
        return effort_fa(e)

    def task_efforts(self):
        return {t: str(v) for t, v in (self.cfg.get('gap_efforts') or {}).items() if t in GAP_TASKS and v}

    def effort_for(self, task, model_id, pick=None):
        """the effort sent with this job: the one picked on the page ('model@high' / '@high') -> the one saved for the task
        -> the old global setting. Only a level the model takes; '' = the site's own default (nothing sent)"""
        try:
            m = self.model(model_id)
        except GapError:
            return ''
        ok = m.get('efforts') or []
        if not ok:
            return ''
        pe = str(pick or '').partition('@')[2].strip().lower()
        for e in (pe, self.task_efforts().get(task, ''), str(self.cfg.get('gap_effort') or '').lower()):
            if e == 'default':
                return ''
            if e and e in ok:
                return e
        return ''

    def set_efforts(self, efforts):
        cur = dict(self.cfg.get('gap_efforts') or {})
        for t, v in (efforts or {}).items():
            if t in GAP_TASKS:
                v = str(v or '').strip().lower()
                if v and not EFFORT_RE.match(v):
                    continue
                cur[t] = v                                  # '' = the site's default
        self.cfg['gap_efforts'] = {t: v for t, v in cur.items() if v}

    def set_model_efforts(self, me):
        """{model_id: [levels]} (a list, even empty = «this model has no effort choice») or None = back to guess / site"""
        cur = dict(self.cfg.get('gap_model_efforts') or {})
        ids = {m['id'] for m in self.models()}
        for mid, v in (me or {}).items():
            if mid not in ids:
                continue
            if v is None:
                cur.pop(mid, None)
            elif isinstance(v, list):
                cur[mid] = effort_sort(v)
        self.cfg['gap_model_efforts'] = cur

    # ---------------------------------------------------------- saved setups («پیش‌تنظیم»): model + effort for every task
    def presets(self):
        p = self.cfg.get('gap_presets') or {}
        return {str(k)[:40]: v for k, v in p.items() if isinstance(v, dict)}

    def preset(self, op, name):
        name = re.sub(r'\s+', ' ', str(name or '')).strip()[:40]
        if not name:
            raise GapError('GAP_PRESET', 'no name')
        ps = dict(self.presets())
        if op == 'save':
            ps[name] = {'routes': self.routes(), 'efforts': self.task_efforts(), 't': time.time()}
        elif op == 'load':
            p = ps.get(name)
            if not p:
                raise GapError('GAP_PRESET', name)
            self.cfg['gap_routes'] = {}
            self.set_routes({t: p.get('routes', {}).get(t, '') for t in GAP_TASKS})
            self.cfg['gap_efforts'] = {}
            self.set_efforts(p.get('efforts') or {})
            self.cfg['gap_preset'] = name
        elif op == 'delete':
            ps.pop(name, None)
            if self.cfg.get('gap_preset') == name:
                self.cfg['gap_preset'] = ''
        else:
            raise GapError('GAP_PRESET', op)
        self.cfg['gap_presets'] = ps
        if op == 'save':
            self.cfg['gap_preset'] = name
        return {'presets': sorted(ps), 'preset': self.cfg.get('gap_preset', '')}

    def models(self):
        out, lr = [], self.learned()
        for m in MODELS:
            x = dict(m); seen = lr.get(m['id'])
            if seen:
                x.update(bot=seen['bot'], mode=seen.get('mode', ''), ok=True)
            else:
                x['ok'] = False
            self._eff_fill(x, seen)
            out.append(x)
        for mid, v in lr.items():
            if not any(m['id'] == mid for m in MODELS):
                out.append(self._eff_fill({'id': mid, 'name': v.get('name') or (v['bot'] + (' · ' + v['mode'] if v.get('mode') else '')),
                                           'bot': v['bot'], 'mode': v.get('mode', ''), 'ok': True, 'learned': True}, v))
        return [m for m in out if not is_banned(m['id'], m['name'], m['bot'], m.get('mode'))]

    def model(self, mid):
        if is_banned(mid):
            raise GapError('GAP_FABLE')
        m = next((m for m in self.models() if m['id'] == mid), None)
        if not m:
            raise GapError('GAP_MODEL', mid)
        return m

    def routes(self):
        r = dict(DEFAULT_ROUTES)
        r.update({k: v for k, v in (self.cfg.get('gap_routes') or {}).items() if k in GAP_TASKS})
        return {t: ('' if is_banned(v) else str(v or '')) for t, v in r.items() if t in GAP_TASKS}

    def model_for(self, task, pick=None):
        """the GapGPT model for this task ('' = Gemini). An explicit page pick overrides the saved route for this job:
        'off' = only Gemini; a valid model id = that GapGPT model, including optional text tasks."""
        if task not in GAP_TASKS or not self.enabled():
            return ''
        r = self.routes().get(task, '')
        pick = str(pick or '').strip().partition('@')[0]             # 1.3.11: 'model@effort' / '@effort'
        if pick == 'off':
            return ''
        if task in FOLLOW and not r:                                  # 1.3.14: no own route -> same model as its parent task
            return self.model_for(FOLLOW[task], pick)
        # A user explicitly selecting GapGPT in the per-job menu must not silently fall back
        # merely because this optional task's saved route is blank/off.
        if pick and not is_banned(pick) and any(m['id'] == pick for m in self.models()):
            return pick
        return r

    def pick_info(self):
        """1.3.8: what the model menus on the writing / storyboard / studio pages need (cheap - no Chrome, no network)"""
        tok = self.token_info()['state']
        # 1.5.12 fix: token expired in the store but Chrome may still be logged in.
        # Try to renew from Chrome once (with a cooldown so repeated menu renders stay fast).
        ui_only = bool(self.cfg.get('gap_ui_only', False))
        if not ui_only and tok == 'expired' and self.enabled() and self.web is not None:
            last = self.__dict__.get('_pick_renew_t', 0)
            if time.time() - last > 120:
                self.__dict__['_pick_renew_t'] = time.time()
                try:
                    self.refresh()
                    tok = self.token_info()['state']
                except Exception:
                    pass
        b = self.blocked()
        ready = self.enabled() and (bool(self.web and self.web.has_profile()) if ui_only else tok in ('ok', 'renew'))
        return {'on': self.enabled(), 'ready': ready, 'token': tok, 'blocked': bool(b),
                'blocked_until': (b or {}).get('blocked_until', 0), 'routes': self.routes(), 'heavy': list(HEAVY),
                'optional': list(OPTIONAL), 'follow': {k: str(v) for k, v in FOLLOW.items()},
                'gap_tasks': list(GAP_TASKS),
                'efforts': self.task_efforts(), 'effort_fa': EFFORT_FA,
                'models': [{'id': m['id'], 'name': m['name'], 'ok': m.get('ok', False), 'efforts': m.get('efforts') or []} for m in self.models()]}

    def name_of(self, mid):
        m = next((m for m in self.models() if m['id'] == mid), None)
        return m['name'] if m else str(mid or '')

    @staticmethod
    def err_fa(e):
        """Persian one-liner for the «انجام شد با» line when GapGPT did not answer and Gemini took over"""
        code = getattr(e, 'code', '') or str(e).split(':')[0].strip()
        msg = ERR_FA.get(code)
        det = str(getattr(e, 'detail', '') or '')
        if code == 'GAP_BLOCKED' and det:
            return ERR_FA['GAP_BLOCKED'] + ' (' + det[:60] + ')'
        if not msg:
            return 'GapGPT جواب نداد: ' + redact(str(e))[:200]
        return msg + (' [' + redact(det)[:300] + ']' if det and code not in ('GAP_OFF', 'GAP_FABLE') else '')

    def set_routes(self, routes):
        cur = dict(self.cfg.get('gap_routes') or {})
        ids = {m['id'] for m in self.models()}
        for t, v in (routes or {}).items():
            if t not in GAP_TASKS:
                continue
            v = str(v or '').strip()
            if v and (v not in ids or is_banned(v)):
                continue
            cur[t] = v                                  # '' = this task stays on Gemini
        self.cfg['gap_routes'] = cur

    # ---------------------------------------------------------- HTTP (always direct: GapGPT is Iranian, no VPN / proxy)
    # 1.3.9: every connection tries the last way that worked first, then: direct <-> the app's proxy (connection errors),
    # Python's certificates -> Windows' own verifier (truststore) -> certifi (certificate errors). Each failure keeps its detail.
    def _proxy_url(self):
        p = str(self.cfg.get('proxy') or '').strip() or os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy') or ''
        if p and '://' not in p:
            p = 'http://' + p
        return p

    def _ctx(self, mode, install=True):
        cache = self.__dict__.setdefault('_ctxs', {})
        if mode not in cache:
            try:
                cache[mode] = ssl_context(mode)
            except ImportError:
                if not install or mode != 'truststore' or self.__dict__.get('_ts_tried'):
                    raise
                self._ts_tried = True
                self._pip('truststore>=0.9')
                cache[mode] = ssl_context(mode)
        return cache[mode]

    def _pip(self, spec):
        import subprocess, importlib
        try:
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', spec],
                           capture_output=True, timeout=300, creationflags=0x08000000 if os.name == 'nt' else 0)
        except Exception:
            pass
        importlib.invalidate_caches()

    def _net_plan(self):
        s = self._state().get('net') or {}
        routes = ['direct'] + (['proxy'] if self._proxy_url() else [])
        if self.cfg.get('gap_route') == 'system' and 'proxy' in routes:
            routes = ['proxy', 'direct']
        tls = list(TLS_MODES)
        for lst, k in ((routes, 'route'), (tls, 'tls')):
            if s.get(k) in lst:
                lst.remove(s[k]); lst.insert(0, s[k])
        return routes, tls, s

    def _with_net(self, fn, what):
        """fn(route, ssl_context) -> result. Network failures move to the next way; GapErrors (HTTP 401/429...) pass through."""
        routes, tls, saved = self._net_plan()
        ri = ti = 0
        tried, kind = [], 'conn'
        while ri < len(routes) and ti < len(tls) and len(tried) < 5:
            r, t = routes[ri], tls[ti]
            try:
                ctx = self._ctx(t)
            except Exception as e:
                tried.append('%s/%s: %s' % (r, t, 'not installed (%s)' % type(e).__name__)); ti += 1
                continue
            try:
                out = fn(r, ctx)
            except GapError:
                raise
            except Exception as e:
                kind, det = net_kind(e)
                tried.append('%s/%s: %s' % (r, t, det))
                if kind == 'cert':
                    ti += 1; continue
                if kind in ('dns', 'timeout', 'conn', 'proxy', 'tls'):
                    ri += 1; continue
                break                                       # the server answered (HTTP status) -> another way will not help
            if (saved.get('route'), saved.get('tls')) != (r, t):
                self._put(net={'route': r, 'tls': t, 't': time.time()})
            return out
        code = {'cert': 'GAP_CERT', 'dns': 'GAP_DNS', 'http': 'GAP_WS_HTTP'}.get(kind, 'GAP_NET')
        raise GapNet(code, redact('%s %s' % (what, ' | '.join(tried))))

    def _open(self, route, ctx, req, timeout):
        px = self._proxy_url()
        ph = urllib.request.ProxyHandler({} if route == 'direct' else {'http': px, 'https': px})
        return urllib.request.build_opener(ph, urllib.request.HTTPSHandler(context=ctx)).open(req, timeout=timeout)

    # ---------------------------------------------------------- device identity (1.3.10)
    # GapGPT binds a login to the device it was made on. The login is made in the robot Chrome, so the app sends what that
    # Chrome sends: its User-Agent, client hints, any extra header the site adds, its cookies, its chat-channel address.
    def device(self):
        try:
            with open(self.dev_p, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def save_device(self, d, src='chrome'):
        cur = self.device()
        for k, v in (d or {}).items():
            if v in (None, '', {}, []):
                continue
            cur[k] = v
        cur['t'], cur['src'] = time.time(), src
        tmp = self.dev_p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.dev_p)
        return cur

    def _hdrs(self, token=None):
        dv = self.device()
        h = {'User-Agent': dv.get('ua') or CHROME_UA, 'Accept': 'application/json, text/plain, */*', 'Origin': ORIGIN,
             'Referer': ORIGIN + '/', 'Accept-Language': dv.get('lang') or 'fa-IR,fa;q=0.9,en-US;q=0.8,en;q=0.7'}
        for k, v in (dv.get('headers') or {}).items():
            if str(k).lower() not in DROP_H and not str(k).startswith(':') and isinstance(v, str) and '\n' not in v and '\r' not in v:
                h[canon_h(k)] = v
        if dv.get('cookie') and '\n' not in dv['cookie']:
            h['Cookie'] = dv['cookie']
        if token:
            h['Authorization'] = (dv.get('auth_scheme') or 'Bearer') + ' ' + token
        return h

    def _ws_url(self):
        u = str(self.device().get('ws_url') or '')
        a, b = urllib.parse.urlparse(u), urllib.parse.urlparse(WS_URL)
        if u and a.scheme == b.scheme and a.netloc == b.netloc and a.path.startswith('/ws') and 'eyJ' not in u:
            return u
        return WS_URL

    def _frame_fix(self, payload):
        """message version / client fields exactly as the site sent them last time"""
        dv = self.device()
        for k, v in (dv.get('frame') or {}).items():
            if k not in ('event', 'rid', 'data', 'token'):
                payload[k] = v
        d = payload.get('data') or {}
        for k, v in (dv.get('data_extra') or {}).items():
            d.setdefault(k, v)
        av = (dv.get('action') or {}).get('version')
        if av is not None and isinstance(d.get('action'), dict):
            d['action']['version'] = av
        return payload

    def _device_sync(self, force=False):
        """read the identity again from the robot Chrome (hidden). True when something was learned"""
        w = self.web
        if w is None or not w.has_profile() or not w.playwright_ok():
            return False
        with self._dev_lock:
            if not force and time.time() - self._dev_try < 300:
                return False
            self._dev_try = time.time()
            try:
                d = w.sync_device()
            except Exception as e:
                self.log('device sync failed: %s' % e)
                return False
            ok = bool(d and d.get('ua'))
            self.log('device learned from Chrome (%s)' % ('ok' if ok else 'nothing'))
            return ok

    def _http(self, method, path, body=None, token=None, timeout=20):
        if self.http:
            return self.http(method, path, body, token)
        try:
            r = self._http1(method, path, body, token, timeout); self._via = 'app'
            return r
        except GapAuth as e:
            if e.code != 'GAP_DEVICE':
                raise
            first = e
        if self._device_sync():
            try:
                r = self._http1(method, path, body, token, timeout); self._via = 'app, after learning the device from Chrome'
                return r
            except GapAuth as e:
                if e.code != 'GAP_DEVICE':
                    raise
                first = e
        w = self.web
        if w is not None and self.cfg.get('gap_browser', True) is not False and w.has_profile() and w.playwright_ok():
            try:
                r = self._http_chrome(method, path, body, token, timeout); self._via = 'chrome (the app itself is still refused)'
                return r
            except GapAuth as e:
                if e.code != 'GAP_DEVICE':
                    raise
                first = e
        if self._main_fallback():                       # 1.5.4: the robot becomes a copy of your main Chrome, then once more
            tok = (self.tokens.load() or {}).get('access') or token
            try:
                r = self._http1(method, path, body, tok, timeout); self._via = 'app, with your main Chrome\'s login'
                return r
            except GapAuth as e:
                if e.code != 'GAP_DEVICE':
                    raise
            r = self._http_chrome(method, path, body, tok, timeout); self._via = 'chrome copied from your main Chrome'
            return r
        raise first

    def _main_fallback(self, force=False):
        """1.5.4 (your rule): device_mismatch although you are logged in -> use your own main Chrome's login (gapweb.use_main_chrome).
        At most once every gap_main_chrome_every_s (6 h) by itself; True when the robot now has that login"""
        w = self.web
        if w is None or self.cfg.get('gap_main_chrome', True) is False or not hasattr(w, 'use_main_chrome') or not w.playwright_ok():
            return False
        with self._dev_lock:
            last = float((self._state().get('main_try') or 0))
            if not force and time.time() - last < float(self.cfg.get('gap_main_chrome_every_s') or 6 * 3600):
                return False
            self._put(main_try=time.time())
            try:
                r = w.use_main_chrome()
            except Exception as e:
                self.log('main chrome fallback failed: %s' % e)
                return False
            self._put(main_res={'ok': bool(r.get('ok')), 'msg_fa': r.get('msg_fa', ''), 't': time.time()})
            self.log('main chrome fallback: %s' % (r.get('msg_fa') or r))
            return bool(r.get('ok'))

    def _http_chrome(self, method, path, body, token, timeout):
        """the same API call made by the robot Chrome itself (its own cookies, User-Agent and device)"""
        h = {k: v for k, v in self._hdrs(token).items()
             if k.lower() not in ('user-agent', 'origin', 'referer', 'cookie', 'accept-language') and not k.lower().startswith('sec-')}
        try:
            st, txt = self.web.fetch(method, BASE + path, body, h, timeout)
            msg = re.sub(r'\s+', ' ', str(txt or ''))[:200]
            if st in (401, 403) and is_device_err(msg):
                # 1.5.4: the page's OWN login (its fresh token, else only its cookies) instead of the saved token
                fresh = None
                try:
                    fresh = self.web.renew_tokens()
                except Exception:
                    fresh = None
                if fresh and fresh.get('access') and fresh['access'] != token:
                    h2 = dict(h); h2['Authorization'] = (self.device().get('auth_scheme') or 'Bearer') + ' ' + fresh['access']
                    st, txt = self.web.fetch(method, BASE + path, body, h2, timeout)
                    if 200 <= int(st or 0) < 300:
                        self.save_tokens(fresh['access'], fresh.get('refresh') or '', 'chrome')
                msg = re.sub(r'\s+', ' ', str(txt or ''))[:200]
                if st in (401, 403) and is_device_err(msg):
                    st, txt = self.web.fetch(method, BASE + path, body, {k: v for k, v in h.items() if k.lower() != 'authorization'}, timeout)
        except Exception as e:
            raise GapNet('GAP_NET', 'chrome: %s' % str(e)[:150])
        msg = re.sub(r'\s+', ' ', str(txt or ''))[:200]
        if st in (401, 403):
            raise GapAuth('GAP_DEVICE' if is_device_err(msg) else 'GAP_LOGIN', 'chrome HTTP %d %s' % (st, msg))
        if st == 429:
            raise GapNet('GAP_429', msg)
        if not 200 <= int(st or 0) < 300:
            raise GapNet('GAP_HTTP', 'chrome %s HTTP %s %s' % (path.split('?')[0], st, msg[:120]))
        try:
            return json.loads(txt) if str(txt).strip() else {}
        except ValueError:
            return {'raw': str(txt)[:200]}

    def _http1(self, method, path, body=None, token=None, timeout=20):
        h = self._hdrs(token)
        data = None
        if body is not None:
            data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'

        def go(route, ctx):
            req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
            try:
                with self._open(route, ctx, req, timeout) as r:
                    return r.read().decode('utf-8', 'ignore')
            except urllib.error.HTTPError as e:
                msg = e.read().decode('utf-8', 'ignore')[:200]
                if e.code in (401, 403):
                    raise GapAuth('GAP_DEVICE' if is_device_err(msg) else 'GAP_LOGIN', 'HTTP %d %s' % (e.code, msg))
                if e.code == 429:
                    raise GapNet('GAP_429', msg)
                raise GapNet('GAP_HTTP', '%s HTTP %d %s' % (path.split('?')[0], e.code, re.sub(r'\s+', ' ', msg)[:120]))
        raw = self._with_net(go, path.split('?')[0])
        try:
            return json.loads(raw) if raw.strip() else {}
        except ValueError:
            return {'raw': raw[:200]}

    # ---------------------------------------------------------- tokens
    def save_tokens(self, access, refresh='', source='manual'):
        acc, ref = classify_jwts([access, refresh])
        acc = acc or str(access or '').strip()
        ref = ref or str(refresh or '').strip()
        if not acc and not ref:
            raise GapError('GAP_LOGIN', 'no token')
        self.tokens.save(acc, ref, source)
        self.log('token saved (%s)' % source)
        return self.token_info()

    def token_info(self):
        t = self.tokens.load()
        acc, ref = t.get('access', ''), t.get('refresh', '')
        exp, rexp = jwt_exp(acc), jwt_exp(ref)
        now = time.time()
        state = 'none'
        if acc and (not exp or exp > now + 60):
            state = 'ok'
        elif ref and (not rexp or rexp > now + 60):
            state = 'renew'                          # access is old, refresh still valid: renewed on next use
        elif acc or ref:
            state = 'expired'
        return {'state': state, 'exp': exp, 'refresh': bool(ref), 'refresh_exp': rexp, 'source': t.get('source', ''),
                'saved': t.get('saved', 0)}

    def refresh(self):
        t = self.tokens.load()
        ref = t.get('refresh', '')
        if ref and (not jwt_exp(ref) or jwt_exp(ref) > time.time() + 30):
            try:
                j = self._http('POST', '/api/v1/token/refresh', {'refresh': ref})
                acc = j.get('access') or j.get('access_token')
                if acc:
                    self.tokens.save(acc, j.get('refresh') or j.get('refresh_token') or ref, 'refresh')
                    self.log('access token renewed')
                    return acc
            except GapNet:
                raise
            except GapError as e:
                self.log('refresh rejected: %s' % e)
        if self.web is not None and self.web.has_profile():          # the robot Chrome is still logged in -> read a fresh token there
            r = self.web.renew_tokens()
            if r and r.get('access'):
                self.tokens.save(r['access'], r.get('refresh', ''), 'chrome')
                return r['access']
        raise GapAuth('GAP_LOGIN')

    def access_token(self, force=False):
        with self._tok_lock:
            t = self.tokens.load()
            acc = t.get('access', '')
            if acc and not force and (not jwt_exp(acc) or jwt_exp(acc) > time.time() + 120):
                return acc
            return self.refresh()

    # ---------------------------------------------------------- quota / limits
    def blocked(self):
        s = self._state()
        if s.get('blocked_until', 0) > time.time():
            return s
        return None

    def _block(self, lim):
        until = parse_when((lim or {}).get('next')) or time.time() + 30 * 60
        until = min(until, time.time() + 26 * 3600)
        self._put(blocked_until=until, block_msg=(lim or {}).get('message') or '', block_status=(lim or {}).get('status') or '')
        self.log('limit reached -> paused until %s' % time.strftime('%H:%M', time.localtime(until)))
        return until

    def profile(self):
        """plan + limits from GapGPT (for the test button and the status line)"""
        j = self._http('GET', '/api/v1/profile', token=self.access_token())
        sub, lim = j.get('subscription') or {}, j.get('limits') or {}
        out = {'plan': sub.get('subtype') or sub.get('name') or '', 'valid_until': sub.get('human_readable_end_time') or '',
               'three_hour': sub.get('three_hour_gpt4_gen_limit'), 'daily': sub.get('daily_gpt4_gen_limit'),
               'limited': bool(lim.get('message_limited')), 'next': lim.get('next_message_time')}
        if out['limited']:
            self._block({'status': 'message_limit', 'next': out['next'], 'message': 'profile: message_limited'})
        self._put(profile=out, profile_t=time.time())
        return out

    # ---------------------------------------------------------- chat cleanup (no history)
    def delete_chat(self, chat):
        if not chat:
            return True
        try:
            self._http('POST', '/api/v1/delete_chat/%s' % chat, {'deleted': True}, token=self.access_token(), timeout=15)
            return True
        except Exception as e:
            self.log('delete failed for %s…: %s' % (chat[:6], e))
            self._edit(lambda s: s['pending_delete'].append(chat) if chat not in s['pending_delete'] else None)
            return False

    def flush_pending(self):
        """chats whose delete failed earlier (only chats this app created)"""
        todo = list(self._state().get('pending_delete') or [])
        done = []
        for c in todo[:20]:
            try:
                self._http('POST', '/api/v1/delete_chat/%s' % c, {'deleted': True}, token=self.access_token(), timeout=15)
                done.append(c)
            except GapAuth:
                break
            except GapNet as e:
                if re.search(r'HTTP 404', str(e)):
                    done.append(c)                     # already gone
                else:
                    break
            except Exception:
                break
        if done:
            self._edit(lambda s: s.__setitem__('pending_delete', [c for c in s['pending_delete'] if c not in done]))
        return len(done)

    # ---------------------------------------------------------- transports
    def _ws_connect(self):
        if self.ws_factory:
            return self.ws_factory(WS_URL)
        try:
            import websocket  # websocket-client
        except ImportError:
            websocket = self._install_ws()
        host = urllib.parse.urlparse(WS_URL).hostname or 'gapgpt.ir'
        url = self._ws_url()

        def go(route, ctx):
            hd = ['%s: %s' % (k, v) for k, v in self._hdrs().items() if k not in ('Origin', 'Accept', 'Referer')]
            kw = {'timeout': float(self.cfg.get('gap_connect_s') or 10), 'header': hd, 'origin': ORIGIN,
                  'sslopt': {'context': ctx}}
            if route == 'direct':
                kw['http_no_proxy'] = [host, '.' + host]               # ignore a VPN's proxy variables
            else:
                u = urllib.parse.urlparse(self._proxy_url())
                kw.update(http_proxy_host=u.hostname, http_proxy_port=u.port or 80,
                          proxy_type='http' if u.scheme in ('http', 'https') else u.scheme)
                if u.username:
                    kw['http_proxy_auth'] = (urllib.parse.unquote(u.username), urllib.parse.unquote(u.password or ''))
            return websocket.create_connection(url, **kw)
        return self._with_net(go, 'ws')

    def _install_ws(self):
        import subprocess, importlib
        try:
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', 'websocket-client>=1.6'],
                           capture_output=True, timeout=300, creationflags=0x08000000 if os.name == 'nt' else 0)
            importlib.invalidate_caches()
            import websocket
            return websocket
        except Exception:
            raise GapError('GAP_NO_LIB')

    @staticmethod
    def _is_timeout(e):
        return isinstance(e, TimeoutError) or 'timeout' in type(e).__name__.lower() or 'timed out' in str(e).lower()

    def _ws_run(self, payload, coll, deadline):
        """direct chat channel. returns 'done' | 'limit' | 'auth' | 'error' | 'closed' | 'idle' | 'deadline'"""
        ws = self._ws_connect()
        idle = float(self.cfg.get('gap_idle_s') or 120)
        try:
            try:
                ws.send(json.dumps(payload))
            except Exception as e:
                raise GapNet('GAP_NET', 'send: %s' % str(e)[:120])
            rd = getattr(ws, 'recv_data', None) if not self.ws_factory else None
            while time.time() < deadline:
                try:
                    ws.settimeout(max(1.0, min(idle, deadline - time.time())))
                    if rd:                                         # real socket: also see the server's close code
                        op, raw = rd()
                        if op == 8:
                            coll.close = close_info(raw)
                            return 'closed'
                        if isinstance(raw, (bytes, bytearray)):
                            raw = raw.decode('utf-8', 'ignore')
                    else:
                        raw = ws.recv()
                except Exception as e:
                    if not self._is_timeout(e):
                        coll.close = net_kind(e)[1]
                    return 'idle' if self._is_timeout(e) else 'closed'
                if raw in (None, '', b''):
                    return 'closed'
                try:
                    msg = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                r = coll.feed(msg)
                if r in ('done', 'limit', 'auth', 'error'):
                    return r
            return 'deadline'
        finally:
            try:
                ws.close()
            except Exception:
                pass

    def _recover(self, coll, deadline):
        """the socket dropped after GapGPT accepted the message: GapGPT keeps writing on its side -> read the chat"""
        if not coll.chat:
            return 'closed'
        errs = 0
        poll = float(self.cfg.get('gap_poll_s') or 4)
        while time.time() < deadline:
            try:
                h = self._http('GET', '/api/v1/get_chat/token/%s' % coll.chat, token=self.access_token())
                errs = 0
                msgs = h.get('messages') if isinstance(h.get('messages'), list) else ((h.get('chat') or {}).get('messages') or [])
                m = next((x for x in msgs if coll.mtoken and x.get('token') == coll.mtoken), None) or (msgs[-1] if msgs else None)
                if m:
                    if not coll.mtoken and m.get('token'):
                        coll.mtoken = str(m['token'])
                    r = coll.snapshot(m)
                    if r in ('done', 'error'):
                        return r
            except GapAuth:
                return 'auth'
            except Exception:
                errs += 1
                if errs >= 15:
                    break
            self.sleep(poll)
        return 'deadline'

    def _space(self):
        """small human-like gap between two sends (also across the 3 parallel slots)"""
        gap = float(self.cfg.get('gap_gap_s') or 2.5)
        with self._space_lock:
            wait = self._last_send + gap + random.uniform(0.2, 1.2) - time.time()
            if wait > 0:
                self.sleep(wait)
            self._last_send = time.time()

    def _one(self, text, model, deadline, transport, effort=None, attachment_paths=None):
        token = '' if transport == 'ui' else self.access_token()
        if effort is None:
            effort = self.cfg.get('gap_effort') or ''
        payload = self._frame_fix(build_payload(text, model, token, effort))
        if transport == 'ui':
            payload['_ui_model_name'] = model.get('name', '')
            payload['_ui_effort'] = effort or ''
        if attachment_paths:
            payload['attachment_paths'] = [os.path.abspath(str(p)) for p in attachment_paths]
            if transport != 'ui':
                raise GapError('GAP_UPLOAD_BROWSER', 'attachments require the logged-in browser UI')
        coll = Collector(require_final_text=transport == 'ui')
        if transport == 'ws':
            r = self._ws_run(payload, coll, deadline)
            if r in ('closed', 'idle') and coll.acked:
                r = self._recover(coll, deadline)
        else:
            r = self.web.run(payload, coll, deadline, transport)
        return r, coll

    def _one_auth(self, text, model, deadline, transport, effort='', attachment_paths=None):
        """one try; a refused login is renewed - or, for 'this session belongs to another device', the device is
        learned again from the robot Chrome - and tried once more. Still refused -> GapAuth (the caller goes on to Chrome)"""
        if transport == 'ui':
            return self._one(text, model, deadline, transport, effort, attachment_paths=attachment_paths)
        try:
            r, coll = self._one(text, model, deadline, transport, effort, attachment_paths=attachment_paths)
            if r == 'error' and is_device_err(coll.error):
                r = 'auth'
            if r != 'auth' or coll.acked:
                return r, coll
            e = GapAuth('GAP_DEVICE' if is_device_err(coll.error) else 'GAP_LOGIN', coll.error)
        except GapAuth as x:
            e = x
        if e.code == 'GAP_DEVICE' or is_device_err(e.detail):
            if transport != 'ws' or not self._device_sync():
                raise GapAuth('GAP_DEVICE', e.detail)
        else:
            self.access_token(force=True)                # GapAuth when nothing can renew it
        r, coll = self._one(text, model, deadline, transport, effort, attachment_paths=attachment_paths)
        if r == 'error' and is_device_err(coll.error):
            r = 'auth'
        if r == 'auth' and not coll.acked:
            raise GapAuth('GAP_DEVICE' if is_device_err(coll.error) else 'GAP_LOGIN', coll.error)
        return r, coll

    def _transports(self):
        ts = ['ws']
        if self.cfg.get('gap_browser', True) is not False and self.web is not None and self.web.has_profile():
            if getattr(self.web, 'real_chrome', False):
                return ['ui']
            ts += ['page', 'ui']
        return ts

    # ---------------------------------------------------------- 1.5.4: «این پیام خیلی طولانی است»
    @staticmethod
    def compact(text):
        """the same prompt with less padding: no trailing / repeated spaces, at most one empty line in a row"""
        t = re.sub(r'[ \t\u00a0]+', ' ', str(text or ''))
        t = re.sub(r' *\n *', '\n', t)
        return re.sub(r'\n{3,}', '\n\n', t).strip()

    def long_limits(self):
        return dict(self._state().get('too_long') or {})

    def _learn_long(self, key, n):
        def f(s):
            d = s.setdefault('too_long', {})
            d[key] = int(min(int(d.get(key) or 10 ** 9), int(n)))
        self._edit(f)

    def _long_plan(self, model_id, effort, task):
        """the ways to try a prompt that may be too long: this model and effort -> the same model with less thinking (the
        thinking budget comes out of the same room) -> the long-text model (gap_long_model, default Gemini 4 Carbon)"""
        plan = [(model_id, effort or '')]
        try:
            ok = [e for e in (self.model(model_id).get('efforts') or [])]
        except GapError:
            ok = []
        if effort and effort in ok:
            for e in reversed(effort_sort(ok)[:effort_sort(ok).index(effort)]):
                plan.append((model_id, e))
        lm = str(self.cfg.get('gap_long_model') or 'gemini-4-carbon')
        if lm and lm != model_id and not is_banned(lm):
            try:
                self.model(lm)
                plan.append((lm, self.effort_for(task, lm)))
            except GapError:
                pass
        return plan

    def ask(self, prompt, model_id, json_mode=False, task='', timeout=None, effort=None, attachment_paths=None, keep_raw=False):
        """Send the complete request with the chosen model and effort, or raise GapError."""
        if effort is None:
            try:
                effort = self.effort_for(task, model_id)
            except Exception:
                effort = ''
        return self._ask1(prompt, model_id, json_mode=json_mode, task=task, timeout=timeout, effort=effort or '',
                          attachment_paths=attachment_paths, keep_raw=keep_raw)

    def _ask1(self, prompt, model_id, json_mode=False, task='', timeout=None, effort=None, attachment_paths=None, keep_raw=False):
        """one GapGPT answer with this exact model / effort"""
        if not self.enabled():
            raise GapError('GAP_OFF')
        if is_banned(model_id):
            raise GapError('GAP_FABLE')
        b = self.blocked()
        if b:
            raise GapLimit('GAP_BLOCKED', time.strftime('%H:%M', time.localtime(b['blocked_until'])))
        main_chrome = getattr(self.web, 'real_chrome', False) is True
        ui_only = bool(self.cfg.get('gap_ui_only', False) or main_chrome)
        if ui_only and (self.web is None or self.cfg.get('gap_browser', True) is False):
            raise GapError('GAP_UI_REQUIRED')
        if main_chrome:
            self.web.require_main_endpoint()
        s = self._state()
        if s.get('cool_until', 0) > time.time():
            cause = s.get('cool_cause') or s.get('last_err') or ''
            if not (main_chrome and (any(code in cause for code in (
                    'CHROME_NO_DEBUG_PORT', 'MAIN_CHROME_CLOSE_FIRST', 'MAIN_CHROME_PROFILE_OR_WINDOW_MISMATCH'))
                    or (s.get('cool_transport') and s['cool_transport'] != 'ui'))):
                until = time.strftime('%H:%M:%S', time.localtime(s['cool_until']))
                raise GapNet('GAP_COOL', f'{until}' + (f' · {redact(cause)[:180]}' if cause else ''))
        model = self.model(model_id)
        if effort is None:
            effort = self.effort_for(task, model_id)
        elif effort and effort not in (model.get('efforts') or []):
            effort = ''
        if json_mode:
            separator = ' ' if attachment_paths and '\n' not in prompt else '\n\n'
            prompt = prompt.rstrip() + separator + 'Return ONLY the JSON object, with no markdown fences and no text before or after it.'
        heavy = re.search(r'opus|astra|sol|terra|hydrogen|carbon', model['id'])
        deadline = time.time() + float(timeout or self.cfg.get('gap_timeout_s') or (840 if ui_only else 600 if heavy else 300))
        with self._cv:                                             # at most 3 (or fewer, from settings) at the same time
            if not self._cv.wait_for(lambda: self.inflight < self.parallel(), timeout=max(5.0, min(240.0, deadline - time.time() - 30))):
                raise GapNet('GAP_BUSY')
            self.inflight += 1
        chats = []
        try:
            self._space()
            last_err, errs = None, []

            def note(t, e):
                errs.append((e, '%s: %s%s' % (t, e.code, (' ' + e.detail) if e.detail else '')))
                self.log('%s failed: %s' % (t, e))
            if attachment_paths or ui_only:
                if self.web is None or self.cfg.get('gap_browser', True) is False:
                    code = 'GAP_UPLOAD_BROWSER' if attachment_paths else 'GAP_UI_REQUIRED'
                    raise GapError(code, 'the real Chrome UI must be available and logged into GapGPT')
                ts = ['ui']  # all interaction is through the site UI; no WS/page request fallback
            else:
                ts = self._transports()
            main_done = False
            k_t = 0
            while k_t < len(ts):
                transport = ts[k_t]; k_t += 1
                try:
                    r, coll = self._one_auth(prompt, model, deadline, transport, effort, attachment_paths=attachment_paths)
                except (GapNet, GapAuth) as e:                   # refused login / no way through: try the next transport
                    last_err = e; note(transport, e)
                    if (k_t >= len(ts) and not main_done and any(isinstance(x[0], GapAuth) and x[0].code == 'GAP_DEVICE' for x in errs)
                            and time.time() < deadline - 60):
                        main_done = True                          # 1.5.4: every way said device_mismatch -> your main Chrome's login
                        if self._main_fallback():
                            ts = self._transports(); k_t = 0
                            errs.append((None, 'main chrome: the robot now has your main Chrome\'s login - tried again'))
                    continue
                if coll.chat and transport != 'ui':
                    chats.append(coll.chat)
                if coll.remaining is not None:
                    self._put(remaining=coll.remaining, remaining_t=time.time())
                if r == 'limit':
                    self._block(coll.limit)
                    raise GapLimit('GAP_BLOCKED', (coll.limit or {}).get('message', ''))
                if r == 'auth':
                    raise GapAuth('GAP_LOGIN', coll.error)
                if r == 'error':
                    raise GapError('GAP_TOO_LONG' if is_too_long(coll.error) else 'GAP_REPLY', coll.error)
                txt = coll.text()
                if r == 'done':
                    if not txt:
                        raise GapError('GAP_EMPTY')
                    try:
                        data = parse_json(txt, allow_control=keep_raw) if json_mode else txt
                    except GapError:
                        if not keep_raw:
                            raise
                        data = {'raw_reply': txt}
                    reserve = int(self.cfg.get('gap_reserve') if self.cfg.get('gap_reserve') is not None else 20)
                    if coll.remaining is not None and coll.remaining <= reserve:
                        self._block({'status': 'reserve', 'next': None, 'message': ERR_FA['GAP_RESERVE']})
                    self._ok(model, transport)
                    t_end = time.time()
                    served = next((v for k, v in coll.served.items() if k not in ('mode', 'model_mode') and v and v.lower() not in (model['bot'].lower(), (model.get('mode') or '').lower())), '')
                    return {'text': txt, 'data': data, 'model': model['id'], 'name': model['name'], 'via': transport,
                            '_ui_receipt': coll.ui_receipt,
                            'route_unverified': coll.ui_route_unverified,
                            'effort_unavailable': coll.ui_effort_unavailable,
                            'remaining': coll.remaining, 'effort': '' if coll.ui_effort_unavailable else (effort or ''),
                            'thought': bool(coll.thought or coll.reasoning),
                            'secs': round(t_end - (coll.t_ack or t_end), 1), 'think_secs': round((coll.t_text or t_end) - (coll.t_ack or t_end), 1),
                            'served': served, 'served_all': dict(coll.served)}
                if r == 'deadline':
                    last_err = GapNet('GAP_TIMEOUT', 'deadline')
                elif not coll.acked and r in ('closed', 'idle'):
                    last_err = GapNet('GAP_REJECT', '%s before GapGPT accepted the message (%s)' % (
                        'closed' if r == 'closed' else 'no answer', getattr(coll, 'close', '') or 'no close code'))
                else:
                    last_err = GapNet('GAP_NET', r + ((' ' + coll.close) if getattr(coll, 'close', '') else ''))
                note(transport, last_err)
                if coll.acked:                                     # GapGPT took the message: do not send it again elsewhere
                    break
            if errs:
                if 'page' not in self._transports():
                    errs.append((None, 'chrome: backup not set up (log in once with «ورود به GapGPT»)'))
                e0 = next((x[0] for x in errs if isinstance(x[0], GapAuth)), None) or errs[0][0]
                last_err = type(e0)(e0.code, redact(' | '.join(x[1] for x in errs))[:600])
            self._fail(last_err, 'ui' if ui_only or attachment_paths else '')
            raise last_err or GapNet('GAP_NET')
        except GapError as e:
            self._put(last_err=str(e)[:200], last_err_t=time.time())
            raise
        finally:
            with self._cv:
                self.inflight -= 1
                self._cv.notify_all()
            for c in chats:
                self.delete_chat(c)
            if not self.cfg.get('gap_ui_only', False) and self._state().get('pending_delete'):
                threading.Thread(target=self._safe_flush, daemon=True).start()

    def _safe_flush(self):
        try:
            self.flush_pending()
        except Exception:
            pass

    def _ok(self, model, via):
        def f(s):
            n = s['today'].setdefault('n', {}); n[model['id']] = n.get(model['id'], 0) + 1
            s.update(fails=0, cool_until=0, cool_cause='', cool_transport='', last_ok=time.time(),
                     last_model=model['name'], last_via=via)
        self._edit(f)

    def reset_network_pause(self):
        self._put(cool_until=0, fails=0, cool_cause='', cool_transport='')

    def _fail(self, e, transport=''):
        def f(s):
            s['fails'] = int(s.get('fails') or 0) + 1
            if s['fails'] >= 3:
                s.update(cool_until=time.time() + 600, fails=0, cool_cause=redact(str(e))[:200], cool_transport=transport)
        if isinstance(e, GapNet):
            self._edit(f)

    # ---------------------------------------------------------- UI
    def status(self):
        s = self._state()
        now = time.time()
        b = s.get('blocked_until', 0)
        try:
            import importlib.util
            lib = bool(self.ws_factory) or importlib.util.find_spec('websocket') is not None
        except Exception:
            lib = False
        return {'on': self.enabled(), 'token': self.token_info(), 'blocked': b > now, 'blocked_until': b,
                'block_msg': s.get('block_msg', '') if b > now else '', 'remaining': s.get('remaining'),
                'remaining_t': s.get('remaining_t', 0), 'cool': s.get('cool_until', 0) > now,
                'cool_until': s.get('cool_until', 0), 'cool_cause': s.get('cool_cause') or (s.get('last_err', '') if s.get('cool_until', 0) > now else ''),
                'last_ok': s.get('last_ok', 0), 'last_model': s.get('last_model', ''), 'last_via': s.get('last_via', ''),
                'last_err': s.get('last_err', ''), 'today': (s.get('today') or {}).get('n', {}) if (s.get('today') or {}).get('day') == time.strftime('%Y-%m-%d') else {},
                'pending_delete': len(s.get('pending_delete') or []), 'inflight': self.inflight, 'parallel': self.parallel(),
                'profile': s.get('profile') or {}, 'lib': lib, 'main_chrome': s.get('main_res') or {}, 'models': self.models(), 'routes': self.routes(),
                'heavy': list(HEAVY), 'optional': list(OPTIONAL), 'gap_tasks': list(GAP_TASKS), 'suggest': SUGGEST, 'reserve': self.cfg.get('gap_reserve', 20),
                'efforts': self.task_efforts(), 'effort_fa': EFFORT_FA, 'effort_order': EFFORTS,
                'presets': sorted(self.presets()), 'preset': self.cfg.get('gap_preset', ''),
                'browser_on': self.cfg.get('gap_browser', True) is not False,
                'browser': self.web.state() if self.web is not None else {'available': False}}

    def test(self, model_id=''):
        """«تست اتصال»: token -> profile/limits -> one tiny message on the chosen model -> delete that chat"""
        rep = []
        self._put(cool_until=0, fails=0)                       # 1.3.9: a manual test never waits for the rest period

        def step(name, fn):
            t0 = time.time()
            try:
                v = fn()
                rep.append({'step': name, 'ok': True, 'ms': int(1000 * (time.time() - t0)), 'info': v})
                return v
            except Exception as e:
                code = getattr(e, 'code', '') or type(e).__name__
                rep.append({'step': name, 'ok': False, 'ms': int(1000 * (time.time() - t0)), 'err': str(e)[:200],
                            'fa': ERR_FA.get(code, '')})
                return None

        if step('token', lambda: (self.access_token() and self.token_info()['state'])) is None:
            return {'ok': False, 'steps': rep}
        step('profile', self.profile)
        mid = model_id or self.routes().get('script') or 'gemini-4-carbon'
        b = self.blocked()
        if b:
            rep.append({'step': 'message', 'ok': False, 'err': 'blocked', 'fa': ERR_FA['GAP_BLOCKED']})
        else:
            r = step('message', lambda: (lambda x: {'model': x['name'], 'via': x['via'], 'reply': x['text'][:80],
                                                      'remaining': x.get('remaining')})(
                self.ask('Reply with exactly one word: pong', mid, timeout=120)))
            if r:
                self.learn(self.model(mid)['bot'], self.model(mid).get('mode', ''), self.model(mid)['name'])
        step('cleanup', lambda: {'deleted_pending': self.flush_pending(), 'left': len(self._state().get('pending_delete') or [])})
        return {'ok': all(x['ok'] for x in rep if x['step'] in ('token', 'message')), 'steps': rep, 'status': self.status()}

    def diagnose(self):
        """1.3.9 «🩺 عیب‌یابی»: every layer from DNS to the chat channel, no message is sent (costs nothing).
        Returns {'ok', 'steps', 'verdict', 'text'}; the text never contains the login token."""
        import platform
        self._put(cool_until=0, fails=0)                       # the user is testing on purpose: no rest period
        host = urllib.parse.urlparse(BASE).hostname or 'gapgpt.ir'
        port = urllib.parse.urlparse(BASE).port or (443 if BASE.startswith('https') else 80)
        steps = []

        def add(k, ok, info, ms=None, fa=''):
            steps.append({'k': k, 'ok': bool(ok), 'info': redact(info)[:420], 'ms': ms, 'fa': fa})

        def timed(fn):
            t0 = time.time()
            try:
                return True, fn(), int(1000 * (time.time() - t0))
            except Exception as e:
                return False, e, int(1000 * (time.time() - t0))

        def why(e):
            return ('%s %s' % (e.code, e.detail)) if isinstance(e, GapError) else net_kind(e)[1]
        libs = []
        for m in ('websocket', 'truststore', 'certifi', 'playwright'):
            try:
                libs.append('%s %s' % (m, getattr(__import__(m), '__version__', 'ok')))
            except Exception:
                libs.append('%s MISSING' % m)
        px = self._proxy_url()
        envp = [k for k in ('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY', 'NO_PROXY') if os.environ.get(k) or os.environ.get(k.lower())]
        add('app', True, 'python %s · %s %s · %s · app proxy: %s · env: %s · last good way: %s' % (
            platform.python_version(), platform.system(), platform.release(), ', '.join(libs), px or 'none',
            ','.join(envp) or 'none', json.dumps(self._state().get('net') or {})))
        ok, v, ms = timed(lambda: sorted({a[4][0] for a in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)}))
        ips = v if ok else []
        if ok:
            fake = any(ip.startswith(('198.18.', '198.19.')) for ip in ips)
            add('dns', True, ', '.join(ips) + (' (fake-ip = VPN in TUN mode)' if fake else ''), ms)
        else:
            add('dns', False, why(v), ms, ERR_FA['GAP_DNS'])
        if ips:
            ok, v, ms = timed(lambda: socket.create_connection((host, port), timeout=8).close())
            add('tcp', ok, '%s:%s direct' % (host, port) if ok else why(v), ms, '' if ok else 'مستقیم به سرور GapGPT وصل نشد.')
        if BASE.startswith('https') and ips:
            res, good = [], None
            for mode in TLS_MODES:
                def hs(mode=mode):
                    ctx = self._ctx(mode)
                    with socket.create_connection((host, port), timeout=8) as so:
                        with ctx.wrap_socket(so, server_hostname=host) as ss:
                            iss = dict(x[0] for x in (ss.getpeercert() or {}).get('issuer', ()))
                            return '%s, issuer %s' % (ss.version(), iss.get('organizationName') or iss.get('commonName') or '?')
                ok, v, ms = timed(hs)
                res.append('%s: %s' % (mode, v if ok else why(v)))
                if ok and good is None:
                    good = mode
            add('tls', good is not None, ' | '.join(res), None, '' if good else ERR_FA['GAP_CERT'])
        for route in ['direct'] + (['proxy'] if px else []):
            def get(route=route):
                req = urllib.request.Request(BASE + '/', headers={'User-Agent': UA})
                last = None
                for mode in TLS_MODES:
                    try:
                        with self._open(route, self._ctx(mode), req, 12) as r:
                            return 'HTTP %s · server %s · tls %s' % (r.status, r.headers.get('Server', '?'), mode)
                    except urllib.error.HTTPError as e:
                        return 'HTTP %s · server %s' % (e.code, e.headers.get('Server', '?'))
                    except Exception as e:
                        last = e
                        if net_kind(e)[0] != 'cert':
                            break
                raise last
            ok, v, ms = timed(get)
            add('https_' + route, ok, v if ok else why(v), ms)
        ti = self.token_info()
        left = int((ti['exp'] - time.time()) / 60) if ti.get('exp') else None
        add('token', ti['state'] in ('ok', 'renew'), 'state %s · access expires in %s min · refresh %s · from %s' % (
            ti['state'], left, 'yes' if ti['refresh'] else 'no', ti.get('source') or '?'), None,
            '' if ti['state'] in ('ok', 'renew') else ERR_FA['GAP_LOGIN'])
        if ti['state'] != 'none':
            ok, v, ms = timed(lambda: self._device_sync(force=True))
            dv = self.device()
            if ok and v:
                how = 'learned now from Chrome'
            elif not ok:
                how = 'could not read it from Chrome: ' + why(v)
            else:
                how = 'Chrome sync gave nothing (see log)' if (self.web is not None and self.web.has_profile()) else 'no robot Chrome login'
                if dv.get('t'):
                    how += ' · using the copy from %d min ago' % int((time.time() - dv['t']) / 60)
            ua = str(dv.get('ua') or '')
            m = re.search(r'(Headless)?Chrome/[\d.]+', ua)
            hk = sorted(k for k in (dv.get('headers') or {}) if k.lower() not in DROP_H)
            ck = [c.split('=')[0].strip() for c in str(dv.get('cookie') or '').split(';') if '=' in c]      # names only
            wu = urllib.parse.urlparse(self._ws_url())
            extra = sorted((set(dv.get('frame') or {}) - {'version'}) | set(dv.get('data_extra') or {}))
            info = '%s · ua %s · headers %s · cookies %s · auth %s · ws %s%s · msg v%s/%s%s' % (
                how, (m.group(0) if m else ua[:40]) or 'none (default Chrome UA)', ','.join(hk) or 'none', ','.join(ck) or 'none',
                dv.get('auth_scheme') or 'Bearer', wu.path, ('?' + ','.join(urllib.parse.parse_qs(wu.query))) if wu.query else '',
                (dv.get('frame') or {}).get('version', '?'), (dv.get('action') or {}).get('version', '?'),
                (' · extra ' + ','.join(extra)) if extra else '')
            add('device', bool(ua), info, ms, '' if ua else 'مشخصات Chrome ربات خوانده نشد؛ برنامه با User-Agent پیش‌فرض Chrome می‌رود.')
            self._via = ''
            ok, v, ms = timed(self.profile)
            add('profile', ok, (json.dumps(v, ensure_ascii=False) + ' · via ' + (self._via or 'app')) if ok else why(v), ms, '' if ok else self.err_fa(v))

            def wsh():
                ws = self._ws_connect()
                try:
                    st = getattr(ws, 'status', None)
                    ws.settimeout(3)
                    rd = getattr(ws, 'recv_data', None) if not self.ws_factory else None
                    try:
                        if rd:
                            op, data = rd()
                            if op == 8:
                                return 'handshake %s ok, then the server closed it: %s' % (st, close_info(data))
                            return 'handshake %s ok, server said: %s' % (st, str(data)[:100])
                        ws.recv()
                        return 'handshake ok'
                    except Exception as e:
                        if self._is_timeout(e):
                            return 'handshake %s ok · channel open (no greeting in 3 s, normal)' % st
                        return 'handshake %s ok, then %s' % (st, net_kind(e)[1])
                finally:
                    try:
                        ws.close()
                    except Exception:
                        pass
            ok, v, ms = timed(wsh)
            add('ws', ok and 'closed it' not in str(v), v if ok else why(v), ms, '' if ok else self.err_fa(v))
        w = self.web
        bs = (w.state() if w is not None else {}) or {}
        add('chrome', w is not None and w.has_profile(), 'backup %s · profile %s · %s' % (
            'on' if self.cfg.get('gap_browser', True) is not False else 'OFF', 'ready' if (w is not None and w.has_profile()) else 'not logged in',
            ', '.join('%s=%s' % (k, bs[k]) for k in ('available', 'status', 'chrome') if k in bs)), None,
            '' if (w is not None and w.has_profile()) else 'Chrome پشتیبان آماده نیست: یک بار «ورود به GapGPT» را بزن و در پنجره‌ی Chrome وارد شو.')
        ks = {x['k']: x['ok'] for x in steps}
        via_px = ks.get('https_proxy') and not ks.get('https_direct')
        if ks.get('profile') and ks.get('ws'):
            first = None                                    # the real way (with its fallbacks) works end to end
        else:
            skip = {'chrome', 'device'} | ({'dns', 'tcp', 'https_direct'} if ks.get('https_proxy') else set())
            first = next((x for x in steps if not x['ok'] and x['k'] not in skip), None)
        verdict = {
            None: 'همه‌ی لایه‌ها سالم‌اند ✓. حالا «تست اتصال» را بزن (یک پیام واقعی کوتاه) تا مدل هم امتحان شود.',
            'dns': ERR_FA['GAP_DNS'], 'tcp': 'سرور GapGPT از این کامپیوتر مستقیم در دسترس نیست؛ برنامه از راه پراکسی هم امتحان می‌کند (خط https_proxy).',
            'tls': ERR_FA['GAP_CERT'], 'https_direct': 'صفحه‌ی GapGPT مستقیم باز نشد؛ اگر https_proxy سالم است، برنامه خودش از آن راه می‌رود.',
            'token': ERR_FA['GAP_LOGIN'], 'profile': 'وصل شد ولی سرور حساب را نپذیرفت؛ یک بار «خروج» و دوباره «ورود به GapGPT».',
            'ws': ERR_FA['GAP_WS_HTTP'],
        }
        v = verdict.get(first['k'] if first else None, 'لایه‌ی «%s» مشکل دارد (جزئیات بالا).' % (first or {}).get('k'))
        if first and first['k'] == 'profile' and is_device_err(first['info']):
            v = ERR_FA['GAP_DEVICE']
        pv = next((x['info'] for x in steps if x['k'] == 'profile' and x['ok']), '')
        if first is None and 'via chrome' in pv:
            v = 'خود برنامه هنوز پذیرفته نمی‌شود ولی از راه Chrome ربات کار می‌کند ✓ (کمی کندتر). ' + v
        if first is None and via_px:
            v = 'مستقیم وصل نمی‌شود ولی از راه پراکسی برنامه می‌شود؛ برنامه از این به بعد خودش از همان راه می‌رود ✓. ' + v
        lines = ['Trilomo GapGPT diagnosis · %s' % time.strftime('%Y-%m-%d %H:%M')]
        for x in steps:
            lines.append('%s %-13s %s%s' % ('OK ' if x['ok'] else 'ERR', x['k'], x['info'], (' (%d ms)' % x['ms']) if x['ms'] is not None else ''))
        lines.append('=> ' + v)
        text = redact('\n'.join(lines))
        try:
            with open(os.path.join(self.data, 'gapgpt_diag.txt'), 'w', encoding='utf-8') as f:
                f.write(text)
        except Exception:
            pass
        return {'ok': first is None, 'steps': steps, 'verdict': v, 'text': text}

    def logout(self):
        self.tokens.clear()
        try:
            os.remove(self.dev_p)
        except OSError:
            pass
        if self.web is not None:
            self.web.forget()
        return self.status()
