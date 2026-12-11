import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'core'))

import gapgpt
import gapweb
import skill
import websearch


class GapRoutingIntegrityTests(unittest.TestCase):
    def test_main_chrome_uses_approved_debug_endpoint_without_launching_a_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            web = gapweb.GapWeb(MagicMock(), {'gap_ui_only': True}, directory, log=lambda *_: None)
            port_file = Path(directory, 'DevToolsActivePort')
            with patch.object(gapweb, 'main_chrome_dirs', return_value=[directory]), patch.object(gapweb.subprocess, 'Popen') as launch:
                with self.assertRaisesRegex(gapgpt.GapError, 'GAP_CHROME_PERMISSION'):
                    web._launch(True)
                for route in ('/devtools/browser', '/devtools/browser/abcd-1234'):
                    port_file.write_text(f'54444\n{route}\n', encoding='ascii')
                    self.assertEqual(web._main_endpoint(), f'ws://127.0.0.1:54444{route}')
                    self.assertTrue(web._launch(True))
                port_file.write_text('54444\n//other-host/devtools/browser', encoding='ascii')
                with self.assertRaisesRegex(gapgpt.GapError, 'GAP_CHROME_PERMISSION'):
                    web._main_endpoint()
            launch.assert_not_called()

    def test_ui_request_uses_browser_login_without_token_access_or_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            gap = gapgpt.GapGPT({'gap_ui_only': True}, directory, log=lambda *_: None)
            gap.web = MagicMock()
            gap.web.run.return_value = 'auth'
            gap.access_token = MagicMock(side_effect=AssertionError('UI must use the in-browser session'))
            outcome, _ = gap._one_auth('request', gap.model('gemini-4-carbon'), 1000, 'ui')
            self.assertEqual(outcome, 'auth')
            gap.web.run.assert_called_once()
            gap.access_token.assert_not_called()

    def test_disconnected_chrome_reports_permission_before_legacy_cooldown(self):
        with tempfile.TemporaryDirectory() as directory:
            gap = gapgpt.GapGPT({'gap_ui_only': True}, directory, log=lambda *_: None)
            gap.web = gapweb.GapWeb(gap, gap.cfg, directory, log=lambda *_: None)
            gap._put(cool_until=time.time() + 600, last_err='GAP_NET: ui: GAP_NET CHROME_NO_DEBUG_PORT')
            with patch.object(gapweb, 'main_chrome_dirs', return_value=[]):
                with self.assertRaisesRegex(gapgpt.GapError, 'GAP_CHROME_PERMISSION'):
                    gap._ask1('request', 'gemini-4-carbon')
            self.assertEqual(gap._state()['last_err'], 'GAP_NET: ui: GAP_NET CHROME_NO_DEBUG_PORT')

    def test_network_cooldown_keeps_original_error_and_reset_preserves_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            gap = gapgpt.GapGPT({}, directory, log=lambda *_: None)
            for _ in range(3):
                gap._fail(gapgpt.GapNet('GAP_TIMEOUT', 'deadline'), 'ui')
            with self.assertRaisesRegex(gapgpt.GapError, 'GAP_COOL.*GAP_TIMEOUT'):
                gap._ask1('request', 'gemini-4-carbon')
            gap._put(blocked_until=time.time() + 3600)
            gap.reset_network_pause()
            self.assertFalse(gap.status()['cool'])
            self.assertTrue(gap.blocked())

    def test_large_writer_request_sends_a_compact_inline_brief_with_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            web = websearch.Web({}, directory)
            gap = MagicMock()
            gap.model_for.return_value = 'test-model'
            gap.effort_for.return_value = ''
            gap.name_of.return_value = 'Test model'
            pack = skill.prompt_pack({'phase': 'P2b', 'lore': [
                {'kind': 'planned', 'id': 42, 'phase': 'P2b', 'text': 'Return the blue shell.'}
            ]})
            quote = 'Trilobite fossils were recovered from Devonian sediment.'
            evidence = ('\n\n'.join(f'[{source}] Article {source}\n' + 'Unrelated material from elsewhere. ' * 230 + quote
                                    for source in ('S1', 'S2', 'S3', 'S4')))
            task = 'TOPIC / TITLE: Trilobite fossils\nCREATOR NOTES: <<<راوی آرام باشد.>>>\nSOURCES:\n'
            schema = 'Return ONLY JSON: {"script":"...","claims":[]}'
            original = '<<<SKILL\n' + pack + '\nSKILL>>>\n' + task + evidence + '\n\n' + schema
            observed = {}

            def answer(text, model, **kwargs):
                self.assertIsNone(kwargs['attachment_paths'])
                observed['text'] = text
                return {'name': 'Test model', 'data': {'script': 'answer'}, 'via': 'ui', '_ui_receipt': 'a' * 32}

            gap.ask.side_effect = answer
            web.gap = gap
            websearch.used_begin()
            try:
                with websearch.task_scope('script'):
                    result = web.gemini([{'text': original}])
                self.assertEqual(websearch.gap_receipts_take(), ['a' * 32])
                self.assertEqual(websearch.gap_receipts_take(), [])
            finally:
                websearch.used_take()
                websearch.gap_receipts_take()
            self.assertEqual(result, {'script': 'answer'})
            compact = observed['text']
            self.assertGreater(len(original.encode('utf-8')), 90_000)
            self.assertLess(len(compact.encode('utf-8')), websearch.GAP_INLINE_BYTES)
            self.assertIn('P2b · Empty frame', compact)
            self.assertIn('[id 42] Return the blue shell.', compact)
            self.assertIn('CREATOR NOTES: <<<راوی آرام باشد.>>>', compact)
            self.assertIn('one sourced fact per rung', compact)
            self.assertEqual(compact.count(quote), 4)
            self.assertTrue(compact.endswith(schema))

    def test_oversized_custom_input_is_not_silently_truncated_or_uploaded(self):
        with tempfile.TemporaryDirectory() as directory:
            web = websearch.Web({}, directory)
            web.gap = MagicMock()
            web.gap.model_for.return_value = 'test-model'
            web.gap.effort_for.return_value = ''
            original = 'م' * 8001
            with websearch.task_scope('script'), websearch.gap_scope('test-model'):
                with self.assertRaisesRegex(RuntimeError, 'GAP_TOO_LONG'):
                    web.gemini([{'text': original}])
            web.gap.ask.assert_not_called()

    def test_browser_frames_are_bound_to_page_socket_and_request(self):
        web = gapweb.GapWeb(MagicMock(), {}, tempfile.gettempdir(), log=lambda *_: None)
        page, other_page, socket, other_socket = object(), object(), object(), object()
        action = {'text': 'my request', 'bot_name': 'BOT', 'mode': 'chosen', 'mode_extra': {}}
        collector = gapgpt.Collector()
        web._sinks[page] = {'coll': collector, 'rid': '', 'ws': None, 'text': action['text'], 'action': action,
                            'sending': False, 'attachments': 0}
        message = {'event': 'new_message', 'rid': 'mine', 'data': {'action': action}}
        web._on_sent(json.dumps(message), page, socket)
        self.assertFalse(web._sinks[page]['rid'])
        web._sinks[page]['sending'] = True
        web._on_sent(json.dumps(message), other_page, other_socket)
        self.assertFalse(web._sinks[page]['rid'])
        web._on_sent(json.dumps(message), page, socket)
        ack = {'event': 'ack_new_message', 'rid': 'other', 'data': {}}
        web._on_recv(json.dumps(ack), page, socket)
        web._on_recv(json.dumps({**ack, 'rid': 'mine'}), other_page, socket)
        web._on_recv(json.dumps({**ack, 'rid': 'mine'}), page, other_socket)
        self.assertFalse(collector.acked)
        web._on_recv(json.dumps({'event': 'ack_new_message', 'data': {}}), page, socket)
        self.assertTrue(collector.acked)

    def test_incomplete_text_does_not_count_as_success(self):
        with tempfile.TemporaryDirectory() as directory:
            gap = gapgpt.GapGPT({'gap_ui_only': False, 'gap_gap_s': 0}, directory, log=lambda *_: None)
            gap._space = lambda: None
            gap._transports = lambda: ['ws']
            gap._fail = lambda *_: None
            collector = gapgpt.Collector()
            collector.acked = True
            collector.blocks['text'] = 'partial ' * 100
            collector.order.append('text')
            gap._one_auth = lambda *args, **kwargs: ('deadline', collector)
            with self.assertRaises(gapgpt.GapError):
                gap._ask1('request', 'gemini-4-carbon')

    def test_completed_prose_can_be_delivered_as_the_script_result(self):
        with tempfile.TemporaryDirectory() as directory:
            gap = gapgpt.GapGPT({'gap_ui_only': True, 'gap_gap_s': 0}, directory, log=lambda *_: None)
            gap.web = MagicMock()
            gap._space = lambda: None
            collector = gapgpt.Collector(require_final_text=True)
            collector.acked = True
            collector.snapshot({'status': 'completed', 'response': [{'type': 'text', 'content': 'Move the reveal earlier.'}]})
            collector.ui_receipt = 'receipt'
            collector.ui_route_unverified = True
            gap._one_auth = MagicMock(return_value=('done', collector))
            answer = gap.ask('review it', 'gemini-4-carbon', json_mode=True, keep_raw=True)
            self.assertEqual(answer['data'], {'raw_reply': 'Move the reveal earlier.'})
            self.assertEqual(answer['_ui_receipt'], 'receipt')
            self.assertTrue(answer['route_unverified'])

    def test_selected_provider_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            web = websearch.Web({'nim_fallback': True}, directory)
            gap = MagicMock()
            gap.model_for.return_value = 'test-model'
            gap.model.return_value = {'id': 'test-model'}
            gap.ask.side_effect = RuntimeError('offline')
            gap.effort_for.return_value = ''
            web.gap = gap
            web._gemini_only = MagicMock(side_effect=RuntimeError('gemini offline'))
            web.nim = MagicMock(return_value={'provider': 'nvidia'})
            web.key = MagicMock(return_value='key')
            with websearch.task_scope('script'), websearch.gap_scope('test-model'):
                with self.assertRaisesRegex(RuntimeError, 'GAPGPT_ONLY_FAILED'):
                    web.gemini([{'text': 'request'}])
            web._gemini_only.assert_not_called()
            with websearch.task_scope('script'), websearch.gap_scope('off'):
                with self.assertRaisesRegex(RuntimeError, 'gemini offline'):
                    web.gemini([{'text': 'request'}])
            web.nim.assert_not_called()


class BrowserRequestTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.web = gapweb.GapWeb(MagicMock(), {}, tempfile.gettempdir(), log=lambda *_: None)

    async def test_specific_gemini_variant_is_verified_after_catalog_navigation(self):
        page, picker, menu, route, catalog = (MagicMock() for _ in range(5))
        click = AsyncMock()
        picker.wait_for, picker.click = AsyncMock(), AsyncMock()
        picker.evaluate = AsyncMock(side_effect=['Gemini', 'Gemini'])
        menu.is_visible = AsyncMock(side_effect=[False, False])
        menu.wait_for, catalog.wait_for = AsyncMock(), AsyncMock()
        route.is_visible = AsyncMock(return_value=True)
        route.inner_text = AsyncMock(side_effect=['Neon\nexpand_more', 'Carbon\nexpand_more'])
        page.get_by_role.side_effect = lambda role, **_options: {
            'combobox': MagicMock(first=picker), 'button': MagicMock(first=route),
            'navigation': MagicMock(first=catalog), 'img': MagicMock(),
        }[role]
        menu.get_by_role.return_value.filter.return_value.first.is_visible = AsyncMock(return_value=False)
        menu.get_by_role.return_value.first.is_visible = AsyncMock(return_value=False)
        menu.get_by_text.return_value.first.click = AsyncMock()
        card = MagicMock()
        page.locator.side_effect = lambda selector: MagicMock(first=menu) if 'listbox' in selector else card
        card.filter.return_value.first.get_by_role.return_value.click = click
        await self.web._choose_ui_model(page, 'Gemini 4 Carbon', {'bot_name': 'A-GEMINI', 'mode': 'carbon'}, time.time() + 4)
        click.assert_awaited_once()
        self.assertEqual(route.inner_text.await_count, 2)
        self.assertEqual(catalog.wait_for.await_args.kwargs['state'], 'hidden')

    async def test_menu_without_slider_is_dismissed_before_writing(self):
        page, control, slider = MagicMock(), MagicMock(), MagicMock()
        page.get_by_role.side_effect = lambda role, **_options: MagicMock(first=control if role == 'button' else slider)
        page.keyboard.press = AsyncMock()
        control.is_visible, control.click = AsyncMock(return_value=True), AsyncMock()
        control.get_attribute = AsyncMock(side_effect=['false', 'true', 'false'])
        slider.is_visible = AsyncMock(return_value=False)
        slider.wait_for = AsyncMock(side_effect=TimeoutError)
        self.assertFalse(await self.web._set_ui_effort(page, 'high', time.time() + 4))
        control.click.assert_awaited_once()
        page.keyboard.press.assert_awaited_once_with('Escape')

    async def test_visible_filenames_do_not_confirm_upload(self):
        page, surface = MagicMock(), MagicMock()
        surface.get_by_text.return_value.first.is_visible = AsyncMock(return_value=True)
        surface.locator.return_value.all = AsyncMock(return_value=[])
        batch = gapweb._UploadBatch(page)
        handlers = dict(call.args for call in page.on.call_args_list)
        first = MagicMock(method='POST', url='https://example.test/files', headers={'content-type': 'multipart/form-data'})
        second = MagicMock(method='PUT', url='https://storage.example.test/data', headers={'content-type': 'application/octet-stream'})
        for request in (first, second):
            handlers['request'](request)
        handlers['response'](MagicMock(request=first, status=200))
        handlers['requestfinished'](first)
        upload = asyncio.create_task(self.web._wait_upload(surface, batch, ['a.md', 'b.pdf'], time.time() + 4))
        await asyncio.sleep(0.55)
        self.assertFalse(upload.done())
        handlers['response'](MagicMock(request=second, status=200))
        self.assertFalse(batch.ready)
        handlers['requestfinished'](second)
        await upload

    async def test_recreated_editor_must_retain_the_full_draft(self):
        box, send = MagicMock(), MagicMock()
        value = 'درخواست کامل\n\nSkill context\nMore details'
        box.fill = AsyncMock()
        box.evaluate = AsyncMock(side_effect=[{'text': value[:12]},
                                              {'text': value, 'rendered': value.replace('\n\n', '\n\n\n')},
                                              {'text': value + '\n'}])
        send.is_visible = AsyncMock(return_value=True)
        send.is_enabled = AsyncMock(return_value=True)
        await self.web._prepare_send(box, send, value, time.time() + 4)
        box.fill.assert_awaited_once_with(value, timeout=2000)
        self.assertEqual(box.evaluate.await_count, 3)

    def test_only_browser_line_break_artifacts_are_ignored(self):
        original = 'تمام متن\n\nExtra context'
        self.assertTrue(gapweb._same_draft(original.replace('\n', '\r\n'), original))
        for changed in ('تمام متن\nExtra context', 'تمام\n متن\n\nExtra context', original + 'X', original[:-1] + 'xy'):
            with self.subTest(changed=changed):
                self.assertFalse(gapweb._same_draft(changed, original))

    def test_only_observed_blank_line_rendering_can_match_the_sent_message(self):
        original = '\n\n'.join('Section %d' % line for line in range(13))
        rendered = original.replace('\n\n', '\n\n\n')
        observed = gapweb._rendered_draft(rendered, original)
        self.assertEqual(observed, rendered)
        self.assertIsNone(gapweb._rendered_draft(rendered.replace('Section 2', 'Changed 2'), original))
        self.assertIsNone(gapweb._rendered_draft(original.replace('\n\n', '\n'), original))
        page, socket = object(), object()
        action = {'text': original, 'bot_name': 'A-GEMINI', 'mode': 'carbon'}
        sink = {'coll': gapgpt.Collector(), 'rid': '', 'ws': None, 'text': original, 'rendered_text': observed,
                'action': action, 'sending': True, 'attachments': 0}
        self.web._sinks[page] = sink
        different = {'event': 'new_message', 'rid': 'elsewhere', 'data': {'action': {**action, 'text': rendered[:-1]}}}
        self.web._on_sent(json.dumps(different), page, socket)
        self.assertFalse(sink['rid'])
        sent = {'event': 'new_message', 'rid': 'mine', 'data': {'action': {**action, 'text': rendered}}}
        self.web._on_sent(json.dumps(sent), page, socket)
        self.assertEqual(sink['rid'], 'mine')

    async def test_ack_and_streamed_text_do_not_finish_the_request(self):
        page, coll = MagicMock(), gapgpt.Collector()
        page.is_closed.return_value = False
        reply = asyncio.create_task(self.web._wait_ui_reply(page, coll, time.time() + 3))
        coll.feed({'event': 'ack_new_message', 'data': {'message': {'token': 'my-message'}}})
        coll.feed({'event': 'text_response_chunk', 'data': {'mtoken': 'my-message', 'text': 'partial'}})
        await asyncio.sleep(0.3)
        self.assertFalse(reply.done())
        coll.feed({'event': 'new_message', 'data': {'message': {'token': 'my-message', 'status': 'completed',
                   'response': [{'type': 'text', 'content': 'complete answer'}]}}})
        self.assertEqual(await reply, 'done')
        self.assertEqual(coll.text(), 'complete answer')

    async def test_completed_thinking_and_partial_answer_do_not_finish_the_request(self):
        page, coll = MagicMock(), gapgpt.Collector(require_final_text=True)
        page.is_closed.return_value = False
        reply = asyncio.create_task(self.web._wait_ui_reply(page, coll, time.time() + 3))
        coll.feed({'event': 'ack_new_message', 'data': {}})
        coll.feed({'event': 'text_response_chunk', 'data': {'text': 'partial answer'}})
        coll.feed({'event': 'new_message', 'data': {'message': {'status': 'completed', 'response': [
            {'type': 'thinking', 'content': 'still working'},
            {'type': 'text', 'content': '<think>still working</think>'}]}}})
        await asyncio.sleep(0.3)
        self.assertFalse(reply.done())
        coll.feed({'event': 'new_message', 'data': {'message': {'status': 'completed', 'response': [
            {'type': 'thinking', 'content': 'finished thinking'}, {'type': 'text', 'content': 'final answer'}]}}})
        self.assertEqual(await reply, 'done')
        self.assertEqual(coll.text(), 'final answer')

    async def test_model_validation_waits_for_the_final_answer(self):
        for actual_model in (' A-Gemini ', 'OTHER'):
            with self.subTest(actual_model=actual_model):
                page, socket = MagicMock(), object()
                page.is_closed.return_value = False
                action = {'text': 'request', 'bot_name': 'A-GEMINI', 'mode': 'carbon', 'mode_extra': {'thinking_effort': 'high'}}
                coll = gapgpt.Collector(require_final_text=True)
                self.web._sinks[page] = {'coll': coll, 'rid': '', 'ws': None, 'text': action['text'],
                                        'action': action, 'sending': True, 'attachments': 0}
                sent = {'event': 'new_message', 'rid': 'mine', 'data': {'action': {
                    **action, 'bot_name': actual_model, 'mode': '', 'mode_extra': {'model_mode': 'carbon'},
                    'thinking_effort': 'High'}}}
                self.web._on_sent(json.dumps(sent), page, socket)
                coll.feed({'event': 'ack_new_message', 'data': {}})
                coll.feed({'event': 'new_message', 'data': {'message': {'status': 'completed', 'response': [
                    {'type': 'thinking', 'content': 'still working'}]}}})
                reply = asyncio.create_task(self.web._wait_ui_reply(page, coll, time.time() + 3))
                await asyncio.sleep(0.3)
                self.assertFalse(reply.done())
                coll.feed({'event': 'new_message', 'data': {'message': {'status': 'completed', 'response': [
                    {'type': 'text', 'content': 'final answer'}]}}})
                self.assertEqual(await reply, 'done')
                self.assertEqual(coll.ui_route_unverified, actual_model == 'OTHER')

    async def test_slow_reply_with_site_routing_labels(self):
        cases = [('thinking', '', '', True), ('thinking', 'carbon', '', False),
                 ('thinking', '', 'Gemini 4 Carbon', False), ('neon', '', '', True),
                 ('thinking', '', 'Gemini 4 Neon', True)]
        for wire_mode, extra_mode, served, result in cases:
            with self.subTest(wire_mode=wire_mode, extra_mode=extra_mode, served=served):
                page, socket = MagicMock(), object()
                page.is_closed.return_value = False
                coll = gapgpt.Collector(require_final_text=True)
                action = {'text': 'request', 'bot_name': 'A-GEMINI', 'mode': 'carbon'}
                self.web._sinks[page] = {'coll': coll, 'rid': '', 'ws': None, 'text': action['text'],
                                        'action': action, 'sending': True, 'attachments': 0}
                sent = {'event': 'new_message', 'rid': 'mine', 'data': {'action': {
                    **action, 'mode': wire_mode, 'mode_extra': {'model_mode': extra_mode}}}}
                self.web._on_sent(json.dumps(sent), page, socket)
                coll.feed({'event': 'ack_new_message', 'data': {}})
                started = time.time()
                with patch.object(gapweb, 'time') as clock:
                    clock.time.return_value = started
                    reply = asyncio.create_task(self.web._wait_ui_reply(page, coll, started + 600))
                    await asyncio.sleep(0)
                    clock.time.return_value = started + 420
                    self.assertFalse(reply.done())
                    coll.feed({'event': 'new_message', 'data': {'message': {'status': 'completed',
                               'model_name': served, 'response': [{'type': 'text', 'content': 'final answer'}]}}})
                    self.assertEqual(await reply, 'done')
                    self.assertEqual(coll.text(), 'final answer')
                    self.assertEqual(coll.ui_route_unverified, result)

    async def test_background_tab_does_not_use_foreground_path(self):
        browser = MagicMock()
        self.web._br = browser
        self.web.real_chrome = True
        context, session, owned, existing = MagicMock(), MagicMock(), MagicMock(), MagicMock()
        existing.url = 'https://gapgpt.ir/'
        existing.is_closed.return_value = False
        owned.is_closed.return_value = False
        context.pages = [existing]
        context.new_page = AsyncMock(side_effect=AssertionError('a foreground tab would interrupt the user'))
        browser.new_browser_cdp_session = AsyncMock(return_value=session)
        session.detach = AsyncMock()
        owned.goto = AsyncMock()

        async def create(method, params):
            self.assertEqual(method, 'Target.createTarget')
            self.assertTrue(params['background'])
            self.assertNotIn('newWindow', params)
            owned.url = params['url']
            context.pages.append(owned)
            return {'targetId': 'owned'}

        session.send = AsyncMock(side_effect=create)
        page = await self.web._gap_page(context, fresh=True, background=True)
        self.assertIs(page, owned)
        owned.goto.assert_awaited_once()
        session.detach.assert_awaited_once()
        context.new_page.assert_not_awaited()

    async def test_reading_the_final_answer_does_not_close_the_tab(self):
        page, surface, coll = MagicMock(), MagicMock(), gapgpt.Collector()
        page.close = AsyncMock()
        self.web._choose_ui_model = AsyncMock()
        page.locator.return_value.filter.return_value = surface
        surface.get_by_role.return_value.wait_for = AsyncMock()
        surface.get_by_role.return_value.evaluate = AsyncMock(return_value={'text': 'Complete request\n'})
        surface.locator.return_value.click = AsyncMock()
        self.web._ctx = AsyncMock()
        self.web._gap_page = AsyncMock(return_value=page)
        self.web._wait_main_login = AsyncMock()
        self.web._prepare_send = AsyncMock()
        self.web._wait_ui_reply = AsyncMock(return_value='done')
        self.web._delete_delivered_chat = AsyncMock(return_value=True)
        payload = {'_ui_model_name': 'Test', 'data': {'action': {'text': 'Complete request'}}}
        self.assertEqual(await self.web._run_ui1(payload, coll, time.time() + 3), 'done')
        surface.locator.return_value.click.assert_awaited_once()
        page.close.assert_not_awaited()
        self.web._delete_delivered_chat.assert_not_awaited()
        await self.web._close_delivered(['unknown receipt'])
        page.close.assert_not_awaited()
        result = await self.web._close_delivered([coll.ui_receipt, coll.ui_receipt])
        self.assertEqual(result, {'deleted': 1, 'kept': 0})
        self.web._delete_delivered_chat.assert_awaited_once()
        page.close.assert_awaited_once()

    async def test_cleanup_refuses_a_different_chat_or_additional_message(self):
        page = MagicMock()
        page.close = AsyncMock()
        page.is_closed.return_value = False
        page.url = gapgpt.BASE + '/chat/another-thread'
        receipt = self.web._await_delivery(page, 'trilomo-thread', True)
        self.assertEqual(await self.web._close_delivered([receipt]), {'deleted': 0, 'kept': 1})
        page.locator.assert_not_called()
        page.url = gapgpt.BASE + '/chat/trilomo-thread'
        self.web._on_sent(json.dumps({'event': 'new_message', 'data': {}}), page, object())
        self.assertEqual(await self.web._close_delivered([receipt]), {'deleted': 0, 'kept': 1})
        page.locator.assert_not_called()
        page.close.assert_not_awaited()

    async def test_input_failure_leaves_the_tab_open(self):
        page, surface, coll = MagicMock(), MagicMock(), gapgpt.Collector()
        page.close = AsyncMock()
        self.web._choose_ui_model = AsyncMock()
        page.locator.return_value.filter.return_value = surface
        surface.get_by_role.return_value.wait_for = AsyncMock()
        surface.get_by_role.return_value.evaluate = AsyncMock(return_value={'text': 'Truncated'})
        surface.locator.return_value.click = AsyncMock()
        self.web._ctx = AsyncMock()
        self.web._gap_page = AsyncMock(return_value=page)
        self.web._wait_main_login = AsyncMock()
        self.web._prepare_send = AsyncMock()
        payload = {'_ui_model_name': 'Test', 'data': {'action': {'text': 'Complete request'}}}
        with self.assertRaisesRegex(gapgpt.GapError, 'GAP_INPUT_MISMATCH'):
            await self.web._run_ui1(payload, coll, time.time() + 3)
        surface.locator.return_value.click.assert_not_awaited()
        page.close.assert_not_awaited()
        self.assertIsNone(coll.ui_receipt)

    async def test_unconfirmed_submission_differs_from_incomplete_reply(self):
        page, coll = MagicMock(), gapgpt.Collector()
        page.is_closed.return_value = False
        with self.assertRaisesRegex(gapgpt.GapError, 'GAP_SEND_UNCONFIRMED'):
            await self.web._wait_ui_reply(page, coll, time.time() - 1)
        coll.feed({'event': 'ack_new_message', 'data': {}})
        with self.assertRaisesRegex(gapgpt.GapError, 'GAP_REPLY_TIMEOUT'):
            await self.web._wait_ui_reply(page, coll, time.time() - 1)


if __name__ == '__main__':
    unittest.main()
