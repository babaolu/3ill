#!/usr/bin/env python3
"""Placement guidance v1: next-best-view hint from registered frustums.

Usage:  python3 pipeline/guide.py --session DIR

Reads cover.json camera positions and suggests where the next photo should
come from. Two gaps are computed over center->camera directions:

* gap_walk: best over data-driven candidates only (antipodes + pair
  bisectors of existing views) — the "walk around the subject" hint.
  Pure-sphere NBV would point at the sky whenever the ring is decent,
  which is truthful but rarely the action the user wants first.
* gap_3d: best over a 256-point Fibonacci sphere — the true 3D hole,
  often overhead once the ring closes.

Suggestion rule: follow gap_walk, unless the in-plane ring is decent
(gap_walk < 45) while a much bigger 3D hole exists (gap_3d - gap_walk > 30)
— then suggest the 3D view (kind "side", e.g. overhead). Verdict bands on
gap_walk: <=15 "well covered", <45 "good", else "sparse".

Writes session/guide.json and prints the one-line hint. Stdlib only.
v1 limits: needs cover.json (registered poses); live pings carry no
positions yet, so guidance follows reconstruction, not the live stream.
"""
import argparse
import json
import math
import os

N_SPHERE = 256
WELL_DEG = 15.0
GOOD_DEG = 45.0
SIDE_MARGIN = 30.0
MAX_PAIR_DIRS = 120  # subsample pair candidates beyond this many views


def norm(v):
    return math.sqrt(sum(c * c for c in v))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def fib_sphere(n):
    pts = []
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        y = 1 - (i / (n - 1)) * 2
        r = math.sqrt(max(0.0, 1 - y * y))
        t = golden * i
        pts.append((r * math.cos(t), y, r * math.sin(t)))
    return pts


def min_angle_deg(cand, dirs):
    mdot = max(dot(cand, d) for d in dirs)
    mdot = min(1.0, max(-1.0, mdot))
    return math.degrees(math.acos(mdot))


def best_over(cands, dirs):
    best, best_gap = None, -1.0
    for c in cands:
        g = min_angle_deg(c, dirs)
        if g > best_gap:
            best, best_gap = c, g
    return best, best_gap


def suggest(cameras):
    """cameras: [{name, pos:[x,y,z]}] -> hint dict, or None if <2 viewpoints."""
    named = [(c.get("name", "?"), c.get("pos")) for c in cameras]
    named = [(n, p) for n, p in named
             if isinstance(p, (list, tuple)) and len(p) == 3
             and all(isinstance(v, (int, float)) for v in p)]
    if len(named) < 2:
        return None
    cx = sum(p[0] for _, p in named) / len(named)
    cy = sum(p[1] for _, p in named) / len(named)
    cz = sum(p[2] for _, p in named) / len(named)
    dirs = []
    for name, p in named:
        v = (p[0] - cx, p[1] - cy, p[2] - cz)
        n = norm(v)
        if n > 1e-9:
            dirs.append((name, tuple(c / n for c in v)))
    if len(dirs) < 2:  # burst from one spot: no baseline, no hint
        return None
    vecs = [d for _, d in dirs]

    # Walk candidates: antipodes + pair bisectors (subsampled when huge).
    pvecs = vecs
    if len(pvecs) > MAX_PAIR_DIRS:
        pvecs = vecs[::len(vecs) // MAX_PAIR_DIRS + 1]
    walk_cands = [tuple(-c for c in d) for d in pvecs]
    for i in range(len(pvecs)):
        for j in range(i + 1, len(pvecs)):
            b = tuple(a + c for a, c in zip(pvecs[i], pvecs[j]))
            n = norm(b)
            if n > 1e-9:
                walk_cands.append(tuple(c / n for c in b))
                walk_cands.append(tuple(-c / n for c in b))
    walk_best, walk_gap = best_over(walk_cands, vecs)
    side_best, side_gap = best_over(fib_sphere(N_SPHERE), vecs)

    if walk_gap >= GOOD_DEG or side_gap - walk_gap <= SIDE_MARGIN:
        kind, direction, gap = "walk", walk_best, walk_gap
    else:
        kind, direction, gap = "side", side_best, side_gap
    nearest = sorted((dot(direction, d), n) for n, d in dirs)[-2:]
    nearest = [n for _, n in reversed(nearest)]
    verdict = ("well covered" if walk_gap <= WELL_DEG
               else "good" if walk_gap < GOOD_DEG else "sparse")
    return {"center": [cx, cy, cz], "dir": list(direction),
            "gap_deg": round(gap, 1),
            "gap_walk_deg": round(walk_gap, 1),
            "gap_3d_deg": round(side_gap, 1),
            "kind": kind, "nearest": nearest, "verdict": verdict,
            "n_cameras": len(dirs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    args = ap.parse_args()
    cpath = os.path.join(args.session, "cover.json")
    if not os.path.isfile(cpath):
        raise SystemExit("no cover.json; run poses_to_json.py first")
    with open(cpath) as f:
        cover = json.load(f)
    out = suggest(cover.get("cameras", []))
    if out is None:
        raise SystemExit("need at least 2 distinct viewpoints")
    with open(os.path.join(args.session, "guide.json"), "w") as f:
        json.dump(out, f, indent=1)
    where = ("walk toward the arrow" if out["kind"] == "walk"
             else "take an overhead/side view toward the arrow")
    print("%s: %s (gap %.1f deg) -- between %s and %s" % (
        out["verdict"], where, out["gap_deg"],
        out["nearest"][0], out["nearest"][1]))


if __name__ == "__main__":
    main()
