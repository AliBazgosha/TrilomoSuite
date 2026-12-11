import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw

import brand_grade
import live
import native
import puppet
import sheet_rig
import shot_scene
from core import cast_direction, lumoguard, shorts_direction


class CastGradeTests(unittest.TestCase):
    def test_storyboard_cast_keeps_entities_and_actorless_shots(self):
        board = {'characters': [{'id': 'fox', 'name': 'Fox', 'plan': 'quadruped'}, {'id': 'crow', 'plan': 'bird'},
                                {'id': 'human', 'plan': 'biped'}, {'id': '../unsafe'}],
                 'shots': [{'line': 'The fox crosses the pond', 'image_prompt': 'a marsh',
                            'actors': [{'id': 'fox', 'view': 'profile_left', 'speaks': True, 'action': 'jumps',
                                        'blocking': [{'at': 0, 'depth': .2}, {'at': 1, 'depth': .9}]},
                                       {'id': 'crow', 'view': '3q_right'}, {'id': 'human', 'view': 'front'}]},
                           {'line': 'The marsh becomes quiet again', 'image_prompt': 'still water', 'actors': []}]}
        transcript = [(0, shot['line']) for shot in board['shots']]
        shorts_direction.pace(board, transcript, 5)
        lumoguard.direct_storyboard(board)
        self.assertEqual([actor['id'] for actor in board['characters']], ['fox', 'crow', 'human'])
        first, second = board['shots']
        self.assertEqual([actor['view'] for actor in first['actors']], ['profile_left', '3q_right', 'front'])
        self.assertEqual(first['actors'][0]['blocking'][-1]['depth'], .9)
        self.assertIn('crow', first['look_prompt'])
        self.assertIn(cast_direction.ATLAS, board['character_sheet_prompt'])
        self.assertFalse(second['uses_character'])
        self.assertEqual(second['map_plan'], {})

    def test_cast_own_rigs_blocking_and_manual_face(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            path = project / 'sheet.png'
            sheet = Image.new('RGB', (640, 420), '#eeeeee')
            art = ImageDraw.Draw(sheet)
            art.ellipse((110, 32, 210, 125), fill='#cc804e')
            art.rounded_rectangle((116, 122, 204, 256), radius=13, fill='#286051')
            art.line((129, 143, 78, 210, 59, 184), fill='#cb804f', width=27)
            art.line((190, 143, 246, 208, 263, 181), fill='#cb804f', width=27)
            art.line((140, 240, 121, 301, 91, 388), fill='#635566', width=32)
            art.line((181, 240, 200, 307, 233, 390), fill='#635566', width=32)
            art.ellipse((418, 160, 568, 235), fill='#a35328')
            art.ellipse((378, 109, 450, 188), fill='#a35328')
            art.polygon([(385, 133), (381, 82), (416, 121), (424, 86), (440, 145)], fill='#a35328')
            art.line((557, 200, 607, 163, 612, 100), fill='#ad623e', width=17)
            for offset in (0, 23, 99, 122):
                art.line((428 + offset, 201, 424 + offset, 262, 419 + offset, 290), fill='#ae5930', width=14)
            sheet.save(path)
            characters = [{'id': 'human', 'name': 'Explorer', 'plan': 'biped'},
                          {'id': 'fox', 'name': 'Fox', 'species': 'red fox', 'plan': 'quadruped'}]
            board = {'p': directory, 'sheet': str(path), 'characters': characters, 'fmt': 'short'}
            specs = [{'actor': 'human', 'view': 'front', 'box': [.025, .03, .465, .98]},
                     {'actor': 'fox', 'view': 'profile_left', 'box': [.55, .09, .99, .9]}]
            with patch.object(live, 'plan', return_value=board), patch.object(live, '_ask_vision', return_value=None):
                self.assertEqual(live.approve_sheet('project', specs)['count'], 2)
            normalized = cast_direction.actors({'actors': [{'id': 'human', 'view': 'front', 'blocking': [{'at': 0, 'depth': .3}]},
                                                          {'id': 'fox', 'view': 'profile_left',
                                                           'blocking': [{'at': 0, 'x': .6, 'depth': .6}, {'at': 1, 'x': .2, 'depth': .8}]}]}, characters)
            shot = {'key': 'shot_01', 'actors': normalized, 'char': True, 'seconds': 2, 'sheet_rig': True,
                    'map_plan': {'normal': 'local'}, 'env': '', 'i': 0}
            cast = live.sheet_cast(board, shot)
            self.assertIsNone(sheet_rig.selection(project, 'shot_01', 'profile_left', sheet_rig.approved(project, path), 'human'))
            size = (160, 280)
            plate_path = project / 'clean.png'
            Image.new('RGB', size, '#405020').save(plate_path)
            shot['src'] = str(plate_path)
            paths = {asset: str(project / f'{asset}.png') for asset in ('subject', 'plate')}
            rig_path = live.rig_json(project, shot['key'])
            with patch.object(live, '_plate_src', return_value=(paths['plate'], 'background')), patch.object(live, 'C', return_value=False):
                result = live._build_sep(board, shot, {}, paths, rig_path, '', 'test', {}, cast=cast)
            self.assertTrue(result['ok'])
            for actor, pose in cast.values():
                self.assertTrue((sheet_rig.root(project) / pose['id'] / 'parts-atlas.png').is_file())
                folder = live.actor_folder(project, shot['key'], actor['id'])
                placed = live._imports()[0].load(folder)
                self.assertEqual(placed['view'], actor['view'])
                self.assertEqual(placed['plan'], next(item['plan'] for item in characters if item['id'] == actor['id']))
            scene_path = shot_scene.location(project, shot['key'])
            with patch.dict(live.X, {'PS': Mock(paths=Mock(return_value=paths))}):
                self.assertEqual(live.prepare_scene('project', shot['key'], False, {}, prepared=(board, shot))['actors'], 2)
                self.assertTrue(live.scene_ready(project, shot))
            scene = shot_scene.Scene(scene_path, *size)
            self.assertEqual({actor['id'] for actor in scene.data['actors']}, {'human', 'fox'})
            self.assertNotEqual(scene.data['actors'][1]['keys'][0]['x'], scene.data['actors'][1]['keys'][-1]['x'])
            self.assertTrue(live.sheet_current(board, shot))
            with patch.object(live, '_shot_of', return_value=(board, shot)):
                before = live.frame_png('project', shot['key'], 0, w=160)
                editor = live.face_state(project, shot['key'], 'fox')
                eye = next(name for name in editor['slots'] if name.startswith('eye_'))
                self.assertTrue(live.save_face('project', {'key': shot['key'], 'actor': 'fox', 'pose': editor['pose'],
                                                         'slots': {eye: {'state': 'wide', 'dx': 1, 'scale': 2}}})['ok'])
                after = live.frame_png('project', shot['key'], 0, w=160)
            self.assertNotEqual(Image.open(io.BytesIO(before)).tobytes(), Image.open(io.BytesIO(after)).tobytes())
            self.assertFalse(live.face_state(project, shot['key'], 'human')['slots'].get(eye, {}).get('state'))
            original_fox = cast['fox'][1]
            original_human = cast['human'][1]
            fox_rig = live.pup_state(project, shot['key'], actor='fox')
            joints = fox_rig['joints']
            joints['neck'] = [joints['neck'][0] + 3, joints['neck'][1]]
            with patch.object(live, '_shot_of', return_value=(board, shot)), patch.object(live, 'build', return_value={'ok': True}) as rebuild:
                self.assertTrue(live.calibrate_sheet('project', {'key': shot['key'], 'actor': 'fox', 'pose': original_fox['id'],
                                                                'joints': joints}, {})['ok'])
                rebuild.assert_called_once()
            revised = live.sheet_cast(board, shot)
            self.assertNotEqual(revised['fox'][1]['id'], original_fox['id'])
            self.assertEqual(revised['human'][1]['id'], original_human['id'])
            self.assertEqual(live.sheet_cast(board, {**shot, 'key': 'shot_02'})['fox'][1]['id'], original_fox['id'])
            self.assertFalse(live.sheet_current(board, shot))
            with patch.object(live, '_plate_src', return_value=(paths['plate'], 'background')), patch.object(live, 'C', return_value=False):
                self.assertTrue(live._build_sep(board, shot, {}, paths, rig_path, '', 'revised', {}, cast=revised)['ok'])
            self.assertEqual(live.face_state(project, shot['key'], 'fox')['slots'][eye]['state'], 'wide')
            folder = live.actor_folder(project, shot['key'], 'human')
            human = puppet.load(folder)
            animation = puppet.auto_anim(human, human['dir'], 2)
            script_path = Path(__file__).resolve().parents[1] / 'adobe' / 'ae' / 'trilomo_puppet.jsx'
            output = project / 'duik'
            output.mkdir()
            puppet._export_duik(human, animation, str(output), *size, script_path.read_text(encoding='utf-8'), '')
            select = (output / 'select_duik_limb.jsx').read_text(encoding='utf-8')
            setup = (output / 'build_duik_setup.jsx').read_text(encoding='utf-8')
            self.assertIn('["Carpus L", "Radius L", "Humerus L"]', select)
            self.assertIn('["Tarsus R", "Tibia R", "Femur R"]', select)
            self.assertIn('"rot_k": []', setup)
            self.assertIn('TrilomoDuik:', setup)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg not available')
    def test_grade_lut_changes_only_selected_hues_and_strength(self):
        ffmpeg = shutil.which('ffmpeg')
        with tempfile.TemporaryDirectory(prefix='grade test ') as directory:
            lut = brand_grade.ff_filter(directory, 100)
            original = bytes([208, 122, 64, 108, 108, 108, 30, 60, 210])
            command = [ffmpeg, '-v', 'error', '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', '3x1',
                       '-i', '-', '-vf', lut, '-frames:v', '1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']
            graded = subprocess.run(command, input=original, capture_output=True, check=True).stdout
            self.assertGreater(sum(abs(a - b) for a, b in zip(graded[:3], original[:3])), 5)
            self.assertTrue(np.allclose(list(graded[3:]), list(original[3:]), atol=1))
            self.assertEqual(native._post({'grade': 'trilomo', 'grade_strength': 0, 'vig': 1}, 'final', directory), [])
