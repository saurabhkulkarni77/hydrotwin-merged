#!/usr/bin/env python3
"""Texas / ERCOT region for the merged HydroTwin Energy twin.

Builds a fourth energy region — ERCOT Texas (Trinity River) — with the
SAME 14-model roster, the SAME per-horizon (+1..+7 day) protocol and the
SAME evaluation as the shipped regions (validation selection on the last
20% of the training period, refit on the full training period, scored
once on a time-based holdout against persistence), by importing the
energy pipeline's own training code (HTE_WS/pipeline/pipeline.py) and
running its roster functions on a Texas frame. The three shipped
regions' data and numbers are never touched: this module writes only
energy/texas_data.js (+ build/texas_results.json for the record).

Texas feeds (all public, no API keys):
  Prices : ERCOT Historical DAM Load Zone and Hub Prices (EMIL
           NP4-180-ER, MIS report type 13060) — yearly zip archives of
           hourly day-ahead settlement point prices; HB_NORTH daily
           mean is the target. (The EIA ICE workbooks the other regions
           use carry no ERCOT product — verified file by file — so this
           region's price feed is ERCOT's own archive, the same source
           the EIA route would have republished.)
  Demand : EIA Hourly Electric Grid Monitor (EIA-930) six-month BALANCE
           files — ERCO "Demand (MW) (Adjusted)" hourly, averaged daily.
  Data   : Epoch AI AI Data Centers database (CC BY 4.0) — cumulative
  centers  operational IT power (MW) of the large AI data centers it
           tracks in Texas (13 facilities). A capacity proxy, NOT
           metered load: snapshots after the build date are projections
           and are excluded; the tracked total is zero until the first
           tracked facility reported operating capacity (May 2024).
  River  : USGS daily discharge, Trinity River gauges of the river
           twin's Trinity station reach (08057000 Trinity Rv at Dallas,
           08057410) via the pipeline's fetch_usgs.
  Soil   : NRCS SCAN Texas sites 2199 / 2200 / 2203 (SMS at -8 in) —
           the same Texas SCAN set as the project's earlier Texas
           frame — via the pipeline's fetch_nrcs.
  Weather: Open-Meteo archive at Dallas and Austin (the earlier Texas
           frame's points) via the pipeline's fetch_meteo. Snow enters
           as snowfall (snow7): Texas has no SNOTEL stations, so there
           is no SWE feature — the shared feature builder runs in its
           no-snow form (18 features) plus four Texas features (ERCOT
           demand lag / 7-day mean, data-center capacity level /
           90-day change) = 22 features.
  Gas    : EIA Henry Hub daily spot (the pipeline's fetch_henry_hub).

GCN note: the roster's graph network links the price regions, so its
Texas entry is trained in a four-region graph (the three shipped
regions prepared from their cached frames plus Texas) on the 18
features all four share. Only Texas's GCN scores are exported here;
the shipped regions keep their published three-region GCN numbers.

XGBoost note: XGBoost is NOT in the shipped roster. Here it is trained
once on the training origins (target: next-day signed-log price change)
purely to produce the gain-based feature-importance panel on the Texas
page, with every feature assigned to a named family.

Refresh pattern mirrors build/refresh_energy_data.py: every feed is
re-fetched live when its cache is missing or stale, and a failed or
implausible live fetch falls back to the bundled cache in
build/texas_inputs/ (derived series) and build/energy_inputs/
(pipeline raw caches) with a named warning.

Env: HTE_WS (energy workspace), MERGED_ROOT. Optional TEXAS_OUT to
redirect the texas_data.js output directory (testing).
"""
import importlib.util, io, json, os, sys, time, zipfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(os.environ.get("MERGED_ROOT", Path(__file__).resolve().parent.parent))
BUILD = ROOT / "build"
TXIN = BUILD / "texas_inputs"
WS = Path(os.environ.get("HTE_WS", Path.home() / "workspace" / "hydrotwin_energy"))
UA = {"User-Agent": "hydrotwin-energy-pipeline/1.0 (research; contact via repo)"}
FETCH_START = "2022-01-01"
HUB = "HB_NORTH"

REGION_NAME = "ERCOT Texas — Trinity River"
HUB_LABEL = ("ERCOT North hub (HB_NORTH) — day-ahead settlement point price, "
             "daily mean of hourly prices ($/MWh), from ERCOT's Historical "
             "DAM Load Zone and Hub Prices (NP4-180-ER)")
