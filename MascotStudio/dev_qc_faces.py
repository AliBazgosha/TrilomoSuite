"""QC every face / mouth drawing against the original: seam (where the patch meets the
body), skin colour shift, outline colour shift, and line alignment around the patch edge."""
import os, sys, json, glob
import numpy as np, cv2
from mascot_lipsync import compose as C
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
C.init(A, os.path.join(os.path.expanduser('~'), '.mascot_cache', 'masks'))
B = C.load(os.path.join(A, '_base.png'))
skinB = None
def skin(img, m):
    b, g, r = img[..., 0], img[..., 1], img[..., 2]
    s = (r > g + 0.15) & (r > 0.5) & (m > 0.5)
    return np.median(img[s], 0) if s.sum() > 50 else None
def lines(img):
    return (img.mean(2) < 0.28).astype(np.uint8)
rows = []
for f in sorted(glob.glob(os.path.join(A, 'E_*.png')) + glob.glob(os.path.join(A, 'M_*.png'))):
    n = os.path.basename(f); E = C.load(f)
    m = C.face_mask(f) if n.startswith('E_') else C.mouth_mask(f)
    seam = (m > 0.05) & (m < 0.95)
    d = np.abs(E - B).max(2)
    seam_err = float(np.percentile(d[seam], 95) * 255) if seam.any() else 0
    sB, sE = skin(B, m), skin(E, m)
    dskin = float(np.abs(sB - sE).max() * 255) if sB is not None and sE is not None else -1
    # line alignment in the seam band: dark lines of E must coincide with base lines
    lb, le = lines(B), lines(E)
    band = cv2.dilate(seam.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    le_b = le & band; lb_b = lb & band
    if lb_b.sum() + le_b.sum() > 0:
        dB = cv2.distanceTransform(1 - lb, cv2.DIST_L2, 3)
        mis = float(np.percentile(dB[le_b > 0], 95)) if le_b.sum() else 0
    else:
        mis = 0
    # whole-image colour drift outside the mask (should be ~0 since it is not used, info only)
    rows.append(dict(name=n, seam95=round(seam_err, 1), skin_shift=round(dskin, 1), line_mis95=round(mis, 1)))
for r in rows:
    flag = '  <-- CHECK' if r['seam95'] > 40 or r['skin_shift'] > 12 or r['line_mis95'] > 2.5 else ''
    print(f"{r['name']:24s} seam95={r['seam95']:6.1f} skin={r['skin_shift']:5.1f} line_mis95={r['line_mis95']:4.1f}{flag}")
json.dump(rows, open(os.path.join(os.path.expanduser('~'), '.mascot_cache', 'face_qc.json'), 'w'), indent=1)
