#!/usr/bin/env bash
# Formal equivalence (yosys SAT, all inputs) between every engine in src/project.v and its specification.
# Usage (repo root): bash test/exhaustive/equiv.sh   -> prints a log; exits non-zero on any failure.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 test/exhaustive/gen_proofs.py >/dev/null
pairs=$(python3 - <<'P'
import re
src=open('src/project.v').read()
for m in re.findall(r'module (hx_(?:opt|meta)_\w+)\(', src): print(f"spec_{m} {m}")
print("spec_fiber_unit hx_psc1_fiber_unit")
print("ref_bf16_mul_fp32 hx_psc1_bf16_mul_fp32")
print("ref_rv32i_alu hx_rv32i_alu10")
P
)
echo "yosys: $(yosys -V)"
echo "design: src/project.v sha256 $(sha256sum src/project.v | cut -c1-16)"
fail=0
while read -r gold gate; do
  out=$(yosys -q -p "read_verilog src/project.v test/exhaustive/spec_blocks.v test/exhaustive/ref_models.v; \
        hierarchy -check; proc; flatten; opt_clean; \
        miter -equiv -flatten -make_assert $gold $gate miter; hierarchy -top miter; \
        sat -verify -prove-asserts -set-init-zero -show-ports miter" 2>&1) && r=EQUIVALENT || { r=FAIL; fail=1; }
  printf '%-30s == %-28s %s\n' "$gate" "$gold" "$r"
  [ "$r" = FAIL ] && echo "$out" | tail -40
done <<< "$pairs"
# Negative control: the same flow must REJECT a corrupted ALU (arithmetic shift made logical).
M=$(mktemp -d)
sed 's/\$unsigned(sa >>> sh)/(a >> sh)/' src/project.v > "$M/project_mut.v"
if yosys -q -p "read_verilog $M/project_mut.v test/exhaustive/ref_models.v; hierarchy -check; proc; flatten; opt_clean; \
     miter -equiv -flatten -make_assert ref_rv32i_alu hx_rv32i_alu10 miter; hierarchy -top miter; \
     sat -verify -prove-asserts -set-init-zero miter" >/dev/null 2>&1; then
  echo "negative control FAILED TO DETECT the corrupted ALU"; exit 1
else echo "negative control: corrupted ALU (SRA -> SRL)       REJECTED (as required)"; fi
rm -rf "$M"
exit $fail
