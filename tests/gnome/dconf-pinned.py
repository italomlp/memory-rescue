#!/usr/bin/python3
"""Exercise the real libdconf writer on a disposable private session bus."""
import os, signal, sys, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from gi.repository import GLib
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'frontend'))
import extension_control as c
assert os.environ.get('GSETTINGS_BACKEND') == 'dconf'
assert os.environ['HOME'].startswith('/tmp/')
assert os.environ.get('DBUS_SESSION_BUS_ADDRESS', '').startswith('unix:path=/tmp/dbus-')
account_patch = patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=os.environ['HOME']))
account_patch.start()
value = c.settings()
owner, pid = c.dconf_service()
c.pinned_write(owner, {'enabled-extensions': [], 'disabled-extensions': []})
assert c.snapshot(value) == {'enabled-extensions': [], 'disabled-extensions': []}
c.pinned_write(owner, {'enabled-extensions': ['other@invalid'], 'disabled-extensions': ['disabled@invalid']})
assert c.snapshot(value) == {'enabled-extensions': ['other@invalid'], 'disabled-extensions': ['disabled@invalid']}

database = c.database_identity()
c.apply_memberships(value, {'enabled-extensions': True, 'disabled-extensions': False}, owner=owner, database=database)
assert c.UUID in value.get_strv('enabled-extensions')
c.apply_memberships(value, {'enabled-extensions': False, 'disabled-extensions': False}, owner=owner, database=database)
assert c.snapshot(value) == {'enabled-extensions': ['other@invalid'], 'disabled-extensions': ['disabled@invalid']}
# Exercise the complete session-side setup and restoration against the real
# disposable dconf service; the privileged controller is replaced by a recorder.
record = {}
class Controller:
    def call(self, method, signature=None, args=()):
        if method == 'BeginExtensionSetup':
            shell, writer, identity, enabled, disabled = args
            assert shell == 1 and writer == pid and identity == database
            record.update(enabled=enabled, disabled=disabled, changed_enabled=not enabled, changed_disabled=disabled, inflight=True)
        elif method == 'RecoverExtensionSetup':
            assert args == (1, pid, database) and record and not record['inflight']
            record['inflight'] = True
        elif method == 'FinishExtensionSetup':
            assert record['inflight']; record['inflight'] = False
        elif method == 'ResolveExtensionSetup':
            assert not record['inflight']; record.clear()
        else: raise AssertionError(method)
client = Controller()
with patch.object(c, 'installed', return_value=True), patch.object(c, 'read_integration_status', return_value=(True, '50', 99)), patch.object(c, 'shell_pid', return_value=1):
    c.setup(client)
    assert c.UUID in value.get_strv('enabled-extensions')
    c.restore(client, dict(record))
    assert not record and c.UUID not in value.get_strv('enabled-extensions')
# A unique bus name is never reused. Killing only the private bus's writer
# simulates a crash; an old destination must not start or target its replacement.
os.kill(pid, signal.SIGTERM)
for _ in range(100):
    if not c.dconf_owner_matches(owner): break
    time.sleep(.02)
else: raise AssertionError('temporary writer did not stop')
new_owner, _ = c.dconf_service()
assert owner != new_owner
try:
    c.pinned_write(owner, {'enabled-extensions': ['wrong-profile@invalid']})
except GLib.Error:
    pass
else:
    raise AssertionError('write to vanished unique owner unexpectedly succeeded')
assert 'wrong-profile@invalid' not in value.get_strv('enabled-extensions')
print('Pinned dconf writer and replacement isolation passed')
