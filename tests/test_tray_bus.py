"""Run explicitly via scripts/test-tray.sh; never touches the desktop bus."""
import os,sys,threading,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))

@unittest.skipUnless(os.environ.get('MEMORY_RESCUE_PRIVATE_TRAY_TEST')=='1','requires isolated D-Bus session')
class TrayBusTest(unittest.TestCase):
 def test_menu_status_and_actions_over_real_bus(self):
  from gi.repository import Gio,GLib
  from tray import Tray
  connection=Gio.bus_get_sync(Gio.BusType.SESSION,None)
  events=[];available=[];failure=[]
  # A real watcher endpoint proves registration and permits testing reappearance.
  xml='<node><interface name="org.kde.StatusNotifierWatcher"><method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method></interface></node>'
  info=Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
  def register(c,s,p,i,m,args,call):events.append(('register',args.unpack()[0]));call.return_value(None)
  registration=connection.register_object('/StatusNotifierWatcher',info,register,None,None)
  owner=Gio.bus_own_name_on_connection(connection,'org.kde.StatusNotifierWatcher',Gio.BusNameOwnerFlags.NONE,None,None)
  tray=Tray(lambda:events.append('open'),lambda:events.append('quit'),available.append)
  loop=GLib.MainLoop()
  def check():
   try:
    import time
    deadline=time.monotonic()+3
    while not available and time.monotonic()<deadline:time.sleep(.02)
    self.assertEqual(available,[True]);self.assertIn(('register','/StatusNotifierItem'),events)
    # Separate connection and thread allow synchronous protocol calls without blocking the server.
    c=Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SESSION_BUS_ADDRESS'],Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
    dest=connection.get_unique_name()
    def call(path,interface,method,args=None):
     return c.call_sync(dest,path,interface,method,args,None,Gio.DBusCallFlags.NONE,3000,None).unpack()
    menu='com.canonical.dbusmenu'
    updates=[]
    subscription=c.signal_subscribe(dest,menu,'ItemsPropertiesUpdated','/MenuBar',None,Gio.DBusSignalFlags.NONE,lambda c,s,p,i,n,args:updates.append(args.unpack()))
    call('/MenuBar',menu,'Event',GLib.Variant('(isvu)',(0,'opened',GLib.Variant('i',0),0)))
    deadline=time.monotonic()+2
    while not updates and time.monotonic()<deadline:time.sleep(.02)
    self.assertTrue(updates,'opening the menu must announce its properties')
    labels={ident:properties.get('label') for ident,properties in updates[-1][0]}
    self.assertEqual(labels[2],'Open Memory Rescue')
    self.assertEqual(labels[5],'Quit Memory Rescue')
    c.signal_unsubscribe(subscription)
    layout=call('/MenuBar',menu,'GetLayout',GLib.Variant('(iias)',(0,-1,[])))[1]
    self.assertEqual(len(layout[2]),4)
    self.assertFalse(any('preview' in child[1].get('label','').lower() for child in layout[2]))
    self.assertIn('Quit Memory Rescue',[child[1].get('label') for child in layout[2]])
    call('/StatusNotifierItem','org.kde.StatusNotifierItem','Activate',GLib.Variant('(ii)',(0,0)))
    for ident in [5]:call('/MenuBar',menu,'Event',GLib.Variant('(isvu)',(ident,'clicked',GLib.Variant('i',0),0)))
    self.assertEqual(events[-2:],['open','quit'])
    GLib.idle_add(lambda:tray.update({'mode':'pause','paused_count':2}) or False)
    time.sleep(.05)
    title=call('/StatusNotifierItem','org.freedesktop.DBus.Properties','Get',GLib.Variant('(ss)',('org.kde.StatusNotifierItem','Title')))[0]
    self.assertIn('2 paused',title)
    status=call('/StatusNotifierItem','org.freedesktop.DBus.Properties','Get',GLib.Variant('(ss)',('org.kde.StatusNotifierItem','Status')))[0]
    self.assertEqual(status,'NeedsAttention')
    c.close_sync(None)
   except BaseException as e:failure.append(e)
   finally:GLib.idle_add(lambda:loop.quit() or False)
  thread=threading.Thread(target=check,daemon=True);thread.start()
  timeout=GLib.timeout_add_seconds(10,lambda:loop.quit() or False)
  try:
   loop.run();thread.join(1)
   self.assertFalse(thread.is_alive(),'protocol test timed out')
   if failure:raise failure[0]
  finally:
   GLib.source_remove(timeout);tray.close();Gio.bus_unown_name(owner);connection.unregister_object(registration)

if __name__=='__main__':unittest.main()
