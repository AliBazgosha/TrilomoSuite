import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'core'))


class ScriptImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        home = cls.enterClassContext(tempfile.TemporaryDirectory(dir=ROOT))
        with patch.dict(os.environ, {'TRILOMO_CORE_HOME': home}):
            cls.engine = importlib.import_module('engine')
        cls.server = cls.engine.ThreadingHTTPServer(('127.0.0.1', 0), cls.engine.H)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.shutdown)

    def call(self, path, body=None):
        url = f'http://127.0.0.1:{self.server.server_port}/api/{path}'
        headers = {'Content-Type': 'application/json'}
        payload = json.dumps(body).encode() if body is not None else None
        with urlopen(Request(url, data=payload, headers=headers), timeout=5) as response:
            return json.load(response)

    def test_import_review_as_json_and_as_text(self):
        with patch.object(self.engine.WEB, 'gemini', side_effect=AssertionError('import must not send a model request')):
            structured = self.call('scripts/import', {'kind': 'review', 'script': 'You are there.',
                'reply': '```json\n{"result":{"score":85,"rules":[{"n":1,"score":9}],"rewritten":"A new script."}}\n```'})
            prose = self.call('scripts/import', {'kind': 'review', 'script': 'You are there.',
                'reply': 'The first line works. Move the reveal earlier.'})
        self.assertEqual(structured['result']['score'], 85)
        self.assertEqual(structured['result']['rules_missing'], [2, 3, 4, 5, 6, 7])
        self.assertEqual(prose['result']['raw_reply'], 'The first line works. Move the reveal earlier.')
        self.assertNotIn('score', prose['result'])
        self.assertIn(prose['id'], [record['id'] for record in self.call('scripts')])

    def test_revisions_preserve_original_and_have_local_voice_chunks(self):
        base = self.call('scripts/import', {'kind': 'write', 'reply': 'You arrived at midnight.'})
        sid = base['id']
        changed = self.call('scripts/import', {'kind': 'revision', 'id': sid,
            'reply': '{"rewritten":"You arrived before sunrise."}'})
        self.assertEqual(changed['id'], sid)
        self.assertEqual(changed['result']['script'], 'You arrived before sunrise.')
        self.assertTrue(changed['result']['vox'])
        restored = self.call('write/version', {'id': sid, 'v': 0})
        self.assertEqual(restored['result']['script'], 'You arrived at midnight.')
        self.assertEqual(len(restored['result']['versions']), 2)

    def test_manual_import_preserves_structured_multiline_fields(self):
        reply = '{"title_options":["A title"],"script":"First paragraph.\n\nSecond paragraph.",' \
                '"beats":[{"line":"First paragraph.","caption":"First"}],"description":"Two lines.\nSources:",' \
                '"self_check":[{"k":1,"ok":true}],"planned_done":[8]}'
        record = self.call('scripts/import', {'kind': 'write', 'reply': 'Answer:\n```json\n' + reply + '\n```'})
        result = record['result']
        self.assertEqual(result['script'], 'First paragraph.\n\nSecond paragraph.')
        self.assertEqual(result['beats'][0]['caption'], 'First')
        self.assertEqual(result['description'], 'Two lines.\nSources:')
        self.assertTrue(result['self_check'][0]['ok'])
        self.assertEqual(result['planned_done'], [8])
        self.assertNotIn('raw_reply', result)

    def test_gap_review_uses_the_normal_review_response(self):
        raw = '{"score":87,"rewritten":"New opening.\n\nNew close.","rules":[{"n":1,"score":9}]}'
        gap = Mock()
        gap.model_for.return_value = 'test-model'
        gap.effort_for.return_value = ''
        gap.ask.return_value = {'name': 'Test model', 'text': raw, 'data': {'raw_reply': raw}}
        with patch.object(self.engine.WEB, 'gap', gap), \
             patch.object(self.engine.WEB, '_gemini_only', side_effect=AssertionError('unexpected Gemini fallback')):
            record = self.call('script/review', {'script': 'Original version.', 'opts': {'gap': 'test-model'}})
        self.assertEqual(record['result']['score'], 87)
        self.assertEqual(record['result']['rules'][0]['score'], 9)
        self.assertEqual(record['result']['rewritten'], 'New opening.\n\nNew close.')
        self.assertNotIn('raw_reply', record['result'])
        self.assertEqual(gap.ask.call_count, 1)

    def test_three_depths_reach_storyboard_model_and_old_board_flow_prompts(self):
        script = 'An explorer stops behind the gate.'
        draft = {'shots': [{'n': 1, 'line': script, 'uses_character': True,
                            'image_prompt': 'An explorer stops behind the old gate.', 'distance': 'MS', 'angle': 'eye'}]}
        with patch.object(self.engine.WEB, 'gemini', return_value=json.loads(json.dumps(draft))) as model:
            self.engine.WEB.storyboard(script, 'Short film', {'format': 'short'})
        self.assertIn('Plan three registered planes in every shot', model.call_args.args[0][0]['text'])

        saved = self.engine.save_script('storyboard', 'Older production', script, {},
                                        {**draft, 'production': {'version': 1}})
        items = [{'n': 1, 'label': '01', 'prompt': 'old image prompt'}]
        upgraded = self.engine.sb_upgrade(items, saved)[0]
        legacy = self.engine.sb_upgrade(items, saved, depth_planes=False)[0]
        self.assertIn('three distinct depth planes', upgraded['prompt'])
        self.assertNotIn('three distinct depth planes', legacy['prompt'])
        self.assertEqual(upgraded['role'], 'plate')

    def test_saved_raw_replies_are_recovered_in_place(self):
        draft = '{"title_options":["Recovered"],"script":"First.\n\nSecond.","beats":[{"line":"First."}]}'
        review = '{"score":91,"rewritten":"Better.\n\nEnding.","rules":[{"n":1,"score":9}]}'
        draft_id = self.engine.save_script('write', '', '', {}, {'script': '', 'raw_reply': draft, 'fmt': 'short'})
        review_id = self.engine.save_script('review', 'Original', 'Original version.', {}, {'raw_reply': review, 'word_count': 2})
        raw_id = self.engine.save_script('review', 'Advice', 'Original version.', {}, {'raw_reply': 'Try a different ending.'})
        with patch.object(self.engine.WEB, 'gemini', side_effect=AssertionError('history must stay local')):
            saved = {record['id']: record for record in self.call('scripts')}
            self.assertEqual(saved, {record['id']: record for record in self.call('scripts')})
        self.assertEqual(saved[draft_id]['title'], 'Recovered')
        self.assertEqual(saved[draft_id]['input'], 'First.\n\nSecond.')
        self.assertTrue(saved[draft_id]['result']['vox'])
        self.assertEqual(saved[review_id]['result']['score'], 91)
        self.assertEqual(saved[review_id]['result']['original_reply'], review)
        self.assertNotIn('raw_reply', saved[review_id]['result'])
        self.assertEqual(saved[raw_id]['result']['raw_reply'], 'Try a different ending.')

    def test_imports_each_script_result_type(self):
        cases = {'ideas': ('ideas', '[{"title":"New idea"}]'), 'storyboard': ('shots', '{"shots":[{"line":"You wake up.","seconds":3}]}'),
                 'shorts': ('shorts', '{"shorts":[{"title":"A short","script":"You wake up."}]}'),
                 'match': ('beats', '{"beats":[{"line":"You wake up.","meme":"surprised"}]}'),
                 'jokes': ('jokes', '{"jokes":[{"setup":"You wake up.","punchline":"Bad choice."}]}'),
                 'story': ('proposals', '{"proposals":[{"text":"Lumo hides the coin."}]}')}
        for kind, (field, reply) in cases.items():
            with self.subTest(kind=kind):
                record = self.call('scripts/import', {'kind': kind, 'reply': reply, 'script': 'You wake up.'})
                self.assertTrue(record['result'][field])
                self.assertNotIn('raw_reply', record['result'])

    def test_chat_cleanup_requires_a_durable_local_result(self):
        saved, unsaved = 'a' * 32, 'b' * 32
        result = {'kind': 'review', 'result': {'raw_reply': 'Move the reveal earlier.'}}
        self.engine.store_gap_delivery([saved], result)
        handler = self.engine.GAP.web
        with patch.object(handler, 'confirm_delivery', return_value={'deleted': 1, 'kept': 0}) as cleanup:
            response = self.call('gap/received', {'receipts': [unsaved, saved, saved]})
        self.assertTrue(response['ok'])
        cleanup.assert_called_once_with([saved])
        connection = self.engine.db()
        try:
            row = connection.execute('SELECT result FROM gap_deliveries WHERE receipt=?', (saved,)).fetchone()
        finally:
            connection.close()
        self.assertEqual(json.loads(row[0]), result)
