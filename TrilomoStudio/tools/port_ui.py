"""(dev tool, not shipped) one-time port of the core SPA (core/ui.html) into native Trilomo pages: web/content.js + web/content.css"""
import re, glob, json, sys, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the Trilomo folder
s = open(R + '/tools/core_ui_source.html', encoding='utf-8').read()   # was core/ui.html (retired in 0.10.6)
css = s[s.index('<style>') + 7:s.index('</style>')]
b0 = s.index('<body>') + 6
js0 = s.index('<script>', b0)
html = s[b0:js0]
js = s[js0 + 8:s.rindex('</script>')]

# ---------------- ids that collide with the shell
tri = open(R + '/web/index.html', encoding='utf-8').read()
for f in glob.glob(R + '/web/*.js'):
    if not f.endswith('content.js'):
        tri += open(f, encoding='utf-8').read()
tids = set(re.findall(r'''id=["'`]([\w-]+)''', tri)) | set(re.findall(r'''\$\(['"`]#([\w-]+)''', tri)) | set(re.findall(r"getElementById\(['\"]([\w-]+)", tri))
cids = set(re.findall(r'''id=["'`]([\w-]+)''', html + js)) | set(re.findall(r"""\.id=['"]([\w-]+)""", js))
coll = sorted((tids & cids) | {'status', 'toast', 'drawer', 'guide', 'nav', 'side', 'top', 'main', 'app', 'tabs', 'crumb', 'scrim', 'q', 'mode', 'sort', 'grid', 'kpis', 'tags', 'dl', 'mainwrap'} & cids)
print('id collisions:', coll)


def ren_ids(t):
    for i in coll:
        t = re.sub(r'''(id=["'`])%s(["'`])''' % re.escape(i), r'\1cx_%s\2' % i, t)
        t = re.sub(r'''(\.id=['"])%s(['"])''' % re.escape(i), r'\1cx_%s\2' % i, t)
        t = re.sub(r'#%s(?![\w-])' % re.escape(i), '#cx_%s' % i, t)
        t = re.sub(r'''getElementById\((['"])%s\1\)''' % re.escape(i), r"getElementById('cx_%s')" % i, t)
    return t


html, js, css = ren_ids(html), ren_ids(js), ren_ids(css)

# ---------------- global names that collide with the shell
NAMES = {'api': 'capi', 'toast': 'ctoast', 'go': 'cgo', 'act': 'cact', 'poll': 'cpoll', 'gSave': 'cgSave', 'toggleSide': 'ctoggleSide', 'esc': 'cesc', 'S': 'CS'}


def ren_names(t):
    for a, b in NAMES.items():
        if a == 'S':
            t = re.sub(r'(?<![\w$#/"\'-])(?:(?<=\.\.\.)|(?<!\.))S(?=\s*[.=])(?!==)', b, t)
            t = re.sub(r'(?<=const )S(?=\s*=)', b, t)
        else:
            t = re.sub(r'(?<![\w$#/"\'-])(?:(?<=\.\.\.)|(?<!\.))%s(?=\s*[(,);=])(?!==)' % re.escape(a), b, t)
    return t


html, js = ren_names(html), ren_names(js)


def ren_handlers(t):
    """inline handlers (onclick="go('x')" ...) run in the global scope: rename there too"""
    def fix(m):
        v = m.group(3)
        for a2, b2 in NAMES.items():
            if a2 != 'S':
                v = re.sub(r'(?<![\w$])(?:(?<=\.\.\.)|(?<!\.))%s(?=\s*\()' % re.escape(a2), b2, v)
            else:
                v = re.sub(r'(?<![\w$])(?:(?<=\.\.\.)|(?<!\.))S(?=\.)', b2, v)
        return m.group(1) + m.group(2) + v + m.group(2)
    return re.sub(r'''(\bon[a-z]+=)(\\?["'])(.*?)\2''', fix, t)


html, js = ren_handlers(html), ren_handlers(js)

# ---------------- paths -> the hub forwards /cx/* to the core
def ren_paths(t):
    return re.sub(r'''([`'"(])/(api|dashboard|media|thumb|file)(?=[/?'"`])''', r'\1/cx/\2', t)


html, js = ren_paths(html), ren_paths(js)

