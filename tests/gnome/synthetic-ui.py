#!/usr/bin/python3
"""Test-only GTK app using the production read-only workspace publisher."""
import sys
from pathlib import Path
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'frontend'))
from workspace import WorkspacePublisher

app_id, title, publish = sys.argv[1:]
app = Gtk.Application(application_id=app_id, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
fixture_xml = '''<node><interface name="test.memoryrescue.Fixture">
<method name="SetState"><arg type="s" direction="in"/></method>
<method name="OpenDialog"/>
</interface></node>'''
refs = []

def activate(application):
    if publish == 'yes':
        publisher = WorkspacePublisher()
        publisher.update({'dialog_required': False, 'can_close': True})
        refs.append(publisher)
        bus = application.get_dbus_connection()
        def method(connection, sender, path, interface, method_name, params, invocation):
            if method_name == 'OpenDialog':
                dialog = Gtk.MessageDialog(transient_for=window, modal=True, text='Recovery confirmation')
                dialog.set_title('Recovery confirmation')
                refs.append(dialog)
                dialog.present()
                invocation.return_value(None)
                return
            state = params.unpack()[0]
            if state == 'unknown':
                publisher.disconnect()
            else:
                publisher.update({'dialog_required': state == 'mandatory', 'can_close': state != 'mandatory'})
            invocation.return_value(None)
        registration = bus.register_object('/test/memoryrescue/Fixture', Gio.DBusNodeInfo.new_for_xml(fixture_xml).interfaces[0], method, None, None)
        refs.append(registration)
    window = Gtk.ApplicationWindow(application=application, title=title, default_width=300, default_height=200)
    window.present()

app.connect('activate', activate)
app.run([sys.argv[0]])
