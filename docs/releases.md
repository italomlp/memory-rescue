# Releasing Memory Rescue

The private repository's **Test, package and release** workflow runs on main pushes, pull requests, manual dispatch and version-tag pushes. It uses a disposable Ubuntu 24.04 amd64 runner; Rust is installed by mise, native dependencies by apt. Package checks use both an isolated dpkg root and a real install and purge on the disposable runner.

Each run validates package versions, checks Rust formatting/Clippy/tests, runs Python and isolated D-Bus/tray/GTK tests, builds the Debian package and tests its install/purge. Build artifacts are retained for 14 days. Only successful version-tag runs publish a GitHub prerelease with:

- `memory-rescue_X.Y.Z_amd64.deb`
- `memory-rescue-X.Y.Z-source.tar.gz` (tracked source only)
- `SHA256SUMS`

## Publish a version

1. Update the version in Cargo.toml and packaging/debian/control, update Cargo.lock with `mise exec -- cargo check`, then update CHANGELOG.md and documentation.
2. Commit and push those changes.
3. Tag that commit and push the tag:

```sh
version=$(/usr/bin/python3 scripts/release-metadata.py)
git tag -a "v$version" -m "Memory Rescue $version"
git push origin "v$version"
```

The tag must exactly match `v` plus both package versions; mismatches fail. Watch the Actions run and download from the repository's Releases page. The workflow uses the built-in GITHUB_TOKEN; no personal release token is needed. Permissions to run Actions and consume private-repository Actions minutes follow the account's existing GitHub settings.

## Retry and install

A failed unpublished run can be rerun in GitHub Actions. Publication refuses to overwrite an existing release silently; inspect any partially uploaded release before retrying. Already published version tags should not be moved.

Download assets while authenticated to the private repository, then verify and install:

```sh
version=0.1.4
gh release download "v$version" --repo italomlp/memory-rescue
sha256sum --check SHA256SUMS
sudo apt install "./memory-rescue_${version}_amd64.deb"
```

New installs default to observation mode; upgrades retain settings. There is no automatic updater and no automatic host installation from CI. Checksums detect asset corruption; they are not a separate signing key. Real pressure and meeting-continuity acceptance remain personal trial work.

## Developer-only recovery-window check

`./scripts/test-gtk.sh` opens synthetic fixtures on an isolated bus and virtual display. Its offline client cannot call the real controller. Tests and synthetic fixtures are excluded from the installed package; the application and tray expose no preview command or menu item.
