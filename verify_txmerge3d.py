#!/usr/bin/env python3
"""Verify the merged corridor-scale transmission scene on the energy 3D
terrain pages (ht-energy-scene v3).

Usage: verify_txmerge3d.py <site_dir> <base_url> <out_dir>
- Local:  site_dir = a directory holding energy/ + vendor3d/, base_url =
  http://localhost:PORT (fetched directly; external tile traffic goes
  through the requests-fulfilment route interception, sandbox Chromium
  cannot reach external HTTPS directly).
- Live:   site_dir unused for data (pass the local site dir; its
  energy_extra.js is the same data the live pages carry), base_url =
  https://dswtjx0b2amme.cloudfront.net (everything through interception).

Checks per region page:
- window.__htTxScene present: corridors, tower count, instance count,
  window.__htTxCorridorView present
- state().flows matches the data, computed independently here from
  energy_extra.js: per corridor, ni = the corridor's own balancing
  authority series on the published day; dir = sign(ni) * (+1 when the
  source hub is this page's hub, -1 when it is the far end);
  speed = 90 + 430 * min(1, |ni| / max|ni|) (0 when ni is 0/missing)
- pulses move over 1.2 s (primary corridor and each named corridor)
- moving the POWER FLOW slider to another day re-derives every
  corridor's flow for that day (the ht-tx-day event path)
- Corridor view preset applies; screenshots: hub view + corridor view
- zero console errors / page errors
"""
import json, math, os, sys
import requests
from playwright.sync_api import sync_playwright

SITE_DIR = sys.argv[1]
BASE = sys.argv[2].rstrip("/")
OUT = sys.argv[3]
os.makedirs(OUT, exist_ok=True)
LIVE = BASE.startswith("https://")

src = open(os.path.join(SITE_DIR, "energy", "energy_extra.js")).read()
EXTRA = json.loads(src[src.index("=") + 1:].rstrip().rstrip(";"))
TX = EXTRA["transmission"]
BA2RID = {v: k for k, v in TX["ba"].items()}
HUB_LL = {"palo": (33.3886, -112.8617), "np15": (38.5816, -121.4944),
          "midc": (45.5946, -121.1787)}

def expected_flows(rid, day):
    lat, lon = HUB_LL[rid]
    out = {}
    for c in TX["corridors"]:
        path = c["path"]
        dA = math.hypot(path[0][0] - lat, path[0][1] - lon)
        dB = math.hypot(path[-1][0] - lat, path[-1][1] - lon)
        if min(dA, dB) > 0.05:
            continue
        src = BA2RID[c["flow_ba"]]
        series = TX["regions"][src]["ni"]
        maxabs = max(abs(v) for v in series if v is not None)
        ni = series[day] if 0 <= day < len(series) else None
        if ni is None:
            out[c["id"]] = {"ni": None, "dir": 0, "speed": 0}
            continue
        sign = 1 if ni > 0 else (-1 if ni < 0 else 0)
        d = sign * (1 if src == rid else -1)
        sp = 0 if ni == 0 else 90 + 430 * min(1, abs(ni) / maxabs)
        out[c["id"]] = {"ni": ni, "dir": d, "speed": round(sp)}
    return out

sess = requests.Session()
cache = {}

def handle(route):
    url = route.request.url
    if url.startswith("data:") or url.startswith("blob:"):
        route.continue_(); return
    if not LIVE and url.startswith(BASE):
        route.continue_(); return
    if url in cache:
        route.fulfill(**cache[url]); return
    try:
        r = sess.get(url, timeout=30)
        resp = {"status": r.status_code,
                "headers": {"content-type": r.headers.get("content-type", "application/octet-stream")},
                "body": r.content}
        if r.status_code == 200:
            cache[url] = resp
        route.fulfill(**resp)
    except Exception:
        route.abort()

REGIONS = ["palo", "np15", "midc"]
results = {}

