#!/usr/bin/env python3
"""Панель сводки на экране игры: что видно, не заходя вглубь.

Игрок не должен искать число жителей по боковым панелям и вкладкам. Здесь
проверяется, что постоянная панель есть, заполнена настоящими числами,
обновляется при ходе мира и убирается в режимах, где обзору мешать нельзя.

Запуск: python3 qa/qa_v6_hud.py [путь-к-сборке]
"""
import asyncio
import re
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()

ok = fail = 0


def check(cond, name, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f"  ✓ {name}" + (f" — {extra}" if extra else ""))
    else:
        fail += 1
        print(f"  ✗ {name}" + (f" — {extra}" if extra else ""))


async def main():
    errors = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=['--use-gl=swiftshader', '--enable-unsafe-swiftshader'])
        page = await browser.new_page(viewport={'width': 1280, 'height': 800})
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto(HTML, wait_until='load', timeout=60000)
        await page.wait_for_timeout(2600)

        has = await page.evaluate("() => !!document.getElementById('worldBrief')")
        if not has:
            check(False, 'в сборке есть панель сводки', 'нет #worldBrief')
            await browser.close()
            print(f"\nитог: {ok} ok, {fail} fail")
            sys.exit(1)
        check(True, 'в сборке есть панель сводки')

        await page.evaluate("() => Start.launch('new')")
        await page.wait_for_timeout(2800)

        info = await page.evaluate("""() => {
            const el = document.getElementById('worldBrief');
            const r = el.getBoundingClientRect();
            const cs = getComputedStyle(el);
            const rows = ['wbPeople','wbAge','wbFood','wbMood','wbStage','wbCrime','wbPeace'];
            return {w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.x), y: Math.round(r.y),
                    visible: cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 60 && r.height > 60,
                    inView: r.x >= 0 && r.y >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1,
                    texts: Object.fromEntries(rows.map(id => [id, (document.getElementById(id)||{}).textContent || ''])),
                    people: sim.people.length, year: sim.year};
        }""")
        print(f"   панель: {info['w']}×{info['h']} px в ({info['x']},{info['y']}); "
              f"жителей {info['people']}")
        check(info['visible'], 'панель видна на экране игры')
        check(info['inView'], 'панель целиком в кадре и ничего не обрезано',
              f"{info['w']}×{info['h']}")
        check(re.match(r'^\d+\s•\s👶\s\d+$', info['texts']['wbPeople'].strip()) is not None,
              'жители и дети — настоящие числа', info['texts']['wbPeople'].strip())
        check(str(info['people']) == info['texts']['wbPeople'].split()[0],
              'число жителей совпадает с миром', info['texts']['wbPeople'].strip())
        age = info['texts']['wbAge'].strip()
        check(age.startswith('день ') and 'Г' in age and
              any(sn in age for sn in ('весна', 'лето', 'осень', 'зима')),
              'возраст мира: день от сотворения, год и сезон', age)
        check(re.match(r'^\d+$', info['texts']['wbFood'].strip()) is not None,
              'еда — число', info['texts']['wbFood'].strip())
        check('%' in info['texts']['wbMood'], 'настрой в процентах', info['texts']['wbMood'].strip())
        check(re.match(r'^\d/6$', info['texts']['wbStage'].strip()) is not None,
              'уровень поселения', info['texts']['wbStage'].strip())
        check('%' in info['texts']['wbCrime'], 'криминал в процентах',
              info['texts']['wbCrime'].strip())
        check(info['texts']['wbPeace'].strip() != '—', 'мир/война показаны',
              info['texts']['wbPeace'].strip())

        # обновляется ли панель, когда мир идёт
        before = info['texts']['wbAge']
        await page.evaluate("() => { sim.paused = false; runTicks(DAY_TICKS * 40); sim.paused = true; updateAllUi(); }")
        after = await page.evaluate("""() => ({age: document.getElementById('wbAge').textContent,
                                             food: document.getElementById('wbFood').textContent,
                                             people: document.getElementById('wbPeople').textContent,
                                             tick: sim.tickCount})""")
        print(f"   через 40 дней: возраст {before.strip()} → {after['age'].strip()}")
        check(after['age'] != before, 'возраст мира растёт вместе с миром',
              f"{before.strip()} → {after['age'].strip()}")
        check(after['tick'] > 0 and after['food'].strip() != '—', 'живые данные после хода мира',
              f"еда {after['food'].strip()}")
        check(re.match(r'^\d+$', after['people'].split()[0]) is not None,
              'число жителей обновляется вместе с миром', after['people'].strip())

        # не мешает обзору: скрывается в режиме кино и на стартовом экране
        for body_cls, label in [('cinema-mode', 'режим обзора'), ('ss-open', 'стартовый экран')]:
            hidden = await page.evaluate("""(c) => {
                document.body.classList.add(c);
                const el = document.getElementById('worldBrief');
                const vis = getComputedStyle(el).display !== 'none';
                document.body.classList.remove(c);
                return vis;
            }""", body_cls)
            check(hidden is False, f'в режиме «{label}» панель убрана')

        # на узком экране остаётся читаемой и не уезжает за край
        m = await browser.new_page(viewport={'width': 390, 'height': 780})
        await m.goto(HTML, wait_until='load', timeout=60000)
        await m.wait_for_timeout(2500)
        await m.evaluate("() => Start.launch('new')")
        await m.wait_for_timeout(2600)
        mob = await m.evaluate("""() => {
            const r = document.getElementById('worldBrief').getBoundingClientRect();
            return {w: Math.round(r.width), right: Math.round(r.right), iw: innerWidth,
                    font: parseFloat(getComputedStyle(document.getElementById('worldBrief')).fontSize)};
        }""")
        print(f"   телефон 390 px: ширина {mob['w']}, правый край {mob['right']} при {mob['iw']}, шрифт {mob['font']}")
        check(mob['right'] <= mob['iw'] + 1, 'на телефоне панель не уезжает за край',
              f"{mob['right']} > {mob['iw']}")
        check(mob['font'] >= 9.5, 'шрифт на телефоне ещё читается', f"{mob['font']} px")

        check(len(errors) == 0, 'нет pageerror', str(errors[:1]))

        t = info['texts']
        txt = ("панель #worldBrief, этап 41\n"
               f"размер {info['w']}x{info['h']} px в ({info['x']},{info['y']})\n"
               f"люди {t['wbPeople'].strip()}\nвозраст {t['wbAge'].strip()}\n"
               f"еда {t['wbFood'].strip()} · настрой {t['wbMood'].strip()} · "
               f"стадия {t['wbStage'].strip()} · криминал {t['wbCrime'].strip()} · "
               f"{t['wbPeace'].strip()}\n"
               f"через 40 дней: возраст {before.strip()} -> {after['age'].strip()}\n"
               f"телефон 390 px: ширина {mob['w']}, правый край {mob['right']}, шрифт {mob['font']}\n")
        (ROOT / 'qa' / 'v6_hud_check.txt').write_text(txt, encoding='utf-8')
        await browser.close()

    print(f"\nитог: {ok} ok, {fail} fail")
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    asyncio.run(main())
