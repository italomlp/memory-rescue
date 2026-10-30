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
