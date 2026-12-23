#!/usr/bin/env python3
"""SliceGate demo regression — self-contained synthetic fixture suite.

Runs the mesh gate (../mesh_gate.py beside this script) over the five
bundled fixtures and checks verdict + exit code + the decisive reason:

  good-cube.stl           watertight 20 mm cube          -> PASS (rc 0)
  bad-gap.stl             two watertight bodies, 1 mm vertical gap
                          -> PASS at the MESH gate (rc 0): the gap is the
                             slice layer's class, not a geometry defect.
                             (slice_gate.sh kills it with rc 156 — see README)
  bad-inverted.stl        inverted cube, signed vol < 0  -> FAIL (rc 1)
  bad-partial-invert.stl  some faces flipped             -> FAIL (rc 1, winding)
  bad-open.stl            open shell, missing face       -> FAIL (rc 1, boundary)

Exit 0 only if every case meets its expectation.
This is the demo subset of the shop's full regression suite; the full
suite additionally pins residue counts on three real production meshes
(see README, Known limitations).
"""
import subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE / "mesh_gate.py"
FIX = HERE / "fixtures"

CASES = [
    ("good-cube",          FIX / "good-cube.stl",          0, "VERDICT: PASS"),
    ("gap-is-slice-class", FIX / "bad-gap.stl",            0, "VERDICT: PASS"),
    ("bad-inverted",       FIX / "bad-inverted.stl",       1, "signed volume"),
    ("bad-partial-invert", FIX / "bad-partial-invert.stl", 1, "winding"),
    ("bad-open",           FIX / "bad-open.stl",           1, "boundary/odd"),
]

def main():
    ok_all = True
    for name, path, expect_rc, expect_txt in CASES:
        if not path.exists():
            print(f"{name:22s} MISSING {path}"); ok_all = False; continue
        r = subprocess.run([sys.executable, str(GATE), str(path)],
                           capture_output=True, text=True, timeout=300)
        met = (r.returncode == expect_rc and expect_txt in r.stdout)
        ok_all &= met
        verdict = next((l for l in r.stdout.splitlines() if l.startswith("VERDICT")), "")
        print(f"{name:22s} expect_rc={expect_rc} rc={r.returncode} met={met}  {verdict[:80]}")
    print("DEMO REGRESSION:", "ALL EXPECTATIONS MET" if ok_all else "EXPECTATIONS FAILED")
    return 0 if ok_all else 1

if __name__ == "__main__":
    sys.exit(main())
