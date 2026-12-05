#!/usr/bin/env bash
# Resolve wheels only; no install, no candidate imports, no model downloads.
set -euo pipefail
case "${1:-}" in
  markitdown) requirement='markitdown[docx,pdf,pptx,xlsx]==0.1.10' ;;
  presidio) requirement='presidio-analyzer==2.2.366' ;;
  *) exit 2 ;;
esac
context="$(mktemp -d)"
trap 'rm -rf "$context"' EXIT
mkdir "$context/wheels"
# Wheels only: pip must not build or execute candidate setup code.
python -m pip --isolated download --index-url https://pypi.org/simple \
  --only-binary=:all: --no-cache-dir --dest "$context/wheels" "$requirement"
python -I research/dependency_review/inventory.py "$1" "$context/wheels"
