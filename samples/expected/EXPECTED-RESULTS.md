# Expected results — captured from the author's verified re-run, 2026-11-03

All runs below were executed fresh on the author's machine (Linux, Python
3.12) on 2026-11-03, after the committee's request arrived, from the same
code shipped in this package.

## SliceGate — mesh gate fixture demo

Command: `python3 slicegate/demo_regression.py` → exit 0

```
good-cube              expect_rc=0 rc=0 met=True  VERDICT: PASS
gap-is-slice-class     expect_rc=0 rc=0 met=True  VERDICT: PASS
bad-inverted           expect_rc=1 rc=1 met=True  VERDICT: FAIL — component 0: signed volume -8000.00 <= 0.0
bad-partial-invert     expect_rc=1 rc=1 met=True  VERDICT: FAIL — component 0: 4 edges with unbalanced winding
bad-open               expect_rc=1 rc=1 met=True  VERDICT: FAIL — component 0: 4 boundary/odd-multiplicity edges
DEMO REGRESSION: ALL EXPECTATIONS MET
```

## SliceGate — full shop regression suite (honest state)

The shop's full suite adds three real production meshes with pinned
residue counts. Re-run 2026-11-03: all five synthetic fixtures correct;
the three real meshes still PASS the gate, but their pinned residue
strings no longer match the measured counts (e.g. the W5 rail segment
now measures 0 doubled edges against a pinned 11 — the file was
re-exported after the pin was written), so the full suite exits 1.
The gate's verdicts are right; three expectation strings are stale.
This is the same state disclosed in the forum entry ("the suite reports
that openly instead of rounding it up to a pass"). The demo above is
scoped to the self-contained fixtures for this reason.

## SliceGate — slice layer (Bambu Studio CLI, P2S profiles)

- `slice_gate.sh fixtures/good-cube.stl --material PETG` → exit 0:
  "estimated print time: 21m 37s / filament used: 3.6 g"
- `slice_gate.sh fixtures/bad-gap.stl --material PETG` →
  "SLICE FAILED (rc=156)" — Bambu Studio's vertical-gap fatal
  ("Object can't be printed for empty layer"), the exact failure class
  SliceGate's second layer exists to surface before a print starts.

## Layered Relief — pipeline re-run on the bundled artwork

Commands: `python3 stage1_segment.py` (exit 0), `python3 stage2_extrude.py`
(exit 0). Fresh output compared against the build submitted with the entry:

- 16 bodies; every per-body volume identical to the submitted manifest
  (zero differences). Combined: 48.7 cm³, bbox 105.0 × 105.0 × 8.6 mm,
  z-min 0.00 mm. Reference manifest: `build_manifest.json` beside this file.
- Mesh gate on the 16 generated bodies: 16/16 VERDICT: PASS.
- Mesh gate on the merged single-file export: FAIL — exactly 15 edges
  with unbalanced winding where bodies touch, the wrinkle disclosed in
  the entry. The gate is run per body, the way the parts are printed.
