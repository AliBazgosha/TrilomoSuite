import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adobe
import shot_scene
from core.shot_assets import asset_role, judge_rules


class ShotSceneTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / 'scene.json'
        plate = Image.new('RGB', (64, 64), 'navy')
        ImageDraw.Draw(plate).rectangle((12, 20, 30, 60), fill='green')
        actor = Image.new('RGBA', (64, 64))
        ImageDraw.Draw(actor).rectangle((17, 35, 27, 54), fill=(240, 110, 90, 255))
        shot_scene.prepare(self.manifest, plate, actor, {
            'layers': [{'depth': .7, 'polygon': [[12/63, 20/63], [30/63, 20/63], [30/63, 60/63], [12/63, 60/63]]}],
            'materials': [{'name': 'skin', 'polygon': [[.26, .54], [.45, .54], [.45, .88], [.26, .88]]}],
            'light': [{'t': 0, 'power': .3, 'ambient': .2}],
        }, keys=[{'t': 0, 'x': .35, 'y': .86, 'scale': .31, 'depth': .5},
                 {'t': 1, 'x': .69, 'y': .86, 'scale': .44, 'depth': .8}])

    def test_occluder_and_distance(self):
        scene = shot_scene.Scene(self.manifest, 64, 64)
        first = scene.frame(0, False)
        last = scene.frame(1, False)
        self.assertEqual(first.getpixel((22, 45))[:3], (0, 128, 0))
        self.assertEqual(last.getpixel((44, 45))[:3], (240, 110, 90))
        self.assertNotEqual(last.getpixel((44, 32)), first.getpixel((44, 32)))

    def test_final_cannot_disable_lighting(self):
        from unittest.mock import patch

        outputs = []

        class Writer:
            def __init__(self, path, *args):
                self.path = Path(path)

            def put(self, frame):
                outputs.append(frame.copy())

            def close(self):
                self.path.touch()

        with patch('rig.Writer', Writer):
            for quality in ('preview', 'final'):
                shot_scene.render(self.manifest, str(self.root / (quality + '.mp4')), 64, 64, 2, 3, quality, enabled=False)
        self.assertFalse(np.array_equal(outputs[2], outputs[5]))
        self.assertLess(outputs[5][45, 44, 0], outputs[2][45, 44, 0])

    def test_reject_misaligned_map(self):
        data = json.loads(self.manifest.read_text(encoding='utf-8'))
        Image.new('RGB', (7, 8)).save(self.root / 'wrong.png')
        data['actors'][0]['normal'] = 'wrong.png'
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'SCENE_MAP_ALIGNMENT'):
            shot_scene.Scene(self.manifest, 64, 64)

    def test_environment_judge_and_no_stills_in_edit(self):
        self.assertIn('MUST be absent', judge_rules(asset_role({'sep': 1})))
        self.assertEqual(asset_role({'kind': 'green', 'sep': 1}), 'cutout')
        timeline = {'fps': 30, 'w': 1080, 'h': 1920, 'dur': 2, 'ae_render': None, 'voice': 'voice.wav', 'markers': [], 'sfx': [],
                    'shots': [{'start': 0, 'end': 1, 'path': 'plate.png', 'live_clip': 'animated.mp4'},
                              {'start': 1, 'end': 2, 'path': 'missing-animation.png'}]}
        xml = adobe.pr_xml(timeline, 'Test')
        ET.fromstring(xml)
        self.assertIn('animated.mp4', xml)
        self.assertNotIn('.png', xml)


if __name__ == '__main__':
    unittest.main()
