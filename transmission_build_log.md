# Transmission build log — HydroTwin Energy (merged twin)

Started: 2026-12-03 (subagent run). Goal: add transmission data + panel to the
three energy region pages, evaluate transmission features honestly
(ridge + Random Forest, with vs without, same chronological split), ship
features into models only if they do not hurt, deploy via
deploy-hydrotwin-merged-aws-v2.yml, verify live, river pages untouched.

## Architecture facts (verified by reading the code)
- Deploy workflow (in hydrotwin-site repo) clones hydrotwin-merged (build
  scripts), hydrotwin-site (river), hydrotwin-energy (pipeline + data).
  Steps: refresh_energy_data.py -> pipeline.py (regenerates energy/site/data.js)
  -> gen_energy_extra.py (writes build/energy_extra.js = window.HTE_EXTRA)
  -> build_site.py (assembles site/) -> S3 sync to hydrotwin-merged-2026
  -> CloudFront invalidation.
- Region pages: site/energy/{palo,np15,midc}.html rendered by
  build/energy_region.js from window.HTE_EXTRA + data.js.
- Bundled inputs live in build/energy_inputs/ (gen_energy_extra already
  reconciles the energy workspace from them). Transmission daily series will
  be bundled the same way: build/energy_inputs/transmission_daily.csv.
- Pipeline features: pipeline.make_features(F, has_snow) -> 19 features;
  target slog(price.shift(-h)) - slog(p_last); origins/split from
  prepare_region (chronological holdout). Local eval will mirror this with
  the packaged CSVs in ~/workspace/energy_package_build/data/.

## Additional requirements (added mid-build by the user)
1. INTERACTIVE CORRIDOR MAP: actual transmission corridors drawn as
   polylines at real geography on the energy pages: California Oregon
   Intertie (The Dalles -> Sacramento), Path 26 (NP15 side, Sacramento ->
   Midway -> Vincent), West of River (Mead/Hoover -> Palo Verde). Hover/tap
   a line: corridor name + latest interchange value + hub price spread.
   Line width/colour from genuinely computed flow/spread values. Design:
   Canvas 2D lat/lon map (same hand-rolled Canvas stack as the twin's
   charts), real substation waypoints, graticule + hub markers.
2. ANIMATION: play/pause + scrub slider stepping through the real daily
   series; price, flow, SWE, soil, gas, interchange and spread readouts
   update in sync; corridor colours follow the day's spread. All values
   from the real daily series, nothing synthetic.

## Data source outcomes
- EIA-930 six-month BALANCE files: direct file URLs work (directory
  listing is 403). BALANCE files carry "Total Interchange (MW)" per BA per
  hour (Adjusted column preferred). Sign convention check pending on the
  aggregated data (CISO should read net import, BPAT net export).
  First streaming attempt failed on 8 of 10 files ("I/O operation on
  closed file" from the requests raw-stream wrapper; 2025_Jul_Dec
  succeeded, 17,640 hourly rows kept). Switched to curl downloads to disk
  + local processing.
- CAISO OASIS TRNS_USAGE: VERIFIED retrievable (https, queryname=
  TRNS_USAGE, version=1, market_run_id=DAM, ti_id=ALL, ti_direction=ALL;
  a 1-day pull returned a 5.6 MB CSV with per-interface hourly items
  including ENE_IMPORT_MW and USEAGE_MW). A full 2022-2026 backfill via
  OASIS was NOT used: each day is ~5.6 MB of CSV in <=31-day chunks
  (~170 MB per chunk), impractical and fragile for this build. The NP15
  transmission series therefore uses EIA-930 CISO total net interchange,
  which is exactly the total actual net intertie flow of the CAISO
  balancing area, from the same keyless public source family as the
  other two hubs. OASIS remains the named upgrade path.

## Progress
- [x] Baseline live pages captured (river USGS-01463500 md5
      314bc222b9e36f8e82580a2d46e3d46c; energy palo.html 28,425 bytes)
