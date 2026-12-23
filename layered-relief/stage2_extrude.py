#!/usr/bin/env python3
"""Layered Relief 3MF Generator - STAGE 2 (extrusion). Package copy for committee verification.
Stage 2: masks -> manifold relief bodies -> per-body STLs + combined + manifest."""
import os, sys, json
import numpy as np
# Package copy: the house save_stl() binary-STL writer is inlined below so
# this stage is self-contained (identical writer: manifold to_mesh -> binary STL).
import struct
def save_stl(m, path):
    mesh = m.to_mesh()
    verts = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3].astype(np.float32)
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    with open(path, 'wb') as f:
        f.write(b'Forge & Filament'.ljust(80, b'\0'))
        f.write(struct.pack('<I', len(tris)))
        for t in tris:
            v0, v1, v2 = verts[t[0]], verts[t[1]], verts[t[2]]
            nrm = np.cross(v1 - v0, v2 - v0)
            ln = np.linalg.norm(nrm)
            nrm = nrm / ln if ln > 0 else np.zeros(3, dtype=np.float32)
            f.write(struct.pack('<12fH', *(nrm.tolist() + v0.tolist() + v1.tolist() + v2.tolist()), 0))
from manifold3d import Manifold, CrossSection
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.ops import unary_union
from skimage import measure as skm

HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(HERE, 'stl')
os.makedirs(OUTD, exist_ok=True)
st1 = json.load(open(os.path.join(HERE, 'stage1.json')))
CX, CY, S = st1['circle']['cx'], st1['circle']['cy'], st1['circle']['mm_per_px']
ORDER = json.load(open(os.path.join(HERE, 'mask_order.json')))['order']
stack = np.load(os.path.join(HERE, 'masks.npy'))
MASKS = {name: stack[i] for i, name in enumerate(ORDER)}

# body -> (z_base, z_top, color hex, display name)
BODIES = [
    ('sky',          2.6, 3.4, '#3E546E'),
    ('ridge_far',    2.6, 4.6, '#546A84'),
    ('ridge_near',   2.6, 5.2, '#344860'),
    ('snow',         2.6, 5.9, '#F5F7F9'),
    ('sun',          2.6, 4.2, '#F4B75C'),
    ('river',        2.6, 3.6, '#16546A'),
    ('bridge',       2.6, 4.1, '#F5F7F9'),
    ('trees',        2.6, 4.4, '#4A7A5E'),
    ('stone',        2.6, 6.4, '#D8C7B8'),
    ('dome',         2.6, 7.8, '#F4B75C'),
    ('towers',       2.6, 7.2, '#12122A'),
    ('band',         2.6, 6.2, '#12122A'),
    ('letters',      2.6, 7.2, '#F4B75C'),
    ('gold_accents', 2.6, 7.0, '#F4B75C'),
]
MIN_AREA_MM2 = 0.6
SIMPLIFY_MM = 0.10

def signed_area(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)

def mask_polys(mask):
    """Binary mask -> list of shapely Polygons in mm (world coords, y up)."""
    contours = skm.find_contours(mask.astype(np.float32), 0.5)
    loops = []
    for c in contours:
        if len(c) < 4:
            continue
        xy = np.stack([(c[:, 1] - CX) * S, (CY - c[:, 0]) * S], axis=1)
        p = Polygon(xy)
        if not p.is_valid:
            p = p.buffer(0)
        if p.area >= MIN_AREA_MM2:
            loops.append(p)
    if not loops:
        return []
    # nesting depth per loop via centroid containment
    cents = [p.representative_point() for p in loops]
    areas = [p.area for p in loops]
    order = np.argsort(areas)[::-1]  # largest first
    depth = [0] * len(loops)
    parent = [-1] * len(loops)
    for rank, i in enumerate(order):
        for j in order[:rank]:
            if loops[j].contains(cents[i]):
                depth[i] = depth[j] + 1
                parent[i] = j
                break
    polys = []
    holes_of = {}
    for i, p in enumerate(loops):
        if depth[i] % 2 == 1:
            holes_of.setdefault(parent[i], []).append(list(p.exterior.coords))
    for i, p in enumerate(loops):
        if depth[i] % 2 == 0:
            polys.append(Polygon(list(p.exterior.coords), holes=holes_of.get(i, [])))
    u = unary_union(polys)
    if isinstance(u, Polygon):
        u = [u] if u.area > 0 else []
    elif isinstance(u, MultiPolygon):
        u = list(u.geoms)
    else:
        u = [g for g in getattr(u, 'geoms', []) if isinstance(g, Polygon)]
    out = []
    for p in u:
        p = p.simplify(SIMPLIFY_MM, preserve_topology=True)
        if p.area >= MIN_AREA_MM2:
            out.append(p)
    return out

