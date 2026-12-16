# Security Policy

Memory Rescue is experimental and includes a privileged root controller (`memory-rescue-controller`) accessible over the system D-Bus.

## Supported Versions

Security fixes are applied on the `main` branch and included in subsequent releases. Only the latest release is supported while the project remains in `0.x` experimental development.

## Reporting a Vulnerability

Do **not** open a public GitHub issue for security vulnerabilities or exploit details.

Instead, report vulnerabilities privately through GitHub's **Private Vulnerability Reporting** feature on this repository (`Security` -> `Advisories` -> `Report a vulnerability`).

Include:

- A clear description of the issue and affected component (controller, D-Bus/Polkit boundary, systemd unit, Debian maintainer scripts, GTK frontend, or GNOME Shell extension).
- Reproduction steps or a minimal proof of concept using isolated buses or disposable scopes.
- Affected Memory Rescue version and Ubuntu / GNOME version.

Do **not** include credentials, process arguments, process environments, `/var/lib/memory-rescue/state.json`, or raw host logs containing private information.

## Threat Model and Known Limitations

See [docs/security.md](docs/security.md) for the current trust boundaries, implemented safeguards, and remaining hardening work before broader distribution.
