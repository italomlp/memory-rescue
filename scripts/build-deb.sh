#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(/usr/bin/python3 scripts/release-metadata.py)
arch=$(dpkg --print-architecture)
case "$arch" in amd64|arm64) ;; *) echo "Unsupported architecture: $arch" >&2; exit 1 ;; esac
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
mise exec -- cargo build --release --locked
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
install -d "$build"/{DEBIAN,usr/bin,usr/lib/memory-rescue,usr/lib/systemd/system,usr/lib/systemd/user,usr/share/dbus-1/system.d,usr/share/polkit-1/actions,usr/share/applications,usr/share/doc/memory-rescue,etc/xdg/autostart}
install -m 755 "${CARGO_TARGET_DIR:-target}/release/memory-rescue-controller" "$build/usr/bin/"
printf "%s\n" "$version" > "$build/usr/lib/memory-rescue/VERSION"
install -d "$build/usr/share/icons/hicolor/scalable/apps" "$build/usr/share/icons/hicolor/symbolic/apps"
install -m 644 packaging/icons/io.github.memoryrescue.svg "$build/usr/share/icons/hicolor/scalable/apps/"
install -m 644 packaging/icons/io.github.memoryrescue-symbolic.svg "$build/usr/share/icons/hicolor/symbolic/apps/"
install -m 644 frontend/*.py "$build/usr/lib/memory-rescue/"
install -d "$build/usr/lib/memory-rescue/locales"
install -m 644 frontend/locales/*.json "$build/usr/lib/memory-rescue/locales/"
cat > "$build/usr/bin/memory-rescue" <<'SH'
#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
exec /usr/bin/python3 /usr/lib/memory-rescue/cli.py "$@"
SH
chmod 755 "$build/usr/bin/memory-rescue"
install -m 644 packaging/systemd/memoryrescue.slice packaging/systemd/memory-rescue-controller.service "$build/usr/lib/systemd/system/"
install -m 644 packaging/systemd/memory-rescue-ui.service "$build/usr/lib/systemd/user/"
install -m 644 packaging/dbus/*.conf "$build/usr/share/dbus-1/system.d/"
install -m 644 packaging/polkit/*.policy "$build/usr/share/polkit-1/actions/"
install -m 644 packaging/desktop/io.github.memoryrescue.desktop "$build/usr/share/applications/"
install -m 644 packaging/desktop/io.github.memoryrescue-autostart.desktop "$build/etc/xdg/autostart/io.github.memoryrescue.desktop"
install -m 644 README.md LICENSE CHANGELOG.md SECURITY.md "$build/usr/share/doc/memory-rescue/"
install -d "$build/usr/share/doc/memory-rescue/docs"
install -m 644 docs/*.md "$build/usr/share/doc/memory-rescue/docs/"
install -d "$build/usr/share/gnome-shell/extensions/memory-rescue@io.github.memoryrescue"
install -m 644 gnome-extension/*.js gnome-extension/metadata.json "$build/usr/share/gnome-shell/extensions/memory-rescue@io.github.memoryrescue/"
sed "s/^Architecture:.*/Architecture: $(dpkg --print-architecture)/" packaging/debian/control > "$build/DEBIAN/control"
install -m 755 packaging/debian/{postinst,prerm,postrm} "$build/DEBIAN/"
(cd "$build"; find usr etc -type f | LC_ALL=C sort) > "$build/usr/share/doc/memory-rescue/installed-files.txt"
mkdir -p dist
dpkg-deb --root-owner-group --build "$build" "dist/memory-rescue_${version}_${arch}.deb"
