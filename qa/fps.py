import asyncio, io, statistics
from playwright.async_api import async_playwright

CASES = {
 "old_fixed":        "file:///home/user/evolution_sim_fixed.html",
 "opt_q3":          "file:///home/user/evolution_sim_optimized.html#quality=3",
 "opt_q2":          "file:///home/user/evolution_sim_optimized.html#quality=2",
 "opt_q1":          "file:///home/user/evolution_sim_optimized.html#quality=1",
 "opt_auto":        "file:///home/user/evolution_sim_optimized.html",
}

FPS = """async () => {
    // считаем реальные кадры renderWorld за 4 секунды при работающей симуляции
    const orig = window.renderWorld;
    let n = 0, ms = 0;
    window.renderWorld = function(){ const t = performance.now(); orig.apply(this, arguments); ms += performance.now()-t; n++; };
    await new Promise(r => setTimeout(r, 4000));
    window.renderWorld = orig;
    return {fps: +(n/4).toFixed(1), msPerFrame: +(ms/Math.max(1,n)).toFixed(1), q: (window.getQuality ? getQuality().q : null), dpr: gfx.dpr, pop: sim.people.length};
}"""

async def one(b, url):
    pg = await b.new_page(viewport={"width":1440,"height":900})
    errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)[:150]))
    await pg.goto(url); await pg.wait_for_timeout(600)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(120)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(3000)
    r = await pg.evaluate(FPS)
    if errs: print("  ошибки:", errs)
    await pg.close()
    return r

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        res = {}
        for r in range(2):
            for name, url in CASES.items():
                res.setdefault(name, []).append(await one(b, url))
        print(f"\n{'случай':<14}{'FPS':>7}{'ms/кадр':>9}{'качество':>10}{'dpr':>5}")
        for name in CASES:
            fps = statistics.median([x["fps"] for x in res[name]])
            ms = statistics.median([x["msPerFrame"] for x in res[name]])
            print(f"{name:<14}{fps:7.1f}{ms:9.1f}{str(res[name][0]['q']):>10}{res[name][0]['dpr']:>5}")
        await b.close()
asyncio.run(main())
