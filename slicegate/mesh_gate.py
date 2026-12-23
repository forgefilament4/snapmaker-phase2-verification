#!/usr/bin/env python3
"""mesh_gate.py — standing pre-slice geometry gate (Honest Gates Program, 2026-10-25).

WHY THIS EXISTS: before tonight the design pipeline had NO shared mesh
checker — watertight/manifold/volume verification was re-improvised inside
each build script by its producer, and the color pipeline's G7 check judged
cap health on trimesh mass-volume, which masked inverted geometry
(Headphones shipped with caps at -463.63 mm^3 raw signed volume under a
claimed PASS). This gate is the single shared instrument for the mesh class.

WHAT IT CERTIFIES (per STL, per connected component) — HARD FAILS:
  - boundary edges (an edge used by exactly 1 face) or odd edge
    multiplicity (3, 5, ...) — true holes / non-manifold junctions
  - winding imbalance: an edge whose traversals do not pair into opposed
    directions (the G7-era corruption signature)
  - RAW SIGNED volume <= 0 — the signed tetra-sum as stored, never abs(),
    never mass-properties volume. Inverted geometry reads negative.

WHAT IT REPORTS BUT DOES NOT FAIL — RESIDUE:
  Coincident duplicate geometry (duplicate faces; edges used 4x, 6x, ...
  in balanced opposed pairs) makes an edge count >2 without breaking the
  surface: it slices identically and trimesh calls such meshes watertight.
  It is still a real hygiene defect (double walls; z-fighting in renderers;
  inside 3MF caps the same signature accompanied the winding corruption),
  so this gate COUNTS it on every verdict — duplicate face groups and
  doubled edges, printed, never hidden — but does not fail on it. Measured
  2026-10-25: a clean CAD part carries 11 doubled edges; repaired AI
  meshes carry 0.5-1% of edges doubled. Whether a residue ceiling becomes
  a hard fail is a QA policy call, not this instrument's to invent.

IMPLEMENTATION NOTES (traps, kept as warnings):
  - trimesh's split() REBUILDS submeshes and can hand back MORE faces than
    the source (an open 10-face shell came back "watertight" with 12) —
    properties read off split() output can certify geometry that is not in
    the file. This gate never uses split(); everything is computed from
    the loaded face array.
  - STL stores per-face vertices: load with process=True or no two faces
    share a vertex and every face reads as its own component.

WHAT IT CANNOT SEE (blind spots — printed on every verdict):
  - thin walls / structural adequacy (section-plane caster + physical
    pull tests own that class)
  - floating or misplaced components (a watertight puck floating above a
    body passes this gate; placement is the finalize/caster class)
  - vertical gaps between bodies as a printability defect (slice gate's
    class — Bambu CLI fatals)
  - color/label identity (color_gate.py v2 owns that class)
  - whether the geometry matches the design intent at all

Usage: mesh_gate.py <file.stl> [--min-volume MM3]
Exit 0 = PASS (residue, if any, printed), 1 = FAIL, 2 = input error.
"""
import sys
import numpy as np
import trimesh


