#!/usr/bin/env python3
"""Verify the hub-page "Transmission in 3D" section (energy_tx3d.js).
Usage: verify_txhub3d.py <base_url> <out_dir>
Local base (http://127.0.0.1:PORT) is fetched directly; the live
CloudFront base goes through route interception via requests, the same
pattern as verify_tx3d_live.py (direct egress from headless Chromium is
filtered in this sandbox)."""
import json, math, os, sys
import requests
from playwright.sync_api import sync_playwright

BASE = sys.argv[1].rstrip("/")
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
LIVE = BASE.startswith("https://")
sess = requests.Session()
cache = {}

def handle(route):
    url = route.request.url
    if url.startswith("data:") or url.startswith("blob:"):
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

results = {}
with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path="/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
        args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--no-sandbox"])
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    if LIVE:
        pg.route("**/*", handle)
    pg.goto(f"{BASE}/energy/index.html", wait_until="load", timeout=120000)
    pg.evaluate("() => document.getElementById('sec-tx3d').scrollIntoView()")
    ok = False
    for _ in range(45):
        ok = pg.evaluate("() => !!window.__htTxHub")
        if ok:
            break
        pg.wait_for_timeout(1000)
    info = pg.evaluate("""() => window.__htTxHub ? {
      corridors: window.__htTxHub.corridors,
      towers: window.__htTxHub.towers,
      instances: window.__htTxHub.instances,
      state: window.__htTxHub.state(),
      read: document.getElementById('tx3-read').textContent.slice(0, 220),
      status: document.getElementById('tx3-status').textContent
    } : null""")
    pg.wait_for_timeout(2500)
    p1 = pg.evaluate("() => window.__htTxHub && window.__htTxHub.pulse('coi')")
    pg.wait_for_timeout(1200)
    p2 = pg.evaluate("() => window.__htTxHub && window.__htTxHub.pulse('coi')")
    disp = round(math.dist(p1, p2), 2) if p1 and p2 else None
    results = {"scene_present": ok, "info": info,
               "coi_pulse_displacement_units_in_1.2s": disp,
               "console_errors": errors}
    print(json.dumps(results, indent=1, default=str), flush=True)
    try:
        box = pg.evaluate("""() => { const r = document.getElementById('tx3-wrap')
          .getBoundingClientRect();
          return {x: Math.max(0, r.x), y: Math.max(0, r.y),
                  width: r.width, height: Math.min(r.height, 900)}; }""")
        pg.screenshot(path=f"{OUT}/txhub3d_section.png", clip=box, timeout=60000)
    except Exception as e:
        print("section screenshot failed:", e, flush=True)
    try:
        pg.screenshot(path=f"{OUT}/txhub3d_page.png", timeout=60000)
    except Exception as e:
        print("page screenshot failed:", e, flush=True)
    b.close()
