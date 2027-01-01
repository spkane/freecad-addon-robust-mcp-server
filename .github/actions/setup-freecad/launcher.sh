#!/usr/bin/env bash
# Keep the runner's setup-python libraries out of the embedded interpreter.
# Even matching Python patch releases can differ in exported native symbols.
set -eu
export APPDIR="$HOME/freecad-appimage/squashfs-root"
export APPIMAGE_EXTRACT_AND_RUN=1
export LD_LIBRARY_PATH="$APPDIR/usr/lib"
unset PYTHONHOME PYTHONPATH
binary=${0##*/}
if [[ -f "$APPDIR/AppRun" ]]; then
    exec "$APPDIR/AppRun" "$binary" "$@"
fi
exec "$APPDIR/usr/bin/$binary" "$@"
