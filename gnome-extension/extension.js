import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {WorkspacePolicy} from './policy.js';

const NAME = 'io.github.memoryrescue.UI';
const PATH = '/io/github/memoryrescue/Workspace';
const IFACE = 'io.github.memoryrescue.Workspace1';
const DBUS = 'org.freedesktop.DBus';
const DBUS_PATH = '/org/freedesktop/DBus';
const STATUS_XML = `<node><interface name="io.github.memoryrescue.WorkspaceIntegration1">
  <method name="GetStatus"><arg type="s" direction="out"/></method>
</interface></node>`;
const INVENTORY_XML = `<node><interface name="io.github.memoryrescue.ApplicationInventory1">
  <method name="GetWindows"><arg type="s" direction="out"/></method>
</interface></node>`;
const INVENTORY_LIMIT = 512;

export default class MemoryRescueExtension extends Extension {
    enable() {
        this.bus = Gio.DBus.session;
        this.owned = new Set();
        this.ownership = {
            has: (window, kind) => !!window.key && this.owned.has(this.ownershipKey(window, kind)),
            remember: (window, kind) => this.recordOwnership(window, kind, true),
            forget: (window, kind) => this.recordOwnership(window, kind, false),
        };
        this.policy = new WorkspacePolicy(this.ownership);
        this.statusObject = Gio.DBusExportedObject.wrapJSObject(STATUS_XML, this);
        this.statusObject.export(this.bus, '/io/github/memoryrescue/WorkspaceIntegration');
        this.inventoryObject = Gio.DBusExportedObject.wrapJSObject(INVENTORY_XML, this);
        this.inventoryObject.export(this.bus, '/io/github/memoryrescue/ApplicationInventory');
        this.windowProcesses = new WeakMap();
        this.generation = 0;
        this.serial = 0;
        this.windows = new Map();
        this.displaySignal = global.display.connect('window-created', (_display, win) => this.watchWindow(win));
        for (const actor of global.get_window_actors())
            this.watchWindow(actor.get_meta_window());
        this.nameWatch = Gio.bus_watch_name_on_connection(this.bus, NAME, Gio.BusNameWatcherFlags.NONE,
            (_connection, _name, owner) => this.ownerAppeared(owner),
            () => this.ownerVanished());
    }

    disable() {
        ++this.generation;
        Gio.bus_unwatch_name(this.nameWatch);
        this.unsubscribe();
        global.display.disconnect(this.displaySignal);
        for (const [window, record] of this.windows) {
            window.disconnect(record.notify);
            window.disconnect(record.unmanaged);
        }
        this.policy.close();
        this.statusObject.unexport();
        this.inventoryObject.unexport();
        this.windowProcesses = null;
        this.windows.clear();
        this.policy = null;
    }

    GetStatus() {
        if (!this.policy || this.policy.state === 'unknown') return 'unavailable';
        for (const window of this.policy.windows.keys())
            if (this.policy.eligible(window)) return 'active';
        return 'unavailable';
    }

    GetWindows() {
        const tracker = Shell.WindowTracker.get_default();
        const windows = [];
        for (const actor of global.get_window_actors()) {
            const window = actor.get_meta_window();
            if (!window || window.get_window_type() !== Meta.WindowType.NORMAL || window.get_transient_for())
                continue;
            if (windows.length === INVENTORY_LIMIT)
                return JSON.stringify({windows, truncated: true});
            // AppInfo supplies a desktop label. A window-backed app can use
            // the window title as its name, so never read its Shell label.
            const info = tracker.get_window_app(window)?.get_app_info();
            const pid = window.get_pid();
            const windowClass = window.get_wm_class() ?? '';
            const process = this.windowProcesses.get(window);
            if (pid > 0 && !process) {
                try {
                    const [, bytes] = GLib.file_get_contents(`/proc/${pid}/stat`);
                    const stat = new TextDecoder().decode(bytes);
                    const start = stat.slice(stat.lastIndexOf(')') + 1).trim().split(/\s+/)[19];
                    if (start)
                        this.windowProcesses.set(window, {pid, start});
                } catch (_) { /* A disappearing window can still be listed. */ }
            }
            const observed = this.windowProcesses.get(window);
            windows.push({
                window: window.get_stable_sequence(),
                pid,
                start: observed?.pid === pid ? observed.start : null,
                desktop_id: info?.get_id()?.slice(0, 256) ?? null,
                name: info?.get_display_name()?.slice(0, 256) ?? null,
                window_class: /^[A-Za-z][A-Za-z0-9_.+-]{0,79}$/.test(windowClass) ? windowClass : null,
            });
        }
        return JSON.stringify({windows, truncated: false});
    }

    unsubscribe() {
        if (this.subscription) {
            this.bus.signal_unsubscribe(this.subscription);
            this.subscription = 0;
        }
    }

    ownershipKey(window, kind) {
        return kind === 'above' ? `/above${window.key}` : window.key;
    }

