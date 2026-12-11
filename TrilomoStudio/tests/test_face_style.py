import unittest

import numpy as np

import facekit as FK


def _character(rgb=(150, 100, 70), dark=(20, 16, 14), light=(240, 238, 232)):
    img = np.zeros((120, 120, 4), np.uint8)
    img[..., :3] = rgb
    img[..., 3] = 255
    img[10:30, 10:30, :3] = dark
    img[40:60, 40:60, :3] = light
    return img


class FaceStyleTest(unittest.TestCase):
    def test_palette_style_returns_none_for_a_near_empty_picture(self):
        self.assertIsNone(FK._palette_style(np.zeros((8, 8, 4), np.uint8)))
        self.assertIsNone(FK._palette_style(np.zeros((120, 120, 4), np.uint8)))   # fully transparent

    def test_plain_character_gets_its_own_outline_colour(self):
        st = FK.style_from(_character())
        self.assertEqual(st.get('derived'), 'palette')
        self.assertNotEqual(st['line'], FK.DEF_STYLE['line'])                # the style really came from the picture
        self.assertEqual(st['line'], st['pupil'])                           # outline and pupil share the dark tone
        line_lum = float(np.asarray(st['line'], np.float32) @ FK._LUM)
        white_lum = float(np.asarray(st['white'], np.float32) @ FK._LUM)
        self.assertLess(line_lum, white_lum)                                 # dark lines, light whites
        self.assertLess(line_lum, 120.0)
        self.assertGreater(white_lum, 180.0)

    def test_an_all_transparent_picture_keeps_the_default_style(self):
        st = FK.style_from(np.zeros((120, 120, 4), np.uint8))
        plain = {k: v for k, v in st.items() if k != 'derived'}
        self.assertEqual(plain, FK.DEF_STYLE)
        self.assertNotIn('derived', st)

    def test_style_key_is_stable_and_ignores_found(self):
        a = dict(FK.DEF_STYLE, derived='palette', found=True)
        b = dict(FK.DEF_STYLE, derived='palette')
        self.assertEqual(FK.style_key(a), FK.style_key(b))
        self.assertNotEqual(FK.style_key(a), FK.style_key(dict(FK.DEF_STYLE)))


if __name__ == '__main__':
    unittest.main()
