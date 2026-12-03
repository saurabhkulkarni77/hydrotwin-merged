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
