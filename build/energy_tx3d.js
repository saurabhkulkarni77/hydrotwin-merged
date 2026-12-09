/* HydroTwin Energy — hub page "Transmission in 3D" section.
   The three real corridors (California Oregon Intertie, Path 26, West of
   River / Path 46) drawn in 3D at their real geography on one map: the
   three hubs at their real relative positions, lattice towers along each
   corridor path, sagging conductors between them, and flow pulses whose
   direction, speed and colour come from the selected day's EIA-930 net
   interchange — the same window.HTE_EXTRA.transmission block, the same
   dates and the same play/step behaviour as the region pages'
   Transmission panels, and the same tower/pulse construction as the
   region 3D scene pages (window.__htTxScene there; window.__htTxHub
   here). Tower height and spacing are exaggerated so the lines read at
   map scale; geography, direction and speed are the real data.
   Three.js is imported lazily, only when the section scrolls into view,
   so the hub page's initial load is unchanged. */
(function () {
  "use strict";
  const wrap = document.getElementById("tx3-wrap");
  if (!wrap) return;
  const status = document.getElementById("tx3-status");
  const TX = (window.HTE_EXTRA || {}).transmission || null;
  if (!TX || !TX.corridors || !TX.dates || !TX.regions) {
    if (status) status.textContent = "No transmission data in this build.";
    return;
  }
  let started = false;
  const io = new IntersectionObserver(es => {
    for (const e of es) if (e.isIntersecting && !started) {
      started = true;
      init().catch(err => {
        if (status) status.textContent = "3D transmission scene unavailable: " +
          String(err && err.message || err).slice(0, 160);
      });
    }
  }, { rootMargin: "320px" });
  io.observe(wrap);

  async function init() {
    const T = await import("../vendor3d/three.module.min.js");
    const $ = id => document.getElementById(id);
    const fmt = (n, d) => (n === null || n === undefined || isNaN(n)) ? "—" :
      Number(n).toLocaleString("en-US", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 });

    /* ---------- geography: equirectangular km about the map centre ---- */
    const LAT0 = 39.6, LON0 = -117.6;
    const KX = 111.32 * Math.cos(LAT0 * Math.PI / 180), KZ = 110.6;
    const proj = (lat, lon) => new T.Vector3((lon - LON0) * KX, 0, (LAT0 - lat) * KZ);
    const HUBS = {
      palo: { lat: 33.3886, lon: -112.8617, label: "Palo Verde" },
      np15: { lat: 38.5816, lon: -121.4944, label: "CAISO NP15" },
      midc: { lat: 45.5946, lon: -121.1787, label: "Mid-Columbia" }
    };
    const BA2RID = {}; for (const rid in (TX.ba || {})) BA2RID[TX.ba[rid]] = rid;
    // place names for the two ends of each corridor path (start, end)
    const END_NAMES = {
      coi: ["Mid-Columbia", "CAISO NP15"],
      path26: ["CAISO NP15", "SP15 (Southern California)"],
      wor: ["Mead · Hoover Dam", "Palo Verde"]
    };

    /* ---------- renderer / scene / camera ------------------------------ */
    const canvas = $("cv-tx3d");
    const renderer = new T.WebGLRenderer({ canvas, antialias: true });
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    const scene = new T.Scene();
    scene.background = new T.Color(0x081120);
    scene.fog = new T.Fog(0x081120, 1900, 3400);
    const camera = new T.PerspectiveCamera(45, 1, 1, 6000);

    /* ---------- ground + graticule ------------------------------------- */
    const ground = new T.Mesh(new T.PlaneGeometry(1500, 1750),
      new T.MeshBasicMaterial({ color: 0x0a1626 }));
    ground.rotation.x = -Math.PI / 2; ground.position.y = -0.5;
    scene.add(ground);
    const grat = [];
    for (let la = 32; la <= 48; la += 2) {
      const a = proj(la, -124), b = proj(la, -110);
      grat.push(a.x, 0, a.z, b.x, 0, b.z);
    }
    for (let lo = -124; lo <= -110; lo += 2) {
      const a = proj(48, lo), b = proj(32, lo);
      grat.push(a.x, 0, a.z, b.x, 0, b.z);
    }
    const gratGeo = new T.BufferGeometry();
    gratGeo.setAttribute("position", new T.Float32BufferAttribute(grat, 3));
    scene.add(new T.LineSegments(gratGeo,
      new T.LineBasicMaterial({ color: 0x1c2f47, transparent: true, opacity: 0.8 })));

    /* ---------- label sprites ------------------------------------------ */
    function makeLabel(w, h) {
      const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
      const tex = new T.CanvasTexture(cv);
      const sp = new T.Sprite(new T.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
      sp.userData = { cv, tex };
      return sp;
    }
    function drawHubLabel(sp, title, sub) {
      const { cv, tex } = sp.userData, g = cv.getContext("2d");
      g.clearRect(0, 0, cv.width, cv.height);
      g.textAlign = "center";
      g.font = "700 46px Arial"; g.fillStyle = "#FFFFFF";
      g.fillText(title, cv.width / 2, 52);
      g.font = "600 34px Arial"; g.fillStyle = "#FFD24D";
      g.fillText(sub, cv.width / 2, 100);
      tex.needsUpdate = true;
    }
    const glowC = document.createElement("canvas");
    glowC.width = glowC.height = 64;
    const gg = glowC.getContext("2d");
    const grad = gg.createRadialGradient(32, 32, 2, 32, 32, 30);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.4, "rgba(255,255,255,.55)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    gg.fillStyle = grad; gg.fillRect(0, 0, 64, 64);
    const glowTex = new T.CanvasTexture(glowC);

    /* ---------- hubs ---------------------------------------------------- */
    const hubSprites = {};
    for (const rid in HUBS) {
      const h = HUBS[rid], p = proj(h.lat, h.lon);
      const pole = new T.Mesh(new T.CylinderGeometry(0.9, 0.9, 15, 8),
        new T.MeshBasicMaterial({ color: 0xffd24d }));
      pole.position.set(p.x, 7.5, p.z); scene.add(pole);
      const dot = new T.Mesh(new T.SphereGeometry(2.7, 16, 12),
        new T.MeshBasicMaterial({ color: 0xffd24d }));
      dot.position.set(p.x, 15.5, p.z); scene.add(dot);
      const glow = new T.Sprite(new T.SpriteMaterial({ map: glowTex, color: 0xffd24d,
        transparent: true, depthWrite: false, blending: T.AdditiveBlending }));
      glow.scale.set(30, 30, 1); glow.position.set(p.x, 15.5, p.z);
      scene.add(glow);
      const sp = makeLabel(512, 118);
      sp.scale.set(150, 34.6, 1); sp.position.set(p.x, 33, p.z);
      scene.add(sp);
      hubSprites[rid] = sp;
    }

    /* ---------- lattice towers (member table from the region 3D scenes,
       scaled from metres to map kilometres) ----------------------------- */
    const S = 17 / 89; // tower height 89 m -> 17 map units
    const LVL = [[0, 13.0], [18, 9.5], [36, 6.8], [52, 4.6],
                 [64, 3.9], [78, 3.3], [85, 3.0]];
    const wAt = y => {
      for (let i = 0; i < LVL.length - 1; i++) {
        const a = LVL[i], b = LVL[i + 1];
        if (y >= a[0] && y <= b[0]) return a[1] + (b[1] - a[1]) * (y - a[0]) / (b[0] - a[0]);
      }
      return 3.0;
    };
    const MEMBERS = [];
    const beam = (a, b, t) => MEMBERS.push([a[0], a[1], a[2], b[0], b[1], b[2], t]);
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
    const GI = ATTACH.findIndex(a => a[0] === 22 && a[1] === 79);
    const upAxis = new T.Vector3(0, 1, 0);
    const MEMBER_MATS = MEMBERS.map(m => {
      const a = new T.Vector3(m[0] * S, m[1] * S, m[2] * S);
      const b = new T.Vector3(m[3] * S, m[4] * S, m[5] * S);
      const dir = b.clone().sub(a), len = dir.length();
      const q = new T.Quaternion().setFromUnitVectors(upAxis, dir.normalize());
      const t = Math.max(0.16, m[6] * S);
      return new T.Matrix4().compose(
        a.add(b).multiplyScalar(0.5), q, new T.Vector3(t, len, t));
    });

    /* ---------- corridors: towers, conductors, pulses ------------------- */
    const SPACING = 42, ENDCLR = 20;
    const instMats = [], linePos = [], pulseSets = [];
    let towerCount = 0;
    const corState = {}; // id -> {dir, speed, ni}
    for (const cor of TX.corridors) {
      const pts = cor.path.map(q => proj(q[0], q[1]));
      const cum = [0];
      for (let i = 1; i < pts.length; i++)
        cum.push(cum[i - 1] + pts[i].distanceTo(pts[i - 1]));
      const total = cum[cum.length - 1];
      function pointAt(s) {
        let i = 1;
        while (i < cum.length - 1 && cum[i] < s) i++;
        const f = (s - cum[i - 1]) / Math.max(1e-6, cum[i] - cum[i - 1]);
        return pts[i - 1].clone().lerp(pts[i], f);
      }
      // nodes: hub at each end + towers between (theta = line direction)
      const nodes = [];
      const thetaAt = s => {
        const a = pointAt(Math.max(0, s - 20)), b = pointAt(Math.min(total, s + 20));
        return Math.atan2(b.x - a.x, b.z - a.z);
      };
      nodes.push({ pos: pts[0].clone(), theta: thetaAt(0) });
      for (let s = ENDCLR; s <= total - ENDCLR; s += SPACING) {
        const pos = pointAt(s), theta = thetaAt(s);
        nodes.push({ pos, theta });
        const tr = new T.Matrix4().makeTranslation(pos.x, 0, pos.z)
          .multiply(new T.Matrix4().makeRotationY(theta));
        for (const mm of MEMBER_MATS) instMats.push(tr.clone().multiply(mm));
        towerCount++;
      }
      nodes.push({ pos: pts[pts.length - 1].clone(), theta: thetaAt(total) });
      const world = nodes.map(nd => {
        const rot = new T.Matrix4().makeRotationY(nd.theta);
        return ATTACH.map(a => new T.Vector3(a[0] * S, a[1] * S, a[2] * S)
          .applyMatrix4(rot).add(nd.pos));
      });
      const sagMid = (A, B) => {
        const mid = A.clone().add(B).multiplyScalar(0.5);
        mid.y -= A.distanceTo(B) * 0.032;
        return mid;
      };
      for (let k = 0; k + 1 < nodes.length; k++)
        for (let a = 0; a < ATTACH.length; a++) {
          const curve = new T.QuadraticBezierCurve3(
            world[k][a], sagMid(world[k][a], world[k + 1][a]), world[k + 1][a]);
          const sp = curve.getPoints(14);
          for (let j = 0; j + 1 < sp.length; j++)
            linePos.push(sp[j].x, sp[j].y, sp[j].z, sp[j + 1].x, sp[j + 1].y, sp[j + 1].z);
        }
      // pulse path along the top crossarm conductor
      const curves = [];
      for (let k = 0; k + 1 < nodes.length; k++)
        curves.push(new T.QuadraticBezierCurve3(
          world[k][GI], sagMid(world[k][GI], world[k + 1][GI]), world[k + 1][GI]));
      const lens = curves.map(c => c.getLength());
      const pTotal = lens.reduce((x, y) => x + y, 0);
      const n = Math.max(5, Math.floor(pTotal / 30));
      const geo = new T.BufferGeometry();
      geo.setAttribute("position",
        new T.Float32BufferAttribute(new Float32Array(n * 3), 3));
      const mat = new T.PointsMaterial({ size: 19, map: glowTex,
        transparent: true, depthWrite: false,
        blending: T.AdditiveBlending, color: 0xffd24d, sizeAttenuation: true });
      const points = new T.Points(geo, mat);
      points.frustumCulled = false;
      scene.add(points);
      // corridor name label at the path midpoint
      const mid = pointAt(total / 2);
      const lab = makeLabel(640, 76);
      const lg = lab.userData.cv.getContext("2d");
      lg.textAlign = "center"; lg.font = "600 40px Arial"; lg.fillStyle = "#8FC1F2";
      lg.fillText(cor.name, 320, 50);
      lab.userData.tex.needsUpdate = true;
      lab.scale.set(190, 22.6, 1); lab.position.set(mid.x, 12, mid.z);
      scene.add(lab);
      // driving series: the corridor's balancing area net interchange
      const srcRid = BA2RID[cor.flow_ba];
      const niSeries = (TX.regions[srcRid] || {}).ni || [];
      let maxAbs = 0;
      for (const v of niSeries)
        if (v !== null && v !== undefined) maxAbs = Math.max(maxAbs, Math.abs(v));
      const srcHub = HUBS[srcRid];
      const dStart = Math.hypot(cor.path[0][0] - srcHub.lat, cor.path[0][1] - srcHub.lon);
      const dEnd = Math.hypot(cor.path[cor.path.length - 1][0] - srcHub.lat,
                              cor.path[cor.path.length - 1][1] - srcHub.lon);
      pulseSets.push({ cor, curves, lens, total: pTotal, n, geo, mat,
        offs: Array.from({ length: n }, (_, i) => i * pTotal / n),
        niSeries, maxAbs, srcAtStart: dStart <= dEnd });
      corState[cor.id] = { dir: 1, speed: 0, ni: null };
    }
    const towerMesh = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1),
      new T.MeshBasicMaterial({ color: 0xc9d4df }), instMats.length);
    instMats.forEach((m, i) => towerMesh.setMatrixAt(i, m));
    towerMesh.instanceMatrix.needsUpdate = true;
    towerMesh.frustumCulled = false;
    scene.add(towerMesh);
    const lgGeo = new T.BufferGeometry();
    lgGeo.setAttribute("position", new T.Float32BufferAttribute(linePos, 3));
    const conductors = new T.LineSegments(lgGeo, new T.LineBasicMaterial({
      color: 0x6e8199, transparent: true, opacity: 0.9 }));
    conductors.frustumCulled = false;
    scene.add(conductors);

    /* ---------- day state (same behaviour as the region panels) --------- */
    let txDay = TX.dates.length - 1, txTimer = null;
    function txSpreadFor(cor, i) {
      if (cor.id === "coi") return TX.coi_spread[i];
      if (cor.id === "path26") return TX.regions.np15.spread[i];
      return TX.regions.palo.spread[i];
    }
    function applyDay(i) {
      for (const ps of pulseSets) {
        const ni = ps.niSeries[i];
        const st = corState[ps.cor.id];
        st.ni = (ni === undefined) ? null : ni;
        if (ni === null || ni === undefined) { st.speed = 0; continue; }
        st.dir = (ni > 0 ? 1 : ni < 0 ? -1 : 0) * (ps.srcAtStart ? 1 : -1);
        st.speed = ni === 0 ? 0 : 16 + 74 * Math.min(1, Math.abs(ni) / (ps.maxAbs || 1));
        ps.mat.color.setHex(ni > 0 ? 0xffd24d : 0x7ae0ff);
      }
      for (const rid in HUBS) {
        const pv = TX.regions[rid].price[i];
        drawHubLabel(hubSprites[rid], HUBS[rid].label,
          pv === null || pv === undefined ? "not priced this day" : "$" + fmt(pv, 2) + " /MWh");
      }
      const lines = TX.corridors.map(cor => {
        const ps = pulseSets.find(p => p.cor === cor);
        const ni = ps.niSeries[i], sp = txSpreadFor(cor, i);
        const ends = END_NAMES[cor.id] || [cor.name, ""];
        const arrow = ni === null || ni === undefined || ni === 0 ? "·" :
          corState[cor.id].dir > 0 ? ends[0] + " → " + ends[1] : ends[1] + " → " + ends[0];
        const flowTxt = ni === null || ni === undefined ? "no interchange data this day" :
          cor.flow_label + " " + (ni > 0 ? "+" : "") + fmt(ni, 0) + " MW" +
          (ni === 0 ? "" : ni > 0 ? " (exporting)" : " (importing)") +
          ", flow " + arrow;
        return cor.name + ": " + flowTxt +
          " · hub price spread " + (sp === null || sp === undefined ? "—" : "$" + fmt(sp, 2));
      });
      $("tx3-read").innerHTML = "<b>" + TX.dates[i] + "</b> · " +
        lines.map(l => l.replace(/&/g, "&amp;").replace(/</g, "&lt;")).join("<br>");
      const sc = $("tx3-scrub"); if (sc) sc.value = i;
    }
    function txSetDay(i) {
      txDay = Math.min(TX.dates.length - 1, Math.max(0, i));
      applyDay(txDay);
    }
    const sc = $("tx3-scrub");
    sc.min = 0; sc.max = TX.dates.length - 1; sc.value = txDay;
    sc.oninput = () => txSetDay(Number(sc.value));
    $("tx3-prev").onclick = () => txSetDay(txDay - 1);
    $("tx3-next").onclick = () => txSetDay(txDay + 1);
    $("tx3-play").onclick = () => {
      if (txTimer) { clearInterval(txTimer); txTimer = null; $("tx3-play").textContent = "▶ Play"; return; }
      if (txDay >= TX.dates.length - 1) txDay = 0;
      $("tx3-play").textContent = "⏸ Pause";
      txTimer = setInterval(() => {
        if (txDay >= TX.dates.length - 1) { clearInterval(txTimer); txTimer = null; $("tx3-play").textContent = "▶ Play"; return; }
        txSetDay(txDay + 2);
      }, 110);
    };
    applyDay(txDay);
    if (status) status.textContent = towerCount + " lattice towers on the three real " +
      "corridors · drag to orbit, scroll to zoom · pulses follow the selected day's " +
      "EIA 930 net interchange (gold = exporting, cyan = importing).";

    /* ---------- camera controls (same simple orbit as the scene pages) -- */
    let az = 0, el = 0.62, dist = 1400;
    const target = new T.Vector3(0, 0, 10);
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
      dist = Math.min(3200, Math.max(260, dist * (e.deltaY > 0 ? 1.12 : 0.89)));
      placeCam(); }, { passive: false });

    function resize() {
      const w = wrap.clientWidth, h = wrap.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
    window.addEventListener("resize", resize);
    resize(); placeCam();

    /* ---------- animation loop (renders only while visible) ------------- */
    const tmpP = new T.Vector3();
    function pathPoint(ps, s) {
      s = ((s % ps.total) + ps.total) % ps.total;
      let i = 0;
      while (i < ps.lens.length - 1 && s > ps.lens[i]) { s -= ps.lens[i]; i++; }
      return ps.curves[i].getPointAt(Math.min(1, s / ps.lens[i]), tmpP);
    }
    let visible = true, last = performance.now();
    new IntersectionObserver(es => {
      for (const e of es) visible = e.isIntersecting;
    }, { rootMargin: "80px" }).observe(wrap);
    function tick(now) {
      requestAnimationFrame(tick);
      const dt = Math.min(100, now - last); last = now;
      if (!visible || document.hidden) return;
      for (const ps of pulseSets) {
        const st = corState[ps.cor.id];
        const ds = st.dir * st.speed * dt / 1000;
        const arr = ps.geo.attributes.position.array;
        for (let i = 0; i < ps.n; i++) {
          ps.offs[i] += ds;
          const p = pathPoint(ps, ps.offs[i]);
          arr[i * 3] = p.x; arr[i * 3 + 1] = p.y; arr[i * 3 + 2] = p.z;
        }
        ps.geo.attributes.position.needsUpdate = true;
      }
      renderer.render(scene, camera);
    }
    requestAnimationFrame(tick);

    window.__htTxHub = {
      corridors: TX.corridors.map(c => c.name),
      towers: towerCount,
      instances: instMats.length,
      state: () => ({ day: txDay, date: TX.dates[txDay],
        flows: JSON.parse(JSON.stringify(corState)) }),
      pulse: id => {
        const ps = pulseSets.find(p => p.cor.id === id) || pulseSets[0];
        if (!ps) return null;
        const a = ps.geo.attributes.position.array;
        return [a[0], a[1], a[2]];
      }
    };
  }
})();
