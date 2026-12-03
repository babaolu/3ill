# 3ill user guide

From phones in hands to a navigable 3D scene. Total: ~15 minutes attended
for a new scene (plus optional cloud dense time).

## What you need

- A laptop and 1+ phones on the same WiFi.
- Laptop: Python 3.9+ (stdlib only for capture/serve), `colmap` on PATH
  for poses (`sudo apt install colmap`), `ffmpeg` for video ingest.
- Optional: `MODEL_API_KEY` for the SAM segmentation stage;
  a cloud GPU notebook for the dense cloud (see
  [CLOUD_RUN.md](CLOUD_RUN.md)).

## 1. Start the aggregator

```bash
python3 server/app.py            # http://<laptop-ip>:8000
```

Find the laptop IP (`hostname -I`) — phones need the numeric address,
not `localhost`.

## 2. Capture with the phones

On each phone open `http://<laptop-ip>:8000/capture/`, enter a shared
session id (or leave blank for a new one), set a device name, then:

- **Photos:** snap with overlap — each photo should share about half its
  content with a neighbor. Walk around the subject, 20-60 photos total.
  Textured subjects work; blank walls don't.
- **Video (optional):** upload clips; extract frames later with
  `python3 pipeline/frames.py --session data/<id> --fps 2`. For
  multi-phone sync, clap once early on all phones and run
  `python3 pipeline/sync.py --session data/<id>` first, then pass its
  `work/offsets-auto.json` via `--offsets` (manual offsets still work).
- **Pose pings (optional):** Ping pose posts a lightweight ping
  (device + compass heading when the browser provides one). Pings show
  up live on the coverage page; they are unregistered activity markers,
  not tracked 6DOF poses.

Uploads land in `data/<session-id>/` on the laptop.

## 3. Build the scene (one command)

```bash
bash pipeline/e2e.sh data/<session-id>
```

This runs segment (skipped cleanly without `MODEL_API_KEY`) → COLMAP
sparse poses → `cover.json`. A few minutes on CPU. If registration is
below 2/3 of photos, the script warns you — capture more overlap and
re-run rather than burning cloud time.

## 4. View it

- `/viewer/` — photo orbit across all contributed photos (v0 slideshow;
  honest label on the page).
- `/cover/` — the 3D scene: camera frustums per registered photo plus
  sparse points (and the dense cloud when baked). Layers toggle;
  **live** polls pose pings every 2s; **guide** draws the
  next-best-view arrow ("walk toward the green arrow — between view A
  and B") so the next captures close the biggest hole first.

## 5. Dense cloud (optional, cloud GPU)

COLMAP dense stereo needs CUDA — follow
[the cloud runbook](CLOUD_RUN.md): pack the session, bake on a free T4,
download `dense.json` the instant it finishes (runtimes die without
warning). `/cover/` picks it up automatically.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Few photos register | More overlap (half-frame shared), more light, avoid pure rotation from one spot |
| `no cover.json` on `/cover/` | Run step 3 first; check the E2E output for errors |
| `/cover/` blank with CDN error | Needs network for the three.js CDN; check connectivity |
| Ping shows "no compass" | Normal on desktops / denied permission; the ping still lands |
| Port 8000 busy | `python3 server/app.py 8001` and use `:8001` in URLs |
| Video upload stalls | Clips up to 500 MB; large files on weak WiFi just take a while |

## Honest status (what's real)

Real: browser capture, upload ingest, SAM masking, CPU sparse poses,
coverage frustums + sparse/dense points, live ping activity, NBV
guidance from registered poses, video→frames ingest. Prototype: live
pings are not tracked poses; guidance is relative to the 3D view, not
compass bearings. Not built: on-device tracking, phone-as-aggregator,
compute lending, photorealistic splats. See
[ROADMAP.md](ROADMAP.md) for the plan.
