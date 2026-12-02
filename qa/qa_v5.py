import asyncio, sys
from playwright.async_api import async_playwright

URL_V2 = "file:///home/user/evolution_sim_v5.html"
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
        # --- 3б. вода: детерминированность карты и сохранность счётчиков
        out["вода"] = await pg.evaluate("""() => {
            const cnt = () => Array.from(gfx.wat.KD).reduce((a,v)=>{a[v]=(a[v]||0)+1;return a;},{});
            const before = cnt();
            buildWorldGfx(false);
            const after = cnt();
            let same = true;
            for (const k of [1,2,3,5]) if ((before[k]||0) !== (after[k]||0)) same = false;
            const W = gfx.wat;
            const near = (k) => { let bd=1e9; for (let gy=0;gy<W.F;gy++) for (let gx=0;gx<W.F;gx++){ if(W.KD[gy*W.F+gx]!==k) continue; const d=Math.hypot(gx*W.step-1240, gy*W.step-1330); if(d<bd) bd=d;} return bd>1e8?null:Math.round(bd); };
            const inHouses = gfx.houses.filter(h=>watKind(h.x,h.y)!==0).length;
            return { before, after, same, river: near(1), lake: near(2), pond: near(3), fall: !!W.fall,
                     pondSpots: W.pondSpots.length, inHouses, survey: sim.wat && sim.wat.survey,
                     fish: (sim.wat&&sim.wat.fish)||0, drown: (sim.wat&&sim.wat.drown)||0,
                     thirstAvg: Math.round(sim.people.reduce((s,p)=>s+(p.thirst||0),0)/Math.max(1,sim.people.length)) };
        }""")
        await ctx.close()

        # --- 4. мобильный пинч двумя пальцами
        ctx, pg, errs2 = await boot(b, URL_V2, 390, 844, mobile=True)
        # Настоящий щипок через CDP: синтетические PointerEvent в прошлой версии теста
        # проходили мимо реального пути браузера и не замечали, что жест не работает
        # (разведение пальцев вдвое давало зум 0.300 -> 0.311).
        cdp = await ctx.new_cdp_session(pg)
        async def touch(kind, pts):
            await cdp.send("Input.dispatchTouchEvent", {"type": kind,
                "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
        z0 = await pg.evaluate("() => sim.camera.zoom")
        cam0 = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchStart", [(150, 400), (240, 400)])
        for k in range(1, 14):
            d = 45 * k
            await touch("touchMove", [(195 - d, 400), (195 + d, 400)])
            await pg.wait_for_timeout(16)
        z1 = await pg.evaluate("() => sim.camera.zoom")
        camA = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchEnd", [])
        await pg.wait_for_timeout(150)
        # обратный жест: пальцы сходятся
        await touch("touchStart", [(70, 420), (320, 420)])
        for k in range(1, 11):
            d = max(20, 125 - 10 * k)
            await touch("touchMove", [(195 - d, 420), (195 + d, 420)])
            await pg.wait_for_timeout(16)
        z2 = await pg.evaluate("() => sim.camera.zoom")
        await touch("touchEnd", [])
        await pg.wait_for_timeout(150)
        # один палец после щипка должен панорамировать, а не прыгать
        camB = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchStart", [(200, 420)])
        for k in range(1, 8):
            await touch("touchMove", [(200 - 12 * k, 420)])
            await pg.wait_for_timeout(16)
        camC = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchEnd", [])
        pinch = {"zoom0": round(z0, 3), "zoom_out": round(z1, 3), "zoom_back": round(z2, 3),
                 "grew": z1 > z0 * 1.8, "shrank": z2 < z1 * 0.8,
                 "pan_after_pinch": round(abs(camC[0] - camB[0]), 1)}
        out["мобильный пинч (CDP-касания)"] = pinch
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
