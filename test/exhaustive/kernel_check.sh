#!/usr/bin/env bash
# Kernel check of docs/proofs/hx-tt-tapeout.hypercubical with the hyperactivity checker.
# Usage (repo root): bash test/exhaustive/kernel_check.sh /path/to/hyperactivity
#   /path/to/hyperactivity: a checkout of avikj/hyperactivity (branch tt7116-proof-module @ 8d22793b or later),
#   which supplies the kernel (src/) and lib/silicon/inet.hypercubical that the module imports.
# Prints the pass/fail count, the trusted surface (#trusted), and a negative control (a corrupted gate must fail).
set -euo pipefail
HX=$(cd "${1:?usage: kernel_check.sh /path/to/hyperactivity}" && pwd)
HERE=$(cd "$(dirname "$0")/../.." && pwd)
P=$HERE/docs/proofs/hx-tt-tapeout.hypercubical
M=lib/silicon/hx-tt-tapeout.hypercubical
cd "$HX"
[ -x build/cubical ] || make build/cubical >/dev/null
T=$(mktemp -d)
echo "kernel source: git tree of src/ = $(git -C "$HX" rev-parse HEAD:src 2>/dev/null || echo unknown); build/cubical sha256 $(sha256sum build/cubical | cut -c1-16)"
echo "store root:    $(cat store/ROOT/root)   module: $(./build/cubical --head $M 2>/dev/null | tail -1)"
echo "proof file:    docs/proofs/hx-tt-tapeout.hypercubical  sha256 $(sha256sum "$P" | cut -c1-16)  ($(grep -c '^hx-tt-.* : ' "$P") definitions)"
echo; echo "== kernel check (the file is loaded in place of the store's copy of $M)"
./build/cubical --with $M "$P" $M 2>&1 | tail -3
echo; echo "== trusted surface: every postulate and primitive in scope"
{ cat "$P"; echo; echo '#trusted'; } > "$T/trusted.hypercubical"
./build/cubical --with $M "$T/trusted.hypercubical" $M 2>&1 | grep -E '^trusted:' > "$T/trusted.txt"
sed 's/), /)\n/g; s/^trusted: //' "$T/trusted.txt" | sed 's/^/    /'
if grep -q postulate "$T/trusted.txt"; then echo "    WARNING: postulates present"; else echo "    postulates: 0 (every entry is a kernel primitive)"; fi
echo; echo "== negative control: corrupt one gate of face_conflict (nand -> and); the check must fail"
sed '0,/w3 = hx-tt-nand w0 w2/s//w3 = hx-tt-and w0 w2/' "$P" > "$T/mutant.hypercubical"
if ./build/cubical --with $M "$T/mutant.hypercubical" $M > "$T/mut.log" 2>&1; then rc=0; else rc=$?; fi
grep -E '^FAIL' "$T/mut.log" | sed 's/^/    /'; tail -1 "$T/mut.log"
rm -rf "$T"
