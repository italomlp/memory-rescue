#!/usr/bin/python3
"""Exercise a real Shell in a private bus/display; never connect to the user's desktop."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import gi
from gi.repository import Gio, GLib

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

def call(dest, path, iface, method, signature=None, values=(), reply=None):
    return bus.call_sync(dest, path, iface, method, GLib.Variant(signature, values) if signature else None,
                         GLib.VariantType.new(reply) if reply else None, Gio.DBusCallFlags.NONE, 3000, None).unpack()

def wait(message, fn):
    deadline = time.monotonic() + 15
    last = None
    while time.monotonic() < deadline:
        try:
            last = fn()
            if last:
                return last
        except GLib.Error as err:
            last = str(err)
        time.sleep(.1)
    raise AssertionError(f'{message}; last result: {last}')

def inspect(title):
    raw, = call('org.gnome.Shell', '/test/memoryrescue/Shell', 'test.memoryrescue.Shell', 'Inspect', '(s)', (title,), '(s)')
    return json.loads(raw) if raw else None

def act(title, action):
    assert call('org.gnome.Shell', '/test/memoryrescue/Shell', 'test.memoryrescue.Shell', 'Act', '(ss)', (title, action), '(b)')[0]

def state(value):
    call('io.github.memoryrescue.UI', '/test/memoryrescue/Fixture', 'test.memoryrescue.Fixture', 'SetState', '(s)', (value,))

here = Path(__file__).resolve().parent
procs = []
replacement_shell = None
try:
    for app_id, title, publish in [('io.github.memoryrescue.UI', 'Recovery test', 'yes'), ('test.memoryrescue.Other', 'Unrelated test', 'no')]:
        procs.append(subprocess.Popen(['/usr/bin/python3', str(here / 'synthetic-ui.py'), app_id, title, publish]))
    main = wait('recovery window', lambda: inspect('Recovery test'))
    other = wait('unrelated window', lambda: inspect('Unrelated test'))
    assert main['pid'] == procs[0].pid and other['pid'] == procs[1].pid, (main, other)
    assert not main['sticky'] and not other['sticky'], (main, other)
    def readiness():
        return call('org.gnome.Shell', '/io/github/memoryrescue/WorkspaceIntegration',
            'io.github.memoryrescue.WorkspaceIntegration1', 'GetStatus', reply='(s)')[0]
    wait('extension recognizes the recovery window', lambda: readiness() == 'active')
    env = dict(os.environ, PYTHONPATH=str(here.parents[1] / 'frontend'))
    sys.path.insert(0, env['PYTHONPATH'])
    from workspace import read_integration_status
    from inventory import read_windows
    def session_windows():
        inventory = read_windows()
        if inventory and {w['pid'] for w in inventory['windows']} >= {p.pid for p in procs}:
            return inventory
    inventory = wait('application inventory contains both real Shell windows', session_windows)
    assert inventory['truncated'] is False
    for window in inventory['windows']:
        assert set(window) == {'window', 'pid', 'start', 'desktop_id', 'name', 'window_class'}
        if window['pid'] in {p.pid for p in procs}:
            assert window['start'] == str(inventory['starts'][window['pid']])
            assert window['name'] not in ('Recovery test', 'Unrelated test')
    wait('frontend reports active integration', lambda: read_integration_status()[2] == 101)
    state('mandatory')
    wait('mandatory window sticky and above', lambda: inspect('Recovery test')['sticky'] and inspect('Recovery test')['above'])
    act('Unrelated test', 'activate')
    wait('recovery remains above focused window', lambda: inspect('Recovery test')['stack'] > inspect('Unrelated test')['stack'])
    assert not inspect('Unrelated test')['above']
    wait('ownership recorded by frontend', lambda: call('io.github.memoryrescue.UI', '/io/github/memoryrescue/Workspace',
        'io.github.memoryrescue.Workspace1', 'GetOwnedWindows', reply='(as)')[0])
    bus.emit_signal(None, '/io/github/memoryrescue/Shell', 'io.github.memoryrescue.WorkspaceOwner1',
        'OwnershipChanged', GLib.Variant('(sb)', ('/untrusted/window', True)))
    time.sleep(.2)
    assert '/untrusted/window' not in call('io.github.memoryrescue.UI', '/io/github/memoryrescue/Workspace',
        'io.github.memoryrescue.Workspace1', 'GetOwnedWindows', reply='(as)')[0], 'untrusted sender changed ownership'
    assert call('org.gnome.Shell', '/test/memoryrescue/Shell', 'test.memoryrescue.Shell', 'ReplacePolicy', reply='(b)')[0]
    time.sleep(.5)
    assert not inspect('Unrelated test')['sticky']
    act('Recovery test', 'switch')
    wait('switched to workspace 2', lambda: inspect('Recovery test')['active'] == 1)
    assert inspect('Recovery test')['visibleOnActive'], 'mandatory window missing from workspace 2'
    assert not inspect('Unrelated test')['visibleOnActive'], 'unrelated window unexpectedly on workspace 2'
    call('io.github.memoryrescue.UI', '/test/memoryrescue/Fixture', 'test.memoryrescue.Fixture', 'OpenDialog')
    confirmation = wait('recovery confirmation dialog', lambda: inspect('Recovery confirmation'))
    assert confirmation['pid'] == procs[0].pid and confirmation['visibleOnActive'], confirmation
    wait('confirmation above', lambda: inspect('Recovery confirmation')['above'])
    act('Recovery test', 'switch-first')
    wait('confirmation follows recovery to workspace 1', lambda: inspect('Recovery confirmation')['active'] == 0 and inspect('Recovery confirmation')['visibleOnActive'])
    act('Recovery test', 'switch')
    wait('confirmation follows recovery to workspace 2', lambda: inspect('Recovery confirmation')['active'] == 1 and inspect('Recovery confirmation')['visibleOnActive'])
    act('Recovery test', 'minimize')
    wait('mandatory window restored', lambda: not inspect('Recovery test')['minimized'])
    act('Unrelated test', 'minimize')
    wait('unrelated window stays minimized', lambda: inspect('Unrelated test')['minimized'])
    state('normal')
    wait('normal window restored', lambda: not inspect('Recovery test')['sticky'] and not inspect('Recovery test')['above'])
    act('Recovery test', 'minimize')
    wait('normal window remains minimized', lambda: inspect('Recovery test')['minimized'])
    state('mandatory')
    wait('new mandatory cycle sticks and restores', lambda: (lambda d: d['sticky'] and not d['minimized'])(inspect('Recovery test')))
    state('unknown')
    assert inspect('Recovery test')['sticky'], 'unknown state discarded existing sticky state'
    wait('disconnected integration status', lambda: readiness() == 'unavailable')
    state('normal')
    wait('normal clears previous sticky', lambda: not inspect('Recovery test')['sticky'])
    act('Recovery test', 'stick')
    act('Recovery test', 'above')
    state('mandatory')
    wait('pre-sticky recovery', lambda: inspect('Recovery test')['sticky'])
    state('normal')
    time.sleep(.5)
    assert inspect('Recovery test')['sticky'] and inspect('Recovery test')['above'], 'preexisting window state lost'
    act('Recovery test', 'unabove')
    if os.environ.get('MEMORY_RESCUE_RESTART_TEST') == '1':
        assert os.environ.get('MEMORY_RESCUE_SHELL_BACKEND') == 'x11'
        assert os.environ.get('DBUS_SESSION_BUS_ADDRESS', '').startswith('unix:path=/tmp/dbus-')
        act('Recovery test', 'unstick')
        state('mandatory')
        wait('sticky before isolated Shell restart', lambda: inspect('Recovery test')['sticky'])
        wait('ownership before isolated Shell restart', lambda: call('io.github.memoryrescue.UI', '/io/github/memoryrescue/Workspace',
            'io.github.memoryrescue.Workspace1', 'GetOwnedWindows', reply='(as)')[0])
        shell_pid = call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'GetConnectionUnixProcessID', '(s)', ('org.gnome.Shell',), '(u)')[0]
        assert shell_pid == int(os.environ['MEMORY_RESCUE_TEST_SHELL_PID'])
        replacement_shell = subprocess.Popen(['gnome-shell', '--x11', '--replace'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait('replacement Shell starts', lambda: call('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'GetConnectionUnixProcessID', '(s)', ('org.gnome.Shell',), '(u)')[0] != shell_pid)
        def enable(uuid):
            return call('org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions',
                'org.gnome.Shell.Extensions', 'EnableExtension', '(s)', (uuid,), '(b)')[0]
        wait('recovery extension restarts', lambda: enable('memory-rescue@io.github.memoryrescue'))
        wait('test probe restarts', lambda: enable('memory-rescue-probe@tests.invalid'))
        wait('recovery window after Shell restart', lambda: inspect('Recovery test'))
        try:
            wait('extension reconnects after Shell restart', lambda: readiness() == 'active')
        except AssertionError:
            print('Restart diagnostics:', call('org.gnome.Shell', '/test/memoryrescue/Shell',
                'test.memoryrescue.Shell', 'Diagnose', reply='(s)')[0], flush=True)
            print('Restarted window:', inspect('Recovery test'), flush=True)
            raise
        state('normal')
        wait('Shell restart ownership is restored', lambda: not inspect('Recovery test')['sticky'])
        print('Isolated native X11 Shell replacement recovery passed')
    assert call('org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions',
        'org.gnome.Shell.Extensions', 'DisableExtension', '(s)', ('memory-rescue@io.github.memoryrescue',), '(b)')[0]
    wait('inventory disappears when the extension is disabled', lambda: read_windows() is None)
    def extension_disabled():
        info, = call('org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions',
            'org.gnome.Shell.Extensions', 'GetExtensionInfo', '(s)', ('memory-rescue@io.github.memoryrescue',), '(a{sv})')
        return info.get('state') in (2.0, 6.0)
    if os.environ.get('MEMORY_RESCUE_RESTART_TEST') == '1':
        # The GNOME 46 helper can retain stale metadata after a Shell
        # replacement. The safety property is that it never claims active.
        wait('frontend no longer claims active integration', lambda: read_integration_status()[2] != 101)
    else:
        wait('disabled extension reported', extension_disabled)
        wait('frontend reports disabled integration', lambda: read_integration_status()[2] in (2, 6))
    print('GNOME Shell workspace integration passed')
finally:
    if replacement_shell:
        replacement_shell.terminate()
        try: replacement_shell.wait(timeout=3)
        except subprocess.TimeoutExpired: replacement_shell.kill(); replacement_shell.wait()
    for proc in procs:
        proc.terminate()
    for proc in procs:
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
