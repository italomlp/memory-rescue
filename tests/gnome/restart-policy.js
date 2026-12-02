// Models replacement of a Shell policy while the frontend remains alive.
// The real Shell-crash window between a stick request and its notification
// still requires a separate integration test.
import {WorkspacePolicy} from '../../gnome-extension/policy.js';
const owned = new Set();
const token = (w, kind) => `${w.key}:${kind}`;
const store = {has: (w, kind) => owned.has(token(w, kind)), remember: (w, kind) => owned.add(token(w, kind)), forget: (w, kind) => owned.delete(token(w, kind))};
const window = {
    pid: 42, applicationId: 'io.github.memoryrescue.UI', key: '/test/window/1',
    normal: true, transient: false, sticky: false, above: false,
    isAbove() { return this.above; }, makeAbove() { this.above = true; }, unmakeAbove() { this.above = false; },
    isSticky() { return this.sticky; }, stick() { this.sticky = true; },
    unstick() { this.sticky = false; }, isMinimized() { return false; }, unminimize() {},
};
const oldPolicy = new WorkspacePolicy(store);
oldPolicy.setOwner(42); oldPolicy.track(window); oldPolicy.update('mandatory');
if (!window.sticky || !window.above || !owned.has(token(window, 'sticky')) || !owned.has(token(window, 'above'))) throw new Error('precondition failed');
const newPolicy = new WorkspacePolicy(store);
newPolicy.setOwner(42); newPolicy.track(window); newPolicy.update('normal');
if (window.sticky || window.above || owned.size) throw new Error('extension-owned sticky state not restored');
print('policy replacement ownership passed');
