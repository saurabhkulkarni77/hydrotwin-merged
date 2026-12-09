// Texas / ERCOT hub card (build/texas_hub.js). Appends the fourth
// region's card to the energy hub from window.HTE_TEXAS (produced by
// build/texas_pipeline.py), in the same hts-card shape energy_hub.js
// renders for the three shipped regions. Their cards, the pooled table
// and the hub prose are not touched.
(function () {
  var R = window.HTE_TEXAS;
  var grid = document.getElementById("hub-cards");
  if (!R || !grid) return;
  function fmt(v, d) {
    if (v == null || !isFinite(v)) return "n/a";
    return Number(v).toLocaleString("en-US",
      { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  var mean = [1, 2, 3, 4, 5, 6, 7].reduce(function (a, h) {
    return a + R.metrics[String(h)].skill_pct; }, 0) / 7;
  var card = document.createElement("div");
  card.className = "hts-card";
  card.innerHTML =
    '<div class="hts-cl">Energy region · NEW — fourth region</div>' +
    '<div class="hts-cv">' + R.name + "</div>" +
    '<div class="hts-cd">' + R.hub + "</div>" +
    '<div class="hts-cv">$' + fmt(R.latest.last_price, 2) + "</div>" +
    '<div class="hts-cd">latest, ' + R.latest.last_price_date + "</div>" +
    '<div class="hts-cd">+1d MAE $' + fmt(R.metrics["1"].mae, 2) +
    " · skill " + fmt(R.metrics["1"].skill_pct, 1) +
    "% · mean skill +1..+7d " + fmt(mean, 1) + "%</div>" +
    '<div class="hts-cd">Texas AI data centers: ' +
    fmt(R.latest.dc_mw, 0) + " MW tracked (Epoch AI)</div>" +
    '<div style="margin-top:8px"><a class="hts-navbtn" ' +
    'href="texas.html">Open region →</a></div>';
  grid.appendChild(card);
})();
