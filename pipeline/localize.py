#!/usr/bin/env python3
"""Shared-model + per-slice localization (dynamic-pilot pose track).

Usage:
  python3 pipeline/localize.py --session DIR [--photos] [--window-ms 500]
                               [--holdout s0008]

Independent per-slice reconstruction only registered 38% (see the slices.py
finding), so the pilot path is: register (nearly) all frames ONCE into a
shared map, then register each slice's frames against it. With --holdout,
one slice is excluded from the map and localized as genuinely new frames —
the streaming/dynamic case: a frame arriving at time T posed from the
static background map.

Writes per-slice pose files work/loc/<id>.json (shared coordinates, for
the /cover/ time scrub) + work/localize.json report. Stdlib only; needs
colmap. Reuses reconstruct.py / poses_to_json.py / slices.py code paths.
"""
import argparse
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reconstruct  # noqa: E402
import poses_to_json  # noqa: E402
from slices import (load_frames_manifest, load_photos_manifest,  # noqa: E402
                    group_slices, call_main)


def sparse_model(work):
    p0 = os.path.join(work, "sparse", "0")
    return p0 if os.path.isdir(p0) else os.path.join(work, "sparse")


def fresh_dir(path):
    if os.path.exists(path):
        shutil.rmtree(path)
    os.makedirs(path)


def link_frames(paths, dstdir):
    for p in paths:
        dst = os.path.join(dstdir, os.path.basename(p))
        if not os.path.exists(dst):
            os.symlink(p, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--photos", action="store_true")
    ap.add_argument("--window-ms", type=float, default=500.0)
    ap.add_argument("--min-frames", type=int, default=3)
    ap.add_argument("--min-views", type=int, default=2)
    ap.add_argument("--holdout", default="",
                    help="slice id (e.g. s0008) excluded from the map")
    args = ap.parse_args()
    sdir = os.path.abspath(args.session)

    items = (load_photos_manifest(sdir) if args.photos
             else load_frames_manifest(sdir))
    base = [os.path.basename(p) for p, _, _ in items]
    if len(set(base)) != len(base):
        raise SystemExit("duplicate frame basenames; cannot map poses back")
    slices = group_slices(items, args.window_ms, args.min_frames,
                          args.min_views)
    for i, sl in enumerate(slices):
        sl["id"] = "s%04d" % i
    ok = [sl for sl in slices if sl["ok"]]
    print("slices: %d (%d ok), holdout: %s" % (
        len(slices), len(ok), args.holdout or "none"))
    if not ok:
        raise SystemExit("no reconstructable slices at this window")

    held = set()
    if args.holdout:
        match = [sl for sl in ok if sl["id"] == args.holdout]
        if not match:
            raise SystemExit("holdout %s is not an ok slice" % args.holdout)
        held = set(p for p, _, _ in match[0]["items"])
    mapp = [p for p, _, _ in items if p not in held]

    print("==> shared map (%d frames)" % len(mapp))
    mapdir = os.path.join(sdir, "work", "loc-map")
    fresh_dir(mapdir)
    link_frames(mapp, mapdir)
    call_main(reconstruct, ["reconstruct.py", "--session", mapdir])
    work = os.path.join(mapdir, "work")
    db = os.path.join(work, "db.db")
    model = sparse_model(work)

    if held:
        print("==> holdout features+matches (%d frames)" % len(held))
        newdir = os.path.join(work, "new-images")
        fresh_dir(newdir)
        link_frames(sorted(held), newdir)
        reconstruct.run(["colmap", "feature_extractor",
                         "--database_path", db, "--image_path", newdir,
                         "--SiftExtraction.use_gpu", "0",
                         "--SiftExtraction.max_image_size", "1600",
                         "--SiftExtraction.num_threads", "2"], work)
        reconstruct.run(["colmap", "exhaustive_matcher",
                         "--database_path", db,
                         "--SiftMatching.use_gpu", "0"], work)

    print("==> register all frames against the map")
    regdir = os.path.join(sdir, "work", "loc-reg")
    fresh_dir(regdir)
    reconstruct.run(["colmap", "image_registrator",
                     "--database_path", db, "--input_path", model,
                     "--output_path", regdir], work)

    posed = os.path.join(sdir, "work", "loc-posed")
    fresh_dir(os.path.join(posed, "work"))
    os.symlink(regdir, os.path.join(posed, "work", "sparse"))
    call_main(poses_to_json, ["poses_to_json.py", "--session", posed])
    with open(os.path.join(posed, "cover.json")) as f:
        allcams = {c["name"]: c for c in json.load(f)["cameras"]}

    locdir = os.path.join(sdir, "work", "loc")
    os.makedirs(locdir, exist_ok=True)
    report = []
    for sl in ok:
        names = [os.path.basename(p) for p, _, _ in sl["items"]]
        sc = [allcams[n] for n in names if n in allcams]
        with open(os.path.join(locdir, sl["id"] + ".json"), "w") as f:
            json.dump({"slice": sl["id"], "t_ms": sl["t_ms"],
                       "views": sl["views"], "n_frames": len(names),
                       "cameras": sc}, f)
        entry = {"id": sl["id"], "t_ms": sl["t_ms"], "n_frames": len(names),
                 "views": sl["views"], "localized": len(sc),
                 "holdout": all(p in held for p, _, _ in sl["items"])}
        report.append(entry)
        print("slice %s: localized %d/%d%s" % (
            sl["id"], len(sc), len(names),
            " (HELD OUT)" if entry["holdout"] else ""))

    mapnames = set(os.path.basename(p) for p in mapp)
    out = {"holdout": args.holdout or None,
           "map": {"frames": len(mapp),
                   "registered": sum(1 for n in allcams if n in mapnames)},
           "slices": report,
           "summary": {"localized_total": sum(e["localized"] for e in report),
                       "frames_total": sum(e["n_frames"] for e in report)}}
    with open(os.path.join(sdir, "work", "localize.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("wrote work/localize.json localized=%d/%d" % (
        out["summary"]["localized_total"], out["summary"]["frames_total"]))


if __name__ == "__main__":
    main()
