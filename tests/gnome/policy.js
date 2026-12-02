import {WorkspacePolicy} from '../../gnome-extension/policy.js';
function check(value, message) { if (!value) throw new Error(message); }
function win(pid, id = 'io.github.memoryrescue.UI', sticky = false, normal = true, transient = false) {
    return {pid, applicationId: id, normal, transient, sticky, above: false, minimized: false,
        isAbove() { return this.above; }, makeAbove() { this.above = true; },
        unmakeAbove() { this.above = false; },
        isSticky() { return this.sticky; }, stick() { this.sticky = true; },
        unstick() { this.sticky = false; }, isMinimized() { return this.minimized; },
        unminimize() { this.minimized = false; }};
}
const p = new WorkspacePolicy();
const main = win(42), sticky = win(42, 'io.github.memoryrescue.UI', true);
p.setOwner(42);
check(p.track(main), 'main accepted');
check(p.track(sticky), 'pre-sticky accepted');
check(!p.track(win(43)), 'other process rejected');
check(!p.track(win(42, 'other')), 'other identity rejected');
check(!p.track(win(42, undefined, false, false)), 'non-normal rejected');
check(!p.track(win(42, undefined, false, true, true)), 'transient rejected');
sticky.above = true;
const confirmation = win(42, 'dialog', false, false, true);
confirmation.parent = main;
check(p.track(confirmation), 'verified recovery confirmation accepted');
const unrelatedDialog = win(43, 'dialog', false, false, true);
unrelatedDialog.parent = main;
check(!p.track(unrelatedDialog), 'other process confirmation rejected');
const wrongParent = win(42, 'dialog', false, false, true);
wrongParent.parent = win(42, 'other');
check(!p.track(wrongParent), 'confirmation of unrelated parent rejected');
p.update('mandatory');
check(main.sticky && sticky.sticky && confirmation.sticky, 'mandatory sticks parent and confirmation');
check(main.above && sticky.above && confirmation.above, 'mandatory places parent and confirmation above');
main.minimized = true; p.apply(main); check(!main.minimized, 'mandatory unminimizes');
p.update('unknown'); check(main.sticky && main.above, 'disconnect preserves state');
p.update('normal'); check(!main.sticky && sticky.sticky && !confirmation.sticky, 'normal restores only owned stick');
check(!main.above && sticky.above && !confirmation.above, 'normal restores only owned above state');
p.update('mandatory'); p.setOwner(null); p.update('normal');
check(main.sticky, 'vanished owner cannot be modified');
p.setOwner(42); p.close(); check(!main.sticky && sticky.sticky && !main.above && sticky.above, 'disable restores owned states');
print('workspace policy passed');
// GTK property notifications can be delivered synchronously while mutating.
const q = new WorkspacePolicy();
q.setOwner(42);
const reentrant = win(42);
reentrant.stick = function () { this.sticky = true; q.apply(this); };
reentrant.unstick = function () { this.sticky = false; q.apply(this); };
reentrant.makeAbove = function () { this.above = true; q.apply(this); };
reentrant.unmakeAbove = function () { this.above = false; q.apply(this); };
q.track(reentrant); q.update('mandatory'); q.update('normal');
check(!reentrant.sticky && !reentrant.above, 'synchronous notifications do not reapply window states');
q.update('mandatory'); q.close();
check(!reentrant.sticky && !reentrant.above, 'disable restores both states');

// A trusted owner store survives replacement of the policy object. It records
// only changes actually applied by the extension, never pre-existing sticks.
const owned = new Set();
const token = (w, kind) => `${w.key}:${kind}`;
const store = {has: (w, kind) => owned.has(token(w, kind)), remember: (w, kind) => owned.add(token(w, kind)), forget: (w, kind) => owned.delete(token(w, kind))};
const restartedWindow = win(42);
restartedWindow.key = '/io/github/memoryrescue/window/1';
const beforeRestart = new WorkspacePolicy(store);
beforeRestart.setOwner(42); beforeRestart.track(restartedWindow); beforeRestart.update('mandatory');
const afterRestart = new WorkspacePolicy(store);
afterRestart.setOwner(42); afterRestart.track(restartedWindow); afterRestart.update('normal');
check(!restartedWindow.sticky && !restartedWindow.above && !owned.has(token(restartedWindow, 'sticky')) && !owned.has(token(restartedWindow, 'above')), 'restart restores extension-owned stick');
const delayed = win(42);
delayed.key = '/test/delayed';
const delayedPolicy = new WorkspacePolicy(store);
delayedPolicy.setOwner(42); delayedPolicy.track(delayed); delayedPolicy.update('mandatory');
delayed.unstick = function () { this.requested = true; };
delayedPolicy.update('normal');
check(delayed.requested && owned.has(token(delayed, 'sticky')), 'ownership retained while Mutter is still releasing');
delayed.sticky = false; delayedPolicy.apply(delayed);
check(!owned.has(token(delayed, 'sticky')), 'ownership cleared after release is observed');

const delayedAbove = win(42);
delayedAbove.key = '/test/delayed-above';
const abovePolicy = new WorkspacePolicy(store);
abovePolicy.setOwner(42); abovePolicy.track(delayedAbove); abovePolicy.update('mandatory');
delayedAbove.unmakeAbove = function () { this.requestedAbove = true; };
abovePolicy.update('normal');
check(delayedAbove.requestedAbove && owned.has(token(delayedAbove, 'above')), 'above ownership retained until release');
delayedAbove.above = false; abovePolicy.apply(delayedAbove);
check(!owned.has(token(delayedAbove, 'above')), 'above ownership cleared after release');

const cycle = win(42);
cycle.key = '/test/cycle';
const cyclePolicy = new WorkspacePolicy(store);
cyclePolicy.setOwner(42); cyclePolicy.track(cycle); cyclePolicy.update('mandatory');
cycle.unmakeAbove = function () { this.requests = (this.requests || 0) + 1; };
cyclePolicy.update('normal'); cyclePolicy.update('mandatory'); cyclePolicy.update('normal');
check(cycle.requests === 2, 'new mandatory cycle allows another above release');
