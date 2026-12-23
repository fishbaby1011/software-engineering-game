#!/usr/bin/env bash
set -euo pipefail
kr_root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$kr_root"

if ! command -v node >/dev/null 2>&1; then
  for kr_node_dir in "$HOME"/.local/share/kr-tools/node-*/bin; do
    if [ -x "$kr_node_dir/node" ]; then export PATH="$kr_node_dir:$PATH"; fi
  done
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "請先安裝 Node.js 22.12+ 或 24 LTS。" >&2
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  kr_uv="$(command -v uv || true)"
  if [ -z "$kr_uv" ] && [ -x "$HOME/.local/bin/uv" ]; then kr_uv="$HOME/.local/bin/uv"; fi
  if [ -z "$kr_uv" ]; then echo "請先安裝 uv 並執行 uv sync。" >&2; exit 1; fi
  "$kr_uv" sync --locked
fi
.venv/bin/python scripts/build_web.py
if [ ! -d web/node_modules ]; then npm ci --prefix web; fi
exec npm run dev --prefix web
