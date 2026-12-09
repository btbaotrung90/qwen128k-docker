#!/usr/bin/env bash
# A real integration check: reject binaries that cannot read this model's vocabulary.
set -Eeuo pipefail
engine=${1:-/opt/llama}
model=${2:-$(python3 -c 'import json; print("/opt/qwen/models/" + json.load(open("/opt/qwen/model-config.json"))["model_file"])')}
"$engine/llama-tokenize" -m "$model" -p 'Hello world' --ids
