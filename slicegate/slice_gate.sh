#!/bin/bash
# slice.sh — headless Bambu Studio slicing for quote estimates (Bambu Lab P2S, 0.4 nozzle)
# Usage: slice.sh model.stl [--layer-height 0.2] [--infill 15] [--material PLA|PETG|ASA] [--out outdir]
# Prints: estimated print time and filament grams.
# HONEST-GATES NOTE (2026-10-25): a successful run certifies SLICEABILITY +
# ESTIMATES ONLY — plus the Bambu fatals it does catch (vertical-gap empty
# layers rc=156; outside build volume rc=206). It does NOT certify geometry:
# Bambu silently repairs open/non-manifold meshes (control proof: an open
# box sliced with identical time/grams to the closed cube). Geometry
# verification is ~/workspace/tools/meshgate/mesh_gate.py's job — run it
# before citing any slice result as a geometry PASS.
set -u
BS_ROOT="${BAMBU_ROOT:-$HOME/workspace/tools/bambustudio/squashfs-root}"  # package copy: point BAMBU_ROOT at your Bambu Studio install root (the folder containing bin/bambu-studio and resources/profiles)
PROFILES="$BS_ROOT/resources/profiles/BBL"
WORK="$(cd "$(dirname "$0")" && pwd)"

STL="${1:?usage: slice.sh model.stl [--layer-height H] [--infill PCT] [--material PLA|PETG|ASA] [--out DIR]}"
shift
LAYER=0.20; INFILL=15; MATERIAL=PLA; OUTDIR="$WORK/out"
while [ $# -gt 0 ]; do
  case "$1" in
    --layer-height) LAYER="$2"; shift 2;;
    --infill) INFILL="$2"; shift 2;;
    --material) MATERIAL="$(echo "$2" | tr 'a-z' 'A-Z')"; shift 2;;
    --out) OUTDIR="$2"; shift 2;;
    *) echo "unknown arg: $1" >&2; exit 1;;
  esac
done

case "$MATERIAL" in
  PLA)  FIL="Bambu PLA Basic @BBL P2S.json";;
  PETG) FIL="Bambu PETG Basic @BBL P2S 0.4 nozzle.json";;
  ASA)  FIL="Bambu ASA @BBL P2S 0.4 nozzle.json";;
  *) echo "material must be PLA, PETG or ASA" >&2; exit 1;;
esac

# process profile by layer height (P2S 0.4 nozzle family)
case "$LAYER" in
  0.08) PROC="0.08mm High Quality @BBL P2S.json"; LAYER=0.08;;
  0.12) PROC="0.12mm High Quality @BBL P2S.json"; LAYER=0.12;;
  0.16) PROC="0.16mm Standard @BBL P2S.json"; LAYER=0.16;;
  0.2|0.20) PROC="0.20mm Standard @BBL P2S.json"; LAYER=0.20;;
  0.24) PROC="0.24mm Draft @BBL P2S.json"; LAYER=0.24;;
  0.28) PROC="0.28mm Extra Draft @BBL P2S.json"; LAYER=0.28;;
  *) echo "unsupported layer height: $LAYER (use 0.08/0.12/0.16/0.20/0.24/0.28)" >&2; exit 1;;
esac

mkdir -p "$OUTDIR"
JOB="$(mktemp -d)"
FLAT="$WORK/flatten_profiles.py"
# flatten the inherits chains: the CLI does not reliably resolve them from files
# (e.g. bed resolved as 200x200 instead of 256x256)
python3 "$FLAT" "$PROFILES/machine" "$PROFILES/machine/Bambu Lab P2S 0.4 nozzle.json" "$JOB/machine.json" 2>/dev/null
python3 "$FLAT" "$PROFILES/process" "$PROFILES/process/$PROC" "$JOB/process.json" 2>/dev/null
python3 "$FLAT" "$PROFILES/filament" "$PROFILES/filament/$FIL" "$JOB/filament.json" 2>/dev/null
# force infill % (CLI --key=value overrides are not supported by this build)
python3 - "$JOB/process.json" "$INFILL" <<'EOF'
import json, sys
p, infill = sys.argv[1], sys.argv[2]
d = json.load(open(p))
d["sparse_infill_density"] = f"{infill}%"
if int(infill) >= 100:
    # only solid-type patterns are valid at 100% density (empirically: concentric)
    d["sparse_infill_pattern"] = "concentric"
json.dump(d, open(p, "w"), indent=4)
EOF
# default plate: the flattened P2S machine profile lacks default_bed_type, so the
# CLI falls back to "Cool Plate", which PETG/ASA don't support. Patch the
# filament to allow the Cool Plate slot using textured-plate temps (bed temp
# does not affect time/filament estimates; these 3mfs are for quoting only).
python3 - "$JOB/filament.json" <<'EOF'
import json, sys
p = sys.argv[1]
d = json.load(open(p))
if d.get("cool_plate_temp") in (["0"], ["0.0"], "0"):
    d["cool_plate_temp"] = d.get("textured_plate_temp", ["70"])
    d["cool_plate_temp_initial_layer"] = d.get("textured_plate_temp_initial_layer", ["70"])
json.dump(d, open(p, "w"), indent=4)
EOF

export LD_LIBRARY_PATH="$BS_ROOT/bin" LC_ALL=C XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/bs-runtime}"
mkdir -p "$XDG_RUNTIME_DIR"
"$BS_ROOT/bin/bambu-studio" \
  --arrange 1 \
  --load-settings "$JOB/machine.json;$JOB/process.json" \
  --load-filaments "$JOB/filament.json" \
  --slice 0 --debug 4 \
  --export-3mf "$JOB/result.3mf" \
  "$STL" >"$JOB/slice.log" 2>&1
RC=$?
if [ $RC -ne 0 ] || [ ! -f "$JOB/result.3mf" ]; then
  echo "SLICE FAILED (rc=$RC). Log tail:" >&2
  tail -20 "$JOB/slice.log" >&2
  exit 1
fi

# extract gcode from the 3mf and read the estimate comments
unzip -o -q "$JOB/result.3mf" -d "$JOB/mf"
GCODE="$(find "$JOB/mf" -iname "*.gcode" | head -1)"
if [ -z "$GCODE" ]; then echo "no gcode in 3mf" >&2; exit 1; fi
TIME="$(grep -m1 "model printing time" "$GCODE" | sed -E 's/.*model printing time: ([^;]+);.*/\1/')"
VOL_MM3="$(grep -m1 "total filament volume" "$GCODE" | sed -E 's/.*: ([0-9.]+).*/\1/')"
# note: Bambu labels the volume cm^3 but it is actually mm^3
case "$MATERIAL" in
  PLA) DENSITY=1.24;; PETG) DENSITY=1.27;; ASA) DENSITY=1.07;;
esac
GRAMS="$(python3 -c "print(round(float('$VOL_MM3')/1000*float('$DENSITY'), 1))")"
ACT_INFILL="$(grep -m1 "^; sparse_infill_density" "$GCODE" | sed 's/.*= //')"
echo "file: $(basename "$STL")"
echo "printer: Bambu Lab P2S (0.4mm nozzle)  material: $MATERIAL  layer: ${LAYER}mm  infill: $ACT_INFILL"
echo "estimated print time: $TIME"
echo "filament used: $GRAMS g"
cp "$JOB/result.3mf" "$OUTDIR/$(basename "$STL" .stl)-${MATERIAL}-${LAYER}mm-${INFILL}pct.3mf"
rm -rf "$JOB"
