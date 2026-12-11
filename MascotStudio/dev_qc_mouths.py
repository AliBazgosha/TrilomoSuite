"""Every face x every mouth it can use: (1) eye area must equal the face drawing,
(2) no leftover dark strokes of the face's own mouth under the lip-sync mouth.
Writes ~/.cache/qc/_mouthqc_<face>.png sheets + prints a table."""
import sys, os, json, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mascot_lipsync import compose as C, render as R
A = R.Assets(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets'))
ex = C.arm_zone(A.path('puppet/arm_mask_orig.png')); AL = A.path('puppet/body_armless.png')
B = C.load(C.BASE)
shapes = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'OO', 'EE']
only = sys.argv[1:] or list(A.m['faces'])
res = {}
for face in only:
    fd = A.face(face); fp = A.path(fd['file']); E = C.load(fp)
    base_img = C.compose(AL, fp, None, exclude=ex)
    epf = C.eye_protect(fp)
    ep = cv2.erode((epf > 0.5).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    em = C.expr_mouth_mask(fp) > 0.3
    own = (E.mean(2) < 0.3) & (B.mean(2) > 0.3) & em & (epf < 0.05)   # face's own mouth strokes
    row = []; tiles = []
    for sh in shapes:
        mp = A.path(A.mouth(fd['mouthset'], sh))
        M = C.load(mp)
        img = C.compose(AL, fp, mp, exclude=ex)
        eye_bad = int((np.abs(img - base_img).max(2)[ep] > 4 / 255).sum())
        ghost = own & (img.mean(2) < 0.3) & (M.mean(2) > 0.35)
        g = int(ghost.sum())
        row.append((sh, os.path.basename(mp), eye_bad, g))
        v = img.copy(); v[ghost] = (1, 0, 1)
        t = cv2.resize((v[240:520, 270:700] * 255).astype(np.uint8), (258, 168), interpolation=cv2.INTER_AREA)
        cv2.putText(t, f'{sh} eye{eye_bad} gh{g}', (3, 12), 0, 0.4, (0, 0, 255), 1); tiles.append(t)
    res[face] = row
    print(face, fd['mouthset'], [(r[0], r[2], r[3]) for r in row], flush=True)
    cv2.imwrite(os.path.expanduser(f'~/.cache/qc/_mouthqc_{face}.png'), np.vstack([np.hstack(tiles[:5]), np.hstack(tiles[5:])]))
json.dump(res, open(os.path.expanduser('~/.mascot_cache/mouth_qc.json'), 'w'), indent=1)
