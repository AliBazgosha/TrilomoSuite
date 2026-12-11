"""Trilomo network check - double-click Trilomo_NetCheck.bat (works even when Trilomo itself is closed).
Tests every road to Google separately (settings proxy, system proxy, direct, direct IPv4-only, each local VPN port as HTTP and
as SOCKS5), then each Gemini key, a big upload and one tiny generation. Writes logs/netcheck.txt, opens it and copies it to the
clipboard so it can be pasted straight into a chat. The key is masked (AIza…1234)."""
import os, sys, json, subprocess
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'core'))
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass
import netroute as NR


def cfg():
    for p in (os.path.join(HERE, 'TrilomoData', 'core', 'config.json'), os.path.join(HERE, 'core', 'config.json')):
        try:
            return json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
    return {}


def main():
    c = cfg()
    keys = [(c.get('keys') or {}).get('gemini', '')] + list(c.get('gemini_extra') or [])
    keys = [k for k in dict.fromkeys(str(x).strip() for x in keys) if k]
    print('Trilomo network check - testing every road to Google (about 30 seconds)...\n')
    r = NR.diagnose(keys, (c.get('proxy') or '').strip(), on_line=lambda x: print('  ' + x))
    out = os.path.join(HERE, 'logs', 'netcheck.txt')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8-sig') as f:
        f.write(r['text'])
    print('\nRESULT: %s' % ('a road to Google works: ' + r['road'] if r['ok'] else 'NO road reached Google'))
    print('Report (Persian verdict on top): %s' % out)
    if os.name == 'nt':
        try:
            subprocess.run(['clip'], input=r['text'].encode('utf-16'), timeout=10)
            print('The report is copied - paste it (Ctrl+V) into the chat.')
        except Exception:
            pass
        try:
            os.startfile(out)
        except Exception:
            pass


if __name__ == '__main__':
    main()
