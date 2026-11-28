#!/bin/bash
set -euo pipefail
SRC="${SOLUTION_ROOT:-/solution}/solve.py"
mkdir -p /app/out
cp "$SRC" /app/out/optimize.py
chmod 755 /app/out/optimize.py
python3 /app/out/optimize.py /app/data /app/out
