import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
from tray import Tray

class Connection:
 def __init__(self): self.calls=[]
 def call(self,*args): self.calls.append(args[-1])
 def call_finish(self,result):
  if not result:
   from gi.repository import GLib
   raise GLib.Error('registration failed')

class TrayLifecycleTest(unittest.TestCase):
 def setUp(self):
  self.events=[];self.connection=Connection();self.tray=Tray.__new__(Tray)
  self.tray.generation=0;self.tray.owner=None;self.tray.retry=0;self.tray.closed=False;self.tray.available=False;self.tray.availability=self.events.append
 def test_old_registration_cannot_override_new_watcher(self):
  self.tray.appeared(self.connection,'watcher',':1.1');old=self.connection.calls[-1]
  self.tray.vanished();self.tray.appeared(self.connection,'watcher',':1.2');new=self.connection.calls[-1]
  new(self.connection,True);old(self.connection,False)
  self.assertEqual(self.events,[False,True]);self.assertTrue(self.tray.available)
 def test_failed_registration_retries_and_recovers(self):
  with patch('tray.GLib.timeout_add_seconds',return_value=4) as timer:
   self.tray.appeared(self.connection,'watcher',':1.1');self.connection.calls[-1](self.connection,False)
   self.assertEqual(self.events,[False]);timer.call_args.args[1]()
   self.connection.calls[-1](self.connection,True)
   self.assertEqual(self.events,[False,True])
 def test_disappeared_watcher_invalidates_delayed_success(self):
  self.tray.appeared(self.connection,'watcher',':1.1');callback=self.connection.calls[-1]
  self.tray.vanished();callback(self.connection,True)
  self.assertEqual(self.events,[False]);self.assertFalse(self.tray.available)
