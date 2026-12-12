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
            // Пока проверяем одно ручное дело — мир не должен рожать свои:
            // иначе журнал и жертвы путались (найдено флейком).
            sim._lastCrimeTry = 1e15;
            // Мир успевает прожить пару секунд до теста: кто-то уже спит, сидит
            // или в тюрьме. Для дела берём только свободных взрослых.
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 &&
                p.legalStatus !== 'В тюрьме' && !p.crime);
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
            const beforeLog = (sim.crimeLog || []).length;
            for (let i = 0; i < 3000 && a.crime; i++) {
                runTicks(1);
                const d = Math.hypot(a.x - b.x, a.y - b.y);
                if (a.crime && a.crime.stage === 'scene' && sceneTick < 0) sceneTick = sim.tickCount;
                if (a.crime) minDist = Math.min(minDist, d);
            }
            // журнал общий на мир: ищем именно дело этого человека
            const log = (sim.crimeLog || []).find(e => e.actor === a.id && e.stage === 'сцена') || {};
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
                    aWantedPeak: a.crimeWantedPeak || 0,
                    lastKind: a.lastCrimeKind || null,
                    logWanted: (log && log.kind) || null,
                    why: (function(){
                        const c = a.crime;
                        return {crime: c && c.stage, act: a.life && a.life.act, walk: a.life && a.life.walk,
                                energy: Math.round(a.energy || 0), legal: a.legalStatus,
                                stalled: (sim.crimeLog||[]).filter(e => e.actor === a.id && e.stage === 'сорвалось').slice(0,2),
                                dist: Math.round(Math.hypot(a.x-b.x, a.y-b.y)),
                                bx: Math.round(b.x), by: Math.round(b.y), bhp: Math.round(b.hp)};
                    })(),
                    aWanted2: a.wanted,
                    card: (typeof crimeCardHtml === 'function') ? crimeCardHtml(a) : '',
                    jailCard: (() => { a.legalStatus = 'В тюрьме'; a.prisonTicks = DAY_TICKS * 3; a.courtDays = 5;
                        const h = crimeCardHtml(a); a.legalStatus = 'Законопослушный'; return h; })(),
                    bCard: (typeof crimeCardHtml === 'function') ? crimeCardHtml(b) : ''};
        }""", {'aId': approach['aId'], 'bId': approach['bId']})
        print(f"   дошёл до {res['minDist']} ед., сцена на тике {res['sceneTick']}, "
              f"деньги жертвы {approach['w0']} → {res['bWealth']}")
        check(res['done'], 'дело завершилось', 'преступник бросил дело' if not res['done'] else '')
        check(res['minDist'] <= 30, 'подошёл вплотную, а не «где-то рядом»',
              f"минимум {res['minDist']} ед. (порог вида 26)")
        if res['minDist'] > 30:
            print(f"      почему: {res.get('why')}")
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
        check('Приговор' in (res['jailCard'] or '') and 'решил сход' in (res['jailCard'] or ''),
              'в карточке виден приговор схода, а не просто срок',
              f"{len(res['jailCard'] or '')} симв.")
        check('Последнее дело' in (res['bCard'] or '') or 'Пострадал' in (res['bCard'] or ''),
              'в карточке жертвы видно, что с ней случилось',
              f"карточка жертвы: {len(res['bCard'] or '')} симв.")
        check(res['effects'] >= 1, 'место преступления отмечено на карте (видно в 3D)', str(res['effects']))
        check(res['aWanted'] > 0, 'у преступника вырос розыск',
              f"{round(res['aWanted'], 2)} (дело {res['logWanted']}, пик {res.get('aWantedPeak')})")
        check(res['logWanted'] is not None, 'дело вообще записано', str(res['logWanted']))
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
            const a = sim.people.find(p => p.id === ids.aId) ||
                      sim.people.find(p => p.hp > 0 && isAdult(p) && p.legalStatus !== 'В тюрьме');
            if (!a) return {skip: true};
            let g = sim.people.find(p => (p.role || '').includes('Страж') && p !== a && p.hp > 0);
            if (!g) { g = sim.people.find(p => p !== a && p.hp > 0); if (!g) return {skip: true}; g.role = 'Страж/судья'; }
            a.legalStatus = 'Законопослушный'; a.hp = 100; a.crime = null;
            a.x = 1250; a.y = 1250; g.x = 1250 + 150; g.y = 1250;
            g.crimeLead = { suspectId: a.id, until: sim.tickCount + DAY_TICKS, kind: 'murder' };
            a.lastCrimeKind = 'theft';
            let caught = false;
            for (let i = 0; i < 2000 && !caught; i++) { runTicks(1); if (a.legalStatus === 'В тюрьме') caught = true; }
            const prisonAct = a.life ? a.life.act : null;
            const st = personStatus(a).k;          // сразу после задержания
            // суд идёт на ближайшем шаге мира (раз в 600 тиков)
            const before = a.prisonTicks;
            for (let i = 0; i < 700; i++) runTicks(1);
            const afterCourt = a.prisonTicks, days = a.courtDays;
            const courtLog = (sim.crimeLog || []).find(e => e.stage === 'суд') || null;
            for (let i = 0; i < 1200; i++) runTicks(1);
            return {caught, st, prisonAct, days0: before, court: afterCourt, days, courtLog,
                    days1: a.prisonTicks,
                    chronicle: (sim.chronicle || []).slice(0, 3).map(c => c.text || c)};
        }""", {'aId': approach['aId']})
        if not jail.get('skip'):
            print(f"   задержание: {jail['caught']}, статус {jail['st']}, срок {jail['days0']} → {jail['days1']}")
            check(jail['caught'], 'стражник догнал и задержал')
            check(jail['st'] == 'prison', 'задержанный — под стражей (виден значок)', str(jail['st']))
            check(jail.get('courtLog') is not None and jail.get('days', 0) >= 1,
                  'срок назначил суд, а не шаблон',
                  f"{jail.get('days')} дн. (было {jail['days0']} тиков до суда)")
            check(jail['days1'] < jail['court'], 'срок идёт и кончается',
                  f"{jail['days0']} → {jail['days1']}")

        # --- 6) кровная месть: родня идёт за убийцей сама
        vend = await page.evaluate("""() => {
            // Не полагаемся на id из ранних шагов: к этому моменту они могли
            // умереть, а тихая подстановка sim.people[0] давала случайный мир.
            const free = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            if (free.length < 3) return {skip: true};
            const killer = free[0], dead = free[1], kin = free[2];
            dead.hp = 0; dead.killedBy = killer.id;
            // общий родитель делает kin и dead роднёй для isRelative
            const pid = 'kin-test-parent';
            kin.parents = [pid]; dead.parents = [pid];
            killer.weaponTier = 3; killer.hp = 100;
            kin.x = killer.x + 10; kin.y = killer.y + 6; kin.hp = 100;
            killer.legalStatus = 'Законопослушный'; killer.crime = null;
            crimeRememberDead(dead, killer);          // убитый мог уже уйти из sim.people
            const vowed = crimeKinVengeance(killer);
            const hasVow = Array.isArray(kin.kinVendetta) && kin.kinVendetta.includes(killer.id);
            const cron = (sim.chronicle || []).some(c => /поклял/i.test(c.text || c));
            kin.kinVendettaTick = sim.tickCount - DAY_TICKS * 2;   // клятва уже «остыла»
            let walked = false, scene = 0;
            for (let i = 0; i < 4000; i++) {
                runTicks(1);
                if (kin.crime && kin.crime.kind === 'vendetta') walked = true;
                scene = (sim.crimeLog || []).filter(e => e.kind === 'vendetta' && e.stage === 'сцена').length;
                if (scene) break;
            }
            const deadRec0 = (sim.crimeDead || []).find(d => d.by === killer.id) || null;
            const traceV = {act: kin.life && kin.life.act, walk: kin.life && kin.life.walk,
                crime: kin.crime && kin.crime.stage, vow: (kin.kinVendetta || []).length,
                d: Math.round(Math.hypot(kin.x - killer.x, kin.y - killer.y)),
                kAct: killer.life && killer.life.act, legal: kin.legalStatus,
                aborts: (sim.crimeLog || []).filter(e => e.kind === 'vendetta' && e.stage === 'сорвалось').slice(0, 2)};
            const deadRec = (sim.crimeDead || []).find(d => d.by === killer.id) || null;
            const kinList = deadRec ? deadRec.kinIds : [];
            return {vowed, hasVow, cron, walked, scene,
                    trace: [traceV],
                    kinHp: Math.round(kin.hp), killerHp: Math.round(killer.hp),
                    kinAdult: isAdult(kin), deadRec, kinList,
                    peopleWithVow: sim.people.filter(q => Array.isArray(q.kinVendetta) && q.kinVendetta.length).length,
                    log: (sim.crimeLog || []).filter(e => e.kind === 'vendetta').slice(0, 2),
                    chron: (sim.chronicle || []).slice(0, 3).map(c => c.text || c)};
        }""")
        if not vend.get('skip'):
            print(f"   месть: клятва {vend['vowed']}, шёл {vend['walked']}, сцена {vend['scene']}, "
                  f"мститель {vend['kinHp']} hp, убийца {vend['killerHp']} hp; trace={vend.get('trace')} "
                  f"убитый {vend.get('deadRec')}, родня {vend.get('kinList')}, взрослый {vend.get('kinAdult')}")
            check(vend['vowed'] and vend['hasVow'], 'родня поклялась отомстить за убитого')
            check(vend['cron'], 'клятва попала в летопись')
            check(vend['scene'] >= 1, 'месть случилась в мире, а не в таблице',
                  f"{vend['scene']} сцена, исход записан")
            vowCard = await page.evaluate("""(ids) => {
                const k = sim.people.find(p => p.id === ids.aId && p.hp > 0) ||
                          sim.people.find(p => p.hp > 0 && isAdult(p));
                const kin = sim.people.find(p => p !== k && isAdult(p) && p.hp > 0);
                if (!kin) return '';
                kin.kinVendetta = [k.id];
                const h = (typeof crimeCardHtml === 'function') ? crimeCardHtml(kin) : '';
                kin.kinVendetta = [];
                return h.replace(/<[^>]+>/g, ' ');
            }""", {'aId': approach['aId']})
            check('Мстит' in vowCard and 'Право и преступление' in vowCard,
                  'клятва мести видна в карточке ещё до дела',
                  f"карточка: {' '.join(vowCard.split())[:70]}")

        # --- 6) само по себе: мир рожает преступления без нажатий
        natural = await page.evaluate("""() => {
            sim._lastCrimeTry = -1e9;          // вернуть миру право рожать дела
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