- [x] Data source: hub price spreads (from existing price series)
- [x] Data source: EIA-930 six-month BALANCE CSVs (CISO, BPAT, SRP, AZPS).
      All 10 files 2022 Jan-Jun .. 2026 Jul-Dec downloaded from
      eia.gov/electricity/gridmonitor/sixMonthFiles/ (42-48 MB each).
      Aggregated to build/energy_inputs/data/transmission_daily.csv:
      1,797 days, 2022-01-01..2026-12-02, daily mean Total Interchange
      (Adjusted preferred). Sign convention VERIFIED on the data
      (positive = net export): CISO mean -4,216 MW (net importer on
      93.7% of days), BPAT +5,687 MW (net exporter every day), SRP
      +2,838 MW (exporter every day), AZPS -1,559 MW (importer 99.8%).
      Region BA mapping: np15 -> CISO, midc -> BPAT, palo -> AZPS.
      Staging raw files kept in build/energy_inputs/eia_stage/ (NOT to
      be pushed; only the aggregated daily CSV ships).
- [x] Data source: CAISO OASIS intertie (NP15) — TRNS_USAGE verified
      retrievable on a sample window; full backfill not used (volume);
      NP15 series = EIA-930 CISO total net interchange. See above.
- [x] Daily transmission series built + bundled (transmission_daily.csv)
- [x] Feature evaluation (ridge + RF, with vs without) — local run
      /tmp/txbuild/eval_tx.py on the packaged frames, pipeline protocol
      (ORIGIN_START origins, 80/20 split, per horizon validation slice,
      slog delta target, train range clip). New features: tx_ni_lag1,
      tx_ni_roll7, tx_spread_lag1, tx_spread_roll7 (spread = hub price
      minus mean of the other two hubs). Holdout MAE, mean over the 7
      horizons:
        palo  ridge 11.470 -> 11.606 (+1.19%)   RF 10.436 -> 9.973 (-4.43%)
        np15  ridge  7.691 ->  7.476 (-2.80%)   RF  6.759 -> 7.294 (+7.91%)
        midc  ridge 13.830 -> 13.867 (+0.26%)   RF 12.353 -> 11.780 (-4.64%)
      Pooled over all 21 region x horizon cells: ridge 10.997 -> 10.983
      (-0.13%), RF 9.849 -> 9.682 (-1.69%). BUT np15 Random Forest got
      worse at ALL 7 horizons, and Random Forest is the shipped chosen
      model in most slots; the features would enter the shared frame
      for all 14 roster models, whose response is unmeasured.
- [x] Ship/no-ship decision: DO NOT ship transmission features into the
      shipped models (mixed result with a clear regional harm at np15
      for the forest; same conservative rule as the Nov 24 heat rate
      precedent). Transmission DATA, PANEL, MAP and ANIMATION ship.
      The panel itself publishes this comparison: gen_energy_extra.py
      recomputes the same ridge + RF base vs tx test on every build
      and the region pages render those numbers, so the experiment
      stays honest and current. pipeline.py is NOT modified.
- [x] Panel added: build_site.py section hts-sec-transmission (after
      Conditions) + Transmission button + CFG entry; energy_region.js
      drawTransmission() with the corridor map, interchange/spread chart,
      stats table, play/pause + step + scrub animation; gen_energy_extra.py
      transmission_block() emits window.HTE_EXTRA.transmission (shared
      daily series for all 3 regions, corridor geometry + latest values,
      per region stats, and the ridge + RF base vs tx test recomputed
      every build, ~80 s of build time).
