#!/usr/bin/env bash
cd "$(dirname "$0")/../.." || exit 0
./scripts/lang/format.sh >&2 || { echo "Formatting failed, see output above." >&2; exit 1; }
