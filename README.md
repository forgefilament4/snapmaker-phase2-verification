# Verification package — Layered Relief 3MF Generator + SliceGate

Prepared for the Snapmaker Innovation Fund Phase 2 committee, 2026-11-03, in
response to the committee's request for "a working demo, an installer (.exe),
or another reproducible way for the committee to run and verify the tools."

This package is the third option: the actual source of both tools, the exact
sample input used for the submitted demo build, a one-command runner, and the
expected output — captured from a fresh re-run on our machine the same day.
No installers and no prebuilt binaries: everything here runs from source so
the committee can read exactly what it executes.

A note on URLs, since the committee flagged it: both entries listed
forgefilament.com because that is the only public site we have — it is our
print-service storefront, not a home for the tools. The tools lived as
internal shop tooling (both entries say so, and both were submitted as
closed source with public packaging as the proposed Phase 2 work). This
package is the tools themselves; a public repository copy is being prepared
alongside it so the link in our forum reply points at the code, not the shop.

## Run it (one command)

Requirements: Python 3.10+ (verified on 3.12), then:

```
pip install -r requirements.txt
bash run_demo.sh
```

`run_demo.sh` runs four stages and prints PASS/FAIL per stage, exiting
non-zero if any hard check fails:

- **Stage A** — SliceGate's mesh gate over five known fixtures (clean cube,
  open shell, inverted cube, partially inverted cube, vertically gapped
  pair). Every fixture must receive its correct verdict.
- **Stage B** — the Layered Relief pipeline end-to-end on the bundled
  artwork (`samples/artwork.webp`, the Denver Skyline Coaster v4 art):
  segmentation into per-color masks, then manifold extrusion into 16
  per-body STLs plus a combined mesh and a build manifest.
- **Stage C** — the mesh gate re-run on every generated body (all 16 must
  PASS), plus a report on the combined file (see Limitations).
- **Stage D** — the fresh manifest compared against
  `samples/expected/build_manifest.json`: every body volume and the
  combined totals must match exactly.

`run_demo.bat` mirrors the same stages on Windows. It was **not** executed
on Windows in our shop (we develop on Linux) — `run_demo.sh` is the verified
path; the .bat runs the identical stages if you prefer it.

Expected output from our verified run (2026-11-03) is recorded in
`samples/expected/EXPECTED-RESULTS.md`, including the full SliceGate and
slice-layer results quoted below.

## What each tool does

### SliceGate (`slicegate/`) — preflight printability checker

Two layers, run before any print or deliverable ships in our shop:

1. **Mesh gate** (`mesh_gate.py`, our own code; needs only `trimesh` +
   `numpy`): per connected component, computed from the raw face array —
   boundary or odd-multiplicity edges (true holes, non-manifold junctions),
   winding imbalance (inverted/corrupted geometry), and raw signed
   volume ≤ 0. It also counts coincident-duplicate residue on every verdict
   and prints its own blind spots (thin walls, floating components,
   vertical gaps, color identity) instead of hiding them.
   Standalone use: `python3 slicegate/mesh_gate.py <file.stl>`
2. **Slice layer** (`slice_gate.sh`): a headless Bambu Studio run that
   surfaces the slicer's own fatals — vertical-gap empty layers
   (exit code 156) and parts outside the build volume (exit code 206) —
   and returns time/filament estimates. Requires a local Bambu Studio
   install; set `BAMBU_ROOT` to the folder containing `bin/bambu-studio`
   and `resources/profiles`. Profiles bundled with Bambu Studio are
   P2S-specific, matching our production machine.
   Our results today: the good cube slices (21 min 37 s, 3.6 g PETG);
   the gapped fixture dies with `SLICE FAILED (rc=156)`, the exact class
   this layer exists to catch. Note the class boundary the fixtures pin:
   the gapped pair PASSES the mesh gate (its geometry is valid) and is
   killed by the slice layer — each layer catches what the other cannot.

### Layered Relief 3MF Generator (`layered-relief/`) — artwork to multi-body relief

- **Stage 1** (`stage1_segment.py`): classifies the artwork against a
  10-color palette and builds per-body raster masks with zone rules
  (capitol dome/stone separation, a symmetry check on the Cash Register
  tower crown, speckle cleanup). Writes `stage1.json` + `masks.npy`.
- **Stage 2** (`stage2_extrude.py`): traces each mask to polygons
  (shapely), extrudes each body to its own z-top with a manifold kernel
  (manifold3d), and writes per-body STLs, a combined STL, and
  `build_manifest.json`. The bundled run reproduces the submitted build
  exactly: 16 bodies, 105.0 × 105.0 × 8.6 mm, 48.7 cm³, z-min 0.0 mm.
- **Stage 3 (as submitted)** — assembling the bodies into the multi-color
  3MF with per-part extruder assignments was done in Bambu Studio for the
  submitted demo (the project file is shared in the forum topic). The
  Phase 2 proposal is precisely to extend the exporter so this step is
  emitted programmatically, including U1 project format.

## Known limitations — stated plainly

- **SliceGate's full shop regression suite does not exit 0 today.** Its
  five synthetic fixtures all receive correct verdicts and are the demo
  above. The full suite also pins exact residue counts on three real
  production meshes; all three still PASS the gate, but the pinned counts
  are stale (e.g. one file now measures 0 doubled edges against a pinned
  11 after a re-export), so the suite exits 1 on expectation strings, not
  on verdicts. This is the state disclosed in the entry; we ship the demo
  scoped to the fixtures rather than round the suite up to a pass.
- **The merged single-file export of the coaster bodies shows 15
  unbalanced-winding edges** where bodies touch (reproduced in Stage C).
  The 16 bodies each pass individually — which is why the gate runs per
  body, the way the parts are actually printed. Disclosed in the entry.
- **No U1 on-hardware validation yet.** Both tools were developed and are
  in daily use on a Bambu P2S workflow. We do not own a U1; validating the
  exported projects on U1 hardware is the open milestone the fund would
  close first, exactly as stated in both entries.
- `run_demo.bat` is provided but untested on Windows (see above).

## Layout

```
run_demo.sh / run_demo.bat   one-command demo
demo_check.py                stages C+D (used by the .bat)
requirements.txt             Python dependencies
slicegate/                   mesh_gate.py, demo_regression.py, slice_gate.sh,
                             flatten_profiles.py, fixtures/ (5 STL controls)
layered-relief/              stage1_segment.py, stage2_extrude.py
samples/artwork.webp         the submitted build's source artwork
samples/expected/            build_manifest.json + EXPECTED-RESULTS.md
```

## License / status

Shared with the Snapmaker Innovation Fund Phase 2 committee for evaluation
and verification. Both projects were submitted as closed source; public
release is part of the proposed Phase 2 work. Please do not redistribute
outside the review process for now.

— David Erickson, Forge & Filament, Denver, CO
