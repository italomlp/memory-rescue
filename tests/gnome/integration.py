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
    subprocess.run(['/usr/bin/python3', '-c', 'from workspace import read_integration_status; assert read_integration_status()[2] == 101'], env=env, check=True)
    state('mandatory')
    wait('mandatory window sticky', lambda: inspect('Recovery test')['sticky'])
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
    act('Recovery test', 'minimize')
    wait('mandatory window restored', lambda: not inspect('Recovery test')['minimized'])
    act('Unrelated test', 'minimize')
    wait('unrelated window stays minimized', lambda: inspect('Unrelated test')['minimized'])
    state('normal')
    wait('normal window unstick', lambda: not inspect('Recovery test')['sticky'])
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
    state('mandatory')
    wait('pre-sticky recovery', lambda: inspect('Recovery test')['sticky'])
    state('normal')
    time.sleep(.5)
    assert inspect('Recovery test')['sticky'], 'preexisting sticky state lost'
    print('GNOME Shell workspace integration passed')
finally:
    for proc in procs:
        proc.terminate()
    for proc in procs:
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
