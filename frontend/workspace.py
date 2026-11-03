"""Frontend recovery state; never exposes process details or control methods."""

def installed_shell_version(bus):
    """Use the system binary only if it is the running Shell's exact executable."""
    import os, re, subprocess
    from gi.repository import Gio, GLib
    try:
        pid = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'GetConnectionUnixProcessID', GLib.Variant('(s)', ('org.gnome.Shell',)),
            GLib.VariantType.new('(u)'), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        binary = '/usr/bin/gnome-shell'
        if not os.path.samestat(os.stat(binary), os.stat(f'/proc/{pid}/exe')):
            return None
        output = subprocess.run([binary, '--version'], capture_output=True, text=True, timeout=2, check=True).stdout.strip()
        current = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'GetConnectionUnixProcessID', GLib.Variant('(s)', ('org.gnome.Shell',)),
            GLib.VariantType.new('(u)'), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        if current != pid or not os.path.samestat(os.stat(binary), os.stat(f'/proc/{pid}/exe')):
            return None
        match = re.fullmatch(r'GNOME Shell ([0-9]+(?:\.[0-9]+)*)', output)
        return match.group(1) if match else None
    except (GLib.Error, OSError, ValueError, subprocess.SubprocessError):
        return None

def integration_message(gnome, version, extension_state, connected, _=lambda text: text):
    if not connected:
        return _('Workspace integration: controller disconnected; cross-workspace visibility is unconfirmed.')
    if not gnome or version and version.split('.')[0] not in ('46', '50'):
        return _('Workspace integration: unsupported desktop or GNOME version.')
    if extension_state is None:
        return _('Workspace integration unavailable; cross-workspace visibility is unconfirmed.')
    if extension_state == 99:
        return _('Workspace integration not discovered; activation may finish after the next login.')
    if extension_state in (2, 6):
        return _('Workspace integration disabled; cross-workspace visibility is unavailable.')
    if extension_state == 101:
        return _('Workspace integration active for the recovery window.')
    if extension_state != 1:
        return _('Workspace integration unavailable or starting; cross-workspace visibility is unconfirmed.')
    return 'GNOME extension loaded; cross-workspace visibility is not confirmed.'

def read_integration_status():
    """Read Shell's own extension state; never change user settings."""
    import os
    from gi.repository import Gio, GLib
    gnome = 'gnome' in os.environ.get('XDG_CURRENT_DESKTOP', '').lower()
    if not gnome:
        return (False, None, None)
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        shell_present = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'NameHasOwner', GLib.Variant('(s)', ('org.gnome.Shell',)), GLib.VariantType.new('(b)'),
            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        if not shell_present:
            return (True, None, None)
        dest, path, iface = 'org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions', 'org.gnome.Shell.Extensions'
        try:
            version = bus.call_sync(dest, path, 'org.freedesktop.DBus.Properties', 'Get',
                                    GLib.Variant('(ss)', (iface, 'ShellVersion')),
                                    GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        except GLib.Error:
            version = None
        if not version:
            version = installed_shell_version(bus)
        data = bus.call_sync(dest, path, iface, 'GetExtensionInfo',
                             GLib.Variant('(s)', ('memory-rescue@io.github.memoryrescue',)),
                             GLib.VariantType.new('(a{sv})'), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        extension_state = int(data.get('state', 99))
        if extension_state == 1:
            try:
                readiness = bus.call_sync('org.gnome.Shell', '/io/github/memoryrescue/WorkspaceIntegration',
                    'io.github.memoryrescue.WorkspaceIntegration1', 'GetStatus', None,
                    GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()[0]
                if readiness == 'active': extension_state = 101
            except GLib.Error:
                pass  # Loaded does not establish that the window is protected.
        if extension_state == 99:
            # An absent extension can only become discoverable on the next
            # login if its files are actually installed in a Shell search path.
            homes = [os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share'))]
            homes += os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')
            installed = any(os.path.isfile(os.path.join(p, 'gnome-shell', 'extensions',
                'memory-rescue@io.github.memoryrescue', 'metadata.json')) for p in homes if p)
            if not installed: extension_state = None
        return (True, version, extension_state)
    except (GLib.Error, TypeError, ValueError):
        return (True, None, None)

class WorkspaceState:
    def __init__(self):
        self.state = 'unknown'
        self.was_mandatory = False

    def update(self, status):
        required = status.get('dialog_required')
        can_close = status.get('can_close')
        if type(required) is not bool or type(can_close) is not bool:
            self.disconnect()
            return
        self.was_mandatory = required and not can_close
        self.state = 'mandatory' if self.was_mandatory else 'normal'

    def disconnect(self):
        self.state = 'unknown'

class WorkspacePublisher:
    PATH = '/io/github/memoryrescue/Workspace'
    INTERFACE = 'io.github.memoryrescue.Workspace1'
    XML = '''<node><interface name="io.github.memoryrescue.Workspace1">
      <method name="GetState"><arg type="s" direction="out"/><arg type="b" direction="out"/></method>
      <method name="GetOwnedWindows"><arg type="as" direction="out"/></method>
      <signal name="StateChanged"><arg type="s"/><arg type="b"/></signal>
    </interface></node>'''

    def __init__(self):
        from gi.repository import Gio
        self.state = WorkspaceState()
        self.owned_windows = set()
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        info = Gio.DBusNodeInfo.new_for_xml(self.XML).interfaces[0]
        self.registration = self.connection.register_object(self.PATH, info, self._method, None, None)
        # The well-known Shell sender is resolved by the bus. Other clients
        # cannot record ownership of a window on the Shell's behalf.
        self.ownership_watch = self.connection.signal_subscribe(
            'org.gnome.Shell', 'io.github.memoryrescue.WorkspaceOwner1', 'OwnershipChanged',
            '/io/github/memoryrescue/Shell', None, Gio.DBusSignalFlags.NONE, self._ownership)

    def _ownership(self, connection, sender, path, interface, signal, parameters):
        key, owned = parameters.unpack()
        if not isinstance(key, str) or not key.startswith('/') or len(key) > 256 or type(owned) is not bool:
            return
        if owned:
            self.owned_windows.add(key)
        else:
            self.owned_windows.discard(key)

    def _method(self, connection, sender, path, interface, method, parameters, invocation):
        from gi.repository import GLib
        if method == 'GetOwnedWindows':
            invocation.return_value(GLib.Variant('(as)', (sorted(self.owned_windows),)))
            return
        if method != 'GetState':
            invocation.return_dbus_error('org.freedesktop.DBus.Error.UnknownMethod', method)
            return
        invocation.return_value(GLib.Variant('(sb)', (self.state.state, self.state.was_mandatory)))

    def _change(self, update):
        from gi.repository import GLib
        old = (self.state.state, self.state.was_mandatory)
        update()
        new = (self.state.state, self.state.was_mandatory)
        if new != old:
            self.connection.emit_signal(None, self.PATH, self.INTERFACE, 'StateChanged', GLib.Variant('(sb)', new))

    def update(self, status):
        self._change(lambda: self.state.update(status))

    def disconnect(self):
        self._change(self.state.disconnect)

    def close(self):
        self.connection.signal_unsubscribe(self.ownership_watch)
        self.connection.unregister_object(self.registration)