USGS_SITES = ["08057000", "08057410"]
SCAN_SITES = ["2199:TX:SCAN", "2200:TX:SCAN", "2203:TX:SCAN"]
WEATHER = [(32.78, -96.81), (30.27, -97.74)]
WEATHER_NAMES = ["Dallas, TX", "Austin, TX"]

LIMITATIONS = [
    "Price feed substitution, verified during the build: the EIA ICE "
    "day-ahead workbooks the other regions use do not contain any ERCOT "
    "product (checked file by file, 2023-2026), and ERCOT's own daily "
    "DAM archive retains only about a month, so this region's prices are "
    "ERCOT's Historical DAM Load Zone and Hub Prices (NP4-180-ER) — "
    "ERCOT's own yearly archive of the same day-ahead settlement point "
    "prices, daily mean of the hourly HB_NORTH values.",
    "The data-center series is a capacity proxy, not metered load: the "
    "cumulative operational IT power (MW) of the large AI data centers "
    "Epoch AI tracks in Texas (13 facilities, CC BY 4.0, estimated "
    "capacities). It reads zero until the first tracked facility "
    "reported operating capacity in May 2024, and Epoch snapshots dated "
    "after the build date (announced future capacity) are excluded.",
    "Texas has no SNOTEL stations, so this region has no snow water "
    "equivalent feature: the shared feature builder runs in its no-snow "
    "form (18 features), the snow family enters as Open-Meteo snowfall "
    "at Dallas and Austin (snow7), and four Texas features are added — "
    "ERCOT demand (EIA-930) lag and 7-day mean, and data-center "
    "capacity level and 90-day change — for 22 features in total.",
    "The graph convolutional network's Texas scores are trained in a "
    "four-region graph (the three shipped regions prepared from their "
    "cached frames, plus Texas) on the 18 features all four regions "
    "share; the shipped regions' published GCN scores come from the "
    "shipped three-region run and are unchanged.",
    "First pass: this region has no 3D scene page and no weekly, "
    "monthly or yearly outlook panels yet; its panel set is the daily "
    "forecast set (history, walk-forward, 7-day forecast, model "
    "statistics and compare, XGBoost feature importance, conditions, "
    "provenance) — the same daily core the other region pages carry.",
]

FAMILIES = [
    ("p_last", "EIA / ERCOT market data"), ("p_lag1", "EIA / ERCOT market data"),
    ("p_lag7", "EIA / ERCOT market data"), ("p_roll7", "EIA / ERCOT market data"),
    ("p_roll30", "EIA / ERCOT market data"),
    ("gas_lag1", "EIA / ERCOT market data"), ("gas_roll7", "EIA / ERCOT market data"),
    ("dem_lag1", "EIA / ERCOT market data"), ("dem_roll7", "EIA / ERCOT market data"),
    ("dc_mw", "Texas data centers (Epoch AI)"),
    ("dc_chg90", "Texas data centers (Epoch AI)"),
    ("flow7", "Trinity River (USGS)"), ("flow_anom", "Trinity River (USGS)"),
    ("snow7", "Snow (Open-Meteo snowfall)"),
    ("soil", "Soil moisture (NRCS SCAN)"), ("soil7", "Soil moisture (NRCS SCAN)"),
    ("temp7", "Temperature (Open-Meteo)"),
    ("precip7", "Precipitation (Open-Meteo)"),
    ("dow_sin", "Calendar"), ("dow_cos", "Calendar"),
    ("doy_sin", "Calendar"), ("doy_cos", "Calendar"),
]
FAMILY_OF = dict(FAMILIES)


def _load_pipeline():
    spec = importlib.util.spec_from_file_location(
        "epipe", WS / "pipeline" / "pipeline.py")
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    return P


def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=kw.pop("timeout", 180))
    r.raise_for_status()
    return r


# ---------------------------------------------------------------- ERCOT
def _ercot_year_frame(year, docid):
    """One yearly NP4-180-ER zip -> daily mean SPP for HB_NORTH/HB_HOUSTON."""
    import openpyxl
    raw = _get(f"https://www.ercot.com/misdownload/servlets/"
               f"mirDownload?doclookupId={docid}").content
    zf = zipfile.ZipFile(io.BytesIO(raw))
    names = [n for n in zf.namelist() if n.endswith(".xlsx")]
    assert names, f"ERCOT {year}: no xlsx inside the yearly zip"
    agg = {}
    for name in names:
        wb = openpyxl.load_workbook(io.BytesIO(zf.read(name)),
                                    read_only=True, data_only=True)
        for ws in wb.worksheets:  # one sheet per month inside the workbook
            for row in ws.iter_rows(min_row=2, values_only=True):
                sp, val = row[3], row[4]
                if sp not in ("HB_NORTH", "HB_HOUSTON") or val is None:
                    continue
                d = pd.Timestamp(row[0]).normalize()
                a = agg.setdefault((d, sp), [0.0, 0])
                a[0] += float(val); a[1] += 1
        wb.close()
    recs = [dict(date=d, hub=sp, price=s / n, hours=n)
            for (d, sp), (s, n) in agg.items()]
    return pd.DataFrame(recs)


