"""StatusNotifierItem + DBusMenu on the existing GTK4/Gio main loop.

No GTK3/AppIndicator bindings or helper process are needed. The desktop must
provide a StatusNotifierWatcher (Ubuntu's AppIndicator extension does).
"""
from gi.repository import Gio,GLib
from ui_model import tray_summary

ITEM_XML='''<node><interface name="org.kde.StatusNotifierItem">
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
<property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="IconName" type="s" access="read"/><property name="AttentionIconName" type="s" access="read"/>
<property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/><property name="Menu" type="o" access="read"/>
<signal name="NewTitle"/><signal name="NewStatus"><arg type="s"/></signal>
<signal name="NewIcon"/><signal name="NewToolTip"/>
</interface></node>'''
MENU_XML='''<node><interface name="com.canonical.dbusmenu">
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{sv})" direction="out"/></method>
<method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
<method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<method name="AboutToShowGroup"><arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/></method>
<property name="Version" type="u" access="read"/><property name="TextDirection" type="s" access="read"/>
<property name="Status" type="s" access="read"/><property name="IconThemePath" type="as" access="read"/>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
<signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})"/><arg type="a(ias)"/></signal>
</interface></node>'''

class Tray:
 def __init__(self,open_window,quit_app,availability=lambda available:None, translator=None):
  self._=translator or (lambda text, **kw: text.format(**kw));self.status={};self.connected=False
  self.open_window=open_window;self.quit_app=quit_app;self.availability=availability
  self.summary=tray_summary({},False,self._);self.attention=False;self.revision=1;self.available=False;self.generation=0;self.owner=None;self.retry=0;self.closed=False
  self.connection=Gio.bus_get_sync(Gio.BusType.SESSION,None)
  self.registrations=[]
  for path,xml in [('/StatusNotifierItem',ITEM_XML),('/MenuBar',MENU_XML)]:
   interface=Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
   self.registrations.append(self.connection.register_object(path,interface,self.method,self.property,None))
  self.watch=Gio.bus_watch_name_on_connection(self.connection,'org.kde.StatusNotifierWatcher',Gio.BusNameWatcherFlags.NONE,self.appeared,self.vanished)
 def appeared(self,connection,name,owner):
  self.generation+=1;self.owner=owner
  if self.retry:GLib.source_remove(self.retry);self.retry=0
  self.register(connection,owner,self.generation)
 def register(self,connection,owner,generation):
  connection.call(owner,'/StatusNotifierWatcher','org.kde.StatusNotifierWatcher','RegisterStatusNotifierItem',GLib.Variant('(s)',('/StatusNotifierItem',)),None,Gio.DBusCallFlags.NONE,5000,None,lambda c,r:self.registered(c,r,owner,generation))
 def registered(self,connection,result,owner,generation):
  try:connection.call_finish(result);success=True
  except GLib.Error:success=False
  if self.closed or generation!=self.generation or owner!=self.owner:return
  self.available=success;self.availability(success)
  if not success:
   def retry():
    self.retry=0
    if not self.closed and generation==self.generation:self.register(connection,owner,generation)
    return False
   self.retry=GLib.timeout_add_seconds(5,retry)
 def vanished(self,*_):
  self.generation+=1;self.owner=None;self.available=False
  if self.retry:GLib.source_remove(self.retry);self.retry=0
  self.availability(False)
 def update(self,status,connected=True):
  self.status=status;self.connected=connected
  summary=tray_summary(status,connected,self._);attention=not connected or bool(status.get('paused_count')) or status.get('severity') in ('pressure','emergency')
  if (summary,attention)==(self.summary,self.attention):return
  self.summary=summary;self.attention=attention;self.revision+=1
  for signal,args in [('NewTitle',None),('NewToolTip',None),('NewIcon',None),('NewStatus',GLib.Variant('(s)',('NeedsAttention' if attention else 'Active',)))]:
   self.connection.emit_signal(None,'/StatusNotifierItem','org.kde.StatusNotifierItem',signal,args)
  self.connection.emit_signal(None,'/MenuBar','com.canonical.dbusmenu','LayoutUpdated',GLib.Variant('(ui)',(self.revision,0)))
 def language_changed(self):
  self.summary=tray_summary(self.status,self.connected,self._);self.revision+=1
  self.connection.emit_signal(None,'/StatusNotifierItem','org.kde.StatusNotifierItem','NewTitle',None)
  self.connection.emit_signal(None,'/StatusNotifierItem','org.kde.StatusNotifierItem','NewToolTip',None)
  self.connection.emit_signal(None,'/MenuBar','com.canonical.dbusmenu','LayoutUpdated',GLib.Variant('(ui)',(self.revision,0)))
 def property(self,connection,sender,path,interface,name):
  if interface=='org.kde.StatusNotifierItem':
   values={'Category':('s','SystemServices'),'Id':('s','memory-rescue'),'Title':('s',self.summary),'Status':('s','NeedsAttention' if self.attention else 'Active'),'IconName':('s','dialog-warning-symbolic' if self.attention else 'io.github.memoryrescue-symbolic'),'AttentionIconName':('s','dialog-warning-symbolic'),'IconPixmap':('a(iiay)',[]),'ToolTip':('(sa(iiay)ss)',('io.github.memoryrescue-symbolic',[],self.summary,self._('Open Memory Rescue to inspect or recover applications.'))),'ItemIsMenu':('b',False),'Menu':('o','/MenuBar')}
  else:values={'Version':('u',3),'TextDirection':('s','ltr'),'Status':('s','normal'),'IconThemePath':('as',[])}
  if name not in values:return None
  kind,value=values[name];return GLib.Variant(kind,value)
 def entries(self):
  return {0:{'children-display':GLib.Variant('s','submenu')},1:{'label':GLib.Variant('s',self.summary),'enabled':GLib.Variant('b',False)},2:{'label':GLib.Variant('s',self._('Open Memory Rescue'))},4:{'type':GLib.Variant('s','separator')},5:{'label':GLib.Variant('s',self._('Quit Memory Rescue'))}}
 def layout(self,ident,depth,names):
  props=self.entries()[ident]
  if names:props={k:v for k,v in props.items() if k in names}
  children=[GLib.Variant('(ia{sv}av)',self.layout(i,0,names)) for i in self.entries() if i!=0] if ident==0 and depth!=0 else []
  return ident,props,children
 def event(self,ident,event):
  if ident==0 and event=='opened':
   self.connection.emit_signal(None,'/MenuBar','com.canonical.dbusmenu','ItemsPropertiesUpdated',GLib.Variant('(a(ia{sv})a(ias))',(list(self.entries().items()),[])))
   return
  if event!='clicked':return
  if ident==2:self.open_window()
  elif ident==5:self.quit_app()
 def method(self,connection,sender,path,interface,name,parameters,invocation):
  try:
   args=parameters.unpack();result=None
   if interface=='org.kde.StatusNotifierItem':
    if name in ('Activate','SecondaryActivate','ContextMenu'):self.open_window()
   elif name=='GetLayout':result=GLib.Variant('(u(ia{sv}av))',(self.revision,self.layout(*args)))
   elif name=='GetGroupProperties':
    ids,names=args;entries=self.entries();ids=ids or list(entries)
    result=GLib.Variant('(a(ia{sv}))',([(i,{k:v for k,v in entries[i].items() if not names or k in names}) for i in ids if i in entries],))
   elif name=='GetProperty':result=GLib.Variant('(v)',(self.entries()[args[0]][args[1]],))
   elif name=='Event':self.event(args[0],args[1])
   elif name=='EventGroup':
    for ident,event,_,_ in args[0]:self.event(ident,event)
    result=GLib.Variant('(ai)',([],))
   elif name=='AboutToShow':result=GLib.Variant('(b)',(False,))
   elif name=='AboutToShowGroup':result=GLib.Variant('(aiai)',([],[]))
   invocation.return_value(result)
  except (KeyError,ValueError,TypeError) as e:invocation.return_dbus_error('com.canonical.dbusmenu.Error',str(e))
 def close(self):
  self.closed=True;self.generation+=1
  if self.retry:GLib.source_remove(self.retry);self.retry=0
  Gio.bus_unwatch_name(self.watch)
  for registration in self.registrations:self.connection.unregister_object(registration)