with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path="/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
        args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--no-sandbox"])
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/*", handle)
    for rid in REGIONS:
        errors.clear()
        pg.goto(f"{BASE}/energy/{rid}-3d.html", wait_until="load", timeout=120000)
        ok = False
        for _ in range(60):
            ok = pg.evaluate("() => !!window.__htTxScene")
            if ok:
                break
            pg.wait_for_timeout(1000)
        info = pg.evaluate("""() => ({
          corridors: window.__htTxScene.corridors,
          towers: window.__htTxScene.towers,
          instances: window.__htTxScene.instances,
          state: window.__htTxScene.state(),
          txState: window.__htTxState || null,
          corridorView: window.__htTxCorridorView ?
            { dist: window.__htTxCorridorView.dist,
              target: window.__htTxCorridorView.target.toArray().map(v => Math.round(v)) } : null,
          tiles: window.__htEnergyTiles ? window.__htEnergyTiles.models() : -1
        })""")
        day = info["state"]["day"]
        exp = expected_flows(rid, day)
        flow_check = {}
        for cid, e in exp.items():
            got = info["state"]["flows"].get(cid)
            flow_check[cid] = {
                "expected": e, "got": got,
                "match": bool(got) and got["ni"] == e["ni"]
                         and got["dir"] == e["dir"]
                         and abs(got["speed"] - e["speed"]) <= 1}
        # pulse movement, primary + per corridor
        pg.wait_for_timeout(3000)
        ids = list(exp.keys())
        p1 = {cid: pg.evaluate(f"() => window.__htTxScene.pulse('{cid}')") for cid in ids}
        pg.wait_for_timeout(1200)
        p2 = {cid: pg.evaluate(f"() => window.__htTxScene.pulse('{cid}')") for cid in ids}
        disp = {cid: (round(math.dist(p1[cid], p2[cid]), 1)
                      if p1[cid] and p2[cid] else None) for cid in ids}
        # day change through the real slider control
        target_day = None
        for cand in range(len(TX["dates"]) - 1, -1, -1):
            if cand != day and all(
                    expected_flows(rid, cand)[c]["ni"] is not None for c in ids):
                target_day = cand
                break
        flip = pg.evaluate("""(target) => {
          const sl = document.getElementById('tx-day');
          sl.value = String(target);
          sl.dispatchEvent(new Event('input', { bubbles: true }));
          return { state: window.__htTxScene.state(),
                   txState: window.__htTxState };
        }""", target_day)
        exp2 = expected_flows(rid, target_day)
        flip_check = {}
        for cid, e in exp2.items():
            got = flip["state"]["flows"].get(cid)
            flip_check[cid] = bool(got) and got["ni"] == e["ni"] \
                and got["dir"] == e["dir"] and abs(got["speed"] - e["speed"]) <= 1
        # back to the original day, screenshots: hub + corridor views
        pg.evaluate("""(target) => {
          const sl = document.getElementById('tx-day');
          sl.value = String(target);
          sl.dispatchEvent(new Event('input', { bubbles: true }));
        }""", day)
        pg.evaluate("() => window.__htEnergyView && window.__htEnergyView.set('hub')")
        pg.wait_for_timeout(2000)
        try:
            pg.screenshot(path=f"{OUT}/{rid}_hub.png", timeout=90000)
        except Exception as e:
            print(rid, "hub screenshot failed:", e, flush=True)
        pg.evaluate("() => window.__htEnergyView && window.__htEnergyView.set('corridor')")
        pg.wait_for_timeout(2500)
        try:
            pg.screenshot(path=f"{OUT}/{rid}_corridor.png", timeout=90000)
        except Exception as e:
            print(rid, "corridor screenshot failed:", e, flush=True)
        pg.evaluate("() => window.__htEnergyView && window.__htEnergyView.set('hub')")
        results[rid] = {
            "txScene_present": ok, "info": info,
            "expected_flows": exp, "flow_check": flow_check,
            "pulse_displacement_m_in_1.2s": disp,
            "day_change": {"target_day": target_day, "date": TX["dates"][target_day],
                           "flows_match": flip_check},
            "console_errors": list(errors)}
        print(rid, json.dumps(results[rid], default=str)[:900], flush=True)
    b.close()

with open(f"{OUT}/results.json", "w") as f:
    json.dump(results, f, indent=1, default=str)
print("DONE")