def fetch_ercot_prices():
    """Daily HB_NORTH (and HB_HOUSTON) DAM prices with per-year live
    refresh + derived-cache fallback (build/texas_inputs/)."""
    TXIN.mkdir(parents=True, exist_ok=True)
    cache = TXIN / "ercot_hub_daily.csv"
    cached = None
    if cache.exists():
        cached = pd.read_csv(cache, parse_dates=["date"])
    docs = {}
    try:
        js = _get("https://www.ercot.com/misapp/servlets/"
                  "IceDocListJsonWS?reportTypeId=13060", timeout=60).json()
        for item in js["ListDocsByRptTypeRes"]["DocumentList"]:
            doc = item["Document"]
            yr = int(doc["FriendlyName"].rsplit("_", 1)[1])
            docs[yr] = doc["DocID"]
    except Exception as e:
        print(f"::warning::ERCOT doc list failed ({e}); using cached years")
    frames = []
    this_year = date.today().year
    for yr in range(2022, this_year + 1):
        fresh = None
        if yr in docs:
            try:
                fresh = _ercot_year_frame(yr, docs[yr])
                if fresh is None or fresh.empty:
                    fresh = None
            except Exception as e:
                print(f"::warning::ERCOT {yr} live fetch failed ({e}); "
                      f"keeping cached rows for {yr}")
        if fresh is not None:
            frames.append(fresh)
        elif cached is not None:
            part = cached[cached["date"].dt.year == yr]
            if not part.empty:
                frames.append(part)
    assert frames, "ERCOT prices: no live or cached data for any year"
    out = (pd.concat(frames, ignore_index=True)
             .drop_duplicates(subset=["date", "hub"], keep="last")
             .sort_values(["hub", "date"]))
    out.to_csv(cache, index=False)
    piv = out.pivot(index="date", columns="hub", values="price")
    return piv[HUB].sort_index(), piv.get("HB_HOUSTON")


# ---------------------------------------------------------------- EIA-930
def _eia930_half(year, half):
    fn = f"EIA930_BALANCE_{year}_{half}.csv"
    url = f"https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/{fn}"
    parts = []
    raw = _get(url, timeout=600).content
    for chunk in pd.read_csv(
            io.BytesIO(raw),
            usecols=["Balancing Authority", "Data Date",
                     "Demand (MW) (Adjusted)",
                     "Total Interchange (MW) (Adjusted)"],
            chunksize=200_000, low_memory=False):
        part = chunk[chunk["Balancing Authority"] == "ERCO"]
        if not part.empty:
            parts.append(part)
    del raw
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True)
    df["date"] = pd.to_datetime(df["Data Date"]).dt.normalize()
    g = df.groupby("date")
    return pd.DataFrame({
        "demand_mw": g["Demand (MW) (Adjusted)"].mean(),
        "demand_max_mw": g["Demand (MW) (Adjusted)"].max(),
        "interchange_mw": g["Total Interchange (MW) (Adjusted)"].mean()})