# ---------------- routing: Trilomo tabs instead of #/hash
a = "function cgo(v){location.hash='#/'+v}"
assert js.count(a) == 1, 'go'
js = js.replace(a, "function cgo(v){cxGo(v)}")
a = "const v=(location.hash.replace(/^#\\/?/,'')||'library').split('?')[0];"
assert js.count(a) == 1, 'route'
js = js.replace(a, "const v=(CX.view||'library');")
a = "window.addEventListener('hashchange',route);"
assert js.count(a) == 1
js = js.replace(a, '')
# guide panel lives inside the native container (scoped styles)
a = "el.id='cx_guide';document.body.appendChild(el)" if 'guide' in coll else "el.id='guide';document.body.appendChild(el)"
assert js.count(a) == 1, a
js = js.replace(a, a.replace('document.body', "(document.getElementById('cx')||document.body)"))
# keyboard shortcuts only while a native content page is open
a = "document.addEventListener('keydown',e=>{"
assert js.count(a) == 1
js = js.replace(a, "document.addEventListener('keydown',e=>{if(!cxOn())return;")
# start-up: no route() at load (the shell calls it when a page opens)
a = "setThemeBtn();loadBM().then(()=>{if(ST.view==='finder'&&F.plan)drawFinder()});route();loadFacets();search();cpoll();"
assert js.count(a) == 1, 'boot'
js = js.replace(a, "CX.boot=()=>{setThemeBtn();loadBM().then(()=>{if(ST.view==='finder'&&F.plan)drawFinder()});loadFacets();search();cpoll()};")
# the dossier hint named the old program file: point at the data folder instead
a = 'در پوشه‌ی <span class="ltr">dashboard\\\\</span> کنار <span class="ltr">memevault.py</span> بگذار (داخل zip هست)'
assert js.count(a) == 1, 'dash hint'
js = js.replace(a, 'در پوشه‌ی <span class="ltr">TrilomoData\\\\core\\\\dashboard\\\\</span> بگذار')
# a missing dossier left a big white about:blank frame (ugly in dark theme): hide the frame until a file is shown
assert js.count("f._bad=1;f.src='about:blank'") == 2 and js.count('f._bad=0;') == 2, 'dash frame'
js = js.replace("f._bad=1;f.src='about:blank'", "f._bad=1;f.style.display='none';f.src='about:blank'").replace('f._bad=0;', "f._bad=0;f.style.display='';")
# theme: the shell owns it
js = js.replace("localStorage.setItem('memevault-theme',n)", "localStorage.setItem('trilomo-theme',n)")

print(len(html), len(js), len(css))

# ================= build the native files
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scope_css import split_rules, scope

# --- html clean-up: no old brand, tags moved into the library view, the shell's own chrome replaces side / crumb / theme
html = re.sub(r'<div class="brand">.*?</div>\s*</div>', '', html, count=1, flags=re.S)
html = html.replace('<small>MEMEVAULT</small>', '<small>کتابخانه</small>')
a = '<div class="sec">تگ‌ها</div>\n   <div id="cx_tags"></div>'
assert html.count(a) == 1, 'tags'
html = html.replace(a, '')
a = '<div id="bulk"></div>'
assert html.count(a) == 1
html = html.replace(a, '<details class="cx-tags"><summary>تگ‌ها</summary><div id="cx_tags"></div></details>\n    ' + a)
html = re.sub(r'<div class="side-foot">.*?</div>\s*</div>\s*</aside>', '</aside>', html, count=1, flags=re.S)
assert '<div class="side-foot">' not in html
# --- js clean-up: the old "what's new in v11" banner goes (version names of the old app)
js = re.sub(r"\n  if\(!localStorage\.getItem\('mv-v11-hello'\)\)\{.*?\}\},300\);", "},300);", js, count=1, flags=re.S)
assert 'mv-v11-hello' not in js
js = js.replace('v11.3: two shelves', 'two shelves').replace('/* v11.5: ', '/* ').replace('/* v11: ', '/* ')