def analyse(faces, vertices):
    """Per-component analysis from raw faces. Returns list of dicts with:
    faces, boundary_or_odd_edges, winding_bad_edges, residue_edges,
    duplicate_face_groups, signed_volume."""
    n = len(faces)
    # K is the radix for packing vertex-index pairs/triples into single
    # integer keys, so it MUST exceed every vertex INDEX in `faces`.
    # Bug fixed 2026-10-27 (Desk 14): this was int(vertices.max()) + 2 —
    # the max vertex COORDINATE. On any part whose indices run past its
    # largest coordinate (i.e. almost every real mesh), distinct edges
    # collided under the key and merged into phantom x4/x6 counts,
    # fabricating "doubled edge" residue on clean meshes (proven on the
    # E36 glovebox latch lever: 48 phantom doubled edges, true residue 0).
    K = int(faces.max()) + 2
    edges = np.empty((3 * n, 2), dtype=np.int64)
    edges[0::3] = faces[:, [0, 1]]
    edges[1::3] = faces[:, [1, 2]]
    edges[2::3] = faces[:, [2, 0]]
    face_of_edge = np.repeat(np.arange(n), 3)
    und = np.sort(edges, axis=1)
    ukey = und[:, 0] * K + und[:, 1]
    fwd = (edges[:, 0] * K + edges[:, 1]) == ukey  # traversed low->high?
    uniq, inv, counts = np.unique(ukey, return_inverse=True,
                                  return_counts=True)
    na = np.bincount(inv, weights=fwd.astype(np.float64),
                     minlength=len(uniq))
    nb = counts - na
    edge_odd = (counts % 2) == 1
    edge_wind_bad = na != nb
    edge_residue = (~edge_odd) & (~edge_wind_bad) & (counts > 2)
    # components via union-find over faces sharing an undirected edge
    parent = np.arange(n)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    order = np.argsort(inv, kind="stable")
    sorted_inv = inv[order]
    starts = np.flatnonzero(np.r_[True, sorted_inv[1:] != sorted_inv[:-1]])
    ends = np.r_[starts[1:], len(order)]
    for s, e in zip(starts, ends):
        grp = face_of_edge[order[s:e]]
        r0 = find(grp[0])
        for other in grp[1:]:
            ro = find(other)
            if ro != r0:
                parent[ro] = r0
    roots = np.array([find(i) for i in range(n)])
    # attribute each unique edge to its component only AFTER all unions —
    # a root captured mid-union goes stale and silently zeroes the counts
    edge_root = roots[face_of_edge[order[starts]]]
    # duplicate faces (identical vertex triples, any order)
    sf = np.sort(faces, axis=1)
    fkey = sf[:, 0] * K * K + sf[:, 1] * K + sf[:, 2]
    _, f_inv, f_counts = np.unique(fkey, return_inverse=True,
                                    return_counts=True)
    dup_group_of_face = np.where(f_counts[f_inv] > 1, f_inv, -1)
    # signed volume per face
    a = vertices[faces[:, 0]]
    b = vertices[faces[:, 1]]
    c = vertices[faces[:, 2]]
    face_vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    out = []
    for root in np.unique(roots):
        m = roots == root
        em = edge_root == root
        out.append({
            "faces": int(m.sum()),
            "boundary_or_odd_edges": int(edge_odd[em].sum()),
            "winding_bad_edges": int(edge_wind_bad[em].sum()),
            "residue_edges": int(edge_residue[em].sum()),
            "duplicate_face_groups": int(
                len(np.unique(dup_group_of_face[m][dup_group_of_face[m] >= 0]))),
            "signed_volume": float(face_vol[m].sum()),
        })
    return out


def main():
    argv = sys.argv[1:]
    min_vol = 0.0
    if "--min-volume" in argv:
        i = argv.index("--min-volume")
        min_vol = float(argv[i + 1])
        del argv[i:i + 2]
    if len(argv) != 1:
        print("usage: mesh_gate.py <file.stl> [--min-volume MM3]")
        return 2
    path = argv[0]
    try:
        mesh = trimesh.load(path, process=True)
    except Exception as e:
        print(f"INPUT ERROR: cannot load {path}: {e}")
        return 2
    parts = list(mesh.geometry.values()) if isinstance(
        mesh, trimesh.Scene) else [mesh]

    print(f"mesh_gate: {path}")
    failures = []
    idx = 0
    total_residue = 0
    total_dup = 0
    for part in parts:
        for comp in analyse(np.asarray(part.faces),
                            np.asarray(part.vertices)):
            hard = (comp["boundary_or_odd_edges"] == 0
                    and comp["winding_bad_edges"] == 0
                    and comp["signed_volume"] > min_vol)
            print(f"  [{idx}] faces={comp['faces']} "
                  f"boundary/odd_edges={comp['boundary_or_odd_edges']} "
                  f"winding_bad_edges={comp['winding_bad_edges']} "
                  f"signed_volume={comp['signed_volume']:.2f} mm^3 "
                  f"-> {'OK' if hard else 'FAIL'}")
            if comp["boundary_or_odd_edges"]:
                failures.append(
                    f"component {idx}: {comp['boundary_or_odd_edges']} "
                    f"boundary/odd-multiplicity edges (holes or junctions)")
            if comp["winding_bad_edges"]:
                failures.append(
                    f"component {idx}: {comp['winding_bad_edges']} edges "
                    f"with unbalanced winding (traversals do not pair "
                    f"into opposed directions)")
            if comp["signed_volume"] <= min_vol:
                failures.append(
                    f"component {idx}: signed volume "
                    f"{comp['signed_volume']:.2f} <= {min_vol}")
            total_residue += comp["residue_edges"]
            total_dup += comp["duplicate_face_groups"]
            idx += 1
    print(f"components: {idx}")
    print(f"RESIDUE: {total_residue} doubled edges (balanced, >2 uses), "
          f"{total_dup} duplicate face groups — coincident duplicate "
          f"geometry; reported, not failed (see header)")
    print("blind spots: thin walls, floating/misplaced components, vertical "
          "gaps, color/label identity, design intent — other gates own these")
    if failures:
        print("VERDICT: FAIL — " + "; ".join(failures))
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
