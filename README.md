# Memory Rescue

Memory Rescue aims to bring Linux a memory-recovery experience similar to macOS when memory is exhausted. It monitors pressure and can pause applications, attempt reclamation, and offer recovery actions.

**Experimental:** automatic actions can interrupt applications or lose unsaved work. Install in observation mode and test gradually.

## Install and start

For Ubuntu 24.04 or later with systemd, cgroups v2 and GNOME, download the `amd64` or `arm64` Debian package from [Releases](https://github.com/italomlp/memory-rescue/releases), then:

```sh
sudo apt install ./memory-rescue_VERSION_ARCH.deb
memory-rescue show
```

Replace `VERSION` and `ARCH` (`amd64` or `arm64`) with the values in the downloaded filename.

The app starts in observation mode. Review its application groups before enabling automatic pausing or emergency termination. The tray menu opens or quits the app.

## Screenshots

Captured from Memory Rescue `0.2.1` on Ubuntu 24.04.5 LTS (GNOME 46 Wayland). The recovery screenshot uses bounded demo workloads and custom thresholds to illustrate automatic pausing safely; see the [validation record](docs/validation.md) for details and current limitations.

### Monitoring and application inventory

Shows available RAM, current intervention mode, and open GNOME applications paired with verified per-user scopes (`Pause` and `Quit` are offered only for isolated scopes).

![Memory Rescue home view showing available memory, open GNOME applications, and Pause/Quit controls](docs/images/01-home-monitoring.png)

### Automatic pause and mandatory recovery

Under memory pressure, Memory Rescue pauses eligible scopes, switches the tray icon to attention state, keeps the recovery window open until headroom stabilizes for 10 seconds, and puts paused applications first with `Resume` and `Force Quit` actions.

![Memory Rescue mandatory recovery view with two paused applications, memory headroom shortfall, and Resume/Force Quit buttons](docs/images/02-pressure-recovery.png)

### Settings

Configure language, optional low-memory Cairo rendering, opt-in automatic pausing or emergency termination (up to two applications per incident), and diagnostics/uninstall tools.

![Memory Rescue settings view with language, Cairo renderer option, opt-in intervention checkboxes, and diagnostics](docs/images/03-settings.png)

<details>
<summary>About dialog</summary>

![About Memory Rescue 0.2.1 dialog](docs/images/04-about.png)

</details>

## Documentation

- [User guide and recovery commands](docs/user-guide.md)
- [Uninstall completely](docs/uninstall.md)
- [Architecture and detection thresholds](docs/architecture.md)
- [Contributing](docs/contributing.md) and [build and test](docs/development.md)
- [Distribution and platform support](docs/distribution.md)
- [Security assessment and next steps](docs/security.md)
- [Release process](docs/releases.md)
- [Validation and remaining work](docs/validation.md)
- [Decisions](docs/decisions.md) and [changelog](CHANGELOG.md)
