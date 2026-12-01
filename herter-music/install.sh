#!/bin/bash
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
chmod +x "$DIR/run.sh"

cat > "$APPS/herter-music.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Herter Music
GenericName=Музичний програвач
Comment=Всеїдний музичний програвач з вініловою анімацією
Exec=$DIR/run.sh %F
Icon=$DIR/assets/icon.svg
Terminal=false
Categories=AudioVideo;Audio;Player;Qt;
Keywords=music;audio;player;музика;плеєр;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi

echo "Готово. Herter Music додано в меню програм."
echo "Запуск: $DIR/run.sh"