    recordOwnership(window, kind, owned) {
        if (!window.key) return;
        const key = this.ownershipKey(window, kind);
        if (owned) this.owned.add(key); else this.owned.delete(key);
        this.bus.emit_signal(null, '/io/github/memoryrescue/Shell',
            'io.github.memoryrescue.WorkspaceOwner1', 'OwnershipChanged',
            new GLib.Variant('(sb)', [key, owned]));
    }

    call(destination, path, iface, method, parameters, replyType, done) {
        this.bus.call(destination, path, iface, method, parameters,
            new GLib.VariantType(replyType), Gio.DBusCallFlags.NONE, 2000, null,
            (bus, result) => {
                try { done(bus.call_finish(result).deep_unpack(), null); }
                catch (error) { done(null, error); }
            });
    }

    ownerVanished() {
        if (!this.policy) return;
        ++this.generation;
        this.unsubscribe();
        this.policy.setOwner(null);
        this.policy.update('unknown');
    }

    ownerAppeared(owner) {
        if (!this.policy) return;
        const generation = ++this.generation;
        this.unsubscribe();
        this.policy.setOwner(null);
        this.policy.update('unknown');
        const arg = new GLib.Variant('(s)', [owner]);
        this.call(DBUS, DBUS_PATH, DBUS, 'GetConnectionUnixUser', arg, '(u)', (uid, error) => {
            if (error || generation !== this.generation || !this.policy)
                return;
            let ownUid;
            try { ownUid = new Gio.Credentials().get_unix_user(); } catch (_) { return; }
            if (uid[0] !== ownUid)
                return;
            this.call(DBUS, DBUS_PATH, DBUS, 'GetConnectionUnixProcessID', arg, '(u)', (pid, pidError) => {
                if (pidError || generation !== this.generation || !this.policy)
                    return;
                this.loadOwnership(owner, pid[0], generation);
            });
        });
    }

    loadOwnership(owner, pid, generation) {
        this.call(owner, PATH, IFACE, 'GetOwnedWindows', null, '(as)', (owned, error) => {
            if (generation !== this.generation || !this.policy) return;
            if (error) {
                GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1000, () => {
                    if (generation === this.generation && this.policy)
                        this.loadOwnership(owner, pid, generation);
                    return GLib.SOURCE_REMOVE;
                });
                return;
            }
            this.owned = new Set(owned[0]);
            this.policy.setOwner(pid);
            for (const window of this.windows.keys()) this.checkWindow(window);
            this.subscription = this.bus.signal_subscribe(owner, IFACE, 'StateChanged', PATH, null,
                    Gio.DBusSignalFlags.NONE, (_c, _s, _p, _i, _n, params) => {
                        if (generation !== this.generation || !this.policy)
                            return;
                        ++this.serial;
                        this.policy.update(params.deep_unpack()[0]);
                    });
                const serial = this.serial;
                this.call(owner, PATH, IFACE, 'GetState', null, '(sb)', (state, stateError) => {
                    if (!stateError && generation === this.generation && serial === this.serial && this.policy)
                        this.policy.update(state[0]);
                });
        });
    }

    watchWindow(window) {
        if (!window || this.windows.has(window))
            return;
        const record = {
            notify: window.connect('notify', () => this.checkWindow(window)),
            unmanaged: window.connect('unmanaged', () => {
                const current = this.windows.get(window);
                if (!current) return;
                window.disconnect(current.notify);
                this.policy?.forget(current.wrapper);
                this.windows.delete(window);
            }),
            wrapper: null,
        };
        // The wrapper reads identity dynamically because a newly created window
        // can acquire its application id after window-created has fired.
        const extension = this;
        record.wrapper = {
            get pid() { return window.get_pid(); },
            get applicationId() { return window.get_gtk_application_id() || window.get_wm_class(); },
            get key() {
                const key = window.get_gtk_window_object_path?.();
                if (key) return key;
                const parent = extension.windows.get(window.get_transient_for())?.wrapper;
                return parent?.key ? `${parent.key}/transient_${window.get_stable_sequence()}` : null;
            },
            get normal() { return window.get_window_type() === Meta.WindowType.NORMAL; },
            get transient() { return window.get_transient_for() !== null; },
            get parent() { return extension.windows.get(window.get_transient_for())?.wrapper || null; },
            isAbove: () => window.is_above(),
            makeAbove: () => window.make_above(),
            unmakeAbove: () => window.unmake_above(),
            isSticky: () => window.is_on_all_workspaces(),
            stick: () => window.stick(),
            unstick: () => window.unstick(),
            isMinimized: () => window.minimized,
            unminimize: () => window.unminimize(),
        };
        this.windows.set(window, record);
        this.checkWindow(window);
    }

    checkWindow(window) {
        const record = this.windows.get(window);
        if (!record || !this.policy)
            return;
        this.policy.track(record.wrapper);
        this.policy.apply(record.wrapper);
    }
}
