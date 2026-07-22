#!/bin/bash
# Builds My Clipboard.app in /Applications and installs pyobjc if needed.
set -e

APP="/Applications/My Clipboard.app"
HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$(command -v python3)"

if [ -z "$PYTHON" ]; then
  echo "python3 not found on PATH" >&2
  exit 1
fi

echo "Using python3 at: $PYTHON"
"$PYTHON" -m pip show pyobjc-framework-Cocoa >/dev/null 2>&1 || "$PYTHON" -m pip install -U pyobjc

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp "$HERE/Info.plist.template" "$APP/Contents/Info.plist"
cp "$HERE/clipboard_app.py" "$APP/Contents/Resources/clipboard_app.py"

cat > "$APP/Contents/MacOS/My Clipboard" <<EOF
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LANG="en_US.UTF-8"
export LC_ALL="en_US.UTF-8"
PYTHON_PATH="$PYTHON"
SCRIPT_PATH="$APP/Contents/Resources/clipboard_app.py"
exec "\$PYTHON_PATH" -u "\$SCRIPT_PATH" >> /tmp/my_clipboard.log 2>&1
EOF

chmod +x "$APP/Contents/MacOS/My Clipboard"

echo "Installed to $APP"
echo "Launch it: open '$APP'"
echo "Or add to Login Items in System Settings > General > Login Items."