- [x] Local build test: transmission_block built standalone on the local
      workspace frames (1,779 shared days, 2022-01-01..2026-11-14;
      block JSON 293 KB). build_site.py assembled the full site; the
      Transmission section is present on palo/np15/midc pages.
      Playwright render test on the local Palo Verde page: panel opens,
      map draws all 3 corridors at real geography with hub prices,
      scrub moves the readout to real values for the selected day,
      Play advances the date, stats table renders 13 rows, zero console
      errors. Note: spreads exist only from Aug 2023 because the NP15
      price series starts 2023-08-03 (747 joint priced days) — genuine
      data behaviour, shown as gaps, never filled.
- [ ] Push to hydrotwin-merged + dispatch workflow
- [ ] Live verification (3 region pages + river unchanged)

## Deploy attempt 1 (run 47205783331) — FAILED at build step, fixed
- Steps 5 (data refresh) and 6 (pipeline retrain) succeeded. Step 7 (Build merged site) failed:
  `gen_energy_extra.py` line 1147 `KeyError: 'drift'` — the pre-existing region metadata loop
  `for rid, ex in extra.items()` iterated the new shared `extra["transmission"]` block, which has
  no per-region "drift" entry. The transmission block itself computed fine in that run
  (in-build pooled eval: ridge 11.048 -> 11.262 (+1.93%), RF 8.725 -> 8.613 (-1.28%); mixed,
  consistent with the local test and the no-ship decision).
- Fix: skip `rid == "transmission"` in that loop. Pushed as commit 37ad5d705b; deploy re-dispatched.

## Deploy attempt 2 (run 47209341729) — SUCCESS, verified live 2026-12-03
- Run https://github.com/saurabhkulkarni77/hydrotwin-site/actions/runs/47209341729 completed
  success: data refresh, pipeline retrain, Build merged site (with the metadata loop fix),
  S3 sync, CloudFront invalidation and the workflow verify step all passed.
- Live checks against https://dswtjx0b2amme.cloudfront.net:
  - energy/palo.html, energy/np15.html, energy/midc.html each contain the
    `hts-sec-transmission` section and the Transmission panel button.
  - energy/energy_extra.js contains the transmission block: 1,792 days
    (2022-01-01 to 2026-11-27), 3 corridors (California Oregon Intertie,
    Path 26 (NP15 toward SP15), West of River (Path 46)), features list and eval.
  - River page stations/USGS-01463500.html md5 314bc222b9e36f8e82580a2d46e3d46c,
    4,113,408 bytes: byte identical to the pre deploy baseline. River untouched.
  - Playwright render of the live Palo Verde page: panel opens, corridor map canvas
    (1142x470) and dual chart canvas (1142x250) draw at real geography, stats table
    13 rows, Play advances the day (screenshot showed 2022-03-22 mid animation with
    price, flow, SWE, soil, gas, interchange and spread readouts in sync), scrub
    slider spans 1,792 days, zero console errors.
- In-build feature test on the refreshed data (recomputed by gen_energy_extra.py in
  this deploy, published on the panel): Palo Verde ridge 10.071 -> 10.350 (+2.77%),
  RF 9.138 -> 9.098 (-0.44%); NP15 ridge 9.519 -> 9.345 (-1.83%), RF 7.462 -> 7.214
  (-3.33%); Mid-Columbia ridge 12.463 -> 12.063 (-3.21%), RF 9.141 -> 9.195 (+0.59%);
  pooled ridge 10.684 -> 10.586 (-0.92%), RF 8.580 -> 8.502 (-0.91%). Mixed across
  regions and models again (Palo Verde ridge and Mid-Columbia RF worse), so the
  no-ship decision stands: shipped models keep the original 19 features, the
  transmission data, map, animation and this test are published on the panel.
- Raw EIA-930 six month staging CSVs (480 MB, build/energy_inputs/eia_stage/) were
  local only, never pushed, and deleted after the successful deploy; the aggregated
  daily series (build/energy_inputs/data/transmission_daily.csv) is in the repo and
  the download method and URLs are recorded above.

