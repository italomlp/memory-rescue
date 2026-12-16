"""Ephemeral GNOME window inventory and controller-scope presentation."""
from collections import defaultdict
import json
import re
from pathlib import Path
import time

INVENTORY_LIMIT = 512
INVENTORY_TTL = 3


def process_start(pid):
    try:
        stat = Path(f'/proc/{pid}/stat').read_bytes()
        return int(stat.rsplit(b')', 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def read_windows():
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync(
            'org.gnome.Shell', '/io/github/memoryrescue/ApplicationInventory',
            'io.github.memoryrescue.ApplicationInventory1', 'GetWindows', None,
            GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NO_AUTO_START, 400, None)
        data = json.loads(reply.unpack()[0])
        if not isinstance(data, dict) or type(data.get('truncated')) is not bool:
            return None
        windows = data.get('windows')
        if not isinstance(windows, list) or len(windows) > INVENTORY_LIMIT:
            return None
        observed = {}
        for window in windows:
            if not isinstance(window, dict) or type(window.get('window')) is not int:
                return None
            pid = window.get('pid')
            if type(pid) is int and 0 < pid <= 2**31 - 1 and pid not in observed:
                observed[pid] = process_start(pid)
        return dict(windows=windows, truncated=data['truncated'], starts=observed, at=time.monotonic())
    except (GLib.Error, ValueError):
        return None


def fresh_inventory(snapshot):
    if snapshot is not None and time.monotonic() - snapshot['at'] <= INVENTORY_TTL:
        return snapshot
    return None


def inventory_rows(groups, snapshot):
    """Attach a group only to a single identified app with a complete match.

    Return display rows and unused groups. Each group contributes memory and
    offers controls at most once, even if several app rows mention its scope.
    """
    by_process = defaultdict(set)
    group_by_id = {group['id']: group for group in groups}
    for group in groups:
        for member in group.get('members', ()):
            by_process[member['pid'], member['start']].add(group['id'])

    apps = {}
    group_apps = defaultdict(set)
    for window in snapshot['windows']:
        desktop_id = window.get('desktop_id')
        name = window.get('name')
        identified = (isinstance(desktop_id, str) and desktop_id.endswith('.desktop')
                      and len(desktop_id) <= 256 and isinstance(name, str) and 0 < len(name) <= 256)
        key = f"desktop:{desktop_id}" if identified else f"window:{window['window']}"
        window_class = window.get('window_class')
        hint = (window_class if not identified and isinstance(window_class, str)
                and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.+-]{0,79}', window_class) else None)
        app = apps.setdefault(key, dict(name=name if identified else None, hint=hint,
                                        count=0, groups=set(), missing=False))
        pid = window.get('pid')
        start = snapshot['starts'].get(pid) if type(pid) is int else None
        matches = (by_process.get((pid, start), set())
                   if start is not None and str(start) == window.get('start') else set())
        app['count'] += 1
        app['groups'].update(matches)
        app['missing'] |= len(matches) != 1
        for group_id in matches:
            group_apps[group_id].add(key)

    rows = []
    used = set()
    for key, app in apps.items():
        matches = app['groups']
        scope = next(iter(matches), None)
        group = None
        if (app['name'] and not app['missing'] and len(matches) == 1
                and len(group_apps[scope]) == 1 and not snapshot['truncated']):
            group = group_by_id[scope]
            used.add(scope)
        if group is not None:
            rows.append(dict(group, label=app['name'], window_count=app['count']))
        else:
            reason = ('inventory_incomplete' if snapshot['truncated'] else
                      'inventory_unmatched' if not matches else
                      'inventory_unidentified' if not app['name'] else
                      'inventory_partial' if app['missing'] else 'inventory_ambiguous')
            units = sorted({group_by_id[group_id]['unit'] for group_id in matches})
            rows.append(dict(id=f'inventory:{key}', label=app['name'],
                             window_count=app['count'], window_class=app['hint'],
                             observed_units=units, reason_code=reason))
    return rows, [group for group in groups if group['id'] not in used]
