#!/usr/bin/env python3
# Дымовой регресс evolution_sim_v6.html (3D-подача поверх v5).
# Запуск: python3 qa/qa_v6_smoke.py   (playwright + chromium, SwiftShader)
# Проверяет то, чего нет в qa_v5.py: движок V6, ввод камеры, клик-выбор,
# переключение 3D↔2D, ресайз. Логику симуляции покрывает qa_v5.py.
import asyncio, sys
from playwright.async_api import async_playwright

# путь к сборке можно переопределить — для отрицательного контроля
# (python3 qa/qa_v6_smoke.py /tmp/neg.html)
HTML = (sys.argv[1] if len(sys.argv) > 1
        else "/home/user/evolution_sim_v6.html")
HTML = "file://" + HTML if not HTML.startswith("file://") else HTML
ok, fail = 0, 0
def check(cond, label):
    global ok, fail
    if cond: ok += 1; print(f"  ✓ {label}")
    else: fail += 1; print(f"  ✗ {label}")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = await b.new_page(viewport={"width": 1280, "height": 800})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto(HTML); await pg.wait_for_timeout(1000)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(250)
        await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }"); await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1600)

        print("движок и старт:")
        st = await pg.evaluate("() => ({en: window.__V6 && __V6.enabled, ready: __V6.ready, fail: __V6.failReason, cv: !!document.getElementById('threeCanvas'), people: sim.people.length})")
        check(st["en"] is True, "3D включён по умолчанию")
        check(st["ready"] is True and st["fail"] == "", "V6 готов без ошибок (WebGL доступен)")
        check(st["cv"], "канвас threeCanvas создан")
        check(st["people"] == 28, "мир с seed 777 стартует (28 жителей)")
        check(await pg.evaluate("document.body.classList.contains('mode3d')"), "body.mode3d выставлен")

        print("клик-выбор:")
        sel = await pg.evaluate("""() => {
            const ps = sim.people.map(p => ({id: p.id, pr: __V6.project(p.x, p.y)})).filter(o => o.pr && !o.pr.behind);
            ps.sort((a,b) => (Math.hypot(a.pr.x-640,a.pr.y-400)) - (Math.hypot(b.pr.x-640,b.pr.y-400)));
            return ps[0] || null;
        }""")
        if sel:
            await pg.mouse.click(sel["pr"]["x"], sel["pr"]["y"]); await pg.wait_for_timeout(250)
            check(await pg.evaluate("sim.selectedPersonId") == sel["id"], "клик по жителю выбирает его (project+pick)")
        else:
            check(False, "не найден проецируемый житель")

        print("клавиатура и колесо:")
        az0 = await pg.evaluate("__V6.cam.az"); pit0 = await pg.evaluate("__V6.cam.pitch")
        await pg.keyboard.press("q"); await pg.keyboard.press("e"); await pg.keyboard.press("q")
        az1 = await pg.evaluate("__V6.cam.az")
        await pg.keyboard.press("r"); await pg.keyboard.press("f"); await pg.keyboard.press("f")
        pit1 = await pg.evaluate("__V6.cam.pitch")
        check(abs(az1 - (az0 + 0.16)) < 0.01, f"Q/E вращают камеру (az {az0:.2f}->{az1:.2f})")
        check(abs(pit1 - (pit0 - 0.08)) < 0.01, f"R/F меняют наклон (pitch {pit0:.2f}->{pit1:.2f})")
        z0 = await pg.evaluate("sim.camera.zoom")
        await pg.mouse.wheel(0, -240); await pg.wait_for_timeout(150)
        check(await pg.evaluate("sim.camera.zoom") > z0, "колесо приближает")

        print("перетаскивание:")
        cx0, cy0 = await pg.evaluate("[sim.camera.x, sim.camera.y]")
        await pg.mouse.move(640, 400); await pg.mouse.down()
        for i in range(1, 7):
            await pg.mouse.move(640 + i * 12, 400 + i * 8); await pg.wait_for_timeout(20)
        await pg.mouse.up(); await pg.wait_for_timeout(200)
        cx1, cy1 = await pg.evaluate("[sim.camera.x, sim.camera.y]")
        check(abs(cx1 - cx0) + abs(cy1 - cy0) > 1, "ЛКМ-drag панорамирует мир")

        print("переключение 3D↔2D:")
        await pg.click("#btnMode3D"); await pg.wait_for_timeout(350)
        st2 = await pg.evaluate("() => ({en: __V6.enabled, cls: document.body.classList.contains('mode3d'), vis: getComputedStyle(document.getElementById('worldCanvas')).visibility})")
        check(st2["en"] is False and not st2["cls"] and st2["vis"] == "visible", "3D отключается, 2D-канвас виден")
        await pg.click("#btnMode3D"); await pg.wait_for_timeout(350)
        check(await pg.evaluate("__V6.enabled && document.body.classList.contains('mode3d')"), "3D включается обратно")

        print("застройка следует за стадией поселения (этап 33):")
        # Симптом из этапа 33: 3D-сцена строится один раз при gfx.ready и не
        # перестраивается при росте стадии — на старте в «Цифровой эре»
        # рисовались три лачуги при стадии 6 и 12 зданиях в данных.
        # сцена должна быть собрана под ТЕКУЩУЮ стадию, а не под ту, что была при первом кадре
        synced = await pg.evaluate("""() => ({
            liveStage: sim.settlement.stageLevel,
            builtStage: __V6.builtStage,
            liveBuildings: (sim.buildings || []).length,
            builtBuildings: __V6.builtBuildings
        })""")
        check(synced["builtStage"] == synced["liveStage"],
              f"3D-сцена собрана под текущую стадию ({synced['builtStage']} = {synced['liveStage']})")
        check(synced["builtBuildings"] == synced["liveBuildings"],
              f"зданий в сцене столько же, сколько в данных ({synced['builtBuildings']} = {synced['liveBuildings']})")
        # поднимаем стадию штатной функцией и ждём пару кадров — сцена должна догнать
        grew = await pg.evaluate("""() => new Promise(res => {
            syncSettlementProgression(true);
            const want = sim.settlement.stageLevel;
            let n = 0;
            const tick = () => {
                if (__V6.builtStage === want || n++ > 90) return res({ want, built: __V6.builtStage, n });
                requestAnimationFrame(tick);
            };
            requestAnimationFrame(tick);
        })""")
        check(grew["built"] == grew["want"],
              f"рост стадии перестраивает сцену ({grew['built']} = {grew['want']}, кадров {grew['n']})")

        print("погода (дождь/снег/шторм не роняют кадр):")
        check(await pg.evaluate("() => !!document.getElementById('flash3d')"), "слой вспышки flash3d создан")
        for wth in ("Дождь", "Шторм", "Снег"):
            await pg.evaluate("(w) => { sim.weather = w; }", wth)
            await pg.wait_for_timeout(700)
            alive = await pg.evaluate("() => !!(window.__V6 && __V6.enabled && sim.people.length)")
            check(alive, f"погода «{wth}»: мир тикает, движок жив")
        await pg.evaluate("() => { sim.weather = 'Ясно'; }")

        print("ресайз:")
        await pg.set_viewport_size({"width": 900, "height": 700})
        w = 0
        for _ in range(60):
            await pg.wait_for_timeout(100)
            w = await pg.evaluate("document.getElementById('threeCanvas').width")
            if w == 900: break
        check(w == 900, "рендерер следует за окном (900px)")

        print("страничные ошибки:", len(errs))
        for e in errs[:6]: print("   ERR:", e)
        check(not errs, "нет pageerror за всю сессию")
        await b.close()

    print(f"\nИТОГ: {ok} ок, {fail} провалено")
    sys.exit(1 if fail else 0)

asyncio.run(main())
