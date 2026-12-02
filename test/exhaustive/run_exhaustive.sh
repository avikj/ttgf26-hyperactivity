#!/usr/bin/env bash
# Builds the verilated exhaustive tests and runs them (repo root): bash test/exhaustive/run_exhaustive.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
B=$(mktemp -d)
echo "verilator: $(verilator --version)"
echo "design: src/project.v sha256 $(sha256sum src/project.v | cut -c1-16)"
echo; echo "== Engine 1 multiplier: all 2^32 bfloat16 pairs"
verilator -O3 --cc --exe --build -j 0 -Wno-fatal --top-module hx_psc1_bf16_mul_fp32 -Mdir "$B/bf16" \
  src/project.v test/exhaustive/bf16_exhaustive.cpp -CFLAGS -O3 >/dev/null
"$B/bf16/Vhx_psc1_bf16_mul_fp32"
echo; echo "== Engine 1 unzipper: all 65,536 bfloat16 values through the pins"
verilator -O3 --cc --exe --build -j 0 -Wno-fatal --top-module tt_um_avikj_hyperactivity -Mdir "$B/unzip" \
  src/project.v test/exhaustive/unzip_exhaustive.cpp -CFLAGS -O3 >/dev/null
"$B/unzip/Vtt_um_avikj_hyperactivity"
echo; echo "== Engine 0 / Engine 2 truth tables and fiber image (Python)"
python3 test/exhaustive/gen_proofs.py
rm -rf "$B"
