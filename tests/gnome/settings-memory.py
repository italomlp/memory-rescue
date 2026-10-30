#!/usr/bin/python3
"""Test the real Gio.Settings API with an in-memory backend, never host dconf."""
import os, sys
from pathlib import Path
from unittest.mock import patch
assert os.environ.get('GSETTINGS_BACKEND') == 'memory'
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'frontend'))
import extension_control as control
from gi.repository import Gio

settings = Gio.Settings.new('org.gnome.shell')
settings.set_strv('enabled-extensions', ['other@org'])
settings.set_strv('disabled-extensions', ['disabled@org'])
Gio.Settings.sync()
record = {}
class FakeController:
    def call(self, method, signature=None, args=()):
        if method == 'BeginExtensionSetup':
            assert not record
            _, _, _, enabled, disabled = args
            record.update(enabled=enabled, disabled=disabled, changed_enabled=not enabled, changed_disabled=disabled, inflight=True)
        elif method == 'RecoverExtensionSetup':
            assert record and not record['inflight']
            record['inflight'] = True
        elif method == 'FinishExtensionSetup':
            assert record and record['inflight']
            record['inflight'] = False
        elif method == 'ResolveExtensionSetup':
            assert not record['inflight'] and tuple(args) == (record['enabled'],record['disabled'])
            record.clear()
        else: raise AssertionError(method)
client = FakeController()
def memory_write(owner, changes):
    value = Gio.Settings.new('org.gnome.shell')
    value.delay()
    for key, items in changes.items(): value.set_strv(key, items)
    value.apply()
    Gio.Settings.sync()
with patch.object(control, 'installed', return_value=True), patch.object(control, 'shell_pid', return_value=1), patch.object(control, 'dconf_service', return_value=(':test', 2)), patch.object(control, 'database_identity', return_value=(1, 2)), patch.object(control, 'dconf_owner_matches', return_value=True), patch.object(control, 'pinned_write', side_effect=memory_write), patch.object(control, 'read_integration_status', return_value=(True, '50', 99)):
    control.setup(client)
    assert control.UUID in settings.get_strv('enabled-extensions')
    settings.set_strv('enabled-extensions', ['other@org', control.UUID, 'new@org'])
    Gio.Settings.sync()
    control.restore(client, dict(record))
    assert settings.get_strv('enabled-extensions') == ['other@org', 'new@org']
    assert settings.get_strv('disabled-extensions') == ['disabled@org']
    assert not record
print('In-memory GSettings enable and restore passed')
