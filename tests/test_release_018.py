import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'frontend'))

class Release018Test(unittest.TestCase):
 def test_version_matches_debian_metadata(self):
  from app_metadata import version
  import subprocess
  expected=subprocess.check_output(['/usr/bin/python3',str(ROOT/'scripts/release-metadata.py')],text=True).strip()
  self.assertEqual(version(),expected)
 def test_architecture_release_assets(self):
  workflow=(ROOT/'.github/workflows/release.yml').read_text()
  for text in ('ubuntu-24.04-arm','memory-rescue_${VERSION}_amd64.deb','memory-rescue_${VERSION}_arm64.deb'):
   self.assertIn(text,workflow)
 def test_desktop_icon_is_packaged(self):
  desktop=(ROOT/'packaging/desktop/io.github.memoryrescue.desktop').read_text()
  self.assertIn('Icon=io.github.memoryrescue',desktop)
  self.assertTrue((ROOT/'packaging/icons/io.github.memoryrescue.svg').exists())
