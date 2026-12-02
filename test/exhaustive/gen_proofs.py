#!/usr/bin/env python3
"""Single source of truth for the Engine 0 / Engine 2 / Engine 1-unzipper specifications.

Reads src/project.v and writes
  docs/proofs/hx-tt-tapeout.hypercubical  - kernel module: gate netlists transcribed from project.v,
                                            plain specifications, and proofs that they are equal
  test/exhaustive/spec_ref.v              - the same specifications as Verilog, for yosys equivalence
It also checks every block's truth table against its specification in Python (fails loudly).
Run from the repository root:  python3 test/exhaustive/gen_proofs.py
"""
import re, sys, itertools, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = open(os.path.join(ROOT, 'src/project.v')).read()

# ---------------------------------------------------------------- specification DSL
def V(n): return ('v', n)
def AND(a, b): return ('and', a, b)
def OR(a, b): return ('or', a, b)
def NOT(a): return ('not', a)
def XOR(a, b): return ('xor', a, b)
def ITE(c, a, b): return OR(AND(c, a), AND(NOT(c), b))

def ev(e, env):
    t = e[0]
    if t == 'v': return env[e[1]]
    if t == 'not': return 1 - ev(e[1], env)
    a, b = ev(e[1], env), ev(e[2], env)
    return {'and': a & b, 'or': a | b, 'xor': a ^ b}[t]

def hc(e):
    t = e[0]
    if t == 'v': return e[1]
    if t == 'not': return f"(hx-tt-not {hc(e[1])})"
    return f"(hx-tt-{t} {hc(e[1])} {hc(e[2])})"

def vl(e):
    t = e[0]
    if t == 'v': return e[1]
    if t == 'not': return f"(~{vl(e[1])})"
    return f"({vl(e[1])} {dict(_and='&', _or='|', _xor='^')['_' + t]} {vl(e[2])})"

w0, w1, w2, w3 = V('w0'), V('w1'), V('w2'), V('w3')
# block name -> (plain-language meaning, port meaning, specification)
SPECS = {
 'hx_opt_face_conflict': ("face conflict on one interval dimension: after the meet, the dimension carries both a positive and a negative literal",
                          "w0=pos(a) w1=pos(b) w2=neg(a)|neg(b)", AND(OR(w0, w1), w2)),
 'hx_opt_demorgan_mux':  ("De Morgan interval connective: sel=1 gives the meet a/\\b, sel=0 gives the join a\\/b",
                          "w0=a w1=b w2=sel", ITE(w2, AND(w0, w1), OR(w0, w1))),
 'hx_opt_commute':       ("active pair commutes: pair active and the two agent tags differ",
                          "w0=tag_a w1=tag_b w2=active", AND(w2, XOR(w0, w1))),
 'hx_opt_era_prune':     ("erase: either agent is an eraser, or the pair's face is contradictory",
                          "w0=era_a w1=era_b w2=conflict", OR(w0, OR(w1, w2))),
 'hx_opt_gals_clk_en':   ("GALS clock enable: a load, or a valid pair whose face is consistent",
                          "w0=pair_valid w1=conflict w2=load_en", OR(w2, AND(w0, NOT(w1)))),
 'hx_opt_vxchg_fire':    ("vxchg rendezvous fires: an endpoint arrives at a waiting slot and the pair is not erased",
                          "w0=arrive w1=wait w2=erase", AND(w0, AND(w1, NOT(w2)))),
 'hx_opt_xor2_vxchg':    ("vxchg next-slot state: exactly one of arrive / wait",
                          "w0=arrive w1=wait (w2 unused)", XOR(w0, w1)),
 'hx_meta_cub_face_conflict4': ("face conflict on one interval dimension (4-input form)",
                          "w0=pos(a) w1=pos(b) w2=neg(a) w3=neg(b)", AND(OR(w0, w1), OR(w2, w3))),
 'hx_meta_cub_demorgan_alu4': ("De Morgan interval ALU: x = a xor neg (reversal ~a when neg=1); and=1 gives x/\\b, and=0 gives x\\/b",
                          "w0=a w1=b w2=neg w3=and", ITE(w3, AND(XOR(w0, w2), w1), OR(XOR(w0, w2), w1))),
 'hx_meta_inet_era_either4': ("either agent is an eraser (2-bit tag 00)",
                          "w0,w1=tag_a w2,w3=tag_b", OR(NOT(OR(w0, w1)), NOT(OR(w2, w3)))),
 'hx_meta_inet_commute4': ("active pair commutes: valid, not pruned, tags differ",
                          "w0=pair_valid w1=pruned w2=tag_a[0] w3=tag_b[0]", AND(w0, AND(NOT(w1), XOR(w2, w3)))),
 'hx_meta_inet_annihilate4': ("active pair annihilates: valid, not pruned, tags equal",
                          "w0=pair_valid w1=pruned w2=tag_a[0] w3=tag_b[0]", AND(w0, AND(NOT(w1), NOT(XOR(w2, w3))))),
 'hx_meta_inet_vxchg_arb4': ("vxchg arbitration: slot waiting, pair not pruned, exactly one endpoint arrives",
                          "w0=arrive_a w1=arrive_b w2=wait w3=pruned", AND(w2, AND(NOT(w3), XOR(w0, w1)))),
 'hx_meta_inet_tag_neq4': ("2-bit agent tags differ",
                          "w0,w1=tag_a w2,w3=tag_b", OR(XOR(w0, w2), XOR(w1, w3))),
}

