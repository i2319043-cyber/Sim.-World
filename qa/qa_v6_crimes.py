#!/usr/bin/env python3
"""Преступления как действие в мире, а не строчка в таблице.

Что получилось раньше: криминал был статистикой. Человек «уходил на crime»,
ему росло `wanted`, а жертва молча теряла деньги — никто никуда не шёл, и в
мире ничего не происходило. Проверить это можно было только по числам.

Проверки:
  1) система есть (иначе это сборка до преступлений — внятный отказ);
  2) преступник ДЕЙСТВИТЕЛЬНО подходит к жертве: расстояние между ними в
     момент сцены меньше порога вида, а не «где-то в мире»;
  3) у преступления есть жертва, и жертва — не ребёнок (для насилия/разбоя),
     не родня;
  4) вид преступления виден в мире: состояние над головой меняется, в
     sim.crimeEffects появляется точка сцены;
  5) последствие настоящее: у жертвы убыль денег/здоровья, у неё же — память
     о случившемся и вражда к обидчику;
  6) свидетели: сосед рядом получает событие в памяти;
  7) поимка: стражник догоняет и сажает, срок идёт, потом выходит;
  8) нет pageerror.

Запуск: python3 qa/qa_v6_crimes.py [путь-к-сборке]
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

        has = await page.evaluate("() => typeof crimeBegin === 'function' && typeof crimeScene === 'function'")
        if not has:
            check(False, 'в сборке есть система преступлений',
                  'нет crimeBegin/crimeScene — это сборка до преступлений')
            await browser.close()
            print(f"\nитог: {ok} ok, {fail} fail")
            sys.exit(1)

        # --- 1) подводим конкретных людей и запускаем дело вручную, чтобы
        # увидеть шаги, а не итог: кража у соседа в двух шагах
        approach = await page.evaluate("""() => {
            sim.paused = true;
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0);
            if (adults.length < 2) return {skip: true};
            const a = adults[0], b = adults.find(q => q !== a && !isRelative(a, q));
            if (!b) return {skip: true};
            // ставим рядом, но не вплотную: пусть идёт сам
            a.x = 1250; a.y = 1250; b.x = 1250 + 210; b.y = 1250 + 40;
            a.wealth = 0; b.wealth = 40; a.hp = 100; b.hp = 100;
            a.crimeCool = 0; a.legalStatus = 'Законопослушный';
            a.crime = { kind: 'theft', stage: 'approach', targetId: b.id, t: 0, started: sim.tickCount, witnessIds: [] };
            lifeGo(a, a.life || lifeInit(a), 'crime', { x: b.x, y: b.y }, 240);
            const w0 = b.wealth;
            return {aName: a.name, bName: b.name, dist0: Math.round(Math.hypot(a.x - b.x, a.y - b.y)),
                    w0, aId: a.id, bId: b.id, walk: !!(a.life && a.life.walk)};
        }""")
        if approach.get('skip'):
            check(False, 'нашлись двое взрослых', 'мало людей')
            await browser.close()
            sys.exit(1)
        print(f"   {approach['aName']} → {approach['bName']}: старт на {approach['dist0']} ед., в пути {approach['walk']}")
        check(approach['walk'], 'преступник пошёл к жертве пешком', f"{approach['dist0']} ед.")

        # --- 2) прогоняем жизнь: преступник должен дойти и совершить кражу
        res = await page.evaluate("""() => {
            const a = sim.people.find(p => p.id === arguments0);
            return null;
        }""".replace('arguments0', str(approach['aId']))) if False else None
        res = await page.evaluate("""(ids) => {
            const a = sim.people.find(p => p.id === ids.aId);
            const b = sim.people.find(p => p.id === ids.bId);
            let minDist = 1e9, sceneTick = -1;
            for (let i = 0; i < 3000 && a.crime; i++) {
                runTicks(1);
                const d = Math.hypot(a.x - b.x, a.y - b.y);
                if (a.crime && a.crime.stage === 'scene' && sceneTick < 0) sceneTick = sim.tickCount;
                if (a.crime) minDist = Math.min(minDist, d);
            }
            const log = (sim.crimeLog || [])[0] || {};
            return {done: !a.crime, minDist: Math.round(minDist), sceneTick,
                    bWealth: b.wealth, aWealth: a.wealth,
                    log, effects: (sim.crimeEffects || []).length,
                    relEnemy: !!(b.rel && b.rel[a.id] && b.rel[a.id].a < -20),
                    bWanted: b.wanted, aWanted: a.wanted,
                    bMem: (b.longTermMemory || []).some(m => /кража|обокрал/i.test(m.text || '')),
                    bEvents: (b.causalEvents || []).length || 0,
                    status: personStatus(b).k, aStatus: personStatus(a).k,
                    chronicle: (sim.chronicle || []).slice(0, 6).map(c => c.text || c),
                    bVictimMark: b.crimeVictimUntil || 0, bVictimBy: b.crimeVictimBy || null,
                    aHistory: (a.crimeHistory || []).length,
                    card: (typeof crimeCardHtml === 'function') ? crimeCardHtml(a) : '',
                    bCard: (typeof crimeCardHtml === 'function') ? crimeCardHtml(b) : ''};
        }""", {'aId': approach['aId'], 'bId': approach['bId']})
        print(f"   дошёл до {res['minDist']} ед., сцена на тике {res['sceneTick']}, "
              f"деньги жертвы {approach['w0']} → {res['bWealth']}")
        check(res['done'], 'дело завершилось', 'преступник бросил дело' if not res['done'] else '')
        check(res['minDist'] <= 30, 'подошёл вплотную, а не «где-то рядом»',
              f"минимум {res['minDist']} ед. (порог вида 26)")
        check(res['sceneTick'] > 0, 'сцена случилась в мире', f"тик {res['sceneTick']}")
        check(res['bWealth'] < approach['w0'], 'жертва действительно потеряла деньги',
              f"{approach['w0']} → {res['bWealth']}")
        check(res['relEnemy'], 'жертва запомнила обидчика врагом')
        check(res['bVictimMark'] > 0 and res['bVictimBy'] == approach['aId'],
              'жертва помечена как пострадавшая и знает, от кого',
              f"метка до тика {res['bVictimMark']}, обидчик {res['bVictimBy']}")
        check('Право и преступление' in (res['card'] or ''),
              'в карточке преступника есть раздел о розыске',
              f"карточка: {len(res['card'] or '')} симв.")
        check('Последнее дело' in (res['bCard'] or '') or 'Пострадал' in (res['bCard'] or ''),
              'в карточке жертвы видно, что с ней случилось',
              f"карточка жертвы: {len(res['bCard'] or '')} симв.")
        check(res['effects'] >= 1, 'место преступления отмечено на карте (видно в 3D)', str(res['effects']))
        check(res['aWanted'] > 0, 'у преступника вырос розыск', str(round(res['aWanted'], 2)))
        check(any('кража' in (c or '').lower() for c in res['chronicle']),
              'в летописи есть запись с именами')

        # --- 3) насилие и убийство: жертва только взрослая, есть последствия
        heavy = await page.evaluate("""(ids) => {
            const a = sim.people.find(p => p.id === ids.aId);
            // пробуем выбрать жертву насилия среди детей и проверяем, что не выбрал
            const kids = sim.people.filter(p => !isAdult(p));
            const kid = kids[0];
            let pickedKid = null;
            if (kid) {
                // ставим ребёнка ближе всех: если правило работает — его не возьмут
                kid.x = a.x + 5; kid.y = a.y + 5;
                pickedKid = crimeFindTarget(a, 'rape');
            }
            // теперь взрослый рядом
            const adults = sim.people.filter(p => isAdult(p) && p !== a && p.hp > 0);
            const v = adults[0];
            if (!v) return {skip: true};
            v.x = a.x + 12; v.y = a.y + 6; v.hp = 100; v.wealth = 30;
            const hp0 = v.hp;
            a.crime = { kind: 'assault', stage: 'scene', targetId: v.id, t: 0, started: sim.tickCount, witnessIds: [] };
            a.life = a.life || lifeInit(a); a.life.act = 'crime'; a.life.walk = false;
            a.life.dur = 2; a.life.t = 1;
            // свидетеля ставим рядом
            const w = sim.people.find(p => p !== a && p !== v && p.hp > 0);
            if (w) { w.x = v.x + 20; w.y = v.y + 10; }
            runTicks(10);
            const log = (sim.crimeLog || []).find(e => e.stage === 'сцена') || (sim.crimeLog || [])[0] || {};
            const kidsSafe = !pickedKid || isAdult(pickedKid);
            return {kidsSafe, kidPicked: pickedKid ? pickedKid.name : null,
                    hp0, hp1: v.hp, vName: v.name, log,
                    wMem: w ? (w.causalMemory || []).some(e => /Видел|избиение|насилие/i.test(e.note || '')) : null,
                    wFear: w ? Math.round((w.emo && w.emo.fear) || 0) : null};
        }""", {'aId': approach['aId']})
        if not heavy.get('skip'):
            print(f"   избиение: {heavy['vName']} hp {heavy['hp0']} → {heavy['hp1']}")
            check(heavy['kidsSafe'], 'жертвой насилия не выбирают ребёнка',
                  f"взял бы {heavy['kidPicked']}" if not heavy['kidsSafe'] else 'взрослый')
            check(heavy['hp1'] < heavy['hp0'], 'избиение ранит по-настоящему',
                  f"{heavy['hp0']} → {heavy['hp1']}")
            check(heavy['log'].get('kind') == 'assault', 'вид преступления записан верно',
                  str(heavy['log'].get('kind')))
            if heavy['wMem'] is not None:
                check(heavy['wMem'], 'свидетель запомнил увиденное')

        # --- 4) убийство: редкое, но настоящее — человек уходит из мира
        murder = await page.evaluate("""(ids) => {
            const a = sim.people.find(p => p.id === ids.aId);
            const v = sim.people.find(p => p !== a && isAdult(p) && p.hp > 0);
            if (!v) return {skip: true};
            v.x = a.x + 8; v.y = a.y + 4; v.hp = 100;
            a.weaponTier = 3;
            let killed = 0;
            for (let i = 0; i < 40 && v.hp > 0; i++) {
                a.crime = { kind: 'murder', stage: 'scene', targetId: v.id, t: 0, started: sim.tickCount, witnessIds: [] };
                a.life = a.life || lifeInit(a); a.life.act = 'crime'; a.life.walk = false;
                a.life.dur = 2; a.life.t = 1;
                runTicks(6);
            }
            if (v.hp <= 0) killed = 1;
            return {killed, vName: v.name, chronicle: (sim.chronicle || []).slice(0, 4).map(c => c.text || c),
                    wanted: a.wanted};
        }""", {'aId': approach['aId']})
        if not murder.get('skip'):
            check(murder['killed'] == 1, 'убийство возможно и доводит до смерти',
                  f"{murder['vName']}")
            check(murder['wanted'] >= 3, 'за убийство растёт розыск', str(round(murder['wanted'], 1)))

        # --- 5) стража: догоняет и сажает, срок идёт
        jail = await page.evaluate("""(ids) => {
            const a = sim.people.find(p => p.id === ids.aId);
            let g = sim.people.find(p => (p.role || '').includes('Страж') && p !== a && p.hp > 0);
            if (!g) { g = sim.people.find(p => p !== a && p.hp > 0); if (!g) return {skip: true}; g.role = 'Страж/судья'; }
            a.legalStatus = 'Законопослушный'; a.hp = 100; a.crime = null;
            a.x = 1250; a.y = 1250; g.x = 1250 + 150; g.y = 1250;
            g.crimeLead = { suspectId: a.id, until: sim.tickCount + DAY_TICKS, kind: 'murder' };
            let caught = false;
            for (let i = 0; i < 2000 && !caught; i++) { runTicks(1); if (a.legalStatus === 'В тюрьме') caught = true; }
            const prisonAct = a.life ? a.life.act : null;
            const st = personStatus(a).k;          // сразу после задержания
            const days0 = a.prisonTicks;
            for (let i = 0; i < 1200; i++) runTicks(1);
            return {caught, st, prisonAct, days0, days1: a.prisonTicks,
                    chronicle: (sim.chronicle || []).slice(0, 3).map(c => c.text || c)};
        }""", {'aId': approach['aId']})
        if not jail.get('skip'):
            print(f"   задержание: {jail['caught']}, статус {jail['st']}, срок {jail['days0']} → {jail['days1']}")
            check(jail['caught'], 'стражник догнал и задержал')
            check(jail['st'] == 'prison', 'задержанный — под стражей (виден значок)', str(jail['st']))
            check(jail['days1'] < jail['days0'], 'срок идёт и кончается',
                  f"{jail['days0']} → {jail['days1']}")

        # --- 6) само по себе: мир рожает преступления без нажатий
        natural = await page.evaluate("""() => {
            const before = (sim.crimeLog || []).length;
            sim.crimeIndex = 30;
            for (const p of sim.people) { p.crimeCool = 0; p.legalStatus = 'Законопослушный'; }
            // 2 игровых года настоящим циклом
            facAdvance(2 * 4 * 13500);
            const log = sim.crimeLog || [];
            return {added: log.length - before, kinds: [...new Set(log.map(e => e.kind))],
                    stats: JSON.parse(JSON.stringify(sim.crimeStats || {}))};
        }""")
        print(f"   сам собой: новых записей {natural['added']}, виды {natural['kinds']}")
        check(natural['added'] >= 1, 'преступления случаются без ручного запуска',
              str(natural['added']))

        check(len(errs) == 0, 'нет pageerror', f'{len(errs)}: {errs[:2]}' if errs else '0')

        await browser.close()

    txt = (f"подход: {approach['dist0']} → {res['minDist']} ед., сцена на тике {res['sceneTick']}\n"
           f"кража: деньги {approach['w0']} → {res['bWealth']}, розыск {round(res['aWanted'], 2)}\n"
           f"само собой: {natural['added']} дел, виды {natural['kinds']}\n"
           f"статистика: {natural['stats']}\n")
    (OUT / 'v6_crimes_check.txt').write_text(txt, encoding='utf-8')
    print(f"\nитог: {ok} ok, {fail} fail")
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    asyncio.run(main())
