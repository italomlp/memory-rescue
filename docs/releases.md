# Releasing Memory Rescue

Pull requests and pushes to `main` run the **Test, package and release** workflow on disposable native Ubuntu 24.04 amd64 and arm64 runners. Pushes containing only Markdown files or files under `docs/` skip the workflow; a push containing any other change runs it. Pull requests still run the checks, including documentation checks. The workflow checks versions, Rust, Python, isolated D-Bus/tray/GTK and GNOME integration, builds the Debian package, and tests install and purge. Artifacts are retained for 14 days. These runs do not publish releases. Version-tag pushes do not trigger publication. Manual release runs always rebuild and include the current documentation.

## Publish a version

1. Prepare a pull request against `main`: update the version in Cargo.toml and packaging/debian/control, update Cargo.lock with `mise exec -- cargo check`, and update CHANGELOG.md and relevant documentation. Merge it after review and checks. Multiple PRs can be merged between releases; no release branch is needed.
2. In GitHub Actions, open **Test, package and release**, select **Run workflow**, choose `main`, leave **retry** unchecked, and run it. The workflow uses the version committed to the selected `main` commit; it does not bump versions.
3. The workflow repeats the checks and package verification. After they succeed, it creates an annotated `vX.Y.Z` tag on that exact commit and publishes a GitHub prerelease with `memory-rescue_X.Y.Z_amd64.deb`, `memory-rescue_X.Y.Z_arm64.deb`, `memory-rescue-X.Y.Z-source.tar.gz` and `SHA256SUMS`. The Cargo and Debian versions must match; an existing tag causes a normal run to fail. Watch the Actions run and inspect the release.

The workflow uses `GITHUB_TOKEN`; only the publishing job has contents write permission. Never move a published tag. A manual run selected on a branch other than `main` cannot publish. Publication is serialized between manual runs.

## Retry and install

If validation or package verification fails before tagging, fix the problem, merge the correction and start a new normal run. If tagging succeeded but publication failed, inspect the Actions logs, the remote tag, and any partially created release first. The workflow refuses to overwrite an existing release. Resolve any partial release deliberately before retrying; preserve any already published assets and do not silently replace them.

Start a new manual run on the same `main` commit with **retry** selected only if the annotated remote tag still resolves to that exact commit. The retry rechecks and rebuilds before publication. If `main` has advanced, a new manual run cannot retry the old commit: inspect the original tag and artifacts and complete recovery manually using GitHub's release tools. Do not move the tag or publish assets from a different commit. A rerun retains its original inputs, so an original run with retry unchecked will refuse the existing tag; in that case use the new manual run while `main` still points to the tagged commit, or recover manually.

Download the release assets and verify before installing:

```sh
version=0.1.9
gh release download "v$version" --repo italomlp/memory-rescue
sha256sum --check SHA256SUMS
sudo apt install "./memory-rescue_${version}_$(dpkg --print-architecture).deb"
```

Repository access may be required. Checksums detect corruption; they are not a separate signing key. New installations default to observation mode, upgrades retain settings, and there is no automatic updater. Sustained real-pressure acceptance remains outstanding.

## Developer-only recovery-window check

`./scripts/test-gtk.sh` opens synthetic fixtures on an isolated bus and virtual display. Its offline client cannot call the real controller. Tests and synthetic fixtures are excluded from the installed package; the application and tray expose no preview command or menu item.
