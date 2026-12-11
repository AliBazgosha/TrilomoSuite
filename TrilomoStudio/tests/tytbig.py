"""1.5.9 big YouTube preview + sign-in from the meme card (web/content.js ytBig / ytBigLogin / ytLogin).
The real functions are cut out of content.js and run in Chromium with a fake hub (/api/ytwin) and core (/cx/api/yt/login).
Run: python3 tests/tytbig.py"""
import os, sys, json, re
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


part = J[J.index('/* 1.5.2: YouTube «Sign in'):J.index('let _aud;function fplay')]
wc = J[J.index('function wcard(r,i){'):J.index('\nfunction', J.index('function wcard(r,i){') + 10)]
ok('ov ytbig' in wc and 'ytBig(F.res[${i}])' in wc and 'event.stopPropagation()' in wc, 'every YouTube card gets a ⤢ ▶ button (does not select the card)')
STUB = r"""
window.$=q=>document.querySelector(q); window.cesc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
window.CALLS=[]; window.HUB={have:false, seq:[]}; window.S={st:{native:true}};
window.api=async(u,b)=>{CALLS.push(['hub',u,b]); if(u==='/api/open')return {ok:true};
  if(b&&b.start){return HUB.seq.length?HUB.seq.shift():{state:'need_login',msg:'sign in…'}}
  return HUB.seq.length?HUB.seq.shift():{state:HUB.have?'done':'idle',msg:'',have:HUB.have}};
window.capi=async(u,b)=>{CALLS.push(['core',u,b]); return {state:'done',msg:'robot ok'}};
window.setTimeout0=window.setTimeout; window.setTimeout=(f,t)=>window.setTimeout0(f,Math.min(t||0,30));
"""
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    br = pw.chromium.launch(); pg = br.new_page()
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.fulfill(body='<html>yt</html>', content_type='text/html'))
    pg.goto('https://app.local/'); pg.set_content('<div id="cx"></div>')
    pg.add_script_tag(content=STUB + part)
    R = {'title': 'Shocked cat meme', 'page': 'https://www.youtube.com/shorts/abcdefghijk', 'source': 'youtube', 'width': 720, 'height': 1280}
    # not signed in: the window opens, the sign-in starts at once
    pg.evaluate("HUB.seq=[{state:'idle',have:false}]; ytBig(%s)" % json.dumps(R)); pg.wait_for_timeout(400)
    f = pg.query_selector('#cx #ytbig.open iframe#ytbigf')
    ok(f is not None, 'click -> a big preview window inside the app page')
    src = f.get_attribute('src') if f else ''
    ok('youtube.com/embed/abcdefghijk' in src and 'controls=1' in src and 'nocookie' not in src, 'YouTube\'s own player, with controls, on youtube.com (%s)' % src[:60])
    ok('pointer-events' not in (f.get_attribute('style') or ''), 'the preview can be clicked (sound, play, YouTube\'s sign-in link)')
    ok('9/16' in pg.inner_html('#ytbig'), 'a Shorts video is shown tall')
    ok(any(c[1] == '/api/ytwin' and c[2] and c[2].get('start') == 1 for c in pg.evaluate('CALLS')), 'not signed in -> the sign-in window opens right away')
    # the sign-in finishes -> the preview reloads by itself
    pg.evaluate("HUB.seq=[{state:'done',msg:'ok',have:true}]"); pg.wait_for_timeout(600)
    ok('وارد شدی' in pg.inner_text('#ytbigst') and 'یوتیوب ✓' in pg.inner_text('#ytbigl'), 'signed in -> message + the button shows ✓')
    ok('youtube.com/embed/abcdefghijk' in (pg.get_attribute('#ytbigf', 'src') or ''), 'the preview is loaded again after the sign-in')
    # already signed in: no window pops up
    pg.evaluate("ytBigClose(); CALLS.length=0; HUB.have=true; HUB.seq=[]; ytBig(%s)" % json.dumps({**R, 'page': 'https://www.youtube.com/watch?v=zyxwvutsrqp', 'width': 1280, 'height': 720}))
    pg.wait_for_timeout(300)
    calls = pg.evaluate('CALLS')
    ok(not any(c[2] and c[2].get('start') == 1 for c in calls) and '16/9' in pg.inner_html('#ytbig'), 'already signed in -> just the preview (no sign-in window), wide video wide')
    pg.click('#ytbig button:has-text("مرورگر")'); pg.wait_for_timeout(100)
    ok(['hub', '/api/open', {'what': 'url', 'url': 'https://www.youtube.com/watch?v=zyxwvutsrqp'}] in pg.evaluate('CALLS'), '«↗ in my browser» opens the video in the system browser')
    # Google refuses the in-app sign-in -> robot Chrome fallback
    pg.evaluate("CALLS.length=0; HUB.seq=[{state:'need_login',msg:'..'},{state:'error',fallback:'chrome',msg:'not secure'}]; ytBigLogin()"); pg.wait_for_timeout(800)
    calls = pg.evaluate('CALLS')
    ok(any(c[0] == 'core' and c[1] == '/cx/api/yt/login' and c[2] == {'start': 1} for c in calls), 'Google said «not secure» -> sign-in continues in the robot Chrome (downloads)')
    pg.click('#ytbig button:has-text("✕")'); pg.wait_for_timeout(100)
    ok(not pg.query_selector('#ytbig.open') and not pg.query_selector('#ytbigf'), '✕ closes the window and stops the video')
    ok(not errs, 'no page errors %s' % errs[:2])
    br.close()
T = open(os.path.join(HERE, 'trilomo.py'), encoding='utf-8').read()
m = re.search(r"if not re\.match\(r'(.+?)', u\):  # 1\.5\.9", T)
rx = re.compile(m.group(1)) if m else None
ok(rx and rx.match('https://www.youtube.com/watch?v=abc') and rx.match('https://youtu.be/abc') and rx.match('https://accounts.google.com/x')
   and not rx.match('https://evil.com/?https://www.youtube.com/watch') and not rx.match('file:///c:/x'), '/api/open url: only Google sign-in and YouTube videos')
print('\n%d/%d passed' % (n[0] - len(fails), n[0]))
sys.exit(1 if fails else 0)
