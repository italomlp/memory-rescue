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
