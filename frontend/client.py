"""System D-Bus client; UI calls run in workers, never on GTK's main loop."""
import json
from gi.repository import Gio,GLib
NAME='io.github.memoryrescue.Controller'
PATH='/io/github/memoryrescue/Controller'
INTERFACE='io.github.memoryrescue.Controller1'
def call(method,signature=None,args=(),timeout=5000):
    connection=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    value=GLib.Variant(signature,args) if signature else None
    result=connection.call_sync(NAME,PATH,INTERFACE,method,value,None,Gio.DBusCallFlags.NONE,timeout,None)
    values=result.unpack()
    return values[0] if len(values)==1 else values

def status():return json.loads(call('GetStatus'))
