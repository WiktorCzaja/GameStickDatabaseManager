#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

set -eu

cd "$(dirname "$0")/.."

PROJECT="$(pwd -P)"

pyinstaller \
    --noconfirm \
    --clean \
    --onedir \
    --noupx \
    --name gamestick-database-manager \
    --distpath "$PROJECT/dist/linux" \
    --workpath "$PROJECT/build/linux" \
    --specpath "$PROJECT/build" \
    --add-data "$PROJECT/assets:assets" \
    --add-data "$PROJECT/translations:translations" \
    "$PROJECT/main.py"


# Use system GLib libraries

BUNDLE="$PROJECT/dist/linux/gamestick-database-manager/_internal"

for LIB in glib gio gobject gmodule gthread
do
    rm -f -- "$BUNDLE/lib${LIB}-2.0.so.0"
done

echo "SYSTEM GLIB: OK"
