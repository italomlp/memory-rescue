import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
const xml = `<node><interface name="test.memoryrescue.Shell">
  <method name="Inspect"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Act"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
  <method name="ReplacePolicy"><arg type="b" direction="out"/></method>
  <method name="Diagnose"><arg type="s" direction="out"/></method>
</interface></node>`;
export default class Probe extends Extension {
    enable() {
        this.object = Gio.DBusExportedObject.wrapJSObject(xml, this);
        this.object.export(Gio.DBus.session, '/test/memoryrescue/Shell');
    }
    disable() { this.object.unexport(); }
    Diagnose() {
        const extension = Main.extensionManager.lookup('memory-rescue@io.github.memoryrescue')?.stateObj;
        const policy = extension?.policy;
        return JSON.stringify({state: policy?.state, ownerPid: policy?.ownerPid,
            windows: [...(extension?.windows?.values() ?? [])].map(({wrapper: w}) => ({pid: w.pid, app: w.applicationId, key: w.key, normal: w.normal, transient: w.transient, eligible: policy?.eligible(w)}))});
    }
    ReplacePolicy() {
        const extension = Main.extensionManager.lookup('memory-rescue@io.github.memoryrescue')?.stateObj;
        if (!extension?.policy) return false;
        const [owner] = Gio.DBus.session.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'GetNameOwner', new GLib.Variant('(s)', ['io.github.memoryrescue.UI']),
            new GLib.VariantType('(s)'), Gio.DBusCallFlags.NONE, 2000, null).deep_unpack();
        extension.policy = new extension.policy.constructor(extension.ownership);
        extension.owned.clear();
        extension.ownerAppeared(owner);
        return true;
    }
    find(title) { return global.get_window_actors().map(a => a.meta_window).find(w => w && w.get_title() === title); }
    Inspect(title) {
        const w = this.find(title);
        return w ? JSON.stringify({pid: w.get_pid(), app: w.get_gtk_application_id(), wm: w.get_wm_class(), sticky: w.is_on_all_workspaces(), above: w.is_above(), stack: global.get_window_actors().findIndex(a => a.meta_window === w), minimized: w.minimized, workspace: w.get_workspace()?.index(), active: global.workspace_manager.get_active_workspace_index(), visibleOnActive: w.located_on_workspace(global.workspace_manager.get_active_workspace())}) : '';
    }
    Act(title, action) {
        const w = this.find(title);
        if (!w) return false;
        if (action === 'minimize') w.minimize();
        else if (action === 'activate') w.activate(global.get_current_time());
        else if (action === 'above') w.make_above();
        else if (action === 'unabove') w.unmake_above();
        else if (action === 'stick') w.stick();
        else if (action === 'unstick') w.unstick();
        else if (action === 'switch-first') global.workspace_manager.get_workspace_by_index(0).activate(global.get_current_time());
        else if (action === 'switch') {
            const manager = global.workspace_manager;
            if (manager.get_n_workspaces() < 2) manager.append_new_workspace(false, global.get_current_time());
            manager.get_workspace_by_index(1).activate(global.get_current_time());
        }
        else return false;
        return true;
    }
}
