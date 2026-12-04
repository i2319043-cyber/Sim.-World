import asyncio
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  const frame = () => { const t = performance.now(); gfx.lastT = t - 16; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  const bench = (n = 20) => { for (let i = 0; i < 6; i++) frame(); const ms = []; for (let i = 0; i < n; i++) ms.push(frame()); return med(ms); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; gfx.time = 0;
  const res = {};
  for (const xy of [[1250, 1250], [300, 300], [2000, 2100]]) {
    sim.camera.x = xy[0]; sim.camera.y = xy[1];
    res['q3@' + xy] = bench();
  }
  sim.camera.x = 1250; sim.camera.y = 1250;
  for (const q of [2, 1, 0]) { setQuality(q, true); res['q' + q] = bench(); }
  setQuality(3, true);
  // без людей
  const px = sim.people.map(p => [p.x, p.y]);
  sim.people.forEach(p => { p.x = -9999; });
  res['без людей'] = bench();
  sim.people.forEach((p, i) => { p.x = px[i][0]; p.y = px[i][1]; });
  // без зданий/домов
  const bx = (sim.buildings || []).map(b => [b.x, b.y]);
  (sim.buildings || []).forEach(b => { b.x = -9999; });
  res['без зданий'] = bench();
  (sim.buildings || []).forEach((b, i) => { b.x = bx[i][0]; b.y = bx[i][1]; });
  res['как было'] = bench();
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
        for k, v in (await pg.evaluate(JS)).items(): print(f"{k:18} {v}")
        await b.close()

asyncio.run(main())
