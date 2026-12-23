#!/usr/bin/env python3
"""Flatten a Bambu Studio preset's `inherits` chain into a single full config JSON.

Bambu's CLI (--load-settings/--load-filaments) does not reliably resolve the
`inherits` chain for presets loaded from files (e.g. the bed came out 200x200
instead of 256x256). This merges the whole chain base->child so every key is
explicit. Usage: flatten_profiles.py <bundle_dir> <preset.json> <out.json>
"""
import json, os, sys

def flatten(bundle_dir, start_path):
    chain, seen, cur = [], set(), start_path
    while cur:
        with open(cur) as f:
            d = json.load(f)
        chain.append(d)
        inh = d.get("inherits")
        if not inh or inh in seen:
            break
        seen.add(inh)
        nxt = os.path.join(bundle_dir, inh + ".json")
        if not os.path.exists(nxt):
            # some inherits point at template files; stop rather than fail
            break
        cur = nxt
    merged = {}
    for d in reversed(chain):  # base first, child wins
        merged.update(d)
    merged.pop("inherits", None)
    return merged, [d.get("name", "?") for d in reversed(chain)]

if __name__ == "__main__":
    bundle_dir, start_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    merged, chain = flatten(bundle_dir, start_path)
    with open(out_path, "w") as f:
        json.dump(merged, f, indent=4)
    print(f"flattened {len(chain)} presets: {' <- '.join(chain)}", file=sys.stderr)