# ---------------------------------------------------------------- parse NAND blocks from project.v
blocks = {}
for name, ports, body in re.findall(r'module (hx_(?:opt|meta)_\w+)\((.*?)\);(.*?)endmodule', SRC, re.S):
    ins = re.findall(r'input wire (w\d+)', ports)
    gates = re.findall(r'wire (w\d+) = ~\((w\d+) & (w\d+)\);', body)
    out = re.search(r'assign y = (w\d+);', body).group(1)
    blocks[name] = (ins, gates, out)
missing = set(SPECS) ^ set(blocks)
if missing: sys.exit(f"spec/RTL block mismatch: {missing}")

def net_eval(ins, gates, out, m):
    v = {ins[i]: (m >> i) & 1 for i in range(len(ins))}
    for g, a, b in gates: v[g] = 1 - (v[a] & v[b])
    return v[out]

def live(gates, out):
    deps = {g: (a, b) for g, a, b in gates}; seen = set(); st = [out]
    while st:
        x = st.pop()
        if x in seen: continue
        seen.add(x); st += list(deps.get(x, ()))
    return [g for g, _, _ in gates if g not in seen]

report = []
for name, (ins, gates, out) in blocks.items():
    meaning, portdoc, spec = SPECS[name]
    n = len(ins)
    for m in range(2 ** n):
        env = {ins[i]: (m >> i) & 1 for i in range(n)}
        if net_eval(ins, gates, out, m) != ev(spec, env):
            sys.exit(f"{name}: netlist differs from spec at input {m:0{n}b}")
    if live(gates, out): sys.exit(f"{name}: dead gates {live(gates, out)}")
    report.append((name, n, len(gates)))

# ---------------------------------------------------------------- fiber lane (Engine 2), transcribed from project.v
a = [V(f'a{i}') for i in range(4)]; b = [V(f'b{i}') for i in range(4)]
def OR_(*xs):
    r = xs[0]
    for x in xs[1:]: r = OR(r, x)
    return r
def ORL(xs): return OR_(*xs)
lx_net = [OR_(AND(a[0],b[0]),AND(a[1],b[1]),AND(a[2],b[2]),AND(a[3],b[3])),
          OR_(AND(a[0],b[1]),AND(a[1],b[0]),AND(a[2],b[3]),AND(a[3],b[2])),
          OR_(AND(a[0],b[2]),AND(a[2],b[0]),AND(a[1],b[3]),AND(a[3],b[1])),
          OR_(AND(a[0],b[3]),AND(a[3],b[0]),AND(a[1],b[2]),AND(a[2],b[1]))]
