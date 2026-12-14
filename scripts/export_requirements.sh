#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
uv export --no-dev --no-hashes --no-emit-project --format requirements-txt -o requirements.txt
