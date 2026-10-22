#!/usr/bin/python3
"""Test-only GTK recovery fixture. Run on an isolated bus and virtual display."""
import sys,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
# This fixture can never make a real controller call, even if manually clicked.
def forbidden(*args,**kwargs):raise RuntimeError('Offline GTK test: controller calls disabled')
sys.modules['client']=types.SimpleNamespace(call=forbidden,status=forbidden)
from frontend import Rescue
from gi.repository import GLib
from recovery_fixture import recovery_preview,preview_action,preview_tick

class Smoke(Rescue):
 def poll(self):
  if not hasattr(self,'fixture'):self.fixture=recovery_preview()
  self.render(self.fixture.copy());return False
 def activate_ui(self,*args):
  super().activate_ui(*args)
  GLib.timeout_add(300,self.check)
 def check(self):
  try:
   assert len(self.rows)==3 and not self.close_button.get_sensitive()
   assert self.close_request() is True and self.window.get_visible()
   preview_action(self.fixture,'preview:1','force-quit',100);self.render(self.fixture.copy())
   assert len(self.rows)==2 and not self.close_button.get_sensitive()
   preview_action(self.fixture,'preview:2','resume',101);self.render(self.fixture.copy())
   assert not self.close_button.get_sensitive()
   preview_tick(self.fixture,111);self.render(self.fixture.copy());assert self.close_button.get_sensitive()
   print('GTK recovery smoke passed',flush=True)
  except BaseException:
   import traceback;traceback.print_exc();self.failed=True
  self.quit();return False
app=Smoke();app.failed=False
result=app.run([sys.argv[0],'--show'])
raise SystemExit(1 if app.failed else result)
