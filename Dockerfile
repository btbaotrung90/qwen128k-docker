# syntax=docker/dockerfile:1
# Reuse the already verified model layers. Replace the incompatible engine only.
# The digest is immutable; no model download or source compilation is needed.
FROM cutetrung/qwen128k@sha256:eefc8cfbcfa9ee21cd86ab9866c7371128d78bd627780f9a48049da21b757ad6

ENV LD_LIBRARY_PATH=/opt/llama:/usr/local/cuda/lib64:/usr/local/nvidia/lib:/usr/local/nvidia/lib64

RUN mkdir -p /opt/llama-b13101 \
    && aria2c --no-conf=true -x8 -s8 --file-allocation=none \
      --connect-timeout=15 --timeout=60 --max-tries=5 --retry-wait=3 \
      --show-console-readout=true --summary-interval=5 \
      -d /tmp -o llama-b13101.tar.gz \
      https://github.com/ggml-org/llama.cpp/releases/download/b13101/llama-b13101-bin-ubuntu-cuda-12.8-x64.tar.gz \
    && echo '1825a63a286205a20daf900ee1024354d8df1e1dc1222454c352c68aacc196d9  /tmp/llama-b13101.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/llama-b13101.tar.gz -C /opt/llama-b13101 --strip-components=1 \
    && rm /tmp/llama-b13101.tar.gz \
    && rm -rf /opt/llama \
    && ln -s /opt/llama-b13101 /opt/llama \
    && /opt/llama/llama-server --help > /opt/qwen/server-help.txt \
    && grep -q -- '--fit-ctx' /opt/qwen/server-help.txt \
    && grep -q -- '--override-tensor' /opt/qwen/server-help.txt \
    && grep -q -- '--api-key-file' /opt/qwen/server-help.txt

COPY runtime.py /opt/qwen/runtime.py
COPY --chmod=755 start-qwen /usr/local/bin/start-qwen
COPY --chmod=755 tests/probe_tokenizer.sh /opt/qwen/probe_tokenizer.sh
COPY licenses/ /opt/qwen/licenses/
COPY SOURCES.txt /opt/qwen/SOURCES.txt

# Verify the actual baked files and vocabulary, not just the server's help text.
RUN echo '187f5736fdbb6e5a9446ac3b84f3f161a5c031fb29ebd0d413d62b7ed3d5457d  /opt/qwen/models/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf' | sha256sum -c - \
    && echo '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4  /opt/qwen/models/ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf' | sha256sum -c - \
    && python3 /opt/qwen/runtime.py --verify-image \
    && /opt/qwen/probe_tokenizer.sh

EXPOSE 8888/tcp
STOPSIGNAL SIGINT
WORKDIR /opt/qwen
ENTRYPOINT ["/usr/local/bin/start-qwen"]
