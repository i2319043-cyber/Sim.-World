import asyncio, json
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  const frame = () => { const t = performance.now(); gfx.lastT = t - 16; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  const bench = (n = 14) => { for (let i = 0; i < 6; i++) frame(); const ms = []; for (let i = 0; i < n; i++) ms.push(frame()); return med(ms); };
  const orig = {};
  const names = ["fillRect", "fill", "stroke", "drawImage", "save", "restore", "arc", "ellipse", "fillText", "setTransform"];
  names.forEach(n => { orig[n] = ctx[n]; });
  const restore = () => names.forEach(n => { ctx[n] = orig[n]; });
  const res = { base: bench() };

  // 1) отключаем большие fillRect (>40% экрана)
  ctx.fillRect = function (x, y, w, h) { if (Math.abs(w * h) > 0.4 * viewW * viewH) return; return orig.fillRect.apply(this, arguments); };
  res['без больших fillRect'] = bench(); restore();
  // 2) все fillRect
  ctx.fillRect = function () { }; res['без fillRect'] = bench(); restore();
  // 3) все fill (заливка путей)
  ctx.fill = function () { }; res['без fill()'] = bench(); restore();
  // 4) все stroke
  ctx.stroke = function () { }; res['без stroke()'] = bench(); restore();
  // 5) drawImage: большие источники (>600 px)
  ctx.drawImage = function (src) { if ((src.width || 0) > 600) return; return orig.drawImage.apply(this, arguments); };
  res['без больших drawImage'] = bench(); restore();
  // 6) drawImage: мелкие спрайты (<=600)
  ctx.drawImage = function (src) { if ((src.width || 0) <= 600) return; return orig.drawImage.apply(this, arguments); };
  res['без мелких drawImage'] = bench(); restore();
  // 7) весь drawImage
  ctx.drawImage = function () { }; res['без drawImage'] = bench(); restore();
  // 8) arc / ellipse (анимация)
  ctx.arc = function () { }; res['без arc'] = bench(); restore();
  ctx.ellipse = function () { }; res['без ellipse'] = bench(); restore();
  // 9) save/restore
  ctx.save = function () { }; ctx.restore = function () { }; res['без save/restore'] = bench(); restore();
  // 10) setTransform
  ctx.setTransform = function () { }; res['без setTransform'] = bench(); restore();
  res.after = bench();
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
        r = await pg.evaluate(JS)
        base = r["base"]
        for k, v in r.items():
            print(f"{k:24} {v:7.1f} мс   экономия {base - v:6.1f}")
        await b.close()

asyncio.run(main())
