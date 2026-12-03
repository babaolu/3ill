#!/usr/bin/env python3
"""Auto-sync spike: align phone videos by audio (clap) to replace manual offsets.

Usage:  python3 pipeline/sync.py --session DIR [--ref clip.mp4] [--seconds 15]

Protocol: clap loudly once in the first seconds on all phones. For each
video, ffmpeg extracts mono 16kHz audio, an RMS envelope (10ms windows) is
built, and each video's envelope is cross-correlated against the reference.
The peak lag is the offset in frames.py --offsets format ({video: ms},
reference 0), written to work/offsets-auto.json:

  python3 pipeline/frames.py --session DIR --offsets DIR/work/offsets-auto.json

Each pair reports a confidence (peak prominence, 0-1); below 0.5 the spike
prints a warning and the offset should not be trusted — fall back to manual
offsets. Videos without an audio stream fail loudly per file. Stdlib only;
requires ffmpeg.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frames  # noqa: E402

RATE = 16000
WIN_MS = 10
CONF_OK = 0.5
EXCL_WIN = 50  # runner-up exclusion zone (0.5 s each side)


def read_audio(path, seconds):
    """Mono float samples via ffmpeg; raises SystemExit with a clean reason."""
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", path, "-map", "0:a:0",
         "-ac", "1", "-ar", str(RATE), "-t", str(seconds), "-f", "s16le", "-"],
        capture_output=True)
    if r.returncode != 0:
        if b"matches no streams" in r.stderr:
            raise SystemExit("no audio stream in %s -- clap sync needs audio; "
                             "use manual --offsets" % os.path.basename(path))
        raise SystemExit("ffmpeg audio extract failed for %s: %s" % (
            os.path.basename(path), r.stderr.decode()[-300:]))
    raw = r.stdout
    if len(raw) < RATE // 10:  # <0.1 s of audio is not alignable
        raise SystemExit("too little audio in %s" % os.path.basename(path))
    n = len(raw) // 2
    return [int.from_bytes(raw[2 * i:2 * i + 2], "little", signed=True) / 32768.0
            for i in range(n)]


def envelope(samples):
    w = RATE * WIN_MS // 1000
    return [math.sqrt(sum(s * s for s in samples[i:i + w]) / w)
            for i in range(0, len(samples) - w + 1, w)]


def best_lag(a, b):
    """Lag (in windows) by which b must shift to match a.

    xcorr[l] = mean over overlap of a[i]*b[i-l]; offset_ms = lag*WIN_MS,
    i.e. event at t in b corresponds to t+offset in a (frames.py adds the
    offset to b's frame times). Confidence = 1 - runner/peak with the
    runner-up taken outside a +-0.5 s exclusion zone.
    """
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    na = [x - ma for x in a]
    nb = [x - mb for x in b]
    lags = range(-(len(b) - 1), len(a))
    scores = []
    for l in lags:
        lo, hi = max(0, l), min(len(a), len(b) + l)
        if hi - lo < 100:  # thin overlaps spike spuriously; need >=1 s
            continue
        s = sum(na[i] * nb[i - l] for i in range(lo, hi)) / (hi - lo)
        scores.append((s, l))
    peak, lag = max(scores)
    if peak <= 0:
        return lag, 0.0
    runner = max((s for s, l in scores if abs(l - lag) > EXCL_WIN),
                 default=0.0)
    return lag, max(0.0, 1 - runner / peak)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--ref", default=None, help="reference video (default: first)")
    ap.add_argument("--seconds", type=float, default=15.0,
                    help="audio analyzed per video (clap goes early)")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg not found on PATH")
    sdir = os.path.abspath(args.session)
    videos = frames.session_videos(sdir)
    print("session: %s videos: %d" % (sdir, len(videos)))
    if not videos:
        raise SystemExit("no videos; upload via /capture/ first")
    ref = args.ref or videos[0]
    if ref not in videos:
        raise SystemExit("reference %s not in session" % ref)

    offsets, weak = {ref: 0}, []
    ref_env = envelope(read_audio(os.path.join(sdir, ref), args.seconds))
    for v in videos:
        if v == ref:
            continue
        env = envelope(read_audio(os.path.join(sdir, v), args.seconds))
        lag, conf = best_lag(ref_env, env)
        offsets[v] = lag * WIN_MS
        flag = "OK" if conf >= CONF_OK else "WEAK"
        if conf < CONF_OK:
            weak.append(v)
        print("%s vs %s: %+d ms conf=%.2f [%s]" % (v, ref, offsets[v], conf, flag))
    out = os.path.join(sdir, "work", "offsets-auto.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(offsets, f, indent=1)
    print("wrote %s" % out)
    if weak:
        print("WARNING: weak sync for %s -- verify or use manual offsets"
              % ", ".join(weak))


if __name__ == "__main__":
    main()
