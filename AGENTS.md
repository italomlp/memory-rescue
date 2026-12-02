# Agent guidance

Memory Rescue is an experimental Linux memory-pressure recovery tool. Its Ubuntu MVP uses a Rust system controller, a GTK4/Python frontend, system D-Bus, and a GNOME Shell extension. New installations default to observation; intervention is opt-in.

## Working here

- Follow the user's instructions and review the relevant documentation before changing behavior.
- Follow Semantic Versioning for releases and Conventional Commits for commit messages.
- Follow Git Flow for branch roles and use conventional, descriptive branch names: `feature/<topic>`, `bugfix/<topic>`, `release/<version>`, and `hotfix/<topic>`. Never include the agent name in a branch name; honor any explicit user instruction for a branch name or workflow.
- Preserve verified per-user scope targeting, identity revalidation, pause ownership, recovery controls, and guarded uninstall. Never target broad slices or infer isolation from application names.
- Preserve existing kernel and systemd OOM protections. Pausing alone does not free memory. Treat automatic termination as a bounded emergency fallback.
- Do not deliberately exhaust the working desktop's memory. Use isolated buses, disposable scopes, or a constrained VM for disruptive tests. Ask before changing host settings or installing packages unless already authorized.
- Use mise for supported development tools such as Rust, and apt for native dependencies. Follow the existing [build and test instructions](docs/development.md).
- After completing any work, check whether documentation needs updating and make necessary changes. For a new feature, decide whether an existing page fits or a focused new page is needed; prefer the existing page when appropriate. Keep release and validation evidence accurate.
- Do not commit credentials, process arguments, environments, runtime state, raw host logs, or generated build artifacts.

## Documentation

- [Architecture and detection](docs/architecture.md) and [decisions](docs/decisions.md): design, safeguards, and rationale. Later decisions supersede earlier ones where noted.
- [Development](docs/development.md), [releases](docs/releases.md), and [uninstall](docs/uninstall.md): commands and lifecycle.
- [Progress](docs/progress.md), [validation](docs/validation.md), and [roadmap](docs/roadmap.md): current state, evidence, and remaining work.
- [User guide](docs/user-guide.md) and [changelog](CHANGELOG.md): behavior and releases.
- [Implementation records](docs/implementation/): dated evidence and history, not current instructions. Prefer the current pages when records differ.
