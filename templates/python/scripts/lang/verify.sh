#!/usr/bin/env bash
# Python checks; verify.py runs the tools and writes build/verify/results/<check id>.
set -uo pipefail
cd "$(dirname "$0")/../.."
exec python3 -B scripts/lang/verify.py
