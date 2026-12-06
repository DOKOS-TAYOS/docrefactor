#!/usr/bin/env bash
# Reacquire observed wheel bytes only; no install, candidate imports or models.
set -euo pipefail
case "${1:-}" in
  markitdown|presidio) profile="$1" ;;
  *) exit 2 ;;
esac
context="$(mktemp -d)"
trap 'rm -rf "$context"' EXIT
mkdir "$context/wheels"
# Historical closure is not execution approval.
python -m pip --isolated download --index-url https://pypi.org/simple \
  --only-binary=:all: --require-hashes --no-cache-dir --dest "$context/wheels" \
  -r "research/dependency_review/observed-$profile.txt"
python -I research/dependency_review/inventory.py "$profile" "$context/wheels" \
  --expected "research/dependency_review/observed-$profile.json"
python -I research/dependency_review/advisory.py "$profile"
