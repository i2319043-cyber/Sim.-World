import asyncio, sys
from playwright.async_api import async_playwright

URL_V2 = "file:///home/user/evolution_sim_v3.html"
URL_V1 = "file:///home/user/evolution_sim_optimized.html"
SETUP = "() => { Start.cfg().seedText='777'; Start.show('setup'); }"


async def boot(b, url, vw=1440, vh=900, mobile=False):
    ctx = await b.new_context(viewport={"width": vw, "height": vh},
                              device_scale_factor=2 if mobile else 1,
                              is_mobile=mobile, has_touch=mobile)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("PAGEERROR: " + str(e)[:200]))
    pg.on("console", lambda m: errs.append("ERR: " + m.text[:160]) if m.type == "error" else None)
    await pg.goto(url)
    await pg.wait_for_timeout(600)
    await pg.click("#ssBtnNew")
    await pg.wait_for_timeout(700)
    await pg.evaluate(SETUP)
    await pg.wait_for_timeout(100)
    await pg.click("#ssBtnStart")
    await pg.wait_for_timeout(1600)
    return ctx, pg, errs


async def main():
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch()

        # --- 1. длинный прогон: 10 лет, экосистема, кнопки
        ctx, pg, errs = await boot(b, URL_V2)
        await pg.evaluate("() => { for (let i=0;i<40;i++){ runTicks(4500); } }")
        await pg.wait_for_timeout(800)
        out["10 лет"] = await pg.evaluate("""() => ({ y: sim.year, pop: sim.people.length,
            animals: ecoAlive().length, counts: ecoCount(),
            nan: sim.people.filter(p=>isNaN(p.x)||isNaN(p.y)||isNaN(p.hp)).length,
            outOfMap: gfx.wild.filter(a=>a.x<0||a.x>WORLD_SIZE||a.y<0||a.y>WORLD_SIZE).length,
            inWater: gfx.wild.filter(a=>a.kind!=='bird' && !isLandAt(a.x,a.y)).length,
            eco: {...sim.eco} })""")

        # --- 2. все кнопки
        ids = await pg.evaluate("() => [...document.querySelectorAll('button[id],button[data-speed]')].map(b=>b.id||('speed'+b.dataset.speed))")
        clicked, failed = 0, []
        for bid in ids:
            if bid in ("btnLoadWorld", "btnSaveWorld"):
                continue
            try:
                loc = pg.locator(f"#{bid}") if not bid.startswith("speed") else pg.locator(f"[data-speed='{bid[5:]}']")
                if await loc.count() == 0:
                    continue
                await loc.first.click(timeout=1500, force=True)
                clicked += 1
                await pg.wait_for_timeout(120)
            except Exception as ex:
                failed.append(bid)
        out["кнопки"] = {"нажато": clicked, "не удалось": failed}

        # --- 3. сохранение/загрузка
        await pg.evaluate("() => { for (let i=0;i<4;i++) runTicks(4500); }")
        before = await pg.evaluate("() => ({ pop: sim.people.length, y: sim.year, wild: ecoAlive().length, eco: sim.eco.born })")
        await pg.evaluate("() => saveWorld()")
        await pg.evaluate("() => { sim.people.length=0; gfx.wild=[]; sim.year=99; }")
        await pg.evaluate("() => loadWorld()")
        await pg.wait_for_timeout(1200)
        after = await pg.evaluate("() => ({ pop: sim.people.length, y: sim.year, wild: ecoAlive().length })")
        out["сохранение"] = {"до": before, "после": after}
        out["ошибки"] = errs[:6]
        await ctx.close()

        # --- 4. мобильный пинч двумя пальцами
        ctx, pg, errs2 = await boot(b, URL_V2, 390, 844, mobile=True)
        pinch = await pg.evaluate("""() => {
            const c = document.createElement('canvas');
            const cv = document.getElementById('worldCanvas');
            const rect = cv.getBoundingClientRect();
            const mk = (type, id, x, y) => cv.dispatchEvent(new PointerEvent(type, {
                pointerId: id, clientX: x, clientY: y, pointerType: 'touch', bubbles: true, isPrimary: id===1 }));
            const z0 = sim.camera.zoom;
            mk('pointerdown', 1, 180, 400); mk('pointerdown', 2, 220, 440);
            mk('pointermove', 1, 150, 370); mk('pointermove', 2, 250, 470);
            const z1 = sim.camera.zoom;
            // «моргание» указателя на Android: палец 2 отпущен и снова нажат
            mk('pointerup', 2, 250, 470);
            mk('pointerdown', 2, 250, 470);
            mk('pointermove', 1, 140, 360); mk('pointermove', 2, 260, 480);
            const z2 = sim.camera.zoom;
            mk('pointerup', 1, 140, 360); mk('pointerup', 2, 260, 480);
            return { zoomStart: z0, afterPinch: z1, afterBlink: z2,
                     cam: [Math.round(sim.camera.x), Math.round(sim.camera.y)],
                     jump: Math.abs(z2 - z1) / Math.max(0.001, z1) };
        }""")
        out["мобильный пинч"] = pinch
        out["мобильные ошибки"] = errs2[:4]
        await ctx.close()

        # --- 5. офлайн
        ctx = await b.new_context(viewport={"width": 1100, "height": 700})
        await ctx.route("**://*/**", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
        pg = await ctx.new_page()
        off_errs = []
        pg.on("pageerror", lambda e: off_errs.append(str(e)[:150]))
        await pg.goto(URL_V2)
        await pg.wait_for_timeout(600)
        await pg.click("#ssBtnNew")
        await pg.wait_for_timeout(500)
        await pg.evaluate(SETUP)
        await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart")
        await pg.wait_for_timeout(1500)
        await pg.evaluate("() => { runTicks(4500 * 2); }")
        off = await pg.evaluate("() => ({ pop: sim.people.length, animals: ecoAlive().length, q: gfx.q })")
        out["офлайн"] = {"состояние": off, "ошибки": off_errs[:3]}
        await ctx.close()

        # --- 6. производительность: кадр и день симуляции (v1 против v2)
        perf = {}
        for name, url in (("v1", URL_V1), ("v2", URL_V2)):
            ctx, pg, _ = await boot(b, url)
            await pg.evaluate("() => { for (let i=0;i<8;i++) runTicks(4500); }")
            await pg.wait_for_timeout(600)
            perf[name] = await pg.evaluate("""() => {
                const med=a=>{a=a.slice().sort((x,y)=>x-y);return +a[a.length>>1].toFixed(1)};
                const dts=[]; for(let i=0;i<5;i++){const t=performance.now(); runTicks(4500); dts.push(performance.now()-t);}
                const fr=[]; for(let i=0;i<10;i++){const t=performance.now(); renderWorld(); ctx.getImageData(0,0,1,1); fr.push(performance.now()-t);}
                return { dayMs: med(dts), frameMs: med(fr), pop: sim.people.length, animals: (typeof ecoAlive==='function'? ecoAlive().length : gfx.wild.length) };
            }""")
            await ctx.close()
        out["производительность"] = perf

        await b.close()

    import json
    print(json.dumps(out, ensure_ascii=False, indent=1))


asyncio.run(main())