def fetch_eia930_erco():
    """Daily ERCO demand (EIA-930 adjusted) — live refresh of the two
    most recent half-year files, older halves from the derived cache."""
    TXIN.mkdir(parents=True, exist_ok=True)
    cache = TXIN / "eia930_erco_daily.csv"
    cached = None
    if cache.exists():
        cached = pd.read_csv(cache, parse_dates=["date"]).set_index("date")
    today = pd.Timestamp(date.today())
    halves = []
    y, h = today.year, ("Jan_Jun" if today.month <= 6 else "Jul_Dec")
    halves.append((y, h))
    halves.append((y, "Jan_Jun") if h == "Jul_Dec" else (y - 1, "Jul_Dec"))
    # Cold-cache backfill: fetch every half from 2022 on that the cache
    # does not already cover; the two most recent halves always refresh.
    all_halves = []
    for yy in range(2022, today.year + 1):
        for hh in ("Jan_Jun", "Jul_Dec"):
            start = pd.Timestamp(yy, 1 if hh == "Jan_Jun" else 7, 1)
            if start <= today:
                all_halves.append((yy, hh))
    recent = set(map(tuple, halves))
    merged = cached
    for yr, half in all_halves:
        if (yr, half) not in recent and merged is not None:
            start = pd.Timestamp(yr, 1 if half == "Jan_Jun" else 7, 1)
            stop = start + pd.DateOffset(months=6)
            have = merged.loc[(merged.index >= start)
                              & (merged.index < stop)]
            if len(have) >= 150:
                continue  # already covered by the cache
        try:
            fresh = _eia930_half(yr, half)
            if fresh.empty:
                raise RuntimeError("no ERCO rows")
            merged = fresh if merged is None else (
                fresh.combine_first(merged))
            print(f"EIA-930 {yr} {half}: refreshed "
                  f"({len(fresh)} days)")
        except Exception as e:
            print(f"::warning::EIA-930 {yr} {half} live fetch failed "
                  f"({e}); keeping cached rows")
    assert merged is not None and len(merged) > 300, \
        "EIA-930 ERCO demand: no usable data"
    merged = merged.sort_index()
    merged.to_csv(cache, index_label="date")
    return merged


# ---------------------------------------------------------------- Epoch AI
def fetch_epoch_tx(today=None):
    """Cumulative operational IT power (MW) of Epoch AI's tracked large
    AI data centers in Texas. Live download with derived-cache fallback;
    snapshots dated after `today` are projections and excluded."""
    TXIN.mkdir(parents=True, exist_ok=True)
    cache = TXIN / "epoch_tx_datacenter_daily.csv"
    today = pd.Timestamp(today or date.today())
    s = None
    try:
        raw = _get("https://epoch.ai/data/data_centers/"
                   "data_centers.zip").content
        zf = zipfile.ZipFile(io.BytesIO(raw))
        dc = pd.read_csv(io.BytesIO(zf.read("data_centers.csv")))
        tl = pd.read_csv(io.BytesIO(zf.read("data_center_timelines.csv")))
        tx_names = set(dc.loc[dc["Address"].str.contains(", TX ",
                                                         na=False), "Name"])
        tl = tl[tl["Data center"].isin(tx_names)].copy()
        tl["Date"] = pd.to_datetime(tl["Date"])
        tl = tl[tl["Date"] <= today]
        idx = pd.date_range(FETCH_START, today, freq="D")
        total = pd.Series(0.0, index=idx)
        for _name, grp in tl.groupby("Data center"):
            g = grp.sort_values("Date").drop_duplicates("Date", keep="last")
            fac = g.set_index("Date")["IT power (MW)"].reindex(
                idx, method="ffill").fillna(0.0)
            total = total + fac
        s = total.rename("dc_mw")
        pd.DataFrame({"date": s.index, "dc_mw": s.values}).to_csv(
            cache, index=False)
        print(f"Epoch AI Texas data centers: {len(tx_names)} facilities, "
              f"latest tracked total {float(s.iloc[-1]):.0f} MW")
    except Exception as e:
        print(f"::warning::Epoch AI live fetch failed ({e}); "
              f"using cached series")
        if cache.exists():
            c = pd.read_csv(cache, parse_dates=["date"]).set_index("date")
            s = c["dc_mw"]
    assert s is not None and len(s) > 300, "Epoch TX series unavailable"
    return s


# ---------------------------------------------------------------- frame
def _refresh_stale(P, files_dates):
    """Move pipeline raw caches whose last date is stale aside (to
    <name>.stalebak) so the pipeline fetchers re-pull them live — they
    only fetch missing files. The backup is restored if the live fetch
    then fails, so a network error can never destroy a usable cache."""
    end = pd.Timestamp(P.END)
    for path, col in files_dates:
        try:
            if not path.exists():
                continue
            d = pd.read_csv(path, usecols=["date"], parse_dates=["date"])
            if len(d) and (end - d["date"].max()).days > 14:
                bak = path.with_name(path.name + ".stalebak")
                if bak.exists():
                    bak.unlink()
                path.rename(bak)
                print(f"stale cache set aside for live refetch: "
                      f"{path.name}")
        except Exception as e:
            print(f"::warning::staleness check failed for {path.name} ({e})")


