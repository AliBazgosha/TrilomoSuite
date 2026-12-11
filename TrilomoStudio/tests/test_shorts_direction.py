import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw

import native
import board as board_page
import live
import shot_scene
from auto import flow_prompts
from core import lumoguard, shorts_direction

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'core'))
import flowbot


class ShortsDirectionTest(unittest.TestCase):
    def test_minute_pacing_preserves_spoken_words_and_shot_continuity(self):
        script = 'NARRATOR: ' + ' '.join(f'token{index},' for index in range(151))
        script += '\nHAND: point at the screen\nLUMO: That was close.'
        lines = lumoguard.script_lines(script)
        board = {'shots': [{'n': index, 'line': 'incorrect transcript from image model',
                            'uses_character': True, 'env': 'E1', 'distance': 'MS', 'angle': 'eye',
                            'image_prompt': 'A stone courtyard. An explorer waits.'} for index in range(7)]}
        shorts_direction.pace(board, lines, 60)
        lumoguard.direct_storyboard(board)
        shots = board['shots']
        self.assertEqual(len(shots), 10)
        self.assertEqual(' '.join(shot['line'] for shot in shots), ' '.join(line for _, line in lines))
        self.assertEqual(shots[0]['start'], 0)
        self.assertEqual(shots[-1]['end'], 60)
        self.assertTrue(all(4.0 < shot['seconds'] < 8.0 for shot in shots))
        self.assertEqual(set(shot['env'] for shot in shots), {'E1'})
        self.assertGreater(len({shot['dir']['dist'] for shot in shots}), 1)
        self.assertIn('all four figures', board['character_sheet_prompt'])

    def test_plate_then_look_then_green_then_alternate(self):
        board = {'production': {'version': 1}, 'character_sheet_prompt': 'The explorer, full body.',
                 'shots': [{'n': 1, 'line': 'The first step.', 'uses_character': True, 'map_plan': {'normal': True},
                            'image_prompt': 'Stone courtyard. An explorer steps in.',
                            'pose_variants': [{'at': .65, 'pose': 'crouch with left hand extended'}]},
                           {'n': 2, 'line': 'The empty courtyard.', 'uses_character': False, 'map_plan': {},
                            'image_prompt': 'Stone courtyard, bright dawn.'}]}
        lumoguard.direct_storyboard(board)
        prompts = flow_prompts(board)
        robot = object.__new__(flowbot.FlowBot)
        robot.cfg = {}
        items = sorted(robot.with_extras(prompts, extras=False), key=flowbot.asset_order)
        self.assertEqual([item['label'] for item in items], ['00', '01', '02', 'R01', 'G01', 'P1_01'])
        self.assertEqual(items[3]['required_refs'], ['01', '00'])
        self.assertEqual(items[4]['required_refs'], ['R01', '00'])
        self.assertEqual(items[5]['required_refs'], ['R01', 'G01', '00'])
        items = [{'kind': 'shot', **item, 'status': 'queued', 'files': []} for item in items]
        job = {'items': items, 'pick_pause': True, 'out': ''}
        self.assertEqual(robot._next(job)['label'], '00')
        items[0].update(status='done', files=['identity.png'])
        self.assertEqual(robot._next(job), 'pick')
        job.update(picking=False, picked=True)
        self.assertEqual(robot._next(job)['label'], '01')
        self.assertEqual(robot._next(job)['label'], '02')
        items[1].update(status='done', files=['plate.png'])
        self.assertEqual(robot._next(job)['label'], 'R01')
        self.assertEqual(robot._next(job), 'wait')
        items[3].update(status='error')
        self.assertEqual(robot._next(job), 'wait')
        self.assertEqual(items[4]['err'], 'SHOT_REFERENCE_MISSING: R01')
        self.assertEqual(items[5]['err'], 'SHOT_REFERENCE_MISSING: R01, G01')

    def test_sheet_route_requests_only_usable_assets(self):
        storyboard = {'character_sheet_prompt': 'The explorer, full body.',
                      'shots': [{'n': 1, 'uses_character': True, 'map_plan': {'normal': True},
                                 'image_prompt': 'The explorer waits in a courtyard.',
                                 'pose_variants': [{'at': .65, 'pose': 'crouch'}]}]}
        lumoguard.direct_storyboard(storyboard)
        robot = object.__new__(flowbot.FlowBot)
        robot.cfg = {'flow_green': 'both', 'loop_cap': 0}
        items = robot.with_extras(flow_prompts(storyboard, puppet_enabled=True))
        self.assertEqual([item['label'] for item in items], ['00', '01', 'R01'])
        self.assertEqual(items[2]['required_refs'], ['01', '00'])
        plate, look, green = {'rel': 'plate.png'}, {'rel': '', 'required': True}, {'rel': '', 'required': False}
        state = {'shots': [{'img': plate, 'assets': [look, green]}]}
        self.assertFalse(board_page.images_ready(state))
        look['rel'] = 'composite.png'
        self.assertTrue(board_page.images_ready(state))
        green['required'] = True
        self.assertFalse(board_page.images_ready(state))

    def test_picture_budget_caps_the_extras_without_breaking_references(self):
        storyboard = {'production': {'version': 1}, 'character_sheet_prompt': 'The explorer, full body.',
                      'environments': [{'id': 'E1', 'sheet_prompt': 'a courtyard'}, {'id': 'E2', 'sheet_prompt': 'a hall'}],
                      'shots': [{'n': index, 'line': 'Line %d.' % index, 'env': 'E%d' % (1 + index % 2), 'uses_character': True,
                                 'image_prompt': 'A courtyard with an explorer.', 'char_prompt': 'the explorer waits',
                                 'key_shot': index in (1, 10),
                                 'dir': {'view': 'front', 'dist': 'MS', 'angle': 'eye', 'emotion': 'neutral'}}
                                for index in range(1, 11)]}
        lumoguard.direct_storyboard(storyboard)
        robot = object.__new__(flowbot.FlowBot)
        robot.cfg = {'flow_green': 'both', 'loop_cap': 5}
        items = robot.with_extras(flow_prompts(storyboard))
        self.assertLessEqual(len(items), flowbot.MAX_IMAGES)
        labels = {str(item.get('label')) for item in items}
        self.assertTrue(all(str(ref) in labels for item in items for ref in (item.get('required_refs') or [])))
        robot.cfg = {'flow_green': 'both', 'loop_cap': 5, 'img_budget': 40}
        self.assertGreater(len(robot.with_extras(flow_prompts(storyboard))), flowbot.MAX_IMAGES)

    def test_pacing_holds_payoff_preserves_authored_camera_and_staged_motion(self):
        def shot(line, beat):
            return {'line': line, 'beat': beat, 'camera': 'eye-level 40mm', 'distance': 'MS', 'env': 'E1'}

        storyboard = {'shots': [shot('Watch it now', 'hook'), shot('Then it turns', 'action'), shot('That was unexpected', 'payoff')]}
        shorts_direction.pace(storyboard, [('narrator', 'Watch it now Then it turns That was unexpected')], 8)
        self.assertGreater(storyboard['shots'][-1]['seconds'], storyboard['shots'][0]['seconds'])
        self.assertTrue(all(item['camera'] == 'eye-level 40mm' for item in storyboard['shots']))
        action = {**shot('He walks back behind the large wall', 'action'), 'actor_blocking': 'Cross behind wall'}
        storyboard = {'shots': [action, shot('He disappears', 'payoff')]}
        shorts_direction.pace(storyboard, [('narrator', 'He walks back behind the large wall He disappears')], 8)
        self.assertEqual(storyboard['shots'][0]['line'], action['line'])
        self.assertEqual(storyboard['shots'][0]['camera'], action['camera'])

    def test_retry_builds_only_the_requested_empty_shot_without_subject_model(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            plate = project / 'plate.png'
            Image.new('RGB', (32, 48), 'orange').save(plate)
            empty = {'key': 'shot_01', 'src': str(plate), 'char': False, 'env': 'E1', 'map_plan': {}}
            other = {'key': 'shot_02', 'src': str(plate), 'char': True, 'env': 'E2', 'green_edit': ''}
            plan = {'p': directory, 'shots': [empty, other], 'envs': [{'label': 'E1'}, {'label': 'E2'}]}
            photoshop = Mock()
            photoshop.paths.return_value = {'plate': str(project / 'missing.png')}
            job = {}
            with patch.dict(live.X, {'PS': photoshop, 'cfg': lambda: {}, 'PJ': Mock()}), \
                 patch.object(live, 'plan', return_value=plan), patch.object(live, 'build_env', return_value='') as environment, \
                 patch.object(live, 'ensure_ml') as subject_model, patch.object(board_page, 'mv') as gemini:
                result = live.build('episode', ['shot_01'], force=True, job=job)
                self.assertTrue(live.scene_ready(directory, empty))
                self.assertTrue(result['ok'])
                environment.assert_called_once()
                self.assertEqual(environment.call_args.args[1:3], ({'label': 'E1'}, False))
                subject_model.assert_not_called()
                gemini.assert_not_called()

    def test_alternate_pose_has_own_registered_surface_maps_and_is_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / 'scene.json'
            plate = Image.new('RGB', (80, 80), '#223355')
            actor = Image.new('RGBA', plate.size)
            ImageDraw.Draw(actor).rectangle((25, 19, 55, 66), fill=(232, 70, 52))
            alternate = Image.new('RGBA', plate.size)
            ImageDraw.Draw(alternate).rectangle((30, 36, 50, 66), fill=(230, 211, 60))
            regions = [{'name': 'skin', 'polygon': [[.30, .24], [.69, .24], [.69, .45], [.30, .45]]},
                       {'name': 'wool', 'polygon': [[.30, .49], [.69, .49], [.69, .83], [.30, .83]]}]
            scene_data = shot_scene.prepare(manifest, plate, actor, {'materials': regions}, variants=[(1.2, alternate, [])], make_maps=True)
            scene = shot_scene.Scene(manifest, 80, 80)
            self.assertFalse(np.array_equal(scene.frame(0, False), scene.frame(1.3, False)))
            self.assertNotEqual(scene.frame(0, False).getpixel((40, 50)), scene.frame(0, True).getpixel((40, 50)))
            for pose in scene_data['actors'][0]['poses']:
                with Image.open(root / pose['image']) as cutout:
                    for name in ('normal', 'roughness', 'height', 'ao'):
                        with Image.open(root / pose[name]) as image:
                            self.assertEqual(image.size, cutout.size)
            base = scene_data['actors'][0]['poses'][0]
            with Image.open(root / base['roughness']) as image:
                self.assertLess(image.getpixel((10, 10)), image.getpixel((10, 30)))
            scene_plan = {'scene': str(manifest)}
            self.assertEqual(native.animation_problem(scene_plan, {'actor': True, 'maps': True, 'poses': 1}), '')
            self.assertIn('پوز', native.animation_problem(scene_plan, {'actor': True, 'poses': 2}))
