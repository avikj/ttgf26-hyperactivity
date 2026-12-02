#!/usr/bin/env python3
"""Exact NAND2 gate counts for every Engine 0 block in src/project.v, by two independent methods.

1. SAT (test/exhaustive/nand_exact.py): for k = 1, 2, ... asks CaDiCaL whether a k-gate NAND2 circuit
   computes the block's truth table. Every "no" comes with a DRAT proof that drat-trim checks; the first
   "yes" is decoded and re-simulated. This gives the exact minimum.
2. Exhaustive enumeration (test/exhaustive/minnand.c): a plain depth-first search over all NAND2 circuits,
   run up to min(minimum, 7) gates as a cross-check of the SAT encoding.

  python3 test/exhaustive/minimality.py [--cadical PATH] [--drat-trim PATH]
  (CaDiCaL: github.com/arminbiere/cadical; drat-trim: github.com/marijnheule/drat-trim)
"""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import nand_exact
a = sys.argv
cad = a[a.index('--cadical') + 1] if '--cadical' in a else 'cadical'
drt = a[a.index('--drat-trim') + 1] if '--drat-trim' in a else 'drat-trim'
src = open(os.path.join(here, '..', '..', 'src/project.v')).read()
exe = os.path.join(tempfile.mkdtemp(), 'minnand')
subprocess.check_call(['cc', '-O3', '-o', exe, os.path.join(here, 'minnand.c')])

blocks = []
for name, ports, body in re.findall(r'module (hx_(?:opt|meta)_\w+)\((.*?)\);(.*?)endmodule', src, re.S):
    ins = re.findall(r'input wire (w\d+)', ports)
    gates = re.findall(r'wire (w\d+) = ~\((w\d+) & (w\d+)\);', body)
    out = re.search(r'assign y = (w\d+);', body).group(1)
    tt = 0
    for m in range(2 ** len(ins)):
        v = {ins[i]: (m >> i) & 1 for i in range(len(ins))}
        for g, x, y in gates: v[g] = 1 - (v[x] & v[y])
        tt |= v[out] << m
    blocks.append((name, len(ins), len(gates), tt))

def sat_min(b):
    name, n, g, tt = b
    steps = []
    for k in range(1, g + 1):
        res, st, gates, nv, nc, cert = nand_exact.solve(n, tt, k, cad, drt)
        if res == 'SAT': return k, steps
        if not cert[0]: sys.exit(f"{name}: DRAT certificate for k={k} NOT verified")
        steps.append(cert[2])
    return None, steps

def dfs(b, k):
    name, n, g, tt = b
    lim = min(k, 7)
    return subprocess.run([exe, str(n), f'{tt:x}', str(lim)], capture_output=True, text=True).stdout.strip(), lim

with ThreadPoolExecutor(os.cpu_count()) as ex:
    sat = list(ex.map(sat_min, blocks))
    cross = list(ex.map(lambda bk: dfs(*bk), [(b, s[0]) for b, s in zip(blocks, sat)]))

print("design: src/project.v   SAT: CaDiCaL + drat-trim (every UNSAT certified)   cross-check: minnand.c enumeration")
print(f"{'block':28s} {'in':>2s} {'RTL':>3s} {'min':>3s}  {'UNSAT certificates (k=1..min-1)':32s} enumeration cross-check")
total = 0; ok = True
for (name, n, g, tt), (k, certs), (d, lim) in zip(blocks, sat, cross):
    total += g
    agree = (d == f"min={k}") if k <= 7 else (d == f"min>{lim}")
    ok &= agree and k == g
    print(f"{name:28s} {n:>2d} {g:>3d} {k:>3d}  {len(certs)} verified, largest {max(certs) if certs else 0:>8d} bytes   {d:8s} {'agrees' if agree else 'DISAGREES'}")
print(f"total NAND2 gates in Engine 0: {total}")
print("every block uses exactly its minimum number of NAND2 gates" if ok else "NOT every block is minimal")
