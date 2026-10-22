#!/usr/bin/python3
import sys,os,json,subprocess,threading,time
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gio,GLib
from ui_model import format_bytes,actions_for,may_dismiss,may_quit,recovery_preview,preview_action,preview_tick
import client
PREVIEW='--recovery-preview' in sys.argv
DEMO=PREVIEW or '--demo' in sys.argv or '--self-test' in sys.argv
LABELS={'pause':'Pause','resume':'Resume','quit':'Quit','force-quit':'Force Quit'}
def demo_status():
 return {'version':'0.1.1','mode':'observe','severity':'normal','memory_full_fraction':0.,'sample':{'total':32<<30,'available':12<<30,'at':time.monotonic()},'applications':[{'id':'demo:1','label':'Example application','unit':'app-example.scope','memory':3<<30,'anon':2<<30,'swap':0,'eligible':True,'owned':False,'frozen':False,'reason':''},{'id':'demo:2','label':'Shared session service','unit':'session.service','memory':1<<30,'anon':1<<30,'swap':0,'eligible':False,'owned':False,'frozen':False,'reason':'Not an isolated application scope'}],'paused_count':0,'can_close':True,'dialog_required':False,'capability_errors':[],'active_session':True,'events':[],'quit_at':{},'pending':[],'uninstalling':False}
