#!/bin/sh
# Compile KiCad 10.0.5's own microstrip and coplanar calculator sources (copies in docs/references/files/)
# against the stub headers here and print the three comparison cases of tests/test_zcalc.py.
# Usage: ./run --native sh analysis/18_impedance/kicad_ref/build.sh   (needs g++; writes to a temp dir only)
set -e
here=$(cd "$(dirname "$0")" && pwd)
refs="$here/../../../docs/references/files"
out=$(mktemp -d)
g++ -O1 -I"$here" -o "$out/ms" "$here/ms_main.cpp" "$refs/kicad-10.0.5-microstrip-calcs.cpp"
cp "$refs/kicad-10.0.5-coplanar.cpp" "$out/coplanar.cpp"
g++ -O1 -I"$here/cp" -o "$out/cpl" "$here/cp_main.cpp" "$out/coplanar.cpp"
echo "microstrip: Z0 er_eff alpha_c alpha_d (dB/m) Z0_static"
# w h t er tand freq sigma rough
printf '0.17e-3 0.0994e-3 35e-6 4.1 0.02 5.8e9 5.8e7 0\n0.4e-3 0.1107e-3 43.2e-6 4.5 0.02 5.8e9 5.8e7 0\n0.2e-3 0.1e-3 0 4.6 0.0 1e9 5.8e7 0\n' | "$out/ms"
echo "grounded CPW: Z0 er_eff alpha_c alpha_d (dB/m)"
# w s h t er tand freq sigma
printf '0.15e-3 0.2e-3 0.0994e-3 35e-6 4.1 0.02 5.8e9 5.8e7\n0.28e-3 0.2e-3 0.508e-3 17e-6 3.66 0.004 5.8e9 5.8e7\n' | "$out/cpl"
rm -rf "$out"
