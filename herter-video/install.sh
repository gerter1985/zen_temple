#!/bin/bash
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
chmod +x "$DIR/run.sh"

cat > "$APPS/herter-video.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Herter Video
GenericName=Відеопрогравач
Comment=Всеїдний відеопрогравач з VHS-анімацією, посиланнями та торентами
Exec=$DIR/run.sh %F
Icon=$DIR/assets/icon.svg
Terminal=false
Categories=AudioVideo;Video;Player;Qt;
Keywords=video;movie;player;torrent;відео;фільм;плеєр;торент;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi

echo "Готово. Herter Video додано в меню програм."
echo "Запуск: $DIR/run.sh"
