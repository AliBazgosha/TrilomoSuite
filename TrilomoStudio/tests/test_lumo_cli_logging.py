import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


APP = Path(__file__).resolve().parents[1] / 'lumo' / 'lumo_app.py'
RUN = r'''
import runpy
import sys
import types

app, out, mode = sys.argv[1:]
assert sys.stdout.encoding == 'cp1252', sys.stdout.encoding

def render(_audio, folder, *, log, progress, **_options):
    progress(0.5)
    if mode == 'render-error':
        raise RuntimeError('real render error')
    log(f'done: 1 frames -> {folder}')
    progress(1)

if mode == 'broken-console':
    class BrokenConsole:
        def write(self, _message):
            raise BrokenPipeError('closed pipe')

        def flush(self):
            pass

    sys.stdout = BrokenConsole()

sys.modules['mascot_lipsync'] = types.SimpleNamespace(pipeline=types.SimpleNamespace(run=render))
sys.argv = [app, '--audio', 'test.wav', '--out', out, '--ae2']
runpy.run_path(app, run_name='__main__')
'''


class LumoCliLoggingTests(unittest.TestCase):
    def run_panel(self, mode, output):
        return subprocess.run(
            [sys.executable, '-c', RUN, str(APP), str(output), mode],
            env=dict(os.environ, PYTHONIOENCODING='cp1252'),
            capture_output=True, encoding='utf-8', errors='replace', timeout=15,
        )

    def test_persian_output_path_reaches_panel_done_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            for mode in ('normal', 'broken-console'):
                with self.subTest(mode=mode):
                    output = Path(temporary) / mode / '\u0645\u0647\u0646\u062f\u0633'
                    result = self.run_panel(mode, output)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(str(output), (output / 'log.txt').read_text(encoding='utf-8'))
                    self.assertEqual((output / 'status.txt').read_text(encoding='utf-8').split('|')[1:], ['100.0', 'done'])
                    self.assertEqual((output / 'done.txt').read_text(encoding='utf-8'), 'ok')
                    self.assertFalse((output / 'error.txt').exists())
                    if mode == 'normal':
                        self.assertIn(str(output), result.stdout)

    def test_real_render_error_has_no_done_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            result = self.run_panel('render-error', output)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((output / 'done.txt').exists())
            self.assertIn('real render error', (output / 'error.txt').read_text(encoding='utf-8'))