def polys_to_manifold(polys, z0, z1):
    loops = []
    for p in polys:
        ext = np.asarray(p.exterior.coords)
        if signed_area(ext) < 0:
            ext = ext[::-1]
        loops.append([tuple(v) for v in ext])
        for ring in p.interiors:
            h = np.asarray(ring.coords)
            if signed_area(h) > 0:
                h = h[::-1]
            loops.append([tuple(v) for v in h])
    if not loops:
        return None
    cs = CrossSection(loops)
    if cs.area() <= 0:
        return None
    m = Manifold.extrude(cs, z1 - z0)
    if z0:
        m = m.translate([0, 0, z0])
    return m

def circle_pts(r, n=160):
    return [(r * np.cos(t), r * np.sin(t)) for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]

manifest = []
solids = {}

# base tray (navy): D105 disc 0..2.0 + interior floor D98.5 2.0..2.6
base1 = polys_to_manifold([Polygon(circle_pts(52.5))], 0.0, 2.0)
base2 = polys_to_manifold([Polygon(circle_pts(49.25))], 2.0, 2.6)
assert base1 is not None and base1.volume() > 0, 'base1 empty'
assert base2 is not None and base2.volume() > 0, 'base2 empty'
base = base1 + base2
assert base.volume() > 0, 'base union empty'
solids['base_tray'] = base
manifest.append({'body': 'base_tray', 'color': '#2C3E55', 'z_top': 2.6,
                 'volume_cm3': round(base.volume() / 1000, 2)})

# rim (gold): ring outer D105 inner D98.5, 2.0..8.6
rim_poly = Polygon(circle_pts(52.5), holes=[circle_pts(49.25)])
rim = polys_to_manifold([rim_poly], 2.0, 8.6)
assert rim is not None and rim.volume() > 0, 'rim empty'
solids['rim'] = rim
manifest.append({'body': 'rim', 'color': '#F4B75C', 'z_top': 8.6,
                 'volume_cm3': round(rim.volume() / 1000, 2)})

for name, z0, z1, col in BODIES:
    polys = mask_polys(MASKS[name])
    m = polys_to_manifold(polys, z0, z1)
    if m is None or m.volume() <= 0:
        print(f'!! {name}: EMPTY - skipped')
        manifest.append({'body': name, 'color': col, 'z_top': z1, 'volume_cm3': 0, 'EMPTY': True})
        continue
    solids[name] = m
    manifest.append({'body': name, 'color': col, 'z_top': z1,
                     'volume_cm3': round(m.volume() / 1000, 2)})
    print(f'{name}: polys={len(polys)} vol={m.volume()/1000:.2f} cm3 top z={z1}')

combined = None
for name, m in solids.items():
    save_stl(m, os.path.join(OUTD, f'coaster_{name}.stl'))
    combined = m if combined is None else combined + m
assert combined is not None and combined.volume() > 0
save_stl(combined, os.path.join(OUTD, 'coaster_v4_combined.stl'))
bb = combined.bounding_box()
print(f'COMBINED: vol={combined.volume()/1000:.1f} cm3 bbox=({bb[3]-bb[0]:.1f} x {bb[4]-bb[1]:.1f} x {bb[5]-bb[2]:.1f}) zmin={bb[2]:.2f}')
json.dump({'bodies': manifest,
           'combined': {'volume_cm3': round(combined.volume() / 1000, 1),
                        'bbox_mm': [round(bb[3]-bb[0], 1), round(bb[4]-bb[1], 1), round(bb[5]-bb[2], 1)],
                        'zmin': round(bb[2], 2)}},
          open(os.path.join(HERE, 'build_manifest.json'), 'w'), indent=1)
print('saved to', OUTD)
