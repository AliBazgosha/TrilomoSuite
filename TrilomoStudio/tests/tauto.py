import sys; sys.path.insert(0, '/home/user/TrilomoStudio')
import auto
R = {}
class QA:
    @staticmethod
    def gate(pid, st, s, say): return R[st]
mode = {'m': 'auto'}
class PJ:
    _load = staticmethod(lambda pid: ({'mode': mode['m']}, '/x'))
auto.X.update(QA=QA, PJ=PJ, log=lambda *a: None)
notes = []; n = 0
def ok(c, m):
    global n; assert c, m; n += 1; print('  ok', m)
def run(k, st):
    s = {}
    try: auto.run_gate('p', k, s, lambda m: None, notes.append); return s, None
    except auto.Need as e: return s, e
R['script'] = {'s': 'ok', 'msg': 'fine'}; s, e = run('script', 'script'); ok(e is None and not s.get('qa_warn'), 'ok passes')
R['board'] = {'s': 'pending', 'msg': 'credits', 'retry': True}; s, e = run('board', 'board'); ok(e and e.long and e.retry, 'pending -> long Need (wait until tomorrow)')
R['analyze'] = {'s': 'warn', 'msg': 'quiet'}; s, e = run('analyze', 'analyze'); ok(e is None and s['qa_warn'] == ['quiet'], 'warn -> recorded, continues')
R['lumo'] = {'s': 'bad', 'msg': 'no lumo'}; s, e = run('lumo', 'lumo'); ok(e and e.go == 'qc' and not e.retry, 'bad -> stop with reason (auto mode)')
mode['m'] = 'full'; s, e = run('lumo', 'lumo'); ok(e is None and s['qa_warn'] == ['no lumo'], 'bad in full-auto -> warning, keeps going')
s, e = run('voice', 'x'); ok(e is None, 'ungated station untouched')
ok(any('fine' in x for x in notes), 'gate message noted in the project log')
print('PASS', n)
