// Texas / ERCOT region page renderer (build/texas_region.js).
// Reads window.HTE_TEXAS, produced by build/texas_pipeline.py at build
// time from the Texas run's own training output — nothing is typed in.
(function () {
  var R = window.HTE_TEXAS;
  if (!R) return;
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function fmt(v, d) {
    if (v == null || !isFinite(v)) return "n/a";
    return Number(v).toLocaleString("en-US",
      { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function setup(cv) {
    var dpr = window.devicePixelRatio || 1;
    var w = cv.clientWidth || cv.parentNode.clientWidth || 600;
    var h = parseInt(cv.getAttribute("data-h") || "240", 10);
    cv.width = w * dpr; cv.height = h * dpr;
    cv.style.height = h + "px";
    var ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, W: w, H: h };
  }
  // series: [{pts:[[x,y],...], color, width, dash, fill}]
  // bands: [{top:[[x,y]], bot:[[x,y]], color}] drawn first
  function chart(cv, series, bands, ylab, xlabels) {
    var s = setup(cv), ctx = s.ctx, W = s.W, H = s.H;
    var padL = 52, padR = 10, padT = 10, padB = 22;
    var xs = [], ys = [];
    series.forEach(function (sr) { sr.pts.forEach(function (p) {
      if (p[1] != null && isFinite(p[1])) { xs.push(p[0]); ys.push(p[1]); } }); });
    (bands || []).forEach(function (b) {
      b.top.forEach(function (p) { ys.push(p[1]); });
      b.bot.forEach(function (p) { ys.push(p[1]); });
    });
    if (!xs.length) { ctx.fillStyle = "#8fa3bf"; ctx.fillText("no data", 12, 20); return; }
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs);
    var y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    var yp = (y1 - y0) * 0.08 || 1; y0 -= yp; y1 += yp;
    function X(v) { return padL + (v - x0) / ((x1 - x0) || 1) * (W - padL - padR); }
    function Y(v) { return padT + (1 - (v - y0) / ((y1 - y0) || 1)) * (H - padT - padB); }
    ctx.strokeStyle = "rgba(143,163,191,.18)"; ctx.fillStyle = "#8fa3bf";
    ctx.font = "10px system-ui"; ctx.lineWidth = 1;
    for (var i = 0; i <= 4; i++) {
      var v = y0 + (y1 - y0) * i / 4, y = Y(v);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
      ctx.fillText(ylab(v), 4, y + 3);
    }
    if (xlabels && xlabels.length) {
      var step = Math.max(1, Math.floor(xlabels.length / 6));
      for (var j = 0; j < xlabels.length; j += step) {
        ctx.fillText(xlabels[j][1], X(xlabels[j][0]) - 14, H - 6);
      }
    }
    (bands || []).forEach(function (b) {
      ctx.beginPath();
      b.top.forEach(function (p, k) { k ? ctx.lineTo(X(p[0]), Y(p[1])) : ctx.moveTo(X(p[0]), Y(p[1])); });
      for (var k2 = b.bot.length - 1; k2 >= 0; k2--) ctx.lineTo(X(b.bot[k2][0]), Y(b.bot[k2][1]));
      ctx.closePath(); ctx.fillStyle = b.color; ctx.fill();
    });
    series.forEach(function (sr) {
      ctx.beginPath(); ctx.strokeStyle = sr.color; ctx.lineWidth = sr.width || 1.6;
      ctx.setLineDash(sr.dash || []);
      var started = false;
      sr.pts.forEach(function (p) {
        if (p[1] == null || !isFinite(p[1])) { started = false; return; }
        if (!started) { ctx.moveTo(X(p[0]), Y(p[1])); started = true; }
        else ctx.lineTo(X(p[0]), Y(p[1]));
      });
      ctx.stroke(); ctx.setLineDash([]);
    });
  }
  function spark(cv, sp, color) {
    if (!sp || !sp.values || !sp.values.length) return;
    var pts = sp.values.map(function (v, i) { return [i, v]; });
    chart(cv, [{ pts: pts, color: color, width: 1.4 }], [],
      function (v) { return fmt(v, 0); }, null);
  }

  function label(key) {
    for (var i = 0; i < R.roster.length; i++)
      if (R.roster[i].key === key) return R.roster[i].name;
    return key;
  }

  /* ---------------- header cards ---------------- */
  var L = R.latest, m1 = R.metrics["1"];
  var cards = [
    ["Latest day-ahead price", "$" + fmt(L.last_price, 2) + "/MWh", L.last_price_date],
    ["+1 day model (holdout)", esc(label(m1.chosen)),
      "MAE $" + fmt(m1.mae, 2) + " · skill " + fmt(m1.skill_pct, 1) + "%"],
    ["Holdout origins", fmt(R.holdout_origins, 0), "from " + R.holdout_start],
    ["ERCOT demand (latest origin day)", fmt(L.demand_mw, 0) + " MW", "EIA-930 daily mean"],
    ["Texas AI data centers", fmt(L.dc_mw, 0) + " MW", "Epoch-tracked operational IT power"]
  ];
  $("tx-cards").innerHTML = cards.map(function (c) {
    return '<div class="hts-card"><div class="hts-cl">' + c[0] + '</div>' +
      '<div class="hts-cv">' + c[1] + '</div><div class="hts-cd">' +
      esc(c[2] || "") + "</div></div>";
  }).join("");
  $("tx-span").textContent = R.price_range[0] + " – " + R.price_range[1] +
    " · " + fmt(R.price_rows, 0) + " daily prices · snapshot built " +
    R.build_meta.generated_at.slice(0, 10) + " by the merged build";

  /* ---------------- price history ---------------- */
  var hist = R.history;
  chart($("tx-history"),
    [{ pts: hist.map(function (p, i) { return [i, p.v]; }), color: "#7cc4ff", width: 1.2 }],
    [], function (v) { return "$" + fmt(v, 0); },
    hist.map(function (p, i) { return [i, p.d.slice(0, 7)]; })
      .filter(function (_, i) { return i % 180 === 0; }));
  $("tx-history-note").textContent =
    fmt(R.price_rows, 0) + " daily prices, " + R.price_range[0] + " to " +
    R.price_range[1] + " — ERCOT HB_NORTH day-ahead settlement point " +
    "prices (daily mean of hourly values). Spikes are real ERCOT scarcity " +
    "events, not data errors.";

  /* ---------------- walk-forward backtest ---------------- */
  var curH = 1;
  function drawBT() {
    var bt = R.backtest[String(curH)];
    if (!bt) return;
    chart($("tx-bt"),
      [{ pts: bt.pers.map(function (v, i) { return [i, v]; }), color: "#8fa3bf", width: 1, dash: [4, 3] },
       { pts: bt.actual.map(function (v, i) { return [i, v]; }), color: "#e8eef7", width: 1.4 },
       { pts: bt.pred.map(function (v, i) { return [i, v]; }), color: "#ffb454", width: 1.6 }],
      [], function (v) { return "$" + fmt(v, 0); },
      bt.dates.map(function (d, i) { return [i, d.slice(0, 7)]; })
        .filter(function (_, i) { return i % 60 === 0; }));
    var mm = R.metrics[String(curH)];
    $("tx-bt-note").textContent =
      "+" + curH + " day: the per-horizon winner (" + label(mm.chosen) +
      ", orange) against the actual price (white) and persistence " +
      "(dashed). Holdout MAE $" + fmt(mm.mae, 2) + " vs persistence $" +
      fmt(mm.pers_mae, 2) + " over " + mm.n + " origins.";
  }
  var btns = $("tx-bt-btns");
  for (var h = 1; h <= 7; h++) {
    (function (hh) {
      var b = document.createElement("button");
      b.className = hh === 1 ? "on" : "";
      b.textContent = "+" + hh + "d";
      b.addEventListener("click", function () {
        curH = hh;
        btns.querySelectorAll("button").forEach(function (x) {
          x.classList.remove("on"); });
        b.classList.add("on"); drawBT();
      });
      btns.appendChild(b);
    })(h);
  }
  drawBT();

  /* ---------------- issued 7-day forecast ---------------- */
  var lastP = hist[hist.length - 1];
  var fpts = [[0, lastP.v]].concat(
    R.forecast.map(function (f, i) { return [i + 1, f.pred]; }));
  var fband = {
    top: R.forecast.map(function (f, i) { return [i + 1, f.hi]; }),
    bot: R.forecast.map(function (f, i) { return [i + 1, f.lo]; }),
    color: "rgba(124,196,255,.13)" };
  chart($("tx-forecast"),
    [{ pts: fpts, color: "#7cc4ff", width: 1.8 }],
    [fband],
    function (v) { return "$" + fmt(v, 0); },
    [[0, lastP.d.slice(5)]].concat(R.forecast.map(function (f, i) {
      return [i + 1, f.date.slice(5)]; })));
  $("tx-fc-table").innerHTML =
    "<tr><th>Date</th><th>Forecast</th><th>Band (±1.28σ)</th>" +
    "<th>Winning model</th></tr>" + R.forecast.map(function (f, i) {
      return "<tr><td>" + f.date + "</td><td>$" + fmt(f.pred, 2) +
        "</td><td>$" + fmt(f.lo, 2) + " – $" + fmt(f.hi, 2) +
        "</td><td>" + esc(label(R.metrics[String(i + 1)].chosen)) +
        "</td></tr>";
    }).join("");
  $("tx-fc-note").textContent = "Issued from the " + R.forecast_origin +
    " origin (last observed price $" + fmt(L.last_price, 2) + "). Each " +
    "horizon uses the model that won that horizon's validation round; " +
    "the band is ±1.28 holdout residual sigmas of the winner, the same " +
    "convention as the other region pages.";

  /* ---------------- model statistics + compare ---------------- */
  $("tx-stats").innerHTML =
    "<tr><th>Horizon</th><th>Chosen model</th><th>MAE</th><th>RMSE</th>" +
    "<th>R²</th><th>Skill vs persistence</th><th>Persistence MAE</th>" +
    "<th>Validation MAE</th><th>Origins</th></tr>" +
    [1, 2, 3, 4, 5, 6, 7].map(function (hh) {
      var m = R.metrics[String(hh)];
      return "<tr><td>+" + hh + "d</td><td>" + esc(label(m.chosen)) +
        "</td><td>$" + fmt(m.mae, 2) + "</td><td>$" + fmt(m.rmse, 2) +
        "</td><td>" + fmt(m.r2, 3) + "</td><td>" + fmt(m.skill_pct, 1) +
        "%</td><td>$" + fmt(m.pers_mae, 2) + "</td><td>$" +
        fmt(m.val_mae[m.chosen], 2) + "</td><td>" + m.n + "</td></tr>";
    }).join("");
  var order = R.roster.map(function (m) { return m.key; });
  $("tx-compare").innerHTML =
    "<tr><th>Model</th>" + [1, 2, 3, 4, 5, 6, 7].map(function (hh) {
      return "<th>+" + hh + "d</th>"; }).join("") + "</tr>" +
    order.map(function (key) {
      return "<tr><td>" + esc(label(key)) + "</td>" +
        [1, 2, 3, 4, 5, 6, 7].map(function (hh) {
          var e = R.metrics[String(hh)].models[key];
          if (!e || e.status !== "ok") return "<td>failed</td>";
          var cls = R.metrics[String(hh)].chosen === key ? ' class="best"' : "";
          return "<td" + cls + ">$" + fmt(e.mae, 2) + "</td>";
        }).join("") + "</tr>";
    }).join("") +
    '<tr><td>Persistence (no-change)</td>' + [1, 2, 3, 4, 5, 6, 7].map(
      function (hh) {
        return "<td>$" + fmt(R.metrics[String(hh)].pers_mae, 2) + "</td>";
      }).join("") + "</tr>";

  /* ---------------- XGBoost feature importance ---------------- */
  var IMP = R.xgb_importance;
  var FAMCOLOR = {
    "EIA / ERCOT market data": "#7cc4ff",
    "Texas data centers (Epoch AI)": "#ffb454",
    "Trinity River (USGS)": "#4ade80",
    "Snow (Open-Meteo snowfall)": "#e2e8f0",
    "Soil moisture (NRCS SCAN)": "#c084fc",
    "Temperature (Open-Meteo)": "#f87171",
    "Precipitation (Open-Meteo)": "#38bdf8",
    "Calendar": "#94a3b8"
  };
  (function drawImp() {
    var cv = $("tx-xgb"), s = setup(cv), ctx = s.ctx, W = s.W;
    var feats = IMP.features, rowH = 21, top = 8, left = 118, right = 52;
    var H = top + feats.length * rowH + 6;
    cv.height = H * (window.devicePixelRatio || 1);
    cv.style.height = H + "px";
    ctx.setTransform(window.devicePixelRatio || 1, 0, 0,
                     window.devicePixelRatio || 1, 0, 0);
    var max = Math.max.apply(null, feats.map(function (f) { return f.gain_pct; })) || 1;
    ctx.font = "11px system-ui";
    feats.forEach(function (f, i) {
      var y = top + i * rowH;
      ctx.fillStyle = "#c7d3e6"; ctx.textAlign = "right";
      ctx.fillText(f.feature, left - 6, y + 12);
      ctx.textAlign = "left";
      var w = (W - left - right) * f.gain_pct / max;
      ctx.fillStyle = FAMCOLOR[f.family] || "#8fa3bf";
      ctx.fillRect(left, y + 2, Math.max(w, 1), 12);
      ctx.fillStyle = "#e8eef7";
      ctx.fillText(fmt(f.gain_pct, 1) + "%", left + w + 6, y + 12);
    });
    ctx.textAlign = "left";
  })();
  $("tx-xgb-note").textContent =
    IMP.model + ", trained on " + IMP.trained_on + ". Target: " +
    IMP.target + ". Importance: " + IMP.importance_type + ". XGBoost is " +
    "not one of the 14 roster models above — its job on this page is " +
    "only this importance reading over the merged Texas features.";
  $("tx-xgb-families").innerHTML =
    "<tr><th>Feature family</th><th>Share of total gain</th></tr>" +
    IMP.families.map(function (f) {
      return '<tr><td><span style="color:' +
        (FAMCOLOR[f.family] || "#8fa3bf") + '">●</span> ' + esc(f.family) +
        "</td><td>" + fmt(f.gain_pct, 1) + "%</td></tr>";
    }).join("");

  /* ---------------- conditions ---------------- */
  var conds = [
    ["Trinity River flow", "flow", "#4ade80",
     fmt(L.flow_cfs, 0) + " cfs · anomaly " + fmt(L.flow_anom_pct, 1) + "%"],
    ["Soil moisture (SCAN, −8 in)", "soil", "#c084fc", fmt(L.soil_pct, 1) + "%"],
    ["Henry Hub gas", "gas", "#f5c542", "$" + fmt(L.gas_usd, 2) + "/MMBtu"],
    ["ERCOT demand (EIA-930)", "demand", "#7cc4ff", fmt(L.demand_mw, 0) + " MW"],
    ["AI data centers (Epoch)", "dc", "#ffb454", fmt(L.dc_mw, 0) + " MW"]
  ];
  $("tx-cond").innerHTML = conds.map(function (c, i) {
    return '<div class="tx-cond"><div class="tx-cond-k">' + c[0] +
      '</div><canvas class="tx-spark" id="tx-sp-' + i + '" data-h="54"></canvas>' +
      '<div class="tx-cond-v">' + c[3] + "</div></div>";
  }).join("");
  conds.forEach(function (c, i) { spark($("tx-sp-" + i), R.sparks[c[1]], c[2]); });
  var FL = R.features_last;
  $("tx-feat-table").innerHTML =
    "<tr><th>Feature (at the forecast origin)</th><th>Value</th></tr>" +
    R.features.map(function (f) {
      return "<tr><td>" + esc(f) + "</td><td>" + fmt(FL[f], 3) + "</td></tr>";
    }).join("");

  /* ---------------- provenance + limitations ---------------- */
  var P = R.provenance;
  var rows = [
    ["Prices (target)", P.price], ["Demand", P.demand],
    ["Data centers", P.datacenters], ["River", P.river],
    ["Soil", P.soil], ["Weather + snow", P.weather], ["Gas", P.gas]];
  $("tx-prov").innerHTML = rows.map(function (r) {
    return "<tr><td>" + r[0] + "</td><td>" + esc(r[1]) + "</td></tr>";
  }).join("");
  $("tx-limits").innerHTML = R.limitations.map(function (t) {
    return "<li>" + esc(t) + "</li>"; }).join("");
  $("tx-mlops").textContent =
    "Generated " + R.build_meta.generated_at + " by " +
    R.build_meta.generator + ". Retrained on every merged build with " +
    "the same roster code as the other regions; " + R.build_meta.feature_count +
    " features, " + fmt(R.n_origins, 0) + " origins (" +
    fmt(R.train_origins, 0) + " training / " + fmt(R.holdout_origins, 0) +
    " holdout).";
})();
