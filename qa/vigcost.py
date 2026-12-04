import asyncio
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  for (let i = 0; i < 4; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  const timeIt = (fn, n = 16) => { const ms = []; for (let i = 0; i < n; i++) { const t = performance.now(); fn(); ctx.getImageData(0, 0, 1, 1); ms.push(performance.now() - t); } return med(ms); };
  const z = 0.48, dpr = gfx.dpr;
  const setup = (q) => { ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = q; };
  const res = {};
  for (const q of ['low', 'medium', 'high']) {
    res['виньетка ' + q] = timeIt(() => { setup(q); ctx.drawImage(gfx.vig, 0, 0, viewW, viewH); });
  }
  res['виньетка без сглаживания'] = timeIt(() => { setup('low'); ctx.imageSmoothingEnabled = false; ctx.drawImage(gfx.vig, 0, 0, viewW, viewH); ctx.imageSmoothingEnabled = true; });
  // пена: полная и половинная текстура
  const ws = z, kx = viewW / 2 - 1250 * z, ky = viewH / 2 - 1250 * z;
  const region = (src) => { const hw = viewW / 2 / z + 8, hh = viewH / 2 / z + 8;
    const fx = Math.max(0, 1250 - hw), fy = Math.max(0, 1250 - hh), fr = Math.min(2500, 1250 + hw), fb = Math.min(2500, 1250 + hh);
    const k = src.width / 2500; return [src, fx * k, fy * k, (fr - fx) * k, (fb - fy) * k, fx, fy, fr - fx, fb - fy]; };
  const world = () => { ctx.setTransform(dpr * z, 0, 0, dpr * z, dpr * kx, dpr * ky); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'low'; };
  res['пена 2048 регион'] = timeIt(() => { world(); ctx.globalAlpha = 0.6; ctx.drawImage(...region(gfx.foam)); ctx.globalAlpha = 1; });
  res['пена 1024 регион'] = timeIt(() => { world(); ctx.globalAlpha = 0.6; ctx.drawImage(...region(gfx.foamH)); ctx.globalAlpha = 1; });
  res['пена 2048 весь мир'] = timeIt(() => { world(); ctx.globalAlpha = 0.6; ctx.drawImage(gfx.foam, 0, 0, 2500, 2500); ctx.globalAlpha = 1; });
  res['пена 1024 весь мир'] = timeIt(() => { world(); ctx.globalAlpha = 0.6; ctx.drawImage(gfx.foamH, 0, 0, 2500, 2500); ctx.globalAlpha = 1; });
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
