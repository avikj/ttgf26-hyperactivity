#!/usr/bin/env python3
"""Exact NAND2 circuit-size search by SAT, with machine-checked UNSAT certificates.

For a truth table f on n inputs and a gate count k, builds a CNF that is satisfiable iff some
circuit of exactly k two-input NAND gates (inputs may repeat, so NOT is allowed) computes f with
every gate used. Checking k = 1, 2, ... therefore finds the exact minimum: a circuit with dead gates
shrinks to a smaller all-gates-used circuit, which an earlier k would have found.
SAT answers are decoded and re-simulated; UNSAT answers are certified with CaDiCaL's DRAT proof
and checked independently with drat-trim.

  python3 test/exhaustive/nand_exact.py N TT_HEX KMAX [--cadical PATH] [--drat-trim PATH]
"""
import itertools, os, subprocess, sys, tempfile, time

def build(n, f, k):
    rows = 1 << n
    nv = [0]
    def new():
        nv[0] += 1; return nv[0]
    val = {}            # (gate, row) -> var
    for i in range(k):
        for t in range(rows): val[(i, t)] = new()
    def lit(sig, t):     # returns ('c', bool) for inputs, ('v', var) for gates
        return ('c', bool((t >> sig) & 1)) if sig < n else ('v', val[(sig - n, t)])
    sel = {}; clauses = []
    for i in range(k):
        pairs = [(a, b) for a in range(n + i) for b in range(a, n + i)]
        for p in pairs: sel[(i,) + p] = new()
        clauses.append([sel[(i,) + p] for p in pairs])          # at least one source pair
        for (a, b) in pairs:
            s = sel[(i, a, b)]
            for t in range(rows):
                g = val[(i, t)]
                A, B = lit(a, t), lit(b, t)
                # g <-> not(A and B):  (g or A), (g or B), (not g or not A or not B)
                for X in (A, B):
                    if X[0] == 'c':
                        if not X[1]: clauses.append([-s, g])
                    else: clauses.append([-s, g, X[1]])
                c = [-s, -g]; ok = True
                for X in (A, B):
                    if X[0] == 'c':
                        if not X[1]: ok = False
                    else: c.append(-X[1])
                if ok: clauses.append(c)
    for t in range(rows):                                          # last gate is the output
        clauses.append([val[(k - 1, t)] if (f >> t) & 1 else -val[(k - 1, t)]])
    for i in range(k - 1):                                         # every other gate feeds a later gate
        clauses.append([sel[(j, a, b)] for (j, a, b) in sel if j > i and n + i in (a, b)])
    return nv[0], clauses, sel

def simulate(n, gates, t):
    v = [(t >> i) & 1 for i in range(n)]
    for a, b in gates: v.append(1 - (v[a] & v[b]))
    return v[-1]

def solve(n, f, k, cadical, drat):
    nvars, clauses, sel = build(n, f, k)
    d = tempfile.mkdtemp(); cnf = os.path.join(d, 'f.cnf'); prf = os.path.join(d, 'f.drat')
    with open(cnf, 'w') as fh:
        fh.write(f"p cnf {nvars} {len(clauses)}\n")
        for c in clauses: fh.write(' '.join(map(str, c)) + ' 0\n')
    t0 = time.time()
    r = subprocess.run([cadical, '-q', '--no-binary', cnf, prf], capture_output=True, text=True)
    st = time.time() - t0
    if r.returncode == 10:
        model = {int(x) for line in r.stdout.splitlines() if line.startswith('v') for x in line.split()[1:] if int(x) > 0}
        gates = []
        for i in range(k):
            a, b = next((a, b) for (j, a, b), s in sel.items() if j == i and s in model)
            gates.append((a, b))
        assert all(simulate(n, gates, t) == (f >> t) & 1 for t in range(1 << n)), "decoded circuit is wrong"
        return 'SAT', st, gates, nvars, len(clauses), None
    assert r.returncode == 20, r.stdout + r.stderr
    t1 = time.time()
    dr = subprocess.run([drat, cnf, prf], capture_output=True, text=True).stdout
    verified = 's VERIFIED' in dr
    return 'UNSAT', st, None, nvars, len(clauses), (verified, time.time() - t1, os.path.getsize(prf))

if __name__ == '__main__':
    a = sys.argv
    n, f, kmax = int(a[1]), int(a[2], 16), int(a[3])
    cad = a[a.index('--cadical') + 1] if '--cadical' in a else 'cadical'
    drt = a[a.index('--drat-trim') + 1] if '--drat-trim' in a else 'drat-trim'
    for k in range(1, kmax + 1):
        res, st, gates, nv, nc, cert = solve(n, f, k, cad, drt)
        if res == 'SAT':
            names = [f"x{i}" for i in range(n)] + [f"g{i}" for i in range(k)]
            print(f"k={k:2d}  SAT    ({nv} vars, {nc} clauses, {st:.1f}s)  circuit verified on all {1<<n} rows:")
            for i, (p, q) in enumerate(gates): print(f"         g{i} = NAND({names[p]}, {names[q]})")
            print(f"minimum = {k}"); break
        v, vt, sz = cert
        print(f"k={k:2d}  UNSAT  ({nv} vars, {nc} clauses, {st:.1f}s)  DRAT proof {sz} bytes: drat-trim {'VERIFIED' if v else 'NOT VERIFIED'} ({vt:.1f}s)")
        if not v: sys.exit("certificate failed")
    else:
        print(f"no circuit with <= {kmax} gates")
