import os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ReleaseTest(unittest.TestCase):
 def fixture(self,path,version='0.1.2',deb_version='0.1.2'):
  (path/'packaging/debian').mkdir(parents=True)
  (path/'Cargo.toml').write_text(f'[package]\nname="memory-rescue"\nversion="{version}"\n')
  (path/'packaging/debian/control').write_text(f'Package: memory-rescue\nVersion: {deb_version}\n')
 def run_metadata(self,path,tag=None):
  args=['/usr/bin/python3',str(ROOT/'scripts/release-metadata.py'),'--root',str(path)]
  if tag:args+=['--tag',tag]
  return subprocess.run(args,capture_output=True,text=True)
 def test_tag_must_match_package_and_cargo_versions(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);self.fixture(p)
   result=self.run_metadata(p,'v0.1.2');self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout.strip(),'0.1.2')
   self.assertNotEqual(self.run_metadata(p,'v0.1.3').returncode,0)
   self.assertNotEqual(self.run_metadata(p,'v0.1.2;echo bad').returncode,0)
   (p/'packaging/debian/control').write_text('Version: 0.1.1\n')
   self.assertNotEqual(self.run_metadata(p).returncode,0)
 def test_packaged_cli_does_not_offer_preview(self):
  p=subprocess.run(['/usr/bin/python3',str(ROOT/'frontend/cli.py'),'--help'],capture_output=True,text=True)
  self.assertEqual(p.returncode,0,p.stderr);self.assertNotIn('preview',p.stdout)
  p=subprocess.run(['/usr/bin/python3',str(ROOT/'frontend/cli.py'),'preview'],capture_output=True,text=True)
  self.assertEqual(p.returncode,2)
