#!/usr/bin/env python3
"""Assemble the merged HydroTwin + HydroTwin Energy site.

- River side: fresh hydrotwin-site@main tree copied verbatim.
- Energy side: region pages + hub generated here; every number on them is
  rendered at runtime from the energy project's own data files
  (energy/data.js = shipped HTE_DATA snapshot; energy/energy_extra.js =
  backtest/diagnostics computed by gen_energy_extra.py from the pipeline).
- Index: the river station panel gains an 'Energy price regions' group and
  the header gains an Energy link. Nothing else in the river tree changes.
"""
import json, re, shutil
from pathlib import Path

import os
ROOT = Path(os.environ.get("MERGED_ROOT", Path.home() / "workspace" / "hydrotwin_merged"))
RIVER = Path(os.environ.get("MERGED_RIVER_SRC", ROOT / "river_src" / "hydrotwin-site-main"))
SITE = ROOT / "site"
BUILD = ROOT / "build"
ENERGY_WS = Path(os.environ.get("HTE_WS", Path.home() / "workspace" / "hydrotwin_energy"))


def _reconcile_energy_ws():
    """Fill gaps in the energy workspace (HTE_WS) from inputs bundled in this
    repo under build/energy_inputs/.

    Why: the hydrotwin-energy GitHub repo does not contain site/data.js (the
    shipped snapshot this script copies into energy/data.js) — it exists only
    in the local workspace. A copy is bundled here. Only files MISSING in the
    workspace are copied; existing files are never overwritten. (In the
    Actions workflow gen_energy_extra.py runs first and already reconciles,
    so this is a no-op there; it keeps build_site.py runnable standalone.)
    """
    bundled = ROOT / "build" / "energy_inputs"
    if not bundled.is_dir():
        return
    copied = 0
    src = bundled / "site" / "data.js"
    dst = ENERGY_WS / "site" / "data.js"
    if src.is_file() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    src_data = bundled / "data"
    if src_data.is_dir():
        for f in sorted(src_data.rglob("*")):
            if f.is_file():
                d = ENERGY_WS / "data" / f.relative_to(src_data)
                if not d.exists():
                    d.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, d)
                    copied += 1
    if copied:
        print(f"energy workspace reconciled from bundled inputs: "
              f"{copied} file(s) copied into {ENERGY_WS}")

# The shared panel CSS lives in the river station pages themselves (ht-statsview).
def _statsview_css():
    page = (RIVER / "stations" / "USGS-01463500.html").read_text()
    m = re.search(r"/\* ht-statsview v1 \*/(.*?)</style>", page, re.S)
    assert m, "ht-statsview CSS block not found in river station page"
    return m.group(1)


def _river_css_block(marker, src="stations/USGS-01463500.html"):
    """One <style> block of a river page, verbatim, found by a marker string.
    The energy pages reuse the river twin's own panel/button CSS blocks
    (lazypanels bar, htc3 data-chart chrome, clusters legend, 3D scene
    chrome) extracted from the river pages at build time, exactly like the
    ht-statsview block above — never retyped here."""
    page = (RIVER / src).read_text()
    for m in re.finditer(r"<style>(.*?)</style>", page, re.S):
        if marker in m.group(1):
            return m.group(1)
    raise AssertionError(f"river CSS block {marker!r} not found in {src}")


CSS = _statsview_css()
# River-verbatim blocks: the panel toggle bar (ht-lazypanels), the 3D data
# charts chrome (#htc3-root), the same chrome re-scoped to the forecast
# surface panel's root (#htsfc-root — identical declarations, second scope
# because a page cannot repeat an id), and the clusters panel (#htclusters-root).
HTC3_CSS = _river_css_block("#htc3-root .htc3-ctl")
EXTRA_CSS = (
    _river_css_block("/* ht-lazypanels v1 */")
    + HTC3_CSS
    + HTC3_CSS.replace("#htc3-root", "#htsfc-root")
    + _river_css_block("#htclusters-root .htclusters-h")
    + """
a.hts-navbtn.on{background:#23466E}
""")
# River 3D scene chrome (hud / links / status / attr), verbatim from the
# river station 3D page's first style block.
SCENE_CSS = _river_css_block("height:100%;overflow:hidden",
                             src="stations/USGS-01463500-3d.html")
# River PANELS bar (ht-lazypanels), verbatim from the river 3D page: the
# energy scene pages carry the same bottom bar in its 3D placement
# (#htlp-bar.htlp-bar3d), with energy panel buttons.
LAZYPANELS_CSS = _river_css_block("/* ht-lazypanels v1 */",
                                  src="stations/USGS-01463500-3d.html")

# Real hub geography for the 3D scene pages. elev/geoid are approximate site
# values used ONLY to seat the tile scene at local ground level (the same
# role REFE + GEOID18 play on the river 3D pages); they are not data.
HUB_GEO = {
    "palo": dict(lat=33.3886, lon=-112.8617, elev=290, geoid=-33.4,
                 place="Palo Verde Nuclear Generating Station, Wintersburg, Arizona",
                 note="The Palo Verde hub is named for this switchyard: the largest "
                      "generating station in the US, whose output anchors Southwest "
                      "day-ahead prices."),
    "np15": dict(lat=38.5816, lon=-121.4944, elev=10, geoid=-31.8,
                 place="Sacramento, California",
                 note="NP15 is a virtual trading hub — an average of generator nodes "
                      "across Northern California, with no single physical site. The "
                      "scene is placed at Sacramento, the region's load centre, beside "
                      "the Sacramento River gauges this twin's features draw on."),
    "midc": dict(lat=45.5946, lon=-121.1787, elev=35, geoid=-22.8,
                 place="The Dalles, Oregon — Columbia River",
                 note="The Mid-Columbia hub trades around the Columbia River dams; "
                      "this scene sits at The Dalles, the same reach as river station "
                      "USGS 14105700 (Columbia River at The Dalles) in this twin."),
}


# Per-region sentence for the 3D scene pages describing the transmission
# towers drawn there (ht-energy-scene v2). The corridors named are the
# TX_CORRIDORS of gen_energy_extra.py that touch each hub.
TX_SCENE_NOTE = {
    "palo": "Lattice transmission towers run from the hub along the real "
            "West of River (Path 46) corridor all the way to Mead and "
            "Hoover Dam on the Colorado River, and pulses travel their "
            "conductors with the day's Arizona Public Service net "
            "interchange (EIA-930): gold flows out of the hub on exporting "
            "days, cyan flows in on importing days, faster when the "
            "interchange is larger. Step days with the POWER FLOW controls "
            "below, and use Corridor view to take in the whole line.",
    "np15": "Lattice transmission towers run from Sacramento along the "
            "real corridors — the California Oregon Intertie north all "
            "the way to Mid-Columbia and Path 26 south toward SP15 — and "
            "each corridor carries its own flow: the Intertie's pulses "
            "follow Bonneville Power's net interchange and Path 26's "
            "follow the California ISO's (EIA-930). Gold flows out of a "
            "hub on exporting days, cyan flows in on importing days, "
            "faster when the interchange is larger. Step days with the "
            "POWER FLOW controls below, and use Corridor view to take in "
            "the whole lines.",
    "midc": "Lattice transmission towers run from The Dalles along the "
            "real California Oregon Intertie all the way south to CAISO "
            "NP15 in California, and pulses travel their conductors with "
            "the day's Bonneville Power net interchange (EIA-930): gold "
            "flows out of the hub on exporting days, cyan flows in on "
            "importing days, faster when the interchange is larger. Step "
            "days with the POWER FLOW controls below, and use Corridor "
            "view to take in the whole line.",
}


def _ion_token():
    """The Cesium Ion client token the river 3D pages themselves ship with
    (asset 2275207, Google Photorealistic 3D Tiles) — copied from the river
    source so the energy scene pages use the project's own public token."""
    page = (RIVER / "stations" / "USGS-01463500-3d.html").read_text()
    m = re.search(r"HT_T3_TOKEN\s*=\s*'([^']+)'", page)
    assert m, "Ion token not found in river 3D page"
    return m.group(1)

REGIONS = [("palo", "Palo Verde"), ("np15", "CAISO NP15"), ("midc", "Mid-Columbia")]

def region_page(rid):
    others = "".join(
        f'<a class="hts-navbtn" href="{o}.html">{n}</a>' for o, n in REGIONS if o != rid)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Energy region · HydroTwin (merged twin)</title>
