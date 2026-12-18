#!/bin/bash
set -e
cd "$(dirname "$0")"
export BIBLIO_ROOT="$PWD"
exec "$PWD/Electron.app/Contents/MacOS/Electron" "$PWD/Biblio-app"