anya = ORL(a); anyb = ORL(b)
qa_net = [OR_(AND(a[0],anyb),AND(b[0],anya),AND(a[1],b[2]),AND(a[2],b[1])),
          OR(AND(a[1],OR(b[1],b[3])),AND(a[3],b[1])),
          OR(AND(a[2],OR(b[2],b[3])),AND(a[3],b[2])),
          AND(a[3],b[3])]
# cross-check the transcription against the RTL text itself
rtl_lane = re.search(r'wire \[3:0\] lx = \{(.*?)\};\s*wire \[3:0\] qa = \{(.*?)\};', SRC, re.S)
def rtl_bits(txt):
    parts = [p.strip() for p in re.split(r',\s*\n', txt.strip())]
    return list(reversed(parts))
def vexpr(txt, A, B):
    t = txt.replace('(|b)', '(b[0]|b[1]|b[2]|b[3])').replace('(|a)', '(a[0]|a[1]|a[2]|a[3])')
    t = re.sub(r'a\[(\d)\]', lambda m: f'A[{m.group(1)}]', t)
    t = re.sub(r'b\[(\d)\]', lambda m: f'B[{m.group(1)}]', t)
    return eval(t)
lx_rtl, qa_rtl = rtl_bits(rtl_lane.group(1)), rtl_bits(rtl_lane.group(2))
for x in range(16):
    for y in range(16):
        A = [(x >> i) & 1 for i in range(4)]; B = [(y >> i) & 1 for i in range(4)]
        env = {**{f'a{i}': A[i] for i in range(4)}, **{f'b{i}': B[i] for i in range(4)}}
        for k in range(4):
            assert vexpr(lx_rtl[k], A, B) == ev(lx_net[k], env), ('lx', k, x, y)
            assert vexpr(qa_rtl[k], A, B) == ev(qa_net[k], env), ('qa', k, x, y)
            img_x = int(any(A[i] and B[j] and (i ^ j) == k for i in range(4) for j in range(4)))
            img_a = int(any(A[i] and B[j] and (i & j) == k for i in range(4) for j in range(4)))
            assert img_x == ev(lx_net[k], env) and img_a == ev(qa_net[k], env)

# ---------------------------------------------------------------- emit kernel module
B4 = ['true', 'false']
def clauses(fn, nargs, body='refl'):
    return '\n'.join(f"{fn} {' '.join(c)} = {body}" for c in itertools.product(B4, repeat=nargs))

L = []
P = L.append
P("""-- lib/silicon/hx-tt-tapeout.hypercubical — Tiny Tapeout GF26e project 7116 (tt_um_avikj_hyperactivity):
-- kernel-checked specifications of the chip's interaction-net, fiber and unzipper engines (0 postulates).
--   1. Every Engine 0 NAND2 block of src/project.v, transcribed gate for gate (generated by
--      test/exhaustive/gen_proofs.py in avikj/ttgf26-hyperactivity), is proved equal to a plain specification.
--   2. Face-conflict soundness: the tile's conflict output equals `not (clause-ok 4 (clause-meet 4 a b))`
--      from lib/silicon/inet.hypercubical, so by `clause-conflict-unsat` a flagged face has no satisfying
--      interval assignment.
--   3. Engine 2: each fiber lane equals the exact image of XOR / AND on sets of 2-bit values.
--   4. Engine 1 unzipper: every BF16 value decodes back to itself (palette slot or escape register).
-- The BF16 multiplier and the RV32I ALU are verified outside the kernel (yosys SAT equivalence and
-- exhaustive / randomized simulation); see docs/proofs/ in avikj/ttgf26-hyperactivity.
import "inet.hypercubical"


hx-tt-nand : Bool → Bool → Bool
hx-tt-nand true true = false
hx-tt-nand true false = true
hx-tt-nand false y = true

hx-tt-not : Bool → Bool
hx-tt-not true = false
hx-tt-not false = true

hx-tt-and : Bool → Bool → Bool
hx-tt-and true y = y
hx-tt-and false y = false

hx-tt-or : Bool → Bool → Bool
hx-tt-or true y = true
hx-tt-or false y = y

hx-tt-xor : Bool → Bool → Bool
hx-tt-xor true y = hx-tt-not y
hx-tt-xor false y = y
""")
P("\n-- ---------------------------------------------------------------- 1. Engine 0 NAND2 blocks: netlist ≡ specification\n")
for name, (ins, gates, out) in blocks.items():
    meaning, portdoc, spec = SPECS[name]
    base = 'hx-tt-' + name[3:].replace('_', '-')
    n = len(ins); ty = ' → '.join(['Bool'] * (n + 1))
    P(f"-- {meaning}\n-- ports: {portdoc}; {len(gates)} NAND2 gates")
    P(f"{base}-net : {ty}")
    P(f"{base}-net {' '.join(ins)} =")
    P("  let " + "\n      ".join(f"{g} = hx-tt-nand {x} {y}" for g, x, y in gates))
    P(f"  in {out}\n")
    P(f"{base}-spec : {ty}")
    P(f"{base}-spec {' '.join(ins)} = {hc(spec)}\n")
    binders = ' '.join(ins)
    P(f"{base}-correct : ({binders} : Bool) → {base}-net {binders} ≡ {base}-spec {binders}")
    P(clauses(f"{base}-correct", n)); P("\n")

