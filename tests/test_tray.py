import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
import ui_model
import recovery_fixture

class TrayPolicyTest(unittest.TestCase):
 def test_quit_refuses_unknown_paused_and_pending_state(self):
  self.assertFalse(ui_model.may_quit({}))
  self.assertFalse(ui_model.may_quit({'paused_count':1,'pending':[]}))
  self.assertFalse(ui_model.may_quit({'paused_count':0,'pending':['scope']}))
  self.assertTrue(ui_model.may_quit({'paused_count':0,'pending':[]}))
 def test_tray_exposes_disconnection_and_attention(self):
  self.assertIn('unavailable',ui_model.tray_summary({},False).lower())
  self.assertIn('2 paused',ui_model.tray_summary({'mode':'pause','paused_count':2},True))
  self.assertIn('Observation',ui_model.tray_summary({'mode':'observe','paused_count':0},True))
 def test_recovery_preview_cannot_close_until_recovered(self):
  s=recovery_fixture.recovery_preview()
  self.assertEqual(s['paused_count'],2)
  self.assertFalse(ui_model.may_dismiss(s))
  self.assertLess(s['sample']['available'],512<<20)
  with self.assertRaises(ValueError):recovery_fixture.preview_action(s,'preview:1','resume',99)
  self.assertEqual(s['paused_count'],2)
  recovery_fixture.preview_action(s,'preview:1','force-quit',100)
  self.assertEqual(s['paused_count'],1)
  self.assertFalse(ui_model.may_dismiss(s))
  recovery_fixture.preview_action(s,'preview:2','resume',101)
  self.assertEqual(s['paused_count'],0)
  self.assertFalse(ui_model.may_dismiss(s))
  recovery_fixture.preview_tick(s,110)
  self.assertFalse(ui_model.may_dismiss(s))
  recovery_fixture.preview_tick(s,111)
  self.assertTrue(ui_model.may_dismiss(s))