def _restore_bak(path):
    bak = path.with_name(path.name + ".stalebak")
    if bak.exists() and not path.exists():
        bak.rename(path)
        print(f"  restored cached file after failed refetch: {path.name}")
        return True
    return False


def build_texas_frame(P):
    idx = pd.date_range(FETCH_START, P.END, freq="D")
    F = pd.DataFrame(index=idx)
    price, _houston = fetch_ercot_prices()
    F["price"] = price.reindex(idx)
    gas = P.fetch_henry_hub()
    if gas.last_valid_index() is not None and \
            (idx[-1] - gas.last_valid_index()).days > 10:
        # fetch_henry_hub only downloads a missing file; set a stale
        # one aside and re-pull (backup restored if the pull fails).
        fn = P.RAW / "henryhub.xls"
        bak = fn.with_name(fn.name + ".stalebak")
        if bak.exists():
            bak.unlink()
        fn.rename(bak)
        try:
            fresh = P.fetch_henry_hub()
            if fresh.last_valid_index() is not None and \
                    fresh.last_valid_index() >= gas.last_valid_index():
                gas = fresh
                print("Henry Hub cache refreshed live")
            else:
                raise RuntimeError("refreshed series is not newer")
        except Exception as e:
            print(f"::warning::Henry Hub refresh failed ({e}); "
                  f"restoring cached file")
            _restore_bak(fn)
            gas = P.fetch_henry_hub()
    F["gas"] = gas.reindex(idx).ffill(limit=5)
    raw = P.RAW
    stale = [(raw / f"usgs_{s}.csv", "date") for s in USGS_SITES]
    stale += [(raw / f"nrcs_{t.replace(':', '_')}.csv", "date")
              for t in SCAN_SITES]
    stale += [(raw / f"meteo_{abs(a):.2f}_{abs(o):.2f}.csv", "date")
              for a, o in WEATHER]
    _refresh_stale(P, stale)
    flows, gauge_names = [], []
    for site in USGS_SITES:
        fn = raw / f"usgs_{site}.csv"
        try:
            s, nm = P.fetch_usgs(site)
        except Exception as e:
            print(f"  USGS {site}: live fetch failed ({e})")
            if _restore_bak(fn):
                s, nm = P.fetch_usgs(site)
            else:
                continue
        s = s.reindex(idx)
        if s.notna().sum() < 300:
            print(f"  USGS {site}: only {int(s.notna().sum())} daily "
                  f"values — gauge skipped")
            continue
        flows.append(s); gauge_names.append(f"USGS {site} — {nm}")
    assert flows, "no usable USGS gauge for Texas"
    F["flow"] = pd.concat(flows, axis=1).mean(axis=1)
    F["swe"] = np.nan
    soils = [P.fetch_nrcs(t, "SMS:-8:value", "soil").reindex(idx)
             for t in SCAN_SITES]
    if all(s.notna().sum() < 300 for s in soils):
        for t in SCAN_SITES:
            _restore_bak(raw / f"nrcs_{t.replace(':', '_')}.csv")
        soils = [P.fetch_nrcs(t, "SMS:-8:value", "soil").reindex(idx)
                 for t in SCAN_SITES]
    assert any(s.notna().sum() >= 300 for s in soils), \
        "no usable NRCS SCAN soil series for Texas"
    F["soil"] = pd.concat(soils, axis=1).mean(axis=1)
    mets = []
    for a, o in WEATHER:
        tag = f"{abs(a):.2f}_{abs(o):.2f}"
        try:
            mets.append(P.fetch_meteo(a, o, tag))
        except Exception as e:
            print(f"  meteo {tag}: live fetch failed ({e})")
            if _restore_bak(raw / f"meteo_{tag}.csv"):
                mets.append(P.fetch_meteo(a, o, tag))
            else:
                raise
    F["precip"] = pd.concat([m["precip"].reindex(idx) for m in mets],
                             axis=1).mean(axis=1)
    F["temp"] = pd.concat([m["temp"].reindex(idx) for m in mets],
                          axis=1).mean(axis=1)
    F["snowfall"] = pd.concat([m["snowfall"].reindex(idx) for m in mets],
                              axis=1).mean(axis=1)
    dem = fetch_eia930_erco()
    F["demand"] = dem["demand_mw"].reindex(idx)
    F["demand_max"] = dem["demand_max_mw"].reindex(idx)
    F["interchange"] = dem["interchange_mw"].reindex(idx)
    F["dc"] = fetch_epoch_tx().reindex(idx)
    return F, gauge_names