class Rescue(Gtk.Application):
 def __init__(self):
  super().__init__(application_id='io.github.memoryrescue.Demo' if DEMO else 'io.github.memoryrescue.UI',flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
  self.connect('activate',self.activate_ui);self.connect('command-line',self.command_line)
  self.window=None;self.snapshot={};self.polling=False;self.rows={};self.previous_mode=None;self.required=False;self.demo=(recovery_preview() if PREVIEW else demo_status()) if DEMO else None;self.tray=None;self.connected=False;self.quitting=False
 def command_line(self,app,cmd):
  arguments=cmd.get_arguments();self.activate()
  if '--background' not in arguments or '--show' in arguments:self.window.present()
  return 0
 def activate_ui(self,*_):
  if self.window:return
  self.hold()
  self.window=Gtk.ApplicationWindow(application=self,title='Memory Rescue — Preview' if DEMO else 'Memory Rescue')
  self.window.set_default_size(950,700);self.window.connect('close-request',self.close_request)
  outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14,margin_top=20,margin_bottom=20,margin_start=24,margin_end=24);self.window.set_child(outer)
  title=Gtk.Label(label='Memory Rescue',xalign=0);title.add_css_class('title-1');outer.append(title)
  self.summary=Gtk.Label(label='Connecting to controller…',xalign=0,wrap=True);outer.append(self.summary)
  self.recovery=Gtk.Label(xalign=0,wrap=True);self.recovery.add_css_class('warning');outer.append(self.recovery)
  self.message=Gtk.Label(xalign=0,wrap=True);self.message.add_css_class('warning');outer.append(self.message)
  controls=Gtk.Box(spacing=12);self.auto=Gtk.CheckButton(label='Automatically pause applications');self.emergency=Gtk.CheckButton(label='Allow emergency force-quit (up to two apps)');self.auto.connect('toggled',lambda *_:self.emergency.set_sensitive(self.auto.get_active()));controls.append(self.auto);controls.append(self.emergency)
  apply=Gtk.Button(label='Apply');apply.connect('clicked',self.apply_mode);controls.append(apply);outer.append(controls)
  helptext=Gtk.Label(label='Pausing stops activity but retains RAM. Reclamation is best-effort. All eligible applications use the same policy.',xalign=0,wrap=True);helptext.add_css_class('dim-label');outer.append(helptext)
  self.list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE);self.list.add_css_class('boxed-list')
  scroll=Gtk.ScrolledWindow(vexpand=True);scroll.set_child(self.list);outer.append(scroll)
  self.detail=Gtk.Label(xalign=0,wrap=True);self.detail.add_css_class('dim-label');outer.append(self.detail)
  bottom=Gtk.Box(spacing=10);export=Gtk.Button(label='Export logs');export.connect('clicked',self.export_logs);bottom.append(export)
  uninstall=Gtk.Button(label='Uninstall Completely');uninstall.connect('clicked',self.uninstall);bottom.append(uninstall)
  preview=Gtk.Button(label='Exit simulation' if DEMO else 'Preview recovery');preview.connect('clicked',lambda *_:self.quit() if DEMO else self.preview_recovery());bottom.append(preview)
  spacer=Gtk.Box(hexpand=True);bottom.append(spacer);self.close_button=Gtk.Button(label='Close');self.close_button.connect('clicked',lambda *_:self.close_request());bottom.append(self.close_button);outer.append(bottom)
  if not DEMO:
   try:
    from tray import Tray
    self.tray=Tray(self.window.present,self.request_quit,self.preview_recovery,self.tray_available)
   except Exception as e:self.error('Tray unavailable: '+str(e))
  self.poll();GLib.timeout_add(1000,self.poll)
  if '--self-test' in sys.argv:GLib.timeout_add(1500,self.self_test)
 def work(self,fn,success=None):
  def job():
   try:
    result=fn()
    if success:
     def complete():
      success(result)
      return False
     GLib.idle_add(complete)
   except Exception as e:GLib.idle_add(self.error,str(e))
  threading.Thread(target=job,daemon=True).start()
 def error(self,text):self.message.set_text(text);return False
 def poll(self):
  if self.polling:return True
  self.polling=True
  def job():
   try:
    if PREVIEW:preview_tick(self.demo,time.monotonic())
    result=self.demo.copy() if DEMO else client.status();GLib.idle_add(self.render,result)
   except Exception as e:GLib.idle_add(self.connection_error,str(e))
  threading.Thread(target=job,daemon=True).start();return True
 def connection_error(self,text):
  self.polling=False;self.connected=False
  if self.tray:self.tray.update(self.snapshot,False)
  self.message.set_text('Controller unavailable. Existing pauses may still need recovery. '+text);self.close_button.set_sensitive(not self.snapshot.get('paused_count'));return False
 def render(self,status):
  self.polling=False;self.connected=True;self.snapshot=status
  if self.tray:self.tray.update(status)
  s=status.get('sample') or {};pressure=100*status.get('memory_full_fraction',0)
  self.summary.set_text(f"{format_bytes(s.get('available'))} available of {format_bytes(s.get('total'))}  ·  Memory stalls {pressure:.1f}%  ·  Mode: {status.get('mode','unknown')}  ·  {status.get('paused_count',0)} paused")
  if status.get('capability_errors'):self.message.set_text('Unsupported for intervention: '+'; '.join(status['capability_errors']))
  elif status.get('uninstalling'):self.message.set_text('Uninstall preparation: automatic intervention is disabled. Resolve remaining pauses, then retry Uninstall Completely. Cancel with memory-rescue cancel-uninstall.')
  if status.get('mode')!=self.previous_mode:
   self.auto.set_active(status.get('mode') in ('pause','emergency'));self.emergency.set_active(status.get('mode')=='emergency');self.emergency.set_sensitive(self.auto.get_active());self.previous_mode=status.get('mode')
  paused=status.get('paused_count',0)
  notice=(f'{paused} application(s) paused. Resume them when headroom permits, or Force Quit to release their memory. This window stays open until all pauses are resolved and memory is stable.' if paused else 'Waiting for stable memory: sufficient headroom and low stalls for 10 seconds.' if status.get('dialog_required') and not may_dismiss(status) else 'Closing this window keeps Memory Rescue running in the tray. Use the tray menu to quit.')
  self.recovery.set_text(('SIMULATION — no real applications are affected.\n' if DEMO else '')+notice)
  applications=sorted(status.get('applications',[]),key=lambda a:(not a.get('owned'),-a.get('memory',0)))[:200]
  ids={a['id'] for a in applications}
  for ident in list(self.rows):
   if ident not in ids:self.list.remove(self.rows.pop(ident)['row'])
  for app in applications:self.render_row(app,status)
  self.close_button.set_sensitive(may_dismiss(status))
  events=status.get('events',[]);last=events[-1] if events else None
  estimate='Resume estimates cannot predict future allocations. Applications are resumed one at a time.'
  self.detail.set_text((f"Latest: {last['action']} — {last.get('detail','')}\n" if last else '')+estimate)
  if status.get('dialog_required') and not self.required:self.window.present()
  self.required=bool(status.get('dialog_required'))
  return False
 def render_row(self,app,status):
  ident=app['id'];r=self.rows.get(ident)
  if not r:
   row=Gtk.ListBoxRow();box=Gtk.Box(spacing=16,margin_top=12,margin_bottom=12,margin_start=14,margin_end=14);row.set_child(box)
   text=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,hexpand=True);label=Gtk.Label(xalign=0);label.add_css_class('heading');sub=Gtk.Label(xalign=0,wrap=True);sub.add_css_class('dim-label');text.append(label);text.append(sub);box.append(text)
   buttons=Gtk.Box(spacing=6);box.append(buttons);r={'row':row,'label':label,'sub':sub,'buttons':buttons,'actions':None};self.rows[ident]=r;self.list.append(row)
  state='Paused' if app.get('frozen') else 'Pausing' if app.get('owned') else 'Running'
  r['label'].set_text(f"{app['label']}  ·  {format_bytes(app.get('memory'))} RAM  ·  {format_bytes(app.get('swap'))} swap  ·  {state}")
  extra=(' — '+app.get('reason','') if app.get('reason') else '')
  if app.get('owned'):
   projected=max(0,(status.get('sample') or {}).get('available',0)-app.get('swap',0))
   extra+=f' — If all swapped pages return: ~{format_bytes(projected)} headroom; new allocations excluded.'
  r['sub'].set_text(app['unit']+extra)
  actions=actions_for(app,status)
  if actions!=r['actions']:
   while r['buttons'].get_first_child():r['buttons'].remove(r['buttons'].get_first_child())
   for action in actions:
    b=Gtk.Button(label=LABELS[action]);b.connect('clicked',lambda _,i=ident,a=action:self.act(i,a))
    if action=='force-quit':b.add_css_class('destructive-action')
    r['buttons'].append(b)
   r['actions']=actions
  child=r['buttons'].get_first_child()
  while child:child.set_sensitive(ident not in status.get('pending',[]));child=child.get_next_sibling()
 def confirm(self,title,text,callback):
  dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.WARNING,buttons=Gtk.ButtonsType.CANCEL,text=title,secondary_text=text)
  dialog.add_button('Continue',Gtk.ResponseType.ACCEPT)
  def respond(d,response):
   d.destroy()
   if response==Gtk.ResponseType.ACCEPT:callback()
  dialog.connect('response',respond);dialog.present()
 def act(self,ident,action):
  def perform():
   if DEMO:
    if PREVIEW:
     try:preview_action(self.demo,ident,action,time.monotonic())
     except ValueError as e:self.error(str(e));return
    else:
     app=next(a for a in self.demo['applications'] if a['id']==ident)
     if action=='pause':app['owned']=app['frozen']=True
     elif action=='resume':app['owned']=app['frozen']=False
     elif action=='force-quit':self.demo['applications'].remove(app)
     elif action=='quit':self.demo['quit_at'][ident]=time.monotonic()
     self.demo['paused_count']=sum(a['owned'] for a in self.demo['applications']);self.demo['can_close']=not self.demo['paused_count']
    self.render(self.demo.copy())
   else:self.work(lambda:client.call('Action','(ssb)',(ident,action,False)),lambda _:self.poll())
  if action=='force-quit':self.confirm('Force quit this application?','The entire application group will be terminated. Unsaved work may be lost.',perform)
  else:perform()
 def apply_mode(self,*_):
  mode='emergency' if self.auto.get_active() and self.emergency.get_active() else 'pause' if self.auto.get_active() else 'observe'
  def apply():
   if DEMO:self.demo['mode']=mode;self.render(self.demo.copy())
   else:self.work(lambda:client.call('SetMode','(s)',(mode,),120000),lambda _:self.poll())
  if mode!='observe':self.confirm('Enable automatic intervention?','Any eligible application may be paused.'+(' Emergency mode may force-quit up to two applications and lose unsaved work.' if mode=='emergency' else ''),apply)
  else:apply()
 def close_request(self,*_):
  if not may_dismiss(self.snapshot):self.message.set_text('Resolve all tool-paused applications and wait for stable memory before closing.');return True
  if DEMO:self.quit()
  else:self.work(lambda:client.call('Dismiss'),lambda _:self.window.set_visible(False))
  return True
 def tray_available(self,available):
  if not available:
   self.message.set_text('Tray host unavailable. Memory Rescue is still running; reopen it from the application menu.')
 def preview_recovery(self):
  subprocess.Popen(['/usr/bin/python3',os.path.abspath(__file__),'--recovery-preview'],env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
 def request_quit(self):
  self.window.present()
  if self.quitting:return
  if not self.connected or not may_quit(self.snapshot):
   self.error('Resolve paused applications and pending actions before quitting. If the controller is unavailable, use the recovery CLI.');return
  def perform():
   self.quitting=True
   def job():
    try:client.call('PrepareQuit')
    except Exception as e:
     def failed(message=str(e)):
      self.quitting=False;self.error(message);self.poll();return False
     GLib.idle_add(failed);return
    GLib.idle_add(self.finish_quit)
   threading.Thread(target=job,daemon=True).start()
  self.confirm('Quit Memory Rescue?','Automatic intervention for your user will be disabled. The tray and recovery window will close. The shared controller remains installed. Reopening starts in observation mode.',perform)
 def finish_quit(self):
  if self.tray:self.tray.close()
  self.quit();return False
 def export_logs(self,*_):
  def choose(text):
   dialog=Gtk.FileChooserNative(title='Export Memory Rescue logs',transient_for=self.window,action=Gtk.FileChooserAction.SAVE,accept_label='Save',cancel_label='Cancel');dialog.set_current_name('memory-rescue-events.jsonl')
   def response(d,r):
    if r==Gtk.ResponseType.ACCEPT:
     file=d.get_file();path=file.get_path() if file else None
     if path:
      try:
       with open(path,'w') as f:f.write(text+'\n')
      except OSError as e:self.error(str(e))
    d.destroy()
   dialog.connect('response',response);dialog.show()
  if DEMO:choose('{}')
  else:self.work(lambda:client.call('ExportEvents'),choose)
 def uninstall(self,*_):
  def run():
   if DEMO:self.error('Preview only: nothing is installed.');return
   def job():
    p=subprocess.run(['/usr/bin/pkexec','/usr/bin/memory-rescue-controller','--uninstall'],capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stderr.strip() or 'Uninstall did not complete. Resolve paused applications and retry.')
   self.work(job)
  self.confirm('Uninstall Memory Rescue completely?','New intervention will stop. Resolve all tool-paused applications first. Services, settings, state and owned logs will be removed. Existing system memory configuration is preserved.',run)
 def self_test(self):
  if PREVIEW:
   assert len(self.rows)==3 and not self.close_button.get_sensitive()
   assert self.close_request() is True and self.window.get_visible()
   preview_action(self.demo,'preview:1','force-quit',100)
   self.render(self.demo.copy());assert len(self.rows)==2 and not self.close_button.get_sensitive()
   preview_action(self.demo,'preview:2','resume',101)
   self.render(self.demo.copy());assert not self.close_button.get_sensitive()
   preview_tick(self.demo,111);self.render(self.demo.copy());assert self.close_button.get_sensitive()
   print('Recovery preview self-test passed: paused guard, simulated force quit, resume and stability countdown',flush=True)
   self.quit();return False
  assert self.window and self.rows and len(self.rows)==2
  assert may_dismiss(self.snapshot)
  self.demo['applications'][0]['owned']=self.demo['applications'][0]['frozen']=True;self.demo['paused_count']=1;self.demo['can_close']=False;self.render(self.demo.copy())
  assert not self.close_button.get_sensitive();assert self.close_request() is True
  print('GTK self-test passed: rows, live state update, and paused close guard',flush=True)
  self.quit();return False
if __name__=='__main__':raise SystemExit(Rescue().run(sys.argv))
