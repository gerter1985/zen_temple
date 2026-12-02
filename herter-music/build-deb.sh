#!/bin/bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="herter-music"
VERSION="1.5.3"
ARCH="all"
PKG="${APP}_${VERSION}_${ARCH}"
OUT_DIR="${1:-$DIR/dist}"

mkdir -p "$OUT_DIR"
WORK="$(mktemp -d /tmp/herter-music-deb.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

ROOT="$WORK/$PKG"
mkdir -p "$ROOT/DEBIAN"
mkdir -p "$ROOT/opt/$APP/assets"
mkdir -p "$ROOT/usr/bin"
mkdir -p "$ROOT/usr/share/applications"
mkdir -p "$ROOT/usr/share/icons/hicolor/scalable/apps"
mkdir -p "$ROOT/usr/share/pixmaps"

for file in main.py engine.py library.py youtube.py icons.py theme.py vinyl.py widgets.py settings.py miniplayer.py; do
    install -m 644 "$DIR/$file" "$ROOT/opt/$APP/$file"
done
install -m 644 "$DIR/assets/icon.svg" "$ROOT/opt/$APP/assets/icon.svg"
install -m 644 "$DIR/assets/icon.svg" "$ROOT/usr/share/icons/hicolor/scalable/apps/$APP.svg"
install -m 644 "$DIR/assets/icon.svg" "$ROOT/usr/share/pixmaps/$APP.svg"

cat > "$ROOT/usr/bin/$APP" <<'LAUNCHER'
#!/bin/sh
exec python3 /opt/herter-music/main.py "$@"
LAUNCHER
chmod 755 "$ROOT/usr/bin/$APP"

cat > "$ROOT/usr/share/applications/$APP.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Herter Music
GenericName=Музичний програвач
Comment=Всеїдний музичний програвач з вініловою анімацією
Exec=$APP %F
TryExec=$APP
Icon=$APP
Terminal=false
Categories=AudioVideo;Audio;Player;Qt;
Keywords=music;audio;player;музика;плеєр;
StartupNotify=true
DESKTOP
chmod 644 "$ROOT/usr/share/applications/$APP.desktop"

cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: $APP
Version: $VERSION
Section: sound
Priority: optional
Architecture: $ARCH
Depends: python3 (>= 3.8), python3-pyqt5, python3-mutagen, mpv, ffmpeg, yt-dlp | youtube-dl, xdg-utils
Maintainer: Herter OS <herter@localhost>
Installed-Size: __SIZE__
Description: Herter Music - всеїдний музичний програвач
 Herter Music — музичний плеєр для Herter OS з вініловою анімацією,
 обкладинками альбомів, плейлистом, пошуком і зрозумілими налаштуваннями.
 Відтворення практично будь-яких аудіоформатів забезпечує рушій mpv.
CONTROL

SIZE="$(du -sk "$ROOT" | cut -f1)"
sed -i "s/__SIZE__/$SIZE/" "$ROOT/DEBIAN/control"

cat > "$ROOT/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t -q /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
exit 0
POSTINST
chmod 755 "$ROOT/DEBIAN/postinst"

cat > "$ROOT/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
exit 0
POSTRM
chmod 755 "$ROOT/DEBIAN/postrm"

if dpkg-deb --help 2>/dev/null | grep -q -- '--root-owner-group'; then
    dpkg-deb --build --root-owner-group "$ROOT" "$OUT_DIR/$PKG.deb" >/dev/null
else
    fakeroot dpkg-deb --build "$ROOT" "$OUT_DIR/$PKG.deb" >/dev/null
fi

echo "$OUT_DIR/$PKG.deb"