def make_features_tx(P, F, orig_mf=None):
    """The pipeline's own feature builder in its no-snow form (18
    features) plus the four Texas features = 22. orig_mf is the
    pipeline's unpatched make_features (passed in by _prepare_with,
    since the patched module attribute would recurse)."""
    mf = orig_mf or P.make_features
    X = mf(F, has_snow=False)
    dem = F["demand"]
    X["dem_lag1"] = dem.shift(1)
    X["dem_roll7"] = dem.shift(1).rolling(7).mean()
    X["dc_mw"] = F["dc"]
    X["dc_chg90"] = F["dc"] - F["dc"].shift(90)
    return X


def _prepare_with(P, rid, cfg, F, feature_fn):
    """P.prepare_region with P.make_features temporarily replaced —
    feature_fn(F, orig_make_features) builds the feature matrix; the
    split/origin/target construction is the pipeline's own, untouched."""
    orig = P.make_features
    P.make_features = lambda F_, has_snow: feature_fn(F_, orig)
    try:
        return P.prepare_region(rid, cfg, F)
    finally:
        P.make_features = orig


# ---------------------------------------------------------------- XGBoost
def _import_xgboost():
    """Import XGBoost, installing it into the current environment if
    the deploy image lacks it. The merged deploy workflow's pip line
    predates this region and cannot be amended from here (the GitHub
    credential has no `workflow` scope — verified: the API refuses
    workflow-file writes), so the Texas step guarantees its own
    dependency the first time it runs somewhere new."""
    try:
        import xgboost
        return xgboost
    except ImportError:
        import subprocess
        print("xgboost not present; installing it for the Texas "
              "feature-importance step")
        subprocess.run([sys.executable, "-m", "pip", "install",
                        "--quiet", "xgboost"], check=True)
        import xgboost
        return xgboost


def xgb_importance(P, D):
    """Train XGBoost on the training origins (target: next-day
    signed-log price change, the pipeline's h=1 delta) and return its
    gain-based feature importance with family assignments. XGBoost is
    not a roster model here — this panel is its only role."""
    XGBRegressor = _import_xgboost().XGBRegressor
    hd = D["horizons"][1]
    tr = hd["tr_pos"]
    Xtr = D["Xv"][tr]
    ytr = hd["delta"][tr]
    ok = np.isfinite(ytr)
    model = XGBRegressor(
        n_estimators=600, max_depth=4, learning_rate=0.05,
        subsample=0.9, colsample_bytree=0.9, random_state=P.SEED,
        n_jobs=3)
    model.fit(Xtr[ok], ytr[ok])
    gain = model.get_booster().get_score(importance_type="gain")
    # fitted on a bare numpy array, the booster keys its scores f0..fN
    gain = {D["feats"][int(k[1:])]: v for k, v in gain.items()
            if k.startswith("f") and k[1:].isdigit()}
    total = sum(gain.values()) or 1.0
    feats = []
    for f in D["feats"]:
        feats.append(dict(
            feature=f, family=FAMILY_OF.get(f, "Other"),
            gain_pct=round(100.0 * float(gain.get(f, 0.0)) / total, 2)))
    feats.sort(key=lambda r: -r["gain_pct"])
    fams = {}
    for r in feats:
        fams[r["family"]] = fams.get(r["family"], 0.0) + r["gain_pct"]
    fam_rows = [dict(family=k, gain_pct=round(v, 2))
                for k, v in sorted(fams.items(), key=lambda kv: -kv[1])]
    return dict(
        model="XGBoost (XGBRegressor, 600 trees, depth 4)",
        target=("next-day signed-log price change of the ERCOT HB_NORTH "
                "day-ahead price (the pipeline's +1 day target)"),
        trained_on=(f"{int(ok.sum())} training origins "
                    f"({str(D['train_idx'][0].date())} to "
                    f"{str(D['train_idx'][-1].date())})"),
        importance_type="gain (total loss reduction), % of total gain",
        features=feats, families=fam_rows)


