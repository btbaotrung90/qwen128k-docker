# syntax=docker/dockerfile:1
# Build for linux/amd64. No CUDA compiler and no GPU needed to build.
FROM nvidia/cuda:12.8.1-runtime-ubuntu24.04@sha256:828c4d878adcaa4265d80c95d8ec877149b49bb2419a4cf3bb6aa889bbb7ca2e

ARG DEBIAN_FRONTEND=noninteractive
ARG DOWNLOAD_CONNECTIONS=16
ENV LD_LIBRARY_PATH=/opt/llama:/usr/local/cuda/lib64:/usr/local/nvidia/lib:/usr/local/nvidia/lib64

RUN apt-get update && apt-get install -y --no-install-recommends \
      aria2 ca-certificates python3 libgomp1 libstdc++6 libcurl4t64 \
    && rm -rf /var/lib/apt/lists/*

# This downloads a prebuilt binary. No llama.cpp or CUDA compilation.
RUN mkdir -p /opt/llama /opt/qwen/models/ngram \
    && aria2c --no-conf=true -x4 -s4 --file-allocation=none \
      --connect-timeout=15 --timeout=60 --max-tries=5 --retry-wait=3 \
      --show-console-readout=true --summary-interval=5 \
      -d /tmp -o prism.tar.gz \
      https://github.com/PrismML-Eng/llama.cpp/releases/download/prism-b12335-2a9effa/llama-prism-b12335-2a9effa-bin-linux-cuda-12.8-x64.tar.gz \
    && echo '112a934ac4e381aabce56d2a3e1dbec1c98cf9ce6f1b1a24a7fb1297af29cfe8  /tmp/prism.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/prism.tar.gz -C /opt/llama --strip-components=1 \
    && rm /tmp/prism.tar.gz \
    && /opt/llama/llama-server --help > /opt/qwen/server-help.txt \
    && grep -q -- '--fit-ctx' /opt/qwen/server-help.txt \
    && grep -q -- '--override-tensor' /opt/qwen/server-help.txt \
    && grep -q -- '--api-key-file' /opt/qwen/server-help.txt

# Separate layers let a completed first download stay cached if the second fails.
RUN aria2c --no-conf=true -c -x$DOWNLOAD_CONNECTIONS -s$DOWNLOAD_CONNECTIONS \
      --file-allocation=none --auto-file-renaming=false \
      --connect-timeout=15 --timeout=60 --max-tries=5 --retry-wait=3 \
      --show-console-readout=true --summary-interval=5 \
      -d /opt/qwen/models -o Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf \
      https://huggingface.co/alesha-pro/Qwen4-35B-A3B-GSQ-RCO-Uncensored-GGUF/resolve/59f77ab10d7e4ff89294806b0c9d2ca3ab705487/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf \
    && echo '187f5736fdbb6e5a9446ac3b84f3f161a5c031fb29ebd0d413d62b7ed3d5457d  /opt/qwen/models/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf' | sha256sum -c -

RUN aria2c --no-conf=true -c -x$DOWNLOAD_CONNECTIONS -s$DOWNLOAD_CONNECTIONS \
      --file-allocation=none --auto-file-renaming=false \
      --connect-timeout=15 --timeout=60 --max-tries=5 --retry-wait=3 \
      --show-console-readout=true --summary-interval=5 \
      -d /opt/qwen/models/ngram -o Qwen4-35B-A3B-ngram-IQ4_NL.gguf \
      https://huggingface.co/alesha-pro/Qwen4-35B-A3B-GSQ-RCO-Uncensored-GGUF/resolve/59f77ab10d7e4ff89294806b0c9d2ca3ab705487/ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf \
    && echo '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4  /opt/qwen/models/ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf' | sha256sum -c - \
    && ln -s ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf \
      /opt/qwen/models/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf

COPY runtime.py /opt/qwen/runtime.py
COPY --chmod=755 start-qwen /usr/local/bin/start-qwen
COPY licenses/ /opt/qwen/licenses/
COPY SOURCES.txt /opt/qwen/SOURCES.txt
RUN python3 /opt/qwen/runtime.py --verify-image

EXPOSE 8888/tcp
STOPSIGNAL SIGINT
WORKDIR /opt/qwen
ENTRYPOINT ["/usr/local/bin/start-qwen"]
