#!/usr/bin/env python3
"""Stages C+D of the verification demo (used by run_demo.bat; run_demo.sh
carries the same logic inline):
  C — mesh-gate every generated body in .demo-work/stl (all must PASS);
      the combined file is reported, not failed (disclosed 15 winding edges).
  D — compare .demo-work/build_manifest.json to samples/expected.
Exit 0 only if every hard check passes.
"""
import json, subprocess, sys
from pathlib import Path

PKG = Path(__file__).resolve().parent
WORK = PKG / ".demo-work"
GATE = PKG / "slicegate" / "mesh_gate.py"

def gate(path):
    r = subprocess.run([sys.executable, str(GATE), str(path)],
                       capture_output=True, text=True, timeout=600)
    return r.stdout

def main():
    fail = False
    stl_dir = WORK / "stl"
    if not stl_dir.is_dir():
        print("no stl output — Stage B failed"); return 1
    print("=== Stage C: mesh gate on every generated body ===")
    for f in sorted(stl_dir.glob("coaster_*.stl")):
        if "combined" in f.name: continue
        verdict = next((l for l in gate(f).splitlines() if l.startswith("VERDICT")), "")
        print(f"{f.name}: {verdict}")
        if verdict != "VERDICT: PASS": fail = True
    out = gate(stl_dir / "coaster_v4_combined.stl")
    wb = next((l.strip() for l in out.splitlines() if "winding_bad" in l), "")
    print(f"combined file: {wb}  (expected: 15 unbalanced-winding edges — disclosed)")
    print()
    print("=== Stage D: manifest vs expected ===")
    try:
        a = json.loads((WORK / "build_manifest.json").read_text())
        b = json.loads((PKG / "samples" / "expected" / "build_manifest.json").read_text())
    except Exception as e:
        print("manifest compare: cannot read manifests:", e); return 1
    fa = {x["body"]: x["volume_cm3"] for x in a["bodies"]}
    fb = {x["body"]: x["volume_cm3"] for x in b["bodies"]}
    ok = fa == fb and a["combined"] == b["combined"]
    print("bodies:", len(fa), "combined:", a["combined"])
    print("manifest compare:", "MATCH" if ok else "MISMATCH")
    fail = fail or not ok
    print()
    print("DEMO RESULT:", "FAIL — see above" if fail else "PASS (all hard checks)")
    return 1 if fail else 0

if __name__ == "__main__":
    sys.exit(main())
