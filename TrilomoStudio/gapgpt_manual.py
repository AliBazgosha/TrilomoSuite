#!/usr/bin/env python3
"""GapGPT manual entry helper — 1.5.12.

برای موقعی که اتصال خودکار GapGPT کار نکرد. این اسکریپت به ways دستی دسترسی می‌دهد:

  python3 gapgpt_manual.py status     # وضعیت فعلی توکن و دستگاه
  python3 gapgpt_manual.py token      # ذخیره‌ی توکن دستی (از stdin می‌گیرد)
  python3 gapgpt_manual.py clear      # پاک کردن توکن
  python3 gapgpt_manual.py chrome-rm  # حذف پروفایل Chrome ربات (برای ورود مجدد)
  python3 gapgpt_manual.py path       # نمایش مسیر فایل‌های GapGPT

مسیر داده‌ها: از config.json یا default TrilomoData/core/data.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def data_dir():
    """Find the GapGPT data directory: from config.json or the default."""
    # default
    cand = os.path.join(HERE, 'TrilomoData', 'core', 'data')
    # try config.json (data_dir can be set there)
    try:
        cfg_path = os.path.join(HERE, 'TrilomoData', 'core', 'config.json')
        if os.path.isfile(cfg_path):
            cfg = json.load(open(cfg_path, encoding='utf-8'))
            d = (cfg.get('data_dir') or '').strip()
            if d:
                d = os.path.abspath(d) if os.path.isabs(d) else os.path.join(HERE, d)
                cand = os.path.join(d, 'data') if not os.path.isdir(cand) else cand
                # if the configured data_dir has a data subfolder, use it
                if os.path.isdir(os.path.join(d, 'data')):
                    cand = os.path.join(d, 'data')
                elif os.path.isdir(d):
                    cand = d
    except Exception:
        pass
    # also check the engine's DATA path convention
    if not os.path.isdir(cand):
        alt = os.path.join(HERE, 'TrilomoData', 'core', 'data')
        if os.path.isdir(alt):
            cand = alt
    return cand


def gap_files(dd):
    return {
        'auth': os.path.join(dd, 'gapgpt_auth.json'),
        'state': os.path.join(dd, 'gapgpt_state.json'),
        'device': os.path.join(dd, 'gapgpt_device.json'),
        'chrome_flag': os.path.join(dd, 'gap_chrome_ok.json'),
        'main_chrome': os.path.join(dd, 'gap_main_chrome.json'),
        'chrome_profile': os.path.join(dd, 'gap_chrome'),
    }


def cmd_status(dd):
    f = gap_files(dd)
    print('📂 GapGPT data dir:', dd)
    print()
    # tokens
    if os.path.isfile(f['auth']):
        t = json.load(open(f['auth'], encoding='utf-8'))
        acc, ref = t.get('access', ''), t.get('refresh', '')
        print('🔑 access :', (acc[:24] + '…') if acc else '(none)')
        print('🔑 refresh:', 'yes' if ref else 'no')
        print('🔑 source :', t.get('source', '?'))
    else:
        print('🔑 توکن: هیچ فایلی یافت نشد (همانند auth.json)')
    print()
    # chrome
    logged = os.path.isfile(f['chrome_flag'])
    print('🌐 Chrome ربات:', 'وارد شده' if logged else 'ورود نکرده')
    if os.path.isdir(f['chrome_profile']):
        print('   پروفایل:', f['chrome_profile'])
    print()
    # state
    if os.path.isfile(f['state']):
        s = json.load(open(f['state'], encoding='utf-8'))
        print('📊 وضعیت:')
        print('   last_ok    :', s.get('last_ok', 0))
        print('   last_model :', s.get('last_model', ''))
        print('   last_via   :', s.get('last_via', ''))
        print('   last_err   :', s.get('last_err', ''))
        mc = s.get('main_res') or {}
        if mc:
            print('   main_chrome:', mc)
        prof = s.get('profile') or {}
        if prof:
            print('   پلن       :', prof.get('plan', ''), prof.get('valid_until', ''))
    print()
    print('💡 اگه توکن نداشتی: python3 gapgpt_manual.py token')


def cmd_token(dd):
    f = gap_files(dd)
    os.makedirs(dd, exist_ok=True)
    try:
        acc = input('توکن دسترسی (access) GapGPT: ').strip()
    except EOFError:
        acc = ''
    if not acc:
        print('⚠️ توکن دسترسی وارد نشد.')
        return
    try:
        ref = input('توکن تمدید (refresh) — اختیاری: ').strip()
    except EOFError:
        ref = ''
    d = {}
    if os.path.isfile(f['auth']):
        try:
            d = json.load(open(f['auth'], encoding='utf-8'))
        except Exception:
            d = {}
    d['access'] = acc
    d['refresh'] = ref
    d['source'] = 'manual'
    tmp = f['auth'] + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
    os.replace(tmp, f['auth'])
    try:
        os.chmod(f['auth'], 0o600)
    except OSError:
        pass
    print('✅ توکن ذخیره شد:', f['auth'])
    print('💡 الان در پنل GapGPT، «تست اتصال» رو بزن.')


def cmd_clear(dd):
    f = gap_files(dd)
    if os.path.isfile(f['auth']):
        json.dump({}, open(f['auth'], 'w', encoding='utf-8'))
        print('✅ توکن پاک شد:', f['auth'])
    else:
        print('ℹ️ هیچ توکن‌ی برای پاک کردن وجود نداشت.')


def cmd_chrome_rm(dd):
    f = gap_files(dd)
    if os.path.isdir(f['chrome_profile']):
        import shutil
        shutil.rmtree(f['chrome_profile'], ignore_errors=True)
        print('✅ پروفایل Chrome ربات حذف شد.')
    else:
        print('ℹ️ پروفایل Chrome ربات وجود نداشت.')
    if os.path.isfile(f['chrome_flag']):
        os.remove(f['chrome_flag'])
        print('✅ علامت واردشدگی حذف شد.')


def cmd_path(dd):
    f = gap_files(dd)
    print('📂 مسیر داده‌های GapGPT:', dd)
    for k, v in f.items():
        mark = '✓' if os.path.exists(v) else ' '
        print('  %s %s: %s' % (mark, k, v))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    dd = data_dir()
    print('=' * 60)
    if cmd == 'status':
        cmd_status(dd)
    elif cmd == 'token':
        cmd_token(dd)
    elif cmd == 'clear':
        cmd_clear(dd)
    elif cmd == 'chrome-rm':
        cmd_chrome_rm(dd)
    elif cmd == 'path':
        cmd_path(dd)
    else:
        print('⚠️ دستور ناشناخته: %s' % cmd)
        print('دستورات: status | token | clear | chrome-rm | path')


if __name__ == '__main__':
    main()
