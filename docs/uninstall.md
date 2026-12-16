# Uninstall and recovery

## Complete uninstall

Use **Uninstall Completely** in the dialog or:

```sh
memory-rescue uninstall
# Equivalent package operation:
sudo apt purge memory-rescue
```

Uninstall disables new intervention, then refuses to proceed if an owned pause or pending action remains. Resume or quit those apps and retry. It also waits for recorded GNOME extension settings to be restored: sign in to each listed account, start Memory Rescue, let it restore the setting, and retry the command. If a settings profile cannot be verified, removal stops with an error rather than guessing. To abandon an uninstall attempt and restore the configured mode, use `memory-rescue cancel-uninstall`.

To restore the current account's extension settings without opening the window, start uninstall preparation first, resolve any paused applications, then run `memory-rescue restore-extension` from that account's GNOME session and retry uninstall.

If an upgrade stops because extension setup was interrupted, run `memory-rescue cancel-uninstall`, reopen Memory Rescue in the affected account, and retry the upgrade after setup completes.

The package removes its services, startup entry, authorization policy, extension files, executables and manifest, and deletes its root-owned settings/state/bounded logs. It restores the extension-list membership it changed for each recorded user. It stops running UI services before removing files. The uninstall transaction runs in an independent transient system service so stopping the UI cannot kill the package manager. Ordinary system journal/package-manager history and user-exported logs remain; existing memory configuration, shared libraries and build tools are untouched. Unexpected files in the owned state directory stop cleanup for inspection, rather than deleting unknown content.

The per-user language and renderer preferences are kept in the user configuration directory after package removal. Delete the Memory Rescue user configuration directory manually if you also want to remove those preferences.
