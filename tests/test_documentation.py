import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class DocumentationLinksTest(unittest.TestCase):
    def test_readme_local_links_exist_and_are_packaged(self):
        text = (ROOT / 'README.md').read_text()
        for target in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)', text):
            if '://' in target or target.startswith('#'):
                continue
            path = ROOT / target.split('#', 1)[0]
            self.assertTrue(path.is_file(), target)
            self.assertTrue(target.startswith('docs/') or target == 'CHANGELOG.md', target)

    def test_readme_local_images_exist_in_repository_only(self):
        text = (ROOT / 'README.md').read_text()
        images = [t for t in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', text) if '://' not in t]
        self.assertTrue(images, 'Expected README screenshots under docs/images/')
        for target in images:
            path = ROOT / target.split('#', 1)[0]
            self.assertTrue(path.is_file(), target)
            self.assertTrue(target.startswith('docs/images/'), target)

    def test_original_readme_commands_are_retained(self):
        # These are the primary recovery and package-removal entry points.
        all_docs = '\n'.join(path.read_text() for path in (ROOT / 'docs').glob('*.md'))
        for command in ('memory-rescue show', 'memory-rescue status',
                        'memory-rescue uninstall', 'apt purge memory-rescue'):
            with self.subTest(command=command):
                self.assertIn(command, all_docs)
