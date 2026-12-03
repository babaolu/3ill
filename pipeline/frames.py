#!/usr/bin/env python3
"""Video ingest: extract timestamped frames from session videos.

Usage:  python3 pipeline/frames.py --session DIR [--fps 2] [--offsets OFF.json]

For each *.mp4/*.webm/*.mov in the session dir, ffmpeg extracts frames to
work/frames/<video>_f%04d.jpg and records work/frames.json:
[{video, frame, t_ms}]. t_ms includes the per-video manual offset from
OFF.json ({video_filename: ms}, default 0) — the v1 cross-phone sync;
generate it automatically with pipeline/sync.py (clap sync).
Stdlib only; requires ffmpeg.
"""
import argparse
import json
import os
import shutil
import subprocess

VID_EXTS = (".mp4", ".webm", ".mov")


def session_videos(sdir):
    return sorted(f for f in os.listdir(sdir)
                  if f.lower().endswith(VID_EXTS)
                  and os.path.isfile(os.path.join(sdir, f)))


def run(cmd):
    print("+ " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], flush=True)
        raise SystemExit("command failed (%d): %s" % (r.returncode, cmd[0]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--offsets", default=None,
                    help="json {video_filename: ms_offset} for cross-phone sync")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg not found on PATH")
    sdir = os.path.abspath(args.session)
    videos = session_videos(sdir)
    print("session: %s videos: %d" % (sdir, len(videos)))
    if not videos:
        raise SystemExit("no videos; upload via /capture/ first")
    offsets = {}
    if args.offsets:
        with open(args.offsets) as f:
            offsets = json.load(f)
    fdir = os.path.join(sdir, "work", "frames")
    os.makedirs(fdir, exist_ok=True)
    manifest = []
    for v in videos:
        base = os.path.splitext(v)[0]
        for f in os.listdir(fdir):  # idempotent re-runs
            if f.startswith(base + "_f"):
                os.remove(os.path.join(fdir, f))
        run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(sdir, v),
             "-vf", "fps=%s" % args.fps,
             os.path.join(fdir, base + "_f%04d.jpg")])
        off = offsets.get(v, 0)
        frames = sorted(f for f in os.listdir(fdir) if f.startswith(base + "_f"))
        for i, f in enumerate(frames):
            manifest.append({"video": v, "frame": f,
                             "t_ms": round(off + i * 1000.0 / args.fps)})
        print("%s: %d frames (offset %+.0f ms)" % (v, len(frames), off))
    with open(os.path.join(sdir, "work", "frames.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print("wrote work/frames.json frames=%d" % len(manifest))


if __name__ == "__main__":
    main()
