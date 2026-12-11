"""Offline: for every pose pair whose gloves come close, choose the separation direction /
strength that keeps both gloves most visible (real renderer). Writes assets/puppet/sep_table.json"""
import sys, os, json, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mascot_lipsync import render as R, puppet as P
A = R.Assets(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets'))
names = list(P.POSES)
def mind(a, b):
    def gc(c):
        v = c[3] - c[2]; return c[3] + v / max(np.hypot(*v), 1e-3) * 42.0
    CLa, CLb, CRa, CRb = P.ctrl(P.POSES[a]['L']), P.ctrl(P.POSES[b]['L']), P.ctrl(P.POSES[a]['R']), P.ctrl(P.POSES[b]['R'])
    return min(np.hypot(*(gc((1-t)*CLa+t*CLb) - gc((1-t)*CRa+t*CRb))) for t in np.linspace(0, 1, 41))
pairs = [(a, b) for a in names for b in names if a != b and mind(a, b) < 160]
print(len(pairs), 'pairs', flush=True)
def score(a, b, opt):
    P.SEP_OVERRIDE = opt
    R._lay_cache.clear()
    v = 1.0
    for u in (0.2, 0.35, 0.5, 0.65, 0.8):
        R.arm_layers({'hand': (a, b, u)})
        v = min(v, min(x['visible'] for x in R.LAST_ARM_INFO.values()))
    return v
table = {}; t0 = time.time()
for a, b in pairs:
    best = (score(a, b, [0, 0]), [0, 0])
    if best[0] < 0.9:
        for opt in ([1, 40], [-1, 40], [1, 75], [-1, 75]):
            sc = score(a, b, opt)
            if sc > best[0] + 0.02:
                best = (sc, opt)
    table[f'{a}>{b}'] = best[1]
    print(a, b, round(best[0], 2), best[1], f'{time.time()-t0:.0f}s', flush=True)
P.SEP_OVERRIDE = None
json.dump(table, open(os.path.join(A.dir, 'puppet', 'sep_table.json'), 'w'), indent=1)
print('saved')