P("""
-- ---------------------------------------------------------------- 2. Face-conflict soundness against lib/silicon/inet.hypercubical
hx-tt-four : Nat
hx-tt-four = suc (suc (suc (suc zero)))

hx-tt-vec4 : Bool → Bool → Bool → Bool → Vec Bool hx-tt-four
hx-tt-vec4 x0 x1 x2 x3 = (x0 , (x1 , (x2 , (x3 , unit))))

hx-tt-or4 : Bool → Bool → Bool → Bool → Bool
hx-tt-or4 x0 x1 x2 x3 = hx-tt-or x0 (hx-tt-or x1 (hx-tt-or x2 x3))

hx-tt-demorgan4 : (x0 x1 x2 x3 : Bool) →
  hx-tt-or4 (not x0) (not x1) (not x2) (not x3) ≡ not (andB x0 (andB x1 (andB x2 (andB x3 true))))
""" + clauses("hx-tt-demorgan4", 4) + """

hx-tt-not-true : (x : Bool) → not x ≡ true → x ≡ false
hx-tt-not-true true = λ h → Empty-rec (false≢true h)
hx-tt-not-true false = λ h → refl

-- one dimension of the HyperINet-Opt tile (m1 = neg(a) | neg(b) in project.v)
hx-tt-opt-fc-dim : (pa pb na nb : Bool) →
  hx-tt-opt-face-conflict-net pa pb (hx-tt-or na nb) ≡ not (lit-ok (b-or2 pa pb) (b-or2 na nb))
""" + clauses("hx-tt-opt-fc-dim", 4) + """

-- one dimension of the HyperMeta-INet tile
hx-tt-meta-fc-dim : (pa pb na nb : Bool) →
  hx-tt-meta-cub-face-conflict4-net pa pb na nb ≡ not (lit-ok (b-or2 pa pb) (b-or2 na nb))
""" + clauses("hx-tt-meta-fc-dim", 4) + "\n")

