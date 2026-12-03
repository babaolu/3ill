#!/usr/bin/env python3
"""Per-slice poses: group time-synced frames across views, reconstruct each.

Usage:
  python3 pipeline/slices.py --session DIR [--window-ms 500]
                             [--photos] [--dry-run]

Video path (default): reads work/frames.json from pipeline/frames.py
([{video, frame, t_ms}]) and groups frames within --window-ms into slices.
Stills path (--photos): builds the same manifest from session photos using
sidecar captured_at/device (filename fallback), for rehearsing the
machinery without footage.

Each slice with >= --min-frames frames from >= --min-views views is
reconstructed via pipeline/reconstruct.py into work/slices/sNNNN/ (plus
cover.json per slice), reusing the tested code paths. Others are reported
as skipped. Writes work/slices.json with per-slice registration and a
summary — the registration-vs-slice-size measurement for the pilot.

Stdlib only; needs colmap unless --dry-run.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reconstruct  # noqa: E402
import poses_to_json  # noqa: E402

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")
NAME_RE = re.compile(r"^(.+)-(\d{2})(\d{2})(\d{2})\.(?:jpg|jpeg|png|webp)$",
                     re.IGNORECASE)


def load_frames_manifest(sdir):
    """Video frames -> [(abspath, t_ms, view)]."""
    mpath = os.path.join(sdir, "work", "frames.json")
    if not os.path.isfile(mpath):
        raise SystemExit("no work/frames.json; run pipeline/frames.py first")
    with open(mpath) as f:
        man = json.load(f)
    items = []
    for m in man:
        p = os.path.join(sdir, "work", "frames", m["frame"])
        if os.path.isfile(p):
            items.append((p, m["t_ms"], m["video"]))
    return items


def load_photos_manifest(sdir):
    """Stills rehearsal path: sidecars first, filename fallback."""
    items = []
    for fname in sorted(os.listdir(sdir)):
        if not fname.lower().endswith(IMG_EXTS):
            continue
        fpath = os.path.join(sdir, fname)
        if not os.path.isfile(fpath):
            continue
        view, t_ms = None, None
        mpath = fpath + ".json"
        if os.path.isfile(mpath):
            with open(mpath) as f:
                meta = json.load(f)
            view = meta.get("device")
            if isinstance(meta.get("captured_at"), (int, float)):
                t_ms = meta["captured_at"] * 1000.0
        if view is None or t_ms is None:
            m = NAME_RE.match(fname)
            if not m:
                continue
            view = view or m.group(1)
            if t_ms is None:
                h, mi, s = int(m.group(2)), int(m.group(3)), int(m.group(4))
                t_ms = (h * 3600 + mi * 60 + s) * 1000.0
        items.append((fpath, t_ms, view))
    return items


def group_slices(items, window_ms, min_frames, min_views):
    """Greedy time-window grouping. Returns [{t_ms, items, views, ok}]."""
    slices = []
    for path, t, view in sorted(items, key=lambda r: r[1]):
        if slices and t - slices[-1]["t_ms"] <= window_ms:
            sl = slices[-1]
        else:
            sl = {"t_ms": t, "items": [], "views": set()}
            slices.append(sl)
        sl["items"].append((path, t, view))
        sl["views"].add(view)
    for sl in slices:
        sl["views"] = sorted(sl["views"])
        sl["ok"] = (len(sl["items"]) >= min_frames
                    and len(sl["views"]) >= min_views)
    return slices


def call_main(mod, argv):
    old = list(sys.argv)
    sys.argv = argv
    try:
        mod.main()
    finally:
        sys.argv = old


def run_slice(sdir, sl, idx):
    """Reconstruct one slice dir; returns {registered, n_cameras, error}."""
    sdir_sl = os.path.join(sdir, "work", "slices", "s%04d" % idx)
    os.makedirs(sdir_sl, exist_ok=True)
    for path, _, _ in sl["items"]:
        dst = os.path.join(sdir_sl, os.path.basename(path))
        if not os.path.exists(dst):
            os.symlink(path, dst)
    try:
        call_main(reconstruct, ["reconstruct.py", "--session", sdir_sl])
    except SystemExit as e:
        return {"registered": 0, "n_cameras": 0, "error": str(e)}
    try:
        call_main(poses_to_json, ["poses_to_json.py", "--session", sdir_sl])
        with open(os.path.join(sdir_sl, "cover.json")) as f:
            n = len(json.load(f)["cameras"])
        return {"registered": n, "n_cameras": n, "error": None}
    except (SystemExit, OSError, ValueError, KeyError) as e:
        return {"registered": 0, "n_cameras": 0, "error": str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--photos", action="store_true",
                    help="slice stills by capture time (rehearsal path)")
    ap.add_argument("--window-ms", type=float, default=500.0)
    ap.add_argument("--min-frames", type=int, default=3)
    ap.add_argument("--min-views", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0,
                    help="reconstruct at most N ok slices (0 = all)")
    ap.add_argument("--dry-run", action="store_true",
                    help="group + report only, no COLMAP")
    args = ap.parse_args()
    sdir = os.path.abspath(args.session)

    items = (load_photos_manifest(sdir) if args.photos
             else load_frames_manifest(sdir))
    print("session: %s items: %d views: %d" % (
        sdir, len(items), len(set(v for _, _, v in items))))
    if not items:
        raise SystemExit("no frames; capture or extract some first")
    slices = group_slices(items, args.window_ms, args.min_frames,
                          args.min_views)
    ok = [sl for sl in slices if sl["ok"]]
    print("slices: %d (%d reconstructable)" % (len(slices), len(ok)))

    report = []
    ran = 0
    for i, sl in enumerate(slices):
        entry = {"id": "s%04d" % i, "t_ms": sl["t_ms"],
                 "n_frames": len(sl["items"]), "views": sl["views"]}
        if sl["ok"] and not args.dry_run and (not args.limit or ran < args.limit):
            print("--- slice %s: %d frames %s ---" % (
                entry["id"], entry["n_frames"], "+".join(entry["views"])))
            res = run_slice(sdir, sl, i)
            ran += 1
            entry.update(res)
            print("slice %s: registered %d/%d%s" % (
                entry["id"], res["registered"], entry["n_frames"],
                (" (%s)" % res["error"]) if res["error"] else ""))
        else:
            entry.update({"registered": None, "n_cameras": None,
                          "error": None if sl["ok"] else "below minimums"})
        report.append(entry)

    done = [e for e in report if e["registered"] is not None]
    summary = {"n_slices": len(slices), "n_ok": len(ok), "n_ran": ran,
               "registered_total": sum(e["registered"] for e in done),
               "frames_total": sum(e["n_frames"] for e in done)}
    out = os.path.join(sdir, "work", "slices.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump({"window_ms": args.window_ms, "slices": report,
                   "summary": summary}, f, indent=1)
    print("wrote %s ran=%d registered=%d/%d frames" % (
        out, ran, summary["registered_total"], summary["frames_total"]))


if __name__ == "__main__":
    main()
