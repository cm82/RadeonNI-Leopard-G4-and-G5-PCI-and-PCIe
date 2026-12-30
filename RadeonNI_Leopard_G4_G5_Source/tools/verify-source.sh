#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
py=$(command -v python3 || command -v python)
"$py" tools/verify-source.py SOURCE.sha256 source
