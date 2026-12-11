import os, glob, numpy as np, cv2
from mascot_lipsync import compose as C
A = 'assets'; C.init(A, os.path.expanduser('~/.mascot_cache/masks'))
import json; C.FACE_BOTTOM.update({fd['file']: fd['mask_bottom'] for fd in json.load(open(A + '/manifest.json'))['faces'].values() if 'mask_bottom' in fd})
B = C.load(os.path.join(A, '_base.png'))
AL = os.path.join(A, 'puppet/body_armless.png')
ex = C.arm_zone(os.path.join(A, 'puppet/arm_mask_orig.png'))
tiles = []; stats = []
for f in sorted(glob.glob(os.path.join(A, 'E_*.png'))):
    n = os.path.basename(f)[2:-4]
    out = C.compose(AL, f, None, exclude=ex)
    E = C.load(f); m = C.face_mask(f)
    seam = (m > 0.03) & (m < 0.97)
    # ghost: composite far from both sources (a half-faded line)
    BL = C.load(AL)
    gh = seam & (np.abs(out - BL).max(2) > 0.18) & (np.abs(out - E).max(2) > 0.18)
    stats.append((n, int(gh.sum())))
    v = (out * 255).astype(np.uint8).copy()
    v[gh] = (0, 0, 255)
    t = cv2.resize(v[120:560, 240:740], (300, 264))
    cv2.putText(t, f'{n} {int(gh.sum())}', (4, 16), 0, 0.45, (0, 0, 200), 1); tiles.append(t)
while len(tiles) % 6: tiles.append(np.full_like(tiles[0], 255))
cv2.imwrite(os.path.expanduser('~/.cache/qc/_faces_qc.png'), np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]))
print(stats)