for tile, blk, mk in [('opt', 'hx-tt-opt-face-conflict-net', lambda k: f"pa{k} pb{k} (hx-tt-or na{k} nb{k})"),
                      ('meta', 'hx-tt-meta-cub-face-conflict4-net', lambda k: f"pa{k} pb{k} na{k} nb{k}")]:
    vs = ' '.join(f"pa{k} na{k} pb{k} nb{k}" for k in range(4))
    ca = "(hx-tt-vec4 pa0 pa1 pa2 pa3 , hx-tt-vec4 na0 na1 na2 na3)"
    cb = "(hx-tt-vec4 pb0 pb1 pb2 pb3 , hx-tt-vec4 nb0 nb1 nb2 nb3)"
    meet = f"(clause-meet hx-tt-four {ca} {cb})"
    lits = [f"(lit-ok (b-or2 pa{k} pb{k}) (b-or2 na{k} nb{k}))" for k in range(4)]
    P(f"-- the {tile} tile's out_conflict = OR over the 4 dimensions (`assign out_conflict = |fc;`)")
    P(f"hx-tt-{tile}-conflict : {' → '.join(['Bool'] * 17)}")
    P(f"hx-tt-{tile}-conflict {vs} =\n  hx-tt-or4 " + ' '.join(f"({blk} {mk(k)})" for k in range(4)) + "\n")
    P(f"hx-tt-{tile}-conflict-sound : ({vs} : Bool) →\n  hx-tt-{tile}-conflict {vs} ≡ not (clause-ok hx-tt-four {meet})")
    P(f"hx-tt-{tile}-conflict-sound {vs} =")
    P(f"  catB (hx-tt-{tile}-conflict {vs})")
    P(f"       (hx-tt-or4 " + ' '.join(f"(not {l})" for l in lits) + ")")
    P(f"       (not (clause-ok hx-tt-four {meet}))")
    P(f"       (λ i → hx-tt-or4 " + ' '.join(f"(hx-tt-{tile}-fc-dim pa{k} pb{k} na{k} nb{k} i)" for k in range(4)) + ")")
    P(f"       (hx-tt-demorgan4 {' '.join(lits)})\n")
    P(f"-- a flagged face has no satisfying interval assignment (clause-conflict-unsat, lib/silicon/inet.hypercubical)")
    P(f"hx-tt-{tile}-conflict-prunes : ({vs} : Bool) → (rho : Vec Bool hx-tt-four) →\n  hx-tt-{tile}-conflict {vs} ≡ true → clause-sat hx-tt-four {meet} rho ≡ false")
    P(f"hx-tt-{tile}-conflict-prunes {vs} rho = λ h →")
    P(f"  clause-conflict-unsat hx-tt-four {meet} rho")
    P(f"    (hx-tt-not-true (clause-ok hx-tt-four {meet})")
    P(f"      (catB (not (clause-ok hx-tt-four {meet})) (hx-tt-{tile}-conflict {vs}) true")
    P(f"            (sym (hx-tt-{tile}-conflict-sound {vs})) h))\n")

# ---------------------------------------------------------------- 3. fiber lane
P("-- ---------------------------------------------------------------- 3. Engine 2: fiber lane ≡ exact set image of XOR / AND on 2-bit values")
P("""-- a lane input is a set of 2-bit values, one bit per value: a0 = {00}, a1 = {01}, a2 = {10}, a3 = {11}
hx-tt-sel : Bool → Bool → Bool → Bool → Bool → Bool → Bool
hx-tt-sel x0 x1 x2 x3 true true = x3
hx-tt-sel x0 x1 x2 x3 true false = x2
hx-tt-sel x0 x1 x2 x3 false true = x1
hx-tt-sel x0 x1 x2 x3 false false = x0

hx-tt-beq : Bool → Bool → Bool
hx-tt-beq x y = hx-tt-not (hx-tt-xor x y)

-- k is in the image of op over (a, b) iff some i in a and j in b have op i j = k
-- (i, j, k are 2-bit values (hi , lo); op is XOR or AND applied bitwise)
""")
args8 = "a0 a1 a2 a3 b0 b1 b2 b3"
tup = lambda xs: f"({xs[0]} , ({xs[1]} , ({xs[2]} , {xs[3]})))"
def orchain(ts):
    return ts[0] if len(ts) == 1 else f"(hx-tt-or {ts[0]} {orchain(ts[1:])})"
