import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frontend'))
from extension_control import membership

class ExtensionMembershipTest(unittest.TestCase):
 def test_insert_and_remove_only_our_uuid(self):
  self.assertEqual(membership(['one', 'two'], 'ours', True), ['one', 'two', 'ours'])
  self.assertEqual(membership(['one', 'ours', 'two'], 'ours', False), ['one', 'two'])
  self.assertEqual(membership(['one', 'ours', 'two'], 'ours', True), ['one', 'ours', 'two'])
 def test_duplicate_or_invalid_list_is_refused(self):
  with self.assertRaises(ValueError): membership(['one','one'], 'ours', True)
  with self.assertRaises(ValueError): membership(['one', 3], 'ours', True)

class FakeSettings:
 def __init__(self): self.data = {'enabled-extensions':['other'], 'disabled-extensions':['unrelated']}; self.staged = None
 def get_strv(self,key): return list(self.data[key] if self.staged is None else self.staged[key])
 def is_writable(self,key): return True
 def delay(self): self.staged = {k:list(v) for k,v in self.data.items()}
 def set_strv(self,key,value): self.staged[key]=list(value); return True
 def apply(self): self.data=self.staged; self.staged=None
 def revert(self): self.staged=None

class ControlFlowTest(unittest.TestCase):
 def test_record_precedes_setup_and_restore_preserves_other_extensions(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); calls=[]
  class Client:
   def call(self, method, signature=None, args=()): calls.append((method,args))
  client=Client()
  with patch.object(control,'installed',return_value=True), patch.object(control,'read_integration_status',return_value=(True,'50',99)), patch.object(control,'shell_pid',return_value=42), patch.object(control,'dconf_service',return_value=(':test',43)), patch.object(control,'database_identity',return_value=(1,2)), patch.object(control,'dconf_owner_matches',return_value=True), patch.object(control,'settings',return_value=store), patch.object(control,'pinned_write',side_effect=lambda owner, changes: store.data.update(changes)):
   control.setup(client)
   self.assertEqual(calls, [('BeginExtensionSetup',(42,43,(1,2),False,False)), ('FinishExtensionSetup',())])
   self.assertIn(control.UUID,store.data['enabled-extensions'])
   store.data['enabled-extensions'].append('new-extension')
   control.restore(client, {'enabled':False,'disabled':False,'changed_enabled':True,'changed_disabled':False})
   self.assertEqual(store.data['enabled-extensions'],['other','new-extension'])
   self.assertEqual(store.data['disabled-extensions'],['unrelated'])
   self.assertEqual([x[0] for x in calls[-3:]], ['RecoverExtensionSetup','FinishExtensionSetup','ResolveExtensionSetup'])
 def test_reopening_respects_user_disabling_extension(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); calls=[]
  class Client:
   def call(self,*args): calls.append(args)
  with patch.object(control,'installed',return_value=True), patch.object(control,'read_integration_status',return_value=(True,'50',2)), patch.object(control,'settings',return_value=store):
   control.setup(Client(), {'inflight':False,'changed_enabled':True,'changed_disabled':False})
  self.assertEqual(calls,[])
  self.assertNotIn(control.UUID,store.data['enabled-extensions'])
 def test_restore_does_not_change_membership_never_modified_by_app(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); store.data['disabled-extensions'].append(control.UUID)
  class Client:
   def call(self,*args): pass
  with patch.object(control,'settings',return_value=store), patch.object(control,'shell_pid',return_value=42), patch.object(control,'dconf_service',return_value=(':test',43)), patch.object(control,'database_identity',return_value=(1,2)), patch.object(control,'dconf_owner_matches',return_value=True), patch.object(control,'pinned_write',side_effect=lambda owner, changes: store.data.update(changes)):
   control.restore(Client(), {'enabled':False,'disabled':False,'changed_enabled':True,'changed_disabled':False})
  self.assertIn(control.UUID,store.data['disabled-extensions'])
 def test_changed_settings_before_write_abort_new_record(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); calls=[]
  class Client:
   def call(self,method,signature=None,args=()):
    calls.append(method)
    if method=='BeginExtensionSetup': store.data['enabled-extensions'].append('concurrent')
  with patch.object(control,'installed',return_value=True), patch.object(control,'read_integration_status',return_value=(True,'50',99)), patch.object(control,'shell_pid',return_value=42), patch.object(control,'dconf_service',return_value=(':test',43)), patch.object(control,'database_identity',return_value=(1,2)), patch.object(control,'dconf_owner_matches',return_value=True), patch.object(control,'settings',return_value=store), patch.object(control,'pinned_write',side_effect=lambda owner, changes: store.data.update(changes)):
   with self.assertRaises(RuntimeError): control.setup(Client())
  self.assertEqual(calls,['BeginExtensionSetup','AbortExtensionSetup'])
  self.assertEqual(store.data['enabled-extensions'],['other','concurrent'])
 def test_writer_replacement_before_setup_aborts_without_mutation(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); calls=[]
  class Client:
   def call(self,method,signature=None,args=()): calls.append(method)
  with patch.object(control,'installed',return_value=True), patch.object(control,'read_integration_status',return_value=(True,'50',99)), patch.object(control,'shell_pid',return_value=42), patch.object(control,'dconf_service',return_value=(':old',43)), patch.object(control,'database_identity',return_value=(1,2)), patch.object(control,'dconf_owner_matches',return_value=False), patch.object(control,'settings',return_value=store):
   with self.assertRaises(control.BeforeWriteConflict): control.setup(Client())
  self.assertEqual(calls,['BeginExtensionSetup','AbortExtensionSetup'])
  self.assertNotIn(control.UUID,store.data['enabled-extensions'])
 def test_writer_replacement_during_restore_keeps_record(self):
  import extension_control as control
  from unittest.mock import patch
  store=FakeSettings(); store.data['enabled-extensions'].append(control.UUID); calls=[]
  class Client:
   def call(self,method,signature=None,args=()): calls.append(method)
  with patch.object(control,'shell_pid',return_value=42), patch.object(control,'dconf_service',return_value=(':old',43)), patch.object(control,'database_identity',return_value=(1,2)), patch.object(control,'dconf_owner_matches',return_value=False), patch.object(control,'settings',return_value=store):
   with self.assertRaises(control.BeforeWriteConflict): control.restore(Client(), {'enabled':False,'disabled':False,'changed_enabled':True,'changed_disabled':False})
  self.assertEqual(calls,['RecoverExtensionSetup','FinishExtensionSetup'])
  self.assertIn(control.UUID,store.data['enabled-extensions'])

class DatabaseIdentityTest(unittest.TestCase):
 def test_refuses_symlinks_and_tracks_directory_replacement(self):
  import os, tempfile
  from types import SimpleNamespace
  from unittest.mock import patch
  import extension_control as control
  with tempfile.TemporaryDirectory() as root:
   root=Path(root); (root/'.config'/'dconf').mkdir(mode=0o700,parents=True)
   (root/'.config'/'dconf'/'user').write_text('test')
   (root/'.config').chmod(0o700)
   with patch.dict(os.environ,{'HOME':str(root)}), patch('pwd.getpwuid',return_value=SimpleNamespace(pw_dir=str(root))):
    first=control.database_identity()
    (root/'.config'/'dconf').rename(root/'.config'/'old-dconf')
    (root/'.config'/'dconf').mkdir(mode=0o700)
    (root/'.config'/'dconf'/'user').write_text('test')
    self.assertNotEqual(first,control.database_identity())
    (root/'.config'/'dconf'/'user').unlink()
    (root/'.config'/'dconf'/'user').symlink_to(root/'.config'/'old-dconf'/'user')
    with self.assertRaises(RuntimeError): control.database_identity()
