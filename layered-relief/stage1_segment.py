#!/usr/bin/env python3
"""Layered Relief 3MF Generator - STAGE 1 (segmentation). Package copy for committee verification; ART defaults to the bundled sample artwork (samples/artwork.webp), override with RELIEF_ART.
Original: Denver Skyline Coaster build from approved AI concept v4 (David, 2026-10-19).
Raster art -> per-color relief bodies (manifold3d) -> per-body STLs + combined STL.
Tray: outer D105, rim wall to z8.6 (epoxy pour depth), interior relief on a
D98.5 field, floor top z2.6. All bodies grounded (vertical continuity rule).
Run with cadenv python. Part 1: classify + zones + crown check + debug overlay.
"""
import os, sys, json, math
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.environ.get('RELIEF_ART') or os.path.join(HERE, '..', 'samples', 'artwork.webp')
OUT = HERE
os.makedirs(OUT, exist_ok=True)

PALETTE = [
    ("rim_gold",      (232, 176,  90)),
    ("sky_navy",      ( 62,  84, 110)),
    ("ridge_slate",   ( 84, 106, 132)),
    ("ridge_deep",    ( 52,  72,  96)),
    ("snow_white",    (245, 247, 249)),
    ("tower_black",   ( 18,  20,  42)),
    ("capitol_stone", (216, 199, 184)),
    ("river_teal",    ( 22,  84, 106)),
    ("tree_green",    ( 74, 122,  94)),
    ("sun_gold",      (244, 183,  92)),
]
NAMES = [n for n, _ in PALETTE]
COLS = np.array([c for _, c in PALETTE], dtype=np.int32)

img = Image.open(ART).convert('RGB')
W, H = img.size
arr = np.asarray(img).astype(np.int32)
# nearest palette label per pixel (chunked rows to bound memory)
lab = np.zeros((H, W), dtype=np.uint8)
for y0 in range(0, H, 200):
    blk = arr[y0:y0+200]
    d = ((blk[:, :, None, :] - COLS[None, None, :, :]) ** 2).sum(-1)
    lab[y0:y0+200] = d.argmin(-1).astype(np.uint8)
L = {n: (lab == i) for i, n in enumerate(NAMES)}
print('labels:', {n: int(L[n].sum()) for n in NAMES})

# --- fit the art circle from the non-white art region (white page excluded) ---
artmask = ~(arr > 242).all(-1)
colhas = artmask.any(0); rowhas = artmask.any(1)
xmin, xmax = np.argmax(colhas), W - 1 - np.argmax(colhas[::-1])
ymin, ymax = np.argmax(rowhas), H - 1 - np.argmax(rowhas[::-1])
cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
R_out = ((xmax - xmin) + (ymax - ymin)) / 4
print(f'circle: bbox x[{xmin},{xmax}] y[{ymin},{ymax}] center=({cx:.1f},{cy:.1f}) R_out={R_out:.1f}px')

S = 105.0 / (2 * R_out)          # mm per px (tray outer D = 105)
RIM_IN_R = 98.5 / 2 / S          # interior field radius in px
yy, xx = np.mgrid[0:H, 0:W]
R = np.hypot(xx - cx, yy - cy)
U = (xx - cx) / R_out            # -1..1 across art circle
V = (cy - yy) / R_out            # up positive
INSIDE = R <= RIM_IN_R

def zone(mask, vmin=None, vmax=None, umin=None, umax=None):
    m = mask & INSIDE
    if vmin is not None: m &= V >= vmin
    if vmax is not None: m &= V < vmax
    if umin is not None: m &= U >= umin
    if umax is not None: m &= U < umax
    return m

# --- row profile sanity (dominant label per row band) ---
for vprobe in (0.6, 0.3, 0.0, -0.3, -0.45, -0.55, -0.65, -0.8):
    row = int(cy - vprobe * R_out)
    band = lab[max(0, row-4):row+5]
    vals, cnts = np.unique(band, return_counts=True)
    print(f'  v={vprobe:+.2f}:', NAMES[vals[cnts.argmax()]], f'({cnts.max()/band.size:.0%})')

