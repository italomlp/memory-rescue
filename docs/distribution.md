# Distribution and platform support

Memory Rescue targets experimental Ubuntu 24.04+ amd64 and arm64 Debian packages starting with 0.1.8. The controller is a privileged host service, with systemd and cgroups v2, PSI, system D-Bus and polkit integration. The GTK frontend and optional GNOME Shell extension have separate desktop and session requirements. A package building successfully does not establish that intervention, recovery, upgrades or removal are safe on a platform. See [validation](validation.md) for evidence and open limitations.

## Packaging decision

We do not currently plan AppImage, Flatpak or Snap packages. This is a project maintenance and security decision, not a claim that these formats can never support any part of the product.

- [AppImage](https://docs.appimage.org/user-guide/faq.html) centers on a runnable application bundle. The host controller, service, D-Bus and polkit configuration, extension setup, updates and guarded removal would still require a separate privileged installation and lifecycle.
- [Flatpak](https://docs.flatpak.org/en/latest/introduction.html) is designed for sandboxed desktop applications and does not export systemd services to the host. A frontend would need an independently installed host controller and a carefully scoped system-bus connection, with compatible versions and coordinated removal.
- [Snap](https://ubuntu.com/docs/snapcraft/9/explanation/services-daemons/) supports services, but its [confinement](https://snapcraft.io/docs/explanation/security/snap-confinement/) and interfaces must accommodate privileged cgroup control, D-Bus, polkit and desktop integration. Establishing and maintaining those permissions and uninstall guarantees would require separate work and review.

Native host packages are the initial direction. A future change in architecture or evidence could justify revisiting this decision; there is no current frontend-only package commitment.

## Candidates and acceptance

| Candidate | Packaging direction | Work before support claims |
|---|---|---|
| Ubuntu 24.04+ amd64 | Existing `.deb` | Complete constrained-pressure, crash/recovery, multi-session and workload acceptance in disposable VMs. |
| Ubuntu 24.04+ arm64 | Native `.deb` planned in 0.1.8 release workflow | Verify the native CI build and complete independent installation, recovery, and workload acceptance in an ARM64 VM. |
| Debian and Ubuntu derivatives | Evaluate native Debian packages per release | Verify dependency versions, service and desktop integration, upgrade and purge; do not assume derivative compatibility. |
| Fedora Workstation | Evaluate RPM and Fedora service packaging | Test SELinux policy, package lifecycle, GNOME version, dependencies and cgroup/session layouts in a VM. |
| Arch Linux | Evaluate native package build and distribution policy | Test rolling dependency and GNOME changes, package lifecycle and session layouts in a VM. |
| openSUSE | Evaluate RPM per supported release | Test its security policy, dependency versions and service/desktop lifecycle in a VM. |

Start with Ubuntu acceptance, then Fedora and Arch in disposable VMs; evaluate other candidates as capacity and evidence allow. Test install, observation default, isolated targeting and recovery, opt-in intervention under constrained pressure, upgrades, crash/restart and guarded removal. Record distribution and version, kernel, architecture, systemd, cgroups v2, PSI, polkit, GTK/Python, session type and desktop/GNOME Shell version. Also test multi-user isolation. GNOME extension automatic setup currently supports only GNOME 46 and 50 under its documented settings restrictions; other desktops and architectures require independent validation. Unsupported capabilities must remain fail-closed. See [user guide](user-guide.md) and [roadmap](roadmap.md).
