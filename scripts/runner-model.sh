#!/usr/bin/env bash
# CPU inference on the ephemeral Actions runner. Install the official, pinned binary.
set -euo pipefail
cd "$RUNNER_TEMP"
curl -fsSL --retry 2 --max-time 360 https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-linux-amd64.tar.zst -o ollama.tar.zst
echo 'af4d3fd9162092b20626fcf1c28903d45fffe4b32a58a10343121467122a802d  ollama.tar.zst' | sha256sum -c -
tar --zstd --exclude='*cuda*' --exclude='*vulkan*' --exclude='*rocm*' -xf ollama.tar.zst
./bin/ollama serve >ollama.log 2>&1 &
for _ in {1..20}; do
  if curl --silent --fail http://127.0.0.1:11434/api/version; then break; fi
  sleep 1
done
timeout 360 ./bin/ollama pull "$ANALYSIS_MODEL"
