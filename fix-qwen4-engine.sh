#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "LOI: dung o dong $LINENO. Chua xac nhan server san sang." >&2' ERR

# Repair the existing instance without downloading or modifying its GGUF files.
model=/opt/qwen/models/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf
engine=/opt/llama-b13101
archive=/opt/qwen/downloads/llama-b13101-cuda12.8.tar.gz
url=https://github.com/ggml-org/llama.cpp/releases/download/b13101/llama-b13101-bin-ubuntu-cuda-12.8-x64.tar.gz
checksum=1825a63a286205a20daf900ee1024354d8df1e1dc1222454c352c68aacc196d9

[[ $EUID == 0 && -f "$model" && -x /usr/local/bin/start-qwen ]]
mkdir -p /opt/qwen/downloads "$engine" /var/lib/qwen /var/log/qwen
exec 9>/var/lib/qwen/server.lock
if ! flock -n 9; then
    echo 'Server dang chay; dung server truoc khi thay engine.' >&2
    exit 1
fi

echo 'Tai engine llama.cpp b13101 CUDA 12.8 (~231 MB). Giu nguyen model.'
aria2c --no-conf=true -c -x8 -s8 --file-allocation=none \
    --auto-file-renaming=false --connect-timeout=15 --timeout=60 \
    --max-tries=5 --retry-wait=3 --summary-interval=5 \
    -d /opt/qwen/downloads -o "${archive##*/}" "$url"
printf '%s  %s\n' "$checksum" "$archive" | sha256sum -c -
tar -xzf "$archive" -C "$engine" --strip-components=1

export LD_LIBRARY_PATH="$engine:${LD_LIBRARY_PATH:-}"
echo 'Kiem tra tokenizer tren chinh model da tai...'
"$engine/llama-tokenize" -m "$model" -p 'Hello world' --ids \
    > /var/log/qwen/tokenizer-b13101.log 2>&1
cat /var/log/qwen/tokenizer-b13101.log
"$engine/llama-server" --list-devices > /var/log/qwen/devices-b13101.log 2>&1
cat /var/log/qwen/devices-b13101.log
grep -q 'CUDA0' /var/log/qwen/devices-b13101.log

# Activate only after the real vocabulary and CUDA device checks have passed.
if [[ -L /opt/llama ]]; then
    ln -sfnT "$engine" /opt/llama
else
    [[ -d /opt/llama && ! -e /opt/llama-before-b13101 ]]
    mv /opt/llama /opt/llama-before-b13101
    ln -s "$engine" /opt/llama
fi
flock -u 9
exec 9>&-

printf '\n=== Bat lai server voi llama.cpp b13101 ===\n' >> /var/log/qwen/server.log
nohup /usr/local/bin/start-qwen >> /var/log/qwen/server.log 2>&1 < /dev/null &
echo 'Da thay engine va goi khoi dong. Cho log xac nhan nap model thanh cong:'
echo 'tail -n 60 -f /var/log/qwen/server.log'