## 3D transmission towers + animated flow (2026-12-03, in progress)
- [x] Baseline: live river stations/USGS-01463500.html md5
      314bc222b9e36f8e82580a2d46e3d46c (4,113,408 bytes) — matches the
      pre-change baseline. Live energy_extra.js pulled as local build
      fixture (transmission block: 1,792 days, 2022-01-01..2026-11-27;
      AZPS latest -1,930 MW import, CISO -5,231 MW import, BPAT +1,627 MW
      export on 2026-11-27).
- [ ] build_site.py SCENE_PAGE: procedural lattice towers along the real
      corridors + sagging conductors + flow pulses driven by the region's
      EIA-930 net interchange day state (POWER FLOW controls in the HUD).
- [ ] Local build + Playwright verification of the 3 scene pages
- [ ] Push + workflow dispatch + live verification + river md5 recheck
- [x] build_site.py SCENE_PAGE (ht-energy-scene v2): procedural lattice
      towers (InstancedMesh of box members: legs, rings, X braces, three
      crossarms, ground peaks; ~86 members/tower, legs buried 25 m) placed
      every 450 m along the first ~5.4 km of each real corridor out of
      the hub (corridor geometry read at runtime from the shipped
      transmission block; towers seated on the tangent-plane ground at
      their own lat/lon). Conductors: QuadraticBezier curves with 3.2%
      sag between all 8 crossarm/ground attach points, one LineSegments.
      Pulses: additive glow Points travelling the top conductor; day
      state published by the UI script from the region's own BA series
      (window.__htTxState + ht-tx-day events): NI > 0 (export) = gold,
      outward, NI < 0 (import) = cyan, inward; speed = 90 + 430 x
      |NI| / max|NI| m/s (max|NI| from the shipped series). New HUD
      POWER FLOW controls (prev/play/next/slider over all 1,792 days);
      forecast playback stepping shifts the flow day by the same step;
      new "Transmission lines" scene panel. Two seating bugs found and
      fixed during local verification: corridor points first evaluated
      on the bare ellipsoid (towers ELEV+GEOID m underground), then
      waypoint-y interpolation sank far towers by the curvature drop of
      the ~90 km waypoint legs.
- [x] Local build + Playwright verification (local site, route
      interception): all 3 scene pages — __htTxScene present (palo 12
      towers / 1,032 instances, West of River; np15 24 towers / 2,064
      instances, COI + Path 26; midc 12 towers / 1,032 instances, COI);
      latest-day states match the data (AZPS -1,930 MW import dir -1
      speed 314; CISO -5,231 import dir -1 speed 330; BPAT +1,627 export
      dir +1 speed 143 — all speeds reproduce the 90 + 430|NI|/max|NI|
      formula exactly); pulse heights 70-75 m (conductor band); slider
      flip test reverses pulse direction on opposite-sign days (palo,
      np15; BPAT has no negative day in the record, min 0); pulse
      positions move (frame pairs 1.2 s apart differ by 4k-33k pixels);
      hub-view screenshots show lattice towers with sagging conductors
      standing on the loaded photorealistic terrain at Palo Verde and
      Sacramento; zero console errors on all three pages.
- [x] Pushed build/build_site.py + this log to hydrotwin-merged
      (commit 8ba55ed9c7); deploy workflow run 47248833883 in
      hydrotwin-site: SUCCESS (data refresh extended the series to
      1,797 days, latest transmission day 2026-12-02).
- [x] LIVE verification (Playwright, live origin, route interception):
      all three scene pages build __htTxScene with the same tower /
      instance counts as local; latest-day (2026-12-02) states: AZPS
      -2,375 MW import dir -1 speed 366; CISO -3,831 MW import dir -1
      speed 266 (= 90 + 430 x 3831/9378 exactly); BPAT +845 MW export
      dir +1 speed 117 (= 90 + 430 x 845/13289 exactly); pulse heights
      70-75 m; pulses move between frames; zero console errors on all
      three pages. Live screenshots: NP15 hub view shows both tower
      lines standing on the loaded Sacramento terrain (COI north, Path
      26 south); Mid-Columbia wide view shows the COI line leaving The
      Dalles southward across the loaded terrain. Towers/lines are
      independent scene objects and render whether or not the
      photorealistic tiles stream in.
