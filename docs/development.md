# Development and building

## Build and install

Target: Ubuntu 24.04+ on amd64 or arm64, systemd 255+, cgroups v2, PSI, GTK 4.14+, local graphical session. GNOME is the first tested desktop. Capability failures disable intervention. Foreign/shared scopes remain visible but unmanageable.

Rust/Cargo are managed by **mise** (`mise trust && mise install`). Native runtime dependencies are apt-managed: Python3/PyGObject, GTK4, systemd, D-Bus and polkit. GCC is required to link; Xvfb/xauth are used only for virtual-display tests. The GTK frontend uses Ubuntu's Python bindings; the pressure controller is native Rust.

```sh
mise trust
mise install
mise exec -- cargo test --locked
/usr/bin/python3 -m unittest discover -s tests -p 'test_*.py'
./scripts/build-deb.sh
sudo apt install ./dist/memory-rescue_VERSION_ARCH.deb
memory-rescue show
```

Installation starts the controller **in observation mode** and the hidden resident frontend. Open “Memory Rescue” from the application menu to inspect status. It does not pause or terminate automatically until you enable those settings. Manual controls are available for isolated scopes.

The package enables the system controller at boot. An XDG autostart entry starts the user UI service in graphical sessions. Controller and frontend services have bounded memory limits; controller memory protection is allocated through its own system slice. Frontend MemoryLow is best-effort and depends on ancestor protections. No broad user-session protection overrides are installed. The compositor is not reserved by this software, so sudden exhaustion/driver stalls can still prevent rendering.

See [release instructions](releases.md) for the automated prerelease workflow.

Build on the target architecture; replace `ARCH` with `amd64` or `arm64`. The package embeds the validated Debian/Cargo version for the About dialog.
