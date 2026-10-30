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

def dconf_service():
    """Start and identify the actual writer on this private session bus."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def call(method, signature, args, reply):
        return bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            method, GLib.Variant(signature, args), GLib.VariantType.new(reply),
            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
    call('StartServiceByName', '(su)', ('ca.desrt.dconf', 0), '(u)')
    owner = call('GetNameOwner', '(s)', ('ca.desrt.dconf',), '(s)')
    pid = call('GetConnectionUnixProcessID', '(s)', (owner,), '(u)')
    return owner, pid

def dconf_owner_matches(owner):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    try:
        current = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'GetNameOwner', GLib.Variant('(s)', ('ca.desrt.dconf',)), GLib.VariantType.new('(s)'),
            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        return current == owner
    except GLib.Error:
        return False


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

def database_identity():
    """Refuse redirected or replaced user databases; never create directories."""
    import pwd, stat
    uid = os.getuid()
    home = pwd.getpwuid(uid).pw_dir
    if os.environ.get('HOME') != home or os.path.realpath(home) != os.path.normpath(home):
        raise RuntimeError('The account home cannot be verified')
    config = os.path.join(home, '.config')
    directory = os.path.join(config, 'dconf')
    if os.path.realpath(directory) != directory:
        raise RuntimeError('A redirected dconf directory is not supported')
    for path in (config, directory):
        try: info = os.lstat(path)
        except FileNotFoundError: raise RuntimeError('The default dconf database does not exist') from None
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
            raise RuntimeError('The dconf directory ownership or permissions are unsafe')
    db = os.lstat(os.path.join(directory, 'user'))
    if not stat.S_ISREG(db.st_mode) or db.st_uid != uid or db.st_nlink != 1:
        raise RuntimeError('The default dconf database is unsafe')
    return (info.st_dev, info.st_ino)


def snapshot(value):
    return {key: value.get_strv(key) for key in KEYS}

def pinned_write(owner, changes):
    """Send a native libdconf changeset to the verified unique bus owner.

    The serialization is produced by the installed libdconf, not constructed
    from its private format. A vanished owner cannot be replaced by activation.
    """
    import ctypes
    import ctypes.util
    from gi.repository import Gio, GLib
    if not owner.startswith(':'):
        raise ValueError('A unique dconf bus owner is required')
    dconf_name, glib_name = ctypes.util.find_library('dconf'), ctypes.util.find_library('glib-2.0')
    if not dconf_name or not glib_name:
        raise RuntimeError('Native dconf library is unavailable')
    dconf, glib = ctypes.CDLL(dconf_name), ctypes.CDLL(glib_name)
    ptr = ctypes.c_void_p
    dconf.dconf_changeset_new.restype = ptr
    dconf.dconf_changeset_set.argtypes = [ptr, ctypes.c_char_p, ptr]
    dconf.dconf_changeset_serialise.argtypes, dconf.dconf_changeset_serialise.restype = [ptr], ptr
    dconf.dconf_changeset_unref.argtypes = [ptr]
    glib.g_variant_new_strv.argtypes, glib.g_variant_new_strv.restype = [ctypes.POINTER(ctypes.c_char_p), ctypes.c_ssize_t], ptr
    glib.g_variant_ref_sink.argtypes, glib.g_variant_ref_sink.restype = [ptr], ptr
    glib.g_variant_get_data.argtypes, glib.g_variant_get_data.restype = [ptr], ptr
    glib.g_variant_get_size.argtypes, glib.g_variant_get_size.restype = [ptr], ctypes.c_size_t
    glib.g_variant_unref.argtypes = [ptr]
    changeset = dconf.dconf_changeset_new()
    if not changeset: raise RuntimeError('Unable to create dconf changeset')
    serial = None
    try:
        for key, values in changes.items():
            if key not in KEYS: raise ValueError('Unexpected GNOME settings key')
            encoded = [value.encode('utf-8') for value in values]
            array = (ctypes.c_char_p * len(encoded))(*encoded)
            variant = glib.g_variant_new_strv(array, len(encoded))
            if not variant: raise RuntimeError('Unable to encode GNOME extension list')
            dconf.dconf_changeset_set(changeset, ('/org/gnome/shell/' + key).encode(), variant)
        serial = glib.g_variant_ref_sink(dconf.dconf_changeset_serialise(changeset))
        if not serial: raise RuntimeError('Unable to serialize dconf changeset')
        size = glib.g_variant_get_size(serial)
        if size > 1024 * 1024: raise RuntimeError('GNOME extension settings are too large')
        blob = ctypes.string_at(glib.g_variant_get_data(serial), size)
    finally:
        if serial: glib.g_variant_unref(serial)
        dconf.dconf_changeset_unref(changeset)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    bus.call_sync(owner, '/ca/desrt/dconf/Writer/user', 'ca.desrt.dconf.Writer', 'Change',
        GLib.Variant('(ay)', (blob,)), GLib.VariantType.new('(s)'),
        Gio.DBusCallFlags.NO_AUTO_START, 5000, None)


def apply_memberships(value, wanted, expected=None, owner=None, database=None):
    """Apply both keys atomically; fail on a detected intervening edit."""
    from gi.repository import Gio
    before = snapshot(value)
    if expected is not None and before != expected:
        raise BeforeWriteConflict('GNOME extension settings changed before setup; retry')
    after = {key: membership(before[key], UUID, wanted[key]) for key in KEYS}
    if snapshot(value) != before:
        raise BeforeWriteConflict('GNOME extension settings changed concurrently; retry')
    if owner is None: raise RuntimeError('A verified dconf service is required')
    if database is None or database_identity() != database:
        raise BeforeWriteConflict('The dconf database directory changed before the write')
    if not dconf_owner_matches(owner):
        raise BeforeWriteConflict('The verified dconf service changed before the write')
    changes = {key: after[key] for key in KEYS if after[key] != before[key]}
    if any(not value.is_writable(key) for key in changes):
        raise BeforeWriteConflict('GNOME extension settings became locked')
    if changes: pinned_write(owner, changes)
    Gio.Settings.sync()
    if owner is not None and not dconf_owner_matches(owner):
        raise RuntimeError('The dconf service changed during the write; manual inspection is required')
    if database_identity() != database:
        raise RuntimeError('The dconf database directory changed during the write; manual inspection is required')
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
    owner, dconf_pid = dconf_service()
    database = database_identity()
    value = settings()
    original = snapshot(value)
    enabled, disabled = (UUID in original[key] for key in KEYS)
    pid = shell_pid()
    if record and record.get('inflight') and record.get('owner_pid') == os.getpid():
        # A controller restart can leave a completed attempt attributed to the
        # still-running frontend. The GUI serializes its own setup operations.
        try: client.call('FinishExtensionSetup')
        except Exception: pass
    client.call('BeginExtensionSetup', '(uu(tt)bb)', (pid, dconf_pid, database, enabled, disabled))
    if record is None and snapshot(value) != original:
        client.call('AbortExtensionSetup')
        raise RuntimeError('GNOME extension settings changed before setup; retry')
    aborted = False
    try:
        wanted = {KEYS[0]: True if not record or record['changed_enabled'] else enabled,
                  KEYS[1]: False if not record or record['changed_disabled'] else disabled}
        apply_memberships(value, wanted, expected=original, owner=owner, database=database)
    except BeforeWriteConflict:
        if record is None:
            client.call('AbortExtensionSetup')
            aborted = True
        raise
    finally:
        if not aborted: client.call('FinishExtensionSetup')
    return 'Workspace extension enabled; GNOME may discover it after the next login.'


def restore(client, record):
    owner, dconf_pid = dconf_service()
    database = database_identity()
    value = settings()
    pid = shell_pid()
    client.call('RecoverExtensionSetup', '(uu(tt))', (pid, dconf_pid, database))
    try:
        current = snapshot(value)
        wanted = {KEYS[0]: record['enabled'] if record['changed_enabled'] else UUID in current[KEYS[0]],
                  KEYS[1]: record['disabled'] if record['changed_disabled'] else UUID in current[KEYS[1]]}
        apply_memberships(value, wanted, owner=owner, database=database)
    finally:
        client.call('FinishExtensionSetup')
    result = snapshot(value)
    client.call('ResolveExtensionSetup', '(bb)', tuple(UUID in result[key] for key in KEYS))
    return 'Workspace extension settings restored.'