- [x] River integrity after deploy: live stations/USGS-01463500.html
      md5 314bc222b9e36f8e82580a2d46e3d46c, 4,113,408 bytes — byte
      identical to the pre-change baseline.

## Hub page "Transmission in 3D" (2026-12-09)

Follow-up at the user's request ("make some 3d animation of transmission
lines at DT" for the hub page; the region pages already had theirs).

- New section `#sec-tx3d` on the energy hub page (energy/index.html),
  between the 3D-terrain cards and the pooled leaderboard, rendered by a
  new `build/energy_tx3d.js` (copied by build_site.py like the other
  energy scripts). River pages and region pages untouched.
- One map-scale Three.js scene (vendored three, imported lazily on first
  scroll into view; renders only while visible): the three hubs at real
  relative geography (equirectangular km projection), graticule, gold hub
  pins with name + selected-day price labels, and the three real
  corridors from the same HTE_EXTRA.transmission block the panels use —
  lattice towers (the region scenes' member table, scaled 89 m -> 17 map
  units, 42-unit spacing; 40 towers, 3,440 instances), sagging conductors
  hub-to-hub, and glow pulses on the top conductor.
- Flow is data-driven per corridor from its balancing area's EIA-930 net
  interchange for the selected day: direction = away from the source hub
  when its BA exports, toward it when importing; speed = 16 + 74 x
  min(1, |NI| / max|NI|) map units/s; colour gold (export) / cyan
  (import) — the region scenes' conventions restated at map scale.
  Controls mirror the region panels exactly: Play steps +2 days per
  110 ms, Step +/-1, scrub slider, day starts at the last record day;
  readout shows date, per-corridor flow (MW, exporting/importing,
  end-to-end arrow) and hub price spread, plus hub prices on the labels.
  Exposes window.__htTxHub {corridors, towers, instances, state, pulse}
  for verification, mirroring __htTxScene.
- Local verification (Playwright vs local build, verify_txhub3d.py):
  scene present, 40 towers / 3,440 instances; last-day (2026-11-27 in the
  local snapshot) states reproduce the data (BPAT +1,627 MW export ->
  COI flow Mid-Columbia -> NP15; CISO -5,231 MW import -> Path 26 flow
  toward NP15; AZPS -1,930 MW import -> West of River flow Mead ->
  Palo Verde); COI pulse moved between samples 1.2 s apart; only
  console error is the pre-existing favicon 404.
- [x] Pushed build/build_site.py + build/energy_tx3d.js to
      hydrotwin-merged (commit 5ec93cd99c, via push_txhub3d.py);
      deploy workflow deploy-hydrotwin-merged-aws-v2.yml run
      48343580813 in hydrotwin-site: SUCCESS (~16 min: data refresh,
      pipeline retrain, merged build, S3 sync to hydrotwin-merged-2026,
      CloudFront invalidation).
- [x] LIVE verification (Playwright, live CloudFront origin, route
      interception; verify_txhub3d.py): window.__htTxHub present on
      https://dswtjx0b2amme.cloudfront.net/energy/ — 3 corridors,
      40 towers, 3,440 instances, identical to the local build; last-day
      state (2026-11-27) matches the data exactly (BPAT +1,627 MW,
      CISO -5,231 MW, AZPS -1,930 MW with the directions above); COI
      pulse displaced 10.0 map units between samples 1.2 s apart;
      ZERO console errors. Live screenshot
      (txhub3d_check_live/txhub3d_section.png) shows both northern
      corridors and West of River standing on the graticule with hub and
      corridor labels and gold pulses on the COI.

## Terrain pages: corridor-scale transmission merged into the 3D scene (2026-12-09)

