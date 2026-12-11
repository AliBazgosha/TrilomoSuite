"""1.6: the automatic mode reads the poses off the character sheet itself (no hand drawn boxes)."""
import unittest
import os
import tempfile
import types

import numpy as np
from PIL import Image, ImageDraw

import live


def sheet(width=900, height=600):
    """four full body figures on a transparent sheet + one wide strip of limb pieces (not a pose)"""
    image = np.zeros((height, width, 4), np.uint8)
    for left in (40, 250, 460, 670):
        image[120:480, left:left + 140, :] = (90, 120, 200, 255)        # a tall figure
        image[120:200, left + 40:left + 100, :] = (230, 190, 160, 255)  # its head
    image[520:560, 40:820, :] = (60, 60, 60, 255)                       # a limb strip: wide and short
    return image


class AutoPoseTest(unittest.TestCase):
    def test_a_sheet_becomes_approved_poses_without_a_human(self):
        """the whole automatic path: sheet -> boxes -> approved poses -> a shot that can be rigged"""
        import photoshop as PSm
        temporary = tempfile.mkdtemp(prefix='autopose_')
        project = os.path.join(temporary, 'proj')
        os.makedirs(os.path.join(project, '04_storyboard', 'shots'))
        sheet_path = os.path.join(temporary, 'sheet.png')
        figure = Image.new('RGBA', (370, 900), (0, 0, 0, 0))
        draw = ImageDraw.Draw(figure)
        for left in (10, 190):
            base = left
            draw.ellipse((base + 40, 40, base + 120, 150), fill=(228, 184, 152, 255))       # head
            draw.rectangle((base + 55, 150, base + 105, 175), fill=(225, 180, 150, 255))    # neck
            draw.rectangle((base + 25, 175, base + 135, 470), fill=(60, 90, 160, 255))      # body
            draw.rectangle((base + 5, 185, base + 30, 430), fill=(60, 90, 160, 255))        # arms
            draw.rectangle((base + 130, 185, base + 155, 430), fill=(60, 90, 160, 255))
            draw.rectangle((base + 45, 470, base + 80, 860), fill=(40, 40, 60, 255))        # legs
            draw.rectangle((base + 85, 470, base + 120, 860), fill=(40, 40, 60, 255))
        figure.save(sheet_path)
        res = {'character_sheet_prompt': 'a fox explorer', 'characters': [{'id': 'lead', 'name': 'Fox', 'plan': 'biped'}],
               'environments': [{'id': 'E1', 'name': 'Field', 'sheet_prompt': 'a field'}],
               'shots': [{'n': 1, 'line': 'He looks.', 'env': 'E1', 'uses_character': True, 'dir': {'view': 'front'}}]}
        srcs = {'shot_01': {'path': ''}}
        cfg = {'live_puppet': True, 'live_ai_joints': False, 'live_auto_poses': True}
        live.init(PJ=types.SimpleNamespace(mv_data=lambda: None, note=lambda *a: None,
                                           _flow_files=lambda sid, refs=False, extra=False: [{'label': '00', 'rel': sheet_path}]),
                  PS=types.SimpleNamespace(_sources=lambda pid: ({}, project, '', srcs), paths=PSm.paths, _key=PSm._key),
                  CUT=types.SimpleNamespace(ctx_of=lambda pid: {'p': project, 'sid': 5, 'res': res, 'board': res['shots'],
                                                                'fmt': 'short', 'title': 't'}),
                  cfg=lambda: cfg, save_cfg=lambda update: cfg.update(update), log=lambda *a: None,
                  http_json=lambda *a, **k: {'live': {}}, mv_port=lambda: 1)
        self.assertTrue(live.plan('x')['sheet'], 'the sheet is seen by the plan')
        found = live.auto_poses('x')
        self.assertGreaterEqual(found, 1)
        import sheet_rig
        poses = sheet_rig.approved(project, sheet_path)
        self.assertTrue(poses, 'poses were approved without a human drawing boxes')
        self.assertTrue(all(pose['view'] in live.POSE_VIEWS for pose in poses))
        self.assertTrue(all(os.path.isfile(os.path.join(sheet_rig.root(project), pose['id'], 'puppet.json')) for pose in poses))

    def test_local_blobs_find_the_figures_and_skip_the_limb_strip(self):
        from PIL import Image
        boxes = live._pose_boxes_local(Image.fromarray(sheet()))
        self.assertEqual(len(boxes), 4)
        for box in boxes:
            self.assertGreater(box[3], box[2], 'a pose box is taller than wide')
        self.assertLess(boxes[0][0], boxes[1][0], 'left to right')

    def test_a_jpg_sheet_on_a_plain_backdrop_in_rows(self):
        """a real sheet is a JPG on white, drawn in rows: every row is separated and the views follow the sheet order"""
        image = np.full((900, 900, 3), 222, np.uint8)
        for top in (30, 330, 630):
            for left in (30, 200, 370, 540, 710):
                image[top:top + 250, left:left + 120] = (70, 100, 170)
                image[top:top + 60, left + 40:left + 80] = (230, 190, 160)
        boxes = live._pose_boxes_local(Image.fromarray(image))
        self.assertGreaterEqual(len(boxes), 10, 'all three rows are found (%d)' % len(boxes))
        views = live._row_views(boxes)
        self.assertEqual([view for view, _ in views], ['front', '3q_left', '3q_right', 'profile_left', 'back'])
        for _, box in views:
            self.assertGreater(box[2], 0.05, 'a row of another row never squeezes this box (%s)' % (box,))

    def test_boxes_outside_the_sheet_or_too_flat_are_dropped(self):
        cast = {'lead': {}}
        rows = live._clean_boxes([
            {'actor': 'lead', 'view': 'front', 'box': [0.1, 0.1, 0.2, 0.7]},
            {'actor': 'lead', 'view': 'front', 'box': [0.1, 0.1, 0.2, 0.7]},
            {'actor': 'lead', 'view': 'front', 'box': [0.1, 0.1, 0.6, 0.2]},
            {'actor': 'lead', 'view': 'front', 'box': [0.9, 0.1, 0.4, 0.7]},
            {'actor': 'nobody', 'view': 'sideways', 'box': [0.5, 0.1, 0.2, 0.7]},
            {'actor': 'lead', 'view': 'profile_left', 'box': ['x', 0.1, 0.2, 0.7]},
        ], cast)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['view'], 'front')
        self.assertEqual(rows[1]['actor'], 'lead')
        self.assertEqual(rows[1]['view'], '')
        self.assertLessEqual(rows[1]['box'][0] + rows[1]['box'][2], 1.0)

    def test_an_empty_sheet_yields_nothing(self):
        from PIL import Image
        self.assertEqual(live._pose_boxes_local(Image.new('RGBA', (400, 400), (0, 0, 0, 0))), [])


if __name__ == '__main__':
    unittest.main()
