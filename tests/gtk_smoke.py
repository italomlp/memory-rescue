#!/usr/bin/python3
"""Offline GTK integration: real widgets, no privileged controller or host pressure."""
import sys,types,copy,threading,os,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
def forbidden(*args,**kwargs):raise RuntimeError('Offline GTK test: controller calls disabled')
sys.modules['client']=types.SimpleNamespace(call=forbidden,status=forbidden)
from frontend import Rescue
from gi.repository import GLib
from recovery_fixture import recovery_preview

def summary(paused=0,blockers=None,remaining=None):
 return {'available_bytes':4<<30,'required_available_bytes':int(1.6*(1<<30))+1,'additional_available_bytes':0,'paused_count':paused,'pending_count':0,'blockers':blockers or [],'stable_remaining_seconds':remaining,'stable_for_seconds':10-(remaining or 0),'can_hide':not blockers and not paused}
def children(listbox):
 result=[];row=listbox.get_first_child()
 while row:result.append(row.ident);row=row.get_next_sibling()
 return result

class Smoke(Rescue):
 def poll(self):
  if not hasattr(self,'fixture'):
   self.fixture=recovery_preview();self.fixture['recovery']=summary(2,['paused']);self.fixture['configured_mode']='pause'
  self.render(copy.deepcopy(self.fixture));return False
 def activate_ui(self,*args):
  super().activate_ui(*args);GLib.timeout_add(300,self.check)
 def check(self):
  try:
   self.set_message('Settings were not saved: {error}',error='keep this')
   self.tray_available(False);assert self.tray_notice.get_visible() and 'keep this' in self.message.get_text()
   self.tray_available(True);assert not self.tray_notice.get_visible() and 'keep this' in self.message.get_text()
   self.show_about()
   from gi.repository import Gtk
   from app_metadata import version, REPOSITORY
   dialogs=[w for w in Gtk.Window.get_toplevels() if w is not self.window and w.get_title()==self._('About Memory Rescue')]
   assert dialogs and not isinstance(dialogs[-1],Gtk.AboutDialog)
   box=dialogs[-1].get_child();widgets=[];child=box.get_first_child()
   while child:widgets.append(child);child=child.get_next_sibling()
   labels=[w.get_label() for w in widgets if isinstance(w,Gtk.Label)]
   assert version() in labels and 'Italo (italomlp)' in labels
   assert any(isinstance(w,Gtk.LinkButton) and w.get_uri()==REPOSITORY for w in widgets)
   assert not any(isinstance(w,Gtk.Button) and w.get_label()=='Credits' for w in widgets)
   dialogs[-1].destroy()
   assert 'workspace' in self.integration_label.get_text().lower()
   self.integration_notice_message.set('Workspace integration {operation} failed: {error}',operation='setup',error='test failure');self.update_integration();assert 'test failure' in self.integration_label.get_text();self.integration_notice_message.clear();self.update_integration()
   recovered=copy.deepcopy(self.fixture);recovered['can_close']=True;recovered['recovery']=summary();self.render(recovered)
   assert not self.required
   self.window.set_visible(False);self.render(copy.deepcopy(self.fixture))
   assert self.required and self.window.get_visible(), 'renewed mandatory recovery did not reopen the window'
   assert children(self.list)==['preview:1','preview:2','preview:3']
   assert self.close_button.get_label()=='Hide window' and not self.close_button.get_sensitive()
   assert self.close_request() is True and self.window.get_visible()
   # Memory changes reorder the real existing rows, without replacing them or losing focus.
   row=self.rows['preview:1']['row'];focus=self.rows['preview:1']['buttons'].get_first_child();focus.grab_focus()
   self.fixture['applications'][0]['memory']=1<<30
   self.render(copy.deepcopy(self.fixture))
   assert children(self.list)==['preview:2','preview:1','preview:3']
   assert self.rows['preview:1']['row'] is row and self.window.get_focus() is focus
   self.fixture['applications'][2]['eligible']=False;self.fixture['applications'][2]['reason']='Shared scope'
   self.render(copy.deepcopy(self.fixture));assert not self.other.get_expanded()
   assert 'preview:3' not in children(self.list);self.other.set_expanded(True)
   assert children(self.other_list)==['preview:3']
   # Even ineligible owned recovery records remain visible and actionable.
   self.fixture['applications'][0]['eligible']=False;self.render(copy.deepcopy(self.fixture))
   assert 'preview:1' in children(self.list)
   self.fixture['applications'][2]['eligible']=True;self.render(copy.deepcopy(self.fixture))
   assert self.other.get_expanded() and 'preview:3' in children(self.list) and not children(self.other_list)
   inventory_fixture=copy.deepcopy(self.fixture)
   inventory_fixture['applications'][2].update(eligible=False,members=[{'pid':42,'start':12}])
   inventory_fixture['window_inventory']={
    'windows':[{'window':1,'pid':42,'start':'12','desktop_id':'files.desktop','name':'Files'},
               {'window':2,'pid':99,'start':'20','desktop_id':None,'name':None}],
    'starts':{42:12,99:20},'truncated':False,'at':time.monotonic(),
   }
   self.render(inventory_fixture)
   assert 'preview:1' in children(self.list), 'owned pause was hidden by window inventory'
   assert 'preview:3' in children(self.list) and 'Files' in self.rows['preview:3']['label'].get_text()
   assert self.rows['preview:3']['buttons'].get_first_child() is None
   assert 'inventory:window:2' in children(self.list)
   assert 'No matching controller group' in self.rows['inventory:window:2']['sub'].get_text()
   inventory_fixture['window_inventory']['at']-=4
   self.render(inventory_fixture)
   assert 'inventory:window:2' not in children(self.list) and 'preview:1' in children(self.list)
   self.render(copy.deepcopy(self.fixture))
   # Polling does not overwrite edited controls; success/failure feedback is explicit.
   self.auto.set_active(False);assert self.settings.dirty
   self.render(copy.deepcopy(self.fixture));assert not self.auto.get_active() and 'Unsaved changes' in self.settings_label.get_text()
   # Language changes are independent of recovery and the unsaved policy draft.
   self.settings_failed('disk full')
   self.integration_notice_message.set('Workspace integration {operation} failed: {error}',operation='setup',error='external detail')
   self.update_integration()
   self.polling=True
   self.language_select.set_selected(2)
   assert self.polling, 'language refresh cleared an active poll'
   self.polling=False
   assert 'disk full' in self.message.get_text() and 'Settings were not saved' not in self.message.get_text()
   assert 'external detail' in self.integration_label.get_text() and 'Workspace integration setup failed' not in self.integration_label.get_text()
   assert self.translator.language=='pt_BR' and self.settings.dirty and not self.auto.get_active()
   assert self.required and not self.close_button.get_sensitive()
   assert self.home_button.get_label()=='Início'
   assert self.rows['preview:1']['buttons'].get_first_child().get_label()=='Retomar'
   if self.tray:assert self.tray.entries()[2]['label'].unpack()!='Open Memory Rescue'
   self.language_select.set_selected(1)
   assert self.home_button.get_label()=='Home' and self.settings.dirty and self.required
   self.settings_failed('disk full');assert self.settings.dirty and 'not saved' in self.message.get_text()
   # Display the controller's countdown rather than inventing a client timer.
   self.fixture['paused_count']=0;self.fixture['recovery']=summary(0,['stability'],7);self.fixture['can_close']=False
   self.render(copy.deepcopy(self.fixture));assert '7 seconds' in self.recovery.get_text() and not self.close_button.get_sensitive()
   self.fixture['recovery']=summary();self.fixture['can_close']=True
   self.render(copy.deepcopy(self.fixture));assert self.close_button.get_sensitive()
   self.connection_error('test disconnect');assert not self.close_button.get_sensitive() and 'unavailable' in self.recovery.get_text().lower()
   # Explicit pagination replaces truncation and cannot hide a low-memory owned pause.
   apps=[{'id':f'group:{n:04d}','label':str(n),'unit':'test.scope','memory':1000-n,'swap':0,'eligible':True,'owned':False,'frozen':False} for n in range(240)]
   apps[-1].update(owned=True,frozen=True,eligible=False)
   self.fixture['applications']=apps;self.render(copy.deepcopy(self.fixture));assert len(children(self.list))==100
   assert 'group:0239' in children(self.list) and self.more_main.get_visible()
   page_focus=self.rows['group:0000']['buttons'].get_first_child();page_focus.grab_focus();apps[0]['memory']=0
   self.render(copy.deepcopy(self.fixture));assert 'group:0000' in children(self.list) and self.window.get_focus() is page_focus
   self.load_more(True);self.load_more(True);assert len(children(self.list))==240 and not self.more_main.get_visible()
   # A response sampled before Apply must not restore stale settings afterwards.
   old=copy.deepcopy(self.fixture);generation=self.status_generation
   self.fixture['configured_mode']='observe';self.fixture['mode']='observe';self.settings_saved('observe')
   self.deliver_status(old,generation);assert self.settings.mode=='observe'
   self.applying=True;self.request_quit();assert not self.quitting and 'finish saving' in self.message.get_text();self.applying=False
   # Force activation to overlap Quit: final suspension must win.
   import frontend as frontend_module
   started=threading.Event();release=threading.Event();exited=threading.Event();server={'suspended':False}
   def fake_status():return {'controller_id':'test-restart','active_session':True}
   def fake_call(method,*args):
    if method=='ActivateSession':started.set();assert release.wait(3);server['suspended']=False
    elif method=='PrepareQuit':server['suspended']=True
    else:raise AssertionError(method)
   frontend_module.client.status=fake_status;frontend_module.client.call=fake_call
   read=threading.Thread(target=self.read_status);read.start();assert started.wait(3)
   self.quitting=True
   def finish():self.prepare_exit();exited.set()
   quit_thread=threading.Thread(target=finish);quit_thread.start()
   # Let an unlocked implementation finish Quit before activation completes.
   exited.wait(.1);release.set();read.join(3);quit_thread.join(3)
   assert not read.is_alive() and not quit_thread.is_alive() and server['suspended']
   frontend_module.client.status=forbidden;frontend_module.client.call=forbidden
   self.quitting=False
   self.hide_window()
   assert self.window is None and not self.rows
   self.fixture['dialog_required']=True;self.fixture['can_close']=False
   self.render(copy.deepcopy(self.fixture))
   assert self.window is not None and self.window.get_visible() and self.required
   print('GTK recovery/settings/sorting/grouping/focus/pagination/lifecycle checks passed',flush=True)
  except BaseException:
   import traceback;traceback.print_exc();self.failed=True
  self.quit();return False
temporary_config=tempfile.TemporaryDirectory();os.environ['XDG_CONFIG_HOME']=temporary_config.name
app=Smoke();app.failed=False
result=app.run([sys.argv[0],'--show'])
raise SystemExit(1 if app.failed else result)
