import asyncio, json
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  const orig = renderWorld;
  for (let i = 0; i < 4; i++) { gfx.lastT = performance.now() - 16; orig(); }
  const buckets = new Map();
  const f = ctx.drawImage;
  ctx.drawImage = function (src, ...a) {
    const t = performance.now(); const r = f.apply(this, [src, ...a]);
    const d = performance.now() - t;
    let key;
    if (a.length >= 8) key = 'src-region ' + Math.round(a[2]) + 'x' + Math.round(a[3]);
    else if (a.length >= 4) key = Math.round(a[2]) + 'x' + Math.round(a[3]);
    else key = 'no-scale ' + (src.width || 0) + 'x' + (src.height || 0);
    if (key.length > 40) key = key.slice(0, 40);
    const b = buckets.get(key) || { n: 0, ms: 0 };
    b.n++; b.ms += d; buckets.set(key, b);
    return r;
  };
  const N = 8, totalMs = [];
  for (let i = 0; i < N; i++) {
    for (const k of buckets.keys()) { const b = buckets.get(k); b.n = 0; b.ms = 0; }
    const t = performance.now(); gfx.lastT = t - 16; orig(); ctx.getImageData(0, 0, 1, 1); totalMs.push(performance.now() - t);
  }
  ctx.drawImage = f;
  const rows = [...buckets.entries()].map(([k, b]) => [k, +(b.ms / N).toFixed(2), +(b.n / N).toFixed(1)])
    .sort((x, y) => y[1] - x[1]);
  return { frameMs: med(totalMs), drawImageTotal: +rows.reduce((a, r) => a + r[1], 0).toFixed(2), rows: rows.slice(0, 14) };
}
"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        await pg.goto("file:///home/user/evolution_sim_optimized.html#quality=3")
        await pg.wait_for_timeout(500)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
        await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
        await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
        r = await pg.evaluate(JS)
        print("кадр мс:", r["frameMs"], " drawImage всего:", r["drawImageTotal"])
        for k, ms, n in r["rows"]:
            print(f"  {k:22} {ms:7.2f} мс   вызовов/кадр {n}")
        await b.close()

asyncio.run(main())
