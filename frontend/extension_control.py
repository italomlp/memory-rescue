"""Session-side extension settings operations, gated by the root controller."""
import os
from workspace import read_integration_status

UUID = 'memory-rescue@io.github.memoryrescue'
KEYS = ('enabled-extensions', 'disabled-extensions')

class BeforeWriteConflict(RuntimeError):
    pass


def membership(values, uuid, present):
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values) or len(values) != len(set(values)):
        raise ValueError('Invalid GNOME extension list')
    if (uuid in values) == present:
        return list(values)
    return values + [uuid] if present else [v for v in values if v != uuid]


def shell_pid():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    result = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
        'GetConnectionUnixProcessID', GLib.Variant('(s)', ('org.gnome.Shell',)),
        GLib.VariantType.new('(u)'), Gio.DBusCallFlags.NONE, 2000, None)
    return result.unpack()[0]


def installed():
    homes = [os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share'))]
    homes += os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')
    return any(os.path.isfile(os.path.join(p, 'gnome-shell', 'extensions', UUID, 'metadata.json')) for p in homes if p)


def settings():
    from gi.repository import Gio
    value = Gio.Settings.new('org.gnome.shell')
    if not all(value.is_writable(key) for key in KEYS):
        raise RuntimeError('GNOME extension settings are locked')
    return value


def snapshot(value):
    return {key: value.get_strv(key) for key in KEYS}


def apply_memberships(value, wanted, expected=None):
    """Apply both keys atomically; fail on a detected intervening edit."""
    from gi.repository import Gio
    before = snapshot(value)
    if expected is not None and before != expected:
        raise BeforeWriteConflict('GNOME extension settings changed before setup; retry')
    after = {key: membership(before[key], UUID, wanted[key]) for key in KEYS}
    if snapshot(value) != before:
        raise BeforeWriteConflict('GNOME extension settings changed concurrently; retry')
    value.delay()
    try:
        for key in KEYS:
            if after[key] != before[key] and not value.set_strv(key, after[key]):
                raise RuntimeError('Cannot update GNOME extension settings')
        value.apply()
        Gio.Settings.sync()
    except Exception:
        value.revert()
        raise
    if snapshot(value) != after:
        raise RuntimeError('GNOME extension settings could not be verified')


def setup(client, record=None):
    if not installed(): return 'Workspace extension is not installed.'
    gnome, version, _ = read_integration_status()
    if not gnome:
        return 'Workspace extension is unsupported for this session.'
    if not version:
        raise RuntimeError('GNOME Shell is not ready yet')
    if version.split('.')[0] not in ('46', '50'):
        return 'Workspace extension is unsupported for this session.'
    if record and not record.get('inflight'):
        return 'Workspace integration was previously configured; current user settings are respected.'
    value = settings()
    original = snapshot(value)
    enabled, disabled = (UUID in original[key] for key in KEYS)
    pid = shell_pid()
    if record and record.get('inflight') and record.get('owner_pid') == os.getpid():
        # A controller restart can leave a completed attempt attributed to the
        # still-running frontend. The GUI serializes its own setup operations.
        try: client.call('FinishExtensionSetup')
        except Exception: pass
    client.call('BeginExtensionSetup', '(ubb)', (pid, enabled, disabled))
    if record is None and snapshot(value) != original:
        client.call('AbortExtensionSetup')
        raise RuntimeError('GNOME extension settings changed before setup; retry')
    aborted = False
    try:
        wanted = {KEYS[0]: True if not record or record['changed_enabled'] else enabled,
                  KEYS[1]: False if not record or record['changed_disabled'] else disabled}
        apply_memberships(value, wanted, expected=original)
    except BeforeWriteConflict:
        if record is None:
            client.call('AbortExtensionSetup')
            aborted = True
        raise
    finally:
        if not aborted: client.call('FinishExtensionSetup')
    return 'Workspace extension enabled; GNOME may discover it after the next login.'


def restore(client, record):
    value = settings()
    pid = shell_pid()
    client.call('RecoverExtensionSetup', '(u)', (pid,))
    try:
        current = snapshot(value)
        wanted = {KEYS[0]: record['enabled'] if record['changed_enabled'] else UUID in current[KEYS[0]],
                  KEYS[1]: record['disabled'] if record['changed_disabled'] else UUID in current[KEYS[1]]}
        apply_memberships(value, wanted)
    finally:
        client.call('FinishExtensionSetup')
    result = snapshot(value)
    client.call('ResolveExtensionSetup', '(bb)', tuple(UUID in result[key] for key in KEYS))
    return 'Workspace extension settings restored.'