<style>/* ht-statsview v1 (shared with the river station pages) */
{CSS}
{EXTRA_CSS}</style></head>
<body><div class="hts-wrap">
  <header class="hts-header">
    <div class="hts-title">
      <h1 id="rg-name">Loading…</h1>
      <div class="hts-sub" id="rg-hub"></div>
      <div class="hts-sub2">Wholesale electricity price twin — same panel set as the river station pages, driven by the HydroTwin Energy models (the full shared roster per horizon, selected on validation, scored on a time based holdout against persistence).</div>
      <span class="hts-span" id="rg-span"></span>
    </div>
    <nav class="hts-nav">
      <a class="hts-navbtn" href="../index.html">← River map</a>
      <a class="hts-navbtn" href="index.html">Energy regions</a>
      {others}
      <a class="hts-navbtn" href="{rid}-3d.html">3D scene</a>
      <a class="hts-navbtn" href="../mlops.html">MLOps</a>
    </nav>
  </header>

  <section class="hts-cards" id="rg-cards" aria-label="Region statistics"></section>

  <section class="hts-sec htlp-off" id="hts-sec-terrain">
    <h2>3D terrain — this hub in photorealistic 3D</h2>
    <p class="hts-note">The same Google Photorealistic 3D Tiles terrain the river 3D pages use (Three.js + the NASA AMMOS tile renderer, Cesium ion), seated at this hub's real geography: {HUB_GEO[rid]["place"]} · {HUB_GEO[rid]["lat"]:.4f}° N, {abs(HUB_GEO[rid]["lon"]):.4f}° W — with a gold pin on the hub and this region's live price summary, lattice transmission towers leaving the hub along its real corridor with power flow animated from the day's EIA-930 net interchange, and Enter VR on a headset. <a href="{rid}-3d.html" style="color:#8FC1F2">Open the 3D terrain scene →</a></p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-hydro">
    <h2>Price history</h2>
    <div class="hts-ctl"><button id="btn-hist-1y">Last 365 days</button><button id="btn-hist-all">Full record</button></div>
    <canvas id="cv-history" class="hts-cv" width="1320" height="250"></canvas>
    <p class="hts-note">Daily day-ahead price for this hub over the full record held by the energy twin. The shaded span is the time based holdout: origins the shipped metrics were scored on, never used in training.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-moving">
    <h2>Moving forecast — holdout walk-forward</h2>
    <div class="hts-ctl">
      <button id="mv-play">▶ Play</button><button id="mv-prev">◀ Step</button><button id="mv-next">Step ▶</button>
      <label>Horizon <select id="mv-h"><option>1</option><option>2</option><option>3</option><option selected>4</option><option>5</option><option>6</option><option>7</option></select> days</label>
    </div>
    <canvas id="cv-moving" class="hts-cv" width="1320" height="300"></canvas>
    <p class="hts-note" id="mv-read"></p>
    <p class="hts-note">Blue: observed prices up to the forecast origin. Green: the model forecast issued at that origin (the model selected per horizon on validation, refit on the training period only). Gold: what actually happened next. Red dashed: persistence (price stays at the last observed value). Shaded band: ±1.2816 × holdout residual σ. Every forecast here was recomputed by the energy pipeline's own training code on its cached raw data for this merged build, and the resulting holdout metrics reproduce the shipped HydroTwin Energy metrics exactly.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-fc">
    <h2>7-day forecast</h2>
    <canvas id="cv-outlook" class="hts-cv" width="1320" height="240"></canvas>
    <table class="hts-tbl" id="fc-tbl" style="margin-top:10px"></table>
    <p class="hts-note">The latest forecast issued by the energy twin, with its ±1.2816σ band. This is a static snapshot (see the snapshot date above), not a live feed — the same status the standalone HydroTwin Energy site carries.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-models">
    <h2>Model statistics</h2>
    <table class="hts-tbl" id="ms-tbl"></table>
    <h3>MAE by forecast lead — this region</h3>
    <canvas id="cv-lead" class="hts-cv" width="1320" height="220"></canvas>
    <h3>All energy regions (pooled view)</h3>
    <table class="hts-tbl" id="pool-tbl"></table>
    <p class="hts-note">Honest headline: skill against persistence is small (a few percent on MAE for the best models) and is negative at some horizons and for some models. The tables show every horizon and every model, good and bad.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-compare">
    <h2>Model compare — the full shared roster</h2>
    <table class="hts-tbl" id="cmp-tbl"></table>
    <h3>XGBoost feature importance — model zoo evaluation (not in the shipped roster)</h3>
    <canvas id="cv-xgb" class="hts-cv" width="1320" height="470"></canvas>
    <p class="hts-note" id="xgb-read"></p>
    <p class="hts-note">XGBoost is not one of the shipped roster models in the table above: it was evaluated separately in the energy model zoo, under the identical protocol — the same 19 features, the same signed log price change target, the same origins and the same time based holdout. This plot shows what that evaluation says about the features themselves: for each forecast horizon (+1 to +7 days), the fitted XGBoost model's gain based importance is taken for every feature, expressed as a share of that model's total gain, and the bars average those shares across the seven horizon models. Gain measures how much each feature's splits reduce the training loss against the electricity price target, so a long bar means the price models lean on that feature hard — it is a statement about the fitted trees, not a causal claim. XGBoost's configuration (two candidates, depth 2 or 3) was picked on the same validation slice as every other model, and the importances on this page are read from the feature importance results file at build time.</p>
    <p class="hts-note">This twin runs the SAME model roster as the HydroTwin river twin, so the two are directly comparable: ridge, MLP, Random Forest and MiniRocket, plus the paper roster — LSTM, physics informed LSTM, Transformer, Temporal Fusion Transformer, PatchTST, two Gaussian process models, a graph convolutional network, ARIMA and seasonal ARIMA. Per horizon, every model is fit on the training period and compared on a validation slice (the last 20 percent of training); the winner is refit on the full training period and scored once on the holdout, and the table shows every model's holdout MAE with the selected model in bold. Two adaptations are energy specific and stated plainly: the physics informed LSTM's penalty pulls predictions toward an equilibrium price implied by the exogenous drivers (gas price, temperature, hydro flow) fit on training data only — a driver equilibrium penalty, not river physics; and the graph convolutional network's nodes are the three price regions, linked by the similarity of their training period price and feature regimes, the energy analogue of the river net's snow regime links. Models predict the signed log price change from the last observed price, so persistence is the anchor they must beat; predictions are clipped to the training period's observed price range (maximum extended 25 percent).</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-ablation">
    <h2>Feature ablation</h2>
    <table class="hts-tbl" id="ab-tbl"></table>
    <p class="hts-note">Ridge model refit on the training origins with one feature group removed at a time, scored on the same holdout. A positive Δ means the group was helping. Computed for this merged build by the energy pipeline's own feature code.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-weekly">
    <h2>Weekly outlook</h2>
    <canvas id="cv-weekly" class="hts-cv" width="1320" height="250"></canvas>
    <table class="hts-tbl" id="wk-tbl" style="margin-top:10px"></table>
    <h3>Issued outlook — next 12 weeks</h3>
    <table class="hts-tbl" id="wk-fc"></table>
    <p class="hts-note">Weekly mean price models trained for this merged build on the region's real daily series, aggregated to weeks (weeks ending Sunday, at least 3 priced days each). Per horizon, four candidates compete on a validation slice: a ridge on lagged weekly means, gas, flow and calendar features, a week of year climatology, a small Transformer over weekly feature windows, and a seasonal ARIMA (weekly period 52) rolled forward operationally; the winner is refit on the training weeks and scored once on the holdout (<span id="wk-ho"></span>). The issued outlook refits the winner on all weeks. Same protocol as the daily models, one scale up — the river twin's weekly outlook slot, with energy models genuinely trained at the weekly scale.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-monthly">
    <h2>Monthly outlook</h2>
    <canvas id="cv-monthly" class="hts-cv" width="1320" height="250"></canvas>
    <table class="hts-tbl" id="mo-tbl" style="margin-top:10px"></table>
    <h3>Issued outlook — next 6 months</h3>
    <table class="hts-tbl" id="mo-fc"></table>
    <p class="hts-note">Monthly mean price models (months with at least 15 priced days), trained the same way as the weekly models: ridge on lagged monthly means, gas and calendar features against a calendar month climatology, a small Transformer and a seasonal ARIMA (monthly period 12), winner by validation, scored once on the holdout (<span id="mo-ho"></span>). Read the n column before trusting a line: with only a few years of history the monthly holdout holds a handful of origins, so these scores are indicative, not precise.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-yearly">
    <h2>Yearly outlook</h2>
    <canvas id="cv-yearly" class="hts-cv" width="1320" height="250"></canvas>
    <table class="hts-tbl" id="yr-tbl" style="margin-top:10px"></table>
    <p class="hts-note" id="yr-note"></p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-drift">
    <h2>Drift</h2>
    <table class="hts-tbl" id="dr-tbl"></table>
    <p class="hts-note">Feature means on training origins versus holdout origins, with the shift expressed in training standard deviations. Large shifts mark regime change between the period the models learned and the period they were scored on.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-band">
    <h2>Confidence band</h2>
    <table class="hts-tbl" id="band-tbl"></table>
    <p class="hts-note">The energy twin's interval method: a constant ±1.2816 × per horizon holdout residual σ around each forecast (about 80 percent if residuals were normal). This is the energy equivalent of the river pages' DACP confidence panels — the river twin fits distribution adjusted intervals per station, while the energy models ship residual σ bands, so the band shown here is the energy project's own published method rather than a refit of the river one.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-3dchart">
    <h2>Forecast surface in 3D</h2>
    <div id="htsfc-root"><div class="htc3-view">
      <canvas id="cv-surface" class="htc3-canvas" aria-label="Interactive 3D surface: mean holdout forecast price by origin month and forecast horizon. Drag to orbit, scroll to zoom, hover for exact values"></canvas>
      <div class="htc3-tip" id="tip-surface"></div>
    </div></div>
    <p class="hts-note">Mean holdout forecast price by origin calendar month (x) and forecast horizon +1 to +7 days (z), computed from this region's genuine walk-forward backtest — every cell averages the actual forecasts the models issued from origins in that month. Months with no holdout origins stay empty: the holdout covers only part of the year (see the moving forecast panel), so this surface describes the holdout months, not a full year of seasons. Drag to orbit, scroll to zoom, hover a cell for its values. This is the energy counterpart of the river pages' 3D forecast chart.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-corr">
    <h2>Multi-factor correlation</h2>
    <canvas id="cv-corr" class="hts-cv" width="1320" height="300"></canvas>
    <p class="hts-note">Pearson correlation of each input feature with the next day signed log price change, over all forecast origins. Correlation is not causation — it shows which signals move with tomorrow's price change in this record.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-featimp">
    <h2>Features affecting price</h2>
    <div class="hts-ctl"><label>Horizon <select id="fi-h"><option selected>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>7</option></select> days</label></div>
    <canvas id="cv-featimp" class="hts-cv" width="1320" height="300"></canvas>
    <p class="hts-note">Standardized ridge coefficients for the selected horizon (features are standardized before fitting, so coefficient size is comparable). Green pushes the price change up, red pushes it down. Shown for the ridge model, whose coefficients are directly readable; every roster model is compared in the model compare table instead.</p>
  </section>

  <section class="hts-sec" id="hts-sec-charts3d">
    <h2>Data charts in 3D</h2>
    <p class="hts-note">The two charts above, rendered in 3D from exactly the same data: the price history is the last 365 days of this region's price record, and the bars are the ridge feature importances from the same data as the 2D chart (horizon follows the selector in the features panel). Drag to orbit, scroll to zoom, hover a point or a bar to read its exact values. The photorealistic terrain scene for this hub is on the region's <a href="{rid}-3d.html" style="color:#8FC1F2">3D scene page</a>.</p>
    <div id="htc3-root">
    <div class="htc3-ctl">
      <button type="button" class="htc3-mode htc3-on" data-mode="price">Price history 3D</button>
      <button type="button" class="htc3-mode" data-mode="feat">Feature importance 3D</button>
    </div>
    <div class="htc3-view">
      <canvas id="cv-3d" class="htc3-canvas" aria-label="Interactive 3D chart: drag to orbit, scroll to zoom, hover for exact values"></canvas>
      <div class="htc3-tip" id="tip-3d"></div>
    </div>
    </div>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-clusters">
    <h2>Market regimes — day clusters</h2>
    <div id="htclusters-root">
    <p class="hts-note">The river twin clusters its 14 stations by how their rivers behave; three regions cannot be clustered meaningfully, so this panel clusters DAYS instead. Every forecast origin day is a point in this region's standardized daily feature space (the model features plus 7 day price volatility), grouped by k means with k chosen by silhouette score. Days in one regime share a market character. The table gives each regime's size and price statistics; regime names are assigned by rule from those statistics, not by hand. The scatter shows the days in the first two principal components of the same features, and the timeline shows when each regime occurred.</p>
    <table class="hts-tbl" id="rgm-tbl"></table>
    <h3>Days in feature space (PCA)</h3>
    <canvas id="cv-rgm-pca" class="hts-cv" width="1320" height="300"></canvas>
    <div class="htclusters-legend" id="rgm-legend"></div>
    <h3>Regime timeline</h3>
    <canvas id="cv-rgm-tl" class="hts-cv" width="1320" height="170"></canvas>
    <p class="hts-note" id="rgm-note"></p>
    </div>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-cond">
    <h2>Conditions — flow, snow, soil, gas</h2>
    <div class="hts-panels">
      <div class="hts-card"><div class="hts-cl">River flow (region gauges)</div><canvas id="sp-flow" width="520" height="64" style="width:100%;height:auto;display:block;margin-top:6px"></canvas></div>
      <div class="hts-card"><div class="hts-cl">Snow water equivalent</div><canvas id="sp-swe" width="520" height="64" style="width:100%;height:auto;display:block;margin-top:6px"></canvas></div>
      <div class="hts-card"><div class="hts-cl">Soil moisture</div><canvas id="sp-soil" width="520" height="64" style="width:100%;height:auto;display:block;margin-top:6px"></canvas></div>
      <div class="hts-card"><div class="hts-cl">Henry Hub gas</div><canvas id="sp-gas" width="520" height="64" style="width:100%;height:auto;display:block;margin-top:6px"></canvas></div>
    </div>
    <h3>Feature values at the latest forecast origin</h3>
    <table class="hts-tbl" id="fl-tbl"></table>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-transmission">
    <h2>Transmission — corridors, interchange and price spread</h2>
    <p class="hts-note">A hub price is set by the generation that can actually reach the hub. When a transmission corridor fills up, cheap power next door cannot get in, local plants set the price, and the prices of linked hubs split apart. That split is the hub price spread: this hub's price minus the mean of the other two hubs. The map draws the three real corridors that tie these hubs together at their real geography. Line colour follows the size of the spread on the selected day, with gold and red marking days when the corridor's hubs were priced far apart. Press play and the record steps forward day by day: price, river flow, snowpack, soil, gas, interchange and spread all move together, so the spring melt, the rise in river flow and the response of price can be watched in one pass. <span id="tx-intro"></span></p>
    <div style="position:relative">
      <canvas id="cv-txmap" class="hts-cv" width="1320" height="620"></canvas>
      <div id="tx-tip" style="position:absolute;display:none;pointer-events:none;background:#0B2239;border:1px solid #3A4A5E;border-radius:6px;padding:7px 9px;font:12px Arial;color:#E6EDF5;max-width:300px;z-index:5"></div>
    </div>
    <div class="hts-ctl">
      <button id="tx-play">▶ Play</button><button id="tx-prev">◀ Step</button><button id="tx-next">Step ▶</button>
      <input type="range" id="tx-scrub" min="0" max="100" value="100" style="flex:1;min-width:160px">
    </div>
    <p class="hts-note" id="tx-read"></p>
    <h3>Net interchange and hub price spread — this region</h3>
    <canvas id="cv-txchart" class="hts-cv" width="1320" height="250"></canvas>
    <table class="hts-tbl" id="tx-tbl" style="margin-top:10px"></table>
    <p class="hts-note">Interchange comes from the EIA Hourly Electric Grid Monitor (EIA 930) six month files: Total Interchange, adjusted series, hourly values averaged to daily. Positive means the balancing area exported more than it imported that day; negative means it leaned on its neighbours. Corridor readouts are balancing area totals, not metered flow on a single line: the California Oregon Intertie readout pairs Bonneville Power net interchange with the Mid Columbia minus NP15 price spread, Path 26 pairs California ISO net interchange with the NP15 spread, and West of River pairs Arizona Public Service net interchange with the Palo Verde spread. Model test, recomputed at every build with the table above: four transmission features (interchange lag and 7 day mean, spread lag and 7 day mean) were added to the shipped 19 features and scored with ridge and Random Forest on the same origins, split and holdout as the shipped models. The result was mixed across regions and models, so the shipped models keep the original feature set, and the transmission data is published on this panel instead of being hidden inside the models.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-mlops">
    <h2>MLOps — retraining status</h2>
    <table class="hts-tbl" id="mlops-tbl"></table>
    <p class="hts-note">The energy models are retrained every time this merged site is built: the build re-runs the energy pipeline's own training code on its cached raw data and regenerates every forecast, backtest and diagnostic on these pages, at the daily, weekly and monthly scales. Every value above is read from that run's own outputs — the retrain timestamp is when this build's training run executed, and the sanity line records whether the retrained daily models reproduced the shipped HydroTwin Energy holdout metrics. This mirrors the river twin's MLOps status presentation (see the <a href="../mlops.html" style="color:#8FC1F2">river MLOps page</a>); the energy side has no separate live feed because its retraining happens inside the build itself.</p>
  </section>

  <section class="hts-sec htlp-off" id="hts-sec-notebook">
    <h2>Region notebook</h2>
    <h3>Stations and feeds behind this region</h3>
    <ul class="hts-note" id="nb-stations" style="margin:0;padding-left:18px"></ul>
    <h3>Known limitations</h3>
    <ul class="hts-note" id="nb-limits" style="margin:0;padding-left:18px"></ul>
    <h3>What still differs from the river pages</h3>
    <p class="hts-note">Yearly outlook: the river twin fits yearly models on 25 years of flow; this region has only a few years of price history (the yearly panel states the exact span), so the yearly outlook here is a monthly climatology with its year to year spread, checked by leave-one-year-out validation instead of holdout scores — no fitted yearly model is claimed; a seasonal ARIMA line fit on the monthly series is drawn next to it for comparison, with its own expanding window fold scores, because SARIMA is the river roster's yearly winner. 3D scene: the region's 3D page uses the same Google Photorealistic 3D Tiles scene as the river 3D pages, placed at the hub's real geography, but a price hub has no gauge reach, water surface or rating curve, so the scene carries the hub marker, the price panels and the transmission corridor's lattice towers with animated power flow rather than flow ribbons and flood layers. Clusters: the river panel clusters stations; the energy panel clusters days into market regimes (above), which is the genuine equivalent for three regions.</p>
  </section>

  <!-- ht-lazypanels v1 -->
  <div id="htlp-bar" role="group" aria-label="Region panels"><span class="htlp-t">PANELS</span><button type="button" class="htlp-btn" aria-pressed="false">3D terrain</button><button type="button" class="htlp-btn" aria-pressed="false">Price history</button><button type="button" class="htlp-btn" aria-pressed="false">Moving forecast</button><button type="button" class="htlp-btn" aria-pressed="false">7-day forecast</button><button type="button" class="htlp-btn" aria-pressed="false">Model statistics</button><button type="button" class="htlp-btn" aria-pressed="false">Model compare</button><button type="button" class="htlp-btn" aria-pressed="false">Feature ablation</button><button type="button" class="htlp-btn" aria-pressed="false">Weekly outlook</button><button type="button" class="htlp-btn" aria-pressed="false">Monthly outlook</button><button type="button" class="htlp-btn" aria-pressed="false">Yearly outlook</button><button type="button" class="htlp-btn" aria-pressed="false">Drift</button><button type="button" class="htlp-btn" aria-pressed="false">Confidence band</button><button type="button" class="htlp-btn" aria-pressed="false">Forecast surface in 3D</button><button type="button" class="htlp-btn" aria-pressed="false">Multi-factor correlation</button><button type="button" class="htlp-btn" aria-pressed="false">Features affecting price</button><button type="button" class="htlp-btn" aria-pressed="false">Market regimes</button><button type="button" class="htlp-btn" aria-pressed="false">Conditions</button><button type="button" class="htlp-btn" aria-pressed="false">Transmission</button><button type="button" class="htlp-btn" aria-pressed="false">MLOps</button><button type="button" class="htlp-btn" aria-pressed="false">Region notebook</button></div>
  <script>
  // ht-lazypanels v1 toggle (energy port of the river loader): the river
  // loader additionally lazy-boots each panel's own scripts on first open;
  // the energy panels boot eagerly with energy_region.js, so opening a panel
  // fires the window resize handler instead (drawAll) to size canvases that
  // were hidden at load. Toggle semantics otherwise match the river pages.
  (function () {{
    var CFG = [{{sec:"hts-sec-terrain"}},{{sec:"hts-sec-hydro"}},{{sec:"hts-sec-moving"}},{{sec:"hts-sec-fc"}},{{sec:"hts-sec-models"}},{{sec:"hts-sec-compare"}},{{sec:"hts-sec-ablation"}},{{sec:"hts-sec-weekly"}},{{sec:"hts-sec-monthly"}},{{sec:"hts-sec-yearly"}},{{sec:"hts-sec-drift"}},{{sec:"hts-sec-band"}},{{sec:"hts-sec-3dchart"}},{{sec:"hts-sec-corr"}},{{sec:"hts-sec-featimp"}},{{sec:"hts-sec-clusters"}},{{sec:"hts-sec-cond"}},{{sec:"hts-sec-transmission"}},{{sec:"hts-sec-mlops"}},{{sec:"hts-sec-notebook"}}];
    CFG.forEach(function (cfg, i) {{
      var btn = document.querySelectorAll('.htlp-btn')[i];
      var el = document.getElementById(cfg.sec);
      if (!btn || !el) return;
      btn.addEventListener('click', function () {{
        var opening = el.classList.contains('htlp-off');
        if (opening) {{
          el.classList.remove('htlp-off');
          btn.classList.add('htlp-on'); btn.setAttribute('aria-pressed', 'true');
          window.dispatchEvent(new Event('resize'));
          el.scrollIntoView({{ block: 'start' }});
        }} else {{
          el.classList.add('htlp-off');
          btn.classList.remove('htlp-on'); btn.setAttribute('aria-pressed', 'false');
        }}
      }});
    }});
  }})();
  </script>
  <p class="hts-note" style="margin-top:14px">Merged twin: river pages and energy pages share one index. River data: USGS daily flow and weather, Oct 2001 to Sep 2026. Energy data: ICE day-ahead indices republished by EIA, CAISO OASIS, EIA Henry Hub, USGS, NRCS SNOTEL and SCAN, Open-Meteo.</p>
