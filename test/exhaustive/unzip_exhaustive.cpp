// Exhaustive check of the Engine 1 unzipper through the chip's pins (verilated tt_um_avikj_hyperactivity):
// every one of the 65,536 bfloat16 values is decoded twice - once from its 12-bit code with its exponent in
// a palette slot, once through the escape register (index 15) - and read back on rd_bank=10, bytes 2..3.
#include "Vtt_um_avikj_hyperactivity.h"
#include <cstdio>
#include <cstdint>
static Vtt_um_avikj_hyperactivity *t;
static void tick() { t->clk = 0; t->eval(); t->clk = 1; t->eval(); }
static void wr(int addr, int v) { t->ui_in = v & 0xFF; t->uio_in = (addr & 0xF) | 0x10; tick(); t->uio_in = addr & 0xF; tick(); }
static int rd(int bank, int idx) { t->uio_in = ((bank & 3) << 6) | (idx & 3); t->eval(); return t->uo_out; }
int main() {
  t = new Vtt_um_avikj_hyperactivity; t->ena = 1; t->rst_n = 0; for (int i = 0; i < 5; i++) tick(); t->rst_n = 1; tick();
  unsigned long long checked = 0, fail = 0, palette_hits = 0;
  for (int e = 0; e < 256; e++) {
    int slot = e & 3; wr(0xC + slot, e);      // exponent e in palette slot (e mod 4)
    wr(0xB, e);                               // and in the escape register
    for (int sm = 0; sm < 256; sm++) {        // sign + 7-bit mantissa
      int x = ((sm >> 7) << 15) | (e << 7) | (sm & 0x7F);
      wr(0x9, sm);
      for (int path = 0; path < 2; path++) {
        wr(0xA, path ? 0xF : slot);
        int y = rd(2, 2) | (rd(2, 3) << 8);
        checked++; if (!path) palette_hits++;
        if (y != x) { if (fail < 10) printf("FAIL x=%04x path=%d got=%04x\n", x, path, y); fail++; }
      }
    }
  }
  printf("bfloat16 values:                 65536\n");
  printf("decodes checked (slot + escape): %llu\n", checked);
  printf("exact reconstructions:           %llu\n", checked - fail);
  printf("failures:                        %llu\n", fail);
  delete t; return fail ? 1 : 0;
}
