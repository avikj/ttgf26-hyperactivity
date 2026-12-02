#!/usr/bin/env python3
"""NAND2 gate-count lower bounds for the Engine 0 blocks in src/project.v.

For every hx_opt_* / hx_meta_* block this reads the netlist, computes its truth table, and runs an
exhaustive search (test/exhaustive/minnand.c) for the smallest NAND2 circuit with that truth table.
The search is complete: "no circuit with k gates" means no NAND2 circuit with k gates exists.

  python3 test/exhaustive/minimality.py          # fast: exact minimum where it is cheap (seconds)
  python3 test/exhaustive/minimality.py --deep   # also rule out <= 8 gates for the five 9/11-gate blocks (hours-scale CPU)
"""
import re, subprocess, sys, os, tempfile
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, '..', '..')
src = open(os.path.join(root, 'src/project.v')).read()
deep = '--deep' in sys.argv
exe = os.path.join(tempfile.mkdtemp(), 'minnand')
subprocess.check_call(['cc', '-O3', '-o', exe, os.path.join(here, 'minnand.c')])
jobs = []
total = 0
print(f"design: src/project.v; search source: test/exhaustive/minnand.c")
print(f"{'block':26s} {'in':>2s} {'RTL gates':>9s}  result")
for name, ports, body in re.findall(r'module (hx_(?:opt|meta)_\w+)\((.*?)\);(.*?)endmodule', src, re.S):
    ins = re.findall(r'input wire (w\d+)', ports)
    gates = re.findall(r'wire (w\d+) = ~\((w\d+) & (w\d+)\);', body)
    out = re.search(r'assign y = (w\d+);', body).group(1)
    n = len(ins); total += len(gates)
    tt = 0
    for m in range(2 ** n):
        v = {ins[i]: (m >> i) & 1 for i in range(n)}
        for g, a, b in gates: v[g] = 1 - (v[a] & v[b])
        tt |= v[out] << m
    cheap = n == 3 or len(gates) <= 7
    limit = len(gates) if cheap else (8 if deep else 7)
    jobs.append((name, n, len(gates), limit, tt))
def run(j):
    name, n, g, limit, tt = j
    return subprocess.run([exe, str(n), f'{tt:x}', str(limit)], capture_output=True, text=True).stdout.strip()
with ThreadPoolExecutor(os.cpu_count()) as ex: results = list(ex.map(run, jobs))
for (name, n, g, limit, tt), r in zip(jobs, results):
    gates = [0] * g
    if r.startswith('min='):
        k = int(r[4:]); res = f"exact minimum = {k}" + (" (RTL is minimal)" if k == g else f" (RTL has {g})")
    elif limit + 1 == g:
        res = f"no NAND2 circuit with <= {limit} gates exists, so the RTL's {g} gates is the exact minimum"
    else:
        res = f"no NAND2 circuit with <= {limit} gates exists; RTL uses {g} (minimum in {limit+1}..{g})"
    print(f"{name:26s} {n:>2d} {g:>9d}  {res}")
print(f"total NAND2 gates in Engine 0: {total}")