</div>
<script src="data.js"></script>
<script src="energy_extra.js"></script>
<script>window.REGION_ID = "{rid}";</script>
<script src="energy_region.js"></script>
</body></html>
"""

HUB = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Energy price regions · HydroTwin (merged twin)</title>
<style>/* ht-statsview v1 (shared with the river station pages) */
{CSS}
{EXTRA_CSS}</style></head>
<body><div class="hts-wrap">
  <header class="hts-header">
    <div class="hts-title">
      <h1>Energy price regions</h1>
      <div class="hts-sub">HydroTwin Energy — wholesale electricity price forecasting, merged into the river twin</div>
      <div class="hts-sub2">Three hubs, each with the same panel set as a river station page: price history, a moving walk-forward forecast, 7 day, weekly, monthly and yearly outlooks, model statistics and compare, feature ablation, drift, a 3D forecast surface, correlation, feature importance, 3D data charts, market regime day clusters, conditions, MLOps retraining status and a region notebook — plus a photorealistic 3D scene page at each hub's real geography.</div>
      <span class="hts-span" id="hub-note"></span>
    </div>
    <nav class="hts-nav">
      <a class="hts-navbtn" href="../index.html">← River map</a>
      <a class="hts-navbtn" href="../mlops.html">MLOps</a>
    </nav>
  </header>

  <section class="hts-cards" id="hub-cards"></section>

  <section class="hts-sec" id="sec-terrain">
    <h2>3D terrain — photorealistic scene at each hub</h2>
    <p class="hts-note">The energy twin uses the same 3D terrain as the river twin: Google Photorealistic 3D Tiles streamed through the NASA AMMOS tile renderer (Three.js, Cesium ion asset 2275207), seated at each hub's real geography with a gold pin on the hub and the region's live price summary. Drag to orbit, scroll to zoom; on a VR headset the scene pages offer Enter VR, like the river 3D pages.</p>
    <div class="hts-cards">
      <div class="hts-card">
        <div class="hts-cl">3D terrain</div>
        <div class="hts-cv">Palo Verde</div>
        <div class="hts-cd">Palo Verde Nuclear Generating Station, Wintersburg, Arizona · 33.3886° N, 112.8617° W</div>
        <div class="hts-cd" id="t3-price-palo"></div>
        <div style="margin-top:8px"><a class="hts-navbtn" href="palo-3d.html">Open 3D terrain →</a></div>
      </div>
      <div class="hts-card">
        <div class="hts-cl">3D terrain</div>
        <div class="hts-cv">CAISO NP15</div>
        <div class="hts-cd">Sacramento, California — NP15 is a virtual hub, so the scene sits at Sacramento, the region's load centre · 38.5816° N, 121.4944° W</div>
        <div class="hts-cd" id="t3-price-np15"></div>
        <div style="margin-top:8px"><a class="hts-navbtn" href="np15-3d.html">Open 3D terrain →</a></div>
      </div>
      <div class="hts-card">
        <div class="hts-cl">3D terrain</div>
        <div class="hts-cv">Mid-Columbia</div>
        <div class="hts-cd">The Dalles, Oregon — Columbia River, at the Mid-Columbia dam reach · 45.5946° N, 121.1787° W</div>
        <div class="hts-cd" id="t3-price-midc"></div>
        <div style="margin-top:8px"><a class="hts-navbtn" href="midc-3d.html">Open 3D terrain →</a></div>
      </div>
    </div>
  </section>

  <section class="hts-sec" id="sec-tx3d">
    <h2>Transmission in 3D — the corridors and the flow on them</h2>
    <p class="hts-note">The same three corridors as the region pages' transmission panels — California Oregon Intertie, Path 26 and West of River (Path 46) — drawn in 3D at their real geography on one map, with lattice towers along each path and the selected day's power flow animated on the lines. The pulses are driven by the day's EIA 930 net interchange for each corridor's balancing area: gold when that area is exporting, cyan when it is importing, moving faster the larger the interchange — the same construction and the same data as the region 3D scene pages. Press play and the record steps forward day by day over the same dates as the transmission panels. Drag to orbit, scroll to zoom. The scene loads only when this section scrolls into view, so the rest of this page is unaffected.</p>
    <div id="tx3-wrap" style="position:relative;height:560px;border:1px solid #22344C;border-radius:8px;overflow:hidden;background:#081120">
      <canvas id="cv-tx3d" style="display:block;width:100%;height:100%;cursor:grab;touch-action:none"></canvas>
    </div>
    <div class="hts-ctl">
      <button id="tx3-play">▶ Play</button><button id="tx3-prev">◀ Step</button><button id="tx3-next">Step ▶</button>
      <input type="range" id="tx3-scrub" min="0" max="100" value="100" style="flex:1;min-width:160px">
    </div>
    <p class="hts-note" id="tx3-read"></p>
    <p class="hts-note" id="tx3-status">The 3D transmission scene loads when this section scrolls into view.</p>
    <p class="hts-note">Corridor readouts are balancing area totals, not metered flow on a single line: the California Oregon Intertie readout pairs Bonneville Power net interchange with the Mid Columbia minus NP15 price spread, Path 26 pairs California ISO net interchange with the NP15 spread, and West of River pairs Arizona Public Service net interchange with the Palo Verde spread. Tower height and spacing are exaggerated so the lines read at map scale; the geography, the flow direction and the flow speed are the real data.</p>
  </section>

  <section class="hts-sec">
    <h2>Pooled leaderboard — all 3 energy regions</h2>
    <table class="hts-tbl" id="hub-pool"></table>
    <p class="hts-note">Honest headline: skill against persistence is small (a few percent on MAE for the best models) and negative at some horizons and for some models. Every region page shows all seven horizons and the full model roster, including the negative lines.</p>
  </section>

  <section class="hts-sec">
    <h2>Energy MLOps — last build retrain</h2>
    <table class="hts-tbl" id="hub-mlops"></table>
    <p class="hts-note">Every merged build retrains the energy models from the pipeline's cached raw data — daily, weekly and monthly scales — and regenerates all forecasts and diagnostics. The timestamp and per region status above come from the latest build run's own outputs, mirroring the river twin's MLOps status page.</p>
  </section>

  <section class="hts-sec">
    <h2>How the merge works</h2>
    <p class="hts-note">This merged twin keeps the river twin exactly as it was — all 14 stations, their 3D scenes and every panel — and adds the energy twin's three regions as first class pages next to them, reachable from the same station list on the map page. Energy forecasts come from the HydroTwin Energy models: the same model roster as the river twin (ridge, MLP, Random Forest, MiniRocket, LSTM, physics informed LSTM, Transformer, Temporal Fusion Transformer, PatchTST, two Gaussian processes, a graph convolutional network over the three regions, ARIMA and SARIMA) on the signed log price change, selected per horizon on a validation slice and scored once on a time based holdout against persistence, using daily features built from USGS flow, NRCS soil and snow, Open-Meteo weather and Henry Hub gas — the same public feeds the river twin uses. Weekly and monthly outlooks are trained the same way at their own scales, with ridge, climatology, Transformer and SARIMA as candidates; the yearly outlook is a monthly climatology shown next to a SARIMA line for comparison, because a few years of prices cannot support a fitted yearly model on their own.</p>
    <p class="hts-note">Three honest differences from the river pages remain, and each region page states them in its notebook: the yearly outlook is a climatology (with a SARIMA comparison line) rather than a fitted yearly model; the 3D scene pages show the hub's real geography with price panels but no flow ribbons or flood layers (a price hub has no gauge reach); and the clusters panel clusters days into market regimes rather than stations, which three regions cannot support.</p>
    <p class="hts-note">A fourth region, <a href="texas.html">ERCOT Texas — Trinity River</a>, is trained inside this merged build itself (build/texas_pipeline.py): ERCOT's own DAM price archive (the EIA ICE workbooks carry no ERCOT product), EIA-930 demand, Trinity River gauges, Texas SCAN soil, Open-Meteo weather and snowfall, and Epoch AI's Texas data-center capacities, run through the same 14-model roster and protocol, plus an XGBoost feature-importance panel over the merged features. It is deliberately kept out of the pooled leaderboard above, which remains the shipped three-region comparison.</p>
  </section>
</div>
<script src="data.js"></script>
<script src="energy_extra.js"></script>
<script src="energy_hub.js"></script>
<script src="energy_tx3d.js"></script>
<script src="texas_data.js"></script>
<script src="texas_hub.js"></script>
</body></html>
"""


