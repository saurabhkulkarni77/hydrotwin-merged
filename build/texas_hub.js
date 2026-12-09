// Texas / ERCOT hub card (build/texas_hub.js). Appends the fourth
// region's card to the energy hub from window.HTE_TEXAS (produced by
// build/texas_pipeline.py). The three shipped regions' cards, pooled
// table and prose are rendered by energy_hub.js and are not touched.
(function () {
  var R = window.HTE_TEXAS;
  var grid = document.getElementById("hub-cards");
  if (!R || !grid) return;
  function fmt(v, d) {
    if (v == null || !isFinite(v)) return "n/a";
    return Number(v).toLocaleString("en-US",
      { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  var m1 = R.metrics["1"];
  var a = document.createElement("a");
  a.className = "hubcard";
  a.href = "texas.html";
  a.innerHTML =
    '<span class="tag" style="background:#3d2f16;color:#ffb454">' +
    "NEW · FOURTH REGION</span><h3>" + R.name + "</h3>" +
    '<div class="hubline">' + R.hub + "</div>" +
    '<div class="hubstats">' +
    "<span><b>" + fmt(R.price_rows, 0) + "</b> daily prices</span>" +
    "<span>latest <b>$" + fmt(R.latest.last_price, 2) + "</b></span>" +
    "<span>+1d MAE <b>$" + fmt(m1.mae, 2) + "</b></span>" +
    "<span>skill <b>" + fmt(m1.skill_pct, 1) + "%</b></span>" +
    "<span>data centers <b>" + fmt(R.latest.dc_mw, 0) + " MW</b></span>" +
    "</div>" +
    '<div class="hubline">Full 14-model roster on the merged Texas ' +
    "frame (ERCOT prices + EIA-930 demand + Trinity River + Texas " +
    "SCAN soil + Open-Meteo weather/snow + Epoch AI data centers), " +
    "plus the XGBoost feature-importance panel.</div>";
  grid.appendChild(a);
})();
