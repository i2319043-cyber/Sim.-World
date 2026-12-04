import asyncio
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  const frame = () => { const t = performance.now(); gfx.lastT = t - 16; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  const bench = (n = 16) => { for (let i = 0; i < 6; i++) frame(); const ms = []; for (let i = 0; i < n; i++) ms.push(frame()); return med(ms); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; gfx.time = 0;
  sim.camera.x = 1250; sim.camera.y = 1250;
  const res = { base: bench() };
  const trees = gfx.trees, tufts = gfx.tufts, glints = gfx.glints, wild = gfx.wild, houses = gfx.houses;
  gfx.trees = []; res['без деревьев'] = bench(); gfx.trees = trees;
  gfx.tufts = []; res['без травы'] = bench(); gfx.tufts = tufts;
  gfx.glints = []; res['без бликов'] = bench(); gfx.glints = glints;
  gfx.wild = []; res['без живности'] = bench(); gfx.wild = wild;
  gfx.houses = []; res['без домов'] = bench(); gfx.houses = houses;
  gfx.trees = []; gfx.tufts = []; gfx.wild = []; res['только фон+люди+здания'] = bench();
  gfx.trees = trees; gfx.tufts = tufts; gfx.wild = wild;
  // где густо: сколько деревьев в кадре
  const z = 0.48, hw = 1440 / 2 / z, hh = 900 / 2 / z;
  const vis = gfx.trees.filter(t => !t.hide && Math.abs(t.x - 1250) < hw + 80 && Math.abs(t.y - 1250) < hh + 100);
  res.info = { trees: gfx.trees.length, vis: vis.length, tufts: gfx.tufts.length, q: gfx.q, dpr: gfx.dpr, tuftCap: gfx.tuftCap };
  return res;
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
        for k, v in (await pg.evaluate(JS)).items(): print(f"{k:26} {v}")
        await b.close()

asyncio.run(main())
