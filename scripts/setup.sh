#!/bin/bash
set -euo pipefail
mkdir -p .tools models
cd .tools
if [ "$(uname -sm)" != "Darwin arm64" ]; then
 echo 'Automatic setup targets Apple Silicon. See the README for Linux.' >&2
 exit 1
fi
install_tool() {
  local url="$1" digest="$2" target="$3" file="${1##*/}"
  mkdir -p "$target"
  curl -fsSL --retry 5 --retry-all-errors -C - "$url" -o "$file"
  echo "$digest  $file" | shasum -a 256 -c -
  tar -xzf "$file" -C "$target" --strip-components 1
}
if [ ! -x uv ]; then
 install_tool https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz 9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 .
fi
if [ ! -x node/bin/node ]; then
 install_tool https://nodejs.org/dist/v24.24.0/node-v24.24.0-darwin-arm64.tar.gz a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14 node
fi
if [ ! -x llama/llama-server ]; then
 install_tool https://github.com/ggml-org/llama.cpp/releases/download/b9994/llama-b9994-bin-macos-arm64.tar.gz 39aeba4d7cd04803ea15760f01af6990c35487b8a83446fa0e7bb394b5c5f3c5 llama
fi
test -x llama/llama-server
cd ..
uv sync --frozen --python 3.11
npm ci --prefix frontend --no-fund --no-audit
npm --prefix frontend run build