for opname, op in [('xor', 'hx-tt-xor'), ('and', 'hx-tt-and')]:
    P(f"hx-tt-img-term-{opname} : {' -> '.join(['Bool'] * 15)}".replace('->', '→'))
    P(f"hx-tt-img-term-{opname} {args8} ih il jh jl kh kl =")
    P(f"  hx-tt-and (hx-tt-and (hx-tt-sel a0 a1 a2 a3 ih il) (hx-tt-sel b0 b1 b2 b3 jh jl))")
    P(f"            (hx-tt-and (hx-tt-beq ({op} ih jh) kh) (hx-tt-beq ({op} il jl) kl))\n")
    terms = [f"(hx-tt-img-term-{opname} {args8} {ih} {il} {jh} {jl} kh kl)"
             for ih, il, jh, jl in itertools.product(B4, repeat=4)]
    P(f"hx-tt-image-{opname} : {' → '.join(['Bool'] * 11)}")
    P(f"hx-tt-image-{opname} {args8} kh kl =\n  {orchain(terms)}\n")
P(f"hx-tt-fiber-lane-net : Bool → {' → '.join(['Bool'] * 8)} → Bool × (Bool × (Bool × Bool))")
P(f"hx-tt-fiber-lane-net true {args8} = {tup([hc(e) for e in qa_net])}")
P(f"hx-tt-fiber-lane-net false {args8} = {tup([hc(e) for e in lx_net])}\n")
kk = [('false', 'false'), ('false', 'true'), ('true', 'false'), ('true', 'true')]
for opname, flag in [('xor', 'false'), ('and', 'true')]:
    img = tup([f"(hx-tt-image-{opname} {args8} {kh} {kl})" for kh, kl in kk])
    # staged case split: 16 lemmas over b (16 cases each), one per value of a
    for ca in itertools.product(B4, repeat=4):
        tag = ''.join('1' if x == 'true' else '0' for x in ca)
        sub = dict(zip(['a0', 'a1', 'a2', 'a3'], ca))
        fill = lambda t: re.sub(r'\ba([0-3])\b', lambda m: sub['a' + m.group(1)], t)
        P(f"hx-tt-fiber-{opname}-image-a{tag} : (b0 b1 b2 b3 : Bool) →\n  {fill(f'hx-tt-fiber-lane-net {flag} {args8}')} ≡ {fill(img)}")
        P(clauses(f"hx-tt-fiber-{opname}-image-a{tag}", 4)); P("")
    P(f"hx-tt-fiber-{opname}-image : ({args8} : Bool) →\n  hx-tt-fiber-lane-net {flag} {args8} ≡ {img}")
    for ca in itertools.product(B4, repeat=4):
        tag = ''.join('1' if x == 'true' else '0' for x in ca)
        P(f"hx-tt-fiber-{opname}-image {' '.join(ca)} b0 b1 b2 b3 = hx-tt-fiber-{opname}-image-a{tag} b0 b1 b2 b3")
    P("")

