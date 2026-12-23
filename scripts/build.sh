#!/usr/bin/env bash
set -euo pipefail
kr_root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$kr_root"
if ! command -v node >/dev/null 2>&1; then
  for kr_node_dir in "$HOME"/.local/share/kr-tools/node-*/bin; do
    if [ -x "$kr_node_dir/node" ]; then export PATH="$kr_node_dir:$PATH"; fi
  done
fi
.venv/bin/python scripts/build_web.py
npm run build --prefix web
