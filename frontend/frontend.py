#!/usr/bin/python3
import sys,os,subprocess,threading
os.environ['PYTHONDONTWRITEBYTECODE']='1'
from renderer import apply_renderer, load_renderer, save_renderer

if __name__=='__main__':
 apply_renderer()

import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gio,GLib
from ui_model import format_bytes,actions_for,action_reasons,may_dismiss,may_quit,recovery_text,application_groups,SettingsDraft,home_status,status_warning,TranslatableNotice
import client
from inventory import fresh_inventory, inventory_rows, read_windows
from app_metadata import version, REPOSITORY
from i18n import Translator, load_preference, save_preference
APPLICATION_ID='io.github.memoryrescue.UI'
LABELS={'pause':'Pause','resume':'Resume','quit':'Quit','force-quit':'Force Quit'}
MODE_LABELS={'observe':'Monitoring only','pause':'Automatic pause','emergency':'Emergency force-quit'}
class Rescue(Gtk.Application):
 def __init__(self):
  super().__init__(application_id=APPLICATION_ID,flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
  self.started=False;self.tray_ready=None;self.notice_error=''
  self.connect('activate',self.activate_ui);self.connect('command-line',self.command_line)
  self.connection_error_detail='';self.notice=TranslatableNotice();self.integration_notice_message=TranslatableNotice();self.translator=Translator(load_preference());self._=self.translator.gettext;self.window=None;self.snapshot={};self.polling=False;self.rows={};self.previous_mode=None;self.required=False;self.tray=None;self.connected=False;self.quitting=False;self.settings=SettingsDraft();self.updating_controls=False;self.applying=False;self.session_id=None;self.main_limit=100;self.other_limit=100;self.status_generation=0;self.lifecycle=threading.Lock();self.workspace=None;self.integration=(True,None,None);self.integration_polling=False;self.integration_action=False;self.integration_setup_attempted=False;self.integration_restore_attempted=False;self.integration_controller=None;self.integration_error='';self.integration_retries={'setup':0,'restore':0}
 def command_line(self,app,cmd):
  arguments=cmd.get_arguments()
  if any(a not in ('--background','--show') for a in arguments[1:]):
   cmd.printerr_literal('Supported options: --background, --show\n');return 2
  self.activate()
  if '--background' not in arguments or '--show' in arguments:self.present_window()
  return 0
 def activate_ui(self,*_):
  if self.started:return
  self.started=True
  self.hold()
  try:
   from workspace import WorkspacePublisher
   self.workspace=WorkspacePublisher()
  except Exception as e:self.set_message('Workspace integration unavailable: {error}',error=str(e))
  try:
   from tray import Tray
   self.tray=Tray(self.present_window,self.request_quit,self.tray_available,self._)
  except Exception as e:self.set_message('Tray unavailable: {error}',error=str(e))
  self.poll();GLib.timeout_add(1000,self.poll);self.poll_integration();GLib.timeout_add_seconds(10,self.poll_integration)
 def present_window(self):
  self.build_window()
  if self.connected:self.render(self.snapshot,refresh=True)
  self.window.present()
  self.poll()
 def build_window(self):
  if self.window:return
  self.window=Gtk.ApplicationWindow(application=self,title='Memory Rescue')
  self.window.set_icon_name('io.github.memoryrescue');self.window.set_default_size(950,700);self.window.connect('close-request',self.close_request)
  outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=16,margin_bottom=16,margin_start=20,margin_end=20);self.window.set_child(outer)
  header=Gtk.Box(spacing=10);title=Gtk.Label(label='Memory Rescue',xalign=0,hexpand=True);title.add_css_class('title-1');header.append(title)
  self.home_button=Gtk.ToggleButton(label='Home');self.home_button.connect('toggled',lambda button:button.get_active() and self.pages.set_visible_child_name('home'));header.append(self.home_button)
  self.settings_button=Gtk.ToggleButton(label='Settings');self.settings_button.set_group(self.home_button);self.settings_button.connect('toggled',lambda button:button.get_active() and self.pages.set_visible_child_name('settings'));header.append(self.settings_button);self.about_button=Gtk.Button(label='About');self.about_button.connect('clicked',self.show_about);header.append(self.about_button);outer.append(header)
  notice_style=Gtk.CssProvider();notice_style.load_from_data(b'frame.important-notice { background-color: rgba(220, 148, 26, 0.20); border: 1px solid rgb(204, 133, 13); border-left: 6px solid rgb(242, 178, 48); border-radius: 8px; } frame.important-notice > border { border: none; }')
  self.notice_style=notice_style
  Gtk.StyleContext.add_provider_for_display(self.window.get_display(),notice_style,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
  self.notice_panel=Gtk.Frame();self.notice_panel.add_css_class('important-notice');self.notice_panel.set_visible(False);outer.append(self.notice_panel)
  notice=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6,margin_top=12,margin_bottom=12,margin_start=14,margin_end=14);self.notice_panel.set_child(notice)
  notice_heading=Gtk.Box(spacing=8);notice.append(notice_heading)
  notice_icon=Gtk.Image.new_from_icon_name('dialog-warning-symbolic');notice_icon.add_css_class('warning');notice_heading.append(notice_icon)
  self.notice_title=Gtk.Label(label='Important information',xalign=0);self.notice_title.add_css_class('heading');notice_heading.append(self.notice_title)
  self.warning=Gtk.Label(xalign=0,wrap=True);self.warning.set_visible(False);notice.append(self.warning)
  self.message=Gtk.Label(xalign=0,wrap=True);self.message.set_visible(False);notice.append(self.message)
  self.tray_notice=Gtk.Label(xalign=0,wrap=True);self.tray_notice.set_visible(False);notice.append(self.tray_notice);self.tray_notice.connect('notify::label',self.update_notice)
  self.warning.connect('notify::label',self.update_notice);self.message.connect('notify::label',self.update_notice)
  self.pages=Gtk.Stack(vexpand=True);outer.append(self.pages)
  home=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_bottom=12)
  self.summary=Gtk.Label(label='Connecting to controller…',xalign=0,wrap=True);self.summary.add_css_class('heading');home.append(self.summary)
  panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,margin_top=6,margin_bottom=6);self.recovery_panel=panel
  self.recovery_title=Gtk.Label(label='Memory recovery',xalign=0);self.recovery_title.add_css_class('heading');panel.append(self.recovery_title)
  self.recovery_hint=Gtk.Label(label='This window can be hidden once the steps below are complete and memory is stable.',xalign=0,wrap=True);panel.append(self.recovery_hint)
  self.recovery=Gtk.Label(xalign=0,wrap=True);panel.append(self.recovery)
  self.stability=Gtk.ProgressBar();panel.append(self.stability);home.append(panel)
  self.list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
  self.list.set_sort_func(self.sort_rows)
  self.other_list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE);self.other_list.set_sort_func(self.sort_rows)
  self.other=Gtk.Expander(label='Other processes — no available actions (0)',expanded=False);self.other.connect('notify::expanded',lambda *_:self.render_lists(self.snapshot))
  other_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8);other_box.append(self.other_list)
  self.more_other=Gtk.Button(label='Show more processes');self.more_other.connect('clicked',lambda *_:self.load_more(False));other_box.append(self.more_other);self.other.set_child(other_box)
  self.more_main=Gtk.Button(label='Show more applications');self.more_main.connect('clicked',lambda *_:self.load_more(True))
  list_title=Gtk.Label(label='Applications',xalign=0);list_title.add_css_class('heading');home.append(list_title)
  self.inventory_notice=Gtk.Label(xalign=0,wrap=True);self.inventory_notice.add_css_class('dim-label');home.append(self.inventory_notice)
  home.append(self.list);home.append(self.more_main);home.append(self.other)
  scroll=Gtk.ScrolledWindow(vexpand=True);scroll.set_child(home);self.pages.add_named(scroll,'home')
  settings=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=8,margin_bottom=12)
  heading=Gtk.Label(label='Settings',xalign=0);heading.add_css_class('title-2');settings.append(heading)
  intro=Gtk.Label(label='Choose what Memory Rescue may do when memory is under pressure.',xalign=0,wrap=True);settings.append(intro)
  self.auto=Gtk.CheckButton(label='Automatically pause applications');self.emergency=Gtk.CheckButton(label='Allow emergency force-quit (up to two apps)');self.auto.connect('toggled',lambda *_:self.emergency.set_sensitive(self.auto.get_active() and not self.applying));settings.append(self.auto);settings.append(self.emergency)
  self.auto.connect('toggled',self.settings_changed);self.emergency.connect('toggled',self.settings_changed)
  helptext=Gtk.Label(label='Pausing stops activity but does not free memory by itself. Force-quitting may cause unsaved work to be lost. All eligible applications use the same policy.',xalign=0,wrap=True);helptext.add_css_class('dim-label');settings.append(helptext)
  self.settings_label=Gtk.Label(xalign=0,wrap=True);settings.append(self.settings_label)
  self.apply_button=Gtk.Button(label='Apply settings',halign=Gtk.Align.START);self.apply_button.connect('clicked',self.apply_mode);settings.append(self.apply_button)
  settings_scroll=Gtk.ScrolledWindow(vexpand=True);settings_scroll.set_child(settings);self.pages.add_named(settings_scroll,'settings')
  language_row=Gtk.Box(spacing=10);settings.insert_child_after(language_row,heading)
  self.language_label=Gtk.Label(xalign=0);language_row.append(self.language_label)
  self.language_options=Gtk.StringList.new([self._('System'),self._('English'),self._('Português (Brasil)')]);self.language_select=Gtk.DropDown(model=self.language_options);language_row.append(self.language_select)
  self.language_select.set_selected(('system','en','pt_BR').index(self.translator.preference));self.language_select.connect('notify::selected',self.language_changed)
  renderer_widget=Gtk.Box(spacing=10)
  self.renderer_label=Gtk.Label(xalign=0)
  renderer_widget.append(self.renderer_label)
  self.renderer_options=Gtk.StringList.new([self._('Automatic'),self._('Cairo (low memory)')])
  self.renderer_select=Gtk.DropDown(model=self.renderer_options)
  self.renderer_select.set_selected(('auto','cairo').index(load_renderer()))
  self.renderer_select.connect('notify::selected',self.renderer_changed)
  renderer_widget.append(self.renderer_select)
  settings.insert_child_after(renderer_widget,language_row)
  self.renderer_hint=Gtk.Label(xalign=0,wrap=True)
  self.renderer_hint.add_css_class('dim-label')
  settings.insert_child_after(self.renderer_hint,renderer_widget)
  self.pages.connect('notify::visible-child-name',self.sync_navigation);self.home_button.set_active(True)
  self.integration_notice=Gtk.Label(xalign=0,wrap=True);self.integration_notice.add_css_class('dim-label');self.integration_notice.connect('notify::label',lambda label,*_:label.set_visible(bool(label.get_text())));self.integration_notice.set_visible(False);home.insert_child_after(self.integration_notice,self.summary)
  self.maintenance=Gtk.Expander(label='Diagnostics and maintenance');settings.append(self.maintenance)
  maintenance_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10,margin_top=8);self.maintenance.set_child(maintenance_box)
  self.integration_label=Gtk.Label(label='Checking workspace integration…',xalign=0,wrap=True);self.integration_label.add_css_class('dim-label');maintenance_box.append(self.integration_label)
  self.detail=Gtk.Label(xalign=0,wrap=True);self.detail.add_css_class('dim-label');maintenance_box.append(self.detail)
  export=Gtk.Button(label='Export logs',halign=Gtk.Align.START);export.connect('clicked',self.export_logs);maintenance_box.append(export)
  uninstall=Gtk.Button(label='Uninstall Completely',halign=Gtk.Align.START);uninstall.connect('clicked',self.uninstall);maintenance_box.append(uninstall)
  self.translatable_labels=[(self.home_button,'Home'),(self.about_button,'About'),(self.settings_button,'Settings'),(self.notice_title,'Important information'),(self.recovery_title,'Memory recovery'),(self.recovery_hint,'This window can be hidden once the steps below are complete and memory is stable.'),(list_title,'Applications'),(heading,'Settings'),(intro,'Choose what Memory Rescue may do when memory is under pressure.'),(self.auto,'Automatically pause applications'),(self.emergency,'Allow emergency force-quit (up to two apps)'),(helptext,'Pausing stops activity but does not free memory by itself. Force-quitting may cause unsaved work to be lost. All eligible applications use the same policy.'),(self.apply_button,'Apply settings'),(self.language_label,'Language'),(self.maintenance,'Diagnostics and maintenance'),(export,'Export logs'),(uninstall,'Uninstall Completely')]
  bottom=Gtk.Box(spacing=10);spacer=Gtk.Box(hexpand=True);bottom.append(spacer);self.close_button=Gtk.Button(label='Hide window');self.close_button.connect('clicked',lambda *_:self.close_request());bottom.append(self.close_button);outer.append(bottom)
  self.translatable_labels.extend([
   (self.close_button,'Hide window'),(self.renderer_label,'Renderer'),
   (self.renderer_hint,'Renderer changes take effect after restarting the interface.'),
  ]);self.refresh_language(render_status=False)
  if self.notice_error:self.message.set_text(self.notice_error)
  if self.tray_ready is not None:self.tray_available(self.tray_ready)
  self.updating_controls=True
  self.auto.set_active(self.settings.mode!='observe')
  self.emergency.set_active(self.settings.mode=='emergency')
  self.auto.set_sensitive(not self.applying)
  self.emergency.set_sensitive(self.auto.get_active() and not self.applying)
  self.updating_controls=False
  self.update_settings_label()
 def renderer_changed(self,*_):
  selected=self.renderer_select.get_selected()
  if selected>1:return
  preference=('auto','cairo')[selected]
  if preference==load_renderer():return
  try:save_renderer(preference)
  except OSError as e:
   self.renderer_select.handler_block_by_func(self.renderer_changed)
   self.renderer_select.set_selected(('auto','cairo').index(load_renderer()))
   self.renderer_select.handler_unblock_by_func(self.renderer_changed)
   self.set_message('Renderer preference could not be saved: {error}',error=str(e))
 def language_changed(self,*_):
  choices=('system','en','pt_BR');selected=self.language_select.get_selected()
  if selected>=len(choices):return
  preference=choices[selected]
  if preference==self.translator.preference:return
  try:save_preference(preference)
  except OSError as e:
   self.language_select.handler_block_by_func(self.language_changed)
   self.language_select.set_selected(choices.index(self.translator.preference))
   self.language_select.handler_unblock_by_func(self.language_changed)
   self.set_message('Language preference could not be saved: {error}',error=str(e));return
  self.translator.set_language(preference);self.refresh_language()
 def refresh_language(self,render_status=True):
  for widget,text in self.translatable_labels:widget.set_label(self._(text))
  selected=self.language_select.get_selected()
  self.language_select.handler_block_by_func(self.language_changed)
  self.language_options.splice(0,self.language_options.get_n_items(),[self._('System'),self._('English'),self._('Português (Brasil)')])
  self.language_select.set_selected(selected)
  self.language_select.handler_unblock_by_func(self.language_changed)
  renderer_selected=self.renderer_select.get_selected()
  self.renderer_select.handler_block_by_func(self.renderer_changed)
  self.renderer_options.splice(0,2,[self._('Automatic'),self._('Cairo (low memory)')])
  self.renderer_select.set_selected(renderer_selected)
  self.renderer_select.handler_unblock_by_func(self.renderer_changed)
  if self.tray:self.tray.language_changed()
  if self.notice.key is not None:self.message.set_text(self.notice.render(self._))
  if self.tray_notice.get_text():self.tray_notice.set_text(self._('Tray host unavailable. Memory Rescue is still running; reopen it from the application menu.'))
  if self.connected and render_status:self.render(self.snapshot,refresh=True)
  else:
   self.update_integration();self.summary.set_text(self._('Connecting to controller…'));self.warning.set_text(status_warning({},False,self._)+(' '+self.connection_error_detail if self.connection_error_detail else ''));self.recovery.set_text(recovery_text(self.snapshot,False,self._)[0]);self.render_lists(self.snapshot)
 def update_notice(self,*_):
  self.warning.set_visible(bool(self.warning.get_text()))
  self.message.set_visible(bool(self.message.get_text()))
  self.tray_notice.set_visible(bool(self.tray_notice.get_text()))
  self.notice_panel.set_visible(bool(self.warning.get_text() or self.message.get_text() or self.tray_notice.get_text()))
 def sync_navigation(self,*_):
  page=self.pages.get_visible_child_name()
  if page=='home':self.home_button.set_active(True)
  elif page=='settings':self.settings_button.set_active(True)
 def update_integration(self):
  if self.window is None:return
  from workspace import integration_message
  text=integration_message(*self.integration,self.connected,self._)
  notice=self.integration_notice_message
  integration_error=self._(notice.key,**{**notice.params,'operation':self._(notice.params['operation'])}) if notice.key else self.integration_error
  if integration_error:text+=' '+integration_error
  self.integration_label.set_text(text)
  self.integration_notice.set_text(text if self.connected and (integration_error or self.integration[2] != 101) else '')
 def poll_integration(self):
  if self.integration_polling:return True
  self.integration_polling=True
  def complete(value):
   self.integration=value;self.integration_polling=False;self.update_integration()
  from workspace import read_integration_status
  self.work(read_integration_status,complete)
  return True
 def manage_extension(self,status):
  if self.integration_action or self.quitting or not status.get('active_session'):return
  uninstalling=status.get('uninstalling',False);record=status.get('extension_record')
  if uninstalling:
   if status.get('upgrading'):return
   if not record or status.get('paused_count') or status.get('pending') or self.integration_restore_attempted:return
   self.integration_restore_attempted=True;operation='restore'
  else:
   self.integration_restore_attempted=False;self.integration_retries['restore']=0
   if self.integration_setup_attempted:return
   self.integration_setup_attempted=True;operation='setup'
  self.integration_action=True
  def job():
   try:
    from extension_control import setup,restore
    result=restore(client,record) if operation=='restore' else setup(client,record)
    def complete():
     self.integration_action=False;self.integration_retries[operation]=0;self.integration_error='';self.integration_notice_message.clear();self.update_integration()
     if operation=='restore':self.set_message('Workspace extension settings restored. Retry Uninstall Completely.')
     self.poll_integration();return False
    GLib.idle_add(complete)
   except Exception as e:
    def failed(message=str(e)):
     self.integration_action=False;self.integration_notice_message.set('Workspace integration {operation} failed: {error}',operation=operation,error=message);self.update_integration()
     if self.integration_retries[operation]<3:
      self.integration_retries[operation]+=1
      def retry():
       if operation=='setup':self.integration_setup_attempted=False
       else:self.integration_restore_attempted=False
       return False
      GLib.timeout_add_seconds(10,retry)
     return False
    GLib.idle_add(failed)
  threading.Thread(target=job,daemon=True).start()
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
 def set_message(self,key,**params):
  self.notice_error=''
  self.notice.set(key,**params)
  if self.window:self.message.set_text(self.notice.render(self._))
 def error(self,text):
  self.notice.clear();self.notice_error=text
  if self.window:self.message.set_text(text)
  return False
 def read_status(self):
  with self.lifecycle:
   result=client.status()
   ident=result.get('controller_id')
   if not self.quitting and ident and ident!=self.session_id and result.get('active_session') and not result.get('uninstalling'):
    client.call('ActivateSession');self.session_id=ident;result=client.status()
   return result
 def prepare_exit(self):
  with self.lifecycle:client.call('PrepareQuit')
 def deliver_status(self,result,generation):
  if generation!=self.status_generation:self.polling=False;return False
  return self.render(result)
 def poll(self):
  if self.polling:return True
  self.polling=True;generation=self.status_generation
  visible=self.window is not None and self.window.get_visible()
  def job():
   try:
    result=self.read_status()
    if visible or result.get('dialog_required'):
     result['window_inventory']=read_windows()
    GLib.idle_add(self.deliver_status,result,generation)
   except Exception as e:GLib.idle_add(self.connection_error,str(e))
  threading.Thread(target=job,daemon=True).start();return True
 def connection_error(self,text):
  self.polling=False;self.connected=False;self.connection_error_detail=text
  self.update_integration()
  if self.workspace:self.workspace.disconnect()
  if self.tray:self.tray.update(self.snapshot,False)
  if self.window is None:return False
  self.render_lists(self.snapshot)
  self.warning.set_text(status_warning({},False,self._)+' '+text);self.close_button.set_sensitive(False);self.recovery.set_text(recovery_text(self.snapshot,False,self._)[0]);self.stability.set_fraction(0);self.apply_button.set_sensitive(False);return False
 def render(self,status,refresh=False):
  if not refresh:self.polling=False
  self.connected=True;self.snapshot=status
  if status.get('controller_id') and self.integration_controller!=status['controller_id']:
   self.integration_controller=status['controller_id'];self.integration_setup_attempted=False;self.integration_restore_attempted=False;self.integration_retries={'setup':0,'restore':0}
  self.manage_extension(status)
  if self.workspace:self.workspace.update(status)
  if self.tray:self.tray.update(status)
  mandatory=bool(status.get('dialog_required') and status.get('can_close') is not True)
  if self.window is None:
   if not mandatory:return False
   self.build_window()
  self.update_integration()
  s=status.get('sample') or {};pressure=100*status.get('memory_full_fraction',0)
  self.summary.set_text(self._('{available} available of {total}  ·  {status}  ·  {count} paused',available=format_bytes(s.get('available')),total=format_bytes(s.get('total')),status=home_status(status,self._),count=status.get('paused_count',0)))
  self.warning.set_text(status_warning(status,True,self._))
  self.settings.receive(status.get('configured_mode',status.get('mode','observe')))
  self.updating_controls=True
  self.auto.set_active(self.settings.mode in ('pause','emergency'));self.emergency.set_active(self.settings.mode=='emergency');self.emergency.set_sensitive(self.auto.get_active() and not self.applying);self.auto.set_sensitive(not self.applying)
  self.updating_controls=False;self.update_settings_label()
  text,progress=recovery_text(status,True,self._);self.recovery.set_text(text);self.stability.set_fraction(progress);self.stability.set_visible('stability' in (status.get('recovery') or {}).get('blockers',[]));self.recovery_panel.set_visible(bool(status.get('dialog_required') or status.get('paused_count')))
  self.render_lists(status)
  self.close_button.set_sensitive(may_dismiss(status))
  events=status.get('events',[]);last=events[-1] if events else None
  estimate=self._('Resume estimates cannot predict future allocations. Applications are resumed one at a time.')
  self.detail.set_text((self._('Latest: {action} — {detail}\n',action=last['action'],detail=last.get('detail','')) if last else '')+self._('Memory stalls: {pressure:.1f}%\n',pressure=pressure)+estimate)
  mandatory=bool(status.get('dialog_required') and status.get('can_close') is not True)
  self.recovery_hint.set_visible(mandatory)
  self.settings_button.set_sensitive(not mandatory)
  if mandatory and not self.required:
   self.pages.set_visible_child_name('home');self.window.present()
  self.required=mandatory
  return False
 def sort_rows(self,a,b):
  ka=(not a.owned,not a.is_window,-a.memory,a.ident);kb=(not b.owned,not b.is_window,-b.memory,b.ident)
  return (ka>kb)-(ka<kb)
 def load_more(self,main):
  if main:self.main_limit+=100
  else:self.other_limit+=100
  self.render_lists(self.snapshot)
 def render_lists(self,status):
  groups=status.get('applications',[])
  inventory=fresh_inventory(status.get('window_inventory')) if self.connected else None
  if inventory is None:
   main,other=application_groups(groups,status)
   self.other.set_label(self._('Other processes — no available actions ({count})',count=len(other)))
   inventory_notice=self._('Showing process groups. The GNOME window inventory is unavailable.')
  else:
   main,unused=inventory_rows(groups,inventory)
   recovery,other=application_groups(unused,status)
   main.extend(group for group in recovery if group.get('owned'))
   other.extend(group for group in recovery if not group.get('owned'))
   other.sort(key=lambda group:(-group.get('memory',0),group['id']))
   self.other.set_label(self._('Other process groups ({count})',count=len(other)))
   inventory_notice=self._('The window inventory is incomplete. Review process groups for actions.') if inventory['truncated'] else ''
  self.inventory_notice.set_text(inventory_notice)
  self.inventory_notice.set_visible(bool(inventory_notice))
  main.sort(key=lambda app:(not app.get('owned'),app.get('window_count') is None,-app.get('memory',0),app['id']))
  focus=self.window.get_focus()
  focused_row=focus.get_ancestor(Gtk.ListBoxRow) if focus else None
  focused_id=getattr(focused_row,'ident',None)
  shown=main[:self.main_limit];ids={a['id'] for a in shown}
  shown += [a for a in main if (a.get('owned') or a['id']==focused_id) and a['id'] not in ids]
  targets=[(a,self.list) for a in shown]
  if self.other.get_expanded():
   shown_other=other[:self.other_limit]
   other_ids={a['id'] for a in shown_other}
   shown_other += [a for a in other if a['id']==focused_id and a['id'] not in other_ids]
   targets += [(a,self.other_list) for a in shown_other]
  wanted={a['id'] for a,_ in targets}
  # Retain existing collapsed rows for expansion/focus stability, but drop exited groups.
  all_ids={a['id'] for a in main+other}
  for ident in list(self.rows):
   row=self.rows[ident]['row'];parent=row.get_parent()
   if ident not in wanted and (parent==self.list or self.other.get_expanded() or ident not in all_ids):
    parent.remove(row);del self.rows[ident]
  for app,target in targets:self.render_row(app,status,target)
  self.list.invalidate_sort();self.other_list.invalidate_sort()
  self.more_main.set_visible(len(shown)<len(main));self.more_main.set_label(self._('Show more applications ({count} remaining)',count=len(main)-len(shown)))
  self.more_other.set_visible(self.other_limit<len(other));self.more_other.set_label(self._('Show more processes ({count} remaining)',count=max(0,len(other)-self.other_limit)))
 def render_row(self,app,status,target):
  ident=app['id'];r=self.rows.get(ident)
  if not r:
   row=Gtk.ListBoxRow();row.memory=app.get('memory',0);row.ident=ident;row.owned=bool(app.get('owned'));row.is_window='window_count' in app
   box=Gtk.Box(spacing=12,margin_top=5,margin_bottom=5,margin_start=4,margin_end=4);row.set_child(box)
   label=Gtk.Label(xalign=0,wrap=True);label.add_css_class('heading')
   details=Gtk.Expander(hexpand=True);details.set_label_widget(label);box.append(details)
   sub=Gtk.Label(xalign=0,wrap=True,selectable=True,margin_top=6,margin_start=18);sub.add_css_class('dim-label');details.set_child(sub)
   buttons=Gtk.Box(spacing=6,valign=Gtk.Align.START);box.append(buttons)
   r={'row':row,'label':label,'sub':sub,'details':details,'buttons':buttons,'actions':None};self.rows[ident]=r;target.append(row)
  row=r['row'];row.memory=app.get('memory',0);row.ident=ident;row.owned=bool(app.get('owned'))
  if row.get_parent()!=target:
   row.get_parent().remove(row);target.append(row)
  state=self._('Paused' if app.get('frozen') else 'Pausing' if app.get('owned') else 'Running')
  name=app.get('label') or self._('Unidentified window')
  if app.get('window_class'):
   name=self._('{name} ({window_class})',name=name,window_class=app['window_class'])
  if 'window_count' in app:
   count=app['window_count']
   windows=self._('{count} window' if count==1 else '{count} windows',count=count)
   title=self._('{name}  ·  {windows}',name=name,windows=windows)
   if 'memory' in app:
    title=self._('{title}  ·  {memory} in scope  ·  {state}',title=title,memory=format_bytes(app['memory']),state=state)
  else:
   title=self._('{name}  ·  {memory} memory  ·  {state}',name=name,memory=format_bytes(app.get('memory')),state=state)
  r['label'].set_text(title)
  reasons={
   'shared_scope':'Shared service/session group; not an isolated application scope',
   'empty_or_mixed_credentials':'Empty or mixed-credential scope',
   'membership_unavailable':'Membership could not be fully inspected',
   'recovery_awaiting_reconciliation':'Recovery record awaiting scope reconciliation',
   'frozen_externally':'Frozen outside Memory Rescue',
   'inventory_unmatched':'No matching controller group for this window.',
   'inventory_ambiguous':'The windows share a group or span several groups. Review the process groups for available actions.',
   'inventory_partial':'Some windows have no unique matching group. Review the process groups for available actions.',
   'inventory_unidentified':'GNOME could not identify this application. Review the process groups for available actions.',
   'inventory_incomplete':'The window inventory is incomplete. Review the process groups for available actions.',
  }
  code=app.get('reason_code')
  details=[]
  if 'unit' in app:
   details.append(self._('Scope: {scope}\nSwap: {swap}',scope=app['unit'],swap=format_bytes(app.get('swap'))))
   details.append(self._('Actions affect this scope and can affect several windows or documents.'))
  if app.get('observed_units'):
   details.append(self._('Observed groups: {groups}',groups=', '.join(app['observed_units'])))
  reason=self._(reasons[code]) if code in reasons else app.get('reason')
  if reason:details.append(reason)
  if app.get('owned'):
   projected=max(0,(status.get('sample') or {}).get('available',0)-app.get('swap',0))
   details.append(self._('If all swapped pages return: ~{amount} headroom; new allocations excluded.',amount=format_bytes(projected)))
  actions=actions_for(app,status)
  unavailable=action_reasons(app,status,self.connected)
  by_reason={}
  for action,reason in unavailable.items():
   by_reason.setdefault(reason,[]).append(self._(LABELS[action]))
  for reason,labels in by_reason.items():
   details.append(self._('{action}: {reason}',action=', '.join(labels),reason=self._(reason)))
  if 'quit' in actions and 'quit' not in unavailable:
   details.append(self._('Quit asks the application to close. The application handles any save prompt.'))
  r['sub'].set_text('\n'.join(details))
  if actions!=r['actions']:
   while r['buttons'].get_first_child():r['buttons'].remove(r['buttons'].get_first_child())
   for action in actions:
    b=Gtk.Button(label=self._(LABELS[action]));b.connect('clicked',lambda _,i=ident,a=action:self.act(i,a))
    if action=='force-quit':b.add_css_class('destructive-action')
    r['buttons'].append(b)
   r['actions']=actions
  child=r['buttons'].get_first_child()
  for action in actions:
   child.set_label(self._(LABELS[action]))
   reason=unavailable.get(action)
   child.set_sensitive(reason is None)
   child.set_tooltip_text(self._(reason) if reason else None)
   child=child.get_next_sibling()
 def confirm(self,title,text,callback):
  dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,destroy_with_parent=True,message_type=Gtk.MessageType.WARNING,buttons=Gtk.ButtonsType.CANCEL,text=title,secondary_text=text)
  dialog.add_button(self._('Continue'),Gtk.ResponseType.ACCEPT)
  def respond(d,response):
   d.destroy()
   if response==Gtk.ResponseType.ACCEPT:callback()
  dialog.connect('response',respond);dialog.present()
 def act(self,ident,action):
  def perform():
   def job():
    with self.lifecycle:
     if self.quitting:raise RuntimeError('Memory Rescue is quitting')
     return client.call('Action','(ssb)',(ident,action,False))
   self.work(job,lambda _:self.poll())
  if action=='force-quit':self.confirm(self._('Force quit this application?'),self._('The entire application group will be terminated. Unsaved work may be lost.'),perform)
  else:perform()
 def settings_changed(self,*_):
  if self.updating_controls:return
  mode='emergency' if self.auto.get_active() and self.emergency.get_active() else 'pause' if self.auto.get_active() else 'observe'
  self.settings.edit(mode);self.update_settings_label()
 def update_settings_label(self):
  saved=self.settings.configured or 'observe';effective=self.snapshot.get('effective_mode',self.snapshot.get('mode','observe'))
  state=self._('Suspended until reopened') if self.snapshot.get('suspended') else self._('Active: {mode}',mode=self._(MODE_LABELS.get(effective, effective)))
  prefix=self._('Saving…' if self.applying else 'Unsaved changes' if self.settings.dirty else 'Saved for future sessions')
  self.settings_label.set_text(self._('{prefix} · Saved: {mode} · {state}',prefix=prefix,mode=self._(MODE_LABELS.get(saved, saved)),state=state))
  self.apply_button.set_sensitive(self.connected and not self.applying and (self.settings.dirty or bool(self.snapshot.get('suspended'))))
 def apply_mode(self,*_):
  if self.applying or self.quitting:return
  mode=self.settings.mode
  def apply():
   self.applying=True;self.auto.set_sensitive(False);self.emergency.set_sensitive(False);self.update_settings_label()
   def job():
    try:
     with self.lifecycle:
      if self.quitting:raise RuntimeError('Memory Rescue is quitting')
      client.call('SetMode','(s)',(mode,),120000)
    except Exception as e:
     GLib.idle_add(self.settings_failed,str(e));return
    GLib.idle_add(self.settings_saved,mode)
   threading.Thread(target=job,daemon=True).start()
  if mode!='observe':self.confirm(self._('Enable automatic intervention?'),self._('Any eligible application may be paused.')+(self._(' Emergency mode may force-quit up to two applications and lose unsaved work.') if mode=='emergency' else ''),apply)
  else:apply()
 def settings_failed(self,text):
  self.applying=False;self.set_message('Settings were not saved: {error}',error=text)
  if self.window is None:return False
  self.auto.set_sensitive(True);self.emergency.set_sensitive(self.auto.get_active());self.update_settings_label();return False
 def settings_saved(self,mode):
  self.status_generation+=1
  self.applying=False;self.settings.saved(mode);self.notice.clear();self.notice_error=''
  if self.window is None:
   self.poll();return False
  self.message.set_text('');self.auto.set_sensitive(True);self.emergency.set_sensitive(self.auto.get_active());self.update_settings_label();self.poll();return False
 def close_request(self,*_):
  if not may_dismiss(self.snapshot):self.set_message('Resolve all tool-paused applications and wait for stable memory before hiding the window.');return True
  self.work(lambda:client.call('Dismiss'),lambda _:self.hide_window() if may_dismiss(self.snapshot) else None)
  return True
 def hide_window(self):
  if self.window is None:return
  window=self.window
  self.window=None
  self.required=False
  Gtk.StyleContext.remove_provider_for_display(window.get_display(),self.notice_style)
  window.destroy()
  self.rows.clear()
  self.translatable_labels.clear()
  self.summary=self.recovery_panel=self.recovery=self.stability=self.integration_notice=None
  self.home_button=self.settings_button=self.about_button=self.notice_panel=self.notice_title=None
  self.warning=self.message=self.tray_notice=self.pages=self.recovery_title=self.recovery_hint=None
  self.list=self.other_list=self.other=self.more_main=self.more_other=self.inventory_notice=None
  self.auto=self.emergency=self.settings_label=self.apply_button=self.language_label=None
  self.language_options=self.language_select=self.renderer_label=self.renderer_options=None
  self.renderer_select=self.renderer_hint=self.maintenance=self.integration_label=None
  self.detail=self.close_button=self.notice_style=None
 def show_about(self,*_):
  dialog=Gtk.Window(title=self._('About Memory Rescue'),transient_for=self.window,modal=True,destroy_with_parent=True,resizable=False)
  dialog.set_icon_name('io.github.memoryrescue')
  box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10,margin_top=24,margin_bottom=24,margin_start=32,margin_end=32);dialog.set_child(box)
  icon=Gtk.Image.new_from_icon_name('io.github.memoryrescue');icon.set_pixel_size(96);box.append(icon)
  title=Gtk.Label(label='Memory Rescue');title.add_css_class('title-1');box.append(title)
  box.append(Gtk.Label(label=version()))
  box.append(Gtk.Label(label=self._('Developer')))
  box.append(Gtk.Label(label='Italo (italomlp)'))
  box.append(Gtk.LinkButton.new_with_label(REPOSITORY,self._('Project website')))
  close=Gtk.Button(label=self._('Close'));close.connect('clicked',lambda *_:dialog.close());box.append(close)
  dialog.present()
 def tray_available(self,available):
  self.tray_ready=available
  if self.window is None:return
  self.tray_notice.set_text('' if available else self._('Tray host unavailable. Memory Rescue is still running; reopen it from the application menu.'))
 def request_quit(self):
  if self.quitting:return
  self.present_window()
  if self.required:self.set_message('Finish memory recovery before quitting Memory Rescue.');return
  if self.applying:self.set_message('Wait for settings to finish saving before quitting.');return
  if not self.connected or not may_quit(self.snapshot):
   self.set_message('Resolve paused applications and pending actions before quitting. If the controller is unavailable, use the recovery CLI.');return
  def perform():
   self.quitting=True;self.status_generation+=1
   def job():
    try:self.prepare_exit()
    except Exception as e:
     def failed(message=str(e)):
      self.quitting=False;self.error(message);self.poll();return False
     GLib.idle_add(failed);return
    GLib.idle_add(self.finish_quit)
   threading.Thread(target=job,daemon=True).start()
  self.confirm(self._('Quit Memory Rescue?'),self._('Automatic intervention for your user will be suspended. Your saved mode and thresholds will be restored when you reopen Memory Rescue or sign in again. Resolve any paused applications before quitting.'),perform)
 def finish_quit(self):
  if self.tray:self.tray.close()
  if self.workspace:self.workspace.close()
  self.quit();return False
 def export_logs(self,*_):
  def choose(text):
   if self.window is None:return
   dialog=Gtk.FileChooserNative(title=self._('Export Memory Rescue logs'),transient_for=self.window,action=Gtk.FileChooserAction.SAVE,accept_label=self._('Save'),cancel_label=self._('Cancel'));dialog.set_current_name('memory-rescue-events.jsonl')
   def response(d,r):
    if r==Gtk.ResponseType.ACCEPT:
     file=d.get_file();path=file.get_path() if file else None
     if path:
      try:
       with open(path,'w') as f:f.write(text+'\n')
      except OSError as e:self.error(str(e))
    d.destroy()
   dialog.connect('response',response);dialog.show()
  self.work(lambda:client.call('ExportEvents'),choose)
 def uninstall(self,*_):
  def run():
   def job():
    p=subprocess.run(['/usr/bin/pkexec','/usr/bin/memory-rescue-controller','--uninstall'],capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stderr.strip() or 'Uninstall did not complete. Resolve paused applications and retry.')
   self.work(job)
  self.confirm(self._('Uninstall Memory Rescue completely?'),self._('New intervention will stop. Resolve all tool-paused applications first. Services, settings, state and owned logs will be removed. Existing system memory configuration is preserved.'),run)
if __name__=='__main__':
 # GDK uses the program name for X11 WM_CLASS. Match the desktop entry's StartupWMClass.
 GLib.set_prgname(APPLICATION_ID)
 raise SystemExit(Rescue().run(sys.argv))