MASKS = {}
MASKS['sky']        = zone(L['sky_navy'])
MASKS['ridge_far']  = zone(L['ridge_slate'])
MASKS['ridge_near'] = zone(L['ridge_deep'])
MASKS['snow']       = zone(L['snow_white'], vmin=-0.05)
MASKS['bridge']     = zone(L['snow_white'], vmin=-0.68, vmax=-0.36)
MASKS['river']      = zone(L['river_teal'])
MASKS['trees']      = zone(L['tree_green'])
MASKS['stone']      = zone(L['capitol_stone'])
MASKS['band']       = zone(L['tower_black'], vmax=-0.60)
MASKS['towers']     = zone(L['tower_black'], vmin=-0.60)
MASKS['letters']    = zone(L['sun_gold'], vmax=-0.60)

# gold split: sun (upper right blob) / dome (blob touching stone top) / accents (rest)
from skimage import measure as skm
gold = zone(L['sun_gold'] | L['rim_gold'], vmin=-0.60)
gold &= ~MASKS['letters']
comp = skm.label(gold)
objs = skm.regionprops(comp)
stone_ys, stone_xs = np.nonzero(MASKS['stone'])
stone_top = stone_ys.min() if len(stone_ys) else 0
sun_m = np.zeros_like(gold); dome_m = np.zeros_like(gold); acc_m = np.zeros_like(gold)
for o in objs:
    if o.area < 40: continue
    minr, minc, maxr, maxc = o.bbox
    cu, cv = (o.centroid[1] - cx) / R_out, (cy - o.centroid[0]) / R_out
    near_stone = abs(maxr - stone_top) < 90 and abs(o.centroid[1] - stone_xs.mean()) < 200
    if cv > 0.15 and cu > 0.15:
        sun_m |= comp == o.label
    elif near_stone:
        dome_m |= comp == o.label
    else:
        acc_m |= comp == o.label
MASKS['sun'], MASKS['gold_accents'] = sun_m, acc_m
print('gold split px: sun', int(sun_m.sum()), 'accents', int(acc_m.sum()))

# --- Capitol rework: stone = largest component only, silhouette filled solid;
#     dome carved geometrically from the rotunda's narrow rows ---
from skimage import measure as _skm
scomp = _skm.label(MASKS['stone'])
cap = np.zeros_like(MASKS['stone'])
for o in _skm.regionprops(scomp):
    cu = (o.centroid[1] - cx) / R_out; cv = (cy - o.centroid[0]) / R_out
    if o.area >= 800 and -0.62 <= cu <= -0.05 and -0.62 <= cv <= 0.05:
        cap |= scomp == o.label
print(f'capitol components kept: {int(cap.sum())} px')
filled = np.zeros_like(cap)
widths = {}
for r in range(cap.shape[0]):
    xs_r = np.nonzero(cap[r])[0]
    if len(xs_r):
        filled[r, xs_r.min():xs_r.max() + 1] = True
        widths[r] = xs_r.max() - xs_r.min()
MASKS['stone'] = (filled & INSIDE)
for other in ('towers', 'snow', 'gold_accents', 'band'):
    MASKS[other] &= ~MASKS['stone']
# Dome = the gold art dome + finial ABOVE the stone drum (its own relief column,
# z-base on the floor like every other feature; the drum stays stone).
gold_all = MASKS['gold_accents'] | MASKS['sun']
dome_zone = gold_all & (U >= -0.58) & (U <= -0.22) & (V >= -0.28) & (V <= 0.08)
dcomp = _skm.label(dome_zone)
dome = np.zeros_like(cap)
best = None
for o in _skm.regionprops(dcomp):
    if best is None or o.area > best.area:
        best = o
if best is not None and best.area >= 300:
    blob = dcomp == best.label
    for r in range(best.bbox[0], best.bbox[2]):
        gx = np.nonzero(blob[r])[0]
        if len(gx):
            dome[r, gx.min() - 3:gx.max() + 4] = True
    print(f'dome: gold blob {int(best.area)} px at centroid x={best.centroid[1]:.0f}, rows {best.bbox[0]}-{best.bbox[2]}')
else:
    print('dome: no gold blob found in zone')
MASKS['dome'] = dome & INSIDE
for other in ('towers', 'snow', 'gold_accents', 'band', 'sun'):
    MASKS[other] &= ~MASKS['dome']
print(f'capitol: dome px {int(MASKS["dome"].sum())}, stone px {int(MASKS["stone"].sum())}')

# --- speckle cleanup: drop tiny components from every body mask ---
for k in list(MASKS):
    if MASKS[k].sum() == 0: continue
    cc = _skm.label(MASKS[k])
    keep = np.zeros_like(MASKS[k])
    for o in _skm.regionprops(cc):
        if o.area >= 50:
            keep |= cc == o.label
    MASKS[k] = keep
print('after cleanup:', {k: int(v.sum()) for k, v in MASKS.items()})

