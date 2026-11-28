#!/bin/bash
# Reference run for the hodoscope reducer: install the program, then write the reports.
set -euo pipefail

mkdir -p /app/out
cp /solution/solve.py /app/out/optimize.py
python3 /app/out/optimize.py /app/data /app/out
