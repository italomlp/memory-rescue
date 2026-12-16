# Using Memory Rescue

Choose **System**, **English**, or **Português (Brasil)** under Settings → Language. System follows the session language, using Brazilian Portuguese for Portuguese locales and English for unsupported languages. The choice applies immediately and is saved separately for each user; it does not change intervention settings.

Under Settings → Renderer, choose **Automatic** or **Cairo (low memory)**. Automatic is the default and selects the normal GTK renderer. Cairo uses the lightweight Cairo renderer. This preference is per-user and takes effect after restarting the frontend; for example, run `systemctl --user restart memory-rescue-ui.service`. The CLI can read or set the preference with `memory-rescue renderer` or `memory-rescue renderer auto|cairo`.

## Tray, closing and quitting

During mandatory recovery, the bundled GNOME Shell extension keeps the recovery window and its confirmation dialogs on all workspaces, above ordinary windows, and restores them if minimized. The previous always-on-top state is preserved and restored when recovery ends. This depends on the extension and does not guarantee visibility above privileged system surfaces or every full-screen application. Once the window can be hidden, it returns to normal workspace behavior. The status line reports when the extension is unavailable or still waiting for GNOME to discover it. After a first installation, discovery may require signing out and in; the package does not restart the desktop. Automatic setup currently supports GNOME 46 and 50 with an existing, unredirected default user dconf database. Other profiles retain ordinary window behavior.

In a GNOME 46 X11 test, forcibly killing the Shell left application windows in orphaned Mutter frames, so cross-workspace recovery could not be re-established. If the window is unavailable, use the recovery commands below.

The controller and frontend remain resident and keep contacting the controller while the GTK window is absent. The GTK window is created when explicitly opened from the tray/application menu or when mandatory recovery requires it. Closing the window leaves the resident frontend, tray indicator and controller contact running. The tray indicator shows the current mode, paused-app count and controller disconnection. Its menu offers **Open Memory Rescue** and **Quit Memory Rescue**.

Quit suspends automatic intervention for your user and exits the frontend. It refuses to exit if paused applications or your pending actions need attention. Your saved mode and thresholds stay unchanged: reopening or the next graphical login restores them. A controller restart during the same boot retains the suspension. Other users and the shared controller are unaffected. The service does not restart after a normal quit; uninstall remains a separate operation.

Open **Settings** to choose automatic intervention. Settings show **Unsaved changes** until Apply settings succeeds, then **Saved for future sessions**. The window distinguishes saved mode, active mode and suspension. Enabling a new intervention mode still requires administrator authorization; session activation can only restore previously authorized preferences. Existing observation settings are preserved during migration; previous choices are not inferred from logs.

The indicator uses StatusNotifierItem/DBusMenu and requires a desktop tray host (provided by Ubuntu's AppIndicator extension). If unavailable, the frontend reports that it is still running and can be reopened from the application menu. No extra GTK3 bindings or indicator helper process are installed.

## Personal trial

1. Observe for a few days. Check suggestions, memory pressure, scope identities and unsupported groups.
2. Enable **Automatically pause applications**, leaving emergency force-quit off.
3. After validating application grouping and recovery, enable **Allow emergency force-quit** if desired.

Each enablement requires administrator authorization; emergency handling itself does not wait for authentication. Every eligible application can be selected. Independent systemd settings can still influence the kernel/oomd's own decisions.

The controller discovers process groups under the user manager. Action targets are isolated scopes inside the standard `app.slice` hierarchy. Unknown custom slices and `session.slice` are not eligible. Shared services, session infrastructure, empty/mixed-credential groups and groups frozen by something else are ineligible. Terminals and multiprocess applications can span scopes. A verified scope identifies the processes an action can affect. Root/foreign processes in delegated Docker scopes make those scopes ineligible. The tool does not move running processes or change launchers.

## Recovery controls

The home screen shows monitoring status and application controls. Important warnings and action messages appear in a labeled panel above the current screen. During mandatory recovery it returns to the home screen and presents the required steps. Settings, hiding the window, quitting Memory Rescue and pausing additional applications are unavailable until recovery completes. Application quit, force-quit and resume controls remain available when supported. Expand an application row to see its scope, swap, eligibility and recovery estimates. Charged group memory includes cache and kernel charges. Pause requests are confirmed by cgroup state; pausing does not itself release memory. Reclaim runs in bounded batches on a separate worker and may fail or recover less than requested. Swap/ZRAM are detected but never configured.

Resume uses conservative headroom assuming the group's swapped pages might return, then observes at least one second before another resume. Estimates exclude new allocations. The recovery panel shows available RAM, required headroom, additional available memory needed, unresolved pauses/actions, and each remaining blocker. Required amounts round upward. **Hide window** becomes available after all owned pauses and your pending actions resolve and fresh measurements show headroom above the configured target with full PSI below 1% for ten consecutive seconds. A visible countdown/progress bar explains the wait. New actions, stale samples or renewed pressure reset it; this timer is independent of the sixty-second emergency-budget reset.

Tool-paused scopes appear first. With the GNOME extension available, the main list shows applications with ordinary windows and their window counts. Expand an entry to see its scope, what each action affects, and why an action is unavailable. Applications in shared services or with no matching scope still appear. An unidentified window can show its window class as a hint. If an application spans scopes or shares one with another visible application, **Other process groups** lists the individual groups and their available controls. Each scope's memory is counted once.

If the window inventory is unavailable, the list shows process groups. Show-more controls load additional rows and keep owned pauses or keyboard-focused rows visible. The application menu can reopen Memory Rescue if Wayland prevents automatic focus.

Quit invokes the application's exported GTK Quit action when a matching application owns it. The application handles any save prompt. If native Quit is unavailable, close the application from its own window. Force Quit appears eight seconds after a Quit request for running applications, or immediately for tool-paused ones. Force Quit can discard unsaved work.

```sh
memory-rescue status
memory-rescue mode observe           # pause or emergency to enable automation
memory-rescue action UID:INODE pause
memory-rescue action UID:INODE resume
memory-rescue action UID:INODE quit
memory-rescue action UID:INODE force-quit
memory-rescue action UID:INODE resume --override  # explicit headroom override
memory-rescue export-logs > /tmp/memory-rescue-events.jsonl
```

If the GUI or normal client is unavailable, `memory-rescue recover` lists current state. Independent recovery with a failed controller:

```sh
sudo memory-rescue-controller --recover UID:INODE resume
# Or explicitly terminate that recorded group:
sudo memory-rescue-controller --recover UID:INODE force-quit
```

Only recorded tool-owned pauses can be recovered this way. A live controller handles the operation itself; a stopped controller uses its recovery state. No automatic mass-thaw is performed after crashes.

Open **Settings → Diagnostics and maintenance** for integration status, recent event details, log export and guarded uninstall.

See [architecture](architecture.md) for detection thresholds and [uninstall](uninstall.md) for removal.

## About Memory Rescue

Select **About** in the application window to see the installed version, developer credit, and a link to the project repository together in one dialog. The desktop launcher and tray use the Memory Rescue icon.
