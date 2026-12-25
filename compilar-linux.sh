#!/bin/sh
# Gera dist/neoshell-Ubuntu.deb para o Ubuntu 26.04. Precisa só do que o Ubuntu já traz e de python3-pil.
set -eu
cd "$(dirname "$0")"
VERSAO=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" neoshell_core.py)
RAIZ=$(mktemp -d)
trap 'rm -rf "$RAIZ"' EXIT
APP="$RAIZ/usr/share/neoshell"
umask 022
chmod 755 "$RAIZ"

install -d "$APP/apk" "$RAIZ/DEBIAN" "$RAIZ/usr/bin" "$RAIZ/usr/share/applications" \
    "$RAIZ/usr/share/icons/hicolor/256x256/apps" "$RAIZ/usr/share/doc/neoshell"
install -m 644 NeoShell.py neoshell_core.py neoshell_screen.py neoshell_video.py neoshell_audio.py neoshell_ws.py neoshell_linux.py neoshell.ico "$APP"
cp -r static "$APP/static"
cp -r apk/www "$APP/apk/www"
install -m 644 README.md CHANGELOG.md "$RAIZ/usr/share/doc/neoshell"
install -m 644 LICENSE "$RAIZ/usr/share/doc/neoshell/copyright"
python3 -c "import sys; from PIL import Image; Image.open('neoshell.ico').save(sys.argv[1])" \
    "$RAIZ/usr/share/icons/hicolor/256x256/apps/neoshell.png"

cat > "$RAIZ/usr/bin/neoshell" <<'FIM'
#!/bin/sh
# -s: ignora pacotes do pip na pasta pessoal, que podem ser de outra versão do Qt.
exec /usr/bin/python3 -s /usr/share/neoshell/NeoShell.py "$@"
FIM
cat > "$RAIZ/usr/share/applications/neoshell.desktop" <<'FIM'
[Desktop Entry]
Type=Application
Name=NeoShell
Comment=Controle este PC pelo celular, na rede local
Exec=neoshell
Icon=neoshell
Terminal=false
Categories=Network;RemoteAccess;
Keywords=celular;controle;remoto;tela;
FIM
cat > "$RAIZ/DEBIAN/control" <<FIM
Package: neoshell
Version: $VERSAO
Architecture: all
Maintainer: NeoShell em português do Brasil <neoshell@localhost>
Section: net
Priority: optional
Installed-Size: $(du -sk "$RAIZ/usr" | cut -f1)
Depends: python3 (>= 3.12), python3-pyqt6, python3-qrcode, python3-pil, python3-psutil, python3-av, python3-gi, gir1.2-gstreamer-1.0, gir1.2-gst-plugins-base-1.0, gstreamer1.0-plugins-base, gstreamer1.0-pipewire, libxkbcommon0, libglib2.0-bin, wireplumber, xdg-utils, qt6-svg-plugins, qt6-translations-l10n
Recommends: gnome-shell, gnome-shell-extension-appindicator, ufw, pkexec, libgtk-3-bin, resources | gnome-system-monitor
Homepage: https://github.com/borges-tecnologias/NeoShell
Description: Controle o PC pelo celular na rede local
 Mostra e controla a tela, o volume, a música e a energia do PC pelo celular,
 com um app Android ou pelo navegador, sem nuvem e sem conta.
FIM
find "$RAIZ/usr" -type d -exec chmod 755 {} +
find "$RAIZ/usr" -type f -exec chmod 644 {} +
chmod 755 "$RAIZ/usr/bin/neoshell"

mkdir -p dist
dpkg-deb --root-owner-group --build "$RAIZ" dist/neoshell-Ubuntu.deb
