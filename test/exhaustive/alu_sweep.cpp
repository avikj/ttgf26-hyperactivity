// Engine 3 sweep: hx_rv32i_alu10 (verilated) against a C model written from the RV32I specification.
// For each of the 10 ops: every pair from a 66-value corner set (4,356 pairs) plus 10^8 pseudo-random
// pairs (splitmix64, fixed seed; a quarter of the operands drawn from the corner set). Ops 10..15 are
// checked (as ADD) on the corner set plus 10^6 random pairs each.
#include "Vhx_rv32i_alu10.h"
#include <cstdint>
#include <cstdio>
#include <vector>
static uint64_t s = 0x7116A1D5EEDULL;
static inline uint64_t next() { uint64_t z = (s += 0x9E3779B97F4A7C15ULL); z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
                                 z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL; return z ^ (z >> 31); }
static uint32_t ref(int op, uint32_t a, uint32_t b) {
  unsigned sh = b & 31u;
  switch (op) {
    case 0: return a + b;                                   // ADD
    case 1: return a - b;                                   // SUB
    case 2: return a ^ b;                                   // XOR
    case 3: return a | b;                                   // OR
    case 4: return a & b;                                   // AND
    case 5: return a << sh;                                 // SLL (shamt = rs2[4:0])
    case 6: return a >> sh;                                 // SRL
    case 7: return sh ? (uint32_t)((a >> sh) | ((a >> 31) ? ~(0xFFFFFFFFu >> sh) : 0u)) : a;   // SRA
    case 8: return (int32_t)a < (int32_t)b;                 // SLT
    case 9: return a < b;                                   // SLTU
    default: return a + b;                                  // unused encodings behave as ADD
  }
}
int main() {
  static const char *name[16] = {"ADD","SUB","XOR","OR","AND","SLL","SRL","SRA","SLT","SLTU",
                                 "op10(ADD)","op11(ADD)","op12(ADD)","op13(ADD)","op14(ADD)","op15(ADD)"};
  std::vector<uint32_t> c = {0u, 1u, 2u, 3u, 0x7FFFFFFFu, 0x80000000u, 0x80000001u, 0xFFFFFFFFu, 0xFFFFFFFEu,
                             0x55555555u, 0xAAAAAAAAu, 0x0000FFFFu, 0xFFFF0000u, 31u, 32u, 33u, 0xFFFFFFE0u, 0xFFFFFFE1u};
  for (int k = 2; k < 32; k += 1) { if (c.size() < 66) c.push_back(1u << k); }
  for (int k = 0; c.size() < 66; k++) c.push_back((1u << (k + 3)) - 1u);
  Vhx_rv32i_alu10 m; uint64_t total = 0, fails = 0;
  printf("corner set: %zu values; seed 0x%llx\n", c.size(), (unsigned long long)0x7116A1D5EEDULL);
  printf("%-10s %14s %12s %9s\n", "op", "random pairs", "corner pairs", "failures");
  for (int op = 0; op < 16; op++) {
    uint64_t n = op < 10 ? 100000000ULL : 1000000ULL, f = 0, cp = 0;
    m.op = op;
    for (uint32_t a : c) for (uint32_t b : c) { m.a = a; m.b = b; m.eval(); cp++;
      if (m.y != ref(op, a, b)) { if (f++ < 5) printf("  FAIL %s a=%08x b=%08x got %08x want %08x\n", name[op], a, b, m.y, ref(op, a, b)); } }
    for (uint64_t i = 0; i < n; i++) {
      uint64_t r = next(), q = next();
      uint32_t a = (q & 3) == 0 ? c[(q >> 8) % c.size()] : (uint32_t)r;
      uint32_t b = ((q >> 2) & 3) == 0 ? c[(q >> 20) % c.size()] : (uint32_t)(r >> 32);
      m.a = a; m.b = b; m.eval();
      uint32_t w = ref(op, a, b);
      if (m.y != w) { if (f++ < 5) printf("  FAIL %s a=%08x b=%08x got %08x want %08x\n", name[op], a, b, m.y, w); }
    }
    printf("%-10s %14llu %12llu %9llu\n", name[op], (unsigned long long)n, (unsigned long long)cp, (unsigned long long)f);
    total += n + cp; fails += f;
  }
  printf("total cases: %llu   failures: %llu\n", (unsigned long long)total, (unsigned long long)fails);
  return fails != 0;
}
