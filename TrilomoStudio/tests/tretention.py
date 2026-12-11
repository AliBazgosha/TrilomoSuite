"""1.3.0 retention doctor (retention.py): APV bands by length, own-channel median, stayed-to-watch, curve facts,
the diagnosis order (stayed -> first 10 % -> setup -> loop) and the mapping of the biggest drop to the edit shot."""
import os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
import retention as RT
n = bad = 0


def ok(c, m):
    global n, bad
    n += 1
    if not c:
        bad += 1
    print(('PASS ' if c else 'FAIL ') + m)


ok(RT.band_for(12) == (60, 75), 'under 15 s: aim 60 / strong 75')
ok(RT.band_for(25) == (50, 65), '15-30 s: 50 / 65')
ok(RT.band_for(55) == (40, 55), '30-60 s: 40 / 55')
ok(RT.band_for(120) == (35, 50), '60-180 s: 35 / 50')
ok(RT.band_for(600, 'long') == (30, 45), 'long-form: 30 / 45')
ok(RT.grade(76, 60, 75) == 'strong' and RT.grade(61, 60, 75) == 'ok' and RT.grade(40, 60, 75) == 'weak' and RT.grade(None, 1, 2) is None, 'grade')

# curve: 20 points, steep start, drop in the middle, no loop
cur = [1.0, 0.62, 0.58, 0.56, 0.55, 0.54, 0.53, 0.52, 0.51, 0.40, 0.39, 0.38, 0.37, 0.36, 0.35, 0.34, 0.33, 0.32, 0.31, 0.30]
pts = RT.curve_points(cur)
ok(len(pts) == 20 and 0 < pts[0][0] < pts[-1][0] < 1, 'curve points spread over 0..1')
cf = RT.curve_facts(pts)
ok(cf['first_drop'] >= 0.35, 'first-10 %% drop found (%.2f)' % cf['first_drop'])
ok(cf['mid_at'] is not None and 0.4 < cf['mid_at'] < 0.5, 'biggest later drop around 45 %% (%s)' % cf['mid_at'])
ok(cf['loop'] is False, 'no loop on a falling curve')
loopc = RT.curve_facts(RT.curve_points([1.2, 1.1, 1.05, 1.0, 0.98, 0.97, 0.97, 0.96, 0.96, 0.95]))
ok(loopc['loop'] is True, 'rewatch curve (above 100 %) = loop')
ok(RT.curve_points([1, 0.5]) == [] and RT.curve_facts([]) == {}, 'too short curve -> nothing (no crash)')

edl = {'shots': [{'n': 1, 'start': 0, 'end': 10, 'line': 'hook'}, {'n': 2, 'start': 10, 'end': 22, 'line': 'the long setup about soil'},
                 {'n': 3, 'start': 22, 'end': 40, 'line': 'end'}]}
ok(RT.shot_at(edl, 15)['n'] == 2 and RT.shot_at(edl, 99) is None and RT.shot_at(None, 3) is None, 'shot_at')

peers = [{'kind': 'short', 'avp': x} for x in (70, 72, 68, 74, 71)]
v = {'id': 'a', 'title': 'Ants', 'kind': 'short', 'dur': 40, 'avp': 31, 'stayed': 72, 'retention': [1.0, .92, .9, .88, .86, .85, .84, .83, .7, .6, .58, .57, .56, .55, .54, .53, .52, .51, .5, .49]}
a = RT.analyze(v, peers, edl)
ok(a['avp_grade'] == 'weak' and a['median'] == 71 and a['delta'] == -40, 'weak APV + delta vs own median (%s, %s)' % (a['median'], a['delta']))
ok(a['level'] == 'warn' and 'مقدمه' in a['fix'] and a['shot'] and a['shot']['n'] == 2, 'good start, low APV -> cut the setup, drop mapped to shot 2 (%s)' % (a['shot'],))
a = RT.analyze({**v, 'stayed': 48}, peers, edl)
ok(a['level'] == 'bad' and 'فریم اول' in a['fix'], 'low stayed is fixed first (first frame + first line)')
a = RT.analyze({**v, 'stayed': 0.48}, peers)
ok(abs(a['stayed'] - 48) < 0.01, 'stayed given as a ratio is read as percent')
a = RT.analyze({**v, 'stayed': None, 'retention': cur}, peers)
ok(a['level'] == 'bad' and 'هوک' in a['fix'], 'big first-10 % drop -> the hook')
a = RT.analyze({'id': 'b', 'kind': 'short', 'dur': 20, 'avp': 58, 'retention': [1, .9, .85, .8, .78, .76, .74, .72, .7, .69]}, peers)
ok(a['avp_grade'] == 'ok' and 'Loop' in a['fix'], 'good APV but no rewatch -> add a loop')
a = RT.analyze({'id': 'c', 'kind': 'short', 'dur': 20, 'avp': 90, 'retention': [1.3, 1.2, 1.1, 1.0, 1.0, .99, .98, .98, .97, .97]}, peers)
ok(a['avp_grade'] == 'strong' and a['level'] == 'ok' and 'قوی' in a['verdict'], 'strong + loop -> keep the pattern')
a = RT.analyze({'id': 'd', 'kind': 'short', 'dur': 20})
ok(a['level'] == 'warn' and 'منبع داده' in a['fix'], 'no data -> points to the data source')


class FakePred:
    X = {'CUT': type('C', (), {'load': staticmethod(lambda pid, seed_if_missing=False: (edl, '/x'))})}

    @staticmethod
    def own():
        return {'channel': 'Pinicore', 'videos': [dict(v, id='new', ts=300), dict(v, id='old', ts=100, avp=70, retention=None), {'id': 'empty', 'ts': 200, 'kind': 'short'}]}

    @staticmethod
    def _log_p():
        return '/nonexistent'

    @staticmethod
    def _rj(p, d=None):
        return {'items': [{'pid': '007_ants', 'video': 'new'}]}


r = RT.report(FakePred)
ok(r['ok'] and [i['id'] for i in r['items']] == ['new', 'empty', 'old'], 'report: newest first')
ok(r['items'][0]['pid'] == '007_ants' and r['items'][0]['shot'] and r['items'][0]['shot']['n'] == 2, 'report: linked project edit is used for the shot')
ok(r['summary']['n'] == 2 and r['summary']['warn'] >= 1, 'summary counts only videos with data (%s)' % r['summary'])


class Broken:
    @staticmethod
    def own():
        raise RuntimeError('core down')


ok(RT.report(Broken)['ok'] is False, 'a failing data source is reported, not raised')
print('\n%d checks, %d failed' % (n, bad))
sys.exit(1 if bad else 0)
