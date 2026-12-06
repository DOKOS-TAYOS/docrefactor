#!/usr/bin/env bash
# Authorized fixed synthetic experiment, no host files or credentials mounted.
set -euo pipefail
if [[ "$#" -gt 1 || ( "$#" -eq 1 && "$1" != "--credential-only" ) ]]; then
  echo "unexpected_arguments" >&2
  exit 2
fi
context="$(mktemp -d)"
name="docrefactor-local-model-$(basename "$context" | tr '[:upper:]' '[:lower:]')"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; docker image rm "$name" >/dev/null 2>&1 || true; rm -rf "$context"' EXIT
cp research/local_model/{Dockerfile,experiment.py} "$context/"
cp -r src/docrefactor "$context/"
download() {
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 --max-filesize 600000000 "$1" -o "$2"
}
revision=df5bf01389a39c743ab467d734bf501681e041c5
model_base="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/$revision"
download "https://github.com/ggml-org/llama.cpp/releases/download/b12867/llama-b12867-bin-ubuntu-x64.tar.gz" "$context/runtime.tar.gz"
download "$model_base/qwen2.5-0.5b-instruct-q4_k_m.gguf" "$context/model.gguf"
printf '%s  %s\n' \
  2c5ceea3c69db7968b4d78f5f5e24aed497751ba79c72da5259b728cba96c0b9 "$context/runtime.tar.gz" \
  74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db "$context/model.gguf" | sha256sum --check
download "https://raw.githubusercontent.com/ggml-org/llama.cpp/b12867/LICENSE" "$context/runtime.LICENSE"
download "$model_base/LICENSE" "$context/model.LICENSE"
grep -q 'MIT License' "$context/runtime.LICENSE"
grep -q 'Apache License' "$context/model.LICENSE"
printf '%s  %s\n' \
  832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e "$context/model.LICENSE" \
  94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d "$context/runtime.LICENSE" | sha256sum --check
wc -c "$context/runtime.tar.gz" "$context/model.gguf"
docker pull python:3.12-trixie
base="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.12-trixie)"
docker image inspect --format '{{.Id}} {{json .RepoDigests}}' "$base"
start="$SECONDS"
DOCKER_BUILDKIT=1 docker build --network=none --build-arg "BASE_IMAGE=$base" -t "$name" "$context"
echo "research_image_build_seconds=$((SECONDS-start))"
docker image inspect --format '{{.Id}} {{.Size}}' "$name"
timeout --kill-after=10s 900s docker run --name "$name" --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 128 --memory 4g --memory-swap 4g \
  --cpus 2 --user 65534:65534 --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
  "$name" "$@"
