# syntax=docker/dockerfile:1
# Model download URLs are in model-config.json. No CUDA/source compilation.
FROM nvidia/cuda:12.8.1-runtime-ubuntu24.04@sha256:828c4d878adcaa4265d80c95d8ec877149b49bb2419a4cf3bb6aa889bbb7ca2e

ARG DEBIAN_FRONTEND=noninteractive
ENV LD_LIBRARY_PATH=/opt/llama:/usr/local/cuda/lib64:/usr/local/nvidia/lib:/usr/local/nvidia/lib64
WORKDIR /opt/qwen

RUN apt-get update && apt-get install -y --no-install-recommends \
      aria2 curl ca-certificates python3 libgomp1 libstdc++6 libcurl4t64 \
    && rm -rf /var/lib/apt/lists/*

# This is the prebuilt engine; the GGUF files are downloaded separately below.
RUN mkdir -p /opt/llama \
    && aria2c --no-conf=true -x8 -s8 --file-allocation=none \
      --connect-timeout=15 --timeout=60 --max-tries=5 --retry-wait=3 \
      --show-console-readout=true --summary-interval=5 \
      -d /tmp -o llama-b13101.tar.gz \
      https://github.com/ggml-org/llama.cpp/releases/download/b13101/llama-b13101-bin-ubuntu-cuda-12.8-x64.tar.gz \
    && echo '1825a63a286205a20daf900ee1024354d8df1e1dc1222454c352c68aacc196d9  /tmp/llama-b13101.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/llama-b13101.tar.gz -C /opt/llama --strip-components=1 \
    && rm /tmp/llama-b13101.tar.gz \
    && /opt/llama/llama-server --help > /opt/qwen/server-help.txt

# EDIT model-config.json: alias and ordered HF links only.
# Build resolves sizes/hashes and saves them in the image for offline startup.
COPY model-config.json download_model.py /opt/qwen/
RUN python3 /opt/qwen/download_model.py

COPY runtime.py /opt/qwen/runtime.py
COPY --chmod=755 start-qwen /usr/local/bin/start-qwen
COPY --chmod=755 tests/probe_tokenizer.sh /opt/qwen/probe_tokenizer.sh
COPY tests/probe_server_args.py /opt/qwen/tests/probe_server_args.py
COPY licenses/ /opt/qwen/licenses/
COPY SOURCES.txt /opt/qwen/SOURCES.txt

# Reject incompatible GGUFs and invalid runtime flags before publication.
RUN python3 /opt/qwen/runtime.py --verify-image \
    && python3 /opt/qwen/tests/probe_server_args.py \
    && /opt/qwen/probe_tokenizer.sh

EXPOSE 8888/tcp
STOPSIGNAL SIGINT
ENTRYPOINT ["/usr/local/bin/start-qwen"]
