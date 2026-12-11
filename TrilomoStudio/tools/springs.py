"""1.3.0: spring curves for the v3 motion system. Simulates a damped spring (mass 1) with the Material 3 Expressive
parameters and prints CSS linear() easings + settle durations. The output is pasted into web/v3.css (--spring*)."""
import math


def sim(zeta, k, dt=0.0005, tol=0.002):
    w = math.sqrt(k); x, v, t, out = 0.0, 0.0, 0.0, []   # x goes 0 -> 1
    settle = 0.0
    while t < 3:
        a = -2 * zeta * w * v - k * (x - 1)
        v += a * dt; x += v * dt; t += dt
        out.append((t, x))
        if abs(x - 1) > tol or abs(v) > tol * 10:
            settle = t
    return [p for p in out if p[0] <= settle + dt], settle


def css(zeta, k, n=26):
    pts, T = sim(zeta, k)
    step = max(1, len(pts) // n)
    sel = pts[::step] + [pts[-1]]
    s = ['0'] + ['%s %s%%' % (round(x, 3), round(t / T * 100, 1)) for t, x in sel[1:-1]] + ['1']
    return 'linear(%s)' % ', '.join(s), int(T * 1000)


if __name__ == '__main__':
    for name, z, k in (('spring-fast', .6, 800), ('spring', .8, 380), ('spring-slow', .8, 200), ('spring-pop', .5, 500)):
        c, ms = css(z, k)
        print('--%s:%s; /* %dms */' % (name, c, ms))
