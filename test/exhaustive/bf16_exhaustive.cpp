// Exhaustive check of hx_psc1_bf16_mul_fp32 (verilated from src/project.v) against the host's IEEE-754
// binary32 multiply, over all 2^32 (a, b) bfloat16 pairs.
// Expected behaviour: bit-exact IEEE product, except subnormal inputs read as zero and subnormal results
// flush to signed zero (FTZ/DAZ); every NaN result is the canonical quiet NaN 0x7FC00000.
#include "Vhx_psc1_bf16_mul_fp32.h"
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
static float bf(uint32_t x) { uint32_t u = x << 16; float f; memcpy(&f, &u, 4); return f; }
static uint32_t bits(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }
int main() {
  Vhx_psc1_bf16_mul_fp32 m;
  unsigned long long total = 0, exact_ieee = 0, ftz_daz = 0, nan_ok = 0, fail = 0;
  for (uint32_t a = 0; a < 65536; a++) {
    for (uint32_t b = 0; b < 65536; b++) {
      m.a = a; m.b = b; m.eval();
      uint32_t r = m.fp32_out; total++;
      bool sub_a = ((a >> 7) & 0xFF) == 0 && (a & 0x7F), sub_b = ((b >> 7) & 0xFF) == 0 && (b & 0x7F);
      float ieee = (float)((double)bf(a) * (double)bf(b));      // exact in double, RNE to binary32
      // expected value with subnormal inputs read as zero
      float fa = sub_a ? copysignf(0.0f, bf(a)) : bf(a), fb = sub_b ? copysignf(0.0f, bf(b)) : bf(b);
      float expf_ = (float)((double)fa * (double)fb);
      uint32_t e = bits(expf_);
      if (((e >> 23) & 0xFF) == 0) e &= 0x80000000u;               // subnormal result -> signed zero
      if (std::isnan(expf_)) { if (r == 0x7FC00000u) { nan_ok++; continue; } fail++; continue; }
      if (r != e) { if (fail < 10) printf("FAIL a=%04x b=%04x rtl=%08x expected=%08x\n", a, b, r, e); fail++; continue; }
      if (r == bits(ieee)) exact_ieee++; else ftz_daz++;
    }
  }
  printf("pairs checked:                         %llu\n", total);
  printf("bit-identical to IEEE-754 binary32:    %llu\n", exact_ieee);
  printf("canonical quiet NaN (IEEE gives NaN):  %llu\n", nan_ok);
  printf("differ from IEEE only by FTZ/DAZ:      %llu\n", ftz_daz);
  printf("failures:                              %llu\n", fail);
  return fail ? 1 : 0;
}
