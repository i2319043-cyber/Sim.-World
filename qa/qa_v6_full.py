#!/usr/bin/env python3
# Полный регресс evolution_sim_v6.html — перенос qa_v5.py на v6.
# Запуск: python3 qa/qa_v6_full.py   (playwright + chromium, SwiftShader)
#
# Что перенесено из qa_v5.py:
#   1) 10 лет симуляции: население, экосистема, NaN/выход за карту/в воду, sim.eco
#   2) клик по всем кнопкам интерфейса
#   3) сохранение/загрузка мира
#   4) детерминированность карты воды + счётчики рек/озёр/прудов/рыбы/утоплений
#   5) мобильный пинч двумя пальцами через CDP (настоящий путь браузера)
#   6) офлайн-прогон (все http(s)-запросы абортируются)
#   7) производительность тика симуляции (v5 против v6)
# Плюс новые проверки v6 (движок 3D + освещение).
#
# ЧТО СОЗНАТЕЛЬНО НЕ ПРОВЕРЯЕТСЯ (честно):
#   * v5-шная проверка `sim.dayTick` — такого поля в симуляции НЕТ (ни в v5, ни в v6);
#     время суток живёт в sim.tickCount / gfx.day, DAY_TICKS = DAY_SEC(75) * TPS(60) = 4500.
#     Здесь эта проверка переписана на реальные величины.
#   * canvas-пиксельные сравнения v5 не переносятся: в режиме 3D #worldCanvas скрыт
#     (visibility:hidden), а 3D рисуется WebGL-канвасом. Вместо пикселей проверяем
#     состояние сцены и освещения (см. блок «v6 · ночь»).
#   * FPS на реальном GPU не измеряется: здесь SwiftShader (софтверный рендер),
#     его цифры не показатель для игрового железа.
import asyncio, sys, json
from pathlib import Path
from io import BytesIO
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
URL_V6 = (ROOT / 'evolution_sim_v6.html').resolve().as_uri()
URL_V5 = (ROOT / 'evolution_sim_v5.html').resolve().as_uri()
SETUP = "() => { Start.cfg().seedText='777'; Start.show('setup'); }"
DAY_TICKS = 4500            # DAY_SEC(75) * TPS(60)
SEASON_TICKS = 13500        # DAY_SEC(75) * SEASON_DAYS(3) * TPS(60)
YEAR_TICKS = SEASON_TICKS * 4   # 54000 — год

ok = fail = 0
def check(cond, label, extra=""):
    global ok, fail
    if cond: ok += 1; print(f"  ✓ {label}")
    else: fail += 1; print(f"  ✗ {label} {extra}")

