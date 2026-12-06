#!/usr/bin/env bash
# No repository or host data mounted in the runtime container.
set -euo pipefail
context="$(mktemp -d)"
trap 'rm -rf "$context"' EXIT
cp research/family/{Dockerfile,experiment.py,requirements.txt} "$context/"
cp -r src/docrefactor "$context/"
mkdir "$context/wheels"
# Download only hash-locked public wheels. No package code executed on host.
python -m pip download --platform manylinux_2_28_x86_64 --implementation cp --python-version 3.12 --abi cp312 --only-binary=:all: --require-hashes -r "$context/requirements.txt" -d "$context/wheels"
sha256sum "$context"/wheels/*.whl
# Resolve the public base once, record the actual image digest and build by ID.
# This is a recorded moving base, not a fully locked OS supply chain.
docker pull python:3.12-slim
base="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.12-slim)"
docker image inspect --format '{{.Id}} {{json .RepoDigests}}' "$base"
start="$SECONDS"
DOCKER_BUILDKIT=1 docker build --network=none --build-arg "BASE_IMAGE=$base" -t docrefactor-family-research "$context"
echo "research_image_build_seconds=$((SECONDS-start))"
docker image inspect --format '{{.Id}} {{.Size}}' docrefactor-family-research
timeout 90s docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 32 --memory 256m --memory-swap 256m \
  --cpus 1 --user 65534:65534 --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m \
  docrefactor-family-research
