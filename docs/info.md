# tt_um_avikj_hyperactivity: four-engine test vehicle for the Hyperactive Labs PSC-1 architecture

## What this chip is

Hyperactive Labs designs PSC-1, a personal-supercomputer architecture built from a small set of arithmetic and logic engines. **This project is not a supercomputer.** It is a 1x2-tile, 25 MHz Tiny Tapeout test vehicle that carries four engines of that architecture, so each engine can be built in silicon and measured on its own. Everything below describes this die, not the full architecture.

**Area.** The die is 346.64 x 325.36 um (1x2 tiles; core 107,931 um^2). In the Tiny Tapeout GDS flow the synthesized design is about 2,330 GF180 standard cells, about 47,700 um^2 of cell area, which is about 44% of the core before placement adds buffers, tap and filler cells (about 52% at global placement). These figures come from the OpenROAD floorplan and global-placement reports in the `gds` CI job log.

The four engines share one 16-byte register file, one 8-bit data bus and one 16-bit self-test (BIST) signature. A host writes operands in, reads results out, and compares them with the expected values listed here.

## Summary: what each engine computes and how it is checked

Three kinds of evidence appear in this table. They are not interchangeable:

- **Kernel-proved**: a checker (the Hyperactivity cubical kernel, 0 postulates) accepted a proof that the gate netlist equals its written specification for every input. The module in this repo is [`docs/proofs/hx-tt-tapeout.hypercubical`](proofs/hx-tt-tapeout.hypercubical); the copy recorded in hyperactivity is `lib/silicon/tt-tapeout.hypercubical` ([`tt7116-proof-module` @ `ee47748a`](https://github.com/avikj/hyperactivity/commit/ee47748a181a067f9f8e9a6aaf622c4dfdbe057d)). Log: [`kernel-check.log`](proofs/kernel-check.log); the kernel there is built from the same `src/` as hyperactivity `main` at d8306d23 (main's later commits through 599e8681 touch only `store/`), and the store root is main's root at d8306d23 plus this one module (and the regenerated `docs/kg-index.json`).
- **SAT-equivalent**: yosys proved the RTL in `src/project.v` equal to a separately written reference model for every input. Log: [`yosys-equiv.log`](proofs/yosys-equiv.log). This is a machine proof, but it is not checked by the kernel.
- **Exhaustive**: the RTL was simulated on every possible input and compared with a reference. Log: [`exhaustive.log`](proofs/exhaustive.log).

| Engine | What it computes | Evidence | Test count |
|---|---|---|---|
| **0** Interaction-net decision logic (14 NAND2 block types, 92 gates counted once per type) | For one pair of connected nodes: is the pair contradictory, erased, commuting or annihilating, may a rendezvous fire, and the interval (AND/OR/NOT) result | **Kernel-proved** (14 of 14 blocks, plus the 4-dimension conflict reduction) and **SAT-equivalent** ([kernel](proofs/kernel-check.log), [SAT](proofs/yosys-equiv.log)). Gate counts: [`nand-minimality.log`](proofs/nand-minimality.log) | 168 input rows (every input of every block); 109 kernel definitions |
| **1a** BF16 palette unzipper | Rebuilds a 16-bit bfloat16 value from a 12-bit code (sign, 7 mantissa bits, 4-bit palette index) when its exponent is in the palette | **Kernel-proved** (decode is exact) and **exhaustive** through the chip pins ([kernel](proofs/kernel-check.log), [exhaustive](proofs/exhaustive.log)) | 65,536 values, 131,072 decodes, 0 failures |
| **1b** BF16 x BF16 -> FP32 multiplier | Exact product of two bfloat16 numbers as a 32-bit float, with no rounding step. Subnormal inputs and outputs flush to zero | **Not kernel-proved.** **SAT-equivalent** to a reference model and **exhaustive** over all input pairs ([SAT](proofs/yosys-equiv.log), [exhaustive](proofs/exhaustive.log)) | 4,294,967,296 pairs, 0 failures |
| **2** Four-lane fiber unit | For each lane, the exact set of all XOR (or AND) results of one 2-bit value from set A and one from set B | **Kernel-proved**, **SAT-equivalent** and **exhaustive** ([kernel](proofs/kernel-check.log), [SAT](proofs/yosys-equiv.log), [exhaustive](proofs/exhaustive.log)) | 512 lane cases (256 per mode), 0 failures |
| **3** RV32I ALU | 10 RISC-V integer operations on 32-bit values | **Not kernel-proved.** **SAT-equivalent** to a reference model written from the RISC-V specification for every input ([SAT](proofs/yosys-equiv.log)) | All 2^68 (op, a, b) inputs by SAT; plus a simulation sweep of 10^8 random operand pairs per operation and every pair from 66 corner values ([sweep](proofs/alu-sweep.log): 1,006,069,696 cases, 0 failures); 3 directed cocotb checks (ADD, SUB, XOR) |
| Register file, read mux, BIST signature | Host interface and 16-bit self-test signature | Simulation only (cocotb RTL and gate-level) | 1 cocotb test, 5 check groups |

Not proved by anything in this table: the synthesis, placement and routing that turn the RTL into a layout. Tiny Tapeout's gate-level simulation (`gl_test`) checks the synthesized netlist against the same cocotb test.

## Engine 0: interaction-net decision logic

An interaction net is a graph of nodes. Two nodes joined at their principal ports form an *active pair*, and the pair rewrites itself. This engine does not store a net or run a rewrite loop. It is the combinational logic that decides, for one pair presented by the host, what the rewrite is.

It has two tiles of logic over the same operand registers:

- **0a (7 block types, 33 gates)** takes one-bit tags and four 4-bit face vectors per side. It outputs eight flags (read at bank `00`, byte 0).
- **0b (7 block types, 59 gates)** takes two-bit tags and computes similar flags in a four-input form (bank `00`, byte 1).

What each block computes:

| Block | Meaning |
|---|---|
| face_conflict (x2 forms) | One dimension of the pair's face carries both a positive and a negative literal: `(a or b) and neg`. A conflict in any of the 4 dimensions flags the pair as contradictory |
| era_prune / era_either4 | Either node is an eraser, or the pair is contradictory |
| commute / commute4 | The pair is valid, not pruned, and its tags differ |
| annihilate4 | The pair is valid, not pruned, and its tags are equal |
| gals_clk_en | Clock-enable: a load, or a valid pair with no conflict |
| vxchg_fire, xor2_vxchg, vxchg_arb4 | `vxchg` rendezvous: an endpoint arrives at a waiting slot and the pair is not erased; next-slot state; arbitration when exactly one endpoint arrives |
| demorgan_mux / demorgan_alu4 | Interval connectives: meet (and) or join (or), with an optional reversal (not) of one input |
| tag_neq4 | The two 2-bit tags differ |

**What is proved.** Each block's gate netlist equals the specification in the table, on every input, and the kernel checked it ([`kernel-check.log`](proofs/kernel-check.log)). The face-conflict output is also shown equal to `not (clause-ok 4 (clause-meet 4 a b))` from `inet.hypercubical`, so a flagged face has no satisfying interval assignment. The gate netlists in the proof are generated from `src/project.v` by [`gen_proofs.py`](../test/exhaustive/gen_proofs.py), which fails if the RTL and the transcription disagree.

**What is not proved.** The few gates that join the blocks inside each tile (for example the `active_ok` and annihilate glue in 0a) and everything outside Engine 0 are covered by simulation and the SAT check, not by the kernel.

**Gate counts.** Every one of the 14 blocks uses the fewest NAND2 gates possible: 3, 5, 6, 6, 4, 5, 4 for the seven 0a blocks and 6, 9, 7, 9, 9, 9, 10 for `face_conflict4`, `demorgan_alu4`, `era_either4`, `commute4`, `annihilate4`, `vxchg_arb4` and `tag_neq4` (92 in total). For each block and each smaller gate count, a SAT solver (CaDiCaL) shows that no NAND2 circuit of that size computes the block's truth table, and an independent checker (drat-trim) verifies the solver's refutation proof; for example, no 9-gate circuit computes `tag_neq4`. An independent exhaustive enumeration (`minnand.c`) agrees for every count up to 7 ([`nand-minimality.log`](proofs/nand-minimality.log)). Minimality counts gates inside each block only; the glue gates between blocks are not part of the claim. The counts are per block definition in `src/project.v`: each tile instantiates its face-conflict block once per dimension (4 copies), and synthesis maps the RTL to GF180 standard cells, so the counts describe the RTL netlists that the kernel and SAT proofs cover, not the cell count on the die.

## Engine 1: BF16 unzipper and multiplier

bfloat16 (BF16) is a 16-bit float: 1 sign bit, 8 exponent bits, 7 mantissa bits.

### 1a. Unzipper (palette decode)

Neural-network weights use few distinct exponents. The unzipper keeps a palette of 4 exponents (registers `0xC` to `0xF`, reset to `0x7F`, `0x80`, `0x7E`, `0x81`) and one escape-exponent register. A value whose exponent is in the palette is stored as a **12-bit code**: sign and 7 mantissa bits in register `0x9` plus a 4-bit palette index in the low nibble of register `0xA`. Index `0xF` means "use the escape exponent from register `0xB`".

- **The 12-bit code applies only to palette-hit exponents.** A value whose exponent is not in the palette needs its full exponent as well, so it costs more than 12 bits.
- **1.333x (16 / 12) is the ceiling for memory saved, reached only when every exponent hits the palette.** This chip decodes only. Packing is done by the host.
- Decoding is exact: all 65,536 bfloat16 values come back bit for bit (131,072 decodes: each through a palette slot and through the escape register).
- Setting `ctrl[5]` feeds the decoded value to the multiplier as operand A; the decoded value is also readable at bank `10`, bytes 2 and 3.
- Palette indices `0x4` to `0xE` select slot 0. They are not part of the tested interface.

### 1b. Multiplier (BF16 x BF16 -> FP32)

The product of two 8-bit significands has at most 16 bits, which fits in FP32's 24-bit significand. So the multiplier is **exact and needs no rounding**: for normal inputs and a normal result, the output is bit-identical to IEEE-754 binary32.

**Flush-to-zero.** Subnormal inputs (exponent field 0) are read as zero, and any result below the smallest normal FP32 (2^-126) is flushed to zero, with the correct sign. This is the only deviation from IEEE arithmetic besides NaN encoding. Over all 4,294,967,296 input pairs:

| Outcome | Pairs |
|---|---|
| Bit-identical to IEEE-754 binary32 | 4,063,008,352 |
| IEEE result is NaN; chip returns the canonical quiet NaN `0x7FC00000` | 33,228,796 |
| Differ from IEEE only because of flush-to-zero (subnormal input or subnormal result) | 198,730,148 |
| Anything else | 0 |

Overflow returns signed infinity. Infinity times zero returns NaN.

## Engine 2: four-lane fiber unit

Each of the 4 lanes holds a 4-bit mask: bit `k` set means the 2-bit value `k` is a member of a set. With mode **XOR** (`ctrl[4]=0`) a lane outputs the exact set `{x xor y : x in A, y in B}`. With mode **AND** (`ctrl[4]=1`) it outputs `{x and y : x in A, y in B}`. Inputs are `op_a[15:0]` and `op_b[15:0]`; the output is read at bank `10`, bytes 0 and 1.

The kernel proof states this set equality directly for every pair of masks and both modes, and the exhaustive test and the SAT check agree (512 of 512 cases).

## Engine 3: RV32I ALU

Ten RISC-V base-integer operations on `op_a` and `op_b`, selected by `ctrl[3:0]`:

| `ctrl[3:0]` | Op | `ctrl[3:0]` | Op |
|---|---|---|---|
| 0 | ADD | 5 | SLL |
| 1 | SUB | 6 | SRL |
| 2 | XOR | 7 | SRA |
| 3 | OR | 8 | SLT |
| 4 | AND | 9 | SLTU |

Values 10 to 15 behave as ADD. The result is read at bank `11`, bytes 0 to 3. This engine is a combinational ALU only; there is no instruction fetch, register file or program counter, and it is not a processor.

It is **SAT-equivalent to a separately written RV32I reference model for all inputs. It is not kernel-proved.**

As an independent check that does not use yosys, [`alu_sweep.cpp`](../test/exhaustive/alu_sweep.cpp) runs the verilated ALU against a C model written from the RV32I specification: for each of the 10 operations, every pair of 66 corner values (0, 1, -1, the signed extremes, all powers of two, shift amounts 31/32/33, alternating bit patterns and others) plus 10^8 pseudo-random pairs (fixed splitmix64 seed, one quarter of operands drawn from the corner set); for op codes 10 to 15, the corner pairs plus 10^6 random pairs each, expecting ADD. Result: 1,006,069,696 cases, 0 failures ([`alu-sweep.log`](proofs/alu-sweep.log)). Corrupting one case of the C model (SLTU) makes the sweep report 11,238 failures, so the comparison is live.

## BIST signature

A 16-bit signature (reset value `0xA55A`) folds all engine outputs through a linear-feedback shift register each time `uio[5]` (`bist_step`) is high on a clock edge. Read it at bank `00`, bytes 2 and 3. It is checked by simulation only.

## Pinout

| Pin | Name | Direction | Function |
|---|---|---|---|
| `ui[7:0]` | `data_in` | in | Byte written to the selected register |
| `uo[7:0]` | `data_out` | out | Byte selected by `rd_bank` and `byte_idx` |
| `uio[3:0]` | `addr` | in | Register address when writing; `uio[1:0]` is also the byte index when reading |
| `uio[4]` | `wr_en` | in | Write `data_in` to register `addr` on the clock edge |
| `uio[5]` | `bist_step` | in | Advance the BIST signature |
| `uio[7:6]` | `rd_bank` | in | `00` Engine 0 / BIST, `01` multiplier, `10` fiber / unzipped, `11` ALU |

All bidirectional pins are inputs. Clock 25 MHz.

## Register map

| `addr` | Register | | `addr` | Register |
|---|---|---|---|---|
| `0x0` to `0x3` | `op_a[7:0]` to `op_a[31:24]` | | `0x9` | unzipper sign and mantissa |
| `0x4` to `0x7` | `op_b[7:0]` to `op_b[31:24]` | | `0xA` | unzipper palette index (low nibble), `[4]` = meta arrival |
| `0x8` | `ctrl` (`[3:0]` ALU op, `[4]` fiber mode, `[5]` use unzipped operand) | | `0xB` | escape exponent |
| | | | `0xC` to `0xF` | palette exponents 0 to 3 |

Engine 0 inputs: `op_a[0]` pair_valid, `[1]` load_en, `[2]` tag_a, `[3]` tag_b, `[4]` era_a, `[5]` era_b, `[6]` interval select (0a) / and (0b), `[7]` iv_a, `[8]` iv_b, `[9]` vx_arrive, `[10]` vx_wait, `[12:11]` tag_a (0b), `[14:13]` tag_b (0b), `[15]` iv_neg (0b); `op_b[19:16]`, `[23:20]`, `[27:24]`, `[31:28]` are the four face vectors. Flags read at bank `00`: byte 0 = {iv_res, vx_next, vx_fire, gals_clk, annihilate, commute, erase, conflict} (bit 7 to bit 0); byte 1 = {0, iv, vx_arb, annihilate, commute, tag_neq, era, conflict}.

## How to test

**On hardware.** Write the operands, set `ctrl`, set `uio[7:6]` and `uio[1:0]`, read `uo`. Example: write `0x12345678` to `op_a` (addr 0..3) and `0x01020304` to `op_b` (addr 4..7), write `0x00` to `ctrl` (addr 8), set `rd_bank=11`, and read bytes 0 to 3: `0x1336597C`. The board needs only the Tiny Tapeout RP2040/RP2350 demo board.

**In simulation.** `cd test && make` runs the cocotb test (`test/test.py`). Tiny Tapeout CI runs it on the RTL (`test`) and on the synthesized netlist (`gl_test`).

**Reproduce the evidence** (repository root; needs yosys, verilator, python3, the CaDiCaL SAT solver and the drat-trim proof checker (minimality only), and a checkout of avikj/hyperactivity on branch `tt7116-proof-module` for the kernel):

| Command | Produces |
|---|---|
| `bash test/exhaustive/kernel_check.sh /path/to/hyperactivity` | [`kernel-check.log`](proofs/kernel-check.log) |
| `bash test/exhaustive/equiv.sh` | [`yosys-equiv.log`](proofs/yosys-equiv.log) |
| `bash test/exhaustive/run_exhaustive.sh` | [`exhaustive.log`](proofs/exhaustive.log) |
| `python3 test/exhaustive/minimality.py --cadical PATH --drat-trim PATH` (CaDiCaL and drat-trim binaries; ~20 s) | [`nand-minimality.log`](proofs/nand-minimality.log) |
| `bash test/exhaustive/run_alu_sweep.sh` (~30 s) | [`alu-sweep.log`](proofs/alu-sweep.log) |
| `python3 test/exhaustive/gen_proofs.py` | regenerates `docs/proofs/hx-tt-tapeout.hypercubical` |

## External hardware

None required.
