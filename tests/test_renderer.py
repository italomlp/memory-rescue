import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'frontend'))
import renderer


class RendererPreferenceTest(unittest.TestCase):
    def test_defaults_to_auto_and_persists_valid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {'XDG_CONFIG_HOME': directory}
            self.assertEqual(renderer.load_renderer(env), 'auto')
            renderer.save_renderer('cairo', env)
            self.assertEqual(renderer.load_renderer(env), 'cairo')
            renderer.save_renderer('auto', env)
            self.assertEqual(renderer.load_renderer(env), 'auto')

    def test_invalid_or_corrupt_file_falls_back_to_auto(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {'XDG_CONFIG_HOME': directory}
            path = Path(directory) / 'memory-rescue' / 'renderer'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('vulkan\n', encoding='utf-8')
            self.assertEqual(renderer.load_renderer(env), 'auto')
            path.write_bytes(b'\xff\xfe')
            self.assertEqual(renderer.load_renderer(env), 'auto')

    def test_rejects_unsupported_value(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                renderer.save_renderer('vulkan', {'XDG_CONFIG_HOME': directory})

    def test_apply_renderer_sets_cairo_and_leaves_auto_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {'XDG_CONFIG_HOME': directory, 'GSK_RENDERER': 'gl'}
            renderer.apply_renderer(env)
            self.assertEqual(env['GSK_RENDERER'], 'gl')
            renderer.save_renderer('cairo', env)
            renderer.apply_renderer(env)
            self.assertEqual(env['GSK_RENDERER'], 'cairo')

    def test_cli_reads_and_updates_renderer_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, XDG_CONFIG_HOME=directory)
            read_default = subprocess.run(
                ['/usr/bin/python3', str(ROOT / 'frontend/cli.py'), 'renderer'],
                capture_output=True, text=True, env=env, check=True,
            )
            self.assertEqual(read_default.stdout.strip(), 'auto')
            write_cairo = subprocess.run(
                ['/usr/bin/python3', str(ROOT / 'frontend/cli.py'), 'renderer', 'cairo'],
                capture_output=True, text=True, env=env, check=True,
            )
            self.assertIn('cairo', write_cairo.stdout)
            read_cairo = subprocess.run(
                ['/usr/bin/python3', str(ROOT / 'frontend/cli.py'), 'renderer'],
                capture_output=True, text=True, env=env, check=True,
            )
            self.assertEqual(read_cairo.stdout.strip(), 'cairo')


if __name__ == '__main__':
    unittest.main()
