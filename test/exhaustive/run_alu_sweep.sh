#!/usr/bin/env bash
# Engine 3 ALU sweep (repo root): bash test/exhaustive/run_alu_sweep.sh  (~30 s)
set -euo pipefail
cd "$(dirname "$0")/../.."
B=$(mktemp -d)
echo "verilator: $(verilator --version)"
echo "design: src/project.v sha256 $(sha256sum src/project.v | cut -c1-16)"
echo "testbench: test/exhaustive/alu_sweep.cpp sha256 $(sha256sum test/exhaustive/alu_sweep.cpp | cut -c1-16)"
verilator -O3 --cc --exe --build -j 0 -Wno-fatal --top-module hx_rv32i_alu10 -Mdir "$B" \
  src/project.v test/exhaustive/alu_sweep.cpp -CFLAGS -O3 >/dev/null
"$B/Vhx_rv32i_alu10"
rm -rf "$B"
