import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
from workspace import WorkspaceState

class WorkspaceStateTest(unittest.TestCase):
 def test_mandatory_only_while_controller_requires_dialog_and_cannot_hide(self):
  s=WorkspaceState()
  self.assertEqual(s.state,'unknown')
  s.update({'dialog_required':False,'can_close':False});self.assertEqual(s.state,'normal')
  s.update({'dialog_required':True,'can_close':False});self.assertEqual(s.state,'mandatory')
  s.update({'dialog_required':True,'can_close':True});self.assertEqual(s.state,'normal')
 def test_disconnect_keeps_last_mandatory_state_without_claiming_fresh_data(self):
  s=WorkspaceState();s.update({'dialog_required':True,'can_close':False})
  s.disconnect();self.assertEqual(s.state,'unknown');self.assertTrue(s.was_mandatory)
  s.update({'dialog_required':False,'can_close':True});self.assertEqual(s.state,'normal');self.assertFalse(s.was_mandatory)
 def test_missing_or_invalid_status_does_not_clear_last_known_mandatory(self):
  s=WorkspaceState();s.update({'dialog_required':True,'can_close':False});s.update({})
  self.assertEqual(s.state,'unknown');self.assertTrue(s.was_mandatory)

class IntegrationStatusTest(unittest.TestCase):
 def test_version_fallback_requires_running_shell_binary(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  try:
   from gi.repository import GLib
  except ImportError:
   self.skipTest('GI unavailable')
  from workspace import installed_shell_version
  class Bus:
   def call_sync(self,*args):return GLib.Variant('(u)',(123,))
  with patch('os.stat',return_value=object()),patch('os.path.samestat',return_value=True),patch('subprocess.run',return_value=SimpleNamespace(stdout='GNOME Shell 46.2\n')):
   self.assertEqual(installed_shell_version(Bus()),'46.2')
  with patch('os.stat',return_value=object()),patch('os.path.samestat',return_value=False),patch('subprocess.run') as run:
   self.assertIsNone(installed_shell_version(Bus()));run.assert_not_called()
 def test_disabled_state_survives_missing_shell_version(self):
  from unittest.mock import patch
  try:
   from gi.repository import Gio,GLib
  except ImportError:
   self.skipTest('GI unavailable')
  from workspace import read_integration_status
  class Bus:
   def call_sync(self,dest,path,interface,method,*args):
    if method=='NameHasOwner':return GLib.Variant('(b)',(True,))
    if method=='Get':raise GLib.Error('version unavailable')
    if method=='GetExtensionInfo':return GLib.Variant('(a{sv})',({'state':GLib.Variant('d',2.0)},))
    raise AssertionError(method)
  with patch.dict('os.environ',{'XDG_CURRENT_DESKTOP':'GNOME'}),patch.object(Gio,'bus_get_sync',return_value=Bus()),patch('workspace.installed_shell_version',return_value=None):
   self.assertEqual(read_integration_status(),(True,None,2))
  with patch.dict('os.environ',{'XDG_CURRENT_DESKTOP':'GNOME'}),patch.object(Gio,'bus_get_sync',return_value=Bus()),patch('workspace.installed_shell_version',return_value='46.2'):
   self.assertEqual(read_integration_status(),(True,'46.2',2))
 def test_reports_unsupported_disabled_and_unavailable_without_claiming_active(self):
  from workspace import integration_message
  self.assertIn('unsupported',integration_message(False, '50', 1, True).lower())
  self.assertIn('unsupported',integration_message(True, '45', 1, True).lower())
  self.assertIn('disabled',integration_message(True, '50', 2, True).lower())
  self.assertIn('unavailable',integration_message(True, '50', None, True).lower())
  self.assertIn('disconnected',integration_message(True, '50', 1, False).lower())
  self.assertIn('not confirmed',integration_message(True, '50', 1, True).lower())
  self.assertIn('active',integration_message(True, '50', 101, True).lower())
 def test_reports_not_discovered_separately_from_disabled(self):
  from workspace import integration_message
  self.assertIn('next login',integration_message(True, '50', 99, True).lower())
