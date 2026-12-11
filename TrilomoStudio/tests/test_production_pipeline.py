import os
import copy
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import adobe
import auto
import cut
import native
import shot_scene


class ProductionPipelineTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        self.plate = self.project / 'plate.png'
        Image.new('RGB', (64, 64), (15, 110, 190)).save(self.plate)
        self.shot = {'id': 's1', 'key': 'shot_01', 'start': 0, 'end': 2, 'src': str(self.plate),
                     'move': 'none', 'grade': 'none', 'zoom': 1, 'trans': 'cut'}
        self.edl = {'shots': [self.shot], 'dur': 2, 'w': 64, 'h': 64, 'fps': 10, '_n': 1}
        self.board = [{'n': 1, 'uses_character': False}]
        editor = SimpleNamespace(load=lambda pid: (self.edl, str(self.project)),
                                 ctx_of=lambda pid: {'board': self.board}, ndir=cut.ndir)
        self.enterContext(patch.dict(native.X, CUT=editor, LIVE=None, cfg=lambda: {}, win=os.name == 'nt'))

    def test_final_blocks_actor_missing_but_allows_background(self):
        self.assertEqual(native.animation_plan('p', self.project, self.edl)[0]['problem'], '')
        self.board[0]['uses_character'] = True
        with self.assertRaisesRegex(RuntimeError, 'ANIMATION_NOT_READY: shot_01'):
            native.render('p', 'animation')
        self.assertFalse(Path(native.animation_manifest(self.project)).exists())

    def test_split_has_two_playable_clips_that_survive_repeat_and_reject_stale(self):
        second = cut.split(self.edl, 's1', .7)
        native.render('p', 'animation')
        shots = native.animation_clips('p', self.project, self.edl)
        paths = [shot['live_clip'] for shot in shots]
        self.assertTrue(all(paths))
        self.assertEqual(len(set(paths)), 2)
        self.assertEqual([shot['segment'] for shot in shots], ['s1', second['id']])
        def duration(path):
            result = subprocess.run([native.ffmpeg(), '-hide_banner', '-i', path, '-f', 'null', '-'],
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            return float(re.search(r'Duration: 00:00:(\d+\.\d+)', result.stderr).group(1))
        self.assertEqual([duration(path) for path in paths], [.7, 1.3])
        native.render('p', 'animation')
        self.assertEqual([shot['live_clip'] for shot in native.animation_clips('p', self.project, self.edl)], paths)
        second['grade'] = 'teal'
        self.assertEqual([shot['live_clip'] for shot in native.animation_clips('p', self.project, self.edl)], [paths[0], ''])

    def test_ae_xml_cannot_substitute_internal_animation(self):
        timeline = {'fps': 10, 'w': 64, 'h': 64, 'dur': 2, 'voice': 'voice.wav', 'sfx': [], 'markers': [],
                    'ae_render': None, 'shots': [{**self.shot, 'live_clip': 'native.mp4'}]}
        with self.assertRaisesRegex(ValueError, 'AE_RENDER_NOT_READY'):
            adobe.pr_xml(timeline, 'Test', visuals='ae')
        self.assertIn('native.mp4', adobe.pr_xml(timeline, 'Test', visuals='animated'))

    def test_scene_cache_tracks_sync_and_lighting(self):
        scene = SimpleNamespace(sources={})
        shot = {**self.shot, 'scene': str(self.plate)}
        def key(item, quality='final'):
            return native.scene_cache_key(item, scene, 64, 64, 10, 20, quality)
        self.assertNotEqual(key(shot), key({**shot, 'start': 1, 'rig_talk': True}))
        self.assertNotEqual(key(shot), key({**shot, 'grade': 'teal'}))
        self.assertNotEqual(key(shot, 'preview'), key({**shot, 'scene_light_preview': False}, 'preview'))
        self.assertEqual(key(shot), key({**shot, 'scene_light_preview': False}))

    def test_three_depths_cover_actor_and_render_to_real_video(self):
        plate = Image.new('RGB', (64, 64), (25, 70, 180))
        draw = ImageDraw.Draw(plate)
        draw.rectangle((21, 22, 53, 57), fill=(80, 150, 80))
        draw.rectangle((6, 36, 29, 61), fill=(110, 62, 35))
        actor = Image.new('RGBA', plate.size)
        ImageDraw.Draw(actor).rectangle((16, 42, 27, 57), fill=(240, 200, 60))
        def plane(role, left, top, right, bottom):
            return {'role': role, 'polygon': [[x / 63, y / 63] for x, y in
                                              ((left, top), (right, top), (right, bottom), (left, bottom))]}

        masks = {'layers': [plane('foreground', 6, 36, 29, 61), plane('midground', 21, 22, 53, 57)]}
        manifest = shot_scene.location(self.project, 'shot_01')
        with self.assertRaisesRegex(ValueError, 'دو مرز'):
            shot_scene.prepare(manifest, plate, masks={'layers': masks['layers'][:1]}, depth_planes=True)
        depth = [{'t': 0, 'x': .35, 'y': .89, 'scale': .28, 'depth': .60},
                 {'t': 1, 'x': .35, 'y': .89, 'scale': .28, 'depth': .90}]
        scene_data = shot_scene.prepare(manifest, plate, actor, masks, keys=depth, depth_planes=True)
        scene = shot_scene.Scene(manifest, 64, 64)
        middle, foreground = [scene.alpha(layer['image']) for layer in scene_data['layers']]
        self.assertEqual(foreground.getpixel((48, 42))[-1], 0)
        self.assertEqual(middle.getpixel((28, 42)), (80, 150, 80, 255))
        self.assertNotEqual(scene.load(scene_data['plate'], 'RGB').getpixel((24, 48)), (110, 62, 35))
        self.assertEqual(scene.frame(0, False).getpixel((22, 50))[:3], (110, 62, 35))
        self.assertEqual(scene.frame(1, False).getpixel((22, 50))[:3], (240, 200, 60))
        self.assertNotEqual(scene.frame(1, True).getpixel((22, 50)), scene.frame(1, False).getpixel((22, 50)))
        self.assertNotIn('surface_maps', scene_data)
        self.board[0].update(uses_character=True, depth_planes=True, map_plan={})
        native.render('p', 'animation')
        clip = native.animation_clips('p', self.project, self.edl)[0]['live_clip']
        result = subprocess.run([native.ffmpeg(), '-v', 'error', '-i', clip, '-f', 'null', '-'],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_auto_workflow_only_checks_edit_after_animation(self):
        stages = [name for name, _, _ in auto.ST]
        self.assertLess(stages.index('board'), stages.index('live'))
        self.assertLess(stages.index('analyze'), stages.index('direct'))
        self.assertLess(stages.index('direct'), stages.index('animation'))
        self.assertLess(stages.index('animation'), stages.index('edit'))
        self.assertEqual([name for name, _, step in auto.ST if step == 'edit'], ['edit'])

    def test_reseed_keeps_locked_cut_and_loads_fresh_media(self):
        fresh = {**self.edl, 'shots': [{**self.shot, 'end': 1.1},
                 {**self.shot, 'id': 's2', 'key': 'shot_02', 'start': 1.1}],
                 'voice': {'path': 'new.wav'}, 'cap': {'words': []}, 'lumo': {'cues': []},
                 'hand': {'cues': []}, 'music': {}, 'ov': [], 'sfx': [], 'dir': {}}
        previous = copy.deepcopy(fresh)
        previous['shots'][0].update(lock=True, end=.8, src='previous-plate.png', grade='trilomo', grade_strength=40)
        previous['shots'][1]['start'] = .8
        previous['voice'] = {'path': 'old.wav', 'gain': -4}
        with patch.object(cut, 'load', return_value=(previous, str(self.project))), patch.object(cut, 'seed', return_value=fresh):
            restored = cut.reseed('p')
        self.assertEqual(restored['shots'][0]['end'], .8)
        self.assertEqual(restored['shots'][1]['start'], .8)
        self.assertEqual(restored['shots'][0]['grade_strength'], 40)
        self.assertEqual(restored['shots'][0]['src'], str(self.plate))
        self.assertEqual(restored['voice'], {'path': 'new.wav', 'gain': -4})


if __name__ == '__main__':
    unittest.main()
