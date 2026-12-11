"""1.5.4 «ادامه» by itself while the Gemini app makes the pictures: every gem_auto_continue_s (90 s), at most
gem_auto_continue_max (20) times in a row; a new picture starts the count again; the robot's own wait and the page's button.
Run: python3 tests/tautocont.py"""
import os, sys, re, asyncio
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'core'))
import gemapp as G

fails, n = [], [0]


def ok(c, m):
    n[0] += 1
    print(('PASS ' if c else 'FAIL ') + m)
    if not c:
        fails.append(m)


class Btn:
    def __init__(self, page):
        self.page = page

    @property
    def first(self):
        return self

    async def count(self):
        return 1 if self.page.show else 0

    async def is_visible(self):
        return self.page.show

    async def click(self, timeout=0):
        self.page.clicks += 1


class Page:
    def __init__(self, show):
        self.show, self.clicks, self.names = show, 0, []

    def get_by_role(self, role, name=None):
        self.names.append(name)
        return Btn(self)


class Bot(G.GemMixin):
    def __init__(self, cfg):
        self.cfg, self.st, self._stop, self._ev, self.logs = cfg, {'status': 'running'}, False, None, []

    def log(self, m):
        self.logs.append(m)


async def scenario():
    b = Bot({'gem_auto_continue_s': 1, 'gem_auto_continue_max': 3})
    job = {'items': [{'files': []}]}
    pg = Page(False)
    released = []

    async def waiter():                       # the robot keeps waiting for «▶️ ادامه» (e.g. the Google login)
        while not b._stop:
            b._ev = asyncio.Event(); b.st['status'] = 'need_login'
            await b._ev.wait(); released.append(1)
    w = asyncio.ensure_future(waiter())
    t = asyncio.ensure_future(b._gem_autocont([pg], job))
    await asyncio.sleep(5.5)
    ok(len(released) == 3 and b._autocont['n'] >= 3, 'pressed by itself every interval, stops after the cap in a row (%d)' % len(released))
    ok(any('without a new picture' in m for m in b.logs), 'tells why it stopped pressing')
    job['items'][0]['files'].append('shot_01a.png')  # a new picture: the count starts again
    await asyncio.sleep(1.3)
    ok(len(released) == 4, 'a new picture starts the count again (%d)' % len(released))
    b.st['status'] = 'running'; b._ev = None
    pg.show = True
    await asyncio.sleep(1.2)
    ok(pg.clicks >= 1 and isinstance(pg.names[-1], re.Pattern) and pg.names[-1].search('ادامه') and pg.names[-1].search('Continue'),
       "the page's Continue / ادامه button is clicked too")
    b._stop = True
    t.cancel(); w.cancel()
    b2 = Bot({})
    t2 = asyncio.ensure_future(b2._gem_autocont([], job)); await asyncio.sleep(0.05)
    ok(b2._autocont['every'] == 90 and b2._autocont['cap'] == 20, 'defaults: every 90 s (1.5 min), 20 times in a row')
    t2.cancel()


asyncio.run(scenario())
src = open(os.path.join(HERE, 'core', 'gemapp.py'), encoding='utf-8').read()
ok('self._gem_autocont(pages, job)' in src and "gem_auto_continue', True) is not False" in src, '_gem_phase runs it (on by default, can be switched off)')
js = open(os.path.join(HERE, 'web', 'content.js'), encoding='utf-8').read()
ok('gem_auto_continue:this.checked' in js, 'switch in the robot box')
print('\n%d checks, %d failed' % (n[0], len(fails)))
sys.exit(1 if fails else 0)
