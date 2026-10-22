import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
from ui_model import format_bytes,actions_for,may_dismiss
class FrontendModelTest(unittest.TestCase):
 def test_paused_app_offers_resume_and_destructive_quit(self):
  self.assertEqual(actions_for({'id':'a','eligible':True,'owned':True,'frozen':True},{'quit_at':{},'sample':{'at':20}}),['resume','force-quit'])
 def test_unsupported_group_offers_no_actions(self):
  self.assertEqual(actions_for({'id':'a','eligible':False,'owned':False},{}),[])
 def test_force_quit_waits_for_graceful_timeout(self):
  a={'id':'a','eligible':True,'owned':False,'frozen':False}
  self.assertNotIn('force-quit',actions_for(a,{'quit_at':{'a':15},'sample':{'at':20}}))
  self.assertIn('force-quit',actions_for(a,{'quit_at':{'a':10},'sample':{'at':20}}))
 def test_close_rejects_paused_even_if_backend_close_flag_is_wrong(self):
  self.assertFalse(may_dismiss({'paused_count':1,'can_close':True}))
 def test_close_requires_explicit_stability_result(self):
  self.assertFalse(may_dismiss({'paused_count':0,'can_close':False}))
  self.assertTrue(may_dismiss({'paused_count':0,'can_close':True}))
 def test_memory_units_are_human_readable(self):
  self.assertEqual(format_bytes(1610612736),'1.5 GiB')
if __name__=='__main__':unittest.main()
