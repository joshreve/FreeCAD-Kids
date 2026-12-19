#!/bin/bash
# Run CI's checks on Linux from WSL: ruff (pinned, as in CI) and the headless
# tests against conda-forge's FreeCAD, on the working tree as it is now
# (committed or not). From the repository folder in PowerShell (wsl starts in
# the current folder), or from anywhere inside WSL with the path to this file:
#
#   wsl -d Ubuntu-24.04 -- bash tools/ci_linux.sh
#
# Extra arguments go to pytest, e.g. `... ci_linux.sh tests/test_lessons.py -x`.
#
# The first run downloads micromamba and builds the environment in
# ~/fck-ci (1-2 GB, a few minutes); later runs reuse it. Delete ~/fck-ci to
# start fresh, for example to pick up a newer FreeCAD from conda-forge.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
W="$HOME/fck-ci"
RUFF_VERSION=0.17.7   # keep in step with .github/workflows/ci.yml
mkdir -p "$W"

if [ ! -x "$W/bin/micromamba" ]; then
  echo "== downloading micromamba"
  curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C "$W" bin/micromamba
fi
export MAMBA_ROOT_PREFIX="$W/root"
ENV="$W/env"
if [ ! -x "$ENV/bin/python" ]; then
  echo "== creating the FreeCAD environment (first run only)"
  "$W/bin/micromamba" create -y -q -p "$ENV" -c conda-forge freecad pytest pip
  "$ENV/bin/python" -m pip install -q "ruff==$RUFF_VERSION"
fi

# A copy on Linux's own disk: tracked and untracked-but-not-ignored files,
# so uncommitted work is tested and the Windows venvs are not.
SRC="$W/src"
rm -rf "$SRC" && mkdir -p "$SRC"
(cd "$REPO" && git ls-files -z --cached --others --exclude-standard \
  | tar -c --null -T - --ignore-failed-read 2>/dev/null) | tar -x -C "$SRC"   # skips deleted files
cd "$SRC"

export FREECAD_BIN="$ENV/lib"
export QT_QPA_PLATFORM=offscreen
echo "== FreeCAD $("$ENV/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import FreeCAD; print(".".join(FreeCAD.Version()[:3]))' "$FREECAD_BIN")"

echo "== ruff $RUFF_VERSION"
lint=0
"$ENV/bin/ruff" check --no-cache . || lint=$?

echo "== pytest"
tests=0
"$ENV/bin/python" -m pytest -q -rf -p no:cacheprovider "${@:-tests}" || tests=$?

echo "== lint: $([ $lint -eq 0 ] && echo pass || echo FAIL), tests: $([ $tests -eq 0 ] && echo pass || echo FAIL)"
[ $lint -eq 0 ] && [ $tests -eq 0 ]