# --- Cash Register crown: find the wide gridded tower, measure crown symmetry ---
black = MASKS['towers'].copy()
bcomp = skm.label(black)
cands = []
for o in skm.regionprops(bcomp):
    minr, minc, maxr, maxc = o.bbox
    wpx, hpx = maxc - minc, maxr - minr
    cu = (o.centroid[1] - cx) / R_out
    if 110 < wpx < 260 and hpx > 380 and 0.0 < cu < 0.40:
        # window density: white pixels inside bbox not part of this blob
        sub_lab = lab[minr:maxr, minc:maxc]
        win = int(((sub_lab == NAMES.index('snow_white'))).sum())
        cands.append((win, o, (minr, minc, maxr, maxc)))
cands.sort(reverse=True, key=lambda t: t[0])
crown_report = {}
if cands:
    _, o, (minr, minc, maxr, maxc) = cands[0]
    blob = bcomp[minr:maxr, minc:maxc] == o.label
    tops = np.array([np.argmax(blob[:, j]) if blob[:, j].any() else -1 for j in range(blob.shape[1])])
    valid = tops >= 0
    mid = blob.shape[1] // 2
    left = tops[:mid][::-1]; right = tops[mid:mid + len(left)]
    both = valid[:mid][::-1] & valid[mid:mid + len(left)]
    asym = float(np.abs(left[both] - right[both]).mean()) if both.any() else 0.0
    crown_report = {'bbox': [int(minr), int(minc), int(maxr), int(maxc)],
                    'width_px': int(maxc - minc), 'mean_asym_px': round(asym, 2)}
    print('Cash Register candidate:', crown_report)
    if asym > 6.0:
        # symmetrize crown: rebuild the top 90 px band of each column from the
        # mirrored-average top profile (clean symmetric arch, like the real roof)
        n = min(len(left), len(right))
        avg = (left[:n] + right[:n]) / 2
        newtops = tops.astype(float).copy()
        newtops[:mid][::-1][:n] = avg
        newtops[mid:mid + n] = avg
        for j in range(blob.shape[1]):
            if tops[j] < 0: continue
            gj = minc + j  # blob-local column -> global image column
            lo = minr + int(min(newtops[j], tops[j]))
            hi = minr + int(tops[j]) + 90
            black[lo:hi, gj] = False
            black[minr + int(newtops[j]):hi, gj] = True
        MASKS['towers'] = black
        crown_report['symmetrized'] = True
        print('  crown symmetrized (asym was %.1f px)' % asym)
    else:
        crown_report['symmetrized'] = False
        print('  crown already symmetric enough - art kept as-is')
else:
    print('Cash Register candidate NOT found - towers kept as-is')

# --- debug overlay ---
dbg = np.zeros((H, W, 3), dtype=np.uint8)
dbg[:] = (24, 24, 32)
BODY_ORDER = ['sky', 'ridge_far', 'ridge_near', 'snow', 'river', 'bridge', 'trees',
              'stone', 'towers', 'band', 'sun', 'dome', 'gold_accents', 'letters']
DBG_COL = {'sky': (62, 84, 110), 'ridge_far': (84, 106, 132), 'ridge_near': (52, 72, 96),
           'snow': (245, 247, 249), 'river': (22, 84, 106), 'bridge': (200, 220, 235),
           'trees': (74, 122, 94), 'stone': (216, 199, 184), 'towers': (18, 20, 42),
           'band': (10, 10, 24), 'sun': (244, 183, 92), 'dome': (255, 140, 0),
           'gold_accents': (255, 200, 60), 'letters': (255, 215, 0)}
for name in BODY_ORDER:
    m = MASKS[name]
    dbg[m] = DBG_COL[name]
Image.fromarray(dbg).save(os.path.join(OUT, 'debug_masks.png'))
json.dump({'circle': {'cx': float(cx), 'cy': float(cy), 'R_out_px': float(R_out), 'mm_per_px': float(S)},
           'crown': crown_report,
           'mask_px': {k: int(v.sum()) for k, v in MASKS.items()}},
          open(os.path.join(OUT, 'stage1.json'), 'w'), indent=1)
np.save(os.path.join(OUT, 'masks.npy'), np.stack([MASKS[k] for k in BODY_ORDER]))
json.dump({'order': BODY_ORDER}, open(os.path.join(OUT, 'mask_order.json'), 'w'))
print('stage1 done:', {k: int(v.sum()) for k, v in MASKS.items()})
