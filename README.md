# 3ill (thrill)

Link phones together in one location. Each phone's camera adds its perspective
of the physical scene; 3ill fuses them into a navigable 3D scene you can move a
virtual camera through — like a video game whose world is built live from
everyone's phones.

- **Capture phones** stream photos/video + pose pings to one aggregator
  session (browser page, no app install).
- **Pipeline** registers the views (COLMAP), segments with SAM 3.1, and
  fuses them into a point-cloud scene (`bash pipeline/e2e.sh data/<id>`).
- **Coverage viewer** orbits a virtual camera through every registered
  frustum + the cloud, with live capture activity and next-best-view
  "move here" guidance.

Start here: [docs/USER_GUIDE.md](docs/USER_GUIDE.md) (15-minute
phone-to-3D walkthrough). Built for the Meta Global AI Developer
Hackathon — see [docs/HACKATHON.md](docs/HACKATHON.md) for the demo
strategy and [docs/SUBMISSION.md](docs/SUBMISSION.md) for the pitch.

## Repo layout

- `server/` — aggregator: sessions, photo/video/pose ingest, static pages
  (stdlib-only Python, `python3 server/app.py`).
- `capture/` — phone capture web page.
- `viewer/` — photo orbit (`/viewer/`) + 3D coverage scene (`/cover/`).
- `pipeline/` — `e2e.sh`, reconstruction, segmentation, frames, guidance.
- `tests/` — `python3 -m unittest discover tests`.
- `docs/` — user guide, plan, cloud runbook, roadmap.

## Roadmap

Phases 0–1 (static proof, live activity + guidance) are built; Phase 2
(near-live dynamic views) is the active pilot. Details in
[docs/PLAN.md](docs/PLAN.md) and [docs/ROADMAP.md](docs/ROADMAP.md).
Out of scope for now: phone-as-aggregator, compute lending, splat
photorealism.
