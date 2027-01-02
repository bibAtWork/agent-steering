#!/usr/bin/env bash
# Sorts imports and formats the given Python files with ruff, or the whole project when called without arguments.
set -euo pipefail
cd "$(dirname "$0")/../.."
export UV_PROJECT_ENVIRONMENT="$PWD/build/venv" UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1
# The same rule as verify: install ready-built packages only, unless the project allows builds.
[ "$(sed -n 's/^install\.build\.scripts=//p' quality/thresholds.properties 2>/dev/null | tail -n 1)" = allowed ] ||
  export UV_NO_BUILD=1
files=()
for file in "$@"; do
  case "$file" in
    *.py) files+=("$(realpath "$file")") ;;
  esac
done
if [ $# -eq 0 ]; then
  for folder in src tests; do [ -d "$folder" ] && files+=("$folder"); done
fi
[ ${#files[@]} -gt 0 ] || exit 0
ruff=(uv run --quiet --locked --with-requirements config/tools/requirements.txt -- ruff --config config/ruff.toml)
"${ruff[@]}" check --no-cache --select I --fix --quiet "${files[@]}"
"${ruff[@]}" format --no-cache "${files[@]}"
