# 3ill completion roadmap (1 month: product + dynamic pilot)

Decided 2026-11-02: ship a polished stills-to-3D product AND run a time-boxed
pilot proving per-frame dynamic reconstruction (the 3D-video path).

## Week 1 — Ingest + hardening (this week)

- [x] Video ingest: phone video upload (`/videos` endpoint, capture page),
  `pipeline/frames.py` (ffmpeg → timestamped frames + manifest + manual
  per-video offsets for cross-phone sync v1).
- [x] Masked-reconstruct verify: masked set registered **52/63 vs 56/63
  baseline** (4270 pts). Finding: background stripping *cost* 4 views here —
  floors/walls carried useful connectivity features. SAM's value is dynamic
  routing (person layer), not a static-registration boost. Bake stays on
  unmasked photos.
- [x] One-command E2E: `pipeline/e2e.sh` (segment → sparse → poses →
  cover, with <2/3-registration warning). Rehearsed 2026-12-02 on clean
  63-photo session `e2e-full-20261202-023054`: **56/63, matches baseline**,
  serves via `/data/`. Learning: 12-photo subsets under-register (2-6/12)
  on this scene — connectivity needs the full graph, so rehearse full-set.
- [x] Viewer polish: `/cover/` layer toggles + loading state (button
  disables, "loading …" status, double-click guard) + error surfaces
  (CDN / missing cover.json / 0 cameras / no WebGL / empty session
  list, all styled red). JS syntax-checked + serve-verified.
- Success: a new textured scene goes phone → orbit in <15 min attended.

## Week 2 — Product surface

- [x] Live pose streaming spike: `POST/GET .../poses` (JSONL store,
  `?since=` poll, `poses_count` in session info) + capture-page Ping with
  best-effort compass + `/cover/` live layer (2s poll, per-device
  counts/headings, cover.json-update notice). Pings labeled unregistered
  activity — no invented geometry. Suite 6/6 incl. `tests/test_poses.py`.
- [x] Placement guidance v1: `pipeline/guide.py` (walk-gap + 3D-gap NBV,
  verdict bands) + `GET .../guide` + `/cover/` guide layer (arrow + "move
  here" hint naming the two bounding views). Hero session: "sparse, walk,
  gap 50.8°" — a real hole found. v1 follows registered poses, not live
  pings (pings carry no positions yet); relative-to-3D-view guidance, not
  compass bearings. Suite 12/12 incl. `tests/test_guide.py`.
- [x] Docs + tests: `docs/USER_GUIDE.md` (15-min walkthrough), README
  trimmed to match reality (all doc links verified), suite 12/12 with
  `tests/` for frames/poses/guide/reconstruct paths.
- Success: guided capture demonstrably covers more than unguided (same phones).

## Week 3 — Dynamic pilot (time-boxed)

- [x] Per-slice poses: `pipeline/slices.py` (frames.json or `--photos`
  stills path, window grouping, per-slice reconstruct + cover.json,
  `slices.json` report). Rehearsed on hero stills (11 slices, 6 ran):
  **14/37 frames registered (38%), only 2-3 views/slice** — bigger
  slices didn't help (unconnectable viewpoints). Finding: independent
  per-slice reconstruction is too weak for the composite; pivot to
  shared-model + per-slice localization (register all frames once,
  localize each slice's images against it). Note: stills slice by
  upload-arrival time; video frames use media time + manual offsets.
- [x] Pose track (composite half 1): `pipeline/localize.py` (shared map
  + per-slice registration, holdout mode) + `/cover/` slice scrub
  (slider + play over `work/loc/*.json`; static points + time-N
  frustums). Hero: **26/37 localized (70%) vs 14/37 independent**,
  incl. **5/9 genuinely held-out frames** — new frames pose from the
  static map. Pivot validated.
- [ ] Subject layer (composite half 2): SAM-routed moving subject per
  slice rendered with the static background. BLOCKED on footage: needs
  2+ synced phone videos with motion (+ MODEL_API_KEY for SAM).
- [x] Auto-sync spike: `pipeline/sync.py` (envelope cross-correlation,
  `work/offsets-auto.json` for frames.py, per-pair confidence + WEAK
  warnings). Verified on ffmpeg clips with a known 3 s shift: exact
  -3000 ms, conf 1.00. Suite 21/21 incl. `tests/test_sync.py`.
- Success: a 5-second, 2-view clip renders as moving 3D. If the pilot fails
  its timebox, ship the static product and write up the gap honestly.

## Week 4 — Demo + buffer

- Pilot demo cut (or static-product showcase), backup video, final docs.
- Buffer for whatever slipped. No new features after mid-week.

## Explicitly out of scope (month 2+)

Phone-as-aggregator, compute lending across phones, splat photorealism,
voice/Wonder integrations beyond docs. The cloud/local split stays: laptop
captures + poses, cloud GPU densifies.