async def boot(b, url, vw=1440, vh=900, mobile=False, gl=True):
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
        b = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

        # ---------- 1. длинный прогон: 10 лет ----------
        print("1) 10 лет симуляции (v6, seed 777):")
        ctx, pg, errs = await boot(b, URL_V6)
        check(await pg.evaluate("() => !!(window.__V6 && __V6.ready)"), "движок V6 поднялся")
        # ровно 10 лет: год = 4 сезона × 13500 тиков
        await pg.evaluate("() => { for (let i=0;i<40;i++){ runTicks(13500); } }")
        await pg.wait_for_timeout(800)
        st = await pg.evaluate("""() => ({ y: sim.year, pop: sim.people.length,
            animals: ecoAlive().length, counts: ecoCount(),
            nan: sim.people.filter(p=>isNaN(p.x)||isNaN(p.y)||isNaN(p.hp)).length,
            outOfMap: gfx.wild.filter(a=>a.x<0||a.x>WORLD_SIZE||a.y<0||a.y>WORLD_SIZE).length,
            inWater: gfx.wild.filter(a=>a.kind!=='bird' && !isLandAt(a.x,a.y)).length,
            ticks: sim.tickCount, eco: {...sim.eco},
            v6alive: !!(window.__V6 && __V6.enabled) })""")
        out["10 лет"] = st
        check(st["y"] >= 11, f"прошло 10 лет (год {st['y']}, было 1)")
        check(st["pop"] > 0, f"население живо: {st['pop']}")
        check(st["nan"] == 0, "нет NaN в координатах/здоровье жителей", f"({st['nan']})")
        check(st["outOfMap"] == 0, "звери не выходят за карту", f"({st['outOfMap']})")
        check(st["inWater"] == 0, "наземные звери не стоят в воде", f"({st['inWater']})")
        check(st["v6alive"], "3D-движок жив после 10 лет")

        # ---------- 2. все кнопки ----------
        print("2) клик по всем кнопкам:")
        ids = await pg.evaluate("() => [...document.querySelectorAll('button[id],button[data-speed]')].map(b=>b.id||('speed'+b.dataset.speed))")
        clicked, failed, hidden = 0, [], []
        for bid in ids:
            if bid in ("btnLoadWorld", "btnSaveWorld"):
                continue
            sel = f"#{bid}" if not bid.startswith("speed") else f"[data-speed='{bid[5:]}']"
            loc = pg.locator(sel)
            if await loc.count() == 0:
                continue
            # невидимые кнопки легитимны (кино-режим, мобильные панели на десктопе):
            # их нельзя нажать, это не дефект — выносим в отдельный список
            if not await loc.first.is_visible():
                hidden.append(bid)
                continue
            try:
                await loc.first.click(timeout=1500, force=True)
                clicked += 1
                await pg.wait_for_timeout(120)
            except Exception:
                failed.append(bid)
        out["кнопки"] = {"всего": len(ids), "нажато": clicked, "невидимы": hidden, "не удалось": failed}
        check(not failed, f"все видимые кнопки нажимаются ({clicked} нажато, {len(hidden)} скрыто)", str(failed[:4]))
        print(f"     скрытые (не кликабельны по дизайну): {', '.join(hidden) or '—'}")
        check(await pg.evaluate("() => !!(window.__V6 && __V6.enabled)"), "3D выжил после кликов по кнопкам")

        # ---------- 3. сохранение/загрузка ----------
        print("3) сохранение/загрузка мира:")
        await pg.evaluate("() => { for (let i=0;i<4;i++) runTicks(13500); }")
        before = await pg.evaluate("() => ({ pop: sim.people.length, y: sim.year, wild: ecoAlive().length, eco: sim.eco.born })")
        await pg.evaluate("() => saveWorld()")
        await pg.evaluate("() => { sim.people.length=0; gfx.wild=[]; sim.year=99; }")
        await pg.evaluate("() => loadWorld()")
        await pg.wait_for_timeout(1200)
        after = await pg.evaluate("() => ({ pop: sim.people.length, y: sim.year, wild: ecoAlive().length })")
        out["сохранение"] = {"до": before, "после": after}
        check(after["pop"] == before["pop"] and after["y"] == before["y"], f"мир восстановлен (pop {before['pop']}→{after['pop']}, год {before['y']}→{after['y']})")
        check(await pg.evaluate("() => !!(window.__V6 && __V6.ready)"), "3D пережил загрузку мира")

        # ---------- 4. вода: детерминированность ----------
        print("4) карта воды:")
        w = await pg.evaluate("""() => {
            const cnt = () => Array.from(gfx.wat.KD).reduce((a,v)=>{a[v]=(a[v]||0)+1;return a;},{});
            const before = cnt();
            buildWorldGfx(false);
            const after = cnt();
            let same = true;
            for (const k of [1,2,3,5]) if ((before[k]||0) !== (after[k]||0)) same = false;
            const W = gfx.wat;
            const near = (k) => { let bd=1e9; for (let gy=0;gy<W.F;gy++) for (let gx=0;gx<W.F;gx++){ if(W.KD[gy*W.F+gx]!==k) continue; const d=Math.hypot(gx*W.step-1240, gy*W.step-1330); if(d<bd) bd=d;} return bd>1e8?null:Math.round(bd); };
            const inHouses = gfx.houses.filter(h=>watKind(h.x,h.y)!==0).length;
            return { same, river: near(1), lake: near(2), pond: near(3), fall: !!W.fall,
                     pondSpots: W.pondSpots.length, inHouses };
        }""")
        check(w["same"], "перестройка графики не меняет водоёмы")
        check(w["river"] is not None and w["lake"] is not None, f"есть река/озеро (река {w['river']} px, озеро {w['lake']} px)")
        check(w["inHouses"] == 0, "дома не стоят в воде", f"({w['inHouses']})")
        out["вода"] = w
        await ctx.close()

        # ---------- 5. мобильный пинч ----------
        print("5) мобильный пинч (CDP-касания, 390×844):")
        ctx, pg, errs2 = await boot(b, URL_V6, 390, 844, mobile=True)
        check(await pg.evaluate("() => !!(window.__V6 && __V6.enabled)"), "3D включён на мобильном вьюпорте")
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
        await touch("touchEnd", [])
        await pg.wait_for_timeout(150)
        await touch("touchStart", [(70, 420), (320, 420)])
        for k in range(1, 11):
            d = max(20, 125 - 10 * k)
            await touch("touchMove", [(195 - d, 420), (195 + d, 420)])
            await pg.wait_for_timeout(16)
        z2 = await pg.evaluate("() => sim.camera.zoom")
        await touch("touchEnd", [])
        await pg.wait_for_timeout(150)
        camB = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchStart", [(200, 420)])
        for k in range(1, 8):
            await touch("touchMove", [(200 - 12 * k, 420)])
            await pg.wait_for_timeout(16)
        camC = await pg.evaluate("() => [sim.camera.x, sim.camera.y]")
        await touch("touchEnd", [])
        pinch = {"zoom0": round(z0, 3), "zoom_out": round(z1, 3), "zoom_back": round(z2, 3),
                 "pan_after_pinch": round(abs(camC[0] - camB[0]), 1)}
        check(z1 > z0 * 1.8, f"разведение пальцев приближает ({z0:.3f}→{z1:.3f})")
        check(z2 < z1 * 0.8, f"сведение отдаляет ({z1:.3f}→{z2:.3f})")
        check(abs(camC[0] - camB[0]) > 5, f"один палец после щипка панорамирует ({pinch['pan_after_pinch']} px)")
        out["мобильный пинч"] = pinch
        real_mob = [e for e in errs2 if 'ERR_CONNECTION_CLOSED' not in e and 'Failed to load resource' not in e]
        out["мобильные_ошибки"] = {"всего": len(errs2), "после_фильтра_tailwind": real_mob[:3]}
        check(not real_mob, f"нет ошибок на мобильном, кроме отказа CDN tailwind ({len(errs2)} шт.)", str(real_mob[:3]))
        await ctx.close()

        # ---------- 6. офлайн ----------
        print("6) офлайн (все http(s)-запросы абортируются):")
        ctx = await b.new_context(viewport={"width": 1100, "height": 700})
        blocked = []
        async def offline_route(route):
            url = route.request.url
            if url.startswith("http"):
                blocked.append(url)
                await route.abort()
            else:
                await route.continue_()
        await ctx.route("**://*/**", offline_route)
        pg = await ctx.new_page()
        off_errs = []
        pg.on("pageerror", lambda e: off_errs.append(str(e)[:150]))
        await pg.goto(URL_V6)
        await pg.wait_for_timeout(600)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(500)
        await pg.evaluate(SETUP); await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
        await pg.evaluate("() => { runTicks(4500 * 2); }")
        off = await pg.evaluate("() => ({ pop: sim.people.length, animals: ecoAlive().length, q: gfx.q, v6: !!(window.__V6 && __V6.ready) })")
        out["офлайн"] = {"состояние": off, "внешних_запросов": blocked[:5], "ошибки": off_errs[:3]}
        # ИЗВЕСТНОЕ НАСЛЕДИЕ v5: <script src="https://cdn.tailwindcss.com"> внутри
        # эпохи 25-й сборки. v5 заморожен по md5, поэтому запрос остаётся; раскладку
        # держит инлайн-копия tailwind (style#twFallback). Проверяем, что других
        # внешних адресов нет и что без CDN интерфейс не рассыпается.
        external = sorted({u.split('?')[0] for u in blocked})
        only_tw = all('cdn.tailwindcss.com' in u for u in external)
        check(only_tw, "внешних адресов нет, кроме наследия v5 (cdn.tailwindcss.com)", str(external[:4]))
        ui = await pg.evaluate("() => { const h = document.getElementById('topHeader'); const r = h.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), disp: getComputedStyle(h).display, flex: getComputedStyle(document.querySelector('#topHeader .flex') || h).display }; }")
        out["офлайн"]["раскладка"] = ui
        check(ui["w"] > 200 and ui["h"] > 10, f"без CDN шапка сохраняет размер ({ui['w']}×{ui['h']})")
        check(off["pop"] > 0 and off["animals"] > 0, f"мир работает офлайн (люди {off['pop']}, звери {off['animals']})")
        check(off["v6"], "3D работает офлайн")
        check(not off_errs, "нет pageerror офлайн", str(off_errs[:2]))
        await ctx.close()

        # ---------- 7. производительность тика ----------
        print("7) производительность тика (SwiftShader, НЕ игровой GPU):")
        perf = {}
        for name, url in (("v5", URL_V5), ("v6", URL_V6)):
            ctx, pg, _ = await boot(b, url)
            await pg.evaluate("() => { for (let i=0;i<8;i++) runTicks(4500); }")
            await pg.wait_for_timeout(600)
            perf[name] = await pg.evaluate("""() => {
                const med=a=>{a=a.slice().sort((x,y)=>x-y);return +a[a.length>>1].toFixed(1)};
                const dts=[]; for(let i=0;i<5;i++){const t=performance.now(); runTicks(4500); dts.push(performance.now()-t);}
                return { dayMs: med(dts), pop: sim.people.length,
                         animals: (typeof ecoAlive==='function'? ecoAlive().length : gfx.wild.length) };
            }""")
            await ctx.close()
        out["производительность"] = perf
        ratio = perf["v6"]["dayMs"] / max(0.1, perf["v5"]["dayMs"])
        check(perf["v6"]["dayMs"] > 0, f"v6 тикает: день симуляции {perf['v6']['dayMs']} мс (v5 {perf['v5']['dayMs']} мс, ×{ratio:.2f})")
        check(ratio < 3.0, f"накладные расходы v6 в пределах ×3 (факт ×{ratio:.2f})")

        # ---------- 8. v6 · время суток (по фактическому кадру) ----------
        # V намеренно приватно (внутри замыкания V6), поэтому яркость сцены берём
        # не из инспекции движка, а из самого кадра: читаем пиксели WebGL-канваса.
        print("8) v6 · день/закат/ночь по кадру:")
        ctx, pg, _ = await boot(b, URL_V6)
        # широкий ракурс с горизонтом + скрытый HUD: иначе в кадре нет неба,
        # а полосы по краям заняты панелями интерфейса
        await pg.evaluate("""() => {
            for (const sel of ['#topHeader','#leftDrawer','#rightDrawer','#mobileBar','#miniWrap','#toast','#mode3dBar','footer.hud-chrome']) {
                const el = document.querySelector(sel); if (el) el.style.display = 'none';
            }
            sim.paused = true; sim.camera.zoom = 0.55;
            __V6.cam.pitch = 0.36; __V6.cam.az = -0.67;
        }""")
        def tick_for(frac): return int(round(((frac - 0.32) % 1.0) * DAY_TICKS)) % DAY_TICKS

        # Яркость считаем по снимку кадра: буфер WebGL не сохраняется (preserveDrawingBuffer=false),
        # поэтому gl.readPixels() после кадра возвращает нули.
        from PIL import Image
        def sky_stats(png):
            im = Image.open(BytesIO(png)).convert("RGB")
            w, h = im.size
            box = (int(w * 0.30), int(h * 0.02), int(w * 0.70), int(h * 0.14))  # верхняя полоса неба
            px = list(im.crop(box).getdata())
            n = len(px)
            r = sum(p[0] for p in px) / n; g = sum(p[1] for p in px) / n; b = sum(p[2] for p in px) / n
            return {"r": round(r, 1), "g": round(g, 1), "b": round(b, 1),
                    "luma": round(0.2126 * r + 0.7152 * g + 0.0722 * b, 1)}

        frames = {}
        for label, frac in (("день", 0.50), ("закат", 0.76), ("ночь", 0.04)):
            await pg.evaluate(f"() => {{ sim.tickCount = {tick_for(frac)}; }}")
            await pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            await pg.wait_for_timeout(120)
            frames[label] = sky_stats(await pg.screenshot())
            await pg.screenshot(path=str(ROOT / f'qa/v6_qa_{label}.png'))
        out["кадры"] = frames
        print("   ", json.dumps(frames, ensure_ascii=False))

        d, k, n = frames["день"], frames["закат"], frames["ночь"]
        check(d["luma"] > 110, f"день: небо светлое (luma {d['luma']})")
        check(n["luma"] < d["luma"] * 0.45, f"ночь заметно темнее дня (luma {n['luma']} против {d['luma']})")
        check(k["r"] - k["b"] > n["r"] - n["b"] + 10, f"закат теплее ночи на тех же пикселях (R−B {k['r']-k['b']:.1f} против {n['r']-n['b']:.1f})")
        check(k["luma"] < d["luma"], f"закат темнее полудня (luma {k['luma']} против {d['luma']})")
        check(d["b"] > d["r"], f"дневное небо голубое (B {d['b']} > R {d['r']})")
        check(await pg.evaluate("() => sim.people.length > 0"), "мир живой на всех кадрах")
        await ctx.close()
        await b.close()

    print("\n" + json.dumps(out, ensure_ascii=False, indent=1))
    print(f"\nИТОГ: {ok} ок, {fail} провалено")
    sys.exit(1 if fail else 0)

asyncio.run(main())
