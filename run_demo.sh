#!/usr/bin/env bash
# Forge & Filament — Snapmaker Phase 2 verification demo (one command).
#   bash run_demo.sh
# Runs: (1) SliceGate fixture demo, (2) Layered Relief pipeline end-to-end on
# the bundled sample artwork, (3) mesh-gate check of every generated body,
# (4) manifest comparison against samples/expected/build_manifest.json.
# Prints PASS/FAIL per stage and exits non-zero if any hard check fails.
# The slice layer (Bambu Studio) is NOT run here — it needs a local Bambu
# Studio install; see README "Slice layer" for its commands and our results.
set -u
cd "$(dirname "$0")"
PKG="$PWD"
PY="${PYTHON:-python3}"
FAIL=0

echo "=== Stage A: SliceGate mesh-gate fixture demo ==="
"$PY" slicegate/demo_regression.py || FAIL=1

echo
echo "=== Stage B: Layered Relief pipeline (artwork -> 16 body STLs) ==="
WORK="$PKG/.demo-work"
rm -rf "$WORK"; mkdir -p "$WORK"
cp layered-relief/stage1_segment.py layered-relief/stage2_extrude.py "$WORK/"
( cd "$WORK" && "$PY" stage1_segment.py && "$PY" stage2_extrude.py ) || FAIL=1

echo
echo "=== Stage C: mesh gate on every generated body ==="
if [ -d "$WORK/stl" ]; then
  for f in "$WORK"/stl/coaster_*.stl; do
    case "$f" in *combined*) continue;; esac
    v="$("$PY" slicegate/mesh_gate.py "$f" 2>/dev/null | grep '^VERDICT' || true)"
    echo "$(basename "$f"): $v"
    [ "$v" = "VERDICT: PASS" ] || FAIL=1
  done
  echo "--- combined file (known, disclosed in the entry): ---"
  "$PY" slicegate/mesh_gate.py "$WORK/stl/coaster_v4_combined.stl" 2>/dev/null | grep -E 'winding_bad|VERDICT' || true
  echo "(expected: 15 unbalanced-winding edges where bodies touch — this is why"
  echo " the gate is run per body, exactly as disclosed in the forum entry)"
else
  echo "no stl output — Stage B failed"; FAIL=1
fi

echo
echo "=== Stage D: manifest vs expected (samples/expected/build_manifest.json) ==="
"$PY" - "$WORK/build_manifest.json" "$PKG/samples/expected/build_manifest.json" <<'EOF' || FAIL=1
import json, sys
try:
    a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2]))
except Exception as e:
    print("manifest compare: cannot read manifests:", e); sys.exit(1)
fa = {x['body']: x['volume_cm3'] for x in a['bodies']}
fb = {x['body']: x['volume_cm3'] for x in b['bodies']}
ok = fa == fb and a['combined'] == b['combined']
print("bodies:", len(fa), "combined:", a['combined'])
print("manifest compare:", "MATCH" if ok else f"MISMATCH fresh={fa} expected={fb}")
sys.exit(0 if ok else 1)
EOF

echo
if [ "$FAIL" = 0 ]; then echo "DEMO RESULT: PASS (all hard checks)"; else echo "DEMO RESULT: FAIL — see stage output above"; fi
exit $FAIL