Saurabh: "Merge transmission 3d in 3d terrain page" — the corridor-scale
scene from the hub page now lives inside each region's 3D terrain page
(build/build_site.py SCENE_PAGE, ht-energy-scene v3). The hub page's
"Transmission in 3D" section is unchanged; river pages and the 2D region
pages are unchanged.

- What merged: the terrain scene's towers previously stopped ~5.4 km from
  the hub and every corridor on a page took the region's own interchange.
  Now each terrain page builds its FULL corridors hub-to-far-end —
  West of River 361 km (Palo Verde page), California Oregon Intertie
  806 km (Mid-Columbia and NP15 pages), Path 26 570 km (NP15 page) — as
  one node chain (hub node, towers, far-end node) with catenary-sagged
  conductors strung between consecutive crossarm tips. Tower spacing is
  graded (450 m within 6 km of the hub, then 900 m / 1.8 km / 3.6 km) so
  a full line stays a few hundred towers; sag is capped at 24 m so
  far-field spans cannot bury the conductor. Towers: palo 158, np15 498
  (both corridors), midc 282 (13,588 / 42,828 / 24,252 instanced members).
- Per-corridor flow (the hub scene's rule, replacing the v2 single-series
  rule): each corridor's pulses follow ITS OWN balancing authority's
  EIA-930 net interchange for the selected day (COI <- BPAT, Path 26 <-
  CISO, West of River <- AZPS), direction away from the source hub when
  it exports, toward it when it imports; gold exporting, cyan importing;
  speed 90 + 430 x |NI|/max|NI| m/s. The existing POWER FLOW Play/Step/
  slider controls and the forecast-playback day shift drive it through
  the same ht-tx-day day index; pulse size/speed scale up as the camera
  pulls back so flow stays readable from far out (identical at hub
  distance). window.__htTxScene keeps its v2 fields and gains per-corridor
  state() flows + pulse(corridorId).
- Corridor furniture: gold pole/ball marker + place label at each far
  end (Mead · Hoover Dam, CAISO NP15, Mid-Columbia, SP15), corridor name
  label at each midpoint, and a third view preset, "Corridor view",
  framing the region's longest line (camera far plane and zoom range
  raised accordingly). TX_SCENE_NOTE texts and the Transmission panel
  note updated to match.
- Verification (verify_txmerge3d.py; expected flows computed independently
  from the served energy_extra.js): local build and LIVE both pass on all
  three pages — scene present, tower/instance counts as above, every
  corridor's ni/dir/speed matches the data on the published day
  (2026-11-27: AZPS -1,930 MW into Palo Verde; BPAT +1,627 MW out of
  Mid-Columbia and into NP15 on the Intertie; CISO -5,231 MW into NP15 on
  Path 26), pulses move on every corridor (17-79 m per 1.2 s under
  SwiftShader's capped frame step), moving the POWER FLOW slider
  re-derives every corridor's flow for the new day, zero console errors.
  Screenshots: txmerge3d_check_local/, txmerge3d_check_live/ (the NP15
  live corridor-view screenshot timed out in the sandbox renderer; its hub
  view and all functional checks passed). Tile models had not arrived
  inside the sandbox check window on either build — the towers/pulses are
  plain scene objects and render regardless, as designed; tiles
  themselves are untouched by this change.
- Deploy path (unusual, recorded for honesty): the v3 build_site.py first
  reached hydrotwin-merged main inside the parallel XGBoost commit
  ca099395ee (that push uploaded the shared local file, which already
  carried this merge) and was deployed by its workflow run 48361171602
  (success). The final framing tweaks (corridor distance x1.45, elevation
  0.58, pulse-size cap) were then pushed as commit 5d3691b09e via
  push_txmerge3d.py and deployed by run 48365315582
  (deploy-hydrotwin-merged-aws-v2.yml, success 2026-12-09T18:02Z);
  live verification above ran against that final build.
