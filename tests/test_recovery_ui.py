import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
import ui_model

class RecoveryUiTest(unittest.TestCase):
 def test_rounds_required_headroom_up_and_explains_every_blocker(self):
  s={'recovery':{'available_bytes':1<<30,'required_available_bytes':int(3.03*(1<<30))+1,'additional_available_bytes':int(2.03*(1<<30))+1,'paused_count':2,'pending_count':1,'blockers':['headroom','paused','pending','stalls'],'can_hide':False}}
  text,progress=ui_model.recovery_text(s,True)
  self.assertIn('3.1 GiB',text);self.assertIn('2.1 GiB',text);self.assertIn('2 applications',text);self.assertIn('pending',text);self.assertIn('stalls',text);self.assertEqual(progress,0.)
  text,_=ui_model.recovery_text(s,False);self.assertIn('unavailable',text.lower());self.assertNotIn('remaining',text)
 def test_countdown_comes_only_from_controller_and_saved_state_is_distinct(self):
  text,progress=ui_model.recovery_text({'recovery':{'blockers':['stability'],'stable_remaining_seconds':6.2,'stable_for_seconds':3.8,'can_hide':False}},True)
  self.assertIn('7 seconds',text);self.assertAlmostEqual(progress,.38)
  self.assertIn('suspended',ui_model.tray_summary({'configured_mode':'emergency','mode':'observe','suspended':True,'paused_count':0},True).lower())
 def test_grouping_is_ram_sorted_and_never_hides_owned_recovery_records(self):
  apps=[{'id':'a','memory':3,'owned':True,'eligible':False},{'id':'b','memory':7,'eligible':True},{'id':'c','memory':8,'eligible':False},{'id':'d','memory':7,'eligible':True}]
  main,other=ui_model.application_groups(apps,{})
  self.assertEqual([a['id'] for a in main],['a','b','d']);self.assertEqual([a['id'] for a in other],['c'])
  self.assertEqual(ui_model.actions_for(apps[0],{}),['resume','force-quit'])

class SettingsDraftTest(unittest.TestCase):
 def test_polling_does_not_discard_edits_and_only_success_marks_saved(self):
  draft=ui_model.SettingsDraft();draft.receive('emergency')
  self.assertFalse(draft.dirty)
  draft.edit('pause');draft.receive('emergency');self.assertEqual(draft.mode,'pause');self.assertTrue(draft.dirty)
  draft.receive('observe');self.assertEqual(draft.mode,'pause');self.assertTrue(draft.dirty)
  draft.saved('pause');self.assertFalse(draft.dirty);self.assertEqual(draft.configured,'pause')

class HomeStatusTest(unittest.TestCase):
 def test_status_explains_observation_and_suspension(self):
  self.assertIn('Monitoring only', ui_model.home_status({'mode':'observe'}))
  self.assertIn('suspended', ui_model.home_status({'mode':'observe','suspended':True}).lower())
 def test_warning_prioritizes_disconnect_and_clears_when_resolved(self):
  self.assertIn('unavailable', ui_model.status_warning({}, False).lower())
  self.assertEqual(ui_model.status_warning({}, True), '')
  self.assertIn('not available', ui_model.status_warning({'capability_errors':['missing feature']}, True).lower())

class RecoveryCopyTest(unittest.TestCase):
 def test_recovery_explains_required_memory_in_plain_language(self):
  text,_=ui_model.recovery_text({'recovery':{'available_bytes':1<<30,'required_available_bytes':2<<30,'additional_available_bytes':1<<30,'blockers':['headroom','paused'],'paused_count':1}},True)
  self.assertIn('More available memory is needed', text)
  self.assertIn('Resume or force-quit', text)
  self.assertNotIn('headroom', text.lower())

class WarningPriorityTest(unittest.TestCase):
 def test_capability_failure_does_not_hide_uninstall_state_or_cancel_command(self):
  warning=ui_model.status_warning({'capability_errors':['missing feature'],'uninstalling':True},True)
  self.assertIn('missing feature', warning)
  self.assertIn('uninstall', warning.lower())
  self.assertIn('memory-rescue cancel-uninstall', warning)
