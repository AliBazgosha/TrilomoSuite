import unittest

import numpy as np

import puppet


HEAD = {'name': 'Head', 'x': 100.0, 'y': 40.0, 'w': 220.0, 'h': 260.0,
        'pivot': [210.0, 300.0], 'tip': [210.0, 40.0]}
BOX = (HEAD['x'], HEAD['y'], HEAD['x'] + HEAD['w'], HEAD['y'] + HEAD['h'])


def inside(slot):
    return BOX[0] <= slot['cx'] <= BOX[2] and BOX[1] <= slot['cy'] <= BOX[3]


class FaceGeometryTest(unittest.TestCase):
    @staticmethod
    def head_mask(width=240, height=300):
        """a head with a narrow hair bun, a wide cheek band and a narrow chin (no features drawn)"""
        mask = np.zeros((height, width), np.uint8)
        for row in range(height):
            t = row / float(height)
            if t < 0.15:
                half = 40
            elif t < 0.30:
                half = 40 + (t - 0.15) / 0.15 * 60
            elif t < 0.60:
                half = 100
            else:
                half = 100 - (t - 0.60) / 0.40 * 80
            centre = width / 2.0 + (0 if t < 0.6 else (t - 0.6) * 30)
            mask[row, int(centre - half):int(centre + half)] = 255
        return mask

    def test_silhouette_puts_the_eyes_in_the_widest_band_of_the_face(self):
        mask = self.head_mask()
        box = {'x': 0.0, 'y': 0.0, 'w': float(mask.shape[1]), 'h': float(mask.shape[0])}
        slots = puppet.face_geometry(box, 'front', mask)
        self.assertEqual(sorted(n for n in slots if n.startswith('eye_')), ['eye_L', 'eye_R'])
        for name in ('eye_L', 'eye_R'):
            column = int(round(slots[name]['cx']))
            self.assertEqual(mask[int(round(slots[name]['cy'])), column], 255, name + ' must sit on the head, not beside it')
        self.assertGreater(slots['eye_L']['cx'], 20 + 30)      # inset from the silhouette edge, not on it
        self.assertLess(slots['eye_R']['cx'], 220 - 30)
        eye_line = slots['eye_L']['cy']
        self.assertTrue(0.28 * 300 <= eye_line <= 0.60 * 300, 'the eye line follows the wide band, not the hair bun')
        self.assertGreater(slots['mouth']['cy'], eye_line)
        self.assertLess(slots['mouth']['cy'], 300)
        self.assertLessEqual(slots['eye_L']['h'], 300 * 0.20)
        self.assertGreaterEqual(slots['eye_L']['h'], 4.0)

    def test_silhouette_profile_keeps_one_eye_towards_the_face_side(self):
        mask = self.head_mask()
        box = {'x': 0.0, 'y': 0.0, 'w': float(mask.shape[1]), 'h': float(mask.shape[0])}
        left = puppet.face_geometry(box, 'profile_left', mask)
        right = puppet.face_geometry(box, 'profile_right', mask)
        self.assertEqual([n for n in left if n.startswith('eye_')], ['eye_L'])
        self.assertEqual([n for n in right if n.startswith('eye_')], ['eye_R'])
        self.assertLess(left['eye_L']['cx'], 120)
        self.assertGreater(right['eye_R']['cx'], 120)

    def test_a_broken_mask_falls_back_to_the_head_box(self):
        box = {'x': 0.0, 'y': 0.0, 'w': 200.0, 'h': 240.0}
        self.assertEqual(puppet.face_geometry(box, 'front', np.zeros((300, 300), np.uint8)),
                         puppet.face_geometry(box, 'front'))

    def test_front_kit_lands_on_the_head(self):
        slots = puppet.face_geometry(HEAD, 'front')
        self.assertEqual(sorted(name for name in slots if name.startswith('eye_')), ['eye_L', 'eye_R'])
        for name, slot in slots.items():
            self.assertTrue(inside(slot), name + ' must sit inside the head box')
            self.assertGreaterEqual(slot['h'], HEAD['h'] * 0.08, name + ' must not be shrunk to nothing')
        self.assertLess(slots['eye_L']['cx'], slots['eye_R']['cx'])
        gap = slots['eye_R']['cx'] - slots['eye_L']['cx']
        self.assertGreater(gap, slots['eye_L']['h'])
        for side in ('L', 'R'):
            self.assertLess(slots['brow_' + side]['cy'], slots['eye_' + side]['cy'])
        self.assertGreater(slots['mouth']['cy'], slots['eye_L']['cy'])
        self.assertLess(slots['mouth']['cy'], BOX[3])

    def test_eye_size_follows_the_head_not_the_picture(self):
        small = puppet.face_geometry({'x': 0, 'y': 0, 'w': 90, 'h': 110}, 'front')
        large = puppet.face_geometry({'x': 0, 'y': 0, 'w': 900, 'h': 1100}, 'front')
        self.assertLess(small['eye_L']['h'], large['eye_L']['h'])
        self.assertLessEqual(small['eye_L']['h'], 110 * 0.20)
        self.assertGreaterEqual(small['eye_L']['h'], 4.0)
        self.assertLessEqual(large['eye_L']['h'], 1100 * 0.20)

    def test_profile_shows_one_eye_on_the_visible_side(self):
        left = puppet.face_geometry(HEAD, 'profile_left')
        right = puppet.face_geometry(HEAD, 'profile_right')
        self.assertEqual([name for name in left if name.startswith('eye_')], ['eye_L'])
        self.assertEqual([name for name in right if name.startswith('eye_')], ['eye_R'])
        self.assertTrue(inside(left['eye_L']) and inside(right['eye_R']))
        self.assertLess(left['eye_L']['cx'], HEAD['x'] + HEAD['w'] / 2.0)
        self.assertGreater(right['eye_R']['cx'], HEAD['x'] + HEAD['w'] / 2.0)

    def test_three_quarter_keeps_both_eyes_inside_the_head(self):
        for view in ('3q_left', '3q_right'):
            slots = puppet.face_geometry(HEAD, view)
            self.assertTrue({'eye_L', 'eye_R'} <= set(slots))
            for name, slot in slots.items():
                self.assertTrue(inside(slot), view + ' ' + name + ' left the head')

    def test_landmark_eyes_outside_the_head_are_rejected(self):
        mouth = {'ai_lm': {'eyes': [[10.0, 10.0], [600.0, 600.0]]}}
        self.assertIsNone(puppet._plain_eyes(mouth, HEAD))
        mouth = {'ai_lm': {'eyes': [[150.0, 150.0], [260.0, 150.0]]}}
        found = puppet._plain_eyes(mouth, HEAD)
        self.assertEqual(len(found['eyes']), 2)
        self.assertGreaterEqual(found['eyes'][0]['h'], HEAD['h'] * 0.08)
        self.assertLessEqual(found['eyes'][0]['h'], HEAD['h'] * 0.20)

    def test_one_landmark_eye_is_one_slot(self):
        mouth = {'ai_lm': {'eyes': [[150.0, 150.0], [152.0, 151.0]]}}
        self.assertEqual(len(puppet._plain_eyes(mouth, HEAD)['eyes']), 1)


if __name__ == '__main__':
    unittest.main()