# --- css
rules = split_rules(css)
keep = [(p, b) for p, b in rules if p not in (':root', 'html[data-theme=light]', 'html', 'html,body', 'body') and not p.startswith('@font-face')]
scoped = scope('\n'.join('%s{%s}' % (p, b) for p, b in keep))
head = """/* Trilomo Studio 0.10.6 - native content pages (library, finder, saved, prompt studio, script lab, credits, dossier, keys).
   Same design tokens as app.css; everything is scoped under #cx so the shell is never touched. */
#cx{--ff-display:var(--ff);--gray:var(--faint);--on-teal:#03201a;--topbg:color-mix(in srgb,var(--bg) 88%,transparent);--code:var(--bg2);--dash:var(--line2);--media:#0a0f0c;
  color:var(--text);font-family:var(--ff);font-size:14.5px;line-height:1.8;margin:-24px -28px -40px;min-height:calc(100% + 64px)}
[data-theme=light] #cx{--on-teal:#fff;--media:#e7e7e3}
"""
tail = """
/* ---- inside the shell: the shell has the navigation, the title and the theme */
#cx #cx_app{display:block;height:auto}
#cx #cx_side,#cx #cx_scrim,#cx #themebtn,#cx #cx_top .iconbtn,#cx #cx_crumb{display:none!important}
#cx #cx_mainwrap{overflow:visible}
#cx #cx_top{padding:10px 28px;background:var(--topbg)}
#cx #cx_main{padding:20px 28px 70px;max-width:1500px}
#cx .view>h1{font-size:19px;margin:0 0 16px;padding-bottom:10px;font-weight:700}
#cx .view>h1:after{width:44px;height:2px}
#cx #cx_status{position:sticky;bottom:0;right:auto;left:auto;margin:0;padding:6px 28px;z-index:5}
#cx .cx-tags{margin:6px 0 12px}
#cx .cx-tags summary{cursor:pointer;color:var(--muted);font-size:12.5px}
#cx .cx-tags #cx_tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;max-height:220px;overflow:auto}
#cx .cx-tags a.tg{direction:ltr;font-size:12px;padding:2px 10px;border:1px solid var(--line2);border-radius:999px;color:var(--text);display:inline-flex;gap:6px}
#cx .cx-tags a.tg.active{border-color:var(--acc-line);background:var(--acc-soft)}
#cx .cx-tags a.tg .n{color:var(--faint);font-size:11px}
#cx #cx_guide{z-index:60}
/* a closed page takes its panels, dialogs and the guide with it */
.page:not(.on) #cx{display:none}
"""
open(R + '/web/content.css', 'w', encoding='utf-8').write(head + scoped + tail)

pre = """/* Trilomo Studio 0.10.6 - native content pages: library (memes / sounds / my creations), finding on the internet, saved,
   prompt studio + image robot, script lab (writer, fact check, jury, storyboard, voice + episode, overnight batch, Lumo story, skill),
   credits + copyright check, the Pinicore dossier, keys + library settings.
   They run inside the Trilomo window itself (no frames); data comes from the built-in content core through /cx/ (same origin). */
const CX = { view: 'library', booted: false };
const CX_HTML = %s;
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
""" % json.dumps(html, ensure_ascii=False)
# --- one closed scope: the core's helpers ($, $$, ...) never clash with the shell's; every top-level name that the shell
#     does not own is exposed on window (live getter / setter) so inline handlers (onclick="...") keep working
body = pre + js
names = set()
for m in re.finditer(r'^(?:async\s+)?function\s*\*?\s*([\w$]+)|^(?:const|let|var|class)\s+([^=;]+)', body, re.M):
    if m.group(1):
        names.add(m.group(1))
    else:
        for part in re.split(r',(?![^{\[]*[}\]])', m.group(2)):
            n = re.match(r'\s*([\w$]+)', part)
            if n:
                names.add(n.group(1))
shell = set()
for f in glob.glob(R + '/web/*.js'):
    if f.endswith('content.js'):
        continue
    t = open(f, encoding='utf-8').read()
    for m in re.finditer(r'^(?:async\s+)?function\s*\*?\s*([\w$]+)|^(?:const|let|var|class)\s+([\w$]+)', t, re.M):
        shell.add(m.group(1) or m.group(2))
    for m in re.finditer(r'^const\s+[\w$]+\s*=.*?,\s*([\w$]+)\s*=', t, re.M):
        shell.add(m.group(1))
shell |= {'$', '$$'}
exp = sorted(n for n in names - shell if re.match(r'^[A-Za-z_$][\w$]*$', n))
print('exported', len(exp), '| kept private (shell owns them):', sorted(names & shell))
ex = '\n'.join("  Object.defineProperty(window, '%s', { get: () => %s, set: v => { %s = v; }, configurable: true });" % (n, n, n) for n in exp)
out = '(function () {\n' + body + '\n/* ---- exports */\n' + ex + '\n})();\n'
open(R + '/web/content.js', 'w', encoding='utf-8').write(out)
print('written', len(pre + js))
