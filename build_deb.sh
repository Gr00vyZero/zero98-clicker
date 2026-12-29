#!/bin/sh
# Builds dist/<APP_ID>_<VERSION>_all.deb for the CardputerZero launcher (stock or Gh0st OS).
set -e
cd "$(dirname "$0")"
eval "$(tr -d '\r' < app.env)"
V=$(tr -d ' \r\n' < VERSION)
ROOT=build/$APP_ID
SHARE=/usr/share/APPLaunch/share/$APP_ID
rm -rf build && mkdir -p "$ROOT/DEBIAN" dist

mkdir -p "$ROOT$SHARE"
cp -r src/. "$ROOT$SHARE/"; cp -r assets "$ROOT$SHARE/assets"
find "$ROOT$SHARE" -name '__pycache__' -prune -exec rm -rf {} +
mkdir -p "$ROOT/usr/share/APPLaunch/bin"
printf '#!/bin/sh\ncd %s\nexec /usr/bin/python3 %s/main.py "$@"\n' "$SHARE" "$SHARE" \
    > "$ROOT/usr/share/APPLaunch/bin/$APP_ID"
chmod 755 "$ROOT/usr/share/APPLaunch/bin/$APP_ID"
install -D -m 644 assets/icon.png "$ROOT/usr/share/APPLaunch/share/images/$APP_ID.png"
mkdir -p "$ROOT/usr/share/APPLaunch/applications"
cat > "$ROOT/usr/share/APPLaunch/applications/$APP_ID.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=$APP_DESC
Exec=/usr/share/APPLaunch/bin/$APP_ID
Terminal=false
Sysplause=true
Icon=share/images/$APP_ID.png
Categories=Utility;
StartupNotify=false
DESK

# Root helper, started through sudo (which asks for the password) while the app runs
install -D -m 755 system/helper "$ROOT/usr/lib/clicker/helper"
install -D -m 644 LICENSE "$ROOT/usr/share/doc/$APP_ID/LICENSE"
for script in preinst postinst postrm; do
    printf '#!/bin/sh\nset -e\n# Version 1.0 installed a passwordless sudo rule; remove it.\ndpkg-maintscript-helper rm_conffile /etc/sudoers.d/clicker 1.1.0-1~ -- "$@"\nexit 0\n' > "$ROOT/DEBIAN/$script"
    chmod 755 "$ROOT/DEBIAN/$script"
done

cat > "$ROOT/DEBIAN/control" <<CTRL
Package: $APP_ID
Version: $V
Architecture: arm64
Maintainer: $MAINTAINER
Depends: python3, python3-numpy, python3-pil, sudo
Section: misc
Priority: optional
Description: $APP_DESC
 Turns the CardputerZero into a USB keyboard and mouse that clicks or holds
 a chosen key, key combo or mouse button with adjustable timing.
CTRL

dpkg-deb --root-owner-group --build "$ROOT" "dist/${APP_ID}_${V}_arm64.deb" >/dev/null
rm -rf build
echo "OK: dist/${APP_ID}_${V}_arm64.deb"
