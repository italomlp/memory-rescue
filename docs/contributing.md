# Contributing

Memory Rescue is experimental. Read the [architecture](architecture.md), [decisions](decisions.md) and [development guide](development.md) before changing behavior. Preserve verified per-user scope targeting, identity revalidation, pause ownership, recovery controls, guarded uninstall, and existing kernel and systemd OOM protections. Never deliberately exhaust a working desktop; use disposable scopes, isolated buses or a constrained VM.

## Workflow

1. Open an issue or discuss significant changes before investing in them. Branch from `main` in your fork or a short-lived repository branch.
2. Make focused changes and update relevant documentation. Do not commit credentials, process arguments, environments, runtime state, raw host logs or build artifacts. Repository-only README screenshots live under `docs/images/` (captured in a clean VM without personal data) and are intentionally excluded from the `.deb` package.
3. Run the checks applicable to your change using [development instructions](development.md). Pull requests and pushes to `main` also run CI; explain any checks you could not run.
4. Open a pull request against `main`, describing the problem, changes, validation and remaining risks. Address review and CI feedback before merging. Multiple PRs may accumulate between releases.

Use [Conventional Commits](https://www.conventionalcommits.org/) as the default for new commit messages and pull request titles, for example `docs: explain platform support` or `fix(controller): reject stale identity`. Use `feat`, `fix`, `docs`, `test`, `refactor`, `build`, or another appropriate type; mark breaking changes as described by the specification. Existing history is unchanged and no automated message enforcement is required.

Releases use tags on `main`, not release branches. See [releases](releases.md).

For interface translations and adding a language, see [translations](translations.md).