# ---------------------------------------------------------------- 4. unzipper
P("""
-- ---------------------------------------------------------------- 4. Engine 1 unzipper: lossless palette decode
-- palette index zip_meta[3:0] = (x3 x2 x1 x0): 0..3 pick pal0..pal3, 15 picks the escape register, 4..14 pick pal0
hx-tt-pal-sel : {E : Type} → Bool → Bool → Bool → Bool → E → E → E → E → E → E
hx-tt-pal-sel true true true true p0 p1 p2 p3 esc = esc
hx-tt-pal-sel true true true false p0 p1 p2 p3 esc = p0
hx-tt-pal-sel true true false x0 p0 p1 p2 p3 esc = p0
hx-tt-pal-sel true false x1 x0 p0 p1 p2 p3 esc = p0
hx-tt-pal-sel false true x1 x0 p0 p1 p2 p3 esc = p0
hx-tt-pal-sel false false true true p0 p1 p2 p3 esc = p3
hx-tt-pal-sel false false true false p0 p1 p2 p3 esc = p2
hx-tt-pal-sel false false false true p0 p1 p2 p3 esc = p1
hx-tt-pal-sel false false false false p0 p1 p2 p3 esc = p0

-- bf16_unzipped = {zip_sm[7], pal_exp, zip_sm[6:0]} = (sign , (exponent , mantissa))
hx-tt-unzip : {E M : Type} → Bool → M → E → Bool × (E × M)
hx-tt-unzip s m e = (s , (e , m))

-- lossless: whatever slot holds a value's exponent, its 12-bit code (sign, mantissa, slot) decodes to it
hx-tt-unzip-lossless : (E M : Type) → (zs : Bool) → (zm : M) → (ze : E) → (p0 p1 p2 p3 pe : E) →
  (x3 x2 x1 x0 : Bool) → hx-tt-pal-sel x3 x2 x1 x0 p0 p1 p2 p3 pe ≡ ze →
  hx-tt-unzip zs zm (hx-tt-pal-sel x3 x2 x1 x0 p0 p1 p2 p3 pe) ≡ (zs , (ze , zm))
hx-tt-unzip-lossless E M zs zm ze p0 p1 p2 p3 pe x3 x2 x1 x0 hp = λ j → (zs , (hp j , zm))

-- coverage: the four palette slots and the escape index reach their registers
hx-tt-slot0 : {E : Type} → (p0 p1 p2 p3 esc : E) → hx-tt-pal-sel false false false false p0 p1 p2 p3 esc ≡ p0
hx-tt-slot0 p0 p1 p2 p3 esc = refl
hx-tt-slot1 : {E : Type} → (p0 p1 p2 p3 esc : E) → hx-tt-pal-sel false false false true p0 p1 p2 p3 esc ≡ p1
hx-tt-slot1 p0 p1 p2 p3 esc = refl
hx-tt-slot2 : {E : Type} → (p0 p1 p2 p3 esc : E) → hx-tt-pal-sel false false true false p0 p1 p2 p3 esc ≡ p2
hx-tt-slot2 p0 p1 p2 p3 esc = refl
hx-tt-slot3 : {E : Type} → (p0 p1 p2 p3 esc : E) → hx-tt-pal-sel false false true true p0 p1 p2 p3 esc ≡ p3
hx-tt-slot3 p0 p1 p2 p3 esc = refl
hx-tt-escape : {E : Type} → (p0 p1 p2 p3 esc : E) → hx-tt-pal-sel true true true true p0 p1 p2 p3 esc ≡ esc
hx-tt-escape p0 p1 p2 p3 esc = refl
""")
open(os.path.join(ROOT, 'docs/proofs/hx-tt-tapeout.hypercubical'), 'w').write('\n'.join(L))

# ---------------------------------------------------------------- spec_ref.v for yosys
R = ["// Generated by test/exhaustive/gen_proofs.py from the same specifications the kernel module proves.",
     "`default_nettype none"]
for name, (ins, gates, out) in blocks.items():
    R.append(f"module spec_{name}({', '.join('input wire ' + i for i in ins)}, output wire y);")
    R.append(f"  assign y = {vl(SPECS[name][2])};\nendmodule")
# Engine 2 specification: each output bit k is the OR over all (i, j) with op(i, j) == k of a[i] & b[j]
R.append("module spec_fiber_unit(input wire op_and, input wire [15:0] a_vec, input wire [15:0] b_vec, output wire [15:0] y_vec);")
for lane in range(4):
    for k in range(4):
        def img(f):
            return ' | '.join(f"(a_vec[{lane*4+i}] & b_vec[{lane*4+j}])" for i in range(4) for j in range(4) if f(i, j) == k)
        R.append(f"  assign y_vec[{lane*4+k}] = op_and ? ({img(lambda i, j: i & j)}) : ({img(lambda i, j: i ^ j)});")
R.append("endmodule")
open(os.path.join(ROOT, 'test/exhaustive/spec_blocks.v'), 'w').write('\n'.join(R) + '\n')

for name, n, g in report: print(f"{name:28s} inputs={n} gates={g:2d}  truth table == spec  (no dead gates)")
print("fiber lane: RTL text == transcription == set image (512/512)")
print("wrote docs/proofs/hx-tt-tapeout.hypercubical, test/exhaustive/spec_blocks.v")
