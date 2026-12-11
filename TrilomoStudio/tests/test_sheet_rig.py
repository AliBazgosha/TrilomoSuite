from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import live
import puppet
import sheet_rig


class SheetRigTests(unittest.TestCase):
    def test_approved_pose_builds_once_and_places_two_shots(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            sheet = project / 'sheet.png'
            image = Image.new('RGB', (480, 480), '#eeeeee')
            art = ImageDraw.Draw(image)
            art.ellipse((188, 43, 292, 153), fill='#cc804e')
            art.rounded_rectangle((193, 148, 287, 282), radius=13, fill='#286051')
            art.line((205, 165, 143, 231, 120, 201), fill='#cb804f', width=29)
            art.line((277, 165, 338, 229, 353, 198), fill='#cb804f', width=29)
            art.line((218, 256, 192, 330, 157, 426), fill='#635566', width=32)
            art.line((260, 257, 279, 334, 312, 426), fill='#635566', width=32)
            image.save(sheet)
            spec = {'view': 'front', 'box': [.1, .035, .9, .965], 'name': 'neutral'}
            plan = {'p': directory, 'sheet': str(sheet), 'protagonist': 'a human explorer'}
            with patch.object(live, 'plan', return_value=plan), patch.object(live, '_ask_vision', return_value=None), patch.object(puppet, 'make', wraps=puppet.make) as make:
                self.assertTrue(live.approve_sheet('project', [spec])['ok'])
                self.assertTrue(live.approve_sheet('project', [spec])['ok'])
                self.assertEqual(make.call_count, 1)
            poses = sheet_rig.approved(project, sheet)
            self.assertEqual(len(poses), 1)
            self.assertIsNone(sheet_rig.selection(project, 'shot_01', 'back', poses))
            frame = (320, 480)
            left = sheet_rig.place(project, poses[0], project / 'left', {'dist': 'FS', 'pos': 'left'}, frame, 'shot_01')
            close = sheet_rig.place(project, poses[0], project / 'close', {'dist': 'CU', 'pos': 'right'}, frame, 'shot_02')
            self.assertEqual(left['parts'], close['parts'])
            self.assertEqual(left['joints'], close['joints'])
            self.assertTrue(left['face']['on'])
            self.assertGreater(puppet.placement(close, frame)[0, 0], puppet.placement(left, frame)[0, 0])
            pose = puppet.sample(puppet.auto_anim(left, {'emotion': 'surprise'}, 2), 0)
            pixels = np.asarray(puppet.render_still(left, pose, frame))
            self.assertGreater(int(np.sum(pixels[..., 3] > 128)), 100)
            image.resize((480, 481)).save(sheet)
            self.assertEqual(sheet_rig.approved(project, sheet), [])
