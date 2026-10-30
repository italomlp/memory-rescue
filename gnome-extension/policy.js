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
        return this.ownerPid !== null && window.pid === this.ownerPid &&
            window.applicationId === 'io.github.memoryrescue.UI' &&
            window.normal && !window.transient && (!this.ownership || !!window.key);
    }

    track(window) {
        if (!this.eligible(window) || this.windows.has(window))
            return false;
        this.windows.set(window, {applied: !!this.ownership?.has(window)});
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
            if (!window.isSticky()) {
                entry.applied = true;
                window.stick();
                if (window.isSticky()) this.ownership?.remember(window);
            }
            if (window.isMinimized())
                window.unminimize();
        } else if (this.state === 'normal' && entry.applied) {
            entry.applied = false;
            window.unstick();
            if (!window.isSticky()) this.ownership?.forget(window);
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
