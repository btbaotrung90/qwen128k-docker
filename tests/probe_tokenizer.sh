#!/usr/bin/env bash
# A real integration check: reject binaries that cannot read this model's vocabulary.
set -Eeuo pipefail
engine=${1:-/opt/llama}
model=${2:-/opt/qwen/models/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf}
"$engine/llama-tokenize" -m "$model" -p 'Hello world' --ids
