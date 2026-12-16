import os,sys,subprocess,tempfile,unittest
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CleanupTest(unittest.TestCase):
 def run_script(self,name,root,arg):
  env=os.environ.copy();env['DPKG_ROOT']=str(root)
  return subprocess.run(['/bin/sh',str(ROOT/'packaging/debian'/name),arg],env=env,capture_output=True,text=True)
 def test_cleanup_removes_owned_state_and_preserves_neighbors(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);state=root/'var/lib/memory-rescue';state.mkdir(parents=True)
   for name in ('state.json','state.new','events.jsonl','events.previous.jsonl'):(state/name).write_text('{}')
   neighbor=root/'var/lib/unrelated';neighbor.write_text('keep')
   p=self.run_script('postrm',root,'purge');self.assertEqual(p.returncode,0,p.stderr);self.assertFalse(state.exists());self.assertEqual(neighbor.read_text(),'keep')
 def test_cleanup_refuses_symlinked_directory(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'var/lib').mkdir(parents=True);outside=root/'outside';outside.mkdir();(outside/'state.json').write_text('keep');(root/'var/lib/memory-rescue').symlink_to(outside,target_is_directory=True)
   p=self.run_script('postrm',root,'purge');self.assertNotEqual(p.returncode,0);self.assertEqual((outside/'state.json').read_text(),'keep')
 def test_cleanup_preserves_unexpected_content_for_inspection(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);state=root/'var/lib/memory-rescue';state.mkdir(parents=True);(state/'unknown').write_text('keep')
   p=self.run_script('postrm',root,'purge');self.assertNotEqual(p.returncode,0);self.assertEqual((state/'unknown').read_text(),'keep')
 def test_staged_install_and_prerm_do_not_require_host_services(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   self.assertEqual(self.run_script('postinst',root,'configure').returncode,0)
   self.assertTrue((root/'var/lib/memory-rescue').is_dir())
   self.assertEqual(self.run_script('prerm',root,'remove').returncode,0)
 def test_polkit_actions_are_separated_and_require_fresh_admin_auth(self):
  tree=ET.parse(ROOT/'packaging/polkit/io.github.memoryrescue.policy')
  actions={el.attrib['id']:el for el in tree.findall('action')}
  self.assertEqual(set(actions),{
   'io.github.memoryrescue.configure',
   'io.github.memoryrescue.uninstall',
   'io.github.memoryrescue.pkexec.uninstall',
  })
  for action_id,el in actions.items():
   with self.subTest(action_id=action_id):
    defaults=el.find('defaults')
    self.assertEqual(defaults.findtext('allow_any'),'no')
    self.assertEqual(defaults.findtext('allow_inactive'),'no')
    self.assertEqual(defaults.findtext('allow_active'),'auth_admin')
  pkexec_annotations={a.attrib['key']:a.text for a in actions['io.github.memoryrescue.pkexec.uninstall'].findall('annotate')}
  self.assertEqual(pkexec_annotations['org.freedesktop.policykit.exec.path'],'/usr/bin/memory-rescue-controller')
  self.assertEqual(pkexec_annotations['org.freedesktop.policykit.exec.argv1'],'--uninstall')
 def test_controller_unit_and_control_hardening(self):
  unit=(ROOT/'packaging/systemd/memory-rescue-controller.service').read_text()
  for directive in ('NoNewPrivileges=yes','ProtectSystem=strict','PrivateDevices=yes','ProtectClock=yes','ProtectHostname=yes','LockPersonality=yes','MemoryDenyWriteExecute=yes','RestrictRealtime=yes','RestrictNamespaces=yes','RestrictSUIDSGID=yes','SystemCallArchitectures=native','UMask=0077'):
   with self.subTest(directive=directive):
    self.assertIn(directive,unit)
  control=(ROOT/'packaging/debian/control').read_text()
  self.assertNotIn('@localhost',control)
if __name__=='__main__':unittest.main()
