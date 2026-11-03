import os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ReleaseTest(unittest.TestCase):
 def test_push_skips_documentation_only_changes(self):
  workflow=(ROOT/'.github/workflows/release.yml').read_text()
  push=workflow.split('  push:\n',1)[1].split('  pull_request:',1)[0]
  self.assertIn('    paths-ignore:\n',push)
  self.assertIn("      - '**/*.md'",push)
  self.assertIn("      - 'docs/**'",push)
  self.assertNotIn('paths-ignore:',workflow.split('  pull_request:',1)[1].split('  workflow_dispatch:',1)[0])
 def test_publication_requires_manual_dispatch_on_main_after_package(self):
  workflow=(ROOT/'.github/workflows/release.yml').read_text()
  self.assertNotIn("tags: ['v*']",workflow)
  self.assertIn("if: github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'",workflow)
  self.assertIn('needs: package',workflow)
  self.assertIn('bash scripts/release-tag.sh',workflow)
 def test_release_tag_creation_and_retry_are_guarded(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); remote=root/'remote.git'; repo=root/'repo'
   subprocess.run(['git','init','--bare',str(remote)],check=True,capture_output=True)
   subprocess.run(['git','init',str(repo)],check=True,capture_output=True)
   def git(*args): return subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,text=True)
   git('config','user.email','test@example.invalid');git('config','user.name','Test')
   (repo/'file').write_text('first');git('add','file');git('commit','-m','first');git('remote','add','origin',str(remote))
   def run(retry='false'):
    return subprocess.run(['bash',str(ROOT/'scripts/release-tag.sh'),'v0.1.5',retry],cwd=repo,capture_output=True,text=True)
   self.assertEqual(run().returncode,0)
   self.assertNotEqual(run().returncode,0)
   self.assertEqual(run('true').returncode,0)
   (repo/'file').write_text('second');git('commit','-am','second')
   self.assertNotEqual(run('true').returncode,0)
   self.assertNotEqual(run('invalid').returncode,0)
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
