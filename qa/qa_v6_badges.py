#!/usr/bin/env python3
"""Значки состояния над жителями в 3D.

Зачем: в 3D-режиме значков не было вовсе (их рисовала только 2D-функция
drawStatusBadge), и жителей приходилось искать по всему острову. Теперь над
каждым висит лицо, меняющееся по состоянию: вопрос, недовольный, радостный,
сердечко и т.д.

Проверки:
  1) значки существуют и их столько же, сколько жителей;
  2) они видны в кадре (проекция камеры внутри вьюпорта);
  3) значки — Sprite (билборд): камера смотрит сверху под углом, и плоскость
     была бы видна «с ребра» — на этом уже теряли время;
  4) состояния разные: подменяем мораль/голод/здоровье разным жителям и
     требуем, чтобы человек-состояния расходились;
  5) размер в разумных пределах (экранный, а не пиксель и не пол-экрана);
  6) нет pageerror.

Запуск: python3 qa/qa_v6_badges.py [путь-к-сборке]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()
OUT = ROOT / 'qa'

ok = fail = 0


def check(cond, name, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f"  ✓ {name}{(' — ' + extra) if extra else ''}")
    else:
        fail += 1
        print(f"  ✗ {name}{(' — ' + extra) if extra else ''}")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--use-gl=angle', '--use-angle=swiftshader',
                  '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
        )
        page = await browser.new_page(viewport={'width': 1440, 'height': 900})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await page.goto(HTML, wait_until='load')
        await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)
        await page.click('#ssBtnNew')
        await page.wait_for_timeout(400)
        await page.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
        await page.wait_for_timeout(200)
        await page.click('#ssBtnStart')
        await page.wait_for_timeout(2600)

        # разводим состояния: разные люди — разные беды
        states = await page.evaluate("""() => {
            const variants = [
                p => { p.morale = 95; p.hp = 100; p.hunger = 10; p.energy = 90; },
                p => { p.morale = 12; },
                p => { p.hp = 18; },
                p => { p.hunger = 95; },
                p => { p.emo = p.emo || {}; p.emo.fear = 92; },
                p => { p.energy = 8; },
                p => { p.preg = true; },
                p => { p.confuseUntil = sim.tickCount + 999999; }
            ];
            sim.people.slice(0, variants.length).forEach((p, i) => {
                try { variants[i](p); } catch (e) {}
            });
            return sim.people.slice(0, variants.length).map(p => personStatus(p).k);
        }""")
        print('   состояния:', ', '.join(states))

        # наводим камеру на первую группу людей
        await page.evaluate("""() => {
            const ps = sim.people.slice(0, 8);
            const cx = ps.reduce((a, p) => a + p.x, 0) / ps.length;
            const cy = ps.reduce((a, p) => a + p.y, 0) / ps.length;
            sim.camera.x = cx; sim.camera.y = cy; sim.camera.zoom = 1.4;
            __V6.cam.pitch = 0.85; __V6.cam.az = 2.35;
            sim.paused = true; sim.tickCount = 810;
        }""")
        await page.wait_for_timeout(1200)

        info = await page.evaluate("""() => {
            const cam = __V6.camera;
            const out = {total: 0, sprites: 0, planes: 0, inView: 0, scales: []};
            __V6.scene.traverse(o => {
                if (o.renderOrder !== 30) return;
                out.total++;
                if (o.isSprite) out.sprites++; else out.planes++;
                const v = o.position.clone().project(cam);
                const sx = (v.x * 0.5 + 0.5) * 1440, sy = (-v.y * 0.5 + 0.5) * 900;
                if (sx > 0 && sx < 1440 && sy > 0 && sy < 900 && v.z < 1) out.inView++;
                out.scales.push(Math.round(o.scale.x));
            });
            out.people = sim.people.length;
            out.uniqueStates = new Set(sim.people.map(p => personStatus(p).k)).size;
            // без значков Math.min() даёт Infinity, и проверка «размер в пределах»
            // проходила ложно — поэтому фиксируем 0
            out.scaleMin = out.scales.length ? Math.min(...out.scales) : 0;
            out.scaleMax = out.scales.length ? Math.max(...out.scales) : 0;
            // экранный размер: высота вьюпорта * scale / (2 * dist * tan(fov/2)), fov 46°
            const vh = window.innerHeight, fovK = 2 * Math.tan(23 * Math.PI / 180);
            out.px = __V6.scene ? [] : [];
            __V6.scene.traverse(o => {
                if (o.renderOrder !== 30) return;
                const d = cam.position.distanceTo(o.position);
                out.px.push(Math.round(vh * o.scale.y / (d * fovK)));
            });
            out.pxMin = out.px.length ? Math.min(...out.px) : 0;
            out.pxMax = out.px.length ? Math.max(...out.px) : 0;
            return out;
        }""")
        print(f"   значков: {info['total']} (sprite {info['sprites']}, плоскости {info['planes']}), "
              f"в кадре: {info['inView']}, размер {info['pxMin']}–{info['pxMax']} px")

        check(info['total'] == info['people'], 'значок у каждого жителя',
              f"{info['total']} из {info['people']}")
        check(info['planes'] == 0 and info['sprites'] == info['total'],
              'значки — билборды (Sprite), а не плоскости', f"плоскостей {info['planes']}")
        check(info['inView'] >= 3, 'значки попадают в кадр', f"{info['inView']}")
        check(info['uniqueStates'] >= 5, 'состояния различаются',
              f"{info['uniqueStates']} разных")
        # Размер мерим на ЭКРАНЕ, а не в мировых единицах: мир масштабируется
        # камерой, и «мировые 7» при близком зуме — это те же 13 px на экране.
        # Раньше проверка смотрела o.scale и ложно падала при зуме 1.4.
        # Порог поднят осознанно: 13 px не читались (просьба игрока), теперь
        # база 19 px, вблизи 26 px. Верхняя граница — 60 px, чтобы значок не
        # закрывал пол-экрана при сильном приближении.
        check(info['total'] > 0 and 16 <= info['pxMin'] and info['pxMax'] <= 60,
              'размер в разумных пределах (на экране)',
              f"{info['pxMin']}–{info['pxMax']} px")
        check(info['pxMin'] >= 18, 'значок читается даже на общем плане',
              f"минимум {info['pxMin']} px (было 13)")
        check(len(errs) == 0, 'нет pageerror', f'{len(errs)}' if errs else '0')

        # Значки преступлений: погоня, тюрьма и жертва — те же пульсирующие
        # состояния, что и остальные. Здесь же проверяем prefers-reduced-motion:
        # во второй вкладке пульс обязан быть ровно 1.
        crime = await page.evaluate("""() => {
            const a = sim.people[0];
            a.life = a.life || {}; a.life.act = 'flee'; a.life.walk = true;
            a.life.dur = 1e9; a.life.t = 1e9; a.wanted = 5;
            sim.camera.x = a.x; sim.camera.y = a.y; sim.camera.zoom = 1.6;
            const out = [];
            for (let k = 0; k < 6; k++) { runTicks(3); __V6.frame(); out.push(+__V6.lastPulse.toFixed(4)); }
            return {pulses: out, st: personStatus(a).k};
        }""")
        check(crime['st'] in ('wanted', 'fear') and max(crime['pulses']) > 1.005,
              'у преступника в розыске пульсирующий значок',
              f"статус {crime['st']}, пульс {min(crime['pulses'])}–{max(crime['pulses'])}")

        rm = await browser.new_page(viewport={'width': 1000, 'height': 700}, reduced_motion='reduce')
        await rm.goto(HTML, wait_until='load')
        await rm.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)
        await rm.click('#ssBtnNew'); await rm.wait_for_timeout(300)
        await rm.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
        await rm.wait_for_timeout(200)
        await rm.click('#ssBtnStart'); await rm.wait_for_timeout(1800)
        calm = await rm.evaluate("""() => {
            const a = sim.people[0];
            a.life = a.life || {}; a.life.act = 'flee'; a.life.walk = true;
            a.life.dur = 1e9; a.life.t = 1e9; a.wanted = 5;
            sim.camera.x = a.x; sim.camera.y = a.y; sim.camera.zoom = 1.6;
            const out = [];
            for (let k = 0; k < 6; k++) { runTicks(3); __V6.frame(); out.push(+__V6.lastPulse.toFixed(4)); }
            return {reduced: V6_REDUCED, pulses: out};
        }""")
        check(calm['reduced'] and set(calm['pulses']) == {1.0},
              'при prefers-reduced-motion значки не пульсируют',
              f"reduced={calm['reduced']}, пульс {sorted(set(calm['pulses']))}")
        await rm.close()

        # значок не прячется за домами: depthTest выключен
        depth = await page.evaluate("""() => {
            let dt = null;
            __V6.scene.traverse(o => { if (o.renderOrder === 30 && dt === null) dt = o.material.depthTest; });
            return dt;
        }""")
        check(depth is False and info['total'] > 0,
              'значок рисуется поверх домов и деревьев', str(depth))

        txt = (f"жителей {info['people']}, значков {info['total']}, "
               f"в кадре {info['inView']}, состояний {info['uniqueStates']}\n"
               f"размер {info['pxMin']}–{info['pxMax']} px экрана\n")
        (OUT / 'v6_badges_check.txt').write_text(txt, encoding='utf-8')
        print(f"\nИТОГ: {ok} ок, {fail} провалено")
        await browser.close()
        return 1 if fail else 0


sys.exit(asyncio.run(main()))