SCENE_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HydroTwin 3D · __NAME__</title>
<style>__SCENE_CSS__
__LAZY_CSS__
 #scene{position:fixed;inset:0;width:100%;height:100%;display:block;cursor:grab;touch-action:none}
 #vrbtn{position:absolute;bottom:20px;left:calc(50% - 60px);width:120px;padding:12px 6px;border:1px solid #fff;border-radius:4px;background:rgba(0,0,0,.1);color:#fff;font:normal 13px sans-serif;text-align:center;opacity:.5;outline:none;z-index:999;cursor:pointer;display:none}
 #vrbtn:hover{opacity:1}
 /* ht-energy-scene v1 — river-chrome additions for the energy 3D pages:
    forecast playback bar, floating panels over the scene, hub price lines.
    Colours and chrome follow the river 3D pages (#hud/#links/#fcb/#htlp-bar). */
 #hud #fcctl{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px;padding:7px 8px;border-radius:8px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12)}
 #fcctl button,#fcctl select{padding:6px 10px;border-radius:8px;border:1px solid rgba(255,255,255,.22);background:#23466E;color:#E6EDF5;font:600 12.5px Arial;cursor:pointer}
 #fcctl button.on{background:#2E9B57;border-color:#7AE07A;color:#fff}
 #fcctl .rd{font:600 12.5px Arial;color:#FFD24D;white-space:nowrap}
 #fcctl .lb{font:700 11px Arial;color:#8FC1F2;letter-spacing:.05em}
 #hud #txctl{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:6px;padding:7px 8px;border-radius:8px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12)}
 #txctl button{padding:6px 10px;border-radius:8px;border:1px solid rgba(255,255,255,.22);background:#23466E;color:#E6EDF5;font:600 12.5px Arial;cursor:pointer}
 #txctl button.on{background:#2E9B57;border-color:#7AE07A;color:#fff}
 #txctl .rd{font:600 12.5px Arial;color:#FFD24D;white-space:normal}
 #txctl .lb{font:700 11px Arial;color:#8FC1F2;letter-spacing:.05em}
 #txctl input[type=range]{flex:1 1 110px;min-width:90px;accent-color:#FFD24D}
 .hte-panel{position:fixed;z-index:6;background:rgba(12,18,28,.93);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:12px 14px;font-size:12.5px;line-height:1.5;color:#E6EDF5;box-shadow:0 8px 30px rgba(0,0,0,.45)}
 .hte-panel h3{margin:0 0 8px;font-size:13.5px;color:#fff}
 .hte-panel .note{color:#9FB3C8;font-size:11.5px;margin-top:8px}
 .hte-off{display:none !important}
 #pnl-fc,#pnl-hist,#pnl-xgb{left:12px;bottom:120px;width:min(560px,94vw)}
 #pnl-cmp,#pnl-data{right:14px;top:150px;width:min(640px,94vw);max-height:64vh;overflow:auto}
 #pnl-tx{left:12px;top:150px;width:min(540px,94vw);max-height:64vh;overflow:auto}
 .hte-panel canvas{width:100%;height:auto;display:block;background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.12);border-radius:8px}
 .hte-tbl{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px}
 .hte-tbl th,.hte-tbl td{border-bottom:1px solid rgba(255,255,255,.12);padding:2px 6px;text-align:right}
 .hte-tbl th:first-child,.hte-tbl td:first-child{text-align:left}
 .hte-tbl tr.cur td{background:rgba(255,210,77,.16);color:#FFD24D;font-weight:600}
 #hud .lfc{margin-top:5px;color:#FFD24D;font-weight:600}
 @media (max-width:760px){
   #pnl-fc,#pnl-hist,#pnl-xgb{left:8px;right:8px;bottom:120px;width:auto}
   #pnl-cmp,#pnl-data{left:8px;right:8px;top:auto;bottom:120px;width:auto;max-height:52vh}
   #pnl-tx{left:8px;right:8px;top:auto;bottom:120px;width:auto;max-height:52vh}
 }
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"},"scopes":{"../vendor3d/":{"three":"../vendor3d/three.module.min.js"}}}</script>
</head>
<body>
<canvas id="scene" aria-label="Photorealistic 3D scene at the hub. Drag to orbit, scroll to zoom."></canvas>
<div id="hud"><span class="tg" id="hud-tg" title="Collapse / expand">–</span>
  <div class="t" id="rg-name">__NAME__</div>
  <div class="more">
    <div>__PLACE__ · __LAT__, __LON__</div>
    <div>__NOTE__</div>
    <div>The gold pin marks the hub location in the same Google Photorealistic 3D Tiles
  scene the river 3D pages use, and the gold label over the pin carries the price for
  the selected forecast day. A price hub has no gauge reach, water surface or rating
  curve, so this scene carries the hub marker, the forecast playback and the price
  panels below. __TXNOTE__ The full panel set (weekly, monthly and yearly outlooks,
  drift, market regimes and more) stays on the region page.</div>
    <div id="live"></div>
    <div class="lfc" id="live-fc"></div>
    <div id="fcctl" role="group" aria-label="Forecast playback">
      <span class="lb">FORECAST</span>
      <button type="button" id="fc-prev" title="Previous forecast day">◀</button>
      <button type="button" id="fc-play">▶ Play</button>
      <button type="button" id="fc-next" title="Next forecast day">▶</button>
      <select id="fc-day" aria-label="Forecast day"></select>
      <span class="rd" id="fc-read"></span>
    </div>
    <div id="txctl" role="group" aria-label="Transmission flow playback">
      <span class="lb">POWER FLOW</span>
      <button type="button" id="tx-prev" title="Previous day">◀</button>
      <button type="button" id="tx-play">▶ Play</button>
      <button type="button" id="tx-next" title="Next day">▶</button>
      <input type="range" id="tx-day" min="0" max="0" step="1" value="0" aria-label="Transmission day">
      <span class="rd" id="tx-read"></span>
    </div>
  </div>
</div>
<div id="links">
  <a href="__RID__.html">← Region page</a>
  <a href="index.html">Energy regions</a>
  <a href="../index.html">River map</a>
  __SWITCH__
  <button type="button" data-view="hub" class="on">Hub view</button><button type="button" data-view="wide">Wide view</button><button type="button" data-view="corridor">Corridor view</button><button type="button" id="btn-panels" class="on">Panels</button>
</div>
<div id="fcb"></div>
<div class="hte-panel hte-off" id="pnl-fc">
  <h3>7-day price forecast — __NAME__</h3>
  <canvas id="cv-sfc" width="760" height="300"></canvas>
  <table class="hte-tbl" id="sfc-tbl"></table>
  <p class="note" id="sfc-note"></p>
</div>
<div class="hte-panel hte-off" id="pnl-hist">
  <h3>Price history — last 365 days</h3>
  <canvas id="cv-shist" width="760" height="300"></canvas>
  <p class="note" id="shist-note"></p>
</div>
<div class="hte-panel hte-off" id="pnl-cmp">
  <h3>Model compare — holdout MAE $/MWh</h3>
  <div id="scmp-wrap"></div>
  <p class="note">Every roster model at every horizon, scored once on the time-based holdout; the model selected per horizon on validation is bold. Persistence is the anchor every model must beat. The same table is on the region page's Model compare panel.</p>
</div>
<div class="hte-panel hte-off" id="pnl-xgb">
  <h3>XGBoost feature importance (model zoo) — __NAME__</h3>
  <canvas id="cv-sxgb" width="760" height="470"></canvas>
  <p class="note" id="sxgb-note"></p>
  <p class="note">XGBoost is not part of the shipped roster in the Model compare panel: it was evaluated separately in the energy model zoo under the identical protocol — same 19 features, same signed log price change target, same origins and time-based holdout. The bars show each feature's gain based importance in the fitted XGBoost models, as a share of total gain averaged across the seven per horizon models (+1..+7d): how much each feature's splits reduce the loss against the electricity price target. It describes the fitted trees, not a causal effect. The same plot is on the region page's Model compare panel.</p>
</div>
<div class="hte-panel hte-off" id="pnl-data">
  <h3>Data &amp; models — __NAME__</h3>
  <div id="sdata"></div>
  <table class="hte-tbl" id="sdata-tbl"></table>
  <p class="note">Energy data is re-pulled and the models are retrained inside the weekly merged build (Mondays, deploy-hydrotwin-merged-aws-v2), so this page serves the latest build's snapshot — there is no in-browser retraining on the energy pages. The river pages' retrain / load-new-model / old-weights controls have no energy equivalent; this panel shows the shipped build's own status instead.</p>
</div>
<div class="hte-panel hte-off" id="pnl-tx">
  <h3>Transmission lines — __NAME__</h3>
  <div id="stx-body"></div>
  <p class="note" id="stx-note"></p>
</div>
<div id="htlp-bar" class="htlp-bar3d" role="group" aria-label="Scene panels"><span class="htlp-t">PANELS</span><button type="button" class="htlp-btn" id="pb-fc" aria-pressed="false">7-day forecast</button><button type="button" class="htlp-btn" id="pb-hist" aria-pressed="false">Price history</button><button type="button" class="htlp-btn" id="pb-cmp" aria-pressed="false">Model compare</button><button type="button" class="htlp-btn" id="pb-xgb" aria-pressed="false">XGBoost (zoo)</button><button type="button" class="htlp-btn" id="pb-data" aria-pressed="false">Data &amp; models</button><button type="button" class="htlp-btn" id="pb-tx" aria-pressed="false">Transmission lines</button></div>
<button id="vrbtn" type="button">ENTER VR</button>
<div id="status">Loading 3D tiles…</div>
<div id="attr">Basemap: Google Maps · 3D tiles access: Cesium ion · Prices: HydroTwin Energy</div>
<script>
document.getElementById('hud-tg').addEventListener('click', function () {
  var hud = document.getElementById('hud');
  hud.classList.toggle('min');
  this.textContent = hud.classList.contains('min') ? '+' : '–';
});
</script>
<script src="data.js"></script>
<script src="energy_extra.js"></script>
<script>
/* ht-energy-scene v1 — forecast playback, panels and data wiring for the
   energy 3D scene pages. Every number comes from the shipped site data:
   data.js (window.HTE_DATA — latest price, the issued 7-day forecast with
   its band, per-horizon metrics for the full roster) and energy_extra.js
   (window.HTE_EXTRA — the full price series and build statistics). The
   chart drawing follows the region pages' own outlook/history renderers. */
(function () {
  var D = window.HTE_DATA, X = window.HTE_EXTRA || {};
  var R = D.regions.find(function (r) { return r.id === "__RID__"; });
  var E = X["__RID__"] || {};
  var $ = function (id) { return document.getElementById(id); };
  var fmt = function (n, d) {
    return (n === null || n === undefined || isNaN(n)) ? "—" : Number(n).toFixed(d === undefined ? 2 : d);
  };
  var BLUE = "#8FC1F2", GREEN = "#43D17C", GOLD = "#FFD24D", GREY = "#9FB3C8";
  var MNAME = {};
  (R.roster || []).forEach(function (m) { MNAME[m.key] = m.name; });
  var mname = function (k) { return MNAME[k] || k; };
  var FC = R.forecast || [];
  var series = (E.series && E.series.length) ? E.series
    : (R.history || []).map(function (p) { return { d: p.d, v: p.v }; });
  var lastDate = (E.stats && E.stats.last_date) || R.latest.last_price_date;

  /* ---------- HUD live block ---------- */
  $("live").innerHTML =
    '<div><b>Latest price</b> $' + fmt(R.latest.last_price) + '/MWh · ' + R.latest.last_price_date + '</div>' +
    '<div><b>Data through</b> ' + lastDate + ' · refreshed weekly (Monday build)</div>' +
    '<div><b>Forecast issued</b> ' + R.forecast_origin + ' · ' + FC.length + ' days (+1..+' + FC.length + ')</div>';

  /* ---------- forecast playback ---------- */
  var day = -1, playing = false, timer = null;   // day: -1 = latest price, 0..n-1 = forecast days
  var sel = $("fc-day");
  sel.innerHTML = '<option value="-1">Latest · ' + R.latest.last_price_date + '</option>' +
    FC.map(function (f, i) {
      return '<option value="' + i + '">Day +' + (i + 1) + ' · ' + f.date + '</option>';
    }).join("");

  function setLabel(l2) {
    var lines = [R.name, l2];
    window.__htEnergyLabelPending = lines;
    if (window.__htEnergyLabel) window.__htEnergyLabel.set(lines[0], lines[1]);
  }
  function stopPlay() {
    playing = false;
    if (timer) { clearInterval(timer); timer = null; }
    $("fc-play").textContent = "▶ Play";
    $("fc-play").classList.remove("on");
  }
  function setDay(i) {
    var prevDay = day;
    day = Math.max(-1, Math.min(FC.length - 1, i));
    if (window.__htTxShift && day !== prevDay) window.__htTxShift(day - prevDay);
    sel.value = String(day);
    var read, hud, banner, lab;
    if (day < 0) {
      read = "Latest $" + fmt(R.latest.last_price) + "/MWh · " + R.latest.last_price_date;
      hud = "Showing: latest price $" + fmt(R.latest.last_price) + "/MWh · " + R.latest.last_price_date;
      banner = "";
      lab = "$" + fmt(R.latest.last_price) + "/MWh · latest · " + R.latest.last_price_date;
    } else {
      var f = FC[day], m = R.metrics[day + 1] || {};
      read = "Day +" + (day + 1) + " · " + f.date + " · $" + fmt(f.pred) + "/MWh";
      hud = "Showing: forecast day +" + (day + 1) + " · " + f.date + " · $" + fmt(f.pred) +
        "/MWh · band $" + fmt(f.lo) + " – $" + fmt(f.hi) +
        (m.chosen ? " · model " + mname(m.chosen) : "");
      banner = "Forecast day +" + (day + 1) + " of " + FC.length + " · " + f.date +
        " · $" + fmt(f.pred) + "/MWh (band $" + fmt(f.lo) + " – $" + fmt(f.hi) + ")";
      lab = "$" + fmt(f.pred) + "/MWh · +" + (day + 1) + "d · " + f.date;
    }
    $("fc-read").textContent = read;
    $("live-fc").textContent = hud;
    var b = $("fcb");
    b.textContent = banner;
    b.style.display = banner ? "block" : "none";
    setLabel(lab);
    var rows = $("sfc-tbl").rows;
    for (var k = 0; k < rows.length; k++) rows[k].classList.toggle("cur", k - 2 === day);
    if (drawn.fc) drawFcChart();
  }
  $("fc-prev").addEventListener("click", function () { stopPlay(); setDay(day - 1); });
  $("fc-next").addEventListener("click", function () { stopPlay(); setDay(day + 1); });
  sel.addEventListener("change", function () { stopPlay(); setDay(parseInt(sel.value, 10)); });
  $("fc-play").addEventListener("click", function () {
    if (playing) { stopPlay(); return; }
    if (!FC.length) return;
    playing = true;
    $("fc-play").textContent = "❚❚ Pause";
    $("fc-play").classList.add("on");
    if (day >= FC.length - 1) setDay(-1);
    timer = setInterval(function () {
      if (day >= FC.length - 1) { stopPlay(); return; }
      setDay(day + 1);
    }, 1500);
  });

  /* ---------- canvas helpers (region-page style) ---------- */
  function setup(cv) {
    var ctx = cv.getContext("2d");
    ctx.clearRect(0, 0, cv.width, cv.height);
    return [ctx, cv.width, cv.height];
  }
  function axes(ctx, W, H, pad, ymin, ymax) {
    ctx.strokeStyle = "#22344C"; ctx.fillStyle = GREY; ctx.font = "11px Arial"; ctx.lineWidth = 1;
    for (var i = 0; i <= 4; i++) {
      var y = pad.t + (H - pad.t - pad.b) * i / 4, v = ymax - (ymax - ymin) * i / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
      ctx.fillText(fmt(v, Math.abs(ymax - ymin) < 3 ? 2 : 0), 4, y + 3);
    }
  }
  function line(ctx, pts, X0, X1, Y0, Y1, color, width, dash) {
    ctx.strokeStyle = color; ctx.lineWidth = width || 1.6; ctx.setLineDash(dash || []);
    ctx.beginPath();
    pts.forEach(function (p, i) {
      var x = X0 + (X1 - X0) * p[0], y = Y1 - (Y1 - Y0) * p[1];
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.stroke(); ctx.setLineDash([]);
  }

  /* ---------- 7-day forecast panel ---------- */
  var drawn = { fc: false, hist: false, xgb: false };
  function drawFcChart() {
    var cv = $("cv-sfc"); if (!cv) return;
    var s = setup(cv), ctx = s[0], W = s[1], H = s[2];
    var pad = { l: 52, r: 10, t: 10, b: 22 };
    var tail = series.slice(-30), fc = FC;
    var all = tail.map(function (p) { return p.v; })
      .concat(fc.map(function (f) { return f.hi; }), fc.map(function (f) { return f.lo; }));
    var ymin = Math.min.apply(null, all), ymax = Math.max.apply(null, all);
    var mg = (ymax - ymin) * .08 || 1; ymin -= mg; ymax += mg;
    axes(ctx, W, H, pad, ymin, ymax);
    var X0 = pad.l, X1 = W - pad.r, Y0 = pad.t, Y1 = H - pad.b, N = tail.length + fc.length;
    var fx = function (i) { return i / (N - 1); }, fy = function (v) { return (v - ymin) / (ymax - ymin); };
    ctx.fillStyle = "rgba(67,209,124,.13)"; ctx.beginPath();
    fc.forEach(function (f, i) {
      var x = X0 + (X1 - X0) * fx(tail.length + i), y = Y1 - (Y1 - Y0) * fy(f.hi);
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    fc.slice().reverse().forEach(function (f, i) {
      var x = X0 + (X1 - X0) * fx(tail.length + fc.length - 1 - i), y = Y1 - (Y1 - Y0) * fy(f.lo);
      ctx.lineTo(x, y);
    });
    ctx.closePath(); ctx.fill();
    line(ctx, tail.map(function (p, i) { return [fx(i), fy(p.v)]; }), X0, X1, Y0, Y1, BLUE, 1.5);
    line(ctx, [[fx(tail.length - 1), fy(tail[tail.length - 1].v)]].concat(
      fc.map(function (f, i) { return [fx(tail.length + i), fy(f.pred)]; })), X0, X1, Y0, Y1, GREEN, 1.8);
    if (day >= 0 && fc[day]) {
      var mx = X0 + (X1 - X0) * fx(tail.length + day);
      ctx.strokeStyle = GOLD; ctx.lineWidth = 2; ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(mx, Y0); ctx.lineTo(mx, Y1); ctx.stroke(); ctx.setLineDash([]);
      var my = Y1 - (Y1 - Y0) * fy(fc[day].pred);
      ctx.fillStyle = GOLD; ctx.beginPath(); ctx.arc(mx, my, 4.5, 0, 7); ctx.fill();
    }
    ctx.fillStyle = GREY;
    ctx.fillText("issued " + R.forecast_origin, X0 + 2, H - 6);
    if (fc.length) ctx.fillText(fc[fc.length - 1].date, X1 - 62, H - 6);
    drawn.fc = true;
  }
  $("sfc-tbl").innerHTML =
    "<tr><th>Day</th><th>Date</th><th>Forecast $/MWh</th><th>Band low</th><th>Band high</th><th>Model</th></tr>" +
    '<tr><td>Latest</td><td>' + R.latest.last_price_date + '</td><td>' + fmt(R.latest.last_price) +
    '</td><td>—</td><td>—</td><td>—</td></tr>' +
    FC.map(function (f, i) {
      var m = R.metrics[i + 1] || {};
      return '<tr><td>+' + (i + 1) + 'd</td><td>' + f.date + '</td><td>' + fmt(f.pred) + '</td><td>' +
        fmt(f.lo) + '</td><td>' + fmt(f.hi) + '</td><td>' + (m.chosen ? mname(m.chosen) : "—") + '</td></tr>';
    }).join("");
  $("sfc-note").textContent = "Issued " + R.forecast_origin + " from the last observed price (" +
    R.latest.last_price_date + "). Band: ±1.2816 × per-horizon holdout residual σ — the energy twin's " +
    "published interval method. Step through the days with the FORECAST controls at the top of the scene.";

  /* ---------- price history panel ---------- */
  function drawHistChart() {
    var cv = $("cv-shist"); if (!cv) return;
    var s = setup(cv), ctx = s[0], W = s[1], H = s[2];
    var pad = { l: 52, r: 10, t: 10, b: 22 };
    var ser = series.slice(-365);
    var vs = ser.map(function (p) { return p.v; });
    var ymin = Math.min.apply(null, vs), ymax = Math.max.apply(null, vs);
    axes(ctx, W, H, pad, ymin, ymax);
    var X0 = pad.l, X1 = W - pad.r, Y0 = pad.t, Y1 = H - pad.b;
    line(ctx, ser.map(function (p, i) {
      return [i / (ser.length - 1), (p.v - ymin) / ((ymax - ymin) || 1)];
    }), X0, X1, Y0, Y1, BLUE, 1.3);
    ctx.fillStyle = GREY; ctx.font = "11px Arial";
    for (var i = 0; i < 4; i++) {
      var k = Math.floor((ser.length - 1) * i / 3);
      ctx.fillText(ser[k].d, X0 + (X1 - X0) * i / 3 - 26, H - 6);
    }
    var hi = ser.findIndex(function (p) { return p.d >= R.holdout_start; });
    if (hi > 0) {
      var x = X0 + (X1 - X0) * hi / (ser.length - 1);
      ctx.fillStyle = "rgba(255,210,77,.07)"; ctx.fillRect(x, Y0, X1 - x, Y1 - Y0);
      ctx.fillStyle = GOLD; ctx.fillText("holdout →", x + 4, Y0 + 12);
    }
    drawn.hist = true;
  }
  $("shist-note").textContent = "Full record " + series[0].d + " → " + series[series.length - 1].d +
    " · " + series.length + " priced days" +
    (E.stats ? " · mean $" + fmt(E.stats.mean) + " · median $" + fmt(E.stats.median) +
      " · min $" + fmt(E.stats.min) + " · max $" + fmt(E.stats.max) : "") +
    ". The shaded span is the time-based holdout the shipped metrics were scored on.";

  /* ---------- model compare panel ---------- */
  var MH = [1, 2, 3, 4, 5, 6, 7];
  var cmpRows = (R.roster || []).map(function (rm) {
    var cells = MH.map(function (h) {
      var mm = (R.metrics[h].models || {})[rm.key];
      var sel2 = R.metrics[h].chosen === rm.key;
      if (!mm) return "<td>—</td>";
      if (mm.status !== "ok") return "<td>failed</td>";
      return "<td>" + (sel2 ? "<b>" : "") + fmt(mm.mae) + (sel2 ? "</b>" : "") + "</td>";
    }).join("");
    return "<tr><td>" + rm.name + "</td>" + cells + "</tr>";
  }).join("");
  $("scmp-wrap").innerHTML = '<table class="hte-tbl"><tr><th>Model — holdout MAE $/MWh</th>' +
    MH.map(function (h) { return "<th>+" + h + "d</th>"; }).join("") + "</tr>" + cmpRows +
    '<tr><td>Persistence (anchor)</td>' +
    MH.map(function (h) { return "<td>" + fmt(R.metrics[h].pers_mae) + "</td>"; }).join("") + "</tr></table>";

  /* ---------- XGBoost feature importance (model zoo) panel ---------- */
  var ZX = (X && X.zoo && X.zoo.regions) ? X.zoo.regions[R.id] : null;
  var ZFI = ZX ? ZX.featimp : null;
  function drawSxgb() {
    var cv = $("cv-sxgb"); if (!cv || !ZFI) return;
    var s = setup(cv), ctx = s[0], W = s[1], H = s[2];
    var rows = ZFI.mean_gain_share; // [[feature, share], ...] sorted desc
    var pad = { l: 92, r: 52, t: 24, b: 6 };
    var mx = 0;
    rows.forEach(function (r) { mx = Math.max(mx, r[1]); });
    mx = mx || 1;
    ctx.font = "11.5px Arial";
    ctx.fillStyle = GOLD; ctx.fillText("share of total gain (%) — mean across +1..+7d models", pad.l + 2, 14);
    rows.forEach(function (r, i) {
      var y = pad.t + i * 21, w = (W - pad.l - pad.r) * r[1] / mx;
      ctx.fillStyle = "#E6EDF5"; ctx.textAlign = "right";
      ctx.fillText(r[0], pad.l - 6, y + 12);
      ctx.textAlign = "left";
      ctx.fillStyle = GOLD; ctx.fillRect(pad.l, y + 2, w, 12);
      ctx.fillStyle = GREY; ctx.fillText(fmt(r[1] * 100, 1) + "%", pad.l + w + 5, y + 12);
    });
    ctx.textAlign = "left";
    drawn.xgb = true;
  }
  if (ZFI) {
    $("sxgb-note").textContent = "XGBoost feature importance (gain), top five: " +
      ZFI.mean_gain_share.slice(0, 5).map(function (r) {
        return r[0] + " " + fmt(r[1] * 100, 1) + "%";
      }).join(" · ") +
      ". Every bar is one of the " + ZFI.features.length + " features the shipped " +
      "models use, scored against the electricity price target (signed log price " +
      "change from the last observed price); shares are averaged across the seven " +
      "per-horizon XGBoost models, each fit on the training origins under the zoo " +
      "protocol (holdout from " + ZX.holdout_start + ").";
  }

  /* ---------- data & models panel ---------- */
  $("sdata").innerHTML =
    '<div><b>Snapshot</b> ' + D.meta.snapshot_date + ' · data window ' + D.meta.data_window + '</div>' +
    '<div><b>Prices through</b> ' + lastDate + ' · ' + series.length + ' priced days (' +
    series[0].d + ' → ' + series[series.length - 1].d + ')</div>' +
    '<div><b>Forecast issued</b> ' + R.forecast_origin + ' · ' + FC.length + ' days ahead</div>' +
    '<div><b>Holdout from</b> ' + R.holdout_start + ' · ' + R.holdout_origins + ' holdout origins of ' +
    R.n_origins + '</div>' +
    '<div style="margin-top:6px"><b>Chosen model per horizon</b> (selected on validation, scored once on the holdout):</div>';
  $("sdata-tbl").innerHTML =
    "<tr><th>Horizon</th><th>Model</th><th>MAE $</th><th>RMSE $</th><th>R²</th><th>Persistence MAE $</th><th>Skill</th><th>n</th></tr>" +
    MH.map(function (h) {
      var m = R.metrics[h];
      return '<tr><td>+' + h + 'd</td><td>' + mname(m.chosen) + '</td><td>' + fmt(m.mae) + '</td><td>' +
        fmt(m.rmse) + '</td><td>' + fmt(m.r2, 3) + '</td><td>' + fmt(m.pers_mae) + '</td><td>' +
        fmt(m.skill_pct, 1) + '%</td><td>' + m.n + '</td></tr>';
    }).join("");

  /* ---------- panels bar (river ht-lazypanels semantics) ---------- */
  var PANELS = [
    ["pb-fc", "pnl-fc", function () { drawFcChart(); }],
    ["pb-hist", "pnl-hist", function () { drawHistChart(); }],
    ["pb-cmp", "pnl-cmp", null],
    ["pb-xgb", "pnl-xgb", function () { if (!drawn.xgb) drawSxgb(); }],
    ["pb-data", "pnl-data", null],
    ["pb-tx", "pnl-tx", null]
  ];
  PANELS.forEach(function (p) {
    var btn = $(p[0]), el = $(p[1]);
    if (!btn || !el) return;
    btn.addEventListener("click", function () {
      var opening = el.classList.contains("hte-off");
      if (opening) {
        el.classList.remove("hte-off");
        btn.classList.add("htlp-on"); btn.setAttribute("aria-pressed", "true");
        if (p[2]) p[2]();
      } else {
        el.classList.add("hte-off");
        btn.classList.remove("htlp-on"); btn.setAttribute("aria-pressed", "false");
      }
    });
  });
  $("btn-panels").addEventListener("click", function () {
    var bar = $("htlp-bar"), hide = bar.style.display !== "none";
    bar.style.display = hide ? "none" : "";
    this.classList.toggle("on", !hide);
    if (hide) PANELS.forEach(function (p) {
      var el = $(p[1]), btn = $(p[0]);
      if (el) el.classList.add("hte-off");
      if (btn) { btn.classList.remove("htlp-on"); btn.setAttribute("aria-pressed", "false"); }
    });
  });

  /* ---------- view presets (river Drone/Riverbank equivalents) ---------- */
  document.querySelectorAll("#links [data-view]").forEach(function (b) {
    b.addEventListener("click", function () {
      document.querySelectorAll("#links [data-view]").forEach(function (o) { o.classList.remove("on"); });
      b.classList.add("on");
      if (window.__htEnergyView) window.__htEnergyView.set(b.getAttribute("data-view"));
    });
  });

  /* ---------- transmission flow: day state for the 3D towers ----------
     Driven by window.HTE_EXTRA.transmission (EIA-930 net interchange,
     daily, the same block the region page's Transmission panel uses).
     The 3D module script reads window.__htTxState and listens for the
     "ht-tx-day" event; the pulses on the conductors follow this day.
     Stepping the forecast playback shifts this day by the same step. */
  var TX = (X && X.transmission) || null;
  var TXREG = TX && TX.regions ? TX.regions["__RID__"] : null;
  var txIdx = -1, txPlaying = false, txTimer = null;
  function txNI(i) { return (TXREG && i >= 0 && i < TXREG.ni.length) ? TXREG.ni[i] : null; }
  function txPublish() {
    var ni = txNI(txIdx);
    window.__htTxState = { idx: txIdx, date: TX ? TX.dates[txIdx] : null, ni: ni,
                           ba: TX ? TX.ba["__RID__"] : null };
    try { window.dispatchEvent(new CustomEvent("ht-tx-day", { detail: window.__htTxState })); } catch (e) {}
    var txt;
    if (!TX || txIdx < 0) txt = "No transmission data in this build.";
    else if (ni === null || ni === undefined)
      txt = TX.dates[txIdx] + " · no interchange reading for " + TX.ba["__RID__"] + " — pulses hold";
    else txt = TX.dates[txIdx] + " · " + TX.ba["__RID__"] + " net interchange " +
      (ni > 0 ? "+" : "") + fmt(ni, 0) + " MW · " +
      (ni > 0 ? "exporting — pulses flow out of the hub"
              : ni < 0 ? "importing — pulses flow into the hub" : "balanced — pulses hold");
    var rd = $("tx-read"); if (rd) rd.textContent = txt;
    var pr = $("stx-read"); if (pr) pr.textContent = txt;
    var sl = $("tx-day"); if (sl) sl.value = String(Math.max(0, txIdx));
  }
  function txStop() {
    txPlaying = false;
    if (txTimer) { clearInterval(txTimer); txTimer = null; }
    var b = $("tx-play");
    if (b) { b.textContent = "▶ Play"; b.classList.remove("on"); }
  }
  function txSetDay(i) {
    if (!TX) return;
    txIdx = Math.max(0, Math.min(TX.dates.length - 1, i));
    txPublish();
  }
  window.__htTxShift = function (d) { if (TX && txIdx >= 0) txSetDay(txIdx + d); };
  if (TX && TXREG) {
    var txSlider = $("tx-day");
    txSlider.max = String(TX.dates.length - 1);
    txSlider.addEventListener("input", function () { txStop(); txSetDay(parseInt(txSlider.value, 10)); });
    $("tx-prev").addEventListener("click", function () { txStop(); txSetDay(txIdx - 1); });
    $("tx-next").addEventListener("click", function () { txStop(); txSetDay(txIdx + 1); });
    $("tx-play").addEventListener("click", function () {
      if (txPlaying) { txStop(); return; }
      txPlaying = true;
      this.textContent = "❚❚ Pause"; this.classList.add("on");
      if (txIdx >= TX.dates.length - 1) txSetDay(0);
      txTimer = setInterval(function () {
        if (txIdx >= TX.dates.length - 1) { txStop(); return; }
        txSetDay(txIdx + 1);
      }, 150);
    });
    var HUBLL = [__LATV__, __LONV__];
    var nearHub = function (p) {
      return Math.abs(p[0] - HUBLL[0]) < 0.05 && Math.abs(p[1] - HUBLL[1]) < 0.05;
    };
    var mine = (TX.corridors || []).filter(function (c) {
      return nearHub(c.path[0]) || nearHub(c.path[c.path.length - 1]);
    });
    $("stx-body").innerHTML =
      '<div id="stx-read" style="color:#FFD24D;font-weight:600;margin-bottom:6px"></div>' +
      mine.map(function (c) {
        return '<div style="margin-bottom:6px"><b>' + c.name + '</b> — ' + c.note +
          '. Latest ' + c.flow_label + ': ' +
          (c.latest_flow === null || c.latest_flow === undefined ? "—"
           : ((c.latest_flow > 0 ? "+" : "") + fmt(c.latest_flow, 0) + " MW")) +
          (c.latest_flow_date ? " · " + c.latest_flow_date : "") + '</div>';
      }).join("");
    $("stx-note").textContent = "The towers in this scene follow the real corridor " +
      "geography along the full line out of the hub: procedural lattice towers " +
      "(spacing widens with distance from the hub, so the whole line stays light " +
      "to render) with sagging conductors between the crossarm tips, all the way " +
      "to the far end of each corridor. Each corridor's pulses follow that " +
      "corridor's own balancing authority net interchange for the selected day " +
      "(EIA-930, the series on the region page's Transmission panel): gold is " +
      "exporting, cyan is importing, and pulse speed scales with the size of the " +
      "interchange. Step days with the POWER FLOW controls at the top of the " +
      "scene, or with the forecast playback, and use Corridor view to take in " +
      "the whole line at once.";
    var lastV = -1;
    for (var vi = TXREG.ni.length - 1; vi >= 0; vi--)
      if (TXREG.ni[vi] !== null && TXREG.ni[vi] !== undefined) { lastV = vi; break; }
    txSetDay(lastV >= 0 ? lastV : TX.dates.length - 1);
  } else {
    ["txctl", "pb-tx"].forEach(function (id) {
      var el = $(id); if (el) el.style.display = "none";
    });
  }

  setDay(-1);
})();
</script>
<script type="module">
  const stat = document.getElementById("status");
  const LAT = __LATV__, LON = __LONV__, ELEV = __ELEVV__, GEOID = __GEOIDV__;
  window.addEventListener("error", function (e) {
    stat.textContent = "3D scene error: " + (e.message || "failed to load") +
      " — the region page panels are unaffected.";
  });
  try {
    const T3 = await import("../vendor3d/three.module.min.js");
    const dep = await import("../vendor3d/dependencies.js");
    if (typeof T3.Material.prototype.onBuild !== "function")
      T3.Material.prototype.onBuild = function () {};
    const canvas = document.getElementById("scene");
    const renderer = new T3.WebGLRenderer({ canvas: canvas, antialias: true });
    renderer.xr.enabled = true;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    const scene = new T3.Scene();
    scene.background = new T3.Color(0x0e1a24);
    const camera = new T3.PerspectiveCamera(55, 1, 1, 4000000);
    // local East/Up/South frame at the hub, same construction as the river
    // 3D pages (ht-tiles3d v1): tiles are placed by an ECEF->local matrix,
    // with the up translation lowered by the site elevation + geoid height
    // so the ground sits at local y = 0.
    function ecef(lat, lon, h) {
      const p = lat * Math.PI / 180, l = lon * Math.PI / 180, a = 6378137,
        e2 = 6.69437999014e-3, n = a / Math.sqrt(1 - e2 * Math.sin(p) ** 2);
      return [(n + h) * Math.cos(p) * Math.cos(l), (n + h) * Math.cos(p) * Math.sin(l),
              (n * (1 - e2) + h) * Math.sin(p)];
    }
    function localFrame(lat, lon) {
      const p = lat * Math.PI / 180, l = lon * Math.PI / 180, o = ecef(lat, lon, 0);
      const east = [-Math.sin(l), Math.cos(l), 0],
        up = [Math.cos(p) * Math.cos(l), Math.cos(p) * Math.sin(l), Math.sin(p)],
        south = [Math.sin(p) * Math.cos(l), Math.sin(p) * Math.sin(l), -Math.cos(p)];
      const dot = (a, b) => a.reduce((v, x, i) => v + x * b[i], 0);
      const m = [...east, -dot(east, o), ...up, -dot(up, o), ...south, -dot(south, o), 0, 0, 0, 1];
      m[7] -= (ELEV + GEOID);
      return m;
    }
    const tiles = new dep.TilesRenderer(undefined);
    const draco = new dep.DRACOLoader().setDecoderPath("../vendor3d/draco/");
    tiles.registerPlugin(new dep.CesiumIonAuthPlugin({
      apiToken: "__TOKEN__", assetId: 2275207, autoRefreshToken: true,
      useRecommendedSettings: false }));
    tiles.registerPlugin(new dep.GLTFExtensionsPlugin({ dracoLoader: draco }));
    tiles.registerPlugin(new dep.TileCompressionPlugin({
      disableMipmaps: true, compressIndex: true, compressPosition: false,
      compressUvs: false, compressNormals: false }));
    tiles.errorTarget = 16;
    tiles.lruCache.minSize = 450; tiles.lruCache.maxSize = 1600;
    tiles.lruCache.minBytesSize = 256 * 1024 * 1024;
    tiles.lruCache.maxBytesSize = 512 * 1024 * 1024;
    tiles.group.matrixAutoUpdate = false;
    tiles.group.matrix.set(...localFrame(LAT, LON));
    tiles.group.updateWorldMatrix(true, false);
    scene.add(tiles.group);
    // WebXR, as on the river 3D pages: the camera rides in a rig so the
    // headset pose is relative to the scene. On desktop the rig sits at
    // the origin, so the orbit controls below drive the camera exactly
    // as before; in a headset the visitor stands at the hub (see the
    // session handlers further down).
    const rig = new T3.Group();
    scene.add(rig);
    rig.add(camera);
    // hub marker (basic materials: the tile scene is unlit)
    const gold = new T3.MeshBasicMaterial({ color: 0xffd24d });
    const pole = new T3.Mesh(new T3.CylinderGeometry(2.5, 2.5, 150, 10), gold);
    pole.position.set(0, 75, 0); scene.add(pole);
    const ball = new T3.Mesh(new T3.SphereGeometry(13, 20, 14), gold);
    ball.position.set(0, 158, 0); scene.add(ball);
    const ring = new T3.Mesh(new T3.RingGeometry(38, 46, 48),
      new T3.MeshBasicMaterial({ color: 0xffd24d, side: T3.DoubleSide }));
    ring.rotation.x = -Math.PI / 2; ring.position.set(0, 2, 0); scene.add(ring);
    // hub label — the river 3D pages carry a gold gauge label over the
    // scene (dark navy text on rgba(255,210,77,0.95)) whose text follows
    // the forecast day being shown; the energy equivalent is this canvas
    // sprite above the hub pin, redrawn by the scene UI script through
    // window.__htEnergyLabel whenever the selected day changes.
    const labelCanvas = document.createElement("canvas");
    labelCanvas.width = 640; labelCanvas.height = 160;
    const labelTex = new T3.CanvasTexture(labelCanvas);
    const labelSprite = new T3.Sprite(new T3.SpriteMaterial(
      { map: labelTex, transparent: true }));
    labelSprite.scale.set(340, 85, 1);
    labelSprite.position.set(0, 245, 0);
    scene.add(labelSprite);
    function drawHubLabel(l1, l2) {
      const g = labelCanvas.getContext("2d");
      g.clearRect(0, 0, 640, 160);
      g.fillStyle = "rgba(255,210,77,0.95)";
      g.beginPath();
      if (g.roundRect) g.roundRect(6, 6, 628, 148, 26); else g.rect(6, 6, 628, 148);
      g.fill();
      g.fillStyle = "#13233A"; g.textAlign = "center";
      var fit = function (txt, weight, size) {
        var s = size;
        g.font = weight + " " + s + "px Arial";
        while (s > 24 && g.measureText(txt).width > 596) {
          s -= 2; g.font = weight + " " + s + "px Arial";
        }
      };
      fit(l1, "700", 46); g.fillText(l1, 320, 68);
      fit(l2, "600", 39); g.fillText(l2, 320, 126);
      labelTex.needsUpdate = true;
    }
    window.__htEnergyLabel = { set: drawHubLabel };
    drawHubLabel("__NAME__", "loading prices…");
    if (window.__htEnergyLabelPending) {
      const p = window.__htEnergyLabelPending;
      drawHubLabel(p[0], p[1]);
    }
    // ---- transmission towers + animated flow (ht-energy-scene v3) ----
    // The corridor-scale transmission scene, merged into this terrain
    // page: lattice towers run along the FULL real corridor geography in
    // window.HTE_EXTRA.transmission (the same block the region page's
    // Transmission panel uses), from this hub all the way to each line's
    // far end — not just the first few kilometres. Tower spacing widens
    // with distance from the hub so the full line stays light to render.
    // Conductors are catenary-sagged curves between tower crossarm tips;
    // pulses travel the top conductor with direction and speed from the
    // selected day's EIA-930 net interchange for THAT corridor's own
    // balancing authority (the UI script publishes the day as
    // window.__htTxState; "ht-tx-day" events update it live). All
    // geometry is procedural — no external assets — and the towers are
    // plain scene objects, so they render whether or not the
    // photorealistic tiles arrive.
    let txAdvance = function () {};
    let txViewTarget = null;
    try {
      const TXD = (window.HTE_EXTRA || {}).transmission;
      if (TXD && TXD.corridors && TXD.regions) {
        const RID = "__RID__";
        const oE = ecef(LAT, LON, 0);
        const p0 = LAT * Math.PI / 180, l0 = LON * Math.PI / 180;
        const B = {
          east: [-Math.sin(l0), Math.cos(l0), 0],
          up: [Math.cos(p0) * Math.cos(l0), Math.cos(p0) * Math.sin(l0), Math.sin(p0)],
          south: [Math.sin(p0) * Math.cos(l0), Math.sin(p0) * Math.sin(l0), -Math.cos(p0)] };
        const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        function toLocal(lat, lon) {
          // corridor ground points are evaluated at the hub's own
          // ellipsoidal ground height (ELEV + GEOID), the same flat
          // seating the hub pole uses: scene y ~ 0 along the line,
          // instead of the bare ellipsoid surface, which sits
          // ELEV + GEOID metres below the real terrain.
          const e = ecef(lat, lon, ELEV + GEOID);
          const d = [e[0] - oE[0], e[1] - oE[1], e[2] - oE[2]];
          return new T3.Vector3(dot3(B.east, d),
                                dot3(B.up, d) - (ELEV + GEOID),
                                dot3(B.south, d));
        }
        // corridors touching this hub, oriented away from it
        const mine = [];
        for (const c of TXD.corridors) {
          const path = c.path.map(q => [q[0], q[1]]);
          const dA = Math.hypot(path[0][0] - LAT, path[0][1] - LON);
          const dB = Math.hypot(path[path.length - 1][0] - LAT,
                                path[path.length - 1][1] - LON);
          if (Math.min(dA, dB) > 0.05) continue;
          const rev = dB < dA;
          if (rev) path.reverse();
          mine.push({ id: c.id, name: c.name, flowBa: c.flow_ba,
                      reversed: rev,
                      pts: path.map(q => toLocal(q[0], q[1])) });
        }
        if (mine.length) {
          // lattice tower member table (tower frame: x = crossarm axis,
          // z = line direction, y = up; metres, scene scale ~85 m tall)
          const LVL = [[0, 13.0], [18, 9.5], [36, 6.8], [52, 4.6],
                       [64, 3.9], [78, 3.3], [85, 3.0]];
          const wAt = y => {
            for (let i = 0; i < LVL.length - 1; i++) {
              const a = LVL[i], b = LVL[i + 1];
              if (y >= a[0] && y <= b[0])
                return a[1] + (b[1] - a[1]) * (y - a[0]) / (b[0] - a[0]);
            }
            return 3.0;
          };
          const MEMBERS = [];
          const beam = (a, b, t) =>
            MEMBERS.push([a[0], a[1], a[2], b[0], b[1], b[2], t]);
          for (const sx of [-1, 1]) for (const sz of [-1, 1])
            for (let i = 0; i < LVL.length - 1; i++) {
              const y1 = LVL[i][0], y2 = LVL[i + 1][0];
              beam([sx * wAt(y1), i === 0 ? -25 : y1, sz * wAt(y1) * 0.78],
                   [sx * wAt(y2), y2, sz * wAt(y2) * 0.78], i === 0 ? 1.5 : 1.0);
            }
          for (const y of [18, 36, 52, 64, 78]) {
            const w = wAt(y), d = w * 0.78;
            beam([-w, y, -d], [w, y, -d], 0.7); beam([-w, y, d], [w, y, d], 0.7);
            beam([-w, y, -d], [-w, y, d], 0.7); beam([w, y, -d], [w, y, d], 0.7);
          }
          for (const pr of [[0, 18], [18, 36], [36, 52]]) {
            const w1 = wAt(pr[0]), w2 = wAt(pr[1]), d1 = w1 * 0.78, d2 = w2 * 0.78;
            for (const s of [-1, 1]) {
              beam([-w1, pr[0], s * d1], [w2, pr[1], s * d2], 0.55);
              beam([w1, pr[0], s * d1], [-w2, pr[1], s * d2], 0.55);
              beam([s * w1, pr[0], -d1], [s * w2, pr[1], d2], 0.55);
              beam([s * w1, pr[0], d1], [s * w2, pr[1], -d2], 0.55);
            }
          }
          const ARMS = [62, 72, 82];
          for (const y of ARMS) {
            beam([-24, y, 0], [24, y, 0], 1.0);
            for (const s of [-1, 1]) {
              beam([s * 16, y, 0], [s * 3.5, y - 10, 0], 0.6);
              beam([s * 22, y, 0], [s * 22, y - 3, 0], 0.5);
            }
          }
          beam([-6, 85, 0], [6, 85, 0], 0.8);
          beam([-5, 85, 0], [-5, 89, 0], 0.6); beam([5, 85, 0], [5, 89, 0], 0.6);
          const ATTACH = [];
          for (const y of ARMS) for (const s of [-1, 1]) ATTACH.push([s * 22, y - 3, 0]);
          ATTACH.push([-5, 89, 0], [5, 89, 0]);
          // member matrices (unit box stretched between two points)
          const upAxis = new T3.Vector3(0, 1, 0);
          const MEMBER_MATS = MEMBERS.map(m => {
            const a = new T3.Vector3(m[0], m[1], m[2]);
            const b = new T3.Vector3(m[3], m[4], m[5]);
            const dir = b.clone().sub(a), len = dir.length();
            const q = new T3.Quaternion().setFromUnitVectors(upAxis, dir.normalize());
            return new T3.Matrix4().compose(
              a.add(b).multiplyScalar(0.5), q, new T3.Vector3(m[6], len, m[6]));
          });
          // place towers along each FULL corridor — a node at the hub,
          // towers along the line, and a node at the far end — with
          // conductors strung between consecutive nodes. Spacing widens
          // with distance from the hub (450 m near the hub, as this
          // scene has always had, out to 3.6 km in the far field) so an
          // 800 km line stays a few hundred towers.
          const FIRST = 130;
          const spacingAt = s => s < 6000 ? 450 : s < 30000 ? 900 :
            s < 120000 ? 1800 : 3600;
          const BA2RID = {};
          for (const r2 in (TXD.ba || {})) BA2RID[TXD.ba[r2]] = r2;
          const END_NAMES = {
            coi: ["Mid-Columbia", "CAISO NP15"],
            path26: ["CAISO NP15", "SP15 (Southern California)"],
            wor: ["Mead · Hoover Dam", "Palo Verde"]
          };
          const gi = ATTACH.findIndex(a => a[0] === 22 && a[1] === 79);
          const instMats = [], linePos = [], corSets = [];
          let towerCount = 0;
          for (const cor of mine) {
            const pts = cor.pts, cum = [0];
            for (let i = 1; i < pts.length; i++)
              cum.push(cum[i - 1] + pts[i].distanceTo(pts[i - 1]));
            const total = cum[cum.length - 1];
            function pointAt(s) {
              let i = 1;
              while (i < cum.length - 1 && cum[i] < s) i++;
              const f = (s - cum[i - 1]) / Math.max(1e-6, cum[i] - cum[i - 1]);
              return pts[i - 1].clone().lerp(pts[i], f);
            }
            const thetaAt = s => {
              const a = pointAt(Math.max(0, s - 40)),
                    b = pointAt(Math.min(total, s + 40));
              return Math.atan2(b.x - a.x, b.z - a.z);
            };
            // nodes: the hub itself, the towers, and the far end
            const nodes = [{ pos: pts[0].clone(), theta: thetaAt(0) }];
            for (let s = FIRST; s <= total - 200; s += spacingAt(s)) {
              const pos = pointAt(s);
              // seat the tower on the tangent-plane ground at its own
              // lat/lon: interpolating y between distant waypoints would
              // sink far towers by the Earth-curvature drop of the
              // waypoint leg (hundreds of metres over ~90 km).
              pos.y = toLocal(LAT + (-pos.z) / 111132.92,
                              LON + pos.x / (111319.49 * Math.cos(p0))).y;
              nodes.push({ pos, theta: thetaAt(s) });
            }
            nodes.push({ pos: pts[pts.length - 1].clone(), theta: thetaAt(total) });
            towerCount += nodes.length - 2;
            for (let k = 1; k + 1 < nodes.length; k++) {
              const nd = nodes[k];
              const tr = new T3.Matrix4().makeTranslation(nd.pos.x, nd.pos.y, nd.pos.z)
                .multiply(new T3.Matrix4().makeRotationY(nd.theta));
              for (const mm of MEMBER_MATS) instMats.push(tr.clone().multiply(mm));
            }
            const world = nodes.map(nd => {
              const rot = new T3.Matrix4().makeRotationY(nd.theta);
              return ATTACH.map(a => new T3.Vector3(a[0], a[1], a[2])
                .applyMatrix4(rot).add(nd.pos));
            });
            const sagMid = (A, Bv) => {
              const mid = A.clone().add(Bv).multiplyScalar(0.5);
              // sag capped: at far-field spacing the raw 3.2% sag would
              // exceed the tower height and bury the conductor
              mid.y -= Math.min(A.distanceTo(Bv) * 0.032, 24);
              return mid;
            };
            for (let k = 0; k + 1 < nodes.length; k++)
              for (let a = 0; a < ATTACH.length; a++) {
                const curve = new T3.QuadraticBezierCurve3(
                  world[k][a], sagMid(world[k][a], world[k + 1][a]), world[k + 1][a]);
                const sp = curve.getPoints(18);
                for (let j = 0; j + 1 < sp.length; j++)
                  linePos.push(sp[j].x, sp[j].y, sp[j].z,
                               sp[j + 1].x, sp[j + 1].y, sp[j + 1].z);
              }
            const curves = [];
            for (let k = 0; k + 1 < nodes.length; k++)
              curves.push(new T3.QuadraticBezierCurve3(
                world[k][gi], sagMid(world[k][gi], world[k + 1][gi]), world[k + 1][gi]));
            const lens = curves.map(c => c.getLength());
            // this corridor's own driving series: its balancing
            // authority's net interchange (the hub scene's rule)
            const srcRid = BA2RID[cor.flowBa];
            const niSeries = (TXD.regions[srcRid] || {}).ni || [];
            let maxAbs = 0;
            for (const v of niSeries)
              if (v !== null && v !== undefined) maxAbs = Math.max(maxAbs, Math.abs(v));
            corSets.push({
              id: cor.id, name: cor.name, reversed: cor.reversed,
              curves, lens, total: lens.reduce((x, y) => x + y, 0),
              pathTotal: total,
              endPos: nodes[nodes.length - 1].pos.clone(),
              midPos: pointAt(total / 2),
              srcRid, niSeries, maxAbs,
              // flow direction along the path (away from this hub) when
              // the source authority exports: +1 when the source hub is
              // THIS hub; when the source is the far end, exporting
              // there sends flow toward this hub, against the path.
              flowSign: srcRid === RID ? 1 : -1,
              dir: 0, speed: 0, ni: null,
              geo: null, mat: null, n: 0, offs: []
            });
          }
          const towerMesh = new T3.InstancedMesh(
            new T3.BoxGeometry(1, 1, 1),
            new T3.MeshBasicMaterial({ color: 0xc9d4df }), instMats.length);
          instMats.forEach((m, i) => towerMesh.setMatrixAt(i, m));
          towerMesh.instanceMatrix.needsUpdate = true;
          towerMesh.frustumCulled = false;
          scene.add(towerMesh);
          const lg = new T3.BufferGeometry();
          lg.setAttribute("position", new T3.Float32BufferAttribute(linePos, 3));
          const conductors = new T3.LineSegments(
            lg, new T3.LineBasicMaterial({ color: 0x46536a }));
          conductors.frustumCulled = false;
          scene.add(conductors);
          // far-end markers + corridor name labels (corridor scale, so
          // they read from Corridor view and stay out of the way at the
          // hub): a gold pole and ball at each line's far end with the
          // end place's name, and the corridor's name at its midpoint
          function makeLabel(w, h) {
            const cv = document.createElement("canvas");
            cv.width = w; cv.height = h;
            const tex = new T3.CanvasTexture(cv);
            const sp = new T3.Sprite(new T3.SpriteMaterial(
              { map: tex, transparent: true, depthWrite: false }));
            sp.userData = { cv, tex };
            return sp;
          }
          function fitFont(g, txt, weight, size, maxW) {
            let s = size;
            g.font = weight + " " + s + "px Arial";
            while (s > 20 && g.measureText(txt).width > maxW) {
              s -= 4; g.font = weight + " " + s + "px Arial";
            }
          }
          for (const cs of corSets) {
            const ep = cs.endPos;
            const epole = new T3.Mesh(
              new T3.CylinderGeometry(14, 14, 850, 8), gold);
            epole.position.set(ep.x, ep.y + 425, ep.z); scene.add(epole);
            const eball = new T3.Mesh(new T3.SphereGeometry(70, 16, 12), gold);
            eball.position.set(ep.x, ep.y + 880, ep.z); scene.add(eball);
            const names = END_NAMES[cs.id] || [cs.name, ""];
            const endName = cs.reversed ? names[0] : names[1];
            const esp = makeLabel(1024, 256);
            const eg = esp.userData.cv.getContext("2d");
            eg.textAlign = "center";
            fitFont(eg, endName, "700", 84, 960);
            eg.fillStyle = "#FFFFFF";
            eg.fillText(endName, 512, 104);
            fitFont(eg, cs.name, "600", 52, 960);
            eg.fillStyle = "#FFD24D";
            eg.fillText(cs.name, 512, 190);
            esp.userData.tex.needsUpdate = true;
            esp.scale.set(12800, 3200, 1);
            esp.position.set(ep.x, ep.y + 2500, ep.z);
            scene.add(esp);
            const mp = cs.midPos;
            const msp = makeLabel(1024, 128);
            const mg = msp.userData.cv.getContext("2d");
            mg.textAlign = "center";
            fitFont(mg, cs.name, "600", 64, 960);
            mg.fillStyle = "#8FC1F2";
            mg.fillText(cs.name, 512, 86);
            msp.userData.tex.needsUpdate = true;
            msp.scale.set(15000, 1875, 1);
            msp.position.set(mp.x, mp.y + 1700, mp.z);
            scene.add(msp);
          }
          // Corridor view framing (used by the view presets below):
          // centre the region's longest corridor and pull back far
          // enough to take the whole line in
          let cvBest = null;
          for (const cs of corSets)
            if (!cvBest || cs.pathTotal > cvBest.pathTotal) cvBest = cs;
          if (cvBest) window.__htTxCorridorView = {
            target: cvBest.midPos.clone(),
            dist: Math.min(1500000, Math.round(cvBest.pathTotal * 1.45)) };
          // flow pulses (soft glow sprites travelling the top
          // conductor), one set per corridor
          const glowC = document.createElement("canvas");
          glowC.width = glowC.height = 64;
          const gg = glowC.getContext("2d");
          const grad = gg.createRadialGradient(32, 32, 2, 32, 32, 30);
          grad.addColorStop(0, "rgba(255,255,255,1)");
          grad.addColorStop(0.4, "rgba(255,255,255,.55)");
          grad.addColorStop(1, "rgba(255,255,255,0)");
          gg.fillStyle = grad; gg.fillRect(0, 0, 64, 64);
          const glowTex = new T3.CanvasTexture(glowC);
          for (const cs of corSets) {
            const n = Math.max(6, Math.min(340, Math.round(cs.total / 2500)));
            const geo = new T3.BufferGeometry();
            geo.setAttribute("position",
              new T3.Float32BufferAttribute(new Float32Array(n * 3), 3));
            const mat = new T3.PointsMaterial({ size: 34, map: glowTex,
              transparent: true, depthWrite: false,
              blending: T3.AdditiveBlending, color: 0xffd24d,
              sizeAttenuation: true });
            const points = new T3.Points(geo, mat);
            points.frustumCulled = false;
            scene.add(points);
            cs.geo = geo; cs.mat = mat; cs.n = n;
            cs.offs = Array.from({ length: n }, (_, i) => i * cs.total / n);
          }
          // per-corridor day state: each corridor follows its own
          // authority's interchange on the published day
          let curTxIdx = -1;
          function applyTxDay(idx) {
            curTxIdx = idx;
            for (const cs of corSets) {
              const ni = (idx >= 0 && idx < cs.niSeries.length)
                ? cs.niSeries[idx] : null;
              cs.ni = (ni === undefined) ? null : ni;
              if (cs.ni === null) { cs.speed = 0; continue; }
              cs.dir = (cs.ni > 0 ? 1 : cs.ni < 0 ? -1 : 0) * cs.flowSign;
              cs.speed = cs.ni === 0 ? 0
                : 90 + 430 * Math.min(1, Math.abs(cs.ni) / (cs.maxAbs || 1));
              cs.mat.color.setHex(cs.ni > 0 ? 0xffd24d : 0x7ae0ff);
            }
          }
          applyTxDay(window.__htTxState && typeof window.__htTxState.idx === "number"
            ? window.__htTxState.idx : TXD.dates.length - 1);
          window.addEventListener("ht-tx-day", e => {
            if (e.detail && typeof e.detail.idx === "number")
              applyTxDay(e.detail.idx);
          });
          const tmpP = new T3.Vector3();
          function pathPoint(cs, s) {
            s = ((s % cs.total) + cs.total) % cs.total;
            let i = 0;
            while (i < cs.lens.length - 1 && s > cs.lens[i]) { s -= cs.lens[i]; i++; }
            return cs.curves[i].getPointAt(Math.min(1, s / cs.lens[i]), tmpP);
          }
          txAdvance = function (dtMs) {
            // pulse size and speed scale up as the camera pulls back,
            // so the flow stays readable from Corridor view; at hub
            // distance both are the scene's long-standing values
            const camD = txViewTarget
              ? camera.position.distanceTo(txViewTarget) : 2400;
            const zoom = Math.min(90, Math.max(1, camD / 2400));
            const psz = 34 * Math.min(90, zoom);
            for (const cs of corSets) {
              if (!cs.geo) continue;
              if (cs.mat.size !== psz) cs.mat.size = psz;
              const ds = cs.dir * cs.speed * zoom * dtMs / 1000;
              const arr = cs.geo.attributes.position.array;
              for (let i = 0; i < cs.n; i++) {
                cs.offs[i] += ds;
                const p = pathPoint(cs, cs.offs[i]);
                arr[i * 3] = p.x; arr[i * 3 + 1] = p.y; arr[i * 3 + 2] = p.z;
              }
              cs.geo.attributes.position.needsUpdate = true;
            }
          };
          txAdvance(0);
          window.__htTxScene = {
            corridors: mine.map(c => c.name), towers: towerCount,
            instances: instMats.length,
            state: () => {
              const flows = {};
              for (const cs of corSets)
                flows[cs.id] = { ni: cs.ni, dir: cs.dir,
                                 speed: Math.round(cs.speed) };
              const prim = corSets.find(c => c.srcRid === RID) || corSets[0];
              return { day: curTxIdx,
                       date: curTxIdx >= 0 ? TXD.dates[curTxIdx] : null,
                       dir: prim ? prim.dir : 0,
                       speed: prim ? Math.round(prim.speed) : 0,
                       flows };
            },
            pulse: id => {
              const cs = (id && corSets.find(c => c.id === id)) || corSets[0];
              if (!cs || !cs.geo) return null;
              const a = cs.geo.attributes.position.array;
              return [a[0], a[1], a[2]];
            }
          };
        }
      }
    } catch (txErr) {
      stat.textContent = "Transmission towers unavailable: " +
        String(txErr && txErr.message || txErr).slice(0, 140);
    }
    // simple orbit controls (drag / wheel / touch), target at the hub
    let az = 0.7, el = 0.9, dist = 2100;
    const target = new T3.Vector3(0, 0, 0);
    txViewTarget = target;
    function placeCam() {
      camera.position.set(
        target.x + dist * Math.cos(el) * Math.sin(az),
        target.y + dist * Math.sin(el),
        target.z + dist * Math.cos(el) * Math.cos(az));
      camera.lookAt(target);
    }
    let drag = null;
    canvas.addEventListener("pointerdown", e => {
      drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener("pointermove", e => {
      if (!drag) return;
      az -= (e.clientX - drag[0]) * 0.005;
      el = Math.min(1.45, Math.max(0.12, el + (e.clientY - drag[1]) * 0.005));
      drag = [e.clientX, e.clientY]; placeCam(); });
    canvas.addEventListener("pointerup", () => { drag = null; });
    canvas.addEventListener("wheel", e => {
      e.preventDefault();
      dist = Math.min(1600000, Math.max(120, dist * (e.deltaY > 0 ? 1.12 : 0.89)));
      placeCam(); }, { passive: false });
    let models = 0, errors = 0;
    setTimeout(() => {
      if (!models) stat.textContent = "3D tiles have not arrived yet — they stream live from " +
        "Cesium ion / Google Photorealistic 3D Tiles; if this persists, check the connection " +
        "and keep the page open. The region page panels are unaffected.";
    }, 25000);
    tiles.addEventListener("load-model", () => {
      models++;
      stat.textContent = "3D tiles streaming · " + models + " tile models loaded" +
        (errors ? " · " + errors + " errors" : "") + " · drag to orbit, scroll to zoom";
    });
    tiles.addEventListener("load-error", () => { errors++; });
    const resV = new T3.Vector2(1, 1);
    function resize() {
      renderer.setSize(window.innerWidth, window.innerHeight, false);
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
    }
    window.addEventListener("resize", resize);
    resize(); placeCam();
    // camera view presets, wired to the Hub view / Wide view buttons in
    // #links (the energy equivalents of the river pages' Drone /
    // Riverbank view buttons).
    window.__htEnergyView = { set: function (v) {
      if (v === "wide") { target.set(0, 0, 0); az = 0.7; el = 0.55; dist = 5200; }
      else if (v === "corridor" && window.__htTxCorridorView) {
        const cv = window.__htTxCorridorView;
        target.copy(cv.target); az = 0.7; el = 0.58; dist = cv.dist;
      }
      else { target.set(0, 0, 0); az = 0.7; el = 0.9; dist = 2100; }
      placeCam();
    } };
    // Enter VR: the button appears only when an immersive-vr session is
    // available. On session start the camera drops to eye height near
    // the hub pin; the desktop orbit position is restored on exit.
    const vrbtn = document.getElementById("vrbtn");
    let savedCamPos = null;
    renderer.xr.addEventListener("sessionstart", () => {
      savedCamPos = camera.position.clone();
      camera.position.set(0, 1.7, 55);
    });
    renderer.xr.addEventListener("sessionend", () => {
      if (savedCamPos) camera.position.copy(savedCamPos);
      placeCam();
    });
    if (navigator.xr && navigator.xr.isSessionSupported) {
      navigator.xr.isSessionSupported("immersive-vr").then(ok => {
        if (!ok) return;
        vrbtn.style.display = "block";
        vrbtn.addEventListener("click", async () => {
          try {
            const cur = renderer.xr.getSession();
            if (cur) { cur.end(); return; }
            const session = await navigator.xr.requestSession("immersive-vr",
              { optionalFeatures: ["local-floor", "bounded-floor"] });
            session.addEventListener("end", () => { vrbtn.textContent = "ENTER VR"; });
            await renderer.xr.setSession(session);
            vrbtn.textContent = "EXIT VR";
          } catch (e) {
            stat.textContent = "VR session failed: " +
              String(e && e.message || e).slice(0, 160);
          }
        });
      }).catch(() => {});
    }
    window.__htEnergyTiles = { models: () => models, errors: () => errors };
    let lastTickMs = performance.now();
    renderer.setAnimationLoop(function tick() {
      const nowMs = performance.now();
      const dtMs = Math.min(120, nowMs - lastTickMs); lastTickMs = nowMs;
      try {
        txAdvance(dtMs);
        tiles.setCamera(camera);
        renderer.getDrawingBufferSize(resV);
        tiles.setResolution(camera, resV);
        tiles.update();
        renderer.render(scene, camera);
      } catch (err) {
        stat.textContent = "3D tiles failed: " + String(err && err.message || err).slice(0, 200);
      }
    });
  } catch (err) {
    stat.textContent = "3D tiles failed to load: " +
      String(err && err.message || err).slice(0, 200) +
      " — the region page panels are unaffected.";
  }
</script>
</body></html>
"""


TEXAS_CSS = """
.tx-condgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.tx-cond{background:#101E30;border:1px solid #22344C;border-radius:12px;padding:10px 12px}
.tx-cond-k{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#8FC1F2}
.tx-cond-v{font-size:13px;color:#F5F6F2;margin-top:4px}
canvas.tx-spark{width:100%;display:block}
canvas.tx-chart{width:100%;display:block}
td.best{background:#8FC1F2;color:#0B1220;font-weight:700}
#tx-bt-btns button.on{background:#8FC1F2;color:#0B1220}
#tx-limits{margin:0;padding-left:18px;color:#9FB3C8;font-size:12.5px;line-height:1.55}
"""


def texas_page():
    """Texas / ERCOT region page. Same ht-statsview chrome as the other
    region pages; every number is rendered by build/texas_region.js
    from energy/texas_data.js, which build/texas_pipeline.py computes
    in this same build (full 14-model roster on the merged Texas frame
    plus the XGBoost feature-importance panel)."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Energy region · HydroTwin (merged twin) — ERCOT Texas</title>
<style>/* ht-statsview v1 (shared with the river station pages) */
{CSS}
{EXTRA_CSS}</style>
<style>{TEXAS_CSS}</style></head>
<body><div class="hts-wrap">
  <header class="hts-header">
    <div class="hts-title">
      <h1>ERCOT Texas — Trinity River</h1>
      <div class="hts-sub">ERCOT North hub (HB_NORTH) — day-ahead settlement point price, daily mean of hourly prices ($/MWh), from ERCOT's Historical DAM Load Zone and Hub Prices (NP4-180-ER)</div>
      <div class="hts-sub2">Wholesale electricity price twin — the fourth energy region, trained inside this merged build on the merged Texas frame: ERCOT prices + EIA-930 demand + Trinity River flow + Texas SCAN soil + Open-Meteo weather and snow + Epoch AI Texas data centers, with the full shared roster per horizon, selected on validation, scored on a time based holdout against persistence.</div>
      <span class="hts-span" id="tx-span"></span>
    </div>
    <nav class="hts-nav">
      <a class="hts-navbtn" href="../index.html">← River map</a>
      <a class="hts-navbtn" href="index.html">Energy regions</a>
      <a class="hts-navbtn" href="palo.html">Palo Verde</a>
      <a class="hts-navbtn" href="np15.html">CAISO NP15</a>
      <a class="hts-navbtn" href="midc.html">Mid-Columbia</a>
      <a class="hts-navbtn" href="../mlops.html">MLOps</a>
    </nav>
  </header>

  <div class="hts-ctl" style="margin-top:14px">
    <a class="hts-navbtn" href="#sec-history">Price history</a>
    <a class="hts-navbtn" href="#sec-backtest">Walk-forward test</a>
    <a class="hts-navbtn" href="#sec-forecast">7-day forecast</a>
    <a class="hts-navbtn" href="#sec-stats">Model statistics</a>
    <a class="hts-navbtn" href="#sec-xgb">XGBoost feature importance</a>
    <a class="hts-navbtn" href="#sec-cond">Conditions</a>
    <a class="hts-navbtn" href="#sec-prov">Data provenance</a>
  </div>

  <section class="hts-cards" id="tx-cards" aria-label="Region statistics"></section>

  <section class="hts-sec" id="sec-history">
    <h2>Price history</h2>
    <canvas id="tx-history" class="tx-chart" data-h="250"></canvas>
    <p class="hts-note" id="tx-history-note"></p>
  </section>

  <section class="hts-sec" id="sec-backtest">
    <h2>Moving forecast — holdout walk-forward</h2>
    <div class="hts-ctl" id="tx-bt-btns"></div>
    <canvas id="tx-bt" class="tx-chart" data-h="260"></canvas>
    <p class="hts-note" id="tx-bt-note"></p>
  </section>

  <section class="hts-sec" id="sec-forecast">
    <h2>7-day forecast</h2>
    <canvas id="tx-forecast" class="tx-chart" data-h="240"></canvas>
    <table class="hts-tbl" id="tx-fc-table" style="margin-top:10px"></table>
    <p class="hts-note" id="tx-fc-note"></p>
  </section>

  <section class="hts-sec" id="sec-stats">
    <h2>Model statistics</h2>
    <table class="hts-tbl" id="tx-stats"></table>
    <p class="hts-note">Same protocol as the other regions: the winner of each horizon is picked on a validation slice (the last 20 percent of the training period), refit on the full training period, and scored once on the holdout. Skill is measured against persistence (tomorrow's price = today's).</p>
  </section>

  <section class="hts-sec" id="sec-compare">
    <h2>Model compare — the full shared roster</h2>
    <table class="hts-tbl" id="tx-compare"></table>
    <p class="hts-note">Highlighted cell = the model that won that horizon's validation round and produced the issued forecast above. Every model's holdout MAE is shown, good and bad, exactly as on the other region pages.</p>
  </section>

  <section class="hts-sec" id="sec-xgb">
    <h2>XGBoost feature importance — what drives the ERCOT price in the merged Texas frame</h2>
    <canvas id="tx-xgb" class="tx-chart" data-h="480"></canvas>
    <p class="hts-note" id="tx-xgb-note"></p>
    <table class="hts-tbl" id="tx-xgb-families" style="margin-top:10px"></table>
    <p class="hts-note">The families are the point of this panel: EIA / ERCOT market data (price history, Henry Hub gas, EIA-930 demand), Texas data-center capacity (Epoch AI), Trinity River flow (USGS), snow (Open-Meteo snowfall — Texas has no SNOTEL stations), soil moisture (NRCS SCAN), temperature and precipitation (Open-Meteo), and calendar effects, all read by one model against the same target. Gain measures how much each feature's splits reduce the training loss; it is a statement about the fitted trees, not a causal claim.</p>
  </section>

  <section class="hts-sec" id="sec-cond">
    <h2>Current conditions — the drivers at the forecast origin</h2>
    <div class="tx-condgrid" id="tx-cond"></div>
    <table class="hts-tbl" id="tx-feat-table" style="margin-top:12px"></table>
  </section>

  <section class="hts-sec" id="sec-prov">
    <h2>Data provenance — every feed named</h2>
    <table class="hts-tbl" id="tx-prov"></table>
    <h3>Limitations, stated plainly</h3>
    <ul id="tx-limits"></ul>
    <p class="hts-note" id="tx-mlops"></p>
  </section>

</div>
<script src="texas_data.js"></script>
<script src="texas_region.js"></script>
</body></html>"""


def scene_page(rid, token):
    g = HUB_GEO[rid]
    name = dict(REGIONS)[rid]
    s = SCENE_PAGE
    s = s.replace("__TOKEN__", token)
    s = s.replace("__LAZY_CSS__", LAZYPANELS_CSS)
    s = s.replace("__SCENE_CSS__", SCENE_CSS)
    s = s.replace("__NAME__", name)
    s = s.replace("__PLACE__", g["place"])
    s = s.replace("__NOTE__", g["note"])
    s = s.replace("__TXNOTE__", TX_SCENE_NOTE[rid])
    s = s.replace("__LAT__", f"{g['lat']:.4f}° N")
    s = s.replace("__LON__", f"{abs(g['lon']):.4f}° W")
    s = s.replace("__LATV__", repr(g["lat"]))
    s = s.replace("__LONV__", repr(g["lon"]))
    s = s.replace("__ELEVV__", repr(g["elev"]))
    s = s.replace("__GEOIDV__", repr(g["geoid"]))
    s = s.replace("__RID__", rid)
    switch = "".join(
        f'<button type="button" class="on">{n} · this scene</button>'
        if o == rid else
        f'<a href="{o}-3d.html">{n} 3D terrain</a>'
        for o, n in REGIONS)
    s = s.replace("__SWITCH__", switch)
    return s


def main():
    _reconcile_energy_ws()
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(RIVER, SITE, ignore=shutil.ignore_patterns(".git"))
    en = SITE / "energy"
    en.mkdir()
    shutil.copy(ENERGY_WS / "site" / "data.js", en / "data.js")
    shutil.copy(BUILD / "energy_extra.js", en / "energy_extra.js")
    shutil.copy(BUILD / "energy_region.js", en / "energy_region.js")
    shutil.copy(BUILD / "energy_hub.js", en / "energy_hub.js")
    shutil.copy(BUILD / "energy_tx3d.js", en / "energy_tx3d.js")
    token = _ion_token()
    for rid, _ in REGIONS:
        (en / f"{rid}.html").write_text(region_page(rid))
        (en / f"{rid}-3d.html").write_text(scene_page(rid, token))
    (en / "index.html").write_text(HUB)

    # --- Texas / ERCOT region (build/texas_pipeline.py): trains the
    # full 14-model roster on the merged Texas frame inside this build
    # and writes energy/texas_data.js; the page + renderers follow the
    # same pattern as the other regions. Strict like gen_energy_extra:
    # a Texas failure fails the build rather than silently dropping
    # the region.
    import sys
    if str(BUILD) not in sys.path:
        sys.path.insert(0, str(BUILD))
    import texas_pipeline
    texas_pipeline.run(en)
    shutil.copy(BUILD / "texas_region.js", en / "texas_region.js")
    shutil.copy(BUILD / "texas_hub.js", en / "texas_hub.js")
    (en / "texas.html").write_text(texas_page())

    # --- patch the merged index only ---
    idx = SITE / "index.html"
    s = idx.read_text()
    # 1) energy group in the station panel, right after the river list
    anchor = "</ul>"
    pos = s.find('id="stpanel"')
    end = s.find(anchor, pos)
    assert pos != -1 and end != -1, "stpanel list not found"
    energy_group = (
        '</ul><h3>Energy price regions</h3><ul>'
        '<li><a href="energy/palo.html"><span class="sid">PALO VERDE</span><br>Palo Verde — Southwest (Colorado River)</a></li>'
        '<li><a href="energy/np15.html"><span class="sid">CAISO NP15</span><br>CAISO NP15 — Northern California</a></li>'
        '<li><a href="energy/midc.html"><span class="sid">MID-COLUMBIA</span><br>Mid-Columbia — Pacific Northwest</a></li>'
        '<li><a href="energy/texas.html"><span class="sid">ERCOT TEXAS</span><br>ERCOT Texas — Trinity River</a></li>'
        '<li><a href="energy/index.html"><span class="sid">ENERGY</span><br>All energy regions →</a></li>')
    s = s[:end] + energy_group + s[end:]
    # 2) energy link beside the MLOps link
    mlops = 'MLOps &mdash; Level 2 pipeline status &rarr;</a>'
    assert mlops in s, "mlops link not found"
    s = s.replace(mlops, mlops + ' &nbsp;·&nbsp; <a href="energy/index.html" style="color:#8FC1F2;font-weight:bold">Energy Price Twin &rarr;</a>', 1)
    # 3) title note: keep original title; add merged marker in the help card text
    s = s.replace("HydroTwin VR · US river gauges",
                  "HydroTwin VR · US river gauges + 4 energy price regions (merged twin)", 1)
    idx.write_text(s)
    print("site assembled at", SITE)
    total = sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file())
    print("total bytes:", total)


if __name__ == "__main__":
    main()
