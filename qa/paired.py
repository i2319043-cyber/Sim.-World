import asyncio, io, statistics
from playwright.async_api import async_playwright
OPT = io.open("/home/user/evolution_sim_optimized.html", encoding="utf-8").read()
ANCHOR = "const treeBatchOn = z <= 0.95 && gfx.q >= 1 && gfx.q <= 2;"
no_batch = OPT.replace(ANCHOR, "const treeBatchOn = false;")
assert no_batch != OPT, "якорь не найден"
io.open("/tmp/nb.html","w",encoding="utf-8").write(no_batch)
CASES = {
 "old_fixed":   "file:///home/user/evolution_sim_fixed.html",
 "opt_batch":   "file:///home/user/evolution_sim_optimized.html#quality=2",
 "opt_nobatch": "file:///tmp/nb.html#quality=2",
}
M = """async () => {
    sim.paused = true;
    const orig = window.renderWorld; let n=0, ms=0;
    window.renderWorld = function(){ const t=performance.now(); orig.apply(this,arguments); ms += performance.now()-t; n++; };
    await new Promise(r=>setTimeout(r,2000));
    window.renderWorld = orig;
    return +(ms/Math.max(1,n)).toFixed(2);
}"""
async def one(b, url):
    pg = await b.new_page(viewport={"width":1440,"height":900})
    await pg.goto(url); await pg.wait_for_timeout(600)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }"); await pg.wait_for_timeout(80)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1600)
    v = await pg.evaluate(M)
    await pg.close(); return v
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        res = {k: [] for k in CASES}
        order = list(CASES)
        for r in range(5):
            seq = order if r % 2 == 0 else list(reversed(order))
            for k in seq:
                res[k].append(await one(b, CASES[k]))
        base = statistics.median(res["old_fixed"])
        print(f"\n{'вариант':<14}{'ms/кадр':>9}{'vs old':>9}   замеры")
        for k in CASES:
            m = statistics.median(res[k])
            print(f"{k:<14}{m:9.2f}{base/m:8.2f}×   {res[k]}")
        await b.close()
asyncio.run(main())