# ---------------------------------------------------------------- run
def run(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    P = _load_pipeline()
    cfg_tx = dict(name=REGION_NAME, snotel=[], scan=SCAN_SITES,
                  extra_limitations=LIMITATIONS)
    print("=== Texas frame ===")
    F, gauge_names = build_texas_frame(P)
    print(f"  price rows={int(F['price'].notna().sum())} "
          f"demand rows={int(F['demand'].notna().sum())} "
          f"dc latest={float(F['dc'].iloc[-1]):.0f} MW")

    # ---- Texas D on the 22-feature set; roster minus GCN first
    D = _prepare_with(P, "texas", cfg_tx, F,
                      lambda F_, orig: make_features_tx(P, F_, orig))
    print(f"  origins={len(D['origins'])} train={len(D['train_idx'])} "
          f"holdout={len(D['hold_idx'])} from {D['split'].date()}")
    P.roster_region(D)

    # ---- GCN in a four-region graph on the shared 18 features
    print("=== GCN four-region graph (shared 18 features) ===")
    ice = P.fetch_ice_prices()
    gas = P.fetch_henry_hub()
    common = lambda F_, orig: orig(F_, has_snow=False)
    Ds = {}
    for rid, cfg in P.REGIONS.items():
        Fr, _gn = P.build_region_frame(cfg, ice, gas)
        Ds[rid] = _prepare_with(P, rid, cfg, Fr, common)
    D18 = _prepare_with(P, "texas", cfg_tx, F, common)
    # prepare_region leaves D["roster"] as None until roster_region
    # runs; run_gcn writes into it, so stub it for every node (only
    # Texas's GCN entries are read back out).
    for Dx in list(Ds.values()) + [D18]:
        Dx["roster"] = {h: {} for h in range(1, 8)}
    Ds["texas"] = D18
    try:
        P.run_gcn(Ds)
        # D18's origin set differs slightly from D's (the feature NaN
        # patterns differ between the 18- and 22-feature matrices), so
        # the GCN holdout predictions are realigned to D's own holdout
        # origins by origin date before copying; origins the 18-feature
        # run lacks get NaN, which the pipeline's evaluate() masks.
        for h in range(1, 8):
            e18 = D18["roster"][h].get("gcn")
            if not e18 or e18.get("status") != "ok" \
                    or e18.get("pred") is None:
                continue
            src = {D18["origins"].index[p]: v for p, v in
                   zip(D18["horizons"][h]["ho_pos"], e18["pred"])}
            e = dict(e18)
            e["pred"] = np.array(
                [src.get(D["origins"].index[p], np.nan)
                 for p in D["horizons"][h]["ho_pos"]], dtype=float)
            D["roster"][h]["gcn"] = e
        D["gcn_adjacency"] = D18.get("gcn_adjacency")
        if "gcn" in D18.get("forecasters", {}):
            same_last = (D18["origins"].index.max()
                         == D["origins"].index.max())
            if same_last:
                D["forecasters"]["gcn"] = D18["forecasters"]["gcn"]
            else:
                print("  GCN forecast origin differs between feature "
                      "sets; issued-forecast fallback applies")
    except Exception as e:
        print(f"  GCN four-region run failed ({e}); marking failed")
        P._fail(D, ["gcn"], e)

    res, X = P.finalize_region(D)

    # ---- XGBoost feature importance
    imp = xgb_importance(P, D)

    # ---- assemble the export (same shape as pipeline main()'s region
    # export, plus Texas extras)
    lo = F["price"].first_valid_index(); hi = F["price"].last_valid_index()
    o = pd.Timestamp(res["forecast_origin"])
    flow_disp = F["flow"].interpolate(limit=14).ffill(limit=3)
    latest = dict(
        last_price=round(float(F["price"].loc[hi]), 2),
        last_price_date=str(hi.date()),
        flow_cfs=round(float(flow_disp.loc[o]), 1),
        flow_anom_pct=round(float(X["flow_anom"].loc[o]) * 100, 1),
        soil_pct=round(float(F["soil"].ffill(limit=5).loc[o]), 1),
        gas_usd=round(float(F["gas"].loc[o]), 3),
        precip7_mm=round(float(X["precip7"].loc[o]), 1),
        temp7_c=round(float(X["temp7"].loc[o]), 1),
        demand_mw=round(float(F["demand"].loc[o]), 0),
        dc_mw=round(float(F["dc"].loc[o]), 0))
    backtest = {}
    for h in range(1, 8):
        hd = D["horizons"][h]
        chosen = res["horizons"][h]["chosen"]
        e = D["roster"][h].get(chosen, {})
        if e.get("status") == "ok" and e.get("pred") is not None:
            ho = hd["ho_pos"]
            backtest[str(h)] = dict(
                model=chosen,
                dates=[str(D["origins"].index[p].date()) for p in ho],
                actual=[round(float(v), 2) for v in hd["yv"][ho]],
                pred=[round(float(v), 2) for v in e["pred"]],
                pers=[round(float(v), 2) for v in D["p_last"][ho]])
    region = dict(
        id="texas", name=REGION_NAME, hub=HUB_LABEL,
        price_rows=int(F["price"].notna().sum()),
        price_range=[str(lo.date()), str(hi.date())],
        history=[dict(d=str(i.date()), v=round(float(v), 2))
                 for i, v in F["price"].dropna().items()],
        latest=latest,
        sparks=dict(flow=P.spark(F["flow"]), soil=P.spark(F["soil"]),
                    gas=P.spark(F["gas"]), demand=P.spark(F["demand"]),
                    dc=P.spark(F["dc"])),
        forecast_origin=res["forecast_origin"], forecast=res["forecast"],
        features=res["features"], features_last=res["features_last"],
        metrics={str(h): dict(
            mae=round(res["horizons"][h]["model"]["mae"], 2),
            rmse=round(res["horizons"][h]["model"]["rmse"], 2),
            r2=round(res["horizons"][h]["model"]["r2"], 3),
            n=res["horizons"][h]["model"]["n"],
            pers_mae=round(res["horizons"][h]["persistence"]["mae"], 2),
            pers_rmse=round(res["horizons"][h]["persistence"]["rmse"], 2),
            skill_pct=round(res["horizons"][h]["skill_pct"], 1),
            ridge_mae=round(res["horizons"][h]["ridge"]["mae"], 2),
            chosen=res["horizons"][h]["chosen"],
            val_mae=res["horizons"][h]["val_mae"],
            models=res["horizons"][h]["models"],
            resid_sigma=round(res["horizons"][h]["resid_sigma"], 2))
            for h in range(1, 8)},
        roster=res["roster"], gcn_adjacency=res.get("gcn_adjacency"),
        n_origins=res["n_origins"], train_origins=res["train_origins"],
        holdout_origins=res["holdout_origins"],
        holdout_start=res["holdout_start"],
        stations=dict(usgs=gauge_names, snotel=[], scan=SCAN_SITES,
                      weather=WEATHER_NAMES),
        weights={str(h): res["weights"][h] for h in range(1, 8)},
        limitations=LIMITATIONS,
        backtest=backtest,
        xgb_importance=imp,
        provenance=dict(
            price=("ERCOT Historical DAM Load Zone and Hub Prices "
                   "(NP4-180-ER, MIS report 13060), HB_NORTH hourly "
                   "day-ahead SPP averaged to daily, "
                   f"{str(lo.date())} to {str(hi.date())}"),
            demand=("EIA-930 Hourly Electric Grid Monitor six-month "
                    "BALANCE files, ERCO Demand (MW) (Adjusted), hourly "
                    "averaged to daily"),
            datacenters=("Epoch AI AI Data Centers database (CC BY "
                         "4.0): cumulative operational IT power of its "
                         "13 tracked Texas facilities; estimates, not "
                         "metered load"),
            river=("USGS NWIS daily discharge: "
                   + "; ".join(gauge_names)),
            soil=("NRCS SCAN SMS at -8 in, Texas sites "
                  + ", ".join(SCAN_SITES)),
            weather=("Open-Meteo archive daily precipitation, mean "
                     "temperature and snowfall at "
                     + " and ".join(WEATHER_NAMES)),
            gas="EIA Henry Hub daily spot price"),
        build_meta=dict(
            generated_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            generator="build/texas_pipeline.py (merged build)",
            feature_count=len(res["features"])))
    (out_dir / "texas_data.js").write_text(
        "window.HTE_TEXAS = " + json.dumps(region) + ";\n")
    (BUILD / "texas_results.json").write_text(json.dumps(
        {k: region[k] for k in ("name", "hub", "price_rows", "price_range",
                                "metrics", "n_origins", "holdout_start",
                                "forecast_origin", "forecast", "latest",
                                "features", "xgb_importance",
                                "build_meta")}, indent=1))
    print(f"  texas_data.js written to {out_dir} "
          f"(origins={res['n_origins']}, holdout from "
          f"{res['holdout_start']})")
    for h in (1, 7):
        m = region["metrics"][str(h)]
        print(f"  h={h}: chosen={m['chosen']} MAE {m['mae']} vs "
              f"persistence {m['pers_mae']} (skill {m['skill_pct']}%)")
    return region


def main():
    out = Path(os.environ.get(
        "TEXAS_OUT", ROOT / "site" / "energy"))
    run(out)


if __name__ == "__main__":
    main()
