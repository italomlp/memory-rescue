// Pure window policy, isolated from Shell so identity and transitions are testable.
export class WorkspacePolicy {
    constructor(ownership = null) {
        this.state = 'unknown';
        this.ownerPid = null;
        this.windows = new Map();
        this.ownership = ownership;
    }

    setOwner(pid) {
        // Never operate on windows belonging to a vanished or replaced owner.
        this.ownerPid = pid;
    }

    eligible(window) {
        if (this.ownerPid === null || window.pid !== this.ownerPid || (this.ownership && !window.key))
            return false;
        if (window.transient) {
            const parent = window.parent;
            return !!parent && !parent.transient && parent.normal && parent.pid === this.ownerPid &&
                parent.applicationId === 'io.github.memoryrescue.UI' && (!this.ownership || !!parent.key);
        }
        return window.applicationId === 'io.github.memoryrescue.UI' && window.normal;
    }

    track(window) {
        if (!this.eligible(window) || this.windows.has(window))
            return false;
        this.windows.set(window, {applied: !!this.ownership?.has(window), releasing: false});
        this.apply(window);
        return true;
    }

    forget(window) {
        if (this.windows.has(window)) this.ownership?.forget(window);
        this.windows.delete(window);
    }

    update(state) {
        if (!['normal', 'mandatory', 'unknown'].includes(state))
            state = 'unknown';
        this.state = state;
        for (const window of this.windows.keys())
            this.apply(window);
    }

    apply(window) {
        const entry = this.windows.get(window);
        if (!entry || !this.eligible(window))
            return;
        if (this.state === 'mandatory') {
            entry.releasing = false;
            if (!window.isSticky()) {
                entry.applied = true;
                // Record intent before touching the window so a surviving UI
                // can reconcile it if the Shell disappears immediately after.
                this.ownership?.remember(window);
                window.stick();
            }
            if (window.isMinimized())
                window.unminimize();
        } else if (this.state === 'normal' && entry.applied) {
            if (window.isSticky() && !entry.releasing) {
                entry.releasing = true;
                window.unstick();
            }
            // Mutter may apply the change asynchronously. Retain ownership
            // until a subsequent property notification confirms it was undone.
            if (!window.isSticky()) {
                entry.applied = false;
                entry.releasing = false;
                this.ownership?.forget(window);
            }
        }
        // Unknown never changes workspace state: controller may have disconnected.
    }

    close() {
        this.state = 'unknown';
        for (const [window, entry] of this.windows) {
            if (entry.applied && this.eligible(window)) {
                window.unstick();
                if (!window.isSticky()) this.ownership?.forget(window);
            }
        }
        this.windows.clear();
    }
}
