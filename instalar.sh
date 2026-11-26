#!/bin/sh
# Instala o Monitor de Bateria para o usuário atual.
#   ./instalar.sh              instala (pede a senha do sudo para a regra udev)
#   ./instalar.sh --autostart  instala e abre sozinho no login
#   ./instalar.sh --remover    desinstala
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
APP_ID="io.github.monitorbateria"
REGRA="70-monitor-bateria.rules"
APPS="$HOME/.local/share/applications"
ICONES="$HOME/.local/share/icons/hicolor/scalable/apps"
AUTO="$HOME/.config/autostart"

if [ "$1" = "--remover" ]; then
  rm -f "$APPS/$APP_ID.desktop" "$AUTO/$APP_ID.desktop" "$ICONES/$APP_ID.svg"
  if [ -f "/etc/udev/rules.d/$REGRA" ]; then
    sudo rm -f "/etc/udev/rules.d/$REGRA"
    sudo udevadm control --reload
  fi
  echo "Removido. Os registros continuam em ~/.local/share/monitor-bateria"
  exit 0
fi

# 1. dependências (Python + GTK4 + libadwaita)
if ! python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')" 2>/dev/null; then
  echo "Instalando GTK4/libadwaita para Python..."
  sudo apt-get install -y python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
fi

# 2. permissão para ler o receptor do mouse e o dongle do fone
if ! cmp -s "$DIR/$REGRA" "/etc/udev/rules.d/$REGRA"; then
  echo "Instalando regra udev (precisa de sudo)..."
  sudo cp "$DIR/$REGRA" /etc/udev/rules.d/
  sudo udevadm control --reload
  sudo udevadm trigger
fi

# 3. ícone e atalho no menu
mkdir -p "$APPS" "$ICONES"
cp "$DIR/icone.svg" "$ICONES/$APP_ID.svg"
cat > "$APPS/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Bateria
Comment=Bateria do mouse e do fone
Exec=python3 "$DIR/app.py"
Path=$DIR
Icon=$APP_ID
StartupWMClass=$APP_ID
Categories=Utility;
EOF
# atalhos antigos (versão anterior do instalador)
rm -f "$APPS/monitor-bateria.desktop" "$AUTO/monitor-bateria.desktop"
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo "Atalho criado no menu: Bateria"

# 4. abrir no login (opcional)
if [ "$1" = "--autostart" ]; then
  mkdir -p "$AUTO"
  cp "$APPS/$APP_ID.desktop" "$AUTO/"
  echo "Vai abrir sozinho no login"
fi
