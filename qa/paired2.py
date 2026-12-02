import asyncio, statistics
from playwright.async_api import async_playwright

CASES = {
    "old_fixed":  "file:///home/user/evolution_sim_fixed.html",
    "optimized":  "file:///home/user/evolution_sim_optimized.html#quality=3",
    "opt q2":     "file:///home/user/evolution_sim_optimized.html#quality=2",
    "opt q1":     "file:///home/user/evolution_sim_optimized.html#quality=1",
}

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  const frame = (z) => { const t = performance.now(); gfx.lastT = t - 16;
      if (sim.camera.zoom !== z) sim.camera.zoom = z; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  sim.paused = true; sim.camera.follow = null; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  const out = {};
  for (const z of [0.3, 0.48, 1.4]) {
    sim.camera.zoom = z;
    for (let i = 0; i < 10; i++) frame(z);
    const ms = []; for (let i = 0; i < 24; i++) ms.push(frame(z));
    out[z] = med(ms);
  }
  return out;
}
"""

async def one(b, url):
    pg = await b.new_page(viewport={"width": 1440, "height": 900})
    await pg.goto(url); await pg.wait_for_timeout(500)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.wait_for_timeout(80)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
    v = await pg.evaluate(JS)
    await pg.close(); return v

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        res = {k: [] for k in CASES}
        order = list(CASES)
        for r in range(3):
            seq = order if r % 2 == 0 else list(reversed(order))
            for k in seq:
                res[k].append(await one(b, CASES[k]))
        await b.close()
    zooms = [0.3, 0.48, 1.4]
    print(f"{'вариант':<12}" + "".join(f"{'z='+str(z):>12}" for z in zooms) + "   (медиана ms/кадр)")
    base = None
    for k in CASES:
        row = [statistics.median(float(x[str(z)]) for x in res[k]) for z in zooms]
        if base is None: base = row
        print(f"{k:<12}" + "".join(f"{v:>12.1f}" for v in row) + "   " + " ".join(f"{o/v:.2f}x" for o, v in zip(base, row)))
    print("\nзамеры optimized:", [[x[str(z)] for z in zooms] for x in res["optimized"]])

asyncio.run(main())
