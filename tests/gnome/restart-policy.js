// Models replacement of a Shell policy while the frontend remains alive.
// The real Shell-crash window between a stick request and its notification
// still requires a separate integration test.
import {WorkspacePolicy} from '../../gnome-extension/policy.js';
const owned = new Set();
const store = {has: w => owned.has(w.key), remember: w => owned.add(w.key), forget: w => owned.delete(w.key)};
const window = {
    pid: 42, applicationId: 'io.github.memoryrescue.UI', key: '/test/window/1',
    normal: true, transient: false, sticky: false,
    isSticky() { return this.sticky; }, stick() { this.sticky = true; },
    unstick() { this.sticky = false; }, isMinimized() { return false; }, unminimize() {},
};
const oldPolicy = new WorkspacePolicy(store);
oldPolicy.setOwner(42); oldPolicy.track(window); oldPolicy.update('mandatory');
if (!window.sticky || !owned.has(window.key)) throw new Error('precondition failed');
const newPolicy = new WorkspacePolicy(store);
newPolicy.setOwner(42); newPolicy.track(window); newPolicy.update('normal');
if (window.sticky || owned.size) throw new Error('extension-owned sticky state not restored');
print('policy replacement ownership passed');
